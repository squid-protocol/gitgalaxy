"""#10948 / #12509: a test that reaches the shared JDK helpers of test_det_programs must skip on `_java() is None`.

`_java()` is None unless JDK_17 / JAVA_HOME holds a javac. A guard on `shutil.which("javac")` alone passes on a runner
with a javac on PATH and no such variable (Windows CI), and the helper then crashes with
`TypeError: unsupported operand type(s) for /: 'NoneType' and 'str'`. The same crash comes through a wrapper
(`_java_step` imported from test_dfsort_4268, #12509), so a wrapper either skips by itself or its importers check.
"""

import ast
import functools
import re
from pathlib import Path

import pytest

HERE = Path(__file__).parent
HELPERS = ("_java_run", "_java_run_batch", "_runtime_classes")
GUARDS = ("_java()", "_need_java()")
# a module reaches a helper only by calling `_java` or by importing from a test module: the rest are not parsed (#12575)
MAY_REACH = re.compile(r"_java|from\s+(tests\.cobol_mainframe\.)?test_")


# The guard reads every test file, several fixed-point rounds over: each text is parsed and walked once (#12575).
@functools.cache
def _parse(source: str) -> ast.Module:
    return ast.parse(source if MAY_REACH.search(source) else "")


@functools.cache
def _called(node: ast.AST) -> frozenset[str]:
    return frozenset(c.func.id for c in ast.walk(node) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name))


@functools.cache
def _skips_itself(func: ast.FunctionDef) -> bool:
    body = ast.unparse(func)
    return "_need_java()" in body or "pytest.skip(" in body


def _unguarded_helpers(trees: dict[str, ast.Module]) -> set[tuple[str, str]]:
    """(module, function) for every helper that needs a JDK and does not skip without one, wrappers included."""
    found = {("test_det_programs", name) for name in HELPERS}
    while True:
        more = set()
        for module, tree in trees.items():
            reach = {name for m, name in found if m == module}
            reach |= {a.asname or a.name for m, a in _imports(tree) if (m, a.name) in found}
            for f in tree.body:
                if not isinstance(f, ast.FunctionDef) or f.name.startswith("test_") or f.name == "_java":
                    continue
                if _called(f) & (reach | {"_java"}) and not _skips_itself(f):  # unparse is the dear half: ask it last
                    more.add((module, f.name))
        if more <= found:
            return found
        found |= more


@functools.cache
def _imports(tree: ast.Module) -> tuple[tuple[str, ast.alias], ...]:
    return tuple(
        (node.module.removeprefix("tests.cobol_mainframe."), alias)
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
        for alias in node.names
    )


def _bad(sources: dict[str, str]) -> list[str]:
    """`sources` is module name -> text. A module that imports an unguarded helper must check the JDK itself."""
    trees = {m: _parse(t) for m, t in sources.items()}
    helpers = _unguarded_helpers(trees)
    bad = []
    for module, tree in trees.items():
        text = sources[module]
        used = sorted(a.name for m, a in _imports(tree) if (m, a.name) in helpers)
        if (used or module == "test_det_programs") and not any(g in text for g in GUARDS):
            bad.append(f"{module}: uses {', '.join(used) or 'the helpers'} but never checks _java()")
        for m in re.finditer(r"skipif\(([^\n]*)", text):
            cond = m.group(1)
            if used and 'which("javac")' in cond and "_java()" not in cond:
                bad.append(f"{module}: skipif on which('javac') without _java(): {cond[:80]}")
    return bad


def _sources() -> dict[str, str]:
    return {f.stem: f.read_text(encoding="utf-8") for f in sorted(HERE.glob("test_*.py")) if f != Path(__file__)}


def test_helper_users_guard_on_the_helpers_own_jdk_lookup():
    bad = _bad(_sources())
    assert not bad, "\n".join(bad)


def test_the_scan_finds_the_helpers_and_their_wrappers():
    helpers = _unguarded_helpers({m: _parse(t) for m, t in _sources().items()})
    assert ("test_det_nondigit_binary", "_det") in helpers
    assert ("test_dfsort_4268", "_java_step") not in helpers  # it skips by itself (#12509)


BASE = "def _java():\n    return None\ndef _java_run():\n    return _java() / 'x'\n"
WRAP = "from test_det_programs import _java_run\ndef _step():\n    return _java_run()\n"


@pytest.mark.parametrize(
    "sources, flagged",
    [
        ({"test_a": "from test_det_programs import _java_run\n"}, ["test_a"]),
        ({"test_a": "from test_det_programs import (\n    PKG,\n    _runtime_classes,\n)\n"}, ["test_a"]),
        ({"test_a": "from tests.cobol_mainframe.test_det_programs import _java_run\n"}, ["test_a"]),
        ({"test_w": WRAP + "_java()\n", "test_a": "from test_w import _step\n"}, ["test_a"]),
        (
            {"test_w": WRAP + "_java()\n", "test_v": "from test_w import _step\ndef _two():\n    _step()\n_java()\n",
             "test_a": "from test_v import _two\n"},
            ["test_a"],
        ),
        ({"test_w": WRAP.replace("    return", "    _need_java()\n    return"), "test_a": "from test_w import _step\n"}, []),
        ({"test_w": WRAP + "_java()\n", "test_a": "from test_w import _step\n_need_java()\n"}, []),
        ({"test_a": "from test_det_programs import _cobol\n"}, []),
    ],
)  # fmt: skip
def test_the_rule_on_each_import_shape(sources, flagged):
    assert [b.split(":")[0] for b in _bad({"test_det_programs": BASE, **sources})] == flagged
