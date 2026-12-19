"""
#10709 (CALL-SW-007): a Swift receiver-less trailing closure (`helper { }`, `withAnimation { }`) is a call.

`CALLS_OUT_SWIFT` read only the dotted form (`q.async { }`). A bare `name {` collides with control-flow and
declaration headers (`if cond {`, `for x in items {`, `class C {`, `var body: some View {`), so the swift
`_calls_out_rewrite` blanks the `{` of those headers (same length) and the regex excludes block words
(`else`, `do`, `defer`, ...). Driven through `StructuralExtractor.splice()`, the path a scan takes.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _calls(code: str) -> dict[str, list[str]]:
    functions = StructuralExtractor("swift", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f["calls_out_to"] for f in functions}


@pytest.mark.parametrize(
    "body, callee",
    [
        ("helper { }", "helper"),
        ("helper { 1 }", "helper"),
        ("withAnimation { x = 1 }", "withAnimation"),
        ("let t = make { }", "make"),
        ("return build { $0 }", "build"),
        ("Task { await go() }", "Task"),
        ("helper<Int> { }", "helper"),
    ],
)
def test_bare_trailing_closure_is_a_call(body, callee):
    assert callee in _calls(f"func run() {{\n  {body}\n}}\n")["run"]


@pytest.mark.parametrize(
    "body",
    [
        "if ready { go() }",
        "if let v = load { go() }",
        "while ready {\n    go()\n  }",
        "for x in items {\n    go()\n  }",
        "guard ready else { return }",
        "guard let v = load else {\n    return\n  }",
        "switch mode {\n  case .a: break\n  default: break\n  }",
        "do { try go() } catch { fail() }",
        "do {\n    try go()\n  }\n  catch let e as MyError {\n    fail()\n  }",
        "if a {\n  } else if ready {\n  } else {\n  }",
        "defer { done() }",
        "repeat { go() } while ready",
    ],
)
def test_control_flow_headers_are_not_calls(body):
    calls = _calls(f"func run() {{\n  {body}\n}}\n")["run"]
    for word in ("ready", "items", "mode", "load", "a", "MyError", "else", "do", "defer", "repeat", "catch"):
        assert word not in calls


@pytest.mark.parametrize(
    "code, word",
    [
        ("class Box: Base {\n  func run() { go() }\n}\n", "Base"),
        ("struct S: A, Proto {\n  func run() { go() }\n}\n", "Proto"),
        ("extension Foo where T: Bar {\n  func run() { go() }\n}\n", "Bar"),
        ("enum E: Int {\n  case a\n  func run() { go() }\n}\n", "Int"),
        ("final class C: NSObject {\n  func run() { go() }\n}\n", "NSObject"),
        ("struct V: View {\n  var body: some View {\n    go()\n  }\n}\n", "View"),
        ("struct V {\n  var name: String {\n    go()\n  }\n}\n", "String"),
        ("func f() -> Widget {\n  go()\n}\n", "Widget"),
    ],
)
def test_declaration_headers_are_not_calls(code, word):
    for callees in _calls(code).values():
        assert word not in callees


def test_trailing_closure_call_is_attributed_inside_a_method():
    code = "class Main {\n    func helper(_ f: () -> Void) {}\n    func go() { helper { } }\n}\n"
    assert _calls(code)["go"] == ["helper"]


def test_dotted_trailing_closure_after_an_else_if_header_is_a_block():
    """`} else if let v = a.b {` begins with `}`: the header blank reads it too, so `b` is not a call."""
    code = "func run() {\n  if x {\n  } else if let v = a.b {\n    go()\n  }\n}\n"
    assert "b" not in _calls(code)["run"]


def test_signature_return_type_on_a_continuation_line_is_not_a_call():
    code = "struct S {\n  func f(\n    _ a: Int\n  ) async throws -> Widget {\n    go()\n  }\n}\n"
    assert "Widget" not in _calls(code)["f"]


def test_labeled_loop_header_is_not_a_call():
    code = "func run() {\n  Outer: for d in items {\n    go()\n  }\n}\n"
    assert "items" not in _calls(code)["run"]
