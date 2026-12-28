---
description: "| Metric | Value |"
---
# JCL (IBM z/OS JCL)

## 1. At a glance

| Metric | Value |
| :--- | :--- |
| **Status** | production |
| **Target Version** | IBM z/OS JCL |
| **Lexical Family** | line_exclusive (with a dedicated `//*` whole-line stripper — see §10) |
| **Rules Wired** | 21 / 30 |
| **Extraction tests** | 42 |
| **Strict tests** | 100 |

## 2. Identification surface

- **Extensions**: `.jcl`, `.prc`, `.bms`, `.idcams` (#5089: an IDCAMS SYSIN member, read for its DEFINE CLUSTER / AIX / PATH `vsam_defines`)
- **Exact matches**: (none)
- **Discriminators**: `.cbl`, `.cob`, `.cpy`
- **Shebangs**: (none)

## 3. What GitGalaxy detects

**Topology & Structure**
- `branch`: Matches conditional structures like `IF`, `ELSE`, `ENDIF`.
- `args`: Matches step parameters (`PARM=`) and proc arguments (`PROC ...`).
- `structural_boundaries`: Matches structural statements and commands (`DD`, `INCLUDE`, `SET`, `PROC`, `PEND`).
- `func_start`: Matches JCL EXEC steps.
- `class_start`: Matches JCL JOB cards.

**Safety & Risk**
- `high_risk_execution`: Matches `PGM=` naming a program whose purpose is to execute **caller-supplied commands** — TSO/E batch (`IKJEFT01`/`IKJEFT1A`/`IKJEFT1B`), the z/OS UNIX launchers (`BPXBATCH`/`BPXBATSL`/`BPXBATA2`/`BPXBATA8`/`AOPBATCH`), the REXX interpreter (`IRXJCL`) and batch `SDSF`. Narrowed by [#2751](https://github.com/squid-protocol/gitgalaxy/issues/2751) from a bare `PGM=<anything>`, which counted every step (188 of the corpus's 376 `EXEC` statements: `IEFBR14` 26, compilers and the linker 26, copy/catalog utilities 28) — running a program is what a step *is*, and no other language's rule counts "runs a command". Now 61 hits in 48 files, all `IKJEFT01` on this corpus.
- `safety`: Matches `COND=` return-code tests (JCL's step error-handling); the bare bypass forms are excluded by lookahead. Added by [#2610](https://github.com/squid-protocol/gitgalaxy/issues/2610).
- `safety_bypasses`: Matches `COND=EVEN` / `COND=ONLY` (run the step despite a prior abend — JCL's native ignore-the-error idiom). The combined form `COND=((4,LT),EVEN)` deliberately counts **both** safety and bypass: it carries a real RC test and a run-after-abend bypass at once. Added by #2610.

**Resource Management**
- `io`: Matches dataset definitions and I/O routing such as `DSN`, `DSNAME`, `SYSOUT`, `SYSPRINT`, `DISP=`.
- `cleanup`: Matches `DELETE` as a dataset's **normal-termination** disposition — `DISP=(MOD,DELETE,DELETE)`, `DISP=(OLD,DELETE)`, `DISP=(,DELETE)` — JCL's teardown idiom (`IEFBR14` + `DISP=(MOD,DELETE,DELETE)` is how a batch job deletes a dataset). Added by [#2749](https://github.com/squid-protocol/gitgalaxy/issues/2749), reversing #2610's rejection on the terms #2733 set for `sync_locks`: a narrow subset (36 of the corpus's 533 `DISP=` occurrences, 13 of 186 files) with an accepted, test-pinned overlap — every hit is also an `io` hit, and the OLD/MOD forms are `sync_locks` hits too. The abnormal-termination positional of an allocation (`DISP=(NEW,CATLG,DELETE)`, 12 more) is excluded: a conditional disposition on a *create* is not teardown.
- `sync_locks`: Matches `DISP=OLD` / `DISP=MOD` — the dispositions that request an **exclusive system ENQ** on a dataset, z/OS's native serialization idiom (`DISP=SHR` requests shared access and `DISP=NEW` allocates, so neither counts). Added by [#2733](https://github.com/squid-protocol/gitgalaxy/issues/2733). Every hit is also an `io` hit, since `io` counts the bare `DISP=` keyword; that overlap is accepted deliberately because the shape is narrow (48 hits in 15 of the corpus's 186 `.jcl`/`.prc`/`.bms` files, ~9% of its 525 `DISP=` occurrences; 429 of the remaining 477 are `DISP=SHR` and the other 48 allocate — `DISP=(NEW,…)`, or an omitted first positional that defaults to it) and the two meanings genuinely differ, the same way `COND=((4,LT),EVEN)` counts both `safety` and `safety_bypasses`. #2749 later took the same route for `cleanup`'s DELETE subset.

**State Mutation**
- `state_mutation`: Matches JCL symbolic variable assignments via `SET`.
- `globals`: Matches the job-scoped declarations — `//JOBLIB DD` (the program search library for every step; its step-scoped twin `STEPLIB` does not count), a `// SET` symbol (readable by every later statement; its scoped twin is a `PROC` parameter) and `// EXPORT SYMLIST=`. Added by [#2750](https://github.com/squid-protocol/gitgalaxy/issues/2750). `SET` is also `state_mutation`, the same dual dockerfile's `ENV` carries; `JOBLIB` is also an `io` hit and a dependency edge, which is right — a JOBLIB is a dependency of every step. 73 hits in 45 corpus files (JOBLIB 32, SET 39, EXPORT 2).

**Architecture & Domain Sensors**
- `api`: Matches `//name PROC` — a cataloged or in-stream procedure, the callable surface that `EXEC name` / `EXEC PROC=name` in other members invoke (the [api contract](../api_rule_contract.md)'s fallback family; the call site is a reference and does not count). Added by [#2748](https://github.com/squid-protocol/gitgalaxy/issues/2748). 13 declarations in 13 corpus files, invoked by 185 of its 376 `EXEC` statements.
- `import`: Matches JCL includes (`INCLUDE`).
- `_dependency_capture`: Captures the `MEMBER=` name for the dependency graph, as well as dataset names in `DD` statements. A `JCLLIB ORDER=` library is a PROC/INCLUDE search path, not a dataset a step reads, so it is not captured (#7065).
- `ownership`: Matches ownership/maintainer comments like `//* Author:` (counted on the comment stream since #2610 — previously it only worked by accident on the code stream, see §10).
- `telemetry`: Matches `MSGLEVEL=` / `MSGCLASS=` (job-log verbosity and routing — JCL's observability dials). Added by #2610.
- `planned_debt` / `fragile_debt`: The shared `GLOBAL_PLANNED_DEBT` / `GLOBAL_FRAGILE_DEBT` comment-anchored patterns (same wiring as cobol) — a `//* TODO ...` / `//* HACK ...` banner in a job deck now counts. Added by #2610; structurally dead before it because JCL's comment stream was always empty (§10).
- `dead_code`: Matches a JCL statement commented out by turning `//` into `//*` (`//*STEP1   EXEC PGM=IEFBR14`), distinguished from an ordinary prose banner that merely contains the keyword. Added by [#2732](https://github.com/squid-protocol/gitgalaxy/issues/2732).
- `spec_exposure`: Matches the generic traceability tag in a `//*` comment (`//* [SPEC-4412] ...`). Added by #2732.

## 4. What GitGalaxy explicitly does not track

- `concurrency`: None — steps within a job execute strictly sequentially; parallelism lives in JES scheduling, outside the language's own syntax.
- `ui_framework`: None.
- `closures`: None.
- `decorators`: None.
- `generics`: None.
- `comprehensions`: None.
- `scientific`: None.
- `reflection_metaprogramming`: None.
- `debug_prints`: None.
- `doc`: None — no structured header-comment idiom is attested in the corpus (0 of its 1,610 `//*` lines carry a `Description:`/`Purpose:`-style key; the structured lines are copyright/SPDX banners). `test`: None — no native testing concept (`TYPRUN=SCAN`/`IEBCOMPR` do not appear in real decks either). Both re-checked 2026-09-05.

## 5. Known limitations (accepted, not fixed)

None currently. ([#2415](https://github.com/squid-protocol/gitgalaxy/issues/2415) — `aperture.py`'s
`infra_path_pattern` had no left word boundary, so `MAPGEN.jcl` (matched `gen`) and `DBRMLIB.jcl`
(matched `lib`) were dropped before extraction — was found by the §9 manual-verification pass and
**fixed**; see §9.)

## 6. Test depth

- **Extraction-gauntlet tests**: 42 cases in `tests/extraction/languages/test_jcl.py`
- **Strict-signature tests**: 100 cases in `tests/extraction/languages/test_jcl_strict.py`
  (51 → 65 with #2610's COND-partition semantics, JES3-guard and ReDoS detonation cases;
  65 → 74 with #2732's `dead_code`/`spec_exposure` rules; 74 → 80 with #2733's `sync_locks`
  disposition partition, io-overlap pin and ReDoS case; 80 → 100 with #2748–#2751's `api`,
  `cleanup`, `globals` and narrowed `high_risk_execution` — per-rule partitions, overlap pins,
  one end-to-end deck through prism + splice, and ReDoS detonations)

## 7. Relevant closed work

- **Epic-level hardening passes vs real bugs**:
  - [#850](https://github.com/squid-protocol/gitgalaxy/issues/850): Extraction hardening: jcl
  - [#590](https://github.com/squid-protocol/gitgalaxy/issues/590): Strict parsing tests: `jcl` structural signatures
- **Cross-language fixes**:
  - [#1975](https://github.com/squid-protocol/gitgalaxy/issues/1975): jcl and m4 (and possibly makefile) have the same Mode B brace-search func_start recall bug as dockerfile/abap/scheme

## 8. Real-world evidence

- [`jcl-assess`](https://github.com/squid-protocol/gitgalaxy-raw-output/blob/main/v2.4.7/jcl-assess/jcl-assess_galaxy_llm.md) - A dedicated assessment project demonstrating pure JCL scanning.
- [`cics-genapp`](https://github.com/squid-protocol/gitgalaxy-raw-output/blob/main/v2.4.7/cics-genapp/cics-genapp_galaxy_llm.md) - IBM's standard CICS General Insurance Application sample, showcasing JCL operating alongside COBOL in a larger mainframe system.
## 9. Manual verification (no comparison tool)

JCL has no tree-sitter or ctags parser available for the tri-comparison tool, so its precision
and recall are verified by hand and recorded in `docs/self_scan/manual_verification.json` (read
directly by `tri_comparison_chart.py` to render the `**` marker and award GitGalaxy's badge). See
`docs/self_scan/how_to_investigate_a_discrepancy.md` for the methodology and the
`tri-comparison-ledger-sweep` skill's manual-verification fallback for the procedure.

### 2026-08-30: re-verified against the v1.2.0 corpus expansion

`language-crucible` v1.2.0 (pin bumped in [#2478](https://github.com/squid-protocol/gitgalaxy/pull/2478))
added one `.jcl` file — `cics-java-jcics-samples/etc_VSAM_DEFVSAM.jcl`, an IDCAMS VSAM-cluster
define job — bringing JCL's corpus to **186 `.jcl` files across 6 repos** (185 pipeline-scanned).
#2478 bumped the pin without refreshing `manual_verification.json`, so the 2026-08-29 record
(`375 / 117`) went stale against the pinned corpus and JCL's precision panels dropped back to a
bare `0/376` / `0/118` with no badge. This pass re-established the record.

**Method.** The same three independent readings as the 2026-08-29 pass, over the whole v1.2.0
corpus: GitGalaxy's own `func_start` / `class_start` regex; an independent line scanner sharing no
implementation; and a `gitgalaxy scan --db-only` pipeline cross-check (`struct_*` vs. `*_count` vs.
`function_data` / `class_data` row counts), per file.

| Signature | Corpus truth | Independent scanner | Pipeline | False positives | Misses |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `func_start` (EXEC steps) | **376 / 376** | 376 | 376 | 0 | 0 |
| `class_start` (JOB cards) | **118 / 118** | 118 | 118 | 0 | 0 |

- The single new file contributes exactly **one EXEC step** (`//DEFINE EXEC PGM=IDCAMS`) and
  **one JOB card** (`//DEFVSAM JOB`). Its instream IDCAMS control statements (`DELETE`,
  `DEFINE CLUSTER`) between `//SYSIN DD *` and `/*` are correctly **not** matched — the same
  SYSIN-payload rejection the 2026-08-29 pass verified, holding on new content.
- Net effect of the v1.2.0 expansion is `+1 / +1`. No engine change, no new defect, no
  regression: every other JCL count is identical to the 2026-08-29 reading, and per-file
  `struct_*` still equals the raw regex count on every scanned file.
- `DFH$SIP1.jcl` remains the one correctly-unscanned `.jcl` (SIP parameter deck, `*`-prefixed
  lines, zero real signatures).

**Chart records** (`manual_verification.json`, `2026-08-30`): Functions `376 / 376`, Classes
`118 / 118`. Args unchanged — still `none`-granularity, no entry.

### 2026-08-29: re-verified against the v1.1.0 corpus expansion

`language-crucible` v1.1.0 (pin bumped in [#2398](https://github.com/squid-protocol/gitgalaxy/pull/2398))
grew JCL's corpus from **3 files** to **185 `.jcl` files / ~8.7k lines** across five IBM
mainframe sample repos (`cash-account-cobol`, `cics-banking-sample-application-cbsa`,
`cics-genapp`, `cobol-programming-course`, `zopeneditor-sample`). The 2026-08-23 3-file record
(3/3/1) went stale, dropping JCL's precision panels to a bare `0/370` / `0/116` with no badge.
This pass re-established the record against the full corpus.

**Method.** Two independent readings per signature, sharing no implementation:

1. GitGalaxy's own `func_start` / `class_start` regexes applied directly to raw source text
   across all 185 files.
2. An independent line scanner (skip any line starting `//*`; `^//([A-Za-z0-9#$@]{1,8})\s+JOB\b`
   for JOB cards, `^//([A-Za-z0-9#$@]{0,8})\s+EXEC\s` for EXEC steps).

Plus a step-2b pipeline cross-check: `file_data.struct_func_start` / `struct_class_start` from a
real `gitgalaxy scan --db-only` run, per file, against the raw regex count.

| Signature | Corpus truth | Independent scanner | False positives | Misses | Pipeline (`struct_*`) vs. raw, per scanned file |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `func_start` (EXEC steps) | **375 / 375** | 375 | 0 | 0 | identical on all 184 scanned files |
| `class_start` (JOB cards) | **117 / 117** | 117 | 0 | 0 | identical on all 184 scanned files |

- **100% precision, 100% recall** for both signatures across the whole corpus. GitGalaxy
  correctly rejects every `//*`-commented JOB/EXEC line, every keyword buried in inline SYSIN
  card data, and the `//<CMASAPPL> JOB` angle-bracket template placeholder in `sampcma.jcl` /
  `sampwui.jcl`. A naive `^//\S+\s+JOB` grep's 15 extra "hits" are all such noise.
- **Extraction path is clean.** For every one of the 184 files the pipeline scans, the raw regex
  count equals `struct_*` exactly — no `prism.py` comment-splitter corruption, no `detector.py`
  body-slicing drop. Mode A (greedy-to-next-label) slicing is correct for JCL, which has no
  brace-delimited bodies. `DFH$SIP1.jcl` is the one `.jcl` file not scanned, correctly: it is a
  SYSIN parameter deck (`*`-prefixed lines, no `//` statements) with zero real signatures.

**One engine defect found and fixed**
([#2415](https://github.com/squid-protocol/gitgalaxy/issues/2415)): `aperture.py`'s
`infra_path_pattern` "Semantic Path Shield" had an optional `[-_./\\]?` prefix and no left word
boundary, so an infra word (`gen` / `lib` / `out` / `test` / `spec` / `build` / …) matched as the
*suffix* of any path component sitting right before a `.` or `/` — `MAPGEN.jcl` (`gen`),
`DBRMLIB.jcl` (`lib`) — dropping those files at the perimeter before extraction. Not JCL-specific:
the same pass fixed 23 wrongly-excluded files across 12 languages (`codegen.c`, `layout.html`,
`autogen.sh`, `Alamofire.podspec`, `speedtest.tcl`, `CommonLibrary.psm1`, …). Fixed by requiring
a real left boundary (`(?:^|[-_./\\])`); both golden masters re-blessed in the same PR.

**Chart records** (`manual_verification.json`, keyed to GitGalaxy's live claim count as the
staleness anchor — a PRECISION record):

- **Functions (EXEC steps)**: `375 / 375` verified — every EXEC step the engine extracts is a
  real one, and nothing real is missed anywhere in the corpus. (Was `370 / 370` before #2415's
  fix restored `MAPGEN.jcl` / `DBRMLIB.jcl`.)
- **Classes (JOB cards)**: `117 / 117` verified — same standard. (Was `116 / 116` pre-fix.)
- **Args**: JCL `func_start` matches `EXEC` job steps, a document-structural marker with no
  parameter-list concept at any granularity (`ARGS_GRANULARITY["jcl"] == "none"`). The chart
  shows GitGalaxy's raw `PARM=` / PROC-symbolic signal count with the granularity marker and no
  `**` — there is nothing to verify, so JCL carries no `args` entry in `manual_verification.json`
  (same as `dockerfile`, the other `none`-granularity gg-only language). The 2026-08-23 `1/1`
  args entry was removed. For the record, GitGalaxy's `args` regex matches 28 real `PARM=`
  strings / PROC symbolic-parameter declarations across the full corpus, zero spurious. Two
  known, accepted proxy imprecisions, neither worth its own issue since the metric is `none`:
  (1) the line-anchored `args` regex only sees `PARM=` when it sits on the `EXEC` line itself, so
  ~16–18 `//` continuation-line `PARM=(...)` occurrences (`asmmap.jcl`, `BATCH.jcl`, `CICS.jcl`,
  `CICSTS56.jcl:45`, `cobol.jcl:68`, `defdrep.jcl:39`, …) are not counted; (2) the per-step
  `Occurrence.args` values feeding `gg_args_found` (`24‡`) are `0` for 352 steps, `1` for 17
  (a `PARM=` is present), and `7` for one — `ZOSCSEC.jcl`'s `BPXIT` step, a mild over-count where
  Mode A's unbounded args search (see [#1973](https://github.com/squid-protocol/gitgalaxy/issues/1973))
  sweeps a multi-line `PARM='SH chmod …'` string.

  *(Update: both proxy imprecisions above were subsequently fixed — continuation-line `PARM=` by
  [#2482](https://github.com/squid-protocol/gitgalaxy/issues/2482)'s bounded continuation-hop
  addition to the `args` regex, and the `BPXIT` sweep by
  [#2483](https://github.com/squid-protocol/gitgalaxy/issues/2483)'s args-count bound. The dated
  records above are kept as written; the metric remains `none`-granularity either way.)*

## 10. Rosetta cross-language consistency (control-corpus capstone)

This section is the [keyword-rosetta](https://github.com/squid-protocol/keyword-rosetta)
counterpart of §9: where §9 asks "is JCL extraction *accurate* on real code?", the rosetta
control corpus asks "does GitGalaxy measure *identical planted intent* the same in JCL as in the
other 45 languages?" — every deviation from the 46-language median is measured bias, tracked in
[#2581](https://github.com/squid-protocol/gitgalaxy/issues/2581) (epic
[#2560](https://github.com/squid-protocol/gitgalaxy/issues/2560)) and validated in the corpus's
[deviation ledger](https://github.com/squid-protocol/keyword-rosetta/blob/main/deviation_ledger.json).

**Summary (2026-08-31).** JCL went from **13🔴 / 7🟡** out-of-band metrics (4th-worst of 46) to
**6🔴 / 8🟡** (mid-pack) in one pass: gitgalaxy [#2610](https://github.com/squid-protocol/gitgalaxy/issues/2610)
(PR [#2611](https://github.com/squid-protocol/gitgalaxy/pull/2611)) plus keyword-rosetta
[PR #4](https://github.com/squid-protocol/keyword-rosetta/pull/4). The 20 tracked deviations
decomposed into exactly five causes, each with a different fix path — recorded here because the
*taxonomy* is the reusable part (see the keyword-rosetta `rosetta-language-sweep` skill):

1. **One real engine bug** (#2610, fixed): prism never stripped `//*` comments — jcl's
   `line_exclusive` delimiter list is deliberately empty (`//` also prefixes every statement, so
   the stateless per-line stripper cannot express a whole-line positional prefix), and no
   positional path existed either. Every `//*` line sat in the *code* stream: `doc_loc` was 0 for
   all JCL, `comment_analysis` (doc/ownership/debt) ran on an empty string engine-wide, and
   `ownership` only counted by accident via `coding_analysis` on the wrong surface. Fixed with a
   dedicated line-count-preserving `_strip_jcl_comments` partition, guarded (case-sensitively)
   for the ten JES3 `//*`-prefixed control verbs, which are statements, not comments.
2. **Missing rules with genuine JCL morphology** (#2610, added): `safety` = `COND=` RC-tests,
   `safety_bypasses` = `COND=EVEN/ONLY`, `telemetry` = `MSGLEVEL=/MSGCLASS=`, and the shared
   comment-anchored debt patterns (§3). These were recorded as "JCL doesn't have equivalents",
   which was wrong — JCL's error-handling, error-*ignoring*, and log-verbosity idioms are real
   and risk-relevant for legacy modernization.
3. **A corpus authoring gap, not morphology**: `args` measured 1 vs median 13, but JCL expresses
   per-step arguments (`PARM=`) and the engine rule already handled them (#2482) — the rosetta
   shell had simply under-planted. Re-authored with `PARM=` on all 13 EXEC steps → exactly at
   median. Lesson: check whether the language *could* express the spec before ledgering a
   structure deviation as morphology.
4. **Intended morphology, ledgered** (`jcl-2610-rebaseline-residual-morphology`, validated):
   `cleanup`/`doc`/`test`/`globals` zeros (§4 reasoning), `dependency_links` 4 vs 3 (the DD
   `DSN=` capture is deliberate blast-radius design — datasets *are* JCL dependencies), and the
   `comment_lines` residual (JCL permits no blank lines; the metric's `total_loc − coding_loc`
   proxy counts other languages' blank-line style as comment mass).
5. **Median inflation by other languages' bugs — JCL is the honest one**: `branch` 3 and
   `state_mutation` 2 match planted intent exactly; their out-of-band standing is the
   return-counts-as-branch family ([#2545](https://github.com/squid-protocol/gitgalaxy/issues/2545))
   and the ×3 flux weighting ([#2546](https://github.com/squid-protocol/gitgalaxy/issues/2546))
   inflating the cross-language median. No JCL action; re-baselines when those land.

**2026-09-05 revisit (#2748–#2751).** The second-look pass over every non-green rosetta cell
re-read bucket 4's zeros against the live rules and the crucible corpus and found that three of
them were rule gaps after all, plus one over-count: `api` (`//name PROC` — 185 of the corpus's
376 EXEC steps invoke a procedure), `cleanup` (`DISP=(…,DELETE)` — #2610's io-overlap rejection
no longer held once #2733 accepted the same overlap for `sync_locks`), `globals` (JOBLIB vs
STEPLIB, SET vs PROC parameters, EXPORT SYMLIST — the scoped-vs-global distinction bucket 4 said
did not exist) and `high_risk_execution` (a bare `PGM=` counted every step, so the corpus had
been dodging the rule with `EXEC <proc>` steps rather than measuring it). §3/§4 carry the rules
and the reasoning; `doc` and `test` were re-checked and stay `None` with corpus evidence. The
corpus pairing (a PROC wrapper, a `DISP=(OLD,DELETE)` DD that also pays #2742's owed
`DISP=OLD` plant, no new plant for `globals` since `b.jcl`'s two `SET` lines already read 2,
and `PGM=IKJEFT01`/`BPXBATCH` in place of `IEFBR14`) is keyword-rosetta#59.

**Remaining out-of-band** (all accounted, none actionable at the JCL level): the bucket-4
morphology zeros (final disposition is the epic's scoring-side "absent morphology = incomparable"
work), the bucket-5 metrics (blocked on #2545/#2546), and the §3 risk-score consequences
(downstream shadows; the epic forbids tuning risk formulas against biased inputs).

Reproduce: `GALAXYSCOPE_BIN=<venv>/bin/galaxyscope python tools/verify_language.py jcl` in the
corpus repo (gate: 76 assertions), `python tools/language_deviations.py jcl` for the live
vs-median band table, and the corpus's
[findings_by_language.md#jcl](https://github.com/squid-protocol/keyword-rosetta/blob/main/docs/findings_by_language.md#jcl) /
[bias chart](https://github.com/squid-protocol/keyword-rosetta/blob/main/docs/bias_variance_chart.svg).

## 11. CICS / mainframe system facts (added 2026-09-25)

The signals above count JCL constructs. The mainframe fact channels record what the jobs actually
do. The cross-language page is [cics_mainframe_facts.md](cics_mainframe_facts.md), which has the tier legend and the caveats. For JCL:

| fact | extractor | verification |
|---|---|---|
| job flow: step order, COND= / IF-ELSE, PROC calls (expanded in the reader), each DSN DD's DISP (normal and abnormal end) and GDG generation, a DSN-less DD with SPACE / UNIT / VOL as a TEMP row (#7065), dataset producer → consumer edges | `core/job_flow.py` (#3451); run / bypass: `core/jcl_flow.py`, CardDemo case `tests/equivalence/jcl/carddemo/` (#7065) | cross_verified on five corpora: 558 (CardDemo), 410 (CBSA), 253 (GENAPP), 138 (zopeneditor-sample), 261 (zECS) |
| DD names, input and output datasets per step | `core/mainframe_boundary.py` (#3201) | cross_verified |
| PROC / SET symbol resolution of DSNs | `_jcl_resolve_datasets` (#3345) | cross_verified on zopeneditor-sample; sample_verified on CardDemo, CBSA, GENAPP, zECS (#3575). Override DDs (`//PROCSTEP.DD`) are out of scope |
| IDCAMS `DEFINE CLUSTER` / AIX / PATH | `core/file_control.py` (#3455) | cross_verified: CardDemo 24, CBSA 2, GENAPP 4 |
| IMS region steps (`DFSRRC00`: program + PSB) | `core/ims_gen.py` (#3477) | cross_verified on CardDemo |
| job submission to the internal reader (`SYSOUT=(x,INTRDR)`) | `core/job_submits.py` (#3448) | cross_verified on CardDemo (3 facts) |
| CICS web-services assistant steps (DFHLS2WS / DFHLS2JS / DFHWS2LS / DFHJS2LS) | `core/web_services.py` (#3496) | cross_verified on GENAPP (18) |
| CSD definitions run through DFHCSDUP in-stream | the csd reader (#3356) | cross_verified: every deck, in full (#3575) |
| in-stream utility control decks (`DD *` / `DD DATA`): SYSIN (DFSORT, IDCAMS, DSNUTILB, ADRDSSU, IEBIMAGE), SYMNAMES, SORTCNTL, DFSPARM, TOOLIN and `xxxxCNTL` (ICETOOL), SYSTSIN (IKJEFT01 DSN / BIND; the scorer joins its `+` and `-` continuations), STDPARM / STDIN / STDENV (BPXBATCH) as INSTREAM job-flow rows | `core/job_flow.py` (#4268, #7065) | scored by the estate-crucible `jcl_utility_cards` channel; a DD statement whose operands continue on `//` lines (`DD *,` then `// DLM=ZZ`) is read with the continuation joined, and its row's `line` is the statement's last line; data decks (SYSUT1, SORTIN) are not kept |

A DD after a procedure call that names no procedure step belongs to the step the previous DD statement named, else to the procedure's first step ([z/OS JCL Reference, "Adding an OUTPUT JCL or DD statement"](https://www.ibm.com/docs/en/SSLTBW_2.5.0/com.ibm.zos.v2r5.ieab600/iea3b6_Adding_an_OUTPUT_JCL_or_DD_statement.htm), #10086); a `DUMMY` or `SYSOUT=` override written that way replaces the procedure's data set.

What JCL cannot tell you:
- **Cross-job order** lives in the scheduler (CA-7, Control-M, TWS), not in JCL. The completeness
  report asks for a scheduler export whenever a repository has more than one job.
- **Symbolics set outside the repository** (installation PROCLIBs, the JES configuration) stay
  unresolved and are reported as such.

## 12. Reach of JCL constructs in the burned estates (#4891, 2026-12-16)

Command: `python tests/tools/jcl_reach.py` (reads `$GITGALAXY_MAINFRAME_CORPORA`, the burned estates only; `--json` for the raw counts).
Corpus commits: carddemo `59cc6c2`, cbsa `4173345`, genapp `f6f3f4b`, dbb-mortgage `ce2c1be`, example-health-apis `2e84b0d`, zecs `6d6bcbb`; the async credit-card estate holds no JCL.
A member counts once per construct. A text-level reader: columns 1-71, `//*` comments dropped, continuations joined. "Symbolic" counts any `SET` or `&NAME` (including `&SYSUID` on a JOB card), so it is an upper bound.

**Jobs (members holding a JOB statement)**

| Construct | carddemo | cbsa | cics-genapp | zecs | dbb-mortgage-application | cics-async-api-credit-card-application-example | example-health-apis | Total |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| members | 55 | 46 | 27 | 10 | 3 | 0 | 16 | 157 |
| PROC call (EXEC name / PROC=) | 8 | 3 | 11 | 1 | 1 | 0 | 2 | 26 |
| PROC / PEND definition | 0 | 0 | 2 | 0 | 1 | 0 | 2 | 5 |
| INCLUDE / JCLLIB | 8 | 33 | 9 | 1 | 0 | 0 | 0 | 51 |
| IF / THEN / ELSE | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| COND= (EXEC or JOB) | 9 | 2 | 5 | 0 | 2 | 0 | 8 | 26 |
| GDG generation DSN | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 8 |
| DD DUMMY / NULLFILE | 11 | 5 | 5 | 5 | 0 | 0 | 4 | 30 |
| DD SYSOUT | 50 | 37 | 18 | 9 | 2 | 0 | 16 | 132 |
| DD * / DATA (in-stream) | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 1 |
| temporary dataset (&&name) | 1 | 2 | 2 | 3 | 0 | 0 | 4 | 12 |
| DD concatenation (unnamed DD) | 10 | 4 | 5 | 0 | 3 | 0 | 4 | 26 |
| DD DISP= | 40 | 36 | 17 | 9 | 3 | 0 | 16 | 121 |
| DDNAME= / SUBSYS= / PATH= | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 2 |
| PARM= | 9 | 3 | 6 | 0 | 1 | 0 | 4 | 23 |
| RESTART= / RD= | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| CHKPT= / SYSCKEOV / CHKPT call | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| SET / symbolic (&NAME) | 55 | 46 | 25 | 1 | 1 | 0 | 16 | 144 |

**Proc / step members (no JOB statement)**

| Construct | carddemo | cbsa | cics-genapp | zecs | dbb-mortgage-application | cics-async-api-credit-card-application-example | example-health-apis | Total |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| members | 6 | 63 | 2 | 0 | 0 | 0 | 0 | 71 |
| PROC call (EXEC name / PROC=) | 1 | 47 | 0 | 0 | 0 | 0 | 0 | 48 |
| PROC / PEND definition | 6 | 3 | 0 | 0 | 0 | 0 | 0 | 9 |
| INCLUDE / JCLLIB | 0 | 47 | 0 | 0 | 0 | 0 | 0 | 47 |
| IF / THEN / ELSE | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| COND= (EXEC or JOB) | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 4 |
| GDG generation DSN | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| DD DUMMY / NULLFILE | 5 | 11 | 0 | 0 | 0 | 0 | 0 | 16 |
| DD SYSOUT | 6 | 11 | 2 | 0 | 0 | 0 | 0 | 19 |
| DD * / DATA (in-stream) | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| temporary dataset (&&name) | 4 | 3 | 0 | 0 | 0 | 0 | 0 | 7 |
| DD concatenation (unnamed DD) | 4 | 3 | 2 | 0 | 0 | 0 | 0 | 9 |
| DD DISP= | 6 | 15 | 2 | 0 | 0 | 0 | 0 | 23 |
| DDNAME= / SUBSYS= / PATH= | 1 | 2 | 0 | 0 | 0 | 0 | 0 | 3 |
| PARM= | 4 | 3 | 2 | 0 | 0 | 0 | 0 | 9 |
| RESTART= / RD= | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| CHKPT= / SYSCKEOV / CHKPT call | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| SET / symbolic (&NAME) | 5 | 16 | 0 | 0 | 0 | 0 | 0 | 21 |


Reading:
- **Not reached by any burned job:** `RESTART=` / `RD=` and `CHKPT=` / `SYSCKEOV` (0 of 157 jobs and 71 proc members), `DD *` in-stream data outside one GenApp job, and `IF / THEN / ELSE` outside one CardDemo procedure member (`samples/proc/BLDCIDB2.prc`). The restart and checkpoint rows of the #4891 epic are frontier work by this count.
- **Reached:** SYSOUT (132 of 157 jobs), DISP (121), INCLUDE / JCLLIB (51, mostly CBSA), DUMMY (30), COND= (26), PROC calls (26), unnamed-DD concatenation (26), PARM= (23), `&&` temporaries (12), and GDG generations (8, all CardDemo).
- Only `.jcl`, `.prc` and `.proc` members are read.
