"""Validation tests for the pre-registered #11526 time-architecture separation corpus."""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS_PATH = REPO_ROOT / "docs" / "research" / "time_architecture_separation_corpus_11526.json"
DOC_PATH = REPO_ROOT / "docs" / "research" / "time_architecture_separation_corpus_11526.md"

EXPECTED_GROUPS = {"preemptive", "linear", "reactive", "queued", "clockwork", "time_blind"}
VALID_RUNGS = {"time-blind", "time-aware", "time-arbitrating"}
VALID_STANCES = {"self_hosted", "delegated", "passive", "mixed"}
VALID_SHAPES = {"linear", "reactive", "queued", "clockwork", "preemptive", "none"}
SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def _load_corpus() -> dict:
    assert CORPUS_PATH.is_file(), f"Missing corpus manifest: {CORPUS_PATH}"
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


def test_corpus_preregistration_metadata() -> None:
    data = _load_corpus()
    assert data["schema_version"] == 1
    assert data["issue"] == 11526
    assert data["epic"] == 11518
    assert data["preregistered_before_clock_card"] is True
    assert set(data["groups"].keys()) == EXPECTED_GROUPS
    assert DOC_PATH.is_file()


def test_corpus_coverage_and_balance() -> None:
    data = _load_corpus()
    repos = data["repos"]
    assert 15 <= len(repos) <= 20

    ids = [r["id"] for r in repos]
    assert len(ids) == len(set(ids)), "Duplicate repo IDs in corpus"

    counts = dict.fromkeys(EXPECTED_GROUPS, 0)
    for entry in repos:
        group = entry["expected_group"]
        assert group in EXPECTED_GROUPS, f"Unknown group: {group}"
        counts[group] += 1

        assert SHA_RE.match(entry["commit"]), f"{entry['id']} must pin a full 40-hex commit SHA"
        assert entry["url"].startswith("https://github.com/"), f"Bad URL for {entry['id']}"
        assert entry["license"], f"Missing license for {entry['id']}"
        assert entry["languages"], f"Missing languages for {entry['id']}"
        assert entry["expected_rung"] in VALID_RUNGS
        assert entry["expected_stance"] in VALID_STANCES
        assert entry["expected_shape_primary"] in VALID_SHAPES
        assert isinstance(entry["expected_shape_secondary"], list)
        for sec in entry["expected_shape_secondary"]:
            assert sec in VALID_SHAPES and sec != "none"
            assert sec != entry["expected_shape_primary"]

        assert entry["justification"].strip(), f"Missing justification for {entry['id']}"
        evidence = entry["source_evidence"]
        assert isinstance(evidence, list) and len(evidence) >= 1, f"Missing source evidence for {entry['id']}"
        for item in evidence:
            assert item["file"].strip()
            assert item["lines"].strip()
            assert item["observation"].strip()

    for group, count in counts.items():
        assert count >= 3, f"Group {group!r} has only {count} repos; need >= 3"


def test_agc_anchor_ground_truth() -> None:
    data = _load_corpus()
    anchors = [r for r in data["repos"] if r.get("anchor")]
    assert len(anchors) == 1
    anchor = anchors[0]
    assert anchor["id"] == "apollo11-luminary099"
    assert anchor["expected_group"] == "preemptive"
    assert anchor["expected_rung"] == "time-arbitrating"
    assert anchor["expected_stance"] == "self_hosted"

    gt = data["agc_ground_truth"]
    assert gt["repo_id"] == anchor["id"]
    assert gt["scheduler"]["mechanism"]
    assert gt["scheduler"]["priority_rule"]
    assert len(gt["scheduler"]["source_citations"]) >= 1

    budget_names = {b["name"] for b in gt["budgets"]}
    required_budgets = {
        "core_sets_dynamic_count",
        "vac_areas_count",
        "waitlist_task_slots",
        "conic_kepler_iteration_cap",
        "restart_phase_groups",
    }
    assert required_budgets.issubset(budget_names)

    for b in gt["budgets"]:
        assert isinstance(b["value"], int) and b["value"] > 0
        assert isinstance(b["syntactically_present"], bool)
        assert b["expected_bounds_channel_status"] in {"recoverable", "structural_miss_expected"}
        assert len(b["source_citations"]) >= 1
