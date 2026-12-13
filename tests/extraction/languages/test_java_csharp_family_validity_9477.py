"""#9477: Java and C# keyword-family validity. `test_skip` needs a word boundary before mock/spy/stub (an identifier
that merely contains one is not a mocking call), and C# `comprehensions` counts a query expression that starts
mid-line (`var q = from x in xs select x;`), not only one at the start of a line."""

import pytest

from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


def _fires(lang: str, family: str, src: str) -> bool:
    return bool(LANGUAGE_DEFINITIONS[lang]["rules"][family].search(_PRISM.split_streams(src, lang)["code_stream"]))


_CASES = [
    (
        "java",
        "test_skip",
        [
            "var m = mock(Repo.class);",
            "var s = spy(x);",
            "var m = Mockito.mock(Repo.class);",
            "verifyZeroInteractions(repo);",
            "@Ignore void t() {}",
        ],
        ["var a = my_mock(1);", "var b = doSpy(x);", "xverifyZeroInteractions(r);", "verifyZeroInteractionsAll(r);"],
    ),
    (
        "csharp",
        "test_skip",
        ["var m = mock(1);", "var s = stub(x);", "var r = Substitute.For<IRepo>();", "[Ignore]"],
        ["var a = my_mock(1);", "var b = unstub(x);", "var c = MySubstitute.For(x);"],
    ),
    (
        "csharp",
        "comprehensions",
        [
            "var q = from x in xs select x;",
            "return from x in xs select x;",
            "Run(from x in xs select x);",
            "from x in xs\n    select x;",
            "var a = xs.Select(x => x);",
        ],
        ["var from_x = 1;", "var s = infrom x in y;", "// var q = from x in xs select x;"],
    ),
]


@pytest.mark.parametrize(("lang", "family", "yes", "no"), _CASES, ids=[f"{c[0]}-{c[1]}" for c in _CASES])
def test_rule_counts_the_construct_and_not_an_embedded_identifier(lang, family, yes, no):
    for src in yes:
        assert _fires(lang, family, src), (lang, family, src)
    for src in no:
        assert not _fires(lang, family, src), (lang, family, src)
