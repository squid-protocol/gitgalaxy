"""Fact channel: cics_task (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import (
    _LINE,
    AuditSection,
    FactChannel,
    FactLine,
    FactSummary,
    _count_by,
    _more,
    _ticks,
    _with_record_cell,
)

_CICS_TASK_DDL = """
            CREATE TABLE IF NOT EXISTS cics_task_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                verb TEXT,
                target_kind TEXT,
                target_operand TEXT,
                target_name TEXT,
                target_resolution TEXT,
                target_candidates TEXT,
                channel_operand TEXT,
                channel_name TEXT,
                token TEXT,
                record_clause TEXT,
                record_name TEXT,
                timing TEXT,
                attributes TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "cics_tasks",
    "CICS Tasks",
    (
        ("Verb", "verb"),
        ("Target Kind", "target_kind"),
        ("Operand", "operand"),
        ("Name", "name"),
        ("Resolution", "resolution"),
        ("Candidates", "candidates"),
        ("Channel Operand", "channel_operand"),
        ("Channel", "channel"),
        ("Token", "token"),
        ("Record Clause", "record_clause"),
        ("Record", "record"),
        ("Timing", "timing"),
        ("Attributes", "attributes"),
        _LINE,
    ),
)


def _summary_tasks(carriers: list[dict[str, Any]]) -> str | None:
    task_ops = [t for f in carriers for t in (f.get("cics_tasks") or [])]
    if not task_ops:
        return None
    verbs = ", ".join(f"`{n}` {v}" for v, n in sorted(_count_by(task_ops, "verb").items()))
    return (
        f"- **CICS task control:** `{len(task_ops)}` commands ({verbs}); child transid (or its "
        "STRING-built pattern), channel, CHILD/REQID token and timing in `cics_task_data`.\n"
    )


def _line_tasks(f: dict[str, Any]) -> list[str]:
    # #3449: CICS task control -- each distinct verb and target.
    tasks = f.get("cics_tasks") or []
    if not tasks:
        return []
    task_labels: list[str] = []
    for t in tasks:
        target = t.get("name") or t.get("candidates") or t.get("operand")
        label = f"{t.get('verb')} {target}" if target else str(t.get("verb"))
        if label not in task_labels:
            task_labels.append(label)
    return [f"- **CICS task control:** {_ticks(task_labels, 12)}{_more(task_labels, 12, ' more')}"]


CHANNEL = FactChannel(
    name="cics_task",
    ir_field="cics_tasks",
    table="cics_task_data",
    ddl=_CICS_TASK_DDL,
    extra_columns=(("record_cell TEXT",),),  # #5119: the BLL cell a SET(cell) row names
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_cics_task_file_id ON cics_task_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_cics_task_target ON cics_task_data(verb, target_name);",
        "CREATE INDEX IF NOT EXISTS idx_cics_task_snapshot ON cics_task_data(repo_name, commit_hash);",
    ),
    payload_key="cics_tasks",
    columns=(
        "verb",
        "target_kind",
        "target_operand",
        "target_name",
        "target_resolution",
        "target_candidates",
        "channel_operand",
        "channel_name",
        "token",
        "record_clause",
        "record_name",
        "timing",
        "attributes",
        "line_number",
        "record_cell",
    ),
    to_row=lambda t: (
        t.get("verb"),
        t.get("target_kind"),
        t.get("operand"),
        t.get("name"),
        t.get("resolution"),
        t.get("candidates"),
        t.get("channel_operand"),
        t.get("channel"),
        t.get("token"),
        t.get("record_clause"),
        t.get("record"),
        t.get("timing"),
        t.get("attributes"),
        int(t.get("line", 0) or 0),
        t.get("record_cell"),
    ),
    restore_select=lambda cursor, _has_table, has_column: _with_record_cell(
        cursor,
        has_column,
        "cics_task_data",
        "ct",
        "SELECT fd.file_path AS _fp, ct.verb, ct.target_kind, ct.target_operand AS operand, "
        "ct.target_name AS name, ct.target_resolution AS resolution, ct.target_candidates AS candidates, "
        "ct.channel_operand, ct.channel_name AS channel, ct.token, ct.record_clause, "
        "ct.record_name AS record, ct.timing, ct.attributes, ct.line_number AS line",
        "FROM cics_task_data ct JOIN file_data fd ON ct.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY ct.id",
    ),
    to_payload=lambda r: {
        "verb": r["verb"],
        "target_kind": r["target_kind"],
        "operand": r["operand"],
        "name": r["name"],
        "resolution": r["resolution"],
        "candidates": r["candidates"],
        "channel_operand": r["channel_operand"],
        "channel": r["channel"],
        "token": r["token"],
        "record_clause": r["record_clause"],
        "record": r["record"],
        "timing": r["timing"],
        "attributes": r["attributes"],
        "line": int(r["line"] or 0),
        **({"record_cell": r["record_cell"]} if r["record_cell"] else {}),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("cics_tasks", _line_tasks),
    llm_summary=FactSummary("cics_tasks", _summary_tasks),
    llm_order=10,
)
