# sqlite

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | 100% recall / 100% precision | 76 files | corpus-label | labelled language-crucible files | `tests/detection_accuracy_baseline.json` |
| Functions | not measured | | | | |
| Call links | not measured | | | | |
| Imports | 100% precision / 100% recall | 6 imports | tree-sitter | import statements in AGLA-Information-Systems/openea, artem-shimanski/libdgmpp | `tests/import_graph_accuracy_baseline.json` |
| Keywords | 2 of 47 families: 1 >90, 1 <50; 36 more decoy-tested only | 186 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | 55 of 55 passed, 0 failed | 55 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

[All languages](README.md)
