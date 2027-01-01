<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: the matrix (#12170)

One cell is one family in one language that has a rule for it. `V0`-`V6` is the highest rung with evidence (ladder in `tests/tools/keyword_depth_ledger.py`); `~` marks a cell that skipped a lower rung. Counts are of cells, never a claim of correctness.

## All cells

| | cells | V0 | V1 | V2 | V3 | V4 | V5 | V6 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| all waves | 1814 | 185 | 308 | 49 | 49 | 1216 | 7 | 0 |
| wave 1: core languages | 408 | 0 | 0 | 0 | 14 | 389 | 5 | 0 |
| wave 2: CICS-estate languages | 173 | 3 | 8 | 1 | 5 | 156 | 0 | 0 |
| wave 3: the rest | 1233 | 182 | 300 | 48 | 30 | 671 | 2 | 0 |

## By family, in rank order

| rank | family | issue | languages | V0 | V1 | V2 | V3 | V4 | V5 | V6 | hidden first look, latest day |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | [`branch`](families/branch.md) | #12183 | 63 | 0 | 7 | 0 | 1 | 55 | 0 | 0 | 273/296 |
| 2 | [`cleanup`](families/cleanup.md) | #12188 | 62 | 0 | 9 | 0 | 0 | 53 | 0 | 0 | 230/267 |
| 3 | [`io`](families/io.md) | #12184 | 62 | 0 | 8 | 0 | 0 | 54 | 0 | 0 | 47/47 (was 38) |
| 4 | [`safety`](families/safety.md) | #12186 | 62 | 0 | 7 | 0 | 1 | 54 | 0 | 0 | 89/107 (was 57) |
| 5 | [`calls_out`](families/calls_out.md) | #12187 | 61 | 0 | 11 | 0 | 0 | 50 | 0 | 0 | 344/426 |
| 6 | [`debug_prints`](families/debug_prints.md) | #12193 | 61 | 0 | 12 | 0 | 0 | 49 | 0 | 0 | 267/308 |
| 7 | [`high_risk_execution`](families/high_risk_execution.md) | #12189 | 61 | 0 | 5 | 0 | 1 | 55 | 0 | 0 | 297/411 |
| 8 | [`safety_bypasses`](families/safety_bypasses.md) | #12190 | 61 | 0 | 6 | 0 | 1 | 54 | 0 | 0 | 180/232 |
| 9 | [`state_mutation`](families/state_mutation.md) | #12191 | 61 | 0 | 8 | 0 | 13 | 40 | 0 | 0 | 273/352 |
| 10 | [`panics_and_aborts`](families/panics_and_aborts.md) | #12185 | 60 | 0 | 9 | 0 | 2 | 49 | 0 | 0 | 68/72 (was 47) |
| 11 | [`reflection_metaprogramming`](families/reflection_metaprogramming.md) | #12192 | 60 | 10 | 0 | 0 | 2 | 48 | 0 | 0 | 254/327 (was 113) |
| 12 | [`scientific`](families/scientific.md) | #12195 | 57 | 0 | 9 | 0 | 0 | 48 | 0 | 0 | 299/315 |
| 13 | [`telemetry`](families/telemetry.md) | #12194 | 57 | 0 | 12 | 0 | 3 | 42 | 0 | 0 | 163/185 |
| 14 | [`events`](families/events.md) | #12196 | 56 | 0 | 11 | 0 | 1 | 44 | 0 | 0 | 179/209 |
| 15 | [`thread_sleeps`](families/thread_sleeps.md) | #12197 | 56 | 8 | 0 | 0 | 0 | 48 | 0 | 0 | 252/280 |
| 16 | [`ipc_rpc_bridges`](families/ipc_rpc_bridges.md) | #12204 | 55 | 0 | 29 | 0 | 4 | 15 | 7 | 0 | 176/195 |
| 17 | [`test`](families/test.md) | #12198 | 55 | 0 | 7 | 0 | 0 | 48 | 0 | 0 | 261/301 |
| 18 | [`bitwise_ops`](families/bitwise_ops.md) | #12200 | 53 | 0 | 2 | 0 | 10 | 41 | 0 | 0 | 319/329 (was 279) |
| 19 | [`concurrency`](families/concurrency.md) | #12199 | 53 | 5 | 0 | 0 | 4 | 44 | 0 | 0 | 238/248 |
| 20 | [`listeners`](families/listeners.md) | #12201 | 53 | 18 | 0 | 0 | 4 | 31 | 0 | 0 | 59/66 (was 13) |
| 21 | [`explicit_casts`](families/explicit_casts.md) | #12203 | 51 | 0 | 27 | 0 | 1 | 23 | 0 | 0 | 158/226 |
| 22 | [`ui_framework`](families/ui_framework.md) | #12206 | 51 | 0 | 27 | 0 | 0 | 24 | 0 | 0 | 189/221 |
| 23 | [`serialization_parsing`](families/serialization_parsing.md) | #12209 | 50 | 0 | 29 | 0 | 0 | 21 | 0 | 0 | 72/75 |
| 24 | [`sync_locks`](families/sync_locks.md) | #12202 | 50 | 18 | 0 | 0 | 0 | 32 | 0 | 0 | 90/90 (was 30) |
| 25 | [`time_date_logic`](families/time_date_logic.md) | #12205 | 50 | 0 | 27 | 0 | 0 | 23 | 0 | 0 | 57/59 (was 33) |
| 26 | [`comprehensions`](families/comprehensions.md) | #12207 | 47 | 30 | 0 | 0 | 0 | 17 | 0 | 0 | 128/133 (was 83) |
| 27 | [`memory_alloc`](families/memory_alloc.md) | #12208 | 47 | 0 | 27 | 0 | 0 | 20 | 0 | 0 | 66/68 |
| 28 | [`short_circuit`](families/short_circuit.md) | #12211 | 42 | 24 | 0 | 0 | 0 | 18 | 0 | 0 | 119/120 (was 114) |
| 29 | [`auth_middleware`](families/auth_middleware.md) | #12214 | 40 | 0 | 19 | 0 | 0 | 21 | 0 | 0 | 115/168 |
| 30 | [`regex_execution`](families/regex_execution.md) | #12210 | 40 | 23 | 0 | 0 | 0 | 17 | 0 | 0 | 141/143 (was 100) |
| 31 | [`ssr_boundaries`](families/ssr_boundaries.md) | #12213 | 37 | 18 | 0 | 0 | 0 | 19 | 0 | 0 | 74/124 |
| 32 | [`pointers`](families/pointers.md) | #12212 | 36 | 0 | 0 | 17 | 0 | 19 | 0 | 0 | 122/141 |
| 33 | [`system_config_mutation`](families/system_config_mutation.md) | #12216 | 19 | 16 | 0 | 0 | 1 | 2 | 0 | 0 | 13/29 |
| 34 | [`inline_asm`](families/inline_asm.md) | #12215 | 13 | 8 | 0 | 0 | 0 | 5 | 0 | 0 | 29/30 (was 28) |
| 35 | [`hardcoded_secrets`](families/hardcoded_secrets.md) | #12217 | 4 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 36 | [`exfiltration_camouflage`](families/exfiltration_camouflage.md) | #12218 | 3 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 19/26 (was 7) |
| 37 | [`lazy_evaluation`](families/lazy_evaluation.md) | #12219 | 3 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 26/27 (was 18) |
| 38 | [`llm_api`](families/llm_api.md) | #12220 | 3 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 5/25 (was 5) |
| 39 | [`vectorized_math`](families/vectorized_math.md) | #12221 | 3 | 0 | 0 | 0 | 0 | 3 | 0 | 0 | 19/20 (was 18) |
| 40 | [`rce_funnel`](families/rce_funnel.md) | #12222 | 2 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 18/20 (was 0) |
| 41 | [`lit_code_blocks`](families/lit_code_blocks.md) | #12223 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 42 | [`lit_diagrams`](families/lit_diagrams.md) | #12224 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 43 | [`lit_links`](families/lit_links.md) | #12225 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | - |
| 44 | [`memory_scraping`](families/memory_scraping.md) | #12226 | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 5/6 (was 4) |
| - | [`test_skip`](families/test_skip.md) | #12231 | 50 | 0 | 0 | 32 | 0 | 18 | 0 | 0 | 46/49 (was 21) |

## Wave 1 grid: the 12 core languages

| family | python | javascript | java | go | rust | csharp | cpp | ruby | php | kotlin | swift | c |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `branch` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `cleanup` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `io` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `safety` | V4 | V3 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `calls_out` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `debug_prints` | V4 | V4 | V4~ | V4~ | V4~ | V4~ | V4 | V4~ | V4~ | V4~ | V4~ | V4 |
| `high_risk_execution` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `safety_bypasses` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `state_mutation` | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 | V3 |
| `panics_and_aborts` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `reflection_metaprogramming` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `scientific` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `telemetry` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `events` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `thread_sleeps` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `ipc_rpc_bridges` | V5 | V5 | V4 | V5 | V5 | V4 | V4 | V4 | V4 | V4 | V5 | V4 |
| `test` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `bitwise_ops` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `concurrency` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `listeners` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `explicit_casts` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `ui_framework` | V4~ | V4~ | V4~ | V4 | V4~ | V4 | V4~ | V4 | V4 | V4 | V4~ | V4~ |
| `serialization_parsing` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `sync_locks` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `time_date_logic` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `comprehensions` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | - |
| `memory_alloc` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `short_circuit` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `auth_middleware` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `regex_execution` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `ssr_boundaries` | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ | V4~ |
| `pointers` | V4 | - | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |
| `system_config_mutation` | - | - | - | - | - | V3~ | - | - | - | - | - | - |
| `inline_asm` | - | - | - | - | V4~ | - | V4~ | - | - | - | - | V4~ |
| `exfiltration_camouflage` | V4~ | V4~ | - | - | - | - | - | - | - | - | - | - |
| `lazy_evaluation` | V4~ | V4~ | - | - | - | - | - | - | - | - | - | - |
| `llm_api` | V4~ | V4~ | - | - | - | - | - | - | - | - | - | - |
| `vectorized_math` | V4~ | V4~ | - | - | - | - | - | - | - | - | - | - |
| `rce_funnel` | - | V4~ | - | - | - | - | - | - | - | - | - | - |
| `memory_scraping` | V4~ | - | - | - | - | - | - | - | - | - | - | - |
| `test_skip` | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 | V4 |

## Predicted ratings (SOP-007: made to rank work)

Made 2026-12-29 for cells with no blind score, and frozen: a rating is never re-fitted to match a result. Bad means the rules of the prediction date find under half of a cell's blind planted forms. Back-test: each language predicted without its own results: AUC 0.80 (family miss rate alone 0.77); worst-ranked quarter 81% bad, best-ranked quarter 12% bad. These ratings do not change a cell's level. Caveats: `docs/agents/predicted-rating-protocol.md`. List them with `keyword_depth.py ledger predictions`.

| rating | cells | scored since | of those, bad |
|---|---:|---:|---:|
| likely bad | 153 | 0 | 0 |
| unsure | 83 | 0 | 0 |
| likely good | 122 | 3 | 1 |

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
