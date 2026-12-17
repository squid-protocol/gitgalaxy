# shell

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | 100% recall / 100% precision | 264 files | corpus-label | labelled language-crucible files | `tests/detection_accuracy_baseline.json` |
| Functions | 99.3% recall / 98.4% precision | 970 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_shell.json` |
| Call links | 98.9% precision / 98.8% recall | 1,948 calls | tree-sitter | tree-sitter call nodes (which names a function calls) | `tests/call_graph_accuracy_baseline.json` |
| Imports | 100% precision / 100% recall | 116 imports | tree-sitter | import statements in Bash-it/bash-it, bats-core/bats-core, ohmybash/oh-my-bash, tfutils/tfenv | `tests/import_graph_accuracy_baseline.json` |
| Keywords | 11 of 52 families: 9 >90, 1 90-75, 1 <50; 26 more decoy-tested only | 1,310 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | 57 of 57 passed, 0 failed | 57 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

[All languages](README.md)
