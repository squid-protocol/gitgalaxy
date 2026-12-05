"""#10124 (CALL-JS-008): the code a JS/TS module runs at import has calls, kept in `__global_context__`."""

import pytest

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_MODULE = "__global_context__"


def _file(code: str, path: str = "app.js", lang: str = "javascript") -> dict:
    result = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, path)
    result["path"] = path
    result["lang_id"] = lang
    return result


def _module_calls(code: str, lang: str = "javascript") -> list[str]:
    result = _file(code, "app.ts" if lang == "typescript" else "app.js", lang)
    return sorted(c for f in result["functions"] if f["name"] == _MODULE for c in f["calls_out_to"])


@pytest.mark.parametrize(
    ("code", "calls"),
    [
        ("run();\n", ["run"]),
        ("(function () { run(); })();\n(() => { go(); })();\n", ["go", "run"]),
        ("describe('x', function () { it('y', () => { run(); }); });\n", ["describe", "it", "run"]),
        ("new Store();\nconst r = createRouter();\n", ["Store", "createRouter"]),
        ("export class C { a = make(); static b = build(); }\n", ["build", "make"]),
        ("class E extends mix({ a: 1 }) {}\n", ["mix"]),
        ("function a() { b() } c();\n", ["c"]),
        ("if (ok()) { yes(); }\ntry { t() } catch (e) { h(e) }\n", ["h", "ok", "t", "yes"]),
        ("switch (k()) { case v(): w(); }\n", ["k", "v", "w"]),
        ("const r = c ? f(a) : { b: g() };\n", ["f", "g"]),
        ("const s = `tpl ${h()}`;\n", ["h"]),
    ],
)
def test_module_code_calls(code, calls):
    assert _module_calls(code) == calls


@pytest.mark.parametrize(
    "code",
    [
        "const s = 'run()'; // go()\n/* no() */\n",
        "const o = { 'a b'() { run() }, 1() { go() }, [k]() { h() } };\n",
    ],
)
def test_what_is_not_module_code_in_javascript(code):
    assert _module_calls(code) == []


@pytest.mark.parametrize(
    ("code", "calls"),
    [
        ("class D { @Input() set value(v) { run() } }\n", ["Input"]),
        ("@Component({ s: f() })\nclass D { @Input() name }\n", ["Component", "Input", "f"]),
        ("@sealed\nclass D { @readonly name }\n", []),
    ],
)
def test_a_decorator_factory_is_a_module_call_and_a_bare_decorator_is_not(code, calls):
    assert _module_calls(code) == calls


@pytest.mark.parametrize(
    "code",
    [
        "declare class K {\n  constructor(x: number);\n  foo(a: string): void;\n}\n",
        "declare module 'x' {\n  export function h(a): void;\n}\n",
        "export abstract class Z {\n  abstract c(): void;\n  protected abstract d(x);\n  m(a: string): void\n}\n",
        "interface I { a(): void }\ntype T = { b(): void };\n",
    ],
)
def test_ambient_and_bodiless_signatures_are_not_calls(code):
    assert _module_calls(code, "typescript") == []


def test_a_call_inside_a_unit_stays_with_that_unit():
    result = _file("export function main() {\n  return run();\n}\nboot();\n")
    calls = {f["name"]: sorted(f["calls_out_to"]) for f in result["functions"]}
    assert calls == {"main": ["run"], _MODULE: ["boot"]}


def test_the_module_unit_carries_no_weight():
    (unit,) = [f for f in _file("run();\n")["functions"] if f["name"] == _MODULE]
    assert unit["calls_only"] is True
    assert (unit["magnitude"], unit["mag"], unit["impact"]) == (0.0, 0.0, 0.0)


def test_a_module_bindings_type_does_not_reach_a_function():
    # `store` is a parameter in `main`: the module's `new Store()` says nothing about it.
    app = "const store = new Store();\nstore.boot();\nexport function main(store) {\n  return store.save();\n}\n"
    other = "export class Store {\n  save() {}\n  boot() {}\n}\nexport class Disk {\n  save() {}\n}\n"
    sites = resolve_calls([_file(app), _file(other, "store.js")], [])[0]
    assert not [s for s in sites if s["src_name"] == "main" and s["resolution"] == "receiver_class"]
