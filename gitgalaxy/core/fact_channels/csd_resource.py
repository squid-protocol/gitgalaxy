"""Fact channel: csd_resource (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import (
    _LINE,
    AuditSection,
    FactChannel,
    FactLine,
    FactSummary,
    _count_by,
    _more,
    _not_none,
    _ticks,
    _when,
)

_CSD_RESOURCE_DDL = """
            CREATE TABLE IF NOT EXISTS csd_resource_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                resource_type TEXT,
                resource_name TEXT,
                group_name TEXT,
                dsname TEXT,
                ddname TEXT,
                record_format TEXT,
                key_length INTEGER,
                record_size INTEGER,
                queue_type TEXT,
                plan TEXT,
                db2_entry TEXT,
                transid TEXT,
                program TEXT,
                attributes TEXT,
                line_number INTEGER,
                source TEXT,
                macro_table TEXT,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


def _csd_resource_select(cursor, _has_table, has_column):
    return (
        "SELECT fd.file_path AS _fp, cr.resource_type, cr.resource_name AS name, "
        'cr.group_name AS "group", cr.dsname, cr.ddname, cr.record_format, cr.key_length, '
        "cr.record_size, cr.queue_type, cr.plan, cr.db2_entry, cr.transid, cr.program, "
        "cr.attributes, cr.line_number AS line, "
        # #5120: a pre-#5120 baseline has no provenance columns; its rows are CSD.
        + (
            "cr.source, cr.macro_table "
            if has_column(cursor, "csd_resource_data", "source")
            else "NULL AS source, NULL AS macro_table "
        )
        + "FROM csd_resource_data cr JOIN file_data fd ON cr.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY cr.id"
    )


_AUDIT_SECTION = AuditSection(
    "csd_resources",
    "CSD Resources",
    (
        ("Type", "resource_type"),
        ("Name", "name"),
        ("Group", "group"),
        _when(
            (
                ("dsname", "DSNAME"),
                ("ddname", "DDNAME"),
                ("record_format", "Record Format"),
                ("key_length", "Key Length"),
                ("record_size", "Record Size"),
                ("queue_type", "Queue Type"),
                ("plan", "Plan"),
                ("db2_entry", "DB2 Entry"),
                ("transid", "Transid"),
                ("program", "Program"),
            ),
            _not_none,
        ),
        # #5120: provenance only for a macro-table row, so CSD rows are unchanged.
        lambda r: {"Source": "MACRO", "Macro Table": r.get("macro_table")} if r.get("source") == "MACRO" else {},
        ("Attributes", "attributes"),
        _LINE,
    ),
)


def _summary_csd(carriers: list[dict[str, Any]]) -> str | None:
    total = sum(len(f.get("csd_resources") or []) for f in carriers)
    if not total:
        return None
    return (
        f"- **CICS resources:** `{total}` CSD `DEFINE` records (FILE→DSNAME, TDQUEUE, "
        "DB2TRAN→DB2ENTRY→PLAN, MAPSET, LIBRARY, ...), full attributes in `csd_resource_data`.\n"
    )


def _line_csd(f: dict[str, Any]) -> list[str]:
    # #3356: CSD resources -- a count per type, then the join-carrying
    # definitions (a FILE's dataset, a TDQUEUE's DD/dataset, a DB2 plan).
    csd = f.get("csd_resources") or []
    if not csd:
        return []
    out = [
        "- **CSD resources:** " + ", ".join(f"`{t} x{n}`" for t, n in sorted(_count_by(csd, "resource_type").items()))
    ]
    joins = []
    for r in csd:
        target = r.get("dsname") or r.get("ddname") or r.get("plan") or r.get("db2_entry")
        if target and r.get("resource_type") in ("FILE", "TDQUEUE", "DB2ENTRY", "DB2TRAN", "DB2CONN"):
            joins.append(f"{r.get('resource_type')} {r.get('name')}→{target}")
    if joins:
        out.append(f"- **CICS bindings:** {_ticks(joins, 12)}{_more(joins, 12)}")
    return out


CHANNEL = FactChannel(
    name="csd_resource",
    differential="csd_deck",
    ir_field="csd_resources",
    table="csd_resource_data",
    ddl=_CSD_RESOURCE_DDL,
    extra_columns=(("source TEXT", "macro_table TEXT"),),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_csd_resource_file_id ON csd_resource_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_csd_resource_name ON csd_resource_data(resource_type, resource_name);",
        "CREATE INDEX IF NOT EXISTS idx_csd_resource_snapshot ON csd_resource_data(repo_name, commit_hash);",
    ),
    payload_key="csd_resources",
    columns=(
        "resource_type",
        "resource_name",
        "group_name",
        "dsname",
        "ddname",
        "record_format",
        "key_length",
        "record_size",
        "queue_type",
        "plan",
        "db2_entry",
        "transid",
        "program",
        "attributes",
        "line_number",
        "source",
        "macro_table",
    ),
    to_row=lambda r: (
        r.get("resource_type"),
        r.get("name"),
        r.get("group"),
        r.get("dsname"),
        r.get("ddname"),
        r.get("record_format"),
        r.get("key_length"),
        r.get("record_size"),
        r.get("queue_type"),
        r.get("plan"),
        r.get("db2_entry"),
        r.get("transid"),
        r.get("program"),
        r.get("attributes"),
        int(r.get("line", 0) or 0),
        r.get("source") or "CSD",
        r.get("macro_table"),
    ),
    restore_select=_csd_resource_select,
    to_payload=lambda r: {
        "resource_type": r["resource_type"],
        "name": r["name"],
        "group": r["group"],
        "dsname": r["dsname"],
        "ddname": r["ddname"],
        "record_format": r["record_format"],
        "key_length": r["key_length"],
        "record_size": r["record_size"],
        "queue_type": r["queue_type"],
        "plan": r["plan"],
        "db2_entry": r["db2_entry"],
        "transid": r["transid"],
        "program": r["program"],
        "attributes": r["attributes"],
        "line": int(r["line"] or 0),
        **({"source": r["source"], "macro_table": r["macro_table"]} if r["source"] == "MACRO" else {}),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("csd_resources", _line_csd),
    llm_summary=FactSummary("csd_resources", _summary_csd),
    llm_order=10,
)
