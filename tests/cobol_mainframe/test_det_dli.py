"""#4893: IMS DL/I database calls (CALL 'CBLTDLI') on both runtimes -- the det translator (det/dli.py), the det runtime
(cobolrt/dli/DetDli.java) and the harness's COBOL-side model (tests/equivalence/ims/ggdli.c), register family I.

The level fixture (tests/equivalence/ims/fixture: LVLDBD, LVLPSB, DLILVL and expected.txt, written from IBM's
documentation before either runtime ran it) issues every modelled call and status code; with EQUIVALENCE_E2E=1 both
runtimes run it and each must print expected.txt and leave the same database."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import equivalence_ims as ei  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from javac_server import javac as javac_run  # noqa: E402 -- a javac that stays up: no JVM start a compile

FIXTURE = ROOT / "tests" / "equivalence" / "ims" / "fixture"
IMAGE = "gitgalaxy-gnucobol:3"
PKG = "p"  # test_det_programs.PKG: its _batch_package writes the batch package there


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


E2E = pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker") or _jdk() is None,
                         reason="needs EQUIVALENCE_E2E=1, Docker and a JDK 17 (JAVA_HOME / JDK_17)")  # fmt: skip


def _segment(name: str, data: bytes) -> bytes:
    return name.ljust(8).encode("ascii") + data


def _emp(no: str, name: str, sal: int) -> bytes:
    return f"{no}{name:<10}".encode("latin-1") + bytes.fromhex(f"{sal:05d}C") + b"   "


# the fixture's database: D100 (E001 with two skills, E002, project P1), D200 (E003 with one skill), D300
SEED = b"".join([
    _segment("DEPT", b"D100SALES           "), _segment("EMP", _emp("E001", "ALICE", 1000)),
    _segment("SKILL", b"S1COBOL "), _segment("SKILL", b"S2JAVA  "), _segment("EMP", _emp("E002", "BOB", 2000)),
    _segment("PROJ", b"P1ALPHA     "), _segment("DEPT", b"D200OPS             "),
    _segment("EMP", _emp("E003", "CAROL", 3000)), _segment("SKILL", b"S1DB2   "),
    _segment("DEPT", b"D300HR              "),
])  # fmt: skip


def _stage(dest: Path, seed: bytes = SEED, psb: str | None = None, large: bool = False) -> list[dict]:
    db = ei.dbd((FIXTURE / "LVLDBD.dbd").read_text(encoding="latin-1"), "LVLDBD.dbd")
    dbds = {db["name"]: db, "G": ei.dbd(GSAM_DBD.replace("(100)", "(8)"), "G.dbd")}  # G: only a GSAM PCB names it
    if large:
        dbds["G"]["large"] = True
    pcbs = ei.psb(psb or (FIXTURE / "LVLPSB.psb").read_text(encoding="latin-1"), "LVLPSB.psb", dbds)
    dbd_cfg, psb_cfg = ei.config(dbds, pcbs)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "dbd.cfg").write_text(dbd_cfg, encoding="ascii")
    (dest / "psb.cfg").write_text(psb_cfg, encoding="ascii")
    (dest / "seed.LVLDBD").write_bytes(seed)
    return pcbs


def _lines(text: str) -> list[str]:
    return [ln.rstrip() for ln in text.splitlines() if ln.strip()]


# ---- the harness's reading of DBD / PSB sources ------------------------------------------------------------------
def test_the_fixtures_dbd_and_psb_become_the_configuration_both_sides_read(tmp_path):
    pcbs = _stage(tmp_path)
    assert (tmp_path / "dbd.cfg").read_text().splitlines() == [
        "DBD LVLDBD", "SEGM LVLDBD DEPT 0 20", "SEGM LVLDBD EMP DEPT 20", "SEGM LVLDBD SKILL EMP 8",
        "SEGM LVLDBD PROJ DEPT 12", "FIELD LVLDBD DEPT DEPTNO 1 4 C S", "FIELD LVLDBD DEPT DNAME 5 16 C -",
        "FIELD LVLDBD EMP EMPNO 1 4 C S", "FIELD LVLDBD EMP ENAME 5 10 C -", "FIELD LVLDBD EMP SAL 15 3 P -",
        "FIELD LVLDBD SKILL SKCODE 1 2 C S", "FIELD LVLDBD PROJ PROJNO 1 2 X S",
    ]  # fmt: skip
    assert (tmp_path / "psb.cfg").read_text().splitlines() == ["PCB LVLDBD A 10", "PCB LVLDBD G 10"]
    assert [p["procopt"] for p in pcbs] == ["A", "G"]


DBD_HEAD = "         DBD     NAME=X,ACCESS=(HIDAM,VSAM)\n"
GSAM_DBD = "         DBD     NAME=G,ACCESS=(GSAM,BSAM)\nDSG001   DATASET DD1=IN,DD2=OUT,RECORD=(100),RECFM=F\n         DBDGEN\n"
SEGM = "         SEGM    NAME=R,PARENT=0,BYTES=10\n"
KEY = "         FIELD   NAME=(K,SEQ,U),START=1,BYTES=2,TYPE=C\n"


@pytest.mark.parametrize(
    "text, why",
    [
        (DBD_HEAD.replace("HIDAM", "DEDB") + SEGM + KEY, "ACCESS=DEDB"),
        (DBD_HEAD.replace("HIDAM,VSAM", "GSAM,BSAM") + SEGM + KEY, "a GSAM database needs one DATASET"),
        (GSAM_DBD.replace("RECFM=F", "RECFM=V"), "a GSAM database needs one DATASET"),
        (DBD_HEAD + SEGM.replace("BYTES=10", "BYTES=(10,4)") + KEY, "variable-length"),
        (DBD_HEAD + SEGM + KEY.replace("SEQ,U", "SEQ,M"), "non-unique sequence field"),
        (DBD_HEAD + SEGM, "no sequence field"),
        (DBD_HEAD.replace("HIDAM", "HDAM") + SEGM + KEY.replace("SEQ,U", "SEQ,M"), "non-unique sequence field"),
        (DBD_HEAD + SEGM + KEY + "         SEGM    NAME=C,PARENT=((R,),(L,PHYSICAL,LDB)),BYTES=4\n" + KEY,
         "logical relationship"),
    ],
)  # fmt: skip
def test_a_dbd_the_model_does_not_model_is_refused_by_name(text, why):
    with pytest.raises(ei.Unsupported, match=re.escape(why)):
        ei.dbd(text, "X.dbd")


PCB = "P1       PCB     TYPE=DB,DBDNAME=X,PROCOPT=A,KEYLEN=2\n         SENSEG  NAME=R,PARENT=0\n"
GEN = "         PSBGEN  LANG=COBOL,PSBNAME=P,CMPAT=NO\n"


@pytest.mark.parametrize(
    "text, why",
    [
        (PCB + GEN.replace("CMPAT=NO", "CMPAT=YES"), "CMPAT=YES"),
        ("IO       PCB     TYPE=TP,MODIFY=YES\n" + PCB + GEN, "TYPE=TP PCB"),
        ("G        PCB     TYPE=GSAM,DBDNAME=X,PROCOPT=LS\n" + GEN, "GSAM DBD X is not one of"),
        ("G        PCB     TYPE=GSAM,DBDNAME=G,PROCOPT=GO\n" + GEN, "reading a GSAM file is not"),
        (PCB.replace("KEYLEN=2", "KEYLEN=2,PROCSEQ=XIDX") + GEN, "PROCSEQ"),
        (PCB.replace("PROCOPT=A", "PROCOPT=AL") + GEN, "load mode with another option"),
        (PCB.replace("PROCOPT=A", "PROCOPT=L") + PCB.replace("P1", "P2") + GEN, "a load-mode PCB on X beside another PCB"),
        (PCB.replace("PARENT=0", "PARENT=0,PROCOPT=G") + GEN, "segment-level PROCOPT"),
        (PCB.replace("DBDNAME=X", "DBDNAME=Y") + GEN, "not one of the case's DBDs"),
    ],
)  # fmt: skip
def test_a_psb_the_model_does_not_model_is_refused_by_name(text, why):
    db = ei.dbd(DBD_HEAD + SEGM + KEY + "         SEGM    NAME=C,PARENT=R,BYTES=4\n" + KEY, "X.dbd")
    with pytest.raises(ei.Unsupported, match=re.escape(why)):
        ei.psb(text, "P.psb", {"X": db, "G": ei.dbd(GSAM_DBD, "G.dbd")})


@pytest.mark.parametrize("procopt", ["G", "GO", "GS", "GSP", "L", "A", "GOT"])
def test_a_reading_gsam_pcb_is_refused_for_want_of_its_rsa_10046(procopt):
    """#10046: a GSAM retrieval would put a record search argument in the mask's key feedback area; IBM states no byte
    layout for it, so no PROCOPT but LS (load mode) reaches the model."""
    db = ei.dbd(DBD_HEAD + SEGM + KEY + "         SEGM    NAME=C,PARENT=R,BYTES=4\n" + KEY, "X.dbd")
    text = f"G        PCB     TYPE=GSAM,DBDNAME=G,PROCOPT={procopt}\n" + GEN
    with pytest.raises(ei.Unsupported, match="reading a GSAM file is not"):
        ei.psb(text, "P.psb", {"X": db, "G": ei.dbd(GSAM_DBD, "G.dbd")})


def test_a_gsam_database_and_its_load_mode_pcb_become_a_gsam_line_and_a_record_comparison():
    """#5233: a GSAM DBD is its RECORD length; its LS PCB a `GSAM` line (no DBD / seed lines); its .out is records."""
    g = ei.dbd(GSAM_DBD, "G.dbd")
    assert g == {"name": "G", "gsam": 100, "segments": []}
    x = ei.dbd(DBD_HEAD + SEGM + KEY, "X.dbd")
    pcbs = ei.psb("G        PCB     TYPE=GSAM,DBDNAME=G,PROCOPT=LS\n" + PCB + GEN, "P.psb", {"X": x, "G": g})
    assert [(p["dbd"], p.get("gsam")) for p in pcbs] == [("G", 100), ("X", None)]
    dbd_cfg, psb_cfg = ei.config({"X": x, "G": g}, pcbs)
    assert "G" not in [ln.split()[1] for ln in dbd_cfg.splitlines() if ln.startswith("DBD ")]
    assert psb_cfg.splitlines() == ["GSAM G LS 100", "PCB X A 2"]
    case = {"ims": {"dbd": [], "psb": ""}}
    keep = ei.dbd_definitions
    try:
        ei.dbd_definitions = lambda c, corpus: {"G": g}
        a, b = bytes([65]) * 100, bytes([66]) * 100
        assert ei.diff_db(case, ROOT, "G", a + b, a + b) == {"records": 2, "equal": 2, "filler_differs": 0, "diffs": []}
        d = ei.diff_db(case, ROOT, "G", a + b, a)
        assert d["equal"] == 1 and d["diffs"] == [{"segment": 2, "cobol": b.hex(), "java": None}]
        assert ei.diff_db(case, ROOT, "G", a, b)["diffs"] == [{"segment": 1, "cobol": a.hex(), "java": b.hex()}]
        with pytest.raises(ei.Unsupported, match="whole number"):
            ei.diff_db(case, ROOT, "G", a[:5], a)
    finally:
        ei.dbd_definitions = keep


def _gsam_case(tmp_path: Path, gsam: dict) -> dict:
    """A case with GSAM DBDs G and H and a HIDAM DBD X, `gsam` as its `ims.gsam`."""
    for name, text in (("G", GSAM_DBD), ("H", GSAM_DBD.replace("NAME=G,", "NAME=H,")), ("X", DBD_HEAD + SEGM + KEY)):
        (tmp_path / f"{name}.dbd").write_text(text, encoding="latin-1")
    return {"ims": {"dbd": ["G.dbd", "H.dbd", "X.dbd"], "gsam": gsam}}


@pytest.mark.parametrize(
    "gsam, lines",
    [
        ({}, ["GSAM G LS 100", "GSAM H LS 100"]),
        ({"G": {"dsntype": "BASIC"}}, ["GSAM G LS 100", "GSAM H LS 100"]),
        ({"G": {"dsntype": "LARGE"}}, ["GSAM G LS 100 LARGE", "GSAM H LS 100"]),
        ({"G": {"dsntype": "BASIC"}, "H": {"dsntype": "LARGE"}}, ["GSAM G LS 100", "GSAM H LS 100 LARGE"]),
    ],
)
def test_a_case_states_a_gsam_data_set_format(tmp_path, gsam, lines):
    """#10046: `ims.gsam.<DBD>.dsntype` reaches the PCB's psb.cfg line; an entry with no copybook compares bytes."""
    case = _gsam_case(tmp_path, gsam)
    dbds = ei.dbd_definitions(case, tmp_path)
    text = "".join(f"{n}        PCB     TYPE=GSAM,DBDNAME={n},PROCOPT=LS\n" for n in "GH") + GEN
    assert ei.config(dbds, ei.psb(text, "P.psb", dbds))[1].splitlines() == lines
    record = bytes([65]) * 100
    assert ei.diff_db(case, tmp_path, "G", record, record)["equal"] == 1


@pytest.mark.parametrize(
    "gsam, why",
    [
        ({"G": {"dsntype": "EXTPREF"}}, "dsntype EXTPREF (only BASIC and LARGE"),
        ({"G": {"dsntype": "large"}}, "dsntype large (only BASIC and LARGE"),
        ({"X": {"dsntype": "LARGE"}}, "ims.gsam.X: a dsntype on what is not"),
        ({"Y": {"dsntype": "BASIC"}}, "ims.gsam.Y: a dsntype on what is not"),
    ],
)
def test_a_gsam_data_set_format_the_model_does_not_take_is_refused(tmp_path, gsam, why):
    with pytest.raises(ei.Unsupported, match=re.escape(why)):
        ei.dbd_definitions(_gsam_case(tmp_path, gsam), tmp_path)


def test_a_pcb_not_sensitive_to_every_segment_is_refused():
    db = ei.dbd(DBD_HEAD + SEGM + KEY + "         SEGM    NAME=C,PARENT=R,BYTES=4\n" + KEY, "X.dbd")
    with pytest.raises(ei.Unsupported, match="partial sensitivity"):
        ei.psb(PCB + GEN, "P.psb", {"X": db})


def test_entry_using_reads_the_dlitcbl_entry_only():
    src = "\n".join(" " * 7 + ln for ln in ["PROCEDURE DIVISION USING A B.", "MAIN.",
                                            "    ENTRY 'DLITCBL' USING BY REFERENCE A", "        B.", "    GOBACK."])  # fmt: skip
    assert ei.entry_using(src) == ["A", "B"]
    assert ei.entry_using(src.replace("DLITCBL", "OTHER")) is None


def _unload(segments: list[tuple[str, bytes, int]], counts: dict[str, int]) -> bytes:
    """An HD unload as CardDemo's is laid out (register I6): header, segment records, trailer with counts."""

    def rec(level: int, name: str, body: bytes, length: int) -> bytes:
        head = bytes(4) + bytes([level, 0x80]) + b"\x00\x23" + length.to_bytes(2, "big") + name.ljust(8).encode("cp037")
        r = head + bytes(21) + body + b"\x00"
        return len(r).to_bytes(2, "big") + r[2:]

    trailer = bytearray(b"\x00\x00\x00\x00\x00\x98\x00\x50")
    for name, n in counts.items():
        trailer += name.ljust(8).encode("cp037") + bytes(24) + n.to_bytes(4, "big")
    trailer[0:2] = len(trailer).to_bytes(2, "big")
    header = bytearray(b"\x00\x18\x00\x00\x00\x80\x00\x50") + bytes(16)
    return bytes(header) + b"".join(rec(lv, n, b, len(b)) for n, b, lv in segments) + bytes(trailer)


def test_an_hd_unload_is_read_and_checked_against_its_trailer(tmp_path):
    f = tmp_path / "db.dat"
    root, child = "D1".encode("cp037") + b"\x00\x1c", "AB".encode("cp037")
    f.write_bytes(_unload([("ROOT", root, 1), ("KID", child, 2), ("KID", child, 2)], {"ROOT": 1, "KID": 2}))
    assert ei.unload(f) == [("ROOT", root), ("KID", child), ("KID", child)]
    f.write_bytes(_unload([("ROOT", root, 1), ("KID", child, 2)], {"ROOT": 1, "KID": 2}))
    with pytest.raises(ei.Unsupported, match="1 KID segments read, the trailer counts 2"):
        ei.unload(f)
    f.write_bytes(b"\x00\x05abc")
    with pytest.raises(ei.Unsupported, match="not an HD unload"):
        ei.unload(f)


def test_an_ebcdic_segment_is_laid_out_into_the_data_page():
    layout = [{"offset": 0, "bytes": 3, "usage": None}, {"offset": 3, "bytes": 2, "usage": "COMP-3"},
              {"offset": 5, "bytes": 2, "usage": "BINARY"}]  # fmt: skip
    data = "A{1".encode("cp037") + b"\x12\x3c" + b"\x00\x40"
    assert ei.from_ebcdic(data, layout, "latin-1") == b"A{1\x12\x3c\x00\x40"


def test_diff_db_pairs_segments_and_names_the_ones_that_differ():
    case = {"ims": {"dbd": [], "psb": ""}}
    ei_definitions = ei.dbd_definitions
    try:
        ei.dbd_definitions = lambda c, corpus: {
            "X": {"segments": [{"name": "R", "bytes": 2}, {"name": "C", "bytes": 1}]}
        }
        same = _segment("R", b"r1") + _segment("C", b"c")
        assert ei.diff_db(case, ROOT, "X", same, same) == {"records": 2, "equal": 2, "filler_differs": 0, "diffs": []}
        d = ei.diff_db(case, ROOT, "X", same, _segment("R", b"r2") + _segment("C", b"c"))
        assert d["equal"] == 1 and d["diffs"] == [{"segment": 1, "name": "R", "cobol": "7231", "java": "7232"}]
        d = ei.diff_db(case, ROOT, "X", same, _segment("R", b"r1"))
        assert d["equal"] == 1 and d["diffs"] == [{"segment": 2, "cobol": "C", "java": None}]
    finally:
        ei.dbd_definitions = ei_definitions


# ---- the det translator ------------------------------------------------------------------------------------------
LINKAGE = ["LINKAGE SECTION.", "01  PCB1.", "    05 P-DBD PIC X(8).", "    05 P-REST PIC X(38).",
           "01  PCB2 PIC X(46)."]  # fmt: skip
WS = ["WORKING-STORAGE SECTION.", "01  FN PIC X(4) VALUE 'GU  '.", "01  CNT PIC S9(9) COMP VALUE 3.",
      "01  IOA PIC X(20).", "01  SSA PIC X(9) VALUE 'DEPT     '.", "01  SSAS.", "    05 SSA1 PIC X(9) OCCURS 2."]  # fmt: skip


def _program(proc: list[str], entry: str | None = "    ENTRY 'DLITCBL' USING PCB1 PCB2.", using: str = "") -> str:
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. DLIT.", "DATA DIVISION.", *WS, *LINKAGE,
             f"PROCEDURE DIVISION{using}.", "MAIN-PARA.", *([entry] if entry else []), *proc, "    GOBACK."]  # fmt: skip
    return "\n".join(" " * 7 + ln for ln in lines) + "\n"


def _translate(tmp_path: Path, src: str):
    pytest.importorskip("tree_sitter_language_pack")
    sys.path.insert(0, str(ROOT / "tests" / "cobol_mainframe"))
    import test_det_programs as tdp
    from gitgalaxy.tools.cobol_to_java.det import program as P

    (tmp_path / "DLIT.cbl").write_text(src)
    project = tmp_path / "project"
    tdp._batch_package(project / "src/main/java")
    return P.translate(tmp_path / "DLIT.cbl", [], "public class DlitService {\n}\n", PKG, None, project)


def test_ceetdli_is_the_same_detdli_call_as_cbltdli_at_the_entry_and_a_hole_in_a_bmp(tmp_path):
    """#5233: LE's CEETDLI takes CBLTDLI's USING list; in a BMP (entered USING its I/O PCB) it stays a hole by name."""
    r = _translate(
        tmp_path, _program(["    CALL 'CEETDLI' USING FN PCB1 IOA", "    CALL 'CEETDLI' USING FN PCB2 IOA SSA SSA1(2)"])
    )
    assert not r.stats["holes"], r.stats["holes"]
    assert len(re.findall(r"DetDli\.call\(", r.java)) == 2 and re.search(r"DetDli\.enter\(\w+, \w+\);", r.java)
    r = _translate(tmp_path, _program(["    CALL 'CEETDLI' USING FN PCB2 IOA"], entry=None, using=" USING PCB1 PCB2"))
    assert any("CEETDLI" in h for h in r.stats["holes"]), r.stats["holes"]


@pytest.mark.parametrize("using", ["", " USING PCB1 PCB2", " USING PCB2"])
def test_cbltdli_is_a_detdli_call_and_the_entry_binds_the_pcbs(tmp_path, using):
    """IMS enters the program at DLITCBL (with its own USING list) whatever PROCEDURE DIVISION USING says; every
    function, any number of SSAs; RETURN-CODE 0 after each call (I1)."""
    r = _translate(tmp_path, _program(["    CALL 'CBLTDLI' USING FN PCB1 IOA", "    CALL 'CBLTDLI' USING FN PCB2 IOA SSA SSA1(2)"],
                                      using=using))  # fmt: skip
    assert not r.stats["holes"], r.stats["holes"]
    java = r.java
    assert re.search(r"DetDli\.enter\(\w+, \w+\);", java)
    assert len(re.findall(r"DetDli\.call\(", java)) == 2
    assert re.search(r"DetDli\.call\(\w+, \w+, \w+, \w+, \w+\.at\(", java)
    assert java.count("BigDecimal.ZERO, false, CS);") >= 2
    assert "DetDli.leave();" in java
    assert "parmText" not in java  # no PARM written over the first PCB


@pytest.mark.parametrize(
    "proc, entry, why",
    [
        (["    CALL 'CBLTDLI' USING FN PCB1 IOA"], None, "a program IMS does not enter at ENTRY 'DLITCBL'"),
        (["    CALL 'CBLTDLI' USING CNT FN PCB1 IOA"], "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "parameter-count form"),
        (["    CALL 'CBLTDLI' USING FN IOA IOA"], "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "not one IMS passed"),
        (["    CALL 'CBLTDLI' USING FN PCB1"], "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "a call with no I/O area"),
        (["    CALL 'CBLTDLI' USING FN"], "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "up to 15 SSAs expected"),
        (["    CALL 'CBLTDLI' USING FN PCB1 IOA", "        " + "SSA " * 8, "        " + "SSA " * 8],
         "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "up to 15 SSAs expected"),
        (["    CALL 'CBLTDLI' USING FN PCB1 'X'"], "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "BY REFERENCE expected"),
        (["    CALL 'AIBTDLI' USING FN PCB1 IOA"], "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "through an AIB"),
        (["    CALL 'CEETDLI' USING FN IOA IOA"], "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "not one IMS passed"),
        (["    CALL 'CEETDLI' USING FN PCB1"], "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "a call with no I/O area"),
        (["    CALL 'CEETDLI' USING FN"], "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "up to 15 SSAs expected"),
        (["    CALL 'CEETDLI' USING FN PCB1 IOA", "        " + "SSA " * 8, "        " + "SSA " * 8],
         "    ENTRY 'DLITCBL' USING PCB1 PCB2.", "up to 15 SSAs expected"),
        (["    CALL 'CEETDLI' USING FN PCB1 IOA"], None, "a program IMS does not enter at ENTRY"),
    ],
)  # fmt: skip
def test_what_the_translator_does_not_model_is_a_hole_by_name(tmp_path, proc, entry, why):
    r = _translate(tmp_path, _program(proc, entry=entry))
    assert len(r.stats["holes"]) == 1 and why in r.stats["holes"][0], r.stats["holes"]


# ---- the level fixture on both runtimes (the first-time number: PR body) ----------------------------------------------
def _cobol_side(
    work: Path,
    seed: bytes = SEED,
    prog: str = "DLILVL",
    edit=None,
    psb: str | None = None,
    cobc_flags: str = "",
    large: bool = False,
    stated=None,
) -> tuple[str, bytes]:
    pcbs = _stage(work / "dli", seed, psb, large)
    if stated:
        stated(work / "dli")
    (work / "dliout").mkdir()
    src = work / "src"
    src.mkdir()
    text = (FIXTURE / f"{prog}.cbl").read_text()
    (src / f"{prog}.cbl").write_text(edit(text) if edit else text)
    shutil.copy(ei.STUB, src / "ggdli.c")
    (src / "EQDRIVER.cbl").write_text("\n".join(" " * 7 + ln for ln in ei.cobol_driver("DLITCBL", pcbs)) + "\n")
    script = (f"cobc -x -std=ibm -fsign=EBCDIC {cobc_flags} -o prog src/EQDRIVER.cbl src/{prog}.cbl src/ggdli.c && "
              "GGDLI_DIR=/w/dli GGDLI_OUT=/w/dliout ./prog")  # fmt: skip
    run = subprocess.run(["docker", "run", "--rm", "-v", f"{work}:/w", "-w", "/w", IMAGE, "sh", "-c", script],  # noqa: S607
                         capture_output=True, text=True, check=False)  # fmt: skip
    assert run.returncode == 0, run.stdout + run.stderr
    return run.stdout, (work / "dliout" / "LVLDBD.out").read_bytes()


def _java_side(
    work: Path,
    seed: bytes = SEED,
    prog: str = "DLILVL",
    edit=None,
    psb: str | None = None,
    large: bool = False,
    stated=None,
) -> tuple[str, bytes]:
    pytest.importorskip("tree_sitter_language_pack")
    sys.path.insert(0, str(ROOT / "tests" / "cobol_mainframe"))
    import test_det_programs as tdp
    from gitgalaxy.tools.cobol_to_java.det import program as P

    _stage(work / "dli", seed, psb, large)
    if stated:
        stated(work / "dli")
    (work / "dliout").mkdir()
    project = work / "project"
    tdp._batch_package(project / "src/main/java")
    cbl = work / f"{prog}.cbl"
    cbl.write_text(edit((FIXTURE / f"{prog}.cbl").read_text()) if edit else (FIXTURE / f"{prog}.cbl").read_text())
    r = P.translate(cbl, [], f"public class {prog.capitalize()}Service {{\n}}\n", PKG, None, project)
    assert not r.stats["holes"], r.stats["holes"]
    srcdir = work / "java"
    java = r.java.replace("import org.springframework.stereotype.Service;\n", "").replace("@Service\n", "")
    runtime = {k: v for k, v in P.runtime_files(PKG, batch=True).items()
               if not k.startswith(("cobolrt/cics/", "cobolrt/sql/"))}  # fmt: skip
    for rel, text in [(f"service/{r.service}.java", java), *runtime.items()]:
        (srcdir / PKG / rel).parent.mkdir(parents=True, exist_ok=True)
        (srcdir / PKG / rel).write_text(text)
    tdp._batch_package(srcdir)
    rec = srcdir / PKG / "entity/vsam/CobolRecords.java"
    rec.parent.mkdir(parents=True, exist_ok=True)
    rec.write_text(f"package {PKG}.entity.vsam;\npublic final class CobolRecords {{\n    public static java.nio.charset."
                   "Charset charset() {\n        return java.nio.charset.StandardCharsets.ISO_8859_1;\n    }\n}\n")  # fmt: skip
    b = f"{PKG}.batch"
    (srcdir / "Main.java").write_text(
        f"public class Main {{ public static void main(String[] a) {{ new {PKG}.service.{r.service}("
        f'new {b}.DatasetResolver("{work}"), new {b}.CobolFiles("", ""), new {b}.MainframeClock("", "UTC"))'
        ".runBatch(java.util.List.of(), null); } }\n"
    )
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes"),  # noqa: S603
                    *map(str, srcdir.rglob("*.java"))], check=True)  # fmt: skip
    run = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8",  # noqa: S603
                          f"-Dgitgalaxy.dli.dir={work / 'dli'}", f"-Dgitgalaxy.dli.out={work / 'dliout'}",
                          "-cp", str(work / "classes"), "Main"], capture_output=True, check=True)  # fmt: skip
    return run.stdout.decode("utf-8"), (work / "dliout" / "LVLDBD.out").read_bytes()


# #4893: the stub once read an SSA field its parser never set (stack garbage); pattern-filled locals make that certain
@E2E
def test_the_stub_reads_no_uninitialized_ssa_field(tmp_path):
    out, _ = _cobol_side(tmp_path, cobc_flags="-A -ftrivial-auto-var-init=pattern")
    assert _lines(out) == _lines((FIXTURE / "expected.txt").read_text(encoding="latin-1"))


@E2E
def test_the_level_fixture_prints_what_ibm_documents_on_both_runtimes(tmp_path):
    expected = _lines((FIXTURE / "expected.txt").read_text(encoding="latin-1"))
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol")
    java_out, java_db = _java_side(tmp_path / "java")
    assert _lines(cobol_out) == expected
    assert _lines(java_out) == expected
    assert cobol_db == java_db
    sizes = {"DEPT": 20, "EMP": 20, "SKILL": 8, "PROJ": 12}
    keys = [(n, d[:4].decode("latin-1").strip()) for n, d in ei.split(cobol_db, sizes)]
    assert keys == [("DEPT", "D100"), ("EMP", "E002"), ("EMP", "E005"), ("PROJ", "P1AL"), ("DEPT", "D150"),
                    ("DEPT", "D200"), ("EMP", "E003"), ("SKILL", "S1DB"), ("DEPT", "D300")]  # fmt: skip


# #5233: boolean SSAs, written from IBM's documentation (AND binds tighter than OR; * and & are AND, + and | are OR)
BOOL_EXPECTED = [
    "Q1 [  ] E001ALICE", "Q1 [  ] E003CAROL",  # a GU then a GN: ALICE | CAROL
    "Q2 [  ] E003CAROL",  # E003 + (E001 * BOB): AND first, so E003 alone matches (OR first would find nothing)
    "Q3 [  ] E002BOB",  # SAL > 1000 & SAL < 3000 on packed salaries
    "Q4 [  ] E003CAROL",  # (BOB & SAL > 5000) + E003
    "Q5 [AJ]",  # a character after a statement that is neither ) nor a boolean operator
    "Q6 [AK]",  # the second statement names a field the segment lacks
    "Q7 [GE]",  # E001 & E002: no segment satisfies both
]  # fmt: skip


@E2E
def test_boolean_ssas_answer_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLIBOOL")
    java_out, java_db = _java_side(tmp_path / "java", prog="DLIBOOL")
    assert _lines(cobol_out) == BOOL_EXPECTED
    assert _lines(java_out) == BOOL_EXPECTED
    assert cobol_db == java_db


@E2E
@pytest.mark.parametrize(
    "edit, why",
    [
        (lambda s: s.replace("VALUE '|'", "VALUE '#'"), "the independent AND operator (#)"),
        (lambda s: s.replace("COMP-3 VALUE 1000", "COMP-3 VALUE -1000"), "P-field qualification on operands"),
    ],
)  # fmt: skip
def test_what_a_boolean_ssa_still_leaves_out_is_refused_by_both_runtimes(tmp_path, edit, why):
    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", prog="DLIBOOL", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLIBOOL", edit=edit)
    assert why in (e.value.stderr or b"").decode("utf-8")


def _many_statements(first_ssa: int, in_q1: int):
    """DLIBOOL with Q1 widened to `in_q1` statements joined by OR (E001 first, E003 last, none between naming a
    segment), and its first GU led by `first_ssa` statements on the DEPT SSA (0: the unqualified SSA)."""
    stmt = "EMPNO    ="

    def edit(s: str) -> str:
        head, rest = s.split("       01  Q1.\n", 1)
        q1 = ["01  Q1.", "    05 FILLER PIC X(9) VALUE 'EMP     ('.",
              f"    05 FILLER PIC X(15) VALUE '{stmt}E001|'.",
              f"    05 FILLER PIC X({15 * (in_q1 - 2)}) VALUE ALL '{stmt}E999|'.",
              f"    05 FILLER PIC X(15) VALUE '{stmt}E003)'."]  # fmt: skip
        if first_ssa:
            q1 += ["01  QD.", "    05 FILLER PIC X(9) VALUE 'DEPT    ('.",
                   "    05 FILLER PIC X(15) VALUE 'DEPTNO   =D100)'."]  # fmt: skip
        out = head + "".join(f"       {ln}\n" for ln in q1) + "       01  Q2." + rest.split("       01  Q2.", 1)[1]
        return _swap("IOA S-DEPT Q1", "IOA QD Q1")(out) if first_ssa else out

    return edit


# #4893: IBM allows "a maximum of 1024 qualification statements on a call" (Application Programming, "Multiple
# qualification statements"). The GN after E001 finds E003 only if the last statement is read.
@E2E
@pytest.mark.parametrize("first_ssa, in_q1", [(0, 17), (0, 1024), (1, 1023)])
def test_a_call_with_up_to_1024_qualification_statements_answers_the_same_on_both_runtimes(tmp_path, first_ssa, in_q1):
    edit = _many_statements(first_ssa, in_q1)
    cobol_out, _ = _cobol_side(tmp_path / "cobol", prog="DLIBOOL", edit=edit)
    java_out, _ = _java_side(tmp_path / "java", prog="DLIBOOL", edit=edit)
    assert _lines(cobol_out) == _lines(java_out) == BOOL_EXPECTED


@E2E
@pytest.mark.parametrize("first_ssa, in_q1", [(0, 1025), (1, 1024)])  # the limit is the call's, not one SSA's
def test_more_than_1024_qualification_statements_are_refused_by_both_runtimes(tmp_path, first_ssa, in_q1):
    why = "more than 1024 qualification statements on a call"
    edit = _many_statements(first_ssa, in_q1)
    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", prog="DLIBOOL", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLIBOOL", edit=edit)
    assert why in (e.value.stderr or b"").decode("utf-8")


# #5233: command codes F, L and -, written from IBM's documentation (L takes the last twin of the type under its parent;
# F is the default start of a GU; both are ignored on an ISRT into a unique sequence field)
CMD_EXPECTED = [
    "Q01 [  ] D100SALES",  # GU DEPT*L: IBM disregards L at the root level (#4893), so the first root
    "Q02 [  ] D200OPS",  # GN DEPT after it: position is on D100, so the next DEPT
    "Q03 [  ] D100SALES", "Q04 [  ] D100SALES",  # DEPT*F and DEPT*-: the first root, as without a code
    "Q05 [  ] E002BOB",  # DEPT, EMP*L: the last EMP under the first DEPT
    "Q06 [  ] E003CAROL",  # DEPT*-(DEPTNO = D200), EMP*L: a null code before the qualification
    "Q07 [  ] E002BOB",  # EMP*FL: L decides
    "Q08 [  ] S2JAVA",  # DEPT, EMP, SKILL*L: the last SKILL under the first EMP
    "Q09 [  ] E004DAVE",  # ISRT EMP*F under D200: inserted in key order (F and L change nothing with a unique key)
    "Q10 [  ] E004DAVE",  # so the last EMP under D200 is now E004
    # P on a GU: parentage at the DEPT, so the GNPs walk everything under D100 (EMP E001, its skills, E002, the project)
    "Q11 [  ] E001ALICE", "Q12 [  ] S1COBOL", "Q13 [  ] S2JAVA",
    "Q14 [GA] E002BOB", "Q15 [GK] P1ALPHA", "Q16 [GE]",  # GA: up a level; GK: same level, another type; GE: D100 is done
    # P on the lowest SSA is the default: parentage at the EMP, so the GNPs stop after E001's two skills
    "Q17 [  ] E001ALICE", "Q18 [  ] S1COBOL", "Q19 [  ] S2JAVA", "Q20 [GE]",
    # P with a qualification: D200's dependents, including the E004 inserted by Q09
    "Q21 [  ] E003CAROL", "Q22 [  ] S1DB2", "Q23 [GA] E004DAVE", "Q24 [GE]",
    # C on a GU: the concatenated key names the segment (a dependent, a deeper one), parentage is the segment found
    "Q25 [  ] E002BOB", "Q26 [  ] S2JAVA", "Q27 [GE]",  # S2 is the last skill of E001, which has no dependents
    "Q28 [GE]", "Q29 [  ] E003CAROL",  # no such EMP under D100; an EMP under the second DEPT
    # D, a path call: DEPT, EMP and SKILL come back one after another (the first 4, 4 and 2 bytes of each); D on the last SSA adds nothing
    "Q30 [  ] D100/E001/S1",
    "Q31 [  ] E001/S2JA/",  # a GN of EMP*D, SKILL: the next skill, with its EMP in front
    "Q32 [  ] D100/E001/", "Q33 [  ] D100/    /",  # DEPT*D, EMP; DEPT*D alone
    "Q34 [  ] D200/E003/S1",  # a qualified DEPT with D
    # DEPT*DP, EMP (parentage the DEPT), then GNPs of EMP*D, SKILL: each skill under D100 with its EMP, then GE
    "Q35 [  ] D100/E001/", "Q36 [  ] E001/S1CO/", "Q37 [  ] E001/S2JA/", "Q38 [GE]     /    /",  # nothing found: the area is untouched (blank)
    "Q39 [  ] D100/E001/",  # GHU
    # Q (enqueue) changes nothing with one program: on an unqualified and a qualified SSA, a GN, a GNP that finds nothing,
    # a GHU, and beside L
    "Q40 [  ] D100SALES", "Q41 [  ] E003CAROL", "Q42 [  ] E004DAVE", "Q43 [GE]", "Q44 [  ] E003CAROL", "Q45 [  ] E002BOB",
    # U and V make the current position a qualification (U at its level, V at it and above): position E002 under D100, then
    # DEPT*U, EMP | DEPT*U, EMP(E002) | DEPT*V, EMP*V | DEPT, EMP*U | a GN DEPT*U, PROJ | DEPT*V | GNP EMP, SKILL | GNP
    # EMP*V, SKILL (the next skill of the same EMP) | DEPT*U, EMP(E003): E003 is under D200, not the position's D100
    "Q46 [  ] E001ALICE", "Q47 [  ] E002BOB", "Q48 [  ] E002BOB", "Q49 [  ] E002BOB", "Q50 [  ] P1ALPHA", "Q51 [  ] D100SALES",
    "Q52 [  ] E001ALICE", "Q53 [  ] S1COBOL", "Q54 [  ] S2JAVA", "Q55 [GE]",
    # N (no replace) beside D on a GHU, then REPL of the path: DEPT*DN, EMP: only the EMP is replaced (the DEPT name stays SALES)
    "Q56 [  ] D100/E001/", "Q57 [  ] D100/E001/", "Q58 [  ] E001XENIA", "Q59 [  ] D100SALES",
    # DEPT*D, EMP*DN: the DEPT is replaced and the EMP is not
    "Q60 [  ] D100/E001/", "Q61 [  ] D100/E001/", "Q62 [  ] D100ALPHA", "Q63 [  ] E001XENIA",
    # an N segment's sequence field is not compared (D999 in the DEPT's slice), the EMP is replaced
    "Q64 [  ] D100/E001/", "Q65 [  ] D999/E001/", "Q66 [  ] D100ALPHA", "Q67 [  ] E001NEWNM",
    # a changed sequence field in a replaced segment is DA, and nothing is replaced
    "Q68 [  ] D100/E001/", "Q69 [DA] D100/E999/", "Q70 [  ] E001NEWNM",
    # D on an ISRT before the last SSA, the path insert: DEPT*D, EMP inserts a new root and its child; the GU reads the child back
    "Q71 [  ] EMP", "Q72 [  ] E010ZED",
    # an existing D-coded DEPT is kept (its slice is not compared: its name, ALPHA since Q62, stays), the EMP is inserted under it; the same call again is II
    "Q73 [  ] EMP", "Q74 [  ] D100ALPHA", "Q75 [  ] E011ABEL", "Q76 [II] DEPT",
    # three levels, DEPT*D, EMP*D, SKILL; then a qualified DEPT without D (found by its SSA), EMP*D, SKILL; a qualified DEPT that is missing: GE
    "Q77 [  ] SKILL", "Q78 [  ] S9TEST", "Q79 [  ] SKILL", "Q80 [  ] E030CY", "Q81 [  ] S8X", "Q82 [GE]",
]  # fmt: skip


@E2E
def test_command_codes_answer_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD")
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD")
    assert _lines(cobol_out) == CMD_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED
    assert cobol_db == java_db
    keys = [
        (n, d[:4].decode("latin-1").strip())
        for n, d in ei.split(cobol_db, {"DEPT": 20, "EMP": 20, "SKILL": 8, "PROJ": 12})
    ]
    assert ("EMP", "E004") in keys and keys.index(("EMP", "E004")) == keys.index(("EMP", "E003")) + 2


# #4893: command code P on a GN / GHN, calls appended to DLICMD (so after Q82). Each step is (function, SSA names, area,
# paragraph, IBM's answer), written from IBM IMS 15.4 Application Programming APIs, "P command code" (p. 208), before
# either runtime ran it: "you can use the P command code in a GU, GN, or GNP call", and the parentage "remains in effect
# for subsequent GNP calls".
GN_P_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    # DEPT*P, EMP: parentage at the DEPT, so after E001's two skills the GNP still reaches E002
    ("GN", "C-DP S-EMP", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GA] E002BOB"),
    # beside a qualification: D200 is the parent, so an EMP is still inside it after a SKILL
    ("GN", "C-DQP S-EMP", "IOA", "SHOW1", "[  ] E003CAROL"),
    ("GNP", "S-SKL", "IOA", "SHOW1", "[  ] S1DB2"),
    ("GNP", "S-EMP", "IOA", "SHOW1", "[  ] E004DAVE"),
    # GHN, P between the root and the lowest level: parentage at E001, so S2 follows and E002 does not
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "C-EP S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # IBM's example shape, GN with *PD: a path call that sets parentage at the D-coded level
    ("GN", "C-DDP S-EMP", "IOP", "SHOWP", "[  ] D100/E002/"),
    ("GNP", "S-PROJ", "IOA", "SHOW1", "[  ] P1ALPHA"),
    # no PROJ is left: GB (what parentage that leaves is refused, below)
    ("GN", "C-DP S-PROJ", "IOA", "SHOW1", "[GB]"),
]
GN_P_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(GN_P_STEPS, 83)]


def _appended(steps, then: tuple[str, ...] = ()):
    """DLICMD with `steps` (and then the `then` statements) called after Q82."""
    lines = []
    for q, (fn, ssas, area, para, _) in enumerate(steps, 83):
        # a REPL sends back what the get-hold read, and an ISRT sends the area's own VALUE
        clear = [] if fn in ("REPL", "ISRT") else [f"MOVE SPACES TO {area}"]
        lines += [f"MOVE {q} TO W-Q", *clear, f"CALL 'CBLTDLI' USING F-{fn} PCB1 {area} {ssas}".rstrip(),
                  f"PERFORM {para}"]  # fmt: skip
    calls = "".join(f"           {ln}\n" for ln in [*lines, *then])

    def edit(s: str) -> str:
        s = _swap("       LINKAGE SECTION.", "       01  F-GHN PIC X(4) VALUE 'GHN '.\n       LINKAGE SECTION.")(s)
        return _swap("           GOBACK.\n", calls + "           GOBACK.\n")(s)

    return edit


def _gn_p(then: tuple[str, ...] = ()):
    return _appended(GN_P_STEPS, then)


@E2E
def test_command_code_p_on_a_gn_answers_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_gn_p())
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_gn_p())
    assert _lines(cobol_out) == CMD_EXPECTED + GN_P_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + GN_P_EXPECTED
    assert cobol_db == java_db


@E2E
def test_a_gnp_after_a_gn_with_p_that_found_nothing_is_refused_by_both_runtimes(tmp_path):
    edit = _gn_p(then=("CALL 'CBLTDLI' USING F-GNP PCB1 IOA",))
    why = "a GNP after a call that leaves parentage open"
    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in e.value.stderr.decode("utf-8")


# #4893: command code P on more than one SSA of a GU / GHU / GN / GHN. IBM IMS 15.4 Application Programming APIs, "P
# command code" (p. 208): "If you mistakenly use P in multiple levels of a call, IMS sets parentage at the lowest level of
# the call that includes P." Written from that text before either runtime ran it; each GNP answers differently if
# parentage were at the higher P's level.
P_MULTI_STEPS = [
    # GU, DEPT*P, EMP*P, SKILL: parentage at E001, not D100, so after S2 comes GE and not E002
    ("GU", "C-DP C-EP S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # GHU, the lowest P on the segment returned
    ("GHU", "C-DP C-EP", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # GN beside a qualification: parentage at E003, not D200, so E004 is outside it
    ("GN", "C-DQP C-EP", "IOA", "SHOW1", "[  ] E003CAROL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S1DB2"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # GHN from D100
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "C-DP C-EP S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
]
P_MULTI_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(P_MULTI_STEPS, 83)]


@E2E
def test_command_code_p_on_several_ssas_sets_parentage_at_the_lowest_on_both_runtimes(tmp_path):
    edit = _appended(P_MULTI_STEPS)
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + P_MULTI_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + P_MULTI_EXPECTED
    assert cobol_db == java_db


# #4893: command code P on a GNP / GHNP, calls appended to DLICMD (so after Q82). IBM IMS 15.4 Application Programming
# APIs, "P command code" (p. 208): "If you use P with a GNP call, IMS processes the GNP call with the parentage that was
# already set by preceding calls. IMS then resets parentage with the parentage you specified using P after processing the
# GNP call." Table 57 lists P for GNP / GHNP. Written from that text before either runtime ran it.
GNP_P_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    # EMP*P: found under D100, then parentage is E001, so after its two skills comes GE and not E002
    ("GNP", "C-EP", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # the call itself runs on the old parentage (D100), so it reaches E002 past E001's skill; E002 is then the parent
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "C-EP", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # P above the segment returned, on a GHNP: parentage at E001; the REPL leaves it (p. 208)
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHNP", "C-EP S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("REPL", "", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # parentage set by a GU with P at D200; the GHNP moves it down to E003, so E004 is outside it
    ("GU", "C-DQP", "IOA", "SHOW1", "[  ] D200OPS"),
    ("GHNP", "C-EP", "IOA", "SHOW1", "[  ] E003CAROL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S1DB2"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # nothing found: this GNP's PROJ is already behind position (what parentage that leaves is refused, below)
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "S-PROJ", "IOA", "SHOW1", "[  ] P1ALPHA"),
    ("GNP", "C-EP", "IOA", "SHOW1", "[GE]"),
]
# W-Q is PIC 99, so the numbers wrap after Q99
GNP_P_EXPECTED = [f"Q{q % 100:02d} {answer}" for q, (*_, answer) in enumerate(GNP_P_STEPS, 83)]


def _gnp_p(then: tuple[str, ...] = ()):
    appended = _appended(GNP_P_STEPS, then)

    def edit(s: str) -> str:
        return appended(_swap("       01  F-GHU ", "       01  F-GHNP PIC X(4) VALUE 'GHNP'.\n       01  F-GHU ")(s))

    return edit


@E2E
def test_command_code_p_on_a_gnp_moves_parentage_after_the_call_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_gnp_p())
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_gnp_p())
    got = _lines(cobol_out)
    assert got == _lines(java_out)
    assert got == CMD_EXPECTED + GNP_P_EXPECTED
    assert cobol_db == java_db


@E2E
def test_a_gnp_after_a_gnp_with_p_that_found_nothing_is_refused_by_both_runtimes(tmp_path):
    edit = _gnp_p(then=("CALL 'CBLTDLI' USING F-GNP PCB1 IOA",))
    why = "a GNP after a call that leaves parentage open"
    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in e.value.stderr.decode("utf-8")


# #4893: command code C alone on a GN / GHN, calls appended to DLICMD (so after Q82). Written from IBM IMS 15.4
# Application Programming APIs, "C command code" (pp. 202-203) and Table 57, before either runtime ran it: "You can use
# the C command code for all Get calls", and the key "is the equivalent of giving all the SSA in the path to the segment
# qualified on their keys".
GN_C_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    # forward from the DEPT to the EMP the key names (not E001, the next one); parentage is that EMP, which is childless
    ("GN", "C-CE2", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # GHN, three levels: the hold lets the REPL through
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "C-CS2", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("REPL", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    # every level of the key counts: S1 under D100 / E001 comes first in the database and does not satisfy D200E003S1
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-CS3", "IOA", "SHOW1", "[  ] S1DB2"),
    # position is the segment found: the next EMP is the one after E003
    ("GN", "S-EMP", "IOA", "SHOW1", "[  ] E004DAVE"),
    # *CP: P on the one SSA names the segment found, which parentage is anyway
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-CE2P", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
]
GN_C_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(GN_C_STEPS, 83)]
CS3 = """       01  C-CS3.
           05 FILLER             PIC X(11) VALUE 'SKILL   *C('.
           05 FILLER             PIC X(10) VALUE 'D200E003S1'.
           05 FILLER             PIC X VALUE ')'.
       01  C-CE2P.
           05 FILLER             PIC X(12) VALUE 'EMP     *CP('.
           05 FILLER             PIC X(8) VALUE 'D100E002'.
           05 FILLER             PIC X VALUE ')'.
"""


def _gn_c(then: tuple[str, ...] = ()):
    appended = _appended(GN_C_STEPS, then)

    def edit(s: str) -> str:
        return appended(_swap("       LINKAGE SECTION.", CS3 + "       LINKAGE SECTION.")(s))

    return edit


@E2E
def test_command_code_c_on_a_gn_answers_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_gn_c())
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_gn_c())
    assert _lines(cobol_out) == CMD_EXPECTED + GN_C_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + GN_C_EXPECTED
    assert cobol_db == java_db


@E2E
def test_a_gn_with_c_naming_a_segment_behind_position_is_refused_by_both_runtimes(tmp_path):
    edit = _gn_c(then=("CALL 'CBLTDLI' USING F-GN PCB1 IOA C-CE2",))  # a qualified GN that finds nothing
    why = "a qualified GN that finds nothing"
    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in e.value.stderr.decode("utf-8")


# #4893: command code C on the first SSA, with SSAs for lower levels after it, calls appended to DLICMD (so after Q82).
# Written from IBM IMS 13 Application Programming APIs, "C command code" (pp. 213-215) and Table 52, before either
# runtime ran it: C is for "all Get calls and for the ISRT call"; IBM's example is ILLNESS *C(key) followed by TREATMNT;
# the concatenated key "is the equivalent of giving all the SSA in the path to the segment qualified on their keys"; "The
# object segment for an ISRT call must be unqualified".
CPATH_STEPS = [
    # DEPT*C, EMP: the first EMP under D100; parentage is that EMP, so the GNP walks its skills
    ("GU", "C-DC1 S-EMP", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S1COBOL"),
    # IBM's example shape: a two-level key, then the level below it
    ("GU", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[GE]"),  # E002 has no SKILL
    ("GU", "C-CX9 S-SKL", "IOA", "SHOW1", "[GE]"),  # the key names no EMP
    # a later SSA keeps its own qualification: beside a one-level key, and below a two-level one
    ("GU", "C-DC1 C-EQ2", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GU", "C-CE1 C-SQ2", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GU", "C-DC2 C-EQ3 S-SKL", "IOA", "SHOW1", "[  ] S1DB2"),
    # GN: forward from D100, under the EMP the key names only
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GN", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S2JAVA"),
    # GHN: the object segment is held, so the REPL goes through
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("REPL", "", "IOA", "SHOW1", "[  ] S1COBOL"),
]
# ISRT: C names the parents, the object segment is unqualified (its own run: W-Q is two digits)
CPATH_ISRT_STEPS = [
    ("ISRT", "C-DC3 S-EMP", "N-FAY", "SHOWC", "[  ]"),
    ("GU", "C-DC3 S-EMP", "IOA", "SHOW1", "[  ] E050FAY"),
    ("ISRT", "C-DC3 S-EMP", "N-FAY", "SHOWC", "[II]"),
    ("ISRT", "C-CE2 S-SKL", "N-SK3", "SHOWC", "[  ]"),
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S3GO"),
    ("ISRT", "C-CX9 S-SKL", "N-SK3", "SHOWC", "[GE]"),  # no such parent
]
CPATH_ITEMS = """       01  C-DC1.
           05 FILLER             PIC X(11) VALUE 'DEPT    *C('.
           05 FILLER             PIC X(5) VALUE 'D100)'.
       01  C-DC2.
           05 FILLER             PIC X(11) VALUE 'DEPT    *C('.
           05 FILLER             PIC X(5) VALUE 'D200)'.
       01  C-DC3.
           05 FILLER             PIC X(11) VALUE 'DEPT    *C('.
           05 FILLER             PIC X(5) VALUE 'D300)'.
       01  C-CE1.
           05 FILLER             PIC X(11) VALUE 'EMP     *C('.
           05 FILLER             PIC X(9) VALUE 'D100E001)'.
       01  C-CX9.
           05 FILLER             PIC X(11) VALUE 'EMP     *C('.
           05 FILLER             PIC X(9) VALUE 'D100E999)'.
       01  C-SQ2.
           05 FILLER             PIC X(19) VALUE 'SKILL   (SKCODE   ='.
           05 FILLER             PIC X(3) VALUE 'S2)'.
       01  N-FAY                 PIC X(20) VALUE 'E050FAY'.
       01  N-SK3                 PIC X(8) VALUE 'S3GO'.
"""


def _cpath(steps):
    appended = _appended(steps)

    def edit(s: str) -> str:
        s = _swap("       LINKAGE SECTION.", CPATH_ITEMS + "       LINKAGE SECTION.")(s)
        status_only = "       SHOWC.\n           DISPLAY 'Q' W-Q ' [' P1-STATUS ']'.\n"
        return appended(_swap("       SHOW1.\n", status_only + "       SHOW1.\n")(s))

    return edit


@E2E
@pytest.mark.parametrize("steps", [CPATH_STEPS, CPATH_ISRT_STEPS], ids=["gets", "isrt"])
def test_command_code_c_before_lower_ssas_answers_the_same_on_both_runtimes(tmp_path, steps):
    expected = CMD_EXPECTED + [f"Q{q} {answer}" for q, (*_, answer) in enumerate(steps, 83)]
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_cpath(steps))
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_cpath(steps))
    assert _lines(cobol_out) == expected
    assert _lines(java_out) == expected
    assert cobol_db == java_db


# #4893: command code C after unqualified D SSAs, calls appended to DLICMD (so after Q82). Written from IBM IMS 15.4
# Application Programming APIs, "C command code", before either runtime ran it: "Only one SSA with a concatenated key is
# allowed for each call. To return segments to your program in the path to the segment specified by the concatenated key,
# you can use unqualified SSA containing the D command code", with the example `PATIENT *D` then `ILLNESS *C(key)`; and
# "D command code": each D-coded SSA's segment is returned, then the last segment, one after another in the I/O area
# (DEPT, EMP and SKILL are 20, 20 and 8 bytes; SHOWP shows bytes 1-4, 21-24 and 41-42).
CPATH_D_STEPS = [
    (
        "GU",
        "C-DD C-CE1",
        "IOP",
        "SHOWP",
        "[  ] D100/E001/",
    ),  # IBM's example shape: DEPT *D, then the EMP's concatenated key
    (
        "GU",
        "C-DD C-CS2",
        "IOP",
        "SHOWP",
        "[  ] D100/S2JA/",
    ),  # a three-level key: the EMP is not D-coded, so not returned
    ("GU", "C-ED C-CS2", "IOP", "SHOWP", "[  ] E001/S2JA/"),  # D on a level that is not the root
    ("GU", "C-DD C-ED C-CS2", "IOP", "SHOWP", "[  ] D100/E001/S2"),  # D on every level above the C segment
    (
        "GU",
        "C-DD C-CX9",
        "IOP",
        "SHOWP",
        "[GE]     /    /",
    ),  # the key names no EMP: nothing found, the area is untouched
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-DD C-CE2", "IOP", "SHOWP", "[  ] D100/E002/"),  # GN: forward from D100, the EMP the key names
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "C-DD C-CE2", "IOP", "SHOWP", "[  ] D100/E002/"),  # GHN: the path call holds the last segment
]
CPATH_D_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CPATH_D_STEPS, 83)]


@E2E
def test_command_code_c_after_unqualified_d_ssas_answers_the_same_on_both_runtimes(tmp_path):
    edit = _cpath(CPATH_D_STEPS)
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CPATH_D_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CPATH_D_EXPECTED
    assert cobol_db == java_db


# #4893: command code P on the C SSA of a GU / GHU / GN / GHN with SSAs for lower levels after it, calls appended to
# DLICMD (so after Q82). IBM IMS 15.4 Application Programming APIs, Table 57 marks P and C for every get; "P command
# code": parentage is set "at the level of the SSA" it is coded on, a higher level than the segment retrieved; "C command
# code": the key is the path "qualified on their keys", so the C SSA is the EMP level. The GNP after each call walks the
# EMP's skills (S2JAVA after S1COBOL); without P parentage would be the childless SKILL and the GNP would answer GE.
CP_LOWER_STEPS = [
    ("GU", "C-CE1P S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-CE1P S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GU", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),  # no P: parentage is the SKILL, which has no children
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    ("GU", "C-CE1P S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),  # a get that fails answers GE as ever
    ("GU", "C-CX9P S-SKL", "IOA", "SHOW1", "[GE]"),
]
CP_LOWER_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CP_LOWER_STEPS, 83)]


def _cp_lower(steps):
    cpath = _cpath(steps)
    item = """       01  C-CE1P.
           05 FILLER             PIC X(12) VALUE 'EMP     *CP('.
           05 FILLER             PIC X(9) VALUE 'D100E001)'.
       01  C-CX9P.
           05 FILLER             PIC X(12) VALUE 'EMP     *CP('.
           05 FILLER             PIC X(9) VALUE 'D100E999)'.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    return edit


@E2E
def test_command_code_p_on_the_c_ssa_before_lower_levels_answers_the_same_on_both_runtimes(tmp_path):
    edit = _cp_lower(CP_LOWER_STEPS)
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CP_LOWER_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CP_LOWER_EXPECTED
    assert cobol_db == java_db


# #4893: command code P on the C SSA of a GNP / GHNP, alone or before lower-level SSAs, calls appended to DLICMD (so after
# Q82). IBM IMS 15.4 Application Programming APIs, Table 57 marks P and C for GNP / GHNP; "P command code" (p. 208): the GNP
# is processed "with the parentage that was already set by preceding calls", then IMS "resets parentage with the parentage
# you specified using P"; the C SSA is the path down to the EMP, so parentage becomes that EMP. Written from that text
# before either runtime ran it: the skills of E001 follow the call, and a GNP without P would answer GE after the skill.
GNP_CP_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE1P S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE1P", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CX9P S-SKL", "IOA", "SHOW1", "[GE]"),  # no such EMP
]
GNP_CP_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(GNP_CP_STEPS, 83)]


@E2E
def test_command_code_p_on_the_c_ssa_of_a_gnp_answers_the_same_on_both_runtimes(tmp_path):
    edit = _cp_lower(GNP_CP_STEPS)
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + GNP_CP_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + GNP_CP_EXPECTED
    assert cobol_db == java_db


# #4893: command code Q on the C SSA of a get (a GNP alone, and every get before lower-level SSAs), calls appended to
# DLICMD (so after Q82). IBM IMS 15.4 Application Programming APIs, Table 57 marks Q and C for every get; "Q command code":
# Q holds the segment until the commit point and "IMS ignores Q in non-data sharing batch programs", so with one program
# the call answers as the same call without Q. Written from that text before either runtime ran it.
CQ_STEPS = [
    ("GU", "C-CE1Q S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GN", "C-CE1Q S-SKL", "IOA", "SHOW1", "[  ] S2JAVA"),  # forward from S1COBOL: the next skill of E001
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE1Q", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE1Q S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GU", "C-CX9Q S-SKL", "IOA", "SHOW1", "[GE]"),  # a get that fails answers GE as ever
]
CQ_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CQ_STEPS, 83)]


@E2E
def test_command_code_q_on_the_c_ssa_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CQ_STEPS)
    item = """       01  C-CE1Q.
           05 FILLER             PIC X(12) VALUE 'EMP     *CQ('.
           05 FILLER             PIC X(9) VALUE 'D100E001)'.
       01  C-CX9Q.
           05 FILLER             PIC X(12) VALUE 'EMP     *CQ('.
           05 FILLER             PIC X(9) VALUE 'D100E999)'.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CQ_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CQ_EXPECTED
    assert cobol_db == java_db


# #4893: command codes U, V and F on the C SSA of a get, calls appended to DLICMD (so after Q82). IBM IMS 15.4 Application
# Programming APIs, "U command code" / "V command code": "If you supply a U command code for a qualified SSA, IMS ignores the
# U", and V on a qualified SSA "is ignored for that level and for any higher level that contains a qualified SSA"; the C SSA
# is qualified on every level by its concatenated key, so the call answers as the same call without them (ASSUMPTION in I5:
# C counts as a qualified SSA). F is "none on a GU", which starts from the first twin. Written from that text before either
# runtime ran it.
CUVF_STEPS = [
    ("GU", "C-CE1U S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),  # no position yet: U is ignored, not refused
    ("GN", "C-CE1V S-SKL", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE1U", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GU", "C-CE1F S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GU", "C-CE1F", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GU", "C-CX9V S-SKL", "IOA", "SHOW1", "[GE]"),
]
CUVF_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CUVF_STEPS, 83)]


@E2E
def test_command_codes_u_v_f_on_the_c_ssa_answer_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CUVF_STEPS)
    item = """       01  C-CE1U.
           05 FILLER             PIC X(12) VALUE 'EMP     *CU('.
           05 FILLER             PIC X(9) VALUE 'D100E001)'.
       01  C-CE1V.
           05 FILLER             PIC X(12) VALUE 'EMP     *CV('.
           05 FILLER             PIC X(9) VALUE 'D100E001)'.
       01  C-CE1F.
           05 FILLER             PIC X(12) VALUE 'EMP     *CF('.
           05 FILLER             PIC X(9) VALUE 'D100E001)'.
       01  C-CX9V.
           05 FILLER             PIC X(12) VALUE 'EMP     *CV('.
           05 FILLER             PIC X(9) VALUE 'D100E999)'.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CUVF_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CUVF_EXPECTED
    assert cobol_db == java_db


# #4893: command code P on a lower SSA after the C SSA (`DEPT *C(key)`, `EMP *P`, `SKILL`), calls appended to DLICMD (so
# after Q82). IBM IMS 15.4 Application Programming APIs, Table 57 marks P and C for every get; "P command code": parentage
# is set "at the level of the SSA" it is coded on (here EMP, above the SKILL retrieved); "C command code": the key is the
# path "qualified on their keys", so the SSAs after it keep their own codes. The GNP after each call walks the EMP's skills
# (S2JAVA after S1COBOL); without P parentage would be the childless SKILL and the GNP would answer GE.
CP_AFTER_C_STEPS = [
    ("GU", "C-DC1 S-EMPP S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GU", "C-DC1 S-EMP S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),  # no P: parentage is the SKILL, which has no children
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-DC1 S-EMPP S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
]
CP_AFTER_C_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CP_AFTER_C_STEPS, 83)]


@E2E
def test_command_code_p_on_a_lower_ssa_after_c_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CP_AFTER_C_STEPS)
    item = """       01  S-EMPP.
           05 FILLER             PIC X(11) VALUE 'EMP     *P '.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CP_AFTER_C_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CP_AFTER_C_EXPECTED
    assert cobol_db == java_db


# #4893: command code P on a lower SSA after the C SSA of a GNP (`DEPT *C(key)`, `EMP *P`, `SKILL`), calls appended to
# DLICMD (so after Q82). IBM IMS 15.4 Application Programming APIs, "P command code" (p. 208): a GNP is processed "with the
# parentage that was already set by preceding calls", then IMS "resets parentage with the parentage you specified using P",
# here the EMP; Table 57 marks P and C for GNP / GHNP, and the C SSA (the parent's key) is the path "qualified on their
# keys", so the SSAs after it keep their own codes. After the call the GNPs walk E001's skills and then answer GE; without
# P parentage stays the DEPT and the next GNP goes on to E002. Written from that text before either runtime ran it.
GNP_CP_AFTER_C_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-DC1 S-EMPP S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-DC1 S-EMP S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),  # no P: parentage stays the DEPT
    ("GNP", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GA] E002BOB"),  # on to the next EMP under the DEPT (GA: a higher level than the last)
]
GNP_CP_AFTER_C_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(GNP_CP_AFTER_C_STEPS, 83)]


@E2E
def test_command_code_p_on_a_lower_ssa_after_c_on_a_gnp_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(GNP_CP_AFTER_C_STEPS)
    item = """       01  S-EMPP.
           05 FILLER             PIC X(11) VALUE 'EMP     *P '.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + GNP_CP_AFTER_C_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + GNP_CP_AFTER_C_EXPECTED
    assert cobol_db == java_db


# #4893: command code Q on a lower SSA after the C SSA (`EMP *C(key)` then `SKILL *Q`), calls appended to DLICMD (so after
# Q82). IBM IMS 15.4 Application Programming APIs, Table 57 marks Q for every get; "Q command code": Q holds the segment until
# the commit point and "IMS ignores Q in non-data sharing batch programs", so with one program the call answers as the same
# call without Q; "C command code": the key is the path "qualified on their keys", so the SSAs after it keep their own codes.
# Written from that text before either runtime ran it.
CQ_LOWER_STEPS = [
    ("GU", "C-CE1 S-SKQ", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GN", "C-CE1 S-SKQ", "IOA", "SHOW1", "[  ] S2JAVA"),  # forward from S1COBOL: the next skill of E001
    ("GHU", "C-CE1 S-SKQ", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GU", "C-CX9 S-SKQ", "IOA", "SHOW1", "[GE]"),  # a get that fails answers GE as ever
]
CQ_LOWER_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CQ_LOWER_STEPS, 83)]


@E2E
def test_command_code_q_on_a_lower_ssa_after_c_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CQ_LOWER_STEPS)  # CPATH_ITEMS already holds C-CE1 and C-CX9
    item = """       01  S-SKQ.
           05 FILLER             PIC X(11) VALUE 'SKILL   *Q '.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CQ_LOWER_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CQ_LOWER_EXPECTED
    assert cobol_db == java_db


# #4893: command code F on a lower SSA after the C SSA of a GU / GHU (`EMP *C(key)` then `SKILL *F`), calls appended to
# DLICMD (so after Q82). IBM IMS 15.4 Application Programming APIs, Table 57 marks F for GU / GHU; "F command code": F
# "starts the search at the first occurrence" under the parent, which is where a GU always starts (F is "none on a GU"),
# and "C command code": the key is the path "qualified on their keys", so the SSAs after it keep their own codes. The call
# answers as the same call without F. On a GN the F stays refused by name. Written from that text before either runtime ran it.
CF_LOWER_STEPS = [
    ("GU", "C-CE1 S-SKF", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GHU", "C-CE1 S-SKF", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GN", "S-DEPT", "IOA", "SHOW1", "[  ] D200OPS"),  # position stayed on the GHU's skill: the next DEPT after D100
    ("GU", "C-CX9 S-SKF", "IOA", "SHOW1", "[GE]"),  # a get that fails answers GE as ever
]
CF_LOWER_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CF_LOWER_STEPS, 83)]
CF_LOWER_ITEM = """       01  S-SKF.
           05 FILLER             PIC X(11) VALUE 'SKILL   *F '.
"""


@E2E
def test_command_code_f_on_a_lower_ssa_after_c_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CF_LOWER_STEPS)  # CPATH_ITEMS already holds C-CE1 and C-CX9

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", CF_LOWER_ITEM + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CF_LOWER_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CF_LOWER_EXPECTED
    assert cobol_db == java_db


@E2E
def test_command_code_f_on_a_lower_ssa_after_c_of_a_gn_is_refused_by_name_on_both_runtimes(tmp_path):
    cpath = _cpath([("GN", "C-CE1 S-SKF", "IOA", "SHOW1", "[  ] S1COBOL")])

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", CF_LOWER_ITEM + "       LINKAGE SECTION.")(s))

    why = "the command code C beside another SSA with a command code"
    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in (e.value.stderr or b"").decode("utf-8")


# #4893: command code L on the last lower SSA after the C SSA of a GU / GHU (`EMP *C(key)` then `SKILL *L`), calls appended to
# DLICMD (so after Q82). IBM IMS 15.4 Application Programming APIs, Table 57 marks L for GU / GHU; "L command code": L
# "specifies that you want the last occurrence of a segment type" under its parent, and "C command code": the SSAs after the
# C SSA keep their own codes. The call answers as the same path without the C. Written
# from that text before either runtime ran it.
CLL_LOWER_STEPS = [
    ("GU", "C-CE1 S-SKM", "IOA", "SHOW1", "[  ] S2JAVA"),  # E001's last skill, not the first
    ("GHU", "C-CE1 S-SKM", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GU", "C-CX9 S-SKM", "IOA", "SHOW1", "[GE]"),  # a get that fails answers GE as ever
]
CLL_LOWER_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CLL_LOWER_STEPS, 83)]
CLL_LOWER_ITEM = """       01  S-SKM.
           05 FILLER             PIC X(11) VALUE 'SKILL   *L '.
"""


@E2E
def test_command_code_l_on_a_lower_ssa_after_c_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CLL_LOWER_STEPS)  # CPATH_ITEMS already holds C-CE1 and C-CX9

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", CLL_LOWER_ITEM + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CLL_LOWER_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CLL_LOWER_EXPECTED
    assert cobol_db == java_db


# #4893: command code L on the last lower SSA after the C SSA of a GN / GHN (`EMP *C(key)` then `SKILL *L`), calls appended
# to DLICMD (so after Q82), the first from the start of the database. IBM IMS 15.4 Application Programming APIs, Table 57
# marks L for GN / GHN; "L command code": L "specifies that you want the last occurrence of a segment type" under its parent,
# and "C command code": the SSAs after the C SSA keep their own codes. The call answers as the same path without the C: E001's
# last skill, not the first (a qualified GN that finds nothing is refused by name, as without the C, so each call starts from the start). Written from that text before either runtime ran it.
CLG_LOWER_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[  ] P1ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[GB]"),  # position is now the start of the database
    ("GN", "C-CE1 S-SKM", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),  # a GN searches forward from its position: start again
    ("GN", "S-PROJ", "IOA", "SHOW1", "[  ] P1ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[GB]"),
    ("GHN", "C-CE1 S-SKM", "IOA", "SHOW1", "[  ] S2JAVA"),
]
CLG_LOWER_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CLG_LOWER_STEPS, 83)]


@E2E
def test_command_code_l_on_a_lower_ssa_after_c_of_a_gn_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CLG_LOWER_STEPS)  # CPATH_ITEMS already holds C-CE1 and C-CX9

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", CLL_LOWER_ITEM + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CLG_LOWER_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CLG_LOWER_EXPECTED
    assert cobol_db == java_db


# #4893: command code L on the last lower SSA after the C SSA of a GNP / GHNP (`EMP *C(key)` then `SKILL *L`), parent DEPT D100
# set by a GU. IBM IMS 15.4 Application Programming APIs, Table 57 marks L for GNP / GHNP; "L command code": L "specifies that
# you want the last occurrence of a segment type" under its parent, and "C command code": the SSAs after the C SSA keep their
# own codes. The call answers as the same path without the C: E001's last skill, not the first. Written from that text before
# either runtime ran it.
CLP_LOWER_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE1 S-SKM", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHNP", "C-CE1 S-SKM", "IOA", "SHOW1", "[  ] S2JAVA"),
]
CLP_LOWER_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CLP_LOWER_STEPS, 83)]


@E2E
def test_command_code_l_on_a_lower_ssa_after_c_of_a_gnp_answers_the_same_on_both_runtimes(tmp_path):
    appended = _appended(CLP_LOWER_STEPS, ())

    def edit(s: str) -> str:
        s = _swap("       LINKAGE SECTION.", CE1 + CLL_LOWER_ITEM + "       LINKAGE SECTION.")(s)
        return appended(_swap("       01  F-GHU ", "       01  F-GHNP PIC X(4) VALUE 'GHNP'.\n       01  F-GHU ")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CLP_LOWER_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CLP_LOWER_EXPECTED
    assert cobol_db == java_db


# #4893: U and V on a lower SSA after the C SSA of a get (`EMP *C(key)`, `SKILL *U` / `SKILL *V`), calls appended to DLICMD (so
# after Q82). IBM IMS 15.4 Application Programming APIs, Table 57 marks U and V for every get; "U command code": the search
# is restricted to the dependents of the segment at the level of the U SSA that the current position is on; "V command code":
# the same for that level and every level above it; "C command code": the SSAs after the C SSA keep their own codes (the C
# key is the qualification of the levels it names, so V on top of it only adds the position test). The position is S2JAVA
# (E001's second skill), so without U the GU would answer S1COBOL, the first twin. Written from that text before either runtime ran it. An ISRT keeps U / V refused.
CUV_LOW_STEPS = [
    ("GU", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),  # no U / V: the first twin
    ("GN", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S2JAVA"),  # position is now S2JAVA
    ("GU", "C-CE1 S-SKU", "IOA", "SHOW1", "[  ] S2JAVA"),  # U: only the skill the position is on
    (
        "GU",
        "C-CE1 S-SKV",
        "IOA",
        "SHOW1",
        "[  ] S2JAVA",
    ),  # V: that skill, and the EMP / DEPT above it are the position's too
]
CUV_LOW_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CUV_LOW_STEPS, 83)]
CUV_LOW_ITEMS = """       01  S-SKU.
           05 FILLER             PIC X(11) VALUE 'SKILL   *U '.
       01  S-SKV.
           05 FILLER             PIC X(11) VALUE 'SKILL   *V '.
"""


@E2E
def test_command_code_u_v_on_a_lower_ssa_after_c_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CUV_LOW_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CUV_LOW_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CUV_LOW_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CUV_LOW_EXPECTED
    assert cobol_db == java_db


# #4893: U or V on the object SSA after an ISRT's C SSA (here beside D too) stays refused by name on both runtimes (the object
# SSA must be unqualified; U / V on an ISRT's parent SSAs after C are accepted, CUV_LOW_ISRT_STEPS).
@E2E
@pytest.mark.parametrize("code", ["U", "V"])
def test_command_code_u_v_on_a_lower_ssa_after_an_isrts_c_is_refused_by_name_on_both_runtimes(tmp_path, code):
    cpath = _cpath([("ISRT", "C-DC1 S-EMPF S-SKX", "N-CDS", "SHOWC", "[  ]")])
    item = f"""       01  S-SKX.
           05 FILLER             PIC X(11) VALUE 'SKILL   *{code} '.
"""

    def edit(s: str) -> str:
        return cpath(
            _swap("       LINKAGE SECTION.", CD_ISRT_ITEMS + CF_LOW_ISRT_ITEM + item + "       LINKAGE SECTION.")(s)
        )

    why = "the command code C beside another SSA with a command code"
    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in (e.value.stderr or b"").decode("utf-8")


# #4893: U and V on a lower parent SSA after an ISRT's C SSA (`DEPT *C(key)`, `EMP *U` / `EMP *V`, `SKILL`), appended to DLICMD (so
# after Q82). IBM IMS 15.4 Application Programming APIs, Table 57 marks C, U and V for ISRT; "U command code": the search is
# restricted to the dependents of the segment at the level of the U SSA that the current position is on; "V command code": the
# same for that level and every level above it; "C command code": the SSAs after the C SSA keep their own codes. So the skill
# goes in under the EMP the position is on, not the first EMP. Written from that text before either runtime ran it.
CUV_LOW_ISRT_STEPS = [
    ("GU", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),  # the position is on E001
    ("ISRT", "C-DC1 S-EMPU S-SKL", "N-SK3", "SHOWC", "[  ]"),  # U: under E001
    ("ISRT", "C-DC1 S-EMPU S-SKL", "N-SK3", "SHOWC", "[II]"),  # the same skill again
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[GE]"),  # E002 still has no skill
    ("GU", "C-CE2", "IOA", "SHOW1", "[  ] E002BOB"),  # the position is on E002
    ("ISRT", "C-DC1 S-EMPV S-SKL", "N-SK3", "SHOWC", "[  ]"),  # V: under E002, the DEPT above it is the C key's too
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S3GO"),
]
CUV_LOW_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CUV_LOW_ISRT_STEPS, 83)]
CUV_LOW_ISRT_ITEMS = """       01  S-EMPU.
           05 FILLER             PIC X(11) VALUE 'EMP     *U '.
       01  S-EMPV.
           05 FILLER             PIC X(11) VALUE 'EMP     *V '.
"""


@E2E
def test_command_codes_u_v_on_a_lower_ssa_after_an_isrts_c_answer_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CUV_LOW_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CUV_LOW_ISRT_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CUV_LOW_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CUV_LOW_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: command code P on a lower parent SSA after an ISRT's C SSA (`DEPT *C(key)`, `EMP *P`, `SKILL`), calls appended to
# DLICMD (so after Q82). IBM IMS 15.4 Application Programming APIs, Table 57 ("Command codes and calls"): C and P are both
# allowed on ISRT; "P command code" sets parentage on a get, and an ISRT leaves parentage open (I5), so P changes nothing
# modelled and the call answers as the same path insert without P. Written from that text before either runtime ran it.
CP_LOW_ISRT_STEPS = [
    ("ISRT", "C-DC1 S-EMPP S-SKL", "N-SK3", "SHOWC", "[  ]"),  # E001 had no skill named SK3
    ("ISRT", "C-DC1 S-EMPP S-SKL", "N-SK3", "SHOWC", "[II]"),  # the same skill again
    ("GU", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
]
CP_LOW_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CP_LOW_ISRT_STEPS, 83)]


@E2E
def test_command_code_p_on_a_lower_ssa_after_an_isrts_c_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CP_LOW_ISRT_STEPS)
    item = """       01  S-EMPP.
           05 FILLER             PIC X(11) VALUE 'EMP     *P '.
"""

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CP_LOW_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CP_LOW_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: P on an ISRT's object SSA after its C (`DEPT *C(key)`, `EMP *P`, `SKILL *P`), and L on a lower parent SSA after
# the C (`DEPT *C(key)`, `EMP *L`, `SKILL`), calls appended to DLICMD (so after Q82). IBM IMS 15.4 Application Programming
# APIs, Table 57 ("Command codes and calls"): C, L and P are all allowed on ISRT; "P command code" sets parentage on a get
# (an ISRT leaves parentage open, I5), "L command code": the last occurrence under its parent, and "C command code": the
# SSAs after the C SSA keep their own codes. P changes nothing modelled, so the call answers as without it; L on EMP picks
# D200's last EMP (E030), under which the new skill goes (S3GO sorts before E030's S8X). Written from that text before
# either runtime ran it.
CPL_ISRT_STEPS = [
    ("ISRT", "C-DC1 S-EMPP S-SKP", "N-SK3", "SHOWC", "[  ]"),
    ("ISRT", "C-DC1 S-EMPP S-SKP", "N-SK3", "SHOWC", "[II]"),
    ("GU", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("ISRT", "C-DC2 S-EMPL S-SKL", "N-SK3", "SHOWC", "[  ]"),
    ("ISRT", "C-DC2 S-EMPL S-SKL", "N-SK3", "SHOWC", "[II]"),
    ("GU", "C-DC2 S-EMPL S-SKL", "IOA", "SHOW1", "[  ] S3GO"),
]
CPL_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CPL_ISRT_STEPS, 83)]
CPL_ITEMS = """       01  S-EMPP.
           05 FILLER             PIC X(11) VALUE 'EMP     *P '.
       01  S-SKP.
           05 FILLER             PIC X(11) VALUE 'SKILL   *P '.
       01  S-EMPL.
           05 FILLER             PIC X(11) VALUE 'EMP     *L '.
"""


@E2E
def test_command_codes_p_and_l_on_lower_ssas_after_an_isrts_c_answer_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CPL_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CPL_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CPL_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CPL_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: L on a lower SSA before the last one after the C SSA of a GU / GHU (`DEPT *C(key)`, `EMP *L`, `SKILL`), calls
# appended to DLICMD (so after Q82). IBM IMS 15.4 APIs, Table 57 marks C and L for GU / GHU; "L command code": the last
# occurrence under its parent; the SSAs after the C SSA keep their own codes. The call answers as the same path without the
# C: D200's last EMP is E030 (skill S8X); D100's last EMP (E011) has no skill, and a level below an L level never moves to
# another twin of it, so GE. Written from that text before either runtime ran it.
CLM_STEPS = [
    ("GU", "C-DC2 S-EMPL S-SKL", "IOA", "SHOW1", "[  ] S8X"),
    ("GHU", "C-DC2 S-EMPL S-SKL", "IOA", "SHOW1", "[  ] S8X"),
    ("GU", "C-DC1 S-EMPL S-SKL", "IOA", "SHOW1", "[GE]"),
]
CLM_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CLM_STEPS, 83)]


@E2E
def test_command_code_l_before_the_last_ssa_after_c_of_a_gu_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CLM_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CPL_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CLM_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CLM_EXPECTED
    assert cobol_db == java_db


# #4893: L before the last SSA after the C SSA of a GN / GHN (`DEPT *C(key)`, `EMP *L`, `SKILL`), calls appended to DLICMD (so
# after Q82), the first from the start of the database. IBM IMS 15.4 APIs, Table 57 marks C and L for GN / GHN; "L command
# code": the last occurrence under its parent; the SSAs after the C SSA keep their own codes. The call answers as the same
# path without the C: D200's last EMP is E030 (skill S8X). From any other position the plain call is refused by name (IBM does
# not say which twin an L picks when a GN searches forward), and so is this one; a GNP is refused by name too (the expanded path starts at the root, not at a child of the parent). Written from that text before either runtime ran it.
CLN_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[  ] P1ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[GB]"),  # position is now the start of the database
    ("GN", "C-DC2 S-EMPL S-SKL", "IOA", "SHOW1", "[  ] S8X"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[  ] P1ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[GB]"),
    ("GHN", "C-DC2 S-EMPL S-SKL", "IOA", "SHOW1", "[  ] S8X"),
]
CLN_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CLN_STEPS, 83)]


@E2E
def test_command_code_l_before_the_last_ssa_after_c_of_a_gn_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CLN_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CPL_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CLN_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CLN_EXPECTED
    assert cobol_db == java_db


@E2E
@pytest.mark.parametrize(
    ("steps", "why"),
    [
        (
            [("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"), ("GN", "C-DC2 S-EMPL S-SKL", "IOA", "SHOW1", "")],
            "the command code L before the last SSA of a GN / GHN unless position is the start of the database",
        ),
        (
            [("GU", "C-DC2", "IOA", "SHOW1", "[  ] D200OPS"), ("GNP", "C-DC2 S-EMPL S-SKL", "IOA", "SHOW1", "")],
            "the command code L before the last SSA of a GNP / GHNP unless position is the parent itself",
        ),
    ],
    ids=["gn-forward", "gnp"],
)
def test_command_code_l_before_the_last_ssa_after_c_is_refused_by_name_off_position_on_both_runtimes(
    tmp_path, steps, why
):
    base = _cpath(steps)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CPL_ITEMS + "       LINKAGE SECTION.")(base(s))

    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in (e.value.stderr or b"").decode("utf-8")


# #4893: command code D on a lone C SSA of a get (`EMP *CD(key)`), calls appended to DLICMD (so after Q82). IBM IMS 15.4
# Application Programming APIs, "D command code": the segments of the D-coded SSAs are placed in the I/O area one after the
# other, and the call retrieves as without D ("has no effect on the IMS retrieval logic"); D on the last (here the only,
# lowest) SSA adds nothing, so the call answers as the same call without it (ASSUMPTION in I5: the text read does not
# say what D on a concatenated-key SSA returns beyond that segment). C on a get is Table 57-allowed. Written from that text
# before either runtime ran it.
CD_STEPS = [
    ("GU", "C-CDE", "IOA", "SHOW1", "[  ] E002BOB"),  # DLICMD's own C-CDE: only the segment the key names comes back
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-CD1", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GHU", "C-CD1", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("REPL", "", "IOA", "SHOW1", "[  ] E001NEWNM"),  # the hold is the one segment, no path replace
    ("GU", "C-CDX", "IOA", "SHOW1", "[GE]"),
]
CD_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CD_STEPS, 83)]


@E2E
def test_command_code_d_on_a_lone_c_ssa_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CD_STEPS)
    item = """       01  C-CD1.
           05 FILLER             PIC X(12) VALUE 'EMP     *CD('.
           05 FILLER             PIC X(9) VALUE 'D100E001)'.
       01  C-CDX.
           05 FILLER             PIC X(12) VALUE 'EMP     *CD('.
           05 FILLER             PIC X(9) VALUE 'D100E999)'.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CD_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CD_EXPECTED
    assert cobol_db == java_db


# #4893: command code N beside D on a lone C SSA of a get-hold (`EMP     *CDN(key)`), calls appended to DLICMD (so after Q82). IBM
# IMS 15.4 Application Programming APIs, "N command code": N "designates segments that you do not intend to replace" and is
# used with D on a get-hold, so that a REPL leaves those segments of the path alone; the lone C SSA is the one (last) segment,
# so the REPL has nothing to replace and the answer is the one of the same call without N (ASSUMPTION in I5: the text read does
# not say what N on a concatenated-key SSA does beyond that segment). Written from that text before either runtime ran it.
CDN_STEPS = [
    ("GHU", "C-CDN", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("REPL", "", "IOA", "SHOW1", "[  ] E001NEWNM"),  # the one held segment is coded N: nothing is replaced
    ("GHU", "C-CDNX", "IOA", "SHOW1", "[GE]"),
]
CDN_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CDN_STEPS, 83)]


@E2E
def test_command_code_n_beside_d_on_a_lone_c_ssa_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CDN_STEPS)
    item = """       01  C-CDN.
           05 FILLER             PIC X(12) VALUE 'EMP     *CDN'.
           05 FILLER             PIC X(10) VALUE '(D100E001)'.
       01  C-CDNX.
           05 FILLER             PIC X(12) VALUE 'EMP     *CDN'.
           05 FILLER             PIC X(10) VALUE '(D100E999)'.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CDN_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CDN_EXPECTED
    assert cobol_db == java_db


# #4893: command code D on the C SSA of a get with SSAs for lower levels after it (`EMP *CD(key)` then SKILL), calls appended to
# DLICMD (so after Q82). IBM IMS 15.4 Application Programming APIs, "D command code": the segment of each D-coded SSA is
# placed in the I/O area, one after the other, followed by the last segment retrieved; "C command code": the concatenated key
# is "the equivalent of giving all the SSA in the path to the segment qualified on their keys", so D on it codes the C
# segment's own level (the EMP), and the area holds the EMP then the SKILL (SHOWP: bytes 1-4 and 21-24). Table 57 marks C and D
# for every get. Written from that text before either runtime ran it.
CD_LOWER_STEPS = [
    ("GU", "C-CE1D S-SKL", "IOP", "SHOWP", "[  ] E001/S1CO/"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-CE1D S-SKL", "IOP", "SHOWP", "[  ] E001/S1CO/"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "C-CE1D S-SKL", "IOP", "SHOWP", "[  ] E001/S1CO/"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE1D S-SKL", "IOP", "SHOWP", "[  ] E001/S1CO/"),  # parentage is the DEPT the GU set
    ("GU", "C-CE1D C-SQ2", "IOP", "SHOWP", "[  ] E001/S2JA/"),  # a qualified lower SSA after the D-coded C SSA
    ("GU", "C-CX9D S-SKL", "IOP", "SHOWP", "[GE]     /    /"),  # the key names no EMP
]
CD_LOWER_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CD_LOWER_STEPS, 83)]


@E2E
def test_command_code_d_on_the_c_ssa_before_a_lower_ssa_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CD_LOWER_STEPS)
    item = """       01  C-CE1D.
           05 FILLER             PIC X(12) VALUE 'EMP     *CD('.
           05 FILLER             PIC X(9) VALUE 'D100E001)'.
       01  C-CX9D.
           05 FILLER             PIC X(12) VALUE 'EMP     *CD('.
           05 FILLER             PIC X(9) VALUE 'D100E999)'.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CD_LOWER_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CD_LOWER_EXPECTED
    assert cobol_db == java_db


# #4893: command code D on a lower SSA after the C SSA of a get (`DEPT *C(key)`, `EMP *D`, `SKILL`), calls appended to DLICMD (so
# after Q82). IBM IMS 15.4 Application Programming APIs, "D command code": the segment of each D-coded SSA is placed in the I/O
# area, one after the other, followed by the last segment retrieved; "C command code": the concatenated key is the equivalent
# of the SSAs in the path "qualified on their keys", so the SSAs after it keep their own codes, and the EMP's D puts it in the
# area ahead of the SKILL (SHOWP: bytes 1-4 and 21-24). Table 57 marks C and D for every get. Written from that text before
# either runtime ran it.
CD_AFTER_C_STEPS = [
    ("GU", "C-DC1 S-EMPD S-SKL", "IOP", "SHOWP", "[  ] E001/S1CO/"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-DC1 S-EMPD S-SKL", "IOP", "SHOWP", "[  ] E001/S1CO/"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHU", "C-DC1 S-EMPD S-SKL", "IOP", "SHOWP", "[  ] E001/S1CO/"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-DC1 S-EMPD S-SKL", "IOP", "SHOWP", "[  ] E001/S1CO/"),  # parentage is the DEPT the GU set
]
CD_AFTER_C_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CD_AFTER_C_STEPS, 83)]


@E2E
def test_command_code_d_on_a_lower_ssa_after_c_answers_the_same_on_both_runtimes(tmp_path):
    cpath = _cpath(CD_AFTER_C_STEPS)
    item = """       01  S-EMPD.
           05 FILLER             PIC X(11) VALUE 'EMP     *D '.
"""

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CD_AFTER_C_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CD_AFTER_C_EXPECTED
    assert cobol_db == java_db


# #4893: command code N beside D on the C SSA of a get-hold with a lower SSA after it (`EMP *CDN(key)` then SKILL), calls appended
# to DLICMD (so after Q82). IBM IMS 15.4 APIs, "N command code": N "designates segments that you do not intend to replace", used
# with D on a get-hold so that a REPL of the path leaves them alone; "C command code": the concatenated key is the SSAs of the
# path qualified on their keys, so D (and N) on it code the C segment's own level, the EMP. Table 57 marks C, D and N. The path
# is EMP (N) then SKILL: the REPL changes the SKILL name and leaves the EMP name, which the program also changed, as it was.
# Written from that text before either runtime ran it (ASSUMPTION in I5: N on a concatenated-key SSA).
CDN_LOWER_STEPS = [("GHU", "C-CE1DN S-SKL", "IOP", "SHOWP", "[  ] E001/S1CO/")]
CDN_LOWER_THEN = (
    "MOVE 'NEWSKL' TO IOP(23:6)",
    "MOVE 'QQQQQ' TO IOP(5:5)",
    "MOVE 84 TO W-Q",
    "CALL 'CBLTDLI' USING F-REPL PCB1 IOP",
    "PERFORM SHOWP",
    "MOVE 85 TO W-Q",
    "MOVE SPACES TO IOA",
    "CALL 'CBLTDLI' USING F-GU PCB1 IOA C-CE1 S-SKL",
    "PERFORM SHOW1",
    "MOVE 86 TO W-Q",
    "MOVE SPACES TO IOA",
    "CALL 'CBLTDLI' USING F-GU PCB1 IOA C-CE1",
    "PERFORM SHOW1",
)
CDN_LOWER_EXPECTED = [
    "Q83 [  ] E001/S1CO/",
    "Q84 [  ] E001/S1NE/",
    "Q85 [  ] S1NEWSKL",
    "Q86 [  ] E001NEWNM",
]  # E001 was renamed NEWNM at Q67; QQQQQ was not replaced


@E2E
def test_command_code_n_beside_d_on_the_c_ssa_before_a_lower_ssa_answers_the_same_on_both_runtimes(tmp_path):
    appended = _appended(CDN_LOWER_STEPS, CDN_LOWER_THEN)
    item = """       01  C-CE1DN.
           05 FILLER             PIC X(12) VALUE 'EMP     *CDN'.
           05 FILLER             PIC X(10) VALUE '(D100E001)'.
"""

    def edit(s: str) -> str:
        return appended(_swap("       LINKAGE SECTION.", CPATH_ITEMS + item + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CDN_LOWER_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CDN_LOWER_EXPECTED
    assert cobol_db == java_db


# #4893: command code N beside D on a LOWER SSA after a get-hold's C SSA (`EMP *CD(key)` then `SKILL *DN`), calls appended to
# DLICMD (so after Q82). IBM IMS 15.4 APIs, "N command code": N "designates segments that you do not intend to replace", used
# with D on a get-hold so a REPL of the path leaves them alone; "C command code": the SSAs after the concatenated key are
# ordinary path SSAs with their own codes. Table 57 marks C, D and N. The path is EMP then SKILL (N): the REPL replaces the EMP
# name and leaves the SKILL as it was, although the program changed it. On a GU (no hold) the N stays refused by name.
# Written from that text before either runtime ran it.
CDN_LOW_STEPS = [("GHU", "C-CE1D S-SKDN", "IOP", "SHOWP", "[  ] E001/S1CO/")]
CDN_LOW_THEN = (
    "MOVE 'NEWSKL' TO IOP(23:6)",
    "MOVE 'QQQQQ' TO IOP(5:5)",
    "MOVE 84 TO W-Q",
    "CALL 'CBLTDLI' USING F-REPL PCB1 IOP",
    "PERFORM SHOWP",
    "MOVE 85 TO W-Q",
    "MOVE SPACES TO IOA",
    "CALL 'CBLTDLI' USING F-GU PCB1 IOA C-CE1 S-SKL",
    "PERFORM SHOW1",
    "MOVE 86 TO W-Q",
    "MOVE SPACES TO IOA",
    "CALL 'CBLTDLI' USING F-GU PCB1 IOA C-CE1",
    "PERFORM SHOW1",
)
CDN_LOW_EXPECTED = [
    "Q83 [  ] E001/S1CO/",
    "Q84 [  ] E001/S1NE/",
    "Q85 [  ] S1COBOL",
    "Q86 [  ] E001QQQQQ",
]
CDN_LOW_ITEM = """       01  C-CE1D.
           05 FILLER             PIC X(12) VALUE 'EMP     *CD('.
           05 FILLER             PIC X(9) VALUE 'D100E001)'.
       01  S-SKDN.
           05 FILLER             PIC X(12) VALUE 'SKILL   *DN '.
"""


@E2E
def test_command_code_n_beside_d_on_a_lower_ssa_after_c_answers_the_same_on_both_runtimes(tmp_path):
    appended = _appended(CDN_LOW_STEPS, CDN_LOW_THEN)

    def edit(s: str) -> str:
        return appended(_swap("       LINKAGE SECTION.", CPATH_ITEMS + CDN_LOW_ITEM + "       LINKAGE SECTION.")(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CDN_LOW_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CDN_LOW_EXPECTED
    assert cobol_db == java_db


@E2E
def test_command_code_n_on_a_lower_ssa_after_c_of_a_gu_is_refused_by_name_on_both_runtimes(tmp_path):
    cpath = _cpath([("GU", "C-CE1D S-SKDN", "IOA", "SHOW1", "[  ] S1COBOL")])

    def edit(s: str) -> str:
        return cpath(_swap("       LINKAGE SECTION.", CDN_LOW_ITEM + "       LINKAGE SECTION.")(s))

    why = "the command code N other than with D on a get-hold call"
    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in (e.value.stderr or b"").decode("utf-8")


# #4893: D on a lower SSA after an ISRT's C SSA (`DEPT *C(key)`, `EMP *D`, `SKILL`), appended to DLICMD (so after Q82). IBM IMS 15.4
# Application Programming APIs, "D command code": on a path insert the area holds each D-coded segment, then the last one; "C
# command code": the concatenated key is the equivalent of the SSAs in the path "qualified on their keys", so the SSAs after it
# keep their own codes (an ordinary path insert with a D-coded parent). Table 57 marks C and D for ISRT. An existing EMP is kept,
# a missing one is inserted from its slice (ASSUMPTION in I5, as for D on any parent SSA). Written from that text before either
# runtime ran it.
CD_LOW_ISRT_STEPS = [
    ("ISRT", "C-DC1 S-EMPD S-SKL", "N-CDS", "SHOWC", "[  ]"),  # E002 exists with no skill: kept, the skill goes in
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S4ND"),
    ("ISRT", "C-DC1 S-EMPD S-SKL", "N-CDS", "SHOWC", "[II]"),  # the same skill again
    (
        "ISRT",
        "C-DC1 S-EMPD S-SKL",
        "N-CDX",
        "SHOWC",
        "[  ]",
    ),  # E999 is missing: inserted from its slice, then the skill
    ("GU", "C-CX9 S-SKL", "IOA", "SHOW1", "[  ] S5X"),
]
CD_LOW_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CD_LOW_ISRT_STEPS, 83)]


@E2E
def test_command_code_d_on_a_lower_ssa_after_an_isrts_c_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CD_LOW_ISRT_STEPS)
    item = """       01  S-EMPD.
           05 FILLER             PIC X(11) VALUE 'EMP     *D '.
"""

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CD_ISRT_ITEMS + item + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CD_LOW_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CD_LOW_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: F on a lower SSA after an ISRT's C SSA (`DEPT *C(key)`, `EMP *DF`, `SKILL`), appended to DLICMD (so after Q82). IBM IMS 15.4
# Application Programming APIs, Table 57 marks C, D and F for ISRT; "F command code": start the search at the first occurrence
# under the parent, and the key of the D-coded parent is unique, so F changes nothing; "C command code": the SSAs after it keep
# their own codes. Each call answers what the same call with *D alone answers (CD_LOW_ISRT_STEPS holds that twin). Written from
# that text before either runtime ran it. A GN keeps F refused by name (F alone is not modelled there).
CF_LOW_ISRT_STEPS = [
    ("ISRT", "C-DC1 S-EMPF S-SKL", "N-CDS", "SHOWC", "[  ]"),  # E002 exists with no skill: kept, the skill goes in
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S4ND"),
    ("ISRT", "C-DC1 S-EMPF S-SKL", "N-CDS", "SHOWC", "[II]"),  # the same skill again
    (
        "ISRT",
        "C-DC1 S-EMPF S-SKL",
        "N-CDX",
        "SHOWC",
        "[  ]",
    ),  # E999 is missing: inserted from its slice, then the skill
    ("GU", "C-CX9 S-SKL", "IOA", "SHOW1", "[  ] S5X"),
]
CF_LOW_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CF_LOW_ISRT_STEPS, 83)]
CF_LOW_ISRT_ITEM = """       01  S-EMPF.
           05 FILLER             PIC X(12) VALUE 'EMP     *DF '.
"""


@E2E
def test_command_code_f_on_a_lower_ssa_after_an_isrts_c_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CF_LOW_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CD_ISRT_ITEMS + CF_LOW_ISRT_ITEM + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CF_LOW_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CF_LOW_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: L on the last lower SSA after an ISRT's C SSA (`DEPT *C(key)`, `EMP *D`, `SKILL *L`), appended to DLICMD (so after Q82). IBM IMS
# 15.4 Application Programming APIs, Table 57 marks L for ISRT ("L command code": the segment goes in as the last occurrence of its
# type under its parent); "C command code": the SSAs after the C SSA keep their own codes. The skill key is unique, so the call
# answers as the same path insert without L (the D-after-C proof, CD_LOW_ISRT_STEPS). Written from that text before either runtime ran it.
CL_LOW_ISRT_STEPS = [
    ("ISRT", "C-DC1 S-EMPD S-SKM", "N-CDS", "SHOWC", "[  ]"),
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S4ND"),
    ("ISRT", "C-DC1 S-EMPD S-SKM", "N-CDS", "SHOWC", "[II]"),
]
CL_LOW_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CL_LOW_ISRT_STEPS, 83)]


@E2E
def test_command_code_l_on_a_lower_ssa_after_an_isrts_c_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CL_LOW_ISRT_STEPS)
    item = """       01  S-EMPD.
           05 FILLER             PIC X(11) VALUE 'EMP     *D '.
"""

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CD_ISRT_ITEMS + item + CLL_LOWER_ITEM + "       LINKAGE SECTION.")(
            base(s)
        )

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CL_LOW_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CL_LOW_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: command code C after unqualified D SSAs on a GNP / GHNP, calls appended to DLICMD (so after Q82). IBM IMS 15.4
# Application Programming APIs, "C command code": "To return segments to your program in the path to the segment specified by
# the concatenated key, you can use unqualified SSA containing the D command code" (`PATIENT *D` then `ILLNESS *C(key)`);
# Table 57 marks both C and D for GNP / GHNP; GNP: SSAs for levels above the established parent "must be satisfied by the
# current position at that level", else GE with position unchanged. A D level above the parent comes from position.
GNP_CD_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-DD C-CE2", "IOP", "SHOWP", "[  ] D100/E002/"),  # the parent DEPT is returned, then the EMP the key names
    ("GNP", "C-DD C-CE3", "IOP", "SHOWC", "[GE]"),  # the key's DEPT is not the parent: GE
    ("GU", "S-DEPT S-EMP", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GNP", "C-DD C-ED C-CS2", "IOP", "SHOWP", "[  ] D100/E001/S2"),  # D on both levels above the SKILL
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHNP", "C-DD C-CE1", "IOP", "SHOWP", "[  ] D100/E001/"),  # GHNP: the path call holds the last segment
]
GNP_CD_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(GNP_CD_STEPS, 83)]


def _gnp_cd():
    cpath = _cpath(GNP_CD_STEPS)

    def edit(s: str) -> str:
        return cpath(_swap("       01  F-GHU ", "       01  F-GHNP PIC X(4) VALUE 'GHNP'.\n       01  F-GHU ")(s))

    return edit


@E2E
def test_command_code_c_after_unqualified_d_ssas_on_a_gnp_answers_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_gnp_cd())
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_gnp_cd())
    assert _lines(cobol_out) == CMD_EXPECTED + GNP_CD_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + GNP_CD_EXPECTED
    assert cobol_db == java_db


# #4893: command code C alone on a GNP / GHNP, calls appended to DLICMD (so after Q82). Written from IBM IMS 15.4
# Application Programming APIs before either runtime ran it: Table 57 "Command codes and related calls" marks C for GNP /
# GHNP; "C command code": the concatenated key "is the equivalent of giving all the SSA in the path to the segment
# qualified on their keys"; GNP call: SSAs for levels above the established parent "must be satisfied by the current
# position at that level. If they cannot be satisfied using the current position, a GE status code is returned and the
# existing position remains unchanged. The last SSA must be for a segment that is below the established parent level."
GNP_C_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE2", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GNP", "", "IOA", "SHOW1", "[  ] E011ABEL"),  # parentage is still D100
    # the key's DEPT level is not the parent: GE, and the next GNP goes on from E011
    ("GNP", "C-CE3", "IOA", "SHOW1", "[GE]"),
    ("GNP", "", "IOA", "SHOW1", "[GK] P1ALPHA"),  # GK: another segment type at the same level
    # a three-level key under an EMP parent: two of its levels are read from position
    ("GU", "S-DEPT S-EMP", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GNP", "", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "C-CS3", "IOA", "SHOW1", "[GE]"),
    ("GNP", "C-CS2", "IOA", "SHOW1", "[  ] S2JAVA"),
    # GHNP: the segment is held, so the REPL goes through
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHNP", "C-CE2", "IOA", "SHOW1", "[  ] E002BOB"),
    ("REPL", "", "IOA", "SHOW1", "[  ] E002BOB"),
]
GNP_C_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(GNP_C_STEPS, 83)]


# #4893: command code L beside C on the one C SSA of a get (*CL), calls appended to DLICMD (so after Q82). IBM IMS 15.4
# Application Programming APIs, Table 57 "Command codes and related calls" marks both C and L for every get; "L command
# code": L "indicates that you want to retrieve the last segment occurrence that satisfies the SSA", and "C command
# code": the key "is the equivalent of giving all the SSA in the path to the segment qualified on their keys". Every key is
# unique, so the last occurrence that satisfies the key is the occurrence it names: *CL answers what *C answers (register I5,
# ASSUMPTION: the text does not say C and L together). Written from that text before either runtime ran it.
CL_STEPS = [
    ("GU", "C-LE2", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-LE2", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),  # parentage is that EMP, which is childless
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-LE2", "IOA", "SHOW1", "[  ] E002BOB"),  # a GNP: the DEPT level is read from position
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "C-LS2", "IOA", "SHOW1", "[  ] S2JAVA"),  # GHN, three levels: the hold lets the REPL through
    ("REPL", "", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GU", "C-LX9", "IOA", "SHOW1", "[GE]"),  # a key that names nothing
]
CL_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CL_STEPS, 83)]
CL_ITEMS = """       01  C-LE2.
           05 FILLER             PIC X(12) VALUE 'EMP     *CL('.
           05 FILLER             PIC X(8) VALUE 'D100E002'.
           05 FILLER             PIC X VALUE ')'.
       01  C-LS2.
           05 FILLER             PIC X(12) VALUE 'SKILL   *CL('.
           05 FILLER             PIC X(10) VALUE 'D100E001S2'.
           05 FILLER             PIC X VALUE ')'.
       01  C-LX9.
           05 FILLER             PIC X(12) VALUE 'EMP     *CL('.
           05 FILLER             PIC X(8) VALUE 'D100E999'.
           05 FILLER             PIC X VALUE ')'.
"""


def _cl(steps=CL_STEPS, then: tuple[str, ...] = ()):
    appended = _appended(steps, then)

    def edit(s: str) -> str:
        return appended(_swap("       LINKAGE SECTION.", CL_ITEMS + "       LINKAGE SECTION.")(s))

    return edit


@E2E
def test_command_code_c_with_l_on_a_get_answers_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_cl())
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_cl())
    assert _lines(cobol_out) == CMD_EXPECTED + CL_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CL_EXPECTED
    assert cobol_db == java_db


# #4893: *CL on the C SSA of an ISRT (`EMP     *CL(key)` then the unqualified object SKILL), calls appended to DLICMD (so after
# Q82). IBM IMS 15.4 Application Programming APIs: Table 57 allows C on the ISRT call ("You can use the C command code for all
# Get calls and for the ISRT call"), "C command code": the concatenated key is "the equivalent of giving all the SSA in the
# path to the segment specified by the concatenated key, qualified on their keys", so the parent is unique and L ("last
# occurrence") changes nothing: each call answers what the same call with *C answers (CPATH_ISRT_STEPS holds the *C twin).
# The object segment stays unqualified. Written from that text before either runtime ran it.
CL_ISRT_STEPS = [
    ("ISRT", "C-LE2 S-SKL", "N-SK3", "SHOWC", "[  ]"),  # E002 had no skill
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S3GO"),
    ("ISRT", "C-LE2 S-SKL", "N-SK3", "SHOWC", "[II]"),  # the same skill again
    ("ISRT", "C-LX9 S-SKL", "N-SK3", "SHOWC", "[GE]"),  # no such parent
]
CL_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CL_ISRT_STEPS, 83)]


@E2E
def test_command_code_l_beside_c_on_an_isrt_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CL_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CL_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CL_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CL_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: L on a parent SSA of an ISRT (`DEPT *-(D200)`, `EMP *L`, then the unqualified object SKILL), calls appended to DLICMD
# (so after Q82; D200 holds E003 with S1DB2, E004 and E030 with S8X). IBM IMS 15.4 Application Programming APIs: Table 57 allows
# L on the ISRT call, "L command code": L "indicates that you want to retrieve the last segment occurrence that satisfies the
# SSA", and the SSAs before an ISRT's object segment are its path to the parent: so the parent is the last EMP under D200 that
# satisfies the SSA (the walk of a GU's L before the last SSA), and the root disregards L. "Use L with ISRT only when the segment
# has no key or a non-unique key" is about the object segment (SKILL is unqualified and keyed, so L stays off it). Written from
# that text before either runtime ran it; whether IBM reads L on a parent SSA of an ISRT this way is register I5's ASSUMPTION.
L_ISRT_D9 = """       01  C-D9.
           05 FILLER             PIC X(11) VALUE 'DEPT    *-('.
           05 FILLER             PIC X(8) VALUE 'DEPTNO'.
           05 FILLER             PIC X(2) VALUE ' ='.
           05 FILLER             PIC X(4) VALUE 'D999'.
           05 FILLER             PIC X VALUE ')'.
"""
L_ISRT_STEPS = [
    ("ISRT", "C-DQ C-EL S-SKL", "N-SK3", "SHOWC", "[  ]"),  # under E030, the last EMP of D200
    (
        "GU",
        "C-DQ C-EL S-SKL",
        "IOA",
        "SHOW1",
        "[  ] S3GO",
    ),  # E030's first skill is now the new one (S3GO sorts before S8X)
    ("GU", "C-DQ S-EMP S-SKL", "IOA", "SHOW1", "[  ] S1DB2"),  # E003, the first EMP with a skill, was not touched
    ("ISRT", "C-DQ C-EL S-SKL", "N-SK3", "SHOWC", "[II]"),  # the same skill under the same parent
    ("ISRT", "C-DL C-EL S-SKL", "N-SK3", "SHOWC", "[  ]"),  # a root L is disregarded: D100's last EMP (E011) takes it
    ("GU", "C-DL C-EL S-SKL", "IOA", "SHOW1", "[  ] S3GO"),
    (
        "ISRT",
        "C-DQ C-EQL S-SKL",
        "N-SK3",
        "SHOWC",
        "[  ]",
    ),  # qualified: the last EMP under D200 below E011 is E004, which had none
    ("GU", "C-DQ C-EQL S-SKL", "IOA", "SHOW1", "[  ] S3GO"),
    ("ISRT", "C-D9 C-EL S-SKL", "N-SK3", "SHOWC", "[GE]"),  # no such DEPT
]
L_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_ISRT_STEPS, 83)]


@E2E
def test_command_code_l_on_an_isrts_parent_ssa_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(L_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", QL + L_ISRT_D9 + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + L_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: L on an uncoded parent SSA of a path insert (`DEPT *D`, `EMP *L`, then the unqualified object SKILL), calls appended to DLICMD
# (so after Q82; D200 holds E003 with S1DB2, E004 and E030 with S8X). IBM IMS 15.4 Application Programming APIs: Table 57 allows L and D
# on the ISRT call; "D command code": on a path insert the area holds each D-coded segment, then the last one, and a segment with no D
# is located by its SSA; "L command code": L "indicates that you want to retrieve the last segment occurrence that satisfies the SSA",
# so the uncoded EMP is the last EMP under D200 (E030), not the first (E003). Written from that text before either runtime ran it;
# whether IBM reads L this way on a path insert is register I5's ASSUMPTION. The area holds the DEPT slice (D200, 20 bytes) and SKILL S3GO.
LD_ISRT_ITEMS = """       01  N-PL.
           05 FILLER             PIC X(20) VALUE 'D200'.
           05 FILLER             PIC X(8) VALUE 'S3GO'.
           05 FILLER             PIC X(32) VALUE SPACES.
"""
LD_ISRT_STEPS = [
    ("ISRT", "C-DD C-EL S-SKL", "N-PL", "SHOWC", "[  ]"),  # under E030, the last EMP of D200
    ("GU", "C-DQ C-EL S-SKL", "IOA", "SHOW1", "[  ] S3GO"),  # E030's first skill is the new one (S3GO sorts before S8X)
    ("GU", "C-DQ S-EMP S-SKL", "IOA", "SHOW1", "[  ] S1DB2"),  # E003, the first EMP with a skill, was not touched
    ("ISRT", "C-DD C-EL S-SKL", "N-PL", "SHOWC", "[II]"),  # the same skill under the same parent
]
LD_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(LD_ISRT_STEPS, 83)]


@E2E
def test_command_code_l_on_an_uncoded_parent_of_a_path_insert_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(LD_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", QL + L_ISRT_D9 + LD_ISRT_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + LD_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + LD_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: L on a D-coded parent SSA of a path insert (`DEPT *D`, `EMP *DL`, then the unqualified object SKILL), calls appended to DLICMD
# (so after Q82; D200 holds E003 with S1DB2, E004 and E030 with S8X). IBM IMS 15.4 Application Programming APIs: Table 57 allows L and D
# on the ISRT call; "D command code": on a path insert the area holds each D-coded segment, then the last one; "L command code": L
# picks the last occurrence that satisfies the SSA. A D-coded segment is found by its unique sequence field in its slice (register I5), so
# there is one occurrence to pick and L changes nothing: the skill goes under E003 (the slice's EMP), not under E030, the last EMP of D200.
# Written from that text before either runtime ran it; the same ASSUMPTION as for D on any parent SSA. The area holds the DEPT slice
# (20 bytes), the EMP slice (20 bytes) and the SKILL (8 bytes).
LDL_ISRT_ITEMS = """       01  N-DLP.
           05 FILLER             PIC X(20) VALUE 'D200'.
           05 FILLER             PIC X(20) VALUE 'E003'.
           05 FILLER             PIC X(8) VALUE 'S0AA'.
           05 FILLER             PIC X(32) VALUE SPACES.
       01  N-DLX.
           05 FILLER             PIC X(20) VALUE 'D200'.
           05 FILLER             PIC X(20) VALUE 'E040NEW'.
           05 FILLER             PIC X(8) VALUE 'S5X'.
           05 FILLER             PIC X(32) VALUE SPACES.
"""
LDL_ISRT_STEPS = [
    ("ISRT", "C-DD C-EDL S-SKL", "N-DLP", "SHOWC", "[  ]"),  # E003 kept: the skill goes under it, not E030
    ("GU", "C-DQ S-EMP S-SKL", "IOA", "SHOW1", "[  ] S0AA"),  # E003's first skill is now S0AA (S0AA sorts before S1DB2)
    ("ISRT", "C-DD C-EDL S-SKL", "N-DLP", "SHOWC", "[II]"),  # the same skill under the same parent
    ("ISRT", "C-DD C-EDL S-SKL", "N-DLX", "SHOWC", "[  ]"),  # E040 is missing: inserted from its slice, then the skill
    ("ISRT", "C-DD C-EDL S-SKL", "N-DLX", "SHOWC", "[II]"),
]
LDL_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(LDL_ISRT_STEPS, 83)]


@E2E
def test_command_code_l_on_a_d_coded_parent_of_a_path_insert_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(LDL_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", QL + L_ISRT_D9 + LDL_ISRT_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + LDL_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + LDL_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: *CF on the C SSA of an ISRT, appended to DLICMD (so after Q82). IBM IMS 15.4 Application Programming APIs: Table 57
# allows C on the ISRT call and F on it too; "F command code": start the search at the first occurrence under the parent. The
# C SSA names the parent by its whole key path, so it is unique and F changes nothing: each call answers what the same call
# with *C answers (CPATH_ISRT_STEPS holds the *C twin). Written from that text before either runtime ran it.
CF_ISRT_STEPS = [
    ("ISRT", "C-FE2 S-SKL", "N-SK3", "SHOWC", "[  ]"),  # E002 had no skill
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S3GO"),
    ("ISRT", "C-FE2 S-SKL", "N-SK3", "SHOWC", "[II]"),  # the same skill again
    ("ISRT", "C-FX9 S-SKL", "N-SK3", "SHOWC", "[GE]"),  # no such parent
]
CF_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CF_ISRT_STEPS, 83)]
CF_ISRT_ITEMS = """       01  C-FE2.
           05 FILLER             PIC X(12) VALUE 'EMP     *CF('.
           05 FILLER             PIC X(8) VALUE 'D100E002'.
           05 FILLER             PIC X VALUE ')'.
       01  C-FX9.
           05 FILLER             PIC X(12) VALUE 'EMP     *CF('.
           05 FILLER             PIC X(8) VALUE 'D100E999'.
           05 FILLER             PIC X VALUE ')'.
"""


@E2E
def test_command_code_f_beside_c_on_an_isrt_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CF_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CL_ITEMS + CF_ISRT_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CF_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CF_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: U and V on an ISRT's C SSA. APIs Table 57 marks U and V for ISRT; "If you supply a U command code for a qualified SSA,
# IMS ignores the U" and V on a qualified SSA "is ignored for that level and for any higher level that contains a qualified
# SSA" (pp.211-212). The C SSA names every level's key (ASSUMPTION in I5: C counts as qualified), so each call answers as the
# same ISRT with *C. Written before either runtime ran it.
CUV_ISRT_STEPS = [
    ("ISRT", "C-UE2 S-SKL", "N-SK3", "SHOWC", "[  ]"),  # E002 had no skill
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S3GO"),
    ("ISRT", "C-VE2 S-SKL", "N-SK3", "SHOWC", "[II]"),  # the same skill again
    ("ISRT", "C-VX9 S-SKL", "N-SK3", "SHOWC", "[GE]"),  # no such parent
]
CUV_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CUV_ISRT_STEPS, 83)]
CUV_ISRT_ITEMS = """       01  C-UE2.
           05 FILLER             PIC X(12) VALUE 'EMP     *CU('.
           05 FILLER             PIC X(8) VALUE 'D100E002'.
           05 FILLER             PIC X VALUE ')'.
       01  C-VE2.
           05 FILLER             PIC X(12) VALUE 'EMP     *CV('.
           05 FILLER             PIC X(8) VALUE 'D100E002'.
           05 FILLER             PIC X VALUE ')'.
       01  C-VX9.
           05 FILLER             PIC X(12) VALUE 'EMP     *CV('.
           05 FILLER             PIC X(8) VALUE 'D100E999'.
           05 FILLER             PIC X VALUE ')'.
"""


@E2E
def test_command_codes_u_v_on_an_isrt_c_ssa_answer_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CUV_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CL_ITEMS + CUV_ISRT_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CUV_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CUV_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: P on an ISRT's C SSA. APIs Table 57 lists P and C for ISRT; P on a plain ISRT changes nothing modelled (I5), and the C SSA
# names the parent by its whole key path, so each call answers as the same ISRT with *C. Written before either runtime ran it.
CP_ISRT_STEPS = [
    ("ISRT", "C-PE2 S-SKL", "N-SK3", "SHOWC", "[  ]"),  # E002 had no skill
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S3GO"),
    ("ISRT", "C-PE2 S-SKL", "N-SK3", "SHOWC", "[II]"),  # the same skill again
    ("ISRT", "C-PX9 S-SKL", "N-SK3", "SHOWC", "[GE]"),  # no such parent
]
CP_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CP_ISRT_STEPS, 83)]
CP_ISRT_ITEMS = """       01  C-PE2.
           05 FILLER             PIC X(12) VALUE 'EMP     *CP('.
           05 FILLER             PIC X(8) VALUE 'D100E002'.
           05 FILLER             PIC X VALUE ')'.
       01  C-PX9.
           05 FILLER             PIC X(12) VALUE 'EMP     *CP('.
           05 FILLER             PIC X(8) VALUE 'D100E999'.
           05 FILLER             PIC X VALUE ')'.
"""


@E2E
def test_command_code_p_on_an_isrt_c_ssa_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CP_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CL_ITEMS + CP_ISRT_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CP_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CP_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: D on an ISRT's C SSA (`EMP *CD(key)` then the unqualified SKILL), appended to DLICMD (so after Q82). IBM IMS 15.4
# Application Programming APIs: Table 57 allows C and D on ISRT; "D command code": on a path insert the area holds each D-coded
# segment, then the last one ("IMS inserts the segments in the path that follow"); the C SSA is the path "qualified on their
# keys", so D codes the C segment's own level (the rule of D on any non-last SSA). An existing EMP is kept, a missing one is
# inserted from its slice (ASSUMPTION in I5, the same as D on an ordinary SSA). EMP and SKILL are 20 and 8 bytes.
# Written from that text before either runtime ran it.
CD_ISRT_STEPS = [
    ("ISRT", "C-DE2 S-SKL", "N-CDS", "SHOWC", "[  ]"),  # E002 exists and had no skill: kept, the skill goes in
    ("GU", "C-CE2 S-SKL", "IOA", "SHOW1", "[  ] S4ND"),
    ("ISRT", "C-DE2 S-SKL", "N-CDS", "SHOWC", "[II]"),  # the same skill again
    ("ISRT", "C-DX9 S-SKL", "N-CDX", "SHOWC", "[  ]"),  # E999 is missing: inserted from its slice, then the skill
    ("GU", "C-CX9", "IOA", "SHOW1", "[  ] E999NEW"),
    ("GU", "C-CX9 S-SKL", "IOA", "SHOW1", "[  ] S5X"),
]
CD_ISRT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CD_ISRT_STEPS, 83)]
CD_ISRT_ITEMS = """       01  C-DE2.
           05 FILLER             PIC X(12) VALUE 'EMP     *CD('.
           05 FILLER             PIC X(8) VALUE 'D100E002'.
           05 FILLER             PIC X VALUE ')'.
       01  C-DX9.
           05 FILLER             PIC X(12) VALUE 'EMP     *CD('.
           05 FILLER             PIC X(8) VALUE 'D100E999'.
           05 FILLER             PIC X VALUE ')'.
       01  N-CDS.
           05 FILLER             PIC X(20) VALUE 'E002BOB'.
           05 FILLER             PIC X(8) VALUE 'S4ND'.
       01  N-CDX.
           05 FILLER             PIC X(20) VALUE 'E999NEW'.
           05 FILLER             PIC X(8) VALUE 'S5X'.
"""


@E2E
def test_command_code_d_on_an_isrt_c_ssa_answers_the_same_on_both_runtimes(tmp_path):
    base = _cpath(CD_ISRT_STEPS)

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", CD_ISRT_ITEMS + "       LINKAGE SECTION.")(base(s))

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert _lines(cobol_out) == CMD_EXPECTED + CD_ISRT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + CD_ISRT_EXPECTED
    assert cobol_db == java_db


# #4893: *CL followed by a lower-level SSA on a get, appended to DLICMD (so after Q82). Same text as CL_STEPS plus "C command
# code": a path call may continue with SSAs for lower levels after the C SSA. The key is unique, so L changes nothing: each
# call answers what the same call with *C answers (GNP_CL_STEPS below holds the *C twin). Written before either runtime ran it.
CL_LOWER_STEPS = [
    ("GU", "C-LE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GN", "C-LE1 S-SKL", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GHU", "C-LE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),  # GHU: the hold lets the REPL through
    ("REPL", "", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GU", "C-LE9 S-SKL", "IOA", "SHOW1", "[GE]"),  # a key that names nothing
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-LE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),  # a GNP: the DEPT level is read from position
    ("GNP", "C-LE1 S-SKL", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "C-LE1 S-SKL", "IOA", "SHOW1", "[GE]"),  # E001 has no third skill
]
CL_LOWER_ITEMS = """       01  C-LE1.
           05 FILLER             PIC X(12) VALUE 'EMP     *CL('.
           05 FILLER             PIC X(8) VALUE 'D100E001'.
           05 FILLER             PIC X VALUE ')'.
       01  C-LE9.
           05 FILLER             PIC X(12) VALUE 'EMP     *CL('.
           05 FILLER             PIC X(8) VALUE 'D100E999'.
           05 FILLER             PIC X VALUE ')'.
"""


def _cl_lower():
    appended = _appended(CL_LOWER_STEPS, ())

    def edit(s: str) -> str:
        return appended(_swap("       LINKAGE SECTION.", CL_LOWER_ITEMS + "       LINKAGE SECTION.")(s))

    return edit


@E2E
def test_command_code_c_with_l_before_a_lower_ssa_answers_the_same_on_both_runtimes(tmp_path):
    expected = CMD_EXPECTED + [f"Q{q} {answer}" for q, (*_, answer) in enumerate(CL_LOWER_STEPS, 83)]
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_cl_lower())
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_cl_lower())
    assert _lines(cobol_out) == expected
    assert _lines(java_out) == expected
    assert cobol_db == java_db


@E2E
def test_a_qualified_command_code_l_on_a_lower_ssa_beside_c_of_an_isrt_is_refused_by_the_java_runtime_and_ggdli(
    tmp_path,
):
    inner = _cl(
        steps=[], then=("CALL 'CBLTDLI' USING F-ISRT PCB1 IOA C-CE2 C-EQL",)
    )  # #4893: a qualified L on an ISRT's object segment stays refused (the L rule, not the C one)
    why = "the command code L other than on an SSA of a GU or an ISRT's parent"

    def edit(s: str) -> str:
        return _swap("       LINKAGE SECTION.", QL + "       LINKAGE SECTION.")(inner(s))

    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in e.value.stderr.decode("utf-8")


# #4893: command code C followed by a lower-level SSA on a GNP / GHNP. IBM IMS 15.4 Application Programming APIs, "C command
# code": the key is the SSAs of the path to the segment "qualified on their keys", and a path call may continue with SSAs
# for lower levels (the ILLNESS *C(key) then TREATMNT example); GNP: SSAs for levels above the parent must be satisfied by
# position, else GE with position unchanged. Written from that text before either runtime ran it.
GNP_CL_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("GNP", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "C-CE1 S-SKL", "IOA", "SHOW1", "[GE]"),  # E001 has no third skill, and the search stays under D100
    # the key's DEPT level is not the parent: GE whatever follows
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-CE3 S-SKL", "IOA", "SHOW1", "[GE]"),
    # GHNP: the segment is held, so the REPL goes through
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHNP", "C-CE1 S-SKL", "IOA", "SHOW1", "[  ] S1COBOL"),
    ("REPL", "", "IOA", "SHOW1", "[  ] S1COBOL"),
]
CE1 = """       01  C-CE1.
           05 FILLER             PIC X(11) VALUE 'EMP     *C('.
           05 FILLER             PIC X(8) VALUE 'D100E001'.
           05 FILLER             PIC X VALUE ')'.
"""


def _gnp_cl():
    appended = _appended(GNP_CL_STEPS, ())

    def edit(s: str) -> str:
        s = _swap("       LINKAGE SECTION.", CE1 + CS3 + "       LINKAGE SECTION.")(s)
        return appended(_swap("       01  F-GHU ", "       01  F-GHNP PIC X(4) VALUE 'GHNP'.\n       01  F-GHU ")(s))

    return edit


@E2E
def test_command_code_c_before_a_lower_ssa_on_a_gnp_answers_the_same_on_both_runtimes(tmp_path):
    expected = CMD_EXPECTED + [f"Q{q} {answer}" for q, (*_, answer) in enumerate(GNP_CL_STEPS, 83)]
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_gnp_cl())
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_gnp_cl())
    assert _lines(cobol_out) == expected
    assert _lines(java_out) == expected
    assert cobol_db == java_db


def _gnp_c(then: tuple[str, ...] = ()):
    appended = _appended(GNP_C_STEPS, then)

    def edit(s: str) -> str:
        s = _swap("       LINKAGE SECTION.", CS3 + "       LINKAGE SECTION.")(s)
        return appended(_swap("       01  F-GHU ", "       01  F-GHNP PIC X(4) VALUE 'GHNP'.\n       01  F-GHU ")(s))

    return edit


@E2E
def test_command_code_c_alone_on_a_gnp_answers_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_gnp_c())
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_gnp_c())
    assert _lines(cobol_out) == CMD_EXPECTED + GNP_C_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + GNP_C_EXPECTED
    assert cobol_db == java_db


@E2E
@pytest.mark.parametrize(
    "then, why",
    [
        # parent is E001 and the key's object is an EMP: not below the parent
        (
            (
                "CALL 'CBLTDLI' USING F-GU PCB1 IOA S-DEPT S-EMP",
                "CALL 'CBLTDLI' USING F-GNP PCB1 IOA C-CE2",
            ),
            "a GNP whose SSAs name a segment outside its parent",
        ),
        (
            ("CALL 'CBLTDLI' USING F-GNP PCB1 IOA C-CE1 S-SKF",),
            "the command code C beside another SSA with a command code",  # F on a lower SSA after C (L is #4893, CLP_LOWER_STEPS)
        ),
    ],
    ids=["object-at-parent-level", "lower-ssa-with-code"],
)
def test_an_unmodelled_c_on_a_gnp_is_refused_by_both_runtimes(tmp_path, then, why):
    base = _gnp_c(then=then)

    def edit(s: str) -> str:
        return base(_swap("       LINKAGE SECTION.", CE1 + CF_LOWER_ITEM + "       LINKAGE SECTION.")(s))

    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in e.value.stderr.decode("utf-8")


# #10081: IBM, "A database record can contain a maximum of 255 segment types" (Database Administration)
def _types(db: str, parent: str, first: int, last: int) -> tuple[list[str], list[str]]:
    """dbd.cfg SEGM and FIELD lines: segment types T<first>..T<last> under `parent`, each 4 bytes, all sequence field."""
    names = [f"T{i:03d}" for i in range(first, last + 1)]
    return ([f"SEGM {db} {n} {parent} 4" for n in names], [f"FIELD {db} {n} K 1 4 C S" for n in names])


def _widened(n: int):
    """LVLDBD with `n` segment types."""

    def stated(dli: Path) -> None:
        lines = (dli / "dbd.cfg").read_text().splitlines()
        segm, field = _types("LVLDBD", "DEPT", 5, n)
        out = [ln for ln in lines if not ln.startswith("FIELD")] + segm
        out += [ln for ln in lines if ln.startswith("FIELD")] + field
        (dli / "dbd.cfg").write_text("\n".join(out) + "\n", encoding="ascii")

    return stated


def _second_database(n: int):
    """A database BIG of `n` segment types beside LVLDBD, no PCB on it, its first and last type seeded."""

    def stated(dli: Path) -> None:
        segm, field = _types("BIG", "T001", 2, n)
        root_segm, root_field = _types("BIG", "0", 1, 1)
        with (dli / "dbd.cfg").open("a", encoding="ascii") as f:
            f.write("\n".join(["DBD BIG", *root_segm, *segm, *root_field, *field]) + "\n")
        (dli / "seed.BIG").write_bytes(_segment("T001", b"R001") + _segment(f"T{n:03d}", b"L001"))

    return stated


@E2E
@pytest.mark.parametrize("types", [65, 255])
def test_a_database_of_up_to_255_segment_types_answers_the_same_on_both_runtimes(tmp_path, types):
    last = _segment(f"T{types:03d}", b"LAST")
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", SEED + last, prog="DLICMD", stated=_widened(types))
    java_out, java_db = _java_side(tmp_path / "java", SEED + last, prog="DLICMD", stated=_widened(types))
    assert _lines(cobol_out) == _lines(java_out) == CMD_EXPECTED
    assert cobol_db == java_db
    assert cobol_db.count(last) == 1  # the type past the old cap was stored and written back


@E2E
def test_the_segment_type_limit_is_each_databases_not_the_runs(tmp_path):
    stated = _second_database(200)  # 204 types in the run
    cobol_out, _ = _cobol_side(tmp_path / "cobol", prog="DLICMD", stated=stated)
    java_out, _ = _java_side(tmp_path / "java", prog="DLICMD", stated=stated)
    assert _lines(cobol_out) == _lines(java_out) == CMD_EXPECTED
    seed = (tmp_path / "cobol" / "dli" / "seed.BIG").read_bytes()
    assert (tmp_path / "cobol" / "dliout" / "BIG.out").read_bytes() == seed
    assert (tmp_path / "java" / "dliout" / "BIG.out").read_bytes() == seed


@E2E
@pytest.mark.parametrize("stated", [_widened(256), _second_database(256)], ids=["first-database", "second-database"])
def test_a_256th_segment_type_is_refused_by_both_runtimes(tmp_path, stated):
    why = "more than 255 segment types in a database"
    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", stated=stated)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", stated=stated)
    assert why in (e.value.stderr or b"").decode("utf-8")


# #10081: IBM, at most 255 fields on a segment type and 1000 in a database (DBD generation, FIELD statements)
def _padding(db: str, segment: str, count: int) -> list[str]:
    return [f"FIELD {db} {segment} P{i:04d} 1 1 C -" for i in range(count)]


def _fields(**totals: int):
    """LVLDBD with each named segment type padded to that many FIELDs. The padding is stated before the real fields, so
    the keys DLICMD qualifies on are the table's last entries, and a segment's FIELD lines are not adjacent."""

    def stated(dli: Path) -> None:
        lines = (dli / "dbd.cfg").read_text().splitlines()
        real = [ln for ln in lines if ln.startswith("FIELD")]
        padding = []
        for segment, total in totals.items():
            padding += _padding("LVLDBD", segment, total - sum(ln.split()[2] == segment for ln in real))
        out = [ln for ln in lines if not ln.startswith("FIELD")] + padding + real
        (dli / "dbd.cfg").write_text("\n".join(out) + "\n", encoding="ascii")

    return stated


# 1000 in the database, whatever DLICMD's own four segment types already state
FULL = {"DEPT": 255, "EMP": 255, "SKILL": 255, "PROJ": 235}


def _fields_in_a_second_database(*totals: int):
    """A database BIG beside LVLDBD, no PCB on it: segment type T<i> holds totals[i] FIELDs, the sequence field one."""

    def stated(dli: Path) -> None:
        segm, field = _types("BIG", "T001", 2, len(totals))
        root_segm, root_field = _types("BIG", "0", 1, 1)
        padding = [ln for i, n in enumerate(totals, 1) for ln in _padding("BIG", f"T{i:03d}", n - 1)]
        with (dli / "dbd.cfg").open("a", encoding="ascii") as f:
            f.write("\n".join(["DBD BIG", *root_segm, *segm, *padding, *root_field, *field]) + "\n")

    return stated


def _both(*edits):
    def stated(dli: Path) -> None:
        for one in edits:
            one(dli)

    return stated


@E2E
@pytest.mark.parametrize(
    "stated",
    [_fields(DEPT=255), _fields(**FULL), _both(_fields(**FULL), _fields_in_a_second_database(255, 255, 255, 235))],
    ids=["255-in-a-segment-type", "1000-in-a-database", "2000-in-the-run"],
)
def test_the_fields_ibm_allows_answer_the_same_on_both_runtimes(tmp_path, stated):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", stated=stated)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", stated=stated)
    assert _lines(cobol_out) == _lines(java_out) == CMD_EXPECTED
    assert cobol_db == java_db


@E2E
@pytest.mark.parametrize(
    "stated, why",
    [
        (_fields(DEPT=256), "more than 255 fields in a segment type"),
        (_fields(PROJ=256), "more than 255 fields in a segment type"),
        (_fields_in_a_second_database(1, 256), "more than 255 fields in a segment type"),
        (_fields(**{**FULL, "PROJ": 236}), "more than 1000 fields in a database"),
        (_fields_in_a_second_database(255, 255, 255, 236), "more than 1000 fields in a database"),
        (_fields(NOSUCH=1), "a FIELD on a segment the DBD does not define"),
    ],
    ids=["256th-root", "256th-dependent", "256th-second-database", "1001st", "1001st-second-database", "no-segment"],
)
def test_fields_past_ibms_limits_are_refused_by_both_runtimes(tmp_path, stated, why):
    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", stated=stated)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", stated=stated)
    assert why in (e.value.stderr or b"").decode("utf-8")


# #4893: command code L on a qualified last SSA of a GU / GHU below the root, calls appended to DLICMD (so after Q82; D100
# then holds E001, E002 and E011, D200 holds E003 and E004). IBM IMS 13 Application Programming APIs (SC19-3647-04), "L
# command code", p. 218: "the last segment occurrence that satisfies the SSA"; "Using L with GU, GN, and GNP indicates to
# IMS that you want the last occurrence of the segment type that satisfies the qualification you have provided. The
# qualification is the segment type or the qualification statement of the SSA." Table 52 lists L for GU / GHU. Written
# from that text before either runtime ran it.
L_QUAL_STEPS = [
    # neither the first that satisfies (E001) nor the last twin (E011)
    ("GU", "S-DEPT Q-ELT", "IOA", "SHOW1", "[  ] E002BOB"),
    # parentage is the segment found: E002 has no dependents (E001 has two skills)
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # under the parent the path found: D100 has no EMP in E003..E009, D200 has two
    ("GU", "S-DEPT Q-ERNG", "IOA", "SHOW1", "[  ] E004DAVE"),
    # IBM's example shape, a qualified parent and then L: the last EMP of D200 below E004
    ("GU", "C-DQ Q-ELF", "IOA", "SHOW1", "[  ] E003CAROL"),
    ("GU", "S-DEPT Q-ENONE", "IOA", "SHOW1", "[GE]"),
    # GHU: the hold is on the segment L chose
    ("GHU", "S-DEPT Q-ELT", "IOA", "SHOW1", "[  ] E002BOB"),
    ("REPL", "", "IOA", "SHOW1", "[  ] E002BOB"),
]
L_QUAL_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_QUAL_STEPS, 83)]


def _ssa(name: str, head: str, *terms: tuple[str, str]) -> str:
    """A 01-level SSA on EMPNO: `head` is the segment and codes, each term (operator, value), joined by &."""
    parts = [head + "("]
    for i, (op, value) in enumerate(terms):
        parts += (["&"] if i else []) + ["EMPNO   ", op, value]
    return f"       01  {name}.\n" + "".join(
        f"           05 FILLER             PIC X({len(p)}) VALUE '{p}'.\n" for p in [*parts, ")"]
    )


L_QUAL_SSAS = "".join([
    _ssa("Q-ELT", "EMP     *L", (" <", "E011")),
    _ssa("Q-ERNG", "EMP     *L", (">=", "E003"), ("<=", "E009")),
    _ssa("Q-ELF", "EMP     *L", (" <", "E004")),
    _ssa("Q-ENONE", "EMP     *L", (" =", "E999")),
])  # fmt: skip


def _l_qual(s: str) -> str:
    s = _appended(L_QUAL_STEPS)(s)
    return _swap("       LINKAGE SECTION.", L_QUAL_SSAS + "       LINKAGE SECTION.")(s)


@E2E
def test_command_code_l_on_a_qualified_ssa_takes_the_last_that_satisfies_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_qual)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_qual)
    assert _lines(cobol_out) == CMD_EXPECTED + L_QUAL_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_QUAL_EXPECTED
    assert cobol_db == java_db


# #4893: command code L on an unqualified last SSA of a GN / GHN below the root, calls appended to DLICMD (so after Q82:
# D100 holds EMPs E001, E002, E011; D200 E003, E004, E030; D400 E010; D500 E020). IBM IMS 15.4 Application Programming
# APIs, command-code table (Table 57), allows L on every get; IMS 13 (SC19-3647-04), "L command code", p. 218: "Using L
# with GU, GN, and GNP indicates to IMS that you want the last occurrence of the segment type that satisfies the
# qualification you have provided. The qualification is the segment type or the qualification statement of the SSA."
# Written from that text before either runtime ran it.
L_GN_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    # going forward the first EMP is E001; L takes the last of its twins
    ("GN", "C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    # parentage and position are on the segment L chose: E011 has no dependents, and the next EMP is under D200
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    ("GN", "S-EMP", "IOA", "SHOW1", "[  ] E003CAROL"),
    # from inside a twin chain: the last one under the same parent, not the next one (E004)
    ("GN", "C-EL", "IOA", "SHOW1", "[  ] E030CY"),
    # then the next parent that has one (D300 has none), then the next, then the end of the database
    ("GN", "C-EL", "IOA", "SHOW1", "[  ] E010ZED"),
    ("GN", "C-EL", "IOA", "SHOW1", "[  ] E020DEE"),
    ("GN", "C-EL", "IOA", "SHOW1", "[GB]"),
    # GHN under a parent SSA: the hold is on the segment L chose
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "S-DEPT C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    ("REPL", "", "IOA", "SHOW1", "[  ] E011ABEL"),
]
L_GN_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_GN_STEPS, 83)]


def _l_gn(s: str) -> str:
    return _appended(L_GN_STEPS)(s)


@E2E
def test_command_code_l_on_a_gn_takes_the_last_twin_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_gn)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_gn)
    assert _lines(cobol_out) == CMD_EXPECTED + L_GN_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_GN_EXPECTED
    assert cobol_db == java_db


# #4893: command code L on an unqualified last SSA of a GNP / GHNP, calls appended to DLICMD (so after Q82). IBM IMS
# 13 Application Programming APIs (SC19-3647-04), "L command code", p. 218: "Using L with GU, GN, and GNP indicates to
# IMS that you want the last occurrence of the segment type that satisfies the qualification you have provided. The
# qualification is the segment type or the qualification statement of the SSA."; the GNP search stays below the parent
# (APIs p.208). Written from that text before either runtime ran it.
L_GNP_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    # the first EMP below D100 is E001; L takes the last of its twins
    ("GNP", "C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    # parentage is still D100; E011 has no dependents, so the next one is another type at the EMP level
    ("GNP", "", "IOA", "SHOW1", "[GK] P1ALPHA"),
    # from inside the twin chain: the next EMP found going forward is E002, and L takes the last twin, E011
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "S-EMP", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GNP", "C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    # a lower parent: the last SKILL under the EMP, then nothing more below it
    ("GU", "S-DEPT S-EMP", "IOA", "SHOW1", "[  ] E001NEWNM"),
    ("GNP", "C-SKL", "IOA", "SHOW1", "[  ] S2JAVA"),
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # GHNP: the hold is on the segment L chose
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHNP", "C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    ("REPL", "", "IOA", "SHOW1", "[  ] E011ABEL"),
]
L_GNP_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_GNP_STEPS, 83)]


def _l_gnp(s: str) -> str:
    s = _swap("       01  F-GHU ", "       01  F-GHNP PIC X(4) VALUE 'GHNP'.\n       01  F-GHU ")(s)
    return _appended(L_GNP_STEPS)(s)


@E2E
def test_command_code_l_on_a_gnp_takes_the_last_twin_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_gnp)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_gnp)
    assert _lines(cobol_out) == CMD_EXPECTED + L_GNP_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_GNP_EXPECTED
    assert cobol_db == java_db


# #4893: command code L on a qualified last SSA of a GN / GHN / GNP / GHNP below the root, calls appended to DLICMD (so
# after Q82; D100 holds E001, E002, E011; D200 E003, E004, E030; D400 E010; D500 E020). IBM IMS 13 Application
# Programming APIs (SC19-3647-04), "L command code", p. 218: "Using L with GU, GN, and GNP indicates to IMS that you want
# the last occurrence of the segment type that satisfies the qualification you have provided. The qualification is the
# segment type or the qualification statement of the SSA." Written from that text before either runtime ran it.
L_QGN_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    # going forward the first EMP below E011 is E001; L takes the last twin that satisfies, E002 (not E011)
    ("GN", "Q-ELT", "IOA", "SHOW1", "[  ] E002BOB"),
    # parentage is the segment found: E002 has no dependents
    ("GNP", "", "IOA", "SHOW1", "[GE]"),
    # the first EMP in E003..E009 going forward is E003 (D200); the last that satisfies under D200 is E004
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "Q-ERNG", "IOA", "SHOW1", "[  ] E004DAVE"),
    # a qualified GN that finds nothing stays refused by name (not modelled, whatever the command code)
    # a GNP stays below the parent: D100's first EMP below E011 is E001, the last that satisfies is E002, then no more
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "Q-ELT", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GNP", "Q-ELT", "IOA", "SHOW1", "[GE]"),
    # GHN / GHNP: the hold is on the segment L chose
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "Q-ELT", "IOA", "SHOW1", "[  ] E002BOB"),
    ("REPL", "", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHNP", "Q-ELT", "IOA", "SHOW1", "[  ] E002BOB"),
    ("REPL", "", "IOA", "SHOW1", "[  ] E002BOB"),
]
L_QGN_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_QGN_STEPS, 83)]


def _l_qgn(s: str) -> str:
    s = _swap("       01  F-GHU ", "       01  F-GHNP PIC X(4) VALUE 'GHNP'.\n       01  F-GHU ")(s)
    s = _appended(L_QGN_STEPS)(s)
    return _swap("       LINKAGE SECTION.", L_QUAL_SSAS + "       LINKAGE SECTION.")(s)


@E2E
def test_command_code_l_on_a_qualified_gn_gnp_takes_the_last_that_satisfies_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_qgn)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_qgn)
    assert _lines(cobol_out) == CMD_EXPECTED + L_QGN_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_QGN_EXPECTED
    assert cobol_db == java_db


# #4893: command code L beside U or V, calls appended to DLICMD (so after Q82; D100 holds E001, E002, E011; D200 E003,
# E004, E030). IBM IMS 13 Application Programming APIs (SC19-3647-04), "L command code", p. 218: L takes "the last
# occurrence of the segment type that satisfies the qualification you have provided". ASSUMPTION (register I5): the text
# read does not mention U or V beside L; U / V qualify their own levels by the current position, so they join the
# qualification and L takes the last twin that satisfies all of it. Written before either runtime ran it.
L_CURRENT_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    # U on the DEPT the position is on: the last EMP below D100, and a qualified L: the last that satisfies
    ("GU", "C-DU C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    ("GU", "C-DU Q-ELT", "IOA", "SHOW1", "[  ] E002BOB"),
    ("GU", "C-DV C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    # a GN from the DEPT: its first EMP going forward is E001, and L takes the last twin, E011
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-DU C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-DU Q-ELT", "IOA", "SHOW1", "[  ] E002BOB"),
    # the position moves to D200: U follows it
    ("GU", "C-DQ", "IOA", "SHOW1", "[  ] D200OPS"),
    ("GU", "C-DU C-EL", "IOA", "SHOW1", "[  ] E030CY"),
    ("GU", "C-DU Q-ELF", "IOA", "SHOW1", "[  ] E003CAROL"),
    # GHU: the hold is on the segment L chose
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHU", "C-DU C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    ("REPL", "", "IOA", "SHOW1", "[  ] E011ABEL"),
]
L_CURRENT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_CURRENT_STEPS, 83)]


def _l_current(s: str) -> str:
    s = _swap("       01  F-GHU ", "       01  F-GHNP PIC X(4) VALUE 'GHNP'.\n       01  F-GHU ")(s)
    s = _appended(L_CURRENT_STEPS)(s)
    return _swap("       LINKAGE SECTION.", L_QUAL_SSAS + "       LINKAGE SECTION.")(s)


@E2E
def test_command_code_l_beside_u_or_v_takes_the_last_twin_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_current)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_current)
    assert _lines(cobol_out) == CMD_EXPECTED + L_CURRENT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_CURRENT_EXPECTED
    assert cobol_db == java_db


# #4893: command code P on an ISRT, calls appended to DLICMD (so after Q82). Written from IBM IMS 15.4 Application
# Programming APIs before either runtime ran it: Table 57 "Command codes and related calls" marks P for ISRT, so IMS
# accepts it on the parent SSA or on the object segment's own SSA, and the insert is the one without P. Where IMS leaves
# parentage after an ISRT is not stated in the text read, so both runtimes leave it open (a GNP after it is refused).
ISRT_P_STEPS = [
    ("ISRT", "C-DQ C-EP", "N-PE", "SHOWC", "[  ]"),  # P on the object segment's SSA
    ("GU", "C-DQ C-EL", "IOA", "SHOW1", "[  ] E060PAT"),
    ("ISRT", "C-DQ C-EP", "N-PE", "SHOWC", "[II]"),  # the same key again
    ("ISRT", "C-DQP S-EMP", "N-PF", "SHOWC", "[  ]"),  # P on the parent SSA
    ("GU", "C-DQ C-EL", "IOA", "SHOW1", "[  ] E061PAT"),
    ("ISRT", "C-DQP S-EMP", "N-PF", "SHOWC", "[II]"),
]
ISRT_P_ITEMS = """       01  N-PE                  PIC X(20) VALUE 'E060PAT'.
       01  N-PF                  PIC X(20) VALUE 'E061PAT'.
"""


def _isrt_p(s: str) -> str:
    s = _swap("       LINKAGE SECTION.", ISRT_P_ITEMS + "       LINKAGE SECTION.")(s)
    status_only = "       SHOWC.\n           DISPLAY 'Q' W-Q ' [' P1-STATUS ']'.\n"
    return _appended(ISRT_P_STEPS)(_swap("       SHOW1.\n", status_only + "       SHOW1.\n")(s))


@E2E
def test_command_code_p_on_an_isrt_answers_the_same_on_both_runtimes(tmp_path):
    expected = CMD_EXPECTED + [f"Q{q} {answer}" for q, (*_, answer) in enumerate(ISRT_P_STEPS, 83)]
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_isrt_p)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_isrt_p)
    assert _lines(cobol_out) == expected
    assert _lines(java_out) == expected
    assert cobol_db == java_db


# #4893: command code L on a root SSA of a GN / GHN, calls appended to DLICMD (so after Q82). IBM IMS 13 Application
# Programming APIs (SC19-3647-04), "L command code", p. 206: "IMS disregards L at the root level", so the call is the plain
# GN: the next DEPT going forward, not the last one. A GU / GHU on a root SSA likewise answers the first root that satisfies
# it (unqualified or qualified), not the last (this slice; it had answered the last root, register I5 DIFFERS).
# Written from that text before either runtime ran it.
L_ROOT_SSAS = """       01  C-DGE.
           05 FILLER             PIC X(11) VALUE 'DEPT    *L('.
           05 FILLER             PIC X(8) VALUE 'DEPTNO'.
           05 FILLER             PIC X(2) VALUE '>='.
           05 FILLER             PIC X(4) VALUE 'D200'.
           05 FILLER             PIC X VALUE ')'.
"""
L_ROOT_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-DL", "IOA", "SHOW1", "[  ] D200OPS"),
    ("GN", "C-DL", "IOA", "SHOW1", "[  ] D300HR"),
    # qualified: the first DEPT from D100 going forward with DEPTNO >= D200 is D200, not the last such (D500)
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "C-DGE", "IOA", "SHOW1", "[  ] D200OPS"),
    ("GN", "C-DGE", "IOA", "SHOW1", "[  ] D300HR"),
    # GHN: the hold is on the segment found
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GHN", "C-DL", "IOA", "SHOW1", "[  ] D200OPS"),
    ("REPL", "", "IOA", "SHOW1", "[  ] D200OPS"),
    # GU / GHU: the first root, not the last (D300); qualified: the first with DEPTNO >= D200 (D200), not the last (D500)
    ("GU", "C-DL", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GU", "C-DGE", "IOA", "SHOW1", "[  ] D200OPS"),
    ("GHU", "C-DGE", "IOA", "SHOW1", "[  ] D200OPS"),
    ("REPL", "", "IOA", "SHOW1", "[  ] D200OPS"),
]
L_ROOT_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_ROOT_STEPS, 83)]


def _l_root(s: str) -> str:
    s = _appended(L_ROOT_STEPS)(s)
    return _swap("       LINKAGE SECTION.", L_ROOT_SSAS + "       LINKAGE SECTION.")(s)


@E2E
def test_command_code_l_on_a_root_ssa_of_a_get_is_disregarded_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_root)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_root)
    assert _lines(cobol_out) == CMD_EXPECTED + L_ROOT_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_ROOT_EXPECTED
    assert cobol_db == java_db


# #4893: command code L on an SSA before the last of a GU / GHU, calls appended to DLICMD (after Q82). IBM IMS 15.4
# Application Programming APIs, "L command code" (p. 206): L "indicates that you want to retrieve the last segment occurrence
# that satisfies the SSA"; "IMS disregards L at the root level". The database after Q82 holds D100 (E001, E002, E011, P1),
# D200 (E003 with S1DB2, E004, E030 with S8X), D300, D400 and D500. The text does not say what a lower level that finds
# nothing under the L twin does: both runtimes try the next twin of a level above, never another twin of an L level
# (register I5, ASSUMPTION). Written from that text before either runtime ran it.
L_MID_SSAS = """       01  C-SK1.
           05 FILLER             PIC X(11) VALUE 'SKILL   *-('.
           05 FILLER             PIC X(8) VALUE 'SKCODE'.
           05 FILLER             PIC X(2) VALUE ' ='.
           05 FILLER             PIC X(2) VALUE 'S1'.
           05 FILLER             PIC X VALUE ')'.
"""
L_MID_STEPS = [
    ("GU", "C-DQ S-EMP S-SKL", "IOA", "SHOW1", "[  ] S1DB2"),  # no L: the first EMP under D200 with a skill
    ("GU", "C-DQ C-EL S-SKL", "IOA", "SHOW1", "[  ] S8X"),  # L: the last EMP under D200 (E030), its skill
    ("GHU", "C-DQ C-EL S-SKL", "IOA", "SHOW1", "[  ] S8X"),
    ("GU", "C-DQ S-EMP C-SK1", "IOA", "SHOW1", "[  ] S1DB2"),  # S1 is under E003
    # L fixes E030, which has no S1: no other EMP is tried, so GE, and the PCB names the deepest level found (EMP)
    ("GU", "C-DQ C-EL C-SK1", "IOA", "SHOWS", "[GE] EMP"),
    # IBM disregards L on the root SSA: the first DEPT, then its last EMP
    ("GU", "C-DL C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),
    # a level above the L twin is tried again: D100's last EMP (E011) has no skill, so the next DEPT's is
    ("GU", "S-DEPT C-EL S-SKL", "IOA", "SHOW1", "[  ] S8X"),
]
L_MID_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_MID_STEPS, 83)]


def _l_mid(s: str) -> str:
    s = _appended(L_MID_STEPS)(s)
    return _swap("       LINKAGE SECTION.", L_MID_SSAS + "       LINKAGE SECTION.")(s)


@E2E
def test_command_code_l_before_the_last_ssa_of_a_gu_answers_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_mid)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_mid)
    assert _lines(cobol_out) == CMD_EXPECTED + L_MID_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_MID_EXPECTED
    assert cobol_db == java_db


# #4893: command code L before the last SSA of a GU beside U / V, calls appended to DLICMD (after Q82). IBM IMS 15.4 APIs,
# "L command code", p. 206: L selects "the last segment occurrence that satisfies the SSA"; "U command code": the search is
# restricted to the dependents of the segment at the level of the U SSA that the current position is on; "V command code": the
# same for that level and every level above. So the L level takes the last twin and the U / V level must be the position's:
# with U the call finds nothing (GE, the PCB naming the deepest level found) when the position is not under that last twin, and
# no other twin of an L level is tried; with V the levels above are qualified by the position too, so L picks the last twin
# that satisfies that, the position's own (register I5, ASSUMPTION). D200 holds E003 (S1DB2), E004 and E030 (S8X). Written from
# that text before either runtime ran it. A GN / GNP keeps L before U / V refused.
L_MID_UV_STEPS = [
    ("GU", "C-DQ S-EMP S-SKL", "IOA", "SHOW1", "[  ] S1DB2"),  # position: E003's skill
    ("GU", "C-DQ C-EL S-SKU", "IOA", "SHOWS", "[GE] EMP"),  # L fixes E030; U wants E003's skill
    ("GU", "C-DQ C-EL S-SKL", "IOA", "SHOW1", "[  ] S8X"),  # position: E030's skill
    ("GU", "C-DQ C-EL S-SKU", "IOA", "SHOW1", "[  ] S8X"),  # the position is under E030: found
    ("GU", "C-DQ C-EL S-SKV", "IOA", "SHOW1", "[  ] S8X"),  # V: the position, found
    ("GU", "C-DQ S-EMP S-SKL", "IOA", "SHOW1", "[  ] S1DB2"),
    # V qualifies the EMP level by the position too, so the one twin that satisfies it is E003, which L then picks (not the last EMP)
    ("GU", "C-DQ C-EL S-SKV", "IOA", "SHOW1", "[  ] S1DB2"),
]
L_MID_UV_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_MID_UV_STEPS, 83)]


def _l_mid_uv(s: str) -> str:
    s = _appended(L_MID_UV_STEPS)(s)
    return _swap("       LINKAGE SECTION.", CUV_LOW_ITEMS + "       LINKAGE SECTION.")(s)


@E2E
def test_command_code_l_before_u_v_on_a_gu_answers_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_mid_uv)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_mid_uv)
    assert _lines(cobol_out) == CMD_EXPECTED + L_MID_UV_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_MID_UV_EXPECTED
    assert cobol_db == java_db


# #4893: command code L before the last SSA of a GN / GHN, calls appended to DLICMD (after Q82). A GN from the start of the
# database (after a GB) searches the whole database, as a GU does, so the walk of L_MID_STEPS applies (IMS 15.4 APIs, "L
# command code", p. 206: "the last segment occurrence that satisfies the SSA"; "IMS disregards L at the root level").
# With position elsewhere the text does not say which twin L picks, so both runtimes refuse it by name (register I5).
# Written from that text before either runtime ran it.
L_MID_GN_STEPS = [
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[  ] P1ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[GB]"),  # position is now the start of the database
    ("GN", "C-DQ C-EL S-SKL", "IOA", "SHOW1", "[  ] S8X"),  # D200's last EMP (E030), its skill
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[  ] P1ALPHA"),
    ("GN", "S-PROJ", "IOA", "SHOW1", "[GB]"),
    ("GHN", "C-DL C-EL", "IOA", "SHOW1", "[  ] E011ABEL"),  # L at the root disregarded: the first DEPT, its last EMP
    ("REPL", "", "IOA", "SHOW1", "[  ] E011ABEL"),
]
L_MID_GN_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_MID_GN_STEPS, 83)]


def _l_mid_gn(s: str) -> str:
    s = _appended(L_MID_GN_STEPS)(s)
    return _swap("       LINKAGE SECTION.", L_MID_SSAS + "       LINKAGE SECTION.")(s)


@E2E
def test_command_code_l_before_the_last_ssa_of_a_gn_from_the_start_answers_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_mid_gn)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_mid_gn)
    assert _lines(cobol_out) == CMD_EXPECTED + L_MID_GN_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_MID_GN_EXPECTED
    assert cobol_db == java_db


@E2E
def test_command_code_l_before_the_last_ssa_of_a_gn_not_at_the_start_is_refused_by_name_on_both_runtimes(tmp_path):
    why = "the command code L before the last SSA of a GN / GHN unless position is the start of the database"

    def edit(s: str) -> str:
        return _appended([("GU", "S-DEPT", "IOA", "SHOW1", ""), ("GN", "C-DQ C-EL S-SKL", "IOA", "SHOW1", "")])(s)

    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in (e.value.stderr or b"").decode("utf-8")


# #4893: command code L before the last SSA of a GNP / GHNP, calls appended to DLICMD (after Q82). With position at the
# parent itself (nothing read under it yet) a GNP searches all the parent's dependents, as a GU does the database, so the
# walk of L_MID_STEPS applies under the parent (IMS 15.4 APIs, "L command code", p. 206: "the last segment occurrence that
# satisfies the SSA"; "the qualification" is the SSA; GNP "searches for the next segment under the established parent").
# D200 holds E003 (S1DB2), E004 and E030 (S8X). Written from that text before either runtime ran it.
L_MID_GNP_STEPS = [
    ("GU", "C-DQ", "IOA", "SHOW1", "[  ] D200OPS"),
    ("GNP", "S-EMP S-SKL", "IOA", "SHOW1", "[  ] S1DB2"),  # no L: the first EMP with a skill
    ("GU", "C-DQ", "IOA", "SHOW1", "[  ] D200OPS"),
    ("GNP", "C-EL S-SKL", "IOA", "SHOW1", "[  ] S8X"),  # L: D200's last EMP (E030), its skill
    ("GU", "C-DQ", "IOA", "SHOW1", "[  ] D200OPS"),
    ("GHNP", "C-EL S-SKL", "IOA", "SHOW1", "[  ] S8X"),
    ("GU", "C-DQ", "IOA", "SHOW1", "[  ] D200OPS"),
    # L fixes E030, which has no S1: no other EMP is tried, so GE, and the PCB holds the parent's feedback
    ("GNP", "C-EL C-SK1", "IOA", "SHOWS", "[GE] DEPT"),
    # D100's last EMP (E011) has no skill: GE as well
    ("GU", "S-DEPT", "IOA", "SHOW1", "[  ] D100ALPHA"),
    ("GNP", "C-EL S-SKL", "IOA", "SHOW1", "[GE]"),
]
L_MID_GNP_EXPECTED = [f"Q{q} {answer}" for q, (*_, answer) in enumerate(L_MID_GNP_STEPS, 83)]


def _l_mid_gnp(s: str) -> str:
    s = _appended(L_MID_GNP_STEPS)(s)
    s = _swap("       01  F-GHU ", "       01  F-GHNP PIC X(4) VALUE 'GHNP'.\n       01  F-GHU ")(s)
    return _swap("       LINKAGE SECTION.", L_MID_SSAS + "       LINKAGE SECTION.")(s)


@E2E
def test_command_code_l_before_the_last_ssa_of_a_gnp_at_its_parent_answers_the_same_on_both_runtimes(tmp_path):
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=_l_mid_gnp)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", edit=_l_mid_gnp)
    assert _lines(cobol_out) == CMD_EXPECTED + L_MID_GNP_EXPECTED
    assert _lines(java_out) == CMD_EXPECTED + L_MID_GNP_EXPECTED
    assert cobol_db == java_db


@E2E
def test_command_code_l_before_the_last_ssa_of_a_gnp_that_has_read_under_its_parent_is_refused_by_name(tmp_path):
    why = "the command code L before the last SSA of a GNP / GHNP unless position is the parent itself"

    def edit(s: str) -> str:
        steps = [("GU", "C-DQ", "IOA", "SHOW1", ""), ("GNP", "", "IOA", "SHOW1", ""),
                 ("GNP", "C-EL S-SKL", "IOA", "SHOW1", "")]  # fmt: skip
        return _swap("       LINKAGE SECTION.", L_MID_SSAS + "       LINKAGE SECTION.")(_appended(steps)(s))

    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in (e.value.stderr or b"").decode("utf-8")


# #4893: L before the last SSA of a GN / GNP beside U / V is refused by name on both runtimes. It is a stated boundary, not a
# gap a fixture could fill: a GN's mid-SSA L is modelled only from the start of the database, where no position exists for U / V
# to take, and a GNP's only with position at the parent itself, where no level of the call is one the position is on.
@E2E
@pytest.mark.parametrize("fn, ssas", [("GNP", "C-EL S-SKU"), ("GNP", "C-EL S-SKV"), ("GN", "C-EL S-SKU")])
def test_command_code_l_before_u_v_on_a_gn_or_gnp_is_refused_by_name_on_both_runtimes(tmp_path, fn, ssas):
    why = "the command code L other than"

    def edit(s: str) -> str:
        s = _appended([("GU", "C-DQ", "IOA", "SHOW1", ""), (fn, ssas, "IOA", "SHOW1", "")])(s)
        s = _swap("       LINKAGE SECTION.", CUV_LOW_ITEMS + "       LINKAGE SECTION.")(s)
        return _swap("       LINKAGE SECTION.", L_MID_SSAS + "       LINKAGE SECTION.")(s)

    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=edit)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=edit)
    assert why in (e.value.stderr or b"").decode("utf-8")


def _swap(old: str, new: str):
    def edit(s: str) -> str:
        assert old in s
        return s.replace(old, new, 1)

    return edit


def _swaps(*pairs: tuple[str, str]):
    edits = [_swap(old, new) for old, new in pairs]

    def edit(s: str) -> str:
        for one in edits:
            s = one(s)
        return s

    return edit


@E2E
@pytest.mark.parametrize(
    "edit, why",
    [
        (_swap("'DEPT    *L '", "'DEPT    *N '"), "the command code N"),
        (_swaps(("'DEPT    *L '", "'DEPT    *Q '"), ("F-GU PCB1 IOA C-DL", "F-ISRT PCB1 IOA C-DL")),
         "the command code Q on a ISRT"),  # Q is modelled on the gets only
        (_swap("'DEPT    *L '", "'DEPT    *U '"), "the command code U with no established position"),
        (_swap("'DEPT    *L '", "'DEPT    *V '"), "the command code V with no established position"),
        (_swaps(("'DEPT    *L '", "'DEPT    *U '"), ("F-GU PCB1 IOA C-DL", "F-ISRT PCB1 IOA C-DL")),
         "the command code U on a ISRT"),  # U and V are modelled on the gets only
        (_swaps(("'DEPT    *L '", "'DEPT    *V '"), ("F-GU PCB1 IOA C-DL", "F-ISRT PCB1 IOA C-DL")),
         "the command code V on a ISRT"),
        (_swap("'DEPT    *L '", "'DEPT    *3 '"), "the command code 3"),
        # #5233: the DEDB subset-pointer codes no burned program uses stay refused by name
        *[(_swap("'DEPT    *L '", f"'DEPT    *{c} '"), f"the command code {c}") for c in "MRSWZ19"],
        (_swap("PIC X(11) VALUE 'DEPT    *L '", "PIC X(12) VALUE 'DEPT    *-N '"),
         "the command code N other than with D on a get-hold call"),  # N later in the list, on a GU
        (_swap("F-GHU PCB1 IOP C-DDN S-EMP", "F-GU PCB1 IOP C-DDN S-EMP"), "the command code N other than with D on a get-hold call"),
        (_swap("'DEPT    *DN '", "'DEPT    *N  '"), "the command code N other than with D on a get-hold call"),  # N without D (a hold get)
        (_swap("CALL 'CBLTDLI' USING F-GU PCB1 IOA C-DL", "CALL 'CBLTDLI' USING F-ISRT PCB1 IOA C-DDN"),
         "the command code N other than with D on a get-hold call (ISRT)"),  # no replace is a get-hold's, not a path insert's
        (_swap("F-ISRT PCB1 IOP C-DD S-EMP", "F-ISRT PCB1 IOP C-DDN S-EMP"),
         "the command code N other than with D on a get-hold call (ISRT)"),  # N beside D on a path insert
        (_swap("PIC X(4) VALUE 'REPL'", "PIC X(4) VALUE 'DLET'"), "a DLET after a path call"),
        (_swap("CALL 'CBLTDLI' USING F-GU PCB1 IOA C-DL", "CALL 'CBLTDLI' USING F-GN PCB1 IOA C-DF"),
         "the command code F on a GN"),
        (_swap("IOA S-DEPT S-EMP C-SKL", "IOA C-CE2 C-CS2"), "the command code C other than"),  # a second C
        # IBM's *D-before-*C path call: C not on the first SSA
        # (C-DD before a C naming an EMP is now accepted, #4893: CPATH_D_STEPS) a D SSA that is not an ancestor of the C segment, or is qualified
        (_swap("IOA S-DEPT S-EMP C-SKL", "IOA C-ED C-CE2"), "the command code C other than"),
        (_swap("IOA S-DEPT S-EMP C-SKL", "IOA C-DDQ C-CE2"), "the command code C other than"),
        # (C-CE2 then an unqualified L on an ISRT's object segment is accepted now, #4893: CL_LOW_ISRT_STEPS)
        (_swap("F-ISRT PCB1 IOA C-DQ C-EF", "F-ISRT PCB1 IOA C-CE2"), "the command code C on an ISRT's object segment"),
        # L before the last SSA is modelled on a GU and a GN from the start (#4893), not on a GNP, and on a GU beside U / V (L_MID_UV_STEPS) but not on a GN
        (_swap("CALL 'CBLTDLI' USING F-GU PCB1 IOA S-DEPT C-EL", "CALL 'CBLTDLI' USING F-GNP PCB1 IOA C-DL C-EL"),
         "the command code L other than"),  # L on a path SSA of a GNP
        (_swap("CALL 'CBLTDLI' USING F-GU PCB1 IOA S-DEPT C-EL", "CALL 'CBLTDLI' USING F-GN PCB1 IOA C-DL C-EU"),
         "the command code L other than"),  # L before an SSA with U, on a GN
        # L on a parent SSA of an ISRT is modelled (#4893, L_ISRT_STEPS), on an uncoded one of a path insert (LD_ISRT_STEPS) and on a D-coded one (LDL_ISRT_STEPS)
        # a qualified L on an ISRT
        (_swap("F-ISRT PCB1 IOA C-DQ C-EF", "F-ISRT PCB1 IOA C-DQ C-EQL"), "the command code L other than"),
    ],
)  # fmt: skip
def test_the_command_codes_not_modelled_are_refused_by_name_on_both_runtimes(tmp_path, edit, why):
    def with_qualified_l(s: str) -> str:
        s = edit(s)
        return s.replace("       LINKAGE SECTION.", QL + "       LINKAGE SECTION.", 1)

    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", edit=with_qualified_l)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=with_qualified_l)
    assert why in (e.value.stderr or b"").decode("utf-8")


# a DEPT SSA that carries L and a qualification (the refusal edit above points a call at it)
QL = """       01  C-DQL.
           05 FILLER             PIC X(11) VALUE 'DEPT    *L('.
           05 FILLER             PIC X(8) VALUE 'DEPTNO'.
           05 FILLER             PIC X(2) VALUE ' ='.
           05 FILLER             PIC X(4) VALUE 'D200'.
           05 FILLER             PIC X VALUE ')'.
       01  C-EDL.
           05 FILLER             PIC X(12) VALUE 'EMP     *DL '.
       01  C-EQL.
           05 FILLER             PIC X(11) VALUE 'EMP     *L('.
           05 FILLER             PIC X(8) VALUE 'EMPNO'.
           05 FILLER             PIC X(2) VALUE ' <'.
           05 FILLER             PIC X(4) VALUE 'E011'.
           05 FILLER             PIC X VALUE ')'.
"""


@E2E
@pytest.mark.parametrize(
    "seed, why",
    [
        (_segment("EMP", _emp("E001", "X", 1)), "a seed segment before its parent"),
        (_segment("DEPT", b"D200".ljust(20)) + _segment("DEPT", b"D100".ljust(20)), "not in hierarchic sequence"),
        (_segment("NOSEG", b"x"), "a seed segment the DBD does not define"),
    ],
)  # fmt: skip
def test_a_seed_out_of_sequence_is_refused_by_both_runtimes(tmp_path, seed, why):
    with pytest.raises(AssertionError, match=re.escape(why)):
        _cobol_side(tmp_path / "cobol", seed)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", seed)
    assert why in (e.value.stderr or b"").decode("utf-8")


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_accept_from_date_day_and_time_read_the_runs_clock(tmp_path):
    """ACCEPT FROM DATE / DATE YYYYMMDD / DAY / DAY YYYYDDD / TIME (PAUDBUNL's 1000-INITIALIZE): the clock's digits as
    the unsigned integer item IBM names, the day of the year counted in a leap year."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    forms = ["DATE", "DATE YYYYMMDD", "DAY", "DAY YYYYDDD", "TIME"]
    calls = " ".join(f'System.out.println(t.cobolrt.Cobol.displayText(t.cobolrt.Accept.from("2024031514302512+0000", '
                     f'"{f}"), java.nio.charset.StandardCharsets.ISO_8859_1));' for f in forms)  # fmt: skip
    (src / "Main.java").write_text(f"public class Main {{ public static void main(String[] a) {{ {calls} }} }}\n")
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",  # noqa: S603
                          str(tmp_path / "classes"), "Main"], capture_output=True, check=True).stdout.decode("utf-8").split()  # fmt: skip
    assert out == ["240315", "20240315", "24075", "2024075", "14302512"]


# ---- EXEC DLI under CICS: SCHD PSB, TERM and DIBSTAT (#5278, register I5) ---------------------------------------------
CICS_STUB = "public class DlitService { void f() { runTask(CicsTask t); } }"


def _cics_program(proc: list[str]) -> str:
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. DLIT.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01  PSB-NAME PIC X(8) VALUE 'PSBX'.", "01  PSB-NUM PIC S9(4) COMP VALUE 1.", "01  IMS-RC PIC XX.",
             "01  IOA PIC X(20).", "PROCEDURE DIVISION.", "MAIN-PARA.", *proc, "    GOBACK."]  # fmt: skip
    return "\n".join(" " * 7 + ln for ln in lines) + "\n"


def _wrap(stmt: str) -> list[str]:
    """The statement as lines inside fixed-form columns 8-72."""
    lines, cur = [], ""
    for w in stmt.split():
        if len(cur) + len(w) > 50:
            lines.append("    " + cur)
            cur = ""
        cur = f"{cur} {w}".strip()
    return [*lines, "    " + cur]


def _translate_cics(tmp_path: Path, src: str):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    (tmp_path / "DLIT.cbl").write_text(src)
    return P.translate(tmp_path / "DLIT.cbl", [], CICS_STUB, PKG, None, tmp_path / "project")


@pytest.mark.parametrize(
    "stmt, call",
    [
        ("EXEC DLI SCHD PSB((PSB-NAME)) NODHABEND END-EXEC", r"schedule\(\w+, true\)"),
        ("EXEC DLI SCHD PSB((PSB-NAME)) END-EXEC", r"schedule\(\w+, false\)"),
        ("EXEC DLI SCHD PSB(PSBPAUTB) NODHABEND END-EXEC", r'schedule\("PSBPAUTB", true\)'),
        ("EXEC DLI SCHD PSB('psbpautb') END-EXEC", r'schedule\("PSBPAUTB", false\)'),
        ("EXEC DLI TERM END-EXEC", r"terminate\(\)"),
    ],
)  # fmt: skip
def test_exec_dli_schd_and_term_answer_dibstat_through_the_runtime(tmp_path, stmt, call):
    """SCHD PSB (a name, a literal or a data area, with or without NODHABEND) and TERM are DetDli calls whose answer
    lands in DIBSTAT, the DIB item the translator supplies; every form is a whole translation."""
    r = _translate_cics(tmp_path, _cics_program([f"    {stmt}", "    MOVE DIBSTAT TO IMS-RC"]))
    assert not r.stats["holes"], r.stats["holes"]
    assert re.search(rf"Cobol\.move\(\w+\.cobolrt\.dli\.DetDli\.{call}, \w+_DIBSTAT, CS\);", r.java), r.java


@pytest.mark.parametrize("verb", ["GU", "GN", "GNP"])
@pytest.mark.parametrize("pcb, pcb_java", [("1", "1"), ("PSB-NUM", r"Cobol\.num\(\w+, CS\)\.intValue\(\)")])
@pytest.mark.parametrize(
    "segs, ssas",
    [
        ("", r""),
        ("SEGMENT(DEPT)", r', \w+\.cobolrt\.dli\.DetDli\.ssa\("DEPT"\)'),
        ("SEGMENT (DEPT) WHERE (DEPTNO = IOA) SEGMENT(EMP)",
         r', \w+\.cobolrt\.dli\.DetDli\.ssa\("DEPT", "DEPTNO", "EQ", \w+\), \w+\.cobolrt\.dli\.DetDli\.ssa\("EMP"\)'),
        ("SEGMENT(S1) WHERE(F1 >= IOA)", r', \w+\.cobolrt\.dli\.DetDli\.ssa\("S1", "F1", "GE", \w+\)'),
        ("SEGMENT(S1) WHERE(F1 NE IOA)", r', \w+\.cobolrt\.dli\.DetDli\.ssa\("S1", "F1", "NE", \w+\)'),
        ("SEGMENT(S1) WHERE(F1 <= IOA)", r', \w+\.cobolrt\.dli\.DetDli\.ssa\("S1", "F1", "LE", \w+\)'),
        ("SEGMENT(S1) WHERE(F1>IOA)", r', \w+\.cobolrt\.dli\.DetDli\.ssa\("S1", "F1", "GT", \w+\)'),
    ],
)  # fmt: skip
def test_exec_dli_gets_are_detdli_get_with_their_ssas_and_answer_dibstat(tmp_path, verb, pcb, pcb_java, segs, ssas):
    """GU / GN / GNP, the PCB a literal or a data item, no SEGMENT, a SEGMENT, a WHERE with each operator spelling and
    more than one level: one DetDli.get whose answer lands in DIBSTAT; a whole translation."""
    stmt = f"EXEC DLI {verb} USING PCB({pcb}) {segs} INTO(IOA) END-EXEC"
    r = _translate_cics(tmp_path, _cics_program([*_wrap(stmt), "    MOVE DIBSTAT TO IMS-RC"]))
    assert not r.stats["holes"], r.stats["holes"]
    rx = rf'Cobol\.move\(\w+\.cobolrt\.dli\.DetDli\.get\("{verb}", {pcb_java}, \w+{ssas}\), \w+_DIBSTAT, CS\);'
    assert re.search(rx, r.java), r.java


@pytest.mark.parametrize("verb", ["GU", "GN", "GNP"])
@pytest.mark.parametrize(
    "ssas, ssas_java",
    [("", ""), (" SEGMENT(S1)", r', {d}\.ssa\("S1"\)'),
     (" SEGMENT(S1) WHERE(F1 = IOA)", r', {d}\.ssa\("S1", "F1", "EQ", \w+\)')],
)  # fmt: skip
@pytest.mark.parametrize(
    "length, length_java",
    [("LENGTH OF IOA", r"BigDecimal\.valueOf\(20\)\.intValue\(\)"), ("8", "8"),
     ("PSB-NUM", r"Cobol\.num\(\w+, CS\)\.intValue\(\)"), ("-1", r"[^;]*-\W*1\b[^;]*")],
)  # fmt: skip
def test_exec_dli_gets_pass_a_stated_seglength_to_detdli(tmp_path, verb, ssas, ssas_java, length, length_java):
    stmt = f"EXEC DLI {verb} USING PCB(1){ssas} INTO(IOA) SEGLENGTH({length}) END-EXEC"
    r = _translate_cics(tmp_path, _cics_program(_wrap(stmt)))
    assert not r.stats["holes"], r.stats["holes"]
    d = r"\w+\.cobolrt\.dli\.DetDli"
    rx = rf'{d}\.get\("{verb}", 1, \w+, {length_java}{ssas_java.format(d=d)}\), \w+_DIBSTAT'
    assert re.search(rx, r.java), r.java


def test_exec_dli_get_without_using_is_the_same_command(tmp_path):
    r = _translate_cics(tmp_path, _cics_program(["    EXEC DLI GU PCB(1) SEGMENT(S1) INTO(IOA) END-EXEC"]))
    assert not r.stats["holes"], r.stats["holes"]
    assert 'DetDli.get("GU", 1, ' in r.java


@pytest.mark.parametrize(
    "stmt, why",
    [
        ("EXEC DLI GHU USING PCB(1) SEGMENT(S1) INTO(IOA) END-EXEC", "EXEC DLI GHU: this command is not modelled"),
        ("EXEC DLI GU USING PCB(1) SEGMENT(S1) END-EXEC", "one PCB(n) first and one INTO(area)"),
        ("EXEC DLI GU SEGMENT(S1) PCB(1) INTO(IOA) END-EXEC", "one PCB(n) first and one INTO(area)"),
        ("EXEC DLI GU USING PCB(1) SEGMENT(S1) INTO(IOA) FIELDLENGTH(4) END-EXEC", "FIELDLENGTH: only PCB"),
        ("EXEC DLI GU USING PCB(1) SEGMENT(S1) INTO(IOA) KEYS(IOA) END-EXEC", "KEYS: only PCB"),
        ("EXEC DLI GN USING PCB(1) SEGMENT(S1) INTO(IOA) KEYLENGTH(4) END-EXEC", "KEYLENGTH: only PCB"),
        ("EXEC DLI GNP USING PCB(1) INTO(IOA) SEGLENGTH(20) SEGLENGTH(8) END-EXEC", "one PCB(n) first and one INTO"),
        ("EXEC DLI GU USING PCB(1) SEGMENT(S1) WHERE(F1 = IOA AND F2 = IOA) INTO(IOA) END-EXEC", "only field op value"),
        ("EXEC DLI GU USING PCB(1) WHERE(F1 = IOA) INTO(IOA) END-EXEC", "WHERE must follow its SEGMENT"),
        ("EXEC DLI GU USING PCB(1) SEGMENT(S1) WHERE(F1 = 5) INTO(IOA) END-EXEC", "not a data area"),
        ("EXEC DLI GU USING PCB(1) SEGMENT(S1 S2) INTO(IOA) END-EXEC", "is not a segment name"),
        ("EXEC DLI REPL USING PCB(1) SEGMENT(S1) END-EXEC", "one PCB(n) first and one FROM(area)"),
        ("EXEC DLI REPL USING PCB(1) FROM(IOA) END-EXEC", "SEGMENT(s) expected, once"),
        ("EXEC DLI REPL USING PCB(1) SEGMENT(S1) SEGMENT(S2) FROM(IOA) END-EXEC", "SEGMENT(s) expected, once"),
        ("EXEC DLI REPL USING PCB(1) SEGMENT(S1) WHERE(F1 = IOA) FROM(IOA) END-EXEC", "REPL WHERE: only PCB"),
        ("EXEC DLI DLET USING PCB(1) SEGMENT(S1) FROM(IOA) SEGLENGTH(20) END-EXEC", "DLET SEGLENGTH: only PCB"),
        ("EXEC DLI DLET USING PCB(1) SEGMENT(S1) FROM(IOA) FIELDLENGTH(4) END-EXEC", "DLET FIELDLENGTH: only PCB"),
        ("EXEC DLI ISRT USING PCB(1) SEGMENT(S1) FROM(IOA) FROM(IOA) END-EXEC", "one PCB(n) first and one FROM(area)"),
        ("EXEC DLI ISRT USING PCB(1) SEGMENT(S1) FROM(IOA) KEYS(IOA) END-EXEC", "ISRT KEYS: only PCB"),
        ("EXEC DLI ISRT USING SEGMENT(S1) PCB(1) FROM(IOA) END-EXEC", "one PCB(n) first and one FROM(area)"),
        ("EXEC DLI ISRT USING PCB(1) FROM(IOA) END-EXEC", "SEGMENT(s) expected"),
        ("EXEC DLI ISRT USING PCB(1) WHERE(F1 = IOA) SEGMENT(S1) FROM(IOA) END-EXEC", "WHERE must follow its SEGMENT"),
        ("EXEC DLI ISRT USING PCB(1) SEGMENT(S1) FROM(5) END-EXEC", "not a data area"),
        ("EXEC DLI ISRT USING PCB(1) SEGMENT(S1 S2) FROM(IOA) END-EXEC", "is not a segment name"),
        ("EXEC DLI SCHD PSB((PSB-NAME)) NODHABEND SYSSERVE END-EXEC", "EXEC DLI SCHD: only PSB"),
        ("EXEC DLI SCHD END-EXEC", "EXEC DLI SCHD: only PSB"),
        ("EXEC DLI TERM PSB END-EXEC", "EXEC DLI TERM: no option"),
        ("EXEC DLI SCHD PSB((PSB-NUM)) END-EXEC", "not a DISPLAY item"),
    ],
)  # fmt: skip
def test_the_exec_dli_forms_not_modelled_are_holes_by_name(tmp_path, stmt, why):
    r = _translate_cics(tmp_path, _cics_program(_wrap(stmt)))
    assert len(r.stats["holes"]) == 1 and why in r.stats["holes"][0], r.stats["holes"]


@pytest.mark.parametrize("pcb, pcb_java", [("1", "1"), ("PSB-NUM", r"Cobol\.num\(\w+, CS\)\.intValue\(\)")])
@pytest.mark.parametrize(
    "stmt, call",
    [
        ("ISRT USING PCB({p}) SEGMENT(S1) FROM(IOA)", r'execIsrt\({p}, \w+, {d}\.ssa\("S1"\)\)'),
        ("ISRT USING PCB({p}) SEGMENT(S1) FROM(IOA) SEGLENGTH(LENGTH OF IOA)", r'execIsrt\({p}, \w+, BigDecimal\.valueOf\(20\)\.intValue\(\), {d}\.ssa\("S1"\)\)'),
        ("ISRT USING PCB({p}) SEGMENT(S1) WHERE(F1 = IOA) SEGMENT(S2) FROM(IOA) SEGLENGTH(8)",
         r'execIsrt\({p}, \w+, 8, {d}\.ssa\("S1", "F1", "EQ", \w+\), {d}\.ssa\("S2"\)\)'),
        ("ISRT USING PCB({p}) SEGMENT(S1) FROM(IOA) SEGLENGTH(PSB-NUM)",
         r'execIsrt\({p}, \w+, Cobol\.num\(\w+, CS\)\.intValue\(\), {d}\.ssa\("S1"\)\)'),
        ("ISRT USING PCB({p}) SEGMENT(S1) FROM(IOA) SEGLENGTH(-1)",
         r'execIsrt\({p}, \w+, [^;]*-\W*1\b[^;]*, {d}\.ssa\("S1"\)\)'),
        ("REPL USING PCB({p}) SEGMENT(s1) FROM(IOA)", r'execChange\("REPL", {p}, \w+, "S1"\)'),
        ("REPL USING PCB({p}) SEGMENT(S1) FROM(IOA) SEGLENGTH(8)", r'execChange\("REPL", {p}, \w+, "S1", 8\)'),
        ("REPL USING PCB({p}) SEGMENT(S1) FROM(IOA) SEGLENGTH(LENGTH OF IOA)",
         r'execChange\("REPL", {p}, \w+, "S1", BigDecimal\.valueOf\(20\)\.intValue\(\)\)'),
        ("REPL USING PCB({p}) SEGMENT(S1) FROM(IOA) SEGLENGTH(PSB-NUM)",
         r'execChange\("REPL", {p}, \w+, "S1", Cobol\.num\(\w+, CS\)\.intValue\(\)\)'),
        ("REPL USING PCB({p}) SEGMENT(S1) FROM(IOA) SEGLENGTH(-1)", r'execChange\("REPL", {p}, \w+, "S1", [^;]*-\W*1\b[^;]*\)'),
        ("DLET USING PCB({p}) SEGMENT(S1) FROM(IOA)", r'execChange\("DLET", {p}, \w+, "S1"\)'),
    ],
)  # fmt: skip
def test_exec_dli_isrt_repl_dlet_are_detdli_calls_and_answer_dibstat(tmp_path, pcb, pcb_java, stmt, call):
    """ISRT (a root, a child under a qualified parent, with and without SEGLENGTH), REPL and DLET, the PCB a literal or
    a data item: one DetDli call whose answer lands in DIBSTAT; a whole translation."""
    d = r"\w+\.cobolrt\.dli\.DetDli"
    r = _translate_cics(
        tmp_path, _cics_program([*_wrap(f"EXEC DLI {stmt.format(p=pcb)} END-EXEC"), "    MOVE DIBSTAT TO IMS-RC"])
    )
    assert not r.stats["holes"], r.stats["holes"]
    rx = rf"Cobol\.move\({d}\.{call.format(p=pcb_java, d=d)}, \w+_DIBSTAT, CS\);"
    assert re.search(rx, r.java), r.java


def test_exec_dli_in_a_batch_program_is_a_hole_and_other_dib_fields_are_no_such_item(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    r = _translate(tmp_path, _program(["    EXEC DLI TERM END-EXEC"], entry="    ENTRY 'DLITCBL' USING PCB1 PCB2."))
    assert len(r.stats["holes"]) == 1 and "EXEC DLI outside CICS" in r.stats["holes"][0], r.stats["holes"]
    r = _translate_cics(tmp_path, _cics_program(["    MOVE DIBSEGM TO IOA"]))
    assert any("DIBSEGM" in h for h in r.stats["holes"]), r.stats["holes"]  # only DIBSTAT is supplied


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_detdli_get_answers_the_status_ibm_gives_through_the_pcb_by_number(tmp_path):
    """GU with and without WHERE, GN walking on, a miss (GE), an unknown segment (AC) and field (AK), PCB 2 (PROCOPT G,
    no hold); a get before SCHD, after TERM or through a PCB the PSB lacks is refused by name."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    _stage(tmp_path / "dli")
    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    d = "t.cobolrt.dli.DetDli"
    key = f'{d}.ssa("DEPT", "DEPTNO", "EQ", v)'
    steps = [
        f'try {{ {d}.get("GU", 1, into); }} catch (UnsupportedOperationException e) {{ p(e.getMessage()); }}',
        f'{d}.schedule("LVLPSB", true); v.storage().bytes = "D200".getBytes();',
        f'p({d}.get("GU", 1, into, {key}) + new String(st.bytes, 0, 20));',
        f'p({d}.get("GN", 2, into, {d}.ssa("EMP")));',
        f'p({d}.get("GU", 2, into, {key}, {d}.ssa("EMP")) + new String(st.bytes, 0, 14));',
        f'p({d}.get("GN", 2, into, {d}.ssa("EMP")));',
        'v.storage().bytes = "D999".getBytes();',
        f'p({d}.get("GU", 1, into, {key}));',
        f'p({d}.get("GU", 1, into, {d}.ssa("DEPT", "NOFIELD", "EQ", v)));',
        f'p({d}.get("GU", 1, into, {d}.ssa("NOSEG")));',
        f'try {{ {d}.get("GU", 3, into); }} catch (UnsupportedOperationException e) {{ p(e.getMessage()); }}',
        f'try {{ {d}.get("GU", 0, into); }} catch (UnsupportedOperationException e) {{ p(e.getMessage()); }}',
        f'{d}.terminate();',
        f'try {{ {d}.get("GU", 1, into); }} catch (UnsupportedOperationException e) {{ p(e.getMessage()); }}',
    ]  # fmt: skip
    setup = ("t.cobolrt.Storage st = new t.cobolrt.Storage(64); t.cobolrt.Field into = t.cobolrt.Field.group(st, 0, 20); "
             "t.cobolrt.Storage vs = new t.cobolrt.Storage(4); "
             "t.cobolrt.Field v = t.cobolrt.Field.alphanumeric(vs, 0, 4, false); ")  # fmt: skip
    (src / "Main.java").write_text(
        'public class Main { static void p(String s) { System.out.println("[" + s + "]"); } '
        f"public static void main(String[] a) {{ {setup}{' '.join(steps)} }} }}\n"
    )
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", f"-Dgitgalaxy.dli.dir={tmp_path / 'dli'}", "-cp", str(tmp_path / "classes"),  # noqa: S603
                          "Main"], capture_output=True, check=True).stdout.decode("utf-8").splitlines()  # fmt: skip
    no_pcb = "CBLTDLI: a PCB number the scheduled PSB does not have is not modelled"
    no_psb = "CBLTDLI: an EXEC DLI command with no PSB scheduled is not modelled"
    assert out == [f"[{no_psb}]", "[  D200OPS             ]", "[  ]", "[  E003CAROL     ]", "[GB]", "[GE]", "[AK]", "[AC]",
                   f"[{no_pcb}]", f"[{no_pcb}]", f"[{no_psb}]"]  # fmt: skip


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_detdli_schedule_and_terminate_answer_the_status_ibm_gives(tmp_path):
    """SCHD: blank, the PCBs at their start; a second SCHD of the scheduled PSB is TC (with NODHABEND; without it the
    task would abend: refused); TERM: blank, then SCHD is blank again; a TERM with nothing scheduled is refused."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    _stage(tmp_path / "dli")
    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    d = "t.cobolrt.dli.DetDli"
    body = (f'System.out.println("[" + {d}.schedule("PSBX", true) + "]"); '
            f'System.out.println("[" + {d}.schedule("PSBX", true) + "]"); '
            f'try {{ {d}.schedule("PSBX", false); }} catch (UnsupportedOperationException e) {{ '
            'System.out.println(e.getMessage()); } '
            f'System.out.println("[" + {d}.terminate() + "]"); '
            f'System.out.println("[" + {d}.schedule("PSBX", false) + "]"); {d}.terminate(); '
            f'try {{ {d}.terminate(); }} catch (UnsupportedOperationException e) {{ System.out.println(e.getMessage()); }}')  # fmt: skip
    (src / "Main.java").write_text(f"public class Main {{ public static void main(String[] a) {{ {body} }} }}\n")
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", f"-Dgitgalaxy.dli.dir={tmp_path / 'dli'}", "-cp", str(tmp_path / "classes"),  # noqa: S603
                          "Main"], capture_output=True, check=True).stdout.decode("utf-8").splitlines()  # fmt: skip
    assert out == [
        "[  ]",
        "[TC]",
        "CBLTDLI: a SCHD of a PSB already scheduled, without NODHABEND (the task would abend) is not modelled",
        "[  ]",
        "[  ]",
        "CBLTDLI: a TERM with no PSB scheduled is not modelled",
    ]


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.parametrize(
    ("plan", "expect"),
    [
        # TC means the task already holds the PSB: scheduled, so a TERM and a SCHD after it are valid (COPAUA0C's path)
        ("# DLI SCHD 1 TC", ["[TC]", "[  ]", "[  ]", "[  ]"]),
        # any other status is not performed: nothing is scheduled, so a TERM is refused
        ("# DLI SCHD 1 AI", ["[AI]", "CBLTDLI: a TERM with no PSB scheduled is not modelled"]),
        # a planned TC while the PSB is held: TC, still held, and no NODHABEND needed to answer it
        ("# DLI SCHD 2 TC", ["[  ]", "[TC]", "[  ]", "[  ]"]),
    ],
)
def test_detdli_a_planned_schd_tc_leaves_the_psb_scheduled(tmp_path, plan, expect):
    """#5233: a planned SCHD TC is IBM's 'PSB already scheduled', so the PSB is held and TERM after it is valid; a planned
    SCHD of another status is not performed and leaves nothing scheduled."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    _stage(tmp_path / "dli")
    (tmp_path / "plan.txt").write_text(plan + "\n")
    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    d = "t.cobolrt.dli.DetDli"
    if plan.endswith("AI"):
        body = (f'System.out.println("[" + {d}.schedule("PSBX", true) + "]"); '
                f'try {{ {d}.terminate(); }} catch (UnsupportedOperationException e) {{ System.out.println(e.getMessage()); }}')  # fmt: skip
    elif "SCHD 2" in plan:
        body = (f'System.out.println("[" + {d}.schedule("PSBX", true) + "]"); '
                f'System.out.println("[" + {d}.schedule("PSBX", false) + "]"); '
                f'System.out.println("[" + {d}.terminate() + "]"); '
                f'System.out.println("[" + {d}.schedule("PSBX", false) + "]");')  # fmt: skip
    else:
        body = (f'System.out.println("[" + {d}.schedule("PSBX", true) + "]"); '
                f'System.out.println("[" + {d}.terminate() + "]"); '
                f'System.out.println("[" + {d}.schedule("PSBX", false) + "]"); '
                f'System.out.println("[" + {d}.terminate() + "]");')  # fmt: skip
    (src / "Main.java").write_text(f"public class Main {{ public static void main(String[] a) {{ {body} }} }}\n")
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", f"-Dgitgalaxy.dli.dir={tmp_path / 'dli'}",  # noqa: S603
                          f"-Dgitgalaxy.faults.plan={tmp_path / 'plan.txt'}", "-cp", str(tmp_path / "classes"),
                          "Main"], capture_output=True, check=True).stdout.decode("utf-8").splitlines()  # fmt: skip
    assert out == expect


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.parametrize(
    ("key", "expect"),
    [
        # FW is a warning: the call is performed (the segment is read) and answers FW in place of a blank; the next GU is plain
        ("D200", ["[FWD200OPS             ]", "[  D200OPS             ]"]),
        # a call that earned its own status keeps it: FW does not replace GE, and the planned call still counts as used
        ("D999", ["[GE]", "[GE]"]),
    ],
)
def test_detdli_a_planned_fw_performs_the_call_and_warns_only_in_place_of_blank(tmp_path, key, expect):
    """#11193: IBM (EXEC DLI Commands for CICS and IMS, DIB status codes) returns FW, 'more buffer space is required than
    normally allowed', for GU GN GNP DLET REPL ISRT. It is a warning, so a planned FW is performed; ASSUMPTION (register I5)."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    _stage(tmp_path / "dli")
    (tmp_path / "plan.txt").write_text("# DLI GU 1 FW\n")
    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    d = "t.cobolrt.dli.DetDli"
    k = f'{d}.ssa("DEPT", "DEPTNO", "EQ", v)'
    steps = [
        f'{d}.schedule("LVLPSB", true); v.storage().bytes = "{key}".getBytes();',
        f'p({d}.get("GU", 1, into, {k}) + new String(st.bytes, 0, 20).substring(0, {20 if key == "D200" else 0}));',
        f'p({d}.get("GU", 1, into, {k}) + new String(st.bytes, 0, 20).substring(0, {20 if key == "D200" else 0}));',
    ]  # fmt: skip
    setup = ("t.cobolrt.Storage st = new t.cobolrt.Storage(64); t.cobolrt.Field into = t.cobolrt.Field.group(st, 0, 20); "
             "t.cobolrt.Storage vs = new t.cobolrt.Storage(4); "
             "t.cobolrt.Field v = t.cobolrt.Field.alphanumeric(vs, 0, 4, false); ")  # fmt: skip
    (src / "Main.java").write_text(
        'public class Main { static void p(String s) { System.out.println("[" + s + "]"); } '
        f"public static void main(String[] a) {{ {setup}{' '.join(steps)} }} }}\n"
    )
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", f"-Dgitgalaxy.dli.dir={tmp_path / 'dli'}",  # noqa: S603
                          f"-Dgitgalaxy.faults.plan={tmp_path / 'plan.txt'}", "-cp", str(tmp_path / "classes"),
                          "Main"], capture_output=True, check=True).stdout.decode("utf-8").splitlines()  # fmt: skip
    assert out == expect


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_detdli_isrt_repl_dlet_answer_the_status_ibm_gives_through_the_pcb_by_number(tmp_path):
    """ISRT of a root and of a child under a qualified parent (blank), a duplicate (II), a missing parent (GE), a
    PROCOPT G PCB (AM); REPL after a get-hold (blank, the segment changed), with no hold (DJ), with the key changed
    (DA); DLET (blank, then GE); a longer SEGLENGTH inserts as the fixed length does; a shorter or negative one (-1 included), or a
    SEGMENT that is not the held type, is refused by name. A REPL with a SEGLENGTH: longer or equal replaces, with no
    hold DJ, shorter or negative is refused by name."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    _stage(tmp_path / "dli")
    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    d = "t.cobolrt.dli.DetDli"
    key = f'{d}.ssa("DEPT", "DEPTNO", "EQ", v)'
    refused = "catch (UnsupportedOperationException e) { p(e.getMessage()); }"
    steps = [
        f'{d}.schedule("LVLPSB", true); put("D200", v);',
        f'p({d}.get("GU", 1, into, {key}));',
        f'put("D200RENAMED        ", into); p({d}.execChange("REPL", 1, into, "DEPT"));',
        f'p({d}.execChange("REPL", 1, into, "DEPT"));',
        f'p({d}.get("GU", 1, into, {key}) + new String(st.bytes, 0, 20));',
        f'put("D999RENAMED        ", into); p({d}.execChange("REPL", 1, into, "DEPT"));',
        f'put("D200", v); {d}.get("GU", 1, into, {key});',
        f'try {{ {d}.execChange("REPL", 1, into, "EMP"); }} {refused}',
        f'put("D200", v); {d}.get("GU", 1, into, {key}); p({d}.execChange("REPL", 1, into, "DEPT", 30));',
        f'p({d}.execChange("REPL", 1, into, "DEPT", 30));',
        f'{d}.get("GU", 1, into, {key});',
        f'try {{ {d}.execChange("REPL", 1, into, "DEPT", 19); }} {refused}',
        f'try {{ {d}.execChange("REPL", 1, into, "DEPT", -1); }} {refused}',
        f'p({d}.execChange("REPL", 1, into, "DEPT", 20));',
        f'put("D400NEWDEPT         ", into); p({d}.execIsrt(1, into, {d}.ssa("DEPT")));',
        f'p({d}.execIsrt(1, into, 20, {d}.ssa("DEPT")));',
        f'put("E009ZED                 ", into); p({d}.execIsrt(1, into, 20, {key}, {d}.ssa("EMP")));',
        f'p({d}.get("GU", 1, into, {key}, {d}.ssa("EMP", "EMPNO", "EQ", ev)) + new String(st.bytes, 0, 8));',
        f'try {{ {d}.execIsrt(1, into, 19, {key}, {d}.ssa("EMP")); }} {refused}',
        f'try {{ {d}.execIsrt(1, into, -5, {key}, {d}.ssa("EMP")); }} {refused}',
        f'try {{ {d}.execIsrt(1, into, -1, {key}, {d}.ssa("EMP")); }} {refused}',
        f'put("E010LONG                ", into); p({d}.execIsrt(1, into, 30, {key}, {d}.ssa("EMP")));',
        f'put("D999", v); p({d}.execIsrt(1, into, 20, {key}, {d}.ssa("EMP")));',
        f'p({d}.execIsrt(2, into, {d}.ssa("DEPT")));',
        f'put("D400", v); {d}.get("GU", 1, into, {key}); p({d}.execChange("DLET", 1, into, "DEPT"));',
        f'p({d}.get("GU", 1, into, {key}));',
        f'try {{ {d}.execIsrt(3, into, {d}.ssa("DEPT")); }} {refused}',
    ]  # fmt: skip
    setup = ("static t.cobolrt.Storage st = new t.cobolrt.Storage(64); "
             "static t.cobolrt.Field into = t.cobolrt.Field.group(st, 0, 20); "
             "static t.cobolrt.Storage vs = new t.cobolrt.Storage(4); "
             "static t.cobolrt.Field v = t.cobolrt.Field.alphanumeric(vs, 0, 4, false); "
             "static t.cobolrt.Storage es = new t.cobolrt.Storage(4); "
             "static t.cobolrt.Field ev = t.cobolrt.Field.alphanumeric(es, 0, 4, false); "
             "static void put(String s, t.cobolrt.Field f) { byte[] b = s.getBytes(); "
             "System.arraycopy(b, 0, f.storage().bytes, f.offset(), b.length); } ")  # fmt: skip
    (src / "Main.java").write_text(
        'public class Main { static void p(String s) { System.out.println("[" + s + "]"); } '
        f'{setup}public static void main(String[] a) {{ put("E009", ev); {" ".join(steps)} }} }}\n'
    )
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", f"-Dgitgalaxy.dli.dir={tmp_path / 'dli'}", "-cp", str(tmp_path / "classes"),  # noqa: S603
                          "Main"], capture_output=True, check=True).stdout.decode("utf-8").splitlines()  # fmt: skip
    short_repl = "CBLTDLI: an EXEC DLI REPL whose SEGLENGTH is shorter than the segment is not modelled"
    short = "CBLTDLI: an ISRT whose SEGLENGTH is shorter than the segment is not modelled"
    wrong = "CBLTDLI: an EXEC DLI REPL whose SEGMENT is not the held segment's type is not modelled"
    no_pcb = "CBLTDLI: a PCB number the scheduled PSB does not have is not modelled"
    assert out == ["[  ]", "[  ]", "[DJ]", "[  D200RENAMED         ]", "[DA]", f"[{wrong}]", "[  ]", "[DJ]",
                   f"[{short_repl}]", f"[{short_repl}]", "[  ]", "[  ]", "[II]", "[  ]",
                   "[  E009ZED ]", f"[{short}]", f"[{short}]", f"[{short}]", "[  ]", "[GE]", "[AM]", "[  ]", "[GE]", f"[{no_pcb}]"]  # fmt: skip


def test_every_burned_exec_dli_command_translates_cics_and_cbpaup0c_bmp(tmp_path):
    """#5278: CardDemo's EXEC DLI programs under CICS (COPAUA0C, COPAUS0C, COPAUS1C: SCHD, TERM, GU, GNP, ISRT, REPL)
    have no EXEC DLI hole; CBPAUP0C (a BMP: GN, GNP, DLET, CHKP) has none either (#5857)."""
    pytest.importorskip("tree_sitter_language_pack")
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))
    corpus = corpora / "aws-mainframe-modernization-carddemo"
    cbl = corpus / "app/app-authorization-ims-db2-mq/cbl"
    if not cbl.is_dir():
        pytest.skip("needs the burned mainframe corpora (GITGALAXY_MAINFRAME_CORPORA)")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    copies = [corpus / "app/cpy", corpus / "app/app-authorization-ims-db2-mq/cpy"]
    copies.append(corpus / "app/app-authorization-ims-db2-mq/cpy-bms")
    cics = "public class X { void f() { runTask(CicsTask t); } }"  # the marker that makes it a CICS port

    def holes(name: str, stub: str) -> list[str]:
        res = P.translate(cbl / f"{name}.cbl", copies, stub, "pkg", None, tmp_path / name)
        return [str(h) for h in res.stats["holes"]]

    for name in ("COPAUA0C", "COPAUS0C", "COPAUS1C"):
        got = holes(name, cics)
        assert not [h for h in got if "EXEC DLI" in h or "DIBSTAT" in h], (name, got)
    batch = holes("CBPAUP0C", "public class X { }")  # #5857: a BMP entered by USING its I/O PCB and DB PCB
    assert not [h for h in batch if "EXEC DLI" in h or "DIBSTAT" in h], batch
    res = P.translate(cbl / "CBPAUP0C.cbl", copies, "public class X { }", "pkg", None, tmp_path / "all")
    assert res.stats["holes"] == [] and res.stats["translated"] == res.stats["statements"], res.stats  # 110 of 110

    # #5278 checklist c:595f3352: COPAUA0C's INITIALIZE ... REPLACING of the table PA-ACCOUNT-STATUS (C17) is no hole,
    # and without an estate (no file is mapped) the only holes left are its three READ KEYLENGTH(LENGTH OF ...), which
    # translate once the case maps the files (det_port: carddemo-copaua0c 344/344 translated)
    left = holes("COPAUA0C", cics)
    assert not [h for h in left if "INITIALIZE" in h], left
    assert len(left) == 3 and all("READ KEYLENGTH(LENGTH OF" in h for h in left), left


BMP_WS = ["WORKING-STORAGE SECTION.", "01  PCB-NUM PIC S9(4) COMP VALUE +2.", "01  CHK-ID.", "    05 FILLER PIC X(4) VALUE 'RMAD'.",
          "    05 CHK-CTR PIC 9(4) VALUE ZEROES.", "01  SHORT-ID PIC X(4).", "01  SEG-A PIC X(20).", "01  SEG-B PIC X(20)."]  # fmt: skip


def _bmp(proc: list[str], using: str = " USING IO-PCB DB-PCB") -> str:
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. DLIT.", "DATA DIVISION.", *BMP_WS, "LINKAGE SECTION.",
             "01  IO-PCB PIC X.", "01  DB-PCB PIC X(46).", f"PROCEDURE DIVISION{using}.", "MAIN-PARA.", *proc,
             "    IF DIBSTAT = SPACES", "       DISPLAY 'OK'", "    END-IF", "    GOBACK."]  # fmt: skip
    return "\n".join(" " * 7 + ln for ln in lines) + "\n"


def _bmp_stmt(stmt: str) -> list[str]:
    return _wrap(stmt)


@pytest.mark.parametrize(
    "stmt, call",
    [
        ("EXEC DLI GN USING PCB(PCB-NUM) SEGMENT(DEPT) INTO(SEG-A) END-EXEC", r'DetDli\.get\("GN", .*Cobol\.num\(\w+, CS\)\.intValue\(\), \w+, .*ssa\("DEPT"\)\)'),
        ("EXEC DLI GNP USING PCB(2) SEGMENT(EMP) INTO(SEG-A) END-EXEC", r'DetDli\.get\("GNP", .*2, \w+, .*ssa\("EMP"\)\)'),
        ("EXEC DLI DLET USING PCB(PCB-NUM) SEGMENT(EMP) FROM(SEG-A) END-EXEC", r'DetDli\.execChange\("DLET", .*"EMP"\)'),
        ("EXEC DLI CHKP ID(CHK-ID) END-EXEC", r"DetDli\.checkpoint\(\w+\)"),
        ("EXEC DLI CHKP ID (CHK-ID) END-EXEC", r"DetDli\.checkpoint\(\w+\)"),
    ],
)  # fmt: skip
def test_a_bmp_with_exec_dli_is_entered_with_its_io_pcb_and_answers_dibstat(tmp_path, stmt, call):
    """#5857 (I5): PROCEDURE DIVISION USING io-pcb db-pcb, PCB(n) counting the I/O PCB; GN / GNP / DLET / CHKP answer
    DIBSTAT, which a batch port now has (the CICS lane's DIB)."""
    r = _translate(tmp_path, _bmp(_bmp_stmt(stmt)))
    assert not r.stats["holes"], r.stats["holes"]
    java = r.java
    assert re.search(r"DetDli\.enterBmp\(\w+, \w+\);", java), java
    assert re.search(call, java), java
    assert re.search(r"Cobol\.move\(__PKG__|Cobol\.move\(p\.cobolrt\.dli\.DetDli", java) or "Cobol.move(" in java
    assert "DetDli.leave();" in java
    assert "parmText" not in java


@pytest.mark.parametrize(
    "stmt, why",
    [
        ("EXEC DLI CHKP END-EXEC", "only ID(area) is modelled"),
        ("EXEC DLI CHKP ID(CHK-ID) SAVE END-EXEC", "only ID(area) is modelled"),
        ("EXEC DLI CHKP ID('RMAD0001') END-EXEC", "not a data area"),
        ("EXEC DLI ISRT USING PCB(2) SEGMENT(DEPT) FROM(SEG-A) END-EXEC", None),
        ("EXEC DLI XRST END-EXEC", "this command is not modelled"),
        ("EXEC DLI ROLB END-EXEC", "this command is not modelled"),
        ("EXEC DLI GN USING PCB(2) SEGMENT(DEPT) INTO(SEG-A) FIELDLENGTH(4) END-EXEC", "only PCB, SEGMENT, WHERE and INTO"),
    ],
)  # fmt: skip
def test_a_bmp_exec_dli_not_modelled_is_a_hole_by_name(tmp_path, stmt, why):
    r = _translate(tmp_path, _bmp(_bmp_stmt(stmt)))
    if why is None:  # the writes are the CICS lane's forms: the same DetDli calls in a BMP
        assert not r.stats["holes"], r.stats["holes"]
        assert "DetDli.execIsrt(" in r.java
        return
    assert len(r.stats["holes"]) == 1 and why in r.stats["holes"][0], r.stats["holes"]


def test_a_bmp_supplies_only_dibstat_of_the_dib(tmp_path):
    """#5857: the DIB of a BMP is the CICS lane's: DIBSTAT (the only field the runtime sets) reads, any other DIB field
    (DIBSEGM) is `no such item`, a hole by name."""
    r = _translate(tmp_path, _bmp(_bmp_stmt("EXEC DLI GN USING PCB(2) SEGMENT(DEPT) INTO(SEG-A) END-EXEC")
                                  + ["    MOVE DIBSEGM TO SEG-B"]))  # fmt: skip
    assert len(r.stats["holes"]) == 1 and "DIBSEGM" in r.stats["holes"][0], r.stats["holes"]


def test_chkp_outside_a_bmp_is_a_hole_by_name_and_cbltdli_in_a_bmp_is_not(tmp_path):
    r = _translate_cics(tmp_path, _cics_program(_wrap("EXEC DLI CHKP ID(IOA) END-EXEC")))
    assert any("CHKP" in h for h in r.stats["holes"]), r.stats["holes"]
    r = _translate(tmp_path, _bmp(["    CALL 'CBLTDLI' USING FN DB-PCB SEG-A"]))
    assert not any("CBLTDLI" in h for h in r.stats["holes"]), r.stats["holes"]  # #5233: a BMP's CBLTDLI is modelled
    # a USING of one item is not a BMP's I/O PCB and DB PCB: EXEC DLI stays a hole outside CICS
    r = _translate(tmp_path, _bmp(_bmp_stmt("EXEC DLI GN USING PCB(2) SEGMENT(DEPT) INTO(SEG-A) END-EXEC"),
                                  using=" USING IO-PCB"))  # fmt: skip
    assert any("EXEC DLI outside CICS" in h for h in r.stats["holes"]), r.stats["holes"]


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_detdli_bmp_entry_numbers_pcbs_after_the_io_pcb_and_chkp_releases_positions(tmp_path):
    """enterBmp: PCB(1) is the I/O PCB (refused by name), PCB(2) the first DB PCB; a GN walks on, CHKP answers blank
    and the next GN starts at the database's beginning; a CHKP ID of another length, or CHKP after a SCHD (not a BMP),
    is refused by name."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    _stage(tmp_path / "dli")
    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    d = "t.cobolrt.dli.DetDli"
    refused = "catch (UnsupportedOperationException e) { p(e.getMessage()); }"
    steps = [
        f'{d}.enterBmp(io, m1, m2);',
        f'try {{ {d}.get("GN", 1, into, {d}.ssa("DEPT")); }} {refused}',
        f'p({d}.get("GN", 2, into, {d}.ssa("DEPT")) + new String(st.bytes, 0, 4));',
        f'p({d}.get("GN", 2, into, {d}.ssa("DEPT")) + new String(st.bytes, 0, 4));',
        f'p({d}.checkpoint(id));',
        f'p({d}.get("GN", 2, into, {d}.ssa("DEPT")) + new String(st.bytes, 0, 4));',
        f'try {{ {d}.checkpoint(sid); }} {refused}',
        f'try {{ {d}.get("GN", 4, into); }} {refused}',
        f'{d}.reset(); {d}.schedule("LVLPSB", true);',
        f'try {{ {d}.checkpoint(id); }} {refused}',
    ]  # fmt: skip
    setup = ("static t.cobolrt.Storage st = new t.cobolrt.Storage(64); "
             "static t.cobolrt.Field into = t.cobolrt.Field.group(st, 0, 20); "
             "static t.cobolrt.Field io = t.cobolrt.Field.group(new t.cobolrt.Storage(8), 0, 8); "
             "static t.cobolrt.Field m1 = t.cobolrt.Field.group(new t.cobolrt.Storage(64), 0, 64); "
             "static t.cobolrt.Field m2 = t.cobolrt.Field.group(new t.cobolrt.Storage(64), 0, 64); "
             "static t.cobolrt.Field id = t.cobolrt.Field.group(new t.cobolrt.Storage(8), 0, 8); "
             "static t.cobolrt.Field sid = t.cobolrt.Field.group(new t.cobolrt.Storage(4), 0, 4); ")  # fmt: skip
    (src / "Main.java").write_text(
        'public class Main { static void p(String s) { System.out.println("[" + s + "]"); } '
        f"{setup}public static void main(String[] a) {{ {' '.join(steps)} }} }}\n"
    )
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", f"-Dgitgalaxy.dli.dir={tmp_path / 'dli'}", "-cp", str(tmp_path / "classes"),  # noqa: S603
                          "Main"], capture_output=True, check=True).stdout.decode("utf-8").splitlines()  # fmt: skip
    io_pcb = "CBLTDLI: an EXEC DLI database command on PCB(1), the I/O PCB is not modelled"
    no_pcb = "CBLTDLI: a PCB number the scheduled PSB does not have is not modelled"
    assert out == [f"[{io_pcb}]", "[  D100]", "[  D200]", "[  ]", "[  D100]",
                   "[CBLTDLI: a CHKP ID that is not 8 bytes is not modelled]", f"[{no_pcb}]",
                   "[CBLTDLI: an EXEC DLI CHKP outside a BMP entered by USING its I/O PCB is not modelled]"]  # fmt: skip


# #10046: a GSAM PCB that is not load mode (LS). A reading one would have GSAM put a record search argument in the mask's
# key feedback area, which neither runtime models.
GSAM_NOT_LOAD = ("G", "GO", "GS", "GSP", "L", "A")
# #10046: what may follow a psb.cfg GSAM line's record length is LARGE alone
GSAM_BAD_FORMAT = ("BASIC", "EXTENDED", "LARGEFORMAT", "LARGE X")
GSAM_FORMAT_REFUSAL = "CBLTDLI: a GSAM data set format other than LARGE is not modelled"
# #10046: a GSAM ISRT takes an I/O area and an optional RSA, and no SSA
GSAM_RSA_REFUSAL = "CBLTDLI: a GSAM ISRT with a record search argument (RSA) is not modelled"
GSAM_EXTRA_REFUSAL = "CBLTDLI: a GSAM ISRT with more arguments than an I/O area and an RSA is not modelled"
# #10046: OPEN and CLSE are GSAM's own calls, not unknown function codes
GSAM_OPEN_REFUSAL = "CBLTDLI: a GSAM OPEN or CLSE call is not modelled"


def _gsam_procopt_refusal(procopt: str) -> str:
    return f"CBLTDLI: a GSAM PCB with PROCOPT {procopt} (only LS, load mode) is not modelled"


GSAM_MAIN = """
import {pkg}.cobolrt.Field;
import {pkg}.cobolrt.Storage;
import {pkg}.cobolrt.dli.DetDli;

public class Main {{
    static Field area(String s, int n) {{
        Storage st = new Storage(n);
        byte[] b = s.getBytes(java.nio.charset.StandardCharsets.ISO_8859_1);
        System.arraycopy(b, 0, st.bytes, 0, Math.min(n, b.length));
        return Field.group(st, 0, n);
    }}

    static String call(Field mask, String fn, Field io, Field... ssas) {{
        try {{
            DetDli.call(area(fn, 4), mask, io, ssas);
            return "[" + new String(mask.storage().bytes, mask.offset() + 10, 2) + "]";
        }} catch (UnsupportedOperationException e) {{
            return e.getMessage();
        }}
    }}

    public static void main(String[] a) {{
        Field m1 = area("", 36);
        Field m2 = area("", 36);
        try {{
            DetDli.enter(a[0].equals("dup") ? new Field[] {{ m1, m2 }} : new Field[] {{ m1 }});
        }} catch (UnsupportedOperationException e) {{
            System.out.println(e.getMessage());
            return;
        }}
        System.out.println("mask [" + new String(m1.storage().bytes, 0, 16) + "]");
        System.out.println("name [" + new String(m1.storage().bytes, 20, 8) + "]");
        System.out.println("kfblen " + java.nio.ByteBuffer.wrap(m1.storage().bytes, 28, 4).getInt());
        System.out.println(call(m1, "ISRT", area("AAAAAAAA", 8)));
        System.out.println(call(m1, "ISRT", area("BBBBBBBBXXXX", 12)));
        for (String fn : new String[] {{ "GU  ", "GN  ", "GNP ", "REPL", "DLET" }}) {{
            System.out.println(fn + " " + call(m1, fn, area("CCCCCCCC", 8)));
        }}
        Field io = area("DDDDDDDD", 8);
        for (Field rsa : new Field[] {{ area("", 8), area("", 12), area("SEG     ", 8) }}) {{
            System.out.println(call(m1, "ISRT", io, rsa));
        }}
        System.out.println(call(m1, "ISRT", io, area("", 8), area("", 8)));
        System.out.println(call(m1, "ISRT", io, area("", 8), area("", 8), area("", 8)));
        System.out.println(call(m1, "GN  ", io, area("", 8)));
        System.out.println(call(m1, "ISRT", area("EEEE", 4)));
        for (String fn : new String[] {{ "OPEN", "CLSE" }}) {{
            System.out.println(call(m1, fn, area("", 4)));
            System.out.println(call(m1, fn, area("OUTA", 4)));
        }}
        System.out.println(call(m1, "XXXX", area("", 4)));
        DetDli.leave();
    }}
}}
"""


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_detdli_a_gsam_pcb_in_load_mode_appends_records_and_refuses_what_it_does_not_model(tmp_path):
    """#5233, RT-DLI-GSAM (DetDli.gsamCall): ISRT appends one record of the DBD's length (the I/O area's first 8 bytes), any
    other function is AM, the mask's segment level is blank and its segment name GSAM at entry; an RSA argument (#10046), more
    arguments than that, an I/O area shorter than the record and a second GSAM PCB on the database are refused by name."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    (src / "Main.java").write_text(GSAM_MAIN.format(pkg="t"))
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip

    def run(psb: str, arg: str) -> tuple[list[str], Path]:
        work = tmp_path / arg
        (work / "dli").mkdir(parents=True)
        (work / "out").mkdir()
        (work / "dli" / "dbd.cfg").write_text("", encoding="ascii")
        (work / "dli" / "psb.cfg").write_text(psb, encoding="ascii")
        out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8",  # noqa: S603
                              f"-Dgitgalaxy.dli.dir={work / 'dli'}", f"-Dgitgalaxy.dli.out={work / 'out'}",
                              "-cp", str(tmp_path / "classes"), "Main", arg], capture_output=True,
                             check=True).stdout.decode("utf-8").splitlines()  # fmt: skip
        return out, work / "out" / "G.out"

    lines, records = run("GSAM G LS 8\n", "one")
    assert lines[0] == "mask [G           LS  ]"  # DBD name, blank level and status, PROCOPT
    assert lines[1] == "name [GSAM    ]"  # the database type, at scheduling
    assert lines[2] == "kfblen 12"  # #10046: 16 on a large format data set
    assert lines[3:] == [
        "[  ]",
        "[  ]",
        "GU   [AM]",
        "GN   [AM]",
        "GNP  [AM]",
        "REPL [AM]",
        "DLET [AM]",
        *[GSAM_RSA_REFUSAL] * 3,  # a blank 8-byte, a blank 12-byte and a filled argument alike
        *[GSAM_EXTRA_REFUSAL] * 2,
        "[AM]",  # a read with an RSA is still the load PCB's AM
        "CBLTDLI: a GSAM ISRT whose I/O area is shorter than the DBD's record is not modelled",
        *[GSAM_OPEN_REFUSAL] * 4,  # OPEN and CLSE, with and without an open option
        "[AD]",  # an unknown function code is still AD
    ]
    assert records.read_bytes() == b"AAAAAAAABBBBBBBB"
    dup, _ = run("GSAM G LS 8\nGSAM G LS 8\n", "dup")
    assert dup == ["CBLTDLI: two GSAM PCBs on one database is not modelled"]
    for procopt in GSAM_NOT_LOAD:  # #10046: refused at entry, not answered AM
        out, _ = run(f"GSAM G {procopt} 8\n", procopt)
        assert out == [_gsam_procopt_refusal(procopt)], procopt
    large, _ = run("GSAM G LS 8 LARGE\n", "large")
    assert large[2] == "kfblen 16" and large[:2] + large[3:] == lines[:2] + lines[3:]
    for i, tail in enumerate(GSAM_BAD_FORMAT):
        out, _ = run(f"GSAM G LS 8 {tail}\n", f"format{i}")
        assert out == [GSAM_FORMAT_REFUSAL], tail


def _gsam_name_program() -> str:
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. DLIGSNM.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01  IOA PIC X(8) VALUE 'AAAAAAAA'.", "01  F-ISRT PIC X(4) VALUE 'ISRT'.", "01  F-GN PIC X(4) VALUE 'GN  '.",
             "01  F-OPEN PIC X(4) VALUE 'OPEN'.", "01  F-CLSE PIC X(4) VALUE 'CLSE'.",
             "01  N PIC 9(4).", "LINKAGE SECTION."]  # fmt: skip
    for n in (1, 2):
        lines += [f"01  PCB{n}.", f"    05 P{n}-DBD PIC X(8).", f"    05 P{n}-LEVEL PIC X(2).",
                  f"    05 P{n}-STATUS PIC X(2).", "    05 FILLER PIC X(8).", f"    05 P{n}-SEGNAME PIC X(8).",
                  f"    05 P{n}-KFBLEN PIC S9(8) COMP.", "    05 FILLER PIC X(14)."]  # fmt: skip
    lines += ["PROCEDURE DIVISION.", "MAIN-PARA.", "    ENTRY 'DLITCBL' USING PCB1 PCB2.",
              "    DISPLAY 'DB [' P1-SEGNAME ']'", "    DISPLAY 'GS [' P2-LEVEL '][' P2-SEGNAME ']'",
              "    MOVE P1-KFBLEN TO N", "    DISPLAY 'DBLEN ' N",
              "    MOVE P2-KFBLEN TO N", "    DISPLAY 'GSLEN ' N",
              "    CALL 'CBLTDLI' USING F-ISRT PCB2 IOA",
              "    DISPLAY 'ISRT [' P2-STATUS '][' P2-SEGNAME ']'",
              "    MOVE P2-KFBLEN TO N", "    DISPLAY 'GSLEN ' N",
              "    CALL 'CBLTDLI' USING F-GN PCB2 IOA", "    DISPLAY 'GN [' P2-STATUS ']'",
              "    MOVE P2-KFBLEN TO N", "    DISPLAY 'GSLEN ' N",
              "    CALL 'CBLTDLI' USING F-OPEN PCB1 IOA", "    DISPLAY 'DBOPEN [' P1-STATUS ']'",
              "    CALL 'CBLTDLI' USING F-CLSE PCB1 IOA", "    DISPLAY 'DBCLSE [' P1-STATUS ']'", "    GOBACK."]  # fmt: skip
    return "\n".join(" " * 7 + ln for ln in lines) + "\n"


@E2E
@pytest.mark.parametrize("large, kfblen", [(False, "0012"), (True, "0016")])
def test_a_gsam_pcb_mask_names_gsam_at_scheduling_on_both_runtimes(tmp_path, large, kfblen):
    """IBM: at scheduling the database type is put in SEGNAME (register I4). A HIDAM PCB's stays blank (no stated value);
    GSAM does not use the field afterwards, so an ISRT leaves it. A GSAM PCB's key feedback length is 12, or 16 on a large
    format data set (register I4), at scheduling and after a successful and an AM call; the HIDAM PCB's is 0 before its first call."""
    psb = ("DBPCB    PCB     TYPE=DB,DBDNAME=LVLDBD,PROCOPT=G,KEYLEN=10\n         SENSEG  NAME=DEPT,PARENT=0\n"
           "         SENSEG  NAME=EMP,PARENT=DEPT\n         SENSEG  NAME=SKILL,PARENT=EMP\n"
           "         SENSEG  NAME=PROJ,PARENT=DEPT\n"
           "GSPCB    PCB     TYPE=GSAM,DBDNAME=G,PROCOPT=LS\n"
           "         PSBGEN  LANG=COBOL,PSBNAME=GSNPSB,CMPAT=NO\n         END\n")  # fmt: skip
    expected = ["DB [        ]", "GS [  ][GSAM    ]", "DBLEN 0000", f"GSLEN {kfblen}", "ISRT [  ][GSAM    ]",
                f"GSLEN {kfblen}", "GN [AM]", f"GSLEN {kfblen}",
                "DBOPEN [AD]", "DBCLSE [AD]"]  # OPEN / CLSE on a database PCB are as before  # fmt: skip
    for side, run in (("cobol", _cobol_side), ("java", _java_side)):
        out, _ = run(tmp_path / side, prog="DLILVL", edit=lambda _: _gsam_name_program(), psb=psb, large=large)
        assert _lines(out) == expected, side
        assert (tmp_path / side / "dliout" / "G.out").read_bytes() == b"AAAAAAAA", side


@E2E
def test_ggdli_refuses_a_gsam_pcb_that_is_not_load_mode(tmp_path):
    """#10046, the C twin of DetDli.buildPcbs: psb.cfg is rewritten after the harness (which refuses these itself)."""
    psb = ("GSPCB    PCB     TYPE=GSAM,DBDNAME=G,PROCOPT=LS\n"
           "         PSBGEN  LANG=COBOL,PSBNAME=GSNPSB,CMPAT=NO\n         END\n")  # fmt: skip
    pcbs = _stage(tmp_path / "dli", SEED, psb)
    shutil.copy(ei.STUB, tmp_path / "ggdli.c")
    cbl = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. DLITCBL.", "DATA DIVISION.", "LINKAGE SECTION.", "01  PCB1 PIC X(36).",
           "PROCEDURE DIVISION USING PCB1.", "    DISPLAY 'ENTERED'", "    GOBACK."]  # fmt: skip
    (tmp_path / "P.cbl").write_text("\n".join(" " * 7 + ln for ln in cbl) + "\n")
    (tmp_path / "EQDRIVER.cbl").write_text("\n".join(" " * 7 + ln for ln in ei.cobol_driver("DLITCBL", pcbs)) + "\n")
    runs = "; ".join(f"echo 'GSAM G {p} 8' > dli/psb.cfg; ./prog 2>&1; echo rc=$?" for p in ("LS", *GSAM_NOT_LOAD))
    formats = ("LARGE", *GSAM_BAD_FORMAT)
    runs += "; " + "; ".join(f"echo 'GSAM G LS 8 {f}' > dli/psb.cfg; ./prog 2>&1; echo rc=$?" for f in formats)
    script = (
        f"cobc -x -std=ibm -o prog EQDRIVER.cbl P.cbl ggdli.c && export GGDLI_DIR=/w/dli GGDLI_OUT=/w && {{ {runs}; }}"
    )
    run = subprocess.run(["docker", "run", "--rm", "-v", f"{tmp_path}:/w", "-w", "/w", IMAGE, "sh", "-c", script],  # noqa: S607
                         capture_output=True, text=True, check=False)  # fmt: skip
    refused = [ln for p in GSAM_NOT_LOAD for ln in (_gsam_procopt_refusal(p), "rc=98")]
    refused += ["ENTERED", "rc=0", *[GSAM_FORMAT_REFUSAL, "rc=98"] * len(GSAM_BAD_FORMAT)]
    assert run.stdout.splitlines() == ["ENTERED", "rc=0", *refused], run.stdout + run.stderr


@E2E
def test_ggdli_names_what_a_gsam_isrt_may_not_pass(tmp_path):
    """#10046, the C twin of DetDli.gsamCall's argument checks, and the call with no I/O area, which only COBOL can make."""
    psb = ("GSPCB    PCB     TYPE=GSAM,DBDNAME=G,PROCOPT=LS\n"
           "         PSBGEN  LANG=COBOL,PSBNAME=GSNPSB,CMPAT=NO\n         END\n")  # fmt: skip
    pcbs = _stage(tmp_path / "dli", SEED, psb)
    shutil.copy(ei.STUB, tmp_path / "ggdli.c")
    isrt = "CALL 'CBLTDLI' USING F-ISRT PCB1"
    calls = (isrt, f"{isrt} IOA R8", f"{isrt} IOA R12", f"{isrt} IOA R8 R8", f"{isrt} IOA R8 R8 R8",
             "CALL 'CBLTDLI' USING F-GN PCB1 IOA R8",
             # #10046: OPEN and CLSE refuse with no I/O area and with an open option; an unknown code stays AD
             "CALL 'CBLTDLI' USING F-OPEN PCB1", "CALL 'CBLTDLI' USING F-OPEN PCB1 F-OUTA",
             "CALL 'CBLTDLI' USING F-CLSE PCB1", "CALL 'CBLTDLI' USING F-CLSE PCB1 F-OUTA",
             "CALL 'CBLTDLI' USING F-XXXX PCB1")  # fmt: skip
    cbl = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. DLITCBL.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
           "01  F-ISRT PIC X(4) VALUE 'ISRT'.", "01  F-GN PIC X(4) VALUE 'GN  '.", "01  IOA PIC X(8) VALUE 'AAAAAAAA'.",
           "01  R8 PIC X(8).", "01  R12 PIC X(12).", "01  V PIC 99.",
           "01  F-OPEN PIC X(4) VALUE 'OPEN'.", "01  F-CLSE PIC X(4) VALUE 'CLSE'.", "01  F-OUTA PIC X(4) VALUE 'OUTA'.",
           "01  F-XXXX PIC X(4) VALUE 'XXXX'.", "LINKAGE SECTION.", "01  PCB1.",
           "    05 FILLER PIC X(10).", "    05 ST PIC X(2).", "    05 FILLER PIC X(24).",
           "PROCEDURE DIVISION USING PCB1.", "    ACCEPT V", "    EVALUATE V"]  # fmt: skip
    for i, call in enumerate(calls, 1):
        cbl += [f"    WHEN {i}", f"        {call}"]
    cbl += ["    END-EVALUATE", "    DISPLAY '[' ST ']'", "    GOBACK."]
    (tmp_path / "P.cbl").write_text("\n".join(" " * 7 + ln for ln in cbl) + "\n")
    (tmp_path / "EQDRIVER.cbl").write_text("\n".join(" " * 7 + ln for ln in ei.cobol_driver("DLITCBL", pcbs)) + "\n")
    runs = "; ".join(f"echo {i} | ./prog 2>&1; echo rc=$?" for i in range(1, len(calls) + 1))
    script = (
        f"cobc -x -std=ibm -o prog EQDRIVER.cbl P.cbl ggdli.c && export GGDLI_DIR=/w/dli GGDLI_OUT=/w && {{ {runs}; }}"
    )
    run = subprocess.run(["docker", "run", "--rm", "-v", f"{tmp_path}:/w", "-w", "/w", IMAGE, "sh", "-c", script],  # noqa: S607
                         capture_output=True, text=True, check=False)  # fmt: skip
    refused = [
        "CBLTDLI: a GSAM ISRT with no I/O area is not modelled",
        *[GSAM_RSA_REFUSAL] * 2,
        *[GSAM_EXTRA_REFUSAL] * 2,
    ]
    expected = [ln for name in refused for ln in (name, "rc=98")]
    opens = [GSAM_OPEN_REFUSAL, "rc=98"] * 4
    assert run.stdout.splitlines() == [*expected, "[AM]", "rc=0", *opens, "[AD]", "rc=0"], run.stdout + run.stderr


# #10046: no EXEC DLI command reaches a GSAM PCB: both runtimes refuse by name, before its SEGMENTs are read. The PSB's
# DB PCB is PCB(1) and still answers; the GSAM PCB is PCB(2).
GSAM_EXEC_REFUSAL = "CBLTDLI: an EXEC DLI command on a GSAM PCB is not modelled"
GSAM_EXEC_PSB = (
    "DBPCB    PCB     TYPE=DB,DBDNAME=LVLDBD,PROCOPT=A,KEYLEN=10\n"
    "         SENSEG  NAME=DEPT,PARENT=0\n         SENSEG  NAME=EMP,PARENT=DEPT\n"
    "         SENSEG  NAME=SKILL,PARENT=EMP\n         SENSEG  NAME=PROJ,PARENT=DEPT\n"
    "GSPCB    PCB     TYPE=GSAM,DBDNAME=G,PROCOPT=LS\n"
    "         PSBGEN  LANG=COBOL,PSBNAME=GSNPSB,CMPAT=NO\n         END\n"
)
GSAM_EXEC_VERBS = ("GU", "GN", "GNP", "ISRT", "REPL", "DLET")

GSAM_EXEC_MAIN = """
import t.cobolrt.Field;
import t.cobolrt.Storage;
import t.cobolrt.dli.DetDli;

public class Main {
    static Field area(String s, int n) {
        Storage st = new Storage(n);
        byte[] b = s.getBytes(java.nio.charset.StandardCharsets.ISO_8859_1);
        System.arraycopy(b, 0, st.bytes, 0, Math.min(n, b.length));
        return Field.group(st, 0, n);
    }

    static void run(java.util.function.Supplier<String> command) {
        try {
            System.out.println("[" + command.get() + "]");
        } catch (UnsupportedOperationException e) {
            System.out.println(e.getMessage());
        }
    }

    public static void main(String[] a) {
        DetDli.schedule("GSNPSB", true);
        Field io = area("AAAAAAAA", 20);
        Field seg = area("DEPT     ", 9);
        for (String verb : new String[] { "GU", "GN", "GNP" }) {
            run(() -> DetDli.get(verb, 2, io));
            run(() -> DetDli.get(verb, 2, io, seg));
            run(() -> DetDli.get(verb, 2, io, 20));
            run(() -> DetDli.get(verb, 2, io, 20, seg));
        }
        run(() -> DetDli.execIsrt(2, io));
        run(() -> DetDli.execIsrt(2, io, seg));
        run(() -> DetDli.execIsrt(2, io, 20));
        run(() -> DetDli.execIsrt(2, io, 20, seg));
        for (String verb : new String[] { "REPL", "DLET" }) {
            run(() -> DetDli.execChange(verb, 2, io, "DEPT"));
            run(() -> DetDli.execChange(verb, 2, io, "DEPT", 20));
        }
        run(() -> DetDli.get("GU", 1, io));
    }
}
"""


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_detdli_refuses_every_exec_dli_command_on_a_gsam_pcb_by_name(tmp_path):
    """#10046: GU / GN / GNP, ISRT, REPL and DLET, with and without a SEGMENT and a SEGLENGTH, are refused alike (they
    answered AM, or ISRT's SEGMENT was read as a record search argument). The DB PCB of the same PSB still answers."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    _stage(tmp_path / "dli", SEED, GSAM_EXEC_PSB)
    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    (src / "Main.java").write_text(GSAM_EXEC_MAIN)
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
               *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8",  # noqa: S603
                          f"-Dgitgalaxy.dli.dir={tmp_path / 'dli'}", "-cp", str(tmp_path / "classes"), "Main"],
                         capture_output=True, check=True).stdout.decode("utf-8").splitlines()  # fmt: skip
    assert out == [*[GSAM_EXEC_REFUSAL] * 20, "[  ]"]  # 12 gets, 4 ISRTs, 4 REPL / DLETs


@E2E
def test_ggdli_refuses_every_exec_dli_command_on_a_gsam_pcb_by_name(tmp_path):
    """#10046, the C twin (GGDLIX), through the command stub's own entry points, with and without a SEGMENT."""
    _stage(tmp_path / "dli", SEED, GSAM_EXEC_PSB)
    shutil.copy(ei.STUB, tmp_path / "ggdli.c")
    calls = [(verb, 2, seg) for verb in GSAM_EXEC_VERBS for seg in (False, True)] + [("GU", 1, False)]
    cbl = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. P.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
           "01  ST PIC XX.", "01  IOA PIC X(20).", "01  SPEC PIC X(18) VALUE 'DEPT'.", "01  V PIC X.",
           "01  N PIC 99.", "PROCEDURE DIVISION.", "    ACCEPT N",
           "    CALL 'GGDLISCHD' USING BY REFERENCE ST BY VALUE 1", "    EVALUATE N"]  # fmt: skip
    for i, (verb, pcb, seg) in enumerate(calls, 1):
        cbl += [f"    WHEN {i}", "        CALL 'GGDLIX' USING BY REFERENCE ST",
                f"            BY CONTENT '{verb:<4}' BY VALUE {pcb}", "            BY REFERENCE IOA BY VALUE 20"]  # fmt: skip
        if seg:
            cbl += ["            BY REFERENCE SPEC V BY VALUE 0"]
    cbl += ["    END-EVALUATE", "    DISPLAY '[' ST ']'", "    STOP RUN."]
    (tmp_path / "P.cbl").write_text("".join(f"       {ln}\n" for ln in cbl), encoding="ascii")
    runs = "; ".join(f"echo {i} | ./prog 2>&1; echo rc=$?" for i in range(1, len(calls) + 1))
    script = f"cobc -x -std=ibm -o prog P.cbl ggdli.c && export GGDLI_DIR=/w/dli GGDLI_OUT=/w && {{ {runs}; }}"
    run = subprocess.run(["docker", "run", "--rm", "-v", f"{tmp_path}:/w", "-w", "/w", IMAGE, "sh", "-c", script],  # noqa: S607
                         capture_output=True, text=True, check=False)  # fmt: skip
    refused = [GSAM_EXEC_REFUSAL, "rc=98"] * (len(calls) - 1)
    assert run.stdout.splitlines() == [*refused, "[  ]", "rc=0"], run.stdout + run.stderr


@E2E
def test_a_path_isrt_with_an_area_shorter_than_its_segments_is_refused_by_the_java_runtime(tmp_path):
    # the C twin cannot see the area's size (register I5), so only the Java side refuses
    short = _swap("F-ISRT PCB1 IOP C-DD S-EMP", "F-ISRT PCB1 IOA C-DD S-EMP")
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", edit=short)
    assert "a path ISRT whose I/O area is shorter" in (e.value.stderr or b"").decode("utf-8")


# ---- #5233: load mode on a DB PCB (PROCOPT L / LS) -----------------------------------------------------------------
LOAD_PSB = ("LOADPCB  PCB     TYPE=DB,DBDNAME=LVLDBD,PROCOPT=L,KEYLEN=10\n"
            + "".join(f"         SENSEG  NAME={n},PARENT={par}\n"
                      for n, par in [("DEPT", 0), ("EMP", "DEPT"), ("SKILL", "EMP"), ("PROJ", "DEPT")])
            + "         PSBGEN  LANG=COBOL,PSBNAME=LOADPSB,CMPAT=NO\n         END\n")  # fmt: skip

# (call, segment, I/O area, IBM status): ISRT in hierarchic and key order loads; a duplicate key is LB, a lower key than
# the last twin LC, a segment type earlier than one already under the parent LE, no parent of its type loaded LD;
# every other function is AM (the call is not compatible with the load PROCOPT)
LOAD_STEPS = [
    ("ISRT", "DEPT", "D100SALES", "  "), ("ISRT", "EMP", "E001ALICE", "  "), ("ISRT", "SKILL", "S1COBOL", "  "),
    ("ISRT", "SKILL", "S2JAVA", "  "), ("ISRT", "SKILL", "S2JAVA", "LB"), ("ISRT", "SKILL", "S1COBOL", "LC"),
    ("ISRT", "EMP", "E002BOB", "  "), ("ISRT", "EMP", "E001ALICE", "LC"), ("ISRT", "PROJ", "P1ALPHA", "  "),
    ("ISRT", "EMP", "E003CAROL", "LE"), ("ISRT", "SKILL", "S3DB2", "LD"), ("ISRT", "DEPT", "D050OPS", "LC"),
    ("ISRT", "DEPT", "D100SALES", "LB"), ("ISRT", "DEPT", "D200OPS", "  "), ("ISRT", "SKILL", "S1COBOL", "LD"),
    ("GU", "DEPT", "", "AM"), ("GN", None, "", "AM"), ("GHU", "DEPT", "", "AM"), ("REPL", None, "", "AM"),
    ("DLET", None, "", "AM"),
]  # fmt: skip


def _load_program() -> str:
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. DLILOAD.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01  W-Q PIC 99 VALUE 0.", "01  IOA PIC X(60)."]  # fmt: skip
    for fn in sorted({c for c, *_ in LOAD_STEPS}):
        lines.append(f"01  F-{fn} PIC X(4) VALUE '{fn:<4}'.")
    for seg in ("DEPT", "EMP", "SKILL", "PROJ"):
        lines.append(f"01  S-{seg} PIC X(9) VALUE '{seg:<9}'.")
    lines += ["LINKAGE SECTION.", "01  PCB1.", "    05 P1-DBD PIC X(8).", "    05 P1-LEVEL PIC X(2).",
              "    05 P1-STATUS PIC X(2).", "    05 FILLER PIC X(34).", "PROCEDURE DIVISION.", "MAIN-PARA.",
              "    ENTRY 'DLITCBL' USING PCB1."]  # fmt: skip
    for i, (fn, seg, area, _) in enumerate(LOAD_STEPS, 1):
        lines += [f"    MOVE {i} TO W-Q", f"    MOVE '{area}' TO IOA"]
        ssa = f" S-{seg}" if seg and fn != "REPL" else ""
        lines += [f"    CALL 'CBLTDLI' USING F-{fn} PCB1 IOA{ssa}", "    DISPLAY 'Q' W-Q ' [' P1-STATUS ']'"]
    lines.append("    GOBACK.")
    return "\n".join(" " * 7 + ln for ln in lines) + "\n"


def test_a_load_mode_pcb_is_one_the_harness_models():
    pcbs = ei.psb(LOAD_PSB, "LOADPSB.psb", {"LVLDBD": ei.dbd((FIXTURE / "LVLDBD.dbd").read_text(), "LVLDBD.dbd")})
    assert [(p["dbd"], p["procopt"]) for p in pcbs] == [("LVLDBD", "L")]
    assert "PCB LVLDBD L 10" in ei.config({}, pcbs)[1]
    with pytest.raises(ei.Unsupported, match="load mode under CICS"):
        ei.psb(LOAD_PSB.replace("PROCOPT=L", "PROCOPT=LS"), "LOADPSB.psb", {"LVLDBD": ei.dbd(
            (FIXTURE / "LVLDBD.dbd").read_text(), "LVLDBD.dbd")}, cics=True)  # fmt: skip


@E2E
def test_load_mode_answers_lb_lc_ld_le_and_am_the_same_on_both_runtimes(tmp_path):
    expected = [f"Q{i:02d} [{st}]" for i, (*_, st) in enumerate(LOAD_STEPS, 1)]
    cobol_out, cobol_db = _cobol_side(
        tmp_path / "cobol", seed=b"", prog="DLILVL", edit=lambda _: _load_program(), psb=LOAD_PSB
    )
    java_out, java_db = _java_side(
        tmp_path / "java", seed=b"", prog="DLILVL", edit=lambda _: _load_program(), psb=LOAD_PSB
    )
    assert _lines(cobol_out) == expected
    assert _lines(java_out) == expected
    assert cobol_db == java_db
    keys = [(n, d[:4].decode("latin-1").strip()[: 2 if n in ("SKILL", "PROJ") else 4])
            for n, d in ei.split(cobol_db, {"DEPT": 20, "EMP": 20, "SKILL": 8, "PROJ": 12})]  # fmt: skip
    assert keys == [("DEPT", "D100"), ("EMP", "E001"), ("SKILL", "S1"), ("SKILL", "S2"), ("EMP", "E002"),
                    ("PROJ", "P1"), ("DEPT", "D200")]  # fmt: skip


@E2E
def test_load_mode_into_a_database_that_holds_segments_is_refused_by_both_runtimes(tmp_path):
    with pytest.raises(AssertionError, match="load mode into a database that already holds segments"):
        _cobol_side(tmp_path / "cobol", prog="DLILVL", edit=lambda _: _load_program(), psb=LOAD_PSB)
    with pytest.raises(subprocess.CalledProcessError):
        _java_side(tmp_path / "java", prog="DLILVL", edit=lambda _: _load_program(), psb=LOAD_PSB)


def _ceetdli(text: str) -> str:
    return text.replace("'CBLTDLI'", "'CEETDLI'")


@E2E
@pytest.mark.parametrize("prog", ["DLILVL", "DLICMD", "DLIBOOL"])
def test_ceetdli_answers_what_cbltdli_answers_on_both_runtimes(tmp_path, prog):
    """#5233: each fixture (every modelled call, status, command code and boolean SSA) with CBLTDLI renamed CEETDLI:
    both runtimes print what the unrenamed fixture prints and leave the same database."""
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog=prog, edit=_ceetdli)
    java_out, java_db = _java_side(tmp_path / "java", prog=prog, edit=_ceetdli)
    base_out, base_db = _cobol_side(tmp_path / "base", prog=prog)
    assert _lines(cobol_out) == _lines(java_out) == _lines(base_out)
    assert cobol_db == java_db == base_db


# ---- RT-DLI-CHANGE: how long a get-hold lasts ------------------------------------------------------------------------
HOLD_SSAS = {
    "D1": "DEPT    (DEPTNO  EQD100)", "D2": "DEPT    (DEPTNO  EQD200)", "PD2": "DEPT    *D(DEPTNO  EQD200)",
    "E1": "EMP     (EMPNO   EQE001)", "E2": "EMP     (EMPNO   EQE002)", "E3": "EMP     (EMPNO   EQE003)",
    "S1": "SKILL   (SKCODE  EQS1)",
}  # fmt: skip


def _hold_program(steps: list[tuple]) -> str:
    """Each step is (function, PCB number, SSA names, COBOL run before the call); its status is displayed."""
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. DLIHOLD.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01  IOA PIC X(40)."]  # fmt: skip
    lines += [f"01  F-{fn} PIC X(4) VALUE '{fn:<4}'." for fn in ("GU", "GHU", "REPL", "DLET")]
    lines += [f"01  Q-{n} PIC X({len(v)}) VALUE '{v}'." for n, v in HOLD_SSAS.items()]
    lines.append("LINKAGE SECTION.")
    for n in (1, 2):
        lines += [f"01  PCB{n}.", f"    05 P{n}-DBD PIC X(10).", f"    05 P{n}-STATUS PIC X(2).",
                  "    05 FILLER PIC X(34)."]  # fmt: skip
    lines += ["PROCEDURE DIVISION.", "MAIN-PARA.", "    ENTRY 'DLITCBL' USING PCB1 PCB2."]
    for i, (fn, pcb, ssas, before) in enumerate(steps, 1):
        if before:
            lines.append(f"    {before}")
        lines.append(f"    CALL 'CBLTDLI' USING F-{fn} PCB{pcb} IOA")
        lines += [f"        Q-{n}" for n in ssas]
        lines.append(f"    DISPLAY 'Q{i:02d} [' P{pcb}-STATUS ']'")
    lines.append("    GOBACK.")
    return "\n".join(" " * 7 + ln for ln in lines) + "\n"


def _name(value: str, at: int = 5) -> str:
    return f"MOVE '{value}' TO IOA({at}:5)"


# (step, IBM's status): "you can issue more than one REPL or DLET call" after one get-hold with no intervening call on
# the PCB; "multiple DLET calls are not" valid, nor a REPL of a deleted segment (DJ)
HOLD_STEPS = [
    (("GHU", 1, ("D1", "E1"), ""), "  "),
    (("REPL", 1, (), _name("FIRST")), "  "),
    (("REPL", 1, (), _name("AGAIN")), "  "),  # two REPLs
    (("DLET", 1, (), ""), "  "),  # REPL then DLET
    (("DLET", 1, (), ""), "DJ"),  # two DLETs
    (("REPL", 1, (), ""), "DJ"),
    (("GHU", 1, ("D1", "E2"), ""), "  "),
    (("DLET", 1, (), ""), "  "),
    (("DLET", 1, (), ""), "DJ"),
    (("GHU", 1, ("D2", "E3"), ""), "  "),
    (("REPL", 1, (), ""), "  "),
    (("GU", 1, ("D2", "E3"), ""), "  "),  # another call on the PCB ends the hold
    (("REPL", 1, (), ""), "DJ"),
    (("GHU", 1, ("PD2", "E3"), ""), "  "),  # a path get-hold: the second REPL still replaces both segments
    (("REPL", 1, (), _name("ONE")), "  "),
    (("REPL", 1, (), _name("TWO") + " MOVE 'THREE' TO IOA(25:5)"), "  "),
]


@E2E
def test_a_hold_survives_a_successful_repl_and_ends_at_a_dlet_on_both_runtimes(tmp_path):
    program = _hold_program([s for s, _ in HOLD_STEPS])
    expected = [f"Q{i:02d} [{st}]" for i, (_, st) in enumerate(HOLD_STEPS, 1)]
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", edit=lambda _: program)
    java_out, java_db = _java_side(tmp_path / "java", edit=lambda _: program)
    assert _lines(cobol_out) == _lines("\n".join(expected))
    assert _lines(java_out) == _lines("\n".join(expected))
    assert cobol_db == java_db
    segments = ei.split(cobol_db, {"DEPT": 20, "EMP": 20, "SKILL": 8, "PROJ": 12})
    data = {d[:4].decode("latin-1"): d[4:9].decode("latin-1") for _, d in segments}
    assert "E001" not in data and "E002" not in data
    assert (data["D200"], data["E003"]) == ("TWO  ", "THREE")


# where IBM does not say whether a hold is left, neither runtime guesses a status
UNSTATED_HOLDS = {
    "after-an-unsuccessful-repl": [
        ("GHU", 1, ("D1", "E1"), ""),
        ("REPL", 1, (), "MOVE 'E009' TO IOA(1:4)"),
        ("REPL", 1, (), "MOVE 'E001' TO IOA(1:4)"),
    ],  # fmt: skip
    "after-another-pcb-deleted-it": [
        ("GHU", 2, ("D1", "E1", "S1"), ""),
        ("GHU", 1, ("D1", "E1"), ""),
        ("DLET", 1, (), ""),
        ("REPL", 2, (), ""),
    ],  # fmt: skip
}


@E2E
@pytest.mark.parametrize("case", sorted(UNSTATED_HOLDS))
def test_a_hold_ibm_does_not_state_is_refused_by_name_on_both_runtimes(tmp_path, case):
    program = _hold_program(UNSTATED_HOLDS[case])
    psb = (FIXTURE / "LVLPSB.psb").read_text(encoding="latin-1").replace("PROCOPT=G", "PROCOPT=A")
    why = "a REPL / DLET after an unsuccessful REPL / DLET, or after another PCB deleted the held segment"
    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", edit=lambda _: program, psb=psb)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", edit=lambda _: program, psb=psb)
    assert why in (e.value.stderr or b"").decode("utf-8")


@pytest.mark.parametrize("verb", ["ISRT", "REPL"])
def test_the_oracle_translation_passes_a_seglength_and_one_no_segment_exceeds_when_absent(verb):
    """An absent SEGLENGTH must not read as -1: a stated -1 is refused as any short length is."""
    import equivalence_cics as ec  # noqa: E402

    repl = f"{verb} USING PCB(1) SEGMENT(A) FROM(X)"
    assert "    BY VALUE 999999999" in ec.translate_dli(repl)
    assert "    BY VALUE -1" in ec.translate_dli(repl + " SEGLENGTH(-1)")
    assert "    BY VALUE 30" in ec.translate_dli(repl + " SEGLENGTH(30)")


@pytest.mark.parametrize("verb", ["GU", "GN", "GNP"])
def test_the_oracle_translation_passes_a_gets_seglength(verb):
    import equivalence_cics as ec  # noqa: E402

    get = f"{verb} USING PCB(1) SEGMENT(A) INTO(X)"
    assert "    BY VALUE 999999999" in ec.translate_dli(get)
    assert "    BY VALUE -1" in ec.translate_dli(get + " SEGLENGTH(-1)")
    assert "    BY VALUE 30" in ec.translate_dli(get + " SEGLENGTH(30)")
    with pytest.raises(ec.Unsupported, match="SEGLENGTH twice"):
        ec.translate_dli(get + " SEGLENGTH(30) SEGLENGTH(8)")


# an ISRT whose FROM area, and so SEGLENGTH, is 30 bytes for the 20-byte DEPT; bytes 21-30 are not the segment's
LONG_ISRT = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DLICLNG.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-LONG                PIC X(30).
       01  WS-OUT                 PIC X(4) VALUE '[  ]'.
       PROCEDURE DIVISION.
           EXEC DLI SCHD PSB(LVLPSB) END-EXEC.
           MOVE 'D400FINANCE' TO WS-LONG.
           MOVE 'ZZZZZZZZZZ' TO WS-LONG(21:10).
           EXEC DLI ISRT USING PCB(1) SEGMENT(DEPT) FROM(WS-LONG)
                SEGLENGTH(LENGTH OF WS-LONG) END-EXEC.
           MOVE DIBSTAT TO WS-OUT(2:2).
           EXEC CICS SEND TEXT FROM(WS-OUT) LENGTH(4) END-EXEC.
           EXEC CICS RETURN END-EXEC.
"""


def _prove_long_isrt(tmp_path: Path, program: str, more_seed: tuple = ()) -> dict:
    sys.path.insert(0, str(ROOT / "tests" / "cobol_mainframe"))
    import test_equivalence_cics_dli as cics

    case = {**cics._case(), "program": "DLICLNG", "program_source": "cbl/DLICLNG.cbl"}
    csd = cics.CSD.replace("DLICDEM", "DLICLNG")
    case["ims"]["seed"]["LVLDBD"]["segments"][2:2] = [cics._seg(*s) for s in more_seed]  # under EMP E001
    return cics._prove(tmp_path, "DLICLNG", program, csd, case)


@E2E
def test_an_exec_dli_isrt_with_a_longer_seglength_stores_the_fixed_length_on_both_runtimes(tmp_path):
    """IBM (APIs, ISRT command): SEGLENGTH is the length of the I/O area the segment is obtained from and "must be
    greater than or equal to the length of the longest segment that can be processed by this call". DEPT is
    BYTES=20: the status is blank and the database holds the first 20 bytes of the 30."""
    report = _prove_long_isrt(tmp_path, LONG_ISRT)
    events = report["outputs"]["run"]["cobol"]
    assert [e["text"] for e in events if e.get("event") == "SEND-TEXT"] == ["[  ]"]
    (dbs,) = [e["dbs"] for e in events if e.get("event") == "DLI-DBS"]
    data = bytes.fromhex(dbs["LVLDBD"])
    assert b"DEPT    " + b"D400FINANCE".ljust(20) in data and b"Z" not in data, data


@E2E
@pytest.mark.parametrize("seglength", ["19", "-1"])
def test_an_exec_dli_isrt_with_a_shorter_seglength_is_still_refused(tmp_path, seglength):
    short = LONG_ISRT.replace("SEGLENGTH(LENGTH OF WS-LONG)", f"SEGLENGTH({seglength})")
    with pytest.raises(AssertionError, match="an ISRT whose SEGLENGTH is shorter than the segment"):
        _prove_long_isrt(tmp_path, short)


# the long ISRT, then a get-hold of that DEPT and a REPL from the same 30-byte area
LONG_REPL = LONG_ISRT.replace(
    "       01  WS-OUT ",
    "       01  WS-KEY                 PIC X(4) VALUE 'D400'.\n       01  WS-OUT ",
).replace(
    "           MOVE DIBSTAT TO WS-OUT(2:2).\n",
    """\
           EXEC DLI GU USING PCB(1) SEGMENT(DEPT) WHERE(DEPTNO = WS-KEY)
                INTO(WS-LONG) END-EXEC.
           MOVE 'D400RENAMED' TO WS-LONG.
           MOVE 'ZZZZZZZZZZ' TO WS-LONG(21:10).
           EXEC DLI REPL USING PCB(1) SEGMENT(DEPT) FROM(WS-LONG)
                SEGLENGTH(LENGTH OF WS-LONG) END-EXEC.
           MOVE DIBSTAT TO WS-OUT(2:2).
""",
)


@E2E
def test_an_exec_dli_repl_with_a_longer_seglength_stores_the_fixed_length_on_both_runtimes(tmp_path):
    """IBM (APIs, REPL command): SEGLENGTH "must be greater than or equal to the length of the longest segment that
    can be processed by this call"."""
    report = _prove_long_isrt(tmp_path, LONG_REPL)
    events = report["outputs"]["run"]["cobol"]
    assert [e["text"] for e in events if e.get("event") == "SEND-TEXT"] == ["[  ]"]
    (dbs,) = [e["dbs"] for e in events if e.get("event") == "DLI-DBS"]
    data = bytes.fromhex(dbs["LVLDBD"])
    assert b"DEPT    " + b"D400RENAMED".ljust(20) in data and b"Z" not in data, data


@E2E
def test_an_exec_dli_repl_with_a_shorter_seglength_is_refused(tmp_path):
    repl = "FROM(WS-LONG)\n                SEGLENGTH(LENGTH OF WS-LONG) END-EXEC.\n           MOVE DIBSTAT"
    assert LONG_REPL.count(repl) == 1
    short = LONG_REPL.replace(repl, repl.replace("LENGTH OF WS-LONG", "19"))
    with pytest.raises(AssertionError, match="an EXEC DLI REPL whose SEGLENGTH is shorter than the segment"):
        _prove_long_isrt(tmp_path, short)


# a SKILL (8 bytes) under EMP E001; the get under test is the line {get}
SKILL_SEED = (("SKILL", "JACOBOL"),)
SEG_GET = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. DLICLNG.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-LONG                PIC X(30) VALUE ALL 'Z'.
       01  WS-OUT                 PIC X(4) VALUE '[  ]'.
       PROCEDURE DIVISION.
           EXEC DLI SCHD PSB(LVLPSB) END-EXEC.
           EXEC DLI GU USING PCB(1) SEGMENT(DEPT) SEGMENT(EMP)
                INTO(WS-LONG) SEGLENGTH(20) END-EXEC.
           EXEC DLI {get} END-EXEC.
           MOVE DIBSTAT TO WS-OUT(2:2).
           EXEC CICS SEND TEXT FROM(WS-OUT) LENGTH(4) END-EXEC.
           EXEC CICS SEND TEXT FROM(WS-LONG) LENGTH(30) END-EXEC.
           EXEC CICS RETURN END-EXEC.
"""
SHORT_GET = "an EXEC DLI get whose SEGLENGTH is shorter than the longest segment"


@E2E
@pytest.mark.parametrize(
    "get, area",
    [
        # longer than the segment: the segment's 20 bytes, the rest of the area untouched
        ("GU USING PCB(1) SEGMENT(DEPT) INTO(WS-LONG)\n                SEGLENGTH(30)", "D100SALES".ljust(20)),
        # the last SEGMENT's length is enough, though the database has longer segments
        ("GNP USING PCB(1) SEGMENT(SKILL) INTO(WS-LONG)\n                SEGLENGTH(8)", "JACOBOL".ljust(8)),
        # unqualified: the longest segment of the database
        ("GN USING PCB(1) INTO(WS-LONG) SEGLENGTH(20)", "JACOBOL".ljust(8)),
    ],
    ids=["longer", "last-segment", "unqualified-longest"],
)  # fmt: skip
def test_an_exec_dli_get_with_a_long_enough_seglength_reads_the_segment_on_both_runtimes(tmp_path, get, area):
    report = _prove_long_isrt(tmp_path, SEG_GET.format(get=get), SKILL_SEED)
    events = report["outputs"]["run"]["cobol"]
    status, text = [e["text"] for e in events if e.get("event") == "SEND-TEXT"]
    assert status == "[  ]" and text.startswith(area) and text.endswith("Z" * 10), (status, text)


@E2E
@pytest.mark.parametrize(
    "get",
    [
        "GU USING PCB(1) SEGMENT(DEPT) INTO(WS-LONG)\n                SEGLENGTH(19)",
        "GNP USING PCB(1) SEGMENT(SKILL) INTO(WS-LONG)\n                SEGLENGTH(-1)",
        # the SKILL it would retrieve fits in 8 bytes, the database's longest segment does not
        "GN USING PCB(1) INTO(WS-LONG) SEGLENGTH(8)",
    ],
    ids=["shorter", "negative", "unqualified"],
)
def test_an_exec_dli_get_with_a_shorter_seglength_is_refused(tmp_path, get):
    with pytest.raises(AssertionError, match=SHORT_GET):
        _prove_long_isrt(tmp_path, SEG_GET.format(get=get), SKILL_SEED)


# ---- #10081: PCBs in a PSB ----------------------------------------------------------------------------------------
# IBM (PSBGEN): at most 2500 database PCBs in a PSB. The 192 areas of a batch / BMP entry are GnuCOBOL's limit, not
# IBM's: cobc takes at most 192 arguments on a CALL.
PCB_2501 = "CBLTDLI: more than 2500 database PCBs in a PSB is not modelled"
AREAS_193 = "CBLTDLI: an entry of more than 192 PCB areas is not modelled"


def _psb_of(dest: Path, count: int, last: str | None = None) -> None:
    """The level fixture's database under a psb.cfg of `count` DB PCBs, then `last` as one more line."""
    _stage(dest)
    lines = ["PCB LVLDBD G 10"] * count + ([last] if last else [])  # G: a get, not a get-hold
    (dest / "psb.cfg").write_text("\n".join(lines) + "\n", encoding="ascii")


# (name, how the PSB is entered, DB PCBs, one more psb.cfg line, what the run answers)
PCB_RUNS = [
    ("schd17", "schd", 17, None, "[  D100SALE]"),
    ("schd33", "schd", 33, None, "[  D100SALE]"),
    ("schd2500", "schd", 2500, None, "[  D100SALE]"),
    ("schd2501", "schd", 2501, None, PCB_2501),
    ("gsam2501", "schd", 2500, "GSAM G LS 8", PCB_2501),
    ("batch16", "batch", 16, None, "[entered LVLDBD]"),  # each entered run reads the last bound mask's DBD name
    ("batch17", "batch", 17, None, "[entered LVLDBD]"),
    ("batch192", "batch", 192, None, "[entered LVLDBD]"),
    ("batch193", "batch", 193, None, AREAS_193),
    ("bmp16", "bmp", 16, None, "[entered LVLDBD]"),
    ("bmp191", "bmp", 191, None, "[entered LVLDBD]"),  # the I/O PCB is the 192nd area
    ("bmp192", "bmp", 192, None, AREAS_193),
]


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_detdli_takes_ibms_2500_pcbs_and_the_entrys_192_areas(tmp_path):
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    (src / "Main.java").write_text("""import t.cobolrt.Field;
import t.cobolrt.Storage;
import t.cobolrt.dli.DetDli;

public class Main {
    static Field area() { return Field.group(new Storage(64), 0, 46); }
    public static void main(String[] a) {
        int n = Integer.parseInt(a[1]);
        try {
            if (a[0].equals("schd")) { // GU through the last PCB
                Storage st = new Storage(64);
                DetDli.schedule("LVLPSB", true);
                String status = DetDli.get("GU", n, Field.group(st, 0, 20));
                System.out.print("[" + status + new String(st.bytes, 0, 8) + "]");
                return;
            }
            Field[] areas = new Field[n];
            for (int i = 0; i < n; i++) areas[i] = area();
            if (a[0].equals("bmp")) DetDli.enterBmp(area(), areas);
            else DetDli.enter(areas);
            System.out.print("[entered " + new String(areas[n - 1].storage().bytes, 0, 6) + "]");
        } catch (UnsupportedOperationException e) {
            System.out.print(e.getMessage());
        }
    }
}
""")
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    got = {}
    for name, how, count, last, _ in PCB_RUNS:
        _psb_of(tmp_path / name, count, last)
        got[name] = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8",  # noqa: S603
                                    f"-Dgitgalaxy.dli.dir={tmp_path / name}", "-cp", str(tmp_path / "classes"), "Main",
                                    how, str(count)], capture_output=True, check=True).stdout.decode("utf-8")  # fmt: skip
    assert got == {name: want for name, *_, want in PCB_RUNS}


def _pcb_program(how: str, count: int) -> str:
    """The twin of Main above: SCHD and a GU through PCB `count`, or an entry of one area per PCB (192 at most, all a
    CALL can pass)."""
    areas = min(count + (how == "bmp"), 192)
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. PCBS.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01 ST PIC XX.", "01 IOA PIC X(20)."]  # fmt: skip
    lines += [f"01 A{i} PIC X(46)." for i in range(1, areas + 1)] + ["PROCEDURE DIVISION."]
    if how == "schd":
        lines += ["    CALL 'GGDLISCHD' USING BY REFERENCE ST BY VALUE 1",
                  "    CALL 'GGDLIX' USING BY REFERENCE ST BY CONTENT 'GU  '",
                  f"        BY VALUE {count} BY REFERENCE IOA BY VALUE 20",
                  "    DISPLAY '[' ST IOA(1:8) ']' WITH NO ADVANCING"]  # fmt: skip
    else:
        lines += [f"    CALL '{'GGDLIBMP' if how == 'bmp' else 'GGDLINIT'}' USING"]
        lines += [f"        A{i}" for i in range(1, areas + 1)]
        lines += [f"    DISPLAY '[entered ' A{areas}(1:6) ']'", "        WITH NO ADVANCING"]
    return "".join(f"       {ln}\n" for ln in [*lines, "    STOP RUN."])


@E2E
def test_the_stub_takes_ibms_2500_pcbs_and_the_entrys_192_areas(tmp_path):
    shutil.copy(ei.STUB, tmp_path / "ggdli.c")
    script = []
    for name, how, count, last, _ in PCB_RUNS:
        _psb_of(tmp_path / name, count, last)
        (tmp_path / name / "p.cbl").write_text(_pcb_program(how, count), encoding="ascii")
        script += [f"cobc -x -std=ibm -fsign=EBCDIC -o {name}/prog {name}/p.cbl ggdli.c || exit 1",
                   f"GGDLI_DIR=/w/{name} {name}/prog > {name}/out 2>&1; echo $? > {name}/rc"]  # fmt: skip
    run = subprocess.run(["docker", "run", "--rm", "-v", f"{tmp_path}:/w", "-w", "/w", IMAGE, "sh", "-c",  # noqa: S607
                          "\n".join(script)], capture_output=True, text=True, check=False)  # fmt: skip
    assert run.returncode == 0, run.stdout + run.stderr
    for name, *_, want in PCB_RUNS:
        out, rc = (tmp_path / name / "out").read_text(), (tmp_path / name / "rc").read_text().strip()
        assert want in out and rc == ("98" if want in (PCB_2501, AREAS_193) else "0"), (name, rc, out)


# The harness's own driver: a USING list past one fixed-format line (6 PCBs and up) is written one area a line.
@pytest.mark.parametrize(("count", "io"), [(1, False), (5, True), (6, False), (17, True), (192, False), (191, True)])
def test_the_driver_passes_every_pcb_area_within_fixed_format(count, io):
    import equivalence

    areas = (["PCB-IO"] if io else []) + [f"PCB-{i}" for i in range(1, count + 1)]
    text = equivalence._cbl(ei.cobol_driver("DLITCBL", [{}] * count, io=io))  # _cbl asserts the line length
    words = text.split()
    for name in ("GGDLIBMP" if io else "GGDLINIT", "DLITCBL"):
        at = words.index(f"'{name}'") + 2  # past USING
        assert words[at - 1 : at + len(areas)] == ["USING", *areas]


@E2E
@pytest.mark.parametrize(("count", "io"), [(192, False), (191, True)])
def test_the_harness_driver_enters_a_program_with_192_pcb_areas(tmp_path, count, io):
    import equivalence

    _psb_of(tmp_path, count)
    shutil.copy(ei.STUB, tmp_path / "ggdli.c")
    (tmp_path / "drv.cbl").write_text(equivalence._cbl(ei.cobol_driver("PCBS", [{}] * count, io=io)), encoding="ascii")
    names = [f"B{i}" for i in range(1, 193)]
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. PCBS.", "DATA DIVISION.", "LINKAGE SECTION.",
             *[f"01 {n} PIC X(46)." for n in names], "PROCEDURE DIVISION USING", *[f"    {n}" for n in names],
             "    .", "    DISPLAY '[' B192(1:6) ']'", "    GOBACK."]  # fmt: skip
    (tmp_path / "pcbs.cbl").write_text(equivalence._cbl(lines), encoding="ascii")
    run = subprocess.run(["docker", "run", "--rm", "-v", f"{tmp_path}:/w", "-w", "/w", "-e", "GGDLI_DIR=/w", IMAGE,  # noqa: S607
                          "sh", "-c", "cobc -x -std=ibm -fsign=EBCDIC -o prog drv.cbl pcbs.cbl ggdli.c && ./prog"],
                         capture_output=True, text=True, check=False)  # fmt: skip
    assert run.returncode == 0 and "[LVLDBD]" in run.stdout, run.stdout + run.stderr


# ---- #10081: the DL/I fault plan -------------------------------------------------------------------------------------
# Neither runtime bounds it (the stub read 32 lines and dropped the rest): the 33rd line fires.
FAULT_33 = ["REPL 99 AI"] * 32 + ["SCHD 1 TC"]


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_detdli_reads_the_33rd_line_of_a_fault_plan(tmp_path):
    from gitgalaxy.tools.cobol_to_java.det import program as P

    _stage(tmp_path / "dli")
    (tmp_path / "plan.txt").write_text("".join(f"# DLI {f}\n" for f in FAULT_33), encoding="ascii")
    src = tmp_path / "src"
    for rel, text in P.runtime_files("t", batch=False).items():
        if not rel.startswith(("cobolrt/cics/", "cobolrt/sql/")):
            (src / "t" / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / "t" / rel).write_text(text)
    (src / "Main.java").write_text("public class Main { public static void main(String[] a) { "
                                   'System.out.print("[" + t.cobolrt.dli.DetDli.schedule("LVLPSB", true) + "]"); } }\n')  # fmt: skip
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),  # noqa: S603
                    *map(str, src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8",  # noqa: S603
                          f"-Dgitgalaxy.dli.dir={tmp_path / 'dli'}", f"-Dgitgalaxy.faults.plan={tmp_path / 'plan.txt'}",
                          "-cp", str(tmp_path / "classes"), "Main"], capture_output=True, check=True)  # fmt: skip
    assert out.stdout.decode("utf-8") == "[TC]"


@E2E
def test_the_stub_reads_the_33rd_line_of_a_fault_plan(tmp_path):
    _stage(tmp_path)
    shutil.copy(ei.STUB, tmp_path / "ggdli.c")
    (tmp_path / "plan.txt").write_text("".join(f"{f}\n" for f in FAULT_33), encoding="ascii")
    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. PLAN33.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01 ST PIC XX.", "PROCEDURE DIVISION.", "    CALL 'GGDLISCHD' USING BY REFERENCE ST BY VALUE 1",
             "    DISPLAY '[' ST ']'", "    STOP RUN."]  # fmt: skip
    (tmp_path / "p.cbl").write_text("".join(f"       {ln}\n" for ln in lines), encoding="ascii")
    run = subprocess.run(["docker", "run", "--rm", "-v", f"{tmp_path}:/w", "-w", "/w", "-e", "GGDLI_DIR=/w",  # noqa: S607
                          "-e", "GGDLI_FAULTS=/w/plan.txt", IMAGE, "sh", "-c",
                          "cobc -x -std=ibm -fsign=EBCDIC -o prog p.cbl ggdli.c && ./prog"],
                         capture_output=True, text=True, check=False)  # fmt: skip
    assert run.returncode == 0 and "[TC]" in run.stdout, run.stdout + run.stderr


# ---- #10081: databases ---------------------------------------------------------------------------------------------
# IBM (APAR PK40245, IMS V10): "The maximum number of databases that can be defined is 32767."
def _databases_before(extra: list[str]):
    """dbd.cfg with `extra` stated first, so the level fixture's database, segments and fields come after them all."""

    def stated(dli: Path) -> None:
        cfg = dli / "dbd.cfg"
        cfg.write_text("\n".join(extra) + "\n" + cfg.read_text(encoding="ascii"), encoding="ascii")

    return stated


def _empty_databases(count: int) -> list[str]:
    return [f"DBD X{i:05d}" for i in range(1, count + 1)]


def _full_databases(count: int) -> list[str]:
    """`count` databases of IBM's 255 segment types and 1000 fields each."""
    lines = []
    for i in range(1, count + 1):
        db = f"BIG{i:02d}"
        segm, field = _types(db, "T001", 2, 255)
        root_segm, root_field = _types(db, "0", 1, 1)
        padding = [ln for s, n in (("T001", 254), ("T002", 254), ("T003", 237)) for ln in _padding(db, s, n)]
        lines += [f"DBD {db}", *root_segm, *segm, *root_field, *field, *padding]
    return lines


@E2E
def test_databases_past_16_and_their_segment_types_and_fields_answer_the_same_on_both_runtimes(tmp_path):
    # 18 databases, 4339 segment types and more than 17000 fields: each past what 16 databases' tables held
    big = _segment("T001", b"R001") + _segment("T255", b"L001")

    def stated(dli: Path) -> None:
        _databases_before(_full_databases(17))(dli)
        (dli / "seed.BIG17").write_bytes(big)

    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", stated=stated)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", stated=stated)
    assert _lines(cobol_out) == _lines(java_out) == CMD_EXPECTED
    assert cobol_db == java_db
    assert (tmp_path / "cobol" / "dliout" / "BIG17.out").read_bytes() == big
    assert (tmp_path / "java" / "dliout" / "BIG17.out").read_bytes() == big


@E2E
def test_ibms_32767_databases_answer_the_same_on_both_runtimes(tmp_path):
    stated = _databases_before(_empty_databases(32766))  # LVLDBD is the 32767th
    cobol_out, cobol_db = _cobol_side(tmp_path / "cobol", prog="DLICMD", stated=stated)
    java_out, java_db = _java_side(tmp_path / "java", prog="DLICMD", stated=stated)
    assert _lines(cobol_out) == _lines(java_out) == CMD_EXPECTED
    assert cobol_db == java_db


@E2E
def test_a_32768th_database_is_refused_by_both_runtimes(tmp_path):
    stated = _databases_before(_empty_databases(32767))
    why = "CBLTDLI: more than 32767 databases is not modelled"
    with pytest.raises(AssertionError, match=why):
        _cobol_side(tmp_path / "cobol", prog="DLICMD", stated=stated)
    with pytest.raises(subprocess.CalledProcessError) as e:
        _java_side(tmp_path / "java", prog="DLICMD", stated=stated)
    assert why in (e.value.stderr or b"").decode("utf-8")
