"""Fact channel: web_service (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _set, _when

_WEB_SERVICE_FIELDS = (
    "assistant",
    "direction",
    "program",
    "uri",
    "request",
    "response",
    "interface",
    "container",
    "binding",
    "document",
    "transaction",
)

_WEB_SERVICE_DDL = """
            CREATE TABLE IF NOT EXISTS web_service_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                assistant TEXT,
                direction TEXT,
                program TEXT,
                uri TEXT,
                request TEXT,
                response TEXT,
                interface TEXT,
                container TEXT,
                binding TEXT,
                document TEXT,
                transaction_id TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "web_services",
    "Web Services",
    (
        ("Assistant", "assistant"),
        ("Direction", "direction"),
        _when(
            tuple(
                (k, k.title())
                for k in (
                    "program",
                    "uri",
                    "request",
                    "response",
                    "interface",
                    "container",
                    "binding",
                    "document",
                    "transaction",
                )
            ),
            _set,
        ),
        _LINE,
    ),
)


def _line_web(f: dict[str, Any]) -> list[str]:
    # #3496: web / API services -- which program each URI exposes.
    web = f.get("web_services") or []
    if not web:
        return []
    return [
        "- **Web services:** "
        + ", ".join(f"`{w.get('uri') or '?'}` -> `{w.get('program') or '?'}` ({w.get('direction')})" for w in web[:8])
    ]


CHANNEL = FactChannel(
    name="web_service",
    ir_field="web_services",
    table="web_service_data",
    ddl=_WEB_SERVICE_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_web_service_file_id ON web_service_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_web_service_snapshot ON web_service_data(repo_name, commit_hash);",
    ),
    payload_key="web_services",
    columns=(*_WEB_SERVICE_FIELDS[:-1], "transaction_id", "line_number"),
    to_row=lambda w: (*(w.get(c) for c in _WEB_SERVICE_FIELDS), int(w.get("line", 0) or 0)),
    restore_select=(
        "SELECT fd.file_path AS _fp, ws.assistant, ws.direction, ws.program, ws.uri, ws.request, ws.response, "
        'ws.interface, ws.container, ws.binding, ws.document, ws.transaction_id AS "transaction", '
        'ws.line_number AS "line" '
        "FROM web_service_data ws JOIN file_data fd ON ws.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY ws.id"
    ),
    to_payload=lambda r: {
        **{k: r[k] for k in _WEB_SERVICE_FIELDS},
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("web_services", _line_web),
    llm_order=13,
)
