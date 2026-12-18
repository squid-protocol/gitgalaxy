"""call_kind (#11136): one fixture per language covering every precedence row, plus the miner pairing invariant."""

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
pytest.importorskip("tree_sitter_language_pack")

import call_kind
import graph_shape_miner as miner

PY = b"""import os
from m import B
class A(Base):
    def save(self):
        self.save()
        super().init()
        os.path.join(x)
        a.b().f()
        (
            a.b()
            .c()
        ).d()
        self.x.f()
        A()
        helper()
        a[i].f()
        B.make()
"""
PY_WANT = [
    ("save", "inherited"),
    ("super", "other"),
    ("init", "inherited"),
    ("join", "static"),
    ("b", "object"),
    ("f", "chained"),
    ("d", "chained"),
    ("b", "object"),
    ("c", "chained"),
    ("f", "object"),
    ("A", "constructor"),
    ("helper", "inherited"),
    ("f", "object"),
    ("make", "static"),
]

JAVA = b"""import java.util.List;
import util.Helper;
class A extends Base {
    void m(Foo foo) {
        run();
        this.run();
        super.run();
        foo.go();
        this.field.go();
        foo.a().b();
        Helper.s();
        java.util.Objects.hash(1);
        new Foo();
        new Foo().go();
        arr[0].go();
        List.of(1);
    }
}
"""
JAVA_WANT = [
    ("run", "inherited"),
    ("run", "inherited"),
    ("run", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("a", "object"),
    ("b", "chained"),
    ("s", "static"),
    ("hash", "static"),
    ("Foo", "constructor"),
    ("Foo", "constructor"),
    ("go", "chained"),
    ("go", "object"),
    ("of", "static"),
]

TS = b"""import * as ns from "n";
import { low, Cap } from "m";
class B extends C {
  go(x: X) {
    this.a();
    super.b();
    this.f.c();
    x.d();
    ns.e();
    low.g();
    Cap.h();
    a.b().f();
    a
      .b()
      .f();
    new X();
    super();
    helper();
  }
}
"""
TS_WANT = [
    ("a", "inherited"),
    ("b", "inherited"),
    ("c", "object"),
    ("d", "object"),
    ("e", "static"),
    ("g", "other"),
    ("h", "static"),
    ("b", "object"),
    ("f", "chained"),
    ("b", "object"),
    ("f", "chained"),
    ("X", "constructor"),
    ("super", "inherited"),
    ("helper", "inherited"),
]

GO = b"""package p
import ("fmt"; str "strings")
type T struct{}
func f(v T) {
	fmt.Println()
	str.ToUpper("")
	v.M()
	a[i].M()
	v.b().M()
	T.M(v)
	NewT()
	fmt.NewX()
	g()
}
"""
GO_WANT = [
    ("Println", "static"),
    ("ToUpper", "static"),
    ("M", "object"),
    ("M", "object"),
    ("b", "object"),
    ("M", "chained"),
    ("M", "static"),
    ("NewT", "constructor"),
    ("NewX", "constructor"),
    ("g", "static"),
]

CASES = [
    ("python", PY, PY_WANT),
    ("java", JAVA, JAVA_WANT),
    ("typescript", TS, TS_WANT),
    ("go", GO, GO_WANT),
]


@pytest.mark.parametrize(("lang", "source", "want"), CASES, ids=[c[0] for c in CASES])
def test_the_precedence_table(lang, source, want):
    got = [(s.callee, s.kind) for s in call_kind.classify_calls(lang, source)]
    assert got == want


def test_every_other_carries_a_reason():
    for lang, source, _ in CASES:
        for site in call_kind.classify_calls(lang, source):
            assert site.kind in call_kind.KINDS
            assert site.kind != "other" or site.reason


def test_a_multiline_chain_is_chained_in_any_layout():
    flat = [s.kind for s in call_kind.classify_calls("typescript", b"a.b().f();\n")]
    split = [s.kind for s in call_kind.classify_calls("typescript", b"a\n  .b()\n  .f();\n")]
    assert flat == split == ["object", "chained"]


def test_an_unsupported_language_is_refused_by_name():
    with pytest.raises(ValueError, match="no call-kind classifier for 'cobol'"):
        call_kind.classify_calls("cobol", b"")


@pytest.mark.parametrize(("lang", "source", "want"), CASES, ids=[c[0] for c in CASES])
def test_the_miner_pairing_changes_no_shape_key(lang, source, want):
    shapes = miner.EXTRACTORS[lang][1](source)
    kinded = miner.with_call_kinds(lang, source, shapes)
    assert [s[:5] for s in kinded] == [s[:5] for s in shapes]
    calls = [s for s in kinded if s.key.startswith("call:")]
    assert calls and all(s.kind for s in calls)
    # the miner may skip a site (TypeScript `super()` is no shape); it never invents one or disagrees
    assert not Counter((s.callee, s.kind) for s in calls) - Counter(want)


def test_a_language_without_a_classifier_keeps_empty_kinds():
    shapes = [miner.Shape("call:name", "bare-call", 1, (0, 3))]
    assert miner.with_call_kinds("ruby", b"f()", shapes) == shapes
