"""Fact channel: record (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _more, _set, _ticks, _when

_RECORD_DDL = """
            CREATE TABLE IF NOT EXISTS record_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                section TEXT,
                fd_name TEXT,
                ordinal INTEGER,
                parent_ordinal INTEGER,
                level_number INTEGER,
                item_name TEXT,
                pic TEXT,
                usage TEXT,
                occurs_min INTEGER,
                occurs_max INTEGER,
                occurs_depending_on TEXT,
                redefines TEXT,
                value_literal TEXT,
                line_number INTEGER,
                attributes TEXT,
                copy_members TEXT,
                sign_separate INTEGER,
                copy_libraries TEXT,
                copy_replacing TEXT,
                sync TEXT,
                justified INTEGER,
                blank_when_zero INTEGER,
                renames TEXT,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


def _record_select(cursor, has_table, has_column):
    # Aliased to the extractor's own payload key names (level_number ->
    # level, item_name -> name, value_literal -> value). `attributes`
    # (#3250, PL/I) is NULL on a baseline written before it existed.
    attributes_col = (
        "rd.attributes"
        if has_table(cursor, "record_data") and has_column(cursor, "record_data", "attributes")
        else "NULL"
    )
    # #3355: `copy_members` is per-file (the entry's own window); NULL on
    # a baseline written before it existed, and then left off the payload
    # exactly as the extractor leaves it off an entry no COPY follows.
    copy_col = (
        "rd.copy_members"
        if has_table(cursor, "record_data") and has_column(cursor, "record_data", "copy_members")
        else "NULL"
    )
    # #3694: `sign_separate` likewise -- NULL before the column existed, and
    # left off the payload exactly as the extractor leaves it off.
    sign_col = (
        "rd.sign_separate"
        if has_table(cursor, "record_data") and has_column(cursor, "record_data", "sign_separate")
        else "NULL"
    )
    # #4265: `copy_libraries` likewise.
    lib_col = (
        "rd.copy_libraries"
        if has_table(cursor, "record_data") and has_column(cursor, "record_data", "copy_libraries")
        else "NULL"
    )
    repl_col = (
        "rd.copy_replacing"
        if has_table(cursor, "record_data") and has_column(cursor, "record_data", "copy_replacing")
        else "NULL"
    )
    # #4266: SYNC / JUSTIFIED / BLANK WHEN ZERO / RENAMES likewise.
    layout_cols = ", ".join(
        f"rd.{c} AS {c}"
        if has_table(cursor, "record_data") and has_column(cursor, "record_data", c)
        else f"NULL AS {c}"
        for c in ("sync", "justified", "blank_when_zero", "renames")
    )
    return (
        "SELECT fd.file_path AS _fp, rd.section, rd.fd_name, rd.ordinal, rd.parent_ordinal, "  # noqa: S608 -- attributes_col is one of two literals; values are bound
        "rd.level_number AS level, rd.item_name AS name, rd.pic, rd.usage, rd.occurs_min, "
        "rd.occurs_max, rd.occurs_depending_on, rd.redefines, rd.value_literal AS value, "
        f"rd.line_number AS line, {attributes_col} AS attributes, {copy_col} AS copy_members, "
        f"{sign_col} AS sign_separate, {lib_col} AS copy_libraries, {repl_col} AS copy_replacing, "
        f"{layout_cols} "
        "FROM record_data rd JOIN file_data fd ON rd.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY rd.file_id, rd.ordinal"
    )


_AUDIT_SECTION = AuditSection(
    "record_layouts",
    "Record Layout",
    (
        ("Level", "level"),
        ("Name", "name"),
        ("Section", "section"),
        ("FD", "fd_name"),
        ("PIC", "pic"),
        ("Usage", "usage"),
        ("Occurs Min", "occurs_min"),
        ("Occurs Max", "occurs_max"),
        ("Occurs Depending On", "occurs_depending_on"),
        ("Redefines", "redefines"),
        ("Value", "value"),
        ("Ordinal", "ordinal"),
        ("Parent Ordinal", "parent_ordinal"),
        _LINE,
        _when((("attributes", "Attributes"), ("copy_members", "Copy Members")), _set),
    ),
)


def _line_records(f: dict[str, Any]) -> list[str]:
    items = f.get("record_layouts") or []
    if not items:
        return []
    # Field counts per top-level record (01/77 or FD-bound), by
    # walking parent_ordinal to the root -- roots are the schema, the
    # full item tree is in record_data for anything that needs it.
    by_ord = {it.get("ordinal"): it for it in items}

    def _root(it: dict[str, Any]) -> dict[str, Any]:
        guard = 0
        while it.get("parent_ordinal") is not None and it["parent_ordinal"] in by_ord and guard < 1000:
            it = by_ord[it["parent_ordinal"]]
            guard += 1
        return it

    # Keyed by ordinal, which is Any off a payload dict -- dict[Any, int]
    # so the ordinal key type does not fight mypy.
    counts: dict[Any, int] = {}
    for it in items:
        root = _root(it)
        counts[root.get("ordinal")] = counts.get(root.get("ordinal"), 0) + 1
    roots = sorted((by_ord[o] for o in counts), key=lambda r: counts[r.get("ordinal")], reverse=True)
    labels = []
    for r in roots[:12]:
        fd = f"⟵{r['fd_name']}" if r.get("fd_name") else ""
        labels.append(f"{r.get('name', '?')}{fd} ({counts[r.get('ordinal')]})")
    return [f"- **Record layouts ({len(items)} items):** {_ticks(labels, 12)}{_more(roots, 12, ' more')}"]


CHANNEL = FactChannel(
    name="record",
    differential="pli",
    ir_field="records",
    table="record_data",
    ddl=_RECORD_DDL,
    extra_columns=(
        ("attributes TEXT",),
        ("copy_members TEXT",),
        ("sign_separate INTEGER",),
        ("copy_libraries TEXT",),
        ("copy_replacing TEXT",),
        ("sync TEXT", "justified INTEGER", "blank_when_zero INTEGER", "renames TEXT"),
    ),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_record_file_id ON record_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_record_snapshot ON record_data(repo_name, commit_hash);",
    ),
    payload_key="record_layouts",
    columns=(
        "section",
        "fd_name",
        "ordinal",
        "parent_ordinal",
        "level_number",
        "item_name",
        "pic",
        "usage",
        "occurs_min",
        "occurs_max",
        "occurs_depending_on",
        "redefines",
        "value_literal",
        "line_number",
        "attributes",
        "copy_members",
        "sign_separate",
        "copy_libraries",
        "copy_replacing",
        "sync",
        "justified",
        "blank_when_zero",
        "renames",
    ),
    to_row=lambda it: (
        it.get("section"),
        it.get("fd_name"),
        int(it.get("ordinal", 0) or 0),
        it.get("parent_ordinal"),
        int(it.get("level", 0) or 0),
        it.get("name"),
        it.get("pic"),
        it.get("usage"),
        it.get("occurs_min"),
        it.get("occurs_max"),
        it.get("occurs_depending_on"),
        it.get("redefines"),
        it.get("value"),
        int(it.get("line", 0) or 0),
        it.get("attributes"),
        it.get("copy_members"),  # #3355
        int(it["sign_separate"]) if it.get("sign_separate") else None,  # #3694: 1 trailing, 2 leading
        it.get("copy_libraries"),  # #4265
        it.get("copy_replacing"),  # #4265
        it.get("sync"),  # #4266
        1 if it.get("justified") else None,  # #4266
        1 if it.get("blank_when_zero") else None,  # #4266
        it.get("renames"),  # #4266
    ),
    restore_select=_record_select,
    to_payload=lambda r: {
        "section": r["section"],
        "fd_name": r["fd_name"],
        "ordinal": int(r["ordinal"] or 0),
        "parent_ordinal": r["parent_ordinal"],
        "level": int(r["level"] or 0),
        "name": r["name"],
        "pic": r["pic"],
        "usage": r["usage"],
        "occurs_min": r["occurs_min"],
        "occurs_max": r["occurs_max"],
        "occurs_depending_on": r["occurs_depending_on"],
        "redefines": r["redefines"],
        "value": r["value"],
        "line": int(r["line"] or 0),
        "attributes": r["attributes"],
        **({"copy_members": r["copy_members"]} if r["copy_members"] else {}),
        **({"sign_separate": int(r["sign_separate"])} if r["sign_separate"] else {}),
        **({"copy_libraries": r["copy_libraries"]} if r["copy_libraries"] else {}),
        **({"copy_replacing": r["copy_replacing"]} if r["copy_replacing"] else {}),
        **({"sync": r["sync"]} if r["sync"] else {}),
        **({"justified": True} if r["justified"] else {}),
        **({"blank_when_zero": True} if r["blank_when_zero"] else {}),
        **({"renames": r["renames"]} if r["renames"] else {}),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("record_layouts", _line_records),
    llm_order=10,
)
