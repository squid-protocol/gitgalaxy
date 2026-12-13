# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""
Graded archetype validation (#4100): per-level trust state, withholding of
INVALID levels, the shipped validation record, and the drift harness's math.

Corpus-free. The corpus-backed measurement runs in the golden-crucible job
(tests/test_golden_crucible.py::test_archetype_drift_report) and in
archetype-validation.yml on main.
"""

import copy
import json
import sys
from pathlib import Path

import pytest

from gitgalaxy.metrics import archetype_classifier as ac
from gitgalaxy.metrics import archetype_parity as ap
from gitgalaxy.standards import analysis_lens

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import archetype_drift  # noqa: E402

RECORD = analysis_lens.ARCHETYPE_VALIDATION


def _brains():
    return copy.deepcopy(ac.loaded_brains())


def _consistent_brains():
    """The shipped brains with every cross-level label mismatch repaired."""
    b = _brains()
    b["composition_file"]["stoich_archetypes"] = list(b["function"]["cluster_names"])
    # Repo brains roll up code files only, so their inputs never include non-code labels.
    noncode = ap.noncode_file_archetypes(b["composition_file"])
    comp = [c for c in b["composition_file"]["centroids"] if c not in noncode]
    # Keep the repo brain's width (its centroids are fixed); every input a real label.
    b["composition_repo"]["comp_archetypes"] = [
        comp[i % len(comp)] for i in range(len(b["composition_repo"]["comp_archetypes"]))
    ]
    return _rebake(b)


def _rebake(b):
    """What a refreeze would bake: provenance shas for the edited contracts."""
    for lvl, kind in (("composition_file", "file"), ("composition_repo", "repo")):
        b[lvl]["provenance"]["feature_contract_sha"] = ap.feature_contract_sha(b[lvl], kind)
    return b


def _severities(problems, level):
    return [sev for sev, _ in problems[level]]


# ------------------------------------------------------------------ shipped record
def test_record_ships_and_covers_the_loaded_brains():
    """A retrain that lands new brains must re-anchor the record
    (archetype_drift.py rebaseline) -- otherwise every level reads UNVALIDATED."""
    assert RECORD, "archetype_validation.json failed to load"
    fps = RECORD["trained"]["brain_fingerprints"]
    for lvl, brain in ac.loaded_brains().items():
        assert fps.get(lvl) == ap.brain_fingerprint(brain), (
            f"{lvl} brain changed since the validation record was cut -- run "
            "`tests/tools/archetype_drift.py rebaseline` against the engine the new brains were trained on"
        )


def test_record_has_trained_block_and_thresholds():
    t = RECORD["trained"]
    for key in ("engine_version", "engine_commit", "trained_at", "corpus"):
        assert t.get(key), f"trained.{key} missing"
    assert 0 < RECORD["thresholds"]["degraded"] < RECORD["thresholds"]["validated"] <= 1


def test_trained_baseline_exists_for_the_record():
    base = json.loads(archetype_drift.BASELINE_PATH.read_text(encoding="utf-8"))
    assert base["trained_against"]["engine_commit"] == RECORD["trained"]["engine_commit"]
    assert len(base["files"]) > 1000


def test_shipped_status_is_honest_today():
    """Pins the known state of the shipped brains so a new break shows up here. The
    v2.13.0-corpus retrain (#4111) chains every level by name: no level is DEGRADED
    or INVALID, and nothing is withheld (the v2.9.0 brains had composition_file
    DEGRADED and composition_repo INVALID)."""
    levels = ac.validation_status()["levels"]
    for lvl in ap.LEVELS:
        assert levels[lvl]["state"] == "VALIDATED", (lvl, levels[lvl])
        assert not levels[lvl]["withheld"], lvl


# ------------------------------------------------------------------ structural checks
def test_consistent_brains_have_no_structural_problems():
    probs = ap.structural_problems(_consistent_brains())
    for lvl in ap.LEVELS:
        assert not [s for s in _severities(probs, lvl) if s in ("INVALID", "DEGRADED")], probs[lvl]


def test_partial_label_mismatch_degrades():
    b = _consistent_brains()
    b["composition_file"]["stoich_archetypes"][0] = "Renamed By A Retrain"
    _rebake(b)
    probs = ap.structural_problems(b)
    assert "DEGRADED" in _severities(probs, "composition_file")
    assert "INVALID" not in _severities(probs, "composition_file")


def test_disjoint_labels_invalidate():
    b = _consistent_brains()
    b["composition_repo"]["comp_archetypes"] = [f"file_cluster_{i}" for i in range(20)]
    _rebake(b)
    assert "INVALID" in _severities(ap.structural_problems(b), "composition_repo")


def test_invalid_propagates_up_the_tower():
    b = _consistent_brains()
    b["file"]["FEATURE_NAMES"] = [f for f in b["file"]["FEATURE_NAMES"] if f != "log_micro_0_pct"]
    probs = ap.structural_problems(b)
    assert "INVALID" in _severities(probs, "file")
    assert "INVALID" in _severities(probs, "composition_file")
    assert "INVALID" in _severities(probs, "composition_repo")
    assert ap.withheld_levels(b) == {"file", "composition_file", "composition_repo"}


def test_shipped_file_clusters_are_named():
    probs = ap.structural_problems(_consistent_brains())
    assert _severities(probs, "file") == []  # names carried by the v2.13.0 retrain (#4111)


def test_unnamed_clusters_are_a_note_not_a_downgrade():
    b = _consistent_brains()
    b["file"]["cluster_names"] = [f"file_cluster_{i}" for i in range(len(b["file"]["cluster_names"]))]
    assert _severities(ap.structural_problems(b), "file") == ["NOTE"]


# ------------------------------------------------------------------ states
@pytest.mark.parametrize(
    "agreement,state",
    [(None, "UNVALIDATED"), (1.0, "VALIDATED"), (0.98, "VALIDATED"), (0.97, "DRIFTING"), (0.90, "DEGRADED")],
)
def test_measured_state(agreement, state):
    assert ap.measured_state(agreement, ap.DEFAULT_THRESHOLDS) == state


def _record_for(brains, agreements):
    return {
        "thresholds": dict(ap.DEFAULT_THRESHOLDS),
        "trained": {"brain_fingerprints": {k: ap.brain_fingerprint(v) for k, v in brains.items()}},
        "levels": {
            **{k: {"agreement": a} for k, a in agreements.items()},
            "composition_repo": {"inherits": "composition_file"},
        },
    }


def test_status_grades_each_level_independently():
    b = _consistent_brains()
    st = ap.validation_status(b, _record_for(b, {"function": 0.99, "file": 0.97, "composition_file": 0.90}))
    states = {k: v["state"] for k, v in st["levels"].items()}
    assert states == {
        "function": "VALIDATED",
        "file": "DRIFTING",
        "composition_file": "DEGRADED",
        "composition_repo": "DEGRADED",  # inherits composition_file
    }
    assert ap.needs_retrain(st)


def test_all_clear_needs_no_retrain():
    b = _consistent_brains()
    st = ap.validation_status(b, _record_for(b, {"function": 0.99, "file": 0.99, "composition_file": 0.97}))
    assert not ap.needs_retrain(st)


def test_changed_brain_is_unvalidated():
    b = _consistent_brains()
    rec = _record_for(b, {"function": 0.99, "file": 0.99, "composition_file": 0.99})
    b["function"]["SCALER_MEDIANS"] = [m + 1 for m in b["function"]["SCALER_MEDIANS"]]
    assert ap.validation_status(b, rec)["levels"]["function"]["state"] == "UNVALIDATED"


def test_no_record_is_unvalidated():
    st = ap.validation_status(_consistent_brains(), {})
    assert {v["state"] for v in st["levels"].values()} == {"UNVALIDATED"}


def test_provenance_edits_do_not_change_fingerprint():
    b = _brains()["composition_file"]
    fp = ap.brain_fingerprint(b)
    b["provenance"] = {"note": "edited"}
    assert ap.brain_fingerprint(b) == fp


# ------------------------------------------------------------------ withholding
def _repo_files(n=60):
    return [
        {
            "coding_loc": 200,
            "telemetry": {
                "composition_file_archetype": "Compute Cores Files",
                "network_metrics": {"pagerank_score": 0.1},
            },
        }
        for _ in range(n)
    ]


def _invalid_repo_brains():
    """Consistent brains whose repo level reads no label the file brain emits (INVALID)."""
    b = _consistent_brains()
    width = len(b["composition_repo"]["comp_archetypes"])
    b["composition_repo"]["comp_archetypes"] = [f"Not A File Archetype {i}" for i in range(width)]
    return _rebake(b)


def test_invalid_repo_level_is_withheld(monkeypatch):
    b = _invalid_repo_brains()
    monkeypatch.setattr(analysis_lens, "REPO_ARCHETYPE_BRAIN", b["composition_repo"])
    monkeypatch.setattr(analysis_lens, "FILE_ARCHETYPE_BRAIN", b["composition_file"])
    assert ac.classify_repo(_repo_files()) == (ap.WITHHELD_LABEL, 0.0)


def test_shipped_repo_level_is_not_withheld():
    assert "composition_repo" not in ac.withheld_levels()


def test_valid_repo_level_classifies(monkeypatch):
    b = _consistent_brains()
    monkeypatch.setattr(analysis_lens, "REPO_ARCHETYPE_BRAIN", b["composition_repo"])
    monkeypatch.setattr(analysis_lens, "FILE_ARCHETYPE_BRAIN", b["composition_file"])
    name, _ = ac.classify_repo(_repo_files())
    assert name not in (None, ap.WITHHELD_LABEL)


_MAINFRAME_RULE = {
    "label": "Mainframe / COBOL & Config",
    "languages": ["cobol", "jcl", "pli", "abap", "hlasm", "rexx", "easytrieve"],
    "min_code_loc_share": 0.5,
}


def _mixed_repo(cobol_files, other_files):
    files = _repo_files(cobol_files + other_files)
    for i, f in enumerate(files):
        f["lang_id"] = "cobol" if i < cobol_files else "python"
    return files


def test_language_override_names_a_mostly_mainframe_repo(monkeypatch):
    """Owner 2026-12-13: Mainframe is a per-repo language rule carried in the brain, not a cluster name."""
    b = _consistent_brains()
    repo = copy.deepcopy(b["composition_repo"])
    repo["language_overrides"] = [_MAINFRAME_RULE]
    monkeypatch.setattr(analysis_lens, "REPO_ARCHETYPE_BRAIN", repo)
    monkeypatch.setattr(analysis_lens, "FILE_ARCHETYPE_BRAIN", b["composition_file"])
    assert ac.classify_repo(_mixed_repo(40, 20)) == ("Mainframe / COBOL & Config", 0.0)
    below, _ = ac.classify_repo(_mixed_repo(20, 40))  # one third COBOL: the nearest centroid decides
    assert below not in (None, ap.WITHHELD_LABEL, "Mainframe / COBOL & Config")
    assert below in repo["centroids"]


def test_a_brain_without_overrides_classifies_by_centroid(monkeypatch):
    b = _consistent_brains()
    b["composition_repo"].pop("language_overrides", None)
    monkeypatch.setattr(analysis_lens, "REPO_ARCHETYPE_BRAIN", b["composition_repo"])
    monkeypatch.setattr(analysis_lens, "FILE_ARCHETYPE_BRAIN", b["composition_file"])
    name, _ = ac.classify_repo(_mixed_repo(60, 0))
    assert name in b["composition_repo"]["centroids"]


def test_withholding_ignores_the_drift_record(monkeypatch):
    """Scan output must not depend on when automation last refreshed the record."""
    before = ac.withheld_levels()
    monkeypatch.setattr(analysis_lens, "ARCHETYPE_VALIDATION", {})
    assert ac.withheld_levels() == before


# ------------------------------------------------------------------ drift harness
def _f(file, comp, funcs, z=0.0):
    return {"file": file, "composition": comp, "composition_z": z, "functions": funcs}


def test_measure_counts_relabels_not_count_changes():
    base = {
        "repo": "R",
        "files": {
            "a": _f("f1", "C1", {"X": 4}),
            "b": _f("f1", "C1", {"X": 2, "Y": 2}),
            "gone": _f("f1", "C1", {"X": 1}),
        },
    }
    cur = {
        "repo": "R2",
        "files": {
            "a": _f("f1", "C1", {"X": 6}),  # +2 extracted functions: not a relabel
            "b": _f("f2", "C2", {"X": 1, "Y": 3}),  # one function relabelled X -> Y
            "new": _f("f9", "C9", {"Z": 5}),
        },
    }
    r = archetype_drift.measure(base, cur, ap.DEFAULT_THRESHOLDS)
    assert r["coverage"] == pytest.approx(2 / 3, abs=1e-4)
    assert r["levels"]["function"]["agreement"] == pytest.approx(1 - 1 / 8, abs=1e-4)
    assert r["levels"]["file"]["agreement"] == 0.5
    assert r["levels"]["composition_file"]["agreement"] == 0.5
    assert r["levels"]["composition_repo"]["crucible_label"] == {"trained": "R", "current": "R2"}


def test_extract_skips_non_code_files():
    audit = {
        archetype_drift.PARSED: {
            "g": {
                "Files": {
                    "doc.md": {"3. Architectural Profile": {"Coding LOC": 0}},
                    "x.c": {
                        "3. Architectural Profile": {
                            "Coding LOC": 10,
                            "Repository Archetype": "f",
                            "Composition Archetype": "c",
                            "Function Archetype Mix": {"X": 1},
                        }
                    },
                }
            }
        },
        archetype_drift.GLOBAL: {archetype_drift.REPO_KEY: "R"},
    }
    out = archetype_drift.extract(audit)
    assert list(out["files"]) == ["x.c"] and out["repo"] == "R"


def test_record_only_moves_on_real_change():
    b = ac.loaded_brains()
    old = _record_for(b, {"function": 0.990, "file": 0.990, "composition_file": 0.990})
    old["measured"] = {"engine_commit": "x"}
    tiny = json.loads(json.dumps(old))
    tiny["levels"]["function"]["agreement"] = 0.989
    assert not archetype_drift.record_moved(old, tiny)
    big = json.loads(json.dumps(old))
    big["levels"]["function"]["agreement"] = 0.960
    assert archetype_drift.record_moved(old, big)


def test_reports_render():
    st = ap.validation_status(_invalid_repo_brains(), analysis_lens.ARCHETYPE_VALIDATION)
    md = archetype_drift.render_status(st)
    assert "composition_repo" in md and "INVALID" in md
    assert "Clearing it" in archetype_drift.render_issue(st)
    assert len(ap.summary_lines(st)) == len(ap.LEVELS)


# ------------------------------------------------------------------ #8012: only the bot's own retrain issue
TITLE = "Retrain archetype brains: labels have drifted from their trained state"
WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "archetype-validation.yml"


def _issue(number, login="app/github-actions", title=TITLE, body="report"):
    return {"number": number, "title": title, "body": body, "author": {"login": login}}


MARKED = f"{archetype_drift.RETRAIN_MARKER}\nreport"


@pytest.mark.parametrize(
    ("issues", "expected"),
    [
        ([_issue(4111)], 4111),
        ([_issue(4111, login="github-actions[bot]")], 4111),
        ([_issue(7, title="Renamed by a person", body=MARKED)], 7),
        # The #8012 shape: a person's newer issue that merely carries the label.
        ([_issue(8012, login="squid-protocol", title="signal columns are zero"), _issue(4111)], 4111),
        ([_issue(8012, login="squid-protocol", title="signal columns are zero")], None),
        ([_issue(1, login="squid-protocol")], None),
        ([_issue(1, login="squid-protocol", body=MARKED)], None),
        ([_issue(1, login="app/dependabot", body=MARKED)], None),
        ([_issue(1, title="Another bot report")], None),
        ([_issue(1, title=TITLE + " (copy)")], None),
        ([], None),
        ([_issue(9000), _issue(4111)], 4111),
        ([{"number": 1, "title": TITLE, "body": None, "author": None}], None),
        ([{"number": 1, "title": TITLE}], None),
        ([_issue(2, title="x", body=None)], None),
    ],
)
def test_only_the_workflows_own_retrain_issue_is_picked(issues, expected):
    assert archetype_drift.pick_retrain_issue(issues, TITLE) == expected


def test_rendered_body_is_recognised_after_a_retitle():
    body = archetype_drift.render_issue(ac.validation_status())
    assert archetype_drift.pick_retrain_issue([_issue(5, title="x", body=body)], TITLE) == 5


def test_find_issue_command(tmp_path, capsys):
    path = tmp_path / "issues.json"
    argv = ["find-issue", "--issues", str(path), "--title", TITLE]
    path.write_text(json.dumps([_issue(8012, login="squid-protocol"), _issue(4111)]), encoding="utf-8")
    assert archetype_drift.main(argv) == 0
    assert capsys.readouterr().out == "4111\n"
    path.write_text("[]", encoding="utf-8")
    assert archetype_drift.main(argv) == 0
    assert capsys.readouterr().out == "\n"
    # A failed listing must fail the step, not read as "no issue" and open a duplicate.
    path.write_text("", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        archetype_drift.main(argv)


def test_set_issue_replaces_a_wrongly_recorded_number(tmp_path, monkeypatch):
    path = tmp_path / "record.json"
    path.write_text(json.dumps({"retrain_issue": 8012, "schema": 1}), encoding="utf-8")
    monkeypatch.setattr(archetype_drift, "RECORD_PATH", path)
    assert archetype_drift.main(["set-issue", "4111"]) == 0
    assert json.loads(path.read_text(encoding="utf-8")) == {"retrain_issue": 4111, "schema": 1}


def test_workflow_selects_its_retrain_issue_through_find_issue():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert f'RETRAIN_TITLE: "{TITLE}"' in text
    assert 'archetype_drift.py find-issue --issues ../issues.json --title "$RETRAIN_TITLE"' in text
    assert "--json number,title,body,author > ../issues.json" in text
    assert ".[0]" not in text


def test_brain_declared_noncode_labels_are_not_repo_inputs():
    """A file brain may name extra non-code labels (qualified k-means twins such as
    'Linear Declarative / Non-Code'); repo roll-ups must skip them, and a repo brain
    that still reads one is flagged (#4111)."""
    b = _consistent_brains()
    extra = b["composition_repo"]["comp_archetypes"][0]
    b["composition_file"]["noncode_archetypes"] = [extra]
    assert extra in ap.noncode_file_archetypes(b["composition_file"])
    assert "Data / Markup / Trivial" in ap.noncode_file_archetypes(b["composition_file"])
    probs = ap.structural_problems(_rebake(b))
    assert "DEGRADED" in _severities(probs, "composition_repo")
    other = next(c for c in b["composition_repo"]["comp_archetypes"] if c != extra)
    b["composition_repo"]["comp_archetypes"] = [
        other if c == extra else c for c in b["composition_repo"]["comp_archetypes"]
    ]
    probs = ap.structural_problems(_rebake(b))
    assert not [s for s in _severities(probs, "composition_repo") if s in ("INVALID", "DEGRADED")]
