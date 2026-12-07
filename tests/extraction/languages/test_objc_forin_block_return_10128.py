"""
#10128 (contract C1): two kinds of word before a `(` that invoke nothing.

The `in` of a for-in loop before a parenthesised or cast collection, and the words of a block literal's return type
(`^NSData * _Nonnull(NSData *d) {`), in Objective-C, C and C++. Calls in the collection and in the block body stay,
and so do an XOR with a call and a function named `in` outside a for-in.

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


def _calls(body: str, lang: str = "objective-c") -> list[str]:
    if lang == "objective-c":
        code = f"@implementation Thing\n- (void)run\n{{\n{body}\n}}\n@end\n"
    else:
        code = f"void run(void)\n{{\n{body}\n}}\n"
    functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in functions if f["name"] == "run")["calls_out_to"]


@pytest.mark.parametrize(
    "body, expected",
    [
        ("for (id value in (NSArray *)JSONObject) { go(); }", ["go"]),
        ("for (id v in(arr)) { go(); }", ["go"]),
        ("for (NSString *k in (self.keys)) { go(); }", ["go"]),
        ("for (NSString * k in (x ?: y)) { go(); }", ["go"]),
        ("for (id<NSCoding> o in (list)) { go(); }", ["go"]),
        ("for (id v\n     in (arr)) { go(); }", ["go"]),
        # parentheses in the loop variable's declaration
        ("for (__typeof(a) v in (arr)) { go(); }", ["go"]),
        ("for (__typeof__(a.firstObject) v in (arr)) { go(); }", ["go"]),
        ("for (typeof(items[0]) v in (arr)) { go(); }", ["go"]),
        ("for (__typeof((a)) v in (arr)) { go(); }", ["go"]),
        ("for (void (^b)(void) in (arr)) { go(); }", ["go"]),
        ("for (void (^ _Nonnull b)(NSString *) in(arr)) { go(); }", ["go"]),
        ("for (NSString * (^b)(void (^)(int)) in (arr)) { go(); }", ["go"]),
        ("for (__typeof(a) v\n     in (arr)) { go(); }", ["go"]),
        ("for (__kindof UIView *v in (arr)) { go(); }", ["go"]),
        ("for (id v __unused in (arr)) { go(); }", ["go"]),
        ("for (__typeof(a) v in (make(x))) { }", ["make"]),
        # a C-style loop's initializer keeps its call
        ("for (i = (int) in(x); i < n; i++) { }", ["in"]),
        ("for (i = n * in(x); i < n; i++) { }", ["in"]),
        ("for (setup(); in(x); ) { }", ["setup", "in"]),
        # the collection is still read
        ("for (id v in (make(x))) { }", ["make"]),
        ("for (NSString *k in [d allKeys]) { go(); }", ["allKeys", "go"]),
        # `in` that is not a for-in keyword is a call
        ("in(3);", ["in"]),
        ("for (i = in(x); i < n; i++) { }", ["in"]),
        ("for (;;) { in(3); }", ["in"]),
    ],
)
def test_for_in(body, expected):
    assert _calls(body) == expected


@pytest.mark.parametrize("lang", ["objective-c", "c", "cpp"])
@pytest.mark.parametrize(
    "head",
    [
        "^BOOL(id x)",
        "^NSData * _Nonnull(NSData *data)",
        "^id _Nullable(void)",
        "^ Disposition (id a)",
        "^NSURL * (NSURL *location)",
        "^NSError **(void)",
        "^const char *(int n)",
        "^NSArray<NSString *> *(void)",
        "^NSDictionary<NSString *, NSArray<id> *> * _Nonnull(void)",
    ],
)
def test_block_literal_return_type_is_no_call(lang, head):
    assert _calls(f"b = {head} {{ go(); return 0; }};", lang) == ["go"]


@pytest.mark.parametrize("lang", ["objective-c", "c", "cpp"])
@pytest.mark.parametrize(
    "body, expected",
    [
        ("x = a ^ f(y);", ["f"]),
        ("x = a ^ b * f(y);", ["f"]),
        ("if (a ^ g(i)) { h(); }", ["g", "h"]),
        ("while (a ^ b * g(i)) { h(); }", ["g", "h"]),
        ("f(^{ g(); });", ["f", "g"]),
        ("f(^(int x){ g(x); });", ["f", "g"]),
    ],
)
def test_calls_near_a_caret_stay(lang, body, expected):
    assert _calls(body, lang) == expected


@pytest.mark.parametrize("lang", ["objective-c", "c", "cpp"])
def test_redos_immune(lang):
    pat = LANGUAGE_DEFINITIONS[lang]["rules"]["_calls_out_masked_blocks"]
    payloads = ("^" + "a * " * 2000, "^" + "<a<b>" * 2000, "^" + " " * 8000, "for (" * 2000, "for (a " + "in " * 3000, "for (" + "(a) " * 3000, "for (" + "((a" * 3000)
    for payload in payloads:
        assert_redos_immune(pat, payload)
