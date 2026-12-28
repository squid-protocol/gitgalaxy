"""Fact channel: temporal_verb (#11521)."""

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

_TEMPORAL_VERB_DDL = """
            CREATE TABLE IF NOT EXISTS temporal_verb_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                verb TEXT,
                source_verb TEXT,
                target TEXT,
                token TEXT,
                timing TEXT,
                detail TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "temporal_verbs",
    "Temporal Verbs",
    (
        ("Verb", "verb"),
        ("Source Verb", "source_verb"),
        _when((("target", "Target"), ("token", "Token"), ("timing", "Timing"), ("detail", "Detail")), _set),
        _LINE,
    ),
)


def _line_temporal_verbs(f: dict[str, Any]) -> list[str]:
    rows = f.get("temporal_verbs") or []
    if not rows:
        return []
    shown = []
    for r in rows[:8]:
        target = r.get("target")
        label = (
            f"{r.get('verb')}({r.get('source_verb')}:{target})"
            if target
            else f"{r.get('verb')}({r.get('source_verb')})"
        )
        shown.append(f"`{label}`")
    return [f"- **Temporal verbs:** {', '.join(shown)}{_more(rows, 8)}"]


def _summary_temporal_verbs(files: list[dict[str, Any]]) -> str | None:
    all_rows = [r for f in files for r in (f.get("temporal_verbs") or [])]
    if not all_rows:
        return None
    counts = _count_by(all_rows, "verb")
    parts = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items()))
    return f"- **Temporal verbs:** {len(all_rows)} ({parts})"


CHANNEL = FactChannel(
    name="temporal_verb",
    ir_field="temporal_verbs",
    table="temporal_verb_data",
    ddl=_TEMPORAL_VERB_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_temporal_verb_file_id ON temporal_verb_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_temporal_verb_snapshot ON temporal_verb_data(repo_name, commit_hash);",
        "CREATE INDEX IF NOT EXISTS idx_temporal_verb_verb ON temporal_verb_data(verb);",
    ),
    payload_key="temporal_verbs",
    columns=("verb", "source_verb", "target", "token", "timing", "detail", "line_number"),
    to_row=lambda v: (
        v.get("verb"),
        v.get("source_verb"),
        v.get("target"),
        v.get("token"),
        v.get("timing"),
        v.get("detail"),
        int(v.get("line", 0) or 0),
    ),
    restore_select=(
        "SELECT fd.file_path AS _fp, tv.verb, tv.source_verb, tv.target, tv.token, "
        'tv.timing, tv.detail, tv.line_number AS "line" '
        "FROM temporal_verb_data tv JOIN file_data fd ON tv.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY tv.id"
    ),
    to_payload=lambda r: {
        "verb": r["verb"],
        "source_verb": r["source_verb"],
        "target": r["target"],
        "token": r["token"],
        "timing": r["timing"],
        "detail": r["detail"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("temporal_verbs", _line_temporal_verbs, volume=False),
    llm_summary=FactSummary("temporal_verbs", _summary_temporal_verbs),
    llm_order=101,
)
