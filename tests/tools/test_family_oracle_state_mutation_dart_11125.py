# ruff: noqa: S101
"""#11125: Dart `state_mutation`, the rule and its tree-sitter reading, one construct per case.

One hit is a statement that writes a new value into state that already exists (docs/state_mutation_rule_contract.md). A declaration is
not a write, even with an initializer. The measured numbers on the corpus are in tests/family_validity_baseline.json.
"""

import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parents[1]))
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parents[0] / "extraction" / "languages"))
import family_oracle_ts as ts  # noqa: E402
from _strict_harness import assert_redos_immune  # noqa: E402

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

RULE = LANGUAGE_DEFINITIONS["dart"]["rules"]["state_mutation"]

# Each is the body of a function: (statement, writes)
BOTH = [
    ("x = 1;", 1),
    ("x += 1;", 1),
    ("x ~/= 2;", 1),
    ("x >>>= 2;", 1),
    ("x ??= make();", 1),
    ("++x;", 1),
    ("x--;", 1),
    ("this.y = 2;", 1),
    ("super.y = 2;", 1),
    ("m[k] = v;", 1),
    ("m?[k] = v;", 1),
    ("a?.b = 1;", 1),
    ("a!.b = 1;", 1),
    ("a.b!.c = 1;", 1),
    ("a!.b![0] = 1;", 1),
    ("if (ready) x = 1;", 1),
    ("if (a(b)) { c(); } else x = 1;", 1),
    ("return cache[k] = load();", 1),
    ("final a = cache ??= load();", 1),
    ("(a, b) = (b, a);", 1),
    ("o..y = 2..z += 3;", 2),
    ("o?..y = 2;", 1),
    ("o..[0] = 1;", 1),
    ("o..add(1)..removeLast();", 2),
    ("items.add(1);", 1),
    ("items?.add(1);", 1),
    ("items!.add(1);", 1),
    ("queue.removeFirst();", 1),
    ("queue.addLast(1);", 1),
    ("map.putIfAbsent(k, make);", 1),
    ("list.retainWhere(keep);", 1),
    ("list.shuffle();", 1),
    ("setState(() {});", 1),
    ("this.notifyListeners();", 1),
    ("markNeedsBuild();", 1),
    # reads, comparisons and pure calls
    ("use(x);", 0),
    ("if (x == 1) {}", 0),
    ("if (x != 1) {}", 0),
    ("assert(x >= 1 && x <= 2);", 0),
    ("final y = x.length;", 0),
    ("use(name: x, other: y);", 0),
    ("final later = now.add(const Duration(days: 1));", 0),
    ("final sooner = now.add(Duration(days: 1));", 0),
    ("final z = 1;", 0),
    ("var w = 2;", 0),
    ("int count = 0;", 0),
    ("for (var i = 0; i < n; i = i) {}", 1),
]

# Whole declarations, outside a function body
DECLARATIONS = [
    "class C { int count = 0; final list = <int>[]; }",
    "class C { C({this.x = 0, this.y = 1}); final int x; final int y; }",
    "class C {\n  C({\n    this.x = const Foo(),\n  });\n}",
    "class C {\n  C(int a)\n      : b = f(a),\n        c = a {\n    use();\n  }\n}",
    "enum E {\n  a,\n  b,\n}",
    "void setState(VoidCallback fn) {}",
    "void markNeedsBuild() {}",
    "const top = 1;",
    "void f({int a = 0}) {}",
]


def _rule(src: str) -> int:
    return len(RULE.findall(src))


def _oracle(src: str) -> int:
    oracle = ts.get_oracle("dart")
    total = 0
    for node in oracle.index(src).values():
        total += oracle.count(node)[0].get("mutation", 0)
    return total


@pytest.mark.parametrize(("stmt", "want"), BOTH, ids=[c[0] for c in BOTH])
def test_the_rule_counts_each_write(stmt, want):
    assert _rule(f"void run() {{\n  {stmt}\n}}\n") == want


@pytest.mark.parametrize(("stmt", "want"), BOTH, ids=[c[0] for c in BOTH])
def test_the_oracle_counts_each_write(stmt, want):
    pytest.importorskip("tree_sitter_language_pack")
    assert _oracle(f"void run() {{\n  {stmt}\n}}\n") == want


@pytest.mark.parametrize("src", DECLARATIONS)
def test_a_declaration_is_not_a_write(src):
    assert _rule(src) == 0


def test_a_setter_body_written_as_an_arrow_is_a_write():
    assert _rule("set value(int v) => _value = v;") == 1


@pytest.mark.parametrize(
    "src",
    ["x" + " ." * 4000, "if (" + "(a" * 3000, "case " * 3000, ".." + "a!." * 3000, "(a, " * 3000, "x = (" * 3000],
)
def test_the_rule_is_redos_immune(src):
    assert_redos_immune(RULE, src)
