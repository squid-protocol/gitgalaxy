"""The facts under the clock card: endless limits, one-off waits, hidden event loops, bodies that are not there.

#12432 (sentinels), #12433 (guest or host), #12581 (one-off sleeps), #12582 (dropped deadlines), #12637 (Objective-C timers).
"""

import pytest

from gitgalaxy.core.clock_card import _build_budget, _file_shape_votes
from gitgalaxy.core.deadline_propagation import _parse_deadline_params, analyze_function_deadline
from gitgalaxy.core.dispatch_role import VIA_CALL_KIND, extract_dispatch_role_sites, resolve_indirect_loops
from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.core.temporal_verbs import extract_temporal_verbs
from gitgalaxy.core.time_blindness import GRADE_BLIND, grade_file_time_blindness
from gitgalaxy.core.yield_topology import _has_blocking_sleep

# ------------------------------------------------------------------ #12432


@pytest.mark.parametrize(
    ("dialect", "code", "kinds"),
    [
        ("c_cpp", "poll(fds, n, -1);", ["unlimited"]),
        ("c_cpp", "poll(fds, n, 0);", ["timeout"]),  # return at once
        ("c_cpp", "poll(fds, n, 100);", ["timeout"]),
        ("c_cpp", "alarm(0);", []),  # disarm
        ("c_cpp", "alarm(30);", ["timeout"]),
        ("c_cpp", "usleep(0);", []),  # give up the turn
        ("c_cpp", "int timeout = 0;", []),  # not set yet
        ("c_cpp", "timeout_ms = -1;", ["unlimited"]),
        ("c_cpp", "timeout = NULL;", []),
        ("c_cpp", "timeout = 0x10;", ["timeout"]),
        ("c_cpp", "curl_easy_setopt(c, CURLOPT_TIMEOUT, 0L);", ["unlimited"]),
        ("c_cpp", "curl_easy_setopt(c, CURLOPT_TIMEOUT, 30L);", ["timeout"]),
        ("python", "s.settimeout(0)", ["timeout"]),
        ("python", "get(u, timeout=0)", ["timeout"]),
        ("python", "self.timeout = 0", []),
        ("python", "get(u, timeout=0.5)", ["timeout"]),
        ("python", "q.get(timeout=-1)", ["unlimited"]),
        ("go", "c := http.Client{Timeout: 0}", ["unlimited"]),
        ("go", "time.Sleep(0)", []),
        ("java", "s.setSoTimeout(0);", ["unlimited"]),
        ("java", "s.setSoTimeout(500);", ["timeout"]),
        ("javascript", "axios.get(u, {timeout: 0});", ["unlimited"]),
        ("csharp", "x.Timeout = -1;", ["unlimited"]),
        ("csharp", "t.Wait(-1);", []),
        ("rust", "thread::sleep(Duration::from_secs(0));", []),
        ("rust", "thread::sleep(Duration::from_secs(10));", ["timeout"]),
    ],
)
def test_a_time_limit_written_as_no_limit_is_not_a_limit(dialect, code, kinds):
    assert [r["bound_kind"] for r in extract_scarcity_bounds(dialect, code + "\n")] == kinds


def test_an_endless_wait_is_neither_control_nor_budget():
    row = extract_scarcity_bounds("c_cpp", "poll(fds, n, -1);\n")
    f = {"path": "src/a.c", "lang_id": "c", "equations": {"ipc_rpc_bridges": 1}, "scarcity_bounds": row}
    assert grade_file_time_blindness(f)["grade"] == GRADE_BLIND
    assert _build_budget([f]) == {"bounded_file_share": 0.0, "by_kind": {}}


# ------------------------------------------------------------------ #12581

_WAITS = [
    ("python", 0, "async def f():\n    await asyncio.sleep(1)\n"),
    ("python", 0, "async def f():\n    await asyncio.sleep(RETRY_DELAY)\n"),
    ("python", 1, "async def f():\n    while True:\n        await asyncio.sleep(30)\n"),
    ("python", 1, "def f(self):\n    while not self.stopped:\n        if x:\n            go()\n        time.sleep(30)\n"),
    ("python", 0, "def f():\n    while True:\n        try:\n            return go()\n        except E:\n            time.sleep(3)\n"),
    ("python", 0, "def f():\n    for i in range(3):\n        time.sleep(3)\n"),
    ("python", 0, "def f():\n    while n < 5:\n        time.sleep(1)\n"),
    ("python", 0, "def f():\n    while True:\n        def g():\n            time.sleep(1)\n"),
    ("go", 0, "func f() { time.Sleep(1) }"),
    ("go", 0, "func f() { select { case <-time.After(1): } }"),
    ("go", 1, "func f() {\n for {\n work()\n time.Sleep(d)\n }\n}"),
    ("go", 0, "func f() {\n for {\n if err != nil {\n time.Sleep(d)\n }\n }\n}"),
    ("go", 1, "func f() { t := time.NewTicker(d) }"),
    ("java", 0, "void f() { Thread.sleep(1); }"),
    ("java", 1, "void f() { while (running) { work(); Thread.sleep(1); } }"),
    ("java", 0, "void f() { while (true) { try { go(); return; } catch (IOException e) { Thread.sleep(1); } } }"),
    ("kotlin", 0, "fun f() { delay(100) }"),
    ("kotlin", 1, "fun f() { while (isActive) { delay(100) } }"),
    ("csharp", 0, "void f() { await Task.Delay(1); }"),
    ("csharp", 1, "void f() { while (!ct.IsCancellationRequested) { await Task.Delay(1); } }"),
    ("rust", 0, "fn f() { tokio::time::sleep(D).await; }"),
    ("rust", 1, "fn f() { loop { work(); tokio::time::sleep(D).await; } }"),
    ("c_cpp", 0, "void f() { std::this_thread::sleep_for(1s); }"),
    ("c_cpp", 1, "void f() { while (!loop->stop) { work(); sleep(1); } }"),
    ("javascript", 0, "function f() { setTimeout(g, 1); }"),
    ("javascript", 1, "function f() { setInterval(g, 1); }"),
    ("agc_assembly", 1, "\t\tCAF\t1SEC\n\t\tTC\tWAITLIST\n\t\tEBANK=\tX\n\t\t2CADR\tFOO\n"),
]  # fmt: skip


@pytest.mark.parametrize(("dialect", "want", "code"), _WAITS)
def test_only_a_wait_that_paces_a_loop_runs_on_a_clock(dialect, want, code):
    f = {
        "path": "a",
        "lang_id": dialect,
        "temporal_verbs": extract_temporal_verbs(dialect, code),
        "scarcity_bounds": extract_scarcity_bounds(dialect, code),
    }
    assert f["temporal_verbs"]
    assert _file_shape_votes(f, set(), set(), {})["clockwork"] == float(want)


# ------------------------------------------------------------------ #12582


@pytest.mark.parametrize(
    ("lang", "code", "accepts"),
    [
        ("python", "def f(timeout: int) -> str: ...", False),
        ("python", 'def f(timeout: int):\n    """Doc: x."""\n    raise NotImplementedError("a")\n', False),
        ("python", "def f(timeout: int):\n    g(timeout)\n", True),
        ("python", "def f(timeout: int):\n    raise ValueError(timeout)\n", True),
        ("typescript", "f(a: string, timeout: number): string;", False),
        ("typescript", "f(timeout: number) { return g(timeout) }", True),
        ("java", "String f(String a, int timeout);", False),
        ("java", "String f(int timeout) { return g(timeout); }", True),
        ("kotlin", "fun f(timeout: Int): String", False),
        ("kotlin", "fun f(timeout: Int) = g(timeout)", True),
        ("csharp", "string F(int timeout);", False),
        ("rust", "fn f(timeout: Duration);", False),
    ],
)
def test_a_declaration_without_a_body_drops_no_deadline(lang, code, accepts):
    assert analyze_function_deadline(lang, code, [])["accepts_deadline"] is accepts


@pytest.mark.parametrize(
    ("lang", "switches", "deadlines"),
    [
        (
            "python",
            ["ignore_timeout: bool", "no_timeout: bool", "has_timeout: bool", "suppress_timeout=True",
             "use_timeout=False", "raise_on_timeout: bool", "on_timeout: Callable", "timeout: bool = False"],
            ["timeout: int", "connect_timeout=5", "timeout: float | None = None"],
        ),
        ("java", ["boolean ignoreTimeout", "Runnable onTimeout", "boolean timeout"], ["int timeout", "Duration timeout"]),
        ("kotlin", ["ignoreTimeout: Boolean", "onTimeout: () -> Unit", "timeout: Boolean = true"], ["timeout: Long"]),
        ("csharp", ["bool ignoreTimeout", "Action onTimeout"], ["int timeout", "CancellationToken ct"]),
        ("typescript", ["ignoreTimeout: boolean", "onTimeout: () => void"], ["timeout: number", "signal: AbortSignal"]),
        ("javascript", ["ignoreTimeout", "onTimeout", "useTimeout = false"], ["timeout", "timeoutMs = 5"]),
        ("rust", ["ignore_timeout: bool", "on_timeout: impl Fn()"], ["timeout: Duration", "connect_timeout: u64"]),
        ("go", ["ignoreTimeout bool", "onTimeout func()"], ["timeout time.Duration", "ctx context.Context"]),
    ],
)  # fmt: skip
def test_a_switch_or_a_callback_is_not_a_deadline(lang, switches, deadlines):
    assert [p for p in switches if _parse_deadline_params(lang, p)[0]] == []
    assert [p for p in deadlines if not _parse_deadline_params(lang, p)[0]] == []


# ------------------------------------------------------------------ #12433


def _host(lang, code):
    return [s["construct"] for s in extract_dispatch_role_sites(lang, code) if s["role"] == "host"]


@pytest.mark.parametrize(
    "code",
    [
        "void f() {\n  for (;;) {\n    sched_yield();\n  }\n}\n",
        "void f() {\n  while (1) {\n    select(0, NULL, NULL, NULL, &tv);\n  }\n}\n",
        "void f() {\n  FD_SET(s, &w);\n  do {\n    FD_SET(s, &x);\n    if (select(0, NULL, &w, &x, NULL) <= 0) return;\n  } while (1);\n}\n",
    ],
)
def test_a_yield_a_sleep_and_a_one_socket_wait_are_not_a_host(code):
    assert _host("c", code) == []


def test_the_function_above_does_not_lend_its_one_descriptor():
    """redis `ae_select.c`: `aeApiAddEvent` sets one fd, and `aeApiPoll` below it selects over them all."""
    code = "int add(int fd) {\n  FD_SET(fd, &r);\n}\nint aeApiPoll(L *l) {\n  return select(l->maxfd + 1, &r, &w, NULL, t);\n}\n"
    assert [s["kind"] for s in extract_dispatch_role_sites("c", code)] == ["wait_outside_loop"]


def test_real_hosts_are_still_found():
    assert _host("c", "void f() {\n  while (1) {\n    epoll_wait(fd, ev, n, -1);\n  }\n}\n") == ["epoll_wait"]
    two = (
        "void f() {\n  FD_SET(a, &r);\n  FD_SET(b, &r);\n  while (1) {\n    select(m, &r, NULL, NULL, NULL);\n  }\n}\n"
    )
    assert _host("c", two) == ["select"]
    assert _host("c", "#define portYIELD() vPortYield()\n") == ["#define portYIELD"]
    kt = "fun f() {\n  while (true) {\n    for (queue in readyQueues) {\n      pick(queue)\n    }\n  }\n}\n"
    assert _host("kotlin", kt) == ["for (queue in readyQueues"]


def _c_file(path, code, functions):
    return {
        "path": path,
        "lang_id": "c",
        "dispatch_role_sites": extract_dispatch_role_sites("c", code),
        "functions": [
            {"name": n, "start_line": a, "end_line": b, "calls_out_to": calls} for n, a, b, calls in functions
        ],
    }


_LOOP = "void aeMain(L *l) {\n  while (!l->stop) {\n    aeProcessEvents(l);\n  }\n}\nint aeProcessEvents(L *l) {\n  return aeApiPoll(l);\n}\n"
_LOOP_FUNCS = [("aeMain", 1, 5, ["aeProcessEvents"]), ("aeProcessEvents", 6, 8, ["aeApiPoll"])]


def test_an_event_loop_is_found_when_its_wait_is_behind_calls():
    """redis: `aeMain` loops over `aeProcessEvents`, and each platform's `aeApiPoll` waits."""
    files = [
        _c_file("src/ae.c", _LOOP, _LOOP_FUNCS),
        _c_file("src/ae_epoll.c", "int aeApiPoll(L *l) {\n  return epoll_wait(l->fd, ev, n, t);\n}\n", [("aeApiPoll", 1, 3, [])]),
        _c_file("src/ae_kq.c", "int aeApiPoll(L *l) {\n  return kevent(l->fd, NULL, 0, ev, n, t);\n}\n", [("aeApiPoll", 1, 3, [])]),
    ]  # fmt: skip
    for _again in range(2):  # a restored scan runs it on files that already carry the row
        assert resolve_indirect_loops(files) == 1
        found = [s for s in files[0]["dispatch_role_sites"] if s["kind"] == VIA_CALL_KIND]
        assert [(s["role"], s["construct"], s["line"]) for s in found] == [("host", "aeProcessEvents -> epoll_wait", 3)]


def test_a_name_that_does_not_always_wait_makes_no_host():
    files = [
        _c_file("src/ae.c", _LOOP, _LOOP_FUNCS),
        _c_file("src/a.c", "int aeApiPoll(L *l) {\n  return epoll_wait(l->fd, ev, n, t);\n}\n", [("aeApiPoll", 1, 3, [])]),
        _c_file("src/b.c", "int aeApiPoll(L *l) {\n  return 0;\n}\n", [("aeApiPoll", 1, 3, [])]),
    ]  # fmt: skip
    assert resolve_indirect_loops(files) == 0


# ------------------------------------------------------------------ #12637


@pytest.mark.parametrize(
    ("call", "blocks"),
    [
        ("[NSTimer timerWithTimeInterval:1 target:self selector:@selector(x) userInfo:nil repeats:NO];", False),
        (
            "[NSTimer scheduledTimerWithTimeInterval:1 target:self selector:@selector(x) userInfo:nil repeats:NO];",
            False,
        ),
        ("[self performSelector:@selector(x) withObject:nil afterDelay:1];", False),
        ("dispatch_after(when, queue, block);", False),
        ("[NSThread sleepForTimeInterval:1];", True),
        ("usleep(10);", True),
        ("[cond waitUntilDate:limit];", True),
        ("dispatch_semaphore_wait(sem, limit);", True),
    ],
)
def test_objective_c_timers_do_not_sleep_under_a_lock(call, blocks):
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    assert _has_blocking_sleep("objective-c", call, rules=LANGUAGE_DEFINITIONS["objective-c"]["rules"]) is blocks
