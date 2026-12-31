"""Recorder, rehydrator, audit, LLM brief, and GalaxyIR tests for dispatch_role_data (#11520)."""

import json
import sqlite3
from dataclasses import replace

from gitgalaxy.core.dispatch_role import DELEGATION_CAVEAT, classify_repo_dispatch_role
from gitgalaxy.core.fact_channels import CHANNELS_BY_NAME, dispatch_role
from gitgalaxy.core.state_rehydrator import StateRehydrator
from gitgalaxy.recorders.audit_recorder import AuditRecorder
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir

SESSION = {
    "target": "DispatchRepo",
    "git_audit": {"commit_hash": "disp11520", "latest_commit_date": "2026-12-27T00:00:00Z"},
}


def test_dispatch_role_round_trips_through_db_rehydrator_and_ir(tmp_path):
    files = [
        {
            "path": "src/scheduler/loop.c",
            "lang_id": "c",
            "raw_imports": [],
            "dispatch_role_sites": [
                {"role": "host", "kind": "event_demux_loop", "construct": "epoll_wait", "runtime": None, "line": 42},
                {
                    "role": "host",
                    "kind": "custom_queue_drain",
                    "construct": "uv__run_timers",
                    "runtime": None,
                    "line": 55,
                },
            ],
        },
        {
            "path": "api/server.py",
            "lang_id": "python",
            "raw_imports": [],
            "dispatch_role_sites": [
                {
                    "role": "delegated",
                    "kind": "runtime_delegation",
                    "construct": "uvicorn.run",
                    "runtime": "uvicorn/asgi",
                    "line": 18,
                },
            ],
        },
    ]
    summary = {"dispatch_role": classify_repo_dispatch_role(files)}
    db = tmp_path / "dispatch.db"
    RecordKeeper().record_mission(files, [], summary, SESSION, str(db))

    # 1. Verify SQLite tables (dispatch_role_data + repo_data columns)
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(
            "SELECT role, kind, construct, runtime, line_number FROM dispatch_role_data ORDER BY id"
        ).fetchall()
        repo_row = conn.execute(
            "SELECT dispatch_role, dispatch_role_summary FROM repo_data WHERE repo_name = ?",
            ("DispatchRepo",),
        ).fetchone()
    finally:
        conn.close()

    assert rows == [
        ("host", "event_demux_loop", "epoll_wait", None, 42),
        ("host", "custom_queue_drain", "uv__run_timers", None, 55),
        ("delegated", "runtime_delegation", "uvicorn.run", "uvicorn/asgi", 18),
    ]
    assert repo_row is not None
    assert repo_row[0] == "mixed"
    repo_summary = json.loads(repo_row[1])
    assert repo_summary["host_components"] == ["src/scheduler"]
    assert repo_summary["delegated_runtimes"] == ["uvicorn/asgi"]
    assert repo_summary["caveat"] == DELEGATION_CAVEAT

    # 2. Verify delta-scan rehydration restores exact payload
    rehydrated = StateRehydrator(str(db)).load_state("DispatchRepo")["ram_cache"]
    assert rehydrated["src/scheduler/loop.c"]["dispatch_role_sites"] == files[0]["dispatch_role_sites"]
    assert rehydrated["api/server.py"]["dispatch_role_sites"] == files[1]["dispatch_role_sites"]

    # 3. Verify GalaxyIR loads EngineDispatchRoleSite rows
    ir = load_galaxy_ir(str(db), "DispatchRepo")
    loop_file = ir.files["src/scheduler/loop.c"]
    assert len(loop_file.dispatch_role_sites) == 2
    assert loop_file.dispatch_role_sites[0].construct == "epoll_wait"
    assert loop_file.dispatch_role_sites[0].line == 42

    # 4. The channel's own renderers (hidden from the brief, #11526) include caveat and host components
    line_fn, sum_fn = dispatch_role.CHANNEL.llm_line.render, dispatch_role.CHANNEL.llm_summary.render
    assert "epoll_wait" in line_fn(files[0])[0]
    summary_bullet = sum_fn(files)
    assert summary_bullet is not None
    assert "`mixed`" in summary_bullet
    assert "src/scheduler" in summary_bullet
    assert "uvicorn/asgi" in summary_bullet
    assert DELEGATION_CAVEAT in summary_bullet


def test_audit_recorder_emits_dispatch_role_summary_and_caveat(tmp_path, monkeypatch):
    files = [
        {
            "path": "app.js",
            "lang_id": "javascript",
            "directory_group": "__monolith__",
            "total_loc": 20,
            "coding_loc": 18,
            "dispatch_role_sites": [
                {
                    "role": "delegated",
                    "kind": "runtime_delegation",
                    "construct": "server.listen",
                    "runtime": "node-http/express",
                    "line": 12,
                },
            ],
        }
    ]
    summary = {
        "directory_groups": {"__monolith__": {"total_mass": 1.0, "file_count": 1, "avg_exposures": {}}},
        "dispatch_role": classify_repo_dispatch_role(files),
    }
    out = tmp_path / "audit.json"
    AuditRecorder().generate_report(files, [], dict(summary), {}, SESSION, str(out))
    assert "Dispatch Role" not in out.read_text(encoding="utf-8")  # hidden: failed the #11526 hand check
    shown = replace(dispatch_role.CHANNEL, validated=True)
    monkeypatch.setitem(CHANNELS_BY_NAME, "dispatch_role", shown)
    AuditRecorder().generate_report(files, [], summary, {}, SESSION, str(out))
    data = json.loads(out.read_text(encoding="utf-8"))
    dr = data["2. Global Ecosystem Summary"]["Dispatch Role (Guest / Host)"]
    assert dr["Classification"] == "guest"
    assert dr["Runtime Stance"] == "delegated"
    assert dr["Delegated Runtimes"] == ["node-http/express"]
    assert dr["Delegation Caveat"] == DELEGATION_CAVEAT
