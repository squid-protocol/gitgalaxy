# csd

Context: legacy/mainframe

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | not measured | | | | |
| Functions | 100% precision / 100% recall* | 104 transactions | answer-key | answer key over 5 corpora (DEFINE TRANSACTION resources -- the unit CSD's func_start rule extracts); weakest tier cross_verified | `tests/cobol_mainframe/ground_truth_ledger.json` |
| Call links | n/a | | | | |
| Imports | not measured | | | | |
| Keywords | 2 of 13 families: 2 98-100; 3 more decoy-tested only | 101 oracle functions | tree-sitter | parser-labelled functions, lower of recall and precision per family | `tests/family_validity_baseline.json` |
| Rosetta | not measured | | | | |
| Answer key | 100% precision / 100% recall; 100% of 501 facts cross-verified, weakest tier cross_verified* | 501 facts | answer-key | answer key over 5 corpora, 1 field; weakest tier cross_verified | `tests/cobol_mainframe/ground_truth_ledger.json` |

* no parser, compiler or person checked this number: the reference is an answer key drafted by a separately written reader and re-read by blind LLM reviewers (method answer-key), or a blind LLM reader's own key (llm-read).

## Not applicable

Not a gap in the evidence: these are questions this language does not have, so they are left out of the
count of stats (3 of 6 that apply are measured).

- **Call links:** the engine's language standard for csd defines no `calls_out` rule, so nothing in this language calls anything, so there is no call link to draw (gitgalaxy/standards/language_standards/languages/, and the 'What GitGalaxy explicitly does not track' block on the language's status page where it has one).

## Answer key fields

The engine against hand-built answer keys: a separately written reader drafted each key, and blind LLM reviewers
re-read the source. The reviewers are LLMs, not people, and no field has a human sign-off. The tier is the
weakest review behind a field in each corpus; the mix column counts facts per tier.

| field | facts | engine matched | engine reported | tier mix |
|---|---|---|---|---|
| CSD resources | 501 | 501 | 501 | 501 cross_verified |

[All languages](README.md)
