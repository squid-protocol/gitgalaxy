"""easytrieve strict structural-signature coverage."""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune


def test_easytrieve_calls_out_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["calls_out"]

    assert rule.findall("PERFORM MY-PROC") == ["MY-PROC"]
    assert rule.findall("  CALL EXTERNAL-PGM") == ["EXTERNAL-PGM"]
    assert rule.findall("EXEC SUB-01") == ["SUB-01"]

    assert rule.findall("PERFORM") == []

    assert rule.groups == 1
    assert_redos_immune(rule, "PERFORM " + "A" * 100000)


def test_easytrieve_func_start_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["func_start"]

    assert [m.group(1) for m in rule.finditer("JOB INPUT FILEA\n")] == ["INPUT"]
    assert [m.group(1) for m in rule.finditer("PROC MY-PROC\n")] == ["MY-PROC"]
    assert [m.group(1) for m in rule.finditer("MACRO MY-MACRO\n")] == ["MY-MACRO"]

    # Must be at line start
    assert [m.group(1) for m in rule.finditer("  PROC SUB")] == ["SUB"]
    assert [m.group(1) for m in rule.finditer("IF X = Y PROC SUB")] == []

    assert rule.groups == 1
    assert_redos_immune(rule, "PROC " + "A" * 100000)


def test_easytrieve_branch_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["branch"]

    assert len(rule.findall("IF A = B")) == 1
    assert len(rule.findall("END-IF")) == 1
    assert len(rule.findall("DO WHILE")) == 2

    assert_redos_immune(rule, "IF " + "A" * 100000)


def test_easytrieve_io_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["io"]

    assert len(rule.findall("GET FILEA")) == 1
    assert len(rule.findall("PRINT REPORT-1")) == 1
    assert len(rule.findall("WRITE FILEB FROM REC")) == 1

    assert_redos_immune(rule, "GET " + "A" * 100000)


def test_easytrieve_state_mutation_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["state_mutation"]

    assert [m.group(1) for m in rule.finditer("X = 1\n")] == ["X"]
    assert [m.group(1) for m in rule.finditer("  FIELD-A = B\n")] == ["FIELD-A"]
    # move to syntax does not capture group 1, it just matches
    assert len(rule.findall("MOVE 'A' TO B")) == 1

    assert_redos_immune(rule, "X = " + "1" * 100000)
    assert_redos_immune(rule, "MOVE " + "A" * 100000 + " TO B")


def test_easytrieve_dead_code_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["dead_code"]

    assert len(rule.findall("* IF A = B")) == 1
    assert len(rule.findall("  * PERFORM X")) == 1
    assert len(rule.findall("* just a comment")) == 0

    assert_redos_immune(rule, "* IF " + "A" * 100000)


def test_easytrieve_structural_boundaries_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["structural_boundaries"]

    assert len(rule.findall("END-PROC")) == 1
    assert len(rule.findall("END-MACRO")) == 1
    assert len(rule.findall("RETURN")) == 1
    assert len(rule.findall("GOTO XYZ")) == 1
    assert len(rule.findall("GO TO ABC")) == 1


def test_easytrieve_high_risk_execution_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["high_risk_execution"]

    assert len(rule.findall("STOP EXECUTE")) == 1
    assert len(rule.findall("EXIT")) == 1


def test_easytrieve_hardcoded_secrets_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["hardcoded_secrets"]

    assert len(rule.findall("PASSWORD = 'mysecret'")) == 1
    assert len(rule.findall('PWD = "supersecret123"')) == 1
    assert len(rule.findall("SECRET='small'")) == 1
    assert len(rule.findall("PASSWORD = 'x'")) == 0  # too short


def test_easytrieve_macros_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["macros"]

    assert len(rule.findall("MACRO MY-MAC")) == 1
    assert len(rule.findall("  MACRO")) == 1
    assert len(rule.findall("X = MACRO")) == 0


def test_easytrieve_planned_debt_strict():
    lang = LANGUAGE_DEFINITIONS["easytrieve"]
    rule = lang["rules"]["planned_debt"]

    assert len(rule.findall("* TODO: fix this")) == 1
    assert len(rule.findall("  * STUB : later")) == 1
    assert len(rule.findall("* FIXME later")) == 0  # fragile_debt's marker
    assert len(rule.findall("MOVE TODO-COUNT TO X")) == 0
    assert_redos_immune(rule, "* " + "TODO-" * 20000)


def test_easytrieve_internal_discriminator_strict():
    disc = LANGUAGE_DEFINITIONS["easytrieve"]["internal_discriminator"]
    assert disc is not None

    # Positive matches: Easytrieve statement shapes
    assert disc.search("FILE INPUT1")
    assert disc.search("  FILE INPUT1 FB(80 800)")
    assert disc.search("FILE &FILE ORGANIZATION &ORG")
    assert disc.search("JOB INPUT")
    assert disc.search("JOB INPUT FILEA")
    assert disc.search("  JOB INPUT(INPUT1)")
    assert disc.search("JOB MYJOB INPUT(PERSNL)")
    assert disc.search("PRINT")
    assert disc.search("PRINT REPORT-1")
    assert disc.search("  PRINT RPT1")
    assert disc.search("REPORT REPORT-1")
    assert disc.search("PROC MY-PROC")
    assert disc.search("MACRO 2 FILE SIZE")
    assert disc.search("MACRO &COUNT")
    assert disc.search("MACRO MYMAC")
    assert disc.search("END-PROC")
    assert disc.search("END-MACRO")
    assert disc.search("END-JOB")
    assert disc.search("END-REPORT")
    assert disc.search("%MSTFILE CUSTOMER 100")
    # Names that merely START with an HLASM opcode spelling (the opcode guard is word-bounded)
    assert disc.search("FILE DSNIN FB(80 800)")
    assert disc.search("FILE STUDENT FB(80 800)")
    assert disc.search("FILE LAYOUT")
    assert disc.search("JOB JOBS")
    assert disc.search("PRINT ONELINE")
    assert disc.search("REPORT STATS")
    assert disc.search("SORT STFILE")

    # Negative matches: HLASM labels followed by HLASM opcodes
    assert not disc.search("FILE     DC    CL80' '")
    assert not disc.search("FILE     DS    0H")
    assert not disc.search("FILE     EQU   *")
    assert not disc.search("JOB      CSECT")
    assert not disc.search("JOB      USING *,15")
    assert not disc.search("PRINT    EQU   *")
    assert not disc.search("         PRINT NOGEN")
    assert not disc.search("         PRINT GEN")

    # #7064: NASM / preprocessor `%` directives are not Easytrieve macro calls
    for directive in (
        "%macro proc 1",
        "%MACRO proc 1",
        "%endmacro",
        "%define X 1",
        "%xdefine X 1",
        "%include 'a.inc'",
        "%ifdef X",
        "%ifndef X",
        "%ifnidni a, b",
        "%elifdef X",
        "%else",
        "%endif",
        "%rep 4",
        "%endrep",
        "%assign i 1",
        "%1:",
    ):
        assert not disc.search(directive), directive
    assert disc.search("%MACROX 1")  # a name that merely starts with a directive word

    # ReDoS immunity
    assert_redos_immune(disc, "   " * 10000)
    assert_redos_immune(disc, "FILE " + "A" * 100000)
    assert_redos_immune(disc, "JOB " + "A" * 100000)
    assert_redos_immune(disc, "PRINT " + "A" * 100000)
    assert_redos_immune(disc, "MACRO " + "A" * 100000)
    assert_redos_immune(disc, "%" + "A" * 100000)
    assert_redos_immune(disc, "END-MACRO" + "A" * 100000)


def test_easytrieve_column1_star_comment_not_in_code_stream_9304():
    """#9304: a column-1 `*` line is a comment; keywords in it must not reach code_stream."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS

    p = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    res = p.split_streams("* IF GET STOP\nIF A EQ B\n  GET F\nEND-IF\n", "easytrieve")
    assert "STOP" not in res["code_stream"] and "GET STOP" not in res["code_stream"]
    assert "* IF GET STOP" in res["comment_stream"]
    assert "IF A EQ B" in res["code_stream"] and "GET F" in res["code_stream"]
    # an indented `*` is not column 1: stays code (multiplication / continuation text)
    res = p.split_streams("  X = A * B\n", "easytrieve")
    assert "A * B" in res["code_stream"]


def _count(family, text):
    rule = LANGUAGE_DEFINITIONS["easytrieve"]["rules"][family]
    return sum(1 for _ in rule.finditer(text))


@pytest.mark.parametrize(
    "family,line",
    [
        ("ui_framework", "SCREEN NAME MENU-SCR"),
        ("ui_framework", "SCREEN UPPERCASE"),
        ("ui_framework", "  BEFORE-SCREEN. PROC"),
        ("ui_framework", "AFTER-SCREEN. PROC"),
        ("ui_framework", "  ROW 3 WORK-DESCRIPTION"),
        ("ui_framework", "  KEY F3 NAME 'EXIT' EXIT"),
        ("ui_framework", "  KEY PF12"),
        ("ui_framework", "  DEFAULT FIELD ATTR BLUE"),
        ("ui_framework", "  MESSAGE 'NOT FOUND' LEVEL WARNING"),
        ("ui_framework", "  CURSOR AT EMP#"),
        ("ui_framework", "  RESHOW"),
        ("ui_framework", "  REFRESH"),
        ("globals", "WS-COUNT   W  4  N  VALUE 0"),
        ("globals", "  DEFINE WS-NAME S 20 A"),
        ("cleanup", "  CLOSE PERSNL"),
        ("cleanup", "  SQL CLOSE CUR1"),
        ("cleanup", "  RELEASE PERSNL"),
        ("cleanup", "  DELETE FROM PERSNL"),
        ("cleanup", "  SQL DELETE FROM EMP WHERE ID = 1"),
        ("cleanup", "  WRITE VSAMF DELETE"),
        ("cleanup", "  SQL DROP TABLE WORKTAB"),
        ("cleanup", "  SQL DISCONNECT ALL"),
        ("cleanup", "  SQL CONNECT RESET"),
        ("debug_prints", "  DISPLAY 'KEY=' WS-KEY"),
        ("debug_prints", "DISPLAY SYSPRINT HEX WS-REC"),
        ("ownership", "* Author: Pat Example          *"),
        ("ownership", "** MAINTAINER: BATCH TEAM"),
        ("fragile_debt", "* HACK: skips the header record"),
        ("fragile_debt", "* FIXME later"),
        ("spec_exposure", "* implements [SPEC-42]"),
        ("spec_exposure", "* [audit]"),
    ],
)
def test_easytrieve_family_counts(family, line):
    assert _count(family, line) == 1


@pytest.mark.parametrize(
    "family,line",
    [
        ("ui_framework", "PERFORM SCREEN-EDIT"),
        ("ui_framework", "MESSAGE   W  40  A"),
        ("ui_framework", "ROW       10  2   N"),
        ("ui_framework", "  ROW = ROW + 1"),
        ("ui_framework", "  READ PERSNL KEY WS-KEY"),
        ("ui_framework", "  TITLE 1 'PAYROLL'"),
        ("globals", "EMPNAME    17  20  A"),
        ("globals", "EMPNAME    *   20  A"),
        ("globals", "  MOVE W TO X"),
        ("cleanup", "  MOVE CLOSE-DATE TO X"),
        ("cleanup", "  PERFORM CLOSE-FILES"),
        ("cleanup", "  TITLE 1 'MONTH END CLOSE'"),
        ("cleanup", "  SQL DROP DATABASE PAYDB"),
        ("cleanup", "  SQL TRUNCATE TABLE T"),
        ("debug_prints", "  PRINT PAYROLL-RPT"),
        ("debug_prints", "  MOVE DISPLAY-NAME TO X"),
        ("ownership", "* the owner of the record is unknown"),
        ("ownership", "* Author:"),
        ("fragile_debt", "* TODO: fix"),
        ("spec_exposure", "* see SPEC 42"),
    ],
)
def test_easytrieve_family_ignores(family, line):
    assert _count(family, line) == 0


@pytest.mark.parametrize(
    "family",
    ["ui_framework", "globals", "cleanup", "debug_prints", "ownership", "fragile_debt", "spec_exposure"],
)
def test_easytrieve_new_family_redos(family):
    rule = LANGUAGE_DEFINITIONS["easytrieve"]["rules"][family]
    for payload in (
        " " * 100000,
        "A" * 100000,
        "* Author:" + " *" * 50000 + "x",
        "* Author: " + "* " * 50000,
        ". " * 50000,
        "SCREEN" + " " * 100000,
        "WRITE " + "A" * 100000,
        "[" + " " * 100000,
    ):
        assert_redos_immune(rule, payload)


def test_easytrieve_display_is_not_io():
    assert _count("io", "  DISPLAY 'X'") == 0
    assert _count("io", "  PRINT RPT") == 1


def test_easytrieve_commented_statements_do_not_count():
    """Comment-surface families read comments; code families must not."""
    from gitgalaxy.core.prism import Prism
    from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS

    p = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    res = p.split_streams("* CLOSE F1\n* SCREEN NAME X\n* DISPLAY 'A'\n  CLOSE F1\n", "easytrieve")
    assert _count("cleanup", res["code_stream"]) == 1
    assert _count("ui_framework", res["code_stream"]) == 0
    assert _count("debug_prints", res["code_stream"]) == 0


def test_easytrieve_time_date_logic_strict():
    rule = LANGUAGE_DEFINITIONS["easytrieve"]["rules"]["time_date_logic"]

    code = "WS-DAY = SYSDATE\nH = SYSDATE-LONG\nT = SYSTIME\n%DATECONV D1 'MMDDYY' D2 'YYDDD'\n"
    assert rule.findall(code) == ["SYSDATE", "SYSDATE-LONG", "SYSTIME", "%DATECONV"]
    assert rule.findall("%DATECALC D1 'MMDDYY' PLUS 30 D2\n%DATEVAL D1 'MMDDYY'") == ["%DATECALC", "%DATEVAL"]

    # A hyphen is a name character: these are user fields and macros
    for decoy in ("WS-SYSDATE = 1", "SYSDATE-SAVE = X", "SYSDATEDISPLAY = X", "SYSTIME-WS = 1", "%DATEVALX F"):
        assert rule.findall(decoy) == [], decoy

    assert_redos_immune(rule, "SYSDATE-" * 20000)
