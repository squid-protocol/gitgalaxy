# ==============================================================================
# GitGalaxy Core: Time Limits Enforced by Reading a Clock (#12430)
#
# PURPOSE:
# Finds a time limit that a program enforces itself, by comparing a clock with a
# limit and leaving when the limit has passed:
#
#     while time.monotonic() < deadline: ...
#     for line in stream:
#         if time.time() - start > timeout_limit:
#             break
#
# A limit is reported only when it stops something. The comparison must be
#   - the condition of a loop, or
#   - an `if` inside a loop whose body leaves the loop (break / return / raise ...), or
#   - an `if` anywhere whose body raises or returns a timeout error by name.
# and it must read "time is up", not "too early yet". A comparison that only logs slowness, or that checks the age of a cached value
# outside a loop, is not a limit and is not reported.
#
# Read by `scarcity_bounds.py` (the bound) and `deadline_propagation.py` (a
# deadline parameter that the function enforces with its own clock).
#
# DISCIPLINE: bounded regexes and bounded scans over text whose strings and
# comments are already blanked. No AST.
# ==============================================================================
from __future__ import annotations

import re
from typing import NamedTuple


class ClockLimit(NamedTuple):
    """One enforced limit: where it is, the clock it reads, and the limit's span in the text."""

    pos: int
    clock: str
    start: int
    end: int


def _alt(names: tuple[str, ...]) -> str:
    return "|".join(names)


# A read of the clock, or of the time passed since an earlier read.
_CLOCKS: dict[str, re.Pattern[str]] = {
    "python": re.compile(
        r"\b(?:" + _alt(("monotonic", "perf_counter", r"time\.time")) + r")(?:_ns)?\(\)"
        r"|\bdatetime\.(?:utc)?now\(|\bloop\.time\(\)"
    ),
    "go": re.compile(r"\btime\.(?:Now\(\)|Since\(|Until\()"),
    "java": re.compile(
        r"\bSystem\.(?:nanoTime|currentTimeMillis)\(\)|\bInstant\.now\(\)"
        r"|\bSystemClock\.(?:elapsedRealtime|uptimeMillis)\(\)"
    ),
    "javascript": re.compile(r"\b(?:Date|performance)\.now\(\)"),
    "c_cpp": re.compile(
        r"\btime\((?:NULL|0|nullptr)\)|\bclock\(\)"
        r"|\bGetTickCount(?:64)?\(\)"
        r"|\b(?:steady|system|high_resolution)_clock::now\(\)"
    ),
    "csharp": re.compile(
        r"\bDateTime(?:Offset)?\.(?:Utc)?Now\b"
        r"|\bEnvironment\.TickCount(?:64)?\b"
        r"|\.Elapsed(?:Milliseconds|Ticks)?\b"
        r"|\bStopwatch\.GetTimestamp\(\)"
    ),
    "rust": re.compile(r"\.elapsed\(\)|\b(?:Instant|SystemTime)::now\(\)"),
}

# `now.After(deadline)`, `deadline.isBefore(Instant.now())`: comparison written as a method.
_COMPARE_METHODS: dict[str, re.Pattern[str]] = {
    "go": re.compile(r"\.(?:Before|After)\("),
    "java": re.compile(r"\.(?:isBefore|isAfter)\("),
}

# One relational operator. Shifts, arrows and generics are not comparisons.
_RELATION = re.compile(r"(?<![-=<>])[<>]=?(?![<>=])")
_CLAUSE_SPLIT = re.compile(r"\band\b|\bor\b|&&|\|\|")
_CONDITION = re.compile(r"\b(while|if|elif|for)\b")
_LOOP_CONDITIONS = frozenset({"while", "for"})
_LOOP_WORD = re.compile(r"\b(?:for|while|loop|do)\b")
_PY_LOOP = re.compile(r"^(?:async[ \t]+)?(?:for|while)\b")
_PY_DEF = re.compile(r"^(?:async[ \t]+)?(?:def|class)\b")
_FUNC_WORD = re.compile(r"\b(?:def|func|function|fn)\b")
_LEAVES = re.compile(r"\b(?:break|return|raise|throw|goto|panic|exit)\b")
_RAISES = re.compile(r"\b(?:return|raise|throw|panic|Err)\b")
_TIMEOUT_NAME = re.compile(r"[Tt]ime_?d?[Oo]ut|TIMEDOUT|TIMEOUT|[Dd]eadline")
_ASSIGN = re.compile(r"\b([A-Za-z_]\w{0,60})[ \t]{0,8}(?::=|=(?![=>]))")
_MINUS_BEFORE = re.compile(r"-[ \t]{0,8}\(?[\w.:]{0,40}$")
_ZERO = re.compile(
    r"^[+-]?0(?:\.0*)?[A-Za-z]{0,3}$"
    r"|^(?:Duration|TimeSpan)[.:]{1,2}(?:ZERO|Zero)$"
)

_MAX_CONDITION = 400
_MAX_BODY = 1200
_MAX_SCOPE = 12000
_MAX_VAR_SCOPE = 4000  # how far after `now = clock()` the name still means that reading


def _balanced_end(text: str, open_pos: int, limit: int) -> int:
    """Index of the bracket closing the one at *open_pos*, or -1."""
    depth = 0
    for i in range(open_pos, min(len(text), open_pos + limit)):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _condition_span(text: str, pos: int, dialect: str) -> tuple[int, int, int] | None:
    """`(start, end, body_start)` of the condition whose keyword ends at *pos*."""
    n = len(text)
    while pos < n and text[pos] in " \t":
        pos += 1
    if pos >= n:
        return None
    if dialect not in ("python", "go", "rust"):
        if text[pos] != "(":
            return None
        close = _balanced_end(text, pos, _MAX_CONDITION)
        return None if close == -1 else (pos + 1, close, close + 1)
    stop = ":" if dialect == "python" else "{"
    depth = 0
    for i in range(pos, min(n, pos + _MAX_CONDITION)):
        ch = text[i]
        if depth == 0 and ch == stop:
            return pos, i, i + 1
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth < 0:
                return None
        elif ch == "\n" and depth == 0 and (i == 0 or text[i - 1] != "\\"):
            return None
    return None


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


def _body(text: str, start: int, dialect: str, header_pos: int) -> str:
    """The block (or the single statement) that a condition controls."""
    window = text[start : start + _MAX_BODY]
    if dialect == "python":
        first, _, rest = window.partition("\n")
        if first.strip():
            return first
        line_start = text.rfind("\n", 0, header_pos) + 1
        own = _indent(text[line_start : line_start + 200])
        kept: list[str] = []
        for line in rest.split("\n"):
            if line.strip() and _indent(line) <= own:
                break
            kept.append(line)
        return "\n".join(kept)
    if dialect in ("go", "rust"):  # `start` is just past the `{`
        close = _balanced_end(text, start - 1, _MAX_BODY)
        return window if close == -1 else text[start:close]
    lead = len(window) - len(window.lstrip())
    if window[lead : lead + 1] == "{":
        close = _balanced_end(text, start + lead, _MAX_BODY)
        return window if close == -1 else text[start + lead : close]
    return window[: window.find(";") + 1] if ";" in window else window


def _in_loop(text: str, pos: int, dialect: str) -> bool:
    """True when the statement at *pos* sits inside a loop of its own function."""
    floor = max(0, pos - _MAX_SCOPE)
    if dialect == "python":
        line_start = text.rfind("\n", 0, pos) + 1
        own = _indent(text[line_start : line_start + 200])
        for line in reversed(text[floor:line_start].split("\n")):
            if not line.strip():
                continue
            ind = _indent(line)
            if ind >= own:
                continue
            own = ind
            head = line.strip()
            if _PY_LOOP.match(head):
                return True
            if _PY_DEF.match(head):
                return False
        return False
    depth = 0
    for i in range(pos - 1, floor - 1, -1):
        ch = text[i]
        if ch == "}":
            depth += 1
        elif ch == "{":
            if depth:
                depth -= 1
                continue
            head = _block_header(text, i)
            if _LOOP_WORD.search(head):
                return True
            if _FUNC_WORD.search(head) or (dialect != "rust" and head.endswith(("=>", "->"))):
                return False
    return False


def _block_header(text: str, brace: int) -> str:
    """The statement that opens the block at *brace*, e.g. `for (;;)` or `while x < y`."""
    end = brace
    while end > 0 and text[end - 1] in " \t\r\n":
        end -= 1
    begin = end
    if text[end - 1 : end] == ")":  # step back over a `( ... )` that may span lines
        depth = 0
        for i in range(end - 1, max(-1, end - 600), -1):
            if text[i] == ")":
                depth += 1
            elif text[i] == "(":
                depth -= 1
                if depth == 0:
                    begin = i
                    break
    line_start = max(text.rfind("\n", 0, begin), text.rfind("}", 0, begin)) + 1
    return text[max(line_start, begin - 300) : end].strip()


def _split_relation(clause: str, dialect: str) -> tuple[tuple[int, int], tuple[int, int], bool] | None:
    """The spans of the two sides of the one comparison in *clause*, and whether it reads "left is greater"."""
    method = _COMPARE_METHODS.get(dialect)
    if method:
        mm = method.search(clause)
        if mm:
            close = _balanced_end(clause, mm.end() - 1, _MAX_CONDITION)
            if close != -1:
                return (0, mm.start()), (mm.end(), close), mm.group(0).endswith("After(")
    ops = list(_RELATION.finditer(clause))
    if len(ops) != 1:
        return None
    return (0, ops[0].start()), (ops[0].end(), len(clause)), ops[0].group(0).startswith(">")


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    """Drop blanks, a leading `!` / `not` and unbalanced outer parentheses from a span."""
    while True:
        while start < end and text[start] in " \t\r\n!":
            start += 1
        while end > start and text[end - 1] in " \t\r\n":
            end -= 1
        piece = text[start:end]
        if piece.startswith("not "):
            start += 4
        elif piece.startswith("(") and piece.count("(") > piece.count(")"):
            start += 1
        elif piece.endswith(")") and piece.count(")") > piece.count("("):
            end -= 1
        else:
            return start, end


def _counts_down(text: str, clock_read: re.Match[str]) -> bool:
    """True for time remaining (`deadline - now()`, `time.Until(x)`), which shrinks as the clock advances."""
    before = text[max(0, clock_read.start() - 40) : clock_read.start()]
    return "Until" in clock_read.group(0) or bool(_MINUS_BEFORE.search(before))


def _negated(text: str, start: int, pos: int) -> bool:
    """True when *pos* sits inside an odd number of `not ( ... )` / `!( ... )` groups opened after *start*."""
    groups: list[bool] = []
    for i in range(start, pos):
        if text[i] == "(":
            lead = text[max(start, i - 5) : i].rstrip()
            groups.append(lead.endswith("!") or lead.endswith("not"))
        elif text[i] == ")" and groups:
            groups.pop()
    return sum(groups) % 2 == 1


def _own_statements(body: str, dialect: str) -> str:
    """The statements of *body* itself, without those of the blocks nested in it."""
    if dialect == "python":
        lines = [ln for ln in body.split("\n") if ln.strip()]
        own = _indent(lines[0]) if lines else 0
        return "\n".join(ln for ln in lines if _indent(ln) == own)
    base = 1 if body.lstrip().startswith("{") else 0
    depth = 0
    kept: list[str] = []
    for ch in body:
        if ch == "}":
            depth -= 1
        if depth == base:
            kept.append(ch)
        if ch == "{":
            depth += 1
    return "".join(kept)


def _clock_vars(shielded: str, clock: re.Pattern[str]) -> dict[str, list[tuple[int, str, bool]]]:
    """Names assigned from a clock expression: `{name: [(position, clock text, counts down)]}`."""
    out: dict[str, list[tuple[int, str, bool]]] = {}
    for m in clock.finditer(shielded):
        line_start = shielded.rfind("\n", 0, m.start()) + 1
        assigned = None
        for am in _ASSIGN.finditer(shielded, max(line_start, m.start() - 200), m.start()):
            # `rx, end, i = f(), clock(), n`: which name holds the reading is not known, so none is recorded.
            assigned = None if shielded[max(0, am.start() - 4) : am.start()].rstrip().endswith(",") else am
        if assigned is not None:
            out.setdefault(assigned.group(1), []).append((m.start(), m.group(0), _counts_down(shielded, m)))
    return out


def reads_clock(text: str, dialect: str) -> bool:
    """True when *text* reads the clock of *dialect*."""
    clock = _CLOCKS.get(dialect)
    return bool(clock and clock.search(text))


def find_clock_limits(shielded: str, dialect: str) -> list[ClockLimit]:
    """Every time limit that *shielded* (strings and comments blanked) enforces by reading a clock."""
    clock = _CLOCKS.get(dialect)
    if clock is None or not clock.search(shielded):
        return []
    named = _clock_vars(shielded, clock)
    out: list[ClockLimit] = []

    def _read(a: int, b: int) -> tuple[int, str, bool]:
        """How a side of the comparison reads the clock: 2 directly, 1 through a variable, 0 not at all."""
        direct = clock.search(shielded, a, b)
        if direct:
            return 2, direct.group(0), _counts_down(shielded, direct)
        for tok in re.finditer(r"(?<![.\w])[A-Za-z_]\w{0,60}", shielded[a:b]):
            for at, text, down in reversed(named.get(tok.group(0), ())):
                if 0 <= a - at <= _MAX_VAR_SCOPE and not _FUNC_WORD.search(shielded, at, a):
                    return 1, text, down
        return 0, "", False

    for m in _CONDITION.finditer(shielded):
        word = m.group(1)
        if word == "for" and dialect != "go":
            continue
        span = _condition_span(shielded, m.end(), dialect)
        if span is None:
            continue
        start, end, body_start = span
        cuts = [start]
        for cm in _CLAUSE_SPLIT.finditer(shielded, start, end):
            cuts += [cm.start(), cm.end()]
        cuts.append(end)
        for k in range(0, len(cuts), 2):
            sides = _split_relation(shielded[cuts[k] : cuts[k + 1]], dialect)
            if sides is None:
                continue
            base = cuts[k]
            left = _trim(shielded, base + sides[0][0], base + sides[0][1])
            right = _trim(shielded, base + sides[1][0], base + sides[1][1])
            read_l, read_r = _read(*left), _read(*right)
            if read_l[0] == read_r[0] == 0:
                continue
            on_left = read_l[0] >= read_r[0]
            now, limit = (left, right) if on_left else (right, left)
            _, text, down = read_l if on_left else read_r
            # Time is up when the clock has passed the limit, or when the time remaining is small. A loop runs
            # until then; an `if` acts on it. The other way round ("too early yet") limits nothing.
            time_is_up = (sides[2] == on_left) != down
            if _negated(shielded, start, base + sides[0][1]):
                time_is_up = not time_is_up
            if word in _LOOP_CONDITIONS:
                enforced = not time_is_up
            elif not time_is_up:
                enforced = False
            else:
                body = _body(shielded, body_start, dialect, m.start())
                enforced = bool(_RAISES.search(body) and _TIMEOUT_NAME.search(body)) or (
                    bool(_LEAVES.search(_own_statements(body, dialect))) and _in_loop(shielded, m.start(), dialect)
                )
            if not enforced:
                continue
            if _ZERO.match(shielded[limit[0] : limit[1]]):
                limit = now  # `deadline - now() <= 0`: the limit is in the clock expression
            if limit[1] > limit[0]:
                out.append(ClockLimit(m.start(), text.strip(".(").removesuffix("()").rstrip("("), *limit))
            break
    return out
