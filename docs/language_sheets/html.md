# html

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | 100% recall / 100% precision | 54 files | corpus-label | labelled language-crucible files | `tests/detection_accuracy_baseline.json` |
| Functions | 100% recall / 100% precision | 37 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_html.json` |
| Call links | not measured | | | | |
| Imports | 97.2% precision / 37.6% recall | 93 imports | tree-sitter | import statements in mdn/learning-area | `tests/import_graph_accuracy_baseline.json` |
| Keywords | decoy test only (28) |  | decoy-test |  | `tests/family_validity_baseline.json` |
| Rosetta | 53 of 53 passed, 0 failed | 53 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

[All languages](README.md)
