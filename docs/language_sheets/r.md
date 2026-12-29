# r

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | not measured | | | | |
| Functions | 98.4% recall / 96.9% precision | 449 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_r.json` |
| Call links | not measured | | | | |
| Imports | 100% precision / 100% recall | 15 imports | tree-sitter | import statements in r-lib/testthat | `tests/import_graph_accuracy_baseline.json` |
| Keywords | 2 of 54 families: 1 >90, 1 90-75; 37 more decoy-tested only | 606 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | not measured | | | | |
| Answer key | not measured | | | | |

[All languages](README.md)
