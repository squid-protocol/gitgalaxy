"""Recorder, rehydrator, galaxy_ir, and real-scan integration tests for scarcity_bound_data (#11519)."""

import os
import sqlite3
import subprocess
import sys

from gitgalaxy.core.state_rehydrator import StateRehydrator
from gitgalaxy.recorders.audit_recorder import AuditRecorder
from gitgalaxy.recorders.llm_recorder import LLMRecorder
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import EngineScarcityBound, load_galaxy_ir

SESSION = {
    "target": "ScarcityRepo",
    "git_audit": {"commit_hash": "sb11519", "latest_commit_date": "2026-12-27T00:00:00Z"},
}


def test_scarcity_bounds_record_rehydrate_cascade_and_no_duplicates(tmp_path):
    bounds = [
        {
            "bound_kind": "queue",
            "construct": "make(chan)",
            "literal": "64",
            "unit": None,
            "symbolic": False,
            "line": 10,
        },
        {
            "bound_kind": "timeout",
            "construct": "context.WithTimeout",
            "literal": "5*time.Second",
            "unit": "time.Second",
            "symbolic": False,
            "line": 12,
        },
        {
            "bound_kind": "pool",
            "construct": "SetMaxOpenConns",
            "literal": "cfg.PoolSize",
            "unit": None,
            "symbolic": True,
            "line": 15,
        },
    ]
    files = [{"path": "worker.go", "lang_id": "go", "raw_imports": [], "scarcity_bounds": bounds}]
    db = tmp_path / "m.db"

    # Record twice: idempotent (no duplicate rows)
    RecordKeeper().record_mission(files, [], {}, SESSION, str(db))
    RecordKeeper().record_mission(files, [], {}, SESSION, str(db))

    with sqlite3.connect(db) as con:
        rows = con.execute(
            "SELECT bound_kind, construct, literal, unit, symbolic, line_number FROM scarcity_bound_data ORDER BY id"
        ).fetchall()
    assert rows == [
        ("queue", "make(chan)", "64", None, 0, 10),
        ("timeout", "context.WithTimeout", "5*time.Second", "time.Second", 0, 12),
        ("pool", "SetMaxOpenConns", "cfg.PoolSize", None, 1, 15),
    ]

    # Delta-scan restore round-trips identically
    node = StateRehydrator(str(db)).load_state("ScarcityRepo")["ram_cache"]["worker.go"]
    assert node["scarcity_bounds"] == bounds

    # GalaxyIR reader loads EngineScarcityBound objects
    ir = load_galaxy_ir(db, "ScarcityRepo")
    assert ir.files["worker.go"].scarcity_bounds == [
        EngineScarcityBound("queue", "make(chan)", "64", None, False, 10),
        EngineScarcityBound("timeout", "context.WithTimeout", "5*time.Second", "time.Second", False, 12),
        EngineScarcityBound("pool", "SetMaxOpenConns", "cfg.PoolSize", None, True, 15),
    ]

    # FK cascade delete when file_data row is removed
    with sqlite3.connect(db) as con:
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("DELETE FROM file_data WHERE file_path = 'worker.go'")
        con.commit()
        remaining = con.execute("SELECT COUNT(*) FROM scarcity_bound_data").fetchone()[0]
    assert remaining == 0


def test_galaxy_ir_loads_pre_channel_db_without_scarcity_bound_table(tmp_path):
    db = tmp_path / "old.db"
    files = [{"path": "a.py", "lang_id": "python", "raw_imports": []}]
    RecordKeeper().record_mission(files, [], {}, SESSION, str(db))
    with sqlite3.connect(db) as con:
        con.execute("DROP TABLE scarcity_bound_data")
        con.commit()
    ir = load_galaxy_ir(db, "ScarcityRepo")
    assert ir.files["a.py"].scarcity_bounds == []


def test_audit_and_llm_recorders_render_scarcity_bounds(tmp_path, monkeypatch):
    bounds = [
        {
            "bound_kind": "timeout",
            "construct": "setTimeout",
            "literal": "300",
            "unit": None,
            "symbolic": False,
            "line": 4,
        },
        {
            "bound_kind": "pool",
            "construct": "maxPoolSize",
            "literal": "cfg.Pool",
            "unit": None,
            "symbolic": True,
            "line": 8,
        },
    ]
    file_entry = {
        "path": "app.ts",
        "lang_id": "typescript",
        "size_bytes": 100,
        "total_loc": 10,
        "coding_loc": 10,
        "doc_loc": 0,
        "raw_imports": [],
        "scarcity_bounds": bounds,
    }
    block = AuditRecorder()._mainframe_facts_block(file_entry)
    assert "Scarcity Bounds" not in block  # hidden: failed the #11526 hand check
    from gitgalaxy.core.fact_channels import CHANNELS_BY_NAME

    ch = CHANNELS_BY_NAME["scarcity_bound"]
    monkeypatch.setattr("gitgalaxy.recorders.audit_recorder.AUDIT_SECTIONS", (ch.audit_section,))
    block = AuditRecorder()._mainframe_facts_block(file_entry)
    assert block["Scarcity Bounds"] == [
        {"Kind": "timeout", "Construct": "setTimeout", "Literal": "300", "Symbolic": False, "Line": 4},
        {"Kind": "pool", "Construct": "maxPoolSize", "Literal": "cfg.Pool", "Symbolic": True, "Line": 8},
    ]

    # Check LLM line & summary renderers directly via channel registry
    assert ch.llm_line is not None and ch.llm_summary is not None
    lines = ch.llm_line.render(file_entry)
    assert len(lines) == 1 and "timeout:setTimeout=300" in lines[0] and "(symbolic)" in lines[0]
    summary = ch.llm_summary.render([file_entry])
    assert summary is not None and "2 (" in summary and "1 symbolic" in summary
    assert isinstance(LLMRecorder(), LLMRecorder)


def test_real_scan_populates_scarcity_bound_data_for_all_four_languages(tmp_path):
    repo = tmp_path / "sample_repo"
    repo.mkdir()
    (repo / "worker.go").write_text(
        "package main\nfunc main() {\n\tch := make(chan int, 64)\n\t_ = ch\n}\n",
        encoding="utf-8",
    )
    (repo / "Worker.java").write_text(
        "class Worker {\n    void run() {\n        Executors.newFixedThreadPool(8);\n    }\n}\n",
        encoding="utf-8",
    )
    (repo / "worker.py").write_text(
        "from concurrent.futures import ThreadPoolExecutor\npool = ThreadPoolExecutor(max_workers=4)\n",
        encoding="utf-8",
    )
    (repo / "worker.js").write_text(
        "setTimeout(run, 300);\n",
        encoding="utf-8",
    )
    (repo / "worker.ts").write_text(
        "const cfg = { maxRetries: 3 };\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    env = {
        **os.environ,
        "GITGALAXY_DISABLE_GIT_HISTORY": "1",
        "GALAXYSCOPE_MAX_WORKERS": "1",
        "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER",
    }
    subprocess.run(
        [sys.executable, "-m", "gitgalaxy.galaxyscope", str(repo), "--db-only", "--output", str(out_dir)],
        check=True,
        env=env,
    )

    dbs = list(out_dir.glob("*_master.db"))
    assert len(dbs) == 1
    with sqlite3.connect(dbs[0]) as con:
        rows = con.execute(
            "SELECT fd.file_path, sb.bound_kind, sb.construct, sb.literal, sb.symbolic "
            "FROM scarcity_bound_data sb JOIN file_data fd ON sb.file_id = fd.id "
            "ORDER BY fd.file_path, sb.line_number"
        ).fetchall()
    assert ("worker.go", "queue", "make(chan)", "64", 0) in rows
    assert ("Worker.java", "pool", "Executors.newFixedThreadPool", "8", 0) in rows
    assert ("worker.py", "pool", "ThreadPoolExecutor", "4", 0) in rows
    assert ("worker.js", "timeout", "setTimeout", "300", 0) in rows
    assert ("worker.ts", "retry", "maxRetries", "3", 0) in rows
