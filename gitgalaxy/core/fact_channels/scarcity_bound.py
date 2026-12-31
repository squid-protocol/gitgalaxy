"""Fact channel: scarcity_bound (#11519)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import (
    _LINE,
    AuditSection,
    FactChannel,
    FactLine,
    FactSummary,
    _count_by,
    _more,
    _set,
    _when,
)

_SCARCITY_BOUND_DDL = """
            CREATE TABLE IF NOT EXISTS scarcity_bound_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                bound_kind TEXT,
                construct TEXT,
                literal TEXT,
                unit TEXT,
                symbolic INTEGER,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "scarcity_bounds",
    "Scarcity Bounds",
    (
        ("Kind", "bound_kind"),
        ("Construct", "construct"),
        ("Literal", "literal"),
        _when((("unit", "Unit"),), _set),
        ("Symbolic", "symbolic"),
        _LINE,
    ),
)


def _line_scarcity_bounds(f: dict[str, Any]) -> list[str]:
    rows = f.get("scarcity_bounds") or []
    if not rows:
        return []
    shown = []
    for r in rows[:8]:
        tag = " (symbolic)" if r.get("symbolic") else ""
        shown.append(f"`{r.get('bound_kind')}:{r.get('construct')}={r.get('literal')}`{tag}")
    return [f"- **Scarcity bounds:** {', '.join(shown)}{_more(rows, 8)}"]


def _summary_scarcity_bounds(files: list[dict[str, Any]]) -> str | None:
    all_rows = [r for f in files for r in (f.get("scarcity_bounds") or [])]
    if not all_rows:
        return None
    counts = _count_by(all_rows, "bound_kind")
    parts = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items()))
    symbolic = sum(1 for r in all_rows if r.get("symbolic"))
    return f"- **Scarcity bounds:** {len(all_rows)} ({parts}; {symbolic} symbolic)"


CHANNEL = FactChannel(
    name="scarcity_bound",
    ir_field="scarcity_bounds",
    table="scarcity_bound_data",
    ddl=_SCARCITY_BOUND_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_scarcity_bound_file_id ON scarcity_bound_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_scarcity_bound_snapshot ON scarcity_bound_data(repo_name, commit_hash);",
        "CREATE INDEX IF NOT EXISTS idx_scarcity_bound_kind ON scarcity_bound_data(bound_kind);",
    ),
    payload_key="scarcity_bounds",
    columns=("bound_kind", "construct", "literal", "unit", "symbolic", "line_number"),
    to_row=lambda b: (
        b.get("bound_kind"),
        b.get("construct"),
        b.get("literal"),
        b.get("unit"),
        int(bool(b.get("symbolic"))),
        int(b.get("line", 0) or 0),
    ),
    restore_select=(
        "SELECT fd.file_path AS _fp, sb.bound_kind, sb.construct, sb.literal, sb.unit, "
        'sb.symbolic, sb.line_number AS "line" '
        "FROM scarcity_bound_data sb JOIN file_data fd ON sb.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY sb.id"
    ),
    to_payload=lambda r: {
        "bound_kind": r["bound_kind"],
        "construct": r["construct"],
        "literal": r["literal"],
        "unit": r["unit"],
        "symbolic": bool(r["symbolic"]),
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("scarcity_bounds", _line_scarcity_bounds, volume=False),
    llm_summary=FactSummary("scarcity_bounds", _summary_scarcity_bounds),
    llm_order=100,
    validated=False,  # 33 of 40 sampled rows were right; 36 were needed (#11526)
)
