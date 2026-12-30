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
| 2026-12-28 | hidden | gemini-4-neon-high | 60/70 (85%) | 50/70 (71%) | 12425 |
| 2026-12-29 | hidden | claude-opus | 7/9 (77%) | - | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 254/292 (86%) | 156/292 (53%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V4~ | 8/10 | 0/4 | 14 | 14 | 20 | 8 | 3 |
| ada | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 1 |
| agc_assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| assembly | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| cobol | 2 | V4~ | 6/9 | 0/4 | 22 | 26 | 32 | 16 | 5 |
| cpp | 1 | V4 | 1/2 | 0/4 | 6 | 6 | 4 | 8 | 2 |
| crystal | 3 | V4~ | 5/8 | 0/3 | 14 | 11 | 18 | 7 | 4 |
| csharp | 1 | V4 | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| css | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| dart | 3 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| db2_sql | 2 | V4~ | 4/4 | 0/4 | 4 | 8 | 4 | 8 | 0 |
| dockerfile | 3 | V4~ | 4/5 | 0/4 | 10 | 9 | 11 | 8 | 1 |
| elixir | 3 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| embedded_python | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 4 |
| fortran | 3 | V4~ | 6/9 | 0/4 | 14 | 13 | 19 | 8 | 3 |
| fsharp | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| go | 1 | V4 | 3/10 | 0/4 | 14 | 14 | 15 | 13 | 9 |
| groovy | 3 | V4~ | 7/9 | 0/4 | 14 | 13 | 19 | 8 | 2 |
| haskell | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| hcl | 3 | V4~ | 6/6 | 0/4 | 11 | 10 | 13 | 8 | 0 |
| html | 3 | V4~ | 7/9 | 0/4 | 14 | 13 | 19 | 8 | 5 |
| java | 1 | V4 | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| javascript | 1 | V4 | 10/10 | 0/4 | 12 | 14 | 19 | 7 | 0 |
| julia | 3 | V4~ | 7/8 | 0/4 | 14 | 12 | 18 | 8 | 1 |
| kotlin | 1 | V4 | 7/8 | 0/4 | 13 | 12 | 17 | 8 | 1 |
| livecode | 3 | V1 | - | - | 4 | 3 | 0 | 7 | 0 |
| lua | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| m4 | 3 | V1 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V4~ | 5/6 | 0/4 | 10 | 10 | 12 | 8 | 1 |
| matlab | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| nim | 3 | V4~ | 8/8 | 1/4 | 13 | 12 | 17 | 8 | 1 |
| objective-c | 3 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| ocaml | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |
| perl | 3 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| php | 1 | V4 | 2/2 | 0/4 | 6 | 6 | 4 | 8 | 0 |
| pli | 2 | V4~ | 3/6 | 0/4 | 8 | 10 | 10 | 8 | 3 |
| postgresql | 3 | V4~ | 7/9 | 0/3 | 13 | 12 | 18 | 7 | 2 |
| powershell | 3 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| python | 1 | V4 | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 1 |
| r | 3 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 1 |
| ruby | 1 | V4 | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| rust | 1 | V4 | 3/4 | 0/4 | 9 | 8 | 9 | 8 | 3 |
| scala | 3 | V4~ | 9/10 | 0/3 | 14 | 13 | 20 | 7 | 1 |
| scheme | 3 | V4~ | 7/9 | 0/3 | 14 | 12 | 19 | 7 | 2 |
| shell | 3 | V4~ | 4/9 | 0/3 | 14 | 12 | 19 | 7 | 10 |
| solidity | 3 | V4~ | 6/7 | 0/2 | 14 | 9 | 17 | 6 | 1 |
| sqlite | 3 | V1 | - | - | 4 | 4 | 0 | 8 | 0 |
| swift | 1 | V4 | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| tcl | 3 | V4~ | 5/6 | 0/3 | 11 | 9 | 13 | 7 | 1 |
| typescript | 3 | V4~ | 9/9 | 1/3 | 14 | 12 | 19 | 7 | 2 |
| yaml | 3 | V4~ | 5/7 | 0/4 | 10 | 11 | 13 | 8 | 2 |
| zig | 3 | V4~ | 8/8 | 0/4 | 14 | 12 | 18 | 8 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| assert | . | . | 2 | 1 | 2 | 1 | . | . | 2 | . | 2 | . |
| assertion | 3 | 2 | 2 | 3 | 2 | 2 | 3 | 3 | 3 | 2 | . | 3 |
| async | . | . | . | . | . | . | . | . | . | . | 1 | 2 |
| benchmark | . | . | . | 1 | . | . | . | . | . | . | . | . |
| case | . | . | . | . | . | 1 | . | . | . | . | . | . |
| check | . | . | . | . | . | . | . | . | . | . | 1 | . |
| class | . | 2 | . | . | 2 | 2 | 2 | . | 2 | . | . | 1 |
| condition | . | . | 1 | . | . | . | . | . | . | . | 1 | . |
| config | . | . | . | . | . | . | . | . | . | . | 1 | . |
| console | . | . | . | . | . | 1 | . | . | . | . | . | . |
| declaration | . | . | 1 | 2 | 2 | 1 | . | . | 2 | . | 3 | . |
| doctest | . | . | . | . | . | . | . | . | 1 | . | . | . |
| domain | . | . | . | . | . | . | . | 1 | . | 1 | . | . |
| equality | . | . | . | . | . | 1 | . | . | . | . | . | . |
| error | . | . | . | 1 | . | . | . | . | . | . | . | . |
| exception | . | . | 1 | . | . | 2 | 2 | 2 | 2 | 2 | . | 2 |
| expectation | . | 1 | . | . | . | 1 | 1 | . | . | 2 | . | 2 |
| failure | . | . | . | 1 | . | . | 2 | . | . | 2 | . | 2 |
| fatal | . | . | . | 1 | . | . | . | . | . | . | . | . |
| fixture | . | . | . | 2 | . | 1 | . | . | 3 | . | . | . |
| grouped | . | . | . | . | . | . | 1 | . | . | . | . | . |
| guard | 1 | 1 | . | . | . | . | 1 | 1 | . | . | . | 1 |
| helper | . | . | . | 2 | . | . | . | . | . | . | . | . |
| hook | . | . | . | . | . | 1 | . | . | . | 1 | . | . |
| identifier | 2 | 2 | 2 | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 1 | 2 |
| identity | . | . | . | . | . | . | . | . | 1 | . | . | . |
| import | . | . | . | . | . | 2 | . | 1 | 1 | 2 | 2 | . |
| io | . | . | . | . | . | . | . | . | . | 1 | . | . |
| issue | . | . | . | . | . | . | . | . | . | . | . | 1 |
| lifecycle | . | . | . | . | . | . | . | . | . | 1 | . | . |
| literal | 1 | 1 | . | . | . | . | 1 | 1 | . | 1 | . | 1 |
| matcher | . | . | . | . | . | . | . | . | . | . | . | 2 |
| membership | . | . | . | . | . | . | 1 | . | 1 | . | . | . |
| mock | . | . | . | . | . | 1 | 1 | . | 2 | 1 | . | . |
| mode | . | . | . | 1 | . | . | . | . | . | . | . | . |
| module | . | . | . | . | . | . | . | . | . | . | 1 | . |
| nullability | . | . | . | . | . | . | 1 | . | . | . | . | . |
| nullity | . | . | . | . | . | . | 1 | . | . | . | . | . |
| output | . | . | . | . | . | . | . | . | . | 1 | . | . |
| parallel | . | . | . | 1 | . | . | . | . | . | . | . | . |
| parametrize | . | . | . | . | . | . | . | . | 1 | . | . | . |
| pattern | . | . | . | . | . | 1 | . | . | . | . | . | . |
| predicate | . | . | 1 | . | 1 | . | . | . | . | . | . | . |
| property | . | . | . | . | . | . | . | . | . | 1 | . | . |
| refutation | . | . | . | . | . | . | . | . | . | 2 | . | . |
| regex | . | . | . | . | . | 1 | . | . | . | . | . | . |
| require | . | . | . | . | . | . | . | . | . | . | . | 1 |
| requirement | . | . | . | 1 | . | . | . | . | . | . | . | 1 |
| runner | 2 | 2 | . | 1 | . | . | . | . | 2 | . | . | . |
| sequence | . | . | . | . | . | . | 1 | . | . | . | . | . |
| server | . | . | . | 1 | . | . | . | . | . | . | . | . |
| skip | . | . | . | 1 | 1 | 1 | . | . | 1 | . | 1 | . |
| spec | . | . | . | . | . | . | . | . | . | 1 | . | . |
| spy | . | . | . | . | . | 1 | . | . | . | . | . | . |
| string | 1 | 1 | 2 | 1 | . | . | 1 | 1 | . | 1 | . | 1 |
| struct | 2 | . | . | 2 | . | . | . | . | . | . | 2 | 1 |
| structural | . | . | . | . | . | 1 | . | . | . | . | . | . |
| stub | . | . | . | . | . | . | . | . | . | 1 | . | . |
| subtest | . | . | . | 2 | . | . | . | . | 2 | . | . | . |
| suite | . | . | . | 1 | . | 2 | . | . | . | . | 1 | . |
| teardown | . | . | . | . | . | 1 | . | . | . | . | . | . |
| testcase | . | . | . | . | . | . | . | . | . | 1 | . | . |
| timeout | . | . | . | . | . | . | 1 | . | . | . | . | . |
| typecheck | . | . | . | . | . | . | 2 | . | . | . | . | . |
| unwrap | . | . | . | . | . | . | . | . | . | . | . | 2 |
| verification | . | . | . | . | . | . | 1 | . | . | . | . | . |
| wait | . | . | . | . | . | . | . | . | . | . | . | 1 |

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
| `c-test-holdout-01` | holdout | assertion | Unity integer equality assertion | counted |
| `c-test-holdout-02` | holdout | runner | Unity test framework begin macro | counted |
| `c-test-holdout-03` | holdout | guard | plain assert in non-test code | left alone |
| `c-test-holdout-04` | holdout | identifier | variable with test in name | left alone |
| `c-test-holdout-05` | holdout | literal | string literal containing test | left alone |
| `c-test-holdout-06` | holdout | struct | plain struct named Test | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-test-first-01` | first | expectation | GoogleTest EXPECT_EQ expectation | counted |
| `cpp-test-first-02` | first | runner | GoogleTest framework initialization | missed |
| `cpp-test-first-03` | first | assertion | plain C++ assert in app code | left alone |
| `cpp-test-first-04` | first | identifier | variable containing word test | left alone |
| `cpp-test-first-05` | first | class | local struct named Test | left alone |
| `cpp-test-first-06` | first | string | string literal containing word test | left alone |
| `cpp-test-holdout-01` | holdout | assertion | GoogleTest non-fatal expectation | counted |
| `cpp-test-holdout-02` | holdout | runner | GoogleTest framework initialization | missed |
| `cpp-test-holdout-03` | holdout | guard | plain assert in non-test code | left alone |
| `cpp-test-holdout-04` | holdout | identifier | variable with test in name | left alone |
| `cpp-test-holdout-05` | holdout | literal | string literal containing test | left alone |
| `cpp-test-holdout-06` | holdout | class | plain class named Test | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-test-first-01` | first | assertion | xUnit Assert.Equal call | counted |
| `csharp-test-first-02` | first | exception | xUnit Assert.Throws call | counted |
| `csharp-test-first-03` | first | assert | Debug.Assert in application code | left alone |
| `csharp-test-first-04` | first | identifier | unrelated identifier containing test | left alone |
| `csharp-test-first-05` | first | string | ordinary string containing word test | left alone |
| `csharp-test-first-06` | first | predicate | local delegate named test without framework | left alone |
| `csharp-test-holdout-01` | holdout | declaration | xUnit Fact attribute declaration | counted |
| `csharp-test-holdout-02` | holdout | assertion | xUnit Assert Equal check | counted |
| `csharp-test-holdout-03` | holdout | assert | Debug.Assert in runtime code | left alone |
| `csharp-test-holdout-04` | holdout | identifier | variable containing word test | left alone |
| `csharp-test-holdout-05` | holdout | string | status string mentioning test | left alone |
| `csharp-test-holdout-06` | holdout | condition | environment check against test string | left alone |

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
| `go-test-holdout-01` | holdout | declaration | testing.T function parameter | counted |
| `go-test-holdout-02` | holdout | subtest | testing.T Run subtest call | missed |
| `go-test-holdout-03` | holdout | failure | testing.T Errorf failure report | missed |
| `go-test-holdout-04` | holdout | fatal | testing.T Fatalf abort call | missed |
| `go-test-holdout-05` | holdout | helper | testing.T Helper marker | left alone (ruled: owner ruling 2026-12-28 (#12170): runner controls (t.Parallel, t.Helper, ...) are not test sites) |
| `go-test-holdout-06` | holdout | parallel | testing.T Parallel directive | left alone (ruled: owner ruling 2026-12-28 (#12170): runner controls (t.Parallel, t.Helper, ...) are not test sites) |
| `go-test-holdout-07` | holdout | fixture | testing.T Cleanup teardown hook | missed |
| `go-test-holdout-08` | holdout | mode | testing.Short mode check | missed |
| `go-test-holdout-09` | holdout | assertion | testify assert Equal check | counted |
| `go-test-holdout-10` | holdout | requirement | testify require NoError check | counted |
| `go-test-holdout-11` | holdout | identifier | variable containing word test | left alone |
| `go-test-holdout-12` | holdout | struct | plain struct named Test | left alone |
| `go-test-holdout-13` | holdout | error | plain error check in runtime code | left alone |
| `go-test-holdout-14` | holdout | string | status string mentioning test | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-test-first-01` | first | declaration | JUnit Test annotation on method | counted |
| `java-test-first-02` | first | assertion | JUnit Assertions.assertEquals call | counted |
| `java-test-first-03` | first | class | plain local class named Test | left alone |
| `java-test-first-04` | first | assert | plain Java assert statement | left alone |
| `java-test-first-05` | first | skip | JUnit Disabled annotation | left alone |
| `java-test-first-06` | first | identifier | unrelated identifier containing test | left alone |
| `java-test-holdout-01` | holdout | declaration | JUnit Test method annotation | counted |
| `java-test-holdout-02` | holdout | assertion | JUnit Assertions assertEquals call | counted |
| `java-test-holdout-03` | holdout | assert | plain Java assert statement | left alone |
| `java-test-holdout-04` | holdout | class | plain local class named Test | left alone |
| `java-test-holdout-05` | holdout | identifier | variable containing word test | left alone |
| `java-test-holdout-06` | holdout | predicate | Predicate test method call | left alone |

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
| `javascript-test-holdout-01` | holdout | suite | describe test suite block | counted |
| `javascript-test-holdout-02` | holdout | case | it test-case declaration | counted |
| `javascript-test-holdout-03` | holdout | hook | beforeEach lifecycle hook | counted |
| `javascript-test-holdout-04` | holdout | teardown | afterAll teardown hook | counted |
| `javascript-test-holdout-05` | holdout | equality | Node assert strictEqual check | counted |
| `javascript-test-holdout-06` | holdout | structural | Node assert deepStrictEqual check | counted |
| `javascript-test-holdout-07` | holdout | exception | Node assert throws check | counted |
| `javascript-test-holdout-08` | holdout | pattern | Node assert regex match check | counted |
| `javascript-test-holdout-09` | holdout | expectation | Jest expect equality matcher | counted |
| `javascript-test-holdout-10` | holdout | spy | Jest spyOn instrumentation | counted |
| `javascript-test-holdout-11` | holdout | identifier | variable containing word test | left alone |
| `javascript-test-holdout-12` | holdout | class | plain class named Test | left alone |
| `javascript-test-holdout-13` | holdout | console | console assert in runtime code | left alone |
| `javascript-test-holdout-14` | holdout | regex | RegExp test method call | left alone |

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
| `kotlin-test-holdout-01` | holdout | assertion | kotlin.test equality assertion | counted |
| `kotlin-test-holdout-02` | holdout | exception | kotlin.test exception block assertion | counted |
| `kotlin-test-holdout-03` | holdout | nullability | kotlin.test non-null assertion | counted |
| `kotlin-test-holdout-04` | holdout | typecheck | kotlin.test reified type assertion | counted |
| `kotlin-test-holdout-05` | holdout | expectation | kotlin.test expect block | missed |
| `kotlin-test-holdout-06` | holdout | failure | kotlin.test explicit failure call | counted |
| `kotlin-test-holdout-07` | holdout | grouped | JUnit 5 grouped assertions call | counted |
| `kotlin-test-holdout-08` | holdout | timeout | JUnit 5 timeout assertion | counted |
| `kotlin-test-holdout-09` | holdout | guard | plain assert in non-test code | left alone |
| `kotlin-test-holdout-10` | holdout | identifier | variable with test in name | left alone |
| `kotlin-test-holdout-11` | holdout | literal | string literal containing test | left alone |
| `kotlin-test-holdout-12` | holdout | class | plain local class named Test | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-test-first-01` | first | assertion | PHPUnit assertSame assertion | counted |
| `php-test-first-02` | first | exception | PHPUnit expectException call | counted |
| `php-test-first-03` | first | assertion | plain PHP assert in app code | left alone |
| `php-test-first-04` | first | identifier | variable with test in name | left alone |
| `php-test-first-05` | first | import | require_once of unrelated file | left alone |
| `php-test-first-06` | first | string | string literal containing word test | left alone |
| `php-test-holdout-01` | holdout | assertion | PHPUnit strict equality assertion | counted |
| `php-test-holdout-02` | holdout | exception | PHPUnit exception expectation | counted |
| `php-test-holdout-03` | holdout | guard | plain assert in non-test code | left alone |
| `php-test-holdout-04` | holdout | identifier | variable with test in name | left alone |
| `php-test-holdout-05` | holdout | literal | string literal containing test | left alone |
| `php-test-holdout-06` | holdout | domain | HTTP header lookup named expect | left alone |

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
| `python-test-holdout-01` | holdout | declaration | unittest TestCase subclass | counted |
| `python-test-holdout-02` | holdout | assertion | unittest equality assertion | counted |
| `python-test-holdout-03` | holdout | exception | unittest raises context | counted |
| `python-test-holdout-04` | holdout | membership | unittest membership assertion | counted |
| `python-test-holdout-05` | holdout | identity | unittest None assertion | counted |
| `python-test-holdout-06` | holdout | subtest | unittest subTest context | counted |
| `python-test-holdout-07` | holdout | mock | unittest mock patch context | counted |
| `python-test-holdout-08` | holdout | runner | doctest module runner | counted |
| `python-test-holdout-09` | holdout | fixture | pytest fixture decorator | counted |
| `python-test-holdout-10` | holdout | assertion | pytest raises context | counted |
| `python-test-holdout-11` | holdout | assert | plain assert in application code | left alone |
| `python-test-holdout-12` | holdout | class | plain class named Test | left alone |
| `python-test-holdout-13` | holdout | identifier | variable containing word test | left alone |
| `python-test-holdout-14` | holdout | import | unrelated stdlib import | left alone |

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
| `ruby-test-holdout-01` | holdout | assertion | Minitest equality assertion | counted |
| `ruby-test-holdout-02` | holdout | exception | Minitest exception block assertion | counted |
| `ruby-test-holdout-03` | holdout | refutation | Minitest negative nil assertion | counted |
| `ruby-test-holdout-04` | holdout | io | Minitest stdout capture assertion | counted |
| `ruby-test-holdout-05` | holdout | failure | Minitest explicit failure call | counted |
| `ruby-test-holdout-06` | holdout | spec | Minitest spec expectation syntax | counted |
| `ruby-test-holdout-07` | holdout | hook | Minitest framework lifecycle hook | counted |
| `ruby-test-holdout-08` | holdout | expectation | RSpec expectation matcher | counted |
| `ruby-test-holdout-09` | holdout | testcase | RSpec example block declaration | counted |
| `ruby-test-holdout-10` | holdout | identifier | variable with test in name | left alone |
| `ruby-test-holdout-11` | holdout | literal | string literal containing test | left alone |
| `ruby-test-holdout-12` | holdout | import | require of unrelated stdlib module | left alone |
| `ruby-test-holdout-13` | holdout | domain | ordinary header lookup named expect | left alone |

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
| `rust-test-holdout-01` | holdout | declaration | Rust test function attribute | counted |
| `rust-test-holdout-02` | holdout | module | Rust cfg(test) module gate | counted |
| `rust-test-holdout-03` | holdout | condition | Rust cfg!(test) macro check | missed |
| `rust-test-holdout-04` | holdout | async | tokio async test attribute | counted |
| `rust-test-holdout-05` | holdout | assert | plain assert macro in runtime code | left alone |
| `rust-test-holdout-06` | holdout | struct | plain struct named Test | left alone |
| `rust-test-holdout-07` | holdout | identifier | variable containing word test | left alone |
| `rust-test-holdout-08` | holdout | import | unrelated stdlib use import | left alone |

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
| `swift-test-holdout-01` | holdout | assertion | XCTest equality assertion | counted |
| `swift-test-holdout-02` | holdout | exception | XCTest error-throwing assertion | counted |
| `swift-test-holdout-03` | holdout | unwrap | XCTest optional unwrap assertion | counted |
| `swift-test-holdout-04` | holdout | failure | XCTest explicit failure call | counted |
| `swift-test-holdout-05` | holdout | async | XCTest async expectation declaration | counted |
| `swift-test-holdout-06` | holdout | wait | XCTest wait for expectations call | counted |
| `swift-test-holdout-07` | holdout | expectation | Swift Testing expect macro | counted |
| `swift-test-holdout-08` | holdout | requirement | Swift Testing require macro | counted |
| `swift-test-holdout-09` | holdout | matcher | Nimble expectation matcher | counted |
| `swift-test-holdout-10` | holdout | guard | plain assert in non-test code | left alone |
| `swift-test-holdout-11` | holdout | identifier | variable with test in name | left alone |
| `swift-test-holdout-12` | holdout | literal | string literal containing test | left alone |
| `swift-test-holdout-13` | holdout | struct | plain struct named Test | left alone |


936 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/test.json`.
