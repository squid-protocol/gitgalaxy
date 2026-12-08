"""
#9240 gaps 4 and 5: `grade` tells a batching artefact apart from a key-versus-reviewer finding.

A reviewer row outside its line window is listed apart, not as a disagreement, and a batch whose
disagreement rate is far out of line is warned about. All on synthetic keys: no corpus needed.
"""

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cross_verify as cv  # noqa: E402
import cross_verify_sections as cs  # noqa: E402

WINDOWS = [{"file": "A.cbl", "from": 10, "to": 21}, {"file": "A.cbl", "from": 40, "to": 51}]
FIRST, SECOND = "A.cbl@10-21", "A.cbl@40-51"
KEYED = "L12 MOVE X -> Y"
SUITE_TASKS = [("lineage", "moves"), ("lineage", "trunc"), ("plimoves", "moves")]


def _row(line):
    row = {"verb": "MOVE", "source": "X", "target": "Y", "truncates": True}
    return row if line is None else {**row, "line": line}


def _truth(suite, task):
    fact = "L12 X -> Y" if task == "trunc" else KEYED
    return {"suite": suite, "windows": WINDOWS, "facts": {task: {FIRST: [fact], SECOND: []}}}


def _grade(suite, task, first, second=()):
    answers = {"windows": {FIRST: {"moves": list(first)}, SECOND: {"moves": list(second)}}}
    return cs.grade(_truth(suite, task), answers, Path("/repo"))


@pytest.mark.parametrize("suite,task", SUITE_TASKS)
@pytest.mark.parametrize("line", [1, 9, 22, 30, 39, 52])
def test_a_reviewer_row_outside_its_window_is_not_a_disagreement(suite, task, line):
    g = _grade(suite, task, [_row(12), _row(line)])
    assert g["disagreements"] == []
    assert g["tasks"][task] == {"agree": 1, "asked": 1}
    (flagged,) = g["out_of_window"]
    assert flagged["id"].startswith(f"{task}:{FIRST}::L{line} ")


@pytest.mark.parametrize("suite,task", SUITE_TASKS)
@pytest.mark.parametrize("line", [10, 21, None, 0])
def test_a_row_on_a_window_edge_or_with_no_line_still_disagrees(suite, task, line):
    g = _grade(suite, task, [_row(12), _row(line)])
    assert [d["key"] for d in g["disagreements"]] == ["absent"]
    assert "out_of_window" not in g


@pytest.mark.parametrize("suite,task", SUITE_TASKS)
def test_a_wrong_line_number_keeps_the_key_row_as_a_disagreement(suite, task):
    g = _grade(suite, task, [_row(30)])
    assert [(d["key"], d["reviewer"]) for d in g["disagreements"]] == [("present", "absent")]
    assert len(g["out_of_window"]) == 1


@pytest.mark.parametrize("suite,task", SUITE_TASKS)
def test_each_window_is_judged_by_its_own_range(suite, task):
    g = _grade(suite, task, [_row(12), _row(45)], [_row(12)])
    assert g["disagreements"] == []
    assert len(g["out_of_window"]) == 2


def test_a_whole_file_suite_is_unchanged():
    truth = {"suite": "channels", "facts": {"sql": {"A.cbl": []}}}
    g = cs.grade(truth, {"files": {"A.cbl": {"sql": [{"access": "read", "table": "T"}]}}}, Path("/repo"))
    assert len(g["disagreements"]) == 1
    assert "out_of_window" not in g


def test_sign_needs_no_ruling_for_an_out_of_window_row():
    truth = {**_truth("lineage", "moves"), "batch": 1, "files": ["A.cbl"]}
    key = {"sample_census": {"data_moves": {"plan": {"windows": WINDOWS}}}, "data_moves": {}}
    g = _grade("lineage", "moves", [_row(12), _row(30)])
    signed = cs.sign(key, truth, g, {}, "a reviewer", at="2026-12-08")
    assert signed["sample_census"]["data_moves"]["asked"] == 1
    assert signed["sample_census"]["data_moves"]["key_errors"] == 0


RUN = {"corpus": "k", "suite": "channels", "of": 4}


def _graded(bad, asked=100, truth=RUN):
    g = {"tasks": {"sql": {"agree": asked - bad, "asked": asked}}, "disagreements": [{}] * bad}
    return cv.mark_run(g, truth)


def _batch(parent, name, bad, asked=100, truth=RUN):
    d = parent / name
    d.mkdir()
    (d / "brief.md").write_bytes(name.encode())
    g = _graded(bad, asked, {**truth, "brief_sha256": hashlib.sha256(name.encode()).hexdigest()})
    (d / "grade.json").write_text(json.dumps(g), encoding="utf-8")
    return d, g


@pytest.mark.parametrize(
    "counts,far",
    [
        ([2, 3, 2, 40], ["batch_04"]),
        ([2, 44, 2, 60, 2], ["batch_02", "batch_04"]),  # two bad batches do not hide each other
        ([60, 70, 80], ["batch_01", "batch_02", "batch_03"]),  # most of the run bad: the ceiling
        ([12, 14, 15], []),  # an evenly noisy run
        ([0, 0, 0, 4], []),  # fewer than five
        ([0, 0, 0, 10], []),  # at the floor, not above it
        ([0, 0, 0, 11], ["batch_04"]),
        ([11], ["batch_01"]),
        ([9], []),
    ],
)
def test_which_batches_are_far_out(counts, far):
    assert cv.far_out({f"batch_{i:02d}": (bad, 100) for i, bad in enumerate(counts, 1)}) == far


def test_nothing_asked_is_never_far_out():
    assert cv.far_out({"batch_01": (0, 0), "batch_02": (0, 0)}) == []
    assert "| out | 0 | 0 | 0.0% |" in cv.rates_md(Path("out"), _graded(0, 0))


def test_only_graded_batches_of_the_same_run_are_compared(tmp_path):
    d, g = _batch(tmp_path, "batch_01", 40)
    _batch(tmp_path, "batch_02", 1)
    _batch(tmp_path, "batch_03", 1, truth={**RUN, "corpus": "other"})
    _batch(tmp_path, "batch_04", 1, truth={**RUN, "suite": "files"})
    _batch(tmp_path, "batch_02.truth", 1)
    (_batch(tmp_path, "batch_05", 1)[0] / "brief.md").write_bytes(b"re-cut since it was graded")
    (tmp_path / "batch_06").mkdir()  # not graded yet
    # batch_01's own grade.json is not read: the grade in hand is the current one.
    assert cv.batch_rates(d, g) == {"batch_01": (40, 100), "batch_02": (1, 100)}
    md = cv.rates_md(d, g)
    assert "| batch_01 | 40 | 100 | 40.0% |" in md
    assert "WARNING: batch_01 is far out" in md
    assert "WARNING: batch_02" not in md


def test_a_directory_that_is_not_a_batch_reports_only_itself(tmp_path):
    _batch(tmp_path, "batch_01", 1)
    assert cv.batch_rates(tmp_path / "brief", _graded(3)) == {"brief": (3, 100)}


KEY = {
    "corpus": "k",
    "ref": "0" * 40,
    "programs": {
        "A.cbl": {
            "program_id": "PROGA",
            "units": [{"name": "MAIN", "kind": "paragraph", "line": 4}],
            "dead": {},
            "copybooks": [],
            "calls": [],
            "files": [],
            "verification": {"status": "validated", "tier": "llm_verified", "by": "m", "at": "d", "notes": []},
        }
    },
}


@pytest.mark.parametrize("module", [cv, cs], ids=["program-census", "section-census"])
def test_both_grade_commands_write_the_rate_and_keep_their_exit_code(tmp_path, monkeypatch, capsys, module):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "A.cbl").write_text("       PROGRAM-ID. PROGA.\n", encoding="utf-8")
    monkeypatch.setattr(cv.mc, "select", lambda names: [{"name": "k", "answer_key": "key.json"}])
    monkeypatch.setattr(cv.mc, "require_clone", lambda corpus: repo)
    monkeypatch.setattr(module, "load_key", lambda corpus: copy.deepcopy(KEY))

    def run(*args):
        monkeypatch.setattr(sys, "argv", [module.__name__, *args])
        return module.main()

    stage = ["--stage", str(tmp_path / "stage")] if module is cs else []
    run("census", "--corpus", "k", "--out", str(tmp_path / "out"), *stage)
    d = tmp_path / "out" / "batch_01"
    (d / "answers.json").write_text(json.dumps({"made_by": "read"}), encoding="utf-8")
    code = run("grade", "--corpus", "k", "--dir", str(d))
    g = json.loads((d / "grade.json").read_text(encoding="utf-8"))
    assert code == (1 if g["disagreements"] else 0)
    assert g["run"][0] == "k" and g["brief_sha256"]
    for text in ((d / "grade.md").read_text(encoding="utf-8"), capsys.readouterr().out):
        assert "## Disagreement rate by graded batch" in text
        assert "| batch_01 |" in text
