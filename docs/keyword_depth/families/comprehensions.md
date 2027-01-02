<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `comprehensions`

Child issue #12207 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A collection-transform expression -- a comprehension, a map/filter/fold/for-each call, or an inline iteration form -- at its invocation

Owner rulings:

- 2026-12-28 (#12170, PR #12413): a collection aggregate (`.average()`, LINQ `Average` / `Sum`) is a site here, not a scientific one.
- 2026-12-29 (#12170): sorting is not a site in any language.

Group taxonomy: fixed 2027-01-01 by claude-sonnet-5-6 (#12207).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | claude-opus | 77/79 (97%) | 53/79 (67%) | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 51/54 (94%) | 30/54 (55%) | 12484 |
| 2027-01-01 | hidden | claude-opus | 50/50 (100%) | 45/50 (90%) | 12827 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| crystal | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4 | 10/10 | 1/4 | 28 | 25 | 38 | 15 | 1 |
| dart | 3 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| db2_sql | 2 | V4~ | 8/9 | 0/4 | 12 | 13 | 17 | 8 | 1 |
| elixir | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4~ | 3/3 | 0/4 | 11 | 7 | 10 | 8 | 0 |
| groovy | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| haskell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| html | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V4 | 10/10 | 1/4 | 25 | 24 | 33 | 16 | 2 |
| javascript | 1 | V4~ | 8/10 | 0/2 | 14 | 12 | 20 | 6 | 2 |
| julia | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4 | 10/10 | 2/4 | 28 | 23 | 36 | 15 | 3 |
| livecode | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4~ | 6/7 | 0/3 | 13 | 10 | 16 | 7 | 1 |
| ocaml | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4~ | 4/4 | 0/4 | 12 | 8 | 12 | 8 | 0 |
| postgresql | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4~ | 6/6 | 0/4 | 14 | 10 | 16 | 8 | 0 |
| r | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| rust | 1 | V4 | 10/10 | 1/4 | 27 | 25 | 36 | 16 | 2 |
| scala | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| scheme | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4 | 10/10 | 1/4 | 27 | 22 | 33 | 16 | 3 |
| tcl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V4~ | 9/9 | 0/2 | 14 | 11 | 19 | 6 | 0 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

550 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/comprehensions.json`.
