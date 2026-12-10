"""#4305: inline PERFORM forms name no paragraph, yet calls_out read the word after PERFORM as a
callee: `PERFORM WS-N TIMES` / `PERFORM 3 TIMES` gave `WS-N` / `3`, `PERFORM FOREVER` `FOREVER`,
`PERFORM TEST BEFORE|AFTER` (WITH omitted) `TEST`, and `EXIT PERFORM [CYCLE]` the next word
(`END-IF`, `CYCLE`). Out-of-line `PERFORM PARA-X 3 TIMES` still calls PARA-X (estate-crucible H-0006).

#10725: `PERFORM A THRU B` links, and keeps in use, every procedure from A to B."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

P = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
SRC = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. REPRO3.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-I                   PIC 9(4) COMP VALUE 0.
       01  WS-N                   PIC 9(4) COMP VALUE 3.
       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM WS-N TIMES
              ADD 1 TO WS-I
           END-PERFORM
           PERFORM 3 TIMES
              ADD 1 TO WS-I
           END-PERFORM
           PERFORM FOREVER
              ADD 1 TO WS-I
              IF WS-I > 50 EXIT PERFORM END-IF
              IF WS-I > 60 EXIT PERFORM CYCLE END-IF
           END-PERFORM
           PERFORM WITH TEST AFTER VARYING WS-I FROM 1 BY 1
                   UNTIL WS-I > 2
              DISPLAY WS-I
           END-PERFORM
           PERFORM TEST BEFORE UNTIL WS-I > 9
              ADD 1 TO WS-I
           END-PERFORM
           PERFORM WORK-PARA WITH TEST AFTER UNTIL WS-I > 20
           PERFORM WORK-PARA 3 TIMES
           PERFORM TIMES-PARA WS-N TIMES
           PERFORM WORK-PARA THRU WORK-EXIT
           CALL 'CBLTDLI' USING WS-I
           STOP RUN.
       WORK-PARA.
           ADD 1 TO WS-I.
       TIMES-PARA.
           EXIT.
       WORK-EXIT.
           EXIT.
"""


def test_inline_perform_forms_draw_no_callee():
    st = P.split_streams(SRC, "cobol")
    out = StructuralExtractor("cobol", LANGUAGE_DEFINITIONS).splice(
        code_stream=st["code_stream"],
        comment_stream=st["comment_stream"],
        raw_content=SRC,
        positional_comment_stream=P.split_positional_comment_stream(SRC, "cobol"),
    )
    calls = {f["name"]: f["calls_out_to"] for f in out["functions"]}
    # WORK-PARA (WITH TEST AFTER, and `3 TIMES` out of line) and TIMES-PARA (`WS-N TIMES` out of
    # line) are real; CBLTDLI is a real CALL; WORK-EXIT ends the THRU range (#10725), added after.
    assert calls["MAIN-PARA"] == ["WORK-PARA", "TIMES-PARA", "CBLTDLI", "WORK-EXIT"]


HEAD = "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. {0}.\n       PROCEDURE DIVISION.\n"
ORPHAN = 1


def para(name, *lines):
    return f"       {name}.\n" + "".join(f"           {line}\n" for line in lines or ("CONTINUE.",))


def section(name):
    return f"       {name} SECTION.\n"


def units(*parts, program="APP"):
    out = StructuralExtractor("cobol", LANGUAGE_DEFINITIONS).splice(HEAD.format(program) + "".join(parts), "")
    return {f["name"]: f for f in out["functions"]}


def calls(found, name="MAIN-PARA"):
    return {c.upper() for c in found[name]["calls_out_to"]}


RANGE = (para("P1"), para("P-MID"), para("P2"), para("P-AFTER"))


@pytest.mark.parametrize(
    "statement",
    [
        "PERFORM P1 THRU P2.",
        "PERFORM P1 THROUGH P2.",
        "perform p1 thru p2.",
        "PERFORM P1 THRU P2 3 TIMES.",
        "PERFORM P1 THRU P2 UNTIL WS-X = 1.",
        "PERFORM P1\n               THRU P2.",
    ],
)
def test_every_phrase_form_runs_the_whole_range(statement):
    found = units(para("MAIN-PARA", statement, "GOBACK."), *RANGE)
    assert calls(found) >= {"P1", "P-MID", "P2"}
    assert "P-AFTER" not in calls(found)
    assert [found[n]["usage_status"] for n in ("P1", "P-MID", "P2")] == [0, 0, 0]
    assert found["P-AFTER"]["usage_status"] == ORPHAN


def test_a_section_end_brings_its_paragraphs():
    found = units(
        para("MAIN-PARA", "PERFORM S1 THRU S2.", "GOBACK."),
        section("S1"),
        para("P1"),
        section("S2"),
        para("P2"),
        section("S3"),
        para("P3"),
    )
    assert calls(found) >= {"S1", "P1", "S2", "P2"}
    assert not calls(found) & {"S3", "P3"}


def test_a_qualified_end_picks_its_section():
    found = units(
        section("MAIN-SECT"),
        para("MAIN-PARA", "PERFORM P1 OF S2 THRU P2 IN S2.", "GOBACK."),
        section("S1"),
        para("P1"),
        para("ONLY-S1"),
        section("S2"),
        para("P1"),
        para("ONLY-S2"),
        para("P2"),
    )
    assert calls(found) >= {"ONLY-S2", "P2"}
    assert "ONLY-S1" not in calls(found)


def test_a_range_stays_in_its_own_program():
    code = (
        HEAD.format("APP")
        + para("MAIN-PARA", "PERFORM P1 THRU P2.", "GOBACK.")
        + para("P1")
        + para("P2")
        + "       END PROGRAM APP.\n"
        + HEAD.format("OTHER")
        + para("P1")
        + para("ELSEWHERE")
        + para("P2")
    )
    out = StructuralExtractor("cobol", LANGUAGE_DEFINITIONS).splice(code, "")
    main = next(f for f in out["functions"] if f["name"] == "MAIN-PARA")
    assert "ELSEWHERE" not in main["calls_out_to"]


def test_a_range_inside_a_literal_draws_nothing():
    found = units(para("MAIN-PARA", "DISPLAY 'PERFORM P1 THRU P2'.", "PERFORM P1.", "GOBACK."), *RANGE)
    assert not calls(found) & {"P-MID", "P2"}


def test_a_reversed_range_links_only_its_two_ends():
    found = units(para("MAIN-PARA", "PERFORM P2 THRU P1.", "GOBACK."), *RANGE)
    assert calls(found) >= {"P1", "P2"}
    assert "P-MID" not in calls(found)


def test_a_duplicated_middle_name_gets_no_edge():
    found = units(
        section("MAIN-SECT"),
        para("MAIN-PARA", "PERFORM P1 THRU P2.", "GOBACK."),
        para("P1"),
        para("TWICE"),
        para("P2"),
        section("S2"),
        para("TWICE"),
    )
    assert "TWICE" not in calls(found)
