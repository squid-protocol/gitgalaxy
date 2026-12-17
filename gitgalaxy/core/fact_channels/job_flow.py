"""Fact channel: job_flow (#3383)."""

import json
from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _not_none, _when

_JOB_FLOW_DDL = """
            CREATE TABLE IF NOT EXISTS job_flow_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                kind TEXT,
                job_name TEXT,
                step_ordinal INTEGER,
                step_name TEXT,
                program TEXT,
                proc_name TEXT,
                cond TEXT,
                if_cond TEXT,
                in_proc TEXT,
                dd_name TEXT,
                dsn TEXT,
                disp TEXT,
                generation TEXT,
                line_number INTEGER,
                disp_normal TEXT,
                sysout TEXT,
                if_chain TEXT,
                symbols TEXT,
                disp_abnormal TEXT,
                gdgbias TEXT,
                typrun TEXT,
                chkpt TEXT,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


def _job_flow_select(cursor, has_table, has_column):
    # Each healed column is NULL on a baseline written before it existed (#3622 disp_normal, #3710
    # runs / runs_via / systsin_member, #3624 parm, #4268 instream and lrecl / recfm).
    present = has_table(cursor, "job_flow_data")

    def col(probe, *names):
        if present and has_column(cursor, "job_flow_data", probe):
            return ", ".join(f"jf.{n}" for n in names)
        return ", ".join(f"NULL AS {n}" for n in names)

    healed = ", ".join(
        (
            col("disp_normal", "disp_normal"),
            col("runs", "runs", "runs_via", "systsin_member"),
            col("parm", "parm"),
            col("instream", "instream"),
            col("lrecl", "lrecl", "recfm"),
            col("sysout", "sysout"),
            col("restart", "restart", "restart_checkid", "rd", "parm_overrides", "cond_overrides"),
            col("output_params", "output_params", "output_refs"),
            col("if_chain", "if_chain"),
            col("symbols", "symbols"),
            col("disp_abnormal", "disp_abnormal", "gdgbias"),
            col("typrun", "typrun"),
            col("chkpt", "chkpt"),
        )
    )
    return (
        'SELECT fd.file_path AS _fp, jf.kind, jf.job_name AS "name", jf.step_ordinal, jf.step_name, jf.program, '  # noqa: S608 -- healed is built from literals; values are bound
        'jf.proc_name AS "proc", jf.cond, jf.if_cond, jf.in_proc, jf.dd_name, jf.dsn, jf.disp, jf.generation, '
        'jf.line_number AS "line", '
        f"{healed} "
        "FROM job_flow_data jf JOIN file_data fd ON jf.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY jf.id"
    )


_AUDIT_SECTION = AuditSection(
    "job_flow",
    "Job Flow",
    (
        ("Kind", "kind"),
        _when(
            (
                ("name", "Job"),
                ("step_ordinal", "Step Ordinal"),
                ("step_name", "Step"),
                ("program", "Program"),
                ("proc", "Proc"),
                ("parm", "Parm"),
                ("cond", "COND"),
                ("if_cond", "IF"),
                ("rd", "RD"),
                ("restart", "Restart"),
                ("restart_checkid", "Restart Checkid"),
                ("in_proc", "In Proc"),
                ("dd_name", "DD"),
                ("dsn", "DSN"),
                ("disp", "DISP"),
                ("generation", "Generation"),
                ("sysout", "SYSOUT"),
                ("lrecl", "LRECL"),
                ("recfm", "RECFM"),
            ),
            _not_none,
        ),
        _LINE,
    ),
)


def _line_job_flow(f: dict[str, Any]) -> list[str]:
    # #3451: the job's step sequence and what it creates.
    flow = f.get("job_flow") or []
    steps = [x for x in flow if x.get("kind") == "STEP" and not x.get("in_proc")]
    if not steps:
        return []
    seq = [
        f"{x.get('step_name') or '?'}={x.get('program') or ('PROC ' + str(x.get('proc')))}"
        + (" (cond)" if x.get("cond") or x.get("if_cond") else "")
        for x in steps
    ]
    made = sorted(
        {
            x["dsn"]
            for x in flow
            if x.get("kind") == "DD" and (x.get("disp") in ("NEW", "MOD") or x.get("generation") == "+1")
        }
    )
    return [
        f"- **Job flow:** {' -> '.join(f'`{s_}`' for s_ in seq[:10])}"
        + (f"; creates {', '.join(f'`{d}`' for d in made[:6])}" if made else "")
    ]


CHANNEL = FactChannel(
    name="job_flow",
    ir_field="job_flow",
    table="job_flow_data",
    ddl=_JOB_FLOW_DDL,
    extra_columns=(
        ("disp_normal TEXT",),
        ("runs TEXT", "runs_via TEXT", "systsin_member TEXT"),
        ("parm TEXT",),
        ("instream TEXT",),
        ("lrecl INTEGER", "recfm TEXT"),
        ("sysout TEXT",),
        ("restart TEXT", "restart_checkid TEXT", "rd TEXT", "parm_overrides TEXT", "cond_overrides TEXT"),
        ("output_params TEXT", "output_refs TEXT"),
        ("if_chain TEXT",),  # #8886
        ("symbols TEXT",),  # #4891
        ("disp_abnormal TEXT", "gdgbias TEXT"),  # #4891
        ("typrun TEXT",),  # #10065
        ("chkpt TEXT",),  # #4891
    ),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_job_flow_file_id ON job_flow_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_job_flow_dsn ON job_flow_data(dsn);",
        "CREATE INDEX IF NOT EXISTS idx_job_flow_snapshot ON job_flow_data(repo_name, commit_hash);",
    ),
    payload_key="job_flow",
    columns=(
        "kind",
        "job_name",
        "step_ordinal",
        "step_name",
        "program",
        "proc_name",
        "cond",
        "if_cond",
        "in_proc",
        "dd_name",
        "dsn",
        "disp",
        "generation",
        "line_number",
        "disp_normal",
        "runs",
        "runs_via",
        "systsin_member",
        "parm",
        "instream",
        "lrecl",
        "recfm",
        "sysout",
        "restart",
        "restart_checkid",
        "rd",
        "parm_overrides",
        "cond_overrides",
        "output_params",
        "output_refs",
        "if_chain",
        "symbols",
        "disp_abnormal",
        "gdgbias",
        "typrun",
        "chkpt",
    ),
    to_row=lambda j: (
        j.get("kind"),
        j.get("name"),
        int(j["step_ordinal"]) if j.get("step_ordinal") is not None else None,
        j.get("step_name"),
        j.get("program"),
        j.get("proc"),
        j.get("cond"),
        j.get("if_cond"),
        j.get("in_proc"),
        j.get("dd_name"),
        j.get("dsn"),
        j.get("disp"),
        j.get("generation"),
        int(j.get("line", 0) or 0),
        j.get("disp_normal"),  # #3622
        j.get("runs"),  # #3710
        j.get("runs_via"),
        j.get("systsin_member"),
        j.get("parm"),  # #3624
        j.get("instream"),  # #4268
        j.get("lrecl"),  # #4268
        j.get("recfm"),
        j.get("sysout"),  # #7065
        j.get("restart"),
        j.get("restart_checkid"),
        j.get("rd"),
        json.dumps(j["parm_overrides"]) if j.get("parm_overrides") else None,
        json.dumps(j["cond_overrides"]) if j.get("cond_overrides") else None,
        json.dumps(j["output_params"]) if j.get("output_params") else None,
        json.dumps(j["output_refs"]) if j.get("output_refs") else None,
        json.dumps(j["if_chain"]) if j.get("if_chain") else None,  # #8886
        json.dumps(j["symbols"]) if j.get("symbols") else None,  # #4891
        j.get("disp_abnormal"),  # #4891
        j.get("gdgbias"),
        j.get("typrun"),  # #10065
        j.get("chkpt"),  # #4891
    ),
    restore_select=_job_flow_select,
    to_payload=lambda r: {
        "kind": r["kind"],
        "name": r["name"],
        "step_ordinal": int(r["step_ordinal"]) if r["step_ordinal"] is not None else None,
        "step_name": r["step_name"],
        "program": r["program"],
        "proc": r["proc"],
        "cond": r["cond"],
        "if_cond": r["if_cond"],
        "in_proc": r["in_proc"],
        "dd_name": r["dd_name"],
        "dsn": r["dsn"],
        "disp": r["disp"],
        "generation": r["generation"],
        "line": int(r["line"] or 0),
        **({"disp_normal": r["disp_normal"]} if r["disp_normal"] else {}),
        **{
            k: r[k]
            for k in ("runs", "runs_via", "systsin_member", "parm", "instream", "lrecl", "recfm", "sysout")
            if r[k]
        },
        **{
            k: json.loads(r[k])
            for k in ("parm_overrides", "cond_overrides", "output_params", "output_refs", "if_chain", "symbols")
            if r[k]
        },
        **{
            k: r[k] for k in ("restart", "restart_checkid", "rd", "disp_abnormal", "gdgbias", "typrun", "chkpt") if r[k]
        },
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("job_flow", _line_job_flow),
    llm_order=12,
)
