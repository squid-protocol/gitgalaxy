---
description: "Ratification ledger for the keyword-family oracle (#8863 / #8862): each family's contract sentence beside the Python oracle's reading, with a verdict and the open owner questions."
---
# Oracle readings against the contracts (#8862, part of #8863)

The validity tool (`tests/tools/family_oracle.py`) scores a family against a one-sentence reading of its contract. This page
records, per family, the contract sentence (`gitgalaxy/standards/signal_contracts.py`), the Python oracle's sentence, and a
verdict: **aligned** (the oracle restates the contract), **realigned** or **added** (this change moved the oracle), or **open
question** (the contract is silent and only the owner can rule; the oracle's reading stands as provisional).

All 12 `draft` contracts are now `declared` (`docs/planted_family_contracts.md`, `docs/resource_family_contracts.md`,
`docs/unplanted_family_contracts.md`); none is left as a question. The five questions #8862 opened are answered by the
contracts (rows below). Scores are from the self-scan DB at this commit (29,706 Python functions; exploratory, not a pinned corpus).

| family | contract status | contract | Python oracle reading | verdict | note |
|---|---|---|---|---|---|
| `branch` | stated | A keyword or operator that opens a runtime choice between control-flow paths: the choosing construct or one of its alternative arms | decision points: if/elif arms, loops (a comprehension's `for` included), conditional expressions, comprehension filters (not boolean operators: those are short_circuit's, corollary 0; not except handlers, assert, return or break: corollaries 1 and 3) | realigned | Boolean operators dropped from the oracle: they are `short_circuit`'s since #8939 (branch contract corollary 0). The 0.80 precision the oracle first showed was the oracle's: it skipped a comprehension's `for`, a loop the engine and the contract count (traced 2026-11-25); counting each comprehension generator as a loop gives 1.00 / 0.98 on the self-scan DB (16,279 oracle functions, 16,566 engine). About 290 engine-only functions remain, not traced. |
| `short_circuit` | declared | A boolean operator whose right operand is evaluated only when the left does not already decide the result: `&&`/`//`, `and`/`or`, `and then`/`or else`, and the shell's `&&`/`//` chaining | boolean operators whose right operand is evaluated only when the left does not decide: and, or | added | New oracle family, `and`/`or` operands. Self-scan DB: 1.00 / 0.96. |
| `args` | stated | The parameters a callable declares | declared parameters | aligned | The oracle sentence restates the contract for Python. |
| `closures` | declared | The syntax that opens an anonymous callable -- a lambda, arrow function, block literal or inline callback -- at the point it is defined | anonymous callables: lambdas (nested named functions are declarations, not closures) | aligned | Lambdas only; a nested def is a declaration (answers #8862 question 3). |
| `comprehensions` | declared | A collection-transform expression -- a comprehension, a map/filter/fold/for-each call, or an inline iteration form -- at its invocation | comprehensions, generator expressions and map/filter/reduce calls | open question | The oracle counts generator expressions; the contract says "a comprehension, a map/filter/fold/for-each call, or an inline iteration form", which neither names nor excludes them. Owner to rule. `lazy_evaluation` excludes them (contract). |
| `decorators` | declared | A metadata attribute attached to the declaration it precedes -- an annotation, attribute, pragma or directive line -- in the language's attribute syntax | decorators on the function itself | aligned | The oracle sentence restates the contract for Python. |
| `io` | stated | An operation that moves data between the program and a system outside its own runtime | opens or reads/writes a file, lists or globs a directory (not path string work, not process exit) | aligned | The oracle sentence restates the contract for Python. |
| `regex_execution` | declared | A site that evaluates a regular expression -- a match, substitution or split operator, a regex constructor or compile/exec call -- at its invocation | evaluates a regular expression: re.* module calls or a match/search/fullmatch/finditer/findall/sub/subn call | aligned | The oracle sentence restates the contract for Python. |
| `time_date_logic` | declared | A site that instantiates or computes with a clock or calendar value -- a now/time/date constructor, duration arithmetic, a formatting or timezone call -- at its invocation | instantiates or computes with a clock or calendar value: now/time/date constructors, durations, formatting and timezone calls | aligned | The oracle sentence restates the contract for Python. |
| `serialization_parsing` | declared | A call that encodes to or decodes from a structured interchange format -- JSON, XML, YAML, CSV, protocol buffers, a marshal or unmarshal -- at its invocation | encodes to or decodes from a structured interchange format: json, yaml, csv, xml, pickle, marshal, protobuf calls | aligned | JSON, YAML, CSV, XML, pickle and marshal (answers #8862 question 1; the rule was fixed by #8882). |
| `high_risk_execution` | stated | A SITE THAT HANDS CONTROL OUT OF THE PROGRAM'S OWN SEMANTICS -- it ends or halts the process, runs text or another program as code, loads or rewrites executable code at run time, destroys a whole store the program does not own, or steps outside the runtime's protections -- in the primitive's own invocation or statement form. | hands control out of the program's semantics: eval, exec, subprocess calls, os.system, process exit | aligned | The oracle sentence restates the contract for Python. |
| `thread_sleeps` | declared | A call that blocks the current thread or schedules a forced delay -- a sleep, a timed wait, a timeout-driven deferral -- at its invocation | blocks the thread or forces a delay: sleep calls | aligned | The oracle sentence restates the contract for Python. |
| `panics_and_aborts` | declared | A statement that ends the current execution context by raising or aborting -- a throw or raise, a panic, an unreachable marker, a fatal-error, revert or process-exit call -- in statement or call form | ends the execution context: raise statements and process-exit calls | aligned | `raise` and process exit count; `assert` is not an abort (owner ruling 2026-11-24, #8862): the engine counting it is the defect (#8868). |
| `debug_prints` | declared | A site that writes text to the console or a diagnostic stream for a developer to read while the program runs -- a print, echo, dump or trace call -- in its own call or statement form; output addressed to a file or writer, and structured logging (telemetry), are not sites | ad-hoc debug output: print calls | aligned | A print call to the console; output addressed to a writer is excluded by the contract (answers the Go `Fprintf` row of #8868). |
| `explicit_casts` | declared | A site that converts a value's type explicitly -- a cast expression, a conversion call or a cast keyword -- in cast form | explicit type conversion: int, str, float, bool, bytes, list, dict, set, tuple calls | aligned | The oracle sentence restates the contract for Python. |
| `bitwise_ops` | declared | A bitwise operator applied between value operands -- shift, and, or, xor, or the unary complement -- in operator position | bitwise operators in operator position: << >> ^ & / ~ | aligned | The oracle sentence restates the contract for Python. |
| `lazy_evaluation` | declared | A deferred-execution construct at its site -- a yield statement, a generator or iterator type annotation, an async-generator form | deferred execution: yield / yield from, or a Generator / Iterator annotation (generator expressions are not listed in the contract) | aligned | yield or a Generator/Iterator annotation; generator expressions are not listed (answers #8862 question 2). |
| `telemetry` | declared | A call that records a log line, a metric or a trace through a logging or observability framework, as opposed to a bare print to standard output -- in the framework's own call form | logger calls | aligned | Logger calls; the #9207 contract fixes telemetry as framework logging, metrics and traces (answers #8862 question 5). Python over-counts (precision 0.22 on the self-scan DB): an engine gap, not a reading. |
| `concurrency` | declared | A site that starts, schedules, awaits or hands off work to run concurrently with its caller -- an async or await keyword, a task, thread, goroutine or promise constructor, an executor or timer submission -- in its own keyword or call form | threads, pools, processes, queues, executor submits | aligned | The oracle sentence restates the contract for Python. |
| `sync_locks` | declared | A site that acquires, releases or wraps a mutual-exclusion or atomic-ordering primitive so that threaded code does not race -- a lock or unlock call, a mutex, semaphore or synchronized region, an atomic operation -- in its own invocation form | locks, semaphores, acquire and release | aligned | The oracle sentence restates the contract for Python. |
| `globals` | stated | A declaration of a binding with program lifetime -- file, module, class-static or process scope -- or a read or write of the process's ambient environment through its named handle | global / nonlocal statements and reads of os.environ, sys.argv, sys.path | aligned | The oracle sentence restates the contract for Python. |
| `import` | stated | A statement or directive that binds an external unit -- a module, package, header, library, file, stage or base image -- into the current unit, in the language's own dependency form | import statements inside the function | aligned | The oracle sentence restates the contract for Python. |
| `cleanup` | stated | A SITE THAT EXPLICITLY DESTROYS STATE OR RELEASES A HELD RESOURCE -- a deallocation or finalization call, a handle or connection close, removal of external state the program owns, or the opener of a guaranteed-teardown region -- in call or statement form. | destroys state or releases a held resource: with blocks, try/finally, close/remove/unlink/rmtree calls, del | aligned | with, try/finally, del and close/remove calls match the contract wording; Python recall is low (0.15 on the self-scan DB): an engine gap (answers #8862 question 4). |
| `doc` | declared | A comment block in the language's structured documentation form -- the form a documentation tool or IDE parses, such as a doc comment, a docstring or a tagged block -- read from the comment surface | has a docstring (structured documentation) | aligned | Python docstrings count. Owner ruling 2026-11-24 (#8862): `doc` is the structured form each language's tools read; a language with none is N/A, not "any comment". |
| `test` | stated | A site that engages a testing framework: a test-case or fixture declaration, a framework assertion or expectation, or the framework named as such | a site that engages a testing framework: a `test_` case declaration, a unittest `self.assertX(` call, a framework or mock object (unittest, pytest, TestCase, fixture, patch, Mock), one site per import line or dotted chain (not the bare `assert` statement: safety's, corollary 1) | added | First parser oracle for `test` (#11121). The contract's unit is a site, so the oracle counts sites, not test functions; bare `assert` is safety's (C1) and stays out. JavaScript, TypeScript, Go, Java, Rust, Kotlin, C#, PHP, Ruby, Swift and C++ are read by tree-sitter (below); other languages are open slices of #11121. |
| `state_mutation` | stated | A statement that writes a new value into state that already exists | a write into state that already exists: rebinding a name its scope already bound, an augmented assignment, an attribute or item assignment, a write to a `global` / `nonlocal` name, an in-place container mutator call (not the first binding of a name, not an annotated declaration, not the `global` statement itself) | added | #11124: a write to an existing binding, not a first binding. Ruled 2026-12-23: the Python contract excludes a first binding too, replacing #2817, and the engine follows it (`state_mutation_rule_contract.md`, "First bindings"). |
| `immutability_locks` | stated | AN ADDED MARKER OR LOCK CALL THAT PREVENTS A BINDING OR VALUE FROM BEING CHANGED AFTER INITIALISATION, WHERE THE LANGUAGE'S DEFAULT WOULD PERMIT IT -- a modifier or qualifier on an otherwise-mutable declaration, a restricted constant-declaration form distinct from the general-purpose binding, a runtime lock call, or an immutable reference pin; the language's ordinary binding keyword is a binding choice, not a lock, and a language whose bindings are immutable by default records the stated absence. | a marker or call that keeps a binding or value from changing: a `Final` annotation, a `frozenset(..)` or `MappingProxyType(..)` call, `@dataclass(frozen=True)` (not `@final`, which locks a class or a method) | added | #11124. An annotation that only names an immutable type (`x: frozenset[str]`) is no site: it locks no binding. Parser cells (`docs/immutability_locks_rule_contract.md`): c, cpp, csharp, dart, go, java, javascript, php, python, rust, typescript. |
| `encapsulation` | stated | A declaration-position marker that excludes a name from the public surface, in the language's own morphology | Declaration-position markers that keep a name out of the public surface (#2766): a `_name` def or class and a `self._x` / `cls._x` binding; a dunder or a use of the name declares nothing | added | #11124: the first parser cell for this family. A plain local `_x = ...` declares no member (C4) |
| `pointers` | declared | A site that takes, holds or dereferences a raw memory address -- an address-of, a pointer declaration or dereference, an unsafe pointer or raw-handle type -- in the language's pointer syntax | a site that takes, holds or dereferences a raw memory address through `ctypes` (by the file's import), cffi's `ffi` or numpy's `.ctypes.data` (not `cast`: safety's, not `ffi.new`: memory_alloc's) | added | #11125. A name is a site by what the file's import binds it to. A bare `pointer(` is read only when imported from `ctypes`. |

## Non-Python oracles (tree-sitter)

`family_oracle_ts.py` holds one sentence per family for every language it scores (Go, Java, JavaScript, TypeScript, Rust, C, C++ and
the per-language specs in `family_oracle_specs_a.py` / `family_oracle_specs_b.py`: C#, Kotlin, Swift, Scala, Ruby, PHP, Lua, shell).
A language whose spec lists a family in `skip_families` has no oracle for it. Since #9256 these oracles count boolean operators under
`short_circuit`, not `branch`, as the branch contract's corollary 0 says.

| family | tree-sitter oracle reading | verdict | note |
|---|---|---|---|
| `branch` | decision points: if/else arms, loops, case/default arms, conditional expressions (not && and //: those are short_circuit's, corollary 0; not catch handlers, goto, return or break: contract corollaries 1 and 3) | realigned | Boolean operators moved to `short_circuit` (branch corollary 0, #8939) by the slice-1 change (#9256). Cells in `tests/family_validity_baseline.json` predate it (see below). |
| `short_circuit` | boolean operators whose right operand is evaluated only when the left does not decide: && // and or | added | New tree-sitter family, as the Python oracle's since #9252: `&&`, `||`, `and`, `or`. |
| `state_mutation` | a re-assignment (plain, compound, `++` / `--`), a `delete`, or an in-place container or structure mutator call (not a declaration with an initializer, a default value or a field initializer) (Java, JavaScript, TypeScript, Kotlin, Swift, Scala) | added | #11124's write to an existing binding; a declaration with an initializer is not a write (corollary 1). |
| `encapsulation` | a non-public modifier (Java, C#, PHP, TypeScript), a `#name` member declaration (JavaScript, TypeScript), a restricted `pub(...)` (Rust), a file-scope `static` (C, C++), a `private:` / `protected:` label (C++), the function's own lowercase name outside `package main` (Go), a non-public modifier (Swift with `fileprivate` and `internal`, Kotlin, Scala, Apex, Solidity), a receiverless `private` / `protected` (Ruby), the function's own `_name` and `@protected` (Dart), an ivar `@private` / `@protected` / `@package` (Objective-C) | added | #11124: a use of a hidden name, a function-local `static` (storage, C4) and a public marker are none. The C++ rule counted labels only and missed every file-scope `static` function (recall 0.00, 28 sites); fixed here. |
| `args` | declared parameters | aligned | Restates the stated contract (`args`): the parameters a callable declares. C++ also counts the implicit parameters `_extra_params` adds. |
| `closures` | anonymous callables: function literals, lambdas, arrow functions, closures | aligned | Restates the contract's anonymous callable (lambda, arrow function, block literal). A named nested function is a declaration, not a closure. C++ skips the family (`skip_families`): no oracle. |
| `decorators` | annotations, attributes or decorators on the function | aligned | Restates the contract: a metadata attribute attached to the declaration it precedes (annotation, attribute, decorator); the oracle reads those preceding the function node, comments skipped. Go (#8868): its attribute syntax is a `//go:` pragma line directly above the function (`//go:noinline`; a blank line detaches it, so a file-level `//go:build` is not the function's) and a tagged struct field in the function body; the earlier "Go has no decorators" reading is retracted. The engine rule counts neither pragmas nor (inside a unit) tags the oracle finds: the cell reads dead on the pinned crucible. |
| `panics_and_aborts` | throw / panic / unreachable marker / process exit | aligned | Owner ruling 2026-11-24 (#8862): `assert` is not an abort, so the oracle omits it (C precision 0.48 is the engine counting it, #8868). If wanted it becomes its own family. |
| `bitwise_ops` | bitwise operators in operator position: << >> ^ & / ~ (and the compound assignments) | aligned | Same operators as the contract (shift, and, or, xor, complement) in operator position; the compound assignments (`<<=`, `&=`) are the oracle's addition, the contract names the operators only. C++ re-reads `std::cout <<` / `cin >>` chains as a stream write or read, not a shift (`CppOracle`). |
| `debug_prints` | ad-hoc debug output to the console | aligned | Since #9276 the C and C++ oracles count `fprintf` / `vfprintf` / `fputs` / `fputc` / `putc` only addressed to stdout or stderr, as the contract excludes a file or writer. Go's `Fprintf` is excluded (#8868). |
| `thread_sleeps` | sleeps and timed waits | aligned | Sleep calls and timed waits match the contract's sleep, timed wait and timeout-driven deferral; the per-language callee lists are the author's reading, a second reading of the contract and not independent proof. |
| `regex_execution` | evaluates or builds a regular expression | aligned | Evaluating or constructing a regular expression matches the contract's match, substitution, split operator or constructor/compile call. C++ adds the `std::regex` constructor (`_CTOR_REGEX`). |
| `time_date_logic` | instantiates or computes with a clock or calendar value: now/time/date constructors, durations, formatting | aligned | Clock and calendar constructors, durations and formatting match the contract; callee lists per language are the author's reading. |
| `io` | opens or reads/writes a file or a network connection | aligned | A file or network connection is a system outside the runtime, so the sentence restates the stated `io` contract for those; console output is `debug_prints`'s. C++ adds the `std::ifstream` / `ofstream` / `fstream` constructors and `cin >>`. |
| `doc` | structured documentation directly above (/** */, ///, godoc) | aligned | Owner ruling 2026-11-24 (#8862): the structured form each language's tools read (`/** */`, `///`, godoc declaration comments); a language with none is N/A. The JS/TS engine rule does not count any comment (a `/** */` block or a bare JSDoc tag only). The JS over-count (0.60 precision) was the oracle: a JS doc above `export default function`, `const f = () =>`, `key: function`, a class field or `a.b = function` was read as undocumented (TS had the wrapper walk, #9347); JS now has it (0.86 on the pinned crucible, #8868). The 25 left are a class doc read as the constructor's, a doc on an outer object property, and a Flow-annotated file the grammar cannot parse. |
| `test` | a site that engages a testing framework: a `describe` / `it` / `test` declaration (with `.only` / `.skip` / `.each` chains), a `beforeEach`-style hook (also in `QUnit.module` options or on its `hooks`), `expect`, `assert.x(`, a framework object (jest, vitest, vi, mocha, cy, playwright, QUnit) or a framework import, one site per chain or import line (not the bare `assert(`: safety's, corollary 1) | added | JavaScript and TypeScript only (#11121). Restates the `test` contract's site. Not read: mocha's bare `before` / `after` (everyday words, C3), `suite(`, a node:test context's `t.test` / `t.assert.x`, sinon objects. TypeScript's cell is measured on vue (unpinned: the crucible has no instance), 134 / 134; nest cross-checks at 11 / 11 once member headers (`public test(`) stopped counting (#11125). JavaScript's (#11125) is measured on express (unpinned), 12 / 12 functions; mediawiki's QUnit tests cross-check. The oracle does not read supertest's `.expect(` chains, which the engine counts. |
| `test` | a site that engages a testing framework: a function taking `testing.T` / `B` / `F` / `M` / `TB` or a no-argument `TestX` suite method (one per declaration), a failing, case or fixture call on a testing value (`t.Errorf`, `t.Run`, `t.Cleanup`), or a call through a testing framework's imported package (`assert.X(`), one site per chain | added | Go only (#11121). Restates the `test` contract's site; `t.Log` / `Skip` / `Helper` / `Parallel` and timers are not sites. Not read: `ExampleXxx` (the oracle sees no filename), testify suite value calls (`s.Equal`, `s.T().Errorf`), mock-object methods (`m.On`), dot-imported ginkgo / gomega, `httptest`. |
| `test` | a site that engages a testing framework: a test, fixture or mock annotation, a JUnit 3 `testX()` method of a `TestCase` subclass, a framework assertion call, an expectation or stubbing word bound by a framework static import (`verify`, `when`, `mock`, `fail`), or a call on a framework class, one site per chain (not the `assert` statement: safety's, corollary 1; not argument matchers) | added | Java only (#11121). Restates the `test` contract's site; a project helper the file declares (`assertEagerContext`) is not one. Not read: `@Disabled` / `@Ignore` / `@Nested` marks, fields outside a method (`@Rule`, `@Mock`), an `assert*` or static word inherited from a project base class, AssertJ soft assertions (`softly.assertThat`), MockMvc's `andExpect`. |
| `test` | a site that engages a testing framework: a test, bench, case, fixture or mock attribute (`#[test]`, `#[tokio::test]`, `#[cfg(test)]`, `#[rstest]`, `#[automock]`), `assert!` / `assert_eq!` / `assert_ne!`, a framework macro or call (tokio_test, serde_test, mockall, proptest and the like) named by its crate or bound by a `use`, also inside another macro's token tree (not `debug_assert!`: safety's, corollary 1; not matchers) | added | Rust only (#11121). Restates the `test` contract's site; a macro the file declares is its own. Not read: `#[ignore]`, `#[cfg_attr(.., test)]`, `#[cfg(test)]` on a `mod` (outside any function), a `#[test]` written inside a macro's token tree, the generated `MockX` type of `#[automock]`. |
| `test` | a site that engages a testing framework: a test, fixture or mock annotation, a JUnit 3 `testX()` method of a `TestCase` subclass, a framework assertion call, a mocking, stubbing or `should...` word bound by a framework import (`verify`, `every`, `mockk`, `shouldBe`), or a call on a framework class, one site per chain (not `assert` / `check` / `require`: safety's, corollary 1; not argument matchers) | added | Kotlin only (#11121). Restates the `test` contract's site; a function the file declares is not one. Not read: Kotest / Spek DSL cases in a class's constructor lambda and fields outside a function (`@Rule`, `@MockK`), `@Disabled` / `@Ignore` / `@Nested` marks, an `assert*` inherited from a project base class, AssertJ soft assertions, MockMvc's `andExpect`, Kotest's dotted `x.should(m)` (the infix form is read). |
| `test` | a site that engages a testing framework: an xUnit, NUnit or MSTest test or fixture attribute, a call on a framework assertion class (`Assert.`), a mock created (`new Mock<T>()`, `Mock.Of`, `Substitute.For`), or a Moq, NSubstitute, FluentAssertions or Shouldly word bound by its `using`, one site per chain (not `Debug.Assert` / `Trace.Assert` / `Contract.Assert`: safety's, corollary 1; not data-row attributes or argument matchers) | added | C# only (#11121). Restates the `test` contract's site; a class the file declares or aliases to something else is not the framework's. Attributes and `Assert.` need no `using` (it may be a `global using` elsewhere). Not read: class-level attributes (outside any function), a `using static` assertion (`Equal(a, b)`), a target-typed `new()` mock, `.Should` / `.Setup` words whose `using` is only global, AutoFixture. |
| `test` | a site that engages a testing framework: a PHPUnit test or fixture method of a test class (`testX`, `#[Test]`, `@test`, `setUp`), a framework assertion or expectation call, a PHPUnit, Mockery or Prophecy mock or stubbing word, or a bare Pest call, one site per chain (not the `assert()` statement: safety's, corollary 1; not argument matchers or data providers) | added | PHP only (#11121). Restates the `test` contract's site. A test class extends `*TestCase` / `*TestBase`, or is named `*Test(s)` / `*TestCase(s)` / `*TestBase`, or is a `*Test*` / `*Mock*` / `*Spy*` trait; production `$this->assertX()` and `fail()` are not sites. An `assert*` / `expect*` method inherited from a project base class counts (the file cannot say who declares it), unlike Java's reading. Not read: top-level Pest closures, a project's own mock builders (`createNoOpMock`), a test-support class or trait named otherwise. |
| `test` | a site that engages a testing framework: a test or fixture method of a test class (`test_x`, `setup`, `teardown`), a Minitest or Rails assertion (`assert*`, `refute*`, `flunk`, `must_*` / `wont_*`), an RSpec expectation, double or DSL call, a Mocha or Minitest mock or stubbing word, one site per chain (not argument matchers, and not `skip`: test_skip's) | added | Ruby only (#11121). Restates the `test` contract's site. A test context is a class extending `*TestCase` / `*Test` / `*Spec` (and the Integration / SystemTestCase forms), a class or module named `*Test(s)` / `*TestCase(s)` / `*TestHelper(s)` / `*Assertions` / `*Spec`, one that itself defines an asserting `test_*` method (a shared-test module), or a `describe` / `context` block; production `assert_valid_keys` and `before` methods are not sites. A method name the file declares is its own. Not read: class-level `test "x" do` / `it` / `setup` blocks (outside any method), a test support module named otherwise (`EncryptionHelpers`), custom matchers, `Test::Unit`'s and FactoryBot's words. |
| `test` | a site that engages a testing framework: a `@Test` / `@Suite` attribute, an XCTest case (`testX()`) or fixture (`setUp` / `tearDown`) method of a test class, an `XCT...` call, an expectation word of XCTest or Swift Testing bound by its import (`expectation`, `wait(for:)`, `fulfillment(of:)`, `measure`, `Issue.record`, `confirmation`), or `#expect` / `#require`, one site per call (not `assert` / `precondition`: safety's, corollary 1; not `XCTSkip`: test_skip's) | added | Swift only (#11121). Restates the contract's site; a test class is an `XCTestCase` / `*TestCase` subclass, or a `*Test(s)` class or extension in a file that imports XCTest. `XCT...` is XCTest's own vocabulary plus `XCTAssert...` helpers, so a library's own `XCT` type does not count; a name the file declares is its own. Not read: `.fulfill()` (the receiver's type is not known), a type-level `@Suite` (outside any function), a framework type named only in an annotation, `super.setUp()`, `wait` / `measure` on a receiver other than `self`. Known limit: where tree-sitter-swift misparses a method, that node runs on and takes the later sites (one `swift-nio` helper) |
| `test` | a site that engages a testing framework: a test or fixture declaration (`TEST`, `TEST_F`, `TEST_P`, `TYPED_TEST`, `TEST_CASE`, `BOOST_*_TEST_CASE`, `TEST_METHOD`, `SetUp` / `TearDown` of a `testing::Test` class), a GoogleTest, Boost.Test, CppUnit, CUnit or gMock assertion or expectation, an `EXPECT_*` / `ASSERT_*` helper in a test file, a `CHECK` / `REQUIRE` / `SECTION` / `EXPECT` word bound by its framework's include, or the `testing::` framework named, one site per call (not `assert` / `static_assert`: safety's, corollary 1) | added | C++ only (#11121). Restates the contract's site; a name the file `#define`s is its own, and a bare `CHECK` without a Catch2 or doctest include is a runtime guard (glog). A `TEST(Suite, name)` body is matched under `name`, as the engine names it. Not read: assertions inside a `#define` body, a Catch2 `TEST_CASE("text") {}` body (parsed as a statement and a block, not a function), a call tree-sitter cannot parse (a macro taking type names). |
| `test` | a site that engages a testing framework: a test or fixture declaration (`TEST`, `START_TEST`, Criterion `Test`, a cmocka `void f(void **state)`, a Unity `setUp` / `tearDown`), a cmocka, Unity, Check, CUnit or Criterion assertion, mock, registration or runner call, or an `EXPECT_*` / `ASSERT_*` macro in a file that includes a framework, one site per call (not `assert` / `static_assert`: safety's, corollary 1) | added | C only (#11121). Restates the contract's site; a name the file `#define`s is its own, and in a file with no framework include a function it defines is too. `mock()` / `fail()` count only as the empty call. Block macros without `;` (`*_BEGIN` / `*_END`, `END_TEST`) are blanked before parsing. Measured on Unity and cmocka (not pinned). Not read: a `void test_x(void)` name alone, Check's `fail("msg")`. The engine cannot tell a project's own function of a framework name (`expect_string()`) from the framework's, nor a library's definitions from calls. |

Per-language readings that differ from the shared sentence:

| language | reading | verdict |
|---|---|---|
| C#, PHP | `??` and `??=` stay under `branch` (value-selection operators; the short_circuit contract does not name them) | open question (owner) |
| Ruby | `\|\|=` and `&&=` count under `short_circuit`; `rescue` / `ensure` are handlers, not branches (corollary 1) | aligned |
| Ruby | `bitwise_ops` (#12200): `&` / `\|` with an array literal on either side is a set operation, not a mask; `1 << n` is a shift wherever it stands. Not separable without types: `x << 3` as a statement (an append in rails' tests, a shift elsewhere) | aligned |
| Java | `time_date_logic` (#12205): a name only java.time has (`plusDays`, `isBefore`, `atZone`) counts on any receiver; `plus`, `minus`, `until`, `format`, `parse`, `toMillis` and the like only on a value the file declares, or a call it can see returns, as a time type. fineract's `Money.plus` is not a site | aligned |
| Kotlin, Swift | conjunction and disjunction nodes count under `short_circuit` | aligned |
| Scala | a `case` clause under a `catch` is a handler, not a decision (corollary 1) | aligned |
| C++ | `std::cout <<` / `std::cerr <<` / `clog <<` chains count as one `debug_prints` (and no `bitwise_ops`); `cin >>` as one `io`; a `<<` chain holding a string literal is a stream insertion, never `bitwise_ops`; `(Type)&x` (tree-sitter reads it as a binary `&`) is a cast, not `bitwise_ops`; member `.` / `->` calls, qualified socket verbs and `std::bind` are not `io` (#9335); an attribute on a local declaration (`[[maybe_unused]] auto x = ...;`) is a `decorators` hit, the contract's declaration the attribute precedes, while a standalone `[[fallthrough]];` statement is not (#9335); `catch` is a handler, not a branch (corollary 1); no `closures` oracle | aligned |
| shell | `&&` / `\|\|` list chaining counts under `short_circuit` | aligned |
| shell | `test`: every shunit2 `assert*` / `fail*` command is a site; `fail`, `test*` / `setUp` declarations and the `. shunit2` line only in a file that sources shunit2; `run`, `load`, `skip`, `bats_*`, `assert_*` / `refute_*` and `setup` / `teardown` only in a bats file; a function the file defines itself is not a framework word; `.bats` files are read (#11125) | aligned |
| Dart | only `test` and `state_mutation` have an oracle. `state_mutation` (#11125): an assignment (compound, destructuring and cascade ones too), `++` / `--`, an in-place collection mutator called on a receiver (not `add(Duration)`, nor `replaceRange`, which `String` shares) and `setState` / `notifyListeners` / `markNeedsBuild`. `test`: in a file importing `package:test`, `flutter_test`, mockito or mocktail, one site per call chain (`test`, `group`, hooks, `expect*`, `verify*`, `find.x(`, `WidgetTester` actions); a chain inside another site's arguments is not a second site, a closure body starts over (#11125) | aligned |
| Lua | `state_mutation` (#11125): an assignment outside a `local` declaration (multiple targets too) and a call of `table.insert` / `remove` / `move` / `sort`; a table-constructor field is not a write. The cell over-counts (0.80 precision, 0.99 recall): a function's span holds its own `name = function` header, which the rule reads and the parser's function node does not, and one line cannot tell a last table field from a write | stated |
| PowerShell | `state_mutation` (#11125): every assignment (no declaration keyword, as PHP, Ruby and shell), `++` / `--`, `Set-Variable`, and an in-place collection mutator on a receiver (`.Add`, `.Remove`, `.Push`, `[array]::Sort`, ...). Parameter defaults, class property initializers and `$null = ...` are not writes. One line cannot tell a `param()` block's last default (no trailing comma) from a write | stated |
| Julia | `state_mutation` (#11125): a compound or broadcast assignment, a call of a `!` function, and a plain assignment into an element, a field, a `global` or `@.`, or to a name already bound and still visible (not one local to another loop, block, closure or `if` branch). First bindings, `local`, `const`, keyword arguments, NamedTuple fields and method definitions are not writes. A scope filter (`julia_first_binding`) tells a plain re-binding from a first one; what is still missed is mostly `!` calls and element targets written over several lines or with nested brackets (0.90 recall, 1.00 precision) | stated |
| Nim | `state_mutation` (#11125): an assignment statement (plain or compound), `inc` / `dec` / `incl` / `excl` and the standard in-place mutators in any call spelling (`s.add(v)`, `s.add v`, `add(s, v)`, `x.inc`). `var` / `let` / `const` lines and named arguments are not writes. A bare `x = v` counts unless a `var` / `let` / `const` / `type` / `using` / `enum` section or a preceding `(` `[` `{` `,` `;` makes it a declaration or a named argument (`nim_declaration` scope filter). The rule leaves out a write in a one-line routine body; most other misses are functions the engine cuts at a nested routine (0.99 recall, 0.99 precision) | stated |
| R | `state_mutation` (#11125), read as Julia (no declaration keyword): `<<-` / `->>`, `assign()`, `:=` inside `[..]`, a write into an element, field, slot or replacement function (`names(x) <- v`), and an assignment to a name its function already bound (parameter, earlier assignment or loop variable, not one in another `if` branch). A first binding and a named argument are not. The rule sees a plain re-binding only when the value reads the name (`x <- c(x, v)`), and does not see `:=` or a `->` into a field (0.80 recall, 0.97 precision) | stated |
| Tcl | `state_mutation` (#11125): Tcl has no declarations, so every `set name value` writes (`set name` alone reads), with `incr`, `append`, `lappend`, `lset`, `dict set` / `lappend` / `incr` / `append` and `array set`. `variable` and `global` are not writes. Left open: `dict unset` / `array unset` (`cleanup` owns `unset`), `dict update` / `with`, and a name that is itself substituted (`set $name v`), which the grammar does not parse (0.99 recall, 0.97 precision) | stated |
| Fortran | `state_mutation` (#11125): an assignment or pointer association statement and a `do` loop's control variable; an initializer in a declaration is not a write. Open in the rule (0.97 recall, 0.96 precision): `=>`, a statement after `if (...)` on its line or after `;`, and a keyword argument that starts a continuation line reads as a write | stated |
| Apex | `state_mutation` (#11125): an assignment (compound ones too), `++` / `--`, `insert` / `update` / `upsert` / `merge` (statement or `Database.` call) and a `List` / `Set` / `Map` mutator or `SObject.put` on a receiver. A declaration with an initializer and a `new T(F = v)` field are not writes; `delete` / `undelete` are `high_risk_execution`'s and `.clear()` is `cleanup`'s. Open in the rule: a SOQL condition on its own line (`Name = 'x'` under `WHERE`) reads as a write | stated |
| Solidity | `state_mutation` (#11125): an assignment (compound and tuple ones too), `++` / `--`, a Yul `x := y` and a storage array's `.push` / `.pop`; a `mapping(a => b)` arrow, a declaration with an initializer, a Yul `let` and `delete` (`cleanup`'s) are not writes. Open in the rule: a tuple assignment broken over lines, and a Yul assignment after another statement on the same line | stated |
| Ada | `state_mutation` (#11125): an assignment statement (whole object, component, slice, `.all`) and an `Ada.Containers` mutator called with arguments (`Append`, `Insert`, `Replace_Element`, ...). A declaration with an initializer and a named association are not writes; `Unchecked_Deallocation` / `Finalize` are `cleanup`'s. Open in the rule: a mutator whose `(` is on the next line, and a user function that shares a mutator's name (`Replace`). Recall 0.88 (precision 0.995) is attribution, not the rule (0.98 on raw text): the oracle counts a nested subprogram's writes in the outer one too, the engine only in the inner | stated |
| Objective-C | `state_mutation` (#11125): an assignment (compound too), `++` / `--` and a message that writes its receiver (`set...:`, the Foundation mutable collection and string mutators, `removeAllObjects` and the other argument-less ones). A declaration with an initializer is not a write; `dealloc` / `release` / `free` are `cleanup`'s (0.996 recall and precision) | stated |
| Perl | `state_mutation` (#11125): an assignment (compound and list ones too) outside a `my` / `our` / `state` / `local` declaration, `++` / `--`, `push` / `pop` / `shift` / `unshift` / `splice` on a named array, a hash or array `delete`, lvalue `substr`, `s///`, a rewriting `tr///` / `y///`, `chomp` / `chop`. A bare `shift` (unpacking `@_`) is a read; `undef` is `cleanup`'s. Open: a list assignment broken over lines, `tr` with other delimiters, and, in the engine only, a function whose sole write is an `s///` scores 0 (measured on a probe; the rule matches the raw text, and the older rule had the same miss) (0.97 recall, 1.0 precision) | stated |

The non-Python `branch` cells in `tests/family_validity_baseline.json` were measured before this realignment and there is no
`short_circuit` cell yet: they are rescanned per corpus (`family_oracle.py --lang X --corpus NAME --update-baseline`), not here.

## `class_start` (scored per file)

`family_oracle_declarations.py` (#11122). A type declaration usually encloses functions, so this family is scored per file
against `file_data.struct_class_start`, not per function: each file scores the smaller of the parser's and the engine's
count. Counts cannot show that a hit is the same declaration, so recall and precision are upper bounds.

| family | contract status | contract | oracle reading | verdict | note |
|---|---|---|---|---|---|
| `class_start` | stated | The declaration of a named type (class, struct, record, interface, enum, object), or the file's compilation-unit container where that is the language's only named-entity declaration (`class_start_rule_contract.md`, corollary C1) | declarations of a named type (definitions, not forward declarations, type uses, aliases or unnamed types) | added | Python (`ast`), C, C++, C#, Go, Java, JavaScript, Kotlin, PHP, Rust and TypeScript (tree-sitter). Three points the contract does not spell out, read this way: a forward declaration and an unnamed type are not counted, a Java annotation type is, and a Go defined type that is neither struct nor interface is not. |

Disagreements on the pinned crucible (v1.9.0), read against the source:

| language | what differs | whose |
|---|---|---|
| C | fixed (#11122): the engine counted `struct X` / `union X` used as the type of a variable, field, parameter or return value (precision 0.18); it now counts only a keyword that opens a body (`typedef struct {` included, a bare `union {` / `enum {` member is an unnamed type). Precision 0.978, recall 1.00. Left (#11125, traced): micropython `compile.c` line 46, `typedef enum { #define ... #include "py/grammar.h" } pn_kind_t;`, is a real named type whose enumerators come from an include, so the grammar finds no enumerator and does not parse the enum (a bare `typedef enum {` with the same preprocessor-only body reads as 0 in the oracle); the engine is right. Lines 175 and 447 are counted by the oracle when read as the whole file | oracle |
| C++ | fixed (#11122): a plain `enum Name {` was not counted (the rule took only `enum class`); recall 0.952 -> 1.00. Also fixed (#11125): a bodiless declaration (`class X;`, `struct X;`, `template<class T> class X;`, `class EXPORT X;`, an opaque `enum class X : int;`, a C-style `struct T x = {0};` use) is no longer counted: no `;` `(` `)` `=` may come before the next `{` or `}`. The crucible cell was already 1.00 / 1.00 (it holds no forward declaration); the rule no longer matches godot `object.h`'s `class X;` form (unit-tested; godot itself was not rescanned). Left: a base clause holding `(` or `;` (`decltype(...)`) before its `{` is read as a use and dropped | engine |
| Kotlin | the engine counts declarations written inside a multi-line string (test fixtures) | engine |
| C# | one file the grammar cannot fully parse: nine real declarations the oracle does not see | oracle |
| Rust | declarations written inside a macro's token tree, which the grammar does not parse | oracle |

Rust `class_start` (329 engine vs 303 parser, precision 0.921), traced (#11125): nine files differ and every surplus declaration sits inside a macro
invocation's token tree, which tree-sitter reads as opaque tokens. Tokio wraps types in `cfg_*! { pub struct UdpSocket { ... } }`
(`tokio_udp.rs`, `blocking.rs`, `builder.rs`, `maybe_done.rs`), syn in `ast_struct! { pub struct DeriveInput { ... } }` (`derive.rs` 5 vs 0, `data.rs` 6 vs 1),
and serde declares its visitors inside `macro_rules!` bodies and `impl_*!` invocations (`serde_core_de_impls.rs` 49 vs 39). Each is a real type
declaration after expansion, so the rule is right and the oracle is blind. The rule is unchanged (`test_rust_class_start_counts_macro_body_types_11125`
pins the reading); no golden moves.

## `func_start` (scored per file)

Also `family_oracle_declarations.py` (#11122), against `file_data.struct_func_start`, with the same per-file scoring as
`class_start`: recall and precision are upper bounds.

| family | contract status | contract | oracle reading | verdict | note |
|---|---|---|---|---|---|
| `func_start` | stated | The syntax that opens an executable block of logic under its own name: a function, method, procedure or subroutine declaration anchored to its naming syntax (`func_start_rule_contract.md`, corollaries C1 and C2) | named functions, methods and constructors that open a body (not prototypes, signatures or unnamed closures) | added | Same eleven languages as `class_start`. In JavaScript and TypeScript a function or arrow expression bound to a name counts. A bodiless signature is not counted: see below. |

Cells on the pinned crucible (v1.9.0): Python is exact (4206 declarations) and PHP, C++ and Go recall 0.99 or better with
precision 0.97 or better. The differences, read against the source:

| language | what differs | whose |
|---|---|---|
| C | `ENTRY(label): {` dispatch blocks in one file read as function definitions (most of the 59 the parser alone reads there), and `else if (...) {` reads as one inside a region the grammar cannot parse | oracle |
| C | functions whose signature ends in a trailing macro (`f(void) XFORM_SKIP_PROC`), and one-line in-class methods in a `.h` file detected as C, are not counted by the engine | engine |
| C# | one file the grammar cannot parse as a whole (`LanguageParser.cs`: 157 read, 474 counted) holds most of the surplus, so the `over-counts` cell is mostly the oracle's. In the files that parse cleanly precision is 0.98 and recall 0.98 | oracle |
| C#, Java, Go, Rust, Kotlin, TypeScript | the engine counts bodiless signatures: abstract and interface methods, trait methods, externally implemented functions, overload and declaration-file signatures | a reading not yet settled (below) |
| Rust | functions written inside a macro invocation's token tree, which the grammar does not parse | oracle |
| JavaScript | Flow-typed files the grammar cannot fully parse; the files that parse cleanly have precision 0.996 | oracle |

Bodiless signatures are a judgement call, not an established engine defect: the contract says both "opens an executable
block" and that rules anchor "method signatures". This reading takes the first; it decides the Kotlin and TypeScript
`over-counts` cells, so settle it before changing either rule. No oracle reading was changed to fit a measured figure.

## `class_start` and `func_start`: Swift, Ruby, Scala, Dart and Lua (#11122)

The two per-file oracles now read five more languages (grammar node types only; the engine's rules are not read).
Lua has a `func_start` oracle and no `class_start` one: its rule matches a table assigned to a capitalised name, a naming
habit with no declaration node, so that cell stays unmeasured (a stated absence of an oracle, not of the signal).

| language | reading added | cell on the pinned crucible (v1.9.0) |
|---|---|---|
| Swift | `class_declaration` (class, struct, enum, actor) and `protocol_declaration`, **not** an `extension` (it names an existing type). Functions: `func`, `init`, `deinit` with a body; protocol requirements are not counted | class_start: 1.0 / 1.0 after #11122 (was precision 0.49); func_start: 0.986 / 0.967 |
| Ruby | `class` and `module` (a module is Ruby's mixin type, read like a trait); `class << self` and `Class.new` are not. Functions: `def` and `def self.x` | class_start 1.0 / 0.933; func_start 0.982 / 1.0 |
| Scala | `class`, `object`, `trait`, `enum` definitions. Functions: `def` with a body; abstract `def` is not counted | class_start 0.982 / 1.0; func_start 1.0 / 0.988 |
| Dart | `class`, `enum`, `mixin`; a named `extension` is not a type. Functions: a function, getter, setter, constructor, factory or operator signature **followed by a body** (the grammar keeps the two as siblings) | class_start 1.0 / 0.996; func_start 1.0 / 0.837 |
| Lua | `function name()` and `local function name()` (also `function t.m()`); a function bound with `local f = function` is not read | func_start 1.0 / 0.98 |

What differs, read against the source:

- **Swift `class_start` (0.49), traced, then fixed (#11122)**: the rule listed `extension`, and every one of the 106
  surplus hits was an `extension X` line (the crucible holds 106). An extension adds to a type declared elsewhere, so under
  contract C5 (ABAP `IMPLEMENTATION`, Objective-C `@implementation`) it is no declaration: the rule no longer lists it. The
  import resolver still reads an extension's name. Dart's rule also lists `extension` (0.996; open: `extension type` is a type).
- **Ruby `class_start` (0.933), traced**: the engine rule has a `<<\s*self` / `<<\s*@ivar` alternative, so `class << self`
  (the singleton class) counts. The crucible holds 8 such lines (7 under `ruby/`, 1 in `shell/brew/brew.rb`, which the
  scan reads as Ruby), exactly the 8 surplus. The oracle does not count a `singleton_class` node: it opens the eigenclass of
  an existing object and names no type. The same owner reading as Swift's extension: is a block that reopens a type or
  object a declaration of a named type? Rule unchanged.
- **Dart `func_start` (0.837), traced on `flutter/events.dart`** (surplus 44): by name, 27 of the
  engine's surplus sites are signatures the grammar reads without a body (abstract members such as
  `PointerEvent transformed(Matrix4? transform);`), and the rest are `const X({...}) : super(...);` constructors, which
  end in `;` after an initializer list and carry no block body (plus qualified factory names, which the by-name join cannot
  pair). So the surplus is the bodiless-signature reading already open for C#, Kotlin and TypeScript above, extended to
  constructors with an initializer list. Settle it before changing any of the four rules. Not traced: the other Flutter
  files (`framework.dart` 78, `navigator.dart` 37, `editable_text.dart` 37).

## `class_start` and `func_start`: Objective-C, Solidity, PowerShell and Julia (#11122)

These four have a tree-sitter grammar but no full oracle spec, so only the two declaration families are read
(`EXTRA_PARSERS` in `tests/tools/family_oracle_declarations.py`; the other families stay unmeasured for them). Grammar node
types only; the engine's rules are not read. Objective-C `.h` files are skipped (the scan routes them to C or C++).

| language | reading | cell on the pinned crucible (v1.9.0) |
|---|---|---|
| Objective-C | `@interface` (not a category `@interface A (Cat)`), `@protocol`, and `struct` / `enum` with a body; **not** `@implementation` or a forward `@class` / `@protocol P;`. Functions: C functions and `-` / `+` methods with a body | class_start: recall 1.0, precision 0.273 (`over-counts`); func_start 1.0 / 0.804 |
| Solidity | `contract`, `interface`, `library`, `struct`, `enum`. Functions: function, constructor and modifier **with a body** (interface and `virtual` signatures are not counted) | class_start 1.0 / 1.0 (was 0.683 recall, fixed #11125); func_start 1.0 / 0.846 |
| PowerShell | `class`, `enum`. Functions: `function` / `filter` and class methods | class_start 1.0 / 1.0; func_start 1.0 / 0.994 |
| Julia | `struct`, `mutable struct`, `abstract type`, `primitive type`; a `module` is a namespace, not a type. Functions: `function f` and the short form `f(x) = ...` | class_start 1.0 / 0.967; func_start 0.973 / 0.991 |

What differs:

- **Objective-C `class_start` (0.273), traced to the rule**: `languages/objectivec.py` `class_start` matches
  `@interface`, `@implementation` and `@protocol`, so every `@implementation` (57 lines in the crucible's `.m` / `.mm`
  files) and every category or class-extension `@interface` counts. The measured surplus is 64. An `@implementation` fills
  in a type already declared; the same owner reading as Swift's `extension` above. Rule unchanged.
- **Solidity `class_start` (recall 0.683, fixed)**: the regex listed `contract|interface|library` only, so a `struct` and an
  `enum` declared at file or contract level were never counted, though the contract (C1) names both as named types. The rule
  now lists `struct` and `enum`: 41 of 41 oracle declarations matched (n_family 28 -> 41), no other cell moved.
- Julia `func_start` recall 0.973 and PowerShell / Solidity / Objective-C `func_start` precision (0.80-0.99) were not
  traced.

## `class_start` and `func_start`: Haskell, Elixir, Zig, OCaml, F#, Erlang and Perl (#11122)

Same `EXTRA_PARSERS` registry, grammar node types only. OCaml `.mli` is skipped (interface files hold `val f : ...`
signatures, which open no body).

| language | reading | cell on the pinned crucible (v1.9.0) |
|---|---|---|
| Haskell | `data`, `newtype`, `class`, `type` synonym; **not** `instance`. Functions: an equation with a body (one per function: a run of equations of one name counts once); a type signature is not a function | class_start 1.0 / 0.988; func_start 0.934 / 0.618 (`misses`) |
| Elixir | `defmodule`, `defprotocol`, `defimpl` (ordinary calls, read by target). Functions: `def`, `defp`, `defmacro`, `defmacrop`, `defguard`, `defguardp`, `defdelegate` with a `do` block or `do:`; a bodiless head is not counted | class_start 0.836 / 1.0; func_start 0.916 / 1.0 |
| Zig | a `const` / `var` bound to a `struct`, `enum`, `union` or `opaque`. Functions: a named `fn` with a block (not an `extern` prototype or a `fn` type) | class_start 0.973 / 0.994; func_start 0.998 / 1.0 (was 0.822, #11125) |
| OCaml | `module`, `module type`, `type` (each binding of an `and` chain), `class`, `exception`. Functions: a `let` binding with parameters or bound to `fun` / `function`, at any depth | class_start 1.0 / 0.993; func_start 1.0 / 0.512 (`misses`; 0.992 / 0.908 after #11125 slice 1, 1.0 / 1.0 on the per-file diff after slice 2) |
| F# | `type` (record, union, class, abbreviation, delegate), `module`, `namespace`, `exception`; not a `type X with` extension. Functions: a `let` with arguments and a member | class_start 0.965 / 1.0; func_start 0.97 / 0.97 |
| Erlang | `-module`, `-behaviour`, `-record`. Functions: each clause of a named function (the rule fires on every clause head) | class_start 1.0 / 1.0; func_start 1.0 / 0.935 (`misses`; a wrapped clause head is now counted, #11125) |
| Perl | `package`, `class`. Functions: a named `sub` or `method` with a body (not a forward `sub f;` or an anonymous sub) | class_start 0.95 / 1.0; func_start 0.919 / 1.0 |

What differs (precision / recall as in the baseline cells):

- **Haskell `func_start` recall 0.618, traced to the rule**: `languages/haskell.py` `func_start` matches `name ::`, a type
  signature, so a function with no signature (a `where` / `let` helper, a pattern-bound name) is never counted. The
  crucible has 537 signatures against 1253 functions, 506 of them top-level. The rule counts what the author chose to sign. Rule
  unchanged.
- **OCaml `func_start` recall 0.512 (fixed, #11125)**: the rule matched a column-0 binding only ("Indented (module-body and local) bindings ... are not units yet"), while the oracle counts a binding at any depth and 236 of its 283 sit directly in a structure. The rule now takes a `let` / `let rec` / `and` binding with a parameter, or bound to `fun` / `function`, at any indentation (the contract counts a nested function). Crucible: n_family 145 -> 259 against 283, recall 0.512 -> 0.908, precision 1.0 -> 0.992; no other cell moved. The remaining 24 misses are not traced; an interface `val` is not a unit.
- **Elixir `class_start` 0.836 and `func_start` 0.916, Kotlin `class_start` 0.883 (fixed, #11122)**: `class_start` and
  `func_start` are exempt from the default string mask, so a `defmodule` / `def` in a `@moduledoc` / `@doc` heredoc (a
  usage example; 9 of the Elixir `class_start` surplus, 43 of the `func_start`) and a `class` in a Kotlin raw string (15
  surplus lines in one retrofit test file, which embeds source) were counted. Both languages now name `outside_literals` for the
  two rules, as Ruby and Crystal already did (#10123). Crucible: Elixir `class_start` 55 -> 46 against 46 (precision
  1.0), `func_start` 1058 -> 1015 against 969 (0.955); Kotlin `class_start` 128 -> 113 against 113 (1.0). Kotlin
  `func_start` did not move (its surplus is bodiless signatures, open above).
- **OCaml `func_start` remaining misses and Erlang `func_start` recall 0.935 (fixed, #11125)**: a per-file diff of the
  engine's function names against the oracle (9 OCaml files, 12 Erlang files) found one mechanism per miss. OCaml: an
  attribute after the keyword (`let[@inline] f x`), a parenthesised operator name (`let ( >>| ) t f =`), a name with
  its parameters on the next line, and a locally abstract annotation (`let f : type a. ... = fun`). The one surplus was
  an `and type ... := ...` signature constraint, now excluded with `and module`. Erlang: a clause head whose parameters
  span lines (`cowboy_http3.erl` 78 -> 109), which the single-line parameter fragment could not match; it is now a bounded
  multi-line fragment that still needs the closing paren and an `->` / `when`. Erlang `args` keeps the single-line fragment
  (a different signal, open). After both changes the engine count equals the oracle count in every crucible file for both
  languages. An old Erlang strict-test line that asserted a wrapped head is not a unit was wrong against the oracle and is
  now the opposite assertion.
- Not traced: the rest of Elixir `func_start`'s surplus (46), Perl and F# surpluses of one or two percent.
- Erlang and OCaml `class_start` and Perl `class_start` have 18-52 entries each: a rate from so few files moves with one
  declaration.

## Apex, Crystal, Fortran, R and shell declarations (#11125)

Same oracle (`family_oracle_declarations.py`), five more languages from the grammar node types in `EXTRA_PARSERS`; the
engine rule is never read. Cells are on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Apex | `class`, `interface`, `enum` declarations. Functions: a method or constructor with a body (not an `abstract` or interface method) | class_start 1.0 / 1.0; func_start 0.797 / 1.0 |
| Crystal | `class`, `struct`, `module`, `enum`, `annotation`. Functions: `def` (not `abstract def`, not `macro`) | class_start 0.915 / 1.0; func_start 0.915 / 0.995 |
| Fortran | derived `type` definition, `module`, `submodule`. Functions: `function`, `subroutine` and `program` with a body (not an interface body) | class_start 0.889 / 1.0 (was 0.75, #11125); func_start 0.900 / 1.0 (was 0.793, #11125) |
| R | `setClass`, `setRefClass`, `setClassUnion` with a string name and `R6Class` bound by assignment (ordinary calls, read by target). Functions: a `function` bound to a name (not an anonymous argument) | class_start no instances (the crucible has no S4 / R6 class); func_start 0.964 / 1.0 |
| shell | none (func_start only). Functions: `name() { }`, `function name { }`, `function name() { }` | func_start 0.968 / 0.998 |

What differs:

- **Apex `func_start` 0.797 and Fortran `func_start` 0.793** are over-counts (the engine reports more
  than the parser): not traced to a rule line in this slice, so they stay `over-counts` cells.
- **Zig `func_start` 0.822, traced and fixed (0.998, #11125)**: the rule accepted `extern` as a modifier, so every
  `extern ["c"] fn name(...) T;` prototype (626 in the crucible, bun and mach) counted as a function. A prototype has no body
  (the body is in another object), so `extern` is no longer a modifier; `export fn`, `pub fn`, `inline fn` and `callconv` stay.
- **Fortran `func_start` 0.793 -> 0.874 (#11125), an oracle limit plus a rule limit**: the oracle did not read the main
  `program` unit, which the contract counts (22 hits); it now does. 7 hits were interface bodies (`interface` ... `end
  interface`, 6 `function` + 1 `module subroutine`): the line-anchored rule cannot see the enclosing interface, so a
  `fortran_interface_body` scope filter (counted and listed alike) now drops a match inside such a block: 0.874 -> 0.900
  (246 -> 239 hits). The rest (24) are real subroutines in preprocessor-heavy `.F` files (wrf) the parser reads less of: an
  oracle limit, left as an over-count.
- **Fortran `class_start` 0.75, traced and fixed (0.889, `ok`)**: the rule's `INTERFACE\s+name` alternative counted an interface block
  (a generic or bare `interface` names no type), and its `\s+` separators crossed a newline, so a bare `interface` captured the next
  line's word and `module subroutine f` read as a module named `subroutine`. The interface alternative is gone and the separators stay on
  one line. The 5 declarations left over are in 3 `.F` files (wrf, preprocessor-heavy) where the parser reads fewer: an oracle limit.
- Oracle limits: Crystal `lib` / `fun` blocks and `union` parse to ERROR nodes and are not read; Fortran `program` and
  interface blocks are not read (the engine now skips interface bodies too); Groovy's grammar in the language pack parses as a shell-like grammar and is unusable.
- R `class_start` has no instance in the crucible, so its cell is `no-instances`, not a pass.

## `class_start` and `func_start`: MATLAB, Nim and Tcl (#11122)

Same oracle, three more languages from `EXTRA_PARSERS`; the engine rule is never read. Cells are on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| MATLAB | `classdef`. Functions: a `function` block, local functions and class methods included (an abstract method signature in `methods (Abstract)` has no body and is not counted) | class_start 1.0 / 1.0 (one instance in the crucible); func_start 1.0 / 1.0 |
| Nim | a `type` entry whose body is an `object`, `enum`, `tuple` or `concept` (`ref object` included); an alias `A = int` is not a type. Functions: `proc`, `func`, `method`, `iterator`, `template`, `macro`, `converter` with a `= body` (a forward declaration or an `{.importc.}` / `{.magic.}` prototype is not counted) | class_start 1.0 / 1.0 (was 0.943, oracle fixed #11125); func_start 0.82 / 1.0 (was 0.753, fixed #11125) |
| Tcl | none (func_start only; Tcl has no type declaration). Functions: `proc` | func_start 0.937 / 1.0 |

What differs:

- **Nim `func_start` 0.753 (fixed, #11125)** was an engine over-count traced to the rule: `languages/nim.py` `func_start` matched the routine head only, so a
  bodiless `{.magic: "..."}` or `{.importc.}` prototype counted (`bitops.nim`: 104 engine vs 18 parser). The rule now refuses a head whose pragma
  (`magic`, `importc`, `importcpp`, `importjs`, `importobjc`, `importwasm`, `dynlib`) closes the declaration, on the head line or run onto the next lines.
  Crucible: n_family 908 -> 834, oracle 684, precision 0.753 -> 0.82, recall 1.0. Left (not read as bodiless by the rule): a forward declaration
  with no pragma (`proc f(x: int): int`), which a multi-line head makes ambiguous for a line rule.
  Nim `class_start` was 0.943 and is now 1.0: all 3 surplus declarations were `distinct` types (`Color* = distinct int`, `FutureVar*[T] = distinct Future[T]`,
  `AtomicFlag* = distinct int8`). The rule counts a `distinct` type on purpose (a new nominal type, not an alias); the oracle was too narrow and now counts a
  `distinct` prefix. No engine change.
- **Tcl `func_start` 0.937** traced, no change: all 25 surplus procs sit in files where the tree-sitter grammar errors (`portimage.tcl` 15 engine vs 4 parser, 33 error
  nodes; `testrunner.tcl` 40 vs 30). 30 of the 32 crucible Tcl files hold an error node, so Tcl cannot join `GRAMMAR_ERROR_UNMEASURABLE` (the cell would shrink to 5
  declarations); the surplus is an oracle limit.
- **Groovy has no oracle**: the language pack's grammar parses a class or method as a generic `command` node, so no node
  type names a declaration (stated absence, like Lua's `class_start`). Scheme / Racket `define` binds a value as often as a function.

## `class_start` and `func_start`: Ada (#11125)

Same oracle, one more language from `EXTRA_PARSERS` (`.adb`, `.ads`, `.ada`); the engine rule is never read. Cells are on the pinned
language-crucible v1.9.0 (49 matched files).

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Ada | Types: the object-oriented ones: a `tagged` record, a record extension (`is new A with ...`), an `interface`, and the private views (`is tagged private`, `is new A with private`). A plain record, an enumeration, a scalar `new Integer`, a `range` and a task type are data types and are not counted. Functions: a `procedure` / `function` body, and an expression function; a spec, a `null` or `abstract` procedure and a generic instantiation have no body | class_start 1.0 / 0.462; func_start 0.993 / 1.0 |

What differs:

- **Ada `class_start` was recall 0.462 (6 of 13), now 1.0 (13 of 13, precision 1.0)**: the rule needed `type NAME is` and could not see a discriminant part,
  so `type Root (<>) is tagged private;` and `type State (Name_Len : Natural) is new Dependency (Name_Len) with record` were not counted.
  Fixed in `languages/ada.py` `class_start` (#11125): one bounded discriminant group after the type name and after the parent name, and the
  `interface` forms (`is [limited|task|protected|synchronized] interface`, `new A and B with`), which the oracle reads and the crucible does not hold.
- Stated absences, no oracle: **HCL, CSS, Dockerfile, Makefile and Batch** have a `class_start` or `func_start` rule but their grammar
  nodes declare no type or function (a block, a selector, a build stage, a rule target, a label). Groovy and Scheme are stated above.

## `class_start` and `func_start`: the SQL dialects (#11125)

PostgreSQL, SQLite and Db2 SQL share the language pack's `sql` grammar, so one reading is scored per dialect (the engine rules are never read).
Cells are on the pinned language-crucible v1.9.0 (`.sql`, `.pgsql`, `.ddl`).

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| SQL dialects | Types: a `CREATE TABLE` (also `... AS SELECT`), a `CREATE VIEW`, a `CREATE MATERIALIZED VIEW` and a `CREATE TYPE`. An index, a domain, a sequence and an `ALTER` name no new stored structure or type. Functions: a `CREATE FUNCTION`, `CREATE PROCEDURE` or `CREATE TRIGGER` (a stored routine, which always has a body) | PostgreSQL class_start 1.0 / 0.966 (29), func_start 1.0 / 1.0 (8); SQLite class_start 0.949 / 0.995 (186), func_start no instances (was 0.0 before #11122); Db2 class_start 0.933 / 1.0 (14), func_start no instances |

What differs:

- **SQLite `func_start` 0.0 (240 engine hits, 0 oracle), fixed (#11122)**: the rule matched `CREATE [UNIQUE] INDEX` and `CREATE VIEW` as well as
  `TRIGGER`, and the crucible SQLite files hold indexes and views but no trigger. A view is a structure (this page counts it as `class_start`) and an
  index names nothing executable, so the rule now matches `CREATE TRIGGER` only, the stored-routine reading PostgreSQL and Db2 already use. The cell
  reads `no-instances` (0 / 0).
- **SQLite `class_start` precision 0.949** comes from files the grammar cannot finish: `dotcmd01.sql` interleaves SQLite shell dot-commands, the parser
  stops after the first `CREATE TABLE`, and the engine's four are not counted by the oracle. An oracle limit, not an engine surplus.
- **PostgreSQL `class_start` recall 0.966 (1 miss)** is a template file (`dns_request.sql`, `CREATE TABLE %RANDSTR1%(...)`): the grammar reads the
  placeholder as a name, the engine's name pattern does not. Oracle leniency on non-SQL text.
- **Db2 `func_start`** has no instance in the crucible, so the cell reads `no-instances`; its `class_start` cell is 14 declarations (under the
  chart's small-sample bar). The grammar is PostgreSQL-flavoured: a SQLite `CREATE VIRTUAL TABLE` and Db2-specific clauses parse as `ERROR` nodes and are not read.

## `class_start` and `func_start`: CICS CSD, REXX and PL/I (#11125)

Three more statement readers in `tests/tools/family_oracle_mainframe_decl.py` (the language pack has no grammar for them). Each blanks comments
and quoted strings first, then reads statements; none reads the engine's regex, but a reader this close to the construct's text is less
independent of the engine than a grammar, so the cells are an upper bound on agreement. Cells are on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| CICS CSD | Types: a `DEFINE PROGRAM(...)` statement (the deployable module). Functions: a `DEFINE TRANSACTION(...)`. A `*` line and a block comment are blanked; a FILE, MAPSET or other resource is neither | class_start 1.0 / 1.0 (59); func_start 1.0 / 1.0 (42) |
| REXX | Types: a `::CLASS` directive (ooRexx). Functions: a `::ROUTINE` / `::METHOD` directive, and a label (`name:` opening a statement); a label in a string or a `--` / block comment and `a::b` are not | class_start `no-instances` (no ooRexx class in the crucible); func_start 1.0 / 1.0 (136) |
| PL/I | Types: `DEFINE STRUCTURE` or `DEFINE ORDINAL` (an `ALIAS` is not a new type). Functions: a `label: ... PROC[EDURE]` statement, labels stacked or on the line above; margin sequence numbers (columns 73-80) and national letters (`SØKER`) are read as the compiler does | class_start `no-instances` (Enterprise PL/I types only); func_start 1.0 / 1.0 (63) |

What differs, and what the first read of the PL/I reader got wrong:

- The first PL/I reader scored 28 against the engine's 63. Both gaps were in the reader, not the rule: columns 73-80 sequence numbers ran into the next
  statement and hid a labelled `PROC`, and an ASCII-only identifier class dropped labels with `Ø`. Fixed in the reader; the rule needed no change.
- No engine rule was changed in this slice (no golden moves). CSD and REXX `func_start` agree with the engine on every file, so there is no surplus to trace.
- **Stated absences, no oracle (not forced):** **YAML and HTML** have a `class_start` / `func_start` rule, but a mapping key or an element is not a
  declaration of a type or a function. **abap, assembly, agc_assembly, m4, yacc, livecode, embedded_python**: a pack grammar or reader is not
  available or a label is not a function (assembly's `asm` grammar would only read labels). **clist, easytrieve, acs, zscript** have a rule but no
  pinned crucible corpus, so no cell can be scored. These are open sibling gaps, none needed by a burned-estate program.

## `state_mutation`: COBOL, JCL and HLASM (#11125)

Read by the same statement readers as the declaration cells below, from the `state_mutation` contract's fallback table
([state_mutation_rule_contract.md](state_mutation_rule_contract.md)). A cell scores, per paragraph, step or section, whether the engine and the
reader both see a write; it does not compare hit counts.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| COBOL | one per writing statement, by verb: `MOVE`, `COMPUTE`, `ADD`, `SUBTRACT`, `MULTIPLY`, `DIVIDE`, `SET`, `INITIALIZE`, `STRING`, `UNSTRING`, `INSPECT`, `EXEC CICS PUT` / `MOVE CONTAINER`. `ACCEPT`, `READ INTO` and a `PERFORM VARYING` index are not in the contract's list | 1.0 / 1.0 (5368 paragraphs with a write) |
| JCL | a `SET` statement inside a step; one before the first `EXEC` belongs to no step | `no-instances` in the crucible, so no cell is committed |
| HLASM | an instruction that updates a storage operand in place: `OI` / `NI` / `XI` and `OIY` / `NIY` / `XIY`, `OC` / `NC` / `XC`, `AP` / `SP` / `MP` / `DP`. A plain store (`ST`, `MVC`, `MVI`, `ZAP`) is not counted, as in the `assembly` fallback | 1.0 / 1.0 (2 sections only: thin evidence) |

What differs:

- **HLASM (fixed, #11125):** the rule missed the long-displacement forms `OIY` / `NIY` / `XIY`. No crucible file uses them, so no cell moved.
- **HLASM open:** add-immediate-to-storage (`ASI`, `AGSI`, `ALSI`, `ALGSI`) also updates storage in place and is counted by neither the rule nor the reader.
- **COBOL open:** the rule also reads the `SET` of an embedded `EXEC SQL UPDATE` or `SET :host` statement, which the reader does not count. The
  per-paragraph cell does not show it in the crucible; whether it should count is not ruled.
- The `assembly` fallback row does not name HLASM; the HLASM list above is this reading, not an owner ruling.

## `pointers` and `immutability_locks`: COBOL and HLASM (#11125)

Read by the same statement readers, per paragraph or section. A cell is committed only where a side counts something.

| Language | Family | Reading | Cell (precision / recall) |
|---|---|---|---|
| COBOL | `pointers` | a statement that takes or binds an address: `ADDRESS OF`, `EXEC CICS ADDRESS`, `SET .. TO ENTRY`, with literals blanked | 1.0 / 1.0 (15 paragraphs) |
| COBOL | `immutability_locks` | none: `CONSTANT` is a DATA DIVISION entry, so no paragraph holds one | `no-instances`, not committed |
| HLASM | `pointers` | a `DC` operand of type `A` or `V`, and an `=A(` / `=V(` literal; not `LA` | `no-instances`, not committed |
| HLASM | `immutability_locks` | a labelled `EQU` or `RSECT` | 0.667 / 1.0 (3 units against 2: thin evidence) |
| Ruby | `encapsulation` | unchanged (#12288) | `no-instances`, committed |

The COBOL `pointers` reading is a text match inside the statements the translator's parser gives, so it is less independent of the rule than
the parser-node readings of other families.

What differs:

- **COBOL `pointers` (fixed, #11125):** the rule counted any `POINTER` word, so the `[WITH] POINTER idx` phrase of `STRING` / `UNSTRING` (a character position), data
  names such as `WS-POINTER` and prose in literals scored as pointers. A hyphenated name and `POINTER` followed by a name are now refused; `USAGE POINTER`,
  `POINTER-32`, `PROCEDURE-POINTER`, `FUNCTION-POINTER`, `ADDRESS OF`, `EXEC CICS ADDRESS` and `SET .. TO ENTRY` count. Over the crucible's COBOL, 92 lines lost a
  hit and none gained one.
- **HLASM `pointers` open:** the rule misses an address constant that is not the first `DC` operand (`DC F'0',A(FIELD)`); the reader sees it. No pinned
  crucible file has one, so no cell shows it.
- **HLASM `immutability_locks` 0.667** is attribution, not the rule: in `che4z_hlasm/virtual_file.hlasm` no section follows the macro `MAC`, so the engine's unit
  for it runs past `MEND` and takes a later `EQU`. The reader ends the unit at `MEND`. Not fixed here.
- **COBOL open:** the `immutability_locks` rule's text matches `CONSTANT` in prose inside a literal; a scan strips literals first, so no paragraph counted one here. COBOL `encapsulation` has no reading: `PRIVATE` is OO COBOL, which the
  translator's parser refuses. HLASM has no `encapsulation` rule.
- **HLASM open:** `DS A` / `DS V` reserves an address field and is read by neither the rule nor the reader.

## `pointers`: Fortran, Nim and Zig (#11125)

Read from the language pack's parser nodes, per function, on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Fortran | the `pointer` attribute or statement, a pointer assignment `p => t`, `type(c_ptr)` / `type(c_funptr)`, `c_loc`, `c_funloc`, `c_f_pointer`, `c_f_procpointer` | 1.0 / 1.0 (25 functions) |
| Nim | `ptr`, `addr`, `unsafeAddr`, `pointer`, `cstring`, and the dereference `p[]`; not `ref` (a traced, safe reference) | 1.0 / 1.0 (54 functions) |
| Zig | a pointer type (`*T`, `[*]T`, `[*:0]T`, `[*c]T`), a pointer capture `\|*x\|`, `.*` and `&x` | 1.0 / 1.0 (2428 functions) |

The rules before this reading already passed the cell bar, so the disagreements were read one by one (#11125):

- **Fortran (fixed):** every bare `=>` counted, so a `use` rename, `associate`, `select type` and a type-bound binding were pointers. The C address
  types and calls were missed.
- **Nim (fixed):** `ref` counted, and `p[]` did not.
- **Zig (fixed):** `*@This()`, `**T`, `?*?T`, `[*:0]T`, `[*]?T`, the second `*` of a double pointer and a lone `|*x|` capture were missed.
- **Fortran open:** a declaration's initial target (`=> null()` after the attribute) adds no hit of its own; a pointer assignment split by `&` before
  `=>` is missed; `associated`, `nullify` and `c_associated` are counted by neither side.
- **Nim open:** the implicit dereference of `p.field` through a `ref` or `ptr` has no token; `cast[...]` belongs to `safety_bypasses`.
- **Zig open:** the implicit dereference of `p.field`; `@ptrFromInt` / `@intFromPtr` are counted by neither side; a `*name` inside a multiline
  string literal can still reach the rule (one function in the crucible).

## `pointers`: Ada and Swift (#11125)

Read from the language pack's parser nodes, per function, on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Ada | every `access` (access types, anonymous `access T`, access-to-subprogram), `.all`, `'Access` / `'Unchecked_Access` / `'Unrestricted_Access`, `'Address`, `System.Address` | 1.0 / 0.988 (81 functions) |
| Swift | the unsafe pointer types, `OpaquePointer`, `CVaListPointer`, `Unmanaged`; `.pointee`, `.baseAddress`, `.bindMemory`, `.assumingMemoryBound`, `.withMemoryRebound`; the standard library's `with...` calls that lend a pointer | `no-instances` (352 functions) |

- **Ada (fixed):** only `is access`, `access all`, `access constant` and two attributes counted, so anonymous access types, `.all`,
  `'Unrestricted_Access`, `'Address` and `System.Address` were missed.
- **Swift (fixed):** a bare `&x` counted. It is an inout argument, a safe reference, and the pinned corpus had no other hit, so the
  cell is now `no-instances`. The raw buffer pointers, the other members and the `with...` calls were missed.
- **Ada open:** a bare `Address` after `use System;` is counted by neither side; `access` inside a string literal can reach the rule.
- **Swift open:** `toOpaque()`, `ManagedBufferPointer`, a bare `pointee` / `baseAddress` inside a pointer's own extension, `&x` passed to a C
  function, and project-defined `with...Unsafe...` wrappers are counted by neither side.

## `pointers`: Dart, OCaml and Haskell (#11125)

Read from the language pack's parser nodes, per function, on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Dart | the dart:ffi address names `Pointer`, `NativeFunction`, `Opaque`, `IntPtr`, `UintPtr`, `nullptr`, `addressOf` | `no-instances` (1640 functions) |
| OCaml | Ctypes' pointer API (`ptr`, `addr`, `allocate`, `from_voidp`, `CArray.start`, ...) and `!@`, `<-@`, `+@`, `-@`, `\|->` | `no-instances` (272 functions) |
| Haskell | the pointer types, `Addr#`, the address and `...Off` / `...Array` calls, `withForeignPtr`; `peek` / `poke` from a `Foreign` module | 1.0 / 1.0 (602 functions, 2 sites) |

- **Dart (fixed):** the rule ignored case, so the word "opaque" and `opaque: false` were pointers (18 raw hits in the corpus, none of them a
  pointer). The `dart:ffi` import and `ffi.cast` no longer count; `nullptr`, `addressOf`, `UintPtr` and a bare `Pointer` now do.
- **OCaml (fixed):** `ref x` (a safe cell) and `Obj.magic` (counted by `safety_bypasses`) counted, and so did any `Ctypes.x`, type
  descriptors included.
- **Haskell (fixed):** `W.peek` (a StackSet function) counted, and so did the `Storable` class. The `...Off`, `...Array` and
  `withForeignPtr` calls were missed.
- **Dart open:** `.ref`, `.value`, `.address`, `.elementAt` and `.asTypedList` need the receiver's type, and `Handle` is counted by neither side.
- **OCaml open:** the rule misses a bare `ptr` / `allocate` after `open Ctypes` and a `Ctypes.( ... )` local open.
- **Haskell open:** the rule cannot see imports, so an unqualified `peek` of another module (xmonad's tests import StackSet unqualified) still
  counts, and `S.peek` through an alias does not. `castPtr` counts as a pointer site, though a reinterpreting cast is `safety_bypasses'`
  (ruling 2026-12-27) and Haskell's rule for that signal has no `castPtr`.

## `pointers`: Julia, PowerShell and R (#11125)

Read from the language pack's parser nodes, per function, on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Julia | `Ptr`, `Cstring`, `Cwstring`; calls of `pointer`, `pointer_from_objref`, `unsafe_pointer_to_objref`, `unsafe_load`, `unsafe_store!`, `unsafe_wrap`, `unsafe_string`, broadcast and `Base.` forms included | `no-instances` (949 functions) |
| PowerShell | the `IntPtr` / `UIntPtr` types (`System.` and array forms); `Marshal::` `Read*`, `Write*`, `PtrToString*`, `PtrToStructure`, `StructureToPtr`, `Copy` | 1.0 / 1.0 (473 functions, 1 function with sites) |
| R | the name `externalptr` | `no-instances` (442 functions) |

- **Julia (fixed):** `Ref`, a safe reference, was every one of the 82 raw hits in the corpus. `pointer_from_objref`,
  `unsafe_pointer_to_objref` and `unsafe_string` were missed.
- **PowerShell (fixed):** `[ref]$x`, a by-reference argument, counted. `[System.IntPtr]`, `[IntPtr[]]` and the `Marshal`
  calls through an address were missed.
- **R (fixed):** `.Call`, `.External`, `.C` and `.Fortran` counted (80 raw hits). They call foreign code and hold no
  address. `externalptr = ...`, a `switch` label, counted too.
- **Julia open:** `unsafe_copyto!` (its array form takes no address) and `unsafe_convert` without a `Ptr` are counted by
  neither side, as are `Ref{T}` in a `ccall` signature and an alias of `Ptr`.
- **PowerShell open:** `New-Object IntPtr`, `Marshal` reached through a variable, and `GetDelegateForFunctionPointer`.
- **R open:** a function that takes or returns an external pointer without naming the type (most `.Call` wrappers).

## `pointers`: Python and Java (#11125)

Read from the `ast` module (Python) and the language pack's parser nodes (Java), per function, on the pinned
language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Python | names the file's import binds to `ctypes`' `POINTER`, `pointer`, `byref`, `addressof`, `c_void_p`, `c_char_p`, `c_wchar_p`, `string_at`, `wstring_at`, `memmove`, `memset` and the function-pointer types; `.from_address`; numpy's `.ctypes.data` / `.data_as`; `ffi.addressof`, `from_buffer`, `memmove`, `string`, `unpack`, `buffer` | 1.0 / 1.0 (4,341 functions, 1 site) |
| Java | `MemorySegment`, `MemoryAddress`, `AddressLayout`, `SymbolLookup`; `ValueLayout.ADDRESS`, `ADDRESS_UNALIGNED`, `OfAddress`; `getAddress` / `putAddress` on an `Unsafe` receiver | `no-instances` (802 functions) |

- **Python (fixed):** only `ctypes.POINTER`, `c_void_p` and `byref` counted. Bare `POINTER(...)`, `ctypes.pointer`,
  `addressof`, `c_char_p` and the rest were missed.
- **Java (fixed):** `MemoryLayout` and every `ValueLayout` counted, `ValueLayout.JAVA_INT` included. A layout describes
  bytes and holds no address. `MemoryAddress` and `Unsafe.getAddress` / `putAddress` were missed.
- **Python open (rule):** a bare `pointer(`, `memmove(` or `memset(` and an aliased module (`ct.pointer(`): one line
  cannot see the import. Neither side counts `cast` (`safety_bypasses`') or `ffi.new` (`memory_alloc`'s).
- **Java open:** a statically imported `ADDRESS`, `Unsafe.copyMemory` / `setMemory` / `getInt(address)`, and
  `segment.address()` without a named address type.

## `pointers`: Kotlin and Ruby (#11125)

Read from the language pack's parser nodes, per function, on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Kotlin | the cinterop address types (`CPointer`, `COpaquePointer`, `CPointed`, `CFunction`, `CValuesRef`, the `...PointerVar` types, `CArrayPointer`, `NativePtr`), `toCPointer`, `staticCFunction`, `.ptr`, `.pointed`, `.addressOf(...)`, and Java's FFM / `Unsafe` address names | `no-instances` |
| Ruby | `FFI::Pointer`, `AutoPointer`, `Function`; `Fiddle::Pointer`, `Function`, `TYPE_VOIDP`; `:pointer` in a signature or layout; `read_` / `write_` / `get_` / `put_pointer` and the `_array_of_` forms | `no-instances` |

- **Kotlin (fixed):** `CValue`, a struct passed by value, counted. `.ptr`, `.pointed`, `addressOf`, `staticCFunction` and the
  FFM names were missed.
- **Ruby (fixed):** only the three type names counted. `:pointer` signatures, pointer reads and writes, `FFI::Function` and
  `TYPE_VOIDP` were missed.
- **Kotlin open:** an `import ... as` alias, and `objc` interop pointer types (`ObjCObjectVar`).
- **Ruby open:** a signature symbol that opens a paren-less call (`callback :cb, ...` with the pointer on a later,
  comma-less line), and a pointer read without a receiver. The rule cannot see the call, so a `:pointer` after a comma in
  `attr_accessor` counts there and not in the reader.
- Objective-C and the other languages have a `pointers` rule and no cell yet. Objective-C needs a ruling first: `NSString *s` is pointer
  syntax for an ARC-managed reference.

## `pointers`: Lua and PHP (#11125)

Read from the language pack's parser nodes, per function, on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Lua | LuaJIT's `ffi.cast`, `new`, `string`, `copy`, `fill`, `addressof` | `no-instances` |
| PHP | `FFI::cast`, `addr`, `string`, `memcpy`, `memset`, `memcmp`; `cast` / `addr` on `$ffi` or `$this->ffi` | `no-instances` |

- **Lua (fixed):** `ffi.cdef`, `typeof`, `sizeof`, `alignof` and `offsetof` counted, which take or follow no address.
  `ffi.addressof` was missed.
- **PHP (fixed):** `FFI::new` (`memory_alloc`'s, counted there) and `FFI::scope` (loads bindings) counted. `FFI::string`,
  the `mem*` calls and the instance `cast` / `addr` were missed.
- **Lua open:** `ffi.new` of a plain value type counts, because Lua's `memory_alloc` does not count `ffi.new`; an aliased
  module (`local C = require("ffi")`), calls through a localised `local cast = ffi.cast` (one site, at the binding) and `ffi.gc`.
- **PHP open:** an FFI object under another name, `FFI\CData` type hints, `FFI::isNull`, and class names in another case.

## `pointers`: Scala, F# and Crystal (#11125)

Read from the language pack's parser nodes, per function, on the pinned language-crucible v1.9.0 with
`tree-sitter-language-pack` 1.29.0. Import lines, comments and strings never count.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Scala (`scala`) | `Ptr[`, `CString`, `CVoidPtr`, `CFuncPtr*`, `toPtr`, `fromCString` / `toCString` and the wide forms, `ptr.` and `!ptr` | `no-instances` (575 functions) |
| F# (`fsharp`) | `nativeptr`, `NativePtr`, `nativeint`, `unativeint`, `voidptr`, `IntPtr`, `UIntPtr`, `fixed`, `&&x`, the `Marshal` address calls | `no-instances` (268 functions) |
| Crystal (`crystal`) | `Pointer` (not its `malloc`), `pointerof`, `to_unsafe`, a `T*` / `T**` type suffix | 1.0 / 1.0 (361 functions, 2 sites) |

- **Scala (fixed):** `CStructN` (a layout type) counted.
- **Scala open (owner question):** the rule counts the `scala.scalanative.unsafe` import line (pinned by #7863) though it
  takes no address. The reader skips imports.
- **F# (fixed):** `byref` / `inref` / `outref` (managed references), `stackalloc` (`memory_alloc`'s) and any `Marshal.` name
  counted. `unativeint` and `&&x` were missed.
- **Crystal (fixed):** `Pointer.malloc` (`memory_alloc`'s) counted, and a `T*` type suffix was missed.
- **Scala open:** `!p` and `p(i)` on a `Ptr` under another name need the value's type.
- **F# open:** `&&x` as a bare argument (`f &&x`) reads like the boolean operator, so neither side counts it.
- **Crystal open:** the grammar fails on `lib` blocks; `Array(T)*` and `T*?` are not matched by the rule.

## `class_start` and `func_start`: COBOL, JCL, HLASM and BMS (#11125)

The language pack has no grammar for these, so each is read by the repo's own statement reader (`tests/tools/family_oracle_mainframe_decl.py`): the
deterministic translator's COBOL parser, `job_flow._statements` for JCL, `det/hlasm.statements` for HLASM and BMS. A reader that refuses a
source reports the file as unmatched, never as zero. Cells are on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| COBOL | `PROGRAM-ID`, `CLASS-ID`, `INTERFACE-ID` (the name may sit on the next line). Functions: a paragraph or section header the translator's parser reads (commented-out headers are not) | class_start 1.0 / 1.0; func_start 0.969 / 1.0 |
| JCL | `JOB` statement. Functions: an `EXEC` statement, named or not, continued or not | class_start 1.0 / 0.983; func_start 1.0 / 1.0 |
| HLASM | `name DSECT`. Functions: `name CSECT / RSECT / START / DFHEIENT` and an in-file macro prototype (a labelless CSECT has no name) | class_start 1.0 / 1.0; func_start 1.0 / 1.0 |
| BMS | `name DFHMSD` that is not the `TYPE=FINAL` closer. Functions: `name DFHMDI` | class_start 1.0 / 1.0; func_start 1.0 / 1.0 |

What differs:

- **COBOL `func_start` 0.969** is an over-count: in the NIST CCVS85 files (not a burned estate) the engine also reports names the parser does not
  read as paragraphs, such as the program-name text in the identification area, a data-division line and a word in a comment (`DB3024.2`
  lines 3, 5 and 12). Not fixed in this slice. 98 of the 440 COBOL files are programs the parser refuses (unmatched, not scored).
- **JCL `class_start` recall 0.983**: the engine misses two JOB cards in a burned estate's installer jobs (`sampcma.jcl`, `sampwui.jcl`) whose
  job names are placeholders (`<NAME>`). `<` is not a valid JCL name character, so the reader is looser than IBM's grammar and the engine's name class is right. No engine change.
- Not covered here: assembly, Easytrieve and CLIST have a rule and no cell (see the Scheme, Tcl and ABAP section below for the others).

## `class_start` and `func_start`: Scheme, Tcl types and ABAP (#11125)

Scheme and Tcl are read with the language pack's grammar (`family_oracle_declarations.py`), ABAP with the repo's own statement reader
(`family_oracle_mainframe_decl.py`: statements split on `.`, `*` / `"` comments and `'` / backtick / `|` literals blanked). Cells are on the pinned language-crucible v1.9.0.

| Language | Reading | Cell (precision / recall) |
|---|---|---|
| Scheme | Types: a `(define-record-type name ...)` list, the name plain or as a `(name ...)` list. Functions: `(define (f ...) ...)` and `(define f (lambda / case-lambda / named-lambda ...))`, at any depth (an internal define opens a body); a value define, a `let loop` and comments are not | class_start 1.0 / 1.0 (12 files); func_start 0.95 / 1.0 |
| Tcl | Types: `oo::class create Name`, `snit::type Name`, `itcl::class Name` (`oo::class destroy` is not a type). Functions: unchanged (`proc`) | class_start `no-instances` (32 files, no type declared in the crucible) |
| ABAP | Types: `CLASS x DEFINITION` and `INTERFACE x` that are not `DEFERRED` / `LOAD`. Functions: `METHOD`, `FORM`, `FUNCTION`, `MODULE` statements (`METHODS` and `PERFORM` are not) | class_start 0.5 / 1.0 (over-counts); func_start 1.0 / 1.0 |

What differs:

- **ABAP `class_start` 0.5 (fixed, #11125)** was an engine over-count: the rule's lookahead (`[ \t\n.]`) also accepted `CLASS x IMPLEMENTATION.`, the body of a type
  already counted at its `DEFINITION` (41 `IMPLEMENTATION` statements against 43 definitions in the crucible), and the forward forms `DEFINITION DEFERRED` /
  `DEFINITION LOAD` / `INTERFACE x LOAD`. The rule now requires `DEFINITION` after `CLASS` (the header may span lines) and refuses `DEFERRED` / `LOAD`
  in the statement. Crucible: n_family 90 -> 45, oracle 45, precision 0.5 -> 1.0, recall 1.0; no other cell moved. Open siblings of the same shape (an owner
  reading each, not changed): Objective-C `@implementation` and category `@interface`, Swift `extension`.
- **Scheme `func_start` 0.95**: the rule's regex agrees with the oracle line for line on `racket/io.ss` (172 each), yet the engine reports 177 there
  (also 420 against 394 in `cpnanopass.ss`, 28 against 27 in `nanopass_meta-parser.ss`). The surplus comes from the scan pipeline, not the regex; not traced.
- Groovy has no reading: the pack's `groovy` grammar parses `class A extends B {` as a generic `command`, so no declaration node exists.
- No engine rule was changed in this slice (no golden moves).

## `class_start` and `func_start`: languages with no cell (#11122)

Every language whose profile has a `class_start` or `func_start` rule is either scored (`tests/family_validity_baseline.json`) or
listed here with the reason it is not. `tests/tools/test_family_declaration_coverage_11125.py` pins both lists, so a language
that gets a cell, or loses its rule, fails until its line is removed. The oracle is unmeasured for these; the signal is not
claimed correct.

| Languages | Family | Why there is no cell |
|---|---|---|
| `hcl`, `html`, `css`, `yaml`, `dockerfile` | both | Config or markup: the grammar has no node for a named type or callable. |
| `assembly`, `agc_assembly` | `func_start` (and `class_start` for `assembly`) | A label is a jump target as often as a callable; no declaration form. |
| `makefile` | `func_start` | A target is a rule, not a callable. |
| `groovy` | both | The pack's grammar parses a class or method as a generic `command` node (checked 2026-12-19: no node type names a declaration). |
| `batch` | `func_start` | The grammar reads every `:label`, even `:eof`, as `function_definition` and cannot see `call :x`, so it cannot separate a subroutine from the labels the rule's call-target filter drops. |
| `livecode`, `yacc`, `zscript` | both | No grammar in the language pack. |
| `m4`, `acs`, `clist`, `easytrieve` | `func_start` | No grammar in the language pack. |
| `embedded_python` | both | A snippet profile reached only inside a host file; scored under the host language. |
| `lua` | `class_start` | A table bound to a name is a naming habit, not a grammar node (`func_start` is scored). |

The class sweep for #11122's first two checklist lines is finished: every other rule-bearing language has a cell. The remaining
line, `structural_boundaries`, waits for the owner's ruling in `docs/structural_boundaries_decision.md`.

## `state_mutation`: Crystal, Zig and Haskell; `encapsulation`: Crystal (#11125)

The readings follow the two rule contracts. Numbers are functions on language-crucible v1.9.0.

| Cell | Read as | Precision / recall |
|---|---|---|
| crystal `state_mutation` | assignment, operator and multiple assignment (not `_ =`), `<<`, a mutator method on a receiver | 1.0 / 1.0 |
| crystal `encapsulation` | a `private` or `protected` marker | 1.0 / 1.0 |
| zig `state_mutation` | an assignment statement; not a `var`/`const` declaration, `_ =` or a struct-literal field | 0.999 / 0.992 |
| haskell `state_mutation` | a cell operation (`writeIORef`, `modifyTVar'`, ...) used as a value; not a type, import or bind | 1.0 / 1.0 |

The first run had recall 0.903 (crystal) and 0.893 (zig): both rules saw a write only at the start of a line.
They now also read the other places a statement or a condition starts, and member, item and list targets.

Still open in the rules:

- zig: a target whose index spans lines.
- crystal: a mutator call without parentheses on an implicit receiver; an assignment inside a call's arguments
  (`f(x = v)`), which the text cannot tell from a default parameter.
- haskell: the rule also matches an operation name in a comment, a string or a binder name. Not changed here.

Reader limit: after a `{% if %}` macro the Crystal grammar can lose a method's `end` and read the next methods as
its body. A method that holds another method or type is left unmatched.

## `state_mutation`: F# and OCaml; `encapsulation`: F# (#11125)

Numbers are functions on language-crucible v1.9.0.

| Cell | Read as | Precision / recall |
|---|---|---|
| fsharp `state_mutation` | a `<-` store, a `:=` write, `incr` / `decr`, a .NET static write (`Array.Reverse`, `Buffer.BlockCopy`, `Interlocked.*`), or a collection method (`Add`, `Remove`, ...) whose result is thrown away | 1.0 / 1.0 |
| fsharp `encapsulation` | a `private` or `internal` function or member | 1.0 / 1.0 |
| ocaml `state_mutation` | a `<-` store, a `:=` write, `incr` / `decr`, or a standard library function that changes its argument | 1.0 / 1.0 |

The first run had fsharp recall 0.62: the rule saw a write only at the start of a line. It now reads `<-` and `:=`
wherever they stand.

The F# reading once missed the static writes, so the two crucible functions that reverse a local array in place
(`Array.Reverse arr`) read as false hits. Both are real writes; the reading now counts them.

The fsharp rule reads a mutator method (`items.Add(x)`) only where the call stands as a statement, alone or piped to
`ignore`. A mutator whose result is used (`let ok = d.TryAdd(k, v)`) is missed by both the rule and the reading.

The ocaml rule and reading name the in-place functions of `Array`, `Bytes`, `Hashtbl`, `Buffer`, `Queue`, `Stack` and
`Atomic`, and the `Labels` / `MoreLabels` twins of the first three. Still open in both: an opened or aliased module
(`open Queue`, `module H = Hashtbl`), a functor's table (`Tbl.add`), and `Dynarray`, `Bigarray` and `Weak`.

Ada and Fortran `private` are not measurable: the marker stands in a package or module section, outside the functions.
On the crucible 1 of 952 Ada functions and none of 222 Fortran functions holds one.

## `state_mutation`: Lua table fields and R re-bindings (#11125)

Both cells were below the bar because one line cannot decide them (contract corollary 1), so each got a scope filter.

| Cell | Before (precision / recall) | After |
|---|---|---|
| Lua `state_mutation` | 0.797 / 0.987 | 0.925 / 0.987 |
| R `state_mutation` | 0.969 / 0.796 | 0.975 / 1.0 |

- **Lua (`table_field`):** a `name =` directly inside `{ }` is a constructor field. A write inside a `function`, `if`, `do` or
  `repeat` block opened within the braces is still a statement.
- **R (`r_first_binding`):** a plain `x <- v`, `x = v` or `v -> x` counts when its function already bound `x` (a parameter, loop
  variable or earlier assignment), not for a first binding, a top-level one, a named argument, or the other branch of one
  `if`/`else`. A braceless `function` or branch body is read to the end of its line, which is approximate.
- **Still missed in Lua:** a write after a call result (`getmetatable(x).f = v`) or after a `::label::`.

## `state_mutation`: MATLAB and embedded_python; `encapsulation`: embedded_python (#11125)

- **MATLAB** declares nothing, so every `assignment` node is a write (state_mutation contract, corollary 1), plus a
  `set` / `setappdata` / `remove` call. A `name=value` argument and a `for` header are not assignments to the grammar.
  `out = x` on an output variable that appears nowhere else is the return value (#2654); a multi-output statement is
  never read that way, as in the detector's filter. The cell showed one rule gap, multi-output writes
  (`[m, i] = max(x)`), now read (recall 0.976 -> 1.0).
- **embedded_python** is Python's `ast` reading plus the hardware writes the rule names (`pin.value(1)`, `.on()`,
  `.off()`, `.high()`, `.low()`, `.toggle()`). Only the two families with sites in the crucible firmware are read
  (no `immutability_locks` or `pointers` site there). It shares `.py` with python, so only files the scan detected as
  the dialect are scored.
- **Python's rule (shared with embedded_python):** it now reads a write after a one-line compound header (`with x:`,
  `try:`, `else:`, ...) and more in-place mutators (`popleft`, `sort`, `add`, ...). State-mutation recall on language-crucible v1.9.0:
  python 0.990 -> 0.998, embedded_python 0.943 -> 1.0, precision unchanged (0.999 and 1.0).
- **Not read by the rule, left open:** a second MATLAB statement on a line (a count, not a presence miss in the
  corpus); `m.remove(k)` written as a method call. For python, a header holding its own `:`, a one-line `case` arm and
  an augmented assignment in a one-line `def` / `class`; `np.sort(x)` / `np.add(a, b)` over-count, since they return
  copies ([state_mutation_rule_contract.md](state_mutation_rule_contract.md), "Python and embedded Python").
- **No cell possible:** MATLAB `immutability_locks`, `encapsulation` and `pointers` markers sit on `classdef` /
  `properties` / `methods` blocks, outside any function.

## Open owner questions

Ruled 2026-11-24 (#8862, closed): `assert` is not an abort; `doc` is the structured form, N/A where a language has none.

1. Does `comprehensions` include generator expressions? The oracle counts them until ruled (the contract's "inline iteration form" may cover them; `lazy_evaluation` excludes them, which is a different family).
2. Is `??` (and `??=`) a `short_circuit` operator in C# and PHP? Until ruled it counts under `branch`.
Answered, no longer open: the `llm_api` absence entries (a rule only for python, javascript and typescript; every other
language is a stated absence, #9275, `### llm_api stated absences` in `docs/unplanted_family_contracts.md`).

## `func_start`: Haskell and Apex (#11122)

- **Haskell (recall 0.62 -> 0.93, precision 0.93 -> 0.82): an oracle over-read, fixed in the oracle.** The grammar reads
  a `let` or `where` value binding with no patterns (`lhs = expr`) as a `function` node, and the oracle counted it: 538 of
  its 1253 declarations on the crucible. A value is not a named executable block (the contract's sentence), so the oracle
  now counts an equation only when it takes patterns, binds a lambda (`\x ->`, `\case`) or is a top-level declaration
  (`main = do`), matching the reading OCaml's oracle already has (`let v = 1` is a value). The engine rule is unchanged: it
  counts a top-level type signature and an indented equation with parameters, so it also counts the signature of a
  top-level value; the 99 surplus hits are not traced further (precision 0.82, above the 0.8 bar).
  Part of the surplus is traced (#11125): `Options.hs` counts 51 engine vs 25 parser because the engine starts a function at every clause of a multi-clause
  instance method (`toJSON` x7) while the oracle counts a run of equations of one name once. The contract is silent on clauses, so this is a question, not a bug.
- **Apex (precision 0.80 -> 0.93): a real engine defect, fixed.** The method branch accepted `return`, `throw` and `else`
  as the return type, so `return getRecords(field, value);` read as a method `getRecords` (and `return (List<X>) v;` as a
  method named `return`). Those words are now excluded from the gate, the type and the name. Not a bodiless-signature
  case: the Apex surplus was all statements, so the open reading above does not apply to Apex.

## `func_start`: Solidity, Objective-C, JavaScript and Elixir (#11125)

- **Solidity (precision 0.846 -> 0.924): a real engine defect, fixed.** The rule counted `error X(...)` (30 lines) and
  `event X(...)` (5) as function starts. Neither opens an executable block (the contract's sentence); `args` still reads
  their parameter lists. The rest of the surplus (28 of 368 vs 340) is about 15 bodiless abstract / interface
  `function ...;` lines (the open bodiless-signature reading, untouched) and 4 Yul `function`s inside inline assembly
  in `LibRLP.sol`, which the oracle does not read as a declaration (an oracle limit).
- **Objective-C (precision 0.804 -> 0.901 on 312 vs 281) and JavaScript (0.877 -> 0.996): an oracle limit, recorded as
  unmeasurable.** tree-sitter's Objective-C and JavaScript (Flow-typed files) grammars emit error nodes and drop
  declarations: `AFURLSessionManager.m` reads 38 of 104 methods with 857 error nodes, `TFLMetalDelegate.m` 0 of 4. Both
  languages join C# in `GRAMMAR_ERROR_UNMEASURABLE`: a file the grammar cannot read is unmatched, not scored. Objective-C
  `class_start` moves with it (precision 0.818 -> 1.0 on 9 files). The engine rules are unchanged.
- **Objective-C residual (`AFURLRequestSerialization.m`, 100 engine vs 88 parser), traced, rule unchanged:** the grammar reads
  the file cleanly (no error nodes) and every engine-only site is a bodiless method prototype in a private `@interface`
  block inside the `.m` file: ten start lines (seven one-line `- (T)m;` at 85, 87, 169, 649-651 and 1029, and three
  multi-line signatures ending in `;` at 166, 638 and 1030); the other two of the 12 are not traced to a line (the scan holds 98 function rows against
  `struct_func_start` 100). No parser-read method is missed (oracle-only: none).
  It is the open bodiless-signature reading again, so it waits on that owner ruling with Kotlin, TypeScript, Dart, C#, Java,
  Elixir and Solidity. The rule counts `- (void)doThing;` on purpose (`test_objectivec_func_start_handles_vertical_method_signatures`);
  `test_objectivec_func_start_counts_interface_prototypes_11125` pins that reading so a ruling changes it consciously.
- **Elixir `func_start` (0.955, surplus 46), traced, rule unchanged:** the surplus is bodiless function heads
  (`def utc_today(calendar \\ Calendar.ISO)` and `def leap_year?(date)` before the clauses, mostly in
  `calendar_date.ex`, `calendar_naive_datetime.ex`, `calendar_time.ex`). It is the open bodiless-signature reading, so
  it waits on that owner ruling with Kotlin, TypeScript, Dart, C#, Java.
