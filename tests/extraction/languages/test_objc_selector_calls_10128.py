"""
#10128: Objective-C words `calls_out` must not read as calls, and selectors it must not drop (contract C1/C3).

A message send's call is its FIRST selector keyword: a later keyword after an argument ending in `]` (`forKey:` in
`[c decode:[NSSet class] forKey:k]`, `error:` after `@[]`) is no second call, while the selector of a nested
receiver (`[[a b] c:x]`) is. A keyword-named selector (`[self class]`) is a call. An availability annotation and
`__typeof` are no calls; a real C call that shares a name with them still is.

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
        # later keyword after a nested-send argument, an array literal, two of them
        ('[c decodeObjectOfClass:[NSSet class] forKey:@"k"];', ["decodeObjectOfClass", "class"]),
        ("[t interp:x delegates:@[] error:&e];", ["interp"]),
        ("[t a:[x y] b:[p q] c:3];", ["a", "y", "q"]),
        ("[r setValue:@[@1, @2] forHTTPHeaderField:h];", ["setValue"]),
        ("[o a:[[x y] z] forKey:k];", ["a", "y", "z"]),
        # a nested receiver keeps its selector, with or without arguments
        ("[[x y] z:1];", ["y", "z"]),
        ("[v a:[[x y] z:1] forKey:k];", ["a", "y", "z"]),
        ("[[[x y] z] w];", ["y", "z", "w"]),
        # plain multi-keyword send, first keyword only
        ("[s setStringValue:x at:0];", ["setStringValue"]),
        # keyword-named selectors are calls
        ("id c = [self class]; [[x class] foo];", ["class", "foo"]),
        ("[x import]; [x include]; [x require];", ["import", "include", "require"]),
        # the selector `self` is a send; the receiver `self` and the pointer itself are not calls
        ("if (self == [Thing self]) { go(); }", ["self", "go"]),
        ("[x self]; [[a b] self]; [(Foo *)y self];", ["self", "b"]),
        ("[self class]; [self.view foo]; id s = self; SEL k = @selector(self);", ["class", "foo"]),
        # no space between a nested receiver's `]` and the next selector (`[[HT window]setTitle:"x"]`)
        ('[[HT window]setTitle:"Connecting"]; [[[a b]c]d:1];', ["window", "setTitle", "b", "c", "d"]),
        # an array subscript before an identifier is no send
        ("x = a[i]; y = b[1] ? c : d; z[0] = go();", ["go"]),
        # availability annotations and the type operator
        ("[x go] API_AVAILABLE(ios(10.0), macosx(10.12));", ["go"]),
        ("NS_AVAILABLE_IOS(9_0); go();", ["go"]),
        ("__typeof(self) w = self; __typeof__(x) q; go();", ["go"]),
        # a real C call of a word the class touches stays a call; keywords stay keywords
        ("go(); if (x) { while (y) { sizeof(z); } }", ["go"]),
        ("IS_READY(x);", ["IS_READY"]),
    ],
)
def test_selector_and_non_call_words(body, expected):
    assert _calls(body) == expected


def test_redos_immune():
    pat = LANGUAGE_DEFINITIONS["objective-c"]["rules"]["_calls_out_masked_blocks"]
    for payload in (":[" * 400, "API_AVAILABLE(" + "(" * 400, ": @[" + "[x y] " * 400, ":[" + "[a b " * 400):
        assert_redos_immune(pat, payload)
