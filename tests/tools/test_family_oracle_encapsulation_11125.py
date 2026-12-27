"""#11125: the parser reading of `encapsulation` (docs/encapsulation_rule_contract.md): a declaration-position marker
that keeps a name out of the public surface. Each case pairs a marker with what is not one: a use of the name, a public
marker, storage duration, or the word in a string."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_oracle as fo  # noqa: E402

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

pytest.importorskip("tree_sitter_language_pack")

# (language, source, function, markers the function states)
CASES = [
    ("python", "def _f(self):\n    self._a, self._b = 1, 2\n    self._c: int = 0\n", "_f", 4),
    ("python", "def f(self):\n    x = self._d\n    _local = 1\n    self._g()\n    s = '_x = 1'\n", "f", 0),
    ("python", "def __init__(self):\n    self.__dict__ = {}\n    other._x = 1\n", "__init__", 0),
    ("java", "class A { private void f(){ new Object(){ protected int y; public int z; }; } }", "f", 2),
    ("java", 'class A { public static void f(){ String s = "private"; } }', "f", 0),
    ("csharp", "class A { protected internal void f(){} }", "f", 2),
    ("csharp", 'class A { public void f(){ var s = "private"; } }', "f", 0),
    ("php", "<?php class A { protected function f(){ $o = new class { private $x; public $y; }; } }", "f", 2),
    ("php", "<?php class A { public function f(){ $s = 'private'; } }", "f", 0),
    ("c", "static void f(void){ g(); }", "f", 1),
    ("c", "void f(void){ static int calls; calls++; }", "f", 0),
    ("cpp", "class A { void f(){ class B { private: int y; public: int z; }; } };", "f", 1),
    ("cpp", "class A { static int f(){ static int q; return q; } };", "f", 0),
    ("rust", "pub(crate) fn f(){ pub(super) struct S; pub fn g(){} }", "f", 2),
    ("rust", "pub fn f(){ let private = 1; }", "f", 0),
    ("go", "package p\nfunc (s S) m() { var y = 1; z := y }", "m", 1),
    ("go", "package p\nfunc Exported() { local := 1; _ = local }", "Exported", 0),
    ("go", "package main\nfunc helper() {}", "helper", 0),
    ("typescript", "class A { private f(){ class B { #y = 2; protected z = 1; } } }", "f", 3),
    ("typescript", "class A { public f(){ this.#y; const s = 'private'; } }", "f", 0),
    ("javascript", "class A { static #z(){ class B { #y; } } }", "#z", 2),
    ("javascript", "class A { f(){ this.#y = 1; this.#z(); #y in this; } }", "f", 0),
    ("swift", "class A { fileprivate func f() { class B { private(set) var y = 0; public var z = 1 } } }", "f", 2),
    ("swift", 'open class A { public func f() { let s = "private"; self.g() } }', "f", 0),
    ("kotlin", "class A { protected fun f() { class B { internal var y = 0\n var q = 0\n private set } } }", "f", 3),
    ("kotlin", 'class A { public fun f() { val private = 1; val s = "internal" } }', "f", 0),
    ("scala", "class A { private[this] def f() = { class B { protected var y = 0; private[p] val z = 1 } } }", "f", 3),
    ("scala", 'class A { def f() = { val s = "private" } }', "f", 0),
    (
        "ruby",
        "class A\n  private def f\n    class << self\n      private\n      protected :a\n    end\n  end\nend",
        "f",
        3,
    ),
    (
        "ruby",
        "def f\n  private_constant :X\n  x.private\n  send(:private)\n  s = 'private'\n  { private: 1 }\nend",
        "f",
        0,
    ),
    ("dart", "class A {\n  @protected\n  void _f() { void _g() {} }\n}", "_f", 3),
    ("dart", "class _A {\n  _A.named() { var _x = 1; _y(); _z = 2; }\n}", "named", 0),
    ("dart", "class A {\n  A._named() { g('_x'); }\n}", "_named", 1),
    ("apex", "public class A { PRIVATE void f() { } }", "f", 1),
    ("apex", "public class A { protected void f() { String s = 'private'; } }", "f", 1),
    ("apex", "public class A { public void f() { String s = 'private'; } }", "f", 0),
    ("solidity", "contract C { function f() private view { uint x; } }", "f", 1),
    ("solidity", "contract C { function f() internal {} }", "f", 1),
    ("solidity", 'contract C { function f() public { string memory s = "private"; } }', "f", 0),
    ("objective-c", '@implementation A\n- (void)f { NSString *s = @"private"; [self private]; }\n@end', "f", 0),
]


@pytest.mark.parametrize(("lang", "source", "name", "expected"), CASES)
def test_the_oracle_counts_declared_markers_only(lang, source, name, expected):
    oracle = fo.get_oracle(lang)
    fn = next(node for (found, _line), node in oracle.index(source).items() if found == name)
    counts, _tokens = oracle.count(fn)
    assert counts["encapsulation"] == expected
    assert "encapsulation" in {family.rule for family in oracle.families}


def test_the_cpp_rule_counts_a_file_scope_static_and_not_a_member_or_a_local():
    rule = LANGUAGE_DEFINITIONS["cpp"]["rules"]["encapsulation"]
    hidden = "static void helper();\nstatic int calls;\nclass A {\n  private:\n    int x;\n};\n"
    not_hidden = "class A {\n  static int n;\n};\nvoid f() {\n  static int q;\n}\nstatic_assert(true);\n"
    assert len(rule.findall(hidden)) == 3
    assert rule.findall(not_hidden) == []
