# crystal

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | not measured | | | | |
| Functions | 98.2% recall / 90.1% precision | 400 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_crystal.json` |
| Call links | 88.9% precision / 99.5% recall | 971 calls | tree-sitter | tree-sitter call nodes (which names a function calls) | `tests/call_graph_accuracy_baseline.json` |
| Imports | 100% precision / 99.4% recall | 328 imports | tree-sitter | import statements in crystal-ameba/ameba | `tests/import_graph_accuracy_baseline.json` |
| Keywords | 5 of 58 families: 3 98-100, 2 80-97; 35 more decoy-tested only | 705 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | 58 of 59 passed, 1 failed | 59 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

[All languages](README.md)
