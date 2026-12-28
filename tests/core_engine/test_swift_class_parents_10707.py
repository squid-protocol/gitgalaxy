"""#10707: Swift class headers record their parents, which `super.` and inherited bare calls walk."""

from __future__ import annotations

import pytest

from gitgalaxy.core.call_resolver import _lineage
from gitgalaxy.core.detector import _swift_class_parents


def _parents(header: str, is_enum: bool = False) -> list[str]:
    return _swift_class_parents(header, header.index("Main") + len("Main"), len(header), is_enum)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("class Main: Base {}", ["Base"]),
        ("class Main : Base, Runner {}", ["Base", "Runner"]),
        ("final class Main<T: Equatable>: Base<T, Int>, Codable where T: Hashable {}", ["Base<T, Int>", "Codable"]),
        ("struct Main<F: () -> Void>: Runner {}", ["Runner"]),
        ("protocol Main: AnyObject,\n    Runner {}", ["AnyObject", "Runner"]),
        ("class Main {\n    var a: Int\n}", []),
        ("class Main<T: Equatable> {}", []),
    ],
)
def test_parents_as_written(header: str, expected: list[str]) -> None:
    assert _parents(header) == expected


def test_an_enum_raw_value_type_is_not_a_parent() -> None:
    assert _parents("enum Main: String, Codable {}", is_enum=True) == ["Codable"]
    assert _parents("enum Main: Swift.UInt8 {}", is_enum=True) == []
    assert _parents("class Main: String {}") == ["String"]


def test_the_superclass_chain_comes_before_a_protocol() -> None:
    parents = {
        ("swift", "Main"): dict.fromkeys(["Mid", "Runner"]),
        ("swift", "Mid"): {"Base": None},
    }
    assert _lineage("Main", "swift", "swift", parents) == ["Main", "Mid", "Base", "Runner"]
