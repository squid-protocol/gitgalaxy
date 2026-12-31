"""#11125: `state_mutation` writes that do not start their line, and Python's in-place mutator names.

A statement may follow a one-line header (`else: total = 0`), an arrow, an `else` or a closing paren, and a
container is changed by more method names than `append`.
"""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PY_HEADERS = ["try", "else", "finally", "except", "except ValueError as e", "if a", "elif b", "while x", "with lock"]
_PY_HEADERS += ["for i in xs"]
_PY_STATEMENTS = ["total = 0", "n += 1", "self.n += 1", "d[k] = v", "a, b = b, a", "flags |= mask"]
_PY_MUTATORS = ["popleft", "appendleft", "popitem", "setdefault", "sort", "reverse", "add", "discard"]

_PYTHON_WRITES = [f"{head}: {stmt}" for head in _PY_HEADERS for stmt in _PY_STATEMENTS]
_PYTHON_WRITES += [f"q.{name}(x)" for name in _PY_MUTATORS] + [f"self.q.{name} ()" for name in _PY_MUTATORS]
_PYTHON_NOT_WRITES = [
    "if a: x: int = 1",
    "if a == b: pass",
    "else: f(x=1)",
    "if a: print('n += 1')",
    "return {'if x': y == 1}",
    "# else: total = 0",
    "return sorted(xs)",
    "return reversed(xs)",
    "add(x)",
]

_KOTLIN_WRITES = [
    "if (a) total = 0",
    "else total = 0",
    "} else this.total = 0",
    "1 -> state = IDLE",
    "else -> items[0] = x",
    "xs.forEach { x -> last = x }",
    "for (x in xs) last = x",
    "while (run()) node?.next = null",
]
_KOTLIN_NOT_WRITES = [
    "val y = if (a) 1 else 2",
    "fun f(): Int = x",
    "fun f(g: (Int) -> Unit = {}) = g(1)",
    "val g: (Int) -> String = { it.toString() }",
    "if (a) b == c",
    "@Name(x) var y = 1",
    "else -> foo(a = 1)",
]

_SCALA_WRITES = [
    "case x => last = x",
    "else total = 0",
    "if a then total = 0",
    "while (run()) node.next = null",
    "for x <- xs do last = x",
    "if (a) table(0) = x",
]
_SCALA_NOT_WRITES = [
    "val y = if (a) 1 else 2",
    "def f(x: Int): Int = x",
    "def f(g: Int => Int = identity) = g(1)",
    "case x => val y = x",
    "if (a) b == c",
    "case x => _ => x",
]

_CASES = {
    "python": (_PYTHON_WRITES, _PYTHON_NOT_WRITES),
    "embedded_python": (_PYTHON_WRITES, _PYTHON_NOT_WRITES),
    "kotlin": (_KOTLIN_WRITES, _KOTLIN_NOT_WRITES),
    "scala": (_SCALA_WRITES, _SCALA_NOT_WRITES),
}


def _hits(lang: str, line: str) -> int:
    return len(LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"].findall(line))


@pytest.mark.parametrize("lang,line", [(lang, line) for lang, (yes, _) in _CASES.items() for line in yes])
def test_a_write_after_other_code_on_its_line_counts_once(lang, line):
    assert _hits(lang, f"    {line}\n") == 1


@pytest.mark.parametrize("lang,line", [(lang, line) for lang, (_, no) in _CASES.items() for line in no])
def test_a_non_write_does_not_count(lang, line):
    assert _hits(lang, f"    {line}\n") == 0
