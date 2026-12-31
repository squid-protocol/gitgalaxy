# javascript

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | 100% recall / 100% precision | 20 files | corpus-label | labelled language-crucible files | `tests/detection_accuracy_baseline.json` |
| Functions | 99% recall / 98.4% precision | 829 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_javascript.json` |
| Call links | 99.4% precision / 90.3% recall | 528 reference edges | analyser | tsc (allowJs) 6.0.2 | `tests/call_graph_resolution_javascript_baseline.json` |
| Imports | 100% precision / 100% recall | 531 imports | tree-sitter | import statements in axios/axios, expressjs/express | `tests/import_graph_accuracy_baseline.json` |
| Keywords | 16 of 69 families: 12 98-100, 4 80-97; 38 more decoy-tested only | 2,441 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | 59 of 59 passed, 0 failed | 59 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

[All languages](README.md)
