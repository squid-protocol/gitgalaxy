<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `safety`

Child issue #12186 (epic #12170). Contract status `stated`; doc `docs/safety_rule_contract.md`.

> A site that handles or forestalls a runtime failure at the value level -- a guarded region's opener or its typed handler, a runtime assertion or validation call, a fallback or handled-absence form, an installed failure handler or watchdog, or a hardening instruction -- in a form an ordinary identifier, type annotation or constructor cannot match

Owner rulings:

- 2026-12-28 (#12170, PR #12413): the language's built-in runtime assertion is safety's in every language (C1): Rust `assert!` / `assert_eq!` / `assert_ne!`, Kotlin `assert(`, Swift `assert` / `precondition`; see test's ruling of the same day.
- 2026-12-29 (#12170): a COBOL statement's failure phrase (ON SIZE ERROR, INVALID KEY, AT END, ON OVERFLOW, ON EXCEPTION) handles that failure and is a site, beside branch; this overturns #2822's branch-only reading. The NOT forms are branch's alone.
- 2026-12-29 (#12170): SQL COALESCE / IFNULL / NULLIF is a fallback form and a site, beside branch, in every SQL dialect.

Group taxonomy: fixed 2026-12-27 by churn worker for #12186.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-27 | first | gemini-4-neon-high | 62/118 (52%) | - | 12329 |

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| acs | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V3 | 14 | 0 | 10 | 4 | 9 |
| clist | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cobol | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V3 | 14 | 0 | 10 | 4 | 8 |
| crystal | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V3 | 14 | 0 | 10 | 4 | 4 |
| css | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| dart | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| db2_sql | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| dockerfile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V3 | 13 | 0 | 9 | 4 | 3 |
| groovy | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hlasm | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| html | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V3 | 14 | 0 | 10 | 4 | 3 |
| javascript | 1 | V3 | 14 | 0 | 10 | 4 | 3 |
| jcl | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| julia | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V3 | 14 | 0 | 10 | 4 | 4 |
| livecode | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| m4 | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V3 | 14 | 0 | 10 | 4 | 5 |
| pli | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V3 | 13 | 0 | 9 | 4 | 5 |
| r | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| rexx | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V3 | 14 | 0 | 10 | 4 | 6 |
| rust | 1 | V3 | 14 | 0 | 10 | 4 | 5 |
| scala | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| scheme | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V3 | 14 | 0 | 10 | 4 | 3 |
| tcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| yacc | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zscript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| absence | . | 1 | 1 | 1 | . | 1 | 1 | 2 | . | 3 | 1 | 2 |
| annotation | . | . | 1 | . | 1 | . | . | . | . | . | 1 | . |
| assert | 1 | 2 | . | . | . | . | . | 1 | . | . | . | 1 |
| assertion | . | . | 1 | . | 1 | 1 | . | . | 1 | . | 1 | . |
| bounds | 1 | 1 | . | . | . | . | 1 | . | . | . | . | . |
| bypass | . | 1 | 2 | 1 | 1 | 1 | 2 | 2 | 1 | 1 | 2 | 1 |
| catchall | . | . | . | . | . | . | . | . | 1 | . | . | . |
| clamp | . | 1 | . | . | . | . | 1 | . | . | . | . | . |
| cleanup | 1 | . | . | 1 | . | . | . | . | . | . | . | 1 |
| comparison | . | . | . | . | . | 1 | . | . | . | . | . | . |
| concurrency | 1 | . | . | 1 | . | . | . | . | . | . | . | . |
| ctor | . | . | . | . | . | . | . | . | . | 1 | . | . |
| fallback | . | 1 | 1 | . | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 |
| guard | 1 | . | 1 | 2 | 1 | 1 | 1 | . | 1 | 1 | 1 | 1 |
| handler | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 2 | 1 | 2 | 2 | 2 |
| hardening | 2 | . | 1 | 1 | 2 | 1 | . | 2 | 1 | 1 | 2 | . |
| overflow | 1 | . | . | . | . | . | . | . | . | . | . | 1 |
| panic | 1 | 1 | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 | 1 | 1 |
| reflection | . | . | . | . | . | . | . | . | 1 | . | . | . |
| safecast | . | 1 | . | . | . | . | 1 | . | . | . | . | 1 |
| string | 1 | . | . | . | . | . | . | . | . | . | . | . |
| test | . | 1 | . | . | 1 | 1 | 1 | 1 | . | 1 | . | 1 |
| type | . | 1 | . | . | . | . | 1 | . | . | . | . | . |
| validate | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| validation | . | . | 3 | 2 | 3 | 2 | . | . | 3 | . | 2 | . |
| watchdog | 1 | . | 1 | 1 | . | 1 | 1 | 1 | 2 | 1 | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-safety-first-01` | first | guard | setjmp recovery point | missed |
| `c-safety-first-02` | first | assert | assert runtime check | counted |
| `c-safety-first-03` | first | overflow | builtin checked multiply overflow | missed |
| `c-safety-first-04` | first | handler | sigaction fault signal handler | missed |
| `c-safety-first-05` | first | watchdog | POSIX alarm watchdog timer | missed |
| `c-safety-first-06` | first | hardening | explicit_bzero secret zeroization | missed |
| `c-safety-first-07` | first | hardening | mprotect guard page hardening | missed |
| `c-safety-first-08` | first | bounds | memcpy_s bounds-checked copy | missed |
| `c-safety-first-09` | first | handler | set_constraint_handler_s failure handler | missed |
| `c-safety-first-10` | first | validate | GLib g_return_val_if_fail guard | missed |
| `c-safety-first-11` | first | panic | abort immediate termination | left alone |
| `c-safety-first-12` | first | cleanup | free memory release | left alone |
| `c-safety-first-13` | first | concurrency | pthread_once initializer | left alone |
| `c-safety-first-14` | first | string | safety words inside string literal | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-safety-first-01` | first | handler | try block with typed catch | counted |
| `cpp-safety-first-02` | first | assert | cassert runtime assertion | counted |
| `cpp-safety-first-03` | first | clamp | std::clamp range clamping | missed |
| `cpp-safety-first-04` | first | validate | std::in_range integer bounds check | missed |
| `cpp-safety-first-05` | first | safecast | dynamic_cast checked downcast | missed |
| `cpp-safety-first-06` | first | fallback | optional value_or fallback | counted |
| `cpp-safety-first-07` | first | absence | std::get_if variant check | missed |
| `cpp-safety-first-08` | first | handler | std::set_terminate failure handler | missed |
| `cpp-safety-first-09` | first | bounds | container at bounds-checked access | missed |
| `cpp-safety-first-10` | first | assert | Abseil ABSL_CHECK runtime check | missed |
| `cpp-safety-first-11` | first | type | std::optional variable declaration | false hit |
| `cpp-safety-first-12` | first | bypass | reinterpret_cast unchecked cast | left alone |
| `cpp-safety-first-13` | first | panic | throw std::invalid_argument | left alone |
| `cpp-safety-first-14` | first | test | GoogleTest EXPECT_EQ assertion | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-safety-first-01` | first | guard | try with typed catch handler | counted |
| `csharp-safety-first-02` | first | absence | null-conditional member access | counted |
| `csharp-safety-first-03` | first | fallback | null-coalescing operator | counted |
| `csharp-safety-first-04` | first | hardening | checked arithmetic overflow guard | counted |
| `csharp-safety-first-05` | first | validation | is type pattern guard | counted |
| `csharp-safety-first-06` | first | assertion | Debug.Assert invariant check | counted |
| `csharp-safety-first-07` | first | validation | ArgumentNullException.ThrowIfNull guard | counted |
| `csharp-safety-first-08` | first | validation | int.TryParse fallible parse | missed |
| `csharp-safety-first-09` | first | handler | AppDomain UnhandledException handler | missed |
| `csharp-safety-first-10` | first | watchdog | CancellationTokenSource.CancelAfter watchdog | missed |
| `csharp-safety-first-11` | first | bypass | null-forgiving operator | left alone |
| `csharp-safety-first-12` | first | bypass | unsafe pointer block | left alone |
| `csharp-safety-first-13` | first | panic | throw exception statement | false hit |
| `csharp-safety-first-14` | first | annotation | nullable type annotation | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-safety-first-01` | first | guard | if err != nil guard | counted |
| `go-safety-first-02` | first | handler | recover panic handler | counted |
| `go-safety-first-03` | first | guard | errors.Is sentinel match | counted |
| `go-safety-first-04` | first | handler | errors.As typed error match | counted |
| `go-safety-first-05` | first | validation | comma-ok type assertion | counted |
| `go-safety-first-06` | first | absence | comma-ok map lookup | counted |
| `go-safety-first-07` | first | watchdog | context.WithTimeout deadline | missed |
| `go-safety-first-08` | first | validation | math.IsNaN float check | missed |
| `go-safety-first-09` | first | hardening | http.MaxBytesReader body cap | missed |
| `go-safety-first-10` | first | cleanup | defer resource close | left alone |
| `go-safety-first-11` | first | concurrency | sync.Once execution guard | left alone |
| `go-safety-first-12` | first | bypass | ignored error blank assignment | left alone |
| `go-safety-first-13` | first | panic | returning new formatted error | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-safety-first-01` | first | guard | try with typed catch handler | counted |
| `java-safety-first-02` | first | assertion | assert statement | counted |
| `java-safety-first-03` | first | validation | Objects.requireNonNull guard | counted |
| `java-safety-first-04` | first | validation | Objects.checkIndex bounds check | counted |
| `java-safety-first-05` | first | fallback | Optional.orElse fallback | counted |
| `java-safety-first-06` | first | handler | Thread uncaught exception handler | counted |
| `java-safety-first-07` | first | handler | CompletableFuture.exceptionally recovery | missed |
| `java-safety-first-08` | first | hardening | Math.addExact overflow guard | missed |
| `java-safety-first-09` | first | hardening | Collections.unmodifiableList hardening | missed |
| `java-safety-first-10` | first | validation | Guava Preconditions.checkArgument | counted |
| `java-safety-first-11` | first | annotation | Optional generic variable declaration | left alone |
| `java-safety-first-12` | first | panic | throw exception statement | left alone |
| `java-safety-first-13` | first | bypass | SuppressWarnings unchecked cast | left alone |
| `java-safety-first-14` | first | test | JUnit assertEquals check | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-safety-first-01` | first | guard | try catch block | counted |
| `javascript-safety-first-02` | first | absence | optional chaining operator | counted |
| `javascript-safety-first-03` | first | fallback | nullish coalescing operator | counted |
| `javascript-safety-first-04` | first | assertion | console.assert runtime check | counted |
| `javascript-safety-first-05` | first | validation | Number.isFinite numeric check | counted |
| `javascript-safety-first-06` | first | handler | Promise catch handler | counted |
| `javascript-safety-first-07` | first | handler | process uncaughtException handler | counted |
| `javascript-safety-first-08` | first | watchdog | AbortSignal.timeout watchdog | missed |
| `javascript-safety-first-09` | first | hardening | Object.freeze immutability hardening | missed |
| `javascript-safety-first-10` | first | validation | Zod safeParse validation | missed |
| `javascript-safety-first-11` | first | comparison | typeof and strict equality | left alone |
| `javascript-safety-first-12` | first | test | assert.equal test assertion | left alone |
| `javascript-safety-first-13` | first | panic | throw error statement | left alone |
| `javascript-safety-first-14` | first | bypass | disabled TLS verification | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-safety-first-01` | first | handler | try block with typed catch | counted |
| `kotlin-safety-first-02` | first | guard | runCatching guarded block | counted |
| `kotlin-safety-first-03` | first | validate | require precondition validation | counted |
| `kotlin-safety-first-04` | first | clamp | coerceIn range clamping | missed |
| `kotlin-safety-first-05` | first | absence | safe call operator | counted |
| `kotlin-safety-first-06` | first | fallback | elvis fallback operator | counted |
| `kotlin-safety-first-07` | first | safecast | as? safe cast operator | counted |
| `kotlin-safety-first-08` | first | bounds | getOrNull bounds-safe access | missed |
| `kotlin-safety-first-09` | first | handler | default uncaught exception handler | missed |
| `kotlin-safety-first-10` | first | watchdog | kotlinx.coroutines withTimeout watchdog | missed |
| `kotlin-safety-first-11` | first | bypass | forced non-null unwrap !! | left alone |
| `kotlin-safety-first-12` | first | type | nullable type annotation | left alone |
| `kotlin-safety-first-13` | first | bypass | unchecked as cast | left alone |
| `kotlin-safety-first-14` | first | test | JUnit assertEquals assertion | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-safety-first-01` | first | handler | try block with typed catch | counted |
| `php-safety-first-02` | first | assert | assert runtime assertion | counted |
| `php-safety-first-03` | first | validate | filter_var input validation | missed |
| `php-safety-first-04` | first | fallback | null coalescing operator | counted |
| `php-safety-first-05` | first | absence | nullsafe operator | counted |
| `php-safety-first-06` | first | absence | isset presence guard | counted |
| `php-safety-first-07` | first | handler | set_exception_handler global handler | missed |
| `php-safety-first-08` | first | watchdog | set_time_limit execution watchdog | missed |
| `php-safety-first-09` | first | hardening | hash_equals constant-time check | missed |
| `php-safety-first-10` | first | hardening | sodium_memzero secret zeroization | missed |
| `php-safety-first-11` | first | bypass | error suppression operator | left alone |
| `php-safety-first-12` | first | panic | throw InvalidArgumentException | left alone |
| `php-safety-first-13` | first | test | PHPUnit assertSame assertion | left alone |
| `php-safety-first-14` | first | bypass | disabled SSL peer verification | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-safety-first-01` | first | guard | try with typed except handler | counted |
| `python-safety-first-02` | first | assertion | assert statement | counted |
| `python-safety-first-03` | first | validation | isinstance runtime type check | counted |
| `python-safety-first-04` | first | validation | math.isfinite numeric check | missed |
| `python-safety-first-05` | first | handler | sys.excepthook failure handler | missed |
| `python-safety-first-06` | first | watchdog | faulthandler crash handler | counted |
| `python-safety-first-07` | first | watchdog | signal.alarm watchdog timer | counted |
| `python-safety-first-08` | first | hardening | sys.setrecursionlimit stack guard | missed |
| `python-safety-first-09` | first | validation | Pydantic model_validate call | missed |
| `python-safety-first-10` | first | catchall | catch-all except Exception | false hit |
| `python-safety-first-11` | first | reflection | getattr reflection lookup | left alone |
| `python-safety-first-12` | first | panic | raise exception statement | left alone |
| `python-safety-first-13` | first | bypass | warnings.filterwarnings suppression | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-safety-first-01` | first | handler | begin with typed rescue | counted |
| `ruby-safety-first-02` | first | guard | Kernel#catch guarded block | counted |
| `ruby-safety-first-03` | first | absence | safe navigation operator | counted |
| `ruby-safety-first-04` | first | fallback | Hash#fetch default fallback | counted |
| `ruby-safety-first-05` | first | absence | Hash#dig safe nested lookup | missed |
| `ruby-safety-first-06` | first | validate | Kernel#Integer safe parsing | missed |
| `ruby-safety-first-07` | first | absence | defined? existence guard | missed |
| `ruby-safety-first-08` | first | watchdog | Timeout.timeout execution watchdog | missed |
| `ruby-safety-first-09` | first | handler | Signal.trap failure handler | missed |
| `ruby-safety-first-10` | first | hardening | OpenSSL constant-time comparison | missed |
| `ruby-safety-first-11` | first | panic | raise ArgumentError | left alone |
| `ruby-safety-first-12` | first | bypass | disabled TLS certificate verification | left alone |
| `ruby-safety-first-13` | first | test | Minitest assert_equal assertion | left alone |
| `ruby-safety-first-14` | first | ctor | RuntimeError exception constructor | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-safety-first-01` | first | fallback | unwrap_or fallback | counted |
| `rust-safety-first-02` | first | absence | if let Some presence guard | counted |
| `rust-safety-first-03` | first | handler | match Ok and Err handler | missed |
| `rust-safety-first-04` | first | assertion | assert! runtime invariant | counted |
| `rust-safety-first-05` | first | guard | panic::catch_unwind boundary | counted |
| `rust-safety-first-06` | first | handler | panic::set_hook failure handler | counted |
| `rust-safety-first-07` | first | hardening | checked_add overflow guard | missed |
| `rust-safety-first-08` | first | hardening | saturating_sub underflow clamp | missed |
| `rust-safety-first-09` | first | validation | TryFrom fallible conversion | missed |
| `rust-safety-first-10` | first | validation | is_finite float validation | missed |
| `rust-safety-first-11` | first | bypass | forced expect unwrap | left alone |
| `rust-safety-first-12` | first | bypass | unsafe block | left alone |
| `rust-safety-first-13` | first | panic | panic! abort macro | left alone |
| `rust-safety-first-14` | first | annotation | Result type annotation | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-safety-first-01` | first | handler | do-catch typed error handler | counted |
| `swift-safety-first-02` | first | validate | precondition runtime check | counted |
| `swift-safety-first-03` | first | assert | assert debug runtime check | counted |
| `swift-safety-first-04` | first | guard | guard let optional binding | counted |
| `swift-safety-first-05` | first | absence | optional chaining operator | missed |
| `swift-safety-first-06` | first | fallback | nil-coalescing operator | counted |
| `swift-safety-first-07` | first | absence | optional try? error conversion | counted |
| `swift-safety-first-08` | first | safecast | as? conditional downcast | counted |
| `swift-safety-first-09` | first | overflow | multipliedReportingOverflow arithmetic check | missed |
| `swift-safety-first-10` | first | handler | NSSetUncaughtExceptionHandler failure handler | missed |
| `swift-safety-first-11` | first | bypass | forced unwrap operator ! | left alone |
| `swift-safety-first-12` | first | cleanup | defer resource cleanup block | left alone |
| `swift-safety-first-13` | first | panic | fatalError unconditional trap | left alone |
| `swift-safety-first-14` | first | test | XCTAssertEqual test assertion | left alone |

