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
| 2026-12-27 | `branch` | first | gemini-4-neon-high | 96/96 (100%) | - | a321796c2d | 5c838a64340b09f2f33f271fa9ae8c1c19d6d4d964764457930d393e0caab6bd | 12310 |
| 2026-12-27 | `branch` | hidden | gemini-4-neon-high | 95/95 (100%) | 95/95 (100%) | 1e1bb40eaf | 2eda7fcf7a99c89f130816983c48f92c064af54e4e156421622c46fc6093150e | 12320 |
| 2026-12-27 | `io` | first | gemini-4-neon-high | 74/115 (64%) | - | c055f9b50e | 20e956f4c5dfbe522bd669f8a3a5f652740a422eff8586e9560d62eda3ca9b88 | 12316 |
| 2026-12-27 | `memory_alloc` | first | gemini-4-neon-high | 36/110 (32%) | - | fbfc86785d | 27d10c99724afae4bf338f3317459bcdd7ffd893e8990688c510ba79f5940d3c | 12293 |
| 2026-12-27 | `memory_alloc` | hidden | gemini-4-neon-high | 87/114 (76%) | 35/114 (30%) | 1da065070b | fd3e2f58f469d8194e67317312ac4081b0e8d869216bb238c14efa21d4ecb9b2 | 12293 |
| 2026-12-27 | `panics_and_aborts` | first | gemini-4-neon-high | 58/85 (68%) | - | 7dd80b9dcd | 9f5d8dc0c566c84f27ab4d9d87180437a64e0dc55e5932e5adf767d30802dd19 | 12326 |
| 2026-12-27 | `safety` | first | gemini-4-neon-high | 62/118 (52%) | - | 7f6d2c3016 | cae1a99df160fddf2c57698b9ad13784aa48a4dea5ada0086c71629713409349 | 12329 |
| 2026-12-27 | `safety_bypasses` | first | gemini-4-neon-high | 42/75 (56%) | - | 017381bfe2 | 9f5d8dc0c566c84f27ab4d9d87180437a64e0dc55e5932e5adf767d30802dd19 | 12307 |
| 2026-12-27 | `safety_bypasses` | hidden | gemini-4-neon-high | 33/41 (80%) | 17/41 (41%) | 97c4dd1b9a | 92af654c1fd157a82c83df24f9f5553ddb4551c6f1acaead72eb47616d2f759e | 12314 |
| 2026-12-27 | `serialization_parsing` | first | gemini-4-neon-high | 47/124 (37%) | - | abd64091cf | 312f9250169019063662638ca0cd214bb4b3d21bfaeaa506d20b99a7aca1ab72 | #12276 |
| 2026-12-27 | `serialization_parsing` | hidden | gemini-4-neon-high | 80/88 (90%) | 39/88 (44%) | 1da065070b | 2627e8cc1dd0f4279be5d90ee892572fded7731c803466cfdcfe90649b77af64 | 12293 |
| 2026-12-27 | `serialization_parsing` | hidden | gemini-4-neon-high | 19/20 (95%) | 6/20 (30%) | 1303ac7a06 | 0777b9b33424880e63b596387bc9d6b96c6993580b354c3b5eae6c480a1410d9 | - |
| 2026-12-27 | `telemetry` | first | gemini-4-neon-high | 18/53 (33%) | - | 0eadd00127 | 20e956f4c5dfbe522bd669f8a3a5f652740a422eff8586e9560d62eda3ca9b88 | 12283 |
| 2026-12-27 | `telemetry` | hidden | gemini-4-neon-high | 46/53 (86%) | 20/53 (37%) | 1da065070b | 4099b04b7a845a88992ec2393aa4d8a2daa7a05e2f81a379482f3b6c00060e48 | 12293 |
| 2026-12-28 | `bitwise_ops` | first | gemini-4-neon-high | 110/117 (94%) | - | 1a1d1e5486 | 27d10c99724afae4bf338f3317459bcdd7ffd893e8990688c510ba79f5940d3c | 12413 |
| 2026-12-28 | `calls_out` | first | gemini-4-neon-high | 97/99 (97%) | - | 1a1d1e5486 | eae3f30516fdecaca3e500462bd337cb7674f2fa0a1333bb81630817fa0dead5 | 12413 |
| 2026-12-28 | `cleanup` | first | gemini-4-neon-high | 44/49 (89%) | - | 2b6642755b | 3fb54f9e879fb336338c900a1f9528d3c34edac8abd48140e035a7febfc254c8 | #12442 |
| 2026-12-28 | `cleanup` | hidden | gemini-4-neon-high | 49/49 (100%) | 47/49 (95%) | 2b6642755b | ec504a8d3e4e5504fe6044c4b6866755e47f410ffe70353d7a4e475fca150d2b | #12442 |
| 2026-12-28 | `debug_prints` | first | gemini-4-neon-high | 22/25 (88%) | - | 8430f97dd624 | 20e956f4c5dfbe522bd669f8a3a5f652740a422eff8586e9560d62eda3ca9b88 | 12391 |
| 2026-12-28 | `debug_prints` | hidden | gemini-4-neon-high | 27/27 (100%) | 21/27 (77%) | 6b69dfcf3d | 4099b04b7a845a88992ec2393aa4d8a2daa7a05e2f81a379482f3b6c00060e48 | 12391 |
| 2026-12-28 | `events` | first | gemini-4-neon-high | 29/29 (100%) | 11/29 (37%) | a8b17260d6 | b17a7fcadd71b81b545e76b8d9323c2de9a618c2a1a4f287a34a3f5efd22d8f9 | #12445 |
| 2026-12-28 | `events` | hidden | gemini-4-neon-high | 29/29 (100%) | 13/29 (44%) | a8b17260d6 | 7bd7c95cc815c39ac7932bd6c29ba158238292a352034b9303c4e757e2e10d89 | #12445 |
| 2026-12-28 | `explicit_casts` | first | gemini-4-neon-high | 63/82 (76%) | - | 1a1d1e5486 | 9f5d8dc0c566c84f27ab4d9d87180437a64e0dc55e5932e5adf767d30802dd19 | 12413 |
| 2026-12-28 | `high_risk_execution` | hidden | gemini-4-neon-high | 57/58 (98%) | 46/58 (79%) | 297adc361e | 5e0f335c991de3ae0653a08cb23cbe244a26c4ac860d1419637a72639e4249f4 | #12440 |
| 2026-12-28 | `io` | hidden | gemini-4-neon-high | 31/50 (62%) | - | 65e739ebc9 | 1a90681957e548400f509777690f05569773990323341ec641e1e955067afe67 | 12415 |
| 2026-12-28 | `io` | hidden | gemini-4-neon-high | 7/10 (70%) | - | 9a08e7f942 | cf82f351bdad8ceab991c8ea008590862635e799fcfd856bac104071fc4008f1 | 12415 |
| 2026-12-28 | `safety_bypasses` | hidden | gemini-4-neon-high | 24/27 (88%) | 11/27 (40%) | e7849aaeeb | ee25bba5304028ea8e56043f893b3f3bf5f50a7c27e4ad1629c27b4c6fcbe7ae | 12347 |
| 2026-12-28 | `safety_bypasses` | hidden | gemini-4-neon-high | 24/27 (88%) | 15/27 (55%) | 040dae199c | c5808c0ac2ee7a88345d680d6bf42eb68950ae8c205b2ac99da37dac9308afe6 | 12387 |
| 2026-12-28 | `safety_bypasses` | first | gemini-4-neon-high | 6/16 (37%) | - | c80753590b | ff514e10bb68a26cddaf00f1b36c54719afef2b277d0910fb14e77460f8715d5 | 12412 |
| 2026-12-28 | `safety_bypasses` | hidden | gemini-4-neon-high | 14/16 (87%) | 6/16 (37%) | ebe615b2d7 | f5411c3354f88fe38e26065b967a0272a2a571102a9bd2d8395a141249461e22 | 12412 |
| 2026-12-28 | `scientific` | first | gemini-4-neon-high | 38/98 (38%) | - | 1a1d1e5486 | bfa29e4dd059060308c7f95390bf640e6a52e2b483653b21fb57952c72f615dd | 12413 |
| 2026-12-28 | `scientific` | hidden | gemini-4-neon-high | 73/84 (86%) | 35/84 (41%) | ab3dd45be0 | d2256105d3d3e3a1501a0f246d1b4cd5e2031b1a976a0d1f77847a915d10f016 | 12418 |
| 2026-12-28 | `state_mutation` | first | gemini-4-neon-high | 102/120 (85%) | - | c8366c3d48 | 75f1c2f0b74396eed17b3ba03ca96f28823cbe1308e9452a184bc8ee6e09f070 | 12348 |
| 2026-12-28 | `telemetry` | hidden | gemini-4-neon-high | 21/41 (51%) | 20/41 (48%) | 34ad2d95ed | 9865790736ab25c3b71c91e1cb8597419e3caf05a7b4b7f6b6e2fab43434c2af | 12396 |
| 2026-12-28 | `test` | first | gemini-4-neon-high | 44/70 (62%) | - | 1a1d1e5486 | 161a4d3fd615b69503dca8b508c1e13254a730b1a10d94cdc7196ca8444666c2 | 12413 |
| 2026-12-28 | `test` | hidden | gemini-4-neon-high | 60/70 (85%) | 50/70 (71%) | 42bca445b2 | 2f5ecbc24a12ac98c7afde7421d23acfcc446e3aa75a032d343bb8af48f76a88 | 12425 |
| 2026-12-28 | `time_date_logic` | first | gemini-4-neon-high | 88/118 (74%) | - | 1a1d1e5486 | ee2a4571489a9c9eaf759fea7bb0f92a6fccb553e0bf689d0074775b11f89d1c | 12413 |
| 2026-12-29 | `auth_middleware` | hidden | claude-opus | 8/10 (80%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `auth_middleware` | hidden | gemini-4-neon-high | 107/158 (67%) | 59/158 (37%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `bitwise_ops` | hidden | gemini-4-neon-high | 319/329 (96%) | 279/329 (84%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `branch` | hidden | claude-opus | 14/19 (73%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `branch` | hidden | gemini-4-neon-high | 259/277 (93%) | 241/277 (87%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `calls_out` | hidden | claude-opus | 9/16 (56%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `calls_out` | hidden | gemini-4-neon-high | 335/410 (81%) | 324/410 (79%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `cleanup` | hidden | claude-opus | 11/16 (68%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `cleanup` | hidden | gemini-4-neon-high | 219/251 (87%) | 94/251 (37%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `comprehensions` | hidden | claude-opus | 77/79 (97%) | 53/79 (67%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `comprehensions` | hidden | gemini-4-neon-high | 51/54 (94%) | 30/54 (55%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `concurrency` | hidden | claude-opus | 8/8 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `concurrency` | hidden | gemini-4-neon-high | 230/240 (95%) | 138/240 (57%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `debug_prints` | hidden | claude-opus | 5/9 (55%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `debug_prints` | hidden | claude-opus | 58/61 (95%) | 38/61 (62%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `debug_prints` | hidden | gemini-4-neon-high | 204/238 (85%) | 129/238 (54%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `events` | first | gemini-4-neon-high | 34/34 (100%) | 8/34 (23%) | f336bc0a08 | 7437af3b79f6a191f621e3cea610210e9c9212e5c9dafde5b70abd65671a8d72 | #12452 |
| 2026-12-29 | `events` | hidden | gemini-4-neon-high | 33/37 (89%) | 6/37 (16%) | f336bc0a08 | cdbc75fdd3c7642718426afbbb27949ca19910119017bed22df33ce19ab9770f | #12452 |
| 2026-12-29 | `events` | hidden | claude-opus | 4/4 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `events` | hidden | claude-opus | 15/16 (93%) | 8/16 (50%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `events` | hidden | gemini-4-neon-high | 127/152 (83%) | 35/152 (23%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `exfiltration_camouflage` | hidden | claude-opus | 17/18 (94%) | 5/18 (27%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `exfiltration_camouflage` | hidden | gemini-4-neon-high | 2/8 (25%) | 2/8 (25%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `explicit_casts` | hidden | claude-opus | 9/10 (90%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `explicit_casts` | hidden | gemini-4-neon-high | 149/216 (68%) | 102/216 (47%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `high_risk_execution` | hidden | gemini-4-neon-high | 49/50 (98%) | 48/50 (96%) | 822d8261a2 | 3b427faa6f6e3ef07883cab07a947a031ceeefca6bf654729b18a85ed3791171 | #12495 |
| 2026-12-29 | `high_risk_execution` | hidden | claude-opus | 9/17 (52%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `high_risk_execution` | hidden | gemini-4-neon-high | 239/344 (69%) | 120/344 (34%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `inline_asm` | hidden | gemini-4-neon-high | 29/30 (96%) | 28/30 (93%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `io` | hidden | gemini-4-neon-high | 54/60 (90%) | 36/60 (60%) | 7b019685bf | 1e514549c49e257218ef00c1ba6283ccd2056800bd4bb949379281790c96a8e5 | 12473 |
| 2026-12-29 | `io` | hidden | claude-opus | 13/17 (76%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `io` | hidden | gemini-4-neon-high | 320/370 (86%) | 196/370 (52%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `io` | first | gemini-4-neon-high | 29/29 (100%) | - | 003c6246b7 | 36c03893c40238ce8040ca66a53695eadee24a5609ca48c384fe684e7927f112 | - |
| 2026-12-29 | `io` | hidden | gemini-4-neon-high | 26/26 (100%) | 26/26 (100%) | bc8cc76fe6 | 5022cd84749443c76c343734e9f5f2631fe5adeb50f564187c4eaa801f3d11f7 | - |
| 2026-12-29 | `ipc_rpc_bridges` | hidden | claude-opus | 10/10 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `ipc_rpc_bridges` | hidden | gemini-4-neon-high | 166/185 (89%) | 31/185 (16%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `lazy_evaluation` | hidden | gemini-4-neon-high | 26/27 (96%) | 18/27 (66%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `listeners` | hidden | claude-opus | 3/7 (42%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `listeners` | hidden | gemini-4-neon-high | 55/66 (83%) | 17/66 (25%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `llm_api` | hidden | gemini-4-neon-high | 5/25 (20%) | 5/25 (20%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `memory_alloc` | hidden | claude-opus | 7/7 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `memory_alloc` | hidden | gemini-4-neon-high | 59/61 (96%) | 22/61 (36%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `memory_scraping` | hidden | claude-opus | 5/6 (83%) | 4/6 (66%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `panics_and_aborts` | hidden | claude-opus | 6/6 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `panics_and_aborts` | hidden | gemini-4-neon-high | 136/146 (93%) | 84/146 (57%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `pointers` | hidden | claude-opus | 9/9 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `pointers` | hidden | claude-opus | 71/77 (92%) | 60/77 (77%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `pointers` | hidden | gemini-4-neon-high | 42/55 (76%) | 37/55 (67%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `rce_funnel` | hidden | claude-opus | 8/10 (80%) | 0/10 (0%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `rce_funnel` | hidden | gemini-4-neon-high | 10/10 (100%) | 0/10 (0%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `reflection_metaprogramming` | hidden | gemini-4-neon-high | 231/297 (77%) | 108/297 (36%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `reflection_metaprogramming` | hidden | gemini-helium-medium | 23/30 (76%) | 5/30 (16%) | e610fe779f | 2d91ae9262d7f40068c3fb4ba785b022b2e3103dd69d91156925c6b4fbb1e235 | 12524 |
| 2026-12-29 | `regex_execution` | hidden | claude-opus | 103/104 (99%) | 73/104 (70%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `regex_execution` | hidden | gemini-4-neon-high | 38/39 (97%) | 27/39 (69%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `safety` | hidden | claude-opus | 13/18 (72%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `safety` | hidden | gemini-4-neon-high | 261/343 (76%) | 144/343 (41%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `safety_bypasses` | hidden | claude-opus | 9/13 (69%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `safety_bypasses` | hidden | gemini-4-neon-high | 171/219 (78%) | 71/219 (32%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `scientific` | hidden | claude-opus | 10/10 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `scientific` | hidden | gemini-4-neon-high | 289/305 (94%) | 174/305 (57%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `serialization_parsing` | hidden | claude-opus | 10/10 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `serialization_parsing` | hidden | gemini-4-neon-high | 62/65 (95%) | 49/65 (75%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `short_circuit` | hidden | claude-opus | 107/108 (99%) | 102/108 (94%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `short_circuit` | hidden | gemini-4-neon-high | 12/12 (100%) | 12/12 (100%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `ssr_boundaries` | hidden | claude-opus | 3/3 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `ssr_boundaries` | hidden | gemini-4-neon-high | 71/121 (58%) | 19/121 (15%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `state_mutation` | hidden | claude-opus | 5/14 (35%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `state_mutation` | hidden | gemini-4-neon-high | 268/338 (79%) | 217/338 (64%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `sync_locks` | hidden | claude-opus | 8/10 (80%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `sync_locks` | hidden | gemini-4-neon-high | 84/85 (98%) | 56/85 (65%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `system_config_mutation` | hidden | claude-opus | 2/10 (20%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `system_config_mutation` | hidden | gemini-4-neon-high | 11/19 (57%) | 5/19 (26%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `telemetry` | hidden | claude-opus | 2/4 (50%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `telemetry` | hidden | gemini-4-neon-high | 161/181 (88%) | 71/181 (39%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `test` | hidden | claude-opus | 7/9 (77%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `test` | hidden | gemini-4-neon-high | 254/292 (86%) | 156/292 (53%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `test_skip` | hidden | gemini-4-neon-high | 46/49 (93%) | 21/49 (42%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `thread_sleeps` | hidden | claude-opus | 8/8 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `thread_sleeps` | hidden | gemini-4-neon-high | 244/272 (89%) | 89/272 (32%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `time_date_logic` | hidden | claude-opus | 10/10 (100%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `time_date_logic` | hidden | gemini-4-neon-high | 155/201 (77%) | 121/201 (60%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `ui_framework` | hidden | claude-opus | 9/10 (90%) | - | 54c787199e | 8dddc136b93d6978ed8d2ecc12246196fcd0756a7fcb4ddb0d2581d62ae50a72 | 12484 |
| 2026-12-29 | `ui_framework` | hidden | claude-opus | 80/105 (76%) | 16/105 (15%) | f665f4b239 | d98bf14e6b4b59570977ae9406c7aab6edacae3750443f8d84587805e93bee24 | 12484 |
| 2026-12-29 | `ui_framework` | hidden | gemini-4-neon-high | 100/106 (94%) | 48/106 (45%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-29 | `vectorized_math` | hidden | gemini-4-neon-high | 19/20 (95%) | 18/20 (90%) | f665f4b239 | 313bf4b2e25d641a63f977620ccbddf75d374a229d4f3105fda94534c5a8f22a | 12484 |
| 2026-12-30 | `bitwise_ops` | first | gemini-4-neon-high | 11/19 (57%) | - | 321e356468 | 5da2613e1dea232e893f0d5ffe561856a115146181cfe0381817144561615b78 | 12566 |
| 2026-12-30 | `bitwise_ops` | first | gemini-4-neon-high | 77/93 (82%) | - | 0f517f7eb6 | eac9a2477f3a6db0581d0826eb8034471d3e881bd834c61e3b55d520dbd7a44a | 12604 |
| 2026-12-30 | `listeners` | hidden | gemini-4-neon-high | 27/30 (90%) | 10/30 (33%) | d57d7d2da7 | ceaa22b203b994d0f56dd5270dd79e0def4851cda799544a9c81c073a53d83b1 | 12558 |
| 2026-12-30 | `listeners` | hidden | gemini-4-neon-high | 32/36 (88%) | 3/36 (8%) | f441a5c666 | 051be2faac0c8b727540773cdc7c9cecacb7ca5ed9cb43986437c8f0a4890bcc | 12576 |
| 2026-12-30 | `safety` | hidden | gemini-4-neon-high | 42/50 (84%) | 30/50 (60%) | 56a7bcc37e | d644479735b5986cd0a3fc468ddf3fef298b7c566faa5ff1cdd14a7c9cd44bcd | 12611 |
| 2026-12-30 | `safety` | hidden | gemini-4-neon-high | 47/57 (82%) | 27/57 (47%) | 390cc57371 | d3a2526f09021645f11b7ee95bfc59cc26e04fb4c1c8a895013f732dc33e5f69 | 12640 |
| 2026-12-30 | `sync_locks` | hidden | gemini-4-neon-high | 40/40 (100%) | 13/40 (32%) | cd44a16b91 | e8c16b3c526c569d2d326b90032c2ebfcf65127424fe9c26a762bd51bf2b49d3 | 12527 |
| 2026-12-30 | `sync_locks` | hidden | gemini-4-neon-high | 50/50 (100%) | 17/50 (34%) | eb0a27d8ac | 9e1a46abec56bf181606855b8ae0b2a0f891481b594de8ea59121283caa65198 | 12533 |
| 2026-12-30 | `time_date_logic` | hidden | gemini-4-neon-high | 57/59 (96%) | 33/59 (55%) | c6457af70e | d0bd2ea89f2c81d46080fef896ec9a8edca268f171187e62c33a205951d08bfe | 12560 |
| 2026-12-31 | `io` | first | gemini-4-neon-high | 34/50 (68%) | - | 79c686a9a8 | e6aefbde8690da6593d3098f042112e3a8b932f657eaf1d54950d4f9f876b86b | - |
| 2026-12-31 | `io` | hidden | gemini-4-neon-high | 47/47 (100%) | 38/47 (80%) | 0a1dd8e87c | 7f59b6b3d38d7f68ad8ff5edb449ded82a66b4099a685ae06feed5edfcad1fb5 | - |
| 2026-12-31 | `panics_and_aborts` | hidden | gemini-4-neon-high | 68/72 (94%) | 47/72 (65%) | 618488af6c | 16bc543b88ec1e8916a5ee4e9c9d33b934af6780f693676842fee7bcea94c048 | 12675 |
| 2027-01-01 | `bitwise_ops` | first | claude-haiku-5-5 | 19/19 (100%) | - | 931c26b8bc | 62049bc356eeeb3990384d748099dcf2c913d3ed308cf4a8618fca786ca513de | 12817 |
| 2027-01-01 | `comprehensions` | hidden | claude-opus | 50/50 (100%) | 45/50 (90%) | 5dafb20a51 | 5150714b86b0ba3f5ce3e85c67881a4925bc49a88652b81c13daa94c03c1de34 | 12827 |
| 2027-01-01 | `safety` | hidden | gemini-4-neon-high | 6/10 (60%) | 5/10 (50%) | 78b79a31b8 | a697bb141044a0b511eb5af40ff426d8040c922da183325d4a4134da1b1cc5c4 | 12781 |
| 2027-01-01 | `safety` | hidden | claude-sonnet | 17/30 (56%) | 3/30 (10%) | 5c054c5d34 | 4411cb4110e1c1cd3c430dedbd4c2f222925185d4ef54f65e49fd947b5d54798 | 12879 |
| 2027-01-02 | `state_mutation` | first | gemini-4-neon-high | 41/59 (69%) | - | 62d2dd6574 | bab8cca7b94491671ebed31f77d9e10d382dff62892273165ab52d3861109994 | - |
