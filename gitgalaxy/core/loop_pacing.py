# ==============================================================================
# GitGalaxy Core: does a wait pace a loop? (#12581, Part of #11518)
#
# A program runs on a clock when a loop waits a period, works, and waits again.
# A one-off pause does not make it one, and neither does the pause between two
# tries of something that failed.
#
# RULE: the innermost loop around the wait decides, inside the same function.
#   - open-ended (`while True`, `for {`, `loop {`, `while (!stopped)`) -> paces
#   - counted or over items (`for i in range(3)`, `for (..;..;..)`)     -> no
#   - the wait is on an error path (`except`, `catch`, `if err != nil`),
#     or the loop's or the wait's own words say retry                    -> no
#
# DISCIPLINE: reads shielded text backwards from the wait, at most
# `_MAX_BACK_SCAN` characters. No AST, no unbounded quantifiers. When the start
# of the loop is out of reach the answer is no.
# ==============================================================================
from __future__ import annotations

import re

_MAX_BACK_SCAN = 6000
_MAX_HEADER = 300

_RETRY_RE = re.compile(r"retr(?:y|ies)|backoff|back_off|attempt|\btries\b|reconnect", re.IGNORECASE)
_ERROR_PATH_RE = re.compile(
    r"\bcatch\b|\bexcept\b|\brescue\b|\berr(?:or)?\s{0,4}!=\s{0,4}(?:nil|null)\b|\bErr\s{0,4}\(|\bis_err\s{0,4}\("
    r"|\bonFailure\b"
)
_OPEN_LOOP_RE = re.compile(
    r"\bwhile\b|\bloop\s{0,4}$|\bdo\s{0,4}$|\bfor\s{0,4}$|\bfor\s{0,4}\(\s{0,4};\s{0,4};\s{0,4}\)\s{0,4}$"
)
_COUNTED_LOOP_RE = re.compile(r"\bfor\b|\bforeach\b|\brepeat\s{0,4}\(")
# `while (tries < 5)`, `while n > 0`: a count, not a clock.
_COUNTED_WHILE_RE = re.compile(r"\bwhile\b[^\n]{0,200}(?:<|(?<![-=])>|--(?!>)|\+\+)")
_BRANCH_RE = re.compile(r"\b(?:if|else|switch|case|select|when|match|try|finally|synchronized|using|lock|unsafe)\b")
_GO_ITER_RE = re.compile(r"\bfor\b[^\n]{0,200}\brange\b[^\n]{0,80}\.C\s{0,4}$")


def _loop_verdict(header: str) -> bool | None:
    """True / False when `header` opens a loop, None when it does not."""
    if _GO_ITER_RE.search(header):
        return True
    if _OPEN_LOOP_RE.search(header):
        return not (_RETRY_RE.search(header) or _COUNTED_WHILE_RE.search(header))
    if _COUNTED_LOOP_RE.search(header):
        return False
    return None


def _brace_paces(text: str, pos: int) -> bool:
    low = max(0, pos - _MAX_BACK_SCAN)
    depth = 0
    i = pos - 1
    while i >= low:
        ch = text[i]
        if ch == "}":
            depth += 1
        elif ch == "{":
            if depth:
                depth -= 1
            else:
                start = i - 1
                parens = 0
                floor = max(low, i - _MAX_HEADER)
                while start >= floor:
                    c = text[start]
                    if c == ")":
                        parens += 1
                    elif c == "(":
                        parens -= 1
                    elif c in "{}" or (c == ";" and parens <= 0):
                        break
                    start -= 1
                header = " ".join(text[start + 1 : i].split())
                if _ERROR_PATH_RE.search(header):
                    return False
                verdict = _loop_verdict(header)
                if verdict is not None:
                    return verdict
                if header and not _BRANCH_RE.search(header) and (")" in header or "->" in header or "=>" in header):
                    return False  # the function or closure the wait belongs to
        i -= 1
    return False


def _indent_paces(text: str, pos: int) -> bool:
    low = max(0, pos - _MAX_BACK_SCAN)
    line_start = text.rfind("\n", 0, pos) + 1
    indent = len(text[line_start:pos]) - len(text[line_start:pos].lstrip())
    end = line_start - 1
    while end > low and indent > 0:
        start = text.rfind("\n", 0, end) + 1
        line = text[start:end]
        stripped = line.strip()
        end = start - 1
        if not stripped:
            continue
        here = len(line) - len(line.lstrip())
        if here >= indent or not stripped.endswith(":"):
            continue
        indent = here
        if _ERROR_PATH_RE.match(stripped):
            return False
        if re.match(r"(?:async\s{1,4})?(?:def|class)\b", stripped):
            return False
        if stripped.startswith("while"):
            return bool(_loop_verdict(stripped.rstrip(":")))
        if re.match(r"(?:async\s{1,4})?for\b", stripped):
            return False
    return False


def paces_loop(text: str, pos: int, timing: str | None = None, *, indented: bool = False) -> bool:
    """Whether the wait at `pos` in shielded `text` is what paces the loop around it."""
    if timing and _RETRY_RE.search(timing):
        return False
    return _indent_paces(text, pos) if indented else _brace_paces(text, pos)
