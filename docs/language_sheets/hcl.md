# hcl

Context: DSL / config

## What was possible

> Unconfirmed: these statements are a draft until the search log is signed off.

- **Parsers found:** Not yet checked.
- **Public corpus:** Not yet counted.
- **Best method:** Not yet decided.
- **Why:** A declarative language: it has blocks and references but no function calls, so call links do not apply.

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | not measured | | | | |
| Functions | not measured | | | | |
| Call links | n/a | | | | |
| Imports | 100% precision / 100% recall | 30 imports | tree-sitter | import statements in terraform-aws-modules/terraform-aws-eks | `tests/import_graph_accuracy_baseline.json` |
| Keywords | decoy test only (32) |  | decoy-test |  | `tests/family_validity_baseline.json` |
| Rosetta | not measured | | | | |
| Answer key | not measured | | | | |

## Not applicable

Not a gap in the evidence: these are questions this language does not have, so they are left out of the
count of stats (1 of 6 that apply are measured).

- **Call links:** the engine's language standard for hcl defines no `calls_out` rule, so nothing in this language calls anything, so there is no call link to draw (gitgalaxy/standards/language_standards/languages/, and the 'What GitGalaxy explicitly does not track' block on the language's status page where it has one).

[All languages](README.md)
