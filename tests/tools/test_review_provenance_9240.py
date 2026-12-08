"""
#9240 gaps 2 and 3: a signed blind review says how it was made.

answers.json names `made_by` (read / grep / script) or is refused; `sign` keeps that with the
reviewer's model id, the hash of the brief it was given and the sample rule; the language sheet
shows the mix. All on a synthetic key and a synthetic source file: no corpus needed.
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
import language_sheets as ls  # noqa: E402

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
SOURCE = (
    "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PROGA.\n       PROCEDURE DIVISION.\n       MAIN.\n"
    "           GOBACK.\n"
)


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Run either tool's CLI against a throwaway corpus whose answer key lives under tmp_path."""
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "A.cbl").write_text(SOURCE, encoding="utf-8")
    (tmp_path / "key.json").write_text(json.dumps(KEY), encoding="utf-8")
    monkeypatch.setattr(cv.mc, "select", lambda names: [{"name": "k", "answer_key": "key.json"}])
    monkeypatch.setattr(cv.mc, "require_clone", lambda corpus: repo)
    for module in (cv, cs):
        monkeypatch.setattr(module, "REPO_ROOT", tmp_path)
        monkeypatch.setattr(module, "load_key", lambda c: json.loads((tmp_path / "key.json").read_text("utf-8")))

    def _run(module, *args):
        monkeypatch.setattr(sys, "argv", [module.__name__, *args])
        return module.main()

    return _run


def _cut(run, tmp_path, tool):
    """One batch from the named cutter: (module, batch dir, answers that agree with the key)."""
    out = tmp_path / "out"
    if tool == "brief":
        run(cv, "brief", "--corpus", "k", "--out", str(out))
        d, module = out, cv
    elif tool == "census":
        run(cv, "census", "--corpus", "k", "--out", str(out))
        d, module = out / "batch_01", cv
    else:
        run(cs, "census", "--corpus", "k", "--out", str(out), "--stage", str(tmp_path / "stage"), "--suite", tool)
        d, module = out / "batch_01", cs
    truth = json.loads(cv.truth_path(d).read_text(encoding="utf-8"))
    if module is cv:
        answers = {
            "A": [{"n": t["n"], "reachable": t["reachable"]} for t in truth["A"]],
            "B": truth["B"],
            "C": {p: [] for p in truth["C"]},
            "D": {p: [] for p in truth["D"]},
            "E": {p: [] for p in truth["E"]},
        }
    else:
        answers = {}
    return module, d, answers


def _answer(d, answers, **extra):
    (d / "answers.json").write_text(json.dumps({**answers, **extra}), encoding="utf-8")


def _args(command, d, model="claude-x-1"):
    sign = ["--by", "a reviewer", "--model", model] if command == "sign" else []
    return [command, "--corpus", "k", "--dir", str(d), *sign]


TOOLS = ("brief", "census", "channels", "lineage")


@pytest.mark.parametrize("tool", TOOLS)
def test_every_brief_asks_for_made_by_and_its_hash_is_kept(run, tmp_path, tool):
    _, d, _ = _cut(run, tmp_path, tool)
    brief = (d / "brief.md").read_bytes()
    assert b'"made_by"' in brief
    truth = json.loads(cv.truth_path(d).read_text(encoding="utf-8"))
    assert truth["brief_sha256"] == hashlib.sha256(brief).hexdigest()


@pytest.mark.parametrize("command", ["grade", "sign"])
@pytest.mark.parametrize("tool", ["brief", "channels"])
def test_answers_without_a_valid_made_by_are_refused(run, tmp_path, tool, command):
    module, d, answers = _cut(run, tmp_path, tool)
    for bad in ({}, {"made_by": ""}, {"made_by": "Read"}, {"made_by": "guess"}, {"made_by": ["read", "grep"]}):
        _answer(d, answers, **bad)
        with pytest.raises(SystemExit, match="made_by"):
            run(module, *_args(command, d))
    assert "cross_verification" not in (tmp_path / "key.json").read_text("utf-8")
    assert "section_census" not in (tmp_path / "key.json").read_text("utf-8")
    assert not (d / "grade.json").exists()


@pytest.mark.parametrize("made_by", cv.MADE_BY)
def test_each_method_is_accepted(made_by):
    assert cv.answer_method({"made_by": made_by}) == made_by


@pytest.mark.parametrize("tool", TOOLS)
def test_sign_records_the_review(run, tmp_path, tool, capsys):
    module, d, answers = _cut(run, tmp_path, tool)
    _answer(d, answers, made_by="grep")
    truth = json.loads(cv.truth_path(d).read_text(encoding="utf-8"))
    if module is cs:
        # no reviewer answers: rule every difference, which is all these synthetic batches can hold
        rulings = {
            x["id"]: {"verdict": "key_correct", "why": "w"} for x in cs.grade(truth, answers, d)["disagreements"]
        }
        (d / "rulings.json").write_text(json.dumps(rulings), encoding="utf-8")
    assert run(module, *_args("sign", d)) == 0
    signed = json.loads((tmp_path / "key.json").read_text("utf-8"))
    review = signed["cross_verification" if module is cv else "section_census"][-1]["review"]
    assert review["model"] == "claude-x-1"
    assert review["made_by"] == "grep"
    assert review["brief_sha256"] == hashlib.sha256((d / "brief.md").read_bytes()).hexdigest()
    rule = review["sample_rule"]
    if tool == "brief":
        assert (rule["mode"], rule["seed"], rule["sample_live"], rule["sample_programs"]) == ("sample", 3210, 35, 10)
    elif tool == "census":
        assert (rule["mode"], rule["batch"], rule["of"], rule["max_units"]) == ("census", 1, 1, 150)
    elif tool == "channels":
        assert (rule["suite"], rule["census"]) == ("channels", "every file")
    else:
        assert rule["plan"]["seed"] == 3452 and "windows" not in rule["plan"]
    assert "how the signed reviews were made: grep 1" in capsys.readouterr().out


@pytest.mark.parametrize("tool", ["brief", "channels"])
def test_sign_needs_a_model_id(run, tmp_path, tool):
    module, d, answers = _cut(run, tmp_path, tool)
    _answer(d, answers, made_by="read")
    with pytest.raises(SystemExit):
        run(module, "sign", "--corpus", "k", "--dir", str(d), "--by", "a reviewer")
    for bad in ("", "a reviewer model"):
        with pytest.raises(SystemExit):
            run(module, *_args("sign", d, model=bad))


def test_the_brief_signed_is_the_brief_given(tmp_path):
    truth: dict = {}
    (tmp_path / "b").mkdir()
    cv.write_batch(tmp_path / "b", "x", truth)
    assert cv.brief_hash(tmp_path / "b", truth) == truth["brief_sha256"]
    # a batch cut before the hash was kept takes the file as it is
    assert cv.brief_hash(tmp_path / "b", {}) == truth["brief_sha256"]
    (tmp_path / "b" / "brief.md").write_text("edited", encoding="utf-8")
    with pytest.raises(SystemExit, match="changed"):
        cv.brief_hash(tmp_path / "b", truth)
    (tmp_path / "b" / "brief.md").unlink()
    with pytest.raises(SystemExit, match="needed to sign"):
        cv.brief_hash(tmp_path / "b", truth)


def test_a_sampled_suite_keeps_the_plan_but_not_what_it_drew():
    key = {
        "sample_census": {
            "layouts": {"plan": {"copybooks": {"mode": "sample", "seed": 7, "budget": 5, "files": ["a"]}}},
        }
    }
    truth = {"suite": "layouts", "batch": 2, "of": 3}
    assert cs.sample_rule(key, truth)["plan"] == {"copybooks": {"mode": "sample", "seed": 7, "budget": 5}}
    assert cs.sample_rule({}, truth)["plan"] == "not stored in the key"


def test_the_sheet_shows_the_mix_once_a_review_records_it(tmp_path):
    old = {"by": "r", "suite": "bms"}
    key = {"cross_verification": [{"by": "r"}], "section_census": [old, copy.deepcopy(old), {"suite": "files"}]}
    (tmp_path / "k.json").write_text(json.dumps(key), encoding="utf-8")
    assert ls.review_provenance(tmp_path) == {}  # nothing recorded: the pages do not move
    key["section_census"][0]["review"] = {"made_by": "script", "model": "claude-x-1"}
    (tmp_path / "k.json").write_text(json.dumps(key), encoding="utf-8")
    got = ls.review_provenance(tmp_path)
    assert got == {"bms": {"batches": 2, "made_by": {"script": 1, "not recorded": 1}, "models": ["claude-x-1"]}}
    assert ls._review_text(got["bms"]) == "2 signed batches: 1 script, 1 not recorded; model ids: claude-x-1"
