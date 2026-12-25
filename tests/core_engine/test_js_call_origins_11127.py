"""#11127: which JS/TS locals hold a call's result, where its receivers come from, and which namespace typed them."""

from gitgalaxy.core.import_renames import import_renames
from gitgalaxy.core.receiver_types import (
    js_call_result_heads,
    js_factory_of,
    js_field_call_heads,
    js_field_namespaces,
    js_local_value_scopes,
    js_module_values,
    js_parameter_calls,
    js_returned_names,
    js_type_namespaces,
)


def _calls(code: str, name: str) -> bool:
    return name in js_parameter_calls(code, [name], js_local_value_scopes(code))


def test_local_value_call_is_marked_inside_its_block_only():
    assert _calls("function a(cb) {\n  const done = wrap(cb);\n  done();\n}\n", "done")
    assert _calls("function a() {\n  const stop = await this.start<T>(1)\n  stop();\n}\n", "stop")
    assert not _calls("function a(x) {\n  if (x) {\n    const done = wrap(x);\n  }\n  done();\n}\n", "done")
    assert not _calls("function a() {\n  done();\n  const done = wrap(1);\n}\n", "done")


def test_initializers_that_are_not_a_returned_value_keep_the_edge():
    for init in (
        "require('./util')",
        "import('./util')",
        "handler.bind(this)",
        "useCallback(() => 1, [])",
        "memo(function () {})",
        "new Thing()",
        "make().pick",
        "make()\n    .then(pick)",
    ):
        assert not _calls(f"function a() {{\n  const run = {init};\n  run();\n}}\n", "run"), init


def test_call_result_head_needs_one_origin():
    one = "const s = net.connect(80);\ns.once('x');\n"
    assert js_call_result_heads(one, ["s"]) == {"s": "net"}
    assert js_call_result_heads(one + "{ const s = other.open(); }\n", ["s"]) == {}
    assert js_call_result_heads(one + "{ const s = jar; }\n", ["s"]) == {}


def test_namespace_belongs_to_the_class_the_receiver_was_typed_with():
    code = "const s = new net.Socket();\nfunction f(t: tls.TLSSocket) {}\n"
    assert js_type_namespaces(code, {"s": "Socket", "t": "TLSSocket"}) == {"s": "net", "t": "tls"}
    assert js_type_namespaces(code, {"s": "Other"}) == {}


def test_destructured_call_results_bind_their_names_not_their_defaults():
    assert _calls("function a() {\n  const { x: done } = make();\n  done();\n}\n", "done")
    assert _calls("function a() {\n  const [value, done]: Pair = useThing(() => 1);\n  done();\n}\n", "done")
    assert not _calls("function a() {\n  const { cb = noop } = make();\n  noop();\n}\n", "noop")
    for init in ("require('./util')", "await import('./util')", "jest.requireActual('./util')"):
        assert not _calls(f"function a() {{\n  const {{ run }} = {init};\n  run();\n}}\n", "run"), init


def test_names_a_same_file_factory_declares_keep_their_edge_when_destructured_back():
    made = "function make() {\n  return { add };\n  function add(x) {}\n}\n"
    use = "function a() {\n  const { add } = make();\n  add(1);\n}\n"
    assert not _calls(made + use, "add")
    assert _calls("function make() {\n  return lib();\n}\n" + use, "add")


def test_a_picked_value_runs_itself_unless_it_names_the_local():
    for init in ("a || b", "this.handlers[kind]", "ok ? first : second", "opts.cb ?? noop"):
        assert _calls(f"function f() {{\n  const run = {init};\n  run();\n}}\n", "run"), init
    for init in ("util.run", "opts.quiet || run", "a || (() => 1)", "{ go: 1 }", "x\n    || run"):
        assert not _calls(f"function f() {{\n  const run = {init};\n  run();\n}}\n", "run"), init


def test_a_late_assigned_local_needs_every_assignment_to_be_its_own_value():
    late = "function f() {\n  let run;\n  run = wrap(1);\n  run();\n}\n"
    assert _calls(late, "run")
    for other in ("run = util.run;", "run = () => 1;", "run ||= other;"):
        assert not _calls(late.replace("run();", f"{other}\n  run();"), "run"), other
    assert not _calls("function f() {\n  let run;\n  run();\n}\n", "run")
    one = "let s;\ns = null;\ns = net.connect(80);\ns.once('x');\n"
    assert js_call_result_heads(one, ["s"]) == {"s": "net"}
    assert js_call_result_heads(one + "s = jar;\n", ["s"]) == {}


def test_field_namespace_needs_every_typing_of_the_name_to_agree():
    one = "class A {\n  private s: net.Socket;\n}\n"
    assert js_field_namespaces(one) == {"s": "net"}
    assert js_field_namespaces("class A {\n  s = new net.Socket();\n}\n") == {"s": "net"}
    assert js_field_namespaces(one + "class B {\n  s: Socket;\n}\n") == {}


def test_a_destructure_from_a_field_or_parameter_binds_its_names():
    use = "  const {{ run }} = {};\n  run();\n}}\n"
    for source in ("this.props", "props", "props.handlers"):
        assert _calls("function f(props) {\n" + use.format(source), "run"), source
    for source in ("utils", "this", "require('./util')"):
        assert not _calls("function f(props) {\n" + use.format(source), "run"), source


def test_module_values_are_the_column_0_declarations_with_their_own_value():
    code = (
        "const a = x || y;\nexport const { b } = make();\nconst c = util.c;\nfunction f() {\n  const d = x || y;\n}\n"
    )
    assert js_module_values(code) == {"a": "", "b": "make"}


def test_a_two_name_declaration_counts_as_each_names_declaration():
    code = "function f() {\n  let a, run;\n  run = wrap(1);\n  run();\n}\n"
    assert _calls(code, "run")
    assert not _calls(code.replace("wrap(1)", "util.run"), "run")


def test_field_call_heads_need_every_assignment_to_be_one_calls_result():
    one = "this.s = null;\nthis.s = net.connect(80);\n"
    assert js_field_call_heads(one) == {"s": "net"}
    for other in ("this.s = jar;\n", "this.s = tls.connect(1);\n", "this.s ||= net.connect(1);\n"):
        assert js_field_call_heads(one + other) == {}, other


def _factory(code: str) -> str:
    return js_factory_of(code, "add", js_local_value_scopes(code))


def test_a_destructured_name_carries_the_factory_that_returned_it():
    use = "function f() {{\n  const {} = {};\n  add(1);\n}}\n"
    for init, factory in (
        ("createAdder()", "createAdder"),
        ("await createAdder<T>(1, g(2));", "createAdder"),
        ("this.make()", "this.make"),
        ("builder?.make()", "builder.make"),
    ):
        assert _factory(use.format("{ add }", init)) == factory, init


def test_no_factory_when_the_name_is_not_a_member_of_what_the_call_returns():
    use = "function f() {{\n  const {} = {};\n  add(1);\n}}\n"
    for pattern in ("[...add]", "[[add]]", "{ a, ...add }", "{ a: { b }, add }", "{ 'a-b': add }"):
        assert _factory(use.format(pattern, "make()")) == "", pattern
    for init in ("make().settings", "make() || {}", "make()\n    .then(pick)", "a.b.make()"):
        assert _factory(use.format("{ add }", init)) == "", init
    two = use.format("{ add }", "make()")
    assert _factory(two + two.replace("make", "other")) == ""


def test_an_array_element_carries_its_position():
    use = "function f() {{\n  const {} = make();\n  add(1);\n}}\n"
    for pattern, at in (("[add]", 0), ("[a, add]", 1), ("[, , add]", 2), ("[add = noop, b]", 0)):
        assert _factory(use.format(pattern)) == f"make#{at}", pattern


def test_the_returned_array_keeps_only_the_functions_declared_inside_by_position():
    body = "function make() {\n  function add() {}\n  const sub = () => {};\n  %s\n}\n"
    for ret, names in (
        ("return [add, sub];", "add,sub"),
        ("return [sub, value, add] as const;", "sub,,add"),
        ("return [value];", ""),
        ("return { add };", ""),
        ("return [add].map(wrap);", ""),
        ("return [add, ...rest];", ""),
    ):
        assert js_returned_names(body % ret) == names, ret
    # a nested function's return is not the factory's; two returns of its own are not one answer
    assert js_returned_names("function f() {\n  function a() {\n    return [a];\n  }\n}\n") == ""
    assert js_returned_names(body % "return [add];\n  return [sub];") == ""
    # a guard return hands nothing to a destructure; any other second value leaves it unknown
    assert js_returned_names(body % "if (x) return null;\n  return [add];") == "add"
    assert js_returned_names(body % "if (x) return;\n  if (y) return [add];\n  return [add];") == "add"
    assert js_returned_names(body % "if (x) return other;\n  return [add];") == ""


def test_a_renamed_member_carries_the_name_the_factory_returned():
    use = "function f() {{\n  const {{ {} }} = createAdder();\n  add(1);\n}}\n"
    assert _factory(use.format("plus: add")) == "createAdder#plus"
    assert _factory(use.format("plus: add = noop")) == "createAdder#plus"
    assert _factory(use.format("add: add")) == "createAdder"
    two = use.format("plus: add")
    assert _factory(two + two.replace("plus", "minus").replace("f()", "g()")) == ""


def test_a_column_0_require_rename_is_a_rename_and_a_block_one_is_not():
    code = "const { add: plus, sub } = require('');\nfunction f() {\n  const { a: b } = require('');\n}\n"
    assert import_renames("javascript", code) == {"plus": "add"}
