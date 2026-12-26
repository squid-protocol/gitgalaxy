---
description: "How gitgalaxy evolution --db computes Kaplan-Meier function survival curves, half-life, median function age, and oldest surviving functions."
---
# Evolution Report: Function Lifetimes

> **File Reference:** [`gitgalaxy/tools/sensors/evolution_scans.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution_scans.py)

## What it shows
Using function presence `(file, name)` across scan snapshots, this section computes pure Kaplan-Meier survival curves separately for:
- **Born during the scans:** functions that first appeared after the initial snapshot (with right-censoring for functions still present at the latest scan).
- **Already present at the first scan:** functions observed from the start of the scan window.

It also reports median age of today's functions, the share still present since the first scan, half-life (time until 50% have disappeared), the longest-lived functions that have since gone, and the largest functions still present since the first scan.

## Measured behavior (exploratory)
- Across multi-year C repositories, functions already present at the first scan tend to survive at higher rates over five years than newly added functions, which turn over faster during their first two years.

## Limits
- Identity is `(file, name)`: a function that is renamed or moved to another file counts as a death at the old path and a birth at the new path, so reported lifetimes are lower bounds.
- Curves are only plotted for groups with at least 50 functions and a multi-snapshot time span.

## Worked example
If the median age of today's functions is 4.2 years and 35% of today's functions were already present at the first scan, a substantial core of the codebase is long-lived even while newer code turns over around it.

## What to do about it
Compare the "born during scans" curve against the "already present at first scan" curve to see whether churn is concentrated in new additions or eroding long-standing foundations.
