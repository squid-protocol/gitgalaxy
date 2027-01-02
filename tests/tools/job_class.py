#!/usr/bin/env python3
"""Build or operating: which JCL jobs the system ladder's S1-S4 rungs count (#10208 step 0, epic #8888).

An estate's JCL mixes jobs that build or set up the application (compile, link, Db2 bind and DDL, CICS resource
definition, dataset allocation, security) with jobs that run it (batch over business data). Only the second kind is
worth proving at S1-S4, so the S ladder's denominator is the OPERATING jobs; S0 keeps counting every job. This module
sorts every job in the S1 census (`s1_wired.census_jobs`, the same count as `estate_size.jcl_jobs`) into one of:

  operating     a step runs business work: a program whose source is in the estate (run directly, through IMS
                DFSRRC00 or a Db2 `RUN PROGRAM`), or a sort. A job that also compiles / binds / allocates is still
                operating and its record says `mixed`. A job with no business step whose work is data utilities
                (IEBGENER / ICEGENER / IDCAMS REPRO, Db2 DML through DSNTEP2 / DSNTIAD, DSNTIAUL unload, FTP), with
                at most setup steps beside them, is operating too: it loads or moves data.
  build         no business step, no step this rule cannot read, and at least one code-build step (`CODE`, a Db2
                BIND, an IBM build proc) or setup step (`SETUP`, an IDCAMS that only DEFINEs / DELETEs, Db2 DDL or
                GRANT, RACF commands). A data utility in a job with a code-build step copies build output (a link
                deck, a map), so that job is build.
  (build also holds environment lifecycle, #11321: a job whose only steps start or stop a region or server, a console
  START / STOP, or drive test traffic. It brings the runtime up or down and touches no business data. Since #11320 this
  also holds SDSF `CEMT SET FIL` open / close lines and a wait step (COBSWAIT).)
  unclassified  a step this rule cannot read (a program that is neither named here nor in the estate, a proc not in
                the estate, a TSO step whose SYSTSIN is not in-stream or runs a REXX / CLIST, a Db2 runner whose
                SQL is not in-stream) and no business step to decide the job; or a job whose steps are all neutral
                (display, wait). Unclassified is its
                own number and is never folded into either side.

A TSO step that runs `%TXT2PDF` (REXX not in the estate, `REXX_DATA`) is a data step: it converts a data set to PDF.

Named by reading the source (#11321): REXXREPL (zECS's `Source/REXXREPL.exec`) replaces @tokens@ in an install template,
so a TSO step that EXECs it, with the member in the estate, is a code-build step; OGETX / OPUTX (the DBB ISPF Git client)
copy a Git clone to or from PDS libraries, a library copy like IEBCOPY; BPXBATCH counts only for a chmod / chown.

A SYSTSIN / SYSIN deck coded as `LIB(MEMBER)` is read from the estate's control member of that name (`.ctl`, `.cntl`
or `.sysin`, block comments dropped), as a deck coded in-stream would be (#11320: CardDemo's CREADB2 runs DSN FREE,
DSNTIAD DDL and DSNTEP4 inserts from `app/app-transaction-type-db2/ctl`). A member the estate does not ship stays unread.

A step that calls a proc is classified through the proc's steps. Procs are found among the estate's in-stream and
cataloged procs (`job_flow` rows with `in_proc`), by PROC label and, for a cataloged proc, by member name (a job
calls a cataloged proc by its member name). `PGM=&X` is resolved from the call's values, then the PROC defaults.
Procs IBM ships (`IBM_BUILD_PROCS`) are named here because their source is in no estate.

Beside the jobs, `Result` lists the JCL the job census does not count, so a reader sees what is left out: files
with a JOB card under another extension (templates), step-only fragments (a JCL-extension file with statements but no
JOB or PROC card, e.g. CBSA's per-program compile members), and JCL-extension files with no `//` statement at all.

Not covered: a program is "in the estate" by file name only (any non-hidden file whose stem is the program name,
outside JCL, docs and images); only in-stream SYSTSIN / SYSIN decks are read; JCLLIB order is not followed (the
first proc found by name wins).

    python tests/tools/job_class.py CORPORA [--estate NAME ...] [--json OUT] [--write]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(REPO))  # before any gitgalaxy import: a shared venv may install another checkout
sys.path.insert(0, str(TOOLS))

import s1_wired  # noqa: E402

RECORD = REPO / "tests" / "fixtures" / "job_class.json"
FORMAT = "job-class/1"
CLASSES = ("operating", "build", "unclassified")
ESTATES = (
    "aws-mainframe-modernization-carddemo",
    "cics-async-api-credit-card-application-example",
    "cics-banking-sample-application-cbsa",
    "cics-genapp",
    "dbb-mortgage-application",
    "example-health-apis",
    "zecs",
)

# Step verdicts. A job takes its class from them as `classify_job` says.
BUSINESS, CODE_STEP, SETUP_STEP, DATA, UNKNOWN, NEUTRAL = "business", "code", "setup", "data", "unknown", "neutral"
ENV = "environment"  # starts / stops the runtime or drives test traffic: no business data, so a job of only these is build

CODE: dict[str, str] = {
    "IGYCRCTL": "Enterprise COBOL compiler",
    "ASMA90": "High Level Assembler",
    "DFHECP1$": "CICS command translator (COBOL)",
    "DFHEAP1$": "CICS command translator (assembler)",
    "DSNHPC": "Db2 precompiler",
    "IEWL": "binder (link-edit)",
    "HEWL": "binder (link-edit)",
    "IEWBLINK": "binder (link-edit)",
    "DFHLS2WS": "CICS web services assistant (language structure to WSDL)",
    "DFHWS2LS": "CICS web services assistant (WSDL to language structure)",
    "DFHCSDUP": "CICS CSD resource definition",
    "EYU9XDUT": "CICSPlex SM data repository setup",
    "IEBCOPY": "library member copy (load / source libraries)",
}
# A REXX the estate ships (source read, #11321): it rewrites a template member, replacing @token@ words with values from
# the STRINGS DD, and writes the result to OUTPUT. It generates JCL / CSD / IDCAMS text for the install: a build step.
REXX_BUILD: dict[str, str] = {
    "REXXREPL": "install template customization (REXX replaces @tokens@ in a JCL / CSD / IDCAMS member)",
}
SETUP: dict[str, str] = {
    "IEFBR14": "allocation / deletion only (the DD dispositions do the work)",
}
IBM_BUILD_PROCS: dict[str, str] = {
    "DFHYITVL": "CICS-supplied translate / compile / link proc (COBOL)",
    "DFHEITAL": "CICS-supplied translate / assemble / link proc",
    "DFHLS2WS": "CICS-supplied web services assistant proc (language structure to WSDL)",
    "DFHWS2LS": "CICS-supplied web services assistant proc (WSDL to language structure)",
    "EYUJXBTP": "CICSPlex SM batched repository update proc (DEFINE CICSPLEX / REGION, from SEYUPROC)",
}
BUSINESS_UTILS: dict[str, str] = {
    "SORT": "sort", "ICEMAN": "sort", "DFSORT": "sort", "SYNCSORT": "sort", "ICETOOL": "sort (ICETOOL)",
}  # fmt: skip
DATA_UTILS: dict[str, str] = {
    "IEBGENER": "sequential copy",
    "ICEGENER": "sequential copy",
    "IDCAMS": "VSAM data (REPRO / PRINT / EXPORT / IMPORT)",
    "FTP": "file transfer",
}
NEUTRAL_UTILS: dict[str, str] = {
    "SDSF": "operator display",
}
# A wait step paces a batch stream and reads no data (#11320: CardDemo's WAITSTEP runs COBSWAIT, which only waits): a job
# of nothing else brings nothing up or down, but it is not business work, so it is build like the other lifecycle steps.
WAIT_PROGRAMS: dict[str, str] = {
    "COBSWAIT": "wait step between jobs (reads no data)",
}
# SDSF `/F region,'CEMT SET FIL(x) OPE|CLO|ENA|DIS'` console lines (#11320: CardDemo OPENFIL / CLOSEFIL): they open or close
# a region's file definitions so a batch job can use the data sets. Region control, not data processing.
_CEMT_FILES = re.compile(r"^\s*/?F\s+\S+?,\s*'CEMT\s+SET\s+FIL\([^)]*\)\s+(?:OPE|CLO|ENA|DIS)[A-Z]*\s*'\s*$", re.I)
# A REXX exec that is not in the estate but whose job is known, run by `%NAME` under the TSO monitor (#11320). It reads
# the data set named on its INDD and writes a converted copy: data moved, never business rules.
REXX_DATA: dict[str, str] = {
    "TXT2PDF": "TXT2PDF REXX (not in the estate) converts a text data set to PDF",
}
# Environment lifecycle and test traffic (#11321): no business step and no business data, so a job of only these is
# build (it brings the runtime up or down, or exercises it), never operating and never left unclassified.
ENV_UTILS: dict[str, str] = {
    "DFHSIP": "starts a CICS region (a started task, not batch)",
    "EYU9XECS": "starts a CICSPlex SM CMAS (a started task, not batch)",
    "DFHNCMN": "starts a CICS named counter server",
    "DFHXQMN": "starts a CICS shared temporary storage server",
    "ITPENTER": "IBM Workload Simulator (test traffic)",
    "ITPLL": "IBM Workload Simulator (test traffic)",
    "ITPSTL": "IBM Workload Simulator (test traffic)",
}
# BPXBATCH runs a shell command: only a permission change is read (the PARM is in the JCL), anything else stays unknown.
_BPX_PERM = re.compile(r"^\s*(?:SH\s+)?(?:/bin/)?(?:chmod|chown|chgrp)\b", re.I)
CONTROL_EXT = frozenset({".ctl", ".cntl", ".sysin"})
IMS = frozenset({"DFSRRC00"})
TSO = frozenset({"IKJEFT01", "IKJEFT1A", "IKJEFT1B"})
SQL_RUNNERS = frozenset({"DSNTEP2", "DSNTEP4", "DSNTIAD"})  # IBM's dynamic-SQL samples: classified by their SQL
SQL_UNLOAD = frozenset({"DSNTIAUL"})
SOURCE_SKIP = frozenset(
    {".jcl", ".proc", ".prc", ".md", ".txt", ".png", ".jpg", ".gif", ".pdf", ".json", ".yml", ".yaml"}
)

_RUN = re.compile(r"\bRUN\s+PROG(?:RAM)?\s*\(\s*([A-Z0-9#@$]+)", re.I)
_BIND = re.compile(r"^\s*(?:BIND|REBIND|FREE)\s+(?:PLAN|PACKAGE)\b", re.I | re.M)
_RACF = re.compile(r"^\s*(?:ADDUSER|ALTUSER|DELUSER|ADDGROUP|CONNECT|REMOVE|RDEFINE|RALTER|PERMIT|SETROPTS|ADDSD)\b",
                   re.I | re.M)  # fmt: skip
_OCOPY = re.compile(r"^\s*(?:OGETX?|OPUTX?)\b", re.I | re.M)  # ISPF Git client: copy USS files to / from PDS libraries
_EXEC_MEMBER = re.compile(r"^\s*EXEC\s+'[^']*\(([A-Z0-9#@$]+)\)'", re.I | re.M)
_CONSOLE = re.compile(r"^\s*CONSOLE\b.*\bSYSCMD\b", re.I | re.S)
_REXX = re.compile(r"^\s*(?:EXEC\s|%)", re.I | re.M)
_PCT_EXEC = re.compile(r"^\s*%([A-Z0-9#@$]+)", re.I | re.M)
_MEMBER = re.compile(r"\(([A-Z0-9#@$]{1,8})\)\s*$", re.I)
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_SQL_DML = re.compile(r"^\s*(?:INSERT|UPDATE|DELETE|SELECT|MERGE|TRUNCATE|LOAD)\b", re.I | re.M)
_SQL_DDL = re.compile(r"^\s*(?:CREATE|DROP|ALTER|GRANT|REVOKE|COMMENT|LABEL|RENAME)\b", re.I | re.M)
_IDCAMS_DATA = re.compile(r"^\s*(?:REPRO|PRINT|EXPORT|IMPORT)\b", re.I | re.M)
_IDCAMS_ANY = re.compile(
    r"^\s*(?:DEFINE|DELETE|ALTER|LISTCAT|REPRO|PRINT|EXPORT|IMPORT|VERIFY|BLDINDEX)\b", re.I | re.M
)
_JOB_CARD = re.compile(r"^//[A-Z0-9#@$]{1,8}\s+JOB\b", re.M)
_PROC_CARD = re.compile(r"^//[A-Z0-9#@$]{1,8}\s+PROC\b", re.M)


@dataclass
class Step:
    name: str
    program: str = ""  # PGM= (after symbol substitution), "" for a proc call
    proc: str = ""
    verdict: str = UNKNOWN
    reason: str = ""
    runs: tuple[str, ...] = ()  # the programs the step runs: PGM=, or what IKJEFT01 / the IMS region is told to run


@dataclass
class JobClass:
    file: str
    job: str
    ordinal: int  # 0-based position among the file's censused jobs, as s1_wired.JobS1.ordinal
    cls: str = "unclassified"
    mixed: bool = False
    reason: str = ""
    steps: list[Step] = field(default_factory=list)


@dataclass
class _Def:
    """One step as written (job level or inside a proc), with the in-stream control decks that follow it."""

    name: str
    program: str
    proc: str
    symbols: dict[str, str]
    parm: str = ""
    instream: dict[str, str] = field(default_factory=dict)


def control_members(root: Path) -> dict[str, str]:
    """Upper-case member name -> deck text (block comments dropped) for the estate's control-statement files."""
    from gitgalaxy.core.source_text import read_source

    return {
        p.stem.upper(): _BLOCK_COMMENT.sub("", read_source(p).text)
        for p in sorted(root.rglob("*"))
        if p.is_file()
        and p.suffix.lower() in CONTROL_EXT
        and not any(part.startswith(".") for part in p.relative_to(root).parts[:-1])
    }


def _members(root: Path) -> list[Path]:
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and p.suffix.lower() in s1_wired.JCL_EXT
        and not any(part.startswith(".") for part in p.relative_to(root).parts[:-1])
    )


def _symbols(row: dict[str, Any]) -> dict[str, str]:
    """The PROC statement's defaults, overridden by the values the EXEC passes (`job_flow` STEP `symbols`)."""
    out: dict[str, str] = {}
    for scope in ("defaults", "call"):
        out.update({k.upper(): str(v) for k, v in ((row.get("symbols") or {}).get(scope) or {}).items()})
    return out


def read_estate(root: Path) -> tuple[list[tuple[str, str, list[_Def]]], dict[str, list[_Def]]]:
    """(file, job, job-level steps) for every JOB with a step, in census order, and the estate's procs by name.

    A proc is indexed by its PROC label and, in a cataloged proc member (no JOB card), also by the member's name:
    `//X EXEC BUILDBAT` finds the member BUILDBAT whatever its PROC statement is labelled."""
    from gitgalaxy.core import job_flow
    from gitgalaxy.core.source_text import read_source

    ctl = control_members(root)
    jobs: list[tuple[str, str, list[_Def]]] = []
    procs: dict[str, list[_Def]] = {}
    by_member: dict[str, list[_Def]] = {}
    for f in _members(root):
        rel = f.relative_to(root).as_posix()
        current: tuple[str, list[_Def]] | None = None
        last: dict[str | None, _Def] = {}
        file_steps: list[_Def] = []
        had_job = False
        for r in [*job_flow.jcl_job_flow(read_source(f).text), {"kind": "JOB", "_end": True}]:
            kind, in_proc = r["kind"], r.get("in_proc")
            if kind == "JOB":
                if current is not None and current[1]:
                    jobs.append((rel, current[0], current[1]))
                had_job = had_job or "_end" not in r
                current = (r.get("name") or "", [])
            elif kind == "STEP":
                d = _Def(r.get("step_name") or "", (r.get("program") or "").upper(), (r.get("proc") or "").upper(),
                         _symbols(r), r.get("parm") or "")  # fmt: skip
                last[in_proc] = d
                file_steps.append(d)
                if in_proc:
                    procs.setdefault(in_proc.upper(), []).append(d)
                elif current is not None:
                    current[1].append(d)
            elif kind == "DD" and in_proc in last and r.get("dd_name") and r.get("step_name") == last[in_proc].name:
                m = _MEMBER.search(r.get("dsn") or "")
                if m and m.group(1).upper() in ctl:  # a deck coded as LIB(MEMBER), shipped by the estate
                    last[in_proc].instream.setdefault(r["dd_name"].upper(), ctl[m.group(1).upper()])
            elif kind == "INSTREAM" and in_proc in last and r.get("dd_name"):
                last[in_proc].instream[r["dd_name"].upper()] = r.get("instream") or ""
        if not had_job and file_steps:
            by_member.setdefault(f.stem.upper(), file_steps)
    for name, body in by_member.items():
        procs.setdefault(name, body)
    return jobs, procs


def program_names(root: Path) -> frozenset[str]:
    """Upper-case stems of every non-hidden file that could be program source (not JCL, docs or images)."""
    return frozenset(
        p.stem.upper()
        for p in root.rglob("*")
        if p.is_file()
        and p.suffix.lower() not in SOURCE_SKIP
        and not any(part.startswith(".") for part in p.relative_to(root).parts)
    )


def _subst(value: str, symbols: dict[str, str]) -> str:
    if not value.startswith("&"):
        return value
    return symbols.get(value.lstrip("&").rstrip(".").upper(), value).upper()


def _sql(deck: str | None, runner: str) -> tuple[str, str]:
    if deck is None:
        return UNKNOWN, f"Db2 {runner}: SQL (SYSIN) is not in-stream"
    if not deck.strip():
        return NEUTRAL, f"Db2 {runner} with an empty SQL deck"
    if _SQL_DML.search(deck):
        return DATA, f"Db2 DML through {runner}"
    if _SQL_DDL.search(deck):
        return SETUP_STEP, f"Db2 DDL / GRANT through {runner}"
    return UNKNOWN, f"Db2 {runner}: SQL has no DDL or DML this rule reads"


def _tso(d: _Def, program: str, programs: frozenset[str]) -> tuple[str, str]:
    deck = d.instream.get("SYSTSIN")
    if deck is None:
        return UNKNOWN, f"{program}: SYSTSIN is not in-stream"
    verdicts = []
    for run in dict.fromkeys(r.upper() for r in _RUN.findall(deck)):
        if run in programs:
            verdicts.append((BUSINESS, f"Db2 RUN PROGRAM({run}), source in the estate"))
        elif run in SQL_RUNNERS:
            verdicts.append(_sql(d.instream.get("SYSIN"), run))
        elif run in SQL_UNLOAD:
            verdicts.append((DATA, f"Db2 unload ({run})"))
        else:
            verdicts.append((UNKNOWN, f"Db2 RUN PROGRAM({run}) is neither named here nor in the estate"))
    if _BIND.search(deck):
        verdicts.append((CODE_STEP, "Db2 BIND / FREE"))
    if _RACF.search(deck):
        verdicts.append((SETUP_STEP, "RACF security definitions"))
    if _OCOPY.search(deck):
        verdicts.append((CODE_STEP, "library member copy between a Git clone and PDS libraries (OGETX / OPUTX)"))
    verdicts.extend(
        (CODE_STEP, f"{m}: {REXX_BUILD[m]}")
        for m in dict.fromkeys(x.upper() for x in _EXEC_MEMBER.findall(deck))
        if m in REXX_BUILD and m in programs
    )
    verdicts.extend(
        (DATA, REXX_DATA[m]) for m in dict.fromkeys(x.upper() for x in _PCT_EXEC.findall(deck)) if m in REXX_DATA
    )
    if not verdicts and _CONSOLE.search(deck):
        verdicts.append((ENV, "operator command (start / stop a region or server)"))
    if not verdicts and _REXX.search(deck):
        verdicts.append((UNKNOWN, f"{program} runs a REXX / CLIST; what it does is not read"))
    if not verdicts:
        return UNKNOWN, f"{program}: SYSTSIN has no RUN PROGRAM, BIND, RACF or operator command"
    order = (BUSINESS, UNKNOWN, DATA, CODE_STEP, SETUP_STEP, ENV, NEUTRAL)
    return min(verdicts, key=lambda v: order.index(v[0]))


def programs_run(d: _Def, program: str) -> tuple[str, ...]:
    """The program a PGM= step names and, behind the TSO monitor or an IMS region, every program it hands control to."""
    if program in TSO:
        deck = d.instream.get("SYSTSIN") or ""
        pct = (m.upper() for m in _PCT_EXEC.findall(deck) if m.upper() in REXX_DATA)
        return (program, *(r.upper() for r in _RUN.findall(deck)), *pct)
    if program in IMS:
        return (program, *(x.strip().strip("'").upper() for x in d.parm.split(",")[1:2]))
    return (program,)


def classify_program(d: _Def, program: str, programs: frozenset[str]) -> tuple[str, str]:
    """(verdict, reason) for one PGM= step."""
    if program in CODE:
        return CODE_STEP, CODE[program]
    if program in SETUP:
        return SETUP_STEP, SETUP[program]
    if program in BUSINESS_UTILS:
        return BUSINESS, BUSINESS_UTILS[program]
    if program in TSO:
        return _tso(d, program, programs)
    if program in IMS:
        parts = [x.strip().strip("'").upper() for x in d.parm.split(",")]
        app = parts[1] if len(parts) > 1 else ""
        if app in programs:
            return BUSINESS, f"IMS region runs {app}, source in the estate"
        if app.startswith("DFS"):
            return DATA, f"IMS utility {app} (database unload / reload)"
        return UNKNOWN, f"IMS region runs {app or 'an unnamed program'}, not in the estate"
    if program == "IDCAMS":
        deck = d.instream.get("SYSIN")
        if deck is not None and _IDCAMS_ANY.search(deck) and not _IDCAMS_DATA.search(deck):
            return SETUP_STEP, "IDCAMS DEFINE / DELETE only (allocation)"
        return DATA, DATA_UTILS[program] + ("" if deck is not None else "; SYSIN not in-stream")
    if program in DATA_UTILS:
        return DATA, DATA_UTILS[program]
    if program == "SDSF":
        lines = [x for x in (d.instream.get("ISFIN") or "").splitlines() if x.strip()]
        if lines and all(_CEMT_FILES.match(x) for x in lines):
            return ENV, "SDSF console commands open or close CICS files (CEMT SET FIL)"
    if program in WAIT_PROGRAMS:
        return ENV, WAIT_PROGRAMS[program]
    if program in NEUTRAL_UTILS:
        return NEUTRAL, NEUTRAL_UTILS[program]
    if program in ENV_UTILS:
        return ENV, ENV_UTILS[program]
    if program == "BPXBATCH" and _BPX_PERM.search(d.parm.replace("'", "").replace("+", "").strip()):
        return SETUP_STEP, "BPXBATCH shell command changes file permissions (chmod / chown)"
    if program in programs:
        return BUSINESS, f"program {program}, source in the estate"
    return UNKNOWN, f"program {program} is neither named here nor in the estate"


def _expand(d: _Def, procs: dict[str, list[_Def]], programs: frozenset[str], symbols: dict[str, str],
            depth: int = 0) -> list[Step]:  # fmt: skip
    if d.proc:
        if d.proc in IBM_BUILD_PROCS:
            return [Step(d.name, "", d.proc, CODE_STEP, IBM_BUILD_PROCS[d.proc])]
        body = procs.get(d.proc)
        if body is None or depth > 8:
            return [Step(d.name, "", d.proc, UNKNOWN, f"proc {d.proc} is not in the estate")]
        call = {**symbols, **d.symbols}
        return [s for b in body for s in _expand(b, procs, programs, {**b.symbols, **call}, depth + 1)]
    program = _subst(d.program, {**d.symbols, **symbols})
    if program.startswith("&"):
        return [Step(d.name, program, "", UNKNOWN, f"PGM={program} has no value")]
    verdict, reason = classify_program(d, program, programs)
    return [Step(d.name, program, "", verdict, reason, programs_run(d, program))]


def classify_job(steps: list[Step]) -> tuple[str, bool, str]:
    """(class, mixed, reason) from the step verdicts; the rule is the module docstring's."""
    v = Counter(s.verdict for s in steps)

    def first(verdict: str) -> str:
        return next(s.reason for s in steps if s.verdict == verdict)

    if v[BUSINESS]:
        return "operating", bool(v[CODE_STEP] or v[SETUP_STEP]), first(BUSINESS)
    if v[UNKNOWN]:
        return "unclassified", False, first(UNKNOWN)
    if v[DATA] and not v[CODE_STEP]:
        return "operating", False, f"loads or moves data: {first(DATA)}"
    if v[CODE_STEP]:
        return "build", False, first(CODE_STEP) + (" (its data utilities copy build output)" if v[DATA] else "")
    if v[SETUP_STEP]:
        return "build", False, f"setup only: {first(SETUP_STEP)}"
    if v[ENV]:
        return "build", False, f"environment lifecycle or test traffic, no business data: {first(ENV)}"
    return "unclassified", False, f"only neutral steps: {first(NEUTRAL)}" if v[NEUTRAL] else "no steps"


# JCL-extension files with no `//` statement, each settled by reading the file (#11321). Keyed by estate, then by the
# estate-relative path. Not JCL at all, so no job: they stay out of the census and out of the S ladder's denominator.
JCL_EXT_NOT_JCL: dict[str, dict[str, str]] = {
    "cics-banking-sample-application-cbsa": {
        "etc/install/base/installjcl/DFH$SIP1.jcl": (
            "CICS system initialization table overrides (SIT parameters such as APPLID=, GRPLIST=, START=): "
            "keyword=value lines with sequence numbers, read by a CICS region's SYSIN, not a job stream"
        ),
    },
    "example-health-apis": {
        "HCAZ_Source/IBMUSER.ZMOBILE.JCL/LINKPARM.jcl": (
            "one linkage-editor control statement (INCLUDE SYSLIB(DSNCLI)), 24 bytes: input to a link step "
            "that another member runs, so it is neither a job nor a step fragment"
        ),
    },
}


@dataclass
class Result:
    estate: str
    jobs: list[JobClass]
    jcl_elsewhere: list[str] = field(default_factory=list)  # files with a JOB card outside the JCL extensions
    jcl_fragments: list[str] = field(default_factory=list)  # JCL-extension files with statements, no JOB / PROC card
    jcl_ext_without_jcl: list[str] = field(default_factory=list)  # JCL-extension files with no `//` statement

    def counts(self) -> dict[str, Any]:
        by = Counter(j.cls for j in self.jobs)
        return {
            "jobs": len(self.jobs),
            **{c: by[c] for c in CLASSES},
            "mixed": sum(1 for j in self.jobs if j.mixed),
            "jcl_elsewhere": len(self.jcl_elsewhere),
            "jcl_fragments": len(self.jcl_fragments),
            "jcl_ext_without_jcl": len(self.jcl_ext_without_jcl),
        }


def _side_census(root: Path) -> tuple[list[str], list[str], list[str]]:
    """JCL the job census does not count: JOB cards under other extensions, step-only fragments, empty members."""
    from gitgalaxy.core.source_text import read_source

    elsewhere: list[str] = []
    fragments: list[str] = []
    empty: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or any(part.startswith(".") for part in p.relative_to(root).parts[:-1]):
            continue
        try:
            text = read_source(p).text if p.stat().st_size < 2_000_000 else ""
        except (OSError, ValueError):
            continue
        rel = p.relative_to(root).as_posix()
        if p.suffix.lower() in s1_wired.JCL_EXT:
            if not re.search(r"^//", text, re.M):
                empty.append(rel)
            elif not _JOB_CARD.search(text) and not _PROC_CARD.search(text):
                fragments.append(rel)
        elif _JOB_CARD.search(text):
            elsewhere.append(rel)
    return elsewhere, fragments, empty


def measure_estate(root: Path, estate: str) -> Result:
    jobs, procs = read_estate(root)
    census = s1_wired.census_jobs(root)
    if [(f, j) for f, j, _ in jobs] != census:
        raise s1_wired.CensusMismatch(f"{estate}: {len(jobs)} jobs read, census {len(census)}")
    programs = program_names(root)
    out: list[JobClass] = []
    seen: Counter[str] = Counter()
    for f, job, defs in jobs:
        steps = [s for d in defs for s in _expand(d, procs, programs, d.symbols)]
        cls, mixed, reason = classify_job(steps)
        out.append(JobClass(f, job, seen[f], cls, mixed, reason, steps))
        seen[f] += 1
    return Result(estate, out, *_side_census(root))


def _app_rows(r: Result) -> dict[str, dict[str, Any]]:
    """The level estate's counts and operating jobs per level app (#12901): what each app's S row is counted over."""
    out = {}
    for app in sorted({s1_wired.app_of(j.file) for j in r.jobs}):
        jobs, elsewhere, fragments, empty = (
            [x for x in xs if s1_wired.app_of(x if isinstance(x, str) else x.file) == app]
            for xs in (r.jobs, r.jcl_elsewhere, r.jcl_fragments, r.jcl_ext_without_jcl)
        )
        part = Result(r.estate, jobs, elsewhere, fragments, empty)
        out[app] = {"counts": part.counts(), "operating_keys": _operating_keys(part)}
    return out


def _operating_keys(r: Result) -> dict[str, str]:
    return {f"{j.file}#{j.ordinal}": j.job for j in r.jobs if j.cls == "operating"}


def fixture_payload(results: list[Result]) -> dict[str, Any]:
    return {
        "format": FORMAT,
        "rule": "tests/tools/job_class.py (module docstring)",
        "estates": {
            r.estate: {
                "counts": r.counts(),
                "operating_jobs": sorted(j.job for j in r.jobs if j.cls == "operating"),
                # file#ordinal -> job name, the same key s1_wired.py records: names repeat across files, keys do not
                "operating_keys": _operating_keys(r),
                "unclassified": [
                    {"file": j.file, "job": j.job, "reason": j.reason} for j in r.jobs if j.cls == "unclassified"
                ],
                "jcl_elsewhere": r.jcl_elsewhere,
                "jcl_ext_without_jcl": r.jcl_ext_without_jcl,
                # the named reason each such file is not a job; "" would mean it is still unsettled
                "jcl_ext_settled": {f: JCL_EXT_NOT_JCL.get(r.estate, {}).get(f, "") for f in r.jcl_ext_without_jcl},
                **({"apps": _app_rows(r)} if r.estate == s1_wired.LEVEL_ESTATE else {}),
            }
            for r in results
        },
    }


def load(path: Path = RECORD) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("estates", {})


def render(results: list[Result]) -> str:
    head = (
        "| estate | jobs | build | operating (mixed) | unclassified | JOB cards under other extensions "
        "| step-only fragments | JCL-ext files with no `//` |"
    )
    rows = [head, "|---|---|---|---|---|---|---|---|"]
    for r in results:
        c = r.counts()
        rows.append(f"| {r.estate} | {c['jobs']} | {c['build']} | {c['operating']} ({c['mixed']}) | "
                    f"{c['unclassified']} | {c['jcl_elsewhere']} | {c['jcl_fragments']} | {c['jcl_ext_without_jcl']} |")  # fmt: skip
    return "\n".join(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("corpora", type=Path)
    ap.add_argument("--estate", action="append", help="default: every training estate and the level estate")
    ap.add_argument("--json", type=Path, help="write the per-job records here")
    ap.add_argument("--write", action="store_true", help=f"rewrite {RECORD.relative_to(REPO)}")
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="job-class-") as tmp:
        roots = {e: s1_wired.estate_dir(args.corpora, e, Path(tmp)) for e in args.estate or s1_wired.RECORDED}
        results = [measure_estate(root, e) for e, root in roots.items() if root]
    print(render(results))
    if args.json:
        args.json.write_text(json.dumps([{"estate": r.estate, "jobs": [asdict(j) for j in r.jobs]} for r in results],
                                        indent=1) + "\n", encoding="utf-8")  # fmt: skip
    if args.write:
        RECORD.write_text(json.dumps(fixture_payload(results), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {RECORD.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
