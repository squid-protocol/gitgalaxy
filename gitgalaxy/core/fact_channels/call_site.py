"""Fact channel: call_site (#3383)."""

from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _more, _set, _ticks, _when

_CALL_SITE_DDL = """
            CREATE TABLE IF NOT EXISTS call_site_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                src_file_id INTEGER,
                verb TEXT,
                form TEXT,
                operand TEXT,
                target TEXT,
                dst_file_id INTEGER,
                line_number INTEGER,
                commarea TEXT,
                commarea_length TEXT,
                commarea_datalength TEXT,
                using_args TEXT,
                sysid TEXT,
                FOREIGN KEY(src_file_id) REFERENCES file_data(id) ON DELETE CASCADE,
                FOREIGN KEY(dst_file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
"""


def _call_site_select(cursor, has_table, has_column):
    # #3355: the COMMAREA contract operands are per-file (the site's own EXEC block), so they are
    # restored like `operand`. A baseline written before #3355 lacks the columns; its rows come
    # back without the keys, the shape the extractor gives a site with no COMMAREA -- so a
    # restored row is identical to a re-extracted one. `resolved_path` / `dst_file_id` are NOT
    # restored: resolution is repo-wide and redone every scan.
    def col(column, nulls):
        if has_table(cursor, "call_site_data") and has_column(cursor, "call_site_data", column):
            return ", ".join(f"cs.{c}" for c in nulls)
        return ", ".join(f"NULL AS {c}" for c in nulls)

    commarea_cols = col("commarea", ("commarea", "commarea_length", "commarea_datalength"))
    # #3454 / #3494: the USING list and SYSID, restored the same way.
    using_col = col("using_args", ("using_args",))
    sysid_col = col("sysid", ("sysid",))
    return (
        "SELECT fd.file_path AS _fp, cs.verb, cs.form, cs.operand, cs.target, cs.line_number AS line, "  # noqa: S608 -- the column lists are literals; values are bound
        f"{commarea_cols}, {using_col}, {sysid_col} "
        "FROM call_site_data cs JOIN file_data fd ON cs.src_file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY cs.id"
    )


_AUDIT_SECTION = AuditSection(
    "call_sites",
    "Call Sites",
    (
        ("Verb", "verb"),
        ("Form", "form"),
        ("Operand", "operand"),
        ("Target", "target"),
        _LINE,
        _when(
            (
                ("commarea", "COMMAREA"),
                ("commarea_length", "COMMAREA Length"),
                ("commarea_datalength", "COMMAREA Data Length"),
                ("using_args", "USING"),  # #3454
                ("sysid", "SYSID"),  # #3494
            ),
            _set,
        ),
    ),
)


def _line_calls(f: dict[str, Any]) -> list[str]:
    calls = f.get("call_sites") or []
    if not calls:
        return []
    seen: list[str] = []
    for c in calls:
        label = f"{c.get('verb', 'CALL')} {c.get('operand') or c.get('target') or '?'}".strip()
        if label not in seen:
            seen.append(label)
    out = [f"- **Calls:** {_ticks(seen, 12)}{_more(seen, 12)}"]
    # #3355: the record each CICS transfer passes (`COMMAREA(x)`), with a
    # declared LENGTH when the site states one. Distinct pairs only; the
    # contract join to the callee's DFHCOMMAREA is galaxy_ir's.
    passed: list[str] = []
    for c in calls:
        if not c.get("commarea"):
            continue
        length = f" LENGTH({c['commarea_length']})" if c.get("commarea_length") else ""
        label = f"{c.get('verb')} {c.get('target') or c.get('operand') or '?'} ← {c['commarea']}{length}"
        if label not in passed:
            passed.append(label)
    if passed:
        out.append(f"- **COMMAREA passed:** {_ticks(passed, 12)}{_more(passed, 12)}")
    return out


CHANNEL = FactChannel(
    name="call_site",
    differential="commarea",
    ir_field="calls",
    table="call_site_data",
    resolved=True,
    src_column="src_file_id",
    ddl=_CALL_SITE_DDL,
    extra_columns=(
        ("commarea TEXT", "commarea_length TEXT", "commarea_datalength TEXT"),
        ("using_args TEXT",),
        ("sysid TEXT",),
    ),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_call_src_file_id ON call_site_data(src_file_id);",
        "CREATE INDEX IF NOT EXISTS idx_call_dst_file_id ON call_site_data(dst_file_id);",
        "CREATE INDEX IF NOT EXISTS idx_call_target ON call_site_data(target);",
        "CREATE INDEX IF NOT EXISTS idx_call_snapshot ON call_site_data(repo_name, commit_hash);",
    ),
    payload_key="call_sites",
    columns=(
        "verb",
        "form",
        "operand",
        "target",
        "dst_file_id",
        "line_number",
        "commarea",
        "commarea_length",
        "commarea_datalength",
        "using_args",
        "sysid",
    ),
    to_row=lambda site, path_to_file_id: (
        site.get("verb"),
        site.get("form"),
        site.get("operand"),
        site.get("target"),
        path_to_file_id.get(site.get("resolved_path") or ""),
        int(site.get("line", 0) or 0),
        site.get("commarea"),  # #3355
        site.get("commarea_length"),
        site.get("commarea_datalength"),
        site.get("using_args"),  # #3454
        site.get("sysid"),  # #3494
    ),
    restore_select=_call_site_select,
    to_payload=lambda r: {
        "verb": r["verb"],
        "form": r["form"],
        "operand": r["operand"],
        "target": r["target"],
        "line": int(r["line"] or 0),
        **{k: r[k] for k in ("commarea", "commarea_length", "commarea_datalength", "using_args", "sysid") if r[k]},
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("call_sites", _line_calls),
    llm_order=10,
)
