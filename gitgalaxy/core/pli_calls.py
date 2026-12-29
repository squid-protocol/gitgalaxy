# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
# #3491: PL/I program call sites.
#
# Two readings join the COBOL call-site channel (`call_site_data`):
#   - `pli_cics_stream` closes every `EXEC CICS ... ;` with END-EXEC (inserted
#     before its `;`, so no line moves) -- the COBOL LINK / XCTL / RETURN|START|RUN
#     TRANSID reader then reads PL/I unchanged, operands resolving through the
#     DCL ... INIT values of `_pli_value_map`.
#   - `pli_external_calls`: `CALL name` / `CALL name(args)` whose name is NOT a
#     procedure or ENTRY label of the same file. A call to an internal procedure
#     is a function-level edge (`fcall_data`, via calls_out); only a call leaving
#     the compilation unit -- an external entry, another load module, PLITDLI --
#     is a program call site. PL/I names the entry itself, so its target is the
#     name as written (form `literal`, like COBOL's `CALL 'X'`).
# Names are PL/I identifiers: letters (national letters included -- navikt/DSF's
# `ÅPNE_DATABASE`, #3520), digits, `_ @ # $`, case-insensitive (upper-cased).
# ==============================================================================
import bisect
import re
from collections.abc import Callable
from typing import Any

_ID = r"[\w@#$]"
_EXEC_ANY = re.compile(r"(?<![\w@#$])EXEC[ \t\r\n]+[A-Z]+(?![\w@#$])", re.I)
_EXEC_CICS = re.compile(r"(?<![\w@#$])EXEC[ \t\r\n]+CICS(?![\w@#$])", re.I)
# `label:` then PROC / PROCEDURE / ENTRY, with further labels, blanks, line breaks
# and 8-digit sequence fields (columns 73-80) allowed between.
_LABELLED_UNIT = re.compile(
    r"(?<![\w@#$%])(" + _ID + r"{1,64})[ \t]*:(?:[\s0-9]{0,200}?" + _ID + r"{1,64}[ \t]*:)*"
    r"[\s0-9]{0,200}?(?:PROC(?:EDURE)?|ENTRY)(?![\w@#$])",
    re.I,
)
# The name may sit on the next line, past the 8-digit sequence field (columns
# 73-80) that ends the CALL's own line; an identifier never starts with a digit.
_CALL = re.compile(r"(?<![\w@#$%.])CALL(?:[ \t]*[0-9]{8})?[ \t\r\n]+((?![0-9])" + _ID + r"{1,64})(?![\w@#$])", re.I)
# CALL-PLI-015: `FETCH SUB TITLE('REALMOD');` overrides the load module name.
_FETCH_TITLE = re.compile(
    r"(?<![\w@#$%.])FETCH[ \t\r\n]+((?![0-9])"
    + _ID
    + r"{1,64})[ \t\r\n]+TITLE[ \t]*\([ \t]*['\"]([^'\"\n]{1,64})['\"][ \t]*\)",
    re.I,
)
# CALL-PLI-016: `DCL ALIAS EXTERNAL('SUB') ENTRY;` renames the external entry point.
_DCL_EXTERNAL = re.compile(
    r"(?<![\w@#$%.])(?:DCL|DECLARE)[ \t\r\n]+((?![0-9])" + _ID + r"{1,64})\b[^;]{0,200}?"
    r"\bEXT(?:ERNAL)?[ \t]*\([ \t]*['\"]([^'\"\n]{1,64})['\"][ \t]*\)",
    re.I,
)
_DCL = re.compile(r"(?<![\w@#$%.])(?:DCL|DECLARE)(?![\w@#$])([^;]{0,20000})", re.I)
_LITERAL = re.compile(r"'[^'\n]*'")
_DCL_NAME = re.compile(r"\A\s*(?:[0-9]+\s+)?((?![0-9])" + _ID + r"{1,64})")
_NAME_PAREN = re.compile(r"(?<![\w@#$%.])((?![0-9])" + _ID + r"{1,64})[ \t]*\(")
PLI_REFERENCES = "@ref"  # the `calls_out_receiver_types` key of a unit's unproven `name(..)` references
_BLOCK_LIMIT = 2000  # characters one EXEC CICS statement may run over


def _split_items(text: str) -> list[str]:
    """The comma-separated items of `text`, commas inside parentheses left alone."""
    items, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        depth += (ch == "(") - (ch == ")")
        if ch == "," and depth == 0:
            items.append(text[start:i])
            start = i + 1
    return [*items, text[start:]]


def _declare(items: list[str], shared: str, entries: set[str], data: set[str]) -> None:
    for item in items:
        level = re.match(r"\A\s*([0-9]+)\s+", item)
        body = item[level.end() :] if level else item.lstrip()
        if body.startswith("("):  # factored: `DCL (A, B) ENTRY`
            depth = 0
            for i, ch in enumerate(body):
                depth += (ch == "(") - (ch == ")")
                if depth == 0:
                    _declare(_split_items(body[1:i]), body[i + 1 :] + " " + shared, entries, data)
                    break
            continue
        m = _DCL_NAME.match(body)
        if not m:
            continue
        attributes = body[m.end() :] + " " + shared
        dimensioned = attributes.lstrip().startswith("(")
        flat, depth = [], 0
        for ch in attributes:
            depth += ch == "("
            flat.append(" " if depth else ch)
            depth -= ch == ")"
        words = set(re.findall(_ID + "+", "".join(flat).upper()))
        name = m.group(1).upper()
        if (
            words & {"ENTRY", "RETURNS"}
            and not dimensioned
            and "VARIABLE" not in words
            and (level is None or level.group(1) == "1")
        ):
            entries.add(name)
        elif not words & {"BUILTIN", "GENERIC"}:
            data.add(name)


def pli_declared(code: str) -> tuple[set[str], set[str]]:
    """(entry constants, data) this file declares, upper-cased. Each name of a DECLARE has its own attributes:
    `DCL TAB(10) FIXED, GETIT ENTRY` declares an array and an entry."""
    entries: set[str] = set()
    data: set[str] = set()
    for m in _DCL.finditer(_LITERAL.sub("''", code)):
        _declare(_split_items(m.group(1)), "", entries, data)
    return entries, data - entries


def pli_function_ref_callees(code: str, sats: list[Any]) -> None:
    """Add parenthesised function calls `name(...)` for internal PROCs and declared ENTRY names (CALL-PLI-007/008).

    A name this file declares as data is an array element. One it does not declare is an array of an included
    member, a built-in, or a function of another member of the same compilation: only the include graph tells, so
    the names are kept under `PLI_REFERENCES` and core/legacy_targets.py makes a call of the ones it proves.
    """
    clean = blank_sequence_fields(code)
    entries, data = pli_declared(clean)
    callable_names = internal_names(clean) | (entries - data)
    for sat in sats:
        start, end = sat.get("start_idx"), sat.get("end_idx")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        callees = sat.setdefault("calls_out_to", [])
        qualifiers = sat.setdefault("calls_out_qualifiers", {})
        seen = {c.upper() for c in callees}
        block = _DCL.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), clean[start:end])
        block = _LITERAL.sub(lambda m: " " * len(m.group(0)), block)
        unproven: dict[str, None] = {}
        for m in _NAME_PAREN.finditer(block):
            name = m.group(1)
            if name.upper() in seen or re.search(
                r"(?i)(?<![\w@#$])CALL\s+$", block[max(0, m.start() - 20) : m.start()]
            ):
                continue
            if name.upper() in callable_names:
                seen.add(name.upper())
                callees.append(name)
                qualifiers[name] = [""]
            elif name.upper() not in data:
                unproven[name.upper()] = None
        if unproven:
            sat.setdefault("calls_out_receiver_types", {})[PLI_REFERENCES] = " ".join(unproven)


def _statement_end(code: str, start: int) -> int:
    """Offset of the `;` ending the statement that starts at `start` (outside '...'),
    or -1 when none follows within _BLOCK_LIMIT."""
    quoted = False
    for i in range(start, min(len(code), start + _BLOCK_LIMIT)):
        ch = code[i]
        if ch == "'":
            quoted = not quoted
        elif ch == ";" and not quoted:
            return i
    return -1


# A columns 73-80 sequence field, recognised by SHAPE, not column: the code stream
# has comments removed (a leading `/*YS*/` shifts the rest of its line left), and a
# national letter took two bytes of an EBCDIC column. So: the last token of a line,
# after two or more blanks, of up to 6 letters then 2-8 digits (`00001740`, DSF's
# `R0015160`). A statement's own trailing number is preceded by one blank at most.
_SEQUENCE_FIELD = re.compile(r"(?m)(?<=[ \t]{2})([A-Z@#$]{0,6}[0-9]{2,8})[ \t]*(?=\r?$)", re.I)
# #3491 part 3: a field GLUED to the code before it -- code running to column 72, or
# a line shifted left by a national letter that took two bytes of the EBCDIC record
# (DSF `...;00000390`, `...(1,YRKE_IND - 1)00001640`, `...) THEN0000161`). Code never
# runs from `;` `,` `)` a quote or an operator straight into a 5-8 digit number at the
# end of a line, and a keyword never carries a digit tail.
_GLUE_PUNCT = r"(?:[;,)'!&*|=+\-<>^]|(?<=[A-Z_@#$])\.)"  # code that can never run into a number; a `.` only after a name letter (`A.` + `FNR`, not `3.` + digits)
_GLUE_KEYWORD = r"(?<![\w@#$])(?:THEN|ELSE|END|DO)"  # a keyword never carries a digit tail
# A qualified name's trailing `.` (`TILKN.00002950` then `FNR` on the next line, #9214). A `.` before a digit
# tail can also end a decimal literal (`12.00002950`), so a name character must come before it: the identifier
# starts with a letter or national character and is not itself the tail of a number or word.
_GLUE_QUALIFIER = r"(?<![\w@#$])[A-Z_@#$][\w@#$]*\."
_GLUED_SEQUENCE = re.compile(
    r"(?m)(" + _GLUE_PUNCT + "|" + _GLUE_KEYWORD + "|" + _GLUE_QUALIFIER + r")([0-9]{5,8})[ \t]*(?=\r?$)", re.I
)


def blank_sequence_fields(code_stream: str) -> str:
    """Columns 73-80 sequence fields replaced by blanks (offsets unchanged)."""
    code_stream = _SEQUENCE_FIELD.sub(lambda m: " " * len(m.group(0)), code_stream)
    return _GLUED_SEQUENCE.sub(lambda m: m.group(1) + " " * (len(m.group(0)) - len(m.group(1))), code_stream)


def pli_cics_stream(code_stream: str) -> str:
    """The code stream with ` END-EXEC` inserted before each EXEC CICS's `;`, and
    every columns 73-80 sequence field blanked -- navikt/DSF writes `EXEC CICS LINK
    PROGRAM` with its `('R0015501')` on the next line, and the sequence number that
    ends the first line sat between the keyword and its operand."""
    if "CICS" not in code_stream.upper():
        return code_stream
    code_stream = blank_sequence_fields(code_stream)
    out, pos = [], 0
    for m in _EXEC_CICS.finditer(code_stream):
        if m.start() < pos:
            continue  # inside the previous command
        end = _statement_end(code_stream, m.end())
        if end == -1:
            continue
        out.append(code_stream[pos:end])
        out.append(" END-EXEC")
        pos = end
    out.append(code_stream[pos:])
    return "".join(out)


def internal_names(code_stream: str) -> set[str]:
    """Every procedure / ENTRY label of the file, upper-cased."""
    return {m.group(1).upper() for m in _LABELLED_UNIT.finditer(code_stream)}


def pli_external_calls(code_stream: str, shielded: Callable[[int], bool] | None = None) -> list[dict[str, Any]]:
    """`CALL name` sites whose name is not defined in this file (see the header)."""
    if "CALL" not in code_stream.upper():
        return []
    code_stream = blank_sequence_fields(code_stream)  # DSF: `SKRIV_FEILLISTE:  R0015160` / `PROC;`
    local = internal_names(code_stream)
    aliases: dict[str, str] = {}
    for m in _DCL_EXTERNAL.finditer(code_stream):
        if shielded is None or not shielded(m.start()):
            aliases[m.group(1).upper()] = m.group(2).strip().upper()
    for m in _FETCH_TITLE.finditer(code_stream):
        if shielded is None or not shielded(m.start()):
            aliases[m.group(1).upper()] = m.group(2).strip().upper()
    newlines = [i for i, ch in enumerate(code_stream) if ch == "\n"]
    # #4304 (PL/I side): a CALL inside `EXEC SQL|CICS|DLI ... ;` belongs to that command -- `EXEC SQL CALL
    # MYSCHEMA.GETCUST (:A);` is a Db2 stored procedure, not an entry named after its schema.
    exec_spans: list[tuple[int, int]] = []
    for e in _EXEC_ANY.finditer(code_stream):
        if exec_spans and e.start() < exec_spans[-1][1]:
            continue
        end = _statement_end(code_stream, e.end())
        if end != -1 and not (shielded is not None and shielded(e.start())):
            exec_spans.append((e.start(), end))
    span_starts = [s for s, _ in exec_spans]
    rows = []
    for m in _CALL.finditer(code_stream):
        name = m.group(1).upper()
        i = bisect.bisect_right(span_starts, m.start()) - 1
        if i >= 0 and m.start() < exec_spans[i][1]:
            continue
        if name in local or (shielded is not None and shielded(m.start())):
            continue
        target = aliases.get(name, name)
        rows.append(
            {
                "verb": "CALL",
                "form": "literal",
                "operand": name,
                "target": target,
                "line": bisect.bisect_left(newlines, m.start()) + 1,
            }
        )
    return rows
