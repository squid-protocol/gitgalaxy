#!/usr/bin/env python3
"""Parser-comparison check of the comment/code split on real code, every family at once (#8863). An adjunct to the decoy tiers, not a tier.

    python tests/tools/family_parser_diff.py --lang python javascript java            # report, language-crucible pinned corpus
    python tests/tools/family_parser_diff.py --lang python --root DIR --json OUT      # another corpus, machine readable

Write-up: docs/agents/decoy-parser-diff.md. Records nothing in the baseline and has no chart grade: SOP-003 is the labelled-sample protocol (PR #9552).

The decoy tiers (SOP-001, SOP-002) plant a keyword in a comment and watch it. This tier takes real files and lets a real parser decide which bytes are
comment, then compares the engine's count of EVERY family on the file as written (A) with its count on the same file with the parser's comment bytes
blanked (B; newlines kept, so no line moves). If the stream split is right the two agree for every family at once:

    leak   engine counted on A more than on B: it counted text the parser calls comment
    lost   engine counted on B more than on A: the engine took code for comment (a `//` inside a string, a regex literal, a nested quote)

Per cell (language x family): leak_rate = leaked / A-total, lost_rate = lost / B-total, summed per file. A cell with fewer than MIN_HITS hits on either
side is thin (nothing can be said); a cell with none is empty.

What this does and does not show. It measures the comment/code split of the engine against a parser, on the cells where real code gives hits, with no
per-family oracle list: that is the part a parser can answer for all families at once. It does NOT say a family counts what its contract says (that is
`family_oracle.py`), and it does not touch strings, which count by design (#2535) and would need a second reading of the contract. Families that read
comments on purpose (`doc`, `planned_debt`, ...) are skipped.
"""

from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import family_oracle_ts  # noqa: E402
from family_decoy_runner import NON_DECOY_FAMILIES  # noqa: E402

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.core.prism import Prism  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

MIN_HITS = 10  # fewer hits than this on both sides: a cell is thin
MAX_BYTES = 400_000  # a file larger than this is skipped (a generated bundle says nothing about the rules)
RATE_BAR = 0.02  # a leak or lost rate above this fails the cell
SKIP = NON_DECOY_FAMILIES | {
    "unreferenced_by_name",
    "duplicate_logic",
    "core_var_decl",
    "design_short_vars",
    "design_long_vars",
}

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


def default_root() -> Path:
    import os

    sys.path.insert(0, str(REPO_ROOT / "tests"))
    import _crucible_pin

    env = os.environ.get(_crucible_pin.PATH_ENV)
    return (Path(env) if env else REPO_ROOT.parent / "language-crucible") / "data"


def comment_spans(parser: Any, data: bytes) -> list[tuple[int, int]]:
    """Byte spans of every comment node the parser finds (nodes whose type contains `comment`)."""
    spans: list[tuple[int, int]] = []
    stack = [parser.parse(data).root_node]
    while stack:
        n = stack.pop()
        if "comment" in n.type:
            spans.append((n.start_byte, n.end_byte))
        else:
            stack.extend(n.children)
    return spans


def blank(data: bytes, spans: list[tuple[int, int]]) -> str:
    """`data` with each span replaced by spaces, newlines kept."""
    buf = bytearray(data)
    for a, b in spans:
        buf[a:b] = bytes(c if c in (10, 13) else 32 for c in buf[a:b])
    return buf.decode("utf-8", "replace")


def equations(prism: Prism, extractor: StructuralExtractor, lang: str, src: str) -> dict[str, int]:
    ref = prism.split_streams(src, lang)
    res = extractor.splice(code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src)
    return {k: int(v) for k, v in (res.get("equations") or {}).items() if isinstance(v, (int, float))}


def diff_language(lang: str, root: Path, limit: int | None = None) -> dict[str, Any]:
    ts_name, suffixes, sub = LANGS[lang]
    parser = family_oracle_ts.get_parser(ts_name)
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    extractor = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    files = sorted(p for p in (root / sub).rglob("*") if p.is_file() and p.suffix in suffixes)
    if limit:
        files = files[:limit]
    tot: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    worst: dict[str, list[tuple[int, str]]] = collections.defaultdict(list)
    used = skipped = 0
    for path in files:
        if path.stat().st_size > MAX_BYTES:
            skipped += 1
            continue
        text = read_source(path).text
        data = text.encode("utf-8")
        spans = comment_spans(parser, data)
        a = equations(prism, extractor, lang, text)
        b = equations(prism, extractor, lang, blank(data, spans))
        used += 1
        for fam in set(a) | set(b):
            if fam in SKIP:
                continue
            x, y = a.get(fam, 0), b.get(fam, 0)
            t = tot[fam]
            t["a"] += x
            t["b"] += y
            t["leak"] += max(x - y, 0)
            t["lost"] += max(y - x, 0)
            if x != y:
                worst[fam].append((abs(x - y), str(path.relative_to(root))))
    cells: dict[str, dict[str, Any]] = {}
    for fam, t in sorted(tot.items()):
        if t["a"] == 0 and t["b"] == 0:
            continue
        leak = t["leak"] / t["a"] if t["a"] else 0.0
        lost = t["lost"] / t["b"] if t["b"] else 0.0
        if max(t["a"], t["b"]) < MIN_HITS:
            status = "thin"
        else:
            status = (
                "ok"
                if max(leak, lost) <= RATE_BAR
                else (
                    "leaks"
                    if leak > RATE_BAR and lost <= RATE_BAR
                    else "loses"
                    if lost > RATE_BAR and leak <= RATE_BAR
                    else "both"
                )
            )
        cells[fam] = {
            "hits_engine": t["a"],
            "hits_parser_code": t["b"],
            "leaked": t["leak"],
            "lost": t["lost"],
            "leak_rate": round(leak, 4),
            "lost_rate": round(lost, 4),
            "status": status,
            "worst_files": [f for _, f in sorted(worst[fam], reverse=True)[:3]],
        }
    return {"lang": lang, "files": used, "skipped_large": skipped, "cells": cells}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lang", nargs="+", default=["python"], choices=sorted(LANGS))
    ap.add_argument(
        "--root",
        type=Path,
        help="directory holding one sub-directory per language (default: the pinned language-crucible data)",
    )
    ap.add_argument("--limit", type=int, help="first N files per language (a smoke run)")
    ap.add_argument("--json", type=Path)
    args = ap.parse_args(argv)
    root = args.root or default_root()
    results = [diff_language(lang, root, args.limit) for lang in args.lang]
    for r in results:
        c = r["cells"]
        by = collections.Counter(v["status"] for v in c.values())
        print(
            f"## {r['lang']}: {r['files']} files ({r['skipped_large']} too large), {len(c)} cells with hits: {dict(by)}"
        )
        for fam, v in c.items():
            if v["status"] not in ("ok", "thin"):
                print(
                    f"  {fam:28s} {v['status']:6s} engine {v['hits_engine']:6d} parser-code {v['hits_parser_code']:6d} leak {v['leak_rate']:.3f} lost {v['lost_rate']:.3f}  {v['worst_files']}"
                )
    if args.json:
        args.json.write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
