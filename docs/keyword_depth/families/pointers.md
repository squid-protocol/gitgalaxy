<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `pointers`

Child issue #12214 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A site that takes, holds or dereferences a raw memory address -- an address-of, a pointer declaration or dereference, an unsafe pointer or raw-handle type -- in the language's pointer syntax

Owner rulings:

- 2026-12-27 (#12170): a plain address-of, dereference or pointer declaration (&x, *p, T* p, p->f) is pointers' alone; a reinterpreting cast (reinterpret_cast, (char*)obj), transmute or unsafe block is safety_bypasses'. One line holding both forms may be a site of each.
- 2026-12-29 (#12170): a null-pointer constant or a null test (NULL, nullptr, IntPtr.Zero, ptr::null()) is not a site.

Group taxonomy: not yet fixed (V1).

## Rounds

None yet.

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| cobol | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| crystal | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| dart | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| julia | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| pli | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| r | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| rust | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| scala | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| yacc | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
