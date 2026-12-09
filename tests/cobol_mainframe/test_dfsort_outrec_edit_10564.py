"""DFSORT OUTREC `p,m,ZD,EDIT=(TTT.TT)` (det/dfsort.py, #10564): a ZD field laid into a pattern of T (significant digit)
places and a decimal point, the form CardDemo's PRTCATBL SORT step uses. Expected bytes are written from IBM z/OS DFSORT
Application Programming Guide (SC23-6878), "OUTREC control statement", p,m,f,edit: the digits of the value are mapped to
the pattern, padded on the left with zeros, the leftmost digits are lost when the pattern holds fewer, and a pattern with
no S shows no sign. Assumed, not proven: ZD data holds valid digits (IBM gives a 0C7 on an invalid digit). The oracle
(GnuCOBOL, EQUIVALENCE_E2E=1 and Docker) and the det port must give those bytes. I, S / SIGNS, Mn, EDxy, LENGTH and the
other formats are refused by name."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_det_programs import _cobol
from test_dfsort_4268 import _java_step, _need_java

from gitgalaxy.tools.cobol_to_java.det import dfsort as D

# PRTCATBL: account 1-11 ZD, type 12-13, category 14-17 ZD, balance 18-28 ZD (signed, 11 digits)
SYMNAMES = "ACCT,1,11,ZD\nTYPE,12,2,CH\nCAT,14,4,ZD\nBAL,18,11,ZD\n"
SYSIN = (
    " SORT FIELDS=(ACCT,A,TYPE,A,CAT,A)\n OUTREC FIELDS=(ACCT,X,\n     TYPE,X,\n     CAT,X,\n"
    "     BAL,EDIT=(TTTTTTTTT.TT),9X)\n"
)
REC = [  # 28 bytes each; the second balance is -12.34 (sign overpunch 'N' on the last digit under ASCII data is not used:
    b"00000000002" + b"01" + b"0001" + b"00000001234",  # the oracle reads the value, so keep the records positive here)
    b"00000000001" + b"02" + b"0002" + b"00000012345",
    b"00000000001" + b"01" + b"0003" + b"00000000000",
]
WANT = [
    b"00000000001 01 0003 000000000.00" + b" " * 9,
    b"00000000001 02 0002 000000123.45" + b" " * 9,
    b"00000000002 01 0001 000000012.34" + b" " * 9,
]


def _lowered(sysin: str = SYSIN, symnames: str = SYMNAMES, reclen: int = 28) -> str:
    return D.cobol_program(D.parse(sysin, symnames), reclen, ["SORTIN"])


def test_the_prtcatbl_outrec_is_parsed_into_the_model():
    c = D.parse(SYSIN, SYMNAMES)
    assert c.outrec == (
        D.Field(1, 11, "CH"),
        D.Fill(1, False),
        D.Field(12, 2, "CH"),
        D.Fill(1, False),
        D.Field(14, 4, "CH"),
        D.Fill(1, False),
        D.Edit(18, 11, "TTTTTTTTT.TT"),
        D.Fill(9, False),
    )
    assert c.built_len(28) == 11 + 1 + 2 + 1 + 4 + 1 + 12 + 9


def test_an_explicit_zd_format_and_a_p_m_field_give_the_same_item():
    c = D.parse(" SORT FIELDS=(1,3,CH,A)\n OUTREC FIELDS=(7,5,ZD,EDIT=(TT.TTT))\n")
    assert c.outrec == (D.Edit(7, 5, "TT.TTT"),)


def test_the_lowering_lays_the_magnitude_digits_into_the_pattern():
    src = _lowered()
    assert "PIC S9(11)." in src and "PIC 9(11)." in src
    assert "MOVE E1-U(1:9) TO W-OUT(21:9)" in src and "MOVE '.' TO W-OUT(30:1)" in src
    assert "MOVE E1-U(10:2) TO W-OUT(31:2)" in src


@pytest.mark.parametrize(
    ("sysin", "why"),
    [
        (" SORT FIELDS=(1,2,CH,A)\n OUTREC FIELDS=(3,5,ZD,EDIT=(IIT.TT))\n", "only a pattern of T digit places"),
        (
            " SORT FIELDS=(1,2,CH,A)\n OUTREC FIELDS=(3,5,ZD,EDIT=(STTT.TT),SIGNS=(+,-))\n",
            "EDIT=.STTT.TT. .only a pattern",
        ),
        (" SORT FIELDS=(1,2,CH,A)\n OUTREC FIELDS=(3,5,ZD,M5)\n", "OUTREC a ZD field"),
        (" SORT FIELDS=(1,2,CH,A)\n OUTREC FIELDS=(3,5,PD,EDIT=(TTT))\n", "EDIT of a PD field"),
        (" SORT FIELDS=(1,2,CH,A)\n OUTREC FIELDS=(3,5,EDIT=(TTT))\n", "EDIT of a CH field"),
        (" SORT FIELDS=(1,2,CH,A)\n OUTREC FIELDS=(3,5,ZD,EDIT=(TT.TT.T))\n", "one decimal point"),
        (" SORT FIELDS=(1,2,CH,A)\n OUTREC FIELDS=(3,5,ZD,EDIT=(TTT,TT))\n", "only a pattern of T"),
        (
            " SORT FIELDS=(1,2,CH,A)\n OUTREC FIELDS=(3,5,ZD,EDIT=(TTT),LENGTH=9)\n",
            "a field of LENGTH=9 .a symbol or p,m.",
        ),
    ],
)
def test_the_edit_forms_the_model_does_not_cover_are_refused_by_name(sysin, why):
    with pytest.raises(D.Refused, match=why):
        D.parse(sysin)


def test_an_edit_field_outside_the_record_is_refused():
    with pytest.raises(D.Refused, match="outside the 28-byte record"):
        _lowered(SYSIN, SYMNAMES.replace("BAL,18,11", "BAL,25,11"))


E2E = pytest.mark.skipif(
    os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"), reason="needs EQUIVALENCE_E2E=1 and Docker"
)


@pytest.mark.slow(reason="javac of the batch runtime and a GnuCOBOL container per step")
@E2E
def test_the_edited_record_is_the_documented_bytes_in_the_oracle_and_the_port(tmp_path):
    _need_java()
    src = _lowered()
    data = b"".join(REC)
    cob = tmp_path / "cobol"
    cob.mkdir()
    (cob / "SORTIN").write_bytes(data)
    _cobol(src, cob)
    expected = b"".join(WANT)
    assert (cob / "SORTOUT").read_bytes() == expected
    (tmp_path / "port").mkdir()
    assert _java_step(src, tmp_path / "port", {"SORTIN": data}, "SORTOUT") == expected


def test_an_inrec_edit_is_lowered_before_the_sort():
    src = _lowered(" SORT FIELDS=(1,6,CH,A)\n INREC FIELDS=(7,5,ZD,EDIT=(TT.TTT))\n", "", 12)
    assert "BUILD-IN." in src and "MOVE W-REC(7:5) TO E1-X" in src and "MOVE '.' TO W-IN(3:1)" in src
