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
    first_sets = {"serialization_parsing", "telemetry", "memory_alloc", "branch", "scientific", "test"}
    sliced = {"safety_bypasses"}  # looked at in language slices
    # #12193 debug_prints, #12196 events: sliced by language, only the looked-at languages have cases yet
    partial = {"debug_prints", "events"}
    # V3: the blind first set is scored, no hidden set has been opened
    unlooked = {
        "panics_and_aborts", "safety", "state_mutation",
        "calls_out", "bitwise_ops", "explicit_casts", "time_date_logic",
    }  # fmt: skip
    assert sum(1 for family, _ in measured if family not in first_sets | sliced | partial | unlooked | {"io"}) == 84
    assert kdl.tally(data)[4] >= 84
    core = set("python javascript java go rust csharp cpp ruby php kotlin swift c".split())
    for first_set in first_sets:
        first = {lang for family, lang in measured if family == first_set}
        assert first == core
        # V4: the hidden set's first look is recorded for each (#12293, branch #12183); the rest of the family stays at its measured level
        assert {kdl.level_of(data, first_set, lang)[0] for lang in first} == {4}
    # #12190 V4 slices 1-4: the hidden looks cover the twelve, then groovy and scala
    for family in sliced:
        first = {lang for f, lang in measured if f == family}
        assert first == core | {"groovy", "scala"}
        assert {kdl.level_of(data, family, lang)[0] for lang in first} == {4}
    for family in partial:
        first = {lang for f, lang in measured if f == family}
        assert first and first <= core
        assert {kdl.level_of(data, family, lang)[0] for lang in first} == {4}
    # #12184 V4 slice 1: io's hidden look covers six languages; the other six stay at V3
    looked = set("python javascript java go rust csharp".split())
    assert {kdl.level_of(data, "io", lang)[0] for lang in looked} == {4}
    assert {kdl.level_of(data, "io", lang) for lang in core - looked} == {(3, 3)}
    assert {lang for family, lang in measured if family == "io"} == core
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


def test_the_svg_matrix_matches_the_ledger_and_is_deterministic():
    from tests.tools import keyword_depth_matrix_svg as svg

    data = kdl.all_cells()
    page = svg.render(data)
    assert page == svg.render(data)
    # every level's count on the legend is the ledger's tally, and every cell with a rule is drawn once
    total = kdl.tally(data)
    for level in kdl.LEVELS:
        assert f"V{level} {svg.LEVEL_NAME[level]}: {total[level]:,}" in page
    drawn = sum(page.count(f'fill="{svg.level_fill(level)}"') for level in kdl.LEVELS)
    assert drawn >= sum(total) and f"{sum(total):,} cells" in page


def test_the_family_percentage_is_the_latest_hidden_round():
    from tests.tools import keyword_depth_matrix_svg as svg

    data = kdl.all_cells()
    assert svg.hidden_look(data, "calls_out") is None
    found, total, _old_found, _old_total = svg.hidden_look(data, "cleanup")
    assert f">{svg.pct(found, total)}%<" in svg.render(data)


def test_cells_lists_who_is_at_a_level():
    data = kdl.all_cells()
    text = kdl.cells_text(data, level=4, wave=1)
    assert text.splitlines()[-1] == f"{kdl.tally(data, wave=1)[4]} cell(s)"
    assert kdl.cells_text(data, level=3, at_least=True, family="io", lang="python").endswith("1 cell(s)")


def test_cells_without_a_rule_are_drawn_as_na_and_counted():
    from tests.tools import keyword_depth_matrix_svg as svg

    data = kdl.all_cells()
    langs = {lang for names in svg.column_order(data) for lang in names[1]}
    na = sum(len(langs) - len(data["cells"][family]) for family in data["order"])
    page = svg.render(data)
    assert f"N/A: the language has no rule for the family: {na:,}" in page
    assert page.count('fill="url(#na)"') == na + 1  # every N/A cell, and the legend swatch


def _predictions(**outcomes):
    return {
        "bands": {"likely_good_max": 0.35, "likely_bad_min": 0.65},
        "high_count": ["io/r"],
        "cells": {"io": {"r": 0.9, "lua": 0.5, "perl": 0.1}},
        "outcomes": outcomes,
    }


def test_predictions_are_tallied_against_their_outcomes():
    row = {"date": "2027-01-02", "found": 1, "total": 5}
    predictions = _predictions(**{"io/r": row, "io/perl": {**row, "found": 3, "total": 6}})
    assert kdl.prediction_problems(predictions) == []
    # half found is not bad: bad is under half
    assert kdl.prediction_tally(predictions) == {
        "likely bad": {"cells": 1, "scored": 1, "bad": 1},
        "unsure": {"cells": 1, "scored": 0, "bad": 0},
        "likely good": {"cells": 1, "scored": 1, "bad": 0},
    }
    text = kdl.predictions_text(predictions).splitlines()
    assert text[0].startswith("io") and "scored 1/5" in text[0] and "high count" in text[0]


@pytest.mark.parametrize(
    ("key", "row"),
    [
        ("io/go", {"date": "d", "found": 1, "total": 5}),
        ("io/r", {"found": 1, "total": 5}),
        ("io/r", {"date": "d", "found": 6, "total": 5}),
        ("io/r", {"date": "d", "found": 0, "total": 0}),
    ],
)
def test_a_bad_prediction_outcome_is_reported(key, row):
    assert kdl.prediction_problems(_predictions(**{key: row}))


def test_a_prediction_never_changes_a_level():
    data = kdl.all_cells()
    before = kdl.tally(data)
    data["predictions"] = _predictions()
    assert kdl.tally(data) == before


def test_the_svg_matrix_marks_only_rated_cells_nobody_has_scored():
    from tests.tools import keyword_depth_matrix_svg as svg

    data = kdl.all_cells()
    data["predictions"] = kdl.load_predictions()
    page = svg.render(data)
    ratings = kdl.shown_ratings(data["predictions"])
    marks = page.count('class="pm"') - 2  # less the two in the legend
    assert 0 < marks <= sum(len(row) for row in ratings.values())
    assert "SOP-007" in page and "Not counted as tested" in page
    # once a rated cell is scored its mark goes away
    lang, family = next((la, f) for la, row in ratings.items() for f in row if kdl.level_of(data, f, la)[0] < 3)
    data["predictions"]["outcomes"][f"{family}/{lang}"] = {"date": "2027-01-02", "found": 1, "total": 5}
    assert svg.render(data).count('class="pm"') - 2 == marks - 1


def test_an_unsure_cell_is_not_shown():
    assert kdl.shown_ratings(_predictions()) == {"r": {"io": ("likely bad", 0.9)}, "perl": {"io": ("likely good", 0.1)}}
