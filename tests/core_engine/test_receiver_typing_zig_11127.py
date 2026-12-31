"""#11127: the repo-type keys a Zig receiver is answered under, and the receivers that stay unanswered."""

from gitgalaxy.core.receiver_types import (
    ZIG_FILE_PREFIX,
    ZIG_MADE_PREFIX,
    ZIG_TYPE_PREFIX,
    file_field_types,
    receiver_types,
)

FILE = """const std = @import("std");
const Parser = @import("Parser.zig");
const Self = @This();
const IntBox = Box(i32);
const Popped = Box(i32).pop();
const Twice = Box(i32);
const Twice = List(i32);

const Job = struct {
    parser: *Parser,
};
"""


def _typed(unit, *receivers):
    return receiver_types("zig", unit, receivers, file_field_types("zig", FILE))


def test_a_value_is_answered_with_its_written_type_name():
    got = _typed(
        "fn go(p: ?*const Parser, job: *Job) void { var q = Parser.init(); const r = Parser{}; }",
        "p",
        "q",
        "r",
        "job.parser",
    )
    assert got == {
        ZIG_TYPE_PREFIX + "p": "Parser",
        ZIG_TYPE_PREFIX + "q": "Parser",
        ZIG_TYPE_PREFIX + "r": "Parser",
    }
    assert _typed("fn go(self: *Self) void {}", "self.parser") == {ZIG_TYPE_PREFIX + "self.parser": "Parser"}


def test_a_type_function_result_is_answered_by_the_const_and_by_a_value_of_it():
    got = _typed("fn go(b: IntBox) void {}", "b", "IntBox")
    assert got == {ZIG_MADE_PREFIX + "b": "Box", ZIG_MADE_PREFIX + "IntBox": "Box"}


def test_an_unreadable_type_is_not_answered():
    # a call chain, a const bound twice, the file's own type, a dotted path, a `std` type, two declarations
    assert _typed("fn go() void {}", "Popped", "Twice", "Parser") == {}
    assert _typed("fn go(a: lib.Parser) void {}", "a") == {}
    assert _typed("fn go(g: std.Io.Group) void {}", "g") == {"g": "std.Io.Group"}
    assert _typed("fn go(p: *Parser) void { const p = Lexer{}; }", "p") == {}


def test_a_receiver_of_the_files_own_type_is_marked_as_the_file():
    """#10711: `const Self = @This();` at column 0 names the file's struct, by value or by name."""
    assert _typed("fn go(s: *Self) void {}", "s") == {ZIG_FILE_PREFIX + "s": "Self"}
    assert _typed("fn go() void {}", "Self") == {ZIG_FILE_PREFIX + "Self": "Self"}


def test_a_nested_structs_self_is_not_the_file():
    nested = "const Job = struct {\n    const Self = @This();\n};\n"
    fields = file_field_types("zig", nested)
    assert receiver_types("zig", "fn go(s: *Self) void {}", {"s"}, fields) == {}
