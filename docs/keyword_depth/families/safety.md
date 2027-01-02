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
| 2026-12-29 | hidden | claude-opus | 13/18 (72%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 261/343 (76%) | 144/343 (41%) | 12484 |
| 2026-12-30 | hidden | gemini-4-neon-high | 42/50 (84%) | 30/50 (60%) | 12611 |
| 2026-12-30 | hidden | gemini-4-neon-high | 47/57 (82%) | 27/57 (47%) | 12640 |
| 2027-01-01 | hidden | gemini-4-neon-high | 6/10 (60%) | 5/10 (50%) | 12781 |
| 2027-01-01 | hidden | claude-sonnet | 17/30 (56%) | 3/30 (10%) | 12879 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| acs | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V4~ | 5/7 | 0/4 | 12 | 11 | 15 | 8 | 4 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 7/10 | 0/4 | 12 | 14 | 18 | 8 | 4 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 6/9 | 0/4 | 32 | 31 | 39 | 24 | 9 |
| clist | 2 | V4~ | 3/4 | 0/3 | 11 | 7 | 11 | 7 | 4 |
| cobol | 2 | V4~ | 9/10 | 0/4 | 28 | 27 | 39 | 16 | 4 |
| cpp | 1 | V4 | 9/10 | 1/4 | 32 | 32 | 39 | 25 | 13 |
| crystal | 3 | V4~ | 7/9 | 0/4 | 12 | 13 | 17 | 8 | 5 |
| csharp | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| css | 3 | V4~ | 2/2 | 0/4 | 7 | 6 | 5 | 8 | 0 |
| dart | 3 | V4~ | 8/9 | 0/4 | 12 | 13 | 17 | 8 | 1 |
| db2_sql | 2 | V4~ | 2/8 | 0/4 | 12 | 12 | 16 | 8 | 7 |
| dockerfile | 3 | V4~ | 6/8 | 0/3 | 12 | 11 | 16 | 7 | 4 |
| elixir | 3 | V4~ | 5/6 | 0/4 | 14 | 10 | 16 | 8 | 1 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 6/8 | 0/4 | 14 | 12 | 18 | 8 | 2 |
| fortran | 3 | V4~ | 5/8 | 2/4 | 12 | 12 | 16 | 8 | 9 |
| fsharp | 3 | V4~ | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| go | 1 | V4 | 7/10 | 0/4 | 13 | 14 | 19 | 8 | 4 |
| groovy | 3 | V4~ | 6/9 | 0/4 | 12 | 13 | 17 | 8 | 3 |
| haskell | 3 | V4~ | 4/9 | 0/4 | 13 | 13 | 18 | 8 | 7 |
| hcl | 3 | V4~ | 6/7 | 0/4 | 13 | 11 | 16 | 8 | 2 |
| hlasm | 2 | V4~ | 7/10 | 0/3 | 14 | 13 | 20 | 7 | 6 |
| html | 3 | V4~ | 5/6 | 0/3 | 14 | 9 | 16 | 7 | 3 |
| java | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 2 |
| javascript | 1 | V4 | 6/10 | 0/4 | 14 | 14 | 18 | 10 | 4 |
| jcl | 2 | V4~ | 4/8 | 0/4 | 27 | 24 | 36 | 15 | 14 |
| julia | 3 | V4~ | 7/8 | 0/4 | 13 | 12 | 17 | 8 | 1 |
| kotlin | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| livecode | 3 | V4~ | 4/6 | 0/4 | 11 | 10 | 13 | 8 | 2 |
| lua | 3 | V4~ | 3/7 | 0/3 | 8 | 10 | 11 | 7 | 4 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 4/7 | 0/4 | 12 | 11 | 15 | 8 | 6 |
| matlab | 3 | V4~ | 6/7 | 0/3 | 13 | 10 | 16 | 7 | 1 |
| nim | 3 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| objective-c | 3 | V4~ | 7/8 | 0/4 | 12 | 12 | 16 | 8 | 2 |
| ocaml | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 1 |
| perl | 3 | V4~ | 8/9 | 0/3 | 14 | 12 | 19 | 7 | 1 |
| php | 1 | V4 | 7/9 | 1/4 | 14 | 13 | 19 | 8 | 5 |
| pli | 2 | V4~ | 9/10 | 0/3 | 14 | 13 | 20 | 7 | 1 |
| postgresql | 3 | V4~ | 8/8 | 0/4 | 13 | 12 | 17 | 8 | 0 |
| powershell | 3 | V4~ | 5/9 | 0/4 | 14 | 13 | 19 | 8 | 4 |
| python | 1 | V4 | 7/10 | 1/4 | 13 | 14 | 19 | 8 | 5 |
| r | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| rexx | 2 | V4~ | 4/8 | 0/2 | 13 | 10 | 17 | 6 | 9 |
| ruby | 1 | V4 | 6/9 | 1/4 | 14 | 13 | 19 | 8 | 7 |
| rust | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| scala | 3 | V4~ | 8/9 | 0/3 | 12 | 12 | 17 | 7 | 1 |
| scheme | 3 | V4~ | 4/9 | 0/4 | 12 | 13 | 17 | 8 | 9 |
| shell | 3 | V4~ | 3/6 | 0/3 | 12 | 9 | 14 | 7 | 5 |
| solidity | 3 | V4~ | 4/5 | 0/3 | 12 | 8 | 13 | 7 | 1 |
| sqlite | 3 | V4~ | 8/8 | 0/3 | 14 | 11 | 18 | 7 | 0 |
| swift | 1 | V4 | 9/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| tcl | 3 | V4~ | 8/10 | 0/4 | 12 | 14 | 18 | 8 | 3 |
| typescript | 3 | V4~ | 9/10 | 0/3 | 13 | 13 | 19 | 7 | 1 |
| yacc | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V4~ | 5/7 | 0/4 | 13 | 11 | 16 | 8 | 3 |
| zig | 3 | V4~ | 7/8 | 0/3 | 12 | 11 | 16 | 7 | 1 |
| zscript | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| abort | 1 | . | . | . | . | 1 | 1 | . | . | . | . | 1 |
| absence | . | 1 | 1 | 1 | . | 2 | 1 | 2 | . | 3 | 1 | 2 |
| annotation | . | . | 1 | . | 1 | . | . | . | . | . | 1 | . |
| assert | 2 | 3 | . | . | . | . | 1 | 2 | . | . | . | 2 |
| assertion | 36 | 36 | 2 | . | 2 | 1 | . | . | 2 | . | 3 | . |
| binding | . | . | . | . | . | . | . | . | . | . | . | 1 |
| bounds | 2 | 2 | . | . | . | . | 1 | . | . | . | . | . |
| bypass | . | 2 | 4 | 2 | 2 | 1 | 3 | 3 | 1 | 1 | 4 | 2 |
| cast | . | 1 | . | . | . | . | 1 | . | . | . | . | 1 |
| catch | . | . | . | . | . | . | . | . | . | . | . | 1 |
| catchall | . | . | . | . | . | . | . | . | 2 | . | . | . |
| clamp | . | 2 | . | . | . | . | 2 | . | . | 1 | . | . |
| cleanup | 2 | . | . | 2 | . | . | . | 1 | . | 1 | . | 2 |
| coalesce | . | . | . | . | . | . | 1 | 1 | . | . | . | 1 |
| comparison | . | . | . | . | . | 2 | . | . | . | . | . | . |
| concurrency | 2 | . | . | 2 | . | . | . | . | . | . | . | . |
| constructor | . | . | . | . | . | 1 | . | . | . | 1 | . | . |
| ctor | . | . | . | . | . | . | . | . | . | 1 | . | . |
| default | . | . | . | . | . | . | . | . | . | 1 | . | . |
| dig | . | . | . | . | . | . | . | . | . | 1 | . | . |
| fallback | . | 2 | 5 | 1 | 3 | 2 | 2 | 1 | 1 | 2 | 3 | 1 |
| guard | 2 | 1 | 2 | 4 | 2 | 3 | 2 | 1 | 2 | 1 | 3 | 2 |
| handler | 3 | 3 | 2 | 2 | 3 | 3 | 3 | 3 | 2 | 3 | 3 | 2 |
| harden | 1 | . | . | . | . | . | . | 1 | . | 1 | . | . |
| hardening | 2 | . | 3 | 4 | 4 | 3 | . | 2 | 3 | 1 | 4 | . |
| identifier | . | . | . | . | 1 | . | . | . | . | . | . | . |
| narrow | . | 1 | . | . | . | . | . | . | . | . | . | . |
| nullsafe | . | . | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| optional | . | 1 | . | . | . | . | . | . | . | . | . | . |
| optionaltry | . | . | . | . | . | . | . | . | . | . | . | 1 |
| overflow | 2 | . | . | . | . | . | . | . | . | . | . | 2 |
| panic | 1 | 1 | 1 | 2 | 1 | 1 | . | 1 | 2 | 1 | 2 | 1 |
| precondition | 1 | . | . | . | . | . | 1 | . | . | . | . | 1 |
| presence | . | . | . | . | . | . | . | 1 | . | . | . | . |
| raise | . | . | . | . | . | . | . | . | . | 1 | . | . |
| reflection | . | . | . | . | . | . | . | . | 2 | . | . | . |
| rescue | . | . | . | . | . | . | . | . | . | 1 | . | . |
| result | . | . | . | . | . | . | 1 | . | . | . | . | . |
| safecast | . | 1 | . | . | . | . | 1 | . | . | . | . | 1 |
| string | 2 | . | . | . | . | . | . | . | . | . | . | . |
| test | . | 2 | 1 | . | 2 | 2 | 2 | 2 | 1 | 2 | . | 2 |
| throw | . | 1 | 1 | . | 1 | . | . | 1 | . | . | . | . |
| type | . | 2 | . | . | . | . | 2 | . | . | . | 1 | . |
| validate | 2 | 2 | . | . | . | . | 1 | 2 | . | 1 | . | 1 |
| validation | . | . | 4 | 6 | 6 | 3 | . | . | 6 | . | 3 | . |
| watchdog | 2 | . | 1 | 1 | . | 3 | 1 | 2 | 3 | 2 | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-safety-first-01` | first | guard | setjmp recovery point | counted |
| `c-safety-first-02` | first | assert | assert runtime check | counted |
| `c-safety-first-03` | first | overflow | builtin checked multiply overflow | counted |
| `c-safety-first-04` | first | handler | sigaction fault signal handler | missed |
| `c-safety-first-05` | first | watchdog | POSIX alarm watchdog timer | missed |
| `c-safety-first-06` | first | hardening | explicit_bzero secret zeroization | counted |
| `c-safety-first-07` | first | hardening | mprotect guard page hardening | counted |
| `c-safety-first-08` | first | bounds | memcpy_s bounds-checked copy | counted |
| `c-safety-first-09` | first | handler | set_constraint_handler_s failure handler | counted |
| `c-safety-first-10` | first | validate | GLib g_return_val_if_fail guard | counted |
| `c-safety-first-11` | first | panic | abort immediate termination | left alone |
| `c-safety-first-12` | first | cleanup | free memory release | left alone |
| `c-safety-first-13` | first | concurrency | pthread_once initializer | left alone |
| `c-safety-first-14` | first | string | safety words inside string literal | left alone |
| `c-safety-holdout-01` | holdout | assert | runtime assert macro | counted |
| `c-safety-holdout-02` | holdout | guard | setjmp recovery point | counted |
| `c-safety-holdout-03` | holdout | handler | signal fault handler | missed |
| `c-safety-holdout-04` | holdout | watchdog | alarm watchdog timer | missed |
| `c-safety-holdout-05` | holdout | overflow | checked overflow builtin | counted |
| `c-safety-holdout-06` | holdout | harden | explicit_bzero secret wipe | counted |
| `c-safety-holdout-07` | holdout | bounds | overflow-safe reallocarray | missed |
| `c-safety-holdout-08` | holdout | validate | floating-point isfinite check | counted |
| `c-safety-holdout-09` | holdout | precondition | GLib precondition guard | counted |
| `c-safety-holdout-10` | holdout | abort | unconditional abort call | left alone |
| `c-safety-holdout-11` | holdout | cleanup | memory deallocation | left alone |
| `c-safety-holdout-12` | holdout | concurrency | pthread_once initializer | left alone |
| `c-safety-holdout-13` | holdout | string | safety words in string literal | left alone |
| `c-safety-first-15` | first | assertion | kernel BUG_ON | counted |
| `c-safety-first-16` | first | assertion | kernel WARN_ON in if | counted |
| `c-safety-first-17` | first | assertion | FreeRTOS configASSERT | counted |
| `c-safety-first-18` | first | assertion | PostgreSQL Assert | counted |
| `c-safety-first-19` | first | assertion | GLib precondition return | counted |
| `c-safety-first-20` | first | assertion | compile-time BUILD_BUG_ON | counted |
| `c-safety-first-21` | first | assertion | STM32 assert_param | counted |
| `c-safety-first-22` | first | assertion | libuv-style CHECK macro | missed |
| `c-safety-first-23` | first | assertion | SDL_assert | counted |
| `c-safety-first-24` | first | assertion | prefixed with message | counted |
| `c-safety-first-25` | first | assertion | macro definition | left alone |
| `c-safety-first-26` | first | assertion | prototype | left alone |
| `c-safety-first-27` | first | assertion | installs handler | left alone |
| `c-safety-first-28` | first | assertion | drives reset line | left alone |
| `c-safety-first-29` | first | assertion | Unity test assertion | left alone |
| `c-safety-first-30` | first | assertion | name in string | left alone |
| `c-safety-first-31` | first | assertion | reads counter | left alone |
| `c-safety-first-32` | first | assertion | unreachable report | left alone |
| `c-safety-holdout-14` | holdout | assertion | SQLite testcase-free NEVER-style assert | missed |
| `c-safety-holdout-15` | holdout | assertion | Redis serverAssert | counted |
| `c-safety-holdout-16` | holdout | assertion | Redis serverAssertWithInfo | counted |
| `c-safety-holdout-17` | holdout | assertion | FFmpeg av_assert0 | counted |
| `c-safety-holdout-18` | holdout | assertion | Zephyr __ASSERT | counted |
| `c-safety-holdout-19` | holdout | assertion | Linux lockdep | counted |
| `c-safety-holdout-20` | holdout | assertion | nginx-like PANIC check | missed |
| `c-safety-holdout-21` | holdout | assertion | compile-time suffix | counted |
| `c-safety-holdout-22` | holdout | assertion | game engine mixed case | counted |
| `c-safety-holdout-23` | holdout | assertion | firmware ESP_ERROR_CHECK | missed |
| `c-safety-holdout-24` | holdout | assertion | function definition | left alone |
| `c-safety-holdout-25` | holdout | assertion | drives chip select | left alone |
| `c-safety-holdout-26` | holdout | assertion | cmocka | left alone |
| `c-safety-holdout-27` | holdout | assertion | Check framework | left alone |
| `c-safety-holdout-28` | holdout | assertion | reads setting | left alone |
| `c-safety-holdout-29` | holdout | assertion | deasserts reset | left alone |
| `c-safety-holdout-30` | holdout | assertion | name in comment | left alone |
| `c-safety-holdout-31` | holdout | assertion | registers hook | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-safety-first-01` | first | handler | try block with typed catch | counted |
| `cpp-safety-first-02` | first | assert | cassert runtime assertion | counted |
| `cpp-safety-first-03` | first | clamp | std::clamp range clamping | counted |
| `cpp-safety-first-04` | first | validate | std::in_range integer bounds check | counted |
| `cpp-safety-first-05` | first | safecast | dynamic_cast checked downcast | counted |
| `cpp-safety-first-06` | first | fallback | optional value_or fallback | counted |
| `cpp-safety-first-07` | first | absence | std::get_if variant check | counted |
| `cpp-safety-first-08` | first | handler | std::set_terminate failure handler | counted |
| `cpp-safety-first-09` | first | bounds | container at bounds-checked access | counted |
| `cpp-safety-first-10` | first | assert | Abseil ABSL_CHECK runtime check | counted |
| `cpp-safety-first-11` | first | type | std::optional variable declaration | false hit |
| `cpp-safety-first-12` | first | bypass | reinterpret_cast unchecked cast | left alone |
| `cpp-safety-first-13` | first | panic | throw std::invalid_argument | left alone |
| `cpp-safety-first-14` | first | test | GoogleTest EXPECT_EQ assertion | left alone |
| `cpp-safety-holdout-01` | holdout | guard | try-catch typed handler | counted |
| `cpp-safety-holdout-02` | holdout | assert | runtime assert macro | counted |
| `cpp-safety-holdout-03` | holdout | cast | checked dynamic_cast | counted |
| `cpp-safety-holdout-04` | holdout | fallback | optional value_or fallback | counted |
| `cpp-safety-holdout-05` | holdout | optional | variant get_if check | counted |
| `cpp-safety-holdout-06` | holdout | bounds | bounds-checked at access | counted |
| `cpp-safety-holdout-07` | holdout | handler | terminate failure handler | counted |
| `cpp-safety-holdout-08` | holdout | clamp | range clamping with clamp | counted |
| `cpp-safety-holdout-09` | holdout | validate | floating-point isfinite check | counted |
| `cpp-safety-holdout-10` | holdout | narrow | GSL checked narrowing conversion | missed |
| `cpp-safety-holdout-11` | holdout | type | optional variable declaration | false hit |
| `cpp-safety-holdout-12` | holdout | throw | throwing an exception | left alone |
| `cpp-safety-holdout-13` | holdout | bypass | unchecked reinterpret_cast | left alone |
| `cpp-safety-holdout-14` | holdout | test | GoogleTest expectation macro | left alone |
| `cpp-safety-first-15` | first | assertion | Chromium CHECK | left alone (ruled: bare `CHECK(` is a test framework's (#12186 V4)) |
| `cpp-safety-first-16` | first | assertion | Chromium DCHECK_EQ | counted |
| `cpp-safety-first-17` | first | assertion | Unreal check | missed |
| `cpp-safety-first-18` | first | assertion | Unreal checkf with message | missed |
| `cpp-safety-first-19` | first | assertion | Unreal ensureMsgf | missed |
| `cpp-safety-first-20` | first | assertion | Bitcoin-style Assume | missed |
| `cpp-safety-first-21` | first | assertion | LLVM-style lower-case macro | counted |
| `cpp-safety-first-22` | first | assertion | Boost BOOST_ASSERT_MSG | counted |
| `cpp-safety-first-23` | first | assertion | compile-time mozilla | counted |
| `cpp-safety-first-24` | first | assertion | release assert | counted |
| `cpp-safety-first-25` | first | assertion | macro definition | left alone |
| `cpp-safety-first-26` | first | assertion | GoogleTest | left alone |
| `cpp-safety-first-27` | first | assertion | method on object | left alone |
| `cpp-safety-first-28` | first | assertion | cast with assert in name | left alone |
| `cpp-safety-first-29` | first | assertion | sets handler | left alone |
| `cpp-safety-first-30` | first | assertion | name in comment | left alone |
| `cpp-safety-first-31` | first | assertion | container insert | left alone |
| `cpp-safety-first-32` | first | assertion | not reached report | left alone |
| `cpp-safety-holdout-15` | holdout | assertion | glog CHECK_NOTNULL | counted |
| `cpp-safety-holdout-16` | holdout | assertion | Abseil ABSL_RAW_CHECK | counted |
| `cpp-safety-holdout-17` | holdout | assertion | V8 CHECK_LT | missed |
| `cpp-safety-holdout-18` | holdout | assertion | PyTorch TORCH_CHECK | missed |
| `cpp-safety-holdout-19` | holdout | assertion | TensorFlow OP_REQUIRES | missed |
| `cpp-safety-holdout-20` | holdout | assertion | Godot ERR_FAIL_COND | missed |
| `cpp-safety-holdout-21` | holdout | assertion | JUCE jassert | missed |
| `cpp-safety-holdout-22` | holdout | assertion | WebKit RELEASE_ASSERT | counted |
| `cpp-safety-holdout-23` | holdout | assertion | ClickHouse chassert | missed |
| `cpp-safety-holdout-24` | holdout | assertion | Eigen eigen_assert | counted |
| `cpp-safety-holdout-25` | holdout | assertion | prototype | left alone |
| `cpp-safety-holdout-26` | holdout | assertion | Catch2 | left alone |
| `cpp-safety-holdout-27` | holdout | assertion | macro definition | left alone |
| `cpp-safety-holdout-28` | holdout | assertion | call on object | left alone |
| `cpp-safety-holdout-29` | holdout | assertion | handler install | left alone |
| `cpp-safety-holdout-30` | holdout | assertion | SAML assertion object | left alone |
| `cpp-safety-holdout-31` | holdout | assertion | unreachable | left alone |
| `cpp-safety-holdout-32` | holdout | assertion | flag toggle | left alone |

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
| `csharp-safety-first-08` | first | validation | int.TryParse fallible parse | counted |
| `csharp-safety-first-09` | first | handler | AppDomain UnhandledException handler | counted |
| `csharp-safety-first-10` | first | watchdog | CancellationTokenSource.CancelAfter watchdog | missed |
| `csharp-safety-first-11` | first | bypass | null-forgiving operator | left alone |
| `csharp-safety-first-12` | first | bypass | unsafe pointer block | left alone |
| `csharp-safety-first-13` | first | panic | throw exception statement | false hit |
| `csharp-safety-first-14` | first | annotation | nullable type annotation | left alone |
| `csharp-safety-holdout-01` | holdout | guard | typed try-catch block | counted |
| `csharp-safety-holdout-02` | holdout | hardening | checked overflow expression | counted |
| `csharp-safety-holdout-03` | holdout | fallback | null-coalescing operator | counted |
| `csharp-safety-holdout-04` | holdout | fallback | null-conditional operator | counted |
| `csharp-safety-holdout-05` | holdout | assertion | Debug.Assert statement | counted |
| `csharp-safety-holdout-06` | holdout | validation | ArgumentNullException.ThrowIfNull guard | counted |
| `csharp-safety-holdout-07` | holdout | fallback | int.TryParse fallible parse | counted |
| `csharp-safety-holdout-08` | holdout | handler | AppDomain.UnhandledException handler | counted |
| `csharp-safety-holdout-09` | holdout | hardening | FixedTimeEquals constant-time check | missed |
| `csharp-safety-holdout-10` | holdout | fallback | is null absence fallback | counted |
| `csharp-safety-holdout-11` | holdout | bypass | null-forgiving operator | left alone |
| `csharp-safety-holdout-12` | holdout | bypass | unchecked arithmetic bypass | left alone |
| `csharp-safety-holdout-13` | holdout | throw | throw exception | left alone |
| `csharp-safety-holdout-14` | holdout | test | xUnit Assert.Equal | left alone |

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
| `go-safety-first-08` | first | validation | math.IsNaN float check | counted |
| `go-safety-first-09` | first | hardening | http.MaxBytesReader body cap | counted |
| `go-safety-first-10` | first | cleanup | defer resource close | left alone |
| `go-safety-first-11` | first | concurrency | sync.Once execution guard | left alone |
| `go-safety-first-12` | first | bypass | ignored error blank assignment | left alone |
| `go-safety-first-13` | first | panic | returning new formatted error | left alone |
| `go-safety-holdout-01` | holdout | guard | if err != nil check | counted |
| `go-safety-holdout-02` | holdout | guard | deferred recover panic handler | counted |
| `go-safety-holdout-03` | holdout | validation | comma-ok type assertion | counted |
| `go-safety-holdout-04` | holdout | fallback | comma-ok map lookup | counted |
| `go-safety-holdout-05` | holdout | validation | errors.Is sentinel match | counted |
| `go-safety-holdout-06` | holdout | validation | errors.As typed unwrap | counted |
| `go-safety-holdout-07` | holdout | hardening | subtle.ConstantTimeCompare check | missed |
| `go-safety-holdout-08` | holdout | hardening | io.LimitReader bound | counted |
| `go-safety-holdout-09` | holdout | validation | utf8.Valid input check | missed |
| `go-safety-holdout-10` | holdout | hardening | bits.Add64 overflow guard | missed |
| `go-safety-holdout-11` | holdout | concurrency | sync.WaitGroup primitive | left alone |
| `go-safety-holdout-12` | holdout | cleanup | defer resource close | left alone |
| `go-safety-holdout-13` | holdout | bypass | ignored error assignment | left alone |
| `go-safety-holdout-14` | holdout | panic | errors.New creation | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-safety-first-01` | first | guard | try with typed catch handler | counted |
| `java-safety-first-02` | first | assertion | assert statement | counted |
| `java-safety-first-03` | first | validation | Objects.requireNonNull guard | counted |
| `java-safety-first-04` | first | validation | Objects.checkIndex bounds check | counted |
| `java-safety-first-05` | first | fallback | Optional.orElse fallback | counted |
| `java-safety-first-06` | first | handler | Thread uncaught exception handler | counted |
| `java-safety-first-07` | first | handler | CompletableFuture.exceptionally recovery | counted |
| `java-safety-first-08` | first | hardening | Math.addExact overflow guard | counted |
| `java-safety-first-09` | first | hardening | Collections.unmodifiableList hardening | missed |
| `java-safety-first-10` | first | validation | Guava Preconditions.checkArgument | counted |
| `java-safety-first-11` | first | annotation | Optional generic variable declaration | left alone |
| `java-safety-first-12` | first | panic | throw exception statement | left alone |
| `java-safety-first-13` | first | bypass | SuppressWarnings unchecked cast | left alone |
| `java-safety-first-14` | first | test | JUnit assertEquals check | left alone |
| `java-safety-holdout-01` | holdout | guard | typed try-catch block | counted |
| `java-safety-holdout-02` | holdout | assertion | assert statement | counted |
| `java-safety-holdout-03` | holdout | validation | Objects.requireNonNull guard | counted |
| `java-safety-holdout-04` | holdout | validation | Objects.checkIndex bounds check | counted |
| `java-safety-holdout-05` | holdout | fallback | Optional.orElse fallback | counted |
| `java-safety-holdout-06` | holdout | fallback | CompletableFuture.exceptionally recovery | counted |
| `java-safety-holdout-07` | holdout | handler | default uncaught exception handler | counted |
| `java-safety-holdout-08` | holdout | hardening | Math.addExact overflow guard | counted |
| `java-safety-holdout-09` | holdout | hardening | MessageDigest.isEqual constant-time check | missed |
| `java-safety-holdout-10` | holdout | validation | Guava Preconditions.checkArgument | counted |
| `java-safety-holdout-11` | holdout | throw | throw exception | left alone |
| `java-safety-holdout-12` | holdout | bypass | SuppressWarnings unchecked cast | left alone |
| `java-safety-holdout-13` | holdout | test | JUnit assertEquals | left alone |
| `java-safety-holdout-14` | holdout | identifier | safety-named variable and string | left alone |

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
| `javascript-safety-first-09` | first | hardening | Object.freeze immutability hardening | left alone (ruled: owner ruling 2026-12-02 (safety contract Q9): Object.freeze is immutability_locks' alone, not a safety site) |
| `javascript-safety-first-10` | first | validation | Zod safeParse validation | counted |
| `javascript-safety-first-11` | first | comparison | typeof and strict equality | left alone |
| `javascript-safety-first-12` | first | test | assert.equal test assertion | left alone |
| `javascript-safety-first-13` | first | panic | throw error statement | left alone |
| `javascript-safety-first-14` | first | bypass | disabled TLS verification | left alone |
| `javascript-safety-holdout-01` | holdout | guard | try catch block | counted |
| `javascript-safety-holdout-02` | holdout | absence | optional chaining operator | counted |
| `javascript-safety-holdout-03` | holdout | fallback | nullish coalescing operator | counted |
| `javascript-safety-holdout-04` | holdout | hardening | strict mode directive | missed |
| `javascript-safety-holdout-05` | holdout | handler | promise catch handler | counted |
| `javascript-safety-holdout-06` | holdout | guard | Promise.allSettled guard | missed |
| `javascript-safety-holdout-07` | holdout | watchdog | uncaughtException listener | counted |
| `javascript-safety-holdout-08` | holdout | watchdog | AbortSignal timeout watchdog | missed |
| `javascript-safety-holdout-09` | holdout | hardening | Object.freeze hardening | left alone (ruled: owner ruling 2026-12-02 (safety contract Q9): Object.freeze is immutability_locks' alone, not a safety site) |
| `javascript-safety-holdout-10` | holdout | validation | zod safeParse validation | counted |
| `javascript-safety-holdout-11` | holdout | test | test assert.equal call | left alone |
| `javascript-safety-holdout-12` | holdout | comparison | typeof and strict equality | left alone |
| `javascript-safety-holdout-13` | holdout | abort | throw error statement | left alone |
| `javascript-safety-holdout-14` | holdout | constructor | error constructor call | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-safety-first-01` | first | handler | try block with typed catch | counted |
| `kotlin-safety-first-02` | first | guard | runCatching guarded block | counted |
| `kotlin-safety-first-03` | first | validate | require precondition validation | counted |
| `kotlin-safety-first-04` | first | clamp | coerceIn range clamping | counted |
| `kotlin-safety-first-05` | first | absence | safe call operator | counted |
| `kotlin-safety-first-06` | first | fallback | elvis fallback operator | counted |
| `kotlin-safety-first-07` | first | safecast | as? safe cast operator | counted |
| `kotlin-safety-first-08` | first | bounds | getOrNull bounds-safe access | counted |
| `kotlin-safety-first-09` | first | handler | default uncaught exception handler | counted |
| `kotlin-safety-first-10` | first | watchdog | kotlinx.coroutines withTimeout watchdog | missed |
| `kotlin-safety-first-11` | first | bypass | forced non-null unwrap !! | left alone |
| `kotlin-safety-first-12` | first | type | nullable type annotation | left alone |
| `kotlin-safety-first-13` | first | bypass | unchecked as cast | left alone |
| `kotlin-safety-first-14` | first | test | JUnit assertEquals assertion | left alone |
| `kotlin-safety-holdout-01` | holdout | guard | try-catch typed handler | counted |
| `kotlin-safety-holdout-02` | holdout | nullsafe | safe call operator | counted |
| `kotlin-safety-holdout-03` | holdout | coalesce | Elvis fallback operator | counted |
| `kotlin-safety-holdout-04` | holdout | cast | safe cast operator | counted |
| `kotlin-safety-holdout-05` | holdout | precondition | require argument validation | counted |
| `kotlin-safety-holdout-06` | holdout | assert | runtime assert call | counted |
| `kotlin-safety-holdout-07` | holdout | result | runCatching failure capture | counted |
| `kotlin-safety-holdout-08` | holdout | fallback | Result getOrDefault fallback | counted |
| `kotlin-safety-holdout-09` | holdout | clamp | coerceIn range clamping | counted |
| `kotlin-safety-holdout-10` | holdout | handler | uncaught exception handler | counted |
| `kotlin-safety-holdout-11` | holdout | bypass | non-null assertion bypass | left alone |
| `kotlin-safety-holdout-12` | holdout | type | nullable type annotation | left alone |
| `kotlin-safety-holdout-13` | holdout | abort | error panic helper | left alone |
| `kotlin-safety-holdout-14` | holdout | test | JUnit assertion call | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-safety-first-01` | first | handler | try block with typed catch | counted |
| `php-safety-first-02` | first | assert | assert runtime assertion | counted |
| `php-safety-first-03` | first | validate | filter_var input validation | counted |
| `php-safety-first-04` | first | fallback | null coalescing operator | counted |
| `php-safety-first-05` | first | absence | nullsafe operator | counted |
| `php-safety-first-06` | first | absence | isset presence guard | counted |
| `php-safety-first-07` | first | handler | set_exception_handler global handler | counted |
| `php-safety-first-08` | first | watchdog | set_time_limit execution watchdog | missed |
| `php-safety-first-09` | first | hardening | hash_equals constant-time check | missed |
| `php-safety-first-10` | first | hardening | sodium_memzero secret zeroization | counted |
| `php-safety-first-11` | first | bypass | error suppression operator | left alone |
| `php-safety-first-12` | first | panic | throw InvalidArgumentException | left alone |
| `php-safety-first-13` | first | test | PHPUnit assertSame assertion | left alone |
| `php-safety-first-14` | first | bypass | disabled SSL peer verification | left alone |
| `php-safety-holdout-01` | holdout | guard | try-catch typed handler | counted |
| `php-safety-holdout-02` | holdout | coalesce | null coalescing operator | counted |
| `php-safety-holdout-03` | holdout | nullsafe | nullsafe navigation operator | counted |
| `php-safety-holdout-04` | holdout | presence | isset presence guard | counted |
| `php-safety-holdout-05` | holdout | assert | runtime assert call | counted |
| `php-safety-holdout-06` | holdout | handler | global exception handler | counted |
| `php-safety-holdout-07` | holdout | watchdog | execution time limit watchdog | missed |
| `php-safety-holdout-08` | holdout | validate | filter_var input validation | counted |
| `php-safety-holdout-09` | holdout | harden | constant-time hash_equals | missed |
| `php-safety-holdout-10` | holdout | bypass | error suppression operator | left alone |
| `php-safety-holdout-11` | holdout | throw | throwing an exception | left alone |
| `php-safety-holdout-12` | holdout | test | PHPUnit test assertion | left alone |
| `php-safety-holdout-13` | holdout | cleanup | try-finally cleanup block | false hit |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-safety-first-01` | first | guard | try with typed except handler | counted |
| `python-safety-first-02` | first | assertion | assert statement | counted |
| `python-safety-first-03` | first | validation | isinstance runtime type check | counted |
| `python-safety-first-04` | first | validation | math.isfinite numeric check | counted |
| `python-safety-first-05` | first | handler | sys.excepthook failure handler | counted |
| `python-safety-first-06` | first | watchdog | faulthandler crash handler | counted |
| `python-safety-first-07` | first | watchdog | signal.alarm watchdog timer | counted |
| `python-safety-first-08` | first | hardening | sys.setrecursionlimit stack guard | counted |
| `python-safety-first-09` | first | validation | Pydantic model_validate call | counted |
| `python-safety-first-10` | first | catchall | catch-all except Exception | false hit |
| `python-safety-first-11` | first | reflection | getattr reflection lookup | left alone |
| `python-safety-first-12` | first | panic | raise exception statement | left alone |
| `python-safety-first-13` | first | bypass | warnings.filterwarnings suppression | left alone |
| `python-safety-holdout-01` | holdout | guard | typed except block | counted |
| `python-safety-holdout-02` | holdout | assertion | assert statement | counted |
| `python-safety-holdout-03` | holdout | validation | isinstance type check | counted |
| `python-safety-holdout-04` | holdout | validation | math.isfinite check | counted |
| `python-safety-holdout-05` | holdout | fallback | is None absence fallback | missed |
| `python-safety-holdout-06` | holdout | handler | sys.excepthook handler | counted |
| `python-safety-holdout-07` | holdout | watchdog | faulthandler watchdog timer | counted |
| `python-safety-holdout-08` | holdout | hardening | hmac.compare_digest constant-time check | missed |
| `python-safety-holdout-09` | holdout | hardening | ast.literal_eval safe parser | missed |
| `python-safety-holdout-10` | holdout | validation | pydantic model_validate | counted |
| `python-safety-holdout-11` | holdout | catchall | catch-all except Exception | false hit |
| `python-safety-holdout-12` | holdout | panic | raise exception | left alone |
| `python-safety-holdout-13` | holdout | reflection | getattr reflection lookup | left alone |
| `python-safety-holdout-14` | holdout | test | unittest assertEqual | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-safety-first-01` | first | handler | begin with typed rescue | counted |
| `ruby-safety-first-02` | first | guard | Kernel#catch guarded block | counted |
| `ruby-safety-first-03` | first | absence | safe navigation operator | counted |
| `ruby-safety-first-04` | first | fallback | Hash#fetch default fallback | counted |
| `ruby-safety-first-05` | first | absence | Hash#dig safe nested lookup | counted |
| `ruby-safety-first-06` | first | validate | Kernel#Integer safe parsing | counted |
| `ruby-safety-first-07` | first | absence | defined? existence guard | counted |
| `ruby-safety-first-08` | first | watchdog | Timeout.timeout execution watchdog | missed |
| `ruby-safety-first-09` | first | handler | Signal.trap failure handler | missed |
| `ruby-safety-first-10` | first | hardening | OpenSSL constant-time comparison | missed |
| `ruby-safety-first-11` | first | panic | raise ArgumentError | left alone |
| `ruby-safety-first-12` | first | bypass | disabled TLS certificate verification | left alone |
| `ruby-safety-first-13` | first | test | Minitest assert_equal assertion | left alone |
| `ruby-safety-first-14` | first | ctor | RuntimeError exception constructor | left alone |
| `ruby-safety-holdout-01` | holdout | rescue | begin-rescue typed handler | counted |
| `ruby-safety-holdout-02` | holdout | nullsafe | safe navigation operator | counted |
| `ruby-safety-holdout-03` | holdout | fallback | nil-fallback assignment | missed |
| `ruby-safety-holdout-04` | holdout | default | Hash fetch with default | counted |
| `ruby-safety-holdout-05` | holdout | dig | safe nested dig lookup | counted |
| `ruby-safety-holdout-06` | holdout | watchdog | Timeout.timeout watchdog | missed |
| `ruby-safety-holdout-07` | holdout | handler | Signal.trap handler | missed |
| `ruby-safety-holdout-08` | holdout | clamp | Comparable clamp bounds | counted |
| `ruby-safety-holdout-09` | holdout | harden | Object freeze immutability | counted |
| `ruby-safety-holdout-10` | holdout | raise | raising an exception | left alone |
| `ruby-safety-holdout-11` | holdout | cleanup | begin-ensure cleanup block | false hit |
| `ruby-safety-holdout-12` | holdout | test | Minitest assertion | left alone |
| `ruby-safety-holdout-13` | holdout | constructor | error object construction | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-safety-first-01` | first | fallback | unwrap_or fallback | counted |
| `rust-safety-first-02` | first | absence | if let Some presence guard | counted |
| `rust-safety-first-03` | first | handler | match Ok and Err handler | counted |
| `rust-safety-first-04` | first | assertion | assert! runtime invariant | counted |
| `rust-safety-first-05` | first | guard | panic::catch_unwind boundary | counted |
| `rust-safety-first-06` | first | handler | panic::set_hook failure handler | counted |
| `rust-safety-first-07` | first | hardening | checked_add overflow guard | counted |
| `rust-safety-first-08` | first | hardening | saturating_sub underflow clamp | counted |
| `rust-safety-first-09` | first | validation | TryFrom fallible conversion | counted |
| `rust-safety-first-10` | first | validation | is_finite float validation | counted |
| `rust-safety-first-11` | first | bypass | forced expect unwrap | left alone |
| `rust-safety-first-12` | first | bypass | unsafe block | left alone |
| `rust-safety-first-13` | first | panic | panic! abort macro | left alone |
| `rust-safety-first-14` | first | annotation | Result type annotation | left alone |
| `rust-safety-holdout-01` | holdout | assertion | assert! macro | counted |
| `rust-safety-holdout-02` | holdout | assertion | debug_assert! macro | counted |
| `rust-safety-holdout-03` | holdout | guard | panic::catch_unwind guard | counted |
| `rust-safety-holdout-04` | holdout | handler | panic::set_hook handler | counted |
| `rust-safety-holdout-05` | holdout | fallback | Option::unwrap_or fallback | counted |
| `rust-safety-holdout-06` | holdout | fallback | if let Some absence check | counted |
| `rust-safety-holdout-07` | holdout | guard | match Result handler | counted |
| `rust-safety-holdout-08` | holdout | hardening | checked_add overflow guard | counted |
| `rust-safety-holdout-09` | holdout | hardening | saturating_sub clamping | counted |
| `rust-safety-holdout-10` | holdout | validation | TryFrom fallible conversion | counted |
| `rust-safety-holdout-11` | holdout | bypass | forced unwrap call | left alone |
| `rust-safety-holdout-12` | holdout | bypass | unsafe block | left alone |
| `rust-safety-holdout-13` | holdout | panic | panic! abort macro | left alone |
| `rust-safety-holdout-14` | holdout | type | Option type annotation | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-safety-first-01` | first | handler | do-catch typed error handler | counted |
| `swift-safety-first-02` | first | validate | precondition runtime check | counted |
| `swift-safety-first-03` | first | assert | assert debug runtime check | counted |
| `swift-safety-first-04` | first | guard | guard let optional binding | counted |
| `swift-safety-first-05` | first | absence | optional chaining operator | counted |
| `swift-safety-first-06` | first | fallback | nil-coalescing operator | counted |
| `swift-safety-first-07` | first | absence | optional try? error conversion | counted |
| `swift-safety-first-08` | first | safecast | as? conditional downcast | counted |
| `swift-safety-first-09` | first | overflow | multipliedReportingOverflow arithmetic check | counted |
| `swift-safety-first-10` | first | handler | NSSetUncaughtExceptionHandler failure handler | counted |
| `swift-safety-first-11` | first | bypass | forced unwrap operator ! | left alone |
| `swift-safety-first-12` | first | cleanup | defer resource cleanup block | left alone |
| `swift-safety-first-13` | first | panic | fatalError unconditional trap | left alone |
| `swift-safety-first-14` | first | test | XCTAssertEqual test assertion | left alone |
| `swift-safety-holdout-01` | holdout | catch | do-catch typed handler | counted |
| `swift-safety-holdout-02` | holdout | optionaltry | optional try? conversion | counted |
| `swift-safety-holdout-03` | holdout | coalesce | nil-coalescing operator | counted |
| `swift-safety-holdout-04` | holdout | nullsafe | optional chaining operator | counted |
| `swift-safety-holdout-05` | holdout | binding | if-let optional binding | counted |
| `swift-safety-holdout-06` | holdout | guard | guard early-exit check | missed |
| `swift-safety-holdout-07` | holdout | cast | conditional downcast as? | counted |
| `swift-safety-holdout-08` | holdout | precondition | runtime precondition check | counted |
| `swift-safety-holdout-09` | holdout | assert | debug runtime assert | counted |
| `swift-safety-holdout-10` | holdout | overflow | overflow-reporting arithmetic | counted |
| `swift-safety-holdout-11` | holdout | bypass | forced try! unwrap | left alone |
| `swift-safety-holdout-12` | holdout | cleanup | defer cleanup block | left alone |
| `swift-safety-holdout-13` | holdout | abort | unconditional fatalError trap | left alone |
| `swift-safety-holdout-14` | holdout | test | XCTest assertion call | left alone |


1,093 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/safety.json`.
