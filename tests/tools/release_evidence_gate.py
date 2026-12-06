#!/usr/bin/env python3
"""The release gate on evidence (publish.yml `evidence-report-current`): recent and named, not current at the tag.

    python tests/tools/release_evidence_gate.py [REV]     # REV defaults to HEAD (the tagged commit in publish.yml)

Passes when the newest evidence refresh on REV's first-parent history (a commit whose message carries
`evidence: refresh as of commit <sha>`, the squash of the `auto/evidence-refresh-full` bot PR) merged at most
MAX_AGE_DAYS before REV, and the commit it measured is an ancestor of REV. It prints the measured commit, which the
release note names ("evidence as of commit X"), and writes the same to the job summary when GITHUB_STEP_SUMMARY is set.

Why not `evidence_report.py --check --live` at the tag (the gate from #4703 until 2026-12-06): it holds only when
no translator, harness or oracle input changed between the refresh's survey and the tag. A refresh takes 2 to 3
hours and translator PRs land about hourly, so no commit passed: v2.12.0 never reached PyPI, and on 2026-12-06 the
refresh's own merge commit (86ece9b5a) had 290 stale levels while the commit it measured (b4d1da613e) had none
but the older report files. The wheel ships no evidence report (pyproject excludes docs/), so what the gate guards
is the release note's evidence claims: they must come from a recent refresh and name the commit they describe.
A refresh that stops landing (#8564 sat open 19 days) fails this gate after MAX_AGE_DAYS. Owner decision
2026-11-05, 7 days chosen 2026-12-06.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

MAX_AGE_DAYS = 7  # the one place this limit is set (owner 2026-12-06); publish.yml and the cut-release skill name it
REFRESH_RE = re.compile(r"evidence: refresh as of commit ([0-9a-f]{40})")
_DAY = 86400


@dataclass(frozen=True)
class Verdict:
    ok: bool
    lines: tuple[str, ...]
    measured: str | None = None


def _git(cwd: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check)


def newest_refresh(cwd: Path, rev: str) -> tuple[str, int, str] | None:
    """(refresh commit, its committer time, the commit it measured) of the newest refresh on `rev`'s first parents."""
    out = _git(
        cwd, "log", "--first-parent", "-n", "1", "-E", f"--grep={REFRESH_RE.pattern}", "--format=%H%x00%ct%x00%B", rev
    ).stdout
    if not out.strip():
        return None
    sha, ct, body = out.split("\0", 2)
    m = REFRESH_RE.search(body)
    return (sha, int(ct), m.group(1)) if m else None


def check(cwd: Path, rev: str = "HEAD", max_age_days: int = MAX_AGE_DAYS) -> Verdict:
    tag = _git(cwd, "rev-parse", "--verify", f"{rev}^{{commit}}").stdout.strip()
    tag_time = int(_git(cwd, "show", "-s", "--format=%ct", tag).stdout)
    found = newest_refresh(cwd, tag)
    if found is None:
        return Verdict(
            False, (f"no evidence refresh (`evidence: refresh as of commit <sha>`) in {tag[:12]}'s history",)
        )
    refresh, refresh_time, measured = found
    age = (tag_time - refresh_time) / _DAY
    lines = [
        (
            f"evidence as of commit {measured} (measured by the refresh merged in {refresh[:12]}, "
            f"{age:.1f} days before {tag[:12]})"
        )
    ]
    ok = True
    if age > max_age_days:
        ok = False
        lines.append(
            f"FAIL: the newest evidence refresh merged {age:.1f} days before the tag; the limit is {max_age_days}. "
            "Check that the `auto/evidence-refresh-full` bot PR is merging (cut-release skill, preflight step 2)."
        )
    if _git(cwd, "merge-base", "--is-ancestor", measured, tag, check=False).returncode != 0:
        ok = False
        lines.append(f"FAIL: the measured commit {measured[:12]} is not an ancestor of {tag[:12]}")
    else:
        since = _git(cwd, "rev-list", "--count", f"{measured}..{tag}").stdout.strip()
        lines.append(f"{since} commits between the measured commit and the tag; the release note names {measured[:12]}")
    return Verdict(ok, tuple(lines), measured)


def main(argv: list[str]) -> int:
    rev = argv[0] if argv else "HEAD"
    v = check(Path.cwd(), rev)
    for line in v.lines:
        print(line)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("### Release evidence\n\n" + "\n".join(f"- {line}" for line in v.lines) + "\n")
    return 0 if v.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
