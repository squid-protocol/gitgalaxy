"""`dead_code` (commented-out code) does not read a string literal, in every string-masked language (#9640).

`test_string_mask_default.py` pins the family for python and c. This file pins the whole class: every language in
`STRING_MASKED_LANGS` that has a `dead_code` rule gets one string-literal probe (commented-out code written inside a
quoted value counts 0) and one comment probe (the same text in the language's own comment counts at least 1), so a
masking that blanks everything cannot pass. The languages outside `STRING_MASKED_LANGS` that still read strings are
pinned as a known set (their shield is not built), so a new one, or a fixed one, shows up here.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import family_string_mask_diff as fsmd
from test_string_mask_default import _hits

from gitgalaxy.standards import string_evidence as se
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_C = "if (a == b) { foo(); }"


def _inline(comment: str, code: str = _C, quote: str = '"') -> tuple[str, str]:
    """(code with the commented-out text inside a string, the same text as a comment)"""
    return f"x = {quote}{comment}{code}{quote}\n", f"{comment}{code}\n"


_SLASH = _inline("// ")
_HASH = _inline("# ")
_DASH = _inline("-- ")
_SQL = _inline("-- ", "SELECT a FROM t;", "'")

# language -> (a source whose only commented-out code is inside a string literal, the same text as a comment)
PROBES: dict[str, tuple[str, str]] = {
    **dict.fromkeys(
        "apex c cpp csharp dart fsharp go groovy java javascript kotlin objective-c php rust scala solidity swift "
        "typescript yacc zig zscript acs livecode".split(),
        _SLASH,
    ),
    **dict.fromkeys("crystal embedded_python nim perl powershell python ruby shell tcl".split(), _HASH),
    "lua": _DASH,
    "ada": _DASH,
    "haskell": _inline("-- ", "let x = foo b"),
    "elixir": _inline("# ", "def f(): return foo(b)"),
    "makefile": _inline("# ", "x = foo(b);"),
    "rexx": _inline("-- ", "x = foo(b);"),
    "matlab": _inline("% "),
    "fortran": _inline("! "),
    "abap": _inline("* "),
    "sqlite": _SQL,
    "postgresql": _SQL,
    "db2_sql": _inline("-- ", "SELECT a FROM t;", "'"),
    # line-anchored or keyword-led rules: a probe the rule is known to match (see each rule's own pattern)
    "assembly": ('msg db "; mov eax, 1"\n', "; mov eax, 1\n"),
    "cobol": ('       01 X PIC X(20) VALUE "*> MOVE WS-A TO WS-B.".\n', "       *> MOVE WS-A TO WS-B.\n"),
    "css": ('a { content: "/* .foo {"; }\n', "/* .foo { color: red; } */\n"),
    "dockerfile": ('ENV X="# RUN apt-get update"\n', "# RUN apt-get update\n"),
    "erlang": ('X = "% -export([f/0])."\n', "% -export([f/0]).\n"),
    "hcl": ('x = "# resource \\"a\\" {"\n', '# resource "a" {\n'),
    "hlasm": ("X DC C'* L 1,X'\n", "* L 1,X\n"),
    "jcl": ("//S1 EXEC PGM=X,PARM='//* EXEC PGM=Y'\n", "//* EXEC PGM=Y\n"),
    "html": ('<a title="<!-- <div class=x> -->">x</a>\n', "<!-- <div class=x> -->\n"),
    "agc_assembly": ("COUNT'EM\tCAF\tBIT13\n", "\t\tTC\tQ\t# CA BANKSET\n"),
    "bms": ("  DFHMDF POS=(1,1),INITIAL='* DFHMDF POS=(2,1)'\n", "* DFHMDF POS=(2,1)\n"),
    "csd": (" DEFINE FILE(A) GROUP(G) DESCRIPTION('* DEFINE FILE(B)')\n", "* DEFINE FILE(B)\n"),
    "m4": ('echo "dnl define(x)"\n', "dnl define(x)\n"),
    "julia": ('x = "# println(1)"\n', "# println(1)\n"),
    "ocaml": ('let x = "(* let y = 1"\n', "(* let y = 1 in y *)\n"),
    "pli": ("DCL X CHAR(20) INIT('/* CALL FOO;');\n", "/* CALL FOO; */\n"),
    "r": ('x <- "# print(1)"\n', "# print(1)\n"),
    "scheme": ('(define x "; (define y 1)")\n', "; (define y 1)\n"),
    "yaml": ('x: "# run: make"\n', "# run: make\n"),
}

# A string literal spanning lines whose own line starts with the comment text: the shape the inline probes above cannot
# reach (a comment marker inside one-line quotes is already shielded by the prism). Opener -> closer, in the language's
# own multi-line string syntax; each is verified to count >= 1 on the unmasked engine and 0 on the default one.
_TRIPLE = ('"""', '"""')
_BACKTICK = ("`", "`")
_PLAIN = ('"', '"')
MULTILINE_STRING: dict[str, tuple[str, str]] = {
    **dict.fromkeys("crystal csharp dart elixir java julia kotlin nim scala swift".split(), _TRIPLE),
    **dict.fromkeys("embedded_python go javascript typescript".split(), _BACKTICK),
    **dict.fromkeys(
        "acs apex css db2_sql dockerfile erlang fsharp haskell lua objective-c ocaml perl php pli postgresql "
        "powershell r ruby rust scheme shell solidity sqlite tcl yacc zscript".split(),
        _PLAIN,
    ),
    "c": ('R"(', ')"'),
    "cpp": ('R"(', ')"'),
}


def _multiline(lang: str) -> str:
    opener, closer = MULTILINE_STRING[lang]
    return f"x = {opener}\n{PROBES[lang][1].rstrip()}\n{closer}\n"


# No `dead_code` rule at all (a stated absence): nothing to mask.
NO_RULE = frozenset({"nix"})


def _masked_with_rule() -> list[str]:
    return sorted(
        lang
        for lang in se.STRING_MASKED_LANGS
        if lang in LANGUAGE_DEFINITIONS and (LANGUAGE_DEFINITIONS[lang].get("rules") or {}).get("dead_code") is not None
    )


def test_every_masked_language_with_a_rule_has_a_probe():
    assert set(_masked_with_rule()) - set(PROBES) == set()
    assert set(PROBES) <= set(se.STRING_MASKED_LANGS)
    assert not NO_RULE & set(_masked_with_rule())


@pytest.mark.parametrize("lang", sorted(PROBES))
def test_commented_out_code_in_a_string_is_not_a_hit_but_one_in_a_comment_is(lang):
    string_src, comment_src = PROBES[lang]
    assert _hits(lang, "dead_code", string_src) == 0
    assert _hits(lang, "dead_code", comment_src) >= 1


@pytest.mark.parametrize("lang", sorted(MULTILINE_STRING))
def test_commented_out_code_on_a_line_of_a_multiline_string_is_not_a_hit(lang):
    assert _hits(lang, "dead_code", _multiline(lang)) == 0


@pytest.mark.parametrize("lang", sorted(MULTILINE_STRING))
def test_the_multiline_probe_is_a_hit_on_the_unmasked_engine(lang):
    """A probe that counts 0 everywhere would pin nothing: the mutant (no language masked) must see it."""
    with fsmd.unmasked_engine():
        assert _hits(lang, "dead_code", _multiline(lang)) >= 1
