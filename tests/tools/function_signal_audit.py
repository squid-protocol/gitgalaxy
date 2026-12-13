#!/usr/bin/env python3
# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""
Audit of the structurally-zero ``function_data`` signal columns (#8012).

``function_data`` carries one column per ``SIGNAL_SCHEMA`` signal plus ``token_mass``, but a
function's ``hit_vector`` only holds what the per-function detector counts. Rules that run over a
whole file (security, literature, AI/ML) never reach it, so those columns are 0 on every function
row. This tool measures, on a scan DB, which numeric columns are zero or NULL on every function row
and says why, with the evidence beside each:

  * ``file-level only``   -- the same column is non-zero on file_data rows: a file-level rule.
  * ``no hits at either level`` -- zero on file_data too: language-dependent (the corpus has no
    such construct) or a signal with no producer; needs a multi-language scan to tell apart.
  * ``language-dependent`` / ``no producer`` -- with ``--evidence-db`` (a multi-language scan DB), the
    "no hits" rows split: it fires there (the corpus lacked the construct) or it is zero everywhere.
  * ``unpopulated``       -- NULL on every function row (token_mass: tiktoken's encoding absent).

It also states whether each zero column is an input of the function archetype brain
(``GENERAL_FUNCTION_INFERENCE_MODEL``): none is, so the zeros do not distort function labels.
Document-only: nothing here drops, populates or retrains.

Usage::

    python tests/tools/function_signal_audit.py report [--db PATH]     # markdown table
    python tests/tools/function_signal_audit.py check  [--db PATH]     # fail if a zero column feeds the brain
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
REPO_ROOT = _HERE.parent.parent
sys.path.insert(0, str(REPO_ROOT))

from gitgalaxy.standards.analysis_lens import GENERAL_FUNCTION_INFERENCE_MODEL  # noqa: E402

DEFAULT_DB = REPO_ROOT / "docs" / "self_scan" / "gitgalaxy_master.db"
FEATURE_PREFIX = "log_density_"


def brain_input_columns() -> set[str]:
    """function_data columns the function brain reads (its density features, via DNA_SOURCES keys)."""
    names = GENERAL_FUNCTION_INFERENCE_MODEL["FEATURE_NAMES"]
    return {n[len(FEATURE_PREFIX) :] for n in names if n.startswith(FEATURE_PREFIX)}


def numeric_columns(con: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in con.execute(f"PRAGMA table_info({table})") if r[2] in ("INTEGER", "REAL")]


def _nonzero(con: sqlite3.Connection, table: str, col: str) -> int:
    return con.execute(f'SELECT COUNT(*) FROM {table} WHERE COALESCE("{col}", 0) != 0').fetchone()[0]


PROBE_TIMEOUT_S = 120.0


def _fires_anywhere(path: str, col: str, timeout_s: float = PROBE_TIMEOUT_S) -> str | None:
    """Where ``col`` is non-zero in an evidence DB: ``function``, ``file``, ``none``, or None (not probed/timed out)."""
    econ = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        deadline = time.monotonic() + timeout_s
        econ.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 100000)
        found = "none"
        try:
            for table, label in (("function_data", "function"), ("file_data", "file")):
                if col not in numeric_columns(econ, table):
                    continue
                if econ.execute(f'SELECT 1 FROM {table} WHERE COALESCE("{col}", 0) != 0 LIMIT 1').fetchone():
                    return label
        except sqlite3.OperationalError:
            return None  # interrupted by the timeout: unknown, never "none"
        return found
    finally:
        econ.close()


def classify(con: sqlite3.Connection, evidence_dbs: list[str] | None = None) -> list[dict]:
    """One row per always-zero function_data column, with its evidence and reason.

    With ``evidence_dbs`` (multi-language scan DBs), a column that is zero at both levels in ``con`` is
    split: ``language-dependent`` (fires in an evidence DB) or ``no producer`` (zero in all of them).
    """
    fn_cols = numeric_columns(con, "function_data")
    file_cols = set(numeric_columns(con, "file_data"))
    brain = brain_input_columns()
    out = []
    for col in fn_cols:
        if _nonzero(con, "function_data", col):
            continue
        non_null = con.execute(f'SELECT COUNT("{col}") FROM function_data').fetchone()[0]
        file_nz = _nonzero(con, "file_data", col) if col in file_cols else None
        if non_null == 0:
            reason = "unpopulated"
        elif file_nz:
            reason = "file-level only"
        else:
            reason = "no hits at either level"
            if evidence_dbs:
                seen = [_fires_anywhere(db, col) for db in evidence_dbs]
                if any(x in ("function", "file") for x in seen):
                    reason = "language-dependent"
                elif all(x == "none" for x in seen):
                    reason = "no producer"
        out.append({"column": col, "reason": reason, "file_rows_nonzero": file_nz, "brain_input": col in brain})
    return out


def render(con: sqlite3.Connection, evidence_dbs: list[str] | None = None) -> str:
    rows = classify(con, evidence_dbs)
    n = con.execute("SELECT COUNT(*) FROM function_data").fetchone()[0]
    lines = [
        f"{len(rows)} of the numeric function_data columns are zero or NULL on all {n} function rows.",
        "",
        "| column | reason | file_data rows non-zero | function-brain input |",
        "|---|---|---|---|",
    ]
    for r in rows:
        fnz = "n/a" if r["file_rows_nonzero"] is None else r["file_rows_nonzero"]
        lines.append(f"| `{r['column']}` | {r['reason']} | {fnz} | {'yes' if r['brain_input'] else 'no'} |")
    return "\n".join(lines) + "\n"


def problems(rows: list[dict]) -> list[str]:
    return [
        f"{r['column']!r} is zero on every function row but is an input of the function archetype brain"
        for r in rows
        if r["brain_input"]
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cmd", choices=("report", "check"))
    parser.add_argument("--db", default=str(DEFAULT_DB))
    parser.add_argument(
        "--evidence-db",
        action="append",
        default=[],
        help="multi-language scan DB (repeatable) used to split 'no hits at either level' into "
        "'language-dependent' and 'no producer'",
    )
    args = parser.parse_args(argv)
    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    try:
        if args.cmd == "report":
            sys.stdout.write(render(con, args.evidence_db))
            return 0
        bad = problems(classify(con, args.evidence_db))
        for line in bad:
            print(line)
        return 1 if bad else 0
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())
