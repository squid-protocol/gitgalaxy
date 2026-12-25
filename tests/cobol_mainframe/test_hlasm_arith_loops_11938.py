# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#11938 Slice 6: fullword multiply/divide (`M`, `MR`, `MH`, `D`, `DR`), register bitwise (`N`/`NR`, `O`/`OR`,
`X`/`XR`), remaining shifts (`SLA`, `SRA`, `SRL`, `SLDA`, `SRDA`, `SRDL`), and loops/register calls (`BCTR`,
`BXH`, `BXLE`, `BALR`, `BASR`) — lowering, zero-hole `det` Java translation, soundness refusals, independent POPS
S0C6/S0C9 checks, and live Docker `equivalence_call` test."""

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

# Batch S/370 arithmetic, bitwise, shift, and loop utility using `BALR R12,0` + `USING *,R12` prologue,
# M/MR/MH, SRDA+D/DR, N/NR/O/OR/X/XR, SRL/SRA/SLA/SRDL/SLDA, BCTR Rn,0 & BCTR Rn,Rm, BXH, BXLE, BALR/BASR.
ARITHUTL_ASM = """\
ARITHUTL CSECT
         STM   R14,R12,12(R13)
         BALR  R12,0
         USING *,R12
         LA    R2,SAVE
         ST    R13,SAVE+4
         ST    R2,8(,R13)
         LR    R13,R2
         L     R8,0(R1)
         USING ARPARM,R8
*        1) Load A, B from packed DSECT fields
         ZAP   W_D,IN_A
         CVB   R4,W_D
         ZAP   W_D,IN_B
         CVB   R5,W_D
*        2) Product: (A * B) via MR (R2,R3), plus MH by 3 -> OUT_PROD
         LR    R3,R4
         MR    R2,R5
         MH    R3,=H'3'
         CVD   R3,W_D
         ZAP   OUT_PROD,W_D
*        3) Quotient & Remainder: A / B via SRDA + DR -> OUT_QUOT, OUT_REM
         LR    R2,R4
         SRDA  R2,32
         DR    R2,R5
         CVD   R3,W_D
         ZAP   OUT_QUOT,W_D
         CVD   R2,W_D
         ZAP   OUT_REM,W_D
*        4) Bitwise mask: ((A & 0xFF) | (B & 0x0F)) ^ 0x55 -> OUT_BITS
         LR    R2,R4
         N     R2,=X'000000FF'
         LR    R3,R5
         N     R3,=X'0000000F'
         OR    R2,R3
         X     R2,=X'00000055'
         CVD   R2,W_D
         ZAP   OUT_BITS,W_D
*        5) Arithmetic/logical shifts: ((A << 2) >> 1) via SLA/SRA + SRDL
         LR    R2,R4
         SLA   R2,2
         BO    OVFSET
         SRA   R2,1
         B     SHDONE
OVFSET   EQU   *
         LA    R2,999
SHDONE   EQU   *
         LA    R6,0
         LR    R7,R2
         SLDA  R6,1
         SRDA  R6,1
         CVD   R7,W_D
         ZAP   OUT_SHFT,W_D
*        6) Loop sum via BXLE (1 + 2 + ... + N) + BCTR R2,0 + BALR/BCTR loop
         ZAP   W_D,IN_N
         CVB   R7,W_D
         XR    R2,R2
         LA    R3,1
         LA    R6,1
         CR    R3,R7
         BH    LPDONE
SUM1     EQU   *
         AR    R2,R3
         BXLE  R3,R6,SUM1
LPDONE   EQU   *
         BCTR  R2,0
         LA    R3,3
         BALR  R9,0
         LA    R2,1(,R2)
         BCTR  R3,R9
         CVD   R2,W_D
         ZAP   OUT_SUM,W_D
         SR    R15,R15
         L     R13,SAVE+4
         L     R14,12(,R13)
         LM    R0,R12,20(R13)
         BR    R14
SAVE     DS    18F
W_D      DS    D
         COPY  ARPARM
R0       EQU   0
R1       EQU   1
R2       EQU   2
R3       EQU   3
R4       EQU   4
R5       EQU   5
R6       EQU   6
R7       EQU   7
R8       EQU   8
R9       EQU   9
R12      EQU   12
R13      EQU   13
R14      EQU   14
R15      EQU   15
         END
"""

ARPARM_MAC = """\
ARPARM   DSECT
IN_A     DS    PL5
IN_B     DS    PL5
IN_N     DS    PL3
OUT_PROD DS    PL6
OUT_QUOT DS    PL5
OUT_REM  DS    PL5
OUT_BITS DS    PL5
OUT_SHFT DS    PL5
OUT_SUM  DS    PL5
"""


def _stage_arithutl(tmp_path: Path) -> tuple[Path, Path]:
    asm = tmp_path / "ARITHUTL.asm"
    mac_dir = tmp_path / "maclib"
    mac_dir.mkdir()
    asm.write_text(ARITHUTL_ASM, encoding="ascii")
    (mac_dir / "ARPARM.mac").write_text(ARPARM_MAC, encoding="ascii")
    return asm, mac_dir


def _cics_snippet(body: list[str]) -> str:
    return "\n".join(
        [
            "DFHEISTG DSECT",
            "W_B      DS    CL8",
            "W_X      DS    XL4",
            "W_H      DS    H",
            "W_F      DS    F",
            "W_D      DS    D",
            "PROG     DFHEIENT CODEREG=(R12),DATAREG=R10,EIBREG=R11",
            *body,
            "         EXEC CICS RETURN",
            "R0       EQU   0",
            "R1       EQU   1",
            "R2       EQU   2",
            "R3       EQU   3",
            "R4       EQU   4",
            "R5       EQU   5",
            "R6       EQU   6",
            "R7       EQU   7",
            "R10      EQU   10",
            "R11      EQU   11",
            "R12      EQU   12",
            "R14      EQU   14",
            "         END   PROG",
        ]
    )


def test_arithutl_lowers_and_translates_with_zero_holes(tmp_path: Path):
    asm, mac_dir = _stage_arithutl(tmp_path)
    lowered = hlasm.lower_text(asm.read_text(encoding="ascii"), asm.name, copy_dirs=[mac_dir])
    assert "PROGRAM-ID. ARITHUTL." in lowered
    assert "PROCEDURE DIVISION USING ARPARM." in lowered
    assert "HL-PT" in lowered
    assert "HL-CC" in lowered
    assert all(len(ln) <= 72 for ln in lowered.splitlines())

    stub = (
        "package com.example.service;\n"
        "import com.example.cobolrt.CobolRef;\n"
        "public class ArithutlService {\n"
        "    public int handleCall(CobolRef<String> arparm) { return 0; }\n"
        "}\n"
    )
    res = det_program.translate(asm, [mac_dir], stub, "com.example")
    assert res.stats["holes"] == [], res.stats["holes"]
    assert res.stats["statements"] > 0 and res.stats["translated"] == res.stats["statements"]


@pytest.mark.parametrize(
    ("body", "why"),
    [
        (["         M     R3,W_F"], "not an even register"),
        (["         MR    R3,R4"], "not an even register"),
        (["         D     R3,W_F"], "not an even register"),
        (["         DR    R3,R4"], "not an even register"),
        (["         SRDL  R3,4"], "not an even register"),
        (["         SRDA  R3,4"], "not an even register"),
        (["         SLDA  R3,4"], "not an even register"),
        (["         MH    R2,W_F"], "MH on W_F"),
        (["         M     R2,W_H"], "M on W_H"),
        (["         D     R2,W_H"], "D on W_H"),
        (["         N     R2,W_B"], "N on W_B"),
        (["         O     R2,W_H"], "O on W_H"),
        (["         X     R2,W_D"], "X on W_D"),
        (["         LA    R3,W_B", "         MH    R3,=H'2'"], "address register"),
        (["         LA    R3,W_B", "         M     R2,=F'2'"], "address register"),
        (["         LA    R2,W_B", "         D     R2,=F'2'"], "address register"),
        (["         LA    R2,W_B", "         NR    R2,R3"], "address register"),
        (["         LA    R2,W_B", "         SRL   R2,1"], "address register"),
        (["         LA    R3,W_B", "         SRL   R2,0(R3)"], "address register"),
        (["         LA    R2,W_B", "         BCTR  R2,0"], "address register"),
        (["         LA    R2,W_B", "         BXLE  R2,R4,DONE", "DONE     EQU   *"], "address register"),
        (["         LA    R4,W_B", "         BALR  R14,R4"], "address register"),
        (["         BCTR  R2,R4"], "with no BAS return point"),
        (["         NR    R2,R3", "         BO    DONE", "DONE     EQU   *"], "BC 1 after NR"),
        (["         SRA   R2,1", "         BO    DONE", "DONE     EQU   *"], "BC 1 after SRA"),
        (["         SRDA  R2,1", "         BO    DONE", "DONE     EQU   *"], "BC 1 after SRDA"),
        (["         M     R2,=F'1'", "         BZ    DONE", "DONE     EQU   *"], "not directly after"),
        (["         D     R2,=F'1'", "         BZ    DONE", "DONE     EQU   *"], "not directly after"),
        (["         SRL   R2,1", "         BZ    DONE", "DONE     EQU   *"], "not directly after"),
        (["         SRDL  R2,1", "         BZ    DONE", "DONE     EQU   *"], "not directly after"),
    ],
)
def test_arith_loops_soundness_refusals(body, why):
    src = _cics_snippet(body)
    with pytest.raises(hlasm.Refused, match=why):
        hlasm.lower_text(src, "refuse.asm")


def test_pops_interp_s0c6_and_s0c9_exceptions():
    for insn, msg in (
        ("         M     R3,W_F", "S0C6 M odd register"),
        ("         MR    R3,R4", "S0C6 MR odd register"),
        ("         D     R3,W_F", "S0C6 D odd register"),
        ("         DR    R3,R4", "S0C6 DR odd register"),
        ("         SRDL  R3,4", "S0C6 SRDL odd register"),
        ("         SRDA  R3,4", "S0C6 SRDA odd register"),
        ("         SLDA  R3,4", "S0C6 SLDA odd register"),
    ):
        with pytest.raises(H.Unsupported, match=msg):
            H.Machine(_cics_snippet([insn])).run(b"")

    # S0C9 divide by zero
    div0 = _cics_snippet(["         LA    R2,0", "         LA    R3,10", "         LA    R4,0", "         DR    R2,R4"])
    with pytest.raises(H.Unsupported, match="S0C9 DR divide by zero"):
        H.Machine(div0).run(b"")

    # S0C9 quotient overflow: (-2^31) / (-1) = +2^31 > 2^31 - 1
    div_ovf = _cics_snippet(
        [
            "         LA    R2,1",
            "         SLL   R2,31",  # -2^31
            "         SRDA  R2,32",  # 64-bit -2^31
            "         D     R2,=F'-1'",
        ]
    )
    with pytest.raises(H.Unsupported, match="S0C9 D quotient overflow"):
        H.Machine(div_ovf).run(b"")

    # S0C9 quotient overflow: (1 << 32) / 1 = 2^32 > 2^31 - 1
    div_ovf2 = _cics_snippet(["         LA    R2,1", "         LA    R3,0", "         D     R2,=F'1'"])
    with pytest.raises(H.Unsupported, match="S0C9 D quotient overflow"):
        H.Machine(div_ovf2).run(b"")


@pytest.mark.skipif(hlasm_diff.available() is not None, reason="pinned GnuCOBOL oracle image not available")
def test_arithutl_runs_end_to_end_in_equivalence_call_harness(tmp_path: Path):
    """Lowered ARITHUTL.asm compiles and runs under GnuCOBOL via equivalence_call.run_cobol,
    including normal arithmetic/shift/loop scenarios and the S0C9 divide-by-zero runtime guard (RC=16)."""
    _stage_arithutl(tmp_path)
    case = {
        "name": "arithutl-call",
        "kind": "call",
        "program": "ARITHUTL",
        "program_source": "ARITHUTL.asm",
        "copy_dirs": ["maclib"],
        "using": [
            {"name": "ARPARM", "size": 44, "record": {"copybook": "maclib/ARPARM.mac", "name": "ARPARM"}},
        ],
        "calls": [
            {
                "name": "positive-case",
                "args": [
                    {
                        "IN_A": "100",
                        "IN_B": "7",
                        "IN_N": "5",
                        "OUT_PROD": "0",
                        "OUT_QUOT": "0",
                        "OUT_REM": "0",
                        "OUT_BITS": "0",
                        "OUT_SHFT": "0",
                        "OUT_SUM": "0",
                    }
                ],
            },
            {
                "name": "negative-case",
                "args": [
                    {
                        "IN_A": "-100",
                        "IN_B": "7",
                        "IN_N": "4",
                        "OUT_PROD": "0",
                        "OUT_QUOT": "0",
                        "OUT_REM": "0",
                        "OUT_BITS": "0",
                        "OUT_SHFT": "0",
                        "OUT_SUM": "0",
                    }
                ],
            },
            {
                "name": "divide-by-zero-s0c9",
                "args": [
                    {
                        "IN_A": "42",
                        "IN_B": "0",
                        "IN_N": "1",
                        "OUT_PROD": "0",
                        "OUT_QUOT": "0",
                        "OUT_REM": "0",
                        "OUT_BITS": "0",
                        "OUT_SHFT": "0",
                        "OUT_SUM": "0",
                    }
                ],
            },
        ],
    }
    raw = ecall.run_cobol(case, tmp_path, tmp_path / "work")
    reclen = ecall.reclen(case)
    assert len(raw) == 3 * reclen
    fields = common.layout_fields(tmp_path, "maclib/ARPARM.mac", "ARPARM")

    def decode_call(i: int) -> tuple[dict[str, object], int]:
        rec = raw[i * reclen : (i + 1) * reclen]
        vals = {
            f["name"]: common.decode_field(rec[f["offset"] : f["offset"] + f["bytes"]], f["pic"], f["usage"])
            for f in fields
        }
        rc = int(rec[44:49].decode("ascii"))
        return vals, rc

    v0, rc0 = decode_call(0)
    assert rc0 == 0
    assert v0["OUT_PROD"] == 100 * 7 * 3
    assert v0["OUT_QUOT"] == 14
    assert v0["OUT_REM"] == 2
    assert v0["OUT_BITS"] == ((100 & 0xFF) | (7 & 0x0F)) ^ 0x55
    assert v0["OUT_SHFT"] == (100 << 2) >> 1
    assert v0["OUT_SUM"] == (1 + 2 + 3 + 4 + 5) - 1 + 3

    v1, rc1 = decode_call(1)
    assert rc1 == 0
    assert v1["OUT_PROD"] == -100 * 7 * 3
    assert v1["OUT_QUOT"] == -14
    assert v1["OUT_REM"] == -2
    assert v1["OUT_BITS"] == ((-100 & 0xFF) | (7 & 0x0F)) ^ 0x55
    assert v1["OUT_SHFT"] == ((-100) * 4) >> 1
    assert v1["OUT_SUM"] == (1 + 2 + 3 + 4) - 1 + 3

    _, rc2 = decode_call(2)
    assert rc2 == 16  # S0C9 divide-by-zero runtime guard abended cleanly
