"""#10708: the code outside functions that C#, Kotlin and Dart run.

Property and field initialisers, Kotlin delegates (`by lazy {..}`), accessor bodies, a Kotlin superclass constructor
call and C# top-level statements all run, but no function unit holds them. As in `decl_module_text`, this keeps only
those and blanks everything else: a call dropped is better than one given a wrong caller. An `=` counts only at file or
type-body scope and outside brackets, so a method the slicer missed, a default argument and an attribute stay blank.
"""

import re

from gitgalaxy.core.c_module_text import _blank

MEMBER_MODULE_LANGS = ("csharp", "kotlin", "dart")

_OPEN = {"(": ")", "[": "]", "{": "}"}
_TYPE_WORD = re.compile(r"\b(?:class|struct|interface|record|object|enum|namespace|mixin|extension)\b")
_MEMBER_WORD = re.compile(r"\b(?:val|var|fun)\b|=")
_ASSIGN = re.compile(r"(?<![=!<>+\-*/%&|^~?])=(?![=>])")
_ARROW_PROPERTY = re.compile("=>")
_ACCESSOR = re.compile(r"\b(?:get|set|init|add|remove)\b\s*(?=\{|=>)")
_KT_ACCESSOR = re.compile(r"\b(?:get|set)\s*\(")
_KT_BLOCK = re.compile(r"(?::[\w.<>?,\s]+)?\{")
_KT_DELEGATE = re.compile(r"\bby\b")
_KT_CONTINUES = tuple("=.+-*/&|:")
_KT_CONTINUATION = re.compile(r"\?\.|\?:|\.|&&|\|\||else\b")
_KT_TYPE_HEAD = re.compile(r"\b(?:class|object)\b[ \t]*(?:\w+)?[ \t]*(?:<[^<>(){}]*>)?[ \t]*")
_KT_CONSTRUCTOR = re.compile(r"(?:(?:private|internal|protected|public)\s+)?(?:constructor\s*)?(?=\()")
_KT_SUPER = re.compile(r"(?<![\w.])([\w.]+(?:<[^(){}]{0,200}>)?\s*)(?=\()")
# a C# file-scope statement that declares something instead of running it
_CS_DECLARATION = re.compile(
    r"\A(?:\[|(?:public|private|protected|internal|abstract|sealed|partial|extern|unsafe|file)\b|"
    r"[^;{(=]*\b(?:class|struct|interface|record|enum|delegate|namespace)\b|"
    r"(?:static\s+)?(?!(?:await|return|throw|new|else)\b)[\w.<>\[\]?]+\s+\w+\s*(?:<[^<>()]*>)?\()"
)


def _skip(safe: str, i: int) -> int:
    """The index of the first character at or after `i` that is not blank."""
    while i < len(safe) and safe[i].isspace():
        i += 1
    return i


def _group_end(safe: str, opener: int) -> int:
    """The index past the bracket that closes the one at `opener` (the end of the text when nothing does)."""
    depth = 0
    for i in range(opener, len(safe)):
        if safe[i] in _OPEN:
            depth += 1
        elif safe[i] in ")]}":
            depth -= 1
            if depth == 0:
                return i + 1
    return len(safe)


def _member_positions(safe: str) -> tuple[bytearray, dict[int, int]]:
    """1 for each index at file or type-body scope and outside brackets; and the other braces opened there."""
    member = bytearray(len(safe))
    bodies: dict[int, int] = {}
    depth = 0  # brackets below the innermost type body
    types: list[bool] = []
    head = 0
    for i, char in enumerate(safe):
        member[i] = depth == 0
        if char == "{":
            header = safe[head:i]
            words = list(_TYPE_WORD.finditer(header))
            is_type = depth == 0 and bool(words) and not _MEMBER_WORD.search(_unbracketed(header[words[-1].end() :]))
            if depth == 0 and not is_type:
                bodies[i] = _group_end(safe, i)
            types.append(is_type)
            depth += not is_type
        elif char == "}" and types:
            depth -= not types.pop()
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth = max(depth - 1, 0)
        if char in ";{}":
            head = i + 1
    return member, bodies


def _unbracketed(text: str) -> str:
    """`text` without what its parentheses hold (a primary constructor's `val`s are not members)."""
    count = 1
    while count:
        text, count = re.subn(r"\([^()]*\)", "", text)
    return text


def _head(safe: str, end: int, lang: str) -> str:
    """The declaration before `end`: back to the last `;` or brace (Kotlin: or line) outside brackets."""
    stops = ";{}\n" if lang == "kotlin" else ";{}"
    depth, i = 0, end - 1
    while i >= 0:
        if safe[i] in ")]":
            depth += 1
        elif safe[i] in "([":
            depth -= 1
        elif depth <= 0 and safe[i] in stops:
            break
        i -= 1
    return safe[i + 1 : end]


def _expression_end(safe: str, start: int, lang: str) -> int:
    """The index past the expression that starts at `start`."""
    i, seen = start, False
    while i < len(safe):
        char = safe[i]
        if char in _OPEN:
            i, seen = _group_end(safe, i), True
            continue
        if char in ";)]}":
            return i
        if char == "\n" and lang == "kotlin" and seen:
            line = safe[safe.rfind("\n", 0, i) + 1 : i]
            if not (line.rstrip().endswith(_KT_CONTINUES) or _KT_CONTINUATION.match(safe, _skip(safe, i))):
                return i
        seen = seen or not char.isspace()
        i += 1
    return len(safe)


def _kotlin_spans(safe: str, member: bytearray) -> list[tuple[int, int]]:
    """Delegates, accessor blocks and superclass constructor calls."""
    spans = [
        (found.end(), _expression_end(safe, found.end(), "kotlin"))
        for found in _KT_DELEGATE.finditer(safe)
        if member[found.start()] and re.search(r"\b(?:val|var)\b", _head(safe, found.start(), "kotlin"))
    ]
    for found in _KT_ACCESSOR.finditer(safe):
        if not member[found.start()] or re.search(r"\bfun\b", _head(safe, found.start(), "kotlin")):
            continue
        block = _KT_BLOCK.match(safe, _skip(safe, _group_end(safe, found.end() - 1)))
        if block:
            spans.append((block.end() - 1, _group_end(safe, block.end() - 1)))
    for found in _KT_TYPE_HEAD.finditer(safe):
        if not member[found.start()]:
            continue
        at = found.end()
        constructor = _KT_CONSTRUCTOR.match(safe, at)
        if constructor:
            at = _group_end(safe, constructor.end())
        at = _skip(safe, at)
        if not safe.startswith(":", at):
            continue
        parent = _KT_SUPER.match(safe, _skip(safe, at + 1))
        while parent:
            end = _group_end(safe, parent.end())
            spans.append((parent.start(1), end))
            comma = _skip(safe, end)
            parent = _KT_SUPER.match(safe, _skip(safe, comma + 1)) if safe.startswith(",", comma) else None
    return spans


def _csharp_spans(safe: str, member: bytearray, bodies: dict[int, int]) -> list[tuple[int, int]]:
    """Accessors, expression-bodied properties and top-level statements."""
    spans = []
    for found in _ARROW_PROPERTY.finditer(safe):
        last = found.start() - 1
        while last >= 0 and safe[last].isspace():
            last -= 1
        if member[found.start()] and last >= 0 and (safe[last].isalnum() or safe[last] in "_]"):
            spans.append((found.end(), _expression_end(safe, found.end(), "csharp")))
    for opener, end in bodies.items():
        head = _head(safe, opener, "csharp").rstrip()
        if not head or head.endswith(")") or _ASSIGN.search(_unbracketed(head)):
            continue
        i = opener + 1
        while i < end - 1:
            accessor = _ACCESSOR.match(safe, i)
            if accessor and safe[accessor.end()] == "{":
                i = _group_end(safe, accessor.end())
                spans.append((accessor.end(), i))
            elif accessor:
                i = _expression_end(safe, accessor.end() + 2, "csharp")
                spans.append((accessor.end() + 2, i))
            else:
                i = _group_end(safe, i) if safe[i] in _OPEN else i + 1
    start = i = 0
    first = ""  # the statement's first character that is not blank
    while i < len(safe):
        first = first or safe[i].strip()
        if safe[i] in "([":
            i = _group_end(safe, i)
            continue
        if safe[i] in ";{}" or (safe[i] == "\n" and first == "#"):
            end = _group_end(safe, i) if safe[i] == "{" else i + 1
            if first != "#" and not _CS_DECLARATION.match(safe[start:end].lstrip()):
                spans.append((start, end))
            start, i, first = end, end, ""
            continue
        i += 1
    return spans


def module_text(text: str, safe: str, lang: str) -> str:
    """`text` with everything blanked but the code outside functions that runs. Newlines stay.

    `safe` is the literal-shielded copy of `text`, index for index.
    """
    member, bodies = _member_positions(safe)
    spans: list[tuple[int, int]] = []
    for found in _ASSIGN.finditer(safe):
        kept = spans[-1][1] if spans else 0  # an `=` inside a kept expression is already kept
        if member[found.start()] and found.start() >= kept:
            head = _head(safe, found.start(), lang)
            if not re.search(r"\bfun\b|\)\s*:", head):
                spans.append((found.end(), _expression_end(safe, found.end(), lang)))
    if lang == "kotlin":
        spans += _kotlin_spans(safe, member)
    elif lang == "csharp":
        spans += _csharp_spans(safe, member, bodies)
    out = list(_blank(text, [(0, len(text))]))
    for start, end in spans:
        out[start:end] = text[start:end]
    return "".join(out)
