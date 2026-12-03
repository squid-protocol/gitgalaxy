"""#4891: the GENERATED Spring Batch jobs against the 18 IF / ELSE answers (`tests/equivalence/jcl/ifelse/`).

The answers were written from IBM's z/OS MVS JCL Reference before any evaluator ran
(`test_jcl_flow_ifelse_case.py` holds the engine to them). Here the same four jobs are forged and each step is decided
by the forge's own `JclConditions` Java, as `test_jcl_forged_job_fixture.py` does for FLOW and IFFLOW. Each scenario
is one of two things:

  * agreeing (15): every step of the job runs or is bypassed as the answer says;
  * a named refusal (3): the scenario starts B2, which calls MYPROC, a procedure the member does not hold. The
    generated B2 is a `steps.utility` step that fails the job naming that reason, so the generated job does not reach
    the answers after B2. Their run / bypass decisions agree only when B2's stated result is handed to `JclConditions`.

What this does not show: an abend is a scenario input here. A generated program step records only a `CobolAbend` (the
translator raises user codes, Unnnn); the system codes in these answers (S0C4, S0C7, S806) are decided, not produced.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_jcl_forged_job_fixture as fixture  # noqa: E402

CASE = Path(__file__).resolve().parents[2] / "tests" / "equivalence" / "jcl" / "ifelse"
SCENARIOS = [("FLOW.jcl", sc) for sc in json.loads((CASE / "scenarios.json").read_text(encoding="utf-8"))["scenarios"]]

REFUSED_STEPS = {("PRCJOB", "B2"): "calls procedure MYPROC, which is not expanded"}
REFUSED_SCENARIOS = {"prc-ok", "prc-b2-rc8", "prc-b2-abend"}


@pytest.fixture(scope="module")
def forged() -> dict[str, list[dict]]:
    return fixture._forged(["FLOW.jcl"], CASE)


def test_the_forged_jobs_plan_the_steps_the_answers_name_in_order(forged):
    assert len(SCENARIOS) == 18
    for _, sc in SCENARIOS:
        assert [s["name"] for s in forged[sc["job"]]] == list(sc["expect"]), sc["id"]


def test_the_forge_refuses_by_name_the_step_it_cannot_run_and_no_other(forged):
    utility = {
        (job, s["name"]): s["tasklet"]
        for job, steps in forged.items()
        for s in steps
        if not s["tasklet"].startswith("steps.program(")
    }
    assert set(utility) == set(REFUSED_STEPS)
    for key, reason in REFUSED_STEPS.items():
        assert utility[key].startswith("steps.utility(") and reason in utility[key], utility[key]


def test_exactly_the_listed_scenarios_start_a_refused_step():
    started = {
        sc["id"]
        for _, sc in SCENARIOS
        for job, step in REFUSED_STEPS
        if sc["job"] == job and sc["expect"][step] == "run"
    }
    assert started == REFUSED_SCENARIOS
    assert len(SCENARIOS) - len(started) == 15


@fixture.needs_javac
def test_the_forged_conditions_decide_every_step_as_the_ibm_written_answers_do(forged, tmp_path):
    """All 18: for the 3 refused scenarios this is the condition decision only (see the module docstring)."""
    decided = fixture._decide(tmp_path, forged, SCENARIOS)
    assert decided == {sc["id"]: sc["expect"] for _, sc in SCENARIOS}
