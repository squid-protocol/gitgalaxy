"""
#10791: a rust raw string has no escapes, so a `\\"`, a `{` or a `}` inside it is text. The detector's literal shields
paired its quotes as a plain string's, counted the braces inside, and ended the enclosing function early (room4doom
`wad/src/udmf.rs`).

Driven through `StructuralExtractor.splice()`, the path a scan takes.
"""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _functions(code: str) -> dict:
    functions = StructuralExtractor("rust", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    return {f["name"]: f for f in functions}


def _two_functions(literal: str) -> str:
    return (
        "fn first() {\n"
        f"    let text = {literal};\n"
        "    parse(text);\n"
        "}\n"
        "\n"
        "fn second() {\n"
        "    other();\n"
        "}\n"
    )


@pytest.mark.parametrize(
    "literal",
    [
        pytest.param('r#"\n  a "x";\n  s { t = "a\\"b"; u = "C"; }\n"#', id="udmf-backslash-quote"),
        pytest.param('r#"a \\" } "#', id="close-brace-after-backslash-quote"),
        pytest.param('r#"say "}" twice"#', id="quoted-close-brace"),
        pytest.param('r#" " { "#', id="odd-quote-open-brace"),
        pytest.param('r"C:\\dir\\"', id="trailing-backslash"),
        pytest.param('r##"a "# } "##', id="two-hashes"),
        pytest.param('br#"say "}" twice"#', id="byte-raw"),
        pytest.param('cr#"say "}" twice"#', id="c-raw"),
        pytest.param('r#"// } "#', id="comment-marker"),
        pytest.param('r#"fake() """ } "#', id="triple-quote"),
    ],
)
def test_raw_string_does_not_move_the_function_end(literal):
    functions = _functions(_two_functions(literal))
    assert sorted(functions) == ["first", "second"]
    assert functions["first"]["calls_out_to"] == ["parse"]
    assert functions["first"]["loc"] == _two_functions(literal).split("\nfn second")[0].strip().count("\n") + 1
    assert functions["second"]["calls_out_to"] == ["other"]


def test_identifier_ending_in_r_is_not_a_raw_string_prefix():
    functions = _functions(_two_functions('bar"{"'))
    assert sorted(functions) == ["first", "second"]
    assert functions["first"]["calls_out_to"] == ["parse"]
