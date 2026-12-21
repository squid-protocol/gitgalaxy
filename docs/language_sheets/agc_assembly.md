# agc_assembly

Context: legacy/mainframe

## What was possible

> Unconfirmed: these statements are a draft until the search log is signed off.

- **Parsers found:** None. AGC has no tree-sitter grammar; yaYUL (the Virtual AGC assembler) assembles the listings but emits no call graph, and Universal Ctags only lists labels.
- **Public corpus:** The Apollo 11 flight software (chrislgarry/Apollo-11): Comanche055 (Command Module) and Luminary099 (Lunar Module), about 130,000 lines in 175 files. There is no other public AGC estate of size.
- **Reference analyser:** None independent of LLM readers.
- **Best method:** Blind LLM reads of the source against a written contract (#9971, owner rulings 2026-12-02): Claude and Gemini readers who saw neither each other nor the engine wrote answer keys for 173 of the 175 files (29 read by both models), and the engine was graded against every key (tests/llm_read_baseline_agc_assembly.json, method llm-read). No human AGC programmer has signed any field.
- **Why:** A 1960s flight computer with two instruction sets (basic machine code and the interpretive language), bank switching, and jump tables; one historical code base and no maintained tooling.

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | 100% recall / 100% precision | 10 files | corpus-label | labelled language-crucible files | `tests/detection_accuracy_baseline.json` |
| Functions | 95.4% precision / 99.9% recall* | 3,797 routines | llm-read | blind LLM readers' keys (Claude subagents, Gemini 4 Neon (high)) on Apollo 11 (chrislgarry/Apollo-11 @ 247dd7d: Comanche055 + Luminary099, 175 files) | `tests/llm_read_baseline_agc_assembly.json` |
| Call links | 100% recall* | 11,672 call sites | llm-read | blind LLM readers' keys (Claude subagents, Gemini 4 Neon (high)) on Apollo 11 (chrislgarry/Apollo-11 @ 247dd7d: Comanche055 + Luminary099, 175 files) | `tests/llm_read_baseline_agc_assembly.json` |
| Imports | not measured | | | | |
| Keywords | decoy test only (27) |  | decoy-test |  | `tests/family_validity_baseline.json` |
| Rosetta | 56 of 56 passed, 0 failed | 56 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | 99.9% recall; 0% of 23,643 facts cross-verified, weakest tier llm_verified* | 23,643 facts | llm-read | blind LLM readers' keys (Claude subagents, Gemini 4 Neon (high)) on Apollo 11 (chrislgarry/Apollo-11 @ 247dd7d: Comanche055 + Luminary099, 175 files), 3 fields; weakest tier llm_verified | `tests/llm_read_baseline_agc_assembly.json` |

* no parser, compiler or person checked this number: the reference is an answer key drafted by a separately written reader and re-read by blind LLM reviewers (method answer-key), or a blind LLM reader's own key (llm-read).

## Answer key fields

The engine against blind LLM readers' answer keys: each reader read the source against a written contract
without seeing the engine or the other readers, and each fact is one model's reading (tier llm_verified).
The readers are LLMs, not people, and no field has a human sign-off. A file read by two models counts once
per key.

| field | facts | engine matched | engine reported | tier mix |
|---|---|---|---|---|
| routines | 3,797 | 3,792 | 3,974 | 3,797 llm_verified |
| call sites | 11,672 | 11,671 | not recorded | 11,672 llm_verified |
| jump sites | 8,174 | 8,156 | not recorded | 8,174 llm_verified |

## Notes

- **Functions:** Routines under the #9971 contract (a label something calls, names as an address, jumps to from another file, lists in a jump table, or declares in a formal PROGRAM NAME header), scored against blind Claude and Gemini readers on Apollo 11 files. Readers' comment-only promotions are out of scope by design.
- **Answer key:** The blind readers' keys are AGC's answer key: no separately written reader or parser exists to draft one. Three fields (routines, call sites, jump sites), every fact at tier llm_verified because each is one model's reading of the source. The 29 files both models read are not counted cross-verified: that tier needs every reader-vs-reader disagreement settled against the source, which was done only for a few files. Precision is not given for the whole key because the baseline records the engine's reported count only for routines.
- **Call links:** Call sites (TC, interpretive CALL/STCALL/RTB, dispatch-helper address words, DCA X / DXCH Z through a 2CADR constant) scored site by site against the same blind readers; each program directory is its own namespace.

[All languages](README.md)
