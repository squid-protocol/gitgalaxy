"""Fact channel: ims_gen (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _not_none, _ticks, _when

_IMS_GEN_DDL = """
            CREATE TABLE IF NOT EXISTS ims_gen_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                kind TEXT,
                name TEXT,
                parent TEXT,
                owner TEXT,
                dbd_name TEXT,
                procopt TEXT,
                pcb_type TEXT,
                access TEXT,
                bytes INTEGER,
                start_pos INTEGER,
                psb_name TEXT,
                program TEXT,
                attributes TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "ims_gen",
    "IMS Definitions",
    (
        ("Kind", "kind"),
        _when(
            (
                ("name", "Name"),
                ("parent", "Parent"),
                ("owner", "Owner"),
                ("dbd_name", "DBD"),
                ("procopt", "PROCOPT"),
                ("pcb_type", "PCB Type"),
                ("access", "Access"),
                ("bytes", "Bytes"),
                ("start", "Start"),
                ("psb_name", "PSB"),
                ("program", "Program"),
            ),
            _not_none,
        ),
        _LINE,
    ),
)


def _line_ims_gen(f: dict[str, Any]) -> list[str]:
    # #3477: IMS definitions -- PSB PCBs, DBD segments, region steps.
    labels = []
    for g in f.get("ims_gen") or []:
        if g.get("kind") == "PCB":
            labels.append(f"PCB {g.get('name')}->{g.get('dbd_name')} ({g.get('procopt')})")
        elif g.get("kind") in ("DBD", "SEGM"):
            labels.append(f"{g.get('kind')} {g.get('name')}")
        elif g.get("kind") == "REGION":
            labels.append(f"{g.get('access')} {g.get('program')} PSB={g.get('psb_name')}")
    return [f"- **IMS definitions:** {_ticks(labels, 10)}"] if labels else []


CHANNEL = FactChannel(
    name="ims_gen",
    ir_field="ims_gen",
    table="ims_gen_data",
    ddl=_IMS_GEN_DDL,
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_ims_gen_file_id ON ims_gen_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_ims_gen_snapshot ON ims_gen_data(repo_name, commit_hash);",
    ),
    payload_key="ims_gen",
    columns=(
        "kind",
        "name",
        "parent",
        "owner",
        "dbd_name",
        "procopt",
        "pcb_type",
        "access",
        "bytes",
        "start_pos",
        "psb_name",
        "program",
        "attributes",
        "line_number",
    ),
    to_row=lambda g: (
        g.get("kind"),
        g.get("name"),
        g.get("parent"),
        g.get("owner"),
        g.get("dbd_name"),
        g.get("procopt"),
        g.get("pcb_type"),
        g.get("access"),
        int(g["bytes"]) if g.get("bytes") is not None else None,
        int(g["start"]) if g.get("start") is not None else None,
        g.get("psb_name"),
        g.get("program"),
        g.get("attributes"),
        int(g.get("line", 0) or 0),
    ),
    restore_select=(
        "SELECT fd.file_path AS _fp, ig.kind, ig.name, ig.parent, ig.owner, ig.dbd_name, ig.procopt, ig.pcb_type, "
        'ig.access, ig.bytes, ig.start_pos AS "start", ig.psb_name, ig.program, ig.attributes, '
        'ig.line_number AS "line" '
        "FROM ims_gen_data ig JOIN file_data fd ON ig.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY ig.id"
    ),
    to_payload=lambda r: {
        "kind": r["kind"],
        "name": r["name"],
        "parent": r["parent"],
        "owner": r["owner"],
        "dbd_name": r["dbd_name"],
        "procopt": r["procopt"],
        "pcb_type": r["pcb_type"],
        "access": r["access"],
        "bytes": int(r["bytes"]) if r["bytes"] is not None else None,
        "start": int(r["start"]) if r["start"] is not None else None,
        "psb_name": r["psb_name"],
        "program": r["program"],
        "attributes": r["attributes"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("ims_gen", _line_ims_gen),
    llm_order=14,
)
