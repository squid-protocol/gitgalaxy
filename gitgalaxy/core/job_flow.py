# ==============================================================================
# GitGalaxy Core: JCL job flow -- steps, conditions, dataset dispositions (#3451)
#
# PURPOSE:
# dataset_data (#3201 / #3345) binds each step's DDs to resolved DSNs, but not
# the job FLOW: the order of steps, which run conditionally (COND=, IF / THEN /
# ELSE / ENDIF), which call a procedure, and whether a DD creates its dataset
# (DISP=NEW / MOD, a GDG `(+1)`) or reads one (SHR / OLD, `(0)`, `(-n)`). That is
# what a batch data-flow DAG is built from. One row per statement of interest:
#
#   kind  fields
#   JOB   name, cond (the JOB card's COND=)
#   STEP  step_ordinal (1-based within its job or PROC), step_name, program
#         (EXEC PGM=), proc (EXEC PROC=P / EXEC P), cond (EXEC COND=, as written),
#         parm (the text EXEC PARM= passes the program, #3624),
#         symbols (presence-keyed, #4891: {"call": the symbol values this EXEC assigns to a procedure, "defaults": the
#         PROC statement's values, on each step of that procedure}),
#         if_cond (the enclosing IF conditions: `(RC = 0)`, `NOT (RC = 0)` in an
#         ELSE, nested ones joined by ` AND `), in_proc (the PROC it belongs to)
#         if_chain (presence-keyed, #8413): the enclosing IF constructs outermost first, each [line of its IF statement,
#         its condition as written, true when the step is in its ELSE clause]; jcl_flow evaluates a construct once
#         #7065, presence-keyed: rd (EXEC RD=), parm_overrides / cond_overrides (EXEC PARM.procstep= /
#         COND.procstep= on a procedure call, [{step, parm|cond}] in coded order); on a JOB row restart
#         (the RESTART= step) and restart_checkid (its checkid); a JOB row also carries gdgbias (JOB / STEP) when coded,
#         and typrun (TYPRUN= upper-cased) when coded: IBM runs no step of a SCAN or COPY job and only delays a HOLD or
#         JCLHOLD one. Recorded only: nothing here, in jcl_flow or in the facts database acts on it
#   SET   #7065: one row per `// SET NAME=value` operand: name (the symbol), parm (its value, quotes removed),
#         in_proc, line. OUTPUT (#7065): name, step_name (the step above it, none at job level), in_proc, line,
#         output_params (the keyword names it codes); a SYSOUT row also carries output_refs (its OUTPUT= references).
#         INCLUDE: name (the MEMBER=), step_name (the step above it), in_proc, line. The member is not
#         expanded.
#   DD    step_name (the step, or for an override `//PROCSTEP.DD` the proc step),
#         dd_name, dsn (as written, generation stripped), disp (NEW / OLD / SHR /
#         MOD; NEW when a DSN is coded without DISP), generation (+1 / 0 / -1),
#         in_proc, lrecl / recfm (the record length and format the DD states, #4268; only when stated);
#         a concatenation's unnamed DDs take the name above them; #7065 presence-keyed: disp_normal / disp_abnormal
#         (DISP's second and third subparameters). A DD with no DSN that codes SPACE / UNIT / VOL is a TEMP row
#         (step_name, dd_name, in_proc, line): a system-named temporary dataset, no dsn.
#
# SCOPE AND NON-SCOPE:
#   - Extraction only, per file. Expanding an EXEC of a PROC into its steps, and
#     pairing a producing DD with the DDs of other steps / jobs that read the same
#     dataset, is the reader's (GalaxyIR.job_steps / job_dataset_flow).
#   - Scheduler dependencies (CA-7, TWS, Control-M) are not in the repository;
#     cross-job ORDER is therefore unknown, and producer -> consumer edges across
#     jobs are candidates, not a schedule.
#   - Only DDs that name a DSN are DD rows. A `SYSOUT=` DD is a SYSOUT row (step_name, dd_name, in_proc, line, and
#     `sysout`, the class, when coded); a DD DUMMY / DSN=NULLFILE is a DUMMY row (#7065). Neither has a dsn.
#     A call override that codes PATH= or SUBSYS= and names no DSN (#10086) is an UNCARRIED row with `name` "PATH",
#     "NULLPATH" (PATH=/dev/null) or "SUBSYS": it replaces the procedure's DD. NULLPATH, and a call override's bare
#     `SYSOUT=` (a SYSOUT row named "NULLSYSOUT"), leave a procedure DUMMY in place.
#     In-stream `*` DDs are not DD rows.
#     #4891: in a concatenation where some member is a DD / DUMMY / SYSOUT / TEMP row, each member that is none of
#     those (`DD *` / `DD DATA`, PATH=, SUBSYS=, any other form naming no dataset) is also an UNCARRIED row
#     (step_name, dd_name, in_proc, line), so no reader takes the rest for the whole concatenation.
#     An in-stream control deck (`DD *` / `DD DATA` named SYSIN, SYMNAMES, SORTCNTL, DFSPARM, ICETOOL's TOOLIN and its USING(xxxx) xxxxCNTL, IKJEFT01's
#     SYSTSIN, BPXBATCH's STDPARM / STDIN / STDENV, SDSF's ISFIN, #4268, #10493) is an INSTREAM row: step_name, dd_name, in_proc, line,
#     instream (the body as written); `line` is the DD statement's last physical line (the body starts on the next). An unqualified SYSUT1 of PGM=IEBGENER / ICEGENER with no operand but DLM= is an INSTREAM row too (#10492), `instream` one
#     newline-ended line per card, so a trailing blank card is kept. An unqualified in-stream data DD (or unnamed concatenation member) of any PGM= step, a utility's included, is an INSTREAM row too (#10086), `instream` card images as above; so is a call override's data DD, qualified or not (`//STEP.INFILE DD *` / `//INFILE DD *` of an EXEC PROC step outside a procedure; the program is the procedure step's, so the forge binds it only for an estate program). An operand that cannot change a card (DLM=, BLKSIZE=, BUFNO=, LRECL=80, RECFM=F|FB, bare or in DCB=; SYMBOLS= over a deck with no `&`) keeps the content; an unqualified data DD coded with any other (another LRECL= or RECFM=, a DCB referback, SYMBOLS= over a deck with `&`) is a row with no `instream` (not the "" of an empty deck): the DD is allocated, its body is not carried (#10086). A qualified one is not kept. A control deck outside a procedure whose DD codes SYMBOLS= and whose body holds `&` is likewise a row with no `instream`, a call override's included (it still replaces the procedure's deck),
#     except that a qualified (call override) one leaves a DD_STAR row: step_name, dd_name, in_proc, line (#4891). SYSTSIN's commands
#     are also read by the runs / systsin_member channel (RUN PROGRAM).
#   - Its own statement reader, bounded per statement: a DD with a dotted
#     override name (`//PRC001.FILEIN DD`) and IF / ELSE / ENDIF, which the
#     dataset reader does not keep, are read here.
# ==============================================================================
import re
from typing import Any

from gitgalaxy.standards.language_standards.identifiers import NATIONAL
from gitgalaxy.standards.vendor_catalog import JCL_UTILITIES

# `<NAME>`: a template JCL's installation placeholder (#3489 GENAPP), kept as written.
_STMT = re.compile(
    r"^//([A-Z" + NATIONAL + r"0-9@#$.<>]{0,17})[ \t]+([A-Z" + NATIONAL + r"]{2,8})(?:[ \t]+(.*))?$", re.I
)
_OPS = frozenset({"JOB", "EXEC", "DD", "PROC", "PEND", "IF", "ELSE", "ENDIF", "SET", "INCLUDE", "JCLLIB", "OUTPUT"})
_STATEMENT_LIMIT = 4000
# JCL operand names (not dict keys): named so the dead-key audit does not read them as payload keys
_KW_RESTART = "RESTART"
_KW_GDGBIAS = "GDGBIAS"
_KW_TYPRUN = "TYPRUN"
_KW_GDGORDER = "GDGORDER"
_KW_RD = "RD"
_KW_CHKPT = "CHKPT"
_KW_MEMBER = "MEMBER"
_KW_OUTPUT = "OUTPUT"
_GEN = re.compile(r"\(([+-]?[0-9]{1,3})\)$")


def _operand_field(text: str) -> str:
    """The operands up to the first blank outside apostrophes (the rest is a comment)."""
    quoted = False
    for i, ch in enumerate(text):
        if ch == "'":
            quoted = not quoted
        elif not quoted and ch in " \t":
            return text[:i]
    return text


def _output_refs(value: str | None) -> list[str]:
    """#7065: a SYSOUT DD's `OUTPUT=ref` or `OUTPUT=(ref,ref)` as written (`*.NAME`, `*.STEP.NAME`), upper-cased."""
    if not value:
        return []
    v = value.strip()
    if v.startswith("(") and v.endswith(")"):
        v = v[1:-1]
    return [x.strip().upper() for x in v.split(",") if x.strip()]


def _split(field: str) -> list[tuple[str | None, str]]:
    """Top-level `KEY=value` operands (commas inside parens / quotes kept)."""
    parts, depth, quoted, start = [], 0, False, 0
    for i, ch in enumerate(field):
        if ch == "'":
            quoted = not quoted
        elif quoted:
            continue
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            parts.append(field[start:i])
            start = i + 1
    parts.append(field[start:])
    out: list[tuple[str | None, str]] = []
    for p in parts:
        m = re.match(r"([A-Z" + NATIONAL + r"@#$][A-Z" + NATIONAL + r"0-9@#$.]{0,24})=", p, re.I)
        out.append((m.group(1).upper(), p[m.end() :]) if m else (None, p))
    return out


def _statements(code_stream: str) -> list[tuple[int, str, str, str]]:
    """(line, name, op, operands) with continuations joined; IF keeps its whole condition."""
    out: list[tuple[int, str, str, str]] = []
    pending: list | None = None
    for no, raw in enumerate(code_stream.split("\n"), 1):
        line = raw[:72].rstrip()
        # A `//*` comment -- or the empty line PRISM leaves for one -- may sit inside a
        # continued statement (CardDemo BUILDONL: DSN=...,  //* ...  //  DISP=SHR);
        # it neither ends nor joins it. In-stream data ends it.
        if not line or line.startswith("//*"):
            continue
        if not line.startswith("//"):
            if pending:
                out.append(tuple(pending))  # type: ignore[arg-type]
                pending = None
            continue
        m = _STMT.match(line)
        if m and m.group(2).upper() in _OPS:
            if pending:
                out.append(tuple(pending))  # type: ignore[arg-type]
            op = m.group(2).upper()
            rest = (m.group(3) or "").strip()
            if op == "IF":
                cond = re.split(r"[ \t]THEN\b", rest, maxsplit=1, flags=re.I)[0]
                out.append((no, m.group(1).upper(), op, " ".join(cond.split())))
                pending = None
                continue
            field = _operand_field(rest)
            pending = [no, m.group(1).upper(), op, field]
            if not field.endswith(","):
                out.append(tuple(pending))  # type: ignore[arg-type]
                pending = None
        elif pending:
            more = _operand_field(line[2:].strip())
            pending[3] = (pending[3] + more)[:_STATEMENT_LIMIT]
            if not more.endswith(","):
                out.append(tuple(pending))  # type: ignore[arg-type]
                pending = None
    if pending:
        out.append(tuple(pending))  # type: ignore[arg-type]
    return out


_INSTREAM_DD = re.compile(r"^//([^ \t]*)[ \t]+DD[ \t]+(\*|DATA)((?:,[^ \t]*)?)(?:[ \t]|$)", re.I)
_ANY_DD = re.compile(r"^//([^ \t]*)[ \t]+DD(?:[ \t]|$)", re.I)
_DLM = re.compile(r"DLM=(?:'(..)'|(..))", re.I)
# The control-statement DDs a utility reads in-stream (DFSORT: SYSIN / SYMNAMES, SORTCNTL, DFSPARM; ICETOOL: TOOLIN;
# IKJEFT01: SYSTSIN, the DSN / BIND subcommands; BPXBATCH: STDPARM, STDIN, STDENV, #4890; SDSF: ISFIN, #10493).
_CARD_COPY = frozenset({"IEBGENER", "ICEGENER"})  # #10492: their in-stream SYSUT1 is the data they copy
# #11992: the IBM and vendor utility names of gitgalaxy.standards.vendor_catalog. Which data DDs are rows does not
# depend on them (#10086: a utility's in-stream data DD is a row like any other step's).
_UTILITIES = JCL_UTILITIES
_CONTROL_DDS = frozenset(
    {"SYSIN", "SYMNAMES", "SORTCNTL", "DFSPARM", "TOOLIN", "SYSTSIN", "STDPARM", "STDIN", "STDENV", "ISFIN"}
)
# ICETOOL `USING(xxxx)` reads its operator control statements from the DD `xxxxCNTL` (xxxx is 1-4 characters).
_USING_CNTL_DD = re.compile(r"^[A-Z" + NATIONAL + r"0-9@#$]{1,4}CNTL$", re.I)


def is_control_dd(name: str | None) -> bool:
    """True when an in-stream DD called `name` (any `STEP.` qualifier ignored) carries utility control statements."""
    dd = (name or "").rsplit(".", 1)[-1].upper()
    return dd in _CONTROL_DDS or bool(_USING_CNTL_DD.match(dd))


def _dd_continuation(lines: list[str], i: int, operands: str) -> tuple[str, int]:
    """The operand text of a `DD *` statement whose operands run on: `(text, index of the first line after it)`.

    A statement whose operand field ends in `,` continues on the next `//` line that has a blank in column 3; a
    `//*` comment line between them neither ends nor joins it (as in `_statements`). `i` indexes the line after
    the DD statement's first line."""
    text = operands
    while text.endswith(",") and i < len(lines):
        line = lines[i][:72].rstrip()
        if line.startswith("//*") or not line:
            i += 1
        elif line.startswith("//") and line[2:3] in " \t":
            text += line[2:].strip().split(" ")[0].split("\t")[0]
            i += 1
        else:
            break
    return text, i


def _keeps_cards(operands: str, body: list[str]) -> bool:
    """True when no operand of a `DD *` / `DD DATA` can change its cards (#10086): DLM=, BLKSIZE=, BUFNO=, LRECL=80,
    RECFM=F|FB (bare or in DCB=), and SYMBOLS= over a deck with no `&` to substitute. IBM z/OS MVS JCL Reference,
    "DD * and DD DATA"."""

    def same(key: str | None, value: str) -> bool:
        value = value.upper()
        if key in ("BLKSIZE", "BUFNO"):
            return value.isascii() and value.isdigit()
        return (key == "LRECL" and value == "80") or (key == "RECFM" and value in ("F", "FB"))

    # A two-character delimiter may itself hold a comma or a parenthesis.
    for key, value in _split(_DLM.sub("DLM=XX", operands).removeprefix(",")):
        if key == "DCB":
            inner = value[1:-1] if value.startswith("(") and value.endswith(")") else value
            kept = all(same(*sub) for sub in _split(inner))
        elif key == "SYMBOLS":
            kept = not any("&" in card for card in body)
        else:
            kept = key == "DLM" or same(key, value) or (key is None and not value)
        if not kept:
            return False
    return True


def _asks_symbols(operands: str) -> bool:
    """True when a `DD *` / `DD DATA` codes SYMBOLS=, asking JES to substitute symbols in its data (#10086). IBM z/OS
    MVS JCL Reference, "SYMBOLS parameter"."""
    return any(key == "SYMBOLS" for key, _ in _split(_DLM.sub("DLM=XX", operands)))


def _instream_scan(
    code_stream: str, dds: frozenset[str] | None = _CONTROL_DDS, card_images: bool = False
) -> dict[int, tuple[str | None, int]]:
    """DD statement line -> (the in-stream body of a `DD *` / `DD DATA` named in `_CONTROL_DDS`, the line of the
    DD statement's last physical line) (#4268).

    `DD *` ends at `/*`, at the next `//` statement, or at its `DLM=xx` delimiter; `DD DATA` ends at `/*` (or its
    DLM) only, a `//` line being data. A DD whose operands continue on `//` lines (`//SYSIN DD *,` then
    `// DLM=ZZ`) is read with the continuation joined; the body starts after its last line.

    `card_images` (#10492) is for data, not control statements: every card is one newline-ended line (only trailing
    blanks go, a tab stays), and a DD with an operand that could change its cards (`_keeps_cards`) has body None
    (#10086)."""
    lines = code_stream.split("\n")
    out: dict[int, tuple[str | None, int]] = {}
    i = 0
    above = ""  # the name an unnamed DD (a concatenation member) takes: the DD statement above it
    while i < len(lines):
        m = _INSTREAM_DD.match(lines[i][:72])
        named = _ANY_DD.match(lines[i][:72])
        i += 1
        if named and named.group(1):
            above = named.group(1)
        if not m or (dds is not None and not is_control_dd(m.group(1) or above)):
            continue
        dd_line = i
        operands = m.group(3)  # the operand text from the comma after `*`
        if operands.endswith(","):
            operands, i = _dd_continuation(lines, i, operands)
        dlm = _DLM.search(operands)
        end = (dlm.group(1) or dlm.group(2)) if dlm else "/*"
        last = i
        body: list[str] = []
        while i < len(lines):
            if lines[i].startswith(end) or (m.group(2) == "*" and not dlm and lines[i].startswith("//")):
                break
            body.append(lines[i].rstrip(" \r") if card_images else lines[i].rstrip())
            i += 1
        if card_images:
            if i == len(lines) and body and not body[-1]:  # the member's final newline, not a card
                body.pop()
            kept = _keeps_cards(operands, body)  # else the body is read past and not kept
            out[dd_line] = ("".join(f"{card}\n" for card in body) if kept else None, last)
        else:
            out[dd_line] = ("\n".join(body).rstrip("\n"), last)
    return out


def _instream_bodies(code_stream: str, dds: frozenset[str] | None = _CONTROL_DDS) -> dict[int, str]:
    """DD statement line -> the in-stream body (see `_instream_scan`)."""
    return {k: v[0] for k, v in _instream_scan(code_stream, dds).items() if v[0] is not None}


def _disp(value: str | None) -> str | None:
    if value is None:
        return None
    v = value.strip("()").split(",")[0].strip().upper()
    return v or "NEW"  # DISP=(,CATLG) is NEW


_NORMAL_ENDS = ("KEEP", "CATLG", "DELETE", "PASS", "UNCATLG")


def _disp_normal(value: str | None) -> str | None:
    """#3622: DISP's normal-end disposition -- `(MOD,DELETE,DELETE)` -> DELETE -- or None. A `&symbol` there is kept as
    written (#10065): dropping it would read as "none coded", which has a meaning of its own."""
    if value is None:
        return None
    parts = value.strip("()").split(",")
    end = parts[1].strip().upper() if len(parts) > 1 else ""
    return end if end in _NORMAL_ENDS or "&" in end else None


def _disp_abnormal(value: str | None) -> str | None:
    """#7065: DISP's abnormal-end disposition (z/OS MVS JCL Reference, DISP) -- `(NEW,CATLG,DELETE)` -> DELETE -- or None. A `&symbol`
    there is kept as written: dropping it would read as "none coded", which applies the normal disposition."""
    if value is None:
        return None
    parts = value.strip("()").split(",")
    end = parts[2].strip().upper() if len(parts) > 2 else ""
    return end if end in _NORMAL_ENDS or "&" in end else None


# DD operands that name where the data comes from (not a system-named temporary): in-stream, a ddname, a subsystem, a z/OS UNIX path
_NOT_TEMP = frozenset({"DDNAME", "SUBSYS", "PATH", "DYNAM", "TERM"})
_TEMP_HINTS = frozenset({"SPACE", "UNIT", "VOL", "VOLUME"})


def _is_temp_dd(field: str) -> bool:
    """#7065: a DD with no DSN that codes SPACE / UNIT / VOL and is not in-stream, DDNAME, SUBSYS or PATH."""
    ops = _split(field)
    if any(k in _NOT_TEMP for k, _v in ops if k):
        return False
    if any(k is None and v.strip().upper().split(",")[0] in {"*", "DATA", "DYNAM", "TERM"} for k, v in ops):
        return False
    return any(k in _TEMP_HINTS for k, _v in ops if k)


def _generation(text: str) -> str:
    """A GDG relative generation as `+1` / `0` / `-1`."""
    n = int(text)
    return f"+{n}" if n > 0 else str(n)


_DCB_KEYS = ("LRECL", "RECFM")


def _dcb(keyed: dict[str, str]) -> dict[str, Any]:
    """#4268: the record length / format a DD states: `DCB=(LRECL=80,RECFM=FB)`, `DCB=LRECL=80`, or the bare
    `LRECL=` / `RECFM=` DD keywords (a bare one wins over the DCB subparameter). A referback to a catalogued dataset
    (`DCB=dsn`; `DCB=*.dd` is _dcb_from_referback's), a symbolic value (`&LR`) and `LRECL=0` state nothing."""
    sub: dict[str, str] = {}
    for k, v in keyed.items():
        if k == "DCB":
            sub.update({kk: vv for kk, vv in _split(v.strip().strip("()")) if kk})
    found = {**sub, **{k: v for k, v in keyed.items() if k in _DCB_KEYS}}
    out: dict[str, Any] = {}
    for key, value in found.items():
        value = value.strip().strip("()").replace(",", "").upper()
        if key == "LRECL" and value.isdigit() and int(value) > 0:
            out["lrecl"] = int(value)
        elif key == "RECFM" and re.fullmatch(r"[FVUDS]?[FVUDSBTAM]{0,5}", value):
            out["recfm"] = value
    return out


def _dcb_referback(keyed: dict[str, str]) -> list[str] | None:
    """#4268: the qualified name of the DD a `DCB=*.ddname` / `DCB=*.stepname.ddname` /
    `DCB=(*.stepname.ddname,LRECL=..)` names, as its parts, else None."""
    ref = ""
    for k, v in keyed.items():  # as _dcb reads it: the DCB operand is found by iterating, not by a constant subscript
        if k == "DCB":
            first = _split(v.strip().strip("()"))
            ref = first[0][1].strip().upper() if first and first[0][0] is None else ""
    return ref[2:].split(".") if ref.startswith("*.") and len(ref) > 2 else None


def _dcb_from_referback(
    rows: list[dict[str, Any]], keyed: dict[str, str], step: str | None, in_proc: str | None
) -> dict[str, Any]:
    """#4268: the LRECL / RECFM an earlier DD of the same scope states, which `DCB=*.[stepname.]ddname` borrows (IBM
    z/OS MVS JCL Reference, DCB parameter: the referenced DD's coded subparameters). `*.ddname` is a DD of the
    current step, `*.stepname.ddname` one of an earlier step; the nearest earlier DD of that name wins, and a chain
    resolves through the row it names. A DD that is not an earlier row of this file (no DSN, a later step, a
    procedure step `*.step.procstep.dd`) states nothing."""
    parts = _dcb_referback(keyed)
    if not parts or len(parts) > 2:
        return {}
    want_step, want_dd = (step, parts[0]) if len(parts) == 1 else (parts[0], parts[1])
    for r in reversed(rows):
        if (r["kind"] == "DD" and r["dd_name"] == want_dd and r["step_name"] == want_step
                and r["in_proc"] == in_proc):  # fmt: skip
            return {k: r[k] for k in ("lrecl", "recfm") if r.get(k)}
    return {}


def _dcb_model_dsn(keyed: dict[str, str]) -> str | None:
    """#4890: the dataset name a `DCB=dsn` / `DCB=(dsn,LRECL=..)` model names (JCL Reference, DCB parameter: the
    DCB fields of that catalogued dataset), upper-cased; None for a referback (`*.`), a
    keyword form, a symbol (`&`) or no DCB."""
    for k, v in keyed.items():
        if k == "DCB":
            first = _split(v.strip().strip("()"))
            name = first[0][1].strip().upper() if first and first[0][0] is None else ""
            if re.fullmatch(
                r"[A-Z"
                + NATIONAL
                + r"@#$][A-Z"
                + NATIONAL
                + r"0-9@#$]{0,7}(\.[A-Z"
                + NATIONAL
                + r"@#$][A-Z"
                + NATIONAL
                + r"0-9@#$]{0,7})*",
                name,
            ):
                return name
    return None


def _dcb_from_dsn(rows: list[dict[str, Any]], keyed: dict[str, str]) -> dict[str, Any]:
    """#4890: the LRECL / RECFM the job itself states for the model dataset of `DCB=dsn` on an earlier DD (the DD
    that wrote it). Every earlier DD of that dataset that states a field must state the same value: two values
    (or a DD that states none) lend nothing, so the step still names the missing length. A model the job never
    states (a dataset catalogued before the job) lends nothing."""
    model = _dcb_model_dsn(keyed)
    if not model:
        return {}
    out: dict[str, Any] = {}
    for key in ("lrecl", "recfm"):
        seen = {r[key] for r in rows if r["kind"] == "DD" and r.get("dsn") == model and r.get(key)}
        if len(seen) == 1:
            out[key] = next(iter(seen))
    return out


def _unquote(v: str) -> str:
    """An apostrophe-delimited value without its delimiters, a doubled quote made one; anything else as written."""
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    return v


def _sublist(inner: str) -> list[str]:
    """The comma-separated elements of a parenthesised operand; a comma inside apostrophes does not separate."""
    out, quoted, start = [], False, 0
    for i, ch in enumerate(inner):
        if ch == "'":
            quoted = not quoted
        elif ch == "," and not quoted:
            out.append(inner[start:i])
            start = i + 1
    out.append(inner[start:])
    return out


def _parm(value: str | None, sublist: bool = True) -> str | None:
    """#3624: the text a step's PARM= hands its program -- `'2022071800'` -> 2022071800,
    `(A,B)` -> A,B, `('A','B C')` -> A,B C -- quotes and parentheses removed (each element of a sublist on its own),
    a doubled quote made one. `sublist=False` (a SET value) reads no parenthesised list."""
    if value is None:
        return None
    v = value.strip()
    if sublist and v.startswith("(") and v.endswith(")"):
        return ",".join(_unquote(e.strip()) for e in _sublist(v[1:-1]))
    return _unquote(v)


# EXEC keywords that are parameters of the statement, not symbolic parameters of the procedure it calls
_EXEC_KEYWORDS = frozenset(
    {"PROC", "PGM", "PARM", "COND", "RD", "ACCT", "TIME", "REGION", "ADDRSPC", "DYNAMNBR", "CCSID"}
)


def _symbol_values(operands: list[tuple[str | None, str]]) -> dict[str, str]:
    """#4891: the `NAME=value` symbol assignments of a PROC statement or an EXEC that calls a procedure, as written
    apart from the enclosing apostrophes; `NAME=` is a null value, and the first of a duplicated name is kept
    (JCL Reference, duplicate symbols on EXEC / PROC)."""
    out: dict[str, str] = {}
    for k, v in operands:
        if k and "." not in k and k not in _EXEC_KEYWORDS and k not in out:
            out[k] = _parm(v, sublist=False) or ""
    return out


def _restart(value: str | None) -> tuple[str | None, str | None]:
    """#7065: JOB `RESTART=stepname` or `RESTART=(stepname,checkid)` as (step, checkid); checkid None when omitted."""
    if not value:
        return None, None
    v = value.strip()
    if v.startswith("(") and v.endswith(")"):
        v = v[1:-1]
    step, _, checkid = v.partition(",")
    return step.strip().upper() or None, checkid.strip().strip("'") or None


def _step_overrides(keyed: dict[str, str]) -> dict[str, Any]:
    """#7065: EXEC `PARM.procstep=` / `COND.procstep=` operands, in coded order, as presence-keyed
    `parm_overrides` [{step, parm}] and `cond_overrides` [{step, cond}]."""
    parms = [{"step": k[5:].upper(), "parm": _parm(v)} for k, v in keyed.items() if k.startswith("PARM.") and k[5:]]
    conds = [{"step": k[5:].upper(), "cond": v} for k, v in keyed.items() if k.startswith("COND.") and k[5:]]
    return {**({"parm_overrides": parms} if parms else {}), **({"cond_overrides": conds} if conds else {})}


# #5154: what a JCL job assembles. A step is an assembler step when it runs one of these programs (HLASM
# ASMA90 and its IEV90 alias, assembler F IEUASM / IFOX00, the older ASMAHL / ASMBLR) or calls a procedure that
# wraps it: CICS's DFHAUPLE, the HLASM cataloged procedures ASMAC / ASMACG / ASMACL / ASMACLG and the assembler F
# ones ASMFC / ASMFCG / ASMFCL / ASMFCLG (ASSUMED names: the manual page was not read offline).
ASSEMBLER_PROGRAMS = frozenset({"ASMA90", "IEV90", "IEUASM", "IFOX00", "ASMAHL", "ASMBLR"})
ASSEMBLER_PROCS = frozenset(
    {"DFHAUPLE", "ASMAC", "ASMACG", "ASMACL", "ASMACLG", "ASMFC", "ASMFCG", "ASMFCL", "ASMFCLG"}
)


def _assembler_kind(operands: str) -> str | None:
    """ "pgm" for `EXEC PGM=<assembler>`, "proc" for a call of an assembler procedure, else None."""
    first = operands.split(",", 1)[0].strip().upper()
    if first.startswith("PGM="):
        return "pgm" if first[4:] in ASSEMBLER_PROGRAMS else None
    return "proc" if first.removeprefix("PROC=") in ASSEMBLER_PROCS else None


def jcl_assembler_instream(code_stream: str) -> str:
    """The in-stream source an assembler step of a job reads, every other line blanked (#5154).

    Same number of lines as the job, so a row found in the result keeps its line in the job. Kept: the
    `DD *` / `DD DATA` body of the SYSIN of a step that runs an assembler (and of the unnamed DDs concatenated
    after it), and every in-stream override DD of a step that calls an assembler procedure (DFHAUPLE's
    `COPY.SYSUT1`, `ASSEM.SYSIN`). Not kept: a deck of any other step (an IEBGENER copy writes a member, it does
    not assemble it), however the job's other steps run."""
    if not code_stream or "//" not in code_stream:
        return ""
    bodies = _instream_bodies(code_stream, None)
    out = [""] * len(code_stream.split("\n"))
    kind: str | None = None
    sysin = False
    for no, name, op, operands in _statements(code_stream):
        if op in ("JOB", "PROC", "PEND"):
            kind, sysin = None, False
        elif op == "EXEC":
            kind, sysin = _assembler_kind(operands), False
        elif op == "DD" and kind:
            if name.rsplit(".", 1)[-1] == "SYSIN":
                sysin = True
            elif name:
                sysin = False
            if no in bodies and (kind == "proc" or sysin):
                for k, text in enumerate(bodies[no].split("\n")):
                    out[no + k] = text
    return "\n".join(out)


def _mark_uncarried(rows: list[dict[str, Any]], concats: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """#4891: `rows` plus an UNCARRIED row, in line order, for each member of a concatenation that has no row naming
    what it binds (#10086: a concatenation of such members alone is marked too, not only one mixed with a dataset).
    A DD_DISP row is a procedure override, not such a member."""
    carried = {r["line"] for r in rows if r["kind"] in ("DD", "DUMMY", "SYSOUT", "TEMP", "UNCARRIED")}
    overrides = {r["line"] for r in rows if r["kind"] == "DD_DISP"}
    marks = [
        m
        for group in concats
        if len(group) > 1
        for m in group
        if m["dd_name"] and m["line"] not in carried and m["line"] not in overrides
    ]
    return sorted([*rows, *marks], key=lambda r: r["line"]) if marks else rows


def jcl_job_flow(code_stream: str) -> list[dict[str, Any]]:
    """The job flow of one JCL file (see the module header)."""
    if not code_stream or "//" not in code_stream:
        return []
    rows: list[dict[str, Any]] = []
    blank = {
        "kind": None,
        "name": None,
        "step_ordinal": None,
        "step_name": None,
        "program": None,
        "proc": None,
        "cond": None,
        "if_cond": None,
        "in_proc": None,
        "dd_name": None,
        "dsn": None,
        "disp": None,
        "generation": None,
        "line": 0,
    }
    in_proc: str | None = None
    defaults: dict[str, str] = {}  # #4891: the open PROC statement's symbol defaults
    ordinal = 0
    step: str | None = None
    last_dd: str | None = None
    last_dd_step: str | None = None
    ifs: list[str] = []
    if_meta: list[list[Any]] = []  # per open IF construct: [its line, the condition as written, in its ELSE clause]
    bodies = _instream_scan(code_stream)
    cards = _instream_scan(code_stream, None, card_images=True)  # #10492
    step_program = ""
    concats: list[list[dict[str, Any]]] = []  # one per named DD: the mark each of its statements would need
    for line, name, op, field in _statements(code_stream):
        if op == "JOB":
            job_ops = dict(_split(field))
            restart_step, restart_checkid = _restart(job_ops.get(_KW_RESTART))
            rows.append(
                dict(
                    blank,
                    kind="JOB",
                    name=name or None,
                    cond=job_ops.get("COND"),
                    line=line,
                    **({"restart": restart_step} if restart_step else {}),
                    **({"restart_checkid": restart_checkid} if restart_checkid else {}),
                    **({"gdgbias": job_ops[_KW_GDGBIAS].upper()} if job_ops.get(_KW_GDGBIAS) else {}),
                    **({"typrun": job_ops[_KW_TYPRUN].upper()} if job_ops.get(_KW_TYPRUN) else {}),
                )
            )
            in_proc, ordinal, step, defaults = None, 0, None, {}
            step_program = ""
            # #10008: nothing of the job above reaches this one: no open IF, no DD to concatenate onto
            last_dd, last_dd_step, ifs, if_meta = None, None, [], []
        elif op == "PROC":
            in_proc, ordinal, step = (name or "PROC"), 0, None
            step_program = ""
            defaults = _symbol_values(_split(field))
        elif op == "PEND":
            in_proc, ordinal, step, defaults = None, 0, None, {}
            step_program = ""
        elif op == "IF":
            ifs.append(field)
            if_meta.append([line, field, False])
        elif op == "ELSE" and ifs:
            ifs[-1] = f"NOT {ifs[-1]}"
            if_meta[-1][2] = True
        elif op == "ENDIF" and ifs:
            ifs.pop()
            if_meta.pop()
        elif op == "SET":
            # #7065: z/OS MVS JCL Reference, SET: one symbol per NAME=value operand, in coded order
            rows.extend(
                dict(blank, kind="SET", name=k, parm=_parm(v, sublist=False), in_proc=in_proc, line=line)
                for k, v in _split(field)
                if k
            )
        elif op == "OUTPUT":
            # #7065: z/OS MVS JCL Reference, OUTPUT: step_name is the step above it (None at job level); output_params
            # are the keyword names it codes, in coded order
            params = [k for k, _v in _split(field) if k]
            rows.append(
                dict(
                    blank,
                    kind="OUTPUT",
                    name=name or None,
                    step_name=step,
                    in_proc=in_proc,
                    line=line,
                    **({"output_params": params} if params else {}),
                )
            )
        elif op == "INCLUDE":
            member = next((v.strip().upper() for k, v in _split(field) if k == _KW_MEMBER), None)
            if member:
                rows.append(dict(blank, kind="INCLUDE", name=member, step_name=step, in_proc=in_proc, line=line))
        elif op == "EXEC":
            exec_ops = _split(field)
            keyed = {k: v for k, v in exec_ops if k}
            program = keyed.get("PGM")
            step_program = (program or "").upper()
            proc = keyed.get("PROC") or (
                next((v for k, v in exec_ops if k is None and v), None) if not program else None
            )
            ordinal += 1
            step = name or None
            # #4891: presence-keyed -- what a procedure call assigns, and what the enclosing PROC statement defaults
            symbols = {
                **({"call": c} if proc and (c := _symbol_values(exec_ops)) else {}),
                **({"defaults": defaults} if in_proc and defaults else {}),
            }
            last_dd = None
            last_dd_step = None
            rows.append(
                dict(
                    blank,
                    kind="STEP",
                    step_ordinal=ordinal,
                    step_name=step,
                    program=program.upper() if program else None,
                    proc=proc.upper() if proc else None,
                    cond=keyed.get("COND"),
                    parm=_parm(keyed.get("PARM")),  # #3624
                    if_cond=" AND ".join(ifs) or None,
                    in_proc=in_proc,
                    line=line,
                    # #7065: presence-keyed RD= and the per-proc-step overrides PARM.step= / COND.step=
                    **({"if_chain": [list(m) for m in if_meta]} if if_meta else {}),
                    **({"rd": keyed[_KW_RD].strip()} if keyed.get(_KW_RD) else {}),
                    **_step_overrides(keyed),
                    **({"symbols": symbols} if symbols else {}),
                )
            )
        elif op == "DD":
            dd_step, dd_name = step, name
            if "." in name:
                dd_step, dd_name = name.split(".", 1)
            if dd_name:
                last_dd, last_dd_step = dd_name, dd_step
            else:
                # An unnamed DD concatenates onto the DD above it: same ddname AND the same (possibly
                # qualified) step, so a continuation of `//PRE.SYSIN` is PRE's, not the EXEC step's.
                dd_name = last_dd or ""
                dd_step = last_dd_step or dd_step
            if name or not concats:
                concats.append([])
            concats[-1].append(
                dict(blank, kind="UNCARRIED", step_name=dd_step, dd_name=dd_name or None, in_proc=in_proc, line=line)
            )
            deck = bodies.get(line)
            if name.upper() == "SYSUT1" and step_program in _CARD_COPY:
                deck = cards.get(line)
            elif (
                deck is None
                and dd_name  # an unnamed member of a concatenation takes the name above it
                # a call override's target program is the procedure step's, known only to the IR: keep the deck, qualified
                # or not (#10086: with no procstepname it is the procedure step IBM gives it, not nothing)
                and ((step_program and "." not in name) or (not step_program and not in_proc))
            ):
                deck = cards.get(line)  # #10086: any step's data DD (or a call override's), card images
            # #10086: a control deck IBM would substitute symbols in is not carried as written. A procedure's keeps its
            # body: job_sysin marks it `symbolic`.
            unsubstituted = False
            if not in_proc and deck and deck[0] and "&" in deck[0] and _asks_symbols(field):
                unsubstituted, deck = True, (None, deck[1])
            # a call override whose body is not kept stays a DD_STAR row (below), not an INSTREAM one; an unsubstituted
            # control deck stays INSTREAM, so the procedure's own deck does not run in its place
            if deck is not None and (
                deck[0] is not None or "." not in name or unsubstituted
            ):  # #4268: presence-keyed kind; no existing reader looks at it
                rows.append(
                    dict(
                        blank,
                        kind="INSTREAM",
                        step_name=dd_step,
                        dd_name=dd_name or None,
                        in_proc=in_proc,
                        line=deck[1],  # the DD's last physical line: the body starts on the next
                        instream=deck[0],
                    )
                )
                continue
            keyed = {k: v for k, v in _split(field) if k}
            dsn = keyed.get("DSN") or keyed.get("DSNAME")
            # #7065: a DD that moves no dataset is its own presence-keyed kind (no DSN, so the DD readers skip it).
            # z/OS MVS JCL Reference, DSNAME: NULLFILE has "the same effect as coding the DD DUMMY parameter".
            if (dsn or "").upper() == "NULLFILE" or any(
                k is None and v.strip().upper() == "DUMMY" for k, v in _split(field)
            ):
                rows.append(
                    dict(blank, kind="DUMMY", step_name=dd_step, dd_name=dd_name or None, in_proc=in_proc, line=line)
                )
                continue
            sysout = next((v for k, v in _split(field) if k == "SYSOUT"), None)
            # #10086: a call override (a named DD after an EXEC of a procedure) by PATH= or SUBSYS= takes the place of
            # the procedure DD's source (JCL Reference, DD DUMMY "Relationship to other control statements"), so it is
            # an UNCARRIED row the merge can see, its `name` saying which. PATH=/dev/null does not nullify a DUMMY.
            override = bool(name) and bool(dd_step) and not step_program
            if override and not dsn and ("PATH" in keyed or "SUBSYS" in keyed):
                which = "SUBSYS" if "SUBSYS" in keyed else "PATH"
                if keyed.get("PATH", "").strip().strip("'") == "/dev/null":
                    which = "NULLPATH"
                rows.append(
                    dict(
                        blank,
                        kind="UNCARRIED",
                        name=which,
                        step_name=dd_step,
                        dd_name=dd_name or None,
                        in_proc=in_proc,
                        line=line,
                    )
                )
                continue
            if not dsn and sysout is not None:
                # SYSOUT=class or SYSOUT=(class,writer,form): the class is the first element, None when omitted
                cls = sysout.strip().lstrip("(").split(",")[0].rstrip(")").strip()
                rows.append(
                    dict(
                        blank,
                        kind="SYSOUT",
                        # #10086: an override's `SYSOUT=` with no value does not nullify a procedure DUMMY
                        name="NULLSYSOUT" if override and not sysout.strip() else None,
                        step_name=dd_step,
                        dd_name=dd_name or None,
                        in_proc=in_proc,
                        line=line,
                        **({"sysout": cls} if cls else {}),
                        **({"output_refs": refs} if (refs := _output_refs(keyed.get(_KW_OUTPUT))) else {}),
                    )
                )
                continue
            if not dsn:
                # #7065: a DD that asks for space or a unit and names no dataset is a system-named temporary
                if _is_temp_dd(field):
                    # #10086: presence-keyed DISP of the temporary (a DD that codes none keeps the old row shape)
                    rows.append(
                        dict(
                            blank,
                            kind="TEMP",
                            step_name=dd_step,
                            dd_name=dd_name or None,
                            in_proc=in_proc,
                            line=line,
                            **({"disp": d} if (d := _disp(keyed.get("DISP"))) else {}),
                            **({"disp_normal": n} if (n := _disp_normal(keyed.get("DISP"))) else {}),
                            **({"disp_abnormal": n} if (n := _disp_abnormal(keyed.get("DISP"))) else {}),
                        )
                    )
                elif "." in name and any(k is None and v.strip().upper() in ("*", "DATA") for k, v in _split(field)):
                    # #4891: a call override with in-stream data whose body is not kept (not a control DD). Presence-keyed
                    # on qualified names; only the forged job's override refusal reads it
                    rows.append(
                        dict(
                            blank,
                            kind="DD_STAR",
                            step_name=dd_step,
                            dd_name=dd_name or None,
                            in_proc=in_proc,
                            line=line,
                        )
                    )
                elif "." in name and keyed.get("DISP"):
                    # #8413: a call override that codes only a DISP (JCL Reference pp. 28-29: it merges into the
                    # procedure's DD); presence-keyed on qualified names, so no other DD changes shape
                    rows.append(
                        dict(
                            blank,
                            kind="DD_DISP",
                            step_name=dd_step,
                            dd_name=dd_name or None,
                            in_proc=in_proc,
                            line=line,
                            disp=_disp(keyed.get("DISP")) or "NEW",
                            **({"disp_normal": n} if (n := _disp_normal(keyed.get("DISP"))) else {}),
                            **({"disp_abnormal": n} if (n := _disp_abnormal(keyed.get("DISP"))) else {}),
                        )
                    )
                continue
            dsn = dsn.upper()
            gen = _GEN.search(dsn)
            if gen:
                dsn = dsn[: gen.start()]
            disp = _disp(keyed.get("DISP")) or "NEW"
            normal = _disp_normal(keyed.get("DISP"))
            abnormal = _disp_abnormal(keyed.get("DISP"))
            rows.append(
                dict(
                    blank,
                    kind="DD",
                    step_name=dd_step,
                    dd_name=dd_name or None,
                    dsn=dsn,
                    disp=disp,
                    generation=_generation(gen.group(1)) if gen else None,
                    in_proc=in_proc,
                    line=line,
                    # #3622: presence-keyed -- a DD without a normal-end disposition keeps its pre-#3622 shape
                    **({"disp_normal": normal} if normal else {}),
                    # #7065: presence-keyed abnormal-end disposition (the third DISP subparameter)
                    **({"disp_abnormal": abnormal} if abnormal else {}),
                    # #4268: presence-keyed lrecl / recfm; what the DD codes wins over what its referback lends
                    **{
                        **_dcb_from_dsn(rows, keyed),
                        **_dcb_from_referback(rows, keyed, dd_step, in_proc),
                        **_dcb(keyed),
                    },
                    # #8413: presence-keyed on a qualified (call override) DD: which of DISP it codes, for the merge
                    **({"disp_coded": True} if "." in name and keyed.get("DISP") else {}),
                    # #8413: presence-keyed GDGORDER of a whole-group (GDG ALL) read
                    **({"gdgorder": keyed[_KW_GDGORDER].upper()} if keyed.get(_KW_GDGORDER) else {}),
                    # #4891: presence-keyed CHKPT= (checkpoint at end of volume), as written
                    **({"chkpt": keyed[_KW_CHKPT].strip().upper()} if keyed.get(_KW_CHKPT) else {}),
                )
            )
    return _mark_uncarried(rows, concats)
