"""tests/tools/keyword_depth_ledger.py: the levels, the audit and the committed ledger (#12170)."""

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402
from tests.tools import keyword_depth_ledger as kdl  # noqa: E402

FACT = {"first": 5, "holdout": 4, "plants": 7, "lookalikes": 2, "xfail": 0}


def _ledger(**over):
    base = {"family": "cleanup", "child_issue": 1, "taxonomy": None, "rounds": [], "cells": {}}
    return {**base, **over}


def _hidden():
    return {"id": "r", "date": "2026-12-26", "kind": "hidden", "writer": "w", "found": 1, "total": 2}


def test_a_cell_with_nothing_is_v0():
    assert kdl.levels(_ledger(), "go", None) == (0, 0)


def test_a_first_set_needs_plants_and_lookalikes():
    assert kdl.levels(_ledger(), "go", {**FACT, "holdout": 0, "lookalikes": 0})[0] == 0
    assert kdl.levels(_ledger(), "go", {**FACT, "holdout": 0})[0] == 3


def test_a_hidden_set_needs_its_round_on_record():
    assert kdl.levels(_ledger(), "go", FACT)[0] == 3
    assert kdl.levels(_ledger(rounds=[_hidden()]), "go", FACT)[0] == 4


def test_a_skipped_rung_leaves_the_unbroken_level_behind():
    assert kdl.levels(_ledger(rounds=[_hidden()]), "go", FACT) == (4, 0)
    full = _ledger(
        rounds=[_hidden()],
        taxonomy={"date": "d", "by": "b"},
        cells={
            "go": {"attest": {"inventory": {"date": "d"}, "review": {"date": "d", "by": "r"}, "locked": {"date": "d"}}}
        },
    )
    assert kdl.levels(full, "go", FACT) == (6, 6)


def test_the_committed_ledger_audits_clean():
    # Fails when a family or language is added without `ledger init`, a page is stale (`ledger render`), or an attestation is incomplete.
    assert kdl.audit() == []


def test_the_measured_cells_are_the_84_of_rounds_1_and_2_and_the_first_sets():
    data = kdl.all_cells()
    measured = [(family, lang) for family, lang in data["facts"] if lang in data["cells"][family]]
    first_sets = {"serialization_parsing", "telemetry", "memory_alloc", "branch"}
    sliced = {"safety_bypasses"}  # looked at in language slices
    partial = {"debug_prints"}  # #12193: sliced by language, only the looked-at languages have cases yet
    # V3: the blind first set is scored, no hidden set has been opened
    unlooked = {"io", "panics_and_aborts", "safety", "state_mutation"}
    assert sum(1 for family, _ in measured if family not in first_sets | sliced | partial | unlooked) == 84
    assert kdl.tally(data)[4] >= 84
    core = set("python javascript java go rust csharp cpp ruby php kotlin swift c".split())
    for first_set in first_sets:
        first = {lang for family, lang in measured if family == first_set}
        assert first == core
        # V4: the hidden set's first look is recorded for each (#12293, branch #12183); the rest of the family stays at its measured level
        assert {kdl.level_of(data, first_set, lang)[0] for lang in first} == {4}
    # #12190 V4 slices 1 and 2: the hidden looks cover these nine; go, java and rust wait for their rules at V3
    looked = set("swift c cpp csharp javascript python ruby php kotlin".split())
    for family in sliced:
        first = {lang for f, lang in measured if f == family}
        assert first == core
        assert {kdl.level_of(data, family, lang)[0] for lang in looked} == {4}
        assert {kdl.level_of(data, family, lang) for lang in first - looked} == {(3, 3)}
    for family in partial:
        first = {lang for f, lang in measured if f == family}
        assert first and first <= core
        assert {kdl.level_of(data, family, lang)[0] for lang in first} == {4}
    for family_at_v3 in unlooked:
        first = {lang for f, lang in measured if f == family_at_v3}
        assert first == core
        assert {kdl.level_of(data, family_at_v3, lang) for lang in first} == {(3, 3)}


@pytest.mark.parametrize(
    ("edit", "expect"),
    [
        (
            lambda d: d["ledgers"]["cleanup"]["cells"].update({"cobol": {"attest": {"review": {"date": "d"}}}}),
            "needs a date and a reviewer",
        ),
        (
            lambda d: d["ledgers"]["cleanup"]["cells"].update({"cobol": {"attest": {"locked": {"date": "d"}}}}),
            "locked without a review",
        ),
        (
            lambda d: d["ledgers"]["cleanup"]["cells"].update({"cobol": {"attest": {"bogus": {"date": "d"}}}}),
            "unknown attestation",
        ),
        (lambda d: d["ledgers"]["cleanup"]["cells"].update({"nosuchlang": {"attest": {}}}), "has no rule for cleanup"),
        (lambda d: d["ledgers"]["cleanup"]["rounds"][0].update({"writer": ""}), "lacks writer"),
        (lambda d: d["ledgers"]["cleanup"].update({"rounds": []}), "no hidden round recorded"),
        (lambda d: d["ledgers"].pop("cleanup"), "no ledger file"),
    ],
)
def test_the_audit_names_each_kind_of_problem(edit, expect):
    data = copy.deepcopy(kdl.all_cells())
    edit(data)
    assert any(expect in problem for problem in kdl.audit(data))


def test_each_test_skip_inventory_answers_every_taxonomy_group():
    # #12231 (V1, V2): a group with no form in a language needs its reason, and no inventory may name a group outside the taxonomy.
    data = kdl.all_cells()
    ledger = data["ledgers"]["test_skip"]
    groups = set(ledger["taxonomy"]["groups"])
    core = "python javascript java go rust csharp cpp ruby php kotlin swift c".split()
    for lang, cell in ledger["cells"].items():
        inventory = cell["attest"]["inventory"]
        forms, absent = inventory["forms"], inventory.get("not_applicable", {})
        assert set(forms) | set(absent) == groups and not set(forms) & set(absent), lang
        assert all(forms.values()) and all(absent.values()), lang
        # The core 12 have their rounds; the rest stop at the inventory (V2).
        assert kdl.level_of(data, "test_skip", lang) == ((4, 4) if lang in core else (2, 2)), lang
    assert set(core) < set(ledger["cells"])
    # Every language whose registry has a test_skip rule answers: forms, or a stated "no test-skip form".
    ruled = {lang for lang, spec in LANGUAGE_DEFINITIONS.items() if spec.get("rules", {}).get("test_skip")}
    assert ruled <= set(ledger["cells"])
