# SOP-003: Labelled-Sample Quality Score for Keyword Families (#8863) — DRAFT

**Protocol ID:** `SOP-003` (proposed version `SOP-003-v1`)  
**Status:** draft for two independent design reviews; nothing here is implemented. No baseline row, chart tier or runner exists yet.  
**Pilot plan:** `docs/agents/labelled-sample-pilot.md`  
**Predecessors:** `SOP-001` (`docs/agents/decoy-testing-protocol.md`), `SOP-002` (`docs/agents/decoy-spec-protocol.md`)  
**Proposed runner:** `tests/tools/family_labelled_runner.py` (not written)  
**Baseline:** `tests/family_validity_baseline.json`, in a new top-level `labelled` section (see section 7)

---

## 1. Why a third tier

A decoy test (SOP-001, SOP-002) asks one question: does a keyword planted in a comment, a string or an identifier cause a false hit? It
never asks whether the family **finds the real construct**. So it cannot be a quality score, and the README chart says so: decoy cells carry
no score colour.

The 2026-11-28 baseline shows how little a decoy pass predicts:

- 170 SOP-001 cells also have a parser score. 26 of them score under 90% on the parser. **25 of those 26 passed every decoy gate.**
- The one SOP-002 cell with a low parser score (jcl `branch`, 56%) also passes every decoy gate. Only 9 SOP-002 cells have a parser score,
  so that sample is thin.
- A "100%" on a decoy cell means "every gate we ran passed" (about 4 gates per cell). It is not a recall or precision.

A parser can score a family, but only 25 of the 72 families have a parser score in any language, and no parser will exist for most of the 73
languages. The families a parser measures worst (`telemetry`, `llm_api`, `rce_funnel`, `exfiltration_camouflage`, ...) have semantic contracts
that an AST cannot express. SOP-003 is the way to get a comparable score where a parser cannot supply one.

## 2. What SOP-003 measures

For one `(language, family)` cell, the **labelled sample** is a set of functions, each carrying a **label**: does this function contain the
construct the family's contract (`gitgalaxy/standards/signal_contracts.py`, `docs/family_oracle_readings.md`) says it counts?

Run through the real pipeline, the family either fires on the function (count > 0) or not. That gives the same four numbers the parser cells
use (`tests/tools/family_oracle.py`), so the score is directly comparable:

- **recall** = of the functions labelled *positive*, the share where the family fired
- **precision** = of the functions where the family fired, the share labelled *positive*
- **score** = the lower of the two (the existing `cell_score`)
- **side** = `R` or `P`, whichever is lower (the existing `cell_side`)

Unit and counting rules are identical to the parser path: the function is the unit, a function the engine cannot match to the label (moved
start line, file no longer parses) is counted as unmatched and left out of every ratio, and the unmatched count is published.

### 2.1 Always report the sample, never just the score

Every SOP-003 cell publishes `n_pos` (labelled positive), `n_neg` (labelled negative), and a 95% Wilson lower bound on each of recall and
precision. A score from 10 functions is a much weaker claim than the same score from 100. For reference, a perfect result on:

| n | Wilson 95% lower bound |
|---|---|
| 10 | 72% |
| 20 | 84% |
| 40 | 91% |
| 100 | 96% |

A cell with fewer than `SMALL_N` (10) positives is drawn dashed, as the parser cells already are. The chart quotes the **point score** and
the hover carries n and the bounds; the tier colour (section 8) is only earned at the target n.

## 3. The rule that keeps the score honest: labels never come from the rule under test

If positives are generated from the family's own regex, recall is 100% by construction and the score is meaningless. Every label must come
from a source that is independent of the rule being scored:

| Source | What it gives | Independence |
|---|---|---|
| **S1. Sampled real functions** | Functions drawn from the pinned `language-crucible` corpus (the same corpus the parser cells use), labelled by reading them against the contract | Labellers see only the source text and the written contract |
| **S2. Metamorphic edits of real functions** | Insert one construct, delete one construct, or wrap the keyword in a comment or string literal; the answer is known by construction, so no human is needed | The insertion snippets come from the language spec and standard-library docs, **not** from the rule's regex or its code branches |
| **S3. Spec-listed constructs** | One minimal snippet per documented form (every stdlib call or syntax the contract names for the language) | From the language's own documentation, cross-checked against the contract's list |

S1 measures real-code behaviour (the representative source). S2 and S3 reach constructs that are rare in the corpus (the parser cells'
`no-instances` problem) and give cheap, exact negatives. The runner records the source of every label, and the cell's report breaks recall and
precision out per source, so a family that passes S3 and fails S1 shows up.

### 3.1 Negatives

Negatives are as important as positives and are stratified, not random:

- **N1. Hard negatives that look like the construct.** The keyword appears in a comment, a string literal, an identifier or a different
  construct (the SOP-001/002 decoys are one source of these).
- **N2. Contract exclusions.** The constructs the contract explicitly says do *not* count (for `panics_and_aborts`: `assert`, `return -1`,
  a `.exit()` method; for `thread_sleeps`: a clock read; the rulings table in `docs/agents/family-validity-checklist.md`).
- **N3. Plain negatives.** Functions drawn at random that contain no construct, so precision reflects the corpus base rate and not only the
  adversarial cases.

The score uses all three, with each stratum reported, so adversarial negatives cannot hide a precision problem on ordinary code.

## 4. Labelling procedure

1. **Freeze the contract.** The labeller prompt quotes the family's contract sentence and rulings verbatim; if the contract is `draft`, the
   cell is not labelled (file a question on #8863 and move on, per the checklist).
2. **Sample before measuring.** Draw the sample (S1 stratified, S2 edits, S3 snippets) and write it to a labels file **before** the engine runs
   on it. Nobody labels with the family's output on screen.
3. **Two independent labellers**, different model families (the project's existing pairing: a Claude pass and a Gemini pass via `agy`), each
   blind to the engine's output, to the parser score for that cell, and to the other labeller.
4. **Adjudicate disagreements.** A third pass or the owner settles each disagreement; the adjudication is recorded.
5. **Report inter-labeller agreement** (Cohen's kappa) per cell. A cell below the agreed agreement floor is a **contract question**, not a
   measurement: file it on #8863 and leave the cell unscored.
6. **Run, then score.** The runner joins the labels to the engine's per-function counts and computes section 2's numbers.

S2 and S3 labels are exact by construction and skip steps 3 to 5 (they get a human spot-check of a sample instead).

## 5. Scope

- **In scope:** every code-stream family in a language where the cell has a defined rule. The families SOP-001 excluded because a comment
  decoy is meaningless for them (`doc`, `ownership`, `dead_code`, ... comment-stream families; `calls_out`, `args`, `func_start`, ...
  structural families) are scored by their own labelled sets, not by a comment-stripping decoy, so SOP-003 can reach them.
- **Order of work:** parser-backed families first (to validate the method, section 6), then the families no parser covers, hardest contracts
  last.

## 6. Validation: the score must reproduce the parser where one exists

SOP-003 is only trusted where there is no parser if it agrees with the parser where there is one. About 217 cells have both. The pilot
(`docs/agents/labelled-sample-pilot.md`) uses them as the test:

- **Agreement:** across the validation cells, the SOP-003 score and the parser score must track each other (rank correlation and mean
  absolute difference; thresholds are proposed in the pilot plan).
- **Sensitivity:** SOP-003 must flag the cells the parser flags (parser score under 90%). SOP-001 flagged 1 of 26; SOP-003 has to do clearly
  better or it is no improvement.
- **Where they disagree,** the disagreement is itself a finding: it is either a parser-oracle reading problem (the checklist's cause table)
  or an SOP-003 labelling problem, and each case is resolved and written down, not averaged away.

A protocol that fails validation is not promoted to the chart (section 8).

## 7. Baseline and runner (proposed)

SOP-003 results go in a new top-level `labelled` section, not the `decoys` section (the decoy schema is comment and string gates; this is a
different measurement):

```json
"labelled": {
  "python": {
    "io": {
      "protocol": "SOP-003-v1",
      "n_pos": 40, "n_neg": 40, "unmatched": 2,
      "recall": 0.95, "precision": 0.90,
      "recall_lo95": 0.84, "precision_lo95": 0.77,
      "kappa": 0.82,
      "by_source": {"S1": {"n_pos": 25, "recall": 0.92}, "S2": {"n_pos": 10, "recall": 1.0}, "S3": {"n_pos": 5, "recall": 1.0}},
      "corpus": "language-crucible v1.9.0",
      "labels_sha": "..."
    }
  }
}
```

The labels files live beside the baseline (path to be decided in the pilot), are committed (they are the evidence), and the runner refuses to
score a cell whose labels hash differs from the recorded `labels_sha`. A `family_labelled_runner.py --write` merges rows the way
`family_decoy_runner.py --write` does.

## 8. Chart integration

`tests/tools/family_validity_chart.py` already has a decoy ladder (`DECOY_TIERS`): a tier has a grade from 0 (grey) to 1 (as thorough as a
parser), and its cells tint from grey toward the parser blue. SOP-003 reuses it:

- Until the pilot passes validation, SOP-003 cells are drawn at a **provisional grade** (proposed 0.5) so they sit between a decoy and a
  parser cell, with the score printed and the hover showing n, bounds and kappa.
- If validation passes, the grade is raised (proposed 1.0 for cells at the target n) and the cells take the parser score bins.
- A cell with a filed, unfixed engine leak against it (an `xfail(strict=True)` test from SOP-002) is capped below the top bin regardless of
  its score, so a high number cannot sit beside a known defect.

## 9. Limits

- A labelled sample is one corpus per language and a reading of the contract, like the parser cells. It is not ground truth beyond that.
- Labels from models carry model bias; the two-model pairing and the agreement floor reduce it, they do not remove it.
- The score measures the family against its **contract**. A contract that is wrong or vague is outside what SOP-003 can fix.
- SOP-003 is not free. The pilot's first job is to measure the cost per cell (output tokens and wall time, per the language-addition cost
  ledger convention), so the rollout is priced from data, not guessed.

## 10. Open questions for the two design reviews

1. Is "the function fired" (count > 0) the right unit for families whose contract is about a *count* (`short_circuit`, `branch`)? The parser
   path uses presence, so this draft does too.
2. Target sample size: 40 positives and 40 negatives per cell is the draft default; is the Wilson lower bound at that n (91%) good enough to
   earn the parser-blue grade, or does it need 100?
3. Inter-labeller agreement floor (draft: kappa 0.7 to score a cell). Too strict starves the rare families; too loose admits noise.
4. Can S2 (metamorphic insertion) be trusted as a recall source, given the insertion list is hand-written? Draft answer: report it per
   source and weight S1 higher.
5. Should cells with a `draft` contract be allowed a provisional SOP-003 score? Draft answer: no.

## 11. Review record

Two independent design reviews (one Claude, one Gemini), reconciled in a dated amendment at the foot of this page, before any family is
labelled at scale.
