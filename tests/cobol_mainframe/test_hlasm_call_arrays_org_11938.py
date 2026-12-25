# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#11938 Slice 7: subprogram `CALL` (`CALL sub,(p1,p2,...)` & `=V(sub)` + `BALR 14,15`), aligned `DS nF`/`nH`
arrays (`OCCURS`), `ORG` overlays (`REDEFINES`), and multi-DSECT `USING`/`DROP` rebinding — lowering, zero-hole
`det` Java translation, soundness refusals, independent POPS interpreter checks, and live Docker multi-program
`equivalence_call` test."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import equivalence_call as ecall  # noqa: E402
import equivalence_common as common  # noqa: E402
import hlasm_diff  # noqa: E402
import hlasm_interp as H  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import hlasm  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import program as det_program  # noqa: E402

# Callee batch HLASM subprogram: uses DS 4F array (OCCURS) + BXLE indexed sum + ORG overlay + return code in R15.
SUBCALC_ASM = """\
SUBCALC  CSECT
         STM   R14,R12,12(R13)
         BALR  R12,0
         USING *,R12
         LA    R2,SAVE
         ST    R13,SAVE+4
         ST    R2,8(,R13)
         LR    R13,R2
         L     R8,0(R1)
         USING SUBPARM,R8
*        Build a 4-element fullword array from IN_BASE: base, base*2, base*3, base*4
         ZAP   W_D,IN_BASE
         CVB   R3,W_D
         ST    R3,VALS
         LR    R4,R3
         AR    R4,R3
         ST    R4,VALS+4
         AR    R4,R3
         ST    R4,VALS+8
         AR    R4,R3
         ST    R4,VALS+12
*        Sum VALS[0..3] via indexed BXLE loop
         SR    R2,R2
         SR    R4,R4
         LA    R6,4
         LA    R7,12
SUMVAL   EQU   *
         A     R2,VALS(R4)
         BXLE  R4,R6,SUMVAL
         CVD   R2,W_D
         ZAP   OUT_TOT,W_D
*        Split IN_TAG via ORG overlay (swap halves into OUT_TAG)
         MVC   ORG_BUF,IN_TAG
         MVC   OUT_TAG(4),ORG_LO
         MVC   OUT_TAG+4(4),ORG_HI
*        Return code = 4 if IN_BASE < 0 else 0
         LTR   R3,R3
         BM    NEGRC
         SR    R15,R15
         B     EXITL
NEGRC    EQU   *
         LA    R15,4
EXITL    EQU   *
         L     R13,SAVE+4
         L     R14,12(,R13)
         LM    R0,R12,20(R13)
         BR    R14
SAVE     DS    18F
W_D      DS    D
VALS     DS    4F
ORG_BUF  DS    CL8
         ORG   ORG_BUF
ORG_HI   DS    CL4
ORG_LO   DS    CL4
         ORG
         COPY  SUBPARM
R0       EQU   0
R1       EQU   1
R2       EQU   2
R3       EQU   3
R4       EQU   4
R6       EQU   6
R7       EQU   7
R8       EQU   8
R12      EQU   12
R13      EQU   13
R14      EQU   14
R15      EQU   15
         END
"""

# Caller batch HLASM program: demonstrates multi-DSECT USING/DROP rebinding (reusing R2 across param slots 0 & 1,
# same-slot alternate DSECT overlay, buffer-bound DSECT rebind), DC F'...' constant array, CALL macro, and
# L R15,=V(SUBCALC) + LA R1,PLIST + BALR R14,R15.
MAINDRV_ASM = """\
MAINDRV  CSECT
         STM   R14,R12,12(R13)
         BALR  R12,0
         USING *,R12
         LA    R9,SAVE
         ST    R13,SAVE+4
         ST    R9,8(,R13)
         LR    R13,R9
*        1) Bind param slot 0 (DRVREQ) on R2, read mode & inputs, then rebind slot 0 as DRVALT via DROP+USING
         L     R2,0(R1)
         USING DRVREQ,R2
         MVC   SUB_TAG,REQ_TAG
         ZAP   SUB_BASE,REQ_BASE
         CLI   REQ_MODE,C'V'
         BE    USE_VCON
         DROP  R2
*        2a) Call SUBCALC via IBM CALL macro
         CALL  SUBCALC,(SUB_BLK),VL
         LR    R6,R15
         B     AFTER_C
USE_VCON EQU   *
         DROP  R2
         USING DRVALT,R2
         MVC   SUB_TAG(4),ALT_PFX
         DROP  R2
*        2b) Call SUBCALC via explicit LA R1,PLIST + L R15,=V(SUBCALC) + BALR 14,15
         LA    R1,PLIST
         L     R15,=V(SUBCALC)
         BALR  R14,R15
         LR    R6,R15
AFTER_C  EQU   *
*        3) Rebind R2 to param slot 1 (DRVOUT)
         L     R2,4(R1)
         USING DRVOUT,R2
         ZAP   OUT_SUM,SUB_TOT
         MVC   OUT_SWP,SUB_OUT
*        Add constant weight table WEIGHTS[1] = 20 to OUT_SUM
         ZAP   W_D,OUT_SUM
         CVB   R4,W_D
         LA    R5,4
         A     R4,WEIGHTS(R5)
         CVD   R4,W_D
         ZAP   OUT_SUM,W_D
*        Bind helper DSECT HVIEW onto OUT_SWP via LA+USING+DROP
         LA    R5,OUT_SWP
         USING HVIEW,R5
         MVC   OUT_HDR,HV_FIRST
         DROP  R5
         DROP  R2
         LR    R15,R6
         L     R13,SAVE+4
         L     R14,12(,R13)
         LM    R0,R12,20(R13)
         BR    R14
SAVE     DS    18F
W_D      DS    D
WEIGHTS  DC    F'10,20,30,40'
SUB_BLK  DS    0CL26
SUB_BASE DS    PL5
SUB_TAG  DS    CL8
SUB_TOT  DS    PL5
SUB_OUT  DS    CL8
PLIST    DC    A(SUB_BLK)
         COPY  DRVREQ
         COPY  DRVOUT
DRVALT   DSECT
ALT_MODE DS    CL1
ALT_BASE DS    PL5
ALT_PFX  DS    CL4
ALT_REST DS    CL4
HVIEW    DSECT
HV_FIRST DS    CL4
HV_REST  DS    CL4
R0       EQU   0
R1       EQU   1
R2       EQU   2
R3       EQU   3
R4       EQU   4
R5       EQU   5
R6       EQU   6
R8       EQU   8
R9       EQU   9
R12      EQU   12
R13      EQU   13
R14      EQU   14
R15      EQU   15
         END
"""

SUBPARM_MAC = """\
SUBPARM  DSECT
IN_BASE  DS    PL5
IN_TAG   DS    CL8
OUT_TOT  DS    PL5
OUT_TAG  DS    CL8
"""

DRVREQ_MAC = """\
DRVREQ   DSECT
REQ_MODE DS    CL1
REQ_BASE DS    PL5
REQ_TAG  DS    CL8
"""

DRVOUT_MAC = """\
DRVOUT   DSECT
OUT_SUM  DS    PL5
OUT_SWP  DS    CL8
OUT_HDR  DS    CL4
"""


def _stage_pair(tmp_path: Path) -> tuple[Path, Path, Path]:
    mac_dir = tmp_path / "maclib"
    mac_dir.mkdir()
    (mac_dir / "SUBPARM.mac").write_text(SUBPARM_MAC, encoding="ascii")
    (mac_dir / "DRVREQ.mac").write_text(DRVREQ_MAC, encoding="ascii")
    (mac_dir / "DRVOUT.mac").write_text(DRVOUT_MAC, encoding="ascii")
    sub = tmp_path / "SUBCALC.asm"
    sub.write_text(SUBCALC_ASM, encoding="ascii")
    # Note: in MAINDRV_ASM, load slot 1 before CALL/LA R1 clobbers R1!
    main_src = MAINDRV_ASM.replace(
        "         L     R2,0(R1)\n",
        "         L     R2,0(R1)\n         L     R8,4(R1)\n",
    ).replace(
        "         L     R2,4(R1)\n",
        "         LR    R2,R8\n",
    )
    main = tmp_path / "MAINDRV.asm"
    main.write_text(main_src, encoding="ascii")
    return main, sub, mac_dir


def _cics_snippet(body: list[str], extra_ws: list[str] | None = None, extra_dsect: list[str] | None = None) -> str:
    return "\n".join(
        [
            "DFHEISTG DSECT",
            "W_B      DS    CL8",
            "W_C      DS    CL8",
            "W_F      DS    F",
            "W_FA     DS    4F",
            "W_HA     DS    4H",
            *(extra_ws or []),
            *(extra_dsect or []),
            "PROG     DFHEIENT CODEREG=(R12),DATAREG=R10,EIBREG=R11",
            *body,
            "         EXEC CICS RETURN",
            "R0       EQU   0",
            "R1       EQU   1",
            "R2       EQU   2",
            "R3       EQU   3",
            "R4       EQU   4",
            "R5       EQU   5",
            "R8       EQU   8",
            "R10      EQU   10",
            "R11      EQU   11",
            "R12      EQU   12",
            "R14      EQU   14",
            "R15      EQU   15",
            "         END   PROG",
        ]
    )


def test_subcalc_and_maindrv_lower_and_translate_with_zero_holes(tmp_path: Path):
    main, sub, mac_dir = _stage_pair(tmp_path)
    sub_cob = hlasm.lower_text(sub.read_text(encoding="ascii"), sub.name, copy_dirs=[mac_dir])
    assert "PROGRAM-ID. SUBCALC." in sub_cob
    assert "VALS OCCURS 4 TIMES" in sub_cob
    assert "REDEFINES ORG-BUF" in sub_cob
    assert all(len(ln) <= 72 for ln in sub_cob.splitlines())

    main_cob = hlasm.lower_text(main.read_text(encoding="ascii"), main.name, copy_dirs=[mac_dir])
    assert "PROGRAM-ID. MAINDRV." in main_cob
    assert "PROCEDURE DIVISION USING DRVREQ DRVOUT." in main_cob
    assert "DRVALT REDEFINES DRVREQ." in main_cob
    assert "HVIEW REDEFINES OUT-SWP." in main_cob
    assert main_cob.count("CALL 'SUBCALC'") == 2
    assert "WEIGHTS OCCURS 4 TIMES" in main_cob
    assert all(len(ln) <= 72 for ln in main_cob.splitlines())

    sub_stub = (
        "package com.example.service;\n"
        "import com.example.cobolrt.CobolRef;\n"
        "public class SubcalcService {\n"
        "    public int handleCall(CobolRef<String> subparm) { return 0; }\n"
        "}\n"
    )
    sub_res = det_program.translate(sub, [mac_dir], sub_stub, "com.example")
    assert sub_res.stats["holes"] == [], sub_res.stats["holes"]
    assert sub_res.stats["statements"] > 0 and sub_res.stats["translated"] == sub_res.stats["statements"]

    main_stub = (
        "package com.example.service;\n"
        "import com.example.cobolrt.CobolRef;\n"
        "import org.springframework.beans.factory.ObjectProvider;\n"
        "public class MaindrvService {\n"
        "    private final ObjectProvider<SubcalcService> subcalcService;\n"
        "    public MaindrvService(ObjectProvider<SubcalcService> subcalcService) {\n"
        "        this.subcalcService = subcalcService;\n"
        "    }\n"
        "    public int handleCall(CobolRef<String> drvreq, CobolRef<String> drvout) {\n"
        "        return subcalcService.getObject().handleCall(drvreq);\n"
        "    }\n"
        "}\n"
    )
    main_res = det_program.translate(main, [mac_dir], main_stub, "com.example")
    assert main_res.stats["holes"] == [], main_res.stats["holes"]
    assert main_res.stats["statements"] > 0 and main_res.stats["translated"] == main_res.stats["statements"]
    assert "subcalcService.getObject().handleCall(" in main_res.java


@pytest.mark.parametrize(
    ("body", "extra_ws", "extra_dsect", "why"),
    [
        (["         CALL  (15),(W_B)"], None, None, "only static subprogram names"),
        (["         CALL  SUB,(W_B),MF=E"], None, None, "unsupported option MF=E"),
        (["         CALL  SUB,(W_B+1(2))"], None, None, "must be a whole item"),
        (
            ["         LA    R1,W_B", "         L     R15,=V(SUB)", "         BALR  R14,R15"],
            None,
            None,
            "untracked R1 parameter list",
        ),
        (
            ["         L     R15,=V(SUB)", "         AR    R15,R2"],
            None,
            None,
            "address register",
        ),
        (
            [],
            ["         ORG   W_B", "W_OVER   DS    CL12", "         ORG"],
            None,
            "ORG overlay extends past W_B",
        ),
        (
            [],
            ["         ORG   W_F", "W_BAD    DS    CL4", "         ORG"],
            None,
            "mixes incompatible field types",
        ),
        (
            ["         L     R2,W_FA+1"],
            None,
            None,
            "misaligned offset",
        ),
        (
            ["         L     R2,W_F(R4)"],
            None,
            None,
            "requires F array",
        ),
        (
            [
                "         LA    R5,W_B",
                "         USING SUBD,R5",
                "         DROP  R5",
                "         MVC   SUB_A,=C'ABCD'",
            ],
            None,
            ["SUBD     DSECT", "SUB_A    DS    CL4"],
            "DSECT SUBD not addressed",
        ),
        (
            [
                "         LA    R5,W_B",
                "         USING SUBD,R5",
                "         DROP  R5",
                "         LA    R5,1",
                "         USING SUBD,R5",
            ],
            None,
            ["SUBD     DSECT", "SUB_A    DS    CL4"],
            "USING SUBD,R5",
        ),
        (
            [
                "         LA    R5,W_B",
                "         USING BIGD,R5",
            ],
            None,
            ["BIGD     DSECT", "BIG_A    DS    CL12"],
            "does not fit in W_B",
        ),
        (
            [
                "         LA    R5,W_F",
                "         USING SUBD,R5",
            ],
            None,
            ["SUBD     DSECT", "SUB_A    DS    CL4"],
            "mixes incompatible field types",
        ),
    ],
)
def test_slice7_soundness_refusals(body, extra_ws, extra_dsect, why):
    src = _cics_snippet(body, extra_ws=extra_ws, extra_dsect=extra_dsect)
    with pytest.raises(hlasm.Refused, match=why):
        hlasm.lower_text(src, "refuse.asm")


def test_cics_commarea_multi_dsect_rebind():
    src = _cics_snippet(
        [
            "         L     R8,DFHEICAP",
            "         USING CA_A,R8",
            "         CLI   CA_TYPE,C'2'",
            "         BE    USE_B",
            "         MVC   CA_A1,=C'AAAA'",
            "         B     DONE",
            "USE_B    EQU   *",
            "         DROP  R8",
            "         USING CA_B,R8",
            "         MVC   CA_B1,=C'BB'",
            "         DROP  R8",
            "DONE     EQU   *",
        ],
        extra_dsect=[
            "CA_A     DSECT",
            "CA_TYPE  DS    CL1",
            "CA_A1    DS    CL4",
            "CA_B     DSECT",
            "CA_BTYPE DS    CL1",
            "CA_B1    DS    CL2",
        ],
    )
    out = hlasm.lower_text(src, "cics_rebind.asm")
    assert "01  DFHCOMMAREA." in out
    assert "01  CA-B REDEFINES DFHCOMMAREA." in out
    assert all(len(ln) <= 72 for ln in out.splitlines())


def test_pops_interp_call_macro_and_vcon_balr():
    src = "\n".join(
        [
            "DFHEISTG DSECT",
            "W_IN     DS    CL4",
            "W_OUT    DS    CL4",
            "PROG     DFHEIENT CODEREG=(R12),DATAREG=R10,EIBREG=R11",
            "         MVC   W_IN,=C'ABCD'",
            "         CALL  SUB1,(W_IN,W_OUT),VL",
            "         LR    R4,R15",
            "         LA    R1,PLIST",
            "         L     R15,=V(SUB2)",
            "         BALR  R14,R15",
            "         LR    R5,R15",
            "         EXEC CICS RETURN",
            "         LTORG",
            "PLIST    DC    A(W_IN,W_OUT)",
            "R1       EQU   1",
            "R4       EQU   4",
            "R5       EQU   5",
            "R10      EQU   10",
            "R11      EQU   11",
            "R12      EQU   12",
            "R14      EQU   14",
            "R15      EQU   15",
            "         END   PROG",
        ]
    )

    def sub1(mem: bytearray, args: list[int]) -> int:
        mem[args[1] : args[1] + 4] = bytes(reversed(mem[args[0] : args[0] + 4]))
        return 2

    def sub2(mem: bytearray, args: list[int]) -> int:
        return len(args) * 10

    res = H.Machine(src).run(b"", facts={"calls": {"SUB1": sub1, "SUB2": sub2}})
    assert res.regs[4] == 2
    assert res.regs[5] == 20
    assert [e[1] for e in res.events if e[0] == "CALL"] == ["SUB1", "SUB2"]
    assert bytes(res.mem[H.WS + 4 : H.WS + 8]).decode(H.EBCDIC) == "DCBA"


@pytest.mark.skipif(hlasm_diff.available() is not None, reason="pinned GnuCOBOL oracle image not available")
def test_maindrv_calls_subcalc_end_to_end_in_equivalence_call_harness(tmp_path: Path):
    """Lowered MAINDRV.asm + SUBCALC.asm compile, link, and run together under GnuCOBOL via equivalence_call."""
    _stage_pair(tmp_path)
    case = {
        "name": "maindrv-subcalc-call",
        "kind": "call",
        "program": "MAINDRV",
        "program_source": "MAINDRV.asm",
        "subprograms": ["SUBCALC.asm"],
        "copy_dirs": ["maclib"],
        "using": [
            {"name": "DRVREQ", "size": 14, "record": {"copybook": "maclib/DRVREQ.mac", "name": "DRVREQ"}},
            {"name": "DRVOUT", "size": 17, "record": {"copybook": "maclib/DRVOUT.mac", "name": "DRVOUT"}},
        ],
        "calls": [
            {
                "name": "call-macro-pos",
                "args": [
                    {"REQ_MODE": "C", "REQ_BASE": "10", "REQ_TAG": "ABCD1234"},
                    {"OUT_SUM": "0", "OUT_SWP": "........", "OUT_HDR": "...."},
                ],
            },
            {
                "name": "vcon-balr-neg",
                "args": [
                    {"REQ_MODE": "V", "REQ_BASE": "-5", "REQ_TAG": "WXYZ9876"},
                    {"OUT_SUM": "0", "OUT_SWP": "........", "OUT_HDR": "...."},
                ],
            },
        ],
    }
    raw = ecall.run_cobol(case, tmp_path, tmp_path / "work")
    reclen = ecall.reclen(case)
    assert len(raw) == 2 * reclen
    out_fields = common.layout_fields(tmp_path, "maclib/DRVOUT.mac", "DRVOUT")

    def decode_call(i: int) -> tuple[dict[str, object], int]:
        rec = raw[i * reclen : (i + 1) * reclen]
        vals = {
            f["name"]: common.decode_field(rec[14 + f["offset"] : 14 + f["offset"] + f["bytes"]], f["pic"], f["usage"])
            for f in out_fields
        }
        rc = int(rec[31:36].decode("ascii"))
        return vals, rc

    # Call 0: CALL macro, base=10 -> VALS=[10,20,30,40] sum=100 + WEIGHTS[1](20) = 120; tag swapped -> '1234ABCD'
    v0, rc0 = decode_call(0)
    assert rc0 == 0
    assert v0["OUT_SUM"] == 120
    assert v0["OUT_SWP"] == "1234ABCD"
    assert v0["OUT_HDR"] == "1234"

    # Call 1: =V(SUBCALC) + BALR 14,15, base=-5 -> VALS=[-5,-10,-15,-20] sum=-50 + 20 = -30; rc=4; tag='9876WXYZ'
    v1, rc1 = decode_call(1)
    assert rc1 == 4
    assert v1["OUT_SUM"] == -30
    assert v1["OUT_SWP"] == "9876WXYZ"
    assert v1["OUT_HDR"] == "9876"
