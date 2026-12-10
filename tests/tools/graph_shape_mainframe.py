"""Graph-shape extractors for JCL and REXX (#10722, #10127), the languages read without a tree-sitter grammar.

The shape miner (graph_shape_miner.py) reads every other language through a grammar; the language pack has none for
JCL or REXX. So these extractors are lexical, written from IBM's documented syntax (z/OS MVS JCL Reference; z/OS TSO/E
REXX Reference), and import no engine code: a shape count must never come from the reader it is used to judge. COBOL's
extractor is cobol_shapes in graph_shape_miner.py; PL/I and HLASM (#10722 phase 2) belong here.

    call:exec-pgm      EXEC PGM=name; +symbolic (PGM=&SYM) +backref (PGM=*.step.dd) +in-proc
    call:exec-proc     EXEC name / EXEC PROC=name; +in-proc
    call:tso-run       RUN PROGRAM(name) in the SYSTSIN data of a TSO batch step (IKJEFT01/1A/1B)
    import:include     INCLUDE MEMBER=name
    import:jcllib      JCLLIB ORDER=(library,...)

REXX (`+builtin`: the name is a built-in or TSO/E external function; `+string`: the name is quoted, so no internal
label is searched):

    call:call          CALL name; +builtin +string +dynamic (CALL (var))
    call:function      name(...); +builtin +string
    call:message       an Open Object Rexx message send, receiver~name
    call:call-on       CALL ON condition [NAME routine]
    call:signal        SIGNAL label; +string +value (SIGNAL VALUE expr)
    call:signal-on     SIGNAL ON condition [NAME label]
    call:host-exec     a TSO command running an exec: EXEC 'library(member)', or %member (+percent); +dynamic
    call:host-call     the TSO CALL command, running a load module
    call:host-link     a program run through ADDRESS LINK / LINKMVS / LINKPGM (+attach: the ATTACH environments)
    call:host-select   ISPF SELECT PGM(name) or CMD(name) (+pgm / +cmd)
    import:include     the compiler's /*%INCLUDE member*/ directive
    import:requires    ::REQUIRES (Open Object Rexx)

A TSO command that names an exec implicitly (no EXEC, no %) cannot be told from any other command and gets no key.

A shape key is structure only, never a name. Families name what the edge is, for the coverage pages.
"""

from __future__ import annotations

import re
from typing import NamedTuple


class _Shape(NamedTuple):  # the same fields as graph_shape_miner.Shape (that module builds its Shape from these)
    key: str
    family: str
    line: int


def _key(kind: str, head: str, features: set[str]) -> str:
    return "+".join([f"{kind}:{head}", *sorted(features)])


# ------------------------------------------------------------------------------------------------ JCL

_TSO_BATCH = frozenset({"IKJEFT01", "IKJEFT1A", "IKJEFT1B"})
_JCL_STATEMENT = re.compile(r"^//(\S*)\s+(\S+)(?:\s+(.*))?$")
_RUN_PROGRAM = re.compile(r"\bRUN\s+PROGRAM\s*\(\s*([A-Za-z@#$][\w@#$]*)\s*\)", re.I)


def _jcl_statements(source: bytes) -> list[tuple[int, str, str, str, list[str]]]:
    """(line, name, operation, operands, the in-stream data lines that follow) for each JCL statement. `//*` is a
    comment; a statement continues on the next `//` line when its operand field ends in a comma (the continuation's
    operands start in columns 4-16). Columns 73-80 are the sequence field. In-stream data (`DD *`, `DD DATA`) runs to
    `/*`, to its `DLM=` delimiter, or to the next `//` statement."""
    lines = source.decode("utf-8", "replace").splitlines()
    statements: list[tuple[int, str, str, str, list[str]]] = []
    i = 0
    while i < len(lines):
        raw = lines[i][:72]
        if not raw.startswith("//") or raw.startswith("//*"):
            i += 1
            continue
        m = _JCL_STATEMENT.match(raw.rstrip())
        if not m:
            i += 1
            continue
        name, op, operands = m.group(1), m.group(2).upper(), _jcl_operands(m.group(3) or "")
        start = i + 1
        while (
            operands.endswith(",")
            and i + 1 < len(lines)
            and lines[i + 1].startswith("//")
            and not lines[i + 1].startswith("//*")
        ):
            i += 1
            operands += _jcl_operands(lines[i][2:72].strip())
        data: list[str] = []
        if op == "DD" and re.match(r"(\*|DATA)(,|$)", operands, re.I):
            delim = re.search(r"DLM=(\S\S)", operands, re.I)
            end = delim.group(1) if delim else "/*"
            while (
                i + 1 < len(lines) and not lines[i + 1].startswith(end) and (delim or not lines[i + 1].startswith("//"))
            ):
                i += 1
                data.append(lines[i])
        statements.append((start, name, op, operands, data))
        i += 1
    return statements


def _jcl_operands(field: str) -> str:
    """The operand field without its trailing comment: the first blank outside apostrophes ends it."""
    quote = False
    for j, ch in enumerate(field):
        if ch == "'":
            quote = not quote
        elif ch == " " and not quote:
            return field[:j]
    return field


def jcl_shapes(source: bytes) -> list[_Shape]:
    shapes: list[_Shape] = []
    in_proc = False
    tso = False
    for line, _name, op, operands, data in _jcl_statements(source):
        if op == "PROC":
            in_proc = True
        elif op == "PEND":
            in_proc = False
        elif op == "EXEC":
            first = operands.split(",", 1)[0]
            features = {"in-proc"} if in_proc else set()
            tso = False
            if first.upper().startswith("PGM="):
                program = first[4:]
                if program.startswith("&"):
                    features.add("symbolic")
                elif program.startswith("*."):
                    features.add("backref")
                tso = program.upper() in _TSO_BATCH
                shapes.append(_Shape(_key("call", "exec-pgm", features), "job-step", line))
            elif first:
                shapes.append(_Shape(_key("call", "exec-proc", features), "job-step", line))
        elif op == "DD" and data and tso and _name.upper() == "SYSTSIN":
            for offset, text in enumerate(data, 1):
                if _RUN_PROGRAM.search(text):
                    shapes.append(_Shape(_key("call", "tso-run", set()), "job-step", line + offset))
        elif op == "INCLUDE" and re.match(r"MEMBER=", operands, re.I):
            shapes.append(_Shape(_key("import", "include", set()), "job-include", line))
        elif op == "JCLLIB" and re.match(r"ORDER=", operands, re.I):
            shapes.append(_Shape(_key("import", "jcllib", set()), "job-include", line))
    return shapes


JCL_SUFFIXES = (".jcl", ".prc", ".proc", ".JCL", ".PRC", ".PROC")


# ------------------------------------------------------------------------------------------------ REXX

REXX_SUFFIXES = (".rexx", ".rex", ".exec", ".REXX", ".REX", ".EXEC")

# TSO/E REXX Reference: the built-in functions (with the stream and DBCS sets) and the TSO/E external functions.
_REXX_BUILTINS = frozenset(
    "ABBREV ABS ADDRESS ARG BITAND BITOR BITXOR B2X CENTER CENTRE CHANGESTR CHARIN CHAROUT CHARS COMPARE CONDITION "
    "COPIES COUNTSTR C2D C2X DATATYPE DATE DELSTR DELWORD DIGITS D2C D2X ERRORTEXT EXTERNALS FIND FORM FORMAT FUZZ "
    "INDEX INSERT JUSTIFY LASTPOS LEFT LENGTH LINEIN LINEOUT LINES LINESIZE LOWER MAX MIN OVERLAY POS QUEUED RANDOM "
    "REVERSE RIGHT SIGN SOURCELINE SPACE STREAM STRIP SUBSTR SUBWORD SYMBOL TIME TRACE TRANSLATE TRUNC UPPER USERID "
    "VALUE VERIFY WORD WORDINDEX WORDLENGTH WORDPOS WORDS XRANGE X2B X2C X2D "
    "DBADJUST DBBRACKET DBCENTER DBCJUSTIFY DBLEFT DBRIGHT DBRLEFT DBRRIGHT DBTODBCS DBTOSBCS DBUNBRACKET "
    "DBVALIDATE DBWIDTH "
    "GETMSG LISTDSI MSG MVSVAR OUTTRAP PROMPT SETLANG STORAGE SYSCPUS SYSDSN SYSVAR TRAPMSG".split()
)
_REXX_INSTRUCTIONS = frozenset(
    "ADDRESS ARG CALL DO DROP END EXIT EXPOSE FORWARD GUARD IF INTERPRET ITERATE LEAVE LOOP NOP NUMERIC OPTIONS PARSE "
    "PROCEDURE PULL PUSH QUEUE RAISE REPLY RETURN SAY SELECT SIGNAL TRACE UPPER USE WHEN".split()
)
# instructions whose operands are templates or name lists, never an expression
_REXX_NO_EXPRESSION = frozenset("ARG DROP EXPOSE PROCEDURE PULL USE".split())
_REXX_LINK_ENVIRONMENTS = frozenset("LINK LINKMVS LINKPGM LINKCHAIN".split())
_REXX_ATTACH_ENVIRONMENTS = frozenset("ATTACH ATTCHMVS ATTCHPGM ATTCHCHAIN".split())
_REXX_TOKEN = re.compile(
    r"(?P<comment>/\*)|(?P<line_comment>--[^\n]*)|(?P<str>'(?:[^'\n]|'')*'|\"(?:[^\"\n]|\"\")*\")"
    r"|(?P<sym>[\w.!?@#$]+)|(?P<newline>\n)|(?P<blank>[^\S\n]+)|(?P<op>.)"
)
_REXX_INCLUDE = re.compile(r"/\*\s*%INCLUDE\b", re.I)


class _Token(NamedTuple):
    kind: str  # sym | str | op
    text: str  # a string's text is what its quotes hold
    line: int
    adjacent: bool  # no blank or comment between it and the token before

    @property
    def word(self) -> str:
        return self.text.upper() if self.kind == "sym" else ""


def _rexx_clauses(text: str) -> tuple[list[list[_Token]], list[int]]:
    """The clauses of a REXX program, and the lines of its %INCLUDE directives. Comments nest; a clause ends at a
    `;`, at a label's colon, before THEN / ELSE / OTHERWISE and after them, or at the end of a line that does not end
    in a comma."""
    clauses: list[list[_Token]] = []
    includes: list[int] = []
    clause: list[_Token] = []
    pos, line, adjacent = 0, 1, False

    def end() -> None:
        if clause:
            clauses.append(list(clause))
            clause.clear()

    while pos < len(text):
        m = _REXX_TOKEN.match(text, pos)
        assert m is not None  # noqa: S101 -- `op` and `newline` cover every character
        kind, value, pos = m.lastgroup or "", m.group(), m.end()
        if kind == "comment":
            if _REXX_INCLUDE.match(text, m.start()):
                includes.append(line)
            depth = 1
            while depth and pos < len(text):
                pair = text[pos : pos + 2]
                depth += 1 if pair == "/*" else -1 if pair == "*/" else 0
                line += text[pos] == "\n"
                pos += 2 if pair in ("/*", "*/") else 1
            adjacent = False
        elif kind in ("blank", "line_comment"):
            adjacent = False
        elif kind == "newline":
            line += 1
            adjacent = False
            if clause and clause[-1].text == ",":
                clause.pop()
            else:
                end()
        elif value == ";":
            end()
        elif value == ":" and len(clause) == 1 and clause[0].kind != "op" and not text.startswith(":", pos):
            clause.clear()  # a label
        elif kind == "sym" and value.upper() in ("THEN", "ELSE", "OTHERWISE"):
            end()
            adjacent = False
        else:
            if kind == "str":
                value = value[1:-1].replace(value[0] * 2, value[0])
            elif kind == "sym" and adjacent and clause and clause[-1].kind == "str" and value.upper() in ("X", "B"):
                continue  # 'FF'x, '01'b
            clause.append(_Token(kind or "op", value, line, adjacent))
            adjacent = True
    end()
    return clauses, includes


def _rexx_name_features(token: _Token) -> set[str]:
    features = {"string"} if token.kind == "str" else set()
    if token.text.upper() in _REXX_BUILTINS:
        features.add("builtin")
    return features


def _rexx_expression_calls(tokens: list[_Token]) -> list[_Shape]:
    """Function calls (`name(`) and message sends (`~name`) in an expression."""
    shapes: list[_Shape] = []
    for i, token in enumerate(tokens):
        if token.text == "~" and token.kind == "op" and i + 1 < len(tokens) and tokens[i + 1].kind in ("sym", "str"):
            shapes.append(_Shape(_key("call", "message", set()), "message", tokens[i + 1].line))
        if token.text != "(" or token.kind != "op" or not token.adjacent or i == 0:
            continue
        name = tokens[i - 1]
        if name.kind == "op" or (name.kind == "sym" and name.text[0] in "0123456789."):
            continue
        if i >= 2 and tokens[i - 2].text == "~":
            continue  # the message send above
        shapes.append(_Shape(_key("call", "function", _rexx_name_features(name)), "routine", name.line))
    return shapes


def _rexx_host_command(tokens: list[_Token], environment: str) -> _Shape | None:
    """The program a host command runs, read from its literal parts; a variable part reads as `?`."""
    if not tokens:
        return None
    parts = ((t.text if t.kind == "str" else "?", t.adjacent) for t in tokens if t.kind != "op")
    command = "".join(text if adjacent else f" {text}" for text, adjacent in parts).strip()
    line = tokens[0].line
    if tokens[0].word == "ISPEXEC":
        environment, command = "ISPEXEC", command.lstrip("?").strip()
    elif command.upper().startswith("ISPEXEC "):
        environment, command = "ISPEXEC", command[8:].strip()

    def shape(head: str, features: set[str]) -> _Shape:
        return _Shape(_key("call", head, features), "host-command", line)

    if environment in _REXX_LINK_ENVIRONMENTS | _REXX_ATTACH_ENVIRONMENTS:
        attach = {"attach"} if environment in _REXX_ATTACH_ENVIRONMENTS else set()
        return shape("host-link", attach) if command else None
    if environment == "ISPEXEC":
        m = re.match(r"SELECT\b.*?\b(PGM|CMD)\s*\(", command, re.I)
        return shape("host-select", {m.group(1).lower()}) if m else None
    if environment not in ("TSO", "MVS"):
        return None
    words = command.split()
    if not words:
        return None
    verb, rest = words[0].upper(), words[1:]
    if verb.startswith("%") and len(verb) > 1:
        return shape("host-exec", {"percent"})
    if verb in ("EXEC", "EX") and rest:
        return shape("host-exec", {"dynamic"} if "?" in rest[0] else set())
    if verb == "CALL" and rest:
        return shape("host-call", {"dynamic"} if "?" in rest[0] else set())
    return None


def rexx_shapes(source: bytes) -> list[_Shape]:
    clauses, includes = _rexx_clauses(source.decode("utf-8", "replace"))
    shapes = [_Shape(_key("import", "include", set()), "include", line) for line in includes]
    environment = "TSO"
    for clause in clauses:
        first = clause[0]
        word = first.word
        second = clause[1] if len(clause) > 1 else None
        after = second.word if second else ""
        if first.text == ":" and second is not None and second.text == ":":
            if len(clause) > 2 and clause[2].word == "REQUIRES":
                shapes.append(_Shape(_key("import", "requires", set()), "include", first.line))
            continue
        if second is not None and second.text == "=" and first.kind == "sym":  # an assignment, whatever the name
            shapes.extend(_rexx_expression_calls(clause[2:]))
            continue
        if word == "CALL" and second is not None:
            if after in ("ON", "OFF"):
                if after == "ON":
                    shapes.append(_Shape(_key("call", "call-on", set()), "condition-trap", first.line))
                continue
            if second.text == "(" and second.kind == "op":
                shapes.append(_Shape(_key("call", "call", {"dynamic"}), "routine", first.line))
            else:
                shapes.append(_Shape(_key("call", "call", _rexx_name_features(second)), "routine", first.line))
            shapes.extend(_rexx_expression_calls(clause[2:]))
        elif word == "SIGNAL" and second is not None:
            if after == "ON":
                shapes.append(_Shape(_key("call", "signal-on", set()), "condition-trap", first.line))
            elif after == "VALUE" or second.text == "(":
                shapes.append(_Shape(_key("call", "signal", {"value"}), "goto", first.line))
                shapes.extend(_rexx_expression_calls(clause[2:]))
            elif after != "OFF":
                features = {"string"} if second.kind == "str" else set()
                shapes.append(_Shape(_key("call", "signal", features), "goto", first.line))
        elif word == "ADDRESS":
            if second is None or after == "VALUE" or second.text == "(":
                shapes.extend(_rexx_expression_calls(clause[2:]))
                continue
            name = second.text.upper()
            command = clause[2:]
            if not command:
                environment = name  # ADDRESS env alone changes where later commands go
                continue
            found = _rexx_host_command(command, name)
            shapes.extend([found] if found else [])
            shapes.extend(_rexx_expression_calls(command))
        elif word == "PARSE":
            words = [t.word for t in clause]
            if "VALUE" in words and "WITH" in words:  # only PARSE VALUE holds an expression
                shapes.extend(_rexx_expression_calls(clause[words.index("VALUE") + 1 : words.index("WITH")]))
        elif word in _REXX_NO_EXPRESSION:
            continue
        elif word in _REXX_INSTRUCTIONS:
            rest = clause[1:]
            # a sub-keyword before a parenthesis is no function: DO WHILE(x), TRACE VALUE(x)
            if word in ("DO", "LOOP", "NUMERIC", "TRACE"):
                rest = [t for t in rest if t.word not in ("WHILE", "UNTIL", "VALUE", "FOREVER", "TO", "BY", "FOR")]
            shapes.extend(_rexx_expression_calls(rest))
        else:
            quoted_function = len(clause) > 1 and clause[1].text == "(" and clause[1].adjacent
            if (first.kind == "str" or word == "ISPEXEC") and not quoted_function:
                found = _rexx_host_command(clause, environment)
                shapes.extend([found] if found else [])
            shapes.extend(_rexx_expression_calls(clause))
    return sorted(shapes, key=lambda x: x.line)
