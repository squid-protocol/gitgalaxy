# SOP-003 pilot plan (#8863) — DRAFT

Companion to `docs/agents/labelled-sample-protocol.md`. The pilot answers four questions before anyone labels the roughly 2,500 untested cells:

1. Does the SOP-003 score track the parser score where both exist?
2. Does it flag the cells the parser flags (SOP-001 flagged 1 of 26)?
3. What does one cell cost (tokens, wall time, human minutes)?
4. Is the sample size and the labeller agreement floor workable?

Nothing in this plan is run yet. Thresholds are proposals for the two design reviews to confirm.

## 1. The pilot grid

Three languages that already have a parser oracle (Python `ast`; Go and C by tree-sitter) and the twelve families scored in all three, minus
two excluded (below), leaving ten. Parser scores are the committed baseline (2026-11-28), shown as the lower of recall and precision, with
the number of functions the parser saw the construct in:

| Family | python | go | c | Why it is in the pilot |
|---|---|---|---|---|
| `branch` | 99 (1479) | 100 (802) | 100 (1801) | easy, structural: the control cell |
| `short_circuit` | 87 (490) | 100 (235) | 99 (711) | counts operators; python is below 90 |
| `bitwise_ops` | 84 (75) | 100 (128) | 96 (414) | python below 90; operator vs generic-bracket confusion |
| `debug_prints` | 96 (49) | 100 (27) | 95 (43) | small n on the parser side |
| `io` | 80 (72) | 98 (61) | 93 (52) | python is the weakest scored cell here |
| `panics_and_aborts` | 90 (286) | 98 (96) | 97 (29) | the contract has sharp exclusions (`assert`, `return -1`) |
| `regex_execution` | 94 (51) | 93 (44) | 100 (1) | c has one function: tests the thin-sample path |
| `thread_sleeps` | 100 (20) | 89 (167) | 100 (33) | go is below 90 |
| `time_date_logic` | 93 (41) | 100 (12) | **52** (65) | the one clearly bad cell: the detection test |
| `decorators` | 91 (1018) | 100 (151) | 0 (0) | c has no instances: a negatives-only cell |

Excluded: `args` (structural, 100 everywhere, nothing to learn) and `doc` (a comment-stream family with a different labelling story, left
for after the pilot). That is **30 cells**; `decorators` in C has no positives, so it tests the negatives-only path and cannot be scored on
recall, leaving 29 scorable cells.

Cells already below 90 on the parser: python `bitwise_ops` 84, `io` 80, `short_circuit` 87; go `thread_sleeps` 89; c `time_date_logic` 52.
These five are the cells SOP-003 must flag. The rest are the cells it must not flag.

## 2. Design

**Sample per cell (target, adjustable after the cost data):**

- Positives: up to 40, drawn S1 (real functions from the pinned language-crucible corpus the parser cells use) with S2/S3 topping up where the
  corpus has fewer than 40. The mix is recorded per cell.
- Negatives: up to 40, split roughly 15 hard negatives (N1), 10 contract exclusions (N2), 15 plain (N3).
- If the corpus has fewer positives than the target, take all of them and report the smaller n; do not pad with synthetic examples to reach 40
  without saying so.

**Blinding.** Labellers see the function source and the contract sentence, nothing else. They do not see the engine's output, the parser
score, the other labeller, or which cells are the "known bad" ones. Whoever picks the sample does not label it.

**Held-out split.** Python is the development language: its cells are used to settle the prompts, the stratification and the agreement floor.
Then everything is **frozen** and Go and C are run once, unchanged, so the agreement check on 19 cells is out-of-sample. Report both: the
python result (tuned) and the go/c result (frozen). If they differ much, the method was fitted to python.

**Order**

| Step | Work | Output |
|---|---|---|
| P0 | Freeze this plan after the two design reviews; write the runner skeleton and the labels-file format; pick the corpus pins | amendment to the protocol |
| P1 | Python, 10 cells: sample, label (two models), adjudicate, run | python results; first cost numbers; tune and freeze |
| P2 | Go and C, 19 cells, frozen method | out-of-sample results |
| P3 | Compare with the parser (section 3); resolve each disagreement | agreement table; list of parser-oracle vs labelling problems found |
| P4 | Decision: promote to the chart at a provisional grade, change the method, or stop | recorded decision on #8863 |

## 3. Acceptance criteria (proposed)

Computed over the cells that have both a parser score and an SOP-003 score, **excluding** cells either method calls unscorable:

| Check | Threshold | Why |
|---|---|---|
| Rank correlation (Spearman) of SOP-003 score vs parser score | at least 0.7 | the scores must order cells the same way |
| Mean absolute difference | at most 10 points | the numbers must be on the same scale, not just ordered |
| Sensitivity: of the parser-flagged cells (score under 90), the share SOP-003 also scores under 90 | at least 4 of the 5 flagged cells (80%) | the property SOP-001 lacked (1 of 26) |
| False alarms: of the cells the parser scores 90 or above, the share SOP-003 scores under 90 | at most 20% | it must not cry wolf |
| Inter-labeller kappa on S1 labels | median at least 0.7, no scored cell under the floor | the labels must be reproducible |
| Cost per scored cell | recorded, no threshold | priced from data; the rollout decision uses it |

Thresholds are the draft's best guess, not measured anywhere. With only 5 flagged cells the sensitivity check is coarse: the pilot report
states that plainly and gives the count, not just a percentage. The reviewers should challenge these numbers.

The pilot **fails** (do not promote) if sensitivity or correlation misses its threshold. A failed pilot is a useful result: the analysis of
why (which sources, which families, which labeller disagreements) is the deliverable.

## 4. What the pilot does not cover

- No family without a parser. That is the rollout the pilot exists to price; its labelling story for semantic contracts (`telemetry`,
  `llm_api`, ...) differs and is the next plan if the pilot passes.
- No new engine rules. A pilot finding about a rule is filed as an issue on #8863 and not fixed here.
- No chart change until P4. The README chart keeps its current decoy tiers while the pilot runs.

## 5. Cost accounting

Per cell, record: functions sampled, output tokens per labeller (compare on output tokens and estimated cost, not total tokens), wall time,
human minutes for adjudication, and the number of disagreements. Sum per language and per family. The rollout estimate is these per-cell
numbers times the untested cells, with the spread, not an average presented as a point.

## 6. Risks

- **Labellers share the contract's blind spots.** Two models reading the same sentence can both misread it. The two-model pairing plus the
  parser comparison on the pilot cells is the check; the pilot report lists any family where both models and the parser disagree.
- **The parser is also an interpretation.** SOP-003 agreeing with the parser is evidence, not proof, that both are right. A disagreement is
  worth a look in both directions.
- **Small corpora.** `regex_execution` in C has 1 positive function. Those cells are reported with n and left dashed on the chart, not
  scored as if they were measured.
- **Cost.** The protocol is only useful if it is cheap enough to run across the untested cells. If the pilot's cost per cell is too high, the
  fallback is S2/S3 only for syntactic families (exact labels, no models) and S1 labelling only for the semantic ones.

## 7. Review and run

The protocol and this plan go to two independent design reviews (one Claude, one Gemini) before P0, reconciled in a dated amendment on the
protocol page. The run itself goes through the churn experiment lane, which carries its own cost-versus-reward gate; the pilot's P1 cost
numbers feed that gate for the full rollout.
