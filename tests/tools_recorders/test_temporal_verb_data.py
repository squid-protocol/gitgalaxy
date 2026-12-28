"""Persistence, cascade, delta-scan rehydration, and GalaxyIR tests for temporal_verb_data (#11521)."""

import sqlite3

from gitgalaxy.core.state_rehydrator import StateRehydrator
from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import EngineTemporalVerb, load_galaxy_ir

SESSION = {
    "target": "TemporalRepo",
    "git_audit": {"commit_hash": "tv11521", "latest_commit_date": "2026-12-27T00:00:00Z"},
}


def _record(tmp_path, files, commit="tv11521"):
    db = tmp_path / "m.db"
    session = {
        "target": "TemporalRepo",
        "git_audit": {"commit_hash": commit, "latest_commit_date": "2026-12-27T00:00:00Z"},
    }
    RecordKeeper().record_mission(files, [], {}, session, str(db))
    return db


def test_temporal_verb_data_round_trip_cascade_and_idempotency(tmp_path):
    go_verbs = [
        {
            "verb": "defer",
            "source_verb": "time.Sleep",
            "target": None,
            "token": None,
            "timing": "5 * time.Second",
            "detail": None,
            "line": 12,
        },
        {
            "verb": "spawn_detached",
            "source_verb": "go",
            "target": "worker",
            "token": None,
            "timing": None,
            "detail": None,
            "line": 14,
        },
        {
            "verb": "collect",
            "source_verb": "WaitGroup.Wait",
            "target": "wg",
            "token": "wg",
            "timing": None,
            "detail": None,
            "line": 20,
        },
    ]
    cics_verbs = [
        {
            "verb": "spawn_detached",
            "source_verb": "RUN",
            "target": "OCR1",
            "token": "WS-TOK",
            "timing": None,
            "detail": "CHANNEL(CH1)",
            "line": 31,
        },
        {
            "verb": "collect",
            "source_verb": "FETCH CHILD",
            "target": None,
            "token": "WS-TOK",
            "timing": None,
            "detail": None,
            "line": 35,
        },
    ]
    files = [
        {"path": "svc/worker.go", "lang_id": "go", "raw_imports": [], "temporal_verbs": go_verbs},
        {"path": "cics/prog.cbl", "lang_id": "cobol", "raw_imports": [], "temporal_verbs": cics_verbs},
    ]
    db = _record(tmp_path, files)

    # Re-record same snapshot: idempotent, no duplicates.
    _record(tmp_path, files)
    with sqlite3.connect(db) as con:
        count = con.execute("SELECT COUNT(*) FROM temporal_verb_data").fetchone()[0]
    assert count == 5

    # Delta-scan rehydration restores identical payloads.
    ram = StateRehydrator(str(db)).load_state("TemporalRepo")["ram_cache"]
    assert ram["svc/worker.go"]["temporal_verbs"] == go_verbs
    assert ram["cics/prog.cbl"]["temporal_verbs"] == cics_verbs

    # GalaxyIR loads EngineTemporalVerb rows for both Go and COBOL.
    ir = load_galaxy_ir(str(db), "TemporalRepo")
    go_file = next(f for f in ir.files.values() if f.file_path == "svc/worker.go")
    cics_file = next(f for f in ir.files.values() if f.file_path == "cics/prog.cbl")
    assert len(go_file.temporal_verbs) == 3
    assert isinstance(go_file.temporal_verbs[0], EngineTemporalVerb)
    assert go_file.temporal_verbs[0].verb == "defer"
    assert go_file.temporal_verbs[0].timing == "5 * time.Second"
    assert len(cics_file.temporal_verbs) == 2
    assert cics_file.temporal_verbs[0].verb == "spawn_detached"
    assert cics_file.temporal_verbs[0].token == "WS-TOK"

    # FK cascade: deleting file_data removes temporal_verb_data rows.
    with sqlite3.connect(db) as con:
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("DELETE FROM file_data WHERE file_path = 'svc/worker.go'")
        con.commit()
        remaining = con.execute("SELECT COUNT(*) FROM temporal_verb_data").fetchone()[0]
    assert remaining == 2


def test_galaxy_ir_loads_pre_channel_db_without_temporal_verb_table(tmp_path):
    """A database created before #11521 (missing temporal_verb_data) still loads cleanly."""
    db = _record(tmp_path, [{"path": "a.go", "lang_id": "go", "raw_imports": []}])
    with sqlite3.connect(db) as con:
        con.execute("DROP TABLE temporal_verb_data")
        con.commit()
    ir = load_galaxy_ir(str(db), "TemporalRepo")
    f = next(iter(ir.files.values()))
    assert f.temporal_verbs == []
