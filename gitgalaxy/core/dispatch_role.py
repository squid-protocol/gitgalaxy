# ==============================================================================
# GitGalaxy Core: Guest-or-Host Dispatch Role Fact Channel & Classifier (#11520)
#
# PURPOSE:
# Determines whether a repository (and individual files) acts as a:
#   - host   : contains a dispatch loop of its own (event demultiplexer in a
#              loop, custom-ordered run-queue/ready-set drain in a loop,
#              explicit system tick/step loop, or repo-defined scheduler yield).
#   - mixed  : a host component inside an otherwise guest/delegated codebase
#              (names the host component(s) explicitly).
#   - guest  : registers handlers/callbacks/routes/subscriptions or awaits on
#              a language/framework runtime; never arbitrates its own ready set.
#
# Calling a framework's run() / serve_forever() / app.listen() is recorded as
# `delegated` (naming the runtime where recognisable) -- explicitly NOT host
# evidence.
#
# Part of #11518 (the time-management axis).
#
# A wait behind a call (#12433): `indirect` rows note, in C, C++ and Objective-C, a wait outside any loop and a call in an
# open-ended loop. `resolve_indirect_loops` joins them over function names and adds the host row. They are inputs only.
# Stated limits: other languages are not joined; a wait reached through a function pointer, or more than three calls
# deep, is missed; a loop that serves events while it does other work (redis loading a file) also counts.
#
# DISCIPLINE:
#   - Pure bounded per-line regexes + O(N) single-pass loop-context tracking
#     and string-literal masking (no AST, no multiline backtracking, ReDoS-
#     proof per gitgalaxy/standards/how_to_add_a_language.md).
#   - Reads the PRISM code_stream so commented-out constructs never emit sites.
#   - Always states the delegation caveat in repo-level reports: measuring a
#     delegated repo measures which runtime it chose, not its own scheduler.
# ==============================================================================
from __future__ import annotations

import bisect
import re
from collections import Counter
from pathlib import PurePosixPath
from typing import Any

from gitgalaxy.core.loop_pacing import paces_loop
from gitgalaxy.core.path_roles import is_non_production_path

# Mandatory risk / caveat stated in every repo-level report (#11520).
DELEGATION_CAVEAT = (
    "A repo that delegates to a runtime is being measured for which runtime it "
    "chose, not for its own scheduling design; static evidence does not read "
    "the delegated runtime's scheduler."
)

# Non-code / declarative / documentation languages skipped by dispatch-role extraction.
_NON_CODE_LANGS: frozenset[str] = frozenset(
    {
        "bms",
        "cmake",
        "csd",
        "css",
        "csv",
        "db2_sql",
        "dockerfile",
        "hcl",
        "html",
        "ini",
        "jcl",
        "json",
        "less",
        "makefile",
        "markdown",
        "md",
        "plaintext",
        "plsql",
        "postgres",
        "rst",
        "scss",
        "sql",
        "sqlite",
        "terraform",
        "text",
        "toml",
        "tsql",
        "xml",
        "yaml",
        "yml",
    }
)

_INDENT_LOOP_LANGS: frozenset[str] = frozenset({"python", "nim"})
_WINDOW_LOOP_LANGS: frozenset[str] = frozenset({"ruby", "lua", "ada", "elixir", "erlang", "shell", "bash", "matlab"})
_C_LIKE_DEMUX_LANGS: frozenset[str] = frozenset({"c", "cpp", "objective-c", "rust", "zig", "nim"})
# Languages where the wait is looked for behind a call (`resolve_indirect_loops`).
_INDIRECT_LANGS: frozenset[str] = frozenset({"c", "cpp", "objective-c"})
_GO_LANGS: frozenset[str] = frozenset({"go"})
_AGC_LANGS: frozenset[str] = frozenset({"agc_assembly"})

# Per-line hard cap for ReDoS safety.
_MAX_LINE_LEN = 4096

# Per-file caps per (role, kind) to keep audit JSON and DB rows concise.
_SITE_CAPS: dict[str, int] = {
    "host": 25,
    "delegated": 15,
    "indirect": 25,
    "guest": 5,
}

# ------------------------------------------------------------------------------
# Compiled per-line bounded patterns (all O(line_len), no nested quantifiers)
# ------------------------------------------------------------------------------

# Loop openers
_RE_BRACE_LOOP = re.compile(r"\b(?:for|while)\s{0,8}\(|\bfor\b[^;{\n]{0,120}\{|\bloop\s{0,8}\{|\bdo\s{0,8}\{")
_RE_INDENT_LOOP = re.compile(r"^\s{0,80}(?:async\s{1,8})?(?:for|while)\b")
_RE_WINDOW_LOOP = re.compile(r"\b(?:while|loop|for|until)\b")

# HOST: event demultiplexers (inside a loop)
_RE_STRONG_DEMUX = re.compile(
    r"\b(?:"
    r"epoll_p?wait|kevent6?4?|kqueue|ppoll|pselect"
    r"|io_uring_wait_cqe|io_uring_submit_and_wait"
    r"|GetQueuedCompletionStatus(?:Ex)?"
    r"|MsgWaitForMultipleObjects(?:Ex)?"
    r"|WaitForMultipleObjects(?:Ex)?"
    r"|uv__io_poll|port_getn"
    r")\s{0,8}\("
)
_RE_POSIX_DEMUX = re.compile(r"(?<![.\w>])(?:select|poll)\s{0,8}\(")
_RE_SINGLE_FD_POLL = re.compile(r"(?<![.\w>])poll\s{0,8}\([^,\n]{1,60},\s{0,8}1\s{0,8},")
# Waits that cannot choose between sources (#12328): a one-slot event buffer (`epoll_wait(.., &ev, 1, ..)`,
# `port_getn(.., &pe, 1, ..)`), a `select` on a single `fd + 1`, and a `kevent` that only submits changes (no output
# list). Typical of connect/EINTR-retry waits and changelist flushes.
_RE_ONE_SLOT_WAIT = re.compile(r"\b(?:epoll_p?wait|port_getn)\s{0,8}\([^,\n]{1,60},[^,\n]{1,60},\s{0,8}1\s{0,8},")
# Split into pieces only so no one source literal looks like an encoded blob to the X-Ray entropy check.
_RE_SINGLE_FD_SELECT = re.compile(
    r"(?<![.\w>])select\s{0,8}\(\s{0,8}"
    r"(?![^,\n]{0,40}(?:max|high|top|nfds|n_fds))"
    r"[\w.\[\]>-]{1,40}\s{0,8}\+\s{0,8}1\s{0,8},"
)
# `select` as a sleep: no descriptors at all, only a time (#12433).
_RE_SELECT_SLEEP = re.compile(
    r"(?<![.\w>])select\s{0,8}\([^,\n]{1,40}(?:,\s{0,8}(?:NULL|nullptr|0|\(fd_set\s{0,4}\*\)\s{0,4}0)\s{0,8}){3},"
)
_RE_FD_SET = re.compile(r"\bFD_SET\s{0,8}\(\s{0,8}([^,\n]{1,80}?)\s{0,8},")
_FD_SET_WINDOW = 40
_RE_KEVENT_CHANGES_ONLY = re.compile(
    r"\bkevent6?4?\s{0,8}\([^;\n]{1,120},\s{0,8}(?:NULL|nullptr|0)\s{0,8},\s{0,8}0\s{0,8},\s{0,8}(?:NULL|nullptr|0)\s{0,8}\)"
)
# A Nim `poll()` is the runtime's own loop only under an unconditional `while true`; `while not fut.finished: poll()`
# and `for i in 0..<10: poll()` drive someone else's loop until a condition holds.
_RE_UNCONDITIONAL_LOOP = re.compile(r"^\s{0,80}while\s{1,8}(?:true|1)\s{0,8}:")
_RE_SELECTOR_DEMUX = re.compile(r"\b(?:selector|poller|epoll|kqueue|select)\.(?:select|selectNow|poll|wait)\s{0,8}\(")
_RE_RUST_SELECT = re.compile(r"\b(?:tokio::select!|futures::select!|select!)\s{0,8}\{")
_RE_GO_SELECT_OPEN = re.compile(r"\bselect\s{0,8}\{")
_RE_GO_CASE = re.compile(r"^\s{0,80}case\b")

# What a `select` arm brings in (#12328). Only arms that bring in *work* make a loop an arbiter: a cancellation signal,
# a timeout or a ticker chooses nothing. Go arms are read from the channel expression after `<-`.
_RE_GO_RECV = re.compile(r"<-\s{0,8}([^:\n]{1,80}?)\s{0,8}:(?!=)")
_RE_GO_CALL_ARGS = re.compile(r"\([^()\n]{0,60}\)")
_RE_IDENT = re.compile(r"[A-Za-z_]\w{0,60}")
_RE_GO_DONE_CALL = re.compile(r"\.Done\s{0,8}\(\s{0,8}\)\s{0,8}$")
_RE_GO_TIMER_CALL = re.compile(r"\b(?:After|AfterFunc|Tick|NewTimer|NewTicker)\b|\.C\s{0,8}$")
_RE_STOP_NAME = re.compile(
    r"(?:done|quit|stop|stopped|shutdown|exit|exiting|closing|closed|close|cancel|cancelled|canceled|abort|term"
    r"|die|dying|kill|finish|finished|halt|interrupt|sig|sigs|signal|signals|sigint|sigterm)(?:c|ch|chan|channel)?"
)
_RE_TIMER_NAME = re.compile(r"\w{0,30}(?:tick|timer|ticker|clock|after|timeout|deadline|heartbeat)\w{0,10}")
_RE_RUST_ARM = re.compile(r"=>")
_RE_RUST_STOP = re.compile(
    r"\bcancell?ed\b|\bcancel|\bshutdown|\bstop|\bquit|\bdone\b|\bctrl_c|\bsignal|\bterm\b|\bkill|\babort"
)
_RE_RUST_TIMER = re.compile(
    r"\.tick\s{0,8}\(|\bsleep(?:_until)?\s{0,8}\(|\btimeout\w{0,8}\s{0,8}\(|\binterval\b|\bdeadline\b|\bticker\b|\btimer\b"
)

# The wait may sit in a function the loop calls (redis `aeMain` -> `aeProcessEvents` -> `aeApiPoll` -> `epoll_wait`, #12433).
# The names are only candidates: `resolve_indirect_loops` needs a real wait at the end of the calls.
_RE_LOOP_CALL = re.compile(r"\b([A-Za-z_]\w{0,80})\s{0,8}\(")
_RE_ONE_SLOT_ARGS = re.compile(r"[^,()\n]{1,60},\s{0,8}1\s{0,8},")
_RE_LOOP_CALL_NAME = re.compile(r"event|poll|wait|dispatch|iterat|once|select|reactor|loop", re.IGNORECASE)
_NOT_CALLS = frozenset({"if", "for", "while", "switch", "return", "sizeof", "defined", "do", "else", "select", "poll"})
_INDIRECT_ROLE = "indirect"
_WAIT_OUTSIDE_LOOP = "wait_outside_loop"
_LOOP_CALL = "loop_call"
VIA_CALL_KIND = "event_demux_via_call"
_INDIRECT_HOPS = 3

# A scheduler choosing among its own ready queues: `for (queue in readyQueues)` inside its loop (okhttp `TaskRunner`).
_RE_READY_QUEUE_SCAN = re.compile(
    r"\bfor\s{0,4}\(?\s{0,4}(?:\w{1,40}\s{1,4}){1,3}(?:in|of|:)\s{1,4}"
    r"(?:\w{1,20}\.)?_?(?:ready|run|runnable)_?(?:queues?|list|tasks?)\b",
    re.IGNORECASE,
)

# A popped heap item only counts as dispatched if it is then run. Top-k and graph searches (Dijkstra) pop and read.
_RE_HEAP_POP = re.compile(r"\b(?:heapq\.heappop|heap\.Pop)\s{0,8}\(")
_RE_HEAP_POP_CALLED = re.compile(
    r"\b(?:heapq\.heappop|heap\.Pop)\s{0,8}\([^()\n]{0,60}\)\s{0,8}(?:\[\s{0,4}\d{1,2}\s{0,4}\]|\.\(\*?\w{1,40}\))?\s{0,8}(?:\(|\.\w{1,30}\s{0,8}\()"
)
_RE_ASSIGN_LHS = re.compile(
    r"^\s{0,80}(?:(?:var|let|const|auto)\s{1,8})?"
    r"([A-Za-z_]\w{0,40}(?:\s{0,4},\s{0,4}[A-Za-z_]\w{0,40}){0,4})\s{0,4}(?::=|=)(?!=)"
)
_RUN_VERBS = r"(?:run|execute|exec|dispatch|submit|resume|fire|invoke|call|step|fn|func|callback|cb|start)"
_HEAP_POP_WINDOW = 8

# HOST: custom-ordered run-queue / ready-set / timer-heap drain (inside a loop)
_RE_CUSTOM_QUEUE_CALL = re.compile(
    r"\b(?:"
    r"heapq\.heappop|heap\.Pop"
    r"|uv__run_timers|uv__run_pending|uv__run_idle|uv__run_prepare|uv__run_check|uv__next_timeout"
    r"|pick_next_task|select_next_task|next_runnable|dequeue_ready|drain_ready"
    r"|pop_ready|schedule_next|dispatch_next|run_next_task"
    r")\s{0,8}\("
)
_RE_NAMED_READY_QUEUE_POP = re.compile(
    r"\b(?:timer_?heap|ready_?queue|run_?queue|run_?list|ready_?list|ready_?set"
    r"|task_?queue|sched_?queue|priority_?queue|prio_?queue|wait_?queue|delay_?queue)"
    r"\b[^;\n]{0,60}"
    r"\.(?:pop|poll|dequeue|take|remove|shift|pop_min|pop_front|next)\s{0,8}\("
)

# HOST: explicit tick / step / poll-once dispatch loop
_RE_TICK_STEP_IN_LOOP = re.compile(
    r"\b(?:"
    r"run_once|poll_once|poll_events|process_events|dispatch_events|dispatch_once"
    r"|advance_tick|step_simulation|step_frame|tud_task|tuh_task"
    r")\s{0,8}\("
)

# HOST: repo-defined cooperative / executive yield points
# `swapcontext` / `makecontext` switch between a program's own contexts, so a call is evidence. The others are the host's
# yield: calling one (a spinlock's `sched_yield()`) is being a guest, and only defining one makes the repo the host (#12433).
_RE_DEFINED_YIELD = re.compile(
    r"\b(?:swapcontext|makecontext)\s{0,8}\("
    r"|^\s{0,20}#\s{0,8}define\s{1,8}(?:taskYIELD|portYIELD|osThreadYield|k_yield|sched_yield)\s{0,8}\("
    r"|^\s{0,20}(?:(?:static|extern|inline|void|int|osStatus_t|__syscall)\s{1,8}){1,4}"
    r"(?:osThreadYield|k_yield|sched_yield)\s{0,8}\([^;\n]{0,80}$"
)
_RE_YIELD_DEF = re.compile(
    r"\b(?:def|fn|func|void|int)\s{1,8}(?:yield_to_scheduler|scheduler_yield|task_yield|coro_yield|fiber_yield|coop_yield)\s{0,8}\("
)
_RE_AGC_EXECUTIVE = re.compile(r"\b(?:NEWJOB|CHANG1|WAITLIST|FINDVAC|NOVAC|TASKOVER|ENDOFJOB)\b")

# DELEGATED: framework / runtime event-loop delegation (explicitly NOT host)
_DELEGATED_PATTERNS: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\basyncio\.run\s{0,8}\("), "asyncio.run", "asyncio"),
    (re.compile(r"\.(?:run_forever|run_until_complete)\s{0,8}\("), "loop.run_forever", "asyncio"),
    (re.compile(r"\buvicorn\.run\s{0,8}\("), "uvicorn.run", "uvicorn/asgi"),
    (re.compile(r"\b(?:trio|anyio|curio)\.run\s{0,8}\("), "structured_async.run", "trio/anyio"),
    (re.compile(r"\breactor\.run\s{0,8}\("), "reactor.run", "twisted"),
    (re.compile(r"\bIOLoop\.current\(\)\.start\s{0,8}\("), "IOLoop.start", "tornado"),
    (re.compile(r"\bserve_forever\s{0,8}\("), "serve_forever", "stdlib-server"),
    (re.compile(r"\bapp\.run\s{0,8}\("), "app.run", "flask/wsgi"),
    (re.compile(r"\brun_simple\s{0,8}\("), "run_simple", "werkzeug/wsgi"),
    (
        re.compile(r"\b(?:app|server|fastify|koa|httpServer|httpsServer)\.listen\s{0,8}\("),
        "server.listen",
        "node-http/express",
    ),
    (re.compile(r"\bhttp\.createServer\s{0,8}\("), "http.createServer", "node-http"),
    (re.compile(r"\b(?:Deno|Bun)\.serve\s{0,8}\("), "runtime.serve", "deno/bun"),
    (re.compile(r"\bhttp\.ListenAndServe(?:TLS)?\s{0,8}\("), "http.ListenAndServe", "go-net-http"),
    (re.compile(r"\.ListenAndServe(?:TLS|QUIC)?\s{0,8}\("), "server.ListenAndServe", "go-net-http"),
    (re.compile(r"#\[(?:tokio|actix_web|async_std)::main\b"), "#[async::main]", "rust-async"),
    (re.compile(r"\b(?:axum::serve|HttpServer::new)\s{0,8}\("), "rust_http.serve", "rust-http"),
    (re.compile(r"\.block_on\s{0,8}\("), "runtime.block_on", "rust-async"),
    (re.compile(r"\bSpringApplication\.run\s{0,8}\("), "SpringApplication.run", "spring"),
    (re.compile(r"\b(?:NioEventLoopGroup|EpollEventLoopGroup|ServerBootstrap)\b"), "Netty.EventLoopGroup", "netty"),
    (re.compile(r"\bVertx\.vertx\s{0,8}\("), "Vertx.vertx", "vertx"),
    (re.compile(r"\bHttpServer\.create\s{0,8}\("), "HttpServer.create", "jdk-http"),
    (
        re.compile(r"\b(?:WebApplication\.CreateBuilder|Host\.CreateDefaultBuilder)\s{0,8}\("),
        "dotnet.CreateBuilder",
        "aspnetcore/dotnet",
    ),
    (re.compile(r"\bcowboy:start_(?:clear|tls)\s{0,8}\("), "cowboy:start", "cowboy"),
    (re.compile(r"\bPlug\.Cowboy\b"), "Plug.Cowboy", "plug/cowboy"),
    (
        re.compile(r"\b(?:gen_server:start_link|GenServer\.start_link)\s{0,8}\("),
        "GenServer.start_link",
        "erlang/elixir-otp",
    ),
    (re.compile(r"\b(?:event_base_dispatch|event_base_loop)\s{0,8}\("), "event_base_dispatch", "libevent"),
    (re.compile(r"\bg_main_loop_run\s{0,8}\("), "g_main_loop_run", "glib"),
    (re.compile(r"\bio_context\.run\s{0,8}\("), "io_context.run", "boost.asio"),
    (re.compile(r"\bQ(?:Core)?Application::exec\s{0,8}\("), "QApplication::exec", "qt"),
    (re.compile(r"\bRack::Handler\b"), "Rack::Handler", "rack"),
)

# GUEST: handler / route / listener registration & runtime async chains
_RE_GUEST_HANDLER = re.compile(
    r"\baddEventListener\s{0,8}\("
    r"|\b(?:app|router|mux)\.(?:get|post|put|delete|patch|use|handle|HandleFunc|Handle|GET|POST|PUT|DELETE)\s{0,8}\("
    r"|\bhttp\.Handle(?:Func)?\s{0,8}\("
    r"|\bfunc\s{0,8}\([^)\n]{1,60}\)\s{0,8}ServeHTTP\s{0,8}\("
    r"|@(?:app|router|bp|blueprint)\.(?:route|get|post|put|delete|patch|websocket|on_event|middleware)\s{0,8}\("
    r"|@(?:GetMapping|PostMapping|PutMapping|DeleteMapping|RequestMapping|EventListener)\b"
    r"|\[Http(?:Get|Post|Put|Delete|Patch)\b"
    r"|\b(?:on_event|register_handler|add_listener|add_handler)\s{0,8}\("
    r"|\bsignal\.signal\s{0,8}\("
    r"|\batexit\.register\s{0,8}\("
)
_RE_GUEST_ASYNC = re.compile(
    r"\basync\s{1,8}(?:def|fn|function)\b"
    r"|\bawait\s{1,8}[A-Za-z_]"
    r"|\.then\s{0,8}\("
    r"|\b(?:asyncio\.gather|Promise\.(?:all|race|any|allSettled)|Task\.When(?:All|Any)|CompletableFuture)\b"
)

# Literal prefilter: every pattern that emits a site needs at least one of these substrings on its line, so a file
# without any has no sites, and a line without any only has to keep the loop context up to date. Most files stop
# here. `test_prefilter_covers_every_pattern` derives each pattern's alternatives and fails if one is missing.
# fmt: off
_SITE_LITERALS: tuple[str, ...] = (
    # host
    "poll", "select", "kevent", "kqueue", "io_uring_", "GetQueuedCompletionStatus",
    "WaitForMultipleObjects", "uv__", "port_getn",
    "heappop", "heap.Pop", "pick_next_task", "next_runnable", "dequeue_ready", "drain_ready",
    "pop_ready", "schedule_next", "dispatch_", "run_next_task",
    "heap", "queue", "run_list", "runlist", "ready",
    "run_once", "process_events", "Queue", "wait", "Wait", "event", "Event", "Poll", "Loop", "loop", "Dispatch",
    "Iterat", "iterat", "Once", "once", "Select", "reactor", "runnable", "Ready", "Run", "advance_tick", "step_simulation", "step_frame",
    "tud_task", "tuh_task",
    "swapcontext", "makecontext", "YIELD", "ThreadYield", "_yield", "yield_to_scheduler",
    # delegated
    "asyncio.run", "run_forever", "run_until_complete", "uvicorn.run",
    "trio.run", "anyio.run", "curio.run", "reactor.run", "IOLoop.current",
    "serve_forever", "app.run", "run_simple", ".listen", "http.createServer",
    "Deno.serve", "Bun.serve", "ListenAndServe", "::main", "axum::serve", "HttpServer::new",
    ".block_on", "SpringApplication.run", "EventLoopGroup", "ServerBootstrap", "Vertx.vertx",
    "HttpServer.create", "WebApplication.CreateBuilder", "Host.CreateDefaultBuilder",
    "cowboy:start_", "Plug.Cowboy", "start_link", "event_base_", "g_main_loop_run",
    "io_context.run", "Application::exec", "Rack::Handler",
    # guest
    "addEventListener", "app.", "router.", "mux.", "http.Handle", "ServeHTTP",
    "@bp.", "@blueprint.", "Mapping", "@EventListener", "[Http",
    "on_event", "register_handler", "add_listener", "add_handler",
    "signal.signal", "atexit.register",
    "async", "await", ".then", "Promise.", "Task.When", "CompletableFuture",
)
# fmt: on
_AGC_LITERALS: tuple[str, ...] = ("NEWJOB", "CHANG1", "WAITLIST", "FINDVAC", "NOVAC", "TASKOVER", "ENDOFJOB")
_BRACE_LOOP_LITERALS: tuple[str, ...] = ("for", "while", "loop", "do")

# A quoted run on one line, closed or not. Every part after the opening quote is optional, so it never backtracks.
_RE_QUOTED = re.compile(r"""["](?:[^"\\]|\\.?)*+("?)|['](?:[^'\\]|\\.?)*+('?)""", re.DOTALL)


def _blank_quoted(m: re.Match[str]) -> str:
    text = m.group(0)
    close = m.group(1) or m.group(2) or ""
    return text[0] + " " * (len(text) - 1 - len(close)) + close


def _mask_line_strings(line: str) -> str:
    """Single-pass O(N) masker for quoted string literals on a single line.

    Replaces characters inside `"..."` and `'...'` with spaces so keywords
    inside string literals never emit false-positive dispatch-role sites.
    """
    if '"' not in line and "'" not in line:
        return line
    return _RE_QUOTED.sub(_blank_quoted, line)


def _short_construct(raw: str, max_len: int = 48) -> str:
    cleaned = " ".join(raw.strip().split())
    if len(cleaned) > max_len:
        return cleaned[: max_len - 1] + "…"
    return cleaned


def _count_arm(entry: list[int], kind: str) -> None:
    """Add one `select` arm to its tracker entry [line, depth, work, stops, timers]."""
    if kind != "none":
        entry[{"work": 2, "stop": 3, "timer": 4}[kind]] += 1


def _go_arm_kind(line: str) -> str:
    """Classify one Go `case` line of a `select` as work, stop (cancellation) or timer (timeout / ticker)."""
    m = _RE_GO_RECV.search(line)
    if not m:
        return "work"
    head = line[: m.start()].strip()
    if head != "case" and not head.endswith("="):
        return "work"  # `case ch <- v:` is a send: the loop is choosing where output goes
    chan = m.group(1).strip()
    if _RE_GO_DONE_CALL.search(chan):
        return "stop"
    if _RE_GO_TIMER_CALL.search(chan):
        return "timer"
    idents = _RE_IDENT.findall(_RE_GO_CALL_ARGS.sub("", chan))
    last = idents[-1].lower() if idents else ""
    if _RE_STOP_NAME.fullmatch(last):
        return "stop"
    if _RE_TIMER_NAME.fullmatch(last):
        return "timer"
    return "work"


def _rust_arm_kind(line: str) -> str:
    """Classify one `pattern = future => body` arm of a Rust `select!` as work, stop, timer or none (`else`)."""
    head = line.split("=>", 1)[0].strip().lower()
    if head.startswith("else") or head.startswith("default") or not head:
        return "none"  # the fallback arm is neither work nor a stop signal
    if _RE_RUST_STOP.search(head):
        return "stop"
    if _RE_RUST_TIMER.search(head):
        return "timer"
    return "work"


def extract_dispatch_role_sites(lang_id: str, code_stream: str) -> list[dict[str, Any]]:
    """Extract per-file guest/host/delegated evidence sites from a PRISM code stream.

    Returns a flat list of dicts in source order:
        {"role": str, "kind": str, "construct": str, "runtime": str | None, "line": int}
    """
    lang = (lang_id or "").lower()
    if not code_stream or lang in _NON_CODE_LANGS:
        return []
    present = tuple(k for k in (_AGC_LITERALS if lang in _AGC_LANGS else _SITE_LITERALS) if k in code_stream)
    if not present:
        return []
    lines = code_stream.splitlines()
    is_candidate = [any(k in ln for k in present) for ln in lines]
    # Nothing after the last candidate line can emit, except a Go `select` that is still open.
    last_candidate = max((i for i, hit in enumerate(is_candidate, start=1) if hit), default=0)

    sites: list[dict[str, Any]] = []
    counts: Counter[tuple[str, str]] = Counter()

    def _emit(role: str, kind: str, construct: str, line_no: int, runtime: str | None = None) -> None:
        cap = _SITE_CAPS.get(role, 10)
        if counts[(role, kind)] >= cap:
            return
        counts[(role, kind)] += 1
        sites.append(
            {
                "role": role,
                "kind": kind,
                "construct": _short_construct(construct),
                "runtime": runtime,
                "line": line_no,
            }
        )

    line_offsets: list[int] = []

    def _emit_indirect(line: str, line_no: int, in_loop: bool) -> None:
        """Note a wait outside any loop, or a call in an open-ended loop that may lead to one (#12433)."""
        if not in_loop:
            wait = _RE_STRONG_DEMUX.search(line) or _RE_POSIX_DEMUX.search(line)
            one_source = _RE_ONE_SLOT_WAIT.search(line) or _RE_KEVENT_CHANGES_ONLY.search(line)
            if (
                wait
                and "kqueue" not in wait.group(0)
                and not one_source
                and not _is_single_source_wait(line, lines, line_no)
            ):
                _emit(_INDIRECT_ROLE, _WAIT_OUTSIDE_LOOP, wait.group(0).rstrip("(").strip(), line_no)
            return
        for call in _RE_LOOP_CALL.finditer(line):
            name = call.group(1)
            if name in _NOT_CALLS or not _RE_LOOP_CALL_NAME.search(name) or _RE_STRONG_DEMUX.match(call.group(0)):
                continue
            if _RE_ONE_SLOT_ARGS.match(line, call.end()):  # `Curl_poll(pfd, 1, 1000)`: one source
                continue
            if not line_offsets:
                line_offsets.extend([0, *(i + 1 for i, ch in enumerate(code_stream) if ch == "\n")])
            if paces_loop(code_stream, line_offsets[line_no - 1] + call.start()):
                _emit(_INDIRECT_ROLE, _LOOP_CALL, name, line_no)

    use_indent = lang in _INDENT_LOOP_LANGS
    use_window = lang in _WINDOW_LOOP_LANGS
    is_c_like = lang in _C_LIKE_DEMUX_LANGS
    is_go = lang in _GO_LANGS
    is_rust = lang == "rust"
    track_select = is_go or is_rust
    is_agc = lang in _AGC_LANGS

    # Loop-context state
    brace_depth = 0
    loop_depths: list[int] = []
    pending_brace_loop = False
    loop_indents: list[int] = []
    loop_headers: list[str] = []
    window_remaining = 0

    # Go `for { select { case ... } }` and Rust `loop { select! { arm => ... } }` tracker:
    # [select_line_no, select_body_depth, work_arms, stop_arms, timer_arms]
    go_select_stack: list[list[int]] = []
    # Heap pops waiting to see whether the popped item is run: (line_no, construct, run-pattern, last_line)
    pending_pops: list[tuple[int, str, re.Pattern[str], int]] = []

    for line_no, raw_line in enumerate(lines, start=1):
        if line_no > last_candidate and not go_select_stack and not pending_pops:
            break
        if not raw_line or not raw_line.strip():
            continue
        if len(raw_line) > _MAX_LINE_LEN:
            raw_line = raw_line[:_MAX_LINE_LEN]

        line = _mask_line_strings(raw_line)
        stripped = line.lstrip()
        indent = len(line) - len(stripped)

        outer_loop = bool(loop_depths or loop_indents)  # a loop opened before this line

        # --- Update loop context ---
        if use_indent:
            while loop_indents and indent <= loop_indents[-1]:
                loop_indents.pop()
                loop_headers.pop()
            in_loop = bool(loop_indents)
            if _RE_INDENT_LOOP.match(line):
                loop_indents.append(indent)
                loop_headers.append(line)
                in_loop = True
        elif use_window:
            if _RE_WINDOW_LOOP.search(line):
                window_remaining = 40
            in_loop = window_remaining > 0
            if window_remaining > 0:
                window_remaining -= 1
        else:
            opens = line.count("{")
            closes = line.count("}")
            if pending_brace_loop and opens > 0:
                loop_depths.append(brace_depth + 1)
                pending_brace_loop = False
            elif pending_brace_loop and stripped and not stripped.startswith("{"):
                # Single-statement loop body without braces: active for this line only
                pending_brace_loop = False
                in_loop = True
            else:
                in_loop = bool(loop_depths)

            if any(k in line for k in _BRACE_LOOP_LITERALS) and _RE_BRACE_LOOP.search(line):
                in_loop = True
                if opens > 0:
                    loop_depths.append(brace_depth + 1)
                else:
                    pending_brace_loop = True

            # Track Go / Rust select blocks inside a loop, and what each arm brings in
            if track_select:
                if in_loop and (_RE_RUST_SELECT if is_rust else _RE_GO_SELECT_OPEN).search(line):
                    go_select_stack.append([line_no, brace_depth + 1, 0, 0, 0])
                elif go_select_stack and go_select_stack[-1][1] == brace_depth:
                    if is_go and _RE_GO_CASE.match(line):
                        _count_arm(go_select_stack[-1], _go_arm_kind(line))
                    elif is_rust and _RE_RUST_ARM.search(line):
                        _count_arm(go_select_stack[-1], _rust_arm_kind(line))

            brace_depth = max(0, brace_depth + opens - closes)
            while loop_depths and brace_depth < loop_depths[-1]:
                loop_depths.pop()
            if track_select:
                while go_select_stack and brace_depth < go_select_stack[-1][1]:
                    sel_line, _sel_depth, work, stops, timers = go_select_stack.pop()
                    if work >= 2:
                        what = "arms" if is_rust else "cases"
                        _emit("host", "event_demux_loop", f"for+select({work} {what})", sel_line)
                    elif work == 1 and stops + timers:
                        _emit("guest", "worker_loop", "for+select(1 input + stop/timeout)", sel_line)
                    elif timers:
                        _emit("guest", "ticker_loop", "for+select(timer)", sel_line)

        # A popped heap item that is run later makes the pop a dispatch; one that is only read does not.
        if pending_pops:
            still_waiting = []
            for pop in pending_pops:
                if pop[2].search(line):
                    _emit("host", "custom_queue_drain", pop[1], pop[0])
                elif line_no < pop[3]:
                    still_waiting.append(pop)
            pending_pops = still_waiting

        if not is_candidate[line_no - 1]:
            continue

        # --- HOST evidence ---
        if is_agc:
            m_agc = _RE_AGC_EXECUTIVE.search(line)
            if m_agc:
                _emit("host", "defined_yield_point", m_agc.group(0), line_no)
            continue

        if in_loop:
            if outer_loop and (m_ready := _RE_READY_QUEUE_SCAN.search(line)):
                _emit("host", "custom_queue_drain", m_ready.group(0).strip(), line_no)
            m_demux = _RE_STRONG_DEMUX.search(line)
            if m_demux and (_RE_ONE_SLOT_WAIT.search(line) or _RE_KEVENT_CHANGES_ONLY.search(line)):
                m_demux = None
            if m_demux:
                _emit("host", "event_demux_loop", m_demux.group(0).rstrip("(").strip(), line_no)
            elif is_c_like and (m_posix := _RE_POSIX_DEMUX.search(line)):
                single_fd = _is_single_source_wait(line, lines, line_no)
                nim_one_shot = lang == "nim" and not (loop_headers and _RE_UNCONDITIONAL_LOOP.match(loop_headers[-1]))
                if not (single_fd or nim_one_shot):
                    _emit("host", "event_demux_loop", m_posix.group(0).rstrip("(").strip(), line_no)
            elif m_sel := _RE_SELECTOR_DEMUX.search(line):
                _emit("host", "event_demux_loop", m_sel.group(0).rstrip("(").strip(), line_no)

            m_q = _RE_CUSTOM_QUEUE_CALL.search(line)
            if m_q and _RE_HEAP_POP.match(m_q.group(0)):
                construct = m_q.group(0).rstrip("(").strip()
                m_lhs = _RE_ASSIGN_LHS.match(line)
                if _RE_HEAP_POP_CALLED.search(line):
                    _emit("host", "custom_queue_drain", construct, line_no)
                elif m_lhs:
                    names = [n for n in re.split(r"\s{0,4},\s{0,4}", m_lhs.group(1)) if n != "_"]
                    if names:
                        alt = "|".join(re.escape(n) for n in names)
                        run_pat = re.compile(
                            rf"\b(?:{alt})\s{{0,4}}\(|\b(?:{alt})\.\w{{0,12}}{_RUN_VERBS}\w{{0,12}}\s{{0,4}}\("
                            rf"|\b(?:{alt})\s{{0,4}}\[\s{{0,4}}\d{{1,2}}\s{{0,4}}\]\s{{0,4}}\("
                            rf"|\b\w{{0,16}}{_RUN_VERBS}\w{{0,12}}\s{{0,4}}\([^()\n]{{0,60}}\b(?:{alt})\b",
                            re.IGNORECASE,
                        )
                        pending_pops.append((line_no, construct, run_pat, line_no + _HEAP_POP_WINDOW))
            elif m_q:
                _emit("host", "custom_queue_drain", m_q.group(0).rstrip("(").strip(), line_no)
            elif m_nq := _RE_NAMED_READY_QUEUE_POP.search(line):
                _emit("host", "custom_queue_drain", m_nq.group(0).rstrip("(").strip(), line_no)

            m_tick = _RE_TICK_STEP_IN_LOOP.search(line)
            if m_tick:
                _emit("host", "tick_step_loop", m_tick.group(0).rstrip("(").strip(), line_no)

        if is_c_like and lang in _INDIRECT_LANGS:
            _emit_indirect(line, line_no, in_loop)

        m_yield = _RE_DEFINED_YIELD.search(line) or _RE_YIELD_DEF.search(line)
        if m_yield:
            _emit("host", "defined_yield_point", m_yield.group(0).rstrip("(").strip(), line_no)

        # --- DELEGATED evidence (explicitly NOT host) ---
        for pat, label, runtime in _DELEGATED_PATTERNS:
            if pat.search(line):
                _emit("delegated", "runtime_delegation", label, line_no, runtime=runtime)
                break

        # --- GUEST evidence ---
        m_gh = _RE_GUEST_HANDLER.search(line)
        if m_gh:
            _emit("guest", "handler_registration", m_gh.group(0).rstrip("(").strip(), line_no)
        else:
            m_ga = _RE_GUEST_ASYNC.search(line)
            if m_ga:
                _emit("guest", "runtime_async", m_ga.group(0).rstrip("(").strip(), line_no)

    sites.sort(key=lambda s: (s["line"], s["role"], s["kind"]))
    return sites


def _is_single_source_wait(line: str, lines: list[str], line_no: int) -> bool:
    """A `select` / `poll` that cannot choose between sources: one descriptor, or none (a sleep)."""
    if _RE_SINGLE_FD_POLL.search(line) or _RE_SINGLE_FD_SELECT.search(line) or _RE_SELECT_SLEEP.search(line):
        return True
    if "select" not in line:
        return False
    # The sets were filled just above: one descriptor, however many sets it is in (curl `tool_doswin.c`, #12433).
    above = lines[max(0, line_no - 1 - _FD_SET_WINDOW) : line_no]
    for back in range(len(above) - 1, -1, -1):
        if above[back].startswith("}"):  # the end of the function before this one
            above = above[back:]
            break
    sources = {m.group(1) for ln in above if "FD_SET" in ln for m in _RE_FD_SET.finditer(ln)}
    return len(sources) == 1 and "[" not in next(iter(sources))


def resolve_indirect_loops(parsed_files: list[dict[str, Any]]) -> int:
    """Add a host site where an open-ended loop calls a function that ends in a demultiplexing wait (#12433).

    A name leads to a wait only if every definition of it in the repo does: redis has one `aeApiPoll` per platform, and
    each one waits. Calls are followed `_INDIRECT_HOPS` deep. Safe to run again on restored files.
    """
    files = [f for f in parsed_files or () if (f.get("lang_id") or "").lower() in _INDIRECT_LANGS]
    waits: dict[str, str] = {}
    calls_of: dict[str, list[set[str]]] = {}
    direct: dict[str, list[str | None]] = {}
    loops: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for f in files:
        sites = [s for s in f.get("dispatch_role_sites") or () if s.get("kind") != VIA_CALL_KIND]
        if len(sites) != len(f.get("dispatch_role_sites") or ()):
            f["dispatch_role_sites"] = sites
        wait_sites = [s for s in sites if s.get("kind") == _WAIT_OUTSIDE_LOOP]
        loops.extend((f, s) for s in sites if s.get("kind") == _LOOP_CALL)
        # A site belongs to the last function that starts at or above it: the end line is not saved for a restored scan.
        starts = sorted(
            int(fn.get("start_line", 0) or 0)
            for fn in f.get("functions") or ()
            if isinstance(fn, dict) and not fn.get("is_synthetic_slice")
        )
        wait_in: dict[int, str] = {}
        for s in wait_sites:
            at = bisect.bisect_right(starts, int(s["line"])) - 1
            if at >= 0:
                wait_in.setdefault(starts[at], str(s["construct"]))
        for func in f.get("functions") or ():
            if not isinstance(func, dict) or func.get("is_synthetic_slice"):
                continue
            name = str(func.get("name") or "")
            direct.setdefault(name, []).append(wait_in.get(int(func.get("start_line", 0) or 0)))
            calls_of.setdefault(name, []).append({str(c) for c in func.get("calls_out_to") or ()})
    if not loops:
        return 0
    waits = {n: str(found[0]) for n, found in direct.items() if all(found)}
    for _hop in range(_INDIRECT_HOPS - 1):
        reached: dict[str, str] = {}
        for name, bodies in calls_of.items():
            if name in waits:
                continue
            leads = [next((c for c in sorted(b) if c in waits), None) for b in bodies]
            if all(leads):
                reached[name] = waits[str(leads[0])]
        if not reached:
            break
        waits.update(reached)
    added = 0
    for f, s in loops:
        wait = waits.get(str(s["construct"]))
        if wait is None:
            continue
        f["dispatch_role_sites"].append(
            {
                "role": "host",
                "kind": VIA_CALL_KIND,
                "construct": _short_construct(f"{s['construct']} -> {wait}"),
                "runtime": None,
                "line": s["line"],
            }
        )
        added += 1
    return added


def classify_file_dispatch_role(sites: list[dict[str, Any]]) -> str:
    """Classify a single file's dispatch role from its extracted sites.

    Returns one of: "host", "mixed", "guest", "delegated", "none".
    """
    roles = {s.get("role") for s in (sites or [])}
    has_host = "host" in roles
    has_delegated = "delegated" in roles
    has_guest = "guest" in roles
    if has_host and (has_delegated or has_guest):
        return "mixed"
    if has_host:
        return "host"
    if has_delegated:
        return "delegated"
    if has_guest:
        return "guest"
    return "none"


def _component_name(file_data: dict[str, Any]) -> str:
    """Best human-readable component name for a host file."""
    path = (file_data.get("path") or "").replace("\\", "/")
    if not path:
        return file_data.get("directory_group") or "__root__"
    parts = PurePosixPath(path).parts
    if len(parts) >= 3:
        return "/".join(parts[:2])
    if len(parts) == 2:
        return parts[0]
    return path


def classify_repo_dispatch_role(parsed_files: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute the repo-level guest/host/mixed classification with auditable evidence.

    Production files govern the classification (falling back to all files only
    when a repository has no production code files). Test-only host sites are
    still noted separately so a reader can inspect them without confusing a
    test harness for the repo's runtime architecture.
    """
    code_files = [f for f in (parsed_files or []) if (f.get("lang_id") or "").lower() not in _NON_CODE_LANGS]
    prod_files = [f for f in code_files if not is_non_production_path(f.get("path") or "")]
    scope_files = prod_files if prod_files else code_files
    used_test_fallback = not prod_files and bool(code_files)

    host_files: list[dict[str, Any]] = []
    guest_files: list[dict[str, Any]] = []
    delegated_files: list[dict[str, Any]] = []
    delegated_runtimes: set[str] = set()
    host_components_counter: Counter[str] = Counter()
    host_site_count = 0
    guest_site_count = 0
    delegated_site_count = 0
    evidence_sites: list[dict[str, Any]] = []

    for f in scope_files:
        sites = f.get("dispatch_role_sites") or []
        if not sites:
            continue
        path = f.get("path") or ""
        f_host = [s for s in sites if s.get("role") == "host"]
        f_del = [s for s in sites if s.get("role") == "delegated"]
        f_guest = [s for s in sites if s.get("role") == "guest"]

        if f_host:
            host_files.append(f)
            host_site_count += len(f_host)
            host_components_counter[_component_name(f)] += len(f_host)
            evidence_sites.extend(
                {
                    "path": path,
                    "role": "host",
                    "kind": s.get("kind"),
                    "construct": s.get("construct"),
                    "line": s.get("line", 0),
                }
                for s in f_host[:5]
            )
        if f_del:
            delegated_files.append(f)
            delegated_site_count += len(f_del)
            for s in f_del:
                if s.get("runtime"):
                    delegated_runtimes.add(str(s["runtime"]))
            evidence_sites.extend(
                {
                    "path": path,
                    "role": "delegated",
                    "kind": s.get("kind"),
                    "construct": s.get("construct"),
                    "runtime": s.get("runtime"),
                    "line": s.get("line", 0),
                }
                for s in f_del[:3]
            )
        if f_guest:
            guest_files.append(f)
            guest_site_count += len(f_guest)

    # Track host sites that appeared only in non-production files (for transparency)
    test_only_host_files = [
        f.get("path") or ""
        for f in code_files
        if is_non_production_path(f.get("path") or "")
        and any(s.get("role") == "host" for s in (f.get("dispatch_role_sites") or []))
    ]

    host_components = [comp for comp, _ in host_components_counter.most_common(10)]
    sorted_runtimes = sorted(delegated_runtimes)

    # --- Repo-level decision ---
    if not host_files:
        classification = "guest"
        if delegated_files:
            runtime_stance = "delegated"
        elif guest_files:
            runtime_stance = "reactive"
        else:
            runtime_stance = "passive"
    else:
        # Distinguish pure host vs mixed (a host component inside a guest/delegated codebase).
        non_host_active = len(
            {f.get("path") for f in guest_files}
            | {f.get("path") for f in delegated_files} - {f.get("path") for f in host_files}
        )
        if delegated_files:
            # Repo delegates to an external runtime AND contains its own host component(s).
            classification = "mixed"
            runtime_stance = "mixed_delegated"
        elif non_host_active > len(host_files) and len(host_files) < max(3, int(len(scope_files) * 0.25)):
            classification = "mixed"
            runtime_stance = "mixed_reactive"
        else:
            classification = "host"
            runtime_stance = "self_hosted"

    # Sort evidence sites deterministically (host first, then delegated, then path/line)
    role_rank = {"host": 0, "delegated": 1, "guest": 2}
    evidence_sites.sort(key=lambda s: (role_rank.get(s["role"], 9), s["path"], s["line"]))

    return {
        "classification": classification,
        "runtime_stance": runtime_stance,
        "delegated_runtimes": sorted_runtimes,
        "host_components": host_components,
        "host_file_count": len(host_files),
        "guest_file_count": len(guest_files),
        "delegated_file_count": len(delegated_files),
        "host_site_count": host_site_count,
        "guest_site_count": guest_site_count,
        "delegated_site_count": delegated_site_count,
        "production_files_evaluated": len(scope_files),
        "used_test_fallback": used_test_fallback,
        "test_only_host_file_count": len(test_only_host_files),
        "evidence_sites": evidence_sites[:30],
        "caveat": DELEGATION_CAVEAT,
    }
