"""#11127: a Rust call path that holds a `<...>` group: `Type::<T>::f` and `<T as Trait>::f`."""

import pytest

from gitgalaxy.core.detector import _call_qualifier


def qualifier(text: str) -> str:
    return _call_qualifier(text, text.rindex("run"), type_groups=True)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Pump::<u32>::run(", "Pump"),
        ("pump::Pump::<Vec<Option<u8>>>::run(", "pump.Pump"),
        ("Pump::<fn(u8) -> u8>::run(", "Pump"),
        ("Pump::<\n    u32,\n>::run(", "Pump"),
        ("<Pump>::run(", "Pump"),
        ("<Pump<u32>>::run(", "Pump"),
        ("<pump::Pump as Go>::run(", "Go.as.pump.Pump"),
        ("<Pump as traits::Go<u8>>::run(", "Go.as.Pump"),
        ("<Self as Go>::run(", "Self"),
        # a type with no name stays an expression
        ("<[u8]>::run(", "<expr>"),
        ("<&Pump as Go>::run(", "<expr>"),
        ("<(Pump, Motor)>::run(", "<expr>"),
        # no `<...>` before the `::`: a comparison with a rooted path is left alone
        ("a > ::pump::run(", "<expr>.pump"),
        ("Pump::run(", "Pump"),
    ],
)
def test_type_groups_are_read_through(text, expected):
    assert qualifier(text) == expected


def test_other_languages_keep_the_expression():
    assert _call_qualifier("Pump<u32>::run(", 11) == "<expr>"
