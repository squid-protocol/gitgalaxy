<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `vectorized_math`

Child issue #12221 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A tensor or matrix operation at its site -- an einsum/matmul/tensordot/dot call, or the infix matrix-multiply operator between two value operands

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | gemini-4-neon-high | 19/20 (95%) | 18/20 (90%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| javascript | 1 | V4~ | 6/7 | 0/3 | 12 | 10 | 15 | 7 | 1 |
| python | 1 | V4~ | 4/4 | 0/4 | 14 | 8 | 14 | 8 | 0 |
| typescript | 3 | V4~ | 9/9 | 0/4 | 11 | 13 | 16 | 8 | 0 |

68 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/vectorized_math.json`.
