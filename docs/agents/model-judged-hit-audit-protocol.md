# SOP-005: Model-Judged Hit Audit on Real Code (#8863)

**Protocol ID:** `SOP-005` (version `SOP-005-v2`; amended 2026-12-10, see section 10; justification in section 9)
**Runner:** `radar.py` in the local-llm-eval suite (`collect-all` → `judge` → `report` → `audit`); wrapper `run_radar_all.sh`
**Predecessors:** `SOP-001`/`SOP-002` (decoys: false hits on code written for the test), `SOP-004` (planted constructs)
**Status:** draft, amended after independent review (the review in the appendix of `docs/agents/sop-005-006-justification.md`). The first run, `all1` (2026-12-10, filed
as #10796), predates v2. Its raw rates are kept; its corrected rate is given in section 4.

> The runner lives in the owner's local-llm-eval suite (`~/Projects/local-llm-eval`, local only); the suite commit holding each run is recorded in `docs/agents/sop-005-006-justification.md`.

---

## 1. What problem this solves

The decoy SOPs (001, 002) ask whether a look-alike in code written for the test causes a false hit. The planted SOP (004) asks
whether written constructs are found. Neither says how often the engine's hits on **real code** are wrong: what share of what it
counts in the wild is not what the family's contract says.

SOP-005 measures that, the **false-alarm rate of real hits**, per `(language, family)` cell, with no parser. It samples hits the
engine actually counted in corpus files. A local model judges each against the family's one-sentence contract. A blind audit then
measures the judge's own error, so the published rate can be corrected for it.

## 2. What is measured

- **Unit:** one engine hit is one line in a corpus file where the engine's `threat_locations[family]` includes that line. It is the
  engine's own count, through the real pipeline (`Prism.split_streams` → `StructuralExtractor.splice`), not a rule's `search()`
  alone.
- **Cell:** `(language, family)`.
- **Sampling** (amendment A5): seeded random file order; the seed is recorded. Per cell:
  - up to `n` hits;
  - at most one hit per family per file;
  - at most `per_repo` files per repo per language;
  - no repo supplies more than 20% of a cell's hits;
  - hits whose stripped line text matches one already sampled in the cell are dropped, so vendored or generated copies do not
    count twice.
- **Verdict per hit:** `real` (the line holds a site the contract describes) or `false_alarm` (it does not: a word in a name, string
  or comment, or a construct in a sense the contract does not cover). Replies that cannot be parsed are recorded as `unjudged`.
  The unjudged count is reported per cell, never dropped silently (A6).
- **Raw score per cell:** the false-alarm rate `r` = false alarms / judged, with a Wilson 95% interval. Cells are ranked by the lower
  bound of that interval.
- **Published score per cell:** the **corrected** rate (section 4). The raw rate alone is never published as a precision figure (A1).

## 3. The judge

- **Model:** a local model served by Ollama: `gemma4:12b` in v1 and v2.
- **Manifest** (A2): each run writes `manifest.json` with:
  - the model name and digest (`/api/tags`);
  - the engine commit SHA;
  - the SHA-256 of `radar.py` and `binary_eval.py`;
  - the prompt version;
  - the seed and every argument.

  A change of model, digest or prompt is a new judge, and the audit (section 5, step 4) must be repeated.
- **Settings:** temperature 0, seed 0, `num_ctx` 16384, thinking on, JSON schema output `{verdict, reason}`.
- **Required runner changes** (A3; not in the v1 `binary_eval.ask`, so they must be added before a v2 run):
  - cap output with `num_predict` (3072, as `miss.py`);
  - retry a reply that fails to parse once with thinking off;
  - record a still-failing reply as `unjudged`.
- **Prompt** (`binary_eval.SIGNAL_SYSTEM`, "signal-v1"): the language, the family name, the **contract sentence verbatim**, the
  matched text, and ±8 lines of context with the hit line marked `>>>`.
  - The contract, not the rule, is the standard: a hit that follows the rule but breaks the contract is a false alarm.
  - Context is raw source. Corpus files are data, never executed.

## 4. How far the judge can be trusted, and the correction

**Evidence to date:**
- **signal-v1:** 200 Claude-labelled hits, 94% accuracy with thinking on. Its limits (corrected in A7):
  - it covered 5 mainstream languages and 12 families;
  - it used hand-written signal descriptions, not the contract sentences;
  - 75% of its items were real.

  It is a check on the prompt's form, not proof for every language or for contract wording.
- **all1 blind audit:** 100 verdicts relabelled by an independent Claude labeller who saw neither the verdicts nor the engine flags.
  - **False-alarm calls:** 47 of 50 right. 47/48 if the 2 labels marked "unclear" are left out; v2 counts them against the judge.
  - **Real calls:** 47 of 50 right, so 3 of the judge's "real" calls (6%, Wilson 2–16%) were in fact false alarms.

**The correction** (A1). Let:
- `r` = the raw false-alarm rate;
- `a_fa` = the share of "false alarm" verdicts the audit confirms;
- `m_real` = the share of "real" verdicts the audit finds to be false alarms.

Then the corrected false-alarm rate is:

&nbsp;&nbsp;&nbsp;&nbsp;`r_corr = r · a_fa + (1 − r) · m_real`

and the judge's catch rate for false alarms is `r · a_fa / r_corr`.
- Intervals come from a bootstrap over the audit labels and the cell's verdicts together.
- For all1 (`radar.py audit score`, bootstrap of 2,000): `r` = 14.8%, `a_fa` = 0.94, `m_real` = 0.06, so `r_corr` = **19%
  (14–25%)**, with a catch rate of 73%.
- For **all2** (the first v2 run, 2,568 hits): `a_fa` = 45/50, `m_real` = 1/50, raw 15.6%, corrected **16% (13–20%)**, catch 89%.
  Gates pass.
- **On all1 the judge undercounted false alarms by about a quarter.** This is not a "slight" under-estimate, and v1's wording was wrong.

**Per-cell correction.** One run-wide audit gives one `a_fa` and one `m_real`, which are applied to every cell. A cell that is
published on its own (section 6) needs its own audit of at least 20 per side, because judge error varies by family and language
(A4).

**What the judge does not know.** Where the contract is ambiguous (is Rust `const` a lock? is a first assignment a mutation?),
its verdict is a reading, not a ruling. Section 6 sends those questions to the owner.

## 5. Procedure

1. **Collect:** `./engpy.sh radar.py collect-all --run <run> --per-cell 15 --max-files 600`.
   - Hits go to `hits.jsonl`, with the contract sentence copied in from `signal_contracts.CONTRACTS`.
   - Families of phase `structure` are left out: their parser oracles already score them.
   - Write `manifest.json` (A2).
2. **Judge:** `python3 radar.py judge --run <run>` writes `verdicts.jsonl`. It is resumable.
3. **Report:** `python3 radar.py report --run <run>` writes `REPORT.md`, with the raw ranked cells, a by-family table, examples,
   and unjudged counts.
4. **Blind audit, both sides** (required before anything is filed; A1):
   - `python3 radar.py audit sample --run <run> --n 50` draws 50 `false_alarm` and 50 `real` verdicts, with the verdicts removed.
   - An independent labeller (a separate Claude agent, or a person) labels them from the contract alone. The labeller sees
     neither the verdict nor the engine flag.
   - `python3 radar.py audit score` reports `a_fa`, `m_real`, the corrected rate and the catch rate. "Unclear" labels count
     against the judge.
   - **Gates:** `a_fa` at least 90% **and** `m_real` at most 10%. If either fails, the run is not reported: fix the prompt or
     change the judge, then rerun.
5. **Hand-check the cells to be filed:** for each, read its examples and the family's rule, and confirm the shared cause. A
   cell's issue line quotes at least two hand-checked examples.

## 6. What to do with the results

- **File by class, not by hit.**
  - Make one Eagle Eye checklist issue per run: one line per cell, with its corrected rate, what it matched and which contract
    wording it breaks.
  - Add to an existing open issue when the class matches (class-sweep rule).
  - Do not file a cell with fewer than 5 judged hits, or with a raw-rate lower bound under 30%.
- **Contract questions go to the owner,** worded as a question (for example "should Rust `const` count as
  `immutability_locks`?"), never settled by changing the rule.
- **Publish a single cell's number** (validity chart, docs) only with that cell's own audit (section 4) and at least 30 judged
  hits. Record `"protocol": "SOP-005-v2"`, the corrected rate with its interval, and the manifest hashes. The chart tier
  (model-judged on real code) is a proposal for review. SOP-005 shows precision only, so the cell's recall stays as the other SOPs
  left it.
- **Spent samples** (A8): once someone fixing the engine has read a run's examples, that run's hits are *spent* for that cell. The
  next measurement of the cell uses a new seed and, where possible, files not in the spent run. This is the same rule as SOP-004's
  holdouts.

## 7. Limits

- **Precision only.** A family that never fires scores perfectly here. Recall needs SOP-006, SOP-004 or a parser.
- **Line-level.** A line with two sites and one false hit is judged as a whole.
- **Clustering.** Hits from one repo share style, so intervals assume more independence than the sample has. The 20% repo cap and
  duplicate-line removal (A5) reduce this. The bootstrap resamples by repo when a cell has hits from 5 or more repos.
- **Judge drift.** The audit is the only defence against a judge that changes. Repeat it on every change of model, digest or prompt.
- **Rare languages.** The run-wide audit is dominated by common languages. A language published on its own needs its own audit
  (section 4, per-cell correction).

## 8. Files of a run

`hits.jsonl`, `verdicts.jsonl`, `manifest.json`, `REPORT.md`, `audit_blind.json`, `audit_labels.json`, `audit_score.json`.

## 9. Justification and evidence

Every claim and gate in this SOP is backed by the record below. If this SOP is changed, add a matching amendment (section 10) and
update the justification record in the same PR.

- **Justification record:** `docs/agents/sop-005-006-justification.md`. It holds:
  - the independent review (verdicts, findings and required changes);
  - the author's re-check of the review's numbers;
  - where each amendment answers the review.
- **Runs and filings:**
  - all1 radar run, filed as the misfire checklist: https://github.com/squid-protocol/gitgalaxy/issues/10796
  - Comment on the dependency-injection class: https://github.com/squid-protocol/gitgalaxy/issues/10697
  - Miss radar run (the free-search approach that SOP-006 replaced): https://github.com/squid-protocol/gitgalaxy/issues/10807
- **Raw data:** the run directories are in the local-llm-eval suite (`radar/all1/`, with `audit_blind.json` and
  `audit_labels.json`). The record gives the suite commit that holds them.
- **Parent goal:** keyword-family validity, https://github.com/squid-protocol/gitgalaxy/issues/8863

## 10. Amendment log

**Amendment 1 (2026-12-10), v1 → v2,** after the independent Opus review (the review in the appendix of `docs/agents/sop-005-006-justification.md`):

| # | Change | Why (review finding) |
|---|---|---|
| A1 | Audit both sides; publish the corrected rate and catch rate; gate the "real" side too; count "unclear" against the judge | 3/50 "real" calls were false alarms, so the true rate is about 20%, not 15%; the v1 gate saw only one side |
| A2 | Run manifest (model digest, engine SHA, runner hashes, prompt version, seed, arguments) | v1 recorded only the model name; runs could not be reproduced or tied to a judge |
| A3 | `num_predict`, plain retry and `unjudged` marked as *required runner changes* | v1's text described them as if implemented; they were not in `binary_eval.ask` |
| A4 | Per-cell audit before a single cell is published | Judge error varies by family and language; the Perl spot-check found 12/18 false-alarm calls right |
| A5 | 20% per-repo cap, duplicate-line removal, repo-cluster bootstrap | Samples were clustered (one repo was 21% of a run), so Wilson intervals were too narrow |
| A6 | Unjudged count reported per cell | 27 items in all1 went unjudged without being reported |
| A7 | signal-v1's scope stated correctly | v1 said it validated contract-sentence judging; it used hand-written descriptions in 5 languages |
| A8 | Spent-sample rule | Re-measuring a cell on the sample a fixer has read overstates the fix |
