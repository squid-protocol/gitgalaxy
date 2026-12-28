"""Tests for call-graph yield topology (#11522, Part of #11518)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from _timing import REDOS_LIMIT_S, assert_cpu_below

from gitgalaxy.core.yield_topology import (
    AMBIGUOUS_DISPATCH_CAVEAT,
    LOCK_SCOPE_CAVEAT,
    analyze_lock_scope,
    annotate_function_lock_scopes,
    attach_yield_topology,
    compute_yield_topology,
)
from gitgalaxy.galaxyscope import Orchestrator
from gitgalaxy.standards.config_resolver import resolve_config
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

# ---------------------------------------------------------------------------
# 1. Intra-function lock-scope extraction
# ---------------------------------------------------------------------------


def test_python_with_lock_scope_and_non_acquiring_init() -> None:
    init_code = "def __init__(self):\n    self._lock = threading.Lock()\n    self.connect()\n"
    init_res = analyze_lock_scope("python", init_code, ["connect"])
    assert init_res["confidence"] == "non_acquiring"
    assert init_res["locked_calls"] == []

    code = (
        "def update(self):\n"
        "    prepare()\n"
        "    with self._lock:\n"
        "        mutate_state()\n"
        "        time.sleep(1)\n"
        "    log_done()\n"
    )
    res = analyze_lock_scope("python", code, ["prepare", "mutate_state", "log_done"])
    assert res["confidence"] == "scoped"
    assert res["mechanism"] == "with_guard"
    assert res["locked_calls"] == ["mutate_state"]
    assert "sleep" in res["direct_hazards"]


def test_go_defer_unlock_scope() -> None:
    code = "func (s *Store) Save() {\n    validate()\n    s.mu.Lock()\n    defer s.mu.Unlock()\n    persist()\n}\n"
    res = analyze_lock_scope("go", code, ["validate", "persist"])
    assert res["confidence"] == "scoped"
    assert res["mechanism"] == "defer_unlock"
    assert res["locked_calls"] == ["persist"]


def test_java_synchronized_block_and_method() -> None:
    block_code = "void run() {\n    before();\n    synchronized (gate) {\n        inside();\n    }\n    after();\n}\n"
    res_block = analyze_lock_scope("java", block_code, ["before", "inside", "after"])
    assert res_block["confidence"] == "scoped"
    assert res_block["mechanism"] == "synchronized_block"
    assert res_block["locked_calls"] == ["inside"]

    method_code = "public synchronized void flush() {\n    writeAll();\n}\n"
    res_method = analyze_lock_scope("java", method_code, ["writeAll"])
    assert res_method["confidence"] == "scoped"
    assert res_method["mechanism"] == "synchronized_method"
    assert res_method["locked_calls"] == ["writeAll"]


def test_csharp_cpp_rust_scoped_guards() -> None:
    cs_code = "void Update() { pre(); lock (syncObj) { work(); } post(); }"
    assert analyze_lock_scope("csharp", cs_code, ["pre", "work", "post"])["locked_calls"] == ["work"]

    cpp_code = "void f() { pre(); { std::lock_guard<std::mutex> g(mu); critical(); } post(); }"
    res_cpp = analyze_lock_scope("cpp", cpp_code, ["pre", "critical", "post"])
    assert res_cpp["confidence"] == "scoped"
    assert res_cpp["mechanism"] == "raii_guard"
    assert res_cpp["locked_calls"] == ["critical"]

    rust_code = "fn f() { pre(); { let _g = mu.lock().unwrap(); critical(); } post(); }"
    res_rust = analyze_lock_scope("rust", rust_code, ["pre", "critical", "post"])
    assert res_rust["confidence"] == "scoped"
    assert res_rust["mechanism"] == "raii_guard"
    assert res_rust["locked_calls"] == ["critical"]


def test_paired_linear_vs_unresolved_branching_lock() -> None:
    linear_code = "void f() {\n    pre();\n    mu.lock();\n    critical();\n    mu.unlock();\n    post();\n}\n"
    res_lin = analyze_lock_scope("cpp", linear_code, ["pre", "critical", "post"])
    assert res_lin["confidence"] == "paired_linear"
    assert res_lin["locked_calls"] == ["critical"]

    branch_code = (
        "void f(bool ok) {\n"
        "    mu.lock();\n"
        "    if (!ok) { mu.unlock(); return; }\n"
        "    critical();\n"
        "    mu.unlock();\n"
        "}\n"
    )
    res_unres = analyze_lock_scope("cpp", branch_code, ["critical"])
    assert res_unres["confidence"] == "unresolved"
    assert res_unres["locked_calls"] is None


def test_annotate_function_lock_scopes_only_touches_sync_locks() -> None:
    src = "def a():\n    return 1\n\ndef b():\n    with lock:\n        work()\n"
    funcs = [
        {"name": "a", "start_idx": 0, "end_idx": 20, "hit_vector": {}, "calls_out_to": []},
        {
            "name": "b",
            "start_idx": 21,
            "end_idx": len(src),
            "hit_vector": {"sync_locks": 1},
            "calls_out_to": ["work"],
        },
    ]
    annotate_function_lock_scopes("python", src, funcs)
    assert "lock_scope_info" not in funcs[0]
    assert funcs[1]["lock_scope_info"]["confidence"] == "scoped"
    assert funcs[1]["lock_scope_info"]["locked_calls"] == ["work"]


# ---------------------------------------------------------------------------
# 2. Call-graph yield topology computations
# ---------------------------------------------------------------------------


def _mk_func(
    name: str,
    line: int,
    hv: dict[str, int] | None = None,
    lock_scope_info: dict[str, Any] | None = None,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "name": name,
        "start_line": line,
        "hit_vector": hv or {},
    }
    if lock_scope_info is not None:
        d["lock_scope_info"] = lock_scope_info
    return d


def _mk_edge(
    src_path: str,
    src_name: str,
    src_line: int,
    dst_path: str | None,
    dst_name: str | None,
    dst_line: int | None,
    callee: str,
    resolution: str = "scoped",
) -> dict[str, Any]:
    return {
        "src_path": src_path,
        "src_name": src_name,
        "src_line": src_line,
        "dst_path": dst_path,
        "dst_name": dst_name,
        "dst_line": dst_line,
        "dst_kind": "function" if dst_name else None,
        "callee": callee,
        "resolution": resolution,
    }


def test_yield_topology_all_four_computations_and_caveats() -> None:
    # Graph:
    #   entry -> mid -> leaf_await (concurrency=1)    [interruptible chain of depth 2]
    #   holder (sync_locks=1, scoped locked_calls=["mid_cs"]) -> mid_cs -> net_io (io=1)
    #   holder -> outside_lock (NOT in locked_calls)  [should NOT be in_critical_section]
    #   unres_holder (sync_locks=1, unresolved) -> unres_callee [conservatively in_critical_section]
    #   yf_root -> yf_leaf                            [clean yield-free region of size 2]
    #   yf_ambig -> (ambiguous call)                  [ambiguous yield-free region]
    parsed_files = [
        {
            "path": "app.py",
            "functions": [
                _mk_func("entry", 1),
                _mk_func("mid", 10),
                _mk_func("leaf_await", 20, {"concurrency": 1}),
                _mk_func(
                    "holder",
                    30,
                    {"sync_locks": 1},
                    {
                        "confidence": "scoped",
                        "mechanism": "with_guard",
                        "locked_calls": ["mid_cs"],
                        "direct_hazards": [],
                    },
                ),
                _mk_func("mid_cs", 40),
                _mk_func("net_io", 50, {"io": 1}),
                _mk_func("outside_lock", 60),
                _mk_func("unres_holder", 70, {"sync_locks": 1}),  # no lock_scope_info -> unresolved
                _mk_func("unres_callee", 80, {"thread_sleeps": 1}),
                _mk_func("yf_root", 90),
                _mk_func("yf_leaf", 100),
                _mk_func("yf_ambig", 110),
            ],
        }
    ]
    fcall_sites = [
        _mk_edge("app.py", "entry", 1, "app.py", "mid", 10, "mid"),
        _mk_edge("app.py", "mid", 10, "app.py", "leaf_await", 20, "leaf_await"),
        _mk_edge("app.py", "holder", 30, "app.py", "mid_cs", 40, "mid_cs"),
        _mk_edge("app.py", "mid_cs", 40, "app.py", "net_io", 50, "net_io"),
        _mk_edge("app.py", "holder", 30, "app.py", "outside_lock", 60, "outside_lock"),
        _mk_edge("app.py", "unres_holder", 70, "app.py", "unres_callee", 80, "unres_callee"),
        _mk_edge("app.py", "yf_root", 90, "app.py", "yf_leaf", 100, "yf_leaf"),
        _mk_edge("app.py", "yf_ambig", 110, None, None, None, "dyn_dispatch", resolution="ambiguous"),
    ]

    flags, summary = compute_yield_topology(parsed_files, fcall_sites)
    counts = summary["counts"]

    # 1. Surrender sites: leaf_await, holder, net_io, unres_holder, unres_callee
    assert counts["surrender_site_functions"] == 5

    # 2. Interruptible reach: entry, mid, leaf_await, holder, mid_cs, net_io, unres_holder, unres_callee
    assert flags[("app.py", "entry", 1)]["is_interruptible"] is True
    assert flags[("app.py", "mid", 10)]["is_interruptible"] is True
    assert flags[("app.py", "leaf_await", 20)]["is_interruptible"] is True
    assert flags[("app.py", "yf_root", 90)]["is_interruptible"] is False
    assert flags[("app.py", "yf_leaf", 100)]["is_interruptible"] is False
    assert flags[("app.py", "outside_lock", 60)]["is_interruptible"] is False

    # Deepest interruptible subtree: entry (depth 2 -> leaf_await) and holder (depth 2 -> net_io)
    deepest_by_name = {e["name"]: e for e in summary["deepest_interruptible_subtrees"]}
    assert deepest_by_name["entry"]["depth"] == 2
    assert deepest_by_name["entry"]["anchor_site"]["name"] == "leaf_await"

    # 3. Critical-section reach: mid_cs & net_io (scoped), unres_callee (unresolved), NOT outside_lock
    assert flags[("app.py", "mid_cs", 40)]["in_critical_section"] is True
    assert flags[("app.py", "net_io", 50)]["in_critical_section"] is True
    assert flags[("app.py", "outside_lock", 60)]["in_critical_section"] is False
    assert flags[("app.py", "unres_callee", 80)]["in_critical_section"] is True
    assert flags[("app.py", "holder", 30)]["in_critical_section"] is False
    assert counts["in_critical_section_scoped"] == 2
    assert counts["in_critical_section_unresolved_only"] == 1

    # Widest critical-section reach: holder reaches 2 functions (mid_cs, net_io)
    widest = summary["widest_critical_section_reaches"]
    assert widest[0]["anchor_site"]["name"] == "holder"
    assert widest[0]["reach_count"] == 2
    assert widest[0]["confidence"] == "scoped"

    # Hazards: holder -> net_io (scoped, hop 2, network_io) and unres_holder -> unres_callee (unresolved, hop 1, sleep)
    hazards = summary["critical_section_hazards"]
    assert any(
        h["lock_holder"]["name"] == "holder"
        and h["target"]["name"] == "net_io"
        and "network_io" in h["hazard_kinds"]
        and h["hop_depth"] == 2
        and h["confidence"] == "scoped"
        for h in hazards
    )
    assert any(
        h["lock_holder"]["name"] == "unres_holder"
        and h["target"]["name"] == "unres_callee"
        and "sleep" in h["hazard_kinds"]
        and h["confidence"] == "unresolved"
        for h in hazards
    )

    # 4. Yield-free regions: yf_root (clean, size 2), outside_lock (clean, size 1), yf_ambig (ambiguous, size 1)
    yf_by_name = {r["root_site"]["name"]: r for r in summary["largest_yield_free_regions"]}
    assert yf_by_name["yf_root"]["subtree_size"] == 2
    assert yf_by_name["yf_root"]["dispatch_status"] == "clean"
    assert yf_by_name["yf_ambig"]["dispatch_status"] == "ambiguous"
    assert yf_by_name["yf_ambig"]["ambiguous_call_sites"] == 1
    assert counts["yield_free_clean_regions"] == 2
    assert counts["yield_free_ambiguous_regions"] == 1

    # Caveats carried explicitly
    assert LOCK_SCOPE_CAVEAT in summary["caveats"]
    assert AMBIGUOUS_DISPATCH_CAVEAT in summary["caveats"]


def test_cycles_and_work_budget_exhaustion() -> None:
    # Cycle: a -> b -> a, b -> c (surrender)
    parsed_files = [
        {
            "path": "cyc.py",
            "functions": [
                _mk_func("a", 1),
                _mk_func("b", 10),
                _mk_func("c", 20, {"thread_sleeps": 1}),
                _mk_func("lh", 30, {"sync_locks": 1}),
            ],
        }
    ]
    fcall_sites = [
        _mk_edge("cyc.py", "a", 1, "cyc.py", "b", 10, "b"),
        _mk_edge("cyc.py", "b", 10, "cyc.py", "a", 1, "a"),
        _mk_edge("cyc.py", "b", 10, "cyc.py", "c", 20, "c"),
        _mk_edge("cyc.py", "lh", 30, "cyc.py", "a", 1, "a"),
    ]
    # Tiny work budget forces budget_exhausted=True on per-anchor BFS while O(V+E) flags still complete.
    summary = attach_yield_topology(parsed_files, fcall_sites, work_budget=1)
    assert summary["counts"]["work_budget_exhausted"] is True
    funcs_by_name = {fn["name"]: fn for fn in parsed_files[0]["functions"]}
    assert funcs_by_name["a"]["is_interruptible"] is True
    assert funcs_by_name["b"]["is_interruptible"] is True
    assert funcs_by_name["a"]["in_critical_section"] is True
    assert funcs_by_name["c"]["in_critical_section"] is True


# ---------------------------------------------------------------------------
# 3. End-to-end Orchestrator + SQLite DB + AuditRecorder integration
# ---------------------------------------------------------------------------


def test_end_to_end_scan_persists_yield_topology_db_and_audit(tmp_path: Path, monkeypatch: Any) -> None:
    repo = tmp_path / "mini_repo"
    repo.mkdir()
    (repo / "service.py").write_text(
        "import threading\n"
        "import time\n\n"
        "lock = threading.Lock()\n\n"
        "def slow_step():\n"
        "    time.sleep(0.5)\n\n"
        "def helper():\n"
        "    slow_step()\n\n"
        "def guarded_action():\n"
        "    with lock:\n"
        "        helper()\n\n"
        "def pure_math(x):\n"
        "    return x * 2\n",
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
    orch = Orchestrator(str(repo), cfg)
    orch.execute_pipeline(output_file=str(out_dir / "galaxy.json"))

    db_files = list(out_dir.glob("*_master.db"))
    assert db_files, "Expected master DB to be created by full scan"
    db_path = db_files[0]

    # Check SQLite function_data + repo_data
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = {
            r["func_name"]: dict(r)
            for r in conn.execute(
                "SELECT func_name, is_interruptible, in_critical_section, lock_scope_info FROM function_data"
            )
        }
        assert rows["guarded_action"]["is_interruptible"] == 1
        assert rows["guarded_action"]["in_critical_section"] == 0
        assert json.loads(rows["guarded_action"]["lock_scope_info"])["confidence"] == "scoped"
        assert rows["helper"]["in_critical_section"] == 1
        assert rows["helper"]["is_interruptible"] == 1
        assert rows["slow_step"]["in_critical_section"] == 1
        assert rows["pure_math"]["is_interruptible"] == 0
        assert rows["pure_math"]["in_critical_section"] == 0

        yt_raw = conn.execute("SELECT yield_topology_summary FROM repo_data").fetchone()[0]
        assert yt_raw is not None
        yt = json.loads(yt_raw)
        assert yt["counts"]["in_critical_section_functions"] >= 2
        assert any(
            h["lock_holder"]["name"] == "guarded_action"
            and h["target"]["name"] == "slow_step"
            and "sleep" in h["hazard_kinds"]
            for h in yt["critical_section_hazards"]
        )
    finally:
        conn.close()

    # Check AuditRecorder output
    audit_files = list(out_dir.glob("*_audit.json"))
    assert audit_files, "Expected audit JSON to be created by full scan"
    audit = json.loads(audit_files[0].read_text(encoding="utf-8"))
    summary_block = audit["2. Global Ecosystem Summary"]
    assert "Yield Topology" in summary_block
    assert summary_block["Yield Topology"]["Counts"]["in_critical_section_functions"] >= 2
    assert len(summary_block["Yield Topology"]["Caveats"]) >= 2


@pytest.mark.parametrize(
    ("lang", "hostile"),
    [
        ("csharp", "c" + "{lock(l" * 20000 + "{"),
        ("go", "L." * 40000),
        ("java", "h" + "(synchronized(y" * 14000),
        ("java", "synchronized\x00" * 15000),
        ("python", "with\t" + "\t" * 55000),
        ("rust", "_lock(let\tl=" * 15000 + "_lock("),
    ],
    ids=["cs_lock", "go_lock", "java_sync_block", "java_sync_method", "py_with", "rust_guard"],
)
def test_lock_scope_patterns_are_linear_on_recheck_attack_strings(lang: str, hostile: str) -> None:
    """The attack strings recheck found for the first, quadratic versions of these patterns."""
    assert_cpu_below(lambda: analyze_lock_scope(lang, hostile, []), REDOS_LIMIT_S, what=f"{lang} lock scope")
