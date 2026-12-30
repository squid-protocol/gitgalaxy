<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `safety_bypasses`

Child issue #12190 (epic #12170). Contract status `declared`; doc `docs/planted_family_contracts.md`.

> A site that opts out of a safety check the language or its tooling would otherwise enforce -- a forced unwrap or unchecked cast, an escape-hatch type, a raw-memory reinterpretation, a swallowed error, or a lint or type-checker suppression -- in the construct's own syntax

Owner rulings:

- 2026-12-27 (#12170): a forced unwrap on an optional or result value (Rust unwrap() and expect(), Kotlin !!, Swift !) is safety_bypasses' alone; an explicit panic!, throw or raise is panics_and_aborts'.
- 2026-12-27 (#12170): a plain address-of, dereference or pointer declaration (&x, *p, T* p, p->f) is pointers' alone; a reinterpreting cast (reinterpret_cast, (char*)obj), transmute or unsafe block is safety_bypasses'. One line holding both forms may be a site of each.
- 2026-12-28 (#12170, PR #12413): every reinterpretation, whatever its spelling, is a site here and an explicit_casts site too (`transmute`, `unsafeBitCast`, `Unsafe.As`, `ctypes.cast`, `reinterpret_cast`, a C pointer cast); Kotlin `as` counts here only when its target is a generic type or a type parameter, as Java's `(T)x`.
- 2026-12-29 (#12170): COBOL REDEFINES is an explicit_casts site but not a safety_bypasses site, an exception to the 2026-12-28 reinterpretation ruling: it is an ordinary record-layout clause.
- 2026-12-29 (#12170): reading past locks (WITH UR, SKIP LOCKED) and silencing errors (REXX MSG('OFF'), CLIST CONTROL NOMSG, LiveCode `lock errorDialogs`, make `-include`) are sites.

Group taxonomy: fixed 2026-12-27 by churn worker for #12190.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 42/75 (56%) | - | 12307 |
| 2026-12-27 | hidden | gemini-4-neon-high | 33/41 (80%) | 17/41 (41%) | 12314 |
| 2026-12-28 | hidden | gemini-4-neon-high | 24/27 (88%) | 11/27 (40%) | 12347 |
| 2026-12-28 | hidden | gemini-4-neon-high | 24/27 (88%) | 15/27 (55%) | 12387 |
| 2026-12-28 | first | gemini-4-neon-high | 6/16 (37%) | - | 12412 |
| 2026-12-28 | hidden | gemini-4-neon-high | 14/16 (87%) | 6/16 (37%) | 12412 |
| 2026-12-29 | hidden | claude-opus | 9/13 (69%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 171/219 (78%) | 71/219 (32%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 6/6 | 0/4 | 13 | 10 | 15 | 8 | 0 |
| ada | 3 | V4~ | 6/9 | 0/4 | 12 | 13 | 17 | 8 | 3 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 5/5 | 1/4 | 12 | 9 | 13 | 8 | 2 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 3/7 | 0/4 | 8 | 11 | 11 | 8 | 5 |
| clist | 2 | V3~ | - | - | 9 | 4 | 5 | 8 | 1 |
| cobol | 2 | V4~ | 4/6 | 0/3 | 23 | 17 | 25 | 15 | 4 |
| cpp | 1 | V4 | 8/9 | 0/4 | 11 | 13 | 16 | 8 | 1 |
| crystal | 3 | V4~ | 5/8 | 0/4 | 10 | 12 | 14 | 8 | 3 |
| csharp | 1 | V4 | 9/10 | 0/4 | 13 | 14 | 19 | 8 | 2 |
| css | 3 | V4~ | 1/1 | 0/4 | 6 | 5 | 3 | 8 | 0 |
| dart | 3 | V4~ | 6/6 | 0/4 | 11 | 10 | 13 | 8 | 0 |
| db2_sql | 2 | V4~ | 2/3 | 0/4 | 8 | 7 | 7 | 8 | 2 |
| dockerfile | 3 | V4~ | 2/2 | 0/3 | 8 | 5 | 6 | 7 | 0 |
| elixir | 3 | V4~ | 4/4 | 0/4 | 11 | 8 | 11 | 8 | 3 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 2/4 | 0/4 | 8 | 8 | 8 | 8 | 3 |
| fortran | 3 | V4~ | 5/7 | 0/4 | 9 | 11 | 12 | 8 | 3 |
| fsharp | 3 | V4~ | 6/9 | 0/4 | 13 | 13 | 18 | 8 | 4 |
| go | 1 | V4 | 7/8 | 0/4 | 11 | 12 | 15 | 8 | 0 |
| groovy | 3 | V4~ | 4/4 | 0/4 | 20 | 18 | 22 | 16 | 1 |
| haskell | 3 | V4~ | 5/8 | 0/4 | 12 | 12 | 16 | 8 | 4 |
| hcl | 3 | V4~ | 3/3 | 0/4 | 8 | 7 | 7 | 8 | 0 |
| hlasm | 2 | V4~ | 0/2 | 0/3 | 9 | 5 | 7 | 7 | 5 |
| html | 3 | V4~ | 4/5 | 0/4 | 9 | 9 | 10 | 8 | 1 |
| java | 1 | V4 | 8/9 | 0/4 | 9 | 13 | 14 | 8 | 1 |
| javascript | 1 | V4 | 3/5 | 0/4 | 8 | 9 | 9 | 8 | 2 |
| jcl | 2 | V4~ | 3/5 | 0/4 | 23 | 22 | 29 | 16 | 10 |
| julia | 3 | V4~ | 5/8 | 0/4 | 11 | 12 | 15 | 8 | 4 |
| kotlin | 1 | V4 | 6/8 | 0/4 | 7 | 12 | 11 | 8 | 0 |
| livecode | 3 | V4~ | 1/2 | 0/2 | 8 | 4 | 6 | 6 | 0 |
| lua | 3 | V4~ | 5/6 | 0/4 | 8 | 10 | 10 | 8 | 1 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 2/3 | 0/3 | 7 | 6 | 6 | 7 | 1 |
| matlab | 3 | V4~ | 3/4 | 0/4 | 8 | 8 | 8 | 8 | 1 |
| nim | 3 | V4~ | 8/8 | 0/4 | 11 | 12 | 15 | 8 | 0 |
| objective-c | 3 | V4~ | 6/6 | 0/4 | 12 | 10 | 14 | 8 | 0 |
| ocaml | 3 | V4~ | 8/9 | 0/4 | 13 | 13 | 18 | 8 | 2 |
| perl | 3 | V4~ | 1/2 | 0/3 | 10 | 5 | 8 | 7 | 2 |
| php | 1 | V4 | 6/7 | 0/4 | 8 | 11 | 11 | 8 | 0 |
| pli | 2 | V4~ | 6/9 | 0/4 | 14 | 13 | 19 | 8 | 5 |
| postgresql | 3 | V4~ | 4/4 | 0/4 | 11 | 8 | 11 | 8 | 0 |
| powershell | 3 | V4~ | 5/6 | 0/3 | 11 | 9 | 13 | 7 | 1 |
| python | 1 | V4 | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| r | 3 | V4~ | 4/5 | 0/3 | 10 | 8 | 11 | 7 | 1 |
| rexx | 2 | V4~ | 0/3 | 0/4 | 9 | 7 | 8 | 8 | 4 |
| ruby | 1 | V4 | 4/4 | 0/4 | 8 | 8 | 8 | 8 | 0 |
| rust | 1 | V4 | 9/10 | 0/4 | 13 | 14 | 19 | 8 | 1 |
| scala | 3 | V4~ | 7/7 | 0/4 | 27 | 25 | 36 | 16 | 2 |
| scheme | 3 | V4~ | 7/9 | 0/3 | 11 | 12 | 16 | 7 | 2 |
| shell | 3 | V4~ | 1/2 | 0/3 | 10 | 5 | 8 | 7 | 1 |
| solidity | 3 | V4~ | 2/2 | 0/3 | 9 | 5 | 7 | 7 | 1 |
| sqlite | 3 | V4~ | 0/2 | 0/2 | 9 | 4 | 7 | 6 | 2 |
| swift | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| tcl | 3 | V4~ | 2/2 | 0/3 | 6 | 5 | 4 | 7 | 0 |
| typescript | 3 | V4~ | 7/8 | 0/4 | 13 | 12 | 17 | 8 | 2 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V4~ | 6/7 | 0/4 | 12 | 11 | 15 | 8 | 2 |
| zig | 3 | V4~ | 8/8 | 0/4 | 12 | 12 | 16 | 8 | 0 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | groovy | java | javascript | kotlin | php | python | ruby | rust | scala | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| access | . | . | . | . | 1 | . | . | . | . | . | . | . | 1 | . |
| assert | . | . | 1 | . | . | 1 | . | . | 1 | 2 | . | 1 | . | . |
| assertion | 2 | 1 | . | . | . | . | . | . | 1 | . | . | . | . | 2 |
| bounds | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . |
| cast | 4 | 7 | 3 | 3 | 4 | 2 | . | 3 | . | 2 | . | 2 | 5 | 6 |
| catch | . | 1 | . | . | 1 | . | . | 2 | 3 | 1 | 2 | . | 1 | 1 |
| check | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . |
| checked | . | . | 1 | 2 | . | 1 | 1 | . | . | 1 | . | . | . | . |
| concurrency | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 |
| constness | 1 | 2 | . | . | . | . | . | . | . | . | . | . | . | . |
| conversion | . | . | . | . | . | . | . | . | 1 | . | . | . | . | . |
| declaration | 1 | 1 | . | 1 | . | . | 1 | 1 | . | 1 | . | . | . | . |
| error | 2 | 3 | 2 | . | . | . | 5 | . | . | . | . | . | . | 2 |
| escape | . | 1 | 2 | . | . | 1 | . | 1 | . | 2 | 2 | . | . | 2 |
| guard | . | . | . | . | 1 | . | . | 1 | . | 2 | . | . | 2 | . |
| handling | . | . | 1 | 1 | . | 1 | 2 | . | . | 1 | . | 2 | . | . |
| memory | . | . | 2 | 4 | . | 3 | . | 1 | 1 | 1 | . | 2 | . | 2 |
| navigation | . | . | 1 | . | . | . | 1 | 1 | 1 | . | 1 | . | . | 1 |
| negation | 1 | . | 1 | . | 1 | . | 1 | . | . | . | 1 | . | . | 1 |
| overflow | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . |
| pointer | 1 | 1 | . | . | . | . | . | . | . | . | . | . | . | . |
| precondition | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . |
| reflection | . | . | . | 1 | . | 1 | . | . | . | . | . | . | . | . |
| reinterpretation | 5 | 4 | 3 | 3 | . | 1 | 1 | . | . | 2 | . | 1 | . | 4 |
| rescue | . | . | . | . | . | . | . | . | . | . | 2 | . | . | . |
| safe | . | . | 1 | . | . | 1 | . | . | . | . | . | 1 | . | . |
| safecast | . | . | . | . | . | . | . | 1 | . | . | . | . | . | . |
| safenav | . | . | . | . | . | . | . | 1 | 1 | . | 1 | . | . | . |
| suppress | . | . | . | . | 2 | . | . | 1 | 4 | 3 | 1 | . | 3 | . |
| suppression | 2 | 2 | 2 | 1 | 2 | 2 | 3 | 1 | 2 | 3 | . | 2 | 3 | . |
| swallow | . | 1 | 1 | 5 | 4 | 3 | 2 | 2 | 4 | 4 | 4 | 2 | 4 | 1 |
| unchecked | . | . | 1 | . | . | . | . | . | . | . | . | . | . | . |
| unsafe | . | . | 1 | 1 | . | 1 | . | . | . | . | . | 4 | 1 | . |
| unwrap | . | . | 3 | 1 | 4 | 4 | . | 3 | . | . | 1 | 9 | 7 | 5 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-safety_bypasses-first-01` | first | reinterpretation | raw buffer pointer cast | counted |
| `c-safety_bypasses-first-02` | first | constness | cast stripping const qualifier | counted |
| `c-safety_bypasses-first-03` | first | reinterpretation | union type punning | missed |
| `c-safety_bypasses-first-04` | first | suppression | GCC diagnostic ignore pragma | counted |
| `c-safety_bypasses-first-05` | first | assertion | ordinary assert call | left alone |
| `c-safety_bypasses-first-06` | first | error | error check logging with perror | left alone |
| `c-safety_bypasses-first-07` | first | cast | safe numeric cast | left alone |
| `c-safety_bypasses-first-08` | first | declaration | plain constant declaration | left alone |
| `c-safety_bypasses-holdout-01` | holdout | cast | pointer reinterpreting cast | counted |
| `c-safety_bypasses-holdout-02` | holdout | reinterpretation | integer-to-pointer address cast | counted |
| `c-safety_bypasses-holdout-03` | holdout | reinterpretation | pointer-to-integer cast | missed |
| `c-safety_bypasses-holdout-04` | holdout | cast | function pointer cast | missed |
| `c-safety_bypasses-holdout-05` | holdout | reinterpretation | union type punning | missed |
| `c-safety_bypasses-holdout-06` | holdout | error | void cast discarding return value | missed |
| `c-safety_bypasses-holdout-07` | holdout | suppression | GCC diagnostic pragma suppression | counted |
| `c-safety_bypasses-holdout-08` | holdout | pointer | plain address-of and dereference | left alone |
| `c-safety_bypasses-holdout-09` | holdout | cast | plain numeric widening cast | left alone |
| `c-safety_bypasses-holdout-10` | holdout | assertion | assert precondition check | left alone |
| `c-safety_bypasses-holdout-11` | holdout | negation | logical negation and not-equals guard | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-safety_bypasses-first-01` | first | reinterpretation | reinterpret_cast expression | counted |
| `cpp-safety_bypasses-first-02` | first | constness | const_cast expression | counted |
| `cpp-safety_bypasses-first-03` | first | reinterpretation | std::reinterpret_pointer_cast call | counted |
| `cpp-safety_bypasses-first-04` | first | constness | std::const_pointer_cast call | counted |
| `cpp-safety_bypasses-first-05` | first | swallow | empty catch-all block | counted |
| `cpp-safety_bypasses-first-06` | first | suppression | GCC diagnostic ignore pragma | counted |
| `cpp-safety_bypasses-first-07` | first | escape | std::launder call | counted |
| `cpp-safety_bypasses-first-08` | first | cast | checked dynamic_cast | left alone |
| `cpp-safety_bypasses-first-09` | first | catch | catch block logging error | left alone |
| `cpp-safety_bypasses-first-10` | first | assertion | ordinary assert call | left alone |
| `cpp-safety_bypasses-first-11` | first | declaration | plain optional declaration | left alone |
| `cpp-safety_bypasses-holdout-01` | holdout | cast | reinterpret_cast type reinterpretation | counted |
| `cpp-safety_bypasses-holdout-02` | holdout | cast | const_cast qualifier removal | counted |
| `cpp-safety_bypasses-holdout-03` | holdout | cast | C-style pointer reinterpreting cast | counted |
| `cpp-safety_bypasses-holdout-04` | holdout | cast | unchecked static_cast from void pointer | counted |
| `cpp-safety_bypasses-holdout-05` | holdout | reinterpretation | std::bit_cast bit reinterpretation | counted |
| `cpp-safety_bypasses-holdout-06` | holdout | reinterpretation | std::reinterpret_pointer_cast smart pointer cast | counted |
| `cpp-safety_bypasses-holdout-07` | holdout | error | empty catch-all block | counted |
| `cpp-safety_bypasses-holdout-08` | holdout | error | static_cast to void discarding result | missed |
| `cpp-safety_bypasses-holdout-09` | holdout | suppression | compiler diagnostic pragma suppression | counted |
| `cpp-safety_bypasses-holdout-10` | holdout | cast | runtime-checked dynamic_cast | left alone |
| `cpp-safety_bypasses-holdout-11` | holdout | cast | numeric widening static_cast | left alone |
| `cpp-safety_bypasses-holdout-12` | holdout | error | catch block logging error | left alone |
| `cpp-safety_bypasses-holdout-13` | holdout | pointer | plain pointer declaration and member access | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-safety_bypasses-first-01` | first | unwrap | null-forgiving postfix operator | counted |
| `csharp-safety_bypasses-first-02` | first | unwrap | Nullable.Value forced unwrap | missed |
| `csharp-safety_bypasses-first-03` | first | escape | dynamic escape-hatch type | counted |
| `csharp-safety_bypasses-first-04` | first | unsafe | unsafe block | counted |
| `csharp-safety_bypasses-first-05` | first | unchecked | unchecked overflow bypass | counted |
| `csharp-safety_bypasses-first-06` | first | reinterpretation | Unsafe.As raw memory reinterpretation | counted |
| `csharp-safety_bypasses-first-07` | first | reinterpretation | MemoryMarshal.Cast span reinterpretation | counted |
| `csharp-safety_bypasses-first-08` | first | swallow | empty catch swallowed exception | counted |
| `csharp-safety_bypasses-first-09` | first | suppression | pragma warning disable suppression | counted |
| `csharp-safety_bypasses-first-10` | first | handling | catch logging error | left alone |
| `csharp-safety_bypasses-first-11` | first | checked | is pattern checked cast | left alone |
| `csharp-safety_bypasses-first-12` | first | safe | null-coalescing safe fallback | left alone |
| `csharp-safety_bypasses-first-13` | first | assert | comment-free ordinary assertion | left alone |
| `csharp-safety_bypasses-holdout-01` | holdout | unwrap | null-forgiving operator | counted |
| `csharp-safety_bypasses-holdout-02` | holdout | memory | unsafe code block | counted |
| `csharp-safety_bypasses-holdout-03` | holdout | overflow | unchecked arithmetic expression | counted |
| `csharp-safety_bypasses-holdout-04` | holdout | escape | dynamic type escape hatch | counted |
| `csharp-safety_bypasses-holdout-05` | holdout | error | empty catch block | counted |
| `csharp-safety_bypasses-holdout-06` | holdout | suppression | pragma warning disable | counted |
| `csharp-safety_bypasses-holdout-07` | holdout | cast | Unsafe.As unchecked reference cast | counted |
| `csharp-safety_bypasses-holdout-08` | holdout | reinterpretation | MemoryMarshal.Cast span reinterpretation | counted |
| `csharp-safety_bypasses-holdout-09` | holdout | memory | Unsafe.SkipInit uninitialized variable | missed |
| `csharp-safety_bypasses-holdout-10` | holdout | cast | Unsafe.AsRef readonly bypass | counted |
| `csharp-safety_bypasses-holdout-11` | holdout | navigation | null-conditional and coalescing | left alone |
| `csharp-safety_bypasses-holdout-12` | holdout | negation | logical negation and not-equals | left alone |
| `csharp-safety_bypasses-holdout-13` | holdout | error | catch block logging error | left alone |
| `csharp-safety_bypasses-holdout-14` | holdout | cast | safe cast with null check | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-safety_bypasses-first-01` | first | unwrap | unchecked single-value type assertion | counted |
| `go-safety_bypasses-first-02` | first | reinterpretation | unsafe.Pointer raw pointer conversion | counted |
| `go-safety_bypasses-first-03` | first | reinterpretation | unsafe.Slice raw memory slice | counted |
| `go-safety_bypasses-first-04` | first | reinterpretation | unsafe.String raw memory string | counted |
| `go-safety_bypasses-first-05` | first | unsafe | unsafe.Add pointer arithmetic | counted |
| `go-safety_bypasses-first-06` | first | swallow | blank identifier swallowed error | counted |
| `go-safety_bypasses-first-07` | first | suppression | nolint directive suppression | counted |
| `go-safety_bypasses-first-08` | first | checked | comma-ok checked type assertion | left alone |
| `go-safety_bypasses-first-09` | first | handling | error check returning wrapped error | left alone |
| `go-safety_bypasses-first-10` | first | checked | type switch safe narrowing | left alone |
| `go-safety_bypasses-first-11` | first | declaration | typed variable declaration without bypass | left alone |
| `go-safety_bypasses-holdout-01` | holdout | cast | unchecked type assertion | counted |
| `go-safety_bypasses-holdout-02` | holdout | swallow | discarded error return | counted |
| `go-safety_bypasses-holdout-03` | holdout | swallow | ignored recover call | counted |
| `go-safety_bypasses-holdout-04` | holdout | memory | unsafe.Pointer reinterpretation | counted |
| `go-safety_bypasses-holdout-05` | holdout | memory | unsafe.Add pointer arithmetic | counted |
| `go-safety_bypasses-holdout-06` | holdout | memory | unsafe.Slice unchecked slice | counted |
| `go-safety_bypasses-holdout-07` | holdout | memory | unsafe.String zero-copy alias | counted |
| `go-safety_bypasses-holdout-08` | holdout | reflection | reflect UnsafePointer escape | counted |
| `go-safety_bypasses-holdout-09` | holdout | cast | comma-ok safe type assertion | left alone |
| `go-safety_bypasses-holdout-10` | holdout | swallow | range loop blank index | left alone |
| `go-safety_bypasses-holdout-11` | holdout | swallow | recover with logging | left alone |
| `go-safety_bypasses-holdout-12` | holdout | cast | numeric widening conversion | left alone |

### groovy

| case | set | group | form | status |
|---|---|---|---|---|
| `groovy-safety_bypasses-first-01` | first | unwrap | Optional.get forced unwrap | counted |
| `groovy-safety_bypasses-first-02` | first | cast | unchecked generic cast | counted |
| `groovy-safety_bypasses-first-03` | first | swallow | empty catch block | counted |
| `groovy-safety_bypasses-first-04` | first | suppression | SuppressWarnings annotation | counted |
| `groovy-safety_bypasses-first-05` | first | suppression | CompileDynamic type-checker opt-out | counted |
| `groovy-safety_bypasses-first-06` | first | access | reflection setAccessible bypass | counted |
| `groovy-safety_bypasses-first-07` | first | negation | double logical negation | left alone |
| `groovy-safety_bypasses-first-08` | first | guard | safe navigation with Elvis default | left alone |
| `groovy-safety_bypasses-first-09` | first | cast | guarded runtime-checked cast | left alone |
| `groovy-safety_bypasses-first-10` | first | catch | catch block logging and returning | false hit |
| `groovy-safety_bypasses-holdout-01` | holdout | unwrap | Optional.get forced unwrap | counted |
| `groovy-safety_bypasses-holdout-02` | holdout | cast | unchecked generic cast | counted |
| `groovy-safety_bypasses-holdout-03` | holdout | swallow | empty catch block | counted |
| `groovy-safety_bypasses-holdout-04` | holdout | swallow | IOUtils.closeQuietly swallowed error | counted |
| `groovy-safety_bypasses-holdout-05` | holdout | suppress | @SuppressWarnings compiler suppression | counted |
| `groovy-safety_bypasses-holdout-06` | holdout | suppress | @CompileDynamic type-checker opt-out | counted |
| `groovy-safety_bypasses-holdout-07` | holdout | unwrap | safe navigation with Elvis default | left alone |
| `groovy-safety_bypasses-holdout-08` | holdout | unwrap | Map.get with Optional.orElse default | left alone |
| `groovy-safety_bypasses-holdout-09` | holdout | cast | instanceof-guarded runtime-checked cast | left alone |
| `groovy-safety_bypasses-holdout-10` | holdout | swallow | catch block that logs error | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-safety_bypasses-first-01` | first | unwrap | Optional.get forced unwrap | counted |
| `java-safety_bypasses-first-02` | first | swallow | empty catch swallowed exception | counted |
| `java-safety_bypasses-first-03` | first | suppression | SuppressWarnings compiler suppression | counted |
| `java-safety_bypasses-first-04` | first | unsafe | sun.misc.Unsafe escape hatch | counted |
| `java-safety_bypasses-first-05` | first | reinterpretation | MemorySegment.reinterpret raw memory | counted |
| `java-safety_bypasses-first-06` | first | handling | catch logging error | left alone |
| `java-safety_bypasses-first-07` | first | checked | instanceof checked pattern match | left alone |
| `java-safety_bypasses-first-08` | first | safe | Optional.orElse safe fallback | left alone |
| `java-safety_bypasses-first-09` | first | assert | comment-free ordinary assertion | left alone |
| `java-safety_bypasses-holdout-01` | holdout | unwrap | Optional.get forced unwrap | counted |
| `java-safety_bypasses-holdout-02` | holdout | cast | unchecked generic cast | counted |
| `java-safety_bypasses-holdout-03` | holdout | escape | raw generic type | missed |
| `java-safety_bypasses-holdout-04` | holdout | swallow | empty catch block | counted |
| `java-safety_bypasses-holdout-05` | holdout | suppression | SuppressWarnings annotation | counted |
| `java-safety_bypasses-holdout-06` | holdout | reflection | reflection setAccessible bypass | counted |
| `java-safety_bypasses-holdout-07` | holdout | memory | Unsafe raw memory read | counted |
| `java-safety_bypasses-holdout-08` | holdout | memory | Unsafe allocateInstance bypass | counted |
| `java-safety_bypasses-holdout-09` | holdout | memory | MemorySegment reinterpret | counted |
| `java-safety_bypasses-holdout-10` | holdout | unwrap | Optional.orElse default value | left alone |
| `java-safety_bypasses-holdout-11` | holdout | cast | instanceof pattern safe cast | left alone |
| `java-safety_bypasses-holdout-12` | holdout | swallow | catch block with logging | left alone |
| `java-safety_bypasses-holdout-13` | holdout | unwrap | requireNonNull precondition | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-safety_bypasses-first-01` | first | swallow | empty catch swallowed error | counted |
| `javascript-safety_bypasses-first-02` | first | swallow | promise catch empty handler | counted |
| `javascript-safety_bypasses-first-03` | first | suppression | eslint-disable-next-line suppression | counted |
| `javascript-safety_bypasses-first-04` | first | suppression | ts-ignore type-checker suppression | counted |
| `javascript-safety_bypasses-first-05` | first | handling | catch logging error | left alone |
| `javascript-safety_bypasses-first-06` | first | handling | promise catch logging and rethrowing | left alone |
| `javascript-safety_bypasses-first-07` | first | checked | typeof runtime type check | left alone |
| `javascript-safety_bypasses-first-08` | first | declaration | plain variable declaration | left alone |
| `javascript-safety_bypasses-holdout-01` | holdout | error | empty catch block | counted |
| `javascript-safety_bypasses-holdout-02` | holdout | error | empty promise catch handler | counted |
| `javascript-safety_bypasses-holdout-03` | holdout | error | empty then rejection handler | missed |
| `javascript-safety_bypasses-holdout-04` | holdout | reinterpretation | TypedArray buffer reinterpretation | missed |
| `javascript-safety_bypasses-holdout-05` | holdout | suppression | eslint-disable-next-line suppression | counted |
| `javascript-safety_bypasses-holdout-06` | holdout | error | catch block returning fallback | left alone |
| `javascript-safety_bypasses-holdout-07` | holdout | error | promise catch returning fallback | left alone |
| `javascript-safety_bypasses-holdout-08` | holdout | navigation | optional chaining and nullish coalescing | left alone |
| `javascript-safety_bypasses-holdout-09` | holdout | negation | double negation and strict not-equals | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-safety_bypasses-first-01` | first | unwrap | non-null assertion !! operator | counted |
| `kotlin-safety_bypasses-first-02` | first | suppression | @Suppress annotation | counted |
| `kotlin-safety_bypasses-first-03` | first | swallow | empty catch block | counted |
| `kotlin-safety_bypasses-first-04` | first | cast | safe cast as? operator | left alone |
| `kotlin-safety_bypasses-first-05` | first | catch | catch block logging error | left alone |
| `kotlin-safety_bypasses-first-06` | first | navigation | safe call with Elvis default | left alone |
| `kotlin-safety_bypasses-first-07` | first | declaration | plain typed declaration | left alone |
| `kotlin-safety_bypasses-holdout-01` | holdout | unwrap | not-null assertion !! | counted |
| `kotlin-safety_bypasses-holdout-02` | holdout | unwrap | Result.getOrThrow forced unwrap | counted |
| `kotlin-safety_bypasses-holdout-03` | holdout | cast | unchecked generic cast | counted |
| `kotlin-safety_bypasses-holdout-04` | holdout | cast | unsafeCast unchecked cast | counted |
| `kotlin-safety_bypasses-holdout-05` | holdout | escape | dynamic escape-hatch type | counted |
| `kotlin-safety_bypasses-holdout-06` | holdout | memory | cinterop reinterpret pointer cast | counted |
| `kotlin-safety_bypasses-holdout-07` | holdout | swallow | empty catch block | counted |
| `kotlin-safety_bypasses-holdout-08` | holdout | suppress | @Suppress annotation | counted |
| `kotlin-safety_bypasses-holdout-09` | holdout | safenav | safe call and elvis default | left alone |
| `kotlin-safety_bypasses-holdout-10` | holdout | safecast | safe cast as? | left alone |
| `kotlin-safety_bypasses-holdout-11` | holdout | catch | catch block logging error | left alone |
| `kotlin-safety_bypasses-holdout-12` | holdout | guard | null guard with negation | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-safety_bypasses-first-01` | first | suppression | error control @ operator | counted |
| `php-safety_bypasses-first-02` | first | swallow | empty catch block | counted |
| `php-safety_bypasses-first-03` | first | suppression | error_reporting(0) suppression | counted |
| `php-safety_bypasses-first-04` | first | swallow | no-op set_error_handler | counted |
| `php-safety_bypasses-first-05` | first | catch | catch block logging error | left alone |
| `php-safety_bypasses-first-06` | first | catch | catch block re-throwing error | left alone |
| `php-safety_bypasses-first-07` | first | assertion | ordinary assert call | left alone |
| `php-safety_bypasses-first-08` | first | navigation | nullsafe operator chain | left alone |
| `php-safety_bypasses-holdout-01` | holdout | suppress | error control operator @ | counted |
| `php-safety_bypasses-holdout-02` | holdout | swallow | empty catch block | counted |
| `php-safety_bypasses-holdout-03` | holdout | suppress | error_reporting(0) suppression | counted |
| `php-safety_bypasses-holdout-04` | holdout | swallow | no-op set_error_handler | counted |
| `php-safety_bypasses-holdout-05` | holdout | memory | FFI::cast pointer reinterpretation | counted |
| `php-safety_bypasses-holdout-06` | holdout | suppress | phpstan-ignore-next-line directive | counted |
| `php-safety_bypasses-holdout-07` | holdout | suppress | phpcs:ignore directive | counted |
| `php-safety_bypasses-holdout-08` | holdout | safenav | nullsafe and null-coalescing | left alone |
| `php-safety_bypasses-holdout-09` | holdout | catch | catch block logging error | left alone |
| `php-safety_bypasses-holdout-10` | holdout | conversion | runtime scalar cast | left alone |
| `php-safety_bypasses-holdout-11` | holdout | assert | assert precondition with not-equals | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-safety_bypasses-first-01` | first | cast | typing.cast unchecked cast | counted |
| `python-safety_bypasses-first-02` | first | escape | typing.Any escape-hatch type | counted |
| `python-safety_bypasses-first-03` | first | swallow | except pass swallowed exception | counted |
| `python-safety_bypasses-first-04` | first | swallow | contextlib.suppress swallowed exception | counted |
| `python-safety_bypasses-first-05` | first | suppression | type ignore suppression | counted |
| `python-safety_bypasses-first-06` | first | suppression | noqa lint suppression | counted |
| `python-safety_bypasses-first-07` | first | suppression | typing.no_type_check decorator | counted |
| `python-safety_bypasses-first-08` | first | reinterpretation | ctypes.cast raw pointer reinterpretation | counted |
| `python-safety_bypasses-first-09` | first | reinterpretation | memoryview.cast raw memory reinterpretation | counted |
| `python-safety_bypasses-first-10` | first | handling | except logging error | left alone |
| `python-safety_bypasses-first-11` | first | assert | comment-free ordinary assertion | left alone |
| `python-safety_bypasses-first-12` | first | checked | isinstance runtime type check | left alone |
| `python-safety_bypasses-first-13` | first | declaration | typed variable declaration without bypass | left alone |
| `python-safety_bypasses-holdout-01` | holdout | swallow | empty except pass | counted |
| `python-safety_bypasses-holdout-02` | holdout | swallow | contextlib.suppress | counted |
| `python-safety_bypasses-holdout-03` | holdout | cast | typing.cast unchecked cast | counted |
| `python-safety_bypasses-holdout-04` | holdout | escape | Any escape-hatch type | counted |
| `python-safety_bypasses-holdout-05` | holdout | suppress | type: ignore directive | counted |
| `python-safety_bypasses-holdout-06` | holdout | suppress | typing.no_type_check decorator | counted |
| `python-safety_bypasses-holdout-07` | holdout | memory | ctypes.cast pointer reinterpretation | counted |
| `python-safety_bypasses-holdout-08` | holdout | suppress | noqa lint suppression | counted |
| `python-safety_bypasses-holdout-09` | holdout | assert | assert non-null precondition | left alone |
| `python-safety_bypasses-holdout-10` | holdout | catch | except block logging error | left alone |
| `python-safety_bypasses-holdout-11` | holdout | guard | none guard with explicit raise | left alone |
| `python-safety_bypasses-holdout-12` | holdout | guard | isinstance checked type guard | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-safety_bypasses-first-01` | first | swallow | empty rescue block | counted |
| `ruby-safety_bypasses-first-02` | first | swallow | inline rescue nil | counted |
| `ruby-safety_bypasses-first-03` | first | unwrap | Sorbet T.must forced unwrap | counted |
| `ruby-safety_bypasses-first-04` | first | escape | Sorbet T.unsafe escape hatch | counted |
| `ruby-safety_bypasses-first-05` | first | rescue | rescue block logging error | left alone |
| `ruby-safety_bypasses-first-06` | first | rescue | rescue block re-raising error | left alone |
| `ruby-safety_bypasses-first-07` | first | navigation | safe navigation chain | left alone |
| `ruby-safety_bypasses-first-08` | first | check | checked is_a? type guard | left alone |
| `ruby-safety_bypasses-holdout-01` | holdout | swallow | empty rescue block | counted |
| `ruby-safety_bypasses-holdout-02` | holdout | swallow | inline rescue nil | counted |
| `ruby-safety_bypasses-holdout-03` | holdout | suppress | rubocop:disable directive | counted |
| `ruby-safety_bypasses-holdout-04` | holdout | escape | Sorbet T.unsafe escape hatch | counted |
| `ruby-safety_bypasses-holdout-05` | holdout | safenav | safe navigation operator | left alone |
| `ruby-safety_bypasses-holdout-06` | holdout | catch | rescue block logging error | left alone |
| `ruby-safety_bypasses-holdout-07` | holdout | catch | rescue returning default value | left alone |
| `ruby-safety_bypasses-holdout-08` | holdout | negation | double logical negation | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-safety_bypasses-first-01` | first | unwrap | Option or Result unwrap | counted |
| `rust-safety_bypasses-first-02` | first | unwrap | Option or Result expect | counted |
| `rust-safety_bypasses-first-03` | first | unwrap | unwrap_unchecked bypass | counted |
| `rust-safety_bypasses-first-04` | first | unsafe | unsafe block | counted |
| `rust-safety_bypasses-first-05` | first | reinterpretation | std::mem::transmute raw reinterpretation | counted |
| `rust-safety_bypasses-first-06` | first | unsafe | MaybeUninit::assume_init bypass | counted |
| `rust-safety_bypasses-first-07` | first | unsafe | slice::get_unchecked bounds bypass | counted |
| `rust-safety_bypasses-first-08` | first | suppression | allow attribute lint suppression | counted |
| `rust-safety_bypasses-first-09` | first | swallow | let underscore swallowed Result | counted |
| `rust-safety_bypasses-first-10` | first | safe | unwrap_or safe fallback | left alone |
| `rust-safety_bypasses-first-11` | first | handling | question mark error propagation | left alone |
| `rust-safety_bypasses-first-12` | first | handling | if let Err logging | left alone |
| `rust-safety_bypasses-first-13` | first | assert | comment-free ordinary assertion | left alone |
| `rust-safety_bypasses-holdout-01` | holdout | unwrap | Option or Result unwrap | counted |
| `rust-safety_bypasses-holdout-02` | holdout | unwrap | Result expect unwrap | counted |
| `rust-safety_bypasses-holdout-03` | holdout | unwrap | unchecked unwrap | counted |
| `rust-safety_bypasses-holdout-04` | holdout | unsafe | unsafe block | counted |
| `rust-safety_bypasses-holdout-05` | holdout | memory | mem::transmute reinterpretation | counted |
| `rust-safety_bypasses-holdout-06` | holdout | bounds | unchecked slice indexing | counted |
| `rust-safety_bypasses-holdout-07` | holdout | memory | unchecked UTF-8 conversion | counted |
| `rust-safety_bypasses-holdout-08` | holdout | cast | raw pointer reinterpret cast | missed |
| `rust-safety_bypasses-holdout-09` | holdout | swallow | discarded Result via let _ | counted |
| `rust-safety_bypasses-holdout-10` | holdout | suppression | allow lint attribute | counted |
| `rust-safety_bypasses-holdout-11` | holdout | unwrap | unwrap_or default value | left alone |
| `rust-safety_bypasses-holdout-12` | holdout | unwrap | explicit panic macro | left alone |
| `rust-safety_bypasses-holdout-13` | holdout | cast | numeric widening cast | left alone |
| `rust-safety_bypasses-holdout-14` | holdout | unwrap | if let optional binding | left alone |

### scala

| case | set | group | form | status |
|---|---|---|---|---|
| `scala-safety_bypasses-first-01` | first | unwrap | Option.get forced unwrap | counted |
| `scala-safety_bypasses-first-02` | first | unwrap | refutable val pattern destructuring | counted |
| `scala-safety_bypasses-first-03` | first | unwrap | explicit-nulls .nn assertion | counted |
| `scala-safety_bypasses-first-04` | first | cast | unchecked generic asInstanceOf cast | counted |
| `scala-safety_bypasses-first-05` | first | suppression | unchecked match exhaustiveness suppression | counted |
| `scala-safety_bypasses-first-06` | first | cast | unchecked erased type pattern | counted |
| `scala-safety_bypasses-first-07` | first | suppression | nowarn compiler warning suppression | counted |
| `scala-safety_bypasses-first-08` | first | suppression | SuppressWarnings linter suppression | counted |
| `scala-safety_bypasses-first-09` | first | swallow | empty catch case | counted |
| `scala-safety_bypasses-first-10` | first | access | reflection setAccessible bypass | counted |
| `scala-safety_bypasses-first-11` | first | guard | Option.getOrElse default value | left alone |
| `scala-safety_bypasses-first-12` | first | cast | guarded runtime-checked cast | false hit |
| `scala-safety_bypasses-first-13` | first | catch | catch case logging and returning | left alone |
| `scala-safety_bypasses-first-14` | first | precondition | require precondition check | left alone |
| `scala-safety_bypasses-holdout-01` | holdout | unwrap | Option.get forced unwrap | counted |
| `scala-safety_bypasses-holdout-02` | holdout | unwrap | Try.get forced unwrap | counted |
| `scala-safety_bypasses-holdout-03` | holdout | unwrap | Predef.nn non-null unwrap | counted |
| `scala-safety_bypasses-holdout-04` | holdout | cast | asInstanceOf unchecked generic cast | counted |
| `scala-safety_bypasses-holdout-05` | holdout | suppress | @unchecked exhaustiveness suppression | counted |
| `scala-safety_bypasses-holdout-06` | holdout | suppress | @nowarn compiler warning suppression | counted |
| `scala-safety_bypasses-holdout-07` | holdout | suppress | @SuppressWarnings WartRemover suppression | counted |
| `scala-safety_bypasses-holdout-08` | holdout | unsafe | unsafeNulls language feature import | counted |
| `scala-safety_bypasses-holdout-09` | holdout | swallow | empty catch block | counted |
| `scala-safety_bypasses-holdout-10` | holdout | swallow | Exception.ignoring swallowed error | counted |
| `scala-safety_bypasses-holdout-11` | holdout | unwrap | Map.get with getOrElse default | left alone |
| `scala-safety_bypasses-holdout-12` | holdout | swallow | catch returning fallback value | left alone |
| `scala-safety_bypasses-holdout-13` | holdout | cast | pattern match type check with fallback | left alone |
| `scala-safety_bypasses-holdout-14` | holdout | guard | logical negation with explicit throw | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-safety_bypasses-first-01` | first | unwrap | forced optional unwrap ! | counted |
| `swift-safety_bypasses-first-02` | first | cast | forced downcast as! | counted |
| `swift-safety_bypasses-first-03` | first | unwrap | forced try! expression | counted |
| `swift-safety_bypasses-first-04` | first | unwrap | unsafelyUnwrapped property | counted |
| `swift-safety_bypasses-first-05` | first | cast | unsafeDowncast call | counted |
| `swift-safety_bypasses-first-06` | first | reinterpretation | unsafeBitCast call | counted |
| `swift-safety_bypasses-first-07` | first | reinterpretation | assumingMemoryBound call | counted |
| `swift-safety_bypasses-first-08` | first | escape | Unmanaged passUnretained escape | counted |
| `swift-safety_bypasses-first-09` | first | swallow | empty catch block | counted |
| `swift-safety_bypasses-first-10` | first | escape | nonisolated(unsafe) declaration | counted |
| `swift-safety_bypasses-first-11` | first | cast | safe conditional cast as? | left alone |
| `swift-safety_bypasses-first-12` | first | catch | catch block logging error | left alone |
| `swift-safety_bypasses-first-13` | first | navigation | optional chaining with fallback | left alone |
| `swift-safety_bypasses-first-14` | first | assertion | ordinary assert call | left alone |
| `swift-safety_bypasses-holdout-01` | holdout | unwrap | forced optional unwrap | counted |
| `swift-safety_bypasses-holdout-02` | holdout | unwrap | forced try expression | counted |
| `swift-safety_bypasses-holdout-03` | holdout | cast | forced downcast as! | counted |
| `swift-safety_bypasses-holdout-04` | holdout | cast | unsafeDowncast unchecked cast | counted |
| `swift-safety_bypasses-holdout-05` | holdout | reinterpretation | unsafeBitCast reinterpretation | counted |
| `swift-safety_bypasses-holdout-06` | holdout | reinterpretation | raw pointer assumingMemoryBound | counted |
| `swift-safety_bypasses-holdout-07` | holdout | memory | withUnsafeBytes raw memory view | counted |
| `swift-safety_bypasses-holdout-08` | holdout | memory | unowned(unsafe) reference | counted |
| `swift-safety_bypasses-holdout-09` | holdout | concurrency | nonisolated(unsafe) declaration | counted |
| `swift-safety_bypasses-holdout-10` | holdout | error | empty catch block | counted |
| `swift-safety_bypasses-holdout-11` | holdout | negation | logical negation and not-equals | left alone |
| `swift-safety_bypasses-holdout-12` | holdout | cast | safe downcast with guard | left alone |
| `swift-safety_bypasses-holdout-13` | holdout | error | catch block logging error | left alone |
| `swift-safety_bypasses-holdout-14` | holdout | assertion | precondition runtime check | left alone |


859 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/safety_bypasses.json`.
