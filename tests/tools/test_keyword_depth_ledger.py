"""tests/tools/keyword_depth_ledger.py: the levels, the audit and the committed ledger (#12170)."""

import copy
import re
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


def test_every_family_has_its_own_child_issue():
    # #12204: the numbers were derived from the rank, which moved after the issues were filed (10 ledgers were wrong).
    data = kdl.all_cells()
    assert set(data["order"]) == set(kdl.CHILD_ISSUES)
    assert len(set(kdl.CHILD_ISSUES.values())) == len(kdl.CHILD_ISSUES)
    for family in data["order"]:
        assert (
            data["ledgers"][family]["child_issue"]
            == kdl.CHILD_ISSUES[family]
            == kdl.blank_ledger(family)["child_issue"]
        )


def test_no_core_cell_is_below_a_scored_first_set():
    data = kdl.all_cells()
    assert sum(kdl.tally(data, wave=1)[:3]) == 0
    assert kdl.tally(data, wave=1)[4] >= 371 and kdl.tally(data)[4] >= 1181


def test_a_cell_look_is_the_latest_round_that_covers_it():
    old = {**_hidden(), "cells": {"go": [1, 2, 0, 4], "c": [0, 0, 1, 4]}}
    new = {**_hidden(), "id": "r2", "langs": ["go"]}
    assert kdl.cell_look(_ledger(rounds=[old]), "go")["counts"] == [1, 2, 0, 4]
    look = kdl.cell_look(_ledger(rounds=[old, new]), "go")
    assert look["round"]["id"] == "r2" and look["counts"] is None  # that round kept only the family's total
    assert kdl.cell_look(_ledger(rounds=[old]), "c") is None  # only lookalikes: no score
    assert kdl.cell_look(_ledger(rounds=[old]), "rust") is None


def test_a_family_look_adds_the_rounds_of_its_latest_day():
    day = {**_hidden(), "date": "2026-12-29", "found": 3, "total": 4, "old_found": 1}
    assert kdl.family_look(_ledger(rounds=[_hidden(), day, day])) == (6, 8, 2)
    assert kdl.family_look(_ledger(rounds=[{**day, "old_found": None}])) == (3, 4, None)
    assert kdl.family_look(_ledger()) is None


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
        (lambda d: d["ledgers"]["branch"]["rounds"][-1].update({"found": 1}), "cells add up to"),
        (lambda d: d["ledgers"].pop("cleanup"), "no ledger file"),
        (lambda d: d["ledgers"]["sync_locks"].update({"child_issue": 12204}), "the family's issue is 12202"),
        (lambda d: d["ledgers"]["sync_locks"].update({"child_issue": None}), "the family's issue is 12202"),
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
        # The core 12 and the six languages of the 2026-12-29 batch have their rounds; the rest stop at the inventory (V2).
        look = kdl.cell_look(ledger, lang)
        assert kdl.level_of(data, "test_skip", lang) == ((4, 4) if look else (2, 2)), lang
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
    words = " ".join(re.findall(r"<text [^>]*>([^<]*)</text>", page))  # a long label wraps, so read across the lines
    for level in kdl.LEVELS:
        assert f" {total[level]:,} V{level} {svg.LEVEL_NAME[level]} " in f" {words} "
    drawn = sum(page.count(f'fill="{svg.level_fill(level)}"') for level in kdl.LEVELS)
    assert drawn >= sum(total) and f"{sum(total):,} cells" in page


def test_the_family_percentage_is_the_latest_hidden_round():
    from tests.tools import keyword_depth_matrix_svg as svg

    data = kdl.all_cells()
    assert svg.hidden_look(data, "hardcoded_secrets") is None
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
    assert f"No rule: {na:,}" in page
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
    assert "SOP-007" in page and "Not counted as tested" in " ".join(re.findall(r">([^<]+)</text>", page))
    # once a rated cell is scored its mark goes away
    lang, family = next((la, f) for la, row in ratings.items() for f in row if kdl.level_of(data, f, la)[0] < 3)
    data["predictions"]["outcomes"][f"{family}/{lang}"] = {"date": "2027-01-02", "found": 1, "total": 5}
    assert svg.render(data).count('class="pm"') - 2 == marks - 1


def test_an_unsure_cell_is_not_shown():
    assert kdl.shown_ratings(_predictions()) == {"r": {"io": ("likely bad", 0.9)}, "perl": {"io": ("likely good", 0.1)}}


def test_each_core_memory_alloc_inventory_answers_every_taxonomy_group():
    # #12208 (V1, V2): a group with no form in a language needs its reason, and no inventory names an unknown group.
    core = ["python", "javascript", "java", "go", "rust", "csharp", "cpp", "ruby", "php", "kotlin", "swift", "c"]
    data = kdl.all_cells()
    ledger = data["ledgers"]["memory_alloc"]
    groups = set(ledger["taxonomy"]["groups"])
    assert set(core) <= set(ledger["cells"])
    for lang in core:
        inventory = ledger["cells"][lang]["attest"]["inventory"]
        forms, absent = inventory["forms"], inventory.get("not_applicable", {})
        assert set(forms) | set(absent) == groups and not set(forms) & set(absent), lang
        assert all(forms.values()) and all(absent.values()), lang
        assert kdl.level_of(data, "memory_alloc", lang) == (4, 4), lang
