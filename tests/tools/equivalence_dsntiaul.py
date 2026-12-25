"""A JCL job whose program step is IBM's DSNTIAUL under IKJEFT01 as a job case (#10497, CardDemo TRANEXTR):

    {"kind": "job", "job": "TRANEXTR", "corpus": "...",
     "steps": [{"case": "tranextr", "dsntiaul": {
         "jcl": "@corpus/<jcl>",
         "db2": {"ddl": [...], "seed": [...], "tables": [...]},     # corpus-relative, run on a real Db2 in this order
         "sources": {DSN: {"file": "@corpus/<file>", "reclen": n}}  # the datasets that exist before the job
     }}]}

In an operating cycle (`"cycle": true`, #11324) it is one step of the chain: it names its JCL `job`, its tables may be fed
from the steps before it (`equivalence_job_db2.py`), and `"leaves": {DSN: record length}` names the datasets a later step reads.

EVERY step of the corpus JCL runs, in JCL order, from the one deck (`// SET` symbols substituted). IEBGENER and IEFBR14
are the job harness's own models (`equivalence_job._iebgener` / `_iefbr14`). IKJEFT01 must run DSNTIAUL (`det/tso.py`):
the oracle is the model `det/dsntiaul.py` over the Db2 CLP. The Java side is the forge's generated Spring Batch job of
the same JCL (every step, run by `equivalence_forged_spring.run_forged`; `JclSteps` gets a DataSource on the same real
Db2), and every dataset either side leaves is compared byte for byte. With no JDK, no Db2 JDBC jar or no Spring jars the
step is `model_only`. The record bytes are ASSUMED (register F7: IBM states none), so the step
reports `assumed` (#10496) even when both sides are equal, and the job is never `proven`: `equivalence.py run` exits 1.

A `BASE(+1)` DSN is taken as the first generation of an empty group. A step ends with condition code 0 here (anything the
models do not cover is refused), so `COND=(0,NE)` and `COND=(4,LT)` never bypass; any other `COND=` is refused, as are
every other program, a JCL `IF` / `PROC` / `INCLUDE`, a symbol with no `// SET`, and any DD the step does not need.
"""

from __future__ import annotations

import csv
import io
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import equivalence_db2 as db2  # noqa: E402
import equivalence_forged_spring as spring  # noqa: E402
import equivalence_gdg as gdg  # noqa: E402
import equivalence_job as harness  # noqa: E402
import equivalence_job_db2 as job_db2  # noqa: E402
from equivalence_gdg import Unsupported  # noqa: E402
from javac_server import jdk_bin  # noqa: E402

from gitgalaxy.core import job_flow  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import dsntiaul, tso  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402

_SPEC_KEYS = {"jcl", "db2", "sources"}
_FEEDS = "DB2 "  # the only feeds it takes: tables (equivalence_job_db2.PREFIX)
_CONDS = ("(0,NE)", "(4,LT)")  # both false where every earlier step ended 0
_SYSOUT_DDS = ("SYSTSPRT", "SYSPRINT", "SYSUDUMP")
_SYSREC = re.compile(r"SYSREC[0-9]{2}")
_SYMBOL = re.compile(r"&([A-Z@#$][A-Z0-9@#$]{0,7})\.?")
_NEW_GENERATION = re.compile(r"\b(DSN(?:AME)?=)([^,\s()]+)\(\+1\)")
_DESCRIBED = re.compile(r"^\s*(\d{3})\s+([A-Z][A-Z -]*?)\s{2,}(\d+)(?:\s*,\s*\d+)?\s", re.M)
JAR = Path.home() / ".m2" / "repository" / Path(*db2.JCC[0].split("."), db2.JCC[1], db2.JCC[2]) / "-".join(db2.JCC[1:])
JAR = JAR.with_name(JAR.name + ".jar")


def check(job: dict[str, Any], step: dict[str, Any]) -> None:
    """The case's shape; the JCL itself is read, and refused, when the case runs."""
    name, spec = step["case"], step["dsntiaul"]
    if job.get("cycle") is True:
        if not step.get("job") or set(step) - {"case", "job", "dsntiaul", "feeds"}:
            raise Unsupported(f"step {name}: a dsntiaul step of a cycle names its JCL job and takes only feeds")
        if other := sorted(dd for dd in step.get("feeds", {}) if not dd.startswith(_FEEDS)):
            raise Unsupported(f"step {name}: a dsntiaul step is fed Db2 tables only, not {other[0]}")
    elif len(job.get("steps", [])) != 1 or set(step) - {"case", "dsntiaul"} or "leaves" in spec:
        raise Unsupported(f"step {name}: a dsntiaul step is its job case's only step, with nothing wired to it")
    if not job.get("job") or not job.get("corpus"):
        raise Unsupported(f"step {name}: a dsntiaul job case needs 'job' (the JCL's JOB) and 'corpus'")
    if (
        not isinstance(spec, dict)
        or set(spec) - {"leaves"} != _SPEC_KEYS
        or set(spec["db2"]) != {"ddl", "seed", "tables"}
    ):
        raise Unsupported(f"step {name}: dsntiaul needs exactly {sorted(_SPEC_KEYS)}, db2 exactly ddl, seed, tables")
    for dsn, source in spec["sources"].items():
        if set(source) != {"file", "reclen"} or not source["file"].startswith(harness.CORPUS_PREFIX):
            raise Unsupported(f"step {name}: source {dsn} needs a @corpus/ 'file' and a 'reclen'")
    if not spec["jcl"].startswith(harness.CORPUS_PREFIX):
        raise Unsupported(f"step {name}: dsntiaul jcl must be @corpus/<jcl>")


def deck(text: str, job: str) -> list[tuple[str, str, dict[str, tuple[str, str | None]]]]:
    """(step name, program, {DD: (operands, in-stream body)}) of every step of the job, symbols substituted."""
    code = text.replace("\r\n", "\n")
    bodies = job_flow._instream_bodies(code, None)
    symbols: dict[str, str] = {}
    steps: list[tuple[str, str, dict[str, tuple[str, str | None]]]] = []
    last_dd = ""

    def value(m: re.Match) -> str:
        if m[1] not in symbols:
            raise Unsupported(f"JCL symbol &{m[1]} has no // SET")
        return symbols[m[1]]

    def substituted(operands: str) -> str:
        if "&&" in operands:
            raise Unsupported("a temporary (&&) dataset is not modelled")
        return _SYMBOL.sub(value, operands)

    statements = job_flow._statements(code)
    if (names := [name for _, name, op, _ in statements if op == "JOB"]) != [job]:
        raise Unsupported(f"the JCL's JOB is {names}, the case's job is {job!r}")
    for no, name, op, operands in statements:
        if op in ("IF", "PROC", "INCLUDE"):
            raise Unsupported(f"the JCL deck's job has a {op} statement")
        if op == "SET":
            symbols.update({k: v for k, v in job_flow._split(operands) if k})
        elif op == "EXEC":
            params = job_flow._split(substituted(operands))
            program = params[0][1].upper() if params[0][0] == "PGM" else ""
            if program not in (*harness.UTILITIES, "IKJEFT01"):
                raise Unsupported(f"JCL step {name}: only IEBGENER, IEFBR14 and IKJEFT01 are modelled ({operands})")
            for key, val in params[1:]:
                if key == "COND" and val.replace(" ", "").upper() in _CONDS:
                    continue
                if key not in ("REGION", "TIME", "DYNAMNBR"):
                    raise Unsupported(f"JCL step {name}: EXEC {key or val}={val} is not modelled")
            steps.append((name, program, {}))
            last_dd = ""
        elif op == "DD":
            if not steps and name == "JOBLIB":
                continue
            if not steps:
                raise Unsupported(f"DD {name} comes before the first step")
            if not name and last_dd == "STEPLIB":
                continue
            if not name or name in steps[-1][2]:
                raise Unsupported(f"JCL step {steps[-1][0]}: a concatenated or repeated DD is not modelled")
            last_dd = name
            steps[-1][2][name] = (substituted(operands), bodies.get(no))
    if not any(program == "IKJEFT01" for _, program, _ in steps):
        raise Unsupported("the JCL job has no IKJEFT01 step")
    return steps


def _dd(step: str, dd: str, operands: str, body: str | None) -> dict[str, Any]:
    operands = _NEW_GENERATION.sub(lambda m: m[1] + gdg.label(m[2], 1), operands)
    return harness._utility_dd(step, dd, operands, body)


def _unload_step(
    step: str, dds: dict[str, Any], data: dict[str, Any], ran: list[str], named: set[str], query: dsntiaul.Query
) -> dict[str, Any]:
    """One IKJEFT01 step: the model's call (for the Java side to repeat) and what it wrote."""
    other = [d for d in dds if d not in (*_SYSOUT_DDS, "STEPLIB", "SYSPUNCH", "SYSTSIN", "SYSIN")]
    if bad := next((d for d in other if not _SYSREC.fullmatch(d)), None):
        raise Unsupported(f"JCL step {step}: DD {bad} is not modelled on a DSNTIAUL step")
    if any(d in dds and not dds[d]["sysout"] for d in _SYSOUT_DDS):
        raise Unsupported(f"JCL step {step}: {', '.join(_SYSOUT_DDS)} must be SYSOUT")
    sysin, systsin = (dds.get(d, {}).get("instream") for d in ("SYSIN", "SYSTSIN"))
    if sysin is None or systsin is None:
        raise Unsupported(f"JCL step {step}: SYSIN and SYSTSIN must be in-stream")
    held = {}
    for name in other:
        spec = dds[name]
        if spec["dsn"] is not None:
            status, normal, _ = harness._allocate(step, name, spec, data)
            if status != "NEW":
                raise Unsupported(f"JCL step {step} DD {name}: only a new dataset is written")
            held[name] = (spec, normal)
        elif not spec["dummy"]:
            raise Unsupported(f"JCL step {step} DD {name}: neither a dataset nor DUMMY")
    dummies = {d: dds[d]["dummy"] for d in (*other, "SYSPUNCH") if d in dds}
    run = tso.parse(systsin)
    written = dsntiaul.run(run, sysin, query, dummies)
    for name, unload in written.items():
        spec, normal = held[name]
        if spec["lrecl"] not in (None, unload.lrecl):
            raise Unsupported(f"JCL step {step} DD {name}: LRECL={spec['lrecl']}, the unload's is {unload.lrecl}")
        data[spec["dsn"]] = (unload.lrecl, b"".join(unload.records))
        harness._end(step, spec, normal, data, ran, named)
    return {"step": step, "parms": run.parms, "sysin": sysin, "dds": dummies, "written": written}


def run_deck(
    steps: list[tuple[str, str, dict[str, tuple[str, str | None]]]],
    sources: dict[str, tuple[int, bytes]],
    query: dsntiaul.Query,
) -> tuple[dict[str, tuple[int | None, bytes]], list[str], list[dict[str, Any]]]:
    """Every step in order. Returns the datasets left, a line per allocation and each DSNTIAUL call."""
    data: dict[str, tuple[int | None, bytes]] = dict(sources)
    ran: list[str] = []
    named: set[str] = set()
    calls = []
    for step, program, dds in steps:
        parsed = {dd: _dd(step, dd, ops, body) for dd, (ops, body) in dds.items() if dd != "STEPLIB"}
        if program == "IKJEFT01":
            calls.append(_unload_step(step, parsed, data, ran, named, query))
        else:
            (harness._iefbr14 if program == "IEFBR14" else harness._iebgener)(step, parsed, data, ran, named)
    if unnamed := set(sources) - named:
        raise Unsupported(f"the JCL names no dataset {sorted(unnamed)[0]}, which the case declares as a source")
    return data, ran, calls


def columns(described: str) -> list[dsntiaul.Column]:
    """The CLP's DESCRIBE output: an odd SQL type code is a nullable column."""
    out = [
        dsntiaul.Column("CHAR" if name == "CHARACTER" else name, int(length), int(code) % 2 == 1)
        for code, name, length in _DESCRIBED.findall(described)
    ]
    count = re.search(r"Number of columns:\s*(\d+)", described)
    if not count or int(count[1]) != len(out):
        raise Unsupported("DESCRIBE output that could not be read")
    return out


def db2_query(stmt: str) -> tuple[list[dsntiaul.Column], list[list[str]]]:
    """A SELECT on the case's Db2: its columns from DESCRIBE, its rows from a delimited EXPORT (order kept)."""
    described = columns(db2._clp(f"DESCRIBE {stmt}")[1])
    path = f"/tmp/gg_dsntiaul_{os.getpid()}.del"
    _, out = db2._clp(f"EXPORT TO {path} OF DEL {stmt}", check=False)
    if "SQL3105N" not in out:  # the export's own success message (it ends in N like an error's)
        raise Unsupported(f"Db2 could not export the SELECT: {out.strip()[-300:]}")
    raw = subprocess.run(["docker", "exec", db2.CONTAINER, "sh", "-c", f"cat {path} && rm -f {path}"],  # noqa: S603, S607
                         capture_output=True, check=True, timeout=600).stdout  # fmt: skip
    return described, list(csv.reader(io.StringIO(raw.decode("utf-8"), newline="")))


def _left(job_dir: Path) -> dict[str, bytes]:
    """The datasets a Spring run left, by the model's names: a GDG base is a directory, its generations `BASE.GnnnnVnn`."""
    out = {p.name: p.read_bytes() for p in job_dir.iterdir() if p.is_file()}
    for base in (p for p in job_dir.iterdir() if p.is_dir()):
        out.update({f"{base.name}.{g.name}": g.read_bytes() for g in base.iterdir()})
    return out


def can_run_java(db2_jar: bool = True) -> bool:
    """A JDK, the Spring jars and (for a job that uses Db2) the Db2 JDBC jar are all here."""
    return bool(
        jdk_bin()
        and (JAR.is_file() or not db2_jar)
        and spring.classpath() is not None
        and shutil.which("javac")
        and shutil.which("java")
    )


def run_generated(
    work: Path,
    case: dict[str, Any] | None,
    jcl: Path,
    job: str,
    sources: dict[str, tuple[int, bytes]],
    jvm: tuple[str, ...],
    written_by: Path | None = None,
    modes: tuple[str, ...] = ("strict", "skip"),
) -> dict[str, Any]:
    """The forge's generated Spring Batch job of this one JCL, run (strict) from the source datasets, on the case's Db2
    (no `case`: a job with no Db2 step): its result, COMPLETED with no failed step, or refused by name. `written_by` is
    another JCL of the estate that writes a source: the DCB its DDs state for it joins the facts the forge reads."""
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    estate = work / "estate"
    (estate / "jcl").mkdir(parents=True, exist_ok=True)
    (estate / "cbl").mkdir(exist_ok=True)  # the utility is IBM's: the job has no program of the estate to stub
    shutil.copyfile(jcl, estate / "jcl" / jcl.name)
    seeds = {}
    (work / "seeds" / "src").mkdir(parents=True, exist_ok=True)
    for dsn, (reclen, held) in sources.items():
        (work / "seeds" / "src" / dsn).write_bytes(held)
        seeds[dsn] = {"lrecl": reclen, "chain_feed": {"case": "src", "dd": dsn}}
    if written_by is not None:
        shutil.copyfile(written_by, estate / "jcl" / written_by.name)
    ir = load_galaxy_ir(scan_to_db(estate, work / "scan"))
    dcb = {}
    for d in ir.job_dds() if written_by is not None else ():
        if d["file"] == f"jcl/{written_by.name}" and d.get("dsn") in sources and d.get("lrecl") and d.get("recfm"):
            dcb[d["dsn"]] = {"job": job, "lrecl": d["lrecl"], "recfm": d["recfm"]}
    # the JCL alone has no COBOL job, so the forge would only list this one (#10492): it is asked for by name
    forge = spring.forge_estate(ir, estate, "cbl", {job: jcl.name}, datasets=dcb, utility_jobs=(job,))
    shutil.rmtree(work / "datasets", ignore_errors=True)
    shutil.rmtree(work / "build", ignore_errors=True)
    try:
        ran = spring.run_forged(forge, {}, work / "datasets", work / "build", seeds, outputs=work / "seeds",
                                modes=modes, jvm=(*(db2.java_props(case).split() if case else ()), *jvm),
                                extra_jars=(JAR,) if case else ())  # fmt: skip
    except RuntimeError as e:
        raise Refused(f"the generated job did not run: {str(e).strip()[-600:]}") from e
    jobs = (ran or {}).get("strict", {})
    if len(jobs) != 1:
        raise Refused(f"the forge generated {len(jobs)} jobs for the JCL, not one")
    ((name, result),) = jobs.items()
    if failed := [f"{step}: {why}" for step, (_, why) in result["steps"].items() if why]:
        raise Refused(f"the generated job failed at {failed[0][:300]}")
    if result["status"] != "COMPLETED":
        raise Refused(f"the generated job {name} ended {result['status']}")
    made = [st.name for j in forge.applications if j.job == job for st in j.steps]
    return {**result, "generated_job": {"job": job, "steps": made, "ran": [n for n in made if n in result["steps"]]}}


def java_runner(
    work: Path,
    case: dict[str, Any],
    jcl: Path,
    job: str,
    sources: dict[str, tuple[int, bytes]],
    seen: dict[str, Any] | None = None,
) -> Callable[[], dict[str, bytes]] | None:
    """The forge's generated Spring Batch job of this one JCL, run on the case's Db2 from the same source datasets;
    None with no JDK, no Db2 JDBC jar or no Spring jars. `seen` gets the run's `generated_job` (S3 reads it)."""
    if not can_run_java():
        return None

    def run() -> dict[str, bytes]:
        # the sources are EBCDIC
        got = run_generated(work, case, jcl, job, sources, ("-Dgitgalaxy.data.charset=IBM037",))
        if seen is not None:
            seen["generated_job"] = got["generated_job"]
        (job_dir,) = (work / "datasets" / "strict").iterdir()
        return _left(job_dir)

    return run


def compare(
    data: dict[str, tuple[int | None, bytes]], java: dict[str, bytes]
) -> tuple[bool, dict[str, dict[str, int]]]:
    """Every dataset the model leaves against every one the generated job leaves: the names and every byte."""
    outputs, ok = {}, set(java) == set(data)
    for dsn in sorted(set(data) | set(java)):
        lrecl, held = data.get(dsn, (None, b""))
        theirs = java.get(dsn, b"")
        size = lrecl or max(len(held), len(theirs), 1)
        ours, other = ([x[i : i + size] for i in range(0, len(x), size)] for x in (held, theirs))
        equal = sum(a == b for a, b in zip(ours, other, strict=False))
        outputs[dsn] = {"equal": equal, "records": max(len(ours), len(other))}
        ok &= dsn in data and dsn in java and held == theirs
    return ok, outputs


ASSUMED = "F7: IBM states no DSNTIAUL record bytes, both sides ASSUME them (never proven)"


def run(
    job: dict[str, Any],
    step: dict[str, Any],
    outputs: dict[str, dict[str, bytes]],
    report: dict[str, Any],
    corpus: Path,
    work: Path,
    cobol_only: bool,
    chain: Any = None,
) -> bool:
    """Run the job case's one DSNTIAUL job on both sides. False when it differs or is refused."""
    name, spec = step["case"], step["dsntiaul"]
    entry: dict[str, Any] = {"case": name, "program": "DSNTIAUL", "ok": False, "rc": 0}
    report["steps"].append(entry)
    prefix = len(harness.CORPUS_PREFIX)
    jcl_job = str(step.get("job", job["job"]))
    feeds = (work / "feeds" / name).resolve()
    work = (work / f"step{len(report['steps'])}-{name}").resolve()
    work.mkdir(parents=True, exist_ok=True)
    try:
        jcl = corpus / spec["jcl"][prefix:]
        steps = deck(read_source(jcl).text, jcl_job)
        sources = {}
        for dsn, source in spec["sources"].items():
            held = (corpus / source["file"][prefix:]).read_bytes()
            if len(held) % source["reclen"]:
                raise Unsupported(f"source {dsn} is not whole records of {source['reclen']} bytes")
            sources[dsn] = (source["reclen"], held)
        seed = work / "seed.sql"  # the corpus's own members, joined at run time: no corpus text is committed
        seed.write_text("\n".join(read_source(corpus / m).text for m in spec["db2"]["seed"]), encoding="latin-1")
        case = {"name": jcl_job.lower(), "db2": {**spec["db2"], "seed": str(seed)}}
        own = case
        case, fed = job_db2.hand_over(case, step, outputs, corpus, feeds)
        db2.hold_lock()
        db2.create(case, corpus)
        db2.reset(case, corpus)
        data, ran, _ = run_deck(steps, sources, db2_query)
        for dsn, reclen in spec.get("leaves", {}).items():
            if data.get(dsn, (None, b""))[0] != reclen:
                raise Unsupported(f"the job leaves no {dsn} of {reclen}-byte records")
        outputs[name] = {dsn: held for dsn, (_, held) in data.items()}
        entry.update(ran=ran, assumed=[ASSUMED], **({"fed": fed} if fed else {}),
                     datasets={dsn: len(held) // lrecl for dsn, (lrecl, held) in data.items() if lrecl})  # fmt: skip
        java = None if cobol_only else java_runner(work / "java", case, jcl, jcl_job, sources, entry)
        if java is None:
            entry.update(ok=True, **({"cobol_only": True} if cobol_only else {"model_only": True}))
            return True
        if chain and (table_seed := chain.tables(step, own, outputs, corpus, feeds.with_name(f"{name}-java"))):
            db2.reset(
                {**case, "db2": table_seed}, corpus
            )  # #8888 `java_chain`: the generated job unloads what Java left
        left = java()
        if chain:
            chain.left(step, left)
        ok, compared = compare(data, left)
        entry.update(ok=ok, outputs=compared)
        return ok
    except (Refused, Unsupported) as refusal:
        entry["stopped"] = str(refusal)
        return False
