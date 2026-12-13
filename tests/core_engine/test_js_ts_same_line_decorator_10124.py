"""#10124: a decorator on the member's own line, or a function type in the return annotation, keeps the method."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly  # noqa: E402

LANGS = ("javascript", "typescript")


def _scan(lang, code):
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    functions = [f for f in out["functions"] if f["name"] != "__global_context__"]
    return functions, out["equations"]["func_start"]


def _units(lang, code):
    functions, count = _scan(lang, code)
    assert count == len(functions)  # #2753: the count and the function list agree
    return [
        (f["name"], f.get("decorated_by"), f["calls_out_to"], f["args_count"], f.get("def_shape"), f["loc"])
        for f in functions
    ]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    ("decorators", "member", "name"),
    [
        ("@Get()", "findAll() {\n    run();\n  }", "findAll"),
        ("@a @b(1)", "static make() {\n    run();\n  }", "make"),
        ("@d", "get v() {\n    return run();\n  }", "v"),
        ("@d", "async *gen() {\n    run();\n  }", "gen"),
        ("@d()", "handle = () => {\n    run();\n  }", "handle"),
        ("@On('click', ['$event'])", "onClick(e) {\n    run();\n  }", "onClick"),
        ("@c(foo(1))", "if(a) {\n    run();\n  }", "if"),
        ("@c(() => X)", "delete(a) {\n    run();\n  }", "delete"),
        ("@p({\n    type: String,\n  })", "foo() {\n    run();\n  }", "foo"),
    ],
)
def test_a_same_line_decorator_reads_like_one_on_the_line_above(lang, decorators, member, name):
    same = _units(lang, f"class A {{\n  {decorators} {member}\n}}\n")
    above = _units(lang, f"class A {{\n  {decorators}\n  {member}\n}}\n")
    assert same == above
    assert [(u[0], u[2]) for u in same] == [(name, ["run"])]
    assert same[0][1]  # the decorator edge is kept


@pytest.mark.parametrize("lang", LANGS)
def test_members_around_a_decorated_one_are_unchanged(lang):
    code = "class A {\n  a() {}\n  @x(y())\n  @d b() {}\n  c() {}\n}\n"
    assert [(u[0], u[1]) for u in _units(lang, code)] == [("a", None), ("b", ["x", "d"]), ("c", None)]
    functions, _ = _scan(lang, code)
    assert [f["hit_vector"].get("decorators", 0) for f in functions] == [0, 2, 0]


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize(
    "code",
    [
        "class A {\n  @Input() name;\n}\n",
        "class A {\n  @Input() name = foo();\n}\n",
        "class A {\n  @Prop({ default: () => [] }) list;\n}\n",
        "class A {\n  s = `\n  @d() fake() {}\n  `;\n}\n",
        "/*\n  @d() fake() {}\n*/\nclass A {}\n",
        "@Component({ selector: 'x' })\nexport class A {}\n",
    ],
)
def test_a_decorated_field_class_or_quoted_text_is_not_a_method(lang, code):
    assert _units(lang, code) == []


def test_a_parameter_decorator_does_not_make_a_method():
    code = "class A {\n  constructor(\n    @Inject(forwardRef(() => B)) private b: B,\n  ) {}\n}\n"
    assert "b" not in [u[0] for u in _units("typescript", code)]


@pytest.mark.parametrize("name", ["foo", "if"])
@pytest.mark.parametrize(
    "annotation",
    [
        "() => void",
        "(x: T) => U | { b: 1 }",
        "() => { a: 1 }",
        "Promise<() => { a: 1 }>",
        "() => () => { a: 1 }",
    ],
)
def test_a_function_typed_return_keeps_the_body_and_the_signature(name, annotation):
    body = _units("typescript", f"class A {{\n  {name}(a): {annotation} {{\n    run();\n  }}\n}}\n")
    assert body == [(name, None, ["run"], 1, "member", 3)]
    signature = _units("typescript", f"interface I {{\n  {name}(a): {annotation};\n}}\n")
    assert signature == [(name, None, [], 1, "signature", 1)]


@pytest.mark.parametrize(
    "code",
    [
        "function foo(a): () => { a: 1 } {\n  run();\n}\n",
        "export async function foo(a): () => { a: 1 } {\n  run();\n}\n",
        "class A {\n  @d() foo(a): () => { a: 1 } {\n    run();\n  }\n}\n",
    ],
)
def test_a_function_typed_return_on_a_function_or_a_decorated_method(code):
    assert [(u[0], u[2]) for u in _units("typescript", code)] == [("foo", ["run"])]


def test_a_ternary_arm_is_not_read_as_a_return_type():
    code = "class A {\n  m() {\n    c ? f(a) : (x) => { run(x); };\n  }\n}\n"
    assert [(u[0], u[2], u[5]) for u in _units("typescript", code)] == [("m", ["f", "run"], 3)]


def test_a_typed_async_arrow_argument_is_not_a_method_named_async():
    code = "function m() {\n  go(id, async (...a: x[]): Promise<any> => {\n    run();\n  });\n}\n"
    functions, _ = _scan("typescript", code)
    assert [(f["name"], f["calls_out_to"]) for f in functions] == [("m", ["go", "run"])]


@pytest.mark.parametrize(
    "line",
    ["  @d @d @d @d @d m{i}() {{}}\n", "  m{i}(a): () => {{ a: 1 }} {{}}\n"],
)
def test_the_new_readings_stay_linear(line):
    def run(n):
        _scan("typescript", "class A {\n" + "".join(line.format(i=i) for i in range(n)) + "}\n")

    assert_scales_linearly(run, 100, 400)
