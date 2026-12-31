"""
#12187: a Go call with explicit type arguments, `f[T](x)`, lists `f` in calls_out.

`fns[i](x)` (index, then call the element) has the same shape. The bracket is read as type arguments
only when its spelling is a type, or the file shows it: a type parameter, a declared type, or a
generic func callee. Driven through `StructuralExtractor.splice()`, the path a scan takes.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards import _shared_patterns as shared

_EXTRACTION_DIR = str(Path(__file__).resolve().parent.parent)
if _EXTRACTION_DIR not in sys.path:
    sys.path.insert(0, _EXTRACTION_DIR)

from _extraction_harness import assert_redos_immune  # noqa: E402 # type: ignore


def _calls(code: str, unit: str = "run", extractor: StructuralExtractor | None = None) -> list[str]:
    extractor = extractor or StructuralExtractor("go", LANGUAGE_DEFINITIONS)
    functions = extractor.splice(code, "")["functions"]
    return {f["name"]: f for f in functions}[unit]["calls_out_to"]


def _run(body: str, decls: str = "") -> list[str]:
    return _calls(f"package p\n\n{decls}\nfunc run(x int) {{\n\t{body}\n}}\n")


# ----------------------------------------------------------------------------- evidence routes


@pytest.mark.parametrize(
    "header",
    [
        "func run[T any](x T) {",
        "func run[K comparable, T any](x T) {",
        "func run[K, T any](x T) {",
        "func (s *Set[T]) run(x int) {",
        "func (Set[K, T]) run(x int) {",
    ],
)
def test_a_type_parameter_is_evidence(header):
    assert _calls(f"package p\n\n{header}\n\tdecode[T](x)\n}}\n") == ["decode"]


@pytest.mark.parametrize(
    "decls",
    [
        "type Order struct {\n\tID int\n}\n",
        "type Order = other\n",
        "type (\n\tItem struct {\n\t\tfields int\n\t}\n\tOrder []Item\n)\n",
    ],
)
def test_a_type_declared_in_the_file_is_evidence(decls):
    assert _run("decode[Order](x)", decls) == ["decode"]


@pytest.mark.parametrize("call", ["load[Order](x)", "load[List[Order]](x)", "load[unknown](x)", "load[K](x)"])
def test_a_generic_func_of_the_file_is_evidence(call):
    assert _run(call, "func load[V any](x int) V {\n\tvar v V\n\treturn v\n}\n") == ["load"]


def test_a_qualified_callee_keeps_its_qualifier():
    code = "package p\n\ntype Order int\n\nfunc run() {\n\tq := pkg.New[Order]()\n\t_ = q\n}\n"
    functions = StructuralExtractor("go", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    run = functions[0]
    assert run["calls_out_to"] == ["New"]
    assert run["calls_out_qualifiers"] == {"New": ["pkg"]}


def test_a_nested_instantiation_of_a_declared_type():
    assert _run("f[List[Order]](x)", "type List[T any] []T\ntype Order int\n") == ["f"]


# ----------------------------------------------------------------------------- spelled forms


@pytest.mark.parametrize(
    "arg",
    ["struct{}", "interface{}", "struct{ a []int }", "<-chan int", "[4]byte", "[N]*Order", "List[int]"],
)
def test_a_type_spelled_as_one_needs_no_declaration(arg):
    assert _run(f"f[{arg}](x)") == ["f"]


# ----------------------------------------------------------------------------- an index stays an index


@pytest.mark.parametrize(
    "call",
    [
        "fns[i](x)",
        'm["a"](x)',
        "handlers[KindFoo](x)",
        "handlers[op](x)",
        "handlers[order[int(x)]](x)",
        "handlers[struct{}{}](x)",
        "handlers[interface{}(x)](x)",
        "handlers[<-ch](x)",
        "handlers[keys[0]](x)",
    ],
)
def test_an_indexed_call_is_not_read(call):
    assert "handlers" not in (names := _run(call)) and "fns" not in names and "m" not in names


@pytest.mark.parametrize(
    "body",
    [
        "Order := 2\n\tfns[Order](x)",
        "Order, ok := next()\n\tfns[Order](x)",
        "var Order int\n\tfns[Order](x)",
    ],
)
def test_a_local_variable_hides_the_type_name(body):
    assert "fns" not in _run(body, "type Order int\n")


def test_a_parameter_hides_the_type_name():
    code = "package p\n\ntype Order int\n\nfunc run(Order int) {\n\tfns[Order](1)\n}\n"
    assert _calls(code) == []


def test_a_result_type_does_not_hide_it():
    code = "package p\n\ntype Order int\n\nfunc run() (Order, error) {\n\treturn decode[Order](raw)\n}\n"
    assert _calls(code) == ["decode"]


def test_a_local_variable_hides_the_generic_func():
    decls = "func load[V any]() {}\n"
    assert "load" not in _run("load := table()\n\tload[x](x)", decls)


def test_a_composite_literal_is_no_call():
    assert _run("p := Pointer[Order]{}\n\t_ = p", "type Order int\n") == []


def test_a_second_file_does_not_inherit_the_first_files_types():
    extractor = StructuralExtractor("go", LANGUAGE_DEFINITIONS)
    first = "package p\n\ntype Order int\n\nfunc run() {\n\tdecode[Order](1)\n}\n"
    second = "package p\n\nfunc run() {\n\tdecode[Order](1)\n}\n"
    assert _calls(first, extractor=extractor) == ["decode"]
    assert _calls(second, extractor=extractor) == []


# ----------------------------------------------------------------------------- ReDoS


@pytest.mark.parametrize(
    "pattern",
    [
        "CALLS_OUT_GO",
        "_GO_DECLARED_TYPE_RE",
        "_GO_TYPE_GROUP_RE",
        "_GO_GENERIC_FUNC_RE",
        "_GO_INDEXED_CALL_RE",
        "_GO_FUNC_PARAMS_RE",
        "_GO_RECEIVER_PARAMS_RE",
    ],
)
@pytest.mark.parametrize(
    "payload",
    ["a" * 4000, "f[" * 2000, "f[struct{" * 500, "f[a[int]" * 500, "func (" + " " * 4000, "type" + " " * 4000],
    ids=["name", "open", "struct", "nested", "receiver", "type"],
)
def test_the_patterns_are_bounded(pattern, payload):
    assert_redos_immune(getattr(shared, pattern), payload, timeout_sec=3.0)
