"""#4882's rule for every heavy tool: --jobs never passes the share heavy-run.sh gave the job."""

import argparse
import os

import job_cores
import pytest


def _jobs(argv, most=8):
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=job_cores.jobs, default=job_cores.default_jobs(most))
    return ap.parse_args(argv).jobs


def test_a_heavy_job_stays_inside_its_share(monkeypatch, capsys):
    monkeypatch.setenv("GG_JOB_CORES", "4")
    assert _jobs([]) == 4 and _jobs([], most=2) == 2
    assert _jobs(["--jobs", "3"]) == 3 and capsys.readouterr().err == ""
    assert _jobs(["--jobs", "9"]) == 4 and "--jobs 9 lowered to 4" in capsys.readouterr().err


@pytest.mark.parametrize("value", [None, "", "0", "-2", "many"])
def test_without_a_share_nothing_is_capped(monkeypatch, value):
    monkeypatch.delenv("GG_JOB_CORES", raising=False)
    if value is not None:
        monkeypatch.setenv("GG_JOB_CORES", value)
    assert _jobs([]) == min(os.cpu_count() or 4, 8) and _jobs(["--jobs", "99"]) == 99
