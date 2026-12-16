"""`dead_code` does not read a commented-out statement on a line of a multi-line string literal, in every string-masked language (#9640).

`dead_code` counts a commented-out statement (`// return x;`, `# def foo`, `-- SELECT 1;`). Inside a string that text is data, not a
comment. This is the `dead_code` twin of `test_string_mask_planned_debt_multiline_9640.py`: a string spanning lines whose own line holds
the payload in the language's comment style. Each probe is verified to count at least 1 on the unmasked engine (so it cannot go
vacuous) and 0 on the default one.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import family_string_mask_diff as fsmd
from test_string_mask_default import _hits

_TRIPLE = ('"""', '"""')
_BACKTICK = ("`", "`")
_PLAIN = ('"', '"')
# language -> (opener, closer, a commented-out statement in that language's comment style that `dead_code` counts)
PROBES: dict[str, tuple[str, str, str]] = {
    "apex": (*_PLAIN, "// if (a) {"),
    "c": ('R"(', ')"', "// return x;"),
    "cpp": ('R"(', ')"', "// return x;"),
    "crystal": (*_TRIPLE, "# def foo"),
    "csharp": (*_TRIPLE, "// return x;"),
    "dart": (*_TRIPLE, "// return x;"),
    "db2_sql": ("'", "'", "-- SELECT 1;"),
    "dockerfile": (*_PLAIN, "# FROM x"),
    "elixir": (*_TRIPLE, "# def foo"),
    "erlang": (*_PLAIN, "% -module(x)."),
    "fsharp": (*_PLAIN, "// let x = 1"),
    "go": (*_BACKTICK, "// return x;"),
    "java": (*_TRIPLE, "// return x;"),
    "javascript": (*_BACKTICK, "// return x;"),
    "julia": (*_TRIPLE, "# function foo"),
    "kotlin": (*_TRIPLE, "// return x;"),
    "lua": ("[[", "]]", "-- return x;"),
    "nim": (*_TRIPLE, "# if a:"),
    "objective-c": (*_PLAIN, "// if (a) {"),
    "ocaml": (*_PLAIN, "(* let x = 1 in *)"),
    "perl": (*_PLAIN, "# my $x = 1;"),
    "php": (*_PLAIN, "// return x;"),
    "postgresql": ("'", "'", "-- SELECT 1;"),
    "powershell": (*_PLAIN, "# function foo"),
    "r": (*_PLAIN, "# function foo"),
    "ruby": (*_PLAIN, "# def foo"),
    "rust": (*_PLAIN, "// return x;"),
    "scala": (*_TRIPLE, "// if (a) {"),
    "scheme": (*_PLAIN, "; (define x 1)"),
    "shell": (*_PLAIN, "# cd /tmp"),
    "solidity": (*_PLAIN, "// if (a) {"),
    "sqlite": ("'", "'", "-- SELECT 1;"),
    "swift": (*_TRIPLE, "// return x;"),
    "tcl": (*_PLAIN, "# proc foo {} {}"),
    "typescript": (*_BACKTICK, "// return x;"),
}

# Stated: no probe. The planned_debt twin's absences (acs, zscript, css, haskell, pli, yacc, embedded_python: one-line or
# spanless quotes), plus python, whose `dead_code` shape found no payload that counts on the unmasked engine here.
NO_PROBE = frozenset(["acs", "zscript", "css", "haskell", "pli", "yacc", "embedded_python", "python"])


def _src(lang: str) -> str:
    opener, closer, payload = PROBES[lang]
    return f"x = {opener}\n{payload}\n{closer}\n"


@pytest.mark.parametrize("lang", sorted(PROBES))
def test_a_commented_statement_on_a_line_of_a_multiline_string_is_not_dead_code(lang):
    assert _hits(lang, "dead_code", _src(lang)) == 0


@pytest.mark.parametrize("lang", sorted(PROBES))
def test_the_probe_is_a_hit_on_the_unmasked_engine(lang):
    with fsmd.unmasked_engine():
        assert _hits(lang, "dead_code", _src(lang)) >= 1


def test_every_probe_is_a_masked_language_and_the_stated_absences_are_apart():
    from gitgalaxy.standards.string_evidence import STRING_MASKED_LANGS

    assert set(PROBES) <= set(STRING_MASKED_LANGS)
    assert not set(PROBES) & NO_PROBE
