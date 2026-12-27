"""#10709 / #10711: what a JS/TS unit's parameters bind, the fact behind four false call edges.

The end-to-end edges are the graph-shape cases CALL-TS-133..140; these cover the scope reader itself.
"""

import pytest

from gitgalaxy.core.receiver_types import file_field_types, js_callback_receivers, js_param_scopes, js_parameter_calls


@pytest.mark.parametrize(
    "code",
    [
        "run() { return new Promise<number>(resolve => { resolve(1); }); }",
        "run() { return new Promise((resolve, reject) => resolve(1)); }",
        "run() { return new Promise(function (resolve) { resolve(1); }); }",
        "run(resolve: () => void): void { resolve(); }",
        "run = async ({ resolve }: Deferred): Promise<void> => { resolve?.(); };",
    ],
)
def test_call_of_a_bound_parameter(code):
    assert js_parameter_calls(code, ["resolve"], js_param_scopes(code)) == {"resolve"}


@pytest.mark.parametrize(
    "code",
    [
        "main(items) { items.map((resolve) => resolve.id); return resolve('x'); }",
        "main(items) { items.map((other) => resolve(other)); }",
        "main({ resolve: done }) { resolve(); }",
    ],
)
def test_call_outside_every_binding_scope_is_kept(code):
    assert js_parameter_calls(code, ["resolve"], js_param_scopes(code)) == set()


def test_callback_parameter_names_the_call_it_arrives_from():
    code = "main(url) { http.get(url, (res) => { res.write('x'); }); each(list, item => item.run()); }"
    assert js_callback_receivers(["res", "item", "url"], js_param_scopes(code)) == {"res": "http", "item": "each"}


def test_a_name_two_different_calls_bind_has_no_origin():
    code = "main() { http.get(a, r => r.on()); list.map(r => r.on()); }"
    assert js_callback_receivers(["r"], js_param_scopes(code)) == {}


@pytest.mark.parametrize(
    ("member", "field"),
    [
        ("items: number[] = [];", "items"),
        ("private readonly names?: readonly string[];", "names"),
        ("cache = new Map<string, number>();", "cache"),
    ],
)
def test_a_field_holding_a_built_in_container_is_typed(member, field):
    fields = file_field_types("typescript", "class Station {\n  " + member + "\n}\n")
    assert fields[field] == ("Map" if field == "cache" else "Array")


def test_an_array_type_inside_a_method_is_no_field():
    code = "class Station {\n  run() {\n    const items: number[] = [];\n  }\n}\n"
    assert "items" not in file_field_types("typescript", code)
