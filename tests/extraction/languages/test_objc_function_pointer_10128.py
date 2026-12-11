"""
#10128: function-pointer declarators and attribute specifiers are no calls (objective-c, c, cpp).

`int (*cmp)(const void *, const void *)`, `(int (*)(int))cb` and `typedef void (*cb_t)(int)` name a TYPE before the
`(*`, the same shape as Apple block syntax `void (^done)(int)`; `__attribute__((unused))` and
`NS_SWIFT_NAME(x(a:))` are declaration metadata. A call through a pointer (`cb(1)`, `(*fp)(x)`), a call that takes
a dereferenced argument (`f(*p)`) and a real call elsewhere in the function stay calls.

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


def _calls(lang: str, body: str) -> list[str]:
    if lang == "objective-c":
        code = f"@implementation Thing\n- (void)run\n{{\n{body}\n}}\n@end\n"
    else:
        code = f"void run(void)\n{{\n{body}\n}}\n"
    functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in functions if f["name"] == "run")["calls_out_to"]


_LANGS = ["objective-c", "c", "cpp"]


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize(
    "body, expected",
    [
        ("int (*cmp)(const void *, const void *) = NULL; go();", ["go"]),
        ("typedef int (*cb_t)(int, int); go();", ["go"]),
        ("static void (*volatile handler)(int) = NULL; go();", ["go"]),
        ("void (*table[4])(int); go();", ["go"]),
        ("long n = (long)((int (*)(int))p)(3); go();", ["go"]),
        ("unsigned long (*fp)(void) = &f; fp();", ["fp"]),
        ("go(*p); (*fp)(x);", ["go", "fp"]),
        ("int (*cmp)(const void *, const void *) = NULL; qsort(a, n, s, cmp);", ["qsort"]),
        ("int x __attribute__((unused)) = 0; go();", ["go"]),
        ("int y __attribute__ ((aligned (8), packed)); go();", ["go"]),
        ("__attribute_foo(1); go();", ["__attribute_foo", "go"]),
    ],
)
def test_calls(lang, body, expected):
    assert _calls(lang, body) == expected


@pytest.mark.parametrize(
    "body, expected",
    [
        ("- (void)a:(int (*)(int))cb {\n go();\n}", ["go"]),
        ("- (void)b NS_SWIFT_NAME(b:) {\n go();\n}", ["go"]),
        ("- (void)c:(id)x NS_REFINED_FOR_SWIFT {\n go();\n}", ["go"]),
        ('- (void)d NS_SWIFT_UNAVAILABLE("use c") {\n go();\n}', ["go"]),
        ("- (void)e __attribute__((unused)) {\n go();\n}", ["go"]),
    ],
)
def test_objc_method_headers(body, expected):
    code = f"@implementation Thing\n{body}\n@end\n"
    functions = StructuralExtractor("objective-c", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    assert [c for f in functions for c in f["calls_out_to"]] == expected


@pytest.mark.parametrize("lang", _LANGS)
def test_redos_immune(lang):
    pat = LANGUAGE_DEFINITIONS[lang]["rules"]["_calls_out_masked_blocks"]
    for payload in (
        "a (*" + " b" * 400,
        "__attribute__((" + "(" * 400,
        "__attribute__((" + "(a)" * 400,
        "NS_SWIFT_" + "NS_SWIFT_" * 400 + "(" + "(a" * 400,
        "void " * 400 + "(*",
    ):
        assert_redos_immune(pat, payload)
