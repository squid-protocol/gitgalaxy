<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `test_skip`

Child issue #12231 (epic #12170). Contract status `declared`; doc `docs/domain_sensor_contracts.md`.

> A marker that disables or ignores a test -- a skip decorator, an ignore attribute, a `.skip`/`xit` call form -- attached to the test it silences

Owner rulings:

- 2026-12-26 (#12170): a skip decided while the test runs (pytest.skip(), t.Skip(), assumeTrue) is a site.
- 2026-12-26 (#12170): a mock, stub, fake or spy is not a site: the test it serves still runs.

Group taxonomy: fixed 2026-12-28 by churn worker for #12231.

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-26 | hidden | gemini-4-neon-high | 63/65 (96%) | 27/65 (41%) | #12178 |
| 2026-12-29 | hidden | gemini-4-neon-high | 46/49 (93%) | 21/49 (42%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| abap | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4 | family | - | 7 | 8 | 9 | 6 | 2 |
| cobol | 2 | V2 | - | - | 8 | 7 | 0 | 15 | 0 |
| cpp | 1 | V4 | family | - | 9 | 9 | 12 | 6 | 0 |
| crystal | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4 | family | - | 9 | 9 | 12 | 6 | 0 |
| css | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| dart | 3 | V4 | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| dockerfile | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4 | family | - | 8 | 8 | 10 | 6 | 0 |
| groovy | 3 | V4 | 9/9 | 1/4 | 14 | 13 | 19 | 8 | 1 |
| haskell | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| html | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V4 | family | - | 9 | 9 | 12 | 6 | 0 |
| javascript | 1 | V4 | family | - | 9 | 9 | 12 | 6 | 0 |
| julia | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4 | family | - | 9 | 9 | 12 | 6 | 0 |
| livecode | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| m4 | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4 | 7/7 | 0/4 | 12 | 11 | 15 | 8 | 0 |
| ocaml | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4 | family | - | 8 | 8 | 10 | 6 | 0 |
| postgresql | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| powershell | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4 | family | - | 9 | 9 | 12 | 6 | 0 |
| r | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V4 | family | - | 8 | 9 | 11 | 6 | 0 |
| rust | 1 | V4 | family | - | 6 | 5 | 5 | 6 | 0 |
| scala | 3 | V4 | 7/10 | 0/4 | 14 | 14 | 20 | 8 | 4 |
| scheme | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| sqlite | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4 | family | - | 9 | 9 | 12 | 6 | 0 |
| tcl | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V4 | 9/9 | 0/4 | 13 | 13 | 18 | 8 | 0 |
| yaml | 3 | V2 | - | - | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V4 | 5/5 | 0/4 | 9 | 9 | 10 | 8 | 0 |

## Groups x languages (committed cases per group; `.` = none yet, an unanswered group)

| group | c | cpp | csharp | go | java | javascript | kotlin | php | python | ruby | rust | swift |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| call_form | 5 | 4 | 2 | 7 | 2 | 8 | 2 | 7 | 4 | 7 | . | 6 |
| conditional | 2 | 2 | 5 | 3 | 4 | 3 | 4 | 4 | 4 | 3 | 2 | 5 |
| decorator | 2 | 4 | 5 | 1 | 6 | . | 7 | . | 4 | 2 | 3 | 2 |
| other | 6 | 8 | 6 | 5 | 6 | 7 | 5 | 5 | 6 | 5 | 6 | 5 |

## Forms

Status is read from the committed case: a plant is `counted` unless it is an open xfail (`missed`); a lookalike is `left alone` unless it is an open xfail (`false hit`). The test suite makes each xfail strict.

### c

| case | set | group | form | status |
|---|---|---|---|---|
| `c-test_skip-first-01` | first | call_form | Unity TEST_IGNORE_MESSAGE macro | counted |
| `c-test_skip-first-02` | first | conditional | CMocka conditional skip macro | missed |
| `c-test_skip-first-03` | first | call_form | GLib g_test_skip call | counted |
| `c-test_skip-first-04` | first | decorator | Criterion disabled test option | counted |
| `c-test_skip-first-05` | first | other | ordinary Unity test | left alone |
| `c-test_skip-first-06` | first | other | non-test skip_header flag | left alone |
| `c-test_skip-first-07` | first | other | GCC diagnostic pragma suppression | left alone |
| `c-test_skip-holdout-01` | holdout | call_form | Unity TEST_IGNORE_MESSAGE | counted |
| `c-test_skip-holdout-02` | holdout | call_form | GLib g_test_skip | counted |
| `c-test_skip-holdout-03` | holdout | conditional | CMocka conditional skip | missed |
| `c-test_skip-holdout-04` | holdout | decorator | Criterion .disabled flag | counted |
| `c-test_skip-holdout-05` | holdout | call_form | Criterion cr_skip_test | counted |
| `c-test_skip-holdout-06` | holdout | other | ordinary Criterion test | left alone |
| `c-test_skip-holdout-07` | holdout | other | GCC diagnostic suppression | left alone |
| `c-test_skip-holdout-08` | holdout | other | fseek stream skip | left alone |

### cpp

| case | set | group | form | status |
|---|---|---|---|---|
| `cpp-test_skip-first-01` | first | call_form | GoogleTest GTEST_SKIP macro | counted |
| `cpp-test_skip-first-02` | first | other | GoogleTest DISABLED_ prefix | counted |
| `cpp-test_skip-first-03` | first | call_form | Catch2 SKIP macro | counted |
| `cpp-test_skip-first-04` | first | decorator | Catch2 hidden skip tag | counted |
| `cpp-test_skip-first-05` | first | decorator | Boost.Test disabled decorator | counted |
| `cpp-test_skip-first-06` | first | conditional | Qt Test conditional QSKIP | counted |
| `cpp-test_skip-first-07` | first | other | ordinary GoogleTest case | left alone |
| `cpp-test_skip-first-08` | first | other | std::views::drop collection skip | left alone |
| `cpp-test_skip-first-09` | first | other | maybe_unused attribute and skip flag | left alone |
| `cpp-test_skip-holdout-01` | holdout | call_form | GoogleTest GTEST_SKIP | counted |
| `cpp-test_skip-holdout-02` | holdout | other | GoogleTest DISABLED_ prefix | counted |
| `cpp-test_skip-holdout-03` | holdout | call_form | Catch2 SKIP macro | counted |
| `cpp-test_skip-holdout-04` | holdout | decorator | Catch2 dot skip tag | counted |
| `cpp-test_skip-holdout-05` | holdout | conditional | Qt Test conditional QSKIP | counted |
| `cpp-test_skip-holdout-06` | holdout | decorator | Boost.Test disabled decorator | counted |
| `cpp-test_skip-holdout-07` | holdout | other | ordinary GoogleTest case | left alone |
| `cpp-test_skip-holdout-08` | holdout | other | std::views::drop collection skip | left alone |
| `cpp-test_skip-holdout-09` | holdout | other | GCC diagnostic suppression | left alone |

### csharp

| case | set | group | form | status |
|---|---|---|---|---|
| `csharp-test_skip-first-01` | first | decorator | xUnit Fact Skip property | counted |
| `csharp-test_skip-first-02` | first | decorator | NUnit [Ignore] attribute | counted |
| `csharp-test_skip-first-03` | first | decorator | NUnit [Explicit] attribute | counted |
| `csharp-test_skip-first-04` | first | conditional | NUnit [Platform(Exclude)] | counted |
| `csharp-test_skip-first-05` | first | conditional | NUnit Assert.Ignore call | counted |
| `csharp-test_skip-first-06` | first | call_form | xUnit Assert.Skip call | counted |
| `csharp-test_skip-first-07` | first | other | LINQ Enumerable.Skip | left alone |
| `csharp-test_skip-first-08` | first | other | ordinary xUnit [Fact] | left alone |
| `csharp-test_skip-first-09` | first | other | [SuppressMessage] lint suppression | left alone |
| `csharp-test_skip-holdout-01` | holdout | decorator | xUnit Fact Skip property | counted |
| `csharp-test_skip-holdout-02` | holdout | decorator | NUnit Ignore attribute | counted |
| `csharp-test_skip-holdout-03` | holdout | conditional | NUnit Platform Exclude attribute | counted |
| `csharp-test_skip-holdout-04` | holdout | call_form | NUnit Assert.Ignore runtime call | counted |
| `csharp-test_skip-holdout-05` | holdout | conditional | NUnit Assume.That assumption skip | counted |
| `csharp-test_skip-holdout-06` | holdout | conditional | SkippableFact Skip.If runtime call | counted |
| `csharp-test_skip-holdout-07` | holdout | other | LINQ Enumerable.Skip | left alone |
| `csharp-test_skip-holdout-08` | holdout | other | SuppressMessage analyzer attribute | left alone |
| `csharp-test_skip-holdout-09` | holdout | other | ordinary xUnit test | left alone |

### go

| case | set | group | form | status |
|---|---|---|---|---|
| `go-test_skip-first-01` | first | call_form | testing.T.Skip | counted |
| `go-test_skip-first-02` | first | conditional | testing.T.Skipf conditional | counted |
| `go-test_skip-first-03` | first | conditional | testing.T.SkipNow | counted |
| `go-test_skip-first-04` | first | call_form | Ginkgo XIt skipped spec | counted |
| `go-test_skip-first-05` | first | decorator | Ginkgo Pending spec decorator | counted |
| `go-test_skip-first-06` | first | other | ordinary Go test | left alone |
| `go-test_skip-first-07` | first | call_form | Ginkgo FIt focused test | left alone |
| `go-test_skip-first-08` | first | other | filepath.SkipDir walk sentinel | left alone |
| `go-test_skip-holdout-01` | holdout | call_form | testing.T.Skip call | counted |
| `go-test_skip-holdout-02` | holdout | call_form | testing.T.SkipNow call | counted |
| `go-test_skip-holdout-03` | holdout | conditional | conditional testing.Short skip | counted |
| `go-test_skip-holdout-04` | holdout | call_form | Ginkgo XIt disabled spec | counted |
| `go-test_skip-holdout-05` | holdout | call_form | Ginkgo PDescribe pending suite | counted |
| `go-test_skip-holdout-06` | holdout | other | ordinary Go test function | left alone |
| `go-test_skip-holdout-07` | holdout | other | non-test TLS skip flag | left alone |
| `go-test_skip-holdout-08` | holdout | other | Ginkgo FIt focused test filter | left alone |

### java

| case | set | group | form | status |
|---|---|---|---|---|
| `java-test_skip-first-01` | first | decorator | JUnit 5 @Disabled annotation | counted |
| `java-test_skip-first-02` | first | decorator | JUnit 4 @Ignore annotation | counted |
| `java-test_skip-first-03` | first | conditional | JUnit 5 @DisabledOnOs | counted |
| `java-test_skip-first-04` | first | conditional | JUnit 5 @DisabledIfEnvironmentVariable | counted |
| `java-test_skip-first-05` | first | call_form | JUnit Assumptions.assumeTrue | counted |
| `java-test_skip-first-06` | first | decorator | TestNG @Test(enabled = false) | counted |
| `java-test_skip-first-07` | first | other | Stream.skip pagination | left alone |
| `java-test_skip-first-08` | first | other | ordinary JUnit @Test | left alone |
| `java-test_skip-first-09` | first | other | @SuppressWarnings lint suppression | left alone |
| `java-test_skip-holdout-01` | holdout | decorator | JUnit 5 @Disabled annotation | counted |
| `java-test_skip-holdout-02` | holdout | conditional | JUnit 5 @DisabledOnOs annotation | counted |
| `java-test_skip-holdout-03` | holdout | conditional | JUnit 5 Assumptions.assumeTrue | counted |
| `java-test_skip-holdout-04` | holdout | decorator | JUnit 4 @Ignore annotation | counted |
| `java-test_skip-holdout-05` | holdout | decorator | TestNG @Test enabled=false | counted |
| `java-test_skip-holdout-06` | holdout | call_form | TestNG SkipException throw | counted |
| `java-test_skip-holdout-07` | holdout | other | Stream.skip pagination | left alone |
| `java-test_skip-holdout-08` | holdout | other | SuppressWarnings lint annotation | left alone |
| `java-test_skip-holdout-09` | holdout | other | ordinary JUnit test | left alone |

### javascript

| case | set | group | form | status |
|---|---|---|---|---|
| `javascript-test_skip-first-01` | first | call_form | test.skip call | counted |
| `javascript-test_skip-first-02` | first | call_form | node:test describe.skip suite | counted |
| `javascript-test_skip-first-03` | first | call_form | xit call form | counted |
| `javascript-test_skip-first-04` | first | conditional | Vitest test.skipIf | counted |
| `javascript-test_skip-first-05` | first | other | node:test skip option | counted |
| `javascript-test_skip-first-06` | first | conditional | node:test t.skip call | counted |
| `javascript-test_skip-first-07` | first | call_form | it.only focus filter | left alone |
| `javascript-test_skip-first-08` | first | other | ordinary test call | left alone |
| `javascript-test_skip-first-09` | first | other | pagination skip option | left alone |
| `javascript-test_skip-holdout-01` | holdout | call_form | it.skip test call | counted |
| `javascript-test_skip-holdout-02` | holdout | call_form | describe.skip suite call | counted |
| `javascript-test_skip-holdout-03` | holdout | call_form | xit disabled test call | counted |
| `javascript-test_skip-holdout-04` | holdout | conditional | Vitest test.skipIf conditional | counted |
| `javascript-test_skip-holdout-05` | holdout | call_form | Mocha this.skip runtime call | counted |
| `javascript-test_skip-holdout-06` | holdout | other | node:test skip option | counted |
| `javascript-test_skip-holdout-07` | holdout | other | it.only focused test filter | left alone |
| `javascript-test_skip-holdout-08` | holdout | other | ordinary test declaration | left alone |
| `javascript-test_skip-holdout-09` | holdout | other | non-test skip option flag | left alone |

### kotlin

| case | set | group | form | status |
|---|---|---|---|---|
| `kotlin-test_skip-first-01` | first | decorator | kotlin.test Ignore annotation | counted |
| `kotlin-test_skip-first-02` | first | decorator | JUnit 5 Disabled annotation | counted |
| `kotlin-test_skip-first-03` | first | conditional | JUnit 5 DisabledOnOs annotation | counted |
| `kotlin-test_skip-first-04` | first | conditional | JUnit 5 Assumptions.assumeTrue | counted |
| `kotlin-test_skip-first-05` | first | call_form | Kotest xtest disabled test | counted |
| `kotlin-test_skip-first-06` | first | decorator | Kotest config enabled false | counted |
| `kotlin-test_skip-first-07` | first | other | ordinary kotlin.test case | left alone |
| `kotlin-test_skip-first-08` | first | other | Suppress lint annotation | left alone |
| `kotlin-test_skip-first-09` | first | other | Stream skip collection elements | left alone |
| `kotlin-test_skip-holdout-01` | holdout | decorator | kotlin.test @Ignore | counted |
| `kotlin-test_skip-holdout-02` | holdout | decorator | JUnit 5 @Disabled | counted |
| `kotlin-test_skip-holdout-03` | holdout | conditional | JUnit 5 @EnabledOnOs | counted |
| `kotlin-test_skip-holdout-04` | holdout | conditional | JUnit 5 Assumptions.assumeTrue | counted |
| `kotlin-test_skip-holdout-05` | holdout | call_form | Kotest xtest | counted |
| `kotlin-test_skip-holdout-06` | holdout | decorator | Kotest config enabled false | counted |
| `kotlin-test_skip-holdout-07` | holdout | other | ordinary @Test function | left alone |
| `kotlin-test_skip-holdout-08` | holdout | decorator | @Suppress lint annotation | left alone |
| `kotlin-test_skip-holdout-09` | holdout | other | List.drop collection skip | left alone |

### php

| case | set | group | form | status |
|---|---|---|---|---|
| `php-test_skip-first-01` | first | call_form | PHPUnit markTestSkipped call | counted |
| `php-test_skip-first-02` | first | conditional | PHPUnit RequiresPhpExtension attribute | counted |
| `php-test_skip-first-03` | first | call_form | Pest skip chain method | counted |
| `php-test_skip-first-04` | first | conditional | Pest skipOnWindows conditional method | counted |
| `php-test_skip-first-05` | first | call_form | Codeception scenario skip | counted |
| `php-test_skip-first-06` | first | other | ordinary PHPUnit test | left alone |
| `php-test_skip-first-07` | first | other | Pest only test focus filter | left alone |
| `php-test_skip-first-08` | first | other | Collection skip pagination call | left alone |
| `php-test_skip-holdout-01` | holdout | call_form | PHPUnit markTestSkipped | counted |
| `php-test_skip-holdout-02` | holdout | conditional | PHPUnit RequiresPhpExtension attribute | counted |
| `php-test_skip-holdout-03` | holdout | call_form | Pest skip method | counted |
| `php-test_skip-holdout-04` | holdout | conditional | Pest skipOnWindows | counted |
| `php-test_skip-holdout-05` | holdout | call_form | Codeception scenario skip | counted |
| `php-test_skip-holdout-06` | holdout | other | ordinary PHPUnit test | left alone |
| `php-test_skip-holdout-07` | holdout | call_form | Pest only focus filter | left alone |
| `php-test_skip-holdout-08` | holdout | other | Collection skip elements | left alone |

### python

| case | set | group | form | status |
|---|---|---|---|---|
| `python-test_skip-first-01` | first | decorator | unittest.skip decorator | counted |
| `python-test_skip-first-02` | first | conditional | unittest.skipIf decorator | counted |
| `python-test_skip-first-03` | first | call_form | TestCase.skipTest call | counted |
| `python-test_skip-first-04` | first | decorator | pytest.mark.skip decorator | counted |
| `python-test_skip-first-05` | first | conditional | pytest.mark.skipif decorator | counted |
| `python-test_skip-first-06` | first | call_form | pytest.skip call | counted |
| `python-test_skip-first-07` | first | other | ordinary pytest test | left alone |
| `python-test_skip-first-08` | first | other | csv skipinitialspace flag | left alone |
| `python-test_skip-first-09` | first | other | itertools.dropwhile skip | left alone |
| `python-test_skip-holdout-01` | holdout | decorator | pytest.mark.skip decorator | counted |
| `python-test_skip-holdout-02` | holdout | conditional | pytest.mark.skipif decorator | counted |
| `python-test_skip-holdout-03` | holdout | call_form | pytest.skip runtime call | counted |
| `python-test_skip-holdout-04` | holdout | decorator | unittest.skip decorator | counted |
| `python-test_skip-holdout-05` | holdout | conditional | unittest.skipIf decorator | counted |
| `python-test_skip-holdout-06` | holdout | call_form | unittest TestCase.skipTest call | counted |
| `python-test_skip-holdout-07` | holdout | other | ordinary pytest test | left alone |
| `python-test_skip-holdout-08` | holdout | other | iterator element skipping | left alone |
| `python-test_skip-holdout-09` | holdout | other | non-test skip keyword flag | left alone |

### ruby

| case | set | group | form | status |
|---|---|---|---|---|
| `ruby-test_skip-first-01` | first | call_form | Minitest skip call | counted |
| `ruby-test_skip-first-02` | first | call_form | RSpec xit skipped example | counted |
| `ruby-test_skip-first-03` | first | call_form | RSpec xdescribe skipped group | counted |
| `ruby-test_skip-first-04` | first | decorator | RSpec skip metadata option | counted |
| `ruby-test_skip-first-05` | first | conditional | Test::Unit omit_if conditional skip | counted |
| `ruby-test_skip-first-06` | first | other | RSpec fit focused test | left alone |
| `ruby-test_skip-first-07` | first | other | ordinary RSpec example | left alone |
| `ruby-test_skip-first-08` | first | other | CSV skip_blanks option flag | left alone |
| `ruby-test_skip-holdout-01` | holdout | call_form | RSpec xit | counted |
| `ruby-test_skip-holdout-02` | holdout | decorator | RSpec skip metadata | counted |
| `ruby-test_skip-holdout-03` | holdout | conditional | RSpec conditional skip | counted |
| `ruby-test_skip-holdout-04` | holdout | call_form | RSpec xdescribe | counted |
| `ruby-test_skip-holdout-05` | holdout | call_form | Minitest skip call | counted |
| `ruby-test_skip-holdout-06` | holdout | conditional | Test::Unit omit_if | counted |
| `ruby-test_skip-holdout-07` | holdout | other | ordinary RSpec example | left alone |
| `ruby-test_skip-holdout-08` | holdout | call_form | RSpec fit focus filter | left alone |
| `ruby-test_skip-holdout-09` | holdout | other | Array#drop collection skip | left alone |

### rust

| case | set | group | form | status |
|---|---|---|---|---|
| `rust-test_skip-first-01` | first | decorator | #[ignore] test attribute | counted |
| `rust-test_skip-first-02` | first | decorator | #[ignore = reason] attribute | counted |
| `rust-test_skip-first-03` | first | conditional | #[cfg_attr(..., ignore)] conditional | counted |
| `rust-test_skip-first-04` | first | other | Iterator::skip | left alone |
| `rust-test_skip-first-05` | first | other | #[allow(...)] lint suppression | left alone |
| `rust-test_skip-first-06` | first | other | ordinary #[test] function | left alone |
| `rust-test_skip-holdout-01` | holdout | decorator | ignore test attribute | counted |
| `rust-test_skip-holdout-02` | holdout | conditional | conditional cfg_attr ignore attribute | counted |
| `rust-test_skip-holdout-03` | holdout | other | Iterator::skip element skipping | left alone |
| `rust-test_skip-holdout-04` | holdout | other | allow lint suppression attribute | left alone |
| `rust-test_skip-holdout-05` | holdout | other | ordinary Rust test | left alone |

### swift

| case | set | group | form | status |
|---|---|---|---|---|
| `swift-test_skip-first-01` | first | call_form | XCTest throw XCTSkip | counted |
| `swift-test_skip-first-02` | first | conditional | XCTest XCTSkipIf conditional skip | counted |
| `swift-test_skip-first-03` | first | conditional | XCTest XCTSkipUnless conditional skip | counted |
| `swift-test_skip-first-04` | first | decorator | Swift Testing disabled trait | counted |
| `swift-test_skip-first-05` | first | conditional | Swift Testing enabled(if:) trait | counted |
| `swift-test_skip-first-06` | first | call_form | Quick xit skipped spec | counted |
| `swift-test_skip-first-07` | first | other | ordinary Swift Testing test | left alone |
| `swift-test_skip-first-08` | first | other | Quick fit focused spec | left alone |
| `swift-test_skip-first-09` | first | other | non-test skipValidation flag | left alone |
| `swift-test_skip-holdout-01` | holdout | call_form | XCTest XCTSkip | counted |
| `swift-test_skip-holdout-02` | holdout | conditional | XCTest XCTSkipIf | counted |
| `swift-test_skip-holdout-03` | holdout | decorator | Swift Testing @Test(.disabled) | counted |
| `swift-test_skip-holdout-04` | holdout | conditional | Swift Testing @Test(.enabled(if:)) | counted |
| `swift-test_skip-holdout-05` | holdout | call_form | Quick xit | counted |
| `swift-test_skip-holdout-06` | holdout | call_form | Quick xdescribe | counted |
| `swift-test_skip-holdout-07` | holdout | other | ordinary Swift Testing @Test | left alone |
| `swift-test_skip-holdout-08` | holdout | call_form | Quick fit focus filter | left alone |
| `swift-test_skip-holdout-09` | holdout | other | Collection.dropFirst skip | left alone |


163 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/test_skip.json`.
