---
description: "How gitgalaxy evolution builds the deterministic Where it stands now fact sheet (<name>_facts.json) with every sentence traceable to a JSON field."
---
# Evolution Report: Where It Stands Now

> **File Reference:** [`gitgalaxy/tools/sensors/evolution_facts.py`](https://github.com/squid-protocol/gitgalaxy/blob/main/gitgalaxy/tools/sensors/evolution_facts.py)
>
> **Outputs:** `<name>_facts.json` alongside `<name>_evolution.html` and `<name>_evolution.json`

## What it shows
A deterministic, machine-readable fact sheet for humans, scripts, and AI assistants. Every sentence in `sentences` is paired with its exact source field in `sourced_sentences` (`{"field": "<json-path>", "text": "..."}`):
- **From git alone:** repository age and commit span, last 12 months vs previous 12 months (commits, authors, function edits by kind, sweeps, fix commits), most repaired function, work mix, and median repair lag (when >= 30 pairs exist).
- **With `--db` or `--snapshots`:** current size (functions, files, top directories, public/unreferenced shares), median function age, most-called and most-central hubs plus former hubs, most common function types and 1-year retention, language mix by lines of code, largest functions, comment/debt habits, self-check rating, and the exploratory pace-of-growth stage label.

## Measured behavior (strong — deterministic counting rules)
- Every sentence is generated directly from structured fields with no model, no guessing, and no risk or defect prediction.
- A unit test asserts that every entry in `sourced_sentences` resolves to a populated field in the emitted JSON.

## Limits
- Activity facts work from git alone; size, age, hub, archetype, and comment facts require `--db` or `--snapshots`.
- Call-graph facts inherit the scan's reliability bounds and explicitly carry the language's reliability note under `reliability.call_graph`.

## Worked example
An assistant reading `<name>_facts.json` can quote `"The most-called function is rte_log (412 callers, lib/log/log.c)"` directly from `hubs.most_called[0]` without parsing HTML or guessing counts.

## What to do about it
Feed `<name>_facts.json` into architecture briefs, onboarding docs, or assistant prompts whenever you need grounded, verifiable facts about a repository's current state.
