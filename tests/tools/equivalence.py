#!/usr/bin/env python3
"""
Behavioural equivalence harness (#3624): the original COBOL and the generated Java
run on the same recorded inputs, and their outputs are diffed record by record,
field by field, decimals exact.

    python tests/tools/equivalence.py run <case> [--keep DIR]
    python tests/tools/equivalence.py list

A CASE (tests/equivalence/<case>/case.json) names a corpus program, the datasets it
reads and writes (per DD: the corpus data file, record length, VSAM keys, the
copybook that lays the record out), the step's PARM, and the pinned clock.
A dataset's input may be `@generate` (#3804, equivalence_inputs.py): records built from
its copybook layout -- edge values per PICTURE, unique sorted keys, joins drawn from the
files they must meet -- so an estate that ships no data can be proven too.

COBOL side -- GnuCOBOL 3.x (BDB indexed files) in a container built from
tests/equivalence/gnucobol.Dockerfile. Each KSDS input is loaded by a generated
loader keyed like the program's SELECT (alternate keys included); the program runs
under a generated driver that passes the JCL PARM through LINKAGE, with
COB_CURRENT_DATE pinning FUNCTION CURRENT-DATE; each output (and each KSDS the
program opens I-O) is unloaded to fixed-length records. Compiled `-std=ibm
-fsign=EBCDIC`: the corpus data is EBCDIC-style zoned (`{` = +0) in ASCII text.
#3828: the program's CBL / PROCESS cards, and a case's `"compiler_options": ["TRUNC(BIN)"]`
(the compile step's PARM; the cards override it), become cobc flags where GnuCOBOL has one
(TRUNC(BIN) -> -fnotrunc); one it cannot honour -- INTDATE(LILIAN),
NUMPROC(MIG) under a compiler before Enterprise COBOL 5 -- stops the run
(equivalence_common.compile_options); NUMPROC(PFD) runs only with a det port (#4271); TRUNC(OPT)
runs the oracle as STD, and a port without the det runtime's stop on a value past its PICTURE is
proven as STD, a declared difference in its evidence record (#4706, option_differences); ARITH(EXTEND)
likewise runs the oracle as COMPAT, stopped by name past a 30-digit intermediate in a det port. A case's
`"culture"` (e.g. {"db2_date_format": "eur"}) is the Java side's target config.

Java side -- the generated project (the refractor + cobol-to-java pipeline, target
config `h2`) with the case's hand-ported sources overlaid (the vertical slice), run
by a generated JUnit test: inputs are loaded through the entities' record codecs
into H2, the step's `runBatch(dds)` runs, outputs are dumped through the same
codecs and the DatasetResolver's files.

Diff -- per output: records paired in order (a KSDS in key order), every field of the
copybook layout compared -- numeric DISPLAY / COMP-3 / COMP as exact decimals,
everything else byte for byte. The report gives, per program, records equal /
total and every differing field.

#3821 -- one claim, many environments: `--environments turkish,thai` (or `all`, or a case's
`"environments"`) runs the Java side under each JVM default locale / time zone
(equivalence_java.ENVIRONMENTS, or `LOCALE/TZ` as written) and diffs every run against the one
COBOL run. The report says which environments and which key order the claim covers.

#3815 -- declared encodings: `--source-encoding` / a case's `"source_encoding"` (how the COBOL
sources are read; default the engine's read_source ladder) and `--data-encoding` / `"data_encoding"`
(the record bytes' code page -- inputs, generated records, outputs, the diff and the Java side's
record Charset; default Latin-1, as before). See equivalence_common.

#4023 follow-up -- fault runs: a case's `"faults"` ([{name, plan: [{dd, op, nth, status}], why}]) each run the
step once more with those FILE STATUS values injected on both sides at the same statement -- GnuCOBOL through
tests/equivalence/faults/ggfault.c (preloaded in front of libcob's file I/O), Java through the generated
CobolFiles, which a port calls once per I/O statement (the porting rules). A planned statement returns its status
instead of running. CALL 'CEE3ABD' is tests/equivalence/faults/ggabend.c, which records ABEND Unnnn; the Java
side's is CobolAbend. A run is proven when both sides abend with the same code, or neither does and RETURN-CODE and
every output are equal -- and, for a fault run, the same faults fired, at least one. `--faults all|none|NAME,...`;
the COBOL coverage (#4023) counts every run. A CICS case's scenario may carry `"faults"` too (READ conditions:
equivalence_cics.fault_lines).

#4048 follow-up -- entry runs: a batch case's `"entries"` ([{method, why}]) each run the step once more through
that no-argument method of the service (a controller's entry, executeX) instead of runBatch, compared with the
same COBOL run: the same abend, or the same RETURN-CODE -- the one an int method returns (#4342: the generated
executeX returns runBatch's), 0 for a void method that returns normally -- and every output equal. The evidence
record counts each as run by the proof (proof_reach).

#11415 -- a batch case's `"second_run"` ({inputs: {DD: path}, why}) runs the step a second time on the SAME
service instance, after the normal run: the COBOL side loads the program fresh with those inputs (each JCL step
does), the Java side reseeds its data and calls runBatch again, and the two are compared like any run. It is what
sees state a port does not restore on entry. A second input equal to the first would see less: state a first run
that ends the other way (CBTRN02C rejects, then none). The first run must not abend. Not run with a fault plan;
refused with db2, ims, mq, entries and every non-batch kind. It is part of that case's own proof, not of a job:
a job step (forged_job, or any step `equivalence_job.load_steps` loads) does not run it, and a port run by another
launcher (a plain dict of outputs, devin / thirdparty) is compared on the first run only.

A case with `"kind": "cics"` is an online program (#3754, equivalence_cics.py): its
EXEC CICS is translated to calls into a stub runtime, each scenario (COMMAREA, key
pressed, screen input) runs as one task on both sides -- the Java as a CicsTask through
the service's runTask -- and the tasks' events (SEND MAP, SEND TEXT, RETURN, XCTL, ABEND)
are compared field by field.

#4449 -- the java-facade side: a CICS case's port is proven through its deployed entry points too. The same project
runs every scenario once more, the task entered through the program's Spring facade -- handleTransaction, or
handleLink for a LINKed program (`"linked": true`), and a LINK target the case runs through its handleLink -- with
the scenario's region joined (CicsTask.join), so the facade's task IS the scenario's task. It is compared with the
same COBOL tasks, exactly as the runTask side is, and the case is proven only when both sides are (report
`facade`). `--no-facades` leaves it out (never with --record).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cobol_coverage as cov  # noqa: E402 -- #4023

# The primitives every harness module shares live in a leaf module (no cycle); re-exported here.
import equivalence_common
import equivalence_db2
import equivalence_ims
import equivalence_mq
import le_out_size
import equivalence_mvs
import equivalence_oracle
import equivalence_sql
from equivalence_common import (
    BOUND_FLAGS,  # noqa: F401 -- kept (#4449)
    CASES,
    IMAGE,
    _fixed,
    _input_path,
    _varseq_input,
    bound_violation,
    compare_sysout,
    comp5_layout_guard,
    compile_options,
    data_encoding,
    diff_records,
    diff_varseq,
    docker_build,
    java_failure_report,
    layout_fields,
    numproc_guard,
    declared_difference_records,
    declared_differences,
    option_differences,
    program_file,
    read_program,
    stage_copybooks,
    stage_zero_length_conf,
    require_ascii_runtime,
    reuse,
    run_cobol_step,
    step_reused,
    write_java_failure,
)
import codecs  # noqa: F401 -- kept (#4496)
from equivalence_common import DEFAULT_DATA_ENCODING  # noqa: F401 -- re-exported / kept (#4496)
from equivalence_common import decode_field  # noqa: F401 -- re-exported / kept (#4496)
from equivalence_common import reused  # noqa: F401 -- re-exported / kept (#4496)


# ---- COBOL side ----------------------------------------------------------------------
def _cbl(lines: list[str]) -> str:
    """Fixed-format COBOL: each line in columns 8-72 (area A at 8)."""
    out = []
    for ln in lines:
        body = ln.rstrip()
        assert len(body) <= 65, f"COBOL line too long: {body!r}"
        out.append(" " * 7 + body)
    return "\n".join(out) + "\n"


def _keyed_fd(name: str, reclen: int, keys: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
    """(SELECT lines, FD lines) of an indexed file keyed like the program's SELECT: one 01
    per key, each placing that key at its offset (the 01s implicitly redefine)."""
    sel = [f"    SELECT {name}-F ASSIGN TO {name}", "        ORGANIZATION IS INDEXED", "        ACCESS MODE IS DYNAMIC",
           f"        RECORD KEY IS {name}-K0"]  # fmt: skip
    for i, k in enumerate(keys[1:], 1):
        sel.append(f"        ALTERNATE RECORD KEY IS {name}-K{i}" + (" WITH DUPLICATES" if k.get("duplicates") else ""))
    sel[-1] += "."
    fd = [f"FD  {name}-F.", f"01  {name}-R PIC X({reclen})."]
    for i, k in enumerate(keys):
        fd.append(f"01  {name}-R{i}.")
        if k["offset"]:
            fd.append(f"    05 FILLER PIC X({k['offset']}).")
        fd.append(f"    05 {name}-K{i} PIC X({k['length']}).")
        rest = reclen - k["offset"] - k["length"]
        if rest:
            fd.append(f"    05 FILLER PIC X({rest}).")
    return sel, fd


def _varying_fd(
    name: str, reclen: int, keys: list[dict[str, Any]], bounds: tuple[int, int]
) -> tuple[list[str], list[str]]:
    """#11410: `_keyed_fd` for a variable-length KSDS: the indexed FD is RECORD VARYING `bounds` DEPENDING ON LEN-V."""
    sel, fd = _keyed_fd(name, reclen, keys)
    fd[0] = f"FD  {name}-F RECORD VARYING FROM {bounds[0]} TO {bounds[1]} DEPENDING ON LEN-V."
    return sel, fd


def cobol_loader(name: str, reclen: int, keys: list[dict[str, Any]], varying: tuple[int, int] | None = None) -> str:
    """Loads fixed-length records (file IN) into an indexed file keyed like the program's. `varying` (#11410): the
    records are variable-length (framed as `_varseq_input` frames them) and the indexed FD is RECORD VARYING FROM
    min TO max: a case may state a wider range than the program's FD to load a record the program's FD calls
    outside its bounds."""
    if varying is not None:
        sel, fd = _varying_fd(name, reclen, keys, varying)
        return _cbl([
            "IDENTIFICATION DIVISION.", f"PROGRAM-ID. LD{name[:6]}.", "ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.",
            "FILE-CONTROL.", "    SELECT IN-F ASSIGN TO INFILE ORGANIZATION IS SEQUENTIAL.", *sel,
            "DATA DIVISION.", "FILE SECTION.", f"FD  IN-F RECORD VARYING FROM 1 TO {reclen} DEPENDING ON LEN-V.",
            f"01  IN-R PIC X({reclen}).", *fd,
            "WORKING-STORAGE SECTION.", "01  EOF PIC X VALUE 'N'.", "01  LEN-V PIC 9(4) VALUE 0.",
            "PROCEDURE DIVISION.", f"    OPEN INPUT IN-F OUTPUT {name}-F",
            "    PERFORM UNTIL EOF = 'Y'", "        READ IN-F AT END MOVE 'Y' TO EOF",
            f"        NOT AT END WRITE {name}-R FROM IN-R", "          INVALID KEY DISPLAY 'DUPLICATE ' IN-R(1:20)",
            "          END-WRITE", "        END-READ", "    END-PERFORM", f"    CLOSE IN-F {name}-F", "    STOP RUN.",
        ])  # fmt: skip
    sel, fd = _keyed_fd(name, reclen, keys)
    return _cbl([
        "IDENTIFICATION DIVISION.", f"PROGRAM-ID. LD{name[:6]}.", "ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.",
        "FILE-CONTROL.", "    SELECT IN-F ASSIGN TO INFILE ORGANIZATION IS SEQUENTIAL.", *sel,
        "DATA DIVISION.", "FILE SECTION.", "FD  IN-F.", f"01  IN-R PIC X({reclen}).", *fd,
        "WORKING-STORAGE SECTION.", "01  EOF PIC X VALUE 'N'.",
        "PROCEDURE DIVISION.", f"    OPEN INPUT IN-F OUTPUT {name}-F",
        "    PERFORM UNTIL EOF = 'Y'", "        READ IN-F AT END MOVE 'Y' TO EOF",
        f"        NOT AT END WRITE {name}-R FROM IN-R", "          INVALID KEY DISPLAY 'DUPLICATE ' IN-R(1:40)",
        "          END-WRITE", "        END-READ", "    END-PERFORM",
        f"    CLOSE IN-F {name}-F", "    STOP RUN.",
    ])  # fmt: skip


def cobol_unloader(name: str, reclen: int, keys: list[dict[str, Any]], varying: tuple[int, int] | None = None) -> str:
    """Unloads an indexed file, in primary-key order, to fixed-length records (file OUT). `varying` (#11410): to
    variable-length records, each framed at the length the READ reported (`split_varseq` reads them back)."""
    if varying is not None:
        sel, fd = _varying_fd(name, reclen, keys, varying)
        return _cbl([
            "IDENTIFICATION DIVISION.", f"PROGRAM-ID. UL{name[:6]}.", "ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.",
            "FILE-CONTROL.", "    SELECT OUT-F ASSIGN TO OUTFILE ORGANIZATION IS SEQUENTIAL.", *sel,
            "DATA DIVISION.", "FILE SECTION.", f"FD  OUT-F RECORD VARYING FROM 1 TO {reclen} DEPENDING ON LEN-V.",
            f"01  OUT-R PIC X({reclen}).", *fd,
            "WORKING-STORAGE SECTION.", "01  EOF PIC X VALUE 'N'.", "01  LEN-V PIC 9(4) VALUE 0.",
            "PROCEDURE DIVISION.", f"    OPEN INPUT {name}-F OUTPUT OUT-F",
            "    PERFORM UNTIL EOF = 'Y'", f"        READ {name}-F NEXT AT END MOVE 'Y' TO EOF",
            f"        NOT AT END WRITE OUT-R FROM {name}-R", "        END-READ", "    END-PERFORM",
            f"    CLOSE {name}-F OUT-F", "    STOP RUN.",
        ])  # fmt: skip
    sel, fd = _keyed_fd(name, reclen, keys)
    return _cbl([
        "IDENTIFICATION DIVISION.", f"PROGRAM-ID. UL{name[:6]}.", "ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.",
        "FILE-CONTROL.", "    SELECT OUT-F ASSIGN TO OUTFILE ORGANIZATION IS SEQUENTIAL.", *sel,
        "DATA DIVISION.", "FILE SECTION.", "FD  OUT-F.", f"01  OUT-R PIC X({reclen}).", *fd,
        "WORKING-STORAGE SECTION.", "01  EOF PIC X VALUE 'N'.",
        "PROCEDURE DIVISION.", f"    OPEN INPUT {name}-F OUTPUT OUT-F",
        "    PERFORM UNTIL EOF = 'Y'", f"        READ {name}-F NEXT AT END MOVE 'Y' TO EOF",
        f"        NOT AT END WRITE OUT-R FROM {name}-R", "        END-READ", "    END-PERFORM",
        f"    CLOSE {name}-F OUT-F", "    STOP RUN.",
    ])  # fmt: skip


def cobol_relative_loader(name: str, reclen: int) -> str:
    """#11410: loads slot-prefixed records (a four-digit slot number, then the record: file IN) into a relative file
    (ORGANIZATION RELATIVE), each at its slot."""
    return _cbl([
        "IDENTIFICATION DIVISION.", f"PROGRAM-ID. LD{name[:6]}.", "ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.",
        "FILE-CONTROL.", "    SELECT IN-F ASSIGN TO INFILE ORGANIZATION IS SEQUENTIAL.",
        f"    SELECT {name}-F ASSIGN TO {name}", "        ORGANIZATION IS RELATIVE", "        ACCESS MODE IS RANDOM",
        "        RELATIVE KEY IS WS-SLOT.",
        "DATA DIVISION.", "FILE SECTION.", "FD  IN-F.", "01  IN-R.", "    05 IN-SLOT PIC 9(4).",
        f"    05 IN-REC PIC X({reclen}).", f"FD  {name}-F.", f"01  {name}-R PIC X({reclen}).",
        "WORKING-STORAGE SECTION.", "01  EOF PIC X VALUE 'N'.", "01  WS-SLOT PIC 9(4) VALUE 0.",
        "PROCEDURE DIVISION.", f"    OPEN INPUT IN-F OUTPUT {name}-F",
        "    PERFORM UNTIL EOF = 'Y'", "        READ IN-F AT END MOVE 'Y' TO EOF",
        "        NOT AT END MOVE IN-SLOT TO WS-SLOT", f"          WRITE {name}-R FROM IN-REC",
        "            INVALID KEY DISPLAY 'DUPLICATE ' IN-SLOT", "          END-WRITE", "        END-READ",
        "    END-PERFORM", f"    CLOSE IN-F {name}-F", "    STOP RUN.",
    ])  # fmt: skip


def cobol_relative_unloader(name: str, reclen: int) -> str:
    """#11410: unloads a relative file, in slot order, to slot-prefixed records (file OUT)."""
    return _cbl([
        "IDENTIFICATION DIVISION.", f"PROGRAM-ID. UL{name[:6]}.", "ENVIRONMENT DIVISION.", "INPUT-OUTPUT SECTION.",
        "FILE-CONTROL.", "    SELECT OUT-F ASSIGN TO OUTFILE ORGANIZATION IS SEQUENTIAL.",
        f"    SELECT {name}-F ASSIGN TO {name}", "        ORGANIZATION IS RELATIVE", "        ACCESS MODE IS SEQUENTIAL",
        "        RELATIVE KEY IS WS-SLOT.",
        "DATA DIVISION.", "FILE SECTION.", "FD  OUT-F.", "01  OUT-R.", "    05 OUT-SLOT PIC 9(4).",
        f"    05 OUT-REC PIC X({reclen}).", f"FD  {name}-F.", f"01  {name}-R PIC X({reclen}).",
        "WORKING-STORAGE SECTION.", "01  EOF PIC X VALUE 'N'.", "01  WS-SLOT PIC 9(4) VALUE 0.",
        "PROCEDURE DIVISION.", f"    OPEN INPUT {name}-F OUTPUT OUT-F",
        "    PERFORM UNTIL EOF = 'Y'", f"        READ {name}-F NEXT AT END MOVE 'Y' TO EOF",
        "        NOT AT END MOVE WS-SLOT TO OUT-SLOT", f"          MOVE {name}-R TO OUT-REC", "          WRITE OUT-R",
        "        END-READ", "    END-PERFORM", f"    CLOSE {name}-F OUT-F", "    STOP RUN.",
    ])  # fmt: skip


def _varying_bounds(spec: dict[str, Any]) -> tuple[int, int] | None:
    """#11410: the RECORD VARYING bounds a variable-length indexed dataset is loaded and unloaded under: its
    `varying` {min, max} (a case may state a wider range than the program's FD, to hold a record that FD calls
    out of bounds); None for a fixed-length one."""
    if spec.get("record_format") != "V":
        return None
    v = spec["varying"]
    return (v["min"], v["max"])


RAW_LINKAGE_PREFIX = "hex:"  # #11412: a `parm` "hex:<hex>" is the program's LINKAGE record itself (MQTMC2), not a PARM


def raw_linkage_images(parm: str) -> list[str]:
    """#11412: the hex runs of a `hex:` parm: one per LINKAGE record, separated by `|` (a callback consumer is entered
    with several USING records; MQSATMC takes one)."""
    runs = parm[len(RAW_LINKAGE_PREFIX) :].split("|")
    for digits in runs:
        if not digits or len(digits) % 2 or not re.fullmatch(r"[0-9A-Fa-f]+", digits):
            raise SystemExit(f"a `hex:` parm is non-empty even runs of hex digits joined by `|`, got {parm[:40]!r}")
    return runs


def raw_record_name(k: int) -> str:
    """The driver's name for the k-th (0-based) raw record: JCL-PARM, then JCL-PARM-2, JCL-PARM-3 ..."""
    return "JCL-PARM" if k == 0 else f"JCL-PARM-{k + 1}"


def raw_linkage_lines(parm: str) -> list[str]:
    """#11412: the driver's JCL-PARM record(s) for a `hex:` parm: each image's bytes as they are, in 16-byte pieces. A
    trigger monitor passes MQTMC2 (732 bytes) whole, with no halfword length: a z/OS PARM is at most 100 bytes."""
    lines: list[str] = []
    for k, digits in enumerate(raw_linkage_images(parm)):
        pieces = [digits[i : i + 32] for i in range(0, len(digits), 32)]
        lines += [f"01  {raw_record_name(k)}."] + [f"    05 PIC X({len(d) // 2}) VALUE X'{d.upper()}'." for d in pieces]
    return lines


def cobol_driver(program: str, parm: str | None, pad: int = 0) -> str:
    """Runs `program` as the JCL step does: the PARM in a halfword-length-prefixed LINKAGE area. `pad` widens the text
    item with spaces past the PARM's own length, the length halfword unchanged (register X99, ASSUMED)."""
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. EQDRIVER.", "DATA DIVISION.", "WORKING-STORAGE SECTION."]
    names = ["JCL-PARM"]
    if parm is not None and parm.startswith(RAW_LINKAGE_PREFIX):  # #11412: raw images, no length halfword
        lines += raw_linkage_lines(parm)
        names = [raw_record_name(k) for k in range(len(raw_linkage_images(parm)))]
    elif parm is not None:
        lines += ["01  JCL-PARM.", f"    05 PARM-LEN PIC S9(4) COMP VALUE {len(parm)}.",
                  f"    05 PARM-TEXT PIC X({max(len(parm), pad, 1)}) VALUE '{parm}'."]  # fmt: skip
    call = [f"    CALL '{program}'"]
    if parm is not None and len(names) == 1:
        call[0] += f" USING {names[0]}"
    elif parm is not None:  # several USING records, one per line (the source line is 65 columns)
        call += [f"        {'USING ' if k == 0 else '      '}{n}" for k, n in enumerate(names)]
    lines += ["PROCEDURE DIVISION.", *call, "    STOP RUN."]
    return _cbl(lines)


FAULTS_DIR = CASES / "faults"  # the fault injector and the abend stub (ggfault.c, ggabend.c)
LE_MODELS = CASES / "le"  # models of the routines a program CALLs that GnuCOBOL has no code for (CEEDAYS, COBDATFT)
# A model refuses what it does not model ("NAME: ... is not modelled" on stderr, exit 98): never the oracle.
MODEL_REFUSAL = re.compile(rb"^([A-Z0-9]{1,8}): [^\n]* is not modelled$", re.M)
FAULT_OPS = ("OPEN", "CLOSE", "READ", "WRITE", "REWRITE", "DELETE", "START")


# #5857: a DL/I call a fault run may fail, and the statuses ggdli.c / DetDli model (IBM, IMS Messages and Codes,
# "DL/I status codes"); a get-hold counts as its get.
DLI_FAULT_FUNCTIONS = ("GU", "GN", "GNP", "ISRT", "REPL", "DLET", "CHKP")
DLI_FAULT_STATUSES = ("GA", "GK", "GE", "GB", "GP", "II", "DJ", "DA", "AC", "AJ", "AK", "AD", "AM")
# FW is a warning, not a failure: the call IS performed and, if it would have answered blank, answers FW instead. IBM (IMS
# Version 9, Application Programming: EXEC DLI Commands for CICS and IMS, SC18-7811-04, "Specifying the DL/I Interface Block
# (DIB)", DIBSTAT): "FW  For GU, GN, GNP, DLET, REPL, ISRT, and POS commands. More buffer space is required than normally
# allowed", among "the only status codes returned to your program" (a CICS program included). The page IMS 15.4 msgs/fw adds
# that it warns of a shortage and that an FR may follow. That the command completed is an ASSUMPTION (register I5).
DLI_WARNING_FUNCTIONS = ("GU", "GN", "GNP", "ISRT", "REPL", "DLET")  # POS is not modelled
DLI_WARNING_STATUSES = ("FW",)


def dli_fault_ok(op: str, status: str) -> bool:
    """Whether a DL/I fault plan may plant `status` on `op`: a failure status on any database call (or CHKP), or a
    warning status on a call IBM documents it for."""
    return (op in DLI_FAULT_FUNCTIONS and status in DLI_FAULT_STATUSES) or (
        op in DLI_WARNING_FUNCTIONS and status in DLI_WARNING_STATUSES
    )


def fault_plan(fault: dict[str, Any]) -> str:
    """A case fault's plan as both sides read it: `DD OP NTH STATUS` per line (see faults/ggfault.c). A DL/I status
    (#5857; `"dd": "DLI"`, op the DL/I function) is the line `# DLI FUNCTION NTH STATUS`: five words, which the file
    layers (ggfault.c, CobolFiles) skip and DetDli reads; the COBOL side hands ggdli.c its own file (dli_fault_plan)."""
    lines = []
    for f in fault.get("plan", []):
        if f.get("dd") == "DLI":
            if not dli_fault_ok(f["op"], str(f["status"])):
                raise ValueError(f"fault {fault['name']}: bad DL/I function / status {f}")
            lines.append(f"# DLI {f['op']} {'*' if f.get('nth', 1) == '*' else int(f.get('nth', 1))} {f['status']}")
            continue
        if f["op"] not in FAULT_OPS or not re.fullmatch(r"[0-9A-Z]{2}", str(f["status"])):
            raise ValueError(f"fault {fault['name']}: bad op / status {f}")
        nth = "*" if f.get("nth", 1) == "*" else int(f.get("nth", 1))
        lines.append(f"{f['dd']} {f['op']} {nth} {f['status']}")
    return "\n".join(lines) + "\n"


def dli_fault_plan(plan: str) -> str:
    """The DL/I lines of a fault_plan as ggdli.c reads them (`FUNCTION NTH STATUS`), and nothing else."""
    return "".join(x[6:] + "\n" for x in plan.splitlines() if x.startswith("# DLI "))


def run_sysin(case: dict[str, Any], fault: dict[str, Any] | None = None) -> str | None:
    """#5857: the SYSIN a run reads: the fault run's own `sysin` (a batch step's control card, so an expiry or a
    checkpoint frequency is a run of its own), else the case's."""
    if fault is not None and fault.get("sysin") is not None:
        return str(fault["sysin"])
    return case.get("sysin")


def run_parm(case: dict[str, Any], fault: dict[str, Any] | None = None) -> str | None:
    """#5561: the PARM a run gets: the fault run's own `parm` (a batch step's input, so END < START, step 0 or a
    seed are runs of their own), else the case's."""
    if fault is not None and fault.get("parm") is not None:
        if case.get("entries"):
            raise SystemExit(f"{case['name']}: a run's own parm cannot go with `entries` (they pass no PARM)")
        return str(fault["parm"])
    return case.get("parm")


def run_mvs_step(case: dict[str, Any], fault: dict[str, Any] | None = None) -> str | None:
    """The job step whose control blocks a run walks (register A2): the fault run's own `mvs_step` (the same program
    under another job stream: a proc-step name, a last DD with no UCB), else the case's."""
    if fault is not None and fault.get("mvs_step") is not None:
        return str(fault["mvs_step"])
    return case.get("mvs_step")


def cobc_failure_report(case: dict[str, Any], cobol_work: Path, error: str) -> dict[str, Any] | None:
    """#4493: the report of a case whose COBOL side did not COMPILE (cobc left no `program`): `cobol_compile_failed`
    and cobc's own stderr, so a sweep row and the blocker page can name it. None for any other COBOL-side failure
    (a crash at run time, a missing image), which still stops the proof."""
    if (cobol_work / "program").is_file():
        return None
    return {"case": case["name"], "program": case["program"], "outputs": {}, "proven": False,
            "cobol_compile_failed": True, "cobc_stderr": error.strip()[-4000:]}  # fmt: skip


def fresh_fault_log(work: Path, fault: dict[str, Any] | None) -> None:
    """ggfault.c / ggsql APPEND to work/FAULTS: a second pass over the same work dir (a kept baseline run again) would
    log every fault twice, and a --reuse of it would copy the doubled log into each mutant's COBOL side (mutation
    testing's false kills: "faults fired differ: COBOL [x2], Java [x1]"). A step that is reused keeps its earlier log."""
    if fault is not None and not step_reused(work):
        (work / "FAULTS").unlink(missing_ok=True)


def _reuse_shared_binary(shared: Path | None, work: Path, name: str) -> bool:
    if shared is None:
        return False
    src = shared / name
    if not src.is_file():
        return False
    shutil.copy2(src, work / name)
    return True


def _shared_program_matches(shared: Path | None, src: Path) -> bool:
    if shared is None or not (shared / "program").is_file():
        return False
    for name in ("EQDRIVER.cbl", "PROGRAM.cbl"):
        prev, cur = shared / "src" / name, src / name
        if not prev.is_file() or not cur.is_file() or prev.read_bytes() != cur.read_bytes():
            return False
    return True


class Outputs(dict):
    """A run's outputs, plus `second`: what the case's `second_run` left (#11415), None when it did not run. An
    attribute, so a reader that walks the keys (a golden export) sees the normal run only."""

    second: dict[str, bytes] | None = None


def runs_second(case: dict[str, Any]) -> bool:
    """Whether this run of the case has a `second_run`: a forged job step is the job's run, not the case's proof."""
    return bool(case.get("second_run")) and not case.get("forged_job")


def second_case(case: dict[str, Any]) -> dict[str, Any]:
    """The case its `second_run` runs: the same one, on the second run's inputs."""
    name, spec = case["name"], case["second_run"]
    unmodelled = [k for k in ("db2", "ims", "mq", "entries") if case.get(k)]
    if case.get("kind") not in (None, "batch") or unmodelled:
        raise SystemExit(f"{name}: `second_run` is modelled for a plain batch case only, not "
                         f"{', '.join(unmodelled) or case.get('kind')}")  # fmt: skip
    datasets = dict(case["datasets"])
    if not spec.get("inputs"):
        raise SystemExit(f"{name}: `second_run` states no inputs")
    for dd, path in spec["inputs"].items():
        if "input" not in datasets.get(dd, {}):
            raise SystemExit(f"{name}: `second_run` input {dd} is not an input dataset of the case")
        datasets[dd] = {**datasets[dd], "input": path}
    return {**{k: v for k, v in case.items() if k != "second_run"}, "datasets": datasets}


def _cobol_trace_env(work: Path, fault: dict[str, Any] | None) -> str:
    """The shell prefix that traces the COBOL run. #11193: a fault entry may state `"cobol_trace": false` (a run too
    long to trace): it then leaves no trace, so it counts no coverage."""
    if fault is not None and fault.get("cobol_trace") is False:
        (work / cov.TRACE_NAME).unlink(missing_ok=True)
        return ""
    return cov.trace_env("/work/" + cov.TRACE_NAME)


def run_cobol(
    case: dict[str, Any],
    corpus: Path,
    work: Path,
    fault: dict[str, Any] | None = None,
    *,
    shared: Path | None = None,
    cobol_session: equivalence_common.CobolSession | None = None,
    compile_fault_stub: bool = False,
) -> dict[str, bytes]:
    """Stage, compile and run the case's program under GnuCOBOL; {dd: output bytes}, plus RETURN-CODE -- or,
    when the step abended, ABEND (Unnnn, the CEE3ABD stub's) -- and, for a `fault` run, FAULTS: the planned
    faults that fired (#4023 follow-up; the plan is injected by faults/ggfault.c)."""
    work.mkdir(parents=True, exist_ok=True)
    src = work / "src"
    src.mkdir(exist_ok=True)
    # #3828: the program's CBL / PROCESS cards and the case's `compiler_options` become cobc flags
    require_ascii_runtime(case)  # #3815: an EBCDIC data page cannot run under GnuCOBOL
    enc = data_encoding(case)
    # #3815: read by the engine's ladder (or the declared page), staged in the encoding it was read in
    source, staged = read_program(case, program_file(case, corpus))
    program, option_flags = compile_options(case, source)
    db2 = case.get("db2")
    if db2:  # a Db2 program: its EXEC SQL precompiled into calls of the SQL stub (equivalence_sql.py)
        dirs = [
            equivalence_common.copy_dir(corpus, d) for d in [*case.get("copy_dirs", []), *db2.get("include_dirs", [])]
        ]
        try:
            program, table = equivalence_sql.precompile(
                program, dirs, program_file(case, corpus), program=case["program"]
            )
        except equivalence_sql.Unsupported as e:
            raise RuntimeError(f"not runnable faithfully: {e}") from e
        (work / "stmts.txt").write_text(table, encoding="latin-1")
        shutil.copy(equivalence_db2.STUB, src / "ggsql.c")
    try:  # #5856 (A2): a PSA -> TCB -> TIOT walk runs on ggtiot.c's blocks, laid from the case's stated step
        program = equivalence_mvs.lower(program, case.get("mvs_step"))
    except equivalence_mvs.Unsupported as e:
        raise RuntimeError(f"not runnable faithfully: {e}") from e
    (src / "PROGRAM.cbl").write_text(program, encoding=staged)
    subs = ""  # #5856: the COBOL programs the program CALLs (CBSTM03A -> CBSTM03B), as they are
    for rel in case.get("subprograms", []):
        sub_text, _ = read_program(case, corpus / rel)
        (src / f"SUB{Path(rel).stem.upper()}.cbl").write_text(compile_options(case, sub_text)[0], encoding=staged)
        subs += f" src/SUB{Path(rel).stem.upper()}.cbl"
    stage_copybooks(case, corpus, src)
    comp5_layout_guard(src)  # #4751: a 1- or 2-digit COMP-5 is one byte in GnuCOBOL, a halfword on z/OS (C16)
    stage_zero_length_conf(case, src)  # X8: a case that lets a zero-length reference modification through
    script = ["set -e", "cd /work"]
    flags = " ".join(["-std=ibm -fsign=EBCDIC", *option_flags, "-I /work/src"])
    import equivalence_inputs  # #3804: `@generate` inputs, from their record layouts

    generated = equivalence_inputs.generate_inputs(case, corpus)
    for dd, spec in case["datasets"].items():
        if dd in generated:
            (work / f"{dd}.in").write_bytes(generated[dd])
        elif "input" in spec and spec.get("record_format") == "V":  # #11410: framed records, none padded
            (work / f"{dd}.in").write_bytes(_varseq_input(_input_path(case, corpus, spec["input"]), enc))
        elif "input" in spec:
            # #11410: a relative dataset's lines are a four-digit slot number then the record
            width = spec["reclen"] + (4 if spec.get("organization") == "relative" else 0)
            (work / f"{dd}.in").write_bytes(_fixed(_input_path(case, corpus, spec["input"]), width, enc))
        if spec.get("organization") == "relative":
            (src / f"LD{dd}.cbl").write_text(cobol_relative_loader(dd, spec["reclen"]), encoding="ascii")
            (src / f"UL{dd}.cbl").write_text(cobol_relative_unloader(dd, spec["reclen"]), encoding="ascii")
            script.append(f"cobc -x {flags} -o ld{dd} src/LD{dd}.cbl")
            script.append(f"cobc -x {flags} -o ul{dd} src/UL{dd}.cbl")
            if "input" in spec:
                script.append(f"INFILE=/work/{dd}.in {dd}=/work/{dd}.idx ./ld{dd}")
        elif spec.get("organization") == "indexed":
            vb = _varying_bounds(spec)  # #11410: a variable-length KSDS
            (src / f"LD{dd}.cbl").write_text(cobol_loader(dd, spec["reclen"], spec["keys"], vb), encoding="ascii")
            (src / f"UL{dd}.cbl").write_text(cobol_unloader(dd, spec["reclen"], spec["keys"], vb), encoding="ascii")
            if not _reuse_shared_binary(shared, work, f"ld{dd}"):
                script.append(f"cobc -x {flags} -o ld{dd} src/LD{dd}.cbl")
            if not _reuse_shared_binary(shared, work, f"ul{dd}"):
                script.append(f"cobc -x {flags} -o ul{dd} src/UL{dd}.cbl")
            if "input" in spec:
                script.append(f"INFILE=/work/{dd}.in {dd}=/work/{dd}.idx ./ld{dd}")
        elif "input" in spec:
            script.append(f"cp /work/{dd}.in /work/{dd}.idx")
    sysin = run_sysin(case, fault)
    if sysin is not None:  # #5106: the step's SYSIN stream (ACCEPT FROM SYSIN), one record per line
        (work / "SYSIN.in").write_bytes((sysin if sysin.endswith("\n") else sysin + "\n").encode(enc))
    ims = case.get("ims")
    if fault is not None and fault.get("ims_seed") and not ims:
        raise RuntimeError(f"not runnable faithfully: fault {fault['name']} states an ims_seed, the case has no ims")
    if ims:  # #4893: a DL/I program -- IMS enters it at DLITCBL with its PCBs -- on the stated databases (ggdli.c)
        try:
            pcbs = equivalence_ims.stage(case, corpus, source, work / "dli", fault)  # #6967: the run's own seed
            bmp = equivalence_ims.bmp_using(source) is not None  # #5857: entered USING its I/O PCB, EXEC DLI
            if bmp:
                (src / "PROGRAM.cbl").write_text(equivalence_ims.rewrite_bmp(program), encoding=staged)
        except equivalence_ims.Unsupported as e:
            raise RuntimeError(f"not runnable faithfully: {e}") from e
        driver = equivalence_ims.cobol_driver(case["program"] if bmp else "DLITCBL", pcbs, io=bmp)
        (src / "EQDRIVER.cbl").write_text(_cbl(driver), encoding="ascii")
        shutil.copy(equivalence_ims.STUB, src / "ggdli.c")
        shutil.rmtree(work / "dliout", ignore_errors=True)
        (work / "dliout").mkdir()
    else:
        (src / "EQDRIVER.cbl").write_text(
            cobol_driver(case["program"], run_parm(case, fault), case.get("parm_pad", 0)), encoding="ascii"
        )
    for stub in ("ggabend.c", "ggfault.c", "ggdisplay.c"):
        shutil.copy(FAULTS_DIR / stub, src / stub)
    mq = equivalence_mq.state(case, fault or {})  # #11412: a fault run may state its own queues / planned MQI faults
    if mq or equivalence_mq.MQ_CALL.search(source):  # #11412 (W11): a batch step's MQI calls, ggmq.c's queue manager
        if not mq or mq.get("mode") != "batch":
            raise RuntimeError(
                'not runnable faithfully: the program CALLs MQ and the case has no "mq" with "mode": "batch"'
            )
        shutil.copy(equivalence_mq.MODEL, src / equivalence_mq.MODEL.name)
        shutil.copy(equivalence_mq.MODEL.with_name("ggmq_batch.c"), src / "ggmq_batch.c")
        (work / "mq").mkdir(exist_ok=True)
        (work / "mq" / "mq.cfg").write_text(equivalence_mq.cfg(mq, "ascii"), encoding="ascii")
        (work / "mq" / "mq.out").unlink(missing_ok=True)
        (work / "mq" / "events.txt").unlink(missing_ok=True)
    models = sorted(LE_MODELS.glob("*.c"))
    # #11114: the LE condition model, only for a source that calls CEEHDLR / CEEHDLU / CEESGL
    models += equivalence_common.le_condition_models(
        source, *(read_program(case, corpus / r)[0] for r in case.get("subprograms", []))
    )
    for m in models:
        shutil.copy(m, src / m.name)
    # #4023: traced; CEE3ABD is the abend stub, which records the abend instead of failing the CALL
    sql = f" src/ggsql.c {equivalence_db2.COBOL_LINK}" if db2 else ""
    sql += " src/ggdli.c" if ims else ""
    sql += " src/ggmq.c src/ggmq_batch.c" if mq else ""
    le = "".join(f" src/{m.name}" for m in models)
    le += (
        f" {equivalence_common.LE_CONDITION_LIBS}"
        if any(m.parent == equivalence_common.LE_CONDITION_MODELS for m in models)
        else ""
    )
    if _shared_program_matches(shared, src):
        shutil.copy2(shared / "program", work / "program")
    else:
        script.append(
            f"cobc -x {flags} {cov.TRACE_FLAG} -o program src/EQDRIVER.cbl src/PROGRAM.cbl{subs} src/ggabend.c{le}{sql}"
        )
    # #4056: DISPLAY as IBM writes it (faults/ggdisplay.c), so SYSOUT is compared against IBM's text
    if not _reuse_shared_binary(shared, work, "ggdisplay.so"):
        script.append("gcc -shared -fPIC -O2 -o /work/ggdisplay.so src/ggdisplay.c -ldl")
    inject = "LD_PRELOAD=/work/ggdisplay.so "
    if compile_fault_stub and fault is None:
        script.append("gcc -shared -fPIC -O2 -o /work/ggfault.so src/ggfault.c -ldl")
    if fault is not None:
        plan = fault_plan(fault)
        (work / "fault.plan").write_text(
            "".join(x + "\n" for x in plan.splitlines() if not x.startswith("# ")), encoding="ascii"
        )
        if not _reuse_shared_binary(shared, work, "ggfault.so"):
            script.append("gcc -shared -fPIC -O2 -o /work/ggfault.so src/ggfault.c -ldl")
        inject = (
            "GGFAULT_PLAN=/work/fault.plan GGFAULT_LOG=/work/FAULTS LD_PRELOAD='/work/ggfault.so /work/ggdisplay.so' "
        )
    env = " ".join(f"{dd}=/work/{dd}.idx" for dd in case["datasets"])
    clock = f"COB_CURRENT_DATE='{case['clock']}' " if case.get("clock") else ""
    tz = f"TZ='{case['zone']}' " if case.get("zone") else ""
    # the step's RETURN-CODE is an output like any other (CBTRN02C sets 4 when it rejects): recorded, not fatal
    sqlenv = equivalence_db2.cobol_env("/work/stmts.txt") if db2 else ""
    sqlenv += "GGDLI_DIR=/work/dli GGDLI_OUT=/work/dliout " if ims else ""
    sqlenv += "GGCICS_DIR=/work/mq GGCICS_OUT=/work/mq " if mq else ""
    if ims and fault is not None and dli_fault_plan(fault_plan(fault)):  # #5857: the DL/I statuses the fault run plans
        (work / "dli.faults").write_text(dli_fault_plan(fault_plan(fault)), encoding="ascii")
        sqlenv += "GGDLI_FAULTS=/work/dli.faults GGDLI_FAULTS_LOG=/work/FAULTS "
    sqlenv += le_out_size.env(program)  # #5003: the output item's size, which the LE date models cannot see
    step = run_mvs_step(case, fault)
    sqlenv += f"GGMVS_STEP='{step}' " if step is not None else ""
    sqlenv += "GGC_MVSWAIT_OUT=/work/mvswait.out "  # #11193: the wait value MVSWAIT was called with (le/mvswait.c)
    (work / "mvswait.out").unlink(missing_ok=True)
    if db2:  # #4173: each statement the step runs traced; a fault run's SQL faults, those that fire logged
        # #4507: and what Db2 answered each one (equivalence_db2.cobol_outcomes)
        sqlenv += "GGSQL_TRACE=/work/sqltrace.txt GGSQL_OUTCOMES=/work/sqlout.txt GGSQL_FAULTS_LOG=/work/FAULTS "
        (work / "sqltrace.txt").unlink(missing_ok=True)
        if not step_reused(work):
            (work / "sqlout.txt").unlink(missing_ok=True)
        if fault is not None and fault.get("sql_plan"):
            (work / "sqlfaults.cfg").write_text("".join(x + "\n" for x in fault["sql_plan"]), encoding="ascii")
            sqlenv += "GGSQL_FAULTS=/work/sqlfaults.cfg "
    trace = _cobol_trace_env(work, fault)
    script.append(f"set +e; {trace}GG_ABEND=/work/ABEND COB_VARSEQ_FORMAT=0 {inject}{tz}{clock}{env} "
                  f"{sqlenv}./program {'< /work/SYSIN.in ' if sysin is not None else ''}> /work/stdout.txt 2>&1; echo $? > /work/RETURN-CODE; set -e")  # fmt: skip
    # after an abend (or an OPEN a fault refused) an output may not exist: unloaded if it does
    for dd, spec in case["datasets"].items():
        if spec.get("compare") and spec.get("organization") in ("indexed", "relative"):
            script.append(f"[ ! -e /work/{dd}.idx ] || {dd}=/work/{dd}.idx OUTFILE=/work/{dd}.out ./ul{dd} || true")
        elif spec.get("compare"):
            script.append(f"[ ! -e /work/{dd}.idx ] || cp /work/{dd}.idx /work/{dd}.out")
    (work / "run.sh").write_text("\n".join(script) + "\n", encoding="ascii")
    fresh_fault_log(work, fault)
    if db2 and not step_reused(work):
        equivalence_db2.reset(case, corpus)
    step_kw = {"session": cobol_session} if cobol_session is not None else {}
    proc = (run_cobol_step(work, equivalence_db2.COBOL_IMAGE, tuple(equivalence_db2.cobol_docker_args(case)), **step_kw) if db2
            else run_cobol_step(work, **step_kw))  # fmt: skip
    if proc.returncode != 0:
        raise RuntimeError(f"COBOL side failed:\n{proc.stdout}\n{proc.stderr}")
    outs = {dd: (work / f"{dd}.out").read_bytes() for dd, spec in case["datasets"].items()
            if spec.get("compare") and (work / f"{dd}.out").is_file()}  # fmt: skip
    if db2:  # what the run left in the tables (kept with the run, for --reuse)
        saved = work / "db2"
        if not proc.args or proc.args[0] != "reuse":
            saved.mkdir(exist_ok=True)
            for key, data in equivalence_db2.outputs(case).items():
                (saved / key.replace(" ", "_")).write_bytes(data)
        for t in db2.get("compare", []):
            f = saved / f"DB2_{t}"
            outs[f"DB2 {t}"] = f.read_bytes() if f.is_file() else b""
    for name in (ims or {}).get("compare", []):  # #4893: each database as the step left it (ggdli.c GGDLIEND)
        outs[f"IMS {name}"] = equivalence_ims.read_output(work / "dliout" / f"{name}.out")
    if mq:  # #11412 (W11): the queues the step left (ggmq.c's exit dump), as BatchMq writes them
        f = work / "mq" / "mq.out"
        outs["MQ QUEUES"] = f.read_bytes() if f.is_file() else b""
    if (work / "mvswait.out").is_file():  # #11193: a CALL 'MVSWAIT' records its argument, as Mvswait.java does
        outs["MVSWAIT"] = (work / "mvswait.out").read_bytes()
    if (work / "dliout" / "chkp.log").is_file():  # #11193: each EXEC DLI CHKP's ID, as DetDli.leave writes it
        outs["DLI CHKP"] = (work / "dliout" / "chkp.log").read_bytes()
    outs["SYSOUT"] = (work / "stdout.txt").read_bytes() if (work / "stdout.txt").is_file() else b""  # #4056
    if db2 and db2.get("compare_sql"):  # #4507: what Db2 answered the step's statements
        outs["SQL"] = (work / "sqlout.txt").read_bytes() if (work / "sqlout.txt").is_file() else b""
    # A CALL to a routine nothing here provides (CBACT01C's assembler COBDATFT) ends the run in libcob's own
    # "module not found": that is GnuCOBOL's failure, never the program's behaviour -- refused, not recorded as the
    # oracle (SYSOUT leaves libcob's lines out, so a port imitating the crash would otherwise prove).
    refused = MODEL_REFUSAL.search(outs["SYSOUT"])
    if refused:  # a model of a CALLed routine reached what it does not model: no oracle for this run
        raise RuntimeError(f"the run reaches what the {refused.group(1).decode()} model does not model "
                           f"({refused.group(0).decode()}) -- not runnable faithfully")  # fmt: skip
    missing = re.search(rb"libcob: [^\n]*module '([^']+)' not found", outs["SYSOUT"])
    if missing:
        raise RuntimeError(f"the program CALLs {missing.group(1).decode()!r}, which no model provides "
                           "(GnuCOBOL: module not found) -- not runnable faithfully")  # fmt: skip
    overrun = bound_violation(outs["SYSOUT"])  # #4449 (X8): a subscript / ref-mod past its item stops the oracle
    if overrun:
        raise RuntimeError(f"the run drives an item past its bounds ({overrun}) -- not runnable faithfully "
                           "(register X8: IBM's default has no SSRANGE, so the overlay is storage-layout luck)")  # fmt: skip
    abend = work / "ABEND"
    if abend.is_file():
        outs["ABEND"] = abend.read_bytes().strip()
    else:
        outs["RETURN-CODE"] = (work / "RETURN-CODE").read_text(encoding="ascii").strip().encode()
    if fault is not None:
        fired = work / "FAULTS"
        outs["FAULTS"] = fired.read_bytes() if fired.is_file() else b""
    res = Outputs(outs)
    if fault is None and runs_second(case):
        if abend.is_file():
            raise RuntimeError(f"not runnable faithfully: {case['name']} has a `second_run` and its first run abends")
        res.second = run_cobol(second_case(case), corpus, work / "second", shared=work, cobol_session=cobol_session)
    return res


def cobol_coverage(case: dict[str, Any], corpus: Path, traces: list[Path], out: Path) -> dict[str, Any] | None:
    """#4023: how much of the program the runs execute together (the normal run and every fault run)."""
    source, staged = read_program(case, program_file(case, corpus))
    program, _flags = compile_options(case, source)
    staged_file = traces[0].parent / "src" / "PROGRAM.cbl" if traces else None
    # what ran is the staged text: the Db2 precompile, the BMP rewrite and the PSA -> TCB -> TIOT lowering (#5856, A2)
    # each move or replace lines, and the trace names the staged text's lines (#6072)
    if staged_file is not None and staged_file.is_file():
        program = staged_file.read_text(encoding=staged)
    return cov.write_run_coverage(out, source=program_file(case, corpus), original=source, compiled=program,
                                  traces=[t for t in traces if t.is_file()], compiled_name="PROGRAM.cbl",
                                  copybooks=corpus, encoding=staged)  # fmt: skip


PREBUILT_ENV = "GITGALAXY_ORACLE_PREBUILT"


def build_image() -> None:
    """Build the oracle image -- unless CI says it loaded it from its cache (GITGALAXY_ORACLE_PREBUILT=1) and it is
    there: the fingerprint check (equivalence_oracle.py --strict) is what vouches it is the pinned oracle."""
    if os.environ.get(PREBUILT_ENV) == "1" and subprocess.run(
        ["docker", "image", "inspect", IMAGE], capture_output=True, check=False  # noqa: S603, S607
    ).returncode == 0:  # fmt: skip
        return
    docker_build("-q", "-t", IMAGE, "-f", str(CASES / "gnucobol.Dockerfile"), str(CASES))  # #5048: retried


def report_markdown(case: dict[str, Any], report: dict[str, Any]) -> str:
    """The run as Markdown: per output, records equal / total and every differing field."""
    lines = [f"# {case['program']} -- COBOL vs Java ({report['java']})", "",
             f"Case `{case['name']}`: {case['corpus']} `{case['program_source']}`, job {case.get('job')} step "
             f"{case.get('step')}, PARM `{case.get('parm')}`, clock `{case.get('clock')}`.", "",
             f"RETURN-CODE: COBOL `{report.get('return_code', {}).get('cobol')}`, Java "
             f"`{report.get('return_code', {}).get('java')}`.", "",
             f"Key order covered: {report.get('collation', COLLATION)}.", "",
             "| output | records equal | total | FILLER differs (not compared) |", "|---|---|---|---|"]  # fmt: skip
    for dd, d in report["outputs"].items():
        lines.append(f"| {dd} | {d['equal']} | {d['records']} | {d.get('filler_differs', 0)} |")
    if report.get("environments"):  # #3821
        lines += ["", "| JVM environment | locale | time zone | equal to COBOL |", "|---|---|---|---|"]
        for e in report["environments"]:
            lines.append(f"| {e['name']} | {e['locale']} | {e['tz']} | {'yes' if e['ok'] else '**no**'} |")
    if report.get("abend") and (report["abend"]["cobol"] or report["abend"]["java"]):
        lines += ["", f"ABEND: COBOL `{report['abend']['cobol']}`, Java `{report['abend']['java']}`."]
    if report.get("faults"):  # #4023 follow-up
        lines += ["", "## Fault runs", "",
                  ("Each run injects file statuses on both sides at the same statement (tests/equivalence/faults/"
                   "ggfault.c for GnuCOBOL, the generated CobolFiles for Java) and is proven like the normal run: "
                   "the same abend, or the same RETURN-CODE and outputs, and the same faults fired."), "",
                  "| fault | plan (DD OP NTH STATUS) | why | outcome | equal |", "|---|---|---|---|---|"]  # fmt: skip
        for f in report["faults"]:
            lines.append(f"| {f['name']} | {'; '.join(f'`{x}`' for x in f['plan'])} | {f['why']} | {f['summary']} | "
                         f"{'yes' if f['ok'] else '**no**'} |")  # fmt: skip
    if report.get("entries"):  # #4048 follow-up
        lines += ["", "## Entry runs", "",
                  ("Each runs the step once more through a no-argument method of the service instead of runBatch, "
                   "and is proven against the same COBOL run: the same abend, or RETURN-CODE 0 (the method returns "
                   "none) and the same outputs."), "",
                  "| method | why | outcome | equal |", "|---|---|---|---|"]  # fmt: skip
        for e in report["entries"]:
            lines.append(f"| `{e['method']}()` | {e['why']} | {e['summary']} | {'yes' if e['ok'] else '**no**'} |")
    lines += cov.report_lines(report.get("coverage"), report.get("runs", 1), report.get("proven", False))  # #4023
    for dd, d in report["outputs"].items():
        if d["diffs"]:
            lines += ["", f"## {dd}: differences", "", "| record | field | COBOL | Java |", "|---|---|---|---|"]
            for x in d["diffs"][:200]:
                if x.get("missing"):
                    lines.append(f"| {x['record']} | (record) | {'-' if x['missing'] == 'cobol' else 'present'} | "
                                 f"{'-' if x['missing'] == 'java' else 'present'} |")  # fmt: skip
                for fd in x.get("fields", []):
                    kind = " (bytes; same value)" if fd.get("raw") else ""
                    lines.append(f"| {x['record']} | {fd['field']}{kind} | `{fd['cobol']}` | `{fd['java']}` |")
    return "\n".join(lines) + "\n"


# #3821: what a KSDS browse or a sorted output was compared in -- both sides here, not the mainframe's
# EBCDIC order (#3834 adds that dimension). A claim holds for the order it was made in.
COLLATION = "ASCII / ISO-8859-1 byte order on both sides (GnuCOBOL BDB, H2), not the mainframe's EBCDIC order"


def _environments(arg: str | None, case: dict[str, Any]) -> list[dict[str, str]]:
    """#3821: `--environments a,b` / `all`, else the case's own list, else the pinned default."""
    import equivalence_java as ej

    names = (arg.split(",") if arg and arg != "all" else list(ej.ENVIRONMENTS) if arg == "all"
             else case.get("environments") or ["default"])  # fmt: skip
    return [ej.environment(n.strip()) for n in names if n.strip()]


# ---- the porting loop's feedback (port_runner run --feedback) -------------------------------
def _run_feedback(title: str, run: dict[str, Any], limit: int = 5) -> list[str]:
    """What one run found, for the next porting attempt: its outcome, and per differing output the first
    records that differ, field by field (COBOL value vs the port's)."""
    out = [f"### {title}: {run.get('summary') or 'differs'}", ""]
    for dd, d in (run.get("outputs") or {}).items():
        if not d["diffs"]:
            continue
        out.append(f"{dd}: {d['equal']}/{d['records']} records equal. First differences:")
        for x in d["diffs"][:limit]:
            if x.get("missing"):
                out.append(
                    f"- record {x['record']}: missing on the {'COBOL' if x['missing'] == 'cobol' else 'Java'} side"
                )
            for fd in x.get("fields", [])[:8]:
                out.append(f"- record {x['record']} {fd['field']}: COBOL `{fd['cobol']}`, Java `{fd['java']}`")
        out.append("")
    s = run.get("sysout") or {}
    if s.get("compared") and s.get("diffs"):  # #4056: what the program DISPLAYs, line by line
        out.append(f"SYSOUT (DISPLAY output): {s['equal']}/{s['lines']} lines equal. First differences:")
        for x in s["diffs"][:limit]:
            out.append(f"- line {x['line']}: COBOL `{x['cobol']}`, Java `{x['java']}`")
        out.append("")
    return out


def feedback_md(report: dict[str, Any]) -> str:
    """#4023 follow-up: the proof's findings as port_runner's `--feedback` hands them to the next attempt --
    every run that is not equal (the normal run, each JVM environment, each fault run with its plan and why)."""
    out: list[str] = []
    first = {"summary": None, "outputs": report.get("outputs", {}), "sysout": report.get("sysout")}
    rc, ab = report.get("return_code") or {}, report.get("abend") or {}
    why = []
    if ab.get("cobol") or ab.get("java"):
        if ab.get("cobol") != ab.get("java"):
            why.append(f"ABEND: COBOL {ab.get('cobol')}, Java {ab.get('java')}")
    elif rc.get("cobol") != rc.get("java"):
        why.append(f"RETURN-CODE: COBOL {rc.get('cobol')}, Java {rc.get('java')}")
    why += [f"{dd}: {d['equal']}/{d['records']} records equal" for dd, d in first["outputs"].items() if d["diffs"]]
    s = report.get("sysout") or {}
    if s.get("compared") and s.get("diffs"):
        why.append(f"SYSOUT: {s['equal']}/{s['lines']} lines equal")
    if why:
        first["summary"] = "; ".join(why)
        out += _run_feedback("The normal run (the case's own inputs)", first)
    second = report.get("second_run")
    if second and not second["ok"]:  # #11415
        out += [("The second run calls runBatch again on the same service instance, with the data reseeded: the "
                "COBOL side loads the program fresh."), ""]  # fmt: skip
        out += _run_feedback("The second run", second)
    for e in report.get("environments", [])[1:]:
        if not e.get("ok"):
            out += [f"### JVM environment {e['name']} ({e['locale']}, {e['tz']}): differs from the COBOL", ""]
    for f in report.get("faults", []):
        if not f["ok"]:
            out += [f"The fault run `{f['name']}` injects {'; '.join(f['plan'])} (DD OP NTH FILE-STATUS) on both "
                    f"sides -- {f.get('why', '')}", ""]  # fmt: skip
            out += _run_feedback(f"Fault run {f['name']}", f)
    for e in report.get("entries", []):
        if not e["ok"]:
            out += [f"The entry run `{e['method']}()` runs the step through that method -- {e.get('why', '')}", ""]
            out += _run_feedback(f"Entry run {e['method']}", e)
    return "\n".join(out).strip()


# ---- #4023 follow-up: fault runs ------------------------------------------------------
def enumerated_batch_sql_faults(cobol_work: Path, table: str) -> list[dict[str, Any]]:
    """#4173: one more run of a batch step per SQL statement its normal run executed, that statement's first
    execution failing (equivalence_cics.default_fault's SQLCODE) -- a fault run like the case's own."""
    import equivalence_cics as ec

    stmts = {(x["program"], x["line"]): x for x in ec.sql_statements(table)}
    trace = cobol_work / "sqltrace.txt"
    words = trace.read_text(encoding="ascii").split() if trace.is_file() else []
    out, seen = [], set()
    for prog, line in zip(words[::2], words[1::2], strict=False):  # reason: length may differ
        key = (prog, int(line))
        if key in seen or key not in stmts:
            continue
        seen.add(key)
        code = ec.default_fault(stmts[key])
        if code is None:
            continue
        out.append({"name": f"sql-{prog.lower()}-{line}", "plan": [], "derived": True,
                    "sql_plan": [f"{prog} {line} 1 {code} {ec.SQLSTATES[code]}"],
                    "why": f"#4173: the first {stmts[key]['kind']} at {prog} line {line} failing (SQLCODE {code})"})  # fmt: skip
    return out


def fault_mq_cfg(case: dict[str, Any], fault: dict[str, Any]) -> str:
    """#11412: the mq.cfg a batch MQ fault run gives the port (the COBOL side writes the same text), '' when it has none."""
    st = equivalence_mq.state(case, fault) if case.get("mq") else None
    return equivalence_mq.cfg(st, "ascii") if st else ""


def fault_dli_dir(work: Path, fault: dict[str, Any]) -> str:
    """#6967: the directory the fault's COBOL run staged its own IMS databases in, for the Java run to read; "" when the
    fault states no `ims_seed` (it reads the case's)."""
    return str(work / "faults" / fault["name"] / "cobol" / "dli") if fault.get("ims_seed") else ""


def selected_faults(case: dict[str, Any], arg: str | None) -> list[dict[str, Any]]:
    """The case's `faults` to run: `all` (the default), `none`, or names separated by commas."""
    faults = case.get("faults", [])
    if arg in (None, "all"):
        return faults
    if arg == "none":
        return []
    names = [n.strip() for n in arg.split(",") if n.strip()]
    unknown = sorted(set(names) - {f["name"] for f in faults})
    if unknown:
        raise SystemExit(f"{case['name']}: no fault named {unknown} (the case has {[f['name'] for f in faults]})")
    return [f for f in faults if f["name"] in names]


POSITIVE_OVERPUNCH = b"{ABCDEFGHI"  # a positive zoned sign digit 0-9 (C zone), as the ASCII data writes it


def accept_unsigned_positive(a: bytes, b: bytes) -> tuple[bytes, bytes, int]:
    """oracle_assumptions.md C10, for the datasets a case names in `"zoned_sign_equivalent"`: a byte that is a
    plain digit on one side and the same digit with the positive overpunch on the other (an F zone against a C
    zone: the same positive value; GnuCOBOL's INITIALIZE / VALUE ZERO leave the F, z/OS writes the preferred C)
    is taken as equal. Both are made the overpunch; the count of such bytes is reported, never hidden."""
    if len(a) != len(b):
        return a, b, 0
    x, y, n = bytearray(a), bytearray(b), 0
    for i, (p, q) in enumerate(zip(a, b, strict=False)):  # reason: length may differ
        if p != q:
            for digit, over in ((p, q), (q, p)):
                if 0x30 <= digit <= 0x39 and over == POSITIVE_OVERPUNCH[digit - 0x30]:
                    x[i] = y[i] = over
                    n += 1
                    break
    return bytes(x), bytes(y), n


def compare_run(case: dict[str, Any], corpus: Path, cobol: dict[str, bytes], java: dict[str, bytes],
                fault: dict[str, Any] | None = None) -> dict[str, Any]:  # fmt: skip
    """compare_one_run, and for a case's `second_run` (#11415) the same comparison of that run: never with a fault
    plan, and only for the harness's own Java runner (`Outputs`); a side that did not run it fails."""
    run = compare_one_run(case, corpus, cobol, java, fault)
    own = fault is None and runs_second(case) and isinstance(java, Outputs)
    if not own or cobol.get("ABEND") or java.get("ABEND"):
        return run  # (a first run that abends on one side only has already failed; run_cobol refuses a COBOL abend)
    left, right = getattr(cobol, "second", None), getattr(java, "second", None)
    missing = [side for side, got in (("COBOL", left), ("Java", right)) if got is None]
    if missing:
        why = f"second run: the {' and '.join(missing)} side did not run it"
        run["second_run"] = {"ok": False, "summary": why, "outputs": {}}
    else:
        again = run["second_run"] = compare_one_run(second_case(case), corpus, left, right)
        if again["ok"]:
            return run
        why = f"second run: {again['summary']}"
    run["summary"] = why if run["ok"] else f"{run['summary']}; {why}"
    run["ok"] = False
    return run


def compare_one_run(case: dict[str, Any], corpus: Path, cobol: dict[str, bytes], java: dict[str, bytes],
                    fault: dict[str, Any] | None = None) -> dict[str, Any]:  # fmt: skip
    """One run of the step on both sides: equal when both abend with the same code, or neither does and their
    RETURN-CODE and every compared output are equal. A fault run also needs the same faults fired on both
    sides, and at least one: a planned fault the run never reaches tested nothing. After an abend the outputs
    are not compared -- what an abended step leaves in its datasets is not defined -- except its Db2 tables (#4269):
    the abend backed out the work since the step's last COMMIT, so they hold what it committed."""
    abend = {"cobol": cobol.get("ABEND", b"").decode() or None, "java": java.get("ABEND", b"").decode() or None}
    rc = {"cobol": cobol.get("RETURN-CODE", b"").decode(), "java": java.get("RETURN-CODE", b"").decode()}
    run: dict[str, Any] = {"abend": abend, "return_code": rc, "outputs": {}}
    why: list[str] = []
    if fault is not None:
        fired = {side: sorted(res.get("FAULTS", b"").decode().split("\n")) for side, res in
                 (("cobol", cobol), ("java", java))}  # fmt: skip
        fired = {side: [x for x in lines if x.strip()] for side, lines in fired.items()}
        run["fired"] = fired
        if not fired["cobol"] and fault.get(
            "plan"
        ):  # #5561: a run with only its own parm (or #5857 sysin) plans no fault
            why.append("the planned fault never fired on the COBOL side: the run does not reach it")
        if fired["cobol"] != fired["java"]:
            why.append(f"faults fired differ: COBOL {fired['cobol']}, Java {fired['java']}")
    if abend["cobol"] or abend["java"]:
        if abend["cobol"] != abend["java"]:
            why.append(f"ABEND: COBOL {abend['cobol']}, Java {abend['java']}")
        else:
            _compare_tables(case, cobol, java, run, why)
    else:
        if rc["cobol"] != rc["java"]:
            why.append(f"RETURN-CODE: COBOL {rc['cobol']}, Java {rc['java']}")
        for dd, spec in case["datasets"].items():
            if not spec.get("compare"):
                continue
            left, right = cobol.get(dd, b""), java.get(dd, b"")
            if dd in case.get("zoned_sign_equivalent", []):  # C10, declared by the case
                left, right, n = accept_unsigned_positive(left, right)
                if n:
                    run.setdefault("sign_equivalent", {})[dd] = n
            if spec.get("record_format") == "V":  # variable-length: each record against its length's layout
                layouts = {int(n): layout_fields(corpus, spec["copybook"], rec, occurrences=True)
                           for n, rec in spec["layouts"].items()}  # fmt: skip
                d = diff_varseq(left, right, layouts, case.get("code_page", "cp037"), data_encoding(case),
                                oracle_comp5_reversed="comp5_byte_order" in declared_differences(case))  # fmt: skip
                run["outputs"][dd] = d
                if d["equal"] != d["records"] or d["diffs"]:
                    why.append(f"{dd}: {d['equal']}/{d['records']} records equal")
                continue
            # #4765: every occurrence of a table a field of its own, named by its subscripts (the bytes past the first
            # were compared before only as "bytes outside the layout"); a file's record is compared whole, every
            # occurrence, whatever an OCCURS DEPENDING ON count says: the bytes are the file's
            reclen = spec["reclen"]
            if "copybook" in spec:
                fields = layout_fields(corpus, spec["copybook"], spec.get("record"), occurrences=True)
            else:  # #12139: no copybook lays the record out (a utility's copy), so its bytes are one text field
                fields = [{"name": "RECORD", "offset": 0, "bytes": reclen, "pic": f"X({reclen})", "usage": None,
                           "sign_separate": False}]  # fmt: skip
            if spec.get("organization") == "relative":  # #11410: each record is its four-digit slot, then the record
                fields = [{"name": "RELATIVE-SLOT", "offset": 0, "bytes": 4, "pic": "9(4)", "usage": None,
                           "sign_separate": False}] + [{**f, "offset": f["offset"] + 4} for f in fields]  # fmt: skip
                reclen += 4
            d = diff_records(left, right, reclen, fields, case.get("code_page", "cp037"),
                             data_encoding(case),
                             oracle_comp5_reversed="comp5_byte_order" in declared_differences(case))  # fmt: skip
            if d["layout_bytes"] != reclen:  # #3820: the copybook's layout does not fill the record
                print(f"{case['program']} {dd}: layout is {d['layout_bytes']} bytes, reclen {reclen}")
            run["outputs"][dd] = d
            if d["equal"] != d["records"] or d["diffs"]:
                why.append(f"{dd}: {d['equal']}/{d['records']} records equal")
        _compare_tables(case, cobol, java, run, why)
        for name in (case.get("ims") or {}).get("compare", []):  # #4893: each database, segment by segment
            d = equivalence_ims.diff_db(case, corpus, name, cobol.get(f"IMS {name}", b""), java.get(f"IMS {name}", b""))
            run["outputs"][f"IMS {name}"] = d
            if d["diffs"]:
                why.append(f"IMS {name}: {d['equal']}/{d['records']} segments equal")
        mv = (cobol.get("MVSWAIT", b""), java.get("MVSWAIT", b""))  # #11193: the wait value each side's MVSWAIT got
        if mv[0] != mv[1]:
            d = run["outputs"]["MVSWAIT"] = _compare_logged("wait value", *mv)
            why.append(f"MVSWAIT: {_first_logged(d)}")
        ids = (cobol.get("DLI CHKP", b""), java.get("DLI CHKP", b""))  # #11193: the checkpoint IDs, in call order
        if ids[0] != ids[1]:
            d = run["outputs"]["DLI CHKP"] = _compare_logged("CHKP ID (hex)", *ids)
            why.append(f"DLI CHKP: {d['equal']}/{d['records']} IDs equal; {_first_logged(d)}")
        # #4507: what Db2 answered each side's statements (not a run with planned SQL faults: those are compared as
        # fired faults)
        if (case.get("db2") or {}).get("compare_sql") and not (fault or {}).get("sql_plan"):
            q = equivalence_db2.compare_outcomes(
                equivalence_db2.cobol_outcomes(cobol.get("SQL", b"").decode("latin-1")),
                equivalence_db2.java_outcomes(java.get("SQL", b"").decode("latin-1")),
            )
            run["outputs"]["SQL"] = q
            if q["equal"] != q["statements"]:
                why.append(f"SQL: {q['equal']}/{q['statements']} statements answered alike")
    if case.get("sysout", True):  # #4056: the job log too, after an abend as well (its messages say why)
        s = compare_sysout(cobol.get("SYSOUT", b""), java.get("SYSOUT", b""), data_encoding(case))
        run["sysout"] = s
        if s["compared"] and s["diffs"]:
            why.append(f"SYSOUT: {s['equal']}/{s['lines']} lines equal")
    run["ok"] = not why
    ends = (f"both ABEND {abend['cobol']}" if abend["cobol"] and abend["cobol"] == abend["java"]
            else f"both end RETURN-CODE {rc['cobol']}" if not why else "")  # fmt: skip
    run["summary"] = "; ".join(why) if why else ends
    if run.get("sign_equivalent"):
        run["summary"] += " (C10: " + ", ".join(f"{dd} {n} sign bytes F/C" for dd, n in run["sign_equivalent"].items())
        run["summary"] += ")"
    return run


def _compare_logged(field: str, cobol: bytes, java: bytes) -> dict[str, Any]:
    """#11193: two logs of one value per call, as the record-by-record shape the report writers read."""
    a, b = (side.decode("ascii", "replace").split() for side in (cobol, java))
    diffs: list[dict[str, Any]] = []
    for n in range(max(len(a), len(b))):
        if n >= len(a) or n >= len(b):
            diffs.append({"record": n + 1, "missing": "cobol" if n >= len(a) else "java"})
        elif a[n] != b[n]:
            diffs.append({"record": n + 1, "fields": [{"field": field, "cobol": a[n], "java": b[n]}]})
    records = max(len(a), len(b))
    return {"records": records, "equal": records - len(diffs), "diffs": diffs}


def _first_logged(d: dict[str, Any]) -> str:
    """The first difference _compare_logged found, as one line of the run's summary."""
    if not d["diffs"]:
        return "differs in layout only"
    x = d["diffs"][0]
    if x.get("missing"):
        return f"call {x['record']} missing on {x['missing']}"
    return f"call {x['record']}: COBOL {x['fields'][0]['cobol']!r}, Java {x['fields'][0]['java']!r}"


def _compare_tables(case: dict[str, Any], cobol: dict[str, bytes], java: dict[str, bytes], run: dict[str, Any],
                    why: list[str]) -> None:  # fmt: skip
    """Each compared Db2 table: its rows, as text, line by line."""
    for t in (case.get("db2") or {}).get("compare", []):
        d = equivalence_db2.diff_dump(cobol.get(f"DB2 {t}", b""), java.get(f"DB2 {t}", b""))
        run["outputs"][f"DB2 {t}"] = d
        diffs, rows = d["diffs"], d["records"]
        if diffs:
            why.append(f"DB2 {t}: {rows - len(diffs)}/{rows} rows equal")


# ---- CLI -----------------------------------------------------------------------------
def load_case(name: str, case_file: Path | None = None) -> dict[str, Any]:
    """The case `name`, from its case.json -- or from `case_file` (#4049: a candidate the test-strengthening loop
    wrote), with the case's own directory still the home of its inputs and its port."""
    path = case_file or CASES / name / "case.json"
    if (
        case_file is None and not path.is_file()
    ):  # #4268: a job case is CASES/jobs/NAME.json (no */case.json glob sees it)
        path = CASES / "jobs" / f"{name}.json"
    case = json.loads(path.read_text(encoding="utf-8"))
    case["name"] = name
    return case


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("case")
    r.add_argument("--keep", type=Path, help="work directory to keep (default: a temporary one)")
    r.add_argument("--cobol-only", action="store_true", help="run the COBOL side and print its outputs' shape")
    r.add_argument(
        "--port",
        type=Path,
        help="a port directory to prove instead of the case's own (laid out under com/gitgalaxy/modernized)",
    )
    r.add_argument("--environments", help="#3821: JVM environments to run the Java side under: NAME,NAME | "
                   "all | LOCALE/TZ (default: the case's `environments`, else `default`)")  # fmt: skip
    r.add_argument("--source-encoding", help="#3815: the COBOL sources' code page (default: the case's "
                   "`source_encoding`, else the engine's read_source ladder: BOM, UTF-8, cp1252, Latin-1)")  # fmt: skip
    r.add_argument("--data-encoding", help="#3815: the record bytes' code page, e.g. cp277, utf-8 (default: "
                   "the case's `data_encoding`, else latin-1)")  # fmt: skip
    r.add_argument("--faults", help="#4023 follow-up: the case's fault runs to run as well: all (default) | none | "
                   "NAME,NAME")  # fmt: skip
    r.add_argument("--sql-faults", default="auto", choices=("auto", "declared", "none"),
                   help="#4173: a Db2 case's SQL faults: auto (default: one more run per SQL statement the case "
                   "executes, it failing) | declared (the case's own sql_faults only) | none")  # fmt: skip
    r.add_argument("--case-file", type=Path, help="#4049: prove this case.json instead of the case's own (its "
                   "inputs and port still come from the case's directory)")  # fmt: skip
    r.add_argument("--reuse", type=Path, help="an earlier run's --keep directory of this case: its COBOL side "
                   "(each step whose run.sh is identical) and its generated project, re-overlaid with the port "
                   "(mutation testing: many ports of one case)")  # fmt: skip
    r.add_argument("--first-difference", action="store_true", help="stop at the first run that differs: the "
                   "verdict is the same, the report names only that run (mutation testing)")  # fmt: skip
    r.add_argument("--one-jvm", action=argparse.BooleanOptionalAction, default=False, help="a batch proof's runs in "
                   "the first environment (it, the faults, the entries), or a call / CICS proof's runs (task, facade), "
                   "in one JVM, each on a fresh Spring context, instead of a JVM each; Db2 / IMS cases and a project "
                   "that cannot run without Maven keep a JVM per run")  # fmt: skip
    r.add_argument("--generated-only", action="store_true",
                   help="run the generated service as generated (no port): the generator's own baseline")  # fmt: skip
    r.add_argument("--no-facades", action="store_true", help="#4449: a CICS case's port is proven through runTask "
                   "only, without the java-facade side (every scenario again through the program's deployed entry "
                   "point: handleTransaction / handleLink)")  # fmt: skip
    r.add_argument("--record", action="store_true", help="#4048: write the case's evidence record "
                   "(tests/equivalence/CASE/evidence.json) from this run -- the committed port on the committed case "
                   "only")  # fmt: skip
    r.add_argument("--corpus-dir", type=Path, help="#4269: the corpus is this directory (a git checkout), not the "
                   "manifest's clone -- a synthetic estate pinning a construct no corpus program uses (its test "
                   "translates and proves it); never with --record")  # fmt: skip
    sub.add_parser("list")
    args = ap.parse_args()
    if args.cmd == "list":
        for p in sorted(CASES.glob("*/case.json")):
            print(p.parent.name)
        return 0
    import mainframe_corpus as mc

    if args.record and (args.port or args.case_file or args.reuse or args.first_difference or args.generated_only
                        or args.cobol_only or args.faults not in (None, "all") or args.environments
                        or args.sql_faults != "auto" or args.source_encoding or args.data_encoding
                        or args.no_facades or args.corpus_dir):  # fmt: skip
        raise SystemExit(
            "--record proves the committed port on the committed case as it is: drop --port / "
            "--case-file / --reuse / --first-difference / --generated-only / --cobol-only / --no-facades / --corpus-dir "
            "and the overrides"
        )
    case = load_case(args.case, args.case_file)
    for key in ("source_encoding", "data_encoding"):  # #3815: the CLI overrides the case
        if getattr(args, key):
            case[key] = getattr(args, key)
    if case.get("kind") == "job":  # #4268: batch steps chained through datasets, each with its own corpus
        if args.record or args.port or args.reuse or args.case_file:
            raise SystemExit("a job case: no --record / --port / --reuse / --case-file (they name one step's port)")
        import equivalence_job

        work = equivalence_job.work_dir(args.keep, args.case)
        return equivalence_job.run_case(
            sys.modules[__name__], case, work, port=not args.generated_only, cobol_only=args.cobol_only
        )
    data_encoding(case)  # a bad declaration fails here, not after the COBOL build
    if args.corpus_dir:  # #4269: a synthetic estate (a test's), not a manifest corpus
        corpus = args.corpus_dir.resolve()
    else:
        (corpus_entry,) = mc.select([case["corpus"]])
        corpus = mc.require_clone(corpus_entry)
    if not args.cobol_only:  # #4271: NUMPROC(PFD) only through a det port's guard (register C5)
        port_dir = None if args.generated_only else args.port or CASES / case.get("port_from", case["name"]) / "port"
        program_text = read_program(case, program_file(case, corpus))[0]
        numproc_guard(case, program_text, port_dir)
        # #4706: an option this port's proof cannot claim (TRUNC(OPT) without the det runtime's stop): declared
        args.option_differences = option_differences(case, program_text, port_dir)
        args.declared_differences = declared_difference_records(case)  # #7646
        for d in [*args.option_differences, *args.declared_differences]:
            print(f"{case['name']}: declared difference -- {d['note']}")
    if case.get("db2"):  # a database of the pool to this case alone (parallel runs take the others, or wait)
        with equivalence_common.phase("db2_lock_wait"):  # #5882
            equivalence_db2.hold_lock()
    work = args.keep or Path(tempfile.mkdtemp(prefix=f"equiv_{args.case}_"))
    if args.reuse:
        reuse(work, args.reuse)
        equivalence_oracle.adopt_from(case, args.reuse)  # #4309: the COBOL outputs, and so the oracle, are EARLIER's
    else:
        build_image()
    if case.get("kind") == "call":  # #4023 follow-up: a CALLed subprogram, driven through its USING items
        import equivalence_call as ecall

        return _recorded(args, work, ecall.run_case(case, corpus, work, port=not args.generated_only,
                                                    port_dir=args.port, cobol_only=args.cobol_only,
                                                    one_jvm=args.one_jvm))  # fmt: skip
    if case.get("kind") == "cics":  # #3754: an online program, run as tasks under the stub CICS runtime
        import equivalence_cics as ec

        return _recorded(args, work, ec.run_case(case, corpus, work, port=not args.generated_only,
                                                 port_dir=args.port, cobol_only=args.cobol_only,
                                                 sql_faults=args.sql_faults,
                                                 facades=not args.no_facades,
                                                 one_jvm=args.one_jvm))  # fmt: skip
    faults = selected_faults(case, args.faults)
    has_faults = bool(faults) or (bool(case.get("db2")) and args.sql_faults == "auto" and args.faults != "none")
    if case.get("db2"):  # the case's tables, created from its DDL on the harness's Db2 (equivalence_db2.py)
        with equivalence_common.phase("db2_create"):  # #5882
            equivalence_db2.create(case, corpus)
        cobol_image, cobol_docker_args = equivalence_db2.COBOL_IMAGE, tuple(equivalence_db2.cobol_docker_args(case))
    else:
        cobol_image, cobol_docker_args = IMAGE, ()
    with equivalence_common.CobolSession(work, cobol_image, cobol_docker_args) as cobol_session:
        try:
            with equivalence_common.phase("cobol_run"):
                cobol = run_cobol(
                    case, corpus, work / "cobol", cobol_session=cobol_session, compile_fault_stub=has_faults
                )
        except RuntimeError as e:
            failed = cobc_failure_report(case, work / "cobol", str(e))
            if failed is None:
                raise
            (work / "report.json").write_text(json.dumps(failed, indent=2) + "\n", encoding="utf-8")
            print(f"{case['program']}: cobc did not compile it -- see {work / 'report.json'}")
            return _recorded(args, work, 1)
        if case.get("db2") and args.sql_faults != "none":  # #4173: the case's SQL faults, resolved to their statements
            import equivalence_cics as ec

            table = (work / "cobol" / "stmts.txt").read_text(encoding="latin-1")
            for f in faults:
                if f.get("sql_faults"):
                    f["sql_plan"] = ec.sql_fault_plan(case, {"name": f["name"], **f}, table)
            if args.sql_faults == "auto" and args.faults != "none":
                faults = [*faults, *enumerated_batch_sql_faults(work / "cobol", table)]
        cobol_faults, unrunnable = {}, {}
        for f in faults:
            try:
                with equivalence_common.phase("cobol_fault_runs"):  # #5882
                    cobol_faults[f["name"]] = run_cobol(
                        case, corpus, work / "faults" / f["name"] / "cobol", f,
                        shared=work / "cobol", cobol_session=cobol_session,
                    )  # fmt: skip
            except RuntimeError as e:
                # #5561: a derived SQL fault whose oracle run is "not runnable faithfully" (BANKDATA's failed DELETE
                # shows SQLERRMC(1:SQLERRML), length 0 under an injected fault: X8) has no oracle: named in the report,
                # never proven or guessed. A declared fault, or any other failure, still stops the proof.
                if not f.get("derived") or "not runnable faithfully" not in str(e):
                    raise
                unrunnable[f["name"]] = str(e).strip().splitlines()[0]
    faults = [f for f in faults if f["name"] in cobol_faults]
    if args.cobol_only:
        for name, res in [("", cobol), *cobol_faults.items()]:
            for dd, data in res.items():
                if dd in ("RETURN-CODE", "ABEND", "FAULTS"):
                    what = data.decode().strip() or "(none)"
                elif dd in case["datasets"]:
                    what = f"{len(data)} bytes, {len(data) // case['datasets'][dd]['reclen']} records"
                else:  # SYSOUT (#4056): lines, not records
                    lines = data.count(b"\n")  # (no backslash inside an f-string: Python < 3.12)
                    what = f"{len(data)} bytes, {lines} lines"
                print(f"{'fault ' + name + ' ' if name else ''}{dd}: {what}")
        return 0
    import equivalence_java as ej

    envs = _environments(args.environments, case)
    order_env = os.environ.get("GITGALAXY_FAULTS_ORDER", "")
    if args.first_difference and order_env:
        rank = {name: i for i, name in enumerate(order_env.split(",")) if name}
        faults = sorted(faults, key=lambda f: rank.get(f["name"], len(rank)))
    by_name = {f"fault:{f['name']}": f for f in faults}
    entries = ej.entry_names(case)  # #4048 follow-up: the step once more through each entry method

    def differs(name: str, java: dict[str, bytes]) -> bool:
        f = by_name.get(name)
        return not compare_run(case, corpus, cobol_faults[f["name"]] if f else cobol, java, fault=f)["ok"]

    try:
        with equivalence_common.phase("java_runs"):  # #5882: the build, then every run (environments, faults, entries)
            runs = ej.run_java_environments(case, corpus, work / "java", work / "cobol", envs,
                                            port=not args.generated_only, port_dir=args.port,
                                            faults=tuple((f["name"], fault_plan(f), "\n".join(f.get("sql_plan", [])), run_parm(case, f) if f.get("parm") is not None else "", f["sysin"] if f.get("sysin") is not None else "", fault_dli_dir(work, f), fault_mq_cfg(case, f))
                                                         for f in faults),
                                            stop=differs if args.first_difference else None,
                                            entries=tuple(entries), one_jvm=args.one_jvm)  # fmt: skip
    except RuntimeError as e:  # the port does not compile, or its run fails: the loop's feedback, not a crash
        write_java_failure(case, work, str(e))
        return _recorded(args, work, 1)
    report: dict[str, Any] = {"case": args.case, "program": case["program"], "outputs": {},
                              "java": "generated" if args.generated_only else "ported", "collation": COLLATION,
                              "port": str(args.port) if args.port else f"tests/equivalence/{args.case}/port"}  # fmt: skip
    ok = True
    made = [e for e in envs if e["name"] in runs]  # --first-difference: the runs after the first difference
    faults_made = [f for f in faults if f"fault:{f['name']}" in runs]  # are not made
    entries_made = [e for e in entries if f"entry:{e}" in runs]
    if len(made) < len(envs) or len(faults_made) < len(faults) or len(entries_made) < len(entries):
        report["stopped"] = (
            f"at the first difference: {len(made) + len(faults_made) + len(entries_made)} of "
            f"{len(envs) + len(faults) + len(entries)} runs"
        )
    for i, env in enumerate(made):
        run = compare_run(case, corpus, cobol, runs[env["name"]])
        if i == 0:  # the first environment's outputs are the report's, as before #3821
            report["return_code"], report["outputs"], report["abend"] = run["return_code"], run["outputs"], run["abend"]
            report["sysout"] = run.get("sysout")
            if "second_run" in run:  # #11415
                report["second_run"] = run["second_run"]
        report.setdefault("environments", []).append({**env, "ok": run["ok"], "return_code": run["return_code"],
                                                      "outputs": run["outputs"], "abend": run["abend"]})  # fmt: skip
        ok &= run["ok"]
    for f in faults_made:  # #4023 follow-up: each fault run, proven like the normal one
        run = compare_run(case, corpus, cobol_faults[f["name"]], runs[f"fault:{f['name']}"], fault=f)
        report.setdefault("faults", []).append({"name": f["name"], "why": f.get("why", ""), "plan": fault_plan(f)
                                                .strip().splitlines() + ([f"PARM {f['parm']}"] if f.get("parm") is not None else [])
                                                + ([f"SYSIN {f['sysin']}"] if f.get("sysin") is not None else []),
                                                **run})  # fmt: skip
        ok &= run["ok"]
    whys = {e["method"]: e.get("why", "") for e in case.get("entries", [])}
    for e in entries_made:  # #4048 follow-up: each entry run, against the same COBOL run as the normal one
        run = compare_run(case, corpus, cobol, runs[f"entry:{e}"])
        report.setdefault("entries", []).append({"method": e, "why": whys[e], **run})
        ok &= run["ok"]
    rc = report["return_code"]
    report["proven"] = ok
    traces = [work / "cobol" / cov.TRACE_NAME] + [
        work / "faults" / f["name"] / "cobol" / cov.TRACE_NAME for f in faults
    ]
    with equivalence_common.phase("coverage"):
        report["coverage"] = cobol_coverage(case, corpus, traces, work / "coverage.json")  # #4023, every run together
    if unrunnable:  # only when non-empty (python-test-traps.md): a case with none keeps its report as it was
        report["unrunnable_faults"] = unrunnable
    report["runs"] = 1 + len(faults)
    report["oracle"] = equivalence_oracle.for_case(case)  # #4309: which GnuCOBOL produced the expected outputs
    report["feedback"] = feedback_md(report) if not ok else ""
    (work / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (work / "report.md").write_text(report_markdown(case, report), encoding="utf-8")
    if report["abend"]["cobol"] or report["abend"]["java"]:
        print(f"{case['program']} ABEND: COBOL {report['abend']['cobol']}, Java {report['abend']['java']}")
    print(
        f"{case['program']} RETURN-CODE: COBOL {rc['cobol']}, Java {rc['java']}"
        + ("" if rc["cobol"] == rc["java"] else "  <-- differs")
    )
    for dd, d in report["outputs"].items():
        print(f"{case['program']} {dd}: {d['equal']}/{d['records']} records equal")
        for x in d["diffs"][:10]:
            print(f"   record {x['record']}: {(x.get('missing') and 'missing on ' + x['missing']) or x['fields'][:4]}")
    s = report.get("sysout")
    if s:
        print(f"{case['program']} SYSOUT: " + (f"{s['equal']}/{s['lines']} lines equal" if s["compared"]
                                               else f"not compared -- {s['why']}"))  # fmt: skip
        for x in s.get("diffs", [])[:5]:
            print(f"   line {x['line']}: COBOL {x['cobol']!r}, Java {x['java']!r}")
    if len(envs) > 1:
        for e in report["environments"]:
            print(f"{case['program']} under {e['name']} ({e['locale']}, {e['tz']}): "
                  f"{'equal to COBOL' if e['ok'] else 'DIFFERS'}")  # fmt: skip
    if report.get("second_run"):
        second = report["second_run"]
        print(f"{case['program']} second run: {'equal' if second['ok'] else 'DIFFERS'} -- {second['summary']}")
    for f in report.get("faults", []):
        print(f"{case['program']} fault {f['name']}: {'equal' if f['ok'] else 'DIFFERS'} -- {f['summary']}")
    for e in report.get("entries", []):
        print(f"{case['program']} entry {e['method']}(): {'equal' if e['ok'] else 'DIFFERS'} -- {e['summary']}")
    if report["coverage"]:
        print(f"{case['program']} COBOL coverage: {cov.headline(report['coverage'], report['runs'], ok)}")
    print(f"report: {work / 'report.json'}")
    return _recorded(args, work, 0 if ok else 1)


def _collect_runtime_rules(work: Path) -> dict[str, Any] | None:
    """#4713: Merge cobolrt RuleTelemetry dumps written during this proof run into a summary."""
    counts: dict[str, int] = {}
    for p in sorted(work.rglob("RUNTIME-RULES")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, int) and v > 0:
                    counts[str(k)] = counts.get(str(k), 0) + v
    if not counts:
        return None
    import cobolrt_exit_report

    return cobolrt_exit_report.summarize_runtime_rules(counts)


def _collect_runtime_rule_sites(work: Path) -> dict[str, dict[str, int]]:
    """#10821: merge the per-call-site dumps (GITGALAXY_TELEMETRY_SITES runs) into {"File.java:line": {rule: hits}}."""
    sites: dict[str, dict[str, int]] = {}
    for p in sorted(work.rglob("RUNTIME-RULE-SITES")):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for site, rules in data.items() if isinstance(data, dict) else []:
            if not isinstance(rules, dict):
                continue
            into = sites.setdefault(str(site), {})
            for k, v in rules.items():
                if isinstance(v, int) and v > 0:
                    into[str(k)] = into.get(str(k), 0) + v
    return sites


def _recorded(args: argparse.Namespace, work: Path, rc: int) -> int:
    """#4048 `--record`: the evidence record of the run just made (report.json in `work`), proven or not."""
    report_file = work / "report.json"
    equivalence_common.write_phases(work)  # #5882: where this proof's time went (phases.json, not the report)
    rule_sites = _collect_runtime_rule_sites(work)
    if rule_sites:  # #10821: beside the report, not in it (one entry per executed call site)
        (work / "runtime_rule_sites.json").write_text(json.dumps(rule_sites, indent=1, sort_keys=True) + "\n",
                                                      encoding="utf-8")  # fmt: skip
    if report_file.is_file():
        rt_rules = _collect_runtime_rules(work)
        if rt_rules is not None:  # #4713: runtime rules exercised during this proof
            report = json.loads(report_file.read_text(encoding="utf-8"))
            report["runtime_rules"] = rt_rules
            report_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if getattr(args, "option_differences", None) and report_file.is_file():  # #4706: what the proof cannot claim
        report = json.loads(report_file.read_text(encoding="utf-8"))
        report["option_differences"] = args.option_differences
        report_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if getattr(args, "declared_differences", None) and report_file.is_file():  # #7646: the case's own declarations
        report = json.loads(report_file.read_text(encoding="utf-8"))
        report["declared_differences"] = args.declared_differences
        report_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if getattr(args, "record", False) and report_file.is_file():
        import evidence

        rec = evidence.record_equivalence_run(args.case, work)
        st = evidence.status(rec, evidence.equivalence_target(args.case))
        print(f"evidence: {evidence.rel_path(evidence.equivalence_target(args.case).record)} -- {st['status']}"
              + (f" ({'; '.join(st['reasons'])})" if st["reasons"] else ""))  # fmt: skip
    return rc


if __name__ == "__main__":
    sys.exit(main())
