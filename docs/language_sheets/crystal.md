# crystal

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | not measured | | | | |
| Functions | 98.2% recall / 90.1% precision | 400 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_crystal.json` |
| Call links | 87.8% precision / 88.6% recall | 1,003 calls | tree-sitter | tree-sitter call nodes (which names a function calls) | `tests/call_graph_accuracy_baseline.json` |
| Imports | 100% precision / 94.7% recall | 227 imports | tree-sitter | import statements in crystal-ameba/ameba | `tests/import_graph_accuracy_baseline.json` |
| Keywords | decoy test only (37) |  | decoy-test |  | `tests/family_validity_baseline.json` |
| Rosetta | 58 of 59 passed, 1 failed | 59 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

[All languages](README.md)
