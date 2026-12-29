"""Graph-shape extractors for JCL, REXX, PL/I, HLASM, BMS, CSD and Db2 SQL (#10722, #10127), read without a tree-sitter grammar.

The shape miner (graph_shape_miner.py) reads every other language through a grammar; the language pack has none for
JCL, REXX, PL/I, HLASM, BMS, CSD or Db2 SQL. So these extractors are lexical, written from IBM's documented syntax (z/OS MVS JCL Reference;
z/OS TSO/E REXX Reference; Enterprise PL/I for z/OS Language Reference; HLASM Language Reference; z/OS MVS Assembler
Services Reference; CICS TS BMS macros and DFHCSDUP commands; Db2 for z/OS SQL Reference), and import no engine code: a shape count must never come from the reader it is used to judge.
COBOL's extractor is cobol_shapes in graph_shape_miner.py.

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

HLASM (a file with x86 or GNU assembler lines gets no key: `.asm` is shared):

    call:call            the CALL macro; +register (CALL (15)) +symbolic (&name)
    call:link            LINK, LINKX; +ep +eploc +de, with +register or +symbolic for the entry point's operand
    call:xctl            XCTL, XCTLX; the same features
    call:load            LOAD; the same features
    call:attach          ATTACH, ATTACHX; the same features
    call:vcon            a V-type address constant: =V(name) in an instruction, +dc in a DC
    call:branch-link     BAL BAS BASSM BRAS BRASL JAS JASL; +register (the target is a register's content)
    call:cics-link       EXEC CICS LINK PROGRAM(..); +literal +identifier
    call:cics-xctl       EXEC CICS XCTL PROGRAM(..); +literal +identifier
    call:cics-load       EXEC CICS LOAD PROGRAM(..); +literal +identifier
    call:cics-start      EXEC CICS START TRANSID(..); +literal +identifier
    call:macro           an operation that is no machine or assembler instruction; +inline (the file holds its
                         prototype) +system (IBM supplies it)
    import:copy          COPY member; +symbolic
    import:sql-include   EXEC SQL INCLUDE; +system (SQLCA, SQLDA)

BMS (assembler macro source, read as HLASM statements; `.map` is left out because JavaScript source maps share it):

    import:copy          COPY member; +symbolic

CSD (DFHCSDUP commands; `*` in column 1 is a comment, a command runs to the next one, and only a command's own
attributes count, so a keyword written inside another attribute's value gets none; +alter / +userdefine name the command):

    import:define-program      DEFINE PROGRAM(name): the resource's own name
    import:program-attribute   PROGRAM(name) on another resource; +<resource type> +continued (not the command's line)

Db2 SQL and SQL PL (a statement ends at `;`, or at the character a `--#SET TERMINATOR` line names; DDL heads such as
`REFERENCES t (`, built-in functions, data types and clause words get no key):

    call:call            CALL name; +qualified (schema.name) +remote (location.schema.name) +delimited
                         +no-arguments +in-procedure / +in-function / +in-trigger
    call:function        name(...) of a user-defined function; +qualified +remote +delimited and the same contexts
    import:connect       CONNECT TO database (a CLP script)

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


# The procedures of the repository being mined (`graph_shape_miner.project_names`); None for a lone file. PL/I has a
# function declared (`ENTRY`, or an internal procedure), so an undeclared `NAME(I)` in a member is an array of another
# member unless some procedure of the repository has that name.
PLI_PROJECT_CALLS: frozenset[str] | None = None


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

    def features(self, name: str, called: bool = False) -> set[str] | None:
        """What a reference to `name` invokes; None when it is data (an array subscript, not a call). `called`: the
        name follows CALL, which only a procedure does."""
        if name in self.internal:
            return {"internal"}
        kind = self.kinds.get(name)
        if kind:
            return None if kind == "data" else {kind}
        if name in self.params:
            return {"variable"}
        if name in _PLI_BUILTINS:
            return {"builtin"}
        if PLI_PROJECT_CALLS is not None and name not in PLI_PROJECT_CALLS and not called:
            return None
        return {"undeclared"}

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
        features = self.features(tokens[i].word, called=True)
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


def pli_procedures(source: bytes) -> frozenset[str]:
    """The labels of every PROCEDURE and ENTRY of one file."""
    return frozenset(_PliReader(_pli_statements(source.decode("utf-8", "replace"))[0]).internal)


def pli_shapes(source: bytes) -> list[_Shape]:
    statements, includes = _pli_statements(source.decode("utf-8", "replace"))
    reader = _PliReader(statements)
    for statement in reader.statements:
        reader.statement(statement)
    return sorted(includes + reader.shapes, key=lambda x: x.line)


# ------------------------------------------------------------------------------------------------ HLASM

HLASM_SUFFIXES = (".asm", ".hlasm", ".mac", ".psb", ".dbd", ".ASM", ".HLASM", ".MAC", ".PSB", ".DBD")

# HLASM Language Reference, assembler and conditional assembly instructions
_ASM_DIRECTIVES = frozenset(
    "ACONTROL ADATA AEJECT ACTR AGO AGOB AIF AIFB AINSERT ALIAS AMODE ANOP AREAD ASPACE CATTR CCW CCW0 CCW1 CEJECT "
    "CNOP COM COPY CSECT CXD DC DROP DS DSECT DXD EJECT END ENTRY EQU EXEC EXITCTL EXTRN GBLA GBLB GBLC ICTL ISEQ "
    "LCLA LCLB LCLC LOCTR LTORG MACRO MEND MEXIT MNOTE OPSYN ORG POP PRINT PUNCH PUSH REPRO RMODE RSECT SETA SETAF "
    "SETB SETC SETCF SPACE START TITLE USING WXTRN XATTR".split()
)
# z/Architecture Principles of Operation, mnemonics (the groups an application program writes)
_ASM_MACHINE = frozenset(
    "A AD ADR AE AER AFI AG AGF AGFI AGFR AGHI AGHIK AGR AGRK AH AHI AHIK AHY AL ALC ALCG ALCGR ALCR ALFI ALG ALGF "
    "ALGFR ALGR ALGRK ALR ALRK ALY AP AR ARK AU AUR AW AWR AY AXR "
    "BAKR BAL BALR BAS BASR BASSM BC BCR BCT BCTG BCTGR BCTR BIC BRAS BRASL BRC BRCL BRCT BRCTG BRXH BRXLE BSM BXH "
    "BXLE "
    "C CD CDR CDS CDSG CDSY CE CER CFI CG CGF CGFI CGFR CGHI CGR CGRJ CGIJ CH CHI CHSI CHY CIJ CIB CL CLC CLCL CLCLE "
    "CLCLU CLFI CLG CLGF CLGFR CLGR CLGRJ CLGIJ CLHHSI CLI CLIJ CLIY CLM CLMH CLMY CLR CLRJ CLRL CLST CLY CP CR CRJ "
    "CRL CS CSG CSY CU12 CU14 CU21 CU24 CU41 CU42 CUSE CUTFU CUUTF CVB CVBG CVBY CVD CVDG CVDY CY "
    "D DD DDR DE DER DL DLG DLGR DLR DP DR DSG DSGF DSGFR DSGR "
    "EAR ED EDMK EPSW EX EXRL HDR HER "
    "IC ICM ICMH ICMY ICY IIHF IIHH IIHL IILF IILH IILL IPM "
    "L LA LAA LAAG LAE LAEY LAM LAMY LAN LAO LARL LAX LAY LB LBR LCDR LCER LCGFR LCGR LCR LD LDE LDGR LDR LDY LE LER "
    "LEY LFH LG LGB LGBR LGDR LGF LGFI LGFR LGFRL LGH LGHI LGHR LGR LGRL LH LHI LHR LHRL LHY LLC LLCR LLGC LLGCR LLGF "
    "LLGFR LLGH LLGHR LLGT LLGTR LLH LLHR LLIHF LLIHH LLIHL LLILF LLILH LLILL LM LMG LMH LMY LNDR LNER LNGFR LNGR LNR "
    "LOC LOCG LOCGR LOCR LPDR LPER LPGFR LPGR LPQ LPR LPSW LPSWE LR LRL LRV LRVG LRVGR LRVH LRVR LT LTDR LTER LTG "
    "LTGF LTGFR LTGR LTR LXR LY LZDR LZER "
    "M MD MDR ME MER MFY MH MHI MHY ML MLG MLGR MLR MP MR MS MSC MSFI MSG MSGC MSGF MSGFI MSGFR MSGR MSR MSY MVC MVCIN "
    "MVCK MVCL MVCLE MVCLU MVCOS MVCP MVCS MVHHI MVHI MVGHI MVI MVIY MVN MVO MVST MVZ MXBR MY "
    "N NC NG NGR NGRK NI NIHF NIHH NIHL NILF NILH NILL NIY NR NRK NY "
    "O OC OG OGR OGRK OI OIHF OIHH OIHL OILF OILH OILL OIY OR ORK OY "
    "PACK PC PFD PKA PKU PLO PPA PR PT "
    "RISBG RISBGN RISBHG RISBLG RLL RLLG RNSBG ROSBG RXSBG "
    "S SAC SACF SAM24 SAM31 SAM64 SAR SD SDR SE SER SG SGF SGFR SGR SGRK SH SHY SL SLA SLAG SLAK SLB SLBG SLBGR SLBR "
    "SLDA SLDL SLFI SLG SLGF SLGFR SLGR SLGRK SLL SLLG SLLK SLR SLRK SLY SP SPM SQDR SR SRA SRAG SRAK SRDA SRDL SRK "
    "SRL SRLG SRLK SRNM SRP SRST SRSTU ST STAM STAMY STC STCK STCKE STCKF STCM STCMH STCMY STCY STD STDY STE STEY STFH "
    "STFL STFLE STG STGRL STH STHRL STHY STM STMG STMH STMY STNSM STOC STOCG STOSM STPQ STRL STRV STRVG STRVH STSI STY "
    "SU SUR SVC SW SWR SXR SY "
    "TAM TM TMH TMHH TMHL TML TMLH TMLL TMY TP TR TRE TROO TROT TRT TRTE TRTO TRTR TRTRE TRTT TS "
    "UNPK UNPKA UNPKU UPT X XC XG XGR XGRK XI XIHF XILF XIY XR XRK XY ZAP "
    "ADBR AEBR AXBR CDBR CEBR CXBR CDFBR CDGBR CEFBR CEGBR CFDBR CFEBR CGDBR CGEBR DDBR DEBR LDEBR LEDBR LTDBR LTEBR "
    "MDB MDBR MEEBR SDB SDBR SEBR SQDBR SQEBR ADB AEB CDB CEB DDB DEB SEB "
    "ADTR AXTR CDTR CXTR CDGTR CGDTR DDTR MDTR SDTR LTDTR".split()
)
# extended mnemonics: a branch or jump on a condition (HLASM Language Reference, "Extended branch mnemonics")
_ASM_CONDITIONS = ("", "H", "L", "E", "NH", "NL", "NE", "O", "NO", "P", "M", "Z", "NP", "NM", "NZ")
_ASM_BRANCHES = frozenset(
    f"{head}{condition}{tail}"
    for head, tail in (("B", ""), ("B", "R"), ("J", ""), ("BR", ""), ("JL", ""), ("BI", ""))
    for condition in _ASM_CONDITIONS
) | frozenset("NOP NOPR JNOP JC JCT JCTG JXH JXLE".split())
# macros IBM supplies: z/OS services and data management, IMS generation, and the products' name prefixes
_ASM_IBM_MACROS = frozenset(
    "ABEND ACB BLDL CHAP CHECK CLOSE CVT DCB DCBD DELETE DEQ DETACH DYNALLOC ENDREQ ENQ ERASE ESPIE ESTAE ESTAEX "
    "EXLST EXTRACT FIND FREEMAIN GENCB GET GETMAIN IDENTIFY MODCB MODESET NOTE OPEN POINT POST PUT READ RETURN RPL "
    "SAVE SETRP SHOWCB SNAP SPIE STAE STCKCONV STIMER STORAGE STOW TESTCB TIME TTIMER WAIT WRITE WTL WTO WTOR YREGS "
    "DATASET DBD DBDGEN FIELD FINISH LCHILD PCB PSBGEN SEGM SENFLD SENSEG XDFLD".split()
)
_ASM_IBM_PREFIXES = ("DFH", "DFS", "DSN", "IEA", "IEF", "IEZ", "IGG", "IHA", "IKJ", "ISG", "IXC")
_ASM_BRANCH_LINK = frozenset("BAL BAS BRAS BRASL JAS JASL".split())
_ASM_BRANCH_LINK_RR = frozenset("BALR BASR BASSM".split())
_ASM_SERVICES = {"LINK": "link", "LINKX": "link", "XCTL": "xctl", "XCTLX": "xctl", "LOAD": "load"}
_ASM_SERVICES.update({"ATTACH": "attach", "ATTACHX": "attach"})
# a line only an x86 or GNU assembler writes: a `;` comment, or its section and symbol directives
_ASM_FOREIGN = re.compile(
    r"^[ \t]*(?:;|section[ \t]+\.|global[ \t]+[\w.]+[ \t]*$|\.(?:globl|global|text|section)\b)", re.M | re.I
)
_ASM_VCON = re.compile(r"=[0-9]{0,4}V(?:L[0-9])?\(([^()]*)\)", re.I)
_ASM_DC_VCON = re.compile(r"(?:^|,)[0-9]{0,4}V(?:L[0-9])?\(([^()]*)\)", re.I)
_ASM_QUOTED = re.compile(r"'(?:[^']|'')*'")
# an attribute reference (L'FIELD, T'&P): the apostrophe opens no string
_ASM_ATTRIBUTE = re.compile(r"(?<![\w@#$&])[LKNISDOT]'(?=[A-Za-z@#$&_*=])", re.I)
_ASM_CICS = re.compile(r"CICS[ \t]+(LINK|XCTL|LOAD|START)\b(.*)", re.I)
_ASM_SQL = re.compile(r"SQL[ \t]+INCLUDE[ \t]+([\w@#$]+)", re.I)
# an operation is an ordinary symbol; anything else is a line that lost its continuation mark
_ASM_SYMBOL = re.compile(r"[A-Z@#$_][\w@#$]*\Z", re.I)


class _AsmStatement(NamedTuple):
    op: str
    operands: str  # without the remarks
    text: str  # everything after the operation: EXEC reads words, so it has no remarks
    line: int


def _asm_quote(text: str, i: int) -> bool:
    """Whether the apostrophe at `i` opens or closes a string (it is not an attribute reference's)."""
    return not (i and _ASM_ATTRIBUTE.match(text, i - 1))


def _asm_operands(segments: list[str]) -> str:
    """The operand field of a statement: it ends at the first blank outside quotes, unless a comma stands before the
    blank and a continuation line follows (the alternate continuation format)."""
    out: list[str] = []
    quoted = False
    for index, segment in enumerate(segments):
        text = segment if quoted else segment.lstrip()
        ended = False
        for i, char in enumerate(text):
            if char == "'" and (quoted or _asm_quote(text, i)):
                quoted = not quoted
            elif char.isspace() and not quoted:
                ended = True
                break
            out.append(char)
        if index and not text:
            break
        if ended and not (out and out[-1] == ","):
            break
    return "".join(out)


def _asm_statements(text: str) -> list[_AsmStatement]:
    """The statements: column 1 `*` or `.*` is a comment, a non-blank column 72 continues the statement at column 16,
    columns 73 and on are the sequence field."""
    lines = [line.expandtabs() for line in text.splitlines()]
    statements: list[_AsmStatement] = []
    i = 0
    while i < len(lines):
        first, number = lines[i], i + 1
        segments = [first[:71].rstrip()]
        while lines[i][71:72].strip() and i + 1 < len(lines):
            i += 1
            segments.append(lines[i][15:71].rstrip())
        i += 1
        if first.startswith(("*", ".*")):
            continue
        words = segments[0].split()
        if not segments[0][:1].isspace():
            words = words[1:]  # the name field
        if not words:
            continue
        after_name = segments[0] if segments[0][:1].isspace() else segments[0].split(None, 1)[1]
        parts = after_name.split(None, 1)
        tail = [parts[1] if len(parts) > 1 else "", *segments[1:]]
        # a statement whose operands start on the continuation line has none on the first
        operands = _asm_operands(tail if tail[0] else tail[1:])
        statements.append(_AsmStatement(parts[0].upper(), operands, " ".join(t.strip() for t in tail).strip(), number))
    return statements


def _asm_split(operands: str) -> list[str]:
    """The operands, cut at the commas outside every parenthesis and quoted string."""
    items: list[str] = []
    depth, start, quoted = 0, 0, False
    for i, char in enumerate(operands):
        if char == "'" and (quoted or _asm_quote(operands, i)):
            quoted = not quoted
        elif not quoted and char in "()":
            depth += 1 if char == "(" else -1
        elif not quoted and char == "," and depth == 0:
            items.append(operands[start:i])
            start = i + 1
    items.append(operands[start:])
    return items


def _asm_form(operand: str) -> set[str]:
    """What an entry-point operand holds when it is no name: a register's content or a variable symbol."""
    if operand.startswith("("):
        return {"register"}
    return {"symbolic"} if "&" in operand else set()


def _asm_exec(statement: _AsmStatement) -> list[_Shape]:
    include = _ASM_SQL.match(statement.text)
    if include:
        features = {"system"} if include.group(1).upper() in ("SQLCA", "SQLDA") else set()
        return [_Shape(_key("import", "sql-include", features), "include", statement.line)]
    command = _ASM_CICS.match(statement.text)
    if not command:
        return []
    verb = command.group(1).lower()
    option = "TRANSID" if verb == "start" else "PROGRAM"
    target = re.search(rf"\b{option}[ \t]*\([ \t]*(['\w@#$&])", command.group(2), re.I)
    if not target:
        return []
    features = {"literal" if target.group(1) == "'" else "identifier"}
    return [_Shape(_key("call", f"cics-{verb}", features), "cics", statement.line)]


def _asm_vcons(statement: _AsmStatement) -> list[_Shape]:
    if statement.op == "DC":  # the constant is the operand itself
        pattern, scanned, features = _ASM_DC_VCON, statement.operands, {"dc"}
    else:  # a literal in an instruction's operand
        pattern, scanned, features = _ASM_VCON, _ASM_QUOTED.sub("''", statement.operands), set()
    names = [name for found in pattern.finditer(scanned) for name in found.group(1).split(",") if name.strip()]
    return [_Shape(_key("call", "vcon", features), "vcon", statement.line) for _ in names]


def _asm_shapes_of(statement: _AsmStatement, inline: set[str]) -> list[_Shape]:
    op, operands, line = statement.op, statement.operands, statement.line
    if op == "EXEC":
        return _asm_exec(statement)
    if op == "COPY":
        features = {"symbolic"} if "&" in operands else set()
        return [_Shape(_key("import", "copy", features), "include", line)] if operands else []
    shapes = _asm_vcons(statement)
    if op in _ASM_DIRECTIVES or not _ASM_SYMBOL.match(op):
        return shapes
    items = _asm_split(operands)
    if op in _ASM_BRANCH_LINK:
        if len(items) > 1:
            features = {"register"} if "(" in items[1] else set()
            shapes.append(_Shape(_key("call", "branch-link", features), "branch", line))
    elif op in _ASM_BRANCH_LINK_RR:
        if len(items) > 1 and items[1].upper() not in ("0", "R0"):  # register 0: no branch is taken
            shapes.append(_Shape(_key("call", "branch-link", {"register"}), "branch", line))
    elif op in _ASM_MACHINE or op in _ASM_BRANCHES:
        return shapes
    elif op == "CALL":
        if items[0]:
            shapes.append(_Shape(_key("call", "call", _asm_form(items[0])), "program-call", line))
    elif op in _ASM_SERVICES:
        for item in items:
            keyword, equals, value = item.partition("=")
            if equals and keyword.upper() in ("EP", "EPLOC", "DE"):
                features = {keyword.lower()} | (_asm_form(value) if keyword.upper() == "EP" else set())
                shapes.append(_Shape(_key("call", _ASM_SERVICES[op], features), "program-call", line))
    else:
        if op in inline:
            features = {"inline"}
        else:
            features = {"system"} if op in _ASM_IBM_MACROS or op.startswith(_ASM_IBM_PREFIXES) else set()
        shapes.append(_Shape(_key("call", "macro", features), "macro", line))
    return shapes


def hlasm_shapes(source: bytes) -> list[_Shape]:
    text = source.decode("utf-8", "replace")
    if _ASM_FOREIGN.search(text):
        return []
    statements = _asm_statements(text)
    prototypes = {i + 1 for i, s in enumerate(statements) if s.op == "MACRO"}
    inline = {statements[i].op for i in prototypes if i < len(statements)}
    shapes: list[_Shape] = []
    for i, statement in enumerate(statements):
        if i not in prototypes:
            shapes.extend(_asm_shapes_of(statement, inline))
    return shapes


# ------------------------------------------------------------------------------------------------ BMS

BMS_SUFFIXES = (".bms", ".BMS")


def bms_shapes(source: bytes) -> list[_Shape]:
    """The one load a map source writes is the assembler's COPY; its macros (DFHMSD, DFHMDI, DFHMDF) load nothing."""
    return [
        shape
        for statement in _asm_statements(source.decode("utf-8", "replace"))
        if statement.op == "COPY"
        for shape in _asm_shapes_of(statement, set())
    ]


# ------------------------------------------------------------------------------------------------ CSD

CSD_SUFFIXES = (".csd", ".rdo", ".CSD", ".RDO")

# DFHCSDUP commands (CICS TS Resource Definition): each starts a line and ends the command before it
_CSD_COMMAND = re.compile(
    r"^[ \t]*(ADD|ALTER|APPEND|COPY|DEFINE|DELETE|EXTRACT|INITIALIZE|LIST|MIGRATE|PROCESS|REMOVE|SCAN|SERVICE|"
    r"UPGRADE|USERDEFINE|VERIFY)(?=[ \t]|$)",
    re.I,
)
_CSD_DEFINERS = ("DEFINE", "ALTER", "USERDEFINE")
_CSD_OPERAND = re.compile(r"([A-Za-z]+)[ \t\n]*\(")


def _csd_commands(text: str) -> list[tuple[int, str, str]]:
    """(line, verb, the text after the verb) per command. Columns 73-80 are the sequence field."""
    commands: list[tuple[int, str, list[str]]] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw[:72]
        if line.startswith("*"):
            continue
        found = _CSD_COMMAND.match(line)
        if found:
            commands.append((number, found.group(1).upper(), [line[found.end() :]]))
        elif commands:
            # keep the line count: a comment line between two attributes still counts as a later line
            commands[-1][2].extend([""] * (number - commands[-1][0] - len(commands[-1][2])) + [line])
    return [(number, verb, "\n".join(lines)) for number, verb, lines in commands]


def _csd_operands(body: str) -> list[tuple[str, int]]:
    """(keyword, lines below the command) for each KEYWORD(value) outside every other value."""
    operands: list[tuple[str, int]] = []
    i = 0
    while found := _CSD_OPERAND.search(body, i):
        operands.append((found.group(1).upper(), body.count("\n", 0, found.start())))
        depth, i = 1, found.end()
        while i < len(body) and depth:
            depth += {"(": 1, ")": -1}.get(body[i], 0)
            i += 1
    return operands


def csd_shapes(source: bytes) -> list[_Shape]:
    shapes: list[_Shape] = []
    for line, verb, body in _csd_commands(source.decode("utf-8", "replace")):
        operands = _csd_operands(body) if verb in _CSD_DEFINERS else []
        if not operands:
            continue
        resource = operands[0][0]
        command = set() if verb == "DEFINE" else {verb.lower()}
        if resource == "PROGRAM":
            shapes.append(_Shape(_key("import", "define-program", command), "resource-definition", line))
        for keyword, below in operands[1:]:
            if keyword == "PROGRAM":
                features = command | {resource.lower()} | ({"continued"} if below else set())
                key = _key("import", "program-attribute", features)
                shapes.append(_Shape(key, "resource-definition", line + below))
    return shapes


# ------------------------------------------------------------------------------------------------ Db2 SQL

SQL_SUFFIXES = (".sql", ".ddl", ".dml", ".SQL", ".DDL", ".DML")  # the extensions Db2 SQL claims (shared with others)

# Db2 for z/OS SQL Reference, "Built-in functions" and "Data types": these before a `(` are no user-defined function
_SQL_BUILTIN = frozenset(
    """ABS ACOS ADD_DAYS ADD_MONTHS AGE_AT ARRAY_AGG ARRAY_DELETE ARRAY_FIRST ARRAY_LAST ARRAY_NEXT ARRAY_PRIOR ASCII
    ASCII_CHR ASCII_STR ASIN ATAN ATAN2 ATANH AVG BIGINT BINARY BITAND BITANDNOT BITNOT BITOR BITXOR BLOB BTRIM CARDINALITY
    CCSID_ENCODING CEIL CEILING CHAR CHAR9 CHARACTER_LENGTH CHR CLOB COALESCE COLLATION_KEY COMPARE_DECFLOAT CONCAT
    CONTAINS CORRELATION COS COSH COUNT COUNT_BIG COVARIANCE COVARIANCE_SAMP CUME_DIST DATE DAY DAYOFMONTH DAYOFWEEK
    DAYOFWEEK_ISO DAYOFYEAR DAYS DAYS_BETWEEN DBCLOB DEC DECFLOAT DECFLOAT_FORMAT DECFLOAT_SORTKEY DECIMAL DECODE
    DECRYPT_BINARY DECRYPT_BIT DECRYPT_CHAR DECRYPT_DATAKEY_BIGINT DEGREES DENSE_RANK DIFFERENCE DIGITS DOUBLE
    DOUBLE_PRECISION DSN_XMLVALIDATE EBCDIC_CHR EBCDIC_STR ENCRYPT_DATAKEY ENCRYPT_TDES EXP EXTRACT FIRST_VALUE FLOAT
    FLOOR GENERATE_UNIQUE GETHINT GETVARIABLE GRAPHIC GREATEST GROUPING HASH HASH_CRC32 HASH_MD5 HASH_SHA1 HASH_SHA256
    HEX HOUR IDENTITY_VAL_LOCAL IFNULL INSERT INSTR INT INTEGER JSON_ARRAY JSON_ARRAYAGG JSON_OBJECT JSON_OBJECTAGG
    JSON_QUERY JSON_VAL JSON_VALUE JULIAN_DAY LAG LAST_DAY LAST_VALUE LCASE LEAD LEAST LEFT LENGTH LISTAGG LN LOCATE
    LOCATE_IN_STRING LOG10 LOWER LPAD LTRIM MAX MAX_CARDINALITY MEDIAN MICROSECOND MIDNIGHT_SECONDS MIN MINUTE MOD
    MONTH MONTHS_BETWEEN MQREAD MQREADALL MQRECEIVE MQSEND MULTIPLY_ALT NCHAR NCLOB NEXT_DAY NEXT_MONTH NORMALIZE_DECFLOAT
    NORMALIZE_STRING NTH_VALUE NTILE NULLIF NUMERIC NVARCHAR NVL OVERLAY PACK PERCENT_RANK PERCENTILE_CONT
    PERCENTILE_DISC POSITION POSSTR POWER QUANTIZE QUARTER RADIANS RAISE_ERROR RAND RANK RATIO_TO_REPORT REAL
    REGEXP_COUNT REGEXP_INSTR REGEXP_LIKE REGEXP_REPLACE REGEXP_SUBSTR REGR_AVGX REGR_AVGY REGR_COUNT REGR_INTERCEPT
    REGR_R2 REGR_SLOPE REGR_SXX REGR_SXY REGR_SYY REPEAT REPLACE RID RIGHT ROUND ROUND_TIMESTAMP ROW_NUMBER ROWID RPAD
    RTRIM SCORE SECOND SIGN SIN SINH SMALLINT SOUNDEX SPACE SQRT STDDEV STDDEV_POP STDDEV_SAMP STRIP SUBSTR SUBSTRING
    SUM TAN TANH TIME TIMESTAMP TIMESTAMPADD TIMESTAMPDIFF TIMESTAMP_FORMAT TIMESTAMP_ISO TIMESTAMP_TZ TO_CHAR TO_CLOB
    TO_DATE TO_NUMBER TO_TIMESTAMP TOTALORDER TRANSLATE TRIM TRIM_ARRAY TRUNC TRUNCATE TRUNC_TIMESTAMP UCASE UNICODE
    UNICODE_STR UNNEST UPPER VALUE VARBINARY VARCHAR VARCHAR9 VARCHAR_BIT_FORMAT VARCHAR_FORMAT VARGRAPHIC VARIANCE
    VAR_POP VAR_SAMP VERIFY_GROUP_FOR_USER VERIFY_ROLE_FOR_USER VERIFY_TRUSTED_CONTEXT_ROLE_FOR_USER WEEK WEEK_ISO
    WRAP XMLAGG XMLATTRIBUTES XMLCOMMENT XMLCONCAT XMLDOCUMENT XMLELEMENT XMLFOREST XMLNAMESPACES XMLPARSE XMLPI
    XMLQUERY XMLSERIALIZE XMLTABLE XMLTEXT XMLEXISTS XMLCAST XML YEAR CAST""".split()
)
# Words of the SQL grammar that can stand before a `(`
_SQL_CLAUSE = frozenset(
    """ALL AND ANY ARRAY AS ASYMMETRIC AT ATOMIC BEGIN BETWEEN BY CASE CHARACTER CHECK COLUMNS CONSTRAINT CUBE DECLARE
    DEFAULT DISTINCT DO ELSE ELSEIF END EXCEPT EXISTS FETCH FOR FOREIGN FROM FUNCTION GENERATED GROUPING HAVING IF IN
    INDEX INNER INTERSECT INTERVAL INTO IS JOIN KEY LATERAL LIKE NOT OF OLD NEW ON OPTIONS OR ORDER OUTER OVER PARTITION
    PERIOD PRIMARY PROCEDURE RANGE REFERENCES RETURN RETURNS ROLLUP ROW ROWS SELECT SET SETS SOME TABLE THEN TRIGGER
    TYPE UNION UNIQUE UNTIL USING VALUES VARYING VIEW WHEN WHERE WHILE WITH WITHIN""".split()
)
# the word before a name that makes `name (` a declaration or a DDL head, not a reference
_SQL_HEADS = frozenset(
    "AS CONSTRAINT FUNCTION INDEX INTO KEY PROCEDURE REFERENCES TABLE TRIGGER TYPE VIEW WITH".split()
)
_SQL_ON_OBJECT = frozenset({"COMMENT", "CREATE", "GRANT", "LABEL", "REVOKE"})  # their `ON t (` names a table
_SQL_SYSTEM_SCHEMAS = frozenset({"SYSIBM", "SYSFUN", "SYSPROC"})
_SQL_TOKEN = re.compile(
    r"(?P<comment>--[^\n]*|/\*.*?(?:\*/|\Z))"
    r"|(?P<str>'(?:[^']|'')*'?)"
    r'|(?P<delim>"(?:[^"\n]|"")*"?)'
    r"|(?P<word>[\w#$@]+)"
    r"|(?P<newline>\n)|(?P<blank>[^\S\n]+)|(?P<op>.)",
    re.S,
)
_SQL_SET_TERMINATOR = re.compile(r"--#SET[ \t]+TERMINATOR[ \t]+(\S)", re.I)


class _SqlToken(NamedTuple):
    kind: str  # word | delim | str | op | end
    text: str
    line: int

    @property
    def word(self) -> str:
        return self.text.upper() if self.kind == "word" else ""


def _sql_statements(text: str) -> list[list[_SqlToken]]:
    """The statements of a script. One ends at the terminator outside every BEGIN / CASE block, so a routine whose
    body holds `;` stays one statement."""
    statements: list[list[_SqlToken]] = [[]]
    terminator, depth, pos, line = ";", 0, 0, 1
    closing = False  # the last token was END: `END IF` and its kin close no block
    while pos < len(text):
        m = _SQL_TOKEN.match(text, pos)
        assert m is not None  # noqa: S101 -- `op` and `newline` cover every character
        kind, value, pos = m.lastgroup or "", m.group(), m.end()
        if kind == "word" and terminator in value:  # `END@`: the terminator is also a name character
            cut = value.index(terminator)
            value = value[:cut] if cut else terminator
            kind, pos = ("word" if cut else "op"), m.start() + len(value)
        if kind in ("comment", "str", "blank", "newline"):
            setting = _SQL_SET_TERMINATOR.match(value) if kind == "comment" else None
            if setting:
                terminator = setting.group(1)
            if kind == "str":
                statements[-1].append(_SqlToken("str", value, line))
            line += value.count("\n")
            continue
        token = _SqlToken(kind, value, line)
        word = token.word
        if closing:
            depth -= word not in ("IF", "WHILE", "LOOP", "REPEAT", "FOR")
            closing = False
            if word == "CASE":  # `END CASE` closes the CASE and opens none
                statements[-1].append(token)
                continue
        if word in ("BEGIN", "CASE"):
            depth += 1
        elif word == "END":
            closing = True
        if value == terminator and kind == "op" and (terminator != ";" or depth <= 0):
            statements.append([])
            depth = 0
        else:
            statements[-1].append(token)
    return [s for s in statements if s]


def _sql_name(tokens: list[_SqlToken], start: int) -> tuple[list[_SqlToken], int]:
    """The parts of a `a.b.c` name at `start` and the index after it; no part when no name stands there."""
    parts: list[_SqlToken] = []
    i = start
    while i < len(tokens) and tokens[i].kind in ("word", "delim"):
        parts.append(tokens[i])
        i += 1
        if i + 1 >= len(tokens) or tokens[i].text != "." or tokens[i + 1].kind not in ("word", "delim"):
            break
        i += 1
    return parts, i


def _sql_features(parts: list[_SqlToken], context: set[str]) -> set[str]:
    features = set(context)
    if len(parts) > 1:
        features.add("remote" if len(parts) > 2 else "qualified")
    if parts[-1].kind == "delim":
        features.add("delimited")
    return features


def _sql_context(tokens: list[_SqlToken]) -> set[str]:
    """+in-procedure / +in-function / +in-trigger for the statement that creates (or alters) one."""
    words = [t.word for t in tokens[:6]]
    if not words or words[0] not in ("CREATE", "ALTER"):
        return set()
    return next(({f"in-{w.lower()}"} for w in words[1:] if w in ("PROCEDURE", "FUNCTION", "TRIGGER")), set())


def _sql_names_columns(tokens: list[_SqlToken], opening: int) -> bool:
    """Whether the group at `opening` is followed by `AS (`: `name (columns) AS (` is a common table expression."""
    depth = 0
    for i in range(opening, len(tokens)):
        if tokens[i].kind == "op":
            depth += (tokens[i].text == "(") - (tokens[i].text == ")")
        if depth <= 0:
            return [t.text.upper() for t in tokens[i + 1 : i + 3]] == ["AS", "("]
    return False


def _sql_shapes_of(
    tokens: list[_SqlToken],
    outer: frozenset[str] = frozenset(),
    builtins: frozenset[str] = frozenset(),
    heads: frozenset[str] = frozenset(),
    schemas: frozenset[str] = frozenset(),
) -> list[_Shape]:
    """The calls of one statement. A dialect adds the context of an enclosing body, its own built-ins and DDL heads."""
    shapes: list[_Shape] = []
    context = _sql_context(tokens) | outer
    verb = tokens[0].word
    if verb == "CONNECT" and len(tokens) > 2 and tokens[1].word == "TO":
        shapes.append(_Shape(_key("import", "connect", set()), "include", tokens[0].line))
    i = 0
    while i < len(tokens):
        previous = tokens[i - 1] if i else None
        if tokens[i].word == "CALL" and (previous is None or previous.text != "."):
            parts, after = _sql_name(tokens, i + 1)
            if parts:
                features = _sql_features(parts, context)
                if after >= len(tokens) or tokens[after].text != "(":
                    features.add("no-arguments")
                shapes.append(_Shape(_key("call", "call", features), "plain-call", tokens[i].line))
                i = after
                continue
        parts, after = _sql_name(tokens, i)
        if not parts:
            i += 1
            continue
        i = after
        if after >= len(tokens) or tokens[after].text != "(":
            continue
        name, schema = parts[-1], parts[-2].text.upper() if len(parts) > 1 else ""
        if schema in _SQL_SYSTEM_SCHEMAS | schemas or (
            len(parts) == 1 and name.word in _SQL_BUILTIN | _SQL_CLAUSE | builtins
        ):
            continue
        head = previous.word if previous else ""
        if head in _SQL_HEADS | heads or (previous is not None and previous.text == ")"):
            continue  # a declared name, or the column list of a correlation name
        if (head == "ON" and verb in _SQL_ON_OBJECT and not context) or _sql_names_columns(tokens, after):
            continue
        key = _key("call", "function", _sql_features(parts, context))
        shapes.append(_Shape(key, "plain-call", parts[0].line))
    return shapes


def db2_sql_shapes(source: bytes) -> list[_Shape]:
    statements = _sql_statements(source.decode("utf-8", "replace"))
    return [shape for statement in statements for shape in _sql_shapes_of(statement)]


# ------------------------------------------------------------------------------------------------ PostgreSQL, SQLite

POSTGRESQL_SUFFIXES = (*SQL_SUFFIXES, ".psql", ".pgsql")
# PostgreSQL manual, "Functions and Operators", "Data Types", "Index Types": no user-defined function before a `(`
_PG_BUILTIN = frozenset(
    """AGE ARRAY_APPEND ARRAY_LENGTH ARRAY_LOWER ARRAY_POSITION ARRAY_TO_STRING ARRAY_UPPER BIT BIGSERIAL BOOL BOOLEAN
    BOOL_AND BOOL_OR BRIN BTREE BYTEA CBRT CHAR_LENGTH CLOCK_TIMESTAMP CONCAT_WS CONVERT_FROM CONVERT_TO CURRENT_SETTING
    CURRVAL DATE_PART DATE_TRUNC ENCODE ENUM EVERY FILTER FORMAT GENERATE_SERIES GENERATE_SUBSCRIPTS GEN_RANDOM_UUID
    GIN GIST INET INITCAP INT2 INT4 INT8 INTERVAL JSON JSONB JSONB_AGG JSONB_BUILD_ARRAY JSONB_BUILD_OBJECT JSONB_SET
    JSON_AGG JSON_BUILD_ARRAY JSON_BUILD_OBJECT LASTVAL LOG MAKE_DATE MAKE_INTERVAL MD5 MODE NEXTVAL NOW NUM_NULLS
    OCTET_LENGTH PG_ADVISORY_LOCK PG_ADVISORY_XACT_LOCK PG_NOTIFY PG_SLEEP PLAINTO_TSQUERY QUOTE_IDENT QUOTE_LITERAL
    QUOTE_NULLABLE RANDOM REGEXP_MATCHES REVERSE ROW_TO_JSON SERIAL SETVAL SETWEIGHT SET_CONFIG SPGIST SPLIT_PART
    STARTS_WITH STATEMENT_TIMESTAMP STRING_AGG STRING_TO_ARRAY STRPOS TEXT TIMESTAMPTZ TO_HEX TO_JSON TO_JSONB TO_TSQUERY
    TO_TSVECTOR TS_RANK TXID_CURRENT UUID WIDTH_BUCKET""".split()
)
# the word before a name that makes `name (` a declaration, a DDL head or a prepared statement, not a function
_PG_HEADS = frozenset("AGGREGATE COPY EXECUTE EXISTS OPERATOR PREPARE".split())
_PG_INCLUDES = {"i": "i", "include": "include", "ir": "ir", "include_relative": "include-relative"}
_SQLITE_DOT = frozenset({"read", "load", "import"})
_DOLLAR_QUOTE = re.compile(r"\$(?:[A-Za-z_]\w*)?\$")
_PG_CAST = re.compile(r"::\s*[A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)?(?:\s*\([\d\s,]*\))?")
_PG_TRANSACTION = re.compile(r"(?i)\bBEGIN(?=(?:\s+(?:TRANSACTION|WORK))?\s*;|\s+(?:ISOLATION|READ)\b)")


def _sql_script(text: str, postgres: bool) -> tuple[str, list[str], list[tuple[int, str]]]:
    """(the SQL, the dollar-quoted bodies, the client commands). Comments and `E'..'` strings are blanked and a body
    becomes the string `'\\0N'`, every newline kept; a psql `\\x` or sqlite3 `.x` line is taken out as a command."""
    out: list[str] = []
    bodies: list[str] = []
    commands: list[tuple[int, str]] = []
    pos, line, size = 0, 1, len(text)
    while pos < size:
        char, start = text[pos], pos
        margin = text.rfind("\n", 0, pos) + 1
        command = (
            char == "\\" and not text[margin:pos].strip() if postgres else char == "." and pos == margin
        )  # sqlite3 reads a dot command only at the left margin
        replacement = None
        if command:
            end = text.find("\n", pos)
            pos = size if end < 0 else end
            commands.append((line, text[start + 1 : pos].strip()))
            replacement = ""
        elif text.startswith("--", pos):
            end = text.find("\n", pos)
            pos = size if end < 0 else end
            replacement = ""
        elif text.startswith("/*", pos):
            depth, pos = 1, pos + 2
            while pos < size and depth:
                if text.startswith("*/", pos):
                    depth, pos = depth - 1, pos + 2
                elif postgres and text.startswith("/*", pos):
                    depth, pos = depth + 1, pos + 2
                else:
                    pos += 1
            replacement = " "
        elif char in "'\"":
            escapes = postgres and char == "'" and re.search(r"(?:^|[^\w$])[Ee]$", text[max(0, pos - 2) : pos])
            pos += 1
            while pos < size:
                if escapes and text[pos] == "\\":
                    pos += 2
                elif text[pos] != char:
                    pos += 1
                elif text[pos + 1 : pos + 2] == char:
                    pos += 2
                else:
                    pos += 1
                    break
            if escapes:
                replacement = "''"
        elif postgres and char == "$" and (pos == 0 or not (text[pos - 1].isalnum() or text[pos - 1] == "_")):
            quote = _DOLLAR_QUOTE.match(text, pos)
            if quote:
                end = text.find(quote.group(), quote.end())
                bodies.append(text[quote.end() : size if end < 0 else end])
                pos = size if end < 0 else end + len(quote.group())
                replacement = f"'\0{len(bodies) - 1}'"
            else:
                pos += 1
        else:
            pos += 1
        chunk = text[start:pos]
        newlines = chunk.count("\n")
        out.append(chunk if replacement is None else replacement + "\n" * newlines)
        line += newlines
    return "".join(out), bodies, commands


def _pg_shapes(text: str, first: int, outer: frozenset[str]) -> list[_Shape]:
    sql, bodies, commands = _sql_script(text, postgres=True)
    sql = _PG_TRANSACTION.sub("     ", _PG_CAST.sub(lambda m: "\n" * m.group().count("\n"), sql))
    shapes: list[_Shape] = []
    for line, command in commands:
        words = command.split()
        if len(words) > 1 and words[0] in _PG_INCLUDES:
            key = _key("import", f"psql-{_PG_INCLUDES[words[0]]}", set())
            shapes.append(_Shape(key, "include", first + line))
    for tokens in _sql_statements(sql):
        words_ = [t.word for t in tokens]
        own = frozenset(_sql_context(tokens)) | (frozenset({"in-do"}) if words_[0] == "DO" else frozenset())
        if words_[:2] == ["CREATE", "EXTENSION"]:
            shapes.append(_Shape(_key("import", "extension", set()), "include", first + tokens[0].line))
            continue
        for i, word in enumerate(words_[:-2]):
            if word == "EXECUTE" and words_[i + 1] in ("FUNCTION", "PROCEDURE") and words_[0] == "CREATE":
                parts, _ = _sql_name(tokens, i + 2)
                if parts:
                    key = _key("call", f"execute-{words_[i + 1].lower()}", _sql_features(parts, set(own)))
                    shapes.append(_Shape(key, "plain-call", first + tokens[i].line))
        performed = {t.line for i, t in enumerate(tokens[1:]) if tokens[i].word == "PERFORM"}
        for shape in _sql_shapes_of(tokens, outer | own, _PG_BUILTIN, _PG_HEADS, frozenset({"PG_CATALOG"})):
            if shape.key.startswith("import:"):
                continue  # `CONNECT TO` is Db2's, PostgreSQL has no such statement
            if shape.key.startswith("call:function") and shape.line in performed:
                shape = shape._replace(key=shape.key.replace("call:function", "call:perform", 1))
            shapes.append(shape._replace(line=first + shape.line))
        if own:  # only a routine's or a DO block's body is code; any other dollar quote is a string
            for token in tokens:
                if token.kind == "str" and token.text.startswith("'\0"):
                    shapes += _pg_shapes(bodies[int(token.text[2:-1])], first + token.line - 1, outer | own)
    return shapes


def postgresql_shapes(source: bytes) -> list[_Shape]:
    """PostgreSQL scripts: `CALL`, functions in expressions and PL/pgSQL bodies, trigger `EXECUTE FUNCTION`,
    `CREATE EXTENSION` and psql's `\\i` family. A body written as a plain `'..'` string is not read."""
    return sorted(_pg_shapes(source.decode("utf-8", "replace"), 0, frozenset()), key=lambda s: s.line)


def sqlite_shapes(source: bytes) -> list[_Shape]:
    """SQLite scripts load files; they hold no call: SQLite has no stored routine, and `calls_out` is declared blind."""
    sql, _, commands = _sql_script(source.decode("utf-8", "replace"), postgres=False)
    shapes: list[_Shape] = []
    for line, command in commands:
        words = command.split()
        if len(words) > 1 and words[0] in _SQLITE_DOT:
            shapes.append(_Shape(_key("import", f"dot-{words[0]}", set()), "include", line))
    for tokens in _sql_statements(sql):
        for i, token in enumerate(tokens[:-1]):
            following = tokens[i + 1]
            if token.word == "ATTACH":
                at = i + 2 if following.word == "DATABASE" else i + 1
                if at < len(tokens) and tokens[at].text.strip("'\"").lower() not in ("", ":memory:"):
                    features = {"database"} if at == i + 2 else set()
                    shapes.append(_Shape(_key("import", "attach", features), "include", token.line))
            elif token.word == "LOAD_EXTENSION" and following.text == "(":
                if i + 2 < len(tokens) and tokens[i + 2].kind in ("str", "delim"):
                    shapes.append(_Shape(_key("import", "load-extension", set()), "include", token.line))
    return sorted(shapes, key=lambda s: s.line)
