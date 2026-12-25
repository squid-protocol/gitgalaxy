"""#11412: a batch MQ case's fault run states its own queue manager (messages, planned MQI failures), read as a CICS
scenario's `mq_messages` / `mq_faults` are (equivalence_mq.state), by the COBOL side and the port alike."""

import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parent.parent))  # noqa: E402

import equivalence  # noqa: E402
import equivalence_mq  # noqa: E402

CASE = {"mq": {"mode": "batch", "qmgr": "QM01", "ccsid": 37, "queues": {"Q.IN": {"messages": []}}}}


def lines(fault):
    return equivalence.fault_mq_cfg(CASE, fault).splitlines()


def test_a_fault_run_with_no_mq_keys_gets_the_cases_queue_manager():
    assert lines({"name": "a"}) == equivalence_mq.cfg(CASE["mq"], "ascii").splitlines()


def test_a_fault_run_states_its_messages_and_planned_failures():
    cfg = lines(
        {"name": "a", "mq_messages": {"Q.IN": [{"data": "X"}]}, "mq_faults": [{"call": "MQGET", "reason": 2016}]}
    )
    assert "FAULT MQGET 1 2016" in cfg and any(x.startswith("M Q.IN ") for x in cfg) and "MODE BATCH" in cfg


def test_the_cases_own_state_is_not_changed_by_a_run():
    lines({"name": "a", "mq_messages": {"Q.IN": [{"data": "X"}]}})
    assert CASE["mq"]["queues"]["Q.IN"]["messages"] == []


@pytest.mark.parametrize(
    "fault",
    [
        {"name": "a", "mq_messages": {"NOPE": []}},  # a queue the case does not state
        {"name": "a", "mq_faults": [{"call": "MQOPEN", "reason": 2016}]},  # a reason IBM does not give MQOPEN
        {"name": "a", "mq_faults": [{"call": "MQGET", "nth": 0, "reason": 2016}]},
        {"name": "a", "mq_faults": [{"call": "MQXXX", "reason": 2016}]},
    ],
)
def test_a_bad_run_state_is_refused(fault):
    with pytest.raises(ValueError):
        equivalence.fault_mq_cfg(CASE, fault)


def test_mq_faults_without_an_mq_section_are_refused():
    with pytest.raises(ValueError):
        equivalence_mq.state({}, {"name": "a", "mq_faults": [{"call": "MQGET", "reason": 2016}]})


def test_a_case_with_no_mq_gives_no_cfg():
    assert equivalence.fault_mq_cfg({}, {"name": "a"}) == ""
