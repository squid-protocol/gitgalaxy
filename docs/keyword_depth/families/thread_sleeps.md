<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `thread_sleeps`

Child issue #12197 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A call that blocks the current thread or schedules a forced delay -- a sleep, a timed wait, a timeout-driven deferral -- at its invocation

Owner rulings:

- 2026-12-11 (#8863): waiting on other work with no time limit (Go wg.Wait(), a thread join, await) is concurrency, not a sleep: every example the sentence names is timed.
- 2026-12-11 (#8863): a timer call (setTimeout, setInterval) is both thread_sleeps and concurrency -- a deliberate dual.
- 2026-12-11 (#8863): a debounce or throttle wrapper is not a site on the line that wraps; the delay is not at its invocation.

Group taxonomy: not yet fixed (V1).

## Rounds

None yet.

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| acs | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| cobol | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| crystal | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| css | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| dart | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| db2_sql | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| dockerfile | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| groovy | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| html | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| javascript | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| julia | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| livecode | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| m4 | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| pli | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| r | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| rust | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| scala | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| scheme | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| tcl | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
