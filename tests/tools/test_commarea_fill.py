"""commarea_fill.py (#12394): fill scenarios for the group-typing glue's survivors."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import commarea_fill as cf  # noqa: E402

FIELDS = [
    {"name": "CA-FROM", "offset": 0, "bytes": 4, "pic": "X(04)", "usage": None},
    {"name": "CA-TO", "offset": 4, "bytes": 4, "pic": "X(04)", "usage": None},
    {"name": "CA-ID", "offset": 8, "bytes": 5, "pic": "9(05)", "usage": None},
    {"name": "CA-AMT", "offset": 13, "bytes": 4, "pic": "S9(5)V99", "usage": "COMP-3"},
    {"name": "FILLER@17", "offset": 17, "bytes": 3, "pic": "X(03)", "usage": None},
    {"name": "CA-FLAG", "offset": 20, "bytes": 1, "pic": "X", "usage": None},
]


def test_a_text_field_is_filled_full_width_and_unlike_its_neighbours():
    a, b = cf.fill_value(FIELDS[0], 0), cf.fill_value(FIELDS[1], 1)
    assert len(a) == 4 and len(b) == 4 and " " not in a + b
    assert a[-1] != b[0] and a != b


def test_a_numeric_field_sets_every_digit_and_a_scaled_or_filler_one_is_left():
    v = cf.fill_value(FIELDS[2], 2)
    assert isinstance(v, int) and len(str(v)) == 5 and "0" not in str(v)
    assert cf.fill_value(FIELDS[3], 3) is None  # V99: a hand-written input's job
    assert cf.fill_value(FIELDS[4], 4) is None


@pytest.mark.parametrize(("pic", "digits"), [("9(09)", 9), ("S9(4)", 4), ("999", 3), ("9(3)V99", 5), ("X(3)", None)])
def test_digits(pic, digits):
    assert cf._digits(pic) == digits


CASE = {
    "kind": "cics",
    "scenarios": [
        {"name": "first-entry", "aid": "DFHENTER", "commarea": None},
        {"name": "enter", "aid": "DFHENTER", "commarea": {"CA-FROM": "CC00", "CA-FLAG": "Y"}},
        {"name": "enter-again", "aid": "DFHENTER", "commarea": {"CA-FROM": "CC01", "CA-FLAG": "N"}},  # same shape
        {"name": "pf3", "aid": "DFHPF3", "commarea": {"CA-FROM": "CC00"}},
        {"name": "faulted", "aid": "DFHENTER", "commarea": {"CA-FROM": "CC00"}, "faults": [{"cmd": "READ"}]},
        {"name": "short", "aid": "DFHENTER", "commarea": {"CA-FROM": "CC00"}, "commarea_length": 4},
    ],
}


def test_bases_are_one_per_path_shape_and_skip_faults_short_areas_and_no_commarea():
    assert [s["name"] for s in cf.bases(CASE, 10)] == ["enter", "pf3"]


def test_a_fill_keeps_the_bases_values_and_fills_only_what_it_leaves_unset():
    (enter, pf3) = cf.propose(CASE, FIELDS, 4)
    assert enter["name"] == "enter-fill" and enter["aid"] == "DFHENTER"
    assert enter["commarea"]["CA-FROM"] == "CC00" and enter["commarea"]["CA-FLAG"] == "Y"
    assert set(enter["commarea"]) == {"CA-FROM", "CA-FLAG", "CA-TO", "CA-ID"}
    assert "#12394" in enter["why"] and pf3["commarea"]["CA-FLAG"] == cf.fill_value(FIELDS[5], 5)


def test_a_fill_scenario_is_never_a_base():
    case = {"scenarios": [*CASE["scenarios"], {"name": "enter-fill", "aid": "DFHPF5", "commarea": {"CA-TO": "X"}}]}
    assert "enter-fill" not in [s["name"] for s in cf.bases(case, 10)]
