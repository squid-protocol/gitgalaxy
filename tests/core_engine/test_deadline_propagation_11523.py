"""Unit and integration tests for call-graph deadline propagation (#11523, Part of #11518)."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

# Ensure tests/ is importable even when pytest is invoked from an unrelated CWD.
_TESTS_DIR = str(Path(__file__).resolve().parents[1])
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from _timing import REDOS_LIMIT_S, assert_cpu_below  # noqa: E402

from gitgalaxy.core.deadline_propagation import (  # noqa: E402
    AMBIGUOUS_DISPATCH_CAVEAT,
    DROPPED_AT_DEPTH_1_CAVEAT,
    EXTERNAL_BOUNDARY_CAVEAT,
    LANGUAGE_MATCHING_RULES,
    _is_agc_const_delay,
    analyze_function_deadline,
    annotate_function_deadlines,
    attach_deadline_propagation,
    compute_deadline_propagation,
)
from gitgalaxy.core.state_rehydrator import StateRehydrator  # noqa: E402
from gitgalaxy.galaxyscope import Orchestrator  # noqa: E402
from gitgalaxy.standards.config_resolver import resolve_config  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

_GO_RULES = LANGUAGE_DEFINITIONS["go"]["rules"]
_PY_RULES = LANGUAGE_DEFINITIONS["python"]["rules"]


# ---------------------------------------------------------------------------
# 1. Per-function parameter recognition & forwarding (Go)
# ---------------------------------------------------------------------------


def test_go_context_param_and_forwarding() -> None:
    code = (
        "func (s *Service) Handle(ctx context.Context, id string) error {\n"
        "    childCtx, cancel := context.WithTimeout(ctx, 5*time.Second)\n"
        "    defer cancel()\n"
        "    return s.queryDB(childCtx, id)\n"
        "}\n"
    )
    info = analyze_function_deadline("go", code, ["WithTimeout", "cancel", "queryDB"], rules=_GO_RULES)
    assert info is not None
    assert info["language"] == "go"
    assert info["accepts_deadline"] is True
    assert info["deadline_params"] == ["ctx"]
    assert info["match_rule"] == "go_context_type"
    assert "queryDB" in info["forwarded_callees"]
    assert info["recreated_callees"] == []
    assert info["mints_fresh_deadline"] is False


def test_go_duration_deadline_param_and_shared_type() -> None:
    code = (
        "func DialWithBudget(addr string, readTimeout, writeTimeout time.Duration) error {\n"
        "    return dialInternal(addr, readTimeout)\n"
        "}\n"
    )
    info = analyze_function_deadline("go", code, ["dialInternal"], rules=_GO_RULES)
    assert info is not None
    assert info["accepts_deadline"] is True
    assert info["match_rule"] == "go_deadline_param"
    assert set(info["deadline_params"]) == {"readTimeout", "writeTimeout"}
    assert info["forwarded_callees"] == ["dialInternal"]


def test_go_recreated_timeout_from_background_and_todo() -> None:
    code = (
        "func Proxy(ctx context.Context, url string) error {\n"
        "    freshCtx, cancel := context.WithTimeout(context.Background(), 30*time.Second)\n"
        "    defer cancel()\n"
        "    return doFetch(freshCtx, url)\n"
        "}\n"
    )
    info = analyze_function_deadline("go", code, ["WithTimeout", "Background", "cancel", "doFetch"], rules=_GO_RULES)
    assert info is not None
    assert info["accepts_deadline"] is True
    assert info["mints_fresh_deadline"] is True
    assert "doFetch" in info["recreated_callees"]
    assert "doFetch" not in info["forwarded_callees"]


def test_go_background_passed_directly_is_tracked_as_drop() -> None:
    code = "func Handler(ctx context.Context) error {\n    return fetchRemote(context.TODO())\n}\n"
    info = analyze_function_deadline("go", code, ["fetchRemote", "TODO"], rules=_GO_RULES)
    assert info is not None
    assert info["accepts_deadline"] is True
    assert "fetchRemote" in info["background_callees"]
    assert "fetchRemote" not in info["forwarded_callees"]


# ---------------------------------------------------------------------------
# 2. Per-function parameter recognition & forwarding (Python)
# ---------------------------------------------------------------------------


def test_python_timeout_keyword_forwarding_and_kwargs_conservative() -> None:
    code = "def fetch(url: str, *, timeout: float | None = None) -> bytes:\n    return _send(url, timeout=timeout)\n"
    info = analyze_function_deadline("python", code, ["_send"], rules=_PY_RULES)
    assert info is not None
    assert info["language"] == "python"
    assert info["accepts_deadline"] is True
    assert info["deadline_params"] == ["timeout"]
    assert info["match_rule"] == "py_timeout_param"
    assert info["forwarded_callees"] == ["_send"]
    assert info["recreated_callees"] == []

    # **kwargs must NEVER be guessed as accepting a deadline.
    kwargs_code = "def wrapper(url: str, **kwargs):\n    return _send(url, **kwargs)\n"
    kw_info = analyze_function_deadline("python", kwargs_code, ["_send"], rules=_PY_RULES)
    assert kw_info is not None
    assert kw_info["accepts_deadline"] is False


def test_python_recreated_fresh_literal_timeout() -> None:
    code = "def handle(url: str, timeout: float = 1.0):\n    return downstream(url, timeout=30.0)\n"
    info = analyze_function_deadline("python", code, ["downstream"], rules=_PY_RULES)
    assert info is not None
    assert info["accepts_deadline"] is True
    assert info["mints_fresh_deadline"] is True
    assert info["recreated_callees"] == ["downstream"]
    assert info["forwarded_callees"] == []


def test_python_asyncio_timeout_recreation() -> None:
    code = (
        "async def run_job(url: str, timeout: float = 2.0):\n"
        "    async with asyncio.timeout(30):\n"
        "        return await fetch(url)\n"
    )
    info = analyze_function_deadline("python", code, ["timeout", "fetch"], rules=_PY_RULES)
    assert info is not None
    assert info["accepts_deadline"] is True
    assert info["mints_fresh_deadline"] is True


def test_unsupported_language_returns_none() -> None:
    assert analyze_function_deadline("brainfuck", "+++.", []) is None


def test_cics_cobol_pli_hlasm_and_agc_assembly_deadlines() -> None:
    # COBOL: USING LS-TIMEOUT forwarded to SUBPGM, plus hardcoded EXEC CICS DELAY re-creation.
    cobol_carry = "PROCEDURE DIVISION USING DFHEIBLK LS-TIMEOUT.\n    CALL 'SUBPGM' USING LS-TIMEOUT.\n    GOBACK.\n"
    c_info = analyze_function_deadline("cobol", cobol_carry, ["SUBPGM"])
    assert c_info is not None
    assert c_info["language"] == "cobol"
    assert c_info["accepts_deadline"] is True
    assert c_info["match_rule"] == "cobol_using_deadline"
    assert c_info["deadline_params"] == ["LS-TIMEOUT"]
    assert "SUBPGM" in c_info["forwarded_callees"]

    cobol_recreate = "PROCEDURE DIVISION USING LS-TIMEOUT.\n    EXEC CICS DELAY INTERVAL(000030) END-EXEC.\n"
    c_rec = analyze_function_deadline("cobol", cobol_recreate, [])
    assert c_rec is not None
    assert c_rec["mints_fresh_deadline"] is True

    # PL/I: PROC(REQ, TIMEOUT) forwarded to CHILD, or DELAY(5000) re-creation.
    pli_code = "HANDLE: PROC(REQ, TIMEOUT);\n    CALL CHILD(REQ, TIMEOUT);\nEND HANDLE;\n"
    p_info = analyze_function_deadline("pli", pli_code, ["CHILD"])
    assert p_info is not None
    assert p_info["language"] == "pli"
    assert p_info["accepts_deadline"] is True
    assert p_info["match_rule"] == "pli_deadline_param"
    assert "CHILD" in p_info["forwarded_callees"]

    # HLASM: macro with &TIMEOUT and STIMER DINTVL= literal.
    hlasm_code = "MYMAC &REQ,&TIMEOUT\n    STIMER WAIT,DINTVL==C'00003000'\n    MEND\n"
    h_info = analyze_function_deadline("hlasm", hlasm_code, [])
    assert h_info is not None
    assert h_info["language"] == "hlasm"
    assert h_info["accepts_deadline"] is True
    assert h_info["match_rule"] == "hlasm_deadline_param"
    assert h_info["mints_fresh_deadline"] is True

    # AGC Assembly: symbolic delay loaded into A for WAITLIST vs hardcoded 5SEC constant.
    agc_carry = "        CAF     DELTAT\n        TC      WAITLIST\n        ADRES   NEXTTASK\n"
    a_info = analyze_function_deadline("agc_assembly", agc_carry, ["WAITLIST", "NEXTTASK"])
    assert a_info is not None
    assert a_info["language"] == "agc_assembly"
    assert a_info["accepts_deadline"] is True
    assert a_info["match_rule"] == "agc_waitlist_delay"
    assert a_info["deadline_params"] == ["DELTAT"]
    assert "NEXTTASK" in a_info["forwarded_callees"]
    assert a_info["mints_fresh_deadline"] is False

    agc_const = "        CAF     5SEC\n        TC      TWIDDLE\n        ADRES   TIG-30\n"
    a_const = analyze_function_deadline("agc_assembly", agc_const, ["TWIDDLE", "TIG-30"])
    assert a_const is not None
    assert a_const["mints_fresh_deadline"] is True
    assert "TIG-30" in a_const["recreated_callees"]


# ---------------------------------------------------------------------------
# 2b. Multi-language parameter recognition & forwarding (Java, C#, JS/TS, Rust, Kotlin)
# ---------------------------------------------------------------------------


def test_java_duration_and_context_forwarding_and_recreation() -> None:
    java_rules = LANGUAGE_DEFINITIONS["java"]["rules"]
    carried_code = "public Response fetch(String url, Duration timeout) {\n    return sendRequest(url, timeout);\n}\n"
    info = analyze_function_deadline("java", carried_code, ["sendRequest"], rules=java_rules)
    assert info is not None
    assert info["language"] == "java"
    assert info["accepts_deadline"] is True
    assert info["deadline_params"] == ["timeout"]
    assert info["match_rule"] == "java_deadline_type"
    assert info["forwarded_callees"] == ["sendRequest"]

    recreated_code = (
        "public Response proxy(String url, Duration timeout) {\n"
        "    return sendRequest(url, Duration.ofSeconds(30));\n"
        "}\n"
    )
    rec_info = analyze_function_deadline("java", recreated_code, ["sendRequest"], rules=java_rules)
    assert rec_info is not None
    assert rec_info["mints_fresh_deadline"] is True
    assert rec_info["recreated_callees"] == ["sendRequest"]


def test_csharp_cancellation_token_forwarding_linked_and_none_drop() -> None:
    cs_rules = LANGUAGE_DEFINITIONS["csharp"]["rules"]
    linked_code = (
        "public Task<string> HandleAsync(string url, CancellationToken ct = default) {\n"
        "    using var linked = CancellationTokenSource.CreateLinkedTokenSource(ct);\n"
        "    return FetchAsync(url, linked.Token);\n"
        "}\n"
    )
    info = analyze_function_deadline("csharp", linked_code, ["FetchAsync"], rules=cs_rules)
    assert info is not None
    assert info["language"] == "csharp"
    assert info["accepts_deadline"] is True
    assert info["match_rule"] == "csharp_cancellation_token"
    assert info["deadline_params"] == ["ct"]
    assert "FetchAsync" in info["forwarded_callees"]

    none_code = (
        "public Task<string> DropAsync(string url, CancellationToken ct) {\n"
        "    return FetchAsync(url, CancellationToken.None);\n"
        "}\n"
    )
    drop_info = analyze_function_deadline("csharp", none_code, ["FetchAsync"], rules=cs_rules)
    assert drop_info is not None
    assert "FetchAsync" in drop_info["background_callees"]
    assert "FetchAsync" not in drop_info["forwarded_callees"]


def test_js_ts_abort_signal_and_destructured_options() -> None:
    ts_rules = LANGUAGE_DEFINITIONS["typescript"]["rules"]
    ts_code = (
        "export async function loadUser(id: string, { signal }: { signal?: AbortSignal } = {}) {\n"
        "    return fetch(`/users/${id}`, { signal });\n"
        "}\n"
    )
    info = analyze_function_deadline("typescript", ts_code, ["fetch"], rules=ts_rules)
    assert info is not None
    assert info["language"] == "typescript"
    assert info["accepts_deadline"] is True
    assert info["match_rule"] == "ts_abort_signal"
    assert info["deadline_params"] == ["signal"]
    assert info["forwarded_callees"] == ["fetch"]

    js_recreate = "function proxy(url, signal) {\n    return fetch(url, { signal: AbortSignal.timeout(30000) });\n}\n"
    rec_info = analyze_function_deadline("javascript", js_recreate, ["fetch"])
    assert rec_info is not None
    assert rec_info["accepts_deadline"] is True
    assert rec_info["mints_fresh_deadline"] is True
    assert rec_info["recreated_callees"] == ["fetch"]


def test_rust_and_kotlin_deadline_params_and_recreation() -> None:
    rust_code = (
        "pub async fn query(url: &str, timeout: Duration) -> Result<()> {\n    send_req(url, timeout).await\n}\n"
    )
    r_info = analyze_function_deadline("rust", rust_code, ["send_req"], rules=LANGUAGE_DEFINITIONS["rust"]["rules"])
    assert r_info is not None
    assert r_info["language"] == "rust"
    assert r_info["accepts_deadline"] is True
    assert r_info["match_rule"] == "rust_deadline_type"
    assert r_info["forwarded_callees"] == ["send_req"]

    kt_code = (
        "suspend fun fetch(url: String, timeoutMillis: Long): String {\n"
        "    return withTimeout(30000) { callRemote(url) }\n"
        "}\n"
    )
    k_info = analyze_function_deadline(
        "kotlin", kt_code, ["withTimeout", "callRemote"], rules=LANGUAGE_DEFINITIONS["kotlin"]["rules"]
    )
    assert k_info is not None
    assert k_info["language"] == "kotlin"
    assert k_info["accepts_deadline"] is True
    assert k_info["mints_fresh_deadline"] is True


# ---------------------------------------------------------------------------
# 3. Call-graph propagation & frontier depth
# ---------------------------------------------------------------------------


def _mk_func(
    name: str,
    line: int,
    lang: str,
    *,
    accepts: bool = False,
    params: list[str] | None = None,
    forwarded: list[str] | None = None,
    recreated: list[str] | None = None,
    background: list[str] | None = None,
    mints_fresh: bool = False,
    io_hits: int = 0,
) -> dict[str, Any]:
    return {
        "name": name,
        "start_line": line,
        "hit_vector": {"io": io_hits} if io_hits else {},
        "deadline_info": {
            "language": lang,
            "accepts_deadline": accepts,
            "deadline_params": params or [],
            "match_rule": "go_context_type"
            if (lang == "go" and accepts)
            else ("py_timeout_param" if accepts else None),
            "forwarded_callees": forwarded or [],
            "recreated_callees": recreated or [],
            "background_callees": background or [],
            "mints_fresh_deadline": mints_fresh,
        },
    }


def _mk_edge(
    src_path: str,
    src_name: str,
    src_line: int,
    dst_path: str,
    dst_name: str,
    dst_line: int,
    callee: str | None = None,
    resolution: str = "scoped",
) -> dict[str, Any]:
    return {
        "src_path": src_path,
        "src_name": src_name,
        "src_line": src_line,
        "dst_path": dst_path,
        "dst_name": dst_name,
        "dst_line": dst_line,
        "dst_kind": "function",
        "callee": callee or dst_name,
        "resolution": resolution,
    }


def test_propagation_carried_to_external_boundary() -> None:
    parsed = [
        {
            "path": "svc.go",
            "lang_id": "go",
            "functions": [
                _mk_func("PushContext", 10, "go", accepts=True, params=["ctx"], forwarded=["push"]),
                _mk_func(
                    "push", 30, "go", accepts=True, params=["ctx"], forwarded=["NewRequestWithContext"], io_hits=1
                ),
            ],
        }
    ]
    fcalls = [
        _mk_edge("svc.go", "PushContext", 10, "svc.go", "push", 30),
        {
            "src_path": "svc.go",
            "src_name": "push",
            "src_line": 30,
            "callee": "NewRequestWithContext",
            "resolution": "none",
        },
    ]
    per_func, summary = compute_deadline_propagation(parsed, fcalls)
    assert per_func[("svc.go", "PushContext", 10)] == {
        "deadline_status": "carried",
        "deadline_frontier_depth": 2,
        "deadline_io_exposed": True,
    }
    assert summary["counts"]["carried"] == 1
    assert summary["counts"]["carried_to_external_boundary"] == 1
    ep = summary["entry_points"][0]
    assert ep["status"] == "carried"
    assert ep["frontier_depth"] == 2
    assert ep["dies_at"] is None
    assert ep["boundary_status"] == "unknown_beyond_external"
    assert ep["external_boundary_calls"] == ["NewRequestWithContext"]


def test_propagation_dropped_at_depth_1_and_depth_2() -> None:
    parsed = [
        {
            "path": "app.py",
            "lang_id": "python",
            "functions": [
                # Dropped at depth 1: accepts timeout, calls do_io without forwarding.
                _mk_func("entry_d1", 1, "python", accepts=True, params=["timeout"], forwarded=[]),
                # Dropped at depth 2: forwards to mid, mid omits timeout when calling do_io.
                _mk_func("entry_d2", 10, "python", accepts=True, params=["timeout"], forwarded=["mid"]),
                _mk_func("mid", 20, "python", accepts=True, params=["timeout"], forwarded=[]),
                _mk_func("do_io", 30, "python", accepts=False, io_hits=1),
            ],
        }
    ]
    fcalls = [
        _mk_edge("app.py", "entry_d1", 1, "app.py", "do_io", 30),
        _mk_edge("app.py", "entry_d2", 10, "app.py", "mid", 20),
        _mk_edge("app.py", "mid", 20, "app.py", "do_io", 30),
    ]
    per_func, summary = compute_deadline_propagation(parsed, fcalls)
    assert per_func[("app.py", "entry_d1", 1)] == {
        "deadline_status": "dropped",
        "deadline_frontier_depth": 1,
        "deadline_io_exposed": True,
    }
    assert per_func[("app.py", "entry_d2", 10)] == {
        "deadline_status": "dropped",
        "deadline_frontier_depth": 2,
        "deadline_io_exposed": True,
    }
    assert summary["counts"]["dropped"] == 2
    assert summary["counts"]["dropped_at_depth_1"] == 1
    by_name = {ep["name"]: ep for ep in summary["entry_points"]}
    assert by_name["entry_d1"]["dies_at"] == {
        "path": "app.py",
        "name": "entry_d1",
        "start_line": 1,
        "callee": "do_io",
    }
    assert by_name["entry_d2"]["dies_at"] == {
        "path": "app.py",
        "name": "mid",
        "start_line": 20,
        "callee": "do_io",
    }


def test_propagation_recreated_and_absent_and_cycle_safety() -> None:
    parsed = [
        {
            "path": "svc.go",
            "lang_id": "go",
            "functions": [
                # Re-created at depth 2: A -> B (carries) -> C (re-creates).
                _mk_func("EntryRecreate", 1, "go", accepts=True, params=["ctx"], forwarded=["Mid"]),
                _mk_func("Mid", 10, "go", accepts=True, params=["ctx"], recreated=["Leaf"], mints_fresh=True),
                _mk_func("Leaf", 20, "go", accepts=True, params=["ctx"], io_hits=1),
                # Absent entry point reaching IO.
                _mk_func("EntryAbsent", 40, "go", accepts=False, io_hits=1),
                # Cycle: CycleA -> CycleB -> CycleA (both carry).
                _mk_func("CycleEntry", 60, "go", accepts=True, params=["ctx"], forwarded=["CycleA"]),
                _mk_func("CycleA", 70, "go", accepts=True, params=["ctx"], forwarded=["CycleB"]),
                _mk_func("CycleB", 80, "go", accepts=True, params=["ctx"], forwarded=["CycleA"]),
            ],
        }
    ]
    fcalls = [
        _mk_edge("svc.go", "EntryRecreate", 1, "svc.go", "Mid", 10),
        _mk_edge("svc.go", "Mid", 10, "svc.go", "Leaf", 20),
        _mk_edge("svc.go", "CycleEntry", 60, "svc.go", "CycleA", 70),
        _mk_edge("svc.go", "CycleA", 70, "svc.go", "CycleB", 80),
        _mk_edge("svc.go", "CycleB", 80, "svc.go", "CycleA", 70),
    ]
    per_func, summary = compute_deadline_propagation(parsed, fcalls)
    assert per_func[("svc.go", "EntryRecreate", 1)] == {
        "deadline_status": "re-created",
        "deadline_frontier_depth": 2,
        "deadline_io_exposed": True,
    }
    assert per_func[("svc.go", "EntryAbsent", 40)] == {
        "deadline_status": "absent",
        "deadline_frontier_depth": 0,
        "deadline_io_exposed": True,
    }
    assert per_func[("svc.go", "CycleEntry", 60)]["deadline_status"] == "carried"
    assert summary["counts"]["re-created"] == 1
    assert summary["counts"]["absent_io_exposed"] == 1
    assert EXTERNAL_BOUNDARY_CAVEAT in summary["caveats"]
    assert AMBIGUOUS_DISPATCH_CAVEAT in summary["caveats"]
    assert DROPPED_AT_DEPTH_1_CAVEAT in summary["caveats"]
    assert "go" in LANGUAGE_MATCHING_RULES and "python" in LANGUAGE_MATCHING_RULES


def test_work_budget_exhaustion_is_deterministic() -> None:
    parsed = [
        {
            "path": "a.go",
            "lang_id": "go",
            "functions": [
                _mk_func("E1", 1, "go", accepts=True, params=["ctx"], forwarded=["F2"]),
                _mk_func("F2", 10, "go", accepts=True, params=["ctx"], forwarded=["F3"]),
                _mk_func("F3", 20, "go", accepts=True, params=["ctx"], io_hits=1),
            ],
        }
    ]
    fcalls = [
        _mk_edge("a.go", "E1", 1, "a.go", "F2", 10),
        _mk_edge("a.go", "F2", 10, "a.go", "F3", 20),
    ]
    _, summary = compute_deadline_propagation(parsed, fcalls, work_budget=1)
    assert summary["counts"]["work_budget_exhausted"] is True


# ---------------------------------------------------------------------------
# 4. ReDoS linear-time scaling
# ---------------------------------------------------------------------------


def test_deadline_regexes_scale_linearly_on_hostile_input() -> None:
    hostile_go = (
        "func F(ctx context.Context" + (", a int" * 500) + ") {\n" + ("    x := " + " " * 200 + "1\n") * 200 + "}\n"
    )
    hostile_py = "def f(timeout=1" + (", a=1" * 500) + "):\n" + ("    x = " + " " * 200 + "1\n") * 200

    assert_cpu_below(
        lambda: analyze_function_deadline("go", hostile_go, ["doWork"], rules=_GO_RULES),
        REDOS_LIMIT_S,
        what="go deadline analysis on hostile input",
    )
    assert_cpu_below(
        lambda: analyze_function_deadline("python", hostile_py, ["do_work"], rules=_PY_RULES),
        REDOS_LIMIT_S,
        what="python deadline analysis on hostile input",
    )

    hostile_cs_fresh = (
        "public void F(CancellationToken ct) {\n"
        + ("new\tCancellationTokenSource((" * 2000)
        + "\nnew\tCancellationTokenSource(i)\n}\n"
    )
    hostile_cs_linked = (
        "public void F(CancellationToken ct) {\n"
        + ("e=CancellationTokenSource.CreateLinkedTokenSource(=" * 2000)
        + "\n}\n"
    )
    cs_rules = LANGUAGE_DEFINITIONS["csharp"]["rules"]
    assert_cpu_below(
        lambda: analyze_function_deadline("csharp", hostile_cs_fresh, [], rules=cs_rules),
        REDOS_LIMIT_S,
        what="csharp fresh CTS analysis on hostile input",
    )
    assert_cpu_below(
        lambda: analyze_function_deadline("csharp", hostile_cs_linked, [], rules=cs_rules),
        REDOS_LIMIT_S,
        what="csharp linked CTS analysis on hostile input",
    )

    assert_cpu_below(
        lambda: _is_agc_const_delay("0" * 50000 + "O"),
        REDOS_LIMIT_S,
        what="AGC constant delay check on hostile input",
    )
    assert _is_agc_const_delay("5SEC") is True
    assert _is_agc_const_delay(".5sec") is True
    assert _is_agc_const_delay("10CS") is True
    assert _is_agc_const_delay("HALFSEC") is True
    assert _is_agc_const_delay("DELTAT") is False
    assert _is_agc_const_delay(".") is False


# ---------------------------------------------------------------------------
# 5. End-to-end Orchestrator + SQLite + StateRehydrator + AuditRecorder
# ---------------------------------------------------------------------------


def test_end_to_end_scan_persists_and_rehydrates_deadline_propagation(tmp_path: Path, monkeypatch: Any) -> None:
    repo = tmp_path / "mini_svc"
    repo.mkdir()
    (repo / "service.go").write_text(
        "package svc\n\n"
        'import (\n    "context"\n    "net/http"\n    "time"\n)\n\n'
        "func HandleCarried(ctx context.Context, url string) error {\n"
        "    return fetchCarried(ctx, url)\n"
        "}\n\n"
        "func fetchCarried(ctx context.Context, url string) error {\n"
        '    req, _ := http.NewRequestWithContext(ctx, "GET", url, nil)\n'
        "    _, err := http.DefaultClient.Do(req)\n"
        "    return err\n"
        "}\n\n"
        "func HandleDropped(ctx context.Context, url string) error {\n"
        "    return fetchUnbounded(url)\n"
        "}\n\n"
        "func fetchUnbounded(url string) error {\n"
        "    _, err := http.Get(url)\n"
        "    return err\n"
        "}\n\n"
        "func HandleRecreated(ctx context.Context, url string) error {\n"
        "    fresh, cancel := context.WithTimeout(context.Background(), 30*time.Second)\n"
        "    defer cancel()\n"
        "    return fetchCarried(fresh, url)\n"
        "}\n",
        encoding="utf-8",
    )
    (repo / "client.py").write_text(
        "import urllib.request\n\n"
        "def py_carried(url: str, timeout: float = 5.0):\n"
        "    return _py_fetch(url, timeout=timeout)\n\n"
        "def _py_fetch(url: str, timeout: float | None = None):\n"
        "    return urllib.request.urlopen(url, timeout=timeout)\n\n"
        "def py_dropped(url: str, timeout: float = 5.0):\n"
        "    return _py_fetch(url)\n",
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

    # 1. Audit JSON contains the Deadline Propagation section.
    audit_files = list(out_dir.glob("*_audit.json"))
    assert audit_files, "Expected audit JSON to be created by full scan"
    audit_data = json.loads(audit_files[0].read_text(encoding="utf-8"))
    dp_section = audit_data["2. Global Ecosystem Summary"]["Deadline Propagation"]
    assert dp_section["Unsupported Languages"] == {}, "both languages of this repo are read"
    by_name = {ep["name"]: ep for ep in dp_section["Entry Points"]}

    assert by_name["HandleCarried"]["status"] == "carried"
    assert by_name["HandleCarried"]["boundary_status"] == "unknown_beyond_external"
    assert by_name["HandleDropped"]["status"] == "dropped"
    assert by_name["HandleDropped"]["frontier_depth"] == 1
    assert by_name["HandleDropped"]["dies_at"]["name"] == "HandleDropped"
    assert by_name["HandleRecreated"]["status"] == "re-created"
    assert by_name["HandleRecreated"]["frontier_depth"] == 1

    assert by_name["py_carried"]["status"] == "carried"
    assert by_name["py_carried"]["boundary_status"] == "unknown_beyond_external"
    assert by_name["py_dropped"]["status"] == "dropped"
    assert by_name["py_dropped"]["frontier_depth"] == 1

    # 2. SQLite database persists repo summary and per-function columns.
    db_files = list(out_dir.glob("*_master.db"))
    assert db_files, "Expected master DB to be created by full scan"
    db_path = db_files[0]
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        repo_row = conn.execute("SELECT deadline_propagation_summary FROM repo_data LIMIT 1").fetchone()
        assert repo_row is not None
        persisted_summary = json.loads(repo_row["deadline_propagation_summary"])
        assert persisted_summary["counts"]["dropped_at_depth_1"] >= 2

        fn_rows = {
            r["func_name"]: dict(r)
            for r in conn.execute(
                "SELECT func_name, deadline_status, deadline_frontier_depth, deadline_info FROM function_data"
            ).fetchall()
        }
        assert fn_rows["HandleDropped"]["deadline_status"] == "dropped"
        assert fn_rows["HandleDropped"]["deadline_frontier_depth"] == 1
        assert json.loads(fn_rows["HandleDropped"]["deadline_info"])["accepts_deadline"] is True

        # 3. StateRehydrator round-trips deadline fields cleanly.
        rehydrator = StateRehydrator(str(db_path))
        snap = conn.execute("SELECT repo_name, commit_hash FROM repo_data LIMIT 1").fetchone()
        state = rehydrator.load_state(snap["repo_name"], snap["commit_hash"])
        assert state is not None
        go_funcs = {f["name"]: f for f in state["ram_cache"]["service.go"]["functions"]}
        assert go_funcs["HandleDropped"]["deadline_status"] == "dropped"
        assert go_funcs["HandleDropped"]["deadline_frontier_depth"] == 1
        assert go_funcs["HandleDropped"]["deadline_info"]["accepts_deadline"] is True
    finally:
        conn.close()


def test_test_callers_do_not_mask_production_entry_points_and_builtins_excluded() -> None:
    parsed = [
        {
            "path": "command.go",
            "lang_id": "go",
            "functions": [
                _mk_func("ExecuteContext", 10, "go", accepts=True, params=["ctx"], forwarded=["isinstance"]),
                _mk_func("Execute", 20, "go", accepts=False, io_hits=1),
            ],
        },
        {
            "path": "command_test.go",
            "lang_id": "go",
            "functions": [
                _mk_func("TestExecuteContext", 1, "go", accepts=False),
            ],
        },
    ]
    fcalls = [
        _mk_edge("command_test.go", "TestExecuteContext", 1, "command.go", "ExecuteContext", 10),
        _mk_edge("command.go", "ExecuteContext", 10, "command.go", "Execute", 20),
        {
            "src_path": "command.go",
            "src_name": "ExecuteContext",
            "src_line": 10,
            "callee": "isinstance",
            "resolution": "none",
        },
    ]
    per_func, summary = compute_deadline_propagation(parsed, fcalls)
    assert ("command.go", "ExecuteContext", 10) in per_func
    assert per_func[("command.go", "ExecuteContext", 10)] == {
        "deadline_status": "dropped",
        "deadline_frontier_depth": 1,
        "deadline_io_exposed": True,
    }
    assert ("command_test.go", "TestExecuteContext", 1) not in per_func
    assert summary["counts"]["carried_to_external_boundary"] == 0


def test_annotate_and_attach_helpers_handle_empty_inputs() -> None:
    annotate_function_deadlines("go", "", [])
    summary = attach_deadline_propagation([], [])
    assert summary["counts"]["entry_points_total"] == 0
