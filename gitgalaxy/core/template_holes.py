"""String-interpolation holes (JS/TS template literals, Python f-strings, ...), made visible to the call scan (#8161, X6).

`` `Total: ${counts.total()}` `` and `f"Total: {counts.total()}"` run `total` at run time, but the literal shield
blanks the whole literal, so the `calls_out` scan never sees the hole. Like `csharp_interpolation.expose_holes`
(#6266), each function here rewrites every such literal in a unit's text as an empty literal followed by its hole
expressions (`"" +(counts.total())`): the shield then blanks what is still a literal (strings nested inside a hole) and
the call pattern finds the calls. Comments, plain strings and (JS) regex literals are copied through untouched for the
shield to strip. Newlines are kept, so line numbers hold; other offsets are not preserved (the shield does not preserve
them either). One forward pass: the cost is linear in the text.

#3641 (CALL-JS-019): a JS/TS *tagged* template calls its tag with the strings and then each substitution, so
`` run`a ${x}` `` is rewritten as the call `run(0,(x))`. A tag is read only when it touches the backtick (a name, or a
TS `!` / `>` after one). #10124 (CALL-JS-057): a name spaced from its template (`` run `x` ``, or the template on a
later line) is also what prose looks like, so it is read only where `_js_is_spaced_tag` shows it to be code, and never
in a text holding a JSX closer. A tag with no name (`` make()`x` ``, `` tags[0]`x` ``) draws no entry of its own.

#10124 (CALL-JS-030, owner 2026-12-04): a JSX element naming a component (`<Foo .../>`) calls it, so it is rewritten
as `<Foo();`. A lowercase tag is no call. Only a name the FILE shows to be a component is read (`jsx_component_names`:
imported, or declared as a function, class or component value, and bound by no parameter, destructure or other local),
so `const Icon = props.icon; <Icon/>` draws nothing. Doubt means no edge.

#3641: `expose_string_holes` does the same for ruby / crystal `#{...}`, swift `\\(...)` and kotlin / scala / dart /
groovy `${...}`, keeping the line count.

#10123: `blank_literal_text` runs first for ruby / crystal and blanks the literal text the shield cannot read
(heredoc bodies, `%literals`, regexes, strings that span lines), keeping each interpolation hole's code.
`import_view` takes the same walk for the import scan, which needs the strings kept (they are the import paths) and
only asks whether a `require` is itself literal text.
"""

import bisect
import functools
import re
from collections.abc import Callable

from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

_OPEN = {"(": ")", "[": "]", "{": "}"}
_CLOSE = frozenset(_OPEN.values())

# A `/` opens a JS regex literal only where a value is expected: after one of these characters, or one of these
# keywords, or `=>` (the same value-position rule as the literal shield's regex branch). Elsewhere it is division.
_JS_REGEX_PRECEDERS = frozenset("(,=:[!&|?{};~")
_JS_REGEX_KEYWORDS = frozenset(
    {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "yield", "await", "else", "do"}
)


# #3641: the text before a backtick that may tag it. Only a gate for the walk (a closing backtick matches too).
_JS_TAG_GATE = re.compile(r"[\w$>!]`|[\w$]\s{1,200}`")
# A word that may touch a template without tagging it (after a dot the same word is a property, and can be a tag).
_JS_NOT_TAGS = frozenset(
    {
        "as",
        "asserts",
        "await",
        "case",
        "default",
        "delete",
        "do",
        "else",
        "export",
        "extends",
        "from",
        "import",
        "in",
        "infer",
        "instanceof",
        "is",
        "keyof",
        "new",
        "of",
        "return",
        "satisfies",
        "throw",
        "typeof",
        "void",
        "yield",
    }
)


def _js_is_tag(text: str, i: int) -> bool:
    """Whether what touches the backtick at `i` is a tag: a name, `name!`, or the `>` of `name<T>`."""
    if i == 0:
        return False
    end = i
    if text[end - 1] == ">":
        # not an arrow's template body; whether a name opens the `<` is the call pattern's job
        return text[end - 2 : end] != "=>"
    if text[end - 1] == "!":
        end -= 1
    start = end
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] in "_$"):
        start -= 1
    if start == end or text[start].isdigit():
        return False
    property_name = text[start - 1 : start] == "." and text[start - 2 : start] != ".."
    return property_name or text[start:end] not in _JS_NOT_TAGS


# #10124: words that are never a spaced tag (beside `_JS_NOT_TAGS`), the words and characters after which a value
# may start, and how far back the space around a spaced tag is read
_JS_NOT_SPACED_TAGS = frozenset(
    [
        "abstract",
        "async",
        "break",
        "class",
        "const",
        "continue",
        "debugger",
        "declare",
        "function",
        "interface",
        "let",
        "readonly",
        "static",
        "unique",
        "var",
    ]
)
_JS_VALUE_WORDS = frozenset(
    ["await", "case", "default", "delete", "do", "else", "in", "of", "return", "throw", "typeof", "void", "yield"]
)
_JS_VALUE_PRECEDERS = frozenset("([{;,=:?&|")
_JS_SPACE_WINDOW = 200


def _js_back_space(text: str, end: int) -> int:
    """`end` moved back over the white space before it."""
    start, stop = end, max(0, end - _JS_SPACE_WINDOW)
    while start > stop and text[start - 1].isspace():
        start -= 1
    return start


def _js_back_word(text: str, end: int) -> int:
    """The start of the word (name or keyword) ending at `end`, which is `end` when none does."""
    start = end
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] in "_$"):
        start -= 1
    return start


def _js_is_spaced_tag(text: str, i: int, comment_end: int) -> bool:
    """Whether a name spaced from the backtick at `i` tags it: a name or `a.b.name` where a value may start (a new
    line, an opening bracket, an operator or a keyword such as `return`). Two words in a row are prose, a name before
    `comment_end` (the end of the last comment) is comment text, and doubt means no edge."""
    end = _js_back_space(text, i)
    start = _js_back_word(text, end)
    if end == i or start == end or start < comment_end or text[start].isdigit():
        return False
    word = text[start:end]
    start -= text[start - 1 : start] == "#"
    before = _js_back_space(text, start)
    if text[before - 1 : before] != "." and (word in _JS_NOT_TAGS or word in _JS_NOT_SPACED_TAGS):
        return False
    while text[before - 1 : before] == "." and text[before - 2 : before] != "..":
        owner_end = _js_back_space(text, before - 1 - (text[before - 2 : before - 1] == "?"))
        start = _js_back_word(text, owner_end)
        if start == owner_end or start < comment_end:  # `f().run `x``: not read
            return False
        before = _js_back_space(text, start)
    if before == 0 or "\n" in text[before:start]:
        return True
    if text[before - 1] in _JS_VALUE_PRECEDERS or text[before - 2 : before] == "=>":
        return True
    return text[_js_back_word(text, before) : before] in _JS_VALUE_WORDS


def _tag_term(holes: list[str], newlines: int, expose) -> str:
    # `0` stands for the strings array: the literal shield keeps it, so the argument count holds
    return "(0" + "\n" * newlines + "".join(f",({expose(h)})" for h in holes) + ")"


def _holes_term(holes: list[str], newlines: int, expose) -> str:
    return '""' + "\n" * newlines + "".join(f"+({expose(h)})" for h in holes)


# ----------------------------------------------------------------------------- JS / TS


def _js_skip_quoted(text: str, i: int) -> int:
    """Index after the '...' / "..." string whose quote is at `i` (one line, `\\` escapes)."""
    q, j = text[i], i + 1
    while j < len(text):
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == q:
            return j + 1
        if ch == "\n":
            return j
        j += 1
    return j


def _js_regex_end(text: str, i: int) -> int | None:
    """Index after a regex literal whose `/` is at `i`, or None when the `/` is division (or a comment)."""
    if i + 1 >= len(text) or text[i + 1] in "/*= \t\n":
        return None
    k = i
    while k > 0 and text[k - 1] in " \t":
        k -= 1
    if k > 0 and text[k - 1] != "\n" and text[k - 1] not in _JS_REGEX_PRECEDERS and text[k - 2 : k] != "=>":
        start = k
        while start > 0 and (text[start - 1].isalnum() or text[start - 1] in "_$"):
            start -= 1
        if text[start:k] not in _JS_REGEX_KEYWORDS:
            return None
    j, in_class = i + 1, False
    while j < len(text):
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "\n":
            return None
        if ch == "[":
            in_class = True
        elif ch == "]":
            in_class = False
        elif ch == "/" and not in_class:
            j += 1
            while j < len(text) and text[j].isalpha():
                j += 1
            return j
        j += 1
    return None


def _js_hole_end(text: str, i: int) -> int:
    """Index of the `}` closing a `${` hole whose expression starts at `i` (nested strings, templates and braces)."""
    depth = 0
    while i < len(text):
        ch = text[i]
        if ch in "'\"":
            i = _js_skip_quoted(text, i)
            continue
        if ch == "`":
            i = _js_template(text, i, [])[0]
            continue
        if ch in _OPEN:
            depth += 1
        elif ch in _CLOSE:
            if depth == 0:
                return i
            depth -= 1
        i += 1
    return len(text)


def _js_template(text: str, i: int, holes: list[str]) -> tuple[int, int, bool]:
    """Walk the template literal whose backtick is at `i`; append each `${...}` expression to `holes`.
    Returns `(end_index, newline_count, closed)`."""
    j, newlines = i + 1, 0
    while j < len(text):
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "\n":
            newlines += 1
        elif ch == "`":
            return j + 1, newlines, True
        elif ch == "$" and text.startswith("${", j):
            start = j + 2
            end = _js_hole_end(text, start)
            holes.append(text[start:end])
            newlines += text.count("\n", start, end)
            j = end + 1
            continue
        j += 1
    return j, newlines, False


def _js_self_close(text: str, i: int) -> bool:
    """Whether the `/` at `i` is the `/>` after an attribute value (`a={1} />`), not the start of a regex."""
    return text.startswith("/>", i) and text[max(0, i - 80) : i].rstrip().endswith(("}", '"', "'"))


# The chars a branch of the JS walks below starts at (`//`, `/*` and a regex all start at `/`); every other char is copied.
_JS_SPECIAL = re.compile(r"[/'\"`]")
_JS_JSX_SPECIAL = re.compile(r"[/'\"`<]")


def expose_js_holes(text: str, components: frozenset[str] = frozenset()) -> str:
    """`text` with every tagged template replaced by the call it makes, and every other template literal holding a
    `${` hole by `""` plus its hole expressions. #10124: and every JSX tag naming one of `components`
    (`jsx_component_names`) by the call it makes."""
    closers: dict[str, int] = {}
    if components and ("/>" in text or "</" in text):
        closers = {m.group(1): m.start() for m in _JSX_CLOSE.finditer(text)}
    else:
        components = frozenset()
    if not components and "${" not in text and not _JS_TAG_GATE.search(text):
        return text
    spaced = "</" not in text and "/>" not in text  # JSX prose reads like `word `code``
    out: list[str] = []
    i, n, comment_end = 0, len(text), 0
    while i < n:
        ch = text[i]
        if text.startswith("//", i):
            end = text.find("\n", i)
            end = comment_end = n if end < 0 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = comment_end = n if end < 0 else end + 2
        elif ch in "'\"":
            end = _js_skip_quoted(text, i)
        elif ch == "/" and not (components and _js_self_close(text, i)) and (rx := _js_regex_end(text, i)) is not None:
            end = rx
        elif ch == "`":
            holes: list[str] = []
            end, newlines, closed = _js_template(text, i, holes)
            expose = functools.partial(expose_js_holes, components=components)
            # an unclosed one is a lost walk, never a call
            if closed and (_js_is_tag(text, i) or (spaced and _js_is_spaced_tag(text, i, comment_end))):
                out.append(_tag_term(holes, newlines, expose))
            else:
                out.append(_holes_term(holes, newlines, expose) if holes else text[i:end])
            i = end
            continue
        elif ch == "<" and components and (tag_end := _jsx_call_end(text, i, components, closers)) is not None:
            out.append(text[i:tag_end] + "();")  # `;` so a following `{` never reads as a method body
            i = tag_end
            continue
        else:
            # a run of chars no branch above starts at is copied as one piece (it was one char per turn)
            plain = (_JS_JSX_SPECIAL if components else _JS_SPECIAL).search(text, i + 1)
            end = n if plain is None else plain.start()
            out.append(text[i:end])
            i = end
            continue
        out.append(text[i:end])
        i = end
    return "".join(out)


# ----------------------------------------------------------------------------- JS / TS import scan (#10124)

_JS_NOTABLE = re.compile("[\"'`/{}]")
_JS_TEMPLATE_STOP = re.compile(r"\\.|`|\$\{", re.S)
# A word a quote may touch (`from'x'`, `return'a'`). After any other name the quote is an apostrophe in JSX text.
_JS_BEFORE_QUOTE = _JS_REGEX_KEYWORDS | frozenset(
    {"as", "async", "default", "export", "extends", "from", "get", "import", "instanceof", "set", "static"}
)
# #10124: `new Worker(new URL(...` and `importScripts(` are loads too.
_JS_IMPORT_WORD = re.compile(
    r"(?<![\w$./@-])(?:import|export|from|require|createRequire|importScripts|(?:Shared)?Worker)(?![\w$./-])"
)
# #10124: the test framework's loaders (`jest.requireActual(`, `vi.importActual(`) are loads too.
_JS_IMPORT_WORD = re.compile(
    _JS_IMPORT_WORD.pattern
    + r"|(?<![\w$./@-])(?:jest\.(?:requireActual|requireMock)|vi\.(?:importActual|importMock|requireActual))(?![\w$./-])"
)
# A module specifier holds none of these; import-shaped text does
_JS_NOT_SPECIFIER = re.compile("[\\s\"'`(;]")


def _js_opens_string(text: str, i: int) -> bool:
    start = i
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] in "_$"):
        start -= 1
    return start == i or text[start:i] in _JS_BEFORE_QUOTE


def _js_literal_spans(text: str) -> list[tuple[int, int]]:
    """The (start, end) inside each string, template chunk and regex literal of `text`, after its opening delimiter.
    A `${...}` hole is code. What does not close is left out: a lost walk must not hide a real import."""
    spans: list[tuple[int, int]] = []
    # per open template: [brace depth of the hole being read, its chunks, held until it closes]
    templates: list[tuple[list[int], list[tuple[int, int]]]] = []
    i, in_template = 0, False
    while True:
        if in_template:
            stop = _JS_TEMPLATE_STOP.search(text, i)
            while stop and stop.group().startswith("\\"):
                stop = _JS_TEMPLATE_STOP.search(text, stop.end())
            if stop is None:
                break
            templates[-1][1].append((i, stop.start()))
            if stop.group() == "`":
                spans.extend(templates.pop()[1])
            else:
                templates[-1][0][0] = 0
            i, in_template = stop.end(), False
            continue
        m = _JS_NOTABLE.search(text, i)
        if m is None:
            break
        j, ch = m.start(), m.group()
        i = j + 1
        if ch == "`":
            templates.append(([0], []))
            in_template = True
        elif ch in "{}":
            if templates:
                depth = templates[-1][0]
                if ch == "}" and not depth[0]:
                    in_template = True
                else:
                    depth[0] += 1 if ch == "{" else -1
        elif ch == "/":
            if text.startswith("//", j):
                end = text.find("\n", j)
                i = len(text) if end < 0 else end
            elif text.startswith("/*", j):
                end = text.find("*/", j + 2)
                i = len(text) if end < 0 else end + 2
            elif not _js_self_close(text, j) and (rx := _js_regex_end(text, j)) is not None:
                spans.append((j + 1, rx))
                i = rx
        elif _js_opens_string(text, j):
            end = _js_skip_quoted(text, j)
            if end - 1 > j and text[end - 1 : end] == ch:
                spans.append((j + 1, end - 1))
                i = end
    return spans


# #10124: a loader word after a dot. `loader . require("./x")` is a member of `loader`, but the loader rules only look
# at the character just before the word. Anchored on the dot, so a long blank run is read once.
_JS_DOTTED_LOADER = re.compile(r"\.(?<!\.\.)\s*+(require|importScripts|createRequire|import|jest|vi)(?![\w$])")
# The receivers the loader rules do read (`module.require`, `System.import`, `self.importScripts`)
_JS_LOADER_HOSTS = {
    "require": ("module", "window", "global", "globalThis", "require.main", "process.mainModule"),
    "import": ("System",),
    "importScripts": ("self", "globalThis"),
}


def _is_host(text: str, end: int, host: str) -> bool:
    start = end - len(host)
    if start < 0 or not text.startswith(host, start):
        return False
    return not start or not (text[start - 1].isalnum() or text[start - 1] in "_$#.")


def _spaced_members(text: str) -> str:
    """`text` with a blank around the dot of a loader word resolved, offsets and line count kept: a host receiver is
    joined to the word (`module\n.require(` is read), any other receiver's word is blanked."""
    out: list[str] = []
    copied = 0
    for m in _JS_DOTTED_LOADER.finditer(text):
        dot, (word_start, word_end) = m.start(), m.span(1)
        end = dot
        while end and text[end - 1].isspace():
            end -= 1
        before, after = text[end:dot], text[dot + 1 : word_start]
        if end < copied or not (before or after):
            continue
        if any(_is_host(text, end, host) for host in _JS_LOADER_HOSTS.get(m[1], ())):
            out.append(text[copied:end] + "." + m[1] + before + after)
        elif after and not (not before and end and text[end - 1].isdigit()):  # `x = 1.` then `require(` is a number
            out.append(text[copied:word_start] + " " * len(m[1]))
        else:
            continue
        copied = word_end
    out.append(text[copied:])
    return "".join(out)


def blank_import_text(text: str) -> str:
    """`text` (JS / TS, comments already removed) as the import scans read it: a literal that spells an import
    statement or a loader call is blanked, offsets and lines kept (#10124). Every other literal stays, because the
    module specifiers are literals. A loader word that is a spaced member of another object is blanked too."""
    if not any(
        word in text for word in ("import", "export", "from", "require", "createRequire", "importScripts", "Worker")
    ):
        return text
    out: list[str] = []
    copied = 0
    for start, end in sorted(_js_literal_spans(text)):
        part = text[start:end]
        if start >= copied and _JS_IMPORT_WORD.search(part) and _JS_NOT_SPECIFIER.search(part):
            out.append(text[copied:start])
            out.append(re.sub(r"[^\n]", " ", part))
            copied = end
    out.append(text[copied:])
    return _spaced_members("".join(out))


# ----------------------------------------------------------------------------- JSX (#10124)

_NAME = rf"[$_{ID_START}][$_{ID_CONTINUE}]*"
_JSX_OPEN = re.compile(rf"<({_NAME}(?:\.{_NAME}){{0,8}})")
_JSX_CLOSE = re.compile(rf"</\s{{0,20}}({_NAME}(?:\.{_NAME}){{0,8}})\s{{0,20}}>")
_JSX_ATTRIBUTE = re.compile(rf"{_NAME}(?:[-:]{_NAME}){{0,8}}")
_JSX_SPACE = re.compile(r"(?:\s+|/\*(?:[^*]|\*(?!/))*\*/|//[^\n]*)*")
# A tag's attributes are read this far; a longer opening tag is not counted (and the cost stays linear)
_JSX_WINDOW = 2000


def _jsx_call_end(text: str, i: int, components: frozenset[str], closers: dict[str, int]) -> int | None:
    """Index after the component name of the JSX opening tag whose `<` is at `i`, or None when it is no such tag."""
    if i and (text[i - 1].isalnum() or text[i - 1] in "_$.<"):
        return None  # a type argument (`Array<Foo>`) or a comparison
    m = _JSX_OPEN.match(text, i)
    if m is None:
        return None
    name = m.group(1)
    head, dot, _ = name.partition(".")
    if not name.rpartition(".")[2][0].isupper() or head + dot not in components:
        return None
    window = text[m.end() : m.end() + _JSX_WINDOW]
    return m.end() if _jsx_opens_element(window, closers.get(name, -1) > i) else None


def _jsx_skip(text: str, i: int) -> int:
    """Index of the first character at or after `i` that is not space or a comment."""
    m = _JSX_SPACE.match(text, i)
    return m.end() if m else i


def _jsx_opens_element(text: str, has_closer: bool) -> bool:
    """Whether `text`, what follows a tag name, is well-formed attributes ending in `/>`, or in `>` when a closing
    tag exists."""
    i = 0
    if text.startswith("<"):  # a TSX type argument: `<Select<Row> ...>`
        depth = 0
        for i, ch in enumerate(text[:200]):
            depth += (ch == "<") - (ch == ">" and text[i - 1] != "=")
            if not depth:
                break
        if depth:
            return False
        i += 1
    while True:
        start = i
        i = _jsx_skip(text, i)
        if text.startswith("/>", i):
            return True
        if text.startswith(">", i):
            return has_closer
        if text.startswith("{", i):  # a spread
            i = _js_hole_end(text, i + 1) + 1
        elif i > start and (attr := _JSX_ATTRIBUTE.match(text, i)):
            i = _jsx_skip(text, attr.end())
            if not text.startswith("=", i):
                i = attr.end()
                continue
            i = _jsx_skip(text, i + 1)
            if text.startswith("{", i):
                i = _js_hole_end(text, i + 1) + 1
            elif text.startswith(("'", '"'), i):
                end = text.find(text[i], i + 1)
                if end < 0:
                    return False
                i = end + 1
            else:
                return False
        else:
            return False


def _js_code_only(text: str) -> str:
    """`text` without comments, regexes and string contents; a string keeps `"."` when it is a relative specifier."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            out.append(" ")
        elif ch in "'\"":
            end = _js_skip_quoted(text, i)
            out.append('"."' if text.startswith(".", i + 1) else '"p"')
            i = end
        elif ch == "/" and not _js_self_close(text, i) and (rx := _js_regex_end(text, i)) is not None:
            out.append('""')
            i = rx
        elif ch == "`":
            i, newlines, _ = _js_template(text, i, [])
            out.append('""' + "\n" * newlines)
        else:
            # a run of chars no branch above starts at is copied as one piece (it was one char per turn)
            plain = _JS_SPECIAL.search(text, i + 1)
            end = n if plain is None else plain.start()
            out.append(text[i:end])
            i = end
    return "".join(out)


_JS_IMPORT_CLAUSE = re.compile(r"""\bimport\b([^;'"()=]{1,2000}?)\bfrom\s{0,20}"(.)\"""")
_JS_REQUIRE = re.compile(
    rf"""\b(?:const|let|var)\s+(\{{[^{{}}]{{0,2000}}\}}|{_NAME})\s*=\s*require\s*\(\s*"(.)"\s*\)"""
)
_JS_DECLARATION = re.compile(rf"(?<![.$\w])(?:function\b\s*\*?|class\b)\s*({_NAME})")
_JS_VARIABLE = re.compile(rf"(?<![.$\w])(?:const|let|var)\s+({_NAME}|[\{{\[])")
_JS_VALUE = re.compile(r"(?:\s*:[^=;\n]{0,200})?\s*=(?![=>])\s*(?:async\b\s*)?")
# A value that is a component: a function, a class or a component wrapper (`memo(`, `styled.div`...)
_JS_COMPONENT_VALUE = re.compile(rf"(?:function|class)\b|{_NAME}\s*=>|(?:React\.)?(?:memo|forwardRef|lazy)\b|styled\b")
_JS_ARROW_TAIL = re.compile(r"\s*(?::[^;={}()]{0,200})?\s*(?:=>|\{)")
_JS_ARROW = re.compile(r"\s*(?::[^;={}()]{0,200})?\s*=>")
_JS_NEXT_DECLARATOR = re.compile(rf",\s*({_NAME})\s*=(?![=>])")  # `let a = 1, Icon = a`
_JS_BARE_PARAMETER = re.compile(rf"(?<![.$\w:])({_NAME})\s*=>")
_JS_BINDING = re.compile(rf"(?:(?<=[(\[{{,])|(?<=\.\.\.)|(?<=:))\s*({_NAME})(?=\s*[,)\]}}=:?])")
_JS_TYPED_BINDING = re.compile(rf"(?:(?<=[(,])|(?<=\.\.\.))\s*({_NAME})")
_JS_FUNCTION_HEAD = re.compile(rf"\bfunction\b\s*\*?\s*(?:{_NAME})?\s*(?:<[^()]{{0,200}}>)?\s*$")
_JS_CONTROL_HEAD = re.compile(r"\b(?:if|while|switch|for|with)\s*$")


_JS_BRACKET_RE = re.compile(r"[()\[\]{}]")


def _js_bracket_pairs(code: str) -> dict[int, int]:
    """Each opening bracket's index -> its closing bracket's, in one pass."""
    pairs: dict[int, int] = {}
    stack: list[int] = []
    for m in _JS_BRACKET_RE.finditer(code):
        i = m.start()
        if code[i] in _OPEN:
            stack.append(i)
        elif stack:
            pairs[stack.pop()] = i
    return pairs


def _js_pattern_names(code: str, i: int, end: int) -> set[str]:
    """The names a parameter list or destructuring pattern `code[i:end+1]` may bind. Over-reads (a type name inside
    braces) on purpose: a name taken as bound only loses an edge."""
    part = code[i : end + 1]
    if part.startswith("("):  # `(a: A, B)` binds `a` and `B`; `({ icon: Icon })` binds `Icon`
        names = {m.group(1) for m in _JS_TYPED_BINDING.finditer(part)}
        for brace in re.finditer(r"[\{\[][^{}\[\]]{0,2000}[\}\]]", part):
            names.update(m.group(1) for m in _JS_BINDING.finditer(brace.group(0)))
        return names
    return {m.group(1) for m in _JS_BINDING.finditer(part)}


def jsx_component_names(code: str) -> frozenset[str]:
    """The names a JSX tag in this JS/TS file may call: `Name` for `<Name>`, `Name.` for `<Name.Part>`.

    Positive evidence only: imported (or required), or declared as a function, class or component value; minus every
    name the file also binds as a parameter, destructured target or other variable. File-wide, so a unit sees the
    module's and its outer functions' bindings. A dotted tag's head must be declared here or come from a relative
    path (`<ui.Button>` of a package is that package's)."""
    if "/>" not in code and "</" not in code:
        return frozenset()
    code = _js_code_only(code)
    bare: set[str] = set()
    heads: set[str] = set()
    bound: set[str] = set()
    for m in _JS_IMPORT_CLAUSE.finditer(code):
        clause = m.group(1).strip()
        if clause.startswith("type "):
            continue
        for item in clause.replace("{", ",").replace("}", ",").split(","):
            words = item.split()
            if not words or words[0] == "type":
                continue
            if words[0] != "*":
                bare.add(words[-1])
            if m.group(2) == ".":
                heads.add(words[-1])
    required: set[int] = set()
    for m in _JS_REQUIRE.finditer(code):
        required.add(m.start())
        for item in m.group(1).strip("{}").split(","):
            name = item.partition("=")[0].rpartition(":")[2].strip()
            bare.add(name)
            if m.group(2) == ".":
                heads.add(name)
    for m in _JS_DECLARATION.finditer(code):
        bare.add(m.group(1))
        heads.add(m.group(1))
    pairs = _js_bracket_pairs(code)
    for m in _JS_VARIABLE.finditer(code):
        if m.start() in required:
            continue
        name = m.group(1)
        if name in ("{", "["):
            start = m.start(1)
            bound.update(_js_pattern_names(code, start, pairs.get(start, start)))
            continue
        value = _JS_VALUE.match(code, m.end())
        component = False
        if value:
            at = value.end()
            if code.startswith("(", at):
                component = at in pairs and _JS_ARROW.match(code, pairs[at] + 1) is not None
            else:
                component = _JS_COMPONENT_VALUE.match(code, at) is not None
        if component:
            bare.add(name)
            heads.add(name)
        else:
            bound.add(name)
    for start, end in pairs.items():
        if code[start] != "(":
            continue
        before = code[max(0, start - 300) : start]
        if _JS_CONTROL_HEAD.search(before):
            continue
        if _JS_FUNCTION_HEAD.search(before) or _JS_ARROW_TAIL.match(code, end + 1):
            bound.update(_js_pattern_names(code, start, end))
    for pattern in (_JS_BARE_PARAMETER, _JS_NEXT_DECLARATOR):
        bound.update(m.group(1) for m in pattern.finditer(code))
    return frozenset(bare - bound) | frozenset(name + "." for name in heads - bound)


# ----------------------------------------------------------------------------- Python


def _py_prefix(text: str, i: int) -> tuple[int, bool] | None:
    """`(quote_index, is_fstring)` when a string literal (with an optional r/b/f/u prefix) starts at `i`."""
    if i > 0 and (text[i - 1].isalnum() or text[i - 1] == "_"):
        return None
    j = i
    while j < len(text) and j - i < 2 and text[j] in "rRbBfFuU":
        j += 1
    if j < len(text) and text[j] in "'\"":
        return j, "f" in text[i:j].lower()
    return None


def _py_quote(text: str, q: int) -> str:
    ch = text[q]
    return ch * 3 if text.startswith(ch * 3, q) else ch


_PY_FSTRING_CANDIDATE_RE = re.compile(r"""[fF][rRbBuU]?['"]|[rRbBuU][fF]['"]""")
_PY_NOTABLE_RE = re.compile(r"""[#'"]""")
_PY_PLAIN_JUMP_RE = {
    "'": re.compile(r"[\\'\n]"),
    '"': re.compile(r'[\\"\n]'),
    "'''": re.compile(r"\\|'''"),
    '"""': re.compile(r'\\|"""'),
}


def _py_plain_end(text: str, q: int) -> int:
    """Index after the plain string whose opening quote is at `q`."""
    quote = _py_quote(text, q)
    jump = _PY_PLAIN_JUMP_RE[quote]
    j = q + len(quote)
    n = len(text)
    while j < n:
        m = jump.search(text, j)
        if m is None:
            return n
        pos = m.start()
        ch = text[pos]
        if ch == "\\":
            j = pos + 2
            continue
        if ch == "\n":
            return pos
        return m.end()
    return j


def _py_expression_ends(text: str, i: int) -> bool:
    """Whether a top-level `!` conversion, `:` format spec or `=` debug marker at `i` ends a hole's expression."""
    ch = text[i]
    if ch == "!":
        return not text.startswith("!=", i)
    if ch == "=":
        return not text.startswith("==", i) and text[i - 1] not in "=!<>"
    return ch == ":"


def _py_hole_end(text: str, i: int, quote: str) -> tuple[int, int]:
    """`(expression_end, hole_end)` for an f-string hole whose expression starts at `i`: the expression ends at a
    top-level `!` conversion, `:` format spec or `=` debug marker; `hole_end` is just past the closing `}`."""
    depth, expr_end = 0, -1
    while i < len(text):
        ch = text[i]
        if text.startswith(quote, i):
            return (i if expr_end < 0 else expr_end), i  # unterminated hole: the literal ends here
        if ch in "'\"rRbBfFuU" and (pre := _py_prefix(text, i)):
            i = _py_string_end(text, *pre)
            continue
        if ch in _OPEN:
            depth += 1
        elif ch in _CLOSE:
            if depth == 0:
                return (i if expr_end < 0 else expr_end), i + 1
            depth -= 1
        elif depth == 0 and expr_end < 0 and _py_expression_ends(text, i):
            expr_end = i
        i += 1
    return (len(text) if expr_end < 0 else expr_end), len(text)


def _py_fstring(text: str, q: int, holes: list[str]) -> tuple[int, int]:
    """Walk the f-string whose opening quote is at `q`; append each hole's expression to `holes`.
    Returns `(end_index, newline_count)`."""
    quote = _py_quote(text, q)
    j, newlines = q + len(quote), 0
    while j < len(text):
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if text.startswith(quote, j):
            return j + len(quote), newlines
        if ch == "\n":
            if len(quote) == 1:
                return j, newlines
            newlines += 1
        elif ch == "{":
            if text.startswith("{{", j):
                j += 2
                continue
            start = j + 1
            expr_end, end = _py_hole_end(text, start, quote)
            holes.append(text[start:expr_end])
            newlines += text.count("\n", start, end)
            # a format spec may hold nested holes (`{x:{width}}`); they name values, not calls worth a scan
            j = end
            continue
        j += 1
    return j, newlines


def _py_string_end(text: str, q: int, fstring: bool) -> int:
    return _py_fstring(text, q, [])[0] if fstring else _py_plain_end(text, q)


def expose_python_holes(text: str) -> str:
    """`text` with every f-string replaced by `""` plus its hole expressions, as `+(expr)` terms."""
    if "{" not in text or _PY_FSTRING_CANDIDATE_RE.search(text) is None:
        return text
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        m = _PY_NOTABLE_RE.search(text, i)
        if m is None:
            out.append(text[i:])
            break
        pos = m.start()
        if text[pos] == "#":
            end = text.find("\n", pos)
            end = n if end < 0 else end
            out.append(text[i:end])
            i = end
            continue
        # Quote at `pos`: walk back up to 2 valid string-prefix characters.
        p = pos
        while p > i and pos - p < 2 and text[p - 1] in "rRbBfFuU":
            p -= 1
        if p > 0 and (text[p - 1].isalnum() or text[p - 1] == "_"):
            out.append(text[i : pos + 1])
            i = pos + 1
            continue
        if p > i:
            out.append(text[i:p])
        if "f" in text[p:pos].lower():
            holes: list[str] = []
            end, newlines = _py_fstring(text, pos, holes)
            out.append(_holes_term(holes, newlines, expose_python_holes))
        else:
            end = _py_plain_end(text, pos)
            out.append(text[p:end])
        i = end
    return "".join(out)


# ----------------------------------------------------------------------------- `#{...}`, `\(...)`, `${...}` (#3641)

# Which opener starts a hole, by language. Which quote forms interpolate is decided in `_hole_opener`.
_STRING_HOLES = {
    "ruby": "#{",
    "crystal": "#{",
    "swift": "\\(",
    "kotlin": "${",
    "scala": "${",
    "dart": "${",
    "groovy": "${",
}
STRING_HOLE_LANGS = frozenset(_STRING_HOLES)
_HASH_COMMENT_LANGS = ("ruby", "crystal")
_TRIPLE_QUOTE_LANGS = ("swift", "kotlin", "scala", "dart", "groovy")
_SLASH_REGEX_LANGS = ("ruby", "crystal", "groovy")
_SLASH_REGEX_KEYWORDS = frozenset({"if", "unless", "when", "while", "until", "and", "or", "not", "return", "case"})
# After one of these and a blank (an operator), or after one of these words, ruby / crystal expect a value, so a `/`
# opens a regex. On top of `_value_position`, which groovy and the hole walkers share.
_RB_REGEX_OPERATORS = frozenset("<>+-*^%")
_RB_REGEX_KEYWORDS = frozenset({"then", "else", "elsif", "in", "do", "begin"})
# Words before a blank that are values or definitions, never a paren-less command taking an argument.
_RB_NOT_COMMANDS = frozenset({"alias", "def", "end", "false", "nil", "self", "true", "undef", "__FILE__", "__LINE__"})
# What may follow a regex's flags. A `/` read as a closer but followed by anything else was division (or a path).
_RB_REGEX_FOLLOWS_RE = re.compile(
    r"(?:[ \t]*(?:\r?$|[).,\]};?:{]|&&|\|\||=[=~]|![=~]|(?:if|unless|while|until|then|else|end|do|and|or)\b)|[ \t]+#(?!\{))",
    re.M,
)
# A regex spanning lines is looked for this far only (a bound on the walk).
_MAX_REGEX_SPAN = 2000
# `<<~SQL`, `<<-'END'`, `<<EOF` (not the append `a << b`): a ruby/crystal heredoc opener. Its body is left to the
# literal shield.
_HEREDOC_OPEN_RE = re.compile(r"""<<(?:[~-]['"`]?|['"`]|(?=[A-Z]))([A-Za-z_]\w{0,60})['"`]?""")
_PERCENT_OPEN_RE = re.compile(r"%[qQwWiIrsx]?([(\[{<|/])")
# The only characters at which the walk below can act; everything between two of them is copied in one step.
_NOTABLE_RE = re.compile("[\"'`#/%?$<=\n]")
# Strings nested inside holes of strings, beyond this, are not read (a bound on recursion).
_MAX_NESTING = 8


def _hole_opener(text: str, i: int, lang: str, quote: str) -> str:
    """The hole opener of the literal whose quote is at `i`, or "" when that literal does not interpolate."""
    prev = text[i - 1] if i else ""
    if lang != "dart" and quote[0] != '"':  # only dart interpolates a single-quoted string
        return ""
    if lang == "scala":  # only `s"..."`, `f"..."` and custom interpolators: an identifier right before the quote
        return "${" if prev.isalnum() or prev == "_" else ""
    if lang == "dart" and prev == "r" and (i < 2 or not (text[i - 2].isalnum() or text[i - 2] == "_")):
        return ""  # a raw string
    return _STRING_HOLES[lang]


def _quote_at(text: str, i: int, lang: str) -> str:
    q = text[i]
    return q * 3 if lang in _TRIPLE_QUOTE_LANGS and text.startswith(q * 3, i) else q


def _literal(
    text: str, i: int, lang: str, holes: list[str], nesting: int = 0, multiline: bool = False
) -> tuple[int, int] | None:
    """Walk the quoted literal at `i`; append each hole's expression to `holes`. Returns `(end_index, newlines
    outside holes)`, or None when it does not close or holds a hole that cannot be read. `multiline` lets a
    one-character quote span lines (ruby / crystal)."""
    quote = _quote_at(text, i, lang)
    opener = _hole_opener(text, i, lang, quote)
    escapes = not (len(quote) == 3 and lang in ("kotlin", "scala"))  # their triple-quoted strings are raw
    j, newlines, n = i + len(quote), 0, len(text)
    while j < n:
        if lang == "scala" and opener and text.startswith("$$", j):  # a literal `$`, never the start of a hole
            j += 2
            continue
        if opener and text.startswith(opener, j):
            end = _hole_close(text, j + len(opener), lang, len(quote) == 3 or multiline, nesting + 1)
            if end is None:
                return None
            holes.append(text[j + len(opener) : end])
            j = end + 1
            continue
        ch = text[j]
        if ch == "\\" and escapes:
            newlines += text.startswith("\n", j + 1)  # a line continuation still counts as a line
            j += 2
            continue
        if text.startswith(quote, j):
            return j + len(quote), newlines
        if ch == "\n":
            if (
                len(quote) == 1 and not multiline
            ):  # one line only: a quote left open must not pair with one further down
                return None
            newlines += 1
        j += 1
    return None


def _hole_close(text: str, i: int, lang: str, multiline: bool, nesting: int) -> int | None:
    """Index of the `}` / `)` closing a hole whose expression starts at `i`, or None when it cannot be read. One
    forward pass: a string, comment or regex inside the hole is stepped over whole (it may hold a bracket), and
    one that does not close ends the attempt instead of being rescanned."""
    depth, n = 0, len(text)
    if nesting > _MAX_NESTING:
        return None
    while i < n:
        ch = text[i]
        if ch == "\n" and not multiline:
            return None
        if ch in "'\"":
            if not multiline and len(_quote_at(text, i, lang)) == 3:
                return None
            found = _literal(text, i, lang, [], nesting, multiline and lang in _HASH_COMMENT_LANGS)
            if found is None:
                return None
            i = found[0]
            continue
        if ch in "/?$%`" and (skipped := _skip_unread(text, i, lang)) is not None:
            i = skipped
            continue
        if ch in _OPEN:
            depth += 1
        elif ch in _CLOSE:
            if depth == 0:
                return i
            depth -= 1
        i += 1
    return None


def _line_end(text: str, i: int) -> int:
    end = text.find("\n", i)
    return len(text) if end < 0 else end


def _value_position(text: str, i: int) -> bool:
    """Whether a value (so a `/regex/` or `%literal`, not an operator) is expected at `i`."""
    k = i
    while k > 0 and text[k - 1] in " \t":
        k -= 1
    if k == 0 or text[k - 1] in "\n(,=[!&|?{};~:":
        return True
    start = k
    while start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
        start -= 1
    return text[start:k] in _SLASH_REGEX_KEYWORDS


def _delimited_end(text: str, i: int, opener: str) -> int:
    """Index after the `%w[...]`-style literal whose delimiter `opener` is at `i` (brackets nest). An unclosed one
    runs to the end of the text, so it is never scanned twice."""
    closer = {"(": ")", "[": "]", "{": "}", "<": ">"}.get(opener, opener)
    depth, j = 0, i + 1
    while j < len(text):
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == closer:
            if depth == 0:
                return j + 1
            depth -= 1
        elif ch == opener:
            depth += 1
        j += 1
    return len(text)


def _skip_unread(text: str, i: int, lang: str) -> int | None:
    """Index after a span copied through untouched at `i` (comment, regex, `%literal`, char literal), or None."""
    ch = text[i]
    if lang in _HASH_COMMENT_LANGS:
        if ch == "#":
            return _line_end(text, i)
        if ch == "=" and text.startswith("=begin", i) and (i == 0 or text[i - 1] == "\n"):
            end = text.find("\n=end", i)
            return len(text) if end < 0 else _line_end(text, end + 1)
        if ch == "$" and text[i + 1 : i + 2] in ('"', "'", "`"):  # the `$'` global
            return i + 2
        # the `?"` / `?}` character, not a ternary: a delimiter follows it
        after = text[i + 2 : i + 3]
        if ch == "?" and text[i + 1 : i + 2] in tuple("\"'`()[]{}") and after in ("", *" )]},\n.;:"):
            return i + 2
        if ch == "%" and (m := _PERCENT_OPEN_RE.match(text, i)) and _value_position(text, i):
            return _delimited_end(text, m.start(1), m.group(1))
    else:
        if text.startswith("//", i):
            return _line_end(text, i)
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            return len(text) if end < 0 else end + 2
        if lang == "swift" and ch == "#" and text[i + 1 : i + 2] == '"':  # `#"..."#`: its holes are `\#(`
            end = text.find('"#', i + 2)
            return len(text) if end < 0 else end + 2
    if lang == "groovy" and text.startswith("$/", i):  # a dollar-slashy string
        end = text.find("/$", i + 2)
        return len(text) if end < 0 else end + 2
    if ch == "`":  # a command literal or a quoted identifier
        end = text.find("`", i + 1, _line_end(text, i))
        return None if end < 0 else end + 1
    slash_regex = ch == "/" and lang in _SLASH_REGEX_LANGS and text[i + 1 : i + 2] not in ("", " ", "=", "\n")
    if slash_regex and _value_position(text, i):
        j, stop = i + 1, _line_end(text, i)
        while j < stop and text[j] != "/":
            j += 2 if text[j] == "\\" else 1
        return j + 1 if j < stop else stop  # unclosed: the rest of the line is copied, once
    return None


def _heredoc_bodies_end(text: str, i: int, tags: list[str]) -> int:
    """Index after the last terminator line of the heredocs `tags`, whose first body line starts at `i`."""
    for tag in tags:
        while i < len(text):
            end = _line_end(text, i)
            line, i = text[i:end], end + 1
            if line.strip() == tag:
                break
    return min(i, len(text))


# ----------------------------------------------------------------------------- ruby / crystal literal text (#10123)

_NON_INTERPOLATING_PERCENT = frozenset("qwis")


def _closes_a_string(text: str, end: int) -> bool:
    """Whether the quote ending at `end` can be the closer of a string opened on an earlier line: the rest of its line
    then pairs up, leaving an even count. An odd one means it opens a later string, and the opener was misread (a quote
    the comment strip left open, or one inside a literal this walker does not read)."""
    return text[end : _line_end(text, end)].replace("\\" + text[end - 1], "").count(text[end - 1]) % 2 == 0


def _spaced_percent(text: str, i: int) -> bool:
    """Whether the `%(` at `i` follows a space and no `def`: `io << %(..)` and `puts %w[..]` are literals (modulo
    is written `a % (b)` or `a%(b)`)."""
    return text[i - 1 : i] in (" ", "\t") and not text[max(0, i - 8) : i].rstrip().endswith("def")


def _heredoc_terminators(text: str) -> dict[str, list[tuple[int, int]]]:
    """Each stripped line of `text` -> the (start, end) of every line reading so, in order. Built once, so a
    heredoc whose terminator is missing costs a lookup, not a scan of the rest of the text."""
    lines: dict[str, list[tuple[int, int]]] = {}
    start = 0
    for line in text.split("\n"):
        lines.setdefault(line.strip(), []).append((start, start + len(line)))
        start += len(line) + 1
    return lines


def _hole_spans(text: str, i: int, end: int) -> list[tuple[int, int]]:
    """The (start, end) of each `#{...}` expression of the interpolating literal text `text[i:end]`. The first hole
    that does not close ends the search: that can only miss a call, and a run of them is not rescanned."""
    body, spans, j = text[i:end], [], 0
    while (j := body.find("#{", j)) >= 0:
        k = j
        while k and body[k - 1] == "\\":
            k -= 1
        if (j - k) % 2:  # `\#{` is text
            j += 2
            continue
        close = _hole_close(body, j + 2, "ruby", True, 1)
        if close is None:
            break
        spans.append((i + j + 2, i + close))
        j = close + 1
    return spans


def _body_holes(text: str, i: int, end: int) -> list[str]:
    """The expressions at `_hole_spans`."""
    return [text[a:b] for a, b in _hole_spans(text, i, end)]


def _slash_regex_end(text: str, i: int, stop: int) -> tuple[int | None, int]:
    """`(index after the closing `/` and flags, index of that `/`)` of the regex opening at `i`, looked for before
    `stop`. The first is None when it does not close there; the second is then `stop`. A `/` in a `[...]` class or in
    a hole does not close it."""
    j, in_class = i + 1, False
    while j < stop:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if text.startswith("#{", j):
            close = _hole_close(text, j + 2, "ruby", False, 1)
            if close is None:
                break
            j = close + 1
            continue
        if ch == "[":
            in_class = True
        elif ch == "]":
            in_class = False
        elif ch == "/" and not in_class:
            slash, j = j, j + 1
            while j < len(text) and text[j] in "imxouesn":
                j += 1
            return j, slash
        j += 1
    return None, stop


def _word_before(text: str, i: int) -> tuple[str, int]:
    """The word (`?` / `!` included) ending before the blanks at `i`, and where it starts."""
    end = i
    while end and text[end - 1] in " \t":
        end -= 1
    start = end - 1 if end and text[end - 1] in "?!" else end
    while start and (text[start - 1].isalnum() or text[start - 1] == "_"):
        start -= 1
    return text[start:end], start


def _after_operator(text: str, i: int) -> bool:
    """Whether the `/` at `i` follows a binary operator or a keyword that takes a value, with a blank between."""
    if text[i - 1 : i] not in (" ", "\t"):
        return False
    k = i
    while k and text[k - 1] in " \t":
        k -= 1
    return text[k - 1 : k] in _RB_REGEX_OPERATORS or _word_before(text, i)[0] in _RB_REGEX_KEYWORDS


def _command_argument(text: str, i: int) -> bool:
    """Whether the `/` at `i` can open the first argument of a paren-less call (`puts /re/`): a blank before it and
    a method name before that. Ruby reads this as a regex unless the name is a local variable, which is why the
    closer is checked too (`_RB_REGEX_FOLLOWS_RE`)."""
    if text[i - 1 : i] not in (" ", "\t"):
        return False
    word, start = _word_before(text, i)
    if not word or not (word[0].islower() or word[0] == "_") or word in _RB_NOT_COMMANDS:
        return False
    if text[start - 1 : start] in ("@", "$", ":"):  # a variable or a symbol
        return False
    return _word_before(text, start)[0] != "def"


def _command_or_operator(text: str, i: int) -> bool:
    """Whether the `/` at `i` follows a binary operator, or opens the first argument of a paren-less call."""
    return _after_operator(text, i) or _command_argument(text, i)


def _may_span_lines(text: str, i: int) -> bool:
    """Whether a regex opening at `i` may span lines: right after `=`, `(`, `,`, `[` or `=~` (spaced or not), or as
    an unspaced command argument or after an operator / `then` / `else` (#10123). The closer is checked by the caller."""
    k = i
    while k and text[k - 1] in " \t":
        k -= 1
    if text[k - 1 : k] in ("=", "(", ",", "[", "~"):
        return True
    return text[i + 1 : i + 2] not in (" ", "\t", "\r", "\n", "") and (
        _after_operator(text, i) or _command_argument(text, i)
    )


# (start, end, holes) of a literal; `holes` is None for a comment
def _heredoc_opener(m: re.Match[str], lang: str) -> bool | None:
    """Whether the heredoc opener `m` interpolates, or None when it is no opener (an unclosed quote; a Crystal
    heredoc is `<<-` only)."""
    opener = m.group(0)
    quote = next((q for q in "'\"`" if q in opener), "")
    if (quote and not opener.endswith(quote)) or not (lang == "ruby" or opener.startswith("<<-")):
        return None
    return quote != "'"


_Record = Callable[[int, int, list[tuple[int, int]] | None], None]


def blank_literal_text(text: str, lang: str, record: _Record | None = None) -> str:
    """`text` (a ruby or crystal unit; any other language is returned as is) with its literal text blanked where the
    literal shield reads it as code (#10123): heredoc bodies, `%literals`, `/regex/` and quoted strings that span
    lines. Each becomes `""` followed by its interpolation holes, which are code; the line count is kept. A regex
    is also read as a command argument (`puts /re/`) and after an operator or `then` / `else` / `in` / `do`.

    A literal that never closes (or a heredoc with no terminator line) is left as it is, so a misread opener
    (`a <<B`, a stray `/`) cannot blank real code. A command-argument regex that spans lines is left. Linear: a failed
    opener is not retried.

    `record` is told every literal and comment the walk recognises (`import_view`); it does not change the result."""
    if lang not in _HASH_COMMENT_LANGS:
        return text
    out: list[str] = []
    # heredocs of this line: (tag, interpolates, index of opener in `out`; None when it is spelled in a string's hole)
    pending: list[tuple[str, bool, int | None]] = []
    terminators: dict[str, list[tuple[int, int]]] | None = None
    dead_quotes: dict[str, int] = {}
    dead_percent: set[str] = set()
    dead_regex = dead_span = 0
    i, n = 0, len(text)

    def blanked(start: int, end: int, holes: list[str]) -> str:
        newlines = text.count("\n", start, end) - sum(h.count("\n") for h in holes)
        return _holes_term(holes, newlines, lambda h: blank_literal_text(h, lang))

    while i < n:
        notable = _NOTABLE_RE.search(text, i)
        if notable is None:
            out.append(text[i:])
            break
        out.append(text[i : notable.start()])
        i = notable.start()
        ch = text[i]
        if ch == "\n" and pending:
            out.append("\n")
            i += 1
            if terminators is None:
                terminators = _heredoc_terminators(text)
            for tag, interpolates, slot in pending:
                found = terminators.get(tag, [])
                k = bisect.bisect_left(found, (i, 0))
                if k == len(found):
                    break  # no terminator: this heredoc and the ones after it stay as written
                start, end = found[k]
                spans = _hole_spans(text, i, start) if interpolates else []
                if record:
                    record(i, start, spans)
                holes = [text[a:b] for a, b in spans]
                if slot is not None:
                    out[slot] = '""'
                out.extend(f"+({blank_literal_text(h, lang)})" for h in holes)
                out.append("\n" * (text.count("\n", i, end) - sum(h.count("\n") for h in holes)))
                i = end
                if text.startswith("\n", i):
                    out.append("\n")
                    i += 1
            pending = []
            continue
        if (
            ch == "<"
            and (m := _HEREDOC_OPEN_RE.match(text, i))
            and (opener_interpolates := _heredoc_opener(m, lang)) is not None
        ):
            pending.append((m.group(1), opener_interpolates, len(out)))
            out.append(m.group(0))
            i = m.end()
            continue
        if (
            ch == "%"
            and (m := _PERCENT_OPEN_RE.match(text, i))
            and (_value_position(text, i) or (m.group(1) in "([{<" and _spaced_percent(text, i)))
        ):
            opener = m.group(1)
            if opener not in dead_percent:
                end = _delimited_end(text, m.start(1), opener)
                closer = {"(": ")", "[": "]", "{": "}", "<": ">"}.get(opener, opener)
                if end <= n and end - 1 > m.start(1) and text[end - 1] == closer:
                    kind = text[i + 1 : m.start(1)]
                    spans = [] if kind in _NON_INTERPOLATING_PERCENT else _hole_spans(text, m.end(), end - 1)
                    if record:
                        record(i, end, spans)
                    out.append(blanked(i, end, [text[a:b] for a, b in spans]))
                    i = end
                    continue
                dead_percent.add(opener)
            out.append(ch)
            i += 1
            continue
        # not `:/` (the symbol), `}/` or `/=`
        # not `:/` (the symbol), `}/`, or `/=` (op-assign) unless `/=x` follows a command or operator with no blank
        # after the `=` (#10123): `puts /=require "x"/` is a regex, `x /= 2` is not. The closer is checked below.
        if (
            ch == "/"
            and text[i + 1 : i + 2] != ""
            and text[i - 1 : i] not in (":", "}")
            and (
                text[i + 1] != "="
                or (text[i + 2 : i + 3] not in (" ", "\t", "\r", "\n", "") and _command_or_operator(text, i))
            )
        ):
            regex_end = None
            if i >= dead_regex and text[i + 1] not in " \r\n":
                value = _value_position(text, i)
                if value or _after_operator(text, i) or _command_argument(text, i):
                    regex_end = _slash_regex_end(text, i, _line_end(text, i))[0]
                    if regex_end is None:
                        dead_regex = _line_end(text, i)
                    elif not value and not _RB_REGEX_FOLLOWS_RE.match(text, regex_end):
                        regex_end = None
            if regex_end is None and i >= dead_span and _may_span_lines(text, i):
                regex_end, slash = _slash_regex_end(text, i, min(n, i + _MAX_REGEX_SPAN))
                if regex_end is None or not _RB_REGEX_FOLLOWS_RE.match(text, regex_end):
                    regex_end, dead_span = None, slash  # no other opener before there is tried
            if regex_end is not None:
                if record:
                    record(i, regex_end, _hole_spans(text, i + 1, regex_end))
                out.append(blanked(i, regex_end, _body_holes(text, i + 1, regex_end)))
                i = regex_end
                continue
        skipped = _skip_unread(text, i, lang)
        if skipped is not None:
            # `#` and `=begin` are comments; `$'`, `?"` and an unclosed `/` are not recorded
            if record and ch in "#=`":
                record(i, skipped, _hole_spans(text, i + 1, skipped - 1) if ch == "`" else None)
            # #10128: `$'` or `?"` is no string opener, but the literal shield pairs its quote with a later one
            quote_name = lang == "ruby" and ch in "$?" and text[i + 1 : i + 2] in ("'", '"', "`")
            out.append(ch + "_" if quote_name else text[i:skipped])
            i = skipped
            continue
        if ch in "'\"`" and i >= dead_quotes.get(ch, 0):
            multiline = lang == "ruby" or ch != "'"  # crystal's `'` is a one-line char literal
            holes = []
            found_end = _literal(text, i, lang, holes, multiline=multiline)
            if found_end is None:
                dead_quotes[ch] = n if multiline else _line_end(text, i)
            else:
                end = found_end[0]
                spans_lines = "\n" in text[i:end]
                # a one-line string is the shield's (and `expose_string_holes`') to read. A refused opener is copied
                # alone, so the quote it paired with is read next, as the opener it is
                if not spans_lines or _closes_a_string(text, end):
                    if record:
                        record(i, end, [] if ch == "'" else _hole_spans(text, i + 1, end - 1))
                    shown = text[i:end]
                    if not spans_lines and ch != "'":  # `"#{ f(<<~A) }"`: its body follows this line (#10123)
                        cuts = [
                            hm
                            for a, b in _hole_spans(text, i + 1, end - 1)
                            for hm in _HEREDOC_OPEN_RE.finditer(text, a, b)
                            if _heredoc_opener(hm, lang) is not None
                        ]
                        for hm in cuts:
                            pending.append((hm.group(1), bool(_heredoc_opener(hm, lang)), None))
                        for hm in reversed(cuts):  # the opener is dropped: its body is blanked at the next newline
                            shown = shown[: hm.start() - i] + '""' + shown[hm.end() - i :]
                    out.append(blanked(i, end, holes) if spans_lines else shown)
                    i = end
                    continue
        out.append(ch)
        i += 1
    return "".join(out)


_END_MARKER_RE = re.compile(r"^__END__\r?$", re.M)


def import_view(text: str, lang: str) -> tuple[str, Callable[[int], bool]]:
    """`text` (a ruby or crystal file) as the import scan reads it (#10123), and a test for whether a position is
    literal text. Comments and everything after a code `__END__` line are blanked (offsets and lines are kept). Strings
    stay, because they are the import paths: a match is rejected only when its KEYWORD is inside a literal. Code in a
    `#{...}` hole is not. What the walk cannot read (an unclosed literal) is not marked, so its imports are kept."""
    literals: list[tuple[int, int]] = []
    comments: list[tuple[int, int]] = []

    def walk(unit: str, offset: int) -> None:
        def record(start: int, end: int, holes: list[tuple[int, int]] | None) -> None:
            if holes is None:
                comments.append((offset + start, offset + end))
                return
            for a, b in holes:
                literals.append((offset + start, offset + a))
                start = b
                walk(unit[a:b], offset + a)
            literals.append((offset + start, offset + end))

        blank_literal_text(unit, lang, record)

    walk(text, 0)
    literals.sort()

    def in_literal(pos: int) -> bool:
        k = bisect.bisect_right(literals, (pos, len(text))) - 1
        return k >= 0 and pos < literals[k][1]

    if lang == "ruby":
        marker = next((m for m in _END_MARKER_RE.finditer(text) if not in_literal(m.start())), None)
        if marker:
            comments.append((marker.start(), len(text)))
    out: list[str] = []
    copied = 0
    for start, end in sorted(comments):
        if end > copied:
            start = max(start, copied)
            out.append(text[copied:start])
            out.append(re.sub(r"[^\n]", " ", text[start:end]))
            copied = end
    out.append(text[copied:])
    return "".join(out), in_literal


def expose_string_holes(text: str, lang: str) -> str:
    """`text` with every interpolating literal that holds a hole replaced by `""` plus its hole expressions, for
    the languages of `_STRING_HOLES`. Heredocs, `%literals`, regexes and unterminated strings are copied through.

    Linear: after a quote fails to close, later quotes of the same kind are not tried again before the end of its
    line (the end of the text for a triple quote). That can only miss a call, never add one."""
    if _STRING_HOLES[lang] not in text:
        return text
    out: list[str] = []
    heredocs: list[str] = []
    dead: dict[str, int] = {}
    i, n = 0, len(text)
    while i < n:
        notable = _NOTABLE_RE.search(text, i)
        if notable is None:
            out.append(text[i:])
            break
        out.append(text[i : notable.start()])
        i = notable.start()
        ch = text[i]
        if ch == "\n" and heredocs:
            end = _heredoc_bodies_end(text, i + 1, heredocs)
            heredocs = []
            out.append(text[i:end])
            i = end
            continue
        if ch == "<" and lang in _HASH_COMMENT_LANGS and (m := _HEREDOC_OPEN_RE.match(text, i)):
            heredocs.append(m.group(1))
            out.append(m.group(0))
            i = m.end()
            continue
        skipped = _skip_unread(text, i, lang)
        if skipped is not None:
            out.append(text[i:skipped])
            i = skipped
            continue
        if ch in "'\"" and i >= dead.get(quote := _quote_at(text, i, lang), 0):
            holes: list[str] = []
            found = _literal(text, i, lang, holes)
            if found is None:
                dead[quote] = n if len(quote) == 3 else _line_end(text, i)
            else:
                end, newlines = found
                if holes:
                    inner = "".join(f"+({expose_string_holes(h, lang)})" for h in holes)
                    out.append('""' + "\n" * newlines + inner)
                else:
                    out.append(text[i:end])
                i = end
                continue
        out.append(ch)
        i += 1
    return "".join(out)


# ------------------------------------------------------------------ holes of a literal prism blanks whole (#10126)


def blank_keeping_multiline_holes(literal: str, lang: str) -> str:
    """Index-aligned blank of a multi-line literal that keeps its interpolation holes as code: a groovy triple-quoted
    GString's `${...}` or a PowerShell here-string's `$(...)` (kept whole). A groovy hole's `{` and `}` become `;`, so
    it is its own statement and a hole on the line after `x` never reads as a declaration `x f()`. `literal` includes its
    delimiters; the caller passes only literals that interpolate.

    A hole that cannot be read ends the search, so it is linear and can only miss a call, never add one."""
    out = ["\n" if c == "\n" else " " for c in literal]
    groovy = lang == "groovy"
    opener, escape = ("${", "\\") if groovy else ("$(", "`")
    i, n = 0, len(literal)
    while i < n:
        if literal[i] == escape or literal.startswith("$$", i):  # an escaped character, or a literal / automatic `$$`
            i += 2
            continue
        if not literal.startswith(opener, i):
            i += 1
            continue
        end = _hole_close(literal, i + 2, lang, True, 1) if groovy else _powershell_subexpression_end(literal, i + 2)
        if end is None:
            break
        if groovy:
            out[i + 2 : end] = literal[i + 2 : end]
            out[i + 1] = out[end] = ";"
        else:
            out[i : end + 1] = literal[i : end + 1]
        i = end + 1
    return "".join(out)


def _powershell_subexpression_end(text: str, i: int) -> int | None:
    """Index of the `)` closing a `$(` whose body starts at `i`, or None. Strings and comments are stepped over."""
    depth, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "`":
            i += 2
            continue
        if ch in "'\"":
            i += 1
            while i < n and text[i] != ch:
                i += 2 if ch == '"' and text[i] == "`" else 1
            if i >= n:
                return None
        elif text.startswith("<#", i):
            end = text.find("#>", i + 2)
            if end < 0:
                return None
            i = end + 1
        elif ch == "#" and text[i - 1] in " \t\n(;":
            i = _line_end(text, i)
            continue
        elif ch == "(":
            depth += 1
        elif ch == ")":
            if not depth:
                return i
            depth -= 1
        i += 1
    return None
