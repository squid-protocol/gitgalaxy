"""port_invariance.py: the scanner reads a COBOL program and its proven det port alike where it should."""

from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import port_invariance as pi  # noqa: E402

# Every consumer of `measured` pays for the scan when it is the first of them in a CI split part (#5269), so each one is
# marked (#12575). The time is the scan itself: a warm second pass in one process costs nearly as much as the first.


@pytest.fixture(scope="module")
def measured():
    return pi.measure(pi.fixture_pairs())


def test_spearman_handles_ties_and_both_directions():
    assert pi.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert pi.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert pi.spearman([1, 1, 2, 3], [5, 5, 6, 7]) == pytest.approx(1.0)  # ties share their average rank
    assert pi.spearman([1, 1, 1], [1, 2, 3]) is None


def test_fixture_is_the_contracted_pairs_with_their_sources():
    manifest = json.loads((pi.FIXTURE_DIR / "pairs.json").read_text(encoding="utf-8"))
    assert {p["program"] for p in manifest} == set(pi.FIXTURE)
    assert {p["estate"] for p in manifest} == {"aws-mainframe-modernization-carddemo",
                                              "cics-banking-sample-application-cbsa", "cics-genapp"}  # fmt: skip
    for p in manifest:
        java = (pi.FIXTURE_DIR / p["java"]).read_text(encoding="utf-8")
        assert java.startswith(f"// gitgalaxy-det-port: COBOL {p['program']} "), p["java"]  # emitted by the det port
        assert (pi.FIXTURE_DIR / p["estate"] / "LICENSE").is_file()
        assert (pi.FIXTURE_DIR / p["estate"] / "SOURCE.md").is_file()


@pytest.mark.slow(reason="#12575: the module fixture runs the engine over every committed pair")
def test_contract_holds_on_the_committed_pairs(measured):
    report, problems = pi.evaluate(measured, "fixture")
    assert problems == []
    assert len(measured) == len(pi.FIXTURE)
    for col, r in report.items():
        assert r["rho"] >= pi.CONTRACT[col][2], col


@pytest.mark.slow(reason="#12575: the module fixture runs the engine over every committed pair")
def test_a_reading_that_depends_on_the_language_is_caught(measured):
    # a scanner change that stops seeing the port's I/O breaks both the rank and the presence check
    broken = copy.deepcopy(measured)
    for m in broken:
        m["java_r"]["arch_io"] = 0
    _, problems = pi.evaluate(broken, "fixture")
    assert any(p.startswith("arch_io: rho None") for p in problems)
    assert any("file I/O in one form only" in p for p in problems)
    # one that reads Java branches in the reverse order of COBOL's
    broken = copy.deepcopy(measured)
    order = sorted(broken, key=lambda m: m["cobol_r"]["struct_branch"])
    for m, rank in zip(order, range(len(order), 0, -1), strict=False):  # reason: length may differ
        m["java_r"]["struct_branch"] = rank
    _, problems = pi.evaluate(broken, "fixture")
    assert any(p.startswith("struct_branch: rho -0.9") for p in problems)  # (COBOL ties keep it off -1)
    # and a port that lost paragraphs
    broken = copy.deepcopy(measured)
    broken[0]["java_r"]["function_count"] = broken[0]["cobol_r"]["function_count"] - 1
    _, problems = pi.evaluate(broken, "fixture")
    assert any("methods <" in p for p in problems)


@pytest.mark.slow(reason="#12575: the module fixture runs the engine over every committed pair")
def test_drift_check_is_green_on_every_committed_pair_and_catches_io_and_globals_drift(measured):
    assert pi.drift_problems(measured) == []
    carddemo = [m for m in measured if m["estate"].startswith("aws-")]
    assert len(carddemo) == 7
    # a port that reads far more I/O than its COBOL, one that dropped most of it, and one that sprays statics
    for field, value, text in (("arch_io", 90, "arch_io drift, port has 90"),
                               ("arch_io", 0, "arch_io drift, port kept 0"),
                               ("arch_globals", 5000, "arch_globals drift")):  # fmt: skip
        broken = copy.deepcopy([m for m in measured if m["cobol_r"]["arch_io"] >= pi.IO_FLOOR_MIN])
        broken[0]["java_r"][field] = value
        assert any(text in p for p in pi.drift_problems(broken)), field
        assert any(text in p for p in pi.evaluate(broken, "fixture")[1]), field
    # struct_args / struct_branch lowering shifts are expected: never a problem on their own
    shifted = copy.deepcopy(measured)
    for m in shifted:
        m["java_r"]["struct_branch"] += 7
        m["java_r"]["code_loc"] += 0
    assert pi.drift_problems(shifted) == []


@pytest.mark.skipif(not os.environ.get("PORT_INVARIANCE_WORK"),
                    reason="set PORT_INVARIANCE_WORK to a det sweep's work dir (and GITGALAXY_MAINFRAME_CORPORA)")  # fmt: skip
def test_contract_holds_on_every_swept_port():
    import mainframe_corpus

    pairs = pi.sweep_pairs(Path(os.environ["PORT_INVARIANCE_WORK"]), mainframe_corpus.cache_root())
    assert len(pairs) >= 45
    _, problems = pi.evaluate(pi.measure(pairs), "full")
    assert problems == [], problems
