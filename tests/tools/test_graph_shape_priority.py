# ruff: noqa: S101
"""The graph-shape priority ranking: language weight x share of the language's uses a slice unlocks."""

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import graph_shape_coverage as gsc
import graph_shape_priority as gsp

CFG = {
    "uses": {"per_repo_cap": 200, "partial_factor": 0.5},
    "graphs": {"calls": 0.5, "imports": 0.5},
    "probe": {"heads": 2, "smoothing": 10},
    "language_weight": {"unlisted": 0.0001, "floor": {"cobol": 0.2}},
}


def _row(key, count, repos, status, ids=()):
    return {"key": key, "count": count, "repos": repos, "family": "f", "status": status, "ids": list(ids)}


def _lang(call_rows, import_rows=()):
    out = {"files": 1, "repos": 1}
    for graph, rows in (("calls", call_rows), ("imports", import_rows)):
        out[graph] = {"rows": rows, "uses": {}, "shapes": {}, "total": 0, "unseen": []}
    return out


@pytest.fixture
def catalog(monkeypatch):
    cases = {
        "big": [
            {"id": "CALL-B-001", "shape": "call:a", "status": "gap", "issue": 7},
            {"id": "CALL-B-002", "shape": "call:b", "status": "gap", "issue": 7},
            {"id": "CALL-B-003", "shape": "call:c", "status": "gap", "issue": 8},
            {"id": "CALL-B-004", "shape": "call:d", "status": "supported"},
        ],
        "small": [{"id": "CALL-S-001", "shape": "call:a", "status": "gap", "issue": 7}],
    }
    monkeypatch.setattr(gsp.graph_shapes, "load_catalog", lambda lang: cases.get(lang, []))


@pytest.mark.usefixtures("catalog")
def test_the_popular_language_outranks_a_small_one_with_the_same_gap():
    rows = [_row("call:a", 100, 10, "gap", ["CALL-B-001"]), _row("call:d", 100, 10, "supported")]
    data = {"languages": {"big": _lang(rows), "small": _lang([_row("call:a", 100, 10, "gap", ["CALL-S-001"])])}}
    s = gsp.slices(data, CFG, {"big": 0.9, "small": 0.1})
    assert [x["lang"] for x in s if x["kind"] == "fix"] == ["big", "small"]
    assert s[0]["share"] == pytest.approx(0.5)  # half of big's calls
    assert s[1]["share"] == pytest.approx(1.0)  # all of small's calls: its gap is total
    assert s[0]["score"] == pytest.approx(100 * 0.9 * 0.5 * 0.5)


@pytest.mark.usefixtures("catalog")
def test_a_total_gap_in_a_tiny_language_still_loses_to_a_partial_one_in_a_big_one():
    big = [_row("call:a", 100, 10, "gap", ["CALL-B-001"]), _row("call:d", 900, 10, "supported")]
    small = [_row("call:a", 100, 10, "gap", ["CALL-S-001"])]
    data = {"languages": {"big": _lang(big), "small": _lang(small)}}
    s = gsp.slices(data, CFG, {"big": 0.99, "small": 0.01})
    assert s[0]["lang"] == "big"  # 0.99 x 0.1 beats 0.01 x 1.0


@pytest.mark.usefixtures("catalog")
def test_one_repository_counts_for_at_most_the_cap():
    rows = [_row("call:a", 1_000_000, 1, "gap", ["CALL-B-001"]), _row("call:d", 200, 1, "supported")]
    data = {"languages": {"big": _lang(rows)}}
    (s,) = [x for x in gsp.slices(data, CFG, {"big": 1.0}) if x["kind"] == "fix"]
    assert s["share"] == pytest.approx(0.5)  # 200 of 400 effective uses, not 1,000,000 of 1,000,200


@pytest.mark.usefixtures("catalog")
def test_a_shape_with_two_mechanisms_is_split_and_a_slice_is_per_issue(monkeypatch):
    cases_two = [
        {"id": "CALL-B-001", "shape": "call:a", "status": "gap", "issue": 7},
        {"id": "CALL-B-009", "shape": "call:a", "status": "gap", "issue": 8},
    ]
    monkeypatch.setattr(gsp.graph_shapes, "load_catalog", lambda _lang: cases_two)
    rows = [_row("call:a", 100, 10, "gap", ["CALL-B-001", "CALL-B-009"])]
    s = [x for x in gsp.slices({"languages": {"big": _lang(rows)}}, CFG, {"big": 1.0}) if x["kind"] == "fix"]
    assert sorted(x["issue"] for x in s) == [7, 8]
    assert all(x["share"] == pytest.approx(0.5) for x in s)
    assert {x["issue"]: x["ids"] for x in s} == {7: ["CALL-B-001"], 8: ["CALL-B-009"]}


@pytest.mark.usefixtures("catalog")
def test_a_partial_shape_counts_half_and_an_untested_head_is_one_discounted_probe():
    rows = [
        _row("call:a", 100, 10, "partial", ["CALL-B-001"]),
        _row("call:d", 100, 10, "supported"),
        _row("call:u1", 60, 10, "untested"),
        _row("call:u2", 40, 10, "untested"),
        _row("call:u3", 20, 10, "untested"),
    ]
    s = gsp.slices({"languages": {"big": _lang(rows)}}, CFG, {"big": 1.0})
    fix = next(x for x in s if x["kind"] == "fix")
    probe = next(x for x in s if x["kind"] == "probe")
    assert fix["share"] == pytest.approx(50 / 320)
    assert [k for k, _, _ in probe["shapes"]] == ["call:u1", "call:u2"]  # heads = 2, most written first
    assert probe["share"] == pytest.approx(100 / 320)
    assert 0 < probe["prior"] < 1 and probe["score"] == pytest.approx(100 * 0.5 * probe["share"] * probe["prior"])


def test_language_weights_follow_the_corpus_and_the_policy_floor(tmp_path):
    brain = tmp_path / "brain.json"
    brain.write_text(json.dumps({"provenance": {"language_mix": {"c": 90, "erlang": 10}}}), encoding="utf-8")
    w = gsp.language_weights(["c", "erlang", "cobol", "klingon"], CFG, brain)
    assert sum(w.values()) == pytest.approx(1.0)
    assert w["c"] > w["erlang"] > 0
    assert w["cobol"] > w["erlang"]  # the COBOL floor (0.2) beats erlang's 10%
    assert w["klingon"] == min(w.values())


@pytest.mark.usefixtures("catalog")
def test_the_issue_body_keeps_ticks_and_the_order():
    rows = [_row("call:a", 100, 10, "gap", ["CALL-B-001"]), _row("call:c", 50, 10, "gap", ["CALL-B-003"])]
    r = {"slices": gsp.slices({"languages": {"big": _lang(rows)}}, CFG, {"big": 1.0})}
    first = gsp.issue_body(r, top=5)
    lines = [ln for ln in first.splitlines() if ln.startswith("- [ ] **big calls**")]
    assert len(lines) == 2 and "<!--gp:7/big/calls@" in lines[0]  # the bigger slice first
    kept = gsp.issue_body(r, top=5, keep=first.replace("- [ ] **big calls**", "- [x] **big calls**", 1))
    ticked = [ln for ln in kept.splitlines() if ln.startswith("- [x] **big calls**")]
    assert len(ticked) == 1 and "<!--gp:7/big/calls@" in ticked[0]


def _probe_body(keys, keep="", count=100):
    rows = [_row(k, count, 10, "untested") for k in keys] + [_row("call:d", 50, 10, "supported")]
    r = {"slices": gsp.slices({"languages": {"big": _lang(rows)}}, CFG, {"big": 1.0})}
    return gsp.issue_body(r, top=5, keep=keep)


def _ticked(body):
    return [ln for ln in body.splitlines() if ln.startswith("- [x] ")]


@pytest.mark.usefixtures("catalog")
@pytest.mark.parametrize("old_marker", [False, True], ids=["digest", "no-digest"])
def test_a_tick_does_not_carry_to_new_work_under_the_same_slice_id(old_marker):
    done = _probe_body(["call:x", "call:y"]).replace("- [ ] ", "- [x] ")
    done = done.replace("-->", "--> (#123)")  # workers note the PR after the marker
    if old_marker:
        done = re.sub(r"@[0-9a-f]{8}-->", "-->", done)
    assert len(_ticked(_probe_body(["call:x", "call:y"], keep=done))) == 1
    assert not _ticked(_probe_body(["call:p", "call:q"], keep=done))


@pytest.mark.usefixtures("catalog")
def test_a_tick_survives_a_change_of_counts_only():
    done = _probe_body(["call:x", "call:y"]).replace("- [ ] ", "- [x] ")
    assert len(_ticked(_probe_body(["call:x", "call:y"], keep=done, count=900))) == 1


def test_the_real_ranking_is_sorted_and_puts_c_ahead_of_erlang():
    r = gsp.ranked()
    scores = [s["score"] for s in r["slices"]]
    assert scores == sorted(scores, reverse=True) and scores
    assert r["weights"]["c"] > 10 * r["weights"]["erlang"]
    # C ahead of Erlang is a claim about the real weights and knobs, so put the same gap in both. Their best real
    # slices cannot say it: once C's gaps are closed (#12826) only a small probe is left, under Erlang's.
    gap = _lang([_row("call:no-such-shape", 100, 10, "gap")])
    same = gsp.slices({"languages": {"c": gap, "erlang": gap}}, r["cfg"], r["weights"])
    assert [s["lang"] for s in same] == ["c", "erlang"]
    assert len({s["id"] for s in r["slices"]}) == len(r["slices"])
    assert "priority.md" in gsc.page_names() and gsc.build()["priority.md"].startswith("# What to fix next")
