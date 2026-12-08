"""Fact channel: file_control (#3383)."""

import json
from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _ticks

_FILE_CONTROL_DDL = """
            CREATE TABLE IF NOT EXISTS file_control_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                select_name TEXT,
                assign_name TEXT,
                organization TEXT,
                access_mode TEXT,
                record_key TEXT,
                alternate_keys TEXT,
                relative_key TEXT,
                file_status TEXT,
                fd_copies TEXT,
                line_number INTEGER,
                rerun TEXT,
                fd_clauses TEXT,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


def _file_control_select(cursor, has_table, has_column):
    # #7065: `rerun` is NULL on a baseline written before it existed.
    rerun = (
        "fc.rerun"
        if has_table(cursor, "file_control_data") and has_column(cursor, "file_control_data", "rerun")
        else "NULL AS rerun"
    )
    # #4890: `fd_clauses` is NULL on a baseline written before it existed.
    fd_clauses = (
        "fc.fd_clauses"
        if has_table(cursor, "file_control_data") and has_column(cursor, "file_control_data", "fd_clauses")
        else "NULL AS fd_clauses"
    )
    return (
        'SELECT fd.file_path AS _fp, fc.select_name, fc.assign_name AS "assign", fc.organization, '  # noqa: S608 -- rerun / fd_clauses are one of two literals; values are bound
        "fc.access_mode, fc.record_key, fc.alternate_keys, fc.relative_key, fc.file_status, fc.fd_copies, "
        f'fc.line_number AS "line", {rerun}, {fd_clauses} '
        "FROM file_control_data fc JOIN file_data fd ON fc.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY fc.id"
    )


_AUDIT_SECTION = AuditSection(
    "file_control",
    "File Control",
    (
        ("Select", "select_name"),
        ("Assign", "assign"),
        ("Organization", "organization"),
        ("Access Mode", "access_mode"),
        ("Record Key", "record_key"),
        ("Alternate Keys", "alternate_keys"),
        ("Relative Key", "relative_key"),
        ("File Status", "file_status"),
        ("FD Copies", "fd_copies"),
        _LINE,
    ),
)


def _line_keyed_files(f: dict[str, Any]) -> list[str]:
    # #3455: keyed files.
    keyed = [x for x in (f.get("file_control") or []) if x.get("record_key") or x.get("relative_key")]
    if not keyed:
        return []
    labels = [
        f"{x.get('select_name')} {x.get('organization') or '?'}/{x.get('access_mode') or '?'} key {x.get('record_key') or x.get('relative_key')}"
        for x in keyed
    ]
    return [f"- **Keyed files:** {_ticks(labels, 8)}"]


CHANNEL = FactChannel(
    name="file_control",
    ir_field="file_control",
    table="file_control_data",
    ddl=_FILE_CONTROL_DDL,
    extra_columns=(("rerun TEXT",), ("fd_clauses TEXT",)),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_file_control_file_id ON file_control_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_file_control_snapshot ON file_control_data(repo_name, commit_hash);",
    ),
    payload_key="file_control",
    columns=(
        "select_name",
        "assign_name",
        "organization",
        "access_mode",
        "record_key",
        "alternate_keys",
        "relative_key",
        "file_status",
        "fd_copies",
        "line_number",
        "rerun",
        "fd_clauses",
    ),
    to_row=lambda f: (
        f.get("select_name"),
        f.get("assign"),
        f.get("organization"),
        f.get("access_mode"),
        f.get("record_key"),
        f.get("alternate_keys"),
        f.get("relative_key"),
        f.get("file_status"),
        f.get("fd_copies"),
        int(f.get("line", 0) or 0),
        json.dumps(f["rerun"]) if f.get("rerun") else None,
        json.dumps(f["fd_clauses"]) if f.get("fd_clauses") else None,
    ),
    restore_select=_file_control_select,
    to_payload=lambda r: {
        "select_name": r["select_name"],
        "assign": r["assign"],
        "organization": r["organization"],
        "access_mode": r["access_mode"],
        "record_key": r["record_key"],
        "alternate_keys": r["alternate_keys"],
        "relative_key": r["relative_key"],
        "file_status": r["file_status"],
        "fd_copies": r["fd_copies"],
        "line": int(r["line"] or 0),
        **({"rerun": json.loads(r["rerun"])} if r["rerun"] else {}),
        **({"fd_clauses": json.loads(r["fd_clauses"])} if r["fd_clauses"] else {}),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("file_control", _line_keyed_files),
    llm_order=12,
)
