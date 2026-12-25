---
description: "How gitgalaxy evolution classifies every function edit into organic change, sweeps, fixes, and mechanical work per quarter from git commit history."
---
# Evolution Report: Where the Work Goes

> **File Reference:** [`gitgalaxy/tools/sensors/evolution.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution.py)

## What it shows
Every function edit (one function named in one commit's diff headers; a function edited in two commits counts twice) is placed in exactly one category, first match wins:

1. **sweep**: more than 60 functions edited in the commit
2. **revert**: subject starts with `Revert`
3. **fix, named cause**: carries a `Fixes:` trailer
4. **formatting, docs, licence (subject)**: subject matches formatting/typo/docs/licence keywords (so "fix typo" is classified as formatting, not a repair)
5. **fix, cause not searched** (or blame-derived when enabled): fix-like subject without a `Fixes:` trailer
6. **tests only**: every file touched is a test file
7. **comment or whitespace only**: every changed line in the code diff is a comment or blank line
8. **adds code** (added lines at least three times removed), **removes code** (removed at least three times added), **modifies** (the rest)

The report groups these into **organic change**, **sweeps**, **fixes**, and **mechanical** (reverts, tests only, comment-only, formatting), plotted per calendar quarter alongside active authors, top-author share, and fixes that ship with a test.

## Measured behavior (exploratory)
| | DPDK | Mesa |
|---|---|---|
| Sweeps (share of edits) | 20.9% | 18.0% |
| Fixes of all kinds | 17.8% | 9.0% |
| Mechanical | 2.8% | 1.7% |
| Organic change | 58.5% | 71.3% |

Sweeps are 0.5% (DPDK) and 0.3% (Mesa) of all commits. Putting formatting ahead of fix-like subjects ("fix typo", "fix whitespace") shifts DPDK fixes from 17.8% to 17.3% and mechanical from 2.8% to 3.1%.

## Limits
- The fix rule is keyword-based and misses fixes: a hand check of 40 organic commits per project (using a narrower fix rule than the shipped one) found about 3 of 40 (DPDK) and 8 of 40 (Mesa). The true fix share is a floor.
- Function counts come from git diff headers; roughly one in eight function names is a neighbour of the function actually edited.
- The contributors chart counts distinct author e-mail addresses; one person with two addresses counts twice, and bots count.

## Worked example
A quarter in which sweeps make up half of all function edits is usually one planned migration, not a sudden jump in organic work. Read the sweep list to identify it, then read the organic line without it.

## What to do about it
Judge a project's pace from the organic and fix lines; treat sweeps as separate events to plan and review. A rising fix share with a flat organic line means more repair per unit of new work.
