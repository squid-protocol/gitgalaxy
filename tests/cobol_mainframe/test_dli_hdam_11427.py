"""HDAM, an LCHILD to an absent DBD and a case-stated PSB in the DL/I harness (#11427, register I9).

The shapes are those of the HKEP level app (an HDAM database with no sequence fields walked by unqualified GN, a second
HDAM database whose root has an LCHILD to a DBD the app does not ship), written here as our own fixtures.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import equivalence_ims as ei  # noqa: E402
import test_det_dli as tdd  # noqa: E402

KEYLESS = """\
         DBD    NAME=LVLDBD,ACCESS=(HDAM,VSAM)
         SEGM   NAME=KEEP,BYTES=8
         SEGM   NAME=WALL,BYTES=8,PARENT=KEEP
         SEGM   NAME=GATE,BYTES=8,PARENT=WALL
         DBDGEN
         FINISH
         END
"""
KEYED = """\
         DBD    NAME=KDB,ACCESS=(HDAM,VSAM)
         SEGM   NAME=KEEP,BYTES=8
         FIELD  NAME=(KEEPKEY,SEQ,U),BYTES=8,START=1,TYPE=C
         LCHILD NAME=(ENTRY,ABSENTDB)
         SEGM   NAME=WALL,BYTES=8,PARENT=KEEP
         FIELD  NAME=(WALLKEY,SEQ,U),BYTES=8,START=1,TYPE=C
         DBDGEN
         FINISH
         END
"""
PSB = """\
         PCB    TYPE=DB,DBDNAME=LVLDBD,PROCOPT=G,KEYLEN=0
         SENSEG NAME=KEEP
         SENSEG NAME=WALL,PARENT=KEEP
         SENSEG NAME=GATE,PARENT=WALL
         PSBGEN PSBNAME=WALKPSB,LANG=COBOL
         END
"""


def test_an_hdam_dbd_with_no_sequence_field_is_read():
    d = ei.dbd(KEYLESS, "k.dbd")
    assert [s["name"] for s in d["segments"]] == ["KEEP", "WALL", "GATE"]
    assert not any(f["seq"] for s in d["segments"] for f in s["fields"])


def test_phdam_is_read_too():
    assert ei.dbd(KEYLESS.replace("HDAM", "PHDAM"), "k.dbd")["segments"]


@pytest.mark.parametrize(
    "text, why",
    [
        (KEYLESS.replace("HDAM", "HIDAM"), "no sequence field"),
        (KEYLESS.replace("HDAM", "DEDB"), "ACCESS=DEDB"),
        (KEYED.replace("FIELD  NAME=(KEEPKEY,SEQ,U)", "FIELD  NAME=(KEEPKEY,SEQ,M)"), "non-unique sequence field"),
        (KEYED.replace("ABSENTDB)", "ABSENTDB),POINTER=SNGL,PAIR=P"), "not a primary index"),
    ],
)  # fmt: skip
def test_what_is_still_not_modelled_is_refused_by_name(text, why):
    with pytest.raises(ei.Unsupported, match=re.escape(why)):
        ei.dbd(text, "k.dbd")


def test_an_lchild_to_a_dbd_the_case_does_not_ship_is_tolerated(tmp_path):
    (tmp_path / "k.dbd").write_text(KEYED)
    case = {"ims": {"dbd": ["k.dbd"], "psb": "p.psb"}}
    assert ei.dbd_definitions(case, tmp_path)["KDB"]["lchild"] == ["ABSENTDB"]


def test_an_lchild_to_a_dbd_the_case_ships_is_a_logical_relationship(tmp_path):
    (tmp_path / "k.dbd").write_text(KEYED)
    (tmp_path / "a.dbd").write_text(KEYLESS.replace("LVLDBD", "ABSENTDB"))
    case = {"ims": {"dbd": ["k.dbd", "a.dbd"], "psb": "p.psb"}}
    with pytest.raises(ei.Unsupported, match="logical relationship"):
        ei.dbd_definitions(case, tmp_path)


def test_a_case_may_state_the_psb_the_app_does_not_ship(tmp_path):
    (tmp_path / "k.dbd").write_text(KEYLESS)
    case = {"ims": {"dbd": ["k.dbd"], "psb_source": PSB}}
    dbds, pcbs = ei.definitions(case, tmp_path)
    assert [(p["dbd"], p["procopt"], p["keylen"]) for p in pcbs] == [("LVLDBD", "G", 0)]
    dbd_cfg, _ = ei.config(dbds, pcbs)
    assert "FIELD" not in dbd_cfg


def test_the_stub_and_the_java_runtime_both_name_the_keyless_write_refusal():
    c = (ROOT / "tests/equivalence/ims/ggdli.c").read_text()
    j = (ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt/dli/DetDli.java").read_text()
    msg = "of a segment with no sequence field (twin order is the load order: read-only)"
    assert msg in c and msg in j


WALK = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DLIWALK.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  F-GN                  PIC X(4) VALUE 'GN  '.
       01  W-IO                  PIC X(8).
       01  W-N                   PIC 99 VALUE 0.
       LINKAGE SECTION.
       01  PCB1.
           05 P1-DBD             PIC X(8).
           05 P1-LEVEL           PIC XX.
           05 P1-STATUS          PIC XX.
           05 P1-REST            PIC X(26).
       PROCEDURE DIVISION.
       MAIN.
           ENTRY 'DLITCBL' USING PCB1.
           PERFORM 3 TIMES
               PERFORM STEP
           END-PERFORM
           PERFORM STEP UNTIL P1-STATUS NOT = '  '
           DISPLAY 'COUNT ' W-N ' LAST [' P1-STATUS ']'
           CALL 'CBLTDLI' USING F-GN PCB1 W-IO
           DISPLAY 'RESTART [' P1-STATUS '] ' W-IO
           GOBACK.
       STEP.
           CALL 'CBLTDLI' USING F-GN PCB1 W-IO
           IF P1-STATUS = '  '
              ADD 1 TO W-N
              DISPLAY P1-LEVEL ' ' W-IO
           END-IF.
"""


LINEAR = [("KEEP", b"KEEP-ONE"), ("WALL", b"WALL-ONE"), ("GATE", b"GATE-ONE")]
# a GN that goes back up a level answers GA (register I1), so HKEPWALK's loop, which runs while the status is blank,
# stops at the first such move
CLIMBING = [*LINEAR, ("WALL", b"WALL-TWO"), ("KEEP", b"KEEP-TWO")]


@tdd.E2E
@pytest.mark.parametrize(
    "segments, last, count",
    [(LINEAR, "GB", "03"), (CLIMBING, "GA", "03")],
)  # fmt: skip
def test_an_hdam_walk_with_no_sequence_field_answers_the_same_on_both_runtimes(
    tmp_path, monkeypatch, segments, last, count
):
    fx = tmp_path / "fx"
    fx.mkdir()
    (fx / "LVLDBD.dbd").write_text(KEYLESS)
    (fx / "LVLPSB.psb").write_text(PSB)
    (fx / "DLIWALK.cbl").write_text(WALK)
    monkeypatch.setattr(tdd, "FIXTURE", fx)
    seed = b"".join(tdd._segment(n, d) for n, d in segments)
    cobol_out, cobol_db = tdd._cobol_side(tmp_path / "c", seed, "DLIWALK")
    java_out, java_db = tdd._java_side(tmp_path / "j", seed, "DLIWALK")
    assert tdd._lines(cobol_out) == tdd._lines(java_out)
    assert cobol_db == java_db == seed
    lines = tdd._lines(cobol_out)
    assert lines[:3] == ["01 KEEP-ONE", "02 WALL-ONE", "03 GATE-ONE"]
    assert f"COUNT {count} LAST [{last}]" in lines
