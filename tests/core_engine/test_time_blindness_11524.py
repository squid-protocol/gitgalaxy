"""Tests for #11524: Time-blindness grade (per-file, per-repo, framework-default guard, E2E)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from gitgalaxy.core.time_blindness import (
    CHANNELS_NOT_RUN_CAVEAT,
    GRADE_BLIND,
    GRADE_BLIND_RUNTIME_DEFAULTS,
    GRADE_BOUNDED,
    GRADE_EDGE_AWARE,
    GRADE_PARTIAL,
    GRADE_UNEXPOSED,
    NOT_A_RISK_SCORE_CAVEAT,
    RECOGNIZED_DEFAULT_DEADLINE_RUNTIMES,
    RUNTIME_DEFAULTS_CAVEAT,
    STATIC_BOUNDS_CAVEAT,
    attach_time_blindness,
    compute_time_blindness,
    detect_file_recognized_runtimes,
    grade_file_time_blindness,
)


def _file(
    path: str,
    lang_id: str = "python",
    *,
    equations: dict[str, int] | None = None,
    scarcity_bounds: list[dict[str, Any]] | None = None,
    temporal_verbs: list[dict[str, Any]] | None = None,
    dispatch_role_sites: list[dict[str, Any]] | None = None,
    raw_imports: list[Any] | None = None,
    functions: list[dict[str, Any]] | None = None,
    mq_calls: list[dict[str, Any]] | None = None,
    cics_tasks: list[dict[str, Any]] | None = None,
    cics_resources: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "path": path,
        "lang_id": lang_id,
        "equations": equations or {},
        "scarcity_bounds": scarcity_bounds or [],
        "temporal_verbs": temporal_verbs or [],
        "dispatch_role_sites": dispatch_role_sites or [],
        "raw_imports": raw_imports or [],
        "functions": functions or [],
        "mq_calls": mq_calls or [],
        "cics_tasks": cics_tasks or [],
        "cics_resources": cics_resources or [],
    }


# ------------------------------------------------------------------------------
# Per-file grading
# ------------------------------------------------------------------------------


def test_unexposed_pure_compute_and_non_code_files():
    pure = _file("src/math_utils.py", equations={"branch": 5, "calls_out": 3})
    res = grade_file_time_blindness(pure)
    assert res["grade"] == GRADE_UNEXPOSED
    assert res["exposure_kinds"] == []

    doc = _file("README.md", lang_id="markdown", equations={"io": 10})
    assert grade_file_time_blindness(doc)["grade"] == GRADE_UNEXPOSED


def test_blind_when_exposed_with_zero_control_and_no_default_runtime():
    # Python `requests` has NO default timeout (waits forever), so it must grade `blind`.
    f = _file(
        "src/fetcher.py",
        equations={"io": 3, "ipc_rpc_bridges": 1},
        raw_imports=["requests", ("urllib.request", "urlopen")],
    )
    res = grade_file_time_blindness(f)
    assert res["grade"] == GRADE_BLIND
    assert "io" in res["exposure_kinds"]
    assert "ipc_rpc_bridges" in res["exposure_kinds"]
    assert res["recognized_runtimes"] == []


def test_blind_go_net_http_does_not_trigger_default_deadline_guard():
    # Go's net/http DefaultClient and ListenAndServe have zero default timeout.
    f = _file(
        "cmd/server.go",
        lang_id="go",
        equations={"io": 2, "concurrency": 1},
        raw_imports=["net/http"],
        dispatch_role_sites=[
            {
                "role": "delegated",
                "kind": "runtime_delegation",
                "construct": "http.ListenAndServe",
                "runtime": "go-net-http",
                "line": 12,
            }
        ],
    )
    res = grade_file_time_blindness(f)
    assert res["grade"] == GRADE_BLIND
    assert res["recognized_runtimes"] == []


def test_blind_runtime_defaults_guard_via_imports_delegation_and_cics():
    # 1. Via delegated runtime from dispatch_role (#11520)
    express_f = _file(
        "src/app.js",
        lang_id="javascript",
        equations={"io": 4},
        dispatch_role_sites=[
            {
                "role": "delegated",
                "kind": "runtime_delegation",
                "construct": "app.listen",
                "runtime": "node-http/express",
                "line": 20,
            }
        ],
    )
    res_exp = grade_file_time_blindness(express_f)
    assert res_exp["grade"] == GRADE_BLIND_RUNTIME_DEFAULTS
    assert "node-http/express" in res_exp["recognized_runtimes"]

    # 2. Via recognized client/framework imports (including tuple imports)
    py_f = _file(
        "src/api.py",
        equations={"io": 2},
        raw_imports=["fastapi", ("httpx", "AsyncClient")],
    )
    res_py = grade_file_time_blindness(py_f)
    assert res_py["grade"] == GRADE_BLIND_RUNTIME_DEFAULTS
    assert res_py["recognized_runtimes"] == ["fastapi", "httpx"]

    # 3. Via CICS region runtime facts
    cics_f = _file(
        "cbl/CUSTREAD.cbl",
        lang_id="cobol",
        cics_resources=[{"verb": "READ", "resource": "CUSTFILE", "line": 42}],
    )
    res_cics = grade_file_time_blindness(cics_f)
    assert res_cics["grade"] == GRADE_BLIND_RUNTIME_DEFAULTS
    assert "cics" in res_cics["recognized_runtimes"]


def test_edge_aware_when_deadline_dies_at_depth_1_with_no_internal_bounds():
    f = _file(
        "src/handler.go",
        lang_id="go",
        equations={"io": 2},
        functions=[
            {
                "name": "HandleRequest",
                "start_line": 10,
                "hit_vector": {"io": 2},
                "deadline_status": "dropped",
                "deadline_frontier_depth": 1,
                "deadline_info": {"accepts_deadline": True},
            }
        ],
    )
    res = grade_file_time_blindness(f)
    assert res["grade"] == GRADE_EDGE_AWARE
    assert res["control_counts"]["deadline_dropped_depth_1"] == 1
    assert "HandleRequest" in res["unbounded_functions"]


def test_partial_when_some_paths_bounded_and_some_unbounded():
    f = _file(
        "src/service.py",
        equations={"io": 4},
        scarcity_bounds=[{"bound_kind": "timeout", "literal": "30", "line": 15}],
        functions=[
            {
                "name": "fetch_bounded",
                "start_line": 10,
                "hit_vector": {"io": 2},
                "deadline_status": "carried",
                "deadline_frontier_depth": 2,
                "deadline_info": {"accepts_deadline": True},
            },
            {
                "name": "fetch_unbounded",
                "start_line": 30,
                "hit_vector": {"io": 2},
                "deadline_status": "absent",
                "deadline_frontier_depth": 0,
                "deadline_info": {"accepts_deadline": False},
            },
        ],
    )
    res = grade_file_time_blindness(f)
    assert res["grade"] == GRADE_PARTIAL
    assert "fetch_unbounded" in res["unbounded_functions"]
    assert "fetch_bounded" not in res["unbounded_functions"]


def test_bounded_via_timeout_retry_cancel_or_carried_deadline():
    # Timeout bound
    f_timeout = _file(
        "src/client.py",
        equations={"io": 2},
        scarcity_bounds=[{"bound_kind": "timeout", "literal": "10", "line": 8}],
    )
    assert grade_file_time_blindness(f_timeout)["grade"] == GRADE_BOUNDED

    # Retry cap
    f_retry = _file(
        "src/retry.py",
        equations={"ipc_rpc_bridges": 1},
        scarcity_bounds=[{"bound_kind": "retry", "literal": "3", "line": 12}],
    )
    assert grade_file_time_blindness(f_retry)["grade"] == GRADE_BOUNDED

    # Cancellation verb
    f_cancel = _file(
        "src/worker.go",
        lang_id="go",
        temporal_verbs=[
            {"verb": "spawn_detached", "source_verb": "go", "line": 10},
            {"verb": "cancel", "source_verb": "cancel", "line": 20},
        ],
    )
    assert grade_file_time_blindness(f_cancel)["grade"] == GRADE_BOUNDED

    # Carried deadline propagation
    f_carried = _file(
        "src/repo.go",
        lang_id="go",
        equations={"io": 1},
        functions=[
            {
                "name": "QueryUser",
                "start_line": 5,
                "hit_vector": {"io": 1},
                "deadline_status": "carried",
                "deadline_frontier_depth": 2,
                "deadline_info": {"accepts_deadline": True},
            }
        ],
    )
    assert grade_file_time_blindness(f_carried)["grade"] == GRADE_BOUNDED


# ------------------------------------------------------------------------------
# Repo-level grading & invariants
# ------------------------------------------------------------------------------


def test_repo_grades_all_four_active_levels_plus_unexposed_and_guard():
    # 1. Unexposed repo (only test file has IO; production files govern)
    files_unexp = [
        _file("src/calc.py", equations={"branch": 4}),
        _file("tests/test_calc.py", equations={"io": 2}),
    ]
    _, s_unexp = compute_time_blindness(files_unexp)
    assert s_unexp["grade"] == GRADE_UNEXPOSED
    assert s_unexp["exposed_files_count"] == 0
    assert s_unexp["all_code_file_grade_counts"][GRADE_BLIND] == 1

    # 2. Blind repo
    files_blind = [_file("src/net.py", equations={"io": 3}, raw_imports=["socket"])]
    _, s_blind = compute_time_blindness(files_blind)
    assert s_blind["grade"] == GRADE_BLIND
    assert s_blind["bounded_file_ratio"] == 0.0
    assert len(s_blind["unbounded_files"]) == 1

    # 3. Blind (runtime defaults unread) repo
    files_rt = [
        _file(
            "src/server.java",
            lang_id="java",
            equations={"io": 3},
            raw_imports=["org.springframework.web.bind.annotation"],
        ),
        _file("src/helper.java", lang_id="java", equations={"io": 1}),
    ]
    _, s_rt = compute_time_blindness(files_rt)
    assert s_rt["grade"] == GRADE_BLIND_RUNTIME_DEFAULTS
    assert "spring" in s_rt["recognized_runtimes"]

    # 4. Edge-aware repo
    files_edge = [
        _file(
            "src/api.go",
            lang_id="go",
            equations={"io": 2},
            functions=[
                {
                    "name": "Serve",
                    "start_line": 1,
                    "hit_vector": {"io": 2},
                    "deadline_status": "dropped",
                    "deadline_frontier_depth": 1,
                    "deadline_info": {"accepts_deadline": True},
                }
            ],
        )
    ]
    _, s_edge = compute_time_blindness(files_edge)
    assert s_edge["grade"] == GRADE_EDGE_AWARE

    # 5. Partial repo — must name unbounded files
    files_partial = [
        _file(
            "src/good.py", equations={"io": 2}, scarcity_bounds=[{"bound_kind": "timeout", "literal": "5", "line": 3}]
        ),
        _file("src/bad.py", equations={"io": 2}, raw_imports=["requests"]),
    ]
    _, s_partial = compute_time_blindness(files_partial)
    assert s_partial["grade"] == GRADE_PARTIAL
    assert s_partial["bounded_file_ratio"] == 0.5
    assert [u["path"] for u in s_partial["unbounded_files"]] == ["src/bad.py"]

    # 6. Bounded repo
    files_bounded = [
        _file("src/a.py", equations={"io": 2}, scarcity_bounds=[{"bound_kind": "timeout", "literal": "5", "line": 3}]),
        _file("src/b.py", equations={"branch": 1}),
    ]
    _, s_bounded = compute_time_blindness(files_bounded)
    assert s_bounded["grade"] == GRADE_BOUNDED
    assert s_bounded["bounded_file_ratio"] == 1.0
    assert s_bounded["unbounded_files"] == []


def test_attach_time_blindness_sets_file_fields_and_caveats():
    files = [
        _file("src/a.py", equations={"io": 1}, scarcity_bounds=[{"bound_kind": "timeout", "literal": "10", "line": 4}]),
        _file("src/b.py", equations={"io": 1}),
    ]
    summary = attach_time_blindness(files)
    assert files[0]["time_blindness_grade"] == GRADE_BOUNDED
    assert files[1]["time_blindness_grade"] == GRADE_BLIND
    assert summary["grade"] == GRADE_PARTIAL
    assert NOT_A_RISK_SCORE_CAVEAT in summary["caveats"]
    assert RUNTIME_DEFAULTS_CAVEAT in summary["caveats"]
    assert STATIC_BOUNDS_CAVEAT in summary["caveats"]
    assert len(RECOGNIZED_DEFAULT_DEADLINE_RUNTIMES) >= 20


def test_exposed_languages_whose_channels_did_not_run_are_named_12436():
    exposed = {"io": 2}
    files = [
        _file("src/A.scala", lang_id="scala", equations=exposed),
        _file("src/B.scala", lang_id="scala", equations=exposed),
        _file("src/Quiet.swift", lang_id="swift"),  # not exposed: nothing was missed
        _file("src/jvmTest/C.rb", lang_id="ruby", equations=exposed),  # a test does not count
        _file("src/d.c", lang_id="c", equations=exposed),
        _file("src/E.kt", lang_id="kotlin", equations=exposed),
        _file("src/F.cbl", lang_id="cobol", equations=exposed),  # its verbs come from the CICS facts
    ]
    _, summary = compute_time_blindness(files)
    assert summary["channels_not_run"] == {
        "c": {"exposed_files": 1, "channels": ["deadline_propagation"]},
        "scala": {"exposed_files": 2, "channels": ["deadline_propagation", "scarcity_bounds", "temporal_verbs"]},
    }
    assert CHANNELS_NOT_RUN_CAVEAT in summary["caveats"]

    _, covered = compute_time_blindness([_file("src/E.kt", lang_id="kotlin", equations=exposed)])
    assert covered["channels_not_run"] == {}
    assert CHANNELS_NOT_RUN_CAVEAT not in covered["caveats"]


def test_detect_recognized_runtimes_handles_tuple_and_prefix_imports():
    f = _file(
        "src/svc.py",
        raw_imports=[
            ("aiohttp.client", "ClientSession"),
            "okhttp3.OkHttpClient",
            "requests",  # NOT a default-deadline runtime
            "asyncio",  # NOT a default-deadline runtime
        ],
    )
    assert detect_file_recognized_runtimes(f) == ["aiohttp", "okhttp"]


# ------------------------------------------------------------------------------
# End-to-end GalaxyScope scan integration test
# ------------------------------------------------------------------------------


def test_e2e_galaxyscope_persists_time_blindness_to_db_and_audit_json(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("GITGALAXY_DISABLE_GIT_HISTORY", "1")
    monkeypatch.setenv("GALAXYSCOPE_MAX_WORKERS", "1")
    monkeypatch.setattr("gitgalaxy.core.clock_card.SHOW_TIME_BLINDNESS_GRADE", True)  # hidden by default (#11526)

    repo = tmp_path / "sample_repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "bounded_client.py").write_text(
        "import requests\n\n"
        "def fetch_ok(url: str, timeout: float = 5.0):\n"
        "    return requests.get(url, timeout=timeout)\n",
        encoding="utf-8",
    )
    (repo / "src" / "blind_client.py").write_text(
        "import requests\n\ndef fetch_forever(url: str):\n    return requests.get(url)\n",
        encoding="utf-8",
    )
    (repo / "src" / "pure.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a + b\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    monkeypatch.chdir(out_dir)

    from gitgalaxy.galaxyscope import Orchestrator
    from gitgalaxy.standards.config_resolver import resolve_config
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    resolved = resolve_config()
    cfg = {
        "LANGUAGE_DEFINITIONS": LANGUAGE_DEFINITIONS,
        "APERTURE_CONFIG": resolved.APERTURE_CONFIG,
        "PRIORITY_WHITELIST": resolved.PRIORITY_WHITELIST,
        "GUIDESTAR_CONFIG": resolved.GUIDESTAR_CONFIG,
        "WORKERS": 1,
    }
    orch = Orchestrator(str(repo), cfg)
    orch.execute_pipeline(output_file=str(out_dir / "galaxy.json"))

    # Check SQLite DB
    dbs = list(out_dir.glob("*.db"))
    assert len(dbs) == 1
    conn = sqlite3.connect(str(dbs[0]))
    try:
        repo_row = conn.execute("SELECT time_blindness_grade, time_blindness_summary FROM repo_data").fetchone()
        assert repo_row is not None
        assert repo_row[0] == GRADE_PARTIAL
        tb_summary = json.loads(repo_row[1])
        assert tb_summary["grade"] == GRADE_PARTIAL
        unbounded_paths = [u["path"] for u in tb_summary["unbounded_files"]]
        assert "src/blind_client.py" in unbounded_paths

        file_rows = dict(conn.execute("SELECT file_path, time_blindness_grade FROM file_data").fetchall())
        assert file_rows["src/bounded_client.py"] == GRADE_BOUNDED
        assert file_rows["src/blind_client.py"] == GRADE_BLIND
        assert file_rows["src/pure.py"] == GRADE_UNEXPOSED
    finally:
        conn.close()

    # Check Audit JSON
    audits = list(out_dir.glob("*_audit.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    tb_block = audit["2. Global Ecosystem Summary"]["Time-Blindness Grade"]
    assert tb_block["Grade"] == GRADE_PARTIAL
    assert tb_block["Exposed Files"] == 2
    assert tb_block["Bounded File Ratio"] == 0.5
    assert tb_block["Channels Not Run"] == {}
