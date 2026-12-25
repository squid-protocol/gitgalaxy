# Justification record for SOP-005 and SOP-006 (#8863)

This is the evidence behind `SOP-005` (model-judged hit audit) and `SOP-006` (keyword-grep audit). Both SOPs link here from their
"Justification and evidence" section. Any amendment to either SOP updates this record in the same PR.

## 1. Origin

- **Date:** 2026-12-10.
- **Rig:** the local RTX 4070 SUPER running `gemma4:12b` (Ollama) as a judge.
- **What came before:**
  - **all1 radar run** (SOP-005's first run): 3,925 engine hits across 12 languages and 65 families. About 15% raw false alarms,
    filed as one checklist, #10796.
  - **miss1 free-search radar:** the model searched open-endedly for sites the engine missed. Its blind audit confirmed only 24 of
    36 "missed" calls, so free search is weak. That led to SOP-006's word-list design. Filed as #10807.
- **The owner's instruction:** before SOP-006 is final, check it against a parser on a set of files, and have Opus review the
  methodology.

## 2. Parser control, v1 (`kw_control.py`)

The same SOP-006 procedure ran in Go and JavaScript, where the tree-sitter family oracle labels each candidate.

| Run | n | Judge accuracy | Always-"real" baseline | Judge specificity | True misses / true false alarms (parser) | Miss-flag precision |
|---|---|---|---|---|---|---|
| Go `kwc-go` | 186 | 98% | 84% | 27/29 | 0 / 0 | 0/2 |
| JavaScript `kwc-javascript` | 225 | 95% | 77% | 42/51 | 10 / 3 (all 3 parser errors) | 9/15 |

**Reading:** high accuracy, but the control almost never tested a disagreement, and the flags SOP-006 files were right only 9/17
(53%).

The re-check, run by the author after the review (`python3 kw_flagcheck.py kwc-go kwc-javascript`), reproduced the review's numbers:

```
kwc-go: flagged misses 2 (parser-real 0); flagged false alarms 1 (parser-no 0); true misses 0, true FAs 0; parser negatives 29, judge specificity 27/29; always-real accuracy 84%
kwc-javascript: flagged misses 15 (parser-real 9); flagged false alarms 2 (parser-no 0); true misses 10, true FAs 3; parser negatives 51, judge specificity 42/51; always-real accuracy 77%
```

**Disagreements, read one by one** (15 in all: Go 3, JavaScript 12; 11 "judge real" to 4 "judge no"):
- *Parser label errors:*
  - JavaScript `>>>` is missing from the oracle's bitwise set;
  - `QUnit.test(` was matched as a regex call by its last segment;
  - template and pre-processed files (`[%~ END ~%]`, `.c-pp.js`);
  - a Flow-typed arrow.
- *Contract readings:* Go `time.Duration` used as a type; `setImmediate` as a sleep; `bufio.NewReaderSize` as io.
- *Judge errors, all toward "real":* `setTimeout` inside a comment; `"XMLHttpRequest"` inside a string; `readFile` in a `require`
  destructuring.
- *Matcher artefact:* `fs.` matched inside `vfs.`. Fixed in matcher v1.1, after these runs.

## 3. Perl run `kw-perl1`: withdrawn

**The claim** (now withdrawn): Perl engine recall 66% (141/215) and precision 89% (141/159). Serialization, ipc and reflection were
reported at 0% recall.

**The independent reviewer read about 150 candidates and found:**
- **serialization:** a real gap (unqualified `decode_json`, `freeze` and `thaw`), but `use Storable` and `qw(...)` import lists
  were wrongly counted as sites; `pack`/`unpack` is a question for the owner.
- **ipc:** a real gap (the rule is only system, exec, fork and backticks), but an import and a comment were counted.
- **reflection 0% is wrong:** 5 of 7 were `ref()`, which the Perl rules count under explicit_casts on purpose.
- **io:** about half the misses were counted in sibling families (cleanup, debug_prints).
- **"False alarm" calls right only 12/18.** `done_testing`, `ok(...)`, `END {}` (which the cleanup contract covers) and `s///e`
  are real sites.
- **Sample clustered:** bugzilla was 21% of candidates; 38 candidates repeated their line text.
- **Holds up:** the engine counting words in POD prose, and backticks inside perlasm heredocs, are genuine false-alarm classes.

**Status:** the report carries a WITHDRAWN banner. Nothing from it was filed.

## 4. SOP-005 correction

The all1 blind audit (100 verdicts, labeller blind to verdicts and engine flags) found:
- false-alarm calls right 47/50 (47/48 leaving out 2 "unclear");
- "real" calls right 47/50: 3 were false alarms.

Correction:
- `r_corr = r·a_fa + (1−r)·m_real` = 0.148·0.94 + 0.852·0.06 = **19% (14–25% by bootstrap; the review estimated about 20%, 16–29%)**, not 15%;
- the judge catches about **70–75%** of false alarms.

## 5. Where each amendment answers the review

| Review required change (rank) | SOP-005 amendment | SOP-006 amendment |
|---|---|---|
| 1. Flags become candidates; validate flag precision on 30 or more true misses and 30 or more true false alarms | – | A1 |
| 2. Record `engine_families`; a sibling column | – | A2 |
| 3. Specificity gate in place of the accuracy gate | – | A3 |
| 4. Stratified target-language check; withdraw the Perl report | A4 (per-cell audit) | A4 (Perl withdrawn) |
| 5. SOP-005 scores both audit sides, the corrected rate and the catch rate | A1, A6, A7 | – |
| 6. Neutral prompt | – | A6 |
| 7. Weight and de-cluster | A5 | A5, A7 |
| 8. Run manifest; rerun with matcher v1.1 | A2, A3 | A8 |
| 9. Word-list provenance (no engine checkout, second-model review, hash, overlap) | – | A9 |
| 10. Spent samples | A8 | A10 |
| Errors of fact in the drafts | A3, A7 (corrected text) | §7 v1 result (corrected counts) |

**Not adopted** (optional, deferred): two-judge agreement, a token-level comparison, and a separate POD/heredoc label. Each is left
for a later amendment if the v2 control shows a need.

## 6. What must happen before the SOPs are used

All three were done on 2026-12-10, and section 6a records the results.
1. **Runner changes:**
   - SOP-005 A2, A3 and A5: manifest, `num_predict` with plain retry, de-clustering and both-sides audit scoring;
   - SOP-006 A2, A6, A7 and A8: `engine_families`, the `kw-v1` prompt, all-words sampling and the manifest.
2. **SOP-006 v2 parser control** that meets the 30/30 disagreement requirement and passes the A3 gates.
3. **Rerun Perl under v2,** with a list written by an author with no engine checkout.

## 6a. v2 test results (2026-12-10)

**SOP-005 v2, run `all2`:**
- **Collection:** 12 languages and 2,568 engine hits, with all1's files excluded as spent.
  - De-clustering dropped 501 hits for the repo cap and 197 duplicate lines.
  - The manifest records `gemma4:12b` digest `6114515d63c1` and engine `c479ed6ee9`.
- **Judging:** 0 unjudged; the reply cap and retry worked.
- **Raw false-alarm rate:** 15.6%.
- **Blind audit, both sides** (fresh Claude labeller, blind to verdicts):
  - "false alarm" calls confirmed 45/50 (90%: on the gate);
  - "real" calls hiding a false alarm 1/50 (2%).
- **Corrected false-alarm rate: 16% (13–20%); the judge catches 89% of false alarms. Gates: PASS.**
- **all1 under v2 scoring:** corrected 19% (14–25%), catch 73%. The two runs differ in sample and in judge error.
- **Repeated false-alarm classes the labeller saw:**
  - Rust `->` read as pointers;
  - TypeScript type-union `|`/`&` read as bitwise;
  - Ember `@arg` read as decorators;
  - regex literals stored as data;
  - calls read as listener registrations;
  - names like `mock`, `delay` and `async`.

**SOP-006 v2 on Perl, run `kw-perl2`:**
- **The word list:**
  - written by a fresh agent with no engine access (60 families, 1,350 words);
  - cut to the 19 families of v1, fixed before collection;
  - reviewed by a second model, Sonnet, which added 620 words, removed 7 errors and changed 2 declaration rulings;
  - committed before collection, with its hash in the manifest.
- **Collection and judging:** 455 candidates, judged with `kw-v1`.
- **Overlap of the v1 list with the rules,** for comparison: 45%.
- **Stratified blind check (67 items): FAIL.**
  - miss flags confirmed 15/20 (75%);
  - false-alarm flags confirmed 14/17 (82%);
  - agree-real confirmed 10/10;
  - agree-no confirmed 8/10;
  - siblings confirmed 6/10.
- **Estimates withheld,** as SOP-006 section 8 requires. Only confirmed flags may be reported.
- **Sibling outcomes, 115 of 455:** closures 19 (`map {` and `grep {` counted as comprehensions), reflection 15 (`ref()` counted as
  explicit casts), io 12. Version 1 would have reported these as misses.

**SOP-006 parser control, v2 then v2.1:**
- **v2** (`kwc2-*`, blind lists filtered to parser-rulable words, greedy ablation):
  - flag precision 61/61 and 62/67;
  - specificity gate testable in 1 of 9 families.
  - The 23 disagreements were adjudicated. All 10 regex disagreements were **oracle errors**: SQL `db.exec`, `QUnit.test`,
    `t.match` and `clients.matchAll` were matched as regex calls by last segment, a bug in `family_oracle_ts`.
- **v2.1** (adds the `kwc3-*` look-alike runs and random ablation; 1,044 candidates; 105 disagreements adjudicated):
  - flag precision 93/106 (88%) and 116/121 (96%): PASS;
  - natural miss flags only 13/22 (59%);
  - specificity PASS for bitwise_ops, panics_and_aborts, regex_execution, closures and debug_prints;
  - specificity FAIL for io (66%), time_date_logic (73%) and thread_sleeps (84%); short_circuit is untestable, with no
    negatives in code.
  - This led to amendments A11–A13 in SOP-006.

**What this establishes:**
- SOP-005 v2 is usable now, with corrected rates.
- SOP-006 v2.1 is usable as a **confirmed-flag generator** for 5 families.
- SOP-006 does **not** yet give publishable estimates in Perl. Its next steps:
  - a sharper prompt for the meaning-heavy families (io, time, sleeps);
  - a one-page Perl language sheet;
  - a Perl rerun with a new seed, because `kw-perl2` is spent.

## 6b. Sharper prompt and Perl sheet, tested (2026-12-11; SOP-006 amendment 3)

**What was tried:**
- **Prompt `kw-v2`:** general rules, plus family notes that restate the contract for io, time, sleeps, debug_prints and reflection.
- **A Perl language sheet** (`sheets/perl.md`), written blind by a fresh agent from Perl and the contracts only.
- **Both were committed before any run.** Every test used **new seeds** and left out the files of earlier runs.

**Perl, target-language check** (independent blind labeller each time):

| Run | Prompt | Miss flags confirmed | False-alarm flags confirmed | Agree-real / agree-no | Siblings real |
|---|---|---|---|---|---|
| `kw-perl2` | kw-v1 | 15/20 (75%) | 14/17 (82%) | 10/10, 8/10 | 6/10 |
| `kw-perl3` | kw-v2 | **15/16 (94%)** | **9/20 (45%)** | 9/10, 9/10 | 9/10 |
| `kw-perl4` | kw-v2.1 | 14/16 (88%) | 14/17 (82%) | 10/10, 9/10 | 8/10 |

- **kw-v2's false-alarm collapse was caused by the author, not the judge.** Its io note said "creating, configuring or closing a
  handle moves no data by itself". The contract does not say that, and 6 of the 11 wrong false-alarm flags were real `open` lines.
  - The sentence was removed (kw-v2.1).
  - The control's io candidates judged with the old note were re-judged before any of the control's verdicts were read.
  - Perl was rerun on new files.
- **Gate:** kw-v2.1 on Perl is still under the 90% gate on both flag types. The samples are small (16 and 17 flags; the Wilson
  ranges include 90%), so estimates stay withheld.
- **Corpus limit:** only 56 unspent Perl files were left for `kw-perl4`. Further Perl reruns need more Perl in the corpus.

**Fresh parser control under kw-v2.1** (`kwc4-*`, `kwc5-*`; 73 disagreements adjudicated):
- Flag precision: miss flags 61/72 (85%), false-alarm flags 69/71 (97%).
- Natural miss flags: 5/13 (38%).
- **Specificity:**
  - **fixed:** io 66% → 92%, time_date_logic 73% → 97%, thread_sleeps 84% → 91%;
  - **regressed:** debug_prints 91% → 83%, panics_and_aborts 97% → 84%.
  - The adjudicator counted `t.Fatal` as a site and ActionCable `logger.log` as a debug print, where the judge now says no.
- **Contract questions raised for the owner** (rulings, not prompt edits):
  1. Does `Close` on a file or socket count as io? The adjudicator said yes, because it finishes the transfer.
  2. Is a wait with no time period (`wg.Wait()`) a thread_sleep? The adjudicator said no.
  3. Is `Utils.debounce` a timeout-driven deferral?
  4. Do test-framework fatal calls (`t.Fatal`) count as panics_and_aborts?

**Owner rulings and prompt kw-v3** (2026-12-11; SOP-006 amendment 4, A17–A18). The owner took all five recommendations:
- a close is cleanup, not io;
- an untimed wait is concurrency, not a sleep;
- a debounce wrapper line is not a site;
- `t.Fatal` is a panic or abort;
- `setTimeout` counts as both a sleep and concurrency.

The rulings went into the judge's notes (kw-v3) and into every adjudicator's items. They are also recorded in GitGalaxy's
`signal_contracts.py` (draft PR #10893); the Go rule gaps they expose are filed as #10894.

Status of the Go half of #10894 (measured 2026-12-16 on the 71 `.go` files of the pinned language-crucible, engine before
and after #10998, the same Prism + extractor path a scan takes): `panics_and_aborts` 178 -> 325 sites (10 -> 24 files),
the added sites being `t.Fatal` / `t.Fatalf` / `t.FailNow` / `b.Fatal` and logger Fatal calls; `concurrency` 41 -> 41 (11
files), because `wg.Wait()` and `errgroup.Wait()` were already read by `core/go_bound_calls.py` (#9921) before #10998. The
keyword-rosetta Go plant is a companion PR in that repo (its `data/go/expected_signals.json` lists neither signal yet).

On a fresh control (785 judged, 59 adjudicated):
- **Flag gate passes:** miss flags 91%, false-alarm flags 98%.
- **One prompt now passes seven families,** panics_and_aborts included (84% → 100%).
- **debug_prints still fails (83%).** Half of its errors are structured-logger `.Debug` calls the contract already
  excludes, so the next step is a note restating that exclusion, tested on a fresh control. No new ruling is needed.

## 7. Where the raw data lives

The local-llm-eval suite (local repo `~/Projects/local-llm-eval`, branch `worktree-shield-signal-tests`).

**v1 evidence,** commit `b60e967`:
- `radar/all1/`
- `radar/miss1/`
- `radar/kwc-go/`
- `radar/kwc-javascript/`
- `radar/kw-perl1/`
- the review in the appendix of `docs/agents/sop-005-006-justification.md`

**v2 evidence** (see the latest commit on the branch):
- `radar/all2/`
- `radar/kw-perl2/`
- `radar/kwc2-*/` and `radar/kwc3-*/`
- `radar/CONTROL-v2*.md`, `radar/control_score*.json` and the `control*_adjudicate_*` files
- `blind/`, which holds the author lists, reviews and look-alike lists

## Appendix: the independent review (verbatim summary as recorded)

The reviewer was a fresh agent with the drafts, code and raw data, and none of the author's conclusions. Its key numbers
were re-checked by the author with `kw_flagcheck.py` and they hold.

### Verdicts
- **SOP-005: adopt with changes.** Its "false alarm" calls are reliable (47/48). Do not publish precision numbers without
  correcting for the judge's error.
- **SOP-006: do not adopt as a measurement.** It is a candidate generator, and every flag must be confirmed before filing.

### Key findings
1. **The parser control never tested what SOP-006 files.**
   - Go had 0 true misses and 0 true false alarms: the engine matched the parser on all 186 items.
   - JavaScript had 10 true misses and 3 parser-labelled engine false alarms, all 3 likely parser errors.
   - **Precision of SOP-006's miss flags: 9/17 (53%).** Its false-alarm flags were never tested.
2. **The accuracy gate is nearly meaningless.**
   - Always answering "real" scores 84% on Go and 77% on JavaScript.
   - Several families have 0–1 parser negatives, and most negatives are easy (comments, `&` inside `&&`).
   - Judge specificity is 27/29 on Go and 42/51 on JavaScript.
   - The control lists were restricted to the oracle's own call words, which the engine was already tuned against: circular.
3. **SOP-005's audit implies a real undercount, not a slight one.**
   - 3 of 50 "real" calls were false alarms.
   - Corrected false-alarm rate is about 20% (16–29%) against the reported 15%; the judge catches about 74% of false alarms.
   - The gate checks only the false-alarm side.
4. **Perl spot-check, about 150 candidates.**
   - serialization and ipc gaps are real but overstated: imports and comments were counted as sites.
   - The reflection "0%" is wrong: `ref()` is counted under explicit_casts on purpose (a family question).
   - About half the io "misses" are counted in sibling families (cleanup, debug_prints).
   - "False alarm" calls were right only 12/18.
   - The sample is clustered: one repo (bugzilla) is 21% of candidates.
5. **Blindness and provenance.**
   - The word list was written minutes before collection, with no hash recorded and the engine checkout open.
   - It overlaps the rules (cleanup, AUTOLOAD, `*{`).
   - `symbol_table` is not a Perl word, and `close` is in two families.
6. **Transfer.** Go and JavaScript say nothing about Perl, ABAP or REXX. The Perl errors are about meaning, while the control tests
   mostly lexical cases.

### Required changes, most important first
1. **SOP-006 flags become candidates,** confirmed before filing. Validate the flags' own precision on at least 30 true misses and
   30 true false alarms, created with an ablated or older rule set, or taken from parser languages where the engine is weak.
2. **Record every family the engine counted on the line** (`engine_families`). "Counted in a sibling family" becomes its own column.
3. **Replace the accuracy gate with one on specificity:** at least 15 parser negatives per family (5 or more that are neither
   comments nor strings), with judge specificity of at least 90%.
4. **Run a stratified blind check in the target language before any report:** at least 20 per decision cell, gate at 90%.
   Withdraw `kw-perl1/REPORT.md` until then.
5. **SOP-005: score both sides of the audit,** report the corrected rate and the judge's catch rate, gate the "real" side, and fix
   the "slight" claim.
6. **SOP-006: use a neutral prompt now,** removing the "a detector fired" premise. The disagreement split is 11:4 toward "real".
7. **Weight and de-cluster:**
   - weight by `keyword_counts`, or report per word;
   - no "first word wins";
   - dedupe identical line texts;
   - cap candidates per file;
   - widen the intervals for clustering.
8. **A run manifest:** seed, arguments, model digest, engine SHA, and SHA-256 of the word list and the runner. Rerun with the v1.1
   matcher.
9. **Word-list provenance as SOP-004:** the author has no engine checkout, the hash is committed before collection, a second model
   reviews the list, and its overlap with the rules is reported.
10. **Spent samples:** once a fixer reads a seed's misses, re-measure with a new seed and a new list author.

### Errors of fact in the drafts
- The SOP-006 control counts: there are 15 disagreements (Go 3, JavaScript 12), split 11:4, not "19, 10:4".
- The matcher fix post-dates every run, so the numbers still contain `vfs.` artefacts.
- JavaScript's "true engine precision 98%" counts parser errors as engine false alarms.
- SOP-005 §3: `num_predict`, the plain retry and digest recording are not implemented in `binary_eval.ask` or `radar.cmd_judge`.
- SOP-005 §4: 47/48 leaves out 2 "unclear" labels on the false-alarm side; signal-v1 used hand-written descriptions, not the
  contract sentences, in 5 languages.

## SOP-005 v3 (2026-12-25)

Owner rulings (chart tier; grey below 30 lines; keep older values still believed correct) and the reconciliation of two
independent reviews are recorded in section 10 of `model-judged-hit-audit-protocol.md`. Data: suite runs `all1`, `all2`.
