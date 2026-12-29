"""#10126: a Zig receiver whose written type or path is rooted in `std` is a standard-library object, so
`group.await(..)` never links to a repo function that shares the name. Any other receiver resolves as before."""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.receiver_types import ZIG_TYPE_PREFIX, file_field_types, receiver_types
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

HEAD = 'const std = @import("std");\n'
FUTURE = "pub const Future = struct {\n    pub fn await(f: *Future) void {\n        _ = f;\n    }\n};\n"


def _parse(code: str) -> dict:
    return StructuralExtractor("zig", LANGUAGE_DEFINITIONS["zig"]).splice(code, "")


def _sites(files: dict[str, str], edges=None) -> dict:
    parsed_files = []
    for path, code in files.items():
        parsed = _parse(code)
        parsed_files.append(
            {"path": path, "lang_id": "zig", "functions": parsed["functions"], "classes": parsed.get("classes", [])}
        )
    sites, _ = resolve_calls(parsed_files, edges)
    return {(s["src_name"], s["callee"]): s["dst_path"] for s in sites}


STD_RECEIVERS = {
    "typed local": "pub fn run() void {\n    var g: std.Io.Group = .init;\n    g.await();\n}\n",
    "pointer parameter": "pub fn run(g: *std.Io.Group) void {\n    g.await();\n}\n",
    "optional parameter": "pub fn run(g: ?*const std.Io.Group) void {\n    g.await();\n}\n",
    "decl literal": "pub fn run() void {\n    var g = std.Io.Group.init;\n    g.await();\n}\n",
    "struct literal": "pub fn run() void {\n    var g = std.Io.Group{};\n    g.await();\n}\n",
    "constructor": "pub fn run(a: u8) void {\n    var g = try std.Thread.Pool.init(a);\n    g.await();\n}\n",
    "generic": "pub fn run(a: u8) void {\n    var g = std.ArrayList(u8).init(a);\n    g.await();\n}\n",
    "alias": "const Group = std.Io.Group;\npub fn run() void {\n    var g: Group = .init;\n    g.await();\n}\n",
    "alias of alias": "const Io = std.Io;\nconst G = Io.Group;\npub fn run(g: *G) void {\n    g.await();\n}\n",
    "self field": "group: std.Io.Group = .init,\npub fn run(self: *@This()) void {\n    self.group.await();\n}\n",
    "own-type field": "const Server = @This();\ngroup: std.Io.Group,\n"
    "pub fn run(server: *Server) void {\n    server.group.await();\n}\n",
    "std path": "pub fn run() void {\n    std.Io.Group.await();\n}\n",
}


@pytest.mark.parametrize("body", STD_RECEIVERS.values(), ids=STD_RECEIVERS.keys())
def test_a_std_receiver_never_reaches_a_repo_function(body):
    assert _sites({"a.zig": HEAD + FUTURE + body})[("run", "await")] is None
    across = {"app.zig": HEAD + 'const store = @import("store.zig");\n' + body, "store.zig": HEAD + FUTURE}
    edges = [{"src": "app.zig", "dst": "store.zig"}]
    assert _sites(across, edges)[("run", "await")] is None


OTHER_RECEIVERS = {
    "repo type": "pub fn run(g: *Future) void {\n    g.await();\n}\n",
    "untyped": "pub fn run() void {\n    var g = make();\n    g.await();\n}\n",
    "repo type named Group": "const Group = Future;\npub fn run(g: *Group) void {\n    g.await();\n}\n",
    "name rebound": "pub fn run(x: bool) void {\n    if (x) {\n        var g: std.Io.Group = .init;\n    } else {\n"
    "        var g = make();\n        g.await();\n    }\n}\n",
    "result of a std call": "pub fn run(a: u8) void {\n    var g = std.mem.first(a);\n    g.await();\n}\n",
    "chained off a constructor": "pub fn run(a: u8) void {\n    var g = std.ArrayList(Future).init(a).pop();\n"
    "    g.await();\n}\n",
    "another struct's field": "const A = struct {\n    g: std.Io.Group,\n};\nconst B = struct {\n    g: Future,\n"
    "    pub fn run(self: *B) void {\n        self.g.await();\n    }\n};\n",
    "field of another value": "g: std.Io.Group,\npub fn run(other: *Other) void {\n    other.g.await();\n}\n",
    "std in a string or comment": 'pub fn run(g: *Future) void {\n    // var g: std.Io.Group\n    _ = "g: std.X";\n'
    "    g.await();\n}\n",
}


@pytest.mark.parametrize("body", OTHER_RECEIVERS.values(), ids=OTHER_RECEIVERS.keys())
def test_another_receiver_keeps_its_link(body):
    assert _sites({"a.zig": HEAD + FUTURE + body})[("run", "await")] == "a.zig"


@pytest.mark.parametrize("calls", [("g.await", "f.await"), ("f.await", "g.await"), ("std.Io.await", "f.await")])
def test_a_std_receiver_does_not_hide_another_receiver_of_the_same_name(calls):
    body = "pub fn run(g: *std.Io.Group, f: *Future) void {\n" + "".join(f"    {c}();\n" for c in calls) + "}\n"
    assert _sites({"a.zig": HEAD + FUTURE + body})[("run", "await")] == "a.zig"


def test_only_std_types_are_answered():
    code = "pub fn run(a: *std.Io.Group, b: *Future, c: []std.X, d: std.meta.Child(T)) void {}\n"
    got = receiver_types("zig", code, {"a", "b", "c", "d", "std.mem"}, file_field_types("zig", HEAD))
    # #11127: a repo type is never the receiver's own answer, only the resolver's separate `ZIG_TYPE_PREFIX` key
    assert got == {"a": "std.Io.Group", ZIG_TYPE_PREFIX + "b": "Future"}


@pytest.mark.parametrize(
    "unit",
    ["const a = std.A(", "x: ?*?*?*", "const x = a.b.c.d.", "|a, ", "fn f ", "    name: const "],
)
def test_receiver_typing_scales_linearly(unit):
    def run(n):
        code = unit * n
        receiver_types("zig", code, {"x", "a"}, file_field_types("zig", code))

    assert_scales_linearly(run, 2000, 8000)
