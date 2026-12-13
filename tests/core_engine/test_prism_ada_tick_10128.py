"""#10128: an Ada `'` that is not a quote (attribute / qualified-expression tick) must not shield a `--` comment."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.galaxyscope import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


@pytest.fixture(scope="module")
def prism():
    return Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)


TICKS = [
    "N := Wanted'First;",
    "S := Integer (X)'Img;",
    'P := Name.all\'Access & "x";',
    "V := Vector'(1, 2);",
    "C := Character'('\"');",
    "C := Character'('a');",
    "S := X'Image & '\"';",
    "case C is when'\"' => null; end case;",
    "C := '-';",
    "C := ''';",
    "D := '-' & '-';",
]


@pytest.mark.parametrize("line", TICKS)
def test_a_comment_after_a_tick_leaves_the_code_stream(prism, line):
    # a second tick later in the file is what used to close the bogus literal
    source = f"{line}  -- gone\n-- also gone\nM := Other'Last;\n"
    streams = prism.split_streams(source, "ada")
    code = streams["code_stream"]
    assert line in code
    assert "M := Other'Last;" in code
    assert "gone" not in code
    assert "gone" in streams["comment_stream"]
    assert code.count("\n") == source.count("\n")


@pytest.mark.parametrize(
    "line",
    [
        'S := "a -- b";',
        'S := "say ""-- no"" twice";',
        'S := """" & "-- kept";',
        'C := \'"\' & "-- kept";',
        'S := T\'Image (X) & "-- kept";',
    ],
)
def test_two_dashes_inside_a_string_stay_code(prism, line):
    code = prism.split_streams(f"{line} -- gone\n", "ada")["code_stream"]
    assert line in code
    assert "gone" not in code


def test_an_unterminated_quote_does_not_reach_the_next_line(prism):
    code = prism.split_streams('S := "open\n-- gone\nT := "x";\n', "ada")["code_stream"]
    assert "gone" not in code
    assert 'T := "x";' in code


def test_the_positional_comment_stream_agrees(prism):
    source = "N := Wanted'Image;\n--  doc line\nprocedure P (A : T'Class);\n"
    assert prism.split_positional_comment_stream(source, "ada") == "\n--  doc line\n\n"


NESTED = """procedure Outer is
   N : constant String := Wanted'Image;

   procedure Inner (A : Integer;
                    B : Integer)
   --  why Inner exists
   --  and a second line
   is
   begin
      Helper (A, B);
   end Inner;
begin
   Inner (T'First, T'Last);
end Outer;
"""


def test_a_nested_subprogram_with_a_comment_before_is_owns_its_calls(prism):
    code = prism.split_streams(NESTED, "ada")["code_stream"]
    result = StructuralExtractor("ada", LANGUAGE_DEFINITIONS).splice(code, "")
    calls = {f["name"]: set(f["calls_out_to"]) for f in result["functions"]}
    assert "Helper" in calls["Inner"]
    assert "Helper" not in calls["Outer"]
    assert "Inner" in calls["Outer"]
