# Eagle Eye replication: do the fix-history and keyword findings survive the engine changes? (2026-11-29)

Research only: it changes no engine output and no score. Every number below is a replicate on the engine at `974c413`, set beside
a recorded or older-engine value. Associations, never a risk claim.

**Why.** The Eagle Eye milestone (#8863; `docs/family_levels.md`) split broad keyword families into leaves (`branch` -> `branch` +
`short_circuit`, #8862) and fixed comment and string handling language by language. Studies that read those signals could have moved.

**Standing.** The checks below found no verdict that changed. Several magnitudes moved, and the reasons are not all isolated, so the
claim is "robust on this sample", not "unchanged".

## 1. Fix history vs call graph (#8958), 8 C repositories

Tool and rules: `tests/tools/fix_ripple_study.py`, `docs/research/fix-ripple-preregistration.md`, unchanged. Repositories: curl, redis, nginx,
openssl, libuv, libgit2, git, haproxy, each at the HEAD of a fresh clone (the manifest still has `sha: null`; pins are in the results'
`config.pins`). Old engine `704cb35f0` (parent of the split `3c436c8c5`), new engine `974c413`.

| hypothesis | old engine | new engine |
|---|---|---|
| H1 orchestrators, lift > 1 (def B) | pass; 6 of 8 repositories' CI excludes 1 | pass; 5 of 8 |
| H2 lifecycle-named, fan-in >= 8 | pass | pass |
| H3 fan-out partial Spearman positive | pass, 8 of 8 | pass, 8 of 8 |
| H4 consumer lift > producer lift | pass, 8 of 8 | pass, 8 of 8 |

Pooled orchestrator lift (def B): 1.18 (1.13-1.23) old, 1.17 (1.13-1.22) new. Function counts and orchestrator lifts are identical in six
repositories; libuv (3,628 -> 3,700 functions) and openssl (26,583 -> 26,620) shifted slightly.

* The pass/fail verdicts are identical; `check` reports no change. One repository's CI crossed 1 (6 -> 5): H1 is robust, not byte-stable. Which
  repository was not identified.
* H2 passes here although the preregistration records it as withdrawn after wave 1 (a churn effect). The any-commit control (def D) was not read for it.
* A first run on libuv and libgit2 only failed H1 in both engines. The 4-repository fixture passed H1 pooled in the preregistration, so that was a
  small-sample result.
* The old-to-new span is one week of engine changes, not the split alone. The `branch + short_circuit` size-model control was **not run**: the tool reads
  `function_data.complexity` as stored, which is the branch count.

## 2. Engine drift on one Python commit (fastapi `05e6df7e9`, 1,230 Python files, 108,843 coding LOC)

Same commit, three engines: before the split (`704cb35f0`), at the split (`3c436c8c5`), at HEAD (`974c413`). Per-file totals over Python files.

* The split is lossless: `struct_branch` 4,154 -> 3,217 plus `struct_short_circuit` 937 = 4,154.
* 53 of 63 signals that were non-zero on at least one engine are identical across all three engines.
* Moved after the split (split -> HEAD): `def_cleanup` 99 -> 849, `state_halt_hits` 13 -> 52, `bitwise_ops` 589 -> 18, `def_sync_locks` 52 -> 13,
  `arch_io` 363 -> 282, `struct_comprehensions` 391 -> 327, `state_heat_triggers` 271 -> 237, `arch_time` 80 -> 72, `struct_closures` 59 -> 55.
  Whether each move is an intended fix was not checked. The `def_cleanup` rise (about 8.5x) is the one to look at before trusting it in a series.
* Consequence for the outcome-label pilot: its "measured evidence" strata sum `struct_branch`, `state_halt_hits`, `arch_io`, `state_danger`,
  `arch_concurrency` (`tests/tools/outcome_pilot.py`, `EVIDENCE_COLUMNS`). These moved on Python (`struct_branch` -23%, `state_halt_hits` +300%,
  `arch_io` -22%), so the pilot's strata edges shift. **The pilot was not rerun** (its pins live in the local-only `data/` pool).

## 3. fastapi over time (HEAD engine, 10 snapshots, 2022-06 to 2026-11)

Last first-parent commit on or before each date, scanned without git history. Python coding LOC 48.6k -> 108.8k.

* Stable per kLOC (coefficient of variation <= 0.15): `struct_spaces` (0.01), `struct_linear` (0.02), `arch_api`, `arch_import`, `struct_func_start`,
  `struct_args` (0.07), `struct_decorators` (0.09), and others; 15 of 38 signals above 0.5 per kLOC.
* Step changes that move together: `def_doc` 1.0 -> 10.2 per kLOC at 2023-12, `bitwise_ops` 0.1 -> 2.3 and `state_planned_debt` 0.1 -> 7.2, the last two falling
  back to about 0.2 by 2026-06. This looks like a block of non-source Python content entering and leaving the scanned tree. **Not confirmed**; the
  directory breakdown was not done.
* Plausibly genuine code changes: `struct_short_circuit` about 4.1 -> 8.6 per kLOC, `threat_eval_exec` 0.0 -> about 1.0-1.9 from 2024-12.
* One repository, ten snapshots. It shows the profile's stability, not why a signal moved.

## 4. Keyword grammar on the language-crucible (temporal-crucible KW and KWR), new engine

Corpus: `language-crucible` v1.9.0, `data/` tree (4,650 files), `--spec-alignment`, git history off, seed 2982. The committed study used corpus
`757545ba6fd6` and engine `32619e4a5`, so counts differ (functions 43,473 -> 51,196; languages with >= 500 functions 22 -> 27).

| claim | committed | new engine |
|---|---|---|
| KW-H1 cross-language r | 0.167, not supported | 0.191, not supported |
| KW-H2 cross-family pairs | 0.182, not supported | 0.165, not supported |
| KW-H3 module agreement (ARI) | 0.083, supported | 0.065, supported |
| KWR-H1 | placebo 0.221, not supported | 0.235, not supported |
| KWR-H2 | real 0.247, not supported | 0.266, not supported |

Python: cross-language co-occurrence log odds ratio 0.148 -> 0.235 (3,356 -> 3,357 functions; 19 -> 22 signals). The direction holds; the magnitude
does not match, and the corpus change and the three additional measured Python signals cannot be separated.

* Ten string-valued `function_data` columns added by the engine (`calls_out_arg_types`, `param_types`, `arity_range`, `ctor_forms`,
  `property_reads`, `return_type`, `calls_out_expr_chains`, `calls_out_call_assigns`, `calls_out_renames`, `has_header_comment`) were excluded through a
  wrapper, because the committed tools' exclusion list does not know them. Without it the tools fail or count them as keywords.
* **KWP was not rerun** (needs the 2.9M-function population, not available).

## 5. curl keywords over time (temporal-crucible kwmature, kwflux), new engine

Panel: the 105 quarterly snapshots in the temporal-crucible `walks/curl_quarterly.json` (1999-12 to 2025-12), scanned with git history off. The committed
run used 324 snapshots from the owner's walk database, which was not available, so this is a replicate on a coarser grid, and every rate is a floor.
11,827 functions seen in two or more snapshots (committed: 13,745).

| finding | committed | new engine |
|---|---|---|
| presence set never changes | 64.3% | 63.3% |
| count vector never changes | 46.6% | 43.8% |
| frozen-shape functions whose counts change | 27.5% | 30.7% |
| mix moved among shape-frozen functions | 3.6% | 3.3% |
| null (unrelated function, same mass band): median cosine | 0.741 | 0.739 |
| growers: median growth, drift | x1.19, 0.981 | x1.19, 0.981 |

* Direction: `state_pointers` is still the top gainer (+0.0037 -> +0.0036); `state_memory_alloc` still falls (-0.0024 -> -0.0027). The committed note
  records that direction did not replicate across repositories; this run is curl only.
* kwflux (curl column): the 27 shared families keep their move-rate order (Spearman 0.97); `state_pointers` remains the most volatile (0.469 -> 0.479).
  `def_safety` 0.077 -> 0.033, `bitwise_ops` 0.028 -> 0.053 and `state_bailout_hits` 0.017 -> 0.006 moved a lot. Four rare families appear only in the new run.
  The top co-change pair is unchanged (`state_memory_alloc` + `def_cleanup`, 11.19x).
* **kwnest was not rerun** (needs tree-sitter parses of each function's source at its first and last snapshot), nor were the openssl, libarchive,
  harfbuzz and ndpi columns (their walk databases were not available).

## What this does not show

* The old-to-new comparisons mix the split with a week of other extraction changes (sections 1, 2) or a corpus change (section 4). None isolates the split alone.
* One Python repository, and the over-time studies are C only: there is no Python keyword-over-time replicate here.
* Keyword-matched fix labels undercount fixes (about 8 of 36 unlabelled subjects were fixes in the pilot's check), and effects of 10-25% are small.

## Reproduce

* Fix-ripple: `python tests/tools/fix_ripple_study.py run --manifest docs/research/fix_ripple_manifest.json --corpora <dir with the 8 clones> --out <file>`, then `check`.
  Run it twice, once from a checkout of each engine, with `PYTHONPATH` set to that checkout.
* Sections 4 and 5 use the temporal-crucible tools (`tools/kw_eval.py`, `kwr_eval.py`, `kwmature_eval.py`, `kwflux_eval.py`, `scan_pair.py`) unmodified, plus a
  wrapper that adds the ten excluded columns and points `kwmature_eval.DBS["curl"]` at the new walk database. The wrapper is not committed.
