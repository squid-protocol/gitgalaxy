# ==============================================================================
# GitGalaxy Core: Scarcity Bounds Fact Channel (#11519)
#
# PURPOSE:
# Extracts the numeric (or symbolic) bounds syntactically attached to temporal
# and concurrent resource constructs:
#   - pool      thread/worker/connection pool size, Semaphore(8), maxPoolSize
#   - queue     buffered channel capacity make(chan T, 64), BlockingQueue(100)
#   - timeout   setTimeout(fn, 300), WithTimeout(ctx, 5*time.Second), timeout=30, and a limit the
#               code enforces itself: a clock comparison that ends the work (`clock_limits.py`, #12430)
#               or an OS alarm (signal.alarm(60), setitimer)
#   - retry     retry/attempt caps, backoff ceilings, max_retries=3
#   - iteration loop/pass caps, maxIterations, batch sizes with a cutoff
#   - interval  ticker/cron/poll periods, setInterval(fn, 1000), NewTicker(...)
#   - delay     how long work is put off before it runs (AGC WAITLIST, DELAYJOB). Other languages'
#               sleeps and one-shot timers are still `timeout`, as #11519 defined it.
#   - unlimited a time limit written as "no limit" (#12432). Not a bound: nothing that counts limits counts it.
#
# What the sentinels mean (#12432):
#   any time limit of -1                                            unlimited
#   0 in poll, epoll_wait, WaitForSingleObject, settimeout,         timeout (return at once)
#     setTimeout, a Python `timeout=0` argument
#   0 in CURLOPT_TIMEOUT(_MS), Java setSoTimeout / setConnectTimeout, unlimited
#     and a `timeout` field in Go, Java, Kotlin, JavaScript
#   0 in alarm, sleep, usleep and the other sleeps                  no row (disarm, or give up the turn)
#   0 assigned to a timeout in C, C++, C#, Rust, Python             no row (not set yet)
#   NULL, None, INFINITE, Wait(-1)                                  no row
#
# Part of #11518 (the time-management axis). Scope of #11519: Go, Java, Python,
# JavaScript/TypeScript. Other languages get per-language follow-ons.
#
# DISCIPLINE:
#   - Pure bounded regexes + linear single-pass literal/comment shielding and
#     bounded-scan argument splitting (no AST, no unbounded quantifiers, ReDoS-
#     proof per gitgalaxy/standards/how_to_add_a_language.md).
#   - Strings and comments are shielded before matching so a construct inside a
#     string literal or comment never emits a bound.
#   - Emits a flat list of dicts in source order (`line`, column).
# ==============================================================================
from __future__ import annotations

import bisect
import re
from typing import Any

from gitgalaxy.core import agc_executive
from gitgalaxy.core.clock_limits import find_clock_limits

SUPPORTED_DIALECTS: frozenset[str] = frozenset(
    {
        "go",
        "java",
        "kotlin",
        "python",
        "javascript",
        "c_cpp",
        "csharp",
        "rust",
        "cobol",
        "csd",
        "jcl",
        "pli",
        "hlasm",
        "agc_assembly",
    }
)

# A time limit written as "no limit" (#12432): `poll(fds, n, -1)`, `setSoTimeout(0)`. A row of its own kind, so nothing
# that counts limits counts it.
UNLIMITED = "unlimited"

BOUND_KINDS: tuple[str, ...] = ("pool", "queue", "timeout", "retry", "iteration", "interval", "delay")

# Upper bound on how many characters forward we scan to close a call's `(...)`.
_MAX_ARG_SCAN = 1200

# Maximum expression length accepted as a bound literal.
_MAX_LITERAL_LEN = 120

# Non-bound tokens that mean "absent/unbounded" or are type names / keywords.
_NON_BOUND_TOKENS: frozenset[str] = frozenset(
    {
        "none",
        "null",
        "nil",
        "undefined",
        "true",
        "false",
        "nan",
        "infinity",
        "-infinity",
        "this",
        "self",
        "super",
        "ctx",
        "context",
        "err",
        "error",
        # TypeScript / type-annotation keywords (e.g. `timeout: number`)
        "number",
        "string",
        "boolean",
        "any",
        "unknown",
        "never",
        "void",
        "object",
        "bigint",
        "symbol",
        "int",
        "float",
        "str",
        "bool",
        "duration",
        "time.duration",
        # C / C++ / C# / Rust type keywords
        "int32",
        "int64",
        "uint32",
        "uint64",
        "usize",
        "isize",
        "u8",
        "u16",
        "u32",
        "u64",
        "u128",
        "i8",
        "i16",
        "i32",
        "i64",
        "i128",
        "f32",
        "f64",
        "size_t",
        "timespan",
        "datetime",
        "nullptr",
        "infinite",
    }
)

# Pure numeric literal (int, float, scientific, hex, binary, octal, underscores, Java L/f/d, JS n).
_NUMERIC_ATOM = re.compile(
    r"^[+-]?(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|\d[\d_]*(?:\.[\d_]+)?(?:[eE][+-]?\d+)?)[lLfFdDnN]?$"
)
_NUMERIC_EXPR_SPLIT = re.compile(r"(?:<<|>>|\*\*|[+\-*/])")

# Go `time.<Unit>` duration constants.
_GO_TIME_UNIT = re.compile(r"\btime\.(Nanosecond|Microsecond|Millisecond|Second|Minute|Hour)\b")
_GO_DURATION_CAST = re.compile(r"^time\.Duration\(([^()]{1,80})\)$")


def _alt(names: tuple[str, ...]) -> str:
    return "|".join(names)


# Canonical interval stems (#12580): whole names only — a prefix can turn a period into a step
# count (e.g. `target_update_interval=10000`, `val_check_interval=1.0`).
_INTERVAL_STEMS: tuple[str, ...] = (
    "poll",
    "heartbeat",
    "refresh",
    "tick",
    "sync",
    "check",
    "flush",
    "update",
    "scan",
    "ping",
    "keepalive",
)


def _interval_names(
    *,
    snake: bool = False,
    upper: bool = False,
    camel: bool = False,
    pascal: bool = False,
    extra_stems: tuple[str, ...] = (),
    extra_names: tuple[str, ...] = (),
) -> tuple[str, ...]:
    stems = _INTERVAL_STEMS + extra_stems
    out: list[str] = []
    if pascal:
        out.extend(f"{s.capitalize()}Interval" for s in stems)
        out.append("KeepAliveInterval")
    if camel:
        out.extend(f"{s}Interval" for s in stems)
        out.append("keepAliveInterval")
    if snake:
        out.extend(f"{s}_interval" for s in stems)
        out.append("keep_alive_interval")
    if upper:
        out.extend(f"{s.upper()}_INTERVAL" for s in stems)
        out.append("KEEP_ALIVE_INTERVAL")
    out.extend(extra_names)
    return tuple(out)


_JAVA_TIMEUNITS = _alt(("NANOSECONDS", "MICROSECONDS", "MILLISECONDS", "SECONDS", "MINUTES", "HOURS", "DAYS"))
_JAVA_DUR_UNITS = _alt(("Nanos", "Millis", "Seconds", "Minutes", "Hours", "Days"))
_JAVA_TO_UNITS = _alt(("Nanos", "Micros", "Millis", "Seconds", "Minutes", "Hours", "Days"))

# Java `Duration.of<Unit>(<expr>)` and `TimeUnit.<UNIT>`.
_JAVA_DURATION_OF = re.compile(r"^Duration\.of(" + _JAVA_DUR_UNITS + r")[ \t]*\(([^()]{1,80})\)$")
_JAVA_TIMEUNIT_TO = re.compile(
    r"^TimeUnit\.(" + _JAVA_TIMEUNITS + r")\.to(" + _JAVA_TO_UNITS + r")[ \t]*\(([^()]{1,80})\)$"
)
_JAVA_TIMEUNIT_ARG = re.compile(r"^TimeUnit\.(" + _JAVA_TIMEUNITS + r")$")

# Kotlin `5.seconds`, `timeout.milliseconds`, `5.toDuration(DurationUnit.SECONDS)`, and the two Java spellings.
_KT_UNITS = _alt(("nanoseconds", "microseconds", "milliseconds", "seconds", "minutes", "hours", "days"))
_KT_NUMBER = r"(?P<n>[\w.]{1,80}|\([^()]{1,80}\))"
_KT_DURATIONS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^" + _KT_NUMBER + r"\.(?P<unit>" + _KT_UNITS + r")$"),
    re.compile(
        r"^"
        + _KT_NUMBER
        + r"\.toDuration[ \t]*\([ \t]*(?P<unit>(?:DurationUnit\.)?(?:"
        + _JAVA_TIMEUNITS
        + r"))[ \t]*\)$"
    ),
    re.compile(r"^Duration\.of(?P<unit>" + _JAVA_DUR_UNITS + r")[ \t]*\((?P<n>[^()]{1,80})\)$"),
    re.compile(
        r"^(?P<unit>(?:TimeUnit\.)?(?:"
        + _JAVA_TIMEUNITS
        + r"))\.to(?:"
        + _JAVA_TO_UNITS
        + r")[ \t]*\((?P<n>[^()]{1,80})\)$"
    ),
)

# Python `timedelta(seconds=30)` / `datetime.timedelta(milliseconds=500)`.
_PY_TIMEDELTA = re.compile(
    r"^(?:datetime\.)?timedelta[ \t]*\([ \t]*"
    r"(microseconds|milliseconds|seconds|minutes|hours|days|weeks)[ \t]*=([^,()]{1,80})\)$"
)

# C++ `std::chrono::<unit>(<expr>)` and duration suffixes (`500ms`, `5s`).
_CPP_CHRONO_UNITS = _alt(("nanoseconds", "microseconds", "milliseconds", "seconds", "minutes", "hours"))
_CPP_CHRONO = re.compile(r"^(?:std::)?(?:chrono::)?(" + _CPP_CHRONO_UNITS + r")[ \t]*\(([^()]{1,80})\)$")
_CPP_DUR_SUFFIX = re.compile(r"^(\d[\d_]*(?:\.\d+)?)(ns|us|ms|s|min|h)$")

# C# `TimeSpan.From<Unit>(<expr>)`.
_CS_TIMESPAN_UNITS = _alt(("Ticks", "Microseconds", "Milliseconds", "Seconds", "Minutes", "Hours", "Days"))
_CS_TIMESPAN = re.compile(r"^TimeSpan\.From(" + _CS_TIMESPAN_UNITS + r")[ \t]*\(([^()]{1,80})\)$")

# Rust `Duration::from_<unit>(<expr>)`.
_RS_DUR_UNITS = _alt(("nanos", "micros", "millis", "secs", "secs_f64", "secs_f32"))
_RS_DURATION = re.compile(r"^(?:(?:std|tokio)::time::)?Duration::from_(" + _RS_DUR_UNITS + r")[ \t]*\(([^()]{1,80})\)$")

# Symbolic expression start: identifier, member access, env/config lookup, or arithmetic with an identifier.
_HAS_IDENT = re.compile(r"[A-Za-z_]")
_DISALLOWED_EXPR_START = re.compile(r"^(?:func\b|function\b|lambda\b|class\b|new\b|struct\b|interface\b|\{|\[|\()")
_ARROW_OR_BLOCK = re.compile(r"=>|\bfunction\b|\blambda\b|[{};]")
_TS_TYPE_UNION = re.compile(
    r"^(?:number|string|boolean|null|undefined|any|unknown|void|never|Duration)"
    r"(?:[ \t]*\|[ \t]*(?:number|string|boolean|null|undefined|any|unknown|void|never|Duration))+$"
)


def _shield_strings_and_comments(code: str, dialect: str) -> str:
    """Linear O(n), index-aligned shield blanking strings and comments with spaces (newlines kept).

    Works identically on raw source and on Prism's already-comment-stripped `code_stream`.
    """
    n = len(code)
    out = list(code)
    i = 0
    is_python = dialect == "python"
    is_go = dialect == "go"
    is_java = dialect == "java"
    is_js = dialect == "javascript"
    is_kotlin = dialect == "kotlin"

    while i < n:
        ch = code[i]
        # Comments
        if is_python and ch == "#":
            while i < n and code[i] != "\n":
                out[i] = " "
                i += 1
            continue
        if not is_python and ch == "/" and i + 1 < n:
            nxt = code[i + 1]
            if nxt == "/":
                while i < n and code[i] != "\n":
                    out[i] = " "
                    i += 1
                continue
            if nxt == "*":
                out[i] = " "
                out[i + 1] = " "
                i += 2
                while i < n:
                    if code[i] == "*" and i + 1 < n and code[i + 1] == "/":
                        out[i] = " "
                        out[i + 1] = " "
                        i += 2
                        break
                    if code[i] != "\n":
                        out[i] = " "
                    i += 1
                continue

        # Triple-quoted strings (Python """ / ''', Java """)
        if (
            ((is_python and ch in ('"', "'")) or ((is_java or is_kotlin) and ch == '"'))
            and i + 2 < n
            and code[i + 1] == ch
            and code[i + 2] == ch
        ):
            q = ch
            out[i] = out[i + 1] = out[i + 2] = " "
            i += 3
            while i < n:
                if code[i] == "\\" and i + 1 < n and not is_kotlin:  # a Kotlin raw string has no escapes
                    if code[i] != "\n":
                        out[i] = " "
                    if code[i + 1] != "\n":
                        out[i + 1] = " "
                    i += 2
                    continue
                if code[i] == q and i + 2 < n and code[i + 1] == q and code[i + 2] == q:
                    out[i] = out[i + 1] = out[i + 2] = " "
                    i += 3
                    break
                if code[i] != "\n":
                    out[i] = " "
                i += 1
            continue

        # Raw / template strings (`...`) in Go and JS/TS
        if (is_go or is_js) and ch == "`":
            out[i] = " "
            i += 1
            while i < n:
                if is_js and code[i] == "\\" and i + 1 < n:
                    if code[i] != "\n":
                        out[i] = " "
                    if code[i + 1] != "\n":
                        out[i + 1] = " "
                    i += 2
                    continue
                if code[i] == "`":
                    out[i] = " "
                    i += 1
                    break
                if code[i] != "\n":
                    out[i] = " "
                i += 1
            continue

        # A Kotlin name in backticks (`it's late`) is no call, and its apostrophe opens no literal.
        if is_kotlin and ch == "`":
            end = code.find("`", i + 1, i + 200)
            if end != -1 and "\n" not in code[i:end]:
                out[i : end + 1] = " " * (end + 1 - i)
                i = end + 1
                continue

        # Single-line quoted strings ("..." or '...')
        if ch in ('"', "'"):
            q = ch
            out[i] = " "
            i += 1
            while i < n and code[i] != "\n":
                if code[i] == "\\" and i + 1 < n:
                    out[i] = " "
                    if code[i + 1] != "\n":
                        out[i + 1] = " "
                    i += 2
                    continue
                if code[i] == q:
                    out[i] = " "
                    i += 1
                    break
                out[i] = " "
                i += 1
            continue

        i += 1

    return "".join(out)


def _line_starts(text: str) -> list[int]:
    starts = [0]
    pos = text.find("\n")
    while pos != -1:
        starts.append(pos + 1)
        pos = text.find("\n", pos + 1)
    return starts


def _line_of(starts: list[int], offset: int) -> int:
    return bisect.bisect_right(starts, offset)


def _extract_call_args(shielded: str, raw: str, open_paren: int) -> list[tuple[str, str]]:
    """Split top-level arguments of a call starting at `open_paren` (`(`).

    Walks `shielded` linearly (capped at `_MAX_ARG_SCAN` chars) so strings and
    comments inside arguments never confuse delimiter balancing, and returns
    `[(raw_arg, shielded_arg), ...]` for each comma-separated argument.
    """
    n = len(shielded)
    if open_paren >= n or shielded[open_paren] != "(":
        return []
    limit = min(n, open_paren + _MAX_ARG_SCAN)
    depth_p = 1
    depth_b = 0
    depth_c = 0
    arg_start = open_paren + 1
    args: list[tuple[str, str]] = []
    i = open_paren + 1
    while i < limit:
        ch = shielded[i]
        if ch == "(":
            depth_p += 1
        elif ch == ")":
            depth_p -= 1
            if depth_p == 0:
                if i > arg_start or args:
                    args.append((raw[arg_start:i], shielded[arg_start:i]))
                return args
        elif ch == "[":
            depth_b += 1
        elif ch == "]":
            if depth_b > 0:
                depth_b -= 1
        elif ch == "{":
            depth_c += 1
        elif ch == "}":
            if depth_c > 0:
                depth_c -= 1
        elif ch == "," and depth_p == 1 and depth_b == 0 and depth_c == 0:
            args.append((raw[arg_start:i], shielded[arg_start:i]))
            arg_start = i + 1
        i += 1
    return []


def _is_numeric_core(expr: str) -> bool:
    s = expr.strip()
    if not s:
        return False
    if _NUMERIC_ATOM.match(s):
        return True
    parts = [p.strip(" \t()") for p in _NUMERIC_EXPR_SPLIT.split(s)]
    return 2 <= len(parts) <= 8 and all(bool(p) and bool(_NUMERIC_ATOM.match(p)) for p in parts)


def _normalize_ws(text: str) -> str:
    return " ".join(text.split())


def _classify_bound(
    raw_expr: str,
    shielded_expr: str,
    dialect: str,
    explicit_unit: str | None = None,
) -> tuple[str, str | None, bool] | None:
    """Classify an extracted bound expression into `(literal, unit, symbolic)` or None.

    Returns None when the expression is not a valid bound (empty, bare string
    literal, null/None/boolean, callback/closure, or TypeScript type annotation).
    """
    raw_clean = _normalize_ws(raw_expr)
    shielded_clean = _normalize_ws(shielded_expr)
    if not raw_clean or len(raw_clean) > _MAX_LITERAL_LEN:
        return None
    # If the entire expression was shielded away, it was a bare string/comment literal.
    if not shielded_clean:
        return None
    # Reject bare quoted string literals even if quotes were partially preserved.
    if raw_clean[0] in ('"', "'", "`") and raw_clean[-1] == raw_clean[0]:
        return None
    low = raw_clean.lower()
    if low in _NON_BOUND_TOKENS:
        return None
    if _TS_TYPE_UNION.match(raw_clean):
        return None
    if _DISALLOWED_EXPR_START.match(shielded_clean) or _ARROW_OR_BLOCK.search(shielded_clean):
        return None

    # Language-specific unit wrappers
    if dialect == "go":
        unit_m = _GO_TIME_UNIT.search(shielded_clean)
        if unit_m:
            unit = f"time.{unit_m.group(1)}"
            # Check if everything besides `time.<Unit>` and `*` / `/` / `time.Duration(...)` is numeric
            without_unit = _GO_TIME_UNIT.sub("1", shielded_clean)
            cast_m = _GO_DURATION_CAST.match(without_unit.strip())
            if cast_m:
                without_unit = cast_m.group(1)
            # Also handle `time.Duration(5) * time.Second` -> `time.Duration(5) * 1`
            without_unit = re.sub(r"\btime\.Duration\(([^()]{1,80})\)", r"(\1)", without_unit)
            symbolic = not _is_numeric_core(without_unit)
            return (raw_clean, explicit_unit or unit, symbolic)

    if dialect == "java":
        dur_m = _JAVA_DURATION_OF.match(raw_clean)
        if dur_m:
            unit = dur_m.group(1)
            inner = dur_m.group(2).strip()
            if not inner or inner.lower() in _NON_BOUND_TOKENS:
                return None
            return (raw_clean, explicit_unit or unit, not _is_numeric_core(inner))
        tu_m = _JAVA_TIMEUNIT_TO.match(raw_clean)
        if tu_m:
            unit = f"TimeUnit.{tu_m.group(1)}"
            inner = tu_m.group(3).strip()
            if not inner or inner.lower() in _NON_BOUND_TOKENS:
                return None
            return (raw_clean, explicit_unit or unit, not _is_numeric_core(inner))

    if dialect == "kotlin":
        for pattern in _KT_DURATIONS:
            kt_m = pattern.match(raw_clean)
            if kt_m:
                inner = kt_m.group("n").strip()
                if not inner or inner.lower() in _NON_BOUND_TOKENS:
                    return None
                return (raw_clean, explicit_unit or kt_m.group("unit"), not _is_numeric_core(inner))

    if dialect == "python":
        td_m = _PY_TIMEDELTA.match(raw_clean)
        if td_m:
            unit = td_m.group(1)
            inner = td_m.group(2).strip()
            if not inner or inner.lower() in _NON_BOUND_TOKENS:
                return None
            return (raw_clean, explicit_unit or unit, not _is_numeric_core(inner))

    if dialect == "c_cpp":
        ch_m = _CPP_CHRONO.match(raw_clean)
        if ch_m:
            unit = ch_m.group(1)
            inner = ch_m.group(2).strip()
            if not inner or inner.lower() in _NON_BOUND_TOKENS:
                return None
            return (raw_clean, explicit_unit or unit, not _is_numeric_core(inner))
        sf_m = _CPP_DUR_SUFFIX.match(raw_clean)
        if sf_m:
            return (raw_clean, explicit_unit or sf_m.group(2), False)

    if dialect == "csharp":
        ts_m = _CS_TIMESPAN.match(raw_clean)
        if ts_m:
            unit = ts_m.group(1)
            inner = ts_m.group(2).strip()
            if not inner or inner.lower() in _NON_BOUND_TOKENS:
                return None
            return (raw_clean, explicit_unit or unit, not _is_numeric_core(inner))

    if dialect == "rust":
        rs_m = _RS_DURATION.match(raw_clean)
        if rs_m:
            unit = rs_m.group(1)
            inner = rs_m.group(2).strip()
            if not inner or inner.lower() in _NON_BOUND_TOKENS:
                return None
            return (raw_clean, explicit_unit or unit, not _is_numeric_core(inner))

    if _is_numeric_core(raw_clean):
        return (raw_clean, explicit_unit, False)

    # Otherwise, must look like a real symbolic expression (contains an identifier)
    if _HAS_IDENT.search(shielded_clean):
        return (raw_clean, explicit_unit, True)

    return None


def _split_kwarg(raw_arg: str, shielded_arg: str) -> tuple[str | None, str, str]:
    """Split Python `key=value` kwarg (top-level `=`), or return `(None, raw_arg, shielded_arg)`."""
    depth = 0
    for idx, ch in enumerate(shielded_arg):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth > 0:
                depth -= 1
        elif ch == "=" and depth == 0:
            if idx + 1 < len(shielded_arg) and shielded_arg[idx + 1] == "=":
                continue
            if idx > 0 and shielded_arg[idx - 1] in "!<>=":
                continue
            key = shielded_arg[:idx].strip()
            if key and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                return (key, raw_arg[idx + 1 :], shielded_arg[idx + 1 :])
            break
    return (None, raw_arg, shielded_arg)


def _extract_value_expr(shielded: str, raw: str, start: int) -> tuple[str, str]:
    """Read one RHS expression starting at `start`, stopping at a top-level delimiter or newline.

    Linear scan bounded to `_MAX_LITERAL_LEN + 32` characters so nested calls like
    `int(os.getenv("RETRIES", "3"))` stay intact without regex backtracking.
    """
    n = len(shielded)
    i = start
    while i < n and shielded[i] in " \t":
        i += 1
    expr_start = i
    limit = min(n, expr_start + _MAX_LITERAL_LEN + 32)
    depth_p = 0
    depth_b = 0
    depth_c = 0
    while i < limit:
        ch = shielded[i]
        if ch in "\r\n":
            break
        if ch == "(":
            depth_p += 1
        elif ch == ")":
            if depth_p == 0:
                break
            depth_p -= 1
        elif ch == "[":
            depth_b += 1
        elif ch == "]":
            if depth_b == 0:
                break
            depth_b -= 1
        elif ch == "{":
            depth_c += 1
        elif ch == "}":
            if depth_c == 0:
                break
            depth_c -= 1
        elif ch in ",;" and depth_p == 0 and depth_b == 0 and depth_c == 0:
            break
        i += 1
    return (raw[expr_start:i], shielded[expr_start:i])


def _overlaps_call(span_start: int, span_end: int, call_spans: list[tuple[int, int]]) -> bool:
    return any(cs < span_end and ce > span_start for cs, ce in call_spans)


def _matched_kind(m: re.Match[str]) -> tuple[str, str] | None:
    groups = m.groupdict()
    for kind in BOUND_KINDS:
        val = groups.get(kind)
        if val is not None:
            return (kind, val)
    return None


# ==============================================================================
# Go patterns
# ==============================================================================
_GO_CALLS = re.compile(
    r"\b(?:"
    r"(?P<make_chan>make)[ \t]*\("
    r"|(?P<with_timeout>context\.WithTimeout(?:Cause)?)[ \t]*\("
    r"|(?P<time_after>time\.After(?:Func)?)[ \t]*\("
    r"|(?P<time_timer>time\.NewTimer)[ \t]*\("
    r"|(?P<time_sleep>time\.Sleep)[ \t]*\("
    r"|(?P<time_ticker>time\.(?:NewTicker|Tick))[ \t]*\("
    r"|(?P<sem_weighted>semaphore\.NewWeighted)[ \t]*\("
    r"|(?P<set_limit>SetLimit)[ \t]*\("
    r"|(?P<max_conns>SetMax(?:Open|Idle)Conns)[ \t]*\("
    r"|(?P<set_deadline>Set(?:Read|Write)?Deadline)[ \t]*\("
    r"|(?P<with_retries>WithMax(?:Retries|Attempts))[ \t]*\("
    r"|(?P<with_iters>WithMaxIterations)[ \t]*\("
    r")"
)
_GO_CHAN_TYPE = re.compile(r"^[ \t]*(?:<-)?chan(?:<-)?\b")


_GO_FIELDS = re.compile(
    r"\b(?:"
    r"(?P<pool>"
    + _alt(
        (
            "MaxIdleConns",
            "MaxOpenConns",
            "MaxConnsPerHost",
            "MaxIdleConnsPerHost",
            "MaxWorkers",
            "PoolSize",
            "MaxPoolSize",
            "WorkerCount",
            "NumWorkers",
            "MaxConcurrency",
            "maxWorkers",
            "poolSize",
            "maxPoolSize",
            "workerCount",
            "numWorkers",
        )
    )
    + r")"
    r"|(?P<queue>"
    + _alt(("QueueSize", "MaxQueueSize", "BufferSize", "ChannelBuffer", "queueSize", "maxQueueSize"))
    + r")"
    r"|(?P<timeout>"
    + _alt(
        (
            "Timeout",
            "ReadTimeout",
            "WriteTimeout",
            "IdleTimeout",
            "DialTimeout",
            "HandshakeTimeout",
            "ResponseHeaderTimeout",
            "ExpectContinueTimeout",
            "ReadHeaderTimeout",
            "ConnMaxLifetime",
            "ConnMaxIdleTime",
            "MaxConnIdleTime",
            "RequestTimeout",
            "ConnectTimeout",
            "timeout",
            "readTimeout",
            "writeTimeout",
            "idleTimeout",
            "dialTimeout",
            "requestTimeout",
        )
    )
    + r")"
    r"|(?P<retry>"
    + _alt(
        (
            "MaxRetries",
            "MaxAttempts",
            "RetryCount",
            "RetryLimit",
            "MaxBackoff",
            "BackoffLimit",
            "MaxRetryBackoff",
            "maxRetries",
            "maxAttempts",
            "retryLimit",
            "maxBackoff",
        )
    )
    + r")"
    r"|(?P<iteration>"
    + _alt(
        (
            "MaxIterations",
            "MaxPasses",
            "MaxSteps",
            "MaxDepth",
            "MaxHops",
            "MaxBatchSize",
            "BatchSize",
            "maxIterations",
            "maxPasses",
            "maxSteps",
            "maxDepth",
            "maxHops",
            "maxBatchSize",
            "batchSize",
        )
    )
    + r")"
    r"|(?P<interval>" + _alt(_interval_names(pascal=True, camel=True, extra_stems=("scrape",))) + r")"
    r")[ \t]*(?::(?!=)|(?<![=!<>:])=(?!=)|:=)"
)


def _extract_go(raw: str, shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen_keys: set[tuple[int, str, str]] = set()
    call_spans: list[tuple[int, int]] = []

    def _emit(pos: int, kind: str, construct: str, raw_expr: str, sh_expr: str) -> None:
        classified = _classify_bound(raw_expr, sh_expr, "go")
        if classified is None:
            return
        literal, unit, symbolic = classified
        line = _line_of(starts, pos)
        key = (line, kind, literal)
        if key in seen_keys:
            return
        seen_keys.add(key)
        hits.append(
            (
                pos,
                {
                    "bound_kind": kind,
                    "construct": construct,
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )

    for m in _GO_CALLS.finditer(shielded):
        open_p = m.end() - 1
        args = _extract_call_args(shielded, raw, open_p)
        if not args:
            continue
        call_spans.append((m.start(), m.end()))
        if m.group("make_chan"):
            if len(args) >= 2 and _GO_CHAN_TYPE.match(args[0][1]):
                _emit(m.start(), "queue", "make(chan)", args[1][0], args[1][1])
        elif m.group("with_timeout"):
            if len(args) >= 2:
                _emit(m.start(), "timeout", m.group("with_timeout"), args[1][0], args[1][1])
        elif m.group("time_after"):
            _emit(m.start(), "timeout", m.group("time_after"), args[0][0], args[0][1])
        elif m.group("time_timer"):
            _emit(m.start(), "timeout", "time.NewTimer", args[0][0], args[0][1])
        elif m.group("time_sleep"):
            _emit(m.start(), "timeout", "time.Sleep", args[0][0], args[0][1])
        elif m.group("time_ticker"):
            _emit(m.start(), "interval", m.group("time_ticker"), args[0][0], args[0][1])
        elif m.group("sem_weighted"):
            _emit(m.start(), "pool", "semaphore.NewWeighted", args[0][0], args[0][1])
        elif m.group("set_limit"):
            _emit(m.start(), "pool", "SetLimit", args[0][0], args[0][1])
        elif m.group("max_conns"):
            _emit(m.start(), "pool", m.group("max_conns"), args[0][0], args[0][1])
        elif m.group("set_deadline"):
            _emit(m.start(), "timeout", m.group("set_deadline"), args[0][0], args[0][1])
        elif m.group("with_retries"):
            _emit(m.start(), "retry", m.group("with_retries"), args[0][0], args[0][1])
        elif m.group("with_iters"):
            _emit(m.start(), "iteration", "WithMaxIterations", args[0][0], args[0][1])

    for m in _GO_FIELDS.finditer(shielded):
        matched = _matched_kind(m)
        if matched is None:
            continue
        kind, construct = matched
        val_raw, val_sh = _extract_value_expr(shielded, raw, m.end())
        if _overlaps_call(m.end(), m.end() + len(val_raw) + 4, call_spans):
            continue
        _emit(m.start(), kind, construct, val_raw, val_sh)

    return hits


# ==============================================================================
# Kotlin patterns (#12436): coroutines and kotlin.time, plus the java.util.concurrent forms as Kotlin writes them
# (no `new`, a bare imported `SECONDS`, named arguments, a type between the name and its `=`)
# ==============================================================================
_KT_GENERIC_OPT = r"(?:<(?:[^<>\n]|<[^<>\n]{0,60}>){0,80}>)?"
# construct -> (bound kind, argument index, the argument's names, index of a unit argument or None)
_KtSpec = tuple[str, int, tuple[str, ...], "int | None"]
# Top-level functions and constructors: never a member call.
_KT_BARE_CALLS: dict[str, _KtSpec] = {
    "delay": ("timeout", 0, ("timeMillis", "duration"), None),
    "withTimeout": ("timeout", 0, ("timeMillis", "timeout"), 1),
    "withTimeoutOrNull": ("timeout", 0, ("timeMillis", "timeout"), 1),
    "Semaphore": ("pool", 0, ("permits",), None),
    "ForkJoinPool": ("pool", 0, ("parallelism",), None),
    "ScheduledThreadPoolExecutor": ("pool", 0, ("corePoolSize",), None),
    "CountDownLatch": ("pool", 0, ("count",), None),
    "CyclicBarrier": ("pool", 0, ("parties",), None),
    "newFixedThreadPoolContext": ("pool", 0, ("nThreads",), None),
    "ArrayBlockingQueue": ("queue", 0, ("capacity",), None),
    "LinkedBlockingQueue": ("queue", 0, ("capacity",), None),
    "LinkedBlockingDeque": ("queue", 0, ("capacity",), None),
    "PriorityBlockingQueue": ("queue", 0, ("initialCapacity",), None),
    "Channel": ("queue", 0, ("capacity",), None),
}
# Setters: a member call (`builder.readTimeout(..)`) or, inside `apply { }`, a bare one.
_KT_SETTERS: dict[str, _KtSpec] = {
    **dict.fromkeys(
        (
            "connectTimeout",
            "readTimeout",
            "writeTimeout",
            "requestTimeout",
            "callTimeout",
            "setConnectTimeout",
            "setReadTimeout",
            "setWriteTimeout",
            "setSoTimeout",
            "setSocketTimeout",
            "setConnectionTimeout",
            "setIdleTimeout",
            "setMaxLifetime",
        ),
        ("timeout", 0, (), 1),
    ),
    **dict.fromkeys(
        ("setPollInterval", "setHeartbeatInterval", "setRefreshInterval", "pingInterval"), ("interval", 0, (), 1)
    ),
    **dict.fromkeys(
        (
            "setMaximumPoolSize",
            "setCorePoolSize",
            "setMaxPoolSize",
            "setMaxTotal",
            "setMaxIdle",
            "setMaxConcurrency",
            "setParallelism",
        ),
        ("pool", 0, (), None),
    ),
    **dict.fromkeys(("setQueueCapacity", "setMaxQueueSize"), ("queue", 0, (), None)),
    **dict.fromkeys(("setMaxRetries", "setMaxAttempts", "maxRetries", "maxAttempts"), ("retry", 0, (), None)),
    **dict.fromkeys(("setMaxIterations", "maxIterations", "setBatchSize"), ("iteration", 0, (), None)),
}
# Only as a member.
_KT_MEMBER_CALLS: dict[str, _KtSpec] = {
    "timeout": ("timeout", 0, (), 1),
    "limitedParallelism": ("pool", 0, ("parallelism",), None),
    "scheduleAtFixedRate": ("interval", 2, ("period",), 3),
    "scheduleWithFixedDelay": ("interval", 2, ("delay",), 3),
}
# Names shared with collections, sockets and flows: a bound only with a unit argument.
_KT_UNIT_CALLS: dict[str, _KtSpec] = {
    **dict.fromkeys(("get", "await", "tryLock", "poll", "awaitTermination", "orTimeout"), ("timeout", 0, (), 1)),
    **dict.fromkeys(("offer", "completeOnTimeout"), ("timeout", 1, (), 2)),
}
_KT_CALLS = re.compile(
    r"(?:"
    r"\b(?P<exec_pool>Executors\.new(?:FixedThreadPool|ScheduledThreadPool|WorkStealingPool))"
    r"|\b(?P<thread_sleep>Thread\.sleep)"
    r"|\bTimeUnit\.(?P<tu_sleep>" + _JAVA_TIMEUNITS + r")\.sleep"
    r"|\b(?P<tpe>ThreadPoolExecutor)"
    r"|@(?P<anno>Timeout|Scheduled|Retryable)"
    r"|(?<![\w.])(?P<ticker>fixedRateTimer|timer)"
    r"|\.(?P<try_acquire>tryAcquire)"
    r"|\.(?P<member>" + _alt((*_KT_MEMBER_CALLS, *_KT_UNIT_CALLS)) + r")"
    r"|(?<![\w@])(?P<setter>" + _alt(tuple(_KT_SETTERS)) + r")"
    r"|(?:(?<![\w.@])|(?<=\bjava\.util\.concurrent\.)|(?<=\bkotlinx\.coroutines\.))"
    r"(?P<bare>" + _alt(tuple(_KT_BARE_CALLS)) + r")" + _KT_GENERIC_OPT + r")[ \t]*\("
)
_KT_FIELDS = re.compile(
    r"\b(?:"
    r"(?P<pool>maxPoolSize|corePoolSize|maximumPoolSize|poolSize|maxWorkers|maxConcurrency"
    r"|MAX_POOL_SIZE|CORE_POOL_SIZE|POOL_SIZE|MAX_WORKERS)"
    r"|(?P<queue>queueCapacity|maxQueueSize|extraBufferCapacity|QUEUE_CAPACITY|MAX_QUEUE_SIZE)"
    r"|(?P<timeout>(?:(?:connect|read|write|socket|idle|request|call)Timeout|timeout)(?:Millis|Ms|Seconds)?"
    r"|(?:[A-Z]{1,20}_)?TIMEOUT(?:_(?:MS|MILLIS|SECONDS))?)"
    r"|(?P<retry>maxRetries|maxAttempts|retryLimit|maxBackoff|MAX_RETRIES|MAX_ATTEMPTS|RETRY_LIMIT|MAX_BACKOFF)"
    r"|(?P<iteration>maxIterations|maxPasses|maxSteps|maxDepth|maxHops|maxBatchSize|batchSize"
    r"|MAX_ITERATIONS|MAX_PASSES|MAX_STEPS|MAX_DEPTH|MAX_HOPS|MAX_BATCH_SIZE|BATCH_SIZE)"
    r"|(?P<interval>(?:"
    + _alt((*_INTERVAL_STEMS, "keepAlive"))
    + r")Interval(?:Millis|Ms|Seconds)?|(?:"
    + _alt((*(s.upper() for s in _INTERVAL_STEMS), "KEEP_ALIVE"))
    + r")_INTERVAL)"
    r")[ \t]{0,8}(?::[ \t]{0,8}[A-Za-z][\w.]{0,40}\??[ \t]{0,8})?=(?!=)"
)
# `fun Builder.readTimeout(` / `class Channel(`: a declaration of the name, up to the match.
_KT_DECLARES = re.compile(r"\b(?:fun|class|interface|object)\b[^=({]{0,160}$")
_KT_UNIT_ARG = re.compile(r"^(?:TimeUnit\.)?(" + _JAVA_TIMEUNITS + r")$")
# Written to mean "no limit".
_KT_NO_LIMIT = re.compile(r"^(?:Int|Long|Integer)\.MAX_VALUE$|^(?:Channel\.)?UNLIMITED$|^(?:Duration\.)?INFINITE$")
# `timeout = Timeout()`: an object that will hold a limit, not a limit.
_KT_NEW_OBJECT = re.compile(r"^[A-Z]\w{0,60}\(\)$")
# A socket or HTTP timeout of zero (or -1) is "wait forever", and a sleep or period of zero waits for nothing.
_KT_ZERO = re.compile(
    r"^(?:0|-1)(?:L|\.0*)?(?:\.(?:" + _KT_UNITS + r"))?$|^(?:Duration\.)?ZERO$|^Duration\.of\w+\(0L?\)$"
)


def _kt_unit(args: list[tuple[str, str]], idx: int | None) -> str | None:
    """The unit named by argument *idx* or by `unit =`, always spelled `TimeUnit.X`."""
    if idx is None:
        return None
    for i, (raw_a, sh_a) in enumerate(args):
        key, _, val = _split_kwarg(raw_a, sh_a)
        if key == "unit" or (key is None and i == idx):
            m = _KT_UNIT_ARG.match(_normalize_ws(val))
            if m:
                return f"TimeUnit.{m.group(1)}"
    return None


def _kt_arg(args: list[tuple[str, str]], idx: int, names: tuple[str, ...]) -> tuple[str, str] | None:
    """The argument passed as one of *names*, else the unnamed one at *idx*."""
    split = [_split_kwarg(raw_a, sh_a) for raw_a, sh_a in args]
    for key, val_raw, val_sh in split:
        if key in names:
            return (val_raw, val_sh)
    if idx < len(split) and (split[idx][0] is None or not names):
        return split[idx][1:]
    return None


def _extract_kotlin(raw: str, shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen_keys: set[tuple[int, str, str]] = set()
    call_spans: list[tuple[int, int]] = []

    def _emit(pos: int, kind: str, construct: str, arg: tuple[str, str] | None, unit: str | None = None) -> None:
        if arg is None:
            return
        bare = _normalize_ws(arg[1])
        if _KT_NO_LIMIT.match(bare) or _KT_NEW_OBJECT.match(bare):
            return
        if kind in ("timeout", "interval") and _KT_ZERO.match(bare):
            return
        classified = _classify_bound(arg[0], arg[1], "kotlin", explicit_unit=unit)
        if classified is None:
            return
        literal, found_unit, symbolic = classified
        line = _line_of(starts, pos)
        key = (line, kind, literal)
        if key in seen_keys:
            return
        seen_keys.add(key)
        hits.append(
            (
                pos,
                {
                    "bound_kind": kind,
                    "construct": construct,
                    "literal": literal,
                    "unit": found_unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )

    def _emit_spec(pos: int, name: str, spec: _KtSpec, args: list[tuple[str, str]]) -> None:
        kind, idx, names, unit_idx = spec
        _emit(pos, kind, name, _kt_arg(args, idx, names), _kt_unit(args, unit_idx))

    for m in _KT_CALLS.finditer(shielded):
        pos = m.start()
        line_start = starts[_line_of(starts, pos) - 1]
        if _KT_DECLARES.search(shielded[max(line_start, pos - 200) : pos]):
            continue
        args = _extract_call_args(shielded, raw, m.end() - 1)
        if not args:
            continue
        call_spans.append((pos, m.end()))
        if m.group("exec_pool"):
            _emit(pos, "pool", m.group("exec_pool"), _kt_arg(args, 0, ("nThreads", "corePoolSize", "parallelism")))
        elif m.group("thread_sleep"):
            _emit(pos, "timeout", "Thread.sleep", _kt_arg(args, 0, ("millis",)))
        elif m.group("tu_sleep"):
            slept = f"TimeUnit.{m.group('tu_sleep')}"
            _emit(pos, "timeout", f"{slept}.sleep", args[0], slept)
        elif m.group("tpe"):
            _emit(pos, "pool", "ThreadPoolExecutor", _kt_arg(args, 1, ("maximumPoolSize",)))
            unit = _kt_unit(args, 3)
            if unit:
                _emit(pos, "timeout", "ThreadPoolExecutor.keepAlive", _kt_arg(args, 2, ("keepAliveTime",)), unit)
        elif m.group("anno") == "Timeout":
            _emit(pos, "timeout", "@Timeout", _kt_arg(args, 0, ("value",)), _kt_unit(args, 1))
        elif m.group("anno"):
            kind, names = (
                ("interval", ("fixedRate", "fixedDelay"))
                if m.group("anno") == "Scheduled"
                else ("retry", ("maxAttempts", "maxRetries"))
            )
            for name in names:
                _emit(pos, kind, f"@{m.group('anno')}.{name}", _kt_arg(args, len(args), (name,)))
        elif m.group("ticker"):
            _emit(pos, "interval", m.group("ticker"), _kt_arg(args, len(args), ("period",)))
        elif m.group("try_acquire"):  # (timeout, unit) or (permits, timeout, unit)
            idx = len(args) - 1
            unit = _kt_unit(args, idx)
            if unit and idx >= 1:
                _emit(pos, "timeout", "tryAcquire", _kt_arg(args, idx - 1, ("timeout",)), unit)
        elif m.group("member"):
            name = m.group("member")
            if name in _KT_MEMBER_CALLS:
                _emit_spec(pos, name, _KT_MEMBER_CALLS[name], args)
            elif _kt_unit(args, _KT_UNIT_CALLS[name][3]):
                _emit_spec(pos, name, _KT_UNIT_CALLS[name], args)
        elif m.group("setter"):
            _emit_spec(pos, m.group("setter"), _KT_SETTERS[m.group("setter")], args)
        else:
            _emit_spec(pos, m.group("bare"), _KT_BARE_CALLS[m.group("bare")], args)

    for m in _KT_FIELDS.finditer(shielded):
        matched = _matched_kind(m)
        if matched is None:
            continue
        val_raw, val_sh = _extract_value_expr(shielded, raw, m.end())
        if not _overlaps_call(m.end(), m.end() + len(val_raw) + 4, call_spans):
            _emit(m.start(), matched[0], matched[1], (val_raw, val_sh))

    return hits


# ==============================================================================
# Java patterns
# ==============================================================================
_JAVA_GENERIC_OPT = r"(?:[ \t]*<(?:[^<>]|<[^<>]{0,60}>){0,80}>)?"
_JAVA_CALLS = re.compile(
    r"(?:"
    r"\b(?P<exec_pool>Executors\.new(?:FixedThreadPool|ScheduledThreadPool|WorkStealingPool))[ \t]*\("
    r"|\bnew[ \t]+(?P<tpe>ThreadPoolExecutor)[ \t]*\("
    r"|\bnew[ \t]+(?P<pool_ctor>Semaphore|ForkJoinPool|ScheduledThreadPoolExecutor|CountDownLatch|CyclicBarrier)[ \t]*\("
    r"|\bnew[ \t]+(?P<queue_ctor>ArrayBlockingQueue|LinkedBlockingQueue|LinkedBlockingDeque|PriorityBlockingQueue)"
    + _JAVA_GENERIC_OPT
    + r"[ \t]*\("
    r"|\b(?P<thread_sleep>Thread\.sleep)[ \t]*\("
    r"|\bTimeUnit\.(?P<tu_sleep>" + _JAVA_TIMEUNITS + r")\.sleep[ \t]*\("
    r"|\.(?P<tu_timeout>get|await|tryLock|tryAcquire|poll|awaitTermination|orTimeout)[ \t]*\("
    r"|\.(?P<tu_timeout3>offer|completeOnTimeout)[ \t]*\("
    r"|\.(?P<sched_interval>scheduleAtFixedRate|scheduleWithFixedDelay)[ \t]*\("
    r"|\.(?P<pool_setter>setMaximumPoolSize|setCorePoolSize|setMaxPoolSize|setMaxTotal|setMaxIdle|"
    r"setMaxConcurrency|setParallelism)[ \t]*\("
    r"|\.(?P<queue_setter>setQueueCapacity|setMaxQueueSize)[ \t]*\("
    r"|\.(?P<timeout_setter>timeout|connectTimeout|readTimeout|writeTimeout|requestTimeout|callTimeout|"
    r"setConnectTimeout|setReadTimeout|setWriteTimeout|setSoTimeout|setSocketTimeout|"
    r"setConnectionTimeout|setIdleTimeout|setMaxLifetime)[ \t]*\("
    r"|\.(?P<retry_setter>setMaxRetries|setMaxAttempts|maxRetries|maxAttempts|withMaxRetries|withMaxAttempts)[ \t]*\("
    r"|\.(?P<iter_setter>setMaxIterations|maxIterations|setBatchSize)[ \t]*\("
    r"|\.(?P<interval_setter>setPollInterval|setHeartbeatInterval|setRefreshInterval)[ \t]*\("
    r"|@(?P<anno_timeout>Timeout)[ \t]*\("
    r"|@(?P<anno_scheduled>Scheduled)[ \t]*\("
    r"|@(?P<anno_retry>Retryable)[ \t]*\("
    r")"
)

_JAVA_FIELDS = re.compile(
    r"\b(?:"
    r"(?P<pool>"
    + _alt(
        (
            "maxPoolSize",
            "corePoolSize",
            "poolSize",
            "maxWorkers",
            "maxConcurrency",
            "MAX_POOL_SIZE",
            "CORE_POOL_SIZE",
            "POOL_SIZE",
            "MAX_WORKERS",
        )
    )
    + r")"
    r"|(?P<queue>" + _alt(("queueCapacity", "maxQueueSize", "QUEUE_CAPACITY", "MAX_QUEUE_SIZE")) + r")"
    r"|(?P<timeout>"
    + _alt(
        (
            "timeoutMs",
            "connectTimeout",
            "readTimeout",
            "writeTimeout",
            "socketTimeout",
            "idleTimeout",
            "requestTimeout",
            "TIMEOUT_MS",
            "CONNECT_TIMEOUT",
            "READ_TIMEOUT",
            "WRITE_TIMEOUT",
            "REQUEST_TIMEOUT",
            "DEFAULT_TIMEOUT",
        )
    )
    + r")"
    r"|(?P<retry>"
    + _alt(
        (
            "maxRetries",
            "maxAttempts",
            "retryLimit",
            "maxBackoff",
            "MAX_RETRIES",
            "MAX_ATTEMPTS",
            "RETRY_LIMIT",
            "MAX_BACKOFF",
        )
    )
    + r")"
    r"|(?P<iteration>"
    + _alt(
        (
            "maxIterations",
            "maxPasses",
            "maxSteps",
            "maxDepth",
            "maxHops",
            "maxBatchSize",
            "batchSize",
            "MAX_ITERATIONS",
            "MAX_PASSES",
            "MAX_STEPS",
            "MAX_DEPTH",
            "MAX_HOPS",
            "MAX_BATCH_SIZE",
            "BATCH_SIZE",
        )
    )
    + r")"
    r"|(?P<interval>" + _alt(_interval_names(camel=True, upper=True)) + r")"
    r")[ \t]*(?<![=!<>])=(?!=)"
)


def _java_timeunit(shielded_arg: str) -> str | None:
    m = _JAVA_TIMEUNIT_ARG.match(_normalize_ws(shielded_arg))
    return f"TimeUnit.{m.group(1)}" if m else None


def _extract_java(raw: str, shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen_keys: set[tuple[int, str, str]] = set()
    call_spans: list[tuple[int, int]] = []

    def _emit(
        pos: int, kind: str, construct: str, raw_expr: str, sh_expr: str, explicit_unit: str | None = None
    ) -> None:
        classified = _classify_bound(raw_expr, sh_expr, "java", explicit_unit=explicit_unit)
        if classified is None:
            return
        literal, unit, symbolic = classified
        line = _line_of(starts, pos)
        key = (line, kind, literal)
        if key in seen_keys:
            return
        seen_keys.add(key)
        hits.append(
            (
                pos,
                {
                    "bound_kind": kind,
                    "construct": construct,
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )

    for m in _JAVA_CALLS.finditer(shielded):
        open_p = m.end() - 1
        args = _extract_call_args(shielded, raw, open_p)
        if not args:
            continue
        call_spans.append((m.start(), m.end()))
        if m.group("exec_pool"):
            _emit(m.start(), "pool", m.group("exec_pool"), args[0][0], args[0][1])
        elif m.group("tpe"):
            # new ThreadPoolExecutor(corePoolSize, maximumPoolSize, keepAliveTime, unit, workQueue, ...)
            if len(args) >= 2:
                _emit(m.start(), "pool", "ThreadPoolExecutor", args[1][0], args[1][1])
            if len(args) >= 4:
                unit = _java_timeunit(args[3][1])
                if unit:
                    _emit(m.start(), "timeout", "ThreadPoolExecutor.keepAlive", args[2][0], args[2][1], unit)
        elif m.group("pool_ctor"):
            _emit(m.start(), "pool", m.group("pool_ctor"), args[0][0], args[0][1])
        elif m.group("queue_ctor"):
            _emit(m.start(), "queue", m.group("queue_ctor"), args[0][0], args[0][1])
        elif m.group("thread_sleep"):
            _emit(m.start(), "timeout", "Thread.sleep", args[0][0], args[0][1])
        elif m.group("tu_sleep"):
            unit = f"TimeUnit.{m.group('tu_sleep')}"
            _emit(m.start(), "timeout", f"{unit}.sleep", args[0][0], args[0][1], unit)
        elif m.group("tu_timeout"):
            if len(args) >= 2:
                unit = _java_timeunit(args[1][1])
                if unit:
                    _emit(m.start(), "timeout", m.group("tu_timeout"), args[0][0], args[0][1], unit)
        elif m.group("tu_timeout3"):
            if len(args) >= 3:
                unit = _java_timeunit(args[2][1])
                if unit:
                    _emit(m.start(), "timeout", m.group("tu_timeout3"), args[1][0], args[1][1], unit)
        elif m.group("sched_interval"):
            # scheduleAtFixedRate(cmd, initialDelay, period, unit)
            if len(args) >= 4:
                unit = _java_timeunit(args[3][1])
                _emit(m.start(), "interval", m.group("sched_interval"), args[2][0], args[2][1], unit)
            elif len(args) >= 3:
                _emit(m.start(), "interval", m.group("sched_interval"), args[2][0], args[2][1])
        elif m.group("pool_setter"):
            _emit(m.start(), "pool", m.group("pool_setter"), args[0][0], args[0][1])
        elif m.group("queue_setter"):
            _emit(m.start(), "queue", m.group("queue_setter"), args[0][0], args[0][1])
        elif m.group("timeout_setter"):
            unit = _java_timeunit(args[1][1]) if len(args) >= 2 else None
            _emit(m.start(), "timeout", m.group("timeout_setter"), args[0][0], args[0][1], unit)
        elif m.group("retry_setter"):
            _emit(m.start(), "retry", m.group("retry_setter"), args[0][0], args[0][1])
        elif m.group("iter_setter"):
            _emit(m.start(), "iteration", m.group("iter_setter"), args[0][0], args[0][1])
        elif m.group("interval_setter"):
            unit = _java_timeunit(args[1][1]) if len(args) >= 2 else None
            _emit(m.start(), "interval", m.group("interval_setter"), args[0][0], args[0][1], unit)
        elif m.group("anno_timeout"):
            val_arg: tuple[str, str] | None = None
            unit = None
            for raw_a, sh_a in args:
                k, vr, vs = _split_kwarg(raw_a, sh_a)
                if k in (None, "value"):
                    val_arg = (vr, vs)
                elif k == "unit":
                    unit = _java_timeunit(vs)
            if val_arg:
                _emit(m.start(), "timeout", "@Timeout", val_arg[0], val_arg[1], unit)
        elif m.group("anno_scheduled"):
            for raw_a, sh_a in args:
                k, vr, vs = _split_kwarg(raw_a, sh_a)
                if k in ("fixedRate", "fixedDelay"):
                    _emit(m.start(), "interval", f"@Scheduled.{k}", vr, vs)
        elif m.group("anno_retry"):
            for raw_a, sh_a in args:
                k, vr, vs = _split_kwarg(raw_a, sh_a)
                if k in ("maxAttempts", "maxRetries"):
                    _emit(m.start(), "retry", f"@Retryable.{k}", vr, vs)

    for m in _JAVA_FIELDS.finditer(shielded):
        matched = _matched_kind(m)
        if matched is None:
            continue
        kind, construct = matched
        val_raw, val_sh = _extract_value_expr(shielded, raw, m.end())
        if _overlaps_call(m.end(), m.end() + len(val_raw) + 4, call_spans):
            continue
        _emit(m.start(), kind, construct, val_raw, val_sh)

    return hits


# ==============================================================================
# Python patterns
# ==============================================================================
_PY_CALLS = re.compile(
    r"\b(?:"
    r"(?P<executor>(?:ThreadPoolExecutor|ProcessPoolExecutor))[ \t]*\("
    r"|(?P<mp_pool>(?:multiprocessing\.Pool|ThreadPool))[ \t]*\("
    r"|(?P<sem>(?:(?:asyncio|threading|multiprocessing)\.)?(?:Bounded)?Semaphore)[ \t]*\("
    r"|(?P<queue>(?:(?:asyncio|queue|multiprocessing)\.)?(?:Lifo|Priority)?Queue)[ \t]*\("
    r"|(?P<deque>(?:collections\.)?deque)[ \t]*\("
    r"|(?P<sleep>(?:time|asyncio)\.sleep)[ \t]*\("
    r"|(?P<wait_for>asyncio\.wait_for)[ \t]*\("
    r"|(?P<async_timeout>asyncio\.timeout)[ \t]*\("
    r"|(?P<timer>threading\.Timer)[ \t]*\("
    r"|(?P<settimeout>(?:socket\.setdefaulttimeout|settimeout))[ \t]*\("
    r"|(?P<stop_attempt>stop_after_attempt)[ \t]*\("
    r"|(?P<retry_ctor>Retry)[ \t]*\("
    r"|(?P<periodic>PeriodicCallback)[ \t]*\("
    r")"
)

_PY_KWARGS_AND_ASSIGNS = re.compile(
    r"\b(?:"
    r"(?P<pool>"
    + _alt(
        (
            "max_workers",
            "pool_size",
            "max_pool_size",
            "max_overflow",
            "max_connections",
            "pool_maxsize",
            "max_concurrency",
            "MAX_WORKERS",
            "POOL_SIZE",
            "MAX_POOL_SIZE",
            "MAX_CONNECTIONS",
        )
    )
    + r")"
    r"|(?P<queue>" + _alt(("max_queue_size", "queue_size", "MAX_QUEUE_SIZE", "QUEUE_SIZE")) + r")"
    r"|(?P<timeout>"
    + _alt(
        (
            "timeout",
            "connect_timeout",
            "read_timeout",
            "write_timeout",
            "socket_timeout",
            "request_timeout",
            "pool_timeout",
            "lock_timeout",
            "idle_timeout",
            "shutdown_timeout",
            "TIMEOUT",
            "CONNECT_TIMEOUT",
            "READ_TIMEOUT",
            "REQUEST_TIMEOUT",
            "DEFAULT_TIMEOUT",
        )
    )
    + r")"
    r"|(?P<retry>"
    + _alt(
        (
            "max_retries",
            "max_attempts",
            "retry_count",
            "retry_limit",
            "max_backoff",
            "backoff_max",
            "MAX_RETRIES",
            "MAX_ATTEMPTS",
            "RETRY_LIMIT",
            "MAX_BACKOFF",
        )
    )
    + r")"
    r"|(?P<iteration>"
    + _alt(
        (
            "max_iterations",
            "max_iter",
            "max_passes",
            "max_steps",
            "max_depth",
            "max_hops",
            "max_batch_size",
            "batch_size",
            "MAX_ITERATIONS",
            "MAX_PASSES",
            "MAX_STEPS",
            "MAX_DEPTH",
            "MAX_HOPS",
            "MAX_BATCH_SIZE",
            "BATCH_SIZE",
        )
    )
    + r")"
    r"|(?P<interval>"
    + _alt(
        (
            # Whole names only (#12580): a prefix can turn a period into a step count, as in the
            # `target_update_interval=10000` of a training loop.
            "poll_interval",
            "heartbeat_interval",
            "refresh_interval",
            "tick_interval",
            "sync_interval",
            "check_interval",
            "flush_interval",
            "update_interval",
            "scan_interval",
            "ping_interval",
            "keepalive_interval",
            "POLL_INTERVAL",
            "HEARTBEAT_INTERVAL",
            "REFRESH_INTERVAL",
            "TICK_INTERVAL",
            "SYNC_INTERVAL",
            "CHECK_INTERVAL",
            "FLUSH_INTERVAL",
            "UPDATE_INTERVAL",
            "SCAN_INTERVAL",
            "PING_INTERVAL",
            "KEEPALIVE_INTERVAL",
        )
    )
    + r")"
    r")[ \t]*(?<![=!<>])=(?!=)"
)


def _extract_python(raw: str, shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen_keys: set[tuple[int, str, str]] = set()
    call_spans: list[tuple[int, int]] = []

    def _emit(pos: int, kind: str, construct: str, raw_expr: str, sh_expr: str) -> None:
        classified = _classify_bound(raw_expr, sh_expr, "python")
        if classified is None:
            return
        literal, unit, symbolic = classified
        line = _line_of(starts, pos)
        dedup = (line, kind, literal)
        if dedup in seen_keys:
            return
        seen_keys.add(dedup)
        hits.append(
            (
                pos,
                {
                    "bound_kind": kind,
                    "construct": construct,
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )

    for m in _PY_CALLS.finditer(shielded):
        open_p = m.end() - 1
        args = _extract_call_args(shielded, raw, open_p)
        if not args:
            continue
        call_spans.append((m.start(), m.end()))
        if m.group("executor"):
            cname = m.group("executor")
            for idx, (ra, sa) in enumerate(args):
                k, vr, vs = _split_kwarg(ra, sa)
                if k == "max_workers" or (k is None and idx == 0):
                    _emit(m.start(), "pool", cname, vr, vs)
                    break
        elif m.group("mp_pool"):
            cname = m.group("mp_pool")
            for idx, (ra, sa) in enumerate(args):
                k, vr, vs = _split_kwarg(ra, sa)
                if k == "processes" or (k is None and idx == 0):
                    _emit(m.start(), "pool", cname, vr, vs)
                    break
        elif m.group("sem"):
            cname = m.group("sem")
            for idx, (ra, sa) in enumerate(args):
                k, vr, vs = _split_kwarg(ra, sa)
                if k == "value" or (k is None and idx == 0):
                    _emit(m.start(), "pool", cname, vr, vs)
                    break
        elif m.group("queue"):
            cname = m.group("queue")
            for idx, (ra, sa) in enumerate(args):
                k, vr, vs = _split_kwarg(ra, sa)
                if k == "maxsize" or (k is None and idx == 0):
                    _emit(m.start(), "queue", cname, vr, vs)
                    break
        elif m.group("deque"):
            for idx, (ra, sa) in enumerate(args):
                k, vr, vs = _split_kwarg(ra, sa)
                if k == "maxlen" or (k is None and idx == 1):
                    _emit(m.start(), "queue", "deque", vr, vs)
                    break
        elif m.group("sleep"):
            _emit(m.start(), "timeout", m.group("sleep"), args[0][0], args[0][1])
        elif m.group("wait_for"):
            for idx, (ra, sa) in enumerate(args):
                k, vr, vs = _split_kwarg(ra, sa)
                if k == "timeout" or (k is None and idx == 1):
                    _emit(m.start(), "timeout", "asyncio.wait_for", vr, vs)
                    break
        elif m.group("async_timeout"):
            _emit(m.start(), "timeout", "asyncio.timeout", args[0][0], args[0][1])
        elif m.group("timer"):
            _emit(m.start(), "timeout", "threading.Timer", args[0][0], args[0][1])
        elif m.group("settimeout"):
            _emit(m.start(), "timeout", m.group("settimeout"), args[0][0], args[0][1])
        elif m.group("stop_attempt"):
            _emit(m.start(), "retry", "stop_after_attempt", args[0][0], args[0][1])
        elif m.group("retry_ctor"):
            for idx, (ra, sa) in enumerate(args):
                k, vr, vs = _split_kwarg(ra, sa)
                if k in ("total", "max_retries") or (k is None and idx == 0):
                    _emit(m.start(), "retry", "Retry", vr, vs)
                    break
        elif m.group("periodic") and len(args) >= 2:
            _emit(m.start(), "interval", "PeriodicCallback", args[1][0], args[1][1])

    for m in _PY_KWARGS_AND_ASSIGNS.finditer(shielded):
        matched = _matched_kind(m)
        if matched is None:
            continue
        kind, construct = matched
        val_raw, val_sh = _extract_value_expr(shielded, raw, m.end())
        if _overlaps_call(m.end(), m.end() + len(val_raw) + 4, call_spans):
            continue
        _emit(m.start(), kind, construct, val_raw, val_sh)

    return hits


# ==============================================================================
# JavaScript / TypeScript patterns
# ==============================================================================
_JS_CALLS = re.compile(
    r"\b(?:"
    r"(?P<set_timeout>setTimeout)[ \t]*\("
    r"|(?P<set_interval>setInterval)[ \t]*\("
    r"|(?P<abort_timeout>AbortSignal\.timeout)[ \t]*\("
    r"|(?P<p_limit>pLimit)[ \t]*\("
    r"|new[ \t]+(?P<sem>Semaphore)[ \t]*\("
    r")"
)

_JS_FIELDS = re.compile(
    r"\b(?:"
    r"(?P<pool>"
    + _alt(
        (
            "maxPoolSize",
            "poolSize",
            "maxWorkers",
            "maxConcurrency",
            "concurrency",
            "connectionLimit",
            "maxConnections",
            "maxSockets",
            "maxFreeSockets",
            "MAX_POOL_SIZE",
            "POOL_SIZE",
            "MAX_WORKERS",
            "MAX_CONCURRENCY",
        )
    )
    + r")"
    r"|(?P<queue>"
    + _alt(("maxQueueSize", "queueSize", "highWaterMark", "maxPending", "MAX_QUEUE_SIZE", "QUEUE_SIZE"))
    + r")"
    r"|(?P<timeout>"
    + _alt(
        (
            "timeout",
            "timeoutMs",
            "connectTimeout",
            "readTimeout",
            "writeTimeout",
            "requestTimeout",
            "idleTimeout",
            "socketTimeout",
            "connectionTimeoutMillis",
            "idleTimeoutMillis",
            "acquireTimeoutMillis",
            "TIMEOUT",
            "TIMEOUT_MS",
            "REQUEST_TIMEOUT",
            "CONNECT_TIMEOUT",
            "DEFAULT_TIMEOUT",
        )
    )
    + r")"
    r"|(?P<retry>"
    + _alt(
        (
            "maxRetries",
            "maxAttempts",
            "retries",
            "retryLimit",
            "maxBackoff",
            "maxRetryDelay",
            "MAX_RETRIES",
            "MAX_ATTEMPTS",
            "RETRY_LIMIT",
            "MAX_BACKOFF",
        )
    )
    + r")"
    r"|(?P<iteration>"
    + _alt(
        (
            "maxIterations",
            "maxPasses",
            "maxSteps",
            "maxDepth",
            "maxHops",
            "maxBatchSize",
            "batchSize",
            "MAX_ITERATIONS",
            "MAX_PASSES",
            "MAX_STEPS",
            "MAX_DEPTH",
            "MAX_HOPS",
            "MAX_BATCH_SIZE",
            "BATCH_SIZE",
        )
    )
    + r")"
    r"|(?P<interval>" + _alt(_interval_names(camel=True, upper=True, extra_names=("pollIntervalMs",))) + r")"
    r")[ \t]*(?::(?!=)|(?<![=!<>])=(?![=>]))"
)


def _extract_js(raw: str, shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen_keys: set[tuple[int, str, str]] = set()
    call_spans: list[tuple[int, int]] = []

    def _emit(pos: int, kind: str, construct: str, raw_expr: str, sh_expr: str) -> None:
        classified = _classify_bound(raw_expr, sh_expr, "javascript")
        if classified is None:
            return
        literal, unit, symbolic = classified
        line = _line_of(starts, pos)
        dedup = (line, kind, literal)
        if dedup in seen_keys:
            return
        seen_keys.add(dedup)
        hits.append(
            (
                pos,
                {
                    "bound_kind": kind,
                    "construct": construct,
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )

    for m in _JS_CALLS.finditer(shielded):
        open_p = m.end() - 1
        args = _extract_call_args(shielded, raw, open_p)
        if not args:
            continue
        call_spans.append((m.start(), m.end()))
        if m.group("set_timeout"):
            if len(args) >= 2:
                _emit(m.start(), "timeout", "setTimeout", args[1][0], args[1][1])
        elif m.group("set_interval"):
            if len(args) >= 2:
                _emit(m.start(), "interval", "setInterval", args[1][0], args[1][1])
        elif m.group("abort_timeout"):
            _emit(m.start(), "timeout", "AbortSignal.timeout", args[0][0], args[0][1])
        elif m.group("p_limit"):
            _emit(m.start(), "pool", "pLimit", args[0][0], args[0][1])
        elif m.group("sem"):
            _emit(m.start(), "pool", "Semaphore", args[0][0], args[0][1])

    for m in _JS_FIELDS.finditer(shielded):
        matched = _matched_kind(m)
        if matched is None:
            continue
        kind, construct = matched
        val_raw, val_sh = _extract_value_expr(shielded, raw, m.end())
        if _overlaps_call(m.end(), m.end() + len(val_raw) + 4, call_spans):
            continue
        _emit(m.start(), kind, construct, val_raw, val_sh)

    return hits


_CICS_TIMED_CMD = re.compile(
    r"(?i)\bEXEC[ \t]+CICS[ \t]+(?P<cmd>DELAY|START|POST|WAIT|WAITCICS|ENQ|CONVERSE|RECEIVE)\b"
)
_CICS_BOUND_OPT = re.compile(
    r"(?i)(?<![A-Z0-9-])(?:"
    r"(?:FOR|AFTER)[ \t]+(?P<unit>HOURS|MINUTES|SECONDS)[ \t]*\(([^()\r\n]{1,60})\)"
    r"|(?P<opt>INTERVAL|TIME|TIMEOUT)[ \t]*\(([^()\r\n]{1,60})\)"
    r")"
)
_COBOL_PERFORM_TIMES = re.compile(
    r"(?i)(?<![A-Z0-9-])PERFORM[ \t]+(?:[A-Z0-9][A-Z0-9-]{0,60}[ \t]+(?:(?:THRU|THROUGH)[ \t]+[A-Z0-9][A-Z0-9-]{0,60}[ \t]+)?)?"
    r"([A-Z0-9][A-Z0-9-]{0,40})[ \t]+TIMES(?![A-Z0-9-])"
)
_COBOL_NON_BOUND = frozenset(
    {"NO", "NONE", "SYSTEM", "DEFT", "NOLIMIT", "MAXIMUM", "UNLIMITED", "ZERO", "ZEROS", "ZEROES"}
)


def _classify_mainframe_val(
    val: str, explicit_unit: str | None = None, allow_system: bool = False
) -> tuple[str, str | None, bool] | None:
    s = _normalize_ws(val).strip("'\"")
    if not s or len(s) > _MAX_LITERAL_LEN:
        return None
    up = s.upper()
    if up == "SYSTEM" and allow_system:
        return (s, explicit_unit, True)
    if up in _COBOL_NON_BOUND or up in _NON_BOUND_TOKENS:
        return None
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[dD]?", s):
        return (s, explicit_unit, False)
    if _HAS_IDENT.search(s):
        return (s, explicit_unit, True)
    return None


def _extract_cics_commands(
    code: str, starts: list[int], seen: set[tuple[int, str, str]]
) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    for m in _CICS_TIMED_CMD.finditer(code):
        cmd = m.group("cmd").upper()
        end_pos = code.find("END-EXEC", m.end())
        if end_pos == -1:
            end_pos = code.find(";", m.end())
        if end_pos == -1 or end_pos - m.end() > 400:
            end_pos = min(len(code), m.end() + 400)
        body = code[m.end() : end_pos]
        for om in _CICS_BOUND_OPT.finditer(body):
            unit = om.group("unit")
            raw_val = om.group(2) if unit else om.group(4)
            opt = f"{cmd} {unit.upper()}" if unit else f"{cmd} {om.group('opt').upper()}"
            classified = _classify_mainframe_val(raw_val or "", explicit_unit=unit.upper() if unit else None)
            if classified is None:
                continue
            literal, u, symbolic = classified
            pos = m.start() + om.start()
            line = _line_of(starts, pos)
            key = (line, "timeout", literal)
            if key in seen:
                continue
            seen.add(key)
            hits.append(
                (
                    pos,
                    {
                        "bound_kind": "timeout",
                        "construct": f"EXEC CICS {opt}",
                        "literal": literal,
                        "unit": u,
                        "symbolic": symbolic,
                        "line": line,
                    },
                )
            )
    return hits


def _extract_cobol(raw: str, _shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    seen: set[tuple[int, str, str]] = set()
    hits = _extract_cics_commands(raw, starts, seen)
    for m in _COBOL_PERFORM_TIMES.finditer(raw):
        classified = _classify_mainframe_val(m.group(1))
        if classified is None:
            continue
        literal, unit, symbolic = classified
        line = _line_of(starts, m.start())
        key = (line, "iteration", literal)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            (
                m.start(),
                {
                    "bound_kind": "iteration",
                    "construct": "PERFORM TIMES",
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )
    return hits


_CSD_BOUNDS = re.compile(
    r"(?i)(?<![A-Z0-9-])(?:"
    r"(?P<pool>" + _alt(("MAXACTIVE", "THREADLIMIT", "TCBLIMIT", "STRINGS", "PROTECTNUM")) + r")"
    r"|(?P<queue>" + _alt(("PURGETHRESH", "BACKLOG", "TRIGGERLEVEL")) + r")"
    r"|(?P<timeout>" + _alt(("DTIMOUT", "RUNAWAY", "SOCKETCLOSE", "RESPWAIT", "EXPIRYINT", "RTIMOUT")) + r")"
    r")\(([^()\r\n]{1,40})\)"
)


def _extract_csd(raw: str, _shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen: set[tuple[int, str, str]] = set()
    for m in _CSD_BOUNDS.finditer(raw):
        matched = _matched_kind(m)
        if matched is None:
            continue
        kind, construct = matched
        val_text = m.group(len(m.groups()))
        allow_sys = construct.upper() == "RUNAWAY"
        classified = _classify_mainframe_val(val_text, allow_system=allow_sys)
        if classified is None:
            continue
        literal, unit, symbolic = classified
        line = _line_of(starts, m.start())
        key = (line, kind, literal)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            (
                m.start(),
                {
                    "bound_kind": kind,
                    "construct": construct.upper(),
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )
    return hits


_JCL_TIME = re.compile(
    r"(?i)(?<![A-Z0-9-])TIME=(?:\((\d{1,5})?(?:,(\d{1,5}))?\)|(\d{1,5}|&[A-Z0-9@#$]{1,20}))(?![A-Z0-9-])"
)
_JCL_OUTLIM = re.compile(r"(?i)(?<![A-Z0-9-])(OUTLIM|LINES)=(\d{1,9}|&[A-Z0-9@#$]{1,20})(?![A-Z0-9-])")


def _extract_jcl(raw: str, _shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen: set[tuple[int, str, str]] = set()
    for m in _JCL_TIME.finditer(raw):
        mins, secs, single = m.group(1), m.group(2), m.group(3)
        if single is not None:
            lit = single
            unit = "min"
            sym = single.startswith("&")
        elif mins is not None or secs is not None:
            lit = f"({mins or ''},{secs or ''})" if secs is not None else (mins or "")
            unit = "min,sec" if secs is not None else "min"
            sym = False
        else:
            continue
        line = _line_of(starts, m.start())
        key = (line, "timeout", lit)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            (
                m.start(),
                {
                    "bound_kind": "timeout",
                    "construct": "TIME",
                    "literal": lit,
                    "unit": unit,
                    "symbolic": sym,
                    "line": line,
                },
            )
        )
    for m in _JCL_OUTLIM.finditer(raw):
        construct = m.group(1).upper()
        val = m.group(2)
        line = _line_of(starts, m.start())
        key = (line, "iteration", val)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            (
                m.start(),
                {
                    "bound_kind": "iteration",
                    "construct": construct,
                    "literal": val,
                    "unit": None,
                    "symbolic": val.startswith("&"),
                    "line": line,
                },
            )
        )
    return hits


_PLI_DELAY = re.compile(r"(?i)\bDELAY[ \t]*\(([^()\r\n]{1,60})\)")


def _extract_pli(raw: str, shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    seen: set[tuple[int, str, str]] = set()
    hits = _extract_cics_commands(raw, starts, seen)
    for m in _PLI_DELAY.finditer(shielded):
        raw_val = raw[m.start(1) : m.end(1)]
        classified = _classify_mainframe_val(raw_val)
        if classified is None:
            continue
        literal, unit, symbolic = classified
        line = _line_of(starts, m.start())
        key = (line, "timeout", literal)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            (
                m.start(),
                {
                    "bound_kind": "timeout",
                    "construct": "DELAY",
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )
    return hits


_HLASM_SIT_BOUNDS = re.compile(
    r"(?i)(?<![A-Z0-9-])(?:"
    r"(?P<pool>" + _alt(("MXT", "AMXT", "MAXOPENTCBS", "MAXSSLTCBS", "MAXJVMTCBS", "MAXXPTCBS")) + r")"
    r"|(?P<timeout>" + _alt(("ICVR", "DTIMOUT", "BINTVL", "DINTVL", "TUINTVL", "MICVL")) + r")"
    r"|(?P<interval>" + _alt(("ICV", "ICVTSD")) + r")"
    r")=([A-Z0-9@#$&]{1,30})(?![A-Z0-9-])"
)


def _extract_hlasm(raw: str, _shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    seen: set[tuple[int, str, str]] = set()
    hits = _extract_cics_commands(raw, starts, seen)
    for m in _HLASM_SIT_BOUNDS.finditer(raw):
        matched = _matched_kind(m)
        if matched is None:
            continue
        kind, construct = matched
        val = m.group(len(m.groups()))
        classified = _classify_mainframe_val(val)
        if classified is None:
            continue
        literal, unit, symbolic = classified
        line = _line_of(starts, m.start())
        key = (line, kind, literal)
        if key in seen:
            continue
        seen.add(key)
        hits.append(
            (
                m.start(),
                {
                    "bound_kind": kind,
                    "construct": construct.upper(),
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )
    return hits


# AGC Assembly (Apollo Guidance Computer yaYUL):
#   - Core set / VAC pool sizes: NO.CORES DEC 6, COREINC DEC 12, LTHVACA DEC 44
#   - Iteration caps: SSP -> ITERCTR -> 20D (conic 20-pass cap, Lambert's 5)
#   - Hardware timer loads: CA/CAF <val> -> TS/XCH/ADS TIME3..TIME6
#   - Task and job delays (`delay`): CA/CAF <val> -> TC WAITLIST / TWIDDLE / DELAYJOB, TC FIXDELAY -> DEC <val>
_AGC_LABELED_CONST = re.compile(
    r"^(?:"
    r"(?P<pool>NO\.CORES|COREINC|LTHVACA|NUMGRPS|MAXJOBS|MAXTASKS)"
    r"|(?P<interval>DELAY\d{1,4}|T[3-6]WAIT\d{0,4}|\d{1,4}MRUPT|DELTATT\d?|ONESEK|DTMAX)"
    r"|(?P<iteration>MAXITER|MAXPASS|MAXTRY|ITERMAX|LAMBMAX)"
    r")[ \t]+(?:DEC|OCT|EQUALS|=)[ \t]+([+-]?[A-Z0-9._/]{1,24})",
    re.M,
)
_AGC_LOAD_LINE = re.compile(r"^[ \t]*(?:[A-Z0-9._-]+[ \t]+)?(?:CA|CAF|CS)[ \t]+([A-Z0-9._+-]{1,24})\b")
_AGC_TIMER_STORE = re.compile(r"^[ \t]*(?:[A-Z0-9._-]+[ \t]+)?(?:TS|XCH|ADS)[ \t]+(TIME[3-6])\b")
_AGC_SSP_LINE = re.compile(r"\bSSP\b")
# a label token; "contains ITER" is checked on the token (a `[A-Z0-9._]*ITER[A-Z0-9._]*` pattern backtracks quadratically)
_AGC_LABEL_TOKEN = re.compile(r"^[ \t]*([A-Z0-9._]+)")
_AGC_ARG_TOKEN = re.compile(r"^[ \t]*([+-]?\d+[dD]?|[A-Z][A-Z0-9._]{0,20})\b")


def _extract_agc(raw: str, _shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen: set[tuple[int, str, str]] = set()

    def _emit(pos: int, line_no: int, kind: str, construct: str, val: str, unit: str | None = None) -> None:
        classified = _classify_mainframe_val(val, explicit_unit=unit)
        if classified is None:
            return
        literal, u, symbolic = classified
        key = (line_no, kind, literal)
        if key in seen:
            return
        seen.add(key)
        hits.append(
            (
                pos,
                {
                    "bound_kind": kind,
                    "construct": construct,
                    "literal": literal,
                    "unit": u,
                    "symbolic": symbolic,
                    "line": line_no,
                },
            )
        )

    for m in _AGC_LABELED_CONST.finditer(raw):
        matched = _matched_kind(m)
        if matched is None:
            continue
        kind, construct = matched
        val = m.group(len(m.groups()))
        _emit(m.start(), _line_of(starts, m.start()), kind, construct, val)

    lines = raw.split("\n")
    num_lines = len(lines)
    for idx, line in enumerate(lines):
        # Strip inline `#` remarks before structural matching
        code_line = line.split("#", 1)[0]
        if not code_line.strip():
            continue
        # 1) Interpretive SSP -> ITERCTR -> <cap> (e.g. Conic 20D)
        if _AGC_SSP_LINE.search(code_line) and idx + 2 < num_lines:
            l1 = lines[idx + 1].split("#", 1)[0]
            l2 = lines[idx + 2].split("#", 1)[0]
            im = _AGC_LABEL_TOKEN.match(l1)
            label = im.group(1).rstrip(".") if im else ""  # a trailing "." is not part of the label (it was a \b stop)
            vm = _AGC_ARG_TOKEN.match(l2)
            if "ITER" in label and vm:
                _emit(starts[idx], idx + 1, "iteration", f"SSP {label}", vm.group(1))
        # 2) CA/CAF <val> followed by TS TIME3..TIME6
        lm = _AGC_LOAD_LINE.match(code_line)
        if lm and idx + 1 < num_lines:
            nxt = lines[idx + 1].split("#", 1)[0]
            tm = _AGC_TIMER_STORE.match(nxt)
            if tm:
                _emit(starts[idx + 1], idx + 2, "interval", tm.group(1), lm.group(1))

    # 3) How long a task or job is put off. Not a timeout: nothing is given up when it runs out.
    for request in agc_executive.executive_requests(raw):
        length = request.words[0] if request.routine == "FIXDELAY" and request.words else request.loaded
        if length and (request.routine in agc_executive.TIMED_TASKS or request.routine in agc_executive.CALLER_DELAYS):
            _emit(starts[request.line - 1], request.line, "delay", request.routine, length)

    return hits


# ==============================================================================
# C / C++ patterns
# ==============================================================================
_CCPP_CALLS = re.compile(
    r"\b(?:"
    r"(?P<sem_init>sem_init)[ \t]*\("
    r"|(?P<sem_open>sem_open)[ \t]*\("
    r"|(?P<create_sem>CreateSemaphore[AW]?)[ \t]*\("
    r"|(?P<barrier>pthread_barrier_init)[ \t]*\("
    r"|(?P<omp_threads>omp_set_num_threads)[ \t]*\("
    r"|(?P<listen>listen)[ \t]*\("
    r"|(?P<sleep>(?:std::this_thread::sleep_for|usleep|sleep|Sleep|alarm))[ \t]*\("
    r"|(?P<wait_for>wait_for)[ \t]*\("
    r"|(?P<epoll>epoll_wait)[ \t]*\("
    r"|(?P<poll>poll)[ \t]*\("
    r"|(?P<wfso>WaitForSingleObject)[ \t]*\("
    r"|(?P<wfmo>WaitForMultipleObjects)[ \t]*\("
    r"|(?P<curl_opt>curl_easy_setopt)[ \t]*\("
    r"|(?P<set_timer>SetTimer)[ \t]*\("
    r")"
)
_CCPP_CURL_TIMEOUTS = frozenset(
    {"CURLOPT_TIMEOUT", "CURLOPT_TIMEOUT_MS", "CURLOPT_CONNECTTIMEOUT", "CURLOPT_CONNECTTIMEOUT_MS"}
)
_CCPP_DEFINES = re.compile(
    r"^[ \t]*#[ \t]*define[ \t]+(?:"
    r"(?P<pool>"
    + _alt(("MAX_THREADS", "MAX_WORKERS", "POOL_SIZE", "MAX_POOL_SIZE", "MAX_CONNS", "MAX_CLIENTS", "THREAD_POOL_SIZE"))
    + r")"
    r"|(?P<queue>" + _alt(("MAX_QUEUE_SIZE", "QUEUE_SIZE", "RING_SIZE", "BACKLOG", "MAX_PENDING")) + r")"
    r"|(?P<timeout>"
    + _alt(("TIMEOUT", "TIMEOUT_MS", "CONNECT_TIMEOUT", "READ_TIMEOUT", "WRITE_TIMEOUT", "DEFAULT_TIMEOUT"))
    + r")"
    r"|(?P<retry>" + _alt(("MAX_RETRIES", "MAX_ATTEMPTS", "RETRY_LIMIT", "MAX_BACKOFF")) + r")"
    r"|(?P<iteration>"
    + _alt(("MAX_ITERATIONS", "MAX_PASSES", "MAX_STEPS", "MAX_DEPTH", "MAX_BATCH_SIZE", "BATCH_SIZE"))
    + r")"
    r"|(?P<interval>" + _alt(_interval_names(upper=True)) + r")"
    r")[ \t]+",
    re.M,
)
_CCPP_ASSIGNS = re.compile(
    r"\b(?:"
    r"(?P<pool>"
    + _alt(
        (
            "max_threads",
            "max_workers",
            "pool_size",
            "max_pool_size",
            "max_connections",
            "num_threads",
            "maxThreads",
            "poolSize",
        )
    )
    + r")"
    r"|(?P<queue>" + _alt(("max_queue_size", "queue_size", "mq_maxmsg", "maxQueueSize", "backlog")) + r")"
    r"|(?P<timeout>"
    + _alt(("timeout", "timeout_ms", "connect_timeout", "read_timeout", "write_timeout", "timeoutMs", "connectTimeout"))
    + r")"
    r"|(?P<retry>"
    + _alt(("max_retries", "max_attempts", "retry_limit", "max_backoff", "maxRetries", "maxAttempts"))
    + r")"
    r"|(?P<iteration>"
    + _alt(("max_iterations", "max_passes", "max_depth", "max_batch_size", "batch_size", "maxIterations", "maxDepth"))
    + r")"
    r"|(?P<interval>" + _alt(_interval_names(snake=True, camel=True, upper=True)) + r")"
    r")[ \t]*(?<![=!<>])=(?!=)"
)


def _extract_c_cpp(raw: str, shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen_keys: set[tuple[int, str, str]] = set()
    call_spans: list[tuple[int, int]] = []

    def _emit(pos: int, kind: str, construct: str, raw_expr: str, sh_expr: str) -> None:
        classified = _classify_bound(raw_expr, sh_expr, "c_cpp")
        if classified is None:
            return
        literal, unit, symbolic = classified
        line = _line_of(starts, pos)
        key = (line, kind, literal)
        if key in seen_keys:
            return
        seen_keys.add(key)
        hits.append(
            (
                pos,
                {
                    "bound_kind": kind,
                    "construct": construct,
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )

    for m in _CCPP_CALLS.finditer(shielded):
        open_p = m.end() - 1
        args = _extract_call_args(shielded, raw, open_p)
        if not args:
            continue
        call_spans.append((m.start(), m.end()))
        if m.group("sem_init") and len(args) >= 3:
            _emit(m.start(), "pool", "sem_init", args[2][0], args[2][1])
        elif m.group("sem_open") and len(args) >= 4:
            _emit(m.start(), "pool", "sem_open", args[3][0], args[3][1])
        elif m.group("create_sem") and len(args) >= 3:
            _emit(m.start(), "pool", m.group("create_sem"), args[2][0], args[2][1])
        elif m.group("barrier") and len(args) >= 3:
            _emit(m.start(), "pool", "pthread_barrier_init", args[2][0], args[2][1])
        elif m.group("omp_threads"):
            _emit(m.start(), "pool", "omp_set_num_threads", args[0][0], args[0][1])
        elif m.group("listen") and len(args) >= 2:
            _emit(m.start(), "queue", "listen", args[1][0], args[1][1])
        elif m.group("sleep"):
            _emit(m.start(), "timeout", m.group("sleep"), args[0][0], args[0][1])
        elif m.group("wait_for"):
            arg_idx = 1 if len(args) >= 2 else 0
            _emit(m.start(), "timeout", "wait_for", args[arg_idx][0], args[arg_idx][1])
        elif m.group("epoll") and len(args) >= 4:
            _emit(m.start(), "iteration", "epoll_wait.maxevents", args[2][0], args[2][1])
            _emit(m.start(), "timeout", "epoll_wait", args[3][0], args[3][1])
        elif m.group("poll") and len(args) >= 3:
            _emit(m.start(), "timeout", "poll", args[2][0], args[2][1])
        elif m.group("wfso") and len(args) >= 2:
            _emit(m.start(), "timeout", "WaitForSingleObject", args[1][0], args[1][1])
        elif m.group("wfmo") and len(args) >= 4:
            _emit(m.start(), "timeout", "WaitForMultipleObjects", args[3][0], args[3][1])
        elif m.group("curl_opt") and len(args) >= 3:
            opt = _normalize_ws(args[1][1])
            if opt in _CCPP_CURL_TIMEOUTS:
                _emit(m.start(), "timeout", opt, args[2][0], args[2][1])
        elif m.group("set_timer") and len(args) >= 3:
            _emit(m.start(), "interval", "SetTimer", args[2][0], args[2][1])

    for pat in (_CCPP_DEFINES, _CCPP_ASSIGNS):
        for m in pat.finditer(shielded):
            matched = _matched_kind(m)
            if matched is None:
                continue
            kind, construct = matched
            val_raw, val_sh = _extract_value_expr(shielded, raw, m.end())
            if _overlaps_call(m.end(), m.end() + len(val_raw) + 4, call_spans):
                continue
            _emit(m.start(), kind, construct, val_raw, val_sh)

    return hits


# ==============================================================================
# C# patterns
# ==============================================================================
_CS_CALLS = re.compile(
    r"(?:"
    r"\bnew[ \t]+(?P<sem>SemaphoreSlim|Semaphore)[ \t]*\("
    r"|\b(?P<tp_set>ThreadPool\.Set(?:Max|Min)Threads)[ \t]*\("
    r"|\b(?P<chan_bounded>Channel\.CreateBounded)" + _JAVA_GENERIC_OPT + r"[ \t]*\("
    r"|\bnew[ \t]+(?P<chan_opts>BoundedChannelOptions|BlockingCollection)" + _JAVA_GENERIC_OPT + r"[ \t]*\("
    r"|\b(?P<delay>Task\.Delay|Thread\.Sleep)[ \t]*\("
    r"|\bnew[ \t]+(?P<cts>CancellationTokenSource)[ \t]*\("
    r"|\.(?P<cancel_after>CancelAfter|WaitAsync|WaitOne)[ \t]*\("
    r"|\.(?P<polly_retry>WaitAndRetryAsync|WaitAndRetry|RetryAsync|Retry)[ \t]*\("
    r"|\bnew[ \t]+(?P<periodic>PeriodicTimer)[ \t]*\("
    r"|\bnew[ \t]+(?P<timer>Timer)[ \t]*\("
    r")"
)
_CS_FIELDS = re.compile(
    r"\b(?:"
    r"(?P<pool>"
    + _alt(
        ("MaxDegreeOfParallelism", "MaxPoolSize", "PoolSize", "MaxConcurrency", "MaxConnectionsPerServer", "MaxWorkers")
    )
    + r")"
    r"|(?P<queue>" + _alt(("MaxQueueSize", "QueueCapacity", "Backlog")) + r")"
    r"|(?P<timeout>"
    + _alt(
        (
            "Timeout",
            "ConnectTimeout",
            "CommandTimeout",
            "ReadTimeout",
            "WriteTimeout",
            "IdleTimeout",
            "KeepAliveTimeout",
        )
    )
    + r")"
    r"|(?P<retry>" + _alt(("MaxRetries", "MaxRetryAttempts", "MaxAttempts", "RetryCount", "MaxBackoff")) + r")"
    r"|(?P<iteration>"
    + _alt(("MaxIterations", "MaxPasses", "MaxDepth", "MaxSteps", "MaxBatchSize", "BatchSize"))
    + r")"
    r"|(?P<interval>" + _alt(_interval_names(pascal=True)) + r")"
    r")[ \t]*(?<![=!<>])=(?![=>])"
)


def _extract_csharp(raw: str, shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen_keys: set[tuple[int, str, str]] = set()
    call_spans: list[tuple[int, int]] = []

    def _emit(pos: int, kind: str, construct: str, raw_expr: str, sh_expr: str) -> None:
        classified = _classify_bound(raw_expr, sh_expr, "csharp")
        if classified is None:
            return
        literal, unit, symbolic = classified
        line = _line_of(starts, pos)
        key = (line, kind, literal)
        if key in seen_keys:
            return
        seen_keys.add(key)
        hits.append(
            (
                pos,
                {
                    "bound_kind": kind,
                    "construct": construct,
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )

    for m in _CS_CALLS.finditer(shielded):
        open_p = m.end() - 1
        args = _extract_call_args(shielded, raw, open_p)
        if not args:
            continue
        call_spans.append((m.start(), m.end()))
        if m.group("sem"):
            idx = 1 if len(args) >= 2 else 0
            _emit(m.start(), "pool", m.group("sem"), args[idx][0], args[idx][1])
        elif m.group("tp_set"):
            _emit(m.start(), "pool", m.group("tp_set"), args[0][0], args[0][1])
        elif m.group("chan_bounded"):
            _emit(m.start(), "queue", "Channel.CreateBounded", args[0][0], args[0][1])
        elif m.group("chan_opts"):
            _emit(m.start(), "queue", m.group("chan_opts"), args[0][0], args[0][1])
        elif m.group("delay"):
            _emit(m.start(), "timeout", m.group("delay"), args[0][0], args[0][1])
        elif m.group("cts"):
            _emit(m.start(), "timeout", "CancellationTokenSource", args[0][0], args[0][1])
        elif m.group("cancel_after"):
            _emit(m.start(), "timeout", m.group("cancel_after"), args[0][0], args[0][1])
        elif m.group("polly_retry"):
            _emit(m.start(), "retry", m.group("polly_retry"), args[0][0], args[0][1])
        elif m.group("periodic"):
            _emit(m.start(), "interval", "PeriodicTimer", args[0][0], args[0][1])
        elif m.group("timer") and len(args) >= 4:
            _emit(m.start(), "interval", "Timer", args[3][0], args[3][1])

    for m in _CS_FIELDS.finditer(shielded):
        matched = _matched_kind(m)
        if matched is None:
            continue
        kind, construct = matched
        val_raw, val_sh = _extract_value_expr(shielded, raw, m.end())
        if _overlaps_call(m.end(), m.end() + len(val_raw) + 4, call_spans):
            continue
        _emit(m.start(), kind, construct, val_raw, val_sh)

    return hits


# ==============================================================================
# Rust patterns
# ==============================================================================
_RS_CALLS = re.compile(
    r"(?:"
    r"\b(?P<sem>Semaphore::new)[ \t]*\("
    r"|\.(?P<pool_meth>worker_threads|max_blocking_threads|max_connections|min_connections|num_threads|concurrency_limit)[ \t]*\("
    r"|\b(?P<chan>(?:mpsc::(?:sync_)?channel|broadcast::channel|bounded))[ \t]*\("
    r"|\b(?P<timeout_fn>(?:(?:tokio::)?time::(?:timeout|sleep)|thread::sleep))[ \t]*\("
    r"|\.(?P<timeout_meth>timeout|connect_timeout|read_timeout|write_timeout|acquire_timeout|idle_timeout)[ \t]*\("
    r"|\b(?P<interval_fn>(?:tokio::)?time::interval)[ \t]*\("
    r")"
)
_RS_FIELDS = re.compile(
    r"\b(?:"
    r"(?P<pool>"
    + _alt(
        ("max_workers", "pool_size", "max_pool_size", "max_connections", "MAX_WORKERS", "POOL_SIZE", "MAX_CONNECTIONS")
    )
    + r")"
    r"|(?P<queue>" + _alt(("max_queue_size", "queue_size", "MAX_QUEUE_SIZE", "QUEUE_SIZE")) + r")"
    r"|(?P<timeout>"
    + _alt(
        ("timeout", "connect_timeout", "read_timeout", "write_timeout", "TIMEOUT", "CONNECT_TIMEOUT", "READ_TIMEOUT")
    )
    + r")"
    r"|(?P<retry>"
    + _alt(("max_retries", "max_attempts", "retry_limit", "max_backoff", "MAX_RETRIES", "MAX_ATTEMPTS", "RETRY_LIMIT"))
    + r")"
    r"|(?P<iteration>"
    + _alt(
        (
            "max_iterations",
            "max_passes",
            "max_depth",
            "max_steps",
            "max_batch_size",
            "batch_size",
            "MAX_ITERATIONS",
            "MAX_DEPTH",
            "MAX_BATCH_SIZE",
        )
    )
    + r")"
    r"|(?P<interval>" + _alt(_interval_names(snake=True, upper=True)) + r")"
    r")[ \t]*(?::(?![:=])|(?<![=!<>])=(?![=>]))"
)


def _extract_rust(raw: str, shielded: str, starts: list[int]) -> list[tuple[int, dict[str, Any]]]:
    hits: list[tuple[int, dict[str, Any]]] = []
    seen_keys: set[tuple[int, str, str]] = set()
    call_spans: list[tuple[int, int]] = []

    def _emit(pos: int, kind: str, construct: str, raw_expr: str, sh_expr: str) -> None:
        classified = _classify_bound(raw_expr, sh_expr, "rust")
        if classified is None:
            return
        literal, unit, symbolic = classified
        line = _line_of(starts, pos)
        key = (line, kind, literal)
        if key in seen_keys:
            return
        seen_keys.add(key)
        hits.append(
            (
                pos,
                {
                    "bound_kind": kind,
                    "construct": construct,
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": line,
                },
            )
        )

    for m in _RS_CALLS.finditer(shielded):
        open_p = m.end() - 1
        args = _extract_call_args(shielded, raw, open_p)
        if not args:
            continue
        call_spans.append((m.start(), m.end()))
        if m.group("sem"):
            _emit(m.start(), "pool", "Semaphore::new", args[0][0], args[0][1])
        elif m.group("pool_meth"):
            _emit(m.start(), "pool", m.group("pool_meth"), args[0][0], args[0][1])
        elif m.group("chan"):
            _emit(m.start(), "queue", m.group("chan"), args[0][0], args[0][1])
        elif m.group("timeout_fn"):
            _emit(m.start(), "timeout", m.group("timeout_fn"), args[0][0], args[0][1])
        elif m.group("timeout_meth"):
            _emit(m.start(), "timeout", m.group("timeout_meth"), args[0][0], args[0][1])
        elif m.group("interval_fn"):
            _emit(m.start(), "interval", m.group("interval_fn"), args[0][0], args[0][1])

    for m in _RS_FIELDS.finditer(shielded):
        matched = _matched_kind(m)
        if matched is None:
            continue
        kind, construct = matched
        val_raw, val_sh = _extract_value_expr(shielded, raw, m.end())
        if _overlaps_call(m.end(), m.end() + len(val_raw) + 4, call_spans):
            continue
        _emit(m.start(), kind, construct, val_raw, val_sh)

    return hits


_EXTRACTORS = {
    "go": _extract_go,
    "java": _extract_java,
    "kotlin": _extract_kotlin,
    "python": _extract_python,
    "javascript": _extract_js,
    "c_cpp": _extract_c_cpp,
    "csharp": _extract_csharp,
    "rust": _extract_rust,
    "cobol": _extract_cobol,
    "csd": _extract_csd,
    "jcl": _extract_jcl,
    "pli": _extract_pli,
    "hlasm": _extract_hlasm,
    "agc_assembly": _extract_agc,
}


# #12430: an OS timer that interrupts the program, and which argument holds the time. `alarm(0)` disarms.
_OS_TIMERS: dict[str, re.Pattern[str]] = {
    "python": re.compile(r"\bsignal\.(?P<name>alarm|setitimer)[ \t]*\("),
    "c_cpp": re.compile(r"\b(?P<name>setitimer|timer_settime|ualarm)[ \t]*\("),
}
_OS_TIMER_ARG = {"alarm": 0, "ualarm": 0, "setitimer": 1, "timer_settime": 2}
_DISARMED = re.compile(r"^0(?:\.0*)?$")


def _extract_self_enforced(
    raw: str, shielded: str, starts: list[int], dialect: str
) -> list[tuple[int, dict[str, Any]]]:
    """#12430: the limits a program enforces itself, with its own clock or an OS timer, as `timeout` bounds."""
    found: list[tuple[int, str, str, str]] = []
    timer = _OS_TIMERS.get(dialect)
    for m in timer.finditer(shielded) if timer else ():
        args = _extract_call_args(shielded, raw, m.end() - 1)
        idx = _OS_TIMER_ARG[m.group("name")]
        if len(args) > idx and not _DISARMED.match(args[idx][1].strip()):
            prefix = "signal." if dialect == "python" else ""
            found.append((m.start(), prefix + m.group("name"), *args[idx]))
    found.extend(
        (lim.pos, lim.clock, raw[lim.start : lim.end], shielded[lim.start : lim.end])
        for lim in find_clock_limits(shielded, dialect)
    )
    hits: list[tuple[int, dict[str, Any]]] = []
    for pos, construct, raw_expr, sh_expr in found:
        classified = _classify_bound(raw_expr, sh_expr, dialect)
        if classified is None:
            continue
        literal, unit, symbolic = classified
        hits.append(
            (
                pos,
                {
                    "bound_kind": "timeout",
                    "construct": construct,
                    "literal": literal,
                    "unit": unit,
                    "symbolic": symbolic,
                    "line": _line_of(starts, pos),
                },
            )
        )
    return hits


# What a zero time limit means, by API (#12432). A construct in neither table keeps its row: for `poll`, `epoll_wait`,
# `settimeout`, `WaitForSingleObject` or a Python `timeout=0` argument zero means "return at once", which is a limit.
_ZERO_IS_NO_WAIT: frozenset[str] = frozenset(
    {
        "alarm", "usleep", "sleep", "Sleep", "nanosleep", "std::this_thread::sleep_for",  # disarm, or give up the turn
        "time.sleep", "asyncio.sleep", "time.Sleep", "Thread.sleep", "thread::sleep", "tokio::time::sleep",
        "Task.Delay", "Thread.Sleep", "delay",
    }
)  # fmt: skip
_ZERO_IS_UNLIMITED: frozenset[str] = frozenset(
    {"CURLOPT_TIMEOUT", "CURLOPT_TIMEOUT_MS", "setSoTimeout", "setConnectTimeout", "setReadTimeout"}
)
# A zero `Timeout` field is "no timeout" in these languages' own clients: Go http.Client, OkHttp, axios, Node sockets.
_ZERO_FIELD_IS_UNLIMITED: frozenset[str] = frozenset({"go", "java", "kotlin", "javascript"})
_NUMBERS_RE = re.compile(r"(?<![\w.])\d[\d_]{0,20}(?:\.\d{1,20})?")
_TIME_FIELD_RE = re.compile(r"time_?out", re.IGNORECASE)
_PY_PLAIN_ASSIGN_RE = re.compile(r"^[ \t]{0,200}[\w.]{1,120}[ \t]{0,8}(?::[^=\n]{1,80})?=(?!=)")


def _time_limit_kind(row: dict[str, Any], dialect: str, line_text: str) -> str | None:
    """The kind a `timeout` row should have once its sentinels are read, or None when it limits nothing."""
    if row["symbolic"]:
        return "timeout"
    literal, construct = str(row["literal"]), str(row["construct"])
    if re.match(r"-[ \t]{0,4}\d", literal) or re.search(r"\([ \t]{0,4}-[ \t]{0,4}\d", literal):
        return UNLIMITED
    if any(float(n.replace("_", "")) for n in _NUMBERS_RE.findall(literal)) or not re.search(r"\b0", literal):
        return "timeout"
    if re.search(r"\b0[xXbBoO][0-9a-fA-F_]{0,20}[1-9a-fA-F]", literal):
        return "timeout"
    if construct in _ZERO_IS_NO_WAIT:
        return None
    if construct in _ZERO_IS_UNLIMITED:
        return UNLIMITED
    if _TIME_FIELD_RE.search(construct) and construct not in ("settimeout", "setTimeout"):
        if dialect in _ZERO_FIELD_IS_UNLIMITED:
            return UNLIMITED
        # C, C++, C#, Rust and a plain Python assignment: a value not set yet, so neither a limit nor its absence.
        if dialect != "python" or _PY_PLAIN_ASSIGN_RE.match(line_text):
            return None
    return "timeout"


def _read_sentinels(rows: list[dict[str, Any]], dialect: str, code: str) -> list[dict[str, Any]]:
    """Drop or rename the `timeout` rows whose literal says there is no limit (#12432)."""
    if not any(r["bound_kind"] == "timeout" and not r["symbolic"] for r in rows):
        return rows
    lines = code.split("\n")
    out: list[dict[str, Any]] = []
    for row in rows:
        if row["bound_kind"] == "timeout":
            text = lines[row["line"] - 1] if 0 < row["line"] <= len(lines) else ""
            kind = _time_limit_kind(row, dialect, text)
            if kind is None:
                continue
            row["bound_kind"] = kind
        out.append(row)
    return out


_SENTINEL_DIALECTS = frozenset({"go", "java", "kotlin", "python", "javascript", "c_cpp", "csharp", "rust"})
_SHIELDED_DIALECTS = frozenset({"go", "java", "kotlin", "python", "javascript", "c_cpp", "csharp", "rust", "pli"})


def extract_scarcity_bounds(dialect: str, code_stream: str) -> list[dict[str, Any]]:
    """Extract scarcity bounds for `dialect`.

    Returns a flat list of dicts in source order:
      `{bound_kind, construct, literal, unit, symbolic, line}`
    """
    extractor = _EXTRACTORS.get(dialect)
    if extractor is None or not code_stream:
        return []
    shielded = _shield_strings_and_comments(code_stream, dialect) if dialect in _SHIELDED_DIALECTS else code_stream
    starts = _line_starts(code_stream)
    hits = extractor(code_stream, shielded, starts)
    seen = {(item["line"], item["bound_kind"], item["literal"]) for _, item in hits}
    for pos, item in _extract_self_enforced(code_stream, shielded, starts, dialect):
        key = (item["line"], item["bound_kind"], item["literal"])
        if key not in seen:
            seen.add(key)
            hits.append((pos, item))
    hits.sort(key=lambda pair: pair[0])
    rows = [item for _, item in hits]
    return _read_sentinels(rows, dialect, code_stream) if dialect in _SENTINEL_DIALECTS else rows
