"""
#3754: CICS online programs in the equivalence harness -- the COBOL side.

A CICS program cannot run under GnuCOBOL as written: EXEC CICS needs a translator and a
runtime. This module is both, for the harness:

* `translate` rewrites each EXEC CICS block into CALLs to a stub runtime
  (tests/equivalence/cics/ggcics.c), per command the way IBM's translator does -- it
  knows commands, never programs. DFHRESP(x) becomes its number; the EIB is an EXTERNAL
  block (tests/equivalence/cics/DFHEIBLK.cpy) the driver fills; the COMMAREA arrives
  through LINKAGE as CICS passes it; RETURN / XCTL / ABEND end the task. A command the
  translator does not know is an error naming it, never a silent skip.
* `stub_files` builds the stub's file table from the ENGINE's facts, not a hand-written
  list: each CICS file the program uses (cics_file_lineage) -> its CSD DSNAME -> the
  IDCAMS DEFINE that keys it (a PATH through its AIX to the base cluster's records).
* `run_cobol_cics` runs each scenario of a case -- a COMMAREA, the key pressed (EIBAID),
  the map input -- as one task, and returns what it did: every event in order, each
  screen it sent (field by field), the COMMAREA and TRANSID it returned, the program it
  XCTLed to.

Scenario outputs are decoded through the copybook layouts (equivalence.layout_fields),
so the Java side can be compared field by field (see equivalence_java).
"""

from __future__ import annotations

import functools
import json
import re
import shutil
from decimal import Decimal
from pathlib import Path
from typing import Any
from collections.abc import Iterator

import cobol_coverage as cov  # #4023
import equivalence_common as common
import equivalence_cics_compare as cics_compare  # #5274: the event comparison
import equivalence_cics_conditions as cics_conditions  # #5274: the conditions / handlers family
import equivalence_cics_containers as cics_containers  # #5274: the channels / containers family
import equivalence_cics_counters as cics_counters  # #5274: the named counter family
import equivalence_cics_faults as cics_faults  # #5274: the fault-injection planner
import equivalence_cics_filecontrol as cics_filecontrol  # #5274: the file control family
import equivalence_cics_pointer  # #6839 (X47): the oracle lowering of a POINTER numeric view
import equivalence_cics_program as cics_program  # #5274: the program control family
import equivalence_cics_storage as cics_storage  # #5274: the storage family
import equivalence_cics_system as cics_system  # #5274: the remaining services
import equivalence_cics_taskcontrol as cics_taskcontrol  # #5274: the task / interval control family
import equivalence_cics_tdqueue as cics_tdqueue  # #5274: the transient data family
import equivalence_cics_tempstorage as cics_tempstorage  # #5274: the temporary storage family
import equivalence_cics_terminal as cics_terminal  # #5274: the terminal family
import equivalence_cics_web as cics_web  # #5274: the web / HTTP / TCP/IP family
import equivalence_db2
import equivalence_ims  # #5278
import equivalence_inputs  # #3804
import equivalence_mq  # #4892
import equivalence_oracle
import equivalence_sql

from gitgalaxy.standards.cics.commands import COMMANDS as SPEC
from gitgalaxy.standards.cics.eib import EIB_FACTS, TASKN_MAX
from gitgalaxy.standards.cics.commands import whole_refusal
from gitgalaxy.standards.cics.commands.shared import BOTH_FORMS
from gitgalaxy.standards.cics.commands.shared import NEEDS_ARGUMENT  # noqa: F401  # the families read it as ec.NEEDS_ARGUMENT
from gitgalaxy.standards.cics.commands.terminal import MAP_OPTIONS
from gitgalaxy.standards.cics.model import GroupKind
from gitgalaxy.standards.cics.resp import DFHRESP as SPEC_DFHRESP
from gitgalaxy.tools.cobol_to_java.det.cvda import CVDA  # #4415: DFHVALUE(name), IBM's CVDA numbers

# Public names the tests and the runners reach through this module live in the family modules (#5274). They are
# resolved on first use (PEP 562), not copied at import: a family module imports this one, so a copy made while it is
# half-initialised is the py/unsafe-cyclic-import (#7153). Inside this file call `cics_<family>.<name>` directly.
_FAMILY_NAMES: dict[str, Any] = {
    "cobol_events": cics_compare,
    "_link_as_compared": cics_compare,
    "_STATE_EVENTS": cics_compare,
    "executed_commands": cics_compare,
    "linked_result": cics_compare,
    "_same": cics_compare,
    "_same_commarea": cics_compare,
    "compare_events": cics_compare,
    "UNNAMED_IN_A_DTO": cics_compare,
    "handler_labels": cics_conditions,
    "check_child_faults": cics_faults,
    "fault_lines": cics_faults,
    "dli_fault_lines": cics_faults,
    "enq_fault_key": cics_faults,
    "FAULT_COMMANDS": cics_faults,
    "UI_FAULT_CONDITIONS": cics_faults,
    "FILE_FAULT_CONDITIONS": cics_faults,
    "LINK_REFUSED_CONDITIONS": cics_faults,
    "ts_seed": cics_tempstorage,
    "java_ts_as_compared": cics_tempstorage,
    "java_start_as_compared": cics_taskcontrol,
    "java_retrieve_as_compared": cics_taskcontrol,
    "_cobol_retrieve": cics_taskcontrol,
    "http_peers": cics_web,
    "http_peers_cfg": cics_web,
    "http_request": cics_web,
    "http_request_cfg": cics_web,
    "tcpip": cics_web,
    "tcpip_cfg": cics_web,
    "_cobol_web": cics_web,
    "_cobol_web_open": cics_web,
    "_cobol_web_send": cics_web,
    "_cobol_web_header": cics_web,
    "_getmain": cics_storage,
    "_freemain": cics_storage,
    "_address": cics_storage,
    "_load": cics_storage,
}

# The stub translator's families (#5274): `_translate_command` asks each `command` in turn and the first that answers
# with lines wins. A new command goes in its family's `command`, so a slice leaves this file alone; a new family is one
# line here. The order is the dispatch order: file control first, then a counter before a container (GET, DELETE, QUERY).
_COMMAND_FAMILIES = (
    cics_filecontrol,
    cics_taskcontrol,
    cics_counters,
    cics_system,
    cics_web,
    cics_storage,
    cics_tdqueue,
    cics_terminal,
    cics_tempstorage,
    cics_program,
    cics_conditions,
    cics_containers,
)


def __getattr__(name: str) -> Any:
    family = _FAMILY_NAMES.get(name)
    if family is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(family, name)


STUB = common.CASES / "cics"
LE_MODELS = common.CASES / "le"  # Language Environment service models (CEEDAYS) a CALLed subprogram may use

# The documented CICS response codes (DFHRESP) the translator replaces by number: the CICS command spec's
# (gitgalaxy/standards/cics, #4270 spec PR 3), the det translator's own table.
DFHRESP: dict[str, int] = dict(SPEC_DFHRESP)

_EXEC = re.compile(r"\bEXEC\s+(?:CICS|DLI)\b", re.I)
_DLI_TAG = "\0DLI "  # (#5278) an EXEC DLI block's body, as _exec_blocks yields it
_END_EXEC = re.compile(r"\bEND-EXEC\b", re.I)
_DFHRESP = re.compile(r"\bDFHRESP\s*\(\s*([A-Z0-9]+)\s*\)", re.I)
_DFHVALUE = re.compile(r"\bDFHVALUE\s*\(\s*([A-Z0-9]+)\s*\)", re.I)  # #4415: a CVDA, the number IBM gives it
_AREA_B = " " * 11  # columns 1-11: sequence area, indicator, Area A


class Unsupported(Exception):
    """A CICS command, or option, the harness does not model yet. `features` names each one
    (`LINK`, `READQ TS`, `HANDLE CONDITION`, `READ GENERIC`, ...) so a caller can count them
    (#3989: the CICS crucible runner reports cells as `unsupported: <feature>`)."""

    def __init__(self, message: str, features: list[str] | None = None) -> None:
        super().__init__(message)
        self.features = list(features) if features else [message]


# ---- #4270 spec PR 3: options, refusals and their reasons from the CICS command spec -------------------------------
# A command's options are its spec entry's (gitgalaxy/standards/cics), the det translator's own: the stub refuses
# every option the translator refuses, by name and with the same message (SPEC[key].refusal_message) -- an allow-list,
# so an option in neither of the entry's tables (a typo, an IBM option nobody modelled) is refused, never ignored.
# On top of that, the few options the translator honours and the stub runtime does not model yet are refused as the
# stub's own (_stub_only). The feature names (`READ GENERIC`, `START SYSID`, ...) are the harness's, as before.


def _check_spec(key: str, opts: dict[str, str | None], words: tuple[str, ...], features: Any = None) -> None:
    """Refuse the options of `opts` (the verb words `words` aside) that command `key`'s spec entry does not honour,
    as the translator does. `features(bad)` names them (default: `KEY OPTION` each)."""
    bad = [o for o in opts if o not in words and o not in SPEC[key].options]
    if bad:
        raise Unsupported(SPEC[key].refusal_message(bad), features(bad) if features else [f"{key} {o}" for o in bad])


def _rule(key: str, kind: GroupKind, option: str, *parts: str) -> str:
    """The message of command `key`'s option rule (its spec Group), as the translator words it."""
    return SPEC[key].group(kind, option).msg.format(*parts)


def _one_of(key: str, opts: dict[str, str | None], name: str, alt: str) -> str | None:
    """LENGTH / FLENGTH (MAXLENGTH / MAXFLENGTH): the argument of either form, None when neither is given; both
    refused, as the translator refuses them (its _one_of)."""
    if name in opts and alt in opts:
        raise Unsupported(BOTH_FORMS.format(name, alt), [key])
    return opts.get(name) or opts.get(alt)


def _stub_only(feature: str) -> Unsupported:
    """An option the det translator honours and the stub runtime (tests/equivalence/cics/ggcics.c) does not model."""
    return Unsupported(f"{feature}: not modelled by the stub runtime", [feature])


# #3989: the second word that makes a command a different feature (READQ TS vs READQ TD).
_SUBVERBS = {"TS", "TD", "CONDITION", "AID", "ABEND", "HANDLE", "MAP", "TEXT", "CONTROL", "CHILD", "ANY"}


def _feature(pairs: list[tuple[str, str | None]]) -> str:
    """The command a body is, as a feature name: `LINK`, `READQ TS`, `HANDLE CONDITION`,
    `RECEIVE` (terminal input) vs `RECEIVE MAP`, `ASSIGN ABCODE`."""
    verb = pairs[0][0]
    second = pairs[1][0] if len(pairs) > 1 else None
    if verb == "ASSIGN" and second:
        return f"ASSIGN {second}"
    if verb == "RECEIVE":
        return "RECEIVE MAP" if any(n == "MAP" for n, _ in pairs) else "RECEIVE"
    return f"{verb} {second}" if second in _SUBVERBS else verb


def _options(text: str) -> list[tuple[str, str | None]]:
    """EXEC CICS body -> [(OPTION, value or None)], values paren-balanced and quote-aware."""
    out, i, n = [], 0, len(text)
    while i < n:
        if text[i].isspace():
            i += 1
            continue
        m = re.match(r"[A-Z0-9-]+", text[i:], re.I)
        if not m:
            raise Unsupported(f"cannot read EXEC CICS options at {text[i : i + 30]!r}")
        name, i = m.group(0).upper(), i + m.end()
        while i < n and text[i].isspace():
            i += 1
        value = None
        if i < n and text[i] == "(":
            depth, j, quote = 0, i, None
            while j < n:
                c = text[j]
                if quote:
                    quote = None if c == quote else quote
                elif c in "'\"":
                    quote = c
                elif c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            value, i = " ".join(text[i + 1 : j].split()), j + 1
        out.append((name, value))
    return out


def _name(operand: str | None, into: str) -> str:
    return f"MOVE {operand} TO {into}" if operand else f"MOVE SPACES TO {into}"


def _call(entry: str, args: list[str]) -> list[str]:
    """`CALL 'entry' USING GG-CICS args...`, one argument per line (they can be long)."""
    return [f"CALL '{entry}' USING GG-CICS"] + [f"    {a}" for a in args]


def _transfer(labels: list[str] | None) -> list[str]:
    """#4003: GO TO the label the stub chose (GG-GOTO, 1-based into the program's HANDLE labels),
    the way IBM's translator follows a HANDLE with GO TO ... DEPENDING ON DFHEIGDI; any other value
    falls through."""
    if not labels:
        return []
    return ["GO TO"] + [f"    {label}" for label in labels] + ["    DEPENDING ON GG-GOTO"]


def _map_abend(labels: list[str] | None) -> list[str]:
    """#4270 (X31): after SEND MAP / RECEIVE MAP, the ABM0 abend the stub raises for a map its mapset does not hold
    (GGCSMAP / GGCRECV): the HANDLE ABEND exit's label, or leave the program (GG-GOTO -1); else it falls through."""
    return _transfer(labels) + ["IF GG-GOTO < 0", "    GOBACK", "END-IF"]


def _resp(opts: dict[str, str | None], can_fail: bool, labels: list[str] | None = None) -> list[str]:
    """After a command: the EIB's RESP fields, the program's RESP / RESP2, or -- when it tests
    neither and does not say NOHANDLE (which suspend every HANDLE, IBM: "The HANDLE CONDITION
    command is temporarily deactivated by the NOHANDLE or RESP option") -- the condition's
    handling (#4003, GGCCOND): IGNOREd, a HANDLE CONDITION label or the ERROR label (a GO TO), or
    the default action, an abend (whose exit may be a label here; GG-GOTO -1 leaves the program)."""
    lines = ["MOVE GG-RESP TO EIBRESP", "MOVE GG-RESP2 TO EIBRESP2"]
    if opts.get("RESP"):
        lines.append(f"MOVE GG-RESP TO {opts['RESP']}")
    if opts.get("RESP2"):
        lines.append(f"MOVE GG-RESP2 TO {opts['RESP2']}")
    if can_fail and not opts.get("RESP") and "NOHANDLE" not in opts:
        lines += (["IF GG-RESP NOT = 0", "    CALL 'GGCCOND' USING GG-CICS"]
                  + [f"    {ln}" for ln in _transfer(labels)]
                  + ["    IF GG-GOTO < 0", "        GOBACK", "    END-IF", "END-IF"])  # fmt: skip
    return lines


def _literal(value: str) -> str | None:
    m = re.fullmatch(r"'([^']*)'|\"([^\"]*)\"", value or "")
    return (m.group(1) if m.group(1) is not None else m.group(2)) if m else None


def _cfg_flags(case: dict[str, Any], f: dict[str, Any]) -> str:
    """files.cfg's sixth column: the file's flags, comma-separated -- NONE (RECOVERY(NONE)) and ESDS (#4213)."""
    flags = (["NONE"] if _recovery(case, f) else []) + (
        [f["organization"]] if f.get("organization") in ("ESDS", "RRDS") else []
    )
    flags += ["VAR"] if variable_file(case, f["base"]) else []  # #6839: records keep their own lengths
    return " " + ",".join(flags) if flags else ""


def _recovery(case: dict[str, Any], f: dict[str, Any]) -> str:
    """files.cfg's sixth column: " NONE" for a file whose dataset the case says the CSD defines RECOVERY(NONE)
    (`"recovery": "NONE"`, a deployment fact with its `why`): CICS does not back out its changes."""
    spec = case.get("datasets", {}).get(f["base"]) or {}
    return " NONE" if str(spec.get("recovery", "")).upper() == "NONE" else ""


def non_recoverable_files(case: dict[str, Any], files: list[dict[str, Any]]) -> list[str]:
    """The CICS files whose changes survive a backout (RECOVERY(NONE))."""
    return sorted({f["file"] for f in files if _recovery(case, f)})


def _counters(case: dict[str, Any], sc: dict[str, Any]) -> dict[str, int]:
    """The named counters a scenario's region has ("POOL/NAME": the next value): the scenario's, else the case's."""
    return dict(sc["counters"] if "counters" in sc else case.get("counters") or {})


def urimaps(case: dict[str, Any], sc: dict[str, Any]) -> list[list[str]] | None:
    """#4270 zECS (X32): the URIMAP definitions installed in the region, in the order INQUIRE URIMAP's browse returns
    them -- the scenario's "urimaps", else the case's: [[NAME, TRANSACTION ("" for none), PATH], ...], stated on both
    sides as the cics-crucible runner states a case CSD's (the stub's $GGCICS_URIMAPS, CicsTask.withUrimaps).
    Unstated, None: both runtimes refuse INQUIRE URIMAP by name."""
    defs = sc.get("urimaps", case.get("urimaps"))
    if defs is None:
        return None
    ok = isinstance(defs, list) and all(
        isinstance(d, list) and len(d) == 3 and all(isinstance(x, str) for x in d)
        and d[0] and d[2] and not any(c.isspace() for x in d for c in x) and len(d[0]) <= 8 and len(d[1]) <= 4
        for d in defs)  # fmt: skip
    if not ok:
        raise Unsupported(f'scenario {sc.get("name")}: "urimaps" lists [NAME (1-8), TRANSACTION (0-4), PATH] '
                          "without blanks", ["INQUIRE URIMAP"])  # fmt: skip
    return defs


def mapsets_env(case: dict[str, Any]) -> str:
    """#4270 (X31) / #5076: the case's "maps" ({MAP: {"mapset": MAPSET}}, as a cics-crucible case states them) as the stub's
    $GGCICS_MAPSETS (`MAPSET=MAP,MAP;MAPSET=MAP`), so a SEND MAP / RECEIVE MAP for a map its mapset does not hold abends
    ABM0 on the COBOL side as the det port's translation already does (BNK1CCS's CLEAR: SEND MAP('BNK1CCM'), the
    mapset's name). Unstated, a mapset is not checked."""
    held: dict[str, list[str]] = {}
    for m, spec in sorted(case["maps"].items()):
        held.setdefault(spec["mapset"], []).append(m)
    return ";".join(f"{ms}={','.join(maps)}" for ms, maps in sorted(held.items()))


def doctemplates(case: dict[str, Any], sc: dict[str, Any]) -> dict[str, str] | None:
    """#4769 zECS (X33): the DOCTEMPLATE definitions installed in the region -- the scenario's "doctemplates", else the
    case's: {NAME (1-48, no blanks): the text the template yields}, stated on both sides (the stub's
    $GGCICS_DOCTEMPLATES, CicsTask.withDoctemplates). A case states each template's text as the document holds it
    (the definition's APPENDCRLF / TYPE applied). Unstated, None: both runtimes refuse a DOCUMENT CREATE TEMPLATE."""
    defs = sc.get("doctemplates", case.get("doctemplates"))
    if defs is None:
        return None
    ok = isinstance(defs, dict) and all(
        isinstance(n, str) and isinstance(t, str) and 0 < len(n) <= 48 and not any(c.isspace() for c in n)
        for n, t in defs.items())  # fmt: skip
    if not ok:
        raise Unsupported(f'scenario {sc.get("name")}: "doctemplates" maps a template name (1-48, no blanks) to its '
                          "text", ["DOCUMENT CREATE"])  # fmt: skip
    return defs


_SCENARIO_CLOCK = re.compile(r"\d{4}/\d\d/\d\d \d\d:\d\d:\d\d\.\d\d")


def scenario_transid(case: dict[str, Any], sc: dict[str, Any]) -> str:
    """#6072: the task's transaction id (EIBTRNID) -- the scenario's "transid", else the case's: a sibling scenario that
    enters the program under another transaction (a program that branches on EIBTRNID) needs one the case's never is.
    Stated on both sides: the COBOL task's eib.in, the Java task's CicsTask."""
    transid = sc.get("transid", case["transid"])
    if not isinstance(transid, str) or not 1 <= len(transid) <= 4:
        raise Unsupported(f'scenario {sc.get("name")}: "transid" is one to four characters (got {transid!r})')
    return transid


def scenario_clock(case: dict[str, Any], sc: dict[str, Any]) -> str:
    """#4622: the task's clock ("2026/10/01 10:30:15.00", COB_CURRENT_DATE's form) -- the scenario's "clock", else the
    case's: a program that reads FUNCTION CURRENT-DATE (CORPT00C's month wrap in December) needs a date the case's
    one never is. Stated on both sides: the COBOL task's COB_CURRENT_DATE / $GGCICS_NOW, the Java task's withClock."""
    clock = sc.get("clock", case["clock"])
    if not isinstance(clock, str) or not _SCENARIO_CLOCK.fullmatch(clock):
        raise Unsupported(f'scenario {sc.get("name")}: "clock" is "YYYY/MM/DD hh:mm:ss.cc" (got {clock!r})')
    return clock


_TOD = re.compile(r"[0-9A-Fa-f]{32}")


def scenario_tod(case: dict[str, Any], sc: dict[str, Any]) -> str | None:
    """#5945 (register X47): the 16 bytes CALL ZUIDSTCK returns, 32 hex digits -- the scenario's "tod", else the case's, else
    unstated (None: both runtimes then refuse the CALL). A fact the run states on both sides ($GGC_ZUIDSTCK_TOD for the
    stub task, Zuidstck.state for the port), never the clock."""
    tod = sc.get("tod", case.get("tod"))
    if tod is not None and not (isinstance(tod, str) and _TOD.fullmatch(tod)):
        raise Unsupported(f'scenario {sc.get("name")}: "tod" is 32 hexadecimal digits (got {tod!r})')
    return tod


def case_states_tod(case: dict[str, Any]) -> bool:
    return "tod" in case or any("tod" in sc for sc in case["scenarios"])


def clock_iso(case: dict[str, Any], sc: dict[str, Any] | None = None) -> str:
    """#4270: the case's clock ("2026/10/01 10:30:15.00") as the stub's $GGCICS_NOW (2026-10-01T10:30:15): the
    moment a START's expiry and a CANCEL's "not expired" count from, as CicsTask counts them from the same clock.
    #4622: the scenario's, when it states one."""
    day, _, time = (scenario_clock(case, sc) if sc is not None else case["clock"]).partition(" ")
    return day.replace("/", "-") + "T" + time.split(".")[0]


def task_number(case: dict[str, Any], sc: dict[str, Any]) -> int:
    """#4270: EIBTASKN, the task's number -- a fact of the run the harness states on both sides ($GGCICS_TASKN,
    CicsTask.withTaskNumber; oracle_assumptions.md X21): the scenario's "taskn", else the case's, else the spec's
    default (0, the value C12's RANDOM seed assumes). Never z/OS's: CICS assigns it."""
    n = sc.get("taskn", case.get("taskn", int(EIB_FACTS["EIBTASKN"].region_default or 0)))
    if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n <= TASKN_MAX:
        raise Unsupported(f'scenario {sc.get("name")}: "taskn" {n!r} is not a task number (0 to {TASKN_MAX})')
    return n


UCTRANST_NAMES = ("UCTRAN", "NOUCTRAN", "TRANIDONLY")
TERMINAL_DEVICES = ("3270", "LUTYPE2")  # #7434: LUTYPE2 raises EOC on the RECEIVE returning the input's last byte (X15)
AREA_KEYS = ("twasize", "wrkarea", "userarealen")  # #5079 (X59): TRANSACTION TWASIZE, SIT WRKAREA, TYPETERM USERAREALEN
ORIGIN_KEYS = ("applid", "userid", "facilname", "networkid", "faciltype")


def terminal_facts(case: dict[str, Any], sc: dict[str, Any]) -> dict[str, Any]:
    """#4270 (CBSA's BMS front ends): the task's terminal, stated on both sides as the cics-crucible runner states it --
    "termid" (EIBTRMID and the principal facility: $EIBIN, $GGCICS_FACILITY and terminals.cfg / CicsTask.withTermid;
    RETURN IMMEDIATE, register X27), "uctranst" (its TYPETERM's UCTRAN as INQUIRE TERMINAL UCTRANST answers it:
    $GGCICS_UCTRANST / withUctranst, X26) and "origin" (the task's origin data, {applid, userid, facilname,
    networkid, faciltype}: $GGCICS_ORIGIN / withOrigin, X29), plus "userid" (ASSIGN USERID: $GGCICS_USERID /
    withUserid), "device" ("LUTYPE2": the TYPETERM DEVICE, $GGCICS_LU2 / withEndOfChain, #7434; X15) and "screen" ([rows, columns], ASSIGN SCRNHT / SCRNWD: $GGCICS_SCREEN / withScreen; needs a termid;
    X19), each present only when stated (#5126). The scenario's, else the case's; unstated, None, and
    the commands that read them are refused by both runtimes, as before."""
    out: dict[str, Any] = {k: sc.get(k, case.get(k)) for k in ("termid", "uctranst", "origin")}
    t = out["termid"]
    # "" states a task with no terminal (ASSIGN FACILITY / TERMCHK: INVREQ; $GGCICS_FACILITY empty, withTermid(null))
    if t not in (None, "") and (
        not isinstance(t, str) or not 1 <= len(t) <= 4 or not t.strip() or "," in t or " " in t
    ):
        raise Unsupported(f'scenario {sc.get("name")}: "termid" {t!r} is not a terminal name (1 to 4 characters)')
    if out["uctranst"] is not None and (not t or out["uctranst"] not in UCTRANST_NAMES):
        raise Unsupported(f'scenario {sc.get("name")}: "uctranst" is one of {", ".join(UCTRANST_NAMES)}, of a '
                          'stated "termid"')  # fmt: skip
    # #5126: only when stated (an always-present empty key breaks exact-equality tests)
    for k in ("userid", "screen", "device", *AREA_KEYS):
        if sc.get(k, case.get(k)) is not None:
            out[k] = sc.get(k, case.get(k))
    # #5079 (X59): the sizes of the TWA / CWA / TCTUA that ADDRESS returns, as the crucible runner states them; a TCTUA is the terminal's
    for k in AREA_KEYS:
        n = out.get(k)
        if n is not None and (type(n) is not int or n < 0 or (k == "userarealen" and not t)):
            raise Unsupported(f'scenario {sc.get("name")}: "{k}" is a byte count, 0 or more'
                              + (' (of a stated "termid")' if k == "userarealen" else ""))  # fmt: skip
    # #7434: the TYPETERM DEVICE, as the crucible runner states it
    if out.get("device") not in (None, *TERMINAL_DEVICES):
        raise Unsupported(f'scenario {sc.get("name")}: "device" is one of {", ".join(TERMINAL_DEVICES)} (X15), not '
                          f'{out["device"]!r}')  # fmt: skip
    u = out.get("userid")
    if u is not None and (not isinstance(u, str) or not 1 <= len(u) <= 8 or not u.strip() or "," in u or " " in u):
        raise Unsupported(f'scenario {sc.get("name")}: "userid" {u!r} is not a user ID (1 to 8 characters)')
    scr = out.get("screen")
    if scr is not None and (not isinstance(scr, list) or len(scr) != 2
                            or not all(type(n) is int and n > 0 for n in scr) or not t):  # fmt: skip
        raise Unsupported(
            f'scenario {sc.get("name")}: "screen" is [rows, columns], positive ints, of a stated "termid"'
        )
    o = out["origin"]
    if o is not None and (not isinstance(o, dict) or sorted(o) != sorted(ORIGIN_KEYS)
                          or any(not isinstance(o[k], str) or "," in o[k] or not o[k] for k in ORIGIN_KEYS)):  # fmt: skip
        raise Unsupported(f'scenario {sc.get("name")}: "origin" is {{{", ".join(ORIGIN_KEYS)}}}, each a name')
    return out


def task_facts(case: dict[str, Any], sc: dict[str, Any]) -> tuple[str | None, str | None]:
    """#4270 (GenApp LGICVS01, a terminal transaction): how the task was started and what the operator typed -- facts
    of the run stated on both sides as the cics-crucible runner states them (ASSIGN STARTCODE: $GGCICS_STARTCODE /
    CicsTask.withStartcode, oracle_assumptions.md X19; an unformatted RECEIVE's input: terminal.in /
    CicsTask.withTerminalInput). The scenario's "startcode" / "terminal", else the case's; unstated, None (the stub
    and CicsTask refuse ASSIGN STARTCODE, and a RECEIVE gets nothing)."""
    code = sc.get("startcode", case.get("startcode"))
    values = next(f for f in SPEC["ASSIGN"].facts if f.name == "startcode").values
    if code is not None and code not in values:
        raise Unsupported(f'scenario {sc.get("name")}: "startcode" {code!r} is not one of {", ".join(values)}')
    text = sc.get("terminal", case.get("terminal"))
    if text is not None and not isinstance(text, str):
        raise Unsupported(f'scenario {sc.get("name")}: "terminal" is the text typed, a string')
    return code, text


def _region_page() -> str:
    """The JDK name of the region's default code page (CCSID 037), the det port's DetCics.region default (#4528)."""
    from gitgalaxy.tools.cobol_to_java.det.cics import region_page

    return region_page(None)


def _past_from(length: str | None, area: str | None, what: str) -> list[str]:
    """A PUT / GET CONTAINER whose LENGTH runs past its item: CICS takes the bytes that follow the item in storage,
    which GnuCOBOL lays out unlike IBM's compiler -- the run stops (98, "not modelled") rather than write bytes no
    oracle here can vouch for. (A WRITEQ past FROM is padded instead, `_write_from`, X6.)"""
    if not length or not area or _literal(area):
        return []
    return [f"IF GG-LEN > LENGTH OF {area}",
            f"    DISPLAY '{what} LENGTH > FROM: not modelled'",
            "    MOVE 98 TO RETURN-CODE", "    STOP RUN", "END-IF"]  # fmt: skip


def _move_to_padq(area: str) -> list[str]:
    """The MOVE of a FROM item into GG-PADQ, on two lines when a long item name would push it past column 72."""
    one = f"    MOVE {area} TO GG-PADQ(1:LENGTH OF {area})"
    return (
        [one] if len(_AREA_B) + len(one) + 4 <= 72 else [f"    MOVE {area}", f"        TO GG-PADQ(1:LENGTH OF {area})"]
    )


# X6: the stub's line on the padded path (_write_from), so a proof can name X6 for the task that ran it; outputs()
# takes it out of the task's DISPLAY log (the Java side prints no such line)
X6_PADDED_SAID = "GG-X6 PADDED "


def _write_from(length: str | None, area: str, what: str, call: list[str]) -> list[str]:
    """X6 (ASSUMED, owner 2026-10-21): a WRITEQ whose LENGTH runs past its FROM item writes FROM's bytes then SPACES to
    LENGTH. IBM takes the bytes that follow the item in storage (undefined); GnuCOBOL's layout differs, so the fill is
    the one both sides agree on (DetCics.padded). The record goes through GG-PADQ (a record is at most 32767 bytes);
    a stated LENGTH over that is refused at run time, as before."""
    if not length or _literal(area):
        return call
    return [f"IF GG-LEN > LENGTH OF {area}",
            "    IF GG-LEN > LENGTH OF GG-PADQ",
            f"        DISPLAY '{what} LENGTH > FROM: not modelled'",
            "        MOVE 98 TO RETURN-CODE", "        STOP RUN", "    END-IF",
            f"    DISPLAY '{X6_PADDED_SAID}{what}'",
            "    MOVE SPACES TO GG-PADQ",
            *_move_to_padq(area),
            *["    " + ln for ln in call[:-1] + [call[-1].replace(f"BY REFERENCE {area}", "BY REFERENCE GG-PADQ")]],
            "ELSE", *["    " + ln for ln in call], "END-IF"]  # fmt: skip


def _pointer(key: str, text: str | None) -> str:
    """#4771 (X47): the USAGE POINTER item an option names: a plain data name (GnuCOBOL's own compile refuses a name that is no
    pointer; a subscripted or qualified one is refused here, as the translator refuses it)."""
    if not text or re.fullmatch(r"(?is)\s*[A-Z][A-Z0-9-]*\s*", text) is None:
        raise Unsupported(f"{key}: a pointer is a plain data name: not modelled", [key])
    return text.strip()


# #5126 (X64): the file control commands set EIBDS, "the symbolic identifier of the last data set referred to in a file
# control request" (IBM, EIB fields); every other EIB resource field stays unmodelled.
EIBDS_VERBS = frozenset({"READ", "READNEXT", "READPREV", "RESETBR", "STARTBR", "ENDBR", "WRITE", "REWRITE", "DELETE",
                         "UNLOCK"})  # fmt: skip


def translate_command(
    body: str,
    labels: list[str] | None = None,
    handle_aid: bool = False,
    eibds: bool = False,
    eibrcode: bool = False,
) -> list[str]:
    """One EXEC CICS body -> the COBOL statements that replace it. `eibds`: the program reads EIBDS, so a file control
    command leads with `MOVE <file> TO EIBDS` (#5126, X64) -- set before the command runs, so a failed request leaves
    its file named, as the request "referred to" it. `eibrcode`: the program reads EIBRCODE, so a file control command
    calls GGCRCOD right after the EIB's RESP fields are set (before a condition's GO TO), which puts the `rcode` a
    scenario's planned condition states into EIBRCODE (#5126, X64). See _translate_command for the rest."""
    lines = _translate_command(body, labels, handle_aid)
    if not (eibds or eibrcode):
        return lines
    pairs = _options(body)
    opts = dict(pairs)
    file = opts.get("FILE") or opts.get("DATASET")
    if not (pairs and pairs[0][0] in EIBDS_VERBS and file):
        return lines
    if eibrcode and "MOVE GG-RESP2 TO EIBRESP2" in lines:
        at = lines.index("MOVE GG-RESP2 TO EIBRESP2") + 1
        lines = [*lines[:at], "CALL 'GGCRCOD' USING GG-CICS EIBRCODE", *lines[at:]]
    return [f"MOVE {file} TO EIBDS", *lines] if eibds else lines


def _reads_eib_word(word: str, lines: list[str]) -> bool:
    """Does the source name an EIB field outside a comment line and a literal -- a whole word, not the front of a
    hyphenated user name (EIBDS-X)?"""
    pat = re.compile(rf"(?<![A-Z0-9-]){word}(?![A-Z0-9-])")
    code = (ln[7:72].upper() for ln in lines if len(ln) > 6 and ln[6] not in "*/")
    return any(pat.search(re.sub(r"'[^']*'|\"[^\"]*\"", "''", ln)) for ln in code)


def reads_eibds(lines: list[str]) -> bool:
    """#5126 (X64): does the source name EIBDS? (The det port's scan is `det.cics.reads_eibds`: the same words, over
    statements.)"""
    return _reads_eib_word("EIBDS", lines)


def reads_eibrcode(lines: list[str]) -> bool:
    """#5126 (X64): does the source name EIBRCODE (the same whole-word rule as EIBDS)?"""
    return _reads_eib_word("EIBRCODE", lines)


def _translate_command(body: str, labels: list[str] | None = None, handle_aid: bool = False) -> list[str]:
    """One EXEC CICS body -> the COBOL statements that replace it. `labels` are the program's HANDLE
    labels (handler_labels), which a condition or abend exit GOes TO (#4003); by default, this
    command's own. `handle_aid`: the program issues HANDLE AID, so its input commands consult it (#4007)."""
    pairs = _options(body)
    if not pairs:
        raise Unsupported("empty EXEC CICS")
    labels = cics_conditions.handler_labels([body]) if labels is None else labels
    opts = dict(pairs)
    verb = pairs[0][0]
    for family in _COMMAND_FAMILIES:
        lines = family.command(verb, opts, pairs, labels, handle_aid)
        if lines is not None:
            return lines
    raise Unsupported(_whole_message(pairs), [_feature(pairs)])


def _whole_message(pairs: list[tuple[str, str | None]]) -> str:
    """A command the stub does not model, refused whole with the translator's message: its name-only (or
    engine-only) spec entry's reason when it is a CICS application command the spec lists. The verb words are
    read as det/cics.py's parse_exec reads them: the leading bare names, at most two, a map option aside."""
    words: list[str] = []
    for n, v in pairs:
        if v is not None or len(words) == 2 or (words and (n in MAP_OPTIONS or n == "NOTRUNCATE")):
            break
        words.append(n)
    verb = " ".join(words)
    rest = [n for n, _v in pairs[len(words) :]]
    key = f"{verb} COUNTER" if verb != "GET" and {"COUNTER", "DCOUNTER"} & set(rest) else verb
    known = whole_refusal(key, verb, rest[0] if rest else None)
    return known.whole_message(verb) if known is not None else f"EXEC CICS {verb} not modelled"


# the det translator's system members (register L4: CEEIGZCT, a GitGalaxy-written stand-in)
DET_COPY = Path(__file__).resolve().parents[2] / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "copy"


def _in_literal(code: str, pos: int) -> bool:
    """Whether `pos` of a source line's code area falls inside a quoted literal (' or ", doubled to escape)."""
    quote = None
    for ch in code[:pos]:
        if quote is None and ch in "'\"":
            quote = ch
        elif ch == quote:
            quote = None  # (a doubled quote closes and reopens: the same state at the next character)
    return quote is not None


def _exec_blocks(lines: list[str]) -> Iterator[tuple[int, int, str, str, str]]:
    """Each EXEC CICS block of a fixed-format program: (first line, last line, the code before
    it, its body, the code after END-EXEC)."""
    i = 0
    while i < len(lines):
        line = lines[i]
        code = line[7:72] if len(line) > 7 else ""
        # (#4950: not inside a literal -- CBSA CRECUST DISPLAYs 'EXEC CICS FETCH ANY failed. RESP=')
        start = next((m for m in _EXEC.finditer(code) if not _in_literal(code, m.start())), None)
        if (
            len(line) > 6 and line[6] in "*/dD"
        ) or not start:  # (#4950: a debugging line is a comment, as cobc reads it)
            i += 1
            continue
        prefix, body, j = code[: start.start()], code[start.end() :], i
        if start.group(0).split()[1].upper() == "DLI":
            body = _DLI_TAG + body
        while not _END_EXEC.search(body):
            j += 1
            if j >= len(lines):
                raise Unsupported(f"EXEC CICS at line {i + 1} has no END-EXEC")
            nxt = lines[j]
            if len(nxt) > 6 and nxt[6] in "*/dD":
                continue
            if len(nxt) > 6 and nxt[6] == "-":
                raise Unsupported(f"continuation line inside EXEC CICS at line {j + 1}")
            body += " " + (nxt[7:72] if len(nxt) > 7 else "")
        end = _END_EXEC.search(body)
        assert end is not None
        yield i, j, prefix, body[: end.start()], body[end.end() :]
        i = j + 1


def _numbered(ln: str) -> str:
    """DFHRESP(x) / DFHVALUE(x) replaced by their numbers in the line's code area only, padded back to column 72 when
    columns 73-80 hold a sequence number (#4892: CardDemo app-vsam-mq numbers its lines there), so it stays there."""
    head, tail = ln[:72], ln[72:]
    new = _DFHVALUE.sub(
        lambda m: str(CVDA[m.group(1).upper()]), _DFHRESP.sub(lambda m: str(DFHRESP[m.group(1).upper()]), head)
    )
    return (new.ljust(72) if tail and new != head else new) + tail


_DIB = "       01  DIB.\n           05 FILLER   PIC XX.\n           05 DIBSTAT  PIC XX.\n"

# X6: the record a WRITEQ past its FROM item writes (_write_from); only a program that has such a WRITEQ gets it
_PADQ = "       01  GG-PADQ PIC X(32767).\n"


DLI_CALL = re.compile(r"\bEXEC\s+DLI\b", re.I)
# #5233 (register I5): the CALL interfaces to DL/I. Under CICS only EXEC DLI is modelled; no burned program CALLs these.
DLI_CALL_INTERFACE = re.compile(r"\bCALL\s+['\"](CBLTDLI|AIBTDLI|CEETDLI)['\"]", re.I)


def refuse_dli_call_interface(source: str) -> None:
    """Refuse by name a CICS program that CALLs CBLTDLI / AIBTDLI / CEETDLI (the UIB-addressed PCB list is not modelled)."""
    code = "\n".join(ln[6:72] for ln in source.splitlines() if len(ln) > 6 and ln[6] not in "*/")
    m = DLI_CALL_INTERFACE.search(code)
    if m:
        raise Unsupported(
            f"CALL '{m.group(1).upper()}' under CICS: only EXEC DLI is modelled (register I5)", ["CALL DLI"]
        )


def dli_stage(case: dict[str, Any], corpus: Path, dest: Path, sc: dict[str, Any] | None = None) -> list[str]:
    """#5278: the stated databases of a case whose program issues EXEC DLI -- dbd.cfg, psb.cfg and each seed, into
    `dest` (the stub reads them from the scenario's directory, the port from gitgalaxy.dli.dir). The DBDs' names.
    #6072: a scenario's `ims_seed` adds segments to the seed for its own task."""
    try:
        dbds, pcbs = equivalence_ims.definitions(case, corpus, cics=True)
        equivalence_ims.check_seed_names(sc, dbds)  # #6967
        dest.mkdir(parents=True, exist_ok=True)
        dbd_cfg, psb_cfg = equivalence_ims.config(dbds, pcbs)
        (dest / "dbd.cfg").write_text(dbd_cfg, encoding="ascii")
        (dest / "psb.cfg").write_text(psb_cfg, encoding="ascii")
        for name, db in dbds.items():
            (dest / f"seed.{name}").write_bytes(equivalence_ims.seed(case, corpus, name, db, sc))
    except equivalence_ims.Unsupported as e:
        raise Unsupported(f"EXEC DLI: {e}", ["EXEC DLI"]) from e
    return list(dbds)


def _dli_operand(text: str, what: str) -> str:
    """An integer operand of an EXEC DLI command, `BY VALUE`: a literal or a data name."""
    t = text.strip()
    if re.fullmatch(r"[0-9]+", t) or re.fullmatch(r"[A-Za-z0-9-]+", t):
        return f"BY VALUE {t}"
    if re.fullmatch(r"LENGTH\s+OF\s+[A-Za-z0-9-]+", t, re.I):
        return f"BY VALUE {' '.join(t.split()).upper()}"
    raise Unsupported(f"EXEC DLI {what}({text}): a literal or a data name expected", ["EXEC DLI"])


def translate_dli(body: str) -> list[str]:
    """One EXEC DLI command (#5278, register I5) -> the CALLs of ggdli.c's EXEC entry points (GGDLISCHD, GGDLITERM,
    GGDLIX), DIBSTAT answered. The forms are the ones DetDli models; any other is refused by name."""
    from gitgalaxy.tools.cobol_to_java.det import dli
    from gitgalaxy.tools.cobol_to_java.det.gen import Untranslatable

    text = body.strip()
    verb = (text.split() or [""])[0].upper()
    try:
        if verb == "SCHD":
            m = dli._SCHD.fullmatch(text)
            if m is None:
                raise Unsupported(
                    "EXEC DLI SCHD: only PSB(name), PSB('name') or PSB((area)) with NODHABEND", ["EXEC DLI"]
                )
            area = m.group("area")  # #11193: the PSB name goes to the stub too, upper-cased as det/dli.py does
            name = None if area else (m.group("lit") or m.group("name")).upper()
            return [
                f"CALL 'GGDLIPSB' USING BY REFERENCE {area}" if area else f"CALL 'GGDLIPSB' USING BY CONTENT '{name}'",
                f"    BY VALUE LENGTH OF {area}" if area else f"    BY VALUE {len(name)}",
                f"CALL 'GGDLISCHD' USING BY REFERENCE DIBSTAT BY VALUE {1 if m.group('nodh') else 0}",
            ]
        if verb == "TERM":
            if text.split()[1:]:
                raise Unsupported("EXEC DLI TERM: no option is modelled", ["EXEC DLI"])
            return ["CALL 'GGDLITERM' USING BY REFERENCE DIBSTAT"]
        if verb not in (*dli._GETS, *dli._PUTS):
            raise Unsupported(f"EXEC DLI {verb}: not modelled (register I5)", ["EXEC DLI"])
        cl = dli._clauses(re.sub(r"(?is)^\s*USING\b", "", text[len(verb) :]))
    except Untranslatable as e:
        raise Unsupported(str(e), ["EXEC DLI"]) from None
    names = [k for k, _ in cl]
    get = verb in dli._GETS
    allowed = {"PCB", "SEGMENT", "WHERE", "INTO", "SEGLENGTH"} if get else {"PCB", "SEGMENT", "FROM"}
    if verb == "ISRT":
        allowed |= {"WHERE", "SEGLENGTH"}
    if verb == "REPL":
        allowed |= {"SEGLENGTH"}
    area = "INTO" if get else "FROM"
    if (bad := [k for k in names if k not in allowed]) or names[:1] != ["PCB"] or names.count(area) != 1:
        raise Unsupported(f"EXEC DLI {verb} {bad[0] if bad else ''}: PCB(n) first and one {area}(area); only "
                          f"{', '.join(sorted(allowed))} are modelled", ["EXEC DLI"])  # fmt: skip
    ssas: list[tuple[str, str, str, str]] = []  # (segment, field, operator, value text)
    for k, v in cl:
        if k == "SEGMENT":
            if not re.fullmatch(dli._ID + r"{1,8}", v, re.I):
                raise Unsupported(f"EXEC DLI {verb}: SEGMENT({v}) is not a segment name", ["EXEC DLI"])
            ssas.append((v.upper(), "", "", ""))
        elif k == "WHERE":
            w = dli._WHERE.fullmatch(v)
            if not ssas or ssas[-1][1] or w is None or w.group("op").upper() not in dli._OPS:
                raise Unsupported(f"EXEC DLI {verb}: WHERE({v}): one `field op value` after its SEGMENT", ["EXEC DLI"])
            ssas[-1] = (ssas[-1][0], w.group("f").upper(), dli._OPS[w.group("op").upper()], w.group("v"))
    if not get and (not ssas or (verb != "ISRT" and len(ssas) != 1)):
        raise Unsupported(f"EXEC DLI {verb}: SEGMENT(s) expected, once for REPL and DLET", ["EXEC DLI"])
    if len(ssas) > 3:
        raise Unsupported(f"EXEC DLI {verb}: more than 3 SEGMENTs", ["EXEC DLI"])
    clause = dict(cl)
    if names.count("SEGLENGTH") > 1:
        raise Unsupported(f"EXEC DLI {verb}: SEGLENGTH twice", ["EXEC DLI"])
    # absent: a length no segment exceeds, so that a stated -1 is refused as any short one is
    seglen = _dli_operand(clause["SEGLENGTH"], "SEGLENGTH") if "SEGLENGTH" in clause else "BY VALUE 999999999"
    io = clause[area].strip()
    if not re.fullmatch(r"[A-Za-z0-9-]*[A-Za-z][A-Za-z0-9-]*(?:\s*\([^()]*\))?", io):
        raise Unsupported(f"EXEC DLI {verb}: {area}({io}): a data name expected", ["EXEC DLI"])
    out = ["CALL 'GGDLIX' USING BY REFERENCE DIBSTAT", f"    BY CONTENT '{verb:<4}'",
           f"    {_dli_operand(clause['PCB'], 'PCB')}", f"    BY REFERENCE {io}", f"    {seglen}"]  # fmt: skip
    for seg, fld, op, val in ssas:
        out.append(f"    BY CONTENT '{seg:<8}{fld:<8}{op:<2}'")
        if not fld:
            out += ["    BY REFERENCE DIBSTAT", "    BY VALUE 0"]
        elif re.fullmatch(r"[A-Za-z0-9-]*[A-Za-z][A-Za-z0-9-]*", val):
            out += [f"    BY REFERENCE {val}", f"    BY VALUE LENGTH OF {val}"]
        else:
            raise Unsupported(f"EXEC DLI {verb}: WHERE value {val}: a data name expected (as the port)", ["EXEC DLI"])
    return out


# X80: a LINK's COMMAREA item -> its static size in bytes (an OCCURS DEPENDING ON table at its maximum), for the
# items of the program being translated; an item that cannot be laid out (a COPY REPLACING, a non-01 item) is absent
ITEM_BYTES: dict[str, int] = {}


def _link_item_bytes(source: str, bodies: list[str], copy_dirs: list[Path]) -> dict[str, int]:
    """The static size of each COMMAREA item a LINK names. `LENGTH OF` gives an ODO group's CURRENT size, which would
    narrow the LINK compare to bytes the group does not yet hold, so the size is laid out from the declaration."""
    import tempfile

    names: list[str] = []
    for body in bodies:
        try:
            opts = dict(_options(body))
        except Unsupported:
            continue
        if body.split(None, 1)[0].upper() == "LINK" and opts.get("COMMAREA") and opts["COMMAREA"] not in names:
            names.append(opts["COMMAREA"].upper())
    out: dict[str, int] = {}
    if not names:
        return out
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "p.cbl").write_text(source, encoding="utf-8")
        for name in names:
            try:
                fields = common.layout_fields(Path(tmp), "p.cbl", name, [Path(tmp), *copy_dirs], occurrences=True)
            except (common.LayoutError, OSError, KeyError, ValueError):
                continue
            if fields:
                out[name] = max(f["offset"] + f["bytes"] for f in fields)
    return out


# The PROGRAM-ID name may sit on the next line (COTRTLIC's does): skip that line's sequence area, never read it as the name.
PROGRAM_ID_HEAD = r"^.{6} +PROGRAM-ID\.?(?:[ \t]+|[ \t]*\n.{6}[ \t]+)['\"]?"


def as_load_module(source: str, name: str) -> str:
    """`source` with its PROGRAM-ID the load module name `name`: CICS LINKs a PROGRAM resource, whatever the
    PROGRAM-ID inside says (#9631: the health estate's HCP1BU01 is GenApp's LGUCUS01 by PROGRAM-ID)."""
    return re.sub(rf"(?im)({PROGRAM_ID_HEAD})[A-Z0-9#@$-]+", lambda m: m.group(1) + name, source, count=1)


def with_program_id(case: dict, source: Path) -> dict:
    """`case` with `program_id` set when the root program's PROGRAM-ID is not its load module name: the port's facade asks
    the region for its level by PROGRAM-ID (#11318)."""
    found = re.search(rf"(?im){PROGRAM_ID_HEAD}([A-Z0-9#@$-]+)", source.read_text(encoding="latin-1"))
    name = found.group(1).upper() if found else ""
    return {**case, "program_id": name} if name and name != case["program"].upper() else case


def translate(source: str, copy_dirs: list[Path] | None = None) -> tuple[str, bool]:
    """A fixed-format CICS program -> (the program the stub runtime runs, whether it takes a
    COMMAREA through LINKAGE). Raises Unsupported naming each command it cannot model. #5119 (X56): an OS/VS COBOL
    program's BLL cells and SERVICE RELOAD are lowered first, as the det translator lowers them (det/bll.py; its
    COPY members found in `copy_dirs`), so GnuCOBOL runs the program the port was translated from."""
    from gitgalaxy.tools.cobol_to_java.det import bll, cics, cics_web, hlasm

    if re.search(
        r"(?mi)^\S+\s+DFHEIENT\b", source
    ):  # #5859: a command-level CICS assembler program, lowered to COBOL as det does
        try:
            source = hlasm.lower_text(source, "program.asm")
        except hlasm.Refused as e:
            raise Unsupported(str(e), ["HLASM"]) from None
    try:
        source = bll.lower_text(source, copy_dirs or [])
    except bll.Refused as e:
        raise Unsupported(str(e), ["BLL cells"]) from None
    source = cics_web.drop_unread_docsize_text(source, [*(copy_dirs or []), cics.COPY])  # #8331 (X33), as det
    lines = source.splitlines()
    if any(
        len(ln) > 6 and ln[6] not in "*/" and re.search(r"(?i)\bWITH\s+DEBUGGING\s+MODE\b", ln[7:72]) for ln in lines
    ):
        raise Unsupported("WITH DEBUGGING MODE: debugging lines compiled as code (not modelled)", ["DEBUGGING MODE"])
    blocks = list(_exec_blocks(lines))
    cics_bodies = [b[3] for b in blocks if not b[3].startswith(_DLI_TAG)]
    ITEM_BYTES.clear()
    ITEM_BYTES.update(_link_item_bytes(source, cics_bodies, copy_dirs or []))  # X80
    labels = cics_conditions.handler_labels(cics_bodies)  # #4003: what GG-GOTO indexes, program-wide
    handle_aid = any(re.match(r"\s*HANDLE\s+AID\b", b_, re.I) for b_ in cics_bodies)  # #4007
    eibds = reads_eibds(lines)  # #5126 (X64)
    eibrcode = reads_eibrcode(lines)  # #5126 (X64)
    out: list[str] = []
    problems: list[str] = []
    features: list[str] = []
    at = 0
    for i, j, prefix, body, suffix in blocks:
        out += lines[at:i]
        at = j + 1
        line = lines[i]
        if prefix.strip():
            out.append(line[:7] + prefix.rstrip())
        try:
            if body.startswith(_DLI_TAG):
                stmts = translate_dli(body[len(_DLI_TAG) :])
            else:
                stmts = translate_command(body, labels, handle_aid, eibds, eibrcode)
        except Unsupported as e:
            msg = str(e)  # (a whole command's refusal names it already: "EXEC CICS GETMAIN not modelled (...)")
            problems.append(f"line {i + 1}: {msg if msg.startswith('EXEC ') else f'EXEC CICS {msg}'}")
            features += [f for f in e.features if f not in features]
            stmts = []
        for s in stmts:
            if len(_AREA_B) + len(s) > 72:
                raise Unsupported(f"line {i + 1}: generated statement too long: {s}")
            out.append(_AREA_B + s)
        if suffix.strip():
            out.append(_AREA_B + suffix.strip())
    out += lines[at:]
    unknown = sorted({m.group(1).upper() for ln in out for m in _DFHRESP.finditer(ln)} - set(DFHRESP))
    for name in unknown:  # #3989: refused by name, never a KeyError
        problems.append(f"DFHRESP({name}) is not a documented condition")
        features.append(f"DFHRESP({name})")
    for name in sorted({m.group(1).upper() for ln in out for m in _DFHVALUE.finditer(ln)} - set(CVDA)):
        problems.append(f"DFHVALUE({name}) is not a documented CVDA")  # #4415: refused by name, as the translator does
        features.append(f"DFHVALUE({name})")
    if problems:
        raise Unsupported("; ".join(problems), features)
    text = "\n".join(_numbered(ln) for ln in out) + "\n"
    # the COMMAREA: an 01 DFHCOMMAREA, or a copybook's record renamed to it (CBSA's COPY INQACC REPLACING
    # INQACC-COMMAREA BY DFHCOMMAREA)
    has_commarea = bool(
        re.search(r"^.{6} +01\s+DFHCOMMAREA\b", text, re.M | re.I)
        or re.search(r"^.{6} +COPY\s+\S+\s+REPLACING\b[^.]*\bBY\s+DFHCOMMAREA\b", text, re.M | re.I)
    )
    dib = _DIB if any(b[3].startswith(_DLI_TAG) for b in blocks) else ""  # (#5278: IBM's DIB, only DIBSTAT supplied)
    pad = _PADQ if "GG-PADQ" in text else ""
    text = re.sub(r"^(.{6} +WORKING-STORAGE\s+SECTION\.[^\n]*\n)", r"\1       COPY DFHEIBLK.\n" + dib + pad, text,
                  count=1, flags=re.M | re.I)  # fmt: skip
    if "COPY DFHEIBLK" not in text:
        # #7434: a program with no data at all (a LOAD target that only RETURNs) still needs the EIB: the harness
        # gives it a WORKING-STORAGE SECTION ahead of its LINKAGE SECTION / PROCEDURE DIVISION
        has_data_division = bool(re.search(r"^.{6} +DATA\s+DIVISION\b", text, re.M | re.I))
        head = ("" if has_data_division else "       DATA DIVISION.\n") + "       WORKING-STORAGE SECTION.\n"
        text, n = re.subn(r"^(.{6} +(?:LINKAGE\s+SECTION|PROCEDURE\s+DIVISION)\b)",
                          lambda m: head + "       COPY DFHEIBLK.\n" + dib + pad + m.group(1),
                          text, count=1, flags=re.M | re.I)  # fmt: skip
        if n != 1:
            raise Unsupported("no WORKING-STORAGE SECTION to hold the EIB")
    if not has_commarea and "BY REFERENCE DFHCOMMAREA" in text:
        # #5079 (X59): ADDRESS COMMAREA in a program that declares no record (the callee asks CICS for the address). The harness
        # gives the LINKAGE SECTION a one-byte stand-in so the task is passed the real COMMAREA (the pointer GGCADDR stores is
        # that area's own address, whatever size the stand-in declares).
        stand_in = "       01  DFHCOMMAREA PIC X(1).\n"
        text, n = re.subn(r"^(.{6} +LINKAGE\s+SECTION\.[^\n]*\n)", lambda m: m.group(1) + stand_in, text, count=1,
                          flags=re.M | re.I)  # fmt: skip
        if n != 1:
            text, n = re.subn(r"^(.{6} +PROCEDURE\s+DIVISION\b)", lambda m: "       LINKAGE SECTION.\n" + stand_in + m.group(1),
                              text, count=1, flags=re.M | re.I)  # fmt: skip
        if n != 1:
            raise Unsupported(
                "ADDRESS COMMAREA: no PROCEDURE DIVISION to hold the COMMAREA stand-in", ["ADDRESS COMMAREA"]
            )
        # #7434: only such a program gets the stub's X'FF000000' pointer when EIBCALEN is 0 (the port's addressNoCommarea);
        # a program that declares the record stays refused, as in the port
        text = text.replace("MOVE 'COMMAREA' TO GG-FLAGS", "MOVE 'COMMAREA NONE' TO GG-FLAGS")
        has_commarea = True
    already = re.search(r"^.{6} +PROCEDURE\s+DIVISION\s+USING\s+DFHCOMMAREA\s*\.", text, re.M | re.I)
    if has_commarea and not already:  # (CBSA's ABNDPROC codes USING DFHCOMMAREA itself, as CICS allows)
        text, n = re.subn(r"^(.{6} +PROCEDURE\s+DIVISION)\s*\.", r"\1 USING DFHCOMMAREA.", text, count=1,
                          flags=re.M | re.I)  # fmt: skip
        if n != 1:
            raise Unsupported("PROCEDURE DIVISION header not found (or already has USING)")
    # #4003: the program names itself to the stub as it starts (the level's program, for an abend exit)
    pid = re.search(r"^.{6} +PROGRAM-ID\.?\s+['\"]?([A-Z0-9#@$-]+)", text, re.M | re.I)
    if pid is None:
        raise Unsupported("no PROGRAM-ID")
    if re.search(r"^.{6} +DECLARATIVES\s*\.", text, re.M | re.I):
        raise Unsupported("DECLARATIVES", ["DECLARATIVES"])
    entry = f"{_AREA_B}MOVE '{pid.group(1).upper()[:8]}' TO GG-NAME1\n{_AREA_B}CALL 'GGCPENT' USING GG-CICS.\n"
    text, n = re.subn(r"^(.{6} +PROCEDURE\s+DIVISION\b[^.\n]*\.[^\n]*\n)", lambda m: m.group(1) + entry, text,
                      count=1, flags=re.M | re.I)  # fmt: skip
    if n != 1:
        raise Unsupported("PROCEDURE DIVISION header not on one line")
    return text, has_commarea


def cics_driver(program: str, has_commarea: bool, children: bool = False) -> str:
    """Runs one task: the EIB from $EIBIN (TRANSID, AID name, date, time) and EIBTASKN from the stub
    ($GGCICS_TASKN, #4270), the COMMAREA
    from the stub (its length is EIBCALEN), then the program, then GGCEND. #4950 `children`: the case runs RUN
    TRANSID children, each this task re-run by the stub (GGCCHLD names the child's program, which GGCRUN runs)."""
    aid_names = [ln.split()[1] for ln in (STUB / "DFHAID.cpy").read_text().splitlines() if " PIC " in ln]
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. EQCICSDR.", "ENVIRONMENT DIVISION.",
             "INPUT-OUTPUT SECTION.", "FILE-CONTROL.",
             "    SELECT EIB-IN ASSIGN TO EIBIN ORGANIZATION LINE SEQUENTIAL.",
             "DATA DIVISION.", "FILE SECTION.", "FD  EIB-IN.", "01  EIB-LINE.",
             "    05 IN-TRNID PIC X(4).", "    05 FILLER   PIC X.", "    05 IN-AID   PIC X(8).",
             "    05 FILLER   PIC X.", "    05 IN-DATE  PIC 9(7).", "    05 FILLER   PIC X.",
             "    05 IN-TIME  PIC 9(7).", "    05 FILLER   PIC X.", "    05 IN-TRMID PIC X(4).",
             "WORKING-STORAGE SECTION.", "COPY DFHEIBLK.", "COPY DFHAID.",
             "01  WS-CA  PIC X(32767).", "01  WS-LEN PIC S9(9) COMP-5.",
             "01  WS-PTR USAGE POINTER.", "LINKAGE SECTION.", "01  LK-CA  PIC X(32767).",
             "PROCEDURE DIVISION.",
             "    OPEN INPUT EIB-IN", "    READ EIB-IN", "    CLOSE EIB-IN",
             "    INITIALIZE DFHEIBLK GG-CICS",
             "    MOVE IN-TRNID TO EIBTRNID", "    MOVE IN-DATE TO EIBDATE", "    MOVE IN-TIME TO EIBTIME",
             "    MOVE IN-TRMID TO EIBTRMID",
             "    CALL 'GGCTASKN' USING GG-CICS", "    MOVE GG-NUM TO EIBTASKN",
             "    MOVE 0 TO GG-NUM",
             "    EVALUATE IN-AID"]  # fmt: skip
    lines += [f"        WHEN '{n}' MOVE {n} TO EIBAID" for n in aid_names]
    # #4270 (X23): GGCAREA moves a COMMAREA of a stated length (commarea.exact) to exactly that many bytes before a
    # guard page, and leaves any other where it is (WS-CA)
    lines += ["    END-EVALUATE", "    MOVE LOW-VALUES TO WS-CA",
              "    CALL 'GGCLOAD' USING WS-CA BY VALUE LENGTH OF WS-CA", "        RETURNING WS-LEN",
              "    MOVE WS-LEN TO EIBCALEN",
              ]  # fmt: skip
    task = ["    CALL 'GGCCHIN' USING GG-CICS", "    SET WS-PTR TO ADDRESS OF WS-CA",
            "    CALL 'GGCAREA' USING WS-PTR BY VALUE WS-LEN",
            "    SET ADDRESS OF LK-CA TO WS-PTR",
            f"    CALL '{program}'" + (" USING LK-CA" if has_commarea else ""),
            "    CALL 'GGCAOUT' USING LK-CA BY VALUE WS-LEN"]  # fmt: skip
    if children:  # #4950: a RUN TRANSID child runs its own program, through the dispatcher
        lines += ["    CALL 'GGCCHLD' USING GG-CICS", "    IF GG-ITEM = 1", "        MOVE 0 TO GG-LEN",
                  "        CALL 'GGCTASK' USING GG-CICS", "        CALL 'GGCCHIN' USING GG-CICS",
                  "        CALL 'GGCRUN' USING WS-CA", "    ELSE",
                  *("    " + ln for ln in task), "    END-IF"]  # fmt: skip
    else:
        lines += task
    lines += ["    CALL 'GGCEND' USING GG-CICS", "    STOP RUN."]
    assert all(len(ln) <= 65 for ln in lines), [ln for ln in lines if len(ln) > 65]
    return "".join("       " + ln + "\n" for ln in lines)


def task_driver() -> str:
    """#4004: the driver of a task on the stub, one process per task: the EIB from $EIBIN (TRANSID, AID
    name, date, time, the first program, the terminal), EIBTASKN from the stub ($GGCICS_TASKN,
    #4270), the COMMAREA from the stub (its length is
    EIBCALEN), then GGCRUN (task_dispatcher) runs the program and whatever it XCTLs to."""
    aid_names = [ln.split()[1] for ln in (STUB / "DFHAID.cpy").read_text().splitlines() if " PIC " in ln]
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. GGTASK.", "ENVIRONMENT DIVISION.",
             "INPUT-OUTPUT SECTION.", "FILE-CONTROL.",
             "    SELECT EIB-IN ASSIGN TO EIBIN ORGANIZATION LINE SEQUENTIAL.",
             "DATA DIVISION.", "FILE SECTION.", "FD  EIB-IN.", "01  EIB-LINE.",
             "    05 IN-TRNID PIC X(4).", "    05 FILLER   PIC X.", "    05 IN-AID   PIC X(8).",
             "    05 FILLER   PIC X.", "    05 IN-DATE  PIC 9(7).", "    05 FILLER   PIC X.",
             "    05 IN-TIME  PIC 9(7).", "    05 FILLER   PIC X.", "    05 IN-PROG  PIC X(8).",
             "    05 FILLER   PIC X.", "    05 IN-TRMID PIC X(4).",
             "WORKING-STORAGE SECTION.", "COPY DFHEIBLK.", "COPY DFHAID.",
             "01  WS-CA  PIC X(32767).", "01  WS-LEN PIC S9(9) COMP-5.",
             "PROCEDURE DIVISION.",
             "    OPEN INPUT EIB-IN", "    READ EIB-IN", "    CLOSE EIB-IN",
             "    INITIALIZE DFHEIBLK GG-CICS",
             "    MOVE IN-TRNID TO EIBTRNID", "    MOVE IN-DATE TO EIBDATE", "    MOVE IN-TIME TO EIBTIME",
             "    MOVE IN-TRMID TO EIBTRMID",
             "    CALL 'GGCTASKN' USING GG-CICS", "    MOVE GG-NUM TO EIBTASKN",
             "    MOVE 0 TO GG-NUM",
             "    EVALUATE IN-AID"]  # fmt: skip
    lines += [f"        WHEN '{n}' MOVE {n} TO EIBAID" for n in aid_names]
    lines += ["    END-EVALUATE", "    MOVE LOW-VALUES TO WS-CA",
              "    CALL 'GGCLOAD' USING WS-CA BY VALUE LENGTH OF WS-CA", "        RETURNING WS-LEN",
              "    MOVE WS-LEN TO EIBCALEN", "    MOVE IN-PROG TO GG-NAME1", "    MOVE WS-LEN TO GG-LEN",
              "    CALL 'GGCTASK' USING GG-CICS", "    CALL 'GGCCHIN' USING GG-CICS",
              "    CALL 'GGCRUN' USING WS-CA", "    CALL 'GGCAOUT' USING WS-CA BY VALUE WS-LEN",
              "    CALL 'GGCEND' USING GG-CICS", "    STOP RUN."]  # fmt: skip
    assert all(len(ln) <= 65 for ln in lines), [ln for ln in lines if len(ln) > 65]
    return "".join("       " + ln + "\n" for ln in lines)


def task_dispatcher(programs: dict[str, bool]) -> str:
    """#4004: GGCRUN, the case's dispatcher: at one program level (the task's, or a LINK's), run the
    program the stub names (GGCNEXT) on the level's COMMAREA -- the caller's own storage for a LINK,
    a copy for an XCTL -- with EIBCALEN set, then any program it XCTLs to. RECURSIVE, since a LINK
    CALLs it again; each program is CANCELed after its run, so that the next run starts with fresh
    WORKING-STORAGE, as a new CICS program instance does. `programs`: {name: takes a COMMAREA}."""
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. GGCRUN RECURSIVE.", "DATA DIVISION.",
             "WORKING-STORAGE SECTION.", "COPY DFHEIBLK.", "LOCAL-STORAGE SECTION.",
             "01  LS-CALEN   PIC S9(4) COMP.", "01  LS-PTR     USAGE POINTER.", "01  LS-PROG    PIC X(8).",
             "LINKAGE SECTION.", "01  LK-AREA    PIC X(32767).", "01  LK-X       PIC X(32767).",
             "PROCEDURE DIVISION USING LK-AREA.",
             "    MOVE EIBCALEN TO LS-CALEN",
             "    PERFORM WITH TEST AFTER UNTIL GG-ITEM = 0",
             "      SET LS-PTR TO ADDRESS OF LK-AREA",
             "      CALL 'GGCNEXT' USING GG-CICS LS-PTR",
             "      IF GG-ITEM NOT = 0",
             "        MOVE GG-LEN TO EIBCALEN",
             "        MOVE GG-NAME1 TO LS-PROG",
             "        SET ADDRESS OF LK-X TO LS-PTR",
             "        EVALUATE LS-PROG"]  # fmt: skip
    for prog, takes in sorted(programs.items()):
        lines += [f"          WHEN '{prog}'", f"            CALL '{prog}'" + (" USING LK-X" if takes else ""),
                  f"            CANCEL '{prog}'"]  # fmt: skip
    if programs:
        lines += ["          WHEN OTHER", "            CALL 'GGCNOPG' USING GG-CICS", "        END-EVALUATE"]
    else:  # no program to run (the equivalence harness's one-program case): GnuCOBOL wants a WHEN before OTHER
        lines[-1] = "        CALL 'GGCNOPG' USING GG-CICS"
    lines += ["        CALL 'GGCPEND' USING GG-CICS", "        MOVE 1 TO GG-ITEM", "      END-IF",
              "    END-PERFORM", "    MOVE LS-CALEN TO EIBCALEN", "    GOBACK."]  # fmt: skip
    assert all(len(ln) <= 65 for ln in lines), [ln for ln in lines if len(ln) > 65]
    return "".join("       " + ln + "\n" for ln in lines)


# ---- the stub's files, from the engine's facts ----------------------------------------
def _case_csd(file: str, datasets: dict[str, Any] | None) -> dict[str, Any] | None:
    """#4213: a CICS file the estate defines nowhere (no CSD DEFINE FILE, no IDCAMS DEFINE: IBM DBB MortgageApplication
    ships neither for EPSMORTF), stated by the case's dataset of that name as a deployment fact with its `why`:
    `"csd": {"organization": "ESDS", "reclen": N, "why": ...}`. Only an ESDS of fixed-length records is stated so."""
    spec = ((datasets or {}).get(file.upper()) or {}).get("csd")
    if spec is None:
        return None
    if (
        str(spec.get("organization", "")).upper() != "ESDS"
        or not isinstance(spec.get("reclen"), int)
        or not spec.get("why")
    ):
        raise Unsupported(f"CICS file {file}: a case's csd states an ESDS, its reclen and why ({spec})")
    return {"file": file.upper(), "dsname": file.upper(), "base": file.upper(), "key_offset": 0, "key_length": 0,
            "reclen": spec["reclen"], "via": ["the case's csd"], "organization": "ESDS"}  # fmt: skip


def case_runtime_files(datasets: dict[str, Any] | None) -> list[dict[str, Any]]:
    """#4771: a CICS file the program names at run time (zECS: `ZC` + EIBTRNID(3:2) + `FILE` / `KEY`), so no CSD DEFINE
    FILE of the engine's facts carries its name. The case's dataset of that file name states it with its `why`:
    `"runtime_file": {"key_offset", "key_length", "reclen", "why"}` -- the IDCAMS job's KEYS and RECORDSIZE, as `vsam` is
    for a named dataset. Only the COBOL leg binds it: the generated project stores no file the program does not name."""
    out = []
    for name, spec in sorted((datasets or {}).items()):
        rf = (spec or {}).get("runtime_file")
        if rf is None:
            continue
        if (
            not re.fullmatch(r"[A-Z0-9]{1,8}", name)
            or not all(isinstance(rf.get(k), int) for k in ("key_offset", "key_length", "reclen"))
            or not rf.get("why")
            or set(rf) - {"key_offset", "key_length", "reclen", "why"}
        ):
            raise Unsupported(
                f"dataset {name}: a case's runtime_file states key_offset, key_length, reclen and why (a CICS file name "
                f"of at most 8 upper-case characters): {rf}"
            )
        out.append({"file": name, "dsname": name, "base": name, "key_offset": rf["key_offset"],
                    "key_length": rf["key_length"], "reclen": rf["reclen"],
                    "via": ["the case's runtime_file"], "runtime": True})  # fmt: skip
    return out


_INSTALL_SYMBOL = re.compile(r"@([A-Za-z0-9_#$-]+)@")


def install_symbols(spec: Any) -> dict[str, str]:
    """#5089: the install symbols a case states (`"install_symbols": {"values": {"ECS_HLQ": "ZECS", ...}, "why": ...}`),
    as upper-case name -> value. zECS-style estates ship dataset names with placeholders (`@ecs_hlq@.ZCEXPIRE.
    @environment@`) that an install job fills in; the harness never guesses them -- the case states each one, with
    the reason (a deployment fact, as `csd` and `recovery` are). Absent: none. Anything else is refused by name."""
    if spec is None:
        return {}
    values = spec.get("values") if isinstance(spec, dict) else None
    if (
        not isinstance(values, dict)
        or not values
        or not spec.get("why")
        or set(spec) - {"values", "why"}
        or not all(
            isinstance(k, str) and re.fullmatch(r"[A-Za-z0-9_#$-]+", k)
            and isinstance(v, str) and re.fullmatch(r"[A-Z0-9#$-]{1,8}(\.[A-Z0-9#$-]{1,8})*", v)
            for k, v in values.items()
        )
    ):  # fmt: skip
        raise Unsupported(
            '"install_symbols": {"values": {SYMBOL: VALUE (a dataset qualifier, upper case)}, "why": ...}'
        )
    out = {k.upper(): v for k, v in values.items()}
    if len(out) != len(values):
        raise Unsupported(f'"install_symbols" states a symbol twice (names are not case-sensitive): {sorted(values)}')
    return out


def substitute_install_symbols(name: str, symbols: dict[str, str]) -> str:
    """#5089: `name` (upper-cased) with each `@SYMBOL@` the case states replaced; a symbol it does not state stays in
    the name and is refused by the caller (never guessed)."""
    return _INSTALL_SYMBOL.sub(lambda m: symbols.get(m.group(1).upper(), m.group(0)), name.upper())


def jstr_java(text: str) -> str:
    """#7487: `text` as a Java string literal (a file name has no quote, backslash or control character)."""
    return json.dumps(text)


def _cfg_file_name(case: dict[str, Any], f: dict[str, Any]) -> str:
    """The name the stub's files.cfg gives a CICS file: the CSD's template (`ZC@ID@KEY`) with the case's install symbols
    resolved (`ZC01KEY`), the name the program's FILE option holds at run time; unchanged without a stated symbol."""
    symbols = install_symbols(case.get("install_symbols"))
    return substitute_install_symbols(f["file"], symbols) if symbols else f["file"]


def _template_parts(name: str) -> list[tuple[str, bool]]:
    """`ZC@ID@FILE` as (character, wildcard) steps: an `@SYMBOL@` or a `#` run is one wildcard."""
    parts: list[tuple[str, bool]] = []
    pos = 0
    for m in re.finditer(r"@[^@.\s]+@|#+", name):
        parts += [(c, False) for c in name[pos : m.start()]] + [("", True)]
        pos = m.end()
    return parts + [(c, False) for c in name[pos:]]


def region_instances(case: dict[str, Any], files: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """#7965 (X22): the extra instances of a template the region defines, as `"region_instances": {"values": [NAME, ...],
    "why": ...}` (ZC02FILE beside the case's own ZC01FILE). Each is (name, the template file it instantiates); the
    stub's files.cfg gives it an EMPTY data set and the port's region set holds it, so both sides see the same region.
    Per-instance data is not modelled (one generated table stands behind every instance), so a task that reaches one is
    a Hole in the port. Refused by name: any other shape, a name no template of the case fits, or the case's own."""
    spec = case.get("region_instances")
    if spec is None:
        return []
    values = spec.get("values") if isinstance(spec, dict) else None
    if (
        not isinstance(values, list) or not values or not spec.get("why") or set(spec) - {"values", "why", "datasets"}
        or not all(isinstance(v, str) and re.fullmatch(r"[A-Z0-9$-]{1,8}", v) for v in values)
        or len(set(values)) != len(values)
    ):  # fmt: skip
        raise Unsupported('"region_instances": {"values": [FILE NAME (upper case, 8 characters at most)], "why": ..., '
                          '"datasets": {NAME: {"input": path, "append": path}} (optional)}')  # fmt: skip
    datasets = spec.get("datasets")
    if datasets is not None and not isinstance(datasets, dict):
        raise Unsupported(
            '"region_instances" datasets: a map of instance name to {"input": path}', ["region_instances"]
        )
    for n, ds in (datasets or {}).items():  # #7965 slice 2: the records an instance starts with
        if (
            n not in values or not isinstance(ds, dict) or not isinstance(ds.get("input"), str)
            or set(ds) - {"input", "append", "lengths"} or ds["input"] == "@generate"
        ):  # fmt: skip
            raise Unsupported(f'"region_instances" datasets {n!r}: a name of "values" with {{"input": path, "append": path, "lengths": the lengths of a variable-length file}}',
                              ["region_instances"])  # fmt: skip
    own = {_cfg_file_name(case, f) for f in files}
    out = []
    for v in values:
        fits = [
            f for f in files
            if re.search(r"[@#]", f.get("template", f["file"]))
            and re.fullmatch(
                "".join(".+" if m else re.escape(c) for c, m in _template_parts(f.get("template", f["file"]).upper())), v
            )
        ]  # fmt: skip
        if v in own or len(fits) != 1:
            raise Unsupported(
                f'"region_instances" {v}: not another instance of exactly one template of the case '
                f"(its files: {sorted(own)})",
                ["region_instances"],
            )
        out.append((v, fits[0]))
    return out


def _instance_cfg(
    case: dict[str, Any], files: list[dict[str, Any]], root: str, sc: dict[str, Any] | None = None
) -> str:
    """The files.cfg lines of the extra instances: each a data set under `root` (`/work/files`), none for an instance
    the scenario's region does not install (`undefined_files`, #7965)."""
    lacking = undefined_files(case, sc, files) if sc else []
    return "".join(
        f"{n} {root}/{f['base']}.{n} {f['reclen']} {f['key_offset']} {f['key_length']}{_cfg_flags(case, f)}\n"
        for n, f in region_instances(case, files)
        if n not in lacking
    )


def instance_data(
    case: dict[str, Any], files: list[dict[str, Any]]
) -> dict[str, list[tuple[str, dict[str, Any] | None]]]:
    """#7965 slice 2: per dataset base whose template has an extra instance that states records, EVERY extra instance of
    it as (name, the stated dataset or None). Only those stores are seeded and dumped per instance (the entity's
    VSAM_INSTANCE column); any other store is loaded and dumped exactly as before."""
    stated = (case.get("region_instances") or {}).get("datasets") or {}
    out: dict[str, list[tuple[str, dict[str, Any] | None]]] = {}
    for n, f in region_instances(case, files):
        out.setdefault(f["base"], []).append((n, stated.get(n)))
    return {b: v for b, v in out.items() if any(ds is not None for _, ds in v)}


def instance_records(
    case: dict[str, Any], corpus: Path, files: list[dict[str, Any]], scoped: Any = ()
) -> dict[str, bytes]:
    """#7965 slice 2: the records each extra instance starts with, by instance name (an unstated one: no records).
    `scoped`: the dataset bases whose generated entity carries the instance (slice 3b: the port keeps one Store per
    instance), where two instances may hold one key. Any other store is one shared table, where an instance sharing a
    key with another would overwrite it on the port: refused by name."""
    enc = common.data_encoding(case)
    out: dict[str, bytes] = {}
    for base, insts in instance_data(case, files).items():
        f = next(x for x in files if x["base"] == base)
        reclen, ko, kl = f["reclen"], f["key_offset"], f["key_length"]
        own_name = _cfg_file_name(case, f)
        own = (
            case_file_records(case, corpus, case["datasets"][base], reclen, enc)
            if base in case.get("datasets", {})
            else b""
        )
        groups = [(own_name, own)]
        for n, ds in insts:
            groups.append((n, b"" if ds is None else case_file_records(case, corpus, ds, reclen, enc)))
        seen: dict[bytes, str] = {}
        for n, data in groups:
            for i in range(0, len(data) - reclen + 1, reclen):
                k = data[i + ko : i + ko + kl]
                if seen.setdefault(k, n) != n and base not in scoped:
                    raise Unsupported(
                        f"region_instances: {n} and {seen[k]} both hold key {k!r} of {base}; the entity names no "
                        "instance, so the port keeps one shared table (#7965)", ["region_instances"])  # fmt: skip
            if n != own_name:
                out[n] = data
    return out


def instance_lengths(case: dict[str, Any], corpus: Path, files: list[dict[str, Any]]) -> dict[str, bytes]:
    """#7965 slice 5: a variable-length template's extra instances' `.len` ("HEXKEY LENGTH" per record), by instance name:
    the stub's `<file>.<NAME>.len` and the Java side's input, each instance its own (two instances holding one key keep a
    length each). Only the instances that state records; a fixed-length file has none."""
    stated = (case.get("region_instances") or {}).get("datasets") or {}
    return {
        n: record_lengths(case, corpus, stated[n], f)
        for n, f in region_instances(case, files)
        if n in stated and variable_file(case, f["base"])
    }


def undefined_files(case: dict[str, Any], sc: dict[str, Any], files: list[dict[str, Any]]) -> list[str]:
    """#7954 (X10): the files a scenario's region does NOT install, as `"undefined_files": [FILE, ...]` (the case's CICS
    file names, install symbols resolved). The stub's files.cfg omits them (FILENOTFOUND 12/1) and so does the port's
    region set, which no case-wide list can state: the region always held every file of the case. Refused by name for a
    file the case does not have; `[]` when the key is absent."""
    stated = sc.get("undefined_files")
    if stated is None:
        return []
    known = {_cfg_file_name(case, f) for f in files} | {n for n, _ in region_instances(case, files)}  # #7965
    ok = isinstance(stated, list) and stated and all(isinstance(n, str) for n in stated)
    if not ok or sorted(set(stated) - known):
        raise Unsupported(
            f'scenario {sc.get("name")}: "undefined_files" is a non-empty list of the case\'s CICS file names '
            f"{sorted(known)}, got {stated!r}",
            ["undefined_files"],
        )
    return sorted(set(stated))


def _stated_vsam_file(e: dict[str, Any], dsn: str, definition: dict[str, Any], stated: Any, via: list[str]) -> dict:
    """The stub entry for a file the engine's IDCAMS facts do not key: the case's dataset states `vsam`
    {key_offset, key_length, reclen, why} (#5089 install-symbol names, #7434 a file defined only in the CSD)."""
    vsam = stated if isinstance(stated, dict) else {}
    ints = all(
        isinstance(vsam.get(k), int) and not isinstance(vsam.get(k), bool)
        for k in ("key_offset", "key_length", "reclen")
    )
    if not ints or vsam["key_length"] < 1 or vsam["reclen"] < 1 or vsam["key_offset"] < 0 or not vsam.get("why"):
        raise Unsupported(
            f"CICS file {e['name']}: no IDCAMS DEFINE for {dsn}; the case's dataset {dsn} states "
            "vsam {key_offset, key_length, reclen, why} (the IDCAMS job's KEYS and RECORDSIZE)"
        )
    if (definition.get("record_format") or "").upper() == "V" and vsam.get("variable") is not True:
        raise Unsupported(  # the stub keeps fixed-length records: a V file is stood in for only when stated
            f"CICS file {e['name']}: {dsn} is a variable-length file (RECORDFORMAT(V)); the stub keeps fixed-"
            'length records, so the case\'s vsam must say "variable": true -- every record of the file is the '
            "one length the program writes and reads, stated as reclen (IBM returns each record at its own length)"
        )
    return {"file": e["name"], "dsname": dsn, "base": dsn, "key_offset": vsam["key_offset"],
            "key_length": vsam["key_length"], "reclen": vsam["reclen"],
            "via": [*via, "the case's vsam"]}  # fmt: skip


def stub_files(
    ir: Any,
    program_file: str,
    datasets: dict[str, Any] | None = None,
    symbols: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Each CICS file the program uses: {file, dsname, base (the cluster whose records it
    reads), key_offset, key_length, reclen, via}, from the engine's facts -- the CSD
    DEFINE FILE's DSNAME, then the IDCAMS DEFINE that keys it: a CLUSTER's KEYS, or a
    PATH -> its AIX's KEYS over the AIX's base cluster. Where the facts lack the KEYS or the
    RECORDSIZE (GenApp's adef121.jcl gives both inside the DATA(...) component), the case's
    dataset may state them ("vsam": {"key_offset", "key_length", "reclen"}); the facts win.
    #5089: `symbols` (install_symbols(case["install_symbols"])) resolve the `@NAME@` placeholders of a dataset name,
    on the CSD and the IDCAMS side alike; a placeholder the case does not state is refused, never guessed. An IDCAMS
    job the engine does not read as a define (zECS ships `ZCEXPIRE.idcams`, not JCL) is stated by the case's dataset
    of the resolved name (`vsam`, with its KEYS and RECORDSIZE)."""
    symbols = symbols or {}
    defines: dict[str, Any] = {}
    for f in ir.files.values():
        for d in f.vsam_defines:
            if d.name:
                defines.setdefault(substitute_install_symbols(d.name, symbols), d)
    out = []
    for e in ir.cics_file_lineage():
        if e["program"] != program_file:
            continue
        defs = [d for d in e["definitions"] if d.get("dsname")]
        if not defs:
            stated = _case_csd(e["name"], datasets)
            if stated is None:
                raise Unsupported(f"CICS file {e['name']}: no CSD DEFINE FILE with a DSNAME")
            out.append(stated)
            continue
        dsn = defs[0]["dsname"].upper()
        if symbols:
            dsn = substitute_install_symbols(dsn, symbols)
            if _INSTALL_SYMBOL.search(dsn):
                raise Unsupported(
                    f"CICS file {e['name']}: the dataset name {dsn} holds an install symbol the case does not state"
                )
        d, via = defines.get(dsn), []
        if d is not None and d.kind == "PATH":
            via.append(f"PATH {d.name}")
            d = defines.get((d.related or "").upper())
        stated_vsam = ((datasets or {}).get(dsn) or {}).get("vsam")
        # #5089: a name resolved through the install symbols takes the case's stated vsam, also when the engine now
        # reads the IDCAMS job as a define (its name keeps the placeholders, so its base would not be the dataset's)
        if (d is None or stated_vsam) and symbols and dsn != defs[0]["dsname"].upper():
            out.append(_stated_vsam_file(e, dsn, defs[0], stated_vsam, ["the case's install_symbols"]))
            continue
        if d is None:  # #3656: the engine's candidate join of an IDCAMS name written with installation symbols
            st = next((x for x in ir.vsam_stores() if (x.get("dataset") or "").upper() == dsn and x.get("defined")
                       and (x.get("defined_by") or {}).get("match") == "symbolic"), None)  # fmt: skip
            if st is None and stated_vsam:  # #7434: a CSD-only file (no IDCAMS job at all): the case states its KEYS
                out.append(_stated_vsam_file(e, dsn, defs[0], stated_vsam, []))
                continue
            if st is None or None in (st["key_offset"], st["key_length"], st["record_max"]):
                raise Unsupported(f"CICS file {e['name']}: no IDCAMS DEFINE for {dsn}")
            out.append({"file": e["name"], "dsname": dsn, "base": dsn, "key_offset": st["key_offset"],
                        "key_length": st["key_length"], "reclen": st["record_max"],
                        "via": [f"symbolic {st['defined_by'].get('pattern')}"]})  # fmt: skip
            continue
        key = d
        if d.kind == "AIX":
            via.append(f"AIX {d.name}")
            d = defines.get((d.related or "").upper())
            if d is None:
                raise Unsupported(f"CICS file {e['name']}: AIX {key.name} has no base cluster define")
        base = substitute_install_symbols(d.name, symbols)  # #5089: the define's name with the case's install symbols
        stated = ((datasets or {}).get(base) or {}).get("vsam") or {}
        org = (d.organization or "").upper() if key is d else ""
        if org in ("NONINDEXED", "NUMBERED"):  # #4213: an ESDS (no key, by RBA); #11410: an RRDS (by RRN)
            kind = "ESDS" if org == "NONINDEXED" else "RRDS"
            reclen = d.record_max if d.record_max is not None else stated.get("reclen")
            if reclen is None or (d.record_avg is not None and d.record_avg != reclen):
                raise Unsupported(f"CICS file {e['name']}: {kind} {d.name} without fixed-length records (RECORDSIZE)")
            out.append({"file": e["name"], "dsname": dsn, "base": base, "key_offset": 0, "key_length": 0,
                        "reclen": reclen, "via": via, "organization": kind})  # fmt: skip
            continue
        koff = key.key_offset if key.key_offset is not None else stated.get("key_offset")
        klen = key.key_length if key.key_length is not None else stated.get("key_length")
        reclen = d.record_max if d.record_max is not None else stated.get("reclen")
        if (defs[0].get("record_format") or "").upper() == "V" and stated.get("variable") is True:
            reclen = stated.get("reclen", reclen)  # #5089: a V file's records are all the one length the case states
        if koff is None or klen is None or reclen is None:
            raise Unsupported(f"CICS file {e['name']}: {key.name}'s KEYS or {d.name}'s RECORDSIZE is not in the facts")
        out.append({"file": e["name"], "dsname": dsn, "base": base, "key_offset": koff,
                    "key_length": klen, "reclen": reclen, "via": via})  # fmt: skip
    for f in out:
        # #5089: a CSD file name written with an install symbol (zECS: ZC@ID@FILE) is the resolved name at run time
        # (the program opens ZC01FILE), so the stub's files.cfg must carry that name or every READ is FILENOTFOUND
        resolved = substitute_install_symbols(f["file"], symbols)
        if (
            resolved != f["file"].upper()
        ):  # #7965: a template store keeps its template name (region_instances fits by it)
            f["template"] = f["file"]
        f["file"] = resolved
    out += [r for r in case_runtime_files(datasets) if r["file"] not in {f["file"] for f in out}]
    return sorted(out, key=lambda f: f["file"])


# ---- field values <-> bytes -----------------------------------------------------------
def encode_field(
    value: Any,
    pic: str | None,
    usage: str | None,
    nbytes: int,
    enc: str = common.DEFAULT_DATA_ENCODING,
    sign_separate: bool = False,
    sign_leading: bool = True,
) -> bytes:
    """A value as the field stores it (the inverse of equivalence.decode_field); #3815: text in `enc`.
    SIGN LEADING / TRAILING SEPARATE: the digits and a `+` / `-` byte of its own at that end."""
    if (usage or "").upper() == "POINTER" and not pic:
        # #4270 (C9): only NULL can be given -- binary zeros, on both sides; an address names storage neither side has
        if value is None or str(value).strip() in ("", common.POINTER_NULL):
            return bytes(nbytes)
        raise ValueError(
            f"a POINTER can only be given as {common.POINTER_NULL!r} (an address is not portable): {value!r}"
        )
    num = common._pic_numeric(pic) if pic else None
    if num is None:
        return common.text_bytes(str(value), nbytes, enc)
    signed, digits, scale = num
    n = int((Decimal(str(value)) * (Decimal(10) ** scale)).to_integral_value())
    u = (usage or "DISPLAY").upper()
    if u in ("COMP-3", "PACKED-DECIMAL", "COMPUTATIONAL-3"):
        body = f"{abs(n):0{nbytes * 2 - 1}d}"[-(nbytes * 2 - 1) :]
        return bytes.fromhex(body + ("d" if n < 0 else ("c" if signed else "f")))
    if u in ("COMP", "COMP-4", "COMP-5", "BINARY", "COMPUTATIONAL", "COMPUTATIONAL-4", "COMPUTATIONAL-5"):
        return n.to_bytes(nbytes, "big", signed=signed)
    text = f"{abs(n):0{digits}d}"[-digits:]
    if sign_separate:
        mark = "-" if n < 0 else "+"
        return (mark + text if sign_leading else text + mark).encode(enc)
    if signed:
        last = int(text[-1])
        pos, neg = common.zoned_sign_characters(common.sign_page(enc))  # cp037: `{ABCDEFGHI` / `}JKLMNOPQR`
        text = text[:-1] + (neg[last] if n < 0 else pos[last])
    return text.encode(enc)


def encode_record(
    fields: list[dict[str, Any]], values: dict[str, Any], fill: bytes, enc: str = common.DEFAULT_DATA_ENCODING
) -> bytes:
    """A record from {field name: value}; every field not named is `fill` (for a COMMAREA,
    INITIALIZE's spaces / zeros; for map input, the nulls CICS leaves in an untouched field). #3815: in `enc`."""
    size = max((f["offset"] + f["bytes"] for f in fields), default=0)
    rec = bytearray(size)
    names = {f["name"] for f in fields}
    unknown = sorted(set(values) - names)
    if unknown:
        raise ValueError(f"no such field(s): {', '.join(unknown)}")
    for f in fields:
        sl = slice(f["offset"], f["offset"] + f["bytes"])
        if isinstance(values.get(f["name"]), bytes):  # already the field's bytes
            rec[sl] = values[f["name"]][: f["bytes"]].ljust(f["bytes"], " ".encode(enc))
        elif f["name"] in values:
            rec[sl] = encode_field(values[f["name"]], f["pic"], f["usage"], f["bytes"], enc,
                                   f.get("sign_separate", False), f.get("sign_leading", True))  # fmt: skip
        elif fill == b"init":
            num = common._pic_numeric(f["pic"]) if f["pic"] else None
            rec[sl] = encode_field(0 if num else "", f["pic"], f["usage"], f["bytes"], enc,
                                   f.get("sign_separate", False), f.get("sign_leading", True))  # fmt: skip
        else:
            rec[sl] = fill * f["bytes"]
    return bytes(rec)


def commarea_record(fields: list[dict[str, Any]], values: dict[str, Any], enc: str) -> bytes:
    """#4765: a scenario's COMMAREA, the whole record -- every occurrence of a table (`fields`: commarea_fields(...,
    occurrences=True)), each field not named INITIALIZEd, as INITIALIZE does a group's every occurrence. A value named
    as the DTO names it (COMM-EYE: an OCCURS group's field, listed once) is the first occurrence's (COMM-EYE(1))."""
    first = {f["base"]: f["name"] for f in fields if f.get("subscripts") and all(k == 1 for k in f["subscripts"])}
    width = {f["name"]: f["bytes"] for f in fields}
    named = {first.get(k, k): v for k, v in raw_commarea_bytes(values).items()}
    for k, v in named.items():
        if isinstance(v, bytes) and k in width and len(v) != width[k]:
            raise ValueError(f"COMMAREA {k}: hex is {len(v)} bytes, the field is {width[k]}")
    return encode_record(fields, named, b"init", enc)


def raw_commarea_bytes(values: dict[str, Any]) -> dict[str, Any]:
    """#6072: a COMMAREA value `{"hex": "F1F2..."}` is the field's raw bytes -- storage no PICTURE can say, such as
    letters in a PIC 9 field for an IS NUMERIC false arm. Every other value is returned as stated."""
    return {k: bytes.fromhex(v["hex"]) if isinstance(v, dict) and set(v) == {"hex"} else v for k, v in values.items()}


def raw_names_of(sc: dict[str, Any]) -> set[str]:
    """#6072: the scenario's COMMAREA fields stated as raw bytes (none when it has no COMMAREA)."""
    return raw_commarea_names(sc["commarea"]) if sc.get("commarea") is not None else set()


def raw_commarea_names(values: dict[str, Any]) -> set[str]:
    """#6072: the COMMAREA fields a scenario states as raw bytes."""
    return {k for k, v in values.items() if isinstance(v, dict) and set(v) == {"hex"}}


class AlnumText(str):
    """#7486: a COMMAREA value read from an alphanumeric (non-numeric PIC) field. It compares as bytes, never as a
    number: PIC X "         1" and "0000000001" are different storage (`cics_compare._same_commarea`)."""


def decode_record(data: bytes, fields: list[dict[str, Any]], enc: str = common.DEFAULT_DATA_ENCODING,
                  keep_nulls: bool = False, exact: bool = False, unnamed: bool = False) -> dict[str, str]:  # fmt: skip
    """{field name: value as text} -- numeric fields as exact decimals, text with trailing
    spaces and nulls dropped (a screen shows neither). #3815: text and zoned bytes read in `enc`.
    `keep_nulls`: a text ending in LOW-VALUES kept whole -- a COMMAREA handed to the Java side, whose DTO codec pads
    with spaces: COTRTLIC's unfetched rows are LOW-VALUES, and the program protects exactly those.
    `exact` (#4635): a text keeps its LOW-VALUES -- only the trailing spaces are dropped -- so a field the task left
    LOW-VALUES and one it left spaces are different values, as they are to the next program (`IF X = SPACES OR
    LOW-VALUES` exists because they differ). For the COMMAREA a task returns; a screen still shows neither.
    #4765: a layout with every occurrence (layout_fields(..., occurrences=True)) is read by `data`'s own OCCURS
    DEPENDING ON counts (common.active_fields): an occurrence past its table's count is not part of the record.
    #4778 `unnamed`: a FILLER too, as its bytes (hex), keyed by where it lies (FILLER@217): a COMMAREA's FILLER is its
    caller's storage, which holds what the program left there (CBSA's CUSTCTRL DFHCOMMAREA ends in 217 bytes of it).
    Read so on both sides only when both are bytes: a DTO has no property for it (cics_compare.compare_events: `commarea_dto`)."""
    out = {}
    for f in common.active_fields(data, fields, enc):
        if f["name"] == "FILLER":  # unnamed: no DTO property holds it, and several would share one key
            raw = data[f["offset"] : f["offset"] + f["bytes"]]
            if unnamed and len(raw) == f["bytes"]:
                out[f"FILLER@{f['offset']}"] = raw.hex().upper()
            continue
        raw = data[f["offset"] : f["offset"] + f["bytes"]]
        if len(raw) < f["bytes"]:
            continue
        v = common.decode_field(raw, f["pic"], f["usage"], common.sign_page(enc), f.get("sign_separate", False),
                                enc)  # fmt: skip
        if v == common.POINTER_NULL and f["usage"] == "POINTER":
            # #4270 (C9): NULL is what the Java DTO carries as null (DetCics.pointerOut): absent, as `cics_compare._same` reads it
            out[f["name"]] = None
        elif not isinstance(v, str):
            out[f["name"]] = str(v)
        else:
            if exact:
                text = v.rstrip(" ")
            else:
                text = v if keep_nulls and v.rstrip(" ").endswith("\x00") else v.rstrip(" \x00")
            out[f["name"]] = AlnumText(text)
    return out


def justified(text: str, width: int, justify: str) -> str:
    """#5082 (X54): what BMS leaves in an input field whose DFHMDF says JUSTIFY=(LEFT|RIGHT[,BLANK|ZERO]) (IBM CICS TS,
    DFHMDF): the text typed, without its trailing blanks, at the left or right end of the field, the rest filled with
    blanks or zeros. The DFHMDF's JUSTIFY only: a field with none is the text as typed, as before."""
    typed = text.rstrip(" ")
    fill = "0" if "ZERO" in justify else " "
    if "RIGHT" in justify:
        return typed[-width:].rjust(width, fill)
    return typed[:width].ljust(width, fill)


@functools.lru_cache(maxsize=256)
def bms_justify(corpus: Path, map_name: str) -> dict[str, str]:
    """{symbolic input field (<name>I): its DFHMDF JUSTIFY, "RIGHT,ZERO"} of a map, from the corpus's BMS sources (the
    engine's own reading of them, gitgalaxy.core.bms_screen_fields); a map with no JUSTIFY field gives {}."""
    from gitgalaxy.core.bms_screen_fields import bms_screen_fields
    from gitgalaxy.core.source_text import read_source
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_screen_forge import _justify

    out: dict[str, str] = {}
    for p in sorted(corpus.rglob("*.bms")):
        if ".git" in p.parts:
            continue
        rows = bms_screen_fields(read_source(p).text)
        maps = {r["ordinal"] for r in rows if r["kind"] == "map" and (r["name"] or "").upper() == map_name.upper()}
        for r in rows:
            if r["kind"] == "field" and r["parent_ordinal"] in maps and r["name"] and _justify(r):
                out[r["name"].upper() + "I"] = _justify(r)
    return out


def map_input(fields: list[dict[str, Any]], values: dict[str, str], enc: str = common.DEFAULT_DATA_ENCODING,
              justify: dict[str, str] | None = None) -> bytes:  # fmt: skip
    """A RECEIVE MAP input area: nulls everywhere, and for each field the user typed in
    ({"ACCTSIDI": "00000000011"}) its data and its length (<name>L). `justify` (#5082): the fields whose DFHMDF
    says JUSTIFY, by symbolic name: their data is as BMS justifies it; the length is that of the text typed."""
    typed: dict[str, Any] = {}
    width = {f["name"]: f["bytes"] for f in fields}
    for field, text in values.items():
        if "(" in field:  # #5076: the Java side's typed values are keyed by the BMS name, not by a subscript
            raise Unsupported(f"RECEIVE MAP: {field} -- typing into one occurrence of a repeated field is not "
                              "modelled", ["BMS OCCURS input"])  # fmt: skip
        placed = (
            justified(text, width[field], justify[field]) if justify and field in justify and field in width else text
        )
        typed[field] = placed.encode(enc)  # what was typed, whatever the field's PICIN
        typed[field[:-1] + "L"] = len(text.rstrip())
    return encode_record(fields, typed, b"\x00", enc)


# ---- running a case -------------------------------------------------------------------
def csd_programs(corpus: Path, case: dict[str, Any]) -> list[str] | None:
    """The programs the case's CSD (its "csd": a DFHCSDUP listing in the corpus) defines, or None: every program
    is defined. With autoinstall off, an XCTL / LINK / INQUIRE of any other is PGMIDERR (CardDemo's admin menu
    lists COTRTLIC / COTRTUPC, which its base CSD does not define: 'This option is not installed ...')."""
    if not case.get("csd"):
        return None
    text = (corpus / case["csd"]).read_text(encoding="latin-1")
    return sorted(set(re.findall(r"DEFINE\s+PROGRAM\(([A-Z0-9@#$]{1,8})\)", text)))


def undefined_programs(case: dict[str, Any]) -> list[str]:
    """#7589: the programs the case states are not defined in the region (`"undefined_programs"`, a deployment fact like
    `csd`): a LINK / XCTL / INQUIRE / LOAD / RELEASE of one is PGMIDERR (RESP2 1) on both sides, as IBM documents. Another
    untranslated program is still refused (NOPROGRAM), so the list is a deny-list. Absent: none."""
    names = case.get("undefined_programs")
    if names is None:
        return []
    own = {case.get("program"), *(x["program"] for x in case.get("programs", []))}
    if not isinstance(names, list) or not all(
        isinstance(n, str) and re.fullmatch(r"[A-Z0-9@#$]{1,8}", n) for n in names
    ):
        raise Unsupported('"undefined_programs" is a list of program names (1-8 characters of A-Z 0-9 @ # $)')
    if bad := sorted(set(names) & own):
        raise Unsupported(f'"undefined_programs" names {", ".join(bad)}, a program the case runs')
    return sorted(set(names))


def csd_tdqueues(corpus: Path, case: dict[str, Any]) -> list[str] | None:
    """The transient-data queues the case's CSD defines (DEFINE TDQUEUE), or None: every queue is defined."""
    types = csd_tdqueue_types(corpus, case)
    return None if types is None else sorted(types)


def csd_tdqueue_types(corpus: Path, case: dict[str, Any]) -> dict[str, str] | None:
    """#5079 (X57): each queue the CSD defines and its TYPE (INTRA, EXTRA, INDIRECT, REMOTE; "" when the definition
    states none), or None: every queue is defined. A queue defined twice keeps its last TYPE."""
    if not case.get("csd"):
        return None
    text = (corpus / case["csd"]).read_text(encoding="latin-1")
    out: dict[str, str] = {}
    for m in re.finditer(r"DEFINE\s+TDQUEUE\(([A-Z0-9@#$]{1,4})\)(.*?)(?=\bDEFINE\b|\Z)", text, re.S):
        kind = re.search(r"\bTYPE\(\s*([A-Z]+)\s*\)", m.group(2))
        out[m.group(1)] = kind.group(1) if kind else ""
    return out


_TD_ATTRS = ("RECOVSTATUS", "TYPEFILE", "OPENTIME", "INDIRECTNAME", "TRIGGERLEVEL", "TRANSID")


def csd_tdqueue_attrs(corpus: Path, case: dict[str, Any]) -> dict[str, dict[str, str]]:
    """#5168 (X61): the attributes of each DEFINE TDQUEUE beyond its TYPE that decide what a transient-data command does
    (RECOVSTATUS, TYPEFILE, OPENTIME, INDIRECTNAME, TRIGGERLEVEL, TRANSID), only those the definition states; a queue defined
    twice keeps its last. Empty when the case has no CSD."""
    if not case.get("csd"):
        return {}
    text = (corpus / case["csd"]).read_text(encoding="latin-1")
    out: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"DEFINE\s+TDQUEUE\(([A-Z0-9@#$]{1,4})\)(.*?)(?=\bDEFINE\b|\Z)", text, re.S):
        found = {k: v.upper() for k in _TD_ATTRS if (a := re.search(rf"\b{k}\(\s*([A-Z0-9@#$]+)\s*\)", m.group(2)))
                 for v in [a.group(1)]}  # fmt: skip
        out[m.group(1)] = found
    return {q: a for q, a in out.items() if a}


def td_seed(case: dict[str, Any], sc: dict[str, Any]) -> dict[str, list[str]]:
    """#5168 (X61): the transient-data queues' records when the task starts ({"QUEUE": [record text, ...]}), the scenario's "td",
    else the case's: an intrapartition queue's, or an open extrapartition input queue's data set. Text the data's encoding holds
    whole (the stub gets its bytes in that encoding, CicsTask the text); a character the page lacks is refused."""
    seed = sc.get("td", case.get("td")) or {}
    enc = common.data_encoding(case)
    for q, items in seed.items():
        if not (0 < len(q) <= 4 and q.isascii() and isinstance(items, list) and all(isinstance(i, str) for i in items)):
            raise Unsupported(
                f'scenario {sc.get("name")}: "td" maps a queue name (1-4, ASCII) to a list of record texts'
            )
        for i in items:
            try:
                whole = i.encode(enc).decode(enc) == i
            except UnicodeError:
                whole = False
            if not whole:
                raise Unsupported(f'scenario {sc.get("name")}: "td" record {i!r} does not round-trip through {enc}')
    return seed


def commarea_fields(corpus: Path, case: dict[str, Any], occurrences: bool = False) -> list[dict[str, Any]]:
    """The COMMAREA layout: the case's (copybook, record) segments laid end to end. A segment in a program's
    own source (CardDemo's COUSR02C: COPY COCOM01Y then its own 05 items in the same 01) finds the COPY
    members in the case's copy_dirs. #4765 `occurrences`: every occurrence of an OCCURS item a field of its own
    (layout_fields): the layout a COMMAREA a task leaves is READ by, so a table is compared whole; without it, the
    layout a scenario's COMMAREA is built from (its fields as the DTO names them)."""
    if "commarea" not in case:
        raise Unsupported('the case does not describe its COMMAREA: "commarea": {"segments": [...]}, or "commarea": '
                          "null for a program that takes none", ["COMMAREA"])  # fmt: skip
    if case["commarea"] is None:  # #4270: the program takes no COMMAREA (an empty LINKAGE SECTION): EIBCALEN 0
        return []
    if not case["commarea"].get("segments"):
        raise Unsupported('"commarea": {"segments": []} describes nothing: "commarea": null for a program that takes '
                          "none", ["COMMAREA"])  # fmt: skip
    out, at = [], 0
    for seg in case["commarea"]["segments"]:
        src = corpus / seg["copybook"]
        dirs = [src.parent, *(common.copy_dir(corpus, d) for d in case.get("copy_dirs", [])), corpus]
        fields = common.layout_fields(corpus, seg["copybook"], seg["record"], dirs, occurrences)
        out += [dict(f, offset=f["offset"] + at) for f in fields]
        at += max(f["offset"] + f["bytes"] for f in fields)
    return out


def return_fields(corpus: Path, case: dict[str, Any], occurrences: bool = False) -> list[dict[str, Any]]:
    """#7366 (PCIMMA): the layout a task's RETURN / XCTL COMMAREA is READ by when the program takes none
    (`"commarea": null`) and passes a WORKING-STORAGE record (RETURN TRANSID COMMAREA(WS-CA)): the case's
    `"return_commarea": {"segments": [...]}`, same shape as `commarea`. Read side only -- a scenario cannot state it.
    [] when the case states none; refused by name beside a typed `commarea`, or with no segments."""
    if "return_commarea" not in case:
        return []
    if case.get("commarea") is not None:
        raise Unsupported('"return_commarea" is for a case with "commarea": null; a typed COMMAREA is read by '
                          '"commarea"', ["COMMAREA"])  # fmt: skip
    segments = (case["return_commarea"] or {}).get("segments")
    if not segments:
        raise Unsupported('"return_commarea": {"segments": []} describes nothing', ["COMMAREA"])
    return commarea_fields(corpus, {**case, "commarea": {"segments": segments}}, occurrences)


def commarea_length(sc: dict[str, Any], ca_fields: list[dict[str, Any]]) -> int | None:
    """#4270 (oracle_assumptions.md X23): a scenario's stated EIBCALEN, `"commarea_length": N` -- the caller passed
    the first N bytes of the COMMAREA record and no more (GenApp's `IF EIBCALEN < 91`, its '98' "COMMAREA too short"
    returns). Both sides give the program exactly N bytes: the stub's guard page (GGCAREA) and the det port's
    DFHCOMMAREA (CicsTask.withExactCommarea) stop a reference past them, judged up to it. None when not stated.
    #4049: 0 is EIBCALEN 0 with the COMMAREA record present (a program that tests EIBCALEN first, COSGN00C, takes its
    first-entry branch; one that touches DFHCOMMAREA is stopped at the reference, as for any shorter length)."""
    n = sc.get("commarea_length")
    if n is None:
        return None
    whole = max((f["offset"] + f["bytes"] for f in ca_fields), default=0)
    if sc.get("commarea") is None or not ca_fields:
        raise Unsupported(f"scenario {sc['name']}: a commarea_length with no COMMAREA", ["COMMAREA"])
    if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= whole:
        raise Unsupported(f"scenario {sc['name']}: commarea_length {n!r} is not a length of the {whole}-byte COMMAREA "
                          "(0 to its length)", ["COMMAREA"])  # fmt: skip
    return n


def commarea_tail(sc: dict[str, Any], ca_fields: list[dict[str, Any]]) -> bytes:
    """#7954 (register X10): a scenario's `"commarea_tail_hex": "<hex>"` is the bytes the LINK caller's area carries PAST
    the typed record (GenApp's 101-byte ERROR-MSG over a 99-byte DTO; here a CBSA program's byte[] entry). Both sides
    get record + tail (commarea.exact / the port's `area`), EIBCALEN is the total, and the area each left at the task's
    end is compared whole (`caller_bytes_diff`), the tail included. b"" when the scenario states none. Refused by name
    without a typed COMMAREA or `link_bytes` (the byte entry is the one that passes the area as bytes), and with
    `dto_entry`, `commarea_length` or `commarea_hex`, each of which states the area another way."""
    raw = sc.get("commarea_tail_hex")
    if raw is None:
        return b""
    name = sc.get("name")
    if not ca_fields or sc.get("commarea") is None:
        raise Unsupported(f'scenario {name}: "commarea_tail_hex" with no typed COMMAREA', ["COMMAREA"])
    for other in ("dto_entry", "commarea_length", "commarea_hex"):
        if sc.get(other) is not None:
            raise Unsupported(f'scenario {name}: "commarea_tail_hex" with "{other}"', ["COMMAREA"])
    if not sc.get("link_bytes"):
        raise Unsupported(f'scenario {name}: "commarea_tail_hex" needs "link_bytes": true (the area is passed as bytes)',
                          ["COMMAREA"])  # fmt: skip
    if not isinstance(raw, str) or not raw or not re.fullmatch(r"(?:[0-9A-Fa-f]{2})+", raw):
        raise Unsupported(f'scenario {name}: "commarea_tail_hex" is a non-empty string of hex byte pairs',
                          ["COMMAREA"])  # fmt: skip
    return bytes.fromhex(raw)


def untyped_commarea(case: dict[str, Any], sc: dict[str, Any], ca_fields: list[dict[str, Any]]) -> bytes | None:
    """#5859 (ZECSNC, an HLASM program: its DSECT is no copybook, so the case has `"commarea": null` and no layout): a
    scenario's `"commarea_hex": "<hex>"` is the exact bytes the caller passed (in the case's data page, as the stub
    reads them; the port gets them in the region's), so EIBCALEN is their count -- the
    shorter, longer or exact lengths a program tests EIBCALEN against. Both sides get those bytes and no more
    (commarea.exact / CicsTask(..., byte[], length)). None when the scenario states none; refused by name when it is
    not hex, is empty (EIBCALEN 0 is the absence of the key), or mixes with a typed COMMAREA.
    #7954 (X10): a TYPED case takes it too: a caller with no typed layout (the program's `byte[]` entry), whose area is
    any bytes. Without `"link_bytes": true` the task is entered by runTask with them as its COMMAREA (the java-facade's
    typed handleLink cannot carry them, so it runs runTask too and `entries` says so); with it, through
    handleLink(request, byte[]). The program still reads them through its own layout; the area each side left is
    compared whole (`caller_bytes_diff`).
    #7954 (X10): `"entry_only": true` (with `commarea_hex`, no `link_bytes`) gives the port the bytes as its COMMAREA
    alone, with no link area (`_java_untyped_commarea` states none), as a det caller's RETURN / XCTL passes them
    (DetCics.commareaOut): the generated byte[] entry copy is then what fills DFHCOMMAREA, not overwritten by the
    `task.linkArea()` re-copy (#7589), so a mutant of that copy shows in the program's own events."""
    raw = sc.get("commarea_hex")
    name = sc.get("name")
    if sc.get("entry_only") is not None:  # #7954 (X10): the bytes reach the byte[] entry alone, no link area
        if sc["entry_only"] is not True or raw is None or sc.get("link_bytes"):
            raise Unsupported(f'scenario {name}: "entry_only" is true, needs "commarea_hex" and refuses "link_bytes"',
                              ["COMMAREA"])  # fmt: skip
    if raw is None:
        return None
    typed = bool(ca_fields) or case.get("commarea") is not None
    if sc.get("commarea") is not None or sc.get("commarea_length") is not None:
        raise Unsupported(f'scenario {name}: "commarea_hex" with "commarea" / "commarea_length"', ["COMMAREA"])
    if typed:
        for other in ("dto_entry", "commarea_tail_hex"):
            if sc.get(other) is not None:
                raise Unsupported(f'scenario {name}: "commarea_hex" with "{other}"', ["COMMAREA"])
    if not isinstance(raw, str) or not raw or not re.fullmatch(r"(?:[0-9A-Fa-f]{2})+", raw):
        raise Unsupported(f'scenario {name}: "commarea_hex" is a non-empty string of hex byte pairs (EIBCALEN 0: '
                          "state no COMMAREA)", ["COMMAREA"])  # fmt: skip
    return bytes.fromhex(raw)


# #4950 (X18): the characters IBM's PUT CONTAINER page allows in a channel / container name ("A-Z a-z 0-9 $ @ # / % ?
# ! : | " = , ; > . - and _"). RUN TRANSID's page also lists & < and the not sign, PUT CONTAINER's does not: the pages
# disagree, so the harness refuses them, as both runtimes do (ggcics.c, the forge's NAME_CHARS)
_CICS_NAME_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ" + "abcdefghijklmnopqrstuvwxyz" + "0123456789" + '$@#/%?!:|"=,;>.-_'


def _cics_name_problem(name: Any) -> str | None:
    """Why `name` is not a channel / container name the harness hands both runtimes, or None when it is."""
    if not isinstance(name, str) or not 1 <= len(name) <= 16:
        return "a name of 1 to 16 characters"
    for ch in name:
        if ch in "&<\u00ac":
            return (f"character {ch!r}: IBM's RUN TRANSID page allows it, its PUT CONTAINER page does not "
                    "(the pages disagree, so it is refused)")  # fmt: skip
        if ch not in _CICS_NAME_CHARS:
            return f"character {ch!r}, outside IBM's set (A-Z a-z 0-9 $ @ # / % ? ! : | \" = , ; > . - _; no blank)"
    return None


def scenario_channel(case: dict[str, Any], sc: dict[str, Any]) -> dict[str, Any] | None:
    """#4270 (oracle_assumptions.md X24): the channel a scenario's task starts with -- `"channel": {"name": N,
    "containers": {C: {"text": T | "hex": H, "datatype": "BIT" | "CHAR"}}}`, what a RUN TRANSID CHANNEL parent or a
    LINK CHANNEL caller passed (the async credit-card services' MYCHANNEL / INPUTCONTAINER). Both sides make it the
    first program's current channel. Text is in the case's data page; the data type defaults to BIT, as PUT
    CONTAINER's does. {"name", "containers": [{"name", "data": bytes, "bit"}]}, None when not stated."""
    ch = sc.get("channel")
    if ch is None:
        return None
    where = f"scenario {sc['name']}: channel"
    if not isinstance(ch, dict):
        raise Unsupported(f"{where}: an object with a name", ["CHANNEL"])
    problem = _cics_name_problem(ch.get("name", ""))
    if problem:
        raise Unsupported(f"{where} name {ch.get('name')!r}: {problem}", ["CHANNEL"])
    out = []
    for name, spec in (ch.get("containers") or {}).items():
        problem = _cics_name_problem(name)
        if problem:
            raise Unsupported(f"{where} container {name!r}: {problem}", ["CHANNEL"])
        if not isinstance(spec, dict) or ("text" in spec) == ("hex" in spec):
            raise Unsupported(f"{where} container {name!r}: one of text / hex", ["CHANNEL"])
        if spec.get("datatype", "BIT") not in ("BIT", "CHAR"):
            raise Unsupported(f"{where} container {name}: datatype BIT or CHAR", ["CHANNEL"])
        data = spec["text"].encode(common.data_encoding(case)) if "text" in spec else bytes.fromhex(spec["hex"])
        out.append({"name": name, "data": data, "bit": spec.get("datatype", "BIT") == "BIT"})
    return {"name": ch["name"], "containers": out}


def _channel_json(case: dict[str, Any], sc: dict[str, Any]) -> dict[str, Any] | None:
    """The scenario's channel (scenario_channel) as the generated Java test reads it: each container's bytes in hex."""
    chan = scenario_channel(case, sc)
    if chan is None:
        return None
    return {"name": chan["name"], "containers": [{"name": k["name"], "hex": k["data"].hex().upper(), "bit": k["bit"]}
                                                 for k in chan["containers"]]}  # fmt: skip


def case_child_programs(case: dict[str, Any]) -> dict[str, str]:
    """#4950: the program each transaction a RUN TRANSID child may run runs (`"child_programs": {TRANSID: PROGRAM}`, a
    deployment fact the case states, as the CSD's TRANSACTION definitions give it); each program one of the case's
    "programs". Absent, none: a child the parent's wait would dispatch is refused (both runtimes)."""
    kids = case.get("child_programs")
    if kids is None:
        return {}
    programs = {x["program"].upper() for x in case.get("programs", [])}
    if not isinstance(kids, dict) or not all(
        isinstance(t, str) and re.fullmatch(r"[A-Z0-9@#$]{1,4}", t) and isinstance(p, str) and p.upper() in programs
        for t, p in kids.items()
    ):
        raise Unsupported('"child_programs": {TRANSID: PROGRAM}, each program one of the case\'s "programs"',
                          ["RUN TRANSID"])  # fmt: skip
    return {t: p.upper() for t, p in kids.items()}


# #4950 (X18, R1): what a RUN TRANSID child may not do -- a region resource the stub keeps no event of; the rest
# (files, transient data, START, a terminal) both runtimes refuse at the command. #11188: the child shares its parent's
# temporary storage, and the store also holds transient data's state, so the TD commands with no event are refused here
_CHILD_STATIC = re.compile(
    r"(?is)\bEXEC\s+(?:SQL\b|CICS\s+(?:ENQ|DEQ|(?:GET|UPDATE|DELETE|DEFINE|QUERY|REWIND)\s+D?COUNTER|"
    r"(?:SET|INQUIRE)\s+TDQUEUE|DELETEQ\s+TD)\b)"
)


_CHILD_ENQ = re.compile(r"(?is)\bEXEC\s+CICS\s+(ENQ|DEQ)\b(.*?)\bEND-EXEC")


def _task_private_enq(source: str, body: str) -> bool:
    """#5089: an ENQ / DEQ that no other task can contend for -- RESOURCE names a data area (no LENGTH: IBM then serialises on
    the area's ADDRESS, "it is the location (address) of the data area in storage that matters, not its contents") that the
    program declares in its own WORKING-STORAGE, which every task has its own copy of. Such a resource is held by this task
    alone whatever else runs, so the command is unobservable: no event, no order against a parent or a sibling."""
    m = re.search(r"(?is)\bRESOURCE\s*\(\s*([A-Z0-9][A-Z0-9-]*)\s*\)", body)
    if not m or re.search(r"(?i)\bLENGTH\s*\(", body):
        return False
    ws = re.split(r"(?im)^.{6} +LINKAGE\s+SECTION\.", source, maxsplit=1)[0]
    ws = re.split(r"(?im)^.{6} +WORKING-STORAGE\s+SECTION\.", ws, maxsplit=1)
    return len(ws) == 2 and bool(re.search(rf"(?im)^.{{6}} +\d{{1,2}}\s+{re.escape(m.group(1))}(?=[\s.])", ws[1]))


def child_region_resource(source: str) -> str | None:
    """#4950 (X18, R1) / #5089: the first statement of a RUN TRANSID child's program that holds a region resource with no
    event of its own (SQL, a counter, an ENQ / DEQ another task could contend for), as its text; None when there is none."""
    private = {m.start(): _task_private_enq(source, m.group(2)) for m in _CHILD_ENQ.finditer(source)}
    for m in _CHILD_STATIC.finditer(source):
        if not private.get(m.start()):
            return m.group(0)
    return None


def case_transactions(case: dict[str, Any]) -> list[str]:
    """#4270: the transactions the case's region defines (`"transactions": [...]`, a deployment fact the case states:
    RUN TRANSID / START of any other is TRANSIDERR); absent, every transaction is defined, as before."""
    tx = case.get("transactions")
    if not isinstance(tx, list) or not all(isinstance(t, str) and re.fullmatch(r"[A-Z0-9@#$]{1,4}", t) for t in tx):
        raise Unsupported('"transactions": a list of 1- to 4-character transaction ids', ["TRANSACTIONS"])
    return sorted(set(tx))


def task_containers(path: Path) -> dict[str, Any] | None:
    """#4270 (X24): the stub's containers.out (GGCEND: the first program's current channel at task end, `CHANNEL N`
    then `NAME HEX` per container) as the CONTAINERS event compares it; None when the task had no current channel."""
    if not path.is_file():
        return None
    lines = path.read_text(encoding="ascii").splitlines()
    containers = {}
    for ln in lines[1:]:
        name, _, data = ln.partition(" ")
        containers[name] = data.strip().upper()
    return {"channel": lines[0].split(" ", 1)[1].strip(), "containers": containers}


def screen_fields(corpus: Path, case: dict[str, Any], map_name: str, side: str) -> list[dict[str, Any]]:
    scr = case["screens"][map_name]
    return screen_layout(corpus, str(common.case_path(corpus, scr["copybook"])), scr[side])


def screen_layout(corpus: Path, copybook: str, record: str) -> list[dict[str, Any]]:
    """A symbolic map's layout (one side's record), as a screen is compared: every occurrence of a repeated field
    (BMS OCCURS=, an OCCURS in its symbolic map) is a field of its own, named by its subscript (ACCOUNTO(3)), as a
    COMMAREA's (#4765) is -- a compare that read only the first would call a differing second occurrence equal
    (#4778, #5076). `screen_key` gives each its screen name. An OCCURS DEPENDING ON in a map is refused by name: a
    generated symbolic map has none, and which occurrences a screen holds would be a guess."""
    fields = common.layout_fields(corpus, copybook, record, occurrences=True)
    if any(f.get("odo") for f in fields):
        raise Unsupported(f"{record} ({copybook}): a symbolic map with OCCURS DEPENDING ON -- which occurrences the "
                          "screen holds is not stated", ["BMS OCCURS DEPENDING ON"])  # fmt: skip
    return fields


def screen_key(f: dict[str, Any]) -> tuple[str, str]:
    """(screen name, kind letter) of a symbolic-map field: ACCOUNTO(3) -> ("ACCOUNT.3", "O"), COMPANYO -> ("COMPANY",
    "O"). The name is the BMS field's, the occurrence after a dot, as the generated screen's screenValues() keys it."""
    base = f.get("base") or f["name"]
    return base[:-1] + "".join(f".{k}" for k in f.get("subscripts") or []), base[-1:]


# #4023 follow-up: the conditions a scenario may inject, by name -> their DFHRESP numbers (the spec's, #4270 spec PR 3)
CICS_RESP = {c: DFHRESP[c] for c in ("NORMAL", "FILENOTFOUND", "NOTFND", "DUPREC", "DUPKEY", "INVREQ", "IOERR", "NOSPACE",
                                     "NOTOPEN", "ILLOGIC", "LENGERR", "PGMIDERR", "NOTAUTH", "DISABLED", "LOADING",
                                     "ENDFILE", "TERMIDERR", "ITEMERR", "TRANSIDERR", "QIDERR", "SYSIDERR",
                                     "ISCINVREQ", "LOCKED", "ENQBUSY", "QBUSY", "INVMPSZ", "TSIOERR", "EXPIRED", "USERIDERR")}  # fmt: skip


def case_file_records(case: dict[str, Any], corpus: Path, spec: dict[str, Any], reclen: int, enc: str) -> bytes:
    """A CICS file's records: its dataset's `input`, then (#4049) the records of `append` -- a case's own file of
    records added after the corpus's (the test-strengthening loop's new accounts, customers ...)."""
    data = common._fixed(common._input_path(case, corpus, spec["input"]), reclen, enc)
    if spec.get("append"):
        data += common._fixed(common._input_path(case, corpus, spec["append"]), reclen, enc)
    return data


def variable_file(case: dict[str, Any], base: str) -> bool:
    """#6839 (row D): a RECORDFORMAT(V) KSDS the case states `"variable": true` -- each record keeps the length it was
    written with (IBM, EXEC CICS WRITE / REWRITE LENGTH), and READ returns it."""
    spec = (case.get("datasets") or {}).get(base) or {}
    return (spec.get("vsam") or {}).get("variable") is True


def record_lengths(case: dict[str, Any], corpus: Path, spec: dict[str, Any], f: dict[str, Any]) -> bytes:
    """#6839: a variable-length file's `.len` (the stub's, and the Java side's input): "HEXKEY LENGTH" per record the
    dataset states a length for; a record without one is its slot's reclen. `"lengths"` is {"<key bytes, hex>": n},
    or "lines": each record of the dataset's input (and `append`), a line of the file, is as long as its line (the
    records the case writes as lines are the records as written, which the fixed slots pad)."""
    lengths = spec.get("lengths") or {}
    if lengths == "lines":
        enc = common.data_encoding(case)
        if not common.ascii_compatible(enc):
            raise Unsupported(f'"lengths": "lines" for {f["base"]}: a seed in {enc} (not ASCII-compatible)')
        lengths = {}
        ko, kl, reclen = f["key_offset"], f["key_length"], f["reclen"]
        for part in ("input", "append"):
            if not spec.get(part):
                continue
            for ln in common._input_path(case, corpus, spec[part]).read_bytes().split(b"\n"):
                ln = ln[:-1] if ln.endswith(b"\r") else ln
                if ln:
                    rec = ln[:reclen].ljust(reclen, " ".encode(enc))
                    lengths[rec[ko : ko + kl].hex().upper()] = min(len(ln), reclen)
    elif not isinstance(lengths, dict):
        raise Unsupported(f'"lengths" for {f["base"]}: a map of key (hex) to length, or "lines"')
    return "".join(f"{k.upper()} {int(v)}\n" for k, v in sorted(lengths.items())).encode("ascii")


def parse_lengths(data: bytes) -> dict[str, int]:
    out: dict[str, int] = {}
    for ln in data.decode("ascii").splitlines():
        w = ln.split()
        if len(w) == 2:
            out[w[0].upper()] = int(w[1])
    return out


def scenario_datasets(case: dict[str, Any], sc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """#4622: the datasets this scenario's task starts with that differ from the case's -- the scenario's "datasets",
    {DD: {"input": path, "append": path}} (a path as in the case's own dataset, `@case/...` included), each DD's spec
    the case's with those keys replaced. A file the corpus has one card per account of cannot show a page that ends
    on the file's last record; the scenario then states a file that does. Unstated, {} (the case's files)."""
    out: dict[str, dict[str, Any]] = {}
    for dd, over in (sc.get("datasets") or {}).items():
        base = (case.get("datasets") or {}).get(dd)
        if base is None or not isinstance(over, dict) or not set(over) <= {"input", "append", "lengths"}:
            raise Unsupported(f'scenario {sc.get("name")}: "datasets" overrides a dataset of the case ({dd!r}) with '
                              '{"input": path, "append": path}')  # fmt: skip
        if base.get("input") == "@generate":
            raise Unsupported(
                f"scenario {sc.get('name')}: {dd} is generated (`@generate`), so no scenario file replaces it"
            )
        out[dd] = {**{k: v for k, v in base.items() if k != "append"}, **over}
    return out


def stage_scenario_inputs(case: dict[str, Any], corpus: Path, files: list[dict[str, Any]], inputs: Path) -> None:
    """#4622: the Java side's input of each file a scenario states its own records for (`inputs/<DD>.<scenario>.in`),
    built from those stated records: the bytes the COBOL task started with. #6839 (row A): it was copied from the
    COBOL scenario's files/ copy, which is that task's working file -- the stub updates it in place, so after the
    COBOL run it held the task's end state (a DELETE already done, a WRITE already there) and the Java task started
    from another file (ZECS001's DELETE of a stored key answered 204; ZECS000's expiry scenarios ran on files the
    COBOL task had already pruned)."""
    enc = common.data_encoding(case)
    by_base = {f["base"]: f for f in files}
    for sc in case["scenarios"]:
        for base, over in scenario_datasets(case, sc).items():
            data = case_file_records(case, corpus, over, by_base[base]["reclen"], enc)
            (inputs / f"{base}.{sc['name']}.in").write_bytes(data)
            if variable_file(case, base):  # #6839: its records' own lengths, as stated
                (inputs / f"{base}.{sc['name']}.len").write_bytes(record_lengths(case, corpus, over, by_base[base]))


def sql_first_id(table: str) -> int:
    """#4270: the first GG-SQL-ID (PIC 9(4)) of the next program's statements in a task's shared table: the next
    hundred after the ids already taken. A range per program by its place in "programs" (1000 x its index) ran past
    9999 at the tenth program (GenApp's LGTESTP1 LINKs twelve), and the id MOVEd into 9(4) lost its high digit."""
    ids = [int(ln.split()[1]) for ln in table.splitlines() if ln.startswith("S ")]
    return (max(ids, default=0) // 100 + 1) * 100


RECOVER: dict[str, Any] = {}  # #4173: a COBOL work area -> its coverage recomputed for the tasks judged


_PROC_COPY = re.compile(r"^.{6} +COPY\s+['\"]?([A-Z0-9#@$][A-Z0-9#@$-]*)['\"]?\s*\.\s*$", re.I)


def inline_exec_copies(source: str, src: Path) -> str:
    """#8121: a COPY member of the PROCEDURE DIVISION that holds EXEC CICS / EXEC SQL (example-health-apis HCERRSPD) is
    text of the program, so it is read in before the SQL precompile and the CICS translation, which see only the
    program's own lines. A member with no EXEC, and every COPY before the PROCEDURE DIVISION, stays a COPY."""
    out: list[str] = []
    in_proc = False
    for ln in source.splitlines():
        if re.match(r"^.{6} +PROCEDURE\s+DIVISION\b", ln, re.I):
            in_proc = True
        m = _PROC_COPY.match(ln) if in_proc and len(ln) > 6 and ln[6] not in "*/" else None
        member = None
        if m:
            member = next(
                (q for q in (src / f"{m.group(1)}.cpy", src / f"{m.group(1).upper()}.cpy") if q.is_file()), None
            )
        if member is not None:
            body = member.read_text(encoding="latin-1").splitlines()
            if any(re.search(r"\bEXEC\s+(CICS|SQL)\b", b[7:72], re.I) for b in body if len(b) > 6 and b[6] not in "*/"):
                out += body
                continue
        out.append(ln)
    return "\n".join(out) + "\n"


def run_cobol_cics(case: dict[str, Any], corpus: Path, work: Path, files: list[dict[str, Any]],
                   keep: frozenset[str] = frozenset()) -> dict[str, Any]:  # fmt: skip
    """Translate, compile and run each scenario; {scenario: its outputs} (see `outputs`)."""
    work.mkdir(parents=True, exist_ok=True)
    src = work / "src"
    src.mkdir(exist_ok=True)
    common.stage_copybooks(case, corpus, src)
    for p in STUB.iterdir():
        shutil.copy(p, src / p.name)
    if not (src / "CEEIGZCT.cpy").exists():  # #4950: the det translator's LE stand-in, where the estate has none (L4)
        shutil.copy(DET_COPY / "CEEIGZCT.cpy", src / "CEEIGZCT.cpy")
    shutil.copy(common.CASES / "faults" / "ggdisplay.c", src / "ggdisplay.c")  # #4635: DISPLAY as IBM writes it
    # #3828: the program's CBL / PROCESS cards and the case's `compiler_options` become cobc flags
    common.require_ascii_runtime(case)  # #3815: an EBCDIC data page cannot run under GnuCOBOL
    enc = common.data_encoding(case)
    # #3815: read by the engine's ladder (or the declared page), staged in the encoding it was read in
    program, staged = common.read_program(case, common.program_file(case, corpus))
    source, option_flags = common.compile_options(case, program)
    # the driver calls the load module's name, which a root program's PROGRAM-ID need not be, as a linked one's (below)
    source = as_load_module(inline_exec_copies(source, src), case["program"])
    db2 = case.get("db2")
    dumps: list[tuple[str, str, list[str]]] = []
    if db2:  # a Db2 program: its EXEC SQL precompiled into calls of the SQL stub, before the EXEC CICS translation
        dirs = [common.copy_dir(corpus, d) for d in [*case.get("copy_dirs", []), *db2.get("include_dirs", [])]]
        try:
            source, table = equivalence_sql.precompile(
                source, dirs, common.program_file(case, corpus), program=case["program"]
            )
        except equivalence_sql.Unsupported as e:
            raise Unsupported(f"EXEC SQL: {e}", ["EXEC SQL"]) from e
        source = mark_sql_abends(case, source, table, case["program"])
        if not keep:  # #5882: a second pass keeps the first's tables (each task resets them first, identities too):
            equivalence_db2.create(case, corpus)  # what its tasks find is what they found after the first pass's
        (work / "stmts.txt").write_text(table, encoding="latin-1")
        (work / "reset.sql").write_text(equivalence_db2.reset_script(case, corpus), encoding="latin-1")
        shutil.copy(equivalence_db2.STUB, src / "ggsql.c")
        shutil.copy(equivalence_db2.RUNNER, src / "ggsqlrun.c")
        for t in db2.get("compare", []):
            names = equivalence_db2.columns(t)
            dumps.append((t, equivalence_db2.dump_query(t, names), names))
    try:  # #6839 (X47): a POINTER's numeric view is address arithmetic on the pointer, not a number in half of it
        source = equivalence_cics_pointer.lower(source)
    except equivalence_cics_pointer.Unsupported as e:
        raise Unsupported(str(e), ["POINTER numeric view"]) from e
    text, has_commarea = translate(source, [src])
    (src / "PROGRAM.cbl").write_text(text, encoding=staged)
    (src / "EQCICSDR.cbl").write_text(cics_driver(case["program"], has_commarea), encoding="ascii")
    (work / "files.cfg").write_text("".join(
        f"{_cfg_file_name(case, f)} /work/files/{f['base']} {f['reclen']} {f['key_offset']} {f['key_length']}{_cfg_flags(case, f)}\n"
        for f in files
    ) + _instance_cfg(case, files, "/work/files"), encoding="ascii")  # fmt: skip
    (work / "files").mkdir(exist_ok=True)
    scoped = {  # #7965 slice 4: the stores whose entity names its instance, where instances may share a key
        b for b, spec in (case.get("datasets") or {}).items()
        if spec.get("entity") and _instance_accessors(src, spec["entity"]) is not None
    }  # fmt: skip
    stated = instance_records(case, corpus, files, scoped)  # #7965 slice 2: the records an instance starts with
    for n, f in region_instances(case, files):  # #7965: an installed instance, with no records unless stated
        (work / "files" / f"{f['base']}.{n}").write_bytes(stated.get(n, b""))
    for n, data in instance_lengths(case, corpus, files).items():  # #7965 slice 5: each instance's own record lengths
        base = next(f["base"] for k, f in region_instances(case, files) if k == n)
        (work / "files" / f"{base}.{n}.len").write_bytes(data)
    generated = equivalence_inputs.generate_inputs(case, corpus)  # #3804: `@generate` files, from their layouts
    for f in files:
        spec = case.get("datasets", {}).get(f["base"])
        if spec is None:
            raise Unsupported(f"the case gives no data for {f['base']} (CICS file {f['file']})")
        data = (
            generated[f["base"]] if f["base"] in generated else case_file_records(case, corpus, spec, f["reclen"], enc)
        )
        (work / "files" / f["base"]).write_bytes(data)
        if variable_file(case, f["base"]):  # #6839: each record's own length (none stated: the slot's)
            (work / "files" / f"{f['base']}.len").write_bytes(record_lengths(case, corpus, spec, f))
    ca_fields = commarea_fields(corpus, case, occurrences=True)  # #4765: the whole record, every occurrence
    # The COBOL programs the program CALLs (COTRN02C -> CSUTLDTC), as they are, and the LE service models
    # (tests/equivalence/le: CEEDAYS) they may call in turn.
    subs = []
    linked_programs_cov: list[dict[str, Any]] = []  # #5084: each program the task CALLs / LINKs, for its coverage
    for rel in case.get("subprograms", []):
        sub_text, _ = common.read_program(case, corpus / rel)
        name = Path(rel).stem.upper()
        (src / f"SUB{name}.cbl").write_text(common.compile_options(case, sub_text)[0], encoding=staged)
        subs.append(f"src/SUB{name}.cbl")
        linked_programs_cov.append({"name": name, "source": corpus / rel, "original": sub_text,
                                    "compiled": common.compile_options(case, sub_text)[0],
                                    "compiled_name": f"SUB{name}.cbl"})  # fmt: skip
    # (#4950: or the program itself CALLs one -- CBSA CRECUST's CEEDAYS / CEELOCT; #5076: or a program it LINKs in the
    # task does, BNK1CCS -> CRECUST)
    le_call = re.compile(
        r"(?i)\bCALL\s+['\"]CEE|\bCOPY\s+CSDB2RPY\b|\bDSNTIAC\b|\bZUIDSTCK\b"
    )  # #5858: DSNTIAC's model too; #5945: ZUIDSTCK's
    calls_le = le_call.search(source) or any(
        le_call.search(common.read_program(case, common.program_file(case, corpus, extra["program_source"]))[0])
        for extra in case.get("programs", [])
    )
    for model in sorted(LE_MODELS.glob("*.c")) if subs or calls_le else []:
        shutil.copy(model, src / model.name)
        subs.append(f"src/{model.name}")
    le_cond = common.le_condition_models(  # #11114 (L8): ceecond.c + ggframes.c, only for a source calling the services
        source,
        *(p["original"] for p in linked_programs_cov),  # the case's "subprograms", as batch (the list's only rows yet)
        *(
            common.read_program(case, common.program_file(case, corpus, e["program_source"]))[0]
            for e in case.get("programs", [])
        ),
    )
    for model in le_cond:
        shutil.copy(model, src / model.name)
        subs.append(f"src/{model.name}")
    refuse_dli_call_interface(source)
    if DLI_CALL.search(source):  # #5278 (register I5): the DL/I model, its databases stated in the case's "ims"
        if not case.get("ims"):
            raise Unsupported('EXEC DLI in a case with no "ims" section', ["EXEC DLI"])
        shutil.copy(equivalence_ims.STUB, src / "ggdli.c")
        subs.append("src/ggdli.c")
    if equivalence_mq.MQ_CALL.search(source):  # #4892 (register W): the MQ model, and the stand-ins the estate lacks
        shutil.copy(equivalence_mq.MODEL, src / equivalence_mq.MODEL.name)
        subs.append(f"src/{equivalence_mq.MODEL.name}")
        for name in equivalence_mq.STAND_INS:
            if not (src / f"{name}.cpy").exists():
                shutil.copy(DET_COPY / f"{name}.cpy", src / f"{name}.cpy")
    # the programs the task may LINK to (a case's "programs": GenApp's LGUPDB01 -> LGUPVS01, LGSTSQ), translated as
    # the program is; a LINK to any other is refused after the run (NOPROGRAM, below)
    linked: dict[str, bool] = {}
    for extra in case.get("programs", []):
        x_text, _ = common.read_program(case, common.program_file(case, corpus, extra["program_source"]))
        x_source, _ = common.compile_options(case, x_text)
        x_source = inline_exec_copies(x_source, src)
        if re.search(r"\bEXEC\s+SQL\b", x_source, re.I):  # its statements join the task's table, ids of its own
            if not db2:
                raise Unsupported(f'{extra["program"]}: EXEC SQL in a case with no "db2" section')
            x_dirs = [common.copy_dir(corpus, d) for d in [*case.get("copy_dirs", []), *db2.get("include_dirs", [])]]
            stmts_file = work / "stmts.txt"
            have = stmts_file.read_text(encoding="latin-1")
            first = sql_first_id(have)
            try:
                x_source, x_table = equivalence_sql.precompile(x_source, x_dirs, common.program_file(case, corpus, extra["program_source"]),
                                                               first_id=first, program=extra["program"])  # fmt: skip
            except equivalence_sql.Unsupported as e:
                raise Unsupported(f"{extra['program']}: EXEC SQL: {e}", ["EXEC SQL"]) from e
            x_source = mark_sql_abends(case, x_source, x_table, extra["program"])
            if any(int(ln.split()[1]) > 9999 for ln in x_table.splitlines() if ln.startswith("S ")):
                raise Unsupported(f"{extra['program']}: EXEC SQL: the task's statements outnumber GG-SQL-ID's 4 digits")
            ours = {ln.split()[5] for ln in have.splitlines() if ln.startswith("S ") and ln.split()[5] != "-"}
            theirs = {ln.split()[5] for ln in x_table.splitlines() if ln.startswith("S ") and ln.split()[5] != "-"}
            if ours & theirs:
                raise Unsupported(f"{extra['program']}: cursor {sorted(ours & theirs)[0]} declared by two programs")
            stmts_file.write_text(have + x_table, encoding="latin-1")
        if extra["program"].upper() in case_child_programs(case).values() and child_region_resource(x_source):
            what = " ".join(child_region_resource(x_source).split()[1:]).upper()
            raise Unsupported(f"{extra['program']}: a RUN TRANSID child's {what} (a region resource): its order "
                              "against its parent's and its siblings' commands is not modelled", ["RUN TRANSID"])  # fmt: skip
        name = extra["program"].upper()
        x_translated, x_ca = translate(as_load_module(x_source, name), [src])
        (src / f"{name}.cbl").write_text(x_translated, encoding=staged)
        subs.append(f"src/{name}.cbl")
        linked[name] = x_ca
        linked_programs_cov.append({"name": name, "source": common.program_file(case, corpus, extra["program_source"]), "original": as_load_module(x_text, name),
                                    "compiled": x_translated, "compiled_name": f"{name}.cbl"})  # fmt: skip
    if case_child_programs(case):  # #4950: a RUN TRANSID child runs its program through the dispatcher
        (src / "EQCICSDR.cbl").write_text(cics_driver(case["program"], has_commarea, True), encoding="ascii")
    if "CALL 'GGCRUN'" in text or linked:  # a LINK: the level's dispatcher, running the case's other programs
        (src / "GGCRUN.cbl").write_text(task_dispatcher(linked), encoding="ascii")
        subs.append("src/GGCRUN.cbl")
    common.comp5_layout_guard(src)  # #4751: a 1- or 2-digit COMP-5 is one byte in GnuCOBOL, a halfword on z/OS (C16)
    common.stage_zero_length_conf(case, src)  # X8: a case that lets a zero-length reference modification through
    compile_task = (
        f"cobc -x -std=ibm -fsign=EBCDIC -fstatic-call {cov.TRACE_FLAG} {''.join(f + ' ' for f in option_flags)}"
        f"-I /work/src -o task src/EQCICSDR.cbl src/PROGRAM.cbl {''.join(s + ' ' for s in subs)}src/ggcics.c"
    )
    if le_cond:
        compile_task += f" {common.LE_CONDITION_LIBS}"
    if db2:
        compile_task += f" src/ggsql.c {equivalence_db2.COBOL_LINK}"
    script = [
        "set -e",
        "cd /work",
        compile_task,
        "gcc -shared -fPIC -O2 -o /work/ggdisplay.so src/ggdisplay.c -ldl",
    ]  # #4635 (as batch, #4056)
    if db2:
        script.append(f"gcc -O2 -o ggsqlrun src/ggsqlrun.c {equivalence_db2.COBOL_LINK}")
    programs = csd_programs(corpus, case)
    gone = undefined_programs(case)  # #7589
    tdqueues = csd_tdqueue_types(corpus, case)
    if "'APPLID' TO GG-NAME2" in text or "'SYSID' TO GG-NAME2" in text:
        if not (case.get("region") or {}).get("applid") or not case["region"].get("sysid"):
            raise Unsupported('ASSIGN APPLID / SYSID: the case states no region ("region": {"applid", "sysid"})')
    sql_table = (work / "stmts.txt").read_text(encoding="latin-1") if db2 else ""
    for sc in case["scenarios"]:  # #4173: each task's SQL faults resolved to the statements they name
        if sc.get("sql_faults") and not db2:
            raise Unsupported(f'scenario {sc["name"]}: SQL faults in a case with no "db2" section')
        sc["sql_plan"] = sql_fault_plan(case, sc, sql_table) if sc.get("sql_faults") else []
    # #5882: `keep` names the tasks a first pass (#4173) already ran in this `work`: their directories (outputs, traces,
    # logs) are kept and they are not run again -- each task runs alone (its own files, the tables reset first, its own
    # clock and task number), so a second run of it is the first one again. Only the new tasks (the derived SQL-fault
    # ones) are staged and run; the binary is compiled and the tables created as before. Every other directory starts
    # afresh (the logs append).
    if keep:
        for d in (work / "scenarios").glob("*"):
            if d.name not in keep:
                shutil.rmtree(d, ignore_errors=True)
    else:
        shutil.rmtree(work / "scenarios", ignore_errors=True)
    for sc in case["scenarios"]:
        if sc["name"] in keep:
            continue
        d = work / "scenarios" / sc["name"]
        (d / "out").mkdir(parents=True, exist_ok=True)
        # each task its own copy of the files: what it writes is its own, and is compared (file updates)
        shutil.copytree(work / "files", d / "files", dirs_exist_ok=True)
        for f in files:  # #4622: a file this scenario states its own records for
            over = scenario_datasets(case, sc).get(f["base"])
            if over is not None:
                (d / "files" / f["base"]).write_bytes(case_file_records(case, corpus, over, f["reclen"], enc))
                if variable_file(case, f["base"]):  # #6839
                    (d / "files" / f"{f['base']}.len").write_bytes(record_lengths(case, corpus, over, f))
        (d / "files.cfg").write_text("".join(
            f"{_cfg_file_name(case, f)} /work/scenarios/{sc['name']}/files/{f['base']} {f['reclen']} {f['key_offset']} "
            f"{f['key_length']}{_cfg_flags(case, f)}\n" for f in files
            if _cfg_file_name(case, f) not in undefined_files(case, sc, files)  # #7954: the region lacks it
        ) + _instance_cfg(case, files, f"/work/scenarios/{sc['name']}/files", sc), encoding="ascii")  # fmt: skip
        raw_area = untyped_commarea(case, sc, ca_fields)
        if raw_area is not None:  # #5859: the caller's bytes as stated; the stub gives the program exactly these
            (d / "commarea.exact").write_text(f"{len(raw_area)}\n", encoding="ascii")
            (d / "commarea.in").write_bytes(raw_area)
        elif sc.get("commarea") is not None:
            if not ca_fields:
                raise Unsupported(f'scenario {sc["name"]}: a COMMAREA, in a case whose program takes none ("commarea": '
                                  "null)", ["COMMAREA"])  # fmt: skip
            area = commarea_record(ca_fields, sc["commarea"], enc)
            calen = commarea_length(sc, ca_fields)
            if calen is not None:  # #4270 (X23): the stub gives the program exactly those bytes (GGCAREA)
                area = area[:calen]
                (d / "commarea.exact").write_text(f"{calen}\n", encoding="ascii")
            tail = commarea_tail(sc, ca_fields)
            if tail:  # #7954 (X10): the caller's area runs past the record; the stub gives the program all of it
                area += tail
                (d / "commarea.exact").write_text(f"{len(area)}\n", encoding="ascii")
            (d / "commarea.in").write_bytes(area)
        chan = scenario_channel(case, sc)
        if chan is not None:  # #4270 (X24): the channel the task starts with (GGCCHIN)
            (d / "channel.cfg").write_text(f"{chan['name']}\n" + "".join(
                f"{k['name']} {'BIT' if k['bit'] else 'CHAR'} {k['data'].hex().upper() or '-'}\n"
                for k in chan["containers"]), encoding="ascii")  # fmt: skip
        if case.get("transactions") is not None:  # #4270: the CSD's transactions (RUN TRANSID / START's TRANSIDERR)
            (d / "transactions.cfg").write_text("".join(f"{t}\n" for t in case_transactions(case)), encoding="ascii")
        if case_child_programs(case):  # #4950: the program a RUN TRANSID child runs
            (d / "childprogs.cfg").write_text("".join(f"{t} {p}\n" for t, p in case_child_programs(case).items()),
                                              encoding="ascii")  # fmt: skip
        if urimaps(case, sc) is not None:  # #4270 zECS (X32): INQUIRE URIMAP's installed definitions
            (d / "urimaps.cfg").write_text("".join(f"{n} {tr or '-'} {pa}\n" for n, tr, pa in urimaps(case, sc)),
                                           encoding="ascii")  # fmt: skip
        if cics_web.http_peers(case, sc) is not None:  # #4767 zECS (X35): the HTTP servers the task can reach
            (d / "http.cfg").write_text(cics_web.http_peers_cfg(cics_web.http_peers(case, sc), enc), encoding="ascii")
        if cics_web.http_request(case, sc) is not None:  # #4767 zECS (X37): the request the task serves
            (d / "webreq.cfg").write_text(
                cics_web.http_request_cfg(cics_web.http_request(case, sc), enc), encoding="ascii"
            )
        if cics_web.tcpip(case, sc) is not None:  # #4972 (X38): the connection the task was started on
            (d / "tcpip.cfg").write_text(cics_web.tcpip_cfg(cics_web.tcpip(case, sc), enc), encoding="ascii")
        if doctemplates(case, sc) is not None:  # #4769 zECS (X33): DOCUMENT CREATE TEMPLATE's installed definitions
            (d / "doctemplates.cfg").write_text("".join(f"{n} {t.encode(enc).hex().upper() or '-'}\n"
                                                        for n, t in doctemplates(case, sc).items()), encoding="ascii")  # fmt: skip
        for i, rec in enumerate(equivalence_mq.start_records(case, sc, enc), 1):  # #4892: the data it was started with
            if rec["data"] is not None:
                (d / f"retrieve_{i:03d}.bin").write_bytes(rec["data"])
            opt = equivalence_mq.start_opt_text(rec)  # #7475: RTRANSID / RTERMID / QUEUE, as the stub's .opt
            if opt is not None:
                (d / f"retrieve_{i:03d}.opt").write_text(opt, encoding="ascii")
        if DLI_CALL.search(source):  # #5278: the databases (the stub's $GGCICS_DIR)
            dli_stage(case, corpus, d, sc)
        if equivalence_mq.state(case, sc) is not None:  # #4892 (W): the queue manager its MQI calls reach
            (d / "mq.cfg").write_text(equivalence_mq.cfg(equivalence_mq.state(case, sc), enc), encoding="ascii")
        if task_facts(case, sc)[1] is not None:  # #4270: what the operator typed (an unformatted RECEIVE)
            (d / "terminal.in").write_bytes(task_facts(case, sc)[1].encode(enc))
        for q, items in cics_tempstorage.ts_seed(case, sc).items():  # #4270: the TS queues the task starts with
            qdir = d / "ts" / q.encode("ascii").hex().upper()
            qdir.mkdir(parents=True, exist_ok=True)
            for i, item in enumerate(items, 1):
                (qdir / f"{i:06d}.bin").write_bytes(item.encode(enc))
        for m, typed in (sc.get("receive") or {}).items():
            (d / f"receive_{m}.bin").write_bytes(
                map_input(screen_fields(corpus, case, m, "input"), typed, enc, bms_justify(corpus, m))
            )
        if programs is not None:  # the CSD's programs; absent, every program is defined
            (d / "programs.cfg").write_text("".join(f"{p}\n" for p in programs), encoding="ascii")
        if gone:  # #7589: the programs the case states undefined (the stub's program_defined)
            (d / "noprograms.cfg").write_text("".join(f"{p}\n" for p in gone), encoding="ascii")
        if tdqueues is not None:  # the CSD's transient-data queues; absent, every queue is defined
            # (#5079, X57: `NAME TYPE`; the stub reads INTRA, EXTRA, and any other TYPE as a queue it does not model)
            tdattrs = csd_tdqueue_attrs(
                corpus, case
            )  # #5168 (X61): and its other attributes, KEY=VALUE words after the TYPE
            (d / "tdqueues.cfg").write_text(
                "".join(f"{q} {tdqueues[q] or '-'}" + "".join(f" {k}={v}" for k, v in tdattrs.get(q, {}).items()) + "\n"
                        for q in sorted(tdqueues)), encoding="ascii")  # fmt: skip
        for q, recs in td_seed(case, sc).items():  # #5168 (X61): the TD queues the task starts with
            qdir = d / "ts" / ("td-" + q.encode("ascii").hex().upper())
            qdir.mkdir(parents=True, exist_ok=True)
            for i, rec in enumerate(recs, 1):
                (qdir / f"{i:06d}.bin").write_bytes(rec.encode(enc))
        if _counters(
            case, sc
        ):  # named counters the region has (POOL/NAME: value); absent ones are INVREQ RESP2 201 (X30)
            (d / "counters.cfg").write_text("".join(f"{k.split('/')[0] or '-'} {k.split('/')[1]} {v}\n"
                                                    for k, v in _counters(case, sc).items()), encoding="ascii")  # fmt: skip
        if case.get("region"):  # ASSIGN APPLID / SYSID: the region's identity, a deployment fact the case states
            (d / "region.cfg").write_text(f"APPLID {case['region']['applid']}\nSYSID {case['region']['sysid']}\n",
                                          encoding="ascii")  # fmt: skip
        if sc.get("faults") or sc.get("sql_abend_plan"):  # #4023 follow-up: the stub's injected conditions
            cics_faults.check_child_faults(case, sc)  # #6967
            (d / "faults.cfg").write_text(
                "".join(x + "\n" for x in cics_faults.fault_lines(sc)), encoding="latin-1"
            )  # #5859 userid_hex
        if sc.get("dli_faults"):  # #5233: the DL/I stub's planned statuses
            (d / "dlifaults.cfg").write_text(
                "".join(x + "\n" for x in cics_faults.dli_fault_lines(case, sc)), encoding="ascii"
            )
        if sc.get("sql_plan"):  # #4173: the SQL stub's planned faults (resolved by sql_fault_plan)
            (d / "sqlfaults.cfg").write_text("".join(x + "\n" for x in sc["sql_plan"]), encoding="ascii")
        date, _, time = scenario_clock(case, sc).partition(" ")  # #4622: the scenario's clock, else the case's
        y, mo, dd = date.split("/")
        eib_date = f"{int(y) - 1900:03d}{_day_of_year(int(y), int(mo), int(dd)):03d}"[-7:].rjust(7, "0")
        eib_time = "0" + time.replace(":", "")[:6]
        term = terminal_facts(case, sc)  # #4270: the task's terminal, when the case states one
        (d / "eib.in").write_text(f"{scenario_transid(case, sc):<4} {sc.get('aid', 'DFHENTER'):<8} {eib_date} {eib_time} "
                                  f"{term['termid'] or '':<4}\n", encoding="ascii")  # fmt: skip
        if term["termid"]:  # the region's terminals: the task's own (START / INQUIRE / SET TERMINAL's TERMIDERR)
            (d / "terminals.cfg").write_text(f"{term['termid']}\n", encoding="ascii")
        rel = f"/work/scenarios/{sc['name']}"
        sqlenv = equivalence_db2.cobol_env("/work/stmts.txt") if db2 else ""
        if db2:  # #4173: each statement the task runs traced; its planned SQL faults, the ones that fire logged
            # #4507: and what Db2 answered each one (equivalence_db2.cobol_outcomes)
            sqlenv += (
                f"GGSQL_TRACE={rel}/sqltrace.txt GGSQL_OUTCOMES={rel}/sqlout.txt GGSQL_FAULTS_LOG={rel}/out/faults.txt "
                + (f"GGSQL_FAULTS={rel}/sqlfaults.cfg " if sc.get("sql_plan") else "")
            )
        if db2:  # the tables as the seed has them, for this task
            script.append(f"{sqlenv}./ggsqlrun -f /work/reset.sql")
        dlienv = (
            f"GGDLI_FAULTS={rel}/dlifaults.cfg GGDLI_FAULTS_LOG={rel}/out/faults.txt " if sc.get("dli_faults") else ""
        )
        script.append(f"set +e; {cov.trace_env(f'{rel}/{cov.TRACE_NAME}')}{dlienv}GGCICS_DIR={rel} GGCICS_OUT={rel}/out EIBIN={rel}/eib.in "
                      f"GGCICS_TASKN={task_number(case, sc)} LD_PRELOAD=/work/ggdisplay.so "
                      + (f"GGCICS_STARTCODE={task_facts(case, sc)[0]} " if task_facts(case, sc)[0] else "")
                      + (f"GGCICS_FACILITY={term['termid']} " if term["termid"] is not None else "")  # "" = stated: no terminal
                      + (f"GGCICS_UCTRANST={term['uctranst']} " if term["uctranst"] else "")
                      + (f"GGCICS_USERID={term['userid']} " if term.get("userid") else "")  # #5126
                      + ("GGCICS_LU2=1 " if term.get("device") == "LUTYPE2" else "")  # #7434: EOC on RECEIVE (X15)
                      + (f"GGCICS_SCREEN='{term['screen'][0]} {term['screen'][1]}' " if term.get("screen") else "")
                      + (f"GGCICS_TWASIZE={term['twasize']} " if term.get("twasize") else "")  # #5079 (X59)
                      + (f"GGCICS_WRKAREA={term['wrkarea']} GGCICS_CWA={rel}/cwa " if term.get("wrkarea") else "")
                      + (f"GGCICS_USERAREALEN={term['userarealen']} GGCICS_TCTUA={rel}/tctua " if term.get("userarealen") else "")
                      + (f"GGCICS_ORIGIN={','.join(term['origin'][k] for k in ORIGIN_KEYS)} " if term["origin"] else "")
                      + (f"GGCICS_URIMAPS={rel}/urimaps.cfg " if urimaps(case, sc) is not None else "")
                      + (f"GGCICS_MAPSETS='{mapsets_env(case)}' " if case.get("maps") else "")
                      + (f"GGCICS_DOCTEMPLATES={rel}/doctemplates.cfg " if doctemplates(case, sc) is not None else "")
                      + (f"GGCICS_HTTP={rel}/http.cfg " if cics_web.http_peers(case, sc) is not None else "")
                      + (f"GGCICS_WEBREQ={rel}/webreq.cfg " if cics_web.http_request(case, sc) is not None else "")
                      + (f"GGCICS_TCPIP={rel}/tcpip.cfg " if cics_web.tcpip(case, sc) is not None else "")
                      + (f"GGC_ZUIDSTCK_TOD={scenario_tod(case, sc)} " if scenario_tod(case, sc) else "")
                      + f"{sqlenv}COB_CURRENT_DATE='{scenario_clock(case, sc)}' GGCICS_NOW={clock_iso(case, sc)} ./task > {rel}/stdout.txt 2>&1; "
                      f"echo $? > {rel}/rc; set -e")  # fmt: skip
        if db2:  # what the task left in each compared table
            script.append(f"mkdir -p {rel}/db2")
            for t, query, names in dumps:
                script.append(f"{{ echo '{'|'.join(names)}'; {sqlenv}./ggsqlrun -q \"{query}\"; }} > {rel}/db2/{t}")
    (work / "run.sh").write_text("\n".join(script) + "\n", encoding="ascii")
    proc = (common.run_cobol_step(work, equivalence_db2.COBOL_IMAGE, tuple(equivalence_db2.cobol_docker_args(case)))
            if db2 else common.run_cobol_step(work))  # fmt: skip
    if proc.returncode != 0:
        raise RuntimeError(f"COBOL side failed:\n{proc.stdout}\n{proc.stderr}")
    overruns: list[str] = []  # #4449 (X8)
    refused: dict[str, str] = {}  # #4173: a derived SQL-fault task that reaches what is not modelled: that task only
    for sc in case["scenarios"]:  # a LINK reached: the program it names is not run here (no port of it)
        log = work / "scenarios" / sc["name"] / "out" / "events.txt"
        hit = re.search(r"\bNOPROGRAM\b.*?\btarget=(\S*)", log.read_text(encoding="latin-1")) if log.is_file() else None
        if hit and sc.get("derived"):  # #4173: judged up to that LINK only (prefix), its end state not compared
            sc["prefix_link"] = hit.group(1)
            continue
        if hit:
            raise Unsupported(f"scenario {sc['name']}: LINK PROGRAM({hit.group(1)}) -- the case runs one program",
                              ["LINK"])  # fmt: skip
        # a library model (tests/equivalence/le) that stops rather than guess (exit 98, "... not modelled"): the
        # scenario reaches behaviour the oracle cannot judge -- refused by name, never reported as a difference
        rc = work / "scenarios" / sc["name"] / "rc"
        said = work / "scenarios" / sc["name"] / "stdout.txt"
        if said.is_file() and (overrun := common.bound_violation(said.read_bytes())):  # #4449 (X8)
            why = f"drives an item past its bounds ({overrun}); register X8"
            if sc.get("derived") or sc["name"] in case.get("bounds_refused", {}):
                # a case names each scenario it knowingly leaves unjudged here, with the reason (X8): refused by
                # name, reported as refused, never proven
                refused[sc["name"]] = why
                continue
            overruns.append(f"scenario {sc['name']}: {why}")
            continue
        if (
            rc.is_file()
            and rc.read_text().strip() == "1"
            and said.is_file()
            and PERFORM_DEPTH in said.read_text(encoding="latin-1")
        ):
            sc["prefix_x6"] = PERFORM_DEPTH  # C20: the recursive PERFORM's stack check: judged up to it, as X6
            continue
        if rc.is_file() and rc.read_text().strip() == "98" and said.is_file():
            x6 = judged_refusal(said.read_text(encoding="latin-1"))
            if x6:  # owner decision on #4607 (X6): judged up to the refused WRITEQ (LENGTH > 32767 only since #6573), derived or not -- what ran before
                sc["prefix_x6"] = x6  # it counts (its coverage too); its end state is not compared
                continue
            why = next((ln for ln in said.read_text(encoding="latin-1").splitlines() if "not modelled" in ln), None)
            if why and sc.get("derived"):
                refused[sc["name"]] = why.strip()
                continue
            if why:
                raise Unsupported(f"scenario {sc['name']}: {why.strip()}", ["MODEL"])
    if overruns:  # every one at once, so a case is fixed in one pass
        raise Unsupported("; ".join(overruns) + '; if the program does it on purpose, name each scenario in the '
                          'case\'s "bounds_refused" with the reason', ["BOUNDS"])  # fmt: skip
    (work / "refused.json").write_text(json.dumps(refused, indent=1) + "\n", encoding="utf-8")
    kept = [sc for sc in case["scenarios"] if sc["name"] not in refused]

    # #4023: how much of the program the scenarios execute, together (work/coverage.json)
    def coverage(names: list[str]) -> None:  # (again after the Java side, without tasks it could not judge: #4173)
        cov.write_run_coverage(work / "coverage.json", extras=linked_programs_cov, source=common.program_file(case, corpus),
                               original=as_load_module(program, case["program"]), compiled=text, copybooks=corpus, encoding=staged,
                               traces=[work / "scenarios" / n / cov.TRACE_NAME for n in names],
                               compiled_name="PROGRAM.cbl")  # fmt: skip

    coverage([sc["name"] for sc in kept])
    RECOVER[str(work)] = coverage
    return {sc["name"]: outputs(work / "scenarios" / sc["name"] / "out", case, corpus,
                                                            ca_fields or return_fields(corpus, case, True))
            for sc in kept}  # fmt: skip


# ---- #4173: SQL faults -------------------------------------------------------------------------------------------
# The SQLSTATE a fault's SQLCODE carries when the case gives none (IBM Db2 for z/OS Codes)
SQLSTATES = {100: "02000", -803: "23505", -305: "22002", -911: "40001", -913: "57033", -904: "57011", -530: "23503",
             -532: "23504", -180: "22007", -181: "22007", -302: "22001", -501: "24501", -502: "24502"}  # fmt: skip


def sql_statements(table: str) -> list[dict[str, Any]]:
    """The statement table's statements (equivalence_sql: S / Q lines): sid, kind, cursor, program, line, sql."""
    out: list[dict[str, Any]] = []
    for ln in table.splitlines():
        if ln.startswith("S "):
            f = ln.split()
            out.append({"sid": int(f[1]), "kind": f[2], "cursor": f[5], "program": f[6] if len(f) > 6 else "-",
                        "line": int(f[7]) if len(f) > 7 else 0, "sql": ""})  # fmt: skip
        elif ln.startswith("Q ") and out:
            out[-1]["sql"] = ln[2:]
    return out


def sql_fault_plan(case: dict[str, Any], sc: dict[str, Any], table: str) -> list[str]:
    """A scenario's `sql_faults` as both sides read them: `PROGRAM LINE NTH SQLCODE SQLSTATE [TOKEN [SQLERRD3]]`
    (ggsql.c's $GGSQL_FAULTS, DetSql.withFaults). A fault names its statement by `line` (and `program`, the case's own by
    default), or by `table` and `verb` (every statement of that kind on that table). A fault may declare `sqlerrmc`
    (one token, no blanks, up to 70 characters) and `sqlerrd3` (#5561): what the SQLCA carries for a program that
    reads them (BANKDATA's `SQLERRMC(1:SQLERRML)`, its SQLERRD(3) reason-code arms); undeclared, both are empty."""
    stmts = sql_statements(table)
    out = []
    abends: list[str] = []
    for f in sc.get("sql_faults") or []:
        code = int(f["sqlcode"])
        if f.get("abend") is not None:
            abends.append(_sql_abend_line(case, sc, f, code, table))
        state = str(f.get("sqlstate") or SQLSTATES.get(code, ""))
        if not re.fullmatch(r"[0-9A-Z]{5}", state):
            raise Unsupported(f"scenario {sc['name']}: SQL fault {f}: no SQLSTATE for SQLCODE {code} -- give one")
        nth = "*" if f.get("nth", 1) == "*" else int(f.get("nth", 1))
        program = str(f.get("program") or case["program"]).upper()
        if "line" in f:
            hits = [x for x in stmts if x["program"] == program and x["line"] == int(f["line"])]
        else:
            verb, table_name = str(f.get("verb", "")).upper(), str(f.get("table", "")).upper()
            hits = [x for x in stmts if x["program"] == program and x["sql"].upper().split()[:1] == [verb]
                    and re.search(rf"\b{re.escape(table_name)}\b", x["sql"].upper())]  # fmt: skip
        if not hits:
            raise Unsupported(f"scenario {sc['name']}: SQL fault {f} names no statement of {program}")
        extra = ""
        if f.get("sqlerrmc") or f.get("sqlerrd3"):
            token = str(f.get("sqlerrmc") or "-")
            if not re.fullmatch(r"\S{1,70}", token):
                raise Unsupported(f"scenario {sc['name']}: SQL fault {f}: sqlerrmc is one token of 1-70 characters")
            extra = f" {token} {int(f.get('sqlerrd3', 0))}"
        out += [f"{x['program']} {x['line']} {nth} {code} {state}{extra}" for x in hits]
    sc["sql_abend_plan"] = abends
    return out


# #6271 (register X73): IBM's AD2Z -- a Db2 deadlock or timeout the CICS-Db2 attach answers with a failed syncpoint rollback
# (DFHDB2070), then the task abends AD2Z. A scenario's sql_fault may add `"abend": "AD2Z"` to a -911 fault on a statement it
# names by `line`; the statement fails as planned and a `SQL PROGRAM:LINE NTH -1 0 AD2Z` line (faults.cfg) abends the task.
# AD2R (the attached TCB that processes the Db2 request abended) and AD2X (the task and thread TCB in an invalid state) are
# the attach's other task abends, outside AD2Z's rollback arm: the statement fails as planned (any SQLCODE, ASSUMED).
SQL_ABEND_CODES = ("AD2Z", "AD2R", "AD2X")


def _sql_abend_line(case: dict[str, Any], sc: dict[str, Any], f: dict[str, Any], code: int, table: str) -> str:
    where = f"scenario {sc['name']}: SQL fault {f}"
    if (
        f["abend"] not in SQL_ABEND_CODES
        or (f["abend"] == "AD2Z" and code != -911)
        or "line" not in f
        or f.get("table")
        or f.get("verb")
    ):
        raise Unsupported(
            f"{where}: an abend is planned as {'/'.join(SQL_ABEND_CODES)} on a fault naming its statement by line, AD2Z "
            "on a -911 one (register X73: no other SQLCODE, code or table/verb selection is sourced)"
        )
    program = str(f.get("program") or case["program"]).upper()
    if not any(x["program"] == program and x["line"] == int(f["line"]) for x in sql_statements(table)):
        raise Unsupported(f"{where} names no statement of {program}")
    nth = "*" if f.get("nth", 1) == "*" else int(f.get("nth", 1))
    return f"SQL {program}:{int(f['line'])} {nth} -1 0 {f['abend']}"


def mark_sql_abends(case: dict[str, Any], source: str, table: str, program: str) -> str:
    """#6271 (X73): `EXEC CICS GGSQLAB NAME('PROGRAM:LINE') END-EXEC` after the precompiled call of each statement a scenario
    plans an AD2Z abend for, before the RETURN-CODE restore and the WHENEVER tests (the order det/sql.py checks in)."""
    sites = {
        (str(f.get("program") or case["program"]).upper(), int(f["line"]))
        for sc in case["scenarios"]
        for f in sc.get("sql_faults") or []
        if f.get("abend") is not None and "line" in f
    }
    sids = {
        x["sid"]: x["line"]
        for x in sql_statements(table)
        if x["program"] == program.upper() and (x["program"], x["line"]) in sites
    }
    if not sids:
        return source
    if not re.search(r"\bHANDLE\s+ABEND\b", source, re.I):
        raise Unsupported(
            f"{program}: an AD2Z abend is planned but the program has no HANDLE ABEND (register X73, refused)"
        )
    out, sid = [], None
    for ln in source.split("\n"):
        m = re.match(r"\s+MOVE (\d{4}) TO GG-SQL-ID\s*$", ln)
        if m:
            sid = sids.get(int(m.group(1)))
        elif sid is not None and re.match(r"\s+MOVE GG-SQL-RC TO RETURN-CODE", ln):
            out.append(f"           EXEC CICS GGSQLAB NAME('{program.upper()}:{sid}') END-EXEC")
            sid = None
        out.append(ln)
    return "\n".join(out)


# The fault each executed statement is given when the harness enumerates them: the failure the statement's own
# kind meets in practice -- a duplicate key for an INSERT, no row for a SELECT INTO, a timeout (the statement rolled
# back, the unit of work kept: -913, not -911's rollback) for the rest. COMMIT, CLOSE and SET :H = VALUES have none.
def default_fault(stmt: dict[str, Any]) -> int | None:
    verb = (stmt["sql"].upper().split() or [""])[0]
    if stmt["kind"] == "EXEC":
        return -803 if verb == "INSERT" else -913 if verb in ("UPDATE", "DELETE", "MERGE") else None
    if stmt["kind"] == "SELECT1":
        return None if verb == "VALUES" else 100
    if stmt["kind"] in ("OPEN", "FETCH"):
        return -913
    return None


def enumerated_sql_faults(case: dict[str, Any], work: Path) -> list[dict[str, Any]]:
    """#4173: one more task per SQL statement the case's tasks executed -- the first task that executed it, its first
    execution failing with default_fault's SQLCODE (bounded: one per statement)."""
    table = (work / "stmts.txt").read_text(encoding="latin-1") if (work / "stmts.txt").is_file() else ""
    stmts = {(x["program"], x["line"]): x for x in sql_statements(table)}
    seen: set[tuple[str, int]] = set()
    derived = []
    for sc in case["scenarios"]:
        trace = work / "scenarios" / sc["name"] / "sqltrace.txt"
        lines = trace.read_text(encoding="ascii").split() if trace.is_file() else []
        for prog, line in zip(lines[::2], lines[1::2], strict=False):  # reason: length may differ
            key = (prog, int(line))
            if key in seen or key not in stmts:
                continue
            seen.add(key)
            code = default_fault(stmts[key])
            if code is None:
                continue
            fault = {"program": prog, "line": int(line), "nth": 1, "sqlcode": code}
            derived.append({**sc, "name": f"{sc['name']}--sql-{prog.lower()}-{line}", "derived": True,
                            "faults": [], "sql_faults": [fault],
                            "why": f"#4173: {sc['name']} with its first {stmts[key]['kind']} at {prog} line {line} "
                                   f"failing (SQLCODE {code})"})  # fmt: skip
    return derived


def _day_of_year(y: int, m: int, d: int) -> int:
    import datetime

    return datetime.date(y, m, d).timetuple().tm_yday


RESP_NAMES = {n: name for name, n in DFHRESP.items()}  # #4607: the stub logs a RESP by number, CicsTask by name


X6_WRITEQ = re.compile(r"WRITEQ T[SD] LENGTH > FROM: not modelled")
# #4270 (X23): the stub's guard page after a COMMAREA of a stated length (GGCAREA): a reference past EIBCALEN
X23_PAST = re.compile(r"COMMAREA past EIBCALEN: not modelled")


def x6_writeq_refusal(said: str) -> str | None:
    """Owner decision on #4607 (X6): the stub's stop at a WRITEQ TS / TD whose LENGTH is over the pad record's 32767
    bytes (`_write_from`; a LENGTH past FROM alone is padded), the one "not modelled" stop a task is judged up to -- its line, or None for any other (START / PUT CONTAINER past
    FROM, an LE model: those still refuse the task)."""
    m = X6_WRITEQ.search(said)
    return m.group(0) if m else None


def judged_refusal(said: str) -> str | None:
    """The stub's stops a task is judged up to: a WRITEQ past FROM (X6) or, in a scenario with a stated COMMAREA
    length, a reference past EIBCALEN (#4270, X23) -- its line, or None for any other "not modelled" stop."""
    m = X23_PAST.search(said)
    return x6_writeq_refusal(said) or (m.group(0) if m else None)


def _cobol_read(verb: str, kv: dict[str, str], data: bytes, enc: str) -> dict[str, Any]:
    """#4270 (GenApp LGICVS01): a READQ TS / terminal RECEIVE the stub logged (`queue` the name's bytes in hex, `item`
    a number or NEXT, `resp` by number; the bytes read in the event's blob) as CicsTask records it: {queue, item,
    resp, data} / {resp, data}, the data as text in the data's page (none when nothing was read)."""
    resp = RESP_NAMES.get(int(kv.get("resp", "0")), kv.get("resp", ""))
    delivered = resp in ("NORMAL", "LENGERR", "EOC")  # #7434: EOC (LUTYPE2) still delivers the chain's data (X15)
    text = common._decode_text(data, enc) if delivered else None
    if delivered and text is None:
        text = f"<undecodable {data!r} in {enc}>"
    if verb == "RECEIVE":
        return {"event": verb, "resp": resp, "data": text}
    name = bytes.fromhex(kv.get("queue", ""))
    if (
        verb == "READQ-TD"
    ):  # #5079 (X57): CicsTask.readqTd records {queue, resp, data}: a transient-data queue has no items
        return {"event": verb, "queue": (common._decode_text(name, enc) or name.hex()).rstrip(" \x00"),
                "resp": resp, "data": text}  # fmt: skip
    item = kv.get("item", "")
    return {"event": verb, "queue": (common._decode_text(name, enc) or name.hex()).rstrip(" \x00"),
            "item": int(item) if item.isdigit() else item, "resp": resp, "data": text}  # fmt: skip


def java_read_as_compared(e: dict[str, Any]) -> dict[str, Any]:
    """#4270: CicsTask's READQ-TS event as the comparison reads it: the item's bytes (base64 in the JSON) are in the
    region's page (#4528: DetCics.region, CCSID 037 by default), compared as text; none when nothing was read."""
    import base64

    from gitgalaxy.tools.cobol_to_java.det.cics import REGION_PAGE

    data = e.get("data")
    if not isinstance(data, str):
        return e
    raw = base64.b64decode(data)
    try:
        return {**e, "data": raw.decode(REGION_PAGE)}
    except UnicodeDecodeError:
        return {**e, "data": f"<undecodable {raw!r} in {REGION_PAGE}>"}


def channel_copy(path: Path) -> dict[str, Any]:
    """#4950: a channel the stub saved in channel.cfg's format (save_channel) as CicsTask records a copy: {name,
    containers: {NAME: HEX}}."""
    lines = path.read_text(encoding="ascii").splitlines()
    return {"name": lines[0].strip(),
            "containers": {w[0]: "" if w[2] == "-" else w[2].upper() for w in (ln.split() for ln in lines[1:])}}  # fmt: skip


# the SEND TEXT options the COBOL translation passes to the stub (GG-FLAGS holds 40 characters); the Java side records
# every TEXT_OPTIONS flag, so it is compared on these only (PRINT, INVITE, DEFRESP, STRFIELD are not forwarded)
TEXT_OPTIONS_FORWARDED = ("ERASE", "FREEKB", "ALARM", "WAIT", "LAST")


def _text_options(args: str) -> list[str]:
    """#5401: a SEND-TEXT line's options, sorted, without the stub's TEXT / DATA kind marker."""
    return sorted(o for o in args.partition("opts=")[2].split() if o not in ("TEXT", "DATA"))


def oracle_commarea(data: bytes, ca_fields: list[dict[str, Any]], case: dict[str, Any]) -> bytes:
    """#7646: the oracle's COMMAREA bytes as z/OS holds them. A case that declares `comp5_byte_order` has its COMP-5
    fields (2+ bytes) reversed before the decode, which reads COMP-5 big-endian; an undeclared case is returned as is."""
    if ca_fields and "comp5_byte_order" in common.declared_differences(case):
        return common.comp5_zos_record(data, ca_fields)
    return data


def container_fields(corpus: Path, case: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """#7845 (C7): the layout of each container a case names in `"container_layouts": {NAME: {"segments": [...]}}` (the
    shape of `commarea`), so the oracle's COMP-5 bytes in it can be read as z/OS holds them. {} when the case names none."""
    out = {}
    for name, spec in (case.get("container_layouts") or {}).items():
        if not (spec or {}).get("segments"):
            raise Unsupported(f'"container_layouts": {name!r} describes no segments', ["CONTAINERS"])
        out[name.upper()] = commarea_fields(corpus, {**case, "commarea": {"segments": spec["segments"]}}, True)
    return out


def oracle_containers(left: dict[str, Any] | None, layouts: dict[str, list[dict[str, Any]]],
                      case: dict[str, Any]) -> Any:  # fmt: skip
    """#7845: the oracle's CONTAINERS end state with each laid-out container's COMP-5 fields (2+ bytes) reversed to the
    z/OS image, when the case declares `comp5_byte_order`; any other container, or an undeclared case, is returned as is."""
    if not left or not layouts or "comp5_byte_order" not in common.declared_differences(case):
        return left
    held = {}
    for name, hexed in left["containers"].items():
        fields = layouts.get(name.upper())
        if fields and hexed and hexed != "-":
            hexed = common.comp5_zos_record(bytes.fromhex(hexed), fields).hex().upper()
        held[name] = hexed
    return {**left, "containers": held}


def event_kv(verb: str, args: str) -> dict[str, str]:
    """#7487: the key=value pairs of one stub event line. A file event's `file` keeps its leading blanks (a program
    that READs `'    FILE'`, ZECS000 after a NOTFND RETRIEVE): splitting on blanks would read it as empty."""
    kv = dict(a.split("=", 1) for a in args.split() if "=" in a)
    if verb in cics_filecontrol.FILE_EVENT_VERBS:
        named = re.search(r"(?:^| )file=(.*?)(?= [a-z0-9]+=|$)", args)
        if named:
            kv["file"] = named.group(1)
    return kv


def outputs(out: Path, case: dict[str, Any], corpus: Path, ca_fields: list[dict[str, Any]]) -> dict[str, Any]:
    """A task's outputs from the stub's log: `events` (every command, in order), `screens`
    ([{map, fields}] per SEND MAP, data fields only: <name>O -> <name>), `text` (SEND TEXT),
    `return` ({transid, commarea fields}), `xctl` ({program, commarea fields}), `abend`."""
    res: dict[str, Any] = {"events": [], "screens": [], "text": [], "return": None, "xctl": None, "abend": None}
    enc = common.data_encoding(case)  # #3815: the areas' page; the stub's own log is ASCII, read losslessly
    zos5 = "comp5_byte_order" in common.declared_differences(case)  # #7646: text built from the SQLCA's COMP-5 bytes
    files = out.parent / "files"  # what the task left in its own copy of each file (file updates)
    res["files"] = {p.name: p.read_bytes() for p in sorted(files.iterdir())
                    if p.is_file() and not p.name.endswith(".uow")} if files.is_dir() else {}  # fmt: skip
    db2 = out.parent / "db2"  # a Db2 case: what the task left in each compared table
    res["db2"] = {p.name: p.read_bytes() for p in sorted(db2.iterdir()) if p.is_file()} if db2.is_dir() else {}
    sqlout = out.parent / "sqlout.txt"  # #4507: what Db2 answered each statement the task ran
    res["sql"] = sqlout.read_text(encoding="latin-1") if sqlout.is_file() else ""
    said = out.parent / "stdout.txt"  # #4635: what the task DISPLAYed (the job log), as IBM writes it
    res["sysout"] = said.read_bytes() if said.is_file() else b""
    padded = [ln for ln in res["sysout"].split(b"\n") if ln.startswith(X6_PADDED_SAID.encode("ascii"))]
    if padded:  # X6: a WRITEQ past FROM written padded -- the stub's line, not the task's own DISPLAY
        res["x6_padded"] = [ln.decode("ascii").removeprefix(X6_PADDED_SAID).strip() for ln in padded]
        res["sysout"] = b"\n".join(ln for ln in res["sysout"].split(b"\n") if ln not in padded)
    log = out / "events.txt"
    for line in log.read_text(encoding="latin-1").splitlines() if log.is_file() else []:
        seq, _, rest = line.partition(" ")
        verb, _, args = rest.partition(" ")
        kv = event_kv(verb, args)
        res["events"].append(rest)
        blob = out / f"{seq}.bin"
        data = blob.read_bytes() if blob.is_file() else b""
        if verb == "LINK":  # #4173: the area as issued (a prefix-judged task compares it at a LINK not run)
            res.setdefault("links", []).append({"target": kv.get("target", ""), "data": data})
        if verb == "SEND-MAP":
            fields = screen_fields(corpus, case, kv["map"], "output")
            vals = decode_record(data, fields, enc, exact=True)  # #7955: NUL is not a blank
            keys = {f["name"]: screen_key(f) for f in fields}  # #5076: an OCCURS field's every occurrence, ACCOUNT.3
            res["screens"].append({"map": kv["map"], **({"mapset": kv["mapset"]} if "mapset" in kv else {}),
                                   "fields": {keys[k][0]: (common.comp5_zos_text(v) if zos5 and isinstance(v, str) else v)
                                              for k, v in vals.items() if keys[k][1] == "O"},
                                   "subfields": map_subfields(corpus, case, kv["map"], data, enc),
                                   "options": sorted(args.partition("opts=")[2].split()),
                                   "cursor": None if kv.get("cursor", "-1") == "-1" else int(kv["cursor"])})  # fmt: skip
        elif verb == "SEND-TEXT":
            text = common._decode_text(data, enc)  # #3815: not text in the page -> the bytes shown, never dropped
            text = common.comp5_zos_text(text) if zos5 and text is not None else text
            res["text"].append(f"<undecodable {data!r} in {enc}>" if text is None else text.rstrip(" \x00"))
            res.setdefault("text_options", []).append(_text_options(args))
            if "len" in kv:  # #5862: the LENGTH the program passed, as CicsTask.sendText records it
                res.setdefault("text_lengths", []).append(int(kv["len"]))
        # the task's own (a LINK level's: no); a RETURN IMMEDIATE that failed (it has a resp, #4270) went on in the program
        elif verb in ("RETURN", "XCTL") and int(kv.get("level", "1")) <= 1 and not (verb == "RETURN" and "resp" in kv):
            key = "transid" if verb == "RETURN" else "program"
            if data and not ca_fields:  # #4270: nothing to read it by -- refused, never compared as empty
                raise Unsupported(f"{verb} with a COMMAREA, in a case that describes none (\"commarea\": null)",
                                  ["COMMAREA"])  # fmt: skip
            ca = (
                decode_record(oracle_commarea(data, ca_fields, case), ca_fields, enc, exact=True, unnamed=True)
                if data
                else None
            )
            res[verb.lower()] = {key: kv.get(key, ""), "commarea": ca}
        elif verb == "ABEND":
            res["abend"] = args
        elif verb == "WRITEQ-TD":  # a record as text in the data page
            if kv.get("resp", "0") == "0":
                text = common._decode_text(data, enc)
                res.setdefault("td", []).append(f"<undecodable {data!r} in {enc}>" if text is None else text)
        elif verb == "WRITE-OPERATOR":  # #4270 zECS (X32): the console message, as text in the data's page
            text = common._decode_text(data, enc)
            res.setdefault("operator", []).append(f"<undecodable {data!r} in {enc}>" if text is None else text)
        elif verb == "WEB-CONVERSE":  # #4767 (X35): the request the program sent, as CicsTask records it
            res.setdefault("web", []).append(cics_web._cobol_web(kv, data, enc))
        elif verb == "WEB-OPEN":  # #4767 (X35): the connection opened, as CicsTask records it
            res.setdefault("webopen", []).append(cics_web._cobol_web_open(kv, enc))
        elif verb == "WEB-CLOSE":  # #4767 (X35): the session closed, as CicsTask.webClose records it
            res.setdefault("webclose", []).append({"resp": int(kv["resp"]), "resp2": int(kv["resp2"])})
        elif verb == "WEB-SEND":  # #4767 (X37): the response the program sent, as CicsTask records it
            res.setdefault("websend", []).append(cics_web._cobol_web_send(kv, data, enc))
        elif verb == "WEB-HEADER":  # #4767 (X38): a response header the program wrote
            res.setdefault("webheader", []).append(cics_web._cobol_web_header(kv, enc))
        elif verb == "WEB-RECEIVE":  # #4767 (X38): the request body the program read, as CicsTask records it
            res.setdefault("webreceive", []).append(cics_web._cobol_web_receive(kv, data, enc))
        elif verb == "WRITEQ-TS":  # #4607: as CicsTask records it (queue, data, resp, item)
            res.setdefault("ts", []).append(cics_tempstorage.cobol_ts(kv, data, enc))
        elif verb in ("READQ-TS", "READQ-TD", "RECEIVE"):  # #4270 (GenApp LGICVS01): as CicsTask records them
            res.setdefault("reads", []).append(_cobol_read(verb, kv, data, enc))
        elif verb == "START":  # #4270 (GenApp LGWEBST5): as CicsTask records it
            res.setdefault("starts", []).append(cics_taskcontrol._cobol_start(kv, data, enc))
            if "channel" in kv:  # #4950: START CHANNEL -- the copy the started task gets (NNN.channel)
                res["starts"][-1]["channel"] = oracle_containers(  # #7845: its COMP-5 bytes as z/OS holds them
                    channel_copy(out / f"{seq}.channel"), container_fields(corpus, case), case
                )
        elif verb == "RETRIEVE":  # #5089: as CicsTask.retrieve records it
            res.setdefault("retrieves", []).append(cics_taskcontrol._cobol_retrieve(kv, data, enc))
        elif verb in cics_filecontrol.FILE_EVENT_VERBS:  # #7434: as CicsTask.readInto / rewriteFrom / unlock record
            res.setdefault("fileevents", []).append(cics_filecontrol.cobol_file_event(verb, kv, data))
        elif verb in equivalence_mq.EVENTS:  # #4892: an MQI call, as QueueManager records it
            res.setdefault("mq", []).append(equivalence_mq.cobol_event(verb, kv, data))
        elif verb == "CHILD":  # #4950: a RUN TRANSID child the task's wait dispatched -- what it did, in its directory
            res.setdefault("children", []).append(outputs(out / kv["dir"] / "out", case, corpus, []))
    res["containers"] = oracle_containers(
        task_containers(out / "containers.out"), container_fields(corpus, case), case
    )  # #4270 (X24): the current channel's, at task end
    res["mq_queues"] = equivalence_mq.queues_left(out / "mq.out")  # #4892: the queues the task left
    dli = {p.stem: p.read_bytes() for p in sorted(out.glob("*.out")) if (out.parent / f"seed.{p.stem}").is_file()}
    if dli or any(out.parent.glob("seed.*")):  # #5278: the databases the task left (the stub's exit dump), by DBD;
        res["dli"] = dli  # none when it never scheduled the PSB: the port's DetDli.leave dumps nothing then either
    if (out / "psb.sched").is_file():  # #11193: the PSB name of each SCHD, in order, in hex
        res["dli_psbs"] = (out / "psb.sched").read_text(encoding="ascii").splitlines()
    left = out / "commarea.out"  # a LINKed program's result: the COMMAREA it left (ggcics GGCAOUT)
    res["linked_commarea"] = (
        decode_record(oracle_commarea(left.read_bytes(), ca_fields, case), ca_fields, enc, exact=True, unnamed=True)
        if left.is_file() and left.stat().st_size
        else None
    )
    return res


# #4053: the symbolic map's subfields besides the data -- what the screen shows besides its text
# <f>F and <f>A are one byte (A REDEFINES F, under a FILLER the layout does not name): the attribute
_SUBFIELDS = {"A": "attr", "F": "attr", "C": "color", "H": "hilight"}


def map_subfields(
    corpus: Path, case: dict[str, Any], map_name: str, data: bytes, enc: str
) -> dict[str, dict[str, int]]:
    """The subfields a SEND MAP's symbolic map holds, as CicsTask.MapSubfields records them: per field (the BMS
    name), the attribute byte (<f>A), extended colour (<f>C) and highlight (<f>H) as their byte values, and length
    -1 (<f>L: the cursor goes there). The harness's DFHBMSCA (tests/equivalence/cics) holds the EBCDIC bytes
    themselves (DFHRED is X'F2'), so the byte is the value. Not set, and not compared: X'00' -- the LOW-VALUES a
    program clears its map with, which BMS reads as "the map's own" -- and a space, which is never a BMS value
    here but WORKING-STORAGE GnuCOBOL initialised to spaces where IBM leaves it undefined (a map the program never
    cleared: the mainframe's bytes are not known, so nothing is claimed about them). #5233: X'40' too -- DFHBMUNP, the
    EBCDIC space, which the port's side (java_subfields) cannot tell from a cleared byte, so neither side claims it.
    #11415: <f>P (programmed symbols) is read only between <f>C and <f>H, where DetCics finds it; its X'00' is left
    out on both sides, so a port that records none differs only where the COBOL side holds a byte."""
    out: dict[str, dict[str, int]] = {}
    scr = case["screens"][map_name]
    layouts = [screen_layout(corpus, str(common.case_path(corpus, scr["copybook"])), scr[side])
               for side in ("input", "output")]  # fmt: skip
    data_names = {screen_key(f)[0] for f in layouts[1] if screen_key(f)[1] == "O"}
    space = " ".encode(enc)
    at = {(*screen_key(f), f["offset"]) for layout in layouts for f in layout}
    for f in (x for layout in layouts for x in layout):
        name, kind = screen_key(f)  # #5076: ACCOUNT.3 for ACCOUNTA(3)
        if name not in data_names or f["offset"] + f["bytes"] > len(data):
            continue
        raw = data[f["offset"] : f["offset"] + f["bytes"]]
        if kind == "L" and f["bytes"] == 2 and int.from_bytes(raw, "big", signed=True) == -1:
            out.setdefault(name, {})["length"] = -1
        elif kind == "P" and f["bytes"] == 1:
            between = (name, "C", f["offset"] - 1) in at and (name, "H", f["offset"] + 1) in at
            if between and raw != b"\x00":
                out.setdefault(name, {})["ps"] = 0x40 if raw == space else raw[0]
        elif kind in _SUBFIELDS and f["bytes"] == 1 and True:
            out.setdefault(name, {})[_SUBFIELDS[kind]] = (
                0x40 if raw == space else raw[0]
            )  # #7955: X'00' and X'40' are values
    return out


def java_subfields(sub: Any) -> dict[str, dict[str, int]]:
    """CicsTask's recorded subfields in the same terms: every attribute / colour / highlight byte (#7955: X'00' and
    the EBCDIC space X'40' are values), length only as -1."""
    out: dict[str, dict[str, int]] = {}
    for name, vals in (sub or {}).items():
        for key, v in (vals or {}).items():
            if v is None or (key == "length" and v != -1):  # #7955: X'00' and X'40' are values, as on the COBOL side
                continue
            if key == "ps" and not int(v) & 0xFF:  # #11415: LOW-VALUES, left out as map_subfields does
                continue
            out.setdefault(name, {})[key] = int(v) if key == "length" else int(v) & 0xFF
    return out


# ---- the Java side --------------------------------------------------------------------
# a table field has a second comment line ("// OCCURS 20 TIMES") between its PICTURE comment and the property (#5233)
_DTO_FIELD = re.compile(r"^\s*//\s*(.+?)\n(?:\s*//[^\n]*\n)?\s*private\s+([\w.<>]+)\s+(\w+);", re.M)


def java_class_file(src: Path, name: str, context: Path | None = None) -> Path | None:
    """The source file of a generated class (#4011): by its path when `name` is qualified
    (`pkg.dto.contract.PcwizWsState`); a simple name as Java resolves it from `context` (the file
    that names it: its single-type imports, its own package, then its on-demand imports); else
    the only class of that name under `src`. None when there is no such class. Two or more
    candidates with nothing to choose between them raise LookupError: a simple-name lookup that
    picks one (entity/PcwizWsState over dto/contract/PcwizWsState) maps the COMMAREA wrong."""
    if "." in name:
        path = src / (name.replace(".", "/") + ".java")
        return path if path.is_file() else None
    if context is not None:
        text = context.read_text(encoding="utf-8")
        single = re.search(rf"^\s*import\s+([\w.]+)\.{re.escape(name)}\s*;", text, re.M)
        if single:
            return java_class_file(src, f"{single.group(1)}.{name}")
        if (context.parent / f"{name}.java").is_file():
            return context.parent / f"{name}.java"
        for pkg in re.findall(r"^\s*import\s+([\w.]+)\.\*\s*;", text, re.M):
            found = java_class_file(src, f"{pkg}.{name}")
            if found:
                return found
    cands = sorted(src.rglob(f"{name}.java"))
    if len(cands) > 1:
        where = ", ".join(p.relative_to(src).as_posix() for p in cands)
        raise LookupError(f"class {name} is ambiguous ({where}): name it by its package")
    return cands[0] if cands else None


def dto_shape(src: Path, cls: str, context: Path | None = None) -> dict[str, Any]:
    """A generated DTO's properties: {java name: COBOL field name} for a field, {java name:
    (DTO class, its shape)} for a part (a composite COMMAREA's segments), from the comment each
    property carries (`// CDEMO-FROM-TRANID: PIC X(04), offset 0 ...`). `cls` is a qualified name
    or a simple one resolved from `context` (java_class_file); a part's class is resolved from
    the DTO that declares it."""
    path = java_class_file(src, cls, context)
    if path is None:
        raise LookupError(f"no generated class {cls} under {src}")
    return _dto_file_shape(src, path)


class TableField(str):
    """#5233: the COBOL name of a DTO property that is a List (an OCCURS table of scalars). The port's input carries it
    in the area's bytes (`tabled`), never as JSON: a scalar there is not a list."""


def _dto_file_shape(src: Path, path: Path) -> dict[str, Any]:
    shape: dict[str, Any] = {}
    for comment, jtype, var in _DTO_FIELD.findall(path.read_text(encoding="utf-8")):
        part = java_class_file(src, jtype, path) if " -> " in comment else None
        if part is not None:
            shape[var] = (part.stem, _dto_file_shape(src, part))
        elif ":" in comment:
            name = comment.split(":", 1)[0].strip()
            shape[var] = TableField(name) if jtype.startswith("List<") else name
    return shape


def to_java(values: dict[str, Any], shape: dict[str, Any], text: frozenset[str] = frozenset(),
            tables: dict[str, Any] | None = None) -> dict[str, Any]:  # fmt: skip
    """{COBOL name: value} -> the DTO's JSON (numbers as numbers, text as the program holds it). A field in `text`
    (an alphanumeric PICTURE) stays text even when it reads as a number: CardDemo's selected transaction id
    '0000000000683580' (PIC X(16)) reached the port as 683580.

    A table's list property is left out (the area's bytes set it) unless `tables` holds the record read by every
    occurrence (#11415: a `dto_entry` scenario has no bytes, so the list is all the port gets)."""

    def value(name: str, v: Any) -> Any:
        if name in text:
            return v
        try:
            d = Decimal(v)
            return int(d) if d == d.to_integral_value() else float(d)
        except (ArithmeticError, ValueError, TypeError):
            return v

    out: dict[str, Any] = {}
    for var, spec in shape.items():
        if isinstance(spec, tuple):
            out[var] = to_java(values, spec[1], text, tables)
        elif isinstance(spec, TableField):
            at = 1
            items = []
            while tables is not None and f"{spec}({at})" in tables:
                items.append(value(spec, tables[f"{spec}({at})"]))  # `text` names the field, not an occurrence
                at += 1
            if items:
                out[var] = items
        elif spec in values:
            out[var] = value(spec, values[spec])
    return out


def dto_raw_overlay(
    sc: dict[str, Any], ca: dict[str, Any], shape: dict[str, Any], ca_fields: list[dict[str, Any]]
) -> dict[str, Any]:
    """#9630: `"dto_raw": {"CA-TYPE": "SDRX"}` on a `dto_entry` scenario: DTO text exactly as stated, not cut to the
    record's PICTURE. The COBOL side still runs the cut record (`commarea`), so a port whose typed write-back does not
    put the DTO back to what the area holds (a program that never touches the area round-trips what it loaded, and
    the normalised input hides a deleted `fill_` setter) leaves the uncut text and differs from the COBOL area.
    A null is a field the typed caller never set (#11193): the record must hold spaces there.
    A DISPLAY or packed number (#11193) is decimal text the PICTURE would cut to the record's value (`_overruns`)."""
    raw = sc.get("dto_raw")
    if raw is None:
        return ca
    name = sc.get("name")
    if not sc.get("dto_entry") or not isinstance(raw, dict) or not raw:
        raise Unsupported(f'scenario {name}: "dto_raw" is a non-empty object on a "dto_entry" scenario', ["COMMAREA"])
    text = alphanumeric(ca_fields)
    record = sc.get("commarea") or {}
    unset = {k for k, v in raw.items() if v is None and not str(record.get(k, "")).strip()}
    scalars = set(_leaves(shape).values()) - {v for v in _leaves(shape).values() if isinstance(v, TableField)}
    numbers = {f["name"]: f for f in ca_fields if f["name"] in scalars}
    bad = sorted(
        k
        for k, v in raw.items()
        if not (k in text and (isinstance(v, str) or k in unset))
        and not (k in numbers and _overruns(v, record.get(k), numbers[k]))
    )
    if bad:
        raise Unsupported(f'scenario {name}: "dto_raw" names {bad}: only alphanumeric fields, with text, or null '
                          "where the record holds spaces, or a DISPLAY / packed number, as decimal text its PICTURE "
                          "cuts to the record's value", ["COMMAREA"])  # fmt: skip
    return {**ca, **to_java(raw, shape, text)}


def _overruns(raw: Any, held: Any, field: dict[str, Any]) -> bool:
    """#11193: whether `raw` is a number too wide for `field` that cuts, as a MOVE does (high-order integer digits and
    low-order decimals), to `held`, the scenario's record value. Binary usage is out: its cut depends on TRUNC."""
    usage = (field.get("usage") or "").upper()
    num = common._pic_numeric(field.get("pic") or "")
    if num is None or usage not in ("", "DISPLAY", "COMP-3", "COMPUTATIONAL-3", "PACKED-DECIMAL"):
        return False
    signed, digits, scale = num
    if not isinstance(raw, str) or not re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", raw):
        return False
    value = Decimal(raw)
    # the DTO's JSON number is a double (`to_java`): a fraction it cannot hold is not the value stated
    if value != int(value) and Decimal(repr(float(value))) != value:
        return False
    if value < 0 and not signed:
        return False
    cut = Decimal(int(abs(value) * 10**scale) % 10**digits) / 10**scale
    try:
        record = Decimal(str(held))
    except ArithmeticError:
        return False
    return (cut if value >= 0 else -cut) == record and value != record


def dto_short_overlay(sc: dict[str, Any], ca: dict[str, Any], shape: dict[str, Any], ca_fields: list[dict[str, Any]],
                      every: dict[str, Any] | None) -> dict[str, Any]:  # fmt: skip
    """#11193: `"dto_short": {"CA-KEY": 3}` on a `dto_entry` scenario: the typed caller's list holds only the first 3
    occurrences of that text table (0 is an empty list). The COBOL side runs the whole record, so every occurrence
    left out must be spaces in it: the same value the port reads for an item the list does not have."""
    short = sc.get("dto_short")
    if short is None:
        return ca
    name = sc.get("name")
    if not sc.get("dto_entry") or not isinstance(short, dict) or not short:
        raise Unsupported(f'scenario {name}: "dto_short" is a non-empty object on a "dto_entry" scenario', ["COMMAREA"])
    tables = {n for n in _leaves(shape).values() if isinstance(n, TableField)}
    text = alphanumeric(ca_fields)
    for table, keep in short.items():
        if table not in tables or table not in text:
            raise Unsupported(f'scenario {name}: "dto_short" names {table}: not a text table of the COMMAREA',
                              ["COMMAREA"])  # fmt: skip
        items: list[str] = []
        while f"{table}({len(items) + 1})" in (every or {}):
            items.append((every or {})[f"{table}({len(items) + 1})"])
        if type(keep) is not int or not 0 <= keep < len(items):
            raise Unsupported(f'scenario {name}: "dto_short" {table} keeps 0 to {len(items) - 1} occurrences, not '
                              f"{keep!r}", ["COMMAREA"])  # fmt: skip
        if any(str(v).strip(" ") for v in items[keep:]):
            raise Unsupported(f'scenario {name}: "dto_short" {table} leaves out an occurrence that is not spaces in '
                              "the record", ["COMMAREA"])  # fmt: skip
        ca = _cut_list(ca, shape, table, items[:keep])
    return ca


def _cut_list(ca: dict[str, Any], shape: dict[str, Any], table: str, items: list[str]) -> dict[str, Any]:
    """`ca` with the list property of `table`, in whichever part of the shape holds it, set to `items`."""
    out = dict(ca)
    for var, spec in shape.items():
        if isinstance(spec, tuple):
            if var in out:
                out[var] = _cut_list(out[var], spec[1], table, items)
        elif isinstance(spec, TableField) and spec == table:
            out[var] = items
    return out


def shape_names(shape: dict[str, Any]) -> set[str]:
    """The COBOL names a DTO shape carries (its nested groups' too)."""
    out: set[str] = set()
    for spec in shape.values():
        if isinstance(spec, tuple):
            out |= shape_names(spec[1])
        else:
            out.add(spec)
    return out


def alphanumeric(fields: list[dict[str, Any]]) -> frozenset[str]:
    """The fields whose PICTURE holds text (X / A), not a number."""
    # the PICTURE's symbols only: X(09) is text -- the 9 in its repetition count is not a digit position
    return frozenset(f["name"] for f in fields
                     if f.get("pic") and not re.search(r"[9SVP]", re.sub(r"\(\d+\)", "", f["pic"].upper())))  # fmt: skip


def _leaves(shape: dict[str, Any]) -> dict[str, str]:
    """{java leaf name: COBOL field name} over the whole shape, parts included."""
    out: dict[str, str] = {}
    for var, spec in shape.items():
        out.update(_leaves(spec[1]) if isinstance(spec, tuple) else {var: spec})
    return out


def _parts(shape: dict[str, Any]) -> dict[str, dict[str, str]]:
    """{java part name: its leaves} over the whole shape."""
    out: dict[str, dict[str, str]] = {}
    for var, spec in shape.items():
        if isinstance(spec, tuple):
            out[var] = _leaves(spec[1])
            out.update(_parts(spec[1]))
    return out


def from_java(obj: dict[str, Any] | None, shape: dict[str, Any]) -> dict[str, Any]:
    """The DTO's JSON -> {COBOL name: value}. The object may be the whole COMMAREA or one of its
    parts (an XCTL passes only CARDDEMO-COMMAREA), so leaves are matched wherever they sit.
    #11415: a null part object is every one of its fields null -- compared, not dropped."""
    names = _leaves(shape)
    parts = _parts(shape)
    out: dict[str, Any] = {}

    def walk(o: Any) -> None:
        for k, v in (o or {}).items():
            if isinstance(v, dict):
                walk(v)
            elif k in names:
                out[names[k]] = v
            elif v is None and k in parts:
                for name in parts[k].values():
                    out.setdefault(name, None)

    walk(obj)
    return out


def _generated_class(src: Path, pattern: str) -> str:
    for p in sorted(src.rglob("*.java")):
        if re.search(pattern, p.read_text(encoding="utf-8")):
            return p.stem
    raise RuntimeError(f"no generated class matches {pattern!r}")


def layout_only(case: dict[str, Any]) -> bool:
    """#7434: `"commarea": {"segments": [...], "layout_only": true}` -- the record is only the LAYOUT of the area the
    task passes on (CAXA's XCTL of a WORKING-STORAGE item, WS-V1 / WS-BLOCK): the forge makes it an entity, never a
    contract DTO, so the port has no COMMAREA class. The port's area is compared as bytes through the layout."""
    return bool((case.get("commarea") or {}).get("layout_only"))


def commarea_class(case: dict[str, Any], src: Path, svc_file: Path) -> str | None:
    """The COMMAREA DTO the task carries: the one the service's handleTransaction takes -- or, for a program that
    receives none and only builds one (CardDemo's sign-on, COSGN00C: it tests EIBCALEN, then XCTLs with
    CARDDEMO-COMMAREA), the generated DTO of the case's first COMMAREA record. None for a case whose program takes no
    COMMAREA at all (`"commarea": null`, #4270: the async credit-card services, whose det service is handleLink())."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base

    if layout_only(case):  # #7434 (#6271): a WORKING-STORAGE record is the layout of the area the task passes on
        return None
    svc_text = svc_file.read_text(encoding="utf-8")
    m = re.search(r"handleTransaction\(String transid, (\w+) request\)", svc_text) or re.search(
        r"handleLink\((\w+) request\)", svc_text
    )  # a LINKed program (CBSA): its contract COMMAREA DTO
    if m and m.group(1) == "Object":  # #5859: an HLASM program's facade (hlasm.service_stub) types no COMMAREA
        # #6072: a service that takes Object but whose case states a typed COMMAREA record (PCCONF, PCDETL, PCIMMA)
        # carries that record's generated DTO; none stated, or no such DTO generated: no DTO, as before
        segments = (case.get("commarea") or {}).get("segments")
        if not segments:
            return None
        base = java_class_base(segments[0]["record"])
        # the forge names a program's own record after its declarer (PcconfWsState); a shared copybook record bare. The
        # service imports the DTO it carries (dto.contract.<Name>), so take the one named for the record
        imported = re.findall(r"import [\w.]*dto\.contract\.(\w+);", svc_text)
        own = java_class_base(case.get("program", "")) + base  # the program's own record: PcconfWsState
        named = [n for n in imported if re.fullmatch(rf"\w*?{base}\d*", n)]
        for name in (own, *([named[0]] if len(named) == 1 else []), base):
            if any(src.rglob(f"{name}.java")):
                return name
        return None
    if m:
        return m.group(1)
    if "commarea" in case and case["commarea"] is None:  # #4270: a program that takes none (handleLink()): no DTO
        return None
    record = case["commarea"]["segments"][0]["record"]
    name = java_class_base(record)
    if not any(src.rglob(f"{name}.java")):
        raise Unsupported(f"no generated COMMAREA class {name} for {record}")
    return name


DB2_JAVA = """    @Autowired org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate db2Jdbc;  // EquivalenceDb2Config

    java.sql.Connection db2() throws java.sql.SQLException {
        return java.sql.DriverManager.getConnection(System.getProperty("gitgalaxy.db2.url"),
            System.getProperty("gitgalaxy.db2.user"), System.getProperty("gitgalaxy.db2.password"));
    }

    void db2Reset() throws IOException {
        String script = Files.readString(in.resolve("db2reset.sql"), StandardCharsets.ISO_8859_1);
        try (var c = db2(); var st = c.createStatement()) {
            c.setAutoCommit(false);
            StringBuilder one = new StringBuilder();
            boolean quote = false;
            for (char ch : (script + ";").toCharArray()) {
                if (ch == '\\'') quote = !quote;
                if (ch == ';' && !quote) {
                    if (!one.toString().isBlank()) st.execute(one.toString());
                    one.setLength(0);
                } else {
                    one.append(ch);
                }
            }
            c.commit();
        } catch (java.sql.SQLException e) {
            throw new IOException(e);
        }
    }

    void db2Dump(String scenario) throws IOException {
        for (String line : Files.readAllLines(in.resolve("db2dumps.txt"), StandardCharsets.ISO_8859_1)) {
            String[] p = line.split("\\t", 3);
            StringBuilder o = new StringBuilder(p[1]).append('\\n');
            try (var c = db2(); var st = c.createStatement(); var rs = st.executeQuery(p[2])) {
                while (rs.next()) {
                    String v = rs.getString(1);
                    o.append(v == null ? "NULL" : v).append('\\n');
                }
            } catch (java.sql.SQLException e) {
                throw new IOException(e);
            }
            Files.writeString(out.resolve(scenario + ".DB2_" + p[0] + ".out"), o.toString(), StandardCharsets.ISO_8859_1);
        }
    }
"""


# #4449: the java-facade side's region (the CICS crucible's, #4343, for the equivalence harness's one-task scenarios).
FACADE_JAVA = """    /** #4449: a facade did not run the scenario's task the way its deployed entry point must. */
    static final class FacadeRefused extends RuntimeException {
        FacadeRefused(String message) {
            super(message);
        }
    }

    /** #4449: the scenario's region, joined while the program's facade runs (-Dequivalence.facades=true). It hands
     *  handleTransaction the very task the scenario built (its COMMAREA, key, screen input, files, faults), or
     *  handleLink the level a LINK makes, and refuses any other: a facade that builds a task of its own, runs
     *  another program, or never runs its task here is not running the path the scenario proves. A LINKed program
     *  (a case's `"linked": true`) is entered by handleLink, any other by handleTransaction; a service with neither
     *  runs through runTask, and `entries` says so. */
    static final class FacadeRegion implements CicsTask.Region {
        final CicsTask scenario;
        final Object commarea;
        final String program;
        String programId;  // #11318: the program's PROGRAM-ID, when it is not the load module name `program`
        final boolean linkedEntry;
        boolean rawArea;  // #6166: a scenario's "link_bytes": the LINK caller passes its COMMAREA as raw bytes (byte[], no DTO)
        boolean plainEntry;  // #9630
        boolean linkEntry;  // #11415: a scenario's "link_entry": a LINK passing the typed request and the area's bytes
        final List<Map<String, Object>> entries = new ArrayList<>();
        CicsTask top;  // the scenario's task, until handleTransaction asks the region for it
        CicsTask linked;  // the level a LINK runs, until handleLink asks for it
        String linkedProgram;
        Object linkedArea;  // #4803: the LINK's COMMAREA read through the linked program's own DTO, when that is another class
        boolean started;  // the scenario's first program began ...
        boolean ended;  // ... and returned normally
        String refused;

        FacadeRegion(CicsTask scenario, Object commarea, String program, boolean linkedEntry) {
            this.scenario = scenario;
            this.commarea = commarea;
            this.program = program;
            this.linkedEntry = linkedEntry;
        }

        @Override
        public CicsTask transaction(String transid, Object ca) {
            CicsTask t = top;
            // #7607: an untyped COMMAREA (raw bytes) has no typed request: the byte overload gets null and the bytes
            boolean untyped = commarea instanceof byte[] && ca == null;
            if (t == null || !t.transid().equals(transid) || (ca != commarea && !untyped)) {
                throw new FacadeRefused("a facade asked the region for a task of " + transid
                        + " that is not the one the scenario starts");
            }
            top = null;
            return t;
        }

        /** #9116: the byte-carrying handleTransaction. The interface default would replace the scenario task's link area
         *  with a copy of `bytes`, so what the task writes back on its RETURN lands in a copy and the caller's own
         *  array (the one the runTask side judges) is never written: a COMMAREA of EIBCALEN >= the layout then looked
         *  unwritten (byte 0 still the stage). The scenario's task already carries that array by reference. */
        @Override
        public CicsTask transaction(String transid, Object ca, byte[] bytes) {
            CicsTask t = transaction(transid, ca);
            return t.linkAreaView() != null || bytes == null ? t : t.withLinkArea(java.util.Arrays.copyOf(bytes, bytes.length));
        }

        @Override
        public CicsTask linked(String p, Object ca) {
            CicsTask t = linked;
            if (t == null || !named(p, linkedProgram) || (area(t) != ca && linkedArea != ca)) {
                throw new FacadeRefused("a facade asked the region for a level of " + p
                        + " that is not the LINK the scenario made");
            }
            linked = null;
            return t;
        }

        @Override
        public void run(CicsTask task, String p, Consumer<CicsTask> self) {
            if (task == scenario && !started) {
                if (!named(p, program)) {
                    throw new FacadeRefused("the facade of " + program + " ran program " + p);
                }
                started = true;
                self.accept(task);
                ended = true;
                return;
            }
            self.accept(task);
        }

        private boolean named(String p, String loadModule) {
            return p.equals(loadModule) || (programId != null && p.equals(programId) && program.equals(loadModule));
        }

        /** The scenario's program, entered through its facade. */
        void start(Object service) {
            if (linkedEntry || linkEntry) {
                // #11193: "link_entry" with "plain_entry" is a caller that passes the typed record and no bytes:
                // handleLink(request), which no other scenario of a transaction program reaches
                boolean byReference = linkEntry && plainEntry;
                Method mb = !byReference && (rawArea || linkEntry) ? facade(service, "handleLink", 2, true) : null;
                boolean rawBytes = commarea instanceof byte[] && scenario.linkAreaView() != null;
                boolean typed = commarea != null && (linkEntry || scenario.linkAreaView() == null);
                if (mb != null && (rawBytes || (typed && mb.getParameterTypes()[0].isInstance(commarea)))) {
                    // #6166: a caller that passes the COMMAREA's raw bytes (handleLink(request, byte[] area)); the
                    // bytes the program left there come back by lastLinkBytes(), which must be the area's own. A
                    // typed COMMAREA with no area (dto_entry) is the same overload given a null area: the caller
                    // passed none, and lastLinkBytes() must say so
                    linked = scenario;
                    linkedProgram = program;
                    entry(program, "handleLink (bytes)");
                    byte[] view = scenario.linkAreaView();
                    call(mb, service, rawBytes ? null : commarea, view);  // raw bytes: no typed request, the task's COMMAREA is them
                    if (linked != null) {
                        throw new FacadeRefused("handleLink (bytes) of " + program + " did not run its task in the region");
                    }
                    Method accessor = method(service, "lastLinkBytes", 0);
                    if (accessor == null) {
                        throw new FacadeRefused("handleLink (bytes) of " + program + " has no lastLinkBytes()");
                    }
                    byte[] left = (byte[]) call(accessor, service);
                    if (!java.util.Arrays.equals(left, scenario.linkAreaTaken() ? scenario.linkAreaView() : null)) {
                        throw new FacadeRefused("lastLinkBytes() of " + program
                                + " is not the bytes its task left in the LINK COMMAREA");
                    }
                    return;
                }
                if (linkEntry && !byReference) {
                    throw new FacadeRefused("\\"link_entry\\": " + program + " has no handleLink taking this COMMAREA and bytes");
                }
                Method m = method(service, "handleLink", 1);
                if (m == null && commarea == null) {  // #4270: a program that takes no COMMAREA: handleLink()
                    m = method(service, "handleLink", 0);
                }
                if (m == null) {
                    runTask(service);
                    return;
                }
                if (commarea == null && m.getParameterCount() == 1
                        && m.getParameterTypes()[0].getSimpleName().endsWith("ChannelIn")) {
                    // #4270: a channel program's handleLink takes its channel as a DTO, not a task: no task facade
                    // (#4343) can carry the scenario's task, so it runs through runTask, and `entries` says so
                    entry(program, "runTask (a channel program: handleLink(" + m.getParameterTypes()[0].getSimpleName()
                            + ") is no task facade, #4343)");
                    started = true;
                    call(method(service, "runTask", 1), service, scenario);
                    ended = true;
                    return;
                }
                if (commarea instanceof byte[] && m.getParameterCount() == 1
                        && !m.getParameterTypes()[0].isInstance(commarea)) {
                    // #7954 (X10): a caller with no typed layout (commarea_hex on a typed case): handleLink(Dto) is
                    // typed, so no facade carries raw bytes without link_bytes; the task runs through runTask, and
                    // `entries` says so
                    entry(program, "runTask (raw bytes: handleLink(" + m.getParameterTypes()[0].getSimpleName()
                            + ") takes a typed COMMAREA, #7954)");
                    started = true;
                    call(method(service, "runTask", 1), service, scenario);
                    ended = true;
                    return;
                }
                if (commarea != null && !m.getParameterTypes()[0].isInstance(commarea)) {
                    throw new FacadeRefused("handleLink of " + program + " takes a " + m.getParameterTypes()[0].getName()
                            + ", the scenario's COMMAREA is a " + commarea.getClass().getName());
                }
                linked = scenario;
                linkedProgram = program;
                entry(program, "handleLink");
                Object got = m.getParameterCount() == 0 ? call(m, service) : call(m, service, commarea);
                if (linked != null) {
                    throw new FacadeRefused("handleLink of " + program + " did not run its task in the region");
                }
                if (m.getReturnType() != void.class && got != commarea) {
                    throw new FacadeRefused("handleLink of " + program
                            + " answered a COMMAREA other than the one passed to it by reference");
                }
                return;
            }
            Method one = facade(service, "handleTransaction", 1, false);
            Method two = facade(service, "handleTransaction", 2, false);
            Method oneB = facade(service, "handleTransaction", 2, true);
            Method twoB = facade(service, "handleTransaction", 3, true);
            if (one == null && two == null && oneB == null && twoB == null) {
                runTask(service);
                return;
            }
            top = scenario;
            Method used;
            Object got;
            boolean carriesBytes = false;
            // #4965: the byte-carrying overload when the service has one (no bytes of a previous task in: the
            // scenario's COMMAREA is the DTO), else the DTO one
            if (plainEntry) {
                // #9630: the scenario asks for the overload with no bytes; never fall back to another one
                if (two == null || (commarea != null && !two.getParameterTypes()[1].isInstance(commarea))) {
                    throw new FacadeRefused("plain_entry: " + program
                            + " has no handleTransaction(transid, request) that takes the COMMAREA");
                }
                used = two;
                entry(program, "handleTransaction");
                got = call(two, service, scenario.transid(), commarea);
            } else if (commarea == null && oneB != null) {
                used = oneB;
                carriesBytes = true;
                entry(program, "handleTransaction");
                got = call(oneB, service, scenario.transid(), null);
            } else if (twoB != null && (commarea == null || twoB.getParameterTypes()[1].isInstance(commarea))) {
                used = twoB;
                carriesBytes = true;
                entry(program, "handleTransaction");
                // #5233: the bytes the scenario's task starts with (a table's later occurrences are only there), not none
                got = call(twoB, service, scenario.transid(), commarea, scenario.linkAreaView());
            } else if (commarea == null && one != null) {
                used = one;
                entry(program, "handleTransaction");
                got = call(one, service, scenario.transid());
            } else if (two != null && (commarea == null || two.getParameterTypes()[1].isInstance(commarea))) {
                used = two;
                entry(program, "handleTransaction");
                got = call(two, service, scenario.transid(), commarea);
            } else if (commarea instanceof byte[] && twoB != null) {
                // #7607: an untyped COMMAREA (commarea_hex, #5859) is the caller's raw bytes, not a DTO: the
                // byte-carrying overload takes them as the task's starting area, with no typed request
                used = twoB;
                carriesBytes = true;
                entry(program, "handleTransaction");
                got = call(twoB, service, scenario.transid(), null, (byte[]) commarea);
            } else if (commarea instanceof byte[]) {
                // #8121: a program with no DFHCOMMAREA (its COMM-AREA is WORKING-STORAGE) has no handleTransaction that
                // takes bytes, yet a re-entry (EIBCALEN > 0) starts with them: the task runs through runTask, and
                // `entries` says so. Only raw bytes: a typed COMMAREA no overload takes still refuses below
                entry(program, "runTask (raw bytes: no handleTransaction of " + program + " takes them, #8121)");
                top = null;
                started = true;
                call(method(service, "runTask", 1), service, scenario);
                ended = true;
                return;
            } else {
                throw new FacadeRefused("handleTransaction of " + program + " cannot take the COMMAREA ("
                        + commarea.getClass().getName() + ") the task starts with");
            }
            if (top != null) {
                throw new FacadeRefused("handleTransaction of " + program + " did not run its task in the region");
            }
            if (used.getReturnType() != void.class && !answered(got, scenario, used.getReturnType(), service)) {
                throw new FacadeRefused("handleTransaction of " + program
                        + " answered a COMMAREA other than the one its RETURN passes on");
            }
            if (carriesBytes) {
                Method accessor = null;
                for (Method m : service.getClass().getMethods()) {
                    if (m.getName().equals("lastAnswerBytes") && m.getParameterCount() == 0) {
                        accessor = m;
                    }
                }
                if (accessor == null) {
                    throw new FacadeRefused("handleTransaction (bytes) of " + program + " has no lastAnswerBytes()");
                }
                // #4965: the bytes the byte-carrying overload answers are the ones its task's RETURN passed on
                if (!java.util.Arrays.equals((byte[]) call(accessor, service), scenario.returnedBytes())) {
                    throw new FacadeRefused("lastAnswerBytes() of " + program
                            + " is not the bytes its RETURN passes on");
                }
            }
        }

        /** A service with no facade: the scenario through its runTask, as the runTask side runs it. */
        void runTask(Object service) {
            entry(program, "runTask");
            started = true;
            call(method(service, "runTask", 1), service, scenario);
            ended = true;
        }

        /** A program the task LINKs to (the case's `programs`), through its service's handleLink (else runTask). */
        void enter(String p, CicsTask task, Object service) {
            Method m = method(service, "handleLink", 1);
            if (m == null) {
                entry(p, "runTask");
                call(method(service, "runTask", 1), service, task);
                return;
            }
            Object ca = area(task);
            if (ca == null && m.getParameterTypes()[0].getSimpleName().endsWith("ChannelIn")) {
                // #4270 (async SEQPNT): a LINK CHANNEL to a channel program, as start() enters one -- its handleLink
                // takes the channel as a DTO, not a task: no task facade (#4343) can carry the LINK's level, so it
                // runs through runTask, and `entries` says so
                entry(p, "runTask (a channel program: handleLink(" + m.getParameterTypes()[0].getSimpleName()
                        + ") is no task facade, #4343)");
                call(method(service, "runTask", 1), service, task);
                return;
            }
            Object passed = ca;
            // #11318: raw bytes for a DTO with no layout (LGSTSQ's) go by the byte overload, as start() enters one
            Class<?> dto = m.getParameterTypes()[0];
            Method bytesEntry = ca instanceof byte[] && !dto.isInstance(ca) && task.linkAreaView() != null
                    && java.util.Arrays.stream(dto.getMethods()).noneMatch(x -> x.getName().equals("fromCommarea"))
                    ? facade(service, "handleLink", 2, true) : null;
            if (bytesEntry != null) {
                passed = null;
            } else if (ca != null && !dto.isInstance(ca)) {
                // #4803: LINK passes bytes. A caller's COMMAREA of another DTO class (EPSCMORT's EPSMTCOM, EPSCSMRT's own
                // DFHCOMMAREA) is read through the linked program's DTO by layout, as CicsTask.returned does for a RETURN;
                // the program still runs on the task's own area, so what it changes the caller sees. No layout, or fewer
                // bytes than the target's record: refused, never guessed.
                passed = convertLayout(p, ca, dto);
            }
            Object outerArea = linkedArea;
            CicsTask outer = linked;
            String outerProgram = linkedProgram;
            linked = task;
            linkedProgram = p;
            linkedArea = passed;
            entry(p, bytesEntry != null ? "handleLink (bytes)" : "handleLink");
            try {
                if (bytesEntry != null) {
                    call(bytesEntry, service, null, task.linkAreaView());
                } else {
                    call(m, service, passed);
                }
            } catch (RuntimeException e) {
                if (linked == task && !(e instanceof FacadeRefused)) {  // it never asked the region for its level
                    throw new FacadeRefused("handleLink of " + p + " threw before it ran its level: " + e);
                }
                throw e;
            }
            if (linked == task) {
                throw new FacadeRefused("handleLink of " + p + " did not run its task in the region");
            }
            linked = outer;
            linkedProgram = outerProgram;
            linkedArea = outerArea;
        }

        /** #4803: `ca` read through `type` by layout (toCommarea -> fromCommarea), or a refusal by name. */
        Object convertLayout(String p, Object ca, Class<?> type) {
            String why = "handleLink of " + p + " takes a " + type.getName() + ", the LINK passed a "
                    + ca.getClass().getName();
            try {
                Method from = type.getMethod("fromCommarea", byte[].class);
                if (!java.lang.reflect.Modifier.isStatic(from.getModifiers())) {
                    throw new FacadeRefused(why + " (no layout converts one into the other)");
                }
                if (ca instanceof byte[] || ca instanceof String) {
                    // #10645: a COMMAREA is bytes in CICS: a raw byte[] is the target's layout as it is, a String is
                    // those bytes in the port's page. Read through the target's DTO like any other area; a length
                    // that does not fill its record is refused by fromCommarea, never padded or guessed
                    byte[] raw;
                    if (ca instanceof byte[] b) {
                        raw = b;
                    } else {
                        java.nio.charset.Charset page = (java.nio.charset.Charset)
                                Class.forName("__PKG__.entity.vsam.CobolRecords").getMethod("charset").invoke(null);
                        raw = ((String) ca).getBytes(page);
                    }
                    return from.invoke(null, (Object) raw);
                }
                Method to = ca.getClass().getMethod("toCommarea");
                if (to.getReturnType() != byte[].class) {
                    throw new FacadeRefused(why + " (no layout converts one into the other)");
                }
                return from.invoke(null, (Object) to.invoke(ca));
            } catch (NoSuchMethodException e) {
                throw new FacadeRefused(why + " (no layout converts one into the other)");
            } catch (java.lang.reflect.InvocationTargetException e) {
                throw new FacadeRefused(why + ": " + e.getCause());
            } catch (IllegalAccessException | ClassNotFoundException e) {
                throw new FacadeRefused(why + ": " + e);
            }
        }

        void entry(String p, String method) {
            Map<String, Object> e = new LinkedHashMap<>();
            e.put("program", p);
            e.put("method", method);
            if (!entries.contains(e)) {
                entries.add(e);
            }
        }

        /** Calls a facade: what the program throws (an abend, a condition) is thrown as itself; what the facade
         *  throws before the scenario's task ran (a task of its own failing) or after its program returned normally
         *  (e.g. task.returned(..) refusing the COMMAREA) is a refusal. */
        Object call(Method m, Object service, Object... args) {
            try {
                return m.invoke(service, args);
            } catch (InvocationTargetException e) {
                Throwable cause = e.getCause();
                if ((!started || ended) && !(cause instanceof FacadeRefused)) {
                    throw new FacadeRefused(m.getName() + " of " + program + " threw "
                            + (started ? "after its task ended: " : "before it ran the scenario's task: ") + cause);
                }
                throw cause instanceof RuntimeException r ? r : new IllegalStateException(cause);
            } catch (IllegalAccessException e) {
                throw new IllegalStateException(e);
            }
        }
    }

    /** Whether a facade answered the COMMAREA its task's RETURN passed on: that very object -- or, where the facade
     *  answers its own DTO and the task RETURNed another record (#4449), those bytes read through it (task.returned):
     *  a fresh object of the facade's type, laid out as the same bytes. */
    static boolean answered(Object got, CicsTask task, Class<?> type, Object service) {
        Object raw = task.returned(Object.class);
        if (got == raw) {
            return true;
        }
        if (raw instanceof byte[] wide && got != null && service != null && !(got instanceof byte[])
                && java.util.Arrays.stream(got.getClass().getMethods()).noneMatch(m -> m.getName().equals("fromCommarea"))) {
            // #5089: a DTO with no layout (a POINTER, a LENGTH that differs from the record) is read through the
            // program's own codec; written back, it must give the bytes the RETURN passed, over the span both define
            try {
                return (Boolean) service.getClass().getMethod("wideSame", byte[].class, Object.class).invoke(service, wide, got);
            } catch (ReflectiveOperationException | RuntimeException e) {
                return false;
            }
        }
        if (raw instanceof byte[] wide && got != null && got.getClass() == type) {
            // #4695: a RETURN with a LENGTH past the DTO passes the COMMAREA as bytes (the region's EBCDIC); the facade
            // answers its own DTO, those bytes read through its layout in the port's page -- never a different record
            try {
                java.nio.charset.Charset page = (java.nio.charset.Charset) Class.forName("__PKG__.entity.vsam.CobolRecords")
                        .getMethod("charset").invoke(null);
                byte[] text = new String(wide, java.nio.charset.Charset.forName("IBM037")).getBytes(page);
                Method bytes = type.getMethod("toCommarea");
                Object expected = type.getMethod("fromCommarea", byte[].class).invoke(null, (Object) text);
                return java.util.Arrays.equals((byte[]) bytes.invoke(got), (byte[]) bytes.invoke(expected));
            } catch (ReflectiveOperationException | RuntimeException e) {
                return false;
            }
        }
        if (raw == null || got == null || type.isInstance(raw) || got.getClass() != type) {
            return false;
        }
        try {
            Method bytes = type.getMethod("toCommarea");
            return java.util.Arrays.equals((byte[]) bytes.invoke(got), (byte[]) bytes.invoke(task.returned(type)));
        } catch (ReflectiveOperationException | RuntimeException e) {
            return false;
        }
    }

    static Object area(CicsTask task) {
        return task.hasCommarea() ? task.commarea(Object.class) : null;
    }

    /** #4965: the overload of `name` with `params` parameters that does (bytes) or does not end in the raw
     *  COMMAREA bytes (byte[]): `handleTransaction(String, byte[])` is not the DTO-less `(String, T)`. */
    static Method facade(Object service, String name, int params, boolean bytes) {
        for (Method m : service.getClass().getMethods()) {
            if (m.getName().equals(name) && m.getParameterCount() == params
                    && (m.getParameterTypes()[params - 1] == byte[].class) == bytes) {
                return m;
            }
        }
        return null;
    }

    /** The service's public method `name` taking `params` parameters (the deployed bean: a proxy's too), or null. */
    static Method method(Object service, String name, int params) {
        for (Method m : service.getClass().getMethods()) {
            if (m.getName().equals(name) && m.getParameterCount() == params) {
                return m;
            }
        }
        return null;
    }
"""


def _svc_var(program: str) -> str:
    """The test's field for a program's service (a LINK target the case runs)."""
    import equivalence_java as ej

    s = ej._service_class(program)
    return "linked" + s


def _instance_accessors(src: Path, ent: str) -> tuple[str, str] | None:
    """#7965 slice 3b: how the forge's entity carries the instance (its own column, or in its @EmbeddedId key), as the
    port reads it (`det.cics_filecontrol.instance_accessors`): set only on a CSD template's file, whose port store reads
    the rows of the instance it was asked for, so the harness tags the case's own rows with theirs."""
    from gitgalaxy.tools.cobol_to_java.det.cics_filecontrol import instance_accessors

    return instance_accessors(src, ent)


def check_entity_table(src: Path, dsn: str, ent: str) -> None:
    """#8196: a case names the generated entity of each dataset, but a bare record name goes to whichever file the estate
    claims it for first, so a corpus case added later can take it (WS-REC: SFILE took `WsRec`, UFILE became `UfileWsRec`)
    and the Java leg then seeds and dumps another file's table. When the entity's table is not the dataset's
    (`vsam_<last qualifier>`) and another generated entity owns it, refuse naming that entity."""
    want = "vsam_" + re.sub(r"[^a-z0-9]+", "_", dsn.rsplit(".", 1)[-1].lower()).strip("_")
    owner: dict[str, str] = {}
    for path in sorted(src.rglob("entity/vsam/*.java")):
        m = re.search(r'@Table\(name = "([^"]+)"', path.read_text(encoding="utf-8"))
        if m:
            owner[path.stem] = m.group(1)
    if ent in owner and owner[ent] != want:
        right = sorted(n for n, t in owner.items() if t == want)
        if right:
            raise Unsupported(f'dataset {dsn}: entity "{ent}" is table {owner[ent]}, not {want}; use "{right[0]}"',
                              ["VSAM"])  # fmt: skip


_ENTRY_TRUNC = re.compile(r"boolean truncBefore = Cobol\.swapTruncBinary\((true|false)\);")
_ENTRY_PFD = re.compile(r"boolean pfdBefore = Cobol\.swapNumprocPfd\((true|false)\);")
_ENTRY_COMP5 = "boolean comp5Before = Cobol.swapZosComp5(true);"  # #7646: swapped on only, so the opposite is off


def jvm_profile_probe(svc_text: str, pkg: str) -> tuple[str, str]:
    """#11612: the Java lines that set the thread's TRUNC / NUMPROC to the OPPOSITE of the ones the program's entry swaps
    in (read off its `boolean truncBefore = Cobol.swapTruncBinary(X)` / `pfdBefore` lines), and those that, after the
    task, record whether they were handed back. A port that deletes its restore leaves its own value behind (the next
    scenario of the one session JVM, or a caller, would run under it): the task then carries a JVM-PROFILE-LEAK event the
    COBOL side never has. A program that also swaps the z/OS COMP-5 order on is probed for that restore too. ("", "") for a service without both swaps (nothing to restore), or one whose entry's
    values are not literals (the opposite is unknown, so no probe: never a blind one).
    """
    trunc, pfd = _ENTRY_TRUNC.search(svc_text), _ENTRY_PFD.search(svc_text)
    if not trunc or not pfd:
        return "", ""
    set_trunc, set_pfd = ("false" if trunc[1] == "true" else "true"), ("false" if pfd[1] == "true" else "true")
    cobol = f"{pkg}.cobolrt.Cobol"
    before = (
        f"            boolean profTruncWas = {cobol}.swapTruncBinary({set_trunc});\n"
        f"            boolean profPfdWas = {cobol}.swapNumprocPfd({set_pfd});\n"
    )
    leaks = [
        f"{cobol}.swapTruncBinary(profTruncWas) != {set_trunc}",
        f"{cobol}.swapNumprocPfd(profPfdWas) != {set_pfd}",
    ]
    if _ENTRY_COMP5 in svc_text:
        before += f"            boolean profComp5Was = {cobol}.swapZosComp5(false);\n"
        leaks.append(f"{cobol}.swapZosComp5(profComp5Was) != false")
    joined = "\n                    | ".join(leaks)
    after = f"            boolean profLeak = {joined};\n"
    return before, after


def callee_run(program: str, var: str, svc_text: str, pkg: str) -> tuple[str, bool]:
    """The `Programs.run` line for one of the case's other programs, and whether it is profile-probed (#11612): the
    entry's `jvm_profile_probe` sees only the entry's own restore, so a LINK / RUN TRANSID target is probed around its
    own `runTask` (a `finally`: it may end by abend or a refusal). Its leak is the test's `calleeLeak` field."""
    before, after = jvm_profile_probe(svc_text, pkg)
    call = f"{var}.runTask(t);"
    if before:
        call = f"\n{before}                        try {{ {call} }} finally {{\n{after}calleeLeak |= profLeak; }}\n"
    line = (
        f'                    if ("{program}".equals(program)) {{ if (facades) {{ region.enter("{program}", t, {var}); }} '
        f"else {{ {call} }} return; }}\n"
    )
    return line, bool(before)


def cics_equivalence_test(case: dict[str, Any], src: Path, files: list[dict[str, Any]],
                          programs: list[str] | None = None, tdqueues: dict[str, str] | None = None,
                          tdattrs: dict[str, dict[str, str]] | None = None) -> str:  # fmt: skip
    """EquivalenceRunTest for a CICS case: the files loaded through their entities' codecs, then
    each scenario (in/scenarios.json) run as a CicsTask through the service's runTask, its events
    written to out/<scenario>.json -- a screen as its screenValues(), a COMMAREA as its DTO."""
    import equivalence_java as ej

    pkg = ej.PKG
    # #5945: the scenario's stated TOD for CALL ZUIDSTCK (only a case that states one carries the driver lines)
    tod_stmt = '            stateTod(sc.has("tod") ? sc.get("tod").asText() : null);\n' if case_states_tod(case) else ""
    tod_helper = (
        f"""    /** #5945 (X47): the scenario's TOD, or none, for the port's ZUIDSTCK stand-in (the stub's $GGC_ZUIDSTCK_TOD). */
    static void stateTod(String hex) {{
        try {{
            Class.forName("{pkg}.cobolrt.le.Zuidstck").getMethod("state", String.class).invoke(null, hex);
        }} catch (ReflectiveOperationException e) {{
            throw new IllegalStateException("a stated TOD for a port with no cobolrt.le.Zuidstck", e);
        }}
    }}

"""
        if case_states_tod(case)
        else ""
    )
    svc = ej._service_class(case["program"])
    var = svc[0].lower() + svc[1:]
    prof_before, prof_after = jvm_profile_probe(next(src.rglob(f"{svc}.java")).read_text(encoding="utf-8"), pkg)
    program_id = f'            region.programId = "{case["program_id"]}";\n' if case.get("program_id") else ""
    ca = commarea_class(case, src, next(src.rglob(f"{svc}.java")))
    commarea_java = ("null" if ca is None else 'sc.get("commarea").isNull() ? null\n                    : '
                     f'json.treeToValue(sc.get("commarea"), {pkg}.dto.contract.{ca}.class)')  # fmt: skip
    screens = {m: _generated_class(src, rf'String MAP = "{m}";') for m in case["screens"]}
    # The estate has the CICS exception package only when some program throws or handles one (UowForge): IBM DBB
    # MortgageApplication's do not, so nothing there can throw CicsAbendException and the test catches none.
    has_abend = any(src.rglob("exception/CicsAbendException.java"))
    abend_import = f"import {pkg}.exception.CicsAbendException;\n" if has_abend else ""
    # #4270: an estate with no BMS map (the async credit-card example) has no screen view models to convert
    has_screens = any(src.rglob("dto/screen/ScreenModel.java"))
    screen_import = f"import {pkg}.dto.screen.ScreenModel;\n" if has_screens else ""
    screen_copy = ("                if (copy.get(\"screen\") instanceof ScreenModel s) {\n"
                   "                    copy.put(\"screen\", s.screenValues());\n"
                   "                }\n") if has_screens else ""  # fmt: skip
    by_base = {f["base"]: f for f in files}
    region = case.get("region") or {}
    region_java = f'"{region["applid"]}", "{region["sysid"]}"' if region.get("applid") else "null, null"
    # #7487: the files the region defines are the ones the stub's files.cfg names (the CSD names with the case's install
    # symbols resolved); the port answers FILENOTFOUND for any other, as the stub does, never by a template's shape
    region_files_java = ", ".join(  # #7965: and the extra instances the case states
        jstr_java(n)
        for n in [*(_cfg_file_name(case, f) for f in files), *(n for n, _ in region_instances(case, files))]
    )
    csd_java = ""
    if tdqueues is not None:  # the CSD's transient-data queues: a WRITEQ TD to any other is QIDERR
        names = ", ".join(f'"{q}"' for q in sorted(tdqueues))
        csd_java += f"            task.withTdQueues(java.util.Set.of({names}));\n"
        kinds = ", ".join(f'"{q}", "{tdqueues[q]}"' for q in sorted(tdqueues) if tdqueues[q])
        # #5079 (X57): each queue's TYPE (none stated: ""), which decides what READQ TD / DELETEQ TD do
        csd_java += f"            task.withTdQueueTypes(java.util.Map.of({kinds}));\n"
        if tdattrs:  # #5168 (X61): the other attributes that decide what READQ / WRITEQ / DELETEQ TD do
            flat = ", ".join(f'"{q}", "{k}", "{v}"' for q in sorted(tdattrs) for k, v in tdattrs[q].items())
            csd_java += f"            task.withTdQueueAttributes({flat});\n"
    extras = [x["program"].upper() for x in case.get("programs", [])]
    callees = [  # the case's other programs (a LINK's target), each through its service (#4449: java-facade: its handleLink)
        callee_run(p, _svc_var(p), "".join(f.read_text(encoding="utf-8") for f in svc), pkg)
        for p, svc in ((p, sorted(src.rglob(f"{ej._service_class(p)}.java"))[:1]) for p in extras)
    ]
    runs = "".join(line for line, _ in callees)
    leaks = ["profLeak"] if prof_after else []
    if any(probed for _, probed in callees):
        leaks.append("calleeLeak")
        prof_before += "            calleeLeak = false;\n"
    prof_event = (
        f"            if ({' || '.join(leaks)}) {{  // #11612: the port left its TRUNC / NUMPROC on the thread; "
        "COBOL has no such event\n"
        '                events.add(new LinkedHashMap<>(Map.of("event", "JVM-PROFILE-LEAK")));\n'
        "            }\n"
        if leaks
        else ""
    )
    transactions = case_transactions(case) if case.get("transactions") is not None else None
    gone = undefined_programs(case)  # #7589
    if (
        programs is not None or extras or transactions is not None or gone
    ):  # the CSD's programs: an XCTL / LINK / INQUIRE
        # of any other is PGMIDERR; #4270: its transactions (a RUN TRANSID / START of any other is TRANSIDERR)
        defined = (f"java.util.Set.of({', '.join(f'{chr(34)}{p}{chr(34)}' for p in programs)}).contains(program)"
                   if programs is not None else "true")  # fmt: skip
        if gone:  # #7589: stated undefined, whatever the CSD says
            defined = (
                f"!java.util.Set.of({', '.join(f'{chr(34)}{p}{chr(34)}' for p in gone)}).contains(program) && {defined}"
            )
        tx_java = ("" if transactions is None else "                public boolean transaction(String transid) { "
                   f"return java.util.Set.of({', '.join(f'{chr(34)}{t}{chr(34)}' for t in transactions)})"
                   ".contains(transid); }\n")  # fmt: skip
        kids = case_child_programs(case)  # #4950: the program a RUN TRANSID child runs
        tx_java += ("" if not kids else "                public String program(String transid) { return "
                    f"java.util.Map.ofEntries({', '.join(f'java.util.Map.entry({chr(34)}{t}{chr(34)}, {chr(34)}{p}{chr(34)})' for t, p in kids.items())})"
                    ".get(transid); }\n")  # fmt: skip
        csd_java += (f"            task.withPrograms(new CicsTask.Programs() {{\n"
                     f"                public boolean defined(String program) {{ return {defined}; }}\n"
                     f"{tx_java}"
                     f"                public void run(String program, CicsTask t) {{\n"
                     f"{runs}"
                     f'                    throw new NotRun(program);  // #4173: the task ends here (NOPROGRAM)\n'
                     f"                }}\n"
                     f"            }});")  # fmt: skip
    fields, loads, dumps = [], [], []
    for dsn, spec in case.get("datasets", {}).items():
        if by_base[dsn].get("runtime"):  # #4771: stated for the COBOL leg; the project stores no file named at run time
            continue
        if by_base[dsn].get("organization") in ("ESDS", "RRDS"):  # #4213: the region's ESDS / #11410 RRDS, on the task
            f = by_base[dsn]
            kind = "Esds" if f["organization"] == "ESDS" else "Rrds"
            csd_java += (
                f'            task.with{kind}("{f["file"]}", {f["reclen"]}, records(sc, "{dsn}", {f["reclen"]}));\n'
            )
            dumps.append(
                f'            dump(sc.get("name").asText() + ".{dsn}.out", task.{kind.lower()}Records("{f["file"]}"));'
            )
            continue
        ent = spec["entity"]
        check_entity_table(src, dsn, ent)
        repo = f"{ent[0].lower()}{ent[1:]}Repository"
        fields.append(f"    @Autowired {pkg}.repository.vsam.{ent}Repository {repo};")
        insts = instance_data(case, files).get(dsn)
        acc = _instance_accessors(src, ent)
        if insts is None and acc is not None:
            insts = []  # #7965 slice 3b: the port's template store is the rows of ONE instance: the case's own, tagged
        if insts is None:
            loads.append(
                f"            {repo}.deleteAll();\n"
                f'            load(sc, "{dsn}", {by_base[dsn]["reclen"]}, {pkg}.entity.vsam.{ent}::fromRecord, {repo});'
            )
            dumps.append(f'            dump(sc.get("name").asText() + ".{dsn}.out", {repo}.findAll().stream()'
                         f'.map(row -> row.toRecord(TEXT)).toList());')  # fmt: skip
        else:  # #7965 slice 2: each instance's rows carry its name in VSAM_INSTANCE, and are dumped by it
            own = _cfg_file_name(case, by_base[dsn])
            get, put = acc or ("{r}.getVsamInstance()", "{r}.setVsamInstance({i})")
            seed = f"            {repo}.deleteAll();\n"
            for dd, inst in [(dsn, own), *((f"{dsn}.{n}", n) for n, _ in insts)]:
                seed += (f'            load(sc, "{dd}", {by_base[dsn]["reclen"]}, (b, cs) -> {{ var row = '
                         f"{pkg}.entity.vsam.{ent}.fromRecord(b, cs); {put.format(r='row', i=jstr_java(inst))}; "
                         f"return row; }}, {repo});\n")  # fmt: skip
            loads.append(seed.rstrip("\n"))
            for suffix, inst in [("", own), *((f".{n}", n) for n, _ in insts)]:
                dumps.append(f'            dump(sc.get("name").asText() + ".{dsn}{suffix}.out", {repo}.findAll().stream()'
                             f".filter(row -> {jstr_java(inst)}.equals({get.format(r='row')}))"
                             ".map(row -> row.toRecord(TEXT)).toList());")  # fmt: skip
        if variable_file(case, dsn):  # #6839: its record lengths, in and out
            own_n = _cfg_file_name(case, by_base[dsn])
            # #7965 slice 5: a store that names its instance keeps lengths per instance (CicsTask.instanceKey); any
            # other is one shared table under the entity
            key = f'CicsTask.instanceKey("{ent}", {jstr_java(own_n)})' if acc is not None else f'"{ent}"'
            loads.append(f'            lengthsIn(sc, "{dsn}", {key});')
            dumps.append(f'            lengthsOut(sc.get("name").asText() + ".{dsn}.len.out", {key});')
            for n, f in region_instances(case, files):  # each extra instance: its own `.len`, in and out
                if f["base"] == dsn and acc is not None:
                    ikey = f'CicsTask.instanceKey("{ent}", {jstr_java(n)})'
                    loads.append(f'            lengthsIn(sc, "{dsn}.{n}", {ikey});')
                    dumps.append(f'            lengthsOut(sc.get("name").asText() + ".{dsn}.{n}.len.out", {ikey});')
    # a Db2 case: the tables reset to the seed before each task (in/db2reset.sql), each compared table dumped after
    # it (in/db2dumps.txt: table TAB query), on the database the COBOL side ran on (equivalence_db2)
    db2 = bool(case.get("db2"))
    # #4507: the task's statements logged as Db2 answered them (EquivalenceDb2Config), the reset and dumps not
    db2_reset = ('            db2Reset();\n            System.setProperty("gitgalaxy.db2.sqllog", '
                 'out.resolve(sc.get("name").asText() + ".sqlout").toString());') if db2 else ""  # fmt: skip
    db2_dump = ('            System.clearProperty("gitgalaxy.db2.sqllog");\n'
                '            db2Dump(sc.get("name").asText());') if db2 else ""  # fmt: skip
    db2_methods = DB2_JAVA if db2 else ""
    # a Db2 case: the task's SQL is one Db2 unit of work (one connection, as the task's Db2 thread under CICS):
    # committed when the task ends, rolled back with its files by SYNCPOINT ROLLBACK or an abend
    db2_begin = ("new org.springframework.transaction.support.TransactionTemplate(new org.springframework.jdbc."
                 "datasource.DataSourceTransactionManager(db2Jdbc.getJdbcTemplate().getDataSource()))"
                 ".executeWithoutResult(db2Status -> {\n            ") if db2 else ""  # fmt: skip
    db2_rollback = "db2Status.setRollbackOnly(); " if db2 else ""
    # #4270 (CBSA CREACC): SYNCPOINT ROLLBACK ends the task's Db2 unit of work there and then -- its changes undone on
    # the task's connection -- and the task's later SQL is a new unit of work, committed when the task ends, as the
    # COBOL side's Db2 does it (an abend still backs out only what came after). Marking the whole transaction
    # rollback-only lost the SQL a caller ran after a LINKed program's rollback (INQACCCU -> CREACC's INSERTs).
    db2_rollback_now = ("try { org.springframework.jdbc.datasource.DataSourceUtils.getConnection(db2Jdbc.getJdbcTemplate()"
                        ".getDataSource()).rollback(); } catch (java.sql.SQLException e) { throw new "
                        "IllegalStateException(e); } ") if db2 else ""  # fmt: skip
    abend_catch = (" catch (CicsAbendException e) {\n                    status.setRollbackOnly();\n"
                   f"                    {db2_rollback}task.abend(e.getAbcode());\n                }}")  # fmt: skip
    abend_catch = abend_catch if has_abend else ""
    db2_end = "\n            });" if db2 else ""
    recv = [f'            if (r.has("{m}")) received.put("{m}", {pkg}.dto.screen.{cls}.fromValues('
            f'json.convertValue(r.get("{m}"), new TypeReference<Map<String, String>>() {{ }})));'
            for m, cls in screens.items()]  # fmt: skip
    facade_java = FACADE_JAVA.replace("__PKG__", pkg)  # #4695: the page a facade's bytes answer is read in
    return f"""package {pkg};

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import {pkg}.cics.CicsTask;
{screen_import}{abend_import}import java.io.IOException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.BiFunction;
import java.util.function.Consumer;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.data.jpa.repository.JpaRepository;

/** #3754: the CICS equivalence run of {case["program"]} ({case["name"]}) -- generated by tests/tools/equivalence_cics.py. */
@SpringBootTest(properties = {{{ej.SPRING_TEST_PROPERTIES}, "gitgalaxy.clock={ej._clock(case)}"}})
@DirtiesContext  // --one-jvm: the facade run is this class again in the session JVM, on a context of its own
class EquivalenceRunTest {{

    static final Charset TEXT = {common.java_charset(common.data_encoding(case))};
    final Path in = Path.of(System.getProperty("equivalence.in"));
    final Path out = Path.of(System.getProperty("equivalence.out"));
    final ObjectMapper json = new ObjectMapper().findAndRegisterModules();
    // #4449: java-facade -- each task entered through the program's deployed entry point (FacadeRegion)
    final boolean facades = Boolean.getBoolean("equivalence.facades");
    boolean calleeLeak;  // #11612: a LINKed program left its TRUNC / NUMPROC behind (callee_run)

    @Autowired {pkg}.service.{svc} {var};
{"".join(f"    @Autowired {pkg}.service.{ej._service_class(p)} {_svc_var(p)};{chr(10)}" for p in extras)}
{chr(10).join(fields)}

    @Autowired org.springframework.transaction.PlatformTransactionManager transactions;

    /** #5089 (register Q3): the task's file unit of work. IBM: SYNCPOINT ROLLBACK ends it and the task's next
     *  recoverable change starts a new one, committed when the task ends -- restart() backs the file changes out
     *  and begins that next one. An abend or a refusal marks the CURRENT one rollback-only. */
    static final class Uow {{
        private final org.springframework.transaction.PlatformTransactionManager tm;
        private org.springframework.transaction.TransactionStatus st;

        // #6839: the variable-length files' record lengths, backed out with the records (the stub's <file>.len.uow)
        private Map<String, Map<String, Integer>> lengths = lengthsNow();

        Uow(org.springframework.transaction.PlatformTransactionManager tm) {{
            this.tm = tm;
            this.st = tm.getTransaction(new org.springframework.transaction.support.DefaultTransactionDefinition());
        }}

        private static Map<String, Map<String, Integer>> lengthsNow() {{
            Map<String, Map<String, Integer>> m = new java.util.HashMap<>();
            CicsTask.RECORD_LENGTHS.forEach((k, v) -> m.put(k, new java.util.HashMap<>(v)));
            return m;
        }}

        private void lengthsBack() {{
            lengths.forEach((k, v) -> {{
                Map<String, Integer> now = CicsTask.RECORD_LENGTHS.get(k);
                if (now != null) {{
                    now.clear();
                    now.putAll(v);
                }}
            }});
        }}

        void setRollbackOnly() {{
            st.setRollbackOnly();
        }}

        void restart() {{
            tm.rollback(st);
            lengthsBack();
            st = tm.getTransaction(new org.springframework.transaction.support.DefaultTransactionDefinition());
        }}

        void end() {{
            if (st.isRollbackOnly()) {{
                tm.rollback(st);
                lengthsBack();
            }} else {{
                tm.commit(st);
            }}
        }}

        void abort() {{
            if (!st.isCompleted()) {{
                tm.rollback(st);
                lengthsBack();
            }}
        }}
    }}

    private void fileUnit(java.util.function.Consumer<Uow> body) {{
        Uow unit = new Uow(transactions);
        try {{
            body.accept(unit);
        }} catch (RuntimeException | Error e) {{
            unit.abort();
            throw e;
        }}
        unit.end();
    }}

    /** #4173: a LINK to a program the case does not run ends the task there, as the COBOL side's stub does
     *  (NOPROGRAM) -- only a derived SQL-fault task reaches one; it is judged up to that LINK. */
    static final class NotRun extends RuntimeException {{
        NotRun(String program) {{
            super("the case does not run " + program);
        }}
    }}

    /** #4892: the task's queue manager (cobolrt.cics.DetMq, the stub's ggmq.c), from the scenario's mq.cfg. */
    static void mqAttach(CicsTask task, Path cfg) {{
        try {{
            Class.forName("{pkg}.cobolrt.cics.DetMq").getMethod("attach", CicsTask.class, Path.class).invoke(null, task, cfg);
        }} catch (ReflectiveOperationException e) {{
            throw new IllegalStateException("a queue manager for a port with no cobolrt.mq", e);
        }}
    }}

{tod_helper}    /** #5278: a new task on the stated databases (cobolrt.dli.DetDli, the stub's ggdli.c): nothing scheduled, nothing read yet. */
    static void dliReset(Path dir, JsonNode plan, Path log) {{
        System.setProperty("gitgalaxy.dli.dir", dir.toString());
        System.clearProperty("gitgalaxy.faults.plan");  // #5233: this task's planned statuses (DetDli reads `# DLI F NTH ST` lines)
        System.clearProperty("gitgalaxy.faults.log");
        if (plan != null && plan.size() > 0) {{
            try {{
                Path file = log.resolveSibling(log.getFileName() + ".dliplan");
                List<String> lines = new ArrayList<>();
                plan.forEach(x -> lines.add("# DLI " + x.asText()));
                Files.write(file, lines);
                System.setProperty("gitgalaxy.faults.plan", file.toString());
                System.setProperty("gitgalaxy.faults.log", log.toString());
            }} catch (java.io.IOException e) {{
                throw new java.io.UncheckedIOException(e);
            }}
        }}
        try {{
            Class.forName("{pkg}.cobolrt.dli.DetDli").getMethod("reset").invoke(null);
        }} catch (ReflectiveOperationException e) {{
            throw new IllegalStateException("a DL/I runtime for a port with no cobolrt.dli", e);
        }}
    }}

    /** #5278: each database as the port leaves it (DetDli.leave), by DBD name, in hex -- the stub's exit dump. */
    static Map<String, String> dliLeft(Path to, JsonNode dbs) {{
        Map<String, String> left = new LinkedHashMap<>();
        try {{
            Files.createDirectories(to);
            System.setProperty("gitgalaxy.dli.out", to.toString());
            Class.forName("{pkg}.cobolrt.dli.DetDli").getMethod("leave").invoke(null);
            for (JsonNode n : dbs) {{
                Path f = to.resolve(n.asText() + ".out");
                if (Files.exists(f)) {{
                    left.put(n.asText(), java.util.HexFormat.of().withUpperCase().formatHex(Files.readAllBytes(f)));
                }}
            }}
        }} catch (ReflectiveOperationException | java.io.IOException e) {{
            throw new IllegalStateException(e);
        }}
        return left;
    }}

    /** #11193: the PSB name of each SCHD, in order, as DetDli.leave wrote it (hex, the stub's psb.sched). */
    static List<String> dliPsbs(Path dir) {{
        Path f = dir.resolve("psb.sched");
        try {{
            return Files.exists(f) ? Files.readAllLines(f) : List.of();
        }} catch (java.io.IOException e) {{
            throw new java.io.UncheckedIOException(e);
        }}
    }}

    /** #4892: the queues the task left (null: it had no queue manager), its normal end committing it. */
    static Object mqEnd(CicsTask task) {{
        try {{
            return Class.forName("{pkg}.cobolrt.cics.DetMq").getMethod("end", CicsTask.class).invoke(null, task);
        }} catch (ClassNotFoundException e) {{
            return null;
        }} catch (ReflectiveOperationException e) {{
            throw new IllegalStateException(e);
        }}
    }}

    /** #4173: the task's SQL fault plan, to every SQL fault hook on the classpath (its statements' executions
     *  counted afresh): the det runtime's DetSql and, #10482, the forge's repository.db2.Db2Faults a model port calls
     *  (a model port LINKing a det port has both). False when a fault is planned and the port has neither (the task
     *  is then not run). */
    static boolean sqlFaultPlan(List<String> plan, Path log) {{
        boolean hooked = false;
        for (String hook : List.of("{pkg}.cobolrt.sql.DetSql", "{pkg}.repository.db2.Db2Faults")) {{
            try {{
                Class.forName(hook).getMethod("withFaults", List.class, Path.class).invoke(null, plan, log);
                hooked = true;
            }} catch (ClassNotFoundException e) {{
                // not this port's hook
            }} catch (ReflectiveOperationException e) {{
                throw new IllegalStateException(e);
            }}
        }}
        return hooked || plan.isEmpty();
    }}

    static final java.lang.reflect.Method COV_MARK_SCENARIO = resolveCovMark();
    private static java.lang.reflect.Method resolveCovMark() {{
        try {{
            return Class.forName("EquivalenceLineCov").getMethod("markScenario", String.class);
        }} catch (Throwable ignored) {{
            return null;
        }}
    }}

    private static boolean scenarioDiffersFromBaseline(Path out, Path baselineOut, String scName, boolean facades) throws IOException {{
        String[] exts = facades
                ? new String[] {{".json", ".sysout", ".faults", ".x6", ".hole", ".entries.json", ".refused"}}
                : new String[] {{".json", ".sysout", ".faults", ".x6", ".hole"}};
        for (String ext : exts) {{
            Path a = out.resolve(scName + ext);
            Path b = baselineOut.resolve(scName + ext);
            boolean ea = Files.exists(a), eb = Files.exists(b);
            if (ea != eb) return true;
            if (ea && !java.util.Arrays.equals(Files.readAllBytes(a), Files.readAllBytes(b))) return true;
        }}
        String prefix = scName + ".";
        try (var stream = Files.list(out)) {{
            for (Path a : stream.toList()) {{
                String fn = a.getFileName().toString();
                if (!fn.startsWith(prefix) || !fn.endsWith(".out")) continue;
                Path b = baselineOut.resolve(fn);
                if (!Files.exists(b) || !java.util.Arrays.equals(Files.readAllBytes(a), Files.readAllBytes(b))) {{
                    return true;
                }}
            }}
        }}
        return false;
    }}

    @Test
    void run() throws IOException {{
        String onlyProp = System.getProperty("equivalence.scenarios.only", "");
        java.util.Set<String> onlySet = onlyProp.isEmpty() ? null : new java.util.HashSet<>(java.util.Arrays.asList(onlyProp.split(",")));
        String orderProp = System.getProperty("equivalence.scenarios.order", "");
        String baseOutProp = System.getProperty("equivalence.baseline.out", "");
        Path baselineOut = baseOutProp.isEmpty() ? null : Path.of(baseOutProp);
        List<JsonNode> scList = new ArrayList<>();
        for (JsonNode sc : json.readTree(in.resolve("scenarios.json").toFile())) {{
            if (onlySet == null || onlySet.contains(sc.get("name").asText())) {{
                scList.add(sc);
            }}
        }}
        if (!orderProp.isEmpty() && scList.size() > 1) {{
            Map<String, Integer> rank = new java.util.HashMap<>();
            String[] ord = orderProp.split(",");
            for (int i = 0; i < ord.length; i++) rank.put(ord[i], i);
            scList.sort(java.util.Comparator.comparingInt(n -> rank.getOrDefault(n.get("name").asText(), Integer.MAX_VALUE)));
        }}
        for (JsonNode sc : scList) {{
            String scName = sc.get("name").asText();
            if (COV_MARK_SCENARIO != null) {{
                try {{ COV_MARK_SCENARIO.invoke(null, scName); }} catch (Throwable ignored) {{}}
            }}
            // the fired-fault log is appended to: a --reuse copy of the baseline's out dir would log every fault twice
            Files.deleteIfExists(out.resolve(sc.get("name").asText() + ".faults"));
            // each task starts from the files as loaded, and what it leaves is compared (file updates)
{chr(10).join(loads)}
{db2_reset}
            Object commarea = {commarea_java};
            if (sc.hasNonNull("commarea_hex")) {{  // #5859: an untyped COMMAREA (HLASM): the caller's bytes, EIBCALEN their count
                commarea = java.util.HexFormat.of().parseHex(sc.get("commarea_hex").asText());
            }}
            if (sc.path("link_bytes").asBoolean(false) && sc.hasNonNull("area")) {{  // #6166: the LINK caller's raw byte[] COMMAREA, no DTO
                commarea = java.util.HexFormat.of().parseHex(sc.get("area").asText());
            }}
            // #4270 (X23): a stated COMMAREA length (EIBCALEN) shorter than the record: the area is that long
            Integer calen = sc.path("commarea_length").isInt() ? Integer.valueOf(sc.get("commarea_length").asInt())
                    : sc.path("untyped_length").isInt() ? Integer.valueOf(sc.get("untyped_length").asInt()) : null;
            Map<String, Object> received = new LinkedHashMap<>();
            JsonNode r = sc.get("receive");
{chr(10).join(recv)}
            // #4635: what the port DISPLAYs (the generated Sysout appends to this task's own file), compared to the stub's
            Path sysout = out.resolve(sc.get("name").asText() + ".sysout");
            Files.deleteIfExists(sysout);
            System.setProperty("gitgalaxy.sysout", sysout.toString());
{tod_stmt}            CicsTask task = new CicsTask(sc.path("transid").asText("{case["transid"]}"), sc.path("no_aid").asBoolean(false) ? null : sc.get("aid").asText(), commarea, calen, received)
                    .withClock(java.time.LocalDateTime.parse(sc.path("clock").asText("{ej._clock(case)}")))  // EIBTIME / ASKTIME: the scenario's clock, else the case's
                    .withRegion({region_java})  // ASSIGN APPLID / SYSID
                    .withRegionFiles(new java.util.HashSet<>(java.util.List.of({region_files_java})))  // #7487: the files the region defines
                    .withProgram("{case["program"]}")  // the task's first program (a LINK's INVOKINGPROG)
                    {caller_commarea(case)}
                    .withCounters(counters(sc))  // GET COUNTER: the region's named counters
                    .withTaskNumber(sc.get("taskn").asLong())  // EIBTASKN: the task's number, as the stub's $GGCICS_TASKN
                    // #4270: ASSIGN STARTCODE and an unformatted RECEIVE's input, as the stub's ($GGCICS_STARTCODE, terminal.in)
                    .withStartcode(sc.get("startcode").isNull() ? null : sc.get("startcode").asText())
                    .withTerminalInput(sc.get("terminal").isNull() ? null : sc.get("terminal").asText())
                    // #4270: the task's terminal and origin data, as the stub's ($GGCICS_FACILITY, _UCTRANST, _ORIGIN)
                    .withTermidIfStated(sc.get("termid").isNull() ? null : sc.get("termid").asText())  // #5126: unstated is refused, as the stub
                    .withUctranst(sc.get("uctranst").isNull() ? null : sc.get("uctranst").asText())
                    .withEndOfChain("LUTYPE2".equals(sc.path("device").asText()))  // #7434: TYPETERM DEVICE(LUTYPE2), as $GGCICS_LU2
                    .withTempStorage(tempStorage(sc))  // #4270: the TS queues the task starts with, as the stub's
                    // RECOVERY(NONE) files: their changes made outside the unit of work, so they survive a backout
                    .withNonRecoverable(java.util.Set.of({", ".join(f'"{x}"' for x in non_recoverable_files(case, files))}),
                            change -> {{
                                org.springframework.transaction.support.TransactionTemplate t =
                                        new org.springframework.transaction.support.TransactionTemplate(transactions);
                                t.setPropagationBehavior(org.springframework.transaction.TransactionDefinition.PROPAGATION_REQUIRES_NEW);
                                t.executeWithoutResult(s -> change.run());
                            }});
            if (sc.path("termid").isTextual() && sc.get("termid").asText().isEmpty()) task.withTermid(null);  // #6072: "" states a task with no terminal
            if (sc.hasNonNull("start_data")) {{  // #4892: the data the task was started with, as the stub's retrieve_NNN.bin
                List<CicsTask.StartData> started = new ArrayList<>();
                sc.get("start_data").forEach(x -> {{  // text: FROM alone; object: #7475 FROM and/or RTRANSID / RTERMID / QUEUE
                    if (x.isTextual()) {{
                        started.add(new CicsTask.StartData(java.util.HexFormat.of().parseHex(x.asText()), null, null, null));
                    }} else {{
                        started.add(new CicsTask.StartData(
                                x.hasNonNull("from") ? java.util.HexFormat.of().parseHex(x.get("from").asText()) : null,
                                x.hasNonNull("rtransid") ? x.get("rtransid").asText() : null,
                                x.hasNonNull("rtermid") ? x.get("rtermid").asText() : null,
                                x.hasNonNull("queue") ? x.get("queue").asText() : null));
                    }}
                }});
                task.withStartData(started);
            }}
            if (sc.hasNonNull("mq")) {{  // #4892 (W): the queue manager its MQI calls reach, as the stub's mq.cfg
                mqAttach(task, in.resolve(sc.get("mq").asText()));
            }}
            if (sc.hasNonNull("dli")) {{  // #5278 (I5): the databases EXEC DLI reaches, afresh for each task
                dliReset(in.resolve(sc.get("dli").get("dir").asText()), sc.path("dli_faults"),
                        out.resolve(sc.get("name").asText() + ".faults"));
            }}
            if (sc.hasNonNull("urimaps")) {{  // #4270 zECS (X32): INQUIRE URIMAP's installed definitions, as the stub's
                java.util.List<String[]> defs = new java.util.ArrayList<>();
                sc.get("urimaps").forEach(u -> defs.add(new String[] {{u.get(0).asText(), u.get(1).asText(),
                        u.get(2).asText()}}));
                task.withUrimaps(defs);
            }}
            if (sc.hasNonNull("doctemplates")) {{  // #4769 zECS (X33): DOCUMENT CREATE TEMPLATE's installed definitions
                java.util.Map<String, String> templates = new java.util.LinkedHashMap<>();
                sc.get("doctemplates").fields().forEachRemaining(e -> templates.put(e.getKey(), e.getValue().asText()));
                task.withDoctemplates(templates);
            }}
            if (sc.hasNonNull("http_request")) {{  // #4767 zECS (X37): the request the task serves
                JsonNode q = sc.get("http_request");
                java.util.List<String[]> headers = new java.util.ArrayList<>();
                for (JsonNode h : q.get("headers")) {{
                    headers.add(new String[] {{h.get(0).asText(), h.get(1).asText()}});
                }}
                task.withHttpRequest(new CicsTask.HttpRequest(q.get("scheme").asText(), q.get("host").asText(),
                        q.get("port").asInt(), q.get("method").asText(), q.get("version").asText(),
                        q.get("path").asText(), q.get("query").asText(), headers,
                        q.hasNonNull("mediatype") ? q.get("mediatype").asText() : null,
                        q.hasNonNull("body") ? q.get("body").asText() : null));
            }}
            if (sc.hasNonNull("tcpip")) {{  // #4972 (X38): the connection the task was started on
                JsonNode q = sc.get("tcpip");
                task.withTcpip(new CicsTask.Tcpip(q.get("client_addr").asText(),
                        q.hasNonNull("client_name") ? q.get("client_name").asText() : null, q.get("server_addr").asText(),
                        q.hasNonNull("server_name") ? q.get("server_name").asText() : null, q.get("port").asInt(),
                        q.get("ssl_type").asText()));
            }}
            if (sc.hasNonNull("http_peers")) {{  // #4767 zECS (X35): the HTTP servers the task can reach
                java.util.List<CicsTask.HttpPeer> peers = new java.util.ArrayList<>();
                for (JsonNode p : sc.get("http_peers")) {{
                    java.util.List<CicsTask.HttpExchange> xs = new java.util.ArrayList<>();
                    for (JsonNode x : p.get("exchanges")) {{
                        xs.add(new CicsTask.HttpExchange(x.get("method").asText(), x.get("path").asText(),
                                x.get("query").asText(), x.get("status").asInt(), x.get("statustext").asText(),
                                x.get("mediatype").asText(), x.get("body").asText()));
                    }}
                    peers.add(new CicsTask.HttpPeer(p.get("scheme").asText(), p.get("host").asText(), p.get("port").asInt(),
                            p.hasNonNull("urimap") ? p.get("urimap").asText() : null,
                            p.hasNonNull("path") ? p.get("path").asText() : null, xs));
                }}
                task.withHttpPeers(peers);
            }}
            if (calen != null) {{
                task.withExactCommarea();
            }}
            if (sc.hasNonNull("userid")) task.withUserid(sc.get("userid").asText());  // #5126 (X19): ASSIGN USERID
            if (sc.hasNonNull("twasize")) task.withTwaSize(sc.get("twasize").asInt());  // #5079 (X59): ADDRESS TWA
            if (sc.hasNonNull("wrkarea")) task.withCwa(new byte[sc.get("wrkarea").asInt()]);  // ADDRESS CWA
            if (sc.hasNonNull("userarealen")) task.withTctua(new byte[sc.get("userarealen").asInt()]);  // ADDRESS TCTUA
            if (sc.hasNonNull("screen")) task.withScreen(sc.get("screen").get(0).asInt(), sc.get("screen").get(1).asInt());
            if (sc.hasNonNull("origin")) {{  // #4270 (X29): INQUIRE ASSOCIATION -- the origin data the case states
                JsonNode o = sc.get("origin");
                task.withOrigin(o.get("applid").asText(), o.get("userid").asText(), o.get("facilname").asText(),
                        o.get("networkid").asText(), o.get("faciltype").asText());
            }}
            // #4765: a LINKed task's COMMAREA bytes too, by reference (a caller's LINK passes both): a port that takes
            // them (task.linkArea()) leaves its result there, every occurrence of a table included
            byte[] area = sc.hasNonNull("area") ? java.util.HexFormat.of().parseHex(sc.get("area").asText()) : null;
            if (area != null) {{
                task.withLinkArea(area);
            }}
            if (sc.hasNonNull("channel")) {{  // #4270 (X24): the channel the task starts with, its current channel
                CicsTask.Channel channel = new CicsTask.Channel(sc.get("channel").get("name").asText());
                for (JsonNode k : sc.get("channel").get("containers")) {{
                    channel.with(k.get("name").asText(), java.util.HexFormat.of().parseHex(k.get("hex").asText()),
                            k.get("bit").asBoolean());
                }}
                task.withChannel(channel);
            }}
            FacadeRegion region = new FacadeRegion(task, commarea, "{case["program"]}", {"true" if case.get("linked") else "false"});
            region.linkEntry = sc.path("link_entry").asBoolean(false);
{program_id}            // #7954: a typed LINK given no area (dto_entry) enters the same byte overload with a null area, so
            // lastLinkBytes() must answer null (the one-argument handleLink never reaches it)
            region.rawArea = sc.path("link_bytes").asBoolean(false) || sc.path("dto_entry").asBoolean(false);
            region.plainEntry = sc.path("plain_entry").asBoolean(false);
{csd_java}
            if (sc.hasNonNull("undefined_files")) {{  // #7954 (X10): files this scenario's region does not install
                java.util.Set<String> installed = new java.util.HashSet<>(java.util.List.of({region_files_java}));
                sc.get("undefined_files").forEach(u -> installed.remove(u.asText()));
                task.withRegionFiles(installed);
            }}
            List<String> faults = new ArrayList<>();  // #4023 follow-up: the scenario's injected conditions
            sc.path("faults").forEach(f -> faults.add(f.asText()));
            if (!faults.isEmpty()) {{
                task.withFaults(faults, out.resolve(sc.get("name").asText() + ".faults"));
            }}
            List<String> sqlFaults = new ArrayList<>();  // #4173: the scenario's SQL faults (every task starts afresh)
            sc.path("sql_faults").forEach(f -> sqlFaults.add(f.asText()));
            if (!sc.path("sql_unjudged").asText("").isEmpty()) {{  // a faulted statement's program has no seam
                Files.writeString(out.resolve(sc.get("name").asText() + ".hole"), sc.get("sql_unjudged").asText());
                continue;  // not judged: recorded, never run unfaulted
            }}
            if (!sqlFaultPlan(sqlFaults, out.resolve(sc.get("name").asText() + ".faults"))) {{
                Files.writeString(out.resolve(sc.get("name").asText() + ".hole"),
                        "this port has no SQL fault hook (cobolrt.sql.DetSql, repository.db2.Db2Faults)");
                continue;  // not judged: recorded, never run unfaulted
            }}
            // one unit of work: a SYNCPOINT ROLLBACK, or an abend that ends the task, backs its changes out
{prof_before}            {db2_begin}fileUnit(status -> {{
                task.onRollback(() -> {{ status.restart(); {db2_rollback_now}}});
                try {{
                    if (facades) {{
                        try (CicsTask.Joined joined = CicsTask.join(region)) {{
                            region.start({var});
                        }}
                    }} else {{
                        {var}.runTask(task);
                    }}
                }} catch (NotRun e) {{
                    // #4173: the LINKed program is not run here; the task's events end at its LINK
                }}{abend_catch} catch (FacadeRefused e) {{
                    region.refused = e.getMessage();  // #4449: the facade did not run the scenario's task as deployed
                    status.setRollbackOnly();  // what it threw would end the unit of work
                    {db2_rollback}
                }} catch (RuntimeException e) {{
                    // #4173: a derived SQL-fault task that reaches a det port's named hole (an untranslated
                    // statement) is not judged -- recorded, never passed; any other failure stays a failure.
                    // #4607 x X6: a WRITEQ whose LENGTH is over 32767 (DetCics.PastFrom) ends the task there,
                    // as the stub stops it: judged up to it (equivalence_cics.x6_judged)
                    boolean x6 = "PastFrom".equals(e.getClass().getSimpleName())
                            || "PerformDepthExceeded".equals(e.getClass().getSimpleName());
                    if (!x6 && (!sc.path("derived").asBoolean() || !"Hole".equals(e.getClass().getSimpleName()))) {{
                        throw e;
                    }}
                    try {{
                        Files.writeString(out.resolve(sc.get("name").asText() + (x6 ? ".x6" : ".hole")),
                                String.valueOf(e.getMessage()));
                    }} catch (IOException io) {{
                        throw new java.io.UncheckedIOException(io);
                    }}
                    status.setRollbackOnly();
                    {db2_rollback}
                }}
            }});{db2_end}
{prof_after}{chr(10).join(dumps)}
{db2_dump}
            List<Map<String, Object>> events = new ArrayList<>();
            for (Map<String, Object> e : task.events()) {{
                Map<String, Object> copy = new LinkedHashMap<>(e);
                if (sc.path("raw_commarea").asBoolean() && "RETURN".equals(e.get("event")) && e.get("commarea") != null
                        && task.returnedBytes() != null) {{  // #6072: the bytes the RETURN passed, a DTO holds a long
                    copy.put("area", java.util.Base64.getEncoder().encodeToString(task.returnedBytes()));
                }}
{screen_copy}                events.add(copy);
            }}
            if (task.waitedMillis() > 0) {{  // #9630 (X4, X18): the root task's total DELAY time, as the stub's DELAYED event
                Map<String, Object> waitedEvent = new LinkedHashMap<>();
                waitedEvent.put("event", "DELAYED");
                waitedEvent.put("millis", task.waitedMillis());
                events.add(waitedEvent);
            }}
            if (task.uctranstLeft() != null) {{  // #9630 (X26): the terminal's UCTRANST after a SET, as the stub's event
                Map<String, Object> uctranstEvent = new LinkedHashMap<>();
                uctranstEvent.put("event", "UCTRANST-LEFT");
                uctranstEvent.put("uctranst", task.uctranstLeft());
                events.add(uctranstEvent);
            }}
            if (task.currentChannel() != null) {{  // #4270 (X24): the containers left on the task's current channel
                Map<String, Object> left = new LinkedHashMap<>();
                left.put("event", "CONTAINERS");
                left.put("channel", task.currentChannel().name());
                Map<String, String> data = new LinkedHashMap<>();
                task.currentChannel().containers().forEach((k, v) -> data.put(k, java.util.HexFormat.of().withUpperCase().formatHex(v)));
                left.put("containers", data);
                events.add(left);
            }}
            Object mqLeft = sc.hasNonNull("mq") ? mqEnd(task) : null;
            if (mqLeft != null) {{  // #4892: the queues the task left, as the stub's mq.out
                Map<String, Object> left = new LinkedHashMap<>();
                left.put("event", "MQ-QUEUES");
                left.put("queues", mqLeft);
                events.add(left);
            }}
            if (sc.hasNonNull("dli")) {{  // #5278: the databases the task left, by DBD, as the stub's exit dump
                Map<String, Object> left = new LinkedHashMap<>();
                left.put("event", "DLI-DBS");
                Path dli = out.resolve(sc.get("name").asText() + ".dli");
                left.put("dbs", dliLeft(dli, sc.get("dli").get("dbs")));
                left.put("psbs", dliPsbs(dli));
                events.add(left);
            }}
            if (commarea != null) {{  // a LINKed program's result: the COMMAREA it leaves (equivalence_cics.linked_result)
                Map<String, Object> left = new LinkedHashMap<>();
                left.put("event", "COMMAREA");
                left.put("commarea", commarea);
                if (area != null && task.linkAreaTaken()) {{  // #4765: what the port left in the bytes it took
                    left.put("area", java.util.Base64.getEncoder().encodeToString(area));
                }} else if (sc.path("entry_only").asBoolean(false) && commarea instanceof byte[] entered) {{
                    // #7954 (X10 slice 13): the byte[] entry keeps no caBack, so the area the task left is DFHCOMMAREA's own
                    // storage (record + the `beyond` tail), read back as the COBOL side's commarea.out is, EIBCALEN long
                    left.put("area", java.util.Base64.getEncoder().encodeToString(
                            endStorage({var}, calen != null ? calen : entered.length)));
                }}
                events.add(left);
            }}
{prof_event}            json.writeValue(out.resolve(sc.get("name").asText() + ".json").toFile(), events);
            if (facades) {{  // #4449: the entry points the task ran by, and a facade's refusal
                json.writeValue(out.resolve(sc.get("name").asText() + ".entries.json").toFile(), region.entries);
                if (region.refused != null) {{
                    Files.writeString(out.resolve(sc.get("name").asText() + ".refused"), region.refused);
                }}
            }}
            if (baselineOut != null && scenarioDiffersFromBaseline(out, baselineOut, scName, facades)) {{
                Files.writeString(out.resolve("_stopped_at"), scName);
                break;
            }}
        }}
        if (COV_MARK_SCENARIO != null) {{
            try {{ COV_MARK_SCENARIO.invoke(null, (Object) null); }} catch (Throwable ignored) {{}}
        }}
    }}

{db2_methods}
{facade_java}
    /** #7954 (X10 slice 13): DFHCOMMAREA's end storage of a port entered by its byte[] COMMAREA entry -- the record's bytes
     *  and the Storage.beyond tail, `len` (EIBCALEN) bytes of them. Read by reflection: the generated port keeps no caBack
     *  on that entry, and the proof must not need a generator change to see what a mutant of the entry copy does. */
    static byte[] endStorage(Object program, int len) {{
        try {{
        for (Class<?> c = program.getClass(); c != null; c = c.getSuperclass()) {{  // (a proxy's superclass is the port)
            for (java.lang.reflect.Field f : c.getDeclaredFields()) {{
                if (!f.getName().startsWith("s_DFHCOMMAREA")) continue;
                f.setAccessible(true);
                Object st = f.get(program);
                byte[] bytes = (byte[]) st.getClass().getField("bytes").get(st);
                byte[] beyond = (byte[]) st.getClass().getField("beyond").get(st);
                byte[] all = new byte[bytes.length + (beyond == null ? 0 : beyond.length)];
                System.arraycopy(bytes, 0, all, 0, bytes.length);
                if (beyond != null) System.arraycopy(beyond, 0, all, bytes.length, beyond.length);
                return java.util.Arrays.copyOf(all, len);
            }}
        }}
        }} catch (ReflectiveOperationException e) {{
            throw new IllegalStateException(e);
        }}
        throw new IllegalStateException(program.getClass().getName() + " has no s_DFHCOMMAREA storage to read back");
    }}

    /** #4270: the scenario's TS queues, each item's text in the region's code page (DetCics.region). */
    static CicsTask.TempStorage tempStorage(JsonNode sc) {{
        CicsTask.TempStorage ts = new CicsTask.TempStorage();
        Charset region = Charset.forName(System.getProperty("gitgalaxy.cics.charset", "{_region_page()}"));
        sc.path("ts").fields().forEachRemaining(q -> {{
            List<byte[]> items = new ArrayList<>();
            q.getValue().forEach(i -> items.add(i.asText().getBytes(region)));
            ts.seed(q.getKey(), items);
        }});
        sc.path("td").fields().forEachRemaining(q -> {{  // #5168 (X61): the TD queues' records
            List<String> records = new ArrayList<>();
            q.getValue().forEach(i -> records.add(i.asText()));
            ts.seedTd(q.getKey(), records);
        }});
        return ts;
    }}

    static java.util.Map<String, Long> counters(JsonNode sc) {{
        java.util.Map<String, Long> out = new java.util.HashMap<>();
        sc.path("counters").fields().forEachRemaining(e -> out.put(e.getKey(), e.getValue().asLong()));
        return out;
    }}

    void dump(String name, List<byte[]> records) throws IOException {{
        try (var o = Files.newOutputStream(out.resolve(name))) {{
            for (byte[] r : records) {{
                o.write(r);
            }}
        }}
    }}

    /** #4213: a dataset's records, as loaded, each `reclen` bytes (an ESDS: in arrival order). */
    List<byte[]> records(JsonNode sc, String dd, int reclen) throws IOException {{
        byte[] data = Files.readAllBytes(input(sc, dd));
        List<byte[]> rows = new ArrayList<>();
        for (int i = 0; i + reclen <= data.length; i += reclen) {{
            rows.add(java.util.Arrays.copyOfRange(data, i, i + reclen));
        }}
        return rows;
    }}

    /** #4622: the dataset as the scenario starts with it: its own file (`DD.scenario.in`) when it states one. */
    Path input(JsonNode sc, String dd) {{
        Path own = in.resolve(dd + "." + sc.get("name").asText() + ".in");
        return Files.exists(own) ? own : in.resolve(dd + ".in");
    }}

    <E> void load(JsonNode sc, String dd, int reclen, BiFunction<byte[], Charset, E> fromRecord, JpaRepository<E, ?> repo)
            throws IOException {{
        byte[] data = Files.readAllBytes(input(sc, dd));
        List<E> rows = new ArrayList<>();
        for (int i = 0; i + reclen <= data.length; i += reclen) {{
            rows.add(fromRecord.apply(java.util.Arrays.copyOfRange(data, i, i + reclen), TEXT));
        }}
        repo.saveAll(rows);
    }}

    /** #6839 (row D): a variable-length file's record lengths as the task starts (in/<DD>[.<scenario>].len, the
     *  stub's own <file>.len), into the registry the det port's Store reads (CicsTask.RECORD_LENGTHS). */
    void lengthsIn(JsonNode sc, String dd, String entity) throws IOException {{
        Path own = in.resolve(dd + "." + sc.get("name").asText() + ".len");
        Path p = Files.exists(own) ? own : in.resolve(dd + ".len");
        Map<String, Integer> m = new java.util.HashMap<>();
        if (Files.exists(p)) {{
            for (String ln : Files.readAllLines(p)) {{
                String[] w = ln.trim().split(" ");
                if (w.length == 2) {{
                    m.put(w[0], Integer.parseInt(w[1]));
                }}
            }}
        }}
        // the same map object every scenario: a Store built for an earlier scenario holds it (CicsTask.recordLengths)
        Map<String, Integer> reg = CicsTask.RECORD_LENGTHS.computeIfAbsent(entity, k -> new java.util.HashMap<>());
        reg.clear();
        reg.putAll(m);
    }}

    /** #6839: the record lengths the task left, "HEXKEY LENGTH" lines in key order. */
    void lengthsOut(String name, String entity) throws IOException {{
        Map<String, Integer> m = CicsTask.RECORD_LENGTHS.getOrDefault(entity, Map.of());
        List<String> lines = new ArrayList<>();
        new java.util.TreeMap<>(m).forEach((k, v) -> lines.add(k + " " + v));
        Files.write(out.resolve(name), lines);
    }}
}}
"""


def sql_seam_programs(case: dict[str, Any], src: Path) -> set[str]:
    """#4173 x #4188: the task's programs whose Java can take an injected SQL fault -- those that reach Db2
    through cobolrt's DetSql (det ports) or, #10482, call the forge's Db2Faults hook (model ports, the porting
    rule). A model port that reaches Db2 its own way without the hook has no seam, even when a det-ported program
    it LINKs to puts DetSql on the classpath."""
    import equivalence_java as ej

    out = set()
    for prog in [case["program"], *[str(p.get("program", "")) for p in case.get("programs") or []]]:
        if not prog:
            continue
        hits = list(src.rglob(f"{ej._service_class(prog)}.java"))
        if any(b"DetSql." in b or b"Db2Faults.at(" in b for b in (h.read_bytes() for h in hits)):
            out.add(prog.upper())
    return out


def no_service_programs(case: dict[str, Any], src: Path) -> list[str]:
    """The case's other programs (`"programs"`) whose service class is not in the project under `src`."""
    import equivalence_java as ej

    return [x["program"].upper() for x in case.get("programs", [])
            if not any(src.rglob(f"{ej._service_class(x['program'])}.java"))]  # fmt: skip


def sql_unjudged(plan: list[str], seams: set[str]) -> str:
    """The reason a scenario's SQL faults cannot be injected on the Java side ("" when they can): every fault
    names its statement's program (`PROGRAM LINE NTH SQLCODE SQLSTATE`), and that program's Java needs the seam."""
    missing = sorted({line.split()[0] for line in plan if line.split() and line.split()[0] not in seams})
    if not missing:
        return ""
    return f"no SQL fault hook in {', '.join(missing)} (its Java neither reaches Db2 through cobolrt.sql.DetSql nor calls repository.db2.Db2Faults.at)"


def run_java_cics(case: dict[str, Any], corpus: Path, work: Path, cobol_work: Path, files: list[dict[str, Any]],
                  port: bool = True, port_dir: Path | None = None,
                  facade: dict[str, Any] | None = None,
                  one_jvm: bool = False,
                  java_files: dict[str, bytes] | None = None,
                  java_db2: dict[str, Any] | None = None, java_ims: dict[str, Any] | None = None) -> dict[str, list[dict[str, Any]]]:  # fmt: skip
    """The generated project runs every scenario as a CicsTask; {scenario: its events}, each
    COMMAREA mapped back to COBOL field names through the DTO's own comments.

    #4449: with `facade` (a dict to fill) the same project runs every scenario once more, the java-facade side: the
    task entered through the program's deployed entry point (handleTransaction, or handleLink for a LINKed program;
    a LINK target the case runs through its handleLink) with the scenario's region joined. `facade` gets `events`
    ({scenario: events}, as above), `entries` ({scenario: [{program, method}]}), `refused` ({scenario: why}) and
    `out` (the run's output directory); or `error` when that run itself fails.
    #4047: `one_jvm` runs the tasks and the facade run in one session JVM (a Db2 case keeps a JVM each)."""
    import json

    import equivalence_java as ej

    project = ej.prepare_project(case, corpus, work, "", port, port_dir)
    src = project / "src/main/java"
    absent = no_service_programs(case, src)
    if absent:  # #5126: the forge writes no service for these (HLASM), so the test would not compile: refuse by name
        raise RuntimeError(f"{', '.join(absent)}: a program the case LINKs to has no generated service and no port "
                           "(run it through its det port, `det_port.py run`)")  # fmt: skip
    svc = ej._service_class(case["program"])
    svc_file = next(src.rglob(f"{svc}.java"))
    ca_cls = commarea_class(case, src, svc_file)
    shape = (
        dto_shape(src, ca_cls, svc_file) if ca_cls else {}
    )  # #4011: the class the service imports, not any of that name
    seams = sql_seam_programs(case, src)  # #4173 x #4188: whose Java can take an injected SQL fault
    test = project / "src/test/java" / ej.PKG_DIR / "EquivalenceRunTest.java"
    test.write_text(
        cics_equivalence_test(
            case,
            src,
            files,
            csd_programs(corpus, case),
            csd_tdqueue_types(corpus, case),
            csd_tdqueue_attrs(corpus, case),
        ),
        encoding="utf-8",
    )
    inputs = work / "in"
    inputs.mkdir(parents=True, exist_ok=True)
    for f in files:
        shutil.copy(cobol_work / "files" / f["base"], inputs / f"{f['base']}.in")
        if f["base"] in (java_files or {}):  # #8888: a job's Java chain, the file as Java's earlier step left it
            (inputs / f"{f['base']}.in").write_bytes(java_files[f["base"]])  # type: ignore[index]
        if variable_file(case, f["base"]):  # #6839: the lengths the task starts with (the case's, as stated)
            (inputs / f"{f['base']}.len").write_bytes(record_lengths(case, corpus, case["datasets"][f["base"]], f))
    for n, f in region_instances(case, files):  # #7965 slice 2: an instance's records (inputs/<base>.<NAME>.in)
        if f["base"] in instance_data(case, files):
            shutil.copy(cobol_work / "files" / f"{f['base']}.{n}", inputs / f"{f['base']}.{n}.in")
            if variable_file(case, f["base"]):  # #7965 slice 5: its own lengths (none stated: the slot's)
                src_len = cobol_work / "files" / f"{f['base']}.{n}.len"
                (inputs / f"{f['base']}.{n}.len").write_bytes(src_len.read_bytes() if src_len.is_file() else b"")
    stage_scenario_inputs(case, corpus, files, inputs)
    ca_fields = commarea_fields(corpus, case)  # as the DTO lists them: an OCCURS group's fields once
    ca_read = commarea_fields(corpus, case, occurrences=True)  # #4765: the whole record, every occurrence
    # #8230: a layout_only COMMAREA has no DTO shape, so its RETURN is read as the bytes it passed (raw_commarea)
    ret_read = ca_read or return_fields(corpus, case, True)  # #7366: what a RETURN's bytes are read by
    scenarios = []
    for sc in case["scenarios"]:
        ca, area = None, None
        if sc.get("commarea") is not None and layout_only(case):
            raise Unsupported(f"scenario {sc['name']}: a layout_only COMMAREA has no DTO to carry a stated COMMAREA "
                              "(the task starts with none: use \"commarea\": null)", ["COMMAREA"])  # fmt: skip
        if sc.get("commarea") is not None:  # the very COMMAREA the COBOL task started with, as the DTO
            enc = common.data_encoding(case)  # #3815
            raw_names = raw_commarea_names(
                sc["commarea"]
            )  # #6072: bytes the DTO cannot hold; the port gets them as `area`
            dto_ca = {k: v for k, v in sc["commarea"].items() if k not in raw_names}
            values = decode_record(commarea_record(ca_read, dto_ca, enc), ca_fields, enc, keep_nulls=True)
            # a value the DTO has no field for would reach the port as nothing at all: the case must name the
            # COMMAREA as the contract DTO's record does
            # #5233: a table's later occurrence (CDEMO-CPVS-AUTH-KEYS(3)) is the DTO's list property, set by the bytes
            tables = {n for n in _leaves(shape).values() if isinstance(n, TableField)}
            tabled = {k for k in sc["commarea"] if re.sub(r"\(\d+\)$", "", k) in tables}
            lost = sorted({k for k in sc["commarea"] if re.sub(r"\(\d+\)$", "", k) not in shape_names(shape)})
            if lost:
                raise Unsupported(f"scenario {sc['name']}: the COMMAREA DTO {ca_cls} has no field for {lost} -- "
                                  f"describe the COMMAREA with the record the DTO is generated from")  # fmt: skip
            every = None
            if (tabled or sc.get("dto_short")) and sc.get(
                "dto_entry"
            ):  # #11415: every occurrence, read from the very record the COBOL gets
                every = decode_record(commarea_record(ca_read, dto_ca, enc), ca_read, enc, keep_nulls=True)
            ca = to_java(values, shape, alphanumeric(ca_fields), every)
            ca = dto_raw_overlay(sc, ca, shape, ca_fields)  # #9630: DTO text the record would have cut
            ca = dto_short_overlay(sc, ca, shape, ca_fields, every)  # #11193: a shorter list than the table
            if (case.get("linked") or tabled or raw_names or link_entry(case, sc)) and not sc.get(
                "dto_entry"
            ):  # #4765: the very bytes the COBOL task was LINKed with (CicsTask.withLinkArea)
                # #5863: a scenario with "dto_entry" gives the port the DTO alone -- the bytes would overwrite every
                # field the typed entry (in_) maps, and hide a defect there; the COBOL side still runs the same record
                area = (commarea_record(ca_read, sc["commarea"], enc) + commarea_tail(sc, ca_fields)).hex().upper()
        # A typed field is named as the symbolic map names its input (ACCTSIDI); a screen view model
        # keys it by the BMS field (ACCTSID), as screenValues() / fromValues() do.
        receive = {
            m: {f.removesuffix("I"): v for f, v in typed.items()} for m, typed in (sc.get("receive") or {}).items()
        }
        scenarios.append({"name": sc["name"], "aid": sc.get("aid", "DFHENTER").removeprefix("DFH"),
                          "commarea": ca, "area": area, **({"raw_commarea": True} if raw_names_of(sc) or layout_only(case) else {}), **({"link_bytes": True} if sc.get("link_bytes") else {}), **({"dto_entry": True} if sc.get("dto_entry") else {}), **({"plain_entry": True} if plain_entry(case, sc) else {}), **({"link_entry": True} if link_entry(case, sc) else {}), **({"no_aid": True} if no_aid(case, sc, corpus) else {}), **({"undefined_files": undefined_files(case, sc, files)} if sc.get("undefined_files") else {}), "receive": receive, "faults": cics_faults.fault_lines(sc), "sql_faults": sc.get("sql_plan", []),
                          "dli_faults": cics_faults.dli_fault_lines(case, sc),
                          "sql_unjudged": sql_unjudged(sc.get("sql_plan", []), seams),
                          "derived": bool(sc.get("derived")), "commarea_length": commarea_length(sc, ca_read),
                          **_java_untyped_commarea(case, sc, ca_read),
                          "channel": _channel_json(case, sc),
                          "counters": _counters(case, sc), "taskn": task_number(case, sc),
                          "startcode": task_facts(case, sc)[0], "terminal": task_facts(case, sc)[1],
                          **terminal_facts(case, sc),
                          **({"transid": scenario_transid(case, sc)} if "transid" in sc else {}),
                          **({"clock": ej._clock({**case, "clock": scenario_clock(case, sc)})} if "clock" in sc else {}),
                          **({"tod": scenario_tod(case, sc)} if scenario_tod(case, sc) else {}),
                          "ts": cics_tempstorage.ts_seed(case, sc), "urimaps": urimaps(case, sc),
                          **({"td": td_seed(case, sc)} if td_seed(case, sc) else {}),
                          "doctemplates": doctemplates(case, sc), "http_peers": cics_web.http_peers(case, sc),
                          "http_request": cics_web.http_request(case, sc), "tcpip": cics_web.tcpip(case, sc),
                          **_java_mq(case, sc, inputs, len(scenarios)), **_java_dli({**case, "ims": java_ims} if java_ims else case, corpus, inputs, sc)})  # fmt: skip
    (inputs / "scenarios.json").write_text(json.dumps(scenarios, indent=1), encoding="utf-8")
    props = ej.data_charset_arg(case)
    if case.get("db2"):  # the seed and the dump queries, and the harness's Db2
        seeded = {**case, "db2": java_db2 or case["db2"]}  # #8888: a job's Java chain, its own rows
        (inputs / "db2reset.sql").write_text(equivalence_db2.reset_script(seeded, corpus), encoding="latin-1")
        (inputs / "db2dumps.txt").write_text("".join(
            f"{t}\t{'|'.join(n)}\t{equivalence_db2.dump_query(t, n)}\n"
            for t, n in ((t, equivalence_db2.columns(t)) for t in case["db2"].get("compare", []))), encoding="latin-1")  # fmt: skip
        props = f"{props} {equivalence_db2.java_props(case)}"
    import equivalence_call

    sessions = equivalence_call.sessions_for(case, project, one_jvm)
    try:
        out = ej.run_maven(project, work, inputs, props=props, session=sessions.get() if sessions else None)
        result = _java_events(case, out, shape, ret_read)
        if facade is not None:  # #4449: the java-facade side, the same project and inputs
            _run_facade(ej, project, work, inputs, props, sessions, case, shape, ret_read, facade)
        return result
    finally:
        if sessions:
            sessions.close()


def caller_commarea(case: dict[str, Any]) -> str:
    """#11664: the Java for a `linked` case's scenario task. It runs the program as the task's first (level 1), but its
    COMMAREA is a LINK caller's storage, so the port writes it back when an abend ends the task too (#4534)."""
    if not case.get("linked"):
        return ""
    return ".withCallerCommarea()  // #11664: a LINKed program's COMMAREA is its caller's"


def plain_entry(case: dict[str, Any], sc: dict[str, Any]) -> bool:
    """#9630: `"plain_entry": true` enters the facade by handleTransaction(transid, request), the overload with no
    byte[] beside the DTO (with "link_entry", handleLink(request), #11193); the default takes the byte-carrying one, so that overload's own run never showed. The request
    object is compared after the task (`caller_object_diff`). Refused by name where it could not carry the scenario's
    COMMAREA: a LINKed program, or bytes (commarea_hex, link_bytes)."""
    if sc.get("plain_entry") is None:
        return False
    name = sc.get("name")
    if sc["plain_entry"] is not True or case.get("linked"):
        raise Unsupported(f'scenario {name}: "plain_entry" is true, on a program entered by handleTransaction',
                          ["COMMAREA"])  # fmt: skip
    for other in ("commarea_hex", "link_bytes"):
        if sc.get(other) is not None:
            raise Unsupported(f'scenario {name}: "plain_entry" with "{other}": that overload takes no bytes',
                              ["COMMAREA"])  # fmt: skip
    return True


def link_entry(case: dict[str, Any], sc: dict[str, Any]) -> bool:
    """#11415: `"link_entry": true` enters a case that is not `linked` by handleLink(request, byte[] area), as a LINK of
    that program would: the typed request and the bytes of the same COMMAREA (with "dto_entry", a null area). Only the facade side differs; the COBOL
    run is the same task, so a run whose RETURN names a TRANSID or a COMMAREA is refused (`link_entry_refusal`).
    #11193: with "plain_entry" as well, the entry is handleLink(request), the overload with no byte[]; the request
    object is then compared after the task too (`caller_object_diff`)."""
    if sc.get("link_entry") is None:
        return False
    name = sc.get("name")
    if sc["link_entry"] is not True or case.get("linked") or not sc.get("commarea"):
        raise Unsupported(f'scenario {name}: "link_entry" is true, on a case that is not "linked" and a scenario with '
                          'a "commarea"', ["COMMAREA"])  # fmt: skip
    for other in ("commarea_hex", "link_bytes"):
        if sc.get(other) is not None:
            raise Unsupported(f'scenario {name}: "link_entry" with "{other}": each is its own entry', ["COMMAREA"])
    return True


def link_entry_refusal(sc: dict[str, Any], cobol_events: list[dict[str, Any]]) -> str | None:
    """#11415: a LINKed program may not name a TRANSID or a COMMAREA on RETURN (IBM raises INVREQ below the highest
    level), and neither side of the harness models that level for this run: such a scenario proves nothing."""
    if sc.get("link_entry") and any(
        e.get("event") == "RETURN" and (e.get("transid") or e.get("commarea") or e.get("area")) for e in cobol_events
    ):
        return '"link_entry": the task RETURNs a TRANSID or COMMAREA, which is INVREQ at a LINKed level'
    return None


def no_aid(case: dict[str, Any], sc: dict[str, Any], corpus: Path) -> bool:
    """#9630: `"no_aid": true` gives the port's task no AID (CicsTask.aid() null), as the region's LINK entry builds it
    (Region.linked). The COBOL side keeps the scenario's AID, so it is allowed only where no program of the case can
    read one: a LINKed or started case, a task with no terminal, no EIBAID / DFHAID / HANDLE AID in any program source."""
    if sc.get("no_aid") is None:
        return False
    name = sc.get("name")
    if sc["no_aid"] is not True or not (case.get("linked") or "start_data" in case) or sc.get("termid") != "":
        raise Unsupported(f'scenario {name}: "no_aid" is true, on a LINKed or started ("start_data") case and a task with "termid": ""', ["EIBAID"])  # fmt: skip
    for source in [case["program_source"], *(p["program_source"] for p in case.get("programs") or [])]:
        text = common.read_program(case, common.program_file(case, corpus, source))[0]
        if re.search(r"\b(EIBAID|DFHAID|HANDLE\s+AID)\b", text, re.IGNORECASE):
            raise Unsupported(f'scenario {name}: "no_aid" on a case whose program reads the AID ({source})', ["EIBAID"])
    return True


def _java_untyped_commarea(case: dict[str, Any], sc: dict[str, Any], ca_fields: list[dict[str, Any]]) -> dict[str, Any]:
    """#5859: an untyped COMMAREA for the Java side: the stated bytes are in the case's data page (what the stub's
    commarea.in holds), the port's are in the region's (CCSID 037), as for a START's data (_java_mq); its length is EIBCALEN."""
    from gitgalaxy.tools.cobol_to_java.det.cics import REGION_PAGE

    raw = untyped_commarea(case, sc, ca_fields)
    if raw is None:
        return {}
    page = raw.decode(common.data_encoding(case)).encode(REGION_PAGE)
    # #7589: the same bytes by reference too (CicsTask.withLinkArea), as a LINK passes them -- in the case's data page, as
    # the stub reads them: a callee with no 01 DFHCOMMAREA reads them through ADDRESS COMMAREA (DetCics.addressNoCommarea);
    # a port that never takes them is not touched
    if sc.get("entry_only"):  # #7954 (X10): no link area, so the byte[] entry's own copy fills DFHCOMMAREA
        return {"commarea_hex": page.hex().upper(), "untyped_length": len(page), "entry_only": True}
    return {"commarea_hex": page.hex().upper(), "untyped_length": len(page), "area": raw.hex().upper()}


def _run_facade(ej: Any, project: Path, work: Path, inputs: Path, props: str, sessions: Any, case: dict[str, Any],
                shape: Any, ret_read: Any, facade: dict[str, Any]) -> None:  # fmt: skip
    """#4449: the facade run into `facade` (`error` when the run itself fails)."""
    try:
        fout = ej.run_maven(project, work / "facade", inputs, props=f"{props} -Dequivalence.facades=true",
                            session=sessions.get() if sessions else None)  # fmt: skip
    except RuntimeError as e:
        facade["error"] = str(e)
        return
    facade["out"] = fout
    facade["events"] = _java_events(case, fout, shape, ret_read)
    facade["entries"], facade["refused"] = {}, {}
    for sc in case["scenarios"]:
        ent, why = fout / f"{sc['name']}.entries.json", fout / f"{sc['name']}.refused"
        facade["entries"][sc["name"]] = json.loads(ent.read_text(encoding="utf-8")) if ent.is_file() else []
        if why.is_file():
            facade["refused"][sc["name"]] = why.read_text(encoding="utf-8")


def _java_dli(case: dict[str, Any], corpus: Path, inputs: Path, sc: dict[str, Any]) -> dict[str, Any]:
    """#5278: a case whose program issues EXEC DLI: the databases' directory (the very files the stub reads) and their names."""
    if not case.get("ims") or not DLI_CALL.search(common.read_program(case, common.program_file(case, corpus))[0]):
        return {}
    where = f"dli-{sc['name']}" if sc.get("ims_seed") else "dli"  # #6072: a scenario's own seed, its own directory
    return {"dli": {"dir": where, "dbs": dli_stage(case, corpus, inputs / where, sc)}}


def _java_start_record(rec: dict[str, Any], enc: str, page: str) -> Any:
    """#7475: one START data record for the Java runner: FROM's hex alone (a plain string, as before) or, when the START
    gave RTRANSID / RTERMID / QUEUE or no FROM, an object of them."""
    frm = None if rec["data"] is None else rec["data"].decode(enc).encode(page).hex().upper()
    named = {k: rec[k] for k in equivalence_mq.START_OPTION_WIDTHS if rec.get(k) is not None}
    if frm is not None and not named:
        return frm
    return ({"from": frm} if frm is not None else {}) | named


def _java_mq(case: dict[str, Any], sc: dict[str, Any], inputs: Path, n: int) -> dict[str, Any]:
    """#4892: the scenario's start data (hex, in the region's page: CicsTask.withRetrieveData, as the stub's
    retrieve_NNN.bin) and its queue manager's mq.cfg (the stub's very file, under the runner's inputs); none: no key."""
    from gitgalaxy.tools.cobol_to_java.det.cics import REGION_PAGE

    enc, out = common.data_encoding(case), {}
    recs = equivalence_mq.start_records(case, sc, enc)
    if recs:
        out["start_data"] = [_java_start_record(r, enc, REGION_PAGE) for r in recs]
    st = equivalence_mq.state(case, sc)
    if st is not None:
        (inputs / f"mq_{n}.cfg").write_text(equivalence_mq.cfg(st, enc), encoding="ascii")
        out["mq"] = f"mq_{n}.cfg"
    return out


class UnreadableCommarea(ValueError):
    """#10580: a COMMAREA the port passed that the harness cannot read: the port's fault, so its scenario fails."""


def java_commarea(value: Any, shape: dict[str, Any], ca_fields: list[dict[str, Any]], enc: str) -> dict[str, Any]:
    """A Java event's COMMAREA by COBOL field names: a DTO's JSON through its shape (from_java) -- or, #4679, a
    byte[] (Jackson writes it base64): the LENGTH bytes a RETURN / XCTL with a LENGTH past the DTO passed
    (DetCics.commareaOut), in the region's code page (CCSID 037). Those are read as the COBOL side's are: in the case's
    data page, by the case's COMMAREA layout (decode_record), so bytes past the layout are not compared on either side --
    and, as the COBOL side's RETURN area is since #4635, `exact`: LOW-VALUES kept apart from spaces.
    #10580: anything else (a string that is not base64, bytes with no form in the data page, a JSON array / number /
    boolean) raises UnreadableCommarea."""
    if isinstance(value, str):
        import base64

        from gitgalaxy.tools.cobol_to_java.det.cics import REGION_PAGE

        try:  # validate: without it characters outside the alphabet are silently dropped
            data = base64.b64decode(value, validate=True).decode(REGION_PAGE).encode(enc)
        except UnicodeError as e:
            raise UnreadableCommarea(f"java commarea bytes have no form in the data page {enc}") from e
        except ValueError as e:  # binascii.Error, or a non-ASCII string
            raise UnreadableCommarea("java commarea is not valid base64") from e
        if not ca_fields:  # nothing to read it by -- refused, never compared as empty (as the COBOL side's)
            raise Unsupported(
                'a COMMAREA passed as bytes, in a case that describes none ("commarea": null)', ["COMMAREA"]
            )
        return decode_record(data, ca_fields, enc, exact=True, unnamed=True)
    if value is not None and not isinstance(value, dict):
        raise UnreadableCommarea(f"java commarea is neither a DTO nor bytes (a JSON {type(value).__name__})")
    tables = frozenset(n for n in _leaves(shape).values() if isinstance(n, TableField))
    return first_occurrences(from_java(value, shape), ca_fields, tables)


def first_occurrences(
    values: dict[str, Any], fields: list[dict[str, Any]], tables: frozenset[str] = frozenset()
) -> dict[str, Any]:
    """#4765: a DTO's values by the layout's names. A generated DTO lists an OCCURS group's fields once ("Fields
    inside an OCCURS group appear once"), at the first occurrence: COMM-ACC-TYPE is COMM-ACC-TYPE(1) of a layout with
    every occurrence. The others it does not carry, so they are absent -- compared, never assumed equal.

    #11193: a list with more entries than the layout's table has no COBOL name for the extra ones, and the comparison
    walks the COBOL names: it raises UnreadableCommarea instead of passing.

    #11415: a null list (`tables`: the names whose property is a List) is every occurrence null, not only the first."""
    first = {f["base"]: f["name"] for f in fields if f.get("subscripts") and all(k == 1 for k in f["subscripts"])}
    out: dict[str, Any] = {}
    for k, v in values.items():
        name = first.get(k, k)
        if isinstance(v, list) and all(not isinstance(x, (dict, list)) for x in v):  # #5233: a table of scalars
            occurs = sum(1 for f in fields if f.get("base") == k and len(f.get("subscripts") or ()) == 1)
            if occurs and len(v) > occurs:
                raise UnreadableCommarea(f"java commarea table {k} has {len(v)} entries, the layout has {occurs}")
            out.update({re.sub(r"\(1\)$", f"({i})", name): x for i, x in enumerate(v, 1)})
        elif v is None and k in tables:
            occurs = sum(1 for f in fields if f.get("base") == k and len(f.get("subscripts") or ()) == 1)
            out.update({re.sub(r"\(1\)$", f"({i})", name): None for i in range(1, occurs + 1)} or {name: None})
        else:
            out[name] = v
    return out


def java_area(area: str, ca_fields: list[dict[str, Any]], enc: str) -> dict[str, Any]:
    """#4765: the COMMAREA a LINKed task left, as its bytes -- the area the runner passed by reference
    (CicsTask.withLinkArea) when the port took it (task.linkArea(): a det port, whose DFHCOMMAREA is those bytes) --
    read by the case's COMMAREA layout, every occurrence of a table, as the COBOL side's (commarea.out) is."""
    import base64

    if not ca_fields:
        raise Unsupported('a COMMAREA passed as bytes, in a case that describes none ("commarea": null)', ["COMMAREA"])
    return decode_record(base64.b64decode(area), ca_fields, enc, exact=True, unnamed=True)


def java_xctl_length(e: dict[str, Any]) -> None:
    """#11193: an XCTL that codes no LENGTH passes the whole area, so its bytes on the event give the length the target
    sees as EIBCALEN (the event's own "length" is then null). A coded LENGTH stays as issued."""
    import base64

    if e.get("event") == "XCTL" and e.get("length") is None and e.get("area") is not None:
        e["length"] = len(base64.b64decode(e["area"]))


def _java_events(case: dict[str, Any], out: Path, shape: dict[str, Any],
                 ca_fields: list[dict[str, Any]] | None = None) -> dict[str, list[dict[str, Any]]]:  # fmt: skip
    """{scenario: the events the Java run wrote to out/<scenario>.json}, each COMMAREA by COBOL field names."""
    import json

    enc = common.data_encoding(case)

    def queue_bytes(e: dict[str, Any]) -> None:  # the item's bytes as text
        if e.get("event") == "WRITEQ-TS":  # #4607
            e.update(cics_tempstorage.java_ts_as_compared(e))
        if e.get("event") == "READQ-TS":  # #4270
            e.update(java_read_as_compared(e))

    def child(e: dict[str, Any]) -> None:  # #4950: a RUN TRANSID child's events, as a task's (no COMMAREA)
        for x in e.get("events") or []:
            queue_bytes(x)  # #11188: a child's temporary storage commands
            java_xctl_length(x)
            if x.get("event") == "CHILD":
                child(x)
            elif "commarea" in x:
                x["commarea"] = None

    result = {}
    for sc in case["scenarios"]:
        f = out / f"{sc['name']}.json"
        events = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []
        for e in events:
            if e.get("event") == "CHILD":
                child(e)
            if e.get("event") == "LINK":  # #4173: the target's DTO as issued, before it is mapped to this program's
                e["link_area"] = e.get("commarea")
            if e.get("event") == "COMMAREA" and not ca_fields:
                # #7589: an untyped scenario's area is the page it passed in; the end storage is compared as #5859
                e.pop("area", None)
            if e.get("event") in cics_filecontrol.FILE_EVENT_VERBS:  # #7434: the data's bytes as hex
                e.update(cics_filecontrol.java_file_event_as_compared(e))
            queue_bytes(e)
            java_xctl_length(e)  # before "area" is read and dropped below
            if e.get("event") == "START":  # #4270: the FROM data's bytes as text
                e.update(cics_taskcontrol.java_start_as_compared(e))
            if e.get("event") == "RETRIEVE":  # #5089: the data's bytes as text
                e.update(cics_taskcontrol.java_retrieve_as_compared(e))
            xctl_bytes = (
                e.get("event") == "XCTL" and e.get("area") is not None and bool(ca_fields)
                and isinstance(e.get("commarea"), dict) and not set(e["commarea"]) <= set(shape)
            )  # fmt: skip
            # #6072: an XCTL area of another program's DTO (ZECS001 -> ZECS003), not this program's shape: its bytes
            if xctl_bytes or (
                e.get("event") in ("COMMAREA", "RETURN") and e.get("area") is not None
            ):  # #4765: the bytes the port left
                # #6072: a RETURN too, when the scenario states raw COMMAREA bytes (its DTO holds a number for them)
                if (
                    e.get("event") == "COMMAREA" and sc.get("dto_entry") and isinstance(e.get("commarea"), dict)
                ):  # #5863: the DTO too (cics_compare.compare_events)
                    try:
                        e["dto"] = java_commarea(e["commarea"], shape, ca_fields or [], enc)
                    except UnreadableCommarea as bad:
                        e["commarea_error"] = str(bad)
                # #11415: an XCTL's object too, when every property is one of this program's (a composite COMMAREA's part
                # is flat, so `shape`'s own keys are the parts); another program's DTO stays its bytes only
                if xctl_bytes and set(e["commarea"]) <= set(_leaves(shape)):
                    try:
                        e["dto"] = java_commarea(e["commarea"], shape, ca_fields or [], enc)
                    except UnreadableCommarea as bad:
                        e["commarea_error"] = str(bad)
                e["commarea"] = java_area(e.pop("area"), ca_fields or [], enc)
            elif e.get("event") == "COMMAREA" and isinstance(e.get("commarea"), str) and not ca_fields:
                pass  # #5859: an untyped COMMAREA's end storage: cics_compare.linked_result drops it for a program not LINKed to, as the stub's
            elif e.get("event") == "LINK" and isinstance(e.get("commarea"), str) and not ca_fields:
                pass  # #7589: a LINK that failed (PGMIDERR) carries the caller's bytes as issued; a LINK is compared by target
            elif "commarea" in e:
                if isinstance(
                    e["commarea"], dict
                ):  # #4778: a DTO -- no property holds a FILLER (cics_compare.compare_events)
                    e["commarea_dto"] = True
                try:
                    e["commarea"] = (
                        java_commarea(e["commarea"], shape, ca_fields or [], enc) if e["commarea"] is not None else None
                    )
                except UnreadableCommarea as bad:  # #10580: judged by cics_compare.compare_events, never equal
                    e["commarea"], e["commarea_error"] = None, str(bad)
        result[sc["name"]] = events
    return result


# ---- the comparison -------------------------------------------------------------------
def _compare_lengths(f: dict[str, Any], left: bytes, right: bytes, cobol_len: bytes, java_len: Path) -> dict[str, Any]:
    """#6839: a variable-length file's record lengths on each side, for the keys of the records that side left, a
    length equal to the slot's reclen dropped (the same record); {} when they agree."""
    reclen, ko, kl = f["reclen"], f["key_offset"], f["key_length"]

    def norm(data: bytes, lens: dict[str, int]) -> dict[str, int]:
        keys = {data[i + ko : i + ko + kl].hex().upper() for i in range(0, len(data) - reclen + 1, reclen)}
        return {k: n for k, n in lens.items() if k in keys and n != reclen}

    a = norm(left, parse_lengths(cobol_len))
    b = norm(right, parse_lengths(java_len.read_bytes() if java_len.is_file() else b""))
    if a == b:
        return {}
    keys = sorted(set(a) | set(b))
    return {"records": len(keys), "equal": sum(a.get(k) == b.get(k) for k in keys),
            "lengths": [{"key": k, "cobol": a.get(k, reclen), "java": b.get(k, reclen)} for k in keys
                        if a.get(k) != b.get(k)]}  # fmt: skip


def compare_files(case: dict[str, Any], corpus: Path, files: list[dict[str, Any]], cobol: dict[str, bytes],
                  java_out: Path, scenario: str) -> dict[str, dict[str, Any]]:  # fmt: skip
    """File updates: per file, what the task left on each side, both in key order; only the files that differ.
    A file's layout (its dataset's copybook, when the case names one) names the differing fields."""
    out: dict[str, dict[str, Any]] = {}
    enc = common.data_encoding(case)
    for f in files:
        base, reclen = f["base"], f["reclen"]
        left = cobol.get(base, b"")
        right_file = java_out / f"{scenario}.{base}.out"
        right = right_file.read_bytes() if right_file.is_file() else b""

        def by_key(data: bytes) -> bytes:
            if f.get("organization") in ("ESDS", "RRDS"):  # #4213: an ESDS's order is its records' RBAs: data, kept
                return data
            recs = [data[i : i + reclen] for i in range(0, len(data) - reclen + 1, reclen)]
            return b"".join(sorted(recs, key=lambda r: r[f["key_offset"] : f["key_offset"] + f["key_length"]]))

        left, right = by_key(left), by_key(right)
        if variable_file(case, base):  # #6839: each record's own length, for the records each side left
            lens = _compare_lengths(f, left, right, cobol.get(f"{base}.len", b""),
                                    java_out / f"{scenario}.{base}.len.out")  # fmt: skip
            if lens:
                out[f"{base} lengths"] = lens
        spec = case.get("datasets", {}).get(base, {})
        fields = []
        if spec.get("copybook"):  # the COPY members of a record in a program's own source: the case's copy_dirs
            src = corpus / spec["copybook"]
            dirs = [src.parent, *(common.copy_dir(corpus, d) for d in case.get("copy_dirs", [])), corpus]
            fields = common.layout_fields(corpus, spec["copybook"], spec.get("record"), dirs, occurrences=True)  # #4765
        # #7646: a declared comp5_byte_order reads the oracle's COMP-5 fields as z/OS holds them, so raw equality no
        # longer means equal (a port that kept the oracle's little-endian image differs); undeclared: exactly as before
        zos5 = bool(fields) and "comp5_byte_order" in common.declared_differences(case)
        view = left
        if zos5:
            view = b"".join(common.comp5_zos_record(left[i : i + reclen], fields) for i in range(0, len(left), reclen))
        if view == right:
            continue
        out[base] = common.diff_records(left, right, reclen, fields, case.get("code_page", "cp037"), enc,
                                        oracle_comp5_reversed=zos5)  # fmt: skip
    by_base = {f["base"]: f for f in files}
    for base, insts in instance_data(case, files).items():  # #7965 slice 2: each extra instance, as its own file
        reclen, ko, kl = by_base[base]["reclen"], by_base[base]["key_offset"], by_base[base]["key_length"]
        for n, _ in insts:
            rf = java_out / f"{scenario}.{base}.{n}.out"
            pair = []
            for data in (cobol.get(f"{base}.{n}", b""), rf.read_bytes() if rf.is_file() else b""):
                recs = [data[i : i + reclen] for i in range(0, len(data) - reclen + 1, reclen)]
                pair.append(b"".join(sorted(recs, key=lambda r: r[ko : ko + kl])))
            if variable_file(case, base):  # #7965 slice 5: this instance's own record lengths
                lens = _compare_lengths(by_base[base], pair[0], pair[1], cobol.get(f"{base}.{n}.len", b""),
                                        java_out / f"{scenario}.{base}.{n}.len.out")  # fmt: skip
                if lens:
                    out[f"{base}.{n} lengths"] = lens
            if pair[0] != pair[1]:
                out[f"{base}.{n}"] = common.diff_records(
                    pair[0], pair[1], reclen, [], case.get("code_page", "cp037"), enc
                )
    return out


# A case's "clock_fields" ({"db2": ["SCHEMA.TABLE.COLUMN"], "commarea": ["CA-LASTCHANGED"]}): values the program takes
# from the system clock (Db2's CURRENT TIMESTAMP: GenApp's LGUPDB01). The two runs happen at different moments, so
# such a value is compared as what it is -- a timestamp the run wrote (well formed, within the last day) -- not by
# its digits; a value from the seed or the scenario is still compared exactly. Every masked value is counted.
_CLOCK = re.compile(r"\d{4}-\d\d-\d\d-\d\d\.\d\d\.\d\d\.\d{6}")


def _from_clock(value: str) -> bool:
    import datetime

    v = value.strip()
    if not _CLOCK.fullmatch(v):
        return False
    when = datetime.datetime.strptime(v, "%Y-%m-%d-%H.%M.%S.%f")
    return abs((datetime.datetime.now() - when).total_seconds()) < 86400


def mask_clock_dump(case: dict[str, Any], table: str, dump: bytes, counter: list[int]) -> bytes:
    """A table dump with its clock columns' run-written values replaced by <clock>."""
    cols = {c.rsplit(".", 1)[1].upper() for c in (case.get("clock_fields") or {}).get("db2", [])
            if c.rsplit(".", 1)[0].upper() == table.upper()}  # fmt: skip
    if not cols or not dump:
        return dump
    lines = dump.decode("latin-1").split("\n")
    names = lines[0].split("|")
    at = [i for i, n in enumerate(names) if n.upper() in cols]
    for k in range(1, len(lines)):
        vals = lines[k].split("|")
        for i in at:
            if i < len(vals) and _from_clock(vals[i].strip("[]")):
                vals[i] = "[<clock>]"
                counter[0] += 1
        lines[k] = "|".join(vals)
    return "\n".join(lines).encode("latin-1")


def mask_absent_commarea(sc: dict[str, Any], cev: list[dict[str, Any]], jev: list[dict[str, Any]],
                         counter: list[int]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:  # fmt: skip
    """A task that starts with no COMMAREA (EIBCALEN 0) but MOVEs DFHCOMMAREA anyway (IBM DBB EPSCMORT does, before
    it tests EIBCALEN) copies storage it was never given -- on z/OS, undefined (oracle_assumptions.md X12). The
    harness gives LOW-VALUES there, which a numeric field holds only if nothing set it (a MOVE leaves digits, never
    X'00'); the Java DTO's number cannot be invalid. Such a field -- COBOL's value all LOW-VALUES in a COMMAREA the
    task returns, in a scenario with no COMMAREA -- is undefined, so it is left out on both sides and counted."""
    if sc.get("entry_only"):
        # #7954 (X10): bytes entered with no link area are a det caller's RETURN / XCTL area: IBM gives that target a COPY, so
        # no caller reads the end area back. The port keeps none by reference (caBack is not set), so the closing
        # COMMAREA event is the input on the Java side and the program's end storage on the COBOL side: it has no
        # counterpart, left out on both sides. What the program reads from the bytes shows in its other events.
        return ([e for e in cev if e.get("event") != "COMMAREA"], [e for e in jev if e.get("event") != "COMMAREA"])
    if sc.get("commarea_length") == 0:
        # #11664: EIBCALEN 0 -- the caller passed no storage, so a LINKed program leaves none (the stub writes no
        # commarea.out); the DTO the Java harness still holds is not an area. A COBOL one would stay, and differ.
        jev = [e for e in jev if e.get("event") != "COMMAREA"]
    if sc.get("commarea") is not None or sc.get("commarea_hex"):  # #7954: stated bytes are the area, not an absent one
        return cev, jev
    undefined = set()
    for e in cev:
        ca = e.get("commarea")
        if isinstance(ca, dict):
            # (#4635: a text field the harness left all LOW-VALUES, now that a COMMAREA keeps its LOW-VALUES apart
            # from spaces, is the same undefined storage)
            undefined |= {k for k, v in ca.items()
                          if isinstance(v, str) and re.fullmatch(r"<invalid b'(\\x00)+'>|\x00+", v)}  # fmt: skip
            # #4778: a FILLER's bytes (decode_record `unnamed`), all LOW-VALUES: the same undefined storage
            undefined |= {k for k, v in ca.items() if k.startswith("FILLER@") and re.fullmatch(r"(00)+", v or "")}
    if not undefined:
        return cev, jev

    def drop(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for e in events:
            ca = e.get("commarea")
            if isinstance(ca, dict) and undefined & set(ca):
                e = {**e, "commarea": {k: v for k, v in ca.items() if k not in undefined}}
            out.append(e)
        return out

    counter[0] += len(undefined)
    return drop(cev), drop(jev)


def mask_clock_events(case: dict[str, Any], events: list[dict[str, Any]], counter: list[int]) -> list[dict[str, Any]]:
    """Events with the clock COMMAREA fields' run-written values replaced by <clock>."""
    fields = []  # (name, start, length): a field, or a slice of one (`CA-REQUEST-SPECIFIC(31:26)`, 1-based)
    for f in (case.get("clock_fields") or {}).get("commarea", []):
        m = re.fullmatch(r"([A-Z0-9-]+)\((\d+):(\d+)\)", f.upper())
        fields.append((m.group(1), int(m.group(2)) - 1, int(m.group(3))) if m else (f.upper(), None, None))
    if not fields:
        return events
    out = []
    for e in events:
        ca = e.get("commarea")
        if isinstance(ca, dict):
            ca = dict(ca)
            for name, start, length in fields:
                v = ca.get(name)
                if not isinstance(v, str):
                    continue
                if start is None and _from_clock(v):
                    ca[name] = "<clock>"
                    counter[0] += 1
                elif start is not None and _from_clock(v[start : start + length]):
                    ca[name] = v[:start] + "<clock>".ljust(length) + v[start + length :]
                    counter[0] += 1
            e = {**e, "commarea": ca}
        for k in ("text", "data"):  # a WRITEQ record that carries the clock (X6: LGAPDB01's CICA line past its FROM)
            if isinstance(e.get(k), str):
                v = _CLOCK.sub(lambda m: "<clock>" if _from_clock(m.group()) else m.group(), e[k])
                if v != e[k]:
                    counter[0] += 1
                    e = {**e, k: v}
        out.append(e)
    return out


def compare_db2(case: dict[str, Any], cobol: dict[str, bytes], java_out: Path, scenario: str,
                counter: list[int] | None = None) -> dict[str, Any]:  # fmt: skip
    """A Db2 case: per compared table, what the task left there on each side -- only the tables that differ."""

    out = {}
    counter = counter if counter is not None else [0]
    for t in (case.get("db2") or {}).get("compare", []):
        right = java_out / f"{scenario}.DB2_{t}.out"
        left_b = mask_clock_dump(case, t, cobol.get(t, b""), counter)
        right_b = mask_clock_dump(case, t, right.read_bytes() if right.is_file() else b"", counter)
        d = equivalence_db2.diff_dump(left_b, right_b)
        if d["diffs"]:
            out[f"DB2 {t}"] = d
    return out


def compare_sql(case: dict[str, Any], sc: dict[str, Any], res: dict[str, Any], java_out: Path) -> dict[str, Any] | None:
    """#4507: a case with "compare_sql" (its db2 section): the statements each side ran and what Db2 answered them
    (equivalence_db2.compare_outcomes), or None -- not asked, or a task judged only up to a LINK or run with planned
    SQL faults (the injected answers are compared as fired faults)."""
    if not (case.get("db2") or {}).get("compare_sql") or sc.get("prefix_link") or sc.get("sql_plan"):
        return None
    jfile = java_out / f"{sc['name']}.sqlout"
    java = equivalence_db2.java_outcomes(jfile.read_text(encoding="latin-1") if jfile.is_file() else "")
    return equivalence_db2.compare_outcomes(equivalence_db2.cobol_outcomes(res.get("sql", "")), java)


def compare_task_sysout(cobol: bytes, java_file: Path, enc: str) -> dict[str, Any]:
    """#4635: what the task DISPLAYed on each side, line by line (equivalence_common.compare_sysout, as a batch
    step's SYSOUT is, #4056). The Java side wrote nothing when the port never DISPLAYs: an empty log."""
    return common.compare_sysout(cobol, java_file.read_bytes() if java_file.is_file() else b"", enc)


def report_markdown(case: dict[str, Any], report: dict[str, Any]) -> str:
    about = (
        f"Case `{case['name']}`: {case['corpus']} `{case['program_source']}`, transaction {case['transid']}, "
        f"clock `{case['clock']}`. Each scenario is one task; its events (SEND MAP, SEND TEXT, RETURN, "
        "XCTL, ABEND) are paired in order and compared field by field -- screen DATA fields and every "
        "COMMAREA field; a SEND MAP also its attribute, colour and highlight bytes, cursor and options "
        "(X'00' and X'40' are not claimed)."
    )
    lines = [f"# {case['program']} -- COBOL vs Java ({report['java']}), CICS", "", about, "",
             "Stub files, from the engine's facts: " + "; ".join(
                 f"`{f['file']}` -> {f['base']} key {f['key_length']}@{f['key_offset']}"
                 + (f" via {', '.join(f['via'])}" if f["via"] else "") for f in report["files"]), "",
             ]  # fmt: skip
    gen = report.get("db2_generated")
    if gen:  # #4507
        lines += ["Db2 rows generated from the tables' declarations (equivalence_db2.generate_rows): "
                  + ", ".join(f"{t} {n}" for t, n in gen.items()), ""]  # fmt: skip
    if any(
        "sql" in d for d in report["outputs"].values()
    ):  # #4507: what Db2 answered each side, statement by statement
        lines += [
            "| scenario | events equal | total | SQL statements answered alike | total |",
            "|---|---|---|---|---|",
        ]
        for name, d in report["outputs"].items():
            q = d.get("sql") or {}
            lines.append(
                f"| {name} | {d['equal']} | {d['records']} | {q.get('equal', '-')} | {q.get('statements', '-')} |"
            )
    else:
        lines += ["| scenario | events equal | total |", "|---|---|---|"]
        for name, d in report["outputs"].items():
            lines.append(f"| {name} | {d['equal']} | {d['records']} |")
    fc = report.get("facade")
    if fc is not None:  # #4449
        lines += ["", "## Through the deployed entry points (java-facade, #4449)", "",
                  ("Every scenario once more, entered through the program's Spring facade with the scenario's task "
                  "handed to it through the joined region."), ""]  # fmt: skip
        if fc.get("error"):
            lines += ["The java-facade run failed:", "", "```", fc["error"][-3000:], "```"]
        else:
            lines += ["| scenario | events equal | total | entered by | verdict |", "|---|---|---|---|---|"]
            for name, d in fc["outputs"].items():
                by = ", ".join(f"{e['program']}.{e['method']}" for e in d.get("entries", []))
                verdict = "pass" if d["pass"] else ("refused: " + d["refused"] if d.get("refused") else "differs")
                lines.append(f"| {name} | {d['equal']} | {d['records']} | {by} | {verdict} |")
    lines += cov.report_lines(report.get("coverage"), len(report["outputs"]), report.get("proven", False), "scenario")
    for name, d in report["outputs"].items():
        if d["diffs"]:
            lines += ["", f"## {name}: differences", "", "| event | field | COBOL | Java |", "|---|---|---|---|"]
            for x in d["diffs"][:200]:
                if "fields" not in x:
                    lines.append(f"| {x['event']} | (event) | `{x['cobol']}` | `{x['java']}` |")
                for fd in x.get("fields", []):
                    lines.append(f"| {x['event']} ({x['kind']}) | {fd['field']} | `{fd['cobol']}` | `{fd['java']}` |")
    for name, d in report["outputs"].items():
        so = d.get("sysout") or {}
        if so.get("diffs"):  # #4635: the task's DISPLAY output
            lines += ["", f"## {name}: DISPLAY output differs", "", "| line | COBOL | Java |", "|---|---|---|"]
            lines += [f"| {x['line']} | `{x['cobol']}` | `{x['java']}` |" for x in so["diffs"]]
    return "\n".join(lines) + "\n"


def feedback_md(case: dict[str, Any], report: dict[str, Any], limit: int = 6) -> str:
    """#4023 follow-up: the proof's findings for the porting loop's next attempt -- per scenario that is not equal,
    its inputs (COMMAREA, key, screen input, injected conditions) and the first differing events, field by field."""
    out: list[str] = []
    for sc in case["scenarios"]:
        o = report["outputs"].get(sc["name"])
        fired = (o or {}).get("fired")
        bad_fired = bool(sc.get("faults") or sc.get("dli_faults")) and (
            not fired or not fired["cobol"] or fired["cobol"] != fired["java"]
        )
        files = {n: f for n, f in (o or {}).get("files", {}).items() if f["equal"] != f["records"]}
        sql = (o or {}).get("sql") or {}
        sql_bad = sql.get("equal") != sql.get("statements")
        sysout_bad = bool((o or {}).get("sysout", {}).get("differing"))  # #4635
        if o is None or (o["equal"] == o["records"] and not bad_fired and not files and not sql_bad
                         and not sysout_bad):  # fmt: skip
            continue
        out += [f"### Scenario {sc['name']}: {o['equal']}/{o['records']} events equal", "",
                f"Key {sc.get('aid', 'DFHENTER')}; COMMAREA {json.dumps(sc.get('commarea'))}; "
                f"screen input {json.dumps(sc.get('receive'))}"
                + (f"; injected {json.dumps(sc['faults'])}" if sc.get("faults") else "")
                + (f"; DL/I {json.dumps(sc['dli_faults'])}" if sc.get("dli_faults") else ""), ""]  # fmt: skip
        if bad_fired:
            out += [f"Injected conditions fired: COBOL {fired and fired['cobol']}, Java {fired and fired['java']}", ""]
        # a file or Db2 table the scenario left different (a LINKed program's writes too), not only its events
        for name, f in files.items():
            out.append(f"- {name}: {f['equal']}/{f['records']} records equal")
            for d in f.get("diffs", [])[:limit]:
                if "missing" in d:
                    out.append(f"  - record {d['record']}: missing on the {d['missing']} side")
                for fd in d.get("fields", [])[:10]:
                    out.append(f"  - record {d['record']} {fd['field']}: COBOL `{fd['cobol']}`, Java `{fd['java']}`")
        if sql_bad:  # #4507: what Db2 answered the two sides' statements
            out.append(f"- SQL: {sql['equal']}/{sql['statements']} statements answered alike")
            for d in sql["diffs"][:limit]:
                if "missing" in d:
                    out.append(f"  - statement {d['statement']}: missing on the {d['missing']} side "
                               f"(COBOL `{d['cobol']}`, Java `{d['java']}`)")  # fmt: skip
                for fd in d.get("fields", []):
                    out.append(
                        f"  - statement {d['statement']} {fd['field']}: COBOL `{fd['cobol']}`, Java `{fd['java']}`"
                    )
        for x in o["diffs"][:limit]:
            if "fields" not in x:
                out.append(f"- event {x['event']}: COBOL `{x.get('cobol')}`, Java `{x.get('java')}`")
            for fd in x.get("fields", [])[:10]:
                out.append(
                    f"- event {x['event']} ({x.get('kind')}) {fd['field']}: COBOL `{fd['cobol']}`, Java `{fd['java']}`"
                )
        if sysout_bad:  # #4635: what the task DISPLAYed
            out.append(f"- DISPLAY output: {o['sysout']['differing']} line(s) differ")
            out += [
                f"  - line {x['line']}: COBOL `{x['cobol']}`, Java `{x['java']}`" for x in o["sysout"]["diffs"][:limit]
            ]
        out.append("")
    fc = report.get("facade") or {}
    if fc.get("error"):  # #4449: the java-facade side
        out += ["### Through the deployed entry point (java-facade): the run failed", "", fc["error"][-1500:], ""]
    for name, o in (fc.get("outputs") or {}).items():
        if o.get("pass"):
            continue
        out += [f"### Scenario {name}, through the deployed entry point (java-facade): {o['equal']}/{o['records']} "
                "events equal", ""]  # fmt: skip
        if o.get("refused"):
            out.append(f"- the facade refused: {o['refused']}")
        if o.get("caller_object"):
            out.append(f"- the request object the caller passed differs: {o['caller_object']}")
        for x in o["diffs"][:limit]:
            if "fields" not in x:
                out.append(f"- event {x['event']}: COBOL `{x.get('cobol')}`, Java `{x.get('java')}`")
            for fd in x.get("fields", [])[:10]:
                out.append(f"- event {x['event']} ({x.get('kind')}) {fd['field']}: COBOL `{fd['cobol']}`, "
                           f"Java `{fd['java']}`")  # fmt: skip
        for fname, f in (o.get("files") or {}).items():
            out.append(f"- {fname}: {f['equal']}/{f['records']} records equal")
        out.append("")
    return "\n".join(out).strip()


def _link_area(case: dict[str, Any], res: dict[str, Any], java: list[dict[str, Any]], program: str) -> dict[str, Any]:
    """#4173: the COMMAREA a prefix-judged task LINKs to `program`, both sides: the COBOL bytes (as the stub logged
    the LINK, LENGTH bytes) as text in the data's encoding, the Java target DTO's text fields in order, the same
    length. A DTO with a typed (non-text) field is not compared here -- said so, never passed."""
    c = next((x for x in res.get("links", []) if x["target"].strip().upper() == program.upper()), None)
    j = next((e for e in java if e.get("event") == "LINK"
              and str(e.get("target", e.get("program", ""))).strip().upper() == program.upper()), None)  # fmt: skip
    if c is None or j is None:
        return {"equal": False, "why": f"no LINK to {program} on the {'COBOL' if c is None else 'Java'} side"}
    if j.get("area") is not None:  # the port passed the area's bytes (a det port): compared byte for byte
        import base64

        jb = base64.b64decode(j["area"])
        enc = common.data_encoding(case)
        return {"equal": jb == c["data"], "length": len(c["data"]), "compared": "bytes",
                "cobol": common._decode_text(c["data"], enc), "java": common._decode_text(jb, enc)}  # fmt: skip
    dto = j.get("link_area")
    values = list(dto.values()) if isinstance(dto, dict) else []
    if not values or not all(isinstance(v, str) for v in values):
        return {"equal": None, "why": "the target's DTO has typed fields: the area is not compared as text"}
    n = len(c["data"])
    ctext = (common._decode_text(c["data"], common.data_encoding(case)) or "").rstrip(" \x00")
    jtext = "".join(values)[:n].rstrip(" \x00")
    return {"equal": ctext == jtext, "length": n, "cobol": ctext, "java": jtext}


def _to_link(events: list[dict[str, Any]], program: str) -> list[dict[str, Any]]:
    """#4173: the events up to and including the first LINK to `program` (a program the case does not run)."""
    for i, e in enumerate(events):
        if e.get("event") == "LINK" and str(e.get("program", "")).strip().upper() == program.upper():
            return events[: i + 1]
    return events


PERFORM_DEPTH = "stack overflow, possible PERFORM depth exceeded"
PERFORM_DEPTH_JUDGED = ("the stack check of a recursive PERFORM (C20: IBM leaves it unpredictable; both sides stop at "
                        "libcob's 255 nested PERFORMs) -- what the task did before it is compared, its end state is not")  # fmt: skip
X6_JUDGED = ("the refused WRITEQ (X6: its LENGTH is over 32767, past the pad record; a LENGTH past FROM alone is written padded, #6573; not settled on z/OS, #4050) -- what the task did "
             "before it is compared, its end state (files, tables, the COMMAREA it leaves) is not")  # fmt: skip
X23_JUDGED = ("the refused reference past EIBCALEN (X23: a COMMAREA of a stated length; z/OS shows whatever storage "
              "follows it) -- what the task did before it is compared, its end state (files, tables, the COMMAREA it "
              "leaves) is not")  # fmt: skip


def judged_to(x6: dict[str, Any]) -> str:
    """The report's `judged_to` for a task stopped at a refusal (x6_judged): X6's words, or X23's."""
    return {"X23": X23_JUDGED, "C20": PERFORM_DEPTH_JUDGED}.get(x6.get("assumes"), X6_JUDGED)


def x6_judged(sc: dict[str, Any], java_out: Path, cev: list[dict[str, Any]],
              jev: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None]:  # fmt: skip
    """Owner decision on #4607 (X6): a task either side stopped at a WRITEQ whose LENGTH is over 32767 (X6; padded below that) -- the stub
    (`prefix_x6`, run_cobol_cics) or the Java side (`<scenario>.x6`: DetCics.PastFrom) -- is judged up to that
    WRITEQ, as #4173 judges a task up to a LINK not run: both sides' events without the COMMAREA left, and `ok` only
    when BOTH sides refused there. None for a task neither side stopped."""
    f = java_out / f"{sc['name']}.x6"
    java = f.read_text(encoding="utf-8").strip() if f.is_file() else None
    if not sc.get("prefix_x6") and java is None:
        return cev, jev, None
    end = ("COMMAREA", "CONTAINERS")  # the end state, not compared for a task judged up to a refusal
    left = [e for e in cev if e.get("event") not in end], [e for e in jev if e.get("event") not in end]
    cobol = sc.get("prefix_x6")

    def kind(said: str | None) -> str | None:  # #4270: which refusal -- both sides must have stopped at the same one
        return None if not said else "C20" if PERFORM_DEPTH in said else "X23" if "EIBCALEN" in said else "X6"

    return left[0], left[1], {"cobol": cobol, "java": java, "ok": bool(cobol and java) and kind(cobol) == kind(java),
                              "assumes": kind(cobol) or kind(java)}  # fmt: skip


def _fired(log: Path, encoding: str = "utf-8") -> list[str]:
    # #5859 userid_hex: the COBOL stub writes the USERID's raw bytes (latin-1); Java writes the same chars as UTF-8.
    # Split on "\n" only: str.splitlines also breaks at \x85, which an EBCDIC byte can be.
    return sorted(x for x in log.read_text(encoding=encoding).split("\n") if x.strip()) if log.is_file() else []


FACADE_WHY = ("#4449: the scenario once more through the program's deployed entry point (its Spring facade), the "
              "task the scenario builds handed to it through the joined region")  # fmt: skip


def java_raw(out: Path, name: str) -> list[dict[str, Any]]:
    """The events the Java run wrote to out/<scenario>.json, as written (`_java_events` rewrites the COMMAREA ones)."""
    import json

    f = out / f"{name}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []


def caller_bytes_diff(sc: dict[str, Any], cobol_out: Path, java_events: list[dict[str, Any]],
                      case: dict[str, Any] | None = None,
                      ca_fields: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:  # fmt: skip
    """#7607: the bytes an untyped COMMAREA (`commarea_hex`) holds once the task ended, as a LINKing caller sees them
    (the program's DFHCOMMAREA written back into the caller's own array, by reference). The oracle is the bytes the
    GnuCOBOL run left there (the stub's commarea.out), the port's the area it took (`area` of its COMMAREA event).
    #7954 (X10): a typed scenario that states `commarea_tail_hex` is judged the same way, over the whole area (record and
    tail), so the end area of the byte[] entry is compared, on the runTask side and the java-facade's.
    #4510: when `ca_fields` (e.g. an HLASM DSECT layout) covers the area, a mismatch also reports the field-by-field diff.
    None when they agree, the scenario states no bytes, or either side left none (the port never took the area)."""
    if not (sc.get("commarea_hex") or sc.get("commarea_tail_hex")):
        return None
    left = cobol_out / "commarea.out"
    taken = next((e["area"] for e in java_events if e.get("event") == "COMMAREA" and e.get("area") is not None), None)
    if taken is None or not left.is_file() or not left.stat().st_size:
        return None
    import base64

    want, got = left.read_bytes(), base64.b64decode(taken)
    if sc.get("entry_only") and case is not None and want != got:
        # #7954 (X10): the byte[] entry's end storage is the port's: text fields in the region's page, binary fields raw. The
        # harness has no layout here, so the area agrees if it holds either wholly raw (a binary record) or wholly
        # in the region's page (a text one); a record mixing both is reported as differing, never passed
        from gitgalaxy.tools.cobol_to_java.det.cics_common import REGION_PAGE

        if got.decode(REGION_PAGE).encode(common.data_encoding(case)) == want:
            return None
    if want == got:
        return None
    diff: dict[str, Any] = {"cobol": want.hex().upper(), "java": got.hex().upper()}
    if ca_fields and len(want) == len(got):
        enc = common.data_encoding(case) if case is not None else common.DEFAULT_DATA_ENCODING
        rec_diff = common.diff_records(want, got, len(want), ca_fields, common.sign_page(enc), enc)
        if rec_diff["diffs"]:
            diff["fields"] = rec_diff["diffs"][0]["fields"]
    return diff


def caller_object_diff(case: dict[str, Any], sc: dict[str, Any], res: dict[str, Any],
                       java_events: list[dict[str, Any]]) -> dict[str, Any] | None:  # fmt: skip
    """#9630: the request object a Java caller passed to handleTransaction(transid, request) (`plain_entry`) once the
    task ended: the port writes DFHCOMMAREA back into it, so it is judged field by field, as a LINKed program's
    COMMAREA is, against what the GnuCOBOL run left in DFHCOMMAREA (`linked_commarea`; z/OS shows a terminal task's
    final storage to nobody, so this is the facade's by-reference contract). `java_events`: the facade run's, before
    linked_result drops the COMMAREA. None when they agree, the scenario is not `plain_entry`, an abend ended the
    task (`task_abended`, #11664) or the task left no area (EIBCALEN 0). No Java COMMAREA event for an area left is a difference."""
    want = res.get("linked_commarea")
    if not plain_entry(case, sc) or want is None:
        return None
    if cics_compare.task_abended(res, java_events):
        return None
    left = [e for e in java_events if e.get("event") == "COMMAREA"]
    d = cics_compare.compare_events([{"event": "COMMAREA", "commarea": want}], left[-1:],
                                    exact_bytes=bool(case.get("exact_bytes")))  # fmt: skip
    return None if d["equal"] == d["events"] else d["diffs"][0]


def judge_facade(case: dict[str, Any], corpus: Path, files: list[dict[str, Any]], cobol: dict[str, Any],
                 facade: dict[str, Any], refused: dict[str, str], cobol_work: Path,
                 quiet: bool = False) -> dict[str, Any]:  # fmt: skip
    """#4449: the java-facade side against the same COBOL tasks as the runTask side, compared the same way (events,
    files, tables, injected faults); a facade's refusal (FacadeRegion) fails its scenario. `entry_points`: per
    facade method of the case's program, the passing scenarios that entered by it (report `entries`). `quiet`: no
    per-scenario lines (#8599: mutation.py's in-process workers judge every mutant's facade side)."""
    if "error" in facade:
        if not quiet:
            print(f"{case['program']} java-facade: the run failed -- {(facade['error'].splitlines() or [''])[0]}")
        return {"proven": False, "error": facade["error"], "outputs": {}, "entry_points": []}
    out: Path = facade["out"]
    outputs: dict[str, Any] = {}
    by_method: dict[str, list[str]] = {}
    ok_all = True
    for name, res in cobol.items():
        if name in refused:
            continue
        sc = next(x for x in case["scenarios"] if x["name"] == name)
        clock = [0]
        # #11415: a LINK's caller sees the area the program leaves, so a "link_entry" run compares it too
        seen = {**case, "linked": True} if sc.get("link_entry") else case
        cev = mask_clock_events(case, cics_compare.linked_result(seen, cics_compare.cobol_events(res), res), clock)
        jev = mask_clock_events(case, cics_compare.linked_result(seen, facade["events"].get(name, []), res), clock)
        if sc.get("prefix_link"):
            cev, jev = _to_link(cev, sc["prefix_link"]), _to_link(jev, sc["prefix_link"])
        cev, jev, x6 = x6_judged(sc, out, cev, jev)
        cev, jev = mask_absent_commarea(sc, cev, jev, [0])
        d = cics_compare.compare_events(cev, jev, exact_bytes=bool(case.get("exact_bytes")))
        o: dict[str, Any] = {"equal": d["equal"], "records": d["events"], "diffs": d["diffs"], "java": jev,
                             "entries": facade["entries"].get(name, []),
                             **({"not_compared": d["not_compared"]} if d.get("not_compared") else {})}  # fmt: skip
        ok = d["equal"] == d["events"]
        if x6:
            o["judged_to"], o["x6"] = judged_to(x6), x6
            ok &= x6["ok"]
        why = facade["refused"].get(name) or link_entry_refusal(sc, cics_compare.cobol_events(res))
        if why:
            o["refused"] = why
            ok = False
        if sc.get("prefix_link"):
            area = _link_area(case, res, facade["events"].get(name, []), sc["prefix_link"])
            if area.get("equal") is False:
                o["link_area"] = area
                ok = False
        if sc.get("faults") or sc.get("sql_plan") or sc.get("dli_faults"):
            fired = {"cobol": _fired(cobol_work / "scenarios" / name / "out" / "faults.txt", "latin-1"),
                     "java": _fired(out / f"{name}.faults")}  # fmt: skip
            o["fired"] = fired
            ok &= bool(fired["cobol"]) and fired["cobol"] == fired["java"]
        moved = caller_bytes_diff(sc, cobol_work / "scenarios" / name / "out", java_raw(out, name), case)
        if moved:  # #7954 (X10): the end area of the byte[] entry; only when non-empty (python-test-traps.md)
            o["caller_bytes"] = moved
            ok = False
            if not quiet:
                print(
                    f"{case['program']} {name} [java-facade]: the bytes left in the caller's COMMAREA differ: {moved}"
                )
        # #9630: a task judged up to a point has no end state to compare
        kept = (
            None if sc.get("prefix_link") or x6 else caller_object_diff(case, sc, res, facade["events"].get(name, []))
        )
        if kept:  # only when non-empty (python-test-traps.md)
            o["caller_object"] = kept
            ok = False
            if not quiet:
                print(f"{case['program']} {name} [java-facade]: the caller's request object differs: {kept}")
        if not sc.get("prefix_link") and not x6:
            changed = compare_files(case, corpus, files, res.get("files", {}), out, name)
            changed.update(compare_db2(case, res.get("db2", {}), out, name, clock))
            if changed:
                o["files"] = changed
                ok = False
        o["pass"] = ok
        ok_all &= ok
        outputs[name] = o
        if not quiet:
            print(
                f"{case['program']} {name} [java-facade]: {d['equal']}/{d['events']} events equal"
                + (f"; REFUSED: {why}" if why else "")
                + ("" if ok or why or d["equal"] != d["events"] else "; differs")
            )
        if ok:
            for e in o["entries"]:
                if e.get("program") == case["program"] and e.get("method") != "runTask":
                    by_method.setdefault(e["method"], []).append(name)
    return {"proven": ok_all, "outputs": outputs,
            "entry_points": [{"method": m, "why": FACADE_WHY, "scenarios": sorted(sids)}
                             for m, sids in sorted(by_method.items())]}  # fmt: skip


def with_exact_bytes(case: dict[str, Any], project: Path) -> dict[str, Any]:
    """#7955: a det port's runtime (DetCics) records every attribute / colour / highlight byte, so its compare tells
    X'00' from X'40'. A generated or model-written port records only what it set: its compare stays the loose one."""
    src = project / "src"
    if next((src if src.is_dir() else project).rglob("DetCics.java"), None) is None:
        return case
    return {**case, "exact_bytes": True}


def evaluate_cics_outputs(case: dict[str, Any], corpus: Path, cobol_work: Path, java_out: Path,
                          files: list[dict[str, Any]], cobol: dict[str, Any], java: dict[str, list[dict[str, Any]]],
                          quiet: bool = False) -> tuple[bool, dict[str, dict[str, Any]]]:  # fmt: skip
    """Compare COBOL vs Java CICS scenario outcomes; returns `(ok, outputs_by_scenario)`."""
    ok = True
    outputs: dict[str, dict[str, Any]] = {}
    segs = (case.get("commarea") or {}).get("segments") or []
    ca_read = (
        commarea_fields(corpus, case, occurrences=True)
        if segs and all((corpus / seg["copybook"]).is_file() for seg in segs)
        else []
    )
    for name, res in cobol.items():
        clock = [0]  # the clock fields masked in this scenario (a case's "clock_fields")
        ran = cics_compare.cobol_events(res)
        cev = mask_clock_events(case, cics_compare.linked_result(case, ran, res), clock)
        jev = mask_clock_events(case, cics_compare.linked_result(case, java.get(name, []), res), clock)
        sc = next(x for x in case["scenarios"] if x["name"] == name)
        if sc.get("prefix_link"):  # #4173: a fault task that LINKs to a program the case does not run -- both
            cev, jev = _to_link(cev, sc["prefix_link"]), _to_link(jev, sc["prefix_link"])  # sides judged up to it
        cev, jev, x6 = x6_judged(sc, java_out, cev, jev)
        undefined = [0]  # COMMAREA fields a task with no COMMAREA copied from nowhere (X12)
        cev, jev = mask_absent_commarea(sc, cev, jev, undefined)
        d = cics_compare.compare_events(cev, jev, exact_bytes=bool(case.get("exact_bytes")))
        moved = caller_bytes_diff(sc, cobol_work / "scenarios" / name / "out", java_raw(java_out, name), case, ca_read)
        outputs[name] = {"equal": d["equal"], "records": d["events"], "diffs": d["diffs"],
                         "cobol": cev, "java": jev,
                         **({"not_compared": d["not_compared"]} if d.get("not_compared") else {})}  # fmt: skip
        if cics_compare.executed_commands(ran):  # #5229: only when non-empty (python-test-traps.md)
            outputs[name]["commands"] = cics_compare.executed_commands(ran)
        ok &= d["equal"] == d["events"]
        if moved:  # #7607: only when non-empty (python-test-traps.md)
            outputs[name]["caller_bytes"] = moved
            ok = False
            if not quiet:
                print(f"{case['program']} {name}: the bytes left in the caller's COMMAREA differ: {moved}")
        if case.get("sysout", True) and not (sc.get("prefix_link") or x6 or sc.get("prefix_x6")):
            # #4635: the task's DISPLAY output, as batch proofs compare SYSOUT (#4056); a task judged up to a point
            # it did not reach (a LINK not run, a refused WRITEQ) is not: its log stops where the oracle's does not
            s = compare_task_sysout(res.get("sysout", b""), java_out / f"{name}.sysout", common.data_encoding(case))
            outputs[name]["sysout"] = s
            if s["compared"] and s["differing"]:
                ok = False
                if not quiet:
                    print(
                        f"{case['program']} {name}: DISPLAY output differs on {s['differing']} line(s): {s['diffs'][:3]}"
                    )
        if sc.get("derived"):
            outputs[name]["sql_faults"] = sc["sql_plan"]
        if res.get("x6_padded"):  # X6 (ASSUMED): the task ran on through a WRITEQ past FROM, padded on both sides
            outputs[name]["x6_padded"] = res["x6_padded"]
        if x6:
            outputs[name]["judged_to"], outputs[name]["x6"] = judged_to(x6), x6
            if not x6["ok"]:
                ok = False
                if not quiet:
                    print(f"{case['program']} {name}: only one side refused ({x6['assumes']}): {x6}")
        if sc.get("prefix_link"):
            outputs[name]["judged_to"] = f"LINK PROGRAM({sc['prefix_link']}) (not run: its end state is not compared)"
            area = _link_area(case, res, java.get(name, []), sc["prefix_link"])
            outputs[name]["link_area"] = area
            if area.get("equal") is False:
                ok = False
                if not quiet:
                    print(f"{case['program']} {name}: the COMMAREA LINKed to {sc['prefix_link']} differs: {area}")
        # #4023 follow-up (#4173: SQL faults too): the same injected conditions fired on both sides, and at least one
        if sc.get("faults") or sc.get("sql_plan") or sc.get("dli_faults"):
            fired = {"cobol": _fired(cobol_work / "scenarios" / name / "out" / "faults.txt", "latin-1"),
                     "java": _fired(java_out / f"{name}.faults")}  # fmt: skip
            outputs[name]["fired"] = fired
            if not fired["cobol"] or fired["cobol"] != fired["java"]:
                ok = False
                if not quiet:
                    print(f"{case['program']} {name}: faults fired differ or none fired: {fired}")
        if not quiet:
            print(f"{case['program']} {name}: {d['equal']}/{d['events']} events equal")
            for x in d["diffs"][:6]:
                print(f"   event {x['event']}: {x.get('fields', [])[:3] or (x.get('cobol'), x.get('java'))}")
        end_state = not sc.get("prefix_link") and not x6
        changed = {} if not end_state else compare_files(case, corpus, files, res.get("files", {}), java_out, name)
        if end_state:
            changed.update(compare_db2(case, res.get("db2", {}), java_out, name, clock))
        sql = compare_sql(case, sc, res, java_out)  # #4507: what Db2 answered each side
        if sql is not None:
            outputs[name]["sql"] = sql
            if sql["equal"] != sql["statements"]:
                ok = False
                if not quiet:
                    print(f"{case['program']} {name}: {sql['equal']}/{sql['statements']} SQL statements answered alike")
        if clock[0]:
            outputs[name]["clock_masked"] = clock[0]
        if undefined[0]:
            outputs[name]["undefined_commarea_fields"] = undefined[0]
        if changed:  # file updates: what the task left in a file differs
            outputs[name]["files"] = changed
            ok = False
            if not quiet:
                for base, fd in changed.items():
                    print(f"{case['program']} {name}: file {base}: {fd['equal']}/{fd['records']} records equal")
    return ok, outputs


def program_files(case: dict[str, Any], corpus: Path, facts: Any, symbols: dict[str, str]) -> list[dict[str, Any]]:
    """The files the case's programs use (the program's own, then the LINK targets'), each file once. A program
    borrowed from another corpus (`../<corpus>/...`, #11318) takes them from THAT corpus's scan (`facts(checkout,
    scan directory)`): the home corpus's scan has no lineage for it. A program the case carries (`@case/<file>`,
    #9630: a stand-in caller) is in no scan and uses none."""
    import det_port

    files: list[dict[str, Any]] = []
    for rel in [case["program_source"], *(x["program_source"] for x in case.get("programs", []))]:
        if rel.startswith("@case/"):
            continue
        owner, inside = det_port.borrowed(corpus, rel) or (corpus, rel)
        ir = facts(owner, "scan" if owner == corpus else f"scan-{owner.name}")
        have = {f["file"] for f in files}
        files += [f for f in stub_files(ir, inside, case.get("datasets"), symbols) if f["file"] not in have]
    return files


def areas_as_bytes(case: dict[str, Any], corpus: Path) -> dict[str, Any]:
    """#11318: a `layout_only` COMMAREA has no DTO, so a scenario of a LINKed case that states one passes it as the
    bytes its layout gives (`commarea_hex`): both sides get those bytes, and the area each left is compared whole. It
    is the case of a program whose DFHCOMMAREA COPYs a borrowed member: its own estate's skeleton types no COMMAREA."""
    if not (layout_only(case) and case.get("linked")):
        return case
    fields = commarea_fields(corpus, case, occurrences=True)
    enc = common.data_encoding(case)

    def as_bytes(sc: dict[str, Any]) -> dict[str, Any]:
        if sc.get("commarea") is None:
            return sc
        record = commarea_record(fields, sc["commarea"], enc)
        return {**{k: v for k, v in sc.items() if k != "commarea"}, "commarea_hex": record.hex().upper()}

    return {**case, "scenarios": [as_bytes(sc) for sc in case["scenarios"]]}


def run_case(case: dict[str, Any], corpus: Path, work: Path, port: bool = True, port_dir: Path | None = None,
             cobol_only: bool = False, sql_faults: str = "auto", facades: bool = False,
             one_jvm: bool = False, java_files: dict[str, bytes] | None = None,
             java_db2: dict[str, Any] | None = None, java_ims: dict[str, Any] | None = None) -> int:  # fmt: skip
    """A CICS case end to end: facts -> stub files, the COBOL tasks, the Java tasks, the report.

    #4449: `facades` (with a port) runs the java-facade side too -- every scenario again, entered through the
    program's deployed entry point -- and the case is proven only when both sides are (report `facade`)."""
    import json

    import equivalence_cache

    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir

    symbols = install_symbols(case.get("install_symbols"))  # #5089: stated, never guessed

    @functools.lru_cache(maxsize=None)
    def facts(owner: Path, scan: str) -> Any:
        return load_galaxy_ir(equivalence_cache.scan_db(owner, work / scan))  # (once per corpus and engine)

    files = program_files(case, corpus, facts, symbols)
    case = with_program_id(case, common.program_file(case, corpus))
    case = equivalence_inputs.prepare_cics_case(case, corpus, files)  # #3804: generated files and scenarios
    case = areas_as_bytes(case, corpus)  # #11318 / #4510: encode hand-written and generated layout_only COMMAREAs
    # #4173: SQL faults -- `auto` adds a task per SQL statement the tasks executed (enumerated_sql_faults), each run
    # on both sides; `declared` runs only the scenarios' own sql_faults; `none` drops those too
    if sql_faults == "none":
        case = {**case, "scenarios": [{**sc, "sql_faults": []} for sc in case["scenarios"]]}
    with common.phase("cobol_cics"):  # #5882
        cobol = run_cobol_cics(case, corpus, work / "cobol", files)
    if case.get("db2") and sql_faults == "auto":
        derived = enumerated_sql_faults(case, work / "cobol")
        if derived:
            ran = frozenset(sc["name"] for sc in case["scenarios"])  # #5882: run once, in the first pass
            case = {**case, "scenarios": [*case["scenarios"], *derived]}
            with common.phase("cobol_cics_sql_faults"):  # only the derived fault tasks
                cobol = run_cobol_cics(case, corpus, work / "cobol", files, keep=ran)
    refused = json.loads((work / "cobol" / "refused.json").read_text(encoding="utf-8"))
    for name, why in refused.items():
        print(f"{case['program']} {name}: not run -- {why}")
    case = {**case, "scenarios": [sc for sc in case["scenarios"] if sc["name"] not in refused]}
    if cobol_only:
        for name, res in cobol.items():
            print(f"{name}: " + "; ".join(res["events"]))
        return 0
    try:
        facade: dict[str, Any] | None = {} if facades and port else None
        with common.phase("java_cics"):  # #5882: holds java_generate and java_maven
            java = run_java_cics(
                case,
                corpus,
                work / "java",
                work / "cobol",
                files,
                port,
                port_dir,
                facade,
                one_jvm,
                java_files,
                java_db2,
                java_ims,
            )
    except RuntimeError as e:  # the port does not compile, or its run fails: the loop's feedback, not a crash
        common.write_java_failure(case, work, str(e))
        return 1
    for sc in [x for x in case["scenarios"] if x.get("derived")]:  # #4173: a fault task that reached a named hole
        hole = work / "java" / "out" / f"{sc['name']}.hole"
        if hole.is_file():
            said = hole.read_text(encoding="utf-8")
            refused[sc["name"]] = (
                said if "no SQL fault hook" in said else f"the port reaches a named hole on this path ({said})"
            )
            print(f"{case['program']} {sc['name']}: not judged -- {refused[sc['name']]}")
    case = {**case, "scenarios": [sc for sc in case["scenarios"] if sc["name"] not in refused]}
    if len(cobol) != len(case["scenarios"]) and str(work / "cobol") in RECOVER:  # coverage of the judged tasks only
        RECOVER[str(work / "cobol")]([sc["name"] for sc in case["scenarios"]])
    cobol = {k: v for k, v in cobol.items() if k not in refused}
    report: dict[str, Any] = {"case": case["name"], "program": case["program"], "kind": "cics", "files": files,
                              "java": "ported" if port else "generated", "outputs": {},
                              "refused": refused}  # fmt: skip
    import equivalence_java as ej

    linked = work / "java" / ej.LINKED_FILE
    if linked.is_file():  # #4188: where each LINKed program's Java came from
        report["linked_programs"] = json.loads(linked.read_text(encoding="utf-8"))
    case = with_exact_bytes(case, work / "java")  # #7955: only a det port records every byte
    ok, report["outputs"] = evaluate_cics_outputs(
        case, corpus, work / "cobol", work / "java" / "out", files, cobol, java
    )
    report["proven"] = ok
    if (case.get("db2") or {}).get("seed") == "@generate":  # #4507: the rows each table started every task with
        rows, _ = equivalence_db2.generate_rows(case, corpus)
        report["db2_generated"] = {t: sum(1 for x, _ in rows if x == t) for t in dict.fromkeys(x for x, _ in rows)}
    if facade is not None:  # #4449: proven through runTask AND through the deployed entry points
        report["facade"] = judge_facade(case, corpus, files, cobol, facade, refused, work / "cobol")
        report["proven"] = ok and report["facade"]["proven"]
    report["oracle"] = equivalence_oracle.for_case(case)  # #4309: which GnuCOBOL produced the expected outputs
    report["feedback"] = feedback_md(case, report) if not report["proven"] else ""
    covered = work / "cobol" / "coverage.json"  # #4023
    report["coverage"] = json.loads(covered.read_text(encoding="utf-8")) if covered.is_file() else None
    if report["coverage"] and "error" in report["coverage"]:
        report["coverage"] = None
    (work / "report.json").write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    (work / "report.md").write_text(report_markdown(case, report), encoding="utf-8")
    if report["coverage"]:
        print(f"{case['program']} COBOL coverage: {cov.headline(report['coverage'], len(cobol), ok, 'scenario')}")
    print(f"report: {work / 'report.json'}")
    return 0 if report["proven"] else 1
