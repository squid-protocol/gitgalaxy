"""Tests for cross-customer readiness report aggregation (#4727)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from gitgalaxy.tools.readiness import aggregate as agg_mod
from gitgalaxy.tools.readiness import schema

REPO = Path(__file__).resolve().parents[2]
GAP_DIR = REPO / "tests" / "fixtures" / "gap_prevalence"


def _make_assess_report(
    *,
    prog_prefix: str,
    copybook: str,
    gaps_by_prog: dict[str, list[str]],
    redact_key: bytes | None = None,
) -> dict[str, Any]:
    progs = sorted(gaps_by_prog)
    inv: dict[str, Any] = {
        "statements": {"MOVE": {"count": 10, "programs": progs}},
        "cics_commands": {"RETURN": {"count": len(progs), "programs": progs}},
        "copybook_resolution_gaps": {f"COPY {copybook}": {"count": 1, "programs": [progs[0]]}},
        "unparsed_programs": [],
        "refusal_families": {},
        "eras": {
            "programs": {
                p: {"era": 2, "earliest": 2, "mixed": False, "tells": [{"tell": "resp", "era": 2, "count": 1}]}
                for p in progs
            },
            "assembler": {},
            "summary": {
                "programs": len(progs),
                "by_era": {"2": len(progs)},
                "mixed": 0,
                "tells": {"resp": len(progs)},
            },
        },
    }
    translation: dict[str, dict[str, Any]] = {}
    for p, classes in gaps_by_prog.items():
        if classes:
            translation[p] = {
                "translation": "holes",
                "statements": 5,
                "translated_statements": 3,
                "holes": len(classes),
                "gap_classes": classes,
            }
        else:
            translation[p] = {"translation": "whole", "statements": 5, "translated_statements": 5, "holes": 0}
    report = schema.project(inv, redact_key=redact_key, tool_version="2.13.0", translation=translation)
    assert schema.validate(report) == [], f"fixture report for {prog_prefix} should be valid"
    return report


def test_aggregate_multiple_assess_reports_ranks_and_strips_identifiers() -> None:
    r1 = _make_assess_report(
        prog_prefix="ACME",
        copybook="ACMECOPY",
        gaps_by_prog={
            "cbl/ACMEPROG1.cbl": ["EXEC CICS WRITE: not modelled"],
            "cbl/ACMEPROG2.cbl": ["EXEC CICS WRITE: not modelled", "MOVE: not modelled"],
            "cbl/ACMEPROG3.cbl": [],
        },
        redact_key=None,
    )
    r2 = _make_assess_report(
        prog_prefix="BETA",
        copybook="BETACOPY",
        gaps_by_prog={
            "cbl/BETAPROG1.cbl": ["EXEC CICS WRITE: not modelled"],
            "cbl/BETAPROG2.cbl": ["EXEC SQL: not modelled"],
        },
        redact_key=b"test-redaction-key-4727",
    )

    result = agg_mod.aggregate([r1, r2])
    assert result["schema"] == agg_mod.SCHEMA
    assert result["sources"] == {
        "assess_reports": 2,
        "redacted_reports": 1,
        "prevalence_summaries": 0,
        "prevalence_estates": 0,
        "total_estates": 2,
    }
    assert result["totals"]["programs"] == 5
    assert result["totals"]["translation"] == {"whole": 1, "not_whole": 4, "holes": 4, "refused": 0}
    assert result["eras"]["by_era"] == {"2": 5}
    assert result["eras"]["tells"] == {"resp": 5}
    assert result["copybook_gap_summary"] == {
        "estates_with_gaps": 2,
        "distinct_missing_copybooks": 2,
        "affected_programs": 2,
    }

    backlog = result["backlog"]
    assert backlog[0]["rule"] == "EXEC CICS WRITE: not modelled"
    assert backlog[0]["estates"] == 2
    assert backlog[0]["programs"] == 3
    assert backlog[0]["only"] == 2
    assert backlog[0]["one_away"] == 1

    # Feature prevalence across both estates
    stmts = {row["name"]: row for row in result["features"]["statements"]}
    assert stmts["MOVE"] == {"name": "MOVE", "estates": 2, "programs": 5, "count": 20}

    # Zero identifiers (plain names OR redacted P-/C- labels) in JSON or Markdown
    dumped = json.dumps(result)
    md = agg_mod.render_markdown(result)
    for surface in (dumped, md):
        for secret in ("ACMEPROG1", "ACMECOPY", "BETAPROG1", "BETACOPY"):
            assert secret not in surface
        assert not re.search(r"\b[PC]-[0-9a-f]{12}\b", surface)


def test_aggregate_rejects_invalid_assess_report() -> None:
    bad = {"schema": "gitgalaxy-assess/1", "tool_version": "2.13.0", "redacted": False}
    with pytest.raises(ValueError, match="schema.validate"):
        agg_mod.aggregate([bad])


def test_aggregate_burned_and_census_prevalence_worked_example() -> None:
    burned = json.loads((GAP_DIR / "summary.json").read_text(encoding="utf-8"))
    census = json.loads((GAP_DIR / "census_summary.json").read_text(encoding="utf-8"))

    full = agg_mod.aggregate([], prevalence_summaries=[burned, census])
    assert full["sources"]["prevalence_summaries"] == 2
    assert full["sources"]["prevalence_estates"] == len(burned["estates"]) + len(census["estates"])
    assert full["totals"]["programs"] == burned["programs"] + census["programs"]
    assert full["backlog"]
    # Sorted by descending programs blocked
    prog_counts = [row["programs"] for row in full["backlog"]]
    assert prog_counts == sorted(prog_counts, reverse=True)

    actionable = agg_mod.aggregate([], prevalence_summaries=[burned, census], exclude_source_defects=True)
    assert all(row.get("status") not in agg_mod.NON_ACTIONABLE_STATUSES for row in actionable["backlog"])
    assert len(actionable["backlog"]) < len(full["backlog"])

    # Markdown separates actionable vs non-actionable, omits false '0 refused', and scrubs source filenames
    md = agg_mod.render_markdown(full)
    assert "## Executive Summary" in md
    assert "## Actionable Backlog (Translator & Runtime Gaps)" in md
    assert "## Non-Actionable: Source Defects & Refused Inputs" in md
    assert md.index("## Actionable Backlog") < md.index("## Non-Actionable:")
    assert "0 refused" not in md
    assert "Era none" not in md
    assert "Unclassified:" in md
    assert "epscsmrd.cbl" not in json.dumps(full)
    assert "epscsmrd.cbl" not in md


def test_cli_end_to_end_and_error_paths(tmp_path: Path) -> None:
    from gitgalaxy import cli as gg_cli

    r1 = _make_assess_report(
        prog_prefix="CLI",
        copybook="CLICOPY",
        gaps_by_prog={"cbl/CLIPROG1.cbl": ["EXEC CICS WRITE: not modelled"]},
        redact_key=b"cli-key",
    )
    in_path = tmp_path / "secret_customer_acme.json"
    in_path.write_text(json.dumps(r1), encoding="utf-8")
    out_json = tmp_path / "backlog.json"
    out_md = tmp_path / "backlog.md"

    rc = gg_cli.main(
        [
            "aggregate",
            str(in_path),
            "--prevalence",
            str(GAP_DIR / "summary.json"),
            "--out",
            str(out_json),
            "--summary-md",
            str(out_md),
        ]
    )
    assert rc == 0
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    md = out_md.read_text(encoding="utf-8")
    assert payload["sources"]["assess_reports"] == 1
    assert payload["sources"]["prevalence_summaries"] == 1
    assert "secret_customer_acme" not in out_json.read_text(encoding="utf-8")
    assert "secret_customer_acme" not in md
    assert "Actionable Backlog" in md

    assert agg_mod.main([]) == agg_mod.EXIT_USAGE
    bad_path = tmp_path / "bad.json"
    bad_path.write_text('{"schema": "wrong"}', encoding="utf-8")
    assert agg_mod.main([str(bad_path)]) == agg_mod.EXIT_USAGE
