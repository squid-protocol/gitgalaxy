"""Tests for call-graph yield topology (#11522, Part of #11518)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from _timing import REDOS_LIMIT_S, assert_cpu_below

from gitgalaxy.core.state_rehydrator import StateRehydrator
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


# ---------------------------------------------------------------------------
# 1b. Guarded-block spellings (#12324): every spelling is scoped or fails safe, never non_acquiring
# ---------------------------------------------------------------------------

_SLEEP = ["Sleep", "Get", "get"]


@pytest.mark.parametrize(
    ("lang", "code", "mechanism"),
    [
        ("csharp", "void F()\n{\n  lock (_gate)\n  {\n    Thread.Sleep(5);\n  }\n}", "lock_block"),
        ("csharp", "void F()\n{\n  lock (_gate) Thread.Sleep(5);\n}", "lock_block"),
        ("csharp", "void F()\n{\n  lock (_gate)\n    Thread.Sleep(5);\n}", "lock_block"),
        ("csharp", "void F()\n{\n  lock (Get(1)) {\n    Thread.Sleep(5);\n  }\n}", "lock_block"),
        ("java", "void f() {\n  synchronized (g)\n  {\n    Thread.sleep(5);\n  }\n}", "synchronized_block"),
        ("kotlin", "fun f() {\n  synchronized(g)\n  {\n    Thread.sleep(5)\n  }\n}", "synchronized_block"),
        ("java", "void f() {\n  synchronized (get()) {\n    Thread.sleep(5);\n  }\n}", "synchronized_block"),
        ("scala", "def f(): Unit = {\n  g.synchronized {\n    Thread.sleep(5)\n  }\n}", "synchronized_block"),
        ("kotlin", "fun f() {\n  g.withLock {\n    Thread.sleep(5)\n  }\n}", "lock_lambda"),
        ("kotlin", "fun f() {\n  rw.read {\n    Thread.sleep(5)\n  }\n}", "lock_lambda"),
        ("csharp", "void F() { lock (g) if (x) { a(); } else { Thread.Sleep(5); } }", "lock_block"),
        ("csharp", "void F() { lock (g) try { a(); } finally { Thread.Sleep(5); } }", "lock_block"),
        ("java", "synchronized void f() { Thread.sleep(5); synchronized (b) { a(); } }", "synchronized_method"),
        ("python", "def f():\n    with self._lock: time.sleep(5)", "with_guard"),
        (
            "python",
            "def f():\n    with (\n        self.get_lock(k),\n        b,\n    ):\n        time.sleep(5)",
            "with_guard",
        ),
    ],
    ids=[
        "cs_next_line_brace",
        "cs_braceless",
        "cs_braceless_next_line",
        "cs_nested_parens",
        "java_next_line_brace",
        "kotlin_next_line_brace",
        "java_nested_parens",
        "scala_dot_synchronized",
        "kotlin_withlock",
        "kotlin_rw_read",
        "cs_braceless_else",
        "cs_braceless_finally",
        "java_sync_method_inner_block",
        "py_one_line",
        "py_multiline_nested",
    ],
)
def test_guarded_block_spellings_are_scoped_with_hazard(lang: str, code: str, mechanism: str) -> None:
    res = analyze_lock_scope(lang, code, ["Sleep"])
    assert res["confidence"] == "scoped"
    assert res["mechanism"] == mechanism
    assert res["direct_hazards"] == ["sleep"]


def test_guarded_region_excludes_code_outside_the_lock() -> None:
    code = "void F()\n{\n  before();\n  lock (_gate)\n  {\n    inside();\n  }\n  after();\n}"
    res = analyze_lock_scope("csharp", code, ["before", "inside", "after"])
    assert res["locked_calls"] == ["inside"]
    braceless = "void F()\n{\n  before();\n  lock (_gate) inside();\n  after();\n}"
    assert analyze_lock_scope("csharp", braceless, ["before", "inside", "after"])["locked_calls"] == ["inside"]


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        ("csharp", "void F() { lock (a(b) { work(); } }"),  # unbalanced guard expression
        ("csharp", "void F() { lock (g) work()"),  # embedded statement never terminated
        ("java", "void f() { synchronized (g { work(); } }"),
        ("scala", "def f() = { g.synchronized(work()); other() }"),  # by-name argument, no block
        ("java", "void f() { synchronized (b) { a(); } l.lock(); work(); l.unlock(); }"),  # second, explicit lock
        ("python", "def f():\n    with (self._lock\n        work()"),  # header never closed
    ],
    ids=["cs_unbalanced", "cs_unterminated", "java_unbalanced", "scala_by_name", "java_second_lock", "py_unclosed"],
)
def test_unscopable_lock_keyword_fails_safe_to_unresolved(lang: str, code: str) -> None:
    res = analyze_lock_scope(lang, code, ["work"])
    assert res["confidence"] == "unresolved"
    assert res["locked_calls"] is None


def test_one_unscopable_lock_makes_the_whole_function_unresolved() -> None:
    code = "void F() { lock (a) { x(); } lock (b( { y(); } }"
    assert analyze_lock_scope("csharp", code, ["x", "y"])["confidence"] == "unresolved"


def test_synchronized_modifier_alone_is_not_unresolved() -> None:
    code = "public synchronized void flush()\n{\n    writeAll();\n}\n"
    res = analyze_lock_scope("java", code, ["writeAll"])
    assert res["confidence"] == "scoped"
    assert res["mechanism"] == "synchronized_method"


@pytest.mark.parametrize(
    ("lang", "code", "confidence"),
    [
        ("python", "def f():\n    with a, \\\n         self._lock:\n        time.sleep(1)", "scoped"),
        (
            "python",
            "def f():\n    with (\n        self._lock,\n        other,\n    ):\n        time.sleep(1)",
            "scoped",
        ),
        ("python", "def f():\n    async with self.sem:\n        await asyncio.sleep(1)", "scoped"),
        ("python", "def f():\n    with self._cond:\n        time.sleep(1)", "scoped"),
        ("cpp", "void f(){ absl::MutexLock l(&mu); sleep(1); }", "scoped"),
        (
            "csharp",
            "async Task F(){ await _sem.WaitAsync(); try { Thread.Sleep(1);} finally { _sem.Release(); } }",
            "unresolved",
        ),
        ("c", "void f(){ spin_lock(&l); msleep(1); spin_unlock(&l); }", "paired_linear"),
        ("c", "void f(){ mutex_lock(&m); msleep(1); mutex_unlock(&m); }", "paired_linear"),
        ("c", "void f(){ g_mutex_lock(&m); sleep(1); g_mutex_unlock(&m); }", "paired_linear"),
        ("swift", "func f(){ objc_sync_enter(o); sleep(1); objc_sync_exit(o) }", "paired_linear"),
        ("php", "function f(){ $m->lock(); sleep(1); $m->unlock(); }", "paired_linear"),
        ("lua", "function f() mutex:lock() sleep(1) mutex:unlock() end", "paired_linear"),
        ("objective-c", "- (void)f { @synchronized(self)\n{ sleep(1); } }", "unresolved"),
        ("ruby", "def f\n  @m.synchronize do\n    sleep 1\n  end\nend", "unresolved"),
        ("swift", "func f(){ lock.withLock { sleep(1) } }", "unresolved"),
        ("swift", "func f(){ q.sync { sleep(1) } }", "unresolved"),
        ("dart", "Future f() async { await lock.synchronized(() async { sleep(1); }); }", "unresolved"),
        ("perl", "sub f { lock($x); sleep 1; }", "unresolved"),
    ],
    ids=lambda v: v if isinstance(v, str) and len(v) < 14 else None,
)
def test_lock_spellings_across_languages_never_non_acquiring(lang: str, code: str, confidence: str) -> None:
    """Sweep for #12324: a construct that takes a lock is scoped, paired or unresolved, not a declaration."""
    res = analyze_lock_scope(lang, code, ["sleep"])
    assert res["confidence"] == confidence, res
    if "sleep(" in code.lower():
        assert "sleep" in res["direct_hazards"]


def test_lock_declaration_alone_stays_non_acquiring() -> None:
    assert analyze_lock_scope("zig", "pub inline fn lock(_: @This()) void {}", [])["confidence"] == "non_acquiring"
    timer = "def f():\n    with seconds_timer():\n        time.sleep(1)"
    assert analyze_lock_scope("python", timer, [])["confidence"] == "non_acquiring"
    assert analyze_lock_scope("python", "def __init__(self):\n    self._lock = threading.Lock()", [])["confidence"] == (
        "non_acquiring"
    )
    assert analyze_lock_scope("csharp", "void F() { private readonly object _gate = new(); }", [])["confidence"] == (
        "non_acquiring"
    )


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
        ("python", "a\nwith(\n" * 16000),
        ("python", "with\t\\\n" * 20000),
    ],
    ids=["cs_lock", "go_lock", "java_sync_block", "java_sync_method", "py_with", "rust_guard", "py_paren", "py_slash"],
)
def test_lock_scope_patterns_are_linear_on_recheck_attack_strings(lang: str, hostile: str) -> None:
    """The attack strings recheck found for the first, quadratic versions of these patterns."""
    assert_cpu_below(lambda: analyze_lock_scope(lang, hostile, []), REDOS_LIMIT_S, what=f"{lang} lock scope")


# ---------------------------------------------------------------------------
# 4. Blocking sleep vs timer arming & nested closures across languages (#12434)
# ---------------------------------------------------------------------------


def _rules(lang: str) -> dict[str, Any]:
    return LANGUAGE_DEFINITIONS[lang]["rules"]


@pytest.mark.parametrize(
    ("code", "expect_sleep"),
    [
        # Real blocking sleeps / timer-channel receives under lock -> MUST report sleep
        ("func f() { mu.Lock(); defer mu.Unlock(); time.Sleep(time.Second) }", True),
        ("func f() { mu.Lock(); defer mu.Unlock(); <-time.After(time.Second) }", True),
        ("func f() { mu.Lock(); defer mu.Unlock(); select { case <-time.After(d): } }", True),
        ("func f() { mu.Lock(); defer mu.Unlock(); <-time.Tick(time.Second) }", True),
        ("func f() { mu.Lock(); defer mu.Unlock(); t := time.NewTimer(d); <-t.C }", True),
        ("func f() { mu.Lock(); defer mu.Unlock(); ch := time.After(d); <-ch }", True),
        # Immediately-invoked synchronous closure under lock -> MUST report sleep
        ("func f() { mu.Lock(); defer mu.Unlock(); func() { time.Sleep(d) }() }", True),
        # Timer constructors / arming only -> NO sleep hazard
        ("func f() { mu.Lock(); defer mu.Unlock(); o.dtmr = time.AfterFunc(d, o.deleteNotActive) }", False),
        ("func f() { mu.Lock(); defer mu.Unlock(); t := time.NewTimer(d); s.tmr = t }", False),
        ("func f() { mu.Lock(); defer mu.Unlock(); t := time.NewTicker(d); s.tkr = t }", False),
        ("func f() { mu.Lock(); defer mu.Unlock(); s.timer.Reset(d) }", False),
        # Spawned goroutine body -> NO sleep hazard
        (
            (
                "func Register() {\n"
                "    lifecycleMu.Lock()\n"
                "    defer lifecycleMu.Unlock()\n"
                "    go func(done <-chan struct{}) {\n"
                "        ticker := time.NewTicker(TickInterval)\n"
                "        defer ticker.Stop()\n"
                "        for { select { case <-ticker.C: case <-done: return } }\n"
                "    }(done)\n"
                "}\n"
            ),
            False,
        ),
        # Passed closure to startGoRoutine -> NO sleep hazard
        (
            (
                "func (dr *DirAccResolver) Start(s *Server) {\n"
                "    dr.Lock()\n"
                "    defer dr.Unlock()\n"
                "    s.startGoRoutine(func() {\n"
                "        ticker := time.NewTicker(dr.syncInterval)\n"
                "        select { case <-ticker.C: }\n"
                "    })\n"
                "}\n"
            ),
            False,
        ),
        # Stored callback with its own `defer s.mu.Unlock()`, outer lock unlocked before `<-time.After` (fetch pattern)
        (
            (
                "func (s *Server) fetch(timeout time.Duration) {\n"
                "    s.mu.Lock()\n"
                "    if s.sys == nil {\n"
                "        s.mu.Unlock()\n"
                "        return\n"
                "    }\n"
                "    replies[subj] = func(msg []byte) {\n"
                "        s.mu.Lock()\n"
                "        defer s.mu.Unlock()\n"
                "    }\n"
                "    s.mu.Unlock()\n"
                "    select {\n"
                "    case <-time.After(timeout):\n"
                "    }\n"
                "    s.mu.Lock()\n"
                "    delete(replies, subj)\n"
                "    s.mu.Unlock()\n"
                "}\n"
            ),
            False,
        ),
        # Deferred cleanup closure with its own `defer s.mu.Unlock()` after outer unlock (sysRequest pattern)
        (
            (
                "func sysRequest(s *Server) {\n"
                "    s.mu.Lock()\n"
                "    s.mu.Unlock()\n"
                "    defer func() {\n"
                "        s.mu.Lock()\n"
                "        defer s.mu.Unlock()\n"
                "    }()\n"
                "    ttl := time.NewTimer(2 * time.Second)\n"
                "    select { case <-ttl.C: }\n"
                "}\n"
            ),
            False,
        ),
    ],
    ids=[
        "go_time_sleep",
        "go_recv_time_after",
        "go_select_time_after",
        "go_recv_time_tick",
        "go_recv_timer_c",
        "go_recv_assigned_after",
        "go_sync_iife_sleep",
        "go_afterfunc_arm",
        "go_newtimer_arm",
        "go_newticker_arm",
        "go_timer_reset",
        "go_goroutine_ticker",
        "go_callback_startgoroutine",
        "go_stored_cb_defer_unlock_fetch",
        "go_defer_func_cleanup_sysrequest",
    ],
)
def test_go_blocking_sleep_vs_timer_arming_and_closures(code: str, expect_sleep: bool) -> None:
    res = analyze_lock_scope("go", code, [], rules=_rules("go"))
    assert ("sleep" in res["direct_hazards"]) is expect_sleep, res


def test_go_thread_sleeps_signal_rule_is_unchanged() -> None:
    """Acceptance criterion (#12434): the `thread_sleeps` signal rule itself must remain unchanged."""
    go_pat = _rules("go")["thread_sleeps"]
    for snippet in ("time.AfterFunc(d, fn)", "time.NewTimer(d)", "time.NewTicker(d)", "time.After(d)", "time.Tick(d)"):
        assert go_pat.search(snippet) is not None


@pytest.mark.parametrize(
    ("lang", "code", "expect_sleep"),
    [
        # Python
        ("python", "def f(self):\n    with self._lock:\n        threading.Timer(5.0, cb).start()\n", False),
        ("python", "def f(self):\n    with self._lock:\n        loop.call_later(5, cb)\n", False),
        ("python", "def f(self):\n    with self._lock:\n        sched.enter(5, 1, cb)\n", False),
        (
            "python",
            "def f(self):\n    with self._lock:\n        def cb():\n            time.sleep(1)\n        self._cbs.append(cb)\n",
            False,
        ),
        ("python", "def f(self):\n    with self._lock:\n        self._cb = lambda: time.sleep(1)\n", False),
        ("python", "def f(self):\n    with self._lock:\n        time.sleep(1)\n", True),
        ("python", "def f(self):\n    with self._lock:\n        ev.wait(timeout=5)\n", True),
        # Java
        ("java", "void f() { synchronized (g) { exec.schedule(task, 5, TimeUnit.SECONDS); } }", False),
        ("java", "void f() { synchronized (g) { exec.scheduleAtFixedRate(task, 0, 5, TimeUnit.SECONDS); } }", False),
        ("java", "void f() { synchronized (g) { exec.submit(() -> { Thread.sleep(100); }); } }", False),
        ("java", "void f() { synchronized (g) { exec.submit(() -> Thread.sleep(100)); } }", False),
        (
            "java",
            "void f() { synchronized (g) { new Thread(new Runnable() { public void run() { Thread.sleep(100); } }).start(); } }",
            False,
        ),
        ("java", "void f() { synchronized (g) { Thread.sleep(100); } }", True),
        ("java", "void f() { synchronized (g) { latch.await(5, TimeUnit.SECONDS); } }", True),
        # Kotlin
        ("kotlin", "fun f() { g.withLock { scheduler.schedule(task, 5, TimeUnit.SECONDS) } }", False),
        ("kotlin", 'fun f() { g.withLock { fixedRateTimer("t", period = 1000) { work() } } }', False),
        ("kotlin", "fun f() { g.withLock { launch { delay(100) } } }", False),
        ("kotlin", "fun f() { g.withLock { delay(100) } }", True),
        # Scala
        ("scala", "def f() = { g.synchronized { scheduler.scheduleOnce(5, task) } }", False),
        ("scala", "def f() = { g.synchronized { Future { Thread.sleep(100) } } }", False),
        ("scala", "def f() = { g.synchronized { Thread.sleep(100) } }", True),
        # Groovy
        ("groovy", "void f() { synchronized (g) { timer.runAfter(1000) { work() } } }", False),
        ("groovy", "void f() { synchronized (g) { Thread.sleep(100) } }", True),
        # C#
        ("csharp", "void F() { lock (g) { _t = new Timer(cb, null, 1000, 1000); } }", False),
        ("csharp", "void F() { lock (g) { _t = new PeriodicTimer(TimeSpan.FromSeconds(1)); } }", False),
        ("csharp", "void F() { lock (g) { Task.Run(() => { Thread.Sleep(100); }); } }", False),
        ("csharp", "void F() { lock (g) { Task.Run(() => Thread.Sleep(100)); } }", False),
        ("csharp", "void F() { lock (g) { Thread.Sleep(100); } }", True),
        # JavaScript & TypeScript
        ("javascript", "async function f() { await mu.runExclusive(async () => { setTimeout(cb, 1000); }); }", False),
        (
            "javascript",
            "async function f() { await mu.runExclusive(async () => { setTimeout(() => sleep(100), 50); }); }",
            False,
        ),
        (
            "javascript",
            "async function f() { await mu.runExclusive(async () => { Atomics.waitAsync(ia, 0, 0, 100); }); }",
            False,
        ),
        (
            "javascript",
            "async function f() { await mu.runExclusive(async () => { Atomics.wait(ia, 0, 0, 100); }); }",
            True,
        ),
        ("typescript", "async function f() { await mu.runExclusive(async () => { setInterval(cb, 1000); }); }", False),
        ("typescript", "async function f() { await mu.runExclusive(async () => { rxjs.timer(1000); }); }", False),
        ("typescript", "async function f() { await mu.runExclusive(async () => { await sleep(100); }); }", True),
        # C & C++
        (
            "c",
            "void f() { pthread_mutex_lock(&m); timer_settime(tid, 0, &its, NULL); pthread_mutex_unlock(&m); }",
            False,
        ),
        ("c", "void f() { pthread_mutex_lock(&m); alarm(5); pthread_mutex_unlock(&m); }", False),
        ("c", "void f() { pthread_mutex_lock(&m); uv_timer_start(&t, cb, 100, 0); pthread_mutex_unlock(&m); }", False),
        ("c", "void f() { pthread_mutex_lock(&m); usleep(100); pthread_mutex_unlock(&m); }", True),
        ("cpp", "void f() { std::lock_guard<std::mutex> g(mu); timer.expires_after(std::chrono::seconds(1)); }", False),
        ("cpp", "void f() { std::lock_guard<std::mutex> g(mu); QTimer::singleShot(100, this, SLOT(go())); }", False),
        (
            "cpp",
            "void f() { std::lock_guard<std::mutex> g(mu); std::thread([&]() { std::this_thread::sleep_for(d); }).detach(); }",
            False,
        ),
        ("cpp", "void f() { std::lock_guard<std::mutex> g(mu); std::this_thread::sleep_for(d); }", True),
        # Rust
        ("rust", "fn f() { let _g = mu.lock().unwrap(); let mut iv = tokio::time::interval(dur); }", False),
        (
            "rust",
            "fn f() { let _g = mu.lock().unwrap(); std::thread::spawn(move || { std::thread::sleep(dur); }); }",
            False,
        ),
        (
            "rust",
            "fn f() { let _g = mu.lock().unwrap(); tokio::spawn(async move { tokio::time::sleep(dur).await; }); }",
            False,
        ),
        ("rust", "fn f() { let _g = mu.lock().unwrap(); std::thread::sleep(dur); }", True),
    ],
)
def test_cross_language_schedule_later_and_closures_not_sleep_hazard(lang: str, code: str, expect_sleep: bool) -> None:
    res = analyze_lock_scope(lang, code, [], rules=_rules(lang))
    assert ("sleep" in res["direct_hazards"]) is expect_sleep, (lang, code, res)


@pytest.mark.parametrize(
    ("lang", "code", "expect_sleep"),
    [
        ("cobol", "EXEC CICS START TRANSID('TRN1') INTERVAL(000100) END-EXEC.", False),
        ("cobol", "EXEC CICS POST INTERVAL(000100) SET(PTR) END-EXEC.", False),
        ("cobol", "EXEC CICS DELAY INTERVAL(000100) END-EXEC.", True),
        ("cobol", "CALL 'CEE3DLY' USING SECS FC.", True),
        ("pli", "EXEC CICS START TRANSID('TRN1') AFTER(10);", False),
        ("pli", "EXEC CICS POST INTERVAL(10);", False),
        ("pli", "DELAY(100);", True),
        ("pli", "EXEC CICS DELAY INTERVAL(10);", True),
        ("hlasm", "         STIMER REAL,EXITRTN,BINTVL=INT\n", False),
        ("hlasm", "         STIMERM SET,ID=MYID,BINTVL=INT\n", False),
        ("hlasm", "         STIMER WAIT,BINTVL=INT\n", True),
    ],
)
def test_mainframe_schedule_later_vs_blocking_delay(lang: str, code: str, expect_sleep: bool) -> None:
    from gitgalaxy.core.yield_topology import _has_blocking_sleep

    assert _has_blocking_sleep(lang, code, rules=_rules(lang)) is expect_sleep


def test_indirect_sleep_hazard_excludes_timer_arming_callee() -> None:
    """A callee with `thread_sleeps > 0` that only arms a timer must not create an indirect sleep hazard."""
    src = (
        "func holder() {\n"
        "    mu.Lock()\n"
        "    defer mu.Unlock()\n"
        "    armTimer()\n"
        "    doSleep()\n"
        "}\n"
        "func armTimer() {\n"
        "    t = time.AfterFunc(d, cb)\n"
        "}\n"
        "func doSleep() {\n"
        "    time.Sleep(d)\n"
        "}\n"
    )
    i_arm = src.index("func armTimer")
    i_slp = src.index("func doSleep")
    funcs = [
        {
            "name": "holder",
            "start_line": 1,
            "start_idx": 0,
            "end_idx": i_arm,
            "hit_vector": {"sync_locks": 1},
            "calls_out_to": ["armTimer", "doSleep"],
        },
        {
            "name": "armTimer",
            "start_line": 7,
            "start_idx": i_arm,
            "end_idx": i_slp,
            "hit_vector": {"thread_sleeps": 1},
            "calls_out_to": [],
        },
        {
            "name": "doSleep",
            "start_line": 10,
            "start_idx": i_slp,
            "end_idx": len(src),
            "hit_vector": {"thread_sleeps": 1},
            "calls_out_to": [],
        },
    ]
    annotate_function_lock_scopes("go", src, funcs, rules=_rules("go"))
    assert funcs[1]["has_blocking_sleep"] is False
    assert funcs[2]["has_blocking_sleep"] is True

    parsed_files = [{"path": "srv.go", "lang_id": "go", "functions": funcs}]
    fcall_sites = [
        _mk_edge("srv.go", "holder", 1, "srv.go", "armTimer", 7, "armTimer"),
        _mk_edge("srv.go", "holder", 1, "srv.go", "doSleep", 10, "doSleep"),
    ]
    _flags, summary = compute_yield_topology(parsed_files, fcall_sites)
    sleep_targets = {h["target"]["name"] for h in summary["critical_section_hazards"] if "sleep" in h["hazard_kinds"]}
    assert sleep_targets == {"doSleep"}
    assert summary["counts"]["surrender_by_kind"]["thread_sleeps"] == 1


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        # Not closures at all: a boolean `||`, an or-pattern, `switch` arms.
        ("rust", "fn f() { let _g = mu.lock().unwrap(); if a || b { std::thread::sleep(d); } }"),
        ("rust", "fn f() { let _g = mu.lock().unwrap(); match x { A | B | C => { std::thread::sleep(d); } _ => {} } }"),
        ("java", "void f() { synchronized (g) { switch (k) { case A -> { Thread.sleep(10); } default -> {} } } }"),
        ("csharp", "void F() { lock (g) { var r = k switch { 1 => Slow(Thread.Sleep(10)), _ => 0 }; } }"),
        # Callbacks the callee runs before it returns, so under the lock.
        ("rust", "fn f() { let _g = mu.lock().unwrap(); xs.iter().for_each(|x| { std::thread::sleep(d); }); }"),
        ("java", "void f() { synchronized (g) { xs.forEach(x -> { Thread.sleep(10); }); } }"),
        ("java", "void f() { synchronized (g) { tx.execute(s -> { Thread.sleep(10); }); } }"),
        ("csharp", "void F() { lock (g) { xs.ForEach(x => { Thread.Sleep(10); }); } }"),
        (
            "cpp",
            "void f() { std::lock_guard<std::mutex> g(m); std::for_each(b, e, [&](int x) { std::this_thread::sleep_for(d); }); }",
        ),
        ("go", "func f() { mu.Lock(); defer mu.Unlock(); once.Do(func() { time.Sleep(d) }) }"),
        # Deferred after `defer mu.Unlock()`, so it runs first, still under the lock.
        ("go", "func f() { mu.Lock(); defer mu.Unlock(); defer func() { time.Sleep(d) }() }"),
        # The timer is waited for: this is how JavaScript sleeps.
        (
            "javascript",
            "async function f() { await mu.runExclusive(async () => { await new Promise(r => setTimeout(r, 50)); }); }",
        ),
    ],
)
def test_code_that_runs_under_the_lock_is_not_taken_for_a_deferred_closure(lang: str, code: str) -> None:
    """Only a closure that visibly runs later is dropped; anything else may sleep under the lock (#12434)."""
    res = analyze_lock_scope(lang, code, [], rules=_rules(lang))
    assert "sleep" in res["direct_hazards"], (lang, code, res)


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        ("java", "void f() { synchronized (g) { this.cb = () -> { Thread.sleep(10); }; } }"),
        ("java", "void f() { synchronized (g) { pool.execute(() -> { Thread.sleep(10); }); } }"),
        ("go", "func f() { mu.Lock(); defer mu.Unlock(); s.h = &H{OnTick: func() { time.Sleep(d) }} }"),
        (
            "cpp",
            "void f() { std::lock_guard<std::mutex> g(m); std::thread t([&] { std::this_thread::sleep_for(d); }); }",
        ),
    ],
)
def test_stored_and_spawned_closures_are_dropped(lang: str, code: str) -> None:
    res = analyze_lock_scope(lang, code, [], rules=_rules(lang))
    assert "sleep" not in res["direct_hazards"], (lang, code, res)


def test_has_blocking_sleep_survives_a_save_and_reload(tmp_path: Path) -> None:
    """A delta scan reads an unchanged file's facts from the DB: without the column an armed timer reads as a sleep."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "srv.go").write_text(
        "package srv\n\nfunc armTimer() {\n\tt = time.AfterFunc(d, cb)\n}\n\n"
        "func doSleep() {\n\ttime.Sleep(d)\n}\n\nfunc plain() int {\n\treturn 1\n}\n",
        encoding="utf-8",
    )
    out = tmp_path / "out"
    out.mkdir()
    resolved = resolve_config()
    cfg = {
        "LANGUAGE_DEFINITIONS": LANGUAGE_DEFINITIONS,
        "APERTURE_CONFIG": resolved.APERTURE_CONFIG,
        "PRIORITY_WHITELIST": resolved.PRIORITY_WHITELIST,
        "GUIDESTAR_CONFIG": resolved.GUIDESTAR_CONFIG,
        "WORKERS": 1,
    }
    Orchestrator(str(repo), cfg).execute_pipeline(output_file=str(out / "galaxy.json"))
    db_path = next(out.glob("*_master.db"))
    conn = sqlite3.connect(str(db_path))
    try:
        repo_name, commit = conn.execute("SELECT repo_name, commit_hash FROM repo_data LIMIT 1").fetchone()
    finally:
        conn.close()
    state = StateRehydrator(str(db_path)).load_state(repo_name, commit)
    assert state is not None
    facts = {f["name"]: f["has_blocking_sleep"] for f in state["ram_cache"]["srv.go"]["functions"]}
    assert facts == {"armTimer": False, "doSleep": True, "plain": None}
