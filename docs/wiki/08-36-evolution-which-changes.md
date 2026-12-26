---
description: "How gitgalaxy evolution groups organic commits at least three years old by function count to show the share later cited as the cause of a fix."
---
# Evolution Report: Which Changes Get Repaired

> **File Reference:** [`gitgalaxy/tools/sensors/evolution.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution.py)

## What it shows
Organic commits (`adds code`, `removes code`, `modifies`) at least three years old (so each had time to be repaired) are grouped by the number of functions they edit: `1 function`, `2-3`, `4-10`, `11-30`, and `31-60`. For each band with at least 20 commits, the chart shows the share later cited as the cause of at least one fix.

## Measured behavior (strong, replicated on DPDK and Mesa)
- DPDK: 17% of one-function commits are later cited, 27% of 2-3, 36% of 4-10, 44% of 11-30, and 45% of 31-60.
- Size is the one per-change signal that held up (test AUC 0.72 to 0.77 for whether a change will later be cited). Neighbourhood, author tenure, and reviewer trailers (`Reviewed-by`, `Acked-by`, `Tested-by`) added nothing measurable once size is held fixed (for example `Reviewed-by` rate ratio 0.97).

## Limits
- "Cited" means named as the cause of a later fix, which is a lower bound because unfound causes are not counted.
- Repositories younger than three years, or with fewer than 20 organic commits in a size band, will show an empty notice rather than noisy bars.
- Repositories that do not use `Fixes:` trailers understate later-repaired shares and should not be compared directly with repositories that do.

## Worked example
In DPDK, a one-function organic commit is later named as a cause 17% of the time, whereas a commit editing 11 to 30 functions is later named 44% of the time.

## What to do about it
Keep changes small and split large changes when practical. Expect more follow-up fixes after commits that touch many functions, and review them accordingly.
