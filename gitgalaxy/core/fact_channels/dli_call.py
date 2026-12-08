"""Fact channel: dli_call (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _set, _when

_DLI_CALL_DDL = """
            CREATE TABLE IF NOT EXISTS dli_call_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                interface TEXT,
                function TEXT,
                function_operand TEXT,
                pcb TEXT,
                io_area TEXT,
                segments TEXT,
                ssas TEXT,
                where_text TEXT,
                psb TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "dli_calls",
    "DL/I Calls",
    (
        ("Interface", "interface"),
        _when(
            (
                ("function", "Function"),
                ("function_operand", "Function Operand"),
                ("pcb", "PCB"),
                ("io_area", "IO Area"),
                ("segments", "Segments"),
                ("ssas", "SSAs"),
                ("where", "Where"),
                ("psb", "PSB"),
            ),
            _set,
        ),
        _LINE,
    ),
)


def _line_dli(f: dict[str, Any]) -> list[str]:
    # #3450: IMS DL/I calls -- each command / function and what it names.
    dli = f.get("dli_calls") or []
    if not dli:
        return []
    labels = []
    for d in dli:
        what = d.get("segments") or d.get("ssas") or d.get("psb") or ""
        labels.append(f"{d.get('function') or d.get('function_operand') or '?'} {what}".strip())
    return [f"- **IMS DL/I:** {', '.join(f'`{x}`' for x in dict.fromkeys(labels))}"]


CHANNEL = FactChannel(
    name="dli_call",
    ir_field="dli_calls",
    table="dli_call_data",
    ddl=_DLI_CALL_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_dli_call_file_id ON dli_call_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_dli_call_snapshot ON dli_call_data(repo_name, commit_hash);",
    ),
    payload_key="dli_calls",
    columns=(
        "interface",
        "function",
        "function_operand",
        "pcb",
        "io_area",
        "segments",
        "ssas",
        "where_text",
        "psb",
        "line_number",
    ),
    to_row=lambda d: (
        d.get("interface"),
        d.get("function"),
        d.get("function_operand"),
        d.get("pcb"),
        d.get("io_area"),
        d.get("segments"),
        d.get("ssas"),
        d.get("where"),
        d.get("psb"),
        int(d.get("line", 0) or 0),
    ),
    restore_select=(
        "SELECT fd.file_path AS _fp, dc.interface, dc.function, dc.function_operand, dc.pcb, dc.io_area, "
        'dc.segments, dc.ssas, dc.where_text AS "where", dc.psb, dc.line_number AS "line" '
        "FROM dli_call_data dc JOIN file_data fd ON dc.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY dc.id"
    ),
    to_payload=lambda r: {
        "interface": r["interface"],
        "function": r["function"],
        "function_operand": r["function_operand"],
        "pcb": r["pcb"],
        "io_area": r["io_area"],
        "segments": r["segments"],
        "ssas": r["ssas"],
        "where": r["where"],
        "psb": r["psb"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("dli_calls", _line_dli),
    llm_order=15,
)
