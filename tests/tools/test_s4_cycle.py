"""s4_cycle.py (#11324): the pure parts of the hand-wired CardDemo cycle driver."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import s4_cycle as cyc


def test_fixed_lines_splits_whole_records():
    assert cyc.fixed_lines(b"AAbbCC", 2) == b"AA\nbb\nCC\n"


def test_fixed_lines_refuses_a_partial_record():
    with pytest.raises(ValueError):
        cyc.fixed_lines(b"AAb", 2)


def test_with_inputs_replaces_input_drops_append_and_makes_case_paths_absolute(tmp_path):
    case = {
        "datasets": {
            "A": {"input": "@case/a.txt", "append": "@case/more.txt"},
            "B": {"input": "@case/b.txt"},
            "C": {"input": "app/data/c.txt"},
        }
    }
    out = cyc.with_inputs(case, {"A": "/x/handed.txt"}, tmp_path)
    assert out["datasets"]["A"] == {"input": "/x/handed.txt"}
    assert out["datasets"]["B"]["input"] == str(tmp_path / "b.txt")
    assert out["datasets"]["C"]["input"] == "app/data/c.txt"
    assert "append" in case["datasets"]["A"]  # the original is untouched


def test_the_cycle_legs_name_cases_that_exist():
    for name in ("carddemo-posttran", "carddemo-tranview", "carddemo-billpay", "carddemo-intcalc"):
        assert (cyc.CASES / name / "case.json").is_file()
