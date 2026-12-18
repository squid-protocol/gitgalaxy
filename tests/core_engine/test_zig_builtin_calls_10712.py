"""#10712: a Zig `@name(` is a compiler builtin, never the repo function `name`.

The call stays in `calls_out_to` (the call-graph accuracy oracle counts a builtin as a call) but carries the
macro qualifier `!`, so the resolver draws no edge to a same-named repo function. The no-edge half is pinned
end to end by the graph-shape case CALL-ZIG-021.
"""

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _go(body: str) -> dict:
    code = "fn intCast(a: u8) u8 {\n    return a;\n}\n\npub fn go(a: u32) u8 {\n" + body + "}\n"
    fns = StructuralExtractor("zig", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in fns if f["name"] == "go")


def test_a_builtin_stays_a_call_marked_so_it_never_links():
    go = _go("    return @intCast(a);\n")
    assert "intCast" in go.get("calls_out_to", [])
    assert go["calls_out_qualifiers"]["intCast"] == ["!"]


def test_a_plain_call_keeps_its_bare_qualifier():
    go = _go("    return intCast(1);\n")
    assert "intCast" in go.get("calls_out_to", [])
    assert go["calls_out_qualifiers"]["intCast"] == [""]


def test_import_keeps_its_plain_qualifier():
    go = _go('    const std = @import("std");\n    _ = std;\n    return 0;\n')
    assert "!" not in go.get("calls_out_qualifiers", {}).get("import", [""])


def test_at_call_records_its_function_argument_as_a_call():
    go = _go("    return @call(.auto, intCast, .{a});\n")
    assert go["calls_out_qualifiers"]["intCast"] == [""]
    assert go["calls_out_qualifiers"]["call"] == ["!"]


def test_at_call_of_a_member_or_expression_records_no_function():
    for arg in ("a.intCast", "pick(a)", ".{}"):
        go = _go(f"    return @call(.auto, {arg}, .{{}});\n")
        assert "intCast" not in go.get("calls_out_qualifiers", {}), arg
