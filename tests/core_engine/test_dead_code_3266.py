"""Tests for Issue #3266 — True Dead Code Detection (Unreferenced Functions)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from gitgalaxy.core.dead_code import attach_dead_code_metrics, detect_unreferenced_functions
from gitgalaxy.galaxyscope import Orchestrator
from gitgalaxy.metrics.signal_processor import SignalProcessor
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.standards.config_resolver import resolve_config
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _func(
    name: str,
    start_line: int = 1,
    loc: int = 10,
    is_public: bool = False,
    func_fan_in: int = 0,
    calls_out_to: list[str] | None = None,
    transfers_to: list[str] | None = None,
    decorated_by: list[str] | None = None,
    references_to: list[str] | None = None,
    def_shape: str | None = None,
    is_synthetic_slice: bool = False,
    calls_only: bool = False,
    parent_class_name: str | None = None,
    hit_vector: dict[str, int] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "start_line": start_line,
        "loc": loc,
        "is_public": is_public,
        "func_fan_in": func_fan_in,
        "calls_out_to": list(calls_out_to or ()),
        "transfers_to": list(transfers_to or ()),
        "decorated_by": list(decorated_by or ()),
        "references_to": list(references_to or ()),
        "def_shape": def_shape,
        "is_synthetic_slice": is_synthetic_slice,
        "calls_only": calls_only,
        "parent_class_name": parent_class_name,
        "hit_vector": dict(hit_vector or {}),
    }


def test_uncalled_private_function_is_flagged():
    parsed = [
        {
            "path": "src/app.py",
            "lang_id": "python",
            "functions": [
                _func("main", start_line=1, calls_out_to=["_used"]),
                _func("_used", start_line=10, func_fan_in=1),
                _func("_orphan", start_line=20, loc=15),
            ],
        }
    ]
    stats = attach_dead_code_metrics(parsed, [], {})
    assert stats == {"unreferenced_functions_count": 1, "population_functions_count": 3}
    assert parsed[0]["unreferenced_functions_count"] == 1
    assert parsed[0]["unreferenced_functions_loc"] == 15
    by_name = {fn["name"]: fn["is_unreferenced"] for fn in parsed[0]["functions"]}
    assert by_name == {"main": False, "_used": False, "_orphan": True}


def test_cross_file_calls_and_ambiguous_calls_clear_flag():
    parsed = [
        {
            "path": "src/a.py",
            "lang_id": "python",
            "functions": [
                _func("_helper_called_by_b", start_line=1),
                _func("save", start_line=10, parent_class_name="Repo"),
                _func("_truly_dead", start_line=20),
            ],
        },
        {
            "path": "src/b.py",
            "lang_id": "python",
            "functions": [
                # Calls _helper_called_by_b and ambiguous obj.save() with func_fan_in=0
                _func("main", start_line=1, calls_out_to=["_helper_called_by_b", "save"]),
            ],
        },
    ]
    flags, counts = detect_unreferenced_functions(parsed, [], {})
    assert flags[("src/a.py", "_helper_called_by_b", 1)] is False
    assert flags[("src/a.py", "save", 10)] is False
    assert flags[("src/a.py", "_truly_dead", 20)] is True
    assert counts["src/a.py"] == 1
    assert counts["src/b.py"] == 0


def test_self_recursion_only_is_still_flagged_as_dead():
    parsed = [
        {
            "path": "src/rec.py",
            "lang_id": "python",
            "functions": [
                _func("_dead_rec", start_line=1, calls_out_to=["_dead_rec"]),
            ],
        }
    ]
    flags, counts = detect_unreferenced_functions(parsed, [], {})
    assert flags[("src/rec.py", "_dead_rec", 1)] is True
    assert counts["src/rec.py"] == 1


def test_public_entrypoints_signatures_synthetic_and_positional_skipped():
    parsed = [
        {
            "path": "src/mod.py",
            "lang_id": "python",
            "functions": [
                _func("exported_api", start_line=1, is_public=True),
                _func("__init__", start_line=10),
                _func("main", start_line=20),
                _func("iface_sig", start_line=30, def_shape="signature"),
                _func("__global_context__", start_line=0, is_synthetic_slice=True, calls_only=True),
            ],
        },
        {
            "path": "jobs/batch.jcl",
            "lang_id": "jcl",
            "functions": [
                _func("STEP01", start_line=1),
            ],
        },
        {
            "path": "tests/test_mod.py",
            "lang_id": "python",
            "functions": [
                _func("test_something", start_line=1),
            ],
        },
    ]
    lang_defs = {"jcl": {"invocation_model": "positional"}}
    stats = attach_dead_code_metrics(parsed, [], lang_defs)
    assert stats["unreferenced_functions_count"] == 0
    for f in parsed:
        assert f["unreferenced_functions_count"] == 0
        for fn in f["functions"]:
            assert fn["is_unreferenced"] is False


def test_case_insensitive_language_matches_regardless_of_case():
    parsed = [
        {
            "path": "src/prog.cbl",
            "lang_id": "cobol",
            "functions": [
                _func("MAIN-PROG", start_line=1, def_shape="main_line", calls_out_to=["calc-tax"]),
                _func("CALC-TAX", start_line=20),
                _func("DEAD-PARA", start_line=40),
            ],
        }
    ]
    flags, counts = detect_unreferenced_functions(parsed, [], {})
    assert flags[("src/prog.cbl", "MAIN-PROG", 1)] is False
    assert flags[("src/prog.cbl", "CALC-TAX", 20)] is False
    assert flags[("src/prog.cbl", "DEAD-PARA", 40)] is True
    assert counts["src/prog.cbl"] == 1


def test_option1_risk_dead_code_driven_by_unreferenced_functions():
    sp = SignalProcessor()
    dead_idx = sp.RISK_SCHEMA.index("dead_code")
    parsed = [
        {
            "path": "src/clean.py",
            "lang_id": "python",
            "total_loc": 100,
            "risk_vector": [0.0] * len(sp.RISK_SCHEMA),
            "unreferenced_functions_count": 0,
            "unreferenced_functions_loc": 0,
            "mitigations": [],
            "telemetry": {"multipliers": {"dead": 1.0}},
            "functions": [_func("main", start_line=1)],
        },
        {
            "path": "src/dead.py",
            "lang_id": "python",
            "total_loc": 100,
            "risk_vector": [0.0] * len(sp.RISK_SCHEMA),
            "unreferenced_functions_count": 3,
            "unreferenced_functions_loc": 35,
            "mitigations": [],
            "telemetry": {"multipliers": {"dead": 1.0}},
            "functions": [_func("_a", start_line=1, loc=35)],
        },
        {
            "path": "src/suppressed.py",
            "lang_id": "python",
            "total_loc": 100,
            "risk_vector": [0.0] * len(sp.RISK_SCHEMA),
            "unreferenced_functions_count": 3,
            "unreferenced_functions_loc": 35,
            "mitigations": ["dead_code"],
            "telemetry": {"multipliers": {"dead": 1.0}},
            "functions": [_func("_b", start_line=1, loc=35)],
        },
    ]
    sp.update_dead_code_risk(parsed)
    assert parsed[0]["risk_vector"][dead_idx] == 0.0
    assert parsed[1]["risk_vector"][dead_idx] > 90.0
    assert parsed[2]["risk_vector"][dead_idx] == 0.0


def test_full_scan_delta_scan_and_db_persistence(tmp_path: Path, monkeypatch):
    repo = tmp_path / "sample_repo"
    repo.mkdir()
    (repo / "app.py").write_text(
        "def main():\n"
        "    return _live_helper(1)\n\n"
        "def _live_helper(x):\n"
        "    return x + 1\n\n"
        "def _dead_helper(y):\n"
        "    z = y * 2\n"
        "    return z + 3\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    monkeypatch.chdir(out_dir)

    resolved = resolve_config()
    cfg = {
        "LANGUAGE_DEFINITIONS": LANGUAGE_DEFINITIONS,
        "APERTURE_CONFIG": resolved.APERTURE_CONFIG,
        "PRIORITY_WHITELIST": resolved.PRIORITY_WHITELIST,
        "GUIDESTAR_CONFIG": resolved.GUIDESTAR_CONFIG,
        "WORKERS": 1,
    }
    scope = Orchestrator(str(repo), cfg)
    scope.execute_pipeline(output_file=str(out_dir / "galaxy.json"))

    db_files = list(out_dir.glob("*_master.db"))
    assert db_files, "Expected master DB to be created by full scan"
    db_path = db_files[0]

    # Check DB columns persisted accurately
    conn = sqlite3.connect(str(db_path))
    try:
        file_row = conn.execute(
            "SELECT unreferenced_functions_count, risk_dead_code FROM file_data WHERE file_path = 'app.py'"
        ).fetchone()
        assert file_row is not None
        assert file_row[0] == 1
        assert file_row[1] > 0.0

        func_rows = dict(
            conn.execute(
                "SELECT func_name, is_unreferenced FROM function_data "
                "JOIN file_data ON function_data.file_id = file_data.id "
                "WHERE file_data.file_path = 'app.py'"
            ).fetchall()
        )
        assert func_rows["main"] == 0
        assert func_rows["_live_helper"] == 0
        assert func_rows["_dead_helper"] == 1
    finally:
        conn.close()

    # Verify schema auto-heal on an older DB missing the two new columns
    legacy_db = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(legacy_db))
    conn.execute("CREATE TABLE file_data (id INTEGER PRIMARY KEY, repo_name TEXT, commit_hash TEXT, file_path TEXT)")
    conn.execute("CREATE TABLE function_data (id INTEGER PRIMARY KEY, file_id INTEGER, func_name TEXT)")
    conn.commit()
    conn.close()

    rk = RecordKeeper()
    rk.record_mission(
        [],
        [],
        {},
        {"target": "L", "git_audit": {"commit_hash": "c1", "latest_commit_date": "2026-09-23T00:00:00Z"}},
        str(legacy_db),
    )
    conn = sqlite3.connect(str(legacy_db))
    try:
        f_cols = {row[1] for row in conn.execute("PRAGMA table_info(file_data)")}
        fn_cols = {row[1] for row in conn.execute("PRAGMA table_info(function_data)")}
        assert "unreferenced_functions_count" in f_cols
        assert "is_unreferenced" in fn_cols
    finally:
        conn.close()
