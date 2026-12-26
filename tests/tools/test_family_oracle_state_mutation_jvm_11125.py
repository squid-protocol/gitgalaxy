"""#11125: the `state_mutation` parser oracle for Kotlin, Swift and Scala, and the rules scored against it."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import family_oracle as fo

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_WRAP = {
    "kotlin": "fun f() {{\n{}\n}}\n",
    "swift": "func f() {{\n{}\n}}\n",
    "scala": "object O {{\n  def f(): Unit = {{\n    {}\n  }}\n}}\n",
}

# (statement, writes): the oracle and the rule must read each one the same way.
_WRITES = {
    "kotlin": [
        "count = 1",
        "this.field = value",
        "items[0] = value",
        "a?.b = 1",
        "a!!.b = 1",
        "total += 1",
        "if (x) total += n",
        "xs.forEach { it.count += 1 }",
        "i++",
        "list.add(x)",
        "list.removeFirst()",
        "list.removeAll { it > 0 }",
        "queue.offer(x)",
        "names.sortBy { it.length }",
    ],
    "swift": [
        "count = 1",
        "self.result = result",
        "headers[name] = value",
        "model?.state = .idle",
        "model!.state = .idle",
        "state.write { $0.error = newValue }",
        "state.write { $0.retryCount += 1 }",
        "total &+= 1",
        "flags |= mask",
        "if ok { n += 1 }",
        "items.append(x)",
        "origins.formUnion(other)",
        "stack.popFirst()",
        "items.removeAll { $0 == 1 }",
        "swap(&a, &b)",
    ],
    "scala": [
        "count = 1",
        "a(0) = 1",
        "buf += x",
        "props ++= more",
        "set -= x",
        "if (!seen.contains(tp)) seen += tp",
        "futures.foreach(f => responses += f.get())",
        "response.groups.addAll(results)",
        "sockets.dequeue()",
        "map.put(k, v)",
    ],
}

_NOT_WRITES = {
    "kotlin": ["var count = 0", "val count = 0", "if (a == b) x()", "if (a != b) x()", "if (a <= b) x()", "foo(a = 1)"],
    "swift": [
        "var count = 0",
        "let count = 0",
        "_ = update()",
        "if a == b { x() }",
        "if a != b { x() }",
        "if a >= b { x() }",
        "if pattern ~= value { x() }",
        "if kind == .sort { x() }",
        "foo(a: 1, b: 2)",
    ],
    "scala": ["var count = 0", "val count = 0", "if (a == b) x()", "if (a >= b) x()", "x => x + 1", "foo(a = 1)"],
}

_CASES = [(lang, s, True) for lang, rows in _WRITES.items() for s in rows] + [
    (lang, s, False) for lang, rows in _NOT_WRITES.items() for s in rows
]


@pytest.mark.parametrize(("lang", "statement", "writes"), _CASES)
def test_oracle_and_rule_agree(lang, statement, writes):
    source = _WRAP[lang].format(statement)
    oracle = fo.get_oracle(lang)
    fn = next(node for (name, _), node in oracle.index(source).items() if name == "f")
    counts, _ = oracle.count(fn)
    assert bool(counts.get("mutation", 0)) is writes, "oracle"
    assert bool(LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"].search(statement)) is writes, "rule"


@pytest.mark.parametrize("lang", sorted(_WRITES))
def test_the_family_is_registered(lang):
    assert "state_flux" in {f.column for f in fo.get_oracle(lang).families}
