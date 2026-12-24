# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#11944: fixture tests for the shared HLASM statement reader (`gitgalaxy/core/hlasm_statements.py`)
settling each disagreement between the five product readers against SC26-4940."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from gitgalaxy.core import bms_screen_fields as bms
from gitgalaxy.core import cics_macro_level as macro
from gitgalaxy.core import hlasm_cics as hc
from gitgalaxy.core.hlasm_statements import (
    ContinuationError,
    is_comment,
    is_continued,
    read_statements,
)
from gitgalaxy.core.source_text import read_source
from gitgalaxy.tools.cobol_to_java.det import contract as det_contract
from gitgalaxy.tools.cobol_to_java.det import hlasm as det_hlasm

ROOT = Path(__file__).resolve().parents[2]
CORPORA = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))


def _card(body: str, cont: str = " ", seq: str = "") -> str:
    """Build an 80-column fixed-format HLASM card: cols 1-71 `body`, col 72 `cont`, cols 73-80 `seq`."""
    assert len(body) <= 71, f"body too long ({len(body)}): {body!r}"
    return f"{body:<71}{cont}{seq}"


def test_comments_blank_cards_and_sequence_numbers():
    src = "\n".join(
        [
            "* ordinary comment",
            ".* macro comment",
            _card("", " ", "00010000"),  # blank cols 1-71 with sequence field in 73-80
            _card("LABEL    MVC   A,B   INLINE REMARK", " ", "00020000"),
            _card("         BR    R14", " ", "00030000"),
        ]
    )
    assert is_comment("* foo") and is_comment(".* bar") and not is_comment(" * indented")
    stmts = read_statements(src)
    assert [(s.line, s.end_line, s.label, s.op, s.operands) for s in stmts] == [
        (4, 4, "LABEL", "MVC", "A,B"),
        (5, 5, "", "BR", "R14"),
    ]


def test_continuation_col72_vs_tab_vs_col73_drift_and_sequence_numbers():
    col72 = _card("         EXEC CICS WRITEQ TD QUEUE('Q')", "X")
    tab72 = _card("         MVC   A,B", "\t")
    seq73 = _card("         MVC   A,B", " ", "00010000")
    drift73 = _card("         EXEC CICS WRITEQ TD QUEUE('@tdq@') FROM(TD_DATA)", " ", "X")

    assert is_continued(col72) and is_continued(col72, allow_col73_drift=True)
    assert not is_continued(tab72) and not is_continued(tab72, allow_col73_drift=True)
    assert not is_continued(seq73) and not is_continued(seq73, allow_col73_drift=True)
    # Drifted lone mark in col 73 (zECS ZECS002.asm:296 / ZECSNC.asm:219) is opt-in
    assert not is_continued(drift73, allow_col73_drift=False)
    assert is_continued(drift73, allow_col73_drift=True)

    # All four assembler product callers join the zECS drifted col-73 EXEC CICS line into one statement
    src = "\n".join([drift73, "                LENGTH(TD_LEN) NOHANDLE"])
    assert len(read_statements(src, allow_col73_drift=False)) == 2
    stmts = read_statements(src, allow_col73_drift=True, col1_15="exec_keep")
    assert len(stmts) == 1
    assert stmts[0].line == 1 and stmts[0].end_line == 2
    assert stmts[0].op == "EXEC"
    assert stmts[0].operands == "CICS WRITEQ TD QUEUE('@tdq@') FROM(TD_DATA) LENGTH(TD_LEN) NOHANDLE"
    assert len(macro._asm_statements(src.splitlines())) == 1
    assert len(det_contract._asm_statements(src)) == 1
    assert len(det_hlasm.statements(src)) == 1
    assert hc.cics_stream(src).splitlines()[1].endswith(" END-EXEC")


def test_continuation_text_before_col16_policies_for_exec_and_non_exec():
    # zECS ZECS002.asm:164-165: `NOHANDLE` starts at column 15 (14 leading spaces) on EXEC CICS
    exec_src = "\n".join(
        [
            _card("         EXEC CICS VERIFY USERID(U) PASSWORD(P)", "X"),
            "              NOHANDLE",
        ]
    )
    assert read_statements(exec_src, col1_15="col16")[0].operands.endswith("OHANDLE")
    assert read_statements(exec_src, col1_15="exec_keep")[0].operands.endswith("NOHANDLE")
    assert read_statements(exec_src, col1_15="raise_non_exec")[0].operands.endswith("NOHANDLE")
    with pytest.raises(ContinuationError) as exc_info:
        read_statements(exec_src, col1_15="raise")
    assert exc_info.value.line == 2

    # CardDemo MVSWAIT.asm:25-26: remark overflow puts 'v' in col 72, next card has `SR 15,15` in cols 10-15
    mvswait_src = "\n".join(
        [
            "         MVI   12(13),X'FF'            *ML purpose of this? - can we remove it?",
            "         SR    15,15                   ZERO R15 BEFORE RETURN",
        ]
    )
    with pytest.raises(ContinuationError) as exc_non_exec:
        read_statements(mvswait_src, col1_15="raise_non_exec")
    assert exc_non_exec.value.line == 2
    with pytest.raises(det_hlasm.Refused, match="line 2: continuation text before column 16"):
        det_hlasm.statements(mvswait_src)
    # Non-raising callers isolate line 1's operand cleanly without corrupting it with line 2's text
    for policy in ("col16", "exec_keep"):
        stmts = read_statements(mvswait_src, col1_15=policy)  # type: ignore[arg-type]
        assert len(stmts) == 1 and stmts[0].op == "MVI" and stmts[0].operands == "12(13),X'FF'"


def test_quoted_literal_split_and_trailing_comma_and_remark_continuations():
    # Mid-word quoted literal split across col 71 / col 16 (CBSA BMS shape) + doubled '' escape
    prefix = "F1       DFHMDF POS=(22,2),LENGTH=46,INITIAL='Can''t wait to pr"
    line1 = f"{prefix:<71}X"
    line2 = "               ess Enter.'"
    # Trailing-comma continuation with inline remarks on line 1
    line3 = _card("F2       DFHMDF POS=(1,1),   INLINE REMARK", "X")
    line4 = "               LENGTH=10,ATTRB=(PROT)"
    # Remark-only continuation (no trailing comma before remark)
    line5 = _card("         MVC   A,B   FIRST LINE OF REMARK", "X")
    line6 = "               SECOND LINE OF REMARK ONLY"

    src = "\n".join([line1, line2, line3, line4, line5, line6])
    stmts = read_statements(src, allow_col73_drift=False, col1_15="col16")
    assert [(s.line, s.end_line, s.label, s.op) for s in stmts] == [
        (1, 2, "F1", "DFHMDF"),
        (3, 4, "F2", "DFHMDF"),
        (5, 6, "", "MVC"),
    ]
    assert "INITIAL='Can''t wait to pr" in stmts[0].operands
    assert stmts[0].operands.endswith("ess Enter.'")
    assert stmts[1].operands == "POS=(1,1),LENGTH=10,ATTRB=(PROT)"
    assert stmts[2].operands == "A,B"
    # BMS caller filters to BMS macros and preserves the exact split literal
    bms_rows = bms._statements(src)
    assert [r[1] for r in bms_rows] == ["F1", "F2"]


def test_continuation_cap_prevents_unbounded_walk():
    lines = [_card("         DC    C'A',", "X")] + [_card("               C'B',", "X") for _ in range(10)]
    stmts = read_statements(lines, max_continuations=3)
    assert stmts[0].line == 1 and stmts[0].end_line == 4


@pytest.mark.skipif(not (CORPORA / "zecs" / "Source" / "ZECS002.asm").is_file(), reason="zecs corpus not fetched")
def test_all_assembler_callers_agree_on_zecs_sources():
    for name in ("ZECS002.asm", "ZECSNC.asm"):
        text = read_source(CORPORA / "zecs" / "Source" / name).text
        s_dh = det_hlasm.statements(text)
        s_ct = det_contract._asm_statements(text)
        s_mac = macro._asm_statements(text.splitlines())
        assert len(s_dh) == len(s_ct) == len(s_mac), name
        assert [(s.line, s.label, s.op, s.operands) for s in s_dh] == s_ct
        assert [s.line for s in s_dh] == [ln for ln, _ in s_mac]
