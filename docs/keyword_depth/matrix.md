<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: the matrix (#12170)

One cell is one family in one language that has a rule for it. `V0`-`V6` is the highest rung with evidence (ladder in `tests/tools/keyword_depth_ledger.py`); `~` marks a cell that skipped a lower rung. Counts are of cells, never a claim of correctness.

## All cells

| | cells | V0 | V1 | V2 | V3 | V4 | V5 | V6 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all waves | 1789 | 645 | 825 | 36 | 84 | 199 | 0 | 0 |
| wave 1: core languages | 407 | 119 | 10 | 0 | 84 | 194 | 0 | 0 |
| wave 2: CICS-estate languages | 168 | 55 | 109 | 1 | 0 | 3 | 0 | 0 |
| wave 3: the rest | 1214 | 471 | 706 | 35 | 0 | 2 | 0 | 0 |

## By family, in rank order

| rank | family | issue | languages | V0 | V1 | V2 | V3 | V4 | V5 | V6 | latest hidden first look |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | [`branch`](families/branch.md) | #12183 | 63 | 0 | 51 | 0 | 0 | 12 | 0 | 0 | 95/95 (was 95) |
| 2 | [`io`](families/io.md) | #12184 | 62 | 0 | 47 | 0 | 0 | 15 | 0 | 0 | 26/26 (was 26) |
| 3 | [`safety`](families/safety.md) | #12186 | 62 | 0 | 50 | 0 | 12 | 0 | 0 | 0 | - |
| 4 | [`calls_out`](families/calls_out.md) | #12187 | 61 | 0 | 49 | 0 | 12 | 0 | 0 | 0 | - |
| 5 | [`cleanup`](families/cleanup.md) | #12188 | 61 | 0 | 49 | 0 | 0 | 12 | 0 | 0 | 49/49 (was 47) |
| 6 | [`high_risk_execution`](families/high_risk_execution.md) | #12189 | 61 | 0 | 49 | 0 | 0 | 12 | 0 | 0 | 49/50 (was 48) |
| 7 | [`safety_bypasses`](families/safety_bypasses.md) | #12190 | 61 | 0 | 47 | 0 | 0 | 14 | 0 | 0 | 14/16 (was 6) |
| 8 | [`state_mutation`](families/state_mutation.md) | #12191 | 61 | 0 | 49 | 0 | 12 | 0 | 0 | 0 | - |
| 9 | [`debug_prints`](families/debug_prints.md) | #12193 | 60 | 0 | 56 | 0 | 0 | 4 | 0 | 0 | 27/27 (was 21) |
| 10 | [`panics_and_aborts`](families/panics_and_aborts.md) | #12185 | 60 | 0 | 48 | 0 | 12 | 0 | 0 | 0 | - |
| 11 | [`reflection_metaprogramming`](families/reflection_metaprogramming.md) | #12192 | 60 | 48 | 0 | 0 | 0 | 12 | 0 | 0 | 98/110 (was 43) |
| 12 | [`scientific`](families/scientific.md) | #12195 | 57 | 0 | 45 | 0 | 0 | 12 | 0 | 0 | 73/84 (was 35) |
| 13 | [`telemetry`](families/telemetry.md) | #12194 | 57 | 0 | 45 | 0 | 0 | 12 | 0 | 0 | 21/41 (was 20) |
| 14 | [`events`](families/events.md) | #12196 | 56 | 0 | 46 | 0 | 0 | 10 | 0 | 0 | 33/37 (was 6) |
| 15 | [`thread_sleeps`](families/thread_sleeps.md) | #12197 | 56 | 56 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 16 | [`test`](families/test.md) | #12198 | 55 | 0 | 43 | 0 | 0 | 12 | 0 | 0 | 60/70 (was 50) |
| 17 | [`bitwise_ops`](families/bitwise_ops.md) | #12200 | 53 | 0 | 41 | 0 | 12 | 0 | 0 | 0 | - |
| 18 | [`concurrency`](families/concurrency.md) | #12199 | 53 | 41 | 0 | 0 | 0 | 12 | 0 | 0 | 104/116 (was 66) |
| 19 | [`listeners`](families/listeners.md) | #12201 | 53 | 41 | 0 | 0 | 0 | 12 | 0 | 0 | 95/99 (was 40) |
| 20 | [`explicit_casts`](families/explicit_casts.md) | #12202 | 51 | 0 | 39 | 0 | 12 | 0 | 0 | 0 | - |
| 21 | [`ipc_rpc_bridges`](families/ipc_rpc_bridges.md) | #12203 | 50 | 50 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 22 | [`sync_locks`](families/sync_locks.md) | #12204 | 50 | 38 | 0 | 0 | 0 | 12 | 0 | 0 | 122/134 (was 48) |
| 23 | [`time_date_logic`](families/time_date_logic.md) | #12205 | 50 | 0 | 38 | 0 | 12 | 0 | 0 | 0 | - |
| 24 | [`ui_framework`](families/ui_framework.md) | #12206 | 50 | 50 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 25 | [`comprehensions`](families/comprehensions.md) | #12207 | 47 | 47 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 26 | [`memory_alloc`](families/memory_alloc.md) | #12208 | 47 | 35 | 0 | 0 | 0 | 12 | 0 | 0 | 87/114 (was 35) |
| 27 | [`serialization_parsing`](families/serialization_parsing.md) | #12209 | 45 | 0 | 33 | 0 | 0 | 12 | 0 | 0 | 19/20 (was 6) |
| 28 | [`short_circuit`](families/short_circuit.md) | #12210 | 42 | 42 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 29 | [`regex_execution`](families/regex_execution.md) | #12211 | 40 | 40 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 30 | [`ssr_boundaries`](families/ssr_boundaries.md) | #12212 | 37 | 37 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 31 | [`auth_middleware`](families/auth_middleware.md) | #12213 | 36 | 36 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 32 | [`pointers`](families/pointers.md) | #12214 | 36 | 36 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 33 | [`system_config_mutation`](families/system_config_mutation.md) | #12215 | 14 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 34 | [`inline_asm`](families/inline_asm.md) | #12216 | 12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 35 | [`hardcoded_secrets`](families/hardcoded_secrets.md) | #12217 | 4 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 36 | [`exfiltration_camouflage`](families/exfiltration_camouflage.md) | #12218 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 37 | [`lazy_evaluation`](families/lazy_evaluation.md) | #12219 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 38 | [`llm_api`](families/llm_api.md) | #12220 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 39 | [`vectorized_math`](families/vectorized_math.md) | #12221 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 40 | [`rce_funnel`](families/rce_funnel.md) | #12222 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 41 | [`lit_code_blocks`](families/lit_code_blocks.md) | #12223 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 42 | [`lit_diagrams`](families/lit_diagrams.md) | #12224 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 43 | [`lit_links`](families/lit_links.md) | #12225 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 44 | [`memory_scraping`](families/memory_scraping.md) | #12226 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| - | [`test_skip`](families/test_skip.md) | #12231 | 48 | 0 | 0 | 36 | 0 | 12 | 0 | 0 | 63/65 (was 27) |

## Wave 1 grid: the 12 core languages

| family | python | javascript | java | go | rust | csharp | cpp | ruby | php | kotlin | swift | c |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `branch` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `io` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `safety` | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 |
| `calls_out` | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 |
| `cleanup` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `high_risk_execution` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `safety_bypasses` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `state_mutation` | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 |
| `debug_prints` | V4 | V4 | V1 | V1 | V1 | V1 | V4 | V1 | V1 | V1 | V1 | V4 |
| `panics_and_aborts` | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 |
| `reflection_metaprogramming` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `scientific` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `telemetry` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `events` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V1 | V1 |
| `thread_sleeps` | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 |
| `test` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `bitwise_ops` | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 |
| `concurrency` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `listeners` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `explicit_casts` | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 |
| `ipc_rpc_bridges` | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 |
| `sync_locks` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `time_date_logic` | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 |
| `ui_framework` | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 |
| `comprehensions` | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | - |
| `memory_alloc` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `serialization_parsing` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `short_circuit` | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 |
| `regex_execution` | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 |
| `ssr_boundaries` | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 |
| `auth_middleware` | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 |
| `pointers` | V0 | - | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 | V0 |
| `inline_asm` | - | - | - | - | V0 | - | V0 | - | - | - | - | V0 |
| `exfiltration_camouflage` | V0 | V0 | - | - | - | - | - | - | - | - | - | - |
| `lazy_evaluation` | V0 | V0 | - | - | - | - | - | - | - | - | - | - |
| `llm_api` | V0 | V0 | - | - | - | - | - | - | - | - | - | - |
| `vectorized_math` | V0 | V0 | - | - | - | - | - | - | - | - | - | - |
| `rce_funnel` | - | V0 | - | - | - | - | - | - | - | - | - | - |
| `memory_scraping` | V0 | - | - | - | - | - | - | - | - | - | - | - |
| `test_skip` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |

## Predicted ratings (SOP-007: made to rank work)

Made 2026-12-29 for cells with no blind score, and frozen: a rating is never re-fitted to match a result. Bad means the rules of the prediction date find under half of a cell's blind planted forms. Back-test: each language predicted without its own results: AUC 0.80 (family miss rate alone 0.77); worst-ranked quarter 81% bad, best-ranked quarter 12% bad. These ratings do not change a cell's level. Caveats: `docs/agents/predicted-rating-protocol.md`. List them with `keyword_depth.py ledger predictions`.

| rating | cells | scored since | of those, bad |
|---|---:|---:|---:|
| likely bad | 153 | 0 | 0 |
| unsure | 83 | 0 | 0 |
| likely good | 122 | 0 | 0 |

| family | likely bad | unsure | likely good |
|---|---:|---:|---:|
| `listeners` | 19 | 0 | 0 |
| `ui_framework` | 19 | 4 | 0 |
| `ipc_rpc_bridges` | 18 | 0 | 0 |
| `test_skip` | 16 | 7 | 0 |
| `ssr_boundaries` | 15 | 0 | 0 |
| `auth_middleware` | 11 | 4 | 0 |
| `memory_alloc` | 9 | 8 | 0 |
| `system_config_mutation` | 9 | 1 | 0 |
| `cleanup` | 4 | 0 | 0 |
| `high_risk_execution` | 4 | 0 | 0 |
| `reflection_metaprogramming` | 4 | 0 | 0 |
| `safety_bypasses` | 4 | 0 | 0 |
| `comprehensions` | 3 | 8 | 17 |
| `explicit_casts` | 3 | 15 | 0 |
| `safety` | 3 | 1 | 0 |
| `thread_sleeps` | 3 | 0 | 0 |
| `debug_prints` | 2 | 1 | 1 |
| `events` | 2 | 0 | 0 |
| `telemetry` | 2 | 1 | 0 |
| `panics_and_aborts` | 1 | 3 | 0 |
| `test` | 1 | 2 | 0 |
| `time_date_logic` | 1 | 8 | 11 |
| `bitwise_ops` | 0 | 0 | 3 |
| `branch` | 0 | 0 | 4 |
| `concurrency` | 0 | 0 | 2 |
| `inline_asm` | 0 | 0 | 4 |
| `io` | 0 | 3 | 1 |
| `pointers` | 0 | 1 | 4 |
| `regex_execution` | 0 | 4 | 17 |
| `scientific` | 0 | 1 | 2 |
| `serialization_parsing` | 0 | 0 | 23 |
| `short_circuit` | 0 | 0 | 20 |
| `state_mutation` | 0 | 2 | 2 |
| `sync_locks` | 0 | 9 | 11 |
