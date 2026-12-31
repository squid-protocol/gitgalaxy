"""`structural_boundaries` does not read a string literal, in every string-masked language (#9640).

`test_string_mask_default.py` pins the family for python, javascript and c. This file pins the whole class: every language in
`STRING_MASKED_LANGS` that has a `structural_boundaries` rule gets one string-literal probe (the language's own boundary
keyword inside a quoted value, with no other boundary keyword on the line, counts 0) and one code probe (the bare keyword
counts at least 1), so a masking that blanks everything cannot pass. The languages outside `STRING_MASKED_LANGS` that still
read a quoted value are pinned as a known set, so a new one, or a fixed one, shows up here.

The string probes come from `test_string_mask_planned_debt_9640.PROBES` with the marker swapped for a boundary keyword;
`PROBE_OVERRIDES` replaces the probe where the surrounding statement is itself a boundary (`SELECT 'x'`, `let x = "x"`).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_string_mask_default import _hits
from test_string_mask_planned_debt_9640 import PROBES, T

from gitgalaxy.standards import string_evidence as se
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

FAMILY = "structural_boundaries"

# A boundary keyword the language's rule reads; every other language uses `return`.
KEYWORD = {
    "abap": "DATA",
    "css": "@keyframes",
    "db2_sql": "SELECT",
    "dockerfile": "WORKDIR",
    "elixir": "defmodule",
    "erlang": "-module",
    "fortran": "PROGRAM",
    "hcl": "resource",
    "hlasm": "DS",
    "julia": "module",
    "livecode": "put",
    "makefile": "endif",
    "nim": "proc",
    "objective-c": "@interface",
    "pli": "BEGIN",
    "postgresql": "SELECT",
    "r": "library",
    "rexx": "RETURN",
    "scheme": "let",
    "sqlite": "SELECT",
    "bms": "END",
    "csd": "ADD GROUP",
    "m4": "AC_REQUIRE",
    "html": "<div>",
    "yacc": "%token",
    "yaml": "steps:",
    "cobol": "STOP RUN",
    "fsharp": "let",
    "haskell": "module",
    "ocaml": "let",
    "assembly": "push",
}

# language -> (a source whose only boundary keyword is inside a literal, a source with the bare keyword); `KW` is the keyword
PROBE_OVERRIDES: dict[str, tuple[str, str]] = {
    "abap": ("WRITE 'KW'.\n", "DATA x.\n"),
    "db2_sql": ("VALUES 'KW';\n", "SELECT x\n"),
    "postgresql": ("VALUES 'KW';\n", "SELECT x\n"),
    "sqlite": ("VALUES 'KW';\n", "SELECT x\n"),
    "livecode": ('answer "KW"\n', "put x\n"),
    "makefile": ('\t@echo "KW"\n', "endif\n"),
    "pli": ("X = 'KW';\n", "BEGIN;\n"),
    "elixir": ('x = "KW"\n', "defmodule X do\n"),
    "fortran": ('x = "KW"\n', "PROGRAM X\n"),
    "fsharp": ('printfn "KW"\n', "let x = 1\n"),
    "haskell": ('x = "KW"\n', "module X where\n"),
    "hlasm": ("&X SETC 'KW'\n", "X DS 0H\n"),
    "jcl": ("//* 'KW'\n", "//D DD DSN=A\n"),
    "bms": ("  DFHMDF INITIAL='KW'\n", "  END\n"),
    "csd": (" DEFINE FILE(A) GROUP(G) DESCRIPTION('KW')\n", " ADD GROUP(G) LIST(L)\n"),
    "m4": ('echo "KW"\n', "AC_REQUIRE([X])\n"),
    "agc_assembly": ("\t\t# KW\n", "\t\tTC\tQ\n"),
    "julia": ('x = "KW"\n', "module X\n"),
    "nim": ('x = "KW"\n', "proc f()\n"),
    "ocaml": ('print_string "KW"\n', "let x = 1\n"),
    "r": ('x <- "KW"\n', "library(x)\n"),
}

# Outside STRING_MASKED_LANGS with the rule: no verified literal shield yet.
UNMASKED_GAPS = frozenset({"clist", "easytrieve"})


def _probe(lang: str) -> tuple[str, str]:
    kw = KEYWORD.get(lang, "return")
    if lang in PROBE_OVERRIDES:
        string_src, code_src = PROBE_OVERRIDES[lang]
        return string_src.replace("KW", kw), code_src
    return PROBES[lang][0].replace(T, kw), kw + "\n"


def _has_rule(lang: str) -> bool:
    return (LANGUAGE_DEFINITIONS[lang].get("rules") or {}).get(FAMILY) is not None


def _cases() -> list[str]:
    return sorted(lang for lang in PROBES if _has_rule(lang))


@pytest.mark.parametrize("lang", _cases())
def test_a_boundary_keyword_in_a_string_is_not_a_hit_but_bare_code_is(lang):
    string_src, code_src = _probe(lang)
    assert _hits(lang, FAMILY, string_src) == 0
    assert _hits(lang, FAMILY, code_src) >= 1


def test_every_masked_language_with_the_rule_has_a_probe():
    masked = {lang for lang in se.STRING_MASKED_LANGS if lang in LANGUAGE_DEFINITIONS and _has_rule(lang)}
    assert masked - set(PROBES) == set()
    assert set(PROBE_OVERRIDES) <= masked


def test_the_unmasked_languages_with_the_rule_are_the_known_gaps():
    unmasked = {lang for lang in LANGUAGE_DEFINITIONS if lang not in se.STRING_MASKED_LANGS and _has_rule(lang)}
    assert unmasked == UNMASKED_GAPS
