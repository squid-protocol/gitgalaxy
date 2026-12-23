"""#11127: which JS/TS locals hold a call's result, where its receivers come from, and which namespace typed them."""

from gitgalaxy.core.receiver_types import (
    js_call_result_heads,
    js_local_value_scopes,
    js_parameter_calls,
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
