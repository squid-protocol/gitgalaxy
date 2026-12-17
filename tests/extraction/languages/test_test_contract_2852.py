# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""
The `test` contract (#2852, docs/test_rule_contract.md), held across every
corpus language in one place.

    One hit is a site that engages a testing framework: a test-case or fixture
    declaration, a framework assertion or expectation, or the framework named
    as such -- never the language's own runtime guard.

The per-language strict suites keep their one positive/negative pair per
signal; this module pins the contract's corollaries -- exactly the shapes the
46-language audit found the old rules disagreeing on:

  C1 the runtime guard is safety's: the language's built-in production
     assertion (C's assert.h macro, python/embedded_python's `assert`
     statement, Lua's `assert(`) guards the running program and is safety's
     hit (#2626's python precedent, extended); a framework's assertion form
     (CU_ASSERT, ASSERT_*/EXPECT_*, assertEquals, luassert's assert.<chain>)
     is test's
  C2 one statement is one hit; a module qualifier is not a separate hit from
     the call it qualifies (perl `Test::More::ok(` = 1, was 2)
  C3 the ambiguity anchor: an everyday word fires only anchored to its
     framework form -- dart's bare `test`/`group` matched a predicate
     parameter and a loop variable, php's bare `test`/`mock` matched Twig's
     `->test(` method and a `$mock` variable, cobol's `TEST-CASE` matched
     hyphenated identifiers (`UT-TEST-CASE-COUNT`, the #2622 shape)
  C4 naming the framework counts, once: an unambiguous framework name
     (pytest, unittest, PHPUnit, Test::More, busted) is test evidence
     wherever it appears
  C5 stated absence: a language with no per-case idiom a framework executes
     records None (yacc -- `%expect` is a one-shot declarative pragma;
     jcl/markdown are n/a)

Each language lists (positives, negatives). A positive must match at least
once; a negative must not match at all. `COUNTS` pins one-statement-one-hit
shapes.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _strict_harness import assert_redos_immune  # type: ignore


def _rule(lang, signal="test"):
    return LANGUAGE_DEFINITIONS[lang]["rules"][signal]


# lang -> (positives, negatives)
CASES = {
    # --- C1: the runtime guard is safety's ---------------------------------------
    "c": (
        [
            "TEST(kit);",
            "RUN_TEST(kit);",
            "CU_ASSERT(x);",
            "CU_ASSERT_PTR_NOT_NULL(x);",
            "EXPECT_EQ(a, b);",
            "ASSERT_TYPE_LOCK_HELD();",
            "assert_int_equal(a, b);",  # cmocka
            "will_return(f, 2);",
            "value = mock();",
            "static void kit(void **state)",
            "ck_assert_msg(x, y);",  # Check
            "START_TEST(kit)",
            "tcase_add_loop_test(tc, kit, 0, 4);",
            "TEST_ASSERT_EQUAL_INT8(1, x);",  # Unity
            "TEST_IGNORE();",
            "void setUp(void)",
            "Test(suite, kit)",  # Criterion
            "cr_assert_eq(a, b);",
        ],
        [
            "assert(value);",
            "assert (x > 0);",
            "static_assert(sizeof(int) == 4);",
            "tcase_send(msg);",
            "srunner_register_lfun(sr, f);",
            'fail("bad header");',
            "void test_mode(void)",
            "enum { ASSERT_OK, EXPECT_MORE };",
            "Test(value);",
            "if (mock) return TEST_MODE;",
        ],
    ),
    "embedded_python": (
        ["suite = unittest", "bench = pytest", "def test_boot():", "m = Mock()"],
        ["assert isinstance(value, int)", "assert x == 1"],
    ),
    "lua": (
        ["busted(kit)", "luassert(kit)", "assert.are.equal(a, b)", "assert.True(ok)", 'describe("x", f)'],
        ["assert(os.remove(file))", "assert(f:close())", "local assert = tasty.assert"],
    ),
    "cpp": (  # #11121: the framework macros; `FAIL` / `SetUp` only as the empty call / the declaration
        [
            "TEST(Suite, Name) {",
            "TEST_P(Suite, Name) {",
            "TYPED_TEST_P(Suite, Name) {",
            'TEST_CASE_METHOD(Fx, "n") {',
            "TEST_METHOD(Name) {",
            'TEMPLATE_TEST_CASE("n", "[t]", int) {',
            'DOCTEST_TEST_CASE("n") {',
            "BOOST_AUTO_TEST_CASE(n) {",
            "BOOST_CHECK_EQUAL(a, b);",
            "CPPUNIT_ASSERT_EQUAL(a, b);",
            "CU_ASSERT_TRUE(x);",
            "EXPECT_PRED3(p, a, b, c);",
            "ASSERT_PRED_FORMAT2(f, a, b);",
            "ADD_FAILURE() << x;",
            "ON_CALL(m, f()).WillByDefault(Return(1));",
            "MOCK_CONST_METHOD1(f, int(int));",
            "FAIL() << x;",
            "SUCCEED();",
            "void SetUp() override;",
            "void Fx::TearDown()\n{",
            "static void SetUpTestSuite() {",
        ],
        [
            "SetUp();",
            "fx.TearDown();",
            "void SetUp();",
            "FAIL(status);",
            "if (status == FAIL) {",
            "fail();",
            "ADD_FAILURES(n);",
            "TEST_PATH",
            "assert(value);",
            "static_assert(sizeof(int) == 4);",
        ],
    ),
    # --- C2: a qualifier is not a separate hit -----------------------------------
    "perl": (
        ["Test::More::ok($kit);", "subtest($kit);", "use Test::More;", "cmp_ok($a, '==', $b);"],
        ["croak($value);", "confess($value);", "okay(1, 'fine');"],
    ),
    # --- C3: the ambiguity anchor ------------------------------------------------
    "dart": (
        ["group('kit', kit);", "setUp(kit);", "test('adds', body);", "expect(a, b);", "testWidgets"],
        ["if (test(element)) {", "for (final g in group) {", "testMode = true;", "regroup(items);"],
    ),
    "php": (
        [
            "PHPUnit::run($kit);",
            "assertTrue($kit);",
            "test('adds', function () {",
            "$this->expects($this->once())",
            # #11121: declarations, fixtures, the Assert vocabulary, expectations, mock builders, Mockery
            "public function testAdds(): void {",
            "public function test_adds( $a, $b = [] ) {",
            "protected function setUp(): void {",
            "public static function tearDownAfterClass() {",
            "#[Test]",
            "$this->assertStringContainsString('a', $b);",
            "self::assertCount(2, $rows);",
            "static::assertArrayHasKey('id', $row);",
            "Assert::assertInstanceOf(Kit::class, $kit);",
            "$this->expectException(Boom::class);",
            "$this->markTestSkipped('no db');",
            "$kit = $this->createMock(Kit::class);",
            "$kit = $this->getMockBuilder(Kit::class)",
            "$kit->shouldReceive('run');",
            "->willReturnCallback($fn);",
        ],
        [
            "$this->stream->current->test(Token::STRING_TYPE)",
            "$mock = static::isMock()",
            "unit test notes",
            # #11121: an ordinary method, an interface's signature, a private helper
            "public function testimony($a) {",
            "function testForAccountLink( $user );",
            "function tearDown( $status );",
            "private function testBit( $value ) {",
            # C1: a project's own guard is not PHPUnit's vocabulary
            "$this->assertValidState();",
            "Assert::notNull($kit);",
            "$job->fail($e);",
            "$builder->method('x');",
            "return tap(static::createMock(), $fn);",
        ],
    ),
    "cobol": (
        ["ASSERT RESULT-ONE.", "ZUNIT RESULT-TWO.", "READY TRACE."],
        ["MOVE UT-TEST-CASE-COUNT TO UT-TEST-CASE-NUMBER", "UT-TEST-CASE-NUMBER '. '"],
    ),
    # --- #2853: bare-word menus in languages the crucible now measures -----------
    "ruby": (  # C3: anchor rspec/minitest words; ruby has no runtime assert (C1 n/a)
        [
            'describe "x" do',
            'context "when y" do',
            'it "does" do',
            "before(:each)",
            "before do",
            "let(:user)",
            "subject { described_class }",
            "expect(x).to be",
            "assert_equal a, b",
            "refute_nil x",
            "def setup",
        ],
        [
            "# the context.",
            'require "bundler/setup"',
            "Struct.new(:name, :failures, :assertions)",
            "named after the method",
            "before the request",
        ],
    ),
    "javascript": (  # C3 anchors + C1 (bare `assert` runtime is safety's; keep chai `assert.`)
        [
            'describe("x", () => {',
            "expect(x).toBe(1)",
            "it('adds', () => {",
            "assert.equal(a, b)",
            "beforeEach(() => {",
            "afterEach(() => {",
            "jest.fn()",
            "cy.visit('/')",
        ],
        [
            "if (methodName === 'assert') {",
            "/* assert on the output */",
            "myRegex.test('x')",
            "transparency. Blending",
            "const describer = 1",
        ],
    ),
    "typescript": (  # #11121: the JavaScript anchors, plus TS method headers, which are declarations
        [
            "describe.only('x', () => {",
            "it.each(table)('adds %i', (a) => {",
            "test.skipIf(isWin)('x', () => {",
            "xit('x', () => {",
            "describe.each`\n  a | b\n`('x', f)",
            "expect(x).toBe(1)",
            "expect.assertions(1)",
            "assert.equal(a, b)",
            "beforeAll(() => {",
            "vi.mock('./x')",
            "cy.visit('/')",
            "import { x } from 'vitest'",
        ],
        [
            "assert(value);",
            "console.assert(value);",
            "myRegex.test('x')",
            "injected.expect(token)",
            "async expect(p: P): Promise<R> {",
            "beforeEach(hook: Hook): void {",
            "global.afterEach = after;",
            "test(name: string): boolean;",
            "public test(@Decorator(data) param) {}",  # #11125: decorator parens
            "public static test(",  # #11125: a signature wrapped over lines
            "private async it(cb = () => 1) {",
            "protected override expect(\n",
            "if (methodName === 'assert') {",
            "const describer = 1",
        ],
    ),
    "java": (  # C1: `assert...(` keeps JUnit `assertEquals(`, drops the runtime `assert(cond)` statement
        [
            "@Test",
            "@ParameterizedTest",
            "assertEquals(a, b)",
            "assertThat(x).isNull()",
            "verify(mock).run()",
            "when(mock.get())",
        ],
        ["assert(cond);", "assert x > 0;", "assert cond : message;"],
    ),
    "groovy": (  # C1: keeps `assertEquals(`, drops groovy's parenthesized power-assert; Spock labels stay
        ["@Test", "given:", "when:", "then:", "expect:", "assertEquals(a, b)", "assertTrue(ok)"],
        ["assert(x)", "assert x == y", "assert (result > 0)"],
    ),
    "assembly": (  # C3: keep the nasm `testcase` macro + call-anchored `it(`, drop the `(?i)` prose menu
        ["%macro testcase 2", "testcase {", "it (foo)", "TESTCASE macro"],
        ["; describe the loop", "assert clarity of intent", "; expect failure here", "ASSERT(sizeof == 8)"],
    ),
}

# One statement is one hit (C2), and the plant shapes stay pinned.
COUNTS = [
    ("perl", "Test::More::ok($kit);", 1),
    ("perl", "    Test::More::ok($kit);\n    subtest($kit);", 2),
    (
        "c",
        "int probe_test(int kit) {\n    TEST(kit);\n    RUN_TEST(kit);\n}\nint probe_safety(int v) {\n    assert(v);\n}",
        2,
    ),
    (
        "embedded_python",
        "def probe_test(kit):\n    suite = unittest\n    bench = pytest\ndef probe_safety(value):\n    assert isinstance(value, int)",
        2,
    ),
    ("dart", "int probeTest(int kit) {\n  group('kit', kit);\n  setUp(kit);\n}", 2),
    ("lua", "function probe_test(kit)\n  busted(kit)\n  luassert(kit)\nend", 2),
    ("cobol", "       PROBE-TEST.\n           ASSERT RESULT-ONE.\n           ZUNIT RESULT-TWO.", 2),
    ("php", "public function probe_test($kit) {\n    PHPUnit::run($kit);\n    assertTrue($kit);\n}", 2),
    # #11121: one mock chain is one hit; the next statement is its own
    (
        "php",
        "$kit->expects($this->once())\n    ->method('run')\n    ->willReturn(1);\n$this->assertSame(1, $kit->run());",
        2,
    ),
    ("php", "public function testRun() {\n    $kit = $this->createMock(Kit::class);\n}", 2),
    ("cpp", "TEST_P(S, N) {\n  EXPECT_CALL(m, f());\n  EXPECT_PRED3(p, a, b, c);\n}", 3),  # #11121
    # #2853
    ("ruby", "def probe\n  assert_equal a, b\n  refute_nil x\nend", 2),
    ("ruby", "x = respond_to?(:foo)\n# context here", 0),
    ("javascript", "describe('x', () => {\n  expect(a).toBe(b);\n});", 2),
    ("javascript", "if (name === 'assert') doThing();", 0),
    ("typescript", "it.skipIf(c).each(t)('x', f);\nexpect(a).toBe(1);", 2),  # #11121: a modifier chain is one hit
    (
        "java",
        "@Test\nvoid t() { assertEquals(a, b); assert(raw); }",
        2,
    ),  # framework assert counts, runtime assert(raw) does not
    (
        "groovy",
        "def 'spec'() {\n  expect:\n  assertEquals(a, b)\n  assert(raw)\n}",
        2,
    ),  # label + framework assert; power-assert(raw) excluded
    (
        "assembly",
        "%macro testcase 2\n; describe the flow\ntestcase {",
        2,
    ),  # macro decl + invocation; comment prose excluded
]

PAYLOADS = [
    "assert" * 30000,
    "assert(" * 20000,
    "Test::More::" * 20000,
    "test(" * 30000,
    "test('" + "a" * 100000,
    "group(  " * 20000,
    "-TEST-CASE" * 20000,
    "UT-TEST-CASE-" * 20000,
    "\t" * 50000 + "expect(",
    "ok(" * 40000,
    "it.each" * 20000,
    "it.skipIf(" * 20000,
    "expect(" * 20000,
    "assert<" * 20000,
    "TEMPLATE_" * 20000,
    "BOOST_" + "a_" * 50000,
    "void " + "a" * 100000,
    "void SetUp(" + " " * 100000,
    "FAIL(" + " " * 100000,
    # #11125: the header guard's one level of nested parens
    "test(" + "()" * 50000,
    "it(" + "(a" * 50000,
    "expect(" + " " * 100000,
]


@pytest.mark.parametrize("lang", sorted(CASES))
def test_test_contract_positive_and_negative(lang):
    rule = _rule(lang)
    positives, negatives = CASES[lang]
    for text in positives:
        assert rule.search(text), f"{lang}: contract positive did not match: {text!r}"
    for text in negatives:
        hits = [m.group(0) for m in rule.finditer(text)]
        assert not hits, f"{lang}: contract negative matched {hits!r} in {text!r}"


@pytest.mark.parametrize("lang,text,expected", COUNTS)
def test_test_one_statement_is_one_hit(lang, text, expected):
    hits = [m.group(0) for m in _rule(lang).finditer(text)]
    assert len(hits) == expected, f"{lang}: expected {expected} hits, got {hits!r}"


def test_test_runtime_guard_is_safetys_hit_alone():
    """C1: the retired duals stay single-owner -- safety still claims the
    runtime guard the test rule dropped (mass conserved, #2765's shape)."""
    for lang, guard in [
        ("c", "assert(value);"),
        ("embedded_python", "assert isinstance(value, int)"),
        ("lua", "assert(os.remove(file))"),
        ("python", "assert x == 1"),
        # #2853: java's and groovy's parenthesized runtime assert is safety's now
        ("java", "assert(cond);"),
        ("groovy", "assert(x)"),
        # #11121
        ("typescript", "assert(value);"),
        ("typescript", "console.assert(value);"),
        ("typescript", "assert<Foo>(value);"),
    ]:
        assert _rule(lang, "safety").search(guard), f"{lang}: safety lost {guard!r}"
        assert not _rule(lang).search(guard), f"{lang}: test still claims {guard!r}"


def test_typescript_assert_declaration_is_not_the_runtime_guard():
    """#11121: `function assert(` and a method header spelled `assert(` declare a guard; they do not run one."""
    for text in ["function assert(value) {", "  assert(value: unknown): asserts value {"]:
        hits = [m.group(0) for m in _rule("typescript", "safety").finditer(text)]
        assert not [h for h in hits if "assert(" in h.replace(" ", "")], text


@pytest.mark.parametrize(
    "lang,text,expected",
    [
        # #11125: a method header spelled like a call declares; a call never has a body after its `)`
        ("javascript", "static test(a) {}", 0),
        ("javascript", "async it(cb) {", 0),
        ("javascript", "  test(a) {", 0),
        ("javascript", "  test(a = f()) {}", 0),
        ("javascript", "  describe(x) {}", 0),
        ("javascript", "this.expect(tt.x)", 0),
        ("javascript", "if (x) expect(y)", 1),
        ("javascript", "if (ok && expect(y)) {", 1),
        ("javascript", ".expect(200, done)", 1),
        ("javascript", "it('adds', async () => {", 1),
        ("javascript", "beforeEach() {", 1),
        ("javascript", "QUnit.test('adds', function (assert) {", 1),
        ("javascript", "QUnit.assert.near(a, b);", 1),
        ("typescript", "  test(@Body() body) {}", 0),
        ("typescript", "public expect(@A() x) {", 0),
    ],
)
def test_test_js_header_is_not_a_call_11125(lang, text, expected):
    hits = [m.group(0) for m in _rule(lang).finditer(text)]
    assert len(hits) == expected, f"{lang}: {text!r}: expected {expected}, got {hits!r}"


_SHUNIT = ". ./shunit2\n"
_BATS = "#!/usr/bin/env bats\n"
SHELL_FILES = [
    ('testAdd() {\n  assertEquals 1 1\n  [ -n "$x" ] || fail "no"\n}\n' + _SHUNIT, 4),
    ('setUp() {\n :\n}\nfunction testX {\n startSkipping\n}\n. "${SHUNIT2_DIR}/shunit2"\n', 4),
    ("assertNotNull x; assertContains a b\nfailNotEquals a b\nfailFound a\n", 4),
    ("if ! fail; then :; fi\n. ${TH_SHUNIT}\n", 2),
    ("true; . ./shunit2\nfail x\n", 2),
    ('. ./lib.sh; source "$d/shunit2"\nfail x\n', 2),
    ("testAdd() {\n fail no\n}\n. ./lib.sh\n", 0),
    (". ./shunit2_helper\ntestX() { :; }\n", 0),
    ("assertTrue() { :; }\ncheck() {\n assertTrue 1\n}\n", 0),
    (_BATS + "setup() {\n load helper\n run foo\n assert_success\n}\n", 4),
    ("load test_helper\ncheck() {\n run foo; refute_output x\n bats_require_minimum_version 1.5.0\n}\n", 4),
    ('@test "adds" {\n  run add 1 2\n  skip\n}\n', 3),
    ("setup() {\n run cmake ..\n load x\n docker run img\n}\ntest_env() { :; }\n", 0),
    ("check() {\n echo 'assertEquals' \"; fail\" # ; run x\n}\n" + _SHUNIT, 1),
    ("cat <<EOF\ntestX() {\n. ./shunit2\nEOF\nfail x\n", 0),
    ("probe_test() {\n bats corpus\n shunit2 corpus\n}\n", 2),
]


@pytest.mark.parametrize("code,expected", SHELL_FILES)
def test_test_shell_words_need_the_framework_in_the_file_11121(code, expected):
    assert StructuralExtractor("shell", LANGUAGE_DEFINITIONS).splice(code, "")["equations"]["test"] == expected


SIBLING_FORMS = [
    # (language, rule, text, expected hits)
    (
        "java",
        "test",
        "@Nested class A {}\n@ExtendWith(MockitoExtension.class)\n@Spy Foo foo;\n@Captor ArgumentCaptor<X> c;",
        4,
    ),
    ("java", "test", "Foo f = mock(Foo.class); Bar b = spy(Bar.class); Mockito.reset(f);", 3),
    ("java", "test", "mock(); spy(x); void mockery() {}", 0),
    ("java", "test_skip", "Assumptions.assumeTrue(ok); assumeFalse(bad);", 2),
    ("java", "test_skip", "int assumed = 1; assume(x); userAssumeTrue(y);", 0),
    (
        "csharp",
        "test",
        "[TestFixture]\n[TestCase(1)]\n[DataRow(2)]\n[InlineData(3)]\n[OneTimeSetUp]\n[TestInitialize]",
        6,
    ),
    ("csharp", "test", "var m = new Mock<IFoo>(); m.Setup(x => x.Go(It.IsAny<int>()));", 2),
    ("csharp", "test", "var d = new Model<IFoo>(); builder.Setup(x); [Obsolete(1)]", 0),
    (
        "csharp",
        "test_skip",
        '[Ignore("later")]\n[Explicit]\nAssert.Ignore("x"); Assert.Inconclusive("y"); Skip.If(z);',
        5,
    ),
    ("csharp", "test_skip", "var ignore = 1; Skip.Value(x); [Obsolete(1)]", 0),
    (
        "rust",
        "test",
        '#[tokio::test(flavor = "multi_thread")]\n#[should_panic]\n#[bench]\n#[rstest]\n#[test_case(1)]',
        5,
    ),
    (
        "rust",
        "test",
        "use tokio_test::block_on; use serde_test::assert_tokens;\nproptest! {}\nassert_matches!(x, Some(_));",
        4,
    ),
    ("rust", "test", "#[derive(Debug)]\n#[inline]\nfn contest() {}\nmod tokio_tests {}", 0),
    ("rust", "test_skip", '#[ignore = "slow"]\n#[ignore]', 2),
    ("rust", "test_skip", "#[ignored_field]\nfn ignore() {}", 0),
    ("ruby", "test", "expect x\nexpect { y }\nexpect do z end\nis_expected.to eq 1", 4),
    ("ruby", "test", "describe Foo do\n  let!(:a) { 1 }\n  before { b }\n  it { is_expected }\nend", 5),
    ("ruby", "test", "scenario 'adds' do\nend\ndef test_adds\nend", 2),
    ("ruby", "test", "lexer.expect :id\nx = expected\nfeature_flag = 1\nitem = 2\ndef testing\nend", 0),
    ("ruby", "test_skip", "xcontext 'a' do\nxspecify 'b'\npending 'c'\npending do\nomit 'd'", 5),
    ("ruby", "test_skip", "pending_orders = 1\nreturn pending\nomitted = 2", 0),
]


@pytest.mark.parametrize("lang,signal,text,expected", SIBLING_FORMS)
def test_test_sibling_framework_vocabularies_11125(lang, signal, text, expected):
    """#11121: the whole framework vocabulary counts (Mockito, NUnit / MSTest / Moq, rust attributes, rspec forms), an ordinary word does not."""
    hits = [m.group(0) for m in _rule(lang, signal).finditer(text)]
    assert len(hits) == expected, f"{lang}.{signal}: {text!r}: expected {expected}, got {hits!r}"


SHELL_SKIP_FILES = [
    ("testX() {\n startSkipping\n}\n. ./shunit2\n", 1),
    ("startSkipping\nskip\n", 0),
    (_BATS + '@test "x" {\n  skip "later"\n  run foo\n}\n', 1),
    (_BATS + "skip_this() { :; }\nskip=1\n", 0),
    (". ./shunit2\nskip\n", 0),
    (_BATS + 'echo "to skip: skip"\n# skip\n', 0),
    (_BATS + "cat <<EOF\nskip\nEOF\n", 0),
    ("skip() { :; }\n" + _BATS + "skip\n", 0),
    ("check() {\n  mock server\n}\n#SKIP\n", 1),
]


@pytest.mark.parametrize("code,expected", SHELL_SKIP_FILES)
def test_test_skip_shell_words_need_the_framework_in_the_file_11125(code, expected):
    assert StructuralExtractor("shell", LANGUAGE_DEFINITIONS).splice(code, "")["equations"]["test_skip"] == expected


def test_test_stated_absence_rows_carry_no_rule():
    """C5: yacc's absence is deliberate (ledger yacc-test-no-native-testing-
    concept); the rule stays None rather than an empty pattern."""
    assert LANGUAGE_DEFINITIONS["yacc"]["rules"].get("test") is None


@pytest.mark.parametrize("lang", sorted(CASES))
def test_test_contract_rules_are_redos_immune(lang):
    rule = _rule(lang)
    for payload in PAYLOADS:
        assert_redos_immune(rule, payload, timeout_sec=3.0)
