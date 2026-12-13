# ruff: noqa: S101
"""#9784: a signature written inside a text block / raw / ordinary string declares nothing, so `args` does not count it.

Java, Kotlin, Scala, C# and Swift: every literal form must give the same file-level count as the same file with the
literal body replaced by prose.
"""

from __future__ import annotations

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)

JAVA_SIG = "public int f(String x, long y) { return 0; }"
# (lang, template with {lit} as the literal expression, signature text, prose text)
FORMS = {
    "java": [
        'class A {{\n void a() {{\n  String t = """\n   {sig}\n   """;\n }}\n}}\n',
        'class A {{\n void a() {{\n  String t = "{sig}";\n }}\n}}\n',
        'class A {{\n void a() {{\n  String t = """\n   x \\""" {sig}\n   """;\n }}\n}}\n',
        'class A {{\n void a() {{\n  Runnable r = () -> {{ String t = """\n   {sig}\n   """; }};\n }}\n}}\n',
    ],
    "kotlin": [
        'fun a() {{\n  val t = """\n   {sig}\n   """\n}}\n',
        'fun a() {{\n  val t = "{sig}"\n}}\n',
    ],
    "scala": [
        'object A {{\n def a(): Unit = {{\n  val t = """\n   {sig}\n   """\n }}\n}}\n',
        'object A {{\n def a(): Unit = {{\n  val t = "{sig}"\n }}\n}}\n',
    ],
    "csharp": [
        'class A {{\n void a() {{\n  var t = """\n   {sig}\n   """;\n }}\n}}\n',
        'class A {{\n void a() {{\n  var t = @"\n{sig}\n";\n }}\n}}\n',
        'class A {{\n void a() {{\n  var t = "{sig}";\n }}\n}}\n',
    ],
    "swift": [
        'func a() {{\n  let t = """\n   {sig}\n   """\n}}\n',
        'func a() {{\n  let t = "{sig}"\n}}\n',
    ],
}
SIGS = {
    "java": JAVA_SIG,
    "kotlin": "fun f(x: Int, y: Int): Int { return 0 }",
    "scala": "def f(x: Int, y: Int): Int = 0",
    "csharp": "public int F(int x, long y) { return 0; }",
    "swift": "func f(x: Int, y: Int) -> Int { return 0 }",
}
CASES = [(lang, form) for lang, forms in FORMS.items() for form in forms]


def _args(src: str, lang: str) -> int:
    streams = _PRISM.split_streams(src, lang)
    extractor = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    res = extractor.splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    return int(res["equations"].get("args", 0))


@pytest.mark.parametrize(("lang", "form"), CASES)
def test_args_ignores_signature_in_literal(lang: str, form: str) -> None:
    with_sig = _args(form.format(sig=SIGS[lang]), lang)
    prose = _args(form.format(sig="just some prose"), lang)
    assert with_sig == prose


@pytest.mark.parametrize("lang", list(FORMS))
def test_real_signature_after_literal_still_counts(lang: str) -> None:
    form = FORMS[lang][0].format(sig="prose")
    extra = {
        "java": "class B {\n int g(int p, int q) { return p; }\n}\n",
        "kotlin": "fun g(p: Int, q: Int): Int { return p }\n",
        "scala": "object B {\n def g(p: Int, q: Int): Int = p\n}\n",
        "csharp": "class B {\n int G(int p, int q) { return p; }\n}\n",
        "swift": "func g(p: Int, q: Int) -> Int { return p }\n",
    }[lang]
    assert _args(form + extra, lang) == _args(form, lang) + 1
