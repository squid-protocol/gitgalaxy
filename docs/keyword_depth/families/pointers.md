<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `pointers`

Child issue #12212 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A site that takes, holds or dereferences a raw memory address -- an address-of, a pointer declaration or dereference, an unsafe pointer or raw-handle type -- in the language's pointer syntax

Owner rulings:

- 2026-12-27 (#12170): a plain address-of, dereference or pointer declaration (&x, *p, T* p, p->f) is pointers' alone; a reinterpreting cast (reinterpret_cast, (char*)obj), transmute or unsafe block is safety_bypasses'. One line holding both forms may be a site of each.
- 2026-12-29 (#12170): a null-pointer constant or a null test (NULL, nullptr, IntPtr.Zero, ptr::null()) is not a site.

Group taxonomy: fixed 2026-12-31 by churn worker for #12212.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | claude-opus | 9/9 (100%) | - | 12484 |
| 2026-12-29 | hidden | claude-opus | 71/77 (92%) | 60/77 (77%) | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 42/55 (76%) | 37/55 (67%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| cobol | 2 | V4 | 6/6 | 0/4 | 26 | 23 | 33 | 16 | 0 |
| cpp | 1 | V4 | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 1 |
| crystal | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4 | 7/8 | 0/3 | 14 | 11 | 17 | 8 | 1 |
| dart | 3 | V4~ | 6/6 | 0/4 | 0 | 10 | 6 | 4 | 0 |
| embedded_python | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4 | 6/6 | 0/4 | 14 | 10 | 16 | 8 | 0 |
| haskell | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V4 | 4/10 | 0/4 | 14 | 14 | 20 | 8 | 11 |
| java | 1 | V4 | 6/6 | 0/4 | 11 | 10 | 13 | 8 | 0 |
| julia | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4 | 7/8 | 0/4 | 13 | 12 | 17 | 8 | 1 |
| lua | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4~ | 4/7 | 0/4 | 0 | 11 | 7 | 4 | 3 |
| ocaml | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4 | 2/3 | 0/3 | 9 | 6 | 8 | 7 | 3 |
| pli | 2 | V4 | 7/9 | 0/4 | 14 | 13 | 19 | 8 | 2 |
| powershell | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4 | 6/6 | 0/3 | 14 | 9 | 16 | 7 | 0 |
| r | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V4 | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| ruby | 1 | V4 | 5/6 | 0/3 | 10 | 9 | 12 | 7 | 2 |
| rust | 1 | V4 | 8/9 | 1/3 | 14 | 12 | 17 | 9 | 2 |
| scala | 3 | V4~ | 4/6 | 0/4 | 0 | 10 | 6 | 4 | 2 |
| swift | 1 | V4 | 8/8 | 0/2 | 14 | 10 | 18 | 6 | 0 |
| yacc | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V4~ | 9/9 | 0/4 | 0 | 13 | 9 | 4 | 0 |

415 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/pointers.json`.
