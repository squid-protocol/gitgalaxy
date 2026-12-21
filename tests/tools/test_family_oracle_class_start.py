# ruff: noqa: S101
"""#11122: the per-file `class_start` parser oracle -- what counts as a named type declaration, and how a file scores."""

import json
import sqlite3
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parents[1]))
sys.path.insert(0, str(TOOLS))
pytest.importorskip("tree_sitter_language_pack")
import family_oracle as fo  # noqa: E402
import family_oracle_declarations as fod  # noqa: E402
import family_oracle_sweep as sweep  # noqa: E402
import family_validity_chart as fvc  # noqa: E402


def _pack_older_than(major, minor):
    from importlib.metadata import version

    have = tuple(int(x) for x in version("tree-sitter-language-pack").split(".")[:2])
    return have < (major, minor)


# (language, source, declarations). Each zero row is an exclusion the reading states.
CASES = [
    *[(d, "CREATE TABLE a (x int);\nCREATE VIEW v AS SELECT 1;\n", 2) for d in fod.SQL_DIALECTS],
    *[(d, "CREATE INDEX i ON a(x);\nALTER TABLE a ADD y int;\n", 0) for d in fod.SQL_DIALECTS],
    (
        "ada",
        (
            "package P is\n type A is abstract tagged limited record x: Integer; end record;\n"
            " type D is new A with record y: Integer; end record;\n type I is interface;\n"
            " type J is interface and I;\n type T is tagged private;\n type U is new A with private;\nend P;\n"
        ),
        6,
    ),
    (
        "ada",
        (
            "package P is\n type R is record x: Integer; end record;\n type E is (A, B);\n type N is new Integer;\n"
            " type K is range 1 .. 9;\n task type Tk;\nend P;\n"
        ),
        0,
    ),
    ("matlab", "classdef A < handle\n  methods\n    function f(o)\n    end\n  end\nend\n", 1),
    ("matlab", "function y = top(a)\n  y = a;\nend\n", 0),
    (
        "nim",
        "type\n  Foo = object\n    x: int\n  Bar* = ref object of Foo\n  Color = enum red, green\n  T = tuple[a: int]\n",
        4,
    ),
    ("nim", "type\n  Alias = int\n  Seq = seq[int]\nproc f() = discard\n", 0),
    ("c", "struct A { int x; };", 1),
    ("c", "union U { int a; }; enum E { X };", 2),
    ("c", "typedef struct { int a; } Name; typedef enum { Y } Kind;", 2),
    ("c", "typedef struct Tag { int a; } Name;", 1),
    ("c", "void f(void) { struct Local { int a; } l; }", 1),
    ("c", "struct F;", 0),
    ("c", "struct F x; struct F *g(struct F y);", 0),
    ("c", "struct { int b; } v;", 0),
    ("c", "typedef struct F Alias;", 0),
    ("c", '/* struct C { int a; }; */ const char *s = "struct S { };";', 0),
    ("cpp", "class G { class Inner {}; };", 2),
    ("cpp", "enum class E { A }; struct S {}; union U { int a; };", 3),
    ("cpp", "template <> struct Trait<int> {};", 1),
    ("cpp", "class F; friend class G;", 0),
    ("java", "class A { enum C { X } record R(int a) {} interface I {} } @interface N {}", 5),
    ("java", "class A { Object o = new Object() {}; A field; }", 1),
    ("csharp", "class B {} struct V {} interface I {} enum E { A }", 4),
    ("csharp", "record R(int a); record struct S(int a); record class T(int a);", 3),
    ("csharp", "delegate void D();", 0),
    ("javascript", "class A {} const x = class B {};", 2),
    ("javascript", "const y = class {}; const s = 'class Z {}'; // class Y {}", 0),
    ("typescript", "abstract class A {} interface I {} declare class D {}", 3),
    ("typescript", "enum E { A } const enum F { B } const x = class B {};", 3),
    ("typescript", "type T = { a: number }; const y = class {}; let v: T;", 0),
    ("kotlin", "class A\ninterface I\nenum class E { X }\nobject O\ndata class D(val a: Int)\nsealed class S", 6),
    ("kotlin", "class B { companion object }", 2),
    ("kotlin", "val x = object : I {}\ntypealias N = String", 0),
    ("rust", "struct A; enum B { X } union C { a: u8 } trait D {} fn f() { struct L; }", 5),
    ("rust", "impl A {} type T = u8; fn g(a: A) {}", 0),
    ("php", "<?php class A {} interface B {} trait C {} enum D { case X; }", 4),
    ("php", "<?php $x = new class {}; $n = A::class;", 0),
    ("go", "package p\ntype A struct{}\ntype B interface{}\ntype (\n E struct{}\n F[T any] struct{}\n)", 4),
    ("go", "package p\nfunc f() {\n type L struct{}\n _ = L{}\n}", 1),
    ("go", "package p\ntype C int\ntype D = struct{}\nvar v struct{ a int }", 0),
    ("swift", "class A {}\nstruct S {}\nenum E {}\nactor X {}\nprotocol P {}", 5),
    ("swift", "extension A { func h() {} }\ntypealias T = Int\nlet v = A()", 0),
    ("ruby", "class A\n class B; end\nend\nmodule M; end", 3),
    ("ruby", "class << self; end\nx = Class.new\nS = Struct.new(:a)\n# class Z; end", 0),
    ("scala", "class A\nobject O\ntrait T\nenum E { case X }\ncase class C(a: Int)", 5),
    ("scala", "type T = Int\nval o = new A {}\ndef f() = 1", 0),
    ("dart", "class A {}\nabstract class B {}\nenum E { x }\nmixin M {}", 4),
    ("dart", "extension X on A {}\ntypedef F = void Function();\nvar a = A();", 0),
    ("objective-c", "@interface A : NSObject\n@end\n@protocol P\n@end\nstruct S { int a; };\nenum E { X };", 4),
    (
        "objective-c",
        "@interface A (Cat)\n@end\n@class B;\n@protocol Q;\n@implementation C\n@end\nstruct F;\nenum G x;",
        0,
    ),
    ("objective-c", "@interface A ()\n@end\n@interface B : NSObject\n@end", 1),
    ("solidity", "contract C {}\ninterface I {}\nlibrary L {}\nstruct S { uint a; }\nenum E { A }", 5),
    ("solidity", "contract D { function f() public {} }\nusing L for uint;\nerror Bad();", 1),
    ("powershell", "class A { [int] $x }\nenum E { X }", 2),
    ("powershell", "function g { }\n$s = { 1 }\n# class Z {}", 0),
    ("julia", "struct S end\nmutable struct M end\nabstract type T end\nprimitive type P 8 end", 4),
    ("julia", "module X end\nconst A = Int\nfunction f() end", 0),
    ("haskell", "data T = A\nnewtype N = N Int\nclass C a where\n  m :: a\ntype S = Int", 4),
    ("haskell", "instance C T where\n  m = A\n-- data Z = Z", 0),
    ("elixir", "defmodule A do\nend\ndefprotocol P do\nend\ndefimpl P, for: A do\nend", 3),
    ("elixir", 'def f(x), do: x\nIO.puts("defmodule A")', 0),
    ("zig", "const A = struct { x: u8 };\nconst E = enum { a };\nconst U = union { b: u8 };", 3),
    ("zig", "const n = 5;\nconst T = u8;\nfn f() void {}", 0),
    (
        "ocaml",
        "module M = struct end\nmodule type S = sig end\ntype t = A and u = B\nexception E\nclass c = object end",
        6,
    ),
    ("ocaml", "let f x = x\nlet v = 1", 0),
    ("fsharp", "namespace N\nmodule M =\n  type R = { a: int }\n  type U = | A | B\n  exception E of string", 5),
    ("fsharp", "let f a = a\nlet v = 1", 0),
    ("erlang", "-module(m).\n-behaviour(gen_server).\n-record(r, {a}).", 3),
    ("erlang", "-export([f/0]).\nf() -> ok.", 0),
    ("perl", "package Foo;\nclass Bar { method m { 1 } }", 2),
    ("perl", "sub a { 1 }\nmy $f = sub { 2 };", 0),
    ("apex", "public class A { } interface I { void h(); } enum E { X }", 3),
    ("apex", "public class A { Integer f; void g() { Integer c; } }", 1),
    ("crystal", "class A\nend\nstruct S; end\nmodule M; end\nenum E\n  X\nend", 4),
    ("crystal", "x = A.new\ndef top; end\n# class C; end", 0),
    ("fortran", "module m\n type :: t\n  integer :: a\n end type t\nend module m", 2),
    ("fortran", "program p\nend program\ninterface\n subroutine s()\n end subroutine\nend interface", 0),
    ("r", 'setClass("A", representation(x = "numeric"))\nB <- R6Class("B")\nC <- R6::R6Class("C")', 3),
    ("r", 'setClass(nm)\nx <- function() 1\n# setClass("Z")', 0),
    (
        "scheme",
        "(define (f x) x)\n(define g (lambda (y) (define (h) 1) y))\n(define v 3)\n; (define (c) 1)\n#| (define (d) 1) |#\n(define-record-type point (mk x) p? (x px))\n(define-record-type (pt) (mk) p?)\n(define k (let loop () 1))\n",
        2,
    ),  # a record type, named plain or as a `(name ...)` list; a define, a comment and a block comment are not
    (
        "tcl",
        "oo::class create Foo {\n method bar {} {}\n}\nsnit::type Bar {}\nitcl::class Baz {}\noo::class destroy Foo\n# oo::class create X\nproc p {} {}\n",
        3,
    ),  # oo::class create, snit::type and itcl::class; `oo::class destroy`, a comment and a proc are not
    ("python", "class A:\n    class B: pass\ndef f():\n    class C: pass\n", 3),
    ("python", "x = 'class Z:'\n# class Y:\nT = type('T', (), {})\n", 0),
]


@pytest.mark.parametrize(("lang", "source", "want"), CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
def test_the_parser_counts_named_type_declarations(lang, source, want):
    if lang == "haskell" and _pack_older_than(1, 21):
        pytest.skip("the haskell grammar of tree-sitter-language-pack < 1.21 reads `type S = Int` differently")
    assert fod.count_declarations(source, lang) == want


def test_a_tsx_file_is_read_with_the_tsx_grammar():
    assert (
        fod.count_declarations("class A { r() { return <div>x</div>; } }\ninterface P {}", "typescript", "a.tsx") == 2
    )


def test_lua_has_a_func_start_reading_but_no_class_start_one():
    assert "lua" in fod.FUNC_LANGUAGES
    assert "lua" not in fod.LANGUAGES
    assert fod.languages("class_start") == fod.LANGUAGES + fod.mainframe.LANGUAGES
    assert fod.languages("func_start") == fod.FUNC_LANGUAGES + fod.mainframe.LANGUAGES


def test_every_language_of_the_slice_is_covered_and_swept():
    assert {c[0] for c in CASES} == set(fod.LANGUAGES)
    assert set(fod.LANGUAGES) <= set(sweep.languages()) | set(fod.EXTRA_PARSERS)


def _db(tmp_path, rows):
    db = tmp_path / "x_master.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE file_data (file_path TEXT, language TEXT, struct_class_start INTEGER)")
    con.executemany("INSERT INTO file_data VALUES (?, ?, ?)", rows)
    con.commit()
    con.close()
    return db


def _sources(tmp_path, files):
    src = tmp_path / "src"
    src.mkdir()
    for name, text in files.items():
        (src / name).write_text(text, encoding="utf-8")
    return src


def test_a_file_scores_the_smaller_of_the_two_counts(tmp_path):
    src = _sources(tmp_path, {"a.py": "class A: pass\nclass B: pass\nclass C: pass\n", "b.py": "x = 1\n"})
    result = fod.score(_db(tmp_path, [("a.py", "python", 1), ("b.py", "python", 2)]), src, "python")
    (row,) = result["families"]
    assert (row["oracle_functions"], row["family_functions"]) == (3, 3)
    assert (row["recall"], row["precision"], row["status"]) == (
        0.333,
        0.333,
        "both",
    )  # the totals agreeing is not a pass
    assert (result["matched"], result["unit"]) == (2, "declarations")


def test_other_languages_extensions_and_unreadable_files_are_left_out(tmp_path):
    src = _sources(tmp_path, {"a.py": "class A: pass\n", "bad.py": "print 'py2'\n", "a.c": "struct S { int a; };"})
    rows = [
        ("a.py", "python", 1),
        ("bad.py", "python", 4),
        ("gone.py", "python", 4),
        ("a.c", "c", 1),
        ("a.c", "python", 9),
    ]
    result = fod.score(_db(tmp_path, rows), src, "python")
    assert (result["matched"], result["unmatched"]) == (1, 2)
    assert result["families"][0]["family_functions"] == 1


@pytest.mark.parametrize(
    ("source", "engine", "status"),
    [("x = 1\n", 0, "no-instances"), ("x = 1\n", 2, "over-counts"), ("class A: pass\n", 0, "dead")],
)
def test_the_status_of_an_empty_side(tmp_path, source, engine, status):
    src = _sources(tmp_path, {"a.py": source})
    result = fod.score(_db(tmp_path, [("a.py", "python", engine)]), src, "python")
    assert result["families"][0]["status"] == status


def test_only_the_class_start_cell_is_written_and_it_names_its_unit(tmp_path):
    src = _sources(tmp_path, {"a.py": "class A: pass\n"})
    baseline = tmp_path / "b.json"
    other = {"recall": 1.0}
    baseline.write_text(json.dumps({"schema": 1, "cells": {"python": {"branch": other}}}), encoding="utf-8")
    result = fod.score(_db(tmp_path, [("a.py", "python", 1)]), src, "python")
    assert fo.update_baseline(baseline, result, "corpus", pinned=True) == 1
    cells = json.loads(baseline.read_text(encoding="utf-8"))["cells"]["python"]
    assert cells["branch"] == other
    assert cells["class_start"]["unit"] == "declarations"


def test_the_family_filter_scores_no_per_function_family(tmp_path, monkeypatch):
    monkeypatch.setattr(fo, "score", lambda *_a, **_k: pytest.fail("per-function scorer ran"))
    results = sweep.sweep(_db(tmp_path, []), tmp_path, None, "class_start")
    assert set(results) == {f"{lang} class_start" for lang in fod.languages("class_start")}


@pytest.mark.parametrize(("extra", "noun"), [({}, "functions"), ({"unit": "declarations"}, "declarations")])
def test_the_cell_card_names_what_was_counted(extra, noun):
    families, _, _ = fvc.engine_grid()
    fam = next(f for f in families if f.key == fod.FAMILY)
    cell = {
        "recall": 1.0,
        "precision": 1.0,
        "n_oracle": 3,
        "n_family": 3,
        "corpus": "c",
        "pinned": True,
        "status": "ok",
        **extra,
    }
    _, card = fvc._cell_card("go", fam, "scored", cell, None, None)
    rows = dict(card.rows)
    assert rows["Parser sample"].startswith(f"3 {noun} the parser saw")
    assert rows["Caution"].startswith(f"under {fvc.SMALL_N} parser {noun}")


def test_swift_extension_is_no_declaration_for_rule_or_oracle_and_ruby_singleton_is_still_open():
    """Swift `extension X` reopens a type (contract C5, #11122): neither the rule nor the oracle counts it.
    Ruby's `class << self` is still an open reading (rule counts it, oracle does not): update
    docs/family_oracle_readings.md if either side changes."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    swift = LANGUAGE_DEFINITIONS["swift"]["rules"]["class_start"]
    ruby = LANGUAGE_DEFINITIONS["ruby"]["rules"]["class_start"]
    assert not swift.search("extension Array {\n}")
    assert swift.search("struct Array {\n}")
    assert ruby.search("  class << self\n")
    assert fod.count_declarations("extension Array { func h() {} }", "swift") == 0
    assert fod.count_declarations("class << self\nend\n", "ruby") == 0


_SQL_TYPES = (
    "CREATE TABLE a (x int);\nCREATE VIEW v AS SELECT 1;\nCREATE MATERIALIZED VIEW mv AS SELECT 1;\n"
    "CREATE TYPE mood AS ENUM ('a');\nCREATE TABLE b AS SELECT 1;\n"
)
_SQL_NOT_TYPES = "CREATE INDEX i ON a(x);\nALTER TABLE a ADD COLUMN y int;\nINSERT INTO a VALUES (1);\nSELECT 1;\n"


@pytest.mark.parametrize("lang", fod.SQL_DIALECTS)
def test_sql_dialects_read_tables_views_and_types(lang):
    """The three dialects share one reading (#11125): a table, a view and a `CREATE TYPE`; not an index or an ALTER."""
    assert fod.count_declarations(_SQL_TYPES, lang) == 5
    assert fod.count_declarations(_SQL_NOT_TYPES, lang) == 0
    assert fod.exts(lang)[0] == ".sql"


def test_groovy_has_no_class_oracle():
    """Groovy's pack grammar parses only generic commands (a class is a `command`): no reading is possible (#11125)."""
    assert "groovy" not in fod.LANGUAGES
    assert {"scheme", "tcl"} <= set(fod.LANGUAGES)


def test_stated_absences_have_no_class_oracle():
    """HCL, CSS, Dockerfile, Makefile and Batch have a rule but no grammar node that declares a type (#11125)."""
    for lang in ("hcl", "css", "dockerfile", "makefile", "batch"):
        assert lang not in fod.LANGUAGES
