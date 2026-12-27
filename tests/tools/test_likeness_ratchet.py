"""#10917: the Java-likeness ratchet. Synthetic metrics only: the translator is not run here."""

import copy
import json
import sys
from fractions import Fraction
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import likeness_ratchet as lr  # noqa: E402


def case(group="carddemo", loc=1000, calls=50, dispatch=10, names=20, bytes_f=30, typed_f=70, methods=40, big=4):
    return lr.case_entry(
        group,
        loc,
        {
            "runtime_calls": calls,
            "dispatch_markers": dispatch,
            "cobol_style_names": names,
            "byte_fields": bytes_f,
            "typed_fields": typed_f,
            "methods": methods,
            "methods_over_60_lines": big,
        },
    )


def prog(typed=80, demoted=10, static=10, screen_map=0, unused=0):
    return {"typed": typed, "demoted": demoted, "static": static, "screen_map": screen_map, "typed_unused": unused}


def metrics():
    return {
        "schema": 1,
        "commit": "abc",
        "cases": {"a": case(), "b": case(group="genapp", calls=10)},
        "programs": {"carddemo:A.cbl:": prog(), "genapp:B.cbl:": prog(typed=50, demoted=0, static=50)},
        "skipped": [],
        "failed": [],
    }


def baseline():
    return {**copy.deepcopy(metrics()), "reasons": []}


def test_identical_run_passes_with_no_warnings():
    res = lr.check(baseline(), metrics())
    assert res["regressions"] == [] and res["warnings"] == []


def test_goal_measure_counts_screen_map_items_out_of_the_denominator():
    m = metrics()
    m["programs"]["carddemo:A.cbl:"] = prog(typed=80, demoted=10, static=30, screen_map=20)
    v = lr.scope_values(list(m["cases"].values()), list(m["programs"].values()))
    assert v["typed_share"] == Fraction(130, 200)


def test_typed_share_falling_is_a_blocking_regression_and_names_the_scope():
    cur = metrics()
    cur["programs"]["carddemo:A.cbl:"] = prog(typed=70, demoted=20)
    res = lr.check(baseline(), cur)
    text = "\n".join(res["regressions"])
    assert "all typed_share" in text and "group:carddemo typed_share" in text
    assert "program carddemo:A.cbl:: typed items 80 -> 70" in text


def test_each_residue_metric_blocks_when_it_rises():
    for key, bump in (
        ("runtime_calls", "runtime_calls_per_100_loc"),
        ("dispatch_markers", "dispatch_markers_per_100_loc"),
        ("cobol_style_names", "cobol_style_names_per_100_loc"),
        ("byte_fields", "byte_field_share"),
        ("methods_over_60_lines", "methods_over_60_share"),
    ):
        cur = metrics()
        cur["cases"]["a"][key] += 5
        res = lr.check(baseline(), cur)
        assert any(f"all {bump}" in r for r in res["regressions"]), key


def test_an_improvement_passes():
    cur = metrics()
    cur["cases"]["a"]["runtime_calls"] = 1
    cur["programs"]["carddemo:A.cbl:"] = prog(typed=90, demoted=0)
    assert lr.check(baseline(), cur)["regressions"] == []


def test_exact_comparison_one_item_is_enough():
    cur = metrics()
    cur["cases"]["a"]["runtime_calls"] += 1  # 50 -> 51 in 1000 lines: 0.1 per 100
    assert lr.check(baseline(), cur)["regressions"]


def test_a_new_case_never_trips_the_gate_and_is_reported():
    cur = metrics()
    cur["cases"]["new"] = case(calls=9999, dispatch=999)
    cur["programs"]["carddemo:N.cbl:"] = prog(typed=0, demoted=100, static=0)
    res = lr.check(baseline(), cur)
    assert res["regressions"] == [] and res["info"]["new_cases"] == ["new"]


def test_a_subset_run_is_compared_on_its_own_cases_only():
    cur = metrics()
    del cur["cases"]["b"]
    del cur["programs"]["genapp:B.cbl:"]
    res = lr.check(baseline(), cur)
    assert res["regressions"] == [] and res["info"]["compared_cases"] == 1
    cur["cases"]["a"]["runtime_calls"] += 40
    assert lr.check(baseline(), cur)["regressions"], "a regression in the subset still fails"


def test_a_recorded_reason_excuses_down_to_its_value_and_no_further():
    cur = metrics()
    cur["cases"]["a"]["runtime_calls"] += 5
    base = lr.allow(baseline(), cur, "all", "runtime_calls_per_100_loc", 123, "a new guard call per paragraph")
    assert lr.check(base, cur)["regressions"] == []
    worse = copy.deepcopy(cur)
    worse["cases"]["a"]["runtime_calls"] += 1
    assert lr.check(base, worse)["regressions"], "the reason accepts one value, not any worse one"


def test_an_allowance_needs_an_issue_and_a_reason():
    with pytest.raises(SystemExit):
        lr.allow(baseline(), metrics(), "all", "runtime_calls_per_100_loc", 0, "x")
    with pytest.raises(SystemExit):
        lr.allow(baseline(), metrics(), "all", "runtime_calls_per_100_loc", 5, "  ")
    with pytest.raises(SystemExit):
        lr.allow(baseline(), metrics(), "all", "no_such_metric", 5, "x")


def test_program_typed_count_can_be_excused_by_a_reason():
    cur = metrics()
    cur["programs"]["carddemo:A.cbl:"] = prog(typed=70, demoted=20)
    base = lr.allow(baseline(), cur, "program:carddemo:A.cbl:", "typed", 9, "a REDEFINES view is now byte-backed")
    assert not any(r.startswith("program ") for r in lr.check(base, cur)["regressions"])


def test_update_is_one_way():
    base = baseline()
    cur = metrics()
    cur["cases"]["a"]["runtime_calls"] = 5  # better
    cur["cases"]["b"]["runtime_calls"] = 500  # worse
    cur["programs"]["carddemo:A.cbl:"] = prog(typed=90, demoted=0)
    cur["programs"]["genapp:B.cbl:"] = prog(typed=10, demoted=40, static=50)  # fewer typed
    out = lr.update(base, cur)
    assert out["cases"]["a"]["runtime_calls"] == 5
    assert out["cases"]["b"]["runtime_calls"] == 10, "a worse case keeps its baseline entry"
    assert out["programs"]["carddemo:A.cbl:"]["typed"] == 90
    assert out["programs"]["genapp:B.cbl:"]["typed"] == 50


def test_update_adds_new_cases_drops_removed_ones_and_seeds_from_nothing():
    cur = metrics()
    cur["cases"]["new"] = case()
    del cur["cases"]["b"]
    out = lr.update(baseline(), cur)
    assert set(out["cases"]) == {"a", "new"}
    seeded = lr.update(None, metrics())
    assert set(seeded["cases"]) == {"a", "b"} and seeded["reasons"] == []


def test_update_drops_a_reason_once_the_number_recovers():
    cur = metrics()
    cur["cases"]["a"]["runtime_calls"] += 5
    base = lr.allow(baseline(), cur, "all", "runtime_calls_per_100_loc", 123, "why")
    assert lr.update(base, cur)["reasons"], "still at the accepted value: the reason stays"
    fixed = metrics()
    fixed["cases"]["a"]["runtime_calls"] = 1
    after = lr.update(base, fixed)
    assert after["reasons"] == [] and after["cases"]["a"]["runtime_calls"] == 1


def test_case_level_worsening_only_warns_when_the_scope_total_does_not_move():
    cur = metrics()
    cur["cases"]["a"]["runtime_calls"] = 40  # better: 50 -> 40
    cur["cases"]["a"]["dispatch_markers"] = 9
    cur["cases"]["b"]["runtime_calls"] = 20  # worse: 10 -> 20, in its own group
    res = lr.check(baseline(), cur)
    assert any(w.startswith("case b runtime_calls_per_100_loc") for w in res["warnings"])
    assert not any(w.startswith("case a") for w in res["warnings"])
    assert not any(r.startswith("all ") for r in res["regressions"]), "the total went down: only group:genapp blocks"
    assert any(r.startswith("group:genapp runtime_calls") for r in res["regressions"])


def test_shards_partition_the_cases_exactly():
    names = [f"c{i}" for i in range(11)]
    parts = [lr.shard_cases(names, i, 4) for i in range(4)]
    assert sorted(sum(parts, [])) == sorted(names)
    assert max(map(len, parts)) - min(map(len, parts)) <= 1


def test_merge_joins_shards_and_unions_skips():
    a, b = metrics(), metrics()
    a["cases"] = {"a": a["cases"]["a"]}
    b["cases"] = {"b": b["cases"]["b"]}
    b["skipped"] = ["x"]
    m = lr.merge([a, b])
    assert set(m["cases"]) == {"a", "b"} and m["skipped"] == ["x"] and len(m["programs"]) == 2


def test_cli_check_exit_codes(tmp_path: Path):
    mfile, bfile = tmp_path / "m.json", tmp_path / "base.json"
    mfile.write_text(json.dumps(metrics()))
    bfile.write_text(json.dumps(baseline()))
    assert lr.main(["check", str(mfile), "--baseline", str(bfile)]) == 0
    # no baseline yet: a pass unless one is required
    assert lr.main(["check", str(mfile), "--baseline", str(tmp_path / "none.json")]) == 0
    assert lr.main(["check", str(mfile), "--baseline", str(tmp_path / "none.json"), "--require-baseline"]) == 1
    bad = metrics()
    bad["cases"]["a"]["runtime_calls"] += 9
    mfile.write_text(json.dumps(bad))
    summary = tmp_path / "s.md"
    assert lr.main(["check", str(mfile), "--baseline", str(bfile), "--summary", str(summary)]) == 1
    assert "REGRESSION" in summary.read_text()


def test_a_skipped_or_failed_case_is_never_a_pass(tmp_path: Path):
    m = metrics()
    m["skipped"] = ["zecs-zecs001"]
    mfile, bfile = tmp_path / "m.json", tmp_path / "base.json"
    mfile.write_text(json.dumps(m))
    bfile.write_text(json.dumps(baseline()))
    assert lr.main(["check", str(mfile), "--baseline", str(bfile)]) == 2
    assert lr.main(["update", str(mfile), "--baseline", str(bfile)]) == 2
    m["skipped"], m["failed"] = [], ["x: boom"]
    mfile.write_text(json.dumps(m))
    assert lr.main(["check", str(mfile), "--baseline", str(bfile)]) == 2


def test_cli_update_then_check_roundtrip(tmp_path: Path):
    mfile, bfile = tmp_path / "m.json", tmp_path / "base.json"
    mfile.write_text(json.dumps(metrics()))
    assert lr.main(["update", str(mfile), "--baseline", str(bfile)]) == 0
    assert lr.main(["check", str(mfile), "--baseline", str(bfile), "--require-baseline"]) == 0


def test_screen_map_cause_matches_the_typed_report():
    import det_typed_report

    assert lr.SCREEN_MAP_CAUSE == det_typed_report.SCREEN_MAP_CAUSE


def test_program_entry_reads_a_typed_report_record():
    rec = {
        "typed": 5,
        "demoted": {"A": ["MOVE"], "B": ["IF"]},
        "static": {lr.SCREEN_MAP_CAUSE: 3, "x": 4},
        "typed_unused": 1,
    }
    assert lr.program_entry(rec) == {"typed": 5, "demoted": 2, "static": 7, "screen_map": 3, "typed_unused": 1}


def test_measure_reads_a_work_directory(tmp_path: Path):
    work = tmp_path / "w"
    port = work / "c1" / "port" / "service"
    port.mkdir(parents=True)
    (port / "A.java").write_text(
        "package x;\nclass A {\n  private Field wsA;\n  private long wsB;\n  void m() {\n    Cobol.move(1);\n  }\n}\n"
    )
    (work / "summary.json").write_text(json.dumps([{"case": "c1"}, {"case": "c2", "skipped": "no corpus"}]))
    rep = tmp_path / "t.json"
    rep.write_text(
        json.dumps(
            {
                "commit": "z",
                "cases_skipped": ["c2"],
                "programs": {"k:A.cbl:": {"typed": 1, "demoted": {}, "static": {}}},
            }
        )
    )
    m = lr.measure(work, rep, groups={"c1": "g"})
    assert list(m["cases"]) == ["c1"] and m["cases"]["c1"]["group"] == "g"
    assert m["cases"]["c1"]["byte_fields"] == 1 and m["cases"]["c1"]["typed_fields"] == 1
    assert m["skipped"] == ["c2"] and m["programs"]["k:A.cbl:"]["typed"] == 1
    assert lr.incomplete(m) == ["skipped (corpus missing?): c2"]
