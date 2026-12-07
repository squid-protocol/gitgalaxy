"""Fact channel: compiler_options (#3383)."""

from typing import Any

from gitgalaxy.core.compiler_options import SEMANTIC_OPTIONS
from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _ticks

_COMPILER_OPTIONS_DDL = """
            CREATE TABLE IF NOT EXISTS compiler_options_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                option TEXT,
                value TEXT,
                written TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "compiler_options",
    "Compiler Options",
    (("Option", "option"), ("Value", "value"), ("Written", "written"), _LINE),
)


def _line_compiler_options(f: dict[str, Any]) -> list[str]:
    # #3828: the compiler options that change what the program computes (INTDATE, TRUNC ...).
    semantic = [o.get("written") for o in f.get("compiler_options") or [] if o.get("option") in SEMANTIC_OPTIONS]
    return [f"- **Compiler options:** {_ticks(semantic, 8)}"] if semantic else []


CHANNEL = FactChannel(
    name="compiler_options",
    ir_field="compiler_options",
    table="compiler_options_data",
    ddl=_COMPILER_OPTIONS_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_compiler_options_file_id ON compiler_options_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_compiler_options_snapshot ON compiler_options_data(repo_name, commit_hash);",
    ),
    payload_key="compiler_options",
    columns=("option", "value", "written", "line_number"),
    to_row=lambda o: (o.get("option"), o.get("value"), o.get("written"), int(o.get("line", 0) or 0)),
    restore_select=(
        'SELECT fd.file_path AS _fp, co.option, co.value, co.written, co.line_number AS "line" '
        "FROM compiler_options_data co JOIN file_data fd ON co.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY co.id"
    ),
    to_payload=lambda r: {
        "option": r["option"],
        "value": r["value"],
        "written": r["written"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("compiler_options", _line_compiler_options, volume=False),
    llm_order=11,
)
