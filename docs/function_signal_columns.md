# Structurally-zero `function_data` signal columns (#8012)

**Status: documented and measured only.** Nothing is dropped, populated or retrained here; that choice
belongs to the archetype retrain (`archetype-retrain` label on #8012).

## Why they are zero

`function_data` gets one column per `SIGNAL_SCHEMA` signal (`record_keeper.py`, `func_hits` from the
function's `hit_vector`) plus `token_mass`. A function's `hit_vector` holds only what the per-function
detector counts. Rules that run over a whole file (security, literature, AI/ML, naming-convention and
duplicate/unreferenced analysis) are written to `file_data` only, so the matching function columns stay 0.

## Evidence

Measured on the committed self-scan DB (`docs/self_scan/gitgalaxy_master.db`, a Python-heavy repo) with
`python tests/tools/function_signal_audit.py report`. The count here (44) is larger than the ~38 the issue
estimates because one corpus cannot exercise every construct; see "How to read the reasons".

44 of the numeric function_data columns are zero or NULL on all 35306 function rows.

| column | reason | file_data rows non-zero | function-brain input |
|---|---|---|---|
| `token_mass` | unpopulated | 0 | no |
| `arch_ssr_boundaries` | no hits at either level | 0 | no |
| `arch_inline_asm` | no hits at either level | 0 | no |
| `struct_tabs` | no hits at either level | 0 | no |
| `struct_spaces` | file-level only | 148 | no |
| `arch_hardware` | no hits at either level | 0 | no |
| `llm_api` | no hits at either level | 0 | no |
| `llm_orchestrator` | no hits at either level | 0 | no |
| `llm_vector_store` | no hits at either level | 0 | no |
| `llm_local_compute` | no hits at either level | 0 | no |
| `ml_traditional` | no hits at either level | 0 | no |
| `dl_frameworks` | no hits at either level | 0 | no |
| `struct_var_decl` | file-level only | 136 | no |
| `struct_camel_case` | file-level only | 23 | no |
| `struct_snake_case` | file-level only | 134 | no |
| `struct_pascal_case` | file-level only | 69 | no |
| `struct_upper_case` | file-level only | 76 | no |
| `struct_short_vars` | file-level only | 111 | no |
| `struct_long_vars` | file-level only | 19 | no |
| `state_slop_duplicates` | file-level only | 6 | no |
| `state_unreferenced` | file-level only | 16 | no |
| `lit_code_blocks` | file-level only | 172 | no |
| `lit_diagrams` | file-level only | 59 | no |
| `lit_headers` | file-level only | 556 | no |
| `lit_links` | file-level only | 439 | no |
| `threat_obfuscated` | file-level only | 3 | no |
| `threat_bypasses` | no hits at either level | 0 | no |
| `threat_network_hooks` | file-level only | 6 | no |
| `threat_eval_exec` | no hits at either level | 0 | no |
| `threat_env_mutation` | no hits at either level | 0 | no |
| `sec_dead_code` | file-level only | 8 | no |
| `threat_crypto_math` | no hits at either level | 0 | no |
| `threat_stego_imports` | no hits at either level | 0 | no |
| `threat_homoglyphs` | no hits at either level | 0 | no |
| `threat_private_info` | file-level only | 1 | no |
| `threat_extension_mismatch` | no hits at either level | 0 | no |
| `threat_entropy` | file-level only | 16 | no |
| `threat_tainted_injection` | no hits at either level | 0 | no |
| `prompt_injection` | no hits at either level | 0 | no |
| `agentic_rce` | no hits at either level | 0 | no |
| `sec_unicode_steganography` | no hits at either level | 0 | no |
| `sec_self_propagation` | no hits at either level | 0 | no |
| `threat_db_sinks` | file-level only | 9 | no |
| `threat_api_near_db_sink` | file-level only | 3 | no |

## How to read the reasons

* **file-level only**: the same column is non-zero on `file_data` rows. The rule exists and fires; it just
  never reaches a function row. Structural, true on any corpus.
* **no hits at either level**: zero on `file_data` too. Either the corpus has no such construct (the
  `arch_hardware`, `arch_inline_asm`, `arch_ssr_boundaries`, `llm_*`, `dl_frameworks`, `threat_*` rows are
  expected to fire on other languages or on the crucible) or the signal has no producer. This scan cannot
  tell the two apart: re-run the tool on a multi-language scan DB (`--db`) before dropping any of them.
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
