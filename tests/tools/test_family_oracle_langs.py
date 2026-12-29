# ruff: noqa: S101
"""#8863: the tree-sitter oracles written per language beyond the first six (C#, Kotlin, Swift, Scala; Ruby, PHP, Lua, shell; C++).

Each case is one construct in one language: [language, source, function, oracle key, expected count], in family_oracle_cases.json. They were written
against each grammar and pin the readings the oracles make of the family contracts (an anonymous callable, a bitwise operator in operator position, a
handler is not a branch, a doc comment in the language's own style, ...). The scored numbers on real repositories are in tests/family_validity_baseline.json.
"""

import json
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parents[1]))
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parents[0] / "extraction" / "languages"))
import family_oracle as fo  # noqa: E402
import family_oracle_specs_c as fosc  # noqa: E402
import family_oracle_ts as ts  # noqa: E402
from _strict_harness import assert_redos_immune  # noqa: E402

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

try:
    import tree_sitter_language_pack  # noqa: F401

    HAVE_TS = True
except ImportError:
    HAVE_TS = False
needs_ts = pytest.mark.skipif(not HAVE_TS, reason="tree_sitter_language_pack (the translator extra) is not installed")

FIXTURE = json.loads((TOOLS / "family_oracle_cases.json").read_text(encoding="utf-8"))
CASES = [tuple(c) for group in ("a", "b", "c") for c in FIXTURE[group]]
LANGUAGES = ("csharp", "kotlin", "swift", "scala", "ruby", "php", "lua", "shell", "cpp")


def _count(lang: str, src: str, name: str, key: str) -> int | None:
    oracle = ts.get_oracle(lang)
    index = oracle.index(textwrap.dedent(src))
    node = next((n for (nm, _ln), n in index.items() if nm == name), None)
    return None if node is None else oracle.count(node)[0].get(key, 0)


def test_the_nine_languages_are_registered_and_shell_is_the_bash_grammar():
    assert set(LANGUAGES) <= set(ts.languages())
    assert ts.get_oracle("shell") is ts.get_oracle("bash")
    assert ts.get_oracle("cobol") is None


def test_every_registered_language_has_the_same_families_the_tool_scores():
    for lang in LANGUAGES:
        columns = {f.column for f in ts.get_oracle(lang).families}
        assert {"struct_branch", "bitwise_ops", "state_print_hits"} <= columns, lang
        assert all(f.rule for f in ts.get_oracle(lang).families), (
            lang
        )  # each carries its contract key, so a result can be placed on the grid


def test_the_cases_cover_every_language_with_enough_depth():
    per = {lang: sum(1 for c in CASES if c[0] == lang) for lang in LANGUAGES}
    assert all(n >= 10 for n in per.values()), per
    assert len(CASES) >= 200


@needs_ts
@pytest.mark.parametrize(
    ("lang", "src", "name", "key", "want"), CASES, ids=[f"{c[0]}-{c[3]}-{i}" for i, c in enumerate(CASES)]
)
def test_oracle_reads_one_construct(lang, src, name, key, want):
    assert _count(lang, src, name, key) == want


@needs_ts
def test_unknown_language_is_still_refused(tmp_path):
    db = tmp_path / "x.db"
    db.write_bytes(b"")
    with pytest.raises(SystemExit, match="no oracle"):
        fo.get_oracle("nosuchlang")


def test_grammar_names_fall_back_through_the_pack_s_renames(monkeypatch):
    """CI's language pack knows C# as `csharp`, this box's as `c_sharp`: the oracle tries each name a grammar has had."""
    seen = []

    class _Pack:
        @staticmethod
        def get_parser(name):
            seen.append(name)
            if name == "c_sharp":
                raise LookupError("Language 'c_sharp' is not in the download manifest")
            return f"parser:{name}"

    import types

    monkeypatch.setitem(sys.modules, "tree_sitter_language_pack", types.SimpleNamespace(get_parser=_Pack.get_parser))
    assert ts.get_parser("c_sharp") == "parser:csharp"
    assert seen == ["c_sharp", "csharp"]
    assert ts.get_parser("kotlin") == "parser:kotlin"  # a name with no aliases is tried as given
    with pytest.raises(LookupError):
        monkeypatch.setitem(
            sys.modules,
            "tree_sitter_language_pack",
            types.SimpleNamespace(get_parser=lambda n: (_ for _ in ()).throw(LookupError(n))),
        )
        ts.get_parser("c_sharp")


@needs_ts
@pytest.mark.parametrize("lang", ["c", "cpp"])
def test_c_stream_writers_count_as_debug_prints_only_on_the_console(lang):
    """debug_prints excludes output addressed to a file or writer: fprintf(fp, ...) is not a site, fprintf(stderr, ...) is."""
    src = """
    void f(FILE *fp) { fprintf(fp, "x"); fputs("y", fp); fputc('z', fp); putc('z', fp); vfprintf(fp, "x", 0); }
    void g(FILE *fp) { fprintf(stderr, "x"); fputs("y", stdout); putc('z', stderr); printf("w"); }
    """
    assert _count(lang, src, "f", "print") == 0
    assert _count(lang, src, "g", "print") == 4


@needs_ts
@pytest.mark.parametrize(
    ("src", "want"),
    [
        ("package p\n\n//go:noinline\nfunc f() {}\n", 1),
        ("package p\n\n// a plain comment\nfunc f() {}\n", 0),
        ("package p\n\nfunc f() {}\n", 0),
        ("package p\n\n//go:build linux\n\n//go:nosplit\n//go:noinline\nfunc f() {}\n", 2),
        ('package p\n\nfunc f() {\n\ttype T struct {\n\t\tA int `json:"a"`\n\t\tB int\n\t}\n}\n', 1),
        ("package p\n\nfunc f() {\n\ttype T struct {\n\t\tA int\n\t}\n}\n", 0),
    ],
    ids=["pragma", "plain-comment", "none", "pragmas-not-file-build", "struct-tag", "untagged-field"],
)
def test_go_decorators_are_pragmas_above_and_struct_tags_inside(src, want):
    """#8868: Go's attribute syntax on a declaration is a `//go:` pragma line directly above it or a tagged field; a plain comment is neither."""
    assert _count("go", src, "f", "decorators") == want


@needs_ts
@pytest.mark.parametrize(
    ("src", "want"),
    [
        ("fn f() { let s = assert_ok!(TcpListener::bind(a).await); }", 1),
        ('fn f() { let m = format!("{:?}", OpenOptions::new().mode(1)); }', 1),
        ("fn f() { let s = TcpStream::connect(a); }", 1),
        ('fn f() { let m = format!("{}", helper::go(1)); }', 0),
        ("fn f() { let s = assert_ok!(srv.accept().await); }", 0),
    ],
)
def test_rust_io_reads_type_path_calls_inside_a_macro_argument_9340(src, want):
    """A macro's arguments are a token tree to the grammar; the call inside `assert_ok!(..)` still opens the socket."""
    assert _count("rust", src, "f", "io") == want


_KT_IMPORTS = """
import io.kotest.matchers.should
import io.kotest.matchers.shouldBe
import io.mockk.every
import io.mockk.mockk
import io.mockk.verify
import org.junit.Assert
import org.junit.jupiter.api.Test
import org.mockito.Mockito.`when` as whenever
import org.mockito.BDDMockito.then
"""


@needs_ts
@pytest.mark.parametrize(
    ("body", "want"),
    [
        ("@Test fun f() {}", 1),
        ("@org.junit.Test fun f() {}", 1),
        ("@[Test BeforeEach] fun f() {}", 2),
        ("@Test(timeout = 5) fun `f`() {}", 1),
        ("fun f(@Mock a: A) {}", 1),
        ("fun f(@param:Mock a: A) {}", 1),
        ('fun f() { x should startWith("a"); a?.shouldBe(1) }', 2),
        ("fun f() { kotlin.test.assertEquals(1, a) }", 1),
        ('fun f() { assertEquals(1, a); assertFailsWith<E> { g() }; Assert.fail("x") }', 3),
        ("fun f() { org.junit.jupiter.api.assertThrows<E> { g() } }", 1),
        ("fun f() { assertThat(a).isEqualTo(b).isNotNull() }", 1),
        ("fun f() { val m = mockk<A>(); every { m.x() } returns 1; verify(exactly = 1) { m.x() } }", 3),
        ("fun f() { x shouldBe 1; y.shouldBe(2) }", 2),
        ("fun f() { whenever(a.b()).thenReturn(1); then(a).should().b() }", 2),
        ("fun f() { Assert.assertEquals(any(), Matchers.eq(1)) }", 1),
        # not sites
        ('fun f() { assert(a); check(a) { "x" }; require(a) }', 0),
        ("fun f() { assertLockNotHeld(); a.assertEquals(1); verifyThing() }", 0),
        ('fun f() { fail("x"); given(1); x shouldNotBe 1 }', 0),
        ('fun f() { /* @Test assertEquals( */ val s = "mockk() x shouldBe 1" }', 0),
    ],
)
def test_kotlin_oracle_counts_test_sites(body, want):
    name = "f"
    assert _count("kotlin", _KT_IMPORTS + body, name if "`f`" not in body else "`f`", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("src", "name", "want"),
    [
        ("class A : TestCase() { fun testOne() {} }", "testOne", 1),
        ('class A : TestCase() { fun setUp() { fail("x") } }', "setUp", 1),
        ("class A : TestCase() { fun testOne(a: Int) {} }", "testOne", 0),
        ("class A : TestCase() { fun testimony() {} }", "testimony", 0),
        ("class A { fun testOne() {} }", "testOne", 0),
        ("import a.b.Test\n@Test fun f() {}", "f", 0),
        ("fun assertEquals(a: Int) {}\nfun f() { assertEquals(1) }", "f", 0),
        ("import my.util.assertThat\nfun f() { assertThat(1) }", "f", 0),
        ('import org.junit.Assert.*\nfun f() { fail("x") }', "f", 1),
    ],
)
def test_kotlin_oracle_reads_junit3_methods_and_the_files_own_helpers(src, name, want):
    assert _count("kotlin", src, name, "test") == want


_CS_SITES = [
    # attributes: bare, qualified, suffixed, several in a list, with arguments
    ("[Fact] void M() {}", 1),
    ("[Xunit.Fact] void M() {}", 1),
    ("[global::Xunit.FactAttribute] void M() {}", 1),
    ("[Theory, InlineData(1), InlineData(2)] void M(int a) {}", 1),
    ('[Fact(Skip = "x")] void M() {}', 1),
    ("[TestCase(1)] [TestCase(2)] public void M(int a) {}", 2),
    ("[SetUp] public void M() {}", 1),
    ("[TestMethod] [DataRow(1)] public void M(int a) {}", 1),
    # assertion classes
    ("void M() { Assert.Equal(1, 1); Assert.Equal<int>(1, 1); }", 2),
    ('void M() { StringAssert.Contains("a", "b"); CollectionAssert.IsEmpty(x); }', 2),
    ("void M() { Xunit.Assert.True(true); NUnit.Framework.Assert.That(a, Is.EqualTo(1)); }", 2),
    ("void M() { Run(() => Assert.True(true)); }", 1),
    # mocks and the library words, one site per chain
    ("void M() { var a = new Mock<IFoo>(); var b = new Moq.Mock<IFoo>(); }", 2),
    ("void M() { var a = Mock.Of<IFoo>(); var b = Substitute.For<IFoo>(); }", 2),
    ("void M() { m.Setup(x => x.A(It.IsAny<int>())).Returns(1); m.Verify(x => x.A(1), Times.Once()); }", 2),
    ("void M() { m.SetupGet(x => x.P).Returns(1); }", 1),
    ("void M() { new Mock<IFoo>().Setup(x => x.A()).Returns(1); }", 1),
    ("void M() { x.Should().Be(1); x?.ShouldBe(1); }", 2),
    ("void M() { sub.Received(1).A(); sub?.DidNotReceive().A(); }", 2),
    # not sites
    ("void M() { Debug.Assert(a); Trace.Assert(a); Contract.Assert(a); System.Diagnostics.Debug.Assert(a); }", 0),
    ('void M() { var s = "Assert.True(x)"; // Assert.True(x)\n }', 0),
    ("void M() { It.IsAny<int>(); Is.EqualTo(1); }", 0),
    ("void M() { my.Assert.True(a); Assert(a); }", 0),
    ("void M() { store.Setup(); store.Verify(token); var m = new Mock(); }", 0),
    ("[Obsolete] [Other.Test] void M([Mock] int a) {}", 0),
    ("void M() { fixture.Create<int>(); }", 0),
]


@needs_ts
@pytest.mark.parametrize(("member", "want"), _CS_SITES)
def test_csharp_test_sites(member: str, want: int) -> None:
    usings = "using FluentAssertions;\nusing Moq;\nusing NSubstitute;\nusing Shouldly;\nusing Xunit;\n"
    assert _count("csharp", f"{usings}class C\n{{\n{member}\n}}\n", "M", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("head", "body", "want"),
    [
        ("", "Assert.True(a);", 1),  # a `global using` in another file
        ("", "x.Should().Be(1); m.Setup(x => x.A()); s.Received(1);", 0),  # no `using` binds the words
        ("using A = Xunit.Assert;", "A.True(a);", 1),
        ("using Assert = My.Checks;", "Assert.True(a);", 0),
        ("class Assert { }", "Assert.True(a);", 0),
        ("class Mock<T> { }", "var m = new Mock<int>();", 0),
        ("class FactAttribute { }", "[Fact] void L() {}", 0),
        ("using Shouldly;\nclass H { bool ShouldRetry() => true; }", "h.ShouldRetry();", 0),
    ],
)
def test_csharp_test_sites_follow_the_files_usings_and_declarations(head: str, body: str, want: int) -> None:
    assert _count("csharp", f"{head}\nclass C\n{{\nvoid M()\n{{\n{body}\n}}\n}}\n", "M", "test") == want


_PHP_SITES = [
    # assertions and expectations on the test class itself, one site per call
    ("$this->assertSame(1, 1); self::assertTrue(true); static::assertEquals(1, 1);", 3),
    ("$this->fail('x'); $this->markTestSkipped(); self::markTestIncomplete();", 3),
    ("$this->expectException(E::class); $this->expectOutputString('x');", 2),
    ("\\PHPUnit\\Framework\\Assert::assertTrue(true); Assert::fail();", 2),
    # a matcher or a nested assertion argument is part of its chain
    ("$m->expects($this->once())->method('a')->with($this->anything())->willReturn(1);", 1),
    ("$this->assertThat($a, $this->equalTo(1));", 1),
    # mocks: PHPUnit, Mockery, Prophecy; one site per chain
    ("$a = $this->createMock(A::class); $b = $this->createStub(A::class);", 2),
    ("$this->getMockBuilder(A::class)->disableOriginalConstructor()->getMock();", 1),
    ("$m = Mockery::mock(A::class); $s = \\Mockery::spy(A::class);", 2),
    ("Mockery::mock(A::class)->shouldReceive('a')->once();", 1),
    ("$m->shouldReceive('a'); $m->shouldNotReceive('b'); $s->shouldHaveReceived('c');", 3),
    ("$m->method('a')->willReturnSelf(); $p->a()->shouldBeCalled();", 2),
    # the object under test and facades, closures inside the method
    ("$response->assertStatus(200)->assertJson([]); Queue::assertPushed(J::class);", 2),
    ("run(function () { $this->assertTrue(true); });", 1),
    ("assertSame(1, 1);", 1),  # `use function PHPUnit\Framework\assertSame`
    ("test('x', fn () => 1); it('y', fn () => 1); expect($a)->toBe(1); $b = mock(A::class);", 4),
    # not sites
    ("assert($a); \\assert($b);", 0),
    ("$x->test('a'); $x->it('a'); test($a); mock($a); $mock = 1; $mock->run();", 0),
    ("Webmozart::string($a); Other\\Assert::assertString($a); $this->once(); $this->equalTo(1);", 0),
    ("$s = '$this->assertTrue(1)'; // $this->assertTrue(1)\n", 0),
    ("$this->helper(); $this->assertMine(); parent::setUp(); $this->createView();", 0),
]


@needs_ts
@pytest.mark.parametrize(("body", "want"), _PHP_SITES)
def test_php_test_sites(body: str, want: int) -> None:
    src = (
        "<?php\nuse PHPUnit\\Framework\\Assert;\nuse function PHPUnit\\Framework\\assertSame;\n"
        "class ATest extends TestCase {\n  private function assertMine() {}\n  public function run() {\n"
        f"{body}\n  }}\n}}\n"
    )
    assert _count("php", src, "run", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("member", "want"),
    [
        ("public function testA() {}", 1),
        ("#[Test] public function a() {}", 1),
        ("#[\\PHPUnit\\Framework\\Attributes\\Before] public function a() {}", 1),
        ("/** @test */\npublic function a() {}", 1),
        ("/**\n * @test\n */\n#[Test]\npublic function testA() {}", 1),
        ("protected function setUp(): void {}", 1),
        ("public static function tearDownAfterClass(): void {}", 1),
        ("#[DataProvider('p')] public static function p() {}", 0),
        ("/** Not a @test. */\npublic function a() {}", 0),
        ("public function contest() {}", 0),
    ],
)
def test_php_test_declarations(member: str, want: int) -> None:
    name = member.split("function ")[1].split("(")[0]
    assert _count("php", f"<?php\nclass A extends IntegrationTestCase {{\n{member}\n}}\n", name, "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("head", "body", "want"),
    [
        ("class Job", "$this->fail($e); $this->assertOpen(); $this->expectsJson();", 0),  # production code
        ("class Job", "$m->shouldReceive('a'); $r->assertValid(); $this->createMock(A::class);", 0),
        ("class Job", "Assert::assertTrue(true);", 0),  # no `use`: not PHPUnit's
        ("class Job", "\\PHPUnit\\Framework\\Assert::assertTrue(true);", 1),
        ("class ATest", "$this->assertTrue(true);", 1),
        ("trait ATestTrait", "$this->assertTrue(true);", 1),
        ("class A extends ApiTestBase", "$this->assertTrue(true);", 1),
        ("abstract class RecordTests", "$this->assertTrue(true);", 1),
        ("class SerializationTestCases", "$this->assertTrue(true);", 1),
        ("trait UpdateSpyTrait", "$m->expects($this->once());", 1),
        ("trait MockHttpTrait", "TestCase::fail('x');", 1),
        ("class Contest", "$this->assertTrue(true);", 0),
    ],
)
def test_php_test_sites_need_a_test_class(head: str, body: str, want: int) -> None:
    src = f"<?php\n{head} {{\n  public function testing_not() {{}}\n  public function run() {{ {body} }}\n}}\n"
    assert _count("php", src, "run", "test") == want


_RUBY_SITES = [
    # Minitest and Rails assertions, with and without parentheses
    ("assert x; assert_equal(1, 1); refute y; refute_nil z; flunk", 5),
    ("assert_difference('A.count') do\n assert_response :ok\n end", 2),
    ("_(a).must_equal 1; b.wont_be_nil", 2),
    # RSpec: one site per chain; matchers are part of it
    ("expect(a).to eq(1); expect { b }.to raise_error(E); is_expected.to be_nil", 3),
    ("allow(a).to receive(:b).and_return(1); d = double('x'); e = instance_double(A)", 3),
    # Mocha and Minitest mocks
    ("A.any_instance.stubs(:b).returns(1); c.expects(:d).once", 2),
    ("m = Minitest::Mock.new; m.expect(:a, 1); $stdout.stub(:puts, nil) { run_it }", 3),
    ("mock().expects(:a); stub(b: 1)", 2),
    # DSL calls that open a block
    ("it 'x' do\n end\n describe A do\n end\n setup { 1 }", 3),
    ("RSpec.describe(A)", 1),
    # not sites
    ("test; it = 1; context(a); subject.call; mock_path", 0),
    ("skip 'x'; eq(1); raise_error; a.assert_valid_keys(:b); x.run", 0),
    ("s = 'assert x' # assert y\n", 0),
    ("assert_mine; helper", 0),
]


@needs_ts
@pytest.mark.parametrize(("body", "want"), _RUBY_SITES)
def test_ruby_test_sites(body: str, want: int) -> None:
    src = f"class ATest < ActiveSupport::TestCase\n  def assert_mine; end\n  def run\n{body}\n  end\nend\n"
    assert _count("ruby", src, "run", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("head", "body", "want"),
    [
        ("class Job", "assert x; expect(a); a.stubs(:b); it 'x' do\n end", 0),  # production code
        ("class Job", "m = Minitest::Mock.new", 1),  # the framework named
        ("class A < Minitest::Test", "assert x", 1),
        ("class A < ActionDispatch::IntegrationTest", "assert x", 1),
        ("module ActiveSupport::Testing::Assertions", "assert x", 1),
        ("module TestHelper", "assert x", 1),
        ("RSpec.describe A do", "expect(1)", 1),
        ("class Contest", "assert x", 0),
    ],
)
def test_ruby_test_sites_need_a_test_context(head: str, body: str, want: int) -> None:
    assert _count("ruby", f"{head}\n  def run\n{body}\n  end\nend\n", "run", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("head", "name", "want"),
    [
        ("class ATest < TestCase", "test_a", 1),
        ("class ATest < TestCase", "setup", 1),
        ("class ATest < TestCase", "teardown", 1),
        ("class ATest < TestCase", "testament", 0),
        ("class ATest < TestCase", "helper", 0),
        ("class Job", "test_connection", 0),
        ("class Job", "setup", 0),
    ],
)
def test_ruby_test_declarations(head: str, name: str, want: int) -> None:
    assert _count("ruby", f"{head}\n  def {name}\n  end\nend\n", name, "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("body", "want"),
    [("assert x", 1), ("x.assert_valid_keys(:a)", 0), ("x", 0)],
)
def test_ruby_shared_test_module(body: str, want: int) -> None:
    """A module of shared tests is named for the behaviour, not `*Test`: its asserting `test_*` methods mark it."""
    src = f"module CacheStoreBehavior\n  def test_read\n    {body}\n  end\nend\n"
    assert _count("ruby", src, "test_read", "test") == (2 if want else 0)


_SWIFT_SITES = [
    # XCTest calls, one site per call
    ("XCTAssert(a); XCTAssertEqual(a, b); XCTFail(); let v = try XCTUnwrap(x); XCTest.XCTAssertTrue(a)", 5),
    ('XCTContext.runActivity(named: "n") { _ in }; let e = XCTestExpectation(description: "d")', 2),
    ("let w = XCTWaiter().wait(for: [e], timeout: 1)", 1),
    # XCTest words bound by the import
    ('let e = expectation(description: "d"); wait(for: [e], timeout: 1); self.waitForExpectations(timeout: 1)', 3),
    ("await fulfillment(of: [e]); measure { run() }; addTeardownBlock { run() }", 3),
    # Swift Testing
    ('#expect(a == b); let v = try #require(x); Issue.record("n"); Testing.Issue.record("m")', 4),
    ("await confirmation { done in done() }; withKnownIssue { try f() }", 2),
    ("run { XCTAssertTrue(a) }", 1),
    # not sites
    ('assert(a); precondition(b); assertionFailure(); preconditionFailure("x")', 0),
    ('throw XCTSkip("x"); try XCTSkipIf(a); try XCTSkipUnless(b)', 0),
    ("e.fulfill(); semaphore.wait(); group.wait(timeout: t); wait(); tracker.measure { }; record(a)", 0),
    ('let s = "XCTAssert(a)" // #expect(a)\n', 0),
    ("mine.expect(a); XCTAssertMine(); expectationCount()", 0),
    ("_ = XCTHTTPRequest(url: u); XCTVaporContext.warn(a)", 0),  # a library's own XCT types
]


@needs_ts
@pytest.mark.parametrize(("body", "want"), _SWIFT_SITES)
def test_swift_test_sites(body: str, want: int) -> None:
    src = f"import XCTest\nimport Testing\nfunc XCTAssertMine() {{}}\nfunc run() async throws {{\n{body}\n}}\n"
    assert _count("swift", src, "run", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("body", "want"),
    [
        ("XCTAssertTrue(a); #expect(a)", 2),  # unambiguous without an import
        ('wait(for: [e], timeout: 1); measure { }; Issue.record("n"); confirmation { }', 0),
    ],
)
def test_swift_test_words_need_their_import(body: str, want: int) -> None:
    assert _count("swift", f"func run() {{\n{body}\n}}\n", "run", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("head", "member", "want"),
    [
        ("class A: XCTestCase", "func testA() {}", 1),
        ("final class A: NIOTestCase", "func test_a() async throws {}", 1),
        ("class ATests: Base", "func testA() {}", 1),
        ("extension ATests", "func testA() {}", 1),
        ("class A: XCTestCase", "override func setUp() { super.setUp() }", 1),
        ("class A: XCTestCase", "override func tearDownWithError() throws {}", 1),
        ("struct S", "@Test func a() {}", 1),
        ("struct S", '@Test("x", arguments: [1]) func a(v: Int) {}', 1),
        ("struct S", "@Testing.Test func a() {}", 1),
        ("class A: XCTestCase", "@Test func testA() {}", 1),  # the attribute, not a second site
        ("struct S", "@MainActor func a() {}", 0),
        ("class A: XCTestCase", "func testA(x: Int) {}", 0),
        ("class A: XCTestCase", "func testA() -> Int { 1 }", 0),
        ("class A: XCTestCase", "static func testA() {}", 0),
        ("class A: XCTestCase", "func helper() {}", 0),
        ("class Job", "func testConnection() {}", 0),
        ("class Job", "func setUp() {}", 0),
        ("struct ATests", "func testA() {}", 0),
    ],
)
def test_swift_test_declarations(head: str, member: str, want: int) -> None:
    name = member.split("func ")[1].split("(")[0]
    assert _count("swift", f"import XCTest\n{head} {{\n{member}\n}}\n", name, "test") == want


@needs_ts
def test_swift_extension_of_a_test_class_and_a_declared_test_type() -> None:
    src = "class A: XCTestCase {}\nextension A {\nfunc testA() {}\n}\n"
    assert _count("swift", src, "testA", "test") == 1
    src = "struct Test {}\n@Test func a() {}\n"
    assert _count("swift", src, "a", "test") == 0


_CPP_SITES = [
    ("EXPECT_EQ(a, b); ASSERT_TRUE(c) << d; EXPECT_PRED2(f, a, b); ADD_FAILURE();", 4),
    ("EXPECT_CALL(m, f()).Times(1); ON_CALL(m, f()).WillByDefault(testing::Return(1));", 2),
    ("BOOST_CHECK_EQUAL(a, b); BOOST_TEST(a); CPPUNIT_ASSERT(a); CU_ASSERT_EQUAL(a, b);", 4),
    # `testing::`: once for a statement that holds no other site
    ("testing::InitGoogleTest(&argc, argv); auto v = ::testing::Values(testing::Bool());", 2),
    ("EXPECT_THAT(v, testing::ElementsAre(testing::_));", 1),
    # not sites: safety's guards, glog's CHECK, words bound to an include, an unknown ASSERT_
    ('assert(a); static_assert(true, ""); CHECK(a); REQUIRE(a); EXPECT(a); FAIL(); ASSERT_NOT_REACHED();', 0),
    ('log("EXPECT_EQ(a, b)"); /* TEST(a, b) */ mine.ASSERT_TRUE_ISH(); expect(a);', 0),
]


@needs_ts
@pytest.mark.parametrize(("body", "want"), _CPP_SITES)
def test_cpp_test_sites(body: str, want: int) -> None:
    assert _count("cpp", f"void run() {{\n{body}\n}}\n", "run", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("head", "body", "want"),
    [
        ("#include <catch2/catch_test_macros.hpp>", 'CHECK(a); REQUIRE_FALSE(b); SECTION("x") { }', 3),
        ('#include "doctest.h"', "CHECK_EQ(a, b);", 1),
        ("#include <LibTest/TestCase.h>", "EXPECT(a); EXPECT_APPROXIMATE(a, b);", 2),
        ("#include <gtest/gtest.h>", "FAIL(); SUCCEED();", 2),
        ("#define ASSERT_EQ(a, b) assert(a == b)", "ASSERT_EQ(1, 1);", 0),
        ("#include <gtest/gtest.h>", "EXPECT_MAT_NEAR(a, b, 0); ASSERT_NOT_REACHED();", 1),
    ],
)
def test_cpp_test_words_follow_the_file(head: str, body: str, want: int) -> None:
    assert _count("cpp", f"{head}\nvoid run() {{\n{body}\n}}\n", "run", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("src", "name", "want"),
    [
        ("TEST(S, n) { }", "TEST", 1),
        ("TEST_F(S, n) { EXPECT_TRUE(a); }", "TEST_F", 2),
        ("TEST_P(S, n) { }", "TEST_P", 1),
        ("namespace { TYPED_TEST(S, n) { } }", "TYPED_TEST", 1),
        ("BOOST_AUTO_TEST_CASE(n) { }", "BOOST_AUTO_TEST_CASE", 1),
        ("TEST_CASE(n) { }", "TEST_CASE", 1),
        ("class F : public ::testing::Test { void SetUp() override { } };", "SetUp", 1),
        ("class F : public testing::TestWithParam<int> {}; void F::TearDown() { }", "F::TearDown", 1),
        ("class B : public testing::Test {}; class F : public B { void SetUp() { } };", "SetUp", 1),
        ("class Server { void SetUp() { } };", "SetUp", 0),
        ("void testConnection() { }", "testConnection", 0),
    ],
)
def test_cpp_test_declarations(src: str, name: str, want: int) -> None:
    assert _count("cpp", src + "\n", name, "test") == want


@needs_ts
def test_cpp_test_body_is_found_under_the_name_the_engine_gives_it() -> None:
    index = ts.get_oracle("cpp").index("TEST_F(Suite, adds)\n{\n}\nBOOST_AUTO_TEST_CASE(subtracts) { }\n")
    assert {("adds", 1), ("subtracts", 4)} <= set(index)


@pytest.mark.parametrize(
    "body,want",
    [
        ("QUnit.module('a', { beforeEach: function () {}, afterEach() {} });", 3),
        ("QUnit.module('a', env({ beforeEach() {} }));", 2),
        ("QUnit.module('a', (hooks) => { hooks.beforeEach(() => {}); hooks.after(f); });", 3),
        ("QUnit.module.only('a', function (h) { h.before(f); });", 2),
        ("QUnit.test('t', (assert) => { assert.ok(1); });", 2),
        ("localEnv.beforeEach = function () {}; x.beforeEach(f);", 0),
        ("run('a', { beforeEach() {} });", 0),
        ("QUnit.module('a', (hooks) => { other.beforeEach(f); });", 1),
    ],
)
def test_javascript_qunit_test_sites(body: str, want: int) -> None:
    parser = ts.get_parser("javascript")
    stack, sites = [parser.parse(body.encode()).root_node], []
    while stack:
        node = stack.pop()
        sites.append(ts._js_test_site(node))
        stack.extend(node.children)
    assert len([s for s in sites if s]) == want, sites


_DART_HEAD = "import 'package:flutter_test/flutter_test.dart';\n"


@needs_ts
@pytest.mark.parametrize(
    ("body", "want"),
    [
        ("group('g', () { setUp(() {}); test('t', () { expect(a, 1); fail('no'); }); });", 5),
        ("testWidgets('x', (WidgetTester t) async { await t.pumpWidget(w); await tester.tap(find.byType(W)); });", 3),
        ("expect(find.text('a'), findsOneWidget); find.byKey(k);", 2),
        ("when(m.f()).thenReturn(1); verify(m.f()).called(1); verifyNever(m.g()); tearDownAll(() => expect(a, b));", 5),
        # not sites: a member of another object, a switch guard, safety's assert, mentions
        ("obj.test(1); this.setUp(); obj.expect(a); rect.widget(); assert(a);", 0),
        ("switch (a) { case int x when x > 0: break; } log('expect(1)'); // group('g')", 0),
    ],
)
def test_dart_test_sites(body: str, want: int) -> None:
    assert _count("dart", f"{_DART_HEAD}void main() {{\n{body}\n}}\n", "main", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("head", "body", "want"),
    [
        ("", "test(x); expect(a, b); group('g', f);", 0),  # no framework import
        (
            "import 'package:test/test.dart';\nbool test(int x) => true;\n",
            "test(1); expect(a, 1);",
            1,
        ),  # its own `test`
        ("import 'package:mockito/mockito.dart';\n", "verify(m.f());", 1),
    ],
)
def test_dart_test_words_follow_the_file(head: str, body: str, want: int) -> None:
    assert _count("dart", f"{head}void run() {{\n{body}\n}}\n", "run", "test") == want


@needs_ts
def test_dart_body_is_found_at_its_signature_and_annotation_lines() -> None:
    index = ts.get_oracle("dart").index("class A {\n  @override\n  void setUp() {}\n  int get x => 1;\n}\n")
    assert {("setUp", 2), ("setUp", 3), ("x", 4)} <= set(index)


@needs_ts
@pytest.mark.parametrize(
    ("src", "name", "want"),
    [
        # shunit2: the declaration, the asserts, `fail`, the source command; gated words need the source command
        ('testAdd() {\n assertEquals 1 1\n [ -n "$x" ] || fail "no"\n}\n. ./shunit2\n', "testAdd", 3),
        ("setUp() {\n :\n}\n. ${TH_SHUNIT}\n", "setUp", 1),
        ('run_all() {\n . "${SHUNIT2_DIR}/shunit2"\n}\n', "run_all", 1),
        ('check() {\n assertNotNull "$a"; assertContains a b; failNotEquals a b\n}\n', "check", 3),
        ("testAdd() {\n fail no\n}\n. ./lib.sh\n", "testAdd", 0),
        ("assertTrue() { :; }\ncheck() {\n assertTrue 1\n}\n", "check", 0),  # its own helper
        # bats
        ("#!/usr/bin/env bats\nsetup() {\n load helper\n run foo\n assert_success\n}\n", "setup", 4),
        ("load test_helper\ncheck() {\n run foo; refute_output x; bats_require_minimum_version 1.5.0\n}\n", "check", 3),
        ("setup() {\n run foo\n load x\n docker run img\n}\n", "setup", 0),  # not a bats file
        ("check() {\n echo 'assertEquals'; # fail\n}\n. ./shunit2\n", "check", 0),
    ],
)
def test_shell_test_sites(src: str, name: str, want: int) -> None:
    assert _count("shell", src, name, "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("head", "body", "want"),
    [
        ("", "ck_assert_int_eq(a, b); tcase_add_test(tc, t); srunner_run_all(sr, CK_NORMAL);", 3),  # Check
        ("", "TEST_ASSERT_TRUE(a); TEST_FAIL(); UNITY_BEGIN(); RUN_TEST(t);", 4),  # Unity
        ("", 'assert_int_equal(mock(), 1); will_return(f, 2); expect_string(f, s, "x"); skip(); fail();', 5),  # cmocka
        ("", 'CU_ASSERT_EQUAL(a, b); CU_add_test(s, "n", t); cr_expect(a);', 3),  # CUnit, Criterion
        ("", 'assert(a); static_assert(1, ""); fail("message"); mock(a); send_event(tcase_send(a));', 0),
        ("", "EXPECT_TRUE(a);", 0),  # a test macro's name means a test only in a file that includes a framework
        ("#include <cmocka.h>\n", "EXPECT_TRUE(a); ASSERT_OK(a);", 2),
        ("#define TEST_FAIL_NOW(x) abort()\n", "TEST_FAIL_NOW(a);", 0),  # the file's own name
        ("static void expect_string(const char *s) {}\n", "expect_string(s);", 0),
    ],
)
def test_c_test_sites(head: str, body: str, want: int) -> None:
    assert _count("c", f"{head}void run(struct s *a)\n{{\n    {body}\n}}\n", "run", "test") == want


@needs_ts
@pytest.mark.parametrize(
    ("src", "name", "want"),
    [
        ("static void kit(void **state)\n{\n    (void)state;\n}\n", "kit", 1),
        ("void setUp(void)\n{\n}\n", "setUp", 1),
        ("void test_mode(void)\n{\n}\n", "test_mode", 0),  # a name alone is not framework evidence
        ("Test(suite, kit)\n{\n}\n", "kit", 1),
        ("START_TEST(kit)\n{\n}\nEND_TEST\n", "kit", 1),
        ("START_TEST(a)\n{\n}\nEND_TEST\n\nSTART_TEST(kit)\n{\n}\nEND_TEST\n", "kit", 1),
    ],
)
def test_c_test_declarations(src: str, name: str, want: int) -> None:
    assert _count("c", src, name, "test") == want


@needs_ts
def test_c_block_macros_do_not_hide_the_next_call() -> None:
    src = "void kit(void)\n{\n    EXPECT_ABORT_BEGIN\n    TEST_ASSERT_TRUE(0);\n    VERIFY_FAILS_END\n}\n"
    assert _count("c", src, "kit", "test") == 1


# #11123: the `generics` oracle counts type-parameter and type-argument lists, never `<` as an operator or a cast's `<..>`.
_GENERIC_COUNTS = [
    ("cpp", "template <typename T> void f(std::vector<T> v) { auto p = make_unique<Foo>(); }", "f", 3),
    ("cpp", "void f(int a, int b) { bool c = a < b; auto d = static_cast<long>(a); }", "f", 0),
    ("csharp", "class C { T F<T>(List<byte> a) { return default; } }", "F", 2),
    ("csharp", "class C { bool F(int a, int b) { return a < b && b > 0; } }", "F", 0),
    ("java", "class C { <T> List<T> f(T a) { return new ArrayList<>(); } }", "f", 2),
    ("typescript", "function f(a: Promise<string>) { return a; }", "f", 1),
    ("typescript", "function f(a: unknown, b: number) { const c = <string>a; return b < 1; }", "f", 0),
    ("rust", "fn f(a: Option<usize>) -> Vec<u8> { a.iter().collect::<Vec<_>>() }", "f", 4),
    ("kotlin", "fun f(a: List<String>): Int { return a.size }", "f", 1),
    ("go", "func f[T any](a T) {}", "f", 1),
    ("go", "func f(m map[string]int) int { return m[`a`] }", "f", 0),
    ("go", "func f() { a := sets.New[string](); _ = m.byName[key]; _ = a }", "f", 1),
]


@needs_ts
@pytest.mark.parametrize(("lang", "src", "name", "want"), _GENERIC_COUNTS)
def test_oracle_counts_generic_lists(lang, src, name, want):
    assert _count(lang, src, name, "generics") == want


# #11123: the engine rules read the lists the oracle counts: instantiations, and built-in or lower-case type arguments.
_GENERIC_RULE_HITS = [
    ("cpp", "Ref<Texture2D> t;"),
    ("cpp", "auto p = std::make_unique<Foo>();"),
    ("cpp", "isa<mlir::ConstantOp, const char *>(op);"),
    ("cpp", "std::function<void(int)> f;"),
    ("csharp", "ImmutableArray<byte> a;"),
    ("csharp", "IEnumerable<long?> a;"),
    ("csharp", "Func<(int, string)> a;"),
    ("typescript", "Promise<string>"),
    ("typescript", "new Map<string, boolean>()"),
    ("typescript", "Event<any>"),
    ("typescript", "Array<string | undefined>"),
    ("typescript", "Thenable<vscode.Task[]>"),
    ("rust", "-> io::Result<()> {"),
    ("rust", "x: Option<usize>,"),
    ("rust", "Vec<&str>"),
    ("rust", "collect::<_>()"),
    ("rust", "Box<dyn Fn()>"),
]
_GENERIC_RULE_MISSES = [
    ("cpp", "#include<vector>"),
    ("cpp", "x = static_cast<int>(y);"),
    ("cpp", "if (a < b && c > d) {}"),
    ("cpp", "for (i = 0; i<n; ++i) x >>= 1;"),
    ("cpp", "if (i<count || j>0) {}"),
    ("csharp", "if (a<int.MaxValue) {}"),
    ("csharp", "if (a < bytes && b > 0) {}"),
    ("typescript", "const c = <string>a;"),
    ("typescript", "if (a<nullable && b > 0) {}"),
    ("typescript", "if (a<b.length) {}"),
    ("rust", "if a < u8::MAX && b > 0 {}"),
    ("rust", "let c = a<<(2);"),
]


@pytest.mark.parametrize(("lang", "src"), _GENERIC_RULE_HITS)
def test_generics_rule_reads_the_list(lang, src):
    assert LANGUAGE_DEFINITIONS[lang]["rules"]["generics"].search(src)


@pytest.mark.parametrize(("lang", "src"), _GENERIC_RULE_MISSES)
def test_generics_rule_leaves_operators_and_casts(lang, src):
    assert not LANGUAGE_DEFINITIONS[lang]["rules"]["generics"].search(src)


@pytest.mark.parametrize(
    ("lang", "payload"),
    [
        ("cpp", "a<" * 20000),
        ("cpp", "a<b " * 20000),
        ("cpp", "a<" + "const " * 20000),
        ("cpp", "a<" + "b," * 40000),
        ("cpp", "a" * 100000),
        ("csharp", "a<(" * 20000),
        ("typescript", "a<string " * 20000),
        ("typescript", "a<" + "b" * 100000),
        ("rust", "a<(" * 20000),
        ("rust", "a<" + "b" * 100000),
    ],
)
def test_generics_rule_is_redos_immune(lang, payload):
    assert_redos_immune(LANGUAGE_DEFINITIONS[lang]["rules"]["generics"], payload, timeout_sec=3.0)


# #11123: the `safety` oracle counts guarded regions, assertions, fallback forms and installed handlers (never a plain null or
# type test, a raise, a string or a comment).
_SAFETY_COUNTS = [
    ("cpp", "void f() noexcept { try { assert(x); o.value_or(2); } catch (const E& e) {} }", "f", 5),
    ("cpp", 'void f(F* p) { if (p == nullptr) { return; } /* try */ log("assert(x)"); }', "f", 0),
    (
        "csharp",
        "class C { void F(S c) { var a = x ?? y; c?.D(); var e = c as G; Debug.Assert(a); tok.ThrowIfCancellationRequested(); } }",
        "F",
        5,
    ),
    (
        "csharp",
        "class C { void F(object x) { if (x == null) throw new ArgumentNullException(); Assert.Equal(1, x); } }",
        "F",
        0,
    ),
    (
        "java",
        "class C { void f(Object s) { try { assert s != null; Objects.requireNonNull(s); o.orElse(1); } catch (E e) {} } }",
        "f",
        5,
    ),
    ("java", "class C { void f(Object x) { try (R r = open()) {} finally {} if (x == null) throw new E(); } }", "f", 0),
    ("typescript", "function f(x: unknown) { a?.b; c ?? d; assert(x); Array.isArray(x); p.catch(h); }", "f", 5),
    (
        "typescript",
        "function f(x: unknown) { if (x === null || typeof x === 'string') { Object.freeze(x); assert.ok(x); } }",
        "f",
        0,
    ),
    ("kotlin", "fun f(a: Any?) { try { a?.toString() ?: require(true) } catch (e: E) {} finally {} }", "f", 6),
    # owner ruling 2026-12-28 (#12170, overturning #11123): Kotlin `assert(` and Rust's assert macros are safety's
    ("kotlin", 'fun f(a: Any?) { if (a == null) error("x"); assert(a != null) }', "f", 1),
    (
        "rust",
        "fn f() { if let Some(a) = b {} let Some(x) = y else { return }; z.unwrap_or(0); assert!(a.map_or(0, g) > 0); }",
        "f",
        5,
    ),
    ("rust", "fn f() -> R { assert_eq!(a, b); let v = g()?; match q { Some(x) => x, _ => 2 } }", "f", 1),
    ("go", "func f() { if err != nil {}; errors.Is(err, E); recover(); v, ok := x.(T) }", "f", 4),
    ("go", "func f() { if p == nil {}; a, b := g(); errors.New(`x`) }", "f", 0),
]


@needs_ts
@pytest.mark.parametrize(("lang", "src", "name", "want"), _SAFETY_COUNTS)
def test_oracle_counts_safety_sites(lang, src, name, want):
    assert _count(lang, src, name, "safety") == want


_SAFETY_RULE_HITS = [
    ("csharp", "Debug.Assert(x > 0);"),
    ("csharp", "Contract.Requires(x != null);"),
    ("csharp", "token.ThrowIfCancellationRequested();"),
    ("kotlin", "val n = a?.length"),
    ("kotlin", "try {"),
    ("kotlin", "} catch (e: IOException) {"),
    ("kotlin", "} finally {"),
    ("rust", "let Some(x) = y else { return };"),
    ("rust", "let Point { x, .. } = p.get()\n    else {\n        return;\n    };"),
    ("rust", "std::panic::catch_unwind(f)"),
    ("rust", "panic::set_hook(h);"),
    # owner ruling 2026-12-28 (#12170, overturning #11123): the built-in runtime assertion is safety's in every language
    ("rust", "assert!(a);"),
    ("rust", "debug_assert_eq!(a, b);"),
    ("kotlin", "assert(a != null)"),
]
_SAFETY_RULE_MISSES = [
    ("csharp", "Assert.Equal(1, x);"),
    ("kotlin", "val entry = retry(catchAll)"),
    ("kotlin", "a.try_ = b"),
    ("kotlin", "override fun onFailure(call: Call<T>, t: Throwable) {"),
    ("rust", "let v = if a { b } else { c };"),
    ("rust", "let v = a; if b { c } else { d }"),
    ("rust", "// let else"),
    ("kotlin", "assertEquals(1, x)"),
]


@pytest.mark.parametrize(("lang", "src"), _SAFETY_RULE_HITS)
def test_safety_rule_reads_the_guard(lang, src):
    assert LANGUAGE_DEFINITIONS[lang]["rules"]["safety"].search(src)


@pytest.mark.parametrize(("lang", "src"), _SAFETY_RULE_MISSES)
def test_safety_rule_leaves_non_guards(lang, src):
    assert not LANGUAGE_DEFINITIONS[lang]["rules"]["safety"].search(src)


# #10796: a null comparison is the guard, not the bypass; an assigned, passed or returned null still counts.
@pytest.mark.parametrize(
    ("src", "want"),
    [
        ("if (x == null) {}", 0),
        ("if (x != null) {}", 0),
        ("if (null == x) {}", 0),
        ("if (x==null || null!=y) {}", 0),
        ("return x == null;", 0),
        ("x = null;", 1),
        ("return null;", 1),
        ("f(a, null);", 1),
    ],
)
def test_java_bypasses_skip_null_comparisons(src, want):
    assert len(LANGUAGE_DEFINITIONS["java"]["rules"]["safety_bypasses"].findall(src)) == want


@pytest.mark.parametrize(
    ("lang", "key", "payload"),
    [
        ("rust", "safety", "let " * 20000),
        ("rust", "safety", "let a=" * 20000),
        ("rust", "safety", "let a = " + "b " * 60000),
        ("kotlin", "safety", "try" + " \n" * 40000),
        ("kotlin", "safety", "catch " * 20000),
        ("csharp", "safety", "ThrowIf" * 20000),
        ("java", "safety_bypasses", "== null" * 20000),
        ("java", "safety_bypasses", "null " * 20000),
    ],
)
def test_safety_rules_are_redos_immune(lang, key, payload):
    assert_redos_immune(LANGUAGE_DEFINITIONS[lang]["rules"][key], payload, timeout_sec=3.0)


# #11123: a C# conversion call is a cast (owner Q1), and so are the tuple, function-pointer and pointer cast expressions.
_CSHARP_CASTS = [
    ("var a = Convert.ToInt32(s); var b = System.Convert.FromBase64String(s);", 2),
    ("var a = int.Parse(s); var ok = Enum.TryParse<Color>(s, out var c);", 2),
    ("var a = BitConverter.GetBytes(1); var t = TimeSpan.FromSeconds(5);", 2),
    ("var a = xs.Cast<string>().ToList(); var c = char.ConvertFromUtf32(65);", 2),
    ("var a = (int)Convert.ToDouble(s);", 2),
    ("var a = ((int, int))o; var f = (delegate*<int, void>)p;", 2),
    ("var a = (void*)p; var b = (int*)&v; var c = (int)*p;", 3),
    ("var a = x.ToString(); var b = doc.Parse(s); var c = my.Convert.ToInt32(s);", 0),
    ('var a = "int.Parse(s)"; var b = xs.Select(int.Parse); var c = xs.OfType<string>();', 0),
]


@needs_ts
@pytest.mark.parametrize(("body", "want"), _CSHARP_CASTS)
def test_oracle_counts_csharp_casts(body, want):
    assert _count("csharp", f"class C\n{{\nunsafe void M()\n{{\n{body}\n}}\n}}\n", "M", "cast") == want


# #11125: the lock sites of `immutability_locks`; a lock on a class or a function, and a mutable binding, are not.
_FREEZE = [
    ("c", "void M(const char *p) { constexpr int x = 1; int y; alignas(16) char b[4]; int *restrict r; }", 2),
    ("cpp", "struct S { void M() const final { const int a = 1; auto f = [] () constexpr { return 1; }; } };", 2),
    ("go", "func M() {\n  const a = 1\n  const (\n    b = 2\n    c = 3\n  )\n  var d = a\n}", 2),
    (
        "java",
        (
            "class C { final void M(final int a) { final int b = a; final class L {} var u = Collections.unmodifiableList(x);"
            " var i = ImmutableList.of(1); var l = List.of(1); } }"
        ),
        4,
    ),
    (
        "rust",
        "fn M() { const A: u8 = 1; static B: u8 = 2; static mut C: u8 = 3; let d = 4; const fn e() {} let p: *const u8; }",
        2,
    ),
    (
        "typescript",
        "function M(a: readonly string[]) { const b = [1] as const; const c = Object.freeze({}); type T = { -readonly [K in X]: 1 }; }",
        3,
    ),
    (
        "csharp",
        'class C { void M() { const int a = 1; int b = 2; ImmutableList<int> c = ImmutableList.Create(1); var s = "readonly"; } }',
        3,
    ),
    (
        "ruby",
        "def M\n  a = [1].freeze\n  b&.freeze\n  freeze\n  c = x.immutable\n  frozen?\nend\n",
        3,
    ),
    (
        "shell",
        (
            "M() {\n  readonly a=1; local -r b=2; declare -i -r c=3; typeset -r d; readonly -a e=(); local -ir f=4\n"
            "  local g; local -a h; local -n i=j; readonly -f k; readonly -p; declare -pr l; echo 'readonly m=1'\n}\n"
        ),
        6,
    ),
    (
        "kotlin",
        "fun M() { const val a = 1; val b = listOf(1); val c = Collections.unmodifiableList(b); final class X }",
        2,
    ),
    (
        "scala",
        (
            "def M() = {\n  final val a = 1\n  val b = immutable.Map(1 -> 2)\n"
            "  val c = scala.collection.immutable.List(1)\n  val d = 4\n  final case class X()\n}\n"
        ),
        3,
    ),
    (
        "ada",
        """
        procedure M is
           X : constant Integer := 1;
           Y : constant := 2;
           Z : Integer := 3;
        begin
           null;
        end M;
        """,
        2,
    ),
    (
        "fortran",
        """
        subroutine M(a, b, c)
          integer, intent(in) :: a
          integer, intent(inout) :: b
          integer, intent ( IN ) :: c
          integer, parameter :: parameter_x = 1
          integer, protected :: q
        end subroutine
        """,
        4,
    ),
    (
        "solidity",
        """
        contract C {
          function M() public view {
            uint constant_x = 1;
          }
        }
        """,
        0,
    ),
    (
        "objective-c",
        """
        @implementation A
        - (void)M {
          const int x = 1;
          int readonly = 2;
          char * const p = 0;
        }
        @end
        """,
        2,
    ),
    (
        "powershell",
        """
        function M {
          nv x 1 -Option 'Constant'
          Set-Variable y 2 -Opt ReadOnly
          New-Variable z -Option:Constant
          New-Variable -Option AllScope,ReadOnly -Name q
          New-Variable r 1 -Option AllScope
          Get-Item -Option ReadOnly
        }
        """,
        4,
    ),
    (
        "perl",
        """
        sub M {
          use constant A => 1;
          use Readonly;
          Readonly my $x => 1;
          Readonly::Scalar my $y => 2;
          const my $z => 3;
          $self->{Readonly} = 1;
        }
        """,
        4,
    ),
    (
        "nim",
        """
        proc M() =
          const
            a = 1
            b = 2
          let c = 3
          var d = 4
        """,
        1,
    ),
]

_FREEZE += [
    (
        "julia",
        """
        function Base.M(x::T)::Nothing where {T}
          const a = 1
          global const b = 2
          const global c = 3
          @const d
          struct_like = NamedTuple
          e = :const
        end
        """,
        3,
    ),
    (
        "julia",
        """
        M(x::T) where {T} = begin
          const a = 1
        end
        """,
        1,
    ),
    (
        "lua",
        """
        function M()
          local kNil <const> = nil
          local f <close> = open()
          local const = 1
        end
        """,
        1,
    ),
    (
        "apex",
        """
        public class A {
          static final Integer OUTSIDE = 1;
          public final void M(final Integer a) {
            FINAL Integer b = 1;
            for (final Integer x : y) {}
            Integer finalValue = 2;
          }
        }
        """,
        3,
    ),
    (
        "r",
        (
            'M <- function(e) {\n  lockBinding("a", e)\n  base::lockEnvironment(e)\n  rlang::env_lock(e)\n'
            '  env_binding_lock(e, "a")\n  makeActiveBinding("x", function() 1, e)\n  unlockBinding("a", e)\n'
            '  e$lockBinding("a")\n}\n'
        ),
        4,
    ),
    (
        "tcl",
        (
            "proc M {} {\n  trace add variable a write cb\n  trace add variable b {write unset} cb\n"
            '  ::trace add variable c(k) [list write] cb\n  trace add variable d "unset write" cb\n'
            "  trace variable e w cb\n  const f 1\n  trace add variable g read write_cb\n"
            "  trace add variable h {read unset} cb\n  trace remove variable a write cb\n  set const 1\n}\n"
        ),
        6,
    ),
]


@needs_ts
@pytest.mark.parametrize(("lang", "src", "want"), _FREEZE, ids=[f"{c[0]}{i}" for i, c in enumerate(_FREEZE)])
def test_oracle_counts_immutability_locks(lang, src, want):
    assert _count(lang, src, "M", "freeze") == want


def test_nim_oracle_leaves_a_cut_off_routine_unmatched():
    # The grammar ends some routines at the doc comment; an unread body is not a count of zero.
    lines = ["func M(x: int): int =", "  ## Doc.", "  const mask = 8", "", "func N() = discard"]
    header = SimpleNamespace(start_point=(0, 0), end_point=(0, 21))
    whole = SimpleNamespace(start_point=(0, 0), end_point=(2, 16))
    assert fosc._body_cut_off(header, lines)
    assert not fosc._body_cut_off(whole, lines)


# #11125: the raw-address sites of `pointers`; a safe reference, a size type and a return-type arrow are not.
_POINTERS = [
    (
        "c",
        "void M(int *p) { uintptr_t u; size_t n; int x = *p; int *y = &x; p->a = 1; (char *)q; int z = x * 2 & x; }",
        7,
    ),
    (
        "cpp",
        "auto M(T* p) -> int { int& r = x; auto l = [](int a) -> int { return a; }; auto z = &x; p->y(); ptrdiff_t d; }",
        3,
    ),
    (
        "rust",
        (
            "fn M(p: *const u8, q: *mut u8) -> u8 { let a = &raw const x; let b = &x; let n: NonNull<u8>; "
            "std::ptr::null(); let c = *r; let f = || -> u8 { 0 }; assert!(p as *const u8 == q); }"
        ),
        6,
    ),
    (
        "go",
        "func M(p *int, q pkg.T) { x := &y; z := *p; var u uintptr; var v unsafe.Pointer; a := []*foo{}; _ = x * z & z }",
        6,
    ),
    (
        "csharp",
        (
            "class C { unsafe void M(int* p) { int x = *p; int* y = &x; p->a = 1; fixed (char* c = s) {} "
            'var s2 = stackalloc int[3]; IntPtr h; nint n; var t = "->"; var v = x => x * 2 & x; } }'
        ),
        10,
    ),
]


@needs_ts
@pytest.mark.parametrize(("lang", "src", "want"), _POINTERS, ids=[c[0] for c in _POINTERS])
def test_oracle_counts_pointers(lang, src, want):
    assert _count(lang, src, "M", "pointer") == want


# #11125: `state_mutation` is a write into state that exists; a declarator, default or field initializer is not one.
_MUTATIONS = [
    (
        "javascript",
        "function M({ d = 1 }, e = 2) { let a = 1; const b = []; a = 2; a += 1; a++; delete o.k; b.push(a); o.x = 1; f(a); }",
        6,
    ),
    (
        "typescript",
        "function M(p: number = 0) { let n: number = 0; class C { f = 1 } n = p; --n; this.m.set(n, 1); }",
        3,
    ),
    (
        "java",
        (
            'class C { @A(name = "x") void M(int p) { int i = 0; i = p; i += 1; i++; this.f = i; list.add(i); '
            'o.setName(s); s.replace("a", "b"); add(i); } }'
        ),
        6,
    ),
    (
        "go",
        (
            "package p\nfunc M(p *T) { var a = 1; b := 2; _ = b; a = b; a += 1; a++; p.x().y = 1; *(*int)(q) = 1; ch <- a; "
            "<-ch; delete(m, a); atomic.AddInt32(&n, 1); atomic.LoadInt32(&n) }"
        ),
        8,
    ),
    (
        "rust",
        (
            "fn M(s: &mut S) { let mut a = 1; const B: u8 = 1; a = 2; a += 1; s.0.x = a; *s.v.get_mut(0) = a; "
            "v.push(a); v.push::<u8>(a); c.borrow_mut(); std::mem::swap(a, b); v.len(); "
            "match a { 1 => a = 2, _ => {} } }"
        ),
        9,
    ),
    # #11125: every write shape next to every declaration shape
    (
        "php",
        (
            "<?php function M($d = 1, ?string $e = null) { static $s = 0; global $g; $a = 1; $a += 1; $a ??= 2; "
            "$r = &$a; $a++; --$a; $this->x = 1; self::$y = 1; $a[$b['k']] = 1; [$p, $q] = $a; list($p) = $a; "
            "unset($a, $b); sort($a); \\array_push($a, 1); $this->sort($a); count($a); $a == $b; }"
        ),
        13,
    ),
    (
        "ruby",
        (
            "def M(d = 1)\n  CONST_A = d\n  x = 1\n  x ||= 2\n  x += 1\n  @h[d] = 1\n  self[:k] ||= 1\n  A::B.c = 1\n"
            "  a, b = d\n  a.push(1)\n  a << 1\n  a.map!(&:to_s)\n  a.map(&:to_s)\n  a.save!\n  x == 1\nend\n"
        ),
        10,
    ),
    (
        "bash",
        (
            "M() {\n  x=1; y+=2\n  a[0]=1\n  (( i++, j = 1 ))\n  : $((k += 2))\n  let n=1\n  : ${d:=v}\n"
            '  printf -v out %s a\n  local l=1\n  declare -a arr=()\n  export E=1\n  FOO=bar cmd\n  [ "$x" = 1 ]\n'
            "  (( x == 1 ))\n  cmd --opt=v\n}\n"
        ),
        9,
    ),
]


@needs_ts
@pytest.mark.parametrize(("lang", "src", "want"), _MUTATIONS, ids=[c[0] for c in _MUTATIONS])
def test_oracle_counts_state_mutation(lang, src, want):
    assert _count(lang, src, "M", "mutation") == want


@pytest.mark.parametrize(
    ("src", "want"),
    [
        ("def f(p):\n    x = 1\n    y: int = 2\n    a, b = p\n    c = d = 0\n", 0),
        ("def f(p):\n    p = 1\n    x = 1\n    x = x + 1\n    x += 1\n", 3),
        ("def f(o):\n    o.a = 1\n    o['k'] = 1\n    o.items.append(1)\n    setattr(o, 'a', 1)\n", 4),
        ("def f():\n    global g\n    g = 1\n", 1),
        ("def f():\n    for i in r:\n        pass\n    with o() as h:\n        pass\n    i = 0\n    h = 0\n", 2),
        ("def f():\n    x = 0\n    def g():\n        x = 1\n    class C:\n        x = 2\n", 0),
        ("def f(o):\n    a, o.b = 1, 2\n    os.remove(o)\n    if (n := o):\n        n = 1\n", 2),
    ],
)
def test_python_oracle_counts_state_mutation(src, want):
    assert fo.python_oracle(fo.ast.parse(src).body[0]).n["mutation"] == want


# #11125: the rule forms behind the C, C++ and C# state_mutation parser cells.
# #11125: the write forms the C / C++ / C# parser cells showed the rules missing, and their neighbours.
PARSER_CELL_WRITES = {
    "c-cast": ("c", "*(int *)p = v;", 1),
    "c-paren-member": ("c", "((T *)t)->f |= v;", 1),
    "c-paren-index": ("c", "(p)[0] = v;", 1),
    "c-pointer-sum": ("c", "*(f->data + f->size - 1) = 0x0F;", 1),
    "c-call-result": ("c", "MP_STATE_THREAD(x) -= v;", 1),
    "c-call-member": ("c", "f()->x = v;", 1),
    "c-after-paren": ("c", "if (a) x = 1;", 1),
    "c-after-else": ("c", "else x = 2;", 1),
    "c-after-case": ("c", "case 1: x = 2;", 1),
    "c-after-label": ("c", "retry: x = 1;", 1),
    "c-after-do": ("c", "do x = 1; while (0);", 1),
    "c-variable-named-override": ("c", "override = 1;", 1),
    "c-function-pointer-declaration": ("c", "void (*handler)(int) = NULL;", 0),
    "c-array-declaration": ("c", "int a[3] = {0};", 0),
    "c-designated-initializer": ("c", "struct s v = { .a = 1 };", 0),
    "c-declaring-macro": ("c", "DEFINE_THING(name) = { 0 };", 0),
    "cpp-qualified": ("cpp", "Logger::logger = init;", 1),
    "cpp-global-scope": ("cpp", "::g = 2;", 1),
    "cpp-qualified-definition": ("cpp", "int Foo::bar = 1;", 0),
    "cpp-arrow-mutator": ("cpp", "p->push_back(1);", 1),
    "cpp-stack-mutators": ("cpp", "s.push(1); s.pop();", 2),
    "cpp-pure-virtual": ("cpp", "virtual void f() const = 0;", 0),
    "cpp-defaulted-member": ("cpp", "Foo(Foo &&) noexcept = default;", 0),
    "cpp-deleted-constructor": ("cpp", "Foo() = delete;", 0),
    "csharp-expression-body": ("csharp", "set => _value = value;", 1),
    "csharp-return-coalesce": ("csharp", "return _cache ??= Build();", 1),
    "csharp-lambda-body": ("csharp", "Run(x => result = x);", 1),
    "csharp-after-paren": ("csharp", "if (a) x = 1;", 1),
    "csharp-after-case": ("csharp", "case 1: x = 2;", 1),
    "csharp-cast-target": ("csharp", "((Foo)o).A = 1;", 1),
    "csharp-call-result": ("csharp", "Foo().Bar = 1;", 1),
    "csharp-deconstruction": ("csharp", "(x, y) = (1, 2);", 1),
    "csharp-deconstruction-declaration": ("csharp", "(int x, int y) = Pair();", 0),
    "csharp-null-forgiving": ("csharp", "a!.b = 1;", 1),
    "csharp-sort": ("csharp", "span.Sort();", 1),
    "csharp-generic-mutator": ("csharp", "d.Add<int>(2);", 1),
    "csharp-object-initializer": ("csharp", "var o = new Foo { A = 1, B = 2 };", 0),
    "csharp-with-expression": ("csharp", "var p = q with { A = 1 };", 0),
    "csharp-block-statement": ("csharp", "{ x = 1; }", 1),
    "csharp-discard": ("csharp", "TryGet(out _);", 0),
    "sh-plain": ("shell", "x=1", 1),
    "sh-after-and": ("shell", "true && x=1", 1),
    "sh-after-or": ("shell", "false || x=1", 1),
    "sh-after-semicolon": ("shell", "a; x=1", 1),
    "sh-after-brace": ("shell", "{ x=1; }", 1),
    "sh-after-paren": ("shell", "(x=1)", 1),
    "sh-after-then": ("shell", "if [ 1 ]; then y=1; fi", 1),
    "sh-after-do": ("shell", "for a in b; do y=1; done", 1),
    "sh-condition": ("shell", "if ! x=$(f); then :; fi", 1),
    "sh-case-arms": ("shell", "case $1 in a) v=1 ;; *) v=2 ;; esac", 2),
    "sh-two-on-a-line": ("shell", "x=1 y=2", 1),
    "sh-arithmetic": ("shell", "(( (n = f) > 0 ))", 1),
    "sh-arithmetic-expansion": ("shell", "echo $((x += 2))", 1),
    "sh-c-style-for": ("shell", "for ((i=0;i<3;i++)); do :; done", 1),
    "sh-let-increment": ("shell", "let i++", 1),
    "sh-default-assignment": ("shell", ': "${x:=d}"', 1),
    "sh-printf-v": ("shell", "printf -v out %s a", 1),
    "sh-local": ("shell", "local a=1 b=2", 0),
    "sh-export": ("shell", "export X=1", 0),
    "sh-env-prefix": ("shell", "FOO=bar cmd", 0),
    "sh-ifs-read": ("shell", "while IFS= read -r l; do :; done", 0),
    "sh-quoted-env-prefix": ("shell", 'LC_ALL="C" sort f', 0),
    "sh-test-equals": ("shell", "[[ $a = b ]]", 0),
    "sh-comparison": ("shell", "(( a <= 1 && b != 3 ))", 0),
    "sh-option-value": ("shell", "cmd --x=1", 0),
    "sh-continued-argument": ("shell", "./configure \\\n  CC=gcc", 0),
    "sh-default-value": ("shell", "echo ${x:-d}", 0),
    "sh-read-is-io": ("shell", "read -r a", 0),
}


@pytest.mark.parametrize(("lang", "source", "expected"), PARSER_CELL_WRITES.values(), ids=PARSER_CELL_WRITES.keys())
def test_state_mutation_parser_cell_forms(lang, source, expected):
    found = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(source, "")["equations"]
    assert found.get("state_mutation", 0) == expected


@pytest.mark.parametrize(
    ("lang", "payload"),
    [
        ("c", "(" * 4000),
        ("c", "a((b) " * 1000),
        ("c", "x::" * 4000),
        ("c", ": a " * 4000),
        ("cpp", "->push " * 3000),
        ("csharp", "{ a.b " * 3000),
        ("csharp", "{ a = b " * 3000),
        ("csharp", "=> x(" * 3000),
        ("csharp", "(a," * 4000),
        ("shell", "(( (a) " * 2000),
        ("shell", "(( a=" * 2000),
        ("shell", "a) " * 4000),
        ("shell", ";x=a " * 4000),
        ("shell", 'x="' * 4000),
        ("shell", "in (" * 3000),
    ],
)
def test_state_mutation_parser_cell_rules_are_redos_immune(lang, payload):
    assert_redos_immune(LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"], payload)


# The parser oracle counts the same sentence: a declaration, an initializer member and a discard are not writes.
ORACLE_WRITES = {
    "c": ("void M(int *p) { int x = 1; struct s v = { .a = 1 }; x = 2; *(p + 1) = 3; x++; (p)[0] += 1; }", 4),
    "cpp": ("void M(T* p) { auto x = 1; x = 2; p->push_back(1); s.pop(); std::swap(a, b); v.size(); }", 4),
    "csharp": (
        (
            "class C { void M() { var o = new Foo { A = 1 }; var p = q with { A = 2 }; x = 1; x++; l.Add(1); "
            "F(ref a, out b); F(out var c); F(out _); d?.Sort(); } }"
        ),
        6,
    ),
}


@needs_ts
@pytest.mark.parametrize("lang", ORACLE_WRITES)
def test_parser_oracle_counts_c_family_writes(lang):
    source, expected = ORACLE_WRITES[lang]
    assert _count(lang, source, "M", "mutation") == expected
