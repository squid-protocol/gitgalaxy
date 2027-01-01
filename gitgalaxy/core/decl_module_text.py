"""The code a Go, Rust, Swift, Zig or C++ file runs outside every function (#10708).

All of them allow only declarations outside a function (plus zig's blocks), and only one part of a declaration runs: the
initialiser. So `module_text` keeps those expressions and blanks everything else (a whitelist: an interface method, a `#[derive(..)]`
attribute, a tuple struct or a `macro_rules!` pattern all look like calls and are none). C8: a call dropped is better
than one given a wrong caller.

* Go: the right side of a column-0 `var` / `const`, alone or in a `( ... )` group;
* Rust: the right side of a `const NAME: T =` / `static NAME: T =` item, at any depth (an associated const sits in an
  `impl` or `trait`). Not read: a `macro_rules!` or `quote!` body (a template, not code), a `fn` body (that function
  already owns its calls), a block initialiser that declares items (`const _: () = { fn f() {} };`), and a const
  generic's default (`<const N: usize = 4>`), which is not an item.
* Zig: the body of a `test` or `comptime` block, the right side of a `const` / `var` at any depth, and a container
  field's default (`n: u8 = size(),`). A container initialiser (`= struct { .. }`) is not kept whole: its own
  declarations and defaults are found inside it. A `fn` no slicer took (one written mid-line) is skipped, body and all.

* Swift: the initialiser of a `let` / `var` at file level or in a type body, and a file-level statement (`run()`,
  `main.swift`'s top-level code). Not read: anything inside a protocol, a computed property, an observer or any other
  block that is not a type's body, and an initialiser or statement that declares a `func` or a type.

* C++: the right side of a `=` declaration and the inside of a brace initialiser (`int x{f()};`) at file,
  `namespace` / `extern "C"` or `class` / `struct` / `union` body scope (a default member initialiser) (#11127). Not
  read: a paren initialiser (`Motor m(f());` reads like a prototype), a brace initialiser of a statement that writes a
  `(` before it (a constructor's member list, `alignas(8) int x{f()};`), a class whose header writes a `(` between the
  keyword and the `{`, an `enum`, a default argument, a `template` / `using` / `typedef` declaration, and an
  initialiser that writes a lambda (its body does not run here). Nothing is read from a file whose braces do not pair
  once the directives are gone (`#if` branches that each open a block): a function body could read as file scope.
  The module unit has no class, so in a class body a bare call of a name the class (or one around it) declares is
  dropped, and every bare call in a class with a base: it may be a member, and would bind to a free function (C8).

A call inside a type (`[u8; size()]`) is not read. `safe` is the literal-shielded copy of `text`, index for index;
newlines are kept. Tcl and Scheme are read by
`command_module_text.py`. Each file is walked once per declaration, and every pattern is a bounded class run.
"""

from __future__ import annotations

import heapq
import re

from gitgalaxy.core import command_module_text
from gitgalaxy.core.c_module_text import _blank, _directive_spans
from gitgalaxy.standards.language_standards.identifiers import ID_CONTINUE, ID_START

DECL_MODULE_LANGS = ("go", "rust", "swift", "zig", "cpp", *command_module_text.COMMAND_MODULE_LANGS)

_NON_NEWLINE = re.compile(r"[^\n]")
_OPENERS = "([{"
_CLOSERS = ")]}"

_GO_DECL = re.compile(r"^(?:var|const)\b[ \t]{0,16}", re.MULTILINE)
# a line ending in one of these ends its statement (Go's semicolon insertion)
_GO_LINE_END = re.compile(r"[" + ID_CONTINUE + r"\"'`)\]}]|\+\+|--")

_RUST_ITEM = re.compile(
    r"\b(?:const|static(?:[ \t\r\n]{1,16}(?:mut|ref))?)[ \t\r\n]{1,16}(?:r#)?"
    r"[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127}[ \t\r\n]{0,16}:(?!:)"
)
_RUST_TEMPLATE = re.compile(
    r"\b(?:macro_rules![ \t\r\n]{0,16}[" + ID_CONTINUE + r"#]{1,128}|quote(?:_spanned)?!)[ \t\r\n]{0,16}(?=[({\[])"
)
_RUST_FN = re.compile(r"\bfn[ \t\r\n]{1,16}(?:r#)?[" + ID_START + r"]")
_RUST_NESTED_ITEM = re.compile(r"\b(?:fn|struct|enum|impl|trait|mod|union)\b")
_RUST_VISIBILITY = re.compile(r"(?:\bpub[ \t]{0,8}\([^()]{0,200}\)|\b(?:pub|default))$")


_BRACE = re.compile(r"[{}]")
_CPP_STOP = re.compile(r"[;{}()\[\]=]")
_CPP_SCOPE = re.compile(
    r"(?:\bnamespace\b[" + ID_CONTINUE + r": \t\r\n]{0,200}|\bextern[ \t\r\n]{0,16}\"[^\"\n]{0,8}\"[ \t\r\n]{0,16})$"
)
# a statement that declares and never runs what follows its `=`
_CPP_UNRUN = re.compile(r"(?<![" + ID_CONTINUE + r"])(?:template|using|typedef|concept)(?![" + ID_CONTINUE + r"])")
_CPP_OPERATOR = re.compile(r"(?<![" + ID_CONTINUE + r"])operator[ \t\r\n]{0,16}$")
# the text before a `{` that opens a type's body: no `(`, so `struct S make() {` is a function
_CPP_CLASS = re.compile(
    r"(?<![" + ID_CONTINUE + r"])(?:class|struct|union)(?![" + ID_CONTINUE + r"])"
    r"[" + ID_CONTINUE + r" \t\r\n:,<>*&.\[\]]{0,400}$"
)
_CPP_ENUM = re.compile(r"(?<![" + ID_CONTINUE + r"])enum(?![" + ID_CONTINUE + r"])")
# the text before a brace initialiser: a type, then the name it declares (`,` for a later declarator of one statement)
_CPP_DECLARATOR = re.compile(
    r"(?:[" + ID_CONTINUE + r"][ \t\r\n]{1,16}|(?:[>*&,]|::)[ \t\r\n]{0,16})"
    r"[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127}(?:[ \t\r\n]{0,16}\[[^\[\]{};]{0,128}\]){0,4}[ \t\r\n]{0,16}$"
)
# a member's declared name, before its `(`
_CPP_MEMBER = re.compile(r"[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127}(?=[ \t\r\n]{0,16}$)")
_CPP_BASES = re.compile(r"(?<!:):(?!:)")
# a call written bare: no `x.`, `x->` or `X::` before the name
_CPP_BARE = re.compile(
    r"(?<![" + ID_CONTINUE + r".:])(?<!->)[" + ID_START + r"][" + ID_CONTINUE + r"]{0,127}"
    r"(?=[ \t\r\n]{0,16}(?:<[^<>;()]{0,120}>[ \t\r\n]{0,16})?\()"
)
_CPP_AFTER_INIT = re.compile(r"[ \t\r\n]{0,200}[;,]")
_CPP_LAMBDA = re.compile(r"(?:\A|[(,=?:&|{])[ \t\r\n]{0,64}\[(?!\[)")
_CPP_NOT_PLAIN = "=<>!+-*/%&|^"


def _cpp_value_end(safe: str, start: int) -> int:
    """Index of the `;` ending the initialiser from `start`, or of the text's end."""
    i = start
    while i < len(safe):
        if safe[i] == ";":
            return i
        i = _group_end(safe, i) if safe[i] in _OPENERS else i + 1
    return i


def _braces_pair(safe: str) -> bool:
    depth = 0
    for m in _BRACE.finditer(safe):
        depth += 1 if m.group(0) == "{" else -1
        if depth < 0:
            return False
    return depth == 0


def _cpp_spans(safe: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """(the spans that run, the bare member-call names inside them to blank)."""
    safe = _blank(safe, _directive_spans(safe))
    if not _braces_pair(safe):
        return [], []  # `#if` branches that each open or close a block: no scope can be trusted (C8)
    spans: list[tuple[int, int]] = []
    # the scopes around `pos`, each class body as (the names it declares, whether it has a base); a namespace is None
    scopes: list[tuple[set[str], bool] | None] = []
    in_class: list[tuple[int, int, list[tuple[set[str], bool]]]] = []

    def keep(a: int, b: int) -> None:
        spans.append((a, b))
        classes = [scope for scope in scopes if scope]
        if classes:
            in_class.append((a, b, classes))

    begin = pos = 0
    unrun = (-1, False)  # one answer per statement: a long template header is searched once
    called = braced = -1  # the statement that wrote a `(`, and the one that has a brace initialiser
    while (m := _CPP_STOP.search(safe, pos)) is not None:
        ch, i = m.group(0), m.start()
        pos = i + 1
        if ch in ";}":
            begin = pos
            if ch == "}" and scopes:
                scopes.pop()
        elif ch in "([":
            if ch == "(":
                called = begin
                member = _CPP_MEMBER.search(safe, max(begin, i - 150), i)
                if member and scopes and scopes[-1]:
                    scopes[-1][0].add(member.group(0))
            pos = _group_end(safe, i)  # a default argument or a subscript
        elif ch == "{":
            head = max(begin, i - 400)
            enum = _CPP_ENUM.search(safe, head, i)
            namespace = _CPP_SCOPE.search(safe, head, i)
            body = None if namespace or enum else _CPP_CLASS.search(safe, head, i)
            if namespace or body:
                scopes.append((set(), bool(_CPP_BASES.search(body.group(0)))) if body else None)
                begin = pos
                continue
            pos = _group_end(safe, i)  # a brace initialiser, or a block that is not a scope
            declarator = None if enum or called == begin else _CPP_DECLARATOR.search(safe, head, i)
            if (
                declarator is None
                or (declarator.group(0).startswith(",") and braced != begin)
                or (after := _CPP_AFTER_INIT.match(safe, pos)) is None
                or safe.find(";", i, pos) >= 0  # an initialiser holds no statement
                or _CPP_UNRUN.search(safe, head, i)
            ):
                begin = pos
                continue
            braced = begin
            if not _CPP_LAMBDA.search(safe[i + 1 : pos - 1].strip()):
                keep(i + 1, pos - 1)
                spans.append((after.end() - 1, after.end()))  # the separator: two initialisers are not one call
        elif (
            ch == "="
            and safe[i - 1 : i] not in tuple(_CPP_NOT_PLAIN)
            and safe[pos : pos + 1] != "="
            and not _CPP_OPERATOR.search(safe, max(begin, i - 40), i)
        ):
            if unrun[0] != begin:
                unrun = (begin, bool(_CPP_UNRUN.search(safe, begin, i)))
            if unrun[1]:
                continue
            end = _cpp_value_end(safe, pos)
            if not _CPP_LAMBDA.search(safe[pos:end].strip()):
                keep(pos, end)
                spans.append((end, min(end + 1, len(safe))))  # the `;`: two initialisers are not one call
            begin = pos = end + 1
    dropped = [
        m.span()
        for a, b, classes in in_class
        for m in _CPP_BARE.finditer(safe, a, b)
        if any(based or m.group(0) in names for names, based in classes)
    ]
    return spans, dropped


def _group_end(safe: str, opener: int) -> int:
    """Index after the bracket closing `safe[opener]`, or the end of the text."""
    depth = 0
    for i in range(opener, len(safe)):
        if safe[i] in _OPENERS:
            depth += 1
        elif safe[i] in _CLOSERS:
            depth -= 1
            if depth == 0:
                return i + 1
    return len(safe)


def _go_line_ends(text: str, newline: int) -> bool:
    i = newline - 1
    while i >= 0 and text[i] in " \t\r":
        i -= 1
    return i < 0 or text[i] == "\n" or bool(_GO_LINE_END.match(text[i])) or text[i - 1 : i + 1] in ("++", "--")


def _go_spec(safe: str, text: str, start: int) -> tuple[int | None, int]:
    """One `name T = expr` spec from `start`: (index after its `=`, or None; index where it ends)."""
    depth = 0
    value: int | None = None
    for i in range(start, len(safe)):
        ch = safe[i]
        if ch in _OPENERS:
            depth += 1
        elif ch in _CLOSERS:
            if depth == 0:
                return value, i  # the group's `)`
            depth -= 1
        elif depth:
            continue
        elif ch == ";" or (ch == "\n" and _go_line_ends(text, i)):
            return value, i
        elif ch == "=" and value is None:
            value = i + 1
    return value, len(safe)


def _go_spans(safe: str, text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    depth = 0
    counted = 0
    for m in _GO_DECL.finditer(safe):
        depth += safe.count("{", counted, m.start()) - safe.count("}", counted, m.start())
        counted = m.start()
        if depth > 0:
            continue
        pos = m.end()
        grouped = safe[pos : pos + 1] == "("
        if grouped:
            pos += 1
        while pos < len(safe):
            value, end = _go_spec(safe, text, pos)
            if value is not None:
                spans.append((value, end))
            if not grouped or safe[end : end + 1] in ("", ")"):
                break
            pos = end + 1
    return spans


def _rust_is_item(safe: str, start: int) -> bool:
    """True when the `const` / `static` at `start` opens an item, not a generic parameter or a `&'static` type."""
    i = start - 1
    while i >= 0:
        while i >= 0 and safe[i].isspace():
            i -= 1
        head = safe[max(0, i - 220) : i + 1]
        visibility = _RUST_VISIBILITY.search(head)
        if visibility is None:
            break
        i -= len(head) - visibility.start()
    return i < 0 or safe[i] in ";{}]"


def _rust_value(safe: str, start: int) -> tuple[int, int] | None:
    """The span of the initialiser of the item whose type starts at `start`, or None when it has none."""
    depth = 0
    value: int | None = None
    for i in range(start, len(safe)):
        ch = safe[i]
        if ch in _OPENERS or (ch == "<" and value is None):
            depth += 1
        elif ch in _CLOSERS or (ch == ">" and value is None and safe[i - 1] != "-"):
            if depth == 0:
                break
            depth -= 1
        elif depth:
            continue
        elif ch == ";":
            break
        elif ch == "=" and value is None:
            value = i + 1
    else:
        i = len(safe)
    return None if value is None else (value, i)


def _rust_body(safe: str, start: int) -> int | None:
    """The `{` opening the body of the `fn` whose name is at `start`, or None for a signature ending in `;`."""
    depth = 0
    for i in range(start, len(safe)):
        ch = safe[i]
        if ch == "{" and depth == 0:
            return i
        if ch in _OPENERS:
            depth += 1
        elif ch in _CLOSERS:
            depth -= 1
            if depth < 0:
                return None
        elif ch == ";" and depth == 0:
            return None
    return None


def _rust_skipped(safe: str) -> list[tuple[int, int]]:
    """The outermost template and `fn` body spans, in order."""
    openers = [(m.start(), m.end()) for m in _RUST_TEMPLATE.finditer(safe)]
    reach = 0
    for m in _RUST_FN.finditer(safe):
        if m.start() < reach:
            continue
        body = _rust_body(safe, m.end())
        if body is not None:
            openers.append((m.start(), body))
            reach = _group_end(safe, body)
    skipped: list[tuple[int, int]] = []
    for head, opener in sorted(openers):
        if not skipped or head >= skipped[-1][1]:
            skipped.append((head, _group_end(safe, opener)))
    return skipped


def _rust_spans(safe: str) -> list[tuple[int, int]]:
    skipped = _rust_skipped(safe)
    spans: list[tuple[int, int]] = []
    reach = 0
    index = 0
    for m in _RUST_ITEM.finditer(safe):
        while index < len(skipped) and skipped[index][1] <= m.start():
            index += 1
        if m.start() < reach or (index < len(skipped) and skipped[index][0] <= m.start()):
            continue
        if not _rust_is_item(safe, m.start()):
            continue
        span = _rust_value(safe, m.end())
        if span is not None:
            reach = span[1]
            if not _RUST_NESTED_ITEM.search(safe, *span):
                spans.append(span)
    return spans


# `comptime {`, and `test "name" {` but not a `test` used as a name or a field
_ZIG_COMPTIME = r"comptime[ \t\r\n]{0,16}"
_ZIG_TEST = r"test\b(?![ \t]{0,8}[:=(,.])[^{};=():,]{0,200}"
_ZIG_BLOCK = re.compile(r"(?<![.@\w])(?:" + _ZIG_COMPTIME + "|" + _ZIG_TEST + r")\{")
_ZIG_DECL = re.compile(r"(?<![.@\w])(?:const|var)[ \t\r\n]{1,16}(?=[@A-Za-z_])")
_ZIG_FIELD = re.compile(
    r"(?:^|[{,;])[ \t]{0,64}[A-Za-z_]\w{0,127}[ \t]{0,16}:(?![:\w]{0,64}[ \t]{0,16}\{)", re.MULTILINE
)
_ZIG_FN = re.compile(r"(?<![.@\w])fn[ \t\r\n]{1,16}(?=[@A-Za-z_])")
_ZIG_SPACE = re.compile(r"[ \t\r\n]*")
_ZIG_CONTAINER = re.compile(
    r"(?:(?:packed|extern)[ \t\r\n]{1,16})?(?:struct|union|enum|opaque|error)\b[ \t\r\n]{0,16}[({]"
)
_ZIG_TYPE_KEYWORD = re.compile(
    r"(?:struct|union|enum|opaque|error)[ \t\r\n]{0,16}(?:\([^()]{0,200}\))?[ \t\r\n]{0,16}$"
)


def _zig_fn_end(safe: str, start: int) -> int | None:
    """Index after the body of the `fn` whose name is at `start`, or None for a bodiless prototype."""
    paren = safe.find("(", start, start + 200)
    if paren < 0:
        return None
    i = _group_end(safe, paren)
    while i < len(safe):
        ch = safe[i]
        if ch == "{":
            end = _group_end(safe, i)
            if not _ZIG_TYPE_KEYWORD.search(safe, max(0, i - 240), i):
                return end
            i = end  # `error{..}!void`: a type in the result, not the body
        elif ch in "([":
            i = _group_end(safe, i)
        elif ch in ";,)]}=":
            return None
        else:
            i += 1
    return None


def _zig_value(safe: str, start: int, enders: str) -> tuple[int, int] | None:
    """The span after the first depth-0 `=` from `start` up to a depth-0 ender or closer, or None."""
    depth = 0
    value: int | None = None
    end = len(safe)
    for i in range(start, len(safe)):
        ch = safe[i]
        if ch in _OPENERS:
            depth += 1
        elif ch in _CLOSERS:
            if depth == 0:
                end = i
                break
            depth -= 1
        elif depth:
            continue
        elif ch in enders:
            end = i
            break
        elif ch == "=" and value is None:
            value = i + 1
    return None if value is None else (value, end)


def _zig_spans(safe: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """(the spans that run, the unsliced `fn`s inside them to blank again)."""
    skipped: list[tuple[int, int]] = []
    for m in _ZIG_FN.finditer(safe):
        if skipped and m.start() < skipped[-1][1]:
            continue
        end = _zig_fn_end(safe, m.end())
        if end is not None:
            skipped.append((m.start(), end))
    spans = [(m.end(), _group_end(safe, m.end() - 1) - 1) for m in _ZIG_BLOCK.finditer(safe)]
    for pattern, enders in ((_ZIG_DECL, ";"), (_ZIG_FIELD, ",;")):
        reach = 0
        for m in pattern.finditer(safe):
            if m.start() < reach:
                continue
            span = _zig_value(safe, m.end(), enders)
            if span is None:
                continue
            space = _ZIG_SPACE.match(safe, span[0])
            if _ZIG_CONTAINER.match(safe, space.end() if space else span[0]):
                continue
            reach = span[1]
            spans.append(span)
    merged: list[tuple[int, int]] = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    # a span that starts inside an unsliced `fn` is that fn's own code
    index = 0
    kept: list[tuple[int, int]] = []
    for a, b in merged:
        while index < len(skipped) and skipped[index][1] <= a:
            index += 1
        if index == len(skipped) or a < skipped[index][0]:
            kept.append((a, b))
    return kept, skipped


# a `{` opens a type body when its header names a type kind (a `class func` is a unit, blanked before this)
# `class` needs no name here: the module text reaches this pass with a line-leading `class Name` already blanked.
_SWIFT_TYPE_HEADER = re.compile(
    r"(?<![.\w`])(?:(?:struct|enum|actor|extension)[ \t\r\n]{1,16}[" + ID_START + r"`]"
    r"|class(?![\w`:])(?![ \t]*[(,)=?!])(?![ \t]+(?:func|var|let|subscript|override|final)\b))"
)
_SWIFT_BINDING = re.compile(r"(?<![.\w`])(?:let|var)[ \t]{1,16}(?=[\w`(])")
# a line that starts with one of these, or ends with one, belongs to the statement around it
_SWIFT_LEADING = (".", "?", ":", "&&", "||", "+", "-", "*", "/", "==", "!=", "=")
_SWIFT_TRAILING = (".", ",", "=", "+", "-", "*", "/", "&&", "||", "?", ":")
_SWIFT_OBSERVER = re.compile(r"\{[ \t\r\n]{0,80}(?:willSet|didSet)\b")
_SWIFT_DECLARES = re.compile(
    r"(?<![.\w`])(?:func|class|struct|enum|actor|extension|protocol|init|deinit|subscript)\b(?![ \t]{0,8}[:(.])"
)
# file-level words that open a declaration or a directive, never a call statement
_SWIFT_NOT_STATEMENT = re.compile(
    r"(?:(?:public|private|internal|fileprivate|open|package|final|static|indirect|nonisolated|lazy|weak|unowned"
    r"|let|var|func|class|struct|enum|actor|extension|protocol|import|typealias|associatedtype|init|deinit|subscript"
    r"|operator|prefix|postfix|infix|precedencegroup|macro|case|default)\b|[@#{})\]])"
)


# `#Preview {`: the brace-safe stream blanks a `#` line, its opening brace too, which would leave the closure's
# calls looking like file-level statements. The brace goes back.
_SWIFT_MACRO_OPEN = re.compile(r"(?m)^[ \t]{0,64}#[A-Za-z_][^\n]{0,200}\{[ \t]{0,16}$")


def _swift_safe(text: str, safe: str) -> str:
    chars = list(safe)
    for m in _SWIFT_MACRO_OPEN.finditer(text):
        chars[m.start() + m.group().rindex("{")] = "{"
    return "".join(chars)


def _swift_line_continues(safe: str, newline: int) -> bool:
    before = safe[max(0, newline - 80) : newline].rstrip()
    after = safe[newline + 1 : newline + 81].lstrip()
    return before.endswith(_SWIFT_TRAILING) or after.startswith(_SWIFT_LEADING)


def _swift_end(safe: str, start: int) -> int:
    """Index where the expression or statement starting at `start` ends: a depth-0 newline, `;`, closer, or the `{`
    of a property observer."""
    depth = 0
    for i in range(start, len(safe)):
        ch = safe[i]
        if ch in _OPENERS:
            if not depth and ch == "{" and _SWIFT_OBSERVER.match(safe, i):
                return i
            depth += 1
        elif ch in _CLOSERS:
            if not depth:
                return i
            depth -= 1
        elif not depth and (ch == ";" or (ch == "\n" and not _swift_line_continues(safe, i))):
            return i
    return len(safe)


def _swift_assignments(safe: str, starts: list[int]) -> dict[int, int]:
    """For each binding pattern starting at a `starts` index (ascending) that has an initialiser, the index of its `=`.
    A binding with none is computed. One pass answers all of them: a scan per binding is quadratic on unbalanced input."""
    found: dict[int, int] = {}
    pending: list[tuple[int, int]] = []  # (-depth at its start, start): the deepest is answered first
    depth = waiting = 0
    for i, ch in enumerate(safe):
        while waiting < len(starts) and starts[waiting] == i:
            heapq.heappush(pending, (-depth, i))
            waiting += 1
        if ch in "([<":
            depth += 1
        elif ch in ")]" or (ch == ">" and safe[i - 1] != "-"):
            depth -= 1
        elif ch in "{};":
            pending.clear()
        elif pending and (ch == "=" or (ch == "\n" and not _swift_line_continues(safe, i))):
            # it ends every binding that opened at least as deep as here
            while pending and -pending[0][0] >= depth:
                start = heapq.heappop(pending)[1]
                if ch == "=":
                    found[start] = i
    return found


def _swift_type_scopes(safe: str) -> list[tuple[int, int]]:
    """Each stretch of `safe` that sits at file level or directly in type bodies only, as (start, end)."""
    scopes: list[tuple[int, int]] = []
    stack: list[bool] = []
    others = 0  # open braces that are no type body
    header = start = 0
    for i, ch in enumerate(safe):
        if ch == "{":
            is_type = bool(_SWIFT_TYPE_HEADER.search(safe, max(header, i - 400), i))
            if not others and not is_type:
                scopes.append((start, i))
            stack.append(is_type)
            others += not is_type
            header = i + 1
        elif ch == "}":
            if stack and not stack.pop():
                others -= 1
                if not others:
                    start = i + 1
            header = i + 1
        elif ch == ";":
            header = i + 1
    if not others:
        scopes.append((start, len(safe)))
    return scopes


def _swift_spans(safe: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    bindings = [m for a, b in _swift_type_scopes(safe) for m in _SWIFT_BINDING.finditer(safe, a, b)]
    assignments = _swift_assignments(safe, [m.end() for m in bindings])
    reach = 0
    for m in bindings:
        if m.start() < reach or m.end() not in assignments:
            continue
        value = assignments[m.end()] + 1
        while value < len(safe) and safe[value].isspace():
            value += 1
        reach = _swift_end(safe, value)
        spans.append((value, reach))
    # file-level statements: walk the depth-0 statements one by one, jumping over each
    pos = 0
    while pos < len(safe):
        if safe[pos].isspace() or safe[pos] == ";":
            pos += 1
            continue
        end = max(_swift_end(safe, pos), pos + 1)
        if not _SWIFT_NOT_STATEMENT.match(safe, pos):
            spans.append((pos, end))
        pos = end
    merged: list[tuple[int, int]] = []
    for a, b in sorted(spans):
        if merged and a < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return [(a, b) for a, b in merged if not _SWIFT_DECLARES.search(safe, a, b)]


def module_text(text: str, safe: str, lang_id: str) -> str:
    """`text` with everything but the code it runs outside a function blanked (newlines kept)."""
    if lang_id in command_module_text.COMMAND_MODULE_LANGS:
        return command_module_text.module_text(text, lang_id, safe)
    skipped: list[tuple[int, int]] = []
    if lang_id == "zig":
        spans, skipped = _zig_spans(safe)
    else:
        if lang_id == "cpp":
            spans, names = _cpp_spans(safe)
            for a, b in names:
                text = text[:a] + ";" + " " * (b - a - 1) + text[b:]  # `;`: what is left is no call
        elif lang_id == "swift":
            spans = _swift_spans(_swift_safe(text, safe))
        else:
            spans = _go_spans(safe, text) if lang_id == "go" else _rust_spans(safe)
    for a, b in skipped:
        text = text[:a] + _NON_NEWLINE.sub(" ", text[a:b]) + text[b:]
    parts: list[str] = []
    prev = 0
    for a, b in spans:
        parts.append(_NON_NEWLINE.sub(" ", text[prev:a]))
        parts.append(text[a:b])
        prev = b
    parts.append(_NON_NEWLINE.sub(" ", text[prev:]))
    return "".join(parts)
