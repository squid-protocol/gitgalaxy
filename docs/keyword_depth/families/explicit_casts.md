<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `explicit_casts`

Child issue #12203 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A site that converts a value's type explicitly -- a cast expression, a conversion call or a cast keyword -- in cast form

Owner rulings:

- 2026-12-27 (#12170): converting text to a number through a parse or conversion call (int("3"), parseInt, strconv.Atoi, Integer.parseInt) is a site, as int(x) on a float is; serialization_parsing stays limited to structured interchange formats.
- 2026-12-28 (#12170, PR #12413): every reinterpretation is a site of both explicit_casts and safety_bypasses, whatever its spelling: `reinterpret_cast`, a C pointer cast `(char*)obj`, Rust `transmute`, Swift `unsafeBitCast`, C# `Unsafe.As`, Python `ctypes.cast`.
- 2026-12-28 (#12170, PR #12413): a forced cast (Swift `as!`) is a site of both families; Kotlin `as` is always an explicit_casts site and a safety_bypasses site only when its target is a generic type or a type parameter, as Java's `(T)x` (#12190).
- 2026-12-28 (#12170, PR #12413): a type test (`is`, `instanceof`, `isinstance`, a type switch), with or without a pattern binding, converts nothing and is not a site.
- 2026-12-28 (#12170, PR #12413): Owner Q1 (2026-12-02), recorded here: a conversion call is an explicit cast. Value-to-text (`toString()`, `to_string()`, `to_s`, `ToString()`, `strconv.Itoa`), collection conversion (`toList()`, `ToList()`, `Array(xs)`, `list(x)`, `toTypedArray()`) and text to a boolean, enum or date (`Boolean.parseBoolean`, `Enum.Parse`, `LocalDate.parse`) are sites in every language; a date parse is also a time_date_logic site.
- 2026-12-28 (#12170, PR #12413): `String(format:)` and other formatting calls are not casts.
- 2026-12-29 (#12170): turning text into bytes or bytes into text (str.encode / decode, getBytes, TextEncoder, []byte(s)) is a site.

Group taxonomy: fixed 2026-12-28 by Claude (claude-sonnet) for #12202, headed session.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 63/82 (76%) | - | 12413 |
| 2026-12-29 | hidden | claude-opus | 9/10 (90%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 149/216 (68%) | 102/216 (47%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 7/7 | 0/4 | 6 | 11 | 9 | 8 | 1 |
| cobol | 2 | V4~ | 7/9 | 0/4 | 28 | 27 | 39 | 16 | 5 |
| cpp | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| crystal | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4 | 6/10 | 0/4 | 10 | 14 | 17 | 7 | 0 |
| dart | 3 | V4~ | 7/9 | 0/4 | 14 | 13 | 19 | 8 | 1 |
| db2_sql | 2 | V4~ | 7/8 | 0/3 | 14 | 11 | 18 | 7 | 1 |
| elixir | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4 | 5/10 | 1/4 | 11 | 14 | 18 | 7 | 0 |
| groovy | 3 | V4~ | 6/7 | 0/4 | 14 | 11 | 17 | 8 | 0 |
| haskell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V3~ | - | - | 14 | 0 | 10 | 4 | 3 |
| hlasm | 2 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| java | 1 | V4 | 5/10 | 0/4 | 11 | 14 | 19 | 6 | 2 |
| javascript | 1 | V4 | 6/10 | 0/4 | 8 | 14 | 15 | 7 | 0 |
| julia | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4 | 4/10 | 0/4 | 12 | 14 | 18 | 8 | 2 |
| livecode | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| ocaml | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4 | 2/10 | 0/4 | 11 | 14 | 17 | 8 | 0 |
| pli | 2 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| postgresql | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4 | 6/10 | 0/4 | 13 | 14 | 19 | 8 | 1 |
| r | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V4~ | 8/9 | 0/4 | 13 | 13 | 18 | 8 | 2 |
| ruby | 1 | V4 | 3/10 | 0/4 | 12 | 14 | 18 | 8 | 0 |
| rust | 1 | V4 | 6/10 | 0/4 | 9 | 14 | 16 | 7 | 0 |
| scala | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| scheme | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4 | 6/10 | 3/4 | 13 | 14 | 19 | 8 | 0 |
| tcl | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V4~ | 6/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| alias | . | 1 | . | . | . | . | . | . | 1 | . | 1 | . |
| allocation | . | . | . | 1 | . | . | . | . | . | . | . | . |
| annotation | . | . | . | . | . | . | 1 | 1 | 1 | . | 1 | 1 |
| assignment | . | . | . | . | . | . | . | . | . | 1 | . | . |
| cast | 2 | 7 | 4 | . | 3 | . | 2 | 4 | 1 | . | 1 | 2 |
| check | . | . | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| conversion | . | 3 | 2 | 7 | 4 | 4 | 6 | 3 | 8 | 8 | 4 | 7 |
| declaration | 1 | 1 | 1 | 1 | 1 | 1 | . | . | . | . | . | . |
| format | . | . | 1 | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| formatting | 1 | 1 | . | . | . | . | 2 | 2 | . | 2 | . | 2 |
| narrowing | . | . | . | . | . | . | . | . | 1 | . | . | . |
| parse | . | . | 1 | 1 | 1 | 2 | . | . | . | . | 1 | . |
| sizeof | 1 | . | . | . | . | . | . | . | . | . | . | . |
| widening | 1 | 1 | 1 | . | 1 | . | . | . | . | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-explicit_casts-first-01` | first | cast | C-style numeric cast | counted |
| `c-explicit_casts-first-02` | first | cast | GObject checked cast macro | missed |
| `c-explicit_casts-first-03` | first | widening | implicit numeric widening | left alone |
| `c-explicit_casts-first-04` | first | declaration | typed variable declaration | left alone |
| `c-explicit_casts-first-05` | first | formatting | snprintf string formatting | left alone |
| `c-explicit_casts-first-06` | first | sizeof | sizeof type expression | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-explicit_casts-first-01` | first | cast | static_cast expression | counted |
| `cpp-explicit_casts-first-02` | first | cast | dynamic_cast expression | counted |
| `cpp-explicit_casts-first-03` | first | cast | C-style numeric cast | counted |
| `cpp-explicit_casts-first-04` | first | conversion | functional-style type conversion | counted |
| `cpp-explicit_casts-first-05` | first | cast | std::static_pointer_cast call | counted |
| `cpp-explicit_casts-first-06` | first | cast | std::dynamic_pointer_cast call | counted |
| `cpp-explicit_casts-first-07` | first | conversion | std::chrono::duration_cast call | counted |
| `cpp-explicit_casts-first-08` | first | conversion | std::to_underlying call | counted |
| `cpp-explicit_casts-first-09` | first | cast | std::any_cast call | counted |
| `cpp-explicit_casts-first-10` | first | cast | boost::numeric_cast call | counted |
| `cpp-explicit_casts-first-11` | first | widening | implicit numeric widening | left alone |
| `cpp-explicit_casts-first-12` | first | declaration | typed variable declaration | left alone |
| `cpp-explicit_casts-first-13` | first | formatting | std::format string formatting | left alone |
| `cpp-explicit_casts-first-14` | first | alias | type alias declaration | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-explicit_casts-first-01` | first | cast | primitive cast expression | counted |
| `csharp-explicit_casts-first-02` | first | cast | reference downcast expression | counted |
| `csharp-explicit_casts-first-03` | first | cast | as operator cast | counted |
| `csharp-explicit_casts-first-04` | first | conversion | Convert.ToInt32 numeric conversion | counted |
| `csharp-explicit_casts-first-05` | first | conversion | Convert.ChangeType conversion call | counted |
| `csharp-explicit_casts-first-06` | first | cast | Enumerable.Cast sequence cast | counted |
| `csharp-explicit_casts-first-07` | first | widening | implicit primitive widening | left alone |
| `csharp-explicit_casts-first-08` | first | parse | int.Parse text parsing | counted (ruled: owner ruling 2026-12-27 (#12170): converting text to a number through a parse or conversion call is an explicit_casts site; the writer brief predates it) |
| `csharp-explicit_casts-first-09` | first | format | interpolated string formatting | left alone |
| `csharp-explicit_casts-first-10` | first | declaration | typed declaration without conversion | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-explicit_casts-first-01` | first | conversion | int64 widening conversion | counted |
| `go-explicit_casts-first-02` | first | conversion | float64 numeric conversion | counted |
| `go-explicit_casts-first-03` | first | conversion | uint32 integer narrowing | counted |
| `go-explicit_casts-first-04` | first | conversion | byte slice conversion | counted |
| `go-explicit_casts-first-05` | first | conversion | string conversion from bytes | counted |
| `go-explicit_casts-first-06` | first | conversion | time.Duration named type conversion | counted |
| `go-explicit_casts-first-07` | first | conversion | rune conversion | counted |
| `go-explicit_casts-first-08` | first | parse | strconv.Atoi text parsing | counted (ruled: owner ruling 2026-12-28 (#12170): a conversion call is an explicit cast (Owner Q1); strconv.Atoi text-to-number is named a site by the 2026-12-27 ruling) |
| `go-explicit_casts-first-09` | first | format | fmt.Sprintf string formatting | left alone |
| `go-explicit_casts-first-10` | first | declaration | typed declaration without conversion | left alone |
| `go-explicit_casts-first-11` | first | allocation | make slice allocation | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-explicit_casts-first-01` | first | cast | primitive cast expression | counted |
| `java-explicit_casts-first-02` | first | cast | reference downcast expression | counted |
| `java-explicit_casts-first-03` | first | cast | Class.cast dynamic cast | counted |
| `java-explicit_casts-first-04` | first | conversion | Number.doubleValue conversion | missed |
| `java-explicit_casts-first-05` | first | conversion | String.valueOf conversion | counted |
| `java-explicit_casts-first-06` | first | conversion | Long.valueOf numeric boxing | counted |
| `java-explicit_casts-first-07` | first | conversion | BigDecimal.valueOf numeric conversion | counted |
| `java-explicit_casts-first-08` | first | widening | implicit primitive widening | left alone |
| `java-explicit_casts-first-09` | first | parse | Integer.parseInt text parsing | counted (ruled: owner ruling 2026-12-27 (#12170): converting text to a number through a parse or conversion call is an explicit_casts site; the writer brief predates it) |
| `java-explicit_casts-first-10` | first | format | String.format string formatting | left alone |
| `java-explicit_casts-first-11` | first | declaration | typed declaration without conversion | counted (ruled: owner Q1 2026-12-02 (planted-holdout-java): a conversion call is an explicit cast, java.time of* factories included (java.py); the writer brief did not say so) |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-explicit_casts-first-01` | first | conversion | Number conversion call | counted |
| `javascript-explicit_casts-first-02` | first | conversion | String conversion call | counted |
| `javascript-explicit_casts-first-03` | first | conversion | Boolean conversion call | counted |
| `javascript-explicit_casts-first-04` | first | conversion | BigInt conversion call | counted |
| `javascript-explicit_casts-first-05` | first | parse | parseInt text parsing | counted (ruled: owner ruling 2026-12-27 (#12170): converting text to a number through a parse or conversion call is an explicit_casts site; the writer brief predates it) |
| `javascript-explicit_casts-first-06` | first | format | template literal string formatting | left alone |
| `javascript-explicit_casts-first-07` | first | parse | JSON.parse deserialization | left alone |
| `javascript-explicit_casts-first-08` | first | declaration | plain declaration without cast | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-explicit_casts-first-01` | first | cast | safe cast as? expression | counted |
| `kotlin-explicit_casts-first-02` | first | cast | KClass.safeCast call | missed |
| `kotlin-explicit_casts-first-03` | first | conversion | toDouble numeric conversion | counted |
| `kotlin-explicit_casts-first-04` | first | conversion | toInt truncation conversion | counted |
| `kotlin-explicit_casts-first-05` | first | conversion | toUInt unsigned conversion | counted |
| `kotlin-explicit_casts-first-06` | first | conversion | toBigDecimal numeric conversion | counted |
| `kotlin-explicit_casts-first-07` | first | conversion | toTypedArray collection conversion | counted |
| `kotlin-explicit_casts-first-08` | first | conversion | Char codepoint conversion | missed |
| `kotlin-explicit_casts-first-09` | first | annotation | type annotation without conversion | left alone |
| `kotlin-explicit_casts-first-10` | first | formatting | string template formatting | left alone |
| `kotlin-explicit_casts-first-11` | first | check | is smart-cast type check | left alone |
| `kotlin-explicit_casts-first-12` | first | formatting | String.format formatting | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-explicit_casts-first-01` | first | cast | float cast expression | counted |
| `php-explicit_casts-first-02` | first | cast | bool cast expression | counted |
| `php-explicit_casts-first-03` | first | cast | array cast expression | counted |
| `php-explicit_casts-first-04` | first | cast | object cast expression | counted |
| `php-explicit_casts-first-05` | first | conversion | intval conversion call | counted |
| `php-explicit_casts-first-06` | first | conversion | boolval conversion call | counted |
| `php-explicit_casts-first-07` | first | conversion | settype in-place conversion | counted |
| `php-explicit_casts-first-08` | first | formatting | sprintf string formatting | left alone |
| `php-explicit_casts-first-09` | first | formatting | interpolated string formatting | left alone |
| `php-explicit_casts-first-10` | first | check | instanceof type check | left alone |
| `php-explicit_casts-first-11` | first | annotation | closure parameter type annotation | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-explicit_casts-first-01` | first | conversion | int numeric conversion | counted |
| `python-explicit_casts-first-02` | first | conversion | float numeric conversion | counted |
| `python-explicit_casts-first-03` | first | conversion | bool conversion call | counted |
| `python-explicit_casts-first-04` | first | conversion | str conversion call | counted |
| `python-explicit_casts-first-05` | first | conversion | bytes conversion call | counted |
| `python-explicit_casts-first-06` | first | conversion | list collection conversion | counted |
| `python-explicit_casts-first-07` | first | conversion | tuple sequence conversion | counted |
| `python-explicit_casts-first-08` | first | conversion | set collection conversion | counted |
| `python-explicit_casts-first-09` | first | cast | numpy astype array cast | counted |
| `python-explicit_casts-first-10` | first | annotation | type annotation without conversion | left alone |
| `python-explicit_casts-first-11` | first | format | f-string formatting | left alone |
| `python-explicit_casts-first-12` | first | narrowing | typing.cast checker-only assertion | false hit |
| `python-explicit_casts-first-13` | first | alias | as alias in import | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-explicit_casts-first-01` | first | conversion | to_f numeric conversion | counted |
| `ruby-explicit_casts-first-02` | first | conversion | to_i truncation conversion | counted |
| `ruby-explicit_casts-first-03` | first | conversion | to_sym symbol conversion | counted |
| `ruby-explicit_casts-first-04` | first | conversion | to_a array conversion | counted |
| `ruby-explicit_casts-first-05` | first | conversion | to_h hash conversion | counted |
| `ruby-explicit_casts-first-06` | first | conversion | Kernel Float conversion call | counted |
| `ruby-explicit_casts-first-07` | first | conversion | Kernel Array conversion call | counted |
| `ruby-explicit_casts-first-08` | first | conversion | Kernel Hash conversion call | counted |
| `ruby-explicit_casts-first-09` | first | formatting | string interpolation formatting | left alone |
| `ruby-explicit_casts-first-10` | first | formatting | Kernel format string formatting | left alone |
| `ruby-explicit_casts-first-11` | first | assignment | plain variable assignment | left alone |
| `ruby-explicit_casts-first-12` | first | check | is_a? type predicate | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-explicit_casts-first-01` | first | cast | as primitive cast | counted |
| `rust-explicit_casts-first-02` | first | conversion | From::from conversion call | counted |
| `rust-explicit_casts-first-03` | first | conversion | Into::into conversion call | counted |
| `rust-explicit_casts-first-04` | first | conversion | TryFrom::try_from fallible conversion | counted |
| `rust-explicit_casts-first-05` | first | conversion | TryInto::try_into fallible conversion | counted |
| `rust-explicit_casts-first-06` | first | alias | as alias in use import | left alone |
| `rust-explicit_casts-first-07` | first | parse | str::parse text parsing | counted (ruled: owner ruling 2026-12-27 (#12170): converting text to a number through a parse or conversion call is an explicit_casts site; the writer brief predates it) |
| `rust-explicit_casts-first-08` | first | format | format macro string formatting | left alone |
| `rust-explicit_casts-first-09` | first | annotation | type annotation without conversion | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-explicit_casts-first-01` | first | cast | conditional cast as? | counted |
| `swift-explicit_casts-first-02` | first | cast | bridging cast as | counted |
| `swift-explicit_casts-first-03` | first | conversion | Double initializer conversion | counted |
| `swift-explicit_casts-first-04` | first | conversion | Int truncating conversion | counted |
| `swift-explicit_casts-first-05` | first | conversion | Int(exactly:) failable conversion | counted |
| `swift-explicit_casts-first-06` | first | conversion | Int(clamping:) clamping conversion | counted |
| `swift-explicit_casts-first-07` | first | conversion | truncatingIfNeeded bit conversion | counted |
| `swift-explicit_casts-first-08` | first | conversion | numericCast generic conversion | counted |
| `swift-explicit_casts-first-09` | first | conversion | Array sequence conversion | counted |
| `swift-explicit_casts-first-10` | first | annotation | type annotation without conversion | left alone |
| `swift-explicit_casts-first-11` | first | formatting | string interpolation formatting | left alone |
| `swift-explicit_casts-first-12` | first | formatting | String(format:) formatting | left alone |
| `swift-explicit_casts-first-13` | first | check | is type check | left alone |


502 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/explicit_casts.json`.
