"""The nightly Evidence Refresh publishes the mutants-per-file report (#11660)."""

import json
import re
import shlex
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

import mutant_file_report as mfr

WF = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "evidence-refresh.yml"
FILES = [f"docs/language_status/mutant_files/mutant_files.{ext}" for ext in ("md", "json")]


def _jobs():
    return yaml.safe_load(WF.read_text(encoding="utf-8"))["jobs"]


def _at(job, key, text):
    return next(i for i, s in enumerate(job["steps"]) if text in str(s.get(key, "")))


def _build():
    job = _jobs()["refresh"]
    return job["steps"][_at(job, "run", "mutant_file_report.py")]


def test_the_report_is_built_after_the_evidence_reports_where_the_corpora_are():
    job = _jobs()["refresh"]
    at = _at(job, "run", "mutant_file_report.py")
    assert at > _at(job, "run", "evidence_report.py --all")
    assert at > _at(job, "run", "mainframe_corpus.py fetch")
    step = job["steps"][at]
    assert step["continue-on-error"] is True
    assert "steps.report.outcome == 'success'" in step["if"]
    assert "--no-loc" not in step["run"]
    upload = job["steps"][at + 1]
    assert upload["with"] == {
        "name": "mutant-file-report",
        "path": "${{ runner.temp }}/mutant-files",
        "retention-days": 1,
    }


def test_the_workflows_own_commands_give_every_state_in_both_formats(tmp_path, monkeypatch):
    programs = [
        {"program": f"p/{state}.cbl", "mutation": mutation, "translation": {"statements": 4}}
        for state, mutation in {
            "current": {"current": True, "survived": 2, "unaccounted": 1},
            "drifted": {"current": True, "drifted": ["oracle"], "survived": 0},
            "stale": {"current": False, "survived": 3},
            "not-measured": {},
            "out-of-scope": {"det_port": "not in scope: ends at L4"},
        }.items()
    ]
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(mfr.mc.CACHE_ENV, str(tmp_path / "corpora"))

    script = _build()["run"].replace("\\\n", " ").replace('"$out/', f'"{out}/')
    commands = [line for line in script.splitlines() if "mutant_file_report.py" in line]
    assert len(commands) == 2
    for line in commands:
        words = shlex.split(line)
        estate = tmp_path / words[words.index("--reports") + 1] / "alpha"  # where the workflow says they are
        estate.mkdir(parents=True, exist_ok=True)
        (estate / "report.json").write_text(json.dumps({"estate": "alpha", "programs": programs}), encoding="utf-8")
        assert mfr.main(words[words.index("tests/tools/mutant_file_report.py") + 1 :]) == 0

    assert sorted(p.name for p in out.iterdir()) == sorted(Path(f).name for f in FILES)
    rows = json.loads((out / "mutant_files.json").read_text(encoding="utf-8"))["rows"]
    assert sorted(r["state"] for r in rows) == sorted(mfr.STATES)
    text = (out / "mutant_files.md").read_text(encoding="utf-8")
    assert all(f"`p/{state}.cbl`" in text for state in mfr.STATES)


def test_the_report_is_published_to_generated_with_no_new_permission_or_bot_pr_file():
    job = _jobs()["publish-report"]
    assert job["permissions"] == {"contents": "write"}
    at = _at(job, "run", "--stamp mutant-files")
    step, download = job["steps"][at], job["steps"][at - 1]
    assert re.findall(r"\S+/mutant_files\.\w+", step["run"]) == FILES
    assert download["with"] == {"name": "mutant-file-report", "path": "main/docs/language_status/mutant_files"}
    assert download["continue-on-error"] is True
    assert "steps.mutantfiles.outcome == 'success'" in step["if"]
    add_paths = WF.read_text(encoding="utf-8").split("add-paths: |", 1)[1].split("- name:", 1)[0]
    assert "mutant_files" not in add_paths


@pytest.mark.parametrize("index", [0, 1])
def test_a_publish_that_failed_earlier_does_not_skip_the_report(index):
    job = _jobs()["publish-report"]
    at = _at(job, "run", "--stamp mutant-files") - 1 + index
    assert "!cancelled()" in job["steps"][at]["if"]
