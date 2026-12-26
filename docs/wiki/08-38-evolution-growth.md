---
description: "How gitgalaxy evolution --db measures code-base growth, births and deaths, file moves, language mix, age layers, and untouched code across scans."
---
# Evolution Report: Growth

> **File Reference:** [`gitgalaxy/tools/sensors/evolution_scans.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution_scans.py)
>
> **Command:** `gitgalaxy evolution REPO --db SCAN_DB_OR_MANIFEST` or `gitgalaxy evolution REPO --snapshots 3m`

## What it shows
Across a series of scan snapshots (skipping any almost-empty initial scan with fewer than 100 functions so early commits do not distort growth or age), this section plots:
- **Code-base size:** functions found by the scanner at each snapshot.
- **Births and deaths:** functions appearing or disappearing between consecutive snapshots, split into **new code** vs **moved in** (a function name that existed in another file at the previous snapshot) and **removed** vs **moved out**.
- **Language mix over time:** share of code lines by language (eight largest today; the rest grouped as `other`).
- **Age layers:** functions present at each snapshot grouped by the year they first appeared.
- **How much of the code is alive:** share of functions edited in the quarter alongside share of functions (among those present four scans earlier) untouched for four quarters.

## Measured behavior (exploratory)
- Separating moved functions from truly new or removed code prevents large directory reorganisations from looking like sudden waves of new code and deletions.
- In mature C projects, a large share of functions older than one year go untouched for four or more consecutive quarters while active edits concentrate in a smaller subset.

## Limits
- Function identity for age layers is `(file, name)`, so a moved or renamed function appears in the layer of the year it moved, making age layers lean slightly younger than the underlying code.
- Directories on the scanner's default ignore list (`log`, `logs`, `classes`, `docs`, etc.) are not included in scan counts.

## Worked example
If a quarter shows a spike of 400 births and 390 deaths, check the "Moved in" and "Moved out" bars: when most of the spike is grey ("moved"), the quarter was a file reorganisation rather than a rewrite.

## What to do about it
Read net size alongside births/deaths and untouched share to distinguish steady organic expansion from reorganisations or maintenance-heavy plateaus.
