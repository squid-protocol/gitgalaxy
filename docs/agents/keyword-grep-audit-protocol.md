# SOP-006: Keyword-Grep Audit: Recall and Precision Candidates on Real Code Without a Parser (#8863)

**Protocol ID:** `SOP-006` (version `SOP-006-v2.4`; amended 2026-12-11, see section 12; justification in section 11)
**Runner:** `kw.py` (collect, report) plus the judge, in the local-llm-eval suite; parser control `kw_control.py` and
`kw_flagcheck.py`
**Predecessors:** `SOP-004` (planted constructs), `SOP-005` (model-judged hit audit)
**Status:** draft, amended after independent review. **v2 is a candidate generator with a validated estimate, not a stand-alone
measurement.**
- Every flag it raises is confirmed before it is filed.
- A recall or precision figure is published only when the language passes the target-language check (section 8).
- The v1 runs (`kw-perl1`, `kwc-go`, `kwc-javascript`) are kept as history. The Perl report is withdrawn.

> The runner lives in the owner's local-llm-eval suite (`~/Projects/local-llm-eval`, local only); the suite commit holding each run is recorded in `docs/agents/sop-005-006-justification.md`.

---

## 1. What problem this solves

About 50 of the engine's code languages have no parser family oracle, so nothing says what the right count is on real code.
SOP-004 gives a score on code written for the test. SOP-005 gives precision on real code, but not recall, because it only looks
at what the engine already counted.

SOP-006 looks for both **misses** (sites the engine did not count) and **false alarms** (hits that are not sites) on real code, in
one language, with candidates found **independently of the engine's rules**:
1. A word list written from the language itself names, per family, the words and operators that can form a site.
2. A plain search finds every occurrence in sampled corpus files.
3. A local model judges each occurrence against the family contract.
4. Each occurrence is compared with every family the engine counted on that line.
5. Disagreements become **flags**. Flags are confirmed by an independent labeller. Estimates are corrected by the measured
   precision of the flags.

## 2. The word list (the blind artifact)

- **Format:** one file per language, `keywords/<lang>.json`, mapping `{family: [word, ...]}`, plus `_about`, `_author` and `_sources`
  (the manual sections used).
- **Provenance** (A9):
  - The list is written by an author **with no engine checkout**: a fresh agent given only the language manual or standard-library
    reference and the text of the family contracts (`signal_contracts.CONTRACTS`, exported as a plain file). It never sees the
    rules.
  - The session that runs the engine does not write the list.
- **Second-model review before collection** (A9):
  - A second model, also without the engine, reads the contracts and the list and names forms the list misses and words that are
    not real words in the language (v1's Perl list had `symbol_table`).
  - Its additions join the list before the hash is taken. They are blind too.
- **Hash first:** commit the list and record its SHA-256 in the run manifest **before** collection. Words added after seeing
  results are marked `added_after_run` and scored in a separate column, as in SOP-004.
- **Overlap report** (A9): after the run, report the share of listed words that appear literally in the family's engine rules. A
  high overlap means the list tests what the rules already do. It is reported, not gated.
- **One word, one family**, unless the contract truly covers both. A word listed in two families (v1's `close`) needs a one-line
  reason.
- **Declarations are not calls.** For each family, the author notes whether the contract counts imports and declarations (`use X`,
  `import X`, a `qw(...)` import list). The judge prompt carries that note.
- **Matching:**
  - A plain word matches as a whole word (not inside `$open_file` or `reopen`).
  - A literal token starting with a word character (`fs.`, `os.Open`) has a left word boundary, so `fs.` does not match inside
    `vfs.` (matcher v1.1).
  - Any other token (`=~`, `&`, `sub {`) matches literally.

## 3. Candidates and sampling

- **Files:** seeded random order over the corpus files of the language. Each file goes through the real pipeline once, to get the
  engine's per-line family hits.
- **Search:** every line is searched as raw text, strings and comments included, for every listed word. The judge must reject
  words in strings and comments, which also tests the engine's literal shield.
- **Sampling unit:** a `(family, word)` occurrence on a line (A7).
  - **Every** listed word on a line is an occurrence: no "first word wins".
  - Each family draws up to `x` candidates (`--per-family`), round-robin across its words from per-word reservoirs, so a common
    word cannot fill a family's quota.
- **De-clustering** (A7):
  - at most 2 candidates per family per file;
  - no repo supplies more than 20% of a family's candidates;
  - within a family, a candidate whose stripped line text matches one already drawn is dropped.
- **What each candidate records:**
  - `engine_counted`: the engine's `threat_locations[family]` includes the line;
  - `engine_families`: every family the engine counted on the line (A2);
  - the matched word and its column span.
- **Weights:** `keyword_counts.json` holds each word's total occurrences in the files read. Family estimates are weighted by word
  (section 6), because round-robin over-samples rare words.

## 4. The judge

The model, settings, manifest and runner requirements are SOP-005's (sections 3 and 4). The prompt differs (A6):

- **Prompt `kw-v1` (neutral):**
  - "The word `X` appears on the marked line. Decide whether the marked line holds a site that the contract below describes."
  - It gives the language, family, contract sentence, the declaration note (section 2), and ±8 lines of context with the line
    marked `>>>`.
  - It says nothing about whether any detector fired. v1 reused SOP-005's "a detector fired" prompt, which is false for
    engine-silent candidates. In the control the disagreements leaned 11 to 4 toward "real", which fits a push from that premise.
- SOP-005 keeps signal-v1, because there the engine did fire.

## 5. Outcomes per candidate

| Model says | Engine counted the family on the line? | Outcome |
|---|---|---|
| real | yes | agree-real |
| not a site | no | agree-no |
| real | no, but counted it in another family | **sibling**: a family-assignment question for the owner, never a miss (A2) |
| real | no family at all | **miss flag** |
| not a site | yes | **false-alarm flag** |

Each candidate is compared at line level. A different word on the same line can make a candidate look counted. The recorded span
lets a reviewer check that.

## 6. Estimates

Engine recall and precision are estimated **on the listed forms only**:
- recall: of the sites written with listed words, the share the engine counted;
- precision: of the engine's hits on lines holding a listed word, the share that are sites.

1. **Per word:** within each word, count agree-real, miss flags and false-alarm flags.
2. **Correct for flag error:** each flag type is weighted by its measured precision. Use the target-language check (section 8)
   where it exists, else the parser control (section 7). Agreements are weighted by the judge's measured agreement precision. A
   flag that has been confirmed one by one uses its label instead.
3. **Weight by word:** combine the per-word figures using `keyword_counts`. Report per word too.
4. **Intervals:** a bootstrap that resamples by repo (by file when there are fewer than 5 repos) and carries the flag-precision
   uncertainty.

Sibling outcomes are left out of both recall and precision and reported on their own. Engine hits on unlisted words are out of
scope here; SOP-005 covers those.

## 7. Validity control (required): the same procedure where a parser knows the answer

The procedure runs unchanged in languages that **have** a tree-sitter family oracle, and the parser labels every candidate
(`kw_control.py`). The control must test what SOP-006 files: the flags (A1).

- **The control must contain disagreements:** at least 30 true misses and 30 true false alarms (by the parser), pooled across the
  control languages. Ways to get them, in order of preference:
  - (a) control languages and families where the engine is known to be weak (in v1, JavaScript io had 8 true misses);
  - (b) an **ablated engine**: the same engine with a recorded set of patterns removed from a family's rule (making misses) or its
    literal shield turned off (making false alarms), with the ablation recorded in the manifest. The ablation may be
    **simulated** (`kw_control.py ablate`):
    - The `kw-v1` judge never sees whether the engine counted a line, so its verdict does not depend on the engine flag.
    - Rewriting `engine_counted` for the ablated words after judging therefore gives exactly the flags a really ablated engine
      would have produced on the same lines.
    - Words are chosen from **parser labels only, never from verdicts**: for misses, the words with the most parser-real lines
      the engine counted; for false alarms, the words with the most parser-negative lines it did not count.
    - The choice is recorded in `ablation.json`. Flag precision is also reported on the natural, un-ablated candidates alone.
  - (c) an older engine commit with known gaps.

  Ablated and old runs test the judge, not the engine, so they never produce engine findings.
- **The control's word lists** come under the section 2 provenance rule. They are limited to words the parser can rule on, so
  they are partly circular: the engine was tuned against these oracles. That is why the disagreements come from (a)–(c), not from
  chance.
- **Parser label errors** (A1): every judge-versus-parser disagreement is read by a third party (a person or a fresh agent) and
  ruled "parser wrong", "judge wrong" or "contract question". Both raw and adjudicated numbers are reported. In v1 about half the
  disagreements were the parser's errors: JavaScript `>>>` missing from the oracle's bitwise set, `QUnit.test` matched as a regex
  call, and template or pre-processed files.
- **Gates** (A3), all on adjudicated labels:
  - **Flag precision:** miss flags at least 80% confirmed and false-alarm flags at least 80% confirmed, each on 30 or more flags.
  - **Judge specificity,** per family: at least 15 parser negatives, of which 5 or more are neither in a comment nor in a string;
    specificity at least 90%.
  - **Baseline:** report the accuracy of a judge that always says "real". Overall accuracy is reported but is **not** a gate, because
    a constant judge can pass it.

  A family that fails is excluded from SOP-006 in every language until the prompt is fixed.

**v1 control result** (`radar/kwc-go`, `radar/kwc-javascript`; the corrected figures are in the justification record):
- **Go:** 186 candidates, with 0 true misses and 0 true false alarms. It could not test the flags.
- **JavaScript:** 225 candidates.
  - Miss flags: 9 of 15 confirmed by the parser.
  - The 3 parser-labelled false alarms were all parser errors.
- **Overall flag precision: 9/17 (53%), a fail.**
- **Judge specificity:** 27/29 (Go) and 42/51 (JavaScript). Too few negatives in most families.
- **Always-"real" baseline:** 84% (Go) and 77% (JavaScript).
- **Disagreements:** 15 (Go 3, JavaScript 12), split 11 "judge real" to 4.
- The v1 runs predate matcher v1.1, so the JavaScript io sample includes `vfs.` artefacts.

**v2.1 control result** (2026-12-10; `radar/CONTROL-v2-v21.md`, `radar/control_score-v21.json`):
- **Runs:**
  - `kwc2-go` and `kwc2-javascript` use the blind lists, filtered to parser-rulable words.
  - `kwc3-go` and `kwc3-javascript` use the look-alike lists (A12).
  - 1,044 judged candidates in all, with prompt `kw-v1`.
- **Simulated ablation** at random (A11). In all, 105 judge-vs-parser disagreements were adjudicated blind.
- **Flag gate: PASS.**
  - Miss flags confirmed 93/106 (88%, 80–93).
  - False-alarm flags confirmed 116/121 (96%, 91–98).
  - On natural, un-ablated flags only: misses 13/22 (59%) and false alarms 17/19 (89%). The natural miss flags are weak, and come
    mostly from io and time look-alikes.
- **Agreements:** agree-real confirmed 509/520 (98%); agree-no confirmed 254/254 (100%).
- **Per-family specificity gate:**

  | Family | Result |
  |---|---|
  | bitwise_ops | **PASS**, 100% |
  | panics_and_aborts | **PASS**, 97% |
  | regex_execution | **PASS**, 95% |
  | closures | **PASS**, 92% |
  | debug_prints | **PASS**, 91% |
  | thread_sleeps | fail, 84% |
  | time_date_logic | fail, 73% |
  | io | fail, 66% |
  | short_circuit | fail: 100%, but all 32 negatives are in comments |

- **Consequence:**
  - io, time_date_logic and thread_sleeps are **excluded from SOP-006 in every language** until the judge passes the control:
    the judge reads in-memory reads as io, `time.Duration` used as a type as time logic, and `wg.Wait()` as a sleep.
  - short_circuit is unscored until a control holds at least 5 negatives in code.
  - The other five families may be run.
- **Greedy ablation** (most-counted words first; superseded) scored 61/61 and 62/67. Random ablation was adopted because greedy
  picks the easiest words.

**kw-v2.1 control result** (2026-12-11; prompt `kw-v2` with the v2.1 io note; fresh seeds `kwc4`/`kwc5`, earlier control files
excluded; 73 disagreements adjudicated blind; `radar/CONTROL-v2-kwv21.md`):
- **Flag gate: PASS.** Miss flags confirmed 61/72 (85%); false-alarm flags confirmed 69/71 (97%).
  - On natural flags only: misses 5/13 (38%), false alarms 18/20 (90%). Natural miss flags remain weak and few.
- **Specificity** (against v2.1 under kw-v1):

  | Family | kw-v1 | kw-v2.1 | Gate |
  |---|---|---|---|
  | io | 66% | **92%** | PASS |
  | time_date_logic | 73% | **97%** | PASS |
  | thread_sleeps | 84% | **91%** | PASS |
  | bitwise_ops | – | 100% | PASS |
  | closures | – | 95% | PASS |
  | regex_execution | – | 98% | PASS |
  | debug_prints | 91% | **83%** | **regressed, fail** |
  | panics_and_aborts | 97% | **84%** | **regressed, fail** |
  | short_circuit | – | 97% | fail (0 negatives in code) |

- **Consequence:**
  - **Under kw-v2.1:** io, time_date_logic, thread_sleeps, bitwise_ops, closures and regex_execution may be run;
    debug_prints and panics_and_aborts may not.
  - **Under kw-v1:** the reverse holds for those two families.
  - A run uses one prompt per family as recorded in the manifest. Mixing prompts by family is allowed only with each family's
    control result cited.

**A family must pass this control, under the prompt it will be judged with, before any SOP-006 estimate is published for it.**

## 8. Target-language check (required before any report in that language)

- **Labeller:** an independent labeller, blind to the model verdict and the engine flag, labels a **stratified** sample: at least
  20 miss flags, 20 false-alarm flags, 10 agree-real and 10 agree-no (all of them if a stratum has fewer) (A4).
- **Gate:** each flag stratum confirmed at least 90%, from the lower of the measured share and its count. Otherwise the language
  gets no estimate; only the confirmed flags are reported, as findings.
- **The labels feed the correction** in section 6, step 2.
- **Rare languages:** if the labeller is unsure on more than 10% of items, add a one-page language sheet (syntax reference) to the
  judge and labeller prompts and rerun.

## 9. Procedure

1. Write and review the word list (section 2). Commit it, and record its hash.
2. `./engpy.sh kw.py collect --run <run> --lang <lang> --per-family <x>` writes `hits.jsonl`, `keyword_counts.json` and
   `manifest.json`. The manifest holds the seed, arguments, engine SHA, model digest, list hash, runner hashes, matcher version and
   prompt version (A8).
3. Judge with prompt `kw-v1`, writing `verdicts.jsonl`.
4. `python3 kw.py report --run <run>` writes `REPORT.md`, marked **UNVALIDATED** until step 5 passes.
5. Run the target-language check (section 8). Then rewrite the report with the corrected estimates, or with the confirmed flags
   only.
6. **Confirm every flag before it is filed** (A1). A miss or false alarm enters an issue only with a confirmed label and a quoted
   line. Sibling outcomes go to the owner as questions.

## 10. What to do with the results

- **Filing,** as in SOP-005 section 6:
  - one checklist issue per run, with confirmed misses and confirmed false alarms as separate lines;
  - contract and family-assignment questions go to the owner;
  - each validity-chart entry carries `"protocol": "SOP-006-v2"`, the list hash and the manifest.
- **Spent samples** (A10):
  - Once someone fixing the engine reads a run's flags, that run is spent for its language.
  - Re-measuring after a fix uses a new seed, files not in the spent run, and, where possible, a list reviewed by a new author.
  - A re-measure on the spent sample is reported as a regression check, never as the new score.

## 11. Justification and evidence

Every claim, gate and amendment in this SOP is backed by the record below. If this SOP is changed, add a matching amendment
(section 12) and update the justification record in the same PR.

- **Justification record:** `docs/agents/sop-005-006-justification.md`. It holds:
  - the independent review (verdicts, findings and the ten required changes);
  - the author's re-check of the review's control numbers (`kw_flagcheck.py` output);
  - the v1 control tables;
  - the withdrawn Perl findings;
  - where each amendment answers the review.
- **Related filings:**
  - Miss-radar checklist (the free-search approach, whose low precision led to SOP-006):
    https://github.com/squid-protocol/gitgalaxy/issues/10807
  - SOP-005 misfire checklist: https://github.com/squid-protocol/gitgalaxy/issues/10796
- **Raw data:** in the local-llm-eval suite (`radar/kwc-go/`, `radar/kwc-javascript/`, `radar/kw-perl1/`, `radar/miss1/`). The record
  gives the suite commit that holds them.
- **Parent goal:** keyword-family validity, https://github.com/squid-protocol/gitgalaxy/issues/8863

## 12. Amendment log

**Amendment 1 (2026-12-10), v1 → v2,** after the independent Opus review:

| # | Change | Why (review finding) |
|---|---|---|
| A1 | Flags are candidates, confirmed before filing; the control must hold at least 30 true misses and 30 true false alarms; parser disagreements are adjudicated | The v1 control had almost no true disagreements; flag precision was 9/17 (53%); about half the judge-vs-parser disagreements were parser errors |
| A2 | Record `engine_families`; add the *sibling* outcome | Perl io "misses" were counted as cleanup or debug_prints; reflection "misses" were `ref()` under explicit_casts |
| A3 | Gate on flag precision and per-family specificity (15 or more negatives, 5 or more not comment or string); report the always-"real" baseline; drop the accuracy gate | Always answering "real" scored 84% and 77%; several families had 0–1 negatives |
| A4 | A stratified target-language check before any report | Perl false-alarm calls were right 12/18; the Go and JavaScript control does not transfer to rare languages |
| A5 | Correct estimates for flag error, weight by word, bootstrap by repo | Raw estimates looked accurate only because disagreements were rare |
| A6 | Neutral prompt `kw-v1` | v1 told the judge "a detector fired" on engine-silent lines; disagreements leaned 11:4 toward "real" |
| A7 | All words per line; at most 2 per family per file; 20% repo cap; duplicate-line removal | "First word wins" hid words; one repo was 21% of the Perl sample; 38 candidates repeated their line text |
| A8 | Run manifest; matcher v1.1 | v1 recorded no hashes; the matcher fix post-dated every v1 run |
| A9 | List written without an engine checkout; second-model review; hash before collection; overlap report; declaration note | The Perl list was written minutes before collection, by a session with the engine open, and overlapped the rules |
| A10 | Spent-sample rule | Re-measuring on a sample a fixer has read overstates the fix |

**Amendment 2 (2026-12-10), v2 → v2.1,** after the first v2 control:

| # | Change | Why |
|---|---|---|
| A11 | Simulated ablation picks eligible words in **seeded random order**, not most-counted first | Greedy ablation picked the easiest words (`func(`, `throw`), which flattered miss-flag precision (61/61) |
| A12 | The control adds blind **look-alike lists** (`added_after_run`, written by a fresh agent from the contracts only, committed before collection); look-alike words are not parser-filtered, and every judge-vs-parser disagreement is adjudicated | Without them only 1 of 9 families had 15 or more parser negatives, so the specificity gate could not be tested |
| A13 | Families that fail the specificity gate are excluded from SOP-006 in all languages (io, time_date_logic, thread_sleeps); short_circuit is unscored until it has negatives in code | The look-alike control showed the judge's specificity at 66–84% on those families |

**Amendment 3 (2026-12-11), v2.1 → v2.2,** after testing a sharper prompt:

| # | Change | Why |
|---|---|---|
| A14 | Prompt `kw-v2`, a sharper prompt with three parts: (a) general rules for every family (names, comments and strings, types, same-named methods); (b) per-family notes that only **restate** the contract for io, time_date_logic, thread_sleeps, debug_prints and reflection; (c) a one-page language sheet (`sheets/<lang>.md`, written blind). The notes' hash is recorded in the manifest | The v2.1 control showed the judge confusing look-alikes for sites in those families |
| A15 | A family note must not narrow or widen the contract; any note change is a new prompt revision, tested on a **fresh** sample | kw-v2's first io note ("opening or closing a handle is not io") narrowed the contract. Perl false-alarm flags fell to 9/20, so the note was removed (kw-v2.1) and Perl rerun on new files |
| A16 | The control gate is per family **and per prompt**; a run may use different prompts for different families only by citing each family's control result | kw-v2.1 fixed io, time and sleeps (to 92–97%) but regressed debug_prints and panics (to 83–84%) |

**Amendment 4 (2026-12-11), v2.2 → v2.3,** owner contract rulings:

| # | Change | Why |
|---|---|---|
| A17 | **Owner contract rulings** (2026-12-11), given to the judge (prompt `kw-v3`) **and** to every blind labeller and adjudicator (`kw.RULINGS`): (1) closing a file, socket or connection is **cleanup, not io**; (2) waiting for other threads with no time limit (`wg.Wait()`, join, await) is **concurrency, not a sleep**; (3) a debounce or throttle **wrapper** line is not a site; (4) a test-framework fatal call (`t.Fatal`, `t.FailNow`) **is** a panics_and_aborts site, while a conditional assertion is not; (5) a timer call (`setTimeout`/`setInterval`) counts as **both** thread_sleeps and concurrency | The kw-v2.1 control's disagreements and both regressions turned on these readings. The cleanup and concurrency contracts already name close and await, so (1) and (2) follow their wording. These rulings also apply to the engine's own contracts (`signal_contracts.py`) |
| A18 | Prompt `kw-v3` = kw-v2.1 + the rulings as family notes, with the debug_prints note dropped. kw-v1 passed debug_prints without that note, and the family regressed with it. kw-v3 is tested on a fresh control before use | One prompt for every family is the goal; per-prompt mixing (A16) is the stopgap until kw-v3 passes |

**kw-v3 control result** (2026-12-11; fresh seeds `kwc6`/`kwc7`, every earlier control file excluded; 785 judged; 59
disagreements adjudicated blind **with the owner's rulings**; `radar/CONTROL-v2-kwv3.md`):
- **Flag gate: PASS.** Miss flags confirmed 85/93 (91%); false-alarm flags confirmed 53/54 (98%).
  - On natural flags only: misses 4/11 (36%), false alarms 8/9.
- **Specificity under one prompt.** These families pass:

  | Family | Specificity |
  |---|---|
  | bitwise_ops | 100% |
  | closures | 96% |
  | io | 90% |
  | panics_and_aborts | **100%** (was 84% under kw-v2.1) |
  | regex_execution | 100% |
  | thread_sleeps | 90% |
  | time_date_logic | 95% |

  - **debug_prints still fails at 83%** (29/35). Its six false accepts:
    - three structured-logger `.Debug` calls, which the contract already excludes as telemetry;
    - two Python `print` calls inside a JavaScript string;
    - one `console.warning` (a misspelled, nonexistent method).
  - **short_circuit** still has no negatives in code.
- **Consequence:**
  - kw-v3 is the prompt for **seven families**.
  - debug_prints stays on kw-v1 under A16 until a note restating its telemetry exclusion passes a fresh control.
  - short_circuit stays unscored.
