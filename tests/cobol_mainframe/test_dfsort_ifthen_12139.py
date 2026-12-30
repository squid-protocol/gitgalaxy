"""#12139: BDLDUT3's two SORT steps. SRT020 `INREC IFTHEN=(WHEN=,OVERLAY=)` is lowered (det/dfsort.py), its output cut to
SORTOUT's fixed LRECL (register X96, ASSUMED); SRT030 (`INREC PARSE`, `OUTFIL OVERLAY / BUILD`) is the step IBM ends
with ICE222A. The parser, the refusals, the forge wiring, and the program run -- the det port's Java, and GnuCOBOL when
the e2e environment is on."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from test_det_programs import _cobol
from test_dfsort_4268 import _java_step

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.det import dfsort as D
from gitgalaxy.tools.cobol_to_java.java_target import load_target

# estate-crucible BDLDUT3 SRT020 and SRT030
FLAG = " SORT FIELDS=(1,10,CH,A)\n INREC IFTHEN=(WHEN=(35,1,CH,EQ,C'A'),OVERLAY=(36:C'ACTIVE'))\n"
PARSE = """ SORT FIELDS=COPY
 INREC PARSE=(%01=(ENDBEFR=C',',FIXLEN=10)),BUILD=(%01,11:C'X')
 OUTFIL FNAMES=OUT1,OVERLAY=(41:C'ZZ')
 OUTFIL FNAMES=OUT2,BUILD=(1,10,C' ',11,5)
"""
# the first clause a record meets applies; the second writes past the record's end; the third moves a field
TWO = (
    " SORT FIELDS=COPY\n INREC IFTHEN=(WHEN=(35,1,CH,EQ,C'A'),OVERLAY=(C'Y',42:C'END')),\n"
    "    IFTHEN=(WHEN=(35,1,CH,EQ,C'A',OR,35,1,CH,EQ,C'B'),\n"
    "      OVERLAY=(2:1,2,5X))\n"
)


def _record(key: str, flag: str) -> bytes:
    return (key.ljust(10) + "." * 24 + flag + "-" * 5).encode("ascii")


def _inputs() -> dict[str, bytes]:
    return {"SORTIN": b"".join(_record(k, f) for k, f in (("K3", "A"), ("K1", "B"), ("K2", "A"), ("K0", "C")))}


def _flagged(width: int) -> bytes:
    """SRT020 in key order; an active record takes 'ACTIVE' from byte 36, so its record is 41 bytes; `width`: the
    output's record length."""
    out = []
    for key, flag in (("K0", "C"), ("K1", "B"), ("K2", "A"), ("K3", "A")):
        r = _record(key, flag)
        out.append((r[:35] + b"ACTIVE" if flag == "A" else r + b" ")[:width])
    return b"".join(out)


def _two() -> bytes:
    out = []
    for key, flag in (("K3", "A"), ("K1", "B"), ("K2", "A"), ("K0", "C")):
        r = _record(key, flag) + b" " * 4
        if flag == "A":
            r = b"Y" + r[1:41] + b"END"
        elif flag == "B":
            r = r[:1] + key.encode() + b" " * 5 + r[8:]
        out.append(r)
    return b"".join(out)


def test_the_clauses_parse_in_order():
    ctl = D.parse(TWO)
    assert len(ctl.ifthen) == 2 and ctl.built_len(40) == 44 and ctl.rebuilt
    assert [at for at, _ in ctl.ifthen[0][1]] == [1, 42]
    assert ctl.ifthen[1][1] == ((2, D.Field(1, 2, "CH")), (4, D.Fill(5, False)))
    assert D.parse(FLAG).built_len(40) == 41


@pytest.mark.parametrize(
    "new, said",
    [
        ("IFTHEN=(WHEN=(35,1,CH,EQ,C'A'),BUILD=(1,10))", "only WHEN"),
        ("IFTHEN=(WHEN=INIT,OVERLAY=(36:C'Z'))", "only WHEN"),
        ("IFTHEN=(WHEN=(35,1,CH,EQ,C'A'),OVERLAY=(36:C'Z'),HIT=NEXT)", "only WHEN"),
        ("IFTHEN=(WHEN=(35,1,CH,EQ,C'A'),OVERLAY=(1:C'Z',20:1,5))", "writes over"),
        ("IFTHEN=(WHEN=(35,1,CH,EQ,C'A'),OVERLAY=(1:1,5,ZD))", "a conversion or edit"),
        ("IFTHEN=(WHEN=(35,1,CH,EQ,C'A'),OVERLAY=(1:C'Z')),BUILD=(1,10)", "operands IFTHEN"),
    ],
)
def test_another_ifthen_shape_is_refused_by_name(new, said):
    with pytest.raises(D.Refused, match=said):
        D.parse(f" SORT FIELDS=COPY\n INREC {new}\n")


def test_outrec_ifthen_and_an_overlaid_field_past_the_record_are_refused():
    with pytest.raises(D.Refused, match="OUTREC operands IFTHEN"):
        D.parse(FLAG.replace("INREC", "OUTREC"))
    with pytest.raises(D.Refused, match="outside the 40-byte record"):
        D.cobol_program(D.parse(FLAG.replace("C'ACTIVE'", "38,5")), 40, ["SORTIN"])


def test_outfil_lrecl_that_differs_from_the_record_ends_the_step():
    said = D.outfil_stop(PARSE, "", {"OUT1": 40, "OUT2": 40})
    assert said.startswith("ICE222A 42 byte fixed record length is not equal to 40 byte LRECL for OUT1")
    assert "16 byte" in D.outfil_stop(PARSE, "", {"OUT1": 42, "OUT2": 40})
    assert D.outfil_stop(PARSE, "", {"OUT1": 42, "OUT2": 16}) == ""
    assert D.outfil_stop(PARSE, "", {}) == ""


@pytest.mark.parametrize(
    "old, new",
    [
        ("SORT FIELDS=COPY", "SORT FIELDS=(1,2,CH,A)"),
        ("FIXLEN=10", "FIXLEN=10,PAIR=APOST"),
        (" INREC PARSE", " OUTREC PARSE"),
        ("OUTFIL FNAMES=OUT1,OVERLAY", "OUTFIL FNAMES=OUT1,INCLUDE=(1,1,CH,EQ,C'A'),OVERLAY"),
        (" SORT FIELDS=COPY\n", " SORT FIELDS=COPY\n OMIT COND=(1,1,CH,EQ,C'A')\n"),
    ],
)
def test_no_ice222a_is_claimed_for_a_card_it_does_not_read(old, new):
    assert old in PARSE
    cards = PARSE.replace(old, new)
    assert D.outfil_stop(cards, "", {"OUT1": 40, "OUT2": 40}) == ""
    with pytest.raises(D.Refused):
        D.parse(cards)


def _forge(cards: str, outputs: tuple[tuple[str, int], ...]) -> BatchForge:
    step = {"file": "jcl/UT3.jcl", "ordinal": 1, "proc_step": None}
    rows = [{**step, "dd": "SORTIN", "dsn": "APP.XREFIN", "disp": "SHR", "lrecl": 40, "recfm": "FB"}]
    rows += [
        {**step, "dd": dd, "dsn": f"APP.{dd}", "disp": "NEW", "lrecl": lrecl, "recfm": "FB"} for dd, lrecl in outputs
    ]
    rows += [{**step, "dd": "SYSIN", "kind": "INSTREAM"}]
    jobs = [{"file": step["file"], "job": "UT3", "steps": [{"step": "SRT", "ordinal": 1, "program": "SORT"}]}]
    jobs.append({"file": "jcl/APP.jcl", "job": "APPJOB", "steps": [{"step": "RUN", "ordinal": 1, "program": "POSTIT"}]})
    sections = {
        "job_steps": {"facts": jobs},
        "job_dds": {"facts": rows},
        "job_sysin": {"facts": [{**step, "dd": "SYSIN", "body": cards}]},
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _step(forge: BatchForge):
    return next(j for j in forge.jobs if j.job == "UT3").steps[0]


def test_srt020_is_lowered_and_cut_to_sortouts_lrecl():
    forge = _forge(FLAG, (("SORTOUT", 40),))
    st = _step(forge)
    assert forge._step_todo(st) is None, st.refused
    assert not st.ice043a and "01  O-REC PIC X(40)." in st.lowered and "01  W-IN PIC X(41)." in st.lowered
    assert "cuts the 41-byte records (ASSUMED, register X96)" in st.lowered_note


def test_srt030_ends_with_ice222a():
    forge = _forge(PARSE, (("OUT1", 40), ("OUT2", 40)))
    st = _step(forge)
    assert forge._step_todo(st) is None and not st.lowered and not st.refused
    assert st.ice043a.startswith("ICE222A 42 byte")


@pytest.mark.parametrize(
    "cards, lrecl, expected", [(FLAG, 40, _flagged(40)), (FLAG, None, _flagged(41)), (TWO, None, _two())]
)
def test_the_det_port_writes_the_records(tmp_path, cards, lrecl, expected):
    src = D.cobol_program(D.parse(cards), 40, ["SORTIN"], lrecl=lrecl)
    assert _java_step(src, tmp_path, _inputs(), "SORTOUT") == expected


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1", reason="needs the GnuCOBOL container")
@pytest.mark.parametrize(
    "cards, lrecl, expected", [(FLAG, 40, _flagged(40)), (FLAG, None, _flagged(41)), (TWO, None, _two())]
)
def test_gnucobol_writes_the_records(tmp_path, cards, lrecl, expected):
    for dd, body in _inputs().items():
        (tmp_path / dd).write_bytes(body)
    _cobol(D.cobol_program(D.parse(cards), 40, ["SORTIN"], lrecl=lrecl), tmp_path)
    assert (tmp_path / "SORTOUT").read_bytes() == expected
