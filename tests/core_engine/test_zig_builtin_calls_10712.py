"""#10712: a Zig `@name(` is a compiler builtin, never the repo function `name`; a plain call keeps its edge."""

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _calls(body: str):
    code = "fn intCast(a: u8) u8 {\n    return a;\n}\n\npub fn go(a: u32) u8 {\n" + body + "}\n"
    fns = StructuralExtractor("zig", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return next(f for f in fns if f["name"] == "go").get("calls_out_to", [])


def test_a_builtin_is_not_a_call_of_the_same_named_function():
    assert "intCast" not in _calls("    return @intCast(a);\n")


def test_a_plain_call_is_kept():
    assert "intCast" in _calls("    return intCast(1);\n")
