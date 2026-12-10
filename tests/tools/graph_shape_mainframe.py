"""Graph-shape extractors for JCL, REXX and PL/I (#10722, #10127), read without a tree-sitter grammar.

The shape miner (graph_shape_miner.py) reads every other language through a grammar; the language pack has none for
JCL, REXX or PL/I. So these extractors are lexical, written from IBM's documented syntax (z/OS MVS JCL Reference; z/OS
TSO/E REXX Reference; Enterprise PL/I for z/OS Language Reference), and import no engine code: a shape count must never
come from the reader it is used to judge. COBOL's extractor is cobol_shapes in graph_shape_miner.py; HLASM (#10722
phase 2) belongs here.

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

PL/I (what a name invokes: `+internal` a PROC or ENTRY label of the file, `+external` a declared entry constant,
`+variable` an entry variable, `+builtin`, `+undeclared`; a name declared as data gets no key, since `A(I)` is then a
subscript. Declarations are read for the whole file: block scoping is not modelled):

    call:call            CALL reference
    call:function        reference(...)
    call:initial-call    the INITIAL CALL attribute
    call:fetch           FETCH name; +title +variable
    call:cics-link       EXEC CICS LINK PROGRAM(..); +literal +identifier
    call:cics-xctl       EXEC CICS XCTL PROGRAM(..); +literal +identifier
    call:sql-call        EXEC SQL CALL; +literal +identifier
    import:include       %INCLUDE; +ddname +literal +list
    import:xinclude      %XINCLUDE
    import:sql-include   EXEC SQL INCLUDE; +system (SQLCA, SQLDA)
    import:panvalet      ++INCLUDE
    import:librarian     -INC in column 1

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


# ------------------------------------------------------------------------------------------------ PL/I

PLI_SUFFIXES = (".pli", ".pl1", ".plinc", ".PLI", ".PL1", ".PLINC")

# Enterprise PL/I Language Reference, "Built-in functions, pseudovariables, and subroutines"
_PLI_BUILTINS = frozenset(
    "ABS ACOS ADD ADDR ADDRDATA ALL ALLOCATE ALLOCATION ALLOCN ANY ASIN ATAN ATAND ATANH AUTOMATIC AVAILABLEAREA "
    "BINARY BIN BINARYVALUE BINVALUE BIT BITLOCATION BOOL BYTE CDS CEIL CENTER CENTRE CHARACTER CHAR CHARGRAPHIC "
    "CHARVAL COLLATE COMPARE COMPLEX CPLX CONJG COPY COS COSD COSH COUNT CS CURRENTSIZE CURRENTSTORAGE DATA DATAFIELD "
    "DATE DATETIME DAYS DAYSTODATE DAYSTOSECS DECIMAL DEC DIMENSION DIM DIVIDE EDIT EMPTY ENDFILE ENTRYADDR EPSILON "
    "ERF ERFC EXP EXPONENT FILEDDINT FILEDDTEST FILEDDWORD FILEID FILENEW FILEOPEN FILEREAD FILESEEK FILETELL "
    "FILEWRITE FIXED FIXEDBIN FIXEDDEC FLOAT FLOATBIN FLOATDEC FLOOR GAMMA GETENV GRAPHIC HANDLE HBOUND HEX HEXIMAGE "
    "HIGH HUGE IAND IEOR IMAG INDEX INOT IOR IPCOUNT ISFINITE ISINF ISMAIN ISNAN ISNORMAL ISRL ISLL ISZERO LBOUND "
    "LEFT LENGTH LINENO LOCATION LOC LOG LOG10 LOG2 LOGGAMMA LOW LOWER2 LOWERCASE MAX MAXEXP MAXLENGTH MEMCONVERT "
    "MEMCU12 MEMCU14 MEMCU21 MEMCU24 MEMCU41 MEMCU42 MEMINDEX MEMSEARCH MEMVERIFY MIN MINEXP MOD MPSTR MULTIPLY "
    "NULL OFFSET OFFSETADD OFFSETDIFF OFFSETSUBTRACT OFFSETVALUE OMITTED ONCHAR ONCODE ONCOUNT ONFILE ONKEY ONLOC "
    "ONSOURCE ORDINALNAME ORDINALPRED ORDINALSUCC PACKAGENAME PAGENO PICSPEC PLACES POINTER PTR POINTERADD PTRADD "
    "POINTERDIFF PTRDIFF POINTERSUBTRACT POINTERVALUE PTRVALUE POLY PRECISION PREC PRED PRESENT PROCEDURENAME "
    "PROCNAME PROD PUTENV RADIX RAISE2 RANDOM REAL REM REPEAT REPLACEBY2 REPATTERN REVERSE RIGHT ROUND SAMEKEY SCALE "
    "SEARCH SEARCHR SECS SECSTODATE SECSTODAYS SIGN SIN SIND SINH SIZE SOURCEFILE SOURCELINE SQRT STATUS STG STORAGE "
    "STRING SUBSTR SUBTRACT SUCC SUM SYSNULL SYSTEM TALLY TAN TAND TANH THREADID TIME TINY TRANSLATE TRIM TRUNC TYPE "
    "ULENGTH UNALLOCATED UNSPEC UPPERCASE USUBSTR UTCDATETIME UTCSECS VALID VALIDDATE VARGLIST VARGSIZE VERIFY "
    "VERIFYR WCHARVAL WEEKDAY WHIGH WIDECHAR WCHAR WLOW XMLCHAR Y4DATE Y4JULIAN Y4YEAR "
    "PLIASCII PLICANC PLICKPT PLIDELETE PLIDUMP PLIEBCDIC PLIFILL PLIFREE PLIMOVE PLIOVER PLIREST PLIRETC PLIRETV "
    "PLISAXA PLISAXB PLISAXC PLISAXD PLISRTA PLISRTB PLISRTC PLISRTD PLISTSAX PLITDLI".split()
)
# Words an input/output statement writes before a parenthesis: options and format items, not references.
_PLI_IO_VERBS = frozenset("ALLOCATE CLOSE DELETE DISPLAY FLUSH FREE GET LOCATE OPEN PUT READ REWRITE WRITE".split())
_PLI_IO_OPTIONS = frozenset(
    "A B C COL COLUMN COPY DATA E EDIT ENV ENVIRONMENT EVENT F FILE FROM IGNORE IN INTO KEY KEYFROM KEYTO LINE "
    "LINESIZE LIST P PAGE PAGESIZE R REPLY SET SKIP STRING TITLE X".split()
)
_PLI_SKIPPED = frozenset(
    "BEGIN DEFAULT DEFINE DFT END FORMAT GO GOTO LEAVE ITERATE PACKAGE RELEASE REVERT SIGNAL".split()
)
_PLI_TOKEN = re.compile(
    r"(?P<comment>/\*(?:[^*]|\*(?!/))*(?:\*/)?)|(?P<line_comment>//[^\n]*)"
    r"|(?P<str>'(?:[^'\n]|'')*'|\"(?:[^\"\n]|\"\")*\")"
    r"|(?P<sym>[\w@#$§£]+)|(?P<newline>\n)|(?P<blank>[^\S\n]+)"
    r"|(?P<op>->|=>|\*\*=|\|\|=|<=|>=|<>|[¬^~]=|[-+*/&|]=|.)"
)
_PLI_ASSIGN = frozenset({"=", "+=", "-=", "*=", "/=", "&=", "|=", "||=", "**="})
# CA Librarian's `-INC` in column 1 and CA Panvalet's `++INCLUDE`; `*PROCESS` / `%PROCESS` are compiler options
_PLI_LIBRARY = re.compile(r"(?:(?P<inc>-INC)|[ \t]*(?P<panvalet>\+\+INCLUDE))[ \t]+[\w@#$§£]+[ \t]*;?", re.I)
_PLI_PROCESS = re.compile(r"[ \t]*[*%]PROCESS\b[^;\n]*;?", re.I)


class _PliToken(NamedTuple):
    kind: str  # sym | str | op
    text: str
    line: int

    @property
    def word(self) -> str:
        return self.text.upper() if self.kind == "sym" else ""


_PliTokens = list[_PliToken]


def _pli_statements(text: str) -> tuple[list[_PliTokens], list[_Shape]]:
    """The statements of a PL/I source (each ends at a `;`), and the import shapes of its include directives, which may
    stand inside another statement. Columns 73 and on are the sequence field (MARGINS(2,72), "Margins")."""
    text = "\n".join(line[:72] for line in text.splitlines())
    statements: list[_PliTokens] = []
    includes: list[_Shape] = []
    statement: _PliTokens = []
    include: _PliTokens | None = None
    pos, line = 0, 1
    while pos < len(text):
        if pos == 0 or text[pos - 1] == "\n":
            directive = _PLI_LIBRARY.match(text, pos)
            if directive:
                head = "librarian" if directive.group("inc") else "panvalet"
                includes.append(_Shape(_key("import", head, set()), "include", line))
            directive = directive or _PLI_PROCESS.match(text, pos)
            if directive:
                pos = directive.end()
                continue
        m = _PLI_TOKEN.match(text, pos)
        assert m is not None  # noqa: S101 -- `op` and `newline` cover every character
        kind, value, pos = m.lastgroup or "", m.group(), m.end()
        if kind in ("comment", "line_comment", "blank", "newline"):
            line += value.count("\n")
            continue
        token = _PliToken(kind or "op", value, line)
        if include is not None:
            if value == ";":
                includes.extend(_pli_include(include))
                include = None
            else:
                include.append(token)
        elif token.word in ("INCLUDE", "XINCLUDE") and statement and statement[-1].text == "%":
            statement.pop()
            include = [token]
        elif value == ";":
            if statement:
                statements.append(statement)
            statement = []
        else:
            statement.append(token)
    if include is not None:
        includes.extend(_pli_include(include))
    if statement:
        statements.append(statement)
    return statements, includes


def _pli_split(tokens: _PliTokens) -> list[_PliTokens]:
    """`tokens` cut at the commas outside every parenthesis."""
    items: list[_PliTokens] = [[]]
    depth = 0
    for token in tokens:
        depth += (token.text == "(") - (token.text == ")") if token.kind == "op" else 0
        if token.text == "," and token.kind == "op" and depth == 0:
            items.append([])
        else:
            items[-1].append(token)
    return [item for item in items if item]


def _pli_group(tokens: _PliTokens, start: int) -> int:
    """The index after the parenthesised group at `start`, or `start` when no group opens there."""
    depth, i = 0, start
    while i < len(tokens):
        if tokens[i].kind == "op":
            depth += (tokens[i].text == "(") - (tokens[i].text == ")")
        if depth <= 0:
            return i + 1 if tokens[i].text == ")" else start
        i += 1
    return len(tokens)


def _pli_include(tokens: _PliTokens) -> list[_Shape]:
    """`%INCLUDE member, ddname(member), 'file';` (the %INCLUDE and %XINCLUDE directives)."""
    head, items = tokens[0].word.lower(), _pli_split(tokens[1:])
    shapes = []
    for item in items:
        features = {"list"} if len(items) > 1 else set()
        if item[0].kind == "str":
            features.add("literal")
        elif len(item) > 1 and item[0].kind == "sym" and item[1].text == "(":
            features.add("ddname")
        shapes.append(_Shape(_key("import", head, features), "include", item[0].line))
    return shapes


def _pli_targets(tokens: _PliTokens) -> set[int] | None:
    """The indexes of the names an assignment statement assigns to, or None when the statement is no assignment.
    PL/I has no reserved words ("Statements"), so `IF = 1;` and `CALL(2) = X;` are assignments."""
    if not tokens or tokens[0].kind != "sym":
        return None
    if tokens[0].word == "IF" and any(t.word == "THEN" for t in tokens[1:]):
        return None
    targets: set[int] = set()
    i = 0
    while i < len(tokens) and tokens[i].kind == "sym":
        targets.add(i)
        i = _pli_group(tokens, i + 1)
        following = tokens[i].text if i < len(tokens) else ""
        if following in _PLI_ASSIGN:
            return targets
        if following not in (".", "->", ","):
            return None
        i += 1
    return None


def _pli_unprefixed(tokens: _PliTokens) -> tuple[_PliTokens, list[str]]:
    """The statement without its condition prefixes and labels, and the labels' names."""
    labels: list[str] = []
    i = 0
    while i < len(tokens):
        if tokens[i].text == "(":
            end = _pli_group(tokens, i)
            if end > i and end < len(tokens) and tokens[end].text == ":":
                i = end + 1
                continue
        elif tokens[i].kind == "sym":
            end = _pli_group(tokens, i + 1)
            if end < len(tokens) and tokens[end].text == ":":
                labels.append(tokens[i].word)
                i = end + 1
                continue
        break
    return tokens[i:], labels


def _pli_declare(items: list[_PliTokens], params: set[str], kinds: dict[str, str]) -> None:
    """What each declared name is: builtin, external (an entry constant), variable (an entry variable) or data."""
    for item in items:
        level = int(item[0].text) if item[0].text.isdigit() else 0
        rest = item[1:] if level else item
        if not rest:
            continue
        if rest[0].text == "(":  # factored attributes: DCL (A, B) ENTRY
            end = _pli_group(rest, 0)
            shared = rest[end:]
            _pli_declare([inner + shared for inner in _pli_split(rest[1 : end - 1])], params, kinds)
            continue
        name, attributes = rest[0].word, rest[1:]
        words, depth = set(), 0
        for token in attributes:
            depth += (token.text == "(") - (token.text == ")") if token.kind == "op" else 0
            if depth == 0:
                words.add(token.word)
        if "BUILTIN" in words:
            kind = "builtin"
        elif words & {"ENTRY", "RETURNS"}:
            dimensioned = bool(attributes) and attributes[0].text == "("
            held = dimensioned or level > 1 or name in params or words & {"VARIABLE", "INIT", "INITIAL", "VALUE"}
            kind = "variable" if held else "external"
        else:
            kind = "data"
        if kinds.get(name, "data") == "data":
            kinds[name] = kind


class _PliReader:
    def __init__(self, statements: list[_PliTokens]) -> None:
        self.internal: set[str] = set()
        self.params: set[str] = set()
        self.kinds: dict[str, str] = {}
        self.shapes: list[_Shape] = []
        self.statements: list[_PliTokens] = []
        preprocessor = False
        declarations = []
        for raw in statements:
            if raw[0].text == "%":  # a preprocessor statement; a %PROCEDURE runs to its %END at compile time
                words = [t.word for t in raw]
                if "PROC" in words or "PROCEDURE" in words:
                    preprocessor = True
                elif "END" in words:
                    preprocessor = False
                continue
            if preprocessor:
                continue
            body, labels = _pli_unprefixed(raw)
            if not body:
                continue
            self.statements.append(body)
            if _pli_targets(body) is None:
                if body[0].word in ("PROC", "PROCEDURE", "ENTRY"):
                    self.internal.update(labels)
                    self.params.update(t.word for t in body[1 : _pli_group(body, 1)] if t.word)
                elif body[0].word in ("DCL", "DECLARE"):
                    declarations.append(body[1:])
        for declaration in declarations:
            _pli_declare(_pli_split(declaration), self.params, self.kinds)

    def features(self, name: str) -> set[str] | None:
        """What a reference to `name` invokes; None when it is data (an array subscript, not a call)."""
        if name in self.internal:
            return {"internal"}
        kind = self.kinds.get(name)
        if kind:
            return None if kind == "data" else {kind}
        if name in self.params:
            return {"variable"}
        return {"builtin"} if name in _PLI_BUILTINS else {"undeclared"}

    def add(self, head: str, family: str, features: set[str], line: int) -> None:
        self.shapes.append(_Shape(_key("call", head, features), family, line))

    def references(
        self, tokens: _PliTokens, skip: frozenset[str] = frozenset(), targets: set[int] | None = None
    ) -> None:
        """The function references in an expression: a name with an argument list that is not declared data."""
        for i, token in enumerate(tokens[:-1]):
            if token.kind != "sym" or tokens[i + 1].text != "(" or token.text[0].isdigit():
                continue
            if token.word in skip or i in (targets or ()):
                continue
            features = self.features(token.word)
            if features is not None:
                self.add("function", "function", features, token.line)

    def call(self, tokens: _PliTokens, head: str = "call") -> None:
        """`CALL entry-reference(arguments) [TASK(..) EVENT(..) PRIORITY(..)]`; `tokens` follow the CALL."""
        if not tokens or tokens[0].kind != "sym":
            return
        i = 0
        while i + 2 < len(tokens) and tokens[i + 1].text in (".", "->") and tokens[i + 2].kind == "sym":
            i += 2
        features = self.features(tokens[i].word)
        self.add(head, "routine", {"variable"} if features is None else features, tokens[i].line)
        self.references(tokens[i + 1 :], frozenset({"TASK", "EVENT", "PRIORITY"}))

    def exec_statement(self, tokens: _PliTokens) -> None:
        words = [t.word for t in tokens] + ["", "", ""]
        system, verb = words[1], words[2]
        if system == "CICS" and verb in ("LINK", "XCTL"):
            for i, word in enumerate(words[: len(tokens) - 2]):
                if word == "PROGRAM" and tokens[i + 1].text == "(":
                    features = {"literal" if tokens[i + 2].kind == "str" else "identifier"}
                    self.add(f"cics-{verb.lower()}", "cics", features, tokens[0].line)
        elif system == "SQL" and verb == "INCLUDE" and len(tokens) > 3:
            features = {"system"} if words[3] in ("SQLCA", "SQLDA") else set()
            self.shapes.append(_Shape(_key("import", "sql-include", features), "include", tokens[0].line))
        elif system == "SQL" and verb == "CALL" and len(tokens) > 3:
            features = {"identifier" if tokens[3].text == ":" else "literal"}
            self.add("sql-call", "sql", features, tokens[0].line)

    def statement(self, tokens: _PliTokens) -> None:
        while tokens:
            targets = _pli_targets(tokens)
            if targets is not None:
                self.references(tokens, targets=targets)
                return
            verb, rest = tokens[0].word, tokens[1:]
            if verb == "IF":
                then = next((i for i, t in enumerate(rest) if t.word == "THEN"), len(rest))
                self.references(rest[:then])
                tokens = rest[then + 1 :]
            elif verb in ("ELSE", "OTHERWISE", "OTHER"):
                tokens = rest
            elif verb == "WHEN":
                end = _pli_group(rest, 0)
                self.references(rest[1 : end - 1])
                tokens = rest[end:]
            elif verb == "ON":  # ON condition[(ref)][, ...] [SNAP] on-unit
                i = _pli_group(rest, 1)
                while i < len(rest) and rest[i].text == ",":
                    i = _pli_group(rest, i + 2)
                tokens = rest[i + 1 :] if i < len(rest) and rest[i].word == "SNAP" else rest[i:]
            else:
                self.simple(verb, tokens, rest)
                return
            tokens = _pli_unprefixed(tokens)[0]

    def simple(self, verb: str, tokens: _PliTokens, rest: _PliTokens) -> None:
        """A statement that holds no other statement."""
        if verb == "CALL":
            self.call(rest)
        elif verb == "EXEC":
            self.exec_statement(tokens)
        elif verb == "FETCH":
            for item in _pli_split(rest):
                features = {"title"} if any(t.word == "TITLE" for t in item[1:]) else set()
                if self.kinds.get(item[0].word) == "variable":
                    features.add("variable")
                self.add("fetch", "load-module", features, item[0].line)
        elif verb in ("DCL", "DECLARE"):  # the INITIAL CALL attribute ("INITIAL attribute")
            for i, token in enumerate(rest[:-2]):
                if token.word in ("INIT", "INITIAL") and rest[i + 1].word == "CALL":
                    self.call(rest[i + 2 :], "initial-call")
        elif verb in ("PROC", "PROCEDURE", "ENTRY") or verb in _PLI_SKIPPED:
            return
        elif verb in _PLI_IO_VERBS:
            self.references(rest, _PLI_IO_OPTIONS)
        elif verb == "DO":
            self.references(rest, frozenset({"WHILE", "UNTIL", "TO", "BY", "UPTHRU", "DOWNTHRU", "REPEAT"}))
        else:
            self.references(rest)


def pli_shapes(source: bytes) -> list[_Shape]:
    statements, includes = _pli_statements(source.decode("utf-8", "replace"))
    reader = _PliReader(statements)
    for statement in reader.statements:
        reader.statement(statement)
    return sorted(includes + reader.shapes, key=lambda x: x.line)
