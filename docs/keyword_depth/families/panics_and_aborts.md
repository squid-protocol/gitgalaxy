<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `panics_and_aborts`

Child issue #12185 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A statement that ends the current execution context by raising or aborting -- a throw or raise, a panic, an unreachable marker, a fatal-error, revert or process-exit call -- in statement or call form

Owner rulings:

- 2026-12-11 (#8863): a test framework's fatal call that stops the running test (Go t.Fatal, t.Fatalf, t.FailNow, b.Fatal) is a fatal-error call and a site; a check that stops only when it fails is not (the 2026-11-24 ruling on checks stands).
- 2026-12-27 (#12170): a forced unwrap on an optional or result value (Rust unwrap() and expect(), Kotlin !!, Swift !) is safety_bypasses' site, not panics_and_aborts'; an explicit panic!, throw, raise, unreachable! or fatal-error call stays a panics_and_aborts site.
- 2026-12-29 (#12170): a script's or batch program's plain exit statement (shell `exit`, REXX / CLIST EXIT, PL/I STOP) ends it as STOP RUN does: high_risk_execution's, not a panic. A process-exit call (sys.exit, System.exit) stays a site, as the contract names it.

Group taxonomy: fixed 2026-12-27 by churn worker for #12185.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 58/85 (68%) | - | 12326 |
| 2026-12-29 | hidden | claude-opus | 6/6 (100%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 136/146 (93%) | 84/146 (57%) | 12484 |
| 2026-12-31 | hidden | gemini-4-neon-high | 68/72 (94%) | 47/72 (65%) | 12675 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 6/6 | 0/3 | 14 | 9 | 16 | 7 | 0 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 5/5 | 0/4 | 10 | 9 | 11 | 8 | 0 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 2/2 | 0/4 | 7 | 6 | 5 | 8 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 6/7 | 0/4 | 12 | 11 | 15 | 8 | 0 |
| cobol | 2 | V4~ | 4/5 | 0/4 | 22 | 17 | 25 | 14 | 5 |
| cpp | 1 | V4 | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| crystal | 3 | V4~ | 5/5 | 0/4 | 11 | 9 | 12 | 8 | 0 |
| csharp | 1 | V4 | 5/5 | 0/3 | 10 | 8 | 11 | 7 | 0 |
| css | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| dart | 3 | V4~ | 4/5 | 0/4 | 9 | 9 | 10 | 8 | 1 |
| db2_sql | 2 | V4~ | 3/3 | 0/3 | 7 | 6 | 6 | 7 | 0 |
| dockerfile | 3 | V1 | 1/1 | 0/3 | 5 | 4 | 0 | 9 | 0 |
| easytrieve | 2 | V4~ | 2/2 | 0/4 | 9 | 6 | 7 | 8 | 1 |
| elixir | 3 | V4~ | 5/6 | 0/4 | 12 | 10 | 14 | 8 | 1 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 7/7 | 0/4 | 11 | 11 | 14 | 8 | 0 |
| fortran | 3 | V4~ | 2/2 | 0/3 | 9 | 5 | 7 | 7 | 0 |
| fsharp | 3 | V4~ | 8/8 | 0/4 | 12 | 12 | 16 | 8 | 0 |
| go | 1 | V4 | 5/7 | 0/3 | 13 | 10 | 16 | 7 | 0 |
| groovy | 3 | V4~ | 2/2 | 0/4 | 9 | 6 | 7 | 8 | 0 |
| haskell | 3 | V4~ | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| hlasm | 2 | V4~ | 5/7 | 0/4 | 12 | 11 | 15 | 8 | 4 |
| html | 3 | V4~ | 1/1 | 0/3 | 6 | 4 | 3 | 7 | 0 |
| java | 1 | V4 | 2/2 | 0/4 | 9 | 6 | 7 | 8 | 0 |
| javascript | 1 | V4 | 4/4 | 0/4 | 9 | 8 | 9 | 8 | 0 |
| julia | 3 | V4~ | 3/3 | 0/4 | 8 | 7 | 7 | 8 | 0 |
| kotlin | 1 | V4 | 4/4 | 0/4 | 10 | 8 | 10 | 8 | 0 |
| livecode | 3 | V4~ | 3/3 | 0/3 | 7 | 6 | 6 | 7 | 0 |
| lua | 3 | V4~ | 2/2 | 0/4 | 7 | 6 | 5 | 8 | 0 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 2/2 | 0/4 | 6 | 6 | 2 | 10 | 0 |
| matlab | 3 | V4~ | 5/5 | 0/4 | 10 | 9 | 11 | 8 | 0 |
| nim | 3 | V4~ | 3/3 | 0/4 | 9 | 7 | 8 | 8 | 0 |
| objective-c | 3 | V4~ | 4/4 | 0/4 | 11 | 8 | 11 | 8 | 0 |
| ocaml | 3 | V4~ | 5/5 | 0/4 | 12 | 9 | 13 | 8 | 0 |
| perl | 3 | V4~ | 5/5 | 0/4 | 11 | 9 | 12 | 8 | 0 |
| php | 1 | V4 | 6/6 | 0/4 | 11 | 10 | 13 | 8 | 0 |
| pli | 2 | V4~ | 5/6 | 0/2 | 13 | 8 | 13 | 8 | 2 |
| postgresql | 3 | V4~ | 3/3 | 0/3 | 8 | 6 | 7 | 7 | 0 |
| powershell | 3 | V4~ | 2/3 | 0/4 | 9 | 7 | 7 | 9 | 1 |
| python | 1 | V4 | 8/8 | 0/3 | 12 | 11 | 16 | 7 | 0 |
| r | 3 | V4~ | 3/4 | 0/3 | 7 | 7 | 7 | 7 | 1 |
| rexx | 2 | V3~ | 1/1 | 0/4 | 7 | 5 | 2 | 10 | 0 |
| ruby | 1 | V4 | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| rust | 1 | V4 | 7/7 | 0/3 | 12 | 10 | 15 | 7 | 0 |
| scala | 3 | V4~ | 4/4 | 0/4 | 11 | 8 | 11 | 8 | 0 |
| scheme | 3 | V4~ | 2/3 | 0/4 | 13 | 7 | 12 | 8 | 2 |
| shell | 3 | V4~ | 1/1 | 0/3 | 6 | 4 | 2 | 8 | 0 |
| solidity | 3 | V4~ | 2/2 | 0/4 | 8 | 6 | 6 | 8 | 0 |
| sqlite | 3 | V4~ | 3/3 | 0/4 | 7 | 7 | 6 | 8 | 0 |
| swift | 1 | V4 | 4/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |
| tcl | 3 | V4~ | 3/3 | 0/4 | 9 | 7 | 8 | 8 | 0 |
| typescript | 3 | V4~ | 2/3 | 0/4 | 9 | 7 | 8 | 8 | 1 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V3~ | 1/1 | 0/4 | 6 | 5 | 1 | 10 | 0 |
| zig | 3 | V4~ | 2/2 | 0/4 | 10 | 6 | 8 | 8 | 0 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| abort | 3 | 2 | 2 | . | 1 | 2 | 1 | 3 | 3 | 2 | 1 | 2 |
| assert | . | . | 1 | . | 1 | 1 | . | . | 1 | . | 1 | . |
| assertion | 1 | 1 | . | . | . | . | . | 1 | . | 1 | . | 1 |
| catch | 1 | 2 | 1 | 1 | 1 | 1 | 2 | 2 | 1 | . | 1 | 2 |
| check | 1 | 1 | 2 | 1 | 3 | 1 | 1 | 1 | 1 | 1 | 1 | 1 |
| declare | . | . | . | . | . | . | . | . | 1 | . | . | . |
| error | 1 | . | . | . | . | . | . | . | . | . | . | . |
| exit | 3 | 2 | 2 | 4 | 1 | 2 | 1 | 2 | 4 | 4 | 2 | 1 |
| fatal | 1 | 2 | 2 | 8 | 2 | 2 | 4 | 4 | 2 | 2 | . | 3 |
| handle | . | . | 1 | . | 1 | 1 | . | . | . | . | 1 | . |
| log | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 |
| logging | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 | 1 | . |
| longjmp | 1 | . | . | . | . | . | . | . | . | . | . | . |
| panic | . | . | . | 4 | . | . | . | . | . | . | 6 | . |
| precondition | . | . | . | . | . | . | 2 | . | . | . | . | 1 |
| raise | . | . | . | . | . | . | . | . | 4 | 3 | . | 1 |
| recover | . | . | . | 1 | . | . | . | . | . | . | . | . |
| reraise | . | 2 | 1 | . | 1 | 1 | . | . | 1 | 2 | . | . |
| rescue | . | . | . | . | . | . | . | . | . | 2 | . | . |
| rethrow | . | 2 | . | . | . | . | . | . | . | . | . | . |
| return | 2 | 2 | . | 2 | . | 2 | 2 | 1 | 1 | 2 | 1 | 2 |
| signal | 2 | . | . | . | . | . | . | . | . | . | . | . |
| terminate | . | 2 | . | . | . | . | . | . | . | . | . | . |
| throw | . | 4 | 4 | . | 2 | 2 | 2 | 4 | . | 2 | . | 2 |
| trap | 1 | . | . | . | . | . | . | . | . | . | . | . |
| unreachable | 4 | 2 | . | . | . | . | 2 | . | 2 | 2 | 6 | 1 |
| unwrap | . | . | . | . | . | . | . | . | . | . | 1 | . |
| warning | . | . | . | . | . | . | . | 1 | . | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-panics_and_aborts-first-01` | first | abort | abort call | counted |
| `c-panics_and_aborts-first-02` | first | exit | exit call | counted |
| `c-panics_and_aborts-first-03` | first | exit | _Exit immediate exit call | counted |
| `c-panics_and_aborts-first-04` | first | fatal | errx fatal error call | counted |
| `c-panics_and_aborts-first-05` | first | signal | raise SIGABRT call | counted |
| `c-panics_and_aborts-first-06` | first | unreachable | C23 unreachable macro | counted |
| `c-panics_and_aborts-first-07` | first | abort | __builtin_trap intrinsic | counted |
| `c-panics_and_aborts-first-08` | first | unreachable | GLib g_assert_not_reached macro | counted |
| `c-panics_and_aborts-first-09` | first | assertion | conditional assert check | left alone |
| `c-panics_and_aborts-first-10` | first | return | returning error code | left alone |
| `c-panics_and_aborts-first-11` | first | logging | fprintf log containing fatal | left alone |
| `c-panics_and_aborts-first-12` | first | error | errno check and retry | left alone |
| `c-panics_and_aborts-holdout-01` | holdout | abort | abort call | counted |
| `c-panics_and_aborts-holdout-02` | holdout | exit | exit call | counted |
| `c-panics_and_aborts-holdout-03` | holdout | longjmp | longjmp non-local jump | counted |
| `c-panics_and_aborts-holdout-04` | holdout | signal | raise SIGABRT signal | counted |
| `c-panics_and_aborts-holdout-05` | holdout | unreachable | C23 unreachable marker | counted |
| `c-panics_and_aborts-holdout-06` | holdout | trap | compiler builtin trap | counted |
| `c-panics_and_aborts-holdout-07` | holdout | unreachable | GLib g_assert_not_reached | counted |
| `c-panics_and_aborts-holdout-08` | holdout | check | assert macro check | left alone |
| `c-panics_and_aborts-holdout-09` | holdout | return | return negative errno | left alone |
| `c-panics_and_aborts-holdout-10` | holdout | log | fprintf fatal log line | left alone |
| `c-panics_and_aborts-holdout-11` | holdout | catch | setjmp recovery handler | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-panics_and_aborts-first-01` | first | throw | throw statement | counted |
| `cpp-panics_and_aborts-first-02` | first | reraise | bare rethrow statement | counted |
| `cpp-panics_and_aborts-first-03` | first | abort | std::abort call | counted |
| `cpp-panics_and_aborts-first-04` | first | terminate | std::terminate call | counted |
| `cpp-panics_and_aborts-first-05` | first | exit | std::exit call | counted |
| `cpp-panics_and_aborts-first-06` | first | unreachable | std::unreachable marker | counted |
| `cpp-panics_and_aborts-first-07` | first | reraise | std::rethrow_exception call | counted |
| `cpp-panics_and_aborts-first-08` | first | throw | std::throw_with_nested call | counted |
| `cpp-panics_and_aborts-first-09` | first | fatal | GoogleTest FAIL macro | counted |
| `cpp-panics_and_aborts-first-10` | first | assertion | conditional assert check | left alone |
| `cpp-panics_and_aborts-first-11` | first | catch | exception catch handler | left alone |
| `cpp-panics_and_aborts-first-12` | first | return | returning error value | left alone |
| `cpp-panics_and_aborts-first-13` | first | logging | stderr log containing fatal | left alone |
| `cpp-panics_and_aborts-holdout-01` | holdout | throw | throw exception expression | counted |
| `cpp-panics_and_aborts-holdout-02` | holdout | rethrow | bare rethrow statement | counted |
| `cpp-panics_and_aborts-holdout-03` | holdout | throw | std::throw_with_nested call | counted |
| `cpp-panics_and_aborts-holdout-04` | holdout | rethrow | std::rethrow_exception call | counted |
| `cpp-panics_and_aborts-holdout-05` | holdout | abort | std::abort call | counted |
| `cpp-panics_and_aborts-holdout-06` | holdout | terminate | std::terminate call | counted |
| `cpp-panics_and_aborts-holdout-07` | holdout | exit | std::exit call | counted |
| `cpp-panics_and_aborts-holdout-08` | holdout | unreachable | std::unreachable marker | counted |
| `cpp-panics_and_aborts-holdout-09` | holdout | fatal | GoogleTest FAIL macro | counted |
| `cpp-panics_and_aborts-holdout-10` | holdout | check | assert macro check | left alone |
| `cpp-panics_and_aborts-holdout-11` | holdout | return | return std::error_code | left alone |
| `cpp-panics_and_aborts-holdout-12` | holdout | catch | catch block handling exception | left alone |
| `cpp-panics_and_aborts-holdout-13` | holdout | log | stderr fatal log message | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-panics_and_aborts-first-01` | first | throw | throw new exception statement | counted |
| `csharp-panics_and_aborts-first-02` | first | reraise | bare throw rethrow in catch | counted |
| `csharp-panics_and_aborts-first-03` | first | throw | null-coalescing throw expression | counted |
| `csharp-panics_and_aborts-first-04` | first | exit | Environment.Exit process exit | counted |
| `csharp-panics_and_aborts-first-05` | first | abort | Environment.FailFast immediate abort | counted |
| `csharp-panics_and_aborts-first-06` | first | fatal | Assert.Fail test fatal | counted |
| `csharp-panics_and_aborts-first-07` | first | assert | Debug.Assert conditional check | left alone |
| `csharp-panics_and_aborts-first-08` | first | check | Assert.NotNull conditional test check | left alone |
| `csharp-panics_and_aborts-first-09` | first | logging | logger.Fatal without ending execution | left alone |
| `csharp-panics_and_aborts-first-10` | first | catch | catch handling without rethrow | left alone |
| `csharp-panics_and_aborts-holdout-01` | holdout | throw | throw exception statement | counted |
| `csharp-panics_and_aborts-holdout-02` | holdout | throw | bare rethrow in catch | counted |
| `csharp-panics_and_aborts-holdout-03` | holdout | exit | Environment.Exit call | counted |
| `csharp-panics_and_aborts-holdout-04` | holdout | abort | Environment.FailFast call | counted |
| `csharp-panics_and_aborts-holdout-05` | holdout | fatal | Assert.Fail call | counted |
| `csharp-panics_and_aborts-holdout-06` | holdout | check | conditional Assert.True check | left alone |
| `csharp-panics_and_aborts-holdout-07` | holdout | handle | try-catch error handling | left alone |
| `csharp-panics_and_aborts-holdout-08` | holdout | log | logger Fatal call | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-panics_and_aborts-first-01` | first | panic | panic builtin call | counted |
| `go-panics_and_aborts-first-02` | first | exit | os.Exit process exit | counted |
| `go-panics_and_aborts-first-03` | first | fatal | log.Fatalf fatal exit | counted |
| `go-panics_and_aborts-first-04` | first | panic | log.Panicf fatal panic | counted |
| `go-panics_and_aborts-first-05` | first | fatal | testing.T.Fatalf test fatal | counted |
| `go-panics_and_aborts-first-06` | first | fatal | testing.T.FailNow test abort | counted |
| `go-panics_and_aborts-first-07` | first | fatal | testing.B.Fatal benchmark fatal | counted |
| `go-panics_and_aborts-first-08` | first | exit | syscall.Exit immediate exit | counted |
| `go-panics_and_aborts-first-09` | first | fatal | logrus.Fatalf fatal exit | counted |
| `go-panics_and_aborts-first-10` | first | return | returning error value | left alone |
| `go-panics_and_aborts-first-11` | first | catch | recover handling panic | left alone |
| `go-panics_and_aborts-first-12` | first | check | testify require conditional check | left alone |
| `go-panics_and_aborts-first-13` | first | logging | slog.Error message containing fatal | left alone |
| `go-panics_and_aborts-holdout-01` | holdout | panic | panic builtin call | counted |
| `go-panics_and_aborts-holdout-02` | holdout | exit | os.Exit call | counted |
| `go-panics_and_aborts-holdout-03` | holdout | exit | syscall.Exit call | counted |
| `go-panics_and_aborts-holdout-04` | holdout | fatal | log.Fatalf call | counted |
| `go-panics_and_aborts-holdout-05` | holdout | panic | log.Panicf call | counted |
| `go-panics_and_aborts-holdout-06` | holdout | fatal | testing.T.Fatalf call | counted |
| `go-panics_and_aborts-holdout-07` | holdout | fatal | testing.T.FailNow call | counted |
| `go-panics_and_aborts-holdout-08` | holdout | return | returning wrapped error | left alone |
| `go-panics_and_aborts-holdout-09` | holdout | log | non-fatal testing.T.Errorf | left alone |
| `go-panics_and_aborts-holdout-10` | holdout | recover | deferred panic recovery | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-panics_and_aborts-first-01` | first | throw | throw new exception statement | counted |
| `java-panics_and_aborts-first-02` | first | reraise | rethrow caught exception | counted |
| `java-panics_and_aborts-first-03` | first | exit | System.exit process exit | counted |
| `java-panics_and_aborts-first-04` | first | abort | Runtime.halt immediate abort | counted |
| `java-panics_and_aborts-first-05` | first | fatal | JUnit Assertions.fail test fatal | counted |
| `java-panics_and_aborts-first-06` | first | assert | assert conditional check | left alone |
| `java-panics_and_aborts-first-07` | first | check | Preconditions.checkArgument guard check | left alone |
| `java-panics_and_aborts-first-08` | first | logging | logger.fatal without ending execution | left alone |
| `java-panics_and_aborts-first-09` | first | catch | catch handling without rethrow | left alone |
| `java-panics_and_aborts-holdout-01` | holdout | throw | throw exception statement | counted |
| `java-panics_and_aborts-holdout-02` | holdout | fatal | JUnit Assertions.fail call | counted |
| `java-panics_and_aborts-holdout-03` | holdout | check | Preconditions.checkArgument check | left alone |
| `java-panics_and_aborts-holdout-04` | holdout | check | conditional assert statement | left alone |
| `java-panics_and_aborts-holdout-05` | holdout | handle | try-catch error handling | left alone |
| `java-panics_and_aborts-holdout-06` | holdout | log | logger fatal call | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-panics_and_aborts-first-01` | first | throw | throw error statement | counted |
| `javascript-panics_and_aborts-first-02` | first | reraise | rethrow in catch block | counted |
| `javascript-panics_and_aborts-first-03` | first | exit | process.exit process exit | counted |
| `javascript-panics_and_aborts-first-04` | first | abort | process.abort immediate abort | counted |
| `javascript-panics_and_aborts-first-05` | first | fatal | assert.fail unconditional failure | counted |
| `javascript-panics_and_aborts-first-06` | first | assert | assert.strictEqual conditional check | left alone |
| `javascript-panics_and_aborts-first-07` | first | logging | logger.fatal without ending execution | left alone |
| `javascript-panics_and_aborts-first-08` | first | return | returning error object | left alone |
| `javascript-panics_and_aborts-first-09` | first | catch | catching error without rethrowing | left alone |
| `javascript-panics_and_aborts-holdout-01` | holdout | throw | throw Error statement | counted |
| `javascript-panics_and_aborts-holdout-02` | holdout | exit | process.exit call | counted |
| `javascript-panics_and_aborts-holdout-03` | holdout | abort | process.abort call | counted |
| `javascript-panics_and_aborts-holdout-04` | holdout | fatal | assert.fail call | counted |
| `javascript-panics_and_aborts-holdout-05` | holdout | check | conditional assert.strictEqual | left alone |
| `javascript-panics_and_aborts-holdout-06` | holdout | log | logger fatal call | left alone |
| `javascript-panics_and_aborts-holdout-07` | holdout | handle | try-catch error handling | left alone |
| `javascript-panics_and_aborts-holdout-08` | holdout | return | returning Error value | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-panics_and_aborts-first-01` | first | throw | throw expression | counted |
| `kotlin-panics_and_aborts-first-02` | first | fatal | error stdlib call | counted |
| `kotlin-panics_and_aborts-first-03` | first | unreachable | TODO stdlib call | counted |
| `kotlin-panics_and_aborts-first-04` | first | exit | exitProcess stdlib call | counted |
| `kotlin-panics_and_aborts-first-05` | first | abort | Runtime halt call | counted |
| `kotlin-panics_and_aborts-first-06` | first | fatal | kotlin.test fail call | counted |
| `kotlin-panics_and_aborts-first-07` | first | precondition | require precondition check | left alone |
| `kotlin-panics_and_aborts-first-08` | first | precondition | check state assertion | left alone |
| `kotlin-panics_and_aborts-first-09` | first | catch | try-catch exception handler | left alone |
| `kotlin-panics_and_aborts-first-10` | first | return | returning Result.failure value | left alone |
| `kotlin-panics_and_aborts-holdout-01` | holdout | throw | throw exception expression | counted |
| `kotlin-panics_and_aborts-holdout-02` | holdout | fatal | stdlib error call | counted |
| `kotlin-panics_and_aborts-holdout-03` | holdout | unreachable | stdlib TODO marker | counted |
| `kotlin-panics_and_aborts-holdout-04` | holdout | fatal | JUnit Assertions.fail call | counted |
| `kotlin-panics_and_aborts-holdout-05` | holdout | check | require precondition check | left alone |
| `kotlin-panics_and_aborts-holdout-06` | holdout | return | return Result.failure | left alone |
| `kotlin-panics_and_aborts-holdout-07` | holdout | catch | catch block handling exception | left alone |
| `kotlin-panics_and_aborts-holdout-08` | holdout | log | logger fatal message | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-panics_and_aborts-first-01` | first | throw | throw statement | counted |
| `php-panics_and_aborts-first-02` | first | throw | PHP 8 throw expression | counted |
| `php-panics_and_aborts-first-03` | first | exit | exit language construct | counted |
| `php-panics_and_aborts-first-04` | first | abort | die language construct | counted |
| `php-panics_and_aborts-first-05` | first | fatal | trigger_error with E_USER_ERROR | counted |
| `php-panics_and_aborts-first-06` | first | fatal | PHPUnit fail call | counted |
| `php-panics_and_aborts-first-07` | first | abort | Laravel abort helper | counted |
| `php-panics_and_aborts-first-08` | first | assertion | conditional assert check | left alone |
| `php-panics_and_aborts-first-09` | first | catch | exception catch handler | left alone |
| `php-panics_and_aborts-first-10` | first | logging | error_log containing fatal | left alone |
| `php-panics_and_aborts-first-11` | first | warning | non-fatal trigger_error warning | left alone |
| `php-panics_and_aborts-holdout-01` | holdout | throw | throw exception statement | counted |
| `php-panics_and_aborts-holdout-02` | holdout | throw | null-coalesce throw expression | counted |
| `php-panics_and_aborts-holdout-03` | holdout | exit | exit language construct | counted |
| `php-panics_and_aborts-holdout-04` | holdout | fatal | trigger_error E_USER_ERROR | counted |
| `php-panics_and_aborts-holdout-05` | holdout | fatal | PHPUnit fail call | counted |
| `php-panics_and_aborts-holdout-06` | holdout | abort | Laravel abort helper | counted |
| `php-panics_and_aborts-holdout-07` | holdout | check | assert condition check | left alone |
| `php-panics_and_aborts-holdout-08` | holdout | catch | catch block handling exception | left alone |
| `php-panics_and_aborts-holdout-09` | holdout | log | error_log fatal message | left alone |
| `php-panics_and_aborts-holdout-10` | holdout | return | return error array | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-panics_and_aborts-first-01` | first | raise | raise exception instance | counted |
| `python-panics_and_aborts-first-02` | first | reraise | bare raise in except | counted |
| `python-panics_and_aborts-first-03` | first | exit | sys.exit process exit | counted |
| `python-panics_and_aborts-first-04` | first | exit | os._exit immediate exit | counted |
| `python-panics_and_aborts-first-05` | first | abort | os.abort process abort | counted |
| `python-panics_and_aborts-first-06` | first | unreachable | typing.assert_never unreachable marker | counted |
| `python-panics_and_aborts-first-07` | first | fatal | pytest.fail test fatal | counted |
| `python-panics_and_aborts-first-08` | first | abort | flask.abort request abort | counted |
| `python-panics_and_aborts-first-09` | first | assert | conditional assert check | left alone |
| `python-panics_and_aborts-first-10` | first | logging | logger.fatal without ending execution | left alone |
| `python-panics_and_aborts-first-11` | first | return | returning exception value | left alone |
| `python-panics_and_aborts-first-12` | first | catch | catching exception without reraising | left alone |
| `python-panics_and_aborts-holdout-01` | holdout | raise | raise exception statement | counted |
| `python-panics_and_aborts-holdout-02` | holdout | raise | bare re-raise in except | counted |
| `python-panics_and_aborts-holdout-03` | holdout | raise | chained raise from | counted |
| `python-panics_and_aborts-holdout-04` | holdout | exit | sys.exit call | counted |
| `python-panics_and_aborts-holdout-05` | holdout | exit | os._exit call | counted |
| `python-panics_and_aborts-holdout-06` | holdout | abort | os.abort call | counted |
| `python-panics_and_aborts-holdout-07` | holdout | unreachable | typing.assert_never call | counted |
| `python-panics_and_aborts-holdout-08` | holdout | fatal | pytest.fail call | counted |
| `python-panics_and_aborts-holdout-09` | holdout | check | conditional assert statement | left alone |
| `python-panics_and_aborts-holdout-10` | holdout | log | logging fatal call | left alone |
| `python-panics_and_aborts-holdout-11` | holdout | declare | exception class declaration | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-panics_and_aborts-first-01` | first | raise | Kernel raise call | counted |
| `ruby-panics_and_aborts-first-02` | first | reraise | bare raise in rescue | counted |
| `ruby-panics_and_aborts-first-03` | first | raise | Kernel fail call | counted |
| `ruby-panics_and_aborts-first-04` | first | abort | Kernel abort call | counted |
| `ruby-panics_and_aborts-first-05` | first | exit | Kernel exit call | counted |
| `ruby-panics_and_aborts-first-06` | first | exit | Kernel exit! immediate exit | counted |
| `ruby-panics_and_aborts-first-07` | first | throw | Kernel throw unwind call | counted |
| `ruby-panics_and_aborts-first-08` | first | fatal | Minitest flunk call | counted |
| `ruby-panics_and_aborts-first-09` | first | unreachable | Sorbet T.absurd marker | counted |
| `ruby-panics_and_aborts-first-10` | first | rescue | exception rescue handler | left alone |
| `ruby-panics_and_aborts-first-11` | first | return | returning error tuple | left alone |
| `ruby-panics_and_aborts-first-12` | first | logging | logger.fatal log call | left alone |
| `ruby-panics_and_aborts-first-13` | first | assertion | Minitest assert_equal check | left alone |
| `ruby-panics_and_aborts-holdout-01` | holdout | raise | Kernel raise exception | counted |
| `ruby-panics_and_aborts-holdout-02` | holdout | reraise | bare raise in rescue | counted |
| `ruby-panics_and_aborts-holdout-03` | holdout | abort | Kernel abort call | counted |
| `ruby-panics_and_aborts-holdout-04` | holdout | exit | Kernel exit call | counted |
| `ruby-panics_and_aborts-holdout-05` | holdout | exit | Kernel exit! immediate exit | counted |
| `ruby-panics_and_aborts-holdout-06` | holdout | throw | Kernel throw symbol | counted |
| `ruby-panics_and_aborts-holdout-07` | holdout | fatal | Minitest flunk call | counted |
| `ruby-panics_and_aborts-holdout-08` | holdout | unreachable | Sorbet T.absurd marker | counted |
| `ruby-panics_and_aborts-holdout-09` | holdout | check | Minitest assert_equal check | left alone |
| `ruby-panics_and_aborts-holdout-10` | holdout | rescue | rescue handling exception | left alone |
| `ruby-panics_and_aborts-holdout-11` | holdout | log | Logger fatal log call | left alone |
| `ruby-panics_and_aborts-holdout-12` | holdout | return | return error tuple | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-panics_and_aborts-first-01` | first | panic | panic macro | counted |
| `rust-panics_and_aborts-first-02` | first | unreachable | unreachable macro | counted |
| `rust-panics_and_aborts-first-03` | first | unreachable | unimplemented macro | counted |
| `rust-panics_and_aborts-first-04` | first | unreachable | todo macro | counted |
| `rust-panics_and_aborts-first-05` | first | exit | std::process::exit process exit | counted |
| `rust-panics_and_aborts-first-06` | first | abort | std::process::abort immediate abort | counted |
| `rust-panics_and_aborts-first-07` | first | panic | std::panic::panic_any call | counted |
| `rust-panics_and_aborts-first-08` | first | panic | std::panic::resume_unwind call | counted |
| `rust-panics_and_aborts-first-09` | first | assert | assert macro conditional check | left alone |
| `rust-panics_and_aborts-first-10` | first | return | returning Err value | left alone |
| `rust-panics_and_aborts-first-11` | first | catch | catch_unwind handling panic | left alone |
| `rust-panics_and_aborts-first-12` | first | logging | log::error message containing fatal | left alone |
| `rust-panics_and_aborts-holdout-01` | holdout | panic | panic macro | counted |
| `rust-panics_and_aborts-holdout-02` | holdout | unreachable | unreachable macro | counted |
| `rust-panics_and_aborts-holdout-03` | holdout | unreachable | unimplemented macro | counted |
| `rust-panics_and_aborts-holdout-04` | holdout | unreachable | todo macro | counted |
| `rust-panics_and_aborts-holdout-05` | holdout | exit | std::process::exit call | counted |
| `rust-panics_and_aborts-holdout-06` | holdout | panic | std::panic::panic_any call | counted |
| `rust-panics_and_aborts-holdout-07` | holdout | panic | std::panic::resume_unwind call | counted |
| `rust-panics_and_aborts-holdout-08` | holdout | check | conditional assert_eq macro | left alone |
| `rust-panics_and_aborts-holdout-09` | holdout | unwrap | Option.expect forced unwrap | left alone |
| `rust-panics_and_aborts-holdout-10` | holdout | handle | catch_unwind panic handler | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-panics_and_aborts-first-01` | first | throw | throw statement | counted |
| `swift-panics_and_aborts-first-02` | first | fatal | fatalError call | counted |
| `swift-panics_and_aborts-first-03` | first | unreachable | preconditionFailure call | counted |
| `swift-panics_and_aborts-first-04` | first | exit | exit process call | counted |
| `swift-panics_and_aborts-first-05` | first | abort | abort call | counted |
| `swift-panics_and_aborts-first-06` | first | precondition | conditional precondition check | left alone |
| `swift-panics_and_aborts-first-07` | first | assertion | conditional assert check | left alone |
| `swift-panics_and_aborts-first-08` | first | catch | do-catch error handler | left alone |
| `swift-panics_and_aborts-first-09` | first | return | returning Result failure | left alone |
| `swift-panics_and_aborts-holdout-01` | holdout | throw | throw error statement | counted |
| `swift-panics_and_aborts-holdout-02` | holdout | fatal | fatalError call | counted |
| `swift-panics_and_aborts-holdout-03` | holdout | fatal | preconditionFailure call | counted |
| `swift-panics_and_aborts-holdout-04` | holdout | abort | abort process call | counted |
| `swift-panics_and_aborts-holdout-05` | holdout | raise | NSException raise call | counted |
| `swift-panics_and_aborts-holdout-06` | holdout | check | precondition guard check | left alone |
| `swift-panics_and_aborts-holdout-07` | holdout | return | return Result.failure | left alone |
| `swift-panics_and_aborts-holdout-08` | holdout | catch | do-catch handling error | left alone |
| `swift-panics_and_aborts-holdout-09` | holdout | log | Logger critical fatal message | left alone |


693 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/panics_and_aborts.json`.
