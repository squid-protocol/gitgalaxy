# fsharp

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | not measured | | | | |
| Functions | 100% recall / 97.8% precision | 265 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_fsharp.json` |
| Call links | 96.2% precision / 83.4% recall | 785 calls | tree-sitter | tree-sitter call nodes (which names a function calls) | `tests/call_graph_accuracy_baseline.json` |
| Imports | 100% precision / 100% recall | 5 imports | tree-sitter | import statements in fsprojects/Argu, giraffe-fsharp/Giraffe | `tests/import_graph_accuracy_baseline.json` |
| Keywords | decoy test only (39) |  | decoy-test |  | `tests/family_validity_baseline.json` |
| Rosetta | 53 of 58 passed, 5 failed | 58 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

[All languages](README.md)
