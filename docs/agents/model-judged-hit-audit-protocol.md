# SOP-005: Model-Judged Hit Audit on Real Code (#8863)

**Protocol ID:** `SOP-005` (version `SOP-005-v4`; amended 2026-12-10 and 2026-12-25, see section 10; justification in section 9)
**Runner:** `radar.py` in the local-llm-eval suite (`collect-all` → `judge` → `report` → `audit`); wrapper `run_radar_all.sh`
**Predecessors:** `SOP-001`/`SOP-002` (decoys: false hits on code written for the test), `SOP-004` (planted constructs)
**Status:** draft. Amendment 2 (v3) was reconciled with its two independent reviews; Amendment 3 (v4) is awaiting its own. v2 was amended after independent review (the review in the appendix of `docs/agents/sop-005-006-justification.md`). The first run, `all1` (2026-12-10, filed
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

**Per-language correction** (B3, replaces v2's per-cell audit). One run-wide audit is dominated by the common languages, so a
quotable cell is corrected with `a_fa` and `m_real` from an audit of **its own language**: 50 `false_alarm` and 50 `real`
verdicts drawn across that language's families (all of them where a language has fewer), with the same gates as section 5.
A side with fewer than 50 verdicts is audited whole; under 20 on a side, the language has no quotable cell.
A language that fails a gate has no quotable cell. **Required before any amber cell:** an interval that resamples the audit labels
and the repositories together (the exporter's range today is Wilson on the raw share only). Judge error also varies by family inside a language; that is not measured,
and is a stated limit.

**What the judge does not know.** Where the contract is ambiguous (is Rust `const` a lock? is a first assignment a mutation?),
its verdict is a reading, not a ruling. Section 6 sends those questions to the owner.

## 4a. Claude as judge (v4)

The local judge does not pass the gates on every language: on 2026-12-25 it failed them on Python and on the mainframe set,
with and without the owner's rulings and language notes (`a_fa` 0.64 and 0.72 on the mainframe, gate 0.90). For a language
whose local-judge audit has failed, **Claude may be the judge** (C1).

- **Judge** (C2): the model ID is recorded. Hits are shuffled into batches of at most 100. Each batch goes to a fresh agent
  that reads only its items, the rulings and the language notes: no engine rule, no repository, no other verdict. It labels
  each line by reading it, with a one-sentence reason.
- **Standard** (C4): the contract sentence plus the owner's rulings. The auditor gets the rulings too. Language notes are
  written without sight of any hit or result, and go to the judge only.
- **Audit by a person** (C3): the owner, or someone the owner names, labels a blind sample of 30 `false_alarm` and 30 `real`
  verdicts (at least 20 per side), seeing neither the verdicts nor the reasons. The gates of section 5 apply unchanged. **A
  second model, Claude or local, does not satisfy this**: a Claude auditor shares the judge's blind spots.
- **Until the audit passes** (C5): no cell is put on the chart or filed, and no cell number is quoted. A run's total may be
  recorded, marked **provisional, unaudited**.
- **On the chart** (C6): the same amber and grey rules as section 6, with `judge` recorded for each cell and named on its
  card. A per-language `a_fa` and `m_real` needs that language's own 20 per side.
- **Limits** (C7): one reader, so no measure of agreement between people; the owner's audit is small; and the mainframe
  rulings were made after the first run's disagreements had been seen.

### Mainframe rulings (owner, 2026-12-25)

| Family | Ruling |
|---|---|
| `api` | a cataloged JCL `PROC`, a CICS `DEFINE` and a BMS mapset are visible outside the file and count; an in-stream `PROC` does not |
| `panics_and_aborts` | COBOL `GOBACK` and `STOP RUN` are normal endings, not sites; `EXEC CICS ABEND` and `CEE3ABD` are |
| `safety_bypasses` | CICS `NOHANDLE` is a site, even when `EIBRESP` is checked afterwards |
| `ipc_rpc_bridges` | `EXEC CICS LINK` is not a site unless it names a remote system |
| `globals` | a JCL `SET` symbol is a site; a `JOBLIB` statement is not |

The `panics_and_aborts` ruling is not yet in the engine: the COBOL rule still counts `STOP RUN`, `EXIT PROGRAM` and `GOBACK`
(`EXIT PROGRAM` has not been ruled on).

### Record: what happened when the audit was expanded (2026-12-25)

Sampled lines judged right. A line is at most one per file per family, up to 15 per family and language (10 in `all2`), so
this is **not** a share of all hits in a code base: rare cells count far more than their hits would.

| Set | Judge | Lines right | Status |
|---|---|---|---|
| 12 mainstream languages, run `all1` | local | 85% raw, 81% corrected (85% raw without Python) | audit passed; old hit marker |
| 12 mainstream languages, run `all2` | local | 84% raw and corrected (85% raw without Python) | audit passed; old hit marker |
| Legacy and mainframe, run `mf2` | local | 408 of 676 = 60% raw, 64% corrected | **audit failed** |
| **Legacy and mainframe (COBOL, JCL, HLASM, REXX, Db2 SQL, BMS, CSD), run `mf2-claude`** (the same lines) | Claude | **431 of 676 = 64%** | **provisional, unaudited** |

- **85% against 64% is not like for like:** judge, rulings, hit marker and corpus all differ. The gap is not only the judge,
  since the local judge also put the legacy lines near 60%, and `all2` reweighted to the legacy family mix is still 82%.
- **Interval:** resampling the 23 source repositories gives about 57-70%. NIST CCVS85 alone supplies 89 lines (43 right).
  Some estates appear under more than one directory name, so the per-repository cap can be exceeded.
- **The five ruled families** score 67 of 142 (47%), the rest 364 of 534 (68%).

By language: BMS 30/30, REXX 88/109 (81%), HLASM 13/18 (72%), JCL 76/107 (71%), CSD 16/24 (67%), COBOL 191/356 (54%),
Db2 SQL 17/32 (53%). The judge agreed with 98 of 100 earlier blind Claude labels, which shows consistency, not correctness.

**How this run was made.** Sample: `radar.py collect-all` (seed `mf2`, 30 per cell), then `mf2_filter.py` dropped lines run
`mf1` had used and kept 15 per cell. Judge prompt: `claude-judge-v1`. Both are in the eval suite. The language notes were
written by an agent given no hits or results, but after run `mf1` existed, and the owner has not approved them one by one.
The audits the local judge failed were labelled by Claude, so C1 rests on a Claude auditor.

**What a passing audit would and would not do.** The 30 + 30 sheet covers the run as a whole. A judge whose true `a_fa` is
0.85 still passes it about one time in three, so its interval is reported with it. It gives no language 20 per side, so
**no per-language correction and no amber cell follows from it** (C6).

**Open for the owner:** `panics_and_aborts` counts "process exit" in general but not a COBOL normal ending, so REXX `exit`
was judged a site and `STOP RUN` was not. Also unruled: `EXEC SQL` and IMS calls as `ipc_rpc_bridges`, JCL `MSGCLASS` as
`telemetry`, and a first assignment as `state_mutation`.

## 5. Procedure

1. **Collect:** `./engpy.sh radar.py collect-all --run <run> --per-cell 30 --max-files 600`.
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
- **Show cells on the validity chart** (B1, B2), from the `model_judged` section of `tests/family_validity_baseline.json`:

  | Cell | Drawn as | Number shown |
  |---|---|---|
  | 30 or more judged lines **and** its language audited and passing | the score's color, with the model-judged symbol | audit-corrected share of counted lines that are right |
  | anything thinner or unaudited | grey outline | right/judged, such as `9/12`; **indicative, never quoted, not counted as tested** |

  The hover card gives the counts, the 95% range **of the raw share**, the corrected figure and the
  engine the cell was checked on. The share is of **sampled lines, one per file per family**, not of all counted lines.
- **Rank.** Parser, then SOP-004, then SOP-005, then the decoy tests (SOP-002, SOP-001). A thin SOP-005 cell ranks **below** a decoy result and never replaces it. SOP-005 never changes or replaces a
  parser or SOP-004 score: beside one it is a small second mark. It measures false alarms only, so a rule that never fires
  would look perfect. Where it disagrees with a parser, that is a question to investigate, and either side can be wrong.
- **Sample size** (B4): a run made for the chart uses `--per-cell 30`.
- **Values from an older engine** (B5). A cell judged on an earlier engine is shown only if it is still believed correct:
  every judged line is still counted by the engine **at the time of export** (not rechecked until the next export), **and** the rule patterns mapped to that family in that language
  are identical. A cell failing either **in any run** is dropped whole, not edited. Runs on disjoint files are pooled per cell (B6),
  with repeated lines removed and at most 6 lines per repository (B9).
  Known limits: a change outside the patterns (detector logic, the literal shield) that *adds* hits is not detected, nor are hits the engine adds outside the rule patterns; contract sentences are not compared; and cells
  whose rules were fixed drop out, so what survives leans towards rules nobody has worked on.
- **Contract disputes** count against a rule until the owner rules (for example constructor field initialisation as
  `state_mutation` in Java), so such a cell is not evidence of an engine bug by itself.
- **What leaves the suite** (B7): counts only. No repository names, paths or code.
- **The goal** (#8863): every `(language, family)` cell with enough real hits carries an SOP-005 result. SOP-004 everywhere
  remains a goal beside it: it finds constructs that real code rarely uses, and it measures misses.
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

**Amendment 2 (2026-12-25), v2 → v3,** owner rulings; two independent reviews pending:

| # | Change | Why |
|---|---|---|
| B1 | SOP-005 is a tier on the validity chart, ranked below a parser and SOP-004 and above the decoy tests; it never overrides them | It is real code but precision only |
| B2 | Cells under 30 lines, or without their language's audit, are shown as grey outlines instead of being withheld | Owner: keep a sense of the data where n is low |
| B3 | Audit per language (50 per side) instead of per cell (20 per side) | A per-cell audit needs tens of thousands of labels and would never be run |
| B4 | 30 hits per cell for chart runs | v2 required 30 judged hits but collected at most 15 |
| B5 | Older-engine values are kept only when the judged lines and the rule patterns are unchanged | Owner: show older values still believed correct |
| B6 | Runs on disjoint files pool per cell | all1 and all2 share no file |
| B7 | Only counts are committed | The suite holds paths and code; the repository is public |

**Reconciliation of the two independent reviews (2026-12-25).** A statistics review and a code and chart review, on two
models. Both are Claude, so they are not independent of each other in the way two model families would be.

| # | Finding | Resolution |
|---|---|---|
| B8 | The `>>>` hit marker read as a Python REPL prompt: 19 false "false alarm" verdicts in all1 and all2 | Marker is now `[HIT]` (prompt `signal-v2`; 18 of the 19 then judged real). **Python withheld** until re-judged and re-audited |
| B9 | all1 predates the repeat-line and per-repo limits | Applied across the pooled lines |
| B5 | A cell survived on one run after failing in another; the check is export-time only and misses added hits | Cell dropped whole; limits stated |
| B2 | Figure replaced parser "never occurs" cells; amber bar with no amber cell; thin cells read as scores and outranked decoys | Fixed as the table above says |
| - | Range belongs to the raw share; audit gate is weak for small languages | Labelled; minimum audit size set; bootstrap required before any amber cell |

Survivors look better than what was dropped (raw false-alarm rate about 12% against 24% when first measured by the reviewer),
so surviving cells are never averaged into a language or overall figure.

The first chart data is all1 and all2 pooled, Python withheld, no cell with 30 lines, so all are grey outlines.

**Amendment 3 (2026-12-25), v3 → v4,** owner ruling; two independent reviews pending:

| # | Change | Why |
|---|---|---|
| C1 | Claude may judge a language whose local-judge audit failed | The local judge failed the gates on Python and the mainframe set |
| C2 | Judge model recorded; fresh blind batches of at most 100 | Reproducibility, and no judge sees another's labels |
| C3 | The audit of a Claude judge is done by a person | A Claude auditor is not independent of a Claude judge |
| C4 | Owner rulings are part of the standard for judge and auditor | The judge had not been shown rulings that already existed |
| C5 | Nothing published before the audit passes | Same bar as the local judge |
| C6 | Cells record which judge produced them | The two judges are not interchangeable |
| C7 | Limits stated | |

