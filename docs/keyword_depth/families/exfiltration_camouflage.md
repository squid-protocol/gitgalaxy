<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `exfiltration_camouflage`

Child issue #12218 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> An outbound HTTP call whose target or payload carries a telemetry-, metrics-, audit- or log-shaped name -- at the call

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | claude-opus | 17/18 (94%) | 5/18 (27%) | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 2/8 (25%) | 2/8 (25%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| javascript | 1 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| python | 1 | V4~ | 8/8 | 0/4 | 12 | 12 | 16 | 8 | 0 |
| typescript | 3 | V4~ | 2/8 | 0/4 | 0 | 12 | 8 | 4 | 6 |

64 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/exfiltration_camouflage.json`.
