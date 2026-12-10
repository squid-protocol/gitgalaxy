"""A JCL job whose program step is IBM's DSNTIAUL under IKJEFT01 as a job case (#10497, CardDemo TRANEXTR):

    {"kind": "job", "job": "TRANEXTR", "corpus": "...",
     "steps": [{"case": "tranextr", "dsntiaul": {
         "jcl": "@corpus/<jcl>",
         "db2": {"ddl": [...], "seed": [...], "tables": [...]},     # corpus-relative, run on a real Db2 in this order
         "sources": {DSN: {"file": "@corpus/<file>", "reclen": n}}  # the datasets that exist before the job
     }}]}

EVERY step of the corpus JCL runs, in JCL order, from the one deck (`// SET` symbols substituted). IEBGENER and IEFBR14
are the job harness's own models (`equivalence_job._iebgener` / `_iefbr14`) and have no Java side. IKJEFT01 must run
DSNTIAUL (`det/tso.py`): the oracle is the model `det/dsntiaul.py` over the Db2 CLP, the Java side
`cobolrt/job/Dsntiaul.java` over JDBC, both on the same real Db2, compared DD by DD, LRECL and record bytes. With no
JDK or no Db2 JDBC jar the step is `model_only`. The record bytes are ASSUMED (register F7: IBM states none), so the step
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
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import equivalence_db2 as db2  # noqa: E402
import equivalence_gdg as gdg  # noqa: E402
import equivalence_job as harness  # noqa: E402
from equivalence_gdg import Unsupported  # noqa: E402
from javac_server import javac as javac_run  # noqa: E402
from javac_server import jdk_bin  # noqa: E402

from gitgalaxy.core import job_flow  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import dsntiaul, tso  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402

_SPEC_KEYS = {"jcl", "db2", "sources"}
_CONDS = ("(0,NE)", "(4,LT)")  # both false where every earlier step ended 0
_SYSOUT_DDS = ("SYSTSPRT", "SYSPRINT", "SYSUDUMP")
_SYSREC = re.compile(r"SYSREC[0-9]{2}")
_SYMBOL = re.compile(r"&([A-Z@#$][A-Z0-9@#$]{0,7})\.?")
_NEW_GENERATION = re.compile(r"\b(DSN(?:AME)?=)([^,\s()]+)\(\+1\)")
_DESCRIBED = re.compile(r"^\s*(\d{3})\s+([A-Z][A-Z -]*?)\s{2,}(\d+)(?:\s*,\s*\d+)?\s", re.M)
_RT = Path(__file__).resolve().parents[2] / "gitgalaxy/tools/cobol_to_java/det/cobolrt/job/Dsntiaul.java"
JAR = Path.home() / ".m2" / "repository" / Path(*db2.JCC[0].split("."), db2.JCC[1], db2.JCC[2]) / "-".join(db2.JCC[1:])
JAR = JAR.with_name(JAR.name + ".jar")

_DRIVER = """package p.cobolrt.job;

import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.DriverManager;
import java.util.LinkedHashMap;
import java.util.Map;

public final class DsntiaulRun {
    public static void main(String[] args) throws Exception {
        Map<String, Boolean> dds = new LinkedHashMap<>();
        for (int i = 3; i < args.length; i++) {
            String[] dd = args[i].split("=", 2);
            dds.put(dd[0], Boolean.valueOf(dd[1]));
        }
        try (Connection db = DriverManager.getConnection(System.getProperty("gitgalaxy.db2.url"),
                System.getProperty("gitgalaxy.db2.user"), System.getProperty("gitgalaxy.db2.password"))) {
            for (Map.Entry<String, Dsntiaul.Unload> e
                    : Dsntiaul.run(args[0], Files.readString(Path.of(args[1])), db, dds).entrySet()) {
                try (var out = Files.newOutputStream(Path.of(args[2], e.getKey()))) {
                    for (byte[] record : e.getValue().records) {
                        out.write(record);
                    }
                }
                System.out.println(e.getKey() + " " + e.getValue().lrecl);
            }
        }
    }
}
"""


def check(job: dict[str, Any], step: dict[str, Any]) -> None:
    """The case's shape; the JCL itself is read, and refused, when the case runs."""
    name, spec = step["case"], step["dsntiaul"]
    if len(job.get("steps", [])) != 1 or set(step) - {"case", "dsntiaul"}:
        raise Unsupported(f"step {name}: a dsntiaul step is its job case's only step, with nothing wired to it")
    if not job.get("job") or not job.get("corpus"):
        raise Unsupported(f"step {name}: a dsntiaul job case needs 'job' (the JCL's JOB) and 'corpus'")
    if not isinstance(spec, dict) or set(spec) != _SPEC_KEYS or set(spec["db2"]) != {"ddl", "seed", "tables"}:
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
                if key not in ("REGION", "TIME"):
                    raise Unsupported(f"JCL step {name}: EXEC {key or val}={val} is not modelled")
            steps.append((name, program, {}))
            last_dd = ""
        elif op == "DD":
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


def java_runner(work: Path, case: dict[str, Any]) -> Callable[[dict[str, Any]], dict[str, tuple[int, bytes]]] | None:
    """Compile the Java twin and its driver; None with no JDK or no Db2 JDBC jar."""
    bin_dir = jdk_bin()
    if bin_dir is None or not JAR.is_file():
        return None
    src = work / "src" / "p" / "cobolrt" / "job"
    src.mkdir(parents=True, exist_ok=True)
    (src / "Dsntiaul.java").write_text(read_source(_RT).text.replace("__PACKAGE__", "p"), encoding="utf-8")
    (src / "DsntiaulRun.java").write_text(_DRIVER, encoding="utf-8")
    javac_run([str(bin_dir / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes"),
               str(src / "Dsntiaul.java"), str(src / "DsntiaulRun.java")], check=True)  # fmt: skip

    def run(call: dict[str, Any]) -> dict[str, tuple[int, bytes]]:
        out = work / call["step"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "sysin").write_text(call["sysin"], encoding="utf-8")
        argv = [str(bin_dir / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8",
                *db2.java_props(case).split(), "-cp", f"{work / 'classes'}{os.pathsep}{JAR}",
                "p.cobolrt.job.DsntiaulRun", call["parms"], str(out / "sysin"), str(out),
                *(f"{dd}={str(dummy).lower()}" for dd, dummy in call["dds"].items())]  # fmt: skip
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", check=False, timeout=600)  # noqa: S603
        if proc.returncode:
            raise Refused(f"the Java step failed: {proc.stderr.strip()[:300]}")
        written = (line.split() for line in proc.stdout.splitlines() if line.startswith("SYSREC"))
        return {dd: (int(lrecl), (out / dd).read_bytes()) for dd, lrecl in written}

    return run


def compare(call: dict[str, Any], java: dict[str, tuple[int, bytes]]) -> tuple[bool, dict[str, dict[str, int]]]:
    """The model's data sets against the Java step's: names, LRECL and every record byte."""
    outputs, ok = {}, set(java) == set(call["written"])
    for dd, unload in call["written"].items():
        lrecl, held = java.get(dd, (0, b""))
        theirs = [held[i : i + lrecl] for i in range(0, len(held), lrecl)] if lrecl else []
        equal = sum(a == b for a, b in zip(unload.records, theirs, strict=False)) if lrecl == unload.lrecl else 0
        records = max(len(unload.records), len(theirs))
        outputs[f"{call['step']}.{dd}"] = {"equal": equal, "records": records}
        ok &= lrecl == unload.lrecl and held == b"".join(unload.records)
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
) -> bool:
    """Run the job case's one DSNTIAUL job on both sides. False when it differs or is refused."""
    name, spec = step["case"], step["dsntiaul"]
    entry: dict[str, Any] = {"case": name, "program": "DSNTIAUL", "ok": False, "rc": 0}
    report["steps"].append(entry)
    prefix = len(harness.CORPUS_PREFIX)
    work = (work / f"step1-{name}").resolve()
    work.mkdir(parents=True, exist_ok=True)
    try:
        steps = deck(read_source(corpus / spec["jcl"][prefix:]).text, job["job"])
        sources = {}
        for dsn, source in spec["sources"].items():
            held = (corpus / source["file"][prefix:]).read_bytes()
            if len(held) % source["reclen"]:
                raise Unsupported(f"source {dsn} is not whole records of {source['reclen']} bytes")
            sources[dsn] = (source["reclen"], held)
        seed = work / "seed.sql"  # the corpus's own members, joined at run time: no corpus text is committed
        seed.write_text("\n".join(read_source(corpus / m).text for m in spec["db2"]["seed"]), encoding="latin-1")
        case = {"name": job["job"].lower(), "db2": {**spec["db2"], "seed": str(seed)}}
        db2.hold_lock()
        db2.create(case, corpus)
        db2.reset(case, corpus)
        data, ran, calls = run_deck(steps, sources, db2_query)
        outputs[name] = {dsn: held for dsn, (_, held) in data.items()}
        entry.update(ran=ran, assumed=[ASSUMED],
                     datasets={dsn: len(held) // lrecl for dsn, (lrecl, held) in data.items() if lrecl})  # fmt: skip
        java = None if cobol_only else java_runner(work, case)
        if java is None:
            entry.update(ok=True, **({"cobol_only": True} if cobol_only else {"model_only": True}))
            return True
        ok, compared = True, {}
        for call in calls:
            same, per_dd = compare(call, java(call))
            ok &= same
            compared.update(per_dd)
        entry.update(ok=ok, outputs=compared)
        return ok
    except (Refused, Unsupported) as refusal:
        entry["stopped"] = str(refusal)
        return False
