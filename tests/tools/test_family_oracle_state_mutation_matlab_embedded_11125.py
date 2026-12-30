"""MATLAB and embedded_python `state_mutation`, and embedded_python `encapsulation`, parser readings (#11125)."""

import sqlite3
import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_oracle

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402


def _rule(language):
    return LANGUAGE_DEFINITIONS[language]["rules"]["state_mutation"]


def _count(language, src, key="mutation"):
    """How many `key` sites the parser reads in the function `run`."""
    oracle = family_oracle.get_oracle(language)
    fn = next(node for (name, _line), node in oracle.index(src).items() if name == "run")
    return oracle.count(fn)[0][key]


def _matlab(body):
    return f"function out = run(s)\n{body}\nend\n"


@pytest.mark.parametrize(
    "body",
    [
        "    x = 1;",
        "    x(end+1) = 2;",
        "    c{2} = 4;",
        "    s.f(3).g = 1;",
        "    [m, i] = max(s);",
        "    [~, i] = max(s);",
        "    [dum, out] = min(s);",  # `out` comes back, but `dum` is written too
        "    [first, ...\n        second] = size(s);",
        "    out = 1;\n    out = out + 1;",
        "    set(gca, 'XLim', s);",
        "    setappdata(s, 'a', 1);",
        "    remove(s, 'k');",
    ],
)
def test_matlab_writes(body):
    src = _matlab(body)
    assert _count("matlab", src) >= 1
    assert _rule("matlab").search(src)


@pytest.mark.parametrize(
    "body",
    [
        "    disp(s == 2);",
        "    if s ~= 2 || s <= 1, disp(s); end",
        "    [s 1] == 2",
        "    plot(s, 'Color', 'r');",
        "    plot(s, Color='r');",
        "    for i = 1:3, disp(i); end",
        "    % x = 1",
        "    disp('x = 1');",
    ],
)
def test_matlab_reads(body):
    # the rule reads the Prism code stream, where comments are gone; `^` anchoring rejects the rest here
    src = _matlab(body)
    assert _count("matlab", src) == 0
    if not body.lstrip().startswith("%"):
        assert not _rule("matlab").search(src)


def test_matlab_return_channel_is_not_a_write():
    assert _count("matlab", _matlab("    out = s;")) == 0


def _embedded(body):
    return f"def run(self, pin):\n{body}\n"


@pytest.mark.parametrize(
    "body",
    [
        "    x = 1\n    x = 2",
        "    self.x = 1",
        "    pin.value(1)",
        "    pin.on()",
        "    pin.off()",
        "    pin.toggle()",
        "    pin.high()",
        "    pin.low()",
    ],
)
def test_embedded_python_writes(body):
    src = _embedded(body)
    assert _count("embedded_python", src) == 1
    assert _rule("embedded_python").search(src)


@pytest.mark.parametrize("body", ["    return pin.value()", "    pin.on('press', run)", "    return pin.value() == 0"])
def test_embedded_python_reads(body):
    src = _embedded(body)
    assert _count("embedded_python", src) == 0
    assert not _rule("embedded_python").search(src)


@pytest.mark.parametrize(
    ("body", "sites"),
    [
        ("    self._x = 1", 1),
        ("    def _helper():\n        pass", 1),
        ("    self.x = 1", 0),
        ("    self.x = pin._raw", 0),
    ],
)
def test_embedded_python_encapsulation(body, sites):
    assert _count("embedded_python", _embedded(body), "encapsulation") == sites


def test_embedded_python_measures_only_the_families_read_here():
    families = family_oracle.get_oracle("embedded_python").families
    assert {f.rule for f in families} == {"state_mutation", "encapsulation"}


def test_the_dialect_is_scored_on_its_own_files_only(tmp_path):
    """It shares `.py` with python: a python file must not enter the embedded_python cell."""
    for name in ("fw.py", "app.py"):
        (tmp_path / name).write_text("def f(x):\n    x = 1\n", encoding="utf-8")
    db = tmp_path / "scan.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE file_data (id INTEGER, file_path TEXT, language TEXT)")
    con.execute("CREATE TABLE function_data (file_id INTEGER, func_name TEXT, start_line INTEGER, state_flux REAL)")
    con.executemany(
        "INSERT INTO file_data VALUES (?, ?, ?)", [(1, "fw.py", "embedded_python"), (2, "app.py", "python")]
    )
    con.executemany("INSERT INTO function_data VALUES (?, 'f', 1, 1)", [(1,), (2,)])
    con.commit()
    con.close()
    assert family_oracle.score(db, tmp_path, "embedded_python")["matched"] == 1
    assert family_oracle.score(db, tmp_path, "python")["matched"] == 2
