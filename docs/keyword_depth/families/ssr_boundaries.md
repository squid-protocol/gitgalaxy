<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `ssr_boundaries`

Child issue #12212 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A server-side rendering boundary -- a framework's data-loading or render-mode hook, a server/client directive, or a template-render call -- in the framework's own form

Owner rulings:

- 2026-12-29 (#12170): a type name, import or annotation alone (http.ResponseWriter, HttpServletResponse) is not a site; the hook or render call is.

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | claude-opus | 3/3 (100%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 71/121 (58%) | 19/121 (15%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | 2/4 | 0/4 | 9 | 8 | 9 | 8 | 5 |
| cobol | 2 | V4~ | 2/6 | 1/4 | 13 | 17 | 14 | 16 | 10 |
| cpp | 1 | V4~ | 4/6 | 0/4 | 10 | 10 | 12 | 8 | 3 |
| crystal | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4~ | 4/8 | 0/4 | 13 | 12 | 17 | 8 | 6 |
| dart | 3 | V4~ | 3/3 | 0/3 | 9 | 6 | 8 | 7 | 1 |
| elixir | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4~ | 4/4 | 1/3 | 8 | 7 | 8 | 7 | 1 |
| groovy | 3 | V4~ | 5/6 | 0/4 | 11 | 10 | 13 | 8 | 1 |
| haskell | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V4~ | 2/6 | 1/4 | 7 | 10 | 9 | 8 | 7 |
| html | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V4~ | 3/7 | 1/4 | 12 | 11 | 15 | 8 | 7 |
| javascript | 1 | V4~ | 6/9 | 0/4 | 13 | 13 | 18 | 8 | 4 |
| julia | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4~ | 7/8 | 1/3 | 11 | 11 | 15 | 7 | 4 |
| livecode | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V0 | - | - | 4 | 3 | 0 | 7 | 0 |
| perl | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4~ | 4/8 | 0/3 | 12 | 11 | 16 | 7 | 8 |
| pli | 2 | V4~ | 2/6 | 1/3 | 7 | 9 | 9 | 7 | 7 |
| powershell | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4~ | 7/8 | 0/2 | 12 | 10 | 16 | 6 | 1 |
| r | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V4~ | 3/3 | 0/3 | 9 | 6 | 8 | 7 | 0 |
| rust | 1 | V4~ | 4/8 | 1/4 | 12 | 12 | 16 | 8 | 6 |
| scala | 3 | V4~ | 3/6 | 1/4 | 9 | 10 | 11 | 8 | 6 |
| shell | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4~ | 2/5 | 2/4 | 10 | 9 | 11 | 8 | 9 |
| typescript | 3 | V4~ | 4/10 | 0/4 | 14 | 14 | 20 | 8 | 8 |
| zig | 3 | V0 | - | - | 4 | 4 | 0 | 8 | 0 |

412 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/ssr_boundaries.json`.
