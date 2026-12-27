# ==============================================================================
# GitGalaxy Core: Scarcity Bounds Fact Channel (#11519)
#
# PURPOSE:
# Extracts the numeric (or symbolic) bounds syntactically attached to temporal
# and concurrent resource constructs:
#   - pool      thread/worker/connection pool size, Semaphore(8), maxPoolSize
#   - queue     buffered channel capacity make(chan T, 64), BlockingQueue(100)
#   - timeout   setTimeout(fn, 300), WithTimeout(ctx, 5*time.Second), timeout=30
#   - retry     retry/attempt caps, backoff ceilings, max_retries=3
#   - iteration loop/pass caps, maxIterations, batch sizes with a cutoff
#   - interval  ticker/cron/poll periods, setInterval(fn, 1000), NewTicker(...)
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

SUPPORTED_DIALECTS: frozenset[str] = frozenset({"go", "java", "python", "javascript"})

BOUND_KINDS: tuple[str, ...] = ("pool", "queue", "timeout", "retry", "iteration", "interval")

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


_JAVA_TIMEUNITS = _alt(("NANOSECONDS", "MICROSECONDS", "MILLISECONDS", "SECONDS", "MINUTES", "HOURS", "DAYS"))
_JAVA_DUR_UNITS = _alt(("Nanos", "Millis", "Seconds", "Minutes", "Hours", "Days"))
_JAVA_TO_UNITS = _alt(("Nanos", "Micros", "Millis", "Seconds", "Minutes", "Hours", "Days"))

# Java `Duration.of<Unit>(<expr>)` and `TimeUnit.<UNIT>`.
_JAVA_DURATION_OF = re.compile(r"^Duration\.of(" + _JAVA_DUR_UNITS + r")[ \t]*\(([^()]{1,80})\)$")
_JAVA_TIMEUNIT_TO = re.compile(
    r"^TimeUnit\.(" + _JAVA_TIMEUNITS + r")\.to(" + _JAVA_TO_UNITS + r")[ \t]*\(([^()]{1,80})\)$"
)
_JAVA_TIMEUNIT_ARG = re.compile(r"^TimeUnit\.(" + _JAVA_TIMEUNITS + r")$")

# Python `timedelta(seconds=30)` / `datetime.timedelta(milliseconds=500)`.
_PY_TIMEDELTA = re.compile(
    r"^(?:datetime\.)?timedelta[ \t]*\([ \t]*"
    r"(microseconds|milliseconds|seconds|minutes|hours|days|weeks)[ \t]*=([^,()]{1,80})\)$"
)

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
            ((is_python and ch in ('"', "'")) or (is_java and ch == '"'))
            and i + 2 < n
            and code[i + 1] == ch
            and code[i + 2] == ch
        ):
            q = ch
            out[i] = out[i + 1] = out[i + 2] = " "
            i += 3
            while i < n:
                if code[i] == "\\" and i + 1 < n:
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

    if dialect == "python":
        td_m = _PY_TIMEDELTA.match(raw_clean)
        if td_m:
            unit = td_m.group(1)
            inner = td_m.group(2).strip()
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
    for kind in BOUND_KINDS:
        val = m.group(kind)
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
    r"|(?P<interval>"
    + _alt(
        (
            "PollInterval",
            "TickInterval",
            "RefreshInterval",
            "HeartbeatInterval",
            "SyncInterval",
            "CheckInterval",
            "FlushInterval",
            "ScrapeInterval",
            "pollInterval",
            "tickInterval",
            "refreshInterval",
            "heartbeatInterval",
        )
    )
    + r")"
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
    r"|(?P<interval>"
    + _alt(
        ("pollInterval", "heartbeatInterval", "refreshInterval", "tickInterval", "POLL_INTERVAL", "HEARTBEAT_INTERVAL")
    )
    + r")"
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
            "poll_interval",
            "heartbeat_interval",
            "refresh_interval",
            "tick_interval",
            "sync_interval",
            "check_interval",
            "flush_interval",
            "POLL_INTERVAL",
            "HEARTBEAT_INTERVAL",
            "REFRESH_INTERVAL",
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
    r"|(?P<interval>"
    + _alt(
        (
            "pollInterval",
            "pollIntervalMs",
            "heartbeatInterval",
            "refreshInterval",
            "tickInterval",
            "syncInterval",
            "checkInterval",
            "flushInterval",
            "POLL_INTERVAL",
            "HEARTBEAT_INTERVAL",
            "REFRESH_INTERVAL",
        )
    )
    + r")"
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


_EXTRACTORS = {
    "go": _extract_go,
    "java": _extract_java,
    "python": _extract_python,
    "javascript": _extract_js,
}


def extract_scarcity_bounds(dialect: str, code_stream: str) -> list[dict[str, Any]]:
    """Extract scarcity bounds for `dialect` (`go`, `java`, `python`, `javascript`).

    Returns a flat list of dicts in source order:
      `{bound_kind, construct, literal, unit, symbolic, line}`
    """
    extractor = _EXTRACTORS.get(dialect)
    if extractor is None or not code_stream:
        return []
    shielded = _shield_strings_and_comments(code_stream, dialect)
    starts = _line_starts(code_stream)
    hits = extractor(code_stream, shielded, starts)
    hits.sort(key=lambda pair: pair[0])
    return [item for _, item in hits]
