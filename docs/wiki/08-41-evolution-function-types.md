---
description: "How gitgalaxy evolution --db reports GitGalaxy function archetypes, their mix over time, and one-year label retention for edited and unedited code."
---
# Evolution Report: Kinds of Functions

> **File Reference:** [`gitgalaxy/tools/sensors/evolution_scans.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution_scans.py)

## What it shows
Using the engine's 14 function archetypes (`FUNCTION_ARCHETYPE_DEFINITIONS` in `gitgalaxy/standards/analysis_lens.py`), this section shows:
- **Current mix:** each function type, its share of functions today, and its plain-language definition.
- **Mix over time:** stacked spectrum chart of the eight most common types across snapshots (rest grouped as `Other types`).
- **One-year retention:** the share of functions (and of files by `composition_file_archetype`) that keep the same type one year later, split by whether they were edited during that year, plus the most common type transitions.

## Measured behavior (exploratory)
- Because a function's archetype is determined deterministically from its code signals, untouched functions keep their type almost 100% of the time across one-year windows, and the large majority of edited functions also retain their type.

## Limits
- Scans produced by older engine versions may carry older archetype names or lack `func_archetype`; missing columns omit the section with a note.
- File-level `file_cluster_N` labels (which have no readable names) and unvalidated repository labels are intentionally withheld.

## Worked example
If `Compute Cores` and `State Mutators` make up 48% of functions and 87% of edited functions keep their archetype after a year, routine edits rarely change the structural role of a function.

## What to do about it
Use the archetype mix to understand what kind of code dominates a repository (e.g., defensive guards vs compute cores vs parameter forwarders) before estimating test or migration effort.
