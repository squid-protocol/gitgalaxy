# bms

Context: legacy/mainframe

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | 100% recall / 100% precision | 10 files | corpus-label | labelled language-crucible files | `tests/detection_accuracy_baseline.json` |
| Functions | 100% precision / 100% recall* | 45 maps | answer-key | answer key over 5 corpora (DFHMDI maps -- the unit BMS's func_start rule extracts); weakest tier sample_verified | `tests/cobol_mainframe/ground_truth_ledger.json` |
| Call links | n/a | | | | |
| Imports | not measured | | | | |
| Keywords | 2 of 14 families: 2 98-100; 4 more decoy-tested only | 71 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | 38 of 38 passed, 0 failed | 38 comparable cells | keyword-rosetta | the 12-probe program, engine a48ee0ad95 | `docs/language_sheets/rosetta_snapshot.json` |
| Answer key | 100% precision / 100% recall; 59% of 9,945 facts cross-verified, weakest tier draft; blind review of 1,212 sampled items found 0 key errors (at most 0.2% at 95%)* | 9,945 facts | answer-key | answer key over 5 corpora, 2 fields; weakest tier draft | `tests/cobol_mainframe/ground_truth_ledger.json` |

* no parser, compiler or person checked this number: the reference is an answer key drafted by a separately written reader and re-read by blind LLM reviewers (method answer-key), or a blind LLM reader's own key (llm-read).

## Not applicable

Not a gap in the evidence: these are questions this language does not have, so they are left out of the
count of stats (5 of 6 that apply are measured).

- **Call links:** the engine's language standard for bms defines no `calls_out` rule, so nothing in this language calls anything, so there is no call link to draw (gitgalaxy/standards/language_standards/languages/, and the 'What GitGalaxy explicitly does not track' block on the language's status page where it has one).

## Answer key fields

The engine against hand-built answer keys: a separately written reader drafted each key, and blind LLM reviewers
re-read the source. The reviewers are LLMs, not people, and no field has a human sign-off. The tier is the
weakest review behind a field in each corpus; the mix column counts facts per tier.

| field | facts | engine matched | engine reported | tier mix |
|---|---|---|---|---|
| symbolic maps | 7,800 | 7,800 | 7,800 | 5,307 cross_verified, 2,493 draft |
| BMS screen fields | 2,145 | 2,145 | 2,145 | 566 cross_verified, 1,579 sample_verified |

### How much of the key was re-read

For the large fields a blind reviewer re-read a sample of the key's facts, not every fact. The error counts are
findings against the key **as first drafted**: where a review found a reader defect, it was fixed afterwards, so
the bound is a conservative one for the key as it is now. A sample bounds the key's error rate; it does not prove
the unsampled facts correct.

| section | items asked | key errors | upper bound on key error (95%) |
|---|---|---|---|
| bms | 1,212 | 0 | 0.25% |
| **all** | **1,212** | **0** | **0.25%** |

[All languages](README.md)
