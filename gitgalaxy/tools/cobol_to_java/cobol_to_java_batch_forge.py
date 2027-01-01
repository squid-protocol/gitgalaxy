# ==============================================================================
# GitGalaxy Tool: JCL job flow -> Spring Batch jobs (#3622)
#
# PURPOSE:
# Most JCL in an estate is not application work: it compiles (IGYCRCTL), links (HEWL /
# IEWL), assembles, translates, updates the CSD, drives a workload simulator. Each job
# is classified from its steps (job_steps, PROC calls expanded):
#
#   application   runs a program of the estate (EXEC PGM=, or through a PROC)
#                 -> a Spring Batch Job;
#   runner        runs IKJEFT01 / IKJEFT1B / DFSRRC00 and what it runs is not known -- a
#                 SYSTSIN member not in the repository, a REXX / CLIST exec -- listed, not
#                 generated. #3710: a runner step whose program the engine resolved
#                 (job_steps `runner_programs`: SYSTSIN RUN PROGRAM / CALL, DFSRRC00 PARM)
#                 counts as that program: an estate program makes the job an
#                 application job, an IBM utility (DSNTEP2, DSNTIAD) a utility job;
#   utility       only data utilities (IDCAMS, IEBGENER, SORT, IEFBR14, ...) --
#                 VSAM defines, loads, copies. #10492: generated like an application
#                 job when every step runs a modelled utility (MODELLED_UTILITIES) and
#                 the estate has an application job; a step whose deck is refused is a
#                 named TODO. Otherwise listed, not generated. #10493: a PGM=FTP step is
#                 refused by name (a remote transfer is not modelled), so its job is listed; likewise a
#                 DSNTIAUL / DSNTEP2 / DSNTEP4 / DSNTIAD step (DB2_SAMPLES) and an IMS database
#                 utility step (IMS_UTILITIES: PGM=, or a DFSRRC00 PARM that names it). #10497: the one
#                 exception is a DSNTIAUL unload the model covers (`_dsntiaul_deck`), which is run;
#   build         compilers, linkers, CSD updates, tooling -- listed, not generated.
#
# The listing is resources/batch/jcl-jobs.json. An application job becomes one
# `<Job>JobConfig` (@Configuration, one @Bean Job, its steps in JCL order, a PROC's
# steps expanded as `STEP.PROCSTEP`) over a small runtime in the batch package:
#   Dd / DatasetResolver  each step's DDs (job_dds) and datasets as files under
#                         gitgalaxy.datasets.directory, GDG generations kept apart;
#   JclConditions         COND= (step and job) and IF / THEN / ELSE, evaluated against
#                         the return codes of the steps before -- a satisfied COND
#                         bypasses the step, as JCL does;
#   JclSteps              the tasklets: a program step calls its service's `runBatch(dds, parm)`
#                         and records RETURN-CODE; IEFBR14 creates / deletes datasets per
#                         their DISP; IEBGENER / ICEGENER copies SYSUT1 to SYSUT2 (appending
#                         with DISP=MOD, else a DUMMY SYSUT1 leaves SYSUT2 empty, refusing
#                         non-empty SYSIN editing decks); IDCAMS REPRO (`det/idcams.py`)
#                         copies records and DFSORT (`SORT` / `DFSORT` / `ICEMAN`,
#                         `det/dfsort.py`) lowers supported control statements to COBOL
#                         (anything outside the modeled subset is refused by name); DSNTIAUL with
#                         PARMS('SQL') unloads its SELECTs to the SYSRECnn datasets
#                         (`det/dsntiaul.py`, record bytes ASSUMED, register F7); any other
#                         unimplemented utility fails the job unless
#                         gitgalaxy.batch.skip-unimplemented -- never a silent success;
#   JclJobLauncher        runs a job by its JCL name (the REST endpoint, and the programs
#                         that submit jobs through the internal reader: job_submissions);
#   CobolFiles / CobolAbend  a ported program's FILE STATUS per I/O statement and its abends
#                         (#4023 follow-up), with the equivalence harness's fault plan.
# ==============================================================================
from __future__ import annotations

import json
import re
import zlib
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from gitgalaxy.core.jcl_flow import flow_refusal, job_cond_refusal
from gitgalaxy.core.jcl_restart import JclRestartRefused, restart_cut
from gitgalaxy.core.jcl_runners import systsin_programs
from gitgalaxy.core.job_flow import is_control_dd
from gitgalaxy.tools.cobol_to_java.cobol_to_java_common import TraceLog, java_path, status_text
from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base
from gitgalaxy.tools.cobol_to_java.det import (
    beans,
    dfsort,
    dsntep2,
    dsntiad,
    dsntiaul,
    idcams,
    idcams_model,
    ims_region,
    tso,
)
from gitgalaxy.tools.cobol_to_java.java_target import JavaTarget, record_charset_java

SUBPACKAGE = "batch"
# IBM's PL/I compiler, spelled in two parts: its name holds the two-byte DOS executable
# signature, which the X-Ray Inspector flags in a file's first 8 KB.
_PLI_COMPILER = "IBM" + "ZPLI"
BUILD_PROGRAMS = frozenset({
    "IGYCRCTL", "IGYCRCTL2", "HEWL", "IEWL", "IEWBLINK", "HEWLH096", "HEWLKED", "ASMA90", "IEV90",
    "DFHECP1$", "DFHEAP1$", "DFHEPP1$", "DFHEDP1$", _PLI_COMPILER, "IEL0AA", "IEL1AA", "DSNHPC", "DSNHPSM",
    "DSNHLI", "DFHCSDUP", "DFHMAPS", "EYU9XDUT", "EYU9XECS", "IEBCOPY", "BPXBATCH", "ITPSTL",
    "ITPENTER", "ITPLL", "IEBUPDTE", "AMBLIST", "IKJEFT1A",
})  # fmt: skip
# #10493: SDSF in batch issues the commands of its ISFIN. The one shape modelled is a MODIFY asking a CICS region to
# open, close, enable or disable one file (register X79): CEMT's minimum abbreviations, as in `CEMT SET FIL(X) CLO`.
SDSF = frozenset({"SDSF"})
_SDSF_FILE_STATE = re.compile(
    r"/(?:F|MODIFY) +[A-Z0-9$@#]{1,8}, *'CEMT +SET +FI(?:L|LE)?\( *[A-Z0-9$@#]{1,8} *\) *"
    r"(?:OP(?:EN?)?|CL(?:O|OS|OSE|OSED)?|ENA(?:B|BL|BLE|BLED)?|DIS(?:A|AB|ABL|ABLE|ABLED)?)'",
    re.I,
)
# #10493: z/OS's batch FTP client moves files to or from a remote server. A session that only sends is run (`_ftp_step`);
# any other is refused. The subcommands (SYSIN / INPUT) carry the logon, so the refusal quotes nothing the step codes.
FTP = frozenset({"FTP"})
# #10493: Db2's supplied programs that DSN RUN starts on SYSIN (SQL statements, or DSNTIAUL's table names). No oracle
# runs them. #10497: one DSNTIAUL shape is modelled (`_dsntiaul_deck`, register F7, ASSUMED); the rest are refused.
DB2_SAMPLES = {
    "DSNTIAUL": "unloads rows to the SYSRECnn datasets",
    "DSNTEP2": "runs the SQL statements of SYSIN",
    "DSNTEP4": "runs the SQL statements of SYSIN",
    "DSNTIAD": "runs the SQL statements of SYSIN",
}
# #10493: IMS's database utilities (names and purposes: IBM IMS Database Utilities), run directly or as the program of a
# DFSRRC00 utility region (PARM=(ULU,name,dbd)). Not modelled: no oracle runs them, and their data sets are in IMS's own
# formats (the HD unload layout this repository reads is one file's observation, register I6).
IMS_UTILITIES = {
    "DFSURGU0": "unloads a database (HD reorganization unload)",
    "DFSURGL0": "reloads a database (HD reorganization reload)",
    "DFSURUL0": "unloads a database (HISAM reorganization unload)",
    "DFSURRL0": "reloads a database (HISAM reorganization reload)",
    "DFSURPR0": "prepares the reorganization of databases (prereorganization)",
    "DFSURGS0": "scans a database for logical relationships",
    "DFSURG10": "resolves segment prefixes (prefix resolution)",
    "DFSURGP0": "updates segment prefixes (prefix update)",
    "DFSUDMP0": "takes an image copy of a database",
    "DFSURDB0": "recovers a database",
}
# #11320 (register X87, ASSUMED): steps with no oracle are modelled as "ends RC 0, moves nothing, the log says so" (the
# SDSF shape, X79). DFSURGU0 under a DFSRRC00 `ULU` region (the HD unload; its DFSURGU1 output is not written).
_IMS_UNLOAD_PARM = re.compile(
    r"\(?[ \t]{0,8}ULU[ \t]{0,8},[ \t]{0,8}DFSURGU0[ \t]{0,8},[ \t]{0,8}[A-Z0-9$@#]{1,8}[ \t]{0,8}\)?", re.I
)
# FTP (#10493, register X89): the subcommands of a session that only sends, as cobolrt/job/FtpSend.java runs them.
_FTP_COMMAND = re.compile(r"ASCII|PWD|DIR|QUIT|CD +[^\s';+]{1,200}|PUT +'([A-Z0-9$@#.]{1,44})' +[^\s';+]{1,200}", re.I)
# TXT2PDF (register X88): a REXX exec no estate ships, so only the one command shape read from CardDemo's deck (BROWSE Y IN
# DD:ddname OUT 'dsn') is taken; our own writer (cobolrt/job/Txt2pdf.java) makes its PDF.
_TXT2PDF_DECK = re.compile(
    r"\s{0,200}(%TXT2PDF[ \t]{1,40}BROWSE[ \t]{1,40}Y[ \t]{1,40}IN[ \t]{1,40}DD:([A-Z0-9$@#]{1,8}))[ \t]{1,40}"
    r"(?:\+[ \t]{0,72}\n[ \t]{0,72})?(OUT[ \t]{1,40}'[A-Z0-9$@#.]{1,44}')\s{0,200}",
    re.I,
)
_ASSUMED_NOTE = {
    "DFSURGU0": "IMS unload not run (ASSUMED, X87): the DFSURGU1 unload data set is not written",
}
_IEBCOPY_NOTE = "IEBCOPY library copy not run (ASSUMED, X93): no member of {out} is written"
_SYSIN = "SYSIN"  # a DD name of the step, not a config key
_SYMBOLIC_DECK = "has an in-stream deck that holds symbols (not substituted here)"
_DSNTIAD_NOTE = "DSNTIAD SQL not run (ASSUMED, Q12): no Db2 storage groups, databases or table spaces here"
RUNNERS = frozenset({"IKJEFT01", "IKJEFT1A", "IKJEFT1B", "DFSRRC00", "DFSRRC0"})
COPY = frozenset({"IEBGENER", "ICEGENER"})
IDCAMS = frozenset({"IDCAMS"})  # #4268: a REPRO INFILE/OUTFILE step is a record copy
SORTS = frozenset({"SORT", "DFSORT", "ICEMAN", "SYNCSORT", "ICETOOL"})
# #10492: the utilities the forge models; a utility job whose every step runs one is generated
MODELLED_UTILITIES = COPY | IDCAMS | SORTS | SDSF | {"IEFBR14"}
IEB = frozenset({"IEBUPDTE", "IEBPTPCH", "IEBCOMPR"})  # #12139 (register X97)
DFSORT = frozenset({"SORT", "DFSORT", "ICEMAN"})  # #4268: the programs whose SYSIN is DFSORT control statements


@dataclass
class Step:
    jcl: str  # the step's JCL name (STEP or STEP.PROCSTEP)
    name: str  # unique Spring Batch step name
    program: str | None
    cond: str | None
    if_cond: str | None
    line: int | None
    ordinal: int
    proc_step: str | None
    dds: list[dict] = field(default_factory=list)
    key: str | None = None  # the estate program's skeleton key
    runner: str | None = None  # #3710: the runner (IKJEFT01, DFSRRC00) that runs `program`
    via: str | None = None  # how: RUN PROGRAM / TSO CALL / DFSRRC00
    unresolved: str | None = None  # what the runner runs, when not a known program
    commands_only: bool = False  # a TSO runner running commands (DSN FREE / BIND, RACF), no program
    parm: str | None = None  # #3624: the text EXEC PARM= passes the program
    ieb: str | None = None  # #12139: the JclSteps call arguments of a modelled IEB utility, after `dds`
    refused: str | None = None  # #4268: why a utility step the model cannot run is not lowered (named)
    lowered: str | None = None  # #4268: a DFSORT step lowered to COBOL (dfsort.cobol_program)
    sort_service: str = ""  # #4268: the class of its det translation (a service the step runs), "" until ported
    sort_java: str = ""  # that service's source
    concat: int = 0  # a SORT whose SORTIN is a concatenation: its datasets (the k-th, k > 1, is the DD `SORTIN<k>`)
    if_chain: list[list] = field(
        default_factory=list
    )  # #8886: [IF line key, condition, in its ELSE clause], outermost first
    job_refused: str = ""  # #10025: why the whole job's step flow is refused (`jcl_flow.flow_refusal`)
    concat_refused: str | None = None  # #4891: the step reads a concatenated DD the runtime binds one dataset of
    call_refused: str | None = None  # #4891: why every step of this step's procedure call is refused
    temp_refs: dict[str, tuple[Step, str]] = field(
        default_factory=dict
    )  # #10086: `*.step.dd` -> the temporary's step, DD
    instream: list[tuple[int, str, str | None]] = field(
        default_factory=list
    )  # #10086: (line, DD, body) of each in-stream deck the program step is handed
    symbol_refused: str | None = None  # #10065: a plain step's PGM, PARM, DSN or DISP still holds a `&symbol`
    not_ported: str = ""  # why the lowered program is not run (the det translation failed or holds holes)
    lowered_note: str = ""  # where its record length came from
    # #8886: the lowered SORT builds fewer bytes (OUTREC) than its SORTOUT's fixed LRECL: IBM ends it, RC=16
    ice043a: str = ""  # IBM ends the DFSORT step (ICE043A, #8886; ICE222A, #12139): the message it is ended with
    lowered_path: str = ""  # its resource, set once the job's class is named
    copy_dds: tuple[str, str] | None = None  # #4268: the (input, output) DDs of an IDCAMS REPRO copy
    idcams_deck: str | None = (
        None  # #8886: an IDCAMS deck the det model runs (cobolrt/job/Idcams.java), not a REPRO copy
    )
    operator_commands: list[str] = field(default_factory=list)  # #10493: an SDSF step's modelled ISFIN commands
    dsntep2: str | None = None  # #11321: the SYSIN of a DSNTEP2 step the model runs (cobolrt/job/Dsntep2.java)
    dsntiad: str | None = None  # #11322: the SYSIN of a DSNTIAD step the model runs (cobolrt/job/Dsntiad.java)
    frees: tuple[str, ...] = ()  # #11321: FREE commands after a stubbed DSNTIAD's RUN
    dsntiaul: str | None = None  # #10497: the SYSIN of a DSNTIAUL unload the model runs (cobolrt/job/Dsntiaul.java)
    txt2pdf: tuple[str, int] | None = None  # X88: the TXT2PDF command (one line) and its input's record length
    ftp: tuple[str, str, int] | None = None  # X89: an FTP step's host, subcommands and record length (0: not stated)
    assumed: str = ""  # #11320: the log line of a step modelled as "RC 0, moves nothing" (ASSUMED, register X87)
    copies_to: list[str] = field(default_factory=list)  # #12139: the libraries an assumed IEBCOPY writes

    @property
    def hole_kind(self) -> str:
        """#10493: the S1 hole kind of a step that has one of its own, "" for the job's kind."""
        if self.program in FTP:
            return "ftp"
        if (
            self.program in DB2_SAMPLES
            and not self.key
            and self.dsntiaul is None
            and self.dsntep2 is None
            and self.dsntiad is None
        ):  # an estate program is run
            return "db2-sql"
        if self.program in IMS_UTILITIES and not self.key:
            return "ims-utility"
        return "sdsf" if self.program in SDSF else ""


@dataclass
class Job:
    file: str
    job: str
    cond: str | None
    kind: str
    reason: str
    steps: list[Step]
    cls: str = ""
    spring: str = ""  # the Spring Batch job name
    index: int | None = None  # #10008: which job of a file with several JOB cards (`job_index`), else None
    modelled: bool = False  # #10492: a utility job whose every step runs a modelled utility
    restart_note: str = ""  # #12139: where JOB RESTART= starts the job, and what is not run

    @property
    def forged(self) -> bool:
        """#10492: the forge generates this job: an application job, or a utility job of modelled utilities only."""
        return self.kind == "application" or (self.kind == "utility" and self.modelled)


def _unit(row: dict) -> tuple[str, int | None]:
    """The job a fact row belongs to (#10008): its file and, in a file of several JOB cards, its `job_index`."""
    return row["file"], row.get("job_index")


def _gdg_defines(deck: str) -> list[tuple[str, int, bool, bool]]:
    """(base, LIMIT, EMPTY, SCRATCH) of each IDCAMS DEFINE GENERATIONDATAGROUP in a control deck. NOEMPTY and
    NOSCRATCH are IDCAMS's defaults. A definition whose name or limit is not literal gives no entry."""
    text = re.sub(r"/\*.*?\*/", " ", "\n".join(line[:72].rstrip() for line in deck.split("\n")), flags=re.S)
    commands = re.sub(r"[ \t][-+]\n", " ", text).upper().split("\n")
    out = []
    for command in commands:
        if not re.match(r"\A\s*(?:DEF|DEFINE)\s+(?:GENERATIONDATAGROUP|GDG)\b", command):
            continue
        name = re.search(r"\bNAME\s*\(\s*([A-Z0-9#$@.\-]+)\s*\)", command)
        limit = re.search(r"\b(?:LIMIT|LIM)\s*\(\s*(\d{1,4})\s*\)", command)
        if name and limit:
            words = set(re.findall(r"[A-Z]+", command))
            out.append((name[1], int(limit[1]), bool(words & {"EMPTY", "EMP"}), bool(words & {"SCRATCH", "SCR"})))
    return out


def _cluster_sizes(deck: str) -> list[tuple[str, int, int]]:
    """(cluster, average, maximum) of each IDCAMS DEFINE CLUSTER in a control deck that states a literal NAME and one
    RECORDSIZE(avg max) (#4890). A cluster whose DATA / INDEX parts state a different RECORDSIZE gives one entry per
    pair, so the caller sees the disagreement. A name that is not literal, or no RECORDSIZE, gives no entry."""
    text = re.sub(r"/\*.*?\*/", " ", "\n".join(line[:72].rstrip() for line in deck.split("\n")), flags=re.S)
    commands = re.sub(r"[ \t][-+]\n", " ", text).upper().split("\n")
    out: list[tuple[str, int, int]] = []
    for command in commands:
        if not re.match(r"\A\s*(?:DEF|DEFINE)\s+(?:CLUSTER|CL)\b", command):
            continue
        name = re.search(r"\bNAME\s*\(\s*([A-Z0-9#$@.\-]+)\s*\)", command)
        if not name:
            continue
        out.extend(
            (name[1], int(m[1]), int(m[2]))
            for m in re.finditer(r"\b(?:RECORDSIZE|RECSZ)\s*\(\s*(\d+)[\s,]+(\d+)\s*\)", command)
        )
    return out


def _jstr(v: Any, text: bool = False) -> str:
    if v is None:
        return "null"
    out = str(v).replace("\\", "\\\\").replace('"', '\\"')
    if text:  # a multi-line deck: the line ends are escapes, so the literal stays on one source line
        out = out.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    return '"' + out + '"'


# A step name where JCL refers to one: `(4,LT,Q1)` in COND=, `Q1.RC` / `Q1.RUN` / `Q1.ABEND` in an IF relation.
_COND_NAME = re.compile(r"(\(\s*\d+\s*,\s*[A-Z]{2}\s*,\s*)([A-Z@#$][A-Z0-9@#$]*)(?=\s*[,)])", re.I)
_IF_NAME = re.compile(r"(?<![A-Z0-9@#$.])([A-Z@#$][A-Z0-9@#$]*)(?=\.(?:RC|RUN|ABENDCC|ABEND)\b)", re.I)
# A JCL symbol still in a value: `&NAME`. `&&` is taken first, left to right (a temporary dataset's `&&NAME`, or a
# literal ampersand), so the third of `&&&NAME` still opens a symbol.
_SYMBOL = re.compile(r"&&|(&[A-Z@#$][A-Z0-9@#$]*)", re.I)


_ABSOLUTE_GENERATION = re.compile(r"\.G\d{4}V\d{2}$")


def _assumed_copies(steps: list[Step]) -> set[str]:
    """#12139: {"IEBCOPY"} when the job has IEBCOPY steps and every one is assumed, so it is no build tool here."""
    copies = [st for st in steps if st.program == "IEBCOPY"]
    return {"IEBCOPY"} if copies and all(st.assumed for st in copies) else set()


def _symbol_in(value: object) -> str | None:
    """The first JCL symbol still written in `value`, None when it holds none."""
    return next((m[1] for m in _SYMBOL.finditer(str(value or "")) if m[1]), None)


def _passed_parm(parm: str | None) -> str | None:
    """The text EXEC PARM= passes the program. JCL Reference, "Character sets": a parameter's ampersand that is not a
    symbol is coded as two, and "The system treats double ampersands as a single character". Not for a PARMS taken from
    in-stream data, where IBM does no two-to-one compression."""
    return parm if parm is None else parm.replace("&&", "&")


def _called_steps(call: dict) -> tuple[list[dict] | None, str | None]:
    """The procedure steps one EXEC of a procedure runs, as that call states them, or why the call is refused.

    IBM JCL Reference, EXEC parameters on a call of a procedure: `PARM=` goes to the first step and nullifies the
    others', `COND=` replaces every step's, and `PARM.procstep=` / `COND.procstep=` replace one step's. A name in a
    COND or IF relation that is one of the procedure's steps is that step under this call, `CALL.PROCSTEP`; the
    EXEC's own unqualified COND= is taken as written."""
    proc, steps = call["proc"], call.get("expands_to") or []
    if not steps:
        return None, (f"calls procedure {proc}, which is not expanded (not in the repository, or more than one "
                      "member of that name)")  # fmt: skip
    if why := call.get("nest_refused"):  # #4891: `galaxy_ir` did not flatten its nested calls
        return None, why
    names = {str(ps["step"] or "").upper() for ps in steps}
    parms = {o["step"]: o["parm"] for o in call.get("parm_overrides") or []}
    conds = {o["step"]: o["cond"] for o in call.get("cond_overrides") or []}
    parm, cond = call.get("parm"), call.get("cond")
    if (parm is not None or cond or parms or conds) and call.get("nested"):
        return None, f"passes PARM= / COND= to procedure {proc}, which calls procedures: not answered"
    if (parm is not None and parms) or (cond and conds):
        return None, f"codes a keyword both with and without .procstep on its call of {proc}: not answered"
    if absent := sorted((set(parms) | set(conds)) - names):
        return None, f"overrides {', '.join(absent)}, which procedure {proc} has no step named"

    def under_call(pattern: re.Pattern, text: str | None) -> str | None:
        def name(m: re.Match) -> str:
            head, step = (m[1], m[2]) if m.re is _COND_NAME else ("", m[1])
            return f"{head}{call['step']}.{step}" if step.upper() in names else m[0]

        return pattern.sub(name, text) if text else text

    out = []
    for at, ps in enumerate(steps):
        step = str(ps["step"] or "").upper()
        new = dict(ps)
        if parm is not None:
            new["parm"] = parm if at == 0 else None
        new["parm"] = parms.get(step, new.get("parm"))
        if new["parm"] != ps.get("parm") and any(r.get("source") == "parm" for r in ps.get("runner_programs") or []):
            return None, f"overrides the PARM= that names the program of {step} in {proc}: not answered"
        new["cond"] = cond or under_call(_COND_NAME, conds.get(step, ps.get("cond")))
        new["if_cond"] = under_call(_IF_NAME, ps.get("if_cond"))
        if ps.get("if_chain"):
            new["if_chain"] = [[line, under_call(_IF_NAME, expr), other] for line, expr, other in ps["if_chain"]]
        out.append(new)
    return out, None


def _temp_name(st: Step, dd: str) -> str:
    """The `&&SYSn.step.dd` name `_dds` gives the system-named temporary of DD `dd` (n: its place among the named DDs)."""
    at = 0
    for d in st.dds:
        if d.get("dd"):
            if d["dd"] == dd and d.get("kind") == "TEMP":
                return f"&&SYS{at}.{st.name}.{dd}"
            at += 1
    raise KeyError(dd)


def _referback_refusal(st: Step, earlier: list[Step]) -> str | None:
    """#4891: `DSN=*.stepname.ddname` names the dataset of an earlier DD (JCL Reference, DSNAME, backward reference).
    The facts keep the reference as written, so binding it would give the step a dataset of that literal name.
    #10086: one naming a system-named temporary of an earlier step of the job is bound to that temporary (JCL
    Reference: the DD gets the same data set, the system-generated name included); any other is refused."""
    for d in st.dds:
        ref = str(d.get("dsn") or "")
        if not ref.startswith("*."):
            continue
        step, _, dd = ref[2:].upper().rpartition(".")
        owners = [e for e in earlier if e.jcl.upper() == step]  # one step of that name, one DD of that name
        named = [x for e in owners for x in e.dds if str(x.get("dd") or "").upper() == dd]
        if len(owners) == 1 and len(named) == 1 and named[0].get("kind") == "TEMP":
            st.temp_refs[ref] = (owners[0], named[0]["dd"])
            continue
        return f"names the dataset of DD {d.get('dd')} by the backward reference {ref}, which is not resolved"
    return None


def _abend_deletes_flat(d: dict) -> bool:
    """#4891: a flat data set whose DISP codes DELETE for an abend (IBM: the abnormal disposition applies when the step
    abends) is deleted by the step's end in the generated job; the step is wrapped so that end runs."""
    return (
        d.get("disp_abnormal") == "DELETE"
        and bool(d.get("dsn"))
        and not d.get("generation")
        and d.get("kind") != "TEMP"
        and not str(d["dsn"]).startswith("&&")
    )


# #4891: routines a program CALLs to take a checkpoint: the CHKPT macro (HLASM, DFSMS Macro Instructions for Data
# Sets) and PL/I's PLICKPT (PL/I Programming Guide, checkpoint / restart).
CHECKPOINT_CALLS = frozenset({"CHKPT", "PLICKPT"})


class BatchForge:
    """Plans every JCL job: classified, and the application ones as Spring Batch jobs."""

    def __init__(self, skeletons: dict[str, dict], estate: dict, package: str, target: JavaTarget,
                 trace: TraceLog | None = None) -> None:  # fmt: skip
        self.package, self.target, self.trace = package, target, trace
        self.enabled = target.features.batch
        sections = estate.get("sections") or {}
        self.status = status_text(sections.get("job_steps"))
        self.programs: dict[str, str] = {}  # PROGRAM-ID / stem -> skeleton key
        # A main program no JCL step names (CardDemo's CBTRN01C): files of its own, a PROCEDURE DIVISION with no
        # USING and no COMMAREA -- it is still a batch step, run by JCL the estate does not hold.
        self.unscheduled: set[str] = set()
        self.lineage: dict[str, list[dict]] = {}
        self.key_of_file: dict[str, str] = {}  # #4891: a program's file -> skeleton key (a call resolves to a file)
        self.calls_of: dict[
            str, list[tuple[str, str, int | None]]
        ] = {}  # #4891: key -> static CALL (target, resolved, line)
        self.submissions: dict[str, list[dict]] = {}
        for key, sk in skeletons.items():
            prog = sk.get("program") or {}
            for pid in [*prog.get("program_ids", []), key]:
                self.programs.setdefault(str(pid).upper(), key)
            secs = sk.get("sections") or {}
            entries = (secs.get("entry_points") or {}).get("facts", [])
            itf = (secs.get("interface") or {}).get("facts") or {}
            if ((secs.get("file_control") or {}).get("facts") and entries
                    and all(e.get("kind") == "PROCEDURE" and not e.get("params") for e in entries)
                    and not (itf.get("commarea") if isinstance(itf, dict) else None)
                    and not (secs.get("cics_tasks") or {}).get("facts")):  # fmt: skip
                self.unscheduled.add(key)
            if prog.get("file"):
                self.key_of_file[str(prog["file"])] = key
            self.calls_of[key] = [
                (str(c.get("target") or "").upper(), str(c.get("resolves_to") or ""), c.get("line"))
                for c in (secs.get("calls") or {}).get("facts", [])
                if c.get("verb") == "CALL" and c.get("form") != "identifier"
            ]
            self.lineage[key] = (secs.get("dataset_lineage") or {}).get("facts", [])
            self.submissions[key] = [s for s in (secs.get("job_submissions") or {}).get("facts", [])
                                     if s.get("submitter") == prog.get("file")]  # fmt: skip
        # #11323: the DDs routed to the internal reader, by the file and line that code them, with the job they submit
        self.readers: dict[tuple[str, int], dict] = {
            (str(s["submitter"]), int(s["line"])): s
            for s in (sections.get("job_submissions") or {}).get("facts", [])
            if s.get("via") == "intrdr_dd"
        }
        dds: dict[tuple[tuple, int, str | None], list[dict]] = {}
        for d in (sections.get("job_dds") or {}).get("facts", []):
            if reader := self.readers.get((str(d.get("source")), int(d.get("line") or 0))):
                d = {**d, "intrdr": reader}
            dds.setdefault((_unit(d), d["ordinal"], d.get("proc_step")), []).append(d)
        self.file_dds: dict[tuple, list[dict]] = {}  # #4268: every DD of a job, to find a dataset's stated DCB
        for d in (sections.get("job_dds") or {}).get("facts", []):
            self.file_dds.setdefault(_unit(d), []).append(d)
        # #12139: (job, dataset, generation) -> the record length an earlier lowered step read it unchanged with
        self.unchanged: dict[tuple, tuple[int, str]] = {}
        # #4890: the DD rows of the whole estate by dataset name, for a dataset another job of the estate wrote
        self.estate_dds: dict[str, list[dict]] = {}
        for d in (sections.get("job_dds") or {}).get("facts", []):
            if d.get("dsn") and not _symbol_in(d["dsn"]):
                self.estate_dds.setdefault(d["dsn"], []).append(d)
        self.sysin: dict[tuple[tuple, int, str | None, str], list[str]] = {}
        self.sysin_symbolic: set[tuple[tuple, int, str | None]] = set()  # #4890: a deck holding unsubstituted &SYMBOLS
        self.sysin_symbolic_dds: set[tuple] = set()
        self.sysin_overridden: dict[tuple, set[str]] = {}  # #10086: procedure decks a call override may replace
        self.sysin_lines: dict[tuple[tuple, int, str | None], list[tuple[int, str, str | None]]] = {}  # #10086
        self.card_datasets: set[str] = set()  # #10492: data sets an IEBGENER step fills with in-stream cards
        for d in (sections.get("job_sysin") or {}).get("facts", []):
            if d.get("overridden"):
                at = (_unit(d), d["ordinal"], d.get("proc_step"))
                self.sysin_overridden.setdefault(at, set()).add(d.get("dd") or "")
                if d["overridden"] != "UNCARRIED":  # its job_dds row is bound by name: the clash refuses both
                    self.sysin_lines.setdefault(at, []).append((d.get("line") or 0, d.get("dd") or "", None))
                continue
            # #10086: a control deck is left out by job_flow only when it asks for symbol substitution
            if d.get("symbolic") or (d.get("not_kept") and is_control_dd(d.get("dd"))):
                self.sysin_symbolic.add((_unit(d), d["ordinal"], d.get("proc_step")))
                self.sysin_symbolic_dds.add((_unit(d), d["ordinal"], d.get("proc_step"), d.get("dd") or ""))
            # #10086: a DD whose body is not carried is no deck: no utility reads it, and a program is handed None
            if not d.get("not_kept"):
                self.sysin.setdefault((_unit(d), d["ordinal"], d.get("proc_step"), d.get("dd") or ""), []).append(
                    d.get("body") or ""
                )
            self.sysin_lines.setdefault((_unit(d), d["ordinal"], d.get("proc_step")), []).append(
                (d.get("line") or 0, d.get("dd") or "", None if d.get("not_kept") else d.get("body") or "")
            )
        self.gdg_bases = {
            d["dsn"] for d in (sections.get("job_dds") or {}).get("facts", []) if d.get("dsn") and d.get("generation")
        }
        # #8886: a control-statement library's members, {member: text}, for a SYSIN that is a dataset member (`LIB(MEMBER)`).
        # The caller reads them from the estate's own library (CardDemo's app/ctl); none is invented here.
        self.members: dict[str, str] = {str(k).upper(): v for k, v in (estate.get("control_members") or {}).items()}
        # #8886 slice 10: {JOB: IDCAMS deck} the job's catalog holds when its first IDCAMS step starts (an entry an
        # earlier job catalogued, e.g. the KSDS TRANBKP STEP10 DEFINEs); the deck is run before that step, no RC kept
        self.catalog_seeds: dict[str, str] = {str(k).upper(): v for k, v in (estate.get("catalog_seeds") or {}).items()}
        # #4891: the GDG catalog entries the estate's IDCAMS decks define, which the generated resolver rolls off by
        # #10492 / #10086: only a control DD's deck holds control statements; any other in-stream DD is data
        decks = [body for key, bodies in self.sysin.items() if is_control_dd(key[3]) for body in bodies]
        decks += list(self.members.values())
        self.gdg_defines = sorted({entry for deck in decks for entry in _gdg_defines(deck)})
        self.gdg_bases |= {entry[0] for entry in self.gdg_defines}
        # #4890: the RECORDSIZE(avg max) each IDCAMS DEFINE CLUSTER of the estate states, by cluster name
        self.cluster_sizes: dict[str, set[tuple[int, int]]] = {}
        for deck in decks:
            for name, avg, mx in _cluster_sizes(deck):
                self.cluster_sizes.setdefault(name, set()).add((avg, mx))
        # #4890: the program each step runs (a procedure call's inner steps by their procedure step) and each program's
        # FDs, to read a dataset's record length from the FD of the program that opens it
        self.step_programs: dict[tuple[tuple, int, str | None], str] = {}
        for j in (sections.get("job_steps") or {}).get("facts", []):
            for s in j["steps"]:
                for ps in (s.get("expands_to") or []) if s.get("proc") else [s]:
                    if ps.get("program"):
                        at = (_unit(j), s["ordinal"], ps["step"] if s.get("proc") else None)
                        self.step_programs[at] = str(ps["program"]).upper()
        self.fd_facts: dict[str, list[dict]] = {
            key: [
                f
                for f in ((sk.get("sections") or {}).get("file_control") or {}).get("facts") or []
                if f.get("fd_clauses")
            ]
            for key, sk in skeletons.items()
        }
        self.flows = (sections.get("job_dataset_flow") or {}).get("facts", [])
        self.jobs = [self._plan(j, dds) for j in (sections.get("job_steps") or {}).get("facts", [])]
        # #10492, narrowed by #11321: a job of utilities is generated beside an application job, or in an estate that has
        # programs to port (GenApp's IDCAMS job). It is held back only in an estate with neither: its runtime would
        # name a CobolRecords no skeleton gives it (#4268). With programs, the generated batch runtime is the one det's
        # has_batch sees, so every program's port takes the batch adapters (Sysout, CobolAbend): re-proved, #11321.
        if not self.programs and not any(j.kind == "application" for j in self.jobs):
            for j in self.jobs:
                if j.modelled:  # name the reason, so a modelled-utility job reads as held back, not unmodelled
                    j.reason = (f"{j.reason}; every step is a modelled utility, but the estate has no application "
                                "job and no program, so no job is generated")  # fmt: skip
                j.modelled = False
        taken: set[str] = set()
        for j in self.jobs:
            base = java_class_base(j.job or j.file.rsplit("/", 1)[-1].split(".")[0]) + "JobConfig"
            name, n = base, 1
            while name in taken:
                n += 1
                name = f"{base[: -len('JobConfig')]}{n}JobConfig"
            taken.add(name)
            j.cls = name
            for st in j.steps:
                st.lowered_path = f"batch/sort/{name[: -len('JobConfig')]}-{self._const(st.name)}.cbl"
                if st.lowered and j.forged and self.enabled:
                    self._port_sort(name[: -len("JobConfig")], st)
        # A JCL job name is not unique across files (nor is it a Spring bean name): the Spring Batch
        # job carries it, suffixed with its file's stem when another generated job has it too.
        names = [j.job for j in self.applications]
        stems = [(j.job, j.file.rsplit("/", 1)[-1].split(".")[0]) for j in self.applications]
        for j, (job, stem) in zip(self.applications, stems, strict=True):
            j.spring = job if names.count(job) == 1 else f"{job}#{stem}"
            if j.index and stems.count((job, stem)) > 1:  # #10008: two jobs of one file share the name
                j.spring += f"#{j.index}"
        # #11321: files in different directories can share job name and stem (cics-crucible's ten DEFVSAM.jcl): Spring
        # Batch refuses a second job of one name (DuplicateJobException), so a repeat is numbered
        spring_taken: set[str] = set()
        for j in self.applications:
            first, n = j.spring, 1
            while j.spring in spring_taken:
                n += 1
                j.spring = f"{first}#{n}"
            spring_taken.add(j.spring)
        # #10008: what a member of several jobs submits is not one generated job, so it is not wired (a TODO says so)
        self.by_file = {j.file: j for j in self.applications if j.index is None}
        for j in self.applications:
            for st in j.steps:
                if st.program in COPY and not st.refused and self._reader(st, "SYSUT2"):
                    st.refused = self._submit_refusal(j, st)

    @staticmethod
    def _reader(st: Step, dd: str) -> dict | None:
        """The submission fact of the step's DD `dd` when it is routed to the internal reader (#11323)."""
        return next((d["intrdr"] for d in st.dds if d.get("dd") == dd and d.get("intrdr")), None)

    def _submit_refusal(self, j: Job, st: Step) -> str | None:
        """#11323: an IEBGENER copy to the internal reader is modelled when it copies one library member that is a
        generated job, as the last step: IBM (z/OS JES Application Programming, "Internal reader facility") does not say
        when the submitted job runs relative to the steps after the submit."""
        source = [d for d in st.dds if d.get("dd") == "SYSUT1"]
        runs = (self._reader(st, "SYSUT2") or {}).get("runs") or []
        if len(source) != 1 or not str(source[0].get("dsn") or "").endswith(")") or not runs:
            return "submits what is not one member of a library to the internal reader, which is not modelled"
        if st is not j.steps[-1]:
            return "submits a job to the internal reader before the job's last step, whose order IBM does not state"
        if runs[0].get("resolves_to") not in self.by_file:
            return f"submits job {runs[0].get('name')} to the internal reader, and no generated job matches it"
        return None

    @property
    def applications(self) -> list[Job]:
        return [j for j in self.jobs if j.forged] if self.enabled else []

    def _plan(self, j: dict, dds: dict) -> Job:
        steps: list[Step] = []
        unit = _unit(j)
        for s in j["steps"]:
            inner, refused = _called_steps(s) if s.get("proc") else (None, None)
            if refused:  # one step for the whole call, which says why and does not run
                st = Step(s["step"], s["step"], None, s.get("cond"), s.get("if_cond"), s.get("line"), s["ordinal"],
                          None, [], None)  # fmt: skip
                st.refused, st.if_chain = refused, self._if_chain(s, s, False)
                steps.append(st)
                continue
            first = len(steps)
            for ps in inner if inner is not None else [s]:
                jcl = f"{s['step']}.{ps['step']}" if inner is not None else s["step"]
                prog = (ps.get("program") or "").upper() or None
                st = Step(jcl, jcl, prog, ps.get("cond"), ps.get("if_cond"), s.get("line"), s["ordinal"],
                          ps["step"] if inner is not None else None,
                          dds.get((unit, s["ordinal"], ps["step"] if inner is not None else None), []),
                          self.programs.get(prog or ""))  # fmt: skip
                st.parm = _passed_parm(ps.get("parm"))
                st.if_chain = self._if_chain(s, ps, inner is not None)
                if prog in COPY:
                    st.refused = self._iebgener_refusal(unit, s["ordinal"], st)
                elif prog in IDCAMS:
                    st.refused = self._idcams_refusal(unit, s["ordinal"], st)
                elif prog in SORTS:
                    st.refused = self._sort_refusal(unit, s["ordinal"], st)
                elif prog in SDSF:
                    st.refused = self._sdsf_refusal(unit, s["ordinal"], st)
                elif prog in IEB:
                    st.refused = self._ieb_refusal(unit, s["ordinal"], st)
                self._through_runner(st, ps.get("runner_programs") or [], unit, s["ordinal"])
                # after the runner, whose own answer replaces `st.refused`; None: an unqualified override
                decks_at = {(unit, s["ordinal"], st.proc_step), (unit, s["ordinal"], None)}
                if not st.refused and decks_at & self.sysin_symbolic:
                    st.refused = _SYMBOLIC_DECK
                self._hand_decks(st, unit, s["ordinal"])
                for over in sorted(self.sysin_overridden.get((unit, s["ordinal"], st.proc_step), ())):
                    # an estate program is refused the one DD when it opens it (`_dds`), not the step
                    if not st.key or (st.runner and over == "SYSTSIN"):
                        st.refused = (
                            f"its {over} overrides a procedure's in-stream deck with a source that is not carried"
                        )
                self._assume(unit, s["ordinal"], st)
                st.concat_refused = self._concat_refusal(st)
                if inner is None and not (st.refused or st.concat_refused):  # EXEC's PARM: a runner replaces `st.parm`
                    st.symbol_refused = self._symbol_refusal(st, ps.get("parm"))
                st.symbol_refused = st.symbol_refused or _referback_refusal(st, steps)
                steps.append(st)
            if inner is not None and (why := self._call_refusal(s, inner, steps[first:])):
                for st in steps[first:]:
                    st.call_refused = why
        for at, st in enumerate(steps):  # #11321: a later program could need the plan or package freed here
            if st.frees and any(later.runner for later in steps[at + 1 :]):
                st.assumed, st.refused = "", "frees a Db2 plan or package before a later step runs a program"
        for at, st in enumerate(steps):  # #12139: an assumed IEBCOPY writes nothing a later step could read
            if st.program == "IEBCOPY" and st.assumed:
                self._iebcopy_read_later(st, steps[at + 1 :])
        self._dsntiad_run(steps)
        names = [st.jcl for st in steps]
        for st in steps:
            if names.count(st.jcl) > 1:
                st.name = f"{st.jcl}#{st.ordinal}"
        seen: set[str] = set()  # the name keys the step's RC, abend and IF chain: never shared (#10025)
        for at, st in enumerate(steps, 1):
            if st.name in seen:
                st.name = f"{st.name}.{at}"
            seen.add(st.name)
        why = j.get("include_refused")
        if not why and (name := _symbol_in(j.get("cond"))):  # #10065: every step is tested against it
            why = f"the JOB statement's COND= leaves the symbol {name} unsubstituted"
        bias = str(j.get("gdgbias") or "JOB")
        if not why and bias != "JOB" and any(d.get("generation") for st in steps for d in st.dds):
            why = (f"the JOB statement codes GDGBIAS={bias}, and the generated job resolves a relative generation "
                   "number once per job (GDGBIAS=JOB) only")  # fmt: skip
        if not why and (typrun := str(j.get("typrun") or "")) and typrun != "RUN":  # #10065
            why = (f"the JOB statement codes TYPRUN={typrun}, and the generated job always runs its steps "
                   "(SCAN checks the JCL and runs nothing; HOLD and JCLHOLD delay the job)")  # fmt: skip
        cut, ckpt_step = 0, None  # #12139: the step JOB RESTART= starts at; a checkpoint restart's sort step
        if not why and j.get("restart"):
            try:
                cut = self._restart_at(j, unit, steps)
            except JclRestartRefused as refused:
                why = f"the JOB statement codes RESTART={j['restart']}: {refused}"
            else:
                ckpt_step = steps[cut] if j.get("restart_checkid") else None
        if not why and (
            rd := [
                (x.get("step"), x["rd"])
                for s in j["steps"]
                for x in (s, *(s.get("expands_to") or []))
                if x.get("rd") and not (ckpt_step and x is s and s["ordinal"] == ckpt_step.ordinal)
            ]
        ):
            why = (f"EXEC {rd[0][0]} codes RD={rd[0][1]}, and checkpoint / automatic restart is not modelled "
                   "(refused by name)")  # fmt: skip
        if not why and (
            ck := [
                (st.name, d.get("dd"), d.get("chkpt"))
                for st in steps
                for d in st.dds
                if d.get("chkpt") or (str(d.get("dd") or "").upper() == "SYSCKEOV" and st is not ckpt_step)
            ]
        ):  # #4891: z/OS MVS JCL Reference, DD CHKPT / SYSCKEOV: a checkpoint at end of volume
            step, dd, chkpt = ck[0]
            what = f"CHKPT={chkpt}" if chkpt else "a SYSCKEOV checkpoint data set"
            why = (f"step {step} DD {dd} codes {what}, and checkpoint / restart is not modelled "
                   "(refused by name)")  # fmt: skip
        if not why and (pk := self._checkpoint_call(steps)):  # #4891
            step, prog, name, line = pk
            why = (f"step {step} runs {prog}, which calls the checkpoint routine {name} (line {line}), and "
                   "checkpoint / restart is not modelled (refused by name)")  # fmt: skip
        why = (
            why
            or flow_refusal(
                (st.jcl, st.cond, [c[1] for c in st.if_chain] or ([st.if_cond] if st.if_cond else []), len(st.if_chain))
                for st in steps
            )
            or job_cond_refusal(j.get("cond"))
        )
        note = ""
        if why:
            for st in steps:
                st.job_refused = why
        elif j.get("restart"):
            skipped = ", ".join(st.jcl for st in steps[:cut]) or "none"
            steps = steps[cut:]  # IBM, JOB RESTART: the steps before the restart step are not executed
            # and the restart step's own COND is evaluated false (JCL Reference, EXEC COND with JOB RESTART)
            steps[0].cond = None
            note = f"JOB RESTART={j['restart']}: the job starts at {steps[0].jcl}; steps not run: {skipped}."
            if ckpt_step:  # register X92
                note = (f"JOB RESTART=({j['restart']},{j['restart_checkid']}): {steps[0].jcl} runs from its start, "
                        f"ASSUMED equal to resuming from the checkpoint (X92); steps not run: {skipped}.")  # fmt: skip
        # A TSO runner running commands only (DSN FREE / BIND, RACF) is utility work, not an unknown program.
        progs: set[str] = {st.program for st in steps if st.program is not None and not st.commands_only}
        progs |= {f"{st.program} (TSO commands)" for st in steps if st.commands_only}
        build = BUILD_PROGRAMS - _assumed_copies(steps)  # #12139
        if all(st.ieb for st in steps if st.program == "IEBUPDTE"):
            build -= {"IEBUPDTE"}  # #12139: modelled, it loads members of a data library
        if any(st.key for st in steps):
            run = sorted({st.program or "?" for st in steps if st.key})
            kind, reason = "application", f"runs {', '.join(run)}"
        elif progs & RUNNERS:
            open_ = sorted({f"{st.program} ({st.unresolved})" for st in steps if st.program in RUNNERS
                            and not st.commands_only})  # fmt: skip
            kind, reason = "runner", f"runs {', '.join(open_)}"
        elif progs - SDSF and progs <= (build | SDSF | {p for p in progs if p.startswith("&")}):
            kind, reason = "build", f"builds / installs ({', '.join(sorted(progs))})"
        elif progs and not (progs & build):
            kind, reason = "utility", f"data utilities only ({', '.join(sorted(progs))})"
        else:
            kind, reason = "build", f"tooling ({', '.join(sorted(progs)) or 'no program'})"
        # #10492: every step a utility the forge models (no runner but a modelled DSNTIAUL unload, #10497, no TSO
        # commands, no unknown program)
        modelled = kind == "utility" and all(
            (st.program in MODELLED_UTILITIES and not st.runner and not st.commands_only)
            or st.dsntiaul is not None
            or st.dsntep2 is not None
            or st.dsntiad is not None
            or st.txt2pdf is not None
            or st.ftp is not None
            or st.ieb is not None
            or bool(st.assumed)
            for st in steps
        )
        return Job(j["file"], j.get("job") or "", j.get("cond"), kind, reason, steps, index=j.get("job_index"),
                   modelled=modelled, restart_note=note)  # fmt: skip

    def _restart_at(self, j: dict, unit: tuple[str, int | None], steps: list[Step]) -> int:
        """#12139: the index in `steps` the resubmitted job starts at (`jcl_restart.restart_cut`), refusing what the
        generated job cannot do: run a skipped step's temporary data set, or restore a program's checkpoint."""
        calls = Counter(s["step"] for s in j["steps"] if s.get("proc"))
        checkid = j.get("restart_checkid")
        cut = restart_cut(j.get("job") or "", j["restart"], [st.jcl for st in steps], set(calls),
                          {name for name, n in calls.items() if n > 1}, checkid, bool(j.get("syschk")))  # fmt: skip
        skipped = {st.jcl.partition(".")[0] for st in steps[:cut]}
        temps = {d["dsn"] for st in steps[:cut] for d in st.dds if str(d.get("dsn") or "").startswith("&&")}
        for st in steps[cut:]:
            for d in st.dds:
                dsn = str(d.get("dsn") or "")
                if dsn in temps or (dsn.startswith("*.") and dsn.split(".")[1] in skipped):
                    raise JclRestartRefused(f"step {st.jcl} reads {dsn}, a data set of a step the restart does not run")
        if not checkid:
            return cut
        if steps[cut].program not in SORTS or steps[cut].runner:
            raise JclRestartRefused(
                f"checkpoint {checkid} holds the state of {steps[cut].program}, which is not restored: only a sort "
                "step is run again from its start"
            )
        if any(d.get("generation") for d in self.file_dds.get(unit, [])):
            raise JclRestartRefused("a checkpoint restart counts GDG generations from the original run, not modelled")
        return cut

    def _checkpoint_call(self, steps: list[Step]) -> tuple[str, str, str, int | None] | None:
        """#4891: the first step whose program (or a program it CALLs, transitively) CALLs a checkpoint routine by a
        literal name, as (step, program, routine, line). IBM z/OS DFSMS Macro Instructions for Data Sets, CHKPT: the
        macro writes a checkpoint a restart resumes from; the generated job has no checkpoint / restart."""
        for st in steps:
            todo, seen = [st.key] if st.key else [], set()
            while todo:
                key = todo.pop()
                if key in seen:
                    continue
                seen.add(key)
                for target, resolved, line in self.calls_of.get(key, []):
                    if target in CHECKPOINT_CALLS:
                        return st.name, st.program or key, target, line
                    if next_key := self.key_of_file.get(resolved):
                        todo.append(next_key)
        return None

    def _call_refusal(self, call: dict, inner: list[dict], steps: list[Step]) -> str | None:
        """#4891: why the steps of one procedure call are not run. The facts apply no symbolic parameters, so a value
        still holding `&name`, or a dataset name taken from the procedure's own default (the caller may pass another),
        is not what JCL would bind; nor is a DD override the facts cannot carry. A SYSIN member whose text the caller
        supplied is read from that text, so its library's name is not bound."""
        if why := call.get("dd_override_refused"):
            return why
        for ps, st in zip(inner, steps, strict=True):
            dds = st.dds
            if self._sysin_member(st) is not None:
                dds = [d for d in dds if d.get("dd") != "SYSIN"]
            if self._sysin_member(st, "SYMNAMES") is not None:
                dds = [d for d in dds if d.get("dd") != "SYMNAMES"]
            values = [st.program, ps.get("parm"), st.cond]
            # a defaulted `dsn` is the written `&name` (#10065): it is refused below, naming the default
            values += [d.get(k) for d in dds for k in ("dsn", "disp", "disp_normal", "disp_abnormal", "generation", "sysout")
                       if not (k == "dsn" and d.get("proc_default"))]  # fmt: skip
            if found := next((name for v in values if (name := _symbol_in(v))), None):
                return f"leaves the symbol {found} unsubstituted in {st.jcl}"
            if written := next((d["dsn"] for d in dds if d.get("proc_default")), None):
                return (f"binds {written} in {st.jcl} from the default of procedure {call['proc']}, "
                        "which is not checked against what the call passes")  # fmt: skip
        return None

    def _symbol_refusal(self, st: Step, parm: str | None) -> str | None:
        """#10065: why a plain step (no PROC) is not run: its PGM, PARM or a DD's dataset name or DISP holds `&name`. IBM's
        JCL Reference ("Coding symbols in JCL") lets a symbol stand for a value in a statement's parameter field; this
        path substitutes none in PGM (even where a SET gives one), PARM or DISP, and in a DSN only what the job's own SETs
        resolve. A DSNAME `&name` with no value
        assigned is a temporary dataset to IBM ("Data set name for temporary data set"), but this path does not treat it
        as one (nor can it rule out a system symbol), so it is refused too. `&&` and a SYSIN member whose text the
        caller supplied are as in `_call_refusal`. A step refused for its own reason keeps that reason."""
        dds = st.dds
        if self._sysin_member(st) is not None:
            dds = [d for d in dds if d.get("dd") != "SYSIN"]
        if self._sysin_member(st, "SYMNAMES") is not None:
            dds = [d for d in dds if d.get("dd") != "SYMNAMES"]
        values = [("its PGM", st.program), ("its PARM", parm)]
        values += [(f"DD {d.get('dd')}", d.get(k)) for d in dds
                   for k in ("dsn", "disp", "disp_normal", "disp_abnormal", "generation", "sysout")]  # fmt: skip
        for where, value in values:
            if name := _symbol_in(value):
                return f"leaves the symbol {name} unsubstituted in {where}"
        return None

    def _concat_refusal(self, st: Step) -> str | None:
        """#4891: a concatenation is one dataset read in the order coded. The generated runtime's copy and a program's
        own files (`Dd.concatenated`, and what it CALLs) read it so; the IDCAMS model takes ONE Dd per name, so a deck
        that reads a concatenated DD is refused by name rather than run on part of its input."""
        if st.key:
            return None
        seen = Counter(d["dd"] for d in st.dds if d.get("dd"))
        deck = re.split("[^A-Z0-9@#$]+", (st.idcams_deck or "").upper())
        read = sorted(n for n, count in seen.items() if count > 1 and n in deck)
        if not read:
            return None
        return f"reads the concatenation {', '.join(read)}, of which the generated runtime would bind one dataset"

    @staticmethod
    def _overridden(dds: list[dict]) -> list[str]:
        """#4891: the concatenated DD names of a procedure step that its call overrides or adds to. IBM matches the
        override DDs to the procedure's by position, which job_dds does not do, so the order is not known."""
        named: dict[str, list[dict]] = {}
        for d in dds:
            if d.get("dd") and d.get("proc_step"):
                named.setdefault(d["dd"], []).append(d)
        return sorted(
            name
            for name, rows in named.items()
            if len({r.get("source") for r in rows}) > 1
            or [int(r.get("line") or 0) for r in rows] != sorted({int(r.get("line") or 0) for r in rows})
        )

    def _iebgener_refusal(self, unit: tuple, ordinal: int, st: Step) -> str | None:
        """#4268: an IEBGENER / ICEGENER step is a SYSUT1 -> SYSUT2 copy only while its SYSIN is DUMMY or empty
        (`dfsort.iebgener`, proven against GnuCOBOL); a control statement, or a SYSIN dataset the engine cannot read
        here, edits or reformats records, so the step is refused by name rather than copied. A deck written inside a
        PROC definition is carried by `job_sysin` under the procedure step (#4890).
        A DUMMY / NULLFILE SYSUT1 reads end of data at once and SYSUT2 is opened and closed (IBM Support node
        668887): it is left empty, or as it was with DISP=MOD, where the tasklet appends nothing (#10086).
        An in-stream SYSUT1 is `_card_copy_refusal`'s (#10492)."""
        if any(d.get("dd") == "SYSIN" and d.get("dsn") for d in st.dds):
            return "its SYSIN is a dataset of control statements (not read)"
        for body in self._deck(unit, ordinal, st, "SYSIN"):
            try:
                dfsort.iebgener(body)
            except dfsort.Refused as e:
                return str(e)
        if decks := self._deck(unit, ordinal, st, "SYSUT1"):
            return self._card_copy_refusal(unit, ordinal, st, decks)
        have = {d.get("dd") for d in st.dds if d.get("dsn")}
        sysut1 = [d.get("kind") for d in st.dds if d.get("dd") == "SYSUT1"]
        if any(d.get("dd") == "SYSUT2" for d in st.dds) and "SYSUT1" not in have and sysut1 != ["DUMMY"]:
            return "its SYSUT1 is not a dataset (absent, in-stream or system-named), so SYSUT2 would be left as it was"
        return None

    def _card_copy_refusal(self, unit: tuple, ordinal: int, st: Step, decks: list[str]) -> str | None:
        """#10492: IEBGENER of an in-stream SYSUT1. A `DD *` / `DD DATA` data set is 80-byte card images (z/OS MVS JCL
        Reference, DD * parameter) and IEBGENER with no control statement copies records as they are (z/OS DFSMSdfp
        Utilities, IEBGENER), so a new or extended fixed SYSUT2 holds each card padded to 80 bytes, with no line
        ending. Modelled for one deck into one cataloged-name data set; anything else is refused by name. Sets
        `st.instream` and records SYSUT2 for the IDCAMS tasklet to read as fixed records (`self.card_datasets`)."""
        if len(decks) != 1 or any(d.get("dd") == "SYSUT1" for d in st.dds):
            return "its SYSUT1 concatenates in-stream data with another data set, which is not modelled"
        cards = decks[0].split("\n")[:-1]
        if any(len(c) > 80 or not (c.isascii() and c.isprintable()) for c in cards):
            return "its in-stream SYSUT1 holds a card past column 80, or a tab or non-ASCII character"
        if "A\n ".encode(self.target.data.record_charset) != b"A\n ":
            return (
                "its in-stream SYSUT1 would need translating to the records' non-ASCII charset, which is not modelled"
            )
        out = [d for d in st.dds if d.get("dd") == "SYSUT2"]
        dsn = (out[0].get("dsn") or "") if len(out) == 1 else ""
        if not dsn or out[0].get("kind") or out[0].get("generation") or "(" in dsn or dsn.startswith("&") or "*" in dsn:
            return "copies in-stream data, and its SYSUT2 is not one plain named data set"
        if (out[0].get("disp") or "NEW").upper() not in ("NEW", "MOD"):
            return "copies in-stream data over an existing SYSUT2 (DISP is not NEW or MOD), whose DCB is not known"
        if out[0].get("lrecl") not in (None, 80) or (out[0].get("recfm") or "FB").upper() not in ("F", "FB"):
            return "copies 80-byte cards into a SYSUT2 that is not RECFM=F / FB with LRECL=80"
        if self.cluster_sizes.get(dsn):
            return "copies in-stream data into a VSAM cluster, which is not modelled"
        line = next((n for n, dd, _ in self.sysin_lines.get((unit, ordinal, st.proc_step), []) if dd == "SYSUT1"), 0)
        deck = "\n".join(c.ljust(80) for c in cards)
        st.instream = [(line, "SYSUT1", deck)]
        if len(deck.encode()) > 20000:
            return "its in-stream SYSUT1 is too long for a Java string constant"
        self.card_datasets.add(dsn)
        return None

    def _sdsf_refusal(self, unit: tuple, ordinal: int, st: Step) -> str | None:
        """#10493: an SDSF step is modelled only while every command of its one in-stream ISFIN asks a CICS region to
        open, close, enable or disable a file: that changes who may use the file and none of its records, and the
        migrated job has no region to ask (register X79, assumed). Every other command, panel or output dataset is
        refused by name."""
        if st.parm:
            return f"codes PARM={st.parm}, which is not modelled"
        for d in st.dds:
            if d.get("dd") != "STEPLIB" and d.get("dsn"):
                return f"binds the dataset {d['dsn']} to {d.get('dd')}, which is not modelled"
        decks = self._deck(unit, ordinal, st, "ISFIN")
        if len(decks) != 1:
            return f"has {len(decks)} in-stream ISFIN decks, not one, so its commands are not known"
        commands = [line.strip() for line in decks[0].split("\n") if line.strip()]
        if other := next((c for c in commands if not _SDSF_FILE_STATE.fullmatch(c)), None):
            return f"issues `{other}`, which is not a CEMT SET FILE open / close / enable / disable"
        if not commands:
            return "has an empty ISFIN"
        st.operator_commands = commands
        return None

    def _idcams_refusal(self, unit: tuple, ordinal: int, st: Step) -> str | None:
        """#4268: an IDCAMS step is a record copy only while its SYSIN is one `REPRO INFILE(dd) OUTFILE(dd)`
        (`idcams.parse`, proven against GnuCOBOL); every other command or parameter, a SYSIN dataset, or a REPRO whose
        DDs are not datasets of the step is refused by name. The two DDs are kept on the step. A DUMMY / NULLFILE
        OUTFILE runs on the model instead (the records are discarded); a DUMMY INFILE or a SYSOUT DD is refused."""
        decks = self._deck(unit, ordinal, st, "SYSIN")
        member = self._sysin_member(st)
        if member is not None:
            decks = [member]
        elif any(d.get("dd") == "SYSIN" and d.get("dsn") for d in st.dds):
            return "its SYSIN is a dataset of control statements (not read)"
        if len(decks) != 1:
            return "has no single in-stream SYSIN of IDCAMS commands"
        try:
            repro = idcams.parse(decks[0])
        except dfsort.Refused as e:
            # #8886: not one REPRO copy: the catalog-and-datasets model (idcams_model, Java twin cobolrt/job/Idcams)
            # runs a deck of any commands it covers; a deck it cannot parse stays refused by name.
            try:
                idcams_model.parse_check(decks[0])
            except dfsort.Refused as m:
                return f"uses {e}, which the IDCAMS model refuses ({m})"
            st.idcams_deck = decks[0]
            return None
        have = {d.get("dd") for d in st.dds if d.get("dsn")}
        kinds = {d.get("dd"): d.get("kind") for d in st.dds if d.get("kind") in ("DUMMY", "SYSOUT")}
        for dd in (repro.infile, repro.outfile):
            if kinds.get(dd) == "SYSOUT":
                return f"names the SYSOUT DD {dd} in its REPRO (a spool file's record format and length come from JES, which is not modelled)"
        if kinds.get(repro.infile) == "DUMMY":
            return f"reads the DUMMY DD {repro.infile} in its REPRO: zero records, whose condition code is not modelled"
        if kinds.get(repro.outfile) == "DUMMY" and repro.infile in have:
            try:
                idcams_model.parse_check(decks[0])
            except dfsort.Refused as m:
                return f"writes the DUMMY DD {repro.outfile}, and the IDCAMS model refuses its deck ({m})"
            st.idcams_deck = decks[0]  # the model discards the records; the plain copy has no output path
            return None
        for dd in (repro.infile, repro.outfile):
            if dd not in have:
                return f"names the DD {dd} in its REPRO, which is not a dataset of the step"
        st.copy_dds = (repro.infile, repro.outfile)
        return None

    def _systsin_member_runs(self, runs: list[dict]) -> tuple[list[dict], str | None]:
        """#10527: a SYSTSIN that is a library member the IR could not read (`source: member`, no program, no via) is
        read from the supplied `control_members` (bare member name, or `LIB(MEMBER)`), the same rows `systsin_programs`
        gives an in-stream deck. A member with no supplied text stays the IR's finding. Returns the rows and the
        member's text (None when none was read)."""
        out: list[dict] = []
        text_read: str | None = None
        for r in runs:
            member = str(r.get("member") or "").upper()
            text = self._member_text(member) if member and not r.get("program") and not r.get("via") else None
            if text is None:
                out.append(r)
                continue
            text_read = text
            rows = systsin_programs(text)
            if not rows:  # FREE / BIND commands: it runs no program
                out.append({**r, "via": "TSO commands"})
            out += [{**x, "source": "member", "member": member} for x in rows]
        return out, text_read

    def _member_text(self, member: str) -> str | None:
        """The supplied control-member text for `member`: a bare key, else the one `LIB(MEMBER)` key naming it."""
        if member in self.members:
            return self.members[member]
        hits = [t for k, t in self.members.items() if k.endswith(f"({member})")]
        return hits[0] if len(hits) == 1 else None

    def _tso_refusal(self, unit: tuple, ordinal: int, st: Step, member_text: str | None = None) -> str | None:
        """#4890: an IKJEFT01 step runs `RUN PROGRAM(x)` with the PARMS the command carries, not the EXEC PARM (that is
        the TSO command line). One DSN / RUN / END deck (`tso.parse`) gives the program its PARMS; any other
        subcommand or RUN keyword, or a second RUN, is refused by name. SSID, PLAN and LIB are not compared (no Db2)."""
        decks = self._deck(unit, ordinal, st, "SYSTSIN") or ([member_text] if member_text is not None else [])
        if len(decks) != 1:
            return None  # a SYSTSIN dataset or none: the runner's rows already say what is known
        try:
            run = tso.parse(decks[0], frees_ok=st.program == "DSNTIAD")
        except dfsort.Refused as e:
            return f"uses {e}, which the IKJEFT01 model refuses"
        if run.program != st.program:
            return f"runs {run.program} in its SYSTSIN, not {st.program}"
        st.parm, st.frees = run.parms, run.frees
        return None

    def _dsntiaul_deck(self, unit: tuple, ordinal: int, st: Step, member_text: str | None) -> str | None:
        """#10497: the SYSIN of a DSNTIAUL step the model runs (`det/dsntiaul.py`), else None and the step stays a Db2
        SQL utility step: not an estate program, one readable SYSTSIN giving PARMS('SQL'), one in-stream SYSIN of
        SELECTs, SYSPUNCH DUMMY, and one SYSRECnn DD (a data set not extended by DISP=MOD, or DUMMY) per SELECT."""
        systsin = self._deck(unit, ordinal, st, "SYSTSIN") or ([member_text] if member_text is not None else [])
        if st.program != "DSNTIAUL" or st.key or st.refused or len(systsin) != 1:
            return None
        decks = self._deck(unit, ordinal, st, "SYSIN")
        if (unit, ordinal, st.proc_step) in self.sysin_symbolic or len(decks) != 1:
            return None
        if any(d.get("dd") == "SYSIN" and d.get("dsn") for d in st.dds):
            return None
        records = [d for d in st.dds if str(d.get("dd") or "").startswith("SYSREC") and d.get("kind") != "DUMMY"]
        if any(not d.get("dsn") or d.get("status") == "MOD" for d in records):
            return None
        try:
            dsntiaul.check(st.parm, decks[0], {d["dd"]: d.get("kind") == "DUMMY" for d in st.dds if d.get("dd")})
        except dfsort.Refused:
            return None
        return decks[0]

    def _dsntep2_deck(self, unit: tuple, ordinal: int, st: Step, member_text: str | None) -> str | None:
        """#11321: the SYSIN of a DSNTEP2 step the model runs (`det/dsntep2.py`, register Q11, ASSUMED), else None and
        the step stays a Db2 SQL utility step: not an estate program, one readable SYSTSIN, one in-stream SYSIN of
        SELECT / SET CURRENT SQLID statements, and a SYSPRINT that is SYSOUT or DUMMY."""
        systsin = self._deck(unit, ordinal, st, "SYSTSIN") or ([member_text] if member_text is not None else [])
        if st.program != "DSNTEP2" or st.key or st.refused or len(systsin) != 1:
            return None
        decks = self._deck(unit, ordinal, st, "SYSIN")
        if (unit, ordinal, st.proc_step) in self.sysin_symbolic or len(decks) != 1:
            return None
        if any(d.get("dd") == "SYSIN" and d.get("dsn") for d in st.dds):
            return None
        try:
            dsntep2.check(st.parm, decks[0], {d["dd"]: str(d.get("kind") or "") for d in st.dds if d.get("dd")})
        except dfsort.Refused:
            return None
        return decks[0]

    def _dsntiad_assume(self, unit: tuple, ordinal: int, st: Step) -> None:
        """#11321 (register Q12, ASSUMED): a `RUN PROGRAM(DSNTIAD)` step with no PARMS and one in-stream SYSIN of
        non-SELECT statements (`det/dsntiad.py`) is not run: no Db2 storage objects here, so it ends RC 0 and logs it."""
        if st.program != "DSNTIAD" or st.key or st.refused or st.symbol_refused:
            return
        decks = self._deck(unit, ordinal, st, "SYSIN")
        if (unit, ordinal, st.proc_step) in self.sysin_symbolic or len(decks) != 1:
            return
        if any(d.get("dd") == _SYSIN and d.get("dsn") for d in st.dds):
            return
        try:
            dsntiad.check(st.parm, decks[0])
        except dfsort.Refused:
            return
        st.assumed, st.dsntiad = _DSNTIAD_NOTE, decks[0]
        if st.frees:
            st.assumed += f"; {', '.join(st.frees)} not run: no Db2 catalog here"

    @staticmethod
    def _dsntiad_run(steps: list[Step]) -> None:
        """#11322: a job's DSNTIAD steps run their SQL when the model covers every one of them (`dsntiad.runnable`);
        else none does and each stays the stub of `_dsntiad_assume`: a job never runs half of its decks."""
        mine = [st for st in steps if st.program == "DSNTIAD" and not st.key]
        try:
            whole = all(st.dsntiad and dsntiad.runnable(st.dsntiad) and st.assumed and not st.frees for st in mine)
        except dfsort.Refused:
            whole = False
        for st in mine:
            st.assumed, st.dsntiad = ("", st.dsntiad) if whole else (st.assumed, None)

    def _ims_refusal(self, st: Step) -> str | None:
        """#4890: a DFSRRC00 step's PARM is the IMS region (`det/ims_region.py`), not the program's parameter: the program
        runs with no PARM; a region type, option or program the model does not read is refused by name."""
        try:
            reg = ims_region.parse(st.parm)
        except dfsort.Refused as e:
            return f"uses {e}, which the DFSRRC00 model refuses"
        if reg.program != st.program:
            return f"runs {reg.program} in its PARM, not {st.program}"
        st.parm = None
        return None

    def _assume(self, unit: tuple, ordinal: int, st: Step) -> None:
        """#11320 (register X87, ASSUMED): set `st.assumed` for a DFSURGU0 `ULU` unload; clears the refusal the DL/I region model gave the unload. Any other shape keeps its refusal."""
        if st.program == "IEBCOPY" and not st.key:
            self._iebcopy_step(unit, ordinal, st)
            return
        if st.program in RUNNERS:
            self._txt2pdf_step(unit, ordinal, st)
            return
        if st.program in FTP and not st.key:
            self._ftp_step(unit, ordinal, st)
            return
        if st.key or st.program not in _ASSUMED_NOTE or st.symbol_refused:
            return
        if st.runner != "DFSRRC00" or not _IMS_UNLOAD_PARM.fullmatch(st.parm or ""):
            return
        st.refused = None
        st.parm = None
        st.assumed = _ASSUMED_NOTE[st.program]

    def _iebcopy_step(self, unit: tuple, ordinal: int, st: Step) -> None:
        """#12139 (register X93, ASSUMED): an IEBCOPY step `det.iebutil.library_copies` reads, with no PARM and each of
        its DDs one data set, copies the members (`IebUtil.copy`) when the input library is among the job's datasets and
        otherwise writes nothing and logs it. Any other step is left unmodelled."""
        from gitgalaxy.tools.cobol_to_java.det import iebutil

        decks = self._deck(unit, ordinal, st, _SYSIN)
        if st.symbol_refused or st.parm or len(decks) != 1 or not all(d.get("dd") for d in st.dds):
            return
        try:
            copies = iebutil.library_copies(decks[0])
        except iebutil.Refused:
            return
        by_dd = {str(d["dd"]): str(d.get("dsn") or "") for d in st.dds}
        for out, into, _, _ in copies:
            dsns = by_dd.get(out, ""), by_dd.get(into, "")
            if not all(d and not d.endswith(")") for d in dsns) or dsns[0] == dsns[1]:
                return
        outputs = list(dict.fromkeys(by_dd[out] for out, _, _, _ in copies))
        st.assumed = _IEBCOPY_NOTE.format(out=", ".join(outputs))
        st.copies_to = outputs
        names = ["java.util.List.of(" + ", ".join(_jstr(n) for n in x) + ")" for c in copies for x in c[2:]]
        made = ", ".join(
            f"new {self.package}.cobolrt.job.IebUtil.Copy({_jstr(c[0])}, {_jstr(c[1])}, {names[2 * i]}, {names[2 * i + 1]})"
            for i, c in enumerate(copies)
        )
        st.ieb = f"java.util.List.of({made}), {_jstr(st.assumed)}"

    def _iebcopy_read_later(self, st: Step, later: list[Step]) -> None:
        """Withdraw the assumption when a later step of the job names a library the copy would have written."""
        step = st.jcl.partition(".")[0]
        for other in later:
            for d in other.dds:
                dsn = str(d.get("dsn") or "")
                referback = dsn.startswith("*.") and step in dsn.split(".")
                if referback or dsn.partition("(")[0] in st.copies_to:
                    st.assumed, st.ieb = "", None
                    st.refused = f"copies a library that step {other.jcl} then reads ({dsn}), which is not modelled"
                    return

    def _ftp_step(self, unit: tuple, ordinal: int, st: Step) -> None:
        """#10493 (register X89): a batch FTP step with no PARM whose in-stream SYSIN is the host, the user and password (on
        one line or two) and then only the subcommands `FtpSend` runs. The user and the password are never kept: the
        generated step asks its configuration for them. Any other deck, one that receives a file included, stays a hole."""
        decks = self._deck(unit, ordinal, st, "SYSIN")
        if st.symbol_refused or st.parm or len(decks) != 1:
            return
        lines = [ln.strip() for ln in decks[0].splitlines() if ln.strip()]
        first = 2 if len(lines) > 1 and len(lines[1].split()) == 2 else 3
        commands = [_FTP_COMMAND.fullmatch(ln) for ln in lines[first:]]
        if not commands or not all(commands) or not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", lines[0]):
            return
        lengths: set[int] = set()
        for dsn in {m.group(1).upper() for m in commands if m and m.group(1)}:
            rows = self.estate_dds.get(dsn, [])
            if any(d.get("recfm") and not str(d["recfm"]).upper().startswith("F") for d in rows):
                return  # only fixed-length records are split
            lengths |= {int(d["lrecl"]) for d in rows if d.get("lrecl")}
        st.ftp = (lines[0], "\n".join(lines[first:]), lengths.pop() if len(lengths) == 1 else 0)

    def _txt2pdf_step(self, unit: tuple, ordinal: int, st: Step) -> None:
        """#11320 (register X88): a TSO step whose whole in-stream SYSTSIN is that one command and whose input DD names one
        data set of fixed-length records runs our own PDF writer. Without the DD the step stays a named hole; an input
        whose record length no job states is refused by name (the data set alone does not say where a record ends)."""
        decks = self._deck(unit, ordinal, st, "SYSTSIN")
        if st.symbol_refused or len(decks) != 1 or not (m := _TXT2PDF_DECK.fullmatch(decks[0])):
            return
        dd = m.group(2).upper()
        rows = [d for d in st.dds if str(d.get("dd") or "").upper() == dd]
        if not rows:
            return
        st.runner, st.via, st.program, st.unresolved = st.program, "TSO EXEC", "TXT2PDF", ""
        st.parm = None
        if len(rows) > 1 or not rows[0].get("dsn"):
            st.refused = f"reads {dd}, which is not one data set"
            return
        length = self._sort_reclen(unit, st, [dd], rebuilt=True)
        if isinstance(length, str):
            st.refused = f"reads {dd}, whose record length is not known: {length}"
            return
        st.txt2pdf = (f"{m.group(1)} {m.group(3)}", length[0])

    def _sysin_member(self, st: Step, dd: str = "SYSIN") -> str | None:
        """#8886: the text of a SYSIN that is a member of a control-statement library the caller supplied
        (`estate["control_members"]`), matched on `LIB(MEMBER)` when the estate keyed it so, else on the member name; None when it is not one, or no text
        was supplied for that member (the step then stays refused by name). /* ... */ comment lines are IDCAMS comments."""
        for d in st.dds:
            dsn = (d.get("dsn") or "") if d.get("dd") == dd else ""
            m = re.fullmatch(r"\A([^()]*)\(([A-Za-z0-9@#$]{1,8})\)", dsn)
            if not m:
                continue
            # A key spelled `LIBRARY(MEMBER)` (the library text exactly as the step names it, e.g. `&CNTLLIB`) matches only
            # that library; a bare member key matches any library (the caller states there is one). #8886
            text = self.members.get(f"{m.group(1)}({m.group(2)})".upper(), self.members.get(m.group(2).upper()))
            if text is not None:
                if dd == "SYSIN" and st.program not in DFSORT:  # IDCAMS comments; a DFSORT control member has none
                    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
                return "\n".join(ln for ln in text.splitlines() if ln.strip())
        return None

    def _deck(self, unit: tuple, ordinal: int, st: Step, dd: str) -> list[str]:
        """The in-stream bodies of the step's `dd` (job_sysin), the procedure step's else the job step's."""
        return self.sysin.get((unit, ordinal, st.proc_step, dd)) or self.sysin.get((unit, ordinal, None, dd)) or []

    def _ieb_refusal(self, unit: tuple, ordinal: int, st: Step) -> str | None:
        """#12139 (register X97, ASSUMED): why an IEBUPDTE / IEBPTPCH / IEBCOMPR step is not run (None: it is, `st.ieb`
        holds its call). `det.iebutil` reads the control statements and names what it does not."""
        from gitgalaxy.tools.cobol_to_java.det import iebutil

        decks = self._deck(unit, ordinal, st, _SYSIN)
        by_dd = {str(d.get("dd")): d for d in st.dds}
        parm = str(st.parm or "").upper()
        if st.symbol_refused or len(decks) > 1 or parm != ("NEW" if st.program == "IEBUPDTE" else ""):
            return "has a PARM, SYSIN or symbol the model does not read"
        inputs = {"IEBUPDTE": (), "IEBPTPCH": ("SYSUT1",), "IEBCOMPR": ("SYSUT1", "SYSUT2")}[str(st.program)]
        named = inputs or ("SYSUT2",)
        dsns = [str((by_dd.get(n) or {}).get("dsn") or "") for n in named]
        if any(not d or d.endswith(")") for d in dsns):
            return f"needs {' and '.join(named)} to name a data set with no member"
        deck = decks[0] if decks else ""
        try:
            if st.program == "IEBUPDTE":
                out = by_dd.get(named[0]) or {}  # SYSUT2
                if "SYSUT1" in by_dd or str(out.get("recfm") or "FB").upper() not in ("F", "FB"):
                    return "updates an old master, or writes a SYSUT2 that is not RECFM=F / FB"
                if out.get("lrecl") not in (None, 80):
                    return "writes a SYSUT2 whose LRECL is not 80"
                members = iebutil.updte_members(deck)
                self.card_datasets |= {f"{dsns[0]}({name})" for name, _ in members}
                pairs = ", ".join(f"java.util.Map.entry({_jstr(n)}, {_jstr(c, True)})" for n, c in members)
                st.ieb = f"java.util.List.of({pairs})"
            elif st.program == "IEBPTPCH":
                sysut2 = "SYSUT2"
                if (by_dd.get(sysut2) or {}).get("kind") != "SYSOUT":
                    return "writes a SYSUT2 that is not SYSOUT"
                names, length = iebutil.punch_print(deck)
                st.ieb = f"java.util.List.of({', '.join(_jstr(n) for n in names)}), {length}"
            else:
                iebutil.compare_sequential(deck)
                rows = [r for dsn in dsns for r in self.estate_dds.get(dsn, [])]
                lengths = {int(r["lrecl"]) for r in rows if r.get("lrecl")}
                if len(lengths) != 1 or any(str(r.get("recfm") or "F").upper()[:1] != "F" for r in rows):
                    return "compares data sets for which the jobs state no one fixed LRECL"
                st.ieb = str(lengths.pop())
        except iebutil.Refused as why:
            return f"uses {why}, which is not modelled"
        return None

    def _sort_refusal(self, unit: tuple, ordinal: int, st: Step) -> str | None:
        """#4268: why a SORT step is not lowered (None: it is, `st.lowered` holds the COBOL SORT / MERGE program). The
        control statements (SYSIN with the SYMNAMES it names) go through `dfsort.parse`: what the model does not cover
        is named as it names it. A covered step needs its records' length, read from the DCB the job states
        (`_sort_reclen`), and is lowered by `dfsort.cobol_program` onto the SORTIN / SORTINnn and SORTOUT DDs. The
        lowered program is run through its det translation (`_port_sort`) once the job's class is named."""
        if st.program == "ICETOOL":
            return self._icetool_refusal(unit, ordinal, st)
        if st.program not in DFSORT:
            return f"is {st.program}, not DFSORT control statements the model reads"
        for dd in ("SORTCNTL", "DFSPARM"):
            if self._deck(unit, ordinal, st, dd) or any(d.get("dd") == dd and d.get("kind") != "DUMMY" for d in st.dds):
                # #10527: a dataset that is a supplied library member is looked up like SYSIN's (#8009); it is not lowered:
                # the merge with SYSIN (DFSPARM / SORTCNTL override) is not modelled, so the refusal says what was found
                if not self._deck(unit, ordinal, st, dd) and any(d.get("dd") == dd and d.get("dsn") for d in st.dds):
                    if self._sysin_member(st, dd) is not None:
                        return f"has a {dd} member (read; its merge with the SYSIN is not modelled)"
                    return f"has a {dd} in a dataset (not read: no member text supplied)"
                return f"has a {dd} (control statements merged with its SYSIN, not read)"
        decks: list[str] = []
        for dd in ("SYSIN", "SYMNAMES"):
            # a dataset DD is read only as a member of a library the caller supplied (#8009; the text the step names, as
            # IDCAMS / IEBGENER SYSIN is, #8886); any other dataset is not in the repository
            if any(d.get("dd") == dd and d.get("dsn") for d in st.dds):
                member = self._sysin_member(st, dd)
                if member is None:
                    return "has its control statements in a dataset (not read)"
                decks.append(member)
            else:
                decks.append("\n".join(self._deck(unit, ordinal, st, dd)))
        stated = {d["dd"]: int(d["lrecl"]) for d in st.dds
                  if d.get("dsn") and d.get("lrecl") and str(d.get("recfm") or "").upper().startswith("F")}  # fmt: skip
        if stop := dfsort.outfil_stop(decks[0], decks[1], stated):  # #12139: IBM ends the step before it reads a record
            st.ice043a = stop
            return None
        try:
            ctl = dfsort.parse(*decks)
        except dfsort.Refused as e:
            return f"uses {e}, which the DFSORT model refuses"
        if ctl.join:
            return self._join_refusal(unit, st, ctl, ctl.join)
        merge = ctl.verb == "MERGE"
        n_in = sum(1 for d in st.dds if d.get("dd") == "SORTIN")
        # SORTIN followed by unnamed DDs is a concatenation (unless the job names a SORTIN2 itself): input k is `SORTIN<k>`
        st.concat = n_in if (not merge and n_in > 1 and not any(d.get("dd") == "SORTIN2" for d in st.dds)) else 0
        names = (
            sorted({d["dd"] for d in st.dds if re.fullmatch(r"SORTIN[0-9]{2}", d.get("dd") or "")})
            if merge
            else ["SORTIN"] + [f"SORTIN{k}" for k in range(2, st.concat + 1)]
        )
        if not names or not all(self._input_dsn(st, n) for n in names):
            return f"is a DFSORT {ctl.verb} the model lowers, but {'/'.join(names) or 'SORTINnn'} is not a dataset"
        if merge and (again := [n for n in names if sum(d.get("dd") == n for d in st.dds) > 1]):
            return f"is a DFSORT MERGE the model lowers, but {'/'.join(again)} is a concatenation (not modelled)"
        if not any(d.get("dd") == "SORTOUT" and d.get("dsn") for d in st.dds):
            return f"is a DFSORT {ctl.verb} the model lowers, but SORTOUT is not a dataset"
        reclen = self._sort_reclen(unit, st, ["SORTIN"] if st.concat or names == ["SORTIN"] else names, ctl.rebuilt)
        if isinstance(reclen, str):
            return f"is a DFSORT {ctl.verb} the model lowers, but {reclen}"
        built, lrecl = ctl.built_len(reclen[0]), next((n for dd, n in stated.items() if dd == "SORTOUT"), None)
        cut = lrecl if ctl.rebuilt and lrecl is not None and lrecl < built else None
        try:
            st.lowered = dfsort.cobol_program(ctl, reclen[0], names, "SORTOUT", lrecl=cut)
        except dfsort.Refused as e:
            return f"is a DFSORT {ctl.verb} the model reads, but lowering refuses {e}"
        st.lowered_note = f"{reclen[0]}-byte fixed records, LRECL from {reclen[1]}"
        if cut:
            st.lowered_note += f"; SORTOUT's LRECL={cut} cuts the {built}-byte records (ASSUMED, register X96)"
        st.ice043a = self._short_outrec(st, ctl, reclen[0])
        self._note_unchanged(unit, st, names, ctl, reclen)
        return None

    def _join_refusal(self, unit: tuple, st: Step, ctl: dfsort.Control, join: dfsort.Join) -> str | None:
        """#12139: why a JOINKEYS step is not lowered (None: `st.lowered` holds `dfsort.join_program`). Its two input DDs
        and every OUTFIL DD are one dataset each; an output that states fixed records states the REFORMAT length."""
        for name in (*join.inputs, *(dd for dd, _ in join.outputs)):
            rows = [d for d in st.dds if d.get("dd") == name]
            if len(rows) != 1 or not rows[0].get("dsn"):
                return f"is a DFSORT JOINKEYS the model lowers, but {name} is not one dataset"
            fixed = str(rows[0].get("recfm") or "").upper().startswith("F") and rows[0].get("lrecl")
            if name not in join.inputs and fixed and int(rows[0]["lrecl"]) != join.length:
                return (
                    f"is a DFSORT JOINKEYS the model lowers, but {name} states LRECL={rows[0]['lrecl']} and REFORMAT "
                    f"builds {join.length} bytes (not padded or cut)"
                )
        found: list[tuple[int, str]] = []
        for name in join.inputs:
            reclen = self._sort_reclen(unit, st, [name], True, join.outputs[0][0])
            if isinstance(reclen, str):
                return f"is a DFSORT JOINKEYS the model lowers, but {name}: {reclen}"
            found.append(reclen)
        try:
            st.lowered = dfsort.join_program(ctl, (found[0][0], found[1][0]))
        except dfsort.Refused as e:
            return f"is a DFSORT JOINKEYS the model reads, but lowering refuses {e}"
        st.lowered_note = "; ".join(f"{n}: {size}-byte fixed records, LRECL from {where}"
                                    for n, (size, where) in zip(join.inputs, found, strict=True))  # fmt: skip
        return None

    def _icetool_refusal(self, unit: tuple, ordinal: int, st: Step) -> str | None:
        """#12139: why an ICETOOL step is not lowered. One `COPY FROM TO [USING]` in an in-stream TOOLIN is the DFSORT
        copy it names (`dfsort.parse_icetool`), lowered onto those two DDs; every other operator stays refused."""
        toolin = self._deck(unit, ordinal, st, "TOOLIN")
        if any(d.get("dd") == "TOOLIN" and d.get("dsn") for d in st.dds):
            return "has its ICETOOL statements in a dataset (not read)"
        if not toolin:
            return "is ICETOOL, not DFSORT control statements"
        if dfsort.is_icetool_report("\n".join(toolin)):
            return self._icetool_report_refusal(unit, st, "\n".join(toolin))
        cntl = {k[3]: "\n".join(self._deck(unit, ordinal, st, k[3])) for k in self.sysin
                if k[:2] == (unit, ordinal) and str(k[3]).endswith("CNTL")}  # fmt: skip
        try:
            ctl, source, target = dfsort.parse_icetool("\n".join(toolin), cntl)
        except dfsort.Refused as e:
            return f"uses {e}, which the DFSORT model refuses"
        for name in (source, target):
            rows = [d for d in st.dds if d.get("dd") == name]
            if len(rows) != 1 or not rows[0].get("dsn"):
                return f"is an ICETOOL COPY the model lowers, but {name} is not one dataset"
        reclen = self._sort_reclen(unit, st, [source], ctl.rebuilt, target)
        if isinstance(reclen, str):
            return f"is an ICETOOL COPY the model lowers, but {reclen}"
        try:
            st.lowered = dfsort.cobol_program(ctl, reclen[0], [source], target)
        except dfsort.Refused as e:
            return f"is an ICETOOL COPY the model reads, but lowering refuses {e}"
        st.lowered_note = f"{reclen[0]}-byte fixed records, LRECL from {reclen[1]}"
        self._note_unchanged(unit, st, [source], ctl, reclen)
        return None

    def _icetool_report_refusal(self, unit: tuple, st: Step, toolin: str) -> str | None:
        """#12139: COUNT / SELECT / OCCUR / STATS over one input, lowered to one program (register X98). The input and
        each SELECT's TO are one dataset each; an OCCUR's LIST may also be SYSOUT."""
        try:
            ops, source = dfsort.parse_icetool_report(toolin)
        except dfsort.Refused as e:
            return f"uses {e}, which the DFSORT model refuses"
        for name, spool in [(source, False)] + [(o.to, o.verb == "OCCUR") for o in ops if o.to]:
            rows = [d for d in st.dds if d.get("dd") == name]
            if len(rows) != 1 or not (rows[0].get("dsn") or (spool and rows[0].get("sysout"))):
                return f"is an ICETOOL report step the model lowers, but {name} is not one dataset"
        target = next((o.to for o in ops if o.verb == "SELECT"), "")
        reclen = self._sort_reclen(unit, st, [source], False, target)
        if isinstance(reclen, str):
            return f"is an ICETOOL report step the model lowers, but {reclen}"
        try:
            st.lowered = dfsort.icetool_report_program(ops, reclen[0], source)
        except dfsort.Refused as e:
            return f"is an ICETOOL report step the model reads, but lowering refuses {e}"
        st.lowered_note = f"{reclen[0]}-byte fixed records, LRECL from {reclen[1]}"
        self._note_unchanged(unit, st, [source], dfsort.parse(" SORT FIELDS=COPY\n"), reclen)
        return None

    def _note_unchanged(
        self, unit: tuple, st: Step, inputs: list[str], ctl: dfsort.Control, reclen: tuple[int, str]
    ) -> None:
        """#12139 (register X91, ASSUMED): a lowered step that copies or sorts its input without rebuilding it states
        that input's record length for a later step of the same job that no DCB or FD states one for."""
        if not ctl.rebuilt:
            for d in st.dds:
                if d.get("dd") in inputs and d.get("dsn") and not _symbol_in(d["dsn"]):
                    key = (unit, d["dsn"], d.get("generation"))
                    self.unchanged[key] = (
                        reclen[0],
                        f"the records an earlier step of the job reads unchanged ({d['dsn']})",
                    )

    @staticmethod
    def _short_outrec(st: Step, ctl: dfsort.Control, reclen: int) -> str:
        """#8886: DFSORT ends a step with ICE043A (reason 9, SC23-6879) when its SORTOUT states fixed records (RECFM F*) of an
        LRECL larger than the length OUTREC builds: it never pads (register F4). The words of the stop, or "" when the DD
        states no such LRECL (then nothing is claimed)."""
        if not ctl.rebuilt:
            return ""
        built = ctl.built_len(reclen)
        for d in st.dds:
            fixed = d.get("dd") == "SORTOUT" and d.get("lrecl") and str(d.get("recfm") or "").upper().startswith("F")
            if fixed and built < int(d["lrecl"]):
                return (
                    f"ICE043A reason 9: OUTREC builds {built} bytes under SORTOUT's fixed LRECL={d['lrecl']} "
                    "(IBM ends the step, RC=16; no pad is guessed)"
                )
        return ""

    @staticmethod
    def _input_dsn(st: Step, name: str) -> bool:
        """Whether the input DD `name` of a SORT / MERGE is a dataset (a concatenated SORTIN's k-th is the k-th SORTIN row)."""
        if st.concat and (m := re.fullmatch(r"SORTIN([0-9]+)", name)):
            rows = [d for d in st.dds if d.get("dd") == "SORTIN"]
            return len(rows) >= int(m.group(1)) and bool(rows[int(m.group(1)) - 1].get("dsn"))
        return any(d.get("dd") == name and d.get("dsn") for d in st.dds)

    def _port_sort(self, base: str, st: Step) -> None:
        """#4268: the det translation of a lowered SORT step (the port `test_dfsort_4268.py` proves against GnuCOBOL),
        kept as a service the step runs on its DDs. A translation that fails or holds a hole is not run: the step
        stays a named utility step and says why (`st.not_ported`)."""
        import tempfile
        from pathlib import Path

        from gitgalaxy.tools.cobol_to_java.det import idiomatic as IDIOM
        from gitgalaxy.tools.cobol_to_java.det import program as P

        cls = f"DfsortStep{java_class_base(base)}{java_class_base(self._const(st.name))}Service"
        pid = "GGSRT" + format(zlib.crc32(f"{base}/{st.name}".encode()) & 0xFFFFFF, "06X")
        if st.lowered is None or st.ice043a:  # a step IBM ends before it sorts has no port to run
            return
        src = st.lowered.replace("PROGRAM-ID. DFSORTST.", f"PROGRAM-ID. {pid}.")
        try:
            with tempfile.TemporaryDirectory(prefix="gitgalaxy-sortstep-") as tmp:
                path = Path(tmp) / f"{pid}.cbl"
                path.write_text(src, encoding="utf-8")
                r = P.translate(path, [], f"public class {cls} {{\n}}\n", self.package, None, None)
        except Exception as e:  # any translator failure keeps the step a named utility step
            st.not_ported = f"the det translation failed ({type(e).__name__}: {e})"
            return
        holes = r.stats["holes"]
        if holes or r.extra:
            st.not_ported = (
                f"the det translation has {len(holes)} hole(s) ({holes[0] if holes else 'sibling programs'})"
            )
            return
        # #11689: the plain-Java call sites (the flag compares, the MOVEs and fills beside them). Not `idiomatic=True`:
        # its record companions would be sibling programs. HIGH-VALUES fills stay runtime calls (a collating sequence)
        java, _ = IDIOM.plain_call_sites(r.java, IDIOM.lifted_text_widths(r.java), high_values=False)
        st.sort_service, st.sort_java = r.service, java

    def _sort_reclen(
        self, unit: tuple, st: Step, inputs: list[str], rebuilt: bool, output: str = "SORTOUT"
    ) -> tuple[int, str] | str:
        """#4268: the fixed record length of a SORT / MERGE step from the DCB its job states, as (length, where) or
        the reason there is none. Looked for on the input DDs, then on the other DDs of the same dataset in the job
        (the step that wrote it), then on SORTOUT (only without OUTREC: it changes the length). Every length a tier
        states must agree, and a RECFM it states must be fixed (F, FB, FBA, FBM): variable and undefined records
        are not a fixed-length COBOL record. A tier with an LRECL and no RECFM is not taken (no guess), and a later
        tier may not overrule the length it stated."""
        own = [d for d in st.dds if d.get("dd") in inputs]
        out = [d for d in st.dds if d.get("dd") == output]

        def same_dataset(mine: list[dict]) -> list[dict]:
            # no name, or one still holding `&name` (#10065), does not say which dataset: two calls may bind two
            key = {(d["dsn"], d.get("generation")) for d in mine if d.get("dsn") and not _symbol_in(d["dsn"])}
            dsns = {k[0] for k in key}
            # a row with no generation is a dataset-level DCB fact (a GDG's model DCB, or a base the job case states):
            # it holds for every generation; a row that names a generation is matched on that generation only
            return [
                d
                for d in self.file_dds.get(unit, [])
                if d not in mine
                and ((d.get("dsn"), d.get("generation")) in key or (d.get("dsn") in dsns and not d.get("generation")))
            ]

        elsewhere = same_dataset(own)
        # #4890: without OUTREC the output has the input's records, so the FD of a program that opens the SORTOUT
        # dataset states the same length: it joins the FD check, and a length it contradicts refuses
        out_elsewhere = [] if rebuilt else [d for d in same_dataset(out) if d not in elsewhere]
        # #4890: and the FD of a program of ANOTHER job that opens the input dataset (a VSAM file's records are as long
        # as the FDs of the programs that read it say; the DCB tier above needs a DCB the other jobs do not state)
        # #4890 [c:5a884043]: a RECFM that is not fixed refuses on any DD of the SORT (input, its dataset elsewhere, SORTOUT
        # with or without OUTREC, the dataset in other jobs) even when it states no LRECL: variable records carry a 4-byte
        # RDW the fixed-record SORT does not model, so the lowered program would read and write the wrong bytes
        for where, rows in (
            ("the input DD", own),
            ("the same dataset elsewhere in the job", elsewhere),
            ("SORTOUT", out),
            ("the same dataset in other jobs of the estate", self._other_jobs_dds(unit, own)),
        ):
            bad = sorted(
                {r for r in (str(d["recfm"]).upper() for d in rows if d.get("recfm")) if not r.startswith("F")}
            )
            if bad:
                return f"{where} states RECFM={'/'.join(bad)}, not fixed-length records"
        fd = self._fd_reclen(unit, elsewhere + out_elsewhere + self._other_jobs_rows(unit, own))
        if isinstance(fd, str):
            return fd
        # #4890: a VSAM cluster the estate's IDCAMS DEFINEs state a fixed RECORDSIZE (avg = max) for: a source of its own,
        # which must agree with the FD (and, below, the DCB); with no FD it stands in for it
        cl = self._cluster_reclen(own)
        if isinstance(cl, str):
            return cl
        if cl and fd and fd[0] != cl[0]:
            return f"{cl[1]} says {cl[0]} bytes, but {fd[1]} says {fd[0]} bytes (not taken)"
        fd = fd or cl
        tiers = [("the input DD", own), ("the same dataset elsewhere in the job", elsewhere)]
        if not rebuilt:
            tiers.append((output, out))
        # #4890: last, the DCB other jobs of the estate state for the input datasets (a generation read here was
        # written by one of them: a GDG's writer is another job); every input dataset must be stated by one
        tiers.append(("the same dataset in other jobs of the estate", self._other_jobs_dds(unit, own)))
        reasons: list[str] = []
        passed_over: set[int] = set()  # lengths of the tiers not taken for want of a RECFM
        for where, rows in tiers:
            lrecls = {d["lrecl"] for d in rows if d.get("lrecl")}
            if not lrecls:
                continue
            if len(lrecls) > 1:
                return f"{where} states different LRECLs ({', '.join(str(n) for n in sorted(lrecls))})"
            recfms = {str(d["recfm"]).upper() for d in rows if d.get("recfm")}
            if not recfms:
                reasons.append(f"{where} states LRECL={next(iter(lrecls))} but no RECFM")
                passed_over |= lrecls
                continue
            bad = sorted(r for r in recfms if not r.startswith("F"))
            if bad:
                return f"{where} states RECFM={'/'.join(bad)}, not fixed-length records"
            if passed_over - lrecls:
                return f"{where} states LRECL={next(iter(lrecls))}, but {'; '.join(reasons)}"
            if fd and fd[0] not in lrecls:
                return f"{where} states LRECL={next(iter(lrecls))}, but {fd[1]} says {fd[0]} bytes (not taken)"
            return next(iter(lrecls)), where
        if fd:  # no tier stated a usable DCB: the FD alone (a stated LRECL it contradicts is a disagreement)
            if passed_over and fd[0] not in passed_over:
                stated = "/".join(str(n) for n in sorted(passed_over))
                return f"{fd[1]} says {fd[0]} bytes, but the DCB states LRECL={stated} (not taken)"
            return fd
        seen = {self.unchanged.get((unit, d.get("dsn"), d.get("generation"))) for d in own}
        carried = [x for x in seen if x is not None]
        if not reasons and len(seen) == 1 and carried:
            return carried[0]  # #12139: the last resort, ASSUMED
        if not reasons and (copied := self._genner_reclen(own)):
            return copied
        return "; ".join(reasons) or "the job facts carry no record length (LRECL) to lower it"

    def _genner_reclen(self, own: list[dict]) -> tuple[int, str] | None:
        """#12139 (register X95, ASSUMED): the record length of a dataset no DCB, FD or cluster states, from the plain
        IEBGENER copies of it in the estate (SYSIN DUMMY, SYSUT2 stating fixed records), when they all state one."""
        dsns = {d.get("dsn") for d in own}
        dsn = next(iter(dsns)) if len(dsns) == 1 else None
        if not dsn or _symbol_in(dsn):
            return None
        found: set[int] = set()
        for row in self.estate_dds.get(dsn, []):
            at = (_unit(row), row["ordinal"], row.get("proc_step"))
            if row.get("dd") != "SYSUT1" or self.step_programs.get(at) not in COPY:
                continue
            step = [d for d in self.file_dds.get(at[0], []) if (d["ordinal"], d.get("proc_step")) == at[1:]]
            inputs, outputs, cards = ([d for d in step if d.get("dd") == n] for n in ("SYSUT1", "SYSUT2", "SYSIN"))
            if len(inputs) != 1 or len(outputs) != 1:
                continue
            if any(d.get("kind") != "DUMMY" for d in cards) or self.sysin.get((*at, "SYSIN")):
                continue
            out = outputs[0]
            if out.get("lrecl") and str(out.get("recfm") or "").upper().startswith("F"):
                found.add(int(out["lrecl"]))
        if len(found) != 1:
            return None
        return found.pop(), f"an IEBGENER copy of {dsn} elsewhere in the estate"

    def _other_jobs_dds(self, unit: tuple, own: list[dict]) -> list[dict]:
        """#4890: the DD rows of OTHER jobs that name the datasets of the DDs `own` (the generation ignored: any
        generation of a group), or none when any of those datasets has no row there that states an LRECL: a dataset
        the other jobs leave unstated cannot be guessed from its sibling."""
        dsns = {d["dsn"] for d in own if d.get("dsn") and not _symbol_in(d["dsn"])}
        if not dsns or len(dsns) != len({d.get("dsn") for d in own}):
            return []  # an input with no literal name does not say which dataset it is
        rows: list[dict] = []
        for dsn in sorted(dsns):
            theirs = [d for d in self.estate_dds.get(dsn, []) if _unit(d) != unit]
            if not any(d.get("lrecl") for d in theirs):
                return []
            rows += theirs
        return rows

    def _cluster_reclen(self, own: list[dict]) -> tuple[int, str] | str | None:
        """#4890: the fixed record length the IDCAMS DEFINE CLUSTER of the input datasets states, as (length, where), a
        refusal when the DEFINEs disagree or a concatenated input has no such length, or None when none of the inputs
        is a cluster with RECORDSIZE(avg = max). IBM, DFSMS Access Method Services for Catalogs, DEFINE CLUSTER
        RECORDSIZE(average maximum): equal values are fixed-length records. A variable pair (average < maximum) is not a
        fixed length: refused."""
        dsns = {d["dsn"] for d in own if d.get("dsn") and not _symbol_in(d["dsn"])}
        if not dsns or len(dsns) != len({d.get("dsn") for d in own}):
            return None
        found: dict[int, str] = {}
        for dsn in sorted(dsns):
            sizes = self.cluster_sizes.get(dsn, set())
            if sizes and (len(sizes) > 1 or any(a != m for a, m in sizes)):
                return f"the IDCAMS DEFINE CLUSTER of {dsn} states RECORDSIZE {sorted(sizes)}, not one fixed length"
            if sizes:
                found[next(iter(sizes))[0]] = (
                    f"the IDCAMS DEFINE CLUSTER of {dsn} (RECORDSIZE {next(iter(sizes))[0]} {next(iter(sizes))[0]})"
                )
        if not found:
            return None
        if len(found) > 1 or len(dsns) > sum(1 for d in dsns if self.cluster_sizes.get(d)):
            return "the input datasets do not all state one RECORDSIZE in an IDCAMS DEFINE CLUSTER"
        return next(iter(found)), next(iter(found.values()))

    def _other_jobs_rows(self, unit: tuple, own: list[dict]) -> list[dict]:
        """#4890: the DD rows of OTHER jobs that name a literal dataset of the DDs `own` (any generation)."""
        dsns = {d["dsn"] for d in own if d.get("dsn") and not _symbol_in(d["dsn"])}
        return [d for dsn in sorted(dsns) for d in self.estate_dds.get(dsn, []) if _unit(d) != unit]

    def _fd_reclen(self, unit: tuple, rows: list[dict]) -> tuple[int, str] | str | None:
        """#4890: the fixed record length the FD of a program states for a dataset it opens, as (length, where), the
        reason it is not a fixed length, or None when no FD states one. A DD row of another step names the dataset;
        the step's program (when the estate holds it) has a SELECT whose ASSIGN is that DD (IBM Enterprise COBOL
        Language Reference, ASSIGN clause: `[class-]S-ddname`) and an FD with `RECORD CONTAINS n CHARACTERS` and
        no RECORDING MODE V / U / S: fixed records of n bytes. A varying or ranged clause is variable-length
        records, refused; two FDs of the dataset that state different lengths disagree, refused."""
        found: dict[int, str] = {}
        for d in rows:
            prog = self.step_programs.get((_unit(d) if "file" in d else unit, d.get("ordinal", -1), d.get("proc_step")))
            key = self.programs.get(prog or "")
            for f in self.fd_facts.get(key or "", []):
                assign = re.sub(r"^(?:[A-Z]{2}-)?(?:AS|S)-", "", str(f.get("assign") or "").upper())
                if not assign or assign != str(d.get("dd") or "").upper():
                    continue
                c, where = f["fd_clauses"], f"the FD of {prog} ({f.get('select_name')})"
                mode = c.get("recording_mode")
                lo, hi = c.get("record_contains") or (None, None)
                if c.get("varying") or mode in ("V", "U", "S") or (lo is not None and lo != hi):
                    return f"{where} states variable-length records"
                if lo is not None:
                    found.setdefault(lo, where)
        if len(found) > 1:
            return "the FDs of the dataset state different record lengths (" + ", ".join(map(str, sorted(found))) + ")"
        return next(iter(found.items())) if found else None

    def _hand_decks(self, st: Step, unit: tuple, ordinal: int) -> None:
        """#10086: an estate program is handed the in-stream decks the step codes, run directly or through a runner
        (the step's DDs are allocated to every program in it, so this follows `_through_runner`, which names that
        program). SYSTSIN under a runner is the runner's own command input, not handed on."""
        if not st.key:
            return
        where = (unit, ordinal, st.proc_step)
        skip = {"SYSTSIN"} if st.runner else set()
        st.instream = sorted(x for x in self.sysin_lines.get(where, []) if x[1] not in skip)
        # a runner's own refusal overwrote the symbolic-deck one, so it is asked again of the decks handed over
        if st.runner and not st.refused and any((*where, x[1]) in self.sysin_symbolic_dds for x in st.instream):
            st.refused = _SYMBOLIC_DECK

    def _through_runner(self, st: Step, runs: list[dict], unit: tuple = ("", None), ordinal: int = 0) -> None:
        """#3710: a runner step runs the program its SYSTSIN / PARM names -- the estate program
        when one resolves, else the first load module it runs (an IBM utility: DSNTEP2); a runner
        whose program is not known keeps its own name, with what is missing in `unresolved`."""
        tso = st.program in RUNNERS and st.program != "DFSRRC00" and st.program != "DFSRRC0"
        if st.program not in RUNNERS:
            return
        runs, member_text = self._systsin_member_runs(runs)
        if not runs:
            st.unresolved = "no SYSTSIN in the step" if tso else "no PARM program"
            return
        if all(r.get("via") == "TSO commands" for r in runs):
            st.commands_only = True
            st.unresolved = "TSO commands only (no RUN PROGRAM, CALL or EXEC)"
            return
        modules = [r for r in runs if r.get("program") and r.get("via") != "TSO EXEC"]
        estate = next((r for r in modules if self.programs.get(str(r["program"]).upper())), None)
        pick = estate or (modules[0] if modules else None)
        if pick is not None:
            st.runner, st.via, st.program = st.program, pick.get("via"), str(pick["program"]).upper()
            st.key = self.programs.get(st.program)
            if tso and pick.get("via") == "RUN PROGRAM":
                st.refused = self._tso_refusal(unit, ordinal, st, member_text)
                st.dsntiaul = self._dsntiaul_deck(unit, ordinal, st, member_text)
                st.dsntep2 = self._dsntep2_deck(unit, ordinal, st, member_text)
                self._dsntiad_assume(unit, ordinal, st)
            elif pick.get("via") == "DFSRRC00":
                st.refused = self._ims_refusal(st)
            return
        member = next((r.get("member") for r in runs if r.get("member") and not r.get("program")), None)
        execs = [r["program"] for r in runs if r.get("via") == "TSO EXEC" and r.get("program")]
        st.unresolved = (f"SYSTSIN member {member} is not in the repository" if member
                         else f"the REXX / CLIST exec {', '.join(execs)}" if execs else "nothing resolved")  # fmt: skip

    # ---- sources ------------------------------------------------------------------------------
    @property
    def file_runtime_only(self) -> bool:
        """#6065: an estate with no application JCL job but file-owning main programs (a no-JCL batch estate) gets the
        file runtime (CobolFiles and what it needs), not the Spring Batch job classes or the controller."""
        return self.enabled and not self.applications and bool(self.unscheduled)

    def _idcams_fixed_lengths(self) -> list[tuple[str, int]]:
        """#12139: (data set, LRECL) of each data set an IDCAMS step's DD names whose DD statements in the estate state
        one record length and only fixed formats. The length is the data set's (its DCB), not something its bytes
        show. No stated format, a variable one or a disputed length gives no entry."""
        found: dict[str, int] = {}
        steps = (st for j in self.applications for st in j.steps if st.idcams_deck)
        for dsn in {d["dsn"] for st in steps for d in st.dds if d.get("dsn")}:
            rows = self.estate_dds.get(dsn, [])
            formats = {str(r["recfm"]).upper()[:1] for r in rows if r.get("recfm")}
            lengths = {int(r["lrecl"]) for r in rows if r.get("lrecl")}
            if formats == {"F"} and len(lengths) == 1:
                found[dsn] = lengths.pop()
        return sorted(found.items())

    def sources(self) -> dict[tuple[str, ...], dict[str, str]]:
        # #10483: every ticket's rules name the program runtime (DISPLAY, abend, clock), so a project with programs and
        # no batch work (CICS-only, CALLed only) gets those three. No CobolFiles: det's has_batch stays False there.
        program_only = not self.applications and not self.file_runtime_only
        if program_only and not self.programs:
            return {}
        pkg = f"{self.package}.{SUBPACKAGE}"
        idcams_used = any(st.idcams_deck for j in self.applications for st in j.steps)
        dsntiaul_used = any(st.dsntiaul is not None for j in self.applications for st in j.steps)
        dsntep2_used = any(st.dsntep2 is not None for j in self.applications for st in j.steps)
        dsntiad_used = any(st.dsntiad is not None and not st.assumed for j in self.applications for st in j.steps)
        txt2pdf_used = any(st.txt2pdf is not None for j in self.applications for st in j.steps)
        ftp_used = any(st.ftp is not None for j in self.applications for st in j.steps)
        ieb_used = any(st.ieb is not None for j in self.applications for st in j.steps)
        submit_used = any(
            st.program in COPY and not st.refused and self._reader(st, "SYSUT2")
            for j in self.applications
            for st in j.steps
        )
        parts = {
            "IDCAMS": idcams_used,
            "DSNTIAUL": dsntiaul_used,
            "DSNTEP2": dsntep2_used,
            "DSNTIAD": dsntiad_used,
            "TXT2PDF": txt2pdf_used,
            "FTP": ftp_used,
            "IEB": ieb_used,
            "DB2": dsntiaul_used or dsntep2_used or dsntiad_used,
            "SUBMIT": bool(submit_used),
        }
        out = {
            name: self._optional_parts(text, parts)
            .replace(
                "//{GDG_DEFINES}\n",
                "".join(
                    f"        define({_jstr(base)}, {limit}, {str(empty).lower()}, {str(scratch).lower()});\n"
                    for base, limit, empty, scratch in self.gdg_defines
                ),
            )
            .replace("/*{card_datasets}*/", ", ".join(_jstr(d) for d in sorted(self.card_datasets)))
            .replace(
                "/*{fixed_lengths}*/",
                ", ".join(f"java.util.Map.entry({_jstr(d)}, {n})" for d, n in self._idcams_fixed_lengths()),
            )
            .replace("{pkg}", pkg)
            .replace("__BASE__", self.package)
            .replace("{zone}", self.target.culture.zone)
            .replace("{record_charset}", record_charset_java(self.target.data.record_charset))
            for name, text in _RUNTIME.items()
            if not (self.file_runtime_only and name in _SPRING_BATCH_RUNTIME)
            and not (program_only and name not in _PROGRAM_RUNTIME)
        }
        if "DatasetResolver" in out:
            out["DatasetResolver"] = beans.resolver(out["DatasetResolver"])  # #10913
        if self.file_runtime_only or program_only:
            return {("base_pkg", SUBPACKAGE): out}
        if self.target.features.rest_controllers:
            out["BatchJobController"] = _CONTROLLER.replace("{pkg}", pkg)
        for j in self.applications:
            out[j.cls] = self._job_source(j)
        models = {"Idcams": idcams_used, "Dsntiaul": dsntiaul_used, "Dsntep2": dsntep2_used, "Dsntiad": dsntiad_used,
                  "Txt2pdf": txt2pdf_used, "FtpSend": ftp_used, "IebUtil": ieb_used}  # fmt: skip
        used = [n for n, on in models.items() if on]
        return {("base_pkg", SUBPACKAGE): out, **self._sort_sources(), **self._model_sources(used)}

    def dataset_names(self) -> list[str]:
        """#10913: the flat datasets the estate's DD statements name, for application.yml. Temporaries, referbacks,
        names with a symbol (never in estate_dds), generation groups and load libraries (JOBLIB / STEPLIB only) are
        left out."""
        if not self.enabled or not (self.applications or self.file_runtime_only):
            return []
        return sorted(
            dsn
            for dsn, rows in self.estate_dds.items()
            if any(str(d.get("dd") or "").upper() not in ("JOBLIB", "STEPLIB") for d in rows)
            and not dsn.startswith(("&&", "*."))
            and dsn != "NULLFILE"
            and dsn not in self.gdg_bases
            and not _ABSOLUTE_GENERATION.search(dsn)  # BASE.G0001V00: a generation, by its own name
        )

    @classmethod
    def _optional_parts(cls, text: str, parts: dict[str, bool]) -> str:
        for model, used in parts.items():
            text = cls._optional_part(text, model, used)
        return text

    @staticmethod
    def _optional_part(text: str, model: str, used: bool) -> str:
        """#8886, #10497: JclSteps carries a model's tasklet (and its import of the model) only for an estate with a step
        that runs it; the marker lines go away with it, so every other estate's JclSteps is unchanged."""
        for tag in (f"{model}_IMPORT", f"{model}_METHOD"):
            start, end = f"//{{{tag}}}\n", f"//{{/{tag}}}\n"
            while start in text:
                head, _, rest = text.partition(start)
                body, _, tail = rest.partition(end)
                text = head + (body if used else "") + tail
        return text

    def _model_sources(self, used: list[str]) -> dict[tuple[str, ...], dict[str, str]]:
        """#8886, #10497: the Java twins of the models the steps run (cobolrt/job/<name>.java), only those used. Each
        imports nothing but java.*, so it needs none of the rest of cobolrt."""
        if not used:
            return {}
        from gitgalaxy.tools.cobol_to_java.det import program as P

        return {
            ("base_pkg", "cobolrt/job"): {
                n: (P.RUNTIME / "job" / f"{n}.java").read_text(encoding="utf-8").replace("__PACKAGE__", self.package)
                for n in used
            }
        }

    def _sort_sources(self) -> dict[tuple[str, ...], dict[str, str]]:
        """#4268: the det services of the lowered SORT steps and the det runtime they run on (cobolrt, without its CICS
        and SQL parts, as `test_dfsort_4268.py` proves it), only when a step has one."""
        ported = [st for j in self.applications for st in j.steps if st.sort_service]
        if not ported:
            return {}
        from gitgalaxy.tools.cobol_to_java.det import program as P

        services: dict[str, str] = {}
        for st in ported:
            services[st.sort_service], extra = beans.split(st.sort_java)  # #10913
            services.update({rel.removeprefix("service/").removesuffix(".java"): text for rel, text in extra.items()})
        out: dict[tuple[str, ...], dict[str, str]] = {("base_pkg", "service"): services}
        for rel, text in P.runtime_files(self.package, batch=True).items():
            if rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
                continue
            where, _, name = rel.rpartition("/")
            out.setdefault(("base_pkg", where), {})[name.removesuffix(".java")] = text
        return out

    def resources(self) -> dict[str, str]:
        if not self.enabled or not self.jobs:
            return {}
        rows = [{"job": j.job, "file": j.file, "kind": j.kind, "reason": j.reason,
                 "generated": j.cls if j.forged else None, "spring_job": j.spring or None,
                 "steps": [{"step": s.jcl, "program": s.program} for s in j.steps]} for j in self.jobs]  # fmt: skip
        out = {"batch/jcl-jobs.json": json.dumps(rows, indent=2) + "\n"}
        out.update({st.lowered_path: st.lowered for j in self.applications for st in j.steps if st.lowered})  # #4268
        return out

    def _flows_of(self, j: Job) -> list[str]:
        out = []
        mine = (j.file, j.index)  # #10008: another job of the same file is another job
        for e in self.flows:
            p, c = e["producer"], e["consumer"]
            if _unit(c) == mine and _unit(p) != mine:
                out.append(f"reads {e['dataset']} (step {c['step']}), produced by {p['file']} step {p['step']}")
            elif _unit(p) == mine and _unit(c) != mine:
                out.append(f"produces {e['dataset']} (step {p['step']}), read by {c['file']} step {c['step']}")
        return sorted(set(out))

    def _job_source(self, j: Job) -> str:
        pkg = f"{self.package}.{SUBPACKAGE}"
        services = sorted({st.key for st in j.steps if st.key})  # type: ignore[type-var]
        imports = {"org.springframework.batch.core.Job", "org.springframework.batch.core.job.builder.JobBuilder",
                   "org.springframework.batch.core.repository.JobRepository",
                   "org.springframework.batch.core.step.builder.StepBuilder",
                   "org.springframework.context.annotation.Bean", "org.springframework.context.annotation.Configuration",
                   "org.springframework.transaction.PlatformTransactionManager", "java.util.List"}  # fmt: skip
        imports |= {f"{self.package}.service.{java_class_base(k)}Service" for k in services}
        sorts = sorted({st.sort_service for st in j.steps if st.sort_service})
        imports |= {f"{self.package}.service.{c}" for c in sorts}
        params = ["JobRepository jobRepository", "PlatformTransactionManager tx", "JclSteps steps"]
        params += [f"{java_class_base(k)}Service {self._var(k)}" for k in services]
        params += [f"{c} {c[0].lower() + c[1:]}" for c in sorts]
        flows = self._flows_of(j)
        doc = [f"/** JCL job {j.job} ({j.file}) as a Spring Batch job (#3622): its steps in JCL order,",
               " *  each bypassed when its COND= (or the job's) is satisfied, as JCL does."]  # fmt: skip
        if j.cond:
            doc.append(f" *  JOB COND={j.cond}.")
        if j.restart_note:
            doc.append(f" *  {j.restart_note}")
        doc += [f" *  Dataset flow: {f}." for f in flows]
        doc.append(f" *  JCL job flow field testing: {self.status}. */")
        java = [f"package {pkg};\n"] + [f"import {i};" for i in sorted(imports)] + [""] + doc
        java += ["@Configuration", f"public class {j.cls} {{\n"]
        for st in j.steps:
            java.append(f"    static final List<Dd> DDS_{self._const(st.name)} = List.of({self._dds(st)});")
        java.append("")
        bean = j.cls[0].lower() + j.cls[1 : -len("Config")]  # unique, as the class is
        java += ["    @Bean", f"    public Job {bean}({', '.join(params)}) {{"]
        for st in j.steps:
            if (
                st.if_chain and not st.job_refused
            ):  # #8886: the IF constructs of the step, by job and step (JclConditions.bypassed)
                rows = ", ".join("{" + ", ".join(_jstr(c if isinstance(c, str) else str(c).lower()) for c in r) + "}"
                                 for r in st.if_chain)  # fmt: skip
                java.append(f"        steps.ifChain({_jstr(j.spring)}, {_jstr(st.name)}, new String[][] {{{rows}}});")
        java += [
            f"        return new JobBuilder({_jstr(j.spring)}, jobRepository)",
            "                .listener(steps.abends())",
        ]
        for i, st in enumerate(j.steps):
            verb = ".start" if i == 0 else ".next"
            java.append(f"                {verb}(new StepBuilder({_jstr(st.name)}, jobRepository)")
            java.append(f"                        .tasklet({self._tasklet(j, st)}, tx).build())")
        java += ["                .build();", "    }", "}"]
        if self.trace:
            path = java_path(self.package, SUBPACKAGE, j.cls)
            self.trace.record(path, "Class", "batch-job", [{"source": f"{j.file}", "section": "job_steps",
                                                            "item": f"JOB {j.job}"}])  # fmt: skip
            for st in j.steps:
                todo = self._step_todo(st)
                self.trace.record(path, f"{j.cls}#{st.name}", "batch-step",
                                  [{"source": f"{j.file}:{st.line}", "section": "job_steps",
                                    "item": f"{st.jcl} EXEC {st.program or '?'}"}], [todo] if todo else [])  # fmt: skip
        return "\n".join(java) + "\n"

    @staticmethod
    def _const(name: str) -> str:
        return re.sub(r"[^A-Z0-9]", "_", name.upper())

    @staticmethod
    def _sort_var(st: Step) -> str:
        return st.sort_service[0].lower() + st.sort_service[1:]

    @staticmethod
    def _var(key: str) -> str:
        base = java_class_base(key) + "Service"
        return base[0].lower() + base[1:]

    @staticmethod
    def _instream_dd(name: str, body: str | None) -> str:
        """#10086: a deck as a `Dd.instream` literal; one not carried (None), or past a Java string constant's limit,
        is refused by name."""
        if body is None:
            why = "an in-stream DD whose operands may change its data, which is not carried"
            return f"Dd.unbindable({_jstr(name)}, {_jstr(why)})"
        if len(body.encode("utf-8")) > 20000:
            return f"Dd.unbindable({_jstr(name)}, {_jstr('an in-stream deck too long for a Java string constant')})"
        return f"Dd.instream({_jstr(name)}, {_jstr(body, True)})"

    @staticmethod
    def _dds(st: Step) -> str:
        seen = 0
        out = []
        decks = list(getattr(st, "instream", None) or [])  # #10086: (line, DD, body), line order
        # an in-stream member of a concatenation has an UNCARRIED row at its line: bound in its place below
        members = {
            d.get("line"): m
            for d in st.dds
            if d.get("kind") == "UNCARRIED"
            and (m := next((x for x in decks if x[1] == d.get("dd") and x[0] == d.get("line")), None))
        }
        decks = [x for x in decks if x not in members.values()]
        # a deck whose DD name a dataset DD of the step also carries (a procedure's DD an override replaces) is not
        # bound here: IBM matches by position and the facts do not say which won
        named = {d.get("dd") for d in st.dds if d.get("kind") != "UNCARRIED"}
        clash = {dd for _, dd, _ in decks if dd in named}
        for d in st.dds:
            if not d.get("dd"):
                continue
            name = d["dd"]
            if name in clash:
                continue
            if d.get("kind") == "UNCARRIED" and d.get("line") in members:
                out.append(BatchForge._instream_dd(name, members[d["line"]][2]))
                continue
            if (
                st.concat and st.lowered and name == "SORTIN"
            ):  # the k-th dataset of the concatenation is the lowered input SORTIN<k>
                seen += 1
                name = "SORTIN" if seen == 1 else f"SORTIN{seen}"
            kind = d.get("kind")  # #4891: a DD that names no dataset
            if kind == "DUMMY":
                out.append(f"Dd.dummy({_jstr(name)})")
                continue
            if kind == "SYSOUT" and d.get("output_unresolved"):  # #10086: a JCL error in IBM; refused by name
                why = (
                    f"a SYSOUT DD whose OUTPUT={','.join(d['output_unresolved'])} names no OUTPUT statement of the job"
                )
                out.append(f"Dd.unbindable({_jstr(name)}, {_jstr(why)})")
                continue
            if d.get("intrdr") and not (st.program in COPY and name == "SYSUT2"):
                why = "a DD routed to the internal reader: a job is submitted only by an IEBGENER copy (#11323)"
                out.append(f"Dd.unbindable({_jstr(name)}, {_jstr(why)})")
                continue
            if kind == "SYSOUT":
                refs = ",".join(d.get("output_refs") or []) or None
                out.append(f"Dd.spool({_jstr(name)}, {_jstr(d.get('sysout'))}, {_jstr(refs)})")
                continue
            if kind == "UNCARRIED":  # a concatenation member the facts carry no dataset for: refused by name
                why = "a DD that names no dataset (in-stream, PATH= or the like), which is not bound"
                out.append(f"Dd.unbindable({_jstr(name)}, {_jstr(why)})")
                continue
            dsn, status = d.get("dsn"), d.get("disp")
            if dsn in st.temp_refs:  # #10086: a `*.step.dd` referback to a system-named temporary: the same data set
                dsn = _temp_name(*st.temp_refs[dsn])
            if kind == "TEMP":  # a temporary of this step and DD alone; no DISP coded is NEW (#10086: else as coded)
                dsn, status = f"&&SYS{len(out)}.{st.name}.{name}", d.get("disp") or "NEW"
            abnormal = f".onAbend({_jstr(d['disp_abnormal'])})" if d.get("disp_abnormal") else ""
            out.append(
                f"new Dd({_jstr(name)}, {_jstr(dsn)}, {_jstr(status)}, "
                f"{_jstr(d.get('disp_normal'))}, {_jstr(d.get('generation'))}){abnormal}"
            )
        for _line, name, body in decks:  # a DD the step codes in-stream alone, or the rest of such a concatenation
            if name in clash:
                continue
            out.append(BatchForge._instream_dd(name, body))
        for name in sorted(clash):
            why = "an in-stream DD over a procedure's dataset DD of the same name: IBM matches those by position"
            out.append(f"Dd.unbindable({_jstr(name)}, {_jstr(why)})")
        if st.key:  # the program is handed no part of a concatenation whose order is not known
            for name in BatchForge._overridden(st.dds):
                why = "a concatenation written in more than one place (a call override): IBM matches those DDs by position"
                out.append(f"Dd.unbindable({_jstr(name)}, {_jstr(why)})")
        return ", ".join(out)

    def _step_todo(self, st: Step) -> str | None:
        p = st.program or "?"
        if st.job_refused:
            return f"TODO: {st.jcl} is in a job whose step flow is refused: {st.job_refused} -- not run"
        if st.call_refused:
            return f"TODO: {st.jcl} is in a procedure call that {st.call_refused} -- not run: a utility step to port"
        if st.symbol_refused:
            # a symbol in PGM names no program at all, so it is not "a utility to port"
            todo = "the program to run is unresolved" if _symbol_in(st.program) else "a utility step to port"
            return f"TODO: {st.jcl} runs {p}, which {st.symbol_refused} -- not run: {todo}"
        if st.program is None and st.refused:
            return f"TODO: {st.jcl} {st.refused} -- not run: a utility step to port"
        if st.assumed or st.txt2pdf is not None or st.ftp is not None:
            return None
        if p in IMS_UTILITIES and not st.key:  # before the runner's refusal: the DL/I region model refuses ULU / UDR
            return (f"TODO: {st.jcl} runs {p}, an IMS utility that {IMS_UTILITIES[p]} (not modelled) "
                    "-- not run: an IMS database utility step")  # fmt: skip
        if st.runner and st.refused:
            return f"TODO: {st.jcl} runs {p} through {st.runner}, which {st.refused} -- not run: a utility step to port"
        if st.concat_refused:
            return f"TODO: {st.jcl} runs {p}, which {st.concat_refused} -- not run: a utility step to port"
        if p in FTP:
            return (f"TODO: {st.jcl} runs FTP, which transfers files to or from a remote server (not modelled) "
                    "-- not run: an FTP transfer step")  # fmt: skip
        if p in DB2_SAMPLES and not st.key and st.dsntiaul is None and st.dsntep2 is None and st.dsntiad is None:
            return (f"TODO: {st.jcl} runs {p}, a Db2 program that {DB2_SAMPLES[p]} (not modelled) "
                    "-- not run: a Db2 SQL utility step")  # fmt: skip
        if p in SDSF:
            if st.refused:
                return f"TODO: {st.jcl} runs SDSF, which {st.refused} -- not run: an SDSF operator command step"
            return None
        if p in IEB:
            if st.ieb is not None:
                return None
            return f"TODO: {st.jcl} runs {p}, which {st.refused} -- not run: a utility step to port"
        if p in IDCAMS and st.refused:
            return f"TODO: {st.jcl} runs {p}, which {st.refused} -- not run as a record copy: a utility step to port"
        if p in IDCAMS and (st.copy_dds or st.idcams_deck):
            return None
        if p in COPY and st.refused:
            return f"TODO: {st.jcl} runs {p}, which {st.refused} -- not run as a plain copy: a utility step to port"
        if p in SORTS and st.refused:
            return f"TODO: {st.jcl} runs {p}, which {st.refused} -- not run: a utility step to port"
        if p in SORTS and (st.sort_service or st.ice043a):
            return None
        if p in SORTS and st.lowered:
            why = st.not_ported or "it is not det-ported yet"
            return (f"TODO: {st.jcl} runs {p}, lowered to the COBOL SORT / MERGE program {st.lowered_path} "
                    f"({st.lowered_note}) -- not run: {why}; a utility step to port")  # fmt: skip
        if (
            st.key
            or st.dsntiaul is not None
            or st.dsntep2 is not None
            or st.dsntiad is not None
            or p in ("IEFBR14", *COPY)
        ):
            return None
        if p in RUNNERS and st.commands_only:
            return (
                f"TODO: {st.jcl} runs {p} with TSO commands only (DSN FREE / BIND, RACF, ...) -- a utility step to port"
            )
        if p in RUNNERS:
            return f"TODO: {st.jcl} runs {p}, running {st.unresolved} -- a utility step to port"
        if st.runner:
            return f"TODO: {st.jcl} runs the utility {p} through {st.runner} ({st.via}) -- a utility step to port"
        return f"TODO: {st.jcl} runs the utility {p} (its control statements are in SYSIN) -- a utility step to port"

    @staticmethod
    def _if_chain(call: dict, ps: dict, in_proc: bool) -> list[list]:
        """#8886: the IF constructs a step sits in, outermost first. IBM fixes a construct's result when it is first
        evaluated (Example 9), so each carries its IF statement's line as the key; a procedure's own IF is keyed by the
        call (each call evaluates its own)."""
        chain = [[str(line), expr, bool(in_else)] for line, expr, in_else in call.get("if_chain") or []]
        if in_proc:
            chain += [
                [f"{call['step']}.{line}", expr, bool(in_else)] for line, expr, in_else in ps.get("if_chain") or []
            ]
        return chain

    def _changes_catalog(self, d: dict) -> bool:
        dsn, generation = d.get("dsn"), str(d.get("generation") or "")
        if not dsn:
            return False
        if generation and not generation.startswith("-") and generation.lstrip("+0"):
            return True  # a relative number above zero: a generation this job creates, or refers to again
        ends = {d.get("disp_normal"), d.get("disp_abnormal")}  # the abnormal one applies when the step abends
        return bool(ends & {"DELETE", "UNCATLG"}) and bool(generation or dsn in self.gdg_bases)

    def _tasklet(self, j: Job, st: Step) -> str:
        consts = f"DDS_{self._const(st.name)}"
        run = self._run_tasklet(j, st, consts)
        # #4891: a step with a temporary is held to its lifetime: refused outside it, deleted where it ends.
        # #10086: a system-named one has no DSN in the facts (`_dds` names it): allocated, so created empty, too.
        # One that makes a generation, or deletes or uncatalogs one or a base, has its dispositions applied (a step that
        # is not run has none); reading an existing generation changes no catalog entry
        gdg = not run.startswith("steps.utility(") and any(
            self._changes_catalog(d) or _abend_deletes_flat(d) for d in st.dds
        )
        temp = any(
            d.get("dd")
            and (d.get("kind") == "TEMP" or (d.get("dsn") or "").startswith("&&") or d.get("dsn") in st.temp_refs)
            for d in st.dds
        )
        if gdg or temp:
            return f"steps.dropping({run}, {consts})"
        return run

    def _run_tasklet(self, j: Job, st: Step, consts: str) -> str:
        # the second argument keys the step's RC and abend: the unique name, so a repeated stepname overwrites none
        head = f"{_jstr(st.name)}, {_jstr(st.name)}, {_jstr(j.cond)}, {_jstr(st.cond)}, {_jstr(st.if_cond)}"
        if st.job_refused:  # no COND / IF is evaluated: the step fails by name and never runs its program
            todo = self._step_todo(st) or ""
            return (f"steps.utility({_jstr(st.name)}, {_jstr(st.name)}, null, null, null, {_jstr(st.program)}, "
                    f"{_jstr(todo.split(': ', 1)[-1])})")  # fmt: skip
        if (st.runner and st.refused) or st.concat_refused or st.call_refused or st.symbol_refused:
            todo = self._step_todo(st) or ""
            return f"steps.utility({head}, {_jstr(st.program)}, {_jstr(todo.split(': ', 1)[-1])})"
        # #4891: only a step with a concatenation is bound (one entry per DD name, seen by the programs it CALLs)
        names = [d["dd"] for d in st.dds if d.get("dd")]
        if st.concat and st.lowered:  # the lowered SORT names the k-th dataset of SORTIN `SORTIN<k>`
            names = [n for n in names if n != "SORTIN"]
        dds = f"steps.bind({consts})" if len(set(names)) < len(names) else consts
        if st.key:
            return f"steps.program({head}, () -> {self._var(st.key)}.runBatch({dds}, {_jstr(st.parm)}))"
        if st.ice043a:  # #8886: IBM's ICE043A termination, not a run of the sort
            # #12139: the step ends normally (RC 16, no abend), ICE043A and ICE222A alike, so its DDs' normal
            # dispositions apply: a NEW,CATLG SORTOUT is left catalogued and empty
            return f"steps.ended({head}, 16, {_jstr(f'{st.program}: {st.ice043a}')}, {dds})"
        if st.sort_service:  # #4268: the lowered SORT / MERGE, det-translated, on the step's DDs
            return f"steps.program({head}, () -> {self._sort_var(st)}.runBatch({dds}, null))"
        # #10493: no data effect, so RC 0 and a log of what was not done; a step refused after its deck was read is not
        if st.program in SDSF and st.operator_commands and not st.refused:
            why = f"SDSF: not issued, no CICS region here: {'; '.join(st.operator_commands)}"
            return f"steps.ended({head}, 0, {_jstr(why)})"
        if (
            st.assumed and st.ieb is None
        ):  # #11320: no data effect, RC 0 and the log says what was not done (register X87)
            return f"steps.ended({head}, 0, {_jstr(st.assumed)})"
        if st.txt2pdf is not None:
            return f"steps.txt2pdf({head}, {consts}, {_jstr(st.txt2pdf[0])}, {st.txt2pdf[1]})"
        if st.ftp is not None:
            host, commands, lrecl = st.ftp
            where = _jstr(f"gitgalaxy.ftp.{j.job}.{st.name}.")
            return f"steps.ftp({head}, {where}, {_jstr(host)}, {_jstr(commands, text=True)}, {lrecl})"
        if st.ieb is not None:
            return f"steps.{str(st.program).lower()}({head}, {consts}, {st.ieb})"
        if st.program == "IEFBR14":
            return f"steps.iefbr14({head}, {consts})"
        if st.dsntep2 is not None:  # #11321: PARMS is none or ALIGN; the model refused every other shape
            return f"steps.dsntep2({head}, {consts}, {_jstr(st.parm or '')}, {_jstr(st.dsntep2, text=True)})"
        if st.dsntiad is not None:  # #11322 (a stubbed deck was answered by `st.assumed` above)
            return f"steps.dsntiad({head}, {consts}, {_jstr(st.dsntiad, text=True)})"
        if st.dsntiaul is not None:  # #10497: the model refused every other shape; PARMS is 'SQL'
            return f'steps.dsntiaul({head}, {consts}, "SQL", {_jstr(st.dsntiaul, text=True)})'
        if st.program in COPY and not st.refused and (reader := self._reader(st, "SYSUT2")):
            run = reader["runs"][0]
            job = self.by_file[run["resolves_to"]]
            return f"steps.submit({head}, {consts}, {_jstr(job.job)}, {_jstr(job.spring)})"
        if st.program in COPY and not st.refused:
            return f"steps.copy({head}, {consts})"
        if st.program in IDCAMS and st.copy_dds:
            return f"steps.copy({head}, {consts}, {_jstr(st.copy_dds[0])}, {_jstr(st.copy_dds[1])})"
        if st.program in IDCAMS and st.idcams_deck:  # #8886: the model's run, the job's catalog kept between steps
            seed = self.catalog_seeds.get(j.job.upper())
            first = next((s for s in j.steps if s.idcams_deck), None) is st
            tail = f", {_jstr(seed, text=True)}" if seed and first else ""
            return f"steps.idcams({head}, {consts}, {_jstr(st.idcams_deck, text=True)}{tail})"
        todo = self._step_todo(st) or ""
        return f"steps.utility({head}, {_jstr(st.program)}, {_jstr(todo.split(': ', 1)[-1])})"

    # ---- services -------------------------------------------------------------------------------
    def has_entry(self, key: str) -> bool:
        """#4342: whether the program gets a batch entry (runBatch): a JCL step runs it, or it is a main program of
        an estate with JCL jobs that no step names. Only where the batch runtime is generated: a JCL-free estate's
        file programs keep their upload controllers (#3992)."""
        runs = any(st.key == key for j in self.applications for st in j.steps)
        return runs or (bool(self.applications) and key in self.unscheduled)

    def service_extras(self, key: str) -> dict[str, Any] | None:
        runs = [(j, st) for j in self.applications for st in j.steps if st.key == key]
        subs = self.submissions.get(key, []) if self.enabled else []
        unscheduled = bool(self.applications) and not runs and key in self.unscheduled
        if not runs and not subs and not unscheduled:
            return None
        pkg = f"{self.package}.{SUBPACKAGE}"
        imports: list[str] = []
        methods: list[str] = []
        fields: list[tuple[str, str]] = []
        if runs or unscheduled:
            imports += [f"import {pkg}.Dd;", "import java.util.List;"]
            where = "; ".join(f"job {j.job} step {st.jcl} ({j.file}:{st.line})"
                              + (f" through {st.runner} ({st.via})" if st.runner else "") for j, st in runs)  # fmt: skip
            where = where or "no JCL step in this estate (a main program with files of its own: its JCL is elsewhere)"
            lin = self.lineage.get(key, [])
            dd_doc = sorted({f"{x['dd_name']} ({'/'.join(x.get('modes') or [])}) -> {x.get('dataset') or x.get('dsn') or '?'}"
                             for x in lin if x.get("dd_name")})  # fmt: skip
            todo = "TODO: port the PROCEDURE DIVISION main line; return its RETURN-CODE"
            methods += [f"    /** The batch entry (#3622): run by {where}.",
                        "     *  `dds` are the step's DD statements (DatasetResolver maps each to its file); `parm` the",
                        "     *  text its EXEC PARM= passes (null without one) -- a PROCEDURE DIVISION USING area's data."]  # fmt: skip
            methods += [f"     *  DD {d}." for d in dd_doc[:12]]
            methods += [f"     *  {todo}.", f"     *  JCL job flow field testing: {self.status}. */",
                        "    public int runBatch(List<Dd> dds, String parm) {", "        return 0;", "    }\n"]  # fmt: skip
            if self.trace:
                self.trace.record(java_path(self.package, "service", f"{java_class_base(key)}Service"),
                                  f"{java_class_base(key)}Service#runBatch", "batch-entry",
                                  [{"source": f"{j.file}:{st.line}", "section": "job_steps",
                                    "item": f"{j.job} {st.jcl}"} for j, st in runs], [todo])  # fmt: skip
        for s in subs:
            targets = [r for r in s.get("runs", []) if r.get("resolves_to") in self.by_file and r.get("kind") == "JOB"]
            name = "submit" + java_class_base("_".join(s.get("jobs") or ["job"])) + f"L{s.get('line')}"
            if targets:
                job = self.by_file[targets[0]["resolves_to"]]
                if not fields:
                    imports.append(f"import {pkg}.JclJobLauncher;")
                    fields.append(("JclJobLauncher", "jclJobLauncher"))
                methods += [f"    /** Submits job {job.job} (#3622): the JCL written to the internal reader at line "
                            f"{s.get('line')} ({', '.join(s.get('evidence') or [])}) runs {job.file}. */",
                            f"    protected void {name}() {{", f"        jclJobLauncher.launch({_jstr(job.spring)});",
                            "    }\n"]  # fmt: skip
            else:
                runs_ = ", ".join(f"{r.get('kind')} {r.get('name')} ({r.get('resolves_to') or 'unresolved'})"
                                  for r in s.get("runs", [])) or "nothing resolved"  # fmt: skip
                todo = (f"TODO: this program submits job {', '.join(s.get('jobs') or ['?'])} through the internal "
                        f"reader, which runs {runs_}: no generated job matches -- launch its steps")  # fmt: skip
                methods += [f"    /** Job submission at line {s.get('line')} (#3622). {todo}. */",
                            f"    protected void {name}() {{", "    }\n"]  # fmt: skip
        return {"imports": imports, "fields": fields, "methods": methods}

    def audit_line(self) -> str:
        kinds = [j.kind for j in self.jobs]
        made = sum(1 for j in self.applications if j.kind == "utility")
        steps = sum(len(j.steps) for j in self.applications)
        todo = sum(1 for j in self.applications for st in j.steps if self._step_todo(st))
        return (f"  • Batch jobs (#3622)       : {len(self.jobs)} JCL jobs -- {len(self.applications)} generated "
                f"({kinds.count('application')} application, {made} utility; {steps} steps, {todo} utility steps to "
                f"port), {kinds.count('runner')} runner, {kinds.count('utility')} utility, {kinds.count('build')} build "
                f"(resources/batch/jcl-jobs.json)\n")  # fmt: skip


# Runtime classes that import Spring Batch: left out of a no-JCL estate's file runtime (#6065).
_SPRING_BATCH_RUNTIME = {"JclSteps", "JclJobLauncher"}
_PROGRAM_RUNTIME = ("Sysout", "CobolAbend", "MainframeClock")  # #10483: what a program with no files still uses

_RUNTIME = {
    "Sysout": """package {pkg};

import java.io.IOException;
import java.io.UncheckedIOException;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.Charset;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;

/**
 * The job log (#4056): a COBOL `DISPLAY` is `Sysout.display(...)` -- one line, its operands' text concatenated
 * exactly as IBM Enterprise COBOL writes them -- not a log line. SYSOUT is what operators read and scripts parse,
 * and the equivalence harness compares it line by line (trailing blanks aside). Written to standard output, or
 * appended to the file named by the system property gitgalaxy.sysout. #4691: the bytes are written in the record
 * charset (system property gitgalaxy.data.charset, else the target's data.record_charset), never UTF-8: a byte
 * above X'7F' leaves as that one byte, as the COBOL runtime writes it. #4698: a hexadecimal literal is exactly its
 * bytes (IBM Enterprise COBOL Language Reference, "Hexadecimal notation for alphanumeric literals"), and the
 * separator between lines is a plain LF in every charset: on z/OS a DISPLAY to SYSOUT writes a record (the item's
 * bytes, no newline byte), so the separator here is the capture's framing, not data, and not the charset's "\\n".
 */
public final class Sysout {

    private static final Object LOCK = new Object();
    private static final String POSITIVE = "{ABCDEFGHI";
    private static final String NEGATIVE = "}JKLMNOPQR";

    private Sysout() {
    }

    /** `DISPLAY a b c`: one line. */
    public static void display(Object... operands) {
        write(join(operands), true);
    }

    /** `DISPLAY a b c WITH NO ADVANCING`: the next DISPLAY continues the line. */
    public static void displayNoAdvancing(Object... operands) {
        write(join(operands), false);
    }

    /**
     * The text DISPLAY writes for a numeric item that is not edited and has no SIGN SEPARATE: its PICTURE digits
     * (`digits`, of which `scale` decimals), zero-padded, with no decimal point; when `signed`, the sign
     * overpunched in the last digit ({ A-I positive, } J-R negative). The same for a COMP / COMP-3 item, which IBM
     * converts to that external decimal first. PIC S9(3) holding -12 is "01K"; PIC S9(4) COMP holding -7 is "000P".
     */
    public static String number(BigDecimal value, int digits, int scale, boolean signed) {
        BigDecimal v = value == null ? BigDecimal.ZERO : value;
        String d = v.setScale(scale, RoundingMode.DOWN).unscaledValue().abs().toString();
        d = d.length() >= digits ? d.substring(d.length() - digits) : "0".repeat(digits - d.length()) + d;
        if (!signed || digits == 0) {
            return d;
        }
        int last = d.charAt(digits - 1) - '0';
        return d.substring(0, digits - 1) + (v.signum() < 0 ? NEGATIVE : POSITIVE).charAt(last);
    }

    private static String join(Object... operands) {
        StringBuilder b = new StringBuilder();
        for (Object o : operands) {
            b.append(o);
        }
        return b.toString();
    }


    /** The bytes of the text in the charset, a character the charset has no byte for (the runtime's text view of a
     *  byte the charset leaves unmapped, such as U+0081 in windows-1252) as its one latin-1 byte (#4698). */
    private static byte[] encode(String text, Charset cs) {
        byte[] bytes = text.getBytes(cs);
        if (bytes.length == text.length() && !new String(bytes, cs).equals(text)) {
            for (int i = 0; i < bytes.length; i++) {
                char c = text.charAt(i);
                if (c < 256 && bytes[i] == '?' && c != '?') {
                    bytes[i] = (byte) c;
                } else if (c >= 0xE000 && c < 0xE100 && bytes[i] == '?') { // Lossless: a byte whose character a lower byte has
                    bytes[i] = (byte) (c - 0xE000);
                }
            }
        }
        return bytes;
    }

    private static void write(String text, boolean endOfRecord) {
        String target = System.getProperty("gitgalaxy.sysout");
        byte[] data = encode(text, Charset.forName(System.getProperty("gitgalaxy.data.charset", "{record_charset}")));
        byte[] bytes = data;
        if (endOfRecord) {
            bytes = java.util.Arrays.copyOf(data, data.length + 1);
            bytes[data.length] = '\\n';
        }
        synchronized (LOCK) {
            if (target == null) {
                System.out.write(bytes, 0, bytes.length);
                System.out.flush();
                return;
            }
            try {
                Files.write(Path.of(target), bytes, StandardOpenOption.CREATE, StandardOpenOption.APPEND);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
    }
}
""",
    "CobolAbend": """package {pkg};

import java.util.Locale;

/**
 * A program's abend (#4023 follow-up): `CALL 'CEE3ABD' USING ABCODE` is `throw CobolAbend.user(abcode, why)`.
 * The step ends ABEND Unnnn (the code modulo 4096, as a user completion code is) with no return code.
 */
public class CobolAbend extends RuntimeException {

    private final String code;

    public CobolAbend(String code, String message) {
        super(code + ": " + message);
        this.code = code;
    }

    /** A user abend: CEE3ABD's ABCODE. */
    public static CobolAbend user(int abcode, String why) {
        return new CobolAbend(String.format(Locale.ROOT, "U%04d", Math.floorMod(abcode, 4096)), why);
    }

    /** The completion code: U0999. */
    public String code() {
        return code;
    }
}
""",
    "CobolFiles": """package {pkg};

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.function.BooleanSupplier;
import java.util.function.Supplier;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * The FILE STATUS of each COBOL file I/O statement (#4023 follow-up). A port makes ONE call here per I/O
 * statement of the program, in the order the program runs them, and takes the program's FILE STATUS logic
 * (IF WS-STATUS = '00', AT END, INVALID KEY) from the status it returns: "00" done, "23" no record with that
 * key, "10" end of file, "35" an input dataset that does not exist.
 *
 * gitgalaxy.faults.plan names a fault plan -- the equivalence harness's, the same file its GnuCOBOL side
 * reads (tests/equivalence/faults/ggfault.c): one fault per line, `DD OP NTH STATUS` (e.g. `XREFFILE READ 2 23`;
 * NTH `*` = every occurrence). The planned statement is not performed: it returns its status, and the port's
 * error handling runs as the program's does. Every statement is counted, faulted or not, by DD and operation
 * (READ counts keyed and sequential reads alike). Each fault that fires is appended to gitgalaxy.faults.log.
 * With no plan (production) nothing is injected.
 */
@Component
public class CobolFiles {

    public enum Op { OPEN, CLOSE, READ, WRITE, REWRITE, DELETE, START }

    /** A READ's outcome: its FILE STATUS, and the record when there is one. */
    public record Read<T>(String status, T record) {
        public boolean found() {
            return record != null;
        }
    }

    /** An I/O action that may fail on the file system. */
    @FunctionalInterface
    public interface Io {
        void run() throws IOException;
    }

    private record Fault(String dd, Op op, int nth, String status) {
    }

    private final List<Fault> plan = new ArrayList<>();
    private final Map<String, Integer> seen = new HashMap<>();
    private final Path log;

    public CobolFiles(@Value("${gitgalaxy.faults.plan:}") String plan, @Value("${gitgalaxy.faults.log:}") String log) {
        this.log = log.isBlank() ? null : Path.of(log);
        if (plan.isBlank()) {
            return;
        }
        try {
            for (String line : Files.readAllLines(Path.of(plan), StandardCharsets.US_ASCII)) {
                String[] w = line.trim().split("[ ]+");
                if (w.length == 4) {
                    this.plan.add(new Fault(w[0], Op.valueOf(w[1]), "*".equals(w[2]) ? 0 : Integer.parseInt(w[2]), w[3]));
                }
            }
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** The planned status of this statement, or null. Every statement counts, whether or not it faults. */
    public String planned(String dd, Op op) {
        if (plan.isEmpty()) {
            return null;
        }
        int n = seen.merge(dd + " " + op, 1, Integer::sum);
        for (Fault f : plan) {
            if (f.dd().equals(dd) && f.op() == op && (f.nth() == 0 || f.nth() == n)) {
                if (log != null) {
                    try {
                        Files.writeString(log, String.format(Locale.ROOT, "%s %s %d %s%n", dd, op, n, f.status()),
                                StandardCharsets.US_ASCII, StandardOpenOption.CREATE, StandardOpenOption.APPEND);
                    } catch (IOException e) {
                        throw new UncheckedIOException(e);
                    }
                }
                return f.status();
            }
        }
        return null;
    }

    /** OPEN of a file the port keeps in a repository (a VSAM store): "00". */
    public String open(String dd) {
        String p = planned(dd, Op.OPEN);
        return p != null ? p : "00";
    }

    /** OPEN of a dataset file: "35" when an input (or I-O) dataset does not exist, else "00". */
    public String open(String dd, Path file, boolean input) {
        String p = planned(dd, Op.OPEN);
        return p != null ? p : input && (file == null || !Files.exists(file)) ? "35" : "00";
    }

    /** CLOSE: `close` runs, "00" (a planned status: it does not run). */
    public String close(String dd, Io close) {
        return perform(dd, Op.CLOSE, close);
    }

    public String close(String dd) {
        return close(dd, () -> { });
    }

    /** A successful status other than 00 (first digit 0, #11193): the READ runs and answers it (IBM transfers the
     *  record), unless there is no record. */
    private static boolean warning(String status) {
        return status.startsWith("0") && !status.equals("00");
    }

    /** A keyed READ: "00" and the record, or "23" when there is none. */
    public <T> Read<T> read(String dd, Supplier<Optional<T>> read) {
        String p = planned(dd, Op.READ);
        if (p != null && !warning(p)) {
            return new Read<>(p, null);
        }
        T r = read.get().orElse(null);
        return new Read<>(r == null ? "23" : p != null ? p : "00", r);
    }

    /** A sequential READ (READ NEXT): "00" and the next record, or "10" at the end. A planned status does not
     *  advance the cursor (a successful one other than 00 does). */
    public <T> Read<T> readNext(String dd, Iterator<T> cursor) {
        String p = planned(dd, Op.READ);
        if (p != null && !warning(p)) {
            return new Read<>(p, null);
        }
        return cursor.hasNext() ? new Read<>(p != null ? p : "00", cursor.next()) : new Read<>("10", null);
    }

    public String write(String dd, Io write) {
        return perform(dd, Op.WRITE, write);
    }

    /** WRITE of a new record to a keyed (VSAM KSDS) file: "22" when a record with that key is already on file --
     *  a WRITE never replaces one, as repository.save() would -- else `write` runs, "00". */
    public String writeKeyed(String dd, BooleanSupplier exists, Io write) {
        String p = planned(dd, Op.WRITE);
        if (p != null) {
            return p;
        }
        return exists.getAsBoolean() ? "22" : perform(write);
    }

    /** REWRITE of a keyed file's record: "23" when no record with that key is on file (save() would insert one),
     *  else `rewrite` runs, "00". */
    public String rewriteKeyed(String dd, BooleanSupplier exists, Io rewrite) {
        String p = planned(dd, Op.REWRITE);
        if (p != null) {
            return p;
        }
        return exists.getAsBoolean() ? perform(rewrite) : "23";
    }

    public String rewrite(String dd, Io rewrite) {
        return perform(dd, Op.REWRITE, rewrite);
    }

    public String delete(String dd, Io delete) {
        return perform(dd, Op.DELETE, delete);
    }

    /** START: "00" when a record satisfies the key condition, else "23". */
    public String start(String dd, BooleanSupplier found) {
        String p = planned(dd, Op.START);
        return p != null ? p : found.getAsBoolean() ? "00" : "23";
    }

    private String perform(String dd, Op op, Io io) {
        String p = planned(dd, op);
        return p != null ? p : perform(io);
    }

    private static String perform(Io io) {
        try {
            io.run();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        return "00";
    }
}
""",
    "MainframeClock": """package {pkg};

import java.time.LocalDateTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/** The time a ported program reads -- FUNCTION CURRENT-DATE, ACCEPT FROM DATE / TIME, EXEC CICS ASKTIME
 *  (#3753): `gitgalaxy.clock` (an ISO local date-time, e.g. 2022-07-18T10:30:15.00) when set -- the
 *  equivalence harness pins it, so a run can be compared with the original's -- else the system clock.
 *  #3824: the mainframe's zone, never the JVM's; currentDate() carries its UTC offset. #3934: `gitgalaxy.zone`
 *  when set (the equivalence harness pins it per case), else `gitgalaxy.culture.zone` -- the key the
 *  generated application.yml writes, so editing it there moves the clock -- else {zone}, the target's
 *  culture.zone. A pinned local time that does not exist in the zone (a DST gap, e.g.
 *  2022-03-27T02:30 in Europe/Berlin) resolves by ZonedDateTime.ofLocal's rule: it moves forward. */
@Component
public class MainframeClock {

    private static final DateTimeFormatter FORMATTER = DateTimeFormatter.ofPattern("yyyyMMddHHmmssSSZ");
    private final String pinned;
    private final ZoneId zone;

    public MainframeClock(@Value("${gitgalaxy.clock:}") String pinned,
                          @Value("${gitgalaxy.zone:${gitgalaxy.culture.zone:{zone}}}") String zoneId) {
        this.pinned = pinned == null ? "" : pinned.trim();
        this.zone = ZoneId.of(zoneId == null || zoneId.trim().isEmpty() ? "{zone}" : zoneId.trim());
    }

    public LocalDateTime now() {
        return zonedNow().toLocalDateTime();
    }

    public ZonedDateTime zonedNow() {
        return pinned.isEmpty() ? ZonedDateTime.now(zone) : ZonedDateTime.of(LocalDateTime.parse(pinned), zone);
    }

    public String currentDate() {
        return zonedNow().format(FORMATTER);
    }
}
""",
    "Dd": """package {pkg};

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** One DD statement of a job step (#3622): its DD name, dataset (DSN, null for SYSOUT / DUMMY),
 *  DISP status (NEW / OLD / SHR / MOD), DISP's normal-end disposition (KEEP / CATLG / DELETE / PASS /
 *  UNCATLG, null when not written) and GDG generation ((+1) a new one, (0) the current, (-1) before it).
 *  A DD that names no dataset has a kind (#4891): DUMMY (also DSN=NULLFILE), or SYSOUT with its class as written
 *  (* is the job's MSGCLASS) and its OUTPUT= references, comma separated. A system-named temporary is a
 *  &amp;&amp; dataset of its own step and DD. */
public record Dd(String name, String dsn, String status, String normalEnd, String generation, String kind,
        String sysoutClass, String output, List<Dd> parts, String abnormalEnd) {

    /** A DD that names a dataset. */
    public Dd(String name, String dsn, String status, String normalEnd, String generation) {
        this(name, dsn, status, normalEnd, generation, null, null, null, null, null);
    }

    /** This DD with the abnormal-end disposition its DISP codes. */
    public Dd onAbend(String disposition) {
        return new Dd(name, dsn, status, normalEnd, generation, kind, sysoutClass, output, parts, disposition);
    }

    /** The disposition the end of its step applies: after an abend the abnormal one, else (not coded) the normal. */
    public String endAfter(boolean abended) {
        return abended && abnormalEnd != null ? abnormalEnd : normalEnd;
    }

    public static Dd dummy(String name) {
        return new Dd(name, null, null, null, null, "DUMMY", null, null, null, null);
    }

    public static Dd spool(String name, String sysoutClass, String output) {
        return new Dd(name, null, null, null, null, "SYSOUT", sysoutClass, output, null, null);
    }

    /** #10086: an in-stream DD (`DD *` / `DATA`): its records are the data set, one per line, carried in `output`. */
    public static Dd instream(String name, String body) {
        return new Dd(name, null, null, null, null, "INSTREAM", null, body, null, null);
    }

    /** A concatenation the generated job cannot bind as IBM does: refused by name when the program opens it. */
    public static Dd unbindable(String name, String why) {
        return new Dd(name, null, null, null, null, "UNBINDABLE", null, why, null, null);
    }

    /** #4891: one entry per DD name, in order: a name coded on several entries is their concatenation. */
    public static List<Dd> concatenated(List<Dd> dds) {
        Map<String, List<Dd>> named = new LinkedHashMap<>();
        for (Dd dd : dds) {
            named.computeIfAbsent(dd.name(), k -> new ArrayList<>()).add(dd);
        }
        return named.values().stream()
                .map(l -> l.size() == 1 ? l.get(0) : new Dd(l.get(0).name(), null, null, null, null,
                        "CONCATENATION", null, null, List.copyOf(l), null))
                .toList();
    }
}
""",
    "DatasetResolver": """package {pkg};

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.stream.Stream;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * Datasets as files (#3622): DSN A.B.C is `<gitgalaxy.datasets.directory>/A.B.C`; a GDG base is a directory
 * of generations G0001V00, G0002V00, ... -- (+1) the next, (0) the current, (-n) n before it. As on z/OS, a relative
 * number is resolved ONCE per job (#8886): the newest generation is read the first time the job names the base, so
 * (+1) is the same generation for the step that writes it and the steps after it, and (0) stays the generation the
 * job started with. `enter(jobId)` (each step does it) starts a new job's snapshot; a caller that never enters one
 * (a service run alone) counts the generations live.
 * A `&&name` temporary is the job's own (#4891): `_TEMP/J<job execution>/&&name`, so no job reads another's. It lives
 * from the step that creates it (allocate) to the step that ends it (endStep), or to the end of the job (endJob); a DD
 * naming it outside that life is refused by name, as are the uses IBM's JCL Reference gives no result for.
 * A generation the job creates is rolled into its group at the end of the job (endJob) as its disposition says: CATLG
 * rolls it in and the group's LIMIT drops the oldest (EMPTY: all of them; NOSCRATCH ones are kept under `_ROLLEDOFF`);
 * DELETE, or NEW with no disposition, deletes it; PASS no later step catalogs is deleted. A step that abended applies
 * DISP's abnormal disposition instead, or the normal one when none is coded. The LIMIT is `define`d from
 * the estate's IDCAMS DEFINE GENERATIONDATAGROUP. What is not modelled is refused by name, never kept: a roll-in with
 * no single LIMIT, a deferred roll-in (KEEP / UNCATLG), deleting a group or any generation but its oldest, an
 * existing generation after an abend, a DD naming a group with no number (GDG ALL) or a generation by its absolute
 * name.
 */
@Component
public class DatasetResolver {

    private record Group(int limit, boolean empty, boolean scratch, boolean conflicting) {}

    private final Map<String, Group> groups = new HashMap<>();  // GDG base DSN -> its catalog entry
    private final Map<Long, Map<Path, String>> made = new ConcurrentHashMap<>();  // job -> generation -> NEW / PASS / CATLG
    private final ThreadLocal<Set<Path>> createdHere = ThreadLocal.withInitial(HashSet::new);  // by this step

    private final Path root;
    private final ThreadLocal<Long> job = new ThreadLocal<>();
    private final ThreadLocal<Map<Path, Integer>> newest = ThreadLocal.withInitial(HashMap::new);
    private final Map<Long, Set<String>> held = new ConcurrentHashMap<>();  // job execution -> temporaries it has
    private final Map<Long, Map<String, Integer>> spools = new ConcurrentHashMap<>();  // job -> DD name -> SYSOUT allocations
    private final ThreadLocal<Set<String>> modCreated = ThreadLocal.withInitial(HashSet::new);  // by this step

    private final ThreadLocal<List<Dd>> running = new ThreadLocal<>();  // the DDs of the step running a program

    public DatasetResolver(@Value("${gitgalaxy.datasets.directory:datasets}") String root) {
        this.root = Path.of(root);
//{GDG_DEFINES}
    }

    /** A GDG base's catalog entry. Two definitions that differ leave the smaller LIMIT, below which neither rolls off. */
    public void define(String base, int limit, boolean empty, boolean scratch) {
        groups.merge(base, new Group(limit, empty, scratch, false), (a, b) -> a.equals(b) ? a
                : new Group(Math.min(a.limit(), b.limit()), a.empty(), a.scratch(), true));
    }

    /** A step of job execution `jobId` is starting: a different job than the last drops the generation snapshot. */
    public void enter(long jobId) {
        if (!Long.valueOf(jobId).equals(job.get())) {
            job.set(jobId);
            newest.get().clear();
        }
    }

    /** A step is about to run a program: its DDs, concatenations as one entry each, also seen by what it CALLs. */
    public List<Dd> bind(List<Dd> dds) {
        List<Dd> step = Dd.concatenated(dds);
        running.set(step);
        return step;
    }

    /** The DDs of the step that is running, else `own` (a program run outside a job). */
    public List<Dd> bound(List<Dd> own) {
        List<Dd> step = running.get();
        return step == null ? own : step;
    }

    public void unbind() {
        running.remove();
    }

    /** A concatenation as a directory of its own holding `.concatenation`, the datasets' paths in the order coded:
     *  DetFiles reads them one after the other, anything else fails to read a directory. */
    private Path concatenation(Dd dd) {
        StringBuilder list = new StringBuilder();
        for (Dd part : dd.parts()) {
            if (part.kind() != null && !"INSTREAM".equals(part.kind())) {
                throw new UnsupportedOperationException(dd.name() + " concatenates "
                        + ("UNBINDABLE".equals(part.kind()) ? part.output() : "a " + part.kind()
                                + " DD: what IBM reads then is not modelled") + " (#4891)");
            }
            Path p = path(part);
            if (!Files.isRegularFile(p)) {
                throw refused(part, "is concatenated and is no dataset that exists: z/OS would not run the step");
            }
            list.append(p).append('\\n');
        }
        try {
            Path dir = temporaries(job.get() == null ? 0L : job.get()).resolve("CONCAT." + dd.name());
            Files.createDirectories(dir);
            Files.writeString(dir.resolve(".concatenation"), list);
            return dir;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** #4891: the datasets of a concatenated DD in the order coded, null for any other path (the reader of what
     *  `concatenation` writes). It is read only. */
    public static List<Path> parts(String dd, String mode, Path p) {
        if (p != null && p.getFileName() != null && p.getFileName().toString().startsWith("SYSOUT." + dd + ".")
                && (mode.equals("INPUT") || mode.equals("I-O"))) {
            throw new UnsupportedOperationException("OPEN " + mode + " of " + dd + ", a SYSOUT DD: IBM refuses a read "
                    + "of a spool, so what the job's own file holds is no claim (#10086)");
        }
        Path list = p == null ? null : p.resolve(".concatenation");
        if (list == null || !Files.isRegularFile(list)) {
            return null;
        }
        if (!mode.equals("INPUT")) {
            throw new UnsupportedOperationException(
                    "OPEN " + mode + " of " + dd + ", a concatenation: it is bound for input only (#4891)");
        }
        try {
            return Files.readAllLines(list, java.nio.charset.StandardCharsets.UTF_8).stream().map(Path::of).toList();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    public Path path(Dd dd) {
        if (dd == null) {
            throw new UnsupportedOperationException("the step binds no dataset to this DD name: it has no such DD, "
                    + "or an in-stream one the facts carry no deck for (#4891, #10086)");
        }
        if ("CONCATENATION".equals(dd.kind())) {
            return concatenation(dd);
        }
        if ("UNBINDABLE".equals(dd.kind())) {
            throw new UnsupportedOperationException(dd.name() + " is " + dd.output() + " (#4891)");
        }
        if ("DUMMY".equals(dd.kind())) {
            return empty(dd);
        }
        if ("INSTREAM".equals(dd.kind())) {
            return instream(dd);
        }
        if ("SYSOUT".equals(dd.kind())) {
            return spool(dd);
        }
        if (dd.dsn() == null) {
            return null;
        }
        if (dd.generation() == null && !temporary(dd) && dd.dsn().indexOf('(') < 0
                && !"DELETE".equals(dd.normalEnd())) {  // a delete of the group is refused at its end, by its own name
            refuseUnnumbered(dd);
        }
        Path base = temporary(dd) && job.get() != null ? ownTemporary(dd.dsn()) : root.resolve(dd.dsn());
        if (dd.generation() == null) {
            return base;
        }
        List<Integer> held = numbers(base);
        if (held.size() > 1 && held.get(held.size() - 1) - held.get(0) > 998) {  // a group holds at most 999
            throw refused(dd, "(" + dd.generation() + ") names a group that wraps past G9999V00 (its numbers span "
                    + "more than 998), and the order its generations were made in is not recorded: not modelled");
        }
        int current = job.get() == null ? latest(base) : newest.get().computeIfAbsent(base, this::latest);
        int relative = relative(dd);
        int g = current + relative;
        if (relative < 0) {  // (-n) is the n-th entry before (0) in the group, whatever numbers it skips
            List<Integer> older = numbers(base).stream().filter(n -> n <= current).toList();
            if (older.size() + relative < 1) {
                throw refused(dd, "(" + dd.generation() + ") names a generation the group does not hold");
            }
            g = older.get(older.size() - 1 + relative);
        }
        if (g > 9999) {
            throw refused(dd, "(" + dd.generation() + ") wraps past G9999V00, which is not modelled");
        }
        return generation(base, Math.max(g, 1));
    }

    /** A name with no relative number that is a generation group (GDG ALL) or one of its generations by absolute
     *  name (`base.GnnnnV00`) is not a flat data set: refused by name, not resolved as one (#4891). */
    private void refuseUnnumbered(Dd dd) {
        String dsn = dd.dsn();
        if (isGroup(dsn)) {
            throw refused(dd, "names a generation group with no generation number (GDG ALL), which is not modelled");
        }
        int dot = dsn.lastIndexOf('.');
        if (dot > 0 && absoluteGeneration(dsn.substring(dot + 1)) && isGroup(dsn.substring(0, dot))) {
            throw refused(dd, "names a generation by its absolute name GnnnnVnn, which is not modelled");
        }
    }

    private boolean isGroup(String dsn) {
        return groups.containsKey(dsn) || !numbers(root.resolve(dsn)).isEmpty();
    }

    private static boolean absoluteGeneration(String q) {
        return q.length() == 8 && q.charAt(0) == 'G' && q.charAt(5) == 'V'
                && q.chars().skip(1).limit(4).allMatch(Character::isDigit)
                && q.chars().skip(6).allMatch(Character::isDigit);
    }

    private static Path generation(Path base, int number) {
        return base.resolve(String.format(Locale.ROOT, "G%04dV00", number));
    }

    private static int relative(Dd dd) {
        return Integer.parseInt(dd.generation().replace("+", ""));
    }

    /** SYSOUT: the spool, a file of the job's own per step that allocates the DD name (`SYSOUT.<dd>.<n>` beside the
     *  DUMMY files, n counting the steps), so an earlier step's output is still there after a later step's DD of the
     *  same name, as IBM's separate SYSOUT data sets are (#10086). Output only: `parts` refuses an OPEN INPUT / I-O
     *  of it by name (IBM refuses that OPEN), so what a reader would see here is no claim. */
    private Path spool(Dd dd) {
        try {
            long id = job.get() == null ? 0L : job.get();
            Path dir = Files.createDirectories(temporaries(id));
            int n = Math.max(1, spools.getOrDefault(id, Map.of()).getOrDefault(dd.name(), 0));
            Path file = dir.resolve("SYSOUT." + dd.name() + "." + n);
            if (!Files.exists(file)) {
                Files.write(file, new byte[0]);
            }
            return file;
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** In-stream data: a file of the job's own holding the records (a read-only data set; a write of it is IBM's
     *  error, and what is written to this copy is no claim). Written afresh each time the DD is resolved. */
    private Path instream(Dd dd) {
        try {
            Path dir = Files.createDirectories(temporaries(job.get() == null ? 0L : job.get()));
            String body = dd.output().isEmpty() ? "" : dd.output() + "\\n";
            return Files.writeString(dir.resolve("INSTREAM." + dd.name() + "." + Integer.toHexString(body.hashCode())), body);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** DUMMY: a read finds end of file and a write is discarded. A file of the job's own, emptied each time the DD
     *  is resolved (never the null device: a copy that replaces its output would replace the device). */
    private Path empty(Dd dd) {
        try {
            Path dir = Files.createDirectories(temporaries(job.get() == null ? 0L : job.get()));
            return Files.write(dir.resolve("DUMMY." + dd.name()), new byte[0]);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** A step that runs is allocating its DDs, in the order coded: a temporary is created (NEW, or MOD when the job
     *  does not have it, which IBM treats as NEW) or received from an earlier step. Anything else is refused. A
     *  created temporary is an empty data set at once, so one no program opens is received empty (#10086). */
    public void allocate(List<Dd> dds) {
        modCreated.get().clear();
        createdHere.get().clear();
        Set<String> spooled = new HashSet<>();
        for (Dd dd : dds) {
            if ("SYSOUT".equals(dd.kind()) && spooled.add(dd.name())) {  // a step's spool is a new, empty data set
                spools.computeIfAbsent(job.get() == null ? 0L : job.get(), k -> new ConcurrentHashMap<>())
                        .merge(dd.name(), 1, Integer::sum);
                delete(spool(dd));
            }
        }
        if (job.get() == null) {
            return;
        }
        Set<String> has = held.computeIfAbsent(job.get(), k -> new HashSet<>());
        for (Dd dd : dds) {
            if (relativeDd(dd)) {
                allocateGeneration(dd);
            }
            if (!temporary(dd)) {
                continue;
            }
            String name = base(dd);
            String end = dd.normalEnd();
            if (end != null && !"PASS".equals(end) && !"DELETE".equals(end)) {
                throw refused(dd, "has the disposition " + end + ": IBM names only PASS or DELETE for a temporary");
            }
            if ("NEW".equals(dd.status())) {
                if (!has.add(name)) {
                    throw refused(dd, "is NEW while the job still has the temporary: IBM gives no result for it");
                }
                createEmpty(dd);
            } else if (!has.contains(name)) {
                if (!"MOD".equals(dd.status())) {
                    throw refused(dd, "is received while the job does not have it: no step that ran created it, "
                            + "or a step has deleted it");
                }
                has.add(name);
                modCreated.get().add(name);
                createEmpty(dd);
            }
        }
    }

    /** The new temporary's file, emptied of anything an earlier run left at its path. Not for a member (a new
     *  partitioned data set has none) or a generation. */
    private void createEmpty(Dd dd) {
        if (dd.generation() != null || !base(dd).equals(dd.dsn())) {
            return;
        }
        try {
            Files.write(path(dd), new byte[0]);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    private static boolean relativeDd(Dd dd) {
        return dd.kind() == null && dd.dsn() != null && dd.generation() != null && !temporary(dd);
    }

    /** A step is creating a generation: refused here, before it runs, when the roll-in at the end of the job could
     *  roll one off and no single LIMIT says which. */
    private void allocateGeneration(Dd dd) {
        Path p = path(dd);
        if (relative(dd) <= 0 || Files.exists(p) || "OLD".equals(dd.status()) || "SHR".equals(dd.status())) {
            return;
        }
        Group group = groups.get(dd.dsn());
        int after = numbers(p.getParent()).size() + 1;
        if (after > 1 && (group == null || group.conflicting() && after > group.limit())) {
            throw refused(dd, "would make " + after + " generations and "
                    + (group == null ? "no IDCAMS DEFINE GENERATIONDATAGROUP gives the group's LIMIT"
                            : "the estate's definitions of the group differ")
                    + ": whether IBM rolls one off is not known");
        }
        try {
            Files.createDirectories(p.getParent());
            Files.write(p, new byte[0]);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        made.computeIfAbsent(job.get(), k -> new LinkedHashMap<>()).put(p, "NEW");
        createdHere.get().add(p);
    }

    /** DISP at the end of a step, for a generation the DD names. */
    private void endGeneration(Dd dd, boolean abended) {
        Path p = path(dd);
        Map<Path, String> mine = made.getOrDefault(job.get(), Map.of());
        String state = mine.get(p);
        String end = dd.endAfter(abended);
        if (state != null && end == null && createdHere.get().contains(p)) {
            end = "DELETE";
        }
        if (end == null || !Files.exists(p) || state == null && !("DELETE".equals(end) || "UNCATLG".equals(end))) {
            return;
        }
        boolean rolled = state == null || "CATLG".equals(state);
        if ("UNCATLG".equals(end) || "KEEP".equals(end) && !rolled) {
            if (state != null) {
                mine.remove(p);
                setAside("_UNRESOLVED", p);
            }
            throw refused(dd, "(" + dd.generation() + ") ends " + end + ": a deferred roll-in or an uncatalogued "
                    + "generation is not modelled");
        }
        if ("DELETE".equals(end)) {
            List<Integer> group = numbers(p.getParent());
            if (state == null && (abended || !generation(p.getParent(), group.get(0)).equals(p))) {
                throw refused(dd, "(" + dd.generation() + ") is deleted: only a normal end's delete of the oldest "
                        + "generation is modelled");
            }
            delete(p);
            if (state != null) {
                mine.remove(p);
            }
        } else if (state != null && !"CATLG".equals(state)) {
            mine.put(p, end);  // CATLG, or PASS until a later step says
        }
    }

    /** The job is over: each generation it created is rolled in, in number order, or goes. */
    private void rollIn(Map<Path, String> mine) {
        Map<Path, List<Path>> active = new HashMap<>();
        for (Path p : mine.keySet().stream().sorted().toList()) {
            Path base = p.getParent();
            List<Path> group = active.computeIfAbsent(base, b -> new ArrayList<>(numbers(b).stream()
                    .map(n -> generation(b, n)).filter(g -> !mine.containsKey(g)).toList()));
            if ("PASS".equals(mine.get(p))) {  // passed and never received: deleted at the end of the job
                delete(p);
            } else if (!"CATLG".equals(mine.get(p))) {  // its step failed before its disposition was applied
                setAside("_UNRESOLVED", p);
            } else {
                Group entry = groups.get(root.relativize(base).toString());
                if (entry != null && entry.empty() && group.size() >= entry.limit()) {
                    group.forEach(old -> rollOff(old, entry));
                    group.clear();
                }
                group.add(p);
                while (entry != null && group.size() > entry.limit()) {
                    rollOff(group.remove(0), entry);
                }
            }
        }
    }

    private void rollOff(Path p, Group entry) {
        if (entry.scratch()) {
            delete(p);
        } else {
            setAside("_ROLLEDOFF", p);
        }
    }

    /** A generation that leaves its group but not the disk. */
    private void setAside(String where, Path p) {
        try {
            if (Files.exists(p)) {
                Path to = root.resolve(where).resolve(root.relativize(p));
                Files.createDirectories(to.getParent());
                Files.move(p, to, StandardCopyOption.REPLACE_EXISTING);
            }
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** The step is over: delete each temporary its DD ends with DELETE (coded, or no disposition on one the step
     *  created). */
    public void endStep(List<Dd> dds) {
        endStep(dds, false);
    }

    /** `endStep`, saying whether the step abended: each generation's disposition is applied too. */
    public void endStep(List<Dd> dds, boolean abended) {
        for (Dd dd : dds) {
            if (job.get() != null && relativeDd(dd)) {
                endGeneration(dd, abended);
            } else if (job.get() != null && dd.kind() == null && dd.dsn() != null && !temporary(dd)
                    && "DELETE".equals(dd.endAfter(abended)) && !numbers(root.resolve(dd.dsn())).isEmpty()) {
                throw refused(dd, "deletes a whole generation data group, which is not modelled");
            }
        }
        for (Dd dd : dds) {
            if (abended && job.get() != null && flatDd(dd) && "DELETE".equals(dd.abnormalEnd())) {
                deleteFlat(dd);  // IBM: DISP's abnormal disposition applies when the step abends
            }
        }
        for (Dd dd : dds) {
            String end = dd.endAfter(abended);
            if (temporary(dd) && ("DELETE".equals(end) || end == null
                    && ("NEW".equals(dd.status()) || modCreated.get().contains(base(dd))))) {
                deleteTemporary(dd);
                if (job.get() != null) {
                    held.getOrDefault(job.get(), new HashSet<>()).remove(base(dd));
                }
            }
        }
    }

    /** A flat data set: a DD naming a dataset that is neither a temporary nor a generation. */
    private static boolean flatDd(Dd dd) {
        return dd.kind() == null && dd.dsn() != null && dd.generation() == null && !temporary(dd);
    }

    /** The abnormal-end DELETE of a flat data set. A member of a partitioned one deletes the whole data set in IBM, and
     *  its other members are separate files here: refused by name, as is a name that is a generation group. */
    private void deleteFlat(Dd dd) {
        if (dd.dsn().indexOf('(') >= 0) {
            throw refused(dd, "deletes a partitioned data set on abend by one member's name, which is not modelled");
        }
        if (!numbers(root.resolve(dd.dsn())).isEmpty()) {
            throw refused(dd, "deletes a whole generation data group, which is not modelled");
        }
        delete(path(dd));
    }

    /** A temporary ends as the whole data set: a partitioned one's members are separate files here, and deleting it
     *  by one member's name deletes every member (and the data set's own file), never another data set's (#10086). */
    private void deleteTemporary(Dd dd) {
        Path p = path(dd);
        delete(p);
        Path dir = p.getParent();
        String prefix = base(dd) + "(";
        if (dir == null || !Files.isDirectory(dir)) {
            return;
        }
        try (Stream<Path> all = Files.list(dir)) {
            all.filter(f -> f.getFileName().toString().startsWith(prefix)).forEach(DatasetResolver::delete);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** The job execution is over: every temporary it still holds is deleted. */
    public void endJob(long jobId) {
        held.remove(jobId);
        spools.remove(jobId);
        Map<Path, String> mine = made.remove(jobId);
        if (mine != null) {
            rollIn(mine);
        }
        Path dir = temporaries(jobId);
        if (!Files.isDirectory(dir)) {
            return;
        }
        try (Stream<Path> all = Files.walk(dir)) {
            all.sorted(Comparator.reverseOrder()).forEach(DatasetResolver::delete);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    private static boolean temporary(Dd dd) {
        return dd.dsn() != null && dd.dsn().startsWith("&&");
    }

    /** The temporary a DD names: a member lives as long as its data set. */
    private static String base(Dd dd) {
        int member = dd.dsn().indexOf('(');
        return member < 0 ? dd.dsn() : dd.dsn().substring(0, member);
    }

    private static UnsupportedOperationException refused(Dd dd, String why) {
        return new UnsupportedOperationException(dd.name() + " (DSN=" + dd.dsn() + ") " + why + " (#4891)");
    }

    /** This job's file for a temporary, its directory there: a step opens it as it would any dataset. */
    private Path ownTemporary(String dsn) {
        try {
            return Files.createDirectories(temporaries(job.get())).resolve(dsn);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    private Path temporaries(long jobId) {
        return root.resolve("_TEMP").resolve("J" + jobId);
    }

    private static void delete(Path p) {
        try {
            Files.deleteIfExists(p);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    private int latest(Path gdg) {
        List<Integer> all = numbers(gdg);
        return all.isEmpty() ? 0 : all.get(all.size() - 1);
    }

    /** The generation numbers in a GDG base, oldest first. */
    private List<Integer> numbers(Path gdg) {
        if (!Files.isDirectory(gdg)) {
            return List.of();
        }
        try (Stream<Path> gens = Files.list(gdg)) {
            return gens.map(p -> p.getFileName().toString()).filter(n -> n.matches("G\\\\d{4}V00"))
                    .map(n -> Integer.parseInt(n.substring(1, 5))).sorted().toList();
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
""",
    "JclConditions": """package {pkg};

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * JCL step conditions (#3622), against the return codes of the steps before.
 *   COND=(code,op[,step]),... bypasses the step when ANY test holds: `code op RC` for the named step,
 *   else for every step before (COND=(4,LT): bypass if 4 < some RC). A step that abended has no return code
 *   (its tests are false) and is recorded with its completion code (#8886): after it a step is bypassed unless
 *   its COND names EVEN or ONLY, or its IF names ABEND / ABENDCC (startsAfterAbend, IBM's default). ONLY
 *   bypasses while no step has abended.
 *   IF (expression) THEN: RC, step.RC, relational operators, AND / & / OR / | / NOT / \\u00ac; RC alone is the
 *   highest return code so far. step.RUN is true when the step ran (a return code or an abend); ABEND is true
 *   once any step abended, step.ABEND once that step did, step.ABENDCC = code when its completion code is
 *   `code` (false for a step that did not abend). A bare ABEND or step.RUN means `= TRUE`. A step.RC, step.ABEND
 *   or step.ABENDCC relation on a step that did not execute is false. Text the engine refuses (jcl_flow's
 *   flow_refusal) never reaches this class: such a job's steps fail by name. Called directly, `holds` refuses
 *   (IllegalArgumentException) the same text (#10025): a character or operator IBM's table does not have (so ^=
 *   and !=; == and <> are the engine's extras), an unknown keyword, RC against anything but 0 through 4095, ABEND
 *   / RUN against anything but TRUE / FALSE with = / NE, RUN with no stepname, ABENDCC with any operator but
 *   = / NE or any value but Sxxx (3 hex) or Uxxxx (4 digits), AND and OR mixed without parentheses (one priority
 *   in IBM's table), an unclosed parenthesis, a relation that ends early, and text left after the expression.
 */
public final class JclConditions {

    private static final Pattern TEST = Pattern.compile("(\\\\d+)\\\\s*,\\\\s*(GT|GE|EQ|LT|LE|NE)\\\\s*(?:,\\\\s*([A-Z0-9#@$.]+))?");

    private static final Pattern ONLY = Pattern.compile("(?<![A-Z0-9#@$])ONLY(?![A-Z0-9#@$])");

    private static final Pattern EVEN = Pattern.compile("(?<![A-Z0-9#@$])EVEN(?![A-Z0-9#@$])");

    private static final Pattern NAMES_ABEND = Pattern.compile(
            "(?<![A-Z0-9#@$])(?:[A-Z0-9#@$]+\\\\.)*ABEND(?:CC)?(?![A-Z0-9#@$])");

    /** An IF expression's tokens, as jcl_flow's `_TOKEN` reads them. */
    private static final Pattern TOKEN = Pattern.compile("\\\\s*(\\\\(|\\\\)|\\\\||&|\\u00ac[=<>]|\\u00ac|<>|>=|<=|==|=|<|>"
            + "|[A-Za-z0-9@#$.]+)");

    private static final Set<String> EQUAL = Set.of("=", "==", "EQ");

    private static final Set<String> NOT_EQUAL = Set.of("NE", "\\u00ac=", "<>");

    private static final Set<String> ORDERING = Set.of("GT", ">", "GE", ">=", "LT", "<", "LE", "<=", "NG", "NL",
            "\\u00ac>", "\\u00ac<");

    private JclConditions() {
    }

    public static boolean bypass(String cond, Map<String, Integer> rcs) {
        if (cond == null || rcs.isEmpty()) {
            return false;
        }
        String upper = cond.toUpperCase(Locale.ROOT);
        if (ONLY.matcher(upper).find()) {
            return true;
        }
        return testsHold(upper, rcs);
    }

    /** Whether any `code op RC` test of a COND (upper case) holds; a step with no return code (bypassed, abended) tests false. */
    private static boolean testsHold(String upper, Map<String, Integer> rcs) {
        Matcher m = TEST.matcher(upper);
        while (m.find()) {
            int code = Integer.parseInt(m.group(1));
            String op = m.group(2);
            if (m.group(3) != null) {
                Integer rc = rcs.get(m.group(3));
                if (rc != null && compare(code, op, rc)) {
                    return true;
                }
            } else {
                for (int rc : rcs.values()) {
                    if (compare(code, op, rc)) {
                        return true;
                    }
                }
            }
        }
        return false;
    }

    /**
     * Whether a step starts once some step has abended (`abends`: step -> completion code, in order). IBM's default
     * is to bypass it; a COND naming EVEN or ONLY, or an IF naming ABEND / ABENDCC, lifts that default, and the
     * step's own IF, JOB COND and COND tests still decide (jcl_flow's `_starts`, the engine's reading, is the twin).
     */
    public static boolean startsAfterAbend(String jobCond, String cond, String ifCond, Map<String, Integer> rcs,
            Map<String, String> abends) {
        boolean inIf = ifCond != null && !ifCond.isBlank();
        if (inIf && (!NAMES_ABEND.matcher(ifCond.toUpperCase(Locale.ROOT)).find() || !holds(ifCond, rcs, abends))) {
            return false;
        }
        return liftsAbendDefault(jobCond, cond, inIf, rcs);
    }

    /**
     * Whether a step the abend default would bypass starts: EVEN / ONLY or an IF lifts it, and the step's JOB COND
     * and COND tests still decide.
     */
    private static boolean liftsAbendDefault(String jobCond, String cond, boolean inIf, Map<String, Integer> rcs) {
        String upper = cond == null ? "" : cond.toUpperCase(Locale.ROOT);
        if (!(EVEN.matcher(upper).find() || ONLY.matcher(upper).find()) && !inIf) {
            return false;
        }
        return !(jobCond != null && testsHold(jobCond.toUpperCase(Locale.ROOT), rcs)) && !testsHold(upper, rcs);
    }

    /**
     * Whether a step is bypassed. `chain` (null: the flat `ifCond`) holds the IF constructs the step sits in, outermost
     * first, {line of the IF, its condition, "true" in its ELSE clause}: IBM fixes a construct's result when it is first
     * evaluated and does not re-evaluate it for its later steps (JCL Reference, IF/THEN/ELSE Example 9), so `frozen`
     * (IF line -> result, kept per job) holds the results. jcl_flow's `_starts` is the engine's twin.
     */
    public static boolean bypassed(String jobCond, String cond, String ifCond, String[][] chain,
            Map<String, Integer> rcs, Map<String, String> abends, Map<String, Boolean> frozen) {
        if (chain == null || chain.length == 0) {
            return !abends.isEmpty() ? !startsAfterAbend(jobCond, cond, ifCond, rcs, abends)
                    : bypass(jobCond, rcs) || bypass(cond, rcs) || !holds(ifCond, rcs);
        }
        StringBuilder names = new StringBuilder();
        for (String[] c : chain) {
            names.append(c[1]).append(' ');
        }
        for (String[] c : chain) {
            Boolean done = frozen.get(c[0]);
            if (done == null) {
                if (!abends.isEmpty() && !NAMES_ABEND.matcher(names.toString().toUpperCase(Locale.ROOT)).find()) {
                    return true;
                }
                done = holds(c[1], rcs, abends);
                frozen.put(c[0], done);
            }
            if (done == Boolean.parseBoolean(c[2])) {
                return true;
            }
        }
        return abends.isEmpty() ? bypass(jobCond, rcs) || bypass(cond, rcs)
                : !liftsAbendDefault(jobCond, cond, true, rcs);
    }

    static boolean compare(int left, String op, int right) {
        return switch (op) {
            case "GT", ">" -> left > right;
            case "GE", ">=", "NL", "\\u00ac<" -> left >= right;  // NL: not less than
            case "EQ", "=", "==" -> left == right;
            case "LT", "<" -> left < right;
            case "LE", "<=", "NG", "\\u00ac>" -> left <= right;  // NG: not greater than
            case "NE", "\\u00ac=", "<>" -> left != right;
            default -> throw new IllegalArgumentException("unknown operator " + op);
        };
    }

    /** Whether an IF expression holds (true when there is none). */
    public static boolean holds(String expression, Map<String, Integer> rcs) {
        return holds(expression, rcs, Map.of());
    }

    /** `holds`, with the steps that abended and their completion codes. */
    public static boolean holds(String expression, Map<String, Integer> rcs, Map<String, String> abends) {
        if (expression == null || expression.isBlank()) {
            return true;
        }
        return new Parser(tokens(expression), rcs, abends).whole();
    }

    /** Every character belongs to a token, or the expression is refused. */
    private static List<String> tokens(String text) {
        String stripped = text.strip();
        Matcher m = TOKEN.matcher(stripped);
        List<String> out = new ArrayList<>();
        for (int pos = 0; pos < stripped.length(); pos = m.end()) {
            if (!m.region(pos, stripped.length()).lookingAt()) {
                throw refused("IF expression not understood: " + text);
            }
            out.add(m.group(1).toUpperCase(Locale.ROOT));
        }
        return out;
    }

    private static IllegalArgumentException refused(String why) {
        return new IllegalArgumentException(why);
    }

    /** jcl_flow's `_walk_if` and `_check_relation` are the twin: every relation is read and checked. */
    private static final class Parser {
        private final List<String> t;
        private final Map<String, Integer> rcs;
        private final Map<String, String> abends;
        private int i;

        Parser(List<String> t, Map<String, Integer> rcs, Map<String, String> abends) {
            this.t = t;
            this.rcs = rcs;
            this.abends = abends;
        }

        boolean whole() {
            boolean v = chain();
            if (i != t.size()) {
                throw refused("IF expression not understood: " + String.join(" ", t));
            }
            return v;
        }

        private String peek() {
            return i < t.size() ? t.get(i) : "";
        }

        private String take() {
            if (i >= t.size()) {
                throw refused("IF expression ends early: " + String.join(" ", t));
            }
            return t.get(i++);
        }

        private static boolean isAnd(String token) {
            return token.equals("AND") || token.equals("&");
        }

        private static boolean isOr(String token) {
            return token.equals("OR") || token.equals("|");
        }

        private boolean chain() {
            boolean all = primary();
            boolean any = all;
            boolean and = false;
            boolean or = false;
            while (isAnd(peek()) || isOr(peek())) {
                if (isAnd(take())) {
                    and = true;
                } else {
                    or = true;
                }
                boolean v = primary();
                all &= v;
                any |= v;
            }
            if (and && or) {
                throw refused("AND and OR mixed in one IF without parentheses: IBM gives them one priority");
            }
            return or ? any : all;
        }

        private boolean primary() {
            String token = take();
            if (token.equals("NOT") || token.equals("\\u00ac")) {
                return !primary();
            }
            if (token.equals("(")) {
                boolean v = chain();
                if (!take().equals(")")) {
                    throw refused("IF parenthesis not closed: " + String.join(" ", t));
                }
                return v;
            }
            return relation(token);
        }

        private boolean relation(String left) {
            int dot = left.lastIndexOf('.');
            String step = dot < 0 ? "" : left.substring(0, dot);
            String key = left.substring(dot + 1);
            boolean flag = key.equals("ABEND") || key.equals("RUN");
            String next = peek();
            String op = "=";
            String want = "TRUE";
            // IF ABEND THEN and IF stepname.RUN THEN mean "= TRUE"
            if (!(flag && (next.isEmpty() || next.equals(")") || isAnd(next) || isOr(next)))) {
                op = take();
                if (!(EQUAL.contains(op) || NOT_EQUAL.contains(op) || ORDERING.contains(op))) {
                    throw refused("IF operator not understood: " + left + " " + op);
                }
                want = take();
            }
            String text = left + " " + op + " " + want;
            if (key.equals("RC")) {
                return returnCode(step, op, want, text);
            }
            if (flag) {
                return flag(step, key, op, want, text);
            }
            if (key.equals("ABENDCC")) {
                return abendCode(step, op, want);
            }
            throw refused("IF relation not understood: " + text);
        }

        private boolean returnCode(String step, String op, String want, String text) {
            if (!want.matches("0*[0-9]{1,4}") || Integer.parseInt(want) > 4095) {
                throw refused("RC is compared with a number from 0 through 4095: " + text);
            }
            int right = Integer.parseInt(want);
            if (step.isEmpty()) {
                return compare(rcs.values().stream().mapToInt(Integer::intValue).max().orElse(0), op, right);
            }
            Integer rc = rcs.get(step);  // none: the step abended or did not execute, so the relation is false
            return rc != null && compare(rc, op, right);
        }

        private boolean flag(String step, String key, String op, String want, String text) {
            if (!(want.equals("TRUE") || want.equals("FALSE")) || ORDERING.contains(op)) {
                throw refused(key + " is tested against TRUE or FALSE with = / NE: " + text);
            }
            if (key.equals("RUN") && step.isEmpty()) {
                throw refused("RUN needs a stepname");
            }
            boolean truth = want.equals("TRUE") == EQUAL.contains(op);
            boolean ran = rcs.containsKey(step) || abends.containsKey(step);
            if (key.equals("RUN")) {
                return ran == truth;
            }
            if (step.isEmpty()) {
                return !abends.isEmpty() == truth;
            }
            return ran && abends.containsKey(step) == truth;  // a step that did not execute: the relation is false
        }

        /** `[step.]ABENDCC = code` (or NE): the step's completion code, else the latest abend's; none abended is false. */
        private boolean abendCode(String step, String op, String want) {
            if (ORDERING.contains(op) || !want.matches("S[0-9A-F]{3}|U[0-9]{4}")) {
                throw refused("ABENDCC takes = / NE and Sxxx or Uxxxx, not " + op + " " + want);
            }
            String have = step.isEmpty() ? abends.values().stream().reduce((a, b) -> b).orElse(null) : abends.get(step);
            return have != null && EQUAL.contains(op) == have.equals(want);
        }
    }
}
""",
    "JclSteps": """package {pkg};

import java.io.IOException;
import java.io.OutputStream;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
//{IDCAMS_IMPORT}
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.function.ToIntFunction;
import __BASE__.cobolrt.job.Idcams;
//{/IDCAMS_IMPORT}
//{DB2_IMPORT}
import java.sql.Connection;
import java.sql.SQLException;
import javax.sql.DataSource;
import org.springframework.beans.factory.annotation.Autowired;
//{/DB2_IMPORT}
//{SUBMIT_IMPORT}
import java.nio.charset.Charset;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Autowired;
//{/SUBMIT_IMPORT}
//{DSNTIAUL_IMPORT}
import java.nio.charset.Charset;
import java.nio.charset.CharsetEncoder;
import __BASE__.cobolrt.job.Dsntiaul;
//{/DSNTIAUL_IMPORT}
//{DSNTEP2_IMPORT}
import __BASE__.cobolrt.job.Dsntep2;
//{/DSNTEP2_IMPORT}
//{DSNTIAD_IMPORT}
import __BASE__.cobolrt.job.Dsntiad;
//{/DSNTIAD_IMPORT}
//{IEB_IMPORT}
import __BASE__.cobolrt.job.IebUtil;
//{/IEB_IMPORT}
//{TXT2PDF_IMPORT}
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.Arrays;
import __BASE__.cobolrt.job.Txt2pdf;
//{/TXT2PDF_IMPORT}
//{FTP_IMPORT}
import java.nio.charset.Charset;
import java.util.ArrayList;
import java.util.Arrays;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.core.env.Environment;
import __BASE__.cobolrt.job.FtpSend;
//{/FTP_IMPORT}
import java.util.function.IntSupplier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.batch.core.BatchStatus;
import org.springframework.batch.core.ExitStatus;
import org.springframework.batch.core.JobExecution;
import org.springframework.batch.core.JobExecutionListener;
import org.springframework.batch.core.step.tasklet.Tasklet;
import org.springframework.batch.item.ExecutionContext;
import org.springframework.batch.repeat.RepeatStatus;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * The tasklets of the generated JCL jobs (#3622). Each step first checks the job's and its own COND= and
 * its IF against the return codes so far (the job's ExecutionContext, `jcl.rc`); a bypassed step records
 * no return code, as JCL does. The exit status is `RC=n` or `BYPASSED`.
 */
@Component
public class JclSteps {

    private static final Logger LOG = LoggerFactory.getLogger(JclSteps.class);
    private final DatasetResolver datasets;
    private final boolean skipUnimplemented;
    private final Map<String, String[][]> ifChains = new ConcurrentHashMap<>();
    private final ThreadLocal<List<Dd>> allocating = new ThreadLocal<>();
//{IDCAMS_IMPORT}
    private final Map<Long, Map<String, Idcams.Entry>> catalogs = new ConcurrentHashMap<>();
//{/IDCAMS_IMPORT}

//{DB2_IMPORT}
    @Autowired
    private DataSource database;  // #10497, #11321: injected only where a Db2 sample program is run
//{/DB2_IMPORT}
//{FTP_IMPORT}
    @Autowired
    private Environment environment;  // X89: an FTP step's logon, never in the generated code
//{/FTP_IMPORT}
//{SUBMIT_IMPORT}
    private static final Pattern JOB_CARD = Pattern.compile("//([A-Z@#$][A-Z0-9@#$]{0,7}) +JOB(?: .*)?");
    private final Map<Long, String> submitted = new ConcurrentHashMap<>();
    private final ThreadLocal<Long> submitting = new ThreadLocal<>();
    @Autowired
    private ObjectProvider<JclJobLauncher> submitter;  // #11323: asked for late, as the launcher takes every job

//{/SUBMIT_IMPORT}

    public JclSteps(DatasetResolver datasets,
            @Value("${gitgalaxy.batch.skip-unimplemented:false}") boolean skipUnimplemented) {
        this.datasets = datasets;
        this.skipUnimplemented = skipUnimplemented;
    }

    /** The IF constructs a step sits in, outermost first: {line of the IF, its condition, "true" in its ELSE clause}. */
    public void ifChain(String job, String jcl, String[][] chain) {
        ifChains.put(job + "/" + jcl, chain);
    }

    /** A step running a program of the estate: its service's runBatch, whose result is RETURN-CODE. */
    public Tasklet program(String name, String jcl, String jobCond, String cond, String ifCond, IntSupplier run) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            try {
                return run.getAsInt();
            } finally {
                datasets.unbind();
            }
        });
    }

    /** The running step's DDs for the program it runs (and those it CALLs): concatenations as one entry each. */
    public List<Dd> bind(List<Dd> dds) {
        return datasets.bind(dds);
    }

    /** IEFBR14: does nothing; its DDs' DISP creates (NEW, or MOD when missing) or deletes (normal-end DELETE)
     *  the datasets. */
    public Tasklet iefbr14(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            requireExisting(dds);
            dispose(dds);
            return 0;
        });
    }

    /** What allocation and the normal-end dispositions do to the data sets of a step that writes nothing. */
    private void dispose(List<Dd> dds) {
        for (Dd dd : dds) {
            if (dd.dsn() == null) {  // DUMMY / SYSOUT: nothing is created or deleted
                continue;
            }
            Path p = datasets.path(dd);
            try {
                if ("DELETE".equals(dd.normalEnd())) {
                    Files.deleteIfExists(p);
                } else if (("NEW".equals(dd.status()) || "MOD".equals(dd.status())) && !Files.exists(p)) {
                    Files.createDirectories(p.getParent() == null ? Path.of(".") : p.getParent());
                    Files.createFile(p);
                }
                if (newWithoutDisposition(dd)) {  // #4891: created, then deleted at the step's normal end
                    Files.deleteIfExists(p);
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        }
    }

    /** Allocation comes before the step runs: one absent OLD / SHR data set fails the whole step (#4891). */
    private void requireExisting(List<Dd> dds) {
        for (Dd dd : dds) {
            if (absentExisting(dd)) {
                throw new UnsupportedOperationException(dd.name() + " (DSN=" + dd.dsn() + ") is DISP=" + dd.status()
                        + " but no such data set exists: IBM fails the allocation (IEF212I DATA SET NOT FOUND) and "
                        + "the step is not run; not modelled as a plain RC=0 step (#4891)");
            }
        }
    }

    /** z/OS MVS JCL Reference, DD DISP: OLD / SHR name a data set that already exists. A flat one missing from the
     *  datasets directory cannot be located. A temporary, a generation and a member are left to their own paths. */
    private boolean absentExisting(Dd dd) {
        return ("OLD".equals(dd.status()) || "SHR".equals(dd.status())) && dd.kind() == null && dd.dsn() != null
                && dd.generation() == null && !dd.dsn().startsWith("&&") && dd.dsn().indexOf('(') < 0
                && !Files.exists(datasets.path(dd));
    }

    /** z/OS MVS JCL Reference, DD DISP: a NEW data set with no normal-end disposition coded ends DELETE. A flat data
     *  set only: a temporary and a generation are ended by the resolver's `endStep`. */
    private static boolean newWithoutDisposition(Dd dd) {
        return "NEW".equals(dd.status()) && dd.normalEnd() == null && dd.generation() == null
                && dd.kind() == null && dd.dsn() != null && !dd.dsn().startsWith("&&");
    }

    /** #4891: a flat data set whose DD codes DELETE for the normal end: IEBGENER / IDCAMS delete it when the step ends
     *  (the step's own disposition, as IEFBR14 applies it). A member name is refused by name: IBM deletes the whole
     *  partitioned data set, whose other members are separate files here. */
    private static boolean flatDeletedAtEnd(Dd dd) {
        if (!"DELETE".equals(dd.normalEnd()) || dd.kind() != null || dd.dsn() == null || dd.generation() != null
                || dd.dsn().startsWith("&&")) {
            return false;
        }
        if (dd.dsn().indexOf('(') >= 0) {
            throw new UnsupportedOperationException(dd.name() + " (DSN=" + dd.dsn() + ") is deleted at the step's end "
                    + "by one member's name, which deletes a partitioned data set: not modelled (#4891)");
        }
        return true;
    }

//{IEB_METHOD}
    /** IEBUPDTE PARM=NEW (ASSUMED, register X97): each member `./ ADD` names, as its 80-byte cards, in a file beside
     *  the library's; the library itself is an empty file, so a later step finds it. RC 0. */
    public Tasklet iebupdte(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            java.util.List<java.util.Map.Entry<String, String>> members) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            Path library = datasets.path(iebDd(dds, "SYSUT2"));
            try {
                Files.createDirectories(library.toAbsolutePath().getParent());
                Files.write(library, new byte[0]);
                for (java.util.Map.Entry<String, String> member : members) {
                    Files.writeString(member(library, member.getKey()), member.getValue(), iebCharset());
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            return 0;
        });
    }

    /** IEBPTPCH PRINT TYPORG=PO of the named members to SYSUT2's SYSOUT (ASSUMED, register X97). RC 0. */
    public Tasklet iebptpch(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            java.util.List<String> members, int length) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            requireExisting(dds);
            Path library = datasets.path(iebDd(dds, "SYSUT1"));
            try {
                Files.write(datasets.path(iebDd(dds, "SYSUT2")), IebUtil.print(
                        members.stream().map(m -> member(library, m)).toList(), length, iebCharset()));
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            return 0;
        });
    }

    /** IEBCOMPR of two sequential data sets (ASSUMED, register X97): RC 0 equal, 8 unequal. */
    public Tasklet iebcompr(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            int lrecl) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            requireExisting(dds);
            try {
                int at = IebUtil.firstDifference(datasets.path(iebDd(dds, "SYSUT1")),
                        datasets.path(iebDd(dds, "SYSUT2")), lrecl, iebCharset());
                return at == 0 ? 0 : 8;
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        });
    }

    /** IEBCOPY of partitioned data sets (ASSUMED, register X93): RC 0. A copy whose input library is not among the
     *  datasets writes nothing and logs `absent`. */
    public Tasklet iebcopy(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            java.util.List<IebUtil.Copy> copies, String absent) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            try {
                for (IebUtil.Copy c : copies) {
                    if (!IebUtil.copy(datasets.path(iebDd(dds, c.indd())), datasets.path(iebDd(dds, c.outdd())),
                            c.select(), c.exclude())) {
                        LOG.warn("{} ended RC=0: {}", jcl, absent);
                    }
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            return 0;
        });
    }

    private static Dd iebDd(List<Dd> dds, String ddname) {
        return dds.stream().filter(d -> d.name().equals(ddname)).findFirst().orElseThrow();
    }

    private static Path member(Path library, String member) {
        return library.resolveSibling(library.getFileName() + "(" + member + ")");
    }

    private static java.nio.charset.Charset iebCharset() {
        return java.nio.charset.Charset.forName(System.getProperty("gitgalaxy.data.charset", "{record_charset}"));
    }
//{/IEB_METHOD}
//{SUBMIT_METHOD}
    /**
     * IEBGENER with SYSUT2 on the internal reader (#11323): SYSUT1, one member of a JCL library, is submitted as job
     * `job`, which is the generated job `spring`. The cards are read when the step runs and must be the one job the
     * member held when this was generated, by name (its text is not compared: the generated job is that member's
     * migration). JES control statements and a JOB card that keeps the job from running are refused. The job runs when
     * this job has ended; what it does is no part of this job's result, as under JES.
     */
    public Tasklet submit(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds, String job,
            String spring) {
        Tasklet step = guarded(jcl, jobCond, cond, ifCond, () -> {
            requireExisting(dds);
            Dd source = dds.stream().filter(d -> d.name().equals("SYSUT1")).findFirst().orElseThrow();
            String text;
            try {
                text = Files.readString(datasets.path(source),
                        Charset.forName(System.getProperty("gitgalaxy.data.charset", "{record_charset}")));
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            // a library member is 80-byte records with no line ending; a text upload of it has one line per record
            String[] cards = text.indexOf('\\n') >= 0 ? text.split("\\r?\\n") : text.split("(?<=\\\\G.{80})");
            checkSubmitted(source.dsn(), cards, job);
            submitted.put(submitting.get(), spring);
            return 0;
        });
        return (contribution, chunk) -> {
            submitting.set(chunk.getStepContext().getStepExecution().getJobExecutionId());
            try {
                return step.execute(contribution, chunk);
            } finally {
                submitting.remove();
            }
        };
    }

    private static void checkSubmitted(String dsn, String[] cards, String job) {
        for (int i = 0; i < cards.length; i++) {
            String card = cards[i].stripTrailing();
            Matcher m = JOB_CARD.matcher(card);
            String why = null;
            if (i == 0 && !(m.matches() && m.group(1).equals(job))) {
                why = "does not start with the JOB card of " + job + ", the job generated from it";
            } else if (i > 0 && m.matches()) {
                why = "holds more than one job";
            } else if (card.startsWith("/*") && card.length() > 2) {
                why = "holds the JES control statement " + card;
            } else if (card.startsWith("//") && !card.startsWith("//*") && card.matches(".*\\\\b(TYPRUN|RESTART)=.*")) {
                why = "codes TYPRUN or RESTART";
            }
            if (why != null) {
                throw new UnsupportedOperationException(dsn + " " + why + ": not submitted (#11323)");
            }
        }
    }

//{/SUBMIT_METHOD}
    /** IEBGENER / ICEGENER: copies SYSUT1 to SYSUT2. */
    public Tasklet copy(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds) {
        return copy(name, jcl, jobCond, cond, ifCond, dds, "SYSUT1", "SYSUT2");
    }

    /** IDCAMS REPRO INFILE(inDd) OUTFILE(outDd): copies the input data set's records to the output. A concatenated
     *  input is read whole, its datasets in the order coded (#4891). A DUMMY input is at end of data at once, so
     *  the output is left empty. A DISP=MOD output keeps its records and gets the input's after them, and is
     *  created when missing (#10086). Refused with MOD: a member that already exists (IBM ends the job), and an
     *  output that is also an input. */
    public Tasklet copy(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            String inDd, String outDd) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            requireExisting(dds);
            List<Path> in = dds.stream()
                    .filter(d -> d.name().equals(inDd)  // UNBINDABLE stays in: path() refuses it by name
                            && (d.dsn() != null || "DUMMY".equals(d.kind()) || "UNBINDABLE".equals(d.kind())
                                    || "INSTREAM".equals(d.kind())))
                    .map(d -> "INSTREAM".equals(d.kind()) ? cardImages(datasets.path(d)) : datasets.path(d))
                    .toList();
            Dd target = dds.stream()
                    .filter(d -> d.name().equals(outDd) && (d.dsn() != null || "SYSOUT".equals(d.kind())
                            || "UNBINDABLE".equals(d.kind())))  // path() refuses it by name
                    .findFirst()
                    .orElse(null);
            Path out = target == null ? null : datasets.path(target);
            if (in.isEmpty() || out == null) {
                LOG.warn("{}: {} / {} is not a dataset (in-stream, SYSOUT or DUMMY): nothing copied", jcl, inDd, outDd);
                return 0;
            }
            boolean mod = "MOD".equals(target.status());
            try {
                if (mod && target.dsn().contains("(") && Files.exists(out)) {
                    throw new UnsupportedOperationException(outDd + " (DSN=" + target.dsn() + ") is DISP=MOD on a "
                            + "member that already exists: IBM ends the job (#10086)");
                }
                if (mod && Files.exists(out)) {
                    for (Path p : in) {
                        if (Files.isSameFile(p, out)) {
                            throw new UnsupportedOperationException(outDd + " (DSN=" + target.dsn() + ") is DISP=MOD "
                                    + "and also an input: appending a data set to itself is not modelled (#10086)");
                        }
                    }
                }
                Files.createDirectories(out.getParent() == null ? Path.of(".") : out.getParent());
                if (in.size() == 1 && !mod) {
                    Files.copy(in.get(0), out, StandardCopyOption.REPLACE_EXISTING);
                } else {  // into a new file first: the output may be one of the inputs, or an input may be missing
                    Path joined = Files.createTempFile(out.toAbsolutePath().getParent(), "concat", null);
                    try (OutputStream o = Files.newOutputStream(joined)) {
                        for (Path p : in) {
                            Files.copy(p, o);
                        }
                    }
                    if (mod) {
                        try (OutputStream o = Files.newOutputStream(out, StandardOpenOption.CREATE,
                                StandardOpenOption.APPEND)) {
                            Files.copy(joined, o);
                        }
                        Files.delete(joined);
                    } else {
                        Files.move(joined, out, StandardCopyOption.REPLACE_EXISTING);
                    }
                }
                if (newWithoutDisposition(target)) {  // #4891: the output is deleted again at the step's normal end
                    Files.deleteIfExists(out);
                } else if (flatDeletedAtEnd(target)) {
                    Files.deleteIfExists(out);
                }
                for (Dd d : dds) {  // an input coded DISP=(OLD,DELETE) is deleted once the copy has read it
                    if (d.name().equals(inDd) && d != target && flatDeletedAtEnd(d)) {
                        Files.deleteIfExists(datasets.path(d));
                    }
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            return 0;
        });
    }

    /** #10492: in-stream cards (each padded to 80 by the generator) as the fixed records a copy of them writes. */
    private static Path cardImages(Path lines) {
        try {
            String text = Files.readString(lines);
            return Files.writeString(lines.resolveSibling(lines.getFileName() + ".F"), text.replace("\\n", ""));
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

//{IDCAMS_METHOD}
    /** #10492: data sets IEBGENER fills from in-stream cards: fixed 80-byte records with no line ending. */
    private static final java.util.Set<String> CARD_DATASETS = java.util.Set.of(/*{card_datasets}*/);

    /** #12139: data sets whose DD statements state one fixed LRECL, with it. */
    private static final Map<String, Integer> FIXED_LENGTHS = Map.ofEntries(/*{fixed_lengths}*/);

    /**
     * An IDCAMS step the det model runs (#8886): the commands of `deck` against the catalog the job's earlier IDCAMS
     * steps left (kept per job execution) and this step's DDs, then the step's return code is MAXCC. A DD naming a
     * cluster of the catalog is a VSAM DD; any other DD with a dataset is a sequential file of lines, one record each,
     * padded to the longest line (80 for an empty one). A file of a data set with a stated fixed LRECL
     * that holds no line ending is records of that length instead, and one the deck writes that is not there yet or is
     * empty is written that way too, as a program reads it (#12139). A sequential dataset the deck changed is written back. A
     * command or operand the model does not cover fails the step by name (Idcams.Refused), never a silent success.
     */
    public Tasklet idcams(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            String deck) {
        return idcams(name, jcl, jobCond, cond, ifCond, dds, deck, "");
    }

    /**
     * A catalogued KSDS whose dataset file the resolver finds (a cluster another job loaded) holds that file's records:
     * fixed-length ones (RECORDSIZE avg = max), cut at that length and kept in key order. A cluster with no such file
     * stays empty; a file that is not a whole number of records is refused by name, never truncated.
     */
    private void loadClusterFiles(String jcl, Map<String, Idcams.Entry> catalog) {
        for (Idcams.Entry e : catalog.values()) {
            if (!(e instanceof Idcams.Cluster c) || c.avg != c.max || c.avg <= 0) {
                continue;
            }
            Path p = datasets.path(new Dd(c.name, c.name, null, null, null));
            if (p == null || !Files.isRegularFile(p)) {
                continue;
            }
            try {
                byte[] all = Files.readAllBytes(p);
                if (all.length % c.avg != 0) {
                    throw new UnsupportedOperationException(jcl + " IDCAMS catalog seed: " + c.name + " dataset holds "
                        + all.length + " bytes, not a whole number of RECORDSIZE " + c.avg + " records");
                }
                List<byte[]> recs = new ArrayList<>();
                for (int i = 0; i < all.length; i += c.avg) {
                    recs.add(java.util.Arrays.copyOfRange(all, i, i + c.avg));
                }
                if (c.indexed) {
                    java.util.function.Function<byte[], byte[]> key =
                        r -> java.util.Arrays.copyOfRange(r, c.keyOff, c.keyOff + c.keyLen);
                    java.util.Comparator<byte[]> order = Idcams.keyOrder(recs.stream().map(key).toList());
                    recs.sort((a, b) -> order.compare(key.apply(a), key.apply(b)));
                }
                c.records = recs;
            } catch (IOException ex) {
                throw new UncheckedIOException(ex);
            }
        }
    }

    /** DEFINE CLUSTER makes a data set and DELETE removes it (DFSMS Access Method Services Commands, "DEFINE
     * CLUSTER" and "DELETE"), so a later step that is not IDCAMS finds it, or does not. A new or changed cluster's
     * records are written as its file; a variable-length cluster's records have no file form here and stay in the
     * catalog (its file is made empty only when it is new and holds none). */
    private void storeClusterFiles(Map<String, List<byte[]>> before, Map<String, Idcams.Entry> after) {
        try {
            for (String name : before.keySet()) {
                if (!(after.get(name) instanceof Idcams.Cluster)) {
                    Files.deleteIfExists(datasets.path(new Dd(name, name, null, null, null)));
                }
            }
            for (Idcams.Entry e : after.values()) {
                if (!(e instanceof Idcams.Cluster c)) {
                    continue;
                }
                List<byte[]> was = before.get(c.name);
                if (was != null && sameRecords(was, c.records)) {
                    continue;
                }
                if (c.avg != c.max && !c.records.isEmpty()) {
                    continue;
                }
                Path p = datasets.path(new Dd(c.name, c.name, null, null, null));
                Files.createDirectories(p.getParent() == null ? Path.of(".") : p.getParent());
                java.io.ByteArrayOutputStream all = new java.io.ByteArrayOutputStream();
                for (byte[] rec : c.records) {
                    all.writeBytes(rec);
                }
                Files.write(p, all.toByteArray());
            }
        } catch (IOException ex) {
            throw new UncheckedIOException(ex);
        }
    }

    private static List<String> fixedRecords(String jcl, Path p, int length) throws IOException {
        String all = Files.exists(p) ? Files.readString(p, StandardCharsets.ISO_8859_1) : "";
        if (all.length() % length != 0) {
            throw new UnsupportedOperationException(jcl + " IDCAMS: " + p.getFileName() + " holds " + all.length()
                    + " bytes, not whole " + length + "-byte records (#10492, #12139)");
        }
        List<String> out = new ArrayList<>();
        for (int i = 0; i < all.length(); i += length) {
            out.add(all.substring(i, i + length));
        }
        return out;
    }

    /** #12139: whether the data set holds no line ending, so it is not in the line-per-record form. One with no file
     *  yet holds none: what the deck writes to it is the records alone. */
    private static boolean unterminated(Path p) throws IOException {
        if (!Files.isRegularFile(p)) {
            return Files.notExists(p);
        }
        String all = Files.readString(p, StandardCharsets.ISO_8859_1);
        return all.indexOf('\\n') < 0 && all.indexOf('\\r') < 0;
    }

    /** `idcams`, the job's catalog first holding what `seed` (an IDCAMS deck, no return code kept) defines. */
    public Tasklet idcams(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            String deck, String seed) {
        return guardedJob(jcl, jobCond, cond, ifCond, jobId -> {
            Map<String, Idcams.Entry> catalog = catalogs.computeIfAbsent(jobId, k -> new LinkedHashMap<>());
            if (!seed.isEmpty()) {
                try {
                    catalog = Idcams.run(seed, catalog, new LinkedHashMap<>()).catalog;
                } catch (Idcams.Refused e) {
                    throw new UnsupportedOperationException(jcl + " IDCAMS catalog seed: " + e.getMessage(), e);
                }
            }
            loadClusterFiles(jcl, catalog);  // another step (a plain copy, a program) may have written one
            Map<String, List<byte[]>> had = new LinkedHashMap<>();
            for (Idcams.Entry e : catalog.values()) {
                if (e instanceof Idcams.Cluster c) {
                    had.put(c.name, new ArrayList<>(c.records));
                }
            }
            Map<String, Object> ddMap = new LinkedHashMap<>();
            Map<String, Path> files = new LinkedHashMap<>();
            java.util.Set<String> fixed = new java.util.HashSet<>();  // DDs read as records with no line ending
            try {
                for (Dd dd : dds) {
                    if ("DUMMY".equals(dd.kind()) || "SYSOUT".equals(dd.kind())) {  // no dataset: the model is told
                        ddMap.put(dd.name(), "DUMMY".equals(dd.kind()) ? new Idcams.Dummy() : new Idcams.Sysout());
                        files.remove(dd.name());
                        continue;
                    }
                    if (dd.dsn() == null) {
                        continue;
                    }
                    Path p = datasets.path(dd);
                    if (catalog.containsKey(dd.dsn())) {
                        ddMap.put(dd.name(), new Idcams.Vsam(dd.dsn()));
                        continue;
                    }
                    boolean card = CARD_DATASETS.contains(dd.dsn());
                    Integer stated = card ? Integer.valueOf(80) : FIXED_LENGTHS.get(dd.dsn());
                    boolean flat = card || stated != null && unterminated(p);
                    List<String> lines = flat ? fixedRecords(jcl, p, stated)
                            : Files.exists(p) ? Files.readAllLines(p, StandardCharsets.ISO_8859_1) : List.of();
                    if (flat) {
                        fixed.add(dd.name());
                    }
                    int lrecl = lines.stream().mapToInt(String::length).max().orElse(stated != null ? stated : 80);
                    Idcams.Sequential seq = new Idcams.Sequential(Math.max(lrecl, 1), dd.status() == null ? "OLD" : dd.status());
                    for (String ln : lines) {
                        byte[] raw = ln.getBytes(StandardCharsets.ISO_8859_1);
                        byte[] rec = new byte[seq.lrecl];
                        java.util.Arrays.fill(rec, (byte) 0x20);
                        System.arraycopy(raw, 0, rec, 0, Math.min(raw.length, rec.length));
                        seq.records.add(rec);
                    }
                    ddMap.put(dd.name(), seq);
                    files.put(dd.name(), p);
                }
                Idcams.Result r = Idcams.run(deck, catalog, ddMap);
                catalogs.put(jobId, r.catalog);
                storeClusterFiles(had, r.catalog);
                for (String ln : r.log) {
                    LOG.info("{}: {}", jcl, ln);
                }
                for (Map.Entry<String, Path> f : files.entrySet()) {
                    Idcams.Sequential before = (Idcams.Sequential) ddMap.get(f.getKey());
                    Idcams.Sequential after = r.datasets.get(f.getKey());
                    if (after == null || sameRecords(before.records, after.records)) {
                        continue;
                    }
                    List<String> out = new ArrayList<>();
                    for (byte[] rec : after.records) {
                        out.add(new String(rec, StandardCharsets.ISO_8859_1));
                    }
                    Files.createDirectories(f.getValue().getParent() == null ? Path.of(".") : f.getValue().getParent());
                    if (fixed.contains(f.getKey())) {
                        if (out.stream().anyMatch(rec -> rec.length() != before.lrecl)) {
                            throw new UnsupportedOperationException(jcl + " IDCAMS: " + f.getKey()
                                    + " is a data set of " + before.lrecl + "-byte records (#10492, #12139)");
                        }
                        Files.writeString(f.getValue(), String.join("", out), StandardCharsets.ISO_8859_1);
                    } else {
                        Files.write(f.getValue(), out, StandardCharsets.ISO_8859_1);
                    }
                }
                return r.rc;
            } catch (Idcams.Refused e) {
                throw new UnsupportedOperationException(jcl + " IDCAMS: " + e.getMessage(), e);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        });
    }

    /** `guarded`, for a step whose run needs the job execution's id (the catalog is kept per job). */
    private Tasklet guardedJob(String jcl, String jobCond, String cond, String ifCond, ToIntFunction<Long> run) {
        return (contribution, chunk) -> {
            long id = chunk.getStepContext().getStepExecution().getJobExecutionId();
            return guarded(jcl, jobCond, cond, ifCond, () -> run.applyAsInt(id)).execute(contribution, chunk);
        };
    }

    private static boolean sameRecords(List<byte[]> a, List<byte[]> b) {
        if (a.size() != b.size()) {
            return false;
        }
        for (int i = 0; i < a.size(); i++) {
            if (!java.util.Arrays.equals(a.get(i), b.get(i))) {
                return false;
            }
        }
        return true;
    }
//{/IDCAMS_METHOD}
//{DSNTIAUL_METHOD}

    /**
     * #10497: IKJEFT01 running DSNTIAUL with PARMS('SQL'): the SELECTs of `sysin` run on the application's database and
     * each one's rows are the records of its SYSRECnn data set (`Dsntiaul`). The record layout is ASSUMED, not IBM's
     * stated bytes (register F7). A column type, value or SQL the model does not cover fails the step by name, and no
     * data set is written.
     */
    public Tasklet dsntiaul(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            String parms, String sysin) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            Map<String, Boolean> dummies = new LinkedHashMap<>();
            for (Dd dd : dds) {
                dummies.put(dd.name(), "DUMMY".equals(dd.kind()));
            }
            try (Connection db = database.getConnection()) {
                Map<String, byte[]> written = new LinkedHashMap<>();
                for (Map.Entry<String, Dsntiaul.Unload> u : Dsntiaul.run(parms, sysin, db, dummies).entrySet()) {
                    written.put(u.getKey(), inDataCharset(u.getValue()));
                }
                for (Dd dd : dds) {
                    byte[] records = written.get(dd.name());
                    if (records != null) {
                        Path p = datasets.path(dd);
                        Files.createDirectories(p.getParent() == null ? Path.of(".") : p.getParent());
                        Files.write(p, records);
                    }
                }
                return 0;
            } catch (Dsntiaul.Refused e) {
                throw new UnsupportedOperationException(jcl + " DSNTIAUL: " + e.getMessage(), e);
            } catch (SQLException e) {
                throw new IllegalStateException(jcl + " DSNTIAUL: " + e.getMessage(), e);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        });
    }

    /** The unload's records (EBCDIC cp037, all character data) in the code page the estate's data sets are held in
     *  (gitgalaxy.data.charset, else data.record_charset), one byte per character. */
    private static byte[] inDataCharset(Dsntiaul.Unload unload) {
        Charset ebcdic = Charset.forName("IBM037");
        Charset data = Charset.forName(System.getProperty("gitgalaxy.data.charset", "{record_charset}"));
        byte[] out = new byte[unload.lrecl * unload.records.size()];
        CharsetEncoder encoder = data.newEncoder();
        int at = 0;
        for (byte[] record : unload.records) {
            byte[] bytes = record;
            if (!data.equals(ebcdic)) {
                char[] text = new String(record, ebcdic).toCharArray();
                for (int i = 0; i < record.length; i++) {  // JDKs differ on X'15' and X'25' (as Dsntiaul does)
                    if (record[i] == 0x25 || record[i] == 0x15) {
                        text[i] = record[i] == 0x25 ? '\\n' : (char) 0x85;
                    }
                }
                try {
                    java.nio.ByteBuffer encoded = encoder.encode(java.nio.CharBuffer.wrap(text));
                    if (encoded.remaining() != record.length) {
                        throw new Dsntiaul.Refused(data + " does not hold one byte per character");
                    }
                    bytes = new byte[record.length];
                    encoded.get(bytes);
                } catch (java.nio.charset.CharacterCodingException e) {
                    throw new Dsntiaul.Refused("a character " + data + " cannot hold");
                }
            }
            System.arraycopy(bytes, 0, out, at, bytes.length);
            at += bytes.length;
        }
        return out;
    }
//{/DSNTIAUL_METHOD}
//{DSNTEP2_METHOD}

    /**
     * #11321: IKJEFT01 running DSNTEP2: the SELECTs of `sysin` run on the application's database, the step's RC is 0,
     * or 8 when a statement failed (`Dsntep2`). SYSPRINT gets one line per row (the layout is ASSUMED, register Q11);
     * the log says what ran. A statement or PARMS the model does not cover fails the step by name.
     */
    public Tasklet dsntep2(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            String parms, String sysin) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            Map<String, String> kinds = new LinkedHashMap<>();
            for (Dd dd : dds) {
                kinds.put(dd.name(), dd.kind() == null ? "" : dd.kind());
            }
            try (Connection db = database.getConnection()) {
                Dsntep2.Result res = Dsntep2.run(parms, sysin, db, kinds, Sysout::display);
                for (String line : res.log) {
                    LOG.info("{} DSNTEP2 (ASSUMED, Q11): {}", jcl, line);
                }
                return res.rc;
            } catch (Dsntep2.Refused e) {
                throw new UnsupportedOperationException(jcl + " DSNTEP2: " + e.getMessage(), e);
            } catch (SQLException e) {
                throw new IllegalStateException(jcl + " DSNTEP2: " + e.getMessage(), e);
            }
        });
    }
//{/DSNTEP2_METHOD}
//{DSNTIAD_METHOD}

    /**
     * #11322: IKJEFT01 running DSNTIAD: the CREATE TABLE / INDEX, INSERT and GRANT statements of `sysin` run on the
     * application's database (`Dsntiad`). What only Db2 for z/OS storage has is left out and named in the log. RC 8
     * when a statement failed, 4 when one gave a warning (ASSUMED, register Q12).
     */
    public Tasklet dsntiad(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            String sysin) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            try (Connection db = database.getConnection()) {
                Dsntiad.Result res = Dsntiad.run(sysin, db);
                for (String line : res.log) {
                    LOG.info("{} DSNTIAD (ASSUMED, Q12): {}", jcl, line);
                }
                return res.rc;
            } catch (Dsntiad.Refused e) {
                throw new UnsupportedOperationException(jcl + " DSNTIAD: " + e.getMessage(), e);
            } catch (SQLException e) {
                throw new IllegalStateException(jcl + " DSNTIAD: " + e.getMessage(), e);
            }
        });
    }
//{/DSNTIAD_METHOD}
//{TXT2PDF_METHOD}

    /**
     * A TSO step running %TXT2PDF: the `lrecl`-byte records of the DD the command names, in the code page the estate's
     * data sets are held in, written as a PDF by our own writer (`Txt2pdf`; ASSUMED, register X88: not the exec's own
     * bytes, and the return code 0 is ours). An existing OUT data set is replaced. An empty input, or one the page
     * cannot show, fails the step by name and writes nothing.
     */
    public Tasklet txt2pdf(String name, String jcl, String jobCond, String cond, String ifCond, List<Dd> dds,
            String command, int lrecl) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            try {
                Txt2pdf.Options options = Txt2pdf.parse(command);
                String in = options.in().substring("DD:".length());
                Dd source = dds.stream().filter(d -> d.name().equalsIgnoreCase(in)).findFirst().orElseThrow();
                requireExisting(List.of(source));  // not the exec's own libraries (STEPLIB, SYSEXEC): it is not run
                byte[] held = Files.readAllBytes(datasets.path(source));
                if (held.length % lrecl != 0) {
                    throw new Txt2pdf.Refused(source.dsn() + " is not whole records of " + lrecl + " bytes");
                }
                List<byte[]> records = new ArrayList<>();
                for (int at = 0; at < held.length; at += lrecl) {
                    records.add(Arrays.copyOfRange(held, at, at + lrecl));
                }
                Charset data = Charset.forName(System.getProperty("gitgalaxy.data.charset", "{record_charset}"));
                byte[] pdf = Txt2pdf.pdf(records, data);
                String dsn = options.out().replace("'", "");
                Path out = datasets.path(new Dd("OUT", dsn, "NEW", "CATLG", null));
                Files.createDirectories(out.getParent() == null ? Path.of(".") : out.getParent());
                Files.write(out, pdf);
                LOG.info("{} TXT2PDF (ASSUMED, X88): {} records of {} to {}", jcl, records.size(), source.dsn(), dsn);
                return 0;
            } catch (Txt2pdf.Refused e) {
                throw new UnsupportedOperationException(jcl + " TXT2PDF: " + e.getMessage(), e);
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
        });
    }
//{/TXT2PDF_METHOD}
//{FTP_METHOD}

    /**
     * PGM=FTP whose input only sends (`FtpSend`; ASSUMED, register X89): the subcommands run on the FTP server. The JCL's
     * logon is not in this code: `where` + `user` and `password` are configuration (GITGALAXY_FTP_..., a secret store),
     * and the step fails by name without them. `where` + `host` replaces the JCL's host, `where` + `lrecl` states the
     * record length of the data sets sent when the estate's JCL does not. As IBM's client by default, the step ends
     * RC 0 even when the server refused the logon or a transfer: each such error is logged as one.
     */
    public Tasklet ftp(String name, String jcl, String jobCond, String cond, String ifCond, String where, String host,
            String subcommands, int lrecl) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            for (String key : List.of("user", "password")) {
                if (environment.getProperty(where + key, "").isEmpty()) {
                    throw new UnsupportedOperationException(jcl + " FTP: " + where + key + " is not configured");
                }
            }
            int length = environment.getProperty(where + "lrecl", Integer.class, lrecl);
            FtpSend.Logon logon = new FtpSend.Logon(environment.getProperty(where + "host", host),
                    environment.getProperty(where + "user"), environment.getProperty(where + "password"));
            Charset data = Charset.forName(System.getProperty("gitgalaxy.data.charset", "{record_charset}"));
            try {
                FtpSend.Result res = FtpSend.run(subcommands, logon, dsn -> fixedRecords(dsn, length, where), data, 60_000);
                res.log().forEach(line -> LOG.info("{} FTP (ASSUMED, X89): {}", jcl, line));
                res.errors().forEach(line -> LOG.error("{} FTP failed, RC=0 as IBM's client: {}", jcl, line));
                return 0;
            } catch (FtpSend.Refused e) {
                throw new UnsupportedOperationException(jcl + " FTP: " + e.getMessage(), e);
            }
        });
    }

    private List<byte[]> fixedRecords(String dsn, int lrecl, String where) throws IOException {
        if (lrecl <= 0) {
            throw new FtpSend.Refused("the record length of " + dsn + " is not stated: configure " + where + "lrecl");
        }
        byte[] held = Files.readAllBytes(datasets.path(new Dd("PUT", dsn, "SHR", null, null)));
        if (held.length % lrecl != 0) {
            throw new FtpSend.Refused(dsn + " is not whole records of " + lrecl + " bytes");
        }
        List<byte[]> records = new ArrayList<>();
        for (int at = 0; at < held.length; at += lrecl) {
            records.add(Arrays.copyOfRange(held, at, at + lrecl));
        }
        return records;
    }
//{/FTP_METHOD}

    /** A step IBM ends before it does its work (a DFSORT ICE043A, #8886): its RC is the one IBM ends it with, the
     *  reason is logged, so COND / IF on it behave as in the chain. */
    public Tasklet ended(String name, String jcl, String jobCond, String cond, String ifCond, int rc, String why) {
        return ended(name, jcl, jobCond, cond, ifCond, rc, why, List.of());
    }

    /** The same, for a step IBM ends after it allocated `dds` and before it wrote a record (ICE043A, ICE222A). */
    public Tasklet ended(String name, String jcl, String jobCond, String cond, String ifCond, int rc, String why,
            List<Dd> dds) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            dispose(dds);
            LOG.warn("{} ended RC={}: {}", jcl, rc, why);
            return rc;
        });
    }

    /** A utility not implemented here (SORT, IDCAMS, a TSO / IMS runner, ...): fails the job, unless
     *  gitgalaxy.batch.skip-unimplemented is set -- then it logs and returns 0. Never a silent success. */
    public Tasklet utility(String name, String jcl, String jobCond, String cond, String ifCond, String program,
            String todo) {
        return guarded(jcl, jobCond, cond, ifCond, () -> {
            if (!skipUnimplemented) {
                throw new UnsupportedOperationException(todo);
            }
            LOG.warn("{} ({}) skipped: {}", jcl, program, todo);
            return 0;
        });
    }

    @SuppressWarnings("unchecked")
    private Tasklet guarded(String jcl, String jobCond, String cond, String ifCond, IntSupplier run) {
        return (contribution, chunk) -> {
            ExecutionContext ctx = chunk.getStepContext().getStepExecution().getJobExecution().getExecutionContext();
            Map<String, Integer> rcs = new LinkedHashMap<>((Map<String, Integer>) ctx.get("jcl.rc", Map.class, Map.of()));
            Map<String, String> abends = new LinkedHashMap<>(
                    (Map<String, String>) ctx.get("jcl.abend", Map.class, Map.of()));
            Map<String, Boolean> frozen = new LinkedHashMap<>(
                    (Map<String, Boolean>) ctx.get("jcl.if", Map.class, Map.of()));
            String[][] chain = ifChains.get(chunk.getStepContext().getJobName() + "/" + jcl);
            boolean bypassed = JclConditions.bypassed(jobCond, cond, ifCond, chain, rcs, abends, frozen);
            ctx.put("jcl.if", frozen);  // an IF construct's result stays fixed for the rest of the job (IBM Example 9)
            if (bypassed) {  // COND / IF; after an abend IBM bypasses unless EVEN / ONLY / IF ABEND says so
                contribution.setExitStatus(new ExitStatus("BYPASSED"));
                return RepeatStatus.FINISHED;
            }
            datasets.enter(chunk.getStepContext().getStepExecution().getJobExecutionId());
            if (allocating.get() != null) {
                datasets.allocate(allocating.get());
            }
            int rc;
            try {
                rc = run.getAsInt();
            } catch (CobolAbend abend) {  // ABEND Unnnn: no return code; the job goes on as IBM's flush rules say
                abends.put(jcl, abend.code());
                ctx.put("jcl.abend", abends);
                LOG.warn("{} ended ABEND {}: {}", jcl, abend.code(), abend.getMessage());
                contribution.setExitStatus(new ExitStatus("ABEND " + abend.code()));
                return RepeatStatus.FINISHED;
            }
            rcs.put(jcl, rc);
            ctx.put("jcl.rc", rcs);
            contribution.setExitStatus(new ExitStatus("RC=" + rc));
            return RepeatStatus.FINISHED;
        };
    }

    /** `step` with the lifetime of its temporaries and generations (#4891): allocated before it runs (refused outside
     *  it), their dispositions applied after it. A bypassed step allocates none of its DDs. */
    public Tasklet dropping(Tasklet step, List<Dd> dds) {
        return (contribution, chunk) -> {
            allocating.set(dds);
            RepeatStatus status;
            try {
                status = step.execute(contribution, chunk);
            } finally {
                allocating.remove();
            }
            if (!"BYPASSED".equals(contribution.getExitStatus().getExitCode())) {
                datasets.endStep(dds, contribution.getExitStatus().getExitCode().startsWith("ABEND"));
            }
            return status;
        };
    }

    /** A job that had a step abend ends FAILED (ABEND Unnnn), though its later steps ran as IBM's flush rules say. */
    public JobExecutionListener abends() {
        return new JobExecutionListener() {
            @Override
            public void afterJob(JobExecution job) {
                datasets.endJob(job.getId());
                Map<?, ?> abended = job.getExecutionContext().get("jcl.abend", Map.class, Map.of());
                if (!abended.isEmpty()) {
                    job.setStatus(BatchStatus.FAILED);
                    job.setExitStatus(new ExitStatus("ABEND " + abended.values().iterator().next()));
                }
//{SUBMIT_METHOD}
                String next = submitted.remove(job.getId());
                if (next != null) {  // #11323: the job this one handed to the internal reader, now that this one is over
                    try {
                        submitter.getObject().launch(next);
                    } catch (RuntimeException e) {  // Spring Batch drops what a listener throws: never lose the submit
                        LOG.error("{}: the submitted job {} did not start", job.getJobInstance().getJobName(), next, e);
                        job.addFailureException(e);
                        job.setStatus(BatchStatus.FAILED);
                        job.setExitStatus(ExitStatus.FAILED.addExitDescription("submitted job " + next + ": " + e));
                    }
                }
//{/SUBMIT_METHOD}
            }
        };
    }
}
""",
    "JclJobLauncher": """package {pkg};

import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import org.springframework.batch.core.Job;
import org.springframework.batch.core.JobExecution;
import org.springframework.batch.core.JobParametersBuilder;
import org.springframework.batch.core.launch.JobLauncher;
import org.springframework.stereotype.Component;

/** Runs a generated JCL job by its JCL name (#3622): for the REST endpoint and for programs that submit
 *  jobs through the internal reader. */
@Component
public class JclJobLauncher {

    private final JobLauncher launcher;
    private final Map<String, Job> jobs = new TreeMap<>();

    public JclJobLauncher(JobLauncher launcher, List<Job> jobs) {
        this.launcher = launcher;
        jobs.forEach(j -> this.jobs.put(j.getName(), j));
    }

    public List<String> names() {
        return List.copyOf(jobs.keySet());
    }

    public JobExecution launch(String name) {
        Job job = jobs.get(name);
        if (job == null) {
            throw new IllegalArgumentException("no generated job " + name + " (see resources/batch/jcl-jobs.json)");
        }
        try {
            return launcher.run(job, new JobParametersBuilder().addLong("run.id", System.nanoTime()).toJobParameters());
        } catch (Exception e) {
            throw new IllegalStateException("job " + name + " could not start", e);
        }
    }
}
""",
}

_CONTROLLER = """package {pkg};

import java.util.List;
import java.util.Map;
import org.springframework.batch.core.JobExecution;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** The generated JCL jobs (#3622): list them, and run one by its JCL name. */
@RestController
@RequestMapping("/api/v1/batch/jobs")
public class BatchJobController {

    private final JclJobLauncher launcher;

    public BatchJobController(JclJobLauncher launcher) {
        this.launcher = launcher;
    }

    @GetMapping
    public List<String> jobs() {
        return launcher.names();
    }

    @PostMapping("/{name}")
    public Map<String, Object> run(@PathVariable String name) {
        JobExecution run = launcher.launch(name);
        return Map.of("job", name, "id", run.getId(), "status", run.getStatus().toString(),
                "exit", run.getExitStatus().getExitCode());
    }
}
"""
