"""
#10123: a call split from its receiver by a line-ending dot (`g.` then `hello` on the next line) is the same
call as `g.hello`. Ruby and Crystal share `CALLS_OUT_RUBY`, so every shape runs through both real pipelines.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor, _call_qualifier, _qualifier_separators
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards._shared_patterns import CALLS_OUT_RUBY

_EXTRACTION_DIR = str(Path(__file__).resolve().parent.parent)
if _EXTRACTION_DIR not in sys.path:
    sys.path.insert(0, _EXTRACTION_DIR)

from _extraction_harness import assert_redos_immune  # noqa: E402 # type: ignore

LANGS = ["ruby", "crystal"]


def _calls(lang: str, body: str) -> dict[str, list[str]]:
    """callee -> its receivers, for `body` inside a method, through the shield and rewrite."""
    code = "def main(g)\n  " + body + "\nend\n"
    main = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"][0]
    qualifiers = main.get("calls_out_qualifiers", {})
    return {name: qualifiers.get(name, []) for name in main["calls_out_to"]}


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "body, expected",
    [
        ("g.\n    hello", {"hello": ["g"]}),
        ("g.\n    hello(1)", {"hello": ["g"]}),
        ("g.\n    hello arg", {"hello": ["g"]}),
        ("g.\n    hello if ready?", {"hello": ["g"], "ready?": [""]}),
        ("g.\n    valid?", {"valid?": ["g"]}),
        ("g. # why\n\n    # still why\n    hello", {"hello": ["g"]}),
        ("g.hello.\n  world.\n  again(1)", {"hello": ["g"], "world": ["g.hello"], "again": ["g.hello.world"]}),
        # a safe-navigation receiver reads as it does on one line
        ("g&.\n    hello", {"hello": ["g"]}),  # #11127
        ("g\n    &.hello", {"hello": ["<expr>"]}),
        # a construction keeps its constant receiver
        ("Greeter.\n    new", {"new": ["Greeter"]}),
    ],
)
def test_split_call(lang, body, expected):
    assert _calls(lang, body) == expected


@pytest.mark.parametrize(
    "body, expected",
    [
        ("xs.map(&.name)", {"map": ["xs"], "name": ["<expr>"]}),
        ("xs.sum(0,&.size)", {"sum": ["xs"], "size": ["<expr>"]}),
        ("x.try &.close", {"try": ["x"], "close": ["<expr>"]}),
    ],
)
def test_crystal_block_shorthand(body, expected):
    assert _calls("crystal", body) == expected


def test_ruby_split_writes():
    assert _calls("ruby", "g.\n    title = 1") == {"title=": ["g"]}
    assert _calls("ruby", "g.\n    title += 1") == {"title": ["g"], "title=": ["g"]}


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "body",
    [
        "x = 1 # see.\n  hello",
        'x = "see.\n  hello"',
        "x = (1..\n  hello)",
        "x = (1...\n  hello)",
        "x = <<~'TAG'\n  Done.\n  next one here\n  TAG",
    ],
)
def test_split_call_decoys(lang, body):
    assert _calls(lang, body) == {}


@pytest.mark.parametrize(
    "payload",
    [
        "a." + "\n" * 100000,
        "a." + " " * 100000,
        "a." + " \n" * 50000,
        "a.\n" * 30000,
        "a.\n " + "b" * 100000,
        "a.\n b " + "c " * 50000,
        "a. " * 30000,
    ],
)
def test_split_call_redos(payload):
    assert_redos_immune(CALLS_OUT_RUBY, payload)


@pytest.mark.parametrize(
    "lang, text, expected",
    [
        ("ruby", "helper&.assist(", "helper"),
        ("crystal", "helper&.assist(", "helper"),
        # Crystal's block shorthand names no receiver
        ("crystal", "items.map &.assist(", "<expr>"),
    ],
)
def test_the_safe_navigation_receiver(lang: str, text: str, expected: str) -> None:
    found = _call_qualifier(text, text.index("assist"), _qualifier_separators(lang), True)
    assert found == expected
