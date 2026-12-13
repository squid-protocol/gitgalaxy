"""Fact channel: sql_statement (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, FactSummary

_SQL_STATEMENT_DDL = """
            CREATE TABLE IF NOT EXISTS sql_statement_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                stmt_ordinal INTEGER,
                verb TEXT,
                table_name TEXT,
                access TEXT,
                cursor_name TEXT,
                host_variables TEXT,
                line_number INTEGER,
                statement_text TEXT,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


def _sql_statement_select(cursor, has_table, has_column):
    # #3618 / #5736: a pre-#3618 baseline has no `statement_text`, a pre-#5736 one no `routine_name`;
    # their rows come back with NULL, the shape a re-extracted row has without them.
    def col(column, alias):
        if has_table(cursor, "sql_statement_data") and has_column(cursor, "sql_statement_data", column):
            return f"ss.{column} AS {alias}"
        return f"NULL AS {alias}"

    return (
        'SELECT fd.file_path AS _fp, ss.stmt_ordinal AS ordinal, ss.verb, ss.table_name AS "table", '  # noqa: S608 -- the column aliases are literals; values are bound
        f'ss.access, ss.cursor_name AS "cursor", ss.host_variables, ss.line_number AS line, '
        f"{col('statement_text', 'statement')}, {col('routine_name', 'routine')} "
        "FROM sql_statement_data ss JOIN file_data fd ON ss.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY ss.id"
    )


_AUDIT_SECTION = AuditSection(
    "sql_statements",
    "SQL Statements",
    (
        ("Statement", "ordinal"),
        ("Verb", "verb"),
        ("Table", "table"),
        ("Access", "access"),
        ("Cursor", "cursor"),
        ("Host Variables", "host_variables"),
        _LINE,
    ),
)


def _summary_sql_statements(carriers: list[dict[str, Any]]) -> str | None:
    sql_stmts = [s for f in carriers for s in (f.get("sql_statements") or [])]
    if not sql_stmts:
        return None
    n_stmts = len({(id(f), s.get("ordinal")) for f in carriers for s in (f.get("sql_statements") or [])})
    n_tables = len({s.get("table") for s in sql_stmts if s.get("table")})
    return (
        f"- **DB2 table access:** `{n_stmts}` embedded SQL statements touching `{n_tables}` tables "
        "(SELECT/INSERT/UPDATE/DELETE, cursors, host variables) in `sql_statement_data`; "
        "the program x table read/write matrix is `GalaxyIR.sql_table_access()`.\n"
    )


def _line_sql_statements(f: dict[str, Any]) -> list[str]:
    # #3446: table access -- per table, the distinct accesses (read/insert/...).
    access: dict[str, list[str]] = {}
    for st in f.get("sql_statements") or []:
        if st.get("table"):
            seen_access = access.setdefault(st["table"], [])
            if st.get("access") and st["access"] not in seen_access:
                seen_access.append(st["access"])
    if not access:
        return []
    labels = [f"`{t} ({'/'.join(a)})`" for t, a in access.items()]
    return [f"- **DB2 table access:** {', '.join(labels[:12])}"]


CHANNEL = FactChannel(
    name="sql_statement",
    ir_field="sql_statements",
    table="sql_statement_data",
    ddl=_SQL_STATEMENT_DDL,
    # #3618: the statement text; #5736: the routine a `CALL` names (schema.proc), NULL otherwise.
    extra_columns=(("statement_text TEXT",), ("routine_name TEXT",)),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_sql_statement_file_id ON sql_statement_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_sql_statement_table ON sql_statement_data(table_name);",
        "CREATE INDEX IF NOT EXISTS idx_sql_statement_snapshot ON sql_statement_data(repo_name, commit_hash);",
    ),
    payload_key="sql_statements",
    columns=(
        "stmt_ordinal",
        "verb",
        "table_name",
        "access",
        "cursor_name",
        "host_variables",
        "line_number",
        "statement_text",
        "routine_name",
    ),
    to_row=lambda s: (
        int(s.get("ordinal", 0) or 0),
        s.get("verb"),
        s.get("table"),
        s.get("access"),
        s.get("cursor"),
        s.get("host_variables"),
        int(s.get("line", 0) or 0),
        s.get("statement"),
        s.get("routine"),
    ),
    restore_select=_sql_statement_select,
    to_payload=lambda r: {
        "ordinal": int(r["ordinal"] or 0),
        "verb": r["verb"],
        "table": r["table"],
        "access": r["access"],
        "cursor": r["cursor"],
        "host_variables": r["host_variables"],
        "line": int(r["line"] or 0),
        "statement": r["statement"],
        **({"routine": r["routine"]} if r["routine"] else {}),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("sql_statements", _line_sql_statements),
    llm_summary=FactSummary("sql_statements", _summary_sql_statements),
    llm_order=10,
)
