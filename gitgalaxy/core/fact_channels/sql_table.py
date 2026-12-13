"""Fact channel: sql_table (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, FactSummary, _count_by

_SQL_TABLE_DDL = """
            CREATE TABLE IF NOT EXISTS sql_table_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                table_name TEXT,
                table_line INTEGER,
                colno INTEGER,
                column_name TEXT,
                sql_type TEXT,
                length INTEGER,
                scale INTEGER,
                nullable INTEGER,
                attributes TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "sql_tables",
    "SQL Tables",
    (
        ("Table", "table"),
        ("Column No", "colno"),
        ("Column", "name"),
        ("SQL Type", "sql_type"),
        ("Length", "length"),
        ("Scale", "scale"),
        ("Nullable", "nullable"),
        ("Attributes", "attributes"),
        _LINE,
    ),
)


def _summary_sql_tables(carriers: list[dict[str, Any]]) -> str | None:
    total = sum(len(f.get("sql_tables") or []) for f in carriers)
    if not total:
        return None
    return (
        f"- **DB2 schemas:** `{total}` columns of `EXEC SQL DECLARE ... TABLE` "
        "(inline or DCLGEN members), full shape in `sql_table_data`.\n"
    )


def _line_sql_tables(f: dict[str, Any]) -> list[str]:
    # #3344: DB2 DECLARE TABLE schemas -- table name + column count only.
    sql_cols = f.get("sql_tables") or []
    if not sql_cols:
        return []
    labels = [f"`{t} ({n} cols)`" for t, n in _count_by(sql_cols, "table").items()]
    return [f"- **DB2 tables declared:** {', '.join(labels[:12])}"]


CHANNEL = FactChannel(
    name="sql_table",
    differential="sql_table",
    ir_field="sql_tables",
    table="sql_table_data",
    ddl=_SQL_TABLE_DDL,
    extra_columns=(),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_sql_table_file_id ON sql_table_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_sql_table_name ON sql_table_data(table_name);",
        "CREATE INDEX IF NOT EXISTS idx_sql_table_snapshot ON sql_table_data(repo_name, commit_hash);",
    ),
    payload_key="sql_tables",
    columns=(
        "table_name",
        "table_line",
        "colno",
        "column_name",
        "sql_type",
        "length",
        "scale",
        "nullable",
        "attributes",
        "line_number",
    ),
    to_row=lambda c: (
        c.get("table"),
        int(c.get("table_line", 0) or 0),
        int(c.get("colno", 0) or 0),
        c.get("name"),
        c.get("sql_type"),
        c.get("length"),
        c.get("scale"),
        1 if c.get("nullable", True) else 0,
        c.get("attributes"),
        int(c.get("line", 0) or 0),
    ),
    restore_select=(
        'SELECT fd.file_path AS _fp, st.table_name AS "table", st.table_line, st.colno, st.column_name AS name, '
        "st.sql_type, st.length, st.scale, st.nullable, st.attributes, st.line_number AS line "
        "FROM sql_table_data st JOIN file_data fd ON st.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY st.id"
    ),
    to_payload=lambda r: {
        "table": r["table"],
        "table_line": int(r["table_line"] or 0),
        "colno": int(r["colno"] or 0),
        "name": r["name"],
        "sql_type": r["sql_type"],
        "length": r["length"],
        "scale": r["scale"],
        "nullable": bool(r["nullable"]),
        "attributes": r["attributes"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("sql_tables", _line_sql_tables),
    llm_summary=FactSummary("sql_tables", _summary_sql_tables),
    llm_order=10,
)
