# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#11938 Slice 5: variable-length moves, scans, and byte-mask instructions (`EX`, `TRT`, `MVCL`, `CLCL`, `ICM`,
`CLM`) — lowering, zero-hole `det` Java translation, soundness refusals, and live Docker `equivalence_call` test."""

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

# Batch S/370 string/buffer utility using ICM, CLM, TRT, MVCL, CLCL, and EX (MVC + PACK):
# Separate parameter DSECTs so binary fields live in PARMNUM and byte buffers live in PARMBUF (address model).
VARUTIL_SPLIT_ASM = """\
VARUTIL  CSECT
         USING VARUTIL,R15
         STM   R14,R12,12(R13)
         LA    R12,SAVE
         ST    R13,SAVE+4
         ST    R12,8(,R13)
         DROP  R15
         LR    R13,R12
         LR    R12,R15
         USING VARUTIL,R12
         L     R8,0(R1)
         USING PARMBUF,R8
         L     R9,4(R1)
         USING PARMNUM,R9
         LA    R4,OUT_BUF
         LA    R5,16
         LA    R6,IN_BUF
         ZAP   W_D,IN_LEN
         CVB   R7,W_D
         MVCL  R4,R6
         ZAP   W_D,IN_LEN
         CVB   R3,W_D
         S     R3,ONE_F
         EX    R3,EXMVC
         ZAP   W_D,IN_NLEN
         CVB   R3,W_D
         S     R3,ONE_F
         EX    R3,EXPACK
         ZAP   OUT_VAL,W_D
         ICM   R4,3,IN_TAG
         CLM   R4,3,EXP_TAG
         BE    TAGOK
         LA    R15,12
         B     EXITL
TAGOK    EQU   *
         TRT   IN_BUF,SCANTBL
         BZ    NOTFND
         BM    MIDFND
         LA    R15,4
         B     EXITL
MIDFND   EQU   *
         SR    R15,R15
         B     EXITL
NOTFND   EQU   *
         LA    R15,8
EXITL    EQU   *
         L     R13,SAVE+4
         L     R14,12(,R13)
         LM    R0,R12,20(R13)
         BR    R14
EXMVC    MVC   OUT_EX(0),IN_BUF
EXPACK   PACK  W_D,IN_NUM(0)
SAVE     DS    18F
ONE_F    DC    F'1'
EXP_TAG  DC    XL2'1234'
W_D      DS    D
SCANTBL  DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000010000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         DC    XL16'00000000000000000000000000000000'
         COPY  PARMBUF
         COPY  PARMNUM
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

PARMBUF_MAC = """\
PARMBUF  DSECT
IN_BUF   DS    CL16
OUT_BUF  DS    CL16
OUT_EX   DS    CL16
IN_NUM   DS    CL8
IN_TAG   DS    XL2
"""

PARMNUM_MAC = """\
PARMNUM  DSECT
IN_LEN   DS    PL2
IN_NLEN  DS    PL2
OUT_VAL  DS    PL5
"""


def _stage_varutil(tmp_path: Path) -> tuple[Path, Path]:
    asm = tmp_path / "VARUTIL.asm"
    mac_dir = tmp_path / "maclib"
    mac_dir.mkdir()
    asm.write_text(VARUTIL_SPLIT_ASM, encoding="ascii")
    (mac_dir / "PARMBUF.mac").write_text(PARMBUF_MAC, encoding="ascii")
    (mac_dir / "PARMNUM.mac").write_text(PARMNUM_MAC, encoding="ascii")
    return asm, mac_dir


def _cics_snippet(body: list[str], extra_data: list[str] | None = None) -> str:
    return "\n".join(
        [
            "DFHEISTG DSECT",
            "W_B      DS    CL8",
            "W_C      DS    CL8",
            "W_X      DS    XL4",
            "W_F      DS    F",
            "W_D      DS    D",
            "PROG     DFHEIENT CODEREG=(R12),DATAREG=R10,EIBREG=R11",
            *body,
            "         EXEC CICS RETURN",
            *(extra_data or []),
            "R0       EQU   0",
            "R1       EQU   1",
            "R2       EQU   2",
            "R3       EQU   3",
            "R4       EQU   4",
            "R5       EQU   5",
            "R10      EQU   10",
            "R11      EQU   11",
            "R12      EQU   12",
            "         END   PROG",
        ]
    )


def test_varutil_lowers_and_translates_with_zero_holes(tmp_path: Path):
    asm, mac_dir = _stage_varutil(tmp_path)
    lowered = hlasm.lower_text(asm.read_text(encoding="ascii"), asm.name, copy_dirs=[mac_dir])
    assert "PROGRAM-ID. VARUTIL." in lowered
    assert "PROCEDURE DIVISION USING PARMBUF PARMNUM." in lowered
    assert "HL-Z16" in lowered
    assert "HL-CC" in lowered
    assert all(len(ln) <= 72 for ln in lowered.splitlines())

    stub = (
        "package com.example.service;\n"
        "import com.example.cobolrt.CobolRef;\n"
        "public class VarutilService {\n"
        "    public int handleCall(CobolRef<String> parmbuf, CobolRef<String> parmnum) { return 0; }\n"
        "}\n"
    )
    res = det_program.translate(asm, [mac_dir], stub, "com.example")
    assert res.stats["holes"] == [], res.stats["holes"]
    assert res.stats["statements"] > 0 and res.stats["translated"] == res.stats["statements"]


@pytest.mark.parametrize(
    ("body", "why"),
    [
        (["         ICM   R2,15,W_F"], "byte of W_F"),
        (["         CLM   R2,15,W_F"], "byte of W_F"),
        (["         CLM   R2,1,W_B", "         BL    DONE", "DONE     EQU   *"], "EBCDIC collating"),
        (["         MVCL  R3,R4"], "requires even registers"),
        (["         CLCL  R2,R5"], "requires even registers"),
        (["         EX    R3,NOPE"], "EX target NOPE"),
        (
            ["         EX    R3,EXSELF", "         B     DONE", "EXSELF   EX    R3,EXSELF", "DONE     EQU   *"],
            "EX target EXSELF",
        ),
        (["         EX    R3,EXFALL", "EXFALL   MVC   W_C(0),W_B"], "reachable by fall-through"),
        (["         B     EXLBL", "EXLBL    MVC   W_C(0),W_B", "         EX    R3,EXLBL"], "branch target EXLBL"),
        (
            ["         EX    R3,EXLEN", "         B     DONE", "EXLEN    MVC   W_C(4),W_B", "DONE     EQU   *"],
            "must be 0 or 1",
        ),
        (
            ["         EX    R3,EXBAD", "         B     DONE", "EXBAD    LA    R2,1", "DONE     EQU   *"],
            "EX target instruction LA",
        ),
        (
            [
                "         EX    R3,EXMVC",
                "         BE    DONE",
                "         B     DONE",
                "EXMVC    MVC   W_C(0),W_B",
                "DONE     EQU   *",
            ],
            "does not set CC",
        ),
        (
            [
                "         EX    R3,EXCLC",
                "         BL    DONE",
                "         B     DONE",
                "EXCLC    CLC   W_B(0),W_C",
                "DONE     EQU   *",
            ],
            "EBCDIC collating",
        ),
        (
            ["         EX    R3,EXOVL", "         B     DONE", "EXOVL    MVC   W_B+1(0),W_B", "DONE     EQU   *"],
            "overlapping EX MVC",
        ),
        (["         TRT   W_B,W_X"], "shorter than 256 bytes"),
    ],
)
def test_varlen_soundness_refusals(body, why):
    src = _cics_snippet(body)
    with pytest.raises(hlasm.Refused, match=why):
        hlasm.lower_text(src, "refuse.asm")


def test_pops_interp_ex_of_ex_and_odd_mvcl_refusals():
    odd_mvcl = _cics_snippet(["         MVCL  R3,R4"])
    with pytest.raises(H.Unsupported, match="S0C6 MVCL odd register"):
        H.run(odd_mvcl, b"")

    ex_ex = _cics_snippet(
        ["         EX    R3,EXSELF", "         B     DONE", "EXSELF   EX    R3,EXSELF", "DONE     EQU   *"]
    )
    with pytest.raises(H.Unsupported, match="S0C3 EX of EX"):
        H.run(ex_ex, b"")


@pytest.mark.skipif(hlasm_diff.available() is not None, reason="pinned GnuCOBOL oracle image not available")
def test_varutil_runs_end_to_end_in_equivalence_call_harness(tmp_path: Path):
    """Lowered VARUTIL.asm compiles and runs under GnuCOBOL via equivalence_call.run_cobol with two DSECT params."""
    _stage_varutil(tmp_path)
    case = {
        "name": "varutil-call",
        "kind": "call",
        "program": "VARUTIL",
        "program_source": "VARUTIL.asm",
        "copy_dirs": ["maclib"],
        "using": [
            {"name": "PARMBUF", "size": 58, "record": {"copybook": "maclib/PARMBUF.mac", "name": "PARMBUF"}},
            {"name": "PARMNUM", "size": 9, "record": {"copybook": "maclib/PARMNUM.mac", "name": "PARMNUM"}},
        ],
        "calls": [
            {
                "name": "mid-delim-hit",
                "args": [
                    {
                        "IN_BUF": "ABCD*FGHIJKLMNOP",
                        "OUT_BUF": "ZZZZZZZZZZZZZZZZ",
                        "OUT_EX": "................",
                        "IN_NUM": "00789XXX",
                        "IN_TAG": b"\x12\x34",
                    },
                    {"IN_LEN": "5", "IN_NLEN": "5", "OUT_VAL": "0"},
                ],
            },
            {
                "name": "last-delim-hit",
                "args": [
                    {
                        "IN_BUF": "ABCDEFGHIJKLMNO*",
                        "OUT_BUF": "ZZZZZZZZZZZZZZZZ",
                        "OUT_EX": "................",
                        "IN_NUM": "42XXXXXX",
                        "IN_TAG": b"\x12\x34",
                    },
                    {"IN_LEN": "3", "IN_NLEN": "2", "OUT_VAL": "0"},
                ],
            },
            {
                "name": "bad-tag",
                "args": [
                    {
                        "IN_BUF": "ABCDEFGHIJKLMNOP",
                        "OUT_BUF": "ZZZZZZZZZZZZZZZZ",
                        "OUT_EX": "................",
                        "IN_NUM": "9XXXXXXX",
                        "IN_TAG": b"\x99\x99",
                    },
                    {"IN_LEN": "4", "IN_NLEN": "1", "OUT_VAL": "0"},
                ],
            },
        ],
    }
    raw = ecall.run_cobol(case, tmp_path, tmp_path / "work")
    reclen = ecall.reclen(case)
    assert len(raw) == 3 * reclen
    buf_fields = common.layout_fields(tmp_path, "maclib/PARMBUF.mac", "PARMBUF")
    num_fields = common.layout_fields(tmp_path, "maclib/PARMNUM.mac", "PARMNUM")

    def decode_call(i: int) -> tuple[dict[str, object], dict[str, object], int]:
        rec = raw[i * reclen : (i + 1) * reclen]
        b = {
            f["name"]: common.decode_field(rec[f["offset"] : f["offset"] + f["bytes"]], f["pic"], f["usage"])
            for f in buf_fields
        }
        n = {
            f["name"]: common.decode_field(rec[58 + f["offset"] : 58 + f["offset"] + f["bytes"]], f["pic"], f["usage"])
            for f in num_fields
        }
        rc = int(rec[67:72].decode("ascii"))
        return b, n, rc

    b0, n0, rc0 = decode_call(0)
    assert rc0 == 0
    assert b0["OUT_BUF"][:5] == "ABCD*" and b0["OUT_BUF"][5:] == "\x00" * 11
    assert b0["OUT_EX"] == "ABCD*..........."
    assert n0["OUT_VAL"] == 789

    b1, n1, rc1 = decode_call(1)
    assert rc1 == 4
    assert b1["OUT_BUF"][:3] == "ABC" and b1["OUT_BUF"][3:] == "\x00" * 13
    assert b1["OUT_EX"] == "ABC............."
    assert n1["OUT_VAL"] == 42

    _, n2, rc2 = decode_call(2)
    assert rc2 == 12
    assert n2["OUT_VAL"] == 9
