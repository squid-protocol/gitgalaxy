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
| Functions | 95.4% precision / 99.9% recall | 3,797 routines | llm-read | blind LLM readers' keys (Claude subagents, Gemini 4 Neon (high)) on Apollo 11 (chrislgarry/Apollo-11 @ 247dd7d: Comanche055 + Luminary099, 175 files) | `tests/llm_read_baseline_agc_assembly.json` |
| Call links | 100% recall | 11,672 call sites | llm-read | blind LLM readers' keys (Claude subagents, Gemini 4 Neon (high)) on Apollo 11 (chrislgarry/Apollo-11 @ 247dd7d: Comanche055 + Luminary099, 175 files) | `tests/llm_read_baseline_agc_assembly.json` |
| Imports | not measured | | | | |
| Keywords | decoy test only (27) |  | decoy-test |  | `tests/family_validity_baseline.json` |
| Rosetta | 56 of 56 passed, 0 failed | 56 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

## Notes

- **Functions:** Routines under the #9971 contract (a label something calls, names as an address, jumps to from another file, lists in a jump table, or declares in a formal PROGRAM NAME header), scored against blind Claude and Gemini readers on Apollo 11 files. Readers' comment-only promotions are out of scope by design.
- **Call links:** Call sites (TC, interpretive CALL/STCALL/RTB, dispatch-helper address words, DCA X / DXCH Z through a 2CADR constant) scored site by site against the same blind readers; each program directory is its own namespace.

[All languages](README.md)
