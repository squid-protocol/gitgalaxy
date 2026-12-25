---
description: "Command: gitgalaxy evolution REPO. A one-page, plain-language history of a repository: work mix, sweeps, repairs, repeat spots, and confidence labels."
---
# Evolution Report

> **File Reference:** [`gitgalaxy/tools/sensors/evolution.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution.py)
>
> **Command:** `gitgalaxy evolution REPO [--name NAME] [--lang LANG] [--out DIR] [--cache DIR] [--link-base URL]`
>
> **Summary:** A one-page, offline, plain-language history of a repository: where the work went, sweeps, how quickly repairs arrived, which changes get repaired, and which functions keep needing fixes. It describes the past; it does not forecast bugs.

## What it shows
- **Git history only:** activity by kind per quarter, contributors, fixes shipping with tests, release tag markers, sweeps, repairs and their timing, which changes get repaired by size, repeat spots, label quality, and an automated self-check table. Works offline across C/C++, Go, Python, Rust, Fortran, Java, C#, JavaScript/TypeScript, PHP, Ruby, Perl, and COBOL (or `--lang all` for polyglot repositories).
- **With `--db` or `--snapshots`:** adds code-base growth, births and deaths, language mix, age layers, Kaplan-Meier function lifetimes, hubs by callers and centrality, function archetypes and stability, comments, an independent tree-sitter self-check, and the deterministic `<name>_facts.json` + exploratory stage label.
- **Optional extras:** `--blame N` (parallel blame sampling), `--radius` (1-hop/2-hop/caller/callee repair radius with 95% bootstrap CIs), and `--gif FILE` (soft-failing call-graph GIF embedding under 9 MB).

## Terms and confidence labels
Every figure carries a confidence label: **Strong** (a counting rule or replicated across projects), **Moderate** (rests on a label with known error, such as fix-like subjects), or **Exploratory** (measured on one or two projects, not yet replicated).

| Term | Meaning |
|---|---|
| Sweep | One commit that edits more than 60 functions: renames, API conversions, reformats. Planned, mechanical. |
| Organic change | Ordinary work that is not a fix or mechanical: features, refactors, new code, removals. |
| Fix | A commit with a `Fixes:` trailer or a fix-like subject (`fix`, `bug`, `regression`, `crash`, `leak`, `overflow`, `race`, `deadlock`, `uaf`, `null`). |
| Cause | The earlier commit a fix repairs, named in a `Fixes:` trailer (or by blame when enabled). |

## Sections
1. [Where the work goes](08-32-evolution-work.md)
2. [Sweeps](08-33-evolution-sweeps.md)
3. [Repairs: when, and how close](08-34-evolution-repairs.md) (see also [repair radius](08-29-repair-radius.md))
4. [Repeat spots](08-35-evolution-repeat-spots.md)
5. [Which changes get repaired](08-36-evolution-which-changes.md)
6. [How far to trust it](08-37-evolution-label-quality.md)

## Measured behavior (exploratory unless noted)
- Across DPDK and Mesa, sweeps are 0.3% to 0.5% of commits but 18% to 21% of function edits.
- Across DPDK and Mesa, change size (functions edited) is the one per-change signal that consistently separated later-repaired commits (replicated).

## Limits
- It does not predict whether a particular change will need a fix.
- It does not measure how well look-first or triage lists perform on a repository (that is a separate backtest).
- Function attribution comes from git diff headers; roughly one in eight function names is a neighbour of the function edited.

## Worked example
Running `gitgalaxy evolution /path/to/repo --out ./out` writes `repo_evolution.html` (self-contained, zero external requests) and `repo_evolution.json`. Start with "How far to trust this report" to see whether the repository uses `Fixes:` trailers, then read "Where the work goes" with sweeps separated from organic edits.

## What to do about it
Use the report to orient on a repository's history before planning a migration, audit, or test investment. Treat every figure as historical description bounded by its confidence label and self-check table, never as a risk score or forecast.
