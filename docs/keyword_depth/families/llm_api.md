<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `llm_api`

Child issue #12220 (epic #12170). Contract status `declared`; doc `docs/unplanted_family_contracts.md`.

> A site that binds the program to a hosted LLM provider's SDK -- an import of the provider's client package or a call on its client -- in the language's own import or call form

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | gemini-4-neon-high | 5/25 (20%) | 5/25 (20%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| javascript | 1 | V4~ | 1/9 | 0/4 | 14 | 13 | 19 | 8 | 16 |
| python | 1 | V4~ | 1/8 | 0/4 | 14 | 12 | 18 | 8 | 15 |
| typescript | 3 | V4~ | 3/8 | 0/3 | 14 | 11 | 18 | 7 | 13 |

78 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/llm_api.json`.
