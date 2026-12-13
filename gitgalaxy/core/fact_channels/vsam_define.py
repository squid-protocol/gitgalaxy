"""Fact channel: vsam_define (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _ticks

_VSAM_DEFINE_DDL = """
            CREATE TABLE IF NOT EXISTS vsam_define_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                kind TEXT,
                cluster_name TEXT,
                organization TEXT,
                key_length INTEGER,
                key_offset INTEGER,
                record_avg INTEGER,
                record_max INTEGER,
                related TEXT,
                unique_key TEXT,
                upgrade TEXT,
                step_name TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "vsam_defines",
    "VSAM Defines",
    (
        ("Kind", "kind"),
        ("Name", "name"),
        ("Organization", "organization"),
        ("Key Length", "key_length"),
        ("Key Offset", "key_offset"),
        ("Record Avg", "record_avg"),
        ("Record Max", "record_max"),
        ("Related", "related"),
        ("Unique Key", "unique_key"),
        ("Upgrade", "upgrade"),
        ("Step", "step"),
        _LINE,
    ),
)


def _line_vsam(f: dict[str, Any]) -> list[str]:
    # #3455: the VSAM clusters defined here.
    defs = f.get("vsam_defines") or []
    if not defs:
        return []
    labels = [
        f"{d.get('kind')} {d.get('name')}"
        + (f" KEYS({d.get('key_length')} {d.get('key_offset')})" if d.get("key_length") is not None else "")
        for d in defs
    ]
    return [f"- **VSAM defines:** {_ticks(labels, 8)}"]


CHANNEL = FactChannel(
    name="vsam_define",
    ir_field="vsam_defines",
    table="vsam_define_data",
    ddl=_VSAM_DEFINE_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_vsam_define_file_id ON vsam_define_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_vsam_define_name ON vsam_define_data(cluster_name);",
        "CREATE INDEX IF NOT EXISTS idx_vsam_define_snapshot ON vsam_define_data(repo_name, commit_hash);",
    ),
    payload_key="vsam_defines",
    columns=(
        "kind",
        "cluster_name",
        "organization",
        "key_length",
        "key_offset",
        "record_avg",
        "record_max",
        "related",
        "unique_key",
        "upgrade",
        "step_name",
        "line_number",
    ),
    to_row=lambda v: (
        v.get("kind"),
        v.get("name"),
        v.get("organization"),
        int(v["key_length"]) if v.get("key_length") is not None else None,
        int(v["key_offset"]) if v.get("key_offset") is not None else None,
        int(v["record_avg"]) if v.get("record_avg") is not None else None,
        int(v["record_max"]) if v.get("record_max") is not None else None,
        v.get("related"),
        v.get("unique_key"),
        v.get("upgrade"),
        v.get("step"),
        int(v.get("line", 0) or 0),
    ),
    restore_select=(
        'SELECT fd.file_path AS _fp, vd.kind, vd.cluster_name AS "name", vd.organization, vd.key_length, '
        "vd.key_offset, vd.record_avg, vd.record_max, vd.related, vd.unique_key, vd.upgrade, "
        'vd.step_name AS "step", vd.line_number AS "line" '
        "FROM vsam_define_data vd JOIN file_data fd ON vd.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY vd.id"
    ),
    to_payload=lambda r: {
        "kind": r["kind"],
        "name": r["name"],
        "organization": r["organization"],
        "key_length": int(r["key_length"]) if r["key_length"] is not None else None,
        "key_offset": int(r["key_offset"]) if r["key_offset"] is not None else None,
        "record_avg": int(r["record_avg"]) if r["record_avg"] is not None else None,
        "record_max": int(r["record_max"]) if r["record_max"] is not None else None,
        "related": r["related"],
        "unique_key": r["unique_key"],
        "upgrade": r["upgrade"],
        "step": r["step"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("vsam_defines", _line_vsam),
    llm_order=12,
)
