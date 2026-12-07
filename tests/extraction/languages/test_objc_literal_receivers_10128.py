"""
#10128: a message sent to a literal receiver is a call (contract C1/C3): `[@{...} mutableCopy]`, `[@"s" length]`,
`[@YES boolValue]`, `[@12 intValue]`. A `}` that is no receiver closer (`default:`, `else`) names no call.

Driven through `StructuralExtractor.splice()`, the path a scan takes.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_EXTRACTION_DIR = str(Path(__file__).resolve().parent.parent)
if _EXTRACTION_DIR not in sys.path:
    sys.path.insert(0, _EXTRACTION_DIR)

from _extraction_harness import assert_redos_immune  # noqa: E402 # type: ignore


def _calls(body: str) -> list[str]:
    code = f"@implementation Thing\n- (void)run\n{{\n{body}\n}}\n@end\n"
    functions = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in functions if f["name"] == "run")["calls_out_to"]


@pytest.mark.parametrize(
    "body, expected",
    [
        ("m = [@{ a: b, c: d, } mutableCopy]; go();", ["mutableCopy", "go"]),
        ("m = [@{\n a: [r URL],\n b: r,\n} mutableCopy];", ["URL", "mutableCopy"]),
        ("m = [@{ a: @{ b: [x y] } } copy];", ["y", "copy"]),
        ("m = [[@{ a: b } mutableCopy] copy];", ["mutableCopy", "copy"]),
        (
            "[@{ a: b } enumerateKeysAndObjectsUsingBlock:^(id k, id v) { go(k); }];",
            ["enumerateKeysAndObjectsUsingBlock", "go"],
        ),
        ("m = [@[ a, b ] mutableCopy]; n = [@(1) intValue];", ["mutableCopy", "intValue"]),
        ('n = [@"x" length]; p = [@YES boolValue]; q = [@NO boolValue];', ["length", "boolValue"]),
        ("q = [@12 intValue]; r = [@-1.5 doubleValue];", ["intValue", "doubleValue"]),
        # a property of a send's result as the receiver
        ("if ([[w foo:s].receiptID isEqual:d]) { go(); }", ["foo", "isEqual", "go"]),
        ("x = [[w foo].a.b isEqual:d];", ["foo", "isEqual"]),
        ("x = [a b].c; y = [a b];", ["b"]),
        # a closing brace that is no literal receiver stays no call
        ("switch (x) { case 1: { go(); } default: break; }", ["go"]),
        ("if (x) { go(); } else { stop(); }", ["go", "stop"]),
        ("x = @{ a: b }; go();", ["go"]),
        # an unclosed literal keeps the old reading and does not hang
        ("m = [@{ a: b mutableCopy]; go();", ["go"]),
    ],
)
def test_literal_receiver_sends(body, expected):
    assert _calls(body) == expected


def test_literal_receiver_patterns_are_bounded():
    rules = LANGUAGE_DEFINITIONS["objective-c"]["rules"]
    for payload in ("[@{ a: " + "{" * 3000 + " ] x", "[@" + "1" * 5000, "[" + '"" ' * 2000, "[@{" * 2000):
        assert_redos_immune(rules["calls_out"], payload)
        rules["_calls_out_rewrite"](payload)
