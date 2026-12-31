# ==============================================================================
# GitGalaxy Core: Deadline Propagation (#11523, Part of #11518)
#
# Measures whether a deadline-bearing parameter (`context.Context`, `timeout`,
# `deadline`, `CancellationToken`, `AbortSignal`, `Duration`, `Instant`, etc.)
# travels down the resolved function call graph from each production entry point,
# and reports the depth at which it dies (the propagation frontier).
#
# Supported languages:
#   Go, Python, Java, C#, JavaScript, TypeScript, Rust, Kotlin.
#
# Classifications per entry point (consumed directly by #11524 time-blindness):
#   - `carried`    : deadline parameter accepted and forwarded to callees that
#                    do IO/wait (or to an external/framework call, which is
#                    `carried` to the boundary and `unknown` beyond it).
#   - `dropped`    : accepted at the boundary (or depth d), then not passed
#                    further while callees below wait/do IO unbounded.
#   - `partial`    : used or passed on by a function that also calls something
#                    that waits/does IO without it (#12431).
#   - `absent`     : no deadline parameter at the entry point.
#   - `re-created` : a fresh timeout/deadline is minted mid-chain, discarding
#                    the caller's budget.
#
# Performance contract:
#   - All regexes are strictly linear-time (verified by `redos_recheck.py`) and
#     assembled from short readable literals (X-Ray entropy safe).
#   - Global IO/wait reachability is O(V + E) reverse BFS over native CSR
#     `GraphIndex`.
#   - Per-entry-point propagation walks are cycle-safe and guarded by a
#     deterministic `WorkBudget` (never wall-clock time).
# ==============================================================================
from __future__ import annotations

import re
from collections import deque
from typing import Any

from gitgalaxy.core import agc_executive
from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS
from gitgalaxy.core.clock_limits import find_clock_limits, reads_clock
from gitgalaxy.core.graph_engine import GraphIndex, WorkBudget, WorkBudgetExceeded
from gitgalaxy.core.path_roles import is_test_path

FunctionKey = tuple[str, str, int]  # (path, name, start_line)

# Languages currently implemented.
SUPPORTED_LANG_MAP: dict[str, str] = {
    "go": "go",
    "python": "python",
    "embedded_python": "python",
    "java": "java",
    "csharp": "csharp",
    "cs": "csharp",
    "javascript": "javascript",
    "typescript": "typescript",
    "rust": "rust",
    "kotlin": "kotlin",
    "cobol": "cobol",
    "pli": "pli",
    "hlasm": "hlasm",
    "agc_assembly": "agc_assembly",
}

# Signals indicating a function performs or initiates IO or waiting.
IO_WAIT_SIGNALS: tuple[str, ...] = (
    "io",
    "ipc_rpc_bridges",
    "thread_sleeps",
    "concurrency",
)

DEFAULT_WORK_BUDGET = 2_000_000
TOP_K = 50
_MAX_CALL_ARG_SCAN = 2000

# Pure language builtins that inspect/convert values rather than crossing an
# external IO/framework boundary (e.g. `isinstance(timeout, Timeout)`).
_PURE_BUILTINS: frozenset[str] = frozenset(
    {
        "isinstance",
        "issubclass",
        "type",
        "len",
        "str",
        "repr",
        "bool",
        "int",
        "float",
        "getattr",
        "hasattr",
        "setattr",
        "delattr",
        "id",
        "hash",
        "print",
        "format",
        "cap",
        "make",
        "new",
        "append",
        "copy",
        "delete",
        "panic",
        "recover",
        "Sprintf",
        "Errorf",
        "toString",
        "equals",
        "hashCode",
        "valueOf",
        "Objects",
        "requireNonNull",
        "nameof",
        "typeof",
        "clone",
        # Printing a deadline does not pass it on (#12431).
        "debug",
        "info",
        "warn",
        "warning",
        "error",
        "Printf",
        "Println",
        "Debugf",
        "Infof",
        "Warnf",
        "Noticef",
        "into",
        "from",
        "as_ref",
        "unwrap",
        "expect",
    }
)


# Per-language matching rules recorded in every summary and in
# docs/deadline_propagation_contract.md.
LANGUAGE_MATCHING_RULES: dict[str, dict[str, str]] = {
    "go": {
        "go_context_type": "Parameter typed `context.Context` (or `*context.Context`).",
        "go_deadline_param": (
            "Parameter named `ctx`, `context`, `timeout`, `deadline`, `*_timeout`, or `*_deadline` "
            "with a `time.Duration`, `time.Time`, or `Context` type."
        ),
        "recreation": (
            "`context.WithTimeout`/`WithDeadline` (including `*Cause`) rooted at "
            "`context.Background()` or `context.TODO()`, discarding the caller's context."
        ),
    },
    "python": {
        "py_timeout_param": (
            "Parameter named `timeout`, `timeouts`, `deadline`, `ctx`, `cancel_token`, "
            "`cancellation_token`, `cancel_scope`, `*_timeout`, or `*_deadline` "
            "(including keyword-only parameters; `**kwargs` is never guessed)."
        ),
        "py_timeout_type": (
            "Parameter type annotation referencing `Timeout`, `TimeoutTypes`, `CancelScope`, or `CancellationToken`."
        ),
        "recreation": (
            "Fresh literal/constant `timeout=<value>` or `asyncio.timeout(<value>)` / "
            "`asyncio.wait_for(..., timeout=<value>)` not referencing the caller's deadline parameter."
        ),
    },
    "java": {
        "java_deadline_type": (
            "Parameter typed `Deadline`, `Context` (gRPC/Netty), `CancellationToken`, or `Timeout`, or typed "
            "`Duration` / `Instant` with a name that says it is a limit (#12431)."
        ),
        "java_deadline_param": (
            "Parameter named `timeout`, `deadline`, `ctx`, `cancelToken`, `cancellationToken`, "
            "`*Timeout`, or `*Deadline`."
        ),
        "recreation": (
            "Fresh `Duration.of*`, `Instant.now().plus*`, `Deadline.after`, or `withDeadlineAfter` "
            "minted without referencing the caller's parameter; `Context.ROOT` is tracked as a drop."
        ),
    },
    "csharp": {
        "csharp_cancellation_token": "Parameter typed `CancellationToken`.",
        "csharp_deadline_param": (
            "Parameter typed `TimeSpan` or named `timeout`, `deadline`, `cancellationToken`, "
            "`cancelToken`, `*Timeout`, or `*Deadline`."
        ),
        "recreation": (
            "Fresh unlinked `new CancellationTokenSource(<literal_or_TimeSpan>)` discarding "
            "the caller's token; `CancellationToken.None` is tracked as a drop."
        ),
    },
    "javascript": {
        "js_abort_signal": "Parameter (or destructured option) named `signal`, `abortSignal`, or `abort_signal`.",
        "js_deadline_param": (
            "Parameter (or destructured option) named `timeout`, `timeoutMs`, `deadline`, `ctx`, "
            "`cancelToken`, `cancellationToken`, `*Timeout`, or `*Deadline`."
        ),
        "recreation": (
            "Fresh `AbortSignal.timeout(<literal>)`, unlinked `new AbortController()`, or "
            "`timeout: <literal>` not referencing the caller's parameter."
        ),
    },
    "typescript": {
        "ts_abort_signal": "Parameter typed `AbortSignal` or named `signal` / `abortSignal`.",
        "ts_deadline_param": (
            "Parameter (or destructured option) named `timeout`, `timeoutMs`, `deadline`, `ctx`, "
            "`cancelToken`, `cancellationToken`, `*Timeout`, or `*Deadline`."
        ),
        "recreation": (
            "Fresh `AbortSignal.timeout(<literal>)`, unlinked `new AbortController()`, or "
            "`timeout: <literal>` not referencing the caller's parameter."
        ),
    },
    "rust": {
        "rust_deadline_type": (
            "Parameter typed `CancellationToken`, or typed `Duration` / `Instant` with a name that says it is a limit."
        ),
        "rust_deadline_param": (
            "Parameter named `timeout`, `deadline`, `ctx`, `cancel_token`, `cancellation_token`, "
            "`*_timeout`, or `*_deadline`."
        ),
        "recreation": (
            "Fresh `Duration::from_*` or `tokio::time::timeout(Duration::from_*, ...)` "
            "not referencing the caller's parameter."
        ),
    },
    "kotlin": {
        "kotlin_deadline_type": (
            "Parameter typed `Deadline`, `Context`, or `CancellationToken`, or typed `Duration` / `Instant` with a "
            "name that says it is a limit."
        ),
        "kotlin_deadline_param": (
            "Parameter named `timeout`, `timeoutMillis`, `deadline`, `ctx`, `*Timeout`, or `*Deadline`."
        ),
        "recreation": (
            "Fresh `withTimeout(<literal>)`, `withTimeoutOrNull(<literal>)`, or `Duration.of*` "
            "not referencing the caller's parameter."
        ),
    },
    "cobol": {
        "cobol_using_deadline": (
            "`PROCEDURE DIVISION USING` / `ENTRY USING` parameter named `*TIMEOUT*`, `*DEADLINE*`, "
            "`*INTERVAL*`, `*WAIT*`, or `*DTIMOUT*`."
        ),
        "recreation": (
            "`EXEC CICS DELAY`/`START`/`POST` with a hardcoded literal `INTERVAL`/`FOR`/`SECONDS` "
            "not referencing the caller's parameter."
        ),
    },
    "pli": {
        "pli_deadline_param": (
            "`PROCEDURE`/`PROC` parameter named `*TIMEOUT*`, `*DEADLINE*`, `*INTERVAL*`, `*WAIT_TIME*`, or `CTX`."
        ),
        "recreation": (
            "`EXEC CICS DELAY`/`START`/`POST` or `DELAY(<literal>)` with a hardcoded literal "
            "not referencing the caller's parameter."
        ),
    },
    "hlasm": {
        "hlasm_deadline_param": (
            "Macro/CSECT parameter or `EXEC CICS`/`STIMER`/`DFHIC` operand referencing a symbolic "
            "timeout, deadline, or interval (`TIMEOUT`, `DEADLINE`, `INTERVAL`, `BINTVL`, `DINTVL`)."
        ),
        "recreation": (
            "`EXEC CICS DELAY`/`START`/`POST` or `STIMER`/`STIMERM`/`DFHIC` with a hardcoded literal "
            "interval not referencing the caller's parameter."
        ),
    },
    "agc_assembly": {
        "agc_waitlist_delay": (
            "Waitlist/Executive call (`WAITLIST`, `TWIDDLE`, `LONGCALL`, `DELAYJOB`, `VARDELAY`) "
            "loading a symbolic delay into accumulator `A` (via `agc_executive.executive_requests`)."
        ),
        "agc_task_cancel": "Explicit task cancellation via `KILLTASK` or `WAITKIL`.",
        "recreation": (
            "`FIXDELAY` or `WAITLIST`/`TWIDDLE`/`LONGCALL`/`DELAYJOB` loading a hardcoded delay "
            "constant (e.g. `5SEC`, `.5SEC`, `10CS`)."
        ),
    },
}

EXTERNAL_BOUNDARY_CAVEAT = (
    "A deadline passed into an external/framework call that cannot be traced inside "
    "this repository is reported as 'carried' to the boundary and 'unknown_beyond_external' "
    "beyond it. Runtime/framework default timeouts are unread."
)
AMBIGUOUS_DISPATCH_CAVEAT = (
    "Calls with 'ambiguous' resolution (call_resolver.py vocabulary) are not guessed; "
    "paths encountering them carry boundary_status 'unknown_ambiguous'."
)
DROPPED_AT_DEPTH_1_CAVEAT = (
    "A status of 'dropped' at frontier_depth 1 (accepted at the boundary, not forwarded "
    "to callees) is an architectural observation, not an error. Storing ctx/timeout on the "
    "function's own object (`self.timeout = timeout`) instead of passing it down the parameter "
    "chain also appears as a parameter-chain drop."
)
UNSUPPORTED_LANGUAGE_CAVEAT = (
    "Functions in 'unsupported_languages' were not analysed. They are not entry points here, "
    "and nothing is known about their deadlines."
)

# ------------------------------------------------------------------------------
# Strictly linear-time regexes (built from short parts for X-Ray entropy safety)
# ------------------------------------------------------------------------------

_IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*\b")
_IDENT_EXACT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Shared deadline parameter name tokens (checked in Python on individual param names)
_EXACT_DEADLINE_NAMES: frozenset[str] = frozenset(
    {
        "timeout",
        "timeouts",
        "timeoutms",
        "timeout_ms",
        "timeoutmillis",
        "timeout_millis",
        "timeoutsecs",
        "timeout_secs",
        "deadline",
        "deadlinems",
        "deadline_ms",
        "ctx",
        "cancel_token",
        "canceltoken",
        "cancellation_token",
        "cancellationtoken",
        "cancel_scope",
        "cancelscope",
    }
)
_SIGNAL_NAMES: frozenset[str] = frozenset({"signal", "abortsignal", "abort_signal"})
_DEADLINE_SUFFIXES: tuple[str, ...] = ("_timeout", "_deadline", "timeout", "deadline")

# #12431: a duration or an instant is a deadline only when its name says so. A cache age, a header date or an
# animation length has the same type.
_WAIT_LIMIT_NAMES: frozenset[str] = frozenset(
    {"until", "wait", "maxwait", "max_wait", "waittime", "wait_time", "budget", "timelimit", "time_limit", "expires_at"}
)
_LIMIT_WORD_RE = re.compile(r"time_?out|deadline", re.IGNORECASE)
_PLAIN_TIME_TYPE_RE = re.compile(r"\b(?:Duration|Instant)\b")
# `ctx` is a deadline only when its type, if written, is some kind of context or cancellation handle.
_CTX_TYPE_RE = re.compile(r"context|ctx|cancel|deadline|timeout|scope|\bany\b|\bobject\b", re.IGNORECASE)

# Go patterns
_GO_CONTEXT_TYPE_RE = re.compile(r"\bcontext\.Context\b")
_GO_DEADLINE_TYPE_RE = re.compile(r"\b(?:time\.Duration|time\.Time|Duration|Time|Context)\b")
_GO_TIMED_CTORS = ("WithTimeout", "WithDeadline", "WithTimeoutCause", "WithDeadlineCause")
_GO_ALL_CTORS = (*_GO_TIMED_CTORS, "WithCancel", "WithCancelCause", "WithValue")
_GO_TIMED_CONSTRUCTORS = frozenset(_GO_TIMED_CTORS)
_GO_CTX_DERIVE_RE = re.compile(
    r"\b([A-Za-z_]\w*)"
    r"(?:[ \t]*,[ \t]*[A-Za-z_]\w*)?"
    r"[ \t]*:?=[ \t]*context\.(" + "|".join(_GO_ALL_CTORS) + r")"
    r"[ \t]*\([ \t]*([^,\n()]{1,120}(?:\(\))?)"
)
_GO_CTX_ROOT_ASSIGN_RE = re.compile(r"\b([A-Za-z_]\w*)[ \t]*:?=[ \t]*context\.(?:Background|TODO)[ \t]*\([ \t]*\)")
_GO_BG_CALL_RE = re.compile(r"\bcontext\.(?:Background|TODO)[ \t]*\([ \t]*\)")
_GO_FRESH_TIMEOUT_INLINE_RE = re.compile(
    r"\bcontext\.(?:" + "|".join(_GO_TIMED_CTORS) + r")[ \t]*\([ \t]*context\.(?:Background|TODO)[ \t]*\([ \t]*\)"
)

# Python patterns
_PY_DEADLINE_TYPE_RE = re.compile(r"\b(?:Timeout|TimeoutTypes|CancelScope|CancellationToken)\b")
_PY_SIMPLE_ASSIGN_RE = re.compile(r"^[ \t]*([A-Za-z_]\w*)[ \t]*=[ \t]*([^\n#]{1,160})", re.MULTILINE)
_PY_KW_TIMEOUT_RE = re.compile(r"(?<![A-Za-z0-9_])(?:timeout|deadline)[ \t]*=(?!=)[ \t]*([^,\n)]+)")
_PY_FRESH_LITERAL_RE = re.compile(
    r"^(?:[0-9]+(?:\.[0-9]+)?|[A-Z][A-Z0-9_]{2,}|(?:httpx\.|aiohttp\.|urllib3\.)?(?:Timeout|ClientTimeout)[ \t]*\()"
)
_PY_ASYNC_FUNCS = (
    "asyncio\\.timeout",
    "asyncio\\.timeout_at",
    "anyio\\.fail_after",
    "anyio\\.move_on_after",
    "trio\\.fail_after",
    "trio\\.move_on_after",
)
_PY_ASYNC_TIMEOUT_RE = re.compile(r"\b(?:" + "|".join(_PY_ASYNC_FUNCS) + r")[ \t]*\([ \t]*([^,\n)]+)")

# Java / Kotlin patterns
_JAVA_DEADLINE_TYPE_RE = re.compile(r"\b(?:Duration|Instant|Deadline|Context|CancellationToken|Timeout)\b")
_JAVA_FRESH_TIMEOUT_RE = re.compile(
    r"\b(?:Duration\.of(?:Millis|Seconds|Minutes|Hours|Nanos)|Deadline\.after|withDeadlineAfter)[ \t]*\([ \t]*([^,\n)]+)"
)
_JAVA_ROOT_CTX_RE = re.compile(r"\bContext\.ROOT\b")
_KOTLIN_WITH_TIMEOUT_RE = re.compile(r"\bwithTimeout(?:OrNull)?[ \t]*\([ \t]*([^,\n)]+)")

# C# patterns
_CS_CANCEL_TOKEN_TYPE_RE = re.compile(r"\bCancellationToken\b")
_CS_TIME_TYPE_RE = re.compile(r"\b(?:TimeSpan|DateTimeOffset)\b")
_CS_FRESH_CTS_HEAD_RE = re.compile(r"\bnew[ \t]+CancellationTokenSource[ \t]*\(")
_CS_LINKED_CTS_HEAD_RE = re.compile(
    r"\b([A-Za-z_]\w*)[ \t]*=[ \t]*CancellationTokenSource\.CreateLinkedTokenSource[ \t]*\("
)
_CS_NONE_TOKEN_RE = re.compile(r"\bCancellationToken\.None\b")

# JS / TS patterns
_JS_ABORT_SIGNAL_TYPE_RE = re.compile(r"\bAbortSignal\b")
_JS_ABORT_TIMEOUT_RE = re.compile(r"\bAbortSignal\.timeout[ \t]*\([ \t]*([^,\n)]+)")
_JS_NEW_ABORT_CTRL_RE = re.compile(r"\bnew[ \t]+AbortController[ \t]*\([ \t]*\)")
_JS_OBJ_TIMEOUT_RE = re.compile(r"(?<![A-Za-z0-9_])(?:timeout|timeoutMs|deadline)[ \t]*:[ \t]*([^,}\n)]+)")

# Rust patterns
_RUST_DEADLINE_TYPE_RE = re.compile(r"\b(?:Duration|Instant|CancellationToken)\b")
_RUST_FRESH_DUR_RE = re.compile(
    r"\bDuration::from_(?:secs|millis|micros|nanos|secs_f64|secs_f32)[ \t]*\([ \t]*([^,\n)]+)"
)

# CICS / Mainframe (COBOL, PL/I, HLASM) patterns (strictly linear, short parts)
_COBOL_IDENT_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9_-]{1,40}\b")
_COBOL_USING_RE = re.compile(
    r"\b(?:PROCEDURE[ \t]+DIVISION|ENTRY[ \t]+['\"][^'\"]{1,30}['\"])[ \t]+USING[ \t]+([^\n.]{1,200})",
    re.IGNORECASE,
)
_CICS_TIMING_OPT_RE = re.compile(
    r"\b(?:INTERVAL|SECONDS|MINUTES|HOURS|MILLISECS|TIME)[ \t]*\([ \t]*([^ \t)\n][^)\n]{0,60})\)",
    re.IGNORECASE,
)
_CICS_LINK_CALL_RE = re.compile(r"\bEXEC[ \t]+CICS[ \t]+(?:LINK|XCTL|START|RUN)\b", re.IGNORECASE)
_PLI_DELAY_CALL_RE = re.compile(r"\bDELAY[ \t]*\([ \t]*([^ \t)\n][^)\n]{0,40})\)", re.IGNORECASE)
_HLASM_TIMER_OP_RE = re.compile(r"\b(?:STIMER|STIMERM|DFHIC)\b", re.IGNORECASE)
_HLASM_INTVL_KW_RE = re.compile(
    r"\b(?:BINTVL|DINTVL|TUINTVL|MICVL|INTERVAL)[ \t]*=[ \t]*([^ \t,\n]{1,40})",
    re.IGNORECASE,
)
_MAINFRAME_DEADLINE_KEYWORDS: tuple[str, ...] = (
    "TIMEOUT",
    "DEADLINE",
    "INTERVAL",
    "DTIMOUT",
    "WAITTIME",
    "WAIT-TIME",
    "WAIT_TIME",
    "TIMELIMIT",
    "TIME-LIMIT",
    "TIME_LIMIT",
    "BINTVL",
    "DINTVL",
)

# AGC Assembly constant delay helpers (e.g. `5SEC`, `.5SEC`, `10CS`)
_AGC_CONST_WORDS: frozenset[str] = frozenset({"HALFSEC", "ONESEC", "TWOSEC", "FIVESEC"})
_AGC_CONST_UNITS: tuple[str, ...] = ("SEC", "MIN", "CS", "MS", "S")


def _is_agc_const_delay(token: str) -> bool:
    """Return True if *token* is a hardcoded AGC delay constant (linear-time, no regex)."""
    up = token.upper()
    if up in _AGC_CONST_WORDS:
        return True
    if up.startswith("-"):
        up = up[1:]
    for unit in _AGC_CONST_UNITS:
        if up.endswith(unit):
            up = up[: -len(unit)]
            break
    if not up:
        return False
    if "." in up:
        parts = up.split(".")
        if len(parts) != 2:
            return False
        left, right = parts
        if not left and not right:
            return False
        return (not left or (left.isascii() and left.isdigit())) and (
            not right or (right.isascii() and right.isdigit())
        )
    return up.isascii() and up.isdigit()


def _extract_cs_cts_arg(text: str, open_paren_idx: int) -> str | None:
    """Extract a single-line non-empty argument slice inside `(...)` for C# CTS."""
    bal = _extract_balanced_parens(text, open_paren_idx)
    if bal is None or "\n" in bal[0]:
        return None
    inner = bal[0].strip()
    return inner if inner else None


# Shared numeric/constant literal check (for fresh timeout arguments across languages)
_NUM_OR_CONST_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?(?:[LlFfDd]|ms|s)?$|^[A-Z][A-Z0-9_]{2,}$")


# #12582: `ignore_timeout`, `hasTimeout` and `on_timeout` name a switch or a callback about a deadline, not a deadline.
_SWITCH_NAME_RE = re.compile(
    r"^_{0,2}(?:ignore|no|has|have|is|use|with|without|suppress|skip|disable|enable|allow|should|on|"
    r"(?:raise|fail|throw|retry|abort|exit|log|warn)(?:_?on)?)(?:_|(?=[A-Z]))\w{0,40}(?:time_?out|deadline)s?$",
    re.IGNORECASE,
)
_SWITCH_CAMEL_RE = re.compile(r"^[a-z]+(?:[A-Z]|_)")
_BOOL_TYPE_RE = re.compile(r"^(?:(?:std::)?(?:Optional|Option)[\[<][ \t]{0,4})?(?:bool|boolean)\b", re.IGNORECASE)
_BOOL_DEFAULT_RE = re.compile(r"^(?:true|false)$", re.IGNORECASE)
_CALLABLE_TYPE_RE = re.compile(
    r"\bCallable\b|\bAwaitable\b|\bFunction\b|\b(?:Func|Action|Predicate|Consumer|Supplier|BiConsumer|BiFunction)\b"
    r"|\bRunnable\b|\bEventHandler\b|\bFn(?:Mut|Once)?\s{0,4}\(|\bfn\s{0,4}\(|->|=>"
)


def _is_switch_or_callback(name: str, typ: str = "", default: str = "") -> bool:
    """A parameter that says what to do about a deadline instead of carrying one (#12582)."""
    typ = typ.strip()
    if typ and (_BOOL_TYPE_RE.match(typ) or _CALLABLE_TYPE_RE.search(typ)):
        return True
    if _BOOL_DEFAULT_RE.match(default.strip()):
        return True
    return _SWITCH_NAME_RE.match(name) is not None and _SWITCH_CAMEL_RE.match(name.lstrip("_")) is not None


def _default_of(item: str) -> str:
    """The default value written after a parameter's top-level `=`, or ''."""
    parts = _split_top_level(item, "=")
    return "=".join(parts[1:]).strip() if len(parts) > 1 else ""


_PY_NOT_IMPLEMENTED_RE = re.compile(r"^raise[ \t]{1,8}NotImplementedError(?:[ \t]{0,8}\([^()\n]{0,400}\))?$")


def _is_py_stub_body(body: str) -> bool:
    """A Python body that only says it has none: `...` or "not implemented", after an optional docstring."""
    text = body.strip()
    for quote in ('"""', "'''", '"', "'"):
        if text.startswith(quote):
            close = text.find(quote, len(quote))
            text = text[close + len(quote) :].strip() if close != -1 else text
            break
    return text in ("", "...") or _PY_NOT_IMPLEMENTED_RE.match(text) is not None


_BRACE_DECL_LANGS = frozenset({"java", "csharp", "javascript", "typescript", "rust", "kotlin"})


def _is_declaration_only(norm_lang: str, body: str) -> bool:
    """Whether what follows the parameter list is no body: an interface method, an overload or an abstract stub (#12582)."""
    if norm_lang == "python":
        _head, colon, rest = body.partition(":")
        if not colon:
            return False
        # The return annotation may hold no colon worth splitting on; an empty rest means the slice ended early.
        return bool(rest.strip()) and _is_py_stub_body(rest)
    if norm_lang in _BRACE_DECL_LANGS:
        if "{" in body or "=>" in body:
            return False
        return norm_lang != "kotlin" or "=" not in body
    return False


def _is_deadline_param_name(name: str, *, include_signal: bool = False) -> bool:
    """Return True if *name* matches a deadline/timeout parameter naming convention."""
    if _is_switch_or_callback(name):
        return False
    low = name.lower()
    if low in _EXACT_DEADLINE_NAMES:
        return True
    if include_signal and low in _SIGNAL_NAMES:
        return True
    return any(low.endswith(suf) and len(low) > len(suf) for suf in _DEADLINE_SUFFIXES)


def _time_type_is_deadline(name: str, typ: str, strong_type: re.Pattern[str], limits: bool) -> bool:
    """Whether a parameter whose type matched *strong_type* is a deadline (#12431).

    A cancellation or timeout type is one whatever it is called. `Duration` and `Instant` only say that the value
    is a time, so its name has to say that it limits something, or the function's name does (*limits*):
    `connectTimeout(duration: Duration)`.
    """
    if strong_type.search(_PLAIN_TIME_TYPE_RE.sub("", typ)):
        return True
    return (
        limits
        or _is_deadline_param_name(name)
        or name.lower() in _WAIT_LIMIT_NAMES
        or _LIMIT_WORD_RE.search(name) is not None
    )


def _is_foreign_ctx(name: str, typ: str) -> bool:
    """`ctx: dict` and the like: the name of a context on a value that is typed as something else (#12431)."""
    return name.lower() == "ctx" and bool(typ.strip()) and not _CTX_TYPE_RE.search(typ)


def _split_top_level(text: str, sep: str = ",") -> list[str]:
    """Split *text* on *sep* at nesting depth 0 across (), [], {}, <>."""
    parts: list[str] = []
    depth = 0
    start = 0
    for i, ch in enumerate(text):
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            if depth > 0:
                depth -= 1
        elif ch == sep and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return parts


def _extract_balanced_parens(text: str, open_idx: int, max_scan: int = _MAX_CALL_ARG_SCAN) -> tuple[str, int] | None:
    """Return `(inner_text, close_idx)` for balanced `(...)` starting at *open_idx*."""
    if open_idx < 0 or open_idx >= len(text) or text[open_idx] != "(":
        return None
    depth = 0
    limit = min(len(text), open_idx + max_scan)
    for i in range(open_idx, limit):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i], i
    return None


def _fallback_extract_param_list(norm_lang: str, func_code: str) -> tuple[str, int]:
    """Strictly O(N) non-regex fallback for extracting the header `(...)` parameter list."""
    # Limit search to the header (first 400 chars) so we never scan deep into the body.
    header_limit = min(len(func_code), 400)
    header = func_code[:header_limit]
    open_idx = header.find("(")
    if open_idx == -1:
        return "", 0
    if norm_lang == "go":
        # Go method receiver: `func (s *Svc) Method(ctx context.Context)` -> skip receiver `(...)`.
        prefix = header[:open_idx].strip()
        if prefix == "func":
            recv = _extract_balanced_parens(func_code, open_idx)
            if recv is not None:
                next_open = func_code.find("(", recv[1] + 1, header_limit)
                if next_open != -1:
                    open_idx = next_open
    bal = _extract_balanced_parens(func_code, open_idx)
    if bal is not None:
        return bal[0], bal[1] + 1
    return "", 0


def _extract_param_list(
    norm_lang: str,
    func_code: str,
    rules: dict[str, Any] | None = None,
) -> tuple[str, int]:
    """Extract `(param_list_inner, body_start_offset)` using existing `rules['args']`."""
    if norm_lang == "cobol":
        return "", 0
    if norm_lang == "hlasm":
        first_nl = func_code.find("\n")
        return "", (first_nl + 1 if first_nl != -1 else 0)

    args_pat = rules.get("args") if isinstance(rules, dict) else None
    if args_pat is not None and hasattr(args_pat, "search"):
        m = args_pat.search(func_code)
        if m is not None:
            raw = m.group(m.lastindex) if m.lastindex else m.group(0)
            if raw:
                stripped = raw.strip()
                if stripped.startswith("(") and stripped.endswith(")"):
                    return stripped[1:-1], m.end()
                return stripped, m.end()

    return _fallback_extract_param_list(norm_lang, func_code)


# ------------------------------------------------------------------------------
# Per-language parameter recognisers
# ------------------------------------------------------------------------------


def _parse_go_deadline_params(param_inner: str) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing parameters in a Go parameter list."""
    if not param_inner.strip():
        return False, [], None

    items = [p.strip() for p in _split_top_level(param_inner) if p.strip()]
    parsed: list[tuple[str | None, str]] = []
    pending_names: list[str] = []

    for item in items:
        tokens = item.split()
        if not tokens:
            continue
        if len(tokens) == 1:
            tok = tokens[0]
            if _IDENT_EXACT_RE.match(tok) and "." not in tok and not tok.startswith("*"):
                pending_names.append(tok)
            else:
                parsed.extend((pn, tok) for pn in pending_names)
                pending_names.clear()
                parsed.append((None, tok))
        else:
            name = tokens[0]
            typ = " ".join(tokens[1:])
            parsed.extend((pn, typ) for pn in pending_names)
            pending_names.clear()
            if _IDENT_EXACT_RE.match(name):
                parsed.append((name, typ))
            else:
                parsed.append((None, item))

    parsed.extend((None, pn) for pn in pending_names)

    accepts = False
    matched_names: list[str] = []
    rule_used: str | None = None

    for p_name, p_typ in parsed:
        if _GO_CONTEXT_TYPE_RE.search(p_typ):
            accepts = True
            if rule_used is None:
                rule_used = "go_context_type"
            if p_name and p_name != "_" and p_name not in matched_names:
                matched_names.append(p_name)
        elif p_name and p_name != "_" and _is_deadline_param_name(p_name) and _GO_DEADLINE_TYPE_RE.search(p_typ):
            accepts = True
            if rule_used is None:
                rule_used = "go_deadline_param"
            if p_name not in matched_names:
                matched_names.append(p_name)

    return accepts, matched_names, rule_used


def _parse_python_deadline_params(param_inner: str) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing parameters in a Python parameter list."""
    if not param_inner.strip():
        return False, [], None

    accepts = False
    matched_names: list[str] = []
    rule_used: str | None = None

    for raw_item in _split_top_level(param_inner):
        item = raw_item.strip()
        if not item or item in ("*", "/") or item.startswith("*"):
            continue
        decl = _split_top_level(item, "=")[0].strip()
        colon_parts = _split_top_level(decl, ":")
        name = colon_parts[0].strip()
        type_ann = colon_parts[1].strip() if len(colon_parts) > 1 else ""

        if not _IDENT_EXACT_RE.match(name) or name in ("self", "cls"):
            continue

        if _is_foreign_ctx(name, type_ann) or _is_switch_or_callback(name, type_ann, _default_of(item)):
            continue
        if _is_deadline_param_name(name):
            accepts = True
            if rule_used is None:
                rule_used = "py_timeout_param"
            if name not in matched_names:
                matched_names.append(name)
        elif type_ann and _PY_DEADLINE_TYPE_RE.search(type_ann):
            accepts = True
            if rule_used is None:
                rule_used = "py_timeout_type"
            if name not in matched_names:
                matched_names.append(name)

    return accepts, matched_names, rule_used


def _parse_java_deadline_params(param_inner: str, limits: bool = False) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing parameters in a Java parameter list."""
    if not param_inner.strip():
        return False, [], None

    accepts = False
    matched_names: list[str] = []
    rule_used: str | None = None

    for raw_item in _split_top_level(param_inner):
        item = raw_item.strip()
        if not item:
            continue
        # Strip leading annotations (`@Nullable`, `@NotNull`) and `final`.
        tokens = [t for t in item.split() if not t.startswith("@") and t != "final"]
        if len(tokens) < 2:
            continue
        name = tokens[-1].rstrip("[]")
        typ = " ".join(tokens[:-1])
        if not _IDENT_EXACT_RE.match(name):
            continue
        if _is_foreign_ctx(name, typ) or _is_switch_or_callback(name, typ, _default_of(item)):
            continue
        if _JAVA_DEADLINE_TYPE_RE.search(typ) and _time_type_is_deadline(name, typ, _JAVA_DEADLINE_TYPE_RE, limits):
            accepts = True
            if rule_used is None:
                rule_used = "java_deadline_type"
            if name not in matched_names:
                matched_names.append(name)
        elif _is_deadline_param_name(name):
            accepts = True
            if rule_used is None:
                rule_used = "java_deadline_param"
            if name not in matched_names:
                matched_names.append(name)

    return accepts, matched_names, rule_used


def _parse_csharp_deadline_params(param_inner: str) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing parameters in a C# parameter list."""
    if not param_inner.strip():
        return False, [], None

    accepts = False
    matched_names: list[str] = []
    rule_used: str | None = None

    for raw_item in _split_top_level(param_inner):
        item = raw_item.strip()
        if not item:
            continue
        decl = _split_top_level(item, "=")[0].strip()
        # Strip leading `[Attr]` blocks and parameter modifiers (`this`, `ref`, `in`, `out`, `params`).
        while decl.startswith("["):
            close = decl.find("]")
            if close == -1:
                break
            decl = decl[close + 1 :].strip()
        tokens = [t for t in decl.split() if t not in ("this", "ref", "in", "out", "params")]
        if len(tokens) < 2:
            continue
        name = tokens[-1].lstrip("@")
        typ = " ".join(tokens[:-1])
        if not _IDENT_EXACT_RE.match(name):
            continue
        if _is_foreign_ctx(name, typ) or _is_switch_or_callback(name, typ, _default_of(item)):
            continue
        if _CS_CANCEL_TOKEN_TYPE_RE.search(typ):
            accepts = True
            if rule_used is None:
                rule_used = "csharp_cancellation_token"
            if name not in matched_names:
                matched_names.append(name)
        elif _is_deadline_param_name(name) or (_CS_TIME_TYPE_RE.search(typ) and _is_deadline_param_name(name)):
            accepts = True
            if rule_used is None:
                rule_used = "csharp_deadline_param"
            if name not in matched_names:
                matched_names.append(name)

    return accepts, matched_names, rule_used


def _parse_js_ts_deadline_params(param_inner: str, is_ts: bool) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing parameters in JS/TS (including destructured options)."""
    if not param_inner.strip():
        return False, [], None

    accepts = False
    matched_names: list[str] = []
    rule_used: str | None = None
    sig_rule = "ts_abort_signal" if is_ts else "js_abort_signal"
    param_rule = "ts_deadline_param" if is_ts else "js_deadline_param"

    for raw_item in _split_top_level(param_inner):
        item = raw_item.strip()
        if not item or item.startswith("..."):
            continue
        decl = _split_top_level(item, "=")[0].strip()
        # Destructured object parameter: `{ signal, timeout }: RequestInit`
        if decl.startswith("{"):
            # Extract the first balanced `{ ... }` block (ignoring any `: { ... }` TS type annotation).
            bdepth = 0
            close = -1
            for idx, ch in enumerate(decl):
                if ch == "{":
                    bdepth += 1
                elif ch == "}":
                    bdepth -= 1
                    if bdepth == 0:
                        close = idx
                        break
            inner = decl[1:close] if close != -1 else decl[1:]
            for prop in _split_top_level(inner):
                p = prop.strip()
                if not p or p.startswith("..."):
                    continue
                p_lhs = _split_top_level(p, "=")[0].strip()
                # `{ signal: abortSig }` -> binding name is RHS, key is LHS.
                kv = _split_top_level(p_lhs, ":")
                bind_name = kv[-1].strip()
                key_name = kv[0].strip()
                if not _IDENT_EXACT_RE.match(bind_name):
                    continue
                if key_name.lower() in _SIGNAL_NAMES or bind_name.lower() in _SIGNAL_NAMES:
                    accepts = True
                    if rule_used is None:
                        rule_used = sig_rule
                    if bind_name not in matched_names:
                        matched_names.append(bind_name)
                elif _is_deadline_param_name(key_name) or _is_deadline_param_name(bind_name):
                    accepts = True
                    if rule_used is None:
                        rule_used = param_rule
                    if bind_name not in matched_names:
                        matched_names.append(bind_name)
            continue

        colon_parts = _split_top_level(decl, ":")
        name = colon_parts[0].strip().rstrip("?")
        # Strip TS visibility modifiers (`public`, `private`, `readonly`, `protected`).
        name_tokens = [t for t in name.split() if t not in ("public", "private", "protected", "readonly")]
        if not name_tokens:
            continue
        name = name_tokens[-1]
        type_ann = colon_parts[1].strip() if len(colon_parts) > 1 else ""
        if not _IDENT_EXACT_RE.match(name) or name == "this":
            continue

        if _is_foreign_ctx(name, type_ann) or _is_switch_or_callback(name, type_ann, _default_of(item)):
            continue
        if (type_ann and _JS_ABORT_SIGNAL_TYPE_RE.search(type_ann)) or name.lower() in _SIGNAL_NAMES:
            accepts = True
            if rule_used is None:
                rule_used = sig_rule
            if name not in matched_names:
                matched_names.append(name)
        elif _is_deadline_param_name(name):
            accepts = True
            if rule_used is None:
                rule_used = param_rule
            if name not in matched_names:
                matched_names.append(name)

    return accepts, matched_names, rule_used


def _parse_rust_deadline_params(param_inner: str, limits: bool = False) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing parameters in a Rust parameter list."""
    if not param_inner.strip():
        return False, [], None

    accepts = False
    matched_names: list[str] = []
    rule_used: str | None = None

    for raw_item in _split_top_level(param_inner):
        item = raw_item.strip()
        if not item or item in ("self", "&self", "&mut self", "mut self"):
            continue
        colon_parts = _split_top_level(item, ":")
        if len(colon_parts) < 2:
            continue
        lhs_tokens = [t for t in colon_parts[0].strip().split() if t != "mut"]
        if not lhs_tokens:
            continue
        name = lhs_tokens[-1]
        typ = ":".join(colon_parts[1:]).strip()
        if not _IDENT_EXACT_RE.match(name) or name == "_":
            continue

        if _is_foreign_ctx(name, typ) or _is_switch_or_callback(name, typ, _default_of(item)):
            continue
        if _RUST_DEADLINE_TYPE_RE.search(typ) and _time_type_is_deadline(name, typ, _RUST_DEADLINE_TYPE_RE, limits):
            accepts = True
            if rule_used is None:
                rule_used = "rust_deadline_type"
            if name not in matched_names:
                matched_names.append(name)
        elif _is_deadline_param_name(name):
            accepts = True
            if rule_used is None:
                rule_used = "rust_deadline_param"
            if name not in matched_names:
                matched_names.append(name)

    return accepts, matched_names, rule_used


def _parse_kotlin_deadline_params(param_inner: str, limits: bool = False) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing parameters in a Kotlin parameter list."""
    if not param_inner.strip():
        return False, [], None

    accepts = False
    matched_names: list[str] = []
    rule_used: str | None = None

    for raw_item in _split_top_level(param_inner):
        item = raw_item.strip()
        if not item:
            continue
        decl = _split_top_level(item, "=")[0].strip()
        colon_parts = _split_top_level(decl, ":")
        if len(colon_parts) < 2:
            continue
        lhs_tokens = [
            t
            for t in colon_parts[0].strip().split()
            if not t.startswith("@") and t not in ("val", "var", "vararg", "noinline", "crossinline")
        ]
        if not lhs_tokens:
            continue
        name = lhs_tokens[-1]
        typ = ":".join(colon_parts[1:]).strip()
        if not _IDENT_EXACT_RE.match(name):
            continue

        if _is_foreign_ctx(name, typ) or _is_switch_or_callback(name, typ, _default_of(item)):
            continue
        if _JAVA_DEADLINE_TYPE_RE.search(typ) and _time_type_is_deadline(name, typ, _JAVA_DEADLINE_TYPE_RE, limits):
            accepts = True
            if rule_used is None:
                rule_used = "kotlin_deadline_type"
            if name not in matched_names:
                matched_names.append(name)
        elif _is_deadline_param_name(name):
            accepts = True
            if rule_used is None:
                rule_used = "kotlin_deadline_param"
            if name not in matched_names:
                matched_names.append(name)

    return accepts, matched_names, rule_used


def _is_mainframe_deadline_name(name: str) -> bool:
    """Return True if a COBOL/PL/I/HLASM identifier carries a deadline/timeout/interval name."""
    up = name.upper()
    return any(kw in up for kw in _MAINFRAME_DEADLINE_KEYWORDS)


def _parse_cobol_deadline_params(func_code: str) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing USING parameters in a COBOL program or ENTRY header."""
    matched: list[str] = []
    for m in _COBOL_USING_RE.finditer(func_code[:600]):
        clause = m.group(1)
        for tok in _COBOL_IDENT_RE.findall(clause):
            if tok.upper() in ("BY", "REFERENCE", "CONTENT", "VALUE", "DFHEIBLK", "DFHCOMMAREA"):
                continue
            if _is_mainframe_deadline_name(tok) and tok not in matched:
                matched.append(tok)
    if matched:
        return True, matched, "cobol_using_deadline"
    return False, [], None


def _parse_pli_deadline_params(param_inner: str) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing parameters in a PL/I PROC(...) parameter list."""
    if not param_inner.strip():
        return False, [], None
    matched: list[str] = []
    for raw_item in _split_top_level(param_inner):
        tok = raw_item.strip()
        if not tok or not _IDENT_EXACT_RE.match(tok):
            continue
        if (_is_deadline_param_name(tok) or _is_mainframe_deadline_name(tok)) and tok not in matched:
            matched.append(tok)
    if matched:
        return True, matched, "pli_deadline_param"
    return False, [], None


def _parse_hlasm_deadline_params(param_inner: str, func_code: str) -> tuple[bool, list[str], str | None]:
    """Recognise deadline-bearing parameters in HLASM macro prototypes or CSECT headers."""
    matched: list[str] = []
    for raw_item in _split_top_level(param_inner):
        tok = raw_item.strip().lstrip("&").split("=")[0].strip()
        if tok and _IDENT_EXACT_RE.match(tok) and _is_mainframe_deadline_name(tok) and tok not in matched:
            matched.append(tok)
    if not matched:
        first_line = func_code.splitlines()[0] if func_code else ""
        for tok in _IDENT_RE.findall(first_line):
            if _is_mainframe_deadline_name(tok) and tok not in matched:
                matched.append(tok)
    if matched:
        return True, matched, "hlasm_deadline_param"
    return False, [], None


def _analyze_agc_deadline(func_code: str, calls_out: list[str]) -> dict[str, Any]:
    """Analyze Apollo Guidance Computer (AGC) assembly via `agc_executive.executive_requests`."""
    reqs = agc_executive.executive_requests(func_code)
    calls_out_set = {c for c in calls_out if isinstance(c, str) and c}

    accepts = False
    deadline_params: list[str] = []
    match_rule: str | None = None
    forwarded: set[str] = set()
    recreated: set[str] = set()
    mints_fresh = False

    for req in reqs:
        if req.routine in agc_executive.TIMED_TASKS or req.routine in agc_executive.CALLER_DELAYS:
            if req.routine == "FIXDELAY":
                mints_fresh = True
                if req.target:
                    recreated.add(req.target)
                continue
            loaded = (req.loaded or "").lstrip("-")
            if loaded and not _is_agc_const_delay(loaded):
                accepts = True
                if match_rule is None:
                    match_rule = "agc_waitlist_delay"
                if loaded not in deadline_params:
                    deadline_params.append(loaded)
                if req.target:
                    forwarded.add(req.target)
                elif req.routine in calls_out_set:
                    forwarded.add(req.routine)
            elif loaded:
                mints_fresh = True
                if req.target:
                    recreated.add(req.target)
        elif req.routine in agc_executive.TASK_CANCELS:
            accepts = True
            if match_rule is None:
                match_rule = "agc_task_cancel"
            if req.target:
                forwarded.add(req.target)

    return {
        "language": "agc_assembly",
        "accepts_deadline": accepts,
        "deadline_params": deadline_params,
        "match_rule": match_rule,
        "forwarded_callees": sorted(forwarded),
        "recreated_callees": sorted(recreated),
        "background_callees": [],
        "mints_fresh_deadline": mints_fresh,
    }


def _parse_deadline_params(norm_lang: str, param_inner: str, func_code: str = "") -> tuple[bool, list[str], str | None]:
    header = func_code[: func_code.find(param_inner)] if param_inner else ""
    limits = _LIMIT_WORD_RE.search(header.rsplit("\n", 1)[-1]) is not None
    if norm_lang == "go":
        return _parse_go_deadline_params(param_inner)
    if norm_lang == "python":
        return _parse_python_deadline_params(param_inner)
    if norm_lang == "java":
        return _parse_java_deadline_params(param_inner, limits)
    if norm_lang == "csharp":
        return _parse_csharp_deadline_params(param_inner)
    if norm_lang in ("javascript", "typescript"):
        return _parse_js_ts_deadline_params(param_inner, is_ts=(norm_lang == "typescript"))
    if norm_lang == "rust":
        return _parse_rust_deadline_params(param_inner, limits)
    if norm_lang == "kotlin":
        return _parse_kotlin_deadline_params(param_inner, limits)
    if norm_lang == "cobol":
        return _parse_cobol_deadline_params(func_code)
    if norm_lang == "pli":
        return _parse_pli_deadline_params(param_inner)
    if norm_lang == "hlasm":
        return _parse_hlasm_deadline_params(param_inner, func_code)
    return False, [], None


# ------------------------------------------------------------------------------
# Intra-function forwarding & re-creation scanner
# ------------------------------------------------------------------------------


def _scan_call_args_for_callees(
    body: str,
    calls_out_set: set[str],
) -> dict[str, list[str]]:
    """Return `{callee: [arg_slice, ...]}` for calls to names in *calls_out_set* in *body*."""
    if not body or not calls_out_set:
        return {}
    result: dict[str, list[str]] = {}
    body_len = len(body)
    for m in _IDENT_RE.finditer(body):
        name = m.group(0)
        if name not in calls_out_set:
            continue
        pos = m.end()
        while pos < body_len and body[pos] in " \t":
            pos += 1
        if pos >= body_len or body[pos] != "(":
            continue
        bal = _extract_balanced_parens(body, pos)
        if bal is not None:
            result.setdefault(name, []).append(bal[0])
    return result


_CLOCK_DIALECT = {
    "go": "go",
    "python": "python",
    "java": "java",
    "csharp": "csharp",
    "javascript": "javascript",
    "typescript": "javascript",
    "rust": "rust",
}
# `conn.SetWriteDeadline(...)`, `sock.settimeout(...)`, `builder.connectTimeout(...)`.
_LIMIT_SETTER_RE = re.compile(
    r"(?:\b([A-Za-z_]\w{0,60}))?\.[ \t]{0,8}"
    r"(?:[Ss]et\w{0,30}?_?|with_?|or|connect_?|read_?|write_?|call_?|request_?)?"
    r"(?:[Tt]ime_?[Oo]ut|[Dd]eadline)(?:s|After|Millis|Ms)?[ \t]{0,8}\("
)
# A function that watches its own deadline or cancellation handle: `<-ctx.Done()`, `ct.ThrowIfCancellationRequested()`.
_HEEDS_RE = re.compile(
    r"\b([A-Za-z_]\w{0,60})\??\.(?:Done|Err|done|cancelled|is_cancelled|aborted|throwIfAborted|addEventListener"
    r"|[iI]sCancellationRequested|ThrowIfCancellationRequested|onCancellationRequested|WaitHandle|Register)\b"
)
# A call that puts a limit on the work given to it: `wait_for(fetch(), timeout)`, `raceTimeout(read(), ms)`.
_LIMITING_CALL_RE = re.compile(
    r"\b(?:\w{0,40}(?:[Tt]ime_?[Oo]ut|[Dd]eadline)\w{0,12}|wait_for|fail_after|move_on_after|WaitAsync)[ \t]{0,8}\("
)
# An object built from its arguments, by the way each language writes it. The name it is bound to is group 1.
_BIND = r"\b([A-Za-z_]\w{0,60})(?:,[ \t]{0,8}[A-Za-z_]\w{0,60})?[ \t]{0,8}(?::[ \t]{0,8}[A-Za-z_][\w.]{0,60}[ \t]{0,8})?:?=[ \t]{0,8}"
_NEW_OBJECT_RE = re.compile(_BIND + r"new\b[ \t]{0,8}[\w.]{0,80}(?:<[^<>\n]{0,60}>)?[ \t]{0,8}\(")
_CAPITAL_CALL_RE = re.compile(_BIND + r"(?:[a-z_]\w{0,40}\.){0,3}[A-Z]\w{0,60}\(")
_GO_OBJECT_RE = re.compile(_BIND + r"(?:&?(?:[a-z]\w{0,40}\.)?[A-Za-z]\w{0,60}\{|(?:[a-z]\w{0,40}\.)?[Nn]ew\w{0,60}\()")
_RUST_OBJECT_RE = re.compile(_BIND + r"[A-Z]\w{0,60}(?:::(?:new|with_\w{1,40})\(|[ \t]{0,8}\{)")
_BUILDS_OBJECT: dict[str, re.Pattern[str]] = {
    "java": _NEW_OBJECT_RE,
    "csharp": _NEW_OBJECT_RE,
    "javascript": _NEW_OBJECT_RE,
    "typescript": _NEW_OBJECT_RE,
    "python": _CAPITAL_CALL_RE,
    "kotlin": _CAPITAL_CALL_RE,
    "go": _GO_OBJECT_RE,
    "rust": _RUST_OBJECT_RE,
}
# Calls that turn a deadline into another form of the same deadline.
_VALUE_CALLS = frozenset(
    {"min", "max", "int", "float", "str", "abs", "round", "ceil", "time", "monotonic", "perf_counter", "now", "dict"}
    | {"timedelta", "total_seconds", "Timeout", "ClientTimeout"}
)
_CALL_NAME_RE = re.compile(r"\b([A-Za-z_][\w.]{0,80})[ \t]{0,8}\(")
_RECEIVER_RE = re.compile(r"\b([A-Za-z_]\w{0,60})[ \t]{0,8}\.[ \t]{0,8}$")
_CLOCK_ASSIGN_RE = re.compile(r"\b([A-Za-z_]\w{0,60})[ \t]{0,8}:?=(?!=)[ \t]{0,8}([^\n;]{1,160})")


def _is_deadline_value(name: str, rhs: str) -> bool:
    """Whether a Python name assigned from an expression that uses the deadline still holds a deadline (#12431).

    `end = time.monotonic() + timeout` does. `reply = client.get(url, timeout=timeout)` holds a reply, so passing
    `reply` on passes no deadline.
    """
    if _is_deadline_param_name(name) or _LIMIT_WORD_RE.search(name):
        return True
    return all(call.rsplit(".", 1)[-1] in _VALUE_CALLS for call in _CALL_NAME_RE.findall(rhs))


def _find_local_use(norm_lang: str, body: str, derived: set[str]) -> tuple[bool, set[str]]:
    """How a function puts its deadline to use itself (#12431): `(applied, holders)`.

    *applied* is true when the deadline is set on something (`pw.SetWriteDeadline(...)`) or enforced against the
    clock. *holders* are the local names that carry it from then on: the object it was set on, and an object built
    with it (`new Session(host, port, timeout)`).
    """
    applied = False
    holders: set[str] = set()
    if not derived or not body:
        return applied, holders
    if any(m.group(1) in derived for m in _HEEDS_RE.finditer(body)):
        applied = True
    for m in _LIMIT_SETTER_RE.finditer(body):
        bal = _extract_balanced_parens(body, m.end() - 1)
        if bal is not None and set(_IDENT_RE.findall(bal[0])) & derived:
            applied = True
            if m.group(1) and m.group(1) not in ("self", "this", "super"):
                holders.add(m.group(1))
    builds = _BUILDS_OBJECT.get(norm_lang)
    for m in builds.finditer(body) if builds else ():
        inner = _extract_balanced_group(body, m.end() - 1)
        if inner is not None and set(_IDENT_RE.findall(inner)) & derived:
            holders.add(m.group(1))
    dialect = _CLOCK_DIALECT.get(norm_lang)
    if dialect and reads_clock(body, dialect):
        limits = set(derived)
        for m in _CLOCK_ASSIGN_RE.finditer(body):
            if reads_clock(m.group(2), dialect) and set(_IDENT_RE.findall(m.group(2))) & limits:
                limits.add(m.group(1))
        if any(set(_IDENT_RE.findall(body[lim.start : lim.end])) & limits for lim in find_clock_limits(body, dialect)):
            applied = True
    return applied, holders - derived


def _extract_balanced_group(text: str, open_idx: int) -> str | None:
    """The text inside the `( ... )` or `{ ... }` that opens at *open_idx*, or None when it does not close in range."""
    opener = text[open_idx]
    closer = ")" if opener == "(" else "}"
    depth = 0
    for i in range(open_idx, min(len(text), open_idx + _MAX_CALL_ARG_SCAN)):
        if text[i] == opener:
            depth += 1
        elif text[i] == closer:
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i]
    return None


def _limited_spans(norm_lang: str, body: str, derived: set[str]) -> list[tuple[int, int]]:
    """Text whose work runs under the deadline because a limiting call wraps it (`_LIMITING_CALL_RE`).

    That is the call's arguments and, where the language has one, the block that belongs to it:
    `withTimeout(t) { ... }` in Kotlin, `async with asyncio.timeout(t):` in Python.
    """
    spans: list[tuple[int, int]] = []
    for m in _LIMITING_CALL_RE.finditer(body):
        inner = _extract_balanced_group(body, m.end() - 1)
        if inner is None or not set(_IDENT_RE.findall(inner)) & derived:
            continue
        end = m.end() + len(inner)
        after = end + 1
        while after < len(body) and body[after] in " \t":
            after += 1
        if norm_lang == "kotlin" and body[after : after + 1] == "{":
            block = _extract_balanced_group(body, after)
            end = after + len(block) if block is not None else end
        elif norm_lang == "python" and body[after : after + 1] == ":":
            line_start = body.rfind("\n", 0, m.start()) + 1
            header = body[line_start : m.start()]
            if header.lstrip().startswith(("with ", "async with ")):
                indent = len(header) - len(header.lstrip())
                end = after
                for line in body[after:].splitlines(keepends=True)[1:]:
                    if line.strip() and len(line) - len(line.lstrip()) <= indent:
                        break
                    end += len(line)
        spans.append((m.end(), end))
    return spans


def _covered_calls(
    norm_lang: str, body: str, calls_out_set: set[str], derived: set[str], holders: set[str]
) -> tuple[set[str], bool]:
    """The callees that every call reaches under the deadline, and whether an object or a wrapper put it there.

    A call is covered when its receiver or an argument is a holder (`session.one()`, `f(pw)`), when a limiting call
    wraps it, or when it is a call on the deadline itself (`ctx.Done()`), which alone does not use the deadline.
    """
    if not derived:
        return set(), False
    spans = _limited_spans(norm_lang, body, derived)
    if not holders and not spans and "." not in body:
        return set(), False
    covered: set[str] = set()
    without: set[str] = set()
    used = False
    for m in _IDENT_RE.finditer(body):
        name = m.group(0)
        if name not in calls_out_set:
            continue
        pos = m.end()
        while pos < len(body) and body[pos] in " \t":
            pos += 1
        if pos >= len(body) or body[pos] != "(":
            continue
        receiver = _RECEIVER_RE.search(body, max(0, m.start() - 64), m.start())
        on = receiver.group(1) if receiver else ""
        bal = _extract_balanced_parens(body, pos) if holders else None
        through = on in holders or bool(bal and set(_IDENT_RE.findall(bal[0])) & holders)
        through = through or any(a <= m.start() < b for a, b in spans)
        used = used or through
        if through or on in derived:
            covered.add(name)
        else:
            without.add(name)
    return covered - without, used


def analyze_function_deadline(
    lang_id: str,
    func_code: str,
    calls_out: list[str],
    rules: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Extract per-function deadline acceptance, forwarding, and re-creation facts.

    Returns ``None`` for unsupported languages; otherwise a compact dict:
      - ``language``: canonical supported language name
      - ``accepts_deadline``: bool
      - ``deadline_params``: list[str]
      - ``match_rule``: str | None
      - ``forwarded_callees``: sorted list[str]
      - ``recreated_callees``: sorted list[str]
      - ``background_callees``: sorted list[str] (sentinel drops: Background/TODO/None/ROOT)
      - ``mints_fresh_deadline``: bool
      - ``applies_deadline``: bool, set on something, watched, enforced or built into an object here (#12431)
      - ``covered_callees``: sorted list[str], callees that run under the deadline without being passed it
    """
    norm_lang = SUPPORTED_LANG_MAP.get((lang_id or "").lower())
    if norm_lang is None:
        return None

    if norm_lang == "agc_assembly":
        return _analyze_agc_deadline(func_code, calls_out)

    param_inner, body_offset = _extract_param_list(norm_lang, func_code, rules=rules)
    accepts, deadline_params, match_rule = _parse_deadline_params(norm_lang, param_inner, func_code=func_code)

    body = func_code[body_offset:] if body_offset < len(func_code) else ""
    declaration_only = accepts and _is_declaration_only(norm_lang, body)
    if declaration_only:  # nothing here could pass the deadline on, so nothing here dropped it (#12582)
        accepts, deadline_params, match_rule = False, [], None
    calls_out_set = {c for c in calls_out if isinstance(c, str) and c}

    derived_vars: set[str] = set(deadline_params)
    fresh_vars: set[str] = set()
    root_ctx_vars: set[str] = set()
    mints_fresh = False

    if norm_lang == "go" and body:
        for rm in _GO_CTX_ROOT_ASSIGN_RE.finditer(body):
            root_ctx_vars.add(rm.group(1))
        for dm in _GO_CTX_DERIVE_RE.finditer(body):
            lhs = dm.group(1)
            ctor = dm.group(2)
            parent_expr = dm.group(3).strip()
            parent_tokens = set(_IDENT_RE.findall(parent_expr))
            is_bg = bool(_GO_BG_CALL_RE.search(parent_expr)) or bool(parent_tokens & root_ctx_vars)
            if is_bg and ctor in _GO_TIMED_CONSTRUCTORS:
                mints_fresh = True
                fresh_vars.add(lhs)
            elif is_bg:
                root_ctx_vars.add(lhs)
            elif derived_vars and (parent_tokens & derived_vars):
                derived_vars.add(lhs)
        if _GO_FRESH_TIMEOUT_INLINE_RE.search(body):
            mints_fresh = True

    elif norm_lang == "python" and body:
        if derived_vars:
            for am in _PY_SIMPLE_ASSIGN_RE.finditer(body):
                lhs = am.group(1)
                rhs = am.group(2)
                if (
                    lhs not in derived_vars
                    and (set(_IDENT_RE.findall(rhs)) & derived_vars)
                    and _is_deadline_value(lhs, rhs)
                ):
                    derived_vars.add(lhs)
        for tm in _PY_ASYNC_TIMEOUT_RE.finditer(body):
            arg_expr = tm.group(1).strip()
            if arg_expr == "None":
                continue
            arg_tokens = set(_IDENT_RE.findall(arg_expr))
            if not (arg_tokens & derived_vars) and _PY_FRESH_LITERAL_RE.match(arg_expr):
                mints_fresh = True

    elif norm_lang == "csharp" and body:
        for lm in _CS_LINKED_CTS_HEAD_RE.finditer(body):
            lhs = lm.group(1)
            arg_expr = _extract_cs_cts_arg(body, lm.end() - 1)
            if arg_expr and derived_vars and (set(_IDENT_RE.findall(arg_expr)) & derived_vars):
                derived_vars.add(lhs)
        for fm in _CS_FRESH_CTS_HEAD_RE.finditer(body):
            arg_expr = _extract_cs_cts_arg(body, fm.end() - 1)
            if arg_expr and not (set(_IDENT_RE.findall(arg_expr)) & derived_vars):
                mints_fresh = True

    elif norm_lang in ("javascript", "typescript") and body:
        for atm in _JS_ABORT_TIMEOUT_RE.finditer(body):
            arg_expr = atm.group(1).strip()
            if not (set(_IDENT_RE.findall(arg_expr)) & derived_vars) and _NUM_OR_CONST_RE.match(arg_expr):
                mints_fresh = True
        if (
            accepts
            and _JS_NEW_ABORT_CTRL_RE.search(body)
            and not any(f"{p}.addEventListener" in body or f"{p}.aborted" in body for p in derived_vars)
        ):
            # Creating a new AbortController without linking the caller's signal discards it.
            mints_fresh = True

    elif norm_lang == "java" and body:
        for jm in _JAVA_FRESH_TIMEOUT_RE.finditer(body):
            arg_expr = jm.group(1).strip()
            if not (set(_IDENT_RE.findall(arg_expr)) & derived_vars) and _NUM_OR_CONST_RE.match(arg_expr):
                mints_fresh = True

    elif norm_lang == "kotlin" and body:
        for km in _KOTLIN_WITH_TIMEOUT_RE.finditer(body):
            arg_expr = km.group(1).strip()
            if not (set(_IDENT_RE.findall(arg_expr)) & derived_vars) and _NUM_OR_CONST_RE.match(arg_expr):
                mints_fresh = True
        for jm in _JAVA_FRESH_TIMEOUT_RE.finditer(body):
            arg_expr = jm.group(1).strip()
            if not (set(_IDENT_RE.findall(arg_expr)) & derived_vars) and _NUM_OR_CONST_RE.match(arg_expr):
                mints_fresh = True

    elif norm_lang == "rust" and body:
        for rm in _RUST_FRESH_DUR_RE.finditer(body):
            arg_expr = rm.group(1).strip()
            if not (set(_IDENT_RE.findall(arg_expr)) & derived_vars) and _NUM_OR_CONST_RE.match(arg_expr):
                mints_fresh = True

    elif norm_lang in ("cobol", "pli", "hlasm") and body:
        derived_upper = {v.upper() for v in derived_vars}
        for cm in _CICS_TIMING_OPT_RE.finditer(body):
            arg_expr = cm.group(1).strip().strip("'\"")
            if arg_expr.upper() not in derived_upper and arg_expr.isdigit():
                mints_fresh = True
        if norm_lang == "pli":
            for pm in _PLI_DELAY_CALL_RE.finditer(body):
                arg_expr = pm.group(1).strip()
                if arg_expr.upper() not in derived_upper and arg_expr.isdigit():
                    mints_fresh = True
        elif norm_lang == "hlasm":
            for line in body.splitlines():
                if not _HLASM_TIMER_OP_RE.search(line):
                    continue
                for hm in _HLASM_INTVL_KW_RE.finditer(line):
                    arg_expr = hm.group(1).strip()
                    if arg_expr.upper() not in derived_upper and (arg_expr.startswith("=") or arg_expr.isdigit()):
                        mints_fresh = True

    forwarded_callees: set[str] = set()
    recreated_callees: set[str] = set()
    background_callees: set[str] = set()

    if norm_lang in ("cobol", "hlasm") and derived_vars and body:
        derived_upper = {v.upper() for v in derived_vars}
        for line in body.splitlines():
            up_line = line.upper()
            if not any(du in up_line for du in derived_upper):
                continue
            for callee in calls_out_set:
                if callee.upper() in up_line:
                    forwarded_callees.add(callee)
        if _CICS_LINK_CALL_RE.search(body):
            up_body = body.upper()
            if any(du in up_body for du in derived_upper):
                for callee in calls_out_set:
                    if callee.upper() in up_body:
                        forwarded_callees.add(callee)

    call_args_map = _scan_call_args_for_callees(body, calls_out_set)

    for callee, arg_slices in call_args_map.items():
        for arg_slice in arg_slices:
            if norm_lang == "go":
                tokens = set(_IDENT_RE.findall(arg_slice))
                if fresh_vars and (tokens & fresh_vars):
                    recreated_callees.add(callee)
                elif _GO_FRESH_TIMEOUT_INLINE_RE.search(arg_slice):
                    recreated_callees.add(callee)
                    mints_fresh = True
                elif derived_vars and (tokens & derived_vars):
                    forwarded_callees.add(callee)
                elif _GO_BG_CALL_RE.search(arg_slice) or (root_ctx_vars and (tokens & root_ctx_vars)):
                    background_callees.add(callee)

            elif norm_lang == "python":
                kw_matches = list(_PY_KW_TIMEOUT_RE.finditer(arg_slice))
                if kw_matches:
                    for km in kw_matches:
                        val_expr = km.group(1).strip()
                        val_tokens = set(_IDENT_RE.findall(val_expr))
                        if derived_vars and (val_tokens & derived_vars):
                            forwarded_callees.add(callee)
                        elif val_expr != "None" and _PY_FRESH_LITERAL_RE.match(val_expr):
                            recreated_callees.add(callee)
                            mints_fresh = True
                elif derived_vars:
                    tokens = set(_IDENT_RE.findall(arg_slice))
                    if tokens & derived_vars:
                        forwarded_callees.add(callee)

            elif norm_lang == "csharp":
                tokens = set(_IDENT_RE.findall(arg_slice))
                if any(
                    _extract_cs_cts_arg(arg_slice, fm.end() - 1) is not None
                    for fm in _CS_FRESH_CTS_HEAD_RE.finditer(arg_slice)
                ):
                    recreated_callees.add(callee)
                    mints_fresh = True
                elif derived_vars and (tokens & derived_vars):
                    forwarded_callees.add(callee)
                elif _CS_NONE_TOKEN_RE.search(arg_slice):
                    background_callees.add(callee)

            elif norm_lang in ("javascript", "typescript"):
                tokens = set(_IDENT_RE.findall(arg_slice))
                if _JS_ABORT_TIMEOUT_RE.search(arg_slice):
                    recreated_callees.add(callee)
                    mints_fresh = True
                else:
                    obj_matches = list(_JS_OBJ_TIMEOUT_RE.finditer(arg_slice))
                    matched_obj = False
                    for om in obj_matches:
                        val_expr = om.group(1).strip()
                        if derived_vars and (set(_IDENT_RE.findall(val_expr)) & derived_vars):
                            forwarded_callees.add(callee)
                            matched_obj = True
                        elif _NUM_OR_CONST_RE.match(val_expr):
                            recreated_callees.add(callee)
                            mints_fresh = True
                            matched_obj = True
                    if not matched_obj and derived_vars and (tokens & derived_vars):
                        forwarded_callees.add(callee)

            elif norm_lang in ("java", "kotlin"):
                tokens = set(_IDENT_RE.findall(arg_slice))
                if _JAVA_FRESH_TIMEOUT_RE.search(arg_slice) and not (derived_vars and (tokens & derived_vars)):
                    recreated_callees.add(callee)
                    mints_fresh = True
                elif derived_vars and (tokens & derived_vars):
                    forwarded_callees.add(callee)
                elif _JAVA_ROOT_CTX_RE.search(arg_slice):
                    background_callees.add(callee)

            elif norm_lang == "rust":
                tokens = set(_IDENT_RE.findall(arg_slice))
                if _RUST_FRESH_DUR_RE.search(arg_slice) and not (derived_vars and (tokens & derived_vars)):
                    recreated_callees.add(callee)
                    mints_fresh = True
                elif derived_vars and (tokens & derived_vars):
                    forwarded_callees.add(callee)

            elif norm_lang == "pli":
                tokens_up = {t.upper() for t in _IDENT_RE.findall(arg_slice)}
                derived_up = {v.upper() for v in derived_vars}
                if derived_up and (tokens_up & derived_up):
                    forwarded_callees.add(callee)

    applied, holders = _find_local_use(norm_lang, body, derived_vars)
    covered, used_through = _covered_calls(norm_lang, body, calls_out_set, derived_vars, holders)

    return {
        "language": norm_lang,
        "accepts_deadline": accepts,
        "deadline_params": deadline_params,
        "match_rule": match_rule,
        "forwarded_callees": sorted(forwarded_callees),
        "recreated_callees": sorted(recreated_callees),
        "background_callees": sorted(background_callees),
        "mints_fresh_deadline": mints_fresh,
        "applies_deadline": applied or used_through,
        "covered_callees": sorted(covered),
    }


def annotate_function_deadlines(
    lang_id: str,
    code_stream: str,
    functions: list[dict[str, Any]],
    rules: dict[str, Any] | None = None,
) -> None:
    """Attach `deadline_info` to every real function in *functions* for supported languages."""
    if not functions or not code_stream:
        return
    if SUPPORTED_LANG_MAP.get((lang_id or "").lower()) is None:
        return
    stream_len = len(code_stream)
    for func in functions:
        if not isinstance(func, dict) or func.get("is_synthetic_slice"):
            continue
        start_idx = func.get("start_idx")
        end_idx = func.get("end_idx")
        if not isinstance(start_idx, int) or not isinstance(end_idx, int):
            continue
        if start_idx < 0 or end_idx <= start_idx or start_idx >= stream_len:
            continue
        func_code = code_stream[start_idx : min(end_idx, stream_len)]
        calls_out = [str(c) for c in (func.get("calls_out_to") or ()) if isinstance(c, str)]
        info = analyze_function_deadline(lang_id, func_code, calls_out, rules=rules)
        if info is not None:
            func["deadline_info"] = info


# ------------------------------------------------------------------------------
# Phase 4: Call-graph deadline propagation & frontier depth
# ------------------------------------------------------------------------------


def _node(path: str, name: str, line: int) -> str:
    return f"{path}\x00{name}\x00{line}"


def _func_ref(meta: FunctionKey) -> dict[str, Any]:
    path, name, line = meta
    return {"path": path, "name": name, "start_line": line}


def _empty_summary(parsed_files: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "counts": {
            "entry_points_total": 0,
            "carried": 0,
            "dropped": 0,
            "partial": 0,
            "absent": 0,
            "re-created": 0,
            "absent_io_exposed": 0,
            "dropped_at_depth_1": 0,
            "carried_to_external_boundary": 0,
            "work_budget_exhausted": False,
        },
        "by_language": {},
        "unsupported_languages": _unsupported_languages(parsed_files),
        "frontier_depth_histogram": {},
        "entry_points": [],
        "matching_rules": LANGUAGE_MATCHING_RULES,
        "caveats": [
            EXTERNAL_BOUNDARY_CAVEAT,
            AMBIGUOUS_DISPATCH_CAVEAT,
            DROPPED_AT_DEPTH_1_CAVEAT,
            UNSUPPORTED_LANGUAGE_CAVEAT,
        ],
    }


_SUPPORTED_CANONICAL_LANGS: frozenset[str] = frozenset(SUPPORTED_LANG_MAP.values())


_NOT_PROGRAMS = frozenset({"css", "html", "json", "markdown", "xml", "yaml"})


def _unsupported_languages(parsed_files: list[dict[str, Any]]) -> dict[str, int]:
    """Functions per language that this analysis cannot read, so that zero entry points is not taken for a result."""
    out: dict[str, int] = {}
    for f in parsed_files or ():
        lang = str(f.get("lang_id") or "").lower()
        if not lang or lang in SUPPORTED_LANG_MAP or lang in _NOT_PROGRAMS or is_test_path(str(f.get("path") or "")):
            continue
        n = sum(1 for fn in f.get("functions") or () if isinstance(fn, dict) and not fn.get("is_synthetic_slice"))
        if n:
            out[lang] = out.get(lang, 0) + n
    return dict(sorted(out.items()))


def compute_deadline_propagation(
    parsed_files: list[dict[str, Any]],
    fcall_sites: list[dict[str, Any]],
    work_budget: int = DEFAULT_WORK_BUDGET,
) -> tuple[dict[FunctionKey, dict[str, Any]], dict[str, Any]]:
    """Compute per-entry-point deadline propagation and frontier depth.

    Returns ``(per_func_results, repo_summary)`` where:
      - ``per_func_results[(path, name, start_line)]`` is
        ``{"deadline_status": str, "deadline_frontier_depth": int}`` for every
        supported-language production entry point.
      - ``repo_summary`` carries repo-level counts, frontier depth histogram,
        ranked entry-point records (with ``dies_at`` named), matching rules,
        and honest caveats.
    """
    nodes: list[str] = []
    node_meta: list[FunctionKey] = []
    is_real: list[bool] = []
    node_lang: list[str | None] = []
    node_hv: list[dict[str, Any]] = []
    node_dinfo: list[dict[str, Any] | None] = []
    seen_nodes: set[str] = set()

    for f in parsed_files or ():
        path = str(f.get("path") or "")
        file_lang = SUPPORTED_LANG_MAP.get(str(f.get("lang_id") or "").lower())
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
            hv = func.get("hit_vector")
            node_hv.append(hv if isinstance(hv, dict) else {})
            dinfo = func.get("deadline_info")
            if isinstance(dinfo, dict):
                node_dinfo.append(dinfo)
                dlang = dinfo.get("language")
                node_lang.append(
                    str(dlang) if isinstance(dlang, str) and dlang in _SUPPORTED_CANONICAL_LANGS else file_lang
                )
            else:
                node_dinfo.append(None)
                node_lang.append(file_lang)

    n = len(nodes)
    if n == 0:
        return {}, _empty_summary(parsed_files)

    node_id_map: dict[str, int] = {nd: i for i, nd in enumerate(nodes)}

    # Collect confident internal edges, external/framework calls, and ambiguous calls.
    edges_dedup: dict[tuple[str, str], None] = {}
    edge_callees: dict[tuple[int, int], set[str]] = {}
    external_callees: list[set[str]] = [set() for _ in range(n)]
    ambiguous_out: list[int] = [0] * n

    for s in fcall_sites or ():
        if not isinstance(s, dict):
            continue
        res = s.get("resolution")
        src_str = _node(str(s.get("src_path") or ""), str(s.get("src_name") or ""), int(s.get("src_line", 0) or 0))
        src_id = node_id_map.get(src_str)
        if src_id is None:
            continue
        callee = s.get("callee")
        callee_str = str(callee) if isinstance(callee, str) and callee else ""
        if res == "ambiguous":
            ambiguous_out[src_id] += 1
            continue
        if res in ("none", "external"):
            if callee_str:
                external_callees[src_id].add(callee_str)
            continue
        if res not in CONFIDENT_RESOLUTIONS or s.get("dst_kind") != "function":
            continue
        dst_str = _node(str(s.get("dst_path") or ""), str(s.get("dst_name") or ""), int(s.get("dst_line", 0) or 0))
        dst_id = node_id_map.get(dst_str)
        if dst_id is None or dst_id == src_id:
            continue
        edges_dedup.setdefault((src_str, dst_str), None)
        if callee_str:
            edge_callees.setdefault((src_id, dst_id), set()).add(callee_str)

    index = GraphIndex(nodes, ((a, b, 1.0) for a, b in edges_dedup))
    out_offsets = index.out_offsets
    out_targets = index.out_targets
    in_offsets = index.in_offsets
    in_sources = index.in_sources

    # ------------------------------------------------------------------
    # 1. Global O(V + E) reverse BFS for IO/wait reachability
    # ------------------------------------------------------------------
    has_io_or_wait: list[bool] = [
        is_real[v] and any((node_hv[v].get(sig, 0) or 0) > 0 for sig in IO_WAIT_SIGNALS) for v in range(n)
    ]
    reaches_io_or_wait: list[bool] = list(has_io_or_wait)
    rq: deque[int] = deque(v for v in range(n) if has_io_or_wait[v])
    while rq:
        v = rq.popleft()
        for e in range(in_offsets[v], in_offsets[v + 1]):
            u = in_sources[e]
            if not reaches_io_or_wait[u]:
                reaches_io_or_wait[u] = True
                rq.append(u)

    # ------------------------------------------------------------------
    # 2. Identify production entry points (zero non-test internal callers)
    # ------------------------------------------------------------------
    is_test_node: list[bool] = [is_test_path(node_meta[v][0]) for v in range(n)]
    entry_ids: list[int] = []
    for v in range(n):
        if not is_real[v] or is_test_node[v] or node_lang[v] not in _SUPPORTED_CANONICAL_LANGS:
            continue
        has_prod_caller = False
        for e in range(in_offsets[v], in_offsets[v + 1]):
            if not is_test_node[in_sources[e]]:
                has_prod_caller = True
                break
        if not has_prod_caller:
            entry_ids.append(v)

    if not entry_ids:
        return {}, _empty_summary(parsed_files)

    budget = WorkBudget(work_budget)
    budget_exhausted = False

    per_func_results: dict[FunctionKey, dict[str, Any]] = {}
    counts: dict[str, Any] = {
        "entry_points_total": 0,
        "carried": 0,
        "dropped": 0,
        "partial": 0,
        "absent": 0,
        "re-created": 0,
        "absent_io_exposed": 0,
        "dropped_at_depth_1": 0,
        "carried_to_external_boundary": 0,
        "work_budget_exhausted": False,
    }
    by_language: dict[str, dict[str, int]] = {}
    depth_hist: dict[str, int] = {}
    entry_records: list[dict[str, Any]] = []

    def _lang_bucket(lang: str) -> dict[str, int]:
        bucket = by_language.get(lang)
        if bucket is None:
            bucket = {
                "entry_points_total": 0,
                "carried": 0,
                "dropped": 0,
                "partial": 0,
                "absent": 0,
                "re-created": 0,
                "absent_io_exposed": 0,
                "dropped_at_depth_1": 0,
            }
            by_language[lang] = bucket
        return bucket

    for ep in entry_ids:
        lang = node_lang[ep] or "unknown"
        dinfo = node_dinfo[ep] or {}
        accepts = bool(dinfo.get("accepts_deadline", False))
        io_exposed = reaches_io_or_wait[ep]

        status: str
        frontier_depth: int
        dies_at: dict[str, Any] | None = None
        boundary_status: str
        ext_boundary_calls: list[str] = []

        if not accepts:
            status = "absent"
            frontier_depth = 0
            boundary_status = "absent"
        else:
            max_carried_depth = 0
            recreated_events: list[tuple[int, FunctionKey, str]] = []
            dropped_events: list[tuple[int, FunctionKey, str]] = []
            ext_fwd_all: set[str] = set()
            saw_ambiguous = False
            saw_untraced = False
            partial_events: list[tuple[int, FunctionKey, str]] = []

            visited: set[int] = {ep}
            bfs: deque[tuple[int, int]] = deque([(ep, 0)])

            try:
                while bfs:
                    u, d = bfs.popleft()
                    budget.charge(1)

                    u_info = node_dinfo[u] or {}
                    fwd = set(u_info.get("forwarded_callees") or ())
                    rec = set(u_info.get("recreated_callees") or ())
                    bg_callees = set(u_info.get("background_callees") or ())
                    mints_fresh = bool(u_info.get("mints_fresh_deadline", False))

                    if ambiguous_out[u] > 0:
                        saw_ambiguous = True

                    # External/framework calls from u (excluding pure language builtins).
                    u_ext = external_callees[u] - _PURE_BUILTINS
                    u_ext_fwd = u_ext & fwd
                    u_ext_rec = u_ext & rec
                    if u_ext_fwd:
                        ext_fwd_all.update(u_ext_fwd)
                        if d + 1 > max_carried_depth:
                            max_carried_depth = d + 1
                    recreated_events.extend((d + 1, node_meta[u], ext_c) for ext_c in sorted(u_ext_rec))

                    if mints_fresh and not rec:
                        recreated_events.append((d + 1, node_meta[u], "<fresh_timeout>"))

                    # #12431: the deadline takes effect in u when u sets or enforces it, hands it to an object, or
                    # passes it to any call. A callee left without it is then a gap in the cover, not a drop.
                    covered_callees = set(u_info.get("covered_callees") or ())
                    u_effective = bool(u_info.get("applies_deadline") or (fwd - _PURE_BUILTINS))

                    forwarded_any_internal = False
                    u_dropped_any = False

                    for e_idx in range(out_offsets[u], out_offsets[u + 1]):
                        budget.charge(1)
                        v = out_targets[e_idx]
                        callees_uv = edge_callees.get((u, v), set())
                        callee_label = min(callees_uv) if callees_uv else node_meta[v][1]

                        if callees_uv & rec:
                            recreated_events.append((d + 1, node_meta[u], callee_label))
                            continue

                        v_info = node_dinfo[v] or {}
                        v_accepts = bool(v_info.get("accepts_deadline", False))
                        v_forwarded = bool(callees_uv & fwd)

                        if v_accepts and v_forwarded and not (callees_uv & bg_callees):
                            forwarded_any_internal = True
                            if d + 1 > max_carried_depth:
                                max_carried_depth = d + 1
                            if v not in visited:
                                visited.add(v)
                                bfs.append((v, d + 1))
                        elif (v_forwarded or callees_uv & covered_callees) and not (callees_uv & bg_callees):
                            # Handed over under a name this analysis does not read as a deadline, or inside an
                            # object. It is not dropped here, and what the callee does with it is not known.
                            saw_untraced = True
                            if d + 1 > max_carried_depth:
                                max_carried_depth = d + 1
                        elif reaches_io_or_wait[v] or v_accepts or (callees_uv & bg_callees):
                            gap = (d + 1, node_meta[u], callee_label)
                            if u_effective and not (callees_uv & bg_callees):
                                partial_events.append(gap)
                            else:
                                dropped_events.append(gap)
                            u_dropped_any = True

                    if (
                        not forwarded_any_internal
                        and not u_ext_fwd
                        and not u_dropped_any
                        and not u_ext_rec
                        and not mints_fresh
                        and not u_effective
                        and has_io_or_wait[u]
                    ):
                        ext_label = min(u_ext) if u_ext else node_meta[u][1]
                        dropped_events.append((d + 1, node_meta[u], ext_label))

            except WorkBudgetExceeded:
                budget_exhausted = True

            if recreated_events:
                recreated_events.sort(key=lambda item: (item[0], item[1], item[2]))
                depth, meta_u, callee_lbl = recreated_events[0]
                status = "re-created"
                frontier_depth = depth
                dies_at = {**_func_ref(meta_u), "callee": callee_lbl}
                boundary_status = "re-created"
            elif dropped_events:
                dropped_events.sort(key=lambda item: (item[0], item[1], item[2]))
                depth, meta_u, callee_lbl = dropped_events[0]
                status = "dropped"
                frontier_depth = depth
                dies_at = {**_func_ref(meta_u), "callee": callee_lbl}
                boundary_status = "dropped"
            elif partial_events:
                partial_events.sort(key=lambda item: (item[0], item[1], item[2]))
                depth, meta_u, callee_lbl = partial_events[0]
                status = "partial"
                frontier_depth = depth
                dies_at = {**_func_ref(meta_u), "callee": callee_lbl}
                boundary_status = "partial"
            else:
                status = "carried"
                frontier_depth = max_carried_depth
                ext_boundary_calls = sorted(ext_fwd_all)
                if ext_boundary_calls:
                    boundary_status = "unknown_beyond_external"
                elif saw_ambiguous:
                    boundary_status = "unknown_ambiguous"
                elif saw_untraced:
                    boundary_status = "unknown_in_callee"
                else:
                    boundary_status = "complete"

        meta_ep = node_meta[ep]
        per_func_results[meta_ep] = {
            "deadline_status": status,
            "deadline_frontier_depth": frontier_depth,
            "deadline_io_exposed": io_exposed,
        }

        counts["entry_points_total"] += 1
        counts[status] += 1
        if status == "absent" and io_exposed:
            counts["absent_io_exposed"] += 1
        if status == "dropped" and frontier_depth == 1:
            counts["dropped_at_depth_1"] += 1
        if status == "carried" and boundary_status == "unknown_beyond_external":
            counts["carried_to_external_boundary"] += 1

        lb = _lang_bucket(lang)
        lb["entry_points_total"] += 1
        lb[status] += 1
        if status == "absent" and io_exposed:
            lb["absent_io_exposed"] += 1
        if status == "dropped" and frontier_depth == 1:
            lb["dropped_at_depth_1"] += 1

        if status != "absent":
            dk = str(frontier_depth)
            depth_hist[dk] = depth_hist.get(dk, 0) + 1

        if status != "absent" or io_exposed:
            rec_item: dict[str, Any] = {
                **_func_ref(meta_ep),
                "language": lang,
                "status": status,
                "frontier_depth": frontier_depth,
                "dies_at": dies_at,
                "boundary_status": boundary_status,
                "io_exposed": io_exposed,
            }
            if dinfo.get("deadline_params"):
                rec_item["deadline_params"] = list(dinfo["deadline_params"])
            if dinfo.get("match_rule"):
                rec_item["match_rule"] = dinfo["match_rule"]
            if ext_boundary_calls:
                rec_item["external_boundary_calls"] = ext_boundary_calls
            entry_records.append(rec_item)

    counts["work_budget_exhausted"] = budget_exhausted

    _status_rank = {"re-created": 0, "dropped": 1, "partial": 2, "carried": 3, "absent": 4}
    entry_records.sort(
        key=lambda r: (
            _status_rank.get(r["status"], 4),
            r["frontier_depth"] if r["status"] in ("re-created", "dropped", "partial") else -r["frontier_depth"],
            r["path"],
            r["start_line"],
            r["name"],
        )
    )

    sorted_hist = {k: depth_hist[k] for k in sorted(depth_hist, key=int)}

    repo_summary: dict[str, Any] = {
        "counts": counts,
        "by_language": dict(sorted(by_language.items())),
        "unsupported_languages": _unsupported_languages(parsed_files),
        "frontier_depth_histogram": sorted_hist,
        "entry_points": entry_records[:TOP_K],
        "matching_rules": LANGUAGE_MATCHING_RULES,
        "caveats": [
            EXTERNAL_BOUNDARY_CAVEAT,
            AMBIGUOUS_DISPATCH_CAVEAT,
            DROPPED_AT_DEPTH_1_CAVEAT,
            UNSUPPORTED_LANGUAGE_CAVEAT,
        ],
    }
    return per_func_results, repo_summary


def attach_deadline_propagation(
    parsed_files: list[dict[str, Any]],
    fcall_sites: list[dict[str, Any]],
    work_budget: int = DEFAULT_WORK_BUDGET,
) -> dict[str, Any]:
    """Compute deadline propagation, hang status/depth on entry-point functions, and return repo summary."""
    per_func_results, repo_summary = compute_deadline_propagation(
        parsed_files,
        fcall_sites,
        work_budget=work_budget,
    )
    for f in parsed_files or ():
        path = str(f.get("path") or "")
        for func in f.get("functions") or ():
            if not isinstance(func, dict) or func.get("is_synthetic_slice"):
                continue
            key: FunctionKey = (path, str(func.get("name") or ""), int(func.get("start_line", 0) or 0))
            res = per_func_results.get(key)
            if res is not None:
                func["deadline_status"] = res["deadline_status"]
                func["deadline_frontier_depth"] = res["deadline_frontier_depth"]
                func["deadline_io_exposed"] = res["deadline_io_exposed"]  # read by clock_card.py (#11525)
            else:
                func["deadline_status"] = None
                func["deadline_frontier_depth"] = None
                func["deadline_io_exposed"] = None
    return repo_summary
