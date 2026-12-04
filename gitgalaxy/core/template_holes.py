"""String-interpolation holes (JS/TS template literals, Python f-strings, ...), made visible to the call scan (#8161, X6).

`` `Total: ${counts.total()}` `` and `f"Total: {counts.total()}"` run `total` at run time, but the literal shield
blanks the whole literal, so the `calls_out` scan never sees the hole. Like `csharp_interpolation.expose_holes`
(#6266), each function here rewrites every such literal in a unit's text as an empty literal followed by its hole
expressions (`"" +(counts.total())`): the shield then blanks what is still a literal (strings nested inside a hole) and
the call pattern finds the calls. Comments, plain strings and (JS) regex literals are copied through untouched for the
shield to strip. Newlines are kept, so line numbers hold; other offsets are not preserved (the shield does not preserve
them either). Stdlib only, one forward pass: the cost is linear in the text.

#3641 (CALL-JS-019): a JS/TS *tagged* template calls its tag with the strings and then each substitution, so
`` run`a ${x}` `` is rewritten as the call `run(0,(x))`. A tag is read only when it touches the backtick (a name, or a
TS `!` / `>` after one): a spaced `` run `x` `` is legal but also what backticks in JSX prose look like, so it is not.

#3641: `expose_string_holes` does the same for ruby / crystal `#{...}`, swift `\\(...)` and kotlin / scala / dart /
groovy `${...}`, keeping the line count.
"""

import re

_OPEN = {"(": ")", "[": "]", "{": "}"}
_CLOSE = frozenset(_OPEN.values())

# A `/` opens a JS regex literal only where a value is expected: after one of these characters, or one of these
# keywords, or `=>` (the same value-position rule as the literal shield's regex branch). Elsewhere it is division.
_JS_REGEX_PRECEDERS = frozenset("(,=:[!&|?{};~")
_JS_REGEX_KEYWORDS = frozenset(
    {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "yield", "await", "else", "do"}
)


# #3641: the text before a backtick that may tag it. Only a gate for the walk (a closing backtick matches too).
_JS_TAG_GATE = re.compile(r"[\w$>!]`")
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


def expose_js_holes(text: str) -> str:
    """`text` with every tagged template replaced by the call it makes, and every other template literal holding a
    `${` hole by `""` plus its hole expressions."""
    if "${" not in text and not _JS_TAG_GATE.search(text):
        return text
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
        elif ch in "'\"":
            end = _js_skip_quoted(text, i)
        elif ch == "/" and (rx := _js_regex_end(text, i)) is not None:
            end = rx
        elif ch == "`":
            holes: list[str] = []
            end, newlines, closed = _js_template(text, i, holes)
            if closed and _js_is_tag(text, i):  # an unclosed one is a lost walk, never a call
                out.append(_tag_term(holes, newlines, expose_js_holes))
            else:
                out.append(_holes_term(holes, newlines, expose_js_holes) if holes else text[i:end])
            i = end
            continue
        else:
            out.append(ch)
            i += 1
            continue
        out.append(text[i:end])
        i = end
    return "".join(out)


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


def _py_plain_end(text: str, q: int) -> int:
    """Index after the plain string whose opening quote is at `q`."""
    quote = _py_quote(text, q)
    j = q + len(quote)
    while j < len(text):
        if text[j] == "\\":
            j += 2
            continue
        if text.startswith(quote, j):
            return j + len(quote)
        if text[j] == "\n" and len(quote) == 1:
            return j
        j += 1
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
    if "{" not in text:
        return text
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "#":
            end = text.find("\n", i)
            end = n if end < 0 else end
            out.append(text[i:end])
            i = end
            continue
        pre = _py_prefix(text, i) if ch in "'\"rRbBfFuU" else None
        if pre is None:
            out.append(ch)
            i += 1
            continue
        q, fstring = pre
        if fstring:
            holes: list[str] = []
            end, newlines = _py_fstring(text, q, holes)
            out.append(_holes_term(holes, newlines, expose_python_holes))
        else:
            end = _py_plain_end(text, q)
            out.append(text[i:end])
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


def _literal(text: str, i: int, lang: str, holes: list[str], nesting: int = 0) -> tuple[int, int] | None:
    """Walk the quoted literal at `i`; append each hole's expression to `holes`. Returns `(end_index, newlines
    outside holes)`, or None when it does not close or holds a hole that cannot be read."""
    quote = _quote_at(text, i, lang)
    opener = _hole_opener(text, i, lang, quote)
    escapes = not (len(quote) == 3 and lang in ("kotlin", "scala"))  # their triple-quoted strings are raw
    j, newlines, n = i + len(quote), 0, len(text)
    while j < n:
        if lang == "scala" and opener and text.startswith("$$", j):  # a literal `$`, never the start of a hole
            j += 2
            continue
        if opener and text.startswith(opener, j):
            end = _hole_close(text, j + len(opener), lang, len(quote) == 3, nesting + 1)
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
            if len(quote) == 1:  # one line only: a quote left open must not pair with one further down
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
            found = _literal(text, i, lang, [], nesting)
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
