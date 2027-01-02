---
description: "Keyword depth (#12170): the plan for the cell ledger, the V0-V6 ladder, the matrix and the waves, with the owner's rulings of 2026-12-26."
---
# Keyword depth: the plan, the ledger and the matrix (#12170)

**As built** (the rest of this page is the plan as approved; where they differ, this block wins):

- The ledger is `tests/extraction/keyword_depth/ledger/<family>.json`, one per family, written by `python tests/tools/keyword_depth.py ledger ...`
  (code: `tests/tools/keyword_depth_ledger.py`). It holds only what a person decides: the child issue, the date the taxonomy was
  fixed, rounds with first-look scores, and per-cell attestations (`inventory`, `review`, `locked`). Cells, form rows and levels are
  **derived** from the registry and `cases.json` on every run, so they cannot go stale; form rows are rendered, not stored.
- `V0` means the language has a rule for the family. A language with no rule has no cell (it shows `-`), so it is not in any count.
- Families are the 44 `site` contracts plus `test_skip` (an annotation contract that rounds 1 and 2 measured): 45 families, 1,792 cells
  on 2026-12-26. Wave 2 is the ten CICS-estate languages in `ledger/waves.json`.
- Pages (`matrix.md`, `log.md`, `families/<family>.md`) are rendered from the ledger and published to
  [the `generated` branch](https://github.com/squid-protocol/gitgalaxy/tree/generated/docs/keyword_depth), never committed
  (#12802). `ledger audit` runs in `tests/tools/test_keyword_depth_ledger.py`, so CI fails on an incomplete attestation or a
  family added without a ledger file (fix with `ledger init`).
- The 84 measured cells show as `V4~`: they have a first and a hidden set but no taxonomy or authority inventory yet, so their unbroken
  level is V0. The first V1 and V2 work is to fix each family's groups and inventory its vocabulary.

---


Written 2026-12-26 (US Eastern evening). A proposal for the owner to rule on. Nothing here has been created on GitHub or pushed.

## Why the checklist in #12170 is not enough

It is one flat list of lines, ticked by hand. It cannot answer "which cells have we not looked at", it cannot hold a score history, and it
records no vocabulary: only misses. The goal is different: for each family in each language, a full and consistent
vocabulary of the forms the contract names, with proof of how we know it is full.

## How big it is (counted from `v6` on 2026-12-26)

- 79 language definitions; 44 `site` contracts in `signal_contracts.py` (72 contracts in all; 16 `stated`, 56 `declared`).
- **1,756 cells** are populated (a language that has a rule for a family). That is the denominator, and the tool must compute it
  from the registry, never keep it by hand. About 38 of the 44 are keyword-style families; the rest (`calls_out`, `branch`,
  `short_circuit`, ...) have their own contract docs.
- Measured so far: 7 families x 12 languages = **84 cells, about 5%**. Round 1 + 2 took one day for those 84.
- At that pace the 12 core languages x the other ~31-37 families (about 370-440 cells) are roughly 4-6 working days. The other 67 languages
  are weeks, and the no-tree-sitter ones (mainframe, assembly) need a different method. Treat these as guesses until wave 1 gives a real rate.

## The unit of tracking: a form, not a cell

A cell is only done when every form in its vocabulary is accounted for. So the ledger has two levels.

1. **Group taxonomy, written once per family, language-neutral.** The existing cases already carry a `group` (cleanup:
   `teardown_region`, `close`, `delete_external`, ...). Fix the groups from the contract before any language is measured.
   Every language must then answer every group: *has forms*, *not applicable (reason)* or *gap*. This is what makes the vocabularies
   consistent across languages: a hole is visible as an unanswered group, not as a missing test.
2. **Form rows.** One row per form: family, language, group, form, source (`keyword` | `stdlib` | `library:<name>`), authority
   (doc page that names it), status (`counted` | `missed` | `ruled-out: <ruling>` | `xfail: <issue>`), test id. Expect ~10 per
   cell, so ~17k rows at full scale. They come from the cases files we already write; the ledger only indexes them.

## The cell ladder (levels, never "proven")

Report counts at each level, as in the evidence-levels rule.

| Level | Meaning |
|---|---|
| V0 | no contract, or no rule for this language |
| V1 | contract stated; group taxonomy fixed; rulings for the edge cases written |
| V2 | vocabulary inventoried from an authority (stdlib index, official docs, one or two ruled libraries), not only from the model's memory |
| V3 | blind first set scored; misses and false hits listed |
| V4 | rules frozen, hidden set looked at once; **that first look is the quoted score**; commit sha and hidden-file hash recorded |
| V5 | added/dropped lines on real repos read; one independent reviewer; golden movement by language read |
| V6 | locked: every remaining miss is a strict xfail with an issue or a written reason; precision (lookalikes) recorded too |

A cell with recall but no lookalike check does not pass V3. Shall a family be allowed to move its contract from `declared` to
`stated` only when its core-language cells reach V5? (Owner decision 2.)

## Where it lives

- **Source of truth: a ledger in the repo**, `tests/extraction/keyword_depth/ledger/<family>.json` (one file per family, so waves
  do not conflict), written by `tests/tools/keyword_depth.py` (extend the tool from #12179). Rows: cell state, per-round scores
  (kind first/hidden, n/N, false hits, date, model id, brief hash, frozen-rules sha, hidden-set sha256), form rows, links to the
  rulings and PRs.
- **Rendered pages, never hand-edited** (same pattern as `docs/signal_contracts.md` and `--render`):
  - `docs/keyword_depth/matrix.md`: families down, languages across, one level per cell, counts at each level at the top.
  - `docs/keyword_depth/<family>.md`: contract, groups, rulings, the vocabulary table per language, score history, open gaps.
- **Audit in CI** (`keyword_depth.py --audit`): fails when the ledger is stale against the registry (new language or family without
  rows), a cell claims V4+ with no score record, a hidden set has no hash from before its look, or an xfail is not in the ledger.
- **GitHub**: one milestone ("Keyword depth", a subject milestone like the others); #12170 becomes the epic whose body is a generated
  summary (counts per level, per family), not a checklist; **one child issue per family**, for its rulings and wave PRs. No per-cell
  issues (1,756 is noise). This replaces the line-per-cell checklist; the old checklist stays as history.
- **Rulings** stay where they are: `signal_contracts.py` `rulings`, each linked from the ledger so a form says which ruling excludes it.

## How a family wave runs (the repeatable routine)

1. Fix the contract and group taxonomy; ask the owner the edge-case questions up front (diamond, mocks, channel send were all
   asked late and cost a second round).
2. V2 inventory per language: list the stdlib/library functions an authority names for each group. Blind model writes cases from
   the contract; the inventory is the cross-check. Disagreement between the two is the finding.
3. V3 score, fix rules, freeze. 4. V4 hidden look, once; log it. 5. V5 repo-diff reading and independent review. 6. Render pages, tick the level.

Vocabulary taken from documentation is facts, cited, never copied code (third-party IP rule).

## Order

- **Wave 1: the 12 core languages** (python, javascript, java, go, rust, csharp, cpp, ruby, php, kotlin, swift, c) across the rest of
  the families, ranked by how much each signal feeds the scores. Next up as ruled: `serialization_parsing`, `telemetry`.
- **Wave 2: the next ~20 languages** by corpus weight (owner picks the list).
- **Wave 3: the long tail**, including no-tree-sitter languages, which join on traps plus the 30-day window (literal-shield policy).
- Churn may do V1-V3 work (inventories, cases, scoring) as a lane; **any rule change is new content and needs the owner's ruling
  first**, as today.

## Documentation of thoroughness

- Per round, one append-only row in `docs/keyword_depth/log.md`: date, family, languages, who wrote the cases (model id), brief
  link, frozen sha, hidden hash, first-look score, reviewer, PR. This is the audit trail for "how thorough was this".
- Daily entry in the engineering journal (`~/Documents/engineering-journal-keyword-depth.txt`), plain language.
- A method paper later, if wanted: the ladder, the blind/hidden protocol and the score table are already the skeleton.

## Weak points to name

- One model (Neon) writing the cases bounds vocabulary by its knowledge: hence the V2 inventory from an authority and the second
  reviewer. A second blind model on the high-weight families would be a cheap extra check.
- Each hidden set is spent after its look; another round needs a new one.
- Cases are the most common forms, not weighted by frequency. Mining the corpus DB for forms that actually occur near each signal
  could rank groups by real use. Offered, not started.

## Owner decisions needed

1. Ledger in the gitgalaxy repo as proposed (vs a separate repo)?
2. May `declared` -> `stated` be tied to V5 on the core languages?
3. Wave 2 language list.
4. Per-family child issues and one new milestone: yes or no?
5. Do we count the ~6 non-keyword site contracts in this matrix, or leave them to their own contract docs?

## First steps if approved (all in the repo, in order)

1. After #12179 and #12178 land: add `--ledger-init` to the tool (enumerate families x languages from the registry; import the 84 measured
   cells from the existing cases and `scored.json` files with their round scores).
2. Render `matrix.md`, add the CI audit.
3. Create the milestone and child issues; turn #12170's body into the generated summary.
4. Start wave 1 with `serialization_parsing`.

---

## Owner rulings, 2026-12-26 (all five approved as proposed)

1. Ledger lives in the gitgalaxy repo. 2. `declared` -> `stated` only when the core-language cells reach V5. 3. Wave 2 = the CICS-estate
languages: cobol, pli, hlasm, jcl, bms, csd, rexx, clist, db2_sql, easytrieve (assembly was not named; ask before adding it). 4. Milestone and
per-family child issues: yes. 5. Non-keyword site contracts count too.

**Done on GitHub:** milestone #50 "Vocabulary Depth"; child issues #12183-#12226 (one per site family, in rank order, rank also in each body);
#12170 moved into the milestone, labelled `epic`, with a tracking section on top (the old checklist is kept below it as history).

## Ranking

Order = breadth (languages with a rule for the family), ties by name; it is the order of the issue numbers. Tiers: A = 50+ languages (24
families: branch ... ui_framework), B = 30-49 (8 families: comprehensions ... auth_middleware), C = under 15 (12 specialist families, where
the language list is the work). The 7 measured families keep their rank and show their scores. Not yet a weighted rank: mining the corpus DB for
how often each family fires would sharpen it. Offered, not done. Wave order inside a family: core 12, then CICS estate, then the rest.

## The independent test writer

The blind case writer is a role, not a model. Contract: it sees only the contract sentence, the owner rulings and the group taxonomy; it reads no
repo code; it writes per language up to 10 real-code forms plus 3 lookalikes, each with group, form, source and the authority that names it.
- Default writer: Gemini (`agy`, model `gemini-4-neon-high`), as in rounds 1 and 2. When Gemini quota is out, wait (standing rule), unless
  the owner says otherwise.
- Fallback writer: an Opus session in a fresh subagent given only the same brief and no repo access. Allowed when tokens are limited. Because the
  writer is a different model, **the ledger records the writer's model id on every round**, and a family should not mix writers between its
  first set and its hidden set (a hidden set from a different model is a bonus independence check, not a replacement).
- The hidden set is always written by a different session from the one that fixes the rules.

## Path to churn

Stages, each only after the one before is boring:
1. Ledger tool + audit land; waves are run by hand-started sessions (this week).
2. Churn takes V1-V3 work as a lane: inventory, brief, blind set, scoring, ledger rows. Output is data and a draft PR; **no rule edits**.
3. Rule fixes stay behind the owner's rulings (new content), then V4 hidden look by a separate churn job; report only the first look.
4. Churn picks "next lowest-level cell in rank order" from the ledger itself, one in-flight family per lane (focus rules apply).
Prerequisite for all of it: the ledger is the single place that knows what is next, so no step needs a person to pick.
