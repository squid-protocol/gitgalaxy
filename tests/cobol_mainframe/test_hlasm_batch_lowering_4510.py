# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#4510: batch CALLable CSECT HLASM lowering (`det/hlasm.py`), `det` Java translation, `equivalence_call` +
`cobol_coverage` integration, and literal-pool over-read refusal on CardDemo COBDATFT.asm."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))
sys.path.insert(0, str(ROOT / "tests" / "tools" / "box" / "mvs38j"))

import cobol_coverage as cov  # noqa: E402
import equivalence_call as ecall  # noqa: E402
import equivalence_common as common  # noqa: E402
import hlasm as mvs_hlasm  # noqa: E402
import hlasm_diff  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import hlasm  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import program as det_program  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import source as SRC  # noqa: E402

CORPORA = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))

# Well-formed S/370 batch subroutine matching CardDemo COBDATFT's COCDATFT DSECT, with exact explicit lengths on
# `CLC COINPDT+4(1),=C'-'` and `MVC COERMSG(13),=C'INVALID INPUT'` (fixing AWS COBDATFT's literal-pool over-reads).
DATFMT_ASM = """\
DATFMT   CSECT
         USING DATFMT,R15
         STM   R14,R12,12(R13)
         LA    R12,SAVE
         ST    R13,SAVE+4
         ST    R12,8(,R13)
         DROP  R15
         LR    R13,R12
         LR    R12,R15
         USING DATFMT,R12
         L     R2,0(R1)
         USING COREC,R2
         CLI   COINTYPE,C'1'
         BE    VALIDIN1
         CLI   COINTYPE,C'2'
         BE    VALIDIN2
         B     GOTOERR
VALIDIN1 EQU   *
         CLC   COINPDT+4(1),=C'-'
         BE    GOTOERR
         CLI   COOUTYPE,C'2'
         BE    GOTOERR
         MVC   COOUTDT(4),COINPDT
         MVI   COOUTDT+4,C'-'
         MVC   COOUTDT+5(2),COINPDT+4
         MVI   COOUTDT+7,C'-'
         MVC   COOUTDT+8(2),COINPDT+6
         SR    R15,R15
         B     EXITL
VALIDIN2 EQU   *
         CLI   COOUTYPE,C'1'
         BE    GOTOERR
         MVC   COOUTDT(4),COINPDT
         MVC   COOUTDT+4(2),COINPDT+5
         MVC   COOUTDT+6(2),COINPDT+8
         SR    R15,R15
         B     EXITL
GOTOERR  EQU   *
         MVC   COERMSG(13),=C'INVALID INPUT'
         LA    R15,8
EXITL    EQU   *
         L     R13,SAVE+4
         L     R14,12(,R13)
         LM    R0,R12,20(R13)
         BR    R14
SAVE     DS    18F
         COPY  COCDATFT
R0       EQU   0
R1       EQU   1
R2       EQU   2
R12      EQU   12
R13      EQU   13
R14      EQU   14
R15      EQU   15
         END
"""

COCDATFT_MAC = """\
COCDATFT        DSECT
COREC           EQU *
COINTYPE        DS    CL1
COINPDT         DS    CL20
COOUTYPE        DS    CL1
COOUTDT         DS    CL20
COERMSG         DS    CL38
"""


def _stage_datfmt(tmp_path: Path) -> tuple[Path, Path]:
    asm = tmp_path / "DATFMT.asm"
    mac_dir = tmp_path / "maclib"
    mac_dir.mkdir()
    asm.write_text(DATFMT_ASM, encoding="ascii")
    (mac_dir / "COCDATFT.mac").write_text(COCDATFT_MAC, encoding="ascii")
    return asm, mac_dir


def test_batch_csect_lowers_with_copy_dsect_and_goback(tmp_path: Path):
    asm, mac_dir = _stage_datfmt(tmp_path)
    lowered = hlasm.lower_text(asm.read_text(encoding="ascii"), asm.name, copy_dirs=[mac_dir])
    assert "PROGRAM-ID. DATFMT." in lowered
    assert "LINKAGE SECTION." in lowered
    assert "01  COCDATFT." in lowered
    assert "PROCEDURE DIVISION USING COCDATFT." in lowered
    assert "MOVE '-'" in lowered and "TO COOUTDT(5:1)" in lowered
    assert "MOVE 'INVALID INPUT'" in lowered
    assert "MOVE HL-R15 TO RETURN-CODE" in lowered
    assert "GOBACK." in lowered
    assert all(len(ln) <= 72 for ln in lowered.splitlines())


def test_batch_csect_translates_whole_through_det_translator_with_zero_holes(tmp_path: Path):
    asm, mac_dir = _stage_datfmt(tmp_path)
    lines = SRC.program_lines(asm, [mac_dir])
    assert any("PROGRAM-ID. DATFMT." in ln.text for ln in lines)
    stub = (
        "package com.example.service;\n"
        "import com.example.cobolrt.CobolRef;\n"
        "public class DatfmtService {\n"
        "    public int handleCall(CobolRef<String> cocdatft) { return 0; }\n"
        "}\n"
    )
    res = det_program.translate(asm, [mac_dir], stub, "com.example")
    assert res.stats["holes"] == [], res.stats["holes"]
    assert res.stats["statements"] > 0 and res.stats["translated"] == res.stats["statements"]
    assert "class DatfmtService" in res.java


def test_batch_csect_mvs38j_deck_and_coverage_inventory(tmp_path: Path):
    asm, mac_dir = _stage_datfmt(tmp_path)
    # Coverage inventory lowers DATFMT.asm through det/hlasm.py and discovers all paragraphs/branches
    inv = cov.inventory(asm, copybook_root=mac_dir)
    assert inv.program == "DATFMT"
    assert {"VALIDIN1", "VALIDIN2", "GOTOERR", "EXITL"} <= {u["name"] for u in inv.units}
    assert len(inv.branches) >= 5

    # MVS 3.8J IFOX00 runner builds a valid 80-column deck for the same unmodified source
    fields, reclen, records = mvs_hlasm.generate_dsect_call_inputs(mac_dir, "COCDATFT.mac", "COCDATFT", count=2)
    deck = mvs_hlasm.build_hlasm_deck(asm, records, reclen, copy_dirs=[mac_dir], job="DATFMT")
    assert all(len(c) <= 80 for c in deck.splitlines())
    assert "./ ADD NAME=COCDATFT" in deck and "=V(DATFMT)" in deck and len(fields) == 5


@pytest.mark.skipif(
    not (CORPORA / "aws-mainframe-modernization-carddemo" / "app" / "asm" / "COBDATFT.asm").is_file(),
    reason="carddemo corpus not fetched",
)
def test_carddemo_cobdatft_literal_overread_is_faithfully_refused():
    """CardDemo's COBDATFT.asm codes `CLC COINPDT+4,=C'-'` (16 bytes vs 1-byte literal) and
    `MVC COERMSG,=C'INVALID INPUT'` (38 bytes vs 13-byte literal); det/hlasm.py refuses the literal-pool over-read."""
    cd = CORPORA / "aws-mainframe-modernization-carddemo"
    asm = cd / "app" / "asm" / "COBDATFT.asm"
    with pytest.raises(hlasm.Refused, match=r"CLC COINPDT\+4,=C'-' \(length 16 != literal 1\)"):
        hlasm.lower_text(asm.read_text(encoding="latin-1"), asm.name, copy_dirs=[cd / "app" / "maclib"])


def test_batch_and_arithmetic_refusals(tmp_path: Path):
    # Overflow CC 3 after arithmetic is refused by name
    prog = "\n".join(
        [
            "P        CSECT",
            "         LA    R2,1",
            "         AR    R2,R2",
            "         BO    DONE",
            "DONE     EQU   *",
            "         BR    R14",
            "R2       EQU   2",
            "R14      EQU   14",
            "         END",
        ]
    )
    with pytest.raises(hlasm.Refused, match="overflow CC 3"):
        hlasm.lower_text(prog, "ovf.asm")

    # Non-standard STM is refused
    bad_stm = "P        CSECT\n         STM   R2,R5,0(R13)\n         BR    R14\nR2 EQU 2\nR5 EQU 5\nR13 EQU 13\nR14 EQU 14\n         END\n"
    with pytest.raises(hlasm.Refused, match="STM"):
        hlasm.lower_text(bad_stm, "stm.asm")

    # Unresolved COPY is refused by name
    bad_copy = "P        CSECT\n         COPY  MISSING\n         BR    R14\nR14 EQU 14\n         END\n"
    with pytest.raises(hlasm.Refused, match="COPY MISSING"):
        hlasm.lower_text(bad_copy, "cpy.asm", copy_dirs=[tmp_path])


@pytest.mark.skipif(hlasm_diff.available() is not None, reason="pinned GnuCOBOL oracle image not available")
def test_batch_csect_runs_end_to_end_in_equivalence_call_harness(tmp_path: Path):
    """Lowered DATFMT.asm compiles and runs under GnuCOBOL via equivalence_call.run_cobol with DSECT arguments."""
    asm, mac_dir = _stage_datfmt(tmp_path)
    case = {
        "name": "datfmt-call",
        "kind": "call",
        "program": "DATFMT",
        "program_source": "DATFMT.asm",
        "copy_dirs": ["maclib"],
        "using": [
            {
                "name": "COCDATFT",
                "size": 80,
                "record": {"copybook": "maclib/COCDATFT.mac", "name": "COCDATFT"},
            }
        ],
        "calls": [
            {
                "name": "type1-to-iso",
                "args": [{"COINTYPE": "1", "COINPDT": "20261224", "COOUTYPE": "1"}],
            },
            {
                "name": "type2-to-compact",
                "args": [{"COINTYPE": "2", "COINPDT": "2026-12-24", "COOUTYPE": "2"}],
            },
            {
                "name": "bad-type",
                "args": [{"COINTYPE": "9", "COINPDT": "20261224", "COOUTYPE": "1"}],
            },
        ],
    }
    raw = ecall.run_cobol(case, tmp_path, tmp_path / "work")
    reclen = ecall.reclen(case)
    assert len(raw) == 3 * reclen
    fields = common.layout_fields(tmp_path, "maclib/COCDATFT.mac", "COCDATFT")

    def decode_call(i: int) -> tuple[dict[str, str], str]:
        rec = raw[i * reclen : (i + 1) * reclen]
        vals = {
            f["name"]: str(
                common.decode_field(rec[f["offset"] : f["offset"] + f["bytes"]], f["pic"], f["usage"])
            ).rstrip()
            for f in fields
        }
        rc = rec[80:85].decode("ascii")
        return vals, rc

    v0, rc0 = decode_call(0)
    assert v0["COOUTDT"] == "2026-12-24" and v0["COERMSG"] == "" and rc0 == "+0000"
    v1, rc1 = decode_call(1)
    assert v1["COOUTDT"] == "20261224" and v1["COERMSG"] == "" and rc1 == "+0000"
    v2, rc2 = decode_call(2)
    assert v2["COERMSG"] == "INVALID INPUT" and rc2 == "+0008"


def _returning(*epilogue: str) -> str:
    body = ["RCPROG   CSECT", "         STM   14,12,12(13)", "         BALR  12,0", "         USING *,12",
            "         LA    15,8", *epilogue, "         BR    14", "         END"]  # fmt: skip
    return "\n".join(body) + "\n"


@pytest.mark.parametrize(
    "epilogue",
    [
        ["         LM    14,12,12(13)"],
        ["         LM    14,12,12(13)", "         LR    15,2"],
    ],
)
def test_a_return_code_lost_to_lm_14_12_is_refused(epilogue):
    """`LM 14,12` reloads R15 with the value the caller passed (POPS, LOAD MULTIPLE wraps from 15 to 0), so a
    code set before it is gone."""
    with pytest.raises(hlasm.Refused, match="R15 is not set again"):
        hlasm.lower_text(_returning(*epilogue), "RCPROG.asm")


@pytest.mark.parametrize(
    "epilogue",
    [
        ["         LM    14,12,12(13)", "         SR    15,15"],
        ["         LM    14,12,12(13)", "         LA    15,4"],
        ["         L     14,12(,13)", "         LM    0,12,20(13)"],
    ],
)
def test_the_returns_that_keep_or_reset_r15_lower(epilogue):
    assert "GOBACK" in hlasm.lower_text(_returning(*epilogue), "RCPROG.asm")
