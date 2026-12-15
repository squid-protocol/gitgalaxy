# ==============================================================================
# GitGalaxy Core: field-level data movement -- MOVE / COMPUTE / STRING ... (#3452)
#
# PURPOSE:
# The channels before this one say which records a program exchanges with a
# screen, a COMMAREA, a file, a table or a queue. Nothing said how data moves
# between the ITEMS inside a program, so a screen field could not be followed
# through working storage into the COMMAREA or a DB column. One row per
# source -> target pair of every data-moving statement:
#
#   (PL/I's assignment statement fills the same rows, verb ASSIGN: core/pli_data_moves.py, #3491)
#   verb        MOVE | COMPUTE | ADD | SUBTRACT | MULTIPLY | DIVIDE | STRING |
#               UNSTRING | INITIALIZE, and (#3492) the file-I/O verbs READ /
#               RETURN (INTO) | WRITE / REWRITE / RELEASE (FROM) | ACCEPT
#   source      the sending operand as written: a data name with its qualifiers
#               (`A OF B`), a literal, a figurative constant, `FUNCTION NAME`,
#               `LENGTH OF X` / `ADDRESS OF X`; None for INITIALIZE
#   source_kind item | literal | figurative | function | length | address |
#               cics_constant (#3495 zECS pin: `DFHVALUE(IMMEDIATE)` / `DFHRESP(NORMAL)`,
#               a CICS translator constant -- kept whole, it is no data item) |
#               file (READ / RETURN: the FILE name, whose FD record is the source)
#               | special (ACCEPT: `DATE YYYYMMDD`, `TIME`, `SYSIN` when no FROM)
#   target      the receiving data name with its qualifiers
#   corresponding  MOVE CORRESPONDING (group to group, by matching names)
#   source_refmod / target_refmod  the operand carries a reference modification
#               (`X(1:5)`); a subscript (`X(I)`) is dropped and is not a source
#   source_refmod_text / target_refmod_text  that reference modification as
#               written, `start:length` whitespace-collapsed (#3655:
#               `LENGTH OF CARDDEMO-COMMAREA + 1:LENGTH OF WS-THIS-PROGCOMMAREA`
#               is how a CICS program unpacks its COMMAREA); None without one
#
# Per verb: MOVE a TO t...; COMPUTE t... = expr (every data name in expr);
# ADD / SUBTRACT a... TO|FROM t... (a -> t), or with GIVING g... (a and the
# TO / FROM operands -> g); MULTIPLY a BY b (a -> b) / GIVING; DIVIDE a INTO|BY
# b (a -> b) / GIVING, REMAINDER r; STRING s... DELIMITED BY d INTO t (the
# delimiters and the POINTER are control, not data); UNSTRING s DELIMITED BY d
# INTO t... (DELIMITER IN / COUNT IN / POINTER / TALLYING are control);
# INITIALIZE t....; READ / RETURN f INTO t (f's record -> t); WRITE / REWRITE /
# RELEASE r FROM s (s -> r); ACCEPT t [FROM x] (x -> t).
#
# SCOPE AND NON-SCOPE:
#   - Extraction only, per file, operands as written. Resolving a name to its
#     storage (record, offset, width) -- which is what makes group moves,
#     REDEFINES overlays and qualification meaningful -- and following the flow
#     across programs and to the channel endpoints is the reader's
#     (GalaxyIR.data_flows / field_lineage).
#   - Procedure code only: from PROCEDURE DIVISION, or the whole member for a
#     copybook of procedure statements. EXEC ... END-EXEC blocks are skipped
#     (their host variables and INTO / FROM areas are the SQL / CICS / DL/I
#     channels' endpoints, #3452). SET is not a row; a READ without INTO or a
#     WRITE without FROM moves no program data (the FD record is the buffer).
#   - Sequence fields, comment and debugging lines are blanked first. Bounded per
#     statement. Pseudo-text awaiting COPY REPLACING (`(TAG)-NAME`) is not an
#     operand. record_data keeps the copybook's own names and each COPY's
#     REPLACING operands (`copy_replacing`, #4265); GalaxyIR.record_layout
#     applies them, but the data-flow reader does not yet resolve an operand
#     only a REPLACING produces to its copied entry.
# ==============================================================================
import bisect
import re
from typing import Any

from gitgalaxy.core.cobol_preprocessor import free_code, join_continuation, open_literal
from gitgalaxy.core.cobol_source_format import FIXED, line_formats
from gitgalaxy.core.db2_declare_table import _blank_sequence_fields
from gitgalaxy.core.special_names import special_names
from gitgalaxy.standards.language_standards.identifiers import NATIONAL, WIDE_DIGITS, WIDE_HYPHENS

# A doubled quote inside a literal is one quote character (`'it''s'`, `"say ""hi"""`), not the end of it.
_LIT_PREFIX = r"(?:[NGB]X|[XNGZB])?"  # hexadecimal, national, DBCS, boolean and Z prefixes
_LITERAL = _LIT_PREFIX + r"'(?:[^'\n]|''){0,320}'?|" + _LIT_PREFIX + r"\"(?:[^\"\n]|\"\"){0,320}\"?"
_NUMBER = r"[+-]?[0-9]*\.[0-9]+|[+-]?[0-9]+"
# #4353: a COBOL word takes the record reader's national, CJK and full-width characters (#3955 /
# #3991): `MOVE '000001' TO 社員コード` drew no row and `X項目` was cut to `X`.
_NAME_START = "A-Z" + NATIONAL + WIDE_DIGITS + "0-9"
_NAME_CHAR = _NAME_START + WIDE_HYPHENS + "-"
_WORD = rf"[{_NAME_START}][{_NAME_CHAR}]{{0,62}}"
_HAS_LETTER = re.compile(f"[A-Z{NATIONAL}]", re.I)  # a name has a letter (national ones too, #4353)
_NUMBER_TOKEN = rf"(?:{_NUMBER})(?![{_NAME_CHAR}])"  # a number, not the head of a name (1ST-X)
_OPERATOR = r"\*\*|[()=:+*/,.<>-]"
_TOKEN = re.compile("|".join((_LITERAL, _NUMBER_TOKEN, _WORD, _OPERATOR)), re.I)
# #4355: under DECIMAL-POINT IS COMMA, `0,5` is one numeric literal (a separator comma is followed by
# a space). The tokenizer split it into `0` `,` `5`, and `MOVE 0,5 TO T-WERT` drew no row.
_NUMBER_COMMA = r"[+-]?[0-9]*,[0-9]+|" + _NUMBER
_TOKEN_COMMA = re.compile("|".join((_LITERAL, rf"(?:{_NUMBER_COMMA})(?![{_NAME_CHAR}])", _WORD, _OPERATOR)), re.I)
_STATEMENT_TOKENS = 600
_VERBS = frozenset(
    {
        "ACCEPT", "ADD", "ALTER", "CALL", "CANCEL", "CLOSE", "COMPUTE", "CONTINUE", "DELETE", "DISPLAY",
        "DIVIDE", "ELSE", "END-ADD", "END-COMPUTE", "END-DIVIDE", "END-EVALUATE", "END-IF", "END-MULTIPLY",
        "END-PERFORM", "END-READ", "END-SEARCH", "END-STRING", "END-SUBTRACT", "END-UNSTRING", "EVALUATE",
        "EXEC", "EXIT", "GO", "GOBACK", "IF", "INITIALIZE", "INSPECT", "MERGE", "MOVE", "MULTIPLY", "OPEN",
        "PERFORM", "READ", "RELEASE", "RETURN", "REWRITE", "SEARCH", "SET", "SORT", "START", "STOP", "STRING",
        "SUBTRACT", "UNSTRING", "WHEN", "WRITE", "COPY", "OTHERWISE", "THEN", "NEXT",
    }
)  # fmt: skip
# The COBOL explicit scope terminators: a data name may itself start with END-
# (GENAPP's END-POLICY-POS), so only these words end a statement.
_END_WORDS = frozenset(
    "END-" + w
    for w in ("ACCEPT", "ADD", "CALL", "COMPUTE", "DELETE", "DISPLAY", "DIVIDE", "EVALUATE", "EXEC", "IF",
              "INVOKE", "JSON", "MULTIPLY", "PERFORM", "READ", "RECEIVE", "RETURN", "REWRITE", "SEARCH", "START",
              "STRING", "SUBTRACT", "UNSTRING", "WRITE", "XML")
)  # fmt: skip
_DATA_VERBS = ("MOVE", "COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "STRING", "UNSTRING", "INITIALIZE",
               "READ", "RETURN", "WRITE", "REWRITE", "RELEASE", "ACCEPT")  # fmt: skip
# #3492: the file-I/O verbs above move a whole record, as a MOVE does.
IO_VERBS = frozenset({"READ", "RETURN", "WRITE", "REWRITE", "RELEASE", "ACCEPT"})
_READ_PHRASE = frozenset({"NEXT", "PREVIOUS", "RECORD", "KEY", "IS", "WITH", "NO", "LOCK", "IGNORE"})
# #4403: statement keywords that are not standard COBOL (IDMS DML, vendor/preprocessor verbs). A
# statement ends at an unrecognized next word only when it is known, so a receiver list stops here
# instead of reading `OBTAIN CALC LOAN` as three receivers. Extensible: add a word here. Hyphenated
# names (OBTAIN-FLAG) are other tokens and unaffected; the word only ends a list that already has an
# operand, so a first operand named like a verb still resolves. COBOL/SQL-meaning words stay out:
# ACCEPT / RETURN / READ / WRITE are in _VERBS already, EXEC SQL is skipped as a block.
EXTENSION_STATEMENT_WORDS = frozenset(
    {
        # IDMS/DML
        "OBTAIN", "FIND", "GET", "STORE", "MODIFY", "ERASE", "CONNECT", "DISCONNECT", "BIND", "READY",
        "FINISH", "COMMIT", "ROLLBACK", "KEEP", "ATTACH",
        # other vendor extensions (Micro Focus EXHIBIT, Unisys/IBM TRANSFORM)
        "EXHIBIT", "TRANSFORM",
    }
)  # fmt: skip
_STOPS = frozenset({"ON", "NOT", "SIZE", "OVERFLOW", "EXCEPTION", "INVALID", "AT"})
_FIGURATIVE = frozenset(
    {
        "SPACE", "SPACES", "ZERO", "ZEROS", "ZEROES", "HIGH-VALUE", "HIGH-VALUES", "LOW-VALUE", "LOW-VALUES",
        "QUOTE", "QUOTES", "NULL", "NULLS",
    }
)  # fmt: skip
# Words inside a COMPUTE / arithmetic operand list that are not data names.
_NOISE = frozenset({"ROUNDED", "MODE", "IS", "BY", "OF", "IN", "AND", "OR", "TO", "FROM", "GIVING", "INTO"})


def _procedure_text(code_stream: str) -> str:
    """Sequence fields blanked, comment lines blanked, and everything before the
    PROCEDURE DIVISION header blanked (offsets and line numbers unchanged)."""
    text = _blank_sequence_fields(code_stream, "cobol")
    lines = text.split("\n")
    formats = line_formats(code_stream)
    last = -1  # the line a continuation joins onto: the last one that holds text
    joined = False  # whether it already took a continuation (its text is then past column 72, kept whole)
    for i, line in enumerate(lines):
        if len(line) > 6 and line[6] in "*/Dd":  # comment, page eject, debugging line
            lines[i] = ""
        elif last >= 0 and formats[i] == FIXED and len(line) > 6 and line[6] == "-":
            # #5648: a continuation line (`-` in column 7) is the end of the line before: its open literal resumes
            # after the first quote, any other text follows after a space. The joined text sits on the first
            # line; this one is left empty so every later line keeps its number.
            prev = lines[last][7:] if joined else lines[last][7:72]
            lines[last] = lines[last][:7] + join_continuation(prev, line, open_literal(prev))
            lines[i], joined = "", True
        else:
            lines[i] = free_code(line)  # #5648: a literal that holds `*>` is not a comment
            if lines[i].strip():
                last, joined = i, False
    text = "\n".join(lines)
    m = re.search(r"(?<![A-Z0-9-])PROCEDURE[ \t\n]{1,200}DIVISION(?![A-Z0-9-])", text, re.I)
    if m:
        text = re.sub(r"[^\n]", " ", text[: m.end()]) + text[m.end() :]
    return text


_LITERAL_HEAD = re.compile(_LIT_PREFIX + "['\"]", re.I)


def _is_literal(raw: str) -> bool:
    """A quoted literal, or one with a hexadecimal / national / DBCS / boolean prefix (`X'00'`, `NX'00'`)."""
    return _LITERAL_HEAD.match(raw) is not None


class _Stream:
    def __init__(self, toks: list[tuple[str, int]], start: int, end: int, number: str = _NUMBER):
        self.toks, self.i, self.end, self.number = toks, start, end, number

    def peek(self, k: int = 0) -> str:
        j = self.i + k
        return self.toks[j][0].upper() if j < self.end else ""

    def done(self) -> bool:
        t = self.peek()
        return self.i >= self.end or t == "." or t in _VERBS or t in _END_WORDS

    def operand(self) -> tuple[str, str, Any] | None:
        """(text, kind, refmod) of the operand at the cursor, advancing past it, or
        None (cursor unmoved) when the cursor is not at an operand. `refmod` is the
        reference modification as written (`1:5`) -- truthy -- or False."""
        t = self.peek()
        if not t or t == "." or t in _VERBS or t in _STOPS or t in _END_WORDS:
            return None
        raw = self.toks[self.i][0]
        if _is_literal(raw):
            self.i += 1
            return raw, "literal", False
        if re.fullmatch(self.number, raw):
            self.i += 1
            return raw, "literal", False
        # `ALL 'x'`, `ALL X'00'` (#4205: a hexadecimal literal, IBM DBB EPSCSMRD) or `ALL SPACES`.
        if t == "ALL" and self.peek(1) and (_is_literal(self.peek(1)) or self.peek(1) in _FIGURATIVE):
            self.i += 2
            return f"ALL {self.toks[self.i - 1][0]}", "figurative", False
        if t in _FIGURATIVE:
            self.i += 1
            return t, "figurative", False
        if t in ("LENGTH", "ADDRESS") and self.peek(1) == "OF":
            self.i += 2
            inner = self.operand()
            return (f"{t} OF {inner[0]}" if inner else t), t.lower(), False
        if t == "FUNCTION":
            # `FUNCTION CURRENT-DATE(1:4)` reference-modifies the result; an argument list
            # holds no top-level colon, so `NUMVAL(WS-X(1:3))` is none (census #3649).
            name = self.peek(1)
            self.i += 2
            fn_refmod: Any = False
            while self.peek() == "(":
                start = self.i
                if self._skip_parens():
                    fn_refmod = " ".join(tok[0] for tok in self.toks[start + 1 : self.i - 1]).upper()
                    fn_refmod = re.sub(r"(?<!\s)\s*+:\s*|(?<=\s):\s*", ":", fn_refmod)
            return f"FUNCTION {name}", "function", fn_refmod
        if t in ("DFHVALUE", "DFHRESP") and self.peek(1) == "(":
            # A CICS translator constant, not a subscripted data item: `MOVE
            # DFHVALUE(IMMEDIATE) TO SEND-ACTION` flows no field into SEND-ACTION.
            self.i += 1
            start = self.i
            self._skip_parens()
            arg = "".join(tok[0] for tok in self.toks[start + 1 : self.i - 1]).upper()
            return f"{t}({arg})", "cics_constant", False
        if not re.fullmatch(_WORD, raw, re.I) or not _HAS_LETTER.search(t):
            return None
        name = t
        self.i += 1
        while self.peek() in ("OF", "IN") and re.fullmatch(_WORD, self.peek(1), re.I):
            name += f" OF {self.peek(1)}"
            self.i += 2
        refmod: Any = False
        while self.peek() == "(":
            start = self.i
            if self._skip_parens():
                refmod = " ".join(tok[0] for tok in self.toks[start + 1 : self.i - 1]).upper()
                refmod = re.sub(r"(?<!\s)\s*+:\s*|(?<=\s):\s*", ":", refmod)
        return name, "item", refmod

    def _skip_parens(self) -> bool:
        """Skip one balanced ( ... ) group; True when it is a reference modifier."""
        if self.peek() != "(":
            return False
        depth, colon = 0, False
        while self.i < self.end:
            t = self.peek()
            if t == "(":
                depth += 1
            elif t == ")":
                depth -= 1
                if depth == 0:
                    self.i += 1
                    break
            elif t == ":" and depth == 1:
                colon = True
            self.i += 1
        return colon

    def skip_separators(self) -> None:
        """Skip separator commas between an operand and the keyword that follows it."""
        while self.peek() == ",":
            self.i += 1

    def operands(self, stop: frozenset) -> list[tuple[str, str, bool]]:
        out: list[tuple[str, str, Any]] = []
        while not self.done() and self.peek() not in stop:
            if self.peek() in (",", "ROUNDED"):
                self.i += 1
                continue
            if out and self.peek() in EXTENSION_STATEMENT_WORDS:
                break
            op = self.operand()
            if op is None:
                break
            out.append(op)
        return out

    def expression_items(self) -> list[tuple[str, str, bool]]:
        """Every data name of an arithmetic expression (FUNCTION names skipped,
        a function's arguments kept), up to the statement's end."""
        out = []
        while not self.done() and self.peek() not in _STOPS and self.peek() != "END-COMPUTE":
            t = self.peek()
            if t == "FUNCTION":
                self.i += 2
                continue
            if t in _NOISE or not _HAS_LETTER.search(t) or t in _FIGURATIVE:
                self.i += 1
                continue
            op = self.operand()
            if op is None:
                self.i += 1
                continue
            if op[1] == "item":
                out.append(op)
        return out


def _rows_of(verb: str, s: _Stream) -> list[tuple[tuple | None, tuple, bool]]:
    """(source operand or None, target operand, corresponding) pairs of one statement."""
    pairs: list[tuple[tuple | None, tuple, bool]] = []
    if verb == "MOVE":
        corr = s.peek() in ("CORR", "CORRESPONDING")
        if corr:
            s.i += 1
        src = s.operand()
        s.skip_separators()  # `MOVE A, TO B` (#8163: example-health-apis HCIMDB01)
        if src is None or s.peek() != "TO":
            return []
        s.i += 1
        pairs = [(src, t, corr) for t in s.operands(frozenset())]
    elif verb == "COMPUTE":
        targets = s.operands(frozenset({"=", "EQUAL"}))
        if s.peek() not in ("=", "EQUAL"):
            return []
        s.i += 1
        sources = s.expression_items()
        pairs = [(a, t, False) for t in targets for a in sources]
    elif verb in ("ADD", "SUBTRACT", "MULTIPLY", "DIVIDE"):
        if s.peek() in ("CORR", "CORRESPONDING"):
            return []
        first = s.operands(frozenset({"TO", "FROM", "BY", "INTO", "GIVING"}))
        joiner = s.peek()
        s.i += 1 if joiner in ("TO", "FROM", "BY", "INTO", "GIVING") else 0
        second = s.operands(frozenset({"GIVING", "REMAINDER"})) if joiner != "GIVING" else []
        giving = []
        if joiner == "GIVING":
            giving = s.operands(frozenset({"REMAINDER"}))
        elif s.peek() == "GIVING":
            s.i += 1
            giving = s.operands(frozenset({"REMAINDER"}))
        remainder = []
        if s.peek() == "REMAINDER":
            s.i += 1
            remainder = s.operands(frozenset())
        if giving:
            sources = first + second
            pairs = [(a, t, False) for t in giving + remainder for a in sources]
        else:
            pairs = [(a, t, False) for t in second for a in first]
    elif verb == "STRING":
        pieces: list = []
        while not s.done() and s.peek() != "INTO":
            if s.peek() == "DELIMITED":
                s.i += 1
                if s.peek() == "BY":
                    s.i += 1
                if s.peek() == "SIZE":
                    s.i += 1
                else:
                    s.operand()
                continue
            if s.peek() == ",":
                s.i += 1
                continue
            op = s.operand()
            if op is None:
                break
            pieces.append(op)
        if s.peek() != "INTO":
            return []
        s.i += 1
        target = s.operand()
        pairs = [(a, target, False) for a in pieces] if target else []
    elif verb == "UNSTRING":
        src = s.operand()
        if src is None:
            return []
        while not s.done() and s.peek() != "INTO":
            s.i += 1
        if s.peek() != "INTO":
            return []
        s.i += 1
        while not s.done() and s.peek() not in ("WITH", "POINTER", "TALLYING") and s.peek() not in _STOPS:
            if s.peek() in ("DELIMITER", "COUNT"):
                s.i += 1
                if s.peek() == "IN":
                    s.i += 1
                s.operand()
                continue
            if s.peek() == ",":
                s.i += 1
                continue
            op = s.operand()
            if op is None:
                break
            pairs.append((src, op, False))
    elif verb == "INITIALIZE":
        stop = frozenset({"REPLACING", "WITH", "ALL", "TO", "DEFAULT", "FILLER"})
        pairs = [(None, t, False) for t in s.operands(stop)]
    elif verb in ("READ", "RETURN"):
        # READ file [NEXT | PREVIOUS] [RECORD] [INTO x] ...: the file's record -> x.
        f = s.operand()
        # NEXT / PREVIOUS / RECORD / KEY IS / WITH LOCK are READ's own phrases here.
        while s.peek() in _READ_PHRASE or (not s.done() and s.peek() not in _STOPS and s.peek() != "INTO"):
            s.i += 1
        if f is None or s.peek() != "INTO":
            return []
        s.i += 1
        t = s.operand()
        pairs = [((f[0], "file", False), t, False)] if t else []
    elif verb in ("WRITE", "REWRITE", "RELEASE"):
        # WRITE record [FROM x] ...: x -> the record.
        rec = s.operand()
        s.skip_separators()
        if rec is None or s.peek() != "FROM":
            return []
        s.i += 1
        src = s.operand()
        pairs = [(src, rec, False)] if src else []
    elif verb == "ACCEPT":
        # ACCEPT x [FROM DATE [YYYYMMDD] | DAY | TIME | ...]: a runtime-supplied value -> x.
        t = s.operand()
        s.skip_separators()
        words = ["SYSIN"]
        if t is not None and s.peek() == "FROM":
            s.i += 1
            words = []
            while not s.done() and len(words) < 2 and re.fullmatch(_WORD, s.peek() or "-", re.I):
                words.append(s.peek())
                s.i += 1
        pairs = [((" ".join(words) or "SYSIN", "special", False), t, False)] if t else []
    return [p for p in pairs if p[1][1] == "item"]


def data_moves(code_stream: str) -> list[dict[str, Any]]:
    """Every source -> target pair of the data-moving statements of one COBOL file."""
    if not code_stream or not any(v in code_stream.upper() for v in _DATA_VERBS):
        return []
    text = _procedure_text(code_stream)
    newlines = [i for i, ch in enumerate(text) if ch == "\n"]
    comma = any(sn["clause"] == "DECIMAL-POINT" for sn in special_names(code_stream))  # #4355
    toks = [(m.group(0), m.start()) for m in (_TOKEN_COMMA if comma else _TOKEN).finditer(text)]
    rows: list[dict[str, Any]] = []
    i = 0
    while i < len(toks):
        word = toks[i][0].upper()
        if word == "EXEC":
            while i < len(toks) and toks[i][0].upper() != "END-EXEC":
                i += 1
            i += 1
            continue
        if word not in _DATA_VERBS:
            i += 1
            continue
        line = bisect.bisect_left(newlines, toks[i][1]) + 1
        s = _Stream(toks, i + 1, min(len(toks), i + 1 + _STATEMENT_TOKENS), _NUMBER_COMMA if comma else _NUMBER)
        for src, target, corr in _rows_of(word, s):
            rows.append(
                {
                    "verb": word,
                    "source": src[0] if src else None,
                    "source_kind": src[1] if src else None,
                    "target": target[0],
                    "corresponding": corr,
                    "source_refmod": bool(src and src[2]),
                    "target_refmod": bool(target[2]),
                    "source_refmod_text": src[2] if src and isinstance(src[2], str) else None,
                    "target_refmod_text": target[2] if isinstance(target[2], str) else None,
                    "line": line,
                }
            )
        i = max(s.i, i + 1)
    return rows


# ---- rounding (#3825) ------------------------------------------------------------------
# COBOL ROUNDED MODE -> java.math.RoundingMode, pinned by a GnuCOBOL probe on exact ties
# (tests/cobol_mainframe/test_rounding.py): 2.5 / -2.5 -> ROUNDED 3 / -3, NEAREST-EVEN 2 / -2,
# NEAREST-TOWARD-ZERO 2 / -2, TOWARD-GREATER 3 / -2, TOWARD-LESSER 2 / -3; no ROUNDED truncates.
# Plain ROUNDED is NEAREST-AWAY-FROM-ZERO (ISO 2014 8.4.2.5) -- Java's HALF_UP, not HALF_EVEN (banker's),
# and not Math.round (half toward +infinity: -2.5 -> -2).
ROUNDING_MODES = {
    None: "DOWN",  # no ROUNDED phrase: excess decimals are truncated
    "NEAREST-AWAY-FROM-ZERO": "HALF_UP",
    "AWAY-FROM-ZERO": "UP",
    "NEAREST-EVEN": "HALF_EVEN",
    "NEAREST-TOWARD-ZERO": "HALF_DOWN",
    "TOWARD-GREATER": "CEILING",
    "TOWARD-LESSER": "FLOOR",
    "TRUNCATION": "DOWN",
    "PROHIBITED": "UNNECESSARY",  # any rounding needed is an EC-SIZE-TRUNCATION condition
}
_ARITHMETIC = frozenset({"COMPUTE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE"})
_DEFAULT_MODE = re.compile(
    r"DEFAULT[ \t\n]{1,20}ROUNDED[ \t\n]{1,20}MODE[ \t\n]{1,20}(?:IS[ \t\n]{1,20})?([A-Z-]{5,30})", re.I
)


def rounding_facts(code_stream: str) -> list[dict[str, Any]]:
    """#3825: every arithmetic statement that rounds or guards its size: {verb, line, targets:
    [{target, mode, java}], size_error}. `mode` is the ROUNDED MODE as written, `NEAREST-AWAY-FROM-ZERO`
    for a plain ROUNDED (or the program's DEFAULT ROUNDED MODE), None for a truncating target; `java`
    is the RoundingMode that reproduces it. A statement with neither phrase truncates and is not listed."""
    if not code_stream or ("ROUNDED" not in code_stream.upper() and "SIZE" not in code_stream.upper()):
        return []
    default = _DEFAULT_MODE.search(code_stream)
    plain = (
        default.group(1).upper() if default and default.group(1).upper() in ROUNDING_MODES else "NEAREST-AWAY-FROM-ZERO"
    )
    text = _procedure_text(code_stream)
    newlines = [i for i, ch in enumerate(text) if ch == "\n"]
    toks = [(m.group(0), m.start()) for m in _TOKEN.finditer(text)]
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(toks):
        verb = toks[i][0].upper()
        if verb == "EXEC":
            while i < len(toks) and toks[i][0].upper() != "END-EXEC":
                i += 1
        if verb not in _ARITHMETIC:
            i += 1
            continue
        j, end = i + 1, min(len(toks), i + 1 + _STATEMENT_TOKENS)
        rounded: dict[str, str | None] = {}
        size_error, last_name = False, None
        while j < end:
            t = toks[j][0].upper()
            if t == "." or t in _END_WORDS or (t in _VERBS and t != verb):
                break
            if t == "ROUNDED" and last_name:
                mode = plain
                if j + 1 < end and toks[j + 1][0].upper() == "MODE":
                    k = j + 2 + (j + 2 < end and toks[j + 2][0].upper() == "IS")
                    mode = toks[k][0].upper() if k < end else plain
                    j = k
                rounded[last_name] = mode
            elif t == "SIZE" and j + 1 < end and toks[j + 1][0].upper() == "ERROR":
                size_error = True
                break  # what follows is the imperative statement run on SIZE ERROR
            elif re.fullmatch(_WORD, t, re.I) and _HAS_LETTER.search(t) and t not in _NOISE and t not in _STOPS:
                last_name = toks[j][0]
            j += 1
        if rounded or size_error:
            line = bisect.bisect_left(newlines, toks[i][1]) + 1
            targets = [{"target": n, "mode": m, "java": ROUNDING_MODES.get(m, "HALF_UP")} for n, m in rounded.items()]
            out.append({"verb": verb, "line": line, "targets": targets, "size_error": size_error})
        i = max(j, i + 1)
    return out
