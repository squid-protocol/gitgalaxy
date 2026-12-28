<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `test`

Child issue #12198 (epic #12170). Contract status `stated`; doc `docs/test_rule_contract.md`.

> A site that engages a testing framework: a test-case or fixture declaration, a framework assertion or expectation, or the framework named as such

Owner rulings:

- 2026-12-28 (#12170, PR #12413): creating, programming or verifying a test double (Mockito `mock` / `verify`, `new Mock<`, MockK `mockk`, RSpec `allow(..).to receive`) is a site; this records what the language sections already count (mocks are not test_skip, 2026-12-26).
- 2026-12-28 (#12170, PR #12413): an expected-failure marker whose test still runs (`pytest.mark.xfail`, `XCTExpectFailure`, `withKnownIssue`, `.failing`) is test, not test_skip; `xfail(run=False)` does not run and is test_skip.
- 2026-12-28 (#12170, PR #12413): the language's built-in runtime assertion is safety's under C1 in every language: Rust `assert!` / `assert_eq!` / `assert_ne!`, Kotlin `assert(`, Swift `assert` / `precondition`, as C, Python and Lua already are. This overturns #11123 (`assert!` and Kotlin `assert(` are test's). A framework's assertion (`XCTAssert*`, kotlin.test `assertEquals`, JUnit `assert*`) stays test.
- 2026-12-28 (#12170, PR #12413): runner controls (`t.Parallel`, `t.Helper`, `t.Log`, `jest.setTimeout`, `jest.useFakeTimers`, `@Timeout`, `@Tag`) are not sites; the test-context calls that declare, fail or clean up are: Go `t.Run` (case), `t.Error` / `t.Errorf` / `t.Fail` / `t.FailNow` / `t.Fatal` (failure; `t.Fatal` is also panics_and_aborts'), `t.Cleanup` / `addCleanup` (fixture), Minitest `flunk` and kotlin.test `fail`.
- 2026-12-28 (#12170, PR #12413): a call of an assertion helper the file itself declares is the file's own helper and not a site, in every language (as Java and Kotlin, #11121); an inherited helper still counts.

Group taxonomy: fixed 2026-12-28 by Claude (claude-sonnet) for #12198, headed session.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-28 | first | gemini-4-neon-high | 44/70 (62%) | - | 12413 |

## Cells

| language | wave | level | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|
| abap | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| agc_assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| assembly | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V3 | 6 | 0 | 2 | 4 | 0 |
| cobol | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| cpp | 1 | V3 | 6 | 0 | 2 | 4 | 1 |
| crystal | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V3 | 6 | 0 | 2 | 4 | 0 |
| css | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| dart | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| db2_sql | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| dockerfile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V3 | 14 | 0 | 7 | 7 | 4 |
| groovy | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| haskell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| html | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V3 | 6 | 0 | 2 | 4 | 0 |
| javascript | 1 | V3 | 12 | 0 | 9 | 3 | 0 |
| julia | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V3 | 13 | 0 | 9 | 4 | 0 |
| livecode | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| m4 | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ocaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V3 | 6 | 0 | 2 | 4 | 0 |
| pli | 2 | V1 | 0 | 0 | 0 | 0 | 0 |
| postgresql | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V3 | 14 | 0 | 10 | 4 | 1 |
| r | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V3 | 13 | 0 | 9 | 4 | 0 |
| rust | 1 | V3 | 9 | 0 | 5 | 4 | 2 |
| scala | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| scheme | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V3 | 13 | 0 | 9 | 4 | 0 |
| tcl | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| yaml | 3 | V1 | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V1 | 0 | 0 | 0 | 0 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| assert | . | . | 1 | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| assertion | 2 | 1 | 1 | 2 | 1 | 2 | 2 | 2 | 1 | 1 | . | 2 |
| async | . | . | . | . | . | . | . | . | . | . | . | 1 |
| benchmark | . | . | . | 1 | . | . | . | . | . | . | . | . |
| check | . | . | . | . | . | . | . | . | . | . | 1 | . |
| class | . | 1 | . | . | 1 | 1 | 1 | . | 1 | . | . | 1 |
| config | . | . | . | . | . | . | . | . | . | . | 1 | . |
| declaration | . | . | . | 1 | 1 | 1 | . | . | 1 | . | 2 | . |
| doctest | . | . | . | . | . | . | . | . | 1 | . | . | . |
| exception | . | . | 1 | . | . | 1 | 1 | 1 | 1 | 1 | . | 1 |
| expectation | . | 1 | . | . | . | . | . | . | . | 1 | . | 1 |
| failure | . | . | . | . | . | . | 1 | . | . | 1 | . | 1 |
| fixture | . | . | . | 1 | . | 1 | . | . | 2 | . | . | . |
| helper | . | . | . | 1 | . | . | . | . | . | . | . | . |
| identifier | 1 | 1 | 1 | 1 | 1 | . | 1 | 1 | 1 | 1 | . | 1 |
| import | . | . | . | . | . | 2 | . | 1 | . | 1 | 1 | . |
| issue | . | . | . | . | . | . | . | . | . | . | . | 1 |
| lifecycle | . | . | . | . | . | . | . | . | . | 1 | . | . |
| matcher | . | . | . | . | . | . | . | . | . | . | . | 1 |
| membership | . | . | . | . | . | . | 1 | . | . | . | . | . |
| mock | . | . | . | . | . | 1 | 1 | . | 1 | 1 | . | . |
| nullity | . | . | . | . | . | . | 1 | . | . | . | . | . |
| output | . | . | . | . | . | . | . | . | . | 1 | . | . |
| parametrize | . | . | . | . | . | . | . | . | 1 | . | . | . |
| predicate | . | . | 1 | . | . | . | . | . | . | . | . | . |
| property | . | . | . | . | . | . | . | . | . | 1 | . | . |
| refutation | . | . | . | . | . | . | . | . | . | 1 | . | . |
| require | . | . | . | . | . | . | . | . | . | . | . | 1 |
| runner | 1 | 1 | . | 1 | . | . | . | . | 1 | . | . | . |
| sequence | . | . | . | . | . | . | 1 | . | . | . | . | . |
| server | . | . | . | 1 | . | . | . | . | . | . | . | . |
| skip | . | . | . | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| string | 1 | 1 | 1 | . | . | . | 1 | 1 | . | 1 | . | 1 |
| struct | 1 | . | . | 1 | . | . | . | . | . | . | 1 | . |
| stub | . | . | . | . | . | . | . | . | . | 1 | . | . |
| subtest | . | . | . | 1 | . | . | . | . | 1 | . | . | . |
| suite | . | . | . | 1 | . | 1 | . | . | . | . | 1 | . |
| typecheck | . | . | . | . | . | . | 1 | . | . | . | . | . |
| unwrap | . | . | . | . | . | . | . | . | . | . | . | 1 |
| verification | . | . | . | . | . | . | 1 | . | . | . | . | . |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-test-first-01` | first | assertion | Unity TEST_ASSERT_EQUAL_INT macro | counted |
| `c-test-first-02` | first | runner | Unity RUN_TEST execution macro | counted |
| `c-test-first-03` | first | assertion | plain C assert in app code | left alone |
| `c-test-first-04` | first | identifier | variable with test in name | left alone |
| `c-test-first-05` | first | struct | plain struct named Test | left alone |
| `c-test-first-06` | first | string | formatted string containing word test | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-test-first-01` | first | expectation | GoogleTest EXPECT_EQ expectation | counted |
| `cpp-test-first-02` | first | runner | GoogleTest framework initialization | missed |
| `cpp-test-first-03` | first | assertion | plain C++ assert in app code | left alone |
| `cpp-test-first-04` | first | identifier | variable containing word test | left alone |
| `cpp-test-first-05` | first | class | local struct named Test | left alone |
| `cpp-test-first-06` | first | string | string literal containing word test | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-test-first-01` | first | assertion | xUnit Assert.Equal call | counted |
| `csharp-test-first-02` | first | exception | xUnit Assert.Throws call | counted |
| `csharp-test-first-03` | first | assert | Debug.Assert in application code | left alone |
| `csharp-test-first-04` | first | identifier | unrelated identifier containing test | left alone |
| `csharp-test-first-05` | first | string | ordinary string containing word test | left alone |
| `csharp-test-first-06` | first | predicate | local delegate named test without framework | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-test-first-01` | first | declaration | function literal taking *testing.T | counted |
| `go-test-first-02` | first | subtest | testing.T Run subtest call | missed |
| `go-test-first-03` | first | assertion | testing.T Errorf failure call | missed |
| `go-test-first-04` | first | helper | testing.TB Helper marker call | left alone (ruled: owner ruling 2026-12-28 (#12170): runner controls (Helper) are not test sites) |
| `go-test-first-05` | first | fixture | testing.T Cleanup registration | missed |
| `go-test-first-06` | first | runner | testing.T Parallel directive | left alone (ruled: owner ruling 2026-12-28 (#12170): runner controls (t.Parallel) are not test sites) |
| `go-test-first-07` | first | benchmark | testing.B ResetTimer call | left alone (ruled: owner ruling 2026-12-28 (#12170): a runner control (b.ResetTimer) does not declare, fail or clean up, so it is not a test site) |
| `go-test-first-08` | first | server | httptest.NewServer test server | missed |
| `go-test-first-09` | first | assertion | testify assert.Equal call | counted |
| `go-test-first-10` | first | suite | testify suite.Run invocation | counted |
| `go-test-first-11` | first | struct | plain struct named Test | left alone |
| `go-test-first-12` | first | skip | testing.T Skip call | left alone |
| `go-test-first-13` | first | assert | runtime panic check in non-test code | left alone |
| `go-test-first-14` | first | identifier | unrelated identifier containing test | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-test-first-01` | first | declaration | JUnit Test annotation on method | counted |
| `java-test-first-02` | first | assertion | JUnit Assertions.assertEquals call | counted |
| `java-test-first-03` | first | class | plain local class named Test | left alone |
| `java-test-first-04` | first | assert | plain Java assert statement | left alone |
| `java-test-first-05` | first | skip | JUnit Disabled annotation | left alone |
| `java-test-first-06` | first | identifier | unrelated identifier containing test | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-test-first-01` | first | declaration | node:test test case call | counted |
| `javascript-test-first-02` | first | suite | node:test describe suite block | counted |
| `javascript-test-first-03` | first | fixture | node:test beforeEach lifecycle hook | counted |
| `javascript-test-first-04` | first | assertion | node:assert strictEqual call | counted |
| `javascript-test-first-05` | first | exception | node:assert throws call | counted |
| `javascript-test-first-06` | first | import | CommonJS require of node:test | counted |
| `javascript-test-first-07` | first | assertion | Jest expect matcher chain | counted |
| `javascript-test-first-08` | first | mock | Jest spyOn mock creation | counted |
| `javascript-test-first-09` | first | class | plain class named Test | left alone |
| `javascript-test-first-10` | first | assert | plain console.assert in application code | left alone |
| `javascript-test-first-11` | first | skip | test.skip disabled case | counted (ruled: test contract (#9936): a test declaration with a chained runner modifier such as .skip is one test site; the writer brief did not say so) |
| `javascript-test-first-12` | first | import | CommonJS require of unrelated module | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-test-first-01` | first | assertion | kotlin.test assertEquals call | counted |
| `kotlin-test-first-02` | first | exception | kotlin.test assertFailsWith block | counted |
| `kotlin-test-first-03` | first | membership | kotlin.test assertContains call | counted |
| `kotlin-test-first-04` | first | typecheck | kotlin.test assertIs type check | counted |
| `kotlin-test-first-05` | first | sequence | kotlin.test assertContentEquals call | counted |
| `kotlin-test-first-06` | first | nullity | kotlin.test assertNotNull unwrap | counted |
| `kotlin-test-first-07` | first | failure | kotlin.test fail call | counted |
| `kotlin-test-first-08` | first | mock | MockK mock object creation | counted |
| `kotlin-test-first-09` | first | verification | MockK verify invocation block | counted |
| `kotlin-test-first-10` | first | assertion | plain Kotlin assert in app code | left alone |
| `kotlin-test-first-11` | first | identifier | variable with test in name | left alone |
| `kotlin-test-first-12` | first | class | local class named Test without framework | left alone |
| `kotlin-test-first-13` | first | string | string literal containing word test | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-test-first-01` | first | assertion | PHPUnit assertSame assertion | counted |
| `php-test-first-02` | first | exception | PHPUnit expectException call | counted |
| `php-test-first-03` | first | assertion | plain PHP assert in app code | left alone |
| `php-test-first-04` | first | identifier | variable with test in name | left alone |
| `php-test-first-05` | first | import | require_once of unrelated file | left alone |
| `php-test-first-06` | first | string | string literal containing word test | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-test-first-01` | first | declaration | unittest TestCase subclass | counted |
| `python-test-first-02` | first | assertion | unittest assertEqual call | counted |
| `python-test-first-03` | first | exception | unittest assertRaises context | counted |
| `python-test-first-04` | first | subtest | unittest subTest context | counted |
| `python-test-first-05` | first | fixture | unittest addCleanup registration | counted |
| `python-test-first-06` | first | mock | unittest.mock patch context | counted |
| `python-test-first-07` | first | runner | unittest main invocation | counted |
| `python-test-first-08` | first | doctest | doctest testmod runner | counted |
| `python-test-first-09` | first | fixture | pytest fixture decorator | counted |
| `python-test-first-10` | first | parametrize | pytest mark parametrize decorator | counted |
| `python-test-first-11` | first | class | plain class named Test | left alone |
| `python-test-first-12` | first | assert | plain assert in application code | left alone |
| `python-test-first-13` | first | skip | pytest skip decorator | false hit |
| `python-test-first-14` | first | identifier | unrelated identifier containing test | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-test-first-01` | first | assertion | Minitest assert_equal call | counted |
| `ruby-test-first-02` | first | exception | Minitest assert_raises block | counted |
| `ruby-test-first-03` | first | output | Minitest assert_output capture | counted |
| `ruby-test-first-04` | first | refutation | Minitest refute_empty call | counted |
| `ruby-test-first-05` | first | failure | Minitest flunk failure call | counted |
| `ruby-test-first-06` | first | mock | Minitest::Mock instantiation | counted |
| `ruby-test-first-07` | first | lifecycle | Minitest.after_run hook | counted |
| `ruby-test-first-08` | first | expectation | RSpec expect matcher | counted |
| `ruby-test-first-09` | first | stub | RSpec allow receive stub | counted |
| `ruby-test-first-10` | first | identifier | hash key with test in name | left alone |
| `ruby-test-first-11` | first | import | require of unrelated module | left alone |
| `ruby-test-first-12` | first | string | string literal containing word test | left alone |
| `ruby-test-first-13` | first | property | domain attribute containing word test | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-test-first-01` | first | declaration | Rust #[test] attribute on function | counted |
| `rust-test-first-02` | first | suite | Rust #[cfg(test)] module gate | counted |
| `rust-test-first-03` | first | check | Rust cfg!(test) runtime branch | missed |
| `rust-test-first-04` | first | config | Rust #[cfg_attr(test, ...)] attribute | missed |
| `rust-test-first-05` | first | declaration | tokio::test async test attribute | counted |
| `rust-test-first-06` | first | struct | plain struct named Test | left alone |
| `rust-test-first-07` | first | assert | plain assert! macro in non-test code | left alone (ruled: owner ruling 2026-12-28 (#12170): the built-in runtime assertion (assert!) is safety's under C1, not test; overturns #11123) |
| `rust-test-first-08` | first | skip | Rust #[ignore] test skip attribute | left alone |
| `rust-test-first-09` | first | import | use import of unrelated module | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-test-first-01` | first | assertion | XCTest XCTAssertEqual call | counted |
| `swift-test-first-02` | first | exception | XCTest XCTAssertThrowsError call | counted |
| `swift-test-first-03` | first | unwrap | XCTest XCTUnwrap optional unwrap | counted |
| `swift-test-first-04` | first | failure | XCTest XCTFail call | counted |
| `swift-test-first-05` | first | async | XCTest XCTestExpectation creation | counted |
| `swift-test-first-06` | first | expectation | Swift Testing #expect macro | counted |
| `swift-test-first-07` | first | require | Swift Testing #require macro | counted |
| `swift-test-first-08` | first | issue | Swift Testing Issue.record call | counted |
| `swift-test-first-09` | first | matcher | Nimble expect matcher | counted |
| `swift-test-first-10` | first | assertion | plain Swift assert in app code | left alone |
| `swift-test-first-11` | first | identifier | variable with test in name | left alone |
| `swift-test-first-12` | first | class | local class named Test without framework | left alone |
| `swift-test-first-13` | first | string | string literal containing word test | left alone |

