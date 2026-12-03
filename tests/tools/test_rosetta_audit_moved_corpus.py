"""#9981: a run on main that checked the corpus out just before its companion re-plant merged audits once more."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import rosetta_audit  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
FLAG = "--recheck-moved-corpus"
# the stub verifier: reports what the checked-out `verdict` file says, so the corpus commit decides the outcome
VERIFIER = """import sys
from pathlib import Path
print(Path("verdict").read_text().strip() + " " + sys.argv[1])
"""


def git(cwd: Path, *args: str) -> str:
    base = [
        "git",
        "-C",
        str(cwd),
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.invalid",
        "-c",
        "commit.gpgsign=false",
    ]
    return subprocess.run([*base, *args], capture_output=True, text=True, check=True).stdout.strip()


def commit(origin: Path, verdict: str, message: str) -> None:
    (origin / "verdict").write_text(verdict + "\n")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "--allow-empty", "-m", message)


@pytest.fixture
def corpora(tmp_path, monkeypatch):
    """(origin, checkout): the checkout was taken while the corpus still failed."""
    origin, clone = tmp_path / "origin", tmp_path / "clone"
    (origin / "tools").mkdir(parents=True)
    (origin / "data" / "go").mkdir(parents=True)
    (origin / "tools" / "verify_language.py").write_text(VERIFIER)
    (origin / "data" / "go" / "expected_signals.json").write_text("{}")
    git(origin, "init", "-q", "-b", "main")
    commit(origin, "FAIL", "behind the engine")
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True, capture_output=True)
    monkeypatch.setenv("GALAXYSCOPE_BIN", sys.executable)  # any existing file; the stub never runs it
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    return origin, clone


def audit(clone: Path, *flags: str) -> int:
    return rosetta_audit.main(["--corpus", str(clone), "--jobs", "1", *flags])


@pytest.mark.parametrize(("newer", "code"), [("PASS", 0), ("FAIL", 1)])
def test_a_moved_corpus_is_audited_again_and_that_verdict_stands(corpora, capsys, newer, code):
    origin, clone = corpora
    commit(origin, newer, "companion re-plant")
    assert audit(clone, FLAG) == code
    assert git(clone, "rev-parse", "HEAD") == git(origin, "rev-parse", "HEAD")
    assert capsys.readouterr().out.count("language(s) checked") == 2  # once more, never a loop


def test_an_unmoved_corpus_keeps_the_failure(corpora, capsys):
    _, clone = corpora
    assert audit(clone, FLAG) == 1
    assert capsys.readouterr().out.count("language(s) checked") == 1


def test_a_failed_fetch_keeps_the_failure(corpora, tmp_path):
    origin, clone = corpora
    commit(origin, "PASS", "companion re-plant")
    git(clone, "remote", "set-url", "origin", str(tmp_path / "gone"))
    assert audit(clone, FLAG) == 1


def test_without_the_flag_the_checkout_never_moves(corpora):
    origin, clone = corpora
    commit(origin, "PASS", "companion re-plant")
    before = git(clone, "rev-parse", "HEAD")
    assert audit(clone) == 1
    assert git(clone, "rev-parse", "HEAD") == before


def test_a_passing_audit_does_not_fetch(corpora):
    origin, clone = corpora
    (clone / "verdict").write_text("PASS\n")
    commit(origin, "FAIL", "later corpus change")
    before = git(clone, "rev-parse", "HEAD")
    assert audit(clone, FLAG) == 0
    assert git(clone, "rev-parse", "HEAD") == before


def test_a_directory_that_is_not_its_own_repository_is_left_alone(corpora):
    _, clone = corpora
    assert rosetta_audit.advance_corpus(clone / "data") is False  # git -C there would act on the enclosing repo


def test_advance_corpus_moves_without_auditing_and_says_whether_it_did(corpora, capsys):
    origin, clone = corpora
    assert audit(clone, "--advance-corpus") == 1  # unmoved
    commit(origin, "PASS", "companion re-plant")
    assert audit(clone, "--advance-corpus") == 0
    assert git(clone, "rev-parse", "HEAD") == git(origin, "rev-parse", "HEAD")
    assert "checked --" not in capsys.readouterr().out


def test_the_workflow_rechecks_both_gates_off_pull_requests_only():
    wf = (REPO / ".github" / "workflows" / "rosetta-audit.yml").read_text(encoding="utf-8")
    assert re.search(rf'recheck="{FLAG}"\s+if \[ "\$\{{\{{ github\.event_name \}}\}}" = "pull_request" \]', wf)
    assert re.search(r'recheck=""\s+fi', wf) and "$recheck" in wf
    na = wf.split("n/a review audit")[1]
    assert na.index('= "pull_request" ]; then exit 1') < na.index(
        "rosetta_audit.py --advance-corpus --corpus . || exit 1"
    )
