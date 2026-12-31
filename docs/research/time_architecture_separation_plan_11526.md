---
description: "Scoring rules for the #11526 time-architecture separation test, fixed before the first scan of the corpus."
---

# Time-Architecture Separation Test: Scoring Rules (#11526)

Written and posted before any repository in the [corpus](time_architecture_separation_corpus_11526.md) was scanned for this test. The labels are the ones already pre-registered there. The original protocol asks for a confusion matrix and source-read verdicts but sets no pass mark. This page sets one.

## What is tested

| Engine | Commit | Why |
|---|---|---|
| Frozen rules | `2ab42aa5de` | The candidate, with the fixes for #12432, #12433, #12435, #12581, #12582 and #12637 |
| Released | `v2.14.0` | What users have today. Reported beside the candidate; it cannot pass the test for it |

No rule changes between this page and the result. Each engine scans each repository once, at its pinned commit (`Luminary099/` only for Apollo). A crashed or timed-out scan is repeated once and reported; one that fails twice counts as wrong.

## Part 1: repo-level labels

- **Shape** = `dominant_shape`, against `expected_shape_primary`. `none` is the time-blind group.
- **Rung** = `rung`, against `expected_rung`.
- **Stance**: `owns_executive` = `self_hosted`, `delegates_to_runtime` = `delegated`, `neither` = `passive`, both `mixed_*` labels = `mixed`.

The clock card passes only if all of these hold:

1. Shape is right for at least 15 of 18.
2. Every group has at least 2 of 3 shapes right.
3. No clockwork repository is called linear, and no linear one clockwork.
4. Rung is right for at least 15 of 18. (Always answering `time-aware` scores 10.)
5. Stance is right for at least 15 of 18.

Every disagreement is read in the source and gets a verdict. A verdict can say the label was wrong, but it does not change the score.

## Part 2: are the facts right?

A random sample with seed 11526, from the frozen engine's production files, at most 5 rows per repository per kind:

| Sample | Size | Question |
|---|---|---|
| scarcity bounds, temporal verbs, dispatch-role sites, wait sites | 40 each | Is what the row says true of that line? |
| function deadline status (`carried`, `dropped`, `absent`) | 40 | Is it true of that function? |
| file blindness grade, files not `unexposed` | 40 | Is the grade right by its own definition? |
| code files graded `unexposed` | 30 | Does the file contain a network, process or queue wait? |

A kind with fewer rows than its size is checked in full. A reader who did not write the rules judges every row as right, wrong or unclear. The author re-judges a random quarter, and the agreement is reported.

- A fact kind **passes** at 90% right or better; unclear counts as wrong.
- The **time-blindness grade** passes only if the exposed-file sample is at least 90% right and at most 3 of the 30 `unexposed` files hold a missed wait.

## Part 3: the AGC budgets

Each of the 6 budgets marked recoverable is found or missed in the bounds rows at its cited lines. Every miss is explained. This part is reported and has no pass mark.

## What happens next

The clock card and the time-blindness grade are hidden from the reports now. Each comes back only if it passes. A fact kind that fails is hidden too, or fixed and tested on repositories that are not in this corpus. **A failed test cannot be passed by fixing the rules and rerunning it on these 18.** The result is published either way.

## Known weaknesses

- **The anchor cannot fail on shape.** `clock_card.py` gives every AGC assembly file a `preemptive` vote for its language alone. Shape is also reported without Apollo.
- The frozen rules were adjusted after looking at curl, redis, okhttp, nats-server, requests, Home Assistant and this repository. None is in the corpus.
- CardDemo and zopeneditor-sample have long been used to develop the mainframe readers, though not these reports.
- Eighteen repositories, three per group, can show that the card fails. They cannot show that it works in general.
- The labels and the rules both come from AI-assisted work in one project.
