"""Unit and integration tests for The Clock Card (#11525, epic #11518)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from gitgalaxy.core.clock_card import (
    RUNG_TIME_ARBITRATING,
    RUNG_TIME_AWARE,
    RUNG_TIME_BLIND,
    SHAPE_NAMES,
    compute_clock_card,
    render_clock_card_markdown,
)
from gitgalaxy.core.deadline_propagation import attach_deadline_propagation
from gitgalaxy.core.time_blindness import attach_time_blindness
from gitgalaxy.core.yield_topology import attach_yield_topology
from gitgalaxy.recorders.record_keeper import RecordKeeper


def _file(
    path: str,
    language: str,
    *,
    bounds: list[dict[str, Any]] | None = None,
    verbs: list[dict[str, Any]] | None = None,
    dispatch_sites: list[dict[str, Any]] | None = None,
    cics_commands: list[dict[str, Any]] | None = None,
    mq_calls: list[dict[str, Any]] | None = None,
    signatures: dict[str, int] | None = None,
    functions: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "path": path,
        "language": language,
        "scarcity_bounds": bounds or [],
        "temporal_verbs": verbs or [],
        "dispatch_role_sites": dispatch_sites or [],
        "cics_commands": cics_commands or [],
        "mq_calls": mq_calls or [],
        "equations": signatures or {},
        "functions": functions or [],
    }


def test_time_blind_library_rung_zero_and_none_shape() -> None:
    files = [
        _file("src/reader.py", "python", signatures={"io": 4}),
        _file("src/writer.py", "python", signatures={"io": 3}),
    ]
    dr = {"classification": "guest", "runtime_stance": "passive", "host_site_count": 0}
    card = compute_clock_card(files, dispatch_role=dr)

    assert card["rung"] == RUNG_TIME_BLIND
    assert card["rung_number"] == 0
    assert card["stance"]["label"] == "neither"
    assert card["dominant_shape"] == "none"
    assert all(card["shape_mixture"][s] == 0.0 for s in SHAPE_NAMES)
    assert card["budget"]["bounded_file_share"] == 0.0
    assert card["budget"]["by_kind"] == {}
    assert len(card["caveats"]) >= 2


def test_preemptive_arbitrating_executive_profile() -> None:
    files = [
        _file(
            "Luminary099/EXECUTIVE.agc",
            "agc_assembly",
            bounds=[
                {
                    "bound_kind": "pool",
                    "construct": "NO.CORES",
                    "literal": "7",
                    "unit": None,
                    "symbolic": False,
                    "line": 160,
                },
                {
                    "bound_kind": "iteration",
                    "construct": "ITERCTR",
                    "literal": "20",
                    "unit": None,
                    "symbolic": False,
                    "line": 606,
                },
            ],
            dispatch_sites=[
                {"role": "host", "kind": "defined_yield_point", "construct": "CCS NEWJOB", "line": 294},
            ],
        ),
        _file(
            "Luminary099/WAITLIST.agc",
            "agc_assembly",
            bounds=[
                {
                    "bound_kind": "delay",
                    "construct": "WAITLIST",
                    "literal": "200",
                    "unit": "cs",
                    "symbolic": False,
                    "line": 188,
                },
            ],
            verbs=[{"verb": "defer", "source_verb": "WAITLIST", "timing": "200", "line": 188}],
        ),
    ]
    dr = {
        "classification": "host",
        "runtime_stance": "self_hosted",
        "host_site_count": 2,
        "host_components": ["Luminary099"],
        "delegated_runtimes": [],
    }
    yt = {
        "widest_critical_section_reaches": [
            {
                "anchor_site": {"path": "Luminary099/EXECUTIVE.agc", "name": "FINDVAC", "start_line": 52},
                "mechanism": "interrupts_masked",
                "reach_count": 3,
            }
        ]
    }
    card = compute_clock_card(files, dispatch_role=dr, yield_topology=yt)

    assert card["rung"] == RUNG_TIME_ARBITRATING
    assert card["rung_number"] == 2
    assert card["stance"]["label"] == "owns_executive"
    assert card["dominant_shape"] == "preemptive"
    assert card["shape_mixture"]["preemptive"] > card["shape_mixture"]["clockwork"]
    assert card["shape_mixture"]["clockwork"] > 0.0
    assert card["budget"]["bounded_file_share"] == 1.0
    assert set(card["budget"]["by_kind"].keys()) == {"pool", "iteration", "delay"}
    assert card["preference_ordering"]["inside_locks"][0]["function"] == "FINDVAC"


def test_linear_batch_and_cli_shapes() -> None:
    batch_files = [
        _file("JCL/RUN.jcl", "jcl", verbs=[{"verb": "step_guard", "source_verb": "EXEC", "line": 5}]),
        _file("COBOL/SAM1.cbl", "cobol", signatures={"io": 5}),
    ]
    batch_card = compute_clock_card(batch_files, dispatch_role={"classification": "guest", "runtime_stance": "passive"})
    assert batch_card["dominant_shape"] == "linear"
    assert batch_card["shape_mixture"]["linear"] == 1.0

    cli_files = [
        _file("src/main.rs", "rust", signatures={"io": 3}, functions=[{"name": "main"}]),
        _file("src/search.rs", "rust", signatures={"io": 2}),
    ]
    cli_card = compute_clock_card(cli_files, dispatch_role={"classification": "guest", "runtime_stance": "passive"})
    assert cli_card["dominant_shape"] == "linear"
    assert cli_card["shape_mixture"]["linear"] == 1.0


def test_reactive_delegated_web_service() -> None:
    files = [
        _file(
            "server.go",
            "go",
            dispatch_sites=[
                {
                    "role": "delegated",
                    "kind": "runtime_delegation",
                    "construct": "ListenAndServe",
                    "runtime": "go-net-http",
                    "line": 42,
                }
            ],
        ),
        _file(
            "routes.go",
            "go",
            dispatch_sites=[{"role": "guest", "kind": "handler_registration", "construct": "GET", "line": 12}],
        ),
    ]
    dr = {
        "classification": "guest",
        "runtime_stance": "delegated",
        "delegated_runtimes": ["go-net-http"],
        "host_site_count": 0,
    }
    card = compute_clock_card(files, dispatch_role=dr)

    assert card["rung"] == RUNG_TIME_AWARE
    assert card["rung_number"] == 1
    assert card["stance"]["label"] == "delegates_to_runtime"
    assert card["stance"]["delegated_runtimes"] == ["go-net-http"]
    assert card["dominant_shape"] == "reactive"
    assert card["shape_mixture"]["reactive"] == 1.0


def test_queued_plus_clockwork_mixture_and_preference_ordering() -> None:
    files = [
        _file(
            "worker.go",
            "go",
            bounds=[
                {
                    "bound_kind": "pool",
                    "construct": "Concurrency",
                    "literal": "10",
                    "unit": None,
                    "symbolic": False,
                    "line": 20,
                },
                {
                    "bound_kind": "retry",
                    "construct": "MaxRetry",
                    "literal": "25",
                    "unit": None,
                    "symbolic": False,
                    "line": 31,
                },
            ],
            dispatch_sites=[{"role": "guest", "kind": "worker_loop", "construct": "for+select", "line": 50}],
        ),
        _file(
            "heartbeat.go",
            "go",
            bounds=[
                {
                    "bound_kind": "interval",
                    "construct": "NewTicker",
                    "literal": "5",
                    "unit": "s",
                    "symbolic": False,
                    "line": 18,
                },
            ],
            dispatch_sites=[{"role": "guest", "kind": "ticker_loop", "construct": "for+select(timer)", "line": 22}],
        ),
        _file(
            "queue.go",
            "go",
            bounds=[
                {
                    "bound_kind": "queue",
                    "construct": "make(chan)",
                    "literal": "64",
                    "unit": None,
                    "symbolic": False,
                    "line": 14,
                },
            ],
        ),
    ]
    files[0]["functions"] = [
        {"name": "flushMetrics", "start_line": 90, "deadline_status": "absent", "deadline_io_exposed": True},
        {"name": "pureHelper", "start_line": 99, "deadline_status": "absent", "deadline_io_exposed": False},
    ]
    dp = {"counts": {"entry_points_total": 2, "carried": 1, "absent_io_exposed": 1}}
    card = compute_clock_card(
        files, dispatch_role={"classification": "guest", "runtime_stance": "reactive"}, deadline_propagation=dp
    )

    assert card["rung"] == RUNG_TIME_AWARE
    assert card["dominant_shape"] == "queued"
    assert card["shape_mixture"]["queued"] > card["shape_mixture"]["clockwork"] > 0.0
    assert len(card["preference_ordering"]["carries_retries"]) == 1
    assert card["preference_ordering"]["carries_retries"][0]["construct"] == "MaxRetry"
    assert len(card["preference_ordering"]["no_timeout"]) == 1
    assert card["preference_ordering"]["no_timeout"][0]["function"] == "flushMetrics"


def test_ratios_are_loc_and_repo_size_invariant() -> None:
    """Scaling a repo by 10x identical files must not change shape_mixture or budget file_share."""
    base_files = [
        _file(
            "worker_0.go",
            "go",
            bounds=[
                {
                    "bound_kind": "pool",
                    "construct": "workers",
                    "literal": "8",
                    "unit": None,
                    "symbolic": False,
                    "line": 10,
                }
            ],
        ),
        _file(
            "ticker_0.go",
            "go",
            bounds=[
                {
                    "bound_kind": "interval",
                    "construct": "NewTicker",
                    "literal": "1",
                    "unit": "s",
                    "symbolic": False,
                    "line": 12,
                }
            ],
        ),
    ]
    scaled_files = []
    for i in range(10):
        scaled_files.append(
            _file(
                f"worker_{i}.go",
                "go",
                bounds=[
                    {
                        "bound_kind": "pool",
                        "construct": "workers",
                        "literal": "8",
                        "unit": None,
                        "symbolic": False,
                        "line": 10,
                    }
                ],
            )
        )
        scaled_files.append(
            _file(
                f"ticker_{i}.go",
                "go",
                bounds=[
                    {
                        "bound_kind": "interval",
                        "construct": "NewTicker",
                        "literal": "1",
                        "unit": "s",
                        "symbolic": False,
                        "line": 12,
                    }
                ],
            )
        )

    small = compute_clock_card(base_files)
    large = compute_clock_card(scaled_files)
    assert small["shape_mixture"] == large["shape_mixture"]
    assert small["shape_file_shares"] == large["shape_file_shares"]
    assert small["budget"]["bounded_file_share"] == large["budget"]["bounded_file_share"]
    assert small["budget"]["by_kind"]["pool"]["file_share"] == large["budget"]["by_kind"]["pool"]["file_share"]


def test_render_clock_card_markdown_sections(monkeypatch) -> None:
    monkeypatch.setattr("gitgalaxy.core.clock_card.SHOW_TIME_BLINDNESS_GRADE", True)  # hidden by default (#11526)
    files = [
        _file(
            "cron.go",
            "go",
            bounds=[
                {
                    "bound_kind": "interval",
                    "construct": "Every",
                    "literal": "60",
                    "unit": "s",
                    "symbolic": False,
                    "line": 15,
                }
            ],
        ),
    ]
    card = compute_clock_card(files, time_blindness_grade="bounded")
    md = "\n".join(render_clock_card_markdown(card))

    assert "## 4.7 TIME ARCHITECTURE (THE CLOCK CARD)" in md
    assert "`time-aware` (rung 1)" in md
    assert "**clockwork**" in md
    assert "### The Budget (What This System Rations)" in md
    assert "### Preference Ordering (Unscored)" in md
    assert "`bounded`" in md


def test_record_keeper_persists_clock_card_columns(tmp_path: Path) -> None:
    db_path = tmp_path / "clock_card_test.db"
    rk = RecordKeeper()

    card = compute_clock_card(
        [
            _file(
                "cron.go",
                "go",
                bounds=[
                    {
                        "bound_kind": "interval",
                        "construct": "NewTicker",
                        "literal": "5",
                        "unit": "s",
                        "symbolic": False,
                        "line": 10,
                    }
                ],
            )
        ],
        dispatch_role={"classification": "guest", "runtime_stance": "delegated", "delegated_runtimes": ["go-net-http"]},
    )

    session_meta = {
        "target": "clock-demo",
        "git_audit": {"commit_hash": "deadbeef" * 5, "commit_date": "2026-12-28T00:00:00Z"},
    }
    summary = {
        "total_loc": 10,
        "total_coding_loc": 8,
        "verified_files": 1,
        "clock_card": card,
    }
    rk.record_mission([], [], summary, session_meta, str(db_path))

    conn = sqlite3.connect(str(db_path))
    try:
        row = conn.execute(
            "SELECT clock_card_rung, clock_card_stance, clock_card_dominant_shape, clock_card_summary "
            "FROM repo_data WHERE repo_name = ?",
            ("clock-demo",),
        ).fetchone()
    finally:
        conn.close()

    assert row is not None
    assert row[0] == RUNG_TIME_AWARE
    assert row[1] == "delegates_to_runtime"
    assert row[2] == "clockwork"
    decoded = json.loads(row[3])
    assert decoded["shape_mixture"]["clockwork"] == 1.0


def test_card_reads_what_the_real_producers_emit() -> None:
    """The three lists and the grade come from the producers' own output, not from a hand-written copy of its shape."""
    lock_scope = {
        "confidence": "scoped",
        "mechanism": "defer_unlock",
        "locked_calls": ["save"],
        "direct_hazards": ["sleep"],
    }
    funcs = [
        {"name": "hold", "start_line": 5, "hit_vector": {"sync_locks": 1, "io": 1}, "lock_scope_info": lock_scope},
        {"name": "save", "start_line": 20, "hit_vector": {"io": 1}},
    ]
    # More bounded entry points than the summary's list holds: they sort first and push every unbounded one out of it.
    bounded = [
        {
            "name": f"bounded{i}",
            "start_line": 100 + i,
            "hit_vector": {"io": 1},
            "deadline_info": {"accepts_deadline": True, "deadline_params": ["ctx"]},
        }
        for i in range(60)
    ]
    files = [_file("store.go", "go"), _file("bounded.go", "go")]
    files[0].update(lang_id="go", functions=funcs)
    files[1].update(lang_id="go", functions=bounded)
    sites = [
        {
            "src_path": "store.go",
            "src_name": "hold",
            "src_line": 5,
            "dst_path": "store.go",
            "dst_name": "save",
            "dst_line": 20,
            "dst_kind": "function",
            "resolution": "file",
            "callee": "save",
        }
    ]
    yt = attach_yield_topology(files, sites)
    dp = attach_deadline_propagation(files, sites)
    tb = attach_time_blindness(files, dp)
    assert "hold" not in {e["name"] for e in dp["entry_points"]}

    card = compute_clock_card(files, yield_topology=yt, deadline_propagation=dp, time_blindness_grade=tb["grade"])

    prefs = card["preference_ordering"]
    assert [(r["file"], r["function"], r["line"], r["lock_kind"]) for r in prefs["inside_locks"]] == [
        ("store.go", "hold", 5, "defer_unlock")
    ]
    assert ("store.go", "hold") in {(r["file"], r["function"]) for r in prefs["no_timeout"]}
    assert not any(r["function"].startswith("bounded") for r in prefs["no_timeout"])
    assert card["time_blindness_grade"] == tb["grade"]
