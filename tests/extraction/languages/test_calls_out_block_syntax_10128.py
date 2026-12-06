"""
#10128: a type written before Apple block syntax is not a call (contract C1).

`void (^done)(int)` declares a block variable and `^BOOL(id x){ ... }` is a block literal with a return type: neither
`void` nor `BOOL` is invoked. C, C++ and Objective-C share the syntax. A block handed to a call, and an XOR with a
call's result, are still calls.

Driven through `StructuralExtractor.splice()`, the path a scan takes.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards._shared_patterns import BLOCK_SYNTAX_TYPE_NAME

_EXTRACTION_DIR = str(Path(__file__).resolve().parent.parent)
if _EXTRACTION_DIR not in sys.path:
    sys.path.insert(0, _EXTRACTION_DIR)

from _extraction_harness import assert_redos_immune  # noqa: E402 # type: ignore

_LANGS = ("c", "cpp", "objective-c")


def _calls(lang: str, body: str) -> list[str]:
    if lang == "objective-c":
        code = f"@implementation Thing\n- (void)run\n{{\n{body}\n}}\n@end\n"
    else:
        code = f"void run(void)\n{{\n{body}\n}}\n"
    functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in functions if f["name"] == "run")["calls_out_to"]


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize(
    "body, expected",
    [
        # block declarators: variable, anonymous type, nullability, array, typedef, cast, block-typed result
        ("    void (^done)(int) = nil;", []),
        ("    x = sizeof(void (^)(void));", []),
        ("    BOOL (^ _Nullable ok)(void) = nil;", []),
        ("    void (^_Nonnull __unsafe_unretained cb)(id, int);", []),
        ("    int (^table[4])(void);", []),
        ("    typedef Disposition (^Handler)(Session *s);", []),
        # the words before the type must not become the callee in its place
        ("    __block unsigned int (^count)(void);", []),
        ("    static const BOOL (^flag)(void) = nil;", []),
        ("    store((void (^)(void))value);", ["store"]),
        ("    void\n    (^later)\n    (void);", []),
        # block literal with a return type
        ("    x = ^BOOL(id u) { return check(u); };", ["check"]),
        ("    each(^void(int i) { use(i); });", ["each", "use"]),
        ("    x = ^BOOL(void (^cb)(int)) { return YES; };", []),
        # a block handed to a call: the call stays, and so do the calls in the body
        ("    later(^{ work(); });", ["later", "work"]),
        ("    later(^(int i) { work(i); });", ["later", "work"]),
        (
            "    dispatch_async(dispatch_get_main_queue(), ^{ work(); });",
            ["dispatch_async", "dispatch_get_main_queue", "work"],
        ),
        # XOR and a dereferenced argument are not block syntax
        ("    y = x ^ mix(z);", ["mix"]),
        ("    y = x^mix(z);", ["mix"]),
        ("    if (x^mix(z)) { work(); }", ["mix", "work"]),
        ("    pick(*p)(x);", ["pick"]),
        ("    apply(x ^ y)(z);", ["apply"]),
    ],
)
def test_block_syntax_calls(lang: str, body: str, expected: list[str]) -> None:
    got = _calls(lang, body)
    # `sizeof` is the global keyword filter's job, never this mask's
    assert got == expected, got


def test_objective_c_method_with_block_parameter() -> None:
    body = "    [self get:url progress:^(NSProgress *p) { report(p); } done:nil];\n    void (^done)(void) = nil;"
    assert _calls("objective-c", body) == ["get", "report"]


@pytest.mark.parametrize(
    "payload",
    [
        "a(^" + "b " * 20000,
        "a (^ " * 5000,
        "^a(" + "(x" * 20000,
        "^a(" + "()" * 20000,
        "a" * 50000 + "(^",
        "a(" + " " * 50000,
        "a " * 20000 + "(^",
        "ab\n" * 20000,
    ],
)
def test_block_syntax_mask_is_redos_immune(payload: str) -> None:
    assert_redos_immune(BLOCK_SYNTAX_TYPE_NAME, payload)
