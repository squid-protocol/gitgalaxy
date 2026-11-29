# SOP-003: Labelled-Sample Quality Score for Keyword Families (#8863) — DRAFT v3

**Protocol ID:** `SOP-003` (proposed version `SOP-003-v1`)  
**Status:** draft. v3 (2026-11-29) incorporates two rounds of independent design review (four reviews), reconciled in Amendments 1 and 2 at the foot of this page.
Nothing is implemented in the engine, baseline or chart. Do not label at scale until the pilot's P0 is complete.  
**Pilot plan:** `docs/agents/labelled-sample-pilot.md`  
**Predecessors:** `SOP-001` (`docs/agents/decoy-testing-protocol.md`), `SOP-002` (`docs/agents/decoy-spec-protocol.md`)  
**Runner:** `tests/tools/family_labelled_runner.py` (scoring core only: per-side estimators, labels hash, Wilson intervals on the effective n, design effect, unmatched cap; no model or engine calls yet)  
**Baseline:** `tests/family_validity_baseline.json`, in a new top-level `labelled` section (section 8)

---

## 1. Why a third tier

A decoy test (SOP-001, SOP-002) asks one question: does a keyword planted in a comment, a string or an identifier cause a false hit? It
never asks whether the family **finds the real construct**. So it cannot be a quality score, and the README chart says so: decoy cells carry
no score colour.

The 2026-11-28 baseline shows how little a decoy pass predicts (numbers recomputed from `tests/family_validity_baseline.json`, strict
unrounded `cell_score < 0.90`):

- 170 SOP-001 cells have a parser score. **29** score under 90% on the parser; **28 of those 29 pass every pass/leak decoy gate** (the
  exception, ruby `bitwise_ops` at 4.3%, leaks the block-comment gate). The string gate is a measurement, not a pass/leak gate, so it is not
  counted. Restricting to cells with at least 10 parser-positive functions (`n_oracle >= SMALL_N`, the chart's own rule) gives 143 cells, 27 under 90%, 26 passing.
- 9 SOP-002 cells have a parser score. **2** score under 90% (jcl `branch` 56.0%, cobol `io` 89.8%); both pass every pass/leak gate.
- "100%" on a decoy cell means "every gate we ran passed" (about 4 gates per cell). It is not a recall or a precision.

A parser can score a family, but only 25 of the 72 families have a parser score in any language (217 scored cells in 19 languages), and no
parser will exist for most of the 73 languages. 2,719 of the 2,936 defined cells have no parser score (1,834 have a decoy test only, 885 have
no test). SOP-003 is the way to get a comparable score where a parser cannot supply one.

## 2. What SOP-003 measures: presence validity

For one `(language, family)` cell, a **labelled sample** is a set of functions, each carrying a **label**: does this function contain the
construct the family's contract (`gitgalaxy/standards/signal_contracts.py`) says it counts?

Run through the real pipeline, the family either fires on the function (count > 0) or not. That gives the same numbers the parser cells use
(`tests/tools/family_oracle.py`):

- **recall** = of the functions labelled *positive*, the share where the family fired
- **precision** = of the functions where the family fired, the share labelled *positive*
- **score** = the lower of the two (the existing `cell_score`); **side** = `R` or `P` (the existing `cell_side`)

**This is presence validity, not count accuracy.** A `branch` rule that misses every `switch` but still fires on any function with one `if` scores
100% here. Downstream gauges consume counts, so for the count-based families (`branch`, `short_circuit`, `bitwise_ops`, `args`, `calls_out`,
`state_mutation`, ...) the protocol adds a separate **count-delta check** (section 4.2) and the score is never described as count accuracy.

**Unit and context.** The unit is the function, and the span is **the whole definition including any nested definitions**, because that is what the
parser oracle counts (`ast.walk` over the function) and a labeller who ignores a nested `def` would disagree with the parser by construction.
Functions that contain a nested definition are reported as their own stratum. The join to the engine is the oracle's: (name, line), trying the `def`
line and then the first decorator's line (a decorated function is reachable by either), after the same path normalisation (`resolve_source`). A
function the engine cannot match is **unmatched**. Unmatched functions are never dropped silently: the unmatched rate is published per sample, both
sides are reported excluding them and treating them as missed, and a sample with more than 5% unmatched leaves the cell unscored. The labeller
input is the function text plus its leading decorators, pragmas and comments, the file's import block or package header, and the enclosing class or
receiver, each with line numbers.

**Function boundaries for languages with no parser.** SOP-003 is built for them, but the engine's own function slicer would then decide
which functions the sample can contain. The pilot uses languages with an independent boundary (Python `ast`, tree-sitter). Before any
parserless rollout, the plan must name an independent method (ctags, fixed windows) and report disagreement with `func_start`.

## 3. Statistics: say what is estimated, and what its interval means

- The target is a **finite corpus score**: recall and precision over the functions of the pinned corpus. Each side is estimated from its own
  simple random sample of that finite population, so its sampling variance is binomial with a finite-population correction. Each cell publishes `n_pos`,
  `n_fired`, the raw counts, the point estimates, and an interval for **each side separately**.
- **The interval** is the two-sided 95% Wilson interval on the Kish effective n (equal to n when there are no weights), with the finite-population
  correction where the sample is a large share of the population. A percentile bootstrap is not used: it collapses to a point at 100% observed.
- **Clustering is reported, not folded into the interval.** Functions in one file, and above all near-duplicate template functions, are not independent
  (181 of the 300 functions in the first python draw came from one repository). Each cell publishes the repository breakdown of its sample and a
  file-level design effect; a design effect above 2 is flagged and the interval is widened by its square root.
- **The score is a display convenience.** It is the lower of the two sides, which is biased low (the minimum of two noisy estimates). Its interval is
  the conservative pair: the minimum of the two lower bounds and the minimum of the two upper bounds. Recall is compared with recall and precision with
  precision wherever a validation is made (section 7).
- Label noise is in neither interval; it is reported as agreement (section 5).
- A **census** is a sample that contains every function of the frame. The recall of a census has no sampling interval (it is the population value
  under the labels), and the cell is marked `census`. The word is used only in that sense.

Lower bound for a perfect result, and for 95% and 90% observed (two-sided 95% Wilson, z = 1.96; a one-sided bound would read higher):

| n | 100% observed | 95% observed | 90% observed |
|---|---|---|---|
| 20 | 84% | 76% | 70% |
| 40 | 91% | 83% | 77% |
| 100 | 96% | 89% | 83% |
| 200 | 98% | 91% | 85% |

A cell drawn at n = 40 and truly at 92% falls below 90% in about one sample in five. Near-threshold cells are coin flips, so no cell is classed good or
bad on a sharp 90% cut (section 7).

## 4. Where labels come from, and the one rule that keeps them honest

**Labels never come from the rule under test, and never from the engine's or the parser's output.** Every sampling frame below is stated with what it
depends on. An **unweighted** sample whose frame is chosen by the engine's firing biases recall up; a design that stratifies by the engine's firing
with known stratum sizes and engine-independent labels is unbiased and is how P (below) works. A frame chosen by the parser makes "agrees with the
parser" a tautology, so no frame depends on the parser's verdicts.

### 4.1 S1: the headline sample (real functions, natural prevalence)

Everything in the headline score comes from real functions of the pinned corpus the parser scored, estimated at the corpus's **natural prevalence**,
the same quantity the parser reports.

**The frame is the parser oracle's own file set:** every file under the crucible's `data/` tree (all subdirectories, not one language's folder)
whose extension the language's oracle accepts, as `family_oracle_sweep.py` scores them. This matters: in the first python draw, 547 of the 4,346
oracle-set functions (12.6%) sat outside `data/python` (in `data/cpp`, `data/embedded_python`, `data/fortran`) and held 24 to 57% of the positives
of several families, so a per-language-folder frame could never reach them. Function identities are (name, line) with the decorator-line alias
(section 2). The frame is hashed (file list) and recorded in the manifest, with the files that do not parse.

| Estimate | Frame and sample | Depends on |
|---|---|---|
| Recall, common constructs | **R1:** a seeded uniform random sample of M functions per language (draft M = 300), labelled for all ten pilot families in one pass, so cost is shared | nothing (not the engine, the parser or any rule) |
| Recall, rarer constructs (fewer than about 15 expected positives in R1) | **R1':** label a larger uniform pool (draft L = 2,000; a census of the frame where the language has no more functions than that) in the same shared pass. **There is no triage screen.** A cell that still expects fewer than 15 positives is **descriptive**: it is reported and kept out of the pass criterion (section 7) | nothing |
| Precision | **P:** a simple random sample of up to 40 functions **where the engine fired** that join to the frame, drawn from the pinned engine commit's output; the unmatched share of fired functions is reported. The same number of non-fired functions is mixed in and labelled for blinding only | the engine's firing, which is correct for precision (it is the denominator) and is hidden from labellers |

**Why no triage.** v2 screened a larger pool with a cheap model and audited 100 triage-negatives. Review showed this cannot work in the cells that
need it: with about 11 positives in a 2,000 pool, auditing 100 negatives and finding none still allows a miss rate near 4%, about 70 hidden positives,
a recall lower bound near 13%; and a triage model of the same family as the labellers shares their misses. Labelling the whole pool for all ten families
costs little more once the shared pass exists, and removes the problem.

**Order of operations.** R1 and R1' are drawn and frozen **before** the engine runs. P can only be drawn after the engine has run (its frame is the
fired functions), so it is drawn from the pinned engine commit's output with a registered seed, and its labels file is hashed after drawing and before
labelling. The optional use of P's non-fired half as an engine-stratified recall sample (with known weights) is not part of the headline.

**Sampling design.** Because the python corpus is dominated by one repository's tests, each sample reports its repository breakdown and the pilot
registers whether R1 is repository-stratified (draft: stratified by repository with allocation proportional to function count, so the estimate is
unchanged and the design effect is visible).

### 4.2 S2 and S3: form coverage, reported separately, never pooled

S2 (metamorphic edits of real functions) and S3 (minimal snippets for each form the language documents) are useful for rare constructs the
corpus never contains and for exact negatives. They are **not part of the headline score and are not in its interval**. They produce a
separate **form-coverage checklist** for the cell: one line per documented form, pass or fail.

- **Authoring.** Insertion and snippet lists are written from the cited language specification and standard-library documentation by an author
  who has not read `gitgalaxy/standards/language_standards/languages/<lang>.py`, with the source URL beside each form.
- **S2 edits are not exact by construction.** Deleting one construct leaves a positive if the function has a second; inserting one does not
  test detection if the function already fires. The host function is therefore labelled before and after, or the edit is verified by a
  count-delta check.
- **Count-delta checks (count-based families).** Insert one instance into a function and require the engine's count to rise by exactly 1;
  delete one and require it to fall by 1. This tests count fidelity per form without asking a model to count 30 branches.
- **Spot-check.** At least 20 S2 edits per language are checked by a person; the acceptance rate is reported.

### 4.3 Adversarial negatives: pass/fail checks, not part of precision

The look-alikes (a keyword in a comment, a string or an identifier) and the contract exclusions (`assert`, `return -1`, `.exit()`; the rulings
table in `docs/agents/family-validity-checklist.md`) are run as a separate **robustness checklist** with a pass or fail per case. They are
**not pooled into precision**, because pooling a balanced set of hard negatives gives precision that no real corpus has (a family whose real
precision is 80% reads above 99% on a few plain negatives). A keyword inside a string literal counts today by design (#2535, 87% of decoy
cells): those cases are reported as the known string behaviour and are excluded from pass or fail, so they cannot turn every cell into a false
alarm.

## 5. Labelling procedure

1. **Freeze the contract and the prompt.** The prompt quotes the contract sentence of each family in the pass, verbatim from `signal_contracts.py`,
   and nothing else about them. R1 labels ten families in one pass, so the ten sentences appear together; that multi-family prompt is part of the
   frozen, versioned design, and a check on a subsample confirms single-family and multi-family labels agree (the families can otherwise anchor on each
   other: `branch` and `short_circuit`, `io` and `debug_prints`). Labellers are **not** given `docs/family_oracle_readings.md`. Each cell records
   the contract's status (`declared` or `stated`; none is `draft`, so v1's draft gate is dropped) and results are reported separately for the two.
2. **Labellers cannot read the answers.** Labellers run with **no tools and no filesystem access**: prompt in, JSON out, started from a directory
   outside the repository. (The repository holds the oracle, the rules, the baseline and the expected-verdict file, so a labeller with file access
   could read the answers.) The exact invocation is logged in the labels header.
3. **Draw, then label.** The sample is drawn and written to a labels file before labelling. Items from every stratum, source and family are shuffled
   into one stream. **P items are presented in the same multi-family format and interleaved with R1 items**, so the format and the base rate do not
   cue the model.
4. **Two independent labellers** of different model families (Claude and Gemini via `agy`), each blind to the engine's output, the parser score and
   the other labeller. They share training data and the sentence, so agreement is consistency, not truth (step 6).
5. **Adjudication.** Each disagreement goes to a third pass by a model instance that is blind to the engine and parser output and to who said what.
   The adjudicator's model family is recorded (it biases ties toward its own family, which the audit measures).
6. **Human audit** (blind to who said what; the owner's time is the scarce input, so the sizes are fixed and the audit is automated and registered):
   - **Disagreements:** a registered seed and rule draw 40 per language from the disagreement set, **after** that set exists (the set cannot be drawn
     before the comparison is made); where there are fewer than 40, all are audited.
   - **Agreements:** correlated error lives here, and 10 random agreements cannot see a 3% error. The audit takes about 100 agreed items per language,
     stratified by label: every agreed positive in rare cells (they are few) and a random sample of agreed labels on P's fired items (where precision
     depends on them).
   - **Repeat pass:** one labeller repeats 10% of items, oversampling positives.
7. **Agreement.** Report raw agreement, positive-class agreement (or PABAK) and Gwet's AC1, with intervals, per stratum. Cohen's kappa is reported but is
   unstable on skewed marginals; AC1 is near 1 at 1% prevalence even when positive agreement is poor, so rare cells use positive-class agreement. A
   cell below the registered floor is a **contract question** (filed on #8863, left unscored).
8. **Freeze.** The labels file is hashed (items, **raw per-labeller labels**, the adjudicator's identity and family, the stratum, the seed, the contract
   text, the prompt version, the engine commit, the corpus commit, the parser baseline hash) **before** any comparison with the parser. A disagreement
   resolution is written to a separate column and never edits a frozen label. Labels created after the freeze (P draws, mutant arm, audits) use the
   frozen prompt version and go into new hashed files. The agreement floor and the rule for leaving a cell unscored are frozen before the held-out run, not
   adjusted to its results.
9. **Tuning.** Prompt tuning happens on a python slice held out from scoring, is capped at **three iterations**, and is judged against the human audit
   (not only inter-labeller agreement, which a mechanical keyword reading would maximise and which would drift the labels toward the rule). Agreement
   before and after each iteration is reported, and every prompt version is logged.

## 6. Scope

- **In scope:** every code-stream family in a language where the cell has a defined rule. Families SOP-001 excluded because a comment decoy is
  meaningless for them (comment-stream and structural families) get their own labelled sets.
- **Not an engine fix.** A finding about a rule is filed as an issue on #8863; SOP-003 only measures.
- **Order of work** is in the pilot plan only, so it cannot drift between the two pages.

## 7. Validation: does the score reproduce the parser where one exists?

SOP-003 is trusted where there is no parser only if it agrees with the parser where there is one. 217 cells currently have a parser score (that is
the parser-scored total, across 19 languages; 179 of them also have a decoy test). A parser flag does not mean the family is bad (the checklist says a
low parser score is often the oracle reading the contract too broadly or narrowly), so the validation is built so that **a perfect contract-faithful
method passes and an uninformative one fails**:

1. **Root cause before labelling.** Every flagged parser cell is classified and the expected verdict written down first
   (`docs/agents/sop003-flagged-cells-rootcause.md`). Cells whose cause is an oracle reading (class a or c) are scored separately and are not
   expected to match the parser.
2. **Paired comparison on the same functions.** The parser oracle is run on the exact functions sampled in R1/R1' and P, and each side is compared:
   SOP-003's recall against the oracle's recall **on the same sample**, and likewise precision (never min against min). Sampling noise cancels. The
   function-level disagreements are the raw material for the audit.
3. **Blinded audit of the disagreements** (section 5, step 6): a blind adjudicator and the human audit decide who is right on each audited
   disagreement against the contract, and each method's error rate is reported.
4. **Whole-corpus coverage is secondary.** Whether each side's interval covers the parser's whole-corpus value checks the sampling machinery; where
   the two differ because the oracle reads the contract differently, the audit (not the interval) decides.
5. **Trivial baselines are reported, not used as a gate.** The constant median (taken from the development language, not from the held-out targets),
   and the SOP-001 gate share, each as a predictor of the parser score, with a paired bootstrap interval on the difference in mean absolute
   difference, cells grouped by language. A constant already scores about 3.5 points on the held-out cells, and a noise-free perfect labeller about 2,
   so a 2% labelling error erases the margin: this comparison cannot be a pass gate, and the pilot says so. There is no good keyword-grep baseline:
   for the callee-list families a documented-name grep is almost the oracle itself.

The pass criterion, the mutant arm and the decision table are in the pilot plan. Sharp cuts at 90% are not used.

## 8. Baseline and runner (proposed)

SOP-003 results go in a new top-level `labelled` section, not `decoys` (the decoy schema is comment and string gates; this is a different
measurement). The values below are **illustrative placeholders, not results**:

```json
"labelled": {
  "python": {
    "example_family": {
      "protocol": "SOP-003-v1",
      "tp_recall": 38, "n_pos": 40,
      "tp_precision": 33, "n_fired": 40,
      "recall": 0.95, "recall_lo95_wilson": 0.83,
      "precision": 0.825, "precision_lo95_wilson": 0.68,
      "interval": "Wilson on the Kish effective n, 95%; design_effect_recall and the repository breakdown are reported beside it",
      "n_eff_recall": 40, "design_effect_recall": 1.3,
      "census": false, "unmatched": 2, "unmatched_rate": 0.02,
      "agreement": {"raw": 0.9, "kappa": 0.7, "ac1": 0.85},
      "contract_status": "declared",
      "strata": {"R1": {"n_pos": 25}, "R1_prime": {"n_pos": 15}, "P": {"n_fired": 40}},
      "checklists": {"forms": "12/13", "robustness": "9/10", "count_delta": "n/a"},
      "corpus": "language-crucible v1.9.0 (commit <sha>)", "engine_commit": "<sha>",
      "prompt_version": "v3", "labels_sha": "<hash of labels, contract text, prompt version, commits>"
    }
  }
}
```

The labels files live in `tests/sop003_labels/` and are committed (they are the evidence; `.gitignore` whitelists `docs/agents/sop003-*.json` and
`tests/sop003_labels/*.json`, because it otherwise excludes every `*.json`). Recall and precision come from separate labels files (the recall sample
and the precision sample), and the runner refuses to score a cell whose labels hash differs from the recorded one. `cell_state()` in `family_validity_chart.py` would give a cell's state in this order: a parser score, then
`labelled`, then a decoy row; none of that is implemented.

## 9. Chart integration

**No change to the README chart until the pilot's decision step passes.** There is no provisional grade. If it passes, SOP-003 cells are
registered in `DECOY_TIERS` (or a new tier table) at a grade set by the pilot's evidence, and a cell with a filed, unfixed engine leak (an
`xfail(strict=True)` test) is capped below the top colour bin whatever its score. A cell measured at n = 40 does not take the parser bin
colour unless the lower end of its interval is in that bin, or it is visibly marked as sampled rather than full-corpus.

## 10. Limits

- A labelled sample is one corpus per language and a reading of the contract, like the parser cells. It is not ground truth beyond that.
- Model labels carry model bias. Two models, the human audit and the repeat pass reduce it; they do not remove it.
- The score measures the family against its contract. A wrong or vague contract is outside what SOP-003 can fix; 56 of the 72 contracts are
  `declared` rather than `stated`, so that risk is real.
- The pilot's languages (Python, Go, C and a few others) are the ones models read best. A pass says little about COBOL, JCL, HLASM or REXX; the pilot
  plan includes an oracle-backed arm for the languages that have one (JCL, COBOL, HLASM) before any rollout there.
- It costs money. P1's first job is to measure cost per cell (output tokens and wall time), so the rollout is priced from data.

## 11. Open questions (for the next review round)

1. Sample sizes (M, L, the 40 fired functions) are drafts; the pilot's variance estimates set them.
2. The agreement floor and the human-audit sizes are drafts; they are frozen before the held-out run.
3. Whether a per-language independent function-boundary method is a precondition for the parserless rollout or a later phase.
4. How the chart should show a sampled cell next to a full-corpus parser cell.
5. Whether R1 should be repository-stratified in every language, or only where one repository dominates.

---

## Amendment 1 (2026-11-29): reconciliation of two independent design reviews

Two reviews of v1, run independently (Claude: a fresh read-only agent; Gemini 4 Neon via `agy`, read-only plan mode), neither seeing the other.
Both verdicts: **redesign the validation design, then proceed.** Where they agreed:

| Finding | Both | Change in v2 |
|---|---|---|
| Precision from a balanced 40/40 stratified sample is not the parser's precision (natural prevalence) | yes | Phase P samples fired functions at natural prevalence; adversarial negatives leave precision (sections 4.1, 4.3) |
| No sampling frame for positives that avoids engine, parser and rule vocabulary | yes | R1 uniform sample, R2 two-phase with audited complement, each frame lists its dependencies (4.1) |
| Pooling S1, S2 and S3 breaks the interval and the meaning | yes | S2/S3 are a separate checklist (4.2) |
| The pass thresholds are unreachable by a perfect method, or passed by a constant guess | yes | Replaced; see the pilot plan |
| Tuning on the parser contaminates labels | yes | Prompt tuning uses inter-labeller agreement only; labels frozen before comparison (5.7) |
| Labellers are not independent; kappa unstable | yes | Human audit, AC1, floor only with 10 positives (5.4, 5.5) |
| "Agrees with the parser" is not correctness; the pilot covers no semantic family | yes | Root-cause classification, blind audit, trivial baselines, oracle-backed legacy arm (7) |
| Numbers wrong in v1 | yes | Corrected in this page and the pilot plan (below) |

Reviewer-specific findings adopted: **Gemini** found that five held-out Go and C cells were scored on unpinned repos (prometheus, redis), that
presence hides count errors (so: count-delta checks), that parserless languages need an independent function slicer, that the parser oracle's
callee lists disagree with some contracts (so: do not hand labellers the oracle's readings, and tune to inter-labeller agreement only), and that no
contract is `draft` (confirmed: 56 `declared`, 16 `stated`, 0 `draft`). **Claude** found that the root cause of each flagged cell must be classified
before labelling, that trivial baselines must be added, that near-threshold cells are coin flips (so: no sharp 90% cut), and that unmatched functions
must be capped. Where they differed in degree (Gemini stricter on the third-model adjudicator, Claude on the audit design), v2 takes both: a blind
third pass plus a fixed human audit.

Numbers corrected in v1 (checked against `tests/family_validity_baseline.json`): the "25 of 26" claim holds only with the 10-function filter and
is restated as 28 of 29 (unfiltered) with both versions shown; python `panics_and_aborts` is 89.9% (so six pilot cells were under 90 in v1's
grid, not five); python `io` is 79.7%; SOP-002 has two low-scoring parser cells, not one; "217 cells have both" is wrong (217 is the parser-scored
total; 179 also have a decoy test); the cells without a parser score are 2,719, not "about 2,500"; the JSON example in v1 was arithmetically
impossible and is now marked illustrative with consistent counts; the Wilson table now states its convention and shows realistic observed rates.


## Amendment 2 (2026-11-29): reconciliation of round-2 reviews of v2

Two further independent reviews of v2: a Claude reviewer (Sonnet) and a second Claude reviewer on a different model (Opus). A planned Gemini
round-2 review did not run (its quota was exhausted at launch), so round 2 has **no Gemini review**; this is a weaker independence than round 1 and
is noted so it is not mistaken for one. Verdicts: "redesign the validation design, then proceed" and "proceed after changes".

| Round-2 finding | Both | Change in v3 |
|---|---|---|
| The R1 frame was not the parser's frame: the draw covered only `data/python`, the oracle scores every `.py` under `data/` (4,346 functions against the engine's 4,341; 547 functions, 12.6%, outside `data/python`, holding 24 to 57% of several families' positives). The "4,341 against 3,799" gap was a file-frame mismatch, not a function-slicing problem | yes | Frame is the oracle's file set, hashed (4.1); the draw tool rewritten and its tests extended |
| The join key must try the decorator line (1,002 of 3,799 python defs in the old frame are decorated) and the oracle's path normalisation | yes | Identities carry `alias_start`; the runner's join tries both lines (2, runner) |
| Nested definitions: v2 labelled the enclosing body only, the oracle counts the whole span | yes | Label the whole span; nested-def functions are their own stratum (2) |
| R2's triage and its 100-negative audit cannot bound rare-cell recall; the triage model shares the labellers' misses | yes | No triage; label the whole pool in the shared pass; cells still under 15 expected positives are descriptive and outside the pass criterion (4.1) |
| Criterion A: a perfect method fails it (percentile intervals collapse at the boundary; the oracle's own reading error), an uninformative constant interval passes it; the score interval was undefined | yes | Replaced by a paired comparison on the same functions plus the blind audit; Wilson on the effective n; per-side comparison; the score's interval is defined (3, 7, pilot 3.1) |
| Criterion B: the constant baseline is hard to beat even for a perfect labeller (about 2 against 3.5 points), the SOP-001 baseline is a straw man, a keyword grep is undefined | yes | B is reported, not a gate (7.5) |
| Cluster bootstrap by file is the wrong interval for a finite corpus; template duplication (181 of 300 from one repository) is the real clustering | yes | Finite-population Wilson; repository breakdown and a design effect reported; repository-stratified draw registered (3, 4.1) |
| Mutant arm: detection depends on the sample, 10-point bar is a coin flip, cells unnamed | yes | Mutants built from the sample, 20-point drops, cells chosen by rule before labelling, false-alarm mutants added (pilot 3.4) |
| The human audit cannot estimate correlated error (10 agreements); disagreements cannot be drawn before the comparison | yes | About 100 agreements stratified by label; registered seed and rule after the set exists (5.6) |
| Decision table: the rerun reuses the held-out set; no row for false alarms; unscored cells enter A as failures | yes | Fixed (pilot 3.5) |
| The labellers can read the answers (the expected-verdict file, the oracle and rules sit in the repository) | Opus | Labellers run tool-less from outside the repository (5.2) |
| The runner pooled both samples into one estimator | Opus | Rewritten: recall from the recall sample, precision from fired items of the precision sample, weighted estimators, conservative score interval |
| The manifest and sample files were never committed: `.gitignore` excludes `*.json` | Opus | Whitelisted; committed (8) |
| The pins were not real: the manifest's `engine_commit` was a docs commit on the branch; the crucible commit was not recorded | Opus | The manifest records `origin/main`, the crucible pin file hash and tag; the real pin is frozen after the parser re-score (pilot P0b) |
| Tuning on inter-labeller agreement drifts labels toward the rule | Opus | Tune on a held-out python slice against the human audit, capped at three iterations (5.9) |

Numbers corrected: "142 cells, 26 under 90%, 25 passing" used `n_family >= 10`; the stated definition (`n_oracle >= 10`) gives 143, 27 and 26;
"a constant 98% scores about 5 points" is 3.5 points on the held-out cells (3.4 for the median), 4.2 on all 51 cells and 7.2 on python;
java `io` and `regex_execution` are also no-instances cells; the manifest's `<0.90` flag uses the baseline's stored 3-decimal values. Checked and correct in
both reviews: the Wilson table, 170 cells and 28 of 29, 9 SOP-002 cells with 2 under 90, 217 parser cells in 19 languages and 25 families, 179 with a
decoy test, 2,719 without a parser score, 56 declared and 16 stated contracts, the 10 + 41 grid, the flagged cells and the nine unpinned exclusions.
