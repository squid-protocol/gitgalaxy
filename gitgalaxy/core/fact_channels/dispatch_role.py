"""Fact channel: dispatch_role (#11520, guest or host)."""

from typing import Any

from gitgalaxy.core.dispatch_role import DELEGATION_CAVEAT, classify_file_dispatch_role, classify_repo_dispatch_role
from gitgalaxy.core.fact_channels._base import (
    _LINE,
    AuditSection,
    FactChannel,
    FactLine,
    FactSummary,
    _more,
    _set,
    _when,
)

_DISPATCH_ROLE_DDL = """
            CREATE TABLE IF NOT EXISTS dispatch_role_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                role TEXT,
                kind TEXT,
                construct TEXT,
                runtime TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "dispatch_role_sites",
    "Dispatch Role Evidence",
    (
        ("Role", "role"),
        ("Kind", "kind"),
        ("Construct", "construct"),
        _when((("runtime", "Runtime"),), _set),
        _LINE,
    ),
)


def _line_dispatch_role(f: dict[str, Any]) -> list[str]:
    rows = f.get("dispatch_role_sites") or []
    if not rows:
        return []
    file_role = classify_file_dispatch_role(rows)
    shown = []
    for r in rows[:6]:
        rt = f" ({r['runtime']})" if r.get("runtime") else ""
        shown.append(f"`{r.get('role')}:{r.get('construct')}`{rt}@L{r.get('line', 0)}")
    return [f"- **Dispatch role (`{file_role}`):** {', '.join(shown)}{_more(rows, 6)}"]


def _summary_dispatch_role(files: list[dict[str, Any]]) -> str | None:
    if not files:
        return None
    res = classify_repo_dispatch_role(files)
    if res["host_site_count"] == 0 and res["delegated_site_count"] == 0 and res["guest_site_count"] == 0:
        return None
    parts = [f"stance: `{res['runtime_stance']}`"]
    if res["host_components"]:
        comps = ", ".join(f"`{c}`" for c in res["host_components"][:5])
        parts.append(f"host components: {comps}")
    if res["delegated_runtimes"]:
        rts = ", ".join(f"`{r}`" for r in res["delegated_runtimes"][:5])
        parts.append(f"delegated runtimes: {rts}")
    parts.append(
        f"sites: {res['host_site_count']} host, {res['delegated_site_count']} delegated, {res['guest_site_count']} guest"
    )
    return f"- **Dispatch role:** `{res['classification']}` ({'; '.join(parts)}). _{DELEGATION_CAVEAT}_"


CHANNEL = FactChannel(
    name="dispatch_role",
    ir_field="dispatch_role_sites",
    table="dispatch_role_data",
    ddl=_DISPATCH_ROLE_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_dispatch_role_file_id ON dispatch_role_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_dispatch_role_snapshot ON dispatch_role_data(repo_name, commit_hash);",
        "CREATE INDEX IF NOT EXISTS idx_dispatch_role_role ON dispatch_role_data(role);",
    ),
    payload_key="dispatch_role_sites",
    columns=("role", "kind", "construct", "runtime", "line_number"),
    to_row=lambda s: (
        s.get("role"),
        s.get("kind"),
        s.get("construct"),
        s.get("runtime"),
        int(s.get("line", 0) or 0),
    ),
    restore_select=(
        "SELECT fd.file_path AS _fp, dr.role, dr.kind, dr.construct, dr.runtime, "
        'dr.line_number AS "line" '
        "FROM dispatch_role_data dr JOIN file_data fd ON dr.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY dr.id"
    ),
    to_payload=lambda r: {
        "role": r["role"],
        "kind": r["kind"],
        "construct": r["construct"],
        "runtime": r["runtime"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("dispatch_role_sites", _line_dispatch_role, volume=False),
    llm_summary=FactSummary("dispatch_role_sites", _summary_dispatch_role),
    llm_order=100,
    validated=False,  # 33 of 40 sampled rows were right; 36 were needed (#11526)
)
