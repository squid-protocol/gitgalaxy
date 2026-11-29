#!/usr/bin/env python3
"""Measure how many of each keyword family's hits sit inside string literals, on real code, with no engine change.

    python tests/tools/family_string_mask_diff.py --lang python go --json OUT.json            # pinned language-crucible corpus
    python tests/tools/family_string_mask_diff.py --lang python --examples 5 --md OUT.md      # also real example hits, as tables

Write-up and results: docs/agents/string-hits-measurement.md.

STREAM_CONTRACT (gitgalaxy/standards/signal_contracts.py, #2535) says string literals are never masked: a keyword inside a string is a real hit
for every family (comments are removed first). This tool sizes that effect. For every real file of a language it runs the real pipeline twice,
Prism.split_streams() then StructuralExtractor.splice(), reading every family's `equations` count:

    A  the file as written
    B  the same file with the INTERIOR bytes of every string literal blanked (spaces; newlines kept so no line moves; quote delimiters kept)

Hits inside strings for a family = A - B. B > A would be a masking side effect (blanking made the engine count MORE) and is reported apart.
A string literal is what tree-sitter says it is: Python f-string literal text but not the {interpolation} code, JavaScript/TypeScript template
literal text but not ${...}, Java text blocks, Go raw strings, C/C++ raw and wide strings. Import and include paths are left alone (a masker
would not blank `#include "x.h"`). Character literals are not strings. This blanks tree-sitter's idea of a string; it does not decide which
strings are "real data".
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import functools
import json
import re
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import family_oracle_ts  # noqa: E402

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.core.prism import Prism  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.standards import string_evidence  # noqa: E402
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

MIN_HITS = 10  # families with fewer hits on A are not listed
HIGH_SHARE = 0.05  # a share above this would clearly change a count
MAX_BYTES = 400_000  # a larger file is skipped (generated bundle)
MAX_PROBE_STRINGS = 80  # per file, when locating which string carries a hit

# language -> (tree-sitter grammar, source suffixes, directory under <crucible>/data)
LANGS: dict[str, tuple[str, tuple[str, ...], str]] = {
    "python": ("python", (".py",), "python"),
    "javascript": ("javascript", (".js", ".mjs", ".cjs", ".jsx"), "javascript"),
    "typescript": ("typescript", (".ts",), "typescript"),
    "java": ("java", (".java",), "java"),
    "c": ("c", (".c", ".h"), "c"),
    "cpp": ("cpp", (".cpp", ".cc", ".hpp", ".cxx", ".h"), "cpp"),
    "go": ("go", (".go",), "go"),
}
STRING_TYPES = {
    "python": {"string"},
    "javascript": {"string", "template_string"},
    "typescript": {"string", "template_string"},
    "java": {"string_literal"},
    "c": {"string_literal"},
    "cpp": {"string_literal", "raw_string_literal"},
    "go": {"interpreted_string_literal", "raw_string_literal"},
}
CODE_CHILD = {"interpolation", "template_substitution"}  # code inside a string node: never blanked
SKIP_PARENT = {"preproc_include", "import_spec", "import_statement", "export_statement"}

# Not keyword counts: whitespace shape (blanking adds spaces by construction), so left out of every table.
EXCLUDE = frozenset({"indent_tabs", "indent_spaces"})
# Families whose intent plausibly IS to read strings (secrets, literate-programming prose, SQL/prompt injection) or comment/doc streams.
BY_DESIGN = frozenset(
    {
        "hardcoded_secrets",
        "sec_hardcoded_secrets",
        "sec_entropy",
        "sec_amplified_sql_injection",
        "sec_tainted_injection",
        "prompt_injection",
        "agentic_rce",
        "sec_homoglyphs",
        "sec_unicode_steganography",
        "lit_code_blocks",
        "lit_diagrams",
        "lit_headers",
        "lit_links",
        "doc",
        "planned_debt",
        "fragile_debt",
        "ownership",
        "spec_exposure",
    }
)
# Not a keyword hit: a count of declarations, names or shapes. Reported, flagged.
STRUCTURAL = frozenset(
    {
        "structural_boundaries",
        "args",
        "func_start",
        "class_start",
        "core_var_decl",
        "design_camel_case",
        "design_snake_case",
        "design_pascal_case",
        "design_upper_case",
        "design_short_vars",
        "design_long_vars",
        "duplicate_logic",
        "unreferenced_by_name",
    }
)

_RAW = re.compile(rb'(?:u8|u|U|L)?R"([^(\s)\\]{0,16})\(')


def default_root() -> Path:
    import os

    sys.path.insert(0, str(REPO_ROOT / "tests"))
    import _crucible_pin

    env = os.environ.get(_crucible_pin.PATH_ENV)
    return (Path(env) if env else REPO_ROOT.parent / "language-crucible") / "data"


def _interior(t: bytes) -> tuple[int, int] | None:
    """(open_len, close_len) of a string literal's text, or None when it is not a closed literal."""
    m = _RAW.match(t)
    if m:
        close = b")" + m.group(1) + b'"'
        return (m.end(), len(close)) if t.endswith(close) and len(t) >= m.end() + len(close) else None
    if t[:1] == b"`":
        return (1, 1) if len(t) >= 2 and t.endswith(b"`") else None
    i = next((k for k, c in enumerate(t) if c in b"\"'"), -1)
    if i < 0 or (not t[:i].isalnum() and i > 0):
        return None
    q = t[i : i + 1]
    if t[i : i + 3] == q * 3 and len(t) >= i + 6 and t.endswith(q * 3):
        return (i + 3, 3)
    return (i + 1, 1) if len(t) >= i + 2 and t.endswith(q) else None


def string_literals(parser: Any, lang: str, data: bytes) -> list[dict[str, Any]]:
    """Every string literal: its 1-based line, its text, and the interior byte spans (code inside the string excluded)."""
    kinds = STRING_TYPES[lang]
    out: list[dict[str, Any]] = []
    stack = [parser.parse(data).root_node]
    while stack:
        n = stack.pop()
        if n.type not in kinds:
            stack.extend(n.children)
            continue
        p = n.parent
        stack.extend(c for c in n.children if c.type in CODE_CHILD)  # nested strings in the code part
        if p is not None and p.type in SKIP_PARENT:
            continue
        ol_cl = _interior(data[n.start_byte : n.end_byte])
        if ol_cl is None:
            continue
        a, b = n.start_byte + ol_cl[0], n.end_byte - ol_cl[1]
        spans, pos = [], a
        for c in sorted((c for c in n.children if c.type in CODE_CHILD), key=lambda c: c.start_byte):
            if c.start_byte > pos:
                spans.append((pos, c.start_byte))
            pos = max(pos, c.end_byte)
        if pos < b:
            spans.append((pos, b))
        out.append(
            {
                "line": n.start_point[0] + 1,
                "text": data[n.start_byte : n.end_byte].decode("utf-8", "replace"),
                "spans": [s for s in spans if s[1] > s[0]],
            }
        )
    return out


@contextlib.contextmanager
def unmasked_engine():
    """The engine as it was before #9628: string literals are counted by every rule.

    The default now masks them for python and the brace languages, so run A of the A/B would already equal run B and every
    difference would read 0. Measuring what masking removes needs the default off: `string_evidence.default_scope_filter` reads
    `STRING_MASKED_LANGS` when an extractor first asks for a language's filters (cached per extractor), so emptying the set while
    extractors are built and used reproduces the old stream. Anything built inside the block keeps that behaviour."""
    saved = string_evidence.STRING_MASKED_LANGS
    string_evidence.STRING_MASKED_LANGS = frozenset()
    try:
        yield
    finally:
        string_evidence.STRING_MASKED_LANGS = saved


def blank(data: bytes, spans: list[tuple[int, int]]) -> str:
    """`data` with each span replaced by spaces, newlines kept."""
    buf = bytearray(data)
    for a, b in spans:
        buf[a:b] = bytes(c if c in (10, 13) else 32 for c in buf[a:b])
    return buf.decode("utf-8", "replace")


def mask_strings(strings: list[dict[str, Any]]) -> list[tuple[int, int]]:
    return [s for lit in strings for s in lit["spans"]]


def mask_nothing(strings: list[dict[str, Any]]) -> list[tuple[int, int]]:  # noqa: ARG001
    """The mutant: a masker that blanks nothing, so A - B must be 0 for every family."""
    return []


def equations(prism: Prism, extractor: StructuralExtractor, lang: str, src: str) -> dict[str, int]:
    ref = prism.split_streams(src, lang)
    res = extractor.splice(code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src)
    return {
        k: int(v) for k, v in (res.get("equations") or {}).items() if isinstance(v, (int, float)) and k not in EXCLUDE
    }


def measure_text(
    lang: str, text: str, masker: Callable = mask_strings, parser: Any = None
) -> tuple[dict[str, int], dict[str, int]]:
    """(A, B) family counts for one source text (used by the tests)."""
    parser = parser or family_oracle_ts.get_parser(LANGS[lang][0])
    with unmasked_engine():  # the extractor is built (and caches its filters) inside the block
        prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
        ext = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
        data = text.encode("utf-8")
        spans = masker(string_literals(parser, lang, data))
        return equations(prism, ext, lang, text), equations(prism, ext, lang, blank(data, spans))


def _snippet(s: str, n: int = 70) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 3] + "..."


def probe_file(
    prism: Prism,
    ext: StructuralExtractor,
    lang: str,
    data: bytes,
    strings: list[dict[str, Any]],
    base: dict[str, int],
    cap: int = MAX_PROBE_STRINGS,
) -> list[tuple[int, str, dict[str, int]]]:
    """Blank each string on its own: (line, text, {family: A-minus-B}) for the strings that carry a hit."""
    idx = [
        i for i, lit in enumerate(strings) if sum(b - a for a, b in lit["spans"]) >= 3
    ]  # a keyword needs a few bytes
    if len(idx) > cap:
        step = len(idx) / cap
        idx = [idx[int(i * step)] for i in range(cap)]
    found = []
    for i in idx:
        eq = equations(prism, ext, lang, blank(data, strings[i]["spans"]))
        d = {f: base.get(f, 0) - eq.get(f, 0) for f in base if base.get(f, 0) > eq.get(f, 0)}
        if d:
            found.append((strings[i]["line"], strings[i]["text"], d))
    return found


def _diff_language(
    lang: str, root: Path, limit: int | None = None, examples: int = 0, masker: Callable = mask_strings
) -> dict[str, Any]:
    t0 = time.time()
    ts_name, suffixes, sub = LANGS[lang]
    parser = family_oracle_ts.get_parser(ts_name)
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    ext = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    files = sorted(p for p in (root / sub).rglob("*") if p.is_file() and p.suffix in suffixes)
    if limit:
        files = files[:limit]
    tot: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    per_file: dict[str, list[tuple[int, int, str]]] = collections.defaultdict(list)  # fam -> (diff, n_strings, path)
    used = skipped = n_strings = 0
    cache: dict[str, Any] = {}
    for path in files:
        if path.stat().st_size > MAX_BYTES:
            skipped += 1
            continue
        text = read_source(path).text
        data = text.encode("utf-8")
        strings = string_literals(parser, lang, data)
        a = equations(prism, ext, lang, text)
        b = equations(prism, ext, lang, blank(data, masker(strings)))
        used += 1
        n_strings += len(strings)
        rel = str(path.relative_to(root))
        for fam in set(a) | set(b):
            x, y = a.get(fam, 0), b.get(fam, 0)
            t = tot[fam]
            t["a"] += x
            t["b"] += y
            t["in_strings"] += max(x - y, 0)
            t["side_effect"] += max(y - x, 0)
            if x > y:
                per_file[fam].append((x - y, len(strings), rel))
        if any(a.get(f, 0) > b.get(f, 0) for f in a):
            cache[rel] = (data, strings, a)
    cells = {}
    for fam, t in sorted(tot.items()):
        if t["a"] == 0 and t["b"] == 0:
            continue
        cells[fam] = {
            "A": t["a"],
            "B": t["b"],
            "in_strings": t["in_strings"],
            "side_effect": t["side_effect"],
            "share": round(t["in_strings"] / t["a"], 4) if t["a"] else 0.0,
            "files_with_diff": len(per_file[fam]),
        }
    ex: dict[str, list[dict[str, Any]]] = {}
    probed: dict[Any, list] = {}
    if examples:
        for fam, c in cells.items():
            if c["A"] < MIN_HITS or c["in_strings"] == 0 or c["share"] <= HIGH_SHARE:
                continue
            got: list[dict[str, Any]] = []
            # smallest files first (few strings: cheap and readable), at most two examples from one file.
            # Pass 1 probes a sample of each file's strings; pass 2 (only when pass 1 found fewer than asked for) probes a larger sample (400 strings) of the six smallest files.
            for cap in (MAX_PROBE_STRINGS, 400):
                got = []
                for _, _, rel in sorted(per_file[fam], key=lambda r: (r[1], -r[0]))[
                    : None if cap == MAX_PROBE_STRINGS else 6
                ]:
                    data, strings, base = cache[rel]
                    if (rel, cap) not in probed:
                        probed[(rel, cap)] = probe_file(prism, ext, lang, data, strings, base, cap)
                    for line, s, d in [h for h in probed[(rel, cap)] if fam in h[2]][:2]:
                        got.append({"file": rel, "line": line, "string": _snippet(s), "count": d[fam]})
                    if len(got) >= examples:
                        break
                if len(got) >= examples:
                    break
            ex[fam] = got[:examples]
    return {
        "lang": lang,
        "files": used,
        "skipped_large": skipped,
        "strings": n_strings,
        "seconds": round(time.time() - t0, 1),
        "cells": cells,
        "examples": ex,
    }


@functools.wraps(_diff_language)
def diff_language(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """`_diff_language` with the engine as it was before #9628 (strings counted), so run A really contains the in-string hits."""
    with unmasked_engine():
        return _diff_language(*args, **kwargs)


def rescore_python(root: Path, work: Path) -> dict[str, Any]:
    """Python only: scan the corpus as written and with strings blanked, score both scans against the `ast` oracle (family_oracle.score).

    The oracle always reads the ORIGINAL source (blanking keeps every line, so function keys still match); only the engine's input changes.
    Returns {family: {before: {...}, after: {...}}} with precision, recall and functions per side.
    """
    import os
    import shutil
    import subprocess

    import family_oracle

    ts_name, suffixes, sub = LANGS["python"]
    parser = family_oracle_ts.get_parser(ts_name)
    orig, masked = work / "orig", work / "masked"
    for d in (orig, masked):
        shutil.rmtree(d, ignore_errors=True)
    for path in sorted((root / sub).rglob("*")):
        if not path.is_file() or path.suffix not in suffixes:
            continue
        rel = path.relative_to(root / sub)
        text = read_source(path).text
        data = text.encode("utf-8")
        for d, body in ((orig, text), (masked, blank(data, mask_strings(string_literals(parser, "python", data))))):
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(body, encoding="utf-8")
    scores = {}
    for name, d in (("before", orig), ("after", masked)):
        subprocess.run(  # noqa: S603
            [
                sys.executable,
                "-m",
                "gitgalaxy.galaxyscope",
                str(d),
                "--db-only",
                "--offline",
                "--output",
                f"{name}_scan",
            ],
            cwd=work,
            env={**os.environ, "PYTHONPATH": str(REPO_ROOT)},
            check=True,
            capture_output=True,
        )
        db = next((work / f"{name}_scan").glob("*_master.db"))
        scores[name] = {r["family"]: r for r in family_oracle.score(db, orig, "python")["families"]}
    out = {}
    for fam, b in scores["before"].items():
        a = scores["after"].get(fam, {})
        keys = ("oracle_functions", "family_functions", "precision", "recall", "status")
        out[fam] = {"rule": b["rule"], "before": {k: b.get(k) for k in keys}, "after": {k: a.get(k) for k in keys}}
    return out


def render_rescore(res: dict[str, Any]) -> str:
    out = [
        "| family | oracle fns | fns with family: before | after | precision before | after | recall before | after |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in sorted(res.items(), key=lambda kv: kv[1]["rule"]):
        b, a = r["before"], r["after"]
        f = lambda x: "-" if x is None else f"{x:.3f}"  # noqa: E731
        out.append(
            f"| {r['rule']} | {b['oracle_functions']} | {b['family_functions']} | {a['family_functions']} | "
            f"{f(b['precision'])} | {f(a['precision'])} | {f(b['recall'])} | {f(a['recall'])} |"
        )
    return "\n".join(out) + "\n"


def kind(fam: str) -> str:
    return "by design" if fam in BY_DESIGN else ("structural" if fam in STRUCTURAL else "keyword")


def overall(cells: dict[str, dict[str, Any]], *, kinds: tuple[str, ...]) -> tuple[int, int]:
    """(sum of A, sum of A-B) over the families whose `kind` is in `kinds`."""
    keep = [c for f, c in cells.items() if kind(f) in kinds]
    return sum(c["A"] for c in keep), sum(c["in_strings"] for c in keep)


def render_md(results: list[dict[str, Any]]) -> str:
    out = ["## Overall share of family hits inside string literals", ""]
    out += [
        "| language | files | strings | all hits A | in strings | share | keyword families only (A, share) | seconds |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        a, s = overall(r["cells"], kinds=("keyword", "structural", "by design"))
        a2, s2 = overall(r["cells"], kinds=("keyword",))
        out.append(
            f"| {r['lang']} | {r['files']} | {r['strings']} | {a} | {s} | {s / a:.1%} | {a2}, {s2 / a2:.1%} | {r['seconds']} |"
        )
    for r in results:
        rows = sorted(
            ((f, c) for f, c in r["cells"].items() if c["A"] >= MIN_HITS), key=lambda fc: (-fc[1]["share"], fc[0])
        )
        out += ["", f"## {r['lang']}: families with A >= {MIN_HITS}, by share inside strings", ""]
        out += [
            "| family | kind | A | B | in strings (A-B) | share | B>A side effect |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
        for f, c in rows:
            out.append(
                f"| {f} | {kind(f)} | {c['A']} | {c['B']} | {c['in_strings']} | {c['share']:.1%} | {c['side_effect']} |"
            )
        if r["examples"]:
            out += ["", f"### {r['lang']}: example hits inside strings", ""]
            for f, exs in r["examples"].items():
                out += [f"**{f}** ({kind(f)})", ""]
                for e in exs:
                    txt = (
                        "<redacted>"
                        if f in ("hardcoded_secrets", "sec_hardcoded_secrets", "sec_entropy")
                        else e["string"].replace("`", "'")
                    )
                    out.append(f"- `{e['file']}:{e['line']}` (-{e['count']}): `{txt}`")
                out.append("")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lang", nargs="+", default=["python"], choices=sorted(LANGS))
    ap.add_argument(
        "--root",
        type=Path,
        help="directory with one sub-directory per language (default: pinned language-crucible data)",
    )
    ap.add_argument("--limit", type=int, help="first N files per language (a smoke run)")
    ap.add_argument(
        "--examples", type=int, default=0, help="locate N real example hits per family above the high-share bar"
    )
    ap.add_argument("--json", type=Path)
    ap.add_argument("--md", type=Path)
    ap.add_argument(
        "--rescore-python",
        type=Path,
        metavar="WORKDIR",
        help="Python only: re-score the oracle families on blanked text (scans into WORKDIR)",
    )
    args = ap.parse_args(argv)
    root = args.root or default_root()
    if args.rescore_python:
        args.rescore_python.mkdir(parents=True, exist_ok=True)
        res = rescore_python(root, args.rescore_python)
        print(render_rescore(res))
        if args.json:
            args.json.write_text(json.dumps(res, indent=1), encoding="utf-8")
        return 0
    results = []
    for lang in args.lang:
        results.append(diff_language(lang, root, args.limit, args.examples))
        print(
            f"{lang}: {results[-1]['files']} files, {results[-1]['strings']} strings, {results[-1]['seconds']}s",
            flush=True,
        )
    if args.json:
        args.json.write_text(json.dumps(results, indent=1), encoding="utf-8")
    md = render_md(results)
    if args.md:
        args.md.write_text(md, encoding="utf-8")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
