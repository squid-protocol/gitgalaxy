"""#8012: the structurally-zero function_data column audit."""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import function_signal_audit as fsa

DOC = fsa.REPO_ROOT / "docs" / "function_signal_columns.md"


def _db(fn_rows: list[tuple], file_rows: list[tuple]) -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    con.execute(
        "CREATE TABLE function_data (id INTEGER, name TEXT, arch_io INTEGER, lit_links INTEGER, token_mass INTEGER, loc INTEGER)"
    )
    con.execute("CREATE TABLE file_data (id INTEGER, arch_io INTEGER, lit_links INTEGER, token_mass INTEGER)")
    con.executemany("INSERT INTO function_data VALUES (?,?,?,?,?,?)", fn_rows)
    con.executemany("INSERT INTO file_data VALUES (?,?,?,?)", file_rows)
    return con


def test_classes_zero_partial_null_and_file_level():
    con = _db(
        [(1, "a", 0, 0, None, 3), (2, "b", 2, None, None, 4)],
        [(1, 1, 5, None)],
    )
    got = {r["column"]: r["reason"] for r in fsa.classify(con)}
    assert "arch_io" not in got  # partly non-zero: not listed
    assert got["lit_links"] == "file-level only"
    assert got["token_mass"] == "unpopulated"
    assert "loc" not in got


def test_no_hits_at_either_level():
    con = _db([(1, "a", 0, 0, 1, 1)], [(1, 0, 0, 1)])
    got = {r["column"]: r["reason"] for r in fsa.classify(con)}
    assert got["arch_io"] == "no hits at either level"


def _evidence(tmp_path, fn_arch_io: int, file_arch_io: int) -> str:
    path = tmp_path / "evidence.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE function_data (id INTEGER, arch_io INTEGER)")
    con.execute("CREATE TABLE file_data (id INTEGER, arch_io INTEGER)")
    con.execute("INSERT INTO function_data VALUES (1, ?)", (fn_arch_io,))
    con.execute("INSERT INTO file_data VALUES (1, ?)", (file_arch_io,))
    con.commit()
    con.close()
    return str(path)


@pytest.mark.parametrize(
    ("fn", "file", "reason"),
    [(0, 0, "no producer"), (0, 3, "language-dependent"), (2, 0, "language-dependent")],
)
def test_evidence_db_splits_no_hits(tmp_path, fn, file, reason):
    con = _db([(1, "a", 0, 0, 1, 1)], [(1, 0, 0, 1)])
    got = {r["column"]: r["reason"] for r in fsa.classify(con, [_evidence(tmp_path, fn, file)])}
    assert got["arch_io"] == reason


def test_evidence_db_does_not_touch_other_reasons(tmp_path):
    con = _db([(1, "a", 0, 0, None, 3)], [(1, 1, 5, None)])
    got = {r["column"]: r["reason"] for r in fsa.classify(con, [_evidence(tmp_path, 0, 0)])}
    assert got["lit_links"] == "file-level only"
    assert got["token_mass"] == "unpopulated"


def test_a_timed_out_probe_is_unknown_not_no_producer(tmp_path):
    path = _evidence(tmp_path, 0, 0)
    assert fsa._fires_anywhere(path, "arch_io", timeout_s=-1.0) in (None, "none")
    con = _db([(1, "a", 0, 0, 1, 1)], [(1, 0, 0, 1)])
    fsa_probe = fsa._fires_anywhere
    try:
        fsa._fires_anywhere = lambda *_a, **_k: None
        got = {r["column"]: r["reason"] for r in fsa.classify(con, [path])}
    finally:
        fsa._fires_anywhere = fsa_probe
    assert got["arch_io"] == "no hits at either level"


def test_check_flags_a_zero_brain_input():
    rows = [{"column": "arch_io", "reason": "x", "file_rows_nonzero": 0, "brain_input": True}]
    assert fsa.problems(rows)
    assert not fsa.problems([{**rows[0], "brain_input": False}])


def test_no_function_column_is_both_always_zero_and_a_brain_input():
    brain = fsa.brain_input_columns()
    assert brain
    # The documented zero columns (the doc table) never overlap the brain's inputs.
    documented = set(re.findall(r"^\| `(\w+)` \|", DOC.read_text(encoding="utf-8"), flags=re.M))
    assert documented
    assert not (documented & brain)


def test_doc_columns_exist_in_the_function_schema():
    if not fsa.DEFAULT_DB.exists():
        pytest.skip("self-scan DB not generated in this checkout")
    documented = set(re.findall(r"^\| `(\w+)` \|", DOC.read_text(encoding="utf-8"), flags=re.M))
    con = sqlite3.connect(f"file:{fsa.DEFAULT_DB}?mode=ro", uri=True)
    try:
        cols = set(fsa.numeric_columns(con, "function_data"))
    finally:
        con.close()
    assert documented <= cols
