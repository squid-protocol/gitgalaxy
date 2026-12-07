"""release_evidence_gate: the publish.yml gate passes on a recent refresh that names a commit in the tag's history, and
fails on an old refresh, a missing one, or a measured commit outside the tag's history. Local git repos, no network."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import release_evidence_gate as gate  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
DAY = 86400
T0 = 1_780_000_000  # a fixed epoch so the ages are exact


def git(cwd, *args, when=None):
    env = None
    if when is not None:
        stamp = f"@{when} +0000"
        env = {**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True, env=env).stdout.strip()


def commit(repo, msg, when):
    git(repo, "commit", "-q", "--allow-empty", "-m", msg, when=when)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@t")
    git(tmp_path, "config", "user.name", "t")
    commit(tmp_path, "seed", T0)
    return tmp_path


def test_a_refresh_within_seven_days_passes_and_names_the_measured_commit(repo):
    measured = commit(repo, "translator change", T0 + DAY)
    commit(repo, f"evidence: refresh as of commit {measured} (#10315)", T0 + 2 * DAY)
    commit(repo, "a translator change after the refresh", T0 + 3 * DAY)
    v = gate.check(repo, "HEAD")
    assert v.ok and v.measured == measured
    assert f"evidence as of commit {measured}" in v.lines[0]
    assert "2 commits between the measured commit and the tag" in v.lines[1]


def test_the_release_gate_fails_when_the_refresh_is_older_than_seven_days(repo):
    measured = commit(repo, "x", T0)
    commit(repo, f"evidence: refresh as of commit {measured} (#8564)", T0 + DAY)
    commit(repo, "release candidate", T0 + DAY + 8 * DAY)
    v = gate.check(repo, "HEAD")
    assert not v.ok
    assert any("8.0 days before the tag; the limit is 7" in line for line in v.lines)


def test_exactly_the_limit_passes(repo):
    measured = commit(repo, "x", T0)
    commit(repo, f"evidence: refresh as of commit {measured} (#1)", T0 + DAY)
    commit(repo, "tag", T0 + DAY + gate.MAX_AGE_DAYS * DAY)
    assert gate.check(repo, "HEAD").ok


def test_no_refresh_in_the_history_fails(repo):
    commit(repo, "evidence: refresh stale records and the evidence report", T0 + DAY)  # no sha named
    v = gate.check(repo, "HEAD")
    assert not v.ok and v.measured is None and "no evidence refresh" in v.lines[0]


def test_the_measured_commit_must_be_in_the_tags_history(repo):
    git(repo, "checkout", "-q", "-b", "side")
    side = commit(repo, "side work", T0 + DAY)
    git(repo, "checkout", "-q", "main")
    commit(repo, f"evidence: refresh as of commit {side} (#2)", T0 + 2 * DAY)
    v = gate.check(repo, "HEAD")
    assert not v.ok
    assert any("is not an ancestor" in line for line in v.lines)


def test_the_older_squash_format_names_the_commit_in_the_body(repo):
    """#8564 landed as `evidence: refresh stale records ...` with `* evidence: refresh as of commit X` in its body."""
    measured = commit(repo, "x", T0)
    body = f"evidence: refresh stale records and the evidence report (#8564)\n\n* evidence: refresh as of commit {measured}\n"
    commit(repo, body, T0 + DAY)
    v = gate.check(repo, "HEAD")
    assert v.ok and v.measured == measured


def test_the_newest_refresh_wins(repo):
    old = commit(repo, "a", T0)
    commit(repo, f"evidence: refresh as of commit {old} (#1)", T0 + DAY)
    new = commit(repo, "b", T0 + 9 * DAY)
    commit(repo, f"evidence: refresh as of commit {new} (#2)", T0 + 10 * DAY)
    v = gate.check(repo, "HEAD")
    assert v.ok and v.measured == new


def test_main_writes_the_job_summary_and_exits_by_the_verdict(repo, monkeypatch, tmp_path):
    measured = commit(repo, "x", T0)
    commit(repo, f"evidence: refresh as of commit {measured} (#3)", T0 + DAY)
    summary = tmp_path / "summary.md"
    monkeypatch.chdir(repo)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert gate.main([]) == 0
    assert f"evidence as of commit {measured}" in summary.read_text(encoding="utf-8")


def test_publish_yml_runs_this_gate_and_not_the_tag_time_check():
    wf = (REPO / ".github/workflows/publish.yml").read_text(encoding="utf-8")
    assert "python tests/tools/release_evidence_gate.py" in wf
    assert "evidence_report.py --check --live" not in wf
    assert "fetch-depth: 0" in wf.split("evidence-report-current:")[1].split("pypi-publish:")[0]
