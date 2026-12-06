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
| Call links | not measured | | | | |
| Imports | 100% precision / 100% recall | 30 imports | tree-sitter | import statements in terraform-aws-modules/terraform-aws-eks | `tests/import_graph_accuracy_baseline.json` |
| Keywords | decoy test only (35) |  | decoy-test |  | `tests/family_validity_baseline.json` |
| Rosetta | not measured | | | | |
| Answer key | not measured | | | | |

[All languages](README.md)
