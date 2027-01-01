"""A multi-step job as an equivalence case (#4268): `"kind": "job"`, `"steps"` = batch cases run in order, a step's
`"feeds"` naming the datasets it reads from an earlier step's output, `"inputs"` {DD: file beside the job case} replacing a
dataset's input (the parameter card the job's JCL shares between steps).

    {"kind": "job", "job": "TRANREPT",
     "steps": [{"case": "sort-step"},
               {"case": "report-step", "feeds": {"TRANFILE": {"step": "sort-step", "dd": "SORTOUT"}}}]}

Each step is proven like a batch case on its own (COBOL under GnuCOBOL, then the port, every compared output and the
RETURN-CODE), and what a step reads from an earlier step is the COBOL side's output of that step, the very bytes the
Java side is given too. If every step's Java output equals its COBOL output, the Java job's chain equals the COBOL
job's chain; that composition is the claim, nothing about a step that a standalone proof does not already make.

A step that abends has no output to feed: the job stops there and is not proven (what an abended step leaves in its
datasets is not defined, equivalence.compare_run).

An INDEXED (VSAM-style) dataset may be fed (#8879), including one the earlier step opens I-O (a KSDS it reads and
REWRITEs): what is fed is the earlier step's COBOL-side unload (`ul<DD>`, primary-key order), staged as the same
fixed-length lines and loaded, keyed as the next step's SELECT declares (`keys`), into both sides. Same composition
claim as a sequential feed. A step may be a batch case with `subprograms` (#8884: a static CALL of a COBOL program in
its estate, as CBSTM03A CALLs CBSTM03B): the harness hands the whole case to both sides, so each compiles / translates
the subprograms exactly as the step's own proof does. An IMS or Db2 step is accepted alone, as its JCL job's own step
(`job` equals the case's `job`, and the step carries nothing but its case): the stub's databases, or the tables of a real
Db2 created from the case's DDL, are compared as the step case's are (#10497). A Db2 step may also be the LAST step of
its job behind IDCAMS steps only (#11322, CBSA BANKDATA), which touch no table; it may be fed a cluster they defined.
A CICS step (#11324 S4) is one task of an online case:
`cics` names the scenario and states each file it hands in or out; `feeds` / `inputs` fill its datasets and a `compare`
file is its output, as the COBOL task left it (`_cics_step`). Refused by name: a CICS case without `cics`, a `kind: call`
step, an IMS or Db2 step in a chain that does not name its job (`equivalence_job_ims.py` and `equivalence_job_db2.py` hand its database on), a feed between an indexed and a sequential dataset, indexed feeds whose keys or record lengths differ, a feed from a step that is not earlier or a dataset that
step does not compare, record lengths that differ across a feed, a fault run on a step (a fault plan names one step's
datasets; not modelled in the job). A step that abended feeds nothing (the job stops). An `inputs` value beginning
`@corpus/` names a file in the step's corpus (CardDemo's shipped data) instead of one beside the job case.
A job may declare `"ibm_stops": {"step": case, "reason": "ICE043A"}` (#8884, CREASTMT): that lowered DFSORT step writes
fewer bytes than a later step's DD LRECL, so IBM ends the step (ICE043A reason 9, SC23-6879) and COND=(0,NE) bypasses the
rest. The step ends normally, so the DDs it made NEW stay, empty (`ibm_stop_leaves`, #12139). Its `"cond_jcl": {"deck": "@corpus/..", "step": NAME}` (#11323, S3 batch 3) has the harness read that JCL and refuse the
stop unless every later step carries `COND=(0,NE)` (any other COND, a missing one or a JCL `IF` is refused by name).
The harness proves the steps up to it, reports the later ones as not reached, and refuses the declaration when no
later step reads such a short DFSORT output. The job is proven for the steps IBM runs, nothing more. The stop ends the JCL
job that step belongs to (its `job` key, #8885), not the case: a step of a later job runs, and is refused when it reads a step
the stop never reached.
A step may be an IDCAMS step (#8884, `"idcams": {"deck": file beside the job case, "dds": {DD: dataset spec}}`): there is no
COBOL to run, so the oracle is the model of the step (`det/idcams_model.py`, no GnuCOBOL IDCAMS exists), run on the
datasets fed to it; a DD carrying `"cluster": NAME` is a cluster the step starts with (empty), a later step reads its
records (key order for a KSDS) as any other output. The Java runtime of the step (`cobolrt/job/Idcams.java`) runs the same
deck on the same input and must agree with the model line for line (`equivalence_idcams_java.py`: return codes, log,
catalog incl. alternate indexes and paths, datasets, each path's records in alternate-key order, refusals, #8881); with no
JDK the step reports `model_only` and the job is never `proven`. A model refusal, or a nonzero condition code (the
JCL's COND=(0,NE) bypasses the later steps), stops the job. Refused by name: `inputs` (but #10497's, below), a subprogram on such a step, a GDG on a cluster / path DD. A sequential DD may read or write a
generation (`gdg_in` / `gdg_out`, #8885: TRANBKP's REPRO to BKUP(+1), COMBTRAN's REPRO from COMBINED(+1)), and may be fed a KSDS an
IDCAMS step left (read in primary-key order).
An IDCAMS step may say `"assume": ["IDC1646I"]` (#10496, owner 2026-12-08): BLDINDEX's over-RECORDSIZE outcome, which IBM
does not state, is then ASSUMED (`idcams_model.py`) on both sides instead of refused. The step reports `assumed`, the
condition code 4 that assumption gives does not stop it, and the case is NEVER `proven` (it exits 1). Only on a deck file
beside the case, with no `gdg_out`, on the last step of its JCL job, and no later step may read what it left.
A `"restart": {"step": case, "checkid": ID}` job is JOB `RESTART=(step,checkid)` (register X92): the sort step is run from
its start, reports `assumed`, and the job is NEVER `proven`.
`"java_chain": true` on the job (#8888, `equivalence_job_java.py`): each Java step reads what the Java step before wrote.
A lowered DFSORT step may say `"assume": {"outrec_over_lrecl": N}` (#10497, owner 2026-12-09, CardDemo PRTCATBL): its OUTREC
builds more bytes than the JCL's SORTOUT `LRECL=N`, a case IBM states no outcome for (ICE043A reason 9 covers a shorter
OUTREC, register F4). The step is then run as built, reports `assumed`, and the job is NEVER `proven`. Only on the last step
of its JCL job, and no later step may read what it wrote. A job-level `corpus` may sit beside program steps of that corpus.
A program step may say `"assume": {"parm_tail_spaces": N}` (#12139, owner 2026-12-31, register X99): the program reads
N bytes of a shorter `parm`, and the bytes past it are ASSUMED to be spaces. Only the programs in `PARM_TAIL_RULED`
(BDLDRPT); the step reports `assumed` and the job is NEVER `proven`.
The oracle is GnuCOBOL plus our stub, not z/OS; the JCL that wires the steps is the case's `feeds`, not a read job.
An IDCAMS cluster DD fed by an indexed output starts loaded (CardDemo's TRANSACT KSDS from POSTTRAN); a `"path": NAME` DD is
an output only, the records read through that path in alternate-key order (#8881). The catalog lives for one step, so the
deck holds all of a job's IDCAMS commands (TRANIDX STEP20-30).

A job of IDCAMS steps only (#10497, CardDemo's file loads) has no step case to name its corpus, so it says `"corpus"`, and it
may be one step. So may a job whose one step is a lowered DFSORT case (SORTTEST: a utility step, not a program with a
proof of its own); a one-step COBOL program job is refused unless its step case declares the job's own `job` name (CardDemo's
READ jobs, #10497). An IDCAMS job's `deck` may be `@corpus/<jcl>`: EVERY step
of that JCL job, in JCL order, each one its own IDCAMS run with
its own DDs and condition code, the catalog carried from step to step (the Java driver carries its own the same way).
A deck that carries the install's own tokens (GenApp's `<USRHLQ>`) takes their values from the step's `"tokens"` (#11322;
the estate's install procedure gives them, a token the JCL does not hold is refused). A sequential DD named in `"text"` is
fed a text file as a text-mode upload leaves it (one cp037 record per line, each exactly the DD's record length, never
padded or cut), to the data set whose last qualifiers are the file's name. Each step is unconditional or carries
`COND=(0,NE)` or `COND=(n,LT[,step])` naming an earlier step, which bypass nothing while every earlier code is 0; a
step with another code ends the chain.
A `PGM=SDSF` step whose in-stream ISFIN only opens, closes, enables or disables CICS files (CARDFILE, CUSTFILE,
TRANFILE) runs on neither side: its commands are listed in the report as not issued (register X79, ASSUMED).
Leading `PGM=IEFBR14` / `PGM=IEBGENER` steps (DUSRSECJ) run first, in the harness: sequential datasets are carried by DSN
(every one starts absent), DISP creates and deletes them, and IEBGENER copies in-stream (80-byte cp037 cards), DUMMY or
carried SYSUT1 to SYSUT2. That part has no Java side: only the IDCAMS steps after it are compared with Java.
A job whose steps do not read the JCL's own deck (PRTCATBL) has those leading steps run when it says
`"utility_steps": "@corpus/<jcl>"` (beside its job-level `corpus`): the JOB must be the case's `job`, and every dataset
they touch must end deleted, since nothing would carry one into the case's steps.
An `IEBGENER` step AFTER an IDCAMS step (DEFGDGD) is modelled only as a first generation: SYSUT2 `BASE(+1)` with
DISP=(NEW,CATLG), BASE a generation data group an IDCAMS step before it defined, once per base; SYSUT1 is declared in
`sources` ({DSN: {"file": `@corpus/<file>`, "reclen": n}}), each base in `generations` ({BASE: {"reclen": n}}), both checked
against the JCL both ways. It runs in the harness (no Java side), and no later IDCAMS DD may name such a base.
`COND=(0,NE)` is accepted on an IDCAMS step and on such an IEBGENER step: a step ending above 0 stops the case, so where a
step runs here the condition is false.
Refused by name there: any other step that is neither such an SDSF step nor `PGM=IDCAMS` with an in-stream SYSIN (another
utility step after one of those), any other `COND=`, a JCL `IF` / `PROC` / `INCLUDE`, a DD
of the JCL the case does not declare (or the reverse), and a DD wired to another dataset than the JCL's DSN. A step ending
above 0 stops the case. Its `inputs` ({DD: `@corpus/<file>`}) are fixed-block files read byte for byte (the shipped EBCDIC
`.PS`), never text lines. No COBOL runs: the model is the oracle and the Java must agree with it.
A cluster DD of an ESDS or RRDS says `"organization": "ESDS"|"RRDS"` and has no key (ESDSRRDS): the case does not seed it,
the deck must DEFINE it, and it must end as declared. A DD name that stands for different datasets in different JCL steps is
declared per step, `STEP.DD`. A sequential DD may serve two JCL steps only when neither changes its records (what one step
writes is not carried to the next).
Made-up input (owner ruling 2026-12-08, #10497): a sequential DD whose dataset the estate does not ship may say
`"made_up": {DD: {"dsn", "file": beside the job case, "why"}}`, only for the (corpus, job, DSN) in `MADE_UP_INPUTS`.
The file holds one record per line, each exactly `reclen` printable ASCII characters (written in cp037). The step
report says the data and the record length are made up: the proof is of the step on that data, not on the real file.

A job whose last step writes a job to the internal reader (#10497, `equivalence_intrdr.py`) declares it on its IDCAMS
step, `"submits": {"LIB(MEMBER)": "@corpus/<jcl>"}`, and the next step is the submitted job. Between the two only a
dataset both JCLs name carries data. Without `submits` an internal-reader DD is refused.

A job that unloads Db2 tables with IBM's DSNTIAUL (CardDemo TRANEXTR; `assumed`, never `proven`) is one `"dsntiaul"` step that runs every step of the
JCL (#10497, `equivalence_dsntiaul.py`): model against the generated Spring job, on a real Db2, dataset by dataset.
A job that queries Db2 with DSNTEP2 (CBSA BTCHSQL; `assumed` too) is one `"dsntep2"` step (#11322, `equivalence_dsntep2.py`):
the JCL's SQL run by Db2 itself against the generated Spring job, return code and row by row.
A job that makes a PDF with the TXT2PDF exec (CardDemo TXT2PDF1; `assumed` too) is one `"txt2pdf"` step (#11320,
`equivalence_txt2pdf.py`): the generated Spring job's PDF read back against the page its input should give.
A step that runs our own variant of the estate's JCL says so, `"authored": "<how it differs>"`: a cycle credits neither its
job nor any job that reads what it left (`s4_cycle_proofs.py`).
A job that builds a Db2 schema with DSNTIAD (GenApp GENADB2; `assumed` too) is one `"dsntiad"` step (#11322,
`equivalence_dsntiad.py`): the tables, keys, privileges and rows the generated Spring job leaves, against Db2's own.
A job that sends a data set with the batch FTP client (CardDemo FTPJCLS; `assumed` too) is one `"ftp"` step (#10493,
`equivalence_ftp.py`): the file the generated Spring job leaves on a test FTP server, byte for byte.
IEBUPDTE, IEBPTPCH, IEBCOMPR and IEBCOPY steps of one JCL job (BDLDUT3, BDLDUT2; `assumed` too) are one `"ieb"` step (#12139,
`equivalence_iebutil.py`), with the job's IEFBR14 steps and a SORT that IBM ends with ICE222A (register X97, F4): the
model's members, print, data sets and return codes against the generated Spring job's.
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from pathlib import Path
from typing import Any, Callable

import equivalence_gdg as gdg
import equivalence_intrdr as intrdr
import equivalence_job_db2 as job_db2
import equivalence_job_ims as job_ims
import equivalence_job_java as job_java
from equivalence_gdg import Unsupported

from gitgalaxy.core import job_flow, job_submits
from gitgalaxy.tools.cobol_to_java import cobol_to_java_batch_forge as forge
from gitgalaxy.tools.cobol_to_java.det import dfsort
from gitgalaxy.tools.cobol_to_java.det import idcams_model as idc

JOBS = Path(__file__).resolve().parents[1] / "equivalence" / "jobs"


CORPUS_PREFIX = "@corpus/"
GENERATE_INPUT = "@generate"

UTILITIES = ("IEFBR14", "IEBGENER")  # the programs a file-load job may run ahead of its IDCAMS steps (#10497)
_DD_KEYS = {
    "DSN",
    "DSNAME",
    "DISP",
    "DCB",
    "LRECL",
    "RECFM",
    "DSORG",
    "BLKSIZE",
    "UNIT",
    "SPACE",
    "VOL",
    "SYSOUT",
    "DLM",
}
_DSNAME = re.compile(r"[A-Z@#$][A-Z0-9@#$-]{0,7}(\.[A-Z@#$][A-Z0-9@#$-]{0,7})*$")
_CARD = 80  # an in-stream record is a card image

# (corpus, job, DSN) the owner's ruling of 2026-12-08 on #10497 lets a case invent: CardDemo ships no
# AWS.M2.CARDEMO.FTP.TEST. INTRDRJ1 reads it and submits INTRDRJ2 (`equivalence_intrdr.py`), which reads the copy.
MADE_UP_INPUTS = frozenset(
    {
        ("aws-mainframe-modernization-carddemo", "INTRDRJ1", "AWS.M2.CARDEMO.FTP.TEST"),
        ("aws-mainframe-modernization-carddemo", "INTRDRJ2", "AWS.M2.CARDEMO.FTP.TEST.BKUP"),
        ("aws-mainframe-modernization-carddemo", "FTPJCLS", "AWS.M2.CARDEMO.FTP.TEST"),  # owner ruling 2026-12-23
    }
)
MADE_UP_STATEMENT = "the data and the record length are made up (owner ruling 2026-12-08, #10497)"

# The program id `det/dfsort.py` gives a lowered DFSORT step, and what IBM does when that step's fixed-length SORTOUT
# LRECL is larger than the length OUTREC builds (#8884, register F4): the step ends, it never pads.
DFSORT_PROGRAM = "DFSORTST"
# #12139 (owner 2026-12-31, register X99): (corpus, program) -> the bytes it reads of a PARM that may be shorter
PARM_TAIL = "parm_tail_spaces"
PARM_TAIL_RULED = {("estate-crucible", "BDLDRPT"): 8}
# The same for an IEBGENER copy lowered by `det/dfsort.py` (#12139, BDLDINC).
IEBGENER_PROGRAM = "IEBGENER"
DFSORT_SHORT_OUTREC = (
    " (IBM: DFSORT ends the step with ICE043A, reason code 9, 'the record format is fixed length and the output record"
    " length is larger than the input record length or reformatted record length', example OUTREC BUILD=(1,60) with"
    " SORTOUT LRECL=80; z/OS DFSORT Messages, Codes and Diagnosis Guide SC23-6879, ICE043A. It terminates and the JCL's"
    " COND=(0,NE) bypasses the later steps. The manual's remedy is to pad the record with OUTREC; no pad is guessed)"
)


def step_names(job: dict[str, Any]) -> list[str]:
    return [s["case"] for s in job.get("steps", [])]


def is_generated_input(val: Any) -> bool:
    """True when a step `inputs` entry asks for layout-driven record generation (#3804, #4508)."""
    return val == GENERATE_INPUT or (isinstance(val, dict) and val.get("input") == GENERATE_INPUT)


def restart_step(job: dict[str, Any]) -> int | None:
    """The index of the step the job restarts at (`"restart": step_case` or `{"step": step_case}` or `"*"`, #4508).
    Steps before it are skipped in the restarted run (matching `jcl_restart.py`)."""
    spec = job.get("restart")
    if spec is None:
        return None
    target = spec if isinstance(spec, str) else spec.get("step") if isinstance(spec, dict) else None
    if not isinstance(target, str) or not target.strip():
        raise Unsupported(f"restart {spec!r}: needs a step case name, '*', or {{'step': step_case}}")
    names = step_names(job)
    if target == "*":
        return 0 if names else None
    if target not in names:
        raise Unsupported(f"restart {target!r} is not a step of job {job.get('job') or job.get('name')}")
    return names.index(target)


def restart_checkid(job: dict[str, Any]) -> str | None:
    """The checkpoint a `"restart": {"step": ..., "checkid": ...}` resumes from (JOB `RESTART=(step,checkid)`), or None
    for a restart at the start of a step."""
    spec = job.get("restart")
    if not isinstance(spec, dict) or "checkid" not in spec:
        return None
    checkid = spec["checkid"]
    if not isinstance(checkid, str) or not checkid.strip() or spec.get("step") == "*":
        raise Unsupported(f"restart {spec!r}: a checkid is a name, on one named step")
    return checkid


def _pre_restart_needed(job: dict[str, Any], restart_idx: int) -> set[int]:
    """Indices of pre-restart steps whose outputs or GDG generations are consumed at or after `restart_idx`
    (transitively). Those run on the oracle once to materialize the prior run's cataloged datasets before restart."""
    steps = job.get("steps", [])
    names = step_names(job)
    idx_of = {n: i for i, n in enumerate(names)}
    needed: set[int] = set()
    gdg_bases: set[str] = set()
    frontier: list[int] = list(range(restart_idx, len(steps)))
    while frontier:
        cur = frontier.pop()
        s = steps[cur]
        for feed in s.get("feeds", {}).values():
            src = idx_of.get(feed.get("step", ""))
            if src is not None and src < restart_idx and src not in needed:
                needed.add(src)
                frontier.append(src)
        for ref in s.get("gdg_in", {}).values():
            if ref.get("base"):
                gdg_bases.add(ref["base"])
        for i in range(restart_idx):
            if i not in needed and any(b in gdg_bases for b in steps[i].get("gdg_out", {}).values()):
                needed.add(i)
                frontier.append(i)
    return needed


def _aggregate_coverage(per_step: dict[str, dict[str, Any]], batch_steps_ran: int) -> dict[str, Any] | None:
    """Aggregate COBOL paragraph and branch coverage across a job's measured batch steps (#4508)."""
    if not per_step:
        return None
    p_cov = p_live = b_cov = b_tot = 0
    for c in per_step.values():
        para = c.get("paragraphs") or {}
        br = c.get("branches") or {}
        p_cov += int(para.get("covered", 0))
        p_live += int(para.get("live", 0))
        b_cov += int(br.get("covered", 0))
        b_tot += int(br.get("total", 0))
    return {
        "steps_measured": len(per_step),
        "steps_total": batch_steps_ran,
        "paragraphs": {"covered": p_cov, "live": p_live, "pct": round(100.0 * p_cov / p_live, 1) if p_live else None},
        "branches": {"covered": b_cov, "total": b_tot, "pct": round(100.0 * b_cov / b_tot, 1) if b_tot else None},
        "per_step": per_step,
    }


def _load_reused_outputs(reuse: Path, name: str) -> dict[str, bytes] | None:
    """Load a step's exported COBOL output bytes from a baseline job work dir (`--reuse`, #4508)."""
    out_dir = reuse / "outputs" / name
    if not out_dir.is_dir():
        return None
    return {p.name: p.read_bytes() for p in sorted(out_dir.iterdir()) if p.is_file()}


def ibm_stop(job: dict[str, Any]) -> int | None:
    """The index of the step IBM ends the job at (#8884), `"ibm_stops": {"step": case, "reason": "ICE043A"}`, or None.
    Only the ICE043A termination of a lowered DFSORT step is modelled (`check_job` verifies the join is short)."""
    spec = job.get("ibm_stops")
    if spec is None:
        return None
    names = step_names(job)
    if spec.get("reason") != "ICE043A" or spec.get("step") not in names:
        raise Unsupported(f"ibm_stops {spec!r}: needs {{'step': a step case, 'reason': 'ICE043A'}}")
    return names.index(spec["step"])


def _is_short_dfsort_join(src: dict[str, Any], feed: dict[str, Any], spec: dict[str, Any]) -> bool:
    out = src["datasets"].get(feed.get("dd")) or {}
    return src.get("program") == DFSORT_PROGRAM and out.get("reclen", 0) < spec.get("reclen", 0)


def load_steps(job: dict[str, Any], load_case: Any) -> dict[str, dict[str, Any]]:
    """Each step's case by name: `load_case(name)` for a batch step, the pseudo case of an IDCAMS step (its DD specs
    as `datasets`, a cluster DD an indexed one compared as an output) so the feed rules read both alike."""
    out = {}
    for step in job.get("steps", []):
        name = step["case"]
        if "dsntiaul" in step:  # its datasets are the JCL's, read when the case runs
            out[name] = {"kind": "dsntiaul", "program": "DSNTIAUL", "corpus": job.get("corpus"), "db2": step["dsntiaul"].get("db2"),
                         "datasets": {dsn: {"organization": "sequential", "reclen": n, "compare": True}
                                      for dsn, n in step["dsntiaul"].get("leaves", {}).items()}}  # fmt: skip
            continue
        if "dsntep2" in step:  # it reads Db2 and writes a report, no dataset
            out[name] = {"kind": "dsntep2", "program": "DSNTEP2", "corpus": job.get("corpus"),
                         "db2": step["dsntep2"].get("db2"), "datasets": {}}  # fmt: skip
            continue
        if "txt2pdf" in step:  # its datasets are the JCL's, read when the case runs
            reclen = step["txt2pdf"].get("reclen") if isinstance(step["txt2pdf"], dict) else None  # stated in a cycle
            out[name] = {"kind": "txt2pdf", "program": "TXT2PDF", "corpus": job.get("corpus"), "datasets": {
                dd: {"organization": "sequential", "reclen": reclen} for dd in step.get("feeds", {})}}  # fmt: skip
            continue
        if "dsntiad" in step:  # it leaves Db2 tables, no dataset
            out[name] = {"kind": "dsntiad", "program": "DSNTIAD", "corpus": job.get("corpus"),
                         "makes": step["dsntiad"].get("leaves", []), "datasets": {}}  # fmt: skip
            continue
        if "ieb" in step:  # the data sets it reads, by name
            held = spec.get("datasets") if isinstance(spec := step["ieb"], dict) else None
            out[name] = {"kind": "ieb", "program": "IEB utilities", "corpus": job.get("corpus"), "datasets": {
                dsn: {"organization": "sequential", "reclen": n} for dsn, n in (held or {}).items()}}  # fmt: skip
            continue
        if "ftp" in step:  # it leaves a file on a server, no dataset
            out[name] = {"kind": "ftp", "program": "FTP", "corpus": job.get("corpus"), "datasets": {}}
            continue
        spec = step.get("idcams")
        if spec is None:
            # #11415: a case's `second_run` is its own proof's, never the job step's (a reused step has no second run)
            out[name] = {k: v for k, v in load_case(name).items() if k != "second_run"}
            if "cics" in step:
                out[name] = _cics_case(name, out[name], step["cics"])
            continue
        dds = spec.get("dds") if isinstance(spec, dict) else None
        if not isinstance(dds, dict) or not (dds or spec.get("generations")):
            raise Unsupported(f"step {name}: idcams needs {{'deck': file, 'dds': {{DD: spec}}}}")
        out[name] = {"kind": "idcams", "program": "IDCAMS", "datasets": {
            dd: {"organization": "indexed" if "cluster" in d else "sequential",
                 **{k: v for k, v in d.items() if k in ("reclen", "keys", "compare")},
                 **({"compare": True} if "cluster" in d or "path" in d else {}), **({"path": True} if "path" in d else {}),
                 **({"organization": "sequential"} if "organization" in d else {})}  # an ESDS / RRDS has no key
            for dd, d in dds.items()}}  # fmt: skip
    return out


def _cics_case(name: str, case: dict[str, Any], spec: Any) -> dict[str, Any]:
    """A CICS step's case (#11324 S4): the online case with the step's declared files made readable to the feed
    rules. A CICS case names its datasets by DSN and states no layout, so the step states each file it hands in or
    out (`reclen`, `keys` of a KSDS, `compare` on one it leaves); `_cics_step` holds that to what the program's
    own file definitions say."""
    files = spec.get("files") if isinstance(spec, dict) else None
    if (
        not isinstance(files, dict)
        or not (files or (case.get("ims") or case.get("db2")))  # an IMS or Db2 task may hand on its database alone
        or set(spec) - {"shows", "replies"} != {"scenario", "files"}
    ):
        raise Unsupported(f"step {name}: cics needs {{'scenario': one task's name, 'files': {{DSN: layout}}}}")
    datasets = dict(case.get("datasets") or {})
    for dsn, f in files.items():
        reclen = f.get("reclen") if isinstance(f, dict) else None
        if dsn not in datasets or not isinstance(reclen, int) or set(f) - {"reclen", "keys", "compare"}:
            raise Unsupported(f"step {name}: cics file {dsn} must be a dataset of the case with reclen, keys, compare")
        datasets[dsn] = {**datasets[dsn], **f, "organization": "indexed" if f.get("keys") else "sequential"}
    return {**case, "datasets": datasets}


def _cics_task(name: str, case: dict[str, Any], scenario: Any) -> dict[str, Any]:
    """The one task a CICS step runs: a scenario of the case by name, or the screen the job itself types, for one that
    depends on what an earlier step left (a record id the case's own seed does not hold)."""
    named = [sc.get("name") for sc in case.get("scenarios", [])]
    if isinstance(scenario, str):
        if named.count(scenario) != 1:
            raise Unsupported(f"step {name}: {scenario!r} is not one scenario of the case")
        return case["scenarios"][named.index(scenario)]
    stated = isinstance(scenario, dict) and set(scenario) <= {"name", "aid", "commarea", "receive"}
    if not (stated and "aid" in scenario and re.fullmatch(r"[a-z0-9-]+", str(scenario.get("name")))):
        raise Unsupported(f"step {name}: a stated scenario is {{name (a-z, 0-9, -), aid, commarea, receive}}")
    if scenario["name"] in named:
        raise Unsupported(f"step {name}: {scenario['name']!r} is already a scenario of the case: name it instead")
    return scenario


def _cond_ok(operands: str, earlier: list[str] | None = None) -> bool:
    """No COND, `COND=(0,NE)`, or `COND=(n,LT[,step])` naming an earlier step: none bypasses a step where every earlier
    code is 0, which is the only way the case runs on (a step's other code ends the chain)."""
    conds = [v.replace(" ", "").upper() for k, v in job_flow._split(operands) if k == "COND"]
    if not conds or conds == ["(0,NE)"]:
        return True
    m = re.fullmatch(r"\(\d{1,4},LT(?:,([A-Z0-9@#$]{1,8}))?\)", conds[0])
    return len(conds) == 1 and m is not None and (m[1] is None or m[1] in (earlier or []))


def deck_text(spec: dict[str, Any], src: Path) -> str:
    """The corpus JCL of an IDCAMS step, its install tokens (`"tokens": {"<USRHLQ>": value}`, the values the estate's
    own install procedure gives them) replaced. A token the JCL does not hold is refused."""
    text = src.read_text(encoding="latin-1")
    for token, value in (spec.get("tokens") or {}).items():
        if token not in text:
            raise Unsupported(f"{spec['deck']} has no token {token}")
        text = text.replace(token, value)
    return text


def jcl_idcams_steps(
    text: str,
    not_issued: list[str] | None = None,
    step_ids: list[str] | None = None,
    geners: list[tuple[str, int, dict[str, tuple[int, str]]]] | None = None,
) -> list[tuple[str, dict[str, str | None]]]:
    """(in-stream SYSIN, {DD: DSN}) of each IDCAMS step, in JCL order, of a job whose other steps are only SDSF file
    state commands (#10497); those are appended to `not_issued`, each IDCAMS step's name to `step_ids`. SYSIN and SYSPRINT are the deck and the listing, not
    datasets of the step. With `geners`, an IEBGENER step after an IDCAMS step is appended to it as (step name, IDCAMS
    steps before it, {DD: (line, operands)}) for `jcl_generation_steps`."""
    code = text.replace("\r\n", "\n")
    bodies = job_flow._instream_bodies(code, None)
    steps: list[tuple[list[str], dict[str, str | None]]] = []
    sdsf: list[tuple[str, list[str]]] = []  # (step name, its in-stream ISFIN decks)
    executed: list[str] = []  # the steps before this one, which a COND may name
    in_sdsf = in_gener = False
    last_dd = ""
    for no, name, op, operands in job_flow._statements(code):
        if op in ("IF", "PROC", "INCLUDE"):
            raise Unsupported(f"the JCL deck's job has a {op} statement")
        if op == "EXEC":
            program = operands.split(",")[0].strip().upper()
            in_sdsf = program == "PGM=SDSF"
            in_gener = False
            cond_ok = _cond_ok(operands, executed)
            executed.append(name)
            if in_sdsf and operands.strip().upper() == program:
                sdsf.append((name, []))
            elif program == "PGM=IDCAMS" and cond_ok:
                steps.append(([], {}))
                if step_ids is not None:
                    step_ids.append(name)
            elif program == "PGM=IEBGENER" and geners is not None and steps and cond_ok:
                extra = [k or v for k, v in job_flow._split(operands)[1:] if k not in ("REGION", "TIME", "COND")]
                if extra:
                    raise Unsupported(f"JCL step {name}: EXEC {extra[0]} on a IEBGENER step is not modelled")
                in_gener = True
                geners.append((name, len(steps), {}))
            else:
                raise Unsupported(
                    f"JCL step {name}: only an unconditional EXEC PGM=IDCAMS (or COND=(0,NE) / (n,LT,step)), or PGM=SDSF with no other operand, "
                    f"is modelled ({operands})"
                )
            last_dd = ""
        elif op == "DD":
            if not name:
                raise Unsupported(f"a concatenated DD ({last_dd}) is not modelled")
            last_dd = name
            if not steps and not sdsf:
                raise Unsupported(f"DD {name} comes before the first step")
            if in_gener:
                if name in geners[-1][2]:
                    raise Unsupported(f"JCL step {geners[-1][0]}: a repeated DD is not modelled")
                geners[-1][2][name] = (no, operands)
            elif in_sdsf:
                if name == "ISFIN" and no in bodies:
                    sdsf[-1][1].append(bodies[no])
                elif name != "STEPLIB" and (name == "ISFIN" or "SYSOUT" not in dict(job_flow._split(operands))):
                    raise Unsupported(f"JCL step {sdsf[-1][0]}: SDSF DD {name} is neither in-stream ISFIN nor SYSOUT")
            elif name == "SYSIN":
                if no not in bodies:
                    raise Unsupported("an IDCAMS step's SYSIN is not in-stream")
                # IDCAMS reads SYSIN up to column 72 (its default margins)
                steps[-1][0].append("\n".join(line[:72].rstrip() for line in bodies[no].split("\n")))
            elif name != "SYSPRINT" and "SYSOUT" not in dict(job_flow._split(operands)):  # spool, not a dataset
                dsn = re.search(r"\bDSN(?:AME)?=([^,\s]+)", operands)
                steps[-1][1][name] = dsn[1] if dsn else None
    if not steps or any(len(deck) != 1 for deck, _ in steps):
        raise Unsupported("the JCL job needs an IDCAMS step, each with one in-stream SYSIN")
    for name, decks in sdsf:
        commands = _sdsf_commands(name, decks)
        if not_issued is not None:
            not_issued.extend(commands)
    return [(deck[0], dsns) for deck, dsns in steps]


def _sdsf_commands(step: str, decks: list[str]) -> list[str]:
    """The commands of an SDSF step, each one the forge's modelled CEMT SET FILE shape (register X79): it changes who
    may use a file and none of its records. Anything else is refused by name."""
    commands = [line.strip() for deck in decks for line in deck.split("\n") if line.strip()]
    if len(decks) != 1 or not commands:
        raise Unsupported(f"JCL step {step}: SDSF needs one in-stream ISFIN holding a command")
    if other := next((c for c in commands if not forge._SDSF_FILE_STATE.fullmatch(c)), None):
        raise Unsupported(f"JCL step {step}: SDSF command `{other}` is not a CEMT SET FILE state change")
    return commands


def jcl_utility_steps(text: str) -> tuple[dict[str, tuple[int | None, bytes]], list[str], set[str], str]:
    """Run the job's leading IEFBR14 / IEBGENER steps (#10497). Returns the sequential datasets they leave ({DSN:
    (LRECL, bytes)}; LRECL None for one no step wrote), a line per allocation, every DSN they named, and the JCL from the
    first other step on. Each step is taken to end normally; every dataset starts absent."""
    code = text.replace("\r\n", "\n")
    for dd in job_submits.jcl_intrdr_dds(job_flow._statements(code)):  # whole deck: no step of it may submit a job
        raise Unsupported(
            f"JCL step {dd['step']} DD {dd['name']}: SYSOUT to the internal reader (INTRDR) submits a job, "
            "which is not modelled"
        )
    bodies = job_flow._instream_bodies(code, None)
    steps: list[tuple[str, str, dict[str, tuple[int, str]]]] = []
    before: list[str] = []
    rest = ""
    for no, name, op, operands in job_flow._statements(code):
        if op == "EXEC":
            params = job_flow._split(operands)
            pgm = params[0][1].upper() if params[0][0] == "PGM" else ""
            if pgm not in UTILITIES:
                rest = "\n".join(code.split("\n")[no - 1 :])
                break
            extra = [k or v for k, v in params[1:] if k not in ("REGION", "TIME")]
            if extra:
                raise Unsupported(f"JCL step {name}: EXEC {extra[0]} on a {pgm} step is not modelled")
            steps.append((name, pgm, {}))
        elif op in ("IF", "PROC", "INCLUDE"):
            raise Unsupported(f"the JCL deck's job has a {op} statement")
        elif op == "DD":
            if not steps:
                before.append(name)
            elif not name or name in steps[-1][2]:
                raise Unsupported(f"JCL step {steps[-1][0]}: a concatenated or repeated DD is not modelled")
            else:
                steps[-1][2][name] = (no, operands)
    if not steps:
        return {}, [], set(), code
    if before:
        raise Unsupported(f"DD {before[0]} comes before the first step")
    data: dict[str, tuple[int | None, bytes]] = {}
    ran: list[str] = []
    named: set[str] = set()
    for step, pgm, dds in steps:
        run = _iefbr14 if pgm == "IEFBR14" else _iebgener
        run(step, {dd: _utility_dd(step, dd, ops, bodies.get(no)) for dd, (no, ops) in dds.items()}, data, ran, named)
    return data, ran, named, rest


def job_utility_steps(text: str, job: str | None) -> list[str]:
    """The leading utility steps of a job that declares `utility_steps` (#10497, PRTCATBL's DELDEF), run in the harness;
    a line per allocation. Refused: another JOB than the case's, no such step, a dataset left behind."""
    statements = job_flow._statements(text.replace("\r\n", "\n"))
    if (names := [name for _, name, op, _ in statements if op == "JOB"]) != [job]:
        raise Unsupported(f"utility_steps: the JCL's JOB is {names}, the case's job is {job!r}")
    data, ran, named, _ = jcl_utility_steps(text)
    if not named:
        raise Unsupported(f"utility_steps: job {job} has no leading IEFBR14 / IEBGENER step naming a dataset")
    if data:
        raise Unsupported(
            f"utility_steps: {sorted(data)[0]} is left behind, and nothing carries it to the case's steps"
        )
    return ran


def _utility_dd(step: str, dd: str, operands: str, body: str | None) -> dict[str, Any]:
    ops = job_flow._split(operands)
    keys = {("DSN" if k == "DSNAME" else k): v for k, v in ops if k}
    bare = [v.upper() for k, v in ops if k is None and v]
    unknown = [k for k, _ in ops if k and k not in _DD_KEYS] + [v for v in bare if v not in ("*", "DATA", "DUMMY")]
    if unknown:
        raise Unsupported(f"JCL step {step} DD {dd}: {unknown[0]} is not modelled")
    dsn = keys.get("DSN")
    if dsn is not None and (bare or "SYSOUT" in keys or not _DSNAME.match(dsn)):
        raise Unsupported(f"JCL step {step} DD {dd}: DSN={dsn} (a temporary, member, generation or mixed DD)")
    dcb = dict(job_flow._split(keys.get("DCB", "").strip("()")))
    lrecl = keys.get("LRECL") or dcb.get("LRECL")
    recfm = keys.get("RECFM") or dcb.get("RECFM")
    if recfm not in (None, "F", "FB") or (lrecl is not None and not lrecl.isdigit()):
        raise Unsupported(f"JCL step {step} DD {dd}: only fixed-length records are modelled")
    return {"dsn": dsn, "disp": keys.get("DISP"), "lrecl": None if lrecl is None else int(lrecl),
            "dummy": "DUMMY" in bare, "sysout": "SYSOUT" in keys,
            "instream": body if bare[:1] in (["*"], ["DATA"]) else None}  # fmt: skip


def _allocate(step: str, dd: str, spec: dict[str, Any], data: dict[str, Any]) -> tuple[str, str, bool]:
    """(status, normal-end disposition, existed) of a dataset DD (z/OS MVS JCL Reference, DISP): status NEW when not
    coded; an uncoded disposition deletes a dataset the step created and keeps one that existed; MOD creates an absent
    one."""
    status = job_flow._disp(spec["disp"]) or "NEW"
    existed = spec["dsn"] in data
    normal = job_flow._disp_normal(spec["disp"]) or ("KEEP" if existed else "DELETE")
    if status not in ("NEW", "OLD", "SHR", "MOD") or normal not in ("KEEP", "CATLG", "DELETE"):
        raise Unsupported(f"JCL step {step} DD {dd}: DISP={spec['disp']} is not modelled")
    if status == "NEW" and existed:
        raise Unsupported(f"JCL step {step} DD {dd}: DISP=NEW of {spec['dsn']}, which exists")
    if status in ("OLD", "SHR") and not existed:
        raise Unsupported(f"JCL step {step} DD {dd}: DISP={status} of {spec['dsn']}, which no earlier step left")
    return status, normal, existed


def _end(step: str, spec: dict[str, Any], normal: str, data: dict[str, Any], ran: list[str], named: set[str]) -> None:
    named.add(spec["dsn"])
    if normal == "DELETE":
        data.pop(spec["dsn"], None)
        ran.append(f"{step}: {spec['dsn']} deleted")
    else:
        lrecl, held = data[spec["dsn"]]
        ran.append(f"{step}: {spec['dsn']} kept ({len(held) // lrecl if lrecl else 0} records)")


def _iefbr14(step: str, dds: dict[str, Any], data: dict[str, Any], ran: list[str], named: set[str]) -> None:
    """IEFBR14 does nothing: only the allocation and DISP of its DDs act."""
    for dd, spec in dds.items():
        if spec["dsn"] is None:
            if not (spec["dummy"] or spec["sysout"]):
                raise Unsupported(f"JCL step {step} DD {dd}: neither a dataset, DUMMY nor SYSOUT")
            continue
        _, normal, existed = _allocate(step, dd, spec, data)
        if not existed:
            data[spec["dsn"]] = (spec["lrecl"], b"")
        _end(step, spec, normal, data, ran, named)


def _iebgener(step: str, dds: dict[str, Any], data: dict[str, Any], ran: list[str], named: set[str]) -> None:
    """IEBGENER with no control statement (`dfsort.iebgener`): SYSUT1's records copied to SYSUT2 (SC23-6864)."""
    if set(dds) != {"SYSUT1", "SYSUT2", "SYSIN", "SYSPRINT"}:
        raise Unsupported(f"JCL step {step}: IEBGENER takes SYSUT1, SYSUT2, SYSIN and SYSPRINT, not {sorted(dds)}")
    sysin, out, source = dds["SYSIN"], dds["SYSUT2"], dds["SYSUT1"]
    if not (sysin["dummy"] or sysin["instream"] is not None):
        raise Unsupported(f"JCL step {step}: SYSIN is neither DUMMY nor in-stream")
    dfsort.iebgener(sysin["instream"] or "")
    normal_in = None
    if source["instream"] is not None:
        cards = source["instream"].split("\n") if source["instream"] else []
        if any(not c.isascii() or "\t" in c or len(c) > _CARD for c in cards):
            raise Unsupported(f"JCL step {step}: SYSUT1 has a line that is not an ASCII card image")
        lrecl, records = _CARD, b"".join(c.ljust(_CARD).encode("cp037") for c in cards)
    elif source["dummy"]:
        lrecl, records = out["lrecl"], b""
    elif source["dsn"] is not None:
        status, normal_in, _ = _allocate(step, "SYSUT1", source, data)
        if status not in ("OLD", "SHR") or data[source["dsn"]][0] is None:
            raise Unsupported(f"JCL step {step}: SYSUT1 {source['dsn']} is not an existing dataset with records")
        lrecl, records = data[source["dsn"]]
    else:
        raise Unsupported(f"JCL step {step}: SYSUT1 is neither in-stream, DUMMY nor a dataset")
    if out["dsn"] is None or out["dsn"] == source["dsn"]:
        raise Unsupported(f"JCL step {step}: SYSUT2 must be another dataset than SYSUT1")
    status, normal, _ = _allocate(step, "SYSUT2", out, data)
    held_lrecl, held = data.get(out["dsn"], (None, b""))
    if status not in ("NEW", "MOD") or any(n not in (None, lrecl) for n in (out["lrecl"], held_lrecl)):
        raise Unsupported(f"JCL step {step}: SYSUT2 needs DISP=NEW or MOD and SYSUT1's record length ({lrecl})")
    data[out["dsn"]] = (lrecl, held + records)
    if normal_in is not None:
        _end(step, source, normal_in, data, ran, named)
    _end(step, out, normal, data, ran, named)


def jcl_generation_steps(
    text: str,
    geners: list[tuple[str, int, dict[str, tuple[int, str]]]],
    catalogs: list[dict[str, Any]],
    sources: dict[str, tuple[int, bytes]],
    generations: dict[str, dict[str, Any]],
) -> tuple[list[str], dict[str, bytes]]:
    """Run the IEBGENER steps between IDCAMS steps (`jcl_idcams_steps`, DEFGDGD): each writes the first generation of a
    base the IDCAMS steps before it left in `catalogs` (one per IDCAMS step, all ended 0). Returns a line per allocation
    and {BASE: the generation's records}."""
    bodies = job_flow._instream_bodies(text, None)
    data: dict[str, tuple[int | None, bytes]] = dict(sources)
    ran: list[str] = []
    made: dict[str, bytes] = {}
    read: set[str] = set()
    for step, after, dds in geners:
        no, operands = dds.get("SYSUT2", (0, ""))
        new = re.search(r"\bDSN(?:AME)?=([^,\s()]+)\(\+1\)", operands)
        if not new:
            raise Unsupported(f"JCL step {step}: SYSUT2 after an IDCAMS step must be a new generation BASE(+1)")
        base = new[1]
        if not isinstance(catalogs[after - 1].get(base), idc.Gdg):
            raise Unsupported(f"JCL step {step}: {base} is no generation data group an earlier IDCAMS step defined")
        label = gdg.label(base, 1)
        parsed = {
            dd: _utility_dd(step, dd, ops.replace(new[0], f"DSN={label}") if dd == "SYSUT2" else ops, bodies.get(line))
            for dd, (line, ops) in dds.items()
        }
        disp = parsed["SYSUT2"]["disp"]
        if (job_flow._disp(disp), job_flow._disp_normal(disp)) != ("NEW", "CATLG"):
            raise Unsupported(f"JCL step {step}: a new generation needs DISP=(NEW,CATLG), not {disp}")
        source = parsed.get("SYSUT1", {})
        if source.get("dsn"):
            if job_flow._disp_normal(source["disp"]) == "DELETE":
                raise Unsupported(f"JCL step {step}: SYSUT1 {source['dsn']} is deleted by the step (not modelled)")
            if source["dsn"] not in sources:
                raise Unsupported(f"JCL step {step}: SYSUT1 {source['dsn']} is not one of the case's sources")
            read.add(source["dsn"])
        _iebgener(step, parsed, data, ran, set())
        made[base] = data[label][1]
    if read != set(sources) or set(made) != set(generations):
        raise Unsupported(
            f"the JCL reads {sorted(read)} and writes generations of {sorted(made)}, the case declares "
            f"{sorted(sources)} and {sorted(generations)}"
        )
    for base in made:
        n = generations[base]["reclen"]
        if data[gdg.label(base, 1)][0] != n:
            raise Unsupported(f"generation {base}(+1) is not records of the declared {n} bytes")
    return ran, made


def _check_wiring(step: dict[str, Any], jcl: list[tuple[str, dict[str, str | None]]]) -> None:
    """The case declares the JCL's DDs and no others (a path aside: it is read, not allocated), each wired as the JCL
    wires it: a cluster DD names its DSN, an input file is named for it. `jcl` is already keyed as the case declares
    its DDs (`_as_declared`)."""
    declared = {dd: d for dd, d in step["idcams"]["dds"].items() if "path" not in d}
    wired = {dd: dsn for _, dds in jcl for dd, dsn in dds.items()}
    if set(wired) != set(declared):
        raise Unsupported(f"the JCL allocates {sorted(wired)}, the case declares {sorted(declared)}")
    for _, dds in jcl:
        for dd, dsn in dds.items():
            if dsn != wired[dd]:
                raise Unsupported(f"DD {dd} names two datasets in the job")
    for dd, d in declared.items():
        if "cluster" in d and wired[dd] != d["cluster"]:
            raise Unsupported(f"DD {dd}: the JCL names {wired[dd]}, the case the cluster {d['cluster']}")
    for dd, rel in step.get("inputs", {}).items():
        if dd in step["idcams"].get("text", []):  # uploaded to the data set whose last qualifiers are the file's name
            if wired[dd].upper().endswith("." + Path(rel).name.upper()):
                continue
        if wired[dd] != Path(rel).name:
            raise Unsupported(f"DD {dd}: the JCL names {wired[dd]}, the case feeds it {Path(rel).name}")


def assumed_note(name: str, case: dict, step: dict, checkid: str | None = None) -> dict:
    """The report's `assumed` entry for a step that declares `assume` (#10497), or that the job restarts at checkpoint
    `checkid` (register X92), empty for the others."""
    notes = []
    if PARM_TAIL in step.get("assume", {}):
        notes.append(f"{name}: PARM={step.get('parm', case.get('parm'))!r} is shorter than the {step['assume'][PARM_TAIL]} "
                     "bytes the program reads; the rest is ASSUMED to be spaces (register X99, never proven)")  # fmt: skip
    elif "assume" in step:
        built, lrecl = case["datasets"]["SORTOUT"]["reclen"], step["assume"]["outrec_over_lrecl"]
        notes.append(f"{name}: OUTREC builds {built} bytes against SORTOUT LRECL={lrecl}; IBM states no outcome, "
                     "the step is ASSUMED to write it as built (never proven)")  # fmt: skip
    if checkid is not None:
        notes.append(f"{name}: restarted at checkpoint {checkid}; the sort is run from its start, ASSUMED to write what "
                     "a resume at the checkpoint writes (register X92, never proven)")  # fmt: skip
    return {"assumed": notes} if notes else {}


def _dd_name(key: str) -> str:
    """The DD name of a case's DD key: `OUT`, or `STEP03.OUT` for the DD of one JCL step (a DD name holds no period)."""
    return key.rpartition(".")[2]


def _as_declared(
    jcl: list[tuple[str, dict[str, str | None]]], step_ids: list[str], declared: dict[str, Any]
) -> list[tuple[str, dict[str, str | None]]]:
    """Each JCL step's DDs under the keys the case declares: `STEP.DD` where it declares one, else the DD name."""
    return [
        (deck, {(f"{step}.{dd}" if f"{step}.{dd}" in declared else dd): dsn for dd, dsn in dds.items()})
        for step, (deck, dds) in zip(step_ids, jcl, strict=True)
    ]


def _corpus_file(corpus: Path, dsn: str) -> str | None:
    """`@corpus/<path>` of the one corpus file named for the data set `dsn` (the shipped copy of a sequential data set),
    None when the corpus ships none. Two files of one name are refused: which one the JCL means is not stated."""
    found = sorted(p for p in corpus.rglob(dsn) if p.is_file() and ".git" not in p.relative_to(corpus).parts)
    if len(found) > 1:
        raise Unsupported(f"the JCL names {dsn} and the corpus ships {len(found)} files of that name")
    return f"{CORPUS_PREFIX}{found[0].relative_to(corpus).as_posix()}" if found else None


def read_dd_wiring(job: dict[str, Any], corpus: Path | None) -> dict[str, Any]:
    """S3 batch 1 (#11323): the job with each IDCAMS step's DD-to-dataset wiring read from its `@corpus/` JCL deck, so a
    case states only what the JCL does not (a record length, a key). A step is read when it leaves a cluster DD's data
    set out. A cluster DD (`keys` or `organization`, no
    `cluster`) is the data set the JCL names for that DD; a sequential DD the case neither feeds, makes up nor reads
    from a generation is the corpus file named for the data set the JCL names, when the corpus ships one. What a case
    states itself is kept and still checked against the JCL (`_check_wiring`). A JCL form the readers refuse
    (`jcl_idcams_steps`, `jcl_utility_steps`) is refused by name here, as it is when the step runs."""
    steps = []
    for step in job.get("steps", []):
        spec = step.get("idcams")
        if not (isinstance(spec, dict) and str(spec.get("deck", "")).startswith(CORPUS_PREFIX)
                and isinstance(spec.get("dds"), dict) and corpus is not None):  # fmt: skip
            steps.append(step)
            continue
        if not any(
            "path" not in d and "cluster" not in d and ("keys" in d or "organization" in d)
            for d in spec["dds"].values()
        ):  # a step that states its own clusters reads no wiring
            steps.append(step)
            continue
        if spec.get("generations") or "submits" in step:  # their JCL has IEBGENER / INTRDR forms, read by the step run
            steps.append(step)
            continue
        src = corpus / spec["deck"][len(CORPUS_PREFIX) :]
        if not src.is_file():
            raise Unsupported(f"step {step['case']}: no corpus JCL {spec['deck']}")
        try:
            left, _, _, rest = jcl_utility_steps(deck_text(spec, src))
            step_ids: list[str] = []
            jcl = _as_declared(jcl_idcams_steps(rest, None, step_ids), step_ids, spec["dds"])
        except Unsupported as e:
            raise Unsupported(f"step {step['case']}: {e}") from e
        wired = {dd: dsn for _, dds in jcl for dd, dsn in dds.items() if dsn}
        dds, inputs = {}, dict(step.get("inputs", {}))
        for dd, d in spec["dds"].items():
            if "path" not in d and "cluster" not in d and ("keys" in d or "organization" in d):
                if dd not in wired:
                    raise Unsupported(f"step {step['case']}: DD {dd} names no data set in the JCL")
                d = {"cluster": wired[dd], **d}
            elif (dd in wired and "path" not in d and "cluster" not in d and "keys" not in d and dd not in inputs
                    and not any(dd in step.get(k, {}) for k in ("feeds", "made_up", "gdg_in", "gdg_out"))
                    and wired[dd] not in left  # a data set an earlier utility step leaves is that step's, not the shipped file
                    and (file := _corpus_file(corpus, wired[dd]))):  # fmt: skip
                inputs[dd] = file
            dds[dd] = d
        steps.append({**step, "idcams": {**spec, "dds": dds}, **({"inputs": inputs} if inputs else {})})
    return {**job, "steps": steps}


_GDG_DSN = re.compile(r"^(?P<base>[A-Z0-9@#$.\-]+)\((?P<gen>0|[+-][0-9]+)\)$", re.I)
_DEFINE_GDG = re.compile(r"DEFINE\s+GENERATIONDATAGROUP\b", re.I)


def _gdg_limits(deck: str, bases: list[str]) -> dict[str, int]:
    """LIMIT(n) of each base in `bases`, from the `DEFINE GENERATIONDATAGROUP` statements of an IDCAMS job's text (#11323).
    A base the deck defines twice or not at all is refused by name. SCRATCH / NOSCRATCH / EMPTY are not read: the model
    refuses the roll-off they decide (`equivalence_gdg`), so a run that reaches it stops by name."""
    chunks = _DEFINE_GDG.split(re.sub(r"-[ \t]*\n", " ", deck.replace("\r\n", "\n")))[1:]
    limits: dict[str, int] = {}
    for base in bases:
        named = [c for c in chunks if re.search(rf"\bNAME\(\s*{re.escape(base)}\s*\)", c, re.I)]
        found = [int(m[1]) for c in named if (m := re.search(r"\bLIMIT\(\s*(\d+)\s*\)", c, re.I))]
        if len(named) != 1 or len(found) != 1:
            raise Unsupported(
                f"GDG {base}: the JCL defines it {len(named)} times with {len(found)} LIMIT, one is needed"
            )
        limits[base] = found[0]
    return limits


def _jcl_step_dds(text: str, step: str) -> dict[str, tuple[str, str]]:
    """{DD: (DSN, DISP status)} of the DDs naming a data set in the named EXEC step of a JCL job; a PROC step's override
    DD (`PRC001.FILEOUT`) is under its DD name. Refused: no such step, a repeated DD."""
    out: dict[str, tuple[str, str]] = {}
    seen = False
    for _, name, op, operands in job_flow._statements(text.replace("\r\n", "\n")):
        if op == "EXEC":
            if seen:
                break
            seen = name == step
        elif op == "DD" and seen and name and (dsn := re.search(r"\bDSN(?:AME)?=([^,\s]+)", operands)):
            if _dd_name(name) in out:
                raise Unsupported(f"JCL step {step}: DD {_dd_name(name)} is repeated")
            disp = next((v for k, v in job_flow._split(operands) if k == "DISP"), None)
            out[_dd_name(name)] = (dsn[1], job_flow._disp(disp) or "NEW")
    if not seen and not out:
        raise Unsupported(f"the JCL has no step {step}")
    return out


def read_gdg_wiring(job: dict[str, Any], corpus: Path | None) -> dict[str, Any]:
    """S3 batch 2 (#11323): the generation wiring a case leaves to its JCL. A step with `"gdg_jcl": {"deck": "@corpus/..",
    "step": "STEP"}` gets `gdg_in` / `gdg_out` from the DDs of that JCL step naming `BASE(0)`, `BASE(-n)` or `BASE(+n)`: a DD
    allocated NEW writes the base (`gdg_out`, the model takes only `(+1)`), any other disposition reads it (`gdg_in`). What the
    case states itself is kept and must agree. A `gdgs` entry whose `limit` is `"@corpus/<deck>"` takes the LIMIT of its
    `DEFINE GENERATIONDATAGROUP` in that deck. A JCL form the readers refuse is refused by name here."""

    def _text(ref: Any, what: str) -> str:
        if not (isinstance(ref, str) and ref.startswith(CORPUS_PREFIX)) or corpus is None:
            raise Unsupported(f"{what}: needs an `@corpus/` JCL and the corpus clone")
        src = corpus / ref[len(CORPUS_PREFIX) :]
        if not src.is_file():
            raise Unsupported(f"{what}: no corpus JCL {ref}")
        return src.read_text(encoding="latin-1")

    gdgs = {}
    for base, spec in (job.get("gdgs") or {}).items():
        if isinstance(spec, dict) and isinstance(spec.get("limit"), str) and spec["limit"].startswith(CORPUS_PREFIX):
            spec = {**spec, "limit": _gdg_limits(_text(spec["limit"], f"GDG {base}"), [base])[base]}
        gdgs[base] = spec
    steps = []
    for step in job.get("steps", []):
        ref = step.get("gdg_jcl")
        if ref is None:
            steps.append(step)
            continue
        if not (isinstance(ref, dict) and set(ref) == {"deck", "step"}):
            raise Unsupported(f"step {step['case']}: gdg_jcl is {{'deck': '@corpus/..', 'step': NAME}}, not {ref!r}")
        read: dict[str, dict[str, Any]] = {"gdg_in": {}, "gdg_out": {}}
        for dd, (dsn, status) in _jcl_step_dds(_text(ref["deck"], f"step {step['case']}"), ref["step"]).items():
            if not (m := _GDG_DSN.match(dsn)):
                continue
            if status == "NEW":
                if m["gen"] != "+1":
                    raise Unsupported(f"step {step['case']}: DD {dd} creates {dsn}; only (+1) is modelled")
                read["gdg_out"][dd] = m["base"].upper()
            else:
                read["gdg_in"][dd] = {"base": m["base"].upper(), "gen": m["gen"]}
        if not (read["gdg_in"] or read["gdg_out"]):
            raise Unsupported(f"step {step['case']}: JCL step {ref['step']} names no generation data set")
        merged = {k: v for k, v in step.items() if k != "gdg_jcl"}
        for kind, got in read.items():
            if bad := next((dd for dd, v in step.get(kind, {}).items() if got.get(dd) != v), None):
                raise Unsupported(f"step {step['case']}: {kind} {bad} disagrees with the JCL step {ref['step']}")
            if got:
                merged[kind] = {**got, **step.get(kind, {})}
        steps.append(merged)
    return {**job, **({"gdgs": gdgs} if gdgs else {}), "steps": steps}


def jcl_cond_after(text: str, step: str) -> list[str]:
    """The names of the EXEC steps after `step` in a JCL job, each of which carries `COND=(0,NE)` (S3 batch 3, #11323).
    Refused by name: no such step, a JCL `IF` / `PROC` / `INCLUDE`, any other COND on a later step, and a later step that
    has no COND (it would run after the stop). `COND=(0,NE)` bypasses a step once an earlier step ended above 0."""
    later: list[str] = []
    seen = False
    for _, name, op, operands in job_flow._statements(text.replace("\r\n", "\n")):
        if op in ("IF", "PROC", "INCLUDE"):
            raise Unsupported(f"the JCL deck's job has a {op} statement: only COND=(0,NE) is read")
        if op != "EXEC":
            continue
        if not seen:
            seen = name == step
            continue
        conds = [v.replace(" ", "").upper() for k, v in job_flow._split(operands) if k == "COND"]
        if conds != ["(0,NE)"]:
            raise Unsupported(
                f"JCL step {name} after {step}: COND is {conds[0] if conds else 'absent'}, only COND=(0,NE) is read "
                f"(a step without it runs after the stop)"
            )
        later.append(name)
    if not seen:
        raise Unsupported(f"the JCL has no step {step}")
    return later


def read_cond_wiring(job: dict[str, Any], corpus: Path | None) -> dict[str, Any]:
    """S3 batch 3 (#11323): the COND a job case leaves to its JCL. `"ibm_stops": {"step": .., "reason": "ICE043A",
    "cond_jcl": {"deck": "@corpus/..", "step": NAME}}` is checked against that JCL: every later step must carry
    `COND=(0,NE)`, which is what makes the stop end the job. The key is dropped once read. A case that states no `cond_jcl`
    passes through unchanged."""
    spec = job.get("ibm_stops")
    ref = spec.get("cond_jcl") if isinstance(spec, dict) else None
    if ref is None:
        return job
    if (
        not (isinstance(ref, dict) and set(ref) == {"deck", "step"} and str(ref["deck"]).startswith(CORPUS_PREFIX))
        or corpus is None
    ):
        raise Unsupported(
            f"ibm_stops cond_jcl is {{'deck': '@corpus/..', 'step': NAME}} with the corpus clone, not {ref!r}"
        )
    src = corpus / ref["deck"][len(CORPUS_PREFIX) :]
    if not src.is_file():
        raise Unsupported(f"ibm_stops cond_jcl: no corpus JCL {ref['deck']}")
    later = jcl_cond_after(src.read_text(encoding="latin-1"), ref["step"])
    if not later:
        raise Unsupported(f"ibm_stops cond_jcl: JCL step {ref['step']} has no later step for COND=(0,NE) to bypass")
    return {**job, "ibm_stops": {k: v for k, v in spec.items() if k != "cond_jcl"}, "ibm_bypasses": later}


def jcl_ifs(text: str) -> list[tuple[str, int, list[str], list[str]]]:
    """A JCL job's IF blocks as (step, RC, THEN steps, ELSE steps) (#12139), for `IF (step.RC = n) THEN` only. Refused by
    name: any other condition, a nested IF, a `PROC` / `INCLUDE`, a block with no ENDIF, and a deck with no IF."""
    found: list[tuple[str, int, list[str], list[str]]] = []
    branch: list[str] | None = None
    for _, _name, op, operands in job_flow._statements(text.replace("\r\n", "\n")):
        if op in ("PROC", "INCLUDE") or (op == "IF" and branch is not None):
            raise Unsupported(f"the JCL deck has a {'nested IF' if op == 'IF' else op}: only one IF level is read")
        if op == "IF":
            cond = re.sub(r"\s*\bTHEN\b.*$", "", operands.strip()).strip()
            m = re.fullmatch(r"\(?\s*([A-Z0-9@#$]{1,8})\.RC\s*=\s*(\d{1,4})\s*\)?", cond)
            if not m:
                raise Unsupported(f"IF {cond}: only `step.RC = n` is read")
            found.append((m[1], int(m[2]), [], []))
            branch = found[-1][2]
        elif op in ("ELSE", "ENDIF") and branch is None:
            raise Unsupported(f"the JCL deck has an {op} with no IF")
        elif op == "ELSE":
            branch = found[-1][3]
        elif op == "ENDIF":
            branch = None
        elif op == "EXEC" and branch is not None:
            branch.append(_name)
    if branch is not None or not found:
        raise Unsupported("the JCL deck has no complete IF block")
    return found


def read_if_wiring(job: dict[str, Any], corpus: Path | None) -> dict[str, Any]:
    """#12139: `"jcl_if": {"deck": "@corpus/.."}` reads the deck's IF blocks, so the steps IBM bypasses are judged from
    the JCL and the reference return codes, not from the generated job."""
    ref = job.get("jcl_if")
    if ref is None:
        return job
    if not (isinstance(ref, dict) and set(ref) == {"deck"} and str(ref["deck"]).startswith(CORPUS_PREFIX)) or (
        corpus is None
    ):
        raise Unsupported(f"jcl_if is {{'deck': '@corpus/..'}} with the job's corpus clone, not {ref!r}")
    src = corpus / ref["deck"][len(CORPUS_PREFIX) :]
    if not src.is_file():
        raise Unsupported(f"jcl_if: no corpus JCL {ref['deck']}")
    return {**job, "jcl_ifs": jcl_ifs(src.read_text(encoding="latin-1"))}


def jcl_only_steps(text: str) -> list[tuple[str, list[str]]]:
    """(step, the steps before it) of each EXEC coded `COND=ONLY` / `COND=(..,ONLY)` (#12139): IBM runs it only after an
    earlier step abended. Refused by name: a `PROC` / `INCLUDE` or an EXEC with no `PGM=` (its steps are not in the
    deck), and a deck with no such step."""
    before: list[str] = []
    found = []
    for _, name, op, operands in job_flow._statements(text.replace("\r\n", "\n")):
        keys = dict(job_flow._split(operands)) if op == "EXEC" else {}
        if op in ("PROC", "INCLUDE") or (op == "EXEC" and "PGM" not in keys):
            raise Unsupported(f"COND=ONLY: the deck's steps are not all in it ({op} {name})")
        if op == "EXEC":
            if re.search(r"\bONLY\b", keys.get("COND", "").upper()):
                found.append((name, list(before)))
            before.append(name)
    if not found:
        raise Unsupported("the JCL deck has no COND=ONLY step")
    return found


def read_only_wiring(job: dict[str, Any], corpus: Path | None) -> dict[str, Any]:
    """#12139: `"jcl_only": {"deck": "@corpus/.."}` reads the deck's COND=ONLY steps, judged from the JCL and the reference
    runs (no abend before them), not from the generated job."""
    ref = job.get("jcl_only")
    if ref is None:
        return job
    if not (isinstance(ref, dict) and set(ref) == {"deck"} and str(ref["deck"]).startswith(CORPUS_PREFIX)) or (
        corpus is None
    ):
        raise Unsupported(f"jcl_only is {{'deck': '@corpus/..'}} with the job's corpus clone, not {ref!r}")
    src = corpus / ref["deck"][len(CORPUS_PREFIX) :]
    if not src.is_file():
        raise Unsupported(f"jcl_only: no corpus JCL {ref['deck']}")
    return {**job, "jcl_only": jcl_only_steps(src.read_text(encoding="latin-1"))}


def if_bypass_rows(
    job: dict[str, Any], i: int, report: dict[str, Any], codes: dict[str, str]
) -> dict[str, dict[str, Any]]:
    """{JCL step: row} for the steps the deck's IFs and COND=ONLY bypass, judged by the reference runs. An IF is judged
    by the return code of the step it names; a COND=ONLY step is bypassed when no step before it abended. Each step so
    read is one of the launch's: its own (`forged_job.step`) or one `writes` maps to a case step."""
    forged = steps_forged(job, i)
    named = {s: w["step"] for s, w in forged["whole_job"]["writes"].items()}
    named[forged["step"]] = job["steps"][i]["case"]
    ran = {s["case"]: s for s in report["steps"]}
    got = {}
    for step, value, then, other in job.get("jcl_ifs", []):
        done = ran.get(named.get(step), {})
        rc = done["rc"] if "rc" in done else (done.get("return_code") or {}).get("cobol")
        if rc is None:
            got[step] = {"ok": False, "stopped": f"IF {step}.RC: no reference return code", "return_code": {}}
            continue
        for bypassed in other if int(rc) == value else then:
            rcs = {"ibm": "BYPASSED", "java": codes.get(bypassed)}
            ok = rcs["java"] == "BYPASSED" and bypassed not in named
            got[bypassed] = {"bypassed": True, "because": f"IF ({step}.RC = {value})", "return_code": rcs, "ok": ok}
    for step, earlier in job.get("jcl_only", []):
        done = [ran.get(named.get(s)) for s in earlier if s not in got]  # a step already bypassed did not run
        if not done or any(d is None or (d.get("abend") or {}).get("cobol") for d in done):
            got[step] = {"ok": False, "stopped": f"COND=ONLY {step}: an earlier step abended or did not run", "return_code": {}}  # fmt: skip
            continue
        rcs = {"ibm": "BYPASSED", "java": codes.get(step)}
        ok = rcs["java"] == "BYPASSED" and step not in named
        got[step] = {"bypassed": True, "because": "COND=ONLY, no abend", "return_code": rcs, "ok": ok}
    return got


def _check_carried(jcl: list[tuple[str, dict[str, str | None]]], dds: dict[str, Any], results: list[Any]) -> None:
    """Each JCL step is handed a sequential DD as the case starts it, so one that serves two steps must not be changed
    by either: what a step writes is not carried to the next."""
    for key, start in dds.items():
        users = [i for i, (_, named) in enumerate(jcl) if key in named]
        if not isinstance(start, idc.Sequential) or len(users) < 2:
            continue
        if any(results[i].datasets[_dd_name(key)].records != start.records for i in users if i < len(results)):
            raise Unsupported(
                f"sequential DD {key} is written and used by two JCL steps: what the first leaves is not carried"
            )


def _check_organization(d: dict[str, Any], cluster: Any) -> str | None:
    """What is wrong with the cluster a keyless DD declares as the job left it, or None."""
    want = d["organization"]
    if not isinstance(cluster, idc.Cluster):
        return f"{d['cluster']} is not defined at the end of the job"
    have = "KSDS" if cluster.indexed else "RRDS" if cluster.numbered else "ESDS"
    if have != want or not cluster.avg == cluster.max == d["reclen"]:
        return (
            f"{d['cluster']} ends as a {have} RECORDSIZE({cluster.avg} {cluster.max}), "
            f"the case declares a {want} of {d['reclen']}"
        )
    return None


def check_job(job: dict[str, Any], cases: dict[str, dict[str, Any]]) -> None:
    """Refuse a job the chain cannot be proven for. `cases` is each step case by name, as `load_case` returns it."""
    steps = job.get("steps") or []
    names = step_names(job)
    program_less = bool(steps) and all("idcams" in s for s in steps)
    # a utility step has no case of its own to be proven as (#10497): IDCAMS, or a DFSORT / IEBGENER step lowered to a case
    one_sort = len(steps) == 1 and (cases.get(names[0]) or {}).get("program") in (DFSORT_PROGRAM, IEBGENER_PROGRAM)
    # a one-step program job whose case is that JCL job's own step (READXREF: STEP05 is its only program step, #10497)
    one_read = len(steps) == 1 and bool(job.get("job")) and (cases.get(names[0]) or {}).get("job") == job["job"]
    one_unload = len(steps) == 1 and bool(
        {"dsntiaul", "dsntep2", "dsntiad", "txt2pdf", "ftp", "ieb"} & set(steps[0])
    )  # a whole JCL job in one step
    if len(steps) < 2 and not (program_less or one_sort or one_read or one_unload):
        raise Unsupported("a job case needs at least two steps (a one-step job is the step's own case)")
    # an IMS or Db2 step is proven only as a whole job (#10497): that JCL job's own step, with nothing wired to it. Inside
    # a chain, a database passed from step to step is not modelled.
    # (#11323: its Java side may be entered through that job's generated Spring Batch job)
    own_job = one_read and set(steps[0]) <= {"case", "job", "forged_job"}
    # #11322 (CBSA BANKDATA): or the last step of that job behind IDCAMS steps only, which touch no Db2 table, so no
    # database passes between steps. It may be fed the cluster they defined.
    after_idcams = (
        len(steps) > 1
        and all("idcams" in s for s in steps[:-1])
        and set(steps[-1]) <= {"case", "job", "feeds", "forged_job", "parm"}
        and bool(job.get("job"))
        and (cases.get(names[-1]) or {}).get("job") == job["job"]
    )
    # a program step's case names its own corpus: a job-level one is allowed beside it only when it is the same (#10497)
    if (
        job.get("corpus")
        and not program_less
        and any("idcams" not in s and (cases.get(s["case"]) or {}).get("corpus") != job["corpus"] for s in steps)
    ):
        raise Unsupported("a job-level corpus is for a job of utility steps only: a program step's case names its own")
    if not job.get("corpus") and any(
        "idcams" in s
        and any(str(v).startswith(CORPUS_PREFIX) for v in (s["idcams"].get("deck", ""), *s.get("inputs", {}).values()))
        for s in steps
    ):
        raise Unsupported("an IDCAMS step reading the corpus needs a job-level corpus (a job of utility steps only)")
    if "utility_steps" in job and not (job.get("corpus") and str(job["utility_steps"]).startswith(CORPUS_PREFIX)):
        raise Unsupported(f"utility_steps needs a job-level corpus and a {CORPUS_PREFIX}<jcl> path")
    if len(set(names)) != len(names):
        raise Unsupported(f"a step case appears twice ({sorted({n for n in names if names.count(n) > 1})}): "
                          "a feed names its source step by case")  # fmt: skip
    stop = ibm_stop(job)
    if stop is not None and stop == len(steps) - 1:
        raise Unsupported("ibm_stops names the last step: nothing follows it to be stopped")
    r_idx = restart_step(job)
    if r_idx is not None and stop is not None and stop < r_idx:
        raise Unsupported(f"restart step {names[r_idx]} comes after ibm_stops {names[stop]}")
    if restart_checkid(job) is not None and cases[names[r_idx]].get("program") != "DFSORTST":
        raise Unsupported(f"restart step {names[r_idx]}: a checkid restart is modelled only for a sort step (X92)")
    stopped_join = False
    jnames = gdg.job_names(job) if stop is not None else []
    skipped = [names[k] for k in range(stop + 1, len(steps)) if jnames[k] == jnames[stop]] if stop is not None else []
    for i, step in enumerate(steps):
        name = step["case"]
        case = cases.get(name)
        if case is None:
            raise Unsupported(f"step {i + 1}: no case {name!r}")
        if "whole_job" in (step.get("forged_job") or {}):
            check_whole_job(job, i, cases)
        if "parm" in step and not (isinstance(step["parm"], str) and case.get("parm") is not None):
            raise Unsupported(f"step {name}: parm is for a program step whose case takes one")
        if "idcams" in step:
            _check_idcams(step, case)
            if "assume" in step["idcams"] and gdg.job_names(job)[i + 1 : i + 2] == gdg.job_names(job)[i : i + 1]:
                raise Unsupported(f"step {name}: idcams assume only on the last step of its JCL job")
            what = "batch"
        elif "dsntiaul" in step:
            import equivalence_dsntiaul as unload  # (it imports this module)

            unload.check(job, step)
            what = "batch"
        elif "dsntep2" in step:
            import equivalence_dsntep2 as tep2  # (it imports this module)

            tep2.check(job, step)
            what = "batch"
        elif "txt2pdf" in step:
            import equivalence_txt2pdf as txt2pdf  # (it imports this module)

            txt2pdf.check(job, step)
            what = "batch"
        elif "dsntiad" in step:
            import equivalence_dsntiad as build  # (it imports this module)

            build.check(job, step)
            what = "batch"
        elif "ieb" in step:
            import equivalence_iebutil as ieb  # (it imports this module)

            ieb.check(job, step)
            what = "batch"
        elif "ftp" in step:
            import equivalence_ftp as ftp  # (it imports this module)

            ftp.check(job, step)
            what = "batch"
        elif "cics" in step:
            _check_cics(job, step, case)
            what = "batch"
        else:
            what = case.get("kind") or ("db2" if "db2" in case else "ims" if "ims" in case else "batch")
        if "authored" in step and not (isinstance(step["authored"], str) and step["authored"].strip()):
            raise Unsupported(f"step {name}: authored says how the step differs from the estate's own JCL")
        if "assume" in step and PARM_TAIL in step["assume"]:
            _check_parm_assume(step, case)
        elif "assume" in step:
            _check_sort_assume(job, steps, i, case)
        _check_made_up(job, step)
        intrdr.check_submits(steps, gdg.job_names(job), i, CORPUS_PREFIX)
        db2_last = what == "db2" and after_idcams and i == len(steps) - 1
        ims_chain = what == "ims" and len(steps) > 1 and job_ims.in_chain(step, case)
        db2_chain = what == "db2" and len(steps) > 1 and job_db2.in_chain(step, case)
        chained = db2_last or ims_chain or db2_chain
        if what != "batch" and not (what in ("ims", "db2") and own_job) and not chained:
            only = (
                "batch steps only; an IMS or Db2 step alone, a Db2 step last behind IDCAMS steps, or an IMS or "
                "Db2 step that names its job, as its job's own"
            )
            raise Unsupported(f"step {name}: a {what} step is not modelled in a job case ({only})")
        _check_subprograms(name, case)
        for dd, feed in job_db2.dataset_feeds(step).items():
            if any(s["case"] == feed.get("step") and "assume" in s.get("idcams", {}) for s in steps[:i]):
                raise Unsupported(f"step {name}: reads what a step with an ASSUMED outcome left (#10496)")
            if stop is not None and i > stop and feed.get("step") == names[stop] and feed.get("dd") in cases[
                names[stop]]["datasets"] and _is_short_dfsort_join(cases[names[stop]], feed, case["datasets"].get(dd) or {}):  # fmt: skip
                stopped_join = True  # the declared ICE043A join: IBM ends the job before this step reads it
                continue
            if stop is not None and feed.get("step") in skipped and jnames[i] != jnames[stop]:
                raise Unsupported(f"step {name}: reads a dataset of a step the IBM stop never reached")
            _check_feed(name, dd, feed, case, names[:i], cases)
    job_ims.check(job, cases)
    job_db2.check(job, cases)
    job_java.check(job, cases)
    if stop is not None:  # #8885: IBM ends one JCL job, not the nightly: its not-reached steps catalogue nothing
        for k in range(stop + 1, len(steps)):
            if jnames[k] == jnames[stop] and steps[k].get("gdg_out"):
                raise Unsupported(
                    f"step {names[k]}: not reached after the IBM stop, so it cannot catalogue a generation"
                )
    if stop is not None and not stopped_join:
        raise Unsupported(f"ibm_stops {job['ibm_stops']['step']}: no later step reads a DFSORT output shorter than its "
                          "own LRECL, so IBM does not end the job there (nothing is declared stopped that is not)")  # fmt: skip
    for (
        step
    ) in steps:  # a dataset the JCL gives the step its own input for (the job's shared parameter card or @generate)
        for dd, rel in step.get("inputs", {}).items():
            if dd not in cases[step["case"]]["datasets"] or dd in step.get("feeds", {}):
                raise Unsupported(f"step {step['case']}: input {dd} is not one of its datasets, or is also fed")
            if is_generated_input(rel):
                if "idcams" in step:
                    raise Unsupported(f"step {step['case']}: input {dd} @generate is not supported on an IDCAMS step")
                ds = cases[step["case"]]["datasets"][dd]
                has_gen = bool(
                    ds.get("layout") or ds.get("generate") or (isinstance(rel, dict) and rel.get("generate"))
                )
                if not has_gen:
                    raise Unsupported(
                        f"step {step['case']}: input {dd} @generate needs a record layout or generate spec"
                    )
            elif not isinstance(rel, str) or (not rel.startswith(CORPUS_PREFIX) and not (JOBS / rel).is_file()):
                raise Unsupported(f"step {step['case']}: input {dd}: no file {rel} beside the job case")
    unknown = {k for s in steps for k in s} - {
        "case",
        "feeds",
        "inputs",
        "job",
        "gdg_in",
        "gdg_out",
        "gdg_jcl",
        "idcams",
        "dsntiaul",
        "dsntep2",
        "txt2pdf",
        "ftp",
        "dsntiad",
        "ieb",
        "forged_job",
        "parm",
        "made_up",
        "submits",
        "assume",
        "cics",
        "authored",
    }
    if unknown:
        raise Unsupported(f"unknown step key(s) {sorted(unknown)}")
    gdg.check_gdg(job, cases)  # #8883: generations across the chain
    for base, spec in gdg.check_declarations(job).items():
        for rel in spec.get("generations", []):
            if not (JOBS / rel).is_file():
                raise Unsupported(f"GDG {base}: no generation file {rel} beside the job case")


def _check_parm_assume(step: dict[str, Any], case: dict[str, Any]) -> None:
    """`"assume": {"parm_tail_spaces": N}` (#12139, owner 2026-12-31, register X99): the program reads N bytes of a
    shorter PARM and the rest is taken as spaces. Only the program and width the ruling names, and only a shorter PARM."""
    name, spec, parm = step["case"], step["assume"], step.get("parm", case.get("parm"))
    ruled = PARM_TAIL_RULED.get((case.get("corpus"), case.get("program")))
    if set(spec) != {PARM_TAIL} or ruled is None or spec[PARM_TAIL] != ruled:
        raise Unsupported(f"step {name}: assume parm_tail_spaces is ruled only for {sorted(PARM_TAIL_RULED.items())}")
    if not isinstance(parm, str) or not 0 < len(parm) < ruled:
        raise Unsupported(f"step {name}: assume parm_tail_spaces needs a PARM shorter than {ruled} bytes, not {parm!r}")


def _check_sort_assume(job: dict[str, Any], steps: list[dict[str, Any]], i: int, case: dict[str, Any]) -> None:
    """A lowered DFSORT step may say `"assume": {"outrec_over_lrecl": N}` (#10497, owner 2026-12-09, PRTCATBL): its OUTREC
    builds more bytes than the JCL's SORTOUT `LRECL=N`. IBM states no outcome for that (ICE043A reason 9 covers a
    shorter OUTREC, register F4), so the step is run as built and reported ASSUMED, never proven. Refused: any other
    step, an OUTREC that fits, a step that is not the last of its JCL job, a later step reading what it wrote."""
    name, spec = steps[i]["case"], steps[i]["assume"]
    lrecl = spec.get("outrec_over_lrecl") if isinstance(spec, dict) and set(spec) == {"outrec_over_lrecl"} else None
    if not isinstance(lrecl, int) or isinstance(lrecl, bool) or lrecl < 1:
        raise Unsupported(f"step {name}: assume must be {{'outrec_over_lrecl': the JCL's SORTOUT LRECL}}, not {spec!r}")
    if "idcams" in steps[i] or case.get("program") != DFSORT_PROGRAM:
        raise Unsupported(f"step {name}: assume outrec_over_lrecl is for a lowered DFSORT step only")
    built = (case.get("datasets", {}).get("SORTOUT") or {}).get("reclen", 0)
    if built <= lrecl:
        raise Unsupported(f"step {name}: assume outrec_over_lrecl {lrecl}: the OUTREC builds {built} bytes, which fits")
    jobs = gdg.job_names(job)
    if jobs[i + 1 : i + 2] == jobs[i : i + 1] and i + 1 < len(steps):
        raise Unsupported(f"step {name}: assume only on the last step of its JCL job")
    if any(f.get("step") == name for s in steps[i + 1 :] for f in s.get("feeds", {}).values()):
        raise Unsupported(f"step {name}: a later step reads what a step with an ASSUMED outcome left (#10497)")


def _check_cics(job: dict[str, Any], step: dict[str, Any], case: dict[str, Any]) -> None:
    """A CICS step is one task of an online case: it hands files in (`inputs`, `feeds`) and leaves them."""
    name, spec = step["case"], step["cics"]
    if case.get("kind") != "cics":
        raise Unsupported(f"step {name}: cics is for an online case")
    if other := sorted(set(step) - {"case", "cics", "inputs", "feeds"}):
        raise Unsupported(f"step {name}: a cics step takes no {', '.join(other)}")
    if restart_step(job) is not None:
        raise Unsupported(f"step {name}: a restart is not modelled for a job with a cics step")
    _cics_task(name, case, spec["scenario"])
    shows = spec.get("shows", {})
    if not isinstance(shows, dict) or not all(isinstance(v, str) and v.strip() for v in shows.values()):
        raise Unsupported(f"step {name}: cics shows is {{map field: the text the task's last screen holds}}")
    if spec.get("replies") is not None and not (
        isinstance(spec["replies"], dict)
        and spec["replies"]
        and all(isinstance(v, str) and v.strip() for v in spec["replies"].values())
        and set(spec["replies"]) <= set((case.get("mq") or {}).get("queues", {}))
    ):
        raise Unsupported(f"step {name}: cics replies is {{queue of the case: the text a message it left holds}}")
    if missing := sorted(set(job_db2.dataset_feeds(step)) - set(spec["files"])):
        raise Unsupported(f"step {name}: a fed file needs its layout in cics files: {', '.join(missing)}")
    if stray := sorted(set(step.get("inputs", {})) - set(case["datasets"])):
        raise Unsupported(f"step {name}: inputs {', '.join(stray)} are not datasets of the case")


def _check_idcams(step: dict[str, Any], case: dict[str, Any]) -> None:
    """An IDCAMS step (#8884): a deck file beside the job case, DD specs with a record length, a cluster DD keyed."""
    name, spec = step["case"], step["idcams"]
    deck = spec.get("deck")
    if not isinstance(deck, str) or not (deck.startswith(CORPUS_PREFIX) or (JOBS / deck).is_file()):
        raise Unsupported(f"step {name}: idcams deck {spec.get('deck')!r}: no such file beside the job case")
    tokens, text = spec.get("tokens", {}), spec.get("text", [])
    if tokens and not (
        deck.startswith(CORPUS_PREFIX)
        and all(re.fullmatch(r"<[A-Z0-9]+>", k) and _DSNAME.match(str(v)) for k, v in tokens.items())
    ):
        raise Unsupported(f"step {name}: idcams tokens are {{<NAME>: data set name}} of a {CORPUS_PREFIX} deck")
    if stray := sorted(set(text) - set(step.get("inputs", {}))):
        raise Unsupported(f"step {name}: idcams text DD {', '.join(stray)} has no input")
    if "assume" in spec:  # #10496: an ASSUMED outcome, only where the codes it moves are all in this one run
        wanted = spec["assume"]
        known = isinstance(wanted, list) and all(isinstance(c, str) and c in idc.ASSUMABLE for c in wanted)
        if not (known and wanted):
            raise Unsupported(f"step {name}: idcams assume must list codes of {sorted(idc.ASSUMABLE)}, not {wanted!r}")
        if deck.startswith(CORPUS_PREFIX) or spec.get("generations") or step.get("gdg_out"):
            raise Unsupported(
                f"step {name}: idcams assume needs a deck file beside the case, no generations or gdg_out"
            )
    for dd, rel in step.get("inputs", {}).items():  # #10497: a shipped fixed-block file, read byte for byte
        # #12139: a cluster takes starting records only when its DD says it is "preloaded" before the step
        d = spec["dds"].get(dd)
        if (
            d is None
            or (
                "cluster" in d
                and (d.get("preloaded") is not True or "organization" in d or dd in step.get("feeds", {}))
            )
            or "path" in d
            or dd in step.get("gdg_in", {})
            or not isinstance(rel, str)
            or not (rel.startswith(CORPUS_PREFIX) or (JOBS / rel).is_file())
        ):
            raise Unsupported(
                f"step {name}: inputs on an IDCAMS step: {dd} must be a sequential DD given a {CORPUS_PREFIX} file "
                "or a file beside the job case"
            )
    for k in ("gdg_in", "gdg_out"):  # #8885: a generation is a sequential dataset, so a cluster / path DD cannot be one
        for dd in step.get(k) or {}:
            if dd not in spec["dds"] or "cluster" in spec["dds"][dd] or "path" in spec["dds"][dd]:
                raise Unsupported(f"step {name}: {k} {dd} must be a sequential DD of the IDCAMS step")
    for dd, d in spec["dds"].items():
        if not isinstance(d.get("reclen"), int) or d["reclen"] < 1:
            raise Unsupported(f"step {name}: idcams DD {dd} needs a record length")
        if "path" in d and ("cluster" in d or "keys" in d):
            raise Unsupported(f"step {name}: idcams DD {dd}: a path DD is an output only (no cluster, no keys)")
        if "organization" in d:  # an ESDS / RRDS: the deck defines it, nothing is seeded (#10497)
            if (
                "cluster" not in d
                or d["organization"] not in ("ESDS", "RRDS")
                or "keys" in d
                or dd in step.get("feeds", {})
            ):
                raise Unsupported(
                    f"step {name}: idcams DD {dd}: organization is ESDS or RRDS, on a cluster DD with no keys and no feed"
                )
        elif "cluster" in d and not (d.get("keys") and len(d["keys"]) == 1):
            raise Unsupported(f"step {name}: idcams DD {dd}: a cluster needs one key (offset, length)")
    _check_generations(name, spec)
    outputs = any(d.get("compare") or "cluster" in d or "path" in d for d in case["datasets"].values())
    if not (outputs or spec.get("generations")):
        raise Unsupported(f"step {name}: an IDCAMS step with no output dataset proves nothing")


def _check_generations(name: str, spec: dict[str, Any]) -> None:
    """`sources` and `generations` are for the IEBGENER steps of an `@corpus/` JCL (DEFGDGD), each with a record length."""
    sources, generations = spec.get("sources", {}), spec.get("generations", {})
    if not (sources or generations):
        return
    if not spec["deck"].startswith(CORPUS_PREFIX) or not generations:
        raise Unsupported(f"step {name}: sources and generations need a {CORPUS_PREFIX} JCL deck and a generation")
    for what, d in (*sources.items(), *generations.items()):
        if not isinstance(d.get("reclen"), int) or d["reclen"] < 1:
            raise Unsupported(f"step {name}: {what} needs a record length")
    if any(not str(d.get("file", "")).startswith(CORPUS_PREFIX) for d in sources.values()):
        raise Unsupported(f"step {name}: each source needs a {CORPUS_PREFIX} file")


def _source_records(spec: dict[str, Any], corpus: Path) -> dict[str, tuple[int, bytes]]:
    out = {}
    for dsn, d in spec.get("sources", {}).items():
        src = corpus / d["file"][len(CORPUS_PREFIX) :]
        if not src.is_file():
            raise Unsupported(f"source {dsn}: no corpus file {d['file']}")
        data = src.read_bytes()
        if len(data) % d["reclen"]:
            raise Unsupported(f"source {dsn}: {len(data)} bytes are not whole records of {d['reclen']}")
        out[dsn] = (d["reclen"], data)
    return out


def _check_made_up(job: dict[str, Any], step: dict[str, Any]) -> None:
    """A step's `made_up` input: a sequential DD of an IDCAMS step on a corpus JCL, nothing else feeding it, for a
    (corpus, job, DSN) in `MADE_UP_INPUTS`, with its file beside the job case and the reason stated."""
    if "made_up" not in step:
        return
    name, made, spec = step["case"], step["made_up"], step.get("idcams")
    if not spec or not spec["deck"].startswith(CORPUS_PREFIX) or not isinstance(made, dict) or not made:
        raise Unsupported(f"step {name}: made_up is for the DDs of an IDCAMS step with a {CORPUS_PREFIX} JCL deck")
    for dd, m in made.items():
        d = spec["dds"].get(dd)
        fed = any(dd in step.get(k, {}) for k in ("inputs", "gdg_in", "feeds"))
        if d is None or "cluster" in d or "path" in d or fed:
            raise Unsupported(f"step {name}: made_up {dd} must be a sequential DD that nothing else feeds")
        if (
            not isinstance(m, dict)
            or set(m) != {"dsn", "file", "why"}
            or not all(isinstance(v, str) and v.strip() for v in m.values())
        ):
            raise Unsupported(f"step {name}: made_up {dd} needs a dsn, a file and why it is made up")
        if (job.get("corpus"), job.get("job"), m["dsn"]) not in MADE_UP_INPUTS:
            raise Unsupported(
                f"step {name}: made-up input for {m['dsn']} in job {job.get('job')} is not covered by an owner ruling"
            )
        if Path(m["file"]).name != m["file"] or not (JOBS / m["file"]).is_file():
            raise Unsupported(f"step {name}: made_up {dd}: no file {m['file']} beside the job case")


def _made_up_records(dd: str, name: str, reclen: int) -> bytes:
    """The made-up file as fixed-block cp037 records: one line each, exactly `reclen` long, never padded or cut."""
    return _line_records(dd, JOBS / name, reclen, "made-up input")


def _line_records(dd: str, src: Path, reclen: int, what: str = "text input") -> bytes:
    """A text file as a text-mode upload leaves it in a fixed-block data set: one cp037 record per line, each exactly
    `reclen` long, never padded or cut."""
    lines = src.read_text(encoding="latin-1").split("\n")  # universal newlines: a CRLF checkout reads the same
    if lines[-1] == "":
        lines.pop()
    if not lines or any(len(x) != reclen or not (x.isascii() and x.isprintable()) for x in lines):
        raise Unsupported(f"{what} {dd}: every line of {src.name} must be {reclen} printable ASCII characters")
    return "".join(lines).encode("cp037")


def _check_subprograms(name: str, case: dict[str, Any]) -> None:
    """A step's `subprograms` (#8884) are corpus-relative source paths of programs it CALLs, none twice, none the step's own."""
    subs = case.get("subprograms", [])
    if not isinstance(subs, list) or not all(isinstance(r, str) and r for r in subs):
        raise Unsupported(f"step {name}: subprograms must be a list of corpus-relative source paths")
    stems = [Path(r).stem.upper() for r in subs]
    if len(set(stems)) != len(stems):
        raise Unsupported(f"step {name}: a subprogram appears twice ({subs})")
    if str(case.get("program", "")).upper() in stems:
        raise Unsupported(f"step {name}: subprogram {case['program']} is the step's own program")


def _check_feed(name: str, dd: str, feed: dict[str, Any], case: dict[str, Any], earlier: list[str],
                cases: dict[str, dict[str, Any]]) -> None:  # fmt: skip
    src = feed.get("step")
    if set(feed) - {"step", "dd", "recode"} or feed.get("recode", "cp037") != "cp037":
        raise Unsupported(f"step {name}: feed {dd} is {{'step', 'dd'}} and, from a cp037 file, 'recode': 'cp037'")
    if "recode" in feed and (cases.get(src, {}).get("kind") != "idcams" or case.get("kind") == "idcams"):
        raise Unsupported(f"step {name}: feed {dd}: recode is for a program or task reading what an IDCAMS step copied")
    if src not in earlier:
        raise Unsupported(f"step {name}: feed {dd} comes from {src!r}, which is not an earlier step")
    spec = case["datasets"].get(dd)
    if spec is None:
        raise Unsupported(f"step {name}: feed {dd} is not one of its datasets")
    out = cases[src]["datasets"].get(feed.get("dd"))
    if out is None or not out.get("compare"):
        raise Unsupported(f"step {name}: feed {dd} reads {src}.{feed.get('dd')}, which that step does not compare")
    orgs = (spec.get("organization"), out.get("organization"))
    if orgs == ("sequential", "indexed") and cases[src].get("kind") == "idcams":
        pass  # #8885: a utility reads a KSDS front to back, in primary-key order, as the IDCAMS step's records stand
    elif orgs == ("indexed", "sequential") and out.get("path") and case.get("kind") == "cics":
        pass  # #11324: a task reads the base through its alternate index; `_cics_layout_faults` holds the key it states
    elif "indexed" in orgs:
        if orgs != ("indexed", "indexed"):
            raise Unsupported(f"step {name}: feed {dd} ({orgs[0]}) reads {src}.{feed['dd']} ({orgs[1]}): "
                              "an indexed feed needs an indexed dataset on both sides")  # fmt: skip
        alternates = (
            cases[src].get("kind") == "idcams" and (spec.get("keys") or [])[1:]
        )  # the reader's paths: same records
        if (spec["keys"][:1] if alternates else spec.get("keys")) != out.get("keys"):
            raise Unsupported(f"step {name}: feed {dd} is keyed {spec.get('keys')}, {src}.{feed['dd']} "
                              f"is keyed {out.get('keys')}")  # fmt: skip
    if spec["reclen"] != out["reclen"]:
        why = ""
        if out["reclen"] < spec["reclen"] and cases[src].get("program") == DFSORT_PROGRAM:
            why = DFSORT_SHORT_OUTREC  # a lowered DFSORT step that writes fewer bytes than the DD's LRECL (#8884)
        raise Unsupported(f"step {name}: feed {dd} has record length {spec['reclen']}, {src}.{feed['dd']} "
                          f"writes {out['reclen']}{why}")  # fmt: skip


def fed_bytes(outputs: dict[str, dict[str, bytes]], feed: dict[str, Any], enc: str) -> bytes | None:
    """What an earlier step left in the DD a feed names, None when it left nothing. `"recode": "cp037"` (#11324): the step
    copied a shipped EBCDIC file and the reader's data is in `enc`, so the text is re-encoded, as an upload would. Only text
    can be: a character outside printable ASCII (a packed or binary field, LOW-VALUES) is refused, never guessed."""
    data = outputs.get(feed["step"], {}).get(feed["dd"])
    if data is None or "recode" not in feed or enc == feed["recode"]:
        return data
    text = data.decode(feed["recode"])
    if bad := next((c for c in text if not " " <= c <= "~"), None):
        raise Unsupported(f"feed from {feed['step']}.{feed['dd']}: byte {bad.encode(feed['recode']).hex()} is not text, "
                          f"so {feed['recode']} records cannot be recoded")  # fmt: skip
    return text.encode(enc)


def records_as_lines(data: bytes, reclen: int, enc: str) -> bytes:
    """A step's fixed-length output as the text lines a dataset `input` is read from (`equivalence_common._fixed`
    pads each line back to the record length, so a record that ends in spaces survives)."""
    nl = "\n".encode(enc)
    if len(data) % reclen:
        raise Unsupported(f"an output of {len(data)} bytes is not whole records of {reclen}")
    return b"".join(data[i : i + reclen] + nl for i in range(0, len(data), reclen))


def _digest(data: bytes) -> dict[str, Any]:
    """Size and SHA-256 of a dataset's bytes: the shape `equivalence_forged_spring` reads a Spring run's files in."""
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def forged_stop_run(case: dict[str, Any], java: dict[str, bytes]) -> dict[str, Any]:
    """#8886: the generated job's answer at the step IBM ends (ICE043A), held against IBM and not against the COBOL
    stand-in, which runs the sort IBM refuses: RETURN-CODE 16, no abend, and each of the step's compared outputs
    catalogued and empty (`ibm_stop_leaves`)."""
    rc = java.get("RETURN-CODE", b"").decode()
    abend = java.get("ABEND", b"").decode() or None
    left = ibm_stop_leaves(case)
    written = sorted(dd for dd in left if java.get(dd))
    absent = sorted(dd for dd in left if dd not in java)
    return {"ok": rc == "16" and abend is None and not written and not absent, "abend": {"ibm": None, "java": abend},
            "return_code": {"ibm": "16", "java": rc}, "outputs": {}, "written": written, "absent": absent}  # fmt: skip


def ibm_stop_leaves(case: dict[str, Any]) -> dict[str, bytes]:
    """#12139: what the step IBM ends leaves in each output it makes. It ends normally (RC 16, no abend) before it
    writes a record, so the normal dispositions apply (MVS JCL Reference, DISP): a NEW,CATLG data set stays, empty."""
    return {dd: b"" for dd, spec in case["datasets"].items() if spec.get("compare")}


def _prepare_db2(case: dict[str, Any], corpus: Path) -> None:
    """A Db2 step (#10497), as the step case's own proof prepares it: a database of the pool to this process, then the
    case's tables created from its DDL. Both sides' runs reset them to the seed."""
    if not case.get("db2"):
        return
    import equivalence_db2

    equivalence_db2.hold_lock()
    equivalence_db2.create(case, corpus)


def run_case(
    api: Any,
    job: dict[str, Any],
    work: Path,
    port: bool = True,
    cobol_only: bool = False,
    *,
    step_ports: dict[str, Path] | None = None,
    reuse: Path | None = None,
) -> int:
    """Prove the job. `api` is the `equivalence` module (its run_cobol, compare_run, load_case, ... -- passed in so
    the script run as __main__ and this module share one set of globals).
    `step_ports` ({step_case: port_dir}) and `reuse` (baseline work dir) support job-level mutation runs (#4508)."""
    import equivalence_java as ej
    import mainframe_corpus as mc

    utility_corpus = None  # #10497: a job of utility steps names its corpus itself
    if job.get("corpus"):
        (entry,) = mc.select([job["corpus"]])
        utility_corpus = mc.require_clone(entry)
    try:
        job = read_dd_wiring(job, utility_corpus)  # #11323: the DD-to-dataset wiring the JCL states
        job = read_gdg_wiring(job, utility_corpus)  # #11323: the generation wiring and LIMITs the JCL states
        job = read_cond_wiring(job, utility_corpus)  # #11323: the COND the JCL states for the steps after a stop
        job = read_if_wiring(job, utility_corpus)  # #12139: the JCL's IF blocks
        job = read_only_wiring(job, utility_corpus)  # #12139: the JCL's COND=ONLY steps
        cases = load_steps(job, api.load_case)
        check_job(job, cases)
    except Unsupported as e:
        raise SystemExit(f"{job['name']}: not runnable faithfully: {e}") from e
    if reuse is None:
        api.build_image()
    report: dict[str, Any] = {"case": job["name"], "kind": "job", "job": job.get("job"), "steps": [],
                              "java": "ported" if port else "generated"}  # fmt: skip
    outputs: dict[str, dict[str, bytes]] = {}  # step case -> {dd: COBOL output bytes}
    catalog = _catalog(api, job, cases)
    chain = job_java.Chain(_catalog(api, job, cases)) if job_java.on(job) and not cobol_only else None
    jobs = gdg.job_names(job)
    if source := job.get("utility_steps"):  # #10497: the JCL's leading utility steps, ahead of the case's own
        src = utility_corpus / source[len(CORPUS_PREFIX) :]
        if not src.is_file():
            raise SystemExit(f"{job['name']}: no corpus JCL {source}")
        try:
            report["utility_steps"] = job_utility_steps(src.read_text(encoding="latin-1"), job.get("job"))
        except Unsupported as e:
            raise SystemExit(f"{job['name']}: not runnable faithfully: {e}") from e
        for line in report["utility_steps"]:
            print(f"{job['name']} utility step {line}")
    ok = True
    stop = ibm_stop(job)
    r_idx = restart_step(job)
    pre_needed = _pre_restart_needed(job, r_idx) if r_idx else set()
    if r_idx is not None:
        report["restart"] = {"step": step_names(job)[r_idx], "skipped": step_names(job)[:r_idx]}
    stopped_job: str | None = None  # #8885: the JCL job IBM ended; its later steps are not reached, other jobs run
    not_reached: list[str] = []
    step_coverage: dict[str, dict[str, Any]] = {}
    batch_steps_ran = 0
    launched: list[tuple[int, int, dict[str, bytes]]] = []  # (step, its report row, what the forged job left)
    reads: dict[str, dict[str, bytes]] = {}  # the records each program step read, for a whole_job start (#12139)
    for i, step in enumerate(job["steps"]):
        name = step["case"]
        case = cases[name]
        if stopped_job is not None and jobs[i] == stopped_job:
            not_reached.append(name)
            continue
        if r_idx is not None and i < r_idx:
            # #4508 step restart: steps before the restart step are skipped in the restarted run; when a later
            # step feeds from one or reads its GDG, seed the prior run's cataloged datasets on the oracle only.
            if i in pre_needed:
                catalog.begin_step(jobs[i])
                if "idcams" in step:
                    seed_rep: dict[str, Any] = {"steps": []}
                    _idcams_step(step, outputs, seed_rep, catalog, utility_corpus)
                elif "dsntiaul" not in step:
                    enc = api.data_encoding(case)
                    for dd, ref in step.get("gdg_in", {}).items():
                        _, parts = catalog.read(ref["base"], ref["gen"])
                        data = b"".join(parts)
                        p = work / "feeds" / f"prior-{i + 1}-{name}-{dd}.txt"
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_bytes(records_as_lines(data, case["datasets"][dd]["reclen"], enc))
                        case["datasets"][dd] = {**case["datasets"][dd], "input": str(p.resolve())}
                    for dd, rel in step.get("inputs", {}).items():
                        if is_generated_input(rel):
                            gen = (
                                {**(case["datasets"][dd].get("generate") or {}), **(rel.get("generate") or {})}
                                if isinstance(rel, dict)
                                else case["datasets"][dd].get("generate")
                            )
                            case["datasets"][dd] = {
                                **case["datasets"][dd],
                                "input": GENERATE_INPUT,
                                **({"generate": gen} if gen else {}),
                            }
                        else:
                            path = (
                                rel[len(CORPUS_PREFIX) :]
                                if rel.startswith(CORPUS_PREFIX)
                                else str((JOBS / rel).resolve())
                            )
                            case["datasets"][dd] = {**case["datasets"][dd], "input": path}
                    for dd, feed in step.get("feeds", {}).items():
                        src = outputs.get(feed["step"], {}).get(feed["dd"])
                        if src is not None:
                            p = work / "feeds" / f"prior-{i + 1}-{name}-{dd}.txt"
                            p.parent.mkdir(parents=True, exist_ok=True)
                            p.write_bytes(records_as_lines(src, case["datasets"][dd]["reclen"], enc))
                            case["datasets"][dd] = {**case["datasets"][dd], "input": str(p.resolve())}
                    reused = _load_reused_outputs(reuse, name) if reuse is not None else None
                    if reused is not None:
                        cobol = reused
                    else:
                        (entry,) = mc.select([case["corpus"]])
                        corpus = mc.require_clone(entry)
                        cobol = api.run_cobol(case, corpus, work / f"prior-step{i + 1}-{name}" / "cobol")
                    outputs[name] = cobol
                    if "ABEND" not in cobol:
                        for dd, base in step.get("gdg_out", {}).items():
                            catalog.create(base, cobol[dd])
            report["steps"].append(
                {"case": name, "program": case.get("program"), "ok": True, "status": "skipped", "restart_skipped": True}
            )
            continue
        if "idcams" in step:
            catalog.begin_step(jobs[i])
            ok &= _idcams_step(step, outputs, report, catalog, utility_corpus)
            if ok and chain:
                ok &= _idcams_on_java(step, jobs[i], outputs, report["steps"][-1], catalog, chain, utility_corpus)
            if not ok:
                break
            continue
        if "dsntiaul" in step:
            import equivalence_dsntiaul as unload  # (it imports this module)

            ok &= unload.run(
                job, step, outputs, report, utility_corpus, work, cobol_only, **({"chain": chain} if chain else {})
            )
            continue
        if "dsntep2" in step:
            import equivalence_dsntep2 as tep2  # (it imports this module)

            ok &= tep2.run(
                job, step, report, utility_corpus, work, cobol_only, outputs, **({"chain": chain} if chain else {})
            )
            continue
        if "txt2pdf" in step:
            import equivalence_txt2pdf as txt2pdf  # (it imports this module)

            ok &= txt2pdf.run(api, job, step, report, utility_corpus, work, cobol_only, outputs, chain)
            continue
        if "dsntiad" in step:
            import equivalence_dsntiad as build  # (it imports this module)

            ok &= build.run(
                job, step, report, utility_corpus, work, cobol_only, outputs, **({"chain": chain} if chain else {})
            )
            continue
        if "ieb" in step:
            import equivalence_iebutil as ieb  # (it imports this module)

            ok &= ieb.run(api, job, step, case, outputs, report, utility_corpus, work, cobol_only)
            continue
        if "ftp" in step:
            import equivalence_ftp as ftp  # (it imports this module)

            ok &= ftp.run(job, step, report, utility_corpus, work, cobol_only)
            continue
        if "cics" in step:
            det_dir = (step_ports or {}).get(name)
            ok &= _cics_step(api, i, step, case, outputs, report, work, port, det_dir, cobol_only, chain)
            if not ok:
                break
            continue
        enc = api.data_encoding(case)
        if "forged_job" in step:  # #8886: the Java side enters the step through the forge's generated Spring Batch job
            case["forged_job"] = dict(step["forged_job"])
            if "whole_job" in step["forged_job"] and not cobol_only:
                case["forged_job"]["stage"] = stage_whole_job(
                    job,
                    i,
                    cases,
                    chain.outputs if chain else outputs,
                    work,
                    reads,
                    lambda s, dd: _case_input(api, cases[s], utility_corpus or corpus, dd),
                )
                if port:  # (the other steps the job runs need their ports in the same project)
                    case["also_ports"] = launched_ports(
                        step, cases, utility_corpus or corpus, work / "also", step_ports
                    )
                if chain:
                    chain.whole_job(step, outputs, lambda ref: _dd_reclen(job, cases, ref))
                if step["forged_job"]["whole_job"].get("defines"):
                    case["forged_job"]["catalog_seed"] = old_clusters_deck(job, i)
        if "parm" in step:  # the JCL's own PARM, where the step's case runs a shorter one
            case["parm"] = step["parm"]
        if PARM_TAIL in step.get("assume", {}):
            case["parm_pad"] = step["assume"][PARM_TAIL]
        fed = {}
        catalog.begin_step(jobs[i])
        for dd, ref in step.get("gdg_in", {}).items():  # both sides read the same generation bytes (the COBOL side's)
            what, parts = catalog.read(ref["base"], ref["gen"])
            data = b"".join(parts)
            path = work / "feeds" / f"{i + 1}-{name}-{dd}.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(records_as_lines(data, case["datasets"][dd]["reclen"], enc))
            case["datasets"][dd] = {**case["datasets"][dd], "input": str(path.resolve())}
            fed[dd] = f"{what} ({len(data) // case['datasets'][dd]['reclen']} records)"
        for dd, rel in step.get("inputs", {}).items():
            if is_generated_input(rel):
                gen = (
                    {**(case["datasets"][dd].get("generate") or {}), **(rel.get("generate") or {})}
                    if isinstance(rel, dict)
                    else case["datasets"][dd].get("generate")
                )
                case["datasets"][dd] = {
                    **case["datasets"][dd],
                    "input": GENERATE_INPUT,
                    **({"generate": gen} if gen else {}),
                }
                fed[dd] = "@generate (layout)"
            else:
                path = rel[len(CORPUS_PREFIX) :] if rel.startswith(CORPUS_PREFIX) else str((JOBS / rel).resolve())
                case["datasets"][dd] = {**case["datasets"][dd], "input": path}
        for dd, feed in job_db2.dataset_feeds(step).items():
            src = fed_bytes(outputs, feed, enc)
            if src is None:
                report["steps"].append({"case": name, "ok": False, "stopped": f"{feed['step']} left no {feed['dd']}"})
                ok = False
                break
            path = work / "feeds" / f"{i + 1}-{name}-{dd}.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(records_as_lines(src, case["datasets"][dd]["reclen"], enc))
            case["datasets"][dd] = {**case["datasets"][dd], "input": str(path.resolve())}
            fed[dd] = f"{feed['step']}.{feed['dd']} ({len(src) // case['datasets'][dd]['reclen']} records)"
        else:
            (entry,) = mc.select([case["corpus"]])
            corpus = mc.require_clone(entry)
            java_db2, java_ims = None, None
            if chain:
                java_ims = chain.databases(step, case, outputs, corpus, work / "feeds" / f"{i + 1}-{name}-java")
            case, databases = job_ims.hand_over(case, step, outputs, corpus, work / "feeds" / f"{i + 1}-{name}")
            if chain:
                java_db2 = chain.tables(step, case, outputs, corpus, work / "feeds" / f"{i + 1}-{name}-java")
            case, tables = job_db2.hand_over(case, step, outputs, corpus, work / "feeds" / f"{i + 1}-{name}")
            fed |= databases | tables
            java_in: dict[str, bytes] = {}
            if chain:
                chain.catalog.begin_step(jobs[i])
                java_in = chain.fed(step, {dd: d["reclen"] for dd, d in case["datasets"].items() if "reclen" in d},
                                    outputs, catalog, lambda held, feed: fed_bytes(held, feed, enc))  # fmt: skip
            sw = work / f"step{i + 1}-{name}"
            batch_steps_ran += 1
            reused = _load_reused_outputs(reuse, name) if reuse is not None else None
            if reused is not None:
                cobol = reused
                cobol_dir = reuse / f"step{i + 1}-{name}" / "cobol"
            else:
                _prepare_db2(case, corpus)
                cobol_dir = sw / "cobol"
                cobol = api.run_cobol(case, corpus, cobol_dir)
            outputs[name] = cobol
            reads[name] = {dd: p.read_bytes() for dd in case["datasets"] if (p := cobol_dir / f"{dd}.in").is_file()}
            step_cov = None
            if hasattr(api, "cobol_coverage"):
                trace = cobol_dir / "trace.txt"
                if trace.is_file():
                    step_cov = api.cobol_coverage(case, corpus, [trace], sw / "coverage.json")
                    if step_cov is not None:
                        step_coverage[name] = step_cov
            gdg_created: dict[
                str, dict[str, Any]
            ] = {}  # base -> size and digest of the generation this step catalogued
            if "ABEND" not in cobol:  # a step that abends catalogues nothing
                for dd, base in step.get("gdg_out", {}).items():
                    fed[f"{dd} (out)"] = catalog.create(base, cobol[dd])
                    gdg_created.setdefault(base, _digest(cobol[dd]))
            if cobol_only:
                report["steps"].append(
                    {
                        "case": name,
                        "ok": True,
                        "cobol_only": True,
                        "fed": fed,
                        **({"coverage": step_cov} if step_cov is not None else {}),
                    }
                )
                continue
            if step_ports and name in step_ports:
                det_dir: Path | None = step_ports[name]
            else:
                det_dir = det_port_dir(name, case, corpus, sw) if port else None
            java_dir = cobol_dir
            if java_in or java_ims:
                theirs = {dd: fed_bytes(outputs, f, enc) or b"" for dd, f in job_db2.dataset_feeds(step).items()}
                theirs |= {dd: b"".join(catalog.read(r["base"], r["gen"])[1])
                           for dd, r in step.get("gdg_in", {}).items()}  # fmt: skip
                seeds = {dd[len(job_ims.PREFIX) :]: (outputs[f["step"]][dd], chain.outputs[f["step"]][dd])
                         for dd, f in step.get("feeds", {}).items() if job_ims.is_feed(dd)}  # fmt: skip
                java_dir = job_java.staged(cobol_dir, sw / "java-in", java_in, theirs, seeds)
            java_case = {**case, "db2": java_db2} if java_db2 else case
            runs = ej.run_java_environments(java_case, corpus, sw / "java", java_dir, [ej.environment("default")],
                                            port=port, port_dir=det_dir)  # fmt: skip
            held_to_ibm = i == stop and "forged_job" in step
            if held_to_ibm:
                run = forged_stop_run(case, runs["default"])
            else:
                run = api.compare_run(case, corpus, cobol, runs["default"])
            if chain:
                chain.left(
                    step,
                    {
                        dd: b
                        for dd, b in runs["default"].items()
                        if case["datasets"].get(dd, {}).get("compare") or job_db2.is_feed(dd) or job_ims.is_feed(dd)
                    },
                )
            whole = {}
            if "whole_job" in step.get("forged_job", {}):
                whole = compare_whole_job(job, i, cases, outputs, report, runs["default"])
                launched.append((i, len(report["steps"]), runs["default"]))
                run["ok"] = run["ok"] and all(r["ok"] for r in whole.values())
            ported = java_generations(step, gdg_created, runs["default"])
            java_out = java_outputs(step, case, cobol, runs["default"], run["outputs"])
            report["steps"].append({"case": name, "program": case["program"], "fed": fed, "ok": run["ok"],
                                    **assumed_note(name, case, step, restart_checkid(job) if i == r_idx else None),
                                    "return_code": run["return_code"], "abend": run["abend"],
                                    "outputs": run["outputs"],
                                    **({"coverage": step_cov} if step_cov is not None else {}),
                                    **({"held_against": "IBM ICE043A, not the COBOL stand-in",
                                        "written": run["written"], "absent": run["absent"]} if held_to_ibm else {}),
                                    **({"gdg_created": gdg_created} if gdg_created else {}),
                                    **({"job_steps": whole} if whole else {}),
                                    **({"java_gdg": ported} if ported else {}),
                                    **({"java_out": java_out} if java_out else {}),
                                    **({"subprograms": case["subprograms"]} if case.get("subprograms") else {})})  # fmt: skip
            ok &= run["ok"]
            if i == stop:  # IBM ends the job here (ICE043A, COND=(0,NE) bypasses the rest): the later steps are not run
                stopped_job = jobs[i]
                outputs[name] = ibm_stop_leaves(case)  # the stand-in's records are compared above, never catalogued
                report["ibm_stop"] = {"step": name, "reason": "ICE043A", "job": stopped_job, "not_reached": not_reached}
                continue
            if "ABEND" in cobol and i + 1 < len(job["steps"]):
                report["steps"][-1]["stopped"] = "the step abended: its datasets are not defined, the job stops"
                ok = False
                break
            continue
        break  # a feed had no source
    for i, at, java in launched:  # #12139: the later steps of each launch, and the steps the JCL's IF bypasses
        later = compare_whole_job(job, i, cases, outputs, report, java, later=True)
        if later:
            row = report["steps"][at]
            row["job_steps"] = {**row.get("job_steps", {}), **later}
            good = all(r["ok"] for r in later.values())
            row["ok"], ok = row["ok"] and good, ok and good
    ran = len(job["steps"]) - len(not_reached)
    report["proven"] = (ok and not cobol_only and len(report["steps"]) == ran
                        and not any(s.get("model_only") or s.get("assumed") for s in report["steps"]))  # fmt: skip
    if chain:
        report["java_chain"] = chain.report(report["steps"], len(job["steps"]))
    if agg_cov := _aggregate_coverage(step_coverage, batch_steps_ran):
        report["coverage"] = agg_cov
    work.mkdir(parents=True, exist_ok=True)
    if _export_generations(catalog, work / "generations"):  # #8886 slice 18: the Spring harness seeds from these bytes
        report["generations_dir"] = str(work / "generations")
    if _export_outputs(
        outputs, work / "outputs"
    ):  # #8886 slice 21: a dataset a step's output fed (the KSDS) seeds Spring
        report["outputs_dir"] = str(work / "outputs")
    (work / "report.json").write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    for s in report["steps"]:
        for note in s.get("assumed", []):
            print(f"{job['name']} step {s['case']}: {note}")
        if s.get("restart_skipped"):
            print(f"{job['name']} step {s['case']}: skipped (before RESTART={report['restart']['step']})")
            continue
        if s.get("model_only"):
            print(f"{job['name']} step {s['case']}: {s['program']} model only, rc {s.get('rc')} (Java not compared)")
            continue
        outs = ", ".join(f"{dd} {d['equal']}/{d['records']}" for dd, d in s.get("outputs", {}).items())
        for jcl_step, r in s.get("job_steps", {}).items():
            what = (
                r.get("because", "COND=(0,NE)")
                if r.get("bypassed")
                else (
                    f"cluster {r['cluster']}"
                    if "cluster" in r
                    else f"{r['dd']} {r.get('equal', 0)}/{r.get('records', 0)}"
                )
            )
            print(f"{job['name']} generated job step {jcl_step}: {'equal' if r['ok'] else 'DIFFERS'} "
                  f"({what}, {r['return_code']})")  # fmt: skip
        if s.get("held_against"):
            print(f"{job['name']} step {s['case']}: {'as' if s['ok'] else 'NOT as'} IBM ends it -- forged job RC "
                  f"{s['return_code']['java']}, outputs written {s['written']}, absent {s['absent']} ({s['held_against']})")  # fmt: skip
            continue
        print(f"{job['name']} step {s['case']}: {'equal' if s['ok'] else 'DIFFERS'}"
              + (f" ({outs})" if outs else "") + (f" -- {s['stopped']}" if s.get("stopped") else ""))  # fmt: skip
    if report.get("ibm_stop"):
        print(f"{job['name']}: IBM ends the job at {report['ibm_stop']['step']} (ICE043A); "
              f"not reached: {', '.join(report['ibm_stop']['not_reached'])}")  # fmt: skip
    if report.get("coverage"):
        c = report["coverage"]
        print(
            f"{job['name']} COBOL coverage: paragraphs {c['paragraphs']['covered']}/{c['paragraphs']['live']}"
            f" ({c['paragraphs']['pct']}%), branches {c['branches']['covered']}/{c['branches']['total']}"
            f" ({c['branches']['pct']}%) across {c['steps_measured']}/{c['steps_total']} batch steps"
        )
    if made := report.get("java_chain"):
        apart = [f"{h['step']}.{h['dd']} {h['differing_bytes']}/{h['records']}" for h in made["hand_overs"]
                 if h["differing_bytes"]]  # fmt: skip
        print(f"{job['name']}: all-Java chain {'equal' if made['ok'] else 'NOT equal'} over {len(made['hand_overs'])} "
              f"hand-overs" + (f"; records whose bytes differ from the COBOL side's: {', '.join(apart)}" if apart else ""))  # fmt: skip
    print(f"{job['name']}: {'proven' if report['proven'] else 'NOT proven'} over {ran} of {len(job['steps'])} steps")
    print(f"report: {work / 'report.json'}")
    return 0 if report["proven"] or cobol_only else 1


def _case_input(api: Any, case: dict[str, Any], corpus: Path, dd: str) -> bytes:
    """The fixed records of a case's own input file, as the COBOL run would be given them."""
    spec = case["datasets"][dd]
    return api._fixed(api._input_path(case, corpus, spec["input"]), spec["reclen"], api.data_encoding(case))


def records_of(data: bytes, reclen: int) -> list[bytes]:
    """The fixed records of a file. A length that is not whole records is refused, never rounded."""
    if len(data) % reclen:
        raise Unsupported(f"{len(data)} bytes are not whole records of {reclen}")
    return [data[k : k + reclen] for k in range(0, len(data), reclen)]


def _dd_reclen(job: dict[str, Any], cases: dict[str, dict[str, Any]], ref: dict[str, str]) -> int:
    step = next(s for s in job["steps"] if s["case"] == ref["step"])
    dds = step["idcams"]["dds"] if "idcams" in step else cases[ref["step"]]["datasets"]
    return int(dds[ref["dd"]]["reclen"])


def check_whole_job(job: dict[str, Any], i: int, cases: dict[str, dict[str, Any]]) -> None:
    """`forged_job.whole_job` (#11323) names other steps of the chain, DDs they have, and compared outputs only; `starts`
    and `defines` name earlier ones, `writes` may name a later one (#12139: compared once the chain has run). A step of
    the generated job it does not name is not compared, so `s3_job_proofs` leaves the job without that step's credit."""
    steps, whole = job["steps"], steps_forged(job, i)["whole_job"]
    name = steps[i]["case"]
    defines = whole.get("defines", {})
    if set(whole) - {"defines"} != {"starts", "writes"} or not {**whole["writes"], **defines}:
        raise Unsupported(
            f"step {name}: whole_job is {{'starts', 'writes', 'defines'}}, and writes or defines something"
        )
    if twice := sorted(set(whole["writes"]) & set(defines)):
        raise Unsupported(f"step {name}: whole_job writes and defines both name {twice}")
    before = {s["case"]: s for s in steps[:i]}
    others = {**before, **{s["case"]: s for s in steps[i + 1 :]}}
    for what, ref in [*whole["starts"].items(), *whole["writes"].items(), *defines.items()]:
        src = (others if what in whole["writes"] else before).get(ref.get("step", ""))
        later = src is None and what in whole["starts"] and ref.get("step", "") in others
        if later:  # #12139: a data set only a later step of the chain reads: its own static input file
            src = others[ref["step"]]
        dds = {} if src is None else src["idcams"]["dds"] if "idcams" in src else cases[ref["step"]]["datasets"]
        if ref.get("dd") not in dds:
            raise Unsupported(
                f"step {name}: whole_job {what}: no {'other' if what in whole['writes'] else 'earlier'} step "
                f"{ref.get('step')} with DD {ref.get('dd')}"
            )
        if what in whole["starts"] and "idcams" not in src and not dds[ref["dd"]].get("compare"):
            _check_input_start(f"step {name}: whole_job {what}", src, ref["dd"], dds[ref["dd"]])
        if later and what in whole["starts"]:
            _check_later_start(f"step {name}: whole_job {what}", src, ref["dd"], dds.get(ref["dd"], {}))
            if any(w["dsn"] == what for w in whole["writes"].values()):
                raise Unsupported(f"step {name}: whole_job {what}: a step writes it, so it is not a given input")
        if what in whole["writes"] and not dds[ref["dd"]].get("compare"):
            raise Unsupported(f"step {name}: whole_job {what}: {ref['step']}.{ref['dd']} is not a compared output")
        if what in defines and dds[ref["dd"]].get("cluster") != ref.get("dsn"):
            raise Unsupported(
                f"step {name}: whole_job {what}: {ref['step']}.{ref['dd']} is not the cluster {ref.get('dsn')}"
            )


def _check_input_start(where: str, src: dict[str, Any], dd: str, spec: dict[str, Any]) -> None:
    """A start that names an input DD (#12139): the records the reference step read, so only a sequential, fixed-length
    input of the case itself. A fed DD is another step's output: the start names that step, so that step's bytes (the
    Java side's, in an all-Java chain) are what the generated job finds."""
    if dd in src.get("feeds", {}) or dd in src.get("gdg_in", {}):
        raise Unsupported(f"{where}: {src['case']}.{dd} is fed by another step: name the step that wrote it")
    if "input" not in spec and dd not in src.get("inputs", {}):
        raise Unsupported(f"{where}: {src['case']}.{dd} is neither an input nor a compared output")
    if spec.get("organization", "sequential") != "sequential" or spec.get("record_format") == "V":
        raise Unsupported(f"{where}: {src['case']}.{dd} is not a sequential fixed-length input")


def _check_later_start(where: str, src: dict[str, Any], dd: str, spec: dict[str, Any]) -> None:
    """A start that names a LATER step's DD (#12139): that step has not run, so only the case's own input file."""
    if "idcams" in src or spec.get("compare") or "input" not in spec or dd in src.get("inputs", {}):
        raise Unsupported(f"{where}: {src['case']}.{dd} is a later step's: only the case's own input file can be named")


def steps_forged(job: dict[str, Any], i: int) -> dict[str, Any]:
    return dict(job["steps"][i].get("forged_job") or {})


def stage_whole_job(job: dict[str, Any], i: int, cases: dict[str, dict[str, Any]], outputs: dict[str, dict[str, bytes]],
                    work: Path, reads: dict[str, dict[str, bytes]] | None = None,
                    given: Callable[[str, str], bytes] | None = None) -> dict[str, str]:  # fmt: skip
    """{DSN: file} of the data sets the generated job finds: the reference side's bytes, whole fixed records. What an
    earlier step left (`outputs`), else, for a DD that is only its input, the records it read (`reads`), else, for a
    later step's input, its case's file (`given`)."""
    out = {}
    for dsn, ref in steps_forged(job, i)["whole_job"]["starts"].items():
        data = outputs.get(ref["step"], {}).get(ref["dd"])
        if data is None and reads and not cases[ref["step"]]["datasets"][ref["dd"]].get("compare"):
            data = reads.get(ref["step"], {}).get(ref["dd"])
        if data is None and given and ref["step"] in [s["case"] for s in job["steps"][i + 1 :]]:
            data = given(ref["step"], ref["dd"])
        if data is None:
            raise Unsupported(f"whole_job {dsn}: {ref['step']} left no {ref['dd']}")
        path = work / "feeds" / f"{i + 1}-start-{dsn}.dat"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"".join(records_of(data, _dd_reclen(job, cases, ref))))
        out[dsn] = str(path.resolve())
    for ref in steps_forged(job, i)["whole_job"].get("defines", {}).values():  # the old cluster's one record
        path = work / "feeds" / f"{i + 1}-old-{ref['dsn']}.dat"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"X" * _dd_reclen(job, cases, ref))
        out[ref["dsn"]] = str(path.resolve())
    return out


def old_clusters_deck(job: dict[str, Any], i: int) -> str:
    """The IDCAMS deck that puts the old clusters in the job's catalog: the reference steps' own DEFINEs."""
    defines = steps_forged(job, i)["whole_job"].get("defines", {})
    decks = {ref["step"]: next(s for s in job["steps"] if s["case"] == ref["step"])["idcams"]["deck"]
             for ref in defines.values()}  # fmt: skip
    if bad := [d for d in decks.values() if d.startswith(CORPUS_PREFIX)]:
        raise Unsupported(f"whole_job defines: {bad} is a JCL, not an IDCAMS deck beside the job case")
    return "\n".join((JOBS / d).read_text(encoding="utf-8") for d in decks.values())


def compare_whole_job(job: dict[str, Any], i: int, cases: dict[str, dict[str, Any]], outputs: dict[str, dict[str, bytes]],
                      report: dict[str, Any], java: dict[str, bytes], *, later: bool = False) -> dict[str, dict[str, Any]]:  # fmt: skip
    """Per other JCL step of the launch: the records it wrote and its return code against its reference step's. `ok` needs
    both, and records on the reference side: an empty output shows nothing about a step that moves records."""
    import equivalence_java as ej

    codes = dict(line.rsplit(" ", 1) for line in java.get(ej.JOB_STEP_CODES, b"").decode().splitlines() if " " in line)
    ran = {s["case"]: s for s in report["steps"]}
    got = {}
    before = {s["case"] for s in job["steps"][:i]}
    for jcl_step, ref in steps_forged(job, i)["whole_job"]["writes"].items():
        if (ref["step"] in before) == later:
            continue
        n = _dd_reclen(job, cases, ref)
        want, wrote = outputs.get(ref["step"], {}).get(ref["dd"]), java.get(ej.job_step_key(jcl_step))
        row: dict[str, Any] = {"case": ref["step"], "dd": ref["dd"], "dsn": ref["dsn"], "ok": False}
        done = ran.get(ref["step"], {})
        rc = done["rc"] if "rc" in done else (done.get("return_code") or {}).get("cobol")
        row["return_code"] = {"cobol": f"RC={int(rc)}" if rc is not None else None, "java": codes.get(jcl_step)}
        if want is None or wrote is None:
            row["stopped"] = "the reference step left nothing" if want is None else "the generated job left nothing"
        else:
            a, b = records_of(want, n), records_of(wrote, n)
            row.update(records=len(a), java_records=len(b), equal=sum(x == y for x, y in zip(a, b, strict=False)))
            same_rc = row["return_code"]["cobol"] is not None and len(set(row["return_code"].values())) == 1
            row["ok"] = bool(a) and a == b and same_rc
        got[jcl_step] = row
    if later:  # judged once every reference step has its return code
        return {**got, **if_bypass_rows(job, i, report, codes)}
    for jcl_step, ref in steps_forged(job, i)["whole_job"].get("defines", {}).items():
        done, left = ran.get(ref["step"], {}), java.get(ej.job_step_key(jcl_step))
        want, have = (done.get("clusters") or {}).get(ref["dd"]), left.decode() if left is not None else None
        rcs = {"cobol": f"RC={done['rc']}" if done.get("rc") is not None else None, "java": codes.get(jcl_step)}
        got[jcl_step] = {"case": ref["step"], "dd": ref["dd"], "dsn": ref["dsn"], "return_code": rcs,
                         "cluster": {"cobol": want, "java": have},
                         "ok": want is not None and want == have and rcs["cobol"] is not None
                         and rcs["cobol"] == rcs["java"]}  # fmt: skip
    if i == ibm_stop(job):  # IBM ends the job here: COND=(0,NE), read from the JCL, bypasses each later step (#11323)
        for jcl_step in job.get("ibm_bypasses", []):
            rcs = {"ibm": "BYPASSED", "java": codes.get(jcl_step)}
            got[jcl_step] = {"bypassed": True, "return_code": rcs, "ok": rcs["java"] == "BYPASSED"}
    return got


def has_committed_port(name: str, case: dict[str, Any]) -> bool:
    """A step case proves its Java from `tests/equivalence/<case>/port` (or the case `port_from` names)."""
    return (JOBS.parent / case.get("port_from", name) / "port").is_dir()


def is_det_port_case(name: str) -> bool:
    """True when the case's evidence record says its port is the det translator's (`port.det_port`)."""
    record = JOBS.parent / name / "evidence.json"
    if not record.is_file():
        return False
    return bool(json.loads(record.read_text(encoding="utf-8")).get("port", {}).get("det_port"))


def is_unrecorded_swept_case(name: str) -> bool:
    """A step case with no evidence record that the det sweep still proves: a `case.json`, and no entry in the sweep's
    baseline of ports it does not prove."""
    case_dir = JOBS.parent / name
    if not (case_dir / "case.json").is_file() or (case_dir / "evidence.json").is_file():
        return False
    baseline = JOBS.parent / "det_sweep_baseline.json"
    return name not in json.loads(baseline.read_text(encoding="utf-8"))["det"]


def det_port_dir(name: str, case: dict[str, Any], corpus: Path, work: Path) -> Path | None:
    """#10497: a step case proven by the det sweep commits no port (its evidence is `det_port`); the det translator
    writes it here instead, so the job's Java side is the same translation the sweep proves. A swept case with no
    evidence record yet is the same (`proof_sweep.det_cases` proves every `*/case.json`). None when the case has
    a committed port or is not a det-port case. A translation with holes is refused: a hole is Java the job would silently not run."""
    if has_committed_port(name, case) or not (is_det_port_case(name) or is_unrecorded_swept_case(name)):
        return None
    import det_port

    res = det_port.port_case(name, work, det_port.estate(corpus, work), corpus)
    if res.get("translated") is False or res.get("holes") or res.get("called_holes"):
        why = res.get("error") or f"holes {res.get('holes') or res.get('called_holes')}"
        raise SystemExit(f"{name}: the step has no committed port and its det translation is not whole: {why}")
    return work / name / "port"


def launched_ports(
    step: dict[str, Any], cases: dict[str, dict[str, Any]], corpus: Path, work: Path,
    step_ports: dict[str, Path] | None = None,
) -> list[str]:  # fmt: skip
    """#12139: the ports of the other program steps a forged launch's `whole_job` compares. The generated job runs
    them in the launch step's project, so without its port a program there is the generated skeleton (no output).
    A step with no port (a utility step) adds nothing."""
    dirs = []
    for ref in step["forged_job"].get("whole_job", {}).get("writes", {}).values():
        name = ref["step"]
        if name == step["case"]:
            continue
        found = (step_ports or {}).get(name) or det_port_dir(name, cases[name], corpus, work)
        if found is None and has_committed_port(name, cases[name]):
            found = JOBS.parent / cases[name].get("port_from", name) / "port"
        if found is not None:
            dirs.append(str(found))
    return list(dict.fromkeys(dirs))


def java_generations(
    step: dict[str, Any], created: dict[str, dict[str, Any]], java: dict[str, bytes]
) -> dict[str, dict[str, Any]]:
    """#8886 slice 22: for a step whose Java side ran as the forge's generated Spring Batch job (`forged_job`: the proven port
    is the step's service), the generation that job wrote for each `gdg_out` base, set against the one the COBOL step
    catalogued (`created`): base -> size and digest of the Java bytes, `equal` when both match. The bytes are the newest
    generation the job's DD wrote under its DSN (equivalence_java.forged_job_parts), never the stub's and never rounded.
    Empty for a step not run through a forged job, or one whose Java run left no such DD."""
    if "forged_job" not in step:
        return {}
    got: dict[str, dict[str, Any]] = {}
    for dd, base in step.get("gdg_out", {}).items():
        if base in created and isinstance(java.get(dd), bytes):
            d = _digest(java[dd])
            got[base] = {**d, "equal": (d["size"], d["sha256"]) == (created[base]["size"], created[base]["sha256"])}
    return got


def java_outputs(
    step: dict[str, Any],
    case: dict[str, Any],
    cobol: dict[str, bytes],
    java: dict[str, bytes],
    compared: dict[str, dict[str, Any]] | None = None,
) -> dict[str, dict[str, Any]]:
    """#8886 slice 25: for a step run through a forged job, the bytes the linked port left in each compared DD (`compare`
    in the case's datasets: the program-step datasets, a KSDS or a sequential file, that no GDG catalogs), set against
    the COBOL bytes of the same DD: DD -> size and digest of the Java bytes, `equal` when both match exactly. Empty for a
    step not run through a forged job; a DD either side left no bytes for is left out (never an equal).
    #8886 slice 26: a DD whose bytes differ but whose layout comparison (`compared`, the step's `outputs`) holds every record
    equal with only FILLER bytes apart carries `filler_differs` (the record count): never `equal`, never a difference of a field."""
    if "forged_job" not in step:
        return {}
    got: dict[str, dict[str, Any]] = {}
    for dd, ds in case.get("datasets", {}).items():
        if ds.get("compare") and isinstance(java.get(dd), bytes) and isinstance(cobol.get(dd), bytes):
            d = _digest(java[dd])
            got[dd] = {**d, "equal": java[dd] == cobol[dd]}
            c = (compared or {}).get(dd) or {}
            if (
                not got[dd]["equal"]
                and c.get("filler_differs")
                and not c.get("diffs")
                and c.get("equal") == c.get("records")
            ):
                got[dd]["filler_differs"] = c["filler_differs"]
    return got


def _export_outputs(outputs: dict[str, dict[str, Any]], out: Path) -> bool:
    """Write each step's COBOL output as bytes (`<out>/<step case>/<DD>`, whole fixed records, no line ending): the bytes a
    later step was fed. True when any was written."""
    wrote = False
    for case, dds in outputs.items():
        for dd, data in dds.items():
            if isinstance(data, bytes):
                (out / case).mkdir(parents=True, exist_ok=True)
                (out / case / dd).write_bytes(data)
                wrote = True
    return wrote


def _export_generations(catalog: gdg.Catalog, out: Path) -> bool:
    """Write every generation the chain holds as bytes (`<out>/<base>/G<nnnn>V00`, the layout a Spring datasets directory
    has). True when any was written."""
    wrote = False
    for base, gens in catalog.gens.items():
        for n, payload in gens:
            data = b"".join(payload) if isinstance(payload, list) else payload
            if isinstance(data, bytes):
                (out / base).mkdir(parents=True, exist_ok=True)
                (out / base / f"G{n:04d}V00").write_bytes(data)
                wrote = True
    return wrote


def _cics_step(api: Any, i: int, step: dict[str, Any], case: dict[str, Any], outputs: dict[str, dict[str, bytes]],
               report: dict[str, Any], work: Path, port: bool, port_dir: Path | None, cobol_only: bool,
               chain: job_java.Chain | None = None) -> bool:  # fmt: skip
    """Run one CICS task as a job step (#11324 S4): the earlier steps' datasets go in, the online harness judges the
    task on both sides, and the files the step declares `compare` are its outputs -- as the COBOL task left them,
    a KSDS in key order. The step is proven only when the task is."""
    import equivalence_cics
    import mainframe_corpus as mc

    name, spec = step["case"], step["cics"]
    enc = api.data_encoding(case)
    datasets, fed = dict(case["datasets"]), {}
    for dsn, rel in step.get("inputs", {}).items():
        path = rel[len(CORPUS_PREFIX) :] if rel.startswith(CORPUS_PREFIX) else str((JOBS / rel).resolve())
        datasets[dsn] = {**{k: v for k, v in datasets[dsn].items() if k != "append"}, "input": path}
    for dsn, feed in job_db2.dataset_feeds(step).items():
        src = fed_bytes(outputs, feed, enc)
        if src is None:
            report["steps"].append({"case": name, "ok": False, "stopped": f"{feed['step']} left no {feed['dd']}"})
            return False
        path = work / "feeds" / f"{i + 1}-{name}-{dsn}.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(records_as_lines(src, datasets[dsn]["reclen"], enc))
        datasets[dsn] = {**{k: v for k, v in datasets[dsn].items() if k != "append"}, "input": str(path.resolve())}
        fed[dsn] = f"{feed['step']}.{feed['dd']} ({len(src) // datasets[dsn]['reclen']} records)"
    task = _cics_task(name, case, spec["scenario"])
    scenario = task["name"]
    (entry,) = mc.select([case["corpus"]])
    corpus = mc.require_clone(entry)
    java_files, java_db2, java_ims = {}, None, None
    if chain:
        java_ims = chain.databases(step, case, outputs, corpus, work / "feeds" / f"{i + 1}-{name}-java")
    case, databases = job_ims.hand_over(case, step, outputs, corpus, work / "feeds" / f"{i + 1}-{name}")
    if chain:
        java_db2 = chain.tables(step, case, outputs, corpus, work / "feeds" / f"{i + 1}-{name}-java")
    case, tables = job_db2.hand_over(case, step, outputs, corpus, work / "feeds" / f"{i + 1}-{name}")
    fed |= databases | tables
    if chain:
        reclens = {dsn: d["reclen"] for dsn, d in datasets.items() if "reclen" in d}
        java_files = chain.fed(step, reclens, outputs, gdg.Catalog({}), lambda held, feed: fed_bytes(held, feed, enc))
    sw = work / f"step{i + 1}-{name}"
    (sw / "report.json").unlink(missing_ok=True)  # a kept work dir: an earlier run's verdict is not this one's
    if port and not cobol_only and port_dir is None:  # as a program step: a swept case commits no port (#10497)
        port_dir = det_port_dir(name, case, corpus, sw)
    rc = equivalence_cics.run_case({**case, "datasets": datasets, "scenarios": [task]}, corpus, sw, port=port,
                                   port_dir=port_dir, cobol_only=cobol_only, facades=True,
                                   **({"java_files": java_files} if java_files else {}),
                                   **({"java_db2": java_db2} if java_db2 else {}),
                                   **({"java_ims": java_ims} if java_ims else {}))  # fmt: skip
    judged: dict[str, Any] = {}
    if not cobol_only:
        if not (sw / "report.json").is_file():
            report["steps"].append({"case": name, "ok": False, "stopped": "the task left no report"})
            return False
        judged = json.loads((sw / "report.json").read_text(encoding="utf-8"))
    left = sw / "cobol" / "scenarios" / scenario / "files"
    out: dict[str, bytes] = {}
    java_left: dict[str, bytes] = {}
    for dsn, f in spec["files"].items():
        if not f.get("compare"):
            continue
        if not (left / dsn).is_file():
            report["steps"].append({"case": name, "ok": False, "stopped": f"the task left no {dsn}"})
            return False
        data = (left / dsn).read_bytes()
        records_as_lines(data, f["reclen"], enc)  # whole records of the stated length, or refused
        out[dsn] = _in_key_order(data, f)
        wrote = sw / "java" / "out" / f"{scenario}.{dsn}.out"
        if chain and wrote.is_file():
            records_as_lines(wrote.read_bytes(), f["reclen"], enc)
            java_left[dsn] = _in_key_order(wrote.read_bytes(), f)
    if chain:
        for table in job_db2.left_by(case):
            wrote = sw / "java" / "out" / f"{scenario}.{job_db2.PREFIX.strip()}_{table}.out"
            if wrote.is_file():
                java_left[f"{job_db2.PREFIX}{table}"] = wrote.read_bytes()
        for db in job_ims.left_by(case):
            wrote = sw / "java" / "out" / f"{scenario}.dli" / f"{db}.out"
            if wrote.is_file():
                java_left[f"{job_ims.PREFIX}{db}"] = wrote.read_bytes()
        chain.left(step, java_left)
    databases_left = {}
    for db in sorted(job_ims.left_by(case)):
        dump = left.parent / "out" / f"{db}.out"
        if not dump.is_file():  # the task scheduled no PSB: it handed nothing on
            report["steps"].append({"case": name, "ok": False, "stopped": f"the task left no {job_ims.PREFIX}{db}"})
            return False
        databases_left[f"{job_ims.PREFIX}{db}"] = dump.read_bytes()
    for table in sorted(job_db2.left_by(case)):
        dump = left.parent / "db2" / table
        if not dump.is_file():
            report["steps"].append({"case": name, "ok": False, "stopped": f"the task left no {job_db2.PREFIX}{table}"})
            return False
        databases_left[f"{job_db2.PREFIX}{table}"] = dump.read_bytes()
    outputs[name] = {**out, **databases_left}
    row = {"case": name, "program": case["program"], "scenario": scenario, "fed": fed}
    if cobol_only:
        report["steps"].append({**row, "ok": True, "cobol_only": True})
        return True
    if wrong := _cics_layout_faults(spec["files"], judged.get("files", [])):
        report["steps"].append({**row, "ok": False, "stopped": "; ".join(wrong)})
        return False
    task_out = judged["outputs"].get(scenario)
    ok = rc == 0 and bool(judged.get("proven")) and task_out is not None and not judged.get("refused")
    events = (task_out or {}).get("cobol") or []
    unseen = _not_shown(spec.get("shows", {}), events) + job_ims.replies_not_left(spec.get("replies", {}), events, enc)
    differs = (task_out or {}).get("files", {})
    compared = {}
    for dsn, data in out.items():
        n = len(data) // spec["files"][dsn]["reclen"]
        compared[dsn] = {"equal": differs.get(dsn, {}).get("equal", n if task_out is not None else 0),
                         "records": differs.get(dsn, {}).get("records", n)}  # fmt: skip
    stopped = "the task is not proven" if not ok else "; ".join(unseen)
    report["steps"].append({**row, "ok": ok and not unseen, "outputs": compared,
                            **({"stopped": stopped} if stopped else {})})  # fmt: skip
    return ok and not unseen


def _in_key_order(data: bytes, f: dict[str, Any]) -> bytes:
    """A task's file as whole records, a KSDS in key order."""
    records = [data[at : at + f["reclen"]] for at in range(0, len(data), f["reclen"])]
    if f.get("keys"):
        records = _in_vsam_order(records, f["keys"])
    return b"".join(records)


def _in_vsam_order(records: list[bytes], keys: list[dict[str, int]]) -> list[bytes]:
    """A KSDS's records in VSAM's key order (`idcams_model.key_order`)."""

    def of(r: bytes) -> bytes:
        return b"".join(r[k["offset"] : k["offset"] + k["length"]] for k in keys)

    order = idc.key_order(map(of, records))
    return sorted(records, key=lambda r: order(of(r)))


def _idcams_on_java(step: dict[str, Any], job_name: str, outputs: dict[str, dict[str, bytes]], entry: dict[str, Any],
                    cobol_gens: gdg.Catalog, chain: job_java.Chain, corpus: Path | None) -> bool:  # fmt: skip
    """The IDCAMS step once more, on what Java's earlier steps left (#8888 `java_chain`). `entry`: the step's report."""
    name = step["case"]
    reclens = {dd: d["reclen"] for dd, d in step["idcams"]["dds"].items()}
    chain.catalog.begin_step(job_name)
    chain.fed(step, reclens, outputs, cobol_gens, lambda held, feed: held.get(feed["step"], {}).get(feed["dd"]))
    ran = _idcams_step(step, chain.outputs, chain.utilities, chain.catalog, corpus)
    mine = chain.utilities["steps"][-1]
    if ran and mine.get("model_only"):
        ran, mine["stopped"] = False, "no JDK: the Java IDCAMS step was not run"
    if ran and (apart := job_java.utility_differs(outputs[name], chain.outputs[name])):
        ran, mine["stopped"] = False, f"it left other bytes than the COBOL chain in {', '.join(apart)}"
    if not ran:
        entry.update(ok=False, stopped=f"on the Java chain: {mine.get('stopped')}")
    return ran


def _not_shown(shows: dict[str, str], events: list[dict[str, Any]]) -> list[str]:
    """What the task's last SEND-MAP does not show of `shows` ({map field: text}), on the COBOL side: the Java side's
    screens are compared with it. Without this a view that finds nothing on either side reads equal (#11324)."""
    screens = [e.get("screen") or {} for e in events if e.get("event") == "SEND-MAP"]
    last = screens[-1] if screens else {}
    return [f"{f} shows {last.get(f)!r}, not {want!r}" for f, want in shows.items() if want not in (last.get(f) or "")]


def _cics_layout_faults(files: dict[str, Any], facts: list[dict[str, Any]]) -> list[str]:
    """Where a CICS step's stated file layouts differ from the program's own file definitions."""
    by_base = {f["base"]: f for f in facts}
    wrong = []
    for dsn, f in files.items():
        have = by_base.get(dsn)
        if have is None:
            wrong.append(f"{dsn} is not a file of the program")
            continue
        keys = [{"offset": have["key_offset"], "length": have["key_length"]}] if have.get("key_length") else None
        if (f["reclen"], f.get("keys")) != (have["reclen"], keys):
            wrong.append(f"{dsn} is stated as {f['reclen']} bytes keyed {f.get('keys')}, the program has "
                         f"{have['reclen']} keyed {keys}")  # fmt: skip
    return wrong


def _idcams_step(step: dict[str, Any], outputs: dict[str, dict[str, bytes]], report: dict[str, Any],
                 gens: gdg.Catalog | None = None, corpus: Path | None = None) -> bool:  # fmt: skip
    """Run an IDCAMS step on the model with what the earlier steps left it. Returns False when the job stops here."""
    name, spec = step["case"], step["idcams"]
    gens = gens if gens is not None else gdg.Catalog({})
    entry: dict[str, Any] = {"case": name, "program": "IDCAMS", "ok": False, "model_only": True}
    report["steps"].append(entry)
    catalog: dict[str, Any] = {}
    dds: dict[str, Any] = {}
    fed = {}
    jcl: list[tuple[str, dict[str, str | None]]] = []
    carried: dict[str, tuple[int | None, bytes]] = {}
    geners: list[tuple[str, int, dict[str, tuple[int, str]]]] = []
    sources: dict[str, tuple[int, bytes]] = {}
    ran: list[str] = []
    rest = ""
    submitted: dict[str, Any] = {}
    try:
        if spec["deck"].startswith(CORPUS_PREFIX):
            src = corpus / spec["deck"][len(CORPUS_PREFIX) :]
            if not src.is_file():
                raise Unsupported(f"no corpus JCL {spec['deck']}")
            text = deck_text(spec, src)
            if "submits" in step:  # the submitting step comes off the deck; every other INTRDR DD is still refused
                ((member_dsn, source),) = step["submits"].items()
                text, submit_step, reader = intrdr.split_submit(text, member_dsn)
                member = intrdr.LIBRARY_MEMBER.fullmatch(member_dsn)[1]  # type: ignore[index]  # check_job matched it
                held = corpus / source[len(CORPUS_PREFIX) :]
                if not held.is_file():
                    raise Unsupported(f"no corpus JCL {source}")
                submitted = {"step": submit_step, "dd": reader, "member": member_dsn, "job": member,
                             "cards": len(intrdr.submitted_job(held.read_text(encoding="latin-1"), member)),
                             "java": "the generated job's own submit is run by equivalence_forged_utility.py (S3)"}  # fmt: skip
            carried, ran, named, rest = jcl_utility_steps(text)
            not_issued: list[str] = []
            step_ids: list[str] = []
            jcl = jcl_idcams_steps(rest, not_issued, step_ids, geners if spec.get("generations") else None)
            if spec.get("generations"):
                sources = _source_records(spec, corpus)
                made_here = {b.split("(")[0] for _, wired in jcl for b in wired.values() if b}
                if clash := made_here & set(spec["generations"]):
                    raise Unsupported(f"an IDCAMS DD names the generation data group {sorted(clash)[0]}")
            jcl = _as_declared(jcl, step_ids, spec["dds"])
            if not_issued:
                entry["sdsf_not_issued"] = not_issued  # register X79, assumed
            clash = named & {d["cluster"] for d in spec["dds"].values() if "cluster" in d}
            if clash:
                raise Unsupported(f"a utility step allocates the cluster {sorted(clash)[0]}")
            if ran:
                entry["utility_steps"] = ran
        for dd, d in spec["dds"].items():
            if "path" in d:  # an output only: the path's records, read after the step (#8881)
                continue
            if "organization" in d:  # not in the catalog until the deck defines it
                dds[dd] = idc.Vsam(d["cluster"])
                continue
            if "cluster" in d:
                key = d["keys"][0]
                seed: list[bytes] = []
                feed = step.get("feeds", {}).get(dd)  # a cluster the step starts loaded (CardDemo's TRANSACT KSDS)
                if feed is not None:
                    data = outputs.get(feed["step"], {}).get(feed["dd"])
                    if data is None:
                        entry["stopped"] = f"{feed['step']} left no {feed['dd']}"
                        return False
                    n = d["reclen"]
                    if len(data) % n:
                        raise Unsupported(f"an output of {len(data)} bytes is not whole records of {n}")
                    seed = _in_vsam_order([data[k : k + n] for k in range(0, len(data), n)], [key])
                    fed[dd] = f"{feed['step']}.{feed['dd']} ({len(seed)} records)"
                elif dd in step.get("inputs", {}):  # #12139: records the cluster holds before the job (BDLDUT2)
                    rel, n = step["inputs"][dd], d["reclen"]
                    data = (
                        corpus / rel[len(CORPUS_PREFIX) :] if rel.startswith(CORPUS_PREFIX) else JOBS / rel
                    ).read_bytes()
                    if len(data) % n:
                        raise Unsupported(f"an input of {len(data)} bytes is not whole records of {n}")
                    seed = _in_vsam_order([data[k : k + n] for k in range(0, len(data), n)], [key])
                    fed[dd] = f"{rel} ({len(seed)} records)"
                catalog[d["cluster"]] = idc.Cluster(
                    d["cluster"], True, key["length"], key["offset"], d["reclen"], d["reclen"], seed
                )
                dds[dd] = idc.Vsam(d["cluster"])
                continue
            dsn = next((wired[dd] for _, wired in jcl if wired.get(dd)), None)
            if dsn in carried:
                lrecl, data = carried[dsn]
                feed = None
                if lrecl not in (None, d["reclen"]) or dd in {**step.get("inputs", {}), **step.get("made_up", {})}:
                    raise Unsupported(
                        f"DD {dd}: {dsn} was left by a utility step with LRECL {lrecl} and no other input"
                    )
                fed[dd] = f"{dsn} ({len(data) // d['reclen']} records), from the utility steps"
            elif dd in step.get("gdg_in", {}):  # #8885: a generation, the COBOL-side bytes both sides read
                ref = step["gdg_in"][dd]
                what, parts = gens.read(ref["base"], ref["gen"])
                data = b"".join(parts)
                feed = None
                fed[dd] = f"{what} ({len(data) // d['reclen']} records)"
            elif dd in step.get("made_up", {}):
                made = step["made_up"][dd]
                if dsn != made["dsn"]:
                    raise Unsupported(f"DD {dd}: the JCL names {dsn}, the made-up input is for {made['dsn']}")
                data, feed = _made_up_records(dd, made["file"], d["reclen"]), None
                count = len(data) // d["reclen"]
                fed[dd] = f"{made['file']} ({count} records), made up"
                entry.setdefault("made_up_input", []).append(
                    {"dd": dd, **made, "reclen": d["reclen"], "records": count, "statement": MADE_UP_STATEMENT}
                )
            elif dd in step.get("inputs", {}):
                rel = step["inputs"][dd]  # a shipped file, or (#10497) fixed-block bytes beside the job case
                src = corpus / rel[len(CORPUS_PREFIX) :] if rel.startswith(CORPUS_PREFIX) else JOBS / rel
                if not src.is_file():
                    raise Unsupported(f"input {dd}: no corpus file {step['inputs'][dd]}")
                data = _line_records(dd, src, d["reclen"]) if dd in spec.get("text", []) else src.read_bytes()
                feed = None
                fed[dd] = f"{src.name} ({len(data) // d['reclen']} records)"
            else:
                feed = step.get("feeds", {}).get(dd)
                data = b"" if feed is None else outputs.get(feed["step"], {}).get(feed["dd"])
            if data is None:
                entry["stopped"] = f"{feed['step']} left no {feed['dd']}"
                return False
            n = d["reclen"]
            if len(data) % n:
                raise Unsupported(f"an output of {len(data)} bytes is not whole records of {n}")
            dds[dd] = idc.Sequential(n, [data[k : k + n] for k in range(0, len(data), n)], d.get("disp", "OLD"))
            if feed is not None:
                fed[dd] = f"{feed['step']}.{feed['dd']} ({len(data) // n} records)"
        if jcl:
            wired_dsns = {dd: dsn for _, wired in jcl for dd, dsn in wired.items()}
            before = report["steps"][-2] if len(report["steps"]) > 1 else {}
            if "submitted" in before:
                intrdr.check_feeds(name, step.get("feeds", {}), wired_dsns, before["case"], before["submitted"]["dsns"])
            if submitted:
                submitted["dsns"] = wired_dsns
            _check_wiring(step, jcl)
            runs = [(deck, {_dd_name(k): dds[k] for k in named}) for deck, named in jcl]
        else:
            runs = [((JOBS / spec["deck"]).read_text(encoding="utf-8"), dds)]
        results: list[Any] = []
        assume = spec.get("assume", [])
        for deck, allocated in runs:  # one IDCAMS run per JCL step, on the catalog the step before left
            results.append(idc.run(deck, results[-1].catalog if results else catalog, allocated, assume))
            if results[-1].rc:
                break
        _check_carried(jcl, dds, results)
    except (idc.Refused, Unsupported) as e:
        entry["stopped"] = f"the IDCAMS model refuses: {e}"
        return False
    res = results[-1]
    keys_by_run = [list(named) for _, named in jcl] if jcl else [list(dds)]
    datasets = {
        k: r.datasets[_dd_name(k)]
        for keys, r in zip(keys_by_run, results, strict=False)  # a failed step leaves the later ones unrun
        for k in keys
        if _dd_name(k) in r.datasets
    }
    entry.update(fed=fed, rc=res.rc, log=[line for r in results for line in r.log])
    # #12139: `renamed_to` is the name the step's ALTER NEWNAME leaves the DD's cluster under (BDLDUT2)
    named = {dd: d.get("renamed_to", d["cluster"]) for dd, d in spec["dds"].items() if "cluster" in d}
    held = {dd: res.catalog.get(entry_name) for dd, entry_name in named.items()}
    if clusters := {dd: c for dd, c in held.items() if isinstance(c, idc.Cluster)}:
        import equivalence_java as ej

        entry["clusters"] = {dd: ej.cluster_text(c) for dd, c in clusters.items()}
    if len(runs) > 1:
        entry["jcl_steps"] = [r.rc for r in results]
    if assumed := [note for r in results for note in r.assumed]:
        entry["assumed"] = assumed  # #10496: never proven
    java = _compare_java(
        runs[0][0], catalog, runs[0][1], *([runs[1:]] if runs[1:] else []), **({"assume": assume} if assume else {})
    )  # #8881: the Java runtime's step against the model, on the same input
    if java is not None:
        entry["java"] = java
        entry["model_only"] = False
        if not java["equal"]:
            entry["stopped"] = f"the Java IDCAMS step differs from the model: {java['differs']}"
            return False
    if res.rc and len(runs) > 1:  # the later JCL steps never ran: there is no end state to record
        entry["stopped"] = f"JCL step {len(results)} of {len(runs)} ended with condition code {res.rc}"
        return False
    outputs[name] = {}
    for dd, d in spec["dds"].items():
        if "path" in d:  # the records read through the path, in alternate-key order (SC23-6846-60 BLDINDEX)
            try:
                recs = idc.path_records(res.catalog, d["path"])
            except idc.Refused as e:
                entry["stopped"] = f"the IDCAMS model refuses: {e}"
                return False
        else:
            if "organization" in d and (wrong := _check_organization(d, held.get(dd))):
                entry["stopped"] = wrong
                return False
            if "renamed_to" in d and (held[dd] is None or d["cluster"] in res.catalog):
                entry["stopped"] = f"DD {dd}: {d['cluster']} was not renamed to {d['renamed_to']}"
                return False
            recs = res.catalog[named[dd]].records if "cluster" in d else datasets[dd].records
        outputs[name][dd] = b"".join(recs)
        entry.setdefault("records", {})[dd] = len(recs)
    if res.rc and not _rc_is_assumed(res):  # COND=(0,NE) on the next step: it is bypassed, the job's chain stops
        entry["stopped"] = f"IDCAMS ended with condition code {res.rc}"
        return False
    if spec.get("generations"):  # every IDCAMS step ended 0, so COND=(0,NE) bypasses none of them
        try:
            after, made = jcl_generation_steps(rest, geners, [r.catalog for r in results], sources, spec["generations"])
        except (idc.Refused, Unsupported) as e:
            entry["stopped"] = f"the utility model refuses: {e}"
            return False
        entry["utility_steps"] = ran + after
        for base, held in made.items():
            outputs[name][gdg.label(base, 1)] = held
            entry.setdefault("records", {})[f"{base}(+1)"] = len(held) // spec["generations"][base]["reclen"]
            entry.setdefault("gdg_created", {})[base] = _digest(held)
    for dd, base in step.get("gdg_out", {}).items():  # #8885: the step ended clean, base(+1) is catalogued
        fed[f"{dd} (out)"] = gens.create(base, outputs[name][dd])
        entry.setdefault("gdg_created", {})[base] = _digest(outputs[name][dd])
    if submitted:  # recorded only when the step ended clean
        entry["submitted"] = submitted
    entry["ok"] = True
    return True


def _rc_is_assumed(res: Any) -> bool:
    """True when condition code 4 is the ASSUMED outcome's and nothing else's (#10496): no `SET MAXCC`, and as many
    commands ended 4 as there are assumptions."""
    return (
        res.rc == 4
        and bool(res.assumed)
        and not any(line.startswith("SET MAXCC") for line in res.log)
        and sum(line.endswith(": condition code 4") for line in res.log) == len(res.assumed)
    )


def _compare_java(
    sysin: str,
    catalog: dict[str, Any],
    dds: dict[str, Any],
    then: list[tuple[str, dict[str, Any]]] | None = None,
    assume: list[str] | None = None,
) -> dict[str, Any] | None:
    """The Java step against the model (`equivalence_idcams_java.compare`); None with no JDK. A seam for tests."""
    import equivalence_idcams_java as eij

    return eij.compare(sysin, catalog, dds, then or (), assume or ())


def _catalog(api: Any, job: dict[str, Any], cases: dict[str, dict[str, Any]]) -> gdg.Catalog:
    """The job's GDG catalog, its declared generations read from files beside the job case as the consuming steps
    read a dataset (one data page for every step that touches a base)."""
    import equivalence_common as common

    gdgs = gdg.check_declarations(job)
    encs = {api.data_encoding(cases[s["case"]]) for s in job["steps"] if "gdg_in" in s or "gdg_out" in s}
    if len(encs) > 1:
        raise SystemExit(f"{job['name']}: not runnable faithfully: steps that share a GDG use different data pages")
    enc = next(iter(encs), "latin-1")
    loaded = {b: [common._fixed(JOBS / rel, spec["reclen"], enc) for rel in spec.get("generations", [])]
              for b, spec in gdgs.items()}  # fmt: skip
    return gdg.Catalog(gdgs, loaded)


def work_dir(keep: Path | None, name: str) -> Path:
    return keep or Path(tempfile.mkdtemp(prefix=f"equiv_{name}_"))
