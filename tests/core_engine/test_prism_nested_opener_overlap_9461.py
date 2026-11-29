"""#9461: `/*/` opens a nested-style block comment; the `/` is ordinary text, so `*/` closes it later."""

import pytest

from gitgalaxy.core.prism import Prism

LANG_DEFS = {
    "rust": {"lexical_family": "recursive_block"},
    "scala": {"lexical_family": "recursive_block"},
    "haskell": {"lexical_family": "recursive_block_haskell"},
}
CONFIG = {
    "lexical_families": {
        "recursive_block": {"delimiters": ["//", "/*", "*/"]},
        "recursive_block_haskell": {"delimiters": ["--", "{-", "-}"]},
    }
}


def _code(lang: str, text: str) -> str:
    return Prism(CONFIG, LANG_DEFS).split_streams(text, lang)["code_stream"]


@pytest.mark.parametrize("lang", ["rust", "scala"])
def test_slash_star_slash_body_is_comment(lang):
    assert "HIDDEN" not in _code(lang, "/*/ HIDDEN */\nlive()\n")
    assert "live()" in _code(lang, "/*/ HIDDEN */\nlive()\n")


@pytest.mark.parametrize("lang", ["rust", "scala"])
def test_slash_star_slash_nests_and_closes_fully(lang):
    code = _code(lang, "/*/ a /* b */ HIDDEN */\nlive()\n")
    assert "HIDDEN" not in code
    assert "live()" in code


def test_haskell_sibling_family_unchanged():
    code = _code("haskell", "{- HIDDEN {- b -} -}\nlive\n")
    assert "HIDDEN" not in code
    assert "live" in code
