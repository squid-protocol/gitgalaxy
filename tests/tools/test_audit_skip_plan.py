"""#6278 slice 4: ruff-audit, mypy-audit and small-audits skip their install and audit only for docs they cannot read."""

import json
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import audit_skip_plan as ap

WORKFLOWS = TOOLS.parents[1] / ".github" / "workflows"
# #6245 (the weekly agent retro): agent config and skills, nothing else
PR_6245 = [
    ".claude/agents/gitgalaxy-pr-worker.md",
    ".claude/rules/python-test-traps.md",
    ".claude/rules/test-writing.md",
    ".claude/skills/det-port/SKILL.md",
]


def mode(files, profile="lint", event="pull_request", labels=()):
    return ap.plan(files, event, profile, labels)["mode"]


def test_replays():
    assert mode(PR_6245) == "none"  # agent config only: the lint audits do not run
    assert mode(["README.md"]) == "none"
    assert mode(["README.md"], "small") == "none"  # a test opens the README; the four small audits do not
    assert mode(["tests/tools/test_zos_probes.py"]) == "full"  # a .py is always linted
    assert mode(["docs/language_status/register/x.md"]) == "none"


def test_small_audits_skip_docs_they_do_not_open_but_run_for_the_one_they_do():
    assert mode(PR_6245, "small") == "none"
    assert mode(["docs/language_status/register/x.md"], "small") == "none"
    assert (
        mode(["docs/signal_contracts.md"], "small") == "full"
    )  # signal_contract_audit.py --ci renders and compares it
    assert mode(["docs/signal_contracts.md", "README.md"], "small") == "full"
    assert (
        mode(["gitgalaxy/standards/how_to_add_a_language.md"], "small") == "full"
    )  # engine area: its schema comments are read


@pytest.mark.parametrize("profile", sorted(ap.PROFILES))
@pytest.mark.parametrize(
    "path",
    [
        "docs/helper.py",
        ".claude/hooks/check.sh",
        ".claude/settings.json",
        "docs/data.json",
        "docs/self_scan/history.jsonl",
        "pyproject.toml",
        "ci/requirements/lint.txt",
        "tests/ruff_audit_baseline.json",
        "tests/ruff_audit.py",
        "gitgalaxy/core/README.md",
        ".github/workflows/ruff-audit.yml",
        "tests/tools/audit_skip_plan.py",
        "setup.py",
    ],
)
def test_code_and_config_always_run_the_audits(profile, path):
    # the pre-gate reads code one file at a time: the changed files, unless the checks themselves changed
    runs = "changed" if profile == "gate" and path not in ap.GATE_CODE else "full"
    assert mode([path], profile) == runs
    assert mode(["README.md", path], profile) == runs


@pytest.mark.parametrize("profile", sorted(ap.PROFILES))
def test_doubt_runs_the_audits(profile):
    assert mode([], profile) == "full"
    assert mode(["README.md"], profile, labels=(ap.FULL_LABEL,)) == "full"
    for event in ("push", "schedule", "workflow_dispatch", ""):
        assert mode(["README.md"], profile, event) == "full"


def test_a_failed_diff_runs_the_audits(monkeypatch, tmp_path, capsys):
    def boom(base):
        raise RuntimeError("bad revision")

    monkeypatch.setattr(ap, "changed_files", boom)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["x", "--profile", "lint", "--github-output", str(out)])
    assert ap.main() == 0
    assert out.read_text() == "mode=full\n"
    assert "cannot diff" in capsys.readouterr().out


def test_the_cli_writes_the_mode(monkeypatch, tmp_path, capsys):
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["x", "--profile", "lint", "--files", "README.md", "--github-output", str(out)])
    assert ap.main() == 0
    assert out.read_text() == "mode=none\n"
    assert json.loads(capsys.readouterr().out)["mode"] == "none"


def test_the_cli_stages_the_changed_files_and_names_them_as_the_target(monkeypatch, tmp_path):
    def run(*files):
        out, stage = tmp_path / "out", tmp_path / "changed"
        out.write_text("")
        argv = ["x", "--profile", "gate", "--stage", str(stage), "--github-output", str(out), "--files", *files]
        monkeypatch.setattr(sys, "argv", argv)
        assert ap.main() == 0
        return out.read_text(), stage

    text, stage = run("tests/conftest.py", "tests/deleted.py")
    assert text == f"mode=changed\ntarget={stage}\n" and (stage / "tests" / "conftest.py").is_file()
    assert run("tests/deleted.py")[0] == "mode=full\ntarget=.\n"  # nothing left to read: the whole tree
    assert run("action.yml")[0] == "mode=full\ntarget=.\n"
    assert run("README.md")[0] == "mode=none\ntarget=.\n"


def test_gate_profile_skips_unread_prose_only():
    assert mode(PR_6245, "gate") == "none"
    assert mode(["README.md"], "gate") == "none"
    assert mode(["docs/language_status/register/x.md"], "gate") == "none"
    assert mode(["docs/x.md", "gitgalaxy/core/detector.py"], "gate") == "changed"
    assert mode(["action.yml"], "gate") == "full"  # the gates are the action: its config is never skipped


def test_the_pre_gate_asks_the_plan_instead_of_ignoring_docs():
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load((WORKFLOWS / "gitgalaxy.yml").read_text(encoding="utf-8"))
    assert "paths-ignore" not in wf[True]["pull_request"] and "paths" not in wf[True]["pull_request"]
    job = wf["jobs"]["pre-gate"]
    assert job["permissions"] == {"contents": "read", "pull-requests": "read", "issues": "read"}
    steps = job["steps"]
    plan = next(i for i, s in enumerate(steps) if s.get("id") == "plan")
    assert "--profile gate" in steps[plan]["run"] and "audit_skip_plan.py" in steps[plan]["run"]
    assert "|| printf 'mode=full\\ntarget=.\\n'" in steps[plan]["run"]  # a planner failure runs the gates on everything
    for s in steps[plan + 1 :]:
        assert "steps.plan.outputs.mode != 'none'" in s["if"], s["name"]


@pytest.mark.parametrize("path", ["gitgalaxy/security/security_lens.py", ".galaxyscope.yaml", "action.yml"])
def test_a_change_to_the_checks_themselves_reads_the_whole_repository(path):
    assert mode(["gitgalaxy/core/detector.py", path], "gate") == "full"


def test_everything_that_decides_a_verdict_exists():
    for path in ap.GATE_CODE:
        assert (WORKFLOWS.parents[1] / path).exists(), path


def test_the_changed_files_are_staged_under_their_own_paths(tmp_path):
    root, out = tmp_path / "repo", tmp_path / "changed"
    (root / "a").mkdir(parents=True)
    (root / "a" / "x.py").write_text("x")
    (root / "link").symlink_to("/etc/passwd")
    (tmp_path / "outside").write_text("no")
    assert ap.stage(["a/x.py", "a/gone.py", "link", "../outside"], out, root) == 2
    assert (out / "a" / "x.py").read_text() == "x"
    assert (out / "link").is_symlink(), "a link is never followed into the runner"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["changed", "outside", "repo"]


def test_a_planted_secret_in_a_changed_file_still_fails_the_check(tmp_path):
    """The narrowed scan end to end: plan, stage, then the real check on the staged copy."""
    import os
    import subprocess

    repo = WORKFLOWS.parents[1]
    key = "AKIA" + "Z7QXJ4M2N8P5R3TW"  # built, not spelled: this file is scanned too
    env = {**os.environ, "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER", "PYTHONPATH": str(repo)}
    codes = {}
    for name, body in (("clean", "x = 1\n"), ("leak", f'AWS_ACCESS_KEY_ID = "{key}"\n')):
        src = tmp_path / name / "src"
        (src / "app").mkdir(parents=True)
        (src / "app" / "settings.py").write_text(body, encoding="utf-8")
        out = tmp_path / name / "changed"
        assert ap.stage(["app/settings.py"], out, src) == 1
        cmd = [sys.executable, "-m", "gitgalaxy.cli", "check", "secrets", str(out)]
        codes[name] = subprocess.run(cmd, cwd=repo, env=env, capture_output=True, check=False).returncode  # noqa: S603
    assert codes == {"clean": 0, "leak": 1}


def test_main_checks_the_whole_repository_every_day_and_a_red_one_is_reported():
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load((WORKFLOWS / "gitgalaxy.yml").read_text(encoding="utf-8"))
    job = wf["jobs"]["pre-gate"]
    assert "schedule" in wf[True] and "github.event_name != 'pull_request' ||" in job["if"]
    plan = next(s for s in job["steps"] if s.get("id") == "plan")
    first = plan["run"].splitlines()[0]
    assert '!= "pull_request"' in first and "mode=full" in first and "exit 0" in first
    tools = {s["with"]["tool"]: s["with"]["target"] for s in job["steps"] if s.get("uses") == "./"}
    planned = "${{ steps.plan.outputs.target }}"
    assert tools == {"check secrets": planned, "check binaries": ".", "check imports": planned}
    watch = yaml.safe_load((WORKFLOWS / "main-watch.yml").read_text(encoding="utf-8"))
    assert wf["name"] in watch[True]["workflow_run"]["workflows"]


# Steps that read docs, so they run on the docs-only PRs the plan skips: stdlib only, on the runner's python3.
ALWAYS_STEPS = {"small-audits": ("doc-refs-audit -- baseline-gated stale-reference check",)}


@pytest.mark.parametrize(
    ("name", "profile"), [("ruff-audit", "lint"), ("mypy-audit", "lint"), ("small-audits", "small")]
)
def test_the_workflow_gates_every_step_after_the_plan(name, profile):
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load((WORKFLOWS / f"{name}.yml").read_text(encoding="utf-8"))
    assert "paths" not in wf[True]["pull_request"] and "paths-ignore" not in wf[True]["pull_request"]  # required check
    (job,) = wf["jobs"].values()
    assert "if" not in job  # the job always starts and reports
    assert job["permissions"] == {"contents": "read", "pull-requests": "read", "issues": "read"}
    steps = job["steps"]
    plan = next(i for i, s in enumerate(steps) if s.get("id") == "plan")
    assert steps[plan - 1]["name"] == "Check out repository code"
    assert f"--profile {profile}" in steps[plan]["run"] and "audit_skip_plan.py" in steps[plan]["run"]
    assert '|| echo "mode=full"' in steps[plan]["run"]  # a planner failure runs the audit
    for s in steps[plan + 1 :]:
        if s["name"] in ALWAYS_STEPS.get(name, ()):
            assert s["if"] == "${{ always() }}" and "pip" not in s["run"], s["name"]  # stdlib only, no install
            continue
        assert "steps.plan.outputs.mode != 'none'" in s["if"], s["name"]
