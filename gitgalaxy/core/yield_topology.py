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


def _direct_hazards_in_regions(
    regions: list[str],
    rules: dict[str, Any] | None = None,
) -> list[str]:
    """Return sorted hazard kinds ('network_io', 'sleep') matching inside *regions*."""
    if not regions:
        return []
    combined = "\n".join(regions)
    hazards: set[str] = set()

    sleep_pat = rules.get("thread_sleeps") if isinstance(rules, dict) else None
    if sleep_pat is not None and hasattr(sleep_pat, "search"):
        if sleep_pat.search(combined):
            hazards.add("sleep")
    elif _FALLBACK_SLEEP_RE.search(combined):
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


def _unresolved_scope(mechanism: str, func_code: str, rules: dict[str, Any] | None) -> dict[str, Any]:
    """The fail-safe result: a lock is taken, so everything in the function may be under it."""
    return {
        "confidence": "unresolved",
        "mechanism": mechanism,
        "locked_calls": None,
        "direct_hazards": _direct_hazards_in_regions([func_code], rules=rules),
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
        return _unresolved_scope("unresolved_lock_block", func_code, rules)

    if guarded_regions:
        return {
            "confidence": "scoped",
            "mechanism": mechanism,
            "locked_calls": _callees_in_regions(guarded_regions, calls_out),
            "direct_hazards": _direct_hazards_in_regions(guarded_regions, rules=rules),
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
                    "direct_hazards": _direct_hazards_in_regions([between], rules=rules),
                }
        # Hand-rolled lock/unlock across branches, multiple locks, or unpaired acquire:
        # mark as unresolved and do NOT silently treat as not under a lock.
        return _unresolved_scope("unresolved_acquire", func_code, rules)

    # A lock block in a language with no scoper: fail safe.
    if _UNSCOPED_LOCK_USE_RE.search(func_code):
        return _unresolved_scope("unresolved_lock_block", func_code, rules)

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
        if not is_agc and (not isinstance(hv, dict) or (hv.get("sync_locks", 0) or 0) <= 0):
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


def _hazard_kinds_for_hv(hv: dict[str, Any]) -> list[str]:
    kinds: list[str] = []
    if any((hv.get(s, 0) or 0) > 0 for s in HAZARD_NETWORK_IO_SIGNALS):
        kinds.append("network_io")
    if any((hv.get(s, 0) or 0) > 0 for s in HAZARD_SLEEP_SIGNALS):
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
                lock_holders.append((v, "unresolved", "unresolved_acquire", None, _hazard_kinds_for_hv(hv)))

        kinds: list[str] = []
        for sig in SURRENDER_SIGNALS:
            if sig == "sync_locks" and is_non_acquiring_lock:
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
                    h_kinds = [] if is_agc[u] else _hazard_kinds_for_hv(node_hv[u])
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
