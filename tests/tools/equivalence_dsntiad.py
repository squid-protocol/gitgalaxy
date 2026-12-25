"""A JCL job that builds and fills a Db2 schema with IBM's DSNTIAD as a job case (#11322; GenApp GENADB2, the two HCZMDB2):

    {"kind": "job", "job": "GENADB2", "corpus": "...",
     "steps": [{"case": "genadb2", "dsntiad": {
         "jcl": "@corpus/<jcl>",
         "installer": "@corpus/<rexx>"}}]}        only where the JCL holds install placeholders (`<DB2DBID>`)

The reference is Db2 itself (Db2 for Linux, not z/OS): the command line processor runs each step's SYSIN as `det/dsntiad.py`
reads it. The Java side is the forge's generated Spring Batch job of the same JCL. Each side starts from a database without the
job's tables. Compared, from Db2's own catalog and tables: every table's columns (type, length, nulls, default, identity),
every key and foreign key, every index's columns, every table privilege of PUBLIC, every row; and the job's return code.

In an operating cycle (`"cycle": true`, #11324) it is one step of the chain: it names its JCL `job` and, in `"leaves"`, every
table it makes; the steps after it are fed those tables (`equivalence_job_db2.py`) as the reference side left them.

`installer`: the JCL is run as the estate's own customisation leaves it, each `<NAME>` replaced by the `NAME = 'value'` the
REXX ships. A JCL that is not installed holds no SQL that can run, and the forge keeps its stub for it.

ASSUMED (register Q12), so the job is never `proven` on this alone: the z/OS-only statements and clauses the model leaves out,
listed in the report as `left_out`; EBCDIC text; the SYSPRINT report; and the return code of a statement that fails.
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
from equivalence_gdg import Unsupported  # noqa: E402

from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import dsntiad, tso  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402

ASSUMED = (
    "Q12: no z/OS Db2 runs here; the z/OS-only statements and clauses are left out and listed, the rest is compared on Db2 "
    "for Linux"
)
_SETTING = re.compile(r"^([A-Z][A-Z0-9]*)\s*=\s*'([^']*)'\s*$", re.M)
_HOLE = re.compile(r"<([A-Z][A-Z0-9]*)>")
_TABLE = re.compile(r"CREATE\s+TABLE\s+([\w$#@]+\.[\w$#@]+)", re.I)


def check(job: dict[str, Any], step: dict[str, Any]) -> None:
    """The case's shape; the JCL itself is read, and refused, when the case runs."""
    name, spec = step["case"], step["dsntiad"]
    leaves = spec.get("leaves") if isinstance(spec, dict) else None
    if job.get("cycle") is True:
        if not step.get("job") or set(step) != {"case", "job", "dsntiad"}:
            raise Unsupported(f"step {name}: a dsntiad step of a cycle names its JCL job and is fed nothing")
        if not leaves or not isinstance(leaves, list):
            raise Unsupported(f"step {name}: a dsntiad step of a cycle names the tables it leaves")
        spec = {k: v for k, v in spec.items() if k != "leaves"}
    elif len(job.get("steps", [])) != 1 or set(step) != {"case", "dsntiad"}:
        raise Unsupported(f"step {name}: a dsntiad step is its job case's only step, with nothing wired to it")
    if not job.get("job") or not job.get("corpus"):
        raise Unsupported(f"step {name}: a dsntiad job case needs 'job' (the JCL's JOB) and 'corpus'")
    if not isinstance(spec, dict) or not {"jcl"} <= set(spec) <= {"jcl", "installer"}:
        raise Unsupported(f"step {name}: dsntiad needs jcl, and may have installer")
    if any(not v.startswith(harness.CORPUS_PREFIX) for v in spec.values()):
        raise Unsupported(f"step {name}: dsntiad jcl and installer must be @corpus/<member>")


def installed(jcl: str, rexx: str) -> str:
    """The JCL with each `<NAME>` as the installer's REXX sets it."""
    settings = dict(_SETTING.findall(rexx.replace("\r\n", "\n")))
    if missing := sorted(set(_HOLE.findall(jcl)) - set(settings)):
        raise Unsupported(f"the installer sets no {missing[0]}")
    return _HOLE.sub(lambda m: settings[m[1]], jcl)


def decks(jcl: str, job: str) -> list[tuple[str, list[dsntiad.Action]]]:
    """(step, what its SYSIN does) of every step; each runs DSNTIAD with an in-stream SYSIN."""
    out = []
    for step, _, dds in unload.deck(jcl, job):
        sysin, systsin = (dds.get(d, ("", None))[1] for d in ("SYSIN", "SYSTSIN"))
        if sysin is None or systsin is None or (run := tso.parse(systsin)).program != "DSNTIAD" or run.parms:
            raise Unsupported(f"JCL step {step} is not DSNTIAD with an in-stream SYSIN and no PARMS")
        out.append((step, dsntiad.runnable(sysin)))
    return out


def query(sql: str) -> list[str]:
    """The rows of a query of one character column."""
    out = db2._clp(sql + ";")[1]
    return [ln.rstrip() for ln in out.splitlines() if ln.startswith("[")]


def _row(*columns: str) -> str:
    return " || ".join(f"'[' || COALESCE(VARCHAR({c}), 'NULL') || ']'" for c in columns)


def snapshot(tables: list[str]) -> dict[str, list[str]]:
    """What the job left: {kind of thing: its rows, sorted}, from Db2's catalog and the tables."""
    keys = [tuple(t.upper().split(".")) for t in tables]
    mine = " OR ".join(f"(TABSCHEMA = '{s}' AND TABNAME = '{t}')" for s, t in keys)
    of_key = "(SELECT CONSTNAME, TABSCHEMA, TABNAME, LISTAGG(COLNAME, ',') WITHIN GROUP (ORDER BY COLSEQ) AS COLS FROM SYSCAT.KEYCOLUSE GROUP BY CONSTNAME, TABSCHEMA, TABNAME)"  # fmt: skip
    joined = "K.CONSTNAME = C.CONSTNAME AND K.TABSCHEMA = C.TABSCHEMA AND K.TABNAME = C.TABNAME"
    ours = mine.replace("TABSCHEMA", "C.TABSCHEMA").replace("TABNAME", "C.TABNAME")
    held = {
        "columns": f"SELECT {_row('TABNAME', 'COLNO', 'COLNAME', 'TYPENAME', 'LENGTH', 'SCALE', 'NULLS', 'DEFAULT', 'IDENTITY', 'GENERATED')} FROM SYSCAT.COLUMNS WHERE {mine}",
        "identities": f"SELECT {_row('TABNAME', 'COLNAME', 'START', 'INCREMENT', 'CACHE')} FROM SYSCAT.COLIDENTATTRIBUTES WHERE {mine}",
        "keys": f"SELECT {_row('C.TABNAME', 'C.TYPE', 'K.COLS')} FROM SYSCAT.TABCONST C JOIN {of_key} K ON {joined} WHERE {ours}",
        "foreign_keys": f"SELECT {_row('C.TABNAME', 'C.REFTABNAME', 'K.COLS', 'C.PK_COLNAMES', 'C.DELETERULE', 'C.UPDATERULE')} FROM SYSCAT.REFERENCES C JOIN {of_key} K ON {joined} WHERE {ours}",
        "indexes": f"SELECT {_row('TABNAME', 'COLNAMES', 'UNIQUERULE')} FROM SYSCAT.INDEXES WHERE {mine}",
        "grants": f"SELECT {_row('TABNAME', 'CONTROLAUTH', 'ALTERAUTH', 'DELETEAUTH', 'INDEXAUTH', 'INSERTAUTH', 'REFAUTH', 'SELECTAUTH', 'UPDATEAUTH')} FROM SYSCAT.TABAUTH WHERE GRANTEE = 'PUBLIC' AND ({mine})",
    }  # fmt: skip
    out = {what: sorted(query(sql)) for what, sql in held.items()}
    db2._META.clear()
    db2._load_meta([".".join(k) for k in keys])
    for k in keys:
        table = ".".join(k)
        if not any(r.startswith(f"[{k[1]}]") for r in out["columns"]):
            out[f"rows {table}"] = ["no such table"]
            continue
        dump = db2._clp(db2.dump_query(table, db2.columns(table)) + ";")[1]
        out[f"rows {table}"] = sorted(ln.rstrip() for ln in dump.splitlines() if ln.startswith(("[", "NULL")))
    return out


def drop(tables: list[str]) -> None:
    db2._clp(
        "".join(f"DROP TABLE {t};\n" for t in tables), check=False
    )  # a table that is not there: only that DROP fails


def reference(steps: list[tuple[str, list[dsntiad.Action]]]) -> list[str]:
    """Run every step's SQL with Db2's command line processor; the warnings. An SQL error ends the case."""
    warned = []
    for step, actions in steps:
        sql = [re.sub(r"CURRENT\s+SQLID", "CURRENT SCHEMA", a.sql, count=1, flags=re.I) if a.sql[:3].upper() == "SET" else a.sql
               for a in actions if a.sql]  # fmt: skip
        try:
            out = db2._clp("".join(s + ";\n" for s in sql))[1]
        except db2.Db2ConnectError as e:
            raise SystemExit(f"Db2 could not be reached: {e}") from e  # never an SQL error of the job
        except RuntimeError as e:
            raise Unsupported(f"JCL step {step}: {e}") from e
        warned += [ln.split(" ")[0] for ln in out.splitlines() if re.match(r"SQL\d+W", ln)]
    return warned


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
    """Run the job case's one DSNTIAD job on both sides. False when it differs or is refused."""
    name, spec = step["case"], {k: v for k, v in step["dsntiad"].items() if k != "leaves"}
    leaves = step["dsntiad"].get("leaves")
    jcl_job = str(step.get("job", job["job"]))
    entry: dict[str, Any] = {"case": name, "program": "DSNTIAD", "ok": False, "assumed": [ASSUMED]}
    report["steps"].append(entry)
    work = (work / f"step{len(report['steps'])}-{name}").resolve()
    work.mkdir(parents=True, exist_ok=True)
    member = {k: corpus / v[len(harness.CORPUS_PREFIX) :] for k, v in spec.items()}
    tables: list[str] = []
    try:
        text = read_source(member["jcl"]).text
        if "installer" in member:
            text = installed(text, read_source(member["installer"]).text)
        jcl = work / (member["jcl"].name.lstrip("@"))
        jcl.write_text(text, encoding="latin-1")
        steps = decks(text, jcl_job)
        entry["left_out"] = sorted({x for _, actions in steps for a in actions for x in a.left_out})
        made = [m[1].upper() for _, actions in steps for a in actions if (m := _TABLE.match(a.sql))]
        if not made or len(set(made)) != len(made):
            raise Unsupported("the job makes no table, or one table twice")
        if leaves is not None and sorted(leaves) != sorted(made):
            raise Unsupported(
                f"the job makes {', '.join(sorted(made))}, the case says it leaves {', '.join(sorted(leaves))}"
            )
        db2.hold_lock()
        case: dict[str, Any] = {"name": jcl_job.lower(), "db2": {"ddl": [], "tables": []}}
        db2.create(case, corpus)  # the table space of the long rows, once a database
        tables = made
        drop(tables)
        warned = reference(steps)
        want = snapshot(tables)
        if leaves is not None and outputs is not None:
            outputs[name] = {f"DB2 {t}": dump for t, dump in db2.dumps(case, tables).items()}
        entry.update(statements=sum(bool(a.sql) for _, acts in steps for a in acts), warnings=sorted(set(warned)))
        if cobol_only or not unload.can_run_java():
            entry.update(ok=True, **({"cobol_only": True} if cobol_only else {"model_only": True}))
            return True
        drop(tables)
        got = unload.run_generated(work / "java", case, jcl, jcl_job, {}, (), modes=("strict",))
        entry["generated_job"] = got["generated_job"]
        ours = snapshot(tables)
        entry["return_code"] = {"expected": "RC=0", "java": got["exit"]}
        entry["compared"] = {what: {"equal": ours[what] == rows, "rows": len(rows)} for what, rows in want.items()}
        if diff := next((w for w in want if ours[w] != want[w]), None):
            entry["first_difference"] = {"what": diff, "db2": [r for r in want[diff] if r not in ours[diff]][:3],
                                         "java": [r for r in ours[diff] if r not in want[diff]][:3]}  # fmt: skip
        entry["ok"] = ours == want and got["exit"] == "RC=0"
        if chain and entry["ok"]:  # #8888 `java_chain`: the tables as the generated job left them
            chain.left(step, {f"DB2 {t}": dump for t, dump in db2.dumps(case, tables).items()})
        return bool(entry["ok"])
    except (Refused, Unsupported) as refusal:
        entry["stopped"] = str(refusal)
        return False
    finally:
        if tables:
            drop(tables)
