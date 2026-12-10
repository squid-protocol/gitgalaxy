"""#10128: in the C family a type conversion and a SAL annotation are not calls."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

_LANGS = ("c", "cpp", "objective-c")


def _unit_calls(lang: str, code: str) -> list[str]:
    units = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(unit for unit in units if unit["name"] == "run")["calls_out_to"]


def _calls(lang: str, body: str) -> list[str]:
    code = f"void run(void)\n{{\n{body}\n}}\n"
    if lang == "objective-c":
        code = f"@implementation Thing\n- (void)run\n{{\n{body}\n}}\n@end\n"
    return _unit_calls(lang, code)


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize(
    "name",
    [
        "void",
        "size_t",
        "ssize_t",
        "ptrdiff_t",
        "intptr_t",
        "uintptr_t",
        "int8_t",
        "int32_t",
        "int64_t",
        "uint8_t",
        "uint64_t",
        "wchar_t",
        "char32_t",
    ],
)
def test_a_type_conversion_is_not_a_call(lang: str, name: str) -> None:
    assert _calls(lang, f"x = {name}(y); go(z);") == ["go"]


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize("name", ["__control_entrypoint", "_When_", "_Success_", "_In_reads_", "__out_ecount"])
def test_a_sal_annotation_is_not_a_call(lang: str, name: str) -> None:
    assert _calls(lang, f"{name}(DllExport) go(z);") == ["go"]


@pytest.mark.parametrize("lang", _LANGS)
@pytest.mark.parametrize("name", ["voided", "size_t_of", "make_int32_t", "_When_ready", "__analysis_assume"])
def test_a_name_that_only_looks_like_one_stays(lang: str, name: str) -> None:
    assert name in _calls(lang, f"{name}(y);")


def test_an_explicit_conversion_operator_call_keeps_its_name() -> None:
    assert "int" in _calls("cpp", "x = v.operator int();")


def test_a_macro_body_conversion_is_not_a_call() -> None:
    code = "#define FAIL do { report(void(), uint32_t(0)); } while (0)\nvoid run(void) {\n    FAIL;\n}\n"
    calls = _unit_calls("cpp", code)
    assert "report" in calls
    assert "void" not in calls and "uint32_t" not in calls


def test_another_language_keeps_the_name() -> None:
    assert "size_t" in _unit_calls("python", "def run():\n    size_t(1)\n")
