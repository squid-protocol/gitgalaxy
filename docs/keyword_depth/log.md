<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: the round log (#12170)

One row per round: who wrote the cases, what the score was, and what is on record to check it. A missing sha or hash means the round predates the ledger.

| date | family | kind | writer | score | rules before | frozen-rules sha | set sha256 | PR |
|---|---|---|---|---|---|---|---|---|
| 2026-12-26 | `cleanup` | hidden | gemini-4-neon-high | 124/143 (86%) | 54/143 (37%) | - | - | #12175 |
| 2026-12-26 | `concurrency` | hidden | gemini-4-neon-high | 104/116 (89%) | 66/116 (56%) | - | - | #12178 |
| 2026-12-26 | `high_risk_execution` | hidden | gemini-4-neon-high | 97/115 (84%) | 54/115 (46%) | - | - | #12178 |
| 2026-12-26 | `listeners` | hidden | gemini-4-neon-high | 95/99 (95%) | 40/99 (40%) | - | - | #12178 |
| 2026-12-26 | `reflection_metaprogramming` | hidden | gemini-4-neon-high | 98/110 (89%) | 43/110 (39%) | - | - | #12178 |
| 2026-12-26 | `sync_locks` | hidden | gemini-4-neon-high | 122/134 (91%) | 48/134 (35%) | - | - | #12175 |
| 2026-12-26 | `test_skip` | hidden | gemini-4-neon-high | 63/65 (96%) | 27/65 (41%) | - | - | #12178 |
| 2026-12-27 | `serialization_parsing` | first | gemini-4-neon-high | 47/124 (37%) | - | abd64091cf | 312f9250169019063662638ca0cd214bb4b3d21bfaeaa506d20b99a7aca1ab72 | #12276 |
| 2026-12-27 | `serialization_parsing` | hidden | gemini-4-neon-high | 19/20 (95%) | 6/20 (30%) | 1303ac7a06 | 0777b9b33424880e63b596387bc9d6b96c6993580b354c3b5eae6c480a1410d9 | - |
| 2026-12-27 | `telemetry` | first | gemini-4-neon-high | 18/53 (33%) | - | 0eadd00127 | 20e956f4c5dfbe522bd669f8a3a5f652740a422eff8586e9560d62eda3ca9b88 | 12283 |
