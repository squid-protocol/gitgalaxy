"""Fact channel: cics_resource (#3383)."""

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

_CICS_RESOURCE_DDL = """
            CREATE TABLE IF NOT EXISTS cics_resource_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                verb TEXT,
                resource_kind TEXT,
                access TEXT,
                name_operand TEXT,
                resource_name TEXT,
                name_resolution TEXT,
                name_candidates TEXT,
                qualifier_operand TEXT,
                qualifier TEXT,
                record_clause TEXT,
                record_name TEXT,
                attributes TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "cics_resources",
    "CICS Resources",
    (
        ("Verb", "verb"),
        ("Kind", "kind"),
        ("Access", "access"),
        ("Operand", "operand"),
        ("Name", "name"),
        ("Resolution", "resolution"),
        ("Candidates", "candidates"),
        ("Qualifier Operand", "qualifier_operand"),
        ("Qualifier", "qualifier"),
        ("Record Clause", "record_clause"),
        ("Record", "record"),
        ("Attributes", "attributes"),
        _LINE,
    ),
)


def _summary_cics(carriers: list[dict[str, Any]]) -> str | None:
    cics_ops = [op for f in carriers for op in (f.get("cics_resources") or [])]
    if not cics_ops:
        return None
    kinds = ", ".join(f"`{n}` {k}" for k, n in sorted(_count_by(cics_ops, "kind").items()))
    return (
        f"- **CICS operations:** `{len(cics_ops)}` EXEC CICS operations naming a resource ({kinds}); "
        "verb, direction, VALUE-resolved name and INTO/FROM record in `cics_resource_data`.\n"
    )


def _line_cics(f: dict[str, Any]) -> list[str]:
    # #3351-#3354: CICS resources -- each distinct KIND name (access set);
    # the per-command rows are in cics_resource_data.
    cics = f.get("cics_resources") or []
    if not cics:
        return []
    touched: dict[str, set] = {}
    for op in cics:
        name = op.get("name") or (f"{op.get('operand')}?" if op.get("operand") else "?")
        touched.setdefault(f"{op.get('kind')} {name}", set()).add(op.get("access") or "?")
    labels = [f"{k} ({'/'.join(sorted(v))})" for k, v in touched.items()]
    return [f"- **CICS operations:** {_ticks(labels, 12)}{_more(labels, 12, ' more')}"]


CHANNEL = FactChannel(
    name="cics_resource",
    differential="cics",
    ir_field="cics_resources",
    table="cics_resource_data",
    ddl=_CICS_RESOURCE_DDL,
    extra_columns=(("record_cell TEXT",),),  # #5119: the BLL cell a SET(cell) row names
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_cics_resource_file_id ON cics_resource_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_cics_resource_name ON cics_resource_data(resource_kind, resource_name);",
        "CREATE INDEX IF NOT EXISTS idx_cics_resource_snapshot ON cics_resource_data(repo_name, commit_hash);",
    ),
    payload_key="cics_resources",
    columns=(
        "verb",
        "resource_kind",
        "access",
        "name_operand",
        "resource_name",
        "name_resolution",
        "name_candidates",
        "qualifier_operand",
        "qualifier",
        "record_clause",
        "record_name",
        "attributes",
        "line_number",
        "record_cell",
    ),
    to_row=lambda op: (
        op.get("verb"),
        op.get("kind"),
        op.get("access"),
        op.get("operand"),
        op.get("name"),
        op.get("resolution"),
        op.get("candidates"),
        op.get("qualifier_operand"),
        op.get("qualifier"),
        op.get("record_clause"),
        op.get("record"),
        op.get("attributes"),
        int(op.get("line", 0) or 0),
        op.get("record_cell"),
    ),
    restore_select=lambda cursor, _has_table, has_column: _with_record_cell(
        cursor,
        has_column,
        "cics_resource_data",
        "cr",
        "SELECT fd.file_path AS _fp, cr.verb, cr.resource_kind AS kind, cr.access, "
        "cr.name_operand AS operand, cr.resource_name AS name, cr.name_resolution AS resolution, "
        "cr.name_candidates AS candidates, cr.qualifier_operand, cr.qualifier, cr.record_clause, "
        "cr.record_name AS record, cr.attributes, cr.line_number AS line",
        "FROM cics_resource_data cr JOIN file_data fd ON cr.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY cr.id",
    ),
    to_payload=lambda r: {
        "verb": r["verb"],
        "kind": r["kind"],
        "access": r["access"],
        "operand": r["operand"],
        "name": r["name"],
        "resolution": r["resolution"],
        "candidates": r["candidates"],
        "qualifier_operand": r["qualifier_operand"],
        "qualifier": r["qualifier"],
        "record_clause": r["record_clause"],
        "record": r["record"],
        "attributes": r["attributes"],
        "line": int(r["line"] or 0),
        **({"record_cell": r["record_cell"]} if r["record_cell"] else {}),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("cics_resources", _line_cics),
    llm_summary=FactSummary("cics_resources", _summary_cics),
    llm_order=10,
)
