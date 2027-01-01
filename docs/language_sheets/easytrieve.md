# easytrieve

Context: legacy/mainframe

## What was possible

> Unconfirmed: these statements are a draft until the search log is signed off.

- **Parsers found:** None yet found. Not searched with a dated log; tree-sitter-language-pack, Universal Ctags and GitHub topic search are the first three places to check.
- **Public corpus:** A handful of public repositories, tens of files. No pinned crucible above a size floor. Not yet counted.
- **Reference analyser:** None known, so call links and imports cannot be checked independently.
- **Best method:** An LLM read against source is the strongest method that appears to exist. Not yet run.
- **Why:** Proprietary CA / Broadcom language with a closed toolchain and very little open source written in it.

## Measured

| stat | value | sample | method | against | source |
|---|---|---|---|---|---|
| Detection | not measured | | | | |
| Functions | not measured | | | | |
| Call links | not measured | | | | |
| Imports | n/a | | | | |
| Keywords | decoy test only (10) |  | decoy-test |  | `tests/family_validity_baseline.json` |
| Rosetta | not measured | | | | |
| Answer key | not measured | | | | |

## Not applicable

Not a gap in the evidence: these are questions this language does not have, so they are left out of the
count of stats (0 of 6 that apply are measured).

- **Imports:** the engine's language standard for easytrieve defines no `import` rule, so nothing in this language names another file to pull in, so there is no import edge to draw (gitgalaxy/standards/language_standards/languages/, and the 'What GitGalaxy explicitly does not track' block on the language's status page where it has one).

[All languages](README.md)
