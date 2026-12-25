"""The must-not-change contract of a deterministic port (#10921, epic #10900).

An LLM cleanup of the det Java (#10920) may rewrite freely but must keep what the equivalence cases compare. This
module derives the part of that contract the translator and the COBOL source already state:

- ``entry_points``: the service's public method signatures (``runTask``, ``handleLink``, ``runBatch``, ...);
- ``records``: the LINKAGE records the idiomatic passes made (name, COBOL layout offsets and lengths);
- ``effects``: every external effect in the program as the translator expanded it (COPY and EXEC SQL INCLUDE members
  included), each with its line and, from a member, the member's file: EXEC CICS commands with their options, EXEC SQL
  statements with their host variables, EXEC DLI commands, CALL statements (literal or identifier target, each USING
  argument with its BY mode, RETURNING, the condition phrases; a data-name target also lists the names its VALUE and
  MOVE literals give it, which is never claimed complete; where the translator can tell every name the item holds
  when the CALL runs, ``targets`` lists them instead, ``det.dyncall``, schema 17; an EXEC CICS LINK / XCTL whose
  PROGRAM is a data item carries the same two keys, schema 18, as does a RETURN / START / RUN whose TRANSID is one;
  the ``targets`` of a table element are every name the constant table holds, its spare slots (no VALUE) holding
  none, schema 19), FILE-CONTROL files, DISPLAY (SYSOUT), ACCEPT (the item
  and its FROM source: SYSIN, the date, day or time, ...), CANCEL (one per program named) and each FUNCTION CURRENT-DATE
  (without FUNCTION where the REPOSITORY declares it intrinsic; a read of the run's clock); the file verbs (OPEN and CLOSE one per file, READ, WRITE, REWRITE, DELETE, START),
  SORT / MERGE and their RELEASE / RETURN (an in-memory table SORT is no effect), how the program ends (STOP RUN,
  GOBACK, EXIT PROGRAM; STOP literal as an operator message) and every statement that names RETURN-CODE. An Assembler
  source is read as written (its lowered lines do not number like the source), and no COBOL statement is read from it;
  its EXEC CICS / SQL / DLI statements (written with no END-EXEC) are, and its file macros OPEN and CLOSE (one effect per DCB), GET and
  PUT are read from it, each with the attributes and exits of its DCB and of the DCBE it names (DDNAME, DSORG, RECFM,
  LRECL, BLKSIZE, MACRF, EODAD, SYNAD, EXLST; schema 13). A file macro that takes its DCB from a register names it
  (``dcb``) when every path that reaches it loads the same one (schema 21). Its program ends are the branches to register 14, RETURN and
  DFHEIRET (one through register 14 is marked when the source also calls its own labels through it), and where it has
  one, every instruction that sets register 15 (the return code) is listed. The system-service macros (CALL, LINK, XCTL,
  LOAD, DELETE, ATTACH, WTO, WTOR, WTL, STIMER, STIMERM, TIME, ABEND, ENQ, DEQ, READ, WRITE) are listed with their
  operands as written and the program a program-management one names. COPY members and user macros found in the macro
  libraries given are put in place first: an effect from one is on the invoking line and names the member (``member``).
  A COPY member not found, an execute or list form (MF=), a macro that brings itself in and a macro whose effects hang
  on conditional assembly are kept whole as ``unparsed``. A user macro not found in the libraries is not reported
  (schema 12);
- ``quirks``: byte-exact behaviour the port reproduces on purpose, from a curated file, each with its COBOL line and a
  case that compares it. A quirk whose quoted line no longer matches the source is refused by name;
- ``rulings``: the owner rulings that apply to the program, from a register;
- ``host_variables``: the declaration of each SQL host variable, as the translator resolved it (``det.sql``);
- ``dtos``: the COMMAREA and facade DTOs the service names, with their nested parts, laid out as the translator reads
  them (IBM's offsets; ``det.cics``). A DTO the translator cannot lay out is listed with the reason;
- ``files``: every FILE-CONTROL file with all the 01 records of its FD / SD, field by field (``det.program``);
- ``entities``: the VSAM entities (and their composite keys) the service names, at the offsets the forge states;
- ``screens``: the BMS screen DTOs the service names, with each named field's place, length and attributes.
  An entity or screen line that cannot be read is listed with the reason, never dropped.

The output is deterministic: the same inputs give the same JSON text.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from gitgalaxy.core.cics_macro_level import ASSEMBLER_SUFFIXES
from gitgalaxy.core.cics_resources import _DATA_NAME, cobol_move_literals
from gitgalaxy.core.hlasm_statements import read_statements
from gitgalaxy.core.mainframe_boundary import _cobol_value_map
from gitgalaxy.core.source_text import read_source
from gitgalaxy.tools.cobol_to_java.det import companions as COMP
from gitgalaxy.tools.cobol_to_java.det.cics import Dto, Generated, parse_exec
from gitgalaxy.tools.cobol_to_java.det.stmt import _STATEMENT_WORDS, _sort_merge, _sort_placeholders

SCHEMA_VERSION = 21

# CICS options whose value the equivalence cases compare (what is sent, where, and under which condition code)
CICS_KEY_OPTIONS = ("PROGRAM", "TRANSID", "LENGTH", "COMMAREA", "FILE", "DATASET", "RIDFLD", "FROM", "INTO",
                    "QUEUE", "QNAME", "ITEM", "ABCODE", "CHANNEL", "CONTAINER", "MAP", "MAPSET", "RESP")  # fmt: skip

_EXEC = re.compile(r"\bEXEC\s+(CICS|SQL|DLI)\b((?:(?!\bEXEC\b).)*?)\bEND-EXEC\b", re.I | re.S)
_SELECT = re.compile(
    r"(?<![A-Z0-9-])SELECT\s+(?:OPTIONAL\s+)?([A-Z0-9-]+)\s+ASSIGN\s+(?:TO\s+)?(\S+?)\s*(?:\.|\s)", re.I
)
_ORG = re.compile(r"\bORGANIZATION\s+(?:IS\s+)?([A-Z-]+)", re.I)
_STATUS = re.compile(r"\bFILE\s+STATUS\s+(?:IS\s+)?([^.]*)", re.I)
# the words after FILE STATUS that start the next SELECT clause (a second status item is a data name)
_SELECT_CLAUSES = {"ACCESS", "ORGANIZATION", "RECORD", "ALTERNATE", "RESERVE", "LOCK", "SHARING", "PASSWORD",
                   "RELATIVE", "ASSIGN", "PADDING", "COLLATING", "FILE", "STATUS", "IS", "KEY"}  # fmt: skip
_DISPLAY = re.compile(r"(?<![A-Z0-9-])DISPLAY(?![A-Z0-9-])(.*)", re.I)
_LITERAL = re.compile("'[^'\\n]*'|\"[^\"\\n]*\"")
_HOST = re.compile(r":([A-Za-z][A-Za-z0-9-]*)")
# a DCLGEN table declaration: the precompiler reads it and nothing runs
_DECLARE_TABLE = re.compile(r"\ADECLARE\s+[A-Z0-9_#@$.-]+\s+TABLE\b", re.I)
# one token of the code: a literal (with its X / N / Z prefix; one left open runs to the end of its line, so a
# continued literal's words are not code), a parenthesis, the separator period, or a word. Commas and semicolons are
# skipped. The alternatives share no first character inside the repeat (ReDoS recheck).
_TOKEN = re.compile(r"""(?:NX|BX|[XNZGB])?(?:'[^'\n]*'?|"[^"\n]*"?)|[()]|\.(?!\S)|(?:[^\s'"(),;.]|\.(?=\S))+""", re.I)
# the words that end a CALL's argument list: the next statement, or a phrase of this one or of an enclosing one
_CALL_ENDS = _STATEMENT_WORDS | {".", "ON", "OVERFLOW", "EXCEPTION", "RETURNING", "GIVING", "THEN", "XML", "JSON",
                                 "ALLOCATE", "FREE", "INVOKE", "GENERATE", "INITIATE", "TERMINATE", "SERVICE"}  # fmt: skip
# a file verb's operands end as a CALL's arguments do, and at a condition phrase written without AT
_IO_ENDS = _CALL_ENDS | {"END", "END-OF-PAGE", "EOP"}
_FILE_VERBS = ("OPEN", "CLOSE", "READ", "WRITE", "REWRITE", "DELETE", "START", "RELEASE", "RETURN")
_OPEN_MODES = ("INPUT", "OUTPUT", "I-O", "EXTEND")
# OPEN / CLOSE options (reserved words, so never a file's name)
_FILE_OPTIONS = {"WITH", "NO", "REWIND", "LOCK", "REVERSED", "REEL", "UNIT", "FOR", "REMOVAL"}
_RELATION = {"=", ">", "<", ">=", "<=", "EQUAL", "GREATER", "LESS", "THAN", "OR", "TO", "NOT"}
# the words a statement that names RETURN-CODE starts at (the rest of _STATEMENT_WORDS only goes inside one)
_VERBS = _STATEMENT_WORDS - {"ELSE", "NOT", "AT", "INVALID", "NEXT"}
# the statements that take an exception or overflow phrase, and which (IBM's DISPLAY and ACCEPT take none)
_PHRASE_TAKERS = {"CALL": ("EXCEPTION", "OVERFLOW"), "INVOKE": ("EXCEPTION",), "XML": ("EXCEPTION",),
                  "JSON": ("EXCEPTION",), "STRING": ("OVERFLOW",), "UNSTRING": ("OVERFLOW",)}  # fmt: skip
_SCOPES = ("IF", "EVALUATE", "PERFORM", "SEARCH")  # statements whose END- closes every statement inside them


def _joined(bodies: list[str]) -> tuple[str, list[int]]:
    """Code lines (inline comments cut) as one text, with the offset of each line start."""
    out: list[str] = []
    starts: list[int] = []
    pos = 0
    for raw in bodies:
        body = raw.split("*>")[0]
        starts.append(pos)
        out.append(body)
        pos += len(body) + 1
    return "\n".join(out), starts


def _code_text(source: str) -> tuple[str, list[int]]:
    """Fixed-format source as one text of columns 8-72 (comment lines blank), with the offset of each line start, so a
    match position maps back to its source line."""
    return _joined(["" if raw[6:7] in ("*", "/") else raw[7:72] for raw in source.splitlines()])


def _line_of(starts: list[int], pos: int) -> int:
    lo, hi = 0, len(starts)
    while lo < hi - 1:
        mid = (lo + hi) // 2
        if starts[mid] <= pos:
            lo = mid
        else:
            hi = mid
    return lo + 1


def _cics_effect(line: int, body: str) -> dict[str, Any]:
    text = "EXEC CICS " + " ".join(body.split()) + " END-EXEC"
    try:
        words, opts = parse_exec(text)
    except Exception as e:  # an unreadable command is still an effect the cleanup must not lose
        return {"kind": "cics", "line": line, "verb": None, "unparsed": f"{type(e).__name__}", "text": text}
    return {
        "kind": "cics",
        "line": line,
        "verb": " ".join(words),
        "options": {k: opts[k] for k in sorted(opts)},
        "compared": [k for k in CICS_KEY_OPTIONS if k in opts],
    }


def _sql_effect(line: int, body: str) -> dict[str, Any]:
    stmt = " ".join(body.split())
    words = stmt.split()
    return {
        "kind": "sql",
        "line": line,
        "statement": words[0].upper() if words else "",
        "text": stmt,
        "host_variables": list(dict.fromkeys(_HOST.findall(stmt))),
    }


def _dli_effect(line: int, body: str) -> dict[str, Any]:
    stmt = " ".join(body.split())
    return {"kind": "dli", "line": line, "verb": stmt.split(" ", 1)[0].upper(), "text": stmt}


def _operand(words: list[str], upper: list[str], i: int) -> tuple[str, int]:
    """The CALL operand at token `i` (a literal, or a data name with its ADDRESS OF / LENGTH OF, OF / IN qualifiers,
    subscripts and reference modification) and the index after it."""
    out: list[str] = []
    while i + 1 < len(words) and (upper[i] in ("ADDRESS", "LENGTH", "FUNCTION")):
        step = 2 if upper[i + 1] == "OF" else 1
        out += upper[i : i + step]
        i += step
    if i >= len(words):
        return " ".join(out), i
    out.append(words[i])
    i += 1
    while i < len(words):
        if upper[i] in ("OF", "IN") and i + 1 < len(words):
            out += [upper[i], words[i + 1]]
            i += 2
        elif words[i] == "(":
            depth = 0
            start = i
            while i < len(words):
                depth += (words[i] == "(") - (words[i] == ")")
                i += 1
                if not depth:
                    break
            out[-1] += "(" + " ".join(words[start + 1 : i - 1]) + ")"
        else:
            break
    return " ".join(out), i


def _call_effect(line: int, words: list[str], upper: list[str], i: int) -> dict[str, Any]:
    """The CALL whose target is token `i`."""
    target, i = _operand(words, upper, i)
    effect: dict[str, Any] = {"kind": "call", "line": line}
    if target.endswith(("'", '"')):
        effect["program"] = target[target.index(target[-1]) + 1 : -1]
    else:
        effect["identifier"] = target
    using: list[dict[str, str]] = []
    returning = None
    if i < len(words) and upper[i] == "USING":
        i += 1
        mode = "REFERENCE"  # a BY phrase holds for the arguments after it
        while i < len(words) and upper[i] not in _CALL_ENDS and not upper[i].startswith("END-"):
            if upper[i] in ("BY", "REFERENCE", "CONTENT", "VALUE"):
                mode = mode if upper[i] == "BY" else upper[i]
                i += 1
                continue
            item, i = _operand(words, upper, i)
            using.append({"by": mode, "item": item})
    if i < len(words) and upper[i] in ("RETURNING", "GIVING"):
        returning, i = _operand(words, upper, i + 1)
    effect |= {"using": using, "returning": returning}
    if phrases := _call_conditions(upper, i):
        effect["conditions"] = phrases
    return effect


def _call_conditions(upper: list[str], i: int) -> list[str]:
    """The exception / overflow phrases of the CALL whose operands end at token `i`. A phrase belongs to the innermost
    statement still open in a phrase body that takes it, else to the CALL."""
    found: list[str] = []
    nested: list[str] = []
    body = False
    while i < len(upper) and upper[i] != ".":
        word = upper[i]
        j = i + (word == "NOT")
        j += upper[j : j + 1] == ["ON"]
        kind = upper[j] if j < len(upper) else ""
        if kind in ("EXCEPTION", "OVERFLOW"):
            if not any(kind in _PHRASE_TAKERS.get(verb, ()) for verb in nested):
                found.append(("NOT ON " if word == "NOT" else "ON ") + kind)
                body = True
            i = j + 1
            continue
        if word.startswith("END-"):
            verb = word[4:]
            if verb in nested:
                del nested[len(nested) - 1 - nested[::-1].index(verb) :]
            elif verb == "CALL" or verb in _SCOPES:
                break
        elif body and (word in _PHRASE_TAKERS or word in _SCOPES):
            nested.append(word)
        elif (word in ("ELSE", "THEN") and not nested) or (not body and word in _VERBS):
            break
        i += 1
    return found


def _accept_effect(line: int, words: list[str], upper: list[str], i: int) -> dict[str, Any]:
    """The ACCEPT whose receiving item is token `i`; ``from`` is None without a FROM phrase."""
    target, i = _operand(words, upper, i)
    source = None
    if i + 1 < len(words) and upper[i] == "FROM":
        source = upper[i + 1]
        if upper[i + 2 : i + 3] in (["YYYYMMDD"], ["YYYYDDD"]):
            source += " " + upper[i + 2]
    return {"kind": "accept", "line": line, "target": target, "from": source}


def _cancel_effects(line: int, words: list[str], upper: list[str], i: int) -> list[dict[str, Any]]:
    """One effect for each program the CANCEL whose first operand is token `i` names."""
    out: list[dict[str, Any]] = []
    while i < len(words) and upper[i] not in _CALL_ENDS and not upper[i].startswith("END-"):
        target, i = _operand(words, upper, i)
        if target.endswith(("'", '"')):
            out.append({"kind": "cancel", "line": line, "program": target[target.index(target[-1]) + 1 : -1]})
        else:
            out.append({"kind": "cancel", "line": line, "identifier": target})
    return out


def _ends(upper: list[str], i: int) -> bool:
    return i >= len(upper) or upper[i] in _IO_ENDS or upper[i].startswith("END-")


def _file_list(verb: str, line: int, words: list[str], upper: list[str], i: int) -> list[dict[str, Any]]:
    """One effect for each file the OPEN or CLOSE whose first word is token `i` names."""
    out: list[dict[str, Any]] = []
    mode = None
    while i < len(words) and (upper[i] in _OPEN_MODES or not _ends(upper, i)):
        if upper[i] in _OPEN_MODES:
            mode = upper[i]
        elif upper[i] not in _FILE_OPTIONS:
            entry = {"kind": verb.lower(), "line": line, "file": upper[i]}
            out.append({**entry, "mode": mode} if verb == "OPEN" else entry)
        i += 1
    return out


def _phrase_at(upper: list[str], i: int) -> tuple[str, int] | None:
    """The condition phrase whose first word is token `i` (as its canonical name) and the index after its words."""
    j = i + (upper[i] == "NOT")
    word = upper[j] if j < len(upper) else ""
    after = upper[j + 1] if j + 1 < len(upper) else ""
    name = {"INVALID": "INVALID KEY", "END": "AT END", "END-OF-PAGE": "AT END-OF-PAGE", "EOP": "AT END-OF-PAGE"}.get(
        word
    )
    if word == "AT" and after in ("END", "END-OF-PAGE", "EOP"):
        name, j = {"END": "AT END"}.get(after, "AT END-OF-PAGE"), j + 1
    elif name is None:
        return None
    j += 1
    if word == "INVALID" and j < len(upper) and upper[j] == "KEY":
        j += 1
    return ("NOT " if upper[i] == "NOT" else "") + name, j


def _conditions(verb: str, upper: list[str], i: int) -> list[str]:
    """The condition phrases of the file statement `verb` whose operands end at token `i`: the phrase headers at its
    own level, not those of a statement nested in a phrase body (a nested one takes the phrases that follow it)."""
    found: list[str] = []
    nested: list[str] = []  # the file verbs opened inside a phrase body and not yet closed
    body = False
    while i < len(upper) and upper[i] != ".":
        word = upper[i]
        header = _phrase_at(upper, i) if not nested else None
        if header:
            found.append(header[0])
            body, i = True, header[1]
            continue
        if word == f"END-{verb}" or (word.startswith("END-") and word[4:] in _FILE_VERBS and nested):
            if not nested:
                break
            nested.pop()
        elif word in _FILE_VERBS and body:
            nested.append(word)
        elif (word in ("ELSE", "THEN") and not nested) or (not body and word in _VERBS):
            break
        i += 1
    return found


def _file_effect(verb: str, line: int, words: list[str], upper: list[str], i: int) -> dict[str, Any]:
    """The READ / WRITE / REWRITE / DELETE / START / RELEASE / RETURN whose file or record is token `i`."""
    target, i = _operand(words, upper, i)
    record = verb in ("WRITE", "REWRITE", "RELEASE")
    effect: dict[str, Any] = {"kind": verb.lower(), "line": line, ("record" if record else "file"): target.upper()}
    # NEXT is READ's phrase here, not the start of NEXT SENTENCE
    while not _ends(upper, i) or (upper[i : i + 1] == ["NEXT"] and upper[i + 1 : i + 2] != ["SENTENCE"]):
        word = upper[i]
        if word in ("NEXT", "PREVIOUS"):
            effect["direction"] = word
        elif word in ("INTO", "FROM"):
            effect[word.lower()], i = _operand(words, upper, i + 1)
            continue
        elif word in ("BEFORE", "AFTER"):
            start = i
            while not _ends(upper, i):
                i += 1
            effect["advancing"] = " ".join(upper[start:i])
            continue
        elif word == "KEY":
            i += 1 + (upper[i + 1 : i + 2] == ["IS"])
            start = i
            while i < len(words) and upper[i] in _RELATION:
                i += 1
            if i > start:
                effect["relation"] = " ".join(upper[start:i])
            effect["key"], i = _operand(words, upper, i)
            continue
        i += 1
    # _ends stops at the first word of a condition phrase: the phrases run from there
    if phrases := _conditions(verb, upper, i):
        effect["conditions"] = phrases
    return effect


def _end_effect(line: int, words: list[str], upper: list[str], i: int) -> dict[str, Any] | None:
    """The program end at token `i` (GOBACK, STOP RUN, EXIT PROGRAM), a STOP literal's operator message, or None
    (a paragraph's or a PERFORM's EXIT)."""
    verb, after = upper[i], upper[i + 1] if i + 1 < len(upper) else ""
    if verb == "STOP" and after != "RUN":
        return {"kind": "operator", "line": line, "literal": words[i + 1] if after else ""}
    if verb == "EXIT" and after != "PROGRAM":
        return None
    effect: dict[str, Any] = {"kind": "end", "line": line, "verb": verb if verb == "GOBACK" else f"{verb} {after}"}
    i += 1 if verb == "GOBACK" else 2
    if i < len(words) and upper[i] in ("RETURNING", "GIVING"):
        effect["returning"], _ = _operand(words, upper, i + 1)
    return effect


def _implicit_end(upper: list[str], body: int, tokens: list[re.Match], starts: list[int], enders: list[int], tail: int):
    """The end of the PROCEDURE DIVISION as (line, offset, effect), or None when its last statement ends the program
    (GOBACK, STOP RUN, EXIT PROGRAM, or an EXEC CICS RETURN / XCTL / ABEND at `enders`) or the text has no
    PROCEDURE DIVISION. Control that reaches the last line falls
    off it, and the runtime ends the run there as a GOBACK does."""
    if upper[body : body + 2] != ["PROCEDURE", "DIVISION"]:
        return None
    last = len(upper) - 1
    while last > body + 1 and upper[last] == ".":
        last -= 1
    if last <= body + 1:
        return None
    first = last
    while first > body + 2 and upper[first] not in _VERBS and upper[first - 1] != ".":
        first -= 1
    end = upper[first : first + 2]
    if end[:1] == ["GOBACK"] or end in (["STOP", "RUN"], ["EXIT", "PROGRAM"]):
        return None
    if any(e >= tokens[last].end() for e in enders):
        return None
    at = max(tokens[last].start(), tail - 1)  # an EXEC block after the last word is the last statement
    return _line_of(starts, at), at, {"kind": "end", "line": _line_of(starts, at), "verb": "END OF PROCEDURE DIVISION",
                                     "implicit": True}  # fmt: skip


def _statement_span(upper: list[str], i: int, body: int) -> tuple[int, int]:
    """The first token of the statement that holds token `i` and the one after its last."""
    first = i
    while first > body and upper[first] not in _VERBS and upper[first - 1] != ".":
        first -= 1
    last = i + 1
    while last < len(upper):
        word = upper[last]
        phrase = word == "NOT" and upper[last + 1 : last + 2][:1] in (["AT"], ["INVALID"], ["ON"], ["END"])
        if word in _VERBS or word in (".", "ELSE", "THEN", "NEXT", "AT", "INVALID") or word.startswith("END-"):
            break
        if phrase:
            break
        last += 1
    return first, last


def _sort_effect(line: int, text: str) -> dict[str, Any] | None:
    """The SORT / MERGE statement `text`, read as the translator reads it; None for a SORT of a table in memory."""
    verb = text.split(None, 1)[0].upper()
    try:
        stmt = _sort_merge(text, line)
        why = stmt.data.get("why")
    except Exception as e:  # an unreadable statement is still an effect the cleanup must not lose
        why = type(e).__name__
    if why:
        return {"kind": verb.lower(), "line": line, "unparsed": why, "text": " ".join(text.split())}
    d = stmt.data
    if d["table"]:
        return None
    return {
        "kind": verb.lower(),
        "line": line,
        "file": d["file"],
        "keys": [{"key": " OF ".join([r.name, *r.qualifiers]), "ascending": asc} for r, asc in d["keys"]],
        "duplicates": d["duplicates"],
        "collating": d["collating"],
        "using": d["using"],
        "giving": d["giving"],
        "input_procedure": [p for p in d["input"] or () if p],
        "output_procedure": [p for p in d["output"] or () if p],
    }


def _sorts(rest: str, starts: list[int], at: int) -> list[tuple[int, int, dict[str, Any]]]:
    """Every SORT / MERGE of `rest` from offset `at`, as (line, offset, effect)."""
    texts: dict[int, str] = {}
    _sort_placeholders(rest[at:], texts)
    out = []
    for text in texts.values():
        at = rest.find(text, at)
        line = _line_of(starts, at)
        if effect := _sort_effect(line, text):
            out.append((line, at, effect))
        at += len(text)
    return out


def _intrinsic_clock(upper: list[str], body: int) -> bool:
    """Whether the REPOSITORY paragraph before `body` lets CURRENT-DATE be written without FUNCTION."""
    start = next((i for i in range(body) if upper[i] == "REPOSITORY"), body)
    clause: list[str] | None = None
    for word in upper[start:body]:
        if word in ("DIVISION", "SECTION"):
            break
        if word == "FUNCTION":
            clause = []
        elif word == "INTRINSIC" and clause is not None:
            if "ALL" in clause or "CURRENT-DATE" in clause:
                return True
            clause = None
        elif clause is not None:
            clause.append(word)
    return False


def _statements(rest: str, starts: list[int], enders: list[int], tail: int) -> list[tuple[int, int, dict[str, Any]]]:
    """Every COBOL statement effect of `rest` (EXEC blocks blanked) as (line, offset, effect). All but CALL are read
    after PROCEDURE DIVISION when the text has one (an identification paragraph is free text)."""
    tokens = list(_TOKEN.finditer(rest))
    words = [m.group(0) for m in tokens]
    upper = [w.upper() for w in words]
    body = next((i for i in range(len(upper) - 1) if upper[i : i + 2] == ["PROCEDURE", "DIVISION"]), 0)
    out = _sorts(rest, starts, tokens[body].start() if tokens else 0)
    named: set[int] = set()  # the statements already listed for RETURN-CODE
    bare_clock = _intrinsic_clock(upper, body)
    for i, word in enumerate(upper):
        if word != "CALL" and i < body:
            continue
        at = tokens[i].start()
        line = _line_of(starts, at)
        if word == "CALL" and i + 1 < len(upper):
            found = [_call_effect(line, words, upper, i + 1)]
        elif word == "ACCEPT" and i + 1 < len(upper):
            found = [_accept_effect(line, words, upper, i + 1)]
        elif word == "CANCEL":
            found = _cancel_effects(line, words, upper, i + 1)
        elif (word == "FUNCTION" and upper[i + 1 : i + 2] == ["CURRENT-DATE"]) or (
            word == "CURRENT-DATE" and bare_clock and upper[i - 1] != "FUNCTION"
        ):
            found = [{"kind": "clock", "line": line, "function": "CURRENT-DATE"}]
        elif word in ("OPEN", "CLOSE"):
            found = _file_list(word, line, words, upper, i + 1)
        elif word in _FILE_VERBS and i + 1 < len(upper):
            found = [_file_effect(word, line, words, upper, i + 1)]
        elif word in ("GOBACK", "STOP", "EXIT"):
            found = [e] if (e := _end_effect(line, words, upper, i)) else []
        elif word == "RETURN-CODE":
            first, last = _statement_span(upper, i, body)
            if first in named:
                continue
            named.add(first)
            at = tokens[first].start()
            line = _line_of(starts, at)
            text = " ".join(rest[at : tokens[last - 1].end()].split())
            found = [{"kind": "return_code", "line": line, "text": text}]
        else:
            continue
        out += [(line, at, effect) for effect in found]
    if implicit := _implicit_end(upper, body, tokens, starts, enders, tail):
        out.append(implicit)
    return out


_NAMED_BY = {"LINK": "PROGRAM", "XCTL": "PROGRAM", "RETURN": "TRANSID", "START": "TRANSID", "RUN": "TRANSID"}


def _program_identifier(e: dict[str, Any]) -> str | None:
    """The data item an effect takes its program or transaction from: a CALL / CANCEL identifier, or what an EXEC CICS
    LINK / XCTL writes in PROGRAM(...) and a RETURN / START / RUN in TRANSID(...). None for a literal and for any
    other effect."""
    if e["kind"] in ("call", "cancel"):
        return e.get("identifier")
    verb = (e.get("verb") or "").split(" ")[0] if e["kind"] == "cics" else ""
    if verb in _NAMED_BY:
        operand = e["options"].get(_NAMED_BY[verb])
        if operand and operand[0] not in "'\"":
            return operand
    return None


def _add_candidates(effects: list[dict[str, Any]], code: str) -> None:
    """Give each dynamic CALL / CANCEL / CICS command naming a plain data name the names `code` puts in it (VALUE, MOVE literal,
    MOVE chain). Others are possible: a table element, a group or STRING build and a parameter are not followed."""
    dynamic = [(e, n) for e in effects if _DATA_NAME.fullmatch(n := _program_identifier(e) or "")]
    if not dynamic:
        return
    values = _cobol_value_map(code)
    moves = cobol_move_literals(code, values)
    for e, identifier in dynamic:
        name = identifier.upper()
        names = moves.get(name, set()) | ({values[name]} if name in values else set())
        if names:
            e["candidates"] = sorted(names)


def _scan(text: str, starts: list[int]) -> list[dict[str, Any]]:
    """Every external effect in the COBOL `text`, in text order; ``line`` is the 1-based line of `text`."""
    found: list[tuple[int, int, dict[str, Any]]] = []
    masked = list(text)
    enders: list[int] = []  # EXEC CICS commands that end the task
    for m in _EXEC.finditer(text):
        line = _line_of(starts, m.start())
        body = m.group(2)
        kind = m.group(1).upper()
        if kind == "CICS" and body.split()[:1] and body.split()[0].upper() in ("RETURN", "XCTL", "ABEND"):
            enders.append(m.start())
        if kind != "SQL" or not _DECLARE_TABLE.match(body.strip()):
            read = {"CICS": _cics_effect, "SQL": _sql_effect, "DLI": _dli_effect}[kind]
            found.append((line, m.start(), read(line, body)))
        for i in range(m.start(), m.end()):  # no DISPLAY / SELECT inside an EXEC block is a COBOL statement
            if masked[i] != "\n":
                masked[i] = " "
    rest = "".join(masked)
    for m in _SELECT.finditer(rest):
        org = _ORG.search(rest[m.end() : m.end() + 400].split(" SELECT ")[0])
        line = _line_of(starts, m.start())
        entry = {"kind": "file", "line": line, "select": m.group(1).upper(),
                 "assign": m.group(2).strip("'\".").upper(),
                 "organization": org.group(1).upper() if org else "SEQUENTIAL"}  # fmt: skip
        status = _STATUS.search(rest[m.end() : m.end() + 600].split(" SELECT ")[0])
        names: list[str] = []
        for name in status.group(1).upper().split() if status else []:
            if name in _SELECT_CLAUSES:
                break
            names.append(name)
        if names:
            entry["file_status"] = names
        found.append((line, m.start(), entry))
    bare = _LITERAL.sub(lambda m: "_" * len(m.group(0)), rest)  # a literal that says "display" is no statement
    for m in _DISPLAY.finditer(bare):
        operand = " ".join(rest[m.start(1) : m.end(1)].split()).rstrip(".")
        line = _line_of(starts, m.start())
        found.append((line, m.start(), {"kind": "sysout", "line": line, "operand": operand[:120]}))
    found += _statements(rest, starts, enders, max((m.end() for m in _EXEC.finditer(text)), default=0))
    effects = [effect for _, _, effect in sorted(found, key=lambda f: (f[0], f[1]))]
    _add_candidates(effects, rest)
    return effects


_ASM_OPEN_MODES = {"INPUT", "OUTPUT", "UPDATE", "INOUT", "OUTIN", "OUTINX", "RDBACK", "EXTEND"}
_ASM_CLOSE_OPTIONS = {"REREAD", "LEAVE", "REWIND", "FREE", "DISP", "TYPE=T"}
_ASM_FILE_MACROS = ("OPEN", "CLOSE", "GET", "PUT")


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


# the system-service macros listed with their operands as written; the first group names a program
_ASM_PROGRAM_MACROS = {"CALL", "LINK", "LINKX", "XCTL", "XCTLX", "LOAD", "DELETE", "ATTACH", "ATTACHX"}
_ASM_SERVICE_MACROS = _ASM_PROGRAM_MACROS | {
    "WTO",
    "WTOR",
    "WTL",
    "STIMER",
    "STIMERM",
    "TIME",
    "ABEND",
    "ENQ",
    "DEQ",
    "READ",
    "WRITE",
}
# the DCB attributes and exits listed with a file, in the order they are written out
_ASM_DCB_KEYS = ("ddname", "dsorg", "recfm", "lrecl", "blksize", "macrf", "eodad", "synad", "exlst")
# of a DCBE's operands, those that take precedence over the DCB's (IBM SC23-6852, DCBE macro)
_ASM_DCBE_KEYS = ("blksize", "eodad", "synad")
_ASM_RETURN_MACROS = {"RETURN", "DFHEIRET"}
# the extended mnemonics of BCR: a branch to the register when the condition is met
_ASM_CONDITIONAL_BRANCHES = _words("BER BNER BHR BNHR BLR BNLR BOR BNOR BPR BNPR BMR BNMR BZR BNZR")
_ASM_RETURN_OPCODES = _ASM_RETURN_MACROS | _ASM_CONDITIONAL_BRANCHES | {"BR", "BCR", "BSM"}
_ASM_LINKS = {"BAL", "BAS", "BRAS", "JAS", "BRASL", "JASL"}  # a call of a label in the same source
# instructions that set the register their first operand names
_ASM_SETS_REGISTER = _words(
    "L LY LA LAY LAE LARL LRA LH LHY LHI LR LTR LCR LPR LNR LG LGR LGF LGFR LGH LGHI LGFI LLGF LLGFR LLH LLC LFI IILF "
    "IC ICY ICM ICMY A AY AH AHI AFI AR AL ALR S SY SH SL SLR SR N NY NR O OY OR X XY XR MH MHI MS MSR MSFI "
    "SLL SRL SLA SRA SLLG SRLG SLAG SRAG CVB CVBY IPM"
)
_ASM_SETS_PAIR = _words("M MR ML MLR D DR DL DLR SLDL SRDL SLDA SRDA")  # the even register and the next one
_ASM_LOADS_RANGE = {"LM", "LMY", "LMG", "LMH"}
_ASM_EFFECT_OPCODES = _ASM_SERVICE_MACROS | _ASM_RETURN_OPCODES | {*_ASM_FILE_MACROS, "EXEC"}
_ASM_CONDITIONAL = {"AIF", "AGO", "SETA", "SETB", "SETC"}
_ASM_BRANCHES_TO_SEQUENCE = {"AIF", "AGO", "AIFB", "AGOB"}  # conditional assembly that skips or repeats statements
# the conditions of the extended branch mnemonics: B..., B...R, J..., BR... and the long forms
_ASM_CONDITIONS = _words("E NE H NH L NL M NM P NP Z NZ O NO")
# The operation codes the reader knows to have no effect on the contract beyond those it reads: machine instructions
# (z/Architecture Principles of Operation, SA22-7832), assembler and conditional-assembly instructions (HLASM Language
# Reference, SC26-4940), and the IBM macros that only lay out storage or a control block. Not complete on purpose: an
# operation that is absent is reported as not recognised, never dropped.
_ASM_KNOWN = (
    _words(
        # loads and stores
        "L LY LR LA LAY LAE LAEY LARL LRA LH LHY LHI LHR LTR LCR LPR LNR LM LMY LG LGR LGF LGFR LGH LGHI LGFI LLGF "
        "LLGFR LLGH LLGC LLH LLC LFI IILF IIHF IC ICY ICM ICMY ICMH ST STY STH STHY STC STCY STCM STCMY STCMH STM STMY "
        "STG STMG LMG LMH STRL STGRL LRL LGRL LT LTG LTGR LGBR LGHR LBR LHRL LOC LOCR STOC LAA LAAL "
        # arithmetic, logic, shifts, compares
        "A AY AH AHI AFI AR AL ALR ALY ALFI AG AGR AGF AGFR AGHI AGFI ALG ALGR ALC ALCR S SY SH SL SLR SR SLY SLFI SG "
        "SGR SGF SGFR SLG SLGR SLB SLBR M MR MH MHI MS MSR MSFI MSG MSGR MSGF MSGFR MSGFI MGHI ML MLR MLG MLGR D DR DL "
        "DLR DLG DLGR DSG DSGR DSGF DSGFR N NY NR NG NGR NI NIY NC NILL NILH NILF O OY OR OG OGR OI OIY OC OILL OILH "
        "OILF X XY XR XG XGR XI XIY XC XILF SLL SRL SLA SRA SLLG SRLG SLAG SRAG SLDL SRDL SLDA SRDA RLL RLLG RISBG C "
        "CY CR CH CHY CHI CFI CL CLR CLY CLFI CG CGR CGF CGFR CGHI CGFI CLG CLGR CLGF CLGFR CLI CLIY CLC CLCL CLCLE "
        "CLM CLMY CDS CS CSY CSG TS TM TMY TML TMH TMLL TMLH "
        # storage, decimal, conversion, translation
        "MVC MVI MVIY MVCL MVCLE MVCIN MVN MVZ MVO MVCK PACK UNPK PKA PKU UNPKA UNPKU AP SP MP DP ZAP CP SRP ED EDMK "
        "CVB CVBY CVBG CVD CVDY CVDG TR TRT TRTR TRE "
        # branches, linkage and control
        "B NOP BR NOPR BC BCR BAL BALR BAS BASR BASSM BSM BCT BCTR BCTG BCTGR BXH BXLE BRC BRCL BRAS BRASL BRCT BRCTG "
        "BRXH BRXLE J JNOP JAS JASL JCT JCTG JXH JXLE JLU JLNOP BRU BRUL EX EXRL SVC PC PR IPM SPM STCK STCKE STCKF "
        "SAM24 SAM31 SAM64 TAM EPSW "
        # hexadecimal floating point
        "LE LD LER LDR STE STD AE AD AER ADR SE SD SER SDR ME MD MER MDR DE DD DER DDR CE CD CER CDR "
        # assembler and conditional-assembly instructions
        "ACTR ADATA AEJECT AGO AGOB AIF AIFB AINSERT ALIAS AMODE ANOP AREAD ASPACE CATTR CCW CCW0 CCW1 CEJECT CNOP "
        "COM COPY CSECT CXD DC DROP DS DSECT DXD EJECT END ENTRY EQU EXITCTL EXTRN GBLA GBLB GBLC ICTL ISEQ LCLA LCLB "
        "LCLC LOCTR LTORG MACRO MEND MEXIT MHELP MNOTE OPSYN ORG POP PRINT PUNCH PUSH REPRO RMODE RSECT SETA SETAF "
        "SETB SETC SETCF SPACE START TITLE USING WXTRN XATTR "
        # IBM macros with no external effect
        "DCB DCBD DCBE GETMAIN FREEMAIN STORAGE SAVE DFHEIENT DFHEISTG DFHEIEND"
    )
    | {f"{prefix}{c}{suffix}" for c in _ASM_CONDITIONS for prefix, suffix in (("B", ""), ("B", "R"), ("J", ""))}
    | {f"{prefix}{c}{suffix}" for c in _ASM_CONDITIONS for prefix, suffix in (("BR", ""), ("JL", ""), ("BR", "L"))}
    | _ASM_EFFECT_OPCODES
)
# Operations that write no general register, so a register loaded above one of them still holds what was loaded:
# stores, storage moves and arithmetic, compares, the conditional branches and the file macros (those change only
# registers 0, 1, 14 and 15). Absent, and so stopping the walk: MVCL, CLCL, TRT, EDMK, CS, EX, EXEC and every other one.
_ASM_KEEPS_REGISTERS = _words(
    "ST STY STH STHY STC STCY STCM STCMY STM STMY STG STMG MVC MVI MVIY MVN MVZ MVO PACK UNPK AP SP MP DP ZAP SRP "
    "ED TR CVD CVDY CVDG C CY CR CH CHI CL CLR CLI CLIY CLC CLM TM TMY NI NIY OI OIY XI XIY NC OC XC "
    "DC DS USING DROP EJECT SPACE PRINT"
) | {f"{prefix}{c}{suffix}" for c in _ASM_CONDITIONS for prefix, suffix in (("B", ""), ("B", "R"), ("J", ""))}
# Macros that keep registers 2-13 only: the expansion and the routine it calls change 0, 1, 14 and 15.
_ASM_CALLING_MACROS = _words("GET PUT OPEN CLOSE WTO WTL")
# Branches to a label, the last operand. Those that count or index also set the register their first operand names.
_ASM_JUMPS = {"B", "J", "BRU", "JLU"}  # always taken: nothing falls through
_ASM_COUNTS = _words("BCT BCTG BXH BXLE BRCT BRCTG BRXH BRXLE JCT JCTG JXH JXLE")
_ASM_LABEL_BRANCHES = (
    _ASM_JUMPS
    | _ASM_COUNTS
    | {"BC", "BRC", "BRCL", "BRUL"}
    | {f"{prefix}{c}{suffix}" for c in _ASM_CONDITIONS for prefix, suffix in (("B", ""), ("J", ""), ("BR", ""))}
    | {f"{prefix}{c}L" for c in _ASM_CONDITIONS for prefix in ("BR", "JL")}
)
_ASM_COPIES = {"LR", "LTR", "LGR"}  # a register copied from another register
_ASM_SYMBOL = re.compile("[A-Z" + "@#$_&][A-Z0-9" + "@#$_&]*")
_ASM_VARIABLE = re.compile(r"&([A-Za-z0-9_@#$]+)\.?")  # a macro parameter, with the dot that ends it
_ASM_MEMBER_SUFFIXES = ("", ".MAC", ".ASM", ".CPY", ".COPY")


def _asm_statements(source: str) -> list[tuple[int, str, str, str]]:
    """The statements of an Assembler source as written: (line, label, opcode, operands) via the shared reader (#11944)."""
    return [
        (st.line, st.label, st.op, st.operands)
        for st in read_statements(source, allow_col73_drift=True, col1_15="exec_keep")
    ]


def _split_top(operands: str) -> list[str]:
    """`operands` split at the commas outside parentheses and quotes."""
    out, depth, quote, cur = [], 0, False, ""
    for ch in operands:
        if ch == "'":
            quote = not quote
        elif ch == "(" and not quote:
            depth += 1
        elif ch == ")" and not quote:
            depth -= 1
        elif ch == "," and depth == 0 and not quote:
            out.append(cur)
            cur = ""
            continue
        cur += ch
    return [*out, cur]


def _asm_keywords(operands: str) -> dict[str, str]:
    """The keyword operands of a statement, as written (names in lower case, values in upper case)."""
    parts = (part.strip().partition("=") for part in _split_top(operands))
    return {name.lower(): value.upper() for name, found, value in parts if found and value}


def _asm_dcbs(statements: list[tuple[int, str, str, str]]) -> dict[str, dict[str, str]]:
    """The attributes and exits of each DCB, by its label, with those of the DCBE it names. An attribute the source
    leaves to the DD statement or the data set label is not listed; a named DCBE that is not in the source is kept."""
    blocks: dict[str, dict[str, dict[str, str]]] = {"DCB": {}, "DCBE": {}}
    for _, label, opcode, operands in statements:
        if opcode in blocks and label:
            blocks[opcode][label.upper()] = _asm_keywords(operands)
    dcbs: dict[str, dict[str, str]] = {}
    for label, keys in blocks["DCB"].items():
        found = {key: keys[key] for key in _ASM_DCB_KEYS if key in keys}
        if "dcbe" in keys:
            if keys["dcbe"] in blocks["DCBE"]:
                found |= {k: v for k, v in blocks["DCBE"][keys["dcbe"]].items() if k in _ASM_DCBE_KEYS}
            else:
                found["dcbe"] = keys["dcbe"]
        dcbs[label] = found
    return dcbs


def _asm_number(term: str, equates: dict[str, str], seen: frozenset = frozenset()) -> int | None:
    """The value of a register or mask term: a self-defining term, a symbol the source equates to one, or R0-R15."""
    term = term.strip().upper()
    if term.isdigit():
        return int(term)
    if m := re.fullmatch(r"([BX])'([0-9A-F]+)'", term):
        digits, base = m.group(2), 2 if m.group(1) == "B" else 16
        return int(digits, base) if base == 16 or set(digits) <= {"0", "1"} else None
    if term in equates:
        return None if term in seen else _asm_number(equates[term], equates, seen | {term})
    m = re.fullmatch(r"R(1[0-5]|[0-9])", term)
    return int(m.group(1)) if m else None


def _asm_return(line: int, opcode: str, operands: str, equates: dict[str, str]) -> dict[str, Any] | None:
    """The program end this statement is: a RETURN or DFHEIRET macro, or a branch to the address in register 14."""
    if opcode not in _ASM_RETURN_OPCODES:
        return None
    effect: dict[str, Any] = {"kind": "end", "line": line, "assembler": True, "verb": opcode,
                              "text": f"{opcode} {operands}".strip()}  # fmt: skip
    if opcode in _ASM_RETURN_MACROS:
        return effect
    numbers = [_asm_number(part, equates) for part in _split_top(operands)]
    if numbers[-1] != 14:
        return None
    effect["register"] = 14
    if opcode == "BCR":
        if len(numbers) != 2 or numbers[0] == 0:  # mask 0 never branches
            return None
        if numbers[0] != 15:
            effect["conditional"] = True
    elif opcode == "BSM":
        if len(numbers) != 2 or numbers[0] != 0:  # BSM 14,x saves the mode: a call, not a return
            return None
    elif len(numbers) != 1:
        return None
    elif opcode != "BR":
        effect["conditional"] = True
    return effect


def _asm_sets(opcode: str, operands: str, equates: dict[str, str], register: int) -> bool:
    """Whether the instruction sets `register`, as far as the operation codes listed here tell."""
    if opcode not in _ASM_SETS_REGISTER | _ASM_SETS_PAIR | _ASM_LOADS_RANGE:
        return False
    parts = _split_top(operands)
    first = _asm_number(parts[0], equates)
    if opcode in _ASM_SETS_REGISTER:
        if opcode in ("LR", "LTR", "LGR") and _asm_number(parts[-1], equates) == first:
            return False  # a register loaded from itself only sets the condition code
        return first == register
    if opcode in _ASM_SETS_PAIR:
        return first in (register, register - 1) and first % 2 == 0
    last = _asm_number(parts[1], equates) if len(parts) > 2 else None
    return first is not None and last is not None and (register - first) % 16 <= (last - first) % 16  # LM wraps past 15


def _asm_equates(statements: list) -> dict[str, str]:
    return {st[1].upper(): _split_top(st[3])[0] for st in statements if st[2] == "EQU" and st[1]}


def _asm_register_dcbs(operand: str, statements: list, dcbs: dict, equates: dict[str, str]) -> list[str]:
    """The DCBs a register operand ``(r)`` can name: those loaded by ``LA r,dcb``. None when any other listed
    instruction also sets the register, and for the registers a macro or a call changes (0, 1, 14, 15). The list is a
    candidate list: a called program can set the register too."""
    if not (operand.startswith("(") and operand.endswith(")")):
        return []
    register = _asm_number(operand[1:-1], equates)
    if register is None or register in (0, 1, 14, 15):
        return []
    found: list[str] = []
    for _, _, opcode, operands, _ in statements:
        parts = _split_top(operands)
        links = opcode in _ASM_LINKS | {"BALR", "BASR", "BCT", "BCTR", "BXH", "BXLE"}
        if links and _asm_number(parts[0], equates) == register:
            return []
        if not _asm_sets(opcode, operands, equates, register):
            continue
        name = parts[-1].strip().upper()
        if opcode not in ("LA", "LAY") or name not in dcbs:
            return []
        if name not in found:
            found.append(name)
    return found


def _asm_offset_targets(statements: list) -> bool:
    """Whether some address is written as an offset, so control can arrive where there is no label: location counter
    arithmetic (``*+8``) or the counter itself (``LA 8,*``), or a branch to a label plus or minus a number."""
    return any(
        "*+" in operands
        or "*-" in operands
        or "*" in _split_top(operands)[1:]
        or (opcode[:1] in ("B", "J") and ("+" in operands or "-" in operands))
        for _, _, opcode, operands, _ in statements
    )


def _asm_register(operand: str, equates: dict[str, str]) -> int:
    """The register a file macro's operand ``(r)`` names, where its value can be followed: a macro or a call changes
    registers 0, 1, 14 and 15. -1 where there is no such register."""
    if not (operand.startswith("(") and operand.endswith(")")):
        return -1
    register = _asm_number(operand[1:-1], equates)
    return -1 if register is None or register in (0, 1, 14, 15) else register


def _asm_step(opcode: str, operands: str, held: dict[int, str], dcbs: dict, equates: dict[str, str]) -> dict[int, str]:
    """The registers known to hold a DCB after one instruction, from those known before it: ``LA r,dcb`` sets one, a
    register copy carries it, another listed setter drops it, and an operation not known to leave the registers alone
    drops them all."""
    parts = _split_top(operands)
    if opcode == "EQU" or opcode in _ASM_KEEPS_REGISTERS:
        return held
    if opcode in _ASM_CALLING_MACROS:
        return {r: d for r, d in held.items() if r not in (0, 1, 14, 15)}
    if opcode in _ASM_LABEL_BRANCHES | {"BR", "NOP", "NOPR", "JNOP", "JLNOP", "BCR"} | _ASM_CONDITIONAL_BRANCHES:
        if opcode not in _ASM_COUNTS:
            return held
        register = _asm_number(parts[0], equates)
        return {} if register is None else {r: d for r, d in held.items() if r != register}
    if opcode not in _ASM_SETS_REGISTER | _ASM_SETS_PAIR | _ASM_LOADS_RANGE:
        return {}
    named = parts[:2] if opcode in _ASM_LOADS_RANGE else parts[:1]
    if any(_asm_number(term, equates) is None for term in named):
        return {}  # which register it sets is not known
    out = {r: d for r, d in held.items() if not _asm_sets(opcode, operands, equates, r)}
    first = _asm_number(parts[0], equates)
    if first is not None and _asm_sets(opcode, operands, equates, first):
        name = parts[-1].strip().upper()
        out.pop(first, None)
        if opcode in ("LA", "LAY") and name in dcbs:
            out[first] = name
        elif opcode in _ASM_COPIES and (source := _asm_number(name, equates)) in held:
            out[first] = held[source]
    return out


def _asm_flow(statements: list, equates: dict[str, str]) -> tuple[list[list[int]], set[int]]:
    """Where control goes from each statement, and the statements it can reach with nothing known about the registers:
    the first one and each label named other than as a branch's target (an EODAD exit, an address constant, ``LA``,
    ``ENTRY``). A branch target that is not one label of one statement makes every label such a place."""
    labels: dict[str, list[int]] = {}
    for at, (_, label, opcode, operands, _) in enumerate(statements):
        if label and not label.startswith(".") and not (opcode == "EQU" and operands.strip() != "*"):
            labels.setdefault(label.upper(), []).append(at)
    successors: list[list[int]] = []
    named: set[str] = set()
    traced = not any("&" in name or len(found) > 1 for name, found in labels.items())
    for at, (_, _, opcode, operands, _) in enumerate(statements):
        parts = [part.strip().upper() for part in _split_top(operands)]
        target = None
        if opcode in _ASM_LABEL_BRANCHES or (opcode in _ASM_LINKS and len(parts) == 2):
            target = parts.pop()
            traced = traced and target in labels
        elif opcode in ("BR", "BCR") or opcode in _ASM_CONDITIONAL_BRANCHES:
            traced = traced and _asm_number(parts[-1], equates) is not None
        named.update(_ASM_SYMBOL.findall(",".join(parts).upper()))
        ends = opcode in _ASM_JUMPS | {"BR"} or (opcode in ("BC", "BCR") and _asm_number(parts[0], equates) == 15)
        after = [] if ends or at + 1 == len(statements) else [at + 1]
        successors.append(after + labels.get(target or "", [])[:1])
    entries = {at for name, found in labels.items() if name in named or not traced for at in found}
    return successors, entries | ({0} if statements else set())


def _asm_register_values(statements: list, dcbs: dict, equates: dict[str, str]) -> list[dict[int, str]]:
    """For each statement, the registers that hold the same DCB on every path that reaches it. A call of a label carries
    them into the subroutine, and nothing is known where it returns."""
    successors, entries = _asm_flow(statements, equates)
    before: list[dict[int, str] | None] = [{} if at in entries else None for at in range(len(statements))]
    pending = sorted(entries, reverse=True)
    while pending:
        at = pending.pop()
        _, _, opcode, operands, _ = statements[at]
        held = before[at] or {}
        link = _asm_number(_split_top(operands)[0], equates) if opcode in _ASM_LINKS else None
        for to in successors[at]:
            if opcode in _ASM_LINKS:
                known = {} if to == at + 1 or link is None else {r: d for r, d in held.items() if r != link}
            else:
                known = _asm_step(opcode, operands, held, dcbs, equates)
            old = before[to]
            new = known if old is None else {r: d for r, d in old.items() if known.get(r) == d}
            if new != old:
                before[to] = new
                pending.append(to)
    return [held or {} for held in before]


def _asm_ends(statements: list[tuple[int, str, str, str, str]]) -> list[tuple[dict[str, Any], str]]:
    """How an Assembler program ends and what it leaves in register 15, each with its member. A source that calls its
    own labels through register 14 returns from them the same way, so such a branch is marked: it may be an internal
    subroutine's return. The statements that set register 15 are listed only for a source that returns."""
    equates = _asm_equates(statements)
    links = any(op in _ASM_LINKS and _asm_number(_split_top(ops)[0], equates) == 14 for _, _, op, ops, _ in statements)
    found: list[tuple[dict[str, Any], str]] = []
    for line, _, opcode, operands, member in statements:
        if effect := _asm_return(line, opcode, operands, equates):
            if links and "register" in effect:
                effect["internal"] = True
            found.append((effect, member))
    if not found:
        return []
    for line, _, opcode, operands, member in statements:
        if _asm_sets(opcode, operands, equates, 15):
            text = f"{opcode} {operands}"
            found.append(({"kind": "return_code", "line": line, "assembler": True, "text": text}, member))
    return found


def _asm_split(source: str) -> tuple[list[tuple[int, str, str, str]], dict[str, tuple]]:
    """A source without its macro definitions: the statements outside them, and each definition by name as (label
    parameter, prototype operands, body statements)."""
    statements = _asm_statements(source)
    outside: list[tuple[int, str, str, str]] = []
    macros: dict[str, tuple] = {}
    i = 0
    while i < len(statements):
        opcode = statements[i][2]
        if opcode != "MACRO":
            outside.append(statements[i])
            i += 1
            continue
        depth, end = 1, i + 1
        while end < len(statements) and depth:
            depth += {"MACRO": 1, "MEND": -1}.get(statements[end][2], 0)
            end += 1
        block = statements[i + 1 : end if depth else end - 1]
        if block:
            _, label, name, prototype = block[0]
            macros[name] = (label, prototype, block[1:])
        i = end
    return outside, macros


def _asm_arguments(label_param: str, prototype: str, label: str, operands: str) -> dict[str, str]:
    """The value of each parameter of a macro for one invocation: positional, keyword (with its default) and label."""
    values: dict[str, str] = {}
    positional: list[str] = []
    if label_param.startswith("&"):
        values[label_param[1:].upper()] = label
    for part in _split_top(prototype):
        name, keyword, default = part.strip().partition("=")
        if not name.startswith("&"):
            continue
        if keyword:
            values[name[1:].upper()] = default
        else:
            positional.append(name[1:].upper())
            values[name[1:].upper()] = ""
    at = 0
    for part in _split_top(operands):
        name, keyword, value = part.partition("=")
        if keyword and name.upper() in values and name.upper() not in positional:
            values[name.upper()] = value
            continue
        if at < len(positional):
            values[positional[at]] = part
        at += 1
    return values


class _Assembler:
    """One Assembler source with its COPY members and user macros put in place. ``statements`` holds
    (line, label, opcode, operands, member) and ``effects`` what cannot be read: what cannot be expanded, an operation
    not recognised, and conditional assembly outside a macro (it is not evaluated). ``line`` is always the line of the source that brought the statement in."""

    def __init__(self, macro_dirs: list | tuple) -> None:
        self.files: list[dict[str, Path]] = [
            {p.name.upper(): p for p in sorted(Path(d).iterdir()) if p.is_file()}
            for d in macro_dirs
            if Path(d).is_dir()
        ]
        self.macros: dict[str, tuple] = {}  # name -> (label parameter, prototype, body, member)
        self.statements: list[tuple[int, str, str, str, str]] = []
        self.effects: list[dict[str, Any]] = []

    def _member(self, name: str) -> Path | None:
        for listing in self.files:
            for suffix in _ASM_MEMBER_SUFFIXES:
                if name + suffix in listing:
                    return listing[name + suffix]
        return None

    def _macro(self, name: str) -> tuple | None:
        if name not in self.macros:
            path = self._member(name)
            found = _asm_split(read_source(path).text)[1] if path else {}
            if path and name in found:
                self.macros[name] = (*found[name], path.name)
        return self.macros.get(name)

    def define(self, macros: dict[str, tuple], member: str) -> None:
        self.macros.update({name: (*m, member) for name, m in macros.items()})

    def unparsed(self, kind: str, line: int, text: str, member: str) -> None:
        effect = {"kind": kind, "line": line, "assembler": True, "unparsed": text.strip()}
        self.effects.append(effect | ({"member": member} if member else {}))

    def walk(self, statements: list, line: int = 0, member: str = "", inside: frozenset = frozenset()) -> None:
        """Put `statements` in place. `line` is the invoking line (0 in the source itself), `inside` the members and
        macros being expanded (one that brings itself in is kept as `unparsed`)."""
        for own, label, opcode, operands in statements:
            here = line or own
            if opcode == "COPY":
                name = operands.strip().upper()
                path = self._member(name)
                if path is None or f"COPY {name}" in inside:
                    self.unparsed("copy", here, f"COPY {name}", member)
                    continue
                outside, macros = _asm_split(read_source(path).text)
                self.define(macros, path.name)
                self.walk(outside, here, path.name, inside | {f"COPY {name}"})
                continue
            macro = self._macro(opcode)
            if macro is None:
                self.statements.append((here, label, opcode, operands, member))
                if opcode in _ASM_BRANCHES_TO_SEQUENCE and all(name.startswith("COPY ") for name in inside):
                    self.unparsed("conditional_assembly", here, f"{opcode} {operands}", member)
                elif opcode not in _ASM_KNOWN:
                    self.unparsed("macro", here, f"{opcode} {operands}", member)
                    self.effects[-1]["undefined"] = True
            elif opcode in inside:
                self.unparsed("macro", here, f"{opcode} {operands}", member)
            else:
                self._invoke(macro, here, label, opcode, operands, inside)

    def _invoke(self, macro: tuple, line: int, label: str, opcode: str, operands: str, inside: frozenset) -> None:
        label_param, prototype, body, member = macro
        values = _asm_arguments(label_param, prototype, label, operands)

        def put(part: str) -> str:
            return _ASM_VARIABLE.sub(lambda m: values.get(m.group(1).upper(), m.group(0)), part)

        expanded = [(at, put(lb), put(op).upper(), put(ops)) for at, lb, op, ops in body]
        statements, effects = len(self.statements), len(self.effects)
        self.walk(expanded, line, member, inside | {opcode})
        # what a macro generates under conditional assembly, or from a variable operation code, is not known
        unknown = any(op.startswith("&") for _, _, op, _ in expanded)
        if not unknown and any(op in _ASM_CONDITIONAL for _, _, op, _ in expanded):
            unknown = len(self.effects) > effects or any(
                op in _ASM_EFFECT_OPCODES for _, _, op, _, _ in self.statements[statements:]
            )
        if unknown:
            del self.statements[statements:], self.effects[effects:]
            self.unparsed("macro", line, f"{opcode} {operands}", member)


def _asm_named_program(opcode: str, operands: str) -> dict[str, str]:
    """The program a program-management macro names: a literal name, or where its name or address is taken from."""
    items = [part.strip() for part in _split_top(operands)]
    keys = {name.upper(): value for name, found, value in (part.partition("=") for part in items) if found}
    for key in ("EP",):  # the entry point written as a literal name
        if key in keys:
            return {"program": keys[key].strip("'").upper()}
    for key in ("EPLOC", "DE"):
        if key in keys:
            return {"identifier": keys[key]}
    if opcode != "CALL" or not items[0] or "=" in items[0]:
        return {}
    return {"identifier" if items[0].startswith("(") else "program": items[0]}


def _asm_service_effect(line: int, opcode: str, operands: str) -> dict[str, Any]:
    effect: dict[str, Any] = {"kind": opcode.lower(), "line": line, "assembler": True}
    if "MF=" in operands.upper():
        return effect | {"unparsed": f"{opcode} {operands}".strip()}
    named = _asm_named_program(opcode, operands) if opcode in _ASM_PROGRAM_MACROS else {}
    return effect | {"operands": operands} | named


def _asm_file_macro(line: int, opcode: str, operands: str, dcbs: dict[str, dict[str, str]]) -> list[dict[str, Any]]:
    """An OPEN, CLOSE, GET or PUT: OPEN and CLOSE give one effect per DCB (OPEN with its mode, INPUT when none is
    written). A macro the reader cannot split (execute form MF=, no operand) is kept whole as `unparsed`."""
    kind = opcode.lower()
    items = _split_top(operands)
    base: dict[str, Any] = {"kind": kind, "line": line, "assembler": True}
    if not items[0].strip() or "MF=" in operands.upper():
        return [{**base, "unparsed": f"{opcode} {operands}".strip()}]
    if kind in ("get", "put"):
        effect = {**base, "file": items[0].strip()}
        if len(items) > 1 and items[1].strip():
            effect["record"] = items[1].strip()
        return [effect | dcbs.get(items[0].strip().upper(), {})]
    if operands.startswith("("):
        items = _split_top(operands[1 : operands.rindex(")")])
    files: list[list[str | None]] = []
    for item in items:
        word = item.strip().strip("()").upper()
        if not word or word.startswith(("MODE=", "TYPE=")):
            continue
        if kind == "open" and word in _ASM_OPEN_MODES and files and files[-1][1] is None:
            files[-1][1] = word
        elif kind == "close" and word in _ASM_CLOSE_OPTIONS:
            continue
        else:
            files.append([item.strip(), None])
    out: list[dict[str, Any]] = []
    for name, mode in files:
        effect = {**base, "file": name}
        if kind == "open":
            effect["mode"] = mode or "INPUT"
        out.append(effect | dcbs.get(str(name).upper(), {}))
    return out


def _asm_exec_effect(line: int, operands: str) -> list[dict[str, Any]]:
    """An EXEC CICS / SQL / DLI statement. Assembler writes no END-EXEC: the statement ends where its continuation does
    (an END-EXEC written anyway is dropped)."""
    kind, _, body = operands.partition(" ")
    end = body.upper().find("END-EXEC")
    body = body if end < 0 else body[:end]
    read = {"CICS": _cics_effect, "SQL": _sql_effect, "DLI": _dli_effect}.get(kind.upper())
    if read is None or (kind.upper() == "SQL" and _DECLARE_TABLE.match(body.strip())):
        return []
    return [read(line, body)]


def _asm_effects(source: str, macro_dirs: list | tuple) -> list[dict[str, Any]]:
    """Every external effect of an Assembler source in source order: its EXEC blocks, file macros and system-service
    macros, with COPY members and user macros from `macro_dirs` (the assembler's SYSLIB) put in place. A macro defined
    in the source counts only where it is invoked."""
    outside, macros = _asm_split(source)
    asm = _Assembler(macro_dirs)
    asm.define(macros, "")
    asm.walk(outside)
    dcbs = _asm_dcbs([(line, label, opcode, operands) for line, label, opcode, operands, _ in asm.statements])
    found = list(asm.effects)
    equates = _asm_equates(asm.statements)
    # a register's DCB is stated only when the whole source was read and every branch target is a label
    unread = any(e["kind"] in ("copy", "macro", "conditional_assembly") for e in asm.effects)
    traceable = not unread and not _asm_offset_targets(asm.statements)
    values = _asm_register_values(asm.statements, dcbs, equates) if traceable else []
    for at, (line, _, opcode, operands, member) in enumerate(asm.statements):
        if opcode == "EXEC":
            effects = _asm_exec_effect(line, operands)
        elif opcode in _ASM_FILE_MACROS:
            effects = _asm_file_macro(line, opcode, operands, dcbs)
            for e in effects:
                if "file" not in e:
                    continue
                if traceable and (dcb := values[at].get(_asm_register(e["file"], equates))):
                    e.update({"dcb": dcb, **dcbs[dcb]})
                if e["kind"] not in ("get", "put"):
                    continue
                if "dcb" not in e and (found_dcbs := _asm_register_dcbs(e["file"], asm.statements, dcbs, equates)):
                    e["candidates"] = found_dcbs
                if "record" not in e and f"{e['kind'][0].upper()}L" in e.get("macrf", ""):
                    e["locate"] = True  # locate mode: the macro returns the record's address in register 1
        elif opcode in _ASM_SERVICE_MACROS:
            effects = [_asm_service_effect(line, opcode, operands)]
        else:
            continue
        found += [effect | ({"member": member} if member else {}) for effect in effects]
    found += [effect | ({"member": member} if member else {}) for effect, member in _asm_ends(asm.statements)]
    return sorted(found, key=lambda e: e["line"])


def source_effects(source: str, cobol: bool = True, macro_dirs: list | tuple = ()) -> list[dict[str, Any]]:
    """Every external effect in one fixed-format COBOL source text, in source order (no COPY is expanded). `cobol`
    False for an Assembler source (no COBOL statement is read; its COPY members and macros come from `macro_dirs`)."""
    if not cobol:
        return _asm_effects(source, macro_dirs)
    return _scan(*_code_text(source))


def expanded_effects(lines: list | tuple, program: str) -> list[dict[str, Any]]:
    """Every external effect of the expanded program `lines` (``det.source.Line``), in the order the program reads them.
    ``line`` is the line in the file that holds the effect; an effect from a member also names it (``copybook``)."""
    effects = _scan(*_joined([ln.text for ln in lines]))
    for e in effects:
        at = lines[e["line"] - 1]
        e["line"] = at.line
        if at.file != program:
            e["copybook"] = Path(at.file).name
    return effects


def curated(quirks: dict, rulings: dict, corpus: str, rel_source: str, source: str) -> tuple[list, list]:
    """The quirks and rulings of one program. `quirks` and `rulings` are the curated files' parsed JSON, `rel_source` the
    program's path inside `corpus`, `source` its COBOL text. Raises ValueError for a quirk whose quoted text is not on
    its line, or that names a ruling the register does not have."""
    register = {r["id"]: r for r in rulings.get("rulings", ())}
    lines = [" ".join(body.split()) for body in _code_text(source)[0].split("\n")]
    found: list[dict[str, Any]] = []
    for q in quirks.get("quirks", ()):
        for site in q["sites"]:
            if (site["corpus"], site["source"]) != (corpus, rel_source):
                continue
            n = site["line"]
            if not 0 < n <= len(lines) or " ".join(site["text"].split()) != lines[n - 1]:
                raise ValueError(f"quirk {q['id']}: {rel_source} line {n} does not read {site['text']!r}")
            unknown = [r for r in q["rulings"] if r not in register]
            if unknown:
                raise ValueError(f"quirk {q['id']}: no such ruling: {', '.join(unknown)}")
            found.append({"id": q["id"], "title": q["title"], "keep": q["keep"], "rulings": q["rulings"],
                          "line": n, "text": site["text"], "case": site["case"], "witness": site["witness"]})  # fmt: skip
    found.sort(key=lambda f: (f["line"], f["id"]))
    return found, [r for r in register.values() if r.get("corpus") in (None, corpus)]


def _dto_entry(d: Dto) -> dict[str, Any]:
    return {
        "dto": d.cls,
        "record_bytes": d.record,
        "occurs_fields_once": d.occurs,
        "properties": [
            {
                "name": x.var,
                "cobol": x.cobol,
                "pic": x.pic,
                "usage": x.usage,
                "offset": x.offset,
                "bytes": x.size,
                "occurs": x.occurs,
            }
            for x in d.leaves
        ],
        "parts": [{"name": var, "dto": part.cls, "offset": off} for var, part, off in d.parts],
    }


def dto_layouts(project: Path, java: str) -> list[dict[str, Any]]:
    """The layouts of every ``dto/contract`` class of the generated `project` that the service text `java` names, nested
    parts included."""
    gen = Generated(project, "")  # (no stub: only its DTO reader is used)
    have = {p.stem for p in gen.java.rglob("dto/contract/*.java")}
    todo = sorted(have & set(re.findall(r"\b[A-Z]\w*", java)))
    out: dict[str, dict[str, Any]] = {}
    while todo:
        cls = todo.pop()
        if cls in out:
            continue
        try:
            d = gen.dto(cls)
        except Exception as e:  # refused by the translator's reader: named, so the cleanup leaves it alone
            out[cls] = {"dto": cls, "refused": str(e)}
            continue
        out[cls] = _dto_entry(d)
        todo += [part.cls for _, part, _ in d.parts]
    return [out[cls] for cls in sorted(out)]


def _field_entry(x: Any) -> dict[str, Any]:
    return {
        "level": x.level,
        "name": x.name or "FILLER",
        "offset": x.offset,
        "bytes": x.size,
        "pic": x.pic,
        "usage": x.usage,
        "digits": x.digits,
        "scale": x.scale,
        "signed": x.signed,
        "occurs": x.occurs,
        "redefines": x.redefines,
    }


def file_layouts(files: dict, records: list) -> list[dict[str, Any]]:
    """Every file of the program (``gen.FileDef``) with each 01 of its FD / SD, FILLER included."""
    out = []
    for f in files.values():
        own = [r for r in records if r.section == "FILE" and r.fd == f.fd]
        entry = {
            "select": f.select,
            "dd": f.dd,
            "organization": f.organization,
            "access": f.access,
            "record_key": f.record_key,
            "varying": f.varying,
            "records": [{"name": r.name, "bytes": r.size, "fields": [_field_entry(x) for x in r.walk()]} for r in own],
        }
        if f.why:
            entry["note"] = f.why
        out.append(entry)
    return out


_NAMES = re.compile(r"\b[A-Z]\w*")
# The generated lines are read by splitting and by anchored patterns: no two quantifiers overlap (ReDoS recheck).
_COBOL_NAME = re.compile(r"\A// ([A-Za-z0-9-]+): ")
_PLACE = re.compile(r"\A(\d+), (\d+) bytes(?!\S)")
_IDENTIFIER = re.compile(r"\A\w+\Z")
_JSTR = r'(null|"(?:[^"\\]|\\.)*")'
_SCREEN_ROW = re.compile(
    r"\Anew ScreenField\(" + _JSTR + r", (\d+), (\d+), (\d+)" + r", (true|false)" * 5
    + ", " + _JSTR + ", " + _JSTR + r", (\d+), " + _JSTR + r"\)\)?[,;]?\Z"
)  # fmt: skip
_SCREEN_PUT = re.compile(r'\Avalues\.put\(("(?:[^"\\]|\\.)*")(?: \+ "\." \+ \(i \+ 1\))?, (\w+)(?:\.get\(i\))?\);')


def _classes(project: Path, pattern: str, java: str) -> dict[str, str]:
    """The text of each generated class under `pattern` that `java` names."""
    named = set(_NAMES.findall(java))
    return {
        p.stem: p.read_text(encoding="utf-8")
        for p in sorted((project / "src/main/java").rglob(pattern))
        if p.stem in named
    }


def _record_header(text: str) -> tuple[str, str] | None:
    """The record name and byte count (or ``None``) of an entity's `` * record X (FILE, N bytes`` comment."""
    for line in text.splitlines():
        if line.startswith(" * record "):
            name, _, rest = line[len(" * record ") :].partition(" (")
            before, found, _ = rest.partition(" bytes")
            size = before.rpartition(", ")[2]
            if found and name and " " not in name and (size == "None" or size.isdecimal()):
                return name, size
    return None


def _field_comment(line: str) -> dict[str, Any] | None:
    """``// NAME: PIC, offset N, M bytes`` (text may follow), or None."""
    line = line.strip()
    name = _COBOL_NAME.match(line)
    if name is None:
        return None
    pic, _, tail = line[name.end() :].rpartition(", offset ")
    place = _PLACE.match(tail)
    if not pic or place is None:
        return None
    return {"cobol": name[1], "pic": pic, "offset": int(place[1]), "bytes": int(place[2])}


def _private_property(line: str) -> str | None:
    """The field name of a ``private TYPE name [= value];`` line, or None."""
    line = line.strip()
    if not (line.startswith("private ") and line.endswith(";")):
        return None
    kind, _, name = line[len("private ") : -1].partition(" = ")[0].rpartition(" ")
    return name if kind and _IDENTIFIER.match(name) else None


def _entity_entry(cls: str, text: str) -> dict[str, Any]:
    header = _record_header(text)
    fields: list[dict[str, Any]] = []
    unread: list[str] = []
    pending: dict[str, Any] | None = None
    for line in text.splitlines():
        m = _field_comment(line)
        if m or (line.lstrip().startswith("//") and ", offset " in line):
            if pending is not None:
                unread.append(f"{pending['cobol']}: no property follows its comment")
            pending = None
            if m is None:
                unread.append(line.strip())
                continue
            pending = m
        elif pending is not None and (p := _private_property(line)):
            fields.append({**pending, "property": p})
            pending = None
    if pending is not None:
        unread.append(f"{pending['cobol']}: no property follows its comment")
    entry: dict[str, Any] = {
        "entity": cls,
        "record": header[0] if header else None,
        "record_bytes": int(header[1]) if header and header[1] != "None" else None,
        "fields": fields,
    }
    if unread:
        entry["refused"] = unread
    return entry


def entity_layouts(project: Path, java: str) -> list[dict[str, Any]]:
    """The ``entity/vsam`` classes the service text `java` names, and the composite key classes they hold."""
    found = _classes(project, "entity/vsam/*.java", java)
    for text in list(found.values()):
        found.update(_classes(project, "entity/vsam/*.java", text))
    return [
        _entity_entry(cls, text) for cls, text in sorted(found.items()) if "@Entity" in text or "@Embeddable" in text
    ]


def _screen_entry(cls: str, text: str) -> dict[str, Any]:
    names = {k: re.search(rf"String {k} = " + _JSTR + ";", text) for k in ("MAPSET", "MAP")}
    properties: dict[str, str] = {}
    fields: list[dict[str, Any]] = []
    unread: list[str] = []
    literals = 0
    for line in text.splitlines():
        if put := _SCREEN_PUT.match(line.lstrip()):
            properties[json.loads(put[1])] = put[2]
        if "new ScreenField(" not in line:
            continue
        m = _SCREEN_ROW.match(line.strip())
        if m is None:
            unread.append(line.strip())
            continue
        name = json.loads(m[1])
        if name is None:
            literals += 1
            continue
        fields.append({"name": name, "line": int(m[2]), "column": int(m[3]), "length": int(m[4]),
                       "input": m[5] == "true", "numeric": m[6] == "true", "bright": m[7] == "true",
                       "dark": m[8] == "true", "initial": json.loads(m[10]), "occurs": int(m[12]),
                       "justify": json.loads(m[13])})  # fmt: skip
    for f in fields:
        f["property"] = properties.get(f["name"])
    entry: dict[str, Any] = {
        "screen": cls,
        "mapset": json.loads(names["MAPSET"][1]) if names["MAPSET"] else None,
        "map": json.loads(names["MAP"][1]) if names["MAP"] else None,
        "fields": fields,
        "unnamed_literals": literals,
    }
    if unread:
        entry["refused"] = unread
    return entry


def screen_layouts(project: Path, java: str) -> list[dict[str, Any]]:
    """The ``dto/screen`` view models the service text `java` names."""
    found = _classes(project, "dto/screen/*.java", java)
    return [_screen_entry(cls, text) for cls, text in sorted(found.items()) if "String MAPSET = " in text]


def _add_targets(effects: list[dict[str, Any]], dynamic_calls: list | tuple) -> list[dict[str, Any]]:
    """Give each dynamic CALL and CICS command the translator resolved (``det.dyncall.resolved``) its full
    ``targets``, in place of the partial ``candidates``."""
    known = {(line, name.upper()): names for line, name, names in dynamic_calls}
    for e in effects:
        identifier = _program_identifier(e)
        if identifier and e["kind"] != "cancel" and "program" not in e:
            name = re.sub(r"\([^():]*\)\s*$", "", identifier.upper())  # a table element: the key has no subscripts
            names = known.get((e["line"], " ".join(name.split()).replace(" IN ", " OF ")))
            if names is not None:
                e["targets"] = list(names)
                e.pop("candidates", None)
    return effects


def build_contract(
    service: str,
    java: str,
    source: str,
    source_name: str,
    record_layouts: tuple = (),
    quirks: list | tuple = (),
    rulings: list | tuple = (),
    host_variables: list | tuple = (),
    dtos: list | tuple = (),
    files: list | tuple = (),
    entities: list | tuple = (),
    screens: list | tuple = (),
    source_lines: list | tuple = (),
    program: str = "",
    macro_dirs: list | tuple = (),
    program_id: str = "",
    outside: frozenset | tuple = (),
    dynamic_calls: list | tuple = (),
) -> dict:
    """The contract of one translated program: `java` is its service class text, `source` its COBOL text,
    `source_lines` the translator's expanded lines of it and `program` the path they give its own lines. Without
    lines (an Assembler source) `source` is read, with the COPY members and macros of `macro_dirs`. A source of
    several programs gives one contract each: `program_id` names this one, and a quirk on a line of `outside` (the
    other programs' lines of the source file) is not its quirk."""
    records = [
        {
            "type": r.type_name,
            "cobol": r.cobol_name,
            "section": r.section,
            "length": r.length,
            "fields": [{"name": f.name, "kind": f.kind, "offset": f.offset, "length": f.length} for f in r.fields],
        }
        for r in record_layouts
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "service": service,
        "program": program_id,
        "source": source_name,
        "entry_points": COMP._public_entry_signatures(service, java),
        "records": records,
        "effects": _add_targets(expanded_effects(source_lines, program), dynamic_calls)
        if source_lines
        else source_effects(source, Path(source_name).suffix.lower() not in ASSEMBLER_SUFFIXES, macro_dirs),
        "host_variables": list(host_variables),
        "dtos": list(dtos),
        "files": list(files),
        "entities": list(entities),
        "screens": list(screens),
        "quirks": [q for q in quirks if q["line"] not in outside],
        "rulings": list(rulings),
    }


def to_json(contract: dict) -> str:
    return json.dumps(contract, indent=2, sort_keys=True) + "\n"


def _effect_line(e: dict[str, Any]) -> str:
    where = f"line {e['line']}"
    if "copybook" in e:
        where += f" of `{e['copybook']}`"
    if "member" in e:  # Assembler: the line is the invoking one, in the source
        where += f" (from `{e['member']}`)"
    if e.get("assembler"):
        return f"- {where}: {_asm_text(e)}"
    if e["kind"] == "cics":
        if e.get("verb") is None:
            return f"- {where}: CICS (unparsed, keep as is): `{e['text']}`"
        opts = ", ".join(f"{k}({e['options'][k]})" if e["options"][k] is not None else k for k in e["options"])
        return f"- {where}: CICS `{e['verb']}` {opts}".rstrip() + _target_text(e)
    if e["kind"] == "sql":
        hv = ", ".join(e["host_variables"]) or "none"
        return f"- {where}: SQL {e['statement']}: `{e['text']}` (host variables: {hv})"
    if e["kind"] == "dli":
        return f"- {where}: DLI {e['verb']}: `{e['text']}`"
    if e["kind"] == "call":
        return f"- {where}: {_call_text(e)}"
    if e["kind"] == "accept":
        source = f" FROM {e['from']}" if e["from"] else ""
        return f"- {where}: input `ACCEPT {e['target']}{source}`"
    if e["kind"] == "cancel":
        named = f"the program named in `{e.get('identifier')}`{_candidate_text(e)}"
        target = f"`'{e['program']}'`" if "program" in e else named
        return f"- {where}: CANCEL {target} (its next CALL starts it in its initial state)"
    if e["kind"] == "clock":
        return f"- {where}: reads the run's clock (`FUNCTION {e['function']}`)"
    if e["kind"] in ("open", "close"):
        mode = f" {e['mode']}" if e.get("mode") else ""
        return f"- {where}: {e['kind'].upper()}{mode} `{e['file']}`"
    if e["kind"].upper() in _FILE_VERBS:
        return f"- {where}: {_io_text(e)}"
    if e["kind"] in ("sort", "merge"):
        return f"- {where}: {_sort_text(e)}"
    if e["kind"] == "end":
        if e.get("implicit"):
            return f"- {where}: the run ends here when control falls off the end of the PROCEDURE DIVISION"
        returning = f", RETURNING `{e['returning']}`" if "returning" in e else ""
        return f"- {where}: the program ends here (`{e['verb']}`{returning})"
    if e["kind"] == "operator":
        return f"- {where}: operator message `STOP {e['literal']}` (the run waits for a reply)"
    if e["kind"] == "return_code":
        return f"- {where}: RETURN-CODE `{e['text']}`"
    if e["kind"] == "file":
        status = f", FILE STATUS {', '.join(f'`{n}`' for n in e['file_status'])}" if e.get("file_status") else ""
        return f"- {where}: file `{e['select']}` assigned to `{e['assign']}`, {e['organization']}{status}"
    return f"- {where}: SYSOUT `DISPLAY {e['operand']}`"


def _asm_text(e: dict[str, Any]) -> str:
    verb = e["kind"].upper()
    if e["kind"] == "end":
        out = f"Assembler program end `{e['text']}`"
        out += " when the condition is met" if e.get("conditional") else ""
        return out + (" (may be an internal subroutine's return)" if e.get("internal") else "")
    if e["kind"] == "return_code":
        return f"Assembler sets register 15, where the return code is left: `{e['text']}`"
    if e["kind"] == "conditional_assembly":
        return f"Assembler conditional assembly, not evaluated (statements may not be assembled): `{e['unparsed']}`"
    if e.get("undefined"):
        return (
            "Assembler operation not recognised (a macro not given to the reader, or an instruction it does not "
            f"know), keep as is: `{e['unparsed']}`"
        )
    if "unparsed" in e:
        return f"Assembler {verb} (unparsed, keep as is): `{e['unparsed']}`"
    if "operands" in e:
        out = f"Assembler {verb}"
        if "program" in e:
            out += f" of program `{e['program']}`"
        elif "identifier" in e:
            out += f" of the program taken from `{e['identifier']}`"
        return out + (f": `{e['operands']}`" if e["operands"] else "")
    out = f"Assembler {verb} `{e['file']}`"
    out += f" {e['mode']}" if e.get("mode") else ""
    out += f" record `{e['record']}`" if e.get("record") else ""
    out += " (locate mode: register 1 has the record's address)" if e.get("locate") else ""
    out += f" (the register holds DCB `{e['dcb']}`)" if "dcb" in e else ""
    if "candidates" in e:
        out += f" (the register is loaded with {', '.join(f'`{c}`' for c in e['candidates'])}; check other callers)"
    exits = [f"{k.upper()} `{e[k]}`" for k in (*_ASM_DCB_KEYS, "dcbe") if k in e]
    return out + (f" (DCB: {', '.join(exits)})" if exits else "")


def _io_text(e: dict[str, Any]) -> str:
    out = f"{e['kind'].upper()} `{e['record'] if 'record' in e else e['file']}`"
    if "direction" in e:
        out += f" {e['direction']}"
    for key, label in (("into", "INTO"), ("from", "FROM")):
        if key in e:
            out += f" {label} `{e[key]}`"
    if "key" in e:
        out += f" KEY {e['relation'] + ' ' if 'relation' in e else ''}`{e['key']}`"
    if "advancing" in e:
        out += f" {e['advancing']}"
    if "conditions" in e:
        out += " (handles " + ", ".join(e["conditions"]) + ")"
    return out


def _sort_text(e: dict[str, Any]) -> str:
    verb = e["kind"].upper()
    if "unparsed" in e:
        return f"{verb} (unparsed, keep as is: {e['unparsed']}): `{e['text']}`"
    keys = ", ".join(f"{'ascending' if k['ascending'] else 'descending'} `{k['key']}`" for k in e["keys"])
    out = f"{verb} `{e['file']}` on {keys}"
    out += ", WITH DUPLICATES IN ORDER" if e["duplicates"] else ""
    out += f", COLLATING SEQUENCE `{e['collating']}`" if e["collating"] else ""
    for key, label in (
        ("using", "USING"),
        ("input_procedure", "INPUT PROCEDURE"),
        ("giving", "GIVING"),
        ("output_procedure", "OUTPUT PROCEDURE"),
    ):
        if e[key]:
            out += f", {label} " + (" THRU " if "procedure" in key else ", ").join(f"`{n}`" for n in e[key])
    return out


def _candidate_text(e: dict[str, Any]) -> str:
    if "candidates" not in e:
        return ""
    return f" (names the source gives it, others possible: {', '.join(f'`{n}`' for n in e['candidates'])})"


def _target_text(e: dict[str, Any]) -> str:
    if "targets" not in e:
        return _candidate_text(e)
    names = ", ".join(f"`'{n}'`" for n in e["targets"])
    ran = "command" if e["kind"] == "cics" else "CALL"
    return f" (the names it can hold when the {ran} runs: {names})"


def _call_text(e: dict[str, Any]) -> str:
    named = f"dynamic, the program named in `{e.get('identifier')}`{_target_text(e)}"
    target = f"`'{e['program']}'`" if "program" in e else named
    using = ", ".join(f"BY {a['by']} `{a['item']}`" for a in e["using"]) or "nothing"
    returning = f", RETURNING `{e['returning']}`" if e["returning"] else ""
    phrase = f", with {' and '.join(e['conditions'])}" if "conditions" in e else ""
    return f"CALL {target} USING {using}{returning}{phrase}"


def _ruling_line(date: str, ruling: str, issue: int | None = None, **entry: Any) -> str:
    """One register entry, its fields named so an entry with a missing one is refused."""
    return f"- `{entry['id']}` ({date}{f', #{issue}' if issue else ''}): {ruling}"


def _host_text(h: dict[str, Any]) -> str:
    if "unresolved" in h:
        return f"not resolved ({h['unresolved']})"
    times = f", OCCURS {h['occurs']}" if h["occurs"] > 1 else ""
    if h["category"] == "VARCHAR":
        return f"VARCHAR, text up to {h['text_bytes']} bytes ({h['bytes']} bytes with its length){times}"
    if h["category"] == "GROUP":
        members = "; ".join(f"`{m['name']}` {_host_text(m)}" for m in h["members"])
        return f"host structure, {h['bytes']} bytes{times}: {members}"
    pic = f"PIC {h['pic']} {h['usage']}" if h.get("pic") else h["usage"]
    return f"{pic}, {h['bytes']} bytes{times}"


def _dto_lines(d: dict[str, Any]) -> list[str]:
    if "refused" in d:
        return [f"- `{d['dto']}`: not laid out ({d['refused']}); keep it as is"]
    record = f"record of {d['record_bytes']} bytes" if d["record_bytes"] else "record length not stated"
    once = "; fields inside an OCCURS group are listed once" if d["occurs_fields_once"] else ""
    out = [f"- `{d['dto']}` ({record}{once})"]
    for x in d["properties"]:
        pic = f"PIC {x['pic']} {x['usage']}" if x["pic"] else x["usage"]
        times = f", {x['occurs']} times" if x["occurs"] > 1 else ""
        out.append(f"  - `{x['name']}` = `{x['cobol']}` {pic} at offset {x['offset']}, {x['bytes']} bytes{times}")
    out += [f"  - `{p['name']}` is `{p['dto']}` at offset {p['offset']}" for p in d["parts"]]
    return out


def _file_lines(f: dict[str, Any]) -> list[str]:
    key = f", key `{f['record_key']}`" if f["record_key"] else ""
    varying = ""
    if v := f["varying"]:
        varying = f", variable {v['min']} to {v['max']} bytes depending on `{v['depending']}`"
    note = f" (note: {f['note']})" if f.get("note") else ""
    out = [f"- `{f['select']}` (DD `{f['dd']}`, {f['organization']}, {f['access']}{key}{varying}){note}"]
    for r in f["records"]:
        out.append(f"  - record `{r['name']}`, {r['bytes']} bytes")
        for x in r["fields"][1:]:
            pic = f"PIC {x['pic']} {x['usage']}" if x["pic"] else (x["usage"] if x["usage"] != "DISPLAY" else "group")
            times = f", {x['occurs']} times" if x["occurs"] > 1 else ""
            over = f", redefines `{x['redefines']}`" if x["redefines"] else ""
            out.append(f"    - `{x['name']}` {pic} at offset {x['offset']}, {x['bytes']} bytes{times}{over}")
    return out


def _entity_lines(e: dict[str, Any]) -> list[str]:
    record = f"record `{e['record']}`, {e['record_bytes']} bytes" if e["record"] else "key class"
    out = [f"- `{e['entity']}` ({record})"]
    out += [f"  - `{x['property']}` = `{x['cobol']}` {x['pic']} at offset {x['offset']}, {x['bytes']} bytes"
            for x in e["fields"]]  # fmt: skip
    out += [f"  - not read, keep as is: `{line}`" for line in e.get("refused", ())]
    return out


def _screen_lines(s: dict[str, Any]) -> list[str]:
    out = [f"- `{s['screen']}` = map `{s['map']}` of mapset `{s['mapset']}` ({s['unnamed_literals']} unnamed literals)"]
    for x in s["fields"]:
        marks = [m for m in ("input", "numeric", "bright", "dark") if x[m]]
        if x["occurs"] > 1:
            marks.append(f"{x['occurs']} times")
        if x["justify"]:
            marks.append(f"justify {x['justify']}")
        if x["initial"] is not None:
            marks.append(f"initial {json.dumps(x['initial'], ensure_ascii=False)}")
        extra = f"; {', '.join(marks)}" if marks else ""
        out.append(f"  - `{x['property']}` = `{x['name']}` at ({x['line']},{x['column']}), {x['length']} bytes{extra}")
    out += [f"  - not read, keep as is: `{line}`" for line in s.get("refused", ())]
    return out


def render_markdown(contract: dict) -> str:
    """A short summary a cleanup brief can include."""
    program = f", program `{contract['program']}`" if contract["program"] else ""
    out = [
        f"# Must-not-change contract: {contract['service']}",
        "",
        (
            f"Source: `{contract['source']}`{program}. A cleanup keeps every item below exactly; the machine-readable "
            f"form is `{contract['service']}.json`."
        ),
        "",
        "## Public entry points",
        "",
    ]
    out += [f"- `{s}`" for s in contract["entry_points"]] or ["- none"]
    out += ["", "## Records (COBOL layout)", ""]
    for r in contract["records"]:
        out.append(f"- `{r['type']}` = COBOL `{r['cobol']}` ({r['section']}), {r['length']} bytes, "
                   f"{len(r['fields'])} fields")  # fmt: skip
    if not contract["records"]:
        out.append("- none")
    out += ["", "## External effects (compared by the equivalence cases)", ""]
    out += [_effect_line(e) for e in contract["effects"]] or ["- none"]
    out += ["", "## SQL host variables", ""]
    for h in contract["host_variables"]:
        indicator = f" (indicator {', '.join(h['indicators'])})" if h["indicators"] else ""
        out.append(f"- `{h['name']}`{indicator}: {_host_text(h)}")
    if not contract["host_variables"]:
        out.append("- none")
    out += ["", "## Facade and COMMAREA DTOs (IBM offsets)", ""]
    for d in contract["dtos"]:
        out += _dto_lines(d)
    if not contract["dtos"]:
        out.append("- none")
    for title, key, lines in (
        ("## File records (every byte of each 01)", "files", _file_lines),
        ("## VSAM entities", "entities", _entity_lines),
        ("## BMS screens", "screens", _screen_lines),
    ):
        out += ["", title, ""]
        for item in contract[key]:
            out += lines(item)
        if not contract[key]:
            out.append("- none")
    out += ["", "## Byte-exact quirks (reproduced on purpose)", ""]
    for q in contract["quirks"]:
        out.append(f"- line {q['line']}: {q['title']}. `{q['text']}`. {q['keep']} (compared by case `{q['case']}`, "
                   f"`{q['witness']}`)")  # fmt: skip
    if not contract["quirks"]:
        out.append("- none curated")
    out += ["", "## Owner rulings", ""]
    out += [_ruling_line(**r) for r in contract["rulings"]]
    if not contract["rulings"]:
        out.append("- none")
    return "\n".join(out) + "\n"
