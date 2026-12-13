"""Tests for #4713: per-program cobolrt runtime rule usage in det sweep, evidence report, and staleness."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cobolrt_exit_report
import det_coverage_ledger as dcl
import equivalence
import evidence
import evidence_report as er


def test_collect_runtime_rules_merges_across_runs(tmp_path: Path) -> None:
    (tmp_path / "java" / "out").mkdir(parents=True)
    (tmp_path / "faults" / "f1" / "out").mkdir(parents=True)
    (tmp_path / "java" / "out" / "RUNTIME-RULES").write_text(
        json.dumps({"RT-NUM-PACKED-SIGN": 10, "RT-NUM-BINARY-BYTE-ORDER": 5}),
        encoding="utf-8",
    )
    (tmp_path / "faults" / "f1" / "out" / "RUNTIME-RULES").write_text(
        json.dumps({"RT-NUM-PACKED-SIGN": 7, "RT-CBL-COMPARE-FIGURATIVE": 2}),
        encoding="utf-8",
    )
    summary = equivalence._collect_runtime_rules(tmp_path)
    if summary is None:
        raise AssertionError("expected merged runtime_rules summary")
    if summary["counts"] != {
        "RT-CBL-COMPARE-FIGURATIVE": 2,
        "RT-NUM-BINARY-BYTE-ORDER": 5,
        "RT-NUM-PACKED-SIGN": 17,
    }:
        raise AssertionError(f"unexpected merged counts: {summary['counts']}")
    if summary["total_rules"] != 3:
        raise AssertionError(f"expected 3 rules, got {summary['total_rules']}")
    if not summary["summary"].startswith("uses 3 rules"):
        raise AssertionError(f"unexpected headline: {summary['summary']}")


def test_det_coverage_ledger_records_runtime_rules() -> None:
    sample_rules = cobolrt_exit_report.summarize_runtime_rules({"RT-NUM-PACKED-SIGN": 42})
    det = {
        "carddemo-cbpaup0c": {
            "proved": True,
            "coverage": "proven on 14 runs, covering 15/16 paragraphs and 39/40 branches",
            "runtime_rules": sample_rules,
        }
    }
    built = dcl.build(det, old={})
    entry = built["carddemo-cbpaup0c"]
    if entry.get("runtime_rules") != sample_rules:
        raise AssertionError(f"expected runtime_rules in ledger entry: {entry}")


def test_evidence_staleness_accounts_for_rule_set_changes() -> None:
    if "rules" not in evidence.INPUTS or "rules" not in evidence.SCHEDULED:
        raise AssertionError("expected 'rules' in evidence.INPUTS and evidence.SCHEDULED")

    base_cat = {
        "rules": [
            {"id": "RT-A", "status": "MATCHED", "calibration": "uncalibrated", "title": "Rule A"},
            {"id": "RT-B", "status": "ASSUMED", "calibration": "uncalibrated", "title": "Rule B"},
        ]
    }
    raw_base = json.dumps(base_cat).encode("utf-8")

    # 1. Pre-#4713 record without `rules` input stays current (backwards compatible)
    now_base = {"rules": evidence.rules_input(["RT-A"], read=lambda _: raw_base)}
    if "rules" in evidence.changed({"port": {"sha256": "abc"}}, now_base, names=("rules",)):
        raise AssertionError("pre-#4713 record without inputs.rules should not be marked stale")

    # 2. Unchanged catalogue -> current
    stored = {"rules": evidence.rules_input(["RT-A"], read=lambda _: raw_base)}
    if "rules" in evidence.changed(stored, now_base, names=("rules",)):
        raise AssertionError("identical rules catalogue should not be stale")

    # 3. Changing an UNEXERCISED rule (RT-B) -> still current for a program that only exercised RT-A
    mod_unexercised = {
        "rules": [
            {"id": "RT-A", "status": "MATCHED", "calibration": "uncalibrated", "title": "Rule A"},
            {"id": "RT-B", "status": "MATCHED", "calibration": "z/OS-measured", "title": "Rule B calibrated"},
        ]
    }
    now_unex = {"rules": evidence.rules_input(["RT-A"], read=lambda _: json.dumps(mod_unexercised).encode("utf-8"))}
    if "rules" in evidence.changed(stored, now_unex, names=("rules",)):
        raise AssertionError("changing an unexercised rule should not stale a per-rule record")

    # 4. Changing an EXERCISED rule (RT-A) -> STALE on 'rules'
    mod_exercised = {
        "rules": [
            {"id": "RT-A", "status": "DIFFERS", "calibration": "z/OS-measured", "title": "Rule A updated"},
            {"id": "RT-B", "status": "ASSUMED", "calibration": "uncalibrated", "title": "Rule B"},
        ]
    }
    now_ex = {"rules": evidence.rules_input(["RT-A"], read=lambda _: json.dumps(mod_exercised).encode("utf-8"))}
    if "rules" not in evidence.changed(stored, now_ex, names=("rules",)):
        raise AssertionError("changing an exercised rule must mark the record stale on 'rules'")

    # 5. Whole-catalogue record (no by_id) -> STALE whenever cobolrt_rules.json changes
    whole_stored = {"rules": evidence.rules_input(None, read=lambda _: raw_base)}
    whole_now = {"rules": evidence.rules_input(None, read=lambda _: json.dumps(mod_unexercised).encode("utf-8"))}
    if "rules" not in evidence.changed(whole_stored, whole_now, names=("rules",)):
        raise AssertionError("whole-catalogue record must be stale when cobolrt_rules.json changes")


def test_evidence_report_renders_per_program_runtime_rules() -> None:
    rr = cobolrt_exit_report.summarize_runtime_rules({"RT-CBL-COMPARE-FIGURATIVE": 2, "RT-NUM-PACKED-SIGN": 325})
    chosen: dict[str, Any] = {"case": "carddemo-cbpaup0c", "record": {"runtime_rules": rr}}
    enriched = er.runtime_rules_of(chosen, ledger={})
    if enriched is None or enriched["total_rules"] != 2:
        raise AssertionError(f"unexpected runtime_rules_of result: {enriched}")

    prog: dict[str, Any] = {
        "program": "CBPAUP0C",
        "level": "L1",
        "level_current": True,
        "next": ["prove"],
        "translation": {
            "statements": 10,
            "translated": 10,
            "hole_count": 0,
            "holes": [],
            "whole": True,
            "refused": None,
            "gap_classes": [],
            "source_defects": [],
        },
        "equivalence": {"cases": [], "chosen": None},
        "coverage": {"source": None, "infeasible_stated": []},
        "mutation": {"det_port": "not measured"},
        "oracle_backing": [],
        "assumptions": {
            "named_by_commands": [],
            "facts_stated": [],
            "facts_unstated": [],
            "reach": "none",
            "source_read": True,
        },
        "residual": {
            "holes": 0,
            "refused": None,
            "paragraphs_unrun": None,
            "branch_outcomes_unrun": None,
            "facts_unstated": 0,
            "assumed_or_differs_named": [],
            "commands_not_backed": [],
            "commands": 0,
            "commands_backed": 0,
        },
        "runtime_rules": enriched,
    }
    md = "\n".join(er.program_section(prog))
    if "- **Runtime rules (#4713):** uses 2 rules" not in md:
        raise AssertionError(f"missing Runtime rules line in program_section:\n{md}")
    if "`RT-NUM-PACKED-SIGN` (325 hits, MATCHED," not in md:
        raise AssertionError(f"missing rule entry in program_section:\n{md}")

    # evidence.render_page renders ## Runtime rules (#4713)
    t = evidence.equivalence_target("carddemo-cbpaup0c")
    rec = dict(evidence.load(t) or {})
    rec["runtime_rules"] = enriched
    page = evidence.render_page(t, rec)
    if "## Runtime rules (#4713)" not in page or "`RT-CBL-COMPARE-FIGURATIVE`" not in page:
        raise AssertionError(f"missing Runtime rules section in render_page:\n{page}")
