# ruff: noqa: S101
"""`generics` is a bracketed type-parameter or type-argument list (#11123).

Each language's rule is checked for the lists it used to miss and for the lookalikes it used to count: an index, an
angle-bracket cast, a bare lifetime, an `impl Trait` with no `<..>`, a comparison.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from _timing import assert_scales_linearly


def _hits(lang: str, code: str) -> int:
    return sum(1 for _ in LANGUAGE_DEFINITIONS[lang]["rules"]["generics"].finditer(code))


@pytest.mark.parametrize(
    "lang,code",
    [
        ("go", "active := sets.New[string]()"),
        ("go", "func f(s sets.Set[string]) {"),
        ("go", "func (v Value) Fields() iter.Seq2[StructField, Value] {"),
        ("go", "var g atomic.Pointer[g]"),
        ("go", "cur atomic.Pointer[tls.Certificate]"),
        ("rust", "let v = q.iter_combinations::<2>();"),
        ("rust", "let v = load::<[u8; 8], Uz>(addr)?;"),
        ("rust", "expected: HashSet<[&T; K]>,"),
        ("rust", "fn f(x: Foo<'a>) {}"),
        ("rust", "struct S<'de, T>(T);"),
        ("rust", "let f: Box<fn() -> u8>;"),
        ("typescript", "staticGc: Map<i32, Set<i32>>;"),
        ("typescript", "let v = new Array<usize>();"),
        ("typescript", "const e = new Emitter<{ readonly at: number }>();"),
        ("typescript", "iterate(): IterableIterator<[K, V]> {"),
        ("typescript", "let p: Promise<vscode.env.power.Blocker>;"),
        ("typescript", "let r: ReturnType<typeof Break.Chain>;"),
        ("typescript", "let s: Set<__String>;"),
        ("typescript", "type: Either<this['Out'], B>"),
        ("typescript", "const id = <T>(x: T): T => x;"),
        ("typescript", "type F = <T extends object = {}>(x: T) => T;"),
        ("typescript", "type F = <T, F = () => void>(x: T) => F;"),
    ],
)
def test_a_bracketed_list_counts(lang, code):
    assert _hits(lang, code) >= 1, code


@pytest.mark.parametrize(
    "lang,code",
    [
        ("go", "x := m.items[pkg.Const]"),
        ("go", "x := c.byName[name]"),
        ("go", "x := s.rows[i]"),
        ("go", "x := pkg.Table[key]"),
        ("rust", "name: &'a str,"),
        ("rust", "static N: &'static [u8] = b;"),
        ("rust", "impl Display for OneOf {"),
        ("rust", "if c < 'z' && d > 0 {}"),
        ("rust", "if a <2 {}"),
        ("typescript", "let v = <EnumValue>element;"),
        ("typescript", "const m = (<ClassDeclaration>statement).members;"),
        ("typescript", "return <T>this.get(id);"),
        ("typescript", "x = <Index>tableBase + table.length;"),
        ("typescript", "if (version < ScriptTarget.ES2015) {}"),
        ("typescript", "if (a<b) { c = d > e }"),
    ],
)
def test_a_lookalike_does_not_count(lang, code):
    assert _hits(lang, code) == 0, code


@pytest.mark.parametrize(
    "lang,unit",
    [
        ("go", "a.b[c, "),
        ("go", "a.b["),
        ("rust", "x<'a "),
        ("rust", "x<[u8; "),
        ("typescript", "<A "),
        ("typescript", "<A<B "),
        ("typescript", "x<a."),
    ],
)
def test_the_rules_scale_linearly(lang, unit):
    assert_scales_linearly(lambda n: _hits(lang, unit * n), 4000, 16000, what=f"{lang} generics on {unit!r}")
