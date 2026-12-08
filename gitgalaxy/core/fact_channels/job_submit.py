"""Fact channel: job_submit (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _ticks

_JOB_SUBMIT_DDL = """
            CREATE TABLE IF NOT EXISTS job_submit_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                kind TEXT,
                step_name TEXT,
                submit_name TEXT,
                target_kind TEXT,
                target TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "job_submits",
    "Job Submission",
    (
        ("Kind", "kind"),
        ("Step", "step"),
        ("Name", "name"),
        ("Target Kind", "target_kind"),
        ("Target", "target"),
        _LINE,
    ),
)


def _line_submits(f: dict[str, Any]) -> list[str]:
    # #3448: what this file submits to the internal reader.
    parts = []
    for j in f.get("job_submits") or []:
        if j.get("kind") == "JOB":
            parts.append(f"JOB {j.get('name') or '?'}")
        elif j.get("kind") == "EXEC":
            parts.append(f"EXEC {j.get('target_kind')}={j.get('target')}")
        else:
            parts.append(f"INTRDR {j.get('name')}<-{j.get('target') or '?'}")
    return [f"- **Job submission:** {_ticks(parts, 12)}"] if parts else []


CHANNEL = FactChannel(
    name="job_submit",
    ir_field="job_submits",
    table="job_submit_data",
    ddl=_JOB_SUBMIT_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_job_submit_file_id ON job_submit_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_job_submit_snapshot ON job_submit_data(repo_name, commit_hash);",
    ),
    payload_key="job_submits",
    columns=("kind", "step_name", "submit_name", "target_kind", "target", "line_number"),
    to_row=lambda j: (
        j.get("kind"),
        j.get("step"),
        j.get("name"),
        j.get("target_kind"),
        j.get("target"),
        int(j.get("line", 0) or 0),
    ),
    restore_select=(
        "SELECT fd.file_path AS _fp, js.kind, js.step_name AS step, js.submit_name AS name, "
        "js.target_kind, js.target, js.line_number AS line "
        "FROM job_submit_data js JOIN file_data fd ON js.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY js.id"
    ),
    to_payload=lambda r: {
        "kind": r["kind"],
        "step": r["step"],
        "name": r["name"],
        "target_kind": r["target_kind"],
        "target": r["target"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("job_submits", _line_submits),
    llm_order=10,
)
