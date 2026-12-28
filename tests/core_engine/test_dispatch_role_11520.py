"""Unit tests for #11520: guest-or-host dispatch-role extractor and classifier."""

import re

from _timing import REDOS_LIMIT_S, assert_cpu_below

from gitgalaxy.core import dispatch_role
from gitgalaxy.core.dispatch_role import (
    DELEGATION_CAVEAT,
    classify_file_dispatch_role,
    classify_repo_dispatch_role,
    extract_dispatch_role_sites,
)


def test_c_event_demux_loop_is_host():
    code = """
void run_loop(int epfd) {
    struct epoll_event events[64];
    while (running) {
        int n = epoll_wait(epfd, events, 64, -1);
        for (int i = 0; i < n; i++) {
            dispatch_event(&events[i]);
        }
    }
}
"""
    sites = extract_dispatch_role_sites("c", code)
    assert any(
        s["role"] == "host" and s["kind"] == "event_demux_loop" and s["construct"] == "epoll_wait" for s in sites
    )
    assert classify_file_dispatch_role(sites) == "host"


def test_c_single_fd_poll_is_not_host():
    code = """
int wait_ready(int fd, int msec) {
    struct pollfd wfd = { .fd = fd, .events = POLLOUT };
    for (;;) {
        int res = poll(&wfd, 1, msec);
        if (res > 0) return 0;
    }
}
"""
    sites = extract_dispatch_role_sites("c", code)
    assert not any(s["role"] == "host" for s in sites)


def test_c_demux_outside_loop_is_not_host():
    code = """
int wait_once(int epfd) {
    struct epoll_event ev;
    return epoll_wait(epfd, &ev, 1, 100);
}
"""
    sites = extract_dispatch_role_sites("c", code)
    assert not any(s["role"] == "host" for s in sites)
    assert classify_file_dispatch_role(sites) == "none"


def test_go_for_select_multi_case_is_host_and_single_case_is_not():
    multi = """
func (s *Scheduler) Run() {
    for {
        select {
        case job := <-s.jobs:
            s.exec(job)
        case urgent := <-s.urgent:
            s.exec(urgent)
        }
    }
}
"""
    single = """
func (s *Worker) WaitOnce() {
    for i := 0; i < 1; i++ {
        select {
        case <-s.done:
            return
        }
    }
}
"""
    multi_sites = extract_dispatch_role_sites("go", multi)
    assert any(s["role"] == "host" and s["kind"] == "event_demux_loop" for s in multi_sites)

    single_sites = extract_dispatch_role_sites("go", single)
    assert not any(s["role"] == "host" for s in single_sites)


def test_python_heapq_timer_drain_loop_is_host():
    code = """
def run_scheduler(timer_heap):
    while timer_heap:
        deadline, task = heapq.heappop(timer_heap)
        task.run()
"""
    sites = extract_dispatch_role_sites("python", code)
    assert any(s["role"] == "host" and s["kind"] == "custom_queue_drain" for s in sites)
    assert classify_file_dispatch_role(sites) == "host"


def test_agc_executive_yield_points_are_host():
    code = """
        CAF     PRIO10
        TC      NOVAC
        CCS     NEWJOB
        TC      CHANG1
        TC      ENDOFJOB
"""
    sites = extract_dispatch_role_sites("agc_assembly", code)
    assert len(sites) >= 3
    assert all(s["role"] == "host" and s["kind"] == "defined_yield_point" for s in sites)
    assert classify_file_dispatch_role(sites) == "host"


def test_framework_delegation_is_explicitly_not_host():
    py_code = """
@app.get("/health")
async def health():
    return await check_db()

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
"""
    sites = extract_dispatch_role_sites("python", py_code)
    assert not any(s["role"] == "host" for s in sites)
    assert any(s["role"] == "delegated" and s["runtime"] == "uvicorn/asgi" for s in sites)
    assert any(s["role"] == "guest" and s["kind"] == "handler_registration" for s in sites)
    assert any(s["role"] == "guest" and s["kind"] == "runtime_async" for s in sites)

    js_code = """
app.get('/items', async (req, res) => {
    const rows = await db.query();
    res.json(rows);
});
app.listen(3000);
"""
    js_sites = extract_dispatch_role_sites("javascript", js_code)
    assert not any(s["role"] == "host" for s in js_sites)
    assert any(s["role"] == "delegated" and s["runtime"] == "node-http/express" for s in js_sites)


def test_string_literals_are_masked_and_do_not_trigger():
    code = """
def explain():
    while True:
        msg = "epoll_wait(fd, ev, 1, -1) and heapq.heappop(q) and uvicorn.run(app)"
        break
"""
    sites = extract_dispatch_role_sites("python", code)
    assert sites == []


def test_non_code_languages_return_empty():
    assert extract_dispatch_role_sites("markdown", "while True:\n    epoll_wait()\n") == []
    assert extract_dispatch_role_sites("json", '{"cmd": "uvicorn.run(app)"}') == []


def test_repo_classification_host_mixed_and_guest():
    # Pure host repo
    host_repo = [
        {
            "path": "src/unix/core.c",
            "lang_id": "c",
            "dispatch_role_sites": [
                {"role": "host", "kind": "event_demux_loop", "construct": "epoll_wait", "runtime": None, "line": 10}
            ],
        },
        {
            "path": "src/unix/timer.c",
            "lang_id": "c",
            "dispatch_role_sites": [
                {
                    "role": "host",
                    "kind": "custom_queue_drain",
                    "construct": "uv__run_timers",
                    "runtime": None,
                    "line": 22,
                }
            ],
        },
    ]
    res_host = classify_repo_dispatch_role(host_repo)
    assert res_host["classification"] == "host"
    assert res_host["runtime_stance"] == "self_hosted"
    assert "src/unix" in res_host["host_components"]
    assert res_host["caveat"] == DELEGATION_CAVEAT

    # Mixed repo: delegated web app + internal job runner host component
    mixed_repo = [
        {
            "path": "api/server.py",
            "lang_id": "python",
            "dispatch_role_sites": [
                {
                    "role": "delegated",
                    "kind": "runtime_delegation",
                    "construct": "uvicorn.run",
                    "runtime": "uvicorn/asgi",
                    "line": 40,
                },
                {"role": "guest", "kind": "handler_registration", "construct": "@app.get", "runtime": None, "line": 12},
            ],
        },
        {
            "path": "worker/scheduler.py",
            "lang_id": "python",
            "dispatch_role_sites": [
                {
                    "role": "host",
                    "kind": "custom_queue_drain",
                    "construct": "heapq.heappop",
                    "runtime": None,
                    "line": 25,
                },
            ],
        },
    ]
    res_mixed = classify_repo_dispatch_role(mixed_repo)
    assert res_mixed["classification"] == "mixed"
    assert res_mixed["host_components"] == ["worker"]
    assert res_mixed["delegated_runtimes"] == ["uvicorn/asgi"]

    # Guest repo: delegated only; test-only host site does not promote repo to host
    guest_repo = [
        {
            "path": "app/routes.js",
            "lang_id": "javascript",
            "dispatch_role_sites": [
                {
                    "role": "delegated",
                    "kind": "runtime_delegation",
                    "construct": "server.listen",
                    "runtime": "node-http/express",
                    "line": 30,
                },
                {"role": "guest", "kind": "handler_registration", "construct": "app.get", "runtime": None, "line": 5},
            ],
        },
        {
            "path": "tests/mock_loop.c",
            "lang_id": "c",
            "dispatch_role_sites": [
                {"role": "host", "kind": "event_demux_loop", "construct": "epoll_wait", "runtime": None, "line": 8},
            ],
        },
    ]
    res_guest = classify_repo_dispatch_role(guest_repo)
    assert res_guest["classification"] == "guest"
    assert res_guest["runtime_stance"] == "delegated"
    assert res_guest["delegated_runtimes"] == ["node-http/express"]
    assert res_guest["test_only_host_file_count"] == 1


def test_redos_linear_time_on_hostile_lines():
    hostile = "while (" + "a" * 20000 + ") { timer_heap " + " " * 20000 + " .pop(); }\n"
    assert_cpu_below(
        lambda: extract_dispatch_role_sites("c", hostile),
        REDOS_LIMIT_S,
        what="dispatch_role hostile input",
    )


def _alternatives(tree) -> list[str]:
    """Sample strings for a parsed pattern: every branch, and an optional part both present and absent."""
    out = [""]
    for op, arg in tree:
        name = str(op)
        if name == "LITERAL":
            parts = [chr(arg)]
        elif name == "BRANCH":
            parts = [s for branch in arg[1] for s in _alternatives(branch)]
        elif name == "SUBPATTERN":
            parts = _alternatives(arg[3])
        elif name == "MAX_REPEAT":
            low, high, body = arg
            parts = [s * low for s in _alternatives(body)]
            if low == 0 and high == 1:
                parts += _alternatives(body)
        elif name == "IN":
            parts = [chr(arg[0][1]) if str(arg[0][0]) == "LITERAL" else "~"]
        elif name in ("AT", "ASSERT_NOT"):
            parts = [""]
        else:
            raise AssertionError(f"teach _alternatives about {name}")
        out = [a + b for a in out for b in parts]
    return out


def test_prefilter_covers_every_pattern():
    """A construct added to a site pattern but not to the literal prefilter would silently never be reported."""
    site_patterns = [
        dispatch_role._RE_STRONG_DEMUX,
        dispatch_role._RE_POSIX_DEMUX,
        dispatch_role._RE_SELECTOR_DEMUX,
        dispatch_role._RE_RUST_SELECT,
        dispatch_role._RE_GO_SELECT_OPEN,
        dispatch_role._RE_CUSTOM_QUEUE_CALL,
        dispatch_role._RE_NAMED_READY_QUEUE_POP,
        dispatch_role._RE_TICK_STEP_IN_LOOP,
        dispatch_role._RE_DEFINED_YIELD,
        dispatch_role._RE_YIELD_DEF,
        dispatch_role._RE_GUEST_HANDLER,
        dispatch_role._RE_GUEST_ASYNC,
        *(pattern for pattern, _label, _runtime in dispatch_role._DELEGATED_PATTERNS),
    ]
    checks = [(p, dispatch_role._SITE_LITERALS) for p in site_patterns]
    checks.append((dispatch_role._RE_AGC_EXECUTIVE, dispatch_role._AGC_LITERALS))
    checks.append((dispatch_role._RE_BRACE_LOOP, dispatch_role._BRACE_LOOP_LITERALS))
    for pattern, literals in checks:
        samples = _alternatives(re._parser.parse(pattern.pattern, pattern.flags))
        assert samples
        missed = [s for s in samples if not any(k in s for k in literals)]
        assert not missed, f"{pattern.pattern[:60]}: {missed}"


def test_go_select_closing_after_the_last_candidate_line_is_still_reported():
    code = "for {\n  select {\n  case v := <-in:\n    use(v)\n  case w := <-work:\n    use(w)\n  }\n}\nfunc x() {}\n"
    sites = extract_dispatch_role_sites("go", code)
    assert [(s["construct"], s["line"]) for s in sites] == [("for+select(2 cases)", 2)]


def test_string_masking_handles_escapes_and_unclosed_quotes():
    mask = dispatch_role._mask_line_strings
    assert mask(r'a("x\"y", b)') == 'a("    ", b)'
    assert mask("say 'it") == "say '  "
    assert mask('f("await x") + g') == 'f("       ") + g'
    assert mask('"tail\\') == '"     '


# --- #12328: loops that choose nothing are not arbitration -------------------------------------------------------


def _host_sites(lang, code):
    return [s for s in extract_dispatch_role_sites(lang, code) if s["role"] == "host"]


def _go_select(*cases):
    body = "".join(f"  case {c}:\n   x()\n" for c in cases)
    return f"func run() {{\n for {{\n  select {{\n{body}  }}\n }}\n}}\n"


def test_go_one_input_plus_ctx_done_is_a_worker_loop_not_host():
    sites = extract_dispatch_role_sites("go", _go_select("v := <-in", "<-ctx.Done()"))
    assert not [s for s in sites if s["role"] == "host"]
    assert [s["kind"] for s in sites if s["role"] == "guest"] == ["worker_loop"]


def test_go_ticker_plus_ctx_done_is_a_ticker_loop_not_host():
    sites = extract_dispatch_role_sites("go", _go_select("<-ticker.C", "<-ctx.Done()"))
    assert not [s for s in sites if s["role"] == "host"]
    assert [s["kind"] for s in sites if s["role"] == "guest"] == ["ticker_loop"]


def test_go_one_input_plus_time_after_is_not_host():
    assert not _host_sites("go", _go_select("v := <-in", "<-time.After(time.Second)"))


def test_go_one_input_plus_default_is_not_host():
    code = "func f() {\n for {\n  select {\n  case v := <-in:\n   use(v)\n  default:\n  }\n }\n}\n"
    assert not _host_sites("go", code)


def test_go_two_work_inputs_is_still_host():
    sites = _host_sites("go", _go_select("a := <-jobs", "b := <-urgent", "<-ctx.Done()"))
    assert [(s["kind"], s["construct"]) for s in sites] == [("event_demux_loop", "for+select(2 cases)")]


def test_go_stop_channel_names_and_sends():
    for stop in ("<-s.quit", "<-w.stopCh", "<-done", "<-s.closing", "<-ctx.Done()"):
        assert not _host_sites("go", _go_select("v := <-in", stop)), stop
    assert _host_sites("go", _go_select("v := <-in", "out <- v"))  # a send is work


def test_go_cases_of_a_switch_inside_an_arm_are_not_arms():
    code = (
        "func f() {\n for {\n  select {\n  case v := <-in:\n   switch v {\n   case 1:\n    a()\n   case 2:\n    b()\n"
        "   }\n  case <-ctx.Done():\n   return\n  }\n }\n}\n"
    )
    assert not _host_sites("go", code)


def _rust_select(*arms):
    body = "".join(f"        {a} => {{ x(); }}\n" for a in arms)
    return f"async fn run() {{\n    loop {{\n        tokio::select! {{\n{body}        }}\n    }}\n}}\n"


def test_rust_select_recv_plus_cancelled_is_not_host():
    sites = extract_dispatch_role_sites("rust", _rust_select("Some(v) = rx.recv()", "_ = token.cancelled()"))
    assert not [s for s in sites if s["role"] == "host"]
    assert [s["kind"] for s in sites if s["kind"].endswith("_loop")] == ["worker_loop"]


def test_rust_select_two_work_arms_is_host_and_else_arm_is_ignored():
    host = _host_sites("rust", _rust_select("a = rx1.recv()", "b = rx2.recv()", "_ = shutdown.recv()"))
    assert [s["construct"] for s in host] == ["for+select(2 arms)"]
    assert not _host_sites("rust", _rust_select("a = rx1.recv()", "else"))


def test_rust_select_interval_tick_is_a_ticker_loop():
    sites = extract_dispatch_role_sites("rust", _rust_select("_ = interval.tick()", "_ = cancel.cancelled()"))
    assert [(s["role"], s["kind"]) for s in sites if s["kind"].endswith("_loop")] == [("guest", "ticker_loop")]
    assert not [s for s in sites if s["role"] == "host"]


def test_python_heappop_top_k_is_not_host():
    code = "def top_k(h, k):\n    out = []\n    while h and len(out) < k:\n        item = heapq.heappop(h)\n        out.append(item)\n    return out\n"
    assert not _host_sites("python", code)


def test_python_heappop_dijkstra_is_not_host():
    code = (
        "def shortest(g, s):\n    pq = [(0, s)]\n    while pq:\n        d, u = heapq.heappop(pq)\n"
        "        for v, w in g[u]:\n            relax(v, d + w)\n"
    )
    assert not _host_sites("python", code)


def test_python_heappop_whose_item_is_run_is_host():
    for body in ("task.run()", "task()", "execute(task)", "task.callback()"):
        code = f"def loop(h):\n    while h:\n        when, task = heapq.heappop(h)\n        {body}\n"
        assert _host_sites("python", code), body
    inline = "def loop(h):\n    while h:\n        heapq.heappop(h)[1]()\n"
    assert _host_sites("python", inline)


def test_go_heap_pop_dijkstra_is_not_host_but_popped_task_run_is():
    dijkstra = "func f() {\n for pq.Len() > 0 {\n  it := heap.Pop(pq).(*Item)\n  for _, e := range g[it.node] {\n   relax(e)\n  }\n }\n}\n"
    assert not _host_sites("go", dijkstra)
    sched = "func f() {\n for q.Len() > 0 {\n  t := heap.Pop(q).(*Task)\n  t.Run()\n }\n}\n"
    assert _host_sites("go", sched)


def test_c_one_slot_and_single_fd_waits_are_not_host():
    for call in (
        "count = epoll_wait(epoll_fd, &event, 1, 2000);",
        "r = port_getn(loop->fs_fd, &pe, 1, &n, &timeout);",
        "r = select(args.pipe[0] + 1, &fds, NULL, NULL, &tv);",
        "rc = select(fd + 1, &pollfd, NULL, NULL, &zt);",
        "if (kevent(loop->backend_fd, events, nevents, NULL, 0, NULL)) abort();",
    ):
        code = f"void f(void) {{\n  do {{\n    {call}\n  }} while (r == -1 && errno == EINTR);\n}}\n"
        assert not _host_sites("c", code), call


def test_c_multi_source_waits_are_still_host():
    for call in (
        "n = epoll_wait(epfd, events, 64, timeout);",
        "r = select(max_fd + 1, &rd, &wr, NULL, NULL);",
        "n = kevent(kq, changes, nchanges, events, 64, &ts);",
        "r = port_getn(port, events, 64, &n, &ts);",
    ):
        code = f"void f(void) {{\n  for (;;) {{\n    {call}\n  }}\n}}\n"
        assert _host_sites("c", code), call


def test_nim_poll_is_host_only_under_an_unconditional_loop():
    own = "proc runForever*() =\n  while true:\n    poll()\n"
    assert _host_sites("nim", own)
    for header in ("while not(finished):", "while counter < 2:", "for i in 0..<10:"):
        waiting = f"proc waitFor() =\n  {header}\n    poll()\n"
        assert not _host_sites("nim", waiting), header
