"""The SOP-003 dry join matches the way the parser oracle matches (#8863)."""

from __future__ import annotations

import sqlite3

import sop003_dry_join as dj


def _db(tmp_path, rows):
    con = sqlite3.connect(tmp_path / "x.db")
    con.execute("CREATE TABLE file_data (id INTEGER PRIMARY KEY, file_path TEXT)")
    con.execute("CREATE TABLE function_data (file_id INTEGER, func_name TEXT, start_line INTEGER)")
    for i, (path, name, line) in enumerate(rows, 1):
        con.execute("INSERT INTO file_data VALUES (?, ?)", (i, path))
        con.execute("INSERT INTO function_data VALUES (?, ?, ?)", (i, name, line))
    con.commit()
    con.close()
    return tmp_path / "x.db"


def test_join_tries_the_decorator_line_the_qualified_name_and_the_path_prefix(tmp_path):
    data = tmp_path / "data"
    (data / "python").mkdir(parents=True)
    for f in ("a.py", "b.py", "c.py"):
        (data / "python" / f).write_text("x = 1\n", encoding="utf-8")
    db = _db(
        tmp_path,
        [
            ("data/python/a.py", "f", 8),  # engine keyed on the decorator line; the path carries a leading part
            ("python/b.py", "Klass.g", 3),  # qualified engine name
            ("python/notpy.txt", "z", 1),  # not an oracle extension: ignored
        ],
    )
    index, rows = dj.engine_index(db, data, (".py",))
    assert rows == 2
    sample = {
        "language": "python",
        "phase": "R1",
        "population_functions": 9,
        "functions": [
            {"file": "python/a.py", "name": "f", "start": 10, "alias_start": 8},
            {"file": "python/b.py", "name": "g", "start": 3, "alias_start": None},
            {"file": "python/c.py", "name": "h", "start": 1, "alias_start": None},  # no engine row
        ],
    }
    out = dj.dry_join(index, rows, sample)
    assert out["unmatched"] == 1 and out["unmatched_rate"] == round(1 / 3, 4)
    assert out["unmatched_examples"][0]["name"] == "h" and out["unmatched_by_top_directory"] == {"python": 1}
