---
description: "How gitgalaxy evolution computes the exploratory pace-of-growth stage label (expanding, growing, steady, shrinking) and its companion indicators."
---
# Evolution Report: Pace-of-Growth Stage Label

> **File Reference:** [`gitgalaxy/tools/sensors/evolution_facts.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution_facts.py)

## What it shows
An **exploratory** label summarizing the pace of net growth in functions over the last three years (requiring at least 13 quarterly scans and 4 full git quarters), always printed alongside its underlying indicators:
- **Expanding:** net function growth of 15% per year or more
- **Growing:** 5% to 15% per year
- **Steady:** -2% to 5% per year
- **Shrinking:** below -2% per year

Companion indicators always emitted alongside the label: `growth_per_year`, `functions`, `edits_per_function_per_year`, `fix_share_last_year`, `sweep_share_last_year`, `untouched_share`, and `authors_last_year`.

## Measured behavior (exploratory)
- Cut points were set by inspecting 19 reference repositories (3 expanding, 9 growing, 6 steady, 1 shrinking; growth/yr ranged from `-3.0%` to `+22.3%`, median `+7.8%`):

| Stage | Cut point (3-yr net growth/yr) | Reference count | Examples from the 19-repo calibration set |
|---|---|---|---|
| Expanding | >= +15% | 3 | prometheus (+22.3%), nugget-doom (+17.5%), curl (+15.8%) |
| Growing | +5% to +15% | 9 | harfbuzz (+14.1%), redis (+13.5%), openssl (+8.7%), dpdk (+7.5%), sphinx (+6.5%) |
| Steady | -2% to +5% | 6 | ripgrep (+3.9%), libgit2 (+3.9%), dsda-doom (+2.0%), sqlmap (+1.1%), chocolate-doom (+0.2%) |
| Shrinking | < -2% | 1 | libxml2 (-3.0%) |

- Before the `exploratory` tag is removed, the cut points should be checked against how maintainers describe at least five of those reference repositories and adjusted if they disagree.

## Limits
- **Not a product life cycle:** the label describes the pace of net growth in function count only, never whether a product is "mature", "healthy", or "declining".
- **Never shown without indicators:** a steady codebase with high edits per function is very different from a quiet, untouched one.
- **Requires multi-year scans:** omitted when fewer than 13 quarterly scans are present.

## Worked example
A project with +8.4% annual net function growth over three years, 0.42 edits per function per year, 14% fix share, and 61% of older functions untouched for four quarters is labelled `Growing (exploratory)` with all indicators displayed in the stage card.

## What to do about it
Read the label only as shorthand for the three-year net growth rate, and inspect the accompanying indicators (edits per function, fix share, untouched share) to understand how active maintenance is.
