# ==============================================================================
# GitGalaxy Core: Language-Neutral Temporal Verbs (#11521)
#
# PURPOSE:
# Generalises the temporal and concurrency control facts already lifted for
# CICS (`core/cics_tasks.py`) and JCL (`core/job_flow.py`) into a seven-verb
# language-neutral vocabulary so a CICS region, a JCL batch job, and a modern
# Go service emit directly comparable rows in `temporal_verb_data`:
#
#   defer          schedule/delay work for later (DELAY, timed START, POST,
#                  time.Sleep/After/AfterFunc/NewTimer/NewTicker/Tick)
#   await_event    block until an event/signal/message arrives (WAIT EVENT,
#                  WAIT EXTERNAL, WAITCICS, RETRIEVE, select, <-ch, Cond.Wait,
#                  signal.Notify/NotifyContext)
#   serialise      exclusive/RW/one-shot lock on a resource (ENQ/DEQ,
#                  Mutex/RWMutex Lock/Unlock/RLock/RUnlock/TryLock/TryRLock,
#                  sync.Once.Do, semaphore Acquire/Release)
#   spawn_detached start independent async work (RUN, START, START ATTACH,
#                  go <call>, errgroup.Go)
#   collect        reclaim/join spawned work (FETCH CHILD, FETCH ANY,
#                  FREE CHILD, WaitGroup.Wait, errgroup.Wait)
#   cancel         revoke deferred or spawned work (CANCEL, ctx cancel func,
#                  Timer.Stop, Ticker.Stop)
#   step_guard     gate a step/stage on prior step or cancellation state
#                  (JCL JOB/EXEC COND, JCL IF/ELSE, ctx.Err() guard,
#                  context.Canceled/DeadlineExceeded guard, if err := eg.Wait())
#
# Full specification and deliberate exclusions: `gitgalaxy/core/temporal_verbs.md`.
# Part of #11518 (the time-management axis).
#
# DISCIPLINE:
#   - CICS/JCL rows are mapped losslessly from the existing `cics_tasks` and
#     `job_flow` rows; those estate-specific tables are untouched.
#   - Go extraction uses linear single-pass literal/comment shielding and
#     bounded-scan regexes/argument extraction (no AST, no unbounded quantifiers,
#     ReDoS-proof per `gitgalaxy/standards/how_to_add_a_language.md`).
# ==============================================================================
from __future__ import annotations

import bisect
import re
from typing import Any

TEMPORAL_VERBS: tuple[str, ...] = (
    "defer",
    "await_event",
    "serialise",
    "spawn_detached",
    "collect",
    "cancel",
    "step_guard",
)

SUPPORTED_DIALECTS: frozenset[str] = frozenset({"go"})

# Upper bound on forward scan when extracting a call's parenthesised argument list.
_MAX_ARG_SCAN = 400
# Maximum length kept for a timing or target expression.
_MAX_EXPR_LEN = 120


def _make_row(
    verb: str,
    source_verb: str,
    line: int,
    *,
    target: str | None = None,
    token: str | None = None,
    timing: str | None = None,
    detail: str | None = None,
) -> dict[str, Any]:
    return {
        "verb": verb,
        "source_verb": source_verb,
        "target": target,
        "token": token,
        "timing": timing,
        "detail": detail,
        "line": int(line or 0),
    }


# ==============================================================================
# CICS task control -> temporal verbs (lossless mapping of cics_tasks rows)
# ==============================================================================

_CICS_VERB_MAP: dict[str, tuple[str, str | None]] = {
    "RUN": ("spawn_detached", None),
    "START": ("spawn_detached", None),
    "START ATTACH": ("spawn_detached", None),
    "FETCH CHILD": ("collect", None),
    "FETCH ANY": ("collect", None),
    "FREE CHILD": ("collect", "free"),
    "RETRIEVE": ("await_event", None),
    "CANCEL": ("cancel", None),
    "DELAY": ("defer", None),
    "POST": ("defer", None),
    "WAIT EVENT": ("await_event", None),
    "WAIT EXTERNAL": ("await_event", None),
    "WAITCICS": ("await_event", None),
    "ENQ": ("serialise", "acquire"),
    "DEQ": ("serialise", "release"),
}


def _cics_detail(task: dict[str, Any], prefix: str | None) -> str | None:
    parts: list[str] = []
    if prefix:
        parts.append(prefix)
    ch = task.get("channel") or task.get("channel_operand")
    if ch:
        parts.append(f"CHANNEL({ch})")
    attrs = task.get("attributes")
    if attrs:
        parts.append(str(attrs))
    return " ".join(parts) or None


def map_cics_tasks_to_temporal_verbs(cics_tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map `cics_tasks` rows (`core/cics_tasks.py`) onto the 7-verb neutral vocabulary.

    A timed `EXEC CICS START` (one carrying a `timing` operand such as `INTERVAL` or
    `AFTER SECONDS`) emits both `spawn_detached` and `defer` so neither the detached
    spawn nor the scheduled delay is lost.
    """
    rows: list[dict[str, Any]] = []
    for task in cics_tasks:
        src_verb = str(task.get("verb") or "").upper()
        mapped = _CICS_VERB_MAP.get(src_verb)
        if mapped is None:
            continue
        neutral_verb, detail_prefix = mapped
        target = task.get("name") or task.get("candidates") or task.get("operand") or task.get("record")
        token = task.get("token")
        timing = task.get("timing")
        detail = _cics_detail(task, detail_prefix)
        line = int(task.get("line", 0) or 0)
        rows.append(
            _make_row(
                neutral_verb,
                src_verb,
                line,
                target=str(target) if target else None,
                token=str(token) if token else None,
                timing=str(timing) if timing else None,
                detail=detail,
            )
        )
        # Timed START both spawns a detached transaction and defers it.
        if src_verb == "START" and timing:
            rows.append(
                _make_row(
                    "defer",
                    src_verb,
                    line,
                    target=str(target) if target else None,
                    token=str(token) if token else None,
                    timing=str(timing),
                    detail=detail,
                )
            )
    return rows


# ==============================================================================
# JCL job flow -> temporal verbs (lossless mapping of JOB/STEP guards)
# ==============================================================================


def map_job_flow_to_temporal_verbs(job_flow: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Map conditional step guards in `job_flow` rows (`core/job_flow.py`) onto `step_guard`."""
    rows: list[dict[str, Any]] = []
    for item in job_flow:
        kind = str(item.get("kind") or "").upper()
        line = int(item.get("line", 0) or 0)
        if kind == "JOB":
            cond = item.get("cond")
            if cond:
                rows.append(
                    _make_row(
                        "step_guard",
                        "JOB COND",
                        line,
                        target=item.get("name"),
                        detail=str(cond),
                    )
                )
        elif kind == "STEP":
            target = item.get("step_name") or item.get("program") or item.get("proc")
            cond = item.get("cond")
            if cond:
                rows.append(
                    _make_row(
                        "step_guard",
                        "EXEC COND",
                        line,
                        target=str(target) if target else None,
                        detail=str(cond),
                    )
                )
            if_cond = item.get("if_cond")
            if if_cond:
                rows.append(
                    _make_row(
                        "step_guard",
                        "JCL IF",
                        line,
                        target=str(target) if target else None,
                        detail=str(if_cond),
                    )
                )
    return rows


# ==============================================================================
# Go temporal-verb extractor (single-pass shielding + bounded regexes)
# ==============================================================================


def _shield_go(code: str) -> str:
    """Single-pass linear shielder for Go strings, runes, raw strings, and comments.

    Replaces string/rune/comment interiors with spaces while preserving newlines
    so line numbers remain exact. Safe on raw Go source as well as PRISM streams.
    """
    n = len(code)
    out: list[str] = []
    i = 0
    while i < n:
        ch = code[i]
        # Line comment // ...
        if ch == "/" and i + 1 < n and code[i + 1] == "/":
            j = code.find("\n", i + 2)
            if j == -1:
                out.append(" " * (n - i))
                break
            out.append(" " * (j - i))
            i = j
            continue
        # Block comment /* ... */
        if ch == "/" and i + 1 < n and code[i + 1] == "*":
            j = code.find("*/", i + 2)
            end = n if j == -1 else j + 2
            segment = code[i:end]
            out.append("".join("\n" if c == "\n" else " " for c in segment))
            i = end
            continue
        # Raw string `...`
        if ch == "`":
            j = code.find("`", i + 1)
            end = n if j == -1 else j + 1
            segment = code[i:end]
            out.append("".join("\n" if c == "\n" else " " for c in segment))
            i = end
            continue
        # Interpreted string "..." or rune '...'
        if ch in ('"', "'"):
            quote = ch
            j = i + 1
            while j < n:
                c = code[j]
                if c == "\\":
                    j += 2
                    continue
                if c == quote:
                    j += 1
                    break
                if c == "\n":
                    break
                j += 1
            segment = code[i:j]
            out.append("".join("\n" if c == "\n" else " " for c in segment))
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _extract_call_args(text: str, open_paren: int) -> str:
    """Return the trimmed argument text inside `(...)` starting at `open_paren` (bounded)."""
    if open_paren >= len(text) or text[open_paren] != "(":
        return ""
    limit = min(len(text), open_paren + _MAX_ARG_SCAN)
    depth = 0
    i = open_paren
    while i < limit:
        c = text[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                inner = " ".join(text[open_paren + 1 : i].split())
                return inner[:_MAX_EXPR_LEN]
        i += 1
    return ""


def _split_top_args(arg_text: str) -> list[str]:
    """Split a bounded argument string on top-level commas."""
    if not arg_text:
        return []
    parts: list[str] = []
    depth = 0
    start = 0
    for i, c in enumerate(arg_text):
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth = max(0, depth - 1)
        elif c == "," and depth == 0:
            parts.append(arg_text[start:i].strip())
            start = i + 1
    parts.append(arg_text[start:].strip())
    return [p for p in parts if p]


def _last_segment(expr: str) -> str:
    return expr.rsplit(".", 1)[-1]


# ---- Go receiver-type & handle harvesting (all bounded, linear patterns) -----
_GO_IDENT = r"[A-Za-z_][A-Za-z0-9_]{0,60}"
_GO_RECV = r"[A-Za-z_][A-Za-z0-9_]{0,40}(?:\.[A-Za-z_][A-Za-z0-9_]{0,40}){0,3}"

_GO_WG_DECL = re.compile(
    rf"\b({_GO_IDENT})[ \t]+(?:\*?[ \t]*sync\.WaitGroup\b|:=?[ \t]*&?sync\.WaitGroup\b)"
    rf"|\b({_GO_RECV})\.(?:Add|Done)[ \t]*\("
)
_GO_EG_DECL = re.compile(
    rf"\b({_GO_IDENT})(?:[ \t]*,[ \t]*{_GO_IDENT})?[ \t]*:?=[ \t]*errgroup\.WithContext[ \t]*\("
    rf"|\b({_GO_IDENT})[ \t]+(?:\*?[ \t]*errgroup\.Group\b|:=?[ \t]*&?errgroup\.Group\b)"
)
_GO_COND_DECL = re.compile(
    rf"\b({_GO_IDENT})[ \t]*:?=[ \t]*sync\.NewCond[ \t]*\("
    rf"|\b({_GO_IDENT})[ \t]+\*?sync\.Cond\b"
)
_GO_ONCE_DECL = re.compile(rf"\b({_GO_IDENT})[ \t]+(?:\*?[ \t]*sync\.Once\b|:=?[ \t]*&?sync\.Once\b)")
_GO_SEM_DECL = re.compile(
    rf"\b({_GO_IDENT})[ \t]*:?=[ \t]*semaphore\.NewWeighted[ \t]*\("
    rf"|\b({_GO_IDENT})[ \t]+\*?semaphore\.Weighted\b"
)
_GO_TIMER_ASSIGN = re.compile(rf"\b({_GO_IDENT})[ \t]*:?=[ \t]*time\.(?:NewTimer|AfterFunc)[ \t]*\(")
_GO_TICKER_ASSIGN = re.compile(rf"\b({_GO_IDENT})[ \t]*:?=[ \t]*time\.NewTicker[ \t]*\(")
_GO_CANCEL_ASSIGN = re.compile(
    rf"\b({_GO_IDENT})[ \t]*,[ \t]*({_GO_IDENT})[ \t]*:?=[ \t]*"
    r"(?:context\.With(?:Cancel|Timeout|Deadline)(?:Cause)?|signal\.NotifyContext)[ \t]*\("
)
_GO_CTX_DECL = re.compile(
    rf"\b({_GO_IDENT})[ \t]+context\.Context\b"
    rf"|\b({_GO_IDENT})[ \t]*:?=[ \t]*(?:context\.(?:Background|TODO)[ \t]*\(|{_GO_RECV}\.Context[ \t]*\(\))"
)

# ---- Go temporal-verb match patterns (all bounded, ReDoS-proof) --------------
# 1. defer: time.Sleep / After / AfterFunc / NewTimer / NewTicker / Tick
_GO_TIME_DEFER = re.compile(
    rf"(?:\b({_GO_IDENT})[ \t]*:?=[ \t]*)?\btime\.(Sleep|AfterFunc|After|NewTimer|NewTicker|Tick)[ \t]*\("
)

# 2. await_event: select, channel receive <-expr, signal.Notify/NotifyContext
_GO_SELECT = re.compile(r"\bselect[ \t]*\{")
_GO_SIGNAL_NOTIFY = re.compile(r"\bsignal\.(NotifyContext|Notify)[ \t]*\(")
_GO_CHAN_ARROW = re.compile(r"<-")
# Keywords that may legally precede a unary `<-ch` receive expression.
_GO_RECV_PREV_KW = frozenset({"case", "return", "go", "defer", "if", "for", "else", "range"})
_GO_RECV_TARGET = re.compile(r"[ \t]*([A-Za-z_][A-Za-z0-9_]{0,40}(?:\.[A-Za-z_][A-Za-z0-9_]{0,40}){0,3}(?:\(\))?)")

# 3. serialise: Mutex/RWMutex methods, Once.Do, semaphore Acquire/TryAcquire/Release
_GO_MUTEX_CALL = re.compile(rf"\b({_GO_RECV})\.(Lock|Unlock|TryLock|RLock|RUnlock|TryRLock)[ \t]*\(")
_GO_ONCE_CALL = re.compile(rf"\b({_GO_RECV})\.Do[ \t]*\(")
_GO_SEM_CALL = re.compile(rf"\b({_GO_RECV})\.(Acquire|TryAcquire|Release)[ \t]*\(")

# 4. spawn_detached: `go <call>` / `go func(...)` and `<eg>.Go(...)`
_GO_SPAWN = re.compile(rf"(?<![.\w])go[ \t]+(func\b|{_GO_RECV}[ \t]*\()")
_GO_EG_GO = re.compile(rf"\b({_GO_RECV})\.Go[ \t]*\(")

# 5. collect / await_event (.Wait()): disambiguated by receiver type/name
_GO_WAIT_CALL = re.compile(rf"\b({_GO_RECV})\.Wait[ \t]*\(")

# 6. cancel: context cancel func calls and Timer/Ticker .Stop()
_GO_IDENT_CALL = re.compile(rf"(?<![.\w])({_GO_IDENT})[ \t]*\(")
_GO_STOP_CALL = re.compile(rf"\b({_GO_RECV})\.Stop[ \t]*\(")

# 7. step_guard: ctx.Err(), context.Canceled/DeadlineExceeded checks, if ... eg.Wait()
_GO_CTX_ERR = re.compile(rf"\b({_GO_RECV})\.Err[ \t]*\(\)")
_GO_CTX_ERR_SENTINEL = re.compile(r"\bcontext\.(Canceled|DeadlineExceeded)\b")

_MUTEX_META: dict[str, tuple[str, str]] = {
    "Lock": ("Mutex.Lock", "acquire"),
    "Unlock": ("Mutex.Unlock", "release"),
    "TryLock": ("Mutex.TryLock", "try_acquire"),
    "RLock": ("RWMutex.RLock", "acquire_read"),
    "RUnlock": ("RWMutex.RUnlock", "release_read"),
    "TryRLock": ("RWMutex.TryRLock", "try_acquire_read"),
}
_SEM_META: dict[str, tuple[str, str]] = {
    "Acquire": ("semaphore.Acquire", "acquire"),
    "TryAcquire": ("semaphore.TryAcquire", "try_acquire"),
    "Release": ("semaphore.Release", "release"),
}


def _is_wg_name(name: str) -> bool:
    low = _last_segment(name).lower()
    return low == "wg" or low.endswith("wg") or "waitgroup" in low


def _is_cond_name(name: str) -> bool:
    low = _last_segment(name).lower()
    return low in ("cond", "cv") or low.endswith("cond")


def _is_once_name(name: str) -> bool:
    low = _last_segment(name).lower()
    return "once" in low


def _is_sem_name(name: str) -> bool:
    low = _last_segment(name).lower()
    return low == "sem" or "semaphore" in low or low.endswith("sem")


def _is_timer_name(name: str) -> bool:
    return "timer" in _last_segment(name).lower()


def _is_ticker_name(name: str) -> bool:
    return "ticker" in _last_segment(name).lower()


def _is_cancel_name(name: str) -> bool:
    low = name.lower()
    return low == "cancel" or low.endswith("cancel")


def _is_ctx_name(name: str) -> bool:
    low = _last_segment(name).lower()
    return low == "ctx" or low.endswith("ctx") or "context" in low


def _prev_token_before(text: str, pos: int) -> tuple[str, str]:
    """Return (prev_non_space_char, prev_word) immediately before `pos` on the same line."""
    i = pos - 1
    while i >= 0 and text[i] in " \t":
        i -= 1
    if i < 0 or text[i] == "\n":
        return ("\n", "")
    ch = text[i]
    if ch.isalnum() or ch == "_":
        j = i
        while j > 0 and (text[j - 1].isalnum() or text[j - 1] == "_"):
            j -= 1
        return (ch, text[j : i + 1])
    return (ch, "")


def _is_func_decl_before(text: str, pos: int) -> bool:
    """True when `func ` immediately precedes `pos` (so `func cancel()` is a declaration, not a call)."""
    _, word = _prev_token_before(text, pos)
    return word == "func"


def _line_prefix(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    return text[start:pos]


def extract_go_temporal_verbs(code_stream: str) -> list[dict[str, Any]]:
    """Extract the seven language-neutral temporal verbs from a Go source / PRISM stream."""
    if not code_stream:
        return []
    shielded = _shield_go(code_stream)
    newlines = [i for i, ch in enumerate(shielded) if ch == "\n"]

    def line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    # ---- Harvest file-local receiver/handle bindings ----
    wg_vars: set[str] = set()
    for m in _GO_WG_DECL.finditer(shielded):
        name = m.group(1) or m.group(2)
        if name:
            wg_vars.add(name)
            wg_vars.add(_last_segment(name))

    eg_vars: set[str] = set()
    for m in _GO_EG_DECL.finditer(shielded):
        name = m.group(1) or m.group(2)
        if name:
            eg_vars.add(name)

    cond_vars: set[str] = set()
    for m in _GO_COND_DECL.finditer(shielded):
        name = m.group(1) or m.group(2)
        if name:
            cond_vars.add(name)

    once_vars: set[str] = set()
    for m in _GO_ONCE_DECL.finditer(shielded):
        once_vars.add(m.group(1))

    sem_vars: set[str] = set()
    for m in _GO_SEM_DECL.finditer(shielded):
        name = m.group(1) or m.group(2)
        if name:
            sem_vars.add(name)

    timer_vars: set[str] = {m.group(1) for m in _GO_TIMER_ASSIGN.finditer(shielded)}
    ticker_vars: set[str] = {m.group(1) for m in _GO_TICKER_ASSIGN.finditer(shielded)}
    cancel_vars: set[str] = set()
    ctx_vars: set[str] = set()
    for m in _GO_CANCEL_ASSIGN.finditer(shielded):
        if m.group(1) != "_":
            ctx_vars.add(m.group(1))
        if m.group(2) != "_":
            cancel_vars.add(m.group(2))
    for m in _GO_CTX_DECL.finditer(shielded):
        name = m.group(1) or m.group(2)
        if name and name != "_":
            ctx_vars.add(name)

    has_errgroup_hint = bool(eg_vars) or ("errgroup" in shielded)

    events: list[tuple[int, int, dict[str, Any]]] = []

    def emit(offset: int, order: int, row: dict[str, Any]) -> None:
        events.append((offset, order, row))

    # ---- 1. defer: time.Sleep / After / AfterFunc / NewTimer / NewTicker / Tick ----
    for m in _GO_TIME_DEFER.finditer(shielded):
        assigned = m.group(1)
        fn = m.group(2)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        timing = args[0] if args else None
        target = args[1] if fn == "AfterFunc" and len(args) >= 2 else None
        token = assigned if fn in ("NewTimer", "NewTicker", "AfterFunc") and assigned and assigned != "_" else None
        emit(
            m.start(),
            0,
            _make_row(
                "defer",
                f"time.{fn}",
                line_of(m.start()),
                target=target,
                token=token,
                timing=timing,
            ),
        )

    # ---- 2. await_event: select, <-ch, signal.Notify / NotifyContext ----
    for m in _GO_SELECT.finditer(shielded):
        emit(m.start(), 0, _make_row("await_event", "select", line_of(m.start())))

    for m in _GO_SIGNAL_NOTIFY.finditer(shielded):
        fn = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        target = args[0] if args else None
        emit(
            m.start(),
            0,
            _make_row("await_event", f"signal.{fn}", line_of(m.start()), target=target),
        )

    for m in _GO_CHAN_ARROW.finditer(shielded):
        pos = m.start()
        prev_ch, prev_word = _prev_token_before(shielded, pos)
        # Exclude `chan<- T` (send-only channel type) and `ch <- v` (channel send).
        if prev_word == "chan":
            continue
        if prev_word and prev_word not in _GO_RECV_PREV_KW:
            continue
        if prev_ch in (")", "]", "}"):
            continue
        # Exclude `<-chan T` (receive-only channel type).
        after = shielded[m.end() : m.end() + 90]
        if re.match(r"[ \t]*chan\b", after):
            continue
        tm = _GO_RECV_TARGET.match(after)
        target = tm.group(1) if tm else None
        emit(pos, 0, _make_row("await_event", "chan_recv", line_of(pos), target=target))

    # ---- 3. serialise: Mutex/RWMutex, Once.Do, semaphore Acquire/Release ----
    for m in _GO_MUTEX_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        src_verb, detail = _MUTEX_META[method]
        emit(m.start(), 0, _make_row("serialise", src_verb, line_of(m.start()), target=recv, detail=detail))

    for m in _GO_ONCE_CALL.finditer(shielded):
        recv = m.group(1)
        if recv in once_vars or _last_segment(recv) in once_vars or _is_once_name(recv):
            emit(m.start(), 0, _make_row("serialise", "Once.Do", line_of(m.start()), target=recv, detail="once"))

    for m in _GO_SEM_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if recv in sem_vars or _last_segment(recv) in sem_vars or _is_sem_name(recv):
            src_verb, detail = _SEM_META[method]
            emit(m.start(), 0, _make_row("serialise", src_verb, line_of(m.start()), target=recv, detail=detail))

    # ---- 4. spawn_detached: `go <call>` and `<eg>.Go(...)` ----
    for m in _GO_SPAWN.finditer(shielded):
        raw_target = m.group(1).rstrip("( \t")
        emit(
            m.start(),
            0,
            _make_row("spawn_detached", "go", line_of(m.start()), target=raw_target or "func"),
        )

    for m in _GO_EG_GO.finditer(shielded):
        recv = m.group(1)
        seg = _last_segment(recv)
        if recv in eg_vars or seg in eg_vars or (has_errgroup_hint and seg.lower() in ("g", "eg", "grp", "errgroup")):
            emit(
                m.start(),
                0,
                _make_row("spawn_detached", "errgroup.Go", line_of(m.start()), target=recv, token=recv),
            )

    # ---- 5. collect / await_event: .Wait() ----
    for m in _GO_WAIT_CALL.finditer(shielded):
        recv = m.group(1)
        seg = _last_segment(recv)
        line = line_of(m.start())
        if recv in eg_vars or seg in eg_vars:
            emit(m.start(), 0, _make_row("collect", "errgroup.Wait", line, target=recv, token=recv))
            # If wrapped in an `if` guard (`if err := g.Wait(); err != nil`), also emit `step_guard`.
            prefix = _line_prefix(shielded, m.start())
            if re.search(r"\bif\b", prefix):
                emit(
                    m.start(),
                    1,
                    _make_row("step_guard", "errgroup.Wait_guard", line, target=recv, token=recv),
                )
        elif recv in wg_vars or seg in wg_vars or _is_wg_name(recv):
            emit(m.start(), 0, _make_row("collect", "WaitGroup.Wait", line, target=recv, token=recv))
        elif recv in cond_vars or seg in cond_vars or _is_cond_name(recv):
            emit(m.start(), 0, _make_row("await_event", "Cond.Wait", line, target=recv))

    # ---- 6. cancel: context cancel func + Timer/Ticker .Stop() ----
    for m in _GO_IDENT_CALL.finditer(shielded):
        name = m.group(1)
        if (name in cancel_vars or _is_cancel_name(name)) and not _is_func_decl_before(shielded, m.start()):
            emit(
                m.start(),
                0,
                _make_row("cancel", "ctx.cancel", line_of(m.start()), target=name, token=name),
            )

    for m in _GO_STOP_CALL.finditer(shielded):
        recv = m.group(1)
        seg = _last_segment(recv)
        if recv in timer_vars or seg in timer_vars or _is_timer_name(recv):
            emit(m.start(), 0, _make_row("cancel", "Timer.Stop", line_of(m.start()), target=recv, token=recv))
        elif recv in ticker_vars or seg in ticker_vars or _is_ticker_name(recv):
            emit(m.start(), 0, _make_row("cancel", "Ticker.Stop", line_of(m.start()), target=recv, token=recv))

    # ---- 7. step_guard: ctx.Err() checks and context.Canceled / DeadlineExceeded guards ----
    for m in _GO_CTX_ERR.finditer(shielded):
        recv = m.group(1)
        seg = _last_segment(recv)
        if recv in ctx_vars or seg in ctx_vars or _is_ctx_name(recv):
            emit(
                m.start(),
                0,
                _make_row("step_guard", "ctx.Err", line_of(m.start()), target=recv, detail="context_err"),
            )

    for m in _GO_CTX_ERR_SENTINEL.finditer(shielded):
        sentinel = f"context.{m.group(1)}"
        emit(
            m.start(),
            0,
            _make_row("step_guard", "context_error_guard", line_of(m.start()), target=sentinel),
        )

    events.sort(key=lambda t: (t[0], t[1]))
    return [row for _, _, row in events]


def extract_temporal_verbs(dialect: str, code_stream: str) -> list[dict[str, Any]]:
    """Dispatch temporal-verb extraction for a non-mainframe dialect (currently Go)."""
    if dialect == "go":
        return extract_go_temporal_verbs(code_stream)
    return []
