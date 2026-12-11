"""`fragile_debt` does not read a marker on a line of a multi-line string literal, in every string-masked language (#9640).

`test_string_mask_fragile_debt_9640.py` pins one-line probes, which the prism often shields already. This file pins the
shape those cannot reach: a string spanning lines whose own line holds the marker. Each probe is verified to count at least
1 on the unmasked engine (so it cannot go vacuous) and 0 on the default one.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import family_string_mask_diff as fsmd
from test_string_mask_default import _hits

T = "TODO HACK FIXME"
_TRIPLE = ('"""', '"""')
_BACKTICK = ("`", "`")
_PLAIN = ('"', '"')
MULTILINE_STRING: dict[str, tuple[str, str]] = {
    **dict.fromkeys("crystal csharp dart elixir java julia kotlin nim scala swift".split(), _TRIPLE),
    **dict.fromkeys("go javascript typescript".split(), _BACKTICK),
    **dict.fromkeys(
        "apex dockerfile erlang fsharp objective-c ocaml perl php powershell r ruby rust scheme shell solidity tcl".split(),
        _PLAIN,
    ),
    **dict.fromkeys("db2_sql postgresql sqlite".split(), ("'", "'")),
    "lua": ("[[", "]]"),
    "c": ('R"(', ')"'),
    "cpp": ('R"(', ')"'),
}

# Stated: no multi-line probe, because the language's literal shield (`literal_shields.py`) declares its quote one-line
# (a newline ends it, or the language has no such string), so a marker on a following line is a comment-stream line:
# acs, zscript (`multiline=False`), css, haskell, pli, yacc (a quote cannot span lines), embedded_python (counts 0 either
# way). postgresql `$$` bodies hold code with real comments and are not masked.
NO_MULTILINE_PROBE = frozenset("acs zscript css haskell pli yacc embedded_python".split())


def _src(lang: str) -> str:
    opener, closer = MULTILINE_STRING[lang]
    return f"x = {opener}\n{T}\n{closer}\n"


@pytest.mark.parametrize("lang", sorted(MULTILINE_STRING))
def test_a_marker_on_a_line_of_a_multiline_string_is_not_a_hit(lang):
    assert _hits(lang, "fragile_debt", _src(lang)) == 0


@pytest.mark.parametrize("lang", sorted(MULTILINE_STRING))
def test_the_probe_is_a_hit_on_the_unmasked_engine(lang):
    with fsmd.unmasked_engine():
        assert _hits(lang, "fragile_debt", _src(lang)) >= 1


def test_every_probe_is_a_masked_language_and_the_stated_absences_are_apart():
    from gitgalaxy.standards.string_evidence import STRING_MASKED_LANGS

    assert set(MULTILINE_STRING) <= set(STRING_MASKED_LANGS)
    assert not set(MULTILINE_STRING) & NO_MULTILINE_PROBE
