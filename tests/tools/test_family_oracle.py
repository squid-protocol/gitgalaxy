# ruff: noqa: S101
"""#8863: the keyword-family validity tool scores a family against what a parser says the function does.

Small cases, one construct each, so a regression names itself; then a miniature scan database with known answers.
"""

import ast
import json
import sqlite3
import sys
import textwrap
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parents[1]))
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parent))
import family_oracle as fo  # noqa: E402
from _timing import assert_scales_linearly  # noqa: E402

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402


def _counts(src: str) -> dict:
    fn = ast.parse(textwrap.dedent(src)).body[0]
    return dict(fo.python_oracle(fn).n)


@pytest.mark.parametrize(
    ("src", "key", "want"),
    [
        ("@staticmethod\n@property\ndef f(): pass", "decorators", 2),
        ("def f():\n    return time.perf_counter()", "time", 1),
        # #9611: a calendar value built by its constructor is a time/date site; a `.date()` method call or a `def date` is not
        ("def f():\n    return datetime(2021, 7, 26)", "time", 1),
        ("def f():\n    return date(2021, 7, 26)", "time", 1),
        ("def f(d, t):\n    return datetime.combine(d, t)", "time", 1),
        ("def f(n):\n    return date.fromordinal(n)", "time", 1),
        ("def f(x):\n    return x.date()", "time", 0),
        ("def f(x):\n    return mydate(x)", "time", 0),
        ("def f(p):\n    return Path(p).read_text()", "io", 1),
        ("def f(a, b):\n    return os.path.join(a, b)", "io", 0),
        ("def f():\n    sys.exit(2)", "io", 0),
        ("def f():\n    return PAT.finditer(s)", "regex", 1),
        ('def f():\n    return re.compile(r"^a|~b<<")', "bitwise", 0),
        ("def f(x):\n    return x << 2", "bitwise", 1),
        (
            "def f(a: int | None, b: str = 'x') -> str | None:\n    return b",
            "bitwise",
            0,
        ),  # a type union is not a bitwise operator
        ("def f(a):\n    x: int | None = a | 1\n    return x", "bitwise", 1),  # only the value operation counts
        ("def f(x):\n    return ~x", "bitwise", 1),
        ("def f(x):\n    return x & 3 | 1", "bitwise", 2),  # the contract counts and/or in operator position
        ("def f(a, b, *c, d=1, **e):\n    pass", "args", 5),
        ("def f():\n    time.sleep(1)", "sleep", 1),
        ("def f():\n    subprocess.run(['ls'])", "danger", 1),
        ("def f(s):\n    return eval(s)", "danger", 1),
        ("def f(s):\n    return json.loads(s)", "serialization", 1),  # json is a structured interchange format
        ("def f(s):\n    return pickle.loads(s)", "serialization", 1),
        ("def f(xs):\n    return [x for x in xs]", "closures", 0),
        (
            "def f(xs):\n    g = lambda x: x\n    def h(): pass",
            "closures",
            1,
        ),  # a lambda is anonymous; a nested def is a declaration
        ("def f(p):\n    p.close()", "cleanup", 1),
        ("def f(xs):\n    return map(str, xs)", "comprehensions", 1),
        ("def f() -> Generator[int, None, None]:\n    return g()", "lazy", 1),
        ("def f(xs):\n    return (x for x in xs)", "lazy", 0),
        ("def f():\n    yield 1", "lazy", 1),
        ("def f(xs):\n    return [x for x in xs]", "branch", 1),
        ("def f(xs):\n    return {x for x in xs}", "branch", 1),
        ("def f(xs):\n    return {x: 1 for x in xs}", "branch", 1),
        ("def f(xs):\n    return (x for x in xs)", "branch", 1),
        ("def f(xs, ys):\n    return [x for x in xs for y in ys]", "branch", 2),
        ("def f(xs):\n    return [x for x in xs if x]", "branch", 2),
        ("def f(xs):\n    return len(xs)", "branch", 0),
        ("def f(a):\n    if a and a > 1:\n        return 1\n    return 0", "branch", 1),
        ("def f(a):\n    if a and a > 1:\n        return 1\n    return 0", "short_circuit", 1),
        ("def f(a, b, c):\n    return a or b or c", "short_circuit", 2),
        (
            "def f():\n    try:\n        g()\n    except ValueError:\n        pass\n    assert g()",
            "branch",
            0,
        ),  # handlers and assert are not decisions
        ("def f():\n    '''doc'''\n    return 1", "doc", 1),
        # #8863 python cells: async is concurrency, `|=` is bitwise, a nested def's `A | B` return is a type
        ("async def f():\n    pass", "threads", 1),
        ("def f():\n    await_me = 1\n    return asyncio.gather(a, b)", "threads", 1),
        ("def f(m):\n    m |= 4", "bitwise", 1),
        ("def f():\n    def g() -> int | str: ...\n    return g", "bitwise", 0),
        ("def f(x):\n    return x.split()", "time", 0),
        ("def f(d):\n    return d.isoformat()", "time", 1),
        ("def f(c):\n    c.release(code)", "locks", 0),
        ("def f(c):\n    c.release()", "locks", 1),
        # #11121 `test`: a site engages a framework; one per import line or dotted chain; bare assert is safety's
        ("def test_a():\n    pass", "test", 1),
        ("def helper():\n    assert x == 1", "test", 0),
        ("def f(self):\n    self.assertEqual(a, b)\n    self.assertTrue(c)", "test", 2),
        ("def f(self):\n    self.assert_called(a)", "test", 0),
        ("def f(o):\n    o.assertEqual(a, b)", "test", 0),
        ("def f():\n    with pytest.raises(ValueError):\n        g()", "test", 1),
        ("def f():\n    return unittest.mock.patch('x')", "test", 1),
        ("def f():\n    import pytest\n    from unittest import TestCase, mock", "test", 2),
        ("def f():\n    import json, os", "test", 0),
        ("def f():\n    return Mock()", "test", 1),
        ("def f(x):\n    return x.test(1)", "test", 0),
        ("def f():\n    s = 'pytest.raises'  # unittest", "test", 0),
    ],
)
def test_oracle_reads_one_construct(src, key, want):
    assert _counts(src).get(key, 0) == want


def test_missed_token_names_the_construct():
    fn = ast.parse("def f(s):\n    return PAT.fullmatch(s)").body[0]
    assert fo.python_oracle(fn).tokens["regex"]["fullmatch"] == 1


def test_spearman_ties_and_constants():
    assert fo.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert fo.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert fo.spearman([1, 1, 1], [1, 2, 3]) is None
    assert fo.spearman([1], [1]) is None


def test_status_labels():
    bars = {"recall_bar": 0.8, "precision_bar": 0.8}
    assert fo.status(0, 0, None, None, **bars) == "no-instances"
    assert fo.status(0, 3, None, 0.0, **bars) == "over-counts"
    assert fo.status(10, 0, 0.0, None, **bars) == "dead"
    assert fo.status(10, 10, 0.5, 1.0, **bars) == "misses"
    assert fo.status(10, 10, 1.0, 0.5, **bars) == "over-counts"
    assert fo.status(10, 10, 0.5, 0.5, **bars) == "both"
    assert fo.status(10, 10, 0.9, 0.9, **bars) == "ok"


SOURCE = textwrap.dedent(
    """\
    import re
    import time
    import os

    PAT = re.compile("a+")


    def finds(s):
        return PAT.finditer(s)


    def clock():
        return time.perf_counter()


    def joins(a, b):
        return os.path.join(a, b)


    @staticmethod
    def deco():
        return 1
    """
)


def _make_scan(tmp_path):
    """A scan database holding the columns the tool reads, with answers chosen to give known recall and precision."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "m.py").write_text(SOURCE, encoding="utf-8")
    db = tmp_path / "scan_master.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE file_data (id INTEGER PRIMARY KEY, file_path TEXT)")
    con.execute(
        "CREATE TABLE function_data (id INTEGER PRIMARY KEY, file_id INT, func_name TEXT, start_line INT, "
        "arch_regex INT, arch_time INT, arch_io INT, struct_decorators INT)"
    )
    con.execute("INSERT INTO file_data VALUES (1, 'scanned_copy/pkg/m.py')")  # the scan's path is not the on-disk path
    # name, line, arch_regex, arch_time, arch_io, struct_decorators
    rows = [
        ("finds", 8, 0, 0, 0, 0),  # a regex method the family misses
        ("clock", 12, 0, 0, 0, 0),  # a clock the family misses
        ("joins", 16, 0, 0, 1, 0),  # path string work the family counts as I/O
        ("deco", 20, 0, 0, 0, 0),  # decorator on the `def` line - 1
        ("ghost", 99, 0, 0, 0, 0),  # a function the parser cannot find
    ]
    con.executemany(
        "INSERT INTO function_data (file_id, func_name, start_line, arch_regex, arch_time, arch_io, struct_decorators) VALUES (1,?,?,?,?,?,?)",
        rows,
    )
    con.commit()
    con.close()
    return db


def test_score_known_answers(tmp_path):
    result = fo.score(_make_scan(tmp_path), tmp_path)
    by = {f["family"]: f for f in result["families"]}
    assert result["matched"] == 4
    assert result["unmatched"] == 1
    assert by["arch_regex"]["status"] == "dead"  # the oracle sees one regex method; the family never fires
    assert by["arch_regex"]["missed_tokens"] == [("finditer", 1)]
    assert by["arch_time"]["status"] == "dead"
    assert by["arch_time"]["missed_tokens"] == [("perf_counter", 1)]
    assert by["arch_io"]["oracle_functions"] == 0
    assert by["arch_io"]["family_functions"] == 1
    assert by["arch_io"]["status"] == "over-counts"
    assert by["struct_decorators"]["status"] == "dead"  # a decorated function, found by its first decorator's line


def test_families_missing_from_the_scan_are_skipped(tmp_path):
    result = fo.score(_make_scan(tmp_path), tmp_path)
    assert {f["family"] for f in result["families"]} == {"arch_regex", "arch_time", "arch_io", "struct_decorators"}


def test_gate_and_cli(tmp_path, capsys):
    db = _make_scan(tmp_path)
    floors = tmp_path / "floors.json"
    out = tmp_path / "out.json"
    floors.write_text(json.dumps({"arch_regex": {"recall": 0.5}}), encoding="utf-8")
    assert fo.main([str(db), "--src", str(tmp_path), "--json", str(out), "--gate", str(floors)]) == 1
    assert json.loads(out.read_text(encoding="utf-8"))["matched"] == 4
    assert "GATE: arch_regex: recall" in capsys.readouterr().err
    floors.write_text(json.dumps({"arch_io": {"recall": 0.0}, "nope": {"recall": 1.0}}), encoding="utf-8")
    assert (
        fo.main([str(db), "--src", str(tmp_path), "--gate", str(floors)]) == 1
    )  # a family not in the scan fails the gate
    floors.write_text(json.dumps({"arch_io": {"precision": 0.0}}), encoding="utf-8")
    assert fo.main([str(db), "--src", str(tmp_path), "--gate", str(floors)]) == 0


def test_unknown_language_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="no oracle"):
        fo.score(_make_scan(tmp_path), tmp_path, "nosuchlang")


def test_list_families(capsys):
    assert fo.main(["--list-families"]) == 0
    text = capsys.readouterr().out
    assert "arch_regex" in text and "structured interchange format" in text


# ---- tree-sitter oracles (#8863): one construct per case, per language ----
import family_oracle_ts as ts_oracle  # noqa: E402  (imports tree-sitter lazily, so this always loads)

try:
    import tree_sitter_language_pack  # noqa: F401

    HAVE_TS = True
except ImportError:
    HAVE_TS = False
needs_ts = pytest.mark.skipif(not HAVE_TS, reason="tree_sitter_language_pack (the translator extra) is not installed")


def _ts_counts(lang: str, src: str, name: str, line: int = 0) -> dict:
    oracle = ts_oracle.get_oracle(lang)
    index = oracle.index(textwrap.dedent(src))
    node = next(n for (nm, ln), n in index.items() if nm == name and (not line or ln == line))
    counts, _ = oracle.count(node)
    return dict(counts)


@needs_ts
@pytest.mark.parametrize(
    ("lang", "src", "name", "key", "want"),
    [
        (
            "java",
            "class A {\n  int f(Map<String, List<String>> m) { return 1; }\n}",
            "f",
            "bitwise",
            0,
        ),  # closing generics are not a shift
        ("java", "class A {\n  int f(int a) { return a << 2; }\n}", "f", "bitwise", 1),
        (
            "java",
            "class A {\n  int f() { try { return 1; } catch (Exception e) { return 2; } }\n}",
            "f",
            "branch",
            0,
        ),  # a handler is not a decision (branch contract corollary 1)
        ("javascript", "function f() { try { g(); } catch (e) { h(); } }", "f", "branch", 0),
        ("java", "class A {\n  @Override @Deprecated\n  public int f() { return 1; }\n}", "f", "decorators", 2),
        ("java", "class A {\n  void f() { Thread.sleep(1); }\n}", "f", "sleep", 1),
        ("rust", 'fn f() { let s = ">> ^ ~ <<"; }', "f", "bitwise", 0),  # characters in a string
        ("rust", "fn f(a: u32) -> u32 { a << 2 ^ a }", "f", "bitwise", 2),
        ("rust", '#[inline]\nfn f() { println!("x"); }', "f", "decorators", 1),
        ("rust", "fn f() { std::process::exit(1); }", "f", "bailout", 1),
        ("rust", "fn f(a: i32, b: i32) { let c = |x: i32| x + a; }", "f", "closures", 1),
        ("go", "package m\nfunc F(a, b int, c string) {}", "F", "args", 3),  # `a, b int` is two parameters
        ("go", 'package m\nfunc F() { fmt.Println("x") }', "F", "print", 1),
        ("go", "package m\nfunc F() { g := func() {}; g() }", "F", "closures", 1),
        ("go", "package m\nfunc F(a int) int { if a > 1 && a < 5 { return 1 }; return 0 }", "F", "branch", 1),
        ("go", "package m\nfunc F(a int) int { if a > 1 && a < 5 { return 1 }; return 0 }", "F", "short_circuit", 1),
        ("c", "int f(int a, char *b) { return a; }", "f", "args", 2),
        ("c", "int f(void) { return 1; }", "f", "args", 0),
        ("c", 'int f(void) { printf("a >> b"); return 1; }', "f", "bitwise", 0),
        ("c", "int f(int a) { return a ? 1 : 2; }", "f", "branch", 1),
        ("javascript", "function f(a) { return /a+/.test(a); }", "f", "regex", 2),  # the literal and the .test call
        ("javascript", "const f = (a) => { setTimeout(a, 1); };", "f", "sleep", 1),  # an arrow function bound to a name
        ("javascript", "function f() { return 1; }", "f", "closures", 0),  # the `function` keyword is not a closure
        ("typescript", "function f(m: Map<string, Array<string>>) { return m; }", "f", "bitwise", 0),
        ("typescript", "function f(a: number) { throw new Error('x'); }", "f", "bailout", 1),
        ("java", "class A {\n  int f(int a, int b) { return a & b | 1; }\n}", "f", "bitwise", 2),
        ("java", "class A {\n  int f(int a) { a |= 4; return a; }\n}", "f", "bitwise", 1),  # compound assignment
        (
            "go",
            "package m\nfunc F() time.Duration { return time.Duration(3) * time.Second }",
            "F",
            "time",
            1,
        ),  # duration arithmetic is time logic
        (
            "go",
            'package m\nfunc F(w io.Writer) { fmt.Fprintf(w, "x") }',
            "F",
            "print",
            0,
        ),  # output to a writer is not a debug print
        ("rust", "fn f() { let d = Instant::now(); }", "f", "time", 1),
        (
            "c",
            "int f(int a) { assert(a); return a; }",
            "f",
            "bailout",
            0,
        ),  # assert is a conditional check, not an abort statement
    ],
)
def test_treesitter_oracle_reads_one_construct(lang, src, name, key, want):
    assert _ts_counts(lang, src, name).get(key, 0) == want


@needs_ts
@pytest.mark.parametrize(
    ("lang", "src", "name", "want"),
    [
        ("c", "/* plain comment */\nint f(void) { return 1; }", "f", 0),
        ("c", "/** Doxygen */\nint f(void) { return 1; }", "f", 1),
        ("java", "class A {\n  /** javadoc */\n  int f() { return 1; }\n}", "f", 1),
        ("rust", "/// doc\nfn f() {}", "f", 1),
        ("rust", "// plain\nfn f() {}", "f", 0),
        ("go", "package m\n// F does a thing.\nfunc F() {}", "F", 1),
    ],
)
def test_documented_means_structured_documentation(lang, src, name, want):
    assert _ts_counts(lang, src, name).get("doc", 0) == want


@needs_ts
def test_decorated_rust_function_is_keyed_by_its_first_attribute_line():
    index = ts_oracle.get_oracle("rust").index("#[test]\n#[inline]\nfn f() {}\n")
    assert ("f", 1) in index  # a scan keys it by the first attribute's line
    assert ("f", 3) in index


# #11121 `test`, JavaScript and TypeScript: one site per chain or import line
_JS_TEST_CASES = [
    ('describe("a", () => { it("b", () => {}); });', 2),  # nested callbacks count in the enclosing function
    ('test.only("a", g); it.skip("b", g); xit("c", g); xdescribe("d", g);', 4),
    ('it.each([1])("a %s", g); test.each`a\n${1}`("b", g);', 2),
    ('it.skipIf(c)("a", g); describe.skipIf(c).each(t)("b", g);', 2),
    ("beforeEach(g); afterAll(g);", 2),
    ("expect(a).toBe(1); expect.assertions(1);", 2),
    ("assert.equal(a, b); assert.deepStrictEqual(a, b);", 2),
    ("jest.fn(); vi.spyOn(o, 'm'); cy.get('a').click();", 3),
    ('const a = require("chai"); const b = require("@testing-library/react");', 2),
    ("assert(a); console.assert(a);", 0),
    ("re.test(s); x.it(1); o.describe(); o.expect(1);", 0),
    ('// it("a")\n const s = "expect(x) jest.fn()";', 0),
    ('const a = require("fs"); const jest = 1; it = 2; it.next();', 0),
]


@needs_ts
@pytest.mark.parametrize("lang", ["javascript", "typescript"])
@pytest.mark.parametrize(("body", "want"), _JS_TEST_CASES)
def test_js_oracle_counts_test_sites(lang, body, want):
    assert _ts_counts(lang, f"function f() {{ {body}\n }}", "f").get("test", 0) == want


@needs_ts
@pytest.mark.parametrize("lang", ["javascript", "typescript"])
def test_js_oracle_reads_a_framework_import_line_once(lang):
    src = 'function f() { return 1; }\nimport { expect, it } from "vitest";'
    oracle = ts_oracle.get_oracle(lang)
    oracle.index(src)
    root = oracle._parser.parse(src.encode()).root_node
    assert oracle.count(root)[0]["test"] == 1


# #11121 `test`, Go: one site per declaration, testing-value call or framework package call
_GO_TEST_CASES = [
    # declarations, one per function whatever else it names
    ("func TestA(t *testing.T) {}", 1),
    ("func BenchmarkA(b *testing.B) {}", 1),
    ("func FuzzA(f *testing.F) {}", 1),
    ("func TestMain(m *testing.M) { os.Exit(m.Run()) }", 1),
    ("func helper(tb testing.TB, t, u *testing.T) {}", 1),
    ("func (s *Suite) TestA() {}", 1),
    ("func (s *Suite) Test_a() {}", 1),
    # testing-value calls: assertions, cases, fixtures; a literal's parameter binds, and the literal is no second site
    ("func TestA(t *testing.T) { t.Error(); t.Errorf(f); t.Fatal(); t.Fatalf(f); t.Fail(); t.FailNow() }", 7),
    ('func TestA(t *testing.T) { t.Run("x", func(u *testing.T) { u.Fatal() }) }', 3),
    ("func FuzzA(f *testing.F) { f.Add(1); f.Fuzz(g) }", 3),
    ('func TestA(t *testing.T) { t.Cleanup(g); t.Setenv("a", "b"); t.TempDir(); t.Chdir(d) }', 5),
    ("func run() { http.HandleFunc(p, func(t *testing.T) { t.Fatal() }) }", 1),
    # framework packages by import binding, one per chain
    ("func f() { testing.AllocsPerRun(1, g) }", 1),
    ('import "github.com/stretchr/testify/assert"\nfunc f() { assert.Equal(t, a, b) }', 1),
    ('import is "github.com/stretchr/testify/require"\nfunc f() { is.NoError(t, err); is.New(t).True(ok) }', 2),
    ('import "github.com/onsi/gomega"\nfunc f() { gomega.Expect(a).To(gomega.Equal(b)) }', 2),
    ('import "github.com/onsi/ginkgo/v2"\nfunc f() { ginkgo.By("x") }', 1),
    ('import "gopkg.in/check.v1"\nfunc f() { check.Suite(&s{}) }', 1),
    ('import tt "testing"\nfunc TestA(t *tt.T) { t.Fatal() }', 2),
    # negatives
    ("func TestConnection() {}", 0),
    ("func (c *Client) TestConnection(ctx context.Context) {}", 0),
    ("func (s *Suite) Testify() {}", 0),
    ("func f(contest *Contest) { contest.Run(); contest.Error() }", 0),
    ('func f() { assert.Equal(a, b); mock.On("x") }', 0),
    ('func f() { // t.Fatal() func(t *testing.T)\n s := "assert.Equal(t, a)" }', 0),
]


@needs_ts
@pytest.mark.parametrize(("src", "want"), _GO_TEST_CASES)
def test_go_oracle_counts_test_sites(src, want):
    oracle = ts_oracle.get_oracle("go")
    (node,) = oracle.index(f"package m\n{src}\n").values()
    assert oracle.count(node)[0]["test"] == want


@needs_ts
def test_go_oracle_reads_no_log_skip_or_timer_call_on_a_testing_value():
    src = "func TestA(t *testing.T) { t.Helper(); t.Parallel(); t.Log(); t.Skip(); t.Name() }"
    assert _ts_counts("go", f"package m\n{src}\n", "TestA")["test"] == 1


# #11121 `test`, Java: annotations, JUnit 3 methods, assertions, statically imported words, framework class calls
_JAVA_MOCKITO = "import static org.mockito.Mockito.*;\n"
_JAVA_TEST_CASES = [
    # annotations, on the method or a parameter, simple or qualified
    ("", "@Test void t() {}", 1),
    ("", "@Before @After @BeforeEach @AfterEach @BeforeClass @AfterClass @BeforeAll @AfterAll void t() {}", 8),
    ("", "@ParameterizedTest @RepeatedTest(3) @TestFactory @TestTemplate void t() {}", 4),
    ("", '@BeforeMethod @AfterSuite @DataProvider(name = "x") void t() {}', 3),
    ("", "void t(@Mock Foo a, @Spy Foo b, @InjectMocks Foo c, @Captor Foo d) {}", 4),
    ("", "@org.junit.Test(expected = E.class) void t() {}", 1),
    # assertion calls, bare or on the framework's class; one per chain
    ("", "void t() { assertEquals(a, b); assertThrows(E.class, r); assertThat(x).isNotNull().isEqualTo(y); }", 3),
    ("import static org.junit.Assert.assertTrue;\n", "void t() { assertTrue(x); }", 1),
    ("import org.junit.Assert;\n", "void t() { Assert.assertEquals(a, b); Assert.fail(); }", 2),
    ("import org.junit.*;\n", "void t() { Assert.assertNull(a); }", 1),
    ("", "void t() { org.junit.jupiter.api.Assertions.assertAll(x); }", 1),
    # everyday words, bound by a framework static import
    (_JAVA_MOCKITO, "void t() { Foo f = mock(Foo.class); spy(f); verify(f, times(1)).go(eq(1), any()); }", 3),
    (_JAVA_MOCKITO, "void t() { when(f.go()).thenReturn(1); doReturn(2).when(f).go(); }", 2),
    ("import static org.junit.Assert.fail;\n", 'void t() { fail("x"); }', 1),
    # framework classes: mock set-up and captors; matchers engage nothing
    ("import org.mockito.ArgumentCaptor;\n", "void t() { ArgumentCaptor.forClass(Foo.class); }", 1),
    ("import org.mockito.Mockito;\n", "void t() { Mockito.verify(f, Mockito.never()).go(Mockito.anyInt()); }", 1),
    # negatives
    ("", 'void t() { assert x : "m"; assert(y); }', 0),
    ("", "void t() { verify(x); when(y); mock(z); fail(); job.verify(); given(a); }", 0),
    ("", 'void t() { assertEagerContext("x"); Objects.requireNonNull(x); Assert.notNull(x); }', 0),
    ("import org.springframework.util.Assert;\n", "void t() { Assert.isTrue(x); }", 0),
    ("import org.aspectj.lang.annotation.Before;\n", '@Before("x()") void t() {}', 0),
    ("import static com.acme.Checks.assertTrue;\n", "void t() { assertTrue(x); }", 0),
    ("", '@Override public String toString() { return "@Test assertEquals(a, b)"; /* verify(x) */ }', 0),
]


@needs_ts
@pytest.mark.parametrize(("imports", "method", "want"), _JAVA_TEST_CASES)
def test_java_oracle_counts_test_sites(imports, method, want):
    name = "toString" if "toString" in method else "t"
    assert _ts_counts("java", f"{imports}class C {{\n {method} \n}}\n", name).get("test", 0) == want


@needs_ts
@pytest.mark.parametrize(
    ("src", "name", "want"),
    [
        ("class C extends TestCase { public void testGo() {} }", "testGo", 1),
        ("class C extends AndroidTestCase { public void testGo() { fail(); } }", "testGo", 2),
        ("class C extends TestCase { @Test public void testGo() {} }", "testGo", 1),
        ("class C extends TestCase { public void testify() {} }", "testify", 0),
        ("class C extends TestCase { public void testGo(int a) {} }", "testGo", 0),
        ("class C { public void testGo() {} }", "testGo", 0),
        ("class C { void assertEquals(int a) {} void t() { assertEquals(1); } }", "t", 0),
    ],
)
def test_java_oracle_reads_junit3_methods_and_the_files_own_helpers(src, name, want):
    assert _ts_counts("java", src, name).get("test", 0) == want


_RUST_TEST_CASES = [
    # (imports and file items, the items holding `fn f`, sites)
    ("", "#[test]\nfn f() {}", 1),
    ("", '/// doc\n#[tokio::test(flavor = "x")]\n#[should_panic]\nasync fn f() {}', 2),
    ("", "#[cfg(test)]\nfn f() {}", 1),
    ("", "#[cfg(all(test, unix))]\nfn f() {}", 1),
    ("", "#[cfg(not(test))]\nfn f() {}", 0),
    ("", "#[bench]\nfn f(b: &mut Bencher) {}", 1),
    ("", "#[rstest]\n#[case(1)]\n#[case(2)]\nfn f(#[case] x: u8) {}", 3),
    ("", '#[inline]\n#[cfg(feature = "test")]\nfn f() {}', 0),
    ("", "fn f() { #[test] fn inner() {} }", 1),
    # std assertion macros, debug_assert too, are the runtime guard: safety's (owner ruling 2026-12-28, #12170, overturning #11123)
    ("", "fn f() { assert!(a); assert_eq!(a, b); assert_ne!(a, b); std::assert_eq!(a, b); }", 0),
    ("", "fn f() { debug_assert!(a); debug_assert_eq!(a, b); panic!(); unreachable!(); }", 0),
    # framework macros and calls: by crate path or by what a `use` binds
    (
        "use tokio_test::{assert_pending, assert_ready_ok, task};",
        "fn f() { assert_pending!(a); assert_ready_ok!(b); }",
        2,
    ),
    ("use tokio_test::task;", "fn f() { task::spawn(x).enter(|| ()); }", 1),
    ("", "fn f() { tokio_test::task::spawn(x); tokio_test::assert_ok!(y); }", 2),
    ("use proptest::prelude::*;", "fn f() { prop_assert!(a); proptest!(|(x in 0..1)| {}); }", 2),
    ("#[macro_use]\nextern crate claims;", "fn f() { assert_some!(a); }", 1),
    ("use serde_test::{\n    assert_tokens,\n    Token,\n};", 'fn f() { assert_tokens(&v, &[Token::Str("a")]); }', 1),
    ("use mockall::{predicate::eq, Sequence};", "fn f() { let s = Sequence::new(); m.expect_get().with(eq(1)); }", 1),
    # a macro inside another macro's token tree
    ("use tokio_test::assert_ok;", "fn f() { select! { _ = g() => { assert!(true); assert_ok!(r) } } }", 1),
    # not the framework's
    ("", "fn f() { assert_pending!(a); task::spawn(x); tokio::task::spawn(x); }", 0),
    ("use crate::util::assert_ok;", "fn f() { assert_ok!(a); }", 0),
    ("use proptest::prelude::*;\nmacro_rules! assert_ok { () => {} }", "fn f() { assert_ok!(); }", 0),
    ("", 'fn f() { x.expect("boom"); y.unwrap(); m.expect_get(); test(1); }', 0),
    ("", 'fn f() { // assert!(a) #[test]\n let s = "assert_eq!(a, b)"; }', 0),
]


@needs_ts
@pytest.mark.parametrize(("imports", "items", "want"), _RUST_TEST_CASES)
def test_rust_oracle_counts_test_sites(imports, items, want):
    assert _ts_counts("rust", f"{imports}\n{items}\n", "f").get("test", 0) == want


@needs_ts
def test_rust_function_is_indexed_by_every_attribute_and_doc_comment_line():
    """A scan may key a function by any of these lines; the grammar packs hang them as siblings or as children."""
    oracle = ts_oracle.get_oracle("rust")
    keys = oracle.index("/// doc\n#[inline]\n#[must_use]\nfn f() {}\n")
    assert {("f", line) for line in (1, 2, 3, 4)} <= set(keys)


def test_only_the_covered_languages_have_a_tree_sitter_test_family():
    have = {
        lang for lang in ts_oracle.languages() if "def_test" in {f.column for f in ts_oracle.get_oracle(lang).families}
    }
    assert have == {
        "bash",
        "c",
        "cpp",
        "csharp",
        "dart",
        "go",
        "java",
        "javascript",
        "kotlin",
        "php",
        "ruby",
        "rust",
        "shell",
        "swift",
        "typescript",
    }


def test_every_spec_lists_families_the_tool_can_score():
    for lang in ts_oracle.languages():
        columns = {f.column for f in ts_oracle.get_oracle(lang).families}
        if lang == "dart":  # only these dart readings have been reviewed (#11125)
            assert columns == {"def_test", "def_freeze_hits", "state_flux", "def_encapsulation", "state_pointers"}
            continue
        if lang in (
            "ada",
            "apex",
            "fortran",
            "julia",
            "nim",
            "objective-c",
            "perl",
            "powershell",
            "r",
            "solidity",
            "tcl",
        ):  # freeze and state mutation (#11125)
            extra = {"def_encapsulation"} if lang in ("apex", "objective-c", "solidity") else set()
            extra |= {"state_pointers"} if lang in ("ada", "fortran", "julia", "nim", "powershell", "r") else set()
            assert columns == {"def_freeze_hits", "state_flux"} | extra, lang
            continue
        if lang == "matlab":  # state mutation only: its other markers sit outside any function (#11125)
            assert columns == {"state_flux"}
            continue
        if lang in ("crystal", "fsharp", "haskell", "ocaml", "zig"):  # pointers, plus what #11125 has added
            extra = {"state_flux"}
            extra |= {"def_encapsulation"} if lang in ("crystal", "fsharp") else set()
            assert columns == {"state_pointers"} | extra, lang
            continue
        assert {"struct_branch", "args", "bitwise_ops", "state_print_hits"} <= columns, lang


def test_update_baseline_merges_cells_and_never_demotes_a_pinned_one(tmp_path):
    result = fo.score(_make_scan(tmp_path), tmp_path)
    base = tmp_path / "baseline.json"
    assert fo.update_baseline(base, result, "crucible v1", pinned=True) == 4
    cells = json.loads(base.read_text(encoding="utf-8"))["cells"]["python"]
    assert set(cells) == {"regex_execution", "time_date_logic", "io", "decorators"}
    assert cells["regex_execution"]["status"] == "dead"
    assert cells["regex_execution"]["pinned"] is True
    # an exploratory rescan does not overwrite the pinned cells...
    fo.update_baseline(base, result, "some repo", pinned=False)
    assert json.loads(base.read_text(encoding="utf-8"))["cells"]["python"]["io"]["corpus"] == "crucible v1"
    # ...but a pinned rescan does
    fo.update_baseline(base, result, "crucible v2", pinned=True)
    assert json.loads(base.read_text(encoding="utf-8"))["cells"]["python"]["io"]["corpus"] == "crucible v2"


def test_a_no_instances_result_does_not_displace_an_informative_one_from_another_corpus():
    informative = {"recall": 0.5, "precision": 1.0, "status": "misses", "corpus": "a", "pinned": False, "n_oracle": 50}
    empty = {"recall": None, "precision": None, "status": "no-instances", "corpus": "b", "pinned": False, "n_oracle": 0}
    assert fo._keeps_old(informative, empty) is True
    assert fo._keeps_old(informative, {**empty, "corpus": "a"}) is False  # a rescan of the same corpus replaces itself
    assert fo._keeps_old(None, empty) is False
    thin_pinned = {"recall": 1.0, "precision": 1.0, "status": "ok", "corpus": "crucible", "pinned": True, "n_oracle": 3}
    assert fo._keeps_old(informative, thin_pinned) is True  # three functions do not displace fifty
    assert fo._keeps_old({**informative, "n_oracle": 4}, thin_pinned) is False  # both thin: the pinned one wins


def test_cli_writes_the_baseline(tmp_path):
    db = _make_scan(tmp_path)
    base = tmp_path / "b.json"
    assert fo.main([str(db), "--src", str(tmp_path), "--corpus", "x", "--update-baseline", str(base)]) == 0
    assert "io" in json.loads(base.read_text(encoding="utf-8"))["cells"]["python"]


def test_every_python_oracle_family_has_a_contract_and_a_readings_row():
    """docs/family_oracle_readings.md is the ratification ledger: one row per oracle family, with the live sentence."""
    from gitgalaxy.standards.signal_contracts import CONTRACTS

    doc = (Path(__file__).resolve().parents[2] / "docs" / "family_oracle_readings.md").read_text(encoding="utf-8")
    for f in fo.FAMILIES:
        assert f.rule in CONTRACTS, f.rule
        assert f"| `{f.rule}` |" in doc, f.rule
        assert f.sentence.replace("|", "/") in doc, f.rule


def test_every_tree_sitter_oracle_family_has_a_readings_row():
    """The readings ledger also carries the tree-sitter sentences (the realignment of #9256 is no longer 'not yet')."""
    import family_oracle_ts as ts

    doc = (Path(__file__).resolve().parents[2] / "docs" / "family_oracle_readings.md").read_text(encoding="utf-8")
    for _col, _oracle, sentence, rule in (*ts._COMMON_FAMILIES, ts._JS_TEST_FAMILY):
        assert sentence.replace("|", "/") in doc, rule
    assert "Not yet realigned" not in doc


# ---- COBOL oracle (family_oracle_cobol.py): paragraphs read through the translator's statement parser ----
def _cobol():
    import family_oracle_cobol

    return family_oracle_cobol


COBOL_HEAD = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. DEMO.
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  A PIC 9(4).
       01  B PIC 9(4).
       01  I PIC 9(4).
       01  F-STATUS PIC XX.
       PROCEDURE DIVISION.
"""


def _cobol_paragraph(body: str, name: str = "P1"):
    src = (
        COBOL_HEAD
        + f"       {name}.\n"
        + "".join(f"           {ln}\n" for ln in body.strip().splitlines())
        + "           STOP RUN.\n"
    )
    oracle = _cobol().get_oracle()
    index = oracle.index(src)
    para = next((p for (nm, _ln), p in index.items() if nm == name), None)
    assert para is not None, "the paragraph was not indexed"
    return oracle.count(para)[0]


@needs_ts
def test_cobol_if_and_evaluate_arms_are_branches_other_included():
    n = _cobol_paragraph(
        """
IF A > 1
    MOVE 1 TO B
ELSE
    MOVE 2 TO B
END-IF
EVALUATE A
    WHEN 1 MOVE 1 TO B
    WHEN 2 MOVE 2 TO B
    WHEN OTHER MOVE 3 TO B
END-EVALUATE
"""
    )
    assert n["branch"] == 4


@needs_ts
def test_cobol_a_bare_perform_is_a_call_a_loop_is_a_branch():
    n = _cobol_paragraph(
        """
PERFORM P2
PERFORM UNTIL A > 3
    ADD 1 TO A
END-PERFORM
"""
    )
    assert n["branch"] == 1


@needs_ts
def test_cobol_and_or_are_counted_as_short_circuit():
    n = _cobol_paragraph(
        """
IF A > 1 AND B > 1 OR I = 0
    MOVE 1 TO B
END-IF
"""
    )
    assert n["short_circuit"] == 2 and n["branch"] == 1


@needs_ts
def test_cobol_display_is_a_print():
    assert _cobol_paragraph("DISPLAY 'HELLO'\nDISPLAY A")["print"] == 2


@needs_ts
def test_cobol_file_verbs_are_io_and_close_is_not():
    n = _cobol_paragraph(
        """
OPEN INPUT INFILE
READ INFILE
CLOSE INFILE
"""
    )
    assert n["io"] == 2


@needs_ts
def test_cobol_an_exception_phrase_is_not_a_branch():
    n = _cobol_paragraph(
        """
READ INFILE
    AT END MOVE 1 TO A
END-READ
"""
    )
    assert n["io"] == 1 and n["branch"] == 0


@needs_ts
def test_cobol_the_index_is_keyed_by_name_and_line_and_a_refusal_is_empty():
    oracle = _cobol().get_oracle()
    index = oracle.index(COBOL_HEAD + "       P1.\n           STOP RUN.\n")
    assert any(nm == "P1" for nm, _ in index)
    assert oracle.index("this is not cobol at all") == {}


@needs_ts
def test_cobol_the_dispatch_and_families():
    oracle = fo.get_oracle("cobol")
    assert oracle is _cobol().get_oracle()
    assert [f.rule for f in oracle.families] == [
        "branch",
        "debug_prints",
        "io",
        "state_mutation",
        "pointers",
        "immutability_locks",
    ]


# #11125: the lock sites of `immutability_locks` in javascript, dart, php and python (the other languages' cases are in
# test_family_oracle_langs.py); a lock on a class or a function, and the ordinary binding, are not.
_FREEZE_MORE = [
    (
        "javascript",
        (
            "function M(o) { const a = 1; const b = Object.freeze({}); Object.seal(o); Object.preventExtensions(o);"
            " o.freeze(); var s = 'Object.freeze(x)'; /* Object.seal(o) */ }"
        ),
        2,
    ),
    (
        "dart",
        (
            "void M(a) {\n  const x = 1;\n  var y = const [1];\n  final z = const Foo();\n  final w = 2;\n"
            "  var s = 'const';  // const\n}"
        ),
        3,
    ),
    (
        "php",
        (
            "<?php function M() { $a = 1; define('X', 1); $s = 'const'; // readonly\n"
            " $o = new class { const A = 1; public readonly int $b; final public const C = 2; final public function f() {}"
            " public function __construct(private readonly int $p = 0) {} }; final class Z {} }"
        ),
        6,
    ),
]


@needs_ts
@pytest.mark.parametrize(("lang", "src", "want"), _FREEZE_MORE, ids=[c[0] for c in _FREEZE_MORE])
def test_oracle_counts_immutability_locks_in_more_languages(lang, src, want):
    oracle = ts_oracle.get_oracle(lang)
    node = next(node for (name, _line), node in oracle.index(src).items() if name == "M")
    assert oracle.count(node)[0]["freeze"] == want


def test_python_oracle_counts_immutability_locks():
    src = textwrap.dedent(
        """
        def M(a: Final[int], b: frozenset[str]):
            x: typing.Final = 1
            y = frozenset((1,))
            z = types.MappingProxyType({})
            s = "Final frozenset(x)"  # frozenset()
            isinstance(y, frozenset)

            @dataclass(frozen=True)
            class C:
                @final
                def f(self): pass

            @dataclass(frozen=False)
            class D: pass
        """
    )
    assert fo.python_oracle(ast.parse(src).body[0]).n["freeze"] == 5


# #11125: `state_mutation` readings for Ada, Objective-C and Perl, and the rules they corrected.
_WRAP_11125 = {
    "ada": "procedure f is\nbegin\n   {}\nend f;\n",
    "objective-c": "void f(void) {{\n    {}\n}}\n",
    "perl": "sub f {{\n    {}\n}}\n",
}
_WRITES_11125 = {
    "ada": [
        "X := 1;",
        "A (I).F := 1;",
        "P.all := 1;",
        "if B then X := 1; end if;",
        "for I in 1 .. 2 loop X := I; end loop;",
        "L.Append (1);",
        "Append (L, 1);",
        "Obj.Map.Include (K, V);",
        "M.Delete_First (1);",
    ],
    "objective-c": [
        "x = 1;",
        "x += 1;",
        "x++;",
        "if (c) x = 1;",
        "self.a.b = 1;",
        "[self setName:n];",
        "[self.view setFrame:r];",
        "[list addObject:o];",
        "[[self items] removeAllObjects];",
        "[s appendFormat:f, a];",
        "[d addEntriesFromDictionary:e];",
    ],
    "perl": [
        "$x = 1;",
        "$h{a}{b} .= 'x';",
        "${$r} = 1;",
        "($a, $b) = @c;",
        "substr($s, 0, 1) = 'a';",
        "$x++;",
        "push @l, 1;",
        "shift @l;",
        "delete $h{a};",
        "$s =~ s/a/b/;",
        "$s =~ tr/a/b/;",
        "$s =~ tr/a//d;",
        "chomp $x;",
    ],
}
_NOT_WRITES_11125 = {
    "ada": [
        "Put (X => 1);",
        "if A = B then null; end if;",
        "if A <= B then null; end if;",
        "Put (L.Length);",
        "Free (P);",
    ],
    "objective-c": [
        "int x = 1;",
        "if (a == b) g();",
        "[self name];",
        "[self settle];",
        "[center addObserver:self selector:s name:n object:nil];",
        "[list objectAtIndex:0];",
    ],
    "perl": [
        "my $x = 1;",
        "my ($a, $b) = @_;",
        "local $x = 1;",
        "shift;",
        "undef $x;",
        "g() if $x == 1;",
        "$n = ($s =~ tr/a//) if 0;",
        "$m->delete($k);",
    ],
}
# Writes the oracle counts that one line cannot decide, so the rule leaves them out.
_RULE_GAPS_11125 = {"ada": "L.Append\n     (1);", "perl": "($a,\n     $b) = @c;"}


def _oracle_sites_11125(lang, statement):
    oracle = fo.get_oracle(lang)
    functions = oracle.index(_WRAP_11125[lang].format(statement))
    return sum(oracle.count(fn)[0].get("mutation", 0) for (name, _), fn in functions.items() if name == "f")


def _rule_sites_11125(lang, statement):
    return len(LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"].findall(f"  {statement}\n"))


def _cases_11125(table):
    return [(lang, statement) for lang, statements in table.items() for statement in statements]


@pytest.mark.parametrize(("lang", "statement"), _cases_11125(_WRITES_11125))
def test_oracle_and_rule_count_a_write_11125(lang, statement):
    pytest.importorskip("tree_sitter_language_pack")
    assert _oracle_sites_11125(lang, statement) == 1
    assert _rule_sites_11125(lang, statement) >= 1


@pytest.mark.parametrize(("lang", "statement"), _cases_11125(_NOT_WRITES_11125))
def test_oracle_and_rule_leave_a_non_write_11125(lang, statement):
    pytest.importorskip("tree_sitter_language_pack")
    # `$n = (...) if 0` is one write (to $n); the counting tr/// inside it is not.
    own = 1 if statement.startswith("$n =") else 0
    assert _oracle_sites_11125(lang, statement) == own
    assert _rule_sites_11125(lang, statement) == own


@pytest.mark.parametrize(("lang", "statement"), list(_RULE_GAPS_11125.items()))
def test_known_rule_gap_11125(lang, statement):
    pytest.importorskip("tree_sitter_language_pack")
    assert _oracle_sites_11125(lang, statement) == 1
    assert _rule_sites_11125(lang, statement) == 0


@pytest.mark.parametrize(
    ("lang", "unit"),
    [
        ("ada", "then a."),
        ("ada", "x (a) := "),
        ("ada", "; a.b."),
        ("objective-c", "[a setB "),
        ("perl", "; ($a "),
        ("perl", "substr( "),
        ("perl", "$a{b}"),
        ("perl", "=~ tr/a"),
    ],
)
def test_rules_scale_linearly_11125(lang, unit):
    rule = LANGUAGE_DEFINITIONS[lang]["rules"]["state_mutation"]
    assert_scales_linearly(lambda n: rule.findall(unit * n), 2000, 16000)


# state_mutation (#11125): one hit per writing statement (COBOL) and per SET statement in a step (JCL).
@needs_ts
@pytest.mark.parametrize(
    "statement",
    [
        "MOVE 1 TO A B",
        "COMPUTE A = B + 1",
        "ADD 1 TO A",
        "SUBTRACT 1 FROM A",
        "MULTIPLY 2 BY A",
        "DIVIDE 2 INTO A",
        "SET A UP BY 1",
        "INITIALIZE A",
        "STRING 'X' DELIMITED BY SIZE INTO F-STATUS",
        "UNSTRING F-STATUS DELIMITED BY ',' INTO A B",
        "INSPECT F-STATUS REPLACING ALL 'A' BY 'B'",
        "EXEC CICS PUT CONTAINER('C') FROM(A) END-EXEC",
    ],
)
def test_cobol_writing_statement_is_one_mutation(statement):
    assert _cobol_paragraph(statement)["mutation"] == 1


@needs_ts
@pytest.mark.parametrize(
    "statement",
    [
        "DISPLAY 'MOVE A TO B'",
        "ACCEPT A",
        "IF A = 1\n    CONTINUE\nEND-IF",
        "EXEC CICS GET CONTAINER('C') INTO(A) END-EXEC",
    ],
)
def test_cobol_near_misses_are_not_mutation(statement):
    assert _cobol_paragraph(statement).get("mutation", 0) == 0


@needs_ts
def test_cobol_nested_statements_each_count_as_mutation():
    assert _cobol_paragraph("IF A = 1\n    MOVE 2 TO B\n    ADD 1 TO A\nEND-IF")["mutation"] == 2


def test_jcl_set_is_one_mutation_per_statement_within_a_step():
    oracle = fo.get_oracle("jcl")
    jcl = (
        "//J JOB\n// SET Z=0\n//S1 EXEC PGM=IEFBR14\n// SET A=1,B=2\n//X1 SET C=3\n//* SET D=4\n//DD1 DD DSN=SET.DATA\n"
    )
    step = next(v for (name, _), v in oracle.index(jcl).items() if name == "S1")
    assert oracle.count(step)[0]["mutation"] == 2


# #11125: `pointers` and `immutability_locks` for COBOL, and the `pointers` rule the reading exposed.
_POINTERS = LANGUAGE_DEFINITIONS["cobol"]["rules"]["pointers"]


def _paragraph(body: str) -> dict:
    """#11125: the COBOL reader's counts for one paragraph."""
    oracle = fo.get_oracle("cobol")
    src = COBOL_HEAD + "       A-PARA.\n" + "".join(f"           {line}\n" for line in body.splitlines())
    para = next((v for (name, _line), v in oracle.index(src).items() if name == "A-PARA"), None)
    assert para is not None, "the paragraph was not indexed"
    return oracle.count(para)[0]


@pytest.mark.parametrize(
    "body",
    [
        "SET P TO ADDRESS OF X.",
        "SET ADDRESS OF X TO P.",
        "SET P TO ENTRY 'SUB1'.",
        "EXEC CICS ADDRESS COMMAREA(P) END-EXEC.",
        "IF ADDRESS OF X = NULL CONTINUE END-IF.",
        "CALL 'SUB' USING BY VALUE ADDRESS OF X.",
        "EVALUATE TRUE WHEN ADDRESS OF X = NULL CONTINUE END-EVALUATE.",
    ],
)
def test_cobol_address_statements_are_read_and_counted_by_the_rule(body):
    assert _paragraph(body)["pointers"] >= 1
    assert _POINTERS.search(body)


@pytest.mark.parametrize(
    "body",
    [
        "STRING A DELIMITED BY SIZE INTO B WITH POINTER WS-I END-STRING.",
        "STRING A DELIMITED BY SIZE INTO B POINTER WS-I END-STRING.",
        "UNSTRING A INTO B WITH POINTER WS-I END-UNSTRING.",
        "MOVE WS-POINTER TO X.",
        "MOVE CUST-ADDRESS OF CUSTREC TO Y.",
        "SET WS-POINTER TO NULL.",
        "MOVE 'ADDRESS OF THE CUSTOMER' TO Y.",
    ],
)
def test_cobol_positions_names_null_and_prose_are_not_read(body):
    assert _paragraph(body)["pointers"] == 0


@pytest.mark.parametrize(
    "line",
    [
        "01 P USAGE POINTER.",
        "01 P USAGE IS POINTER VALUE NULL.",
        "01 P POINTER.",
        "05 P POINTER-32 SYNC.",
        "05 P USAGE POINTER SYNCHRONIZED.",
        "05 P USAGE IS POINTER TO T.",
        "05 P USAGE POINTER OCCURS 4 TIMES.",
        "01 F FUNCTION-POINTER.",
        "01 Q PROCEDURE-POINTER VALUE NULL.",
        "03 COMM-PCB-POINTER          POINTER.",
    ],
)
def test_cobol_rule_counts_every_pointer_declaration_form(line):
    assert len(_POINTERS.findall(line)) == 1


@pytest.mark.parametrize(
    "line",
    [
        "STRING A INTO B WITH POINTER WS-I",
        "UNSTRING A INTO B POINTER I",
        "WITH POINTER WS-PTR.",
        "MOVE WS-POINTER TO X",
        "SET COMM-PCB-POINTER TO NULL.",
        "MOVE CUST-ADDRESS OF REC TO Y",
        "MOVE POINTER-X TO Y",
        "05 X PIC X(4) VALUE 'POINTER'.",
    ],
)
def test_cobol_rule_ignores_positions_names_and_quoted_words(line):
    assert not _POINTERS.search(line)


def test_cobol_has_no_paragraph_level_lock():
    assert _paragraph("MOVE 'NUMERIC CONSTANT SUBSCRIPT' TO X.")["freeze"] == 0


def test_cobol_pointer_rule_is_linear():
    assert_scales_linearly(lambda n: _POINTERS.findall("SET A B C " * n), 20000, 80000)


# `pointers` for Fortran, Nim, Zig, Ada and Swift, and the rules the reading corrected (#11125)
_PTR_LANGS = (
    "fortran",
    "nim",
    "zig",
    "ada",
    "swift",
    "dart",
    "haskell",
    "ocaml",
    "julia",
    "powershell",
    "r",
    "python",
    "java",
    "kotlin",
    "ruby",
)
_PTR_RULES = {lang: LANGUAGE_DEFINITIONS[lang]["rules"]["pointers"] for lang in _PTR_LANGS}
_PTR_WRAP = {
    "fortran": "subroutine f(p, t)\n {}\nend subroutine f\n",
    "nim": "proc f(a: int) =\n  {}\n",
    "zig": "fn f(a: u8) void {{\n  {}\n}}\n",
    "ada": "package body P is\n procedure f is\n {}\n end f;\nend P;\n",
    "swift": "func f() {{\n  {}\n}}\n",
    "dart": "void f() {{\n  {}\n}}\n",
    "haskell": "import Foreign\nf p = do\n  {}\n",
    "ocaml": "open Ctypes\nlet f p =\n  {}\n",
    "julia": "function f(p)\n  {}\nend\n",
    "powershell": "function f($p) {{\n  {}\n}}\n",
    "r": "f <- function(p) {{\n  {}\n}}\n",
    "python": "import ctypes\nfrom ctypes import *\ndef f(p, x, lib):\n    {}\n",
    "java": "class C {{\n  void f(long p) {{\n  {}\n  }}\n}}\n",
    "kotlin": "fun f(p: Long) {{\n  {}\n}}\n",
    "ruby": "def f(p)\n  {}\nend\n",
}

_PTR_SITES = {
    "python": [
        "PI = POINTER(c_int)",
        "q = ctypes.POINTER(ctypes.c_int)",
        "q = ctypes.pointer(x)",
        "lib.g(byref(x))",
        "lib.g(ctypes.byref(x))",
        "a = addressof(x)",
        "a = ctypes.c_void_p(p)",
        "s = c_char_p(p)",
        "w = c_wchar_p(p)",
        "v = T.from_address(p)",
        "s = string_at(p, 4)",
        "s = ctypes.wstring_at(p)",
        "ctypes.memmove(p, x, 4)",
        "ctypes.memset(p, 0, 4)",
        "cb = CFUNCTYPE(None)",
        "q = x.ctypes.data",
        "q = x.ctypes.data_as(PI)",
        "q = ffi.addressof(x)",
        "q = ffi.from_buffer(x)",
        "s = ffi.string(p)",
        "s = self._ffi.buffer(p, 4)",
    ],
    "java": [
        "MemorySegment s = arena.allocate(8);",
        "MemoryAddress a = s.address();",
        "AddressLayout l = null;",
        "SymbolLookup lk = Linker.nativeLinker().defaultLookup();",
        "var h = linker.downcallHandle(FunctionDescriptor.of(ValueLayout.ADDRESS));",
        "var l = java.lang.foreign.ValueLayout.ADDRESS_UNALIGNED;",
        "ValueLayout.OfAddress l = null;",
        "long a = unsafe.getAddress(p);",
        "UNSAFE.putAddress(p, 0L);",
        "long a = Unsafe.getUnsafe().getAddress(p);",
    ],
    "kotlin": [
        "val q: CPointer<IntVar>? = null",
        "val q: COpaquePointer? = null",
        "val q: CPointed? = null",
        "val q: CPointer<CFunction<() -> Unit>>? = null",
        "val q: CValuesRef<IntVar>? = null",
        "val q = alloc<CPointerVar<ByteVar>>()",
        "val q: CPointerVarOf<CPointer<ByteVar>>? = null",
        "val q = alloc<COpaquePointerVar>()",
        "val q: CArrayPointer<ByteVar>? = null",
        "val q: NativePtr = x",
        "val q = p.toCPointer<ByteVar>()",
        "val cb = staticCFunction(::g)",
        "val q = s.ptr",
        "val q = s?.ptr",
        "val v = q.pointed",
        "val q = pinned.addressOf(0)",
        "val s: MemorySegment = arena.allocate(8)",
        "var a: MemoryAddress? = null",
        "var l: AddressLayout? = null",
        "val lk: SymbolLookup? = null",
        "val l = ValueLayout.ADDRESS",
        "val l = java.lang.foreign.ValueLayout.ADDRESS_UNALIGNED",
        "var l: ValueLayout.OfAddress? = null",
        "val a = unsafe.getAddress(p)",
        "UNSAFE.putAddress(p, 0L)",
        "val a = Unsafe.getUnsafe().getAddress(p)",
    ],
    "ruby": [
        "q = FFI::Pointer.new(:int, p)",
        "q = ::FFI::Pointer::NULL",
        "q = FFI::AutoPointer.new(p, release)",
        "cb = FFI::Function.new(:void, []) { }",
        "q = Fiddle::Pointer[p]",
        "h = Fiddle::Function.new(p, [], 0)",
        "t = Fiddle::TYPE_VOIDP",
        "attach_function :g, [:pointer, :int], :int",
        "attach_function :g, [:int], :pointer",
        "layout :next, :pointer",
        "typedef :pointer, :handle",
        "v = p.read_pointer",
        "p.write_pointer(q)",
        "v = p.get_pointer(0)",
        "p.put_array_of_pointer(0, qs)",
    ],
    "fortran": [
        "integer, pointer :: q",
        "pointer :: p",
        "q => t",
        "node%next => head",
        "list(i)%p => t(1:n)",
        "if (flag) q => null()",
        "10 q => t",
        "type(c_ptr) :: h",
        "type ( c_funptr ), value :: h",
        "h = c_loc(t)",
        "h = c_funloc(cb)",
        "call c_f_pointer(h, q)",
        "call c_f_procpointer(h, q)",
    ],
    "nim": [
        "var p: ptr int",
        "let q = addr a",
        "let q = unsafeAddr a",
        "var r: pointer",
        "var s: cstring",
        "let v = node[]",
        "node[] = 1",
        "let v = a.next[]",
    ],
    "zig": [
        "var p: *u8 = undefined;",
        "var p: *const u8 = undefined;",
        "var p: ?**Node = null;",
        "var p: *@This() = undefined;",
        "var p: [*]u8 = undefined;",
        "var p: [*:0]const u8 = undefined;",
        "var p: ?[*c]u8 = null;",
        "const q = &a;",
        "const v = p.*;",
        "for (&items) |*it| {}",
        "for (xs, ys) |x, *y| {}",
        "if (opt) |*v| {}",
    ],
    # a declaration, then a statement, each in the declarative part or a `begin` block
    "ada": [
        "type P is access Integer; begin null;",
        "type P is access all Integer; begin null;",
        "type P is access constant Integer; begin null;",
        "type P is not null access procedure (X : Integer); begin null;",
        "Q : access Integer; begin null;",
        "procedure g (X : not null access Integer); begin null;",
        "function g return access Integer; begin null;",
        "begin Q := X'Access;",
        "begin Q := X'Unchecked_Access;",
        "begin Q := X'Unrestricted_Access;",
        "begin A := X'Address;",
        "A : System.Address; begin null;",
        "begin W.all := 1;",
        "begin V.all (3) := 0;",
    ],
    "swift": [
        "var p: UnsafePointer<Int>",
        "var p: UnsafeMutablePointer<Int>",
        "var p: UnsafeRawPointer",
        "var p: UnsafeMutableRawBufferPointer",
        "var p: Swift.UnsafeRawBufferPointer",
        "var p: AutoreleasingUnsafeMutablePointer<Int>",
        "var p: OpaquePointer",
        "var p: CVaListPointer",
        "var p: Unmanaged<A>",
        "let p = UnsafeMutablePointer<Int>(q)",
        "let v = p.pointee",
        "let v = b.baseAddress",
        "p.withMemoryRebound(to: Int.self) { $0 }",
        "let q = r.bindMemory(to: Int.self, capacity: 1)",
        "let q = r.assumingMemoryBound(to: Int.self)",
        "withUnsafePointer(to: &x) { $0 }",
        "Swift.withUnsafeMutablePointer(to: &x) { $0 }",
        "a.withUnsafeMutableBytes { $0 }",
        "s.withCString { $0 }",
        "s.withUTF8 { $0 }",
        "a.withContiguousStorageIfAvailable { $0 }",
    ],
    "dart": [
        "Pointer<Int32> p;",
        "ffi.Pointer<ffi.Int8> p;",
        "Pointer<NativeFunction<Void Function()>> cb;",
        "final p = Pointer.fromAddress(0);",
        "IntPtr h;",
        "final q = nullptr;",
        "final a = Native.addressOf(x);",
    ],
    "haskell": [
        "x <- peek p",
        "poke p 1",
        "Foreign.peek p",
        "let q = p `plusPtr` 4",
        "withForeignPtr fp $ \\q -> pure ()",
        "v <- peekByteOff p 2",
        "let z = nullPtr",
        "let r = (undefined :: Ptr Word8)",
    ],
    "ocaml": [
        "Ctypes.allocate Ctypes.int 1",
        "Ctypes.addr p",
        "let v = !@ p in v",
        "p <-@ 2",
        "let q = p +@ 1 in q",
        "from_voidp int p",
        "Ctypes.CArray.start p",
        "(p : int Ctypes.ptr)",
    ],
    "julia": [
        "q = Ptr{Cvoid}(0)",
        "s = convert(Cstring, x)",
        "w = Cwstring",
        "q = pointer(a)",
        "q = Base.pointer(a, 2)",
        "q = pointer.(as)",
        "q = pointer_from_objref(x)",
        "x = unsafe_pointer_to_objref(p)",
        "v = unsafe_load(p, 2)",
        "unsafe_store!(p, v)",
        "a = unsafe_wrap(Array, p, n)",
        "s = unsafe_string(p)",
    ],
    "powershell": [
        "$h = [IntPtr]::Zero",
        "$h = [System.IntPtr]::Zero",
        "$h = [uintptr]$x",
        "[IntPtr[]]$handles = @()",
        "[System.Runtime.InteropServices.Marshal]::ReadInt32($p)",
        "[Marshal]::WriteByte($p, 0, 1)",
        "$s = [Runtime.InteropServices.Marshal]::PtrToStringUni($p)",
        "[Marshal]::PtrToStructure($p, [type]'S')",
        "[Marshal]::StructureToPtr($s, $p, $false)",
        "[Marshal]::Copy($p, $bytes, 0, 4)",
    ],
    "r": ["if (is(x, externalptr)) 1", "y <- new(externalptr)"],
}

_PTR_LOOKALIKES = {
    "python": [
        "pointer = 1",
        "p = make_pointer(x)",
        "x = 1  # the pointer to the next node",
        "s = 'raw pointer'",
        "n = id(x)",
        "import ctypes",
        "n = ctypes.sizeof(x)",
        "buf = ctypes.create_string_buffer(4)",
        "h = ffi.new('int *')",
        "data = x.data",
        "s = obj.string(p)",
    ],
    "java": [
        "MemoryLayout l = null;",
        "var l = ValueLayout.JAVA_INT;",
        "int v = unsafe.getInt(obj, off);",
        "var a = request.getAddress();",
        "var a = person.putAddress(home);",
        "int pointer = 0;",
    ],
    "kotlin": [
        "val q: CValue<Point>? = null",
        "val q = alloc<IntVar>()",
        "memScoped { g() }",
        "val l = ValueLayout.JAVA_INT",
        "var l: MemoryLayout? = null",
        "val v = unsafe.getInt(obj, off)",
        "val a = request.getAddress()",
        "val a = user.addressOf",
        "val a = addressOf(user)",
        "val ptr = 1",
        "val n = ptr + 1",
        "val s = x.pointedness",
    ],
    "ruby": [
        "q = FFI::MemoryPointer.new(:pointer, 4)",
        "c = { cursor: :pointer }",
        "respond_to?(:pointer)",
        "v = o.pointer",
        "p.read_int",
        "v = read_pointer_count",
        "pointer = 1",
        "n = FFI::Struct.size",
    ],
    "fortran": [
        "use m, only: a => b",
        "procedure :: close => lib_close",
        "generic :: assignment(=) => copy",
        "associate (x => y)\n end associate",
        "select type (x => y)\n end select",
        "select type(x=>y)\n end select",
        "use, intrinsic :: iso_fortran_env, only: stdin => input_unit, &\n stdout => output_unit",
        "if (a >= b) x = 1",
        "integer :: stack_pointer_size",
        "type(string_t) :: s",
    ],
    "nim": [
        "type Foo = ref object",
        "proc g(e: ref Exception) = discard",
        "var s: seq[int] = @[]",
        "var t = []",
        "let v = a[1]",
        "proc `[]`(x: Foo, i: int): int = 0",
        "let addrs = 1",
    ],
    "zig": [
        "const c = a * b;",
        "const c = a ** 3;",
        "c *= 2;",
        "c *%= 2;",
        "const c = a *| b;",
        "const c = a & b;",
        "c &= b;",
        "if (x and y) {}",
        "for (items) |it| {}",
    ],
    "ada": [
        "use all type Ada.Strings.Unbounded.String_Access; begin null;",
        "B : Boolean := (for all I in A'Range => A (I) = 0); begin null;",
        "B : Integer := All_Items; begin null;",
        "Access_Count : Integer; begin null;",
        "begin Address := 1;",
        "begin N := X'Length;",
    ],
    "swift": [
        "g(&x)",
        "swap(&a, &b)",
        "let v = a & b",
        "await withUnsafeContinuation { $0 }",
        "await withUnsafeThrowingContinuation { $0 }",
        "withUnsafeCurrentTask { $0 }",
        "func withUnsafeBytes() {}",
        "let pointee = 1",
        "var managedPointerCount = 0",
    ],
    "dart": [
        "// an opaque background\n  g();",
        "paint(opaque: false);",
        "final opaque = 1;",
        "final e = PointerEvent();",
    ],
    "haskell": ["W.peek ws", "let pointer = 1", "peeks p"],
    "ocaml": [
        "let n = ref 0 in n",
        "Obj.magic p",
        "Ctypes.int",
        "let f = int @-> returning int in f",
    ],
    "julia": [
        "r = Ref(1)",
        "c = Ref{Cint}(0)",
        "x = Ref{Any}[]",
        "n = unsafe_trunc(Int, y)",
        "n = pointer_count(t)",
        "n = sizeof(Int)",
        "pointer = 1",
        "i = unsafe_getindex(a, 1)",
    ],
    "powershell": [
        "[int]::TryParse($s, [ref]$n)",
        "$m = [ref]$value",
        "$b = [Marshal]::SizeOf($s)",
        "$p = [Marshal]::AllocHGlobal(4)",
        "[Marshal]::FreeHGlobal($p)",
        "[Marshal]::ReleaseComObject($o)",
        "$pointer = 1",
    ],
    "r": [
        "z <- .Call(C_sum, x)",
        "z <- .External(C_fn, x)",
        "z <- .C('f', x)",
        "z <- .Fortran('f', x)",
        "my.externalptr <- 1",
        "n <- externalptr_count",
        "switch(typeof(x), externalptr = 1)",
    ],
}


def _pointer_count(lang, statement):
    pack = pytest.importorskip("tree_sitter_language_pack")
    if lang == "zig":
        # Older packs ship another Zig grammar (`Decl`, `VarDecl`), which this reading does not model. CI pins the new one.
        root = pack.get_parser("zig").parse(b"fn f() void {}\n").root_node
        if root.children[0].type == "Decl":
            pytest.skip("this tree-sitter-language-pack ships the older Zig grammar")
    source = _PTR_WRAP[lang].format(statement)
    oracle = fo.get_oracle(lang)
    fn = next(node for (name, _), node in oracle.index(source).items() if name == "f")
    return oracle.count(fn)[0].get("pointer", 0)


@pytest.mark.parametrize("lang", _PTR_LANGS)
def test_the_pointer_family_is_registered(lang):
    pytest.importorskip("tree_sitter_language_pack")
    assert "state_pointers" in {f.column for f in fo.get_oracle(lang).families}


@pytest.mark.parametrize(("lang", "statement"), [(lang, s) for lang in _PTR_LANGS for s in _PTR_SITES[lang]])
def test_pointer_oracle_and_rule_see_every_form(lang, statement):
    assert _pointer_count(lang, statement), "oracle"
    assert _PTR_RULES[lang].search(f"  {statement}"), "rule"


@pytest.mark.parametrize(("lang", "statement"), [(lang, s) for lang in _PTR_LANGS for s in _PTR_LOOKALIKES[lang]])
def test_pointer_oracle_and_rule_refuse_every_lookalike(lang, statement):
    assert not _pointer_count(lang, statement), "oracle"
    assert not _PTR_RULES[lang].search(f"  {statement}"), "rule"


@pytest.mark.parametrize("statement", ['String s = "MemorySegment";', "// a MemorySegment lives off heap\n  g();"])
def test_java_pointer_reader_ignores_strings_and_comments(statement):
    # the engine strips both before its rules run, so only the reader is asked
    assert not _pointer_count("java", statement)


@pytest.mark.parametrize(
    ("header", "statement", "sites"),
    [
        ("import ctypes as ct", "q = ct.POINTER(ct.c_int)", 1),
        ("import ctypes as ct", "q = ct.pointer(x)", 1),
        ("from ctypes import pointer as ptr", "q = ptr(x)", 1),
        ("from ctypes import c_void_p as vp", "a = vp(p)", 1),
        ("from mylib import pointer", "q = pointer(x)", 0),
        ("from .ctypes import byref", "lib.g(byref(x))", 0),
        ("def pointer(x):\n    return x", "q = pointer(x)", 0),
    ],
)
def test_python_pointer_reader_follows_the_import_binding(header, statement, sites):
    pytest.importorskip("tree_sitter_language_pack")
    oracle = fo.get_oracle("python")
    index = oracle.index(f"{header}\n\ndef f(p, x, lib):\n    {statement}\n")
    fn = next(node for (name, _), node in index.items() if name == "f")
    assert oracle.count(fn)[0].get("pointer", 0) == sites


@pytest.mark.parametrize(
    ("lang", "unit"),
    [
        ("fortran", "a("),
        ("fortran", "a%b"),
        ("fortran", "; x "),
        ("fortran", "if (a"),
        ("nim", "a["),
        ("zig", " *"),
        ("zig", "[*:a"),
        ("ada", "'Unchecked_"),
        ("ada", "System."),
        ("swift", "withUnsafeMutable"),
        ("swift", ".with"),
        ("julia", "pointer"),
        ("julia", "unsafe_load."),
        ("powershell", "[System."),
        ("powershell", "Marshal]::Read"),
        ("r", "externalptr."),
        ("python", "ctypes."),
        ("python", "affi."),
        ("python", "byref "),
        ("java", "unsafe()."),
        ("java", "ValueLayout."),
        ("kotlin", "unsafe()."),
        ("kotlin", ".addressOf "),
        ("ruby", "FFI::"),
        ("ruby", ", "),
        ("ruby", ".read_array_of_"),
    ],
)
def test_the_pointer_rule_is_linear(lang, unit):
    assert_scales_linearly(lambda n: _PTR_RULES[lang].findall(unit * (n // len(unit))), 40_000, 320_000)


# #11125: the `pointers` parser cells for Scala, F# and Crystal. The oracle reads the parse, not the rule.
_SFC_WRAP = {
    "scala": "def f(a: Int) = {{\n  {}\n}}\n",
    "fsharp": "let f (a: int) =\n    {}\n    a\n",
    "crystal": "def f(a)\n  {}\nend\n",
}

# (statement, sites it holds)
_SFC_SITES = {
    "scala": [
        ("val p: Ptr[Int] = q", 1),
        ("val p: Ptr[Ptr[Byte]] = q", 2),
        ("val s: CString = q", 1),
        ("val s: CVoidPtr = q", 1),
        ("val g: CFuncPtr1[Int, Unit] = q", 1),
        ("val g = CFuncPtr.fromScalaFunction(h)", 1),
        ("val p = x.toPtr", 1),
        ("val s = fromCString(p)", 1),
        ("val s = toCString(x)", 1),
        ("val s = fromCWideString(p, c)", 1),
        ("val v = !ptr", 1),
        ("!ptr.x = 1", 1),
        ("val e = ptr.isEmpty", 1),
    ],
    "fsharp": [
        ("let p : nativeptr<int> = q", 1),
        ("let x = NativePtr.read p", 1),
        ("let n = nativeint 3", 1),
        ("let n = unativeint 3", 1),
        ("let v : voidptr = q", 1),
        ("let z = IntPtr.Zero", 1),
        ("let u = UIntPtr.Zero", 1),
        ("use p = fixed arr", 1),
        ("let x = &&y", 1),
        ("let h = g (&&y)", 1),
        ("let h = Marshal.ReadInt32(p)", 1),
        ("Marshal.Copy(p, arr, 0, 4)", 1),
        ("let h = System.Runtime.InteropServices.Marshal.PtrToStringAnsi(p)", 1),
    ],
    "crystal": [
        ("x = pointerof(y)", 1),
        ("x = y.to_unsafe", 1),
        ("x = Pointer(Int32).null", 1),
        ("x = y.as(Int32*)", 1),
        ("x = y.as(UInt8**)", 1),
        ("x = sizeof(LibC::Char*)", 1),
    ],
}

# no raw address: a safe or managed reference, a layout or size type, an allocation, a product, a longer name, a string
_SFC_LOOKALIKES = {
    "scala": [
        "val s: CStruct2[Int, Int] = q",
        "val p = stackalloc()",
        "val x = PtrLike(1)",
        "val x = myptr.isEmpty",
        "val x = aptr + 1",
    ],
    "fsharp": [
        "let x : byref<int> = y",
        "let x : inref<int> = y",
        "let x : outref<int> = y",
        "let b = a && y",
        "let b = a &&y",
        "let n = Marshal.SizeOf<int>()",
        "let h = Marshal.AllocHGlobal(4)",
        "let h = MyMarshal.Copy(p)",
        "let fixedSize = 1",
    ],
    "crystal": [
        "x = A * B",
        "x = C**2",
        "x = a*b",
        "g(*args)",
        "g(**opts)",
        "x = Pointer(Int32).malloc(1)",
        "x = Pointer.malloc(2)",
        "x = PointerLike.new",
    ],
}

_SFC_LANGS = sorted(_SFC_SITES)


def _sfc_rule(lang: str):
    return LANGUAGE_DEFINITIONS[lang]["rules"]["pointers"]


def _sfc_count(lang: str, statement: str) -> int:
    pytest.importorskip("tree_sitter_language_pack")
    oracle = fo.get_oracle(lang)
    assert oracle is not None
    ((_, fn),) = oracle.index(_SFC_WRAP[lang].format(statement)).items()
    return oracle.count(fn)[0].get("pointer", 0)


@pytest.mark.parametrize(("lang", "statement", "n"), [(lang, s, n) for lang in _SFC_LANGS for s, n in _SFC_SITES[lang]])
def test_sfc_pointer_rule_and_reader_count_a_site(lang: str, statement: str, n: int) -> None:
    assert len(_sfc_rule(lang).findall(statement)) == n
    assert _sfc_count(lang, statement) == n


@pytest.mark.parametrize(("lang", "statement"), [(lang, s) for lang in _SFC_LANGS for s in _SFC_LOOKALIKES[lang]])
def test_sfc_pointer_rule_and_reader_skip_a_lookalike(lang: str, statement: str) -> None:
    assert not _sfc_rule(lang).search(statement)
    assert _sfc_count(lang, statement) == 0


@pytest.mark.parametrize("lang", _SFC_LANGS)
def test_sfc_pointer_several_sites_add_up_and_a_plain_function_holds_none(lang: str) -> None:
    statements = [s for s, _ in _SFC_SITES[lang][:2]]
    assert _sfc_count(lang, "\n  ".join(statements) if lang != "fsharp" else "\n    ".join(statements)) == sum(
        n for _, n in _SFC_SITES[lang][:2]
    )
    assert _sfc_count(lang, "println(1)" if lang != "fsharp" else 'printfn "%d" a') == 0


def test_sfc_pointer_fsharp_reads_a_member_method() -> None:
    pytest.importorskip("tree_sitter_language_pack")
    oracle = fo.get_oracle("fsharp")
    index = oracle.index("type T() =\n    member this.M(p: nativeint) = IntPtr p\n")
    ((key, fn),) = index.items()
    assert key == ("M", 2)
    assert oracle.count(fn)[0].get("pointer", 0) == 2
