"""Fact channel: entry_point (#3383)."""

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel

_ENTRY_POINT_DDL = """
            CREATE TABLE IF NOT EXISTS entry_point_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                kind TEXT,
                entry_name TEXT,
                params TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "entry_points",
    "Entry Points",
    (("Kind", "kind"), ("Entry", "entry_name"), ("Params", "params"), _LINE),
    where=lambda e: e.get("params") or e.get("kind") == "ENTRY",
)


CHANNEL = FactChannel(
    name="entry_point",
    ir_field="entry_points",
    table="entry_point_data",
    ddl=_ENTRY_POINT_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_entry_point_file_id ON entry_point_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_entry_point_snapshot ON entry_point_data(repo_name, commit_hash);",
    ),
    payload_key="entry_points",
    columns=("kind", "entry_name", "params", "line_number"),
    to_row=lambda e: (e.get("kind"), e.get("entry_name"), e.get("params"), int(e.get("line", 0) or 0)),
    restore_select=(
        'SELECT fd.file_path AS _fp, ep.kind, ep.entry_name, ep.params, ep.line_number AS "line" '
        "FROM entry_point_data ep JOIN file_data fd ON ep.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY ep.id"
    ),
    to_payload=lambda r: {
        "kind": r["kind"],
        "entry_name": r["entry_name"],
        "params": r["params"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
)
