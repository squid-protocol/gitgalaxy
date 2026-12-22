"""How many parallel jobs a heavy tool may run: its share of the box.

`box/heavy-run.sh` exports GG_JOB_CORES, a heavy job's share of the cores (cores / heavy slots held when it started). A
tool that sizes `--jobs` from os.cpu_count() takes the whole box from every slot at once. Use both helpers:

    ap.add_argument("--jobs", type=job_cores.jobs, default=job_cores.default_jobs(8))

Outside heavy-run.sh (CI, a hand run) nothing is capped.
"""

from __future__ import annotations

import os
import sys


def share() -> int | None:
    """This job's cores from heavy-run.sh, or None when the variable is unset or not a positive number."""
    v = os.environ.get("GG_JOB_CORES", "")
    return int(v) if v.isdecimal() and int(v) > 0 else None


def default_jobs(most: int | None = None) -> int:
    """The job's share, else every core; never more than `most`."""
    n = share() or os.cpu_count() or 4
    return min(n, most) if most else n


def jobs(text: str) -> int:
    """argparse type for --jobs: an explicit number is lowered to the job's share too, with a note on stderr."""
    n, cores = int(text), share()
    if cores is None or n <= cores:
        return n
    print(f"--jobs {n} lowered to {cores}: this heavy job's share of the cores (GG_JOB_CORES)", file=sys.stderr)
    return cores
