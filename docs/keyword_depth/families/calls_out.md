<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `calls_out`

Child issue #12187 (epic #12170). Contract status `declared`; doc `docs/calls_out_rule_contract.md`.

> One entry is one distinct callable unit, by name, that the function's own body invokes -- a call, a constructor or conversion, a macro, or a verb-form invocation (CALL, PERFORM, EXEC PGM=, a command word) -- other than the function itself

Owner rulings:

- 2026-12-28 (#12170, PR #12413): a named infix call (Kotlin `key to value`, `0 until n`, `n downTo 0`) is a call of that name; Kotlin's bitwise operator functions written infix (`shl`, `shr`, `ushr`, `and`, `or`, `xor`) are operators, bitwise_ops' alone.
- 2026-12-28 (#12170, PR #12413): the C++ named casts (`static_cast`, `dynamic_cast`, `reinterpret_cast`, `const_cast`) are keywords (C2), not calls, and their target type is no callee.
- 2026-12-28 (#12170, PR #12413): a composite or struct literal (Go `T{..}`, Rust `Foo { .. }`) runs no callable and is not a call; a Rust tuple-struct `Point(1, 2)` stays one (C3).
- 2026-12-28 (#12170, PR #12413): constructor chaining is a call wherever it reaches a real constructor: Java `this(..)` / `super(..)`, C# `: this(..)` / `: base(..)`, Kotlin `: this(..)` / `: super(..)`, JavaScript and TypeScript `super(..)`, Swift `super.init`, PHP `parent::__construct`; the entry name follows #3772. This overturns #3361 (a constructor's `super(x)` is not a call).
- 2026-12-28 (#12170, PR #12413): Ruby `super` calls the parent's method of the same name, as Python `super().m()` does (#8161), and is a call.
- 2026-12-29 (#12170): COBOL INVOKE is a call of the method it names; an intrinsic FUNCTION is not recorded. CICS LINK / XCTL reach the graph through the invocation resolver (XCTL as a transfer, C4), not through this list.

Group taxonomy: fixed 2026-12-28 by Claude (claude-sonnet) for #12187, headed session.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 97/99 (97%) | - | 12413 |
| 2026-12-29 | hidden | claude-opus | 9/16 (56%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 335/410 (81%) | 324/410 (79%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 6/9 | 0/4 | 13 | 13 | 18 | 8 | 4 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 7/7 | 0/4 | 10 | 11 | 13 | 8 | 1 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| batch | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 1 |
| clist | 2 | V4~ | 0/5 | 0/4 | 11 | 9 | 12 | 8 | 12 |
| cobol | 2 | V4~ | 4/8 | 0/4 | 27 | 25 | 36 | 16 | 19 |
| cpp | 1 | V4 | 10/10 | 1/4 | 14 | 14 | 19 | 9 | 0 |
| crystal | 3 | V4~ | 7/7 | 1/4 | 14 | 11 | 17 | 8 | 3 |
| csharp | 1 | V4 | 9/9 | 0/4 | 12 | 13 | 17 | 8 | 0 |
| dart | 3 | V4~ | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| db2_sql | 2 | V4~ | 4/8 | 0/4 | 12 | 12 | 16 | 8 | 8 |
| easytrieve | 2 | V4~ | 0/3 | 0/4 | 7 | 7 | 6 | 8 | 6 |
| elixir | 3 | V4~ | 8/10 | 1/4 | 13 | 14 | 19 | 8 | 5 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 7/8 | 0/4 | 11 | 12 | 15 | 8 | 2 |
| fortran | 3 | V4~ | 1/8 | 0/4 | 12 | 12 | 16 | 8 | 13 |
| fsharp | 3 | V4~ | 8/10 | 0/4 | 13 | 14 | 19 | 8 | 3 |
| glsl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4 | 9/10 | 0/4 | 13 | 14 | 19 | 8 | 1 |
| groovy | 3 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 4 |
| haskell | 3 | V4~ | 7/8 | 0/3 | 12 | 11 | 16 | 7 | 3 |
| hlasm | 2 | V4~ | 7/8 | 0/3 | 11 | 11 | 15 | 7 | 2 |
| hlo | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V4 | 9/10 | 0/4 | 11 | 14 | 17 | 8 | 1 |
| javascript | 1 | V4 | 9/10 | 0/4 | 13 | 14 | 19 | 8 | 0 |
| jcl | 2 | V4~ | 3/3 | 0/4 | 18 | 18 | 20 | 16 | 5 |
| julia | 3 | V4~ | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| kotlin | 1 | V4 | 8/10 | 0/4 | 13 | 14 | 19 | 8 | 1 |
| livecode | 3 | V4~ | 7/7 | 2/4 | 10 | 11 | 13 | 8 | 5 |
| lua | 3 | V4~ | 7/7 | 0/4 | 12 | 11 | 15 | 8 | 0 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 0/7 | 0/3 | 11 | 10 | 14 | 7 | 14 |
| matlab | 3 | V4~ | 7/9 | 0/4 | 13 | 13 | 18 | 8 | 4 |
| mlir | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V4~ | 8/10 | 0/3 | 13 | 13 | 19 | 7 | 3 |
| objective-c | 3 | V4~ | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| ocaml | 3 | V4~ | 6/9 | 0/4 | 12 | 13 | 17 | 8 | 5 |
| perl | 3 | V4~ | 8/8 | 0/3 | 14 | 11 | 18 | 7 | 1 |
| php | 1 | V4 | 9/9 | 0/4 | 12 | 13 | 17 | 8 | 0 |
| pli | 2 | V4~ | 3/8 | 0/4 | 12 | 12 | 16 | 8 | 10 |
| postgresql | 3 | V4~ | 5/9 | 0/4 | 11 | 13 | 16 | 8 | 7 |
| powershell | 3 | V4~ | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| python | 1 | V4 | 9/9 | 0/4 | 12 | 13 | 17 | 8 | 0 |
| r | 3 | V4~ | 4/6 | 0/4 | 12 | 10 | 14 | 8 | 4 |
| rexx | 2 | V4~ | 4/8 | 0/4 | 13 | 12 | 17 | 8 | 9 |
| ruby | 1 | V4 | 9/10 | 0/4 | 12 | 14 | 18 | 8 | 1 |
| rust | 1 | V4 | 10/10 | 0/4 | 12 | 14 | 18 | 8 | 0 |
| scala | 3 | V4~ | 8/9 | 0/4 | 13 | 13 | 18 | 8 | 2 |
| scheme | 3 | V4~ | 6/6 | 0/3 | 11 | 9 | 13 | 7 | 0 |
| shell | 3 | V4~ | 6/8 | 0/4 | 12 | 12 | 16 | 8 | 3 |
| solidity | 3 | V4~ | 7/8 | 0/4 | 12 | 12 | 16 | 8 | 2 |
| swift | 1 | V4 | 9/10 | 0/4 | 13 | 14 | 19 | 8 | 0 |
| tcl | 3 | V4~ | 8/8 | 0/4 | 10 | 12 | 14 | 8 | 1 |
| typescript | 3 | V4~ | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V4~ | 6/6 | 0/4 | 10 | 10 | 12 | 8 | 1 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| annotation | . | . | 1 | 1 | 1 | . | . | . | . | . | 1 | . |
| async | . | . | 1 | . | . | 1 | . | . | 1 | . | 1 | . |
| call | 2 | 2 | 3 | 4 | 3 | 4 | 1 | 2 | 3 | 1 | 3 | 1 |
| command | . | . | . | . | . | . | . | . | . | 1 | . | . |
| concurrency | . | . | . | 1 | . | . | . | . | . | . | . | . |
| constructor | . | 2 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 2 |
| conversion | . | 1 | 1 | 1 | . | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| declaration | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| defer | . | . | . | 1 | . | . | . | . | . | . | . | . |
| exception | . | . | . | . | 1 | . | . | . | 1 | . | . | . |
| generic | . | . | . | . | . | . | 1 | . | . | . | . | . |
| higherorder | . | . | . | . | . | . | 1 | . | . | . | . | . |
| import | . | . | . | . | . | . | . | . | 1 | 1 | 1 | . |
| indirect | 1 | . | . | . | . | . | . | 1 | . | 1 | . | . |
| infix | . | . | . | . | . | . | 1 | . | . | . | . | . |
| macro | 1 | 1 | . | . | . | . | . | . | . | . | 1 | 1 |
| method | 1 | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 1 | 2 | 1 | 2 |
| recursion | . | . | . | . | . | 1 | . | . | . | . | . | . |
| reference | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 |
| staticcall | . | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| string | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| templatecall | . | 1 | . | . | . | . | . | . | . | . | . | . |
| throwing | . | . | . | . | . | . | . | . | . | . | . | 1 |
| type | 1 | 1 | . | . | . | . | 1 | 1 | . | . | . | 1 |
| variadic | 1 | . | . | . | . | . | . | . | . | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-calls_out-first-01` | first | call | direct function call | counted |
| `c-calls_out-first-02` | first | call | standard library call | counted |
| `c-calls_out-first-03` | first | variadic | variadic stdlib function call | counted |
| `c-calls_out-first-04` | first | indirect | function pointer dereference call | counted |
| `c-calls_out-first-05` | first | method | struct function pointer call | counted |
| `c-calls_out-first-06` | first | macro | assert macro invocation | counted |
| `c-calls_out-first-07` | first | declaration | function prototype declaration | false hit |
| `c-calls_out-first-08` | first | type | function pointer typedef | left alone |
| `c-calls_out-first-09` | first | reference | function address reference | left alone |
| `c-calls_out-first-10` | first | string | call syntax inside string | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-calls_out-first-01` | first | call | free function call | counted |
| `cpp-calls_out-first-02` | first | call | namespaced stdlib call | counted |
| `cpp-calls_out-first-03` | first | method | dot member function call | counted |
| `cpp-calls_out-first-04` | first | method | pointer member function call | counted |
| `cpp-calls_out-first-05` | first | staticcall | static member function call | counted |
| `cpp-calls_out-first-06` | first | templatecall | explicit template function call | counted |
| `cpp-calls_out-first-07` | first | constructor | value constructor call | counted |
| `cpp-calls_out-first-08` | first | constructor | new constructor expression | counted |
| `cpp-calls_out-first-09` | first | conversion | static_cast type conversion | left alone (ruled: owner ruling 2026-12-28 (#12170): C++ named casts (static_cast) are keywords, not calls, and the target type is no callee) |
| `cpp-calls_out-first-10` | first | macro | assert macro invocation | counted |
| `cpp-calls_out-first-11` | first | declaration | function prototype declaration | left alone |
| `cpp-calls_out-first-12` | first | type | function pointer type alias | left alone |
| `cpp-calls_out-first-13` | first | reference | function pointer reference | left alone |
| `cpp-calls_out-first-14` | first | string | call syntax inside string | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-calls_out-first-01` | first | method | instance method call | counted |
| `csharp-calls_out-first-02` | first | call | static method call | counted |
| `csharp-calls_out-first-03` | first | constructor | class constructor call | counted |
| `csharp-calls_out-first-04` | first | conversion | Convert type conversion call | counted |
| `csharp-calls_out-first-05` | first | call | generic static call | counted |
| `csharp-calls_out-first-06` | first | async | awaited async method call | counted |
| `csharp-calls_out-first-07` | first | method | null-conditional method call | counted |
| `csharp-calls_out-first-08` | first | call | Newtonsoft.Json library call | counted |
| `csharp-calls_out-first-09` | first | declaration | local function declaration | left alone |
| `csharp-calls_out-first-10` | first | annotation | type annotation | left alone |
| `csharp-calls_out-first-11` | first | reference | uninvoked method group reference | left alone |
| `csharp-calls_out-first-12` | first | string | call inside string | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-calls_out-first-01` | first | call | builtin function call | counted |
| `go-calls_out-first-02` | first | call | package function call | counted |
| `go-calls_out-first-03` | first | method | receiver method call | counted |
| `go-calls_out-first-04` | first | conversion | type conversion call | counted |
| `go-calls_out-first-05` | first | constructor | builtin make call | counted |
| `go-calls_out-first-06` | first | concurrency | goroutine launch call | counted |
| `go-calls_out-first-07` | first | defer | deferred method call | counted |
| `go-calls_out-first-08` | first | call | explicit generic function call | counted |
| `go-calls_out-first-09` | first | call | uuid library call | counted |
| `go-calls_out-first-10` | first | declaration | function literal declaration | left alone |
| `go-calls_out-first-11` | first | annotation | type annotation | left alone |
| `go-calls_out-first-12` | first | reference | uninvoked function reference | left alone |
| `go-calls_out-first-13` | first | string | call inside string | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-calls_out-first-01` | first | method | instance method call | counted |
| `java-calls_out-first-02` | first | call | static method call | counted |
| `java-calls_out-first-03` | first | constructor | class constructor call | counted |
| `java-calls_out-first-04` | first | call | explicit generic static call | counted |
| `java-calls_out-first-05` | first | exception | exception constructor in throw | counted |
| `java-calls_out-first-06` | first | method | field receiver method call | counted |
| `java-calls_out-first-07` | first | call | Guava library static call | counted |
| `java-calls_out-first-08` | first | declaration | local class method declaration | left alone |
| `java-calls_out-first-09` | first | annotation | type annotation | left alone |
| `java-calls_out-first-10` | first | reference | uninvoked identifier reference | left alone |
| `java-calls_out-first-11` | first | string | call inside string | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-calls_out-first-01` | first | call | global builtin call | counted |
| `javascript-calls_out-first-02` | first | call | namespace method call | counted |
| `javascript-calls_out-first-03` | first | method | instance method call | counted |
| `javascript-calls_out-first-04` | first | constructor | new constructor call | counted |
| `javascript-calls_out-first-05` | first | conversion | type conversion call | counted |
| `javascript-calls_out-first-06` | first | async | awaited async call | counted |
| `javascript-calls_out-first-07` | first | method | optional chaining method call | counted |
| `javascript-calls_out-first-08` | first | call | spread argument call | counted |
| `javascript-calls_out-first-09` | first | call | axios library call | counted |
| `javascript-calls_out-first-10` | first | declaration | function declaration | left alone |
| `javascript-calls_out-first-11` | first | recursion | recursive function call | left alone |
| `javascript-calls_out-first-12` | first | reference | uninvoked function reference | left alone |
| `javascript-calls_out-first-13` | first | string | call inside string | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-calls_out-first-01` | first | call | direct function call | counted |
| `kotlin-calls_out-first-02` | first | method | receiver method call | counted |
| `kotlin-calls_out-first-03` | first | method | safe-call method invocation | counted |
| `kotlin-calls_out-first-04` | first | generic | explicit generic function call | counted |
| `kotlin-calls_out-first-05` | first | constructor | class constructor call | counted |
| `kotlin-calls_out-first-06` | first | higherorder | trailing-lambda call | counted |
| `kotlin-calls_out-first-07` | first | conversion | toInt conversion call | counted |
| `kotlin-calls_out-first-08` | first | staticcall | package-qualified stdlib call | counted |
| `kotlin-calls_out-first-09` | first | infix | infix function call | counted |
| `kotlin-calls_out-first-10` | first | declaration | local function declaration | left alone |
| `kotlin-calls_out-first-11` | first | type | function type annotation | left alone |
| `kotlin-calls_out-first-12` | first | reference | callable function reference | left alone |
| `kotlin-calls_out-first-13` | first | string | call syntax inside string | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-calls_out-first-01` | first | call | direct function call | counted |
| `php-calls_out-first-02` | first | call | global namespace stdlib call | counted |
| `php-calls_out-first-03` | first | method | instance method call | counted |
| `php-calls_out-first-04` | first | method | nullsafe method call | counted |
| `php-calls_out-first-05` | first | staticcall | static method call | counted |
| `php-calls_out-first-06` | first | constructor | new constructor call | counted |
| `php-calls_out-first-07` | first | indirect | variable callable invocation | counted |
| `php-calls_out-first-08` | first | conversion | intval conversion call | counted |
| `php-calls_out-first-09` | first | declaration | local function declaration | left alone |
| `php-calls_out-first-10` | first | reference | property named like callable | left alone |
| `php-calls_out-first-11` | first | type | uninvoked typed arrow function | left alone |
| `php-calls_out-first-12` | first | string | call syntax inside string | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-calls_out-first-01` | first | call | builtin function call | counted |
| `python-calls_out-first-02` | first | conversion | type conversion call | counted |
| `python-calls_out-first-03` | first | call | module function call | counted |
| `python-calls_out-first-04` | first | method | instance method call | counted |
| `python-calls_out-first-05` | first | constructor | class constructor call | counted |
| `python-calls_out-first-06` | first | exception | exception constructor in raise | counted |
| `python-calls_out-first-07` | first | async | awaited async call | counted |
| `python-calls_out-first-08` | first | call | requests library call | counted |
| `python-calls_out-first-09` | first | declaration | nested function declaration | left alone |
| `python-calls_out-first-10` | first | import | import statement | left alone |
| `python-calls_out-first-11` | first | reference | uninvoked function reference | left alone |
| `python-calls_out-first-12` | first | string | call inside string | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-calls_out-first-01` | first | call | parenthesized function call | counted |
| `ruby-calls_out-first-02` | first | command | parenthesis-free command call | counted |
| `ruby-calls_out-first-03` | first | method | receiver method call | counted |
| `ruby-calls_out-first-04` | first | method | safe-navigation method call | counted |
| `ruby-calls_out-first-05` | first | staticcall | class method call | counted |
| `ruby-calls_out-first-06` | first | constructor | constructor new call | counted |
| `ruby-calls_out-first-07` | first | conversion | Kernel type conversion call | counted |
| `ruby-calls_out-first-08` | first | indirect | callable .call invocation | counted |
| `ruby-calls_out-first-09` | first | declaration | method definition only | left alone |
| `ruby-calls_out-first-10` | first | import | require import statement | false hit |
| `ruby-calls_out-first-11` | first | reference | symbol named like a call | left alone |
| `ruby-calls_out-first-12` | first | string | call syntax inside string | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-calls_out-first-01` | first | call | free function call | counted |
| `rust-calls_out-first-02` | first | method | receiver method call | counted |
| `rust-calls_out-first-03` | first | constructor | associated constructor call | counted |
| `rust-calls_out-first-04` | first | macro | macro invocation | counted |
| `rust-calls_out-first-05` | first | conversion | From conversion call | counted |
| `rust-calls_out-first-06` | first | call | turbofish generic method call | counted |
| `rust-calls_out-first-07` | first | async | tokio awaited async call | counted |
| `rust-calls_out-first-08` | first | call | serde_json library call | counted |
| `rust-calls_out-first-09` | first | declaration | nested function declaration | left alone |
| `rust-calls_out-first-10` | first | import | use import statement | left alone |
| `rust-calls_out-first-11` | first | annotation | type annotation | left alone |
| `rust-calls_out-first-12` | first | string | call inside string | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-calls_out-first-01` | first | call | labeled function call | counted |
| `swift-calls_out-first-02` | first | method | instance method call | counted |
| `swift-calls_out-first-03` | first | method | optional-chaining method call | counted |
| `swift-calls_out-first-04` | first | staticcall | static type method call | counted |
| `swift-calls_out-first-05` | first | constructor | type initializer call | counted |
| `swift-calls_out-first-06` | first | constructor | explicit .init constructor call | counted |
| `swift-calls_out-first-07` | first | conversion | numeric conversion initializer | counted |
| `swift-calls_out-first-08` | first | throwing | throwing function call with try | counted |
| `swift-calls_out-first-09` | first | macro | Swift Testing #expect macro | counted |
| `swift-calls_out-first-10` | first | declaration | local function declaration | left alone |
| `swift-calls_out-first-11` | first | type | function type annotation | left alone |
| `swift-calls_out-first-12` | first | reference | function reference without call | left alone |
| `swift-calls_out-first-13` | first | string | call syntax inside string | left alone |


1,105 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/calls_out.json`.
