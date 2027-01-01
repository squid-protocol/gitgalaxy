# ==============================================================================
# GitGalaxy Core: Call-Graph Yield Topology (#11522, Part of #11518)
#
# Joins the time-adjacent surrender signals (thread_sleeps, concurrency,
# sync_locks, lazy_evaluation, io) with the resolved function call graph
# (core/call_resolver.py + core/invocation_resolver.py + core/graph_engine.py)
# to answer:
#   1. Where are the surrender sites on the call graph?
#   2. Interruptible reach: which functions can be suspended mid-flight
#      (reach a surrender site along the call graph), and what are the
#      deepest interruptible subtrees?
#   3. Critical-section reach: which functions are reachable from a call made
#      while a lock is held, what are the widest critical-section reaches,
#      and where does a sleep or network/blocking I/O call sit inside a
#      critical section?
#   4. Yield-free regions: which call subtrees contain no surrender site
#      anywhere in them (and which of those have ambiguous dynamic dispatch)?
#
# Performance contract:
#   - Global reach flags (`is_interruptible`, `in_critical_section`) and
#     deepest-interruptible-subtree DP (Tarjan SCC condensation) are strictly
#     O(V + E) over the native CSR `GraphIndex`.
#   - Per-anchor reach-set walks (widest critical-section reach and yield-free
#     region sizing) are guarded by a deterministic `WorkBudget` (never
#     wall-clock time) so large graphs never blow the scan budget.
#
# Honest caveats carried in every report:
#   - Lock scope from regex is approximate: block-scoped guards (`with`,
#     `defer mu.Unlock()`, `synchronized`, C# `lock`, RAII guards) are
#     tractable (`scoped`); linear lock/unlock pairs in a straight-line block
#     are `paired_linear`; hand-rolled lock/unlock across branches or without a
#     tractable release is `unresolved` and is conservatively included in
#     critical-section reach rather than silently treated as not under a lock.
#   - Reach through an `ambiguous` call site (reusing call_resolver.py's
#     vocabulary) is unknown, not absent.
# ==============================================================================
from __future__ import annotations

import re
from collections import deque
from typing import Any

from gitgalaxy.core import agc_executive
from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS
from gitgalaxy.core.graph_engine import GraphIndex, WorkBudget, WorkBudgetExceeded

FunctionKey = tuple[str, str, int]  # (path, name, start_line)

# Surrender signals already extracted into per-function `hit_vector` by detector.py.
SURRENDER_SIGNALS: tuple[str, ...] = (
    "thread_sleeps",
    "concurrency",
    "sync_locks",
    "lazy_evaluation",
    "io",
)

# Apollo AGC assembly masks interrupts instead of taking a lock and yields by calling its Executive, so its lock
# scope and yield points come from `agc_executive`, not from the patterns below.
AGC_LANG = "agc_assembly"
YIELD_CALL = "yield_call"

# Latency-hazard signals inside a critical section (sleep or blocking/network I/O).
HAZARD_SLEEP_SIGNALS: tuple[str, ...] = ("thread_sleeps",)
HAZARD_NETWORK_IO_SIGNALS: tuple[str, ...] = ("io", "ipc_rpc_bridges")

# Deterministic edge-visit budget for per-anchor BFS walks (widest critical
# section reach + yield-free region sizing). Global O(V + E) flags always run.
DEFAULT_WORK_BUDGET = 2_000_000
TOP_K = 20

# Caveats carried in every repo summary / audit report.
AGC_MASK_CAVEAT = (
    "AGC assembly: a critical section is code run with interrupts masked (INHINT to RELINT), read in source order. "
    "Its reach stops at the first routine that lifts the mask or yields. A task the Waitlist starts also runs with "
    "interrupts masked; that is not counted here."
)
LOCK_SCOPE_CAVEAT = (
    "Lock scope from regex is approximate: block-scoped guards (with, defer Unlock, "
    "synchronized, C# lock, RAII guards) are tracked as 'scoped', straight-line "
    "lock/unlock pairs as 'paired_linear', and branching or unpaired acquisitions as "
    "'unresolved'. Unresolved scopes are conservatively included in critical-section "
    "reach rather than silently treated as not under a lock."
)
AMBIGUOUS_DISPATCH_CAVEAT = (
    "Reach through an 'ambiguous' call site (call_resolver.py vocabulary: unseen, "
    "nearest, tie, receiver, overload) is unknown, not absent. Yield-free regions "
    "containing ambiguous call sites are flagged as 'ambiguous' rather than clean."
)

# ------------------------------------------------------------------------------
# Intra-function lock-scope extraction (Phase 2, sync_locks > 0 functions only)
# ------------------------------------------------------------------------------
# All patterns below are linear-time: a repeat that can start anywhere is bounded
# (`{0,N}`), since an unbounded one is quadratic under `search` even when it never
# nests. `tests/tools/redos_recheck.py` checks this.

# Python: `with <lock_expr>:` or `async with <lock_expr>:`
# The pattern only finds the statement; `_python_with_header_end` walks to its colon (the header may
# hold brackets and span lines), then the lock-name check catches `_lock`, `my_mutex`, `self.sem`, etc.
_PY_WITH_RE = re.compile(r"^[ \t]{0,200}(?:async[ \t]{1,8})?with\b", re.MULTILINE)
_PY_WITH_HEADER_MAX = 4000
_PY_LOCK_EXPR_RE = re.compile(
    r"(?:lock|mutex|semaphore|condition|guard|acquire|(?<![a-z])(?:cond|mtx|mu|sem)(?![a-z]))",
    re.IGNORECASE,
)

# Go: `x.Lock()` / `x.RLock()` followed by `defer x.Unlock()` / `defer x.RUnlock()`
_GO_LOCK_RE = re.compile(r"(?<![A-Za-z0-9_.])([A-Za-z_][A-Za-z0-9_.]{0,200})\.(R?Lock)\s{0,8}\(\s{0,8}\)")
_GO_DEFER_UNLOCK_RE = re.compile(r"\bdefer[ \t]+([A-Za-z_][A-Za-z0-9_.]*)\.(R?Unlock)\s*\(\s*\)")

# Java / Kotlin / Scala: `synchronized` method modifier on header vs `synchronized (...) {` block
_JAVA_SYNC_METHOD_RE = re.compile(r"\bsynchronized\b[^{;\n]{0,400}\(")
# These only *find* the keyword; `_guarded_after_keyword` scopes it (nested parentheses, `{` on a
# later line, a braceless embedded statement), so no pattern here spans the guard expression.
_JAVA_SYNC_KEYWORD_RE = re.compile(r"\bsynchronized\b")
# Kotlin `g.withLock { }` and the `ReentrantReadWriteLock` extensions `rw.read { }` / `rw.write { }`.
_JVM_LOCK_LAMBDA_RE = re.compile(r"\.(?:withLock|withReadLock|withWriteLock)\b|\.(?:read|write)(?=[ \t]{0,8}\{)")

# C#: `lock (expr) { ... }` (also `{` on the next line, or one embedded statement)
_CS_LOCK_KEYWORD_RE = re.compile(r"(?<![.\w])lock\b")

# C++: RAII guards (`std::lock_guard`, `std::unique_lock`, `std::scoped_lock`, `std::shared_lock`, `QMutexLocker`, etc.)
_CPP_RAII_GUARD_RE = re.compile(
    r"\b(?:(?:std::)?(?:lock_guard|unique_lock|scoped_lock|shared_lock)|QMutexLocker|QReadLocker|QWriteLocker"
    r"|(?:absl::)?(?:MutexLock|ReaderMutexLock|WriterMutexLock|MutexLockMaybe))\b"
)

# Rust: `let [mut] _guard = expr.lock()` / `.read()` / `.write()` (RAII MutexGuard / RwLockGuard)
_RUST_RAII_GUARD_RE = re.compile(
    r"\blet[ \t]{1,8}(?:mut[ \t]{1,8})?[A-Za-z_][A-Za-z0-9_]{0,100}[ \t]{0,8}=[^\n;]{0,400}"
    r"\.(?:lock|try_lock|read|try_read|write|try_write)\s*\("
)

# Generic explicit lock acquisition and release tokens (for paired_linear / unresolved)
# Python uses `.acquire()` (and `with ...:`), whereas `.Lock()` / `.RLock()` in Python are
# constructors (`threading.Lock()`, `asyncio.Lock()`), not lock acquisitions.
_EXPLICIT_ACQUIRE_PY_RE = re.compile(r"\.(?:acquire|wait)\s*\(")
_EXPLICIT_ACQUIRE_RE = re.compile(
    r"(?:(?:\.|->|::|:)(?:acquire|lock|rlock|Lock|RLock|TryLock|lockInterruptibly|tryLock|readLock|writeLock|wait|Wait|WaitAsync|Enter|EnterReadLock|EnterWriteLock|EnterUpgradeableReadLock)\s*\("
    r"|\b(?:pthread_mutex_lock|pthread_rwlock_rdlock|objc_sync_enter|spin_lock(?:_irq|_irqsave|_bh)?|read_lock|write_lock"
    r"|mutex_lock(?:_interruptible|_killable)?|g_mutex_lock|g_rec_mutex_lock"
    r"|pthread_rwlock_wrlock|pthread_spin_lock|mtx_lock|sem_wait"
    r"|EnterCriticalSection|AcquireSRWLockExclusive"
    r"|AcquireSRWLockShared|Monitor\.Enter|WaitForSingleObject)\s*\()"
)
_EXPLICIT_RELEASE_RE = re.compile(
    r"(?:(?:\.|->|::|:)(?:release|unlock|runlock|Unlock|RUnlock|Exit|ExitReadLock|ExitWriteLock|ExitUpgradeableReadLock|Leave)\s*\("
    r"|\b(?:objc_sync_exit|spin_unlock(?:_irq|_irqrestore|_bh)?|read_unlock|write_unlock|mutex_unlock|g_mutex_unlock|g_rec_mutex_unlock"
    r"|pthread_mutex_unlock|pthread_rwlock_unlock|pthread_spin_unlock|mtx_unlock|sem_post|LeaveCriticalSection|ReleaseSRWLockExclusive|ReleaseSRWLockShared|Monitor\.Exit|ReleaseMutex)\s*\()"
)
# Lock constructs with no scoper here (Objective-C / Dart / Ruby / Swift / Nim / JS blocks, a bare
# `lock(x)`). Seeing one means "takes a lock, region unknown": `unresolved`, never `non_acquiring`
# (#12324). A definition (`fn lock(...)`) is not a use.
_UNSCOPED_LOCK_USE_RE = re.compile(
    r"\bsynchronized\b|\.synchronize\b|\bwithLock\b|\.runExclusive\b|\.sync[ \t]{0,8}\{|\bflock[ \t]{0,8}\("
    r"|(?<![.\w])(?<!\bfn )(?<!\bfunc )(?<!\bfun )(?<!\bdef )(?<!\bsub )(?<!\bvoid )(?<!\bfunction )lock[ \t]{0,8}\("
)
# Branching keywords between a paired lock and unlock (disqualifies straight-line pairing).
_BRANCH_BETWEEN_RE = re.compile(r"\b(?:if|else|switch|case|match|return|goto|throw|raise|break|continue)\b")

# Fallback direct-hazard patterns when language rules are not supplied (e.g. direct unit calls).
_FALLBACK_SLEEP_RE = re.compile(
    r"\b(?:sleep|usleep|nanosleep|msleep|Sleep|Thread\.sleep|time\.Sleep|tokio::time::sleep|asyncio\.sleep)\s*\("
)
_FALLBACK_NET_IO_RE = re.compile(
    r"\b(?:fetch|http\.Get|http\.Post|http\.Do|requests\.(?:get|post|put|delete|request)|urllib|urlopen|socket|connect|send|recv|Dial|DialContext|reqwest|Open|ReadFile|WriteFile)\s*\("
)

# ------------------------------------------------------------------------------
# Blocking sleep vs non-blocking timer/schedule-later classification (#12434)
# ------------------------------------------------------------------------------
# The `thread_sleeps` signal intentionally includes timer constructors and
# schedule-later calls (#8868). Those do not block the calling thread under a
# lock, so yield_topology filters them out when checking for blocking sleeps
# without altering any `thread_sleeps` signal rule.

# Go: real blocking sleeps / timer-channel receives.
_GO_BLOCKING_SLEEP_RE = re.compile(
    r"\btime\.Sleep\b"
    r"|<-[ \t]{0,8}time\.(?:After|Tick)\b"
    r"|<-[ \t]{0,8}[A-Za-z_][A-Za-z0-9_.]{0,120}\.C\b"
)
# Go: `ch := time.After(...)` / `ch = time.Tick(...)` followed later by `<-ch`.
_GO_TIMER_CHAN_ASSIGN_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]{0,60})[ \t]{0,8}:?=[ \t]{0,8}time\.(?:After|Tick)\b")

# Per-language non-blocking timer / schedule-later patterns present in `thread_sleeps`.
# Blanked out before re-testing `rules["thread_sleeps"]` so only real blocking sleeps remain.
_NON_BLOCKING_SLEEP_BY_LANG: dict[str, re.Pattern[str]] = {
    "python": re.compile(
        r"\bthreading\.Timer\b"
        r"|(?<!class )(?<!\.)\bTimer[ \t]{0,8}\("
        r"|\.call_(?:later|at)[ \t]{0,8}\("
        r"|\.enterabs[ \t]{0,8}\("
        r"|\.enter[ \t]{0,8}\([^,()\n]{1,60},[ \t]{0,8}\d{1,3}[ \t]{0,8},"
    ),
    "java": re.compile(r"\.[ \t]{0,8}(?:schedule|scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]{0,8}\("),
    "kotlin": re.compile(
        r"\.[ \t]{0,8}(?:schedule|scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]{0,8}\("
        r"|(?<![.\w])(?<!fun )(?:fixedRateTimer[ \t]{0,8}\(|timer[ \t]{0,8}\([^()\n]{0,120}\bperiod[ \t]{0,8}=)"
        # #12197: Handler, alarm and reactive timers return at once.
        r"|\b(?:postDelayed|postAtTime|send(?:Empty)?Message(?:Delayed|AtTime))[ \t]{0,8}\("
        r"|\bobject[ \t]{0,8}:[ \t]{0,8}CountDownTimer[ \t]{0,8}\("
        r"|(?<![\w.])ticker[ \t]{0,8}\("
        r"|\.(?:setExact|setExactAndAllowWhileIdle|setAndAllowWhileIdle|setInexactRepeating|setAlarmClock)[ \t]{0,8}\("
        r"|\b(?:Observable|Flowable|Single|Maybe|Completable|Flux|Mono)\.(?:timer|interval|delay)[ \t]{0,8}\("
        r"|\.delay(?:Element|Elements|Subscription)[ \t]{0,8}\("
    ),
    "scala": re.compile(
        r"\.[ \t]{0,8}(?:schedule|scheduleOnce|scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]{0,8}\("
        r"|\b(?:setTimeout|setInterval)[ \t]{0,8}\("
    ),
    "groovy": re.compile(r"\.[ \t]{0,8}(?:schedule|scheduleAtFixedRate|scheduleWithFixedDelay|runAfter)[ \t]{0,8}\("),
    # #12197: timers and deferred jobs that return at once (ruby, php, swift).
    "ruby": re.compile(
        r"\bConcurrent::(?:ScheduledTask|TimerTask)\.(?:execute|new)\b"
        r"|\.perform_(?:in|at)\b"
        r"|(?:\.set|\bdeliver_later)[ \t]{0,8}\([^()\n]{0,60}?\bwait(?:_until)?:"
        r"|\b(?:EventMachine|EM)(?:::(?:Periodic)?Timer\.new|\.add_(?:periodic_)?timer)\b"
    ),
    "php": re.compile(
        r"(?:->|\bLoop::)add(?:Periodic)?Timer[ \t]{0,8}\("
        r"|\bTimer::(?:after|tick|add)[ \t]{0,8}\("
        r"|(?:\b(?:Event)?Loop::|[lL]oop->)(?:delay|repeat)[ \t]{0,8}\("
        r"|\bswoole_timer_(?:after|tick)[ \t]{0,8}\("
        r"|\bnew[ \t]{1,8}\\?Ev(?:Timer|Periodic)\b"
        r"|\bpcntl_alarm[ \t]{0,8}\("
        r"|->(?:delay|later)[ \t]{0,8}\([ \t]{0,8}(?:now[ \t]{0,8}\(|\\?Carbon\b)"
        r"|\bQueue::later(?:On)?[ \t]{0,8}\("
    ),
    "swift": re.compile(
        r"\.asyncAfter\b|\bTimer\.(?:scheduledTimer|publish)\b"
        r"|\bTimer[ \t]{0,8}\([ \t]{0,8}(?:timeInterval|fire):"
        r"|\bCFRunLoopTimerCreate(?:WithHandler)?[ \t]{0,8}\("
        r"|\.schedule[ \t]{0,8}\([ \t]{0,8}(?:wallD|d)eadline:"
        r"|\.schedule(?:Repeated)?(?:Async)?Task[ \t]{0,8}\("
        r"|\bafterDelay:|\bwait[ \t]{0,8}\([ \t]{0,8}forDuration:"
        r"|\.(?:delay[ \t]{0,8}\([ \t]{0,8}for:|timeout[ \t]{0,8}\([ \t]{0,8}\.(?:seconds|milliseconds|microseconds|nanoseconds)\()"
    ),
    "csharp": re.compile(r"\bnew[ \t]{1,8}(?:System\.(?:Threading|Timers)\.)?(?:Periodic)?Timer[ \t]{0,8}\("),
    "javascript": re.compile(
        r"\b(?:setTimeout|setInterval|setImmediate|Atomics\.waitAsync)[ \t]{0,8}\("
        r"|\bscheduler\.postTask[ \t]{0,8}\([^;\n]{0,200}\bdelay[ \t]{0,8}:"
        r"|(?:(?<![\w$.])|\brxjs\.)timer[ \t]{0,8}\([ \t]{0,8}\d"
    ),
    "typescript": re.compile(
        r"\b(?:setTimeout|setInterval|setImmediate|Atomics\.waitAsync)[ \t]{0,8}\("
        r"|\bscheduler\.postTask[ \t]{0,8}\([^;\n]{0,200}\bdelay[ \t]{0,8}:"
        r"|(?:(?<![\w$.])|\brxjs\.)timer[ \t]{0,8}\([ \t]{0,8}\d"
    ),
    "c": re.compile(r"(?<![.>\w])(?:timer_settime|timerfd_settime|setitimer|u?alarm|uv_timer_start)[ \t]{0,8}\("),
    "cpp": re.compile(
        r"(?<![.>\w])(?:timer_settime|timerfd_settime|setitimer|u?alarm|uv_timer_start)[ \t]{0,8}\("
        r"|(?:\.|->)expires_(?:after|from_now)[ \t]{0,8}\("
        r"|\bQTimer::singleShot[ \t]{0,8}\("
    ),
    "rust": re.compile(r"\btime::interval(?:_at)?[ \t]{0,8}\("),
    "cobol": re.compile(
        r"\bEXEC[ \t]{1,8}CICS[ \t]{1,8}(?:START|POST)\b(?:(?!END-EXEC)[^.]){0,200}\b(?:AFTER|INTERVAL)\b",
        re.IGNORECASE,
    ),
    "pli": re.compile(
        r"\bEXEC[ \t]{1,8}CICS[ \t]{1,8}(?:START|POST)\b[^;]{0,200}\b(?:AFTER|INTERVAL)\b",
        re.IGNORECASE,
    ),
    "hlasm": re.compile(
        r"\bSTIMERM?[ \t]{1,8}(?:REAL|TASK|SET)\b"
        r"|\bEXEC[ \t]{1,8}CICS[ \t]{1,8}(?:START|POST)\b[^\n]{0,200}\b(?:AFTER|INTERVAL)\b",
        re.IGNORECASE,
    ),
}
_NON_BLOCKING_SLEEP_BY_LANG["embedded_python"] = _NON_BLOCKING_SLEEP_BY_LANG["python"]
_NON_BLOCKING_SLEEP_BY_LANG["cs"] = _NON_BLOCKING_SLEEP_BY_LANG["csharp"]
for _cpp_alias in ("c++", "cc", "cxx"):
    _NON_BLOCKING_SLEEP_BY_LANG[_cpp_alias] = _NON_BLOCKING_SLEEP_BY_LANG["cpp"]

# ------------------------------------------------------------------------------
# Nested callable / spawned-closure stripping (#12434)
# ------------------------------------------------------------------------------
# Bodies of spawned goroutines/threads and stored callbacks/closures do not run
# synchronously under the enclosing function's lock.
_GO_NESTED_FUNC_RE = re.compile(r"(?:\b(?:go|defer)[ \t]{1,8})?\bfunc[ \t]{0,8}\(")
_GO_LOCK_CALL_RE = re.compile(r"\.R?(?:Lock|Unlock)\(")
_PY_NESTED_DEF_RE = re.compile(r"^[ \t]{1,200}(?:async[ \t]{1,8})?def\b", re.MULTILINE)
_PY_LAMBDA_RE = re.compile(r"\blambda\b[^:\n]{0,200}:")
_ARROW_THIN_RE = re.compile(r"->")
_ARROW_FAT_RE = re.compile(r"=>")
_JAVA_ANON_CB_RE = re.compile(
    r"\bnew[ \t]{1,8}(?:java\.lang\.)?(?:Runnable|Thread|TimerTask|Callable)\b[^{;\n]{0,160}\{"
)
_KOTLIN_ASYNC_BLOCK_RE = re.compile(
    r"\b(?:launch|async|thread|fixedRateTimer|timer|schedule|scheduleAtFixedRate|scheduleWithFixedDelay|submit|(?:executor|executorService|pool|threadPool)\.execute)\b"
    r"(?:[ \t]{0,8}\([^()\n]{0,200}\))?[ \t]{0,8}\{"
)
_SCALA_ASYNC_BLOCK_RE = re.compile(
    r"\b(?:Future|schedule|scheduleOnce|scheduleAtFixedRate|scheduleWithFixedDelay)\b"
    r"(?:[ \t]{0,8}\([^()\n]{0,200}\))?[ \t]{0,8}\{"
)
_CS_DELEGATE_RE = re.compile(r"\bdelegate\b(?:[ \t]{0,8}\([^()\n]{0,200}\))?[ \t]{0,8}\{")
_JS_PROMISE_SLEEP_RE = re.compile(r"\bawait[ \t]{1,8}new[ \t]{1,8}Promise\b[^;]{0,200}\bsetTimeout\b")
_JS_FUNC_RE = re.compile(r"\bfunction\b[^{;\n]{0,200}\{")
_CPP_LAMBDA_RE = re.compile(
    r"\[[^\[\]\n]{0,120}\][ \t]{0,8}(?:\([^()\n]{0,200}\)[ \t]{0,8})?"
    r"(?:mutable\b[ \t]{0,8})?(?:noexcept\b[ \t]{0,8})?(?:->[^{;\n]{0,80})?\{"
)
_RUST_SPAWN_ASYNC_RE = re.compile(
    r"\bspawn(?:_blocking)?[ \t]{0,8}\([ \t]{0,8}async\b(?:[ \t]{1,8}move\b)?[ \t]{0,8}\{"
)
_RUST_CLOSURE_RE = re.compile(
    r"(?<![A-Za-z0-9_)\]])(?:async[ \t]{1,8})?(?:move[ \t]{1,8})?\|[^|\n]{0,120}\|[ \t]{0,8}(?:->[^{;\n]{0,80})?"
)
# How far back to look for the call a closure is passed to, and the callee name just before its `(`.
_CALLEE_SCAN = 600
_CALLEE_RE = re.compile(
    r"(?:\bj?thread[ \t]{1,8})?((?:[A-Za-z_]\w{0,60}(?:\(\))?(?:\.|::|\?\.)){0,4})([A-Za-z_]\w{0,60})"
    r"(?:<[^<>\n]{0,60}>)?[ \t]{0,8}$"
)
_WORD_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_$"
_WORD_CHARS_SET = frozenset(_WORD_CHARS)
# Calls that queue, schedule or spawn their callback. Matched on the lower-cased callee name; anything else is kept.
_DEFERRING_NAMES: frozenset[str] = frozenset(
    {"thread", "jthread", "timer", "timertask", "launch", "async", "go", "on", "catch", "finally", "post", "startnew"}
)
_DEFERRING_NAME_PARTS: tuple[str, ...] = (
    "spawn", "schedul", "submit", "routine", "settimeout", "set_timeout", "setinterval", "setimmediate", "afterfunc",
    "later", "nexttick", "microtask", "workitem", "enqueue", "subscribe", "listener", "callback", "register",
    "runasync", "supplyasync", "dispatch_async", "singleshot", "continuewith", "runonuithread", "postdelayed",
)  # fmt: skip
_GOTO_RE = re.compile(r"\bgoto\b")

# What continues a braceless C# statement after a `;` or `}`.
_STATEMENT_TAIL_RE = re.compile(r"(?:else|catch|finally)\b")

# Identifier token scanner for matching callees inside a guarded slice.
_IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")


def _extract_brace_body(text: str, open_brace_idx: int) -> str:
    """Return the substring inside balanced `{ ... }` starting at *open_brace_idx*."""
    depth = 0
    end = len(text)
    for i in range(open_brace_idx, end):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_brace_idx + 1 : i]
    return text[open_brace_idx + 1 :]


def _extract_enclosing_brace_tail(text: str, start_idx: int) -> str:
    """Return the text from *start_idx* to the end of its enclosing `{ ... }` block."""
    depth = 0
    end = len(text)
    for i in range(start_idx, end):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            if depth == 0:
                return text[start_idx:i]
            depth -= 1
    return text[start_idx:]


def _paren_match_map(text: str) -> dict[int, int]:
    """Map each `(` index to its matching `)` index in one linear pass.

    Unbalanced openers are left out, so a lookup miss means "cannot scope this guard".
    """
    stack: list[int] = []
    match: dict[int, int] = {}
    for i, ch in enumerate(text):
        if ch == "(":
            stack.append(i)
        elif ch == ")" and stack:
            match[stack.pop()] = i
    return match


def _skip_ws(text: str, idx: int) -> int:
    end = len(text)
    while idx < end and text[idx].isspace():
        idx += 1
    return idx


def _brace_end(text: str, open_brace_idx: int) -> int | None:
    depth = 0
    for i in range(open_brace_idx, len(text)):
        ch = text[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
    return None


def _embedded_statement(text: str, start: int, parens: dict[int, int]) -> str | None:
    """Return the one braceless statement at *start*, with any `else` / `catch` / `finally` tail.

    ``None`` when it is not terminated.
    """
    i, end = start, len(text)
    while i < end:
        ch = text[i]
        if ch == "(":
            close = parens.get(i)
            if close is None:
                return None
            i = close
        elif ch == "{":
            close = _brace_end(text, i)
            if close is None:
                return None
            i = close
        if text[i] in ";}":
            nxt = _skip_ws(text, i + 1)
            # A block may also be an initialiser or lambda body inside the statement: `new A { } .B();`
            tail = _STATEMENT_TAIL_RE.match(text, nxt)
            if tail is None and not (text[i] == "}" and nxt < end and text[nxt] in ".,;)"):
                return text[start : i + 1]
        i += 1
    return None


def _guarded_blocks(func_code: str, keyword_re: re.Pattern[str], *, embedded: bool = False) -> tuple[list[str], bool]:
    """Scope every guard that *keyword_re* introduces: ``(regions, ok)``.

    After the keyword comes an optional balanced `( ... )`, whitespace *including newlines*, then a
    `{ ... }` body or, with *embedded* (C#), one braceless statement. A keyword followed by neither
    `(` nor `{` is a modifier (`synchronized void f()`) and is skipped. ``ok`` is False as soon as one
    guard cannot be scoped, so the caller reports `unresolved` rather than a partial region.
    """
    regions: list[str] = []
    parens: dict[int, int] | None = None
    end = len(func_code)
    for m in keyword_re.finditer(func_code):
        i = _skip_ws(func_code, m.end())
        if i < end and func_code[i] == "(":
            if parens is None:
                parens = _paren_match_map(func_code)
            close = parens.get(i)
            if close is None:
                return regions, False
            i = _skip_ws(func_code, close + 1)
        elif i >= end or func_code[i] != "{":
            continue
        if i < end and func_code[i] == "{":
            regions.append(_extract_brace_body(func_code, i))
            continue
        stmt = _embedded_statement(func_code, i, parens or {}) if embedded else None
        if stmt is None:
            return regions, False
        regions.append(stmt)
    return regions, True


def _python_with_header_end(block: str, start: int) -> tuple[int, bool]:
    """Walk a `with` header from *start* to its colon: ``(index, found)``.

    Newlines count only outside brackets and without a trailing backslash. When there is no colon the
    index is where the walk stopped, so the caller resumes there and the whole pass stays linear.
    """
    depth = 0
    stop = min(len(block), start + _PY_WITH_HEADER_MAX)
    for i in range(start, stop):
        ch = block[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth <= 0 and ch == ":":
            return i, True
        elif depth <= 0 and ch == "\n" and block[i - 1] != "\\":
            return i, False
    return stop, False


def _extract_python_with_bodies(block: str) -> tuple[list[str], bool]:
    """Return ``(bodies, ok)`` for the `with <lock>:` blocks in *block*; ``ok`` is False if one has no body found."""
    bodies: list[str] = []
    ok = True
    pos = 0
    while (m := _PY_WITH_RE.search(block, pos)) is not None:
        colon, found = _python_with_header_end(block, m.end())
        pos = max(colon, m.end())
        if not _PY_LOCK_EXPR_RE.search(block, m.end(), colon):
            continue
        if not found:
            # Only an unclosed bracket is a header we failed to read; a plain newline is not a `with` statement.
            ok = ok and colon < len(block) and block[colon] == "\n"
            continue
        header = m.group(0)
        base_indent = len(header) - len(header.lstrip(" \t"))
        first, *rest = block[colon + 1 :].splitlines(keepends=True) or [""]
        body_lines = [first] if first.split("#", 1)[0].strip() else []  # `with lock: work()` on one line
        if not body_lines:
            for ln in rest:
                if ln.strip() and len(ln) - len(ln.lstrip(" \t")) <= base_indent:
                    break
                body_lines.append(ln)
        if body_lines:
            bodies.append("".join(body_lines))
        else:
            ok = False
    return bodies, ok


def _callees_in_regions(regions: list[str], calls_out: list[str]) -> list[str]:
    """Return the sorted subset of *calls_out* whose identifier appears in *regions*."""
    if not calls_out or not regions:
        return []
    tokens: set[str] = set()
    for reg in regions:
        tokens.update(_IDENT_RE.findall(reg))
    return sorted({c for c in calls_out if c in tokens})


def _blank_ranges(text: str, ranges: list[tuple[int, int]]) -> str:
    """Replace each ``(start, end)`` span in *text* with whitespace, preserving newlines."""
    if not ranges:
        return text
    ranges.sort()
    parts: list[str] = []
    cur = 0
    for start, end in ranges:
        if start < cur or end <= start:
            continue
        parts.append(text[cur:start])
        nl = text.count("\n", start, end)
        parts.append("\n" * nl if nl else " ")
        cur = end
    parts.append(text[cur:])
    return "".join(parts)


def _expr_end(text: str, start: int, parens: dict[int, int], *, stop_on_newline: bool = False) -> int:
    """Return the end index of a single-expression lambda body starting at *start*."""
    i, end = start, len(text)
    bracket_depth = 0
    brace_depth = 0
    while i < end:
        ch = text[i]
        if ch == "(":
            close = parens.get(i)
            if close is None:
                return i
            i = close + 1
            continue
        if ch == "[":
            bracket_depth += 1
        elif ch == "]":
            if bracket_depth == 0 and brace_depth == 0:
                return i
            bracket_depth = max(0, bracket_depth - 1)
        elif ch == "{":
            brace_depth += 1
        elif ch == "}":
            if bracket_depth == 0 and brace_depth == 0:
                return i
            brace_depth = max(0, brace_depth - 1)
        elif bracket_depth == 0 and brace_depth == 0 and (ch in ",;)" or (stop_on_newline and ch == "\n")):
            return i
        i += 1
    return end


def _enclosing_open(text: str, idx: int) -> int:
    """Index of the innermost bracket still open at *idx*, or -1 when none is within ``_CALLEE_SCAN`` characters."""
    depth = 0
    for i in range(idx - 1, max(-1, idx - _CALLEE_SCAN), -1):
        ch = text[i]
        if ch in ")]}":
            depth += 1
        elif ch in "([{":
            if depth == 0:
                return i
            depth -= 1
    return -1


def _is_deferring_call(text: str, open_paren: int) -> bool:
    """True if the call whose ``(`` is at *open_paren* runs its callback later or on another thread."""
    m = _CALLEE_RE.search(text[max(0, open_paren - 120) : open_paren])
    if m is None:
        return False
    qualifier, name = m.group(1).lower(), m.group(2).lower()
    if name in _DEFERRING_NAMES or name.startswith("then") or any(part in name for part in _DEFERRING_NAME_PARTS):
        return True
    if name == "run":
        return qualifier.endswith("task.")
    if name == "execute":  # an executor queues it; `transactionTemplate.execute` runs it now
        return any(part in qualifier for part in ("exec", "pool", "worker"))
    # `std::thread t([&] { ... })`
    return m.group(0).lower().startswith(("thread ", "jthread "))


def _is_deferred_closure(text: str, idx: int, *, arrow: bool = False) -> bool:
    """True only if the closure at *idx* visibly does not run where it is written (#12434).

    It is stored (assigned, a field value, returned) or handed to a call that schedules or spawns it. A callback passed
    to any other call (`forEach`, `once.Do`, `runExclusive`) may run at once, under the lock, so it is kept. So is a
    `->` / `=>` that opens a `switch` arm: this module fails safe.
    """
    head = text[max(0, idx - _CALLEE_SCAN) : idx].rstrip()
    if arrow:  # step back over the parameter list
        if head.endswith(")"):
            open_p = _enclosing_open(head, len(head) - 1)
            if open_p == -1:
                return False
            head = head[:open_p].rstrip()
        else:
            head = head.rstrip(_WORD_CHARS).rstrip()
    for kw in ("async", "move", "static"):
        if head.endswith(kw) and head[-len(kw) - 1 : -len(kw)] not in _WORD_CHARS_SET:
            head = head[: -len(kw)].rstrip()
    if head.endswith("return") and head[-7:-6] not in _WORD_CHARS_SET:
        return True
    if head.endswith("="):
        return not head.endswith(("==", "!=", "<=", ">="))
    if head.endswith((":", "(", ",")) and not head.endswith("::"):
        opener = _enclosing_open(head, len(head))
        if opener == -1:
            return False
        if head[opener] == "(":
            return _is_deferring_call(head, opener)
        return head[opener] == "{" and head.endswith(":")  # a field value in an object or struct literal
    return False


def _go_func_literal_open_brace(text: str, after_params: int, parens: dict[int, int]) -> int | None:
    """Locate the opening `{` of a Go `func(...) <returns> {` literal, or ``None`` if it is a type."""
    i = after_params
    limit = min(len(text), after_params + 400)
    while i < limit:
        ch = text[i]
        if ch == "(":
            close = parens.get(i)
            if close is None:
                return None
            i = close + 1
            continue
        if ch == "{":
            # `interface{}` or `struct{}` inside a return type is not the function body.
            prev = text[max(after_params, i - 16) : i].rstrip(" \t")
            if prev.endswith(("interface", "struct")):
                close_b = _brace_end(text, i)
                if close_b is None:
                    return None
                i = close_b + 1
                continue
            return i
        if ch in ";=)\n":
            return None
        i += 1
    return None


def _strip_nested_callable_bodies(lang_id: str, func_code: str) -> str:
    """Strip bodies of nested closures, stored callbacks, and spawned goroutines/threads (#12434).

    Immediately-invoked synchronous closures (e.g. Go `func() { ... }()` without `go`) and
    callbacks that may run at once (`forEach`, `once.Do`, `mutex.runExclusive`) are preserved.
    """
    low_lang = (lang_id or "").lower()
    if not func_code:
        return func_code

    # Python: indentation-based nested `def` and single-expression `lambda`.
    if low_lang in ("python", "embedded_python"):
        first_nl = func_code.find("\n")
        if first_nl == -1:
            return func_code
        first_line = func_code[:first_nl]
        outer_indent = len(first_line) - len(first_line.lstrip(" \t"))
        ranges: list[tuple[int, int]] = []
        pos = first_nl + 1
        while (m := _PY_NESTED_DEF_RE.search(func_code, pos)) is not None:
            hdr = m.group(0)
            def_indent = len(hdr) - len(hdr.lstrip(" \t"))
            if def_indent <= outer_indent:
                pos = m.end()
                continue
            colon, found = _python_with_header_end(func_code, m.end())
            if not found:
                pos = max(colon, m.end())
                continue
            # Scan lines belonging to this nested def's body.
            body_start = colon + 1
            i = body_start
            # Skip remainder of header line (e.g. `def f(): time.sleep(1)`).
            nl_idx = func_code.find("\n", i)
            if nl_idx == -1:
                ranges.append((body_start, len(func_code)))
                break
            if func_code[i:nl_idx].split("#", 1)[0].strip():
                ranges.append((body_start, nl_idx))
                pos = nl_idx + 1
                continue
            i = nl_idx + 1
            body_end = i
            while i < len(func_code):
                next_nl = func_code.find("\n", i)
                line_end = len(func_code) if next_nl == -1 else next_nl + 1
                line = func_code[i:line_end]
                if line.strip():
                    ln_indent = len(line) - len(line.lstrip(" \t"))
                    if ln_indent <= def_indent:
                        break
                body_end = line_end
                i = line_end
            if body_end > body_start:
                ranges.append((body_start, body_end))
            pos = max(body_end, m.end())

        parens: dict[int, int] | None = None
        pos = first_nl + 1
        while (m := _PY_LAMBDA_RE.search(func_code, pos)) is not None:
            if parens is None:
                parens = _paren_match_map(func_code)
            end = _expr_end(func_code, m.end(), parens, stop_on_newline=True)
            # Preserve immediately-invoked `(lambda ...: ...)(...)`.
            nxt = _skip_ws(func_code, end + 1) if end < len(func_code) and func_code[end] == ")" else -1
            if not (nxt != -1 and nxt < len(func_code) and func_code[nxt] == "("):
                ranges.append((m.end(), end))
            pos = max(end, m.end())
        return _blank_ranges(func_code, ranges)

    # Brace-delimited languages: start scanning after the enclosing function's opening `{`.
    first_brace = func_code.find("{")
    if first_brace == -1:
        return func_code
    body_start = first_brace + 1
    ranges = []
    parens = None

    if low_lang == "go":
        pos = body_start
        while (m := _GO_NESTED_FUNC_RE.search(func_code, pos)) is not None:
            if parens is None:
                parens = _paren_match_map(func_code)
            open_p = m.end() - 1
            close_p = parens.get(open_p)
            if close_p is None:
                pos = m.end()
                continue
            open_b = _go_func_literal_open_brace(func_code, close_p + 1, parens)
            if open_b is None:
                pos = close_p + 1
                continue
            close_b = _brace_end(func_code, open_b)
            if close_b is None:
                pos = open_b + 1
                continue
            word = m.group(0)
            # A `defer`red closure runs before an earlier `defer mu.Unlock()`, so under that lock: drop it only when it
            # takes or frees a lock itself, which would otherwise be paired with the outer one.
            drop = word.startswith("go") or (
                word.startswith("defer") and _GO_LOCK_CALL_RE.search(func_code, open_b, close_b) is not None
            )
            after = _skip_ws(func_code, close_b + 1)
            is_iife = after < len(func_code) and func_code[after] == "("
            if drop or (not is_iife and _is_deferred_closure(func_code, m.start())):
                ranges.append((open_b + 1, close_b))
                pos = close_b + 1
            else:
                pos = open_b + 1
        return _blank_ranges(func_code, ranges)

    if low_lang in ("java", "groovy"):
        pos = body_start
        while (m := _JAVA_ANON_CB_RE.search(func_code, pos)) is not None:
            open_b = m.end() - 1
            close_b = _brace_end(func_code, open_b)
            if close_b is not None:
                ranges.append((open_b + 1, close_b))
                pos = close_b + 1
            else:
                pos = m.end()
        pos = body_start
        while (m := _ARROW_THIN_RE.search(func_code, pos)) is not None:
            if not _is_deferred_closure(func_code, m.start(), arrow=True):
                pos = m.end()
                continue
            after = _skip_ws(func_code, m.end())
            if after < len(func_code) and func_code[after] == "{":
                close_b = _brace_end(func_code, after)
                if close_b is not None:
                    ranges.append((after + 1, close_b))
                    pos = close_b + 1
                    continue
            else:
                if parens is None:
                    parens = _paren_match_map(func_code)
                end = _expr_end(func_code, after, parens)
                if end > after:
                    ranges.append((after, end))
                    pos = end
                    continue
            pos = m.end()
        return _blank_ranges(func_code, ranges)

    if low_lang == "kotlin":
        pos = body_start
        while (m := _KOTLIN_ASYNC_BLOCK_RE.search(func_code, pos)) is not None:
            open_b = m.end() - 1
            close_b = _brace_end(func_code, open_b)
            if close_b is not None:
                ranges.append((open_b + 1, close_b))
                pos = close_b + 1
            else:
                pos = m.end()
        return _blank_ranges(func_code, ranges)

    if low_lang == "scala":
        pos = body_start
        while (m := _SCALA_ASYNC_BLOCK_RE.search(func_code, pos)) is not None:
            open_b = m.end() - 1
            close_b = _brace_end(func_code, open_b)
            if close_b is not None:
                ranges.append((open_b + 1, close_b))
                pos = close_b + 1
            else:
                pos = m.end()
        return _blank_ranges(func_code, ranges)

    if low_lang in ("csharp", "cs"):
        pos = body_start
        while (m := _CS_DELEGATE_RE.search(func_code, pos)) is not None:
            open_b = m.end() - 1
            close_b = _brace_end(func_code, open_b)
            if close_b is not None:
                ranges.append((open_b + 1, close_b))
                pos = close_b + 1
            else:
                pos = m.end()
        pos = body_start
        while (m := _ARROW_FAT_RE.search(func_code, pos)) is not None:
            if not _is_deferred_closure(func_code, m.start(), arrow=True):
                pos = m.end()
                continue
            after = _skip_ws(func_code, m.end())
            if after < len(func_code) and func_code[after] == "{":
                close_b = _brace_end(func_code, after)
                if close_b is not None:
                    ranges.append((after + 1, close_b))
                    pos = close_b + 1
                    continue
            else:
                if parens is None:
                    parens = _paren_match_map(func_code)
                end = _expr_end(func_code, after, parens)
                if end > after:
                    ranges.append((after, end))
                    pos = end
                    continue
            pos = m.end()
        return _blank_ranges(func_code, ranges)

    if low_lang in ("javascript", "typescript"):
        pos = body_start
        while (m := _JS_FUNC_RE.search(func_code, pos)) is not None:
            open_b = m.end() - 1
            close_b = _brace_end(func_code, open_b)
            if close_b is None:
                pos = m.end()
                continue
            after = _skip_ws(func_code, close_b + 1)
            is_iife = after < len(func_code) and func_code[after] == "("
            is_declaration = func_code[: m.start()].rstrip()[-1:] in {"{", "}", ";"}
            if not is_iife and (is_declaration or _is_deferred_closure(func_code, m.start())):
                ranges.append((open_b + 1, close_b))
                pos = close_b + 1
            else:
                pos = open_b + 1
        pos = body_start
        while (m := _ARROW_FAT_RE.search(func_code, pos)) is not None:
            if not _is_deferred_closure(func_code, m.start(), arrow=True):
                pos = m.end()
                continue
            after = _skip_ws(func_code, m.end())
            if after < len(func_code) and func_code[after] == "{":
                close_b = _brace_end(func_code, after)
                if close_b is not None:
                    nxt = _skip_ws(func_code, close_b + 1)
                    is_iife = nxt < len(func_code) and func_code[nxt] == "("
                    if not is_iife:
                        ranges.append((after + 1, close_b))
                        pos = close_b + 1
                        continue
            else:
                if parens is None:
                    parens = _paren_match_map(func_code)
                end = _expr_end(func_code, after, parens)
                if end > after:
                    ranges.append((after, end))
                    pos = end
                    continue
            pos = m.end()
        return _blank_ranges(func_code, ranges)

    if low_lang in ("cpp", "c++", "cc", "cxx"):
        pos = body_start
        while (m := _CPP_LAMBDA_RE.search(func_code, pos)) is not None:
            open_b = m.end() - 1
            close_b = _brace_end(func_code, open_b)
            if close_b is None:
                pos = m.end()
                continue
            after = _skip_ws(func_code, close_b + 1)
            is_iife = after < len(func_code) and func_code[after] == "("
            if not is_iife and _is_deferred_closure(func_code, m.start()):
                ranges.append((open_b + 1, close_b))
                pos = close_b + 1
            else:
                pos = open_b + 1
        return _blank_ranges(func_code, ranges)

    if low_lang == "rust":
        pos = body_start
        while (m := _RUST_SPAWN_ASYNC_RE.search(func_code, pos)) is not None:
            open_b = m.end() - 1
            close_b = _brace_end(func_code, open_b)
            if close_b is not None:
                ranges.append((open_b + 1, close_b))
                pos = close_b + 1
            else:
                pos = m.end()
        pos = body_start
        while (m := _RUST_CLOSURE_RE.search(func_code, pos)) is not None:
            if not _is_deferred_closure(func_code, m.start()):
                pos = m.end()
                continue
            after = _skip_ws(func_code, m.end())
            if after < len(func_code) and func_code[after] == "{":
                close_b = _brace_end(func_code, after)
                if close_b is not None:
                    ranges.append((after + 1, close_b))
                    pos = close_b + 1
                    continue
            else:
                if parens is None:
                    parens = _paren_match_map(func_code)
                end = _expr_end(func_code, after, parens)
                if end > after:
                    ranges.append((after, end))
                    pos = end
                    continue
            pos = m.end()
        return _blank_ranges(func_code, ranges)

    return func_code


def _has_blocking_sleep(
    lang_id: str,
    text: str,
    rules: dict[str, Any] | None = None,
) -> bool:
    """Return True iff *text* contains a real blocking sleep or timed wait (#12434).

    Timer constructors and schedule-later calls (`time.AfterFunc`, `NewTimer`, `NewTicker`,
    `setTimeout`, `threading.Timer`, `schedule(...)`, `EXEC CICS START/POST ... AFTER/INTERVAL`,
    etc.) return False; actual sleeps and timer-channel receives (`<-time.After(...)`, `<-t.C`)
    return True.
    """
    if not text:
        return False
    low_lang = (lang_id or "").lower()

    if low_lang == "go":
        if _GO_BLOCKING_SLEEP_RE.search(text):
            return True
        # Also catch `ch := time.After(...)` followed by `<-ch` in the same region.
        for m in _GO_TIMER_CHAN_ASSIGN_RE.finditer(text):
            var = m.group(1)
            if re.search(rf"<-[ \t]{{0,8}}{re.escape(var)}\b", text[m.end() :]):
                return True
        return False

    # `await new Promise(r => setTimeout(r, ms))` is how JavaScript sleeps: the timer is waited for.
    if low_lang in ("javascript", "typescript") and _JS_PROMISE_SLEEP_RE.search(text):
        return True

    sleep_pat = rules.get("thread_sleeps") if isinstance(rules, dict) else None
    if sleep_pat is not None and hasattr(sleep_pat, "search"):
        if not sleep_pat.search(text):
            return False
        non_blocking = _NON_BLOCKING_SLEEP_BY_LANG.get(low_lang)
        if non_blocking is None:
            return True
        cleaned = non_blocking.sub(" ", text)
        return sleep_pat.search(cleaned) is not None

    return _FALLBACK_SLEEP_RE.search(text) is not None


def _extract_balanced_lock_spans(
    code: str,
    acquires: list[re.Match[str]],
    releases: list[re.Match[str]],
) -> list[str] | None:
    """Return the locked slices when every explicit acquire is closed at the same brace depth.

    Early-return releases inside deeper `{ ... }` blocks (e.g. `if err { mu.Unlock(); return }`)
    are permitted while the span remains open until the matching same-depth release. Returns
    ``None`` (fail-safe) if any acquire is unclosed, nested, escapes its block, or contains `goto`.
    """
    if not acquires or not releases:
        return None
    # Single linear pass to record brace depth at every offset.
    depths: list[int] = [0] * (len(code) + 1)
    d = 0
    for i, ch in enumerate(code):
        depths[i] = d
        if ch == "{":
            d += 1
        elif ch == "}":
            d = max(0, d - 1)
    depths[len(code)] = d

    events: list[tuple[int, int, str, re.Match[str]]] = [
        *((m.start(), 0, "acq", m) for m in acquires),
        *((m.start(), 1, "rel", m) for m in releases),
    ]
    events.sort(key=lambda e: (e[0], e[1]))

    spans: list[str] = []
    held_depth: int | None = None
    span_start = 0

    for _pos, _ord, kind, m in events:
        cur_d = depths[m.start()]
        if kind == "acq":
            if held_depth is not None:
                return None
            held_depth = cur_d
            span_start = m.end()
        else:
            if held_depth is None:
                return None
            if cur_d < held_depth:
                return None
            if cur_d == held_depth:
                # Ensure brace depth never dipped below held_depth between acquire and release.
                if min(depths[span_start : m.start()], default=held_depth) < held_depth:
                    return None
                seg = code[span_start : m.start()]
                if _GOTO_RE.search(seg):
                    return None
                spans.append(seg)
                held_depth = None
            # cur_d > held_depth: early-exit unlock inside an inner block; keep span open.

    if held_depth is not None:
        return None
    return spans


def _direct_hazards_in_regions(
    regions: list[str],
    rules: dict[str, Any] | None = None,
    lang_id: str = "",
) -> list[str]:
    """Return sorted hazard kinds ('network_io', 'sleep') matching inside *regions*."""
    if not regions:
        return []
    combined = "\n".join(regions)
    hazards: set[str] = set()

    if _has_blocking_sleep(lang_id, combined, rules=rules):
        hazards.add("sleep")

    io_pat = rules.get("io") if isinstance(rules, dict) else None
    rpc_pat = rules.get("ipc_rpc_bridges") if isinstance(rules, dict) else None
    has_io = io_pat is not None and hasattr(io_pat, "search")
    has_rpc = rpc_pat is not None and hasattr(rpc_pat, "search")
    if has_io or has_rpc:
        if (has_io and io_pat is not None and io_pat.search(combined)) or (
            has_rpc and rpc_pat is not None and rpc_pat.search(combined)
        ):
            hazards.add("network_io")
    elif _FALLBACK_NET_IO_RE.search(combined):
        hazards.add("network_io")

    return sorted(hazards)


def _acquires_outside(func_code: str, regions: list[str]) -> bool:
    """True when *func_code* takes another lock explicitly outside its scoped *regions*."""
    if not regions:
        return False
    rest = func_code
    for region in regions:
        rest = rest.replace(region, " ", 1)
    return _EXPLICIT_ACQUIRE_RE.search(rest) is not None


def _unresolved_scope(
    mechanism: str,
    func_code: str,
    rules: dict[str, Any] | None,
    lang_id: str = "",
    hazard_regions: list[str] | None = None,
) -> dict[str, Any]:
    """The fail-safe result: a lock is taken, so everything in the function may be under it."""
    regions = hazard_regions if hazard_regions is not None else [func_code]
    return {
        "confidence": "unresolved",
        "mechanism": mechanism,
        "locked_calls": None,
        "direct_hazards": _direct_hazards_in_regions(regions, rules=rules, lang_id=lang_id),
    }


def analyze_lock_scope(
    lang_id: str,
    func_code: str,
    calls_out: list[str],
    rules: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify the lock scope inside a single function whose `sync_locks > 0`.

    Returns a compact dict:
      - ``confidence``: ``"scoped"`` | ``"paired_linear"`` | ``"unresolved"`` | ``"non_acquiring"``
      - ``mechanism``: short label of the matched guard construct
      - ``locked_calls``: sorted list of callees inside the guarded region(s), or
        ``None`` when ``confidence == "unresolved"`` (meaning all outgoing calls are
        conservatively treated as potentially under-lock).
      - ``direct_hazards``: sorted list of direct hazard kinds (``"network_io"``,
        ``"sleep"``) observed inside the guarded region(s).
    """
    low_lang = (lang_id or "").lower()
    # Strip bodies of spawned goroutines/threads and stored callbacks/closures before
    # scoping locks so an inner callback's `defer Unlock()` or sleep is never attributed
    # to the enclosing function's lock (#12434).
    func_code = _strip_nested_callable_bodies(low_lang, func_code)
    guarded_regions: list[str] = []
    mechanism = ""
    scoped_ok = True  # False once a lock construct is seen whose region cannot be told

    # 1. Python `with <lock>:` / `async with <lock>:`
    if low_lang in ("python", "embedded_python"):
        py_bodies, scoped_ok = _extract_python_with_bodies(func_code)
        if py_bodies:
            guarded_regions.extend(py_bodies)
            mechanism = "with_guard"

    # 2. Go `mu.Lock()` + `defer mu.Unlock()` (rest of function body is guarded)
    if not guarded_regions and low_lang == "go":
        defer_unlocks = {(m.group(1), m.group(2)) for m in _GO_DEFER_UNLOCK_RE.finditer(func_code)}
        for m in _GO_LOCK_RE.finditer(func_code):
            recv, meth = m.group(1), m.group(2)
            expected_unlock = "RUnlock" if meth == "RLock" else "Unlock"
            if (recv, expected_unlock) in defer_unlocks:
                guarded_regions.append(func_code[m.end() :])
                mechanism = "defer_unlock"
                break

    # 3. Java / Kotlin / Scala `synchronized` method modifier or block, Kotlin `x.withLock { }`
    if low_lang in ("java", "kotlin", "scala", "groovy"):
        # The modifier (before the first `{`) holds the lock for the whole body, inner blocks included.
        first_brace = func_code.find("{")
        header = func_code[:first_brace] if first_brace != -1 else func_code.splitlines()[0] if func_code else ""
        if _JAVA_SYNC_METHOD_RE.search(header):
            guarded_regions.append(_extract_brace_body(func_code, first_brace) if first_brace != -1 else func_code)
            mechanism = "synchronized_method"
        else:
            sync_blocks, sync_ok = _guarded_blocks(func_code, _JAVA_SYNC_KEYWORD_RE)
            lambda_blocks, lambda_ok = _guarded_blocks(func_code, _JVM_LOCK_LAMBDA_RE)
            guarded_regions = sync_blocks + lambda_blocks
            mechanism = "synchronized_block" if sync_blocks else "lock_lambda"
            scoped_ok = sync_ok and lambda_ok and not _acquires_outside(func_code, guarded_regions)

    # 4. C# `lock (obj) { ... }` or `lock (obj) statement;`
    if low_lang in ("csharp", "cs"):
        guarded_regions, lock_ok = _guarded_blocks(func_code, _CS_LOCK_KEYWORD_RE, embedded=True)
        mechanism = "lock_block"
        scoped_ok = lock_ok and not _acquires_outside(func_code, guarded_regions)

    # 5. C++ RAII lock guards (`std::lock_guard`, `std::unique_lock`, `std::scoped_lock`, ...)
    if not guarded_regions and low_lang in ("cpp", "c++", "cc", "cxx", "objective-c"):
        for m in _CPP_RAII_GUARD_RE.finditer(func_code):
            semi = func_code.find(";", m.end())
            if semi != -1:
                guarded_regions.append(_extract_enclosing_brace_tail(func_code, semi + 1))
        if guarded_regions:
            mechanism = "raii_guard"

    # 6. Rust RAII guard (`let _g = mu.lock()...;`)
    if not guarded_regions and low_lang == "rust":
        for m in _RUST_RAII_GUARD_RE.finditer(func_code):
            semi = func_code.find(";", m.end())
            if semi != -1:
                guarded_regions.append(_extract_enclosing_brace_tail(func_code, semi + 1))
        if guarded_regions:
            mechanism = "raii_guard"

    # A lock construct that could not be scoped, alone or beside one that could: fail safe.
    if not scoped_ok:
        return _unresolved_scope("unresolved_lock_block", func_code, rules, lang_id=low_lang)

    if guarded_regions:
        return {
            "confidence": "scoped",
            "mechanism": mechanism,
            "locked_calls": _callees_in_regions(guarded_regions, calls_out),
            "direct_hazards": _direct_hazards_in_regions(guarded_regions, rules=rules, lang_id=low_lang),
        }

    # 7. Straight-line explicit acquire ... release pair (medium confidence) vs unresolved acquire
    acquire_re = _EXPLICIT_ACQUIRE_PY_RE if low_lang in ("python", "embedded_python") else _EXPLICIT_ACQUIRE_RE
    acquires = list(acquire_re.finditer(func_code))
    if acquires:
        releases = list(_EXPLICIT_RELEASE_RE.finditer(func_code))
        if len(acquires) == 1 and len(releases) == 1 and acquires[0].end() <= releases[0].start():
            between = func_code[acquires[0].end() : releases[0].start()]
            # Only treat as tractable linear pair if no branching/early-return splits the scope.
            if not _BRANCH_BETWEEN_RE.search(between) and "{" not in between and "}" not in between:
                return {
                    "confidence": "paired_linear",
                    "mechanism": "paired_lock_unlock",
                    "locked_calls": _callees_in_regions([between], calls_out),
                    "direct_hazards": _direct_hazards_in_regions([between], rules=rules, lang_id=low_lang),
                }
        # Hand-rolled lock/unlock across branches, multiple locks, or unpaired acquire:
        # mark as unresolved and do NOT silently treat as not under a lock.
        # When every acquire is closed by a same-depth release (e.g. sequential critical
        # sections or early-return unlocks), restrict direct-hazard checks to those spans
        # so waits provably after the unlock are not reported as under-lock (#12434).
        balanced_spans = _extract_balanced_lock_spans(func_code, acquires, releases)
        return _unresolved_scope(
            "unresolved_acquire",
            func_code,
            rules,
            lang_id=low_lang,
            hazard_regions=balanced_spans,
        )

    # A lock block in a language with no scoper: fail safe.
    if _UNSCOPED_LOCK_USE_RE.search(func_code):
        return _unresolved_scope("unresolved_lock_block", func_code, rules, lang_id=low_lang)

    # 8. `sync_locks > 0` without any acquisition construct (e.g. lock field/constructor
    #    declaration like `self._lock = threading.Lock()` or lock-free atomics).
    return {
        "confidence": "non_acquiring",
        "mechanism": "non_acquiring",
        "locked_calls": [],
        "direct_hazards": [],
    }


def _agc_scope_info(func_code: str) -> dict[str, Any] | None:
    """The lock scope of an AGC routine, plus the calls (`yield_calls`) that may hand the processor to another job."""
    masked = agc_executive.masked_regions(func_code)
    yields = agc_executive.surrender_points(func_code)
    schedules = sorted({r.target for r in agc_executive.executive_requests(func_code) if r.target})
    # INHINT is one switch for the whole machine, not a lock that nests: a RELINT anywhere lifts it, and so does
    # handing over to another job.
    unmasks = bool(yields) or "RELINT" in func_code
    if masked is None and not unmasks and not schedules:
        return None
    info: dict[str, Any] = {
        "confidence": "non_acquiring",
        "mechanism": "non_acquiring",
        "locked_calls": [],
        "direct_hazards": [],
        "yield_calls": yields,
        "schedules": schedules,
        "unmasks": unmasks,
    }
    if masked is not None:
        info["confidence"] = "paired_linear" if masked.straight_line else "unresolved"
        info["mechanism"] = "interrupts_masked"
        info["locked_calls"] = masked.calls
    return info


def annotate_function_lock_scopes(
    lang_id: str,
    code_stream: str,
    functions: list[dict[str, Any]],
    rules: dict[str, Any] | None = None,
) -> None:
    """Attach `lock_scope_info` to every function in *functions* that has `sync_locks > 0`.

    An AGC routine also gets it when it calls something that yields (`yield_calls`), masked or not.
    """
    if not functions or not code_stream:
        return
    stream_len = len(code_stream)
    for func in functions:
        if not isinstance(func, dict) or func.get("is_synthetic_slice"):
            continue
        hv = func.get("hit_vector")
        is_agc = lang_id == AGC_LANG
        has_locks = isinstance(hv, dict) and (hv.get("sync_locks", 0) or 0) > 0
        has_sleeps = isinstance(hv, dict) and (hv.get("thread_sleeps", 0) or 0) > 0
        if not is_agc and not has_locks and not has_sleeps:
            continue
        start_idx = func.get("start_idx")
        end_idx = func.get("end_idx")
        if not isinstance(start_idx, int) or not isinstance(end_idx, int):
            continue
        if start_idx < 0 or end_idx <= start_idx or start_idx >= stream_len:
            continue
        func_code = code_stream[start_idx : min(end_idx, stream_len)]
        if is_agc:
            info = _agc_scope_info(func_code)
            if info is not None:
                func["lock_scope_info"] = info
            continue
        if has_sleeps:
            stripped = _strip_nested_callable_bodies(lang_id, func_code)
            func["has_blocking_sleep"] = _has_blocking_sleep(lang_id, stripped, rules=rules)
        if has_locks:
            calls_out = [str(c) for c in (func.get("calls_out_to") or ()) if isinstance(c, str)]
            func["lock_scope_info"] = analyze_lock_scope(lang_id, func_code, calls_out, rules=rules)


# ------------------------------------------------------------------------------
# Phase 4 call-graph yield topology computation
# ------------------------------------------------------------------------------


def _node(path: str, name: str, line: int) -> str:
    return f"{path}\x00{name}\x00{line}"


def _tarjan_scc_subgraph(
    nodes_subset: list[int],
    in_subset: list[bool],
    out_offsets: list[int],
    out_targets: list[int],
) -> list[list[int]]:
    """Iterative Tarjan SCC over the induced subgraph on *nodes_subset*.

    Returns SCCs in reverse topological order (sinks first), strictly O(V + E).
    """
    index_counter = 0
    indices: dict[int, int] = {}
    lowlink: dict[int, int] = {}
    on_stack: set[int] = set()
    tarjan_stack: list[int] = []
    sccs: list[list[int]] = []

    for start in nodes_subset:
        if start in indices:
            continue
        # Call stack frames: (node, edge_cursor, edge_end)
        call_stack: list[tuple[int, int, int]] = [(start, out_offsets[start], out_offsets[start + 1])]
        indices[start] = lowlink[start] = index_counter
        index_counter += 1
        tarjan_stack.append(start)
        on_stack.add(start)

        while call_stack:
            v, cur, end = call_stack[-1]
            if cur < end:
                call_stack[-1] = (v, cur + 1, end)
                w = out_targets[cur]
                if not in_subset[w]:
                    continue
                if w not in indices:
                    indices[w] = lowlink[w] = index_counter
                    index_counter += 1
                    tarjan_stack.append(w)
                    on_stack.add(w)
                    call_stack.append((w, out_offsets[w], out_offsets[w + 1]))
                elif w in on_stack and indices[w] < lowlink[v]:
                    lowlink[v] = indices[w]
            else:
                call_stack.pop()
                if call_stack:
                    parent = call_stack[-1][0]
                    if lowlink[v] < lowlink[parent]:
                        lowlink[parent] = lowlink[v]
                if lowlink[v] == indices[v]:
                    comp: list[int] = []
                    while True:
                        w = tarjan_stack.pop()
                        on_stack.remove(w)
                        comp.append(w)
                        if w == v:
                            break
                    sccs.append(comp)
    return sccs


def _func_ref(meta: tuple[str, str, int]) -> dict[str, Any]:
    path, name, line = meta
    return {"path": path, "name": name, "start_line": line}


def _hazard_kinds_for_hv(hv: dict[str, Any], *, blocking_sleep: bool | None = None) -> list[str]:
    kinds: list[str] = []
    if any((hv.get(s, 0) or 0) > 0 for s in HAZARD_NETWORK_IO_SIGNALS):
        kinds.append("network_io")
    if blocking_sleep is not False and any((hv.get(s, 0) or 0) > 0 for s in HAZARD_SLEEP_SIGNALS):
        kinds.append("sleep")
    return kinds


def compute_yield_topology(
    parsed_files: list[dict[str, Any]],
    fcall_sites: list[dict[str, Any]],
    work_budget: int = DEFAULT_WORK_BUDGET,
) -> tuple[dict[FunctionKey, dict[str, bool]], dict[str, Any]]:
    """Compute yield topology over the resolved function call graph.

    Returns ``(per_func_flags, repo_summary)`` where:
      - ``per_func_flags[(path, name, start_line)]`` is
        ``{"is_interruptible": bool, "in_critical_section": bool}``
      - ``repo_summary`` contains repo-level counts, ranked lists, hazards, and caveats.
    """
    nodes: list[str] = []
    node_meta: list[FunctionKey] = []
    is_real: list[bool] = []
    is_agc: list[bool] = []
    node_hv: list[dict[str, Any]] = []
    node_lock_info: list[dict[str, Any] | None] = []
    node_blocking_sleep: list[bool | None] = []
    seen_nodes: set[str] = set()

    for f in parsed_files or ():
        path = str(f.get("path") or "")
        agc_file = f.get("lang_id") == AGC_LANG
        for func in f.get("functions") or ():
            if not isinstance(func, dict):
                continue
            name = str(func.get("name") or "")
            line = int(func.get("start_line", 0) or 0)
            nid_str = _node(path, name, line)
            if nid_str in seen_nodes:
                continue
            seen_nodes.add(nid_str)
            nodes.append(nid_str)
            node_meta.append((path, name, line))
            is_real.append(not bool(func.get("is_synthetic_slice")))
            is_agc.append(agc_file)
            hv = func.get("hit_vector")
            node_hv.append(hv if isinstance(hv, dict) else {})
            lsi = func.get("lock_scope_info")
            node_lock_info.append(lsi if isinstance(lsi, dict) else None)
            hbs = func.get("has_blocking_sleep")
            node_blocking_sleep.append(hbs if isinstance(hbs, bool) else None)

    n = len(nodes)
    if n == 0:
        empty_summary = _empty_summary()
        return {}, empty_summary

    node_id_map: dict[str, int] = {nd: i for i, nd in enumerate(nodes)}

    # Collect confident edges, edge callee names, and ambiguous call counts.
    edges_dedup: dict[tuple[str, str], None] = {}
    edge_callees: dict[tuple[int, int], set[str]] = {}
    ambiguous_out: list[int] = [0] * n
    ambiguous_total = 0

    for s in fcall_sites or ():
        if not isinstance(s, dict):
            continue
        res = s.get("resolution")
        src_str = _node(str(s.get("src_path") or ""), str(s.get("src_name") or ""), int(s.get("src_line", 0) or 0))
        src_id = node_id_map.get(src_str)
        if src_id is None:
            continue
        # An AGC name resolves inside its own program, so one that names no routine is a jump through a memory cell.
        if res == "ambiguous" or (res == "external" and is_agc[src_id]):
            ambiguous_out[src_id] += 1
            ambiguous_total += 1
            continue
        if res not in CONFIDENT_RESOLUTIONS or s.get("dst_kind") != "function":
            continue
        dst_str = _node(str(s.get("dst_path") or ""), str(s.get("dst_name") or ""), int(s.get("dst_line", 0) or 0))
        dst_id = node_id_map.get(dst_str)
        if dst_id is None or dst_id == src_id:
            continue
        callee = s.get("callee")
        if is_agc[src_id] and callee in ((node_lock_info[src_id] or {}).get("schedules") or ()):
            continue  # run later by the Waitlist or the Executive, not under this caller
        edges_dedup.setdefault((src_str, dst_str), None)
        if isinstance(callee, str) and callee:
            edge_callees.setdefault((src_id, dst_id), set()).add(callee)

    index = GraphIndex(nodes, ((a, b, 1.0) for a, b in edges_dedup))
    out_offsets = index.out_offsets
    out_targets = index.out_targets
    in_offsets = index.in_offsets
    in_sources = index.in_sources

    # ------------------------------------------------------------------
    # 1. Mark surrender sites and lock holders
    # ------------------------------------------------------------------
    surrender_kinds: list[tuple[str, ...]] = [()] * n
    is_surrender: list[bool] = [False] * n
    surrender_by_kind: dict[str, int] = dict.fromkeys(SURRENDER_SIGNALS, 0)
    if any(is_agc):
        surrender_by_kind[YIELD_CALL] = 0

    lock_holders: list[tuple[int, str, str, set[str] | None, list[str]]] = []
    lock_holders_by_conf: dict[str, int] = {
        "scoped": 0,
        "paired_linear": 0,
        "unresolved": 0,
        "non_acquiring_excluded": 0,
    }

    total_real_functions = 0
    surrender_site_count = 0

    for v in range(n):
        if not is_real[v]:
            continue
        total_real_functions += 1
        hv = node_hv[v]
        lsi = node_lock_info[v]

        has_sync_locks = (hv.get("sync_locks", 0) or 0) > 0
        is_non_acquiring_lock = False
        if has_sync_locks:
            if lsi is not None:
                conf = str(lsi.get("confidence") or "unresolved")
                mech = str(lsi.get("mechanism") or conf)
                if conf == "non_acquiring":
                    is_non_acquiring_lock = True
                    lock_holders_by_conf["non_acquiring_excluded"] += 1
                else:
                    if conf not in ("scoped", "paired_linear", "unresolved"):
                        conf = "unresolved"
                    lock_holders_by_conf[conf] += 1
                    raw_locked = lsi.get("locked_calls")
                    locked_set: set[str] | None = (
                        {str(c) for c in raw_locked if isinstance(c, str)} if isinstance(raw_locked, list) else None
                    )
                    direct_haz = [str(h) for h in (lsi.get("direct_hazards") or ()) if isinstance(h, str)]
                    lock_holders.append((v, conf, mech, locked_set, direct_haz))
            else:
                # No intra-function lock scope extracted (e.g. legacy DB or synthetic input):
                # conservatively mark as unresolved rather than silently ignoring.
                lock_holders_by_conf["unresolved"] += 1
                lock_holders.append(
                    (
                        v,
                        "unresolved",
                        "unresolved_acquire",
                        None,
                        _hazard_kinds_for_hv(hv, blocking_sleep=node_blocking_sleep[v]),
                    )
                )

        kinds: list[str] = []
        for sig in SURRENDER_SIGNALS:
            if sig == "sync_locks" and is_non_acquiring_lock:
                continue
            if sig == "thread_sleeps" and node_blocking_sleep[v] is False:
                continue
            if (hv.get(sig, 0) or 0) > 0:
                kinds.append(sig)
                surrender_by_kind[sig] += 1
        if lsi is not None and lsi.get("yield_calls"):
            kinds.append(YIELD_CALL)
            surrender_by_kind[YIELD_CALL] += 1
        if kinds:
            is_surrender[v] = True
            surrender_kinds[v] = tuple(kinds)
            surrender_site_count += 1

    # ------------------------------------------------------------------
    # 2. Interruptible reach (reverse BFS from surrender sites, O(V + E))
    #    + deepest interruptible subtrees via SCC condensation DP, O(V + E)
    # ------------------------------------------------------------------
    is_interruptible: list[bool] = [False] * n
    q: deque[int] = deque()
    for v in range(n):
        if is_surrender[v]:
            is_interruptible[v] = True
            q.append(v)
    while q:
        v = q.popleft()
        for e in range(in_offsets[v], in_offsets[v + 1]):
            u = in_sources[e]
            if not is_interruptible[u]:
                is_interruptible[u] = True
                q.append(u)

    interruptible_nodes = [v for v in range(n) if is_interruptible[v]]
    interruptible_real_count = sum(1 for v in interruptible_nodes if is_real[v])

    # SCC condensation DP for deepest interruptible subtree.
    deepest_subtrees: list[dict[str, Any]] = []
    if interruptible_nodes:
        sccs = _tarjan_scc_subgraph(interruptible_nodes, is_interruptible, out_offsets, out_targets)
        comp_of: dict[int, int] = {}
        for cid, comp in enumerate(sccs):
            for v in comp:
                comp_of[v] = cid

        num_c = len(sccs)
        comp_depth: list[int] = [0] * num_c
        comp_anchor: list[int] = [-1] * num_c

        # sccs are in reverse topological order (sinks first).
        for cid, comp in enumerate(sccs):
            # Pick deterministic local surrender anchor if this SCC contains one.
            local_surrenders = [v for v in comp if is_surrender[v]]
            best_d = 0 if local_surrenders else -1
            best_anchor = min(local_surrenders, key=lambda v: node_meta[v]) if local_surrenders else -1

            for v in comp:
                for e in range(out_offsets[v], out_offsets[v + 1]):
                    w = out_targets[e]
                    if not is_interruptible[w]:
                        continue
                    w_cid = comp_of[w]
                    if w_cid == cid:
                        continue
                    cand_d = comp_depth[w_cid] + 1
                    cand_anchor = comp_anchor[w_cid]
                    if cand_d > best_d or (
                        cand_d == best_d
                        and cand_anchor != -1
                        and (best_anchor == -1 or node_meta[cand_anchor] < node_meta[best_anchor])
                    ):
                        best_d = cand_d
                        best_anchor = cand_anchor

            comp_depth[cid] = max(0, best_d)
            comp_anchor[cid] = best_anchor

        # Rank real interruptible functions by deepest chain to a surrender site.
        ranked_int: list[tuple[int, int, FunctionKey, int, int]] = []
        for v in interruptible_nodes:
            if not is_real[v]:
                continue
            cid = comp_of[v]
            d = comp_depth[cid]
            anc = comp_anchor[cid]
            fan_out = out_offsets[v + 1] - out_offsets[v]
            ranked_int.append((d, fan_out, node_meta[v], v, anc))
        ranked_int.sort(key=lambda item: (-item[0], -item[1], item[2]))
        for d, _fan_out, meta, v, anc in ranked_int[:TOP_K]:
            entry: dict[str, Any] = {
                **_func_ref(meta),
                "depth": d,
                "is_direct_surrender": is_surrender[v],
                "ambiguous_outgoing_calls": ambiguous_out[v],
            }
            if anc != -1:
                entry["anchor_site"] = {
                    **_func_ref(node_meta[anc]),
                    "surrender_kinds": list(surrender_kinds[anc]),
                }
            deepest_subtrees.append(entry)

    # ------------------------------------------------------------------
    # 3. Critical-section reach (forward BFS from locked calls, O(V + E))
    #    + per-lock-holder widest reach & sleep/network-IO hazards (budgeted)
    # ------------------------------------------------------------------
    # Map each lock holder to its direct locked callee node IDs.
    holder_seeds: list[tuple[int, str, str, list[int], list[str]]] = []
    all_seed_nodes: set[int] = set()
    scoped_seed_nodes: set[int] = set()

    for h, conf, mech, locked_set, direct_haz in lock_holders:
        seeds: list[int] = []
        for e in range(out_offsets[h], out_offsets[h + 1]):
            dst = out_targets[e]
            if locked_set is None:
                seeds.append(dst)
            else:
                callees_on_edge = edge_callees.get((h, dst))
                if callees_on_edge and (callees_on_edge & locked_set):
                    seeds.append(dst)
        holder_seeds.append((h, conf, mech, seeds, direct_haz))
        all_seed_nodes.update(seeds)
        if conf in ("scoped", "paired_linear"):
            scoped_seed_nodes.update(seeds)

    # A masked stretch ends inside the first routine it reaches that lifts the mask, so its reach stops there.
    ends_mask = [is_agc[v] and bool((node_lock_info[v] or {}).get("unmasks")) for v in range(n)]

    def _multi_forward_bfs(seeds: set[int]) -> list[bool]:
        visited = [False] * n
        dq: deque[int] = deque()
        for s_node in seeds:
            if not visited[s_node]:
                visited[s_node] = True
                dq.append(s_node)
        while dq:
            u = dq.popleft()
            if ends_mask[u]:
                continue
            for e in range(out_offsets[u], out_offsets[u + 1]):
                w = out_targets[e]
                if not visited[w]:
                    visited[w] = True
                    dq.append(w)
        return visited

    in_critical_section = _multi_forward_bfs(all_seed_nodes)
    in_critical_section_scoped = _multi_forward_bfs(scoped_seed_nodes)

    in_cs_real_count = sum(1 for v in range(n) if is_real[v] and in_critical_section[v])
    in_cs_scoped_count = sum(1 for v in range(n) if is_real[v] and in_critical_section_scoped[v])
    in_cs_unresolved_only_count = in_cs_real_count - in_cs_scoped_count

    # Per-lock-holder widest reach + critical-section hazards under WorkBudget.
    budget = WorkBudget(work_budget)
    budget_exhausted = False
    widest_reaches_raw: list[dict[str, Any]] = []
    hazards_raw: list[dict[str, Any]] = []

    # Sort lock holders deterministically by (path, name, start_line).
    holder_seeds.sort(key=lambda item: node_meta[item[0]])

    for h, conf, mech, seeds, direct_haz in holder_seeds:
        if direct_haz:
            hazards_raw.append(
                {
                    "lock_holder": _func_ref(node_meta[h]),
                    "target": _func_ref(node_meta[h]),
                    "hazard_kinds": list(direct_haz),
                    "hop_depth": 0,
                    "confidence": conf,
                    "mechanism": mech,
                }
            )
        if not seeds:
            continue
        if budget_exhausted:
            continue
        try:
            visited_dist: dict[int, int] = {}
            dq: deque[int] = deque()
            for s_node in seeds:
                if s_node not in visited_dist:
                    visited_dist[s_node] = 1
                    dq.append(s_node)
            max_d = 1
            ambig_in_reach = ambiguous_out[h]
            while dq:
                u = dq.popleft()
                du = visited_dist[u]
                if du > max_d:
                    max_d = du
                ambig_in_reach += ambiguous_out[u]
                if is_real[u]:
                    # AGC has neither hazard: sleeping lifts the mask, and `io` is a write to a hardware channel.
                    h_kinds = (
                        [] if is_agc[u] else _hazard_kinds_for_hv(node_hv[u], blocking_sleep=node_blocking_sleep[u])
                    )
                    if h_kinds:
                        hazards_raw.append(
                            {
                                "lock_holder": _func_ref(node_meta[h]),
                                "target": _func_ref(node_meta[u]),
                                "hazard_kinds": h_kinds,
                                "hop_depth": du,
                                "confidence": conf,
                                "mechanism": mech,
                            }
                        )
                if ends_mask[u]:
                    continue
                deg = out_offsets[u + 1] - out_offsets[u]
                budget.charge(deg + 1)
                for e in range(out_offsets[u], out_offsets[u + 1]):
                    w = out_targets[e]
                    if w not in visited_dist:
                        visited_dist[w] = du + 1
                        dq.append(w)
            real_reached = sum(1 for u in visited_dist if is_real[u])
            if real_reached > 0:
                widest_reaches_raw.append(
                    {
                        "anchor_site": _func_ref(node_meta[h]),
                        "confidence": conf,
                        "mechanism": mech,
                        "reach_count": real_reached,
                        "max_depth": max_d,
                        "ambiguous_call_sites": ambig_in_reach,
                    }
                )
        except WorkBudgetExceeded:
            budget_exhausted = True

    widest_reaches_raw.sort(
        key=lambda r: (
            -r["reach_count"],
            -r["max_depth"],
            r["anchor_site"]["path"],
            r["anchor_site"]["start_line"],
            r["anchor_site"]["name"],
        )
    )

    _CONF_RANK = {"scoped": 0, "paired_linear": 1, "unresolved": 2}
    hazards_raw.sort(
        key=lambda r: (
            _CONF_RANK.get(r["confidence"], 3),
            0 if "sleep" in r["hazard_kinds"] else 1,
            r["hop_depth"],
            r["lock_holder"]["path"],
            r["lock_holder"]["start_line"],
            r["target"]["path"],
            r["target"]["start_line"],
        )
    )

    # ------------------------------------------------------------------
    # 4. Yield-free regions (call subtrees with no surrender site)
    # ------------------------------------------------------------------
    is_yield_free = [is_real[v] and not is_interruptible[v] for v in range(n)]
    yield_free_count = sum(1 for flag in is_yield_free if flag)

    # A yield-free region root is a yield-free function with either no yield-free
    # callers or at least one interruptible caller (boundary entry).
    yf_roots: list[int] = []
    for v in range(n):
        if not is_yield_free[v]:
            continue
        has_yf_caller = False
        has_int_caller = False
        for e in range(in_offsets[v], in_offsets[v + 1]):
            u = in_sources[e]
            if is_yield_free[u]:
                has_yf_caller = True
            elif is_interruptible[u]:
                has_int_caller = True
        if not has_yf_caller or has_int_caller:
            yf_roots.append(v)

    yf_roots.sort(key=lambda v: node_meta[v])
    yf_regions_raw: list[dict[str, Any]] = []
    yf_clean_count = 0
    yf_ambig_count = 0

    for r in yf_roots:
        if budget_exhausted:
            # Still classify root's own local ambiguity without walking subtree.
            if ambiguous_out[r] > 0:
                yf_ambig_count += 1
            else:
                yf_clean_count += 1
            continue
        try:
            visited_yf: dict[int, int] = {r: 0}
            dq_yf: deque[int] = deque([r])
            max_d = 0
            ambig_in_sub = 0
            while dq_yf:
                u = dq_yf.popleft()
                du = visited_yf[u]
                if du > max_d:
                    max_d = du
                ambig_in_sub += ambiguous_out[u]
                deg = out_offsets[u + 1] - out_offsets[u]
                budget.charge(deg + 1)
                for e in range(out_offsets[u], out_offsets[u + 1]):
                    w = out_targets[e]
                    if is_yield_free[w] and w not in visited_yf:
                        visited_yf[w] = du + 1
                        dq_yf.append(w)
            status = "ambiguous" if ambig_in_sub > 0 else "clean"
            if status == "ambiguous":
                yf_ambig_count += 1
            else:
                yf_clean_count += 1
            yf_regions_raw.append(
                {
                    "root_site": _func_ref(node_meta[r]),
                    "subtree_size": len(visited_yf),
                    "max_depth": max_d,
                    "ambiguous_call_sites": ambig_in_sub,
                    "dispatch_status": status,
                }
            )
        except WorkBudgetExceeded:
            budget_exhausted = True
            if ambiguous_out[r] > 0:
                yf_ambig_count += 1
            else:
                yf_clean_count += 1

    yf_regions_raw.sort(
        key=lambda r: (
            -r["subtree_size"],
            -r["max_depth"],
            r["root_site"]["path"],
            r["root_site"]["start_line"],
            r["root_site"]["name"],
        )
    )

    per_func_flags: dict[FunctionKey, dict[str, bool]] = {}
    for v in range(n):
        if is_real[v]:
            per_func_flags[node_meta[v]] = {
                "is_interruptible": is_interruptible[v],
                "in_critical_section": in_critical_section[v],
            }

    repo_summary: dict[str, Any] = {
        "counts": {
            "total_functions": total_real_functions,
            "surrender_site_functions": surrender_site_count,
            "surrender_by_kind": surrender_by_kind,
            "interruptible_functions": interruptible_real_count,
            "lock_holder_functions": len(lock_holders),
            "lock_holders_by_confidence": lock_holders_by_conf,
            "in_critical_section_functions": in_cs_real_count,
            "in_critical_section_scoped": in_cs_scoped_count,
            "in_critical_section_unresolved_only": in_cs_unresolved_only_count,
            "critical_section_hazard_count": len(hazards_raw),
            "yield_free_functions": yield_free_count,
            "yield_free_region_count": len(yf_roots),
            "yield_free_clean_regions": yf_clean_count,
            "yield_free_ambiguous_regions": yf_ambig_count,
            "ambiguous_call_sites_total": ambiguous_total,
            "work_budget_exhausted": budget_exhausted,
        },
        "deepest_interruptible_subtrees": deepest_subtrees,
        "widest_critical_section_reaches": widest_reaches_raw[:TOP_K],
        "critical_section_hazards": hazards_raw[:TOP_K],
        "largest_yield_free_regions": yf_regions_raw[:TOP_K],
        "caveats": [LOCK_SCOPE_CAVEAT, AMBIGUOUS_DISPATCH_CAVEAT, *([AGC_MASK_CAVEAT] if any(is_agc) else [])],
    }

    return per_func_flags, repo_summary


def _empty_summary() -> dict[str, Any]:
    return {
        "counts": {
            "total_functions": 0,
            "surrender_site_functions": 0,
            "surrender_by_kind": dict.fromkeys(SURRENDER_SIGNALS, 0),
            "interruptible_functions": 0,
            "lock_holder_functions": 0,
            "lock_holders_by_confidence": {
                "scoped": 0,
                "paired_linear": 0,
                "unresolved": 0,
                "non_acquiring_excluded": 0,
            },
            "in_critical_section_functions": 0,
            "in_critical_section_scoped": 0,
            "in_critical_section_unresolved_only": 0,
            "critical_section_hazard_count": 0,
            "yield_free_functions": 0,
            "yield_free_region_count": 0,
            "yield_free_clean_regions": 0,
            "yield_free_ambiguous_regions": 0,
            "ambiguous_call_sites_total": 0,
            "work_budget_exhausted": False,
        },
        "deepest_interruptible_subtrees": [],
        "widest_critical_section_reaches": [],
        "critical_section_hazards": [],
        "largest_yield_free_regions": [],
        "caveats": [LOCK_SCOPE_CAVEAT, AMBIGUOUS_DISPATCH_CAVEAT],
    }


def attach_yield_topology(
    parsed_files: list[dict[str, Any]],
    fcall_sites: list[dict[str, Any]],
    work_budget: int = DEFAULT_WORK_BUDGET,
) -> dict[str, Any]:
    """Compute yield topology, hang per-function reach flags on each function dict, and return repo summary."""
    per_func_flags, repo_summary = compute_yield_topology(parsed_files, fcall_sites, work_budget=work_budget)
    for f in parsed_files or ():
        path = str(f.get("path") or "")
        for func in f.get("functions") or ():
            if not isinstance(func, dict) or func.get("is_synthetic_slice"):
                continue
            key: FunctionKey = (path, str(func.get("name") or ""), int(func.get("start_line", 0) or 0))
            flags = per_func_flags.get(key)
            if flags is not None:
                func["is_interruptible"] = flags["is_interruptible"]
                func["in_critical_section"] = flags["in_critical_section"]
            else:
                func["is_interruptible"] = False
                func["in_critical_section"] = False
    return repo_summary
