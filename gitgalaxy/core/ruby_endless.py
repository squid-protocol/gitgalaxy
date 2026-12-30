"""#10128: Ruby's endless method (`def name(args) = expr`) has no `end`.

The Mode D slicer counts `def` as a scope opener, so each endless method swallowed the code after it (the rest of a
class body) and took its calls. This module finds those heads and the line where each body ends. Input lines are the
slicer's shielded lines: strings and comments are already gone, so brackets and keywords are real ones.

#11127: `module_text` prepares the code outside every unit (class and module bodies, top level) for the calls-only
module unit.
"""

import re
from collections.abc import Sequence

from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE

# `def`, an optional receiver, then the method name (a word, `?` / `!`, or an operator). What follows decides.
_HEAD = re.compile(
    rf"(?<![:.@$])(?<![{ID_CONTINUE}])def[ \t]+(?:[{ID_CONTINUE}:]+\.)?"
    rf"(?:[{ID_CONTINUE}]+[?!]?|\[\]=?|===|==|=~|!=|!~|<=>|<=|>=|<<|>>|\*\*|\+@|-@|[-+*/%&|^~!<>`])"
)
# The `=` of an endless method: not `==`, `=~` or `=>`.
_EQUALS = re.compile(r"[ \t]*=(?![=~>])")
# `def f = if x`: the conditional is a block opener, though it does not start its line.
_CONDITIONAL_BODY = re.compile(r"[ \t]*(?:if|unless|while|until)\b(?!:)")
# A line that cannot end an expression: a trailing comma, dot, backslash, `&&` / `||`, or a spaced binary operator.
_OPEN_TAIL = re.compile(
    r"(?:,|\\|(?<!\.)\.|::|&&|\|\||(?<=[ \t])(?:and|or|not|\*\*|<<|>>|==|!=|<=|>=|\|\|=|&&=|[-+*/%<>=?:&|^]))[ \t]*$"
)
# A line that continues the one above it: `.chain`, `&.chain`, `&& more`, `|| more`.
_LEADING_JOIN = re.compile(r"\A[ \t]*(?:\.(?!\.)|&\.|&&|\|\|)")
_HEREDOC = re.compile(r"<<[~-]?([\"'`]?)([A-Z_][A-Z0-9_]*)\1")

_MAX_PARAM_LINES = 40
_MAX_BODY_LINES = 200


def _after_params(lines: Sequence[str], i: int, col: int) -> tuple[int, int] | None:
    """(line, column) just past the `)` closing the parameter list that opens at lines[i][col]."""
    depth = 0
    for j in range(i, min(len(lines), i + _MAX_PARAM_LINES)):
        for k in range(col if j == i else 0, len(lines[j])):
            if lines[j][k] == "(":
                depth += 1
            elif lines[j][k] == ")":
                depth -= 1
                if depth == 0:
                    return j, k + 1
    return None


def _heads(lines: Sequence[str], i: int) -> list[tuple[int, int]]:
    """(line, column) just past the `=` of each endless method whose `def` is on line i."""
    found = []
    for m in _HEAD.finditer(lines[i]):
        at: tuple[int, int] | None = (i, m.end())
        if lines[i][m.end() : m.end() + 1] == "(":
            at = _after_params(lines, i, m.end())
        elif lines[i][m.end() : m.end() + 1] not in (" ", "\t"):
            continue  # `def name=(value)` is a setter: only a spaced or parenthesised head takes `=`
        if at is None:
            continue
        equals = _EQUALS.match(lines[at[0]], at[1])
        if equals:
            found.append((at[0], equals.end()))
    return found


def _heredoc_end(original: Sequence[str], eq_line: int, last: int) -> int:
    """The terminator line of the last heredoc opened on lines eq_line..last, else `last`."""
    end = last
    for j in range(eq_line, last + 1):
        for m in _HEREDOC.finditer(original[j]):
            tag = m.group(2)
            for k in range(end + 1, min(len(original), end + _MAX_BODY_LINES)):
                if original[k].strip() == tag:
                    end = k
                    break
    return end


def _body_end(lines: Sequence[str], net_changes: Sequence[int], i: int, eq_line: int, eq_col: int) -> int:
    """The last line of the expression that is the body of the endless method headed at line i."""
    blocks = sum(net_changes[i:eq_line])
    brackets = 0
    started = False
    limit = min(len(lines), eq_line + _MAX_BODY_LINES)
    for j in range(eq_line, limit):
        code = (lines[j][eq_col:] if j == eq_line else lines[j]).rstrip()
        blocks += net_changes[j]
        brackets += sum(code.count(c) for c in "([{") - sum(code.count(c) for c in ")]}")
        started = started or bool(code.strip())
        if not started or blocks > 0 or brackets > 0 or _OPEN_TAIL.search(" " + code):
            continue
        k = j + 1
        while k < limit and not lines[k].strip():
            k += 1
        if k >= limit or not _LEADING_JOIN.match(lines[k]):
            return j
    return eq_line  # never closed: keep the head, so the unit cannot run over its neighbours


def endless_methods(original: Sequence[str], lines: Sequence[str], net_changes: list[int]) -> dict[int, int]:
    """Head line -> last body line of every endless method.

    `net_changes` is edited in place: the `def` stops counting, and the body's own blocks (`def f =` then `if ... end`)
    are folded onto the head line, so the slicer's primary pass opens no second unit inside the body.
    """
    found: dict[int, tuple[int, int]] = {}
    for i, line in enumerate(lines):
        if "def" not in line:
            continue
        for eq_line, eq_col in _heads(lines, i):
            net_changes[i] -= 1
            if _CONDITIONAL_BODY.match(lines[eq_line], eq_col):
                net_changes[i] += 1
            found.setdefault(i, (eq_line, eq_col))
    ends = {
        i: _heredoc_end(original, eq_line, _body_end(lines, net_changes, i, eq_line, eq_col))
        for i, (eq_line, eq_col) in found.items()
    }
    for i, last in ends.items():
        net_changes[i : last + 1] = [sum(net_changes[i : last + 1])] + [0] * (last - i)
    return ends


# A `define_method(name) do` block with a computed name, which no slicer takes as a unit: its calls are not the class's.
_DEFINE_BODY = re.compile(r"\A(?:(?:private|protected|public)[ \t]+)?define(?:_singleton)?_method\b")


def module_text(text: str) -> str:
    """`text` with each method body no slicer took blanked (C8: a call is dropped, never given a wrong caller).

    A `do` / brace block ends at the first `end` or `}` at its head's indentation; an unclosed one blanks the rest.
    One pass. (Every `def` is already a unit's span.)
    """
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        body = lines[i].lstrip(" \t")
        if not _DEFINE_BODY.match(body):
            i += 1
            continue
        j = i
        if lines[i].rstrip().endswith(("do", "|", "{")):
            indent = lines[i][: len(lines[i]) - len(body)]
            closers = (indent + "end", indent + "}")
            j = i + 1
            while j < len(lines) and not lines[j].startswith(closers):
                j += 1
        for k in range(i, min(j + 1, len(lines))):
            lines[k] = ""
        i = j + 1
    return "\n".join(lines)
