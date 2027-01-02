<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `thread_sleeps`

Child issue #12197 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A call that blocks the current thread or schedules a forced delay -- a sleep, a timed wait, a timeout-driven deferral -- at its invocation

Owner rulings:

- 2026-12-11 (#8863): waiting on other work with no time limit (Go wg.Wait(), a thread join, await) is concurrency, not a sleep: every example the sentence names is timed.
- 2026-12-11 (#8863): a timer call (setTimeout, setInterval) is both thread_sleeps and concurrency -- a deliberate dual.
- 2026-12-11 (#8863): a debounce or throttle wrapper is not a site on the line that wraps; the delay is not at its invocation.

Group taxonomy: fixed 2026-12-31 by churn worker for #12197.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | claude-opus | 8/8 (100%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 244/272 (89%) | 89/272 (32%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 5/5 | 0/2 | 9 | 7 | 10 | 6 | 0 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 3/4 | 0/4 | 10 | 8 | 10 | 8 | 1 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | 8/8 | 0/2 | 14 | 10 | 18 | 6 | 0 |
| cobol | 2 | V4~ | 5/6 | 0/3 | 23 | 20 | 29 | 14 | 1 |
| cpp | 1 | V4~ | 7/8 | 0/2 | 12 | 10 | 16 | 6 | 1 |
| crystal | 3 | V4~ | 4/4 | 0/2 | 9 | 6 | 9 | 6 | 0 |
| csharp | 1 | V4~ | 7/9 | 0/3 | 13 | 12 | 18 | 7 | 2 |
| css | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 4 |
| dart | 3 | V4~ | 2/2 | 0/4 | 10 | 6 | 8 | 8 | 0 |
| db2_sql | 2 | V1 | - | - | 4 | 3 | 0 | 7 | 0 |
| dockerfile | 3 | V4~ | 1/2 | 0/4 | 5 | 6 | 3 | 8 | 1 |
| elixir | 3 | V4~ | 6/7 | 0/4 | 12 | 11 | 15 | 8 | 1 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 6/7 | 0/3 | 12 | 10 | 15 | 7 | 1 |
| fortran | 3 | V4~ | 2/2 | 0/4 | 7 | 6 | 5 | 8 | 0 |
| fsharp | 3 | V4~ | 7/8 | 0/3 | 12 | 11 | 16 | 7 | 1 |
| go | 1 | V4~ | 6/7 | 0/0 | 11 | 7 | 14 | 4 | 1 |
| groovy | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| haskell | 3 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| hcl | 3 | V4~ | 1/2 | 0/2 | 5 | 4 | 3 | 6 | 1 |
| hlasm | 2 | V4~ | 6/6 | 0/2 | 10 | 8 | 12 | 6 | 0 |
| html | 3 | V4~ | 3/3 | 0/3 | 6 | 6 | 5 | 7 | 0 |
| java | 1 | V4~ | 9/9 | 0/2 | 14 | 11 | 19 | 6 | 0 |
| javascript | 1 | V4~ | 7/8 | 0/3 | 10 | 11 | 14 | 7 | 1 |
| julia | 3 | V4~ | 4/4 | 0/2 | 9 | 6 | 9 | 6 | 0 |
| kotlin | 1 | V4 | 8/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| livecode | 3 | V4~ | 2/2 | 0/3 | 7 | 5 | 5 | 7 | 0 |
| lua | 3 | V4~ | 5/8 | 0/3 | 13 | 11 | 17 | 7 | 3 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 1/2 | 0/3 | 5 | 5 | 3 | 7 | 1 |
| matlab | 3 | V4~ | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| nim | 3 | V4~ | 8/8 | 0/3 | 11 | 11 | 15 | 7 | 0 |
| objective-c | 3 | V4~ | 6/6 | 0/4 | 13 | 10 | 15 | 8 | 0 |
| ocaml | 3 | V4~ | 6/6 | 0/4 | 11 | 10 | 13 | 8 | 0 |
| perl | 3 | V4~ | 5/6 | 0/3 | 12 | 9 | 14 | 7 | 1 |
| php | 1 | V4 | 4/4 | 0/2 | 12 | 6 | 12 | 6 | 0 |
| pli | 2 | V4~ | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| postgresql | 3 | V4~ | 3/3 | 0/4 | 7 | 7 | 6 | 8 | 0 |
| powershell | 3 | V4~ | 6/6 | 0/3 | 12 | 9 | 14 | 7 | 0 |
| python | 1 | V4~ | 8/9 | 0/1 | 13 | 10 | 18 | 5 | 1 |
| r | 3 | V4~ | 2/2 | 0/3 | 7 | 5 | 5 | 7 | 0 |
| rexx | 2 | V4~ | 2/6 | 0/4 | 7 | 10 | 9 | 8 | 5 |
| ruby | 1 | V4 | 6/7 | 0/2 | 10 | 9 | 13 | 6 | 0 |
| rust | 1 | V4~ | 6/6 | 0/3 | 10 | 9 | 12 | 7 | 0 |
| scala | 3 | V4~ | 9/9 | 1/3 | 12 | 12 | 17 | 7 | 1 |
| scheme | 3 | V4~ | 5/5 | 0/2 | 11 | 7 | 12 | 6 | 0 |
| shell | 3 | V4~ | 2/2 | 0/3 | 6 | 5 | 4 | 7 | 0 |
| sqlite | 3 | V1 | - | - | 4 | 2 | 0 | 6 | 0 |
| swift | 1 | V4 | 7/7 | 0/3 | 14 | 10 | 17 | 7 | 0 |
| tcl | 3 | V4~ | 3/4 | 0/3 | 7 | 7 | 7 | 7 | 1 |
| typescript | 3 | V4~ | 5/6 | 0/4 | 9 | 10 | 11 | 8 | 1 |
| yaml | 3 | V4~ | 4/6 | 0/2 | 7 | 8 | 9 | 6 | 2 |
| zig | 3 | V4~ | 5/5 | 0/2 | 8 | 7 | 9 | 6 | 0 |

938 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/thread_sleeps.json`.
