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

CS = b"""using System.Linq;
using M = System.Math;
class Bar { }
class A : Base {
    void F(Foo foo) {
        Run();
        this.Run();
        base.Run();
        foo.Go();
        this.x.Go();
        foo.A().B();
        Helper.S();
        System.Console.WriteLine(1);
        new Bar();
        a[0].Q();
        foo?.Go();
        M.Max(1, 2);
    }
}
"""
CS_WANT = [
    ("Run", "inherited"),
    ("Run", "inherited"),
    ("Run", "inherited"),
    ("Go", "object"),
    ("Go", "object"),
    ("A", "object"),
    ("B", "chained"),
    ("S", "static"),
    ("WriteLine", "static"),
    ("Bar", "constructor"),
    ("Q", "object"),
    ("Go", "object"),
    ("Max", "static"),
]

KT = b"""import java.util.List
import a.b.Helper as H
class A : Base() {
    fun f(foo: Foo) {
        run()
        this.run()
        super.run()
        foo.go()
        this.x.go()
        foo.a().b()
        H.s()
        Bar()
        a[0].q()
        List.of(1)
    }
}
"""
KT_WANT = [
    ("Base", "inherited"),
    ("run", "inherited"),
    ("run", "inherited"),
    ("run", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("a", "object"),
    ("b", "chained"),
    ("s", "static"),
    ("Bar", "constructor"),
    ("q", "object"),
    ("of", "static"),
]

PHP = b"""<?php
use App\\Helper;
class A extends Base {
    function f($foo) {
        run();
        $this->run();
        parent::run();
        $foo->go();
        $this->x->go();
        $foo->a()->b();
        Helper::s();
        new Bar();
        (new Bar())->z();
        $a[0]->q();
        $f();
    }
}
"""
PHP_WANT = [
    ("run", "inherited"),
    ("run", "inherited"),
    ("run", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("a", "object"),
    ("b", "chained"),
    ("s", "static"),
    ("Bar", "constructor"),
    ("z", "chained"),
    ("Bar", "constructor"),
    ("q", "object"),
    ("", "other"),
]

RS = b"""use std::collections::HashMap;
use crate::util::helper as h;
struct S;
impl S {
    fn f(&self, foo: Foo) {
        run();
        self.run();
        foo.go();
        self.x.go();
        foo.a().b();
        Helper::s();
        S::new();
        h::go();
        a[0].q();
        Some(1);
        (self.cb)();
    }
}
"""
RS_WANT = [
    ("run", "static"),
    ("run", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("a", "object"),
    ("b", "chained"),
    ("s", "static"),
    ("new", "constructor"),
    ("go", "static"),
    ("q", "object"),
    ("Some", "constructor"),
    ("", "other"),
]

CPP = b"""#include <x>
class Bar { };
class A : public Base {
    void f(Foo foo, Foo* p) {
        run();
        this->run();
        Base::run();
        foo.go();
        p->go();
        this->x.go();
        foo.a().b();
        Helper::s();
        new Bar(1);
        Bar(2);
        a[0].q();
        (p->cb)();
    }
};
"""
CPP_WANT = [
    ("run", "inherited"),
    ("run", "inherited"),
    ("run", "static"),
    ("go", "object"),
    ("go", "object"),
    ("go", "object"),
    ("a", "object"),
    ("b", "chained"),
    ("s", "static"),
    ("Bar", "constructor"),
    ("Bar", "constructor"),
    ("q", "object"),
    ("", "other"),
]

SWIFT = b"""import Foundation
import class UIKit.UIView
class Bar {}
class A: Base {
  func f(foo: Foo) {
    run()
    self.run()
    super.run()
    foo.go()
    self.x.go()
    foo.a().b()
    Helper.s()
    Bar()
    foo?.go()
    Foundation.exit(1)
  }
}
"""
SWIFT_WANT = [
    ("run", "inherited"),
    ("run", "inherited"),
    ("run", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("a", "object"),
    ("b", "chained"),
    ("s", "static"),
    ("Bar", "constructor"),
    ("go", "object"),
    ("exit", "static"),
]

SCALA = b"""import scala.collection.mutable
import a.b.{Helper => H}
class Bar
class A extends Base {
  def f(foo: Foo) = {
    run()
    this.run()
    super.run()
    foo.go()
    this.x.go()
    foo.a().b()
    H.s()
    new Bar()
    mutable.Map(1)
  }
}
"""
SCALA_WANT = [
    ("run", "inherited"),
    ("run", "inherited"),
    ("run", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("a", "object"),
    ("b", "chained"),
    ("s", "static"),
    ("Bar", "constructor"),
    ("Map", "static"),
]

DART = b"""import 'package:a/helper.dart' as h;
class Bar {}
class A extends Base {
  void f(Foo foo) {
    run();
    this.run();
    super.run();
    foo.go();
    this.x.go();
    foo.a().b();
    h.s();
    Bar();
    new Bar();
    a[0].q();
    foo?.go();
    foo..go();
  }
}
"""
DART_WANT = [
    ("run", "inherited"),
    ("run", "inherited"),
    ("run", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("a", "object"),
    ("b", "chained"),
    ("s", "static"),
    ("Bar", "constructor"),
    ("Bar", "constructor"),
    ("q", "object"),
    ("go", "object"),
    ("go", "object"),
]

C = b"""#include <x.h>
void f(struct S *p, struct S s) {
  run();
  p->go();
  s.go();
  p->cb(1);
  get()->go();
  a[0].q();
  (*p->cb)(1);
  (cb)(2);
}
"""
C_WANT = [
    ("run", "static"),
    ("go", "object"),
    ("go", "object"),
    ("cb", "object"),
    ("get", "static"),
    ("go", "chained"),
    ("q", "object"),
    ("", "other"),
    ("", "other"),
]

OBJC = b"""#import <Foundation/Foundation.h>
@interface Bar : NSObject
@end
@implementation A
- (void)f:(Foo *)foo {
  run();
  [self run];
  [super run];
  [foo go];
  [self.x go];
  [[foo a] b];
  [Helper s];
  [[Bar alloc] init];
  [a[0] q];
  [foo go:1 with:2];
}
@end
"""
OBJC_WANT = [
    ("run", "static"),
    ("run", "inherited"),
    ("run", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("b", "chained"),
    ("a", "object"),
    ("s", "static"),
    ("init", "chained"),
    ("alloc", "constructor"),
    ("q", "object"),
    ("go:with:", "object"),
]

RUBY = b"""require "json"
class Base
  def hi; end
end
class Foo < Base
  def run(x)
    helper(1)
    self.go
    super
    x.go
    @f.go
    Bar.new
    JSON.parse("a")
    a.b(1).c
    Mod::Thing.go
    ready?
  end
  def helper(n = 1); end
end
"""
RUBY_WANT = [
    ("require", "inherited"),
    ("helper", "static"),
    ("go", "inherited"),
    ("super", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("Bar", "constructor"),
    ("parse", "static"),
    ("b", "object"),
    ("c", "chained"),
    ("go", "static"),
    ("ready?", "inherited"),
]

LUA = b"""local json = require("json")
local obj = {}
function obj:run(x)
  helper(1)
  self:go()
  self.f.go()
  x:go()
  json.encode(x)
  obj.new()
  a.b(1).c()
  string.format("%s", x)
end
function helper(n) end
"""
LUA_WANT = [
    ("require", "static"),
    ("helper", "static"),
    ("go", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("encode", "static"),
    ("obj", "constructor"),
    ("b", "object"),
    ("c", "chained"),
    ("format", "static"),
]

SOL = b"""pragma solidity ^0.8.0;
contract Base { function hi() internal {} }
contract Foo is Base {
    Lib l;
    function run(Foo other) public {
        helper(1);
        this.go();
        super.hi();
        other.go();
        l.go();
        Lib.pure_(1);
        new Bar(1);
        a.b().c();
        lifecycle();
        keccak256(x);
    }
    function helper(uint n) internal {}
}
"""
SOL_WANT = [
    ("helper", "static"),
    ("go", "inherited"),
    ("hi", "inherited"),
    ("go", "object"),
    ("go", "object"),
    ("pure_", "static"),
    ("Bar", "constructor"),
    ("b", "object"),
    ("c", "chained"),
    ("lifecycle", "inherited"),
    ("keccak256", "inherited"),
]

PS = b"""class Foo : Base {
    [void] Run($x) {
        $this.Go()
        $x.Go()
        [Math]::Max(1,2)
        [Foo]::new()
        $x.Go().Next()
        Get-Item foo
        & $cb
        New-Object Foo
    }
}
"""
PS_WANT = [
    ("Go", "inherited"),
    ("Go", "object"),
    ("Max", "static"),
    ("Foo", "constructor"),
    ("Go", "object"),
    ("Next", "chained"),
    ("Get-Item", "static"),
    ("", "other"),
    ("Foo", "constructor"),
]

CASES = [
    ("python", PY, PY_WANT),
    ("java", JAVA, JAVA_WANT),
    ("typescript", TS, TS_WANT),
    ("go", GO, GO_WANT),
    ("csharp", CS, CS_WANT),
    ("kotlin", KT, KT_WANT),
    ("php", PHP, PHP_WANT),
    ("rust", RS, RS_WANT),
    ("cpp", CPP, CPP_WANT),
    ("swift", SWIFT, SWIFT_WANT),
    ("scala", SCALA, SCALA_WANT),
    ("dart", DART, DART_WANT),
    ("c", C, C_WANT),
    ("objective-c", OBJC, OBJC_WANT),
    ("ruby", RUBY, RUBY_WANT),
    ("lua", LUA, LUA_WANT),
    ("solidity", SOL, SOL_WANT),
    ("powershell", PS, PS_WANT),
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
    assert miner.with_call_kinds("perl", b"f()", shapes) == shapes


def test_the_grammar_pack_is_the_pinned_one():
    """The classifier reads tree-sitter node and field names, which can change between pack versions: the pack CI
    installs (`ci/requirements/treesitter.txt`, the one pin) must be the one `call_kind.GRAMMAR_PACK` names. A bump
    re-runs these fixtures on the new pack, then edits that constant and the README line together."""
    import re

    text = (Path(__file__).resolve().parents[2] / "ci" / "requirements" / "treesitter.txt").read_text(encoding="utf-8")
    pinned = re.search(r"^tree-sitter-language-pack==([\w.]+)", text, re.M)
    assert pinned is not None, "ci/requirements/treesitter.txt no longer pins tree-sitter-language-pack"
    assert pinned.group(1) == call_kind.GRAMMAR_PACK, (
        f"CI installs tree-sitter-language-pack {pinned.group(1)} but call_kind.GRAMMAR_PACK is "
        f"{call_kind.GRAMMAR_PACK}: re-run test_call_kind.py on the new pack, then update the constant and "
        "tests/graph_shapes/README.md together"
    )
