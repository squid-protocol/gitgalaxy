# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""
How a function is reached when no call names it (#12569).

`dead_code.py` flags a function no call reaches. Some functions are reached another way, which only the file's
own text shows. `stamp_reachability` writes that way on the unit as `reached_by`, and it is stored in
`function_data.reached_by` so a delta scan reads the same facts as a full one:

- `default_public`: the language publishes a declaration that carries no modifier (Kotlin, PHP, a C++ public
  member, an F# module-level `let`), so a caller can be outside the scanned code. This is not `is_public`:
  that one is the `api` rule's reading and feeds scored documentation and API exposure.
- `entry_unit`: execution starts here (the first COBOL paragraph, a REXX or CLIST file's first label, a
  grammar's start symbol).
- `fall_through` / `section_fall_through`: control runs in from the unit above. Only a candidate: it counts when
  control really entered the unit above, which `dead_code.py` decides. The second form is a COBOL section header.
- `section_header`: a COBOL section that control does not fall into. Performing it runs its paragraphs.
- `not_callable`: the unit is no function (a CSS `@media` block).

Missing calls are not repaired here: a call the engine did not see belongs in the call graph.
`yacc_symbol_references` and `css_animation_references` add those as references (`_calls_out_file_pass`).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from gitgalaxy.core.c_pointer_calls import reference_unit

DEFAULT_PUBLIC = "default_public"
ENTRY_UNIT = "entry_unit"
FALL_THROUGH = "fall_through"
SECTION_FALL_THROUGH = "section_fall_through"
SECTION_HEADER = "section_header"
NOT_CALLABLE = "not_callable"

# The reasons that settle it on their own.
REACHED = frozenset({DEFAULT_PUBLIC, ENTRY_UNIT, NOT_CALLABLE})

_HEADER_WINDOW = 600  # characters from a unit's start within which its own name must appear

# --- default visibility -------------------------------------------------------

# A modifier on the declaration that takes it out of the public surface.
_HIDDEN_MODIFIER: dict[str, re.Pattern[str]] = {
    "kotlin": re.compile(r"\bprivate\b"),
    "groovy": re.compile(r"\bprivate\b"),
    "php": re.compile(r"\bprivate\b", re.I),
    "crystal": re.compile(r"\bprivate\b"),
    "fsharp": re.compile(r"\b(?:private|internal)\b"),
    "elixir": re.compile(r"\bdef(?:macro|guard)?p\b"),
    "ocaml": re.compile(r"\bmethod[ \t]+(?:virtual[ \t]+)?private\b"),
    "javascript": re.compile(r"#[ \t]*$"),
    "typescript": re.compile(r"\bprivate\b|#[ \t]*$"),
}
_OVERRIDE: dict[str, re.Pattern[str]] = {
    "kotlin": re.compile(r"\boverride\b"),
    "groovy": re.compile(r"@Override\b"),
    "dart": re.compile(r"@override\b"),
}
_HASKELL_EXPORTS_ALL = re.compile(r"^module\s+[\w.']+\s+where\b", re.M)
_SOLIDITY_HIDDEN = re.compile(r"\b(?:private|internal)\b")

_CPP_SCOPE_TOKEN = re.compile(
    r"[{};]|\b(public|private|protected|signals|Q_SIGNALS)\b(?:[ \t]+(?:slots|Q_SLOTS))?\s*:(?!:)"
)
_CPP_TEMPLATE_ARGS = re.compile(r"<[^<>]*>")
_CPP_CLASS_HEAD = re.compile(r"\b(class|struct|union)\b[^()]*$")
_CPP_ANONYMOUS_NAMESPACE = re.compile(r"\bnamespace\s*$")
_CPP_STATIC = re.compile(r"\bstatic\b")

_RUBY_LINE = re.compile(
    r"^([ \t]*)(?:(private|public|protected)[ \t]*$|(class|module)\b|(end)\b|(private[ \t]+)?def[ \t]+(?:self\.)?([^\s(;=]+=?))",
    re.M,
)
_RUBY_PRIVATE_NAMES = re.compile(r"^[ \t]*private(?:_class_method)?[ \t(]+((?::\w+[?!=]?[ \t]*,?\s*)+)", re.M)


def _leaf_name(name: str) -> str:
    return re.split(r"::|\.|#", name)[-1]


def _name_offset(code: str, func: dict[str, Any]) -> int | None:
    """Offset of the unit's own name in its header; None when the text there does not name it."""
    start = func.get("start_idx")
    leaf = _leaf_name(str(func.get("name") or ""))
    if not isinstance(start, int) or not leaf:
        return None
    found = re.compile(r"(?<!\w)" + re.escape(leaf) + r"(?!\w)").search(code, start, start + _HEADER_WINDOW)
    return found.start() if found else None


def _cpp_hidden(safe: str, positions: list[int]) -> set[int]:
    """The `positions` no other file can name: in an anonymous namespace, `static` at namespace scope, or in a
    private section. One pass over the brace-safe text."""
    hidden: set[int] = set()
    # one frame per open brace: [kind, the section is private, its line starts at column 0]
    stack: list[list[Any]] = []
    todo = sorted(positions)
    statement = 0  # where the current statement starts
    at = 0

    def settle(pos: int) -> None:
        head = safe[statement:pos]
        inner = stack[-1] if stack else ["", False, True]
        if any(frame[0] == "anonymous" for frame in stack) or (
            inner[1] if inner[0] == "class" else _CPP_STATIC.search(head)
        ):
            hidden.add(pos)

    for token in _CPP_SCOPE_TOKEN.finditer(safe):
        while at < len(todo) and todo[at] < token.start():
            settle(todo[at])
            at += 1
        if at == len(todo):
            return hidden
        text = token.group(0)
        if token.group(1):
            if stack and stack[-1][0] == "class":
                stack[-1][1] = token.group(1) == "private"
        elif text == "{":
            head = safe[statement : token.start()]
            while "<" in head:  # `template <class T>` names no class
                shorter = _CPP_TEMPLATE_ARGS.sub(" ", head)
                if shorter == head:
                    break
                head = shorter
            class_head = _CPP_CLASS_HEAD.search(head)
            flush = not safe[safe.rfind("\n", 0, token.start()) + 1].isspace()
            if _CPP_ANONYMOUS_NAMESPACE.search(head):
                stack.append(["anonymous", False, flush])
            elif class_head:
                stack.append(["class", class_head.group(1) == "class", flush])
            else:
                stack.append(["", False, flush])
        elif text == "}" and stack:
            # `#if A` / `#else` branches that each open a brace share one closing brace. A `}` at column 0 closes
            # what a line at column 0 opened, so the frames left over inside it go too.
            if (token.start() == 0 or safe[token.start() - 1] == "\n") and any(frame[2] for frame in stack):
                while not stack[-1][2]:
                    stack.pop()
            stack.pop()
        statement = token.end()
    for pos in todo[at:]:
        settle(pos)
    return hidden


def _ruby_public_methods(code: str) -> set[int]:
    """Offsets of the method names Ruby leaves public. A `private` line hides the defs below it, to the class's end."""
    private_names = {n for m in _RUBY_PRIVATE_NAMES.finditer(code) for n in re.findall(r":(\w+[?!=]?)", m.group(1))}
    public: set[int] = set()
    sections: list[int] = []  # the indents at which a bare `private` is in force
    for m in _RUBY_LINE.finditer(code):
        indent = len(m.group(1).expandtabs())
        if m.group(2):
            sections = [i for i in sections if i < indent]
            if m.group(2) == "private":
                sections.append(indent)
        elif m.group(3):
            sections = [i for i in sections if i < indent]
        elif m.group(4):
            sections = [i for i in sections if i <= indent]
        elif not sections and not m.group(5) and m.group(6) not in private_names:
            public.add(m.start(6))
    return public


def _exports_class(code: str, name: str) -> bool:
    n = re.escape(name)
    return bool(
        re.search(
            rf"\bexport\s+(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?class\s+{n}\b"
            rf"|\bexport\s+default\s+{n}\b|\bexport\s*\{{[^}}]*\b{n}\b|\bexports\b[^\n;]*\b{n}\b",
            code,
        )
    )


def _default_public(lang: str, code: str, safe: Callable[[], str], functions: list[dict[str, Any]]) -> list[Any]:
    """The units whose declaration is public because nothing on it says otherwise."""
    spans = sorted(
        (f["start_idx"], f["end_idx"])
        for f in functions
        if isinstance(f.get("start_idx"), int) and isinstance(f.get("end_idx"), int)
    )
    # A function inside another function is local to it, whatever the language's default.
    local: set[int] = set()
    open_end = -1
    for start, end in spans if lang != "cpp" else ():  # C++ has none
        if start < open_end and end <= open_end:
            local.add(start)
        open_end = max(open_end, end)
    override = _OVERRIDE.get(lang)
    named = []
    for f in functions:
        pos = _name_offset(code, f)
        if pos is None:
            continue
        # An override is called through its supertype, also in an object a function creates.
        if f["start_idx"] not in local or (override and override.search(code, _statement_start(code, pos), pos)):
            named.append((f, pos))
    if not named:
        return []

    if lang == "cpp":
        hidden = _cpp_hidden(safe(), [pos for _, pos in named])
        return [f for f, pos in named if pos not in hidden]
    if lang == "ruby":
        # A top-level `def` is a private method of Object.
        public = _ruby_public_methods(code)
        return [f for f, pos in named if pos in public and f.get("parent_class_name")]
    if lang == "haskell":
        # An export list, or no header at all (`module Main (main)`), publishes only what it names.
        return [f for f, _ in named] if _HASKELL_EXPORTS_ALL.search(code) else []
    if lang == "dart":
        return [
            f
            for f, _ in named
            if not _leaf_name(str(f["name"])).startswith("_")
            and not str(f.get("parent_class_name") or "").startswith("_")
        ]
    if lang == "java":
        # Only an interface's `default` method: elsewhere no modifier means package-private.
        return [f for f, pos in named if re.search(r"\bdefault\b", _line_head(code, pos))]
    if lang == "solidity":
        # Before 0.5 a contract function without a visibility word was public.
        out = []
        for f, pos in named:
            body = code.find("{", pos)
            if (
                f.get("parent_class_name")
                and re.search(r"\bfunction\s*$", code[:pos][-40:])
                and not _SOLIDITY_HIDDEN.search(code, pos, body if body != -1 else pos + _HEADER_WINDOW)
            ):
                out.append(f)
        return out
    modifier = _HIDDEN_MODIFIER.get(lang)
    if modifier is None:
        return []
    shown = [f for f, pos in named if not modifier.search(_line_head(code, pos))]
    if lang in ("javascript", "typescript"):
        # A module publishes by `export`; the methods of a class it exports follow the class.
        exported = {
            c: _exports_class(code, c)
            for c in {str(f.get("parent_class_name") or "") for f in shown}
            if c.isidentifier()
        }
        return [f for f in shown if exported.get(str(f.get("parent_class_name") or ""))]
    return shown


def _statement_start(code: str, pos: int) -> int:
    return max(code.rfind(c, 0, pos) for c in ";{}") + 1


def _line_head(code: str, pos: int) -> str:
    return code[code.rfind("\n", 0, pos) + 1 : pos]


# --- execution order ----------------------------------------------------------

# A unit whose last statement is one of these never runs on into the next one.
_REXX_LEAVES = re.compile(r"(?:^|[;:])[ \t]*(?:exit|return|signal)\b[^\n]*$", re.I)
_CLIST_LEAVES = re.compile(r"^[ \t]*(?:EXIT|RETURN|GOTO|END)\b[^\n]*$", re.I)
_COBOL_LEAVES = re.compile(
    r"(?:\bGOBACK|\bSTOP\s+RUN|\bEXIT\s+(?:PROGRAM|METHOD|FUNCTION)"
    r"|\bGO\s+(?:TO\s+)?[\w-]+(?:\s+(?:OF|IN)\s+[\w-]+)?"
    r"|\bEXEC\s+CICS\s+(?:RETURN|XCTL|ABEND)\b[^.]{0,2000}?END-EXEC)\s*\.?\s*$",
    re.I,
)
# A statement under a condition may be skipped, so its sentence does not leave the unit for certain.
_COBOL_CONDITION = re.compile(r"\b(?:IF|EVALUATE|SEARCH|WHEN|AT\s+END|INVALID|ON\s+SIZE|ON\s+EXCEPTION)\b", re.I)
_COBOL_SENTENCE_END = re.compile(r"\.(?=\s|$)")
_COBOL_SECTION = re.compile(r"\s*[\w-]+\s+SECTION\b", re.I)
# The runtime enters a declarative section (`USE AFTER ERROR ...`), and the program starts right after the last one.
_COBOL_USE_SECTION = re.compile(r"\s*[\w-]+\s+SECTION\s*(?:\d+\s*)?\.\s*USE\b", re.I)
_COBOL_END_DECLARATIVES = re.compile(r"\bEND\s+DECLARATIVES\s*\.\s*$", re.I)
_CLIST_PROC = re.compile(r"[^\n:]*:[ \t]*PROC\b", re.I)


def _last_line(text: str) -> str:
    return text.rstrip().rsplit("\n", 1)[-1]


def _cobol_leaves(text: str) -> bool:
    body = text.rstrip()
    sentences = [s for s in _COBOL_SENTENCE_END.split(body) if s.strip()]
    if not sentences:
        return False
    return bool(_COBOL_LEAVES.search(sentences[-1])) and not _COBOL_CONDITION.search(sentences[-1])


def _stamp_order(
    lang: str, code: str, functions: list[dict[str, Any]], cobol_entries: frozenset[int], cobol_break: re.Pattern[str]
) -> None:
    units = sorted((f for f in functions if isinstance(f.get("start_idx"), int)), key=lambda f: f["start_idx"])
    for i, unit in enumerate(units):
        start = unit["start_idx"]
        above = code[units[i - 1]["start_idx"] if i else 0 : start]
        if lang == "cobol":
            section = bool(_COBOL_SECTION.match(code, start))
            if start in cobol_entries or _COBOL_USE_SECTION.match(code, start) or _COBOL_END_DECLARATIVES.search(above):
                unit["reached_by"] = ENTRY_UNIT
            elif i and not cobol_break.search(above) and not _cobol_leaves(above):
                unit["reached_by"] = SECTION_FALL_THROUGH if section else FALL_THROUGH
            elif section:
                unit["reached_by"] = SECTION_HEADER
            continue
        leaves = (_REXX_LEAVES if lang == "rexx" else _CLIST_LEAVES).search(_last_line(above))
        if i == 0:
            # A CLIST's own PROC statement is its first; control never runs into a later PROC.
            if not leaves and (lang == "rexx" or not above.strip() or not _CLIST_PROC.match(code, start)):
                unit["reached_by"] = ENTRY_UNIT
        elif not leaves and (lang == "rexx" or not _CLIST_PROC.match(code, start)):
            unit["reached_by"] = FALL_THROUGH


# --- yacc ---------------------------------------------------------------------

_YACC_START = re.compile(r"^[ \t]*%start(?:_symbol)?[ \t]*\{?[ \t]*([A-Za-z_][\w.]*)", re.M)
_YACC_NOISE = re.compile(r"/\*.*?\*/|//[^\n]*|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", re.S)
_YACC_SYMBOL = re.compile(r"(?<![\w.$@%])[A-Za-z_][\w.]*")


def _yacc_start_rule(code: str, functions: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The rule `%start` names, else the grammar's first."""
    rules = sorted((f for f in functions if isinstance(f.get("start_idx"), int)), key=lambda f: f["start_idx"])
    begin = re.search(r"^%%", code, re.M)
    declared = _YACC_START.search(code)
    if declared:
        return next((f for f in rules if f.get("name") == declared.group(1)), None)
    return next((f for f in rules if begin is None or f["start_idx"] >= begin.end()), None)


def _without_actions(block: str) -> str:
    """A grammar rule's text with its comments, literals and `{ ... }` actions blanked."""
    text = _YACC_NOISE.sub(" ", block)
    out: list[str] = []
    depth = 0
    for part in re.split(r"([{}])", text):
        if part == "{":
            depth += 1
        elif part == "}":
            depth = max(0, depth - 1)
        elif not depth:
            out.append(part)
    return " ".join(out)


def yacc_symbol_references(code: str, units: list[Any]) -> None:
    """A rule's right-hand side names the rules it is made of: a reference to each (`_calls_out_file_pass`)."""
    rules = {str(u.get("name")) for u in units}
    for unit in units:
        if not isinstance(unit.get("start_idx"), int) or not isinstance(unit.get("end_idx"), int):
            continue
        text = _without_actions(code[unit["start_idx"] : unit["end_idx"]])
        named = dict.fromkeys(s for s in _YACC_SYMBOL.findall(text.partition(":")[2]) if s in rules)
        _add_references(unit, [s for s in named if s != unit.get("name")])


# --- css ----------------------------------------------------------------------

# the property, or a custom property that holds its value (`--animate-spin: spin 1s`)
_CSS_ANIMATION = re.compile(
    r"(?<![\w-])(?:(?:-(?:webkit|moz|o)-)?animation(?:-name)?|--[\w-]{0,80}animat[\w-]{0,80})[ \t]*:([^;{}]{1,1000})",
    re.I,
)
_CSS_NAME = re.compile(r"(?<![\w.$@#-])-{0,2}[A-Za-z_][\w-]*(?![\w(-])")
# the words of the `animation` shorthand that name no keyframes
_CSS_ANIMATION_WORDS = frozenset(
    {
        "none",
        "auto",
        "initial",
        "inherit",
        "unset",
        "revert",
        "revert-layer",
        "linear",
        "ease",
        "ease-in",
        "ease-out",
        "ease-in-out",
        "step-start",
        "step-end",
        "infinite",
        "normal",
        "reverse",
        "alternate",
        "alternate-reverse",
        "forwards",
        "backwards",
        "both",
        "running",
        "paused",
        "important",
        "replace",
        "add",
        "accumulate",
    }
)
_CSS_AT_BLOCKS = frozenset({"media", "supports", "container", "layer"})


def css_animation_references(code: str, units: list[Any]) -> None:
    """`animation: spin 1s` uses `@keyframes spin`, from any stylesheet: one calls-only unit holds the file's uses."""
    names = dict.fromkeys(
        name
        for m in _CSS_ANIMATION.finditer(code)
        for name in _CSS_NAME.findall(m.group(1))
        if name.lower() not in _CSS_ANIMATION_WORDS
    )
    if names:
        units.append(reference_unit(list(names)))


def _add_references(unit: dict[str, Any], names: list[str]) -> None:
    held = list(unit.get("references_to") or [])
    qualifiers = dict(unit.get("references_qualifiers") or {})
    for name in names:
        if name not in held:
            held.append(name)
            qualifiers[name] = [""]
    unit["references_to"] = held
    unit["references_qualifiers"] = qualifiers


# --- the stamp ----------------------------------------------------------------

_ORDERED = frozenset({"cobol", "rexx", "clist"})
_BY_DEFAULT_PUBLIC = frozenset(_HIDDEN_MODIFIER) | {"cpp", "ruby", "haskell", "dart", "java", "solidity"}


def stamp_reachability(
    lang: str,
    code: str,
    functions: list[Any],
    brace_safe: Callable[[], str],
    cobol_entries: frozenset[int],
    cobol_break: re.Pattern[str],
) -> None:
    """Set `reached_by` on each unit of the file the text shows to be reached without a call."""
    if not functions:
        return
    if lang in _ORDERED:
        _stamp_order(lang, code, functions, cobol_entries, cobol_break)
    elif lang == "yacc":
        start = _yacc_start_rule(code, functions)
        if start is not None:
            start["reached_by"] = ENTRY_UNIT
    elif lang == "css":
        for func in functions:
            if str(func.get("name") or "").lstrip("@").lower() in _CSS_AT_BLOCKS:
                func["reached_by"] = NOT_CALLABLE
    elif lang in _BY_DEFAULT_PUBLIC:
        for func in _default_public(lang, code, brace_safe, functions):
            func["reached_by"] = DEFAULT_PUBLIC
