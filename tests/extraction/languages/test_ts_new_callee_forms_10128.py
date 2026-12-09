"""#10128 (C3): a `new` expression constructs its callee however the type arguments or a cast spell it.

`new Promise<X['k']>(...)`, `new Foo<A | B>()` and `new (NodeLinks as any)()` all construct Promise / Foo /
NodeLinks. A dynamic target (`new (getCls())()`, `new (a ? B : C)()`) is no named callee, and a comparison
stays no constructor.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards.languages.typescript import _ts_calls_out_pre_shield


def _calls(body: str) -> list[str]:
    code = f"function main(a) {{\n{body}\n}}\n"
    out = StructuralExtractor("typescript", LANGUAGE_DEFINITIONS).splice(code, "")
    return next(f for f in out["functions"] if f["name"] == "main")["calls_out_to"]


@pytest.mark.parametrize(
    "body,callee",
    [
        ("const p = new Promise<X['k']>((r) => { r(1); });", "Promise"),
        ("const p = new Promise<Array<X['k']>>(r);", "Promise"),
        ('const p = new Promise<Record<"a" | "b", number>>(r);', "Promise"),
        ("const t = new Foo<A | B>(1);", "Foo"),
        ("const t = new Map<string, A | undefined>();", "Map"),
        ("const t = new Map<string, (x: A) => B>();", "Map"),
        ("const t = new ns.Foo<A | B>(1);", "Foo"),
        ("const c = new (NodeLinks as any)();", "NodeLinks"),
        ("const c = new (NodeLinks as unknown as Foo)(1);", "NodeLinks"),
        ("const c = new (<any>NodeLinks)();", "NodeLinks"),
        ("const c = new (NodeLinks!)();", "NodeLinks"),
        ("const c = new (NodeLinks satisfies Ctor)();", "NodeLinks"),
        ("const c = new (ns.Cls as any)();", "Cls"),
        ("const c = new (\n  NodeLinks as any\n)();", "NodeLinks"),
    ],
)
def test_new_spelling_constructs_its_callee(body, callee):
    assert callee in _calls(body)


@pytest.mark.parametrize(
    "body",
    [
        "const c = new (a ? B : C)();",
        "const c = new (a || B)();",
        "const c = new (NodeLinks as any);",  # no argument list: not rewritten, no regression
    ],
)
def test_a_dynamic_target_names_no_callee(body):
    assert not set(_calls(body)) & {"a", "B", "C", "NodeLinks", "any"}


def test_a_call_in_the_paren_stays_the_call():
    assert "getCls" in _calls("const c = new (getCls())();")


def test_a_comparison_is_no_constructor():
    calls = _calls("if (a < b | c > (d)) { go(1); }")
    assert "go" in calls
    assert "b" not in calls and "c" not in calls


def test_the_arguments_stay_calls():
    assert {"Promise", "r"} <= set(_calls("const p = new Promise<X['k']>((res) => { r(res); });"))


def test_existing_forms_unchanged():
    assert _calls("const s = new Set<Map<string, number[]>>(); const e = new Array<T>();") == ["Set", "Array"]


@pytest.mark.parametrize("name", ["m.if(1);", "m.return();", "m.delete(x);", "m.void(x);"])
def test_a_member_named_like_a_keyword_is_a_call(name):
    calls = _calls(name)
    assert name.split(".")[1].split("(")[0] in calls


def test_the_rewrite_keeps_length_and_lines():
    src = "x = new Promise<X['k']>(r);\ny = new (A as any)(\n);\n"
    out = _ts_calls_out_pre_shield(src)
    assert len(out) == len(src) and out.count("\n") == src.count("\n")


@pytest.mark.parametrize(
    "src",
    [
        "new " + "A<" * 400 + "x(",
        "new Foo<" + "'a'|" * 5000,
        "new (" + "(" * 5000,
        "new " * 5000,
        "new Foo<" + "\n" * 5000,
    ],
)
def test_a_pathological_line_is_bounded(src):
    assert len(_ts_calls_out_pre_shield(src)) == len(src)
