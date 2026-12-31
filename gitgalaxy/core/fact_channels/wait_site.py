"""Fact channel: wait_site (#12650)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import (
    _LINE,
    AuditSection,
    FactChannel,
    FactLine,
    FactSummary,
    _count_by,
    _more,
)

_WAIT_SITE_DDL = """
            CREATE TABLE IF NOT EXISTS wait_site_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                wait_kind TEXT,
                construct TEXT,
                limit_source TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


def _line_wait_sites(f: dict[str, Any]) -> list[str]:
    rows = f.get("wait_sites") or []
    if not rows:
        return []
    shown = [f"`{r.get('wait_kind')}:{r.get('construct')}` ({r.get('limit')})" for r in rows[:8]]
    return [f"- **Waits on:** {', '.join(shown)}{_more(rows, 8)}"]


def _summary_wait_sites(files: list[dict[str, Any]]) -> str | None:
    rows = [r for f in files for r in (f.get("wait_sites") or [])]
    if not rows:
        return None
    kinds = ", ".join(f"{k}: {v}" for k, v in sorted(_count_by(rows, "wait_kind").items()))
    no_limit = sum(1 for r in rows if r.get("limit") in ("none", "unlimited"))
    return f"- **Calls that wait:** {len(rows)} ({kinds}; {no_limit} with no limit seen)"


CHANNEL = FactChannel(
    name="wait_site",
    ir_field="wait_sites",
    table="wait_site_data",
    ddl=_WAIT_SITE_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_wait_site_file_id ON wait_site_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_wait_site_snapshot ON wait_site_data(repo_name, commit_hash);",
    ),
    payload_key="wait_sites",
    columns=("wait_kind", "construct", "limit_source", "line_number"),
    to_row=lambda w: (w.get("wait_kind"), w.get("construct"), w.get("limit"), int(w.get("line", 0) or 0)),
    restore_select=(
        'SELECT fd.file_path AS _fp, ws.wait_kind, ws.construct, ws.limit_source AS "limit", '
        'ws.line_number AS "line" '
        "FROM wait_site_data ws JOIN file_data fd ON ws.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY ws.id"
    ),
    to_payload=lambda r: {
        "wait_kind": r["wait_kind"],
        "construct": r["construct"],
        "limit": r["limit"],
        "line": int(r["line"] or 0),
    },
    audit_section=AuditSection(
        "wait_sites",
        "Wait Sites",
        (("Kind", "wait_kind"), ("Construct", "construct"), ("Limit", "limit"), _LINE),
    ),
    llm_line=FactLine("wait_sites", _line_wait_sites, volume=False),
    llm_summary=FactSummary("wait_sites", _summary_wait_sites),
    llm_order=100,
    validated=False,  # hidden until the blind test passes (#12651)
)
