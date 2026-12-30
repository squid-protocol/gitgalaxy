"""#6967: CSUTLDTC's EVALUATE over the CEEDAYS feedback token: which arms are stated infeasible, which stay open.

carddemo-dateutil runs valid, 2508, 2513, 2517, 2518 and 2520, and takes 2509 and 2521 as INJECTED feedback (#12394:
the case's le_faults; era pictures are not modelled). Two arms stay stated infeasible. None stays open; OPEN_ON_PURPOSE
is pinned empty, so a new open arm fails instead of reading as covered:
  - WHEN FC-INSUFFICIENT-DATA (2507): the date is the 10-byte LS-DATE and no picture in the 10-byte LS-DATE-FORMAT spans more.
  - WHEN OTHER: a token no listed message matches. Stated infeasible, family R (owner brief 2026-10-31, #6072): IBM's
    CEEDAYS page documents exactly the nine conditions the program names, and the model returns only listed ones.
A numeric month outside 1-12 is 2508, not 2517 (owner ruling 2026-10-29, register L1, ASSUMED): month 13 and 00 run that arm.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASE = ROOT / "tests/equivalence"
OPEN_ON_PURPOSE: set[tuple[int, str]] = set()
STATED = {(128, "WHEN@131"), (128, "OTHER")}


def _uncovered() -> set[tuple[int, str]]:
    cov = json.loads((CASE / "carddemo-dateutil/evidence.json").read_text(encoding="utf-8"))["coverage"]
    return {(b["line"], b["outcome"]) for b in cov["uncovered_branches"]}


def _stated() -> list[dict]:
    path = CASE / "infeasible_outcomes/carddemo-dateutil.json"
    return json.loads(path.read_text(encoding="utf-8"))["entries"]


def test_every_uncovered_arm_is_stated_or_a_named_open_arm():
    stated = {(e["line"], e["outcome"]) for e in _stated()}
    assert stated == STATED
    assert _uncovered() - stated == OPEN_ON_PURPOSE


def test_no_open_arm_is_also_stated_infeasible():
    assert not ({(e["line"], e["outcome"]) for e in _stated()} & OPEN_ON_PURPOSE)


def test_each_stated_arm_names_its_message_number_and_the_callers_pictures():
    msgs = {"WHEN@131": "2507"}
    for e in _stated():
        if e["outcome"] == "OTHER":
            continue
        assert e["family"] == "G"
        assert msgs[e["outcome"]] in e["reason"]
        assert "YYYY" in e["reason"]


def test_month_13_and_00_are_run_as_2508_calls():
    case = json.loads((CASE / "carddemo-dateutil/case.json").read_text(encoding="utf-8"))
    months = {c["args"][0]: c for c in case["calls"] if c["args"][1] == "YYYY-MM-DD"}
    for date in ("2022-13-01", "2022-00-15"):
        assert date in months
        assert "2508" in months[date]["why"]


def test_when_other_is_stated_family_r_and_cites_ibms_documented_set():
    other = [e for e in _stated() if e["outcome"] == "OTHER"]
    assert len(other) == 1 and other[0]["line"] == 128 and other[0]["family"] == "R"
    for code in ("CEE000", "CEE2EB", "CEE2EC", "CEE2ED", "CEE2EH", "CEE2EL", "CEE2EM", "CEE2EO", "CEE2EP"):
        assert code in other[0]["reason"]


def test_the_newly_reached_arms_have_their_calls_and_planned_faults():
    case = json.loads((CASE / "carddemo-dateutil/case.json").read_text(encoding="utf-8"))
    names = {c["name"] for c in case["calls"]}
    assert {"month-name-invalid", "bad-picture-yyy", "era-invalid-injected", "era-year-zero-injected"} <= names
    assert {f["msgno"] for f in case["le_faults"]} == {2509, 2521}
