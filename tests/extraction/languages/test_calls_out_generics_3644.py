"""
#3644 (contracts C3, decision 2, docs/calls_out_rule_contract.md): three calls_out shapes in
C++/TypeScript/C#.

1. A type-argument list between the callee and its `(` (`static_cast<int>(`,
   `Object::cast_to<T>(`, `new Array<T>()`) defeated `\\b(name)\\s*\\(`. cpp, typescript and
   csharp now use `CALLS_OUT_C_STYLE_GENERIC`.
2. An out-of-class `Class::method` unit's own header was a call to `method`: recursion was
   compared with the qualified unit name. It is now compared with the leaf.
3. C++ `Type var(args)` took the variable as the callee. The constructor called is the type;
   a built-in type or a pointer/reference declarator calls nothing.

Driven through `StructuralExtractor.splice()`, the path a scan takes.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards._shared_patterns import (
    CALLS_OUT_C_STYLE,
    CALLS_OUT_C_STYLE_GENERIC,
    CALLS_OUT_DART,
    CALLS_OUT_JAVASCRIPT,
    CALLS_OUT_KOTLIN,
    CALLS_OUT_SWIFT,
    CALLS_OUT_TYPESCRIPT,
    QUALIFIED_CALLS_OUT_PATTERNS,
)

_EXTRACTION_DIR = str(Path(__file__).resolve().parent.parent)
if _EXTRACTION_DIR not in sys.path:
    sys.path.insert(0, _EXTRACTION_DIR)

from _extraction_harness import assert_redos_immune  # noqa: E402 # type: ignore


def _functions(lang: str, code: str) -> dict[str, dict]:
    functions = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f for f in functions}


def _calls(lang: str, code: str) -> dict[str, list[str]]:
    return {name: f["calls_out_to"] for name, f in _functions(lang, code).items()}


def _callees(text: str) -> list[str]:
    return [m.group(1) for m in CALLS_OUT_C_STYLE_GENERIC.finditer(text)]


# ----------------------------------------------------------------------------- 1. generics


def test_generic_pattern_is_registered_and_used():
    assert CALLS_OUT_C_STYLE_GENERIC in QUALIFIED_CALLS_OUT_PATTERNS
    assert CALLS_OUT_TYPESCRIPT in QUALIFIED_CALLS_OUT_PATTERNS
    assert LANGUAGE_DEFINITIONS["typescript"]["rules"]["calls_out"] is CALLS_OUT_TYPESCRIPT
    for lang in ("cpp", "csharp"):  # typescript adds postfix operators (#3641)
        assert LANGUAGE_DEFINITIONS[lang]["rules"]["calls_out"] is CALLS_OUT_C_STYLE_GENERIC
    assert LANGUAGE_DEFINITIONS["c"]["rules"]["calls_out"] is CALLS_OUT_C_STYLE  # go (#3645) and python have their own


@pytest.mark.parametrize(
    "text, callee",
    [
        ("static_cast<int>(x)", "static_cast"),
        ("pair<A,int>(a, 1)", "pair"),
        ("back_inserter<vector<wstring> >(out)", "back_inserter"),
        ("new Array<ExpressionRef>()", "Array"),
        ("new Map<string, number[]>()", "Map"),
        ("forward<T&&>(t)", "forward"),
        ("plain(x)", "plain"),
    ],
)
def test_generic_call_is_captured(text, callee):
    assert _callees(text) == [callee]


@pytest.mark.parametrize(
    "text",
    [
        "a < b > (c)",  # a comparison with blanks never opens a list
        "x<y || z>(w)",  # `|` never inside a type-argument list
        "f<a = b>(c)",  # nor `=`
        "a<b\n>(c)",  # one line only
        "g<h(1)>(2)",  # nor a call inside the brackets
    ],
)
def test_comparison_shapes_are_not_generic_calls(text):
    assert not any(name in {"a", "x", "f", "g"} for name in _callees(text))


@pytest.mark.parametrize(
    "text, callee",
    [
        ("function_cast<int (*)(PathTree::Node &, void *)>(callback)", "function_cast"),  # #6266 doomsday
        ("function_cast<void (*)(mobj_t *)>(item->action)(mo)", "function_cast"),
        ("reinterpret_cast<void (Foo::*)(int)>(p)", "reinterpret_cast"),
        ("pair<int (&)(int), char>(f, c)", "pair"),
        ("function_cast<void *>(sym)", "function_cast"),
    ],
)
def test_function_pointer_type_argument_is_captured(text, callee):
    """#6266: a `T (*)(args)` element does not end the type-argument list early."""
    assert _callees(text)[0] == callee


def test_function_pointer_type_argument_reaches_calls_out():
    cpp = (
        "void run1(void *cb) {\n    sink(function_cast<int (*)(const void *)>(cb), 0);\n}\n"
        "void run2(void *cb) {\n    auto f = function_cast<void (*)(int)>(cb);\n}\n"
    )
    calls = _calls("cpp", cpp)
    assert calls["run1"] == ["sink", "function_cast"]
    assert calls["run2"] == ["function_cast"]


def test_a_qt_emit_statement_keeps_the_call_it_prefixes():
    """#6266: `emit self().changed()` calls `self`; `emit` is a keyword, not the type of a declared variable."""
    cpp = "void run() {\n    emit self().modeChanged(1);\n    Foo v(2);\n}\n"
    calls = _calls("cpp", cpp)["run"]
    assert "self" in calls and "emit" not in calls
    assert "Foo" in calls and "v" not in calls


@pytest.mark.parametrize("loop", ["foreach (int x, list)", "Q_FOREACH (int x, list)"])
def test_a_qt_foreach_loop_is_no_unit_and_no_call(loop):
    """#6266: the loop's body calls belong to the enclosing function, and `foreach` is no callee."""
    funcs = _functions("cpp", "void A::f()\n{\n    " + loop + "\n    {\n        g(x);\n    }\n}\n")
    assert list(funcs) == ["A::f"]
    assert funcs["A::f"]["calls_out_to"] == ["g"]


@pytest.mark.parametrize("text", ["f<(*)(", "g<a (*)(" + "x" * 300 + ")>(1)", "h<(" + "*" * 50 + ")>(1)"])
def test_function_pointer_alternative_is_bounded(text):
    assert_redos_immune(CALLS_OUT_C_STYLE_GENERIC, text * 2000, timeout_sec=3.0)


def test_two_level_nested_type_arguments_are_a_known_gap():
    # One nesting level keeps the pattern bounded; `make<vector<vector<int>>>(` is missed.
    assert _callees("make<vector<vector<int>>>(n)") == []


def test_generic_calls_reach_calls_out():
    cpp = "void run(int a) {\n    auto x = static_cast<int>(a);\n    auto d = Object::cast_to<EditorDock>(w);\n}\n"
    funcs = _functions("cpp", cpp)
    assert funcs["run"]["calls_out_to"] == ["cast_to"]  # the named cast is a keyword (owner 2026-12-28, #12170)
    assert funcs["run"]["calls_out_qualifiers"]["cast_to"] == ["::Object"]
    ts = "function f() {\n  const x = new Array<ExpressionRef>();\n  return helper<number>(1);\n}\n"
    assert _calls("typescript", ts)["f"] == ["Array", "helper"]
    cs = "class C {\n  public int F(int a) {\n    var l = new List<int>();\n    return Go<string>(a);\n  }\n}\n"
    assert _calls("csharp", cs)["F"] == ["List", "Go"]


@pytest.mark.parametrize(
    "payload",
    [
        "a<" * 50000,
        "a<" + "b" * 100000,
        "a<" + "<b>" * 50000,
        "a<b" + ",c" * 50000 + ">",
        "x<" + " " * 100000 + ">(",
        ("f<g<h>" * 20000),
    ],
)
def test_generic_calls_out_redos_immunity(payload):
    assert_redos_immune(CALLS_OUT_C_STYLE_GENERIC, payload, timeout_sec=3.0)


# ----------------------------------------------------------------------------- 2. leaf recursion


def test_same_named_call_on_another_receiver_stays():
    # `this->` and its own class are recursion; `child->m(` is a call to another object's method,
    # which tree-sitter's side counts too. The bare `getText(` is kept for the call resolver (#5628).
    code = (
        "int Node::getText(int a) {\n    child->getText(a);\n    this->getText(a - 1);\n"
        "    Node::getText(0);\n    return getText(a - 2);\n}\n"
    )
    funcs = _functions("cpp", code)
    (name,) = funcs
    assert funcs[name]["calls_out_to"] == ["getText"]
    assert funcs[name]["calls_out_qualifiers"]["getText"] == ["child", ""]


def test_out_of_class_header_is_not_a_call_to_itself():
    code = "int Buffer::getLineOffsets(int a) {\n    return compute(a);\n}\n"
    calls = _calls("cpp", code)
    (name,) = calls
    assert name.endswith("getLineOffsets")
    assert calls[name] == ["compute"]


# ----------------------------------------------------------------------------- 3. Type var(args)

_DECLS = (
    "void run(Mutex m) {\n"
    '    EditorProgress progress("x", 3);\n'
    "    MutexLock lock(m);\n"
    "    static std::vector<int> v(10);\n"
    "    int n(5);\n"
    "    Foo* p(q);\n"
    "    Foo& r(s);\n"
    "    return compute(n);\n"
    "}\n"
)


def test_declared_variable_is_not_the_callee_its_type_is():
    calls = _calls("cpp", _DECLS)["run"]
    assert calls == ["EditorProgress", "MutexLock", "vector", "compute"]
    for var in ("progress", "lock", "v", "n", "p", "r"):
        assert var not in calls


def test_keyword_before_a_call_is_not_a_type():
    code = "Foo* make(int a) {\n    if (a) return build(a);\n    throw Error(a);\n    return new Widget(a);\n}\n"
    assert _calls("cpp", code)["make"] == ["build", "Error", "Widget"]


def test_own_header_return_type_is_not_a_call():
    # Only the body is read for declarations: `Status run(` is the unit's own header.
    code = "Status run(int a) {\n    return step(a);\n}\n"
    assert _calls("cpp", code)["run"] == ["step"]


def test_assignment_and_argument_positions_stay_calls():
    code = "void run() {\n    x = make(1);\n    use(a, b(c));\n}\n"
    assert _calls("cpp", code)["run"] == ["make", "use", "b"]


def test_member_call_after_a_comparison_is_not_a_declaration():
    # godot editor_node.cpp:865: the `>` of `->` is not a template close, so `i` is no type.
    code = "void run() {\n    for (int i = 0; i < renderer->get_item_count(); i++) {\n        p->x(i);\n    }\n}\n"
    assert _calls("cpp", code)["run"] == ["get_item_count", "x"]


def test_declarator_rewrite_is_cpp_only():
    # `Type var(` is not a declaration shape in C# or TypeScript.
    assert not LANGUAGE_DEFINITIONS["csharp"].get("calls_out_declarator_constructs")
    assert not LANGUAGE_DEFINITIONS["typescript"].get("calls_out_declarator_constructs")
    assert "calls_out_declarator_constructs" not in LANGUAGE_DEFINITIONS["cpp"]["rules"]


# ----------------------------------------------------------------------------- postfix operators (#3641)

# (language, source, callees of `run` in source order). TypeScript's `run!()` / `run?.()` are pinned in #9998's tests.
_POSTFIX_CASES = [
    ("javascript", "function run(h) {\n  one?.();\n  h.two?.(1);\n  three ?. (2);\n}\n", ["one", "two", "three"]),
    ("javascript", "function run(a) {\n  return one?.5:(a) || a?.[0] || a!=(2);\n}\n", []),
    ("dart", "void run(h) {\n  one!(1);\n  h.two!(2);\n  three!<int>(3);\n}\n", ["one", "two", "three"]),
    ("dart", "bool run(a) {\n  if (a is!(int,)) return!(a);\n  return a!=(2);\n}\n", []),
    ("swift", "func run(h: H) {\n  one?(1)\n  h.two!(2)\n  three?(3)\n}\n", ["one", "two", "three"]),
    ("swift", "func run(a: Bool) {\n  let x = a ? (1) : (2)\n  let y = try?(load)\n  let z = x as!(Int)\n}\n", []),
    ("kotlin", "fun run(h: H) {\n  one!!(1)\n  h.two!!(2)\n}\n", ["one", "two"]),
    ("kotlin", "fun run(a: Boolean, b: Int?) {\n  if (b != (1)) return!!(a)\n  val c = b!!.inc\n}\n", []),
]


@pytest.mark.parametrize("lang, code, callees", _POSTFIX_CASES)
def test_postfix_operator_call(lang, code, callees):
    assert _calls(lang, code)["run"] == callees


def test_postfix_call_keeps_its_receiver():
    for lang, code in (
        ("javascript", "function run(h) {\n  h.two?.();\n}\n"),
        ("dart", "void run(h) {\n  h.two!();\n}\n"),
        ("swift", "func run(h: H) {\n  h.two?()\n}\n"),
        ("kotlin", "fun run(h: H) {\n  h.two!!()\n}\n"),
    ):
        assert _functions(lang, code)["run"]["calls_out_qualifiers"]["two"] == ["h"], lang


# #10124 (CALL-JS-017): the rest of the optional call's input class, in both JS and TS. Each entry is the body of
# `main`, then every callee with the receiver it keeps ("" for a bare name).
_OPTIONAL_CALL_CASES = {
    "newline-after": ("run?.\n();", {"run": [""]}),
    "newline-before": ("run\n?.();", {"run": [""]}),
    "chain": ("a?.b?.run?.(1);", {"run": ["a.b"]}),
    "private-member": ("this.#run?.();", {"run": ["this"]}),
    "super-member": ("super.run?.();", {"run": ["super"]}),
    "await": ("await run?.();", {"run": [""]}),
    "nested-argument": ("run?.(other?.());", {"run": [""], "other": [""]}),
    "template-hole": ("return `a ${run?.()} b`;", {"run": [""]}),
    "string-and-comment-text": ("return 'no?.()'; // no?.()\n/* no?.() */", {}),
    "optional-index-member-and-ternary": ("return a?.[0] || a?.b || (a ?.5 : (b));", {}),
}


@pytest.mark.parametrize("lang", ["javascript", "typescript"])
@pytest.mark.parametrize("body, receivers", _OPTIONAL_CALL_CASES.values(), ids=_OPTIONAL_CALL_CASES.keys())
def test_optional_call_input_class(lang, body, receivers):
    main = _functions(lang, f"class C extends B {{\n  async main(a) {{\n    {body}\n  }}\n}}\n")["main"]
    assert main["calls_out_to"] == list(receivers)
    assert main.get("calls_out_qualifiers", {}) == receivers


def test_failable_initializer_header_is_not_a_call():
    code = "struct S {\n  init?(raw: Int) {\n    check(raw)\n  }\n}\n"
    assert [c for calls in _calls("swift", code).values() for c in calls] == ["check"]


@pytest.mark.parametrize(
    "pattern",
    [CALLS_OUT_JAVASCRIPT, CALLS_OUT_DART, CALLS_OUT_SWIFT, CALLS_OUT_KOTLIN],
    ids=["js", "dart", "swift", "kotlin"],
)
def test_postfix_patterns_are_redos_immune(pattern):
    assert pattern in QUALIFIED_CALLS_OUT_PATTERNS
    for payload in ("a" + " " * 100_000, "a?." + " " * 100_000, "a" + "!" * 100_000, "a?" * 50_000):
        assert_redos_immune(pattern, payload, timeout_sec=3.0)


# #10124: a postfix operator beside the type arguments. Checked against TypeScript 6.0.2's parser: `?.` after the
# list is a call; `!` after it is not (`run<T>!(x)` is `(run < T) > !x`, `run<T>!()` a syntax error).
_TYPE_ARGUMENT_POSTFIX_CASES = {
    "bare": ("run<T>?.();", {"run": [""]}),
    "member": ("o.run<T>?.(1);", {"run": ["o"]}),
    "optional-member": ("o?.run<T>?.();", {"run": ["o"]}),
    "nested-arguments": ("run<A<B>, C>?.();", {"run": [""]}),
    "blank-before": ("run<T> ?.();", {"run": [""]}),
    "newline-before": ("run<T>\n?.();", {"run": [""]}),
    "newline-after": ("run<T>?.\n(a);", {"run": [""]}),
    "non-null-before-list": ("run!<T>?.();", {"run": [""]}),
    "non-null-after-list": ("run<T>!(a); o.run<T>!(a); run<T>!!(a);", {}),
    "string-and-comment-text": ("return 'no<T>?.()'; // no<T>?.()\n/* no<T>?.() */", {}),
    "comparison-and-ternary": ("return a<b>?.5:(c) || d > e?.[0];", {}),
}


@pytest.mark.parametrize(
    "body, receivers", _TYPE_ARGUMENT_POSTFIX_CASES.values(), ids=_TYPE_ARGUMENT_POSTFIX_CASES.keys()
)
def test_type_argument_postfix_input_class(body, receivers):
    main = _functions("typescript", f"class C {{\n  main(a) {{\n    {body}\n  }}\n}}\n")["main"]
    assert main["calls_out_to"] == list(receivers)
    assert main.get("calls_out_qualifiers", {}) == receivers


@pytest.mark.parametrize(
    "payload",
    ["a<b>" + " " * 100_000, "a<b>?." + " " * 100_000, "a<b>" + "\n" * 100_000, "a<b>?" * 20_000],
    ids=["blanks", "optional-blanks", "newlines", "repeated"],
)
def test_type_argument_postfix_is_redos_immune(payload):
    assert_redos_immune(CALLS_OUT_TYPESCRIPT, payload, timeout_sec=3.0)
