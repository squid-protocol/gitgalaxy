# SOP-003: Labelled-Sample Quality Score for Keyword Families (#8863) — DRAFT v2

**Protocol ID:** `SOP-003` (proposed version `SOP-003-v1`)  
**Status:** draft. v2 (2026-11-29) incorporates two independent design reviews, reconciled in the amendment at the foot of this page.
Nothing is implemented in the engine, baseline or chart. Do not label at scale until the pilot's P0 is complete.  
**Pilot plan:** `docs/agents/labelled-sample-pilot.md`  
**Predecessors:** `SOP-001` (`docs/agents/decoy-testing-protocol.md`), `SOP-002` (`docs/agents/decoy-spec-protocol.md`)  
**Runner:** `tests/tools/family_labelled_runner.py` (scoring core only: labels hash, confusion, Wilson and cluster-bootstrap intervals, unmatched cap; no model or engine calls yet)  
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
  counted. Restricting to cells where the parser saw at least 10 functions (`SMALL_N`) gives 142 cells, 26 under 90%, 25 passing.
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

**Unit and context.** The unit and the join key are the parser path's: the engine's function unit, keyed by file and start line, as in
`family_oracle.py`. A function the engine cannot match to a label is **unmatched**. Unmatched functions are never dropped silently: the
unmatched rate is published per cell, and a cell with more than 5% unmatched is unscored. The labeller input is the function text **plus** its
leading decorators, pragmas and comments, the file's import block or package header, and the enclosing class or receiver, each with line
numbers (a bare function body cannot distinguish `re.match` from a local `match`, or a `//go:` pragma from nothing). A nested function inside
a function is labelled on the enclosing function's own body only, matching how the engine's unit is cut.

**Function boundaries for languages with no parser.** SOP-003 is built for them, but the engine's own function slicer would then decide
which functions the sample can contain. The pilot uses languages with an independent boundary (Python `ast`, tree-sitter). Before any
parserless rollout, the plan must name an independent method (ctags, fixed windows) and report disagreement with `func_start`.

## 3. Statistics: say what is estimated, and what its interval means

- Every cell publishes `n_pos`, `n_fired`, the raw counts (`tp`, `fp`, `fn`, `tn`), the **point score**, and an interval for each of recall
  and precision (95%, two-sided, Wilson, z = 1.96), with the per-stratum breakdown (section 4).
- The Wilson interval assumes independent draws. Functions cluster by file and repository, so the **published interval is a cluster
  bootstrap over files**; the Wilson value is quoted only as the best case. Label noise is not in either interval and is reported separately
  (agreement, section 5).
- The score is the minimum of two noisy estimates, which is biased low. The cell reports both sides and their intervals, and the "score" is a
  display convenience, not the estimand.
- Where the corpus has no more than the target number of positives, the sample is a **census** (every positive is taken) and the interval
  on recall does not apply; the cell is marked `census`.

Lower bound for a perfect result, and for 95% and 90% observed (two-sided 95% Wilson, z = 1.96; a one-sided bound would read higher):

| n | 100% observed | 95% observed | 90% observed |
|---|---|---|---|
| 20 | 84% | 76% | 70% |
| 40 | 91% | 83% | 77% |
| 100 | 96% | 89% | 83% |
| 200 | 98% | 91% | 85% |

A cell drawn at n = 40 and truly at 92% falls below 90% in about one sample in five. Near-threshold cells are coin flips, so no cell is
classed good or bad on a sharp 90% cut (section 7).

## 4. Where labels come from, and the one rule that keeps them honest

**Labels never come from the rule under test, the engine's output, or the parser's output.** Every sampling frame below is stated with what it
depends on, because a frame that depends on the engine biases recall up, and a frame that depends on the parser makes "agrees with the
parser" a tautology.

### 4.1 S1: the headline sample (real functions, natural prevalence)

Everything in the headline score comes from real functions in the pinned corpus the parser cell scored (the same corpus and commit, which the P0
manifest records per cell), drawn as follows. The score is estimated at the **corpus's natural prevalence**, the same quantity the parser
reports.

| Estimate | Frame | Depends on |
|---|---|---|
| Recall, common constructs | **Phase R1:** a seeded uniform random sample of M functions per language (draft M = 300), labelled for every pilot family at once, so the cost is shared across about ten families | nothing (neither engine, parser nor rule) |
| Recall, rare constructs (fewer than about 15 positives in R1) | **Phase R2, two-phase:** screen a larger uniform random pool (draft L = 2,000) with a cheap high-recall triage ("could this function contain X?"), fully label every triage-positive, and also label a random sample (draft 100) of the triage-negatives to estimate what the triage missed; recall is stratum-weighted | a rule-independent triage prompt, audited by the complement sample |
| Precision | **Phase P:** a simple random sample of up to 40 functions **where the engine fired**, mixed blind with the same number of functions where it did not, so labellers never know which is which; precision = share of fired functions labelled positive | the engine's firing, which is correct for precision (it is the denominator) and is hidden from labellers |

The triage prompt in R2 is written from the contract sentence and the language's documented API, not from the rule's regex, keyword list or
`keyword-rosetta` menus. If the triage-negative audit finds positives, the miss rate is reported and widens the recall interval.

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

1. **Freeze the contract and the prompt.** The labeller prompt quotes the family's contract sentence from `signal_contracts.py` verbatim and
   nothing else about the family. Labellers are **not** given `docs/family_oracle_readings.md` (it records the parser's reading and would leak
   it). Each cell records the contract's status (`declared`: no rule-contract page; `stated`: one exists; none is `draft`, so the draft gate
   of v1 is dropped) and results are reported separately for the two. The prompt text has a version; every tuning change is logged.
2. **Draw, then label.** The sample is drawn and written to a labels file before the engine runs on it. Items from every stratum, source
   and family are shuffled into one stream, with the stratum, the source and the family's other cells hidden, so labellers cannot tell a synthetic edit
   from a real function or an adversarial case from a plain one.
3. **Two independent labellers**, different model families (Claude and Gemini via `agy`), each blind to the engine's output, the parser score
   and the other labeller. They share training data and the same sentence, so their agreement is consistency, not truth (see step 5).
4. **Adjudication.** Each disagreement goes to a third pass that is blind to the engine and parser output. Because a third model biases the
   tie-break toward its own family, **a fixed random sample of 30 disagreements and 10 agreements per language is also labelled by a person**, blind to
   who said what, to estimate the adjudicator's error and the labellers' correlated error. A person's time is the scarce input, so this is a
   fixed audit, not a review of everything.
5. **Agreement.** Report raw agreement, Cohen's kappa and Gwet's AC1 with confidence intervals, per stratum. A kappa gate applies only when a
   stratum has at least 10 positives (kappa is undefined or unstable on skewed or empty marginals). A cell below the agreed floor is a
   **contract question**, not a measurement: it is filed on #8863 and left unscored, and counted as a failure in the sensitivity analysis so it
   cannot raise acceptance by dropping out.
6. **A repeat pass.** One labeller repeats a random 10% of items to measure self-consistency.
7. **Freeze.** The labels file is hashed (with the contract text, the prompt version, the engine commit, the corpus commit and the parser
   baseline hash) **before** any comparison with the parser. A disagreement resolution is written to a separate column and never edits a frozen
   label. Prompt tuning in the development language uses inter-labeller agreement as its only objective, never agreement with the parser.

## 6. Scope

- **In scope:** every code-stream family in a language where the cell has a defined rule. Families SOP-001 excluded because a comment decoy is
  meaningless for them (comment-stream and structural families) get their own labelled sets.
- **Not an engine fix.** A finding about a rule is filed as an issue on #8863; SOP-003 only measures.
- **Order of work** is in the pilot plan only, so it cannot drift between the two pages.

## 7. Validation: does the score reproduce the parser where one exists?

SOP-003 is trusted where there is no parser only if it agrees with the parser where there is one. 217 cells currently have a parser score
and can be used for validation (that is the parser-scored total, across 19 languages; only 179 of them also have a decoy test). Because a
parser flag does not mean the family is bad (the checklist's cause table says a low parser score is often the oracle reading the contract too
broadly), the validation is built on three things:

1. **Root cause before labelling.** Every flagged parser cell is classified (oracle reading too broad or too narrow, versus engine rule
   defect) using the checklist's cause table, and the expected SOP-003 verdict is written down before labelling.
2. **A blinded audit of disagreements.** For a pre-registered number of functions where the labeller majority and the parser disagree, a
   separate blind adjudicator decides who is right, and each method's error rate is reported. The audit is a fixed random draw, not the cases
   that look interesting.
3. **Trivial baselines the method must beat.** The constant median, the SOP-001 decoy gates, and a plain keyword grep each predict the parser
   score; SOP-003 has to beat all three, or it adds nothing.

The single pass or fail criterion, the descriptive statistics and the decision table are in the pilot plan. Sharp cuts at 90% are not used
(89.2% and 89.9% would fall in opposite classes): clear cases are below 80% or at 95% and above, and the interval for each cell is compared with
the parser value.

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
      "ci": "cluster-bootstrap over files, 95%",
      "census": false, "unmatched": 2, "unmatched_rate": 0.02,
      "agreement": {"raw": 0.9, "kappa": 0.7, "ac1": 0.85},
      "contract_status": "declared",
      "strata": {"R1": {"n_pos": 25}, "R2": {"n_pos": 15}, "P": {"n_fired": 40}},
      "checklists": {"forms": "12/13", "robustness": "9/10", "count_delta": "n/a"},
      "corpus": "language-crucible v1.9.0 (commit <sha>)", "engine_commit": "<sha>",
      "prompt_version": "v3", "labels_sha": "<hash of labels, contract text, prompt version, commits>"
    }
  }
}
```

The labels files live beside the baseline and are committed (they are the evidence). The runner refuses to score a cell whose labels hash
differs from the recorded one. `cell_state()` in `family_validity_chart.py` would give a cell's state in this order: a parser score, then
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

1. Sample sizes (M, L, the 40 fired functions, the 100 triage-negatives) are drafts; the pilot's variance estimates should set them.
2. The agreement floor (draft: AC1 at least 0.8, kappa at least 0.7 where there are 10 positives) and the 30 + 10 audit size per language.
3. Whether a per-language independent function-boundary method (parserless rollout) is a precondition or a later phase.
4. How the chart should show a sampled cell next to a full-corpus parser cell.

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
