<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `bitwise_ops`

Child issue #12200 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A bitwise operator applied between value operands -- shift, and, or, xor, or the unary complement -- in operator position

Owner rulings:

- 2026-12-28 (#12170, PR #12413): a compound bitwise or shift assignment (`&=`, `|=`, `^=`, `<<=`, `>>=`, `>>>=`) is a site, and a state_mutation site too.
- 2026-12-28 (#12170, PR #12413): a bit-manipulation library call (popcount, rotate, leading zeros) is no site: the contract is operator position only, and the call is not scientific either.
- 2026-12-28 (#12170, PR #12413): Rust `!x` is a complement site only where an operand is visibly an integer (a literal, a cast or a typed constant); on a bool it is logical not.
- 2026-12-28 (#12170, PR #12413): a site needs integer or flag operands: set, dict or array union and intersection (Python `s1 | s2`, Ruby `a & b` on arrays), stream `<<` / `>>`, Ruby `list << x`, type unions and closure pipes are not sites. Where text cannot tell an integer operation from an overload, the counted overload is a known false hit, not a rule target; C++ `a | b` and `a & b` between names count.

Group taxonomy: fixed 2026-12-28 by Claude (claude-sonnet) for #12200, headed session.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 110/117 (94%) | - | 12413 |
| 2026-12-29 | hidden | gemini-4-neon-high | 319/329 (96%) | 279/329 (84%) | 12484 |
| 2026-12-30 | first | gemini-4-neon-high | 11/19 (57%) | - | 12566 |
| 2026-12-30 | first | gemini-4-neon-high | 77/93 (82%) | - | 12604 |
| 2027-01-01 | first | claude-haiku-5-5 | 19/19 (100%) | - | 12817 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 4/4 | 0/4 | 8 | 8 | 8 | 8 | 0 |
| acs | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 0 |
| ada | 3 | V4~ | 4/4 | 0/3 | 8 | 7 | 8 | 7 | 0 |
| agc_assembly | 3 | V3 | - | - | 12 | 0 | 8 | 4 | 0 |
| apex | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| assembly | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 0 |
| c | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| cobol | 2 | V3 | - | - | 22 | 8 | 4 | 26 | 0 |
| cpp | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| crystal | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| csharp | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| dart | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| db2_sql | 2 | V3 | - | - | 17 | 4 | 5 | 16 | 0 |
| elixir | 3 | V4~ | 6/6 | 1/3 | 10 | 9 | 12 | 7 | 1 |
| embedded_python | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 1 |
| erlang | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| fortran | 3 | V3 | - | - | 18 | 4 | 10 | 12 | 0 |
| fsharp | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| go | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| groovy | 3 | V4~ | 9/10 | 1/4 | 14 | 14 | 20 | 8 | 2 |
| haskell | 3 | V4~ | 2/2 | 0/4 | 9 | 6 | 7 | 8 | 0 |
| hlasm | 2 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| java | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| javascript | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| julia | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| kotlin | 1 | V4 | 6/6 | 0/4 | 11 | 10 | 13 | 8 | 0 |
| livecode | 3 | V4~ | 4/4 | 0/3 | 8 | 7 | 8 | 7 | 0 |
| lua | 3 | V4~ | 6/6 | 0/3 | 10 | 9 | 12 | 7 | 0 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V3 | - | - | 17 | 4 | 9 | 12 | 0 |
| nim | 3 | V4~ | 5/5 | 0/4 | 10 | 9 | 11 | 8 | 0 |
| objective-c | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| ocaml | 3 | V4~ | 6/6 | 0/4 | 11 | 10 | 13 | 8 | 0 |
| perl | 3 | V4~ | 10/10 | 1/4 | 14 | 14 | 20 | 8 | 1 |
| php | 1 | V4 | 10/10 | 1/4 | 14 | 14 | 20 | 8 | 0 |
| pli | 2 | V4~ | 4/6 | 1/4 | 10 | 10 | 12 | 8 | 5 |
| postgresql | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| powershell | 3 | V4~ | 5/5 | 0/4 | 10 | 9 | 11 | 8 | 0 |
| python | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| r | 3 | V3 | - | - | 15 | 4 | 7 | 12 | 1 |
| rexx | 2 | V3 | - | - | 18 | 4 | 10 | 12 | 0 |
| ruby | 1 | V4 | 10/10 | 1/4 | 14 | 14 | 20 | 8 | 1 |
| rust | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| scala | 3 | V4~ | 10/10 | 2/4 | 14 | 14 | 20 | 8 | 2 |
| scheme | 3 | V4~ | 8/8 | 0/2 | 14 | 10 | 18 | 6 | 0 |
| shell | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| solidity | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| sqlite | 3 | V4~ | 5/5 | 0/3 | 9 | 8 | 10 | 7 | 0 |
| swift | 1 | V4 | 6/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| tcl | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 0 |
| typescript | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| yacc | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 0 |
| zig | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| zscript | 3 | V3 | - | - | 14 | 0 | 10 | 4 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cobol | cpp | csharp | db2_sql | go | java | javascript | kotlin | php | python | rexx | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| addrof | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . | . |
| and | 1 | 2 | 1 | 1 | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 2 | 1 | 1 | 1 |
| andassign | 1 | . | 1 | . | . | . | . | . | . | 1 | . | . | 1 | . | 1 |
| bitclear | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . |
| block | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . |
| clear | . | 1 | . | . | 1 | . | . | . | . | . | . | 1 | . | . | . |
| complement | . | . | . | 1 | . | 1 | 1 | 1 | . | . | 1 | . | . | 1 | . |
| concat | . | . | . | . | 1 | . | . | . | . | . | . | 1 | . | . | . |
| condition | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . |
| conversion | . | 1 | . | . | 1 | . | . | . | . | . | . | 1 | . | . | . |
| declaration | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . | . |
| iand | . | . | . | 1 | . | 1 | 1 | 1 | . | . | 1 | . | . | 1 | . |
| ibitclear | . | . | . | . | . | 1 | . | . | . | . | . | . | . | . | . |
| ilshift | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . |
| ior | . | . | . | 1 | . | 1 | 1 | 1 | . | . | 1 | . | . | 1 | . |
| irshift | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . |
| ixor | . | . | . | 1 | . | . | 1 | 1 | . | . | 1 | . | . | 1 | . |
| logical | 2 | 1 | 1 | 2 | 1 | 2 | 1 | 2 | 3 | 2 | 1 | 2 | 2 | 1 | 2 |
| lshift | 1 | . | 1 | 1 | . | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 |
| name | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . |
| negation | . | . | . | 1 | . | 1 | 1 | 1 | . | . | 1 | . | . | 1 | . |
| not | 1 | 1 | 1 | . | 2 | . | . | . | 1 | 1 | . | . | 1 | . | 1 |
| or | 1 | 2 | 1 | 1 | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 2 | 1 | 1 | 1 |
| orassign | 1 | . | 1 | . | . | . | . | . | . | 1 | . | . | 1 | . | 1 |
| pattern | . | . | . | . | . | . | . | . | . | . | . | . | . | 1 | . |
| rshift | 1 | . | 1 | 1 | . | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 |
| set | . | 1 | . | . | . | . | . | . | . | . | . | 1 | . | . | . |
| shift | . | 1 | . | . | . | . | . | . | . | . | . | . | . | . | . |
| shiftassign | 1 | . | 1 | . | . | . | . | . | . | 1 | . | . | 1 | . | 1 |
| stream | . | . | 2 | . | . | . | . | . | . | . | . | . | . | . | . |
| string | 1 | . | 1 | 1 | . | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 |
| test | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . |
| toggle | . | . | . | . | . | . | . | . | . | . | . | 1 | . | . | . |
| type | . | . | . | . | . | . | . | . | . | 1 | . | . | . | . | 1 |
| union | . | . | . | . | . | . | 1 | . | . | . | 1 | . | . | . | . |
| urshift | . | . | . | 1 | . | . | 1 | 1 | 1 | . | . | . | . | . | . |
| xor | 1 | 2 | 1 | 1 | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 2 | 1 | 1 | 1 |
| xorassign | 1 | . | 1 | . | . | . | . | . | . | 1 | . | . | 1 | . | 1 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-bitwise_ops-first-01` | first | and | bitwise AND | counted |
| `c-bitwise_ops-first-02` | first | or | bitwise OR | counted |
| `c-bitwise_ops-first-03` | first | xor | bitwise XOR | counted |
| `c-bitwise_ops-first-04` | first | not | bitwise unary complement | counted |
| `c-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `c-bitwise_ops-first-06` | first | rshift | bitwise right shift | counted |
| `c-bitwise_ops-first-07` | first | andassign | compound bitwise AND assignment | counted |
| `c-bitwise_ops-first-08` | first | orassign | compound bitwise OR assignment | counted |
| `c-bitwise_ops-first-09` | first | xorassign | compound bitwise XOR assignment | counted |
| `c-bitwise_ops-first-10` | first | shiftassign | compound left shift assignment | counted |
| `c-bitwise_ops-first-11` | first | logical | logical AND in condition | left alone |
| `c-bitwise_ops-first-12` | first | logical | boolean negation | left alone |
| `c-bitwise_ops-first-13` | first | addrof | unary address-of operator | left alone |
| `c-bitwise_ops-first-14` | first | string | bitwise symbols inside string literal | left alone |

### cobol

| case | set | group | form | status |
|---|---|---|---|---|
| `cobol-bitwise_ops-first-01` | first | and | B-AND bitwise operator | counted |
| `cobol-bitwise_ops-first-02` | first | or | B-OR bitwise operator | counted |
| `cobol-bitwise_ops-first-03` | first | xor | B-XOR bitwise operator | counted |
| `cobol-bitwise_ops-first-04` | first | not | B-NOT bitwise complement | counted |
| `cobol-bitwise_ops-first-05` | first | and | CBL_AND bitwise routine | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `cobol-bitwise_ops-first-06` | first | or | CBL_OR bitwise routine | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `cobol-bitwise_ops-first-07` | first | xor | CBL_XOR bitwise routine | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `cobol-bitwise_ops-first-08` | first | set | CEESISET LE bit set | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `cobol-bitwise_ops-first-09` | first | clear | CEESICLR LE bit clear | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `cobol-bitwise_ops-first-10` | first | shift | CEESISHF LE bit shift | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `cobol-bitwise_ops-first-11` | first | logical | logical condition operators | left alone |
| `cobol-bitwise_ops-first-12` | first | conversion | BIT-OF string conversion | left alone |
| `cobol-bitwise_ops-first-13` | first | condition | condition name test and set | left alone |
| `cobol-bitwise_ops-first-14` | first | name | arithmetic with BIT names | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-bitwise_ops-first-01` | first | and | bitwise AND | counted |
| `cpp-bitwise_ops-first-02` | first | or | bitwise OR | counted |
| `cpp-bitwise_ops-first-03` | first | xor | bitwise XOR | counted |
| `cpp-bitwise_ops-first-04` | first | not | bitwise unary complement | counted |
| `cpp-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `cpp-bitwise_ops-first-06` | first | rshift | bitwise right shift | counted |
| `cpp-bitwise_ops-first-07` | first | andassign | compound bitwise AND assignment | counted |
| `cpp-bitwise_ops-first-08` | first | orassign | compound bitwise OR assignment | counted |
| `cpp-bitwise_ops-first-09` | first | xorassign | compound bitwise XOR assignment | counted |
| `cpp-bitwise_ops-first-10` | first | shiftassign | compound right shift assignment | counted |
| `cpp-bitwise_ops-first-11` | first | stream | ostream insertion operator | left alone |
| `cpp-bitwise_ops-first-12` | first | stream | istream extraction operator | left alone |
| `cpp-bitwise_ops-first-13` | first | logical | logical AND in condition | left alone |
| `cpp-bitwise_ops-first-14` | first | string | bitwise symbols inside string literal | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-bitwise_ops-first-01` | first | and | bitwise AND mask | counted |
| `csharp-bitwise_ops-first-02` | first | or | bitwise OR flag combination | counted |
| `csharp-bitwise_ops-first-03` | first | xor | bitwise XOR checksum | counted |
| `csharp-bitwise_ops-first-04` | first | complement | unary bitwise complement | counted |
| `csharp-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `csharp-bitwise_ops-first-06` | first | rshift | signed right shift | counted |
| `csharp-bitwise_ops-first-07` | first | urshift | unsigned right shift | counted |
| `csharp-bitwise_ops-first-08` | first | iand | bitwise AND compound assignment | counted |
| `csharp-bitwise_ops-first-09` | first | ior | bitwise OR compound assignment | counted |
| `csharp-bitwise_ops-first-10` | first | ixor | bitwise XOR compound assignment | counted |
| `csharp-bitwise_ops-first-11` | first | logical | logical AND condition | left alone |
| `csharp-bitwise_ops-first-12` | first | logical | logical OR condition | left alone |
| `csharp-bitwise_ops-first-13` | first | negation | boolean NOT negation | left alone |
| `csharp-bitwise_ops-first-14` | first | string | bitwise operator inside string literal | left alone |

### db2_sql

| case | set | group | form | status |
|---|---|---|---|---|
| `db2_sql-bitwise_ops-first-01` | first | and | BITAND scalar function | counted |
| `db2_sql-bitwise_ops-first-02` | first | or | BITOR scalar function | counted |
| `db2_sql-bitwise_ops-first-03` | first | xor | BITXOR scalar function | counted |
| `db2_sql-bitwise_ops-first-04` | first | not | BITNOT scalar function | counted |
| `db2_sql-bitwise_ops-first-05` | first | clear | BITANDNOT mask clear function | counted |
| `db2_sql-bitwise_ops-first-06` | first | and | UTL_RAW.BIT_AND function | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `db2_sql-bitwise_ops-first-07` | first | or | UTL_RAW.BIT_OR function | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `db2_sql-bitwise_ops-first-08` | first | xor | UTL_RAW.BIT_XOR function | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `db2_sql-bitwise_ops-first-09` | first | not | UTL_RAW.BIT_COMPLEMENT function | left alone (ruled: 2026-12-28 (#12170): a bit-manipulation library call is no site, operator position only) |
| `db2_sql-bitwise_ops-first-10` | first | concat | string concatenation operator | left alone |
| `db2_sql-bitwise_ops-first-11` | first | logical | logical WHERE predicates | left alone |
| `db2_sql-bitwise_ops-first-12` | first | declaration | FOR BIT DATA declaration | left alone |
| `db2_sql-bitwise_ops-first-13` | first | conversion | HEX representation conversion | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-bitwise_ops-first-01` | first | and | bitwise AND mask | counted |
| `go-bitwise_ops-first-02` | first | or | bitwise OR flag combination | counted |
| `go-bitwise_ops-first-03` | first | xor | bitwise XOR operation | counted |
| `go-bitwise_ops-first-04` | first | complement | unary bitwise complement | counted |
| `go-bitwise_ops-first-05` | first | bitclear | bit clear AND-NOT operator | counted |
| `go-bitwise_ops-first-06` | first | lshift | bitwise left shift | counted |
| `go-bitwise_ops-first-07` | first | rshift | bitwise right shift | counted |
| `go-bitwise_ops-first-08` | first | iand | bitwise AND compound assignment | counted |
| `go-bitwise_ops-first-09` | first | ior | bitwise OR compound assignment | counted |
| `go-bitwise_ops-first-10` | first | ibitclear | bit clear compound assignment | counted |
| `go-bitwise_ops-first-11` | first | logical | logical AND condition | left alone |
| `go-bitwise_ops-first-12` | first | logical | logical OR condition | left alone |
| `go-bitwise_ops-first-13` | first | negation | boolean NOT negation | left alone |
| `go-bitwise_ops-first-14` | first | string | shell pipe inside string literal | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-bitwise_ops-first-01` | first | and | bitwise AND mask | counted |
| `java-bitwise_ops-first-02` | first | or | bitwise OR flag combination | counted |
| `java-bitwise_ops-first-03` | first | xor | bitwise XOR checksum | counted |
| `java-bitwise_ops-first-04` | first | complement | unary bitwise complement | counted |
| `java-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `java-bitwise_ops-first-06` | first | rshift | signed right shift | counted |
| `java-bitwise_ops-first-07` | first | urshift | unsigned right shift | counted |
| `java-bitwise_ops-first-08` | first | iand | bitwise AND compound assignment | counted |
| `java-bitwise_ops-first-09` | first | ior | bitwise OR compound assignment | counted |
| `java-bitwise_ops-first-10` | first | ixor | bitwise XOR compound assignment | counted |
| `java-bitwise_ops-first-11` | first | logical | logical AND condition | left alone |
| `java-bitwise_ops-first-12` | first | negation | boolean NOT negation | left alone |
| `java-bitwise_ops-first-13` | first | union | multi-catch exception type pipe | left alone |
| `java-bitwise_ops-first-14` | first | string | bitwise operator inside string literal | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-bitwise_ops-first-01` | first | and | bitwise AND mask | counted |
| `javascript-bitwise_ops-first-02` | first | or | bitwise OR flag combination | counted |
| `javascript-bitwise_ops-first-03` | first | xor | bitwise XOR toggle | counted |
| `javascript-bitwise_ops-first-04` | first | complement | unary bitwise complement | counted |
| `javascript-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `javascript-bitwise_ops-first-06` | first | rshift | arithmetic right shift | counted |
| `javascript-bitwise_ops-first-07` | first | urshift | unsigned right shift | counted |
| `javascript-bitwise_ops-first-08` | first | iand | bitwise AND compound assignment | counted |
| `javascript-bitwise_ops-first-09` | first | ior | bitwise OR compound assignment | counted |
| `javascript-bitwise_ops-first-10` | first | ixor | bitwise XOR compound assignment | counted |
| `javascript-bitwise_ops-first-11` | first | logical | logical AND condition | left alone |
| `javascript-bitwise_ops-first-12` | first | logical | logical OR fallback | left alone |
| `javascript-bitwise_ops-first-13` | first | negation | boolean NOT negation | left alone |
| `javascript-bitwise_ops-first-14` | first | string | shell pipe inside string literal | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-bitwise_ops-first-01` | first | and | infix bitwise and | counted |
| `kotlin-bitwise_ops-first-02` | first | or | infix bitwise or | counted |
| `kotlin-bitwise_ops-first-03` | first | xor | infix bitwise xor | counted |
| `kotlin-bitwise_ops-first-04` | first | not | inv bitwise unary complement | counted |
| `kotlin-bitwise_ops-first-05` | first | lshift | infix shl left shift | counted |
| `kotlin-bitwise_ops-first-06` | first | rshift | infix shr signed right shift | counted |
| `kotlin-bitwise_ops-first-07` | first | urshift | infix ushr unsigned right shift | counted |
| `kotlin-bitwise_ops-first-08` | first | logical | logical AND in condition | left alone |
| `kotlin-bitwise_ops-first-09` | first | logical | logical OR expression | left alone |
| `kotlin-bitwise_ops-first-10` | first | logical | boolean negation | left alone |
| `kotlin-bitwise_ops-first-11` | first | string | bitwise names inside string literal | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-bitwise_ops-first-01` | first | and | bitwise AND | counted |
| `php-bitwise_ops-first-02` | first | or | bitwise OR | counted |
| `php-bitwise_ops-first-03` | first | xor | bitwise XOR | counted |
| `php-bitwise_ops-first-04` | first | not | bitwise unary complement | counted |
| `php-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `php-bitwise_ops-first-06` | first | rshift | bitwise right shift | counted |
| `php-bitwise_ops-first-07` | first | andassign | compound bitwise AND assignment | counted |
| `php-bitwise_ops-first-08` | first | orassign | compound bitwise OR assignment | counted |
| `php-bitwise_ops-first-09` | first | xorassign | compound bitwise XOR assignment | counted |
| `php-bitwise_ops-first-10` | first | shiftassign | compound left shift assignment | counted |
| `php-bitwise_ops-first-11` | first | logical | logical AND in condition | left alone |
| `php-bitwise_ops-first-12` | first | logical | logical OR expression | left alone |
| `php-bitwise_ops-first-13` | first | type | union type annotation pipe | left alone |
| `php-bitwise_ops-first-14` | first | string | bitwise symbols inside string literal | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-bitwise_ops-first-01` | first | and | bitwise AND mask | counted |
| `python-bitwise_ops-first-02` | first | or | bitwise OR flag combination | counted |
| `python-bitwise_ops-first-03` | first | xor | bitwise XOR checksum | counted |
| `python-bitwise_ops-first-04` | first | complement | unary bitwise complement | counted |
| `python-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `python-bitwise_ops-first-06` | first | rshift | bitwise right shift | counted |
| `python-bitwise_ops-first-07` | first | iand | bitwise AND compound assignment | counted |
| `python-bitwise_ops-first-08` | first | ior | bitwise OR compound assignment | counted |
| `python-bitwise_ops-first-09` | first | ixor | bitwise XOR compound assignment | counted |
| `python-bitwise_ops-first-10` | first | irshift | bitwise right shift assignment | counted |
| `python-bitwise_ops-first-11` | first | logical | logical boolean and | left alone |
| `python-bitwise_ops-first-12` | first | negation | boolean not negation | left alone |
| `python-bitwise_ops-first-13` | first | union | type union pipe annotation | left alone |
| `python-bitwise_ops-first-14` | first | string | bitwise operator inside string literal | left alone |

### rexx

| case | set | group | form | status |
|---|---|---|---|---|
| `rexx-bitwise_ops-first-01` | first | and | BITAND built-in function | counted |
| `rexx-bitwise_ops-first-02` | first | or | BITOR built-in function | counted |
| `rexx-bitwise_ops-first-03` | first | xor | BITXOR built-in function | counted |
| `rexx-bitwise_ops-first-04` | first | and | ooRexx String bitAnd method | counted |
| `rexx-bitwise_ops-first-05` | first | or | ooRexx String bitOr method | counted |
| `rexx-bitwise_ops-first-06` | first | xor | ooRexx String bitXor method | counted |
| `rexx-bitwise_ops-first-07` | first | set | BITSET single-bit set | counted |
| `rexx-bitwise_ops-first-08` | first | clear | BITCLR single-bit clear | counted |
| `rexx-bitwise_ops-first-09` | first | test | BITTST single-bit test | counted |
| `rexx-bitwise_ops-first-10` | first | toggle | BITCHG single-bit toggle | counted |
| `rexx-bitwise_ops-first-11` | first | logical | logical AND and OR operators | left alone |
| `rexx-bitwise_ops-first-12` | first | logical | logical XOR operator | left alone |
| `rexx-bitwise_ops-first-13` | first | concat | string concatenation operator | left alone |
| `rexx-bitwise_ops-first-14` | first | conversion | hex and bit string conversion | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-bitwise_ops-first-01` | first | and | bitwise AND | counted |
| `ruby-bitwise_ops-first-02` | first | or | bitwise OR | counted |
| `ruby-bitwise_ops-first-03` | first | xor | bitwise XOR | counted |
| `ruby-bitwise_ops-first-04` | first | not | bitwise unary complement | counted |
| `ruby-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `ruby-bitwise_ops-first-06` | first | rshift | bitwise right shift | counted |
| `ruby-bitwise_ops-first-07` | first | andassign | compound bitwise AND assignment | counted |
| `ruby-bitwise_ops-first-08` | first | orassign | compound bitwise OR assignment | counted |
| `ruby-bitwise_ops-first-09` | first | xorassign | compound bitwise XOR assignment | counted |
| `ruby-bitwise_ops-first-10` | first | shiftassign | compound left shift assignment | counted |
| `ruby-bitwise_ops-first-11` | first | logical | logical AND expression | left alone |
| `ruby-bitwise_ops-first-12` | first | logical | boolean negation | left alone |
| `ruby-bitwise_ops-first-13` | first | block | block parameter delimiters | left alone |
| `ruby-bitwise_ops-first-14` | first | string | bitwise symbols inside string literal | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-bitwise_ops-first-01` | first | and | bitwise AND mask | counted |
| `rust-bitwise_ops-first-02` | first | or | bitwise OR flag combination | counted |
| `rust-bitwise_ops-first-03` | first | xor | bitwise XOR parity | counted |
| `rust-bitwise_ops-first-04` | first | complement | unary integer bitwise complement | counted |
| `rust-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `rust-bitwise_ops-first-06` | first | rshift | bitwise right shift | counted |
| `rust-bitwise_ops-first-07` | first | iand | bitwise AND compound assignment | counted |
| `rust-bitwise_ops-first-08` | first | ior | bitwise OR compound assignment | counted |
| `rust-bitwise_ops-first-09` | first | ixor | bitwise XOR compound assignment | counted |
| `rust-bitwise_ops-first-10` | first | ilshift | bitwise left shift assignment | counted |
| `rust-bitwise_ops-first-11` | first | logical | logical AND condition | left alone |
| `rust-bitwise_ops-first-12` | first | negation | boolean NOT negation | left alone |
| `rust-bitwise_ops-first-13` | first | pattern | match OR pattern pipe | left alone |
| `rust-bitwise_ops-first-14` | first | string | bitwise operator inside string literal | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-bitwise_ops-first-01` | first | and | bitwise AND | counted |
| `swift-bitwise_ops-first-02` | first | or | bitwise OR | counted |
| `swift-bitwise_ops-first-03` | first | xor | bitwise XOR | counted |
| `swift-bitwise_ops-first-04` | first | not | bitwise unary complement | counted |
| `swift-bitwise_ops-first-05` | first | lshift | bitwise left shift | counted |
| `swift-bitwise_ops-first-06` | first | rshift | bitwise right shift | counted |
| `swift-bitwise_ops-first-07` | first | andassign | compound bitwise AND assignment | counted |
| `swift-bitwise_ops-first-08` | first | orassign | compound bitwise OR assignment | counted |
| `swift-bitwise_ops-first-09` | first | xorassign | compound bitwise XOR assignment | counted |
| `swift-bitwise_ops-first-10` | first | shiftassign | compound left shift assignment | counted |
| `swift-bitwise_ops-first-11` | first | logical | logical AND in condition | left alone |
| `swift-bitwise_ops-first-12` | first | logical | boolean negation | left alone |
| `swift-bitwise_ops-first-13` | first | type | protocol composition ampersand | left alone |
| `swift-bitwise_ops-first-14` | first | string | bitwise symbols inside string literal | left alone |


1,001 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/bitwise_ops.json`.
