# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/
# ==============================================================================
"""#11938 Slice 4: packed/zoned decimal (`P`/`Z` storage, `PACK`, `UNPK`, `ZAP`, `AP`, `SP`, `CP`, `MP`, `DP`,
`CVB`, `CVD`) lowering, `det` Java translation, POPS soundness refusals, runtime abend guards, and live
`equivalence_call` execution."""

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

# Batch S/370 decimal utility: packs a 6-digit character amount, multiplies by a PL3 rate, divides by 100
# via a 0PL8 DP work area, converts quotient through CVB/CVD + binary adjustment, unpacks to both signed ZL7
# and unsigned CL7 (UNPK + OI X'F0'), and tests packed overflow with BO.
DECUTIL_ASM = """\
DECUTIL  CSECT
         USING DECUTIL,R15
         STM   R14,R12,12(R13)
         LA    R12,SAVE
         ST    R13,SAVE+4
         ST    R12,8(,R13)
         DROP  R15
         LR    R13,R12
         LR    R12,R15
         USING DECUTIL,R12
         L     R2,0(R1)
         USING DECREC,R2
         PACK  W_AMT,IN_AMT
         ZAP   W_PROD,W_AMT
         MP    W_PROD,IN_RATE
         ZAP   W_DIVW,W_PROD
         DP    W_DIVW,=P'100'
         ZAP   OUT_Q,W_QUOT
         ZAP   OUT_R,W_REM
         ZAP   W_DBL,W_QUOT
         CVB   R3,W_DBL
         A     R3,ONE_F
         CVD   R3,W_DBL
         UNPK  OUT_Z,W_DBL
         UNPK  OUT_TXT,W_DBL
         OI    OUT_TXT+6,X'F0'
         ZAP   W_CHK,OUT_Q
         AP    W_CHK,=P'1'
         BO    OVF_RC
         CP    OUT_Q,=P'0'
         BL    NEG_RC
         SR    R15,R15
         B     EXITL
NEG_RC   EQU   *
         LA    R15,4
         B     EXITL
OVF_RC   EQU   *
         LA    R15,8
EXITL    EQU   *
         L     R13,SAVE+4
         L     R14,12(,R13)
         LM    R0,R12,20(R13)
         BR    R14
SAVE     DS    18F
ONE_F    DC    F'1'
W_AMT    DS    PL5
W_PROD   DS    PL8
W_DIVW   DS    0PL8
W_QUOT   DS    PL6
W_REM    DS    PL2
W_DBL    DS    D
W_CHK    DS    PL2
         COPY  DECREC
R0       EQU   0
R1       EQU   1
R2       EQU   2
R3       EQU   3
R12      EQU   12
R13      EQU   13
R14      EQU   14
R15      EQU   15
         END
"""

DECREC_MAC = """\
DECREC   DSECT
IN_AMT   DS    CL6
IN_RATE  DS    PL3
OUT_Q    DS    PL6
OUT_R    DS    PL2
OUT_Z    DS    ZL7
OUT_TXT  DS    CL7
"""


def _stage_decutil(tmp_path: Path) -> tuple[Path, Path]:
    asm = tmp_path / "DECUTIL.asm"
    mac_dir = tmp_path / "maclib"
    mac_dir.mkdir()
    asm.write_text(DECUTIL_ASM, encoding="ascii")
    (mac_dir / "DECREC.mac").write_text(DECREC_MAC, encoding="ascii")
    return asm, mac_dir


def _cics_snippet(body: list[str], extra_ds: list[str] | None = None) -> str:
    return "\n".join(
        [
            "DFHEISTG DSECT",
            "W_C      DS    CL6",
            "W_X      DS    XL4",
            "W_F      DS    F",
            "W_D      DS    D",
            "W_P1     DS    PL5",
            "W_P2     DS    PL2",
            "W_P3     DS    PL3",
            "W_Z      DS    ZL5",
            *(extra_ds or []),
            "PROG     DFHEIENT CODEREG=(R12),DATAREG=R10,EIBREG=R11",
            *body,
            "         EXEC CICS RETURN",
            "R2       EQU   2",
            "R3       EQU   3",
            "R10      EQU   10",
            "R11      EQU   11",
            "R12      EQU   12",
            "         END   PROG",
        ]
    )


def test_decutil_lowers_and_translates_with_zero_holes(tmp_path: Path):
    asm, mac_dir = _stage_decutil(tmp_path)
    lowered = hlasm.lower_text(asm.read_text(encoding="ascii"), asm.name, copy_dirs=[mac_dir])
    assert "PROGRAM-ID. DECUTIL." in lowered
    assert "05  IN-RATE PIC S9(5) COMP-3." in lowered
    assert "05  OUT-Z PIC S9(7)." in lowered
    assert "HL-P1 REDEFINES W-DIVW" in lowered
    assert "HL-DP1 REDEFINES W-DIVW." in lowered
    assert "HL-OV" in lowered
    assert all(len(ln) <= 72 for ln in lowered.splitlines())

    stub = (
        "package com.example.service;\n"
        "import com.example.cobolrt.CobolRef;\n"
        "public class DecutilService {\n"
        "    public int handleCall(CobolRef<String> decrec) { return 0; }\n"
        "}\n"
    )
    res = det_program.translate(asm, [mac_dir], stub, "com.example")
    assert res.stats["holes"] == [], res.stats["holes"]
    assert res.stats["statements"] > 0 and res.stats["translated"] == res.stats["statements"]


def test_decimal_dsect_layout_matches_cobol_widths(tmp_path: Path):
    _, mac_dir = _stage_decutil(tmp_path)
    fields = common.layout_fields(tmp_path, "maclib/DECREC.mac", "DECREC")
    by_name = {f["name"]: f for f in fields}
    assert by_name["IN_RATE"]["bytes"] == 3 and by_name["IN_RATE"]["usage"] == "COMP-3"
    assert by_name["IN_RATE"]["pic"] == "S9(5)"
    assert by_name["OUT_Q"]["bytes"] == 6 and by_name["OUT_Q"]["pic"] == "S9(11)"
    assert by_name["OUT_Z"]["bytes"] == 7 and by_name["OUT_Z"]["usage"] == "DISPLAY"
    assert sum(f["bytes"] for f in fields) == 6 + 3 + 6 + 2 + 7 + 7


@pytest.mark.parametrize(
    ("body", "extra_ds", "why"),
    [
        (["         UNPK  W_C,W_P1"], None, "without sign-normalizing OI X'F0'"),
        (["         UNPK  W_C,W_P1", "         OI    W_C+4,X'F0'"], None, "without sign-normalizing OI X'F0'"),
        (["         UNPK  W_C,W_P1", "         OI    W_C+5,X'0F'"], None, "without sign-normalizing OI X'F0'"),
        (["         UNPK  W_C,W_P1", "L1       OI    W_C+5,X'F0'"], None, "without sign-normalizing OI X'F0'"),
        (["         MP    W_P2,W_P3"], None, "L2 < L1"),
        (["         DP    W_P2,W_P3"], None, "L2 < L1"),
        (["         MP    W_P1,W_P1"], None, "L2 < L1"),
        (["         CVB   R2,W_P1"], None, "8-byte doubleword"),
        (["         CVD   R2,W_P1"], None, "8-byte doubleword"),
        (["         LA    R2,W_C", "         CVD   R2,W_D"], None, "CVD on address register 2"),
        (["         PACK  W_P1,W_X"], None, "PACK from W_X"),
        (["         PACK  W_P1,W_F"], None, "PACK from W_F"),
        (["         UNPK  W_X,W_P1"], None, "UNPK into W_X"),
        (["         MVC   W_P1,W_P1"], None, "MVC on decimal fields"),
        (["         XC    W_P1,W_P1"], None, "XC on decimal fields"),
        (["         CLI   W_P1,X'00'", "         BE    DONE", "DONE     EQU   *"], None, "CLI"),
        (["         CLC   W_P1,W_P1", "         BE    DONE", "DONE     EQU   *"], None, "CLC"),
        (["         CP    W_P1,=P'0'", "         BO    DONE", "DONE     EQU   *"], None, "BC 1 after CP"),
        (["         ZAP   W_P1,=PL1'99'"], None, "does not fit in PL1"),
        (["         ZAP   W_P1,=P'12.34'"], None, "ZAP literal"),
        ([], ["W_BAD    DS    PL17"], "outside 1..16"),
        ([], ["W_BAD    DS    3PL4"], "DS 3PL4"),
    ],
)
def test_decimal_soundness_refusals(body, extra_ds, why):
    src = _cics_snippet(body, extra_ds)
    with pytest.raises(hlasm.Refused, match=why):
        hlasm.lower_text(src, "refuse.asm")


def test_dc_decimal_nominal_length_and_overflow_refusal():
    ok = "\n".join(
        [
            "P        CSECT",
            "         ZAP   W_D,K_P",
            "         PACK  W_D,K_Z",
            "         BR    R14",
            "W_D      DS    D",
            "K_P      DC    P'-12345'",
            "K_Z      DC    Z'-987'",
            "R14      EQU   14",
            "         END",
        ]
    )
    lowered = hlasm.lower_text(ok, "ok.asm")
    assert "01  K-P PIC S9(5) COMP-3 VALUE -12345." in lowered
    assert "01  K-Z PIC S9(3) VALUE -987." in lowered

    bad_p = "P        CSECT\n         BR    R14\nK_P      DC    PL2'12345'\nR14      EQU   14\n         END\n"
    with pytest.raises(hlasm.Refused, match="does not fit in PL2"):
        hlasm.lower_text(bad_p, "badp.asm")

    bad_z = "P        CSECT\n         BR    R14\nK_Z      DC    ZL2'123'\nR14      EQU   14\n         END\n"
    with pytest.raises(hlasm.Refused, match="does not fit in ZL2"):
        hlasm.lower_text(bad_z, "badz.asm")


def test_pops_interp_enforces_runtime_decimal_exceptions():
    # MP without required leading zero bytes -> S0C7
    mp_bad = _cics_snippet(["         ZAP   W_P1,=P'1234567'", "         MP    W_P1,=P'100'"])
    with pytest.raises(H.Unsupported, match="S0C7 MP missing leading zero bytes"):
        H.run(mp_bad, b"")

    # DP divide by zero -> S0CB
    dp_zero = _cics_snippet(["         ZAP   W_D,=P'100'", "         DP    W_D,=P'0'"])
    with pytest.raises(H.Unsupported, match="S0CB DP divide by zero"):
        H.run(dp_zero, b"")

    # DP quotient overflow -> S0CB (PL3 / PL2 -> 1-byte quotient max 9)
    dp_ovf = _cics_snippet(["         ZAP   W_P3,=P'1000'", "         DP    W_P3,=P'10'"])
    with pytest.raises(H.Unsupported, match="S0CB DP quotient overflow"):
        H.run(dp_ovf, b"")

    # CVB 32-bit overflow -> S0C9
    cvb_ovf = _cics_snippet(["         ZAP   W_D,=P'2147483648'", "         CVB   R2,W_D"])
    with pytest.raises(H.Unsupported, match="S0C9 CVB overflow"):
        H.run(cvb_ovf, b"")


@pytest.mark.skipif(hlasm_diff.available() is not None, reason="pinned GnuCOBOL oracle image not available")
def test_decutil_runs_end_to_end_in_equivalence_call_harness(tmp_path: Path):
    """Lowered DECUTIL.asm compiles and runs under GnuCOBOL via equivalence_call.run_cobol with P/Z/C DSECT fields."""
    _stage_decutil(tmp_path)
    case = {
        "name": "decutil-call",
        "kind": "call",
        "program": "DECUTIL",
        "program_source": "DECUTIL.asm",
        "copy_dirs": ["maclib"],
        "using": [
            {
                "name": "DECREC",
                "size": 31,
                "record": {"copybook": "maclib/DECREC.mac", "name": "DECREC"},
            }
        ],
        "calls": [
            {
                "name": "normal-pos",
                "args": [{"IN_AMT": "001234", "IN_RATE": "15"}],  # 1234 * 15 = 18510 -> Q=185, R=10, +1=186
            },
            {
                "name": "negative-rate",
                "args": [{"IN_AMT": "000500", "IN_RATE": "-25"}],  # 500 * -25 = -12500 -> Q=-125, R=0, +1=-124, RC=4
            },
            {
                "name": "overflow-check",
                "args": [{"IN_AMT": "099900", "IN_RATE": "1"}],  # 99900 * 1 / 100 -> Q=999, +1 overflows PL2 -> RC=8
            },
        ],
    }
    raw = ecall.run_cobol(case, tmp_path, tmp_path / "work")
    reclen = ecall.reclen(case)
    assert len(raw) == 3 * reclen
    fields = common.layout_fields(tmp_path, "maclib/DECREC.mac", "DECREC")

    def decode_call(i: int) -> tuple[dict[str, object], int]:
        rec = raw[i * reclen : (i + 1) * reclen]
        vals = {
            f["name"]: common.decode_field(rec[f["offset"] : f["offset"] + f["bytes"]], f["pic"], f["usage"])
            for f in fields
        }
        rc = int(rec[31:36].decode("ascii"))
        return vals, rc

    v0, rc0 = decode_call(0)
    assert rc0 == 0
    assert v0["OUT_Q"] == 185 and v0["OUT_R"] == 10
    assert v0["OUT_Z"] == 186 and v0["OUT_TXT"] == "0000186"

    v1, rc1 = decode_call(1)
    assert rc1 == 4
    assert v1["OUT_Q"] == -125 and v1["OUT_R"] == 0
    assert v1["OUT_Z"] == -124 and v1["OUT_TXT"] == "0000124"

    v2, rc2 = decode_call(2)
    assert rc2 == 8
    assert v2["OUT_Q"] == 999 and v2["OUT_R"] == 0
    assert v2["OUT_Z"] == 1000 and v2["OUT_TXT"] == "0001000"
