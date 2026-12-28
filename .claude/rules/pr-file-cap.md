---
description: "The per-PR hand-written file cap applies to HEADLESS agents only (churn workers, unattended sessions); its number is the one your launch prompt states. Headed agents, working with a person in the session, have NO file cap."
---

# The PR file cap: headless agents follow it, headed agents do not

**Read this if you open pull requests in this repository. One sentence decides which rule you follow: is a person talking to you in this session?**

| You are | Examples | File cap |
|---|---|---|
| **Headed**: a person is working with you interactively | a Claude Code, Codex or Antigravity session where the owner or a maintainer is typing to you | **None.** Make the PR as many files as it takes to be clear. |
| **Headless**: nobody is in the loop | a `churn` worker, anything launched by the churn driver or promoter-bot (`claude -p`, `agy -p`), a scheduled or unattended session | **The file cap**: at most the number of hand-written files your launch prompt states (see below). |

If no human has written to you in this session, you are headless. If you are unsure, ask one short question; do not assume you are exempt.

## The number: one setting, stated in your launch prompt

The cap's number is set in ONE place, the churn driver's config (`file_cap`), and the driver states it at the end of every worker's launch prompt ("File cap ...: at most N hand-written files"). That line wins over any number written anywhere in this repository; files here say "the file cap" and never repeat it. A headless session whose prompt states no cap uses 5, the driver's default.

## Why the cap exists, and why it is not for headed agents

The cap is **data-driven**, from squid-bot's PR-size dashboard (the size-bucket split of 2026-11-18): the share of PRs that need a fix run climbs once a PR passes five hand-written files (about 50-58% at 6, 7 and 8+ files, against about 36% at five). An unattended worker cannot re-plan mid-flight, so keeping each PR small is what gets it merged with the least rework. A person working with an interactive agent can see the whole change, review it, and steer it, so splitting a coherent change just to hit five files makes the work worse (a test squeezed into another file, an artificial second PR). The owner confirmed on 2026-11-21: the cap is for headless agents; headed agents "can exceed the 5 file cap".

## What still applies to headed agents

No file cap does not mean no discipline. Still: one coherent change per PR (not unrelated work together), structure for the reviewer (tool, tests, fixtures and docs as separate files where that reads better), commit only your own files, run the lint, type, ratchet and audit gates in `CLAUDE.md`, open PRs as drafts, and never merge, force-push or rewrite history without the owner's say-so.

## What still applies to headless agents

`churn selfcheck` counts the generated `docs/graph_shape_mining.md` toward the cap, because its filename pattern does not list it (#10898): count it, or ask the orchestrator for the exception.
It counts the rendered `docs/keyword_depth/**` pages the same way, so a keyword-depth slice can read over the cap when it
is not (#12347).

The cap and its mechanics are unchanged and live in `.claude/agents/gitgalaxy-pr-worker.md`: regenerated files (goldens, baselines, ledgers, generated docs, pins) do not count; you cannot grant yourself an exception (the orchestrator grants one for an atomic rename, a pin bump, a new language profile, or a mechanical one-line change across many files, with `--file-cap-exception`); if the work needs more, ship the first self-contained slice and list the rest under **Remaining slices**.

**The cap is a ceiling, not a slice size (owner 2026-12-17).** Headless slice PRs had a median of 4 hand-written files, well under the cap, and each next slice went to a new worker that planned from nothing and waited for the last merge. So when your slice is done well under the cap, take the issue's next slice (a Remaining slice, the next checklist line, a same-mechanism sibling) into the same PR while it stays one coherent change. When the cap is reached and the next slice suits what you have loaded, your launch prompt may let you go on in the same session: end the report with its `Continue:` line (`now` only for a slice that needs none of this PR's code and changes none of its hand-written files, else `after-merge`), and the driver resumes you on a new branch.

## For agents that launch other agents

An agent you start with `Agent`, `claude -p` or `agy -p` and give no human channel is headless, even when you are headed: put the five-file cap in its brief.
