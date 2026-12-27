"""#11193: COPAUA0C's `88 STATUS-OK VALUE '  ', 'FW'` is an input the program handles, so the case plants FW (a warning:
IBM, EXEC DLI Commands for CICS and IMS, DIB status codes; the call is performed). Pure JSON, no Java or Docker."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools"))
import equivalence_cics_faults as ec  # noqa: E402

CASE = ROOT / "tests" / "equivalence" / "carddemo-copaua0c" / "case.json"
NEW = {
    "gu-summary-fw-warning": [{"op": "GU", "nth": 1, "status": "FW"}],
    "repl-summary-fw-warning": [{"op": "REPL", "nth": 1, "status": "FW"}],
}


def _case():
    return json.loads(CASE.read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(NEW))
def test_copaua0c_plants_fw_in_scenario(name):
    case = _case()
    (found,) = [s for s in case["scenarios"] if s["name"] == name]
    assert found["why"]
    assert found["dli_faults"] == NEW[name]
    assert ec.dli_fault_lines(case, found) == [f"{NEW[name][0]['op']} 1 FW"]


def test_the_fw_note_is_not_left_in_the_survivor_ledger():
    ledger = json.loads(
        (ROOT / "tests" / "equivalence" / "det_mutation_survivors" / "carddemo-copaua0c.json").read_text()
    )
    assert not [s for s in ledger["survivors"] if s["id"] == "9b64024524"]
