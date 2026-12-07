"""DFSORT INREC FIELDS / BUILD (det/dfsort.py, #4890): each record the INCLUDE / OMIT kept is rebuilt from input fields,
nX / nZ fills and constants BEFORE the sort, so the sort keys, SUM FIELDS and OUTREC name positions of the rebuilt
record. The expected bytes of the hand cases are written from the documented processing order (IBM z/OS DFSORT
Application Programming Guide, SC23-6878: INCLUDE / OMIT, INREC, SORT, SUM, OUTREC; "INREC control statement"), not taken
from either engine; the oracle (GnuCOBOL, EQUIVALENCE_E2E=1 and Docker) and the det port must then give those bytes.
INREC beyond the OUTREC item subset (format conversions, IFTHEN, OVERLAY, PARSE, FIND), an INREC on a MERGE and a field
outside the record are refused by name."""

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

# name 1-3, code 4-6, amount 7-10
TXT = [b"AAA3000001", b"BBB1000002", b"CCC2000003", b"DDD1000004"]


def _pd(v: int, n: int = 3) -> bytes:
    return bytes.fromhex(f"{abs(v):0{2 * n - 1}d}{'D' if v < 0 else 'C'}")


PK = [b"B   " + _pd(5), b"A   " + _pd(10), b"B   " + _pd(7)]  # key 1-4, packed 5-7
ZD = [b"x1010", b"x2002", b"x3100", b"x4002"]  # tag 1-2, number 3-5

# case: (input, record length, SYSIN, expected output). Every sort has EQUALS: equal keys keep their input order.
HAND = {
    # the code moves ahead of the name; the sort key 1-3 is the code of the REBUILT record (r2 before r4: equal, input order)
    "reorder": (
        TXT,
        10,
        " OPTION EQUALS\n SORT FIELDS=(1,3,CH,A)\n INREC FIELDS=(4,3,1,3,7,4)\n",
        [b"100BBB0002", b"100DDD0004", b"200CCC0003", b"300AAA0001"],
    ),
    # a constant, blanks and a binary zero in the rebuilt record, sorted descending on its first three bytes
    "fills": (
        TXT,
        10,
        " OPTION EQUALS\n SORT FIELDS=(1,3,CH,D)\n INREC BUILD=(4,3,C'-',1,3,2X,7,4,1Z)\n",
        [b"300-AAA  0001\x00", b"200-CCC  0003\x00", b"100-BBB  0002\x00", b"100-DDD  0004\x00"],
    ),
    # INCLUDE names INPUT positions (it runs before INREC): CCC (code 200) goes; the key 5-7 is the code of the rebuilt record
    "include_first": (
        TXT,
        10,
        " OPTION EQUALS\n SORT FIELDS=(5,3,CH,A)\n INCLUDE COND=(4,3,CH,NE,C'200')\n INREC FIELDS=(7,4,4,3)\n",
        [b"0002100", b"0004100", b"0001300"],
    ),
    # OUTREC runs after the sort and names positions of the INREC record (code 1-3, name 4-6)
    "inrec_outrec": (
        TXT,
        10,
        " OPTION EQUALS\n SORT FIELDS=(1,3,CH,A)\n INREC FIELDS=(4,3,1,3)\n OUTREC FIELDS=(4,3,C'/',1,3)\n",
        [b"BBB/100", b"DDD/100", b"CCC/200", b"AAA/300"],
    ),
    # SUM names positions of the INREC record: the packed amount moved to 1-3, the key to 4-7; B's 5 + 7 = 12
    "inrec_sum": (
        PK,
        7,
        " OPTION EQUALS\n SORT FIELDS=(4,4,CH,A)\n SUM FIELDS=(1,3,PD)\n INREC FIELDS=(5,3,1,4)\n",
        [_pd(10) + b"A   ", _pd(12) + b"B   "],
    ),
    # a ZD key of the rebuilt record is ordered by value (002 < 010 < 100), equal keys in input order
    "zd_key": (
        ZD,
        5,
        " OPTION EQUALS\n SORT FIELDS=(1,3,ZD,A)\n INREC FIELDS=(3,3,1,2)\n",
        [b"002x2", b"002x4", b"010x1", b"100x3"],
    ),
    # COPY: no sort, the records in input order, rebuilt
    "copy": (TXT, 10, " SORT FIELDS=COPY\n INREC FIELDS=(7,4,1,3)\n", [b"0001AAA", b"0002BBB", b"0003CCC", b"0004DDD"]),
    # no INREC beside a plain sort: unchanged output (the new paths do not touch it)
    "no_inrec": (TXT, 10, " OPTION EQUALS\n SORT FIELDS=(4,3,CH,A)\n", [TXT[1], TXT[3], TXT[2], TXT[0]]),
}


def _lowered(sysin: str, reclen: int = 10) -> str:
    return D.cobol_program(D.parse(sysin), reclen, ["SORTIN"])


def test_inrec_is_parsed_into_the_model_beside_outrec():
    c = D.parse(" SORT FIELDS=(1,3,CH,A)\n INREC FIELDS=(4,3,C'-',2X)\n OUTREC BUILD=(1,3)\n")
    assert c.inrec == (D.Field(4, 3, "CH"), D.Const("C", "-"), D.Fill(2, False))
    assert c.outrec == (D.Field(1, 3, "CH"),)
    assert c.rebuilt and c.built_len(10) == 3
    assert D.parse(" SORT FIELDS=(1,3,CH,A)\n INREC FIELDS=(4,3,C'-',2X)\n").built_len(10) == 6
    assert not D.parse(" SORT FIELDS=(1,3,CH,A)\n").rebuilt
    assert D.parse(" SORT FIELDS=(1,3,CH,A)\n").built_len(10) == 10
    assert D.parse(" SORT FIELDS=(1,3,CH,A)\n INREC FIELDS=(NM,CD)\n", "NM,1,3\nCD,4,3\n").inrec == (
        D.Field(1, 3, "CH"),
        D.Field(4, 3, "CH"),
    )


@pytest.mark.parametrize(
    ("sysin", "why"),
    [
        (" SORT FIELDS=(1,2,CH,A)\n INREC FIELDS=(1,2,ZD)\n", "INREC a ZD field"),
        (" SORT FIELDS=(1,2,CH,A)\n INREC FIELDS=(1,2,PD)\n", "INREC a PD field"),
        (" SORT FIELDS=(1,2,CH,A)\n INREC FIELDS=(2:1,2)\n", "INREC position 2: with the next free byte at 1"),
        (" SORT FIELDS=(1,2,CH,A)\n INREC FIELDS=(1,2,C'')\n", "INREC constant C'' .only non-empty"),
        (" SORT FIELDS=(1,2,CH,A)\n INREC FIELDS=(1,2),OVERLAY=(3:C'A')\n", "INREC operands OVERLAY"),
        (" SORT FIELDS=(1,2,CH,A)\n INREC IFTHEN=(WHEN=INIT,BUILD=(1,2))\n", "INREC operands IFTHEN"),
        (" SORT FIELDS=(1,2,CH,A)\n INREC PARSE=(%01=(FIXLEN=2))\n", "INREC operands PARSE"),
        (" SORT FIELDS=(1,2,CH,A)\n INREC\n", "INREC operands without FIELDS"),
        (" SORT FIELDS=(1,2,CH,A)\n INREC FIELDS=(1,2)\n INREC FIELDS=(1,2)\n", "a second INREC statement"),
        (" SORT FIELDS=(1,2,CH,A)\n INREC FIELDS=1,2\n", "INREC operands 2"),
    ],
)
def test_the_inrec_forms_the_model_does_not_cover_are_refused_by_name(sysin, why):
    with pytest.raises(D.Refused, match=why):
        D.parse(sysin)


@pytest.mark.parametrize(
    ("sysin", "why"),
    [
        (" MERGE FIELDS=(1,3,CH,A),EQUALS\n INREC FIELDS=(1,3)\n", "INREC with MERGE"),
        (" SORT FIELDS=(1,3,CH,A)\n INREC FIELDS=(9,3)\n", "INREC a field at 9 of 3 bytes, outside the 10-byte record"),
        # OUTREC names INREC positions: the INREC record is 3 bytes, so 4,3 is outside it
        (
            " SORT FIELDS=(1,3,CH,A)\n INREC FIELDS=(4,3)\n OUTREC FIELDS=(4,3)\n",
            "OUTREC a field at 4 of 3 bytes, outside the 3-byte",
        ),
        # a key of the INREC record: 5-7 is outside its 3 bytes
        (" SORT FIELDS=(5,3,CH,A)\n INREC FIELDS=(4,3)\n", "outside the 3-byte record"),
        (" OPTION EQUALS\n SORT FIELDS=(1,3,CH,A)\n INREC FIELDS=(4,3)\n SUM FIELDS=(1,3,PD)\n", "overlap a key"),
    ],
)
def test_the_lowering_refuses_what_the_rebuilt_record_cannot_hold(sysin, why):
    with pytest.raises(D.Refused, match=why):
        _lowered(sysin)


def test_the_lowered_program_sorts_the_rebuilt_record():
    src = _lowered(HAND["reorder"][2])
    assert "BUILD-IN." in src and "W-IN" in src
    assert "01  S-REC PIC X(10)." in src  # 3 + 3 + 4 bytes
    assert "MOVE W-REC(4:3) TO W-IN(1:3)" in src and "RELEASE S-REC FROM W-IN" in src
    assert "BUILD-IN" not in _lowered(HAND["no_inrec"][2])
    short = _lowered(HAND["inrec_outrec"][2])
    assert "BUILD-IN." in short and "BUILD-OUT." in short and "01  O-REC PIC X(7)." in short


# ----- the oracle and the port -----------------------------------------------------------------------------------

E2E = pytest.mark.skipif(
    os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"), reason="needs EQUIVALENCE_E2E=1 and Docker"
)


@pytest.mark.slow(reason="javac of the batch runtime and a GnuCOBOL container per step")
@E2E
@pytest.mark.parametrize("case", sorted(HAND))
def test_inrec_output_is_the_documented_bytes_in_the_oracle_and_the_port(case, tmp_path):
    _need_java()
    records, reclen, sysin, want = HAND[case]
    src = _lowered(sysin, reclen)
    data = b"".join(records)
    cob = tmp_path / "cobol"
    cob.mkdir()
    (cob / "SORTIN").write_bytes(data)
    _cobol(src, cob)
    expected = b"".join(want)
    assert (cob / "SORTOUT").read_bytes() == expected
    (tmp_path / "port").mkdir()
    assert _java_step(src, tmp_path / "port", {"SORTIN": data}, "SORTOUT") == expected
