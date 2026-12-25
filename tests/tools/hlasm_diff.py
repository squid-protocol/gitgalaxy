"""#5859 slice 6: a per-instruction differential. Each snippet runs through the independent POPS interpreter
(hlasm_interp.py) and, lowered by det/hlasm.py, through GnuCOBOL in the pinned oracle image; the registers and the
storage bytes it leaves must agree. One docker run builds and runs every snippet.

Storage bytes (slice 7): a case may name DS fields in `BYTES`. The interpreter's bytes and the lowering's (shown one
`FUNCTION ORD` per byte) are compared raw for binary data (`RAW`), and as characters for text: the interpreter holds
EBCDIC, the lowering ASCII (design doc assumption 3), so a text case keeps to letters, where both encodings order alike."""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import equivalence_oracle  # noqa: E402
import hlasm_interp as H  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import hlasm  # noqa: E402

PRELUDE = [
    "DFHEISTG DSECT",
    "W_A      DS    CL4",
    "W_H      DS    H",
    "W_F      DS    F",
    "W_B      DS    CL8",
    "W_C      DS    CL8",
    "W_X      DS    XL4",
    "W_S      DS    F",
    "W_D      DS    D",
    "W_P1     DS    PL5",
    "W_P2     DS    PL2",
    "W_P3     DS    PL3",
    "W_Z1     DS    ZL5",
    "W_PW     DS    0PL8",
    "W_PQ     DS    PL5",
    "W_PR     DS    PL3",
    "W_FA     DS    4F",
    "W_HA     DS    4H",
    "W_ORG    DS    CL8",
    "         ORG   W_ORG",
    "W_OHI    DS    CL4",
    "W_OLO    DS    CL4",
    "         ORG   W_ORG+2",
    "W_OMID   DS    CL4",
    "         ORG",
    "PROG     DFHEIENT CODEREG=(R12),DATAREG=R10,EIBREG=R11",
]
ENDING = [f"R{n}       EQU   {n}" for n in (0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 14)] + ["         END   PROG"]
OBSERVED = (2, 3, 4, 5, 6, 7)
RETURN = "         EXEC CICS RETURN"
DATA = "=DATA"  # in a case: the lines after it are constants placed after the closing RETURN, as the zECS tables are
TABLE = [
    f"{'TBL' if i == 0 else '':<9}DC    XL16'"
    + "".join(f"{(j * 7 + 3 + i * 16 * 7) & 255:02X}" for j in range(16))
    + "'"
    for i in range(16)
]
BYTES: dict[str, tuple[str, ...]] = {}  # case -> the DS fields whose bytes are compared
RAW: set[str] = set()  # the cases whose bytes are binary (compared as they are, not as characters)


def big(reg: int, value: int) -> list[str]:
    """Load `value` (0..2**31-1) into `reg` with LA / SLL / LA-free arithmetic the subset owns."""
    return [
        f"         LA    R{reg},{value >> 20}",
        f"         SLL   R{reg},20",
        f"         LA    R{reg + 1},{value & 0xFFF}",
    ]


def cases() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for v in (0, 1, 4095):
        out[f"la-{v}"] = [f"         LA    R2,{v}", "         LA    R3,1(,R2)", "         LA    R4,4095(,R2)"]
    for v in (0, 1, 7, 4095):
        for k in (0, 1, 11, 20, 31):
            out[f"sll-{v}-{k}"] = [f"         LA    R2,{v}", f"         SLL   R2,{k}"]
    for v in (0, 1, 4095):
        for k in (1, 5, 31):
            out[f"sldl-{v}-{k}"] = [f"         LA    R2,{v}", "         LA    R3,4095", f"         SLDL  R2,{k}"]
    out["sr-self"] = ["         LA    R2,77", "         SR    R2,R2"]
    out["bct-loop"] = ["         LA    R3,5", "         LA    R4,0", "L1       LA    R4,3(,R4)",
                       "         BCT   R3,L1"]  # fmt: skip
    for v in (0, 1, 32767, 32768, 65535):
        out[f"sth-{v}"] = [*big(2, v << 4)[:2], f"         LA    R4,{v & 4095}", "         STH   R4,W_H", "         CH    R4,W_H",
                          "         BC    8,EQ", "         LA    R5,1", "         B     DONE", "EQ       DS    0H",
                          "         LA    R5,2", "DONE     DS    0H"]  # fmt: skip
    for a, b in ((0, 0), (1, 2), (2, 1), (4095, 4095)):
        for mask in (2, 4, 7, 8, 10, 11, 12, 13):
            out[f"ch-{a}-{b}-{mask}"] = [f"         LA    R2,{a}", f"         LA    R3,{b}", "         STH   R3,W_H",
                                         "         CH    R2,W_H", f"         BC    {mask},T", "         LA    R5,1",
                                         "         B     DONE", "T        DS    0H", "         LA    R5,2",
                                         "DONE     DS    0H"]  # fmt: skip
    out.update(byte_cases())
    out.update(link_cases())
    out.update(general_cases())
    out.update(decimal_cases())
    out.update(varlen_cases())
    out.update(arith_loops_cases())
    out.update(slice7_cases())
    return out


def slice7_cases() -> dict[str, list[str]]:
    """#11938 Slice 7: DS nF/nH aligned arrays (OCCURS), DC F/H constant tables, ORG overlays (REDEFINES),
    and multi-DSECT USING/DROP rebinding."""
    out: dict[str, list[str]] = {}

    def add_text(name: str, code: list[str], fields: tuple[str, ...]) -> None:
        k, v = _case(name, code, fields, raw=False)
        out[k] = ["         XC    W_B,W_B", "         XC    W_C,W_C", "         XC    W_ORG,W_ORG", *v]

    # DS 4F constant-offset and indexed RX access in a BXLE loop
    out["arr-4f-const-and-idx"] = [
        "         LA    R2,10",
        "         ST    R2,W_FA",
        "         LA    R2,25",
        "         ST    R2,W_FA+4",
        "         LA    R2,40",
        "         ST    R2,W_FA+8",
        "         LA    R2,55",
        "         ST    R2,W_FA+12",
        "         SR    R2,R2",
        "         SR    R4,R4",
        "         LA    R6,4",
        "         LA    R7,12",
        "LPF      EQU   *",
        "         A     R2,W_FA(R4)",
        "         BXLE  R4,R6,LPF",
        "         LA    R3,40",
        "         LA    R4,8",
        "         C     R3,W_FA(R4)",
        "         BE    HITF",
        "         LA    R5,1",
        "         B     DONEF",
        "HITF     EQU   *",
        "         LA    R5,2",
        "DONEF    EQU   *",
    ]

    # DS 4H halfword array with negative values, STH/LH/AH/CH indexed
    out["arr-4h-signed-idx"] = [
        "         ZAP   W_D,=P'-10'",
        "         CVB   R2,W_D",
        "         STH   R2,W_HA",
        "         LA    R2,30",
        "         STH   R2,W_HA+2",
        "         ZAP   W_D,=P'-5'",
        "         CVB   R2,W_D",
        "         STH   R2,W_HA+4",
        "         LA    R2,100",
        "         STH   R2,W_HA+6",
        "         SR    R2,R2",
        "         SR    R4,R4",
        "         LA    R6,2",
        "         LA    R7,6",
        "LPH      EQU   *",
        "         AH    R2,W_HA(R4)",
        "         BXLE  R4,R6,LPH",
        "         LA    R4,4",
        "         LH    R3,W_HA(R4)",
        "         CH    R3,W_HA+4",
        "         BE    HITH",
        "         LA    R5,1",
        "         B     DONEH",
        "HITH     EQU   *",
        "         LA    R5,2",
        "DONEH    EQU   *",
    ]

    # DC F'...' and DC H'...' constant arrays in *CSECT with indexed M/MH/N/O/X
    out["arr-dc-f-h-tables"] = [
        "         SR    R2,R2",
        "         LA    R4,0",
        "         LA    R6,4",
        "         LA    R7,12",
        "LPT      EQU   *",
        "         A     R2,FTBL(R4)",
        "         BXLE  R4,R6,LPT",
        "         LA    R4,4",
        "         LA    R3,10",
        "         M     R2,FTBL(R4)",  # R3 = 10 * 20 = 200 (R2 = 0)
        "         LA    R4,2",
        "         MH    R3,HTBL(R4)",  # 200 * (-3) = -600
        "         LA    R4,8",
        "         L     R5,FTBL(R4)",  # 30
        "         O     R5,FTBL+12",  # 30 | 40
        DATA,
        "FTBL     DC    F'10,20,30,40'",
        "HTBL     DC    H'2,-3,5,-7'",
    ]

    # ORG overlays (disp 0 + disp 2) on W_ORG
    add_text(
        "org-redefines-hi-lo-mid",
        [
            "         MVC   W_OHI,=C'ABCD'",
            "         MVC   W_OLO,=C'EFGH'",
            "         MVC   W_B,W_ORG",
            "         MVC   W_OMID,=C'WXYZ'",
        ],
        ("W_B", "W_ORG"),
    )

    # Multi-DSECT USING / DROP rebinding: bind SUBD to W_B, DROP, rebind SUBD to W_C, plus offset SUB4 on W_B+2
    add_text(
        "using-drop-rebind-buffers",
        [
            "         LA    R5,W_B",
            "         USING SUBD,R5",
            "         MVC   SUB_A,=C'ABCD'",
            "         MVC   SUB_B,=C'EFGH'",
            "         DROP  R5",
            "         LA    R5,W_C",
            "         USING SUBD,R5",
            "         MVC   SUB_A,=C'IJKL'",
            "         MVC   SUB_B,=C'MNOP'",
            "         DROP  R5",
            "         LA    R5,W_B+2",
            "         USING SUB4,R5",
            "         MVC   SUB4_X,=C'QRST'",
            "         DROP  R5",
            "         LA    R5,0",
            DATA,
            "SUBD     DSECT",
            "SUB_A    DS    CL4",
            "SUB_B    DS    CL4",
            "SUB4     DSECT",
            "SUB4_X   DS    CL4",
        ],
        ("W_B", "W_C"),
    )
    return out


def arith_loops_cases() -> dict[str, list[str]]:
    """#11938 Slice 6: M/MR/MH, D/DR, N/NR/O/OR/X/XR, SRL/SRA/SLA/SRDL/SRDA/SLDA, BCTR, BXH/BXLE, BALR/BASR."""
    out: dict[str, list[str]] = {}

    # MH: storage H, =H'...' literal, negative, 32-bit overflow wrap
    out["mh-pos-neg-wrap"] = [
        "         LA    R2,1000",
        "         MH    R2,=H'-7'",
        "         LA    R3,3000",
        "         MH    R3,=H'10'",  # 30,000
        "         STH   R3,W_H",
        "         LA    R4,1000",
        "         SLL   R4,10",  # 1,024,000
        "         MH    R4,W_H",  # overflows 32 bits -> wraps
    ]

    # M / MR: 32x32 -> 64-bit signed even/odd pair, including extrema and register aliasing
    out["m-pos-neg-lit"] = [
        "         LA    R2,999",  # ignored high register
        "         LA    R3,1000",
        "         M     R2,=F'5000000'",
        "         LA    R4,77",  # ignored
        "         LA    R5,3456",
        "         M     R4,=F'-1000000'",
    ]
    out["mr-extrema-neg-neg"] = [
        *word(0x8000, 0x0000),  # R2 = -2^31
        "         LR    R3,R2",  # R3 = -2^31
        "         LR    R4,R2",  # R4 = -2^31
        "         MR    R2,R4",  # (-2^31)*(-2^31) = +2^62 -> R2=0x40000000, R3=0
        *word(0x7FFF, 0xFFFF),  # R2 = +2^31-1
        "         LR    R5,R2",  # R5 = +2^31-1
        "         MR    R4,R5",  # R4,R5 = (+2^31-1)*(+2^31-1) (R2=R5 aliasing!)
    ]
    out["mr-extrema-min-max"] = [
        *word(0x8000, 0x0000),  # R2 = -2^31
        "         LR    R3,R2",  # R3 = -2^31
        *word(0x7FFF, 0xFFFF),  # R2 = +2^31-1 (also tests R2 == even reg aliasing!)
        "         MR    R2,R2",  # (-2^31)*(+2^31-1) = -2^62 + 2^31 -> R2=0xC0000000, R3=0x80000000
    ]
    out["m-storage-f"] = [
        "         LA    R4,250",
        "         ST    R4,W_F",
        "         LA    R3,100",
        "         M     R2,W_F",
    ]

    # D / DR: 64/32 -> R_even=remainder (sign of dividend), R_odd=quotient (trunc toward 0)
    for tag, num, den in (
        ("d-pos-pos", "100", "7"),
        ("d-neg-pos", "-100", "7"),
        ("d-pos-neg", "100", "-7"),
        ("d-neg-neg", "-100", "-7"),
        ("d-exact", "-84", "12"),
    ):
        out[tag] = [
            f"         ZAP   W_D,=P'{num}'",
            "         CVB   R2,W_D",
            "         SRDA  R2,32",
            f"         D     R2,=F'{den}'",
        ]
    out["dr-64bit-roundtrip"] = [
        "         LA    R3,1000",
        "         M     R2,=F'5000000'",  # 5,000,000,000 (> 2^32!)
        "         LA    R4,3",
        "         AR    R3,R4",  # 5,000,000,003
        "         LA    R5,1000",
        "         DR    R2,R5",  # rem=3 in R2, quot=5,000,000 in R3
    ]
    out["dr-min-quotient"] = [
        *word(0x8000, 0x0000),  # R2 = -2^31
        "         SRDA  R2,32",  # 64-bit -2^31
        "         LA    R4,1",
        "         DR    R2,R4",  # rem=0, quot=-2^31 (fits in signed 32-bit!)
    ]
    out["dr-alias-divisor"] = [
        "         LA    R2,0",
        "         LA    R3,17",
        "         DR    R2,R3",  # 17 / 17 -> R2=0, R3=1
    ]

    # N / NR / O / OR / X / XR + CC (BZ / BNZ)
    out["nr-or-xr-basic"] = [
        *word(0xF0F0, 0xAA55),
        "         LR    R4,R2",
        *word(0x0FF0, 0x0F0F),
        "         LR    R5,R2",
        "         LR    R2,R4",
        "         NR    R2,R5",
        "         LR    R3,R4",
        "         OR    R3,R5",
        "         LR    R6,R4",
        "         XR    R6,R5",
        "         XR    R7,R7",
    ]
    out["n-o-x-lits-and-storage"] = [
        *word(0x8000, 0x1234),
        "         N     R2,=X'7FFFFFFF'",
        "         O     R2,=X'80000001'",
        "         X     R2,=F'-1'",
        *raw_bytes("W_X", [0x0F, 0xF0, 0xAA, 0x55]),
        "         LA    R3,0",
        "         O     R3,W_X",
        "         ST    R3,W_F",
        "         LA    R4,255",
        "         N     R4,W_F",
    ]
    for tag, op_line, br in (
        ("nr-zero-bz", "         NR    R2,R3", "BZ"),
        ("nr-zero-bnz", "         NR    R2,R3", "BNZ"),
        ("or-nz-bnz", "         OR    R2,R3", "BNZ"),
        ("xr-self-bz", "         XR    R2,R2", "BZ"),
        ("n-lit-zero-bz", "         N     R2,=X'00000000'", "BZ"),
    ):
        out[tag] = [
            "         LA    R2,15",
            "         LA    R3,240",
            op_line,
            f"         {br:<5} T",
            "         LA    R5,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R5,2",
            "DONE     EQU   *",
        ]

    # SRL: immediate + dynamic
    for k in (0, 1, 15, 31, 32, 63):
        out[f"srl-neg-{k}"] = [*word(0xF0A5, 0x5A0F), f"         SRL   R2,{k}"]
    out["srl-dyn"] = [
        *word(0x8000, 0x00F0),
        "         LA    R3,4",
        "         SRL   R2,0(R3)",
        "         LA    R4,20",
        "         SRL   R2,8(R4)",  # shift by 28
    ]

    # SRA: positive, negative odd/even, min int, dynamic, and CC (BZ / BM / BP)
    for tag, hi, lo, shift, br in (
        ("sra-neg-odd-bm", 0xFFFF, 0xFFFB, "1", "BM"),  # -5 >> 1 = -3
        ("sra-neg-even-bm", 0xFFFF, 0xFFFC, "1", "BM"),  # -4 >> 1 = -2
        ("sra-min-31-bm", 0x8000, 0x0000, "31", "BM"),  # -2^31 >> 31 = -1
        ("sra-pos-zero-bz", 0x0000, 0x000F, "4", "BZ"),  # 15 >> 4 = 0
        ("sra-pos-bp", 0x0000, 0x00F0, "4", "BP"),  # 240 >> 4 = 15
        ("sra-zero-shift-bm", 0xFFFF, 0xFFFF, "0", "BM"),
        ("sra-63-neg-bm", 0x8000, 0x0001, "63", "BM"),
    ):
        out[tag] = [
            *word(hi, lo),
            f"         SRA   R2,{shift}",
            f"         {br:<5} T",
            "         LA    R5,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R5,2",
            "DONE     EQU   *",
        ]
    out["sra-dyn"] = [*word(0xFFFF, 0xFF80), "         LA    R3,3", "         SRA   R2,0(R3)"]

    # SLA: sign preservation, overflow CC 3 (BO / BNO), zero/pos/neg CC 0/1/2, dynamic
    for tag, hi, lo, shift, br in (
        ("sla-pos-noovf-bp", 0x0000, 0x0005, "2", "BP"),
        ("sla-pos-ovf-bo", 0x4000, 0x0000, "1", "BO"),  # +2^30 << 1 -> 0 with CC 3
        ("sla-pos-ovf-bno", 0x4000, 0x0000, "1", "BNO"),
        ("sla-neg-noovf-bm", 0xFFFF, 0xFFFF, "1", "BM"),  # -1 << 1 = -2, no ovf
        ("sla-neg-31-noovf-bm", 0xFFFF, 0xFFFF, "31", "BM"),  # -1 << 31 = -2^31, no ovf
        ("sla-neg-32-ovf-bo", 0xFFFF, 0xFFFF, "32", "BO"),  # -1 << 32 -> -2^31, ovf CC 3
        ("sla-min-1-ovf-bo", 0x8000, 0x0000, "1", "BO"),  # -2^31 << 1 -> -2^31, ovf CC 3
        ("sla-zero-63-bz", 0x0000, 0x0000, "63", "BZ"),
    ):
        out[tag] = [
            *word(hi, lo),
            f"         SLA   R2,{shift}",
            f"         {br:<5} T",
            "         LA    R5,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R5,2",
            "DONE     EQU   *",
        ]
    out["sla-dyn"] = ["         LA    R2,3", "         LA    R3,5", "         SLA   R2,0(R3)"]

    # SRDL: immediate (0, 1, 12, 31, 32, 33, 63) + dynamic
    for k in (0, 1, 12, 31, 32, 33, 63):
        out[f"srdl-{k}"] = [
            *word(0xF0A5, 0x5A0F),
            "         LR    R4,R2",
            *word(0x1234, 0x5678),
            "         LR    R5,R2",
            f"         SRDL  R4,{k}",
        ]
    out["srdl-dyn"] = [
        *word(0x8000, 0x0001),
        "         LR    R4,R2",
        "         LA    R5,16",
        "         LA    R6,4",
        "         SRDL  R4,0(R6)",
    ]

    # SRDA: immediate (0, 1, 32 sign-extend pos/neg/zero, 33, 63) + dynamic + CC (BZ/BM/BP)
    for tag, e_hi, e_lo, o_hi, o_lo, shift, br in (
        ("srda-32-neg-bm", 0xFFFF, 0xFFFB, 0x1234, 0x5678, "32", "BM"),
        ("srda-32-pos-bp", 0x0000, 0x002A, 0xFFFF, 0xFFFF, "32", "BP"),
        ("srda-32-zero-bz", 0x0000, 0x0000, 0xFFFF, 0xFFFF, "32", "BZ"),
        ("srda-1-neg-bm", 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFB, "1", "BM"),  # -5 >> 1 = -3
        ("srda-40-neg-bm", 0x8000, 0x0000, 0x0000, 0x0000, "40", "BM"),
        ("srda-63-neg-bm", 0x8000, 0x0000, 0x0000, 0x0000, "63", "BM"),
        ("srda-low-pos-bp", 0x0000, 0x0000, 0x0000, 0x0010, "2", "BP"),  # R4=0, R5=4 -> BP!
    ):
        out[tag] = [
            *word(e_hi, e_lo),
            "         LR    R4,R2",
            *word(o_hi, o_lo),
            "         LR    R5,R2",
            f"         SRDA  R4,{shift}",
            f"         {br:<5} T",
            "         LA    R6,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R6,2",
            "DONE     EQU   *",
        ]
    out["srda-dyn"] = [
        *word(0xFFFF, 0xFFF0),
        "         LR    R4,R2",
        "         LA    R5,0",
        "         LA    R6,32",
        "         SRDA  R4,0(R6)",
    ]

    # SLDA: sign preservation, overflow CC 3 (BO / BNO), 63-bit boundary shifts, dynamic
    for tag, e_hi, e_lo, o_hi, o_lo, shift, br in (
        ("slda-pos-bp", 0x0000, 0x0001, 0x8000, 0x0001, "4", "BP"),
        ("slda-pos-62-bp", 0x0000, 0x0000, 0x0000, 0x0001, "62", "BP"),  # +1 << 62, no ovf
        ("slda-pos-63-bo", 0x0000, 0x0000, 0x0000, 0x0001, "63", "BO"),  # +1 << 63, ovf CC 3
        ("slda-neg-63-bm", 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, "63", "BM"),  # -1 << 63 = -2^63, no ovf!
        ("slda-neg2-63-bo", 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFE, "63", "BO"),  # -2 << 63, ovf CC 3!
        ("slda-zero-bz", 0x0000, 0x0000, 0x0000, 0x0000, "17", "BZ"),
    ):
        out[tag] = [
            *word(e_hi, e_lo),
            "         LR    R4,R2",
            *word(o_hi, o_lo),
            "         LR    R5,R2",
            f"         SLDA  R4,{shift}",
            f"         {br:<5} T",
            "         LA    R6,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R6,2",
            "DONE     EQU   *",
        ]
    out["slda-dyn"] = ["         LA    R4,0", "         LA    R5,3", "         LA    R6,33", "         SLDA  R4,0(R6)"]

    # BCTR: R2=0 decrement idiom (with wrap) + R2!=0 loop via BALR R7,0
    out["bctr-dec-zero"] = [
        "         LA    R2,5",
        "         BCTR  R2,0",
        "         LA    R3,0",
        "         BCTR  R3,0",  # wraps to -1
        *word(0x8000, 0x0000),  # R2 = -2^31
        "         LR    R4,R2",
        "         BCTR  R4,0",  # wraps to +2^31-1
    ]
    out["bctr-balr-loop"] = [
        "         LA    R3,5",
        "         LA    R4,0",
        "         BALR  R7,0",
        "         LA    R4,7(,R4)",
        "         BCTR  R3,R7",
        "         LA    R7,0",  # reset opaque link reg before observing
    ]

    # BXH & BXLE: even R3 pair, odd R3 self-comparand, negative step, and R1 == comparand aliasing
    out["bxle-even-pair"] = [
        "         LA    R2,0",
        "         LA    R3,0",
        "         LA    R4,3",  # inc = 3
        "         LA    R5,12",  # limit = 12
        "LP1      EQU   *",
        "         AR    R3,R2",  # sum 0+3+6+9+12 = 30
        "         BXLE  R2,R4,LP1",
    ]
    out["bxh-even-neg-step"] = [
        "         LA    R2,10",
        "         LA    R3,0",
        "         ZAP   W_D,=P'-3'",
        "         CVB   R4,W_D",  # inc = -3
        "         LA    R5,0",  # limit = 0
        "LP2      EQU   *",
        "         AR    R3,R2",  # 10 + 7 + 4 + 1 = 22
        "         BXH   R2,R4,LP2",
    ]
    out["bxle-odd-self-cmp"] = [
        "         ZAP   W_D,=P'-4'",
        "         CVB   R2,W_D",
        "         LA    R3,0",
        "         LA    R5,2",  # odd R3=5: inc=2 AND limit=2!
        "LP3      EQU   *",
        "         LA    R3,1(,R3)",  # runs for R2=-4,-2,0,2 (4 iters), stops at 4
        "         BXLE  R2,R5,LP3",
    ]
    out["bxle-alias-r1-cmp"] = [
        "         LA    R4,2",  # inc = 2
        "         LA    R5,3",  # R1 = R5 = comparand (3): 3+2=5 > original 3 -> no branch, R5=5
        "         LA    R6,0",
        "LP4      EQU   *",
        "         LA    R6,1(,R6)",
        "         BXLE  R5,R4,LP4",
    ]

    # BALR / BASR: R2=0 address capture, R2!=0 indirect register call, and R1==R2 swap/aliasing
    out["basr-balr-call"] = [
        "         LA    R4,0",
        "         B     MAIN",
        "SUBENT   EQU   *",
        "         LA    R4,10(,R4)",
        "         BR    R14",
        "MAIN     EQU   *",
        "         BASR  R7,0",
        "         LA    R4,1(,R4)",
        "         LA    R5,1",
        "         CR    R4,R5",
        "         BNE   AFTER1",
        "         BR    R7",  # jump back to BASR R7,0 return point once
        "AFTER1   EQU   *",
        "         LA    R6,0",
        "         BAS   R7,CAPT",  # R7 = addr of CAPT_RET, jump to CAPT
        "CAPT_RET EQU   *",
        "         LA    R6,5(,R6)",
        "         BR    R14",
        "CAPT     EQU   *",
        "         BASR  R14,R7",  # call CAPT_RET via R7, return here!
        "         BALR  R14,R7",  # call CAPT_RET again via BALR!
        "         LA    R7,0",
    ]
    return out


def varlen_cases() -> dict[str, list[str]]:
    """#11938 Slice 5: ICM, CLM, TRT, MVCL, CLCL, and EX (MVC, CLC, TRT, TR, OC, XC, PACK)."""
    out: dict[str, list[str]] = {}
    # 256-byte TRT table: 0x00 everywhere except byte 0x7E -> 0x05 and byte 0xFF -> 0x2A
    trt_tbl = []
    for row in range(16):
        cells = []
        for col in range(16):
            v = row * 16 + col
            cells.append("05" if v == 0x7E else "2A" if v == 0xFF else "00")
        trt_tbl.append(f"{'TRTTBL' if row == 0 else '':<9}DC    XL16'{''.join(cells)}'")

    def add_raw(name: str, code: list[str], fields: tuple[str, ...]) -> None:
        k, v = _case(name, code, fields, raw=True)
        out[k] = ["         XC    W_B,W_B", "         XC    W_C,W_C", *v]

    # ICM across masks (0, 1, 3, 7, 15, B'1010') and CC (0=zero, 1=MSB 1, 2=MSB 0)
    for tag, mask, vals, br in (
        ("icm-zero-bz", "7", [0x00, 0x00, 0x00], "BZ"),
        ("icm-neg-bm", "7", [0x80, 0x01, 0x02], "BM"),
        ("icm-pos-bp", "7", [0x00, 0x80, 0x01], "BP"),
        ("icm-mask0-bz", "0", [0xFF, 0xFF, 0xFF], "BZ"),
        ("icm-full-bm", "15", [0xA1, 0xB2, 0xC3, 0xD4], "BM"),
        ("icm-sparse-bp", "B'1010'", [0x12, 0x34], "BP"),
    ):
        out[tag] = [
            *raw_bytes("W_B", vals),
            *word(0x1122, 0x3344),
            f"         ICM   R2,{mask},W_B",
            f"         {br:<5} T",
            "         LA    R5,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R5,2",
            "DONE     EQU   *",
        ]

    # CLM unsigned byte comparison (using dynamic 0(R4) so all 6 relations are tested cleanly)
    for tag, mask, r_hi, r_lo, mvals, br in (
        ("clm-eq", "15", 0x0102, 0x80FF, [0x01, 0x02, 0x80, 0xFF], "BE"),
        ("clm-lt-unsigned", "1", 0x0000, 0x007F, [0x80], "BL"),
        ("clm-gt-unsigned", "3", 0x1122, 0x8001, [0x7F, 0xFF], "BH"),
        ("clm-sparse-ne", "B'1010'", 0x1234, 0x5678, [0x12, 0x57], "BNE"),
        ("clm-mask0-eq", "0", 0xFFFF, 0xFFFF, [0x00], "BE"),
    ):
        out[tag] = [
            *raw_bytes("W_B", mvals),
            "         LA    R4,W_B",
            *word(r_hi, r_lo),
            f"         CLM   R2,{mask},0(R4)",
            f"         {br:<5} T",
            "         LA    R5,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R5,2",
            "DONE     EQU   *",
            "         LA    R4,0",
        ]

    # TRT: no match (CC 0), middle match (CC 1), last-byte match (CC 2); check R2 high bytes preserved + 0(R1) byte
    for tag, vals, br in (
        ("trt-none-bz", [0x01, 0x02, 0x03, 0x04], "BZ"),
        ("trt-mid-bm", [0x01, 0x7E, 0xFF, 0x04], "BM"),
        ("trt-last-bp", [0x01, 0x02, 0x03, 0xFF], "BP"),
    ):
        code = [
            *raw_bytes("W_B", vals),
            *word(0xABCD, 0x1200),
            "         LA    R3,0",
            "         TRT   W_B(4),TRTTBL",
            f"         {br:<5} HIT",
            "         LA    R5,1",
            "         B     DONE",
            "HIT      EQU   *",
            "         LA    R5,2",
            *(["         IC    R3,0(R1)"] if tag != "trt-none-bz" else []),
            "DONE     EQU   *",
            DATA,
            *trt_tbl,
        ]
        out[tag] = code

    # MVCL: equal length (CC 0), shorter dst (CC 1), longer dst with pad byte (CC 2), destructive overlap (CC 3)
    # Note: R2/R4 hold opaque addresses so reset them to 0 after observing R3/R5 lengths + storage bytes.
    add_raw(
        "mvcl-eq-cc0",
        [
            *raw_bytes("W_B", [10, 20, 30, 40, 50]),
            "         LA    R2,W_C",
            "         LA    R3,5",
            "         LA    R4,W_B",
            "         LA    R5,5",
            "         MVCL  R2,R4",
            "         BE    OK",
            "         LA    R6,1",
            "         B     DONE",
            "OK       EQU   *",
            "         LA    R6,2",
            "DONE     EQU   *",
            "         LA    R2,0",
            "         LA    R4,0",
        ],
        ("W_C",),
    )
    add_raw(
        "mvcl-pad-cc2",
        [
            *raw_bytes("W_B", [0x11, 0x22, 0x33]),
            "         LA    R2,W_C",
            "         LA    R3,6",
            "         LA    R4,W_B",
            "         LA    R5,128",  # pad = 0x80 (high bit set -> negative signed 32-bit R5!)
            "         SLL   R5,24",
            "         LA    R6,3",
            "         AR    R5,R6",
            "         MVCL  R2,R4",
            "         BH    OK",
            "         LA    R6,1",
            "         B     DONE",
            "OK       EQU   *",
            "         LA    R6,2",
            "DONE     EQU   *",
            "         LA    R2,0",
            "         LA    R4,0",
        ],
        ("W_C",),
    )
    add_raw(
        "mvcl-trunc-cc1",
        [
            *raw_bytes("W_B", [0x11, 0x22, 0x33, 0x44, 0x55]),
            "         LA    R2,W_C",
            "         LA    R3,3",
            "         LA    R4,W_B",
            "         LA    R5,5",
            "         MVCL  R2,R4",
            "         BL    OK",
            "         LA    R6,1",
            "         B     DONE",
            "OK       EQU   *",
            "         LA    R6,2",
            "DONE     EQU   *",
            "         LA    R2,0",
            "         LA    R4,0",
        ],
        ("W_C",),
    )
    add_raw(
        "mvcl-ovl-cc3",
        [
            *raw_bytes("W_B", [1, 2, 3, 4, 5, 6]),
            "         LA    R2,W_B+2",
            "         LA    R3,4",
            "         LA    R4,W_B",
            "         LA    R5,4",
            "         MVCL  R2,R4",
            "         BO    OK",
            "         LA    R6,1",
            "         B     DONE",
            "OK       EQU   *",
            "         LA    R6,2",
            "DONE     EQU   *",
            "         LA    R2,0",
            "         LA    R4,0",
        ],
        ("W_B",),
    )

    # CLCL: equal with padding (CC 0), op1 < op2 (CC 1), op1 > op2 (CC 2); check remaining lengths in R3/R5
    for tag, b1, l1, b2, l2, pad, br in (
        ("clcl-eq-pad", [0x11, 0x22], 2, [0x11, 0x22, 0x40, 0x40], 4, 0x40, "BE"),
        ("clcl-lt", [0x11, 0x20, 0x33], 3, [0x11, 0x22, 0x33], 3, 0x00, "BL"),
        ("clcl-gt-pad", [0x11, 0x80], 2, [0x11], 1, 0x7F, "BH"),
    ):
        out[tag] = [
            *raw_bytes("W_B", b1),
            *raw_bytes("W_C", b2),
            "         LA    R2,W_B",
            f"         LA    R3,{l1}",
            "         LA    R4,W_C",
            f"         LA    R5,{pad}",
            "         SLL   R5,24",
            f"         LA    R6,{l2}",
            "         AR    R5,R6",
            "         CLCL  R2,R4",
            f"         {br:<5} OK",
            "         LA    R6,1",
            "         B     DONE",
            "OK       EQU   *",
            "         LA    R6,2",
            "DONE     EQU   *",
            "         LA    R2,0",
            "         LA    R4,0",
        ]

    # EX: MVC, CLC, TRT, TR, OC, XC, PACK (variable lengths + R0 unmodified)
    add_raw(
        "ex-mvc-static",
        [
            *raw_bytes("W_B", [11, 22, 33, 44, 55, 66]),
            "         LA    R3,3",  # length 4
            "         EX    R3,EXMVC",
            "         B     DONE",
            "EXMVC    MVC   W_C(0),W_B+1",
            "DONE     EQU   *",
        ],
        ("W_C",),
    )
    add_raw(
        "ex-mvc-dyn",
        [
            *raw_bytes("W_B", [1, 2, 3, 4, 5]),
            "         LA    R4,W_C+2",
            "         LA    R5,W_B",
            "         LA    R3,2",  # length 3
            "         EX    R3,EXMVCD",
            "         B     DONE",
            "EXMVCD   MVC   0(0,R4),0(R5)",
            "DONE     EQU   *",
            "         LA    R4,0",
            "         LA    R5,0",
        ],
        ("W_C",),
    )
    out["ex-clc-eq-ne"] = [
        "         MVC   W_B,=C'ABCDEFGH'",
        "         MVC   W_C,=C'ABCDXXXX'",
        "         LA    R3,3",  # first 4 bytes match
        "         EX    R3,EXCLC",
        "         BE    MATCH1",
        "         LA    R5,1",
        "         B     NEXT",
        "MATCH1   EQU   *",
        "         LA    R5,2",
        "NEXT     EQU   *",
        "         LA    R3,4",  # first 5 bytes differ
        "         EX    R3,EXCLC",
        "         BNE   MATCH2",
        "         LA    R6,1",
        "         B     DONE",
        "MATCH2   EQU   *",
        "         LA    R6,2",
        "         B     DONE",
        "EXCLC    CLC   W_B(0),W_C",
        "DONE     EQU   *",
    ]
    out["ex-trt-mid"] = [
        *raw_bytes("W_B", [0x01, 0x02, 0x7E, 0x04, 0x05]),
        "         LA    R2,0",
        "         LA    R3,3",  # scan 4 bytes -> match at index 2 (CC 1)
        "         EX    R3,EXTRT",
        "         BM    OK",
        "         LA    R5,1",
        "         B     DONE",
        "OK       EQU   *",
        "         LA    R5,2",
        "         IC    R4,0(R1)",
        "         B     DONE",
        "EXTRT    TRT   W_B(0),TRTTBL",
        "DONE     EQU   *",
        DATA,
        *trt_tbl,
    ]
    add_raw(
        "ex-tr-varlen",
        [
            *raw_bytes("W_B", [0, 1, 15, 16, 128, 255]),
            "         LA    R3,3",  # translate 4 bytes
            "         EX    R3,EXTR",
            "         B     DONE",
            "EXTR     TR    W_B(0),TBL",
            "DONE     EQU   *",
            DATA,
            *TABLE,
        ],
        ("W_B",),
    )
    add_raw(
        "ex-oc-xc",
        [
            *raw_bytes("W_B", [0x0F, 0xA0, 0x55, 0xFF]),
            *raw_bytes("W_C", [0xF0, 0x05, 0x55, 0x00]),
            "         LA    R3,2",  # 3 bytes
            "         EX    R3,EXOC",
            "         BNZ   OK1",
            "         LA    R5,1",
            "         B     NEXT",
            "OK1      EQU   *",
            "         LA    R5,2",
            "NEXT     EQU   *",
            "         EX    R3,EXXC",
            "         BZ    OK2",
            "         LA    R6,1",
            "         B     DONE",
            "OK2      EQU   *",
            "         LA    R6,2",
            "         B     DONE",
            "EXOC     OC    W_B(0),W_C",
            "EXXC     XC    W_C(0),W_C",
            "DONE     EQU   *",
        ],
        ("W_B", "W_C"),
    )
    out["ex-pack-varlen"] = [
        "         MVC   W_B,=C'456XXXXX'",
        "         LA    R3,2",  # 3 digits -> '456'
        "         EX    R3,EXPACK",
        "         CVB   R2,W_D",
        "         B     DONE",
        "EXPACK   PACK  W_D,W_B(0)",
        "DONE     EQU   *",
    ]
    return out


def decimal_cases() -> dict[str, list[str]]:
    """#11938 Slice 4: packed/zoned decimal (ZAP, AP, SP, CP, MP, DP, PACK, UNPK+OI) and binary conversion (CVB, CVD)."""
    out: dict[str, list[str]] = {}

    def add_text(name: str, code: list[str], fields: tuple[str, ...] = ("W_B",)) -> None:
        k, v = _case(name, code, fields, raw=False)
        out[k] = ["         XC    W_B,W_B", *v]

    # CVD / CVB round-trips including 0, positive, negative, and 32-bit signed extrema
    for tag, setup in (
        ("cvd-cvb-zero", ["         LA    R2,0"]),
        ("cvd-cvb-pos", ["         LA    R2,1234"]),
        ("cvd-cvb-max", word(0x7FFF, 0xFFFF)),
        ("cvd-cvb-min", word(0x8000, 0x0000)),
        ("cvd-cvb-neg1", word(0xFFFF, 0xFFFF)),
    ):
        out[tag] = [
            *setup,
            "         CVD   R2,W_D",
            "         LA    R2,9",
            "         CVB   R3,W_D",
        ]

    # ZAP + AP + SP + CP + literal =P'...'
    out["zap-ap-sp-basic"] = [
        "         ZAP   W_D,=P'1000'",
        "         AP    W_D,=P'250'",
        "         SP    W_D,=P'375'",
        "         CVB   R2,W_D",
        "         SP    W_D,=P'1000'",
        "         CVB   R3,W_D",
    ]
    out["zap-neg-lit"] = [
        "         ZAP   W_D,=P'-42'",
        "         AP    W_D,=P'-8'",
        "         SP    W_D,=P'-100'",
        "         CVB   R2,W_D",
    ]
    out["sp-self-zero"] = [
        "         ZAP   W_P1,=P'999'",
        "         SP    W_P1,W_P1",
        "         BZ    OK",
        "         LA    R5,1",
        "         B     DONE",
        "OK       EQU   *",
        "         LA    R5,2",
        "DONE     EQU   *",
    ]
    # Decimal overflow CC 3 (BO / BNO / BZ / BNZ) on PL2 (max 999)
    for tag, init, addend, br in (
        ("ap-ovf-bo", "950", "100", "BO"),
        ("ap-ovf-bno", "950", "100", "BNO"),
        ("ap-ovf-zero-bz", "950", "50", "BZ"),
        ("ap-ovf-zero-bnz", "950", "50", "BNZ"),
        ("ap-noovf-bno", "950", "49", "BNO"),
        ("ap-noovf-bp", "950", "49", "BP"),
        ("sp-ovf-neg-bo", "-950", "100", "BO"),
        ("zap-ovf-bo", "1234", None, "BO"),
    ):
        if addend is None:
            op_lines = [f"         ZAP   W_P1,=P'{init}'", "         ZAP   W_P2,W_P1"]
        else:
            op_lines = [
                f"         ZAP   W_P2,=P'{init}'",
                f"         {'SP' if 'sp-' in tag else 'AP'}    W_P2,=P'{addend}'",
            ]
        out[tag] = [
            *op_lines,
            f"         {br:<5} T",
            "         LA    R5,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R5,2",
            "DONE     EQU   *",
            "         ZAP   W_D,W_P2",
            "         CVB   R2,W_D",
        ]

    # CP signed comparison across all 6 relations
    for tag, a, b, br in (
        ("cp-eq", "100", "100", "BE"),
        ("cp-lt", "-50", "10", "BL"),
        ("cp-gt", "10", "-50", "BH"),
        ("cp-ne", "-5", "5", "BNE"),
        ("cp-le", "-5", "-5", "BNH"),
        ("cp-ge", "0", "-1", "BNL"),
    ):
        out[tag] = [
            f"         ZAP   W_P1,=P'{a}'",
            f"         CP    W_P1,=P'{b}'",
            f"         {br:<5} T",
            "         LA    R5,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R5,2",
            "DONE     EQU   *",
        ]

    # MP (valid leading zeros, positive & negative)
    out["mp-pos-neg"] = [
        "         ZAP   W_P1,=P'1234'",
        "         MP    W_P1,=P'56'",
        "         ZAP   W_D,W_P1",
        "         CVB   R2,W_D",
        "         ZAP   W_P1,=P'-321'",
        "         MP    W_P1,=P'12'",
        "         ZAP   W_D,W_P1",
        "         CVB   R3,W_D",
    ]

    # DP via elementary DS D + sub-slices W_D(5) / W_D+5(3)
    out["dp-slice-pos"] = [
        "         ZAP   W_D,=P'1000'",
        "         ZAP   W_P3,=P'7'",
        "         DP    W_D,W_P3",
        "         ZAP   W_P1,W_D(5)",
        "         ZAP   W_P3,W_D+5(3)",
        "         ZAP   W_D,W_P1",
        "         CVB   R2,W_D",
        "         ZAP   W_D,W_P3",
        "         CVB   R3,W_D",
    ]
    # DP via 0PL8 group (W_PW covering W_PQ + W_PR) with negative dividend
    out["dp-group-neg"] = [
        "         ZAP   W_PW,=P'-1000'",
        "         ZAP   W_P3,=P'7'",
        "         DP    W_PW,W_P3",
        "         ZAP   W_D,W_PQ",
        "         CVB   R2,W_D",
        "         ZAP   W_D,W_PR",
        "         CVB   R3,W_D",
    ]
    out["dp-lit-divisor"] = [
        "         ZAP   W_D,=P'98765'",
        "         DP    W_D,=P'100'",
        "         ZAP   W_P1,W_D(6)",
        "         ZAP   W_P2,W_D+6(2)",
        "         ZAP   W_D,W_P1",
        "         CVB   R2,W_D",
        "         ZAP   W_D,W_P2",
        "         CVB   R3,W_D",
    ]

    # PACK (from C digits and from Z signed) + UNPK (to Z signed and to C + OI X'F0')
    out["pack-c-to-cvb"] = [
        "         MVC   W_B,=C'00012345'",
        "         PACK  W_D,W_B",
        "         CVB   R2,W_D",
    ]
    out["unpk-pack-z-signed"] = [
        "         ZAP   W_P1,=P'-4321'",
        "         UNPK  W_Z1,W_P1",
        "         PACK  W_D,W_Z1",
        "         CVB   R2,W_D",
    ]
    add_text(
        "unpk-oi-c-pos",
        [
            "         MVC   W_B,=C'XXXXXXXX'",
            "         ZAP   W_P1,=P'427'",
            "         UNPK  W_B(5),W_P1",
            "         OI    W_B+4,X'F0'",
        ],
    )
    add_text(
        "unpk-oi-c-neg-trunc",
        [
            "         MVC   W_B,=C'XXXXXXXX'",
            "         ZAP   W_P1,=P'-12345'",
            "         UNPK  W_B+2(3),W_P1",
            "         OI    W_B+4,X'F0'",
        ],
    )
    return out


def general_cases() -> dict[str, list[str]]:
    """#4510: general-purpose S/370 instructions added to det/hlasm.py (LR, LTR, LH, A/AR/AH, S/SR/SH, C/CR, MVI, TM,
    OI/NI/XI, BAL/BR, extended branch mnemonics, exact-length CLC =C'/'=X')."""
    out: dict[str, list[str]] = {}

    def add_bytes(name: str, code: list[str], fields: tuple[str, ...], raw: bool = True) -> None:
        k, v = _case(name, code, fields, raw)
        out[k] = ["         XC    W_B,W_B", *v]

    # LR / LTR + BZ / BM / BP
    out["lr-ltr-zero"] = [
        "         LA    R2,0",
        "         LTR   R3,R2",
        "         BZ    OK",
        "         LA    R5,1",
        "         B     END1",
        "OK       EQU   *",
        "         LA    R5,2",
        "END1     EQU   *",
    ]
    out["lr-ltr-pos"] = [
        "         LA    R2,7",
        "         LR    R4,R2",
        "         LTR   R3,R4",
        "         BP    OK",
        "         LA    R5,1",
        "         B     END1",
        "OK       EQU   *",
        "         LA    R5,2",
        "END1     EQU   *",
    ]
    out["ltr-neg"] = [
        *word(0xFFFF, 0xFFF9),
        "         LTR   R3,R2",
        "         BM    OK",
        "         LA    R5,1",
        "         B     END1",
        "OK       EQU   *",
        "         LA    R5,2",
        "END1     EQU   *",
    ]
    # LH signed sign-extension
    out["lh-neg"] = [
        *word(0xFFFF, 0xFFFE),
        "         STH   R2,W_H",
        "         LH    R4,W_H",
        "         LTR   R5,R4",
        "         BM    OK",
        "         LA    R6,1",
        "         B     END1",
        "OK       EQU   *",
        "         LA    R6,2",
        "END1     EQU   *",
    ]
    # AR / A / AH / SR / S / SH including 32-bit wrap
    out["ar-wrap"] = [*word(0x7FFF, 0xFFFF), "         LA    R3,1", "         AR    R2,R3"]
    out["sr-wrap"] = [*word(0x8000, 0x0000), "         LA    R3,1", "         SR    R2,R3"]
    out["a-s-fullword"] = [
        "         LA    R2,100",
        "         ST    R2,W_F",
        "         LA    R3,25",
        "         A     R3,W_F",
        "         S     R3,W_F",
        "         AH    R3,W_H",
    ]
    out["ah-sh-halfword"] = [
        "         LA    R2,10",
        "         STH   R2,W_H",
        "         LA    R3,4",
        "         SH    R3,W_H",
        "         BM    OK",
        "         LA    R5,1",
        "         B     END1",
        "OK       EQU   *",
        "         LA    R5,2",
        "END1     EQU   *",
    ]
    # CR / C signed compare
    out["cr-neg-lt-pos"] = [
        *word(0xFFFF, 0xFFFF),
        "         LA    R3,1",
        "         CR    R2,R3",
        "         BL    OK",
        "         LA    R5,1",
        "         B     END1",
        "OK       EQU   *",
        "         LA    R5,2",
        "END1     EQU   *",
    ]
    out["c-eq"] = [
        "         LA    R2,42",
        "         ST    R2,W_F",
        "         LA    R3,42",
        "         C     R3,W_F",
        "         BE    OK",
        "         LA    R5,1",
        "         B     END1",
        "OK       EQU   *",
        "         LA    R5,2",
        "END1     EQU   *",
    ]
    # BAL + BR
    out["bal-br"] = [
        "         LA    R5,0",
        "         BAL   R14,SUB",
        "         LA    R4,7",
        "         B     DONE",
        "SUB      EQU   *",
        "         LA    R5,3(,R5)",
        "         BR    R14",
        "DONE     EQU   *",
    ]
    # MVI raw and text
    add_bytes("mvi-raw", ["         MVI   W_B,X'A5'", "         MVI   W_B+3,X'FF'"], ("W_B",), raw=True)
    add_bytes("mvi-text", ["         MVC   W_B,=C'ABCDEFGH'", "         MVI   W_B+4,C'Z'"], ("W_B",), raw=False)
    # TM: all zeros (CC 0), mixed (CC 1), all ones (CC 3)
    for tag, byte_val, tmask, br_op in (
        ("tm-zero-bz", "00", "0F", "BZ"),
        ("tm-ones-bo", "FF", "0F", "BO"),
        ("tm-mixed-bm", "05", "0F", "BM"),
        ("tm-mixed-bnz", "05", "0F", "BNZ"),
        ("tm-mixed-bno", "05", "0F", "BNO"),
        ("tm-single-bo", "80", "80", "BO"),
        ("tm-single-bz", "7F", "80", "BZ"),
    ):
        out[tag] = [
            f"         MVI   W_B,X'{byte_val}'",
            f"         TM    W_B,X'{tmask}'",
            f"         {br_op:<5} T",
            "         LA    R5,1",
            "         B     DONE",
            "T        EQU   *",
            "         LA    R5,2",
            "DONE     EQU   *",
        ]
    # OI / NI / XI + CC
    add_bytes(
        "oi-ni-xi",
        [
            "         MVI   W_B,X'0F'",
            "         OI    W_B,X'A0'",
            "         MVI   W_B+1,X'FF'",
            "         NI    W_B+1,X'3C'",
            "         MVI   W_B+2,X'AA'",
            "         XI    W_B+2,X'F0'",
        ],
        ("W_B",),
        raw=True,
    )
    out["ni-zero-bz"] = [
        "         MVI   W_B,X'0F'",
        "         NI    W_B,X'F0'",
        "         BZ    OK",
        "         LA    R5,1",
        "         B     DONE",
        "OK       EQU   *",
        "         LA    R5,2",
        "DONE     EQU   *",
    ]
    # Exact-length CLC =C'...'
    out["clc-lit-eq"] = [
        "         MVC   W_A,=C'TEST'",
        "         CLC   W_A,=C'TEST'",
        "         BE    OK",
        "         LA    R5,1",
        "         B     DONE",
        "OK       EQU   *",
        "         LA    R5,2",
        "DONE     EQU   *",
    ]
    out["clc-lit-ne"] = [
        "         MVC   W_A,=C'TEST'",
        "         CLC   W_A,=C'NOPE'",
        "         BNE   OK",
        "         LA    R5,1",
        "         B     DONE",
        "OK       EQU   *",
        "         LA    R5,2",
        "DONE     EQU   *",
    ]
    return out


def link_cases() -> dict[str, list[str]]:
    """Slice 8: branch-and-link, the fullword load / store and the unconditional / never BC masks. R14 holds an address in
    the interpreter and a return index in the lowering (design doc assumption 4), so it is never compared: the cases
    observe which path ran (R5) and the values that went through storage, read back by `L`. The bytes of a stored fullword are
    not compared: the lowering keeps it as a native COMP-5 (other byte order), and refuses every byte access to it."""
    out: dict[str, list[str]] = {}
    out["bas-return"] = ["         LA    R5,1", "         BAS   R14,SUB", "         LA    R4,9", "         B     DONE",
                         "SUB      DS    0H", "         LA    R5,2", "         BCR   15,R14", "DONE     DS    0H"]  # fmt: skip
    out["bas-twice"] = ["         LA    R5,0", "         BAS   R14,SUB", "         BAS   R14,SUB", "         LA    R4,9",
                        "         B     DONE", "SUB      DS    0H", "         LA    R5,3(,R5)", "         BCR   15,R14",
                        "DONE     DS    0H"]  # fmt: skip
    out["bas-nested"] = ["         LA    R5,0", "         BAS   R14,OUTER", "         LA    R4,9", "         B     DONE",
                         "OUTER    DS    0H", "         ST    R14,W_S", "         LA    R5,1(,R5)", "         BAS   R14,INNER",
                         "         LA    R5,100(,R5)", "         L     R14,W_S", "         BCR   15,R14", "INNER    DS    0H",
                         "         LA    R5,10(,R5)", "         BCR   15,R14", "DONE     DS    0H"]  # fmt: skip
    out["bcr-never"] = ["         LA    R5,1", "         BCR   0,R14", "         LA    R5,2"]
    for mask in (0, 15):
        out[f"bc-mask-{mask}"] = ["         LA    R5,1", f"         BC    {mask},T", "         LA    R4,7", "         B     DONE",
                                  "T        DS    0H", "         LA    R5,2", "DONE     DS    0H"]  # fmt: skip
    for hi, lo in ((0, 0), (0, 1), (0x7FFF, 0xFFFF), (0x8000, 0), (0xFFFF, 0xFFFF), (0xA1B2, 0xC3D4)):
        name = f"stl-{hi:04x}{lo:04x}"
        out[name] = [*word(hi, lo), "         ST    R2,W_F", "         LA    R2,5", "         L     R3,W_F"]  # fmt: skip
    return out


def raw_bytes(field: str, values: list[int]) -> list[str]:
    """Store each value (0..255) into `field` byte by byte: LA puts it in the register's low byte, STCM picks it."""
    return [x for i, v in enumerate(values) for x in (f"         LA    R2,{v}", f"         STCM  R2,1,{field}+{i}")]


def word(hi: int, lo: int) -> list[str]:
    """R2 = hi:lo as four bytes (hi, lo are 16-bit): 12 bits, 12 bits, then 8 bits merged through SLDL."""
    a, b, c, d = hi >> 8, hi & 255, lo >> 8, lo & 255
    return [f"         LA    R2,{(a << 4) | (b >> 4)}", f"         LA    R3,{((b & 15) << 8) | c}", "         SLL   R3,20",
            "         SLDL  R2,12", f"         LA    R3,{d}", "         SLL   R3,24", "         SLDL  R2,8"]  # fmt: skip


def _case(name: str, code: list[str], fields: tuple[str, ...], raw: bool) -> tuple[str, list[str]]:
    BYTES[name] = fields
    if raw:
        RAW.add(name)
    return name, code


def byte_cases() -> dict[str, list[str]]:
    """Slice 7: the instructions whose effect is in storage bytes, not registers."""
    out: dict[str, list[str]] = {}

    def add(name: str, code: list[str], fields: tuple[str, ...], raw: bool = False) -> None:
        k, v = _case(name, code, fields, raw)
        out[k] = ["         XC    W_B,W_B", "         XC    W_C,W_C", *v]  # DFHEISTG is unset: zero what is compared

    text = ["         MVC   W_B,=C'ABCDEFGH'"]
    add("mvc-literal", text, ("W_B",))
    for n in (1, 2, 4, 8):
        for k in (0, 1):
            if n + k <= 8:
                add(
                    f"mvc-{n}-{k}",
                    ["         XC    W_C,W_C", *text, f"         MVC   W_C({n}),W_B+{k}"],
                    ("W_B", "W_C"),
                )
    for n in (1, 2, 4, 8):
        add(f"mvc-len-{n}", ["         XC    W_C,W_C", *text, f"         MVC   W_C({n}),W_B"], ("W_C",))
    add("xc-clear", [*text, "         XC    W_B,W_B"], ("W_B",), True)
    for field, size in (
        ("W_H", "H"),
        ("W_F", "F"),
    ):  # OC X,X is a zero test, so the lowering takes only a numeric field
        for v in (0, 1, 4095):
            load = [f"         LA    R2,{v}", f"         ST{'H' if size == 'H' else ''}    R2,{field}"]
            for mask in (8, 7):
                add(f"oc-{field}-{v}-{mask}", [*load, f"         OC    {field},{field}", f"         BC    {mask},T", "         LA    R5,1",
                                               "         B     DONE", "T        DS    0H", "         LA    R5,2", "DONE     DS    0H"], ())  # fmt: skip
    pairs = (("ABCDEFGH", "ABCDEFGH"), ("ABCDEFGH", "ABCDEFGI"), ("ABCDEFGI", "ABCDEFGH"), ("BBCDEFGH", "ABCDEFGH"),
             ("ABCDEFGH", "BBCDEFGH"))  # fmt: skip
    for i, (a, b) in enumerate(pairs):
        for mask in (8, 7):
            add(f"clc-{i}-{mask}", [f"         MVC   W_B,=C'{a}'", f"         MVC   W_C,=C'{b}'", "         CLC   W_B,W_C",
                                    f"         BC    {mask},T", "         LA    R5,1", "         B     DONE", "T        DS    0H",
                                    "         LA    R5,2", "DONE     DS    0H"], ("W_B", "W_C"))  # fmt: skip
    for v in (0x00, 0x40, 0x7E, 0x80, 0xFF):
        for imm in ("X'00'", "X'40'", "X'7E'"):
            for mask in (8, 7):
                add(f"cli-{v:02x}-{imm[2:4]}-{mask}", [*raw_bytes("W_B", [v]), f"         CLI   W_B,{imm}",
                                                       f"         BC    {mask},T", "         LA    R5,1", "         B     DONE",
                                                       "T        DS    0H", "         LA    R5,2", "DONE     DS    0H"], ("W_B",), True)  # fmt: skip
    for mask in range(1, 16):
        add(
            f"stcm-{mask}",
            [*word(0xA1B2, 0xC3D4), "         XC    W_C,W_C", f"         STCM  R2,{mask},W_C"],
            ("W_C",),
            True,
        )
    for mask in (1, 5, 15):
        add(
            f"stcm-at-{mask}",
            [*word(0xA1B2, 0xC3D4), "         XC    W_C,W_C", f"         STCM  R2,{mask},W_C+3"],
            ("W_C",),
            True,
        )
    for v in (0x00, 0x01, 0x7F, 0x80, 0xFF):
        add(f"ic-{v:02x}", [*raw_bytes("W_B", [v]), "         LA    R3,1883", "         IC    R3,W_B"], ("W_B",), True)
    for v in (0, 1, 15, 16, 128, 255):
        add(f"ic-tbl-{v}", ["         LA    R5," + str(v), "         IC    R5,TBL(R5)", DATA, *TABLE], (), True)
    vals = [0, 1, 15, 16, 127, 128, 254, 255]
    for n in (1, 3, 8):
        add(f"tr-{n}", [*raw_bytes("W_B", vals), f"         TR    W_B({n}),TBL", DATA, *TABLE], ("W_B",), True)
    return out


def source(code: list[str]) -> str:
    if DATA in code:
        at = code.index(DATA)
        code, data = code[:at], ["         LTORG", "         DS    0F", *code[at + 1 :]]
    else:
        data = []
    return "\n".join([*PRELUDE, *code, RETURN, *data, *ENDING]) + "\n"


def interpret(code: list[str], name: str = "") -> dict[str, int]:
    """The registers, and the bytes of the case's fields (`W_B[0]`...; a text byte as its ASCII code, see the header)."""
    machine = H.Machine(source(code))
    res = machine.run(b"")
    out = {f"R{n}": res.regs[n] % 2**32 for n in OBSERVED}
    for field in BYTES.get(name, ()):
        sym = machine.syms[field]
        for i in range(sym.length):
            b = res.mem[H.WS + sym.off + i]
            out[f"{field}[{i}]"] = b if name in RAW else ord(bytes([b]).decode(H.EBCDIC))
    return out


def lowered(code: list[str], name: str = "") -> str | None:
    """The COBOL program with its closing EXEC CICS RETURN replaced by a DISPLAY of every register it uses."""
    text = hlasm.lower_text(source(code), "T.asm")
    used = sorted({int(n) for n in re.findall(r"HL-R(\d+) PIC", text)})
    shows = "".join(f'           DISPLAY "R{n}=" HL-R{n}\n' for n in used if n in OBSERVED)
    for field in BYTES.get(name, ()):
        for i in range(H.Machine(source(code)).syms[field].length):
            shows += f'           DISPLAY "{field}[{i}]=" FUNCTION ORD({field.replace("_", "-")}({i + 1}:1))\n'
    text = text.replace(
        "EXEC CICS ABEND ABCODE('ASRA') NODUMP END-EXEC", "STOP RUN"
    )  # the address guard: never taken here
    body, n = re.subn(r"           EXEC CICS\n\s+RETURN END-EXEC\.", shows + "           STOP RUN.", text)
    return body if n == 1 else None


def available() -> str | None:
    try:
        proc = subprocess.run(["docker", "image", "inspect", equivalence_oracle.IMAGE],  # noqa: S603, S607
                              capture_output=True, check=False, timeout=60)  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"docker unavailable: {e}"
    return None if proc.returncode == 0 else f"image {equivalence_oracle.IMAGE} not built"


def run_cobol(programs: dict[str, str]) -> dict[str, dict[str, int]]:
    """Compile and run every program in ONE container; the registers each one displays."""
    with tempfile.TemporaryDirectory(prefix="hlasm-diff-") as tmp:
        work = Path(tmp)
        names = {name: f"p{i}" for i, name in enumerate(programs)}
        for name, text in programs.items():
            (work / f"{names[name]}.cbl").write_text(text, encoding="utf-8")
        script = (
            'cd /work; for f in p*.cbl; do b=${f%.cbl}; echo "== $b"; '
            + "cobc -x -std=ibm -fbinary-truncate -o $b $f 2>&1 && ./$b 2>&1; done"
        )
        proc = subprocess.run(["docker", "run", "--rm", "-v", f"{work}:/work", equivalence_oracle.IMAGE, "sh", "-c", script],  # noqa: S603, S607
                              capture_output=True, text=True, check=False, timeout=900)  # fmt: skip
    seen: dict[str, dict[str, int]] = {}
    cur = ""
    for line in proc.stdout.splitlines():
        if line.startswith("== "):
            cur = line[3:].strip()
            seen[cur] = {}
        elif m := re.fullmatch(r"(R\d|W_\w+\[\d+\])=([+-]?\d+)", line.strip()):
            seen[cur][m.group(1)] = int(m.group(2)) % 2**32 - (1 if m.group(1)[0] == "W" else 0)  # ORD counts from 1
    by_id = {v: k for k, v in names.items()}
    return {by_id[k]: v for k, v in seen.items()}


def differences() -> list[str]:
    cs = cases()
    progs = {}
    for name, code in cs.items():
        text = lowered(code, name)
        if text is not None:
            progs[name] = text
    got = run_cobol(progs)
    out = []
    for name, code in cs.items():
        want = interpret(code, name)
        have = got.get(name)
        if not have:
            out.append(f"{name}: cobc produced no registers")
            continue
        out += [f"{name}: {k} not displayed by the lowering" for k in want if "[" in k and k not in have]
        for reg, val in have.items():
            if want.get(reg) != val:
                out.append(f"{name}: {reg} interpreter {want[reg]} lowering {val}")
    return out
