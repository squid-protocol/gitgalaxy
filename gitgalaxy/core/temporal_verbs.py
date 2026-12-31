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

from gitgalaxy.core import agc_executive
from gitgalaxy.core.loop_pacing import paces_loop
from gitgalaxy.core.scarcity_bounds import _shield_strings_and_comments

TEMPORAL_VERBS: tuple[str, ...] = (
    "defer",
    "await_event",
    "serialise",
    "spawn_detached",
    "collect",
    "cancel",
    "step_guard",
)

SUPPORTED_DIALECTS: frozenset[str] = frozenset(
    {
        "go",
        "python",
        "java",
        "kotlin",
        "javascript",
        "c_cpp",
        "csharp",
        "rust",
        "agc_assembly",
    }
)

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
    rf"\b({_GO_IDENT})[ \t]{{1,8}}(?:\*[ \t]{{0,4}})?sync\.WaitGroup\b"
    rf"|\b({_GO_IDENT})[ \t]{{0,8}}:?=[ \t]{{0,8}}&?sync\.WaitGroup\b"
    rf"|\b({_GO_RECV})\.(?:Add|Done)[ \t]{{0,4}}\("
)
_GO_EG_DECL = re.compile(
    rf"\b({_GO_IDENT})(?:[ \t]{{0,4}},[ \t]{{0,4}}{_GO_IDENT})?[ \t]{{0,8}}:?=[ \t]{{0,8}}errgroup\.WithContext[ \t]{{0,4}}\("
    rf"|\b({_GO_IDENT})[ \t]{{1,8}}(?:\*[ \t]{{0,4}})?errgroup\.Group\b"
    rf"|\b({_GO_IDENT})[ \t]{{0,8}}:?=[ \t]{{0,8}}&?errgroup\.Group\b"
)
_GO_COND_DECL = re.compile(
    rf"\b({_GO_IDENT})[ \t]{{0,8}}:?=[ \t]{{0,8}}sync\.NewCond[ \t]{{0,4}}\("
    rf"|\b({_GO_IDENT})[ \t]{{1,8}}\*?sync\.Cond\b"
)
_GO_ONCE_DECL = re.compile(
    rf"\b({_GO_IDENT})[ \t]{{1,8}}(?:\*[ \t]{{0,4}})?sync\.Once\b"
    rf"|\b({_GO_IDENT})[ \t]{{0,8}}:?=[ \t]{{0,8}}&?sync\.Once\b"
)
_GO_SEM_DECL = re.compile(
    rf"\b({_GO_IDENT})[ \t]{{0,8}}:?=[ \t]{{0,8}}semaphore\.NewWeighted[ \t]{{0,4}}\("
    rf"|\b({_GO_IDENT})[ \t]{{1,8}}\*?semaphore\.Weighted\b"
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
_GO_RECV_TARGET = re.compile(r"^([A-Za-z_][A-Za-z0-9_]{0,40}(?:\.[A-Za-z_][A-Za-z0-9_]{0,40}){0,3}(?:\(\))?)")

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
        name = m.group(1) or m.group(2) or m.group(3)
        if name:
            wg_vars.add(name)
            wg_vars.add(_last_segment(name))

    eg_vars: set[str] = set()
    for m in _GO_EG_DECL.finditer(shielded):
        name = m.group(1) or m.group(2) or m.group(3)
        if name:
            eg_vars.add(name)

    cond_vars: set[str] = set()
    for m in _GO_COND_DECL.finditer(shielded):
        name = m.group(1) or m.group(2)
        if name:
            cond_vars.add(name)

    once_vars: set[str] = set()
    for m in _GO_ONCE_DECL.finditer(shielded):
        name = m.group(1) or m.group(2)
        if name:
            once_vars.add(name)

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
        after = shielded[m.end() : m.end() + 90].lstrip(" \t")
        if after.startswith("chan") and (len(after) == 4 or not (after[4].isalnum() or after[4] == "_")):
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


# ==============================================================================
# Shared linear-time string/comment shielders (Python, C-like, Rust, AGC)
# ==============================================================================


def _shield_c_like(code: str, *, backtick: bool = False, rust_lifetimes: bool = False) -> str:
    """Single-pass linear shielder for C/C++/Java/JS/TS/C#/Rust strings and comments."""
    n = len(code)
    out: list[str] = []
    i = 0
    while i < n:
        ch = code[i]
        if ch == "/" and i + 1 < n and code[i + 1] == "/":
            j = code.find("\n", i + 2)
            if j == -1:
                out.append(" " * (n - i))
                break
            out.append(" " * (j - i))
            i = j
            continue
        if ch == "/" and i + 1 < n and code[i + 1] == "*":
            j = code.find("*/", i + 2)
            end = n if j == -1 else j + 2
            out.append("".join("\n" if c == "\n" else " " for c in code[i:end]))
            i = end
            continue
        if backtick and ch == "`":
            j = i + 1
            while j < n:
                if code[j] == "\\":
                    j += 2
                    continue
                if code[j] == "`":
                    j += 1
                    break
                j += 1
            out.append("".join("\n" if c == "\n" else " " for c in code[i:j]))
            i = j
            continue
        if ch == '"':
            j = i + 1
            while j < n:
                c = code[j]
                if c == "\\":
                    j += 2
                    continue
                if c == '"':
                    j += 1
                    break
                if c == "\n":
                    break
                j += 1
            out.append("".join("\n" if c == "\n" else " " for c in code[i:j]))
            i = j
            continue
        if ch == "'":
            if rust_lifetimes:
                # Rust char literal is `'x'` or `'\x..'` (bounded <= 8 chars); `'a` is a lifetime.
                if i + 2 < n and code[i + 1] != "\\" and code[i + 2] == "'":
                    out.append("   ")
                    i += 3
                    continue
                if i + 1 < n and code[i + 1] == "\\":
                    close = code.find("'", i + 2, min(n, i + 10))
                    if close != -1:
                        out.append(" " * (close + 1 - i))
                        i = close + 1
                        continue
                out.append(ch)
                i += 1
                continue
            j = i + 1
            while j < n:
                c = code[j]
                if c == "\\":
                    j += 2
                    continue
                if c == "'":
                    j += 1
                    break
                if c == "\n":
                    break
                j += 1
            out.append("".join("\n" if c == "\n" else " " for c in code[i:j]))
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _shield_python(code: str) -> str:
    """Single-pass linear shielder for Python `#` comments and single/triple-quoted strings."""
    n = len(code)
    out: list[str] = []
    i = 0
    while i < n:
        ch = code[i]
        if ch == "#":
            j = code.find("\n", i + 1)
            if j == -1:
                out.append(" " * (n - i))
                break
            out.append(" " * (j - i))
            i = j
            continue
        if ch in ('"', "'"):
            if i + 2 < n and code[i : i + 3] == ch * 3:
                delim = ch * 3
                j = i + 3
                while j < n:
                    if code[j] == "\\":
                        j += 2
                        continue
                    if code[j : j + 3] == delim:
                        j += 3
                        break
                    j += 1
                out.append("".join("\n" if c == "\n" else " " for c in code[i:j]))
                i = j
                continue
            j = i + 1
            while j < n:
                c = code[j]
                if c == "\\":
                    j += 2
                    continue
                if c == ch:
                    j += 1
                    break
                if c == "\n":
                    break
                j += 1
            out.append("".join("\n" if c == "\n" else " " for c in code[i:j]))
            i = j
            continue
        out.append(ch)
        i += 1
    return "".join(out)


# ==============================================================================
# Python temporal-verb extractor
# ==============================================================================

_PY_IDENT = r"[A-Za-z_][A-Za-z0-9_]{0,50}"
_PY_RECV = r"[A-Za-z_][A-Za-z0-9_]{0,40}(?:\.[A-Za-z_][A-Za-z0-9_]{0,40}){0,3}"

_PY_LOCK_DECL = re.compile(
    rf"\b({_PY_RECV})[ \t]*=[ \t]*(?:threading|asyncio|multiprocessing)\."
    r"(?:Lock|RLock|Semaphore|BoundedSemaphore)[ \t]*\("
)
_PY_EVENT_DECL = re.compile(
    rf"\b({_PY_RECV})[ \t]*=[ \t]*(?:threading|asyncio|multiprocessing)\.(?:Event|Condition)[ \t]*\("
)
_PY_TASK_DECL = re.compile(
    rf"\b({_PY_RECV})[ \t]*=[ \t]*(?:asyncio\.(?:create_task|ensure_future)|threading\.(?:Thread|Timer)|"
    rf"multiprocessing\.Process|{_PY_RECV}\.submit)[ \t]*\("
)
_PY_EXEC_DECL = re.compile(rf"\b({_PY_RECV})[ \t]*=[ \t]*(?:ThreadPoolExecutor|ProcessPoolExecutor)[ \t]*\(")

_PY_DEFER = re.compile(
    rf"(?:\b({_PY_IDENT})[ \t]*=[ \t]*)?\b(?:(time|asyncio)\.sleep|(threading)\.Timer|"
    rf"{_PY_RECV}\.(call_later|call_at))[ \t]*\("
)
_PY_WAIT_FOR = re.compile(r"\basyncio\.wait_for[ \t]*\(")
_PY_SELECT = re.compile(r"\b(?:select\.select|signal\.(?:signal|pause))[ \t]*\(")
_PY_EVENT_WAIT = re.compile(rf"\b({_PY_RECV})\.wait[ \t]*\(")
_PY_LOCK_CALL = re.compile(rf"\b({_PY_RECV})\.(acquire|release)[ \t]*\(")
_PY_WITH_LOCK = re.compile(rf"\b(?:async[ \t]+)?with[ \t]+({_PY_RECV})[ \t]*:")
_PY_SPAWN = re.compile(
    rf"(?:\b({_PY_IDENT})[ \t]*=[ \t]*)?\b(?:asyncio\.(create_task|ensure_future)|"
    r"threading\.(Thread)|multiprocessing\.(Process))[ \t]*\("
)
_PY_SUBMIT = re.compile(rf"(?:\b({_PY_IDENT})[ \t]*=[ \t]*)?\b({_PY_RECV})\.submit[ \t]*\(")
_PY_COLLECT_CALL = re.compile(
    r"\b(?:asyncio\.(gather|wait)|(?:concurrent\.futures\.)?(as_completed)|concurrent\.futures\.(wait))[ \t]*\("
)
_PY_JOIN_OR_RESULT = re.compile(rf"\b({_PY_RECV})\.(join|result)[ \t]*\(")
_PY_CANCEL = re.compile(rf"\b({_PY_RECV})\.cancel[ \t]*\(")
_PY_EXCEPT_TEMPORAL = re.compile(r"\bexcept[ \t]+(?:\([^)\n]{0,120}\)|[A-Za-z0-9_.]{1,60})")
_PY_TEMPORAL_EXC = re.compile(r"\b(?:asyncio\.)?(CancelledError|TimeoutError)\b")
_PY_GUARD_CALL = re.compile(rf"\b({_PY_RECV})\.(cancelled|is_set)[ \t]*\(\)")


def _name_has(expr: str, *needles: str) -> bool:
    low = _last_segment(expr).lower()
    return any(n in low for n in needles)


def extract_python_temporal_verbs(code_stream: str) -> list[dict[str, Any]]:
    """Extract the seven language-neutral temporal verbs from Python source."""
    if not code_stream:
        return []
    shielded = _shield_python(code_stream)
    newlines = [i for i, ch in enumerate(shielded) if ch == "\n"]

    def line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    lock_vars = {m.group(1) for m in _PY_LOCK_DECL.finditer(shielded)}
    lock_segs = {_last_segment(v) for v in lock_vars}
    event_vars = {m.group(1) for m in _PY_EVENT_DECL.finditer(shielded)}
    event_segs = {_last_segment(v) for v in event_vars}
    task_vars = {m.group(1) for m in _PY_TASK_DECL.finditer(shielded)}
    task_segs = {_last_segment(v) for v in task_vars}
    exec_vars = {m.group(1) for m in _PY_EXEC_DECL.finditer(shielded)}
    exec_segs = {_last_segment(v) for v in exec_vars}

    events: list[tuple[int, int, dict[str, Any]]] = []

    def emit(offset: int, row: dict[str, Any], order: int = 0) -> None:
        events.append((offset, order, row))

    for m in _PY_DEFER.finditer(shielded):
        assigned = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        timing = args[0] if args else None
        if m.group(2):
            src = f"{m.group(2)}.sleep"
            emit(m.start(), _make_row("defer", src, line_of(m.start()), timing=timing))
        elif m.group(3):
            target = args[1] if len(args) >= 2 else None
            emit(
                m.start(),
                _make_row("defer", "threading.Timer", line_of(m.start()), target=target, token=assigned, timing=timing),
            )
        elif m.group(4):
            target = args[1] if len(args) >= 2 else None
            emit(
                m.start(),
                _make_row(
                    "defer", f"loop.{m.group(4)}", line_of(m.start()), target=target, token=assigned, timing=timing
                ),
            )

    for m in _PY_WAIT_FOR.finditer(shielded):
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        emit(
            m.start(),
            _make_row(
                "await_event",
                "asyncio.wait_for",
                line_of(m.start()),
                target=args[0] if args else None,
                timing=args[1] if len(args) >= 2 else None,
            ),
        )

    for m in _PY_SELECT.finditer(shielded):
        call_name = m.group(0).rstrip("( \t")
        emit(m.start(), _make_row("await_event", call_name, line_of(m.start())))

    for m in _PY_EVENT_WAIT.finditer(shielded):
        recv = m.group(1)
        if recv in event_vars or _last_segment(recv) in event_segs or _name_has(recv, "event", "cond", "barrier"):
            emit(m.start(), _make_row("await_event", "Event.wait", line_of(m.start()), target=recv))

    for m in _PY_LOCK_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if recv in lock_vars or _last_segment(recv) in lock_segs or _name_has(recv, "lock", "mutex", "sem"):
            emit(
                m.start(),
                _make_row("serialise", f"Lock.{method}", line_of(m.start()), target=recv, detail=method),
            )

    for m in _PY_WITH_LOCK.finditer(shielded):
        recv = m.group(1)
        if recv in lock_vars or _last_segment(recv) in lock_segs or _name_has(recv, "lock", "mutex", "sem"):
            emit(m.start(), _make_row("serialise", "with_lock", line_of(m.start()), target=recv, detail="scoped"))

    for m in _PY_SPAWN.finditer(shielded):
        assigned = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        if m.group(2):
            emit(
                m.start(),
                _make_row(
                    "spawn_detached",
                    f"asyncio.{m.group(2)}",
                    line_of(m.start()),
                    target=args[0] if args else None,
                    token=assigned,
                ),
            )
        elif m.group(3):
            emit(
                m.start(),
                _make_row("spawn_detached", "threading.Thread", line_of(m.start()), token=assigned),
            )
        elif m.group(4):
            emit(
                m.start(),
                _make_row("spawn_detached", "multiprocessing.Process", line_of(m.start()), token=assigned),
            )

    for m in _PY_SUBMIT.finditer(shielded):
        assigned, recv = m.group(1), m.group(2)
        if recv in exec_vars or _last_segment(recv) in exec_segs or _name_has(recv, "pool", "executor"):
            args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
            emit(
                m.start(),
                _make_row(
                    "spawn_detached",
                    "Executor.submit",
                    line_of(m.start()),
                    target=args[0] if args else recv,
                    token=assigned,
                ),
            )

    for m in _PY_COLLECT_CALL.finditer(shielded):
        if m.group(1):
            src = f"asyncio.{m.group(1)}"
        elif m.group(2):
            src = "futures.as_completed"
        else:
            src = "futures.wait"
        emit(m.start(), _make_row("collect", src, line_of(m.start())))

    for m in _PY_JOIN_OR_RESULT.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if recv in task_vars or _last_segment(recv) in task_segs:
            src = "Thread.join" if method == "join" else "Future.result"
            emit(m.start(), _make_row("collect", src, line_of(m.start()), target=recv, token=recv))
        elif method == "join" and _name_has(recv, "thread", "worker", "proc", "task"):
            emit(m.start(), _make_row("collect", "Thread.join", line_of(m.start()), target=recv, token=recv))
        elif method == "result" and _name_has(recv, "fut", "future", "task"):
            emit(m.start(), _make_row("collect", "Future.result", line_of(m.start()), target=recv, token=recv))

    for m in _PY_CANCEL.finditer(shielded):
        recv = m.group(1)
        if (
            recv in task_vars
            or _last_segment(recv) in task_segs
            or _name_has(recv, "task", "fut", "future", "timer", "handle")
        ):
            emit(m.start(), _make_row("cancel", "Task.cancel", line_of(m.start()), target=recv, token=recv))

    for m in _PY_EXCEPT_TEMPORAL.finditer(shielded):
        for em in _PY_TEMPORAL_EXC.finditer(m.group(0)):
            emit(
                m.start() + em.start(),
                _make_row("step_guard", "except_temporal", line_of(m.start()), target=em.group(1)),
            )

    for m in _PY_GUARD_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if method == "cancelled" and (
            recv in task_vars or _last_segment(recv) in task_segs or _name_has(recv, "task", "fut", "future")
        ):
            emit(m.start(), _make_row("step_guard", "cancelled_guard", line_of(m.start()), target=recv))
        elif method == "is_set" and (
            recv in event_vars or _last_segment(recv) in event_segs or _name_has(recv, "event", "stop", "cancel")
        ):
            emit(m.start(), _make_row("step_guard", "event_guard", line_of(m.start()), target=recv))

    events.sort(key=lambda t: (t[0], t[1]))
    return [row for _, _, row in events]


# ==============================================================================
# Java temporal-verb extractor
# ==============================================================================

_JAVA_RECV = r"[A-Za-z_][A-Za-z0-9_]{0,40}(?:\.[A-Za-z_][A-Za-z0-9_]{0,40}){0,3}"
_JAVA_DEFER = re.compile(
    r"\b(?:Thread\.sleep|TimeUnit\.([A-Z_]{2,20})\.sleep|CompletableFuture\.delayedExecutor|"
    rf"{_JAVA_RECV}\.(schedule(?:AtFixedRate|WithFixedDelay)?))[ \t]*\("
)
_JAVA_AWAIT = re.compile(rf"\b({_JAVA_RECV})\.(await|take)[ \t]*\(")
_JAVA_SYNC_KW = re.compile(r"\bsynchronized[ \t]*(?:\(|[A-Za-z_])")
_JAVA_LOCK_CALL = re.compile(rf"\b({_JAVA_RECV})\.(lock|unlock|tryLock|lockInterruptibly)[ \t]*\(")
_JAVA_SEM_CALL = re.compile(rf"\b({_JAVA_RECV})\.(acquire|tryAcquire|release)[ \t]*\(")
_JAVA_SPAWN_CF = re.compile(r"\b(?:CompletableFuture\.(runAsync|supplyAsync)|Thread\.(startVirtualThread))[ \t]*\(")
_JAVA_SPAWN_NEW_THREAD = re.compile(r"\bnew[ \t]+Thread[ \t]*\(")
_JAVA_SPAWN_EXEC = re.compile(rf"\b({_JAVA_RECV})\.(submit|execute)[ \t]*\(")
_JAVA_COLLECT_CF = re.compile(r"\bCompletableFuture\.(allOf|anyOf)[ \t]*\(")
_JAVA_COLLECT_CALL = re.compile(rf"\b({_JAVA_RECV})\.(get|join|awaitTermination)[ \t]*\(")
_JAVA_CANCEL = re.compile(rf"\b({_JAVA_RECV})\.(cancel|shutdownNow|interrupt)[ \t]*\(")
_JAVA_INTERRUPTED = re.compile(r"\bThread\.(?:currentThread\(\)\.isInterrupted|interrupted)[ \t]*\(\)")
_JAVA_CATCH_TEMPORAL = re.compile(
    r"\bcatch[ \t]*\([^)\n]{0,120}\b(InterruptedException|TimeoutException|CancellationException)\b"
)
_JAVA_FUT_GUARD = re.compile(rf"\b({_JAVA_RECV})\.(isCancelled|isDone)[ \t]*\(\)")
_JAVA_FUT_DECL = re.compile(
    r"\b(?:CompletableFuture|ScheduledFuture|Future)(?:<[^>\n]{0,60}>)?[ \t]+([A-Za-z_][A-Za-z0-9_]{0,40})\b"
)
_JAVA_EXEC_DECL = re.compile(r"\b(?:Scheduled)?ExecutorService[ \t]+([A-Za-z_][A-Za-z0-9_]{0,40})\b")


def extract_java_temporal_verbs(code_stream: str) -> list[dict[str, Any]]:
    """Extract the seven language-neutral temporal verbs from Java source."""
    if not code_stream:
        return []
    shielded = _shield_c_like(code_stream)
    newlines = [i for i, ch in enumerate(shielded) if ch == "\n"]

    def line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    fut_vars = {m.group(1) for m in _JAVA_FUT_DECL.finditer(shielded)}
    exec_vars = {m.group(1) for m in _JAVA_EXEC_DECL.finditer(shielded)}
    events: list[tuple[int, int, dict[str, Any]]] = []

    def emit(offset: int, row: dict[str, Any], order: int = 0) -> None:
        events.append((offset, order, row))

    for m in _JAVA_DEFER.finditer(shielded):
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        if m.group(1):
            emit(
                m.start(),
                _make_row(
                    "defer",
                    "TimeUnit.sleep",
                    line_of(m.start()),
                    timing=args[0] if args else None,
                    detail=m.group(1),
                ),
            )
        elif m.group(2):
            emit(
                m.start(),
                _make_row(
                    "defer",
                    f"ScheduledExecutor.{m.group(2)}",
                    line_of(m.start()),
                    target=args[0] if args else None,
                    timing=args[1] if len(args) >= 2 else None,
                ),
            )
        elif "delayedExecutor" in m.group(0):
            emit(
                m.start(),
                _make_row(
                    "defer",
                    "CompletableFuture.delayedExecutor",
                    line_of(m.start()),
                    timing=args[0] if args else None,
                ),
            )
        else:
            emit(m.start(), _make_row("defer", "Thread.sleep", line_of(m.start()), timing=args[0] if args else None))

    for m in _JAVA_AWAIT.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if method == "await" and _name_has(recv, "latch", "cond", "barrier", "phaser", "signal"):
            emit(m.start(), _make_row("await_event", "Condition.await", line_of(m.start()), target=recv))
        elif method == "take" and _name_has(recv, "queue", "q", "blocking", "channel"):
            emit(m.start(), _make_row("await_event", "BlockingQueue.take", line_of(m.start()), target=recv))

    for m in _JAVA_SYNC_KW.finditer(shielded):
        target = None
        if m.group(0).endswith("("):
            target = _extract_call_args(shielded, m.end() - 1) or None
        emit(m.start(), _make_row("serialise", "synchronized", line_of(m.start()), target=target, detail="acquire"))

    for m in _JAVA_LOCK_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        detail = "release" if method == "unlock" else ("try_acquire" if method == "tryLock" else "acquire")
        emit(m.start(), _make_row("serialise", f"Lock.{method}", line_of(m.start()), target=recv, detail=detail))

    for m in _JAVA_SEM_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if _name_has(recv, "sem", "semaphore"):
            detail = "release" if method == "release" else ("try_acquire" if method == "tryAcquire" else "acquire")
            emit(
                m.start(),
                _make_row("serialise", f"Semaphore.{method}", line_of(m.start()), target=recv, detail=detail),
            )

    for m in _JAVA_SPAWN_CF.finditer(shielded):
        fn = m.group(1) or m.group(2)
        src = f"CompletableFuture.{fn}" if m.group(1) else "Thread.startVirtualThread"
        emit(m.start(), _make_row("spawn_detached", src, line_of(m.start())))

    for m in _JAVA_SPAWN_NEW_THREAD.finditer(shielded):
        emit(m.start(), _make_row("spawn_detached", "new Thread", line_of(m.start())))

    for m in _JAVA_SPAWN_EXEC.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if recv in exec_vars or _last_segment(recv) in exec_vars or _name_has(recv, "exec", "pool", "scheduler"):
            emit(
                m.start(),
                _make_row("spawn_detached", f"Executor.{method}", line_of(m.start()), target=recv, token=recv),
            )

    for m in _JAVA_COLLECT_CF.finditer(shielded):
        emit(m.start(), _make_row("collect", f"CompletableFuture.{m.group(1)}", line_of(m.start())))

    for m in _JAVA_COLLECT_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if method == "awaitTermination":
            emit(
                m.start(),
                _make_row("collect", "Executor.awaitTermination", line_of(m.start()), target=recv, token=recv),
            )
        elif recv in fut_vars or _last_segment(recv) in fut_vars or _name_has(recv, "fut", "future", "task", "thread"):
            emit(m.start(), _make_row("collect", f"Future.{method}", line_of(m.start()), target=recv, token=recv))

    for m in _JAVA_CANCEL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if method == "shutdownNow":
            emit(m.start(), _make_row("cancel", "Executor.shutdownNow", line_of(m.start()), target=recv, token=recv))
        elif method == "cancel" and (
            recv in fut_vars or _last_segment(recv) in fut_vars or _name_has(recv, "fut", "future", "task", "timer")
        ):
            emit(m.start(), _make_row("cancel", "Future.cancel", line_of(m.start()), target=recv, token=recv))
        elif method == "interrupt" and _name_has(recv, "thread", "worker"):
            emit(m.start(), _make_row("cancel", "Thread.interrupt", line_of(m.start()), target=recv, token=recv))

    for m in _JAVA_INTERRUPTED.finditer(shielded):
        emit(m.start(), _make_row("step_guard", "Thread.isInterrupted", line_of(m.start())))

    for m in _JAVA_CATCH_TEMPORAL.finditer(shielded):
        emit(m.start(), _make_row("step_guard", "catch_temporal", line_of(m.start()), target=m.group(1)))

    for m in _JAVA_FUT_GUARD.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if recv in fut_vars or _last_segment(recv) in fut_vars or _name_has(recv, "fut", "future", "task"):
            emit(m.start(), _make_row("step_guard", f"Future.{method}", line_of(m.start()), target=recv))

    events.sort(key=lambda t: (t[0], t[1]))
    return [row for _, _, row in events]


# ==============================================================================
# Kotlin temporal-verb extractor (#12436)
# ==============================================================================

_KT_IDENT = r"[A-Za-z_][A-Za-z0-9_]{0,40}"
_KT_RECV = rf"{_KT_IDENT}(?:\??\.{_KT_IDENT}){{0,3}}"
_KT_TYPE_ARGS = r"(?:<[^<>\n]{0,80}(?:<[^<>\n]{0,60}>[^<>\n]{0,20}){0,3}>)?"
# A call by name: `(args)`, `(args) { block }` or `{ block }`. A receiver is looked up where the rule needs one.
_KT_CALL = re.compile(
    r"(?<![\w@])(?P<name>delay|withTimeoutOrNull|withTimeout|fixedRateTimer|timer|launchIn|launch|async|thread|select"
    r"|synchronized|withLock|withReentrantLock|withPermit|read|write|lockInterruptibly|lock|unlock|tryLock"
    r"|tryAcquire|acquire|release|schedule|scheduleAtFixedRate|scheduleWithFixedDelay|submit|execute|awaitTermination"
    r"|awaitAll|joinAll|awaitClose|await|take|receiveCatching|receive|join|get|cancelAndJoin|cancelChildren|cancel"
    r"|shutdownNow|interrupt|ensureActive|isCancelled|isDone|sleep|runAsync|supplyAsync|startVirtualThread|allOf|anyOf"
    r"|delayedExecutor|interrupted|Thread)" + _KT_TYPE_ARGS + r"[ \t]*(?P<open>[({])"
)
_KT_RECV_BEFORE = re.compile(
    rf"(?<![\w.?])({_KT_IDENT}(?:\??\.{_KT_IDENT}){{0,7}})(?:\(\)|\[[^\[\]\n]{{0,40}}\])?(?:!!|\?)?\.$"
)
# `val job = scope.launch {`: the name the spawned work is held by, which pairs it with its `join` or `cancel`.
_KT_BOUND_TO = re.compile(rf"\b({_KT_IDENT})[ \t]*=[ \t]*(?:{_KT_RECV}\??\.)?$")
_KT_DECLARES = re.compile(r"\b(?:fun|class|interface|object)\b[^=({]{0,160}$")
_KT_OWN_FUN = re.compile(rf"\bfun[ \t]+(?:<[^<>\n]{{0,80}}>[ \t]*)?({_KT_IDENT})[ \t]*\(")
# A property: `isActive` alone is the running coroutine's; Kotlin also reads the Java getters as properties.
_KT_PROPERTY = re.compile(
    rf"(?:\b({_KT_RECV}(?:\(\))?)\.)?\b(isActive|isCancelled|isDone|isInterrupted)\b(?![ \t]*[(=:])"
)
_KT_NAMED_ARG = re.compile(r"^[a-z]\w{0,40}[ ]?=(?!=)[ ]?")
_KT_CATCH = re.compile(
    r"\bcatch[ \t]*\([^)\n]{0,120}\b(TimeoutCancellationException|CancellationException|InterruptedException"
    r"|TimeoutException)\b"
)
_KT_VAL = rf"\b(?:val|var)[ \t]{{1,8}}({_KT_IDENT})[ \t]{{0,8}}(?::[ \t]{{0,8}}[\w.]{{1,60}}{_KT_TYPE_ARGS}\??[ \t]{{0,8}})?=[ \t]{{0,8}}"
_KT_WORK_DECL = re.compile(_KT_VAL + rf"(?:{_KT_RECV}\.)?(?:launch|async|thread|Thread|submit|supplyAsync|runAsync)\b")
_KT_WORK_TYPED = re.compile(
    rf"\b({_KT_IDENT})[ \t]*:[ \t]*(?:Job|CompletableJob|Deferred|Thread|(?:Completable|Scheduled)?Future)\b"
)
_KT_EXEC_DECL = re.compile(
    rf"\b({_KT_IDENT})[ \t]*(?::[ \t]*(?:Scheduled)?Executor(?:Service)?\b|=[ \t]*Executors\.|=[ \t]*ThreadPoolExecutor\b)"
)
_KT_EVENT_DECL = re.compile(
    _KT_VAL + r"(?:CountDownLatch\b|CyclicBarrier\b|(?:[\w.]{1,60}\.)?newCondition\b)"
    r"|" + rf"\b({_KT_IDENT})[ \t]*:[ \t]*(?:Condition|CountDownLatch|CyclicBarrier)\b"
)
_KT_WORK_NAMES = ("fut", "future", "task", "thread", "job", "deferred")
_KT_LOCK_DETAIL = {
    "unlock": "release",
    "release": "release",
    "tryLock": "try_acquire",
    "tryAcquire": "try_acquire",
    "read": "acquire_read",
}
_KT_BARE_DEFERS = frozenset({"delay", "fixedRateTimer", "timer"})
_KT_BARE_ONLY = _KT_BARE_DEFERS | {"withTimeout", "withTimeoutOrNull", "select", "synchronized", "thread", "Thread"}
_KT_STATIC = {
    "runAsync": ("spawn_detached", "CompletableFuture"),
    "supplyAsync": ("spawn_detached", "CompletableFuture"),
    "startVirtualThread": ("spawn_detached", "Thread"),
    "allOf": ("collect", "CompletableFuture"),
    "anyOf": ("collect", "CompletableFuture"),
    "interrupted": ("step_guard", "Thread"),
}


def _kt_has_block(text: str, open_pos: int) -> bool:
    """True when the call opened at *open_pos* takes a lambda: `{`, `(..) {` or `({ .. })`."""
    if text[open_pos] == "{":
        return True
    depth = 0
    for i in range(open_pos, min(len(text), open_pos + _MAX_ARG_SCAN)):
        if text[i] == "(":
            depth += 1
        elif text[i] == "{" and depth == 1:
            return True
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return text[i + 1 : i + 40].lstrip(" \t").startswith("{")
    return False


def _kt_call_row(
    name: str,
    recv: str | None,
    args: list[str],
    line: int,
    known: dict[str, set[str]],
    *,
    member: bool,
    block: bool,
    bound: str | None,
) -> dict[str, Any] | None:
    """The verb of one Kotlin call, or None when the name means something else here."""
    args = [_KT_NAMED_ARG.sub("", a) if name.startswith(("schedule", "delay", "withTimeout")) else a for a in args]
    first = args[0] if args else None
    last = _last_segment(recv).lower() if recv else ""

    def named(group: str, *needles: str) -> bool:
        return bool(recv) and (_last_segment(recv or "") in known[group] or any(n in last for n in needles))

    if name in _KT_STATIC:
        verb, owner = _KT_STATIC[name]
        return _make_row(verb, f"{owner}.{name}", line) if recv and recv.endswith(owner) else None
    if name in _KT_BARE_ONLY:
        if member:
            return None
        if name in ("withTimeout", "withTimeoutOrNull"):
            return _make_row("step_guard", name, line, timing=first)
        if name == "synchronized":
            return _make_row("serialise", name, line, target=first, detail="acquire")
        if name == "delay":
            return _make_row("defer", name, line, timing=first) if first else None
        if not block and name != "Thread":
            return None
        if name in _KT_BARE_DEFERS:
            period = next((a.partition("=")[2].strip() for a in args if a.startswith("period")), None)
            return _make_row("defer", name, line, timing=period)
        return _make_row("await_event" if name == "select" else "spawn_detached", name, line)

    if name == "sleep":
        if last == "thread":
            return _make_row("defer", "Thread.sleep", line, timing=first)
        if recv and "TimeUnit." in recv:
            return _make_row("defer", "TimeUnit.sleep", line, timing=first, detail=_last_segment(recv))
        return None
    if name == "delayedExecutor":
        return _make_row("defer", "CompletableFuture.delayedExecutor", line, timing=first) if recv else None
    if name.startswith("schedule"):
        if not args or not named("exec", "exec", "scheduler", "timer", "pool", "service"):
            return None
        # Java's order is (task, delay, unit); Kotlin's extension takes the delay first and the task as a block.
        delay_first = block and bool(first) and not (first or "").startswith("{")
        timing = first if delay_first else (args[1] if len(args) >= 2 else None)
        return _make_row("defer", f"ScheduledExecutor.{name}", line, target=None if block else first, timing=timing)

    if name in ("launch", "async"):  # `launcher.launch(intent)` starts an Android activity: no block
        return _make_row("spawn_detached", name, line, target=recv, token=bound) if block else None
    if name == "launchIn":
        return _make_row("spawn_detached", "Flow.launchIn", line, target=first) if member and first else None
    if name in ("submit", "execute"):
        if not named("exec", "exec", "pool", "scheduler"):
            return None
        return _make_row("spawn_detached", f"Executor.{name}", line, target=recv, token=recv)

    if name in ("withLock", "withReentrantLock"):
        return _make_row("serialise", f"Lock.{name}", line, target=recv, detail="acquire") if member else None
    if name == "withPermit":
        return _make_row("serialise", "Semaphore.withPermit", line, target=recv, detail="acquire") if member else None
    if name in ("read", "write"):  # ReentrantReadWriteLock.read { }
        if not (block and named("none", "lock")):
            return None
        return _make_row(
            "serialise", f"ReadWriteLock.{name}", line, target=recv, detail=_KT_LOCK_DETAIL.get(name, "acquire")
        )
    if name in ("lock", "unlock", "tryLock", "lockInterruptibly"):
        if not named("none", "lock", "mutex", "mtx"):
            return None
        return _make_row("serialise", f"Lock.{name}", line, target=recv, detail=_KT_LOCK_DETAIL.get(name, "acquire"))
    if name in ("acquire", "tryAcquire", "release"):
        if not named("none", "sem", "permit"):
            return None
        detail = _KT_LOCK_DETAIL.get(name, "acquire")
        return _make_row("serialise", f"Semaphore.{name}", line, target=recv, detail=detail)

    if name == "await":
        if not member:
            return None
        if len(args) >= 2 or last == "cond" or named("event", "latch", "condition", "barrier", "phaser", "signal"):
            return _make_row("await_event", "Condition.await", line, target=recv)
        if args:  # `callback.await(url)`: some other await
            return None
        return _make_row("collect", "Deferred.await", line, target=recv, token=recv)
    if name == "take":
        return (
            _make_row("await_event", "BlockingQueue.take", line, target=recv)
            if not args and named("none", "queue", "blocking", "channel")
            else None
        )
    if name in ("receive", "receiveCatching"):
        return (
            _make_row("await_event", f"Channel.{name}", line, target=recv)
            if not args and named("none", "channel", "chan", "mailbox")
            else None
        )
    if name == "awaitClose":
        return _make_row("await_event", name, line) if not member else None

    if name in ("awaitAll", "joinAll"):
        return _make_row("collect", name, line, target=recv or first)
    if name == "awaitTermination":
        return _make_row("collect", "Executor.awaitTermination", line, target=recv, token=recv) if recv else None
    if name in ("get", "join"):
        needles = _KT_WORK_NAMES if name == "join" else ("fut", "future")
        if not named("work", *needles):
            return None
        return _make_row("collect", f"{'Future' if name == 'get' else 'Job'}.{name}", line, target=recv, token=recv)

    if name in ("cancelAndJoin", "cancelChildren"):
        return _make_row("cancel", f"Job.{name}", line, target=recv, token=recv) if member else None
    if name == "shutdownNow":
        return _make_row("cancel", "Executor.shutdownNow", line, target=recv, token=recv) if recv else None
    if name == "interrupt":
        if not named("work", "thread", "worker"):
            return None
        return _make_row("cancel", "Thread.interrupt", line, target=recv, token=recv)
    if name == "cancel":
        if not named("work", *_KT_WORK_NAMES, "scope", "timer"):
            return None
        return _make_row("cancel", "Job.cancel", line, target=recv, token=recv)

    if name == "ensureActive":
        return _make_row("step_guard", name, line, target=recv)
    if name in ("isCancelled", "isDone"):
        return _make_row("step_guard", f"Future.{name}", line, target=recv) if named("work", *_KT_WORK_NAMES) else None
    return None


def extract_kotlin_temporal_verbs(code_stream: str) -> list[dict[str, Any]]:
    """Extract the seven language-neutral temporal verbs from Kotlin source: coroutines and java.util.concurrent."""
    if not code_stream:
        return []
    shielded = _shield_strings_and_comments(code_stream, "kotlin")
    newlines = [i for i, ch in enumerate(shielded) if ch == "\n"]

    def line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    own_functions = {m.group(1) for m in _KT_OWN_FUN.finditer(shielded)}
    known: dict[str, set[str]] = {
        "work": {m.group(1) for p in (_KT_WORK_DECL, _KT_WORK_TYPED) for m in p.finditer(shielded)},
        "exec": {m.group(1) for m in _KT_EXEC_DECL.finditer(shielded)},
        "event": {m.group(1) or m.group(2) for m in _KT_EVENT_DECL.finditer(shielded)},
        "none": set(),
    }
    events: list[tuple[int, dict[str, Any]]] = []

    for m in _KT_CALL.finditer(shielded):
        pos, name = m.start(), m.group("name")
        before = shielded[max(0, pos - 200) : pos]
        prefix = before[before.rfind("\n") + 1 :]
        if _KT_DECLARES.search(prefix):
            continue
        member = prefix.rstrip(" \t").endswith(".")
        if not member and name in own_functions:
            continue  # the file's own `delay(..)`
        if name == "Thread" and prefix.rstrip(" \t").endswith(":"):
            continue  # `class Worker : Thread(..)`
        recv_m = _KT_RECV_BEFORE.search(prefix) if member else None
        open_pos = m.start("open")
        args = _split_top_args(_extract_call_args(shielded, open_pos)) if m.group("open") == "(" else []
        block = _kt_has_block(shielded, open_pos)
        bound_m = _KT_BOUND_TO.search(prefix)
        row = _kt_call_row(
            name,
            recv_m.group(1) if recv_m else None,
            args,
            line_of(pos),
            known,
            member=member,
            block=block,
            bound=bound_m.group(1) if bound_m else None,
        )
        if row is not None:
            events.append((pos, row))

    in_coroutines = "kotlinx.coroutines" in shielded
    for m in _KT_PROPERTY.finditer(shielded):
        recv, name = m.group(1), m.group(2)
        low = _last_segment(recv).lower() if recv else ""
        if _KT_DECLARES.search(shielded[max(0, m.start() - 160) : m.start()].rpartition("\n")[2]):
            continue
        if recv is None:  # `user.isActive` is a field like any other
            wanted = (
                name == "isActive" and in_coroutines and shielded[max(0, m.start() - 1) : m.start()] in ("(", "!", " ")
            )
        else:
            wanted = recv in known["work"] or any(n in low for n in (*_KT_WORK_NAMES, "scope", "coroutinecontext"))
        if wanted:
            events.append((m.start(), _make_row("step_guard", name, line_of(m.start()), target=recv)))

    for m in _KT_CATCH.finditer(shielded):
        row = _make_row("step_guard", "catch_temporal", line_of(m.start()), target=m.group(1))
        events.append((m.start(), row))

    events.sort(key=lambda t: t[0])
    return [row for _, row in events]


# ==============================================================================
# JavaScript / TypeScript temporal-verb extractor
# ==============================================================================

_JS_IDENT = r"[A-Za-z_$][A-Za-z0-9_$]{0,40}"
_JS_RECV = r"[A-Za-z_$][A-Za-z0-9_$]{0,40}(?:\.[A-Za-z_$][A-Za-z0-9_$]{0,40}){0,3}"

_JS_DEFER = re.compile(
    rf"(?:\b(?:const|let|var)[ \t]+({_JS_IDENT})[ \t]*=[ \t]*)?"
    r"\b(setTimeout|setInterval|setImmediate|queueMicrotask)[ \t]*\("
)
_JS_AWAIT_EVT = re.compile(r"\b(?:addEventListener|Atomics\.wait|Promise\.race)[ \t]*\(")
_JS_WEBLOCKS = re.compile(r"\bnavigator\.locks\.request[ \t]*\(")
_JS_MUTEX_CALL = re.compile(rf"\b({_JS_RECV})\.(acquire|runExclusive|lock|unlock)[ \t]*\(")
_JS_WORKER = re.compile(
    rf"(?:\b(?:const|let|var)[ \t]+({_JS_IDENT})[ \t]*=[ \t]*)?\bnew[ \t]+(Worker|SharedWorker)[ \t]*\("
)
_JS_COLLECT = re.compile(r"\bPromise\.(all|allSettled|any)[ \t]*\(")
_JS_CLEAR = re.compile(r"\b(clearTimeout|clearInterval|clearImmediate)[ \t]*\(")
_JS_ABORT_CALL = re.compile(rf"\b({_JS_RECV})\.(abort|terminate)[ \t]*\(")
_JS_ABORT_DECL = re.compile(rf"\b(?:const|let|var)[ \t]+({_JS_IDENT})[ \t]*=[ \t]*new[ \t]+AbortController\b")
_JS_GUARD = re.compile(rf"\b({_JS_RECV})\.(aborted\b|throwIfAborted[ \t]*\(\))")


def extract_js_temporal_verbs(code_stream: str) -> list[dict[str, Any]]:
    """Extract the seven language-neutral temporal verbs from JavaScript/TypeScript."""
    if not code_stream:
        return []
    shielded = _shield_c_like(code_stream, backtick=True)
    newlines = [i for i, ch in enumerate(shielded) if ch == "\n"]

    def line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    abort_vars = {m.group(1) for m in _JS_ABORT_DECL.finditer(shielded)}
    events: list[tuple[int, int, dict[str, Any]]] = []

    def emit(offset: int, row: dict[str, Any], order: int = 0) -> None:
        events.append((offset, order, row))

    for m in _JS_DEFER.finditer(shielded):
        assigned, fn = m.group(1), m.group(2)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        timing = args[1] if fn in ("setTimeout", "setInterval") and len(args) >= 2 else None
        target = args[0] if args else None
        emit(
            m.start(),
            _make_row("defer", fn, line_of(m.start()), target=target, token=assigned, timing=timing),
        )

    for m in _JS_AWAIT_EVT.finditer(shielded):
        fn = m.group(0).rstrip("( \t")
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        emit(m.start(), _make_row("await_event", fn, line_of(m.start()), target=args[0] if args else None))

    for m in _JS_WEBLOCKS.finditer(shielded):
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        emit(
            m.start(),
            _make_row(
                "serialise", "WebLocks.request", line_of(m.start()), target=args[0] if args else None, detail="acquire"
            ),
        )

    for m in _JS_MUTEX_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if _name_has(recv, "mutex", "lock", "sem"):
            detail = "release" if method == "unlock" else "acquire"
            emit(m.start(), _make_row("serialise", f"Mutex.{method}", line_of(m.start()), target=recv, detail=detail))

    for m in _JS_WORKER.finditer(shielded):
        assigned, kind = m.group(1), m.group(2)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        emit(
            m.start(),
            _make_row(
                "spawn_detached",
                kind,
                line_of(m.start()),
                target=args[0] if args else None,
                token=assigned,
            ),
        )

    for m in _JS_COLLECT.finditer(shielded):
        emit(m.start(), _make_row("collect", f"Promise.{m.group(1)}", line_of(m.start())))

    for m in _JS_CLEAR.finditer(shielded):
        fn = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        tok = args[0] if args else None
        emit(m.start(), _make_row("cancel", fn, line_of(m.start()), target=tok, token=tok))

    for m in _JS_ABORT_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if method == "abort" and (
            recv in abort_vars or _last_segment(recv) in abort_vars or _name_has(recv, "abort", "controller", "ctrl")
        ):
            emit(m.start(), _make_row("cancel", "AbortController.abort", line_of(m.start()), target=recv, token=recv))
        elif method == "terminate" and _name_has(recv, "worker"):
            emit(m.start(), _make_row("cancel", "Worker.terminate", line_of(m.start()), target=recv, token=recv))

    for m in _JS_GUARD.finditer(shielded):
        recv, prop = m.group(1), m.group(2)
        if _name_has(recv, "signal", "abort"):
            src = "AbortSignal.throwIfAborted" if prop.startswith("throwIfAborted") else "AbortSignal.aborted"
            emit(m.start(), _make_row("step_guard", src, line_of(m.start()), target=recv))

    events.sort(key=lambda t: (t[0], t[1]))
    return [row for _, _, row in events]


# ==============================================================================
# C / C++ temporal-verb extractor
# ==============================================================================

_CC_RECV = r"[A-Za-z_][A-Za-z0-9_]{0,40}(?:(?:\.|->)[A-Za-z_][A-Za-z0-9_]{0,40}){0,3}"

_CC_DEFER = re.compile(
    r"\b(?:(?:std::)?this_thread::(sleep_for|sleep_until)|"
    r"(sleep|usleep|nanosleep|Sleep|alarm|timer_settime))[ \t]*\("
)
_CC_AWAIT_C = re.compile(r"\b(pthread_cond_(?:timed)?wait|epoll_p?wait|ppoll|poll|kevent|sigwait|sigsuspend)[ \t]*\(")
_CC_CV_WAIT = re.compile(rf"\b({_CC_RECV})\.(wait(?:_for|_until)?)[ \t]*\(")
_CC_SER_C = re.compile(
    r"\b(pthread_(?:mutex|rwlock|spin)_(?:try)?(?:rd|wr)?(?:un)?lock|sem_(?:try|timed)?wait|sem_post|"
    r"(?:std::)?call_once)[ \t]*\("
)
_CC_SER_RAII = re.compile(r"\b(?:std::)?(lock_guard|unique_lock|scoped_lock|shared_lock)[ \t]*<")
_CC_MUTEX_CALL = re.compile(rf"\b({_CC_RECV})\.(lock|unlock|try_lock)[ \t]*\(")
_CC_SPAWN = re.compile(r"\b(pthread_create|(?:std::)?(?:j?thread|async))[ \t]*[\(<]")
_CC_COLLECT_C = re.compile(r"\b(pthread_join|waitpid|wait4)[ \t]*\(")
_CC_COLLECT_CPP = re.compile(rf"\b({_CC_RECV})\.(join|get)[ \t]*\(\)")
_CC_CANCEL_C = re.compile(r"\b(pthread_cancel|timer_delete)[ \t]*\(")
_CC_CANCEL_CPP = re.compile(rf"\b({_CC_RECV})\.request_stop[ \t]*\(\)")
_CC_GUARD_STOP = re.compile(rf"\b({_CC_RECV})\.stop_requested[ \t]*\(\)")
_CC_GUARD_ERRNO = re.compile(r"\b(ETIMEDOUT|ECANCELED|(?:std::)?future_status::timeout)\b")


def extract_c_cpp_temporal_verbs(code_stream: str) -> list[dict[str, Any]]:
    """Extract the seven language-neutral temporal verbs from C / C++ source."""
    if not code_stream:
        return []
    shielded = _shield_c_like(code_stream)
    newlines = [i for i, ch in enumerate(shielded) if ch == "\n"]

    def line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    events: list[tuple[int, int, dict[str, Any]]] = []

    def emit(offset: int, row: dict[str, Any], order: int = 0) -> None:
        events.append((offset, order, row))

    for m in _CC_DEFER.finditer(shielded):
        fn = m.group(1) or m.group(2)
        src = f"std::this_thread::{m.group(1)}" if m.group(1) else fn
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        emit(m.start(), _make_row("defer", src, line_of(m.start()), timing=args[0] if args else None))

    for m in _CC_AWAIT_C.finditer(shielded):
        fn = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        emit(m.start(), _make_row("await_event", fn, line_of(m.start()), target=args[0] if args else None))

    for m in _CC_CV_WAIT.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if _name_has(recv.replace("->", "."), "cv", "cond"):
            emit(m.start(), _make_row("await_event", f"condition_variable.{method}", line_of(m.start()), target=recv))

    for m in _CC_SER_C.finditer(shielded):
        fn = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        detail = (
            "once" if fn.endswith("call_once") else ("release" if ("unlock" in fn or fn == "sem_post") else "acquire")
        )
        emit(
            m.start(),
            _make_row("serialise", fn, line_of(m.start()), target=args[0] if args else None, detail=detail),
        )

    for m in _CC_SER_RAII.finditer(shielded):
        emit(m.start(), _make_row("serialise", f"std::{m.group(1)}", line_of(m.start()), detail="scoped"))

    for m in _CC_MUTEX_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if _name_has(recv.replace("->", "."), "mu", "mutex", "lock", "mtx"):
            detail = "release" if method == "unlock" else ("try_acquire" if method == "try_lock" else "acquire")
            emit(m.start(), _make_row("serialise", f"mutex.{method}", line_of(m.start()), target=recv, detail=detail))

    for m in _CC_SPAWN.finditer(shielded):
        fn = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1)) if m.group(0).endswith("(") else []
        if fn == "pthread_create":
            emit(
                m.start(),
                _make_row(
                    "spawn_detached",
                    "pthread_create",
                    line_of(m.start()),
                    target=args[2] if len(args) >= 3 else None,
                    token=args[0] if args else None,
                ),
            )
        else:
            emit(
                m.start(),
                _make_row("spawn_detached", fn, line_of(m.start()), target=args[0] if args else None),
            )

    for m in _CC_COLLECT_C.finditer(shielded):
        fn = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        tok = args[0] if args else None
        emit(m.start(), _make_row("collect", fn, line_of(m.start()), target=tok, token=tok))

    for m in _CC_COLLECT_CPP.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        norm = recv.replace("->", ".")
        if method == "join" and _name_has(norm, "thread", "worker", "th", "thr"):
            emit(m.start(), _make_row("collect", "thread.join", line_of(m.start()), target=recv, token=recv))
        elif method == "get" and _name_has(norm, "fut", "future"):
            emit(m.start(), _make_row("collect", "future.get", line_of(m.start()), target=recv, token=recv))

    for m in _CC_CANCEL_C.finditer(shielded):
        fn = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        tok = args[0] if args else None
        emit(m.start(), _make_row("cancel", fn, line_of(m.start()), target=tok, token=tok))

    for m in _CC_CANCEL_CPP.finditer(shielded):
        recv = m.group(1)
        emit(m.start(), _make_row("cancel", "request_stop", line_of(m.start()), target=recv, token=recv))

    for m in _CC_GUARD_STOP.finditer(shielded):
        emit(m.start(), _make_row("step_guard", "stop_requested", line_of(m.start()), target=m.group(1)))

    for m in _CC_GUARD_ERRNO.finditer(shielded):
        emit(m.start(), _make_row("step_guard", "temporal_errno_guard", line_of(m.start()), target=m.group(1)))

    events.sort(key=lambda t: (t[0], t[1]))
    return [row for _, _, row in events]


# ==============================================================================
# C# temporal-verb extractor
# ==============================================================================

_CS_RECV = r"[A-Za-z_][A-Za-z0-9_]{0,40}(?:\.[A-Za-z_][A-Za-z0-9_]{0,40}){0,3}"

_CS_DEFER = re.compile(r"\b(Task\.Delay|Thread\.Sleep|new[ \t]+PeriodicTimer)[ \t]*\(")
_CS_AWAIT_EVT = re.compile(
    rf"\b(?:WaitHandle\.(WaitAny|WaitAll)|Task\.(WhenAny)|{_CS_RECV}\.(WaitOne|WaitForNextTickAsync))[ \t]*\("
)
_CS_LOCK_STMT = re.compile(r"\block[ \t]*\(")
_CS_MONITOR = re.compile(r"\bMonitor\.(Enter|Exit|TryEnter)[ \t]*\(")
_CS_SEM_CALL = re.compile(rf"\b({_CS_RECV})\.(WaitAsync|Release)[ \t]*\(")
_CS_RW_CALL = re.compile(rf"\b({_CS_RECV})\.(EnterReadLock|EnterWriteLock|ExitReadLock|ExitWriteLock)[ \t]*\(\)")
_CS_SPAWN = re.compile(r"\b(Task\.Run|Task\.Factory\.StartNew|ThreadPool\.QueueUserWorkItem)[ \t]*\(")
_CS_COLLECT = re.compile(r"\bTask\.(WhenAll|WaitAll)[ \t]*\(")
_CS_TASK_WAIT = re.compile(rf"\b({_CS_RECV})\.Wait[ \t]*\(")
_CS_CANCEL = re.compile(rf"\b({_CS_RECV})\.(CancelAsync|CancelAfter|Cancel)[ \t]*\(")
_CS_GUARD_CT = re.compile(rf"\b({_CS_RECV})\.(ThrowIfCancellationRequested[ \t]*\(\)|IsCancellationRequested\b)")
_CS_CATCH_TEMPORAL = re.compile(
    r"\bcatch[ \t]*\([^)\n]{0,120}\b(OperationCanceledException|TaskCanceledException|TimeoutException)\b"
)


def extract_csharp_temporal_verbs(code_stream: str) -> list[dict[str, Any]]:
    """Extract the seven language-neutral temporal verbs from C# source."""
    if not code_stream:
        return []
    shielded = _shield_c_like(code_stream)
    newlines = [i for i, ch in enumerate(shielded) if ch == "\n"]

    def line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    events: list[tuple[int, int, dict[str, Any]]] = []

    def emit(offset: int, row: dict[str, Any], order: int = 0) -> None:
        events.append((offset, order, row))

    for m in _CS_DEFER.finditer(shielded):
        fn = "PeriodicTimer" if "PeriodicTimer" in m.group(1) else m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        emit(m.start(), _make_row("defer", fn, line_of(m.start()), timing=args[0] if args else None))

    for m in _CS_AWAIT_EVT.finditer(shielded):
        if m.group(1):
            src = f"WaitHandle.{m.group(1)}"
        elif m.group(2):
            src = "Task.WhenAny"
        else:
            src = m.group(3)
        emit(m.start(), _make_row("await_event", src, line_of(m.start())))

    for m in _CS_LOCK_STMT.finditer(shielded):
        target = _extract_call_args(shielded, m.end() - 1) or None
        emit(m.start(), _make_row("serialise", "lock", line_of(m.start()), target=target, detail="acquire"))

    for m in _CS_MONITOR.finditer(shielded):
        method = m.group(1)
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        detail = "release" if method == "Exit" else ("try_acquire" if method == "TryEnter" else "acquire")
        emit(
            m.start(),
            _make_row(
                "serialise", f"Monitor.{method}", line_of(m.start()), target=args[0] if args else None, detail=detail
            ),
        )

    for m in _CS_SEM_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if _name_has(recv, "sem", "semaphore", "lock", "gate"):
            detail = "release" if method == "Release" else "acquire"
            emit(
                m.start(),
                _make_row("serialise", f"SemaphoreSlim.{method}", line_of(m.start()), target=recv, detail=detail),
            )

    for m in _CS_RW_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        detail = "release" if method.startswith("Exit") else "acquire"
        emit(
            m.start(),
            _make_row("serialise", f"ReaderWriterLockSlim.{method}", line_of(m.start()), target=recv, detail=detail),
        )

    for m in _CS_SPAWN.finditer(shielded):
        emit(m.start(), _make_row("spawn_detached", m.group(1), line_of(m.start())))

    for m in _CS_COLLECT.finditer(shielded):
        emit(m.start(), _make_row("collect", f"Task.{m.group(1)}", line_of(m.start())))

    for m in _CS_TASK_WAIT.finditer(shielded):
        recv = m.group(1)
        if _name_has(recv, "task", "work"):
            emit(m.start(), _make_row("collect", "Task.Wait", line_of(m.start()), target=recv, token=recv))

    for m in _CS_CANCEL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if _name_has(recv, "cts", "cancel", "source", "token"):
            emit(
                m.start(),
                _make_row("cancel", f"CancellationTokenSource.{method}", line_of(m.start()), target=recv, token=recv),
            )

    for m in _CS_GUARD_CT.finditer(shielded):
        emit(m.start(), _make_row("step_guard", "CancellationToken.guard", line_of(m.start()), target=m.group(1)))

    for m in _CS_CATCH_TEMPORAL.finditer(shielded):
        emit(m.start(), _make_row("step_guard", "catch_temporal", line_of(m.start()), target=m.group(1)))

    events.sort(key=lambda t: (t[0], t[1]))
    return [row for _, _, row in events]


# ==============================================================================
# Rust temporal-verb extractor
# ==============================================================================

_RS_RECV = r"[A-Za-z_][A-Za-z0-9_]{0,40}(?:\.[A-Za-z_][A-Za-z0-9_]{0,40}){0,3}"

_RS_DEFER = re.compile(r"\b(?:tokio::time::(sleep_until|sleep|interval_at|interval)|(?:std::)?thread::(sleep))[ \t]*\(")
_RS_SELECT = re.compile(r"\b(?:tokio::)?select![ \t]*\{")
_RS_SIGNAL = re.compile(r"\btokio::signal::ctrl_c[ \t]*\(")
_RS_CHAN_OR_CV = re.compile(rf"\b({_RS_RECV})\.(recv_timeout|recv|wait_timeout|wait)[ \t]*\(")
_RS_LOCK_CALL = re.compile(rf"\b({_RS_RECV})\.(try_lock|lock|try_read|try_write|read|write)[ \t]*\(")
_RS_SEM_CALL = re.compile(rf"\b({_RS_RECV})\.(acquire_owned|try_acquire|acquire)[ \t]*\(")
_RS_ONCE_CALL = re.compile(rf"\b({_RS_RECV})\.call_once[ \t]*\(")
_RS_SPAWN = re.compile(
    r"\b(?:tokio::(?:task::)?(spawn_blocking|spawn)|(?:std::)?thread::(spawn)|task::(spawn))[ \t]*\("
)
_RS_JOIN_MACRO = re.compile(r"\b(?:tokio::|futures::)?(try_join!|join!)[ \t]*\(")
_RS_COLLECT_CALL = re.compile(rf"\b({_RS_RECV})\.(join_next|join)[ \t]*\(\)")
_RS_CANCEL_CALL = re.compile(rf"\b({_RS_RECV})\.(abort|cancel)[ \t]*\(\)")
_RS_GUARD_TOK = re.compile(rf"\b({_RS_RECV})\.(is_cancelled|cancelled)[ \t]*\(\)")
_RS_TIMEOUT = re.compile(r"\btokio::time::timeout[ \t]*\(")


def extract_rust_temporal_verbs(code_stream: str) -> list[dict[str, Any]]:
    """Extract the seven language-neutral temporal verbs from Rust source."""
    if not code_stream:
        return []
    shielded = _shield_c_like(code_stream, rust_lifetimes=True)
    newlines = [i for i, ch in enumerate(shielded) if ch == "\n"]

    def line_of(offset: int) -> int:
        return bisect.bisect_left(newlines, offset) + 1

    events: list[tuple[int, int, dict[str, Any]]] = []

    def emit(offset: int, row: dict[str, Any], order: int = 0) -> None:
        events.append((offset, order, row))

    for m in _RS_DEFER.finditer(shielded):
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        src = f"tokio::time::{m.group(1)}" if m.group(1) else "thread::sleep"
        emit(m.start(), _make_row("defer", src, line_of(m.start()), timing=args[0] if args else None))

    for m in _RS_SELECT.finditer(shielded):
        emit(m.start(), _make_row("await_event", "select!", line_of(m.start())))

    for m in _RS_SIGNAL.finditer(shielded):
        emit(m.start(), _make_row("await_event", "tokio::signal::ctrl_c", line_of(m.start())))

    for m in _RS_CHAN_OR_CV.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if method.startswith("recv") and _name_has(recv, "rx", "recv", "chan", "receiver"):
            emit(m.start(), _make_row("await_event", f"Channel.{method}", line_of(m.start()), target=recv))
        elif method.startswith("wait") and _name_has(recv, "cv", "cond"):
            emit(m.start(), _make_row("await_event", f"Condvar.{method}", line_of(m.start()), target=recv))

    for m in _RS_LOCK_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if _name_has(recv, "mu", "mutex", "lock", "rw", "guard", "state"):
            kind = "Mutex" if "lock" in method else "RwLock"
            detail = "acquire_read" if "read" in method else "acquire"
            emit(m.start(), _make_row("serialise", f"{kind}.{method}", line_of(m.start()), target=recv, detail=detail))

    for m in _RS_SEM_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if _name_has(recv, "sem", "semaphore"):
            emit(
                m.start(),
                _make_row("serialise", f"Semaphore.{method}", line_of(m.start()), target=recv, detail="acquire"),
            )

    for m in _RS_ONCE_CALL.finditer(shielded):
        emit(m.start(), _make_row("serialise", "Once.call_once", line_of(m.start()), target=m.group(1), detail="once"))

    for m in _RS_SPAWN.finditer(shielded):
        if m.group(1):
            src = f"tokio::{m.group(1)}"
        elif m.group(2):
            src = "thread::spawn"
        else:
            src = "task::spawn"
        emit(m.start(), _make_row("spawn_detached", src, line_of(m.start())))

    for m in _RS_JOIN_MACRO.finditer(shielded):
        emit(m.start(), _make_row("collect", m.group(1), line_of(m.start())))

    for m in _RS_COLLECT_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if method == "join_next":
            emit(m.start(), _make_row("collect", "JoinSet.join_next", line_of(m.start()), target=recv, token=recv))
        elif _name_has(recv, "handle", "thread", "worker", "jh", "task"):
            emit(m.start(), _make_row("collect", "JoinHandle.join", line_of(m.start()), target=recv, token=recv))

    for m in _RS_CANCEL_CALL.finditer(shielded):
        recv, method = m.group(1), m.group(2)
        if method == "abort" and _name_has(recv, "handle", "task", "abort", "set", "jh"):
            emit(m.start(), _make_row("cancel", "JoinHandle.abort", line_of(m.start()), target=recv, token=recv))
        elif method == "cancel" and _name_has(recv, "cancel", "token", "tok", "ct"):
            emit(
                m.start(),
                _make_row("cancel", "CancellationToken.cancel", line_of(m.start()), target=recv, token=recv),
            )

    for m in _RS_GUARD_TOK.finditer(shielded):
        recv = m.group(1)
        if _name_has(recv, "cancel", "token", "tok", "ct"):
            emit(m.start(), _make_row("step_guard", "CancellationToken.guard", line_of(m.start()), target=recv))

    for m in _RS_TIMEOUT.finditer(shielded):
        args = _split_top_args(_extract_call_args(shielded, m.end() - 1))
        emit(
            m.start(),
            _make_row("step_guard", "tokio::time::timeout", line_of(m.start()), timing=args[0] if args else None),
        )

    events.sort(key=lambda t: (t[0], t[1]))
    return [row for _, _, row in events]


# ==============================================================================
# Apollo AGC Assembly temporal-verb extractor (Executive + Waitlist)
# ==============================================================================

# Verb for each Executive / Waitlist routine; `agc_executive` reads the calls and their arguments.
_AGC_VERBS: dict[str, str] = {
    **dict.fromkeys(agc_executive.TIMED_TASKS | agc_executive.CALLER_DELAYS, "defer"),
    **dict.fromkeys(agc_executive.JOB_STARTS, "spawn_detached"),
    **dict.fromkeys(agc_executive.TASK_CANCELS, "cancel"),
    **dict.fromkeys(agc_executive.UNIT_ENDS, "collect"),
    **dict.fromkeys(agc_executive.SLEEP_WAKE, "await_event"),
    **dict.fromkeys(agc_executive.RESTART_POINTS, "step_guard"),
    "PRIOCHNG": "step_guard",
}
_AGC_NEWJOB = re.compile(r"^(?:[^\s#]{1,24})?[ \t]{1,40}CCS[ \t]{1,40}NEWJOB\b", re.M)


def _agc_row(request: agc_executive.ExecutiveRequest) -> dict[str, Any]:
    routine, loaded = request.routine, request.loaded
    target, token, timing, detail = request.target, None, None, None
    if routine == "FIXDELAY":
        timing = request.words[0] if request.words else None
    elif routine in agc_executive.TIMED_TASKS or routine in agc_executive.CALLER_DELAYS:
        timing = loaded
    elif routine in agc_executive.SLEEP_WAKE:
        token = loaded  # the address slept on is the address woken
        detail = "wake" if routine == "JOBWAKE" else None
    elif routine in agc_executive.RESTART_POINTS:
        target = " ".join(request.words) or None
        detail = "restart_point"
    elif routine == "PRIOCHNG":
        detail = f"priority {loaded}" if loaded else "priority"
    elif loaded:
        detail = f"priority {loaded}"
    return _make_row(
        _AGC_VERBS[routine], routine, request.line, target=target, token=token, timing=timing, detail=detail
    )


def extract_agc_temporal_verbs(code_stream: str) -> list[dict[str, Any]]:
    """Extract the seven language-neutral temporal verbs from Apollo AGC assembly."""
    if not code_stream:
        return []
    rows = [_agc_row(request) for request in agc_executive.executive_requests(code_stream)]
    rows.extend(
        _make_row("serialise", op, line, detail="acquire" if op == "INHINT" else "release")
        for line, op in agc_executive.interrupt_switches(code_stream)
    )
    rows.extend(
        _make_row("step_guard", "CCS NEWJOB", code_stream.count("\n", 0, m.start()) + 1, target="NEWJOB")
        for m in _AGC_NEWJOB.finditer(code_stream)
    )
    rows.sort(key=lambda row: row["line"])
    return rows


_DIALECT_EXTRACTORS = {
    "go": extract_go_temporal_verbs,
    "python": extract_python_temporal_verbs,
    "java": extract_java_temporal_verbs,
    "kotlin": extract_kotlin_temporal_verbs,
    "javascript": extract_js_temporal_verbs,
    "c_cpp": extract_c_cpp_temporal_verbs,
    "csharp": extract_csharp_temporal_verbs,
    "rust": extract_rust_temporal_verbs,
    "agc_assembly": extract_agc_temporal_verbs,
}


# Waits that end by themselves, as spelled in `source_verb` -> the name to look for in the source (#12581). One of them
# says nothing about a schedule unless it paces a loop, and then `detail` says so. A ticker, a cron entry or a repeating
# timer is not here: it repeats by itself. Neither is a scheduled callback, which may re-arm itself.
ONE_SHOT_WAITS: dict[str, str] = {
    "time.Sleep": "time.Sleep",
    "time.After": "time.After",
    "time.NewTimer": "time.NewTimer",
    "time.sleep": "time.sleep",
    "asyncio.sleep": "asyncio.sleep",
    "Thread.sleep": "sleep",
    "TimeUnit.sleep": "sleep",
    "delay": "delay",
    "Task.Delay": "Task.Delay",
    "Thread.Sleep": "Thread.Sleep",
    "tokio::time::sleep": "tokio::time::sleep",
    "tokio::time::sleep_until": "tokio::time::sleep_until",
    "thread::sleep": "thread::sleep",
    "std::this_thread::sleep_for": "sleep_for",
    "std::this_thread::sleep_until": "sleep_until",
    "sleep": "sleep",
    "usleep": "usleep",
    "nanosleep": "nanosleep",
    "Sleep": "Sleep",
    "alarm": "alarm",
}
PACES_LOOP = "paces loop"


def _shield_for(dialect: str, code: str) -> str:
    if dialect == "go":
        return _shield_go(code)
    if dialect == "python":
        return _shield_python(code)
    return _shield_c_like(code, backtick=dialect == "javascript", rust_lifetimes=dialect == "rust")


def _mark_loop_pacing(dialect: str, code_stream: str, rows: list[dict[str, Any]]) -> None:
    """Say in `detail` which one-shot waits pace a loop (#12581)."""
    waits = [r for r in rows if r["verb"] == "defer" and r["source_verb"] in ONE_SHOT_WAITS]
    if not waits:
        return
    shielded = _shield_for(dialect, code_stream)
    starts = [0, *(i + 1 for i, ch in enumerate(shielded) if ch == "\n")]
    for row in waits:
        line = row["line"]
        if not 0 < line <= len(starts):
            continue
        pos = shielded.find(ONE_SHOT_WAITS[row["source_verb"]], starts[line - 1])
        end = starts[line] if line < len(starts) else len(shielded)
        if 0 <= pos < end and paces_loop(shielded, pos, row["timing"], indented=dialect == "python"):
            row["detail"] = f"{row['detail']}; {PACES_LOOP}" if row["detail"] else PACES_LOOP


def extract_temporal_verbs(dialect: str, code_stream: str) -> list[dict[str, Any]]:
    """Dispatch temporal-verb extraction for a non-mainframe dialect."""
    fn = _DIALECT_EXTRACTORS.get(dialect)
    if fn is None:
        return []
    rows = fn(code_stream)
    if dialect != "agc_assembly":
        _mark_loop_pacing(dialect, code_stream, rows)
    return rows
