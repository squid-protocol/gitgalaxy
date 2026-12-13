"""#10128: a no-semicolon expression arrow ends at its newline, and type arguments nest up to four levels deep."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402


def units(lang: str, code: str) -> dict[str, dict]:
    parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {fn["name"]: fn for fn in parsed["functions"]}


def calls(lang, code, name):
    return set(units(lang, code)[name]["calls_out_to"])


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
@pytest.mark.parametrize(
    "body",
    ["(e ? a(e) : b(e))", "a(e)", "e", "e.x", "'s'", "`s`"],
)
def test_newline_ends_an_arrow_body(lang, body):
    src = f"function outer(f) {{\n  const cb = (e) => {body}\n  f.apply(cb)\n}}\n"
    got = units(lang, src)
    assert "apply" in got["outer"]["calls_out_to"]
    assert "apply" not in got["cb"]["calls_out_to"]


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
@pytest.mark.parametrize(
    "cont",
    [".then(z)", "? y(1) : n(2)", "|| y(1)", "+ y(1)", "in obj", "\n  .then(z)"],
)
def test_continuation_line_stays_in_the_body(lang, cont):
    src = f"function outer() {{\n  const cb = (e) => fetchIt(e)\n  {cont}\n  tail()\n}}\n"
    got = units(lang, src)
    assert "fetchIt" in got["cb"]["calls_out_to"]
    assert "tail" in got["outer"]["calls_out_to"]


def test_semicolon_style_unchanged():
    src = "const f = (a) => one(a);\nconst g = (a) => two(a);\n"
    got = units("typescript", src)
    assert got["f"]["calls_out_to"] == ["one"]
    assert got["g"]["calls_out_to"] == ["two"]


def test_comparison_comma_still_ends_the_body():
    src = "const f = (a: number) => a < b, stray(a);\nconst g = (a: number) => keep(a);\n"
    got = units("typescript", src)
    assert "stray" not in got["f"]["calls_out_to"]


@pytest.mark.parametrize(
    "targs",
    ["<A, B>", "<A, Map<K, V>>", "<A, Promise<Either<E, B>>>", "<A, P<Q<R<S, T>, U>, V>>"],
)
def test_nested_type_arguments_keep_the_body(targs):
    src = f"const f = (a: number) => first{targs}(a).then(second);\nconst g = (a) => other(a);\n"
    got = units("typescript", src)
    # the callee name itself past two levels is the call regex's limit (sibling gap); the body must still reach `.then`
    assert "then" in got["f"]["calls_out_to"]
    assert got["g"]["calls_out_to"] == ["other"]


def test_deep_angle_run_is_linear():
    src = "const f = (a) => x" + "<" * 400 + "a, b" + ">" * 20 + "(a)\nconst g = (a) => y(a)\n"
    assert_cpu_below(lambda: units("typescript", src), 2.0)
