"""#7155 part 2: canary-control runs on one daily schedule line, and no job waits on a particular cron string.

It used to be two Sunday lines (`open` at 03:17, `results` at 15:17 UTC) with each job gated on its own line. GitHub
starts this repo's schedules ~8 h late and drops some, and in Nov 2026 only one of the two fired each week, so no pair was
ever settled. `canary_control.py tick` now picks the action from the PRs' state, so a late or dropped day costs a day.
"""

from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "canary-control.yml"


def _doc() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def test_one_daily_schedule_line():
    on = _doc().get(True) or _doc().get("on")
    crons = [s["cron"] for s in on["schedule"]]
    assert len(crons) == 1
    assert crons[0].split()[2:] == ["*", "*", "*"], "daily: a weekly line that GitHub drops loses the whole week"


def test_no_job_waits_on_a_cron_string():
    for name, job in _doc()["jobs"].items():
        assert "github.event.schedule" not in str(job.get("if", "")), (
            f"job {name} is stranded if its cron line is dropped"
        )


def test_a_scheduled_run_ticks_and_a_hand_run_can_still_open_or_settle():
    doc = _doc()
    choice = doc.get(True, doc.get("on"))["workflow_dispatch"]["inputs"]["action"]
    assert set(choice["options"]) == {"tick", "open", "results"} and choice["default"] == "tick"
    step = doc["jobs"]["control"]["steps"][-1]
    assert step["env"]["ACTION"] == "${{ inputs.action || 'tick' }}"
    assert "canary_control.py tick" in step["run"] and "canary_control.py results" in step["run"]
