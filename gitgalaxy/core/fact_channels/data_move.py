"""Fact channel: data_move (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import AuditSection, FactChannel, FactLine

_DATA_MOVE_DDL = """
            CREATE TABLE IF NOT EXISTS data_move_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                verb TEXT,
                source TEXT,
                source_kind TEXT,
                target TEXT,
                corresponding INTEGER,
                source_refmod INTEGER,
                target_refmod INTEGER,
                line_number INTEGER,
                source_refmod_text TEXT,
                target_refmod_text TEXT,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


def _data_move_select(cursor, has_table, has_column):
    # #3655: a pre-#3655 baseline has no refmod texts; its rows come back with NULL.
    if has_table(cursor, "data_move_data") and has_column(cursor, "data_move_data", "source_refmod_text"):
        refmod_cols = "dm.source_refmod_text, dm.target_refmod_text"
    else:
        refmod_cols = "NULL AS source_refmod_text, NULL AS target_refmod_text"
    return (
        "SELECT fd.file_path AS _fp, dm.verb, dm.source, dm.source_kind, dm.target, dm.corresponding, "  # noqa: S608 -- refmod_cols is one of two literals
        f'dm.source_refmod, dm.target_refmod, dm.line_number AS "line", {refmod_cols} '
        "FROM data_move_data dm JOIN file_data fd ON dm.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY dm.id"
    )


def _data_move_line(m):
    return (
        f"L{m.get('line', 0)} {m.get('verb')}{' CORR' if m.get('corresponding') else ''} "
        f"{m.get('source') or '-'}{'(:)' if m.get('source_refmod') else ''} -> "
        f"{m.get('target')}{'(:)' if m.get('target_refmod') else ''}"
    )


_AUDIT_SECTION = AuditSection("data_moves", "Data Moves", (), render=_data_move_line)


def _line_moves(f: dict[str, Any]) -> list[str]:
    # #3452: field-level data movement -- volume per verb, busiest targets.
    moves = f.get("data_moves") or []
    if not moves:
        return []
    move_verbs: dict = {}
    move_targets: dict = {}
    for m in moves:
        move_verbs[m.get("verb")] = move_verbs.get(m.get("verb"), 0) + 1
        if m.get("source_kind") == "item":
            move_targets[m.get("target")] = move_targets.get(m.get("target"), 0) + 1
    top = sorted(move_targets.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
    return [
        f"- **Data moves:** {len(moves)} ("
        + ", ".join(f"{v} {n}" for v, n in sorted(move_verbs.items()))
        + ")"
        + (f"; most-fed items {', '.join(f'`{t}`' for t, _ in top)}" if top else "")
    ]


CHANNEL = FactChannel(
    name="data_move",
    ir_field="data_moves",
    table="data_move_data",
    ddl=_DATA_MOVE_DDL,
    extra_columns=(("source_refmod_text TEXT", "target_refmod_text TEXT"),),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_data_move_file_id ON data_move_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_data_move_snapshot ON data_move_data(repo_name, commit_hash);",
    ),
    payload_key="data_moves",
    columns=(
        "verb",
        "source",
        "source_kind",
        "target",
        "corresponding",
        "source_refmod",
        "target_refmod",
        "line_number",
        "source_refmod_text",
        "target_refmod_text",
    ),
    to_row=lambda m: (
        m.get("verb"),
        m.get("source"),
        m.get("source_kind"),
        m.get("target"),
        int(bool(m.get("corresponding"))),
        int(bool(m.get("source_refmod"))),
        int(bool(m.get("target_refmod"))),
        int(m.get("line", 0) or 0),
        m.get("source_refmod_text"),
        m.get("target_refmod_text"),
    ),
    restore_select=_data_move_select,
    to_payload=lambda r: {
        "verb": r["verb"],
        "source": r["source"],
        "source_kind": r["source_kind"],
        "target": r["target"],
        "corresponding": bool(r["corresponding"]),
        "source_refmod": bool(r["source_refmod"]),
        "target_refmod": bool(r["target_refmod"]),
        "line": int(r["line"] or 0),
        "source_refmod_text": r["source_refmod_text"],
        "target_refmod_text": r["target_refmod_text"],
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("data_moves", _line_moves),
    llm_order=13,
)
