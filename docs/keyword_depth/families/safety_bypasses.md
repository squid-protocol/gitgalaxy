<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `safety_bypasses`

Child issue #12190 (epic #12170). Contract status `declared`; doc `docs/planted_family_contracts.md`.

> A site that opts out of a safety check the language or its tooling would otherwise enforce -- a forced unwrap or unchecked cast, an escape-hatch type, a raw-memory reinterpretation, a swallowed error, or a lint or type-checker suppression -- in the construct's own syntax

Owner rulings:

- 2026-12-27 (#12170): a forced unwrap on an optional or result value (Rust unwrap() and expect(), Kotlin !!, Swift !) is safety_bypasses' alone; an explicit panic!, throw or raise is panics_and_aborts'.
- 2026-12-27 (#12170): a plain address-of, dereference or pointer declaration (&x, *p, T* p, p->f) is pointers' alone; a reinterpreting cast (reinterpret_cast, (char*)obj), transmute or unsafe block is safety_bypasses'. One line holding both forms may be a site of each.

Group taxonomy: not yet fixed (V1).

## Rounds

None yet.

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| clist | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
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
| jcl | 2 | V0 | 0 | 0 | 0 | 0 | 0 |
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
| solidity | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V0 | 0 | 0 | 0 | 0 | 0 |
| tcl | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| yacc | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
| zscript | 3 | V0 | 0 | 0 | 0 | 0 | 0 |
