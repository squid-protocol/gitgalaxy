"""#10707: a Solidity contract header's base list is recorded as the class's inheritance."""

import pytest

from gitgalaxy.core.detector import _solidity_class_parents


def _parents(header: str) -> list[str]:
    name_end = header.index("A") + 1  # the end of the contract's own name
    return _solidity_class_parents(header, name_end, len(header))


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("contract A {}", []),
        ("contract A is B {}", ["B"]),
        ("contract A is B, C {}", ["B", "C"]),
        ("contract A is B(1, f(2)), ns.C, D(x) {}", ["B", "C", "D"]),
        ("contract A is\n    B,\n    C\n{}", ["B", "C"]),
        ("contract A is B, B {}", ["B"]),
        ("contract A is ns . C, D {}", ["C", "D"]),
        ("contract A isolated {}", []),
        ("interface A is B;", ["B"]),
    ],
)
def test_base_list(header, expected):
    assert _parents(header) == expected
