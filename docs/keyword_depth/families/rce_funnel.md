<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `rce_funnel`

Child issue #12222 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A subprocess spawn from application code whose command is a shell or interpreter -- at the spawn call, with the interpreter name in the command

Owner rulings:

- 2026-12-29 (#12170): each site counts once; the former extra 50 a hit is gone.

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | claude-opus | 8/10 (80%) | 0/10 (0%) | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 10/10 (100%) | 0/10 (0%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| javascript | 1 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| typescript | 3 | V4~ | 10/10 | 0/4 | 13 | 14 | 19 | 8 | 0 |

55 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/rce_funnel.json`.
