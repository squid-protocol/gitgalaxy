# sqlite

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | 100% recall / 100% precision | 76 files | corpus-label | labelled language-crucible files | `tests/detection_accuracy_baseline.json` |
| Functions | not measured | | | | |
| Call links | n/a | | | | |
| Imports | 100% precision / 100% recall | 6 imports | tree-sitter | import statements in AGLA-Information-Systems/openea, artem-shimanski/libdgmpp | `tests/import_graph_accuracy_baseline.json` |
| Keywords | 1 of 42 families: 1 80-97; 32 more decoy-tested only | 186 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | 55 of 55 passed, 0 failed | 55 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

## Not applicable

Not a gap in the evidence: these are questions this language does not have, so they are left out of the
count of stats (4 of 6 that apply are measured).

- **Call links:** the engine's language standard for sqlite defines no `calls_out` rule, so nothing in this language calls anything, so there is no call link to draw (gitgalaxy/standards/language_standards/languages/, and the 'What GitGalaxy explicitly does not track' block on the language's status page where it has one).

[All languages](README.md)
