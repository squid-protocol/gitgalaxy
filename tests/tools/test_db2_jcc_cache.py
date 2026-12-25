# ruff: noqa: S101
"""IBM's JDBC driver is cached once, keyed by its version: main's nightly det sweep saves it, every job that would
download it from Maven Central restores it first (Central answers a shared runner 429, and no Db2 job ran on main to
save a cache a pull request could read)."""

from pathlib import Path

import pytest

import db2_image_cache
import equivalence_db2

yaml = pytest.importorskip("yaml")

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
DRIVER_DIR = "~/.m2/repository/com/ibm/db2/jcc"
FETCHING = {"det-sweep.yml": 1, "evidence-refresh.yml": 1, "equivalence-e2e.yml": 2}


def _jobs(name):
    return yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))["jobs"]


def _cache_steps(steps, action):
    return [
        i
        for i, s in enumerate(steps)
        if s.get("uses", "").startswith(f"actions/cache/{action}@") and s.get("with", {}).get("path") == DRIVER_DIR
    ]


def test_the_key_is_the_pinned_driver_version():
    assert db2_image_cache.jcc_key() == f"db2-jcc-{equivalence_db2.JCC[2]}"


@pytest.mark.parametrize("workflow", sorted(FETCHING))
def test_every_job_that_downloads_the_driver_restores_it_first(workflow):
    found = 0
    for name, job in _jobs(workflow).items():
        steps = job.get("steps", [])
        fetch = [i for i, s in enumerate(steps) if "Db2 JDBC driver" in s.get("name", "")]
        if not fetch:
            continue
        found += 1
        restore = _cache_steps(steps, "restore")
        assert restore and restore[0] < fetch[0], f"{workflow}:{name}"
    assert found == FETCHING[workflow]


def test_the_nightly_plan_job_saves_the_driver_on_main():
    steps = _jobs("det-sweep.yml")["plan"]["steps"]
    assert len(_cache_steps(steps, "save")) == 1
    fetch = next(s for s in steps if s.get("id") == "jccfetch")
    assert "refs/heads/main" in fetch["if"] and "pull_request" in fetch["if"]
    assert fetch["continue-on-error"] is True and "ci_retry.sh" in fetch["run"]
