"""#12187: a Swift freestanding macro expansion (`#expect(x)`, `#Preview { }`) is a call of the name written (C3).

The call-scan shield read `#` as a comment marker and the boundary shield read any `#word` line as a directive, so
the macro, the calls in its arguments and, for a braced macro, the rest of the function were lost. The `#` forms that
are Swift's own syntax (`#if`, `#available`, `#selector`, ...) stay non-calls (C2), and `#"..."#` stays a string."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
_EXTRACTOR = StructuralExtractor("swift", LANGUAGE_DEFINITIONS)


def calls(body: str) -> dict[str, list[str]]:
    """{function name: sorted calls_out} for `body` inside `func f() throws { }`."""
    code = "func f() throws {\n" + body + "\n}\n"
    streams = _PRISM.split_streams(code, "swift")
    res = _EXTRACTOR.splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )
    return {x["name"]: sorted(x.get("calls_out_to") or []) for x in res["functions"]}


@pytest.mark.parametrize(
    "body,expected",
    [
        ("#expect(count > 0)", ["expect"]),
        ("#expect(isReady)", ["expect"]),
        ("let a = 1\n  #expect(a)\n  #require(a)", ["expect", "require"]),
        ("let v = try #require(x)", ["require"]),
        ("let v = try await #require(load())", ["load", "require"]),
        ("#expect(make(a) == parse(b))", ["expect", "make", "parse"]),
        ('#expect(\n  total(items) > 0,\n  "empty"\n)', ["expect", "total"]),
        ("let m = #stringify(a + b)", ["stringify"]),
        ('let u = #URL("https://example.org/x")', ["URL"]),
        ("let p = #Predicate<Item> { item in item.ok }", ["Predicate"]),
        ("#Preview { Card() }", ["Card", "Preview"]),
        ('#Preview("dark") {\n  Card()\n}', ["Card", "Preview"]),
        ("#expect(throws: E.self) {\n  try load()\n}\nafter()", ["after", "expect", "load"]),
        ("#expect {\n  try load()\n} throws: { error in\n  true\n}\nafter()", ["after", "expect", "load"]),
        ("foo(); #expect(a)", ["expect", "foo"]),
        ("require(ready)\n  include(x)", ["include", "require"]),
        ("#if DEBUG\n  trace()\n#else\n  quiet()\n#endif\nafter()", ["after", "quiet", "trace"]),
    ],
)
def test_a_macro_expansion_is_a_call(body: str, expected: list[str]) -> None:
    assert calls(body) == {"f": expected}


@pytest.mark.parametrize(
    "body",
    [
        "#if os(iOS)\n#endif",
        "#if canImport(UIKit) && swift(>=5.9)\n#elseif targetEnvironment(simulator)\n#endif",
        "if #available(iOS 17, *) { }",
        "if #unavailable(iOS 17) { }",
        "if #available(\n  iOS 17,\n  macOS 14, *) { }",
        "let s = #selector(handle(_:))",
        "let s = #selector(getter: Screen.title)",
        "let k = #keyPath(Person.name)",
        "let c = #colorLiteral(red: 1, green: 0, blue: 0, alpha: 1)",
        'let u = #fileLiteral(resourceName: "a.txt")',
        'let i = #imageLiteral(resourceName: "a.png")',
        '#sourceLocation(file: "a.swift", line: 3)',
        '#warning("todo(later)")',
        '#error("no")',
        "log = #file + #function",
        "// #expect(x)",
        'let s = "#expect(x)"',
    ],
)
def test_a_compiler_form_comment_or_string_is_no_call(body: str) -> None:
    assert calls(body) == {"f": []}


@pytest.mark.parametrize(
    "literal",
    [
        '#"a"#',
        '#"say "hi(1)" now"#',
        '##"one "# hidden(2) two"##',
        '#"ends in a backslash \\"#',
        '#"""\n  quoted(3) "text" { \n  """#',
    ],
)
def test_a_raw_string_hides_only_itself(literal: str) -> None:
    assert calls(f"let s = {literal}; g()\n  after()") == {"f": ["after", "g"]}


def test_a_plain_interpolation_before_a_hash_keeps_the_line() -> None:
    assert calls('let s = "\\(name()) #x"; g()') == {"f": ["g", "name"]}
