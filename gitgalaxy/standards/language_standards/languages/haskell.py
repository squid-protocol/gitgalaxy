# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================

from typing import Any

from gitgalaxy.standards.language_standards import _lazy_re as re  # #3914: compiled on first use
from gitgalaxy.standards.language_standards.identifiers import CAPITAL, ID_CONTINUE, ID_START, SMALL

from .._shared_patterns import GLOBAL_FRAGILE_DEBT, GLOBAL_PLANNED_DEBT, commented_keyword_statement

# #6454: head of a juxtaposed application (`f x y`, `Just x`). The prefix is consumed, so a head
# that follows another name (`x` in `f x`) is never one; `(?m:^)` is a statement or definition
# start, an operator run (no `:` `\\` `@` `!` `~`, which open patterns and annotations), a bracket,
# a comma or a layout keyword. An argument starts with a name, digit, bracket, quote or backslash, or is
# an infix `$` / `$!` (`f $ x`; a `$` glued to `(` or a name is a splice, not an application), or is a
# string that precedes one (`withObject "x" $ ...`) or an operand (`withObject "k" go`). A backtick operator is
# rewritten to a plain operator before the shield (`_hs_backtick_ops`), so it no longer reads as a string.
# #6454: the lone `=` of a definition. An operator that merely ends or starts on `=` (`.=`, `%=`, `>>=`, `=<<`, `=~`)
# is an expression, so it must not read as one. `-`, `$` and `\\` may follow it: `x =-1`, `f =\\y -> y` (#10128).
_HS_DEF_EQ = "(?<![=<>/!#$%&*+.?^|:~@\\-])=(?![=<>~:.|&^*+/?%!])"
# class_start pieces (#3641): a layout gap unit, an identifier character, a lowercase word start, the name's terminators
_HS_CLS_GAP = r"(?:[ \t\n]|--[^\n]*\n|\{-(?:[^-]|-(?!\}))*-\})"
_HS_CLS_ID = "[" + ID_CONTINUE + r"\']"
_HS_CLS_SMALL = "(?!_)[" + SMALL + "]"
_HS_CLS_END = r"(?:=|\||where|deriving|::|\n|$)"
# #10128: a `let` that does not open its line still binds a function: after a bare value binding's `=`, or after
# `do` / `->` / `$` / `then` / `else` on a line with no earlier `=` (so `foo a = let g b = ..` stays `foo`'s line)
_HS_INLINE_LET = (
    "(?:(?:(?:let|where)[ \t]+)?["
    + SMALL
    + "]["
    + ID_CONTINUE
    + "']*[ \t]*"
    + _HS_DEF_EQ
    + "|[^\n=]{0,160}?(?:->|\\$|(?<!["
    + ID_CONTINUE
    + "'])(?:do|then|else)))[ \t]*(?<!["
    + ID_CONTINUE
    + "'])let[ \t]+"
    # a one-line `let .. in ..` makes no unit: it would take the `in` body's calls
    + "(?![^\n]*(?<!["
    + ID_CONTINUE
    + "'])in(?!["
    + ID_CONTINUE
    + "']))"
)
_HS_BACKTICK_OP = re.compile(
    "`[ \t]*(?:[" + CAPITAL + "][" + ID_CONTINUE + "']*\\.){0,4}[" + ID_START + "][" + ID_CONTINUE + "']*[ \t]*`"
)


def _hs_backtick_ops(text: str, bound: frozenset[str] = frozenset()) -> str:
    """#6454: a backtick operator (`a `catch` h e`, `x `M.elem` ys`) becomes a plain operator before the literal shield,
    which would blank it to the same `""` as a string. The head after it then follows an operator.

    #10714: the operator is itself a call (CALL-HS-017 / 018), so a lowercase one stays, written prefix with a stand-in
    argument (` + go 0 + `). Not one: a constructor, a name the block binds, a fixity declaration, or the operator a
    clause defines (`x `plus` y = ..`)."""
    if "`" not in text:
        return text
    lines = text.split("\n")
    for at, line in enumerate(lines):
        if "`" not in line:
            continue

        def prefix_form(m: Any, line: str = line, at: int = at) -> str:
            name = m.group(0).strip("` \t")
            defines = _HS_OPERATOR_HEAD.fullmatch(line, 0, m.start()) and (
                _HS_CLAUSE_MARK.search(line, m.end()) or _hs_guards_follow(lines, at)
            )
            last = name.rsplit(".", 1)[-1]
            if (
                not (last[:1].islower() or last[:1] == "_")
                or name in bound
                or line.lstrip(" \t").startswith("infix")
                or defines
            ):
                return " + "
            return " + " + name + " 0 + "

        lines[at] = _HS_BACKTICK_OP.sub(prefix_form, line)
    return "\n".join(lines)


_HS_LOWER_NAME = (
    "(?:[" + CAPITAL + "][" + ID_CONTINUE + "']{0,80}\\.){0,4}[" + SMALL + "][" + ID_CONTINUE + "']{0,120}+"
)
# a clause's `=` or guard `|`
_HS_CLAUSE_MARK = re.compile(_HS_DEF_EQ + "|(?<![|!#$%&*+./<=>?@^~:-])\\|(?![|!#$%&*+./<=>?@^~:\\]-])")
# the left operand of an operator a clause defines: one pattern, first on its line
_HS_OPERATOR_HEAD = re.compile(
    "[ \t]*(?:(?:let|where)[ \t]+)?(?:["
    + SMALL
    + CAPITAL
    + "]["
    + ID_CONTINUE
    + "']{0,120}+|\\([^()\n]{0,120}\\)|\\[[^\\]\n]{0,120}\\])[ \t]*"
)
# what ends the part of a line that binds names: its first definition `=`, `<-` or `->`
_HS_BINDS_UP_TO = re.compile(_HS_DEF_EQ + "|<-|->")
_HS_GUARD_BIND = re.compile(r"[|,]([^\n|,=<]{0,120}?)<-")
_HS_LAMBDA_ARGS = re.compile(r"\\([^\n\\>]{0,120}?)->")
# a backtick operator on a line with `->` is used there, not bound
_HS_WORD = re.compile("(?<![" + ID_CONTINUE + "'.`])[" + SMALL + "][" + ID_CONTINUE + "']*")


def _hs_bound_names(text: str) -> frozenset[str]:
    """#10714: the names a block binds (parameters, `let` / `where` names, `<-` binders, lambda and alternative
    patterns). One of them named bare is a local value, never a call of a repo function of the same name. It
    over-collects (a guard's words), which only loses an edge."""
    names: set[str] = set()
    lines = text.split("\n")
    for at, line in enumerate(lines):
        if "::" not in line:
            mark = _HS_BINDS_UP_TO.search(line)
            # a clause head whose guards follow on their own lines (`f eq i` then `| .. = ..`)
            if not mark and line[:1].islower() and _hs_guards_follow(lines, at):
                names.update(_HS_WORD.findall(line))
            if mark:
                # a guard uses names: a `|` line binds only what its `<-` takes
                guard = _HS_CLAUSE_MARK.search(line, 0, mark.start())
                names.update(_HS_WORD.findall(line, 0, guard.start() if guard else mark.start()))
            for pattern_guard in _HS_GUARD_BIND.findall(line):
                names.update(_HS_WORD.findall(pattern_guard))
        if "\\" in line:
            for args in _HS_LAMBDA_ARGS.findall(line):
                names.update(_HS_WORD.findall(args))
    return frozenset(names)


# #10714 (CALL-HS-016): `x & f` is `f x`, as `f $ x` is. Only a bare operand: `x & field .~ v` applies no `field`,
# and `x & f y` is already read by the juxtaposition rule.
_HS_REVERSE_APPLIED = re.compile(
    "(?<![!#$%&*+./<=>?@\\\\^|~:-])&[ \t]+("
    + _HS_LOWER_NAME
    + ")(?=[ \t]*(?:$|[)\\],]|&(?![!#$%*+./<=>?@^|~:&-])|<&>|>>|where\\b))",
    re.M,
)
_HS_DO = re.compile("(?<![" + ID_CONTINUE + "'.])m?do(?![" + ID_CONTINUE + "'])[ \t]*")
# a `do` statement that is one name, bare or bound (`act`, `r <- act`)
_HS_BARE_ACTION = re.compile("(?:[^\n<]{0,120}<-[ \t]*)?(" + _HS_LOWER_NAME + ")[ \t]*$")


def _hs_action_ends(lines: list[str]) -> list[tuple[int, int, str]]:
    """#10714 (CALL-HS-019 / 020): `(line, end column, name)` of each `do` statement that is one name, which runs that
    action. A statement starts at its block's column; a deeper line under it makes it no bare name."""
    found: list[tuple[int, int, str]] = []
    columns: list[int] = []  # the open `do` blocks' statement columns
    opening = False  # a `do` ended its line: the next line sets the column
    below = 0  # indent of the next non-blank line
    indents = [len(line) - len(line.lstrip(" \t")) for line in lines]
    follows = [0] * len(lines)
    for at in range(len(lines) - 1, -1, -1):
        follows[at] = below
        if lines[at].strip():
            below = indents[at]
    for at, line in enumerate(lines):
        if not line.strip():
            continue
        indent = indents[at]
        while columns and columns[-1] > indent:
            columns.pop()
        statements = []
        if opening:
            columns.append(indent)
            opening = False
        if columns and columns[-1] == indent:
            statements.append(indent)
        for m in _HS_DO.finditer(line):
            if m.end() >= len(line.rstrip()):
                opening = True
            elif line[m.end()] != "{":
                columns.append(m.end())
                statements.append(m.end())
        if statements:
            column = statements[-1]
            action = _HS_BARE_ACTION.match(line, column)
            if action and follows[at] <= column:
                found.append((at, action.end(1), action.group(1)))
    return found


def _hs_apply_bare(text: str, bound: frozenset[str]) -> str:
    """#10714: give a function applied with no written argument (`x & f`, a `do` action) a stand-in `0`, so the
    juxtaposition rule reads it as the head it is."""

    def reverse_applied(m: Any) -> str:
        return m.group(0) if m.group(1) in bound or m.group(1) in _HS_NOT_ATOM else m.group(0) + " 0"

    if "&" in text:
        text = _HS_REVERSE_APPLIED.sub(reverse_applied, text)
    if "do" not in text:
        return text
    lines = text.split("\n")
    for at, end, name in _hs_action_ends(lines):
        if name not in bound and name not in _HS_NOT_ATOM:
            lines[at] = lines[at][:end] + " 0" + lines[at][end:]
    return "\n".join(lines)


_HS_BARE_HEAD = re.compile(
    "(?:[" + CAPITAL + "][" + ID_CONTINUE + "']*\\.){0,4}[" + ID_START + "][" + ID_CONTINUE + "']*"
)
# #3641: possessive leading blanks (the next token is never a blank): linear, same matches
_HS_ARG_LINE = re.compile("[ \t]*+(?:[" + ID_START + "0-9(\\['\"\\\\{]|@[(\\[" + ID_START + "])")
_HS_JOIN_NOT_HEAD = frozenset(
    {
        "where",
        "module",
        "data",
        "import",
        "if",
        "then",
        "else",
        "let",
        "in",
        "case",
        "of",
        "do",
        "as",
        "qualified",
        "hiding",
        "deriving",
        "type",
        "newtype",
        "class",
        "instance",
        "forall",
        "mdo",
        "rec",
        "proc",
        "infix",
        "infixl",
        "infixr",
        "default",
        "foreign",
        "when",
        "unless",
    }
)
# #3641: possessive leading blanks (the next token is never a blank): linear, same matches
_HS_JOIN_NOT_ARG = re.compile("[ \t]*+(?:then|else|of|in|where|deriving|as|hiding|qualified)(?![" + ID_CONTINUE + "])")
_HS_JOIN_PREV = ("<-", "$", "$!", "=", "do", "then", "else", "in")
# #3641: possessive leading blanks (the next token is never a blank): linear, same matches
_HS_DECL_START = re.compile("[ \t]*+(?:data|newtype|type|class|instance)(?![" + ID_CONTINUE + "])")


_HS_DEF_EQ_RE = re.compile(_HS_DEF_EQ)


def _hs_binds_here(stripped: str) -> bool:
    """A line with a lone `=` outside brackets is a definition (`go r@(p:rs) ".." = ...`), a sibling binding and no
    argument line: a function block is sliced from its first line, so its later siblings look more indented."""
    head = stripped[:200]
    for m in _HS_DEF_EQ_RE.finditer(head):
        before = head[: m.start()]
        if before.count("(") + before.count("[") + before.count("{") <= before.count(")") + before.count(
            "]"
        ) + before.count("}"):
            return True
    return False


_HS_STRING = re.compile('"(?:[^"\\\\\n]|\\\\.)*"')


def _hs_applies_from_below(stripped: str, indent: int, head_indent: int) -> bool:
    """#10128: two lines that apply the head above even at its own indent. A `$` line (`$ fixNS` / `$ removeAttr r`)
    is never a statement of its own; nor is a list or string line, unless it binds (`[a] <- ..`). Column 0 is left
    to the top level."""
    if stripped.startswith(("$ ", "$! ")):
        return indent >= head_indent
    if not (indent == head_indent > 0 and stripped.startswith(("[", '"'))):
        return False
    return _HS_BINDING_OPS.isdisjoint(_HS_TOKEN.findall(_HS_STRING.sub('""', stripped)))


def _hs_join_continuations(text: str) -> str:
    """#6454: a head alone at the end of a line, its arguments on the following more-indented lines
    (`foo` / `  bar` / `  (baz x)`), is one application. The newline becomes a space so the juxtaposition rule
    sees the arguments on the head's line. A line at the head's own indent is a new statement and never joins."""
    if "\n" not in text:
        return text
    out: list[str] = []
    head_indent = -1
    for line in text.split("\n"):
        stripped = line.lstrip(" \t")
        indent = len(line) - len(stripped)
        if head_indent >= 0 and (
            (
                indent > head_indent
                and _HS_ARG_LINE.match(stripped)
                and not _HS_JOIN_NOT_ARG.match(stripped)
                and not _hs_binds_here(stripped)
            )
            or _hs_applies_from_below(stripped, indent, head_indent)
        ):
            out[-1] += " " + stripped
            continue
        head_indent = -1
        out.append(line)
        body = line.rstrip(" \t")
        tail = body.rsplit(None, 1)[-1].lstrip("(") if body.strip() else ""
        if tail and tail not in _HS_JOIN_NOT_HEAD and "--" not in body and _HS_BARE_HEAD.fullmatch(tail):
            before = body[: len(body) - len(tail)].rstrip()
            # #10128: also a head that opens a bracket (`(M.fromList`) and a qualified head after `<>`
            applies = not before or before.endswith((*_HS_JOIN_PREV, "(")) or ("." in tail and before.endswith("<>"))
            if applies and not _HS_DECL_START.match(line):
                head_indent = indent
    return "\n".join(out)


_HS_ID = "[" + ID_CONTINUE + "']*"
# #10128: the `$` may end its line (`unlines $`, the argument below), and a string argument may be followed by another
# (`T.replace "a" "b" s`).
# #10128: a `\` argument is a lambda; `ws \\ xs` is an operator and leaves `ws` an operand.
# #10128: any operator may follow a string argument (`Str "a" : x`, `get "k" !! 0`, `f "a" ~= x`).
_HS_OPERATOR_CHARS = "!#$%&*+./<=>?@\\\\^|~:" + "-"
_HS_ARG_START = (
    "(?=[ \t]+(?:["
    + ID_START
    + "0-9(\\[']|\\\\(?![#$%&*+./<=>?^|:\\\\-])|[!~](?=[(\\["
    + ID_START
    + "])|@(?=[(\\['\"]|["
    + ID_START
    + '])|\\$!?(?:[ \t]|\r?(?m:$))|"[^"\\n]*"[ \t]+\\$[ \t]|"[^"\\n]*"[ \t]*(?m:$)|"[^"\\n]*"[ \t]*[)\\],}]'
    + '|"[^"\\n]*"[ \t]+(?:["'
    + _HS_OPERATOR_CHARS
    + "]|["
    + ID_START
    + "0-9(\\[])))(?![ \t]+(?:then|else|of|in|where|deriving|as|hiding|qualified)\\b)"
)
# #6454: a `<-` after a `|` is a comprehension generator or guard (`[Foo 1 | y <- ys]`), not the bind that makes the head a pattern.
#
# #6454: a `->` reached only past a lambda backslash, `of`, `then` or `else` is not this head's case-arm arrow
# (`Foo x $ \y -> y`, `case Foo y of z -> z`, `if Foo y then \z -> z else id`): the head is an application.
_HS_ARROW_SCAN = "(?:(?!\\\\|\\b(?:of|then|else)\\b)[^\\n()]){0,80}?->"
_HS_PATTERN_TAIL = "(?![^\\n|]{0,120}?<-|[^\\n]{0,120}?" + _HS_DEF_EQ + "|" + _HS_ARROW_SCAN + ")"

# #6454: a constructor head followed by a record brace (`Foo{..}`, `Foo { a = 1 }`) is a record construction. A brace
# group closed on its own line and followed by `=`, `<-` or `->` is a record pattern (`f Foo{..} = ..`).
_HS_REC_BRACE = "(?=[ \t]*\\{(?![^{}\n]{0,200}\\}[ \t)\\]]*(?:<-|->|" + _HS_DEF_EQ + ")))"


# #6454: a prime ending an identifier (`t'`, `go'`) is part of the name. The shared literal shield pairs two primes
# on one line (`Just (_, t') -> case T.unsnoc t' of`) as a char literal and blanks the code between. Before the
# shield each one becomes a letter-class stand-in (a modifier prime, built with chr()); `_hs_restore_primes` puts the
# prime back for the `calls_out` pattern. A real char literal (`'a'`, `'\n'`) is matched first and left alone.
# #10128: EVERY other prime is masked, not only the first after a name: `x''`, a Template Haskell quote (`'foo`,
# `''Foo`) and a promoted constructor (`'True`) paired up the same way.
_HS_PRIME_STAND_IN = chr(0x2B9)
_HS_PRIME_OR_CHAR = re.compile(r"(?<![" + ID_CONTINUE + r"'])'(?:\\[^\n][^\n']{0,7}|[^'\\\n])'|'")


def _hs_mask_primes(text: str) -> str:
    if "'" not in text:
        return text
    return _HS_PRIME_OR_CHAR.sub(lambda m: m.group(0) if len(m.group(0)) > 1 else _HS_PRIME_STAND_IN, text)


def _hs_restore_primes(text: str) -> str:
    """`_calls_out_rewrite`: runs after the shield, so the names the pattern reads carry their primes again."""
    return text.replace(_HS_PRIME_STAND_IN, "'")


# #10128 (contract C3): a constructor in a PATTERN is no call. `_hs_blank_patterns` walks each shielded line's tokens and
# blanks the pattern spans the regex cannot bound (brackets, braces, guards on later lines). A span holding anything a
# pattern cannot (an operator, a view-pattern arrow, `$`, a lambda, a layout keyword) is left alone, so no call is lost.
_HS_TOKEN = re.compile(
    "\"[^\"\n]*\"|'(?:\\\\[^'\n]{1,8}|[^'\\\\\n])'"
    + "|(?:["
    + CAPITAL
    + "]["
    + ID_CONTINUE
    + "']*\\.){0,8}["
    + ID_CONTINUE
    + "]["
    + ID_CONTINUE
    + "'#]*"
    + "|[()\\[\\]{},;`]|[!#$%&*+./<=>?@\\\\^|~:-]+|[^ \t]"
)
_HS_OPENERS = frozenset("([{")
_HS_CLOSERS = frozenset(")]}")
_HS_SYMBOLS = frozenset("!#$%&*+./<=>?@\\^|~:-")
_HS_PATTERN_OPS = frozenset(":@!~-")
_HS_NOT_PATTERN = frozenset({"case", "do", "else", "if", "in", "let", "mdo", "of", "proc", "rec", "then", "where"})
_HS_SPAN_TOKENS = 80  # a longer pattern is left alone, which keeps the walk linear


def _hs_is_pattern(words: list[str]) -> bool:
    """True when the tokens can all belong to one pattern (or a clause head and its argument patterns)."""
    open_brackets: list[str] = []
    for word in words:
        if word in _HS_OPENERS:
            open_brackets.append(word)
        elif word in _HS_CLOSERS:
            if not open_brackets:
                return False
            open_brackets.pop()
        elif word in _HS_NOT_PATTERN or word in (";", "`"):
            return False
        elif word == ",":
            if not open_brackets:
                return False
        # `=` and `..` belong to a record pattern's braces only
        elif word[0] in _HS_SYMBOLS and not (
            set(word) <= _HS_PATTERN_OPS or (word in ("=", "..") and "{" in open_brackets)
        ):
            return False
    return not open_brackets


def _hs_span_start(words: list[str], end: int, stops: frozenset[str]) -> int:
    """Index of the first token of the pattern that ends before `words[end]`: walk back to the line start or to a
    token in `stops` outside brackets. -1 when something else comes first."""
    depth = 0
    for i in range(end - 1, max(-1, end - 1 - _HS_SPAN_TOKENS), -1):
        word = words[i]
        if word in _HS_CLOSERS:
            depth += 1
        elif depth:
            if word in _HS_OPENERS:
                depth -= 1
        elif word in stops:
            # `case` opens a pattern only as `\case`
            return i + 1 if word != "case" or (i and words[i - 1] == "\\") else -1
        elif (
            word in _HS_OPENERS
            or word in _HS_NOT_PATTERN
            or word == ","
            or (word[0] in _HS_SYMBOLS and not set(word) <= _HS_PATTERN_OPS)
        ):
            return -1
    return 0 if end <= _HS_SPAN_TOKENS else -1


# what may stand just before a pattern that ends on `->`, on `<-` (a bind or pattern guard) and on a guard `|`
_HS_BEFORE_ARROW = frozenset({"of", "case", "\\", ";", "{"})
_HS_BEFORE_BIND = frozenset({"do", "|", ",", ";", "{"})
_HS_BEFORE_GUARD = frozenset({"of", ";", "{"})


def _hs_guards_follow(lines: list[str], at: int) -> bool:
    """The next non-blank line is a deeper `|` guard, so line `at` is a clause head or an alternative's pattern."""
    indent = len(lines[at]) - len(lines[at].lstrip(" \t"))
    for i in range(at + 1, min(len(lines), at + 8)):
        stripped = lines[i].lstrip(" \t")
        if stripped:
            return len(lines[i]) - len(stripped) > indent and stripped[0] == "|" and stripped[1:2] not in ("|", "]")
    return False


_HS_HEAD_LINES = 8  # a clause head is read over at most this many lines, which keeps the pass linear


def _hs_split_head_end(lines: list[str], at: int) -> list[tuple[int, int, int]]:
    """#10128: the argument spans `(line, start, end)` of a clause head whose `=` or `|` sits on a later, deeper line
    (`f (A x) (B y)` / ` = ..`, or a bracket left open across lines). Empty when line `at` opens no such head: every
    token between the name and that terminator must be able to stand in a pattern."""
    indent = len(lines[at]) - len(lines[at].lstrip(" \t"))
    words: list[str] = []
    spans: list[tuple[int, int, int]] = []
    depth = 0
    for row in range(at, min(len(lines), at + _HS_HEAD_LINES)):
        line = lines[row]
        stripped = line.lstrip(" \t")
        if not stripped:
            continue  # #10128: a blank or blanked comment line does not end the head
        if row > at and len(line) - len(stripped) <= indent:
            return []
        tokens = list(_HS_TOKEN.finditer(line))
        if row == at:
            if tokens[0].group(0) in ("where", "let"):
                tokens = tokens[1:]
            if not tokens or not tokens[0].group(0)[0].islower() or tokens[0].group(0) in _HS_NOT_ATOM:
                return []
            tokens = tokens[1:]
        end = len(tokens)
        for i, token in enumerate(tokens):
            word = token.group(0)
            if word in _HS_OPENERS:
                depth += 1
            elif word in _HS_CLOSERS:
                depth -= 1
            elif word in ("=", "|") and depth == 0:
                end = i
                break
        if end:
            words += [t.group(0) for t in tokens[:end]]
            spans.append((row, tokens[0].start(), tokens[end - 1].end()))
        if end < len(tokens):
            return spans if row > at and words and _hs_is_pattern(words) else []
        if len(words) > _HS_SPAN_TOKENS:
            return []
    return []


def _hs_blank_patterns(text: str) -> str:
    lines = text.split("\n")
    for at, line in enumerate(lines):
        if line.strip():
            for row, lo, hi in _hs_split_head_end(lines, at):
                lines[row] = lines[row][:lo] + " " * (hi - lo) + lines[row][hi:]
    previous = ""
    for at, line in enumerate(lines):
        if not line.strip():
            continue
        # a line that continues a boolean condition holds an expression, never a new pattern
        continued, previous = previous.endswith(("&&", "||")), line.rstrip()
        tokens = list(_HS_TOKEN.finditer(line))
        words = [t.group(0) for t in tokens]
        spans: list[tuple[int, int]] = []
        depth = 0
        for i, word in enumerate(words):
            if word in _HS_OPENERS:
                depth += 1
            elif word in _HS_CLOSERS:
                depth -= 1
            elif word == "->":
                spans.append((_hs_span_start(words, i, _HS_BEFORE_ARROW), i))
            elif word == "<-":
                spans.append((_hs_span_start(words, i, _HS_BEFORE_BIND), i))
            elif word == "|" and depth == 0:
                spans.append((_hs_span_start(words, i, _HS_BEFORE_GUARD), i))
        if not spans and _hs_guards_follow(lines, at):
            # the head name of a clause stays; its argument patterns go
            spans.append((1 if words[0][0].islower() else 0, len(words)))
        for first, end in spans:
            if 0 <= first < end and not (first == 0 and continued) and _hs_is_pattern(words[first:end]):
                lo, hi = tokens[first].start(), tokens[end - 1].end()
                line = line[:lo] + " " * (hi - lo) + line[hi:]
        lines[at] = line
    return "\n".join(lines)


_HS_LINE_ENDS = frozenset({"->", "<-", "=", "|"})  # at bracket depth 0, ends a line's pattern region
_HS_NOT_VIEW = frozenset({"\\", "case", "of", "if", "then", "else", "let", "do", "=", "|", "<-", "::"})


def _hs_head_ends_below(lines: list[str], at: int) -> bool:
    """#10128: line `at` is a clause head whose `=` or `|` opens a later, deeper line."""
    words = lines[at].split(None, 2)
    if words[0] in ("where", "let"):
        words = words[1:]
    if not words or not words[0][0].islower() or words[0] in _HS_NOT_ATOM:
        return False
    indent = len(lines[at]) - len(lines[at].lstrip(" \t"))
    for i in range(at + 1, min(len(lines), at + _HS_HEAD_LINES)):
        stripped = lines[i].lstrip(" \t")
        if stripped:
            token = _HS_TOKEN.match(stripped)
            return len(lines[i]) - len(stripped) > indent and token is not None and token.group(0) in ("=", "|")
    return False


def _hs_open_views(text: str) -> str:
    """#10128: `(trim -> path)` in a clause head or an alternative applies the view function and binds a pattern. The
    function stays, its arrow reading as `$`; every other token of the pattern region (the constructors) is blanked.
    A line of a type signature, where the same shape is a function type, is left alone."""
    if "->" not in text:
        return text
    lines = text.split("\n")
    previous = ""
    for at, line in enumerate(lines):
        if not line.strip():
            continue
        before, previous = previous, line.rstrip()
        if "->" not in line or "::" in line or before.endswith(("->", "=>", "::")):
            continue
        tokens = list(_HS_TOKEN.finditer(line))
        opened: list[int] = []  # per open bracket, the index of its last `(`, `[` or `,`
        views: list[tuple[int, int]] = []  # (that index, the view arrow's index)
        end = -1
        for i, token in enumerate(tokens):
            word = token.group(0)
            if word in _HS_OPENERS:
                opened.append(i)
            elif word in _HS_CLOSERS:
                if opened:
                    opened.pop()
            elif word == "," and opened:
                opened[-1] = i
            elif word in _HS_LINE_ENDS and not opened:
                end = i
                break
            elif word == "->":
                first = opened[-1]
                if first + 1 < i <= first + _HS_SPAN_TOKENS and _HS_NOT_VIEW.isdisjoint(
                    t.group(0) for t in tokens[first + 1 : i]
                ):
                    views.append((first, i))
        if end < 0 and views and _hs_head_ends_below(lines, at):
            end = len(tokens)
        if end < 0 or not views:
            continue
        kept = {k for first, arrow in views for k in range(first, arrow)}
        chars = list(line)
        for i, token in enumerate(tokens[:end]):
            if i not in kept:
                chars[token.start() : token.end()] = " " * (token.end() - token.start())
        for _, arrow in views:
            chars[tokens[arrow].start() : tokens[arrow].end()] = "$ "
        lines[at] = "".join(chars)
    return "\n".join(lines)


_HS_BRACE_OR_WORD = re.compile("[{}]|" + _HS_DEF_EQ)
# #3641: possessive bounded run (no arrow or `=` starts with its characters): same matches
_HS_AFTER_PATTERN = re.compile("[ \t\n)\\]]{0,80}+(?:<-|->|" + _HS_DEF_EQ + ")")
_HS_ENDS_PATTERN_HERE = re.compile(r"[ \t)\]]{0,80}+(?:<-|->|" + _HS_DEF_EQ + ")")
_HS_LAYOUT_BRACE = re.compile("(?<![" + ID_CONTINUE + "'])(?:do|mdo|of|where|let|rec)[ \t\n]*$")


def _hs_blank_split_pattern(text: str, brace: int, chars: list[str]) -> None:
    """#10128: blank the constructors before the `{` of a record pattern that closes on a later line."""
    for token in reversed(list(_HS_TOKEN.finditer(text, text.rfind("\n", 0, brace) + 1, brace))):
        word = token.group(0)
        if word in _HS_NOT_PATTERN or (word[0] in _HS_SYMBOLS and not set(word) <= _HS_PATTERN_OPS):
            return
        if word.rsplit(".", 1)[-1][:1].isupper():
            chars[token.start() : token.end()] = " " * len(word)


def _hs_field_equals(text: str) -> str:
    """#10128: the `=` of a record construction or update (`x{ a = Just y }`) defines nothing, yet read as a
    definition `=` it turned the constructor before it into a pattern. It becomes `;`. A brace group followed by
    `=`, `<-` or `->` is a record pattern and keeps its own; one spanning lines also loses its constructors."""
    if "{" not in text:
        return text
    chars = list(text)
    opened: list[tuple[int, bool, list[int]]] = []  # (the `{` offset, a layout block, the `=` offsets)
    for m in _HS_BRACE_OR_WORD.finditer(text):
        word = m.group(0)
        if word == "{":
            layout = bool(_HS_LAYOUT_BRACE.search(text, max(0, m.start() - 40), m.start()))
            opened.append((m.start(), layout, []))
        elif word == "=":
            if opened:
                opened[-1][2].append(m.start())
        elif opened:
            brace, layout, equals = opened.pop()
            if layout:
                continue
            if not _HS_AFTER_PATTERN.match(text, m.end()):
                for offset in equals:
                    chars[offset] = ";"
            # same line only: a later `<-` is the next statement's, its binder already blanked
            elif text.find("\n", brace, m.start()) >= 0 and _HS_ENDS_PATTERN_HERE.match(text, m.end()):
                _hs_blank_split_pattern(text, brace, chars)
    return "".join(chars)


# #10128: `proc` is System.Process's function, except as arrow notation's keyword (`proc pat -> cmd`).
_HS_ARROW_PROC = re.compile(
    "(?<![" + ID_CONTINUE + "'.])proc(?=[ \t]+(?:(?!\\b(?:of|then|else)\\b)[^\n$=|\\\\]){0,80}?->)"
)


def _hs_calls_out_rewrite(text: str) -> str:
    """`_calls_out_rewrite`: blank the pattern positions, then give the names their primes back."""
    if "proc" in text:
        text = _HS_ARROW_PROC.sub("    ", text)
    text = _hs_field_equals(_hs_blank_patterns(_hs_open_views(text)))
    return _hs_restore_primes(_HS_GUARD_BINDER_RE.sub(lambda m: " " * len(m.group(0)), text))


# #10128: under a line holding one of these, a deeper line may open a layout item, not continue an application
_HS_LAYOUT_WORDS = frozenset({"do", "mdo", "of", "let", "where", "rec"})
_HS_BINDING_OPS = frozenset({"=", "<-", "->", "::"})
_HS_NOT_ATOM = _HS_NOT_PATTERN | _HS_JOIN_NOT_HEAD


def _hs_is_atom(word: str) -> bool:
    """A name, literal or closed bracket: what can stand as the head or an argument of an application."""
    return word in _HS_CLOSERS or ((word[0].isalnum() or word[0] in "_\"'") and word not in _HS_NOT_ATOM)


def _hs_mark_continued_args(text: str) -> str:
    """#10128: under a line that ends in an application (`grabKey d k w True`), a more indented line continues it, so
    its first name is an argument. That name becomes a right-aligned `0` of the same width: neither it nor the word
    after it then reads as a head. Reads the original lines (a blanked definition head would fake the indent); the
    block's first line is never the anchor, since slicing took its indent."""
    lines = text.split("\n")
    anchor = -1  # indent of the line that began the open application
    for at, line in enumerate(lines):
        words = _HS_TOKEN.findall(line)
        if not words:
            anchor = -1
            continue
        indent = len(line) - len(line.lstrip(" \t"))
        first = words[0]
        plain = _HS_BINDING_OPS.isdisjoint(words)
        continued = plain and 0 <= anchor < indent and (first[0].isalpha() and _hs_is_atom(first))
        if continued:
            lines[at] = line[:indent] + "0".rjust(len(first)) + line[indent + len(first) :]
        # #10128: `let f x = g a b` / `where ..` binds at the NAME's column; a deeper line continues its application
        bound = first in ("let", "where") and len(words) > 3 and "=" in words
        if not (_HS_LAYOUT_WORDS.isdisjoint(words[1:] if bound else words) and _hs_is_atom(words[-1])):
            anchor = -1
        elif not continued:
            applies = (at or bound) and len(words) > 1 and _hs_is_atom(words[-2])
            column = line.index(words[1], indent + len(first)) if bound else indent
            anchor = column if applies else -1
    return "\n".join(lines)


def _hs_calls_out_pre_shield(text: str) -> str:
    """Module-level, not a lambda: spawn-start pool workers pickle each language's rules (#3913, #7852)."""
    bound = _hs_bound_names(text)
    text = _hs_mark_continued_args(_hs_backtick_ops(_hs_join_continuations(text), bound))
    return _hs_mask_primes(_hs_apply_bare(text, bound))


# #10128: `when` / `unless` are functions, so the name after one is its first argument, not a head.
_JUXTAPOSITION = (
    r"|(?:(?m:^)[ \t]*(?!(?:[^\n={}]|\{[^{}\n]*\}){0,200}" + _HS_DEF_EQ + ")|"
    # #10128: the dot of a qualified name (`map T.singleton xs`) is no composition; its head follows what precedes `T`
    r"(?:\$!|<\$!>|[$%&*+./<=>?^|-]{1,4}(?!(?<=["
    + ID_CONTINUE
    + r"']\.)["
    + ID_START
    + r"])|(?<![:!#$%&*+./<=>?^|@\\~-]):(?![:!#$%&*+./<=>?^|@\\~-])|(?<!\\)\(|[\[,;{]|\b(?:then|else|in|do|if|case)(?!["
    + ID_CONTINUE
    + "]))[ \t]*)"
    r"(?=(?:[" + CAPITAL + "]" + _HS_ID + r"\.){0,4}"
    r"((?!_)["
    + SMALL
    + "]"
    + _HS_ID
    + _HS_ARG_START
    + "|["
    + CAPITAL
    + "]"
    + _HS_ID
    + "(?:"
    + _HS_PATTERN_TAIL
    + _HS_ARG_START
    + "|"
    + _HS_REC_BRACE
    + ")"
    # #10128: a constructor compared against (`s /= Just w -> ..`) is an expression, whatever follows on the line
    + "|(?<=[=/]=[ \t])["
    + CAPITAL
    + "]"
    + _HS_ID
    + _HS_ARG_START
    + ")"
    + ")"
)

# #6454: the left side of a definition (`f (Foo a) = ...`, `let g (x, y) = ...`, `where h x = ...`) binds
# names. It starts a line, optionally after `let` / `where`, and runs to the first single `=` (a `==`
# or `<=` before it, or a record brace, `$`, lambda or `<-`, means the line is an expression, not a
# definition, and nothing is masked).
# #10128: a guard ends the left side too (`f x | ok x = ..`), so the `=` form stops at a lone `|`; the head before a
# guard is blanked in `_hs_calls_out_rewrite`, after the layout passes (a blanked head leaves a bare `|` line under the
# line above, which then reads as a clause head). Every bracket before the `|` is closed (a comprehension's `|` is
# not). The `|` stays, so the guard's call still follows an operator. A `->` is a view pattern, which `_hs_open_views`
# handles.
_HS_LONE_BAR = "(?<![|!#$%&*+./<=>?@^~:-])\\|(?![|!#$%&*+./<=>?@^~:\\]-])"
_HS_GUARD_ATOM = (
    "(?:[^\n={}$\\\\<|()\\[\\]-]|-(?!>)|\\((?:[^()\n]|\\([^()\n]{0,80}\\)){0,80}\\)|\\[[^\\[\\]|\n]{0,80}\\])"
)
# #3641: the head name is possessive: a shorter head only spends atoms on its own letters and reaches no new end, so
# same matches, and `_HS_GUARD_BINDER_RE` / `_HS_BINDER_LHS` no longer retry every split of a long name
_HS_BINDER_HEAD = (
    "(?m:^)[ \t]*(?:(?:let|where)[ \t]+)?(?!(?:if|then|else|case|of|do|in)[ \t])[" + SMALL + "]" + _HS_ID + "+"
)
_HS_GUARD_BINDER_RE = re.compile(_HS_BINDER_HEAD + _HS_GUARD_ATOM + "{0,200}?(?=" + _HS_LONE_BAR + ")")
_HS_BINDER_LHS = _HS_BINDER_HEAD + "(?:(?!" + _HS_LONE_BAR + ")(?:[^\n={}$\\\\<-]|-(?!>))){0,200}?" + _HS_DEF_EQ

DEFINITION: dict[str, Any] = {
    "_meta": {
        "target_version": "GHC 9.14.1+ (Linear Types, cases, Type Abstractions, RecordDotSyntax)",
        "last_updated": "2026-02-18",
        "blueprint_version": "v5.0",
        "status": "production",
    },
    # COMPREHENSIVE SURFACE AREA: Standard source, literate Haskell, and C-preprocessor Haskell.
    "extensions": [".hs", ".lhs", ".hsc", ".ghci"],
    # ABSOLUTE IDENTITY & EXACT FILENAMES: Cabal custom setup scripts that evaluate as pure Haskell.
    "exact_matches": ["Setup.hs", "Setup.lhs"],
    # ECOSYSTEM ANCHORS & DISAMBIGUATION: Primary sibling extensions, Stack configs, and Cabal manifests to anchor the ecosystem.
    "discriminators": [".hs", ".lhs", "stack.yaml", "cabal.project", ".cabal"],
    # EXECUTION SIGNATURES: Interpreters found on Line 1 for script-based Haskell execution.
    "shebangs": ["runhaskell", "runghc", "stack", "ghci"],
    # UPGRADED: Maps to Family 5 (Hybrid Dash) -- #621: this comment
    # named the wrong family; "Hybrid Dash"/multi_style_dash doesn't
    # nest, and this rationale explicitly says Haskell's blocks DO nest.
    # "recursive_block_haskell" reuses the same iterative nested-peel
    # algorithm as recursive_block (Rust/Swift/Dart/Scala) with
    # Haskell's own -- / {- / -} tokens instead of C-style ones. Was
    # "standard_block" until now, meaning zero comment stripping at all
    # (standard_block never used the `--`/`{-`/`-}` tokens).
    # Rationale: Uses '--' for lines and '{- -}' for blocks, which strictly supports recursive nesting.
    "lexical_family": "recursive_block_haskell",
    # #10715: in these files only bird-track lines and `\begin{code}` blocks are code, for imports.
    "import_literate_extensions": (".lhs",),
    # #2540: Haskell module names are necessarily capitalized (`import A`),
    # while on-disk file names may not match that casing exactly -- exact-case
    # lookup makes `import A` miss `a.hs` and the whole DAG for the repo goes
    # invisible. The dependency DAG's import-token -> file lookup
    # (network_risk_sensor.py) case-folds for this language; exact-case
    # matches still win first.
    "case_insensitive_imports": True,
    # #10717: an `import` inside a string literal (a string gap `\<newline>\` included) is text. Block comments, line
    # comments and char literals (`'"'` opens no string; a primed name `f'` is no char literal) are walked so a quote
    # inside one never opens a string.
    # #10715: `open` consumes an unclosed quote, so it is read once, not once from every later quote. It hides
    # nothing (galaxyscope._literal_text_test).
    "import_skip_literal_spans": (
        r"\{-[\s\S]*?(?:-\}|\Z)"
        r"|(?<![!#$%&*+./<=>?@\\^|~:\-])--+(?![!#$%&*+./<=>?@\\^|~:])[^\n]*"
        r"|\"(?:[^\"\\]|\\[\s\S])*+\""
        r"|(?<![\w'])'(?:\\(?:[^\n'][^\n']{0,8})?|[^'\\\n])'"
        r"|(?P<open>\"(?:[^\"\\]|\\[\s\S])*+)"
    ),
    "rules": {
        # Epic #3264: Explicitly declare the structural invocation paradigm
        "calls_out": re.compile(
            r"(?<!["
            + ID_CONTINUE
            + r"'])(?:(?<!["
            + ID_CONTINUE
            + r"']["
            + " \t"
            # #10128: a name after a closed bracket or a string is an argument (`(-) ns (0:ns)`), and a `(`
            # on a later line is no part of this application (a real one is joined before the shield)
            + r"])(?<![)\]}\"][ \t])(?=(?!_)["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"']*[ \t]*\())((?!_)["
            + SMALL
            + r"]["
            + ID_CONTINUE
            + r"']*)"
            # #3814: the `\b` it ended on, in the same class -- a name may end on a combining mark
            # (Tamil's virama, a decomposed accent), where `\b` sees no word end
            # #10128: nor before its prime (`foo' (x)` is no call of `foo`); a primed name ends on the prime
            r"(?:(?<=["
            + ID_CONTINUE
            + r"])(?!["
            + ID_CONTINUE
            + r"'])|(?<=')(?!["
            + ID_CONTINUE
            + r"'])|(?<!["
            + ID_CONTINUE
            + r"])(?=["
            + ID_CONTINUE
            + r"]))"
            # #6454: application by juxtaposition (`f x y`, `Box x`). Group 2 is the head of an
            # application: a name that starts a statement or follows an operator, an opening
            # bracket, a comma or a layout keyword, and is itself followed by an argument.
            # Argument tokens are never captured (`x` in `f x`).
            + _JUXTAPOSITION
        ),
        "_calls_out_pre_shield": _hs_calls_out_pre_shield,
        "_calls_out_rewrite": _hs_calls_out_rewrite,
        "_calls_out_ignore": frozenset(
            {
                "where",
                "module",
                "data",
                "import",
                "if",
                "then",
                "else",
                "let",
                "in",
                "case",
                "of",
                "do",
                "as",
                "qualified",
                # #6454: the juxtaposition rule reads `hiding (x)`-style heads
                "hiding",
                "deriving",
                "type",
                "newtype",
                "class",
                "instance",
                "forall",
                "mdo",
                "rec",
                "infix",
                "infixl",
                "infixr",
                "default",
                "foreign",
            }
        ),
        # #6454: a type signature (own line or inline `:: T`) names types, not constructor calls; the left
        # side of a definition binds names, it does not call them
        "_calls_out_masked_blocks": re.compile(
            r"(?m:^)[ \t]*[^\n=()]{0,120}::[^\n]*(?:(?:(?<=->|=>|::)\n[ \t]+|\n[ \t]+(?:->|=>|::))[^\n]*){0,40}|::[^\n()=,]{0,200}|"
            + _HS_BINDER_LHS
        ),
        # --- PHASE 1: LOGIC TOPOLOGY & STRUCTURE ---
        # branch: decisions that split flow. Includes guards (|) and modern \cases.
        "branch": re.compile(r"\b(if|else|case|MultiWayIf)\b|\\cases?|^[ \t]*\|", re.M),
        "short_circuit": re.compile(r"&&|\|\|"),
        # args (Calls & Signatures With Arguments). Captures type signatures, lambda bindings, and explicit @type apps.
        # #1209: the type-signature and lambda-parameter spans wrapped in
        # their own capture groups (was only reachable via group(0), the
        # whole match including the leading "::"/"\") so detector.py's
        # counter isolates just the real type/parameter text. Group 1
        # (the `::` type signature) is named in `_args_arrow_count_groups`
        # below, which routes it to detector.py's
        # `_count_haskell_type_arrows` -- curried arity from top-level
        # arrow count -- since neither the comma-list nor whitespace-
        # token fallback used by every other language maps onto
        # Haskell's syntax (and unlike every other branch here, a real
        # signature can have ZERO arrows, e.g. `noop :: IO ()`, so this
        # can't be inferred from content shape the way the other
        # branches are). Group 2 (lambda params, space-separated like
        # Scheme) already gets a correct count from the existing
        # whitespace-split fallback, no special-casing needed.
        # #1505 (follow-up): Group 3 is a signature-less function EQUATION's
        # own LHS pattern list (`name pat1 pat2 = ...`) -- the exact shape
        # func_start's own equation-form alternative anchors on (see that
        # rule's comment below), needed because typeclass instance methods
        # and where/let-local helpers routinely have no restated `::`
        # signature at all, so group 1 never fires for their block and args
        # silently measured 0 regardless of true arity. Anchored to the
        # ABSOLUTE start of the block (`^` with no re.M) so it only ever
        # reads the function's OWN first line, not some unrelated
        # `name ... =` deeper in the body. Named in
        # `_args_pattern_list_groups` below, which routes it to
        # detector.py's `_count_haskell_pattern_list` -- a naive
        # whitespace-split (the generic fallback every other language
        # uses) wrongly splits a single parenthesized compound pattern
        # like `(MetaList xs)` into two tokens, so this needs the same
        # kind of dedicated counter as group 1's arrow-counting. A guard
        # (`| cond = ...`) between the pattern list and the real `=`
        # isn't a shape this alternative understands and simply fails to
        # match (falls back to the pre-existing 0), not a regression.
        # #1616 (follow-up): extended this same group-3 alternative to also
        # accept a guard-only naming line (no `=` on the same line, just
        # immediately followed by `\n[ \t]+\|`), keeping it in sync with
        # func_start's own #1616 fix below.
        #
        # #1505 (follow-up, separate bug in the SAME rule): group 1's own
        # character classes never included "." -- real-world Haskell
        # overwhelmingly writes qualified/imported type names with a dot
        # (`T.Text`, `IO.Newline`, `M.Map`), and the moment the scan hit
        # that dot it fell out of the repetition entirely, truncating the
        # whole captured signature to whatever came before it (confirmed:
        # `inquotes :: T.Text -> T.Text` captured only `T` -- zero arrows
        # counted from a real 1-arrow signature, i.e. every arrow after
        # the first dotted type silently vanished). Added "." to both the
        # first-char and continuation classes; safe for `_count_haskell_
        # type_arrows` either way since it only scans for top-level "->"
        # substrings and doesn't care what other characters ride along
        # (e.g. a `forall a. a -> a` full-stop getting swept into the
        # capture is harmless noise, not a new miscount).
        #
        # #1564 (follow-up, same rule): group 3's own equation-anchored
        # alternative had the identical "let"-blocks-the-whole-line gap
        # func_start had (see that rule's own #1564 comment below) --
        # a same-line `let name args = expr` local binding never got its
        # args counted, since the reserved-word exclusion sat right after
        # `^[ \t]*` with no way to look past a leading "let ". Same fix:
        # an optional `(?:let[ \t]+)?` skipped before the exclusion.
        #
        # #1615 (follow-up, same rule): extended the same optional skip
        # to `where`, mirroring func_start's #1615 fix -- a same-line
        # `where name args = expr` binding is now found by func_start,
        # so args needs the identical `where`-skip or those newly-found
        # functions get a wrong (0) arg count instead of simply being
        # absent as before.
        "args": re.compile(
            r"::(?:[ \t\n]|--[^\n]*\n|\{-(?:[^-]|-(?!\}))*-\})*((?:["
            + ID_CONTINUE
            + r"\'.,()\[\]]|=>|->|⊸)(?:["
            + ID_CONTINUE
            + r"\'.\s,()\[\]]|=>|->|⊸)*)"
            r"|\\([" + ID_CONTINUE + r"\'\s,()\[\]{} -]+)->"
            r"|@[A-Z][" + ID_CONTINUE + r"\']*"
            r"|^[ \t]*(?:(?:let|where)[ \t]+)?(?!(?:let|in|where|do|mdo|if|then|else|case|of|module|import"
            r"|class|instance|data|type|newtype|deriving|foreign|default"
            r"|infixl|infixr|infix)\b)[" + ID_START + r"][" + ID_CONTINUE + r"']*[ \t]+"
            r"((?:\"[^\"\n]*\"|\([^()\n]*\)|\[[^\[\]\n]*\]|[" + ID_CONTINUE + r"'!]+)"
            r"(?:[ \t]+(?:\"[^\"\n]*\"|\([^()\n]*\)|\[[^\[\]\n]*\]|[" + ID_CONTINUE + r"'!]+))*)"
            r"[ \t]*(?:" + _HS_DEF_EQ + r"|\n[ \t]+\|)"
        ),
        # Which `args` capture-group index represents a `::` type
        # signature (routes to arrow-based counting in detector.py) --
        # see the comment on `args` above. Leading underscore excludes
        # this from the structural-signal scan loop (coding_analysis
        # skips any rule key starting with "_", same convention
        # `_dependency_capture` uses).
        "_args_arrow_count_groups": {1},
        # Which `args` capture-group index represents a signature-less
        # equation's own LHS pattern list -- routes to detector.py's
        # `_count_haskell_pattern_list` (#1505 follow-up). See the `args`
        # comment above for why this can't reuse the generic
        # comma/whitespace fallback.
        "_args_pattern_list_groups": {3},
        # structural_boundaries (Structural Keywords). Structural boundaries defining scope and data definitions.
        "structural_boundaries": re.compile(
            r"\b(module|data|type|newtype|class|instance|let|in|where|do|mdo|deriving|family|pattern|then|of)\b|%1\s*->|⊸"
        ),
        # 4. func_start: Executable Logic Anchors. Anchors executable logic (Type Signatures).
        # EXCLUDES data/type/class declarations to fix False Positives.
        # #1442: a plain `::` type signature is the ONLY thing the first
        # alternative below can anchor on -- but two extremely common
        # real-world patterns never have one: typeclass instance method
        # equations (the signature lives on the class declaration, not
        # restated per-instance, e.g. `toJSON PlainMath = String "plain"`)
        # and `where`-clause local helpers (Haskell allows -- and real
        # code commonly omits -- a signature on these). Both are instead
        # defined purely by a pattern-matched EQUATION: `name pattern...
        # = expr`, indented under an enclosing `instance ... where` or
        # `where` block. The second alternative anchors on that shape
        # directly: an indented (`[ \t]+`, deliberately excluding
        # column-0 -- unsigned top-level equations are a materially
        # different, still-open problem, see the issue) lowercase-led
        # identifier (real Haskell function/variable names can never
        # start uppercase, which is what lets this cleanly reject
        # constructor-headed patterns like `Just v = ...`), a reserved-
        # word exclusion (so `where`/`do`/`case`/etc. themselves can
        # never be mistaken for the bound name), then a lookahead
        # requiring at least one non-whitespace pattern token before an
        # unambiguous `=` (bounded to the current line via the `[^\n=]`
        # exclusion, so this can never cross into a later line's `=` --
        # each `=`-free line, e.g. every line of a `do` block that uses
        # `<-` instead, fails closed). The `(?<![!<>/])`/`(?![=>])`
        # guards keep `==`, `=>`, `<=`, `>=`, and `/=` from ever being
        # mistaken for the defining `=`; requiring a real pattern token
        # (not just more whitespace) before it is what excludes a bare
        # `name = expr` value binding (mirrors #1312's point-free
        # reasoning for the signature-anchored form -- zero args between
        # name and `=` means "value", not "function").  A given
        # function's 2nd+ pattern-matched clause (e.g. `toJSON`'s other
        # 5 equations in the example above) independently satisfies this
        # same alternative too; detector.py's `_slice_by_indentation`
        # dedups those against the block the first clause already
        # absorbed via the existing same-name-same-indent continuation
        # walk, rather than emitting one node per clause.
        # #1564: the reserved-word exclusion above (needed so `where`/
        # `do`/`case`/etc. can never be mistaken for the bound name)
        # sits immediately after `^[ \t]+`, so it also blocked the whole
        # line whenever it happened to START with the keyword `let` --
        # e.g. `let outputFile = fromMaybe "-" (optOutputFile opts)`,
        # a same-line `let name args = expr` local binding declared
        # inline in a `do` block. That shape's real name is never "let"
        # itself, just the token right after it, but the old lookahead
        # never got a chance to look past "let " to find it -- there's
        # no other position on the line where `^` can anchor a retry.
        # The new optional `(?:let[ \t]+)?` skips past a leading "let "
        # (if present) before applying the same exclusion+capture on
        # whatever follows, so `let name args = expr` now anchors on
        # `name` exactly like the pre-existing non-`let` equation form
        # -- while a bare multi-binding-block opener (`let` alone on its
        # own line, nothing before the next line's `=`) still can't
        # match, since the trailing `[ \t]+...=` lookahead has nothing
        # on that same line to satisfy either way.
        # #1615: extended the same optional-skip treatment to `where`
        # for same-line where-clause bindings, e.g.
        # `where matchTags tags = flip elem tags . T.toLower`.
        # #1616: the trailing `[ \t]+...=` lookahead above required an `=`
        # on the exact same line as the name and pattern list. This missed
        # guard-only equations (e.g. `isAllowedPunct c \n | cond = ...`)
        # where the `=` only appears on the indented guard lines below.
        # Extended the lookahead to accept either an unambiguous `=` on the
        # same line OR the line ending without an `=`/newline and immediately
        # followed by an indented guard `\n\3[ \t]+\|` (where `\3` is the
        # captured leading indent). Bounded and conservative:
        # this explicitly doesn't parse the indentation stack to prove the `|`
        # belongs to this binding vs. a sibling, but its limitation is
        # documented and ReDoS safe since the same-line prefix scan `[^\n=]*`
        # still fails closed if it hits a real `=` or crosses a newline.
        "func_start": re.compile(
            r"^[ \t]*(?:foreign\s+(?:import|export)\s+["
            + ID_CONTINUE
            + r"]+\s+(?:(?:unsafe|safe|interruptible)\s+)?(?:\"[^\"]*\"\s+)?)?(?!(?:data|type|newtype|class|instance|let|in|where|do|deriving)\b)(?:(["
            + ID_START
            + r"]["
            + ID_CONTINUE
            + r"\']*)|(\([^)]+\)))(?=(?:[ \t\n]|--[^\n]*\n|\{-(?:[^-]|-(?!\}))*-\})*::)"
            r"|^([ \t]+)(?:"
            + _HS_INLINE_LET
            + r"|(?:let|where)[ \t]+)?(?!(?:case|class|data|default|deriving|do|else|foreign|if|import|in|infix|infixl|infixr|instance|let|mdo|module|newtype|of|then|type|where)\b)(["
            + SMALL
            + r"]["
            + ID_CONTINUE
            + r"\']*)(?=[ \t]+[^\s={}](?:[^\n={}]|\{[^{}\n]{0,200}\})*"
            + _HS_DEF_EQ
            # #10128: guards below head an equation only under a line whose `[` all close: `pure [ x` / `| x <- xs`
            # is a comprehension
            + r"|[ \t]+(?=[^\s={}])(?:[^\n={}\[\]]|\{[^{}\n]{0,200}\}|\[(?:[^\[\]\n]|\[[^\[\]\n]{0,60}\]){0,200}\])+"
            + r"\n\3[ \t]+\|"
            # #10128: a guard on the head line, its `=` opening the next, deeper line
            + r"|[ \t]+(?=[^\s={}|])(?:[^\n={}\[\]|]|\[(?:[^\[\]\n]|\[[^\[\]\n]{0,60}\]){0,200}\])+"
            + _HS_LONE_BAR
            + r"[^\n]*\n\3[ \t]+"
            + _HS_DEF_EQ
            + r")",
            re.M,
        ),
        # class_start: Object / Entity Declarations. Defines structural entities and typeclass boundaries.
        # #3641: linear, same matches. A gap unit (blank, `--` line, `{- -}` block) has one end, so the gap loops are
        # possessive; the context `T a =>` tries "two words" before "one word holding a lowercase letter" (the old
        # backtracking order); the name's lookahead walks gap units and identifier characters and stops at the first
        # reachable terminator; a name failing it at its full length is retried only up to its last inner
        # `where`/`deriving` (the one shorter name the old lookahead could accept).
        "class_start": re.compile(
            r"^[ \t]*(?:data(?:\s+family)?|newtype|class|type(?:\s+family)?)"
            + _HS_CLS_GAP
            + r"*+(?:\([^)]+\)"
            + _HS_CLS_GAP
            + r"*+=>|[A-Z](?:"
            + _HS_CLS_ID
            + r"*+"
            + _HS_CLS_GAP
            + r"++"
            + _HS_CLS_SMALL
            + _HS_CLS_ID
            + r"*+|(?="
            + _HS_CLS_ID
            + r"*?"
            + _HS_CLS_SMALL
            + r")"
            + _HS_CLS_ID
            + r"*+)"
            + _HS_CLS_GAP
            + r"*+=>)?"
            + _HS_CLS_GAP
            + r"*+([A-Z](?:"
            + _HS_CLS_ID
            + r"*+(?=(?:(?!"
            + _HS_CLS_END
            + r")(?:"
            + _HS_CLS_GAP
            + r"|"
            + _HS_CLS_SMALL
            + r"(?:(?!"
            + _HS_CLS_END
            + r")"
            + _HS_CLS_ID
            + r")*+))*+"
            + _HS_CLS_END
            + r")|"
            + _HS_CLS_ID
            + r"*(?=where|deriving)))",
            re.M,
        ),
        # --- PHASE 2: RISK & STRUCTURAL INTEGRITY ---
        # safety (Defensive Checks: assert/try/guards): Functional safety (Maybe/Either) and exception brackets.
        # C1: type/data constructors invisible; the handled-absence ARM (Nothing ->) is the form. C2: pure/return are plumbing. C3: bracket/finally/onException are cleanup's (verified owner). Resolves haskell-finally-dual-cleanup-safety.
        "safety": re.compile(
            # #12170: also `assert` (C1 in every language, ruling 2026-12-28), the handled-failure arm `Left e ->`, the default forms
            # `fromRight` / `fromLeft`, `mask_`, the typed catch variants and an installed uncaught-exception handler.
            r"\b(?:try|catch|mask_?|uninterruptibleMask_?|fromMaybe|fromRight|fromLeft|catches|catchJust|handleJust|tryJust|catchAny|handleAny|tryAny|catchIO|setUncaughtExceptionHandler)\b(?!')"
            r"|\bNothing\s*->|(?<![\w'])Left[ \t]+(?:[a-z_][\w']{0,60}|\([^()\n]{0,120}\))[ \t]*->|(?<![\w'])assert(?=[ \t]+[(\w])"
        ),
        # safety_bypasses (Unsafe Constructs: unsafePerformIO and partial functions)
        "safety_bypasses": re.compile(
            # #12170: `error`, `throw` and `undefined` raise, so they are panics_and_aborts' (ruling 2026-12-27). Also unchecked indexing
            # and freezing, a pointer reinterpretation (2026-12-28), and an exception dropped unread.
            r"\b(?:unsafe(?:PerformIO|DupablePerformIO|InterleaveIO|Coerce#?|FixIO|Index|IndexM|Read|Write|Modify|Head|Last|Init|Tail|At|Freeze|Thaw|Slice|Take|Drop)"
            r"|fromJust|head|tail|init|last|cast(?:Ptr|FunPtr|ForeignPtr|FunPtrToPtr|PtrToFunPtr))\b"
            r"|(?<![\w'])_[ \t]*<-[ \t]*try\b"
            r"|\\[ \t]*\([ \t]*_\w*[ \t]*::[ \t]*\w*Exception[ \t]*\)[ \t]*->[ \t]*(?:pure|return)[ \t]*\(\)"
            r"|\\[ \t]*_\w*[ \t]*->[ \t]*(?:pure|return)[ \t]*\(\)[ \t]*\)[ \t]*::[ \t]*\w*Exception\b"
        ),
        # danger: High-Risk Execution. Forceful aborts and Debug-trace leaks in production.
        # #2878 contract C5: the trace family is debug output, not danger; `error "..."` is the
        # abort form (C1a).
        "high_risk_execution": re.compile(
            # #12170: also programs run, a process image replaced, a signal sent, and native or Haskell code loaded: applied, not named (C2).
            r"\b(?:die|exitWith|exitFailure|exitSuccess|exitImmediately)\b|\berror\s+\""
            r"|(?<![\w'])(?:callProcess|callCommand|readProcess(?:WithExitCode)?|readCreateProcess(?:WithExitCode)?|spawnProcess|spawnCommand|createProcess_?"
            r"|withCreateProcess|rawSystem|executeFile|signalProcess|dlopen|runInterpreter)(?=[ \t]+[\"\w(\[$=]|[ \t]*\n[ \t]+[\"(\[])|(?<![\w.'])system(?=[ \t]+[\"($])"
            # #12170, owner ruling 2026-12-29: a recursive tree delete, and a setuid or setgid bit set
            r"|(?<![\w'])(?:removeDirectoryRecursive|removePathForcibly|removeDirRecur|rmtree)(?=[ \t]+(?:[\"\w(\[$]|=<<)|[ \t]*\n[ \t]+[\"(\[])"
            r"|\bsetFileMode\b[^\n]{0,120}?\bset(?:User|Group)IDMode\b"
        ),
        # io: I/O & Network Boundaries. IO Monad and hardware interactions.
        "io": re.compile(
            # #12170: a console write (`putStrLn`, `hPutStrLn stderr`) is debug_prints' alone (ruling 2026-12-27); a write to another handle stays.
            # Also directory and file-system calls, sockets, HTTP and SQL client calls.
            r"\b(?:readFile'?|writeFile|appendFile|hGetContents'?|hGetLine|hGetChar|hGet|hGetBuf|hPutBuf|getContents|interact|openFile|openBinaryFile"
            r"|withFile|withBinaryFile|getLine|getChar|Socket|Connection|runDB)\b|\bhPut(?:Str|StrLn|Char|Builder)?\b(?![ \t]+(?:stderr|stdout)\b)"
            r"|(?<![\w'])(?:createDirectory(?:IfMissing)?|listDirectory|getDirectoryContents|doesFileExist|doesDirectoryExist|doesPathExist|getFileSize"
            r"|copyFile|renameFile|renameDirectory|renamePath|sendAll|sendMany|httpLbs|httpLBS|httpBS|httpJSON|httpNoBody)(?![\w']|[ \t]*[),:])"
            r"|(?<![\w'])(?:query|execute|executeMany|returning)_?(?=[ \t]+[a-z][\w']{0,60}[ \t]+[\"\[])"
        ),
        # api (Public / Exported Surface). Captured via module headers. Captures both explicit lists and implicit "all" exports.
        "api": re.compile(
            r"^[ \t]*module\s+[A-Z][" + ID_CONTINUE + r".]*(?:\s*\([^)]*\))?\s*where|\bforeign\s+export\b",
            re.M,
        ),
        # #2823: the plural form of #2774's `_visibility_export`. Naming a
        # function in an export statement is a visibility DECLARATION, not a
        # use, and `unreferenced_by_name`'s corollary 2 says a declaration must
        # not clear the flag -- but a Haskell module header names every exported
        # function at once inside one pair of parens, which no single-capture
        # rule can express. Group 1 is the whole list; detector.py records the
        # start offset of each name token in it. Measured on keyword-rosetta:
        # 12 of haskell's 13 probe functions read as REFERENCED with nothing
        # calling any of them (0.25 unreferenced per file against a 2.50 corpus
        # median), every one of them cleared by its own export list.
        #
        # The type signature above each equation is the language's other
        # declaration-shaped repetition of the name and needs no rule: the
        # slicer's span starts AT the signature, so it already reads as inside
        # the function's own definition rather than outside it.
        #
        # The `where` anchor is what bounds the list: `[^)]*` (which the `api`
        # rule above can afford, since it only needs to know a header is there)
        # stops at the first inner paren, and real export lists are full of
        # them -- `Opt(..)`, `HTMLMathMethod (..)`. The length cap is a
        # backtracking bound, ~3x the longest list in the crucible (Parsing.hs,
        # 7183 chars). A header with no export list (`module Main where`) has no
        # `(` to match and is skipped.
        "_visibility_export_list": re.compile(
            r"^module[ \t]+[A-Z][" + ID_CONTINUE + r".']*\s*\(([\s\S]{0,20000}?)\)\s*where",
            re.M,
        ),
        # flux: State Mutation. State mutation (IORef/MVar) and monadic binds (<-).
        "state_mutation": re.compile(
            # #2765 contract: one hit is a statement that writes a new value into state
            # that already exists. A declaration is not a write, even with an initializer,
            # so the assignment arm anchors a STATEMENT START to a bare lvalue -- a type
            # name in front of the lvalue breaks the match. `==` is excluded by the
            # operator set, a trailing-comma line (enum member / named argument) is not
            # a statement, and `++`/`--` must touch an operand (a run of dashes inside a
            # string literal is not an increment).
            # `IORef`/`TVar`/`MVar`/`StateT` in a type name mutable state (corollary 2) and
            # `<-` binds a name (corollary 3); the write is the operation on the cell.
            r"\b(?:modifyIORef'?|writeIORef|atomicModifyIORef'?|atomicWriteIORef|modifySTRef'?|writeSTRef"
            r"|writeTVar|modifyTVar'?|putMVar|modifyMVar_?|swapMVar|writeArray|writeSTArray|unsafeWrite|modify'?|put)\b"
            # #12170: a mutable vector's qualified write, and a write through a pointer
            r"|\b(?:MV|VM|MVector|MVU|UM|VUM|SM|VSM|UMV|SMV|MU|MS)\.(?:write|modify'?|modifyM|swap|set|copy|move|exchange)(?![\w'])"
            r"|(?<![\w.'])poke(?:ByteOff|ElemOff|Array0?)?(?=[ \t]+[\w(])|\b(?:copyBytes|moveBytes|fillBytes|copyArray|moveArray)(?=[ \t]+[\w(])"
        ),
        # 12. dead_code (Commented Logic / Deprecated Trails)
        # #7207: a statement's shape (`(...)`, a `=` binding, `... where`, an `import Mod`, a `putStrLn "..."`),
        # not just the keyword. `-- |` / `---` lines are doc or rules, not code.
        "dead_code": re.compile(
            commented_keyword_statement(
                "data|type|newtype|class|instance|let|where|import|putStrLn",
                marker=r"(?<![-!#$%&*+./<=>?@\\^|~:])--",
                extra=r"(?:(?<=data)|(?<=newtype)|(?<=class)|(?<=instance))[ \t]+[^\n]{1,200}[ \t]where[ \t]*(?m:$)"
                r"|(?<=import)[ \t]+(?:qualified[ \t]+)?[A-Z][\w.]{0,100}(?:[ \t]+(?:qualified|as[ \t]+[A-Z]\w{0,60}|hiding))?[ \t]*(?m:$)"
                r"|(?<=putStrLn)[ \t]+(?:\"|\$|show\b)[^\n]{0,200}(?m:$)",
            ),
            re.M,
        ),
        # doc: Structured Documentation. Haddock documentation markers.
        # #2882 contract C4: doc counts the block, not the author tag -- `-- @author` is ownership's alone.
        "doc": re.compile(r"--\s*\||--\s*\^|\{-\||--\s*@(?:param|return)"),
        # test: Testing & Assertions. Verification framework keywords (QuickCheck/Hspec).
        "test": re.compile(
            # #12170: also the framework's import line, HUnit and Hspec's remaining expectations, and Hspec's fixtures (`before x $`).
            r"\b(?:hspec|QuickCheck|prop_["
            + ID_CONTINUE
            + r"\']+|assertEqual|assertBool|assertFailure|assertString|expectationFailure|testGroup|testCase|testProperty"
            r"|should(?:Be|NotBe|Satisfy|NotSatisfy|Return|NotReturn|Throw|Contain|NotContain|MatchList|StartWith|EndWith))\b"
            r"|\b(?:describe|it|property)\s+\"|\bTest\.(?:Hspec|Tasty|HUnit)\b(?!\.QuickCheck)"
            r"|^[ \t]+(?:before|after|around)(?:_|All_?|With)?[ \t]+[\w(][^\n$]{0,120}\$(?=[ \t]|$)",
            re.M,
        ),
        # --- PHASE 3: ARCHITECTURE & DOMAIN SENSORS ---
        # concurrency: Temporal Static. STM, async, and thread forking.
        "concurrency": re.compile(
            # #12170: the calls that start, schedule or await work, not a cell's type name (count contract corollary 1). `threadDelay` blocks its
            # own thread (thread_sleeps'); `registerDelay` / `registerTimeout` are timers, a deliberate dual (ruling 2026-12-11).
            r"\b(?:fork(?:IO|OS|On|Finally|IOWithUnmask|OSWithUnmask|OnWithUnmask|Process)|async(?:Bound|On|WithUnmask)?|withAsync(?:Bound|On)?|wait(?:Any|Either|Both|Catch)?|cancel|atomically"
            r"|(?:map|for|replicate)?[cC]oncurrently_?|race_?|registerDelay|registerTimeout)\b(?!')"
        ),
        # ui_framework: UI / View Components. Functional reactive GUI and web components.
        "ui_framework": re.compile(r"\b(Threepenny|Brick|Reflex|Miso|Gtk|widget|vBox|hBox|Lucid|Blaze|Monomer)\b"),
        # closures: Closures / Anonymous Functions. Anonymous lambda depth.
        # #3641: the lambda-argument class holds the blanks, so its run is possessive: linear, same matches
        "closures": re.compile(r"\\[" + ID_CONTINUE + r"\'\s(),\[\]]++\s*->|\\cases?"),
        # globals: Global / Shared State. Top-level state hacks (typically MVars using unsafePerformIO).
        # BUG FIX: `[^=]*` blocked crossing the `=` that MUST appear
        # before `unsafePerformIO` in any real usage (the binding's own
        # implementation line: `counter = unsafePerformIO ...`) -- this
        # signature could never match a single real occurrence of the
        # idiom it's meant to detect. Replaced with a bounded
        # lazy-any-character span ({0,200}?, ReDoS-safe) so it can cross
        # both `=` and intervening lines (e.g. a `{-# NOINLINE #-}`
        # pragma between the signature and the binding).
        "globals": re.compile(
            r"^[ \t]*[" + SMALL + r"][" + ID_CONTINUE + r"\']*\s*::\s*(?:IORef|TVar|MVar)[\s\S]{0,200}?unsafePerformIO"
            # #2858 contract corollary 2: the ambient reads (System.Environment).
            r"|\b(?:getEnv|lookupEnv|getEnvironment|setEnv|getArgs|getProgName)\b",
            re.M,
        ),
        # decorators: Decorators / Annotations. Any GHC `{-# NAME ... #-}` pragma (INLINE, SPECIALIZE, LANGUAGE,
        # UNPACK, ...); #8904: the old fixed list of six names missed the rest.
        "decorators": re.compile(r"\{-#\s*[A-Z][A-Z_]*\b[^#]{0,500}#-\}"),
        # generics: Generics / Type Parameters. forall quantification and constraints.
        "generics": re.compile(
            r"\bforall\s+[^.]+\.|\b(?:[A-Z]["
            + ID_CONTINUE
            + r"\']*\s+(?!_)["
            + SMALL
            + r"]["
            + ID_CONTINUE
            + r"\']*[ \t]*=>)|\([^)]+\)[ \t]*=>"
        ),
        # comprehensions: Iterators / Comprehensions. List comprehensions and dense monad applicatives.
        # #3641: `\s*[^|\]]+\s*` is one run `[^|\]]++` (blanks are in the class), no cubic split; same matches
        "comprehensions": re.compile(r"\[[^|\]]++\|[^\]]++\]|<\$>|<\*>|>>="),
        # scientific: Numerical / Compute Libraries. Advanced Math and Linear Algebra.
        "scientific": re.compile(
            # #12170: also `sqrt`, `logBase` and the inverse and hyperbolic functions (ruling 2026-12-28), `approxRational` and System.Random.
            r"\b(?:Complex|RealFloat|Floating|Numeric\.LinearAlgebra|Matrix|Vector|ad|grad|jacobian|a?sinh?|a?cosh?|a?tanh?|atan2|exp|log|logBase|sqrt|pi"
            r"|approxRational|randomR|randomRs|randomRIO|randomIO|uniformR|uniformRM)\b(?!')|\bSystem\.Random\b(?!\.)"
        ),
        # reflection_metaprogramming (Metaprogramming: macros, reflection, goto). QuasiQuotes and Template Haskell.
        "reflection_metaprogramming": re.compile(
            # #12170: also Typeable, Dynamic and Data queries, the plain `[| .. |]` quote and `reify`, each applied to an argument.
            r"\b(TemplateHaskell|QuasiQuotes|TypeFamilies|GHC\.Generics|Generic)\b|\[[a-z_]+\||\[\|\|?(?=[ \t])|\$\(["
            + ID_CONTINUE
            + r"\']+\)|(?<![\w'])(?:typeOf|typeRep|typeRepTyCon|eqT|gcast|fromDynamic|toDyn|dynTypeRep|toConstr|dataTypeOf|gmap[TQM]|reify|reifyInstances)(?![\w']|[ \t]*[),:])"
            r"|(?<![\w.'])(?:(?:Data\.)?Typeable\.)?cast(?=[ \t]+[a-z(])"
        ),
        # import: Dependency Inclusions. Module resolution.
        "import": re.compile(
            r"^[ \t]*import\s+(?:\{-#[ \t]*SOURCE[ \t]*#-\}[ \t]*)?(?:qualified[ \t]+)?[A-Z][" + ID_CONTINUE + r".]*",
            re.M,
        ),
        "_dependency_capture": re.compile(
            r"^[ \t]*import\b(?:[ \t]*\{-#[ \t]*SOURCE[ \t]*#-\})?[\s\S]{0,100}?(?:qualified\b[\s\S]{0,100}?)?([A-Z]["
            + ID_CONTINUE
            + r".]*)",
            re.M,
        ),
        # ownership: Authorship indicators in comments.
        # #2882 contract: C2 `License:`/`Copyright:` out; C1 the GHC header's `Maintainer  :` (spaces before the colon, unprefixed inside `{- |`) in; `-- @author` is ownership's (doc released it, C4)
        # #3641: the capture walks ws-run + char tokens and the tails are possessive: linear, same matches
        "ownership": re.compile(
            r"(?m)^[ \t]*(?:--+(?:[ \t]*\|)?|\{-+)[ \t]*(?:Authors?|Created[ \t]+by|Maintainers?|Owners?|Developers?|Contact)[ \t]*:(?![:=])[ \t]*(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$|^[ \t]*(?-i:(?:Author|AUTHOR)(?:s|S)?|Created[ \t]+by|CREATED[ \t]+BY|Maintainer(?:s)?|MAINTAINER(?:S)?|Owner(?:s)?|OWNER(?:S)?|Developer(?:s)?|DEVELOPER(?:S)?|Contact|CONTACT)[ \t]*:(?![:=])[ \t]*(\S(?:(?!(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|(?<=[,;{(])[ \t][ \t]*+(?:\*/|-->)?[ \t]*+$)[ \t]*+[^ \t\n])*+(?:(?<=[,;{(])[ \t])?)(?<![,;{(])[ \t]*+(?:\*/|-->)?[ \t]*+$|@author:?[ \t]+(\S(?:[ \t]*+(?!(?:\*/|-->)?[ \t]*+$)[^ \t\n])*+)[ \t]*+(?:\*/|-->)?[ \t]*+$",
            re.I | re.M,
        ),
        # --- PHASE 4: SPECIALIZED SUB-SYSTEMS ---
        "planned_debt": GLOBAL_PLANNED_DEBT,
        "fragile_debt": GLOBAL_FRAGILE_DEBT,
        "spec_exposure": re.compile(r"\[(?:spec-[0-9]+|audit|rfc)\]", re.I),
        "ssr_boundaries": re.compile(
            r"\b(Yesod|Servant|ScottyM|ActionM|lucid|blaze-html|ToJSON|FromJSON|Handler|respond)\b"
        ),
        "events": re.compile(
            # #12170: also the AMQP, Kafka and Redis client calls.
            r"\b(Event|Behavior|Dynamic|reactive-banana|reflex|frp|stepper|accumE|conduit|Pipes|Stream)\b"
            r"|(?<![\w'])(?:openConnection'{0,2}|openChannel|publishMsg|newProducer|produceMessage(?:Batch)?)(?![\w']|[ \t]*[),:])|\bRedis\.publish\b"
        ),
        "dependency_injection": re.compile(
            r"\b(ReaderT|MonadReader|Has[A-Z][" + ID_CONTINUE + r"\']+|ask|asks|local)\b"
        ),
        # #3641: possessive blank and pragma runs (`#` ends both): linear, same matches
        "macros": re.compile(
            r"(?m)\{-#\s*LANGUAGE\s++[^#]*+#-\}|\$[(a-z_A-Z0-9\']|^[ \t]*#(?:define|undef|if|ifdef|ifndef|elif|else|endif|include)\b",
            re.M,
        ),
        # #11125: `W.peek` is a StackSet's, so `peek` / `poke` count bare or Foreign-qualified only.
        "pointers": re.compile(
            r"\b(?:Ptr|ForeignPtr|FunPtr|StablePtr|IntPtr|WordPtr|nullPtr|nullFunPtr|plusPtr|minusPtr|advancePtr|alignPtr"
            r"|castPtr|castFunPtr|peekByteOff|pokeByteOff|peekElemOff|pokeElemOff|peekArray|pokeArray|withForeignPtr"
            r"|unsafeForeignPtrToPtr)\b|\bAddr#|(?<![\w.'])(?:peek|poke)\b|\bForeign\.(?:\w+\.){0,2}(?:peek|poke)\b"
        ),
        # #10892: `free` is a release, counted by `cleanup`.
        "memory_alloc": re.compile(r"\b(malloc|mallocBytes|alloca|allocaBytes|Foreign\.Marshal)\b"),
        "inline_asm": None,  # #12095: `foreign import` binds a foreign function; it embeds no machine code. Stated absence.
        # --- PHASE 5: RESOURCE MANAGEMENT & STABILITY ---
        # telemetry: Professional structured logging.
        "telemetry": re.compile(
            # #12170: only a call that records (ruling 2026-12-27), not the `MonadLogger` class or a name in an import list. Also monad-logger's
            # suffixed forms, katip, prometheus-client and OpenTelemetry.
            r"(?<![\w'])(?:log(?:Debug|Info|Warn|Error|Other|Warning)(?:N|S|NS|SH|CS)?|logWithoutLoc|logFM|logTM|logMsg"
            r"|incCounter|addCounter|setGauge|incGauge|decGauge|addGauge|subGauge|inSpan'{0,2}|recordException)(?![\w']|[ \t]*[),:]|[ \t]+where\b)"
            r"|(?<=\$\()log(?:Debug|Info|Warn|Error|Other|TM)(?:S|SH)?(?=\))|\b(?:Prometheus|Prom|P)\.observe\b|\bTrace\.(?:Core\.)?(?:addAttributes?|addEvent|setStatus)\b"
        ),
        # 39. debug_prints (Debug Artifacts / Unstructured Outputs)
        "debug_prints": re.compile(
            # #12170: a handle write to `stderr` / `stdout` and the Debug.Trace family, a developer's diagnostics by name.
            r"\b(?:putStr|putStrLn|print|putChar)\b|\bh(?:PutStr|PutStrLn|Print|PutChar|Printf)[ \t]+(?:stderr|stdout)\b"
            r"|(?<![\w'])trace(?:Show|ShowId|ShowM|ShowWith|IO|M|Id|Stack|With|Event|EventIO|Marker|MarkerIO)(?![\w']|[ \t]*[),:])|\bDebug\.Trace\.trace\b|(?<![\w.'])trace(?=[ \t]+[\"($])"
        ),
        # # # 40. explicit_casts (Explicit Type Casting) "Trust Me" Tax.
        "explicit_casts": re.compile(
            # #12170: also a pointer reinterpretation, a site of both families (ruling 2026-12-28).
            r"\b(unsafeCoerce|coerce|fromIntegral|realToFrac|floor|ceiling|truncate|round|castPtr|castFunPtr|castForeignPtr|castFunPtrToPtr|castPtrToFunPtr)\b"
            # #12203: the class conversions, `show` (value to text) and `read` (text to value). Each needs code before it on
            # the line, so an instance's own method definition is not a use.
            r"|(?:(?<=\S )|(?<=[(\[]))(?:fromEnum|toEnum|fromInteger|toInteger|toRational|fromRational)(?![\w'])(?![ \t]*(?:::|[,=]))"
            r"|(?:(?<=\S )|(?<=[(\[]))(?:show|read)(?=[ \t]+(?:[\w\"(\[$]|\.[ \t]|<\$>))|(?:(?<=\. )|(?<=map ))(?:show|read)(?![\w'])(?=[ \t]*(?:\)|$))"
            r"|(?<![\w'])readMaybe(?![\w'])(?![ \t]*(?:::|[,)]))"
            r"|\b(?:T|TL|Text|BS|B|BL|LBS|BSL)\.(?:pack|unpack)\b|\b[A-Z]\w{0,20}\.(?:toList|fromList)\b"
            # #12170, owner ruling 2026-12-29: text to bytes and bytes to text
            r"|(?<![\w'])(?:encodeUtf8(?:Lenient)?|encodeUtf(?:16|32)[LB]E|decodeUtf8(?:With|Lenient)?|decodeUtf(?:16|32)[LB]E|decodeLatin1|decodeASCII)'?(?=[ \t]+(?:[\"\w(\[$.&]|<\$>|<>)|[ \t]*\n[ \t]+[\"(\[])"
            r"|(?:(?<=\. )|(?<=\$ )|(?<=map )|(?<=\())(?:[A-Z]\w{0,20}\.)?(?:encodeUtf8|decodeUtf8)'?(?=[ \t]*(?:\)|$|\n))"
            r"|\b(?:BC|BSC|BS8|C8|B8|BC8|Char8|LBC|LC8|BLC|BL8|L8|LB8)\.(?:pack|unpack)\b"
        ),
        # 41. panics_and_aborts (Error Exits: raise/throw/abort)
        "panics_and_aborts": re.compile(
            # #12170: also `undefined`, `ioError`, the process exits and a test's `assertFailure` / `expectationFailure`; a name in an import list is
            # not a site.
            r"\b(?:throw|throwIO|throwSTM|panic|error)\b(?!')|(?<![\w'])(?:ioError|exitWith|die|assertFailure|expectationFailure|exitImmediately)(?![\w']|[ \t]*[),:])"
            r"|(?<![\w'])(?<![(,])(?<!, )(?:exitFailure|exitSuccess)\b(?!'|[ \t]*[,:])|(?<![\w'])undefined\b(?!'|[ \t]*::)"
        ),
        # 42. thread_sleeps (Sleeps & Timed Waits: a call that blocks the thread or forces a delay)
        "thread_sleeps": re.compile(
            # #12170: also the timed wait `timeout n act`, `sleep n` and the delay timers (ruling 2026-12-11).
            r"\b(?:threadDelay|registerDelay|registerTimeout)\b|\bSystem\.Timeout\.timeout\b|(?<![\w.'])timeout(?=[ \t]+(?:\d|\([^()\n]{1,80}\)[ \t]*[$(a-z]))"
            r"|\bUnistd\.(?:u|nano)?sleep\b|(?<![\w.'])(?:u|nano)?sleep(?=[ \t]+[\d(])"
        ),
        # 43. bitwise_ops (Bitwise Operations)
        "bitwise_ops": re.compile(
            # #12170: also the operators `.<<.`, `.>>.`, `.^.` and their unchecked `!` forms. A rotate is a library call, no site (ruling 2026-12-28).
            r"\b(?:(?:unsafe)?[sS]hift[LR]?|xor|complement|testBit|setBit|clearBit|complementBit)\b|\.&\.|\.\|\.|\.\^\.|\.<<\.|\.>>\.|!<<\.|!>>\."
        ),
        # sync_locks: Barricades preventing races.
        "sync_locks": re.compile(
            # #12202: the calls that take, release or update a shared cell under mutual exclusion or atomically: MVar, STM's `atomically`, the atomic
            # IORef family, quantity semaphores, handle locks. A type (`STM a`, `Mutex`) and `newMVar` create or name, no site.
            r"\b(?:takeMVar|putMVar|readMVar|swapMVar|tryTakeMVar|tryPutMVar|tryReadMVar|withMVar(?:Masked)?|modifyMVar(?:Masked)?_?"
            r"|atomically|readTVarIO|atomicModifyIORef(?:'_|'|_)?|atomicWriteIORef|casIORef|waitQSemN?|signalQSemN?|hLock|hTryLock|hUnlock"
            r"|withLock|withFileLock)(?![\w'])"
            # `lock` / `unlock` only where they are applied to an argument: the bare word is as often a variable
            r"|(?:^[ \t]*|<-[ \t]*|\$[ \t]*|>>[ \t]*|\bdo[ \t]+)(?:\w{1,40}\.)?(?:lock|unlock)(?=[ \t]+[\w(])",
            re.M,
        ),
        # 45. immutability_locks (Immutability (const/readonly/final))
        "immutability_locks": None,  # #2772: haskell bindings are immutable by default -- the guarantee is ambient, not site-shaped (the old rule counted monadic `return`). Stated absence, the io/solidity precedent.
        # 46. cleanup (Resource Cleanup / Teardown)
        "cleanup": re.compile(
            # #12170: also file and directory removal, an explicit finalizer run, and the bracketed opens (`withFile` closes its handle).
            r"\b(?:hClose|close|free|bracket_?|bracketOnError|finally|onException|removeFile|removeDirectory(?:Recursive|Link)?|removePathForcibly"
            r"|finalizeForeignPtr|withFile|withBinaryFile|withSystemTemp(?:File|Directory))\b(?!')"
        ),
        # 47. encapsulation (Private Scope: private/static/_name)
        "encapsulation": re.compile(r"^[ \t]*module\s+[A-Z][" + ID_CONTINUE + r".]*\s*\([^)]*\)\s*where", re.M),
        # 48. listeners (Event Listeners / Observers)
        # #12201: a CALL, with an argument after it: not an import list, a signature or a top-level definition.
        "listeners": re.compile(
            r"(?<![\w'])(?!^[a-z][\w']{0,60}[^\n=]{0,120}[ \t]=(?!=))"
            r"(?:subscribe|pSubscribe|psubscribe|onEvent|addEventListener|installHandler|setUncaughtExceptionHandler"
            r"|watchDir|watchTree|watchDirChan|watchTreeChan|consumeMsgs"
            r"|on(?:Widget|Button|Entry|Window|Application|Switch|ToggleButton|MenuItem|Adjustment|TextBuffer|ComboBox)[A-Z]\w{0,40})"
            r"(?![\w'])(?=[ \t]{1,8}(?!::|=|<-|->)[\w\"($\[\\])"
            # Setting a signal back to `Ignore` / `Default` hooks nothing up (as assigning null to a handler).
            r"(?![ \t]{1,8}\w{1,30}[ \t]{1,8}(?:Ignore|Default)\b)"
            r"|(?<![\w'])on[ \t]{1,4}[a-z][\w']{0,40}[ \t]{1,4}(?:#[a-z]\w{0,40}|[a-z]\w{0,40}(?:Activated|Clicked|Changed|Event))\b",
            re.M,
        ),
        # 49. test_skip (Bypassed Tests / Ignored Specs) Safety Theater.
        "test_skip": re.compile(r"\b(ignore|pending|skip|xit|xdescribe)\b"),
        # --- PHASE 3: HYBRID DOMAIN SENSORS (Haskell Specifics) ---
        # auth_middleware (#3004): yesod's route auth (requireAuth/maybeAuth),
        # servant's type-level AuthProtect and BasicAuthCheck, and the
        # credential verification -- bare-word matching is this file's house
        # style (call is juxtaposition).
        "auth_middleware": re.compile(
            r"\b(?:requireAuthId?|maybeAuthId?|AuthProtect|BasicAuthCheck"
            r"|verifyPassword|validatePassword)\b"
        ),
        "serialization_parsing": re.compile(
            r"\b(Data\.Aeson|decode|decodeStrict|fromJSON|Data\.Binary|Data\.Serialize)\b"
        ),
        # `=~` was inside the shared \b...\b wrapper, but \b requires a
        # word/non-word transition -- since neither `=` nor `~` is a word
        # character, `\b=~\b` can only match when the operator has no
        # surrounding whitespace (e.g. "x=~y"), never idiomatic Haskell
        # like "text =~ pattern" (space on both sides means no boundary
        # exists at either edge). Split out unguarded.
        "regex_execution": re.compile(r"\b(Text\.Regex|makeRegex|matchRegex)\b|=~"),
        "time_date_logic": re.compile(
            # #12170: a sleep is thread_sleeps', not a clock value.
            r"\b(getCurrentTime|diffUTCTime|addUTCTime|System\.Time)\b"
        ),
        "ipc_rpc_bridges": re.compile(
            r"\b(System\.Process|createProcess|callProcess|callCommand|forkIO|Control\.Concurrent)\b"
            # #12131: the declaration that binds a foreign function (its calls read as ordinary application)
            r"|^[ \t]*foreign[ \t]+import\b",
            re.M,
        ),
        # system_config_mutation (#3084): contract-level absence. no dedicated
        # config-mutation primitive; a conf-file write is ordinary I/O (io's).
        "system_config_mutation": None,
    },
}
