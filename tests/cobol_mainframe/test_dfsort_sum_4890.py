"""DFSORT SUM FIELDS (det/dfsort.py, #4890): records of one sort key become one -- the first of the group, each
PD or ZD summary field holding the group's sum; FIELDS=NONE keeps only that first record. The expected bytes of
the hand cases are written from the documented semantics (IBM z/OS DFSORT Application Programming Guide, SC23-6878,
"SUM control statement": SUM FIELDS=(p,m,f,...) / FIELDS=NONE, the records of equal control fields combined, EQUALS
keeping input order), not taken from either engine; the oracle (GnuCOBOL, EQUIVALENCE_E2E=1 and Docker) and the det
port must then give those bytes. Every other SUM form (a format beyond PD and ZD, FORMAT on NONE, a MERGE or COPY,
a numeric key, an overlap, a field outside the record) is refused by name; a sum that overflows its field stops the
run with RETURN-CODE 16 and writes nothing past it (the text of what DFSORT writes then is not modelled).

#12139: without EQUALS IBM calls the record kept unpredictable, so two records of a group that differ in a byte reaching
the output outside the summary fields stop the run by name; and `ICETOOL` `COPY ... USING(xxxx)` is the DFSORT copy."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_det_programs import IMAGE, _cobol
from test_batch_sort_4268 import _forge
from test_dfsort_4268 import _java_step, _need_java

from gitgalaxy.tools.cobol_to_java.det import dfsort as D

RECLEN = 12


def _pd(v: int, n: int = 3, sign: str | None = None) -> bytes:
    """A packed decimal of n bytes (2n-1 digits); sign C / D by value unless given (F: unsigned)."""
    sign = sign or ("D" if v < 0 else "C")
    return bytes.fromhex(f"{abs(v):0{2 * n - 1}d}{sign}")


def _rec(key: str, a: int, tag: str, b: int, sign: str | None = None) -> bytes:
    """key 1-4 CH, a 5-7 PD, tag 8-9 CH, b 10-12 PD."""
    return key.encode().ljust(4) + _pd(a, sign=sign) + tag.encode().ljust(2) + _pd(b)


SUM_A = " OPTION EQUALS\n SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,3,PD)\n"
SUM_AB = " OPTION EQUALS\n SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,3,PD,10,3,PD)\n"
SUM_NONE = " OPTION EQUALS\n SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=NONE\n"
IN = [
    _rec("B", 5, "x1", 1),
    _rec("A", 10, "y1", 2),
    _rec("B", 7, "x2", -4),
    _rec("C", 1, "z1", 9),
    _rec("B", -2, "x3", 6),
]
# by key A, B, C; B's three records are one: the first (tag x1) with the sums 5+7-2 = 10 and 1-4+6 = 3
HAND = {
    "sum_a": (SUM_A, [_rec("A", 10, "y1", 2), _rec("B", 10, "x1", 1), _rec("C", 1, "z1", 9)]),
    "sum_ab": (SUM_AB, [_rec("A", 10, "y1", 2), _rec("B", 10, "x1", 3), _rec("C", 1, "z1", 9)]),
    "none": (SUM_NONE, [_rec("A", 10, "y1", 2), _rec("B", 5, "x1", 1), _rec("C", 1, "z1", 9)]),
    # a descending key; INCLUDE drops the tag-x2 record before the sort; OUTREC rebuilds after the sum
    "include_outrec": (
        (
            " OPTION EQUALS\n SORT FIELDS=(1,4,CH,D)\n INCLUDE COND=(8,2,CH,NE,C'x2')\n SUM FIELDS=(5,3,PD)\n"
            " OUTREC FIELDS=(1,4,5,3,C'|')\n"
        ),
        [_rec("C", 1, "z1", 9)[:7] + b"|", _rec("B", 3, "x1", 1)[:7] + b"|", _rec("A", 10, "y1", 2)[:7] + b"|"],
    ),
}


def _lowered(sysin: str) -> str:
    return D.cobol_program(D.parse(sysin), RECLEN, ["SORTIN"])


def test_sum_is_parsed_into_the_model():
    assert D.parse(SUM_NONE).sum_fields == ()
    assert D.parse(SUM_A).sum_fields == (D.Field(5, 3, "PD"),)
    assert D.parse(" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,3,10,3),FORMAT=PD\n").sum_fields == (
        D.Field(5, 3, "PD"),
        D.Field(10, 3, "PD"),
    )
    assert D.parse(" SORT FIELDS=(1,4,CH,A)\n").sum_fields is None
    syms = "AMT,5,3,PD\n"
    assert D.parse(" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(AMT)\n", syms).sum_fields == (D.Field(5, 3, "PD"),)


@pytest.mark.parametrize(
    ("sysin", "why"),
    [
        (" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,19,ZD)\n", "at most 18 digits"),
        (" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,3,BI)\n", "SUM FIELDS a BI field"),
        (" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,3)\n", r"SUM FIELDS a \(no format\) field"),
        (" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,10,PD)\n", "at most 18 digits"),
        (" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=NONE,FORMAT=PD\n", "SUM FIELDS=NONE with FORMAT"),
        (" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,3,PD),XSUM=(1,2)\n", "SUM operands XSUM"),
        (" SORT FIELDS=(1,4,CH,A)\n SUM\n", "SUM operands without FIELDS"),
        (" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=NONE\n SUM FIELDS=NONE\n", "a second SUM"),
        (" SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=5,3,PD\n", "SUM operands 3, PD"),
    ],
)
def test_the_sum_forms_the_model_does_not_cover_are_refused_by_name(sysin, why):
    with pytest.raises(D.Refused, match=why):
        D.parse(sysin)


@pytest.mark.parametrize(
    ("sysin", "why"),
    [
        (" MERGE FIELDS=(1,4,CH,A),EQUALS\n SUM FIELDS=NONE\n", "SUM with MERGE"),
        (" OPTION EQUALS\n SORT FIELDS=COPY\n SUM FIELDS=NONE\n", "SUM with FIELDS=COPY"),
        (" OPTION EQUALS\n SORT FIELDS=(5,3,PD,A)\n SUM FIELDS=NONE\n", "SUM on a ZD or PD key"),
        (" OPTION EQUALS\n SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(3,3,PD)\n", "overlap a key"),
        (" OPTION EQUALS\n SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,3,PD,6,3,PD)\n", "overlap a summary field"),
        (" OPTION EQUALS\n SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(11,3,PD)\n", "outside the 12-byte record"),
    ],
)
def test_the_lowering_refuses_a_sum_it_cannot_state(sysin, why):
    with pytest.raises(D.Refused, match=why):
        _lowered(sysin)


def test_the_lowered_program_groups_on_the_key_bytes_and_stops_on_overflow():
    src = _lowered(SUM_AB)
    assert "W-REC(1:4) = W-ACC(1:4)" in src
    assert src.count("ON SIZE ERROR PERFORM SUM-OVERFLOW") == 2
    assert "MOVE 16 TO RETURN-CODE" in src and "WITH DUPLICATES IN ORDER" in src
    assert "ADD SUM" not in _lowered(SUM_NONE)


# ----- ZD sums and no EQUALS (#12139) ----------------------------------------------------------------------------

ZD_SORT = " SORT FIELDS=(1,4,CH,A)\n SUM FIELDS=(5,3,ZD)\n"


def _zd(key: str, amount: str, tag: str = "same") -> bytes:
    """key 1-4 CH, amount 5-7 ZD (a last byte J-R / } is negative, EBCDIC overpunch), tag 8-11 CH, pad to 12."""
    return f"{key:<4}{amount}{tag:<4} ".encode()


def test_a_zd_sum_without_equals_compares_the_other_bytes_and_writes_positive_sums_printable():
    src = _lowered(ZD_SORT)
    assert "WITH DUPLICATES IN ORDER" in src and "PERFORM SUM-UNDEFINED" in src
    assert "IF W-MANY = 'Y' AND ACC1 NOT < 0" in src
    assert "PERFORM SUM-UNDEFINED" not in _lowered(" OPTION EQUALS\n" + ZD_SORT)
    # bytes OUTREC drops cannot show which record was kept
    assert "PERFORM SUM-UNDEFINED" not in _lowered(ZD_SORT + " OUTREC FIELDS=(1,7,5X)\n")


# ----- ICETOOL COPY (#12139) -------------------------------------------------------------------------------------


def test_an_icetool_copy_is_the_dfsort_copy_it_names():
    ctl, source, target = D.parse_icetool(
        "* drop the X rows\n COPY FROM(INDD) TO(OUTDD) -\n   USING(CTL1)\n", {"CTL1CNTL": " OMIT COND=(5,1,CH,EQ,C'X')"}
    )
    assert (ctl.verb, source, target) == ("COPY", "INDD", "OUTDD")
    assert D.parse_icetool(" COPY FROM(A) TO(B)", {})[1:] == ("A", "B")


@pytest.mark.parametrize(
    ("toolin", "deck", "why"),
    [
        (" SORT FROM(A) TO(B) USING(CTL1)", "", "the ICETOOL operator SORT"),
        (" COPY FROM(A) TO(B,C)", "", "one output"),
        (" COPY FROM(A)", "", "one output"),
        (" COPY FROM(A) TO(B)\n COPY FROM(B) TO(C)", "", "2 ICETOOL operators"),
        (" COPY FROM(A) TO(B) USING(CTL1)", "", "without in-stream CTL1CNTL"),
        (" COPY FROM(A) TO(B) USING(CTL1)", " OUTREC FIELDS=(1,4)", "other than INCLUDE / OMIT"),
    ],
)
def test_other_icetool_statements_are_refused_by_name(toolin, deck, why):
    with pytest.raises(D.Refused, match=why):
        D.parse_icetool(toolin, {"CTL1CNTL": deck} if deck else {})


def test_the_forge_lowers_an_icetool_copy_and_takes_its_length_for_the_jobs_later_sort():
    dds = [
        {"dd": "INDD", "dsn": "APP.IN", "lrecl": 12, "recfm": "FB"},
        {"dd": "OUTDD", "dsn": "APP.COPY", "lrecl": 12, "recfm": "FB"},
    ]
    decks = {"TOOLIN": " COPY FROM(INDD) TO(OUTDD) USING(CTL1)\n", "CTL1CNTL": " OMIT COND=(5,1,CH,EQ,C'X')\n"}
    forge = _forge("ICETOOL", decks, dds)
    forge.sources()
    (step,) = [s for j in forge.jobs for s in j.steps if s.program == "ICETOOL"]
    assert step.lowered, forge._step_todo(step)
    assert forge._step_todo(step) is None
    assert [r for r, _ in forge.unchanged.values()] == [12]  # register X91: what the later sort may take


# ----- the oracle and the port -----------------------------------------------------------------------------------

E2E = pytest.mark.skipif(
    os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"), reason="needs EQUIVALENCE_E2E=1 and Docker"
)


@pytest.mark.slow(reason="javac of the batch runtime and a GnuCOBOL container per step")
@E2E
@pytest.mark.parametrize("case", sorted(HAND))
def test_sum_output_is_the_documented_bytes_in_the_oracle_and_the_port(case, tmp_path):
    _need_java()
    sysin, want = HAND[case]
    src = _lowered(sysin)
    data = b"".join(IN)
    cob = tmp_path / "cobol"
    cob.mkdir()
    (cob / "SORTIN").write_bytes(data)
    _cobol(src, cob)
    expected = b"".join(want)
    assert (cob / "SORTOUT").read_bytes() == expected
    (tmp_path / "port").mkdir()
    assert _java_step(src, tmp_path / "port", {"SORTIN": data}, "SORTOUT") == expected


ZD_IN = [_zd("B", "005"), _zd("A", "010"), _zd("B", "007"), _zd("C", "001"), _zd("B", "00K")]  # 00K = -2
ZD_OUT = [_zd("A", "010"), _zd("B", "010"), _zd("C", "001")]  # a lone record is untouched; 5+7-2 = 10, zone F


@pytest.mark.slow(reason="javac of the batch runtime and a GnuCOBOL container per step")
@E2E
@pytest.mark.parametrize("differ", [False, True])
def test_a_zd_sum_without_equals_in_the_oracle_and_the_port(differ, tmp_path):
    _need_java()
    src = _lowered(ZD_SORT)
    data = b"".join(ZD_IN) + (_zd("C", "001", "else") if differ else b"")
    cob = tmp_path / "cobol"
    cob.mkdir()
    (cob / "SORTIN").write_bytes(data)
    (tmp_path / "port").mkdir()
    if not differ:
        _cobol(src, cob)
        assert (cob / "SORTOUT").read_bytes() == b"".join(ZD_OUT)
        assert _java_step(src, tmp_path / "port", {"SORTIN": data}, "SORTOUT") == b"".join(ZD_OUT)
        return
    with pytest.raises((AssertionError, subprocess.CalledProcessError)):
        _cobol(src, cob)
    try:
        got = _java_step(src, tmp_path / "port", {"SORTIN": data}, "SORTOUT")
    except (FileNotFoundError, subprocess.CalledProcessError):
        got = b""  # the port stopped before it wrote anything, or raised
    assert got != b"".join(ZD_OUT) and len(got) < len(b"".join(ZD_OUT))  # stopped at the group that differs


@pytest.mark.slow(reason="javac of the batch runtime and a GnuCOBOL container")
@E2E
def test_a_sum_that_overflows_its_field_stops_the_oracle_and_the_port_with_return_code_16(tmp_path):
    _need_java()
    src = _lowered(SUM_A)
    data = _rec("A", 99999, "a", 0) + _rec("A", 1, "b", 0)  # 5 digits: 100000 does not fit
    cob = tmp_path / "cobol"
    cob.mkdir()
    (cob / "SORTIN").write_bytes(data)
    (cob / "prog.cbl").write_text(src)
    run = subprocess.run(  # noqa: S603
        ["docker", "run", "--rm", "-v", f"{cob}:/w", "-w", "/w", IMAGE, "sh", "-c",  # noqa: S607
         "cobc -x -std=ibm -fsign=EBCDIC prog.cbl -o prog 2>&1 && ./prog; echo rc=$?"],
        capture_output=True, text=True, check=False)  # fmt: skip
    assert "rc=16" in run.stdout and "a sum does not fit its field" in run.stderr
    stopped = (cob / "SORTOUT").read_bytes() if (cob / "SORTOUT").exists() else b""
    (tmp_path / "port").mkdir()
    try:
        got = _java_step(src, tmp_path / "port", {"SORTIN": data}, "SORTOUT")
    except (FileNotFoundError, subprocess.CalledProcessError):
        got = b""  # the port stopped before it wrote anything, or raised: it did not finish the step
    assert got == stopped == b""  # nothing was written past the overflow
