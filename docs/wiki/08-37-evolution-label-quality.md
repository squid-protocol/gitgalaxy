---
description: "How gitgalaxy evolution reports label quality, trailer habits, self-check invariants, and the limits of git-history measurements."
---
# Evolution Report: How Far to Trust It

> **File Reference:** [`gitgalaxy/tools/sensors/evolution.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution.py)

## What it shows
This section prints the automated **Self-check** table (comparing commit counts against `git rev-list --no-merges`, verifying every function edit falls in exactly one category, confirming work-mix shares sum to 100%, and checking whether at least 30 or 100 fix-cause pairs exist) alongside cards summarizing trailer habits, pairs dropped for having no function context, and known limits. A failed check is always shown, never hidden.

| Label | Source | Reliability |
|---|---|---|
| Sweep | rule: more than 60 functions in one commit | **Strong** |
| Fix | `Fixes:` trailer or a fix-like subject | **Moderate**: misses roughly 8% to 20% of fixes in the remainder (two hand checks) |
| Cause | `Fixes:` trailer | **Strong** where used; projects without trailers show few or zero pairs |
| Function | git diff-header context | **Moderate**: roughly one in eight names a neighbour of the function actually edited |
| `Cc: stable`, `Reported-by` | commit trailers | **Strong** where used; usually sparse |

## Measured behavior (exploratory)
- Commit message habits vary sharply: DPDK names causes for roughly a third of commits, Mesa for 6%, and curl or nDPI for almost none.
- In hand checks on DPDK and Mesa, git diff headers named a neighbour of the edited function 8% (DPDK) and 12.5% (Mesa) of the time.

## Limits
- **No "extrinsic" label:** a cause outside git history cannot be seen; fixes with no findable cause are shown as unmatched, never called "extrinsic".
- **No forecasts:** whether a specific change will need a fix is not predicted.
- **No look-first accuracy:** how well triage lists perform on a repository is measured separately by a backtest.

## Worked example
If the "How fixes are found" card reports `0.0%` of function-changing commits carrying a `Fixes:` trailer and the self-check marks `Fixes matched to a cause` as `Fail (0 pairs)`, the repository does not use `Fixes:` trailers. Work-mix and repeat-spot counts still come from subjects and diffs, while repair timing is hidden until cause links are available.

## What to do about it
Read the self-check table and "How fixes are found" card first. When a repository names few causes, treat repair counts as lower bounds rather than complete totals.
