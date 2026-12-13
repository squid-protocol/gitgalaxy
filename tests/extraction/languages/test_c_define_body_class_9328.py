"""
#9328: a class/struct keyword inside a `\\`-continued C/C++ `#define` body is no class of the file.

fmt's `#define FMT_STRING_IMPL ... struct FMT_VISIBILITY("hidden") FMT_COMPILE_STRING : base {` was read as a class
named `FMT_VISIBILITY` that owned every function after it, so `fmt::system_error(...)` reached nothing. Driven
through `StructuralExtractor.splice()`, the path a scan takes.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

DEFINE = (
    "#define MAKE(s, base) \\\n"
    "  [] { \\\n"
    '    struct EXPORT("hidden") NAME : base { \\\n'
    "      int v; \\\n"
    "    }; \\\n"
    "    return NAME(); \\\n"
    "  }()\n"
)


def _classes(lang: str, code: str) -> list[str]:
    return [c["name"] for c in StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["classes"]]


@pytest.mark.parametrize("lang", ["c", "cpp"])
def test_a_struct_in_a_continued_define_body_is_no_class(lang):
    assert _classes(lang, DEFINE + "\nint later(int x) { return x; }\n") == []  # noqa: S101


@pytest.mark.parametrize("lang", ["c", "cpp"])
def test_a_real_struct_around_the_define_is_still_a_class(lang):
    code = "struct Before { int a; };\n" + DEFINE + "struct After { int b; };\n"
    assert _classes(lang, code) == ["Before", "After"]  # noqa: S101


def test_a_one_line_define_and_a_continued_non_class_define_leave_classes_alone():
    code = "#define ONE 1\n#define TWO \\\n  2\nstruct Real { int a; };\n"
    assert _classes("cpp", code) == ["Real"]  # noqa: S101
