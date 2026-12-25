"""A JCL job whose one step is IBM's DSNTEP2 under IKJEFT01 as a job case (#11322, CBSA BTCHSQL):

    {"kind": "job", "job": "BTCHSQL", "corpus": "...",
     "steps": [{"case": "btchsql", "dsntep2": {
         "jcl": "@corpus/<jcl>",
         "db2": {"ddl": [<corpus-relative>, ...], "seed": "<under tests/equivalence>", "tables": [...]}}}]}

The reference is Db2 itself (Db2 for Linux, owner ruling 2026-12-18 on #8888; not z/OS): the command line processor runs the
JCL's own SYSIN, `SET CURRENT SQLID` included, and `det/dsntep2.py` turns the outcome into the return code IBM documents. The
Java side is the forge's generated Spring Batch job of the same JCL on the same tables. Compared: the return code and every
value of every row. The rows are compared in any order (the SQL may state none).

In an operating cycle (`"cycle": true`, #11324) it is one step of the chain: it names its JCL `job`, and its tables may be fed
from the steps before it (`equivalence_job_db2.py`).

ASSUMED (register Q11): IBM does not publish the SYSPRINT report's layout, so headings and spacing are not compared and the step
reports `assumed`: the job is never `proven` on this alone.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import equivalence_db2 as db2  # noqa: E402
import equivalence_dsntiaul as unload  # noqa: E402
import equivalence_job as harness  # noqa: E402
import equivalence_job_db2 as job_db2  # noqa: E402
from equivalence_gdg import Unsupported  # noqa: E402

from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import dsntep2, tso  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "equivalence"
ASSUMED = (
    "Q11: IBM states no DSNTEP2 report layout; the return code and every row value are compared, the layout is not"
)
_COUNT = re.compile(r"Number of columns:\s*(\d+)")
# SQL type code (an odd one is nullable) -> the text the command line processor gives a value, as JDBC writes it: a date in
# ISO form, a decimal with its leading zero. Any other type is refused until its text has been compared.
_PLAIN, _DATE, _DECIMAL = (448, 452, 492, 496, 500), 384, 484  # VARCHAR, CHAR, BIGINT, INTEGER, SMALLINT
_NO_ZERO = re.compile(r"^(-?)\.")
_DDS = {"SYSTSPRT", "SYSPRINT", "SYSUDUMP", "SYSTSIN", "SYSIN", "STEPLIB"}


def check(job: dict[str, Any], step: dict[str, Any]) -> None:
    """The case's shape; the JCL itself is read, and refused, when the case runs."""
    name, spec = step["case"], step["dsntep2"]
    if job.get("cycle") is True:
        if not step.get("job") or set(step) - {"case", "job", "dsntep2", "feeds"}:
            raise Unsupported(f"step {name}: a dsntep2 step of a cycle names its JCL job and takes only feeds")
        if other := sorted(dd for dd in step.get("feeds", {}) if not job_db2.is_feed(dd)):
            raise Unsupported(f"step {name}: a dsntep2 step is fed Db2 tables only, not {other[0]}")
    elif len(job.get("steps", [])) != 1 or set(step) != {"case", "dsntep2"}:
        raise Unsupported(f"step {name}: a dsntep2 step is its job case's only step, with nothing wired to it")
    if not job.get("job") or not job.get("corpus"):
        raise Unsupported(f"step {name}: a dsntep2 job case needs 'job' (the JCL's JOB) and 'corpus'")
    if not isinstance(spec, dict) or set(spec) != {"jcl", "db2"} or set(spec["db2"]) != {"ddl", "seed", "tables"}:
        raise Unsupported(f"step {name}: dsntep2 needs exactly jcl and db2, db2 exactly ddl, seed, tables")
    if not spec["jcl"].startswith(harness.CORPUS_PREFIX):
        raise Unsupported(f"step {name}: dsntep2 jcl must be @corpus/<jcl>")


def call(jcl: str, job: str) -> tuple[tso.Run, str, dict[str, str]]:
    """(what SYSTSIN runs, SYSIN, {DD: kind}) of the job's one step."""
    steps = unload.deck(jcl, job)
    if len(steps) != 1:
        raise Unsupported(f"the JCL has {len(steps)} steps, not one")
    ((step, _, dds),) = steps
    if extra := sorted(set(dds) - _DDS):
        raise Unsupported(f"JCL step {step}: DD {extra[0]} is not modelled on a DSNTEP2 step")
    sysin, systsin = (dds.get(d, ("", None))[1] for d in ("SYSIN", "SYSTSIN"))
    if sysin is None or systsin is None:
        raise Unsupported(f"JCL step {step}: SYSIN and SYSTSIN must be in-stream")
    kinds = {d: "SYSOUT" if ops.startswith("SYSOUT=") else ops for d, (ops, _) in dds.items()}
    return tso.parse(systsin), sysin, kinds


def column_types(described: str) -> list[int]:
    """The SQL type code of each column in the CLP's DESCRIBE output, the nullable bit dropped."""
    codes = [int(code) // 2 * 2 for code, _, _ in unload._DESCRIBED.findall(described)]
    count = _COUNT.search(described)
    if not count or int(count[1]) != len(codes):
        raise Unsupported("DESCRIBE output that could not be read")
    if other := sorted(set(codes) - {*_PLAIN, _DATE, _DECIMAL}):
        raise Unsupported(f"a column of SQL type {other[0]}, whose text is not compared")
    return codes


def value(shown: str, code: int) -> str | None:
    """One `[value]` or NULL the query rendered, as JDBC writes it."""
    if shown == "NULL":
        return None
    return _NO_ZERO.sub(r"\g<1>0.", shown[1:-1]) if code == _DECIMAL else shown[1:-1]


class Session:
    """The statements of one run on Db2. Each CLP call is a fresh connection, so the SET statements that ran are repeated
    ahead of the next one."""

    def __init__(self) -> None:
        self.sets = ""

    def __call__(self, stmt: str) -> dsntep2.Rows:
        try:
            if not stmt[:6].upper() == "SELECT":
                db2._clp(f"{self.sets}{stmt};")
                self.sets += f"{stmt};\n"
                return []
            types = column_types(db2._clp(f"{self.sets}DESCRIBE {stmt};")[1])
            names = [f"C{i + 1}" for i in range(len(types))]
            shown = [f"CHAR({n}, ISO)" if t == _DATE else f"VARCHAR({n})" for n, t in zip(names, types, strict=True)]
            row = " || '|' || ".join(f"COALESCE('[' || {s} || ']', 'NULL')" for s in shown)
            out = db2._clp(f"{self.sets}SELECT {row} FROM ({stmt}) AS GG({', '.join(names)});")[1]
        except db2.Db2ConnectError as e:
            raise SystemExit(f"Db2 could not be reached: {e}") from e  # never an SQL error of the job
        rows = [db2.split_row(ln.rstrip()) for ln in out.splitlines() if ln.startswith(("[", "NULL"))]
        if any(len(r) != len(names) for r in rows):
            raise Unsupported("a row that could not be read back from Db2")
        return [[value(v, t) for v, t in zip(r, types, strict=True)] for r in rows]


def compare(want: dsntep2.Result, exit_code: str, printed: list[str]) -> tuple[bool, dict[str, Any]]:
    """The generated job's RC and report lines against Db2's. The harness runs the job twice (strict, then
    skip-unimplemented) and both runs append their report: each half must hold every row, in any order."""
    half = len(printed) // 2
    ours = sorted(want.sysprint)
    halves = [sorted(printed[:half]), sorted(printed[half:])]
    ok = exit_code == f"RC={want.rc}" and all(h == ours for h in halves)
    return ok, {"return_code": {"db2": want.rc, "java": exit_code}, "rows": {"db2": len(ours), "java": half}}


def run(
    job: dict[str, Any],
    step: dict[str, Any],
    report: dict[str, Any],
    corpus: Path,
    work: Path,
    cobol_only: bool,
    outputs: dict[str, dict[str, bytes]] | None = None,
    chain: Any = None,
) -> bool:
    """Run the job case's one DSNTEP2 job on both sides. False when it differs or is refused."""
    name, spec = step["case"], step["dsntep2"]
    entry: dict[str, Any] = {"case": name, "program": "DSNTEP2", "ok": False}
    report["steps"].append(entry)
    jcl_job = str(step.get("job", job["job"]))
    feeds = (work / "feeds" / name).resolve()
    work = (work / f"step{len(report['steps'])}-{name}").resolve()
    work.mkdir(parents=True, exist_ok=True)
    try:
        jcl = corpus / spec["jcl"][len(harness.CORPUS_PREFIX) :]
        what, sysin, kinds = call(read_source(jcl).text, jcl_job)
        case = {"name": jcl_job.lower(), "db2": {**spec["db2"], "seed": str(CASES / spec["db2"]["seed"])}}
        own = case
        case, fed = job_db2.hand_over(case, step, outputs or {}, corpus, feeds)
        db2.hold_lock()
        db2.create(case, corpus)
        db2.reset(case, corpus)
        want = dsntep2.run(what, sysin, Session(), kinds)
        entry.update(rc=want.rc, ran=want.log, assumed=[ASSUMED], **({"fed": fed} if fed else {}))
        if cobol_only or not unload.can_run_java():
            entry.update(ok=True, **({"cobol_only": True} if cobol_only else {"model_only": True}))
            return True
        if chain and (seed := chain.tables(step, own, outputs or {}, corpus, feeds.with_name(f"{name}-java"))):
            case = {**case, "db2": seed}  # #8888 `java_chain`: the generated job reads the tables Java left
            db2.create(case, corpus)
            db2.reset(case, corpus)
        sysout = work / "sysout.txt"
        sysout.unlink(missing_ok=True)
        got = unload.run_generated(work / "java", case, jcl, jcl_job, {}, (f"-Dgitgalaxy.sysout={sysout}",))
        entry["generated_job"] = got["generated_job"]
        printed = sysout.read_text(encoding="latin-1").splitlines() if sysout.is_file() else []
        ok, compared = compare(want, got["exit"], printed)
        entry.update(ok=ok, **compared)
        return ok
    except (Refused, Unsupported) as refusal:
        entry["stopped"] = str(refusal)
        return False
