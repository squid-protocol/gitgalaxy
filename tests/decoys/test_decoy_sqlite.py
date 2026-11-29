"""SOP-002-v1 specification-grade decoy suite for SQLite SQL (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1)
Covers all 36/36 code-stream keyword families defined in sqlite.py through the
real Prism.split_streams() + StructuralExtractor.splice() pipeline.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import family_decoy_runner as fdr
import family_validity_chart as fvc

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTOR = StructuralExtractor("sqlite", LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, "sqlite")
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# All 36/36 SQLite code-stream families with authentic SQLite positive controls (Req C).
SQLITE_FAMILIES: dict[str, str] = {
    "api": "CREATE VIEW my_view AS SELECT 1;",
    "bitwise_ops": "SELECT a << 1;",
    "branch": "SELECT CASE WHEN x > 0 THEN 1 ELSE 0 END;",
    "cleanup": "VACUUM;",
    "comprehensions": "SELECT value FROM json_each(doc);",
    "concurrency": "BEGIN EXCLUSIVE;",
    "debug_prints": "SELECT disp(x);",
    "decorators": "SELECT * FROM t INDEXED BY idx_t;",
    "dependency_injection": "SELECT sqlite3_load_extension('mod');",
    "encapsulation": "CREATE TEMP TABLE t (id INT);",
    "events": "CREATE TRIGGER tr1 AFTER INSERT ON t BEGIN SELECT 1; END;",
    "explicit_casts": "SELECT CAST(x AS INTEGER);",
    "generics": "CREATE TABLE t (v ANY);",
    "globals": "SELECT name FROM sqlite_master;",
    "high_risk_execution": "DROP DATABASE main;",
    "immutability_locks": "CREATE TABLE t (id INT) STRICT;",
    "import": "ATTACH DATABASE 'other.db' AS other;",
    "io": "SELECT readfile('a.txt');",
    "ipc_rpc_bridges": "PRAGMA foreign_keys = ON;",
    "listeners": "CREATE TRIGGER tr1 BEFORE INSERT ON t BEGIN SELECT 1; END;",
    "macros": "PRAGMA compile_options;",
    "memory_alloc": "PRAGMA mmap_size = 65536;",
    "panics_and_aborts": "INSERT OR ABORT INTO t VALUES (1);",
    "reflection_metaprogramming": "SELECT json_extract(doc, '$.a');",
    "regex_execution": "SELECT x FROM t WHERE x REGEXP '^a';",
    "safety": "BEGIN TRANSACTION;",
    "safety_bypasses": "DROP TABLE t;",
    "scientific": "SELECT abs(-1);",
    "serialization_parsing": "SELECT json_extract(doc, '$.a');",
    "state_mutation": "UPDATE t SET x = 1;",
    "sync_locks": "BEGIN EXCLUSIVE;",
    "telemetry": "SELECT * FROM sqlite_stat1;",
    "test": "EXPLAIN QUERY PLAN SELECT 1;",
    "test_skip": "PRAGMA ignore_check_constraints = ON;",
    "thread_sleeps": "PRAGMA busy_timeout = 5000;",
    "time_date_logic": "SELECT strftime('%Y', 'now');",
}


def test_sqlite_covers_all_defined_code_stream_families():
    families, _, defined = fvc.engine_grid()
    expected = (defined["sqlite"] & {f.key for f in families}) - fdr.NON_DECOY_FAMILIES
    assert set(SQLITE_FAMILIES) == expected


@pytest.mark.parametrize(("family", "stmt"), sorted(SQLITE_FAMILIES.items()))
def test_sqlite_positive_control_and_all_spec_comment_forms(family: str, stmt: str):
    # G1: Positive control
    assert _hits(family, stmt + "\n") >= 1, f"G1 failed for sqlite.{family}: {stmt!r}"
    # Req A: All SQLite SQL comment forms (SQLite does not nest `/* */`)
    # 1. Full-line `--` comment
    assert _hits(family, f"-- {stmt}\n") == 0, f"G2 -- comment leak for sqlite.{family}"
    # 2. Single-line `/* ... */` block comment
    assert _hits(family, f"/* {stmt} */\n") == 0, f"G2 /* */ comment leak for sqlite.{family}"
    # 3. Multi-line `/*\n ... \n*/` block comment
    assert _hits(family, f"/*\n{stmt}\n*/\n") == 0, f"G3 multi-line /* */ leak for sqlite.{family}"
    # 4. Inline trailing `--` comment (delta over prefix)
    base_dash = _hits(family, "SELECT 1 -- SENTINEL_NOOP\n")
    assert _hits(family, f"SELECT 1 -- {stmt}\n") <= base_dash, f"G4 inline -- leak for sqlite.{family}"
    # 5. Inline `/* ... */` comment (delta over prefix)
    base_blk = _hits(family, "SELECT 1 /* SENTINEL_NOOP */;\n")
    assert _hits(family, f"SELECT 1 /* {stmt} */;\n") <= base_blk, f"G4 inline /* */ leak for sqlite.{family}"
    # 6. String-to-comment boundary
    base_sc = _hits(family, "SELECT 'http://x' -- SENTINEL_NOOP\n")
    assert _hits(family, f"SELECT 'http://x' -- {stmt}\n") <= base_sc, f"G6b string-comment leak for sqlite.{family}"


def test_sqlite_all_branch_word_and_call_prefix_boundaries():
    """Req B: Exhaustive all-branch G5 boundary check across all SQLite rules."""
    rules = LANGUAGE_DEFINITIONS["sqlite"]["rules"]
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(SQLITE_FAMILIES):
        pat = rules[fam]
        for cand in fdr.scrape_candidates(pat.pattern, fam):
            if not re.match(r"^[A-Za-z_][A-Za-z0-9_]{1,40}$", cand):
                continue
            bare_ctx = next((c for c in (cand, f"{cand}(x)", f"{cand}(x, y)") if _hits(fam, c + "\n") > 0), None)
            if bare_ctx is None:
                continue
            decoy = (
                f"my_{bare_ctx}\n"
                if "(" in bare_ctx
                else (f"MY_{cand}_VAL\n" if cand.isupper() else f"my_{cand}_val\n")
            )
            if _hits(fam, decoy) > 0:
                leaks.append((fam, cand, decoy.strip()))
    assert leaks == [], f"SQLite G5 word-boundary leaks: {leaks}"


@pytest.mark.parametrize(
    ("family", "negative_src"),
    [
        # Req D: Cross-family / contract negative controls
        # Plain SELECT without WHERE/CASE is not a branch
        ("branch", "SELECT 1, 2 FROM my_table;\n"),
        # Plain SELECT is not a state mutation
        ("state_mutation", "SELECT col FROM my_table;\n"),
        # Clock read is not a thread sleep
        ("thread_sleeps", "SELECT strftime('%Y-%m-%d', 'now');\n"),
        # PRAGMA busy_timeout is a sleep/wait, not time_date_logic
        ("time_date_logic", "PRAGMA busy_timeout = 5000;\n"),
    ],
)
def test_sqlite_cross_family_negative_controls(family: str, negative_src: str):
    assert _hits(family, negative_src) == 0
