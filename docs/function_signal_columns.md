# Structurally-zero `function_data` signal columns (#8012)

**Status: documented and measured only.** Nothing is dropped, populated or retrained here; that choice
belongs to the archetype retrain (`archetype-retrain` label on #8012).

## Why they are zero

`function_data` gets one column per `SIGNAL_SCHEMA` signal (`record_keeper.py`, `func_hits` from the
function's `hit_vector`) plus `token_mass`. A function's `hit_vector` holds only what the per-function
detector counts. Rules that run over a whole file (security, literature, AI/ML, naming-convention and
duplicate/unreferenced analysis) are written to `file_data` only, so the matching function columns stay 0.

## Evidence

Measured on the committed self-scan DB (`docs/self_scan/gitgalaxy_master.db`, a Python-heavy repo), with the
fleet DB `gitgalaxy-population-analyses/data/master_db_v2.12.0-b64f42bf.db` (8.2M function rows, 1.45M file
rows, many languages; engine v2.12.0, 2026-11-07) as `--evidence-db`:

`python tests/tools/function_signal_audit.py report --evidence-db <fleet db>`

44 of the numeric function_data columns are zero or NULL on all 35727 function rows.

| column | reason | file_data rows non-zero | function-brain input |
|---|---|---|---|
| `token_mass` | unpopulated | 0 | no |
| `arch_ssr_boundaries` | language-dependent | 0 | no |
| `arch_inline_asm` | language-dependent | 0 | no |
| `struct_tabs` | language-dependent | 0 | no |
| `struct_spaces` | file-level only | 150 | no |
| `arch_hardware` | language-dependent | 0 | no |
| `llm_api` | language-dependent | 0 | no |
| `llm_orchestrator` | language-dependent | 0 | no |
| `llm_vector_store` | language-dependent | 0 | no |
| `llm_local_compute` | language-dependent | 0 | no |
| `ml_traditional` | language-dependent | 0 | no |
| `dl_frameworks` | language-dependent | 0 | no |
| `struct_var_decl` | file-level only | 138 | no |
| `struct_camel_case` | file-level only | 23 | no |
| `struct_snake_case` | file-level only | 136 | no |
| `struct_pascal_case` | file-level only | 70 | no |
| `struct_upper_case` | file-level only | 76 | no |
| `struct_short_vars` | file-level only | 113 | no |
| `struct_long_vars` | file-level only | 19 | no |
| `state_slop_duplicates` | file-level only | 5 | no |
| `state_unreferenced` | file-level only | 17 | no |
| `lit_code_blocks` | file-level only | 173 | no |
| `lit_diagrams` | file-level only | 59 | no |
| `lit_headers` | file-level only | 561 | no |
| `lit_links` | file-level only | 439 | no |
| `threat_obfuscated` | file-level only | 3 | no |
| `threat_bypasses` | language-dependent | 0 | no |
| `threat_network_hooks` | file-level only | 6 | no |
| `threat_eval_exec` | language-dependent | 0 | no |
| `threat_env_mutation` | language-dependent | 0 | no |
| `sec_dead_code` | file-level only | 8 | no |
| `threat_crypto_math` | language-dependent | 0 | no |
| `threat_stego_imports` | language-dependent | 0 | no |
| `threat_homoglyphs` | language-dependent | 0 | no |
| `threat_private_info` | file-level only | 2 | no |
| `threat_extension_mismatch` | no producer | 0 | no |
| `threat_entropy` | file-level only | 15 | no |
| `threat_tainted_injection` | no producer | 0 | no |
| `prompt_injection` | no producer | 0 | no |
| `agentic_rce` | no producer | 0 | no |
| `sec_unicode_steganography` | language-dependent | 0 | no |
| `sec_self_propagation` | language-dependent | 0 | no |
| `threat_db_sinks` | file-level only | 9 | no |
| `threat_api_near_db_sink` | file-level only | 3 | no |

Split of the 44: 21 file-level only, 18 language-dependent, 4 no producer, 1 unpopulated.

## How to read the reasons


* **file-level only**: the same column is non-zero on `file_data` rows. The rule exists and fires; it just
  never reaches a function row. Structural, true on any corpus.
* **no hits at either level**: zero on `file_data` too. Either the corpus has no such construct (the
  `arch_hardware`, `arch_inline_asm`, `arch_ssr_boundaries`, `llm_*`, `dl_frameworks`, `threat_*` rows are
  expected to fire on other languages or on the crucible) or the signal has no producer. This scan cannot
  tell the two apart: re-run the tool on a multi-language scan DB (`--db`) before dropping any of them.
* **language-dependent** (needs `--evidence-db`): zero at both levels on the self-scan, but non-zero on the
  fleet DB: the rule exists and the Python corpus lacks the construct. Still zero on every *function* row
  of the self-scan; whether it reaches function rows elsewhere is not claimed.
* **no producer** (needs `--evidence-db`): zero at both levels across the whole fleet DB: `threat_extension_mismatch`,
  `threat_tainted_injection`, `prompt_injection`, `agentic_rce`. These are the drop candidates at the retrain,
  with one caveat: the fleet DB predates the current engine (v2.12.0), so confirm on a fresh scan before
  dropping. A probe that times out (120 s per column) is reported as "no hits at either level", never as
  "no producer".
* **unpopulated**: NULL on every function row. `token_mass` is NULL when `get_token_mass` returns None, i.e.
  tiktoken or its `cl100k_base` encoding is unavailable in the scanning environment. Environmental, not
  structural.

## Effect on the archetype brains

None of the zero columns is an input of the function brain: its 37 `FEATURE_NAMES` (`GENERAL_FUNCTION_INFERENCE_MODEL`)
all map through `DNA_SOURCES` to signals that fire per function. `function_signal_audit.py check` fails if a
zero column ever becomes a brain input, and `tests/tools/test_function_signal_audit.py` pins it. So the
zeros are dead weight in the schema, not a distortion of function labels.

## Options for the retrain (not taken here)

1. Populate: compute the file-level rules per function (cost: extra regex passes per function body).
2. Drop at retrain: remove the columns from `function_data` and the function-level `hit_vector` slots.
3. Keep and document (this page).
