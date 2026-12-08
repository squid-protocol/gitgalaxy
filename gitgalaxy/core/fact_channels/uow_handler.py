"""Fact channel: uow_handler (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine

_UOW_HANDLER_DDL = """
            CREATE TABLE IF NOT EXISTS uow_handler_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                kind TEXT,
                source TEXT,
                verb TEXT,
                condition_name TEXT,
                target TEXT,
                target_kind TEXT,
                resp_var TEXT,
                attributes TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "uow_handlers",
    "Units Of Work And Handlers",
    (
        ("Kind", "kind"),
        ("Source", "source"),
        ("Verb", "verb"),
        ("Condition", "condition"),
        ("Target", "target"),
        ("Target Kind", "target_kind"),
        ("RESP Field", "resp_var"),
        ("Attributes", "attributes"),
        _LINE,
    ),
)


def _line_uow(f: dict[str, Any]) -> list[str]:
    # #3453: where the unit of work ends and what handles errors.
    uow = f.get("uow_handlers") or []
    if not uow:
        return []
    commits = sum(1 for u in uow if u.get("kind") == "COMMIT")
    rollbacks = sum(1 for u in uow if u.get("kind") == "ROLLBACK")
    handlers = [
        f"{u.get('condition') or 'ABEND'}->{u.get('target') or u.get('target_kind')}"
        for u in uow
        if u.get("kind") in ("HANDLE_CONDITION", "HANDLE_ABEND")
    ]
    resp = [u for u in uow if u.get("kind") == "RESP_CHECK"]
    untested = sum(1 for u in resp if not u.get("condition"))
    return [
        (
            f"- **Unit of work:** `{commits}` commit / `{rollbacks}` rollback points; "
            f"handlers {', '.join(f'`{h}`' for h in handlers[:6]) or 'none'}; "
            f"`{len(resp) - untested}/{len(resp)}` RESP results tested"
        )
    ]


CHANNEL = FactChannel(
    name="uow_handler",
    ir_field="uow_handlers",
    table="uow_handler_data",
    ddl=_UOW_HANDLER_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_uow_handler_file_id ON uow_handler_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_uow_handler_kind ON uow_handler_data(kind);",
        "CREATE INDEX IF NOT EXISTS idx_uow_handler_snapshot ON uow_handler_data(repo_name, commit_hash);",
    ),
    payload_key="uow_handlers",
    columns=(
        "kind",
        "source",
        "verb",
        "condition_name",
        "target",
        "target_kind",
        "resp_var",
        "attributes",
        "line_number",
    ),
    to_row=lambda u: (
        u.get("kind"),
        u.get("source"),
        u.get("verb"),
        u.get("condition"),
        u.get("target"),
        u.get("target_kind"),
        u.get("resp_var"),
        u.get("attributes"),
        int(u.get("line", 0) or 0),
    ),
    restore_select=(
        "SELECT fd.file_path AS _fp, u.kind, u.source, u.verb, u.condition_name AS condition, "
        "u.target, u.target_kind, u.resp_var, u.attributes, u.line_number AS line "
        "FROM uow_handler_data u JOIN file_data fd ON u.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY u.id"
    ),
    to_payload=lambda r: {
        "kind": r["kind"],
        "source": r["source"],
        "verb": r["verb"],
        "condition": r["condition"],
        "target": r["target"],
        "target_kind": r["target_kind"],
        "resp_var": r["resp_var"],
        "attributes": r["attributes"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("uow_handlers", _line_uow),
    llm_order=16,
)
