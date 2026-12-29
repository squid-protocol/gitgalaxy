# julia

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | not measured | | | | |
| Functions | 97.8% recall / 99.5% precision | 981 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_julia.json` |
| Call links | not measured | | | | |
| Imports | 99.4% precision / 99.4% recall | 172 imports | tree-sitter | import statements in JuliaGraphs/Graphs.jl | `tests/import_graph_accuracy_baseline.json` |
| Keywords | 3 of 60 families: 2 >90, 1 90-75; 39 more decoy-tested only | 1,289 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | not measured | | | | |
| Answer key | not measured | | | | |

[All languages](README.md)
