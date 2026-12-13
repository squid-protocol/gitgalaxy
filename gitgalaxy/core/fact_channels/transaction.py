"""Fact channel: transaction (#3383)."""

from gitgalaxy.core.fact_channels._base import FactChannel

_TRANSACTION_DDL = """
            CREATE TABLE IF NOT EXISTS transaction_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                transid TEXT,
                program TEXT,
                group_name TEXT,
                profile TEXT,
                dst_file_id INTEGER,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE,
                FOREIGN KEY(dst_file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


def _transaction_select(_cursor, _has_table, _has_column):
    # #3211-followup: restored per deck so an unchanged .csd/JCL keeps its transactions through a
    # delta scan. `group_name` is aliased to the extractor's `group` payload key; `resolved_path` /
    # `dst_file_id` are NOT restored (resolution is repo-wide and redone every scan).
    return (
        "SELECT fd.file_path AS _fp, td.transid, td.program, td.group_name AS _group, "
        "td.profile, td.line_number AS line "
        "FROM transaction_data td JOIN file_data fd ON td.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY td.id"
    )


CHANNEL = FactChannel(
    name="transaction",
    ir_field="transactions",
    table="transaction_data",
    resolved=True,
    ddl=_TRANSACTION_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_transaction_file_id ON transaction_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_transaction_transid ON transaction_data(transid);",
        "CREATE INDEX IF NOT EXISTS idx_transaction_snapshot ON transaction_data(repo_name, commit_hash);",
    ),
    payload_key="transaction_defs",
    columns=("transid", "program", "group_name", "profile", "dst_file_id", "line_number"),
    to_row=lambda txn, path_to_file_id: (
        txn.get("transid"),
        txn.get("program"),
        txn.get("group"),
        txn.get("profile"),
        path_to_file_id.get(txn.get("resolved_path") or ""),
        int(txn.get("line", 0) or 0),
    ),
    restore_select=_transaction_select,
    to_payload=lambda r: {
        "transid": r["transid"],
        "program": r["program"],
        "group": r["_group"],
        "profile": r["profile"],
        "line": int(r["line"] or 0),
    },
)
