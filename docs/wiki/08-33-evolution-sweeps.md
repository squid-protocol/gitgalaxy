---
description: "How gitgalaxy evolution identifies sweep commits (over 60 functions in one commit), lists the twelve largest, and counts fixes that cite them."
---
# Evolution Report: Sweeps

> **File Reference:** [`gitgalaxy/tools/sensors/evolution.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution.py)

## What it shows
A sweep is one commit that edits more than 60 functions. In samples from DPDK and Mesa these are typically renames, API conversions, reformatting, namespace changes, and generated headers. The report counts all sweeps and lists the twelve largest with date, function count, subject, and how many fixes later named each sweep as their cause.

## Measured behavior (exploratory)
- Sweeps are 0.5% (DPDK) and 0.3% (Mesa) of commits, and 18% to 21% of function edits.
- Across seven repositories, fixes followed sweep edits about as often as organic edits at the repository level (1.06 vs 1.09 times the same-file baseline), so "mechanical" does not mean "safe".
- Per function edited, sweeps receive fewer prompt repairs in the same quarter than organic edits (2.5% to 3.2% vs 5% to 7%), though sweeps are frequently cited at the commit level because they touch so many functions.

## Limits
- The 60-function threshold is a counting rule, not a judgement of intent; a large feature commit can cross it.
- When a repository does not use `Fixes:` trailers, the count of fixes citing a sweep is a lower bound.

## Worked example
In DPDK, `ethdev: add namespace` (2021-10-22) edited 1,105 functions and was later named as the cause of fixes, while `build: mark exported symbols` (2025-04-07, 2,905 functions) had none named. The table shows each sweep's date, size, subject, and citing fix count.

## What to do about it
Plan a sweep like a migration: review it in slices, check callers it touches, and watch for follow-up fixes in the following quarters.
