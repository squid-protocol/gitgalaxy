"""No workflow step may lose a command's failure in a pipe to tee.

GitHub's default shell is `bash -e` without pipefail, so `check | tee report.txt || status=$?` reads tee's exit code. The
nightly suite time budget did that and passed at +609% for two months. `shell: bash` runs with `-eo pipefail`.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def _default_shell(node: dict) -> str | None:
    return ((node.get("defaults") or {}).get("run") or {}).get("shell")


def hidden_failures(doc: dict) -> list[str]:
    """`job / step` of each step that pipes a command into tee in a shell without pipefail."""
    out = []
    for job_name, job in doc["jobs"].items():
        for step in job.get("steps") or []:
            run = "\n".join(ln for ln in str(step.get("run", "")).splitlines() if not ln.lstrip().startswith("#"))
            shell = step.get("shell") or _default_shell(job) or _default_shell(doc)
            if re.search(r"(?<!\|)\|\s*tee\b", run) and shell != "bash" and "pipefail" not in run:
                out.append(f"{job_name} / {step.get('name')}")
    return out


def test_no_step_hides_a_failure_behind_tee():
    bad = {p.name: b for p in sorted(WORKFLOWS.glob("*.yml")) if (b := hidden_failures(yaml.safe_load(p.read_text())))}
    assert not bad, f"add `shell: bash` (it runs with pipefail) to: {bad}"


@pytest.mark.parametrize(
    ("step", "found"),
    [
        ({"run": "check | tee report.txt || status=$?"}, True),
        ({"run": "check | tee report.txt || status=$?", "shell": "bash"}, False),
        ({"run": "set -o pipefail\ncheck | tee report.txt"}, False),
        ({"run": "check || tee report.txt"}, False),
        ({"run": "# check | tee report.txt\ncheck"}, False),
    ],
)
def test_the_rule_on_planted_steps(step, found):
    doc = {"jobs": {"j": {"steps": [{"name": "s", **step}]}}}
    assert hidden_failures(doc) == (["j / s"] if found else [])
