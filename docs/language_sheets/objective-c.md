# objective-c

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | 100% recall / 100% precision | 6 files | corpus-label | labelled language-crucible files | `tests/detection_accuracy_baseline.json` |
| Functions | 96.3% recall / 96.7% precision | 644 functions | tree-sitter | tree-sitter functions on language-crucible | `tests/tree_sitter_accuracy_baseline_objective-c.json` |
| Call links | 100% precision / 99.7% recall | 1,583 calls | tree-sitter | tree-sitter call nodes (which names a function calls) | `tests/call_graph_accuracy_baseline.json` |
| Imports | 100% precision / 99.9% recall | 2,767 imports | tree-sitter | import statements in SDWebImage/SDWebImage, TextureGroup/Texture | `tests/import_graph_accuracy_baseline.json` |
| Keywords | 4 of 60 families: 2 98-100, 2 80-97; 41 more decoy-tested only | 602 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | 59 of 59 passed, 0 failed | 59 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

[All languages](README.md)
