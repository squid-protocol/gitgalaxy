# dockerfile

Context: unclassified

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | 100% recall / 100% precision | 5 files | corpus-label | labelled language-crucible files | `tests/detection_accuracy_baseline.json` |
| Functions | not measured | | | | |
| Call links | n/a | | | | |
| Imports | not measured | | | | |
| Keywords | decoy test only (32) |  | decoy-test |  | `tests/family_validity_baseline.json` |
| Rosetta | 58 of 58 passed, 0 failed | 58 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | not measured | | | | |

## Not applicable

Not a gap in the evidence: these are questions this language does not have, so they are left out of the
count of stats (2 of 6 that apply are measured).

- **Call links:** the engine's language standard for dockerfile defines no `calls_out` rule, so nothing in this language calls anything, so there is no call link to draw (gitgalaxy/standards/language_standards/languages/, and the 'What GitGalaxy explicitly does not track' block on the language's status page where it has one).

[All languages](README.md)
