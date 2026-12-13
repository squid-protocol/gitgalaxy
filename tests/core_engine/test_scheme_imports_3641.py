"""#3641: a Scheme load form's targets are all read, with their full names, and resolve to the right file."""

import gc
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor
from gitgalaxy.core.scheme_imports import scheme_declared_libraries, scheme_import_tokens
from gitgalaxy.galaxyscope import extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly  # noqa: E402

_SCHEME = LANGUAGE_DEFINITIONS["scheme"]


@pytest.mark.parametrize(
    ("code", "tokens"),
    [
        ("(import (scheme base) (chibi test))", {"scheme/base", "chibi/test"}),
        ("(import a)\n(import (b))", {"a", "b"}),
        ("(import (only (chibi test) test)\n  (prefix (except (chibi io) x) io:))", {"chibi/test", "chibi/io"}),
        ("(import (rename (srfi 1) (fold f)) (for (rnrs base (6)) expand))", {"srfi/1", "rnrs/base"}),
        ("(import (library (a b c)) [only (d e) f])", {"a/b/c", "d/e"}),
        ("(define-library (x)\n (import (y z))\n (cond-expand (chibi (import (w)))))", {"y/z", "w"}),
        ("(use-modules (ice-9 match) ((srfi srfi-9) #:select (t)))", {"ice-9/match", "srfi/srfi-9"}),
        ("(define-module (my m) #:use-module (ice-9 rdelim) #:export (a))", {"ice-9/rdelim"}),
        ("(define-module (my m)\n #:use-module ((a b) #:select (c)))", {"a/b"}),
        ('(include "a.scm" "../b.scm")\n(include-ci "c")', {"./a.scm", "../b.scm", "./c"}),
        ('(include-library-declarations "d.sld")\n(load "./e.scm")', {"./d.sld", "./e.scm"}),
        ('(require "a.rkt" racket/list (file "b.rkt"))', {"./a.rkt", "racket/list", "./b.rkt"}),
        ("(require (only-in racket/string trim) (prefix-in s: srfi/1))", {"racket/string", "srfi/1"}),
        ("(require (for-syntax racket/base) (rename-in m (a b)))", {"racket/base", "m"}),
        ('(require \'srfi-1 (lib "x.ss" "y") (planet a/b))', set()),
        ("#!r6rs\n(import (rnrs))", {"rnrs"}),
        ("(import (a b)", {"a/b"}),
        ("''x (import (e)) #;#;(import (f)) (import (g)) (import (h))", {"e", "h"}),
    ],
)
def test_load_forms(code: str, tokens: set[str]) -> None:
    assert scheme_import_tokens(code) == tokens


@pytest.mark.parametrize(
    "code",
    [
        "; (import (no line))",
        "#| (import (no block)) #| nested |# (import (no more)) |#",
        "#;(import (no datum))",
        '(display "(import (no string))")',
        "'(import (no quoted))",
        "`(a (import (no quasi ,x)))",
        "#((import (no vector)))",
        '(load name)\n(load (string-append "no" ".scm"))',
        '(include "/etc/no.scm")',
        "(import)",
        "(syntax-rules () ((_ x ...) (import x ...)))",
    ],
)
def test_data_is_not_an_import(code: str) -> None:
    assert scheme_import_tokens(code) <= {"x"}


def test_a_char_literal_paren_does_not_open_a_form() -> None:
    assert scheme_import_tokens('(list #\\( #\\" #\\;)\n(import (a b))') == {"a/b"}


def test_extract_raw_imports_reads_the_forms() -> None:
    code = "(import (scheme base)\n        (chibi test))"
    assert extract_raw_imports(_SCHEME["rules"]["_dependency_capture"], code, _SCHEME) == {"scheme/base", "chibi/test"}


@pytest.mark.parametrize("unit", ["(", '"', "#|", "(import (a ", "' ", '\\"'])
def test_reading_is_linear(unit: str) -> None:
    # The reader builds a list per open paren, so a collection of the whole worker's heap can start inside the
    # large run only (15.6x on CI for a 4x input). Pause the collector: the claim is about the reader's growth.
    collecting = gc.isenabled()
    gc.disable()
    try:
        assert_scales_linearly(lambda count: scheme_import_tokens(unit * count), 30_000, 120_000)
    finally:
        if collecting:
            gc.enable()


def test_tokens_resolve_to_the_declaring_file() -> None:
    paths = [
        "lib/chibi/test.sld",
        "lib/chibi/test.scm",
        "lib/chibi/ast.sld",
        "lib/chibi/ast.c",
        "bench/test.scm",
        "bench/base.scm",
        "tests/run.scm",
        "tests/helper.scm",
    ]
    files = [
        {"path": p, "lang_id": "c" if p.endswith(".c") else "scheme", "raw_imports": [], "functions": [], "classes": []}
        for p in paths
    ]
    tokens = ["chibi/test", "chibi/ast", "scheme/base", "./helper.scm", "./base.scm"]
    files[paths.index("tests/run.scm")]["raw_imports"] = tokens
    edges = set(NetworkRiskSensor().resolve_import_edges(files))
    assert {edge[1] for edge in edges} == {"lib/chibi/test.sld", "lib/chibi/ast.sld", "tests/helper.scm"}


@pytest.mark.parametrize(
    ("code", "names"),
    [
        ("(define-library (chibi test) (export a) (import (scheme base)))", {"chibi/test"}),
        ("(library (rnrs base (6)) (export a) (import (rnrs)))", {"rnrs/base"}),
        ("(define-module (my mod) #:use-module (ice-9 match))", {"my/mod"}),
        ("(define-library (a)\n (cond-expand ((library (srfi 151)) (import (b)))))", {"a"}),
        ("(cond-expand ((library (srfi 151)) (import (b))))", set()),
        ("; (define-library (no comment))\n#;(define-library (no datum) x)", set()),
        ("'(define-library (no quoted) x)", set()),
        ('(display "(define-library (no string) x)")', set()),
        ("(define-library)", set()),
        ("(define-library (a b)", {"a/b"}),
    ],
)
def test_declared_libraries(code: str, names: set[str]) -> None:
    assert scheme_declared_libraries(code) == names


@pytest.mark.parametrize("unit", ["(", "(define-library (a ", "#|", '"'])
def test_declaration_reading_is_linear(unit: str) -> None:
    collecting = gc.isenabled()
    gc.disable()
    try:
        assert_scales_linearly(lambda count: scheme_declared_libraries(unit * count), 30_000, 120_000)
    finally:
        if collecting:
            gc.enable()


def _edges(files: dict[str, tuple[list[str], list[str]]]) -> set[tuple[str, str]]:
    rows = [
        {
            "path": p,
            "lang_id": "scheme",
            "raw_imports": imports,
            "declared_names": declared,
            "functions": [],
            "classes": [],
        }
        for p, (imports, declared) in files.items()
    ]
    return {(e[0], e[1]) for e in NetworkRiskSensor().resolve_import_edges(rows)}


def test_a_library_is_the_file_declaring_it_not_the_file_named_for_it() -> None:
    edges = _edges(
        {
            "app/main.scm": (["chibi/test", "chibi/gone"], []),
            "lib/x/weird.sld": ([], ["chibi/test"]),
            "chibi/test.scm": ([], []),
        }
    )
    assert edges == {("app/main.scm", "lib/x/weird.sld")}


def test_a_library_declared_in_two_files_draws_no_edge_without_a_nearer_one() -> None:
    edges = _edges({"app/main.scm": (["a/b"], []), "x/one.sld": ([], ["a/b"]), "y/two.sld": ([], ["a/b"])})
    assert edges == set()


def test_a_file_declaring_its_own_import_name_draws_no_self_edge() -> None:
    assert _edges({"lib/a.sld": (["a/b"], ["a/b"])}) == set()


def test_undeclared_path_named_modules_still_resolve_by_path() -> None:
    edges = _edges({"app/main.rkt": (["util/strings"], []), "util/strings.rkt": ([], [])})
    assert edges == {("app/main.rkt", "util/strings.rkt")}
