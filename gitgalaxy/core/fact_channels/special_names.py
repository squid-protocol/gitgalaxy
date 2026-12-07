"""Fact channel: special_names (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _ticks

_SPECIAL_NAMES_DDL = """
            CREATE TABLE IF NOT EXISTS special_names_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                clause TEXT,
                value TEXT,
                symbol TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "special_names",
    "Special Names",
    (("Clause", "clause"), ("Value", "value"), ("Symbol", "symbol"), _LINE),
)


def _line_special_names(f: dict[str, Any]) -> list[str]:
    # #3820: SPECIAL-NAMES that change what the PICs mean.
    special = f.get("special_names") or []
    if not special:
        return []
    labels = [
        f"CURRENCY '{n.get('value')}'" + (f" as '{n.get('symbol')}'" if n.get("symbol") != n.get("value") else "")
        if n.get("clause") == "CURRENCY"
        else f"{n.get('clause')} IS {n.get('value')}"
        for n in special
    ]
    return [f"- **Special names:** {_ticks(labels, 8)}"]


CHANNEL = FactChannel(
    name="special_names",
    ir_field="special_names",
    table="special_names_data",
    ddl=_SPECIAL_NAMES_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_special_names_file_id ON special_names_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_special_names_snapshot ON special_names_data(repo_name, commit_hash);",
    ),
    payload_key="special_names",
    columns=("clause", "value", "symbol", "line_number"),
    to_row=lambda n: (n.get("clause"), n.get("value"), n.get("symbol"), int(n.get("line", 0) or 0)),
    restore_select=(
        'SELECT fd.file_path AS _fp, sn.clause, sn.value, sn.symbol, sn.line_number AS "line" '
        "FROM special_names_data sn JOIN file_data fd ON sn.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY sn.id"
    ),
    to_payload=lambda r: {
        "clause": r["clause"],
        "value": r["value"],
        "symbol": r["symbol"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("special_names", _line_special_names, volume=False),
    llm_order=11,
)
