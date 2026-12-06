"""#8161 (X6): calls inside JS/TS template-literal holes and Python f-string holes are calls, and a JS/TS
regex literal holding a quote or backtick no longer pairs with a later one and hides the units between.
#3641 (CALL-JS-019): a tagged template calls its tag."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor, _call_arity
from gitgalaxy.core.template_holes import expose_js_holes, expose_python_holes
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly


def _units(lang: str, code: str) -> dict[str, list[str]]:
    parsed = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return {fn["name"]: fn["calls_out_to"] for fn in parsed["functions"]}


TS = (
    "export function helper(n: number): string {\n  return String(n);\n}\n"
    "export function wrap(s: string): string {\n  return s;\n}\n"
    "export function c_tpl(n: number): string {\n"
    "  return `value ${helper(n)} and ${wrap(`inner ${helper(n + 1)}`)} done`;\n"
    "}\n"
    "export function c_obj(n: number): string {\n  return `${ { a: helper(n) }.a }`;\n}\n"
    "export function c_plain(): string {\n  return `no ${'holes'} here(x)` + 'f(y)';\n}\n"
)


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
def test_calls_in_template_holes_are_found(lang):
    code = TS if lang == "typescript" else TS.replace(": number", "").replace(": string", "")
    units = _units(lang, code)
    assert set(units["c_tpl"]) == {"helper", "wrap"}
    assert units["c_obj"] == ["helper"]
    assert units["c_plain"] == []  # literal text is never a call


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
def test_regex_literal_with_a_backtick_hides_no_unit(lang):
    code = (
        "export const re1 = /^[a-z`{|}~-]+$/;\n\n"
        "export function lost1() {\n  return helperX();\n}\n\n"
        "const tpl = `abc`;\n\n"
        "export const ok = (s) => /^['`]+$/.test(s);\n\n"
        "export function lost2() {\n  return helperX();\n}\n\n"
        "export function helperX() {\n  return 1;\n}\n"
    )
    units = _units(lang, code)
    assert units["lost1"] == ["helperX"]
    assert units["lost2"] == ["helperX"]


def test_python_fstring_holes_are_calls():
    code = (
        "def helper(x):\n    return x\n\n\n"
        "def tf():\n    return 1\n\n\n"
        "def t_fstring(v):\n"
        "    return f\"value={tf()} {helper(v)!r:>10} {{literal()}} {v['k']}\"\n\n\n"
        "def t_nested(v):\n"
        '    return f"{helper(f\'{tf()}\')}" + rf"\\d{helper(2)}" + "{notacall()}"\n\n\n'
        'def t_triple(v):\n    return f"""\n    {helper(v)}\n    """\n'
    )
    units = _units("python", code)
    assert set(units["t_fstring"]) == {"tf", "helper"}  # `{{literal()}}` is escaped text
    assert set(units["t_nested"]) == {"helper", "tf"}  # a plain string's `{notacall()}` is text
    assert units["t_triple"] == ["helper"]


@pytest.mark.parametrize(
    "src,expected",
    [
        ("a = `x ${f(1)} y`;", 'a = ""+(f(1));'),
        ("a = `x\n${f(1)}`;", 'a = ""\n+(f(1));'),
        ("a = `plain`;", "a = `plain`;"),
        ("a = '${f()}';", "a = '${f()}';"),
        ("// `${f()}`\nb", "// `${f()}`\nb"),
        ("r = /`/; t = `${g()}`", 'r = /`/; t = ""+(g())'),
        ("q = a / b / `${g()}`.length", 'q = a / b / ""+(g()).length'),
    ],
)
def test_expose_js_holes(src, expected):
    assert expose_js_holes(src) == expected


@pytest.mark.parametrize(
    "src,expected",
    [
        ('x = f"a {g(1)} b"', 'x = ""+(g(1))'),
        ('x = f"{a!r} {b:>{w}} {c=}"', 'x = ""+(a)+(b)+(c)'),
        ('x = f"{{g()}}"', 'x = ""'),
        ('x = "{g()}"', 'x = "{g()}"'),
        ("# f'{g()}'\ny", "# f'{g()}'\ny"),
        ('elif"{g()}"', 'elif"{g()}"'),
    ],
)
def test_expose_python_holes(src, expected):
    assert expose_python_holes(src) == expected


def _calls_in_main(lang: str, body: str) -> list[str]:
    return sorted(_units(lang, "function main(x) {\n  " + body + ";\n}\n")["main"])


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
@pytest.mark.parametrize(
    "body,calls",
    [
        ("return run`a ${x}`", ["run"]),
        ("return run`no holes`", ["run"]),
        ("return h.run`x`", ["run"]),
        ("return this.#run`x`", ["run"]),
        ("return m.of`x`", ["of"]),  # a keyword after a dot is a property
        ("return run`a\n  b ${g()}\n`", ["g", "run"]),
        ("return `${run`x`}`", ["run"]),  # inside an untagged hole
        ("return run`${g`y`}`", ["g", "run"]),
        ("return run`\\``", ["run"]),  # an escaped backtick does not close it
        # not tags
        ("return`x`", []),
        ("return typeof`x`", []),
        ("return [...await`x`]", []),
        ("return 'run`x`'", []),
        ("// run`x`\n  return 1", []),
        ("/* run`x` */ return 1", []),
        ("return /run`x`/", []),
        ("return x=>`a`", []),
        ("return run`open", []),  # unclosed
        ("return <p>Run `npm` now</p>", []),  # JSX prose
        ("return <code>`x`</code>", []),
        # #10124 (CALL-JS-057): spaced from its template, where a value may start
        ("return run `x`", ["run"]),
        ("return run\t`x`", ["run"]),
        ("return run\n`x`", ["run"]),
        ("return run \n\n  `a ${g()}`", ["g", "run"]),
        ("return h.run `x`", ["run"]),
        ("return h?.run `x`", ["run"]),
        ("return a\n    .run `x`", ["run"]),
        ("return this.#run `x`", ["run"]),
        ("return m.return `x`", ["return"]),  # a keyword after a dot is a property
        ("return m.return`x`", ["return"]),
        ("return await run `x`", ["run"]),
        ("return (x) => run `x`", ["run"]),
        ("const a = run `x`", ["run"]),
        ("return g(1, run `x`)", ["g", "run"]),
        ("const a = x || run `x`", ["run"]),
        ("const a = 1\n  run `x`", ["run"]),
        ("// note\n  run `x`", ["run"]),
        # spaced, but not shown to be a tag
        ("return `x`", []),
        ("return typeof `x`", []),
        ("return x in `x`", []),
        ("switch (x) { case `a`: break }", []),
        ("for (;;) { break\n`x` }", []),
        ("return see the `x`", []),
        ("return new run `x`", []),
        ("return make() `x`", ["make"]),
        ("return tags[0] `x`", []),
        ("return a > `x`", []),
        ("return 'a, run `x`'", []),
        ("// a, run `x`\n  return 1", []),
        ("return 1 // a, run\n  `x`", []),
        ("return /* a, run */ `x`", []),
        ("/* a,\n run */ `x`", []),
        ("return /a, run `x`/", []),
        ("return run `open", []),
        ("return <p>\n  Run `npm` now</p>", []),
        ("return <p>(run `npm`) <br /></p>", []),
        # no name to call (calls_out contract, C1): only an inner call is listed
        ("return tags[0]`x`", []),
        ("return make()`x`", ["make"]),
        ("return styled(B)`x`", ["styled"]),
    ],
)
def test_tagged_templates(lang, body, calls):
    assert _calls_in_main(lang, body) == calls


@pytest.mark.parametrize("body", ["return run<T>`x`", "return run!`x`", "return h.run<Array<T>>`x ${1}`"])
def test_tagged_templates_with_typescript_syntax(body):
    assert _calls_in_main("typescript", body) == ["run"]


@pytest.mark.parametrize(
    "body",
    [
        "let a: readonly `x`[]",
        "let a: keyof `x`",
        "let a: T extends `x` ? U : `y`",
        "return v as `x`",
        "return v satisfies `x`",
    ],
)
def test_spaced_template_types_call_nothing(body):
    assert _calls_in_main("typescript", body) == []


def test_spaced_tag_keeps_arity_and_lines():
    out = expose_js_holes("run\n  `a ${x} b ${f(y)}`;")
    assert out == "run\n  (0,(x),(f(y)));"
    assert _call_arity(out, len("run")) == 3


@pytest.mark.parametrize("unit", ["a" + " " * 50 + "`x` ", "a." * 20 + "b `x` ", "w word `x` "])
def test_spaced_tag_lookback_is_linear(unit):
    assert_scales_linearly(lambda n: expose_js_holes(unit * n), 2000, 16000, what="spaced tag lookback")


@pytest.mark.parametrize("body", ["type A = `a-${string}`", "let y: x extends `a${infer B}` ? B : never"])
def test_template_literal_types_call_nothing(body):
    assert _calls_in_main("typescript", body) == []


@pytest.mark.parametrize(
    "src,expected",
    [
        ("run`a`", "run(0)"),
        ("run`a ${x} b ${f(y)}`", "run(0,(x),(f(y)))"),
        ("run`a\nb`", "run(0\n)"),
    ],
)
def test_expose_tagged_templates(src, expected):
    out = expose_js_holes(src)
    assert out == expected
    # the strings array and then one argument per substitution
    assert _call_arity(out, len("run")) == 1 + src.count("${")


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
@pytest.mark.parametrize(
    "body,calls",
    [
        ("return $`ls ${d}`", ["$"]),  # zx
        ("return $ `ls`", ["$"]),
        ("return $('#a')", ["$"]),
        ("return $$('a')", ["$$"]),
        ("return $a(1)", ["$a"]),
        ("return a$(1)", ["a$"]),
        ("return foo$bar(1)", ["foo$bar"]),  # one name, never `bar`
        ("return this.$emit(1)", ["$emit"]),
        ("return $?.(1)", ["$"]),
        ("return $.cd(1)", ["cd"]),  # `$` is the receiver here
        ("return $x", []),
        ("return '$(x)' + \"a$b(c)\"", []),  # literal text
        ("return x.$apply(y())", ["$apply", "y"]),
    ],
)
def test_dollar_names_are_calls_10124(lang, body, calls):
    assert _calls_in_main(lang, body) == sorted(calls)
