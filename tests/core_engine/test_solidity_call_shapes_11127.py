"""#10711 / #10714 / #11125: Solidity casts, struct literals, `new` and modifiers applied with no parentheses."""

import pytest

from gitgalaxy.core.detector import _solidity_bare_modifiers


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("function go() public guard {", ["guard"]),
        ("function go(uint a) external\n    onlyOwner whenNotPaused returns (uint) {", ["onlyOwner", "whenNotPaused"]),
        ("function go(function(uint) external cb) public guard {", ["guard"]),
        ("constructor() Ownable {", ["Ownable"]),
        ("modifier guard() virtual override {", []),
        ("function go() public view virtual override(Base) returns (uint total) {", []),
        ("function go() public guard(1) lib.check {", []),
        ("function go() external;", []),
        ("contract Main {", []),
        ("function min(x_, y_) -> _z {", []),  # Yul, inside `assembly`: `_z` is its return variable
        ("function pair(x_) -> a_, b_ {", []),
    ],
)
def test_bare_modifiers_are_the_header_words(header, expected):
    assert [m.group(1) for m in _solidity_bare_modifiers(header + "\n    body guard;\n}")] == expected
