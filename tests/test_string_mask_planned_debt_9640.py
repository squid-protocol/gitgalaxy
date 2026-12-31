"""`planned_debt` (TODO and similar markers) does not read a string literal, in every string-masked language (#9640).

`test_string_mask_default.py` pins the family for python, javascript and c. This file pins the whole class: every language in
`STRING_MASKED_LANGS` that has a `planned_debt` rule gets one string-literal probe (the marker inside a quoted value counts 0)
and one comment probe (the same words in the language's own comment count at least 1), so a masking that blanks everything
cannot pass. The languages outside `STRING_MASKED_LANGS` that still read strings are pinned as a known set (their shield is
not built), so a new one, or a fixed one, shows up here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_string_mask_default import _hits

from gitgalaxy.standards import string_evidence as se
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

T = "TODO HACK FIXME"
_SLASH = (f'String s = "{T}";\n', f"int a; // {T}\n")
_HASH = (f'x = "{T}"\n', f"x = 1 # {T}\n")
_DASH = (f'x = "{T}"\n', f"x = 1 -- {T}\n")
_SQL = (f"SELECT '{T}';\n", f"-- {T}\n")

# language -> (a source whose only marker is inside a string literal, the same marker in a comment)
PROBES: dict[str, tuple[str, str]] = {
    **dict.fromkeys(
        "apex c cpp csharp dart go groovy java javascript kotlin php rust scala solidity swift typescript zig objective-c".split(),
        _SLASH,
    ),
    **dict.fromkeys(
        "python embedded_python elixir ruby perl r julia shell hcl tcl nim crystal dockerfile makefile".split(), _HASH
    ),
    "powershell": (f'$x = "{T}"\n', f"$x = 1 # {T}\n"),
    "yaml": (f'x: "{T}"\n', f"x: 1 # {T}\n"),
    "lua": _DASH,
    "haskell": _DASH,
    "ada": (f'X : String := "{T}";\n', f"X : Integer; -- {T}\n"),
    "erlang": (f'X = "{T}".\n', f"X = 1. % {T}\n"),
    "matlab": (f'x = "{T}";\n', f"x = 1; % {T}\n"),
    "fortran": (f'x = "{T}"\n', f"x = 1 ! {T}\n"),
    "ocaml": (f'let x = "{T}"\n', f"let x = 1 (* {T} *)\n"),
    "fsharp": (f'let x = "{T}"\n', f"let x = 1 (* {T} *)\n"),
    "scheme": (f'(define x "{T}")\n', f"(define x 1) ; {T}\n"),
    "css": (f'a {{ content: "{T}"; }}\n', f"a {{ color: red; }} /* {T} */\n"),
    "cobol": (f'       01 X PIC X(20) VALUE "{T}".\n', f"      * {T}\n"),
    "abap": (f"DATA x TYPE string VALUE '{T}'.\n", f"* {T}\n"),
    "pli": (f"DCL X CHAR(20) INIT('{T}');\n", f"/* {T} */\n"),
    "rexx": (f"x = '{T}'\n", f"/* {T} */\n"),
    "acs": (f"X = '{T}'\n", f"/* {T} */\n"),
    "sqlite": _SQL,
    "postgresql": _SQL,
    "db2_sql": (f"SELECT '{T}' FROM T;\n", f"-- {T}\n"),
    "yacc": (f'%%\nx : "{T}" ;\n', f"/* {T} */\n"),
    "livecode": (f'put "{T}" into x\n', f"-- {T}\n"),
    "zscript": _SLASH,
    "hlasm": (f"X DC C'{T}'\n", f"* {T}\n"),
    "jcl": (f"//S1 EXEC PGM=X,PARM='{T}'\n", f"//* {T}\n"),
    "html": (f'<a title="{T}">x</a>\n', f"<!-- {T} -->\n"),
    "agc_assembly": ("COUNT'EM\tCAF\tBIT13\n", f"\t\tCAF\tBIT13\t# {T}\n"),
    "bms": (f"  DFHMDF POS=(1,1),INITIAL='{T}'\n", f"* {T}\n"),
    "csd": (f" DEFINE FILE(A) GROUP(G) DESCRIPTION('{T}')\n", f"* {T}\n"),
    "m4": (f'echo "{T}"\n', f"dnl {T}\n"),
    "assembly": (f'msg db "{T}"\n', f"; {T}\n"),
}

# No `planned_debt` rule at all (a stated absence): nothing to mask.
NO_RULE = frozenset({"nix"})

# Languages outside STRING_MASKED_LANGS whose `planned_debt` still reads a quoted value: no verified literal shield yet.
UNMASKED_GAPS = frozenset({"clist", "easytrieve"})


def _masked_with_rule() -> list[str]:
    return sorted(
        lang
        for lang in se.STRING_MASKED_LANGS
        if lang in LANGUAGE_DEFINITIONS
        and (LANGUAGE_DEFINITIONS[lang].get("rules") or {}).get("planned_debt") is not None
    )


def test_every_masked_language_with_a_rule_has_a_probe():
    assert set(_masked_with_rule()) - set(PROBES) == set()
    assert set(PROBES) <= set(se.STRING_MASKED_LANGS)
    assert not NO_RULE & set(_masked_with_rule())


@pytest.mark.parametrize("lang", sorted(PROBES))
def test_a_planned_marker_in_a_string_is_not_a_hit_but_one_in_a_comment_is(lang):
    string_src, comment_src = PROBES[lang]
    assert _hits(lang, "planned_debt", string_src) == 0
    assert _hits(lang, "planned_debt", comment_src) >= 1


def test_the_unmasked_languages_with_a_planned_debt_rule_are_the_known_gaps():
    unmasked = {
        lang
        for lang, d in LANGUAGE_DEFINITIONS.items()
        if lang not in se.STRING_MASKED_LANGS and (d.get("rules") or {}).get("planned_debt") is not None
    }
    assert unmasked == UNMASKED_GAPS
