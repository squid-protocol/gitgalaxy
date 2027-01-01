<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `inline_asm`

Child issue #12215 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> The opener of an embedded machine-code region -- an inline-assembly statement, block or intrinsic -- in the language's embedding syntax

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | gemini-4-neon-high | 29/30 (96%) | 28/30 (93%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| ada | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | 6/6 | 0/4 | 11 | 10 | 13 | 8 | 0 |
| cpp | 1 | V4~ | 7/7 | 0/4 | 12 | 11 | 15 | 8 | 0 |
| crystal | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| julia | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4~ | 6/6 | 0/4 | 0 | 10 | 6 | 4 | 0 |
| perl | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| rust | 1 | V4~ | 3/4 | 0/4 | 9 | 8 | 9 | 8 | 2 |
| solidity | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V4~ | 7/7 | 0/4 | 0 | 11 | 7 | 4 | 0 |

82 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/inline_asm.json`.
