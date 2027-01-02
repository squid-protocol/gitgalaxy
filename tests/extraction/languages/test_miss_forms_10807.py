"""#10807: constructs a family contract names that the rule missed in the language's own form."""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def hits(lang, key, code):
    return len(list(LANGUAGE_DEFINITIONS[lang]["rules"][key].finditer(code)))


@pytest.mark.parametrize("lang", ["c", "cpp"])
def test_jemalloc_requests_and_releases(lang):
    for name in ["mallocx", "rallocx", "xallocx", "je_mallocx", "je_rallocx", "je_xallocx", "je_malloc", "je_calloc"]:
        assert hits(lang, "memory_alloc", f"p = {name}(p, 64, 0);") == 1, name
    for name in ["dallocx", "sdallocx", "je_dallocx", "je_sdallocx", "je_free"]:
        assert hits(lang, "cleanup", f"    {name}(p, 0);") == 1, name
        assert hits(lang, "memory_alloc", f"    {name}(p, 0);") == 0, name
    for code in ["n = nallocx(64, 0);", "n = sallocx(p, 0);", "n = je_sallocx(p, 0);", "my_mallocx_count = 1;"]:
        assert hits(lang, "memory_alloc", code) == 0, code
        assert hits(lang, "cleanup", code) == 0, code


@pytest.mark.parametrize(
    "code",
    [
        "return value as T;",
        "const k = key as K;",
        "const xs = input as T[];",
        "const e = x as E1;",
        "return { value: v as T };",
        "const a = x as Array<string>;",
        "const p = y as Promise<T>;",
        "const m = z as ns.Box<number>;",
        "const r = z as Record<string, unknown>;",
        "f(a as T, b);",
    ],
)
def test_typescript_unchecked_casts(code):
    assert hits("typescript", "safety_bypasses", code) == 1


@pytest.mark.parametrize(
    "code",
    [
        "import * as T from 'io-ts';",
        "import { Type as T } from 'typebox';",
        "import { Type as T, Static } from 'typebox';",
        "export { Foo as F } from './foo';",
        "type M<S> = { [P in keyof S as P]: S[P] };",
        "const s = x as string;",
        "const c = x as const;",
        "const d = x as Foo;",
        "const n = x as TSNode;",
        "const a = x as Array<unknown>;",
        "const o = x as T.Options;",
    ],
)
def test_typescript_casts_that_are_not_bypasses(code):
    assert hits("typescript", "safety_bypasses", code) == 0


def test_typescript_double_cast_counts_once():
    for code in ["x as unknown as T", "x as unknown as Array<T>", "x as any as T"]:
        assert hits("typescript", "safety_bypasses", code) == 1, code


@pytest.mark.parametrize("name", ["SuppressLint", "SuppressWarnings", "SuppressFBWarnings"])
def test_jvm_suppression_annotations(name):
    for lang in ["java", "groovy", "kotlin"]:
        for code in [f'@{name}("x")', f'@android.annotation.{name}("x")']:
            assert hits(lang, "safety_bypasses", code) == 1, (lang, code)
        assert hits(lang, "safety_bypasses", f"{name.lower()}(x)") == 0
        assert hits(lang, "safety_bypasses", f'@{name}Extra("x")') == 0


def test_kotlin_annotation_sites():
    for code in [
        '@Suppress("x")',
        '@file:Suppress("x")',
        '@get:SuppressLint("x")',
        '@[Suppress("x")]',
        '@file:[SuppressWarnings("x")]',
        '@kotlin.Suppress("x")',
    ]:
        assert hits("kotlin", "safety_bypasses", code) == 1, code
    assert hits("kotlin", "safety_bypasses", '@Deprecated("x")') == 0


def test_ruby_defined_on_a_variable_is_reflection():
    for code in ["defined?(@path)", "defined? @path", "return @a if defined?(@@cache)", "defined?( @x )"]:
        assert hits("ruby", "reflection_metaprogramming", code) == 1, code
        assert hits("ruby", "safety", code) == 0, code
    for code in ["defined?(Rails)", "defined? yield", "user_defined?(@x)"]:
        assert hits("ruby", "reflection_metaprogramming", code) == 0, code


@pytest.mark.parametrize(
    "lang,key,unit",
    [
        ("typescript", "safety_bypasses", "as T, a "),
        ("typescript", "safety_bypasses", "as a.b.c.d."),
        ("kotlin", "safety_bypasses", "@file:[ a.b."),
        ("java", "safety_bypasses", "@a.b.c.d."),
        ("groovy", "safety_bypasses", "@a.b.c.d."),
        ("ruby", "reflection_metaprogramming", "defined?( "),
    ],
)
def test_new_arms_stay_linear(lang, key, unit):
    rule = LANGUAGE_DEFINITIONS[lang]["rules"][key]
    assert_scales_linearly(lambda n: list(rule.finditer(unit * n)), 1000, 8000)


def kept_globals(code):
    """The `globals` count of the real extractor, which applies the `ts_declare_global` scope filter."""
    return StructuralExtractor("typescript", LANGUAGE_DEFINITIONS).splice(code, "")["equations"]["globals"]


@pytest.mark.parametrize(
    "code,expected",
    [
        ("declare global {\n  var foo: string;\n}\n", 1),
        ("declare global {\n  let a: A;\n  const b: B;\n  declare var c: C;\n}\n", 3),
        ('declare module "m" {\n  declare global {\n    var foo: string;\n  }\n}\n', 1),
        ("declare global\n{\n\tvar foo: string;\n}\n", 1),
        ('declare global {\n  // }\n  var a: "}";\n  var b: { x: 1 };\n}\n', 2),
        ("declare const __DEV__: boolean;\ndeclare var jQuery: any;\ndeclare let x: number;\n", 3),
        # Not a binding of the global scope.
        ("declare global {\n  interface Window { foo: string }\n}\n", 0),
        ("declare global {\n  namespace N {\n    const x: number;\n  }\n}\n", 0),
        ("declare global {\n  /*\n  var old: string;\n  */\n}\n", 0),
        ("declare global {\n}\nfunction f() {\n  const local = 1;\n}\n", 0),
        ('declare module "m" {\n  const x: number;\n}\n', 0),
        ("function f() {\n  var local = 1;\n}\n", 0),
        ('log("call window.foo");\nconst t = `\ndeclare const x: number;\n`;\n', 0),
        ("declare const enum E { A }\nexport declare const y: number;\nconst z = 1;\n", 0),
    ],
)
def test_typescript_ambient_globals(code, expected):
    assert kept_globals(code) == expected, code


def test_scala_suppression_annotations():
    for name in ["SuppressLint", "SuppressWarnings", "SuppressFBWarnings"]:
        for code in [f'@{name}("x")', f'@android.annotation.{name}("x")']:
            assert hits("scala", "safety_bypasses", code) == 1, code
        assert hits("scala", "safety_bypasses", f'@{name}Extra("x")') == 0


@pytest.mark.parametrize("unit", ["declare global {\n", 'declare global { "', "declare global {\n  var a: A;\n"])
def test_declare_global_walk_stays_linear(unit):
    assert_scales_linearly(lambda n: kept_globals(unit * n), 500, 4000)
