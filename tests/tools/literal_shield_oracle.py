#!/usr/bin/env python3
"""Validate the per-language literal shields (`gitgalaxy/core/literal_shields.py`) against tree-sitter on the pinned corpus.

    python tests/tools/literal_shield_oracle.py --lang ruby shell --json OUT.json          # agreement with tree-sitter
    python tests/tools/literal_shield_oracle.py --lang ruby --stream code                   # on the engine's code stream
    python tests/tools/literal_shield_oracle.py --lang ruby --ab OUT.json                   # engine A/B + blank-nothing mutant

Agreement. For every file of the language in language-crucible (the pinned tag, `LANGUAGE_CRUCIBLE_PATH`) that
tree-sitter can parse, the set of characters the shield classes as literal (delimiters and interior; comments and
interpolation-hole delimiters are not literals) is compared with the characters tree-sitter calls a string, char, regex
or heredoc node, minus its interpolation holes. Reported per language: files compared, bytes in either set, agreement
= |both| / |either| (Jaccard, so empty files do not inflate it; whitespace is not compared: blanking a space or a newline changes nothing a rule can see), false positives (shield only), false negatives
(tree-sitter only), per-file minimum, and the largest disagreement runs with the text so a human can say who is right.
No oracle (owner 2026-11-30, policy (a)). A language tree-sitter has no grammar for (`NO_ORACLE`: pli, rexx, abap,
hlasm, easytrieve, clist) is validated by its traps and a hand read: `--sample N --seed S` prints N random shielded
literals from the engine's code stream of the corpus files, each with its line, for a person to mark right or wrong.

`--stream code` runs both the shield and tree-sitter on `Prism.split_streams()`'s code stream (comments already removed),
the text the engine really shields; the default `raw` runs both on the file as written.

A/B. `--ab` runs the real pipeline (`StructuralExtractor.splice`) three ways per file: the language NOT string-masked (A),
masked with the shield (B) and masked with a shield that blanks nothing (the mutant, M). A - B is the hits the shield
drops (in-string hits); the mutant must report A - M == 0 and the real shield > 0 (a validation tool that cannot tell the
two apart measures nothing). Per-family totals are the dry run of what a re-bless would move.
"""

from __future__ import annotations

import argparse
import collections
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

from gitgalaxy.core import detector, literal_shields  # noqa: E402
from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.core.prism import Prism  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.standards import string_evidence as se  # noqa: E402
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

MAX_BYTES = 400_000
EXCLUDE = frozenset({"indent_tabs", "indent_spaces"})

# lang -> (tree-sitter grammar, node types that are a literal, node types inside one that are code (holes))
TS: dict[str, tuple[str, frozenset[str], frozenset[str]]] = {
    "ruby": (
        "ruby",
        frozenset(
            {
                "string",
                "heredoc_body",
                "regex",
                "string_array",
                "symbol_array",
                "subshell",
                "delimited_symbol",
                "character",
            }
        ),
        frozenset({"interpolation"}),
    ),
    "shell": (
        "bash",
        frozenset({"string", "raw_string", "ansi_c_string", "heredoc_body", "translated_string"}),
        frozenset({"command_substitution", "expansion", "arithmetic_expansion"}),
    ),
    "perl": (
        "perl",
        frozenset(
            {
                "string_literal",
                "interpolated_string_literal",
                "command_string",
                "quoted_word_list",
                "match_regexp",
                "substitution_regexp",
                "transliteration_expression",
                "quoted_regexp",
                "heredoc_content",
            }
        ),
        frozenset(),
    ),
    "r": ("r", frozenset({"string"}), frozenset()),
    "julia": (
        "julia",
        frozenset(
            {
                "string_literal",
                "prefixed_string_literal",
                "command_literal",
                "prefixed_command_literal",
                "character_literal",
            }
        ),
        frozenset({"string_interpolation"}),
    ),
    "lua": ("lua", frozenset({"string"}), frozenset()),
    "powershell": (
        "powershell",
        frozenset(
            {
                "expandable_string_literal",
                "expandable_here_string_literal",
                "verbatim_string_characters",
                "verbatim_here_string_characters",
            }
        ),
        frozenset({"sub_expression"}),
    ),
    "elixir": (
        "elixir",
        frozenset({"string", "charlist", "sigil", "quoted_atom", "quoted_keyword", "char"}),
        frozenset({"interpolation"}),
    ),
    "erlang": ("erlang", frozenset({"string", "char"}), frozenset()),
    "haskell": ("haskell", frozenset({"string", "char"}), frozenset()),
    "ocaml": ("ocaml", frozenset({"string", "quoted_string", "character"}), frozenset()),
    "fsharp": (
        "fsharp",
        frozenset({"string", "verbatim_string", "triple_quoted_string", "char", "bytearray", "interpolated_string"}),
        frozenset({"interpolation"}),
    ),
    "scheme": ("scheme", frozenset({"string", "character"}), frozenset()),
    "matlab": ("matlab", frozenset({"string"}), frozenset()),
    "nim": (
        "nim",
        frozenset({"str_lit", "triplestr_lit", "generalized_str_lit", "char_lit", "interpolated_str_lit"}),
        frozenset(),
    ),
    "crystal": (
        "crystal",
        frozenset({"string", "char", "regex", "command", "heredoc_body"}),
        frozenset({"interpolation"}),
    ),
    "tcl": ("tcl", frozenset({"quoted_word"}), frozenset({"command_substitution"})),
    "cobol": ("cobol", frozenset({"string", "x_string", "n_string", "h_string"}), frozenset()),
    "fortran": ("fortran", frozenset({"string_literal"}), frozenset()),
    "ada": ("ada", frozenset({"string_literal", "character_literal"}), frozenset()),
    # tree-sitter-sql (one grammar for every dialect): a string constant is a `literal` node, as are numbers, NULL, TRUE and,
    # in a select list, a `"quoted identifier"`; `TS_NODE_TEXT` keeps only the `literal`s that begin with a (prefixed) quote.
    # A `$$` function body is parsed as statements (code), as the shield reads it.
    "sqlite": ("sql", frozenset({"literal"}), frozenset()),
    "postgresql": ("sql", frozenset({"literal"}), frozenset()),
    "db2_sql": ("sql", frozenset({"literal"}), frozenset()),
    # ---- batch 2 ----
    "hcl": (
        "hcl",
        frozenset({"string_lit", "quoted_template", "heredoc_template"}),
        frozenset(
            {
                "template_interpolation",
                "template_if_intro",
                "template_else_intro",
                "template_if_end",
                "template_for_start",
                "template_for_end",
            }
        ),
    ),
    "css": ("css", frozenset({"string_value"}), frozenset()),
    # a block scalar (`run: |`) is NOT compared: it is an embedded program, left as code on purpose (literal-shield-validation.md)
    "yaml": ("yaml", frozenset({"single_quote_scalar", "double_quote_scalar"}), frozenset()),
    "nix": ("nix", frozenset({"string_expression", "indented_string_expression"}), frozenset({"interpolation"})),
    # weak oracles (owner 2026-11-30: traps + a 30-literal hand-read decide): tree-sitter-dockerfile does not lex the shell
    # of a RUN step, tree-sitter-make has no string node at all, tree-sitter-asm fails on most of the corpus
    "dockerfile": (
        "dockerfile",
        frozenset({"double_quoted_string", "single_quoted_string", "json_string", "heredoc_block"}),
        frozenset({"expansion"}),
    ),
    "makefile": ("make", frozenset(), frozenset()),
    "assembly": ("asm", frozenset({"string"}), frozenset()),
}
# lang -> the text a node of `TS[lang][1]` must start with to count as a literal (grammars whose literal node is wider)
_SQL_STRING_NODE = re.compile(rb"(?:[Gg][Xx]|[Uu][Xx]|[Uu]&|[EeXxBbNnGg])?'")
# lang -> parent node types whose literal children are NAMES, not strings (left out of the comparison): an hcl block label
# (`resource "aws_sns_topic" "x" {`) is a name the shield keeps as code (`f_hcl_label`), as every hcl rule reads it.
TS_SKIP_PARENT: dict[str, frozenset[str]] = {"hcl": frozenset({"block"})}
TS_NODE_TEXT: dict[str, re.Pattern[bytes]] = {
    "sqlite": _SQL_STRING_NODE,
    "postgresql": _SQL_STRING_NODE,
    "db2_sql": _SQL_STRING_NODE,
}
# Files where the disagreement was read by hand and tree-sitter is the one that is wrong (kept in every number above; the
# "excl_reviewed" figure leaves them out so a reader can see what the rest looks like). path suffix -> why.
TS_DEFECTS: dict[str, dict[str, str]] = {
    "perl": {"spamassassin/PerMsgStatus.pm": "reads `$/` in `s/[...]*$//;` as the variable and runs the substitution on past its delimiter"},
    "shell": {
        "moby/check-config.sh": "parse error on `$(wrap_color '(...)' ...)`; `bash -n` accepts the file, the shield's longest literal there is 2 lines",
        "linux/multisound.sh": "does not see the heredoc body after `<< 'SHAR_EOF' > file &&`",
        "curl/appveyor.sh": "does not see `'Release'` inside `[[ x = *'Release'* ]]` as a quoted string",
    },
    "fortran": {"wrf_physics/phys_module_firebrand_spotting_mpi.F": 'the file name of an `INCLUDE "mpif.h"` line is a character literal (Fortran 2018 6.4); the grammar has no string node there'},
    "haskell": {"xmonad_core/src_XMonad_Core.hs": "does not see the string in the `#else` branch of a CPP `#if`, nor the one in a `{-# DEPRECATED ... #-}` pragma"},
}  # fmt: skip
# Files tree-sitter never finishes parsing (the grammar's external scanner loops; its progress callback is never called,
# so the parse can not be interrupted in-process). Skipped by the agreement run and counted as `files_ts_hang`; the
# shield's literals in them were read by hand instead. Found with a per-file 20 s subprocess timeout on both packs.
TS_HANGS: dict[str, tuple[str, ...]] = {
    "cobol": tuple(
        f"cobol/cobrix/{n}"
        for n in (
            "companies_copybook.cpy", "copybook_codec.cob", "multisegment.cob", "raw_file.cob", "test11_copybook.cob",
            "test13b_vrl_file_headers.cob", "test14_copybook.cob", "test15_copybook.cob", "test1_copybook.cob",
            "test1a_copybook.cob", "test2_copybook.cob", "test4_copybook.cob", "test5_copybook.cob", "test5d_copybook.cob",
        )
    ),
}  # fmt: skip
LANG_SUFFIXES: dict[str, tuple[str, ...]] = {
    "ruby": (".rb",), "shell": (".sh", ".sh_2", ".bash"), "perl": (".pm", ".pl", ".PL", ".t"), "r": (".R", ".r"),
    "julia": (".jl",), "lua": (".lua",), "powershell": (".ps1", ".psm1", ".psd1"), "elixir": (".ex", ".exs"),
    "erlang": (".erl", ".hrl"), "haskell": (".hs",), "ocaml": (".ml", ".mli"), "fsharp": (".fs", ".fsx", ".fsi"),
    "scheme": (".ss", ".rkt", ".scm"), "matlab": (".m",), "nim": (".nim",), "crystal": (".cr",), "tcl": (".tcl", ".test"),
    "cobol": (".cbl", ".CBL", ".cob", ".cpy", ".CPY"), "fortran": (".f90", ".F", ".f", ".F90", ".for"), "ada": (".adb", ".ads"),
    "livecode": (".livecodescript", ".lcb", ".lc", ".livecode"),
    "sqlite": (".sql",), "postgresql": (".sql",), "db2_sql": (".sql", ".ddl"),
    # batch 2, no tree-sitter grammar (owner 2026-11-30: traps + 30 hand-read literals, `literal_shield_sample.py`); `--ab` only.
    # zscript / acs have no language-crucible dir: pass `--root` at a tree holding `zscript/` and `acs/` (GZDoom wadsrc .zs files).
    "yacc": (".y", ".l"), "zscript": (".zs",), "acs": (".acs",),
    "hcl": (".tf",), "css": (".css",), "yaml": (".yml", ".yaml"), "nix": (".nix",), "dockerfile": (".Dockerfile",),
    "makefile": (".mk",), "assembly": (".S", ".s", ".asm", ".inc"),
}  # fmt: skip
# file NAMES (no suffix) that belong to a language: `Makefile`, `ports_unix_Makefile`, `Dockerfile`
LANG_NAME_ENDS: dict[str, tuple[str, ...]] = {"makefile": ("Makefile", "makefile"), "dockerfile": ("Dockerfile",)}


# languages with no tree-sitter grammar in the pack: `--ab`, `--decoy` and `--sample` only (policy (a), 2026-11-30)
NO_ORACLE: dict[str, tuple[str, ...]] = {
    "pli": (".pli", ".pl1", ".plinc"), "rexx": (".rexx", ".exec", ".cmd"), "abap": (".abap",),
    "hlasm": (".asm", ".hlasm", ".mac"), "easytrieve": (".ezt", ".ezp"), "clist": (".clist",),
}  # fmt: skip
LANG_SUFFIXES.update(NO_ORACLE)


def default_root() -> Path:
    import os

    sys.path.insert(0, str(REPO_ROOT / "tests"))
    import _crucible_pin

    env = os.environ.get(_crucible_pin.PATH_ENV)
    return (Path(env) if env else REPO_ROOT.parent / "language-crucible") / "data"


def corpus_files(root: Path, lang: str) -> list[Path]:
    return sorted(
        p
        for p in (root / lang).rglob("*")
        if p.is_file()
        and (p.suffix in LANG_SUFFIXES[lang] or p.name.endswith(LANG_NAME_ENDS.get(lang, ("\0",))))
        and p.stat().st_size <= MAX_BYTES
    )


def ts_literal_chars(parser: Any, lang: str, text: str) -> tuple[bytearray, bool]:
    """1 where tree-sitter has a literal character (a string node minus its code holes), per CHARACTER of `text`."""
    _g, kinds, holes = TS[lang]
    data = text.encode("utf-8")
    ascii_only = len(data) == len(text)
    marks = bytearray(len(data))
    root = parser.parse(data).root_node
    stack = [root]
    nodes = []
    while stack:
        n = stack.pop()
        if (
            n.type in kinds
            and (lang not in TS_NODE_TEXT or TS_NODE_TEXT[lang].match(data, n.start_byte))
            and not (n.parent is not None and n.parent.type in TS_SKIP_PARENT.get(lang, ()))
        ):
            nodes.append(n)
        stack.extend(n.children)
    nodes.sort(key=lambda n: n.start_byte)
    for n in nodes:
        marks[n.start_byte : n.end_byte] = b"\x01" * (n.end_byte - n.start_byte)
        kids = list(n.children)
        while kids:
            k = kids.pop()
            if k.type in holes:
                marks[k.start_byte : k.end_byte] = b"\x00" * (k.end_byte - k.start_byte)
            else:
                kids.extend(k.children)
    if (
        lang == "perl"
    ):  # tree-sitter-perl has no interpolation-hole node: take `@{ ... }` / `${ expr }` blocks out by text
        for n in nodes:
            if n.type in (
                "interpolated_string_literal",
                "match_regexp",
                "substitution_regexp",
                "quoted_regexp",
                "command_string",
            ):
                _perl_block_holes(data, marks, n.start_byte, n.end_byte)
    if ascii_only:
        return marks, bool(root.has_error)
    out = bytearray(len(text))
    b = 0
    for i, ch in enumerate(text):
        out[i] = marks[b]
        b += len(ch.encode("utf-8"))
    return out, bool(root.has_error)


_PERL_BLOCK = re.compile(rb"[$@]\{")
_PERL_SIMPLE = re.compile(rb"[$@]\{\s*\^?\w+\s*\}")


def _perl_block_holes(data: bytes, marks: bytearray, a: int, b: int) -> None:
    """Inside a tree-sitter string span, a `${...}` / `@{...}` block that is not a plain `${name}` is code: unmark it."""
    for m in _PERL_BLOCK.finditer(data, a, b):
        i = m.start()
        if not marks[i] or _PERL_SIMPLE.match(data, i):
            continue
        depth, j = 1, m.end()
        while j < len(data) and depth:
            depth += (data[j] == 0x7B) - (data[j] == 0x7D)
            j += 1
        marks[i + 2 : j - 1] = b"\x00" * max(0, j - 1 - (i + 2))
        marks[i : i + 2] = b"\x00\x00"
        marks[j - 1 : j] = b"\x00"


def _cobol_continued_literal_lines(text: str) -> list[int]:
    """0/1 per character: 1 on a line that is part of a continued COBOL literal (a `-` in the indicator area, column 7, and
    the last code line before it). tree-sitter-cobol gives such a literal no string node except its final segment."""
    out = [0] * len(text)
    lines = text.split("\n")
    starts, pos = [], 0
    for ln in lines:
        starts.append(pos)
        pos += len(ln) + 1
    hit: set[int] = set()
    for k, ln in enumerate(lines):
        if len(ln) > 6 and ln[6] == "-":
            hit.add(k)
            j = k - 1
            while j >= 0 and (len(lines[j]) < 7 or lines[j][6] in "*/" or not lines[j][7:].strip()):
                j -= 1
            if j >= 0:
                hit.add(j)
    for k in hit:
        out[starts[k] : starts[k] + len(lines[k])] = [1] * len(lines[k])
    return out


# lang -> (why, per-character 0/1 of the text a reviewed tree-sitter defect CLASS covers). Read by hand: the shield is right
# there. The `agreement_error_free_excl_defect_lines` figure leaves those characters out (every other figure keeps them).
TS_DEFECT_LINES: dict[str, tuple[str, Callable[[str], list[int]]]] = {
    "cobol": (
        (
            "a nonnumeric literal continued onto the next line (`-` in column 7, ISO 1989 continuation): tree-sitter-cobol "
            "makes only the final segment a string node; the opening segment and every middle one get none"
        ),
        _cobol_continued_literal_lines,
    ),
}


def compare_text(
    parser: Any, lang: str, text: str, skip: list[int] | None = None
) -> tuple[int, int, int, list[tuple[int, int, str]], bool]:
    """(both, shield-only, ts-only, runs) for one text; `runs` are the disagreement runs (start, end, 'fp'|'fn').
    `skip`: per character, 1 = leave out of the comparison (a reviewed tree-sitter defect class, `TS_DEFECT_LINES`)."""
    mask = literal_shields.literal_mask(text, lang)
    assert mask is not None
    ts, ts_error = ts_literal_chars(parser, lang, text)
    both = fp = fn = 0
    runs: list[tuple[int, int, str]] = []
    cur: tuple[int, str] | None = None
    for i, (m, t) in enumerate(zip(mask, ts, strict=True)):
        if text[i].isspace() or (skip is not None and skip[i]):
            kind = None  # whitespace: blanking it changes nothing a rule can see
        else:
            mine = m in (literal_shields.MASK_DELIM, literal_shields.MASK_STRING)
            if mine and t:
                both += 1
                kind = None
            elif mine:
                fp += 1
                kind = "fp"
            elif t:
                fn += 1
                kind = "fn"
            else:
                kind = None
        if cur is not None and kind != cur[1]:
            runs.append((cur[0], i, cur[1]))
            cur = None
        if kind and cur is None:
            cur = (i, kind)
    if cur is not None:
        runs.append((cur[0], len(text), cur[1]))
    return both, fp, fn, runs, ts_error


def _snip(text: str, a: int, b: int, pad: int = 30) -> str:
    return text[max(0, a - pad) : min(len(text), b + pad)].replace("\n", "\\n")[: 200 + 2 * pad]


def agreement(lang: str, root: Path, stream: str = "raw", limit: int | None = None) -> dict[str, Any]:
    parser = family_oracle_ts.get_parser(TS[lang][0])
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    files = corpus_files(root, lang)[:limit]
    tot = collections.Counter()
    per_file: list[dict[str, Any]] = []
    dis: list[dict[str, Any]] = []
    t0 = time.time()
    for path in files:
        if any(str(path).endswith(h) for h in TS_HANGS.get(lang, ())):
            tot.update(
                ts_hang_files=1
            )  # tree-sitter never returns on it: no oracle for this file (shield read by hand)
            continue
        text = read_source(path).text
        if stream == "code":
            text = prism.split_streams(text, lang)["code_stream"]
        both, fp, fn, runs, ts_error = compare_text(parser, lang, text)
        tot.update(both=both, fp=fp, fn=fn, files=1)
        if lang in TS_DEFECT_LINES and not ts_error:
            xb, xfp, xfn, _r, _e = compare_text(parser, lang, text, TS_DEFECT_LINES[lang][1](text))
            tot.update(x_both=xb, x_fp=xfp, x_fn=xfn)
        if ts_error:
            tot.update(err_files=1, err_both=both, err_fp=fp, err_fn=fn)
        rel = str(path.relative_to(root))
        union = both + fp + fn
        per_file.append(
            {
                "file": rel,
                "both": both,
                "fp": fp,
                "fn": fn,
                "agree": (both / union) if union else 1.0,
                "ts_error": ts_error,
            }
        )
        for a, b, k in runs:
            dis.append(
                {
                    "ts_parse_error": ts_error,
                    "file": rel,
                    "line": text.count("\n", 0, a) + 1,
                    "kind": k,
                    "len": b - a,
                    "text": _snip(text, a, b),
                }
            )
    union = tot["both"] + tot["fp"] + tot["fn"]
    skip = TS_DEFECTS.get(lang, {})
    kept = [f for f in per_file if not any(f["file"].endswith(k) for k in skip)]
    kb, kfp, kfn = (sum(f[x] for f in kept) for x in ("both", "fp", "fn"))
    clean = (tot["both"] - tot["err_both"], tot["fp"] - tot["err_fp"], tot["fn"] - tot["err_fn"])
    clean_union = sum(clean)
    dis.sort(key=lambda d: -d["len"])
    per_file.sort(key=lambda f: f["agree"])
    return {
        "lang": lang,
        "stream": stream,
        "files": tot["files"],
        "bytes_both": tot["both"],
        "false_positive_bytes": tot["fp"],
        "false_negative_bytes": tot["fn"],
        "agreement": (tot["both"] / union) if union else 1.0,
        "files_ts_parse_error": tot["err_files"],
        "files_ts_hang": tot["ts_hang_files"],
        "agreement_excl_reviewed": (kb / (kb + kfp + kfn)) if (kb + kfp + kfn) else 1.0,
        "reviewed_ts_defects": skip,
        "agreement_error_free_files": (clean[0] / clean_union) if clean_union else 1.0,
        "agreement_error_free_excl_defect_lines": (
            tot["x_both"] / (tot["x_both"] + tot["x_fp"] + tot["x_fn"])
            if lang in TS_DEFECT_LINES and tot["x_both"] + tot["x_fp"] + tot["x_fn"]
            else None
        ),
        "error_free_excl_defect_lines_fp_fn": (tot["x_fp"], tot["x_fn"]) if lang in TS_DEFECT_LINES else None,
        "reviewed_ts_defect_lines": TS_DEFECT_LINES[lang][0] if lang in TS_DEFECT_LINES else None,
        "error_free_fp_bytes": clean[1],
        "error_free_fn_bytes": clean[2],
        "worst_files": per_file[:5],
        "files_detail": per_file,
        "files_below_99": sum(1 for f in per_file if f["agree"] < 0.99),
        "disagreements": dis[:25],
        "seconds": round(time.time() - t0, 1),
    }


# --- engine A/B and the blank-nothing mutant ------------------------------------------------------------------------


def _equations(prism: Prism, lang: str, src: str) -> dict[str, int]:
    ref = prism.split_streams(src, lang)
    ext = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    res = ext.splice(code_stream=ref["code_stream"], comment_stream=ref["comment_stream"], raw_content=src)
    return {
        k: int(v) for k, v in (res.get("equations") or {}).items() if isinstance(v, int | float) and k not in EXCLUDE
    }


class _Mode:
    """Patch the string-mask set for one run: 'off' (not masked), 'real' (the shield) or 'mutant' (a shield that blanks nothing)."""

    def __init__(self, lang: str, mode: str):
        self.lang, self.mode = lang, mode

    def __enter__(self) -> None:
        self.saved = (se.STRING_MASKED_LANGS, detector.LITERAL_SHIELD_LANGS, literal_shields.shield_literals)
        if self.mode == "off":  # before the change: the language is neither string-masked nor routed to its own shield
            se.STRING_MASKED_LANGS = se.STRING_MASKED_LANGS - {self.lang}
            detector.LITERAL_SHIELD_LANGS = detector.LITERAL_SHIELD_LANGS - {self.lang}
        else:
            se.STRING_MASKED_LANGS = se.STRING_MASKED_LANGS | {self.lang}
            detector.LITERAL_SHIELD_LANGS = detector.LITERAL_SHIELD_LANGS | {self.lang}
        if self.mode == "mutant":
            literal_shields.shield_literals = lambda code, _lang: code  # type: ignore[assignment]

    def __exit__(self, *a: object) -> None:
        se.STRING_MASKED_LANGS, detector.LITERAL_SHIELD_LANGS, literal_shields.shield_literals = self.saved


def ab(lang: str, root: Path, limit: int | None = None) -> dict[str, Any]:
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    files = corpus_files(root, lang)[:limit]
    tot: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for path in files:
        text = read_source(path).text
        eq = {}
        for mode in ("off", "real", "mutant"):
            with _Mode(lang, mode):
                eq[mode] = _equations(prism, lang, text)
        for fam in set(eq["off"]) | set(eq["real"]) | set(eq["mutant"]):
            a, b, m = eq["off"].get(fam, 0), eq["real"].get(fam, 0), eq["mutant"].get(fam, 0)
            t = tot[fam]
            t["A"] += a
            t["B_real"] += b
            t["B_mutant"] += m
            t["dropped_real"] += max(a - b, 0)
            t["added_real"] += max(b - a, 0)
            t["dropped_mutant"] += max(a - m, 0)
    cells = {f: dict(c) for f, c in sorted(tot.items()) if c["A"] or c["B_real"]}
    return {
        "lang": lang,
        "files": len(files),
        "dropped_real": sum(c["dropped_real"] for c in cells.values()),
        "dropped_mutant": sum(c["dropped_mutant"] for c in cells.values()),
        "added_real": sum(c["added_real"] for c in cells.values()),
        "families_moved": {
            f: c["dropped_real"] - c["added_real"] for f, c in cells.items() if c["dropped_real"] != c["added_real"]
        },
        "cells": cells,
    }


def decoy(lang: str, baseline_copy: Path) -> dict[str, Any]:
    """The decoy protocol's G6a string gate (`family_decoy_runner.test_cell`) for `lang`, not masked vs masked.

    Runs on a COPY of the baseline (`baseline_copy`, only read for the preferred trigger keywords); nothing is written.
    G6a `string_counts` must go true -> false for every cell whose trigger fires on the bare string; the other gates must not move."""
    from tests.tools import family_decoy_runner as fdr

    existing = fdr.fvc.load_decoys(baseline_copy)
    runs = {}
    for mode in ("off", "real"):
        with _Mode(lang, mode):
            runs[mode], _ = fdr.run_decoys([lang], existing_decoys=existing)
    off, real = runs["off"].get(lang, {}), runs["real"].get(lang, {})
    flipped = [
        f for f, c in real.items() if off.get(f, {}).get("string_counts") is True and c.get("string_counts") is False
    ]
    still = [f for f, c in real.items() if c.get("string_counts") is True]
    other = [
        f
        for f, c in real.items()
        for g in ("comment", "block_comment", "inline_comment", "ident_boundary", "string_comment_boundary")
        if off.get(f, {}).get(g) != c.get(g)
    ]
    return {
        "lang": lang,
        "cells": len(real),
        "g6a_true_before": sum(1 for c in off.values() if c.get("string_counts") is True),
        "g6a_true_after": len(still),
        "g6a_flipped": len(flipped),
        "g6a_still_true": still,
        "other_gates_moved": sorted(set(other)),
    }


def literal_spans(mask: bytearray) -> list[tuple[int, int]]:
    """Maximal runs of literal characters (delimiter or interior; not comments, not holes)."""
    spans: list[tuple[int, int]] = []
    a = -1
    for k, v in enumerate(mask):
        lit = v in (literal_shields.MASK_DELIM, literal_shields.MASK_STRING)
        if lit and a < 0:
            a = k
        elif not lit and a >= 0:
            spans.append((a, k))
            a = -1
    if a >= 0:
        spans.append((a, len(mask)))
    return spans


def sample(lang: str, root: Path, n: int, seed: int) -> dict[str, Any]:
    """`n` random shielded literals (seeded) from the code stream of every corpus file, each with its line(s), for
    a hand read: the bar for a language with no tree-sitter oracle (policy (a))."""
    import random

    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    pool: list[tuple[str, int, str, str]] = []
    files = corpus_files(root, lang)
    for path in files:
        code = prism.split_streams(read_source(path).text, lang)["code_stream"]
        mask = literal_shields.literal_mask(code, lang)
        if mask is None:
            continue
        for a, b in literal_spans(mask):
            la = code.rfind("\n", 0, a) + 1
            lb = code.find("\n", b)
            line = code[la : len(code) if lb < 0 else lb]
            pool.append((str(path.relative_to(root)), code.count("\n", 0, a) + 1, code[a:b], line))
    picked = random.Random(seed).sample(pool, min(n, len(pool)))
    return {"lang": lang, "files": len(files), "literals": len(pool), "seed": seed, "sample": picked}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lang", nargs="+", default=sorted(TS), choices=sorted(set(TS) | set(LANG_SUFFIXES)))
    ap.add_argument("--root", type=Path)
    ap.add_argument("--stream", choices=("raw", "code"), default="raw")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--ab", type=Path, help="run the engine A/B + mutant and write JSON here")
    ap.add_argument(
        "--decoy", type=Path, help="run the decoy G6a string gate; the baseline COPY to read (never written)"
    )
    ap.add_argument("--sample", type=int, help="print N random shielded literals for a hand read (no-oracle languages)")
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args(argv)
    root = args.root or default_root()
    out = []
    for lang in args.lang:
        if args.sample:
            r = sample(lang, root, args.sample, args.seed)
            print(f"{lang}: files={r['files']} literals={r['literals']} seed={r['seed']}")
            for k, (f, ln, lit, line) in enumerate(r["sample"], 1):
                print(f"{k:3} {f}:{ln}\n    literal: {lit!r}\n    line:    {line.strip()!r}")
        elif args.decoy:
            r = decoy(lang, args.decoy)
            print(
                f"{lang}: cells={r['cells']} G6a true before={r['g6a_true_before']} after={r['g6a_true_after']} flipped={r['g6a_flipped']} still true={r['g6a_still_true']} other gates moved={r['other_gates_moved']}",
                flush=True,
            )
        elif args.ab:
            r = ab(lang, root, args.limit)
            print(
                f"{lang}: files={r['files']} dropped_real={r['dropped_real']} dropped_mutant={r['dropped_mutant']} added_real={r['added_real']}",
                flush=True,
            )
        elif lang not in TS:
            print(
                f"{lang}: no tree-sitter grammar; use --ab, or tests/tools/literal_shield_sample.py for the hand-read",
                flush=True,
            )
            continue
        else:
            r = agreement(lang, root, args.stream, args.limit)
            print(
                f"{lang}[{args.stream}]: files={r['files']} (ts parse errors in {r['files_ts_parse_error']}, ts hangs skipped {r['files_ts_hang']}) agree={r['agreement']:.4%} error-free-files agree={r['agreement_error_free_files']:.4%} excl-reviewed-ts-defects agree={r['agreement_excl_reviewed']:.4%} (fp={r['error_free_fp_bytes']} fn={r['error_free_fn_bytes']}) all-files fp={r['false_positive_bytes']} fn={r['false_negative_bytes']} both={r['bytes_both']} files<99%={r['files_below_99']} {r['seconds']}s"
                + (
                    f" error-free excl reviewed defect lines agree={r['agreement_error_free_excl_defect_lines']:.4%} (fp, fn={r['error_free_excl_defect_lines_fp_fn']})"
                    if r.get("agreement_error_free_excl_defect_lines") is not None
                    else ""
                ),
                flush=True,
            )
        out.append(r)
    target = args.ab or args.json
    if target:
        target.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
