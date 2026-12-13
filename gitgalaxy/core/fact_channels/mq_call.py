"""Fact channel: mq_call (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _ticks

_MQ_CALL_DDL = """
            CREATE TABLE IF NOT EXISTS mq_call_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                verb TEXT,
                direction TEXT,
                queue_operand TEXT,
                queue_name TEXT,
                queue_resolution TEXT,
                queue_candidates TEXT,
                handle TEXT,
                open_line INTEGER,
                options TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "mq_calls",
    "MQ Calls",
    (
        ("Verb", "verb"),
        ("Direction", "direction"),
        ("Operand", "operand"),
        ("Queue", "queue"),
        ("Resolution", "resolution"),
        ("Candidates", "candidates"),
        ("Handle", "handle"),
        ("Open Line", "open_line"),
        ("Options", "options"),
        _LINE,
    ),
)


def _line_mq(f: dict[str, Any]) -> list[str]:
    # #3447: each queue this file puts to / gets from.
    queues: dict[str, set] = {}
    for q in f.get("mq_calls") or []:
        if q.get("direction") not in ("get", "put", "browse"):
            continue
        name = q.get("queue") or f"<{q.get('resolution') or '?'}>"
        queues.setdefault(name, set()).add(q["direction"])
    if not queues:
        return []
    labels = [f"{k} ({'/'.join(sorted(v))})" for k, v in queues.items()]
    return [f"- **MQ queues:** {_ticks(labels, 12)}"]


CHANNEL = FactChannel(
    name="mq_call",
    ir_field="mq_calls",
    table="mq_call_data",
    ddl=_MQ_CALL_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_mq_call_file_id ON mq_call_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_mq_call_queue ON mq_call_data(queue_name);",
        "CREATE INDEX IF NOT EXISTS idx_mq_call_snapshot ON mq_call_data(repo_name, commit_hash);",
    ),
    payload_key="mq_calls",
    columns=(
        "verb",
        "direction",
        "queue_operand",
        "queue_name",
        "queue_resolution",
        "queue_candidates",
        "handle",
        "open_line",
        "options",
        "line_number",
    ),
    to_row=lambda q: (
        q.get("verb"),
        q.get("direction"),
        q.get("operand"),
        q.get("queue"),
        q.get("resolution"),
        q.get("candidates"),
        q.get("handle"),
        int(q["open_line"]) if q.get("open_line") is not None else None,
        q.get("options"),
        int(q.get("line", 0) or 0),
    ),
    restore_select=(
        "SELECT fd.file_path AS _fp, mq.verb, mq.direction, mq.queue_operand AS operand, "
        "mq.queue_name AS queue, mq.queue_resolution AS resolution, mq.queue_candidates AS candidates, "
        "mq.handle, mq.open_line, mq.options, mq.line_number AS line "
        "FROM mq_call_data mq JOIN file_data fd ON mq.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY mq.id"
    ),
    to_payload=lambda r: {
        "verb": r["verb"],
        "direction": r["direction"],
        "operand": r["operand"],
        "queue": r["queue"],
        "resolution": r["resolution"],
        "candidates": r["candidates"],
        "handle": r["handle"],
        "open_line": int(r["open_line"]) if r["open_line"] is not None else None,
        "options": r["options"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("mq_calls", _line_mq),
    llm_order=10,
)
