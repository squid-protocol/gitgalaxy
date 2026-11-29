"""SOP-002-v1 specification-grade decoy suite for PostgreSQL / PL/pgSQL (#8863).

Protocol: docs/agents/decoy-spec-protocol.md (SOP-002-v1)
Covers all 36/36 code-stream keyword families defined in postgresql.py through the
real Prism.split_streams() + StructuralExtractor.splice() pipeline.

Known engine leak locked with strict xfail:
- https://github.com/squid-protocol/gitgalaxy/issues/9550: PostgreSQL nested
  block comments (`/* outer /* inner */ kw */`, SQL Lexical Structure §4.1.5)
  terminate at the first `*/` in Prism.split_streams().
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
_EXTRACTOR = StructuralExtractor("postgresql", LANGUAGE_DEFINITIONS)


def _hits(family: str, src: str) -> int:
    ref = _PRISM.split_streams(src, "postgresql")
    res = _EXTRACTOR.splice(
        code_stream=ref["code_stream"],
        comment_stream=ref["comment_stream"],
        raw_content=src,
    )
    return int((res.get("equations") or {}).get(family, 0))


# All 36/36 PostgreSQL code-stream families with authentic PostgreSQL positive controls (Req C).
POSTGRESQL_FAMILIES: dict[str, str] = {
    "api": "CREATE VIEW my_view AS SELECT 1;",
    "auth_middleware": "GRANT SELECT ON my_table TO app_user;",
    "bitwise_ops": "SELECT bit_and(flags) FROM t;",
    "branch": "IF x > 0 THEN y := 1; END IF;",
    "cleanup": "CLOSE c1;",
    "closures": "DO $$ BEGIN NULL; END $$;",
    "comprehensions": "SELECT SUM(x) OVER() FROM t;",
    "concurrency": "SET TRANSACTION ISOLATION LEVEL SERIALIZABLE;",
    "debug_prints": "RAISE NOTICE 'hi';",
    "decorators": "CREATE FUNCTION f() RETURNS INT LANGUAGE SQL IMMUTABLE AS 'SELECT 1';",
    "encapsulation": "CREATE TEMP TABLE tmp1 (id INT);",
    "events": "NOTIFY my_channel;",
    "explicit_casts": "SELECT CAST(x AS INT);",
    "generics": "CREATE FUNCTION f(x anyelement) RETURNS anyelement LANGUAGE SQL AS 'SELECT x';",
    "globals": "SELECT current_setting('work_mem');",
    "high_risk_execution": "CREATE FUNCTION f() RETURNS VOID SECURITY DEFINER LANGUAGE SQL AS '';",
    "immutability_locks": "SET TRANSACTION READ ONLY;",
    "import": "CREATE EXTENSION pgcrypto;",
    "io": "FETCH c1 INTO v1;",
    "ipc_rpc_bridges": "CREATE SERVER s1 FOREIGN DATA WRAPPER postgres_fdw;",
    "listeners": "CREATE TRIGGER tr1 INSTEAD OF INSERT ON v FOR EACH ROW EXECUTE FUNCTION f();",
    "memory_alloc": "CREATE TABLE t (id INT) TABLESPACE fast_ts;",
    "panics_and_aborts": "RAISE EXCEPTION 'boom';",
    "reflection_metaprogramming": "IF TG_OP = 'INSERT' THEN RETURN NEW; END IF;",
    "regex_execution": "SELECT x FROM t WHERE x SIMILAR TO 'a%';",
    "safety": "COMMIT;",
    "safety_bypasses": "CREATE UNLOGGED TABLE t (id INT);",
    "scientific": "SELECT sqrt(x);",
    "serialization_parsing": "SELECT to_jsonb(r);",
    "state_mutation": "INSERT INTO t VALUES (1);",
    "sync_locks": "LOCK TABLE t IN ACCESS EXCLUSIVE MODE;",
    "system_config_mutation": "ALTER SYSTEM SET work_mem = '64MB';",
    "telemetry": "ANALYZE t;",
    "test": "SELECT lives_ok('SELECT 1');",
    "thread_sleeps": "SELECT pg_sleep_for('1 second');",
    "time_date_logic": "SELECT CURRENT_DATE;",
}


def test_postgresql_covers_all_defined_code_stream_families():
    families, _, defined = fvc.engine_grid()
    expected = (defined["postgresql"] & {f.key for f in families}) - fdr.NON_DECOY_FAMILIES
    assert set(POSTGRESQL_FAMILIES) == expected


@pytest.mark.parametrize(("family", "stmt"), sorted(POSTGRESQL_FAMILIES.items()))
def test_postgresql_positive_control_and_all_spec_comment_forms(family: str, stmt: str):
    # G1: Positive control
    assert _hits(family, stmt + "\n") >= 1, f"G1 failed for postgresql.{family}: {stmt!r}"
    # Req A: All standard SQL comment forms supported by PostgreSQL
    # 1. Full-line `--` comment
    assert _hits(family, f"-- {stmt}\n") == 0, f"G2 -- comment leak for postgresql.{family}"
    # 2. Single-line `/* ... */` block comment
    assert _hits(family, f"/* {stmt} */\n") == 0, f"G2 /* */ comment leak for postgresql.{family}"
    # 3. Multi-line `/*\n ... \n*/` block comment
    assert _hits(family, f"/*\n{stmt}\n*/\n") == 0, f"G3 multi-line /* */ leak for postgresql.{family}"
    # 4. Inline trailing `--` comment (delta over prefix)
    base_dash = _hits(family, "SELECT 1 -- SENTINEL_NOOP\n")
    assert _hits(family, f"SELECT 1 -- {stmt}\n") <= base_dash, f"G4 inline -- leak for postgresql.{family}"
    # 5. Inline `/* ... */` comment (delta over prefix)
    base_blk = _hits(family, "SELECT 1 /* SENTINEL_NOOP */;\n")
    assert _hits(family, f"SELECT 1 /* {stmt} */;\n") <= base_blk, f"G4 inline /* */ leak for postgresql.{family}"
    # 6. String-to-comment boundary
    base_sc = _hits(family, "SELECT 'http://x' -- SENTINEL_NOOP\n")
    assert _hits(family, f"SELECT 'http://x' -- {stmt}\n") <= base_sc, (
        f"G6b string-comment leak for postgresql.{family}"
    )


@pytest.mark.xfail(
    strict=True,
    reason="https://github.com/squid-protocol/gitgalaxy/issues/9550",
)
def test_postgresql_nested_block_comment():
    """Req A: PostgreSQL allows nested `/* /* ... */ ... */` block comments (§4.1.5)."""
    assert _hits("branch", "/* outer /* inner */ IF x > 0 THEN y := 1; END IF; */\n") == 0


def test_postgresql_all_branch_word_and_call_prefix_boundaries():
    """Req B: Exhaustive all-branch G5 boundary check across all PostgreSQL rules."""
    rules = LANGUAGE_DEFINITIONS["postgresql"]["rules"]
    leaks: list[tuple[str, str, str]] = []
    for fam in sorted(POSTGRESQL_FAMILIES):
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
    assert leaks == [], f"PostgreSQL G5 word-boundary leaks: {leaks}"


@pytest.mark.parametrize(
    ("family", "negative_src"),
    [
        # Req D: Cross-family / contract negative controls
        # Plain SELECT without WHERE/CASE/IF is not a branch
        ("branch", "SELECT 1, 2 FROM my_table;\n"),
        # Plain SELECT is not a state mutation
        ("state_mutation", "SELECT col FROM my_table;\n"),
        # Clock read is not a thread sleep
        ("thread_sleeps", "SELECT CURRENT_DATE;\n"),
        # pg_sleep_for is a sleep, not time_date_logic
        ("time_date_logic", "SELECT pg_sleep_for('1 second');\n"),
        # RAISE NOTICE is a debug print, not a panic/abort
        ("panics_and_aborts", "RAISE NOTICE 'diagnostic';\n"),
    ],
)
def test_postgresql_cross_family_negative_controls(family: str, negative_src: str):
    assert _hits(family, negative_src) == 0
