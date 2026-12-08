"""Fact channel: screen_field (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _more, _ticks

_SCREEN_FIELD_DDL = """
            CREATE TABLE IF NOT EXISTS screen_field_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                kind TEXT,
                ordinal INTEGER,
                parent_ordinal INTEGER,
                field_name TEXT,
                pos_line INTEGER,
                pos_column INTEGER,
                length INTEGER,
                attrb TEXT,
                picin TEXT,
                picout TEXT,
                initial_value TEXT,
                occurs INTEGER,
                attributes TEXT,
                line_number INTEGER,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


_AUDIT_SECTION = AuditSection(
    "screen_fields",
    "Screen Fields",
    (
        ("Kind", "kind"),
        ("Name", "name"),
        ("POS Line", "pos_line"),
        ("POS Column", "pos_column"),
        ("Length", "length"),
        ("ATTRB", "attrb"),
        ("PICIN", "picin"),
        ("PICOUT", "picout"),
        ("Initial", "initial"),
        ("Occurs", "occurs"),
        ("Attributes", "attributes"),
        ("Ordinal", "ordinal"),
        ("Parent Ordinal", "parent_ordinal"),
        _LINE,
    ),
)


def _line_screens(f: dict[str, Any]) -> list[str]:
    # #3347: BMS screen layouts -- per map, its named (symbolic-map) fields
    # out of all its fields; the geometry is in screen_field_data.
    screen = f.get("screen_fields") or []
    if not screen:
        return []
    maps = [sf for sf in screen if sf.get("kind") == "map"]
    labels = []
    for m in maps[:12]:
        own = [sf for sf in screen if sf.get("kind") == "field" and sf.get("parent_ordinal") == m.get("ordinal")]
        named = sum(1 for sf in own if sf.get("name"))
        labels.append(f"{m.get('name') or '?'} ({named} named / {len(own)} fields)")
    return [f"- **Screen maps:** {_ticks(labels, 12)}{_more(maps, 12, ' more')}"]


CHANNEL = FactChannel(
    name="screen_field",
    differential="bms",
    ir_field="screen_fields",
    table="screen_field_data",
    ddl=_SCREEN_FIELD_DDL,
    extra_columns=(),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_screen_field_file_id ON screen_field_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_screen_field_snapshot ON screen_field_data(repo_name, commit_hash);",
    ),
    payload_key="screen_fields",
    columns=(
        "kind",
        "ordinal",
        "parent_ordinal",
        "field_name",
        "pos_line",
        "pos_column",
        "length",
        "attrb",
        "picin",
        "picout",
        "initial_value",
        "occurs",
        "attributes",
        "line_number",
    ),
    to_row=lambda sf: (
        sf.get("kind"),
        int(sf.get("ordinal", 0) or 0),
        sf.get("parent_ordinal"),
        sf.get("name"),
        sf.get("pos_line"),
        sf.get("pos_column"),
        sf.get("length"),
        sf.get("attrb"),
        sf.get("picin"),
        sf.get("picout"),
        sf.get("initial"),
        sf.get("occurs"),
        sf.get("attributes"),
        int(sf.get("line", 0) or 0),
    ),
    restore_select=(
        "SELECT fd.file_path AS _fp, sf.kind, sf.ordinal, sf.parent_ordinal, "
        "sf.field_name AS name, sf.pos_line, sf.pos_column, sf.length, sf.attrb, sf.picin, "
        "sf.picout, sf.initial_value AS initial, sf.occurs, sf.attributes, sf.line_number AS line "
        "FROM screen_field_data sf JOIN file_data fd ON sf.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY sf.file_id, sf.ordinal"
    ),
    to_payload=lambda r: {
        "kind": r["kind"],
        "ordinal": int(r["ordinal"] or 0),
        "parent_ordinal": r["parent_ordinal"],
        "name": r["name"],
        "pos_line": r["pos_line"],
        "pos_column": r["pos_column"],
        "length": r["length"],
        "attrb": r["attrb"],
        "picin": r["picin"],
        "picout": r["picout"],
        "initial": r["initial"],
        "occurs": r["occurs"],
        "attributes": r["attributes"],
        "line": int(r["line"] or 0),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("screen_fields", _line_screens),
    llm_order=10,
)
