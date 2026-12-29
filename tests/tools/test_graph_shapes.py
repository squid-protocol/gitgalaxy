"""The graph shape catalog (#3641 step 4): the per-PR grid gate, the runner's format and status rules, the miner."""

import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import graph_shape_coverage as gsc  # noqa: E402
import graph_shape_miner as miner  # noqa: E402
import graph_shapes as gs  # noqa: E402

LANGS = sorted(gs.LANG_CODES)
# Read by a tree-sitter grammar: the head-token cross-checks parse with it (JCL is lexical, tested in its own file).
PARSED = [x for x in LANGS if x not in miner.GRAMMARLESS]
RECORDED = [x for x in PARSED if x not in miner.UNPINNED]  # the languages the committed mining report has a section for
CALLLESS = {
    "css",
    "dockerfile",
    "hcl",
    "html",
    "markdown",
    "yaml",
}  # the engine reads no calls in these languages, so only imports have decoys
IMPORTLESS = {"hlo", "mlir"}  # self-contained IR text that loads no file, so only calls have decoys
TAGGED = [
    lang for lang in LANGS if lang in miner.TAGS_QUERIES
]  # Scheme has no tags.scm; C's tags.scm names definitions only
CATALOGS = {lang: gs.load_catalog(lang) for lang in LANGS}


# Cases per scan, and per test. A batch is ONE test: the Smoke suite deals single tests out to up to 24 processes (6 parts,
# 4 xdist workers each), so a test per case with a cached scan per batch re-scanned the same batch in every process that
# drew one of its cases (1,162 scans for 216 batches, 60% of the suite's test seconds, measured 2026-12-28). Most of a scan
# is start-up; a whole catalog in one scan passed the 15 s per-test limit.
BATCH = 20
BATCHES = [(lang, CATALOGS[lang][i : i + BATCH]) for lang in LANGS for i in range(0, len(CATALOGS[lang]), BATCH)]


@pytest.mark.parametrize("lang, cases", BATCHES, ids=[f"{lang}-{c[0]['id']}..{c[-1]['id']}" for lang, c in BATCHES])
def test_shapes(lang, cases):
    edges = gs.scan_catalog(lang, only=[c["id"] for c in cases])
    verdicts = [(c, gs.verdict(c, edges[c["id"]])) for c in cases]
    moved = [f"{c['id']} ({c['title']}): {why}" for c, why in verdicts if why is not None]
    assert not moved, "\n".join([*moved, "See tests/graph_shapes/README.md."])


def test_the_batches_hold_every_case_once():
    assert [c["id"] for _, cases in BATCHES for c in cases] == [c["id"] for lang in LANGS for c in CATALOGS[lang]]


# ------------------------------------------------------------------------------------------------ the catalog


@pytest.mark.parametrize("lang", LANGS)
def test_every_decoy_kind_guards_both_edge_kinds(lang):
    guarded = {(c["kind"], c["decoy"]) for c in CATALOGS[lang] if c.get("decoy")}
    kinds = ("import",) if lang in CALLLESS else ("call",) if lang in IMPORTLESS else tuple(gs.KINDS)
    assert guarded == {(kind, decoy) for kind in kinds for decoy in gs.DECOYS}


def _entry(**changes):
    case = {
        "id": "IMP-PY-900",
        "kind": "import",
        "title": "t",
        "shape": "import:module",
        "status": "supported",
        "files": {"app.py": "import a\n"},
        "expect": ["app.py -> a.py"],
    }
    case.update(changes)
    return {k: v for k, v in case.items() if v is not None}


def test_a_well_formed_entry_has_no_errors():
    assert gs.case_errors(_entry(), "python") == []


@pytest.mark.parametrize(
    "changes, complaint",
    [
        ({"id": "CALL-PY-900"}, "id must be IMP-PY-NNN"),
        ({"kind": "inherit"}, "kind must be one of"),
        ({"title": ""}, "title is required"),
        ({"shape": None}, "shape"),
        ({"decoy": "nope"}, "decoy must be one of"),
        ({"files": {"../escape.py": ""}}, "must stay inside the case"),
        ({"files": {}}, "files is required"),
        ({"expect": None}, "expect must be a list"),
        ({"status": "broken"}, "status must be one of"),
        ({"observed": []}, "takes no `observed`"),
        ({"status": "gap", "observed": []}, "gap needs `issue`"),
        ({"status": "gap", "issue": 3641}, "needs `observed`"),
        ({"status": "gap", "issue": 3641, "observed": ["app.py -> a.py"]}, "is `supported`"),
        ({"status": "out-of-contract", "observed": []}, "needs `why`"),
        ({"status": "truth-bug"}, "needs `why`"),
        ({"surprise": 1}, "unknown key"),
    ],
)
def test_a_malformed_entry_is_rejected(changes, complaint):
    assert any(complaint in e for e in gs.case_errors(_entry(**changes), "python"))


def test_duplicate_ids_are_rejected(tmp_path):
    one = (
        '[[case]]\nid = "IMP-PY-900"\nkind = "import"\ntitle = "t"\nshape = "import:module"\n'
        'status = "supported"\nexpect = []\n[case.files]\n"app.py" = ""\n'
    )
    path = tmp_path / "catalog.toml"
    path.write_text(one + one, encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate id"):
        gs.load_catalog("python", path)


# ------------------------------------------------------------------------------------------------ status rules

WANT, OTHER = ["app.py -> a.py"], ["app.py -> b.py"]


@pytest.mark.parametrize("status", ["supported", "truth-bug"])
def test_a_status_that_pins_expect(status):
    case = _entry(status=status, why="w")
    assert gs.verdict(case, WANT) is None
    assert "engine drew" in gs.verdict(case, OTHER)
    assert gs.verdict(case, []) is not None


@pytest.mark.parametrize("status", ["gap", "out-of-contract"])
def test_a_status_that_pins_observed(status):
    case = _entry(status=status, issue=3641, why="w", observed=[])
    assert gs.verdict(case, []) is None
    assert "set status = 'supported'" in gs.verdict(case, WANT)
    assert "pinned" in gs.verdict(case, OTHER)


def test_the_grid_counts_moved_cases():
    cases = [_entry(), _entry(id="IMP-PY-901", decoy="string")]
    text, failed = gs.render(cases, {"IMP-PY-900": WANT, "IMP-PY-901": []})
    assert failed == 1
    assert "FAIL IMP-PY-901" in text
    assert "2 supported; 1 moved" in text


# ------------------------------------------------------------------------------------------------ the miner


def test_miner_keys_are_structure_not_names():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"from .. import thing as other\n"
        b"import a.b\n"
        b"@app.route('/x')\n"
        b"def f(self):\n"
        b"    self.go()\n"
        b"    return [g(x) for x in range(3)]\n"
    )
    shapes = {s.key: s.family for s in miner.python_shapes(source)}
    assert shapes["import:from-parent+alias+bare"] == "relative-path"
    assert shapes["import:module+dotted"] == "dotted-module"
    assert shapes["decorator:attribute+call"] == "receiver-qualified-call"
    assert shapes["call:self"] == "self-receiver-call"
    assert shapes["call:name+in-comprehension"] == "bare-name-call"


def test_javascript_keys_cover_loads_calls_and_jsx():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"export * as ns from '../a';\n"
        b"const { b } = require('pkg');\n"
        b"async function f(x) {\n"
        b"  await import(`./c`);\n"
        b"  x?.go(...x);\n"
        b"  return <View on={g()} />;\n"
        b"}\n"
    )
    shapes = {s.key: s.family for s in miner.javascript_shapes(source)}
    assert shapes["import:reexport+namespace+parent"] == "relative-path"
    assert "import:require+destructured+package" in shapes
    assert shapes["import:dynamic+await+in-function+template"] == "dynamic-import"
    assert "call:attribute+optional+spread" in shapes
    assert "jsx:name" in shapes
    assert "call:name+in-jsx" in shapes


def test_typescript_keys_fall_back_to_the_tsx_grammar_for_jsx():
    pytest.importorskip("tree_sitter_language_pack")
    source = b"import type { T } from './t';\nconst v = (x: T) => <View a={x!.go<T>()} />;\n"
    keys = {s.key for s in miner.typescript_shapes(source)}
    assert {"import:static+named+relative+type", "jsx:name"} <= keys
    assert any(k.startswith("call:attribute+") and "non-null" in k and "type-args" in k for k in keys)


def test_go_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'package p\nimport (\n\t"fmt"\n\tu "a/b"\n\t_ "c"\n)\nimport "C"\n'
        b"var v = f()\n"
        b"func g(xs ...int) {\n"
        b"\tfmt.Println(len(xs))\n\tu.F(xs...)\n\tgo f()\n\tdefer u.F()\n\tf().h()\n"
        b"\tfunc() { f() }()\n\tfs[0](1)\n\t(*T)(nil)\n}\n"
    )
    keys = [s.key for s in miner.go_shapes(source)]
    assert sorted(keys) == [
        "call:builtin+in-func",
        "call:chained+in-func",
        "call:indexed+in-func",
        "call:literal+in-func",
        "call:name",
        "call:name+in-func",
        "call:name+in-func+in-go",
        "call:name+in-literal",
        "call:other+in-func",
        "call:selector+in-defer+in-func",
        "call:selector+in-func",
        "call:selector+in-func+spread",
        "import:decl+alias+blank+grouped",
        "import:decl+cgo",
    ]
    assert not any(name in key for key in keys for name in ("fmt", "Println", "len", "fs"))


def test_java_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"package p;\nimport a.b.C;\nimport static a.b.C.m;\nimport a.b.*;\nimport static a.b.C.*;\n"
        b"class K<T> extends B {\n  static { f(); }\n  int x = f();\n  K() { super(1); }\n  K(int a) { this(2); }\n"
        b"  void m() {\n    f(); this.g(); super.h(); a.b.c(); a.b().c(); (x).y(); Util.<T>f();\n"
        b"    new Foo(1); new a.Foo<>(); Runnable r = () -> f();\n    run(\n      1);\n  }\n}\n"
    )
    keys = [s.key for s in miner.java_shapes(source)]
    assert sorted(keys) == [
        "call:chained+in-method",
        "call:name+in-field-init",
        "call:name+in-lambda",
        "call:name+in-method",
        "call:name+in-method+multiline",
        "call:name+in-static-init",
        "call:new+in-method",
        "call:new+in-method+type-args",
        "call:other+in-method",
        "call:selector+in-method",
        "call:selector+in-method",
        "call:selector+in-method+type-args",
        "call:super+in-method",
        "call:super-ctor+in-ctor",
        "call:this+in-method",
        "call:this-ctor+in-ctor",
        "import:decl",
        "import:decl+static",
        "import:decl+static+wildcard",
        "import:decl+wildcard",
    ]
    assert not any(name in key for key in keys for name in ("Util", "Foo", "run"))


def test_rust_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"use a::b::{c, d as e};\npub use a::*;\nuse crate::x;\nextern crate foo;\nmod m;\nmod inline { fn z() { q(); } }\n"
        b"fn f() {\n    g(); a::b(); Self::new(); x.y(); self.z(); x.y().z(); println!(1); std::println!(1);\n"
        b"    let _ = |a| h(a); s.c::<T>(); k::<T>(); v[0](1); run(\n      1);\n}\n"
    )
    keys = [s.key for s in miner.rust_shapes(source)]
    assert sorted(keys) == [
        "call:chained+in-fn",
        "call:macro+in-fn",
        "call:macro+in-fn+scoped",
        "call:name+in-closure",
        "call:name+in-fn",
        "call:name+in-fn",
        "call:name+in-fn+multiline",
        "call:name+in-fn+turbofish",
        "call:other+in-fn",
        "call:scoped+in-fn",
        "call:selector+in-fn",
        "call:selector+in-fn",
        "call:selector+in-fn+turbofish",
        "call:self+in-fn",
        "call:self-type+in-fn",
        "import:extern-crate",
        "import:mod",
        "import:use+alias+list",
        "import:use+crate",
        "import:use+pub+wildcard",
    ]
    assert not any(name in key for key in keys for name in ("println", "foo", "inline"))


def test_php_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"<?php\nuse a\\B;\nuse a\\{C, D as E};\nuse function a\\f;\nrequire_once __DIR__ . '/x.php';\ninclude 'y.php';\n"
        b"class K {\n  use T;\n  function m() {\n    f(); \\a\\f(); $a->b(); $a?->b(); $a->b()->c(); $this->d(); A::c(); self::e();\n"
        b"    parent::m(); new Foo(1); new \\a\\Foo; $f(1); (new X)->y(); run(\n      1);\n  }\n}\n"
    )
    keys = [s.key for s in miner.php_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:chained+in-method",
            "call:name+in-method",
            "call:name+in-method+multiline",
            "call:new+in-method",
            "call:new+in-method+qualified",
            "call:other+in-method",
            "call:other+in-method",
            "call:parent+in-method",
            "call:qualified+in-method",
            "call:scoped+in-method",
            "call:self+in-method",
            "call:selector+in-method",
            "call:selector+in-method",
            "call:selector+in-method+nullsafe",
            "call:this+in-method",
            "call:new+in-method",
            "import:include",
            "import:require-once+concat",
            "import:trait",
            "import:use",
            "import:use+alias+group",
            "import:use+function",
        ]
    )
    assert not any(name in key for key in keys for name in ("Foo", "run", "use_it"))


def test_scheme_keys_cover_imports_and_calls_outside_quoted_data():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"(define-library (a b)\n  (export f)\n  (import (scheme base) (only (x y) z) (prefix (p q) p:)))\n"
        b"(import (a b))\n(use-modules ((c d) #:select (e)))\n(define-module (m)\n  #:use-module (n o))\n"
        b'(load "x.scm")\n(include "y.scm")\n(load g)\n(require "z.scm")\n'
        b'(define (f x)\n  (g x) \'(h 1) #;(i 2) "(j)" ; (k)\n  (let loop ((n 1)) (loop n))\n  ((get 1) 2)\n'
        b"  (cond ((ok? x) (run\n    1)) (else (z))))\n(define w (lambda () (t)))\n(helper)\n"
    )
    keys = [s.key for s in miner.scheme_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:name",
            "call:name+in-define",
            "call:name+in-define",
            "call:name+in-define",
            "call:name+in-define",
            "call:name+in-define",
            "call:name+in-define+multiline",
            "call:name+in-lambda",
            "call:other+in-define",
            "import:define-module+use-module",
            "import:import",
            "import:import+multiple+only+prefix",
            "import:include",
            "import:load",
            "import:load+dynamic",
            "import:require",
            "import:use-modules+keyword",
        ]
    )
    assert not any(name in key for key in keys for name in ("helper", "loop", "scheme"))


def test_cpp_keys_cover_includes_qualified_template_and_selector_calls():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'#include <a>\n#include "b.hpp"\n#include MAC\n'
        b"int main() {\n  f(1); ns::g(); mk<int>(2); s.cb(); p->g(); p->t<int>(); h(1)(2); (*fp)(3); new W(1);\n"
        b"  auto l = [] { k(); };\n}\n"
    )
    keys = [s.key for s in miner.cpp_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "import:include-sys",
            "import:include-local",
            "import:include+dynamic",
            "call:name+in-fn",
            "call:qualified+in-fn",
            "call:name+in-fn+template",
            "call:selector+dot+in-fn",
            "call:selector+arrow+in-fn",
            "call:selector+arrow+in-fn+template",
            "call:chained+in-fn",
            "call:name+in-fn",
            "call:name+in-fn",
            "call:other+in-fn",
        ]
    )


def test_c_keys_cover_includes_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'#include <a.h>\n#include "b.h"\n#include MAC\n#define M(x) hidden(x)\n'
        b"int main(void) {\n  f(1); s.cb(); p->g(); h(1)(2); (*fp)(3); sizeof(int); run(\n    1);\n}\n"
    )
    keys = [s.key for s in miner.c_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:chained+in-fn",
            "call:name+in-fn",
            "call:name+in-fn",
            "call:name+in-fn+multiline",
            "call:other+in-fn",
            "call:selector+arrow+in-fn",
            "call:selector+dot+in-fn",
            "import:include+dynamic",
            "import:include-local",
            "import:include-sys",
        ]
    )
    assert not any(name in key for key in keys for name in ("hidden", "sizeof", "run"))


def test_glsl_keys_cover_includes_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'#version 450\n#include <a.glsl>\n#include "b.glsl"\n#define M(x) hidden(x)\n'
        b"void main() {\n  f(1.0); v.length(); a = float[2](1.0, 2.0); run(\n    1);\n}\n"
    )
    keys = [s.key for s in miner.glsl_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:name+in-fn",
            "call:name+in-fn+multiline",
            "call:other+in-fn",
            "call:selector+dot+in-fn",
            "import:include-local",
            "import:include-sys",
        ]
    )


def test_every_embedded_python_fixture_file_is_routed_to_embedded_python():
    """The suffix is python's: a fixture without a content marker would silently test the python profile."""
    from gitgalaxy.standards.language_lens import LanguageDetector
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    detector = LanguageDetector(LANGUAGE_DEFINITIONS, {})
    routed = {
        (case["id"], name): detector.focus(name, text)[0]
        for case in CATALOGS["embedded_python"]
        for name, text in case["files"].items()
    }
    assert {where: lang for where, lang in routed.items() if lang != "embedded_python"} == {}


def test_the_pool_mine_leaves_profile_routed_languages_out(tmp_path, monkeypatch):
    """By suffix, embedded_python would take every `.py` file of the pool and count it a second time."""
    pytest.importorskip("tree_sitter_language_pack")
    empty = {"files": 0, "repos": 0, "shapes": {}, "errors": 0, "crashed": 0}
    mined = []
    monkeypatch.setattr(gsc, "_mine_isolated", lambda lang, roots, work: mined.append(lang) or empty)
    gsc.mine(None, None, [], 1, tmp_path / "all.json", "n")
    assert "python" in mined and sorted(mined) == sorted(set(miner.EXTRACTORS) - miner.PROFILE_ROUTED)
    mined.clear()
    gsc.mine(None, None, ["embedded_python"], 1, tmp_path / "one.json", "n")
    assert mined == ["embedded_python"]


def test_csharp_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"using A.B; using static A.C; using D = A.E; global using F;\nclass K {\n  K() { g(); }\n  void m() {\n"
        b"    f(); f<int>(); a.b(); a?.b(); a.b().c(); this.d(); base.e(); new Foo(1); new A.Foo(); Foo x = new();\n"
        b"    run(\n      1);\n    using var r = new R();\n  }\n}\n"
    )
    keys = [s.key for s in miner.csharp_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:base+in-method",
            "call:chained+in-method",
            "call:name+in-ctor",
            "call:name+in-method",
            "call:name+in-method+multiline",
            "call:name+in-method+type-args",
            "call:new+in-method",
            "call:new+in-method",
            "call:new+in-method+qualified",
            "call:selector+in-method",
            "call:selector+in-method+nullsafe",
            "call:selector+in-method",
            "call:this+in-method",
            "import:using",
            "import:using+alias",
            "import:using+global",
            "import:using+static",
        ]
    )
    assert not any(name in key for key in keys for name in ("Foo", "run", "usingCount"))


def test_kotlin_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"import a.B\nimport a.*\nimport a.C as D\nclass K(val x: Int) : Base() {\n  constructor(y: Int) : this(y)\n"
        b"  init { g() }\n  fun m() {\n    f(); f<Int>(); a.b(); a?.b(); a.b().c(); this.d(); super.e(); Foo(1)\n"
        b"    run { 1 }\n    run(\n      1)\n  }\n}\n"
    )
    keys = [s.key for s in miner.kotlin_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:chained+in-method",
            "call:name+in-init",
            "call:name+in-method",
            "call:name+in-method",
            "call:name+in-method+multiline",
            "call:name+in-method+trailing-lambda",
            "call:name+in-method+type-args",
            "call:new",
            "call:selector+in-method",
            "call:selector+in-method",
            "call:selector+in-method+nullsafe",
            "call:super+in-method",
            "call:this+in-ctor",
            "call:this+in-method",
            "import:import",
            "import:import+alias",
            "import:import+wildcard",
        ]
    )
    assert not any(name in key for key in keys for name in ("Foo", "run", "importCount"))


def test_swift_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"import Foundation\nimport struct Mod.Thing\n@testable import Foo\nclass K: Base {\n  init(y: Int) { super.init(y); self.init() }\n"
        b"  func m() {\n    f()\n    a.b()\n    a?.b()\n    a.b().c()\n    self.d()\n    super.e()\n    Foo(1)\n    run { 1 }\n"
        b"    run(\n      1)\n    g<Int>()\n    a!.b()\n  }\n}\n"
    )
    keys = [s.key for s in miner.swift_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:chained+in-method",
            "call:generic+in-method",
            "call:name+in-method",
            "call:name+in-method",
            "call:name+in-method+multiline",
            "call:name+in-method+trailing-closure",
            "call:other+in-method",
            "call:self+in-init",
            "call:self+in-method",
            "call:selector+in-method",
            "call:selector+in-method",
            "call:selector+in-method+nullsafe",
            "call:super+in-init",
            "call:super+in-method",
            "import:import",
            "import:import+attribute",
            "import:import+kind",
        ]
    )
    assert not any(name in key for key in keys for name in ("Foo", "run", "importCount"))


def test_scala_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"import a.B\nimport a._\nimport a.{B, C => D}\nimport a.given\nimport a.B as E\n"
        b"class K extends Base {\n  def m(): Unit = {\n    f()\n    a.b()\n    this.d()\n    super.e()\n    new G(1)\n"
        b"    g[Int](1)\n    a plus 1\n    run { 1 }\n    run(\n      1)\n    a.b().c()\n    xs.map(x => foo(x))\n  }\n}\n"
    )
    keys = [s.key for s in miner.scala_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:chained+in-method",
            "call:infix+in-method",
            "call:name+in-lambda",
            "call:name+in-method",
            "call:name+in-method+multiline",
            "call:name+in-method+trailing-block",
            "call:name+in-method+type-args",
            "call:new+in-method",
            "call:selector+in-method",
            "call:selector+in-method",
            "call:selector+in-method",
            "call:super+in-method",
            "call:this+in-method",
            "import:import",
            "import:import+given",
            "import:import+rename",
            "import:import+rename+selectors",
            "import:import+wildcard",
        ]
    )
    assert not any(name in key for key in keys for name in ("Foo", "run", "importCount"))


def test_lua_keys_cover_loads_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'local a = require("a.b")\nlocal c = require "c"\ndofile("x.lua")\nloadfile("y.lua")\nrequire(name)\n'
        b'local function m(self)\n  f()\n  a.b()\n  a:b()\n  self:d()\n  a.b():c()\n  f{1}\n  f"s"\n  f(\n    1)\n'
        b"  xs.map(function() foo() end)\n  ;(g or h)()\nend\n"
    )
    keys = [s.key for s in miner.lua_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:chained+in-function",
            "call:method+in-function",
            "call:name",
            "call:name+in-closure",
            "call:name+in-function",
            "call:name+in-function+multiline",
            "call:name+in-function+string-arg",
            "call:name+in-function+table-arg",
            "call:other+in-function",
            "call:selector+in-function",
            "call:selector+in-function",
            "call:selector+in-function",
            "call:self+in-function",
            "import:dofile",
            "import:loadfile",
            "import:require+bare",
            "import:require+dotted",
        ]
    )
    assert not any(name in key for key in keys for name in ("foo", "x.lua", "xs"))


def test_dart_keys_cover_directives_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"import 'a.dart' as a show X;\nimport 'package:p/x.dart' deferred as d;\nimport 'dart:io';\n"
        b"import 'a.dart' if (dart.library.io) 'b.dart';\nexport 'e.dart' hide Z;\npart 'c.dart';\n"
        b"part of 'd.dart';\npart of lib;\n"
        b"class P extends Q {\n  void f() {\n    g();\n    a.b();\n    a?.b();\n    a..b();\n    this.g();\n"
        b"    super.g();\n    new G(1);\n    new G.named(1);\n    const H(1);\n    g<int>(1);\n    a.b().c();\n"
        b"    g(\n      1);\n    xs.map((e) => foo(e));\n  }\n}\n"
    )
    keys = [s.key for s in miner.dart_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:cascade+in-function",
            "call:chained+in-function",
            "call:const+in-function",
            "call:name+generic+in-function",
            "call:name+in-closure",
            "call:name+in-function",
            "call:name+in-function+multiline",
            "call:new+in-function",
            "call:new+in-function+named",
            "call:selector+in-function",
            "call:selector+in-function",
            "call:selector+in-function",
            "call:selector+in-function+null-aware",
            "call:super+in-function",
            "call:this+in-function",
            "import:export+combinator",
            "import:import+as+combinator",
            "import:import+as+deferred+package",
            "import:import+conditional",
            "import:import+sdk",
            "import:part",
            "import:part-of",
        ]
    )
    assert not any(name in key for key in keys for name in ("foo", "a.dart", "xs", "G."))


def test_zig_keys_cover_loads_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'const std = @import("std");\nconst z = @import("zls");\nconst v = @import("p.zon").v;\n'
        b'pub usingnamespace @import("u.zig");\nconst c = @cImport({\n    @cInclude("x.h");\n});\n'
        b'const n = @import(name);\ntest "t" {\n    _ = @import("t.zig");\n}\n'
        b"fn f(self: *S) void {\n    g();\n    a.b();\n    self.g();\n    a.b().c();\n    .init();\n"
        b'    @import("m.zig").run();\n    p.*.run();\n    o.?.run();\n    xs[0].run();\n    @intCast(1);\n'
        b"    @call(.auto, g, .{});\n    async g();\n    g(\n        1,\n    );\n    (a).b();\n}\n"
    )
    keys = [s.key for s in miner.zig_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "call:at-call+in-function",
            "call:builtin+in-function",
            "call:chained+in-function",
            "call:dot-literal+in-function",
            "call:import-member+in-function",
            "call:name+async+in-function",
            "call:name+in-function",
            "call:name+in-function+multiline",
            "call:other+in-function",
            "call:selector+deref+in-function",
            "call:selector+in-function",
            "call:selector+in-function+index",
            "call:selector+in-function+optional",
            "call:selector+in-function",
            "call:self+in-function",
            "import:cinclude",
            "import:import+in-function+member",
            "import:import+in-test",
            "import:import+member+zon",
            "import:import+module",
            "import:import+sdk",
            "import:import+usingnamespace",
        ]
    )
    assert not any(name in key for key in keys for name in ("zls", "x.h", "xs", "intCast"))


def test_ruby_keys_cover_loads_receivers_and_bare_words():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"require_relative '../a'\n"
        b"include Util::Helpers\n"
        b"def f(x)\n"
        b"  y = 1\n"
        b"  y\n"
        b"  refresh\n"
        b"  x&.ready?\n"
        b"  Foo.new(1)\n"
        b"  x.title = 2\n"
        b"  super\n"
        b"  raise 'no'\n"
        b"end\n"
    )
    keys = [s.key for s in miner.ruby_shapes(source)]
    assert sorted(keys) == [
        "call:bare",  # `refresh` only: `y` is a local variable
        "call:local+no-parens+predicate+safe-nav",
        "call:new+parenthesized",
        "call:super",
        "call:writer",
        "import:include+scoped",
        "import:require-relative+parent",
    ]


@pytest.mark.parametrize("lang", LANGS)
def test_every_entry_shape_is_one_the_miner_reports_for_its_own_files(lang):
    pytest.importorskip("tree_sitter_language_pack")
    extract = miner.EXTRACTORS[lang][1]
    unseen = [
        f"{c['id']}: {c['shape']}"
        for c in CATALOGS[lang]
        if c.get("shape") and c["shape"] not in {s.key for text in c["files"].values() for s in extract(text.encode())}
    ]
    assert unseen == []


def test_objective_c_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'#import <A/A.h>\n#import "b.h"\n#import HDR\n#include <c.h>\n#include "d.h"\n@import E;\n@import F.G;\n'
        b"@implementation P\n- (void)f {\n  g();\n  s.cb();\n  p->cb();\n  h(1)(2);\n  (*fp)(3);\n  [self a];\n"
        b"  [super b];\n  [Foo c];\n  [obj d];\n  [self.x e];\n  [[Foo alloc] init];\n  [mk() i];\n"
        b'  [@"s" length];\n  [obj j:1 k:2];\n  [obj j:1\n        k:2];\n  run(\n    1);\n'
        b"  go(^{ [self l]; });\n}\n@end\n"
    )
    assert [s.key for s in sorted(miner.objc_shapes(source), key=lambda s: (s.line, s.span or s.anchor))] == [
        "import:import-sys",
        "import:import-local",
        "import:import+dynamic",
        "import:include-sys",
        "import:include-local",
        "import:module",
        "import:module+submodule",
        "call:name+in-fn",
        "call:selector+dot+in-fn",
        "call:selector+arrow+in-fn",
        "call:name+in-fn",  # `h(1)` of `h(1)(2)`, which starts where the chain does and ends first
        "call:chained+in-fn",
        "call:other+in-fn",
        "call:send-self+in-fn",
        "call:send-super+in-fn",
        "call:send-class+in-fn",
        "call:send-name+in-fn",
        "call:send-member+in-fn",
        "call:send-chained+in-fn",  # the outer send, which starts before the one inside it
        "call:send-class+in-fn",  # `[Foo alloc]`
        "call:send-other+in-fn",
        "call:name+in-fn",  # `mk()`
        "call:send-other+in-fn",
        "call:send-name+in-fn+keyword",
        "call:send-name+in-fn+keyword+multiline",
        "call:name+in-fn+multiline",
        "call:name+in-fn",
        "call:send-self+in-block+in-fn",
    ]


def test_objective_c_text_that_only_looks_like_a_call_or_import_has_no_shape():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"@class A;\n@protocol B;\n@interface C : D <B>\n@property (nonatomic) int x;\n- (void)f:(int)a;\n@end\n"
        b"@implementation C\n- (void)f:(int)a {\n  SEL s = @selector(f:);\n  int y = self.x;\n"
        b'  // [self g];\n  NSString *t = @"[self g] #import <z.h>";\n}\n@end\n'
    )
    assert miner.objc_shapes(source) == []


def test_mining_a_tree_reports_uncovered_shapes(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    (tmp_path / "a.py").write_text("import os\nx = table[0](1)\n", encoding="utf-8")
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "skipped.py").write_text("import skipped\n", encoding="utf-8")
    counts, families, examples = miner.mine([tmp_path], "python")
    assert counts == {"import:module": 1, "call:other": 1}
    covered = {"import:module": ["IMP-PY-001"]}  # fixed, so a new catalog case cannot cover `call:other` here
    text = miner.report(counts, families, examples, covered, uncovered_only=True)
    assert "call:other" in text and "UNCOVERED" in text
    assert "import:module " not in text
    assert "2 shapes, 1 uncovered; 1 of 2 occurrences" in text


def test_shell_keys_cover_loads_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'source "$f"\n. "$d/$n.sh"\nsource lib/*.sh\nsource\ncommand -v g\necho g\nlocal x\ntrap - EXIT\n'
        b"cat <<'E'\ng\nE\n# g\nrun() {\n    g\n    a::b\n    a.b\n    a-b\n    ./x.sh\n    $d/x.sh\n    \"$cmd\" 1\n"
        b"    sudo -u me g\n    nice -n 5 g\n    trap g EXIT\n    trap 'g 1' INT\n    eval g\n    complete -F g t\n}\n"
    )
    assert [s.key for s in miner.shell_shapes(source)] == [
        "import:source+glob+path",
        "call:name",  # `cat`: an external command is a call too, and resolves to nothing
        "call:name+in-function",
        "call:namespaced+in-function",
        "call:dotted+in-function",
        "call:hyphenated+in-function",
        "call:path+in-function",
        "call:path+in-function+variable",
        "call:dynamic+in-function",
        "call:wrapped+in-function+sudo",
        "call:wrapped+in-function+nice",
        "call:trap-word+in-function",
        "call:trap-string+in-function",
        "call:eval-word+in-function",
        "call:function-argument+in-function",
    ]


def test_perl_keys_cover_loads_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'use 5.010;\nrequire $name;\ndo { 1 };\ndo "a.pl";\nrequire "lib/b.pl";\nuse parent -norequire, "Base";\n'
        b"sub f {\n    g();\n    g 1;\n    g;\n    &g;\n    &$code;\n    goto &g;\n    A::g();\n    $c->();\n"
        b"    A->new();\n    __PACKAGE__->new;\n    $self->m();\n    $o->m;\n    $self->SUPER::m();\n    $o->$m();\n"
        b"    $o->m->n;\n    new A;\n    new A(1);\n    my @s = sort by_name @x;\n    my $r = \\&g;\n"
        b'    defined &g;\n    my $z = sub { g() };\n    "@{[ g() ]}";\n    g(\n        1,\n    );\n}\n'
    )
    keys = [s.key for s in miner.perl_shapes(source)]
    assert sorted(keys) == sorted(
        [
            "import:do-file+string",
            "import:require+string",
            "import:use+norequire+parent+string-arg",
            "call:name+in-sub",
            "call:name+in-sub+no-parens",
            "call:bareword+in-sub",
            "call:amp+in-sub",
            "call:amp-deref+in-sub",
            "call:amp+goto+in-sub",
            "call:qualified+in-sub",
            "call:coderef+in-sub",
            "call:class-method+in-sub",
            "call:package-method+in-sub+no-parens",
            "call:self-method+in-sub",
            "call:method+in-sub+no-parens",
            "call:super+in-sub",
            "call:dynamic-method+in-sub",
            "call:method+in-sub+no-parens",
            "call:chained-method+in-sub+no-parens",
            "call:indirect-object+in-sub",
            "call:indirect-object+in-sub",
            "call:sort-sub+in-sub",
            "call:name+in-closure+in-sub",
            "call:name+in-string+in-sub",
            "call:name+in-sub+multiline",
        ]
    )


# ------------------------------------------------------------------------------------------------ tags.scm


# Bare, member, chained, constructor and multi-line calls, in each language's spelling.
def test_powershell_keys_cover_loads_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"#Requires -Modules A, B\nusing module ./c.psm1\nusing namespace System.IO\nipmo D\n"
        b"IMPORT-MODULE -Force -Name E\n. ./f.ps1\n. $PSScriptRoot/g.ps1\nImport-Module $PSScriptRoot/../h.psm1\n"
        b"./run.ps1 -Clean\n$x = & $cmd\n& { 1 }\n. Get-Thing\nm\\Get-Thing\ntool.exe\n[A]::Make()\n"
        b"[A]::new()\nNew-Object A\n$o.Run()\n$o.p.Run()\n"
        b"class B : A {\n    B() : base(1) {\n    }\n}\n"
    )
    assert [s.key for s in miner.powershell_shapes(source)] == [
        "import:requires+list",
        "import:using-module+relative",
        "import:using-namespace+name",
        "import:ipmo+name",
        "import:import-module+name+named-parameter",
        "import:dot-source+relative",
        "import:dot-source+script-dir",
        "import:import-module+script-dir",
        "call:script-path",
        "call:dynamic+amp+assigned",
        "call:script-block+amp",
        "call:name+dot",
        "call:module-qualified",
        "call:executable",
        "call:static",
        "call:constructor",
        "call:new-object",
        "call:method",
        "call:member-method",
        "call:base-ctor",
    ]


def _solidity_keys(source):
    return [s.key for s in sorted(miner.solidity_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_solidity_keys_cover_imports_and_every_call_head():
    pytest.importorskip("tree_sitter_language_pack")
    imports = (
        b'import "./A.sol";\nimport "../B.sol" as B;\nimport {C} from "@s/p/C.sol";\nimport {D, E as F} from "d/D.sol";\n'
        b'import * as G from "./G.sol";\nimport {\n    H\n} from "../H.sol";\n'
    )
    assert _solidity_keys(imports) == [
        "import:import+relative",
        "import:import+alias+parent",
        "import:import+named+package",
        "import:import+alias+bare+list+named",
        "import:import+relative+star",
        "import:import+multiline+named+parent",
    ]
    calls = (
        b"contract P is Q(1) {\n    uint v = init();\n    constructor() R(2) {}\n    modifier m() { check(); _; }\n"
        b"    fallback() external { f(); }\n    function g() external m onlyRole(K) {\n"
        b"        a();\n        this.b();\n        super.c();\n        lib.d();\n        Lib.e();\n        s.t.u();\n"
        b"        x().y();\n        z[0].w();\n        address(this).h();\n        string.concat(p);\n"
        b"        ok || super.i();\n        t.call{value: 1}(p);\n        new Foo{salt: k}();\n        IToken(o);\n"
        b"        ops[0]();\n        run(\n            1);\n    }\n}\n"
    )
    body = "in-function"
    assert _solidity_keys(calls) == [
        "call:base+in-inheritance",
        "call:name+outside-function",
        "call:modifier+args+in-constructor",
        "call:name+in-modifier",
        "call:name+in-fallback",
        "call:modifier+bare+in-function",
        "call:modifier+args+in-function",
        f"call:name+{body}",
        f"call:member+{body}+receiver-this",
        f"call:member+{body}+receiver-super",
        f"call:member+{body}+receiver-name",
        f"call:member+{body}+receiver-type",
        f"call:member+{body}+receiver-member",
        f"call:name+{body}",  # `x()`, then the call on its result
        f"call:member+{body}+receiver-chained",
        f"call:member+{body}+receiver-index",
        f"call:member+{body}+receiver-cast",
        f"call:member+{body}+receiver-type",
        f"call:member+{body}+receiver-super",
        f"call:member+{body}+options+receiver-name",
        f"call:new+{body}+options",
        f"call:type-named+{body}",
        f"call:computed+array-access+{body}",
        f"call:name+{body}+multiline",
    ]


def test_solidity_text_that_only_looks_like_a_call_or_import_has_no_shape():
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b'// import "./a.sol"; f();\ncontract P {\n    string s = "f()";\n    function g() external returns (uint) {\n'
        b"        emit Moved(1);\n        revert Denied(2);\n        uint256(1);\n        address(this);\n"
        b"        payable(o);\n        type(P).max;\n        new uint[](3);\n        new bytes(3);\n"
        b"        assembly { let r := add(mload(0), 2) }\n    }\n}\n"
    )
    assert miner.solidity_shapes(source) == []


def _tcl_keys(source):
    return [s.key for s in miner.tcl_shapes(source)]


def test_tcl_keys_cover_every_load_form():
    source = (
        b"package require a\npackage require b 1.0\npackage require -exact c 2\nsource d.tcl\n"
        b"source -encoding utf-8 e.tcl\nsource [file join [file dirname [info script]] f.tcl]\nsource $dir/g.tcl\n"
        b"load ./h.so\nif {[catch {package require i}]} {}\nproc p {} {\n    package require j\n}\n"
        b"source $whole\npackage require $name\npackage provide k 1\nnamespace import ::l::*\n"
    )
    assert [k for k in _tcl_keys(source) if k.startswith("import:")] == [
        "import:package-require",
        "import:package-require+version",
        "import:package-require+exact+version",
        "import:source+literal",
        "import:source+encoding+literal",
        "import:source+file-join",
        "import:source+interpolated",
        "import:load+literal",
        "import:package-require+in-catch+in-expr",
        "import:package-require+in-proc",
    ]


def test_tcl_keys_cover_every_call_head():
    source = (
        b'proc f {} {\n    a $x; b\n    set v [c]\n    puts "[d]"\n    if {[e]} { g }\n    ns::h\n    ::i::j\n    ::k\n'
        b"    my l\n    next\n    $obj m\n    $cmd\n    {*}$cmd\n    [n] o\n    .w configure\n    Box new\n"
        b"    catch {\n        q \\\n            1\n    }\n}\noo::class create C {\n    method r {} {\n        s\n    }\n}\n"
    )
    body = "in-proc"
    assert _tcl_keys(source) == [
        f"call:command+{body}",
        f"call:command+after-semicolon+{body}",
        f"call:command+{body}+in-substitution",  # `[c]`
        f"call:command+{body}",  # `puts`
        f"call:command+{body}+in-quotes+in-substitution",
        f"call:command+in-expr+{body}+in-substitution",
        f"call:command+{body}+one-line-body",
        f"call:qualified+{body}",
        f"call:qualified+absolute+{body}",
        f"call:absolute+{body}",
        f"call:my+{body}",
        f"call:next+{body}",
        f"call:object-method+{body}",
        f"call:variable+{body}",
        f"call:expand+{body}",
        f"call:computed-receiver+{body}",
        f"call:command+{body}+in-substitution",  # `[n]`
        f"call:widget-path+{body}",
        f"call:instance+{body}+new",
        f"call:command+in-catch+{body}+multiline",
        "call:qualified",  # `oo::class create`
        f"call:command+{body}",
    ]


def test_tcl_text_that_only_looks_like_a_command_has_no_shape():
    source = (
        b"# a [b]\nset c {[d] e}\nset f 1 ;# source g.tcl\nproc h {a {b 2}} {}\nnamespace eval i {}\n"
        b'set j "source k.tcl"\nforeach {l m} {n o} {}\nset p [expr {1 + 2}]\n'
    )
    assert miner.tcl_shapes(source) == []
    arms = b"switch -- $x {\n    a - b {}\n    {c d} {}\n    default {}\n}\n"
    assert miner.tcl_shapes(arms) == []


def _fortran_keys(source: bytes) -> list[str]:
    pytest.importorskip("tree_sitter_language_pack")
    return [shape.key for shape in sorted(miner.fortran_shapes(source), key=lambda s: (s.line, s.key))]


def test_fortran_keys_cover_every_load_form_in_any_letter_case():
    source = (
        b"#include <a.h>\nsubmodule (b:c) d\n  USE e\n  use, intrinsic :: f, only: g\n  Use h, i => j\n"
        b"  use k, only: operator(+)\n  INCLUDE 'l.inc'\nend submodule d\n"
    )
    assert _fortran_keys(source) == [
        "import:#include+system",
        "import:submodule+nested-parent",
        "import:use",
        "import:use+double-colon+intrinsic+only",
        "import:use+rename",
        "import:use+only+operator",
        "import:include",
    ]


def test_fortran_keys_cover_every_call_head():
    source = (
        b"subroutine s\n  type t\n    integer :: n\n  end type t\n  call a\n  call b(1)\n  call o%c(1)\n"
        b"  call o%p%d()\n  call q(1)%e(2)\n  x = f(2)\n  y = o%g(3)\n  z = t(4)\n  if (x > 0) call h(x)\n"
        b"end subroutine s\n"
    )
    assert _fortran_keys(source) == [
        "call:subroutine+in-subroutine+no-args",
        "call:subroutine+in-subroutine",
        "call:type-bound+in-subroutine",
        "call:type-bound+chained+in-subroutine+no-args",
        "call:type-bound+element-receiver+in-subroutine",
        "call:function+in-subroutine",
        "call:member-reference+in-subroutine",
        "call:constructor+in-subroutine",
        "call:subroutine+in-if+in-subroutine",
    ]


def test_fortran_array_uses_and_intrinsics_are_no_calls():
    source = (
        b"subroutine s\n  real :: a(4)\n  integer, dimension(4) :: b\n  real, allocatable :: c(:)\n"
        b"  common /k/ d(3)\n  data (h(i), i=1,2) /1, 2/\n  x = a(1) + b(2) + c(3) + d(1)\n  y = name(1:2) // m(1)(2:3)\n  e(1) = 0\n"
        b"  read(*,*) g(1)\n  z = sqrt(abs(x)) + size(c)\nend subroutine s\n"
    )
    assert _fortran_keys(source) == []


def test_fortran_fixed_form_comments_and_continuations_are_read_as_such():
    source = (
        b"C     USE A\n*     CALL B\n      SUBROUTINE S\nc     INCLUDE 'd'\n      CALL E(1,\n     $     2)\n      END\n"
    )
    assert _fortran_keys(source) == ["call:subroutine+in-subroutine+multiline"]
    assert _fortran_keys(b"c = f(1)\n") == ["call:function"]  # free form: `c` in column 1 is a variable


def _apex_keys(source: bytes) -> list[str]:
    pytest.importorskip("tree_sitter_language_pack")
    return [shape.key for shape in sorted(miner.apex_shapes(source), key=lambda s: (s.line, s.key))]


def test_apex_keys_cover_every_load_form_in_any_letter_case():
    source = (
        b"class A {\n  void f() {\n    Type.forName('B');\n    TYPE.FORNAME('C');\n    System.Type.forName('D');\n"
        b"    Type.forName('ns', 'E');\n    Type.forName('F.G');\n    Type.forName(name);\n"
        b"    Registry.forName('H');\n  }\n}\n"
    )
    assert [key for key in _apex_keys(source) if key.startswith("import:")] == [
        "import:forname",
        "import:forname",
        "import:forname",
        "import:forname+namespaced",
        "import:forname+dotted",
    ]


def test_apex_keys_cover_every_call_head_and_context():
    source = (
        b"class A {\n  B b = new B();\n  static { c(); }\n  public A() {\n    this(1);\n  }\n"
        b"  public A(Integer n) {\n    super();\n  }\n  String name {\n    get { return d(); }\n  }\n"
        b"  void f() {\n    e();\n    o.g();\n    this.h();\n    super.i();\n    o.j().k();\n    o?.l();\n"
        b"    all[0].m();\n    new Box<String>();\n    System.runAs(u) {\n      n();\n    }\n"
        b"    List<C> r = [SELECT Id FROM C WHERE Name = :p()];\n  }\n}\n"
    )
    assert _apex_keys(source) == [
        "call:new+in-field-init",
        "call:name+in-static-init",
        "call:this-ctor+in-ctor",
        "call:super-ctor+in-ctor",
        "call:name+in-accessor",
        "call:name+in-method",
        "call:selector+in-method",
        "call:this+in-method",
        "call:super+in-method",
        "call:chained+in-method",
        "call:selector+in-method",
        "call:selector+in-method+safe-nav",
        "call:other+in-method",
        "call:new+in-method+type-args",
        "call:name+in-method+in-run-as",  # `System.runAs(u) { }` is a statement, not a call
        "call:name+in-method+soql-bind",
    ]
    assert _apex_keys(b"trigger T on Account (before insert) {\n  a();\n}\n") == ["call:name+in-trigger"]


def test_apex_text_that_only_looks_like_a_call_has_no_shape():
    source = (
        b"@IsTest(SeeAllData=false)\nclass A {\n  // b();\n  /* Type.forName('C'); */\n"
        b"  @AuraEnabled(cacheable=true)\n  void f(List<Account> a) {\n    String s = 'd() Type.forName(1)';\n"
        b"    List<Account> q = [SELECT COUNT(Id) FROM Account];\n    List<String> l = new List<String>{'e'};\n"
        b"    Integer[] n = new Integer[3];\n    insert a;\n    update a;\n    delete a;\n  }\n}\n"
    )
    assert _apex_keys(source) == []


def _haskell_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.haskell_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_haskell_import_forms_have_their_own_shapes():
    source = (
        b"import A\nimport B (b)\nimport C hiding (c)\nimport qualified D as E\nimport F qualified\n"
        b'import "p" G\nimport {-# SOURCE #-} H\nimport safe I\nimport J\n  ( j )\n#ifdef X\nimport K\n#endif\n'
    )
    assert _haskell_keys(source) == [
        "import:module",
        "import:module+list",
        "import:module+hiding",
        "import:qualified+as",
        "import:qualified-post",
        "import:module+package",
        "import:module+source",
        "import:module+safe",
        "import:module+list+multiline",
        "import:module+in-cpp",
    ]


def test_haskell_call_heads_and_the_scopes_that_hold_them():
    source = (
        b"a n = f n\nb n = M.g n\nc n = Box n\nd n = Box { size = n }\ne n = f $ n\nh = f . g\ni m = f <$> m\n"
        b"j x y = x `f` y\nk n = do\n  act\n  v <- M.act\n  pure v\nl n\n  | f n = 1\nm = \\x -> f x\n"
        b"o n = p\n  where p = f n\nq n = let p = f n in p\ninstance S T where\n  s x = f x\n"
        b"t (view f -> v) = v\nu n = f\n  n\n"
    )
    assert _haskell_keys(source) == [
        "call:name",
        "call:qualified",
        "call:constructor",
        "call:record",
        "call:dollar",
        "call:composed",
        "call:composed",
        "call:operator-arg",
        "call:infix",
        "call:do-action+in-do",
        "call:do-action+in-do",
        "call:name+in-do",
        "call:name+in-guard",
        "call:name+in-lambda",
        "call:name+in-where",
        "call:name+in-let",
        "call:name+in-instance",
        "call:name",  # a view pattern is an expression inside a pattern
        "call:name+multiline",
    ]


def test_haskell_text_that_only_looks_like_a_call_has_no_shape():
    source = (
        b"{-# INLINE f #-}\nmodule A (T (..), f) where\n-- f 1\n{- g $ 2 -}\ndata T a = T (Maybe a) deriving (Show)\n"
        b'f :: Maybe a -> [Either a Int] -> IO ()\nf (Just x) (y : _) = "h 1 $ 2"\nx <+> Box y = y\n'
        b"g v = v\nk r = do\n  p <- act\n  r\n  p\n"
    )
    assert _haskell_keys(source) == ["call:do-action+in-do"]  # `act`; the bound `r` and `p` are values


def test_a_literate_haskell_file_is_read_without_its_prose():
    bird = b"Call f x here.\n\n> import A\n> g y = f y\n"
    latex = b"Call f x here.\n\\begin{code}\nimport A\ng y = f y\n\\end{code}\nmore prose f x\n"
    assert _haskell_keys(bird) == _haskell_keys(latex) == ["import:module", "call:name"]
    assert [s.line for s in miner.haskell_shapes(latex)] == [3, 4]


def _elixir_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.elixir_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_elixir_import_forms_have_their_own_shapes():
    source = (
        b"alias A.{B, C}\nalias D, as: E\nimport F, only: [f: 1]\nrequire :g\nuse H, otp_app: :x\n"
        b"alias __MODULE__.I\ndefmacro m(x) do\n  quote do\n    import unquote(x)\n  end\nend\n"
    )
    assert _elixir_keys(source) == [
        "import:alias+multi",
        "import:alias+as",
        "import:import+only",
        "import:require+erlang",
        "import:use+opts",
        "import:alias+module-self",
        "import:import+dynamic+in-function+in-quote",
    ]


def test_elixir_call_heads_and_the_places_that_hold_them():
    source = (
        b"x |> trim |> M.up()\nM.f()\n:lists.sum(x)\n__MODULE__.g()\nmod.run()\nfun.(1)\n"
        b'a(&b/1)\na(&C.d/2)\napply(M, :f, [])\n"#{e()}"\ndefdelegate h(x), to: M\n'
        b"def i(x) when j(x), do: k(x)\n"
    )
    assert _elixir_keys(source) == [
        "call:pipe-bare",
        "call:remote+in-pipe",
        "call:remote",
        "call:erlang",
        "call:self-module",
        "call:variable-module",
        "call:anonymous",
        "call:name",
        "call:capture",
        "call:name",
        "call:capture",
        "call:apply",
        "call:name+in-interpolation",
        "call:delegate",
        "call:name+in-guard",
        "call:name+in-do-keyword",
    ]


def test_elixir_text_that_only_looks_like_a_call_has_no_shape():
    source = (
        b"@spec f(integer()) :: String.t()\n@behaviour B\ndef f(a) do\n  user.name\n"
        b'  <<n::binary-size(a)>> = "g() # alias H"\n  # i()\nend\n'
    )
    assert _elixir_keys(source) == []


def _erlang_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.erlang_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_erlang_import_forms_have_their_own_shapes():
    source = (
        b'-include("a.hrl").\n-include_lib("b/include/c.hrl").\n-import(d, [e/1]).\n-behaviour(f).\n-behavior(g).\n'
        b'-behaviour(?H).\n-import(i,\n  [j/1]).\n-ifdef(K).\n-ifndef(L).\n-include("m.hrl").\n-endif.\n'
        b'-include("n.hrl").\n-endif.\n-include("o.hrl").\n'
    )
    assert _erlang_keys(source) == [
        "import:include",
        "import:include_lib",
        "import:import",
        "import:behaviour",
        "import:behavior",
        "import:behaviour+macro-operand",
        "import:import+multiline",
        "import:include+in-conditional",
        "import:include+in-conditional",
        "import:include",
    ]


def test_erlang_call_heads_and_the_places_that_hold_them():
    source = (
        b"f(M, F, X) ->\n  a(), b:c(), ?MODULE:d(), ?E:e(), M:g(), M:F(), (h()):i(), F(X),\n"
        b"  ?J(X), fun k/1, fun l:m/2, fun M:F/1, fun ?MODULE:n/0,\n"
        b"  apply(o, p, []), spawn(?MODULE, q, [X]), proc_lib:spawn_link(r, s, []), spawn_opt(t, u, [], [link]),\n"
        b"  spawn(fun() -> v() end), [w(Y) || Y <- X], ?assert(y:z() =:= 1).\n"
        b"g(X) when is_list(X) -> ok.\n-define(Z, aa:bb()).\n-record(cc, {dd = ee()}).\n"
    )
    assert _erlang_keys(source) == [
        "call:local",
        "call:remote",
        "call:self-module",
        "call:macro-module",
        "call:variable-module",
        "call:variable-module+variable-function",
        "call:expression-module",
        "call:local",  # the call that yields the module
        "call:variable",
        "call:macro",
        "call:fun-ref",
        "call:external-fun-ref",
        "call:external-fun-ref+variable-function+variable-module",
        "call:external-fun-ref+self-module",
        "call:apply",
        "call:spawn-mfa",
        "call:spawn-mfa+qualified",
        "call:spawn-mfa",
        "call:local",  # `spawn` of a fun names no module, function and arguments
        "call:local+in-fun",
        "call:local+in-comprehension",
        "call:macro",
        "call:remote+in-macro-argument",
        "call:local+in-guard",
        "call:remote+in-macro-definition",
        "call:local+in-record-default",
    ]


def test_erlang_text_that_only_looks_like_a_call_has_no_shape():
    source = (
        b"-module(a).\n-export([f/1]).\n-export_type([t/0]).\n-type t() :: b:c().\n-opaque o() :: d().\n"
        b"-callback g(e()) -> h().\n-spec f(i()) -> j:k().\n-record(r, {x :: l()}).\n-custom(m(1)).\n"
        b'-if(n()).\n-endif.\n%% o:p()\n?Q(X) -> {?R, ?MODULE, X#r.x, X#r{x = 1}, "s:t()", u:v}.\n'
    )
    assert _erlang_keys(source) == []


def _julia_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.julia_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_julia_import_forms_have_their_own_shapes():
    source = (
        b"using A\nimport B\nusing C: c, d\nimport E as F\nusing G, H\nusing .I\nusing ..J\nusing K.L\n"
        b'include("m.jl")\nBase.include(Main, "n.jl")\ninclude(joinpath(d, "o.jl"))\ninclude(p)\ninclude("$q.jl")\n'
        b'module R\nusing S\nend\nif x\n    include("t.jl")\nend\nfunction u()\n    include("v.jl")\nend\n'
    )
    assert [k for k in _julia_keys(source) if k.startswith("import:")] == [
        "import:using",
        "import:import",
        "import:using+selected",
        "import:import+alias",
        "import:using+list",
        "import:using+relative",
        "import:using+parent",
        "import:using+dotted",
        "import:include",
        "import:include+qualified+two-arguments",
        "import:include+joinpath",
        "import:include+computed",
        "import:include+computed",
        "import:using+in-module",
        "import:include+in-if",
        "import:include+in-function",
    ]


def test_julia_call_heads_and_the_places_that_hold_them():
    source = (
        b'function f(xs)\n    a(); B.c(); D{Int}(); e.(xs); @g xs; B.@h xs; i"s"; xs |> j; k(xs...)\n'
        b'    l(1) do v\n        v\n    end\n    "$(m())"\n    [n(x) for x in xs]\n    x -> o(x)\n    @p q()\nend\n'
    )
    assert _julia_keys(source) == [
        "call:name",
        "call:qualified",
        "call:parametrized",
        "call:name+broadcast",
        "call:macro",
        "call:macro+qualified",
        "call:string-macro",
        "call:pipe",
        "call:name+splat",
        "call:name+do-block+multiline",
        "call:name+in-string",
        "call:name+in-comprehension",
        "call:name+in-lambda",
        "call:macro",
        "call:name+in-macro",
    ]


def test_julia_text_that_only_looks_like_a_call_has_no_shape():
    source = (
        b"function a(x::B{C}) where {C}\n    x + 1\nend\nd(x)::Int = x\ne(x) where {T} = x\nmacro f(x)\n    x\nend\n"
        b'g = :(h())\ni = quote\n    j()\n    include("k.jl")\nend\n# l()\n#= m() =#\nn = "o()"\n'
    )
    assert _julia_keys(source) == []


def test_julia_include_tokens_that_load_nothing_are_named(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    source = b'map(include, xs)\ninclude(x) = x\ninclude()\nq = :(include("a.jl"))\n'
    _, unpaired = miner.token_check(_paths(tmp_path, "julia", [source]), "julia")
    assert sorted(reason for _, reason in unpaired) == [
        "`include` is named, not called",
        "a method definition",
        "no operand: no file is named",
        "quoted code is data, not run",
    ]


def _ocaml_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.ocaml_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_ocaml_import_forms_have_their_own_shapes():
    source = (
        b"open A\nopen! B\ninclude C\nopen D.E\nlet f () =\n  let open G in\n  g ()\n"
        b"module M = struct\n  open H\n  include I\nend\nmodule type S = sig\n  open J\n  include K\nend\n"
    )
    assert [k for k in _ocaml_keys(source) if k.startswith("import:")] == [
        "import:open",
        "import:open+override",
        "import:include",
        "import:open",
        "import:open+in-expression",
        "import:open+in-module",
        "import:include+in-module",
        "import:open+in-signature",
        "import:include+in-signature",
    ]


def test_ocaml_call_heads_and_the_places_that_hold_them():
    source = (
        b"let f xs =\n  a 1; B.c 2; x |> d; e @@ x; g ~k:1 z; xs |> L.h;\n  List.map (fun v -> i v) xs; M.(j 1);\n"
        b"  o#k 1; (fun v -> v) 1;\n  l\n    2\n"
    )
    assert _ocaml_keys(source) == [
        "call:name",
        "call:qualified",
        "call:pipe+forward",
        "call:pipe+backward",
        "call:name+labeled",
        "call:pipe+forward+qualified",
        "call:qualified",
        "call:name+in-lambda",
        "call:name+in-local-open",
        "call:method",
        "call:expression",
        "call:name+multiline",
    ]


def test_ocaml_tokens_that_name_no_module_path_are_named(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    source = (
        b"open Util\ninclude struct let x = 1 end\nopen Make(X)\nmodule type S = sig include (module type of M) end\n"
    )
    seen, unpaired = miner.token_check(_paths(tmp_path, "ocaml", [source]), "ocaml")
    assert sum(seen.values()) == 1
    reasons = {reason for _, reason in unpaired}
    assert reasons == {"the operand is a structure, functor application or signature: no module path is named"}
    assert sum(unpaired.values()) == 3


def test_ocaml_text_that_only_looks_like_a_call_has_no_shape():
    source = (
        b'let a = "b 1"\nlet c x = x\nlet d = e\nlet f = Some 1\nlet g = (1, 2)\n(* h 1 *)\n(* open I *)\n'
        b"let j = {|k 1|}\nlet (+++) x y = x + y\nlet m = x |> (fun v -> v)\n"
    )
    assert [k for k in _ocaml_keys(source) if not k.startswith("call:expression")] == []


def _fsharp_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.fsharp_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_fsharp_import_forms_have_their_own_shapes():
    source = b"namespace N\nopen A\nopen type B.C\nmodule M =\n  open D.E\n"
    assert _fsharp_keys(source) == [
        "import:open+in-namespace",
        "import:open+in-namespace+type",
        "import:open+in-module+in-namespace",
    ]


def test_fsharp_call_heads_and_the_places_that_hold_them():
    source = (
        b"let f xs =\n  a 1 2\n  x |> d\n  e <| x\n  new G(1)\n  B.c 2\n  xs |> L.h\n  o.M 1\n"
        b"  List.map (fun v -> i v) xs\n  l\n    2\n"
    )
    assert _fsharp_keys(source) == [
        "call:name",
        "call:pipe+forward",
        "call:pipe+backward",
        "call:new",
        "call:qualified",
        "call:pipe+forward+qualified",
        "call:qualified",
        "call:qualified",
        "call:name+in-lambda",
        "call:name+multiline",
    ]


def test_fsharp_text_that_only_looks_like_a_call_has_no_shape():
    source = b'let a = "b 1"\nlet c x = x\nlet d = e\n// h 1\n(* open I *)\nlet m = x |> (fun v -> v)\n'
    assert [k for k in _fsharp_keys(source) if not k.startswith("call:expression")] == []


def _r_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.r_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_r_import_forms_have_their_own_shapes():
    source = (
        b'library(a)\nlibrary("b")\nbase::require(c)\nrequireNamespace("d")\nloadNamespace("e")\n'
        b'library(f, character.only = TRUE)\nlibrary(package = "g")\nsource("h.R", local = TRUE, chdir = TRUE)\n'
        b'source(file.path("i", "j.R"))\nlibrary()\n'
        b"k <- function() {\n  library(l)\n}\nif (!require(m)) stop()\nsuppressMessages(library(n))\n"
    )
    assert [k for k in _r_keys(source) if k.startswith("import:")] == [
        "import:library+bare",
        "import:library",
        "import:require+bare+qualified",
        "import:requireNamespace",
        "import:loadNamespace",
        "import:library+bare+character-only",
        "import:library",
        "import:source+chdir+local",
        "import:source+computed",
        "import:library+bare+in-function",
        "import:require+bare+in-if",
        "import:library+bare+in-call",
    ]


def test_r_call_heads_and_the_places_that_hold_them():
    source = (
        b'f <- function(x) {\n  a(1)\n  B::c(2)\n  B:::d(3)\n  x$e(4)\n  x@g(5)\n  "h"(6)\n  i(1)(2)\n}\n'
        b"xs |> j() |> k(1)\nxs %>% l %>% M::n %>% o()\nlapply(xs, function(v) p(v))\nlapply(xs, \\(v) q(v))\n"
        b"r(\n  1)\n"
    )
    assert _r_keys(source) == [
        "call:name",
        "call:qualified",
        "call:qualified+internal",
        "call:method",
        "call:method+slot",
        "call:name+string",
        "call:name",
        "call:expression",
        "call:name+piped",
        "call:name+piped",
        "call:pipe",
        "call:pipe+qualified",
        "call:name+piped",
        "call:name",
        "call:name+in-lambda",
        "call:name",
        "call:name+in-lambda",
        "call:name+multiline",
    ]


def test_r_quoted_code_and_text_that_only_looks_like_a_call_has_no_shape():
    source = b'quote(a(1))\n# b(2)\nc <- "d(3)"\ne <- function(x) x\nf = g\nlibrary <- 1\nh(source = 2)\n'
    assert [k for k in _r_keys(source) if k not in ("call:name", "call:name+piped")] == []
    assert _r_keys(source) == ["call:name", "call:name"]


def _groovy_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.groovy_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_groovy_import_forms_have_their_own_shapes():
    source = (
        b"import a.B\nimport static a.C.d\nimport a.E as F\nimport static a.G.h as i\n"
        b'evaluate(new File("j.groovy"))\nloadScript(new File("k.groovy"))\nrunScript(new File("l.groovy"))\n'
        b"load 'm.groovy'\napply from: 'n.gradle'\nimport a.o.*\n"
    )
    assert [k for k in _groovy_keys(source) if k.startswith("import:")] == [
        "import:import",
        "import:import+static",
        "import:import+as",
        "import:import+as+static",
        "import:evaluate+new-file",
        "import:loadScript+new-file",
        "import:runScript+new-file",
        "import:load",
        "import:apply+from",
        "import:import+star",
    ]


def test_groovy_call_heads_and_the_places_that_hold_them():
    source = (
        b"class K {\n  def f(x) {\n    a(1)\n    this.b(2)\n    P.q.c(3)\n    d(1).e(2)\n    new G(4)\n"
        b"    x.each { h(it) }\n    y.each { P.i(it) }\n    j(\n      5)\n  }\n}\n"
    )
    assert _groovy_keys(source) == [
        "call:name",
        "call:method+this",
        "call:method+dotted",
        "call:name",
        "call:method+chained",
        "call:constructor",
        "call:name+in-closure",
        "call:method+in-closure",
        "call:name+multiline",
    ]


def test_groovy_declarations_keywords_and_text_that_only_looks_like_a_call_have_no_shape():
    source = (
        b"class K {\n  K() { this(1) }\n  def f(x) { if (x) { return 1 } }\n  String g() { 2 }\n"
        b'  static void h() { }\n}\n// i(1)\ndef s = "j(2)"\ndef k = 1\n'
    )
    assert _groovy_keys(source) == []


def test_groovy_load_words_that_load_nothing_have_no_import_shape():
    source = b"def load = 1\nx.load('a.groovy')\nevaluate(\"b\")\nimportant()\n// import a.B\n"
    assert [k for k in _groovy_keys(source) if k.startswith("import:")] == []


def _matlab_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.matlab_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_matlab_import_forms_have_their_own_shapes():
    source = (
        b"import a.B\nimport a.b.*\nimport c.D e.F\nimport g.H; import i.J\n"
        b"function f()\n  import k.L\n  import m.N o.*\nend\n"
    )
    assert _matlab_keys(source) == [
        "import:import",
        "import:import+star",
        "import:import+multi",
        "import:import",
        "import:import",
        "import:import+in-function",
        "import:import+in-function+multi+star",
    ]


def test_matlab_call_heads_and_the_places_that_hold_them():
    source = (
        b"function f(o)\n  a(1);\n  o.b(2);\n  p.q.c(3);\n  d(1).e(2);\n  g = @(t) h(t);\n"
        b"  j(1, ...\n    2);\n  obj = obj@K(4);\nend\n"
    )
    assert _matlab_keys(source) == [
        "call:name",
        "call:method",
        "call:method+dotted",
        "call:name",
        "call:method+chained",
        "call:name+in-lambda",
        "call:name+multiline",
        "call:superclass",
    ]


def test_matlab_indexes_commands_and_text_that_only_looks_like_a_call_have_no_shape():
    source = (
        b"function f(c, s)\n  v = c{1};\n  w = c{1}(2);\n  x = s.(c)(3);\n  hold on\n  disp hello\n  k = o.run;\n"
        b"  % i(1)\n  t = 'j(2)';\nend\n"
    )
    assert _matlab_keys(source) == []


def test_matlab_an_import_command_with_no_operand_and_other_commands_have_no_import_shape():
    source = b"import\nhold on\nimportant = 1;\nx = 'import a.B';\n% import c.D\n"
    assert [k for k in _matlab_keys(source) if k.startswith("import:")] == []


def _ada_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.ada_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_ada_with_clause_forms_have_their_own_shapes():
    source = (
        b"with A;\nwith B.C;\nwith D, E;\nlimited with F;\nprivate with G, H.I;\nWITH J; use J;\n"
        b"package body P is\nend P;\n"
    )
    assert _ada_keys(source) == [
        "import:with",
        "import:with+dotted",
        "import:with+multi",
        "import:with+limited",
        "import:with+multi+private",
        "import:with",
    ]


def test_ada_call_heads_and_the_forms_that_write_them():
    source = (
        b"package body P is\n  procedure R is\n  begin\n    A;\n    B (1);\n    Q.C;\n    Q.D (2);\n"
        b"    X := E (3) + Q.F (4);\n    G (1,\n      2);\n  end R;\nend P;\n"
    )
    assert _ada_keys(source) == [
        "call:name+no-parens+statement",
        "call:name+statement",
        "call:qualified+no-parens+statement",
        "call:qualified+statement",
        "call:name",
        "call:qualified",
        "call:name+multiline+statement",
    ]


def test_ada_text_that_only_looks_like_a_clause_or_a_call_has_no_shape():
    source = (
        b'package body P is\n  procedure R (X : Integer) with Pre => X > 0 is\n    S : constant String := "A (1); with B;";\n'
        b"  begin\n    -- C (1); with D;\n    null;\n  end R;\nend P;\n"
    )
    assert _ada_keys(source) == []


def test_ada_a_with_that_is_no_context_clause_has_no_import_shape():
    source = b"package P is\n  procedure R (X : Integer) with Pre => X > 0;\n  type T is new B with record N : Integer; end record;\nend P;\n"
    assert [k for k in _ada_keys(source) if k.startswith("import:")] == []


def _hcl_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.hcl_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_hcl_module_source_forms_have_their_own_shapes():
    source = (
        b'module "a" {\n  source = "./a"\n}\nmodule "b" {\n  source = "../b"\n}\nmodule "c" {\n  source = "."\n}\n'
        b'module "d" {\n  source = "ns/name/aws"\n}\nmodule "e" {\n  source = "git::https://x.io/e.git"\n}\n'
        b'module "f" {\n  source = "github.com/o/f"\n}\nmodule "g" {\n  source = "https://x.io/g.zip"\n}\n'
    )
    assert _hcl_keys(source) == [
        "import:module+local",
        "import:module+parent",
        "import:module+dot",
        "import:module+registry",
        "import:module+git",
        "import:module+host",
        "import:module+url",
    ]


def test_hcl_where_source_stands_and_an_interpolation_have_their_own_shapes():
    source = (
        b'module "a" {\n  count = 1\n  source = "./a"\n}\n'
        b'module "b" {\n  providers = { aws = aws.e }\n  source = "./b"\n}\n'
        b'module "c" {\n  source = "${path.module}/c"\n}\n'
    )
    assert _hcl_keys(source) == [
        "import:module+after-attrs+local",
        "import:module+after-nested+local",
        "import:module+interpolated",
    ]


def test_hcl_text_that_only_looks_like_a_module_call_has_no_shape():
    source = (
        b'# module "a" {\n#   source = "./a"\n# }\nresource "r" "n" {\n  source = "./b"\n  module "c" {\n    source = "./c"\n  }\n}\n'
        b'module "d" {\n  version = "1"\n}\nvariable "v" {\n  default = "module \\"e\\" { source = \\"./e\\" }"\n}\nmodule = 1\n'
    )
    assert _hcl_keys(source) == []


def _page_keys(extract, source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(extract(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_html_script_and_link_urls_have_their_own_shapes():
    source = (
        b'<script src="a.js"></script>\n<script src="./b.js?v=1"></script>\n<script src=\'/c.js\'></script>\n'
        b'<SCRIPT SRC=d.js></SCRIPT>\n<script src="https://x.io/e.js"></script>\n<script src="{{ s }}/f.js"></script>\n'
        b'<link rel="stylesheet" href="../g.css">\n<link rel="icon" href="~/h.svg">\n<link rel=stylesheet\n href="//x.io/i.css">\n'
    )
    assert _page_keys(miner.html_shapes, source) == [
        "import:script+relative",
        "import:script+dot+query",
        "import:script+rooted+single-quoted",
        "import:script+relative+unquoted+uppercase",
        "import:script+scheme",
        "import:script+template",
        "import:link+parent",
        "import:link+app-rooted+other-rel",
        "import:link+multiline+protocol-relative",
    ]


def test_html_text_that_only_looks_like_a_load_has_no_shape():
    source = (
        b'<!-- <script src="a.js"></script> -->\n<script>var s = \'<link href="b.css">\';</script>\n'
        b'<a href="c.js">c</a>\n<img src="d.png">\n<script data-src="e.js"></script>\n<link rel="x">\n<script src=""></script>\n'
    )
    assert _page_keys(miner.html_shapes, source) == []


def test_stylesheet_load_forms_have_their_own_shapes():
    source = (
        b'@import "a.css", "b";\n@import url(c.css) screen;\n@IMPORT "./d";\n@import (reference) "e.less";\n'
        b'@use "sass:math";\n@use "../f" as g;\n@use "_h" with ($i: 1);\n@forward "j/k" show l;\n.m { @import "~n/o"; }\n'
    )
    assert _page_keys(miner.css_shapes, source) == [
        "import:@import+bare+ext+list",
        "import:@import+bare+conditions+ext+url",
        "import:@import+dot+uppercase",
        "import:@import+bare+ext+options",
        "import:@use+builtin",
        "import:@use+as+dot",
        "import:@use+bare+partial+with",
        "import:@forward+path+show",
        "import:@import+nested+package",
    ]


def test_stylesheet_text_that_only_looks_like_a_load_has_no_shape():
    source = b'// @use "a";\n/* @import "b"; */\n.c { content: "@use \'d\';"; }\n@include e;\n@use-x "f";\n'
    assert _page_keys(miner.css_shapes, source) == []


def _cob_keys(source):
    return [s.key for s in miner.cobol_shapes(source)]


def test_cobol_load_forms_have_their_own_shapes():
    assert _cob_keys(HEAD_FIXTURES["cobol"]) == [
        "import:copy",
        "import:copy+literal",
        "import:copy+library",
        "import:copy+library+suppress",
        "import:copy+replacing",
        "import:copy",
        "import:include",
        "import:include+literal",
        "import:panvalet",
        "import:panvalet",
        "import:librarian",
        "import:librarian",
    ]


def test_cobol_library_directives_are_read_only_where_they_stand():
    """#10726: `-` in column 7 continues a line, and a directive's member stands on its own line."""
    assert _cob_keys(b"000100 ++INCLUDE A.\n\t-INC B\n    ++include C\n") == [
        "import:panvalet",
        "import:librarian",
        "import:panvalet",
    ]
    assert _cob_keys(b"      -INC A\n       COMPUTE X = Y -INC Z.\n-INC\n       MOVE 1 TO X.\n++INCLUDE\n") == []


def test_cobol_call_forms_have_their_own_shapes():
    source = (
        b"       PROCEDURE DIVISION.\n       MAIN.\n"
        b"           CALL 'A'.\n           CALL B USING C ON OVERFLOW CONTINUE END-CALL.\n"
        b"           PERFORM P1 THROUGH P2 WITH TEST AFTER UNTIL X = 1.\n"
        b"           PERFORM P1 WS-N TIMES.\n           PERFORM P1 OF S1.\n"
        b"           SORT S INPUT PROCEDURE IS P1 THRU P2\n               OUTPUT PROCEDURE P3.\n"
        b"           GO P1.\n           GO TO P1 P2 DEPENDING ON I.\n"
        b"           EXEC CICS LINK PROGRAM('A') END-EXEC.\n           EXEC CICS XCTL\n"
        b"               PROGRAM (WS-A)\n           END-EXEC.\n"
    )
    assert _cob_keys(source) == [
        "call:call+literal",
        "call:call+identifier+on-exception+using",
        "call:perform+thru+until",
        "call:perform+times",
        "call:perform+qualified",
        "call:sort-procedure+input+thru",
        "call:sort-procedure+output",
        "call:go-to+without-to",
        "call:go-to+depending",
        "call:cics-link+literal",
        "call:cics-xctl+identifier",
    ]


@pytest.mark.parametrize(
    "source",
    [
        # fixed format: sequence area, comment and debugging indicators, columns 73 and on, a directive
        b"000100* CALL 'A'.\n000200/ COPY B.\n000300D    CALL 'C'.\n       MOVE 1 TO X." + b" " * 53 + b"COPY D\n",
        # a literal continued over two lines stays a literal
        b"       MOVE 'AAAA\n      -    ' CALL ''B''.' TO X.\n",
        # free format: `*>` comments and literals
        b">>SOURCE FORMAT IS FREE\n*> COPY A.\ndisplay \"call 'B'\". *> perform p\n",
        # inline PERFORM, EXIT PERFORM, GOBACK, other EXEC CICS commands and pseudo-text
        (
            b"       PERFORM UNTIL X = 1\n           EXIT PERFORM\n       END-PERFORM\n"
            b"       PERFORM 3 TIMES CONTINUE END-PERFORM\n       PERFORM VARYING I FROM 1 BY 1 UNTIL I > 2\n"
            b"       END-PERFORM.\n       GOBACK.\n       EXEC CICS RETURN END-EXEC.\n"
            b"       EXEC SQL WHENEVER SQLERROR GO TO P END-EXEC.\n       REPLACE ==CALL 'A'== BY ==CONTINUE==.\n"
        ),
    ],
)
def test_cobol_text_that_only_looks_like_a_statement_has_no_shape(source):
    assert _cob_keys(source) == []


def test_cobol_continued_words_and_free_format_are_read():
    assert _cob_keys(b"       PERF\n      -    ORM P1.\n") == ["call:perform"]
    assert _cob_keys(b"identification division.\nprocedure division.\ncall 'a'.\n") == ["call:call+literal"]


def _nim_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.nim_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_nim_import_forms_have_their_own_shapes():
    source = (
        b'import a\nimport b, c\nimport d/e\nimport f/[g, h]\nimport ./i\nimport "j"\nimport k as l\n'
        b"import m except n\nfrom o import p\nfrom q/r import s, t\ninclude u\nexport v\n"
    )
    assert _nim_keys(source) == [
        "import:import",
        "import:import+multi",
        "import:import+path",
        "import:import+bracket+path",
        "import:import+relative",
        "import:import+string",
        "import:import+as",
        "import:import+except",
        "import:from",
        "import:from+multi+path",
        "import:include",
    ]


def test_nim_call_heads_and_the_forms_that_write_them():
    source = b"proc r() =\n  a(1)\n  b.c(2)\n  d 3\n  e.f 4\n  g(1).h(2)\n  i(\n    5)\n  discard j(1)\n"
    assert _nim_keys(source) == [
        "call:name",
        "call:qualified",
        "call:name+command",
        "call:qualified+command",
        "call:name",
        "call:qualified+chained",
        "call:name+multiline",
        "call:name",
    ]


def test_nim_text_that_only_looks_like_an_import_or_a_call_has_no_shape():
    source = (
        b'# import a\n#[ include b ]#\nlet s = "import c; d(1)"\nlet importer = 1\nlet e = f\nlet g = h[0]\nexport i\n'
    )
    assert _nim_keys(source) == []


def test_nim_a_keyword_with_no_operand_has_no_import_shape():
    for source in (b"import\n", b"include\n", b"from x import\n"):
        assert _nim_keys(source) == []


def _crystal_keys(source):
    pytest.importorskip("tree_sitter_language_pack")
    return [s.key for s in sorted(miner.crystal_shapes(source), key=lambda s: (s.line, s.span or s.anchor))]


def test_crystal_import_forms_have_their_own_shapes():
    source = (
        b'require "a"\nrequire "./b"\nrequire "./c/*"\nrequire "./d/**"\n'
        b"class K\n  include M\n  extend N::O\n  include P(Int32)\nend\n"
    )
    assert _crystal_keys(source) == [
        "import:require",
        "import:require+relative",
        "import:require+relative+star",
        "import:require+relative+star",
        "import:include",
        "import:extend+scoped",
        "import:include+generic",
    ]


def test_crystal_call_heads_and_the_places_that_hold_them():
    source = (
        b"class K\n  def f(x)\n    a(1)\n    self.b(2)\n    P.c(3)\n    P::Q.d(4)\n    P.new(5)\n    @i.e(6)\n"
        b"    x.each { |y| g(y) }\n    x.h\n    j(\n      1)\n    k 2\n  end\n  def m(a = n())\n  end\nend\n"
    )
    assert _crystal_keys(source) == [
        "call:name",
        "call:self",
        "call:constant",
        "call:constant+scoped",
        "call:new",
        "call:ivar",
        "call:method+no-parens",
        "call:name+in-block",
        "call:method+no-parens",
        "call:name+multiline",
        "call:name",
        "call:name+in-default",
    ]


def test_crystal_declarations_and_text_that_only_looks_like_a_call_have_no_shape():
    source = (
        b'class K\n  getter x : Int32\n  def initialize(@x)\n  end\nend\n# a(1)\ns = "b(2)"\n'
        b"lib L\n  fun c : Int32\nend\n"
    )
    assert _crystal_keys(source) == []


def test_crystal_load_words_that_load_nothing_have_no_import_shape():
    source = b'requirement = 1\nx.require("a")\nrequire_it "b"\n# require "c"\ns = "require \\"d\\""\nrequire "#{e}"\n'
    assert [k for k in _crystal_keys(source) if k.startswith("import:")] == []


def test_makefile_include_forms_have_their_own_shapes():
    source = (
        b"include a.mk\n-include b.mk\nsinclude c.mk\ninclude d.mk e.mk\ninclude $(top)/f.mk\ninclude mk/*.mk\n"
        b"include Rules\n  include g.mk\nifdef X\ninclude h.mk\nendif\ninclude \\\n    i.mk \\\n    j.mk\n"
    )
    assert _page_keys(miner.makefile_shapes, source) == [
        "import:include",
        "import:include+optional",
        "import:include+sinclude",
        "import:include+multiple",
        "import:include+variable",
        "import:include+wildcard",
        "import:include+no-extension",
        "import:include+indented",
        "import:include+in-conditional",
        "import:include+continuation+multiple",
    ]


def test_makefile_calls_are_keyed_by_where_they_stand_and_how_they_are_written():
    source = (
        b"a:\n\t$(call f,1)\nb = $(call g)\n$(call h)\n$(eval $(call i,x))\ndefine j\n$(call k)\nendef\n"
        b"l:\n\t$(foreach x,y,$(call m,$(x)))\n\t${call n}\n\t$(call o.p)\n\t$(call q_$(r))\n\t$(call \\\n\t\ts)\n"
        b"t: $(call u)\nifeq ($(call v),1)\nendif\n"
    )
    assert _page_keys(miner.makefile_shapes, source) == [
        "call:call+in-recipe",
        "call:call+in-variable",
        "call:call",
        "call:call+in-eval",
        "call:call+in-define",
        "call:call+in-recipe+nested",
        "call:call+braces+in-recipe",
        "call:call+dotted-name+in-recipe",
        "call:call+computed-name+in-recipe",
        "call:call+continuation+in-recipe",
        "call:call+in-prerequisite",
        "call:call+in-condition",
    ]


def test_makefile_text_that_only_looks_like_an_include_or_a_call_has_no_shape():
    source = (
        b"# include a.mk\n# $(call b)\nincluded := c.mk\nX = include d.mk\ninclude:\n\techo $$(call e)\n"
        b"f:\n# $(call g)\n\t$(callers) $(subst call,h,i) call j\n"
    )
    assert _page_keys(miner.makefile_shapes, source) == []


def test_dockerfile_load_forms_have_their_own_shapes():
    source = (
        b"FROM a\nFROM r.io/b:1 AS build\nfrom build\nFROM --platform=linux/amd64 c@sha256:0\nFROM \\\n  d\n"
        b"FROM $E\nFROM scratch\nONBUILD COPY --from=build /a /b\nCOPY --from=0 /a /b\nCOPY --from=f:1 /a /b\n"
        b'COPY g.sh /b\nCOPY ["h", "/b"]\nADD https://x.io/i.tgz /b\nADD *.jar /b\n'
        b"RUN --mount=type=bind,from=build,target=/m ls\n"
    )
    assert _page_keys(miner.dockerfile_shapes, source) == [
        "import:from",
        "import:from+named+registry-path+tag",
        "import:from+lower-case+stage",
        "import:from+digest+platform",
        "import:from+continuation",
        "import:from+variable",
        "import:from+scratch",
        "import:copy-from+in-onbuild+stage",
        "import:copy-from+index",
        "import:copy-from+image",
        "import:copy-context",
        "import:copy-context+exec-form",
        "import:add-context+url",
        "import:add-context+wildcard",
        "import:run-mount-from+stage",
    ]


def test_dockerfile_text_that_only_looks_like_a_load_has_no_shape():
    source = (
        b'# FROM a\nENV FROM=b\nRUN echo "COPY --from=c"\nRUN --mount=type=cache,target=/m ls\nCOPY <<EOF /x\nhi\nEOF\n'
    )
    assert _page_keys(miner.dockerfile_shapes, source) == []


def _bat_keys(source):
    return [shape.key for shape in miner.batch_shapes(source)]


def test_batch_calls_are_keyed_by_where_they_stand_and_how_they_are_written():
    source = (
        b"call :a\n:main\nCALL :a x\nif x call :b-c\nfor %%i in (1 2) do call :d.e\necho . && call :a\n@call :a\n"
        b"if x (\n  call :a\n) else call :a\ncall ^\n  :a\ncall :%T%\n"
    )
    assert _bat_keys(source) == [
        "call:label+top-level",
        "call:label+upper-case+with-args",
        "call:label+hyphenated+in-if",
        "call:label+dotted+in-for",
        "call:label+chained",
        "call:label+at-prefix",
        "call:label+in-block",
        "call:label+in-if",
        "call:label+continuation",
        "call:label+variable",
    ]


def test_batch_script_runs_are_file_dependencies():
    source = (
        b'call a.bat\ncall b.cmd x\ncall c\ncall "%~dp0d.bat"\ncall e\\f.bat\ng.bat\nstart "" /b h.bat\n'
        b"cmd /c i.bat\ncall %J%.bat\n"
    )
    assert _bat_keys(source) == [
        "import:call-script+bat",
        "import:call-script+cmd",
        "import:call-script+no-extension",
        "import:call-script+bat+quoted+script-dir",
        "import:call-script+bat+path",
        "import:run-script",
        "import:start-script",
        "import:cmd-script",
        "import:call-script+bat+variable",
    ]


def test_batch_text_that_only_looks_like_a_call_has_no_shape():
    source = (
        b"rem call :a\n:: call b.bat\n@REM call :c\necho call :d\necho (call e.bat)\nif x echo call :f\n"
        b'goto :g\ncall :eof\ncall mvn.exe\nset H=i.bat\nset "J=call :k"\nstart "" notepad\n'
    )
    assert _bat_keys(source) == []


def _clist_keys(source):
    return [shape.key for shape in miner.clist_shapes(source)]


def _ezt_keys(source):
    return [shape.key for shape in miner.easytrieve_shapes(source)]


def test_clist_shapes_are_keyed_by_where_they_stand_and_how_they_are_written():
    source = (
        b"SYSCALL a\nsyscall b x\nIF &X = 1 THEN SYSCALL c\n  ELSE SYSCALL d\nWHEN (&X = 1) SYSCALL e\n"
        b"L1: SYSCALL f\nSYSCALL +\n  g\n%H\n%i p\n%&J\nCMD(%K)\nEXEC 'U.CLIST(L)'\nEX CLIST(&M)\n"
        b"SET &A = 1 /* a note */\n"
    )
    assert _clist_keys(source) == [
        "call:syscall",
        "call:syscall+lower-case+with-args",
        "call:syscall+in-if",
        "call:syscall+in-if",
        "call:syscall+in-select",
        "call:syscall+labelled",
        "call:syscall+continuation",
        "import:run-member",
        "import:run-member+lower-case+with-args",
        "import:run-member+variable",
        "import:run-member+operand",
        "import:exec+member+quoted",
        "import:exec+abbreviated+member+variable",
    ]


def test_clist_text_that_only_looks_like_a_call_has_no_shape():
    source = (
        b"/* SYSCALL a */\n/* %B */ SET &A = 1\n/* open to the end of the line SYSCALL c\n"
        b"/* continued +\n SYSCALL d */\nWRITE SYSCALL e\nWRITENR %F\nSETMSG MSG('%G')\nGOTO H\n"
        b"SET &A = &STR(%I)\nSET &B = 100%\n"
    )
    assert _clist_keys(source) == []


def test_easytrieve_shapes_are_performs_calls_and_macros():
    source = (
        b"  PERFORM CALC-PAY\n  perform a\nPERFORM +\n  B\n  CALL SUBPGM\n  CALL SUBPGM USING (A)\n"
        b"%MAC\n%mac P1 P2.\n  IF X EQ 1. PERFORM C. END-IF\n"
    )
    assert _ezt_keys(source) == [
        "call:perform+hyphenated",
        "call:perform+lower-case",
        "call:perform+continuation",
        "call:call",
        "call:call+using",
        "import:macro",
        "import:macro+lower-case+with-args",
        "call:perform",
    ]


def test_easytrieve_comments_literals_and_sql_have_no_shape():
    source = (
        b"* PERFORM A\n  * %B\n  DISPLAY 'PERFORM C %D'\n  SQL SELECT CALL X\n  EXEC SQL CALL Y\n  CALC-PAY = 1\n"
        b"  END-PERFORM\n"
    )
    assert _ezt_keys(source) == []


def test_files_named_without_a_suffix_are_found_by_name(tmp_path):
    for name in ("Makefile", "GNUmakefile", "Kbuild", "a.mk", "Makefile.bak", "notes.txt"):
        (tmp_path / name).write_bytes(b"include x.mk\n")
    suffixes = miner.EXTRACTORS["makefile"][0]
    found = sorted(path.name for path in tmp_path.iterdir() if miner.named_by(path, suffixes))
    assert found == ["GNUmakefile", "Kbuild", "Makefile", "a.mk"]


CALL_FIXTURES = {
    "makefile": b"a:\n\t$(call f,1)\n",
    "html": b'<script src="a.js"></script>\n',  # no calls: a load stands in
    "css": b'@use "a";\n',
    "hcl": b'module "a" {\n  source = "./a"\n}\n',  # no calls: the source of a module block stands in
    "cobol": b"       CALL 'a'.\n",
    "nim": b"proc r() =\n  a(1)\n  b.c(2)\n  d 3\n  g(1).h(2)\n  i(\n    5)\n",
    "ada": b"package body P is\n  procedure R is\n  begin\n    A;\n    B (1);\n    Q.C;\n    X := E (3) + Q.F (4);\n    G (1,\n      2);\n  end R;\nend P;\n",
    "matlab": b"function f(o)\n  a(1);\n  o.b(2);\n  p.q.c(3);\n  d(1).e(2);\n  g = @(t) h(t);\n  j(1, ...\n    2);\nend\n",
    "crystal": b"class K\n  def f(x)\n    a(1)\n    self.b(2)\n    P.c(3)\n    P.new(4)\n    x.each { |y| g(y) }\n    h(\n      5)\n  end\nend\n",
    "groovy": b"class K {\n  def f() {\n    a(1)\n    this.b(2)\n    P.c(3)\n    new D(4)\n    x.each { e(it) }\n    g(\n      5)\n  }\n}\n",
    "r": b"f <- function() {\n  a(1)\n  B::c(2)\n  x$d(3)\n  y |> e()\n  library(g)\n  h(\n    4)\n}\n",
    "fsharp": b"let f () =\n  a 1 2\n  B.c 2\n  3 |> d\n  new E(1)\n  g\n    4\n",
    "ocaml": b"let f () =\n  a 1;\n  B.c 2;\n  3 |> d;\n  e ~x:1 2;\n  g\n    4\n",
    "julia": b'a()\nB.c()\nd.(x)\n@e f\nx |> g\nh"s"\n',
    "erlang": b"f(X) -> a(), b:c(), ?D(X), fun e/1, fun g:h/2, X:i().\n",
    "elixir": b"a(1)\nM.b()\n:c.d()\nx |> e\nf.(2)\ng(&H.i/1)\n",
    "haskell": b"f n = g n\nh = do\n  M.act\n  a `b` c\n  d $ e\n",
    "apex": b"class P {\n  void f() {\n    g();\n    a.b();\n    a.b().c();\n    new G(1);\n    this.g();\n  }\n}\n",
    "fortran": b"subroutine f\n  call g\n  x = h(1)\n  call a%b()\nend\n",
    "tcl": b"proc f {} {\n    g\n    set a [h]\n    ns::i\n    $o j\n    k; l\n}\n",
    "solidity": b"contract P {\n    function f() public {\n        g();\n        a.b();\n    }\n}\n",
    "objective-c": b"@implementation P\n- (void)f {\n    g();\n    [self a];\n}\n@end\n",
    "powershell": b"function f {\n    Get-Thing\n    $a.b()\n    [A]::c()\n    Run-It `\n        1\n}\n",
    "shell": b"f() {\n    g\n}\n",
    "python": b"f()\na.b()\na.b().c()\nFoo(1)\nrun(\n    1,\n)\n",
    "javascript": b"f();\na.b();\na.b().c();\nnew Foo(1);\nrun(\n  1,\n);\ntag`x`;\na.tag`y`;\n",
    "typescript": b"f<T>();\na.b();\na!.b().c();\nnew Foo<T>(1);\nrun(\n  1,\n);\na.tag`y`;\n",
    "ruby": b"f()\na.b\na.b.c\nFoo.new(1)\nrun(\n  1\n)\n",
    "rust": b"fn f() {\n    g();\n    a::b();\n    a.b();\n    a.b().c();\n    self.g();\n    run(\n      1);\n}\n",
    "kotlin": (
        b"class P {\n  fun f() {\n    g()\n    a.b()\n    a?.b()\n    a.b().c()\n    this.g()\n    G(1)\n    run(\n      1)\n  }\n}\n"
    ),
    "swift": (
        b"class P {\n  func f() {\n    g()\n    a.b()\n    a?.b()\n    a.b().c()\n    self.g()\n    G(1)\n    run { 1 }\n"
        b"    run(\n      1)\n  }\n}\n"
    ),
    "scala": (
        b"class P {\n  def f(): Unit = {\n    g()\n    a.b()\n    a.b().c()\n    this.g()\n    super.g()\n    new G(1)\n"
        b"    g[Int](1)\n    a plus 1\n    run { 1 }\n    run(\n      1)\n  }\n}\n"
    ),
    "lua": (
        b'local function f()\n  g()\n  a.b()\n  a:b()\n  self:g()\n  a.b():c()\n  g{1}\n  g"s"\n  g(\n    1)\nend\n'
        b"xs.map(function() g() end)\n"
    ),
    "dart": (
        b"class P {\n  void f() {\n    g();\n    a.b();\n    a?.b();\n    a..b();\n    this.g();\n    super.g();\n"
        b"    new G(1);\n    const H(1);\n    g(\n      1);\n    a.b().c();\n    xs.map((e) => g(e));\n  }\n}\n"
    ),
    "zig": (
        b"fn f(self: *S) void {\n    g();\n    a.b();\n    self.g();\n    a.b().c();\n    .init();\n"
        b"    @intCast(1);\n    @call(.auto, g, .{});\n    g(\n        1,\n    );\n}\n"
    ),
    "perl": b"sub f {\n    g();\n    A::g();\n    $a->b;\n    $a->b->c;\n    A->new(1);\n    g(\n      1);\n}\n",
    "csharp": (
        b"class P {\n  void f() {\n    g();\n    a.b();\n    a?.b();\n    a.b().c();\n    this.g();\n    base.g();\n"
        b"    new G(1);\n    run(\n      1);\n  }\n}\n"
    ),
    "php": (
        b"<?php\nclass P {\n  function f() {\n    g();\n    \\a\\g();\n    $a->b();\n    $a?->b();\n    $a->b()->c();\n"
        b"    $this->g();\n    A::b();\n    self::g();\n    new G(1);\n    $f(1);\n    run(\n      1);\n  }\n}\n"
    ),
    "scheme": b"(define (f)\n  (g)\n  ((h 1) 2)\n  (let loop ((n 1)) (loop n))\n  (run\n    1))\n(define w (lambda () (g)))\n(g)\n",
    "c": b"int f(void) {\n  g();\n  a.b();\n  p->b();\n  h(1)(2);\n  (*fp)(3);\n  run(\n    1);\n}\n",
    "cpp": (
        b"int f() {\n  g();\n  a.b();\n  p->b();\n  h(1)(2);\n  (*fp)(3);\n  ns::g();\n  mk<int>(1);\n"
        b"  a.tpl<int>();\n  run(\n    1);\n}\n"
    ),
    "java": b"class P {\n  void f() {\n    g();\n    a.b();\n    a.b().c();\n    this.g();\n    new G(1);\n    run(\n      1);\n  }\n}\n",
    "go": b"package p\nfunc f() {\n\tg()\n\ta.b()\n\ta.b().c()\n\tgo g()\n\tdefer a.b()\n\tfunc() { g() }()\n\th[0](1)\n\trun(\n\t\t1,\n\t)\n}\n",
}
# MicroPython is read by the python grammar and its queries, so it is checked on the same source.
CALL_FIXTURES["embedded_python"] = CALL_FIXTURES["python"]


def _paths(tmp_path, lang, sources):
    paths = []
    for number, source in enumerate(sources):
        path = tmp_path / f"{number}{miner.EXTRACTORS[lang][0][0]}"
        path.write_bytes(source)
        paths.append(path)
    return paths


@pytest.mark.parametrize("lang", TAGGED)
def test_every_tags_reference_has_a_shape(lang, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    source = CALL_FIXTURES[lang]
    references = miner.tags_references(source, lang)
    assert len(references) >= 5
    seen, unpaired = miner.tags_check(_paths(tmp_path, lang, [source]), lang)
    assert unpaired == {}
    assert sum(seen.values()) == len(references)


_SLOW_TAGS = pytest.mark.slow(
    reason="tags-checks every typescript catalog fixture in one parse pass; 16s on a CI runner"
)


@pytest.mark.parametrize("lang", [pytest.param(x, marks=_SLOW_TAGS) if x == "typescript" else x for x in TAGGED])
def test_no_catalog_fixture_holds_a_call_the_miner_does_not_see(lang, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    suffixes = miner.EXTRACTORS[lang][0]
    sources = [t.encode() for c in CATALOGS[lang] for name, t in c["files"].items() if name.endswith(suffixes)]
    _, unpaired = miner.tags_check(_paths(tmp_path, lang, sources), lang)
    assert [key for key in unpaired if key[1] == "UNSEEN"] == []


def test_a_call_the_extractor_drops_is_reported_unseen(tmp_path, monkeypatch):
    pytest.importorskip("tree_sitter_language_pack")
    suffixes, extract = miner.EXTRACTORS["python"]
    monkeypatch.setitem(
        miner.EXTRACTORS, "python", (suffixes, lambda source: [s for s in extract(source) if s.key != "call:name"])
    )
    seen, unpaired = miner.tags_check(_paths(tmp_path, "python", [b"f()\na.b()\n"]), "python")
    assert seen == {"call:attribute": 1}
    assert unpaired == {("call/identifier", "UNSEEN"): 1}
    assert "1 have a shape, 1 do not" in miner.tags_report(seen, unpaired)


def test_ruby_words_that_are_not_counted_are_named(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    _, unpaired = miner.tags_check(_paths(tmp_path, "ruby", [b"def f\n  raise ArgumentError\nend\n"]), "ruby")
    assert list(unpaired) == [("call/identifier", "`raise` is not counted as a call")]


# ------------------------------------------------------------------------------------------------ tokens

# Every import and decorator form the extractors key, per language: one head token each.
HEAD_FIXTURES = {
    "dockerfile": (
        b"FROM a\nFROM b:1 AS build\nfrom build\nONBUILD COPY --from=build /a /b\nCOPY --from=0 /a /b\n"
        b"COPY g.sh /b\nADD i.tgz /b\nRUN --mount=type=bind,from=build,target=/m ls\n# FROM j\n"
    ),
    "makefile": (
        b"include a.mk\n-include b.mk\nsinclude c.mk\ninclude d.mk e.mk\ninclude $(top)/f.mk\ninclude Rules\n"
        b"  include g.mk\nifdef X\ninclude h.mk\nendif\n# include i.mk\nincluded := j\n"
    ),
    "html": (
        b'<script src="a.js"></script>\n<script src="./b.js"></script>\n<script src="../c.js"></script>\n'
        b'<SCRIPT SRC="/d.js"></SCRIPT>\n<link rel="stylesheet" href="e.css">\n<link rel="icon" href="f.svg" />\n'
        b'<link rel=stylesheet href=g.css>\n<script\n type="module"\n src="h.js"></script>\n'
    ),
    "css": (
        b'@import "a";\n@import url(b.css);\n@import "c", "d";\n@IMPORT "e";\n@use "f";\n@use "g" as h;\n'
        b'@forward "i";\n@media print {\n  @import "j";\n}\n'
    ),
    "cobol": (
        b"       COPY A.\n       COPY 'B'.\n       COPY C OF L.\n       COPY D IN L SUPPRESS.\n"
        b"       COPY E REPLACING ==:P:== BY ==Q==.\n       01 F PIC X. COPY F.\n"
        b"       EXEC SQL INCLUDE G END-EXEC.\n       EXEC SQL\n           INCLUDE 'H'\n       END-EXEC.\n"
        b"++INCLUDE I\n       ++INCLUDE J.\n-INC K\n       -INC L\n"
    ),
    "hcl": (
        b'module "a" {\n  source = "./a"\n}\nmodule "b" {\n  source = "../b"\n}\nmodule "c" {\n  source = "."\n}\n'
        b'module "d" {\n  source = "ns/d/aws"\n}\nmodule "e" {\n  source = "git::https://x.io/e.git"\n}\n'
        b'module "f" {\n  source = "github.com/o/f"\n}\nmodule "g" {\n  source = "https://x.io/g.zip"\n}\n'
        b'module "h" {\n  count = 1\n  source = "./h"\n}\nmodule "i" {\n  source = "${path.module}/i"\n}\n'
    ),
    "nim": (
        b'import a\nimport b, c\nimport d/e\nimport f/[g, h]\nimport ./i\nimport "j"\nimport k as l\n'
        b"import m except n\nfrom o import p\nfrom q/r import s, t\ninclude u\nexport v\n# import w\n"
        b'let s = "import x"\nlet importer = 1\n'
    ),
    "ada": b"with A;\nwith B.C, D;\nlimited with E;\nprivate with F;\nWITH G;\nlimited private with H.I;\nwith J, K, L;\nwith M.N;\npackage P is\nend P;\n",
    "matlab": b"import a.B\nimport a.b.*\nimport c.D e.F\nimport l.M; import n.O\nimport P\nfunction f()\n  import g.H\n  import q.R s.*\nend\nimportant = 1;\n% import i.J\n",
    "crystal": (
        b'require "a"\nrequire "./b"\nrequire "./c/*"\nrequire "./d/**"\nrequire "e/f"\n# require "g"\ns = "require \\"h\\""\n'
        b"class K\n  include M\n  extend N::O\n  include P(Int32)\n  extend Q\n  def requirement\n  end\nend\n"
    ),
    "groovy": (
        b'import a.B\nimport static a.C.d\nimport a.E as F\n// import a.G\ndef s = "import a.H"\n'
        b'evaluate(new File("j.groovy"))\nloadScript(new File("k.groovy"))\nrunScript(new File("l.groovy"))\n'
        b"load 'm.groovy'\napply from: 'n.gradle'\ndef important = 1\nimport a.o.*\n"
    ),
    "r": (
        b'library(a)\nlibrary("b")\nbase::require(c)\nrequireNamespace("d")\nloadNamespace("e")\n'
        b'source("f.R")\nlibrary(g, character.only = TRUE)\nsource("h.R", local = TRUE)\n'
        b"k <- function() {\n  library(l)\n}\nif (!require(m)) stop()\nsuppressMessages(library(n))\n"
        b'# library(o)\ns <- "source(p)"\n'
    ),
    "fsharp": b'namespace N\nopen A\nopen type B.C\nopen G.H\nopen type I\nopen Z\nmodule M =\n  open D\n  open J\n  open K.L\n// open E\nlet s = "open F"\n',
    "ocaml": (
        b"open A\nopen! B\ninclude C\nlet f () =\n  let open D in\n  d ()\nmodule type S = sig\n  open E\n  include F\nend\n"
        b"open I.J\nmodule K = struct\n  open L\n  include M\nend\n"
        b'(* open G *)\nlet s = "include H"\n'
    ),
    "julia": (
        b'using A\nimport B\nusing C: c\nimport D as E\nusing F, G\nusing .H\ninclude("i.jl")\n'
        b'Base.include(Main, "j.jl")\nmodule K\ninclude(l)\nend\n# using M\n'
    ),
    "erlang": (
        b'-include("a.hrl").\n-include_lib("b/c.hrl").\n-import(d, [e/1]).\n-behaviour(f).\n-behavior(g).\n'
        b'-behaviour(?H).\n-ifdef(I).\n-include("j.hrl").\n-endif.\n-import(k,\n  [l/1]).\n%% -include("m.hrl").\n'
    ),
    "elixir": (
        b"alias A\nalias B.{C, D}\nalias E, as: F\nimport G\nimport H, only: [h: 1]\nrequire I\nuse J\n"
        b"use K, a: 1\n# alias L\n"
    ),
    "haskell": (
        b"import A\nimport B (b)\nimport C hiding (c)\nimport qualified D as E\nimport F qualified\n"
        b'import "p" G\nimport {-# SOURCE #-} H\nimport safe I\n-- import J\n'
    ),
    "apex": (
        b"class P {\n  void f(String n) {\n    Type.forName('A');\n    TYPE.FORNAME('B');\n"
        b"    type.forname('C');\n    System.Type.forName('D');\n    Type.forName('', 'E');\n"
        b"    Type.forName('ns', 'F');\n    Type.forName('G.H');\n    Type.forName(\n      'I');\n  }\n}\n"
    ),
    "fortran": (
        b'#include "a.h"\n#include <b.h>\nsubmodule (c) d\n  use e\n  use, intrinsic :: f\n  use g, only: h\n'
        b"  USE i, j => k\n  include 'l.inc'\ncontains\n  subroutine m\n    use n\n  end subroutine m\n"
        b"end\n"
    ),
    "tcl": (
        b"package require a\npackage require b 1.0\npackage require -exact c 2\nsource d.tcl\n"
        b"source -encoding utf-8 e.tcl\nsource [file join $dir f.tcl]\nload ./h.so\n"
        b"if {1} {\n    package require i\n}\ncatch {package require j}\n"
    ),
    "objective-c": (
        b'#import <A/A.h>\n#import "b.h"\n#import "../c.h"\n#import HDR\n#include <d.h>\n#include "e.h"\n'
        b"#include HDR2\n@import F;\n@import G.H;\n#if __has_include(<i.h>)\n#import <i.h>\n#endif\n"
        b'@class J;\n@protocol K;\nstatic NSString *s = @"#import l";\n// @import M;\n'
    ),
    "powershell": (
        b"#Requires -Modules A\nusing module ./b.psm1\nusing namespace C.D\nusing assembly e.dll\nImport-Module F\n"
        b'ipmo ./g.psm1\n. ./h.ps1\n. $PSScriptRoot/i.ps1\n. "$PSScriptRoot/j.ps1"\n'
        b". (Join-Path $PSScriptRoot 'k.ps1')\nimport-module -Name L\n"
    ),
    "shell": (
        b'source a.sh\n. ./b.sh\nsource ../c.sh\nsource "$D/e.sh"\n. "$(dirname "$0")/f.sh"\nsource ~/g\n. /etc/h\n'
        b"builtin source i.sh\nif true; then\n    command . j.sh\nfi\n"
    ),
    "python": (
        b"from __future__ import annotations\n"
        b"import os, sys as s\nimport a.b\nfrom a import b\nfrom . import c\nfrom ..d import e as f\n"
        b"from g import *\nfrom h import (\n    i,\n)\n"
        b"def f():\n    from j import k\n    __import__('l')\n    importlib.import_module('m')\n"
        b"@bare\n@a.bare\n@call(1)\n@a.call()\nclass C:\n    pass\n"
    ),
    "javascript": (
        b"import a from './a';\nimport { b as c } from 'b';\nimport * as d from '../d';\nimport 'e';\n"
        b"export { f } from './f';\nexport * from './g';\nexport * as h from './h';\n"
        b"const i = require('i');\nconst { j } = require(`j${x}`).k;\n"
        b"async function l() {\n  await import('./l');\n  import(name);\n}\n"
        b"class C {\n  @bare m() {}\n  @a.bare n() {}\n  @call() o() {}\n}\n"
    ),
    "typescript": (
        b"import type { A } from './a';\nimport b = require('b');\nexport type { C } from './c';\n"
        b"let d: typeof import('d');\nconst e = require('e');\n"
        b"@bare\n@call()\nclass F {\n  @a.bare g: string;\n}\n"
    ),
    "ruby": (
        b"require 'a'\nrequire_relative('../b')\nload './c.rb'\nautoload :D, 'd'\nKernel.require 'e'\n"
        b"require File.join(x, 'f')\nclass G\n  include H\n  extend I::J\n  prepend(K)\nend\n"
    ),
    "rust": (
        b"use a::B;\npub use a::{b, c as d};\nuse a::*;\nuse crate::x;\nuse self::y;\nuse super::z;\nmod m;\npub mod n;\n"
        b"extern crate e;\n"
    ),
    "kotlin": b"import a.B\nimport a.b.C\nimport a.*\nimport a.b.*\nimport a.C as D\nimport a.b.E as F\nimport a.G\nimport a.b.H\nimport a.I.*\nimport a.b.J.*\nclass P\n",
    "swift": (
        b"import A\nimport a.b\n@testable import B\n@_exported import C\nimport struct A.S\nimport class a.C\nimport func A.f\n"
        b"import enum a.b.E\nimport protocol A.P\nclass P {}\n"
    ),
    "scala": b"import a.B\nimport a.b.C\nimport a._\nimport a.b.{D, E => F}\nimport a.G as H\nimport a.given\nimport a.b.D\nimport a.b.Q.R\nimport a.b._\nclass P\n",
    "lua": (
        b'local a = require("a.b")\nlocal c = require "c"\nlocal d = require("d")\ndofile("e.lua")\ndofile "f.lua"\n'
        b'local g = loadfile("g.lua")\nloadfile("h.lua")\nlocal i = require("i.j")\nrequire "k"\n'
    ),
    "dart": (
        b"import 'a.dart';\nimport 'package:p/b.dart' as b;\nimport 'dart:io';\nimport 'c.dart' show X;\n"
        b"import 'd.dart' deferred as d;\nimport 'e.dart' if (dart.library.io) 'f.dart';\nexport 'g.dart';\n"
        b"export 'h.dart' hide Z;\npart 'i.dart';\nclass P {}\n"
    ),
    "zig": (
        b'const a = @import("a.zig");\nconst b = @import("b/c.zig").D;\nconst std = @import("std");\n'
        b'const m = @import("mod");\nconst z = @import("p.zon");\npub usingnamespace @import("u.zig");\n'
        b'const c = @cImport({\n    @cInclude("x.h");\n    @cInclude("y.h");\n});\n'
        b'fn f() void {\n    _ = @import("f.zig");\n}\ntest "t" {\n    _ = @import("t.zig");\n}\n'
    ),
    "perl": (
        b"use strict;\nuse A::B;\nuse C qw(d);\nuse E 1.5 ();\nno warnings;\nrequire F;\nrequire G::H;\n"
        b'require "i.pl";\ndo "j.pl";\nuse parent -norequire, "K";\nuse base qw(L);\n'
        b"sub f {\n    my @x = @_;\n    eval { require M };\n}\n"
    ),
    "csharp": b"using A.B;\nusing a.b.C;\nusing static A.C;\nusing static a.b.C;\nusing D = A.E;\nusing G = a.b.H;\nglobal using F;\nglobal using static A.C;\nclass P {}\n",
    "php": (
        b"<?php\nnamespace N;\nuse a\\B;\nuse a\\B as C;\nuse a\\{D, E as F};\nuse function a\\f;\nuse const a\\K;\n"
        b"use a\\G, a\\H;\nrequire_once __DIR__ . '/a.php';\nrequire 'b.php';\ninclude 'c.php';\ninclude_once $d;\n"
        b"class P {\n  use T;\n  function f() {}\n}\n"
    ),
    "scheme": (
        b'(import (a b) (only (c d) e))\n(use-modules (f g))\n(define-module (h)\n  #:use-module (i j))\n(load "k.scm")\n'
        b'(include "l.scm")\n(include-library-declarations "m.scm")\n(require "n.scm")\n(use-modules ((o p) #:select (q)))\n'
    ),
    "c": (
        b'#include <a.h>\n#include <sub/a.h>\n#include "b.h"\n#include "sub/c.h"\n#include "../d.h"\n'
        b'#include MAC\n#include <e.h>\n#include "f.h"\nint f(void) { return 0; }\n'
    ),
    "cpp": (
        b'#include <a.h>\n#include <sub/a.h>\n#include "b.h"\n#include "sub/c.h"\n#include "../d.h"\n'
        b'#include MAC\n#include <e.h>\n#include "f.h"\nint f(void) { return 0; }\n'
    ),
    "java": (
        b"import a.B;\nimport static a.B.c;\nimport a.*;\nimport static a.B.*;\nimport a.b.C;\nimport a.b.*;\n"
        b"import static a.b.C.d;\nimport static a.b.*;\nclass P {}\n"
    ),
    "solidity": (
        b'import "./A.sol";\nimport "../B.sol" as B;\nimport {C} from "@s/p/C.sol";\nimport {D, E as F} from "d/D.sol";\n'
        b'import * as G from "./G.sol";\nimport {\n    H\n} from "../H.sol";\nimport "I.sol"; import "J.sol";\ncontract P {}\n'
    ),
    "go": (
        b'package p\nimport "a"\nimport b "b/c"\nimport . "d"\nimport _ "e"\nimport `f`\nimport "C"\n'
        b'import (\n\t"g"\n\th "i"\n)\nimport (\n)\n'
    ),
}
HEAD_FIXTURES["embedded_python"] = HEAD_FIXTURES["python"]
HEAD_FIXTURES["glsl"] = (
    b'#include <a.glsl>\n#include "b.glsl"\n#include "c/d.glsl"\n#include <e/f.glsl>\n'
    b'#include MAC\n#include "g.glsl"\n#include <h.glsl>\nvoid main() {}\n#include "i.glsl"\n'
)


@pytest.mark.parametrize("lang", PARSED)
def test_every_import_and_decorator_shape_is_confirmed_by_its_own_token(lang, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    source = HEAD_FIXTURES[lang]
    keys = [s.key for s in miner.EXTRACTORS[lang][1](source) if s.key.startswith(("import:", "decorator:"))]
    assert len(keys) >= 8
    seen, unpaired = miner.token_check(_paths(tmp_path, lang, [source]), lang)
    assert unpaired == {}
    assert seen == Counter(keys)


@pytest.mark.parametrize("lang", PARSED)
def test_an_import_or_decorator_the_extractor_drops_is_reported_unseen(lang, tmp_path, monkeypatch):
    pytest.importorskip("tree_sitter_language_pack")
    suffixes, extract = miner.EXTRACTORS[lang]
    source = HEAD_FIXTURES[lang]
    expected = len(miner.head_tokens(source, lang))
    monkeypatch.setitem(miner.EXTRACTORS, lang, (suffixes, lambda s: [x for x in extract(s) if x.anchor is None]))
    seen, unpaired = miner.token_check(_paths(tmp_path, lang, [source]), lang)
    assert seen == {}
    assert {reason for _, reason in unpaired} == {"UNSEEN"}
    assert sum(unpaired.values()) == expected


@pytest.mark.parametrize("lang", PARSED)
def test_no_catalog_fixture_holds_an_import_or_decorator_the_miner_does_not_see(lang, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    suffixes = miner.EXTRACTORS[lang][0]
    sources = [t.encode() for c in CATALOGS[lang] for name, t in c["files"].items() if name.endswith(suffixes)]
    _, unpaired = miner.token_check(_paths(tmp_path, lang, sources), lang)
    assert [key for key in unpaired if key[1] == "UNSEEN"] == []


@pytest.mark.parametrize(
    ("lang", "source", "structure", "reason"),
    [
        ("makefile", b"include:\n", "include/ERROR", "a name here: no file is included"),
        (
            "dockerfile",
            b"RUN ls\n",
            "RUN/run_instruction",
            "a RUN with no `--mount=...from=`: it reads no stage or image",
        ),
        (
            "dockerfile",
            b"COPY <<EOF /x\nhi\nEOF\n",
            "COPY/copy_instruction",
            "the source is an inline here-document: no file is read",
        ),
        ("python", b"x = a @ b\n", "@/binary_operator", "`@` as an operator"),
        ("python", b"x = import_module\n", "import_module/assignment", "`import_module` is named, not called"),
        ("javascript", b"x = import.meta.url;\n", "import/meta_property", "`import.meta` loads no module"),
        ("javascript", b"require.resolve('a');\n", "require/member_expression", "`require` is named, not called"),
        ("typescript", b"import A = B.C;\n", "import/import_alias", "a namespace alias loads no module"),
        (
            "haskell",
            b'foreign import ccall "m" c_m :: Int -> IO ()\n',
            "import/foreign_import",
            "a foreign import binds a foreign symbol: it loads no module",
        ),
        ("elixir", b"f(require)\n", "require/arguments", "`require` is a name here, not a directive"),
        ("elixir", b"def use(x), do: x\n", "use/call", "the head a definition declares"),
        ("elixir", b"use()\n", "use/call", "no operand: no module is named"),
        ("dart", b"var part = 1;\n", "part/initialized_identifier", "`part` is a name here, not a directive"),
        (
            "dart",
            b"@override\nvoid f() {}\n",
            "@/annotation",
            "an annotation is metadata: it loads no module and is no call",
        ),
        (
            "zig",
            b"const m = @import(name);\n",
            "@import/builtin_function",
            "the argument is not one string literal: no module is named",
        ),
        ("lua", b"local x = require\n", "require/expression_list", "`require` is named, not called"),
        (
            "lua",
            b"require(name)\n",
            "require/function_call",
            "the argument is not one string literal: no module is named",
        ),
        ("ruby", b"def include(a)\nend\n", "include/method", "a method definition"),
        ("ruby", b"YAML.load(a)\n", "load/call", "a method with a receiver, not a load or mixin"),
        ("ruby", b"include Module.new\n", "include/call", "the mixin's argument is not a constant"),
        ("ruby", b"x = load\n", "load/assignment", "`load` is named, not called"),
        ("rust", b"m!(use a::b;);\n", "use/token_tree", "a word inside a macro body is not parsed as code"),
        (
            "rust",
            b"fn f() -> impl Iterator + use<'a> {}\n",
            "use/use_bounds",
            "`use<..>` names captured generics, loads no module",
        ),
        (
            "php",
            b"<?php\n$f = function () use ($x) { return $x; };\n",
            "use/anonymous_function_use_clause",
            "a closure's `use (...)` binds variables, loads no file",
        ),
        (
            "scheme",
            b"(define (import x) x)\n",
            "import/list",
            "a signature or binding names it, it is no form",
        ),
        ("scheme", b"(map load (list 1))\n", "load/list", "`load` is a name or an argument, not a form head"),
        (
            "c",
            b"int a[] = {\n#include <a.h>\n};\n",
            "#include/ERROR",
            "the grammar did not parse the directive (a syntax error in the file)",
        ),
        (
            "cpp",
            b"int a[] = {\n#include <a.h>\n};\n",
            "#include/ERROR",
            "the grammar did not parse the directive (a syntax error in the file)",
        ),
        (
            "csharp",
            b"class P { void f() { using var r = new R(); } }\n",
            "using/local_declaration_statement",
            "a `using` statement or declaration disposes a resource, loads no file",
        ),
        (
            "csharp",
            b"class P { void f() { using (var q = new Q()) { } } }\n",
            "using/using_statement",
            "a `using` statement or declaration disposes a resource, loads no file",
        ),
        (
            "ada",
            b"package P is\n  procedure R (X : Integer) with Pre => X > 0;\nend P;\n",
            "with/aspect_specification",
            "an aspect specification: no unit is loaded",
        ),
        (
            "hcl",
            b'module "m" {\n  version = "1"\n}\n',
            "module/block",
            "a module block with no `source`: nothing is named",
        ),
        ("nim", b"import\n", "import/ERROR", "the grammar did not parse the statement: no module is named"),
        ("cobol", b"      * COPY A.\n", "copy/text", "inside a comment"),
        ("cobol", b"       DISPLAY 'x'. *> INCLUDE A\n", "include/text", "inside a comment"),
        ("cobol", b"       MOVE 'COPY A.' TO B.\n", "copy/text", "inside a literal"),
        (
            "cobol",
            b"       MOVE 1 TO B." + b" " * 53 + b"COPY A\n",
            "copy/text",
            "in the identification area, columns 73 and on",
        ),
        ("cobol", b"       COPY\n      * end\n", "copy/text", "no operand: no member is named"),
        ("cobol", b"-INC\n       MOVE 1 TO X.\n", "-inc/text", "no operand: no member is named"),
        ("cobol", b"++INCLUDE\n       MOVE 1 TO X.\n", "include/text", "no operand: no member is named"),
        ("cobol", b"      -INC A\n", "-inc/text", "not where a library-manager directive stands"),
        ("matlab", b"import\n", "import/command", "no operand: no class or package is named"),
        ("crystal", b"require = 1\n", "require/ERROR", "`require` is a name here, not a statement"),
        ("groovy", b"def load = 1\n", "load/unit", "`load` loads a file only as a statement with a literal path"),
        ("r", b"library <- 1\n", "library/binary_operator", "`library` is named, not called"),
        ("r", b"f(source = 2)\n", "source/argument", "`source` is named, not called"),
        ("r", b"x$require\n", "require/extract_operator", "`require` is named, not called"),
        ("r", b"quote(library(a))\n", "library/call", "quoted code is data, not run"),
        ("r", b"library()\n", "library/call", "no operand: no package or file is named"),
        ("rust", b"mod inline { fn q() {} }\n", "mod/mod_item", "an inline module loads no file"),
        ("rust", b'extern "C" { fn c(); }\n', "extern/extern_modifier", "`extern` ABI or block loads no crate"),
        ("perl", b"use v5.36;\n", "use/use_version_statement", "a version requirement loads no module"),
        ("perl", b"require 5.006;\n", "require/require_version_expression", "a version requirement loads no module"),
        ("perl", b"do { 1 };\n", "do/do_expression", "`do` runs a block: no file is loaded"),
        ("perl", b"require $f;\n", "require/require_expression", "the operand is an expression: no module is named"),
        ("perl", b'do "$d/a.pl";\n', "do/eval_expression", "the string interpolates: no module is named"),
        ("shell", b'source "$f"\n', "source/command_name", "the operand is an expression: no file is named"),
        ("shell", b".\n", "./command_name", "no operand: no file is named"),
        (
            "powershell",
            b"Import-Module $path\n",
            "import-module/command",
            "the operand is an expression: no module is named",
        ),
        ("powershell", b"$m | Import-Module\n", "import-module/command", "no operand: no module is named"),
        (
            "powershell",
            b". $script\n",
            "./command_invokation_operator",
            "the operand is an expression: no file is named",
        ),
        ("powershell", b". Get-Thing\n", "./command_invokation_operator", "the operand is no script file"),
        (
            "powershell",
            b". { 1 }\n",
            "./command_invokation_operator",
            "a script block runs in the current scope: no file is loaded",
        ),
        (
            "fortran",
            b"submodule (a) b\nend submodule b\n",
            "submodule/end_submodule_statement",
            "`end submodule` closes a unit, loads nothing",
        ),
    ],
)
def test_a_token_that_heads_nothing_is_named(lang, source, structure, reason, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    _, unpaired = miner.token_check(_paths(tmp_path, lang, [source]), lang)
    assert unpaired == {(structure, reason): 1}


@pytest.mark.parametrize(
    ("lang", "source"),
    [
        ("python", b'# import a\n# @b\nx = \'import c\'\ny = """\n@d\n"""\n'),
        ("javascript", b"// import a\n/* @b require('c') */\nx = 'import d';\ny = `@e from f`;\n"),
        ("typescript", b"// import a\nx = \"require('b')\";\ny.import(1);\n"),
        ("ruby", b"# require 'a'\nx = \"include B\"\ny = :require\nz = { load: 1 }\n"),
        (
            "scheme",
            b'; (import (a b))\n(define s "(load \\"a.scm\\")")\n#;(include "b.scm")\n(define import-count 1)\n(display \'(import (c d)))\n',
        ),
        ("csharp", b'// using A.B;\nclass P { string s = "using A.B;"; int usingCount; int using_it; }\n'),
        ("php", b"<?php\n// use a\\B;\n$s = 'use a\\B; require \"c.php\";';\n$use_it = 1;\n$require = 2;\n"),
        ("c", b'// #include <a.h>\n/* #include "b.h" */\nconst char *s = "#include <c.h>";\n'),
        ("cpp", b'// #include <a.h>\n/* #include "b.h" */\nconst char *s = "#include <c.h>";\n'),
        ("rust", b'// use a::B;\nfn f() { let s = "use a::B; mod m;"; let use_it = 1; let mod_count = 2; }\n'),
        ("scala", b"// import a.B\nclass P { val importCount = 1; val import_it = 2 }\n"),
        ("lua", b"-- require('a.b')\nlocal requireCount = 1\nlocal require_it = 2\nlocal s = \"require('a')\"\n"),
        ("dart", b"// import 'a.dart';\nString s = \"import 'a.dart';\";\nint importCount = 1;\n"),
        (
            "zig",
            b'// @import("a.zig")\nconst s = "@import(\\"a.zig\\")";\nconst t =\n    \\\\@import("a.zig")\n;\n'
            b"const importCount = @intCast(1);\n",
        ),
        ("swift", b'// import A\nlet s = "import A"\nlet importCount = 1\nlet import_it = 2\n'),
        ("java", b'// import a.B;\nclass P { String s = "import a.B;"; int importCount; }\n'),
        (
            "perl",
            b"# use A;\nmy $s = 'require B;';\nmy %h = (use => 1, no => 2, do => 3);\n$o->require(1);\n"
            b"=pod\n\nuse C;\n\n=cut\n__END__\nuse D;\n",
        ),
        (
            "solidity",
            b'// import "./a.sol";\n/* import "./b.sol"; */\ncontract P {\n    string s = "import \'./c.sol\';";\n    uint importCount;\n}\n',
        ),
        ("tcl", b'# source a.tcl\nset s "package require b"\nputs source\nset load 1\ndict get $d require\n'),
        ("go", b'package p\n// import "a"\nvar x = "import \\"b\\""\nvar y = `import "c"`\nvar importPath = 1\n'),
        (
            "shell",
            b"# source a\necho source . b\nfind . -name c\nx='source d'\ncommand -v source\ncat <<'E'\nsource e\nE\n"
            b'echo "${a[@]}"\n',
        ),
        (
            "powershell",
            b"# . ./a.ps1\n<#\nImport-Module b\n#>\n$s = 'ipmo c'\n$t = @'\n. ./d.ps1\n'@\n$o.using(1)\n"
            b"./e.ps1 -x\nImport-ModuleHelper f\n",
        ),
        ("erlang", b'%% -include("a").\nf(import) -> {include, behaviour, "-include_lib(b)", include_row()}.\n'),
        ("html", b'<!-- <script src="a.js"></script> -->\n<p title="<script src=b>">x</p>\n<a href="c">d</a>\n'),
        ("dockerfile", b'# FROM a\nENV FROM=b\nLABEL x="COPY --from=c"\nARG ADD\n'),
        ("css", b'// @use "a";\n/* @import "b"; */\n.c { content: "@use \'d\';"; }\n@include e;\n'),
        ("hcl", b'# module "a" {\n#   source = "./a"\n# }\ns = "module"\nmodulex = 1\n'),
        ("nim", b'# import a\n#[ include b ]#\nlet s = "from c import d"\nlet importer = 1\nexport e\n'),
        ("ada", b'-- with A;\npackage P is\n  S : constant String := "with B;";\n  Without : Integer;\nend P;\n'),
        ("matlab", b"% import a.B\ns = 'import c.D';\nimporter = 1;\nimport_all(1);\nx = @import;\n"),
        ("crystal", b'# require "a"\ns = "require \\"b\\""\nrequirement = 1\n'),
        ("groovy", b"// import a.B\ns = \"load 'b.groovy'\"\nimporter = 1\n"),
        ("r", b'# library(a)\ns <- "source(b)"\nopened <- 1\n'),
        ("fsharp", b'// open A\n(* open B *)\nlet s = "open C"\nlet opened = 1\n'),
        ("ocaml", b'(* open A *)\nlet s = "include B"\nlet o = {|open C|}\nlet opened = 1\n'),
        ("julia", b'# using a\n#= include("b") =#\ns = "import c"\nincluded = my_include(1)\n@using_it x\n'),
        ("fortran", b"! use a\nC     include 'b'\nx = 'use c'\ny = \"#include d\"\nreused = 1\n"),
    ],
)
def test_strings_comments_and_property_names_hold_no_head_token(lang, source):
    pytest.importorskip("tree_sitter_language_pack")
    assert miner.head_tokens(source, lang) == []


# ------------------------------------------------------------------------------------------------ pinned corpora


def _git(repo, *args):
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")
    done = subprocess.run(["git", "-C", str(repo), *identity, *args], check=True, capture_output=True, text=True)
    return done.stdout.strip()


def _repo(path, files):
    path.mkdir()
    _git(path, "init", "-q")
    for name, text in files.items():
        (path / name).write_text(text, encoding="utf-8")
    _git(path, "add", *files)
    _git(path, "commit", "-q", "-m", "one")
    return _git(path, "rev-parse", "HEAD")


def test_a_pinned_corpus_must_be_present_on_its_pin_and_unmodified(tmp_path):
    repo = tmp_path / "corpus"
    with pytest.raises(SystemExit, match="no checkout"):
        miner._pinned("c", repo, "", "0" * 40)
    first = _repo(repo, {"a.py": "f()\n"})
    (repo / "untracked.py").write_text("g()\n", encoding="utf-8")
    corpus = miner._pinned("c", repo, "", first)
    assert corpus.name == f"c@{first}"
    assert [p.name for p in miner.tracked_files(corpus, (".py",))] == ["a.py"]
    (repo / "a.py").write_text("h()\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="modified tracked files"):
        miner._pinned("c", repo, "", first)
    _git(repo, "commit", "-q", "-a", "-m", "two")
    with pytest.raises(SystemExit, match="not at its pin"):
        miner._pinned("c", repo, "", first)


def test_the_written_report_names_pins_and_no_paths(tmp_path, monkeypatch):
    pytest.importorskip("tree_sitter_language_pack")
    repo = tmp_path / "corpus"
    names = {lang: "secret_name" + miner.EXTRACTORS[lang][0][0] for lang in RECORDED}
    head = _repo(repo, {name: CALL_FIXTURES[lang].decode() for lang, name in names.items()})
    monkeypatch.setattr(miner, "pinned_corpora", lambda lang: [miner._pinned("c", repo, "", head)])
    target = tmp_path / "report.md"
    assert miner.main(["--write", str(target)]) == 0
    text = target.read_text(encoding="utf-8")
    assert all(f"## {lang}" in text for lang in RECORDED)
    assert f"`c@{head}` (1 files)" in text
    assert "| count | tags.scm | tokens | shape |" in text
    assert text.count("Import and decorator tokens with no shape: 0.") == len(RECORDED)
    assert str(tmp_path) not in text and "secret_name" not in text


def test_the_recorded_report_leaves_no_token_unseen():
    """The second check (#10127): every import and decorator token in the committed report has a shape or a reason."""
    text = (Path(__file__).resolve().parents[2] / "docs" / "graph_shape_mining.md").read_text(encoding="utf-8")
    sections = text.split("\n## ")[1:]
    assert sorted(s.split("\n", 1)[0] for s in sections) == sorted(RECORDED)
    for section in sections:
        lang = section.split("\n", 1)[0]
        assert "Import and decorator tokens with no shape: " in section, lang
        _, _, tail = section.partition("Import and decorator tokens with no shape: ")
        assert "UNSEEN" not in tail, f"{lang}: a token with no shape and no reason is recorded"


@pytest.mark.parametrize("argv", [[], ["--pinned", "."], ["--write", "r.md", "."]])
def test_the_miner_takes_a_directory_or_a_pinned_run_not_both(argv):
    with pytest.raises(SystemExit) as refused:
        miner.main(argv)
    assert refused.value.code == 2


def _keys(lang, source):
    return [s.key for s in miner.EXTRACTORS[lang][1](source)]


@pytest.mark.parametrize(
    ("source", "keys"),
    [
        (b"- uses: a/b@v1\n", ["import:uses"]),
        (b"uses: './a.yml'\n", ["import:uses+local+quoted"]),
        (b"- uses:\n    docker://a:1\n", ["import:uses+docker+next-line"]),
        (b"image:\n  name: a:1\n", ["import:image+mapping"]),
        (b"include: a.yml\n", ["import:include"]),
        (b"include: [a.yml, 'b.yml']\n", ["import:include+flow-list", "import:include+flow-list+quoted"]),
        (b"include:\n- a.yml\n- local: /b.yml\n", ["import:include+list", "import:include+local-key"]),
        (b"- import_playbook: a.yml\n", ["import:import-playbook"]),
        (b"- ansible.builtin.include_tasks:\n    file: a.yml\n", ["import:include-tasks+mapping"]),
        (b"extends:\n  file: a.yml\n", ["import:extends+mapping"]),
        (b"# uses: a\nrun: echo 'uses: b'\nrun: |\n  uses: c\n  image: d\n", []),
        (b"image:\n  repository: a\nuses: ${{ matrix.x }}\n", []),
        (b"strategy:\n  matrix:\n    include:\n      - os: a\n", []),
    ],
)
def test_yaml_reader_keys(source, keys):
    assert _keys("yaml", source) == keys


@pytest.mark.parametrize(
    ("source", "keys"),
    [
        (b"[a](b.md)\n", ["import:link"]),
        (b"![a](b.png 'T')\n", ["import:image+titled"]),
        (b"[![a](b.png)](c.md#d)\n", ["import:link+fragment", "import:image"]),
        (b"[a](<b c.md>)\n", ["import:link+angle"]),
        (b"[a]: b.md\n", ["import:reference"]),
        (b"<img src='a.png'> <a href=\"b.md\">c</a>\n", ["import:html-src", "import:html-href"]),
        (b"[[A]] [[B|c]]\n", ["import:wikilink", "import:wikilink+alias"]),
        (b"include::a.adoc[]\n", ["import:asciidoc-include"]),
        (b"import A from './a.mdx'\n", ["import:mdx-import"]),
        (b"[a](https://x/b.md) [c](#d) [e](//f) [g](mailto:h@i)\n[^1]: note\n", []),
        (b"`[a](b.md)` ``[c](d.md)``\n<!--\n[e](f.md)\n-->\n", []),
        (b"> ~~~\n> [a](b.md)\n> ~~~\n````\n```\n[c](d.md)\n````\n", []),
    ],
)
def test_markdown_reader_keys(source, keys):
    assert _keys("markdown", source) == keys


@pytest.mark.parametrize(
    ("source", "keys"),
    [
        (b"r = f32[] call(a), to_apply=%f\n", ["call:to-apply+percent"]),
        (b"r = f32[] fusion(a), kind=kLoop, calls=f.2\n", ["call:calls"]),
        (b"r = f32[] async-start(a), calls={%f}\n", ["call:calls+list+percent"]),
        (b"w = f32[] while(a), condition=%c, body=%b\n", ["call:condition+percent", "call:body+percent"]),
        (b"true_computation=y, false_computation=n\n", ["call:true-computation", "call:false-computation"]),
        (b"branch_computations={a,\n  b}\n", ["call:branch-computations+list", "call:branch-computations+list"]),
        (b"called_computations={a}\n", ["call:called-computations+list"]),
        (b"select=%s, scatter=%t\n", ["call:select+percent", "call:scatter+percent"]),
        (b'custom_call_target="Sharding"\n', ["call:custom-call-target+string"]),
        (b'// to_apply=f\n/* calls=f */\nmetadata={op_name="to_apply=f custom_call_target=1"}\n', []),
        (b"dimensions={0}, kind=kLoop, scatter_dims={1}, calls_x=f\n", []),
    ],
)
def test_hlo_reader_keys(source, keys):
    assert _keys("hlo", source) == keys


@pytest.mark.parametrize(
    ("source", "keys"),
    [
        (b"func.call @f() : () -> ()\n%0 = call @f() : () -> i32\n", ["call:func.call", "call:call"]),
        (b"llvm.call fastcc @f()\nllvm.invoke @f() to ^a unwind ^b\n", ["call:llvm.call", "call:llvm.invoke"]),
        (b"%0 = async.call @f()\nspirv.FunctionCall @f()\n", ["call:async.call", "call:spirv.FunctionCall"]),
        (b'func.call @m::@f()\nfunc.call @"a b"()\n', ["call:func.call+nested", "call:func.call+quoted"]),
        (b"gpu.launch_func @k::@f blocks in (%a)\n", ["call:gpu.launch-func+nested"]),
        (b"transform.include @f failures(propagate) ()\n", ["call:transform.include"]),
        (b'"func.call"(%a) {callee = @f} : (i32) -> ()\n', ["call:func.call+generic"]),
        (
            b"call_indirect %f() : () -> ()\nllvm.call %p()\n",
            ["call:call-indirect+indirect", "call:llvm.call+indirect"],
        ),
        (b'emitc.call_opaque "f"()\n', ["call:emitc.call-opaque+string"]),
        (b'// call @f\n{note = "call @f \\"func.call\\"() {callee = @f}"}\n', []),
        (b"func.func @call() {\n%call = func.constant @f : () -> ()\n^call:\n#call @f\n!call @f\n", []),
    ],
)
def test_mlir_reader_keys(source, keys):
    assert _keys("mlir", source) == keys
