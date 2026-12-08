"""Fact channel: dataset (#3383)."""

import json
from typing import Any

from gitgalaxy.core.fact_channels._base import _LINE, AuditSection, FactChannel, FactLine, _more, _ticks

_DATASET_DDL = """
            CREATE TABLE IF NOT EXISTS dataset_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                repo_name TEXT,
                commit_hash TEXT,
                file_id INTEGER,
                step_name TEXT,
                internal_name TEXT,
                assign_name TEXT,
                dd_name TEXT,
                access_modes TEXT,
                dsn TEXT,
                line_number INTEGER,
                dsn_resolved TEXT,
                dsn_resolution TEXT,
                open_sites TEXT,
                FOREIGN KEY(file_id) REFERENCES file_data(id) ON DELETE CASCADE
            )
        """


def _dataset_select(cursor, has_table, has_column):
    # #3345: the resolved-DSN pair is per-file (one JCL file determines
    # it), so it is restored like the raw DSN. A baseline written
    # before #3345 lacks the columns; its rows come back without the
    # keys, exactly the shape the extractor gives a COBOL row.
    resolved_cols = (
        "ds.dsn_resolved, ds.dsn_resolution"
        if has_table(cursor, "dataset_data") and has_column(cursor, "dataset_data", "dsn_resolution")
        else "NULL AS dsn_resolved, NULL AS dsn_resolution"
    )
    # #3348: a COBOL row's OPEN sites; absent on a baseline written before them.
    if has_table(cursor, "dataset_data") and has_column(cursor, "dataset_data", "open_sites"):
        resolved_cols += ", ds.open_sites"
    else:
        resolved_cols += ", NULL AS open_sites"
    return (
        "SELECT fd.file_path AS _fp, ds.step_name, ds.internal_name, ds.assign_name, "  # noqa: S608 -- resolved_cols is one of two literals; values are bound
        "ds.dd_name, ds.access_modes AS modes, ds.dsn, ds.line_number AS line, "
        f"{resolved_cols} "
        "FROM dataset_data ds JOIN file_data fd ON ds.file_id = fd.id "
        "WHERE fd.repo_name = ? AND fd.commit_hash = ? ORDER BY ds.id"
    )


_AUDIT_SECTION = AuditSection(
    "dataset_bindings",
    "Dataset Bindings",
    (
        ("DD Name", "dd_name"),
        ("Internal Name", "internal_name"),
        ("Assign Name", "assign_name"),
        lambda d: {"Access Modes": d.get("modes") or []},
        ("DSN", "dsn"),
        ("Step", "step_name"),
        _LINE,
        lambda d: (
            {"Resolved DSN": d.get("dsn_resolved"), "DSN Resolution": d["dsn_resolution"]}
            if d.get("dsn_resolution") not in (None, "literal")
            else {}
        ),
    ),
)


def _line_datasets(f: dict[str, Any]) -> list[str]:
    parts = []
    for d in f.get("dataset_bindings") or []:
        dd = d.get("dd_name") or d.get("internal_name") or "?"
        if d.get("dsn"):  # a JCL DD -> dataset binding
            # #3345: the symbol-resolved DSN where the file determines
            # it, else the DSN as written (`&HLQ..X`).
            parts.append(f"{dd}→{d.get('dsn_resolved') or d['dsn']}")
        else:  # a COBOL SELECT with its OPEN modes
            modes = "/".join(d.get("modes") or []) or "declared"
            parts.append(f"{dd}({modes})")
    return [f"- **Datasets:** {_ticks(parts, 12)}{_more(parts, 12)}"] if parts else []


CHANNEL = FactChannel(
    name="dataset",
    differential="jcl",
    ir_field="datasets",
    table="dataset_data",
    ddl=_DATASET_DDL,
    extra_columns=(("dsn_resolved TEXT", "dsn_resolution TEXT"), ("open_sites TEXT",)),
    indexes=(
        "CREATE INDEX IF NOT EXISTS idx_dataset_file_id ON dataset_data(file_id);",
        "CREATE INDEX IF NOT EXISTS idx_dataset_dd_name ON dataset_data(dd_name);",
        "CREATE INDEX IF NOT EXISTS idx_dataset_snapshot ON dataset_data(repo_name, commit_hash);",
    ),
    payload_key="dataset_bindings",
    columns=(
        "step_name",
        "internal_name",
        "assign_name",
        "dd_name",
        "access_modes",
        "dsn",
        "line_number",
        "dsn_resolved",
        "dsn_resolution",
        "open_sites",
    ),
    to_row=lambda b: (
        b.get("step_name"),
        b.get("internal_name"),
        b.get("assign_name"),
        b.get("dd_name"),
        ",".join(b.get("modes") or []) or None,
        b.get("dsn"),
        int(b.get("line", 0) or 0),
        b.get("dsn_resolved"),  # #3345
        b.get("dsn_resolution"),
        json.dumps(b["open_sites"]) if b.get("open_sites") is not None else None,  # #3348
    ),
    restore_select=_dataset_select,
    to_payload=lambda r: {
        "step_name": r["step_name"],
        "internal_name": r["internal_name"],
        "assign_name": r["assign_name"],
        "dd_name": r["dd_name"],
        "modes": (r["modes"] or "").split(",") if r["modes"] else [],
        "dsn": r["dsn"],
        "line": int(r["line"] or 0),
        **({"dsn_resolved": r["dsn_resolved"], "dsn_resolution": r["dsn_resolution"]} if r["dsn_resolution"] else {}),
        **({"open_sites": json.loads(r["open_sites"])} if r["open_sites"] is not None else {}),
    },
    audit_section=_AUDIT_SECTION,
    llm_line=FactLine("dataset_bindings", _line_datasets),
    llm_order=10,
)
