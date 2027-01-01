# nim

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | not measured | | | | |
| Functions | 91.1% recall / 92.9% precision | 809 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_nim.json` |
| Call links | not measured | | | | |
| Imports | 99.7% precision / 96.7% recall | 301 imports | tree-sitter | import statements in status-im/nim-chronos | `tests/import_graph_accuracy_baseline.json` |
| Keywords | 5 of 54 families: 4 98-100, 1 80-97; 35 more decoy-tested only | 1,136 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | not measured | | | | |
| Answer key | not measured | | | | |

[All languages](README.md)
