"""SOP-002-v1 specification-grade decoy suite for IBM Db2 SQL (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1)
Covers all 33/33 code-stream keyword families defined in db2_sql.py through the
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
_EXTRACTOR = StructuralExtractor("db2_sql", LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, "db2_sql")
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# All 33/33 Db2 SQL code-stream families with authentic Db2 SQL positive controls (Req C).
DB2_SQL_FAMILIES: dict[str, str] = {
    "api": "CREATE VIEW my_view AS SELECT 1 FROM SYSIBM.SYSDUMMY1;",
    "auth_middleware": "GRANT SELECT ON my_table TO app_user;",
    "bitwise_ops": "SELECT BITAND(a, b) FROM SYSIBM.SYSDUMMY1;",
    "branch": "IF x > 0 THEN SET y = 1; END IF;",
    "cleanup": "CLOSE c1;",
    "comprehensions": "SELECT SUM(x) OVER(PARTITION BY g) FROM t;",
    "concurrency": "SELECT 1 FROM t WITH UR;",
    "debug_prints": "ECHO Starting batch;",
    "decorators": "SELECT 1 FROM t OPTIMIZE FOR 10 ROWS;",
    "encapsulation": "DECLARE GLOBAL TEMPORARY TABLE tmp1 (id INT);",
    "events": "CREATE TRIGGER tr1 AFTER INSERT ON t FOR EACH ROW MODE DB2SQL BEGIN ATOMIC END;",
    "explicit_casts": "SELECT XMLCAST(x AS INT) FROM t;",
    "globals": "SET CURRENT SQLID = 'APPUSER';",
    "high_risk_execution": "EXECUTE IMMEDIATE stmt;",
    "immutability_locks": "SELECT 1 FROM t FOR READ ONLY;",
    "import": "CONNECT TO SAMPLE;",
    "io": "FETCH c1 INTO v1;",
    "ipc_rpc_bridges": "CREATE SERVER s1 WRAPPER drda;",
    "listeners": "CREATE TRIGGER tr1 BEFORE INSERT ON t FOR EACH ROW MODE DB2SQL BEGIN ATOMIC END;",
    "memory_alloc": "CREATE TABLESPACE ts1 BUFFERPOOL BP0;",
    "panics_and_aborts": "SIGNAL SQLSTATE '75001';",
    "reflection_metaprogramming": "DESCRIBE INPUT stmt INTO sqlda;",
    "regex_execution": "SELECT 1 FROM t WHERE name LIKE 'A%';",
    "safety": "DECLARE CONTINUE HANDLER FOR SQLEXCEPTION SET rc = 1;",
    "safety_bypasses": "ALTER TABLE t ACTIVATE NOT LOGGED INITIALLY;",
    "scientific": "SELECT SQRT(x) FROM SYSIBM.SYSDUMMY1;",
    "serialization_parsing": "SELECT JSON_VALUE(doc, '$.a') FROM t;",
    "state_mutation": "INSERT INTO t VALUES (1);",
    "sync_locks": "LOCK TABLE t IN EXCLUSIVE MODE;",
    "telemetry": "RUNSTATS ON TABLE my_schema.t;",
    "test": "EXPLAIN PLAN FOR SELECT 1 FROM t;",
    "thread_sleeps": "CALL DBMS_LOCK.SLEEP(5);",
    "time_date_logic": "SELECT CURRENT_DATE FROM SYSIBM.SYSDUMMY1;",
}


def test_db2_sql_covers_all_defined_code_stream_families():
    families, _, defined = fvc.engine_grid()
    expected = (defined["db2_sql"] & {f.key for f in families}) - fdr.NON_DECOY_FAMILIES
    assert set(DB2_SQL_FAMILIES) == expected


@pytest.mark.parametrize(("family", "stmt"), sorted(DB2_SQL_FAMILIES.items()))
def test_db2_sql_positive_control_and_all_spec_comment_forms(family: str, stmt: str):
    # G1: Positive control
    assert _hits(family, stmt + "\n") >= 1, f"G1 failed for db2_sql.{family}: {stmt!r}"
    # Req A: All IBM Db2 SQL comment forms (Db2 does not nest `/* */`)
    # 1. Full-line `--` comment
    assert _hits(family, f"-- {stmt}\n") == 0, f"G2 -- comment leak for db2_sql.{family}"
    # 2. Single-line `/* ... */` block comment
    assert _hits(family, f"/* {stmt} */\n") == 0, f"G2 /* */ comment leak for db2_sql.{family}"
    # 3. Multi-line `/*\n ... \n*/` block comment
    assert _hits(family, f"/*\n{stmt}\n*/\n") == 0, f"G3 multi-line /* */ leak for db2_sql.{family}"
    # 4. Inline trailing `--` comment (delta over prefix)
    base_dash = _hits(family, "SELECT 1 FROM SYSIBM.SYSDUMMY1 -- SENTINEL_NOOP\n")
    assert _hits(family, f"SELECT 1 FROM SYSIBM.SYSDUMMY1 -- {stmt}\n") <= base_dash, (
        f"G4 inline -- leak for db2_sql.{family}"
    )
    # 5. Inline `/* ... */` comment (delta over prefix)
    base_blk = _hits(family, "SELECT 1 FROM SYSIBM.SYSDUMMY1 /* SENTINEL_NOOP */;\n")
    assert _hits(family, f"SELECT 1 FROM SYSIBM.SYSDUMMY1 /* {stmt} */;\n") <= base_blk, (
        f"G4 inline /* */ leak for db2_sql.{family}"
    )
    # 6. String-to-comment boundary
    base_sc = _hits(family, "SELECT 'http://x' FROM SYSIBM.SYSDUMMY1 -- SENTINEL_NOOP\n")
    assert _hits(family, f"SELECT 'http://x' FROM SYSIBM.SYSDUMMY1 -- {stmt}\n") <= base_sc, (
        f"G6b string-comment leak for db2_sql.{family}"
    )


def test_db2_sql_all_branch_word_and_call_prefix_boundaries():
    """Req B: Exhaustive all-branch G5 boundary check across all Db2 SQL rules."""
    rules = LANGUAGE_DEFINITIONS["db2_sql"]["rules"]
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(DB2_SQL_FAMILIES):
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
    assert leaks == [], f"Db2 SQL G5 word-boundary leaks: {leaks}"


@pytest.mark.parametrize(
    ("family", "negative_src"),
    [
        # Req D: Cross-family / contract negative controls
        # Closing END IF / END CASE are not decision points
        ("branch", "END IF;\nEND CASE;\n"),
        # FETCH FIRST 10 ROWS ONLY is a row-limit clause, not cursor I/O
        ("io", "SELECT 1 FROM t FETCH FIRST 10 ROWS ONLY;\n"),
        # Plain SELECT is not a state mutation
        ("state_mutation", "SELECT col FROM t;\n"),
        # Clock read is not a thread sleep
        ("thread_sleeps", "SELECT CURRENT_DATE FROM SYSIBM.SYSDUMMY1;\n"),
    ],
)
def test_db2_sql_cross_family_negative_controls(family: str, negative_src: str):
    assert _hits(family, negative_src) == 0
