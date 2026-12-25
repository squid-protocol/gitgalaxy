# ruff: noqa: S101
"""#11122: the per-file `func_start` parser oracle -- what counts as opening a named function, and how it is swept."""

import sqlite3
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parents[1]))
sys.path.insert(0, str(TOOLS))
pytest.importorskip("tree_sitter_language_pack")
import family_oracle_declarations as fod  # noqa: E402
import family_oracle_sweep as sweep  # noqa: E402

# (language, source, functions). Each zero row is an exclusion the reading states.
CASES = [
    *[
        (
            d,
            "CREATE FUNCTION f(a int) RETURNS int AS $$ select 1 $$ LANGUAGE sql;\nCREATE TRIGGER t BEFORE INSERT ON a FOR EACH ROW EXECUTE FUNCTION f();\n",
            2,
        )
        for d in fod.SQL_DIALECTS
    ],
    *[(d, "CREATE VIEW v AS SELECT 1;\nCREATE INDEX i ON a(x);\n", 0) for d in fod.SQL_DIALECTS],
    (
        "ada",
        (
            "package body P is\n procedure Q (A : Integer) is begin null; end Q;\n"
            " function F return Integer is begin return 1; end F;\n"
            " function G (X : Integer) return Boolean is (X > 0);\nend P;\n"
        ),
        3,
    ),
    (
        "ada",
        (
            "package P is\n procedure Q (A : Integer);\n function F return Integer;\n procedure Z is abstract;\n"
            " procedure Y is null;\n function I is new Gen (Integer);\n generic procedure H;\nend P;\n"
        ),
        0,
    ),
    ("matlab", "function y = top(a)\n  y = a;\nend\nfunction z = h(a)\n  z = a;\nend\n", 2),
    (
        "matlab",
        "classdef A\n  methods (Abstract)\n    q(obj)\n  end\n  methods\n    function f(o)\n    end\n  end\nend\n",
        1,
    ),
    ("matlab", "x = @(a) a + 1;\ny = x(2);\n% function g()\n", 0),
    (
        "nim",
        "proc f(a: int): int = a\nfunc g(): int = 1\nmethod m(o: int) = discard\niterator it(): int = yield 1\n",
        4,
    ),
    ("nim", "template t(x: untyped) = x\nmacro mm(x: untyped) = x\nconverter cv(x: int): string = $x\n", 3),
    ("nim", "proc fwd(a: int): int\nproc q*(a: int) {.importc.}\nlet l = proc (x: int) = discard\n", 0),
    ("tcl", "proc foo {a b} { return 1 }\nproc bar {} {}\n", 2),
    ("tcl", "set x [proc_not 1]\n", 0),
    (
        "scheme",
        "(define (f x) x)\n(define g (lambda (y) (define (h) 1) y))\n(define v 3)\n; (define (c) 1)\n#| (define (d) 1) |#\n(define-record-type point (mk x) p? (x px))\n(define-record-type (pt) (mk) p?)\n(define k (let loop () 1))\n",
        3,
    ),  # a procedure define, a lambda-bound define and an internal define; a value define and comments are not
    ("scheme", "(define v 3)\n(define k (let loop () 1))\n(display (define-x 1))\n", 0),
    ("python", "def a(): pass\nasync def b(): pass\nclass C:\n    def m(self):\n        def n(): ...\n", 4),
    ("python", "f = lambda x: x\n# def g():\ns = 'def h():'\nf(1)\n", 0),
    ("c", "int f(void) { return 0; }\nstatic char *g(int a) { return 0; }", 2),
    ("c", 'int f(void); int (*p)(int); typedef void (*cb)(int); /* int g(void) {} */ char *s = "int h() {}";', 0),
    ("cpp", "struct S { S() : x(1) {} ~S() {} bool operator==(const S&) const { return true; } int x; };", 3),
    ("cpp", "int &S::get() { return x; } template <class T> T id(T t) { return t; }", 2),
    ("cpp", "struct S { S() = default; S(int) = delete; virtual void h() = 0; void g(); };", 0),
    ("cpp", "auto v = [](int a) { return a; };", 0),
    ("java", "class A { A() {} void f() {} static <T> T g(T t) { return t; } } record R(int a) { R {} }", 4),
    ("java", "abstract class A { abstract void f(); Runnable r = () -> {}; } interface I { void g(); }", 0),
    ("csharp", "class A { A() {} ~A() {} int F() => 1; void G() { void L() {} L(); } }", 5),
    (
        "csharp",
        "class A { public static A operator +(A a, A b) => a; public static implicit operator int(A a) => 1; }",
        2,
    ),
    ("csharp", "abstract class A { abstract void F(); extern void G(); partial void H(); Func<int> i = () => 1; }", 0),
    ("javascript", "function f() {} function* g() {} class Q { m() {} get x() { return 1 } #p = () => {} }", 5),
    ("javascript", "const a = () => 1; let b = async function () {}; o = { k: function () {} }; a.c = () => {};", 4),
    ("javascript", "x(function named() {});", 1),
    (
        "javascript",
        "[1].map((v) => v); (function () {})(); export default function () {}; const s = 'function z() {}';",
        0,
    ),
    ("typescript", "function o(a: any) {} class A { constructor(a?: any) {} f = (x: number): number => x }", 3),
    ("typescript", "declare function d(): void; function o(a: string): void; type F = () => void;", 0),
    ("typescript", "interface I { m(): void } abstract class A { abstract f(): void; constructor(); }", 0),
    ("go", "package p\nfunc a() {}\nfunc (t T) b() {}\nfunc G[K any](k K) {}", 3),
    ("go", "package p\nfunc asm()\ntype F func(int)\ntype I interface{ M() }\nvar v = func() {}", 0),
    ("kotlin", "fun a() = 1\nfun b() { }\nclass C { constructor(x: Int) : this() { p() }\n fun m() {} }", 4),
    ("kotlin", "interface I { fun a() }\nclass C { constructor() : this(1)\n val f = { x: Int -> x }\n init { } }", 0),
    ("rust", "fn a() {} impl S { pub async fn b(&self) {} } trait T { fn c(&self) {} }", 3),
    ("rust", 'trait T { fn a(&self); } extern "C" { fn b(); } type F = fn(u8); fn_like!(); ', 0),
    ("php", "<?php function a() {} class C { function b() {} public function __construct() {} }", 3),
    ("php", "<?php abstract class A { abstract function f(); } interface I { function g(); } $c = function () {};", 0),
    ("swift", "class A { init() {} func f() {} deinit {} }\nextension A { func h() {} }\nfunc top() {}", 5),
    ("swift", "protocol P { func g() }\nlet c = { (a: Int) in a }", 0),
    ("ruby", "class A\n def f; end\n def self.g\n 1\n end\nend\ndef top = 1", 3),
    ("ruby", "x = lambda { 1 }\ny = proc { 2 }\n# def z; end\ns = 'def w; end'", 0),
    ("scala", "class A { def f = 1 }\ndef top() = {}", 2),
    ("scala", "trait T { def g: Int }\nabstract class B { def h(x: Int): Int }\nval f = (x: Int) => x", 0),
    (
        "dart",
        (
            "class A { A.n() {} factory A.f() => A.n(); void f() {} int get x => 1; set y(int v) {} "
            "bool operator ==(Object o) => true; }\nvoid top() {}"
        ),
        7,
    ),
    ("dart", "class A { A(); void g(); }\nabstract class B { int h(); }\nvoid ext();\nvar c = () {};", 0),
    ("objective-c", "@implementation A\n- (void)f {}\n+ (int)g { return 1; }\n@end\nvoid h(void) {}", 3),
    ("objective-c", "@interface A\n- (void)f;\n@end\nvoid h(void);\nvoid (^blk)(void) = ^{};", 0),
    (
        "solidity",
        "contract C { constructor() {} function f() public {} modifier m() { _; } }\nfunction free() pure {}",
        4,
    ),
    ("solidity", "interface I { function g() external; }\ncontract A { function h() public virtual; }", 0),
    ("powershell", "function g { }\nfilter f { }\nclass A { [void] F() {} A() {} }", 4),
    ("powershell", "$s = { 1 }\n# function z {}\n$t = 'function w {}'", 0),
    ("julia", "function f() end\nfunction Base.show(io) end\ng(x) = 1", 3),
    ("julia", "y = g(2)\nz = x -> x + 1\nA[1] = 2", 0),
    ("haskell", "f :: Int -> Int\nf 0 = 1\nf n = n\nv = 2", 2),
    ("haskell", "data T = A\nclass C a where\n  m :: a", 0),
    # #11122: a nested value binding (`let`/`where` with no patterns, not a lambda) is not a function; a top-level
    # declaration, an equation with patterns and a lambda binding are
    (
        "haskell",
        (
            "module M where\nf x = let lhs = 1\n          g y = y\n      in g x\nh = \\x -> x\nk = \\case\n  1 -> 2\n"
            "main = do\n  let v = 3\n  print v\n  where w = 4\n        q a = a\n"
        ),
        6,
    ),
    ("elixir", "defmodule A do\n  def f(x), do: x\n  defp g(x) do x end\nend", 2),
    ("elixir", "def h(x)\nf(1)", 0),
    ("zig", "pub fn f(a: u8) void {}\nconst T = struct { fn m() void {} };", 2),
    ("zig", "extern fn g() void;\nconst h = fn () void;", 0),
    ("ocaml", "let f x = x\nlet g = fun x -> x\nlet rec h a = h a and k = function _ -> 1", 4),
    ("ocaml", "let v = 1\ntype t = A", 0),
    ("fsharp", "let f a = a\ntype C() =\n  member x.F() = 1", 2),
    ("fsharp", "let v = 1", 0),
    ("erlang", "f(1) -> 1;\nf(2) -> 2.\ng() -> ok.", 3),
    ("erlang", "-module(m).\n-spec f() -> ok.", 0),
    ("perl", "sub a { 1 }\nmethod m { 2 }", 2),
    ("perl", "sub fwd;\nmy $f = sub { 2 };", 0),
    ("apex", "public class A { A() {} void f() {} }", 2),
    ("apex", "abstract class A { abstract void g(); } interface I { void h(); }", 0),
    ("crystal", "class A\n  def f(x); end\n  def self.g; end\nend", 2),
    ("crystal", "class A\n  abstract def g\n  macro m\n  end\nend\nx = ->(a : Int32) { a }", 0),
    (
        "fortran",
        "module m\ncontains\n subroutine s(x)\n end subroutine\n integer function f(x)\n end function\nend module m",
        2,
    ),
    ("fortran", "module m\n interface\n  subroutine ext(x)\n  end subroutine\n end interface\nend module m", 0),
    ("fortran", "program main\n implicit none\n print *, 1\nend program main", 1),  # #11125: a main program
    ("r", "f <- function(x) x\ng = function(y) { y }", 2),
    ("r", "lapply(1:3, function(i) i)\n# h <- function() 1", 0),
    ("shell", "f() { :; }\nfunction g { :; }\nfunction h() { :; }", 3),
    ("shell", "# k() { :; }\necho 'function z() { :; }'", 0),
    ("lua", "function a() end\nlocal function b() end\nfunction t.m() end", 3),
    ("lua", "local f = function() end\n-- function g() end\nlocal s = 'function h() end'", 0),
]


@pytest.mark.parametrize(("lang", "source", "want"), CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
def test_the_parser_counts_named_functions_with_a_body(lang, source, want):
    assert fod.count_declarations(source, lang, family=fod.FUNC_FAMILY) == want


def test_every_language_has_a_counted_and_an_excluded_case():
    assert {c[0] for c in CASES if c[2]} == {c[0] for c in CASES if not c[2]} == set(fod.FUNC_LANGUAGES)
    assert set(fod.FUNC_NODE_TYPES) | {"python"} == set(fod.FUNC_LANGUAGES)
    assert set(fod.NODE_TYPES) | {"python"} == set(fod.LANGUAGES)


def test_the_cell_reads_the_func_start_column_per_file(tmp_path):
    (tmp_path / "a.py").write_text("def a(): pass\ndef b(): pass\n", encoding="utf-8")
    db = tmp_path / "x_master.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE file_data (file_path TEXT, language TEXT, struct_func_start INTEGER)")
    con.execute("INSERT INTO file_data VALUES ('a.py', 'python', 4)")
    con.commit()
    con.close()
    result = fod.score(db, tmp_path, "python", fod.FUNC_FAMILY)
    (row,) = result["families"]
    assert (row["rule"], row["family"]) == ("func_start", "struct_func_start")
    assert (row["recall"], row["precision"], row["status"]) == (1.0, 0.5, "over-counts")
    assert result["unit"] == "declarations"


@pytest.mark.parametrize("family", [None, *fod.FAMILIES])
def test_the_sweep_runs_the_asked_declaration_families(tmp_path, monkeypatch, family):
    monkeypatch.setattr(sweep.fo, "score", lambda *_a: {"matched": 0, "unmatched": 0, "families": []})
    monkeypatch.setattr(
        sweep.declarations,
        "score",
        lambda *_a, family: {"matched": 0, "unmatched": 0, "families": [], "rule": family},
    )
    results = sweep.sweep(tmp_path / "db", tmp_path, None, family)
    scored = {key: r["rule"] for key, r in results.items() if "rule" in r}
    wanted = [family] if family else list(fod.FAMILIES)
    assert scored == {f"{lang} {name}": name for name in wanted for lang in fod.languages(name)}


_SQL_ROUTINES = (
    "CREATE FUNCTION f(a int) RETURNS int AS $$ select 1 $$ LANGUAGE sql;\nCREATE OR REPLACE FUNCTION g() RETURNS int LANGUAGE sql AS 'select 1';\n"
    "CREATE PROCEDURE p() BEGIN SELECT 1; END;\n"
    "CREATE TRIGGER t BEFORE INSERT ON a FOR EACH ROW EXECUTE FUNCTION f();\n"
)
_SQL_NOT_ROUTINES = "CREATE VIEW v AS SELECT 1;\nCREATE INDEX i ON a(x);\nCREATE TABLE a (x int);\nSELECT f(1);\n"


@pytest.mark.parametrize("lang", fod.SQL_DIALECTS)
def test_sql_dialects_read_stored_routines_only(lang):
    """A function, a procedure and a trigger count; a view, an index and a call do not (#11125). A procedure body the
    grammar cannot finish (an `ERROR` node) still counts once."""
    assert fod.count_declarations(_SQL_ROUTINES, lang, family=fod.FUNC_FAMILY) == 4
    assert fod.count_declarations(_SQL_NOT_ROUTINES, lang, family=fod.FUNC_FAMILY) == 0


def test_groovy_has_no_func_oracle():
    """Groovy's pack grammar parses only generic commands: a method is not a node of its own."""
    assert "groovy" not in fod.FUNC_LANGUAGES


def test_stated_absences_have_no_func_oracle():
    """HCL, CSS, Dockerfile, Makefile and Batch have no function declaration node (#11125)."""
    for lang in ("hcl", "css", "dockerfile", "makefile", "batch"):
        assert lang not in fod.FUNC_LANGUAGES
    assert set(fod.SQL_DIALECTS) <= set(fod.FUNC_LANGUAGES)
    assert {"csd", "rexx", "pli"} <= set(fod.languages(fod.FUNC_FAMILY))
    for lang in ("yaml", "html"):  # a mapping key or an element is not a declaration (#11125)
        assert lang not in fod.languages(fod.FUNC_FAMILY)


def test_csharp_file_the_grammar_cannot_read_is_unmeasurable(tmp_path):
    """A C# file with a grammar error is unmatched, not scored: the parser undercounts it (#11122). A clean file and
    another language are unaffected."""
    broken = "class A { void F() { } }\nclass B { void G( { } }\n"
    clean = "class A { void F() { } }\n"
    assert fod.grammar_cannot_read(broken, "csharp", "a.cs")
    assert not fod.grammar_cannot_read(clean, "csharp", "a.cs")
    assert not fod.grammar_cannot_read(broken, "java", "a.java")
    src = tmp_path / "src"
    src.mkdir()
    (src / "ok.cs").write_text(clean)
    (src / "bad.cs").write_text(broken)
    db = tmp_path / "scan.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE file_data (file_path TEXT, language TEXT, struct_func_start INT)")
    con.executemany("INSERT INTO file_data VALUES (?, 'csharp', ?)", [("ok.cs", 1), ("bad.cs", 9)])
    con.commit()
    con.close()
    out = fod.score(db, src, "csharp", fod.FUNC_FAMILY)
    assert (out["matched"], out["unmatched"]) == (1, 1)
    assert out["families"][0]["precision"] == 1.0


@pytest.mark.parametrize(
    ("lang", "name", "broken", "clean"),
    [
        (
            "objective-c",
            "a.m",
            "@implementation A\n- (void)f {\n}\n- (void)g:( {\n}\n@end\n",
            "@implementation A\n- (void)f {\n}\n@end\n",
        ),
        ("javascript", "a.js", "function f() {}\nfunction g( {}\n", "function f() {}\n"),
    ],
)
def test_objective_c_and_javascript_files_the_grammar_cannot_read_are_unmeasurable(tmp_path, lang, name, broken, clean):
    """Objective-C and JavaScript join C#: a file the grammar stops at is unmatched, not scored (#11122)."""
    assert fod.grammar_cannot_read(broken, lang, name)
    assert not fod.grammar_cannot_read(clean, lang, name)
    src = tmp_path / "src"
    src.mkdir()
    (src / ("ok" + name[1:])).write_text(clean)
    (src / ("bad" + name[1:])).write_text(broken)
    db = tmp_path / "scan.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE file_data (file_path TEXT, language TEXT, struct_func_start INT)")
    con.executemany("INSERT INTO file_data VALUES (?, ?, ?)", [("ok" + name[1:], lang, 1), ("bad" + name[1:], lang, 9)])
    con.commit()
    con.close()
    out = fod.score(db, src, lang, fod.FUNC_FAMILY)
    assert (out["matched"], out["unmatched"]) == (1, 1)
    assert out["families"][0]["precision"] == 1.0
