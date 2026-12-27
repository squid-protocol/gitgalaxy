"""tests/tools/keyword_depth.py: reading a case file, the scoring, and the brief."""

import json
import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.signal_contracts import CONTRACTS

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from tests.tools import keyword_depth as kd  # noqa: E402

PLANT = {"lang": "python", "category": "cleanup", "kind": "plant", "form": "file close", "code": "handle.close()"}
FAKE = {"lang": "python", "category": "cleanup", "kind": "fakeout", "form": "flag", "code": "closed = True"}


def _file(tmp_path, text):
    path = tmp_path / "cases.json"
    path.write_text(text, encoding="utf-8")
    return [str(path)]


def test_text_around_the_array_is_ignored(tmp_path):
    assert kd.load_cases(_file(tmp_path, f"Here you go:\n{json.dumps([PLANT, FAKE])}\nDone.")) == [PLANT, FAKE]


@pytest.mark.parametrize("text", ["no array", json.dumps([{"lang": "go"}]), json.dumps([{**PLANT, "kind": "maybe"}])])
def test_a_bad_file_is_refused(tmp_path, text):
    with pytest.raises(ValueError, match="cases.json"):
        kd.load_cases(_file(tmp_path, text))


def test_a_truncated_answer_is_refused(tmp_path):
    with pytest.raises(ValueError):
        kd.load_cases(_file(tmp_path, json.dumps([PLANT, FAKE])[:-20] + "]"))


def test_the_real_pipeline_finds_the_plant_and_leaves_the_lookalike():
    assert kd.count_hits(PLANT) > 0
    assert kd.count_hits(FAKE) == 0


def test_summary_counts_a_miss_and_a_false_hit():
    totals, wrong = kd.summarise([PLANT, PLANT, FAKE, FAKE], [2, 0, 0, 1])
    assert totals == {("cleanup", "plant"): [1, 2], ("cleanup", "fakeout"): [1, 2]}
    assert [line[:5] for line in wrong] == ["MISS ", "FALSE"]


def test_the_brief_carries_the_contract_and_its_rulings(tmp_path):
    out = tmp_path / "brief.md"
    assert kd.main(["brief", "concurrency", "--langs", "go,rust", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "LANGUAGES: go, rust" in text
    assert CONTRACTS["concurrency"].contract in text
    assert "Ruling 2026-12-11" in text
    assert "FILL IN" in text
