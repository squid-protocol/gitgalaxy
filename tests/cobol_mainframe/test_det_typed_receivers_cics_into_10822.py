"""#10822: a typed `X` item that an EXEC CICS command writes through INTO (READ, READQ TS/TD, RETRIEVE, CONVERSE,
RECEIVE, GET CONTAINER, WEB RECEIVE / CONVERSE, DOCUMENT RETRIEVE) stays typed: packed into its bytes before the
command, whatever its outcome, and read back before the command's RESP store or HANDLE jump."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P

pytest.importorskip("tree_sitter_language_pack")


@pytest.fixture(autouse=True)
def _emitted_as_is(monkeypatch: pytest.MonkeyPatch) -> None:
    """What the emitter writes, before `lean` (#10900) drops the items a small program never reads."""
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-lean")


STUB = (
    "package com.x.service;\nimport com.x.cics.CicsTask;\npublic class QrdService {\n"
    "    public void runTask(CicsTask task) {}\n}\n"
)

SRC = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-QNAME               PIC X(8) VALUE "MYQUEUE".
       01 WS-TS                  PIC X(12) VALUE SPACES.
       01 WS-TD                  PIC X(6) VALUE SPACES.
       01 WS-REC                 PIC X(10) VALUE SPACES.
       01 WS-KEY                 PIC X(4) VALUE "K001".
       01 WS-RESP                PIC S9(8) COMP VALUE 0.
       01 WS-LEN                 PIC S9(4) COMP VALUE 12.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS READQ TS QUEUE(WS-QNAME)
               INTO(WS-TS) LENGTH(WS-LEN) ITEM(1)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-TS
           EXEC CICS READQ TD QUEUE("TDQ1") INTO(WS-TD)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-TD
           EXEC CICS READ FILE("FILE1") INTO(WS-REC)
               RIDFLD(WS-KEY) RESP(WS-RESP) END-EXEC
           DISPLAY WS-REC
           EXEC CICS RETURN END-EXEC.
"""


# The other commands that write an INTO area, a plain alias, a reference-modified area and a typed number.
MORE = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-RET                 PIC X(10) VALUE SPACES.
       01 WS-CNV                 PIC X(10) VALUE SPACES.
       01 WS-RCV                 PIC X(10) VALUE SPACES.
       01 WS-CON                 PIC X(10) VALUE SPACES.
       01 WS-WRC                 PIC X(10) VALUE SPACES.
       01 WS-WCV                 PIC X(10) VALUE SPACES.
       01 WS-DOC                 PIC X(10) VALUE SPACES.
       01 WS-BASE                PIC X(10) VALUE SPACES.
       01 WS-ALT REDEFINES WS-BASE PIC X(10).
       01 WS-MOD                 PIC X(10) VALUE SPACES.
       01 WS-NUM                 PIC 9(4) VALUE 0.
       01 WS-FROM                PIC X(4) VALUE "HELO".
       01 WS-TOKEN               PIC X(16) VALUE SPACES.
       01 WS-RESP                PIC S9(8) COMP VALUE 0.
       01 WS-LEN                 PIC S9(4) COMP VALUE 10.
       01 WS-FLEN                PIC S9(8) COMP VALUE 10.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS RETRIEVE INTO(WS-RET) LENGTH(WS-LEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-RET
           EXEC CICS CONVERSE FROM(WS-FROM) INTO(WS-CNV)
               TOLENGTH(WS-LEN) RESP(WS-RESP) END-EXEC
           DISPLAY WS-CNV
           EXEC CICS RECEIVE INTO(WS-RCV) LENGTH(WS-LEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-RCV
           EXEC CICS GET CONTAINER("C1") CHANNEL("CH") INTO(WS-CON)
               FLENGTH(WS-FLEN) RESP(WS-RESP) END-EXEC
           DISPLAY WS-CON
           EXEC CICS WEB RECEIVE INTO(WS-WRC) LENGTH(WS-FLEN)
               MAXLENGTH(10) RESP(WS-RESP) END-EXEC
           DISPLAY WS-WRC
           EXEC CICS WEB CONVERSE SESSTOKEN(WS-TOKEN) GET
               INTO(WS-WCV) TOLENGTH(WS-FLEN) MAXLENGTH(10)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-WCV
           EXEC CICS DOCUMENT RETRIEVE DOCTOKEN(WS-TOKEN) INTO(WS-DOC)
               MAXLENGTH(10) LENGTH(WS-FLEN) RESP(WS-RESP) END-EXEC
           DISPLAY WS-DOC
           EXEC CICS READQ TD QUEUE("TDQ1") INTO(WS-ALT)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-BASE
           EXEC CICS READQ TD QUEUE("TDQ1") INTO(WS-MOD(2:4))
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-MOD
           EXEC CICS READQ TD QUEUE("TDQ1") INTO(WS-NUM)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-NUM
           EXEC CICS RETURN END-EXEC.
"""
ITEMS = ("wsRet", "wsCnv", "wsRcv", "wsCon", "wsWrc", "wsWcv", "wsDoc", "wsBase", "wsMod")


def _translate(tmp_path: Path, source: str = SRC) -> P.Result:
    src = tmp_path / "QRD.cbl"
    src.write_text(source, encoding="utf-8")
    (tmp_path / "proj/src/main/java/com/x").mkdir(parents=True)
    return P.translate(src, [], STUB, "com.x", {}, tmp_path / "proj", typed=True, groups=True, style="structured")


def test_cics_into_items_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path)
    reasons = set(res.stats["lift_reasons"])  # (an item used through its bytes is dropped from it)
    assert {"WS-TS", "WS-TD", "WS-REC"} <= reasons


def test_the_unpack_runs_before_the_outcome(tmp_path: Path) -> None:
    java = _translate(tmp_path).java
    for item in ("wsTs", "wsTd", "wsRec"):
        # packed as the operand, unpacked once, and before the command's EIBRESP store
        assert f"pack_{item}()" in java
        assert re.search(rf"unpack_{item}\(\);\n\s+(?:Cobol\.store\(eibresp,|eibresp = )", java), item


def _packed_first(java: str, item: str) -> bool:
    """`pack_item();` (or `Field held = pack_item();`) as its own statement, at the method's level (no `if` around it), before the runtime call."""
    return (
        re.search(rf"\n( +)(?:Field held\d+ = )?pack_{item}\(\);\n(?:\1\S[^\n]*\n)*?\1\S[^\n]*\btask\.", java)
        is not None
    )


def test_the_area_is_packed_before_the_command_whatever_its_outcome(tmp_path: Path) -> None:
    """A command that moves no data (NOTFND, QIDERR ...) still reads the area back: its bytes must hold the typed value."""
    java = _translate(tmp_path).java
    for item in ("wsTs", "wsTd", "wsRec"):
        assert _packed_first(java, item), item


def test_every_into_command_keeps_its_area_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path, MORE)
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-RET", "WS-CNV", "WS-RCV", "WS-CON", "WS-WRC", "WS-WCV", "WS-DOC", "WS-BASE", "WS-MOD"} <= reasons
    assert "pack_wsNum()" not in res.java  # (a typed number that receives text stays bytes)
    for item in ITEMS:
        assert _packed_first(res.java, item), item
        assert re.search(rf"unpack_{item}\(\);\n\s+(?:Cobol\.store\(eibresp,|eibresp = )", res.java), item
    assert "packed_wsAlt()" in res.java  # (the plain alias's operand; its holder is what is packed and read back)


# The other areas a command writes: ASKTIME / FORMATTIME, ASSIGN and their neighbours.
AREAS = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-ABS                 PIC S9(15) COMP-3 VALUE 0.
       01 WS-DATE                PIC X(10) VALUE SPACES.
       01 WS-TIME                PIC X(8) VALUE SPACES.
       01 WS-DAY                 PIC X(10) VALUE SPACES.
       01 WS-APPL                PIC X(8) VALUE SPACES.
       01 WS-USER                PIC X(8) VALUE SPACES.
       01 WS-RTR                 PIC X(4) VALUE SPACES.
       01 WS-TDT                 PIC X(4) VALUE SPACES.
       01 WS-CHILD               PIC X(16) VALUE SPACES.
       01 WS-DOC                 PIC X(16) VALUE SPACES.
       01 WS-HOST                PIC X(20) VALUE SPACES.
       01 WS-NUMDATE             PIC 9(8) VALUE 0.
       01 WS-TAB.
          05 WS-SLOT             PIC X(8) OCCURS 2.
       01 WS-IX                  PIC 9 VALUE 1.
       01 WS-ITEM                PIC S9(4) COMP VALUE 0.
       01 WS-LEN                 PIC S9(4) COMP VALUE 8.
       01 WS-HLEN                PIC S9(8) COMP VALUE 20.
       01 WS-ULEN                PIC S9(8) COMP VALUE 10.
       01 WS-RESP                PIC S9(8) COMP VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS ASKTIME ABSTIME(WS-ABS) END-EXEC
           EXEC CICS FORMATTIME ABSTIME(WS-ABS) YYYYMMDD(WS-DATE)
               DATESEP TIME(WS-TIME) TIMESEP RESP(WS-RESP) END-EXEC
           EXEC CICS FORMATTIME ABSTIME(WS-ABS) MMDDYYYY(WS-DAY)
               END-EXEC
           EXEC CICS FORMATTIME ABSTIME(WS-ABS) YYYYMMDD(WS-NUMDATE)
               END-EXEC
           EXEC CICS ASSIGN APPLID(WS-APPL) END-EXEC
           EXEC CICS ASSIGN USERID(WS-USER) FACILITY(WS-SLOT(WS-IX))
               END-EXEC
           EXEC CICS RETRIEVE RTRANSID(WS-RTR) RESP(WS-RESP) END-EXEC
           EXEC CICS INQUIRE TDQUEUE("TDQ1") TRANSID(WS-TDT)
               RESP(WS-RESP) END-EXEC
           EXEC CICS RUN TRANSID("CHLD") CHILD(WS-CHILD)
               RESP(WS-RESP) END-EXEC
           EXEC CICS DOCUMENT CREATE DOCTOKEN(WS-DOC)
               RESP(WS-RESP) END-EXEC
           EXEC CICS WEB PARSE URL("http://a/b") URLLENGTH(WS-ULEN)
               HOST(WS-HOST) HOSTLENGTH(WS-HLEN)
               RESP(WS-RESP) END-EXEC
           EXEC CICS WRITEQ TS QUEUE("Q1") FROM(WS-NUMDATE)
               ITEM(WS-ITEM) RESP(WS-RESP) END-EXEC
           EXEC CICS READQ TD QUEUE("TDQ1") INTO(WS-USER)
               LENGTH(WS-LEN) RESP(WS-RESP) END-EXEC
           DISPLAY WS-DATE WS-TIME WS-DAY WS-NUMDATE WS-APPL WS-USER
           DISPLAY WS-RTR WS-TDT WS-CHILD WS-DOC WS-HOST WS-ITEM WS-LEN
           EXEC CICS RETURN END-EXEC.
"""
AREA_ITEMS = ("wsDate", "wsTime", "wsDay", "wsAppl", "wsUser", "wsRtr", "wsTdt", "wsChild", "wsDoc", "wsHost")


def test_the_other_areas_a_command_writes_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path, AREAS)
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-DATE", "WS-TIME", "WS-DAY", "WS-APPL", "WS-USER", "WS-RTR", "WS-TDT", "WS-CHILD"} <= reasons
    assert {"WS-DOC", "WS-HOST", "WS-ABS", "WS-ITEM", "WS-LEN", "WS-HLEN"} <= reasons
    for item in AREA_ITEMS:
        assert re.search(rf"\bpack_{item}\(\);", res.java), item
        assert f"unpack_{item}();" in res.java, item
    # #10822: a date of digits alone (no DATESEP) into a number, then only read (WRITEQ TS FROM): typed
    assert "WS-NUMDATE" in reasons and "unpack_wsNumdate();" in res.java
    for item in ("wsDate", "wsTime", "wsRtr", "wsTdt", "wsChild", "wsDoc", "wsHost"):
        assert re.search(
            rf"unpack_{item}\(\);\n(?:\s+unpack_\w+\(\);\n)*\s+(?:Cobol\.store\(eibresp,|eibresp = )", res.java
        ), item


def test_a_typed_number_is_assigned_with_no_bytes(tmp_path: Path) -> None:
    java = _translate(tmp_path, AREAS).java
    for item in ("wsAbs", "wsItem", "wsLen", "wsHlen"):
        assert f"pack_{item}()" not in java, item
    assert re.search(r"\bwsAbs = [^\n]*task\.asktime\(\)", java)
    assert "wsAbs.longValue()" in java


def test_bytes_stay_bytes_where_a_typed_item_cannot_hold_them(tmp_path: Path) -> None:
    res = _translate(tmp_path, AREAS)
    assert "pack_wsSlot()" not in res.java  # (a subscripted area)


# One command writing one item twice: two reference modifications, and an item with its alias.
TWICE = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-ABS                 PIC S9(15) COMP-3 VALUE 0.
       01 WS-STAMP               PIC X(20) VALUE SPACES.
       01 WS-BASE                PIC X(10) VALUE SPACES.
       01 WS-ALT REDEFINES WS-BASE PIC X(10).
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS ASKTIME ABSTIME(WS-ABS) END-EXEC
           EXEC CICS FORMATTIME ABSTIME(WS-ABS)
               YYYYMMDD(WS-STAMP(1:10)) DATESEP
               TIME(WS-STAMP(12:8)) TIMESEP END-EXEC
           EXEC CICS FORMATTIME ABSTIME(WS-ABS) YYYYMMDD(WS-BASE)
               TIME(WS-ALT(1:8)) END-EXEC
           DISPLAY WS-STAMP WS-BASE
           EXEC CICS RETURN END-EXEC.
"""


def test_one_item_written_twice_is_packed_once(tmp_path: Path) -> None:
    """A second `pack_x()` would write the typed item's old value over what the first operand had just written."""
    res = _translate(tmp_path, TWICE)
    assert {"WS-STAMP", "WS-BASE"} <= set(res.stats["lift_reasons"])
    body = res.java.split("class CicsAdapter", 1)[1].split("private final CicsPorts", 1)[0]  # (the commands alone)
    for item in ("wsStamp", "wsBase"):
        assert len(re.findall(rf"(?<!\w)pack_{item}\(\)", body)) == 1, item
        assert re.search(rf"\bField (held\d+) = pack_{item}\(\);[\s\S]*?\b\1\b[\s\S]*?unpack_{item}\(\);", body), item
    assert "packed_wsAlt()" not in body


# Operands other than INTO: a browse's RIDFLD (written back), the RIDFLD / FROM a command only reads, a LINK's
# COMMAREA, a container browse's name.
KEYS = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-REC                 PIC X(10) VALUE SPACES.
       01 WS-NEXT                PIC X(4) VALUE "K001".
       01 WS-PREV                PIC X(4) VALUE "K009".
       01 WS-KEY                 PIC X(4) VALUE "K001".
       01 WS-DEL                 PIC X(4) VALUE "K002".
       01 WS-BR                  PIC X(4) VALUE "K003".
       01 WS-WR                  PIC X(4) VALUE "K004".
       01 WS-PART                PIC X(8) VALUE SPACES.
       01 WS-OUT                 PIC X(10) VALUE "HELLO".
       01 WS-AREA                PIC X(10) VALUE SPACES.
       01 WS-NUMKEY              PIC 9(4) VALUE 1.
       01 WS-KEYS.
          05 WS-SLOT             PIC X(4) OCCURS 2.
       01 WS-IX                  PIC 9 VALUE 1.
       01 WS-RESP                PIC S9(8) COMP VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS STARTBR FILE("FILE1") RIDFLD(WS-BR)
               RESP(WS-RESP) END-EXEC
           EXEC CICS READNEXT FILE("FILE1") INTO(WS-REC)
               RIDFLD(WS-NEXT) RESP(WS-RESP) END-EXEC
           EXEC CICS READPREV FILE("FILE1") INTO(WS-REC)
               RIDFLD(WS-PREV) RESP(WS-RESP) END-EXEC
           EXEC CICS READ FILE("FILE1") INTO(WS-REC)
               RIDFLD(WS-KEY) RESP(WS-RESP) END-EXEC
           EXEC CICS READ FILE("FILE1") INTO(WS-REC)
               RIDFLD(WS-PART(1:4)) RESP(WS-RESP) END-EXEC
           EXEC CICS READ FILE("FILE1") INTO(WS-REC)
               RIDFLD(WS-SLOT(WS-IX)) RESP(WS-RESP) END-EXEC
           EXEC CICS READ FILE("FILE1") INTO(WS-REC)
               RIDFLD(WS-NUMKEY) RESP(WS-RESP) END-EXEC
           EXEC CICS WRITE FILE("FILE1") FROM(WS-OUT)
               RIDFLD(WS-WR) RESP(WS-RESP) END-EXEC
           EXEC CICS DELETE FILE("FILE1") RIDFLD(WS-DEL)
               RESP(WS-RESP) END-EXEC
           EXEC CICS LINK PROGRAM("SUB1") COMMAREA(WS-AREA)
               LENGTH(10) RESP(WS-RESP) END-EXEC
           DISPLAY WS-REC WS-NEXT WS-PREV WS-KEY WS-DEL WS-BR WS-WR
           DISPLAY WS-PART WS-OUT WS-AREA WS-NUMKEY WS-KEYS
           EXEC CICS RETURN END-EXEC.
"""
WRITTEN = ("wsNext", "wsPrev", "wsArea")
READ_ONLY = ("wsKey", "wsDel", "wsBr", "wsWr", "wsPart", "wsOut")


def test_record_keys_and_commareas_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path, KEYS)
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-NEXT", "WS-PREV", "WS-KEY", "WS-DEL", "WS-BR", "WS-WR", "WS-PART", "WS-OUT"} <= reasons
    assert {"WS-AREA", "WS-REC"} <= reasons
    for item in WRITTEN + READ_ONLY:
        assert f"pack_{item}()" in res.java, item


def test_only_an_operand_the_command_writes_is_read_back(tmp_path: Path) -> None:
    java = _translate(tmp_path, KEYS).java
    for item in WRITTEN:
        assert f"unpack_{item}();" in java, item
        assert _packed_first(java, item), item
    for item in ("wsNext", "wsPrev"):
        assert re.search(
            rf"unpack_{item}\(\);\n(?:\s+unpack_\w+\(\);\n)*\s+(?:Cobol\.store\(eibresp,|eibresp = )", java
        ), item
    for item in READ_ONLY:
        assert f"unpack_{item}();" not in java, item


def test_a_commarea_is_packed_once_and_read_back_before_an_abend_exit(tmp_path: Path) -> None:
    java = _translate(tmp_path, KEYS).java
    body = java.split("class CicsAdapter", 1)[1].split("private final CicsPorts", 1)[0]
    assert len(re.findall(r"(?<!\w)pack_wsArea\(\)", body)) == 1
    # read back inside the command, so before the caller's test of the abend exit
    assert re.search(r"unpack_wsArea\(\);\n\s+return lr\d+;", body)


def test_a_numeric_key_read_stays_typed_and_a_subscripted_key_stays_bytes(tmp_path: Path) -> None:
    java = _translate(tmp_path, KEYS).java
    assert "pack_wsNumkey()" in java and "unpack_wsNumkey();" not in java
    assert "pack_wsSlot()" not in java


# The text areas written through options other than INTO: a container browse's name, the WEB pieces, BIF DEEDIT.
PIECES = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-CNAME               PIC X(16) VALUE SPACES.
       01 WS-HVAL                PIC X(64) VALUE SPACES.
       01 WS-FVAL                PIC X(20) VALUE SPACES.
       01 WS-QVAL                PIC X(20) VALUE SPACES.
       01 WS-BNAME               PIC X(20) VALUE SPACES.
       01 WS-BVAL                PIC X(20) VALUE SPACES.
       01 WS-STAT                PIC X(40) VALUE SPACES.
       01 WS-BODY                PIC X(40) VALUE SPACES.
       01 WS-DEE                 PIC X(8) VALUE "1,234".
       01 WS-BASE                PIC X(10) VALUE SPACES.
       01 WS-ALT REDEFINES WS-BASE PIC X(10).
       01 WS-MOD                 PIC X(10) VALUE SPACES.
       01 WS-NUM                 PIC 9(8) VALUE 0.
       01 WS-TAB.
          05 WS-SLOT             PIC X(16) OCCURS 2.
       01 WS-IX                  PIC 9 VALUE 1.
       01 WS-SESS                PIC X(8) VALUE SPACES.
       01 WS-HNAME               PIC X(8) VALUE "Host".
       01 WS-TOKEN               PIC S9(8) COMP VALUE 0.
       01 WS-VLEN                PIC S9(8) COMP VALUE 64.
       01 WS-NLEN                PIC S9(8) COMP VALUE 20.
       01 WS-SLEN                PIC S9(8) COMP VALUE 40.
       01 WS-RESP                PIC S9(8) COMP VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS STARTBROWSE CONTAINER BROWSETOKEN(WS-TOKEN)
               RESP(WS-RESP) END-EXEC
           EXEC CICS GETNEXT CONTAINER(WS-CNAME) BROWSETOKEN(WS-TOKEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-CNAME
           EXEC CICS GETNEXT CONTAINER(WS-ALT) BROWSETOKEN(WS-TOKEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-BASE
           EXEC CICS GETNEXT CONTAINER(WS-MOD(2:4))
               BROWSETOKEN(WS-TOKEN) RESP(WS-RESP) END-EXEC
           DISPLAY WS-MOD
           EXEC CICS GETNEXT CONTAINER(WS-SLOT(WS-IX))
               BROWSETOKEN(WS-TOKEN) RESP(WS-RESP) END-EXEC
           EXEC CICS GETNEXT CONTAINER(WS-NUM) BROWSETOKEN(WS-TOKEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-NUM
           EXEC CICS WEB READ HTTPHEADER(WS-HNAME) NAMELENGTH(4)
               VALUE(WS-HVAL) VALUELENGTH(WS-VLEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-HVAL
           EXEC CICS WEB READ FORMFIELD("f") NAMELENGTH(1)
               VALUE(WS-FVAL) VALUELENGTH(WS-VLEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-FVAL
           EXEC CICS WEB READ QUERYPARM("q") NAMELENGTH(1)
               VALUE(WS-QVAL) VALUELENGTH(WS-VLEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-QVAL
           EXEC CICS WEB STARTBROWSE FORMFIELD RESP(WS-RESP) END-EXEC
           EXEC CICS WEB READNEXT FORMFIELD(WS-BNAME)
               NAMELENGTH(WS-NLEN) VALUE(WS-BVAL)
               VALUELENGTH(WS-VLEN) RESP(WS-RESP) END-EXEC
           DISPLAY WS-BNAME WS-BVAL
           EXEC CICS WEB CONVERSE SESSTOKEN(WS-SESS) GET
               INTO(WS-BODY) TOLENGTH(WS-VLEN) MAXLENGTH(40)
               STATUSTEXT(WS-STAT) STATUSLEN(WS-SLEN)
               RESP(WS-RESP) END-EXEC
           DISPLAY WS-BODY WS-STAT
           EXEC CICS BIF DEEDIT FIELD(WS-DEE) END-EXEC
           DISPLAY WS-DEE
           EXEC CICS RETURN END-EXEC.
"""
PIECE_ITEMS = ("wsCname", "wsBase", "wsMod", "wsHval", "wsFval", "wsQval", "wsBname", "wsBval", "wsStat")


def test_the_areas_written_through_other_options_stay_typed(tmp_path: Path) -> None:
    res = _translate(tmp_path, PIECES)
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-CNAME", "WS-BASE", "WS-MOD", "WS-HVAL", "WS-FVAL", "WS-QVAL"} <= reasons
    assert {"WS-BNAME", "WS-BVAL", "WS-STAT", "WS-DEE"} <= reasons
    for item in PIECE_ITEMS:
        assert _packed_first(res.java, item), item
        assert f"unpack_{item}();" in res.java, item
    for item in ("wsCname", "wsBase", "wsMod", "wsHval", "wsStat"):
        assert re.search(
            rf"unpack_{item}\(\);\n(?:\s+unpack_\w+\(\);\n)*\s+(?:Cobol\.store\(eibresp,|eibresp = )", res.java
        ), item
    # DEEDIT reads and writes its field, with no task call: packed once (length and data), read back before EIBRESP
    assert re.search(
        r"Field (held\d+) = pack_wsDee\(\);[\s\S]*?deedit\(\1, \1\.length\(\)[^\n]*\n\s+unpack_wsDee\(\);\n\s+(?:Cobol\.store\(eibresp,|eibresp = )",
        res.java,
    )
    assert "packed_wsAlt()" in res.java
    assert "pack_wsNum()" not in res.java  # (a typed number that receives text stays bytes)
    assert "pack_wsSlot()" not in res.java  # (a subscripted area)


# A number inside a group that a command fills from outside the program (a file record, a container).
FILLED = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. QRD.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-REC.
          05 WS-REC-NAME          PIC X(6).
          05 WS-REC-SCORE         PIC 9(3).
       01 WS-CON.
          05 WS-CON-NAME          PIC X(6).
          05 WS-CON-SCORE         PIC 9(3).
       01 WS-OWN.
          05 WS-OWN-NAME          PIC X(6).
          05 WS-OWN-SCORE         PIC 9(3).
       01 WS-KEY                 PIC X(4) VALUE "K001".
       01 WS-RESP                PIC S9(8) COMP VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS READ FILE("FILE1") INTO(WS-REC)
               RIDFLD(WS-KEY) RESP(WS-RESP) END-EXEC
           EXEC CICS GET CONTAINER("C1") CHANNEL("CH") INTO(WS-CON)
               RESP(WS-RESP) END-EXEC
           MOVE "OWN" TO WS-OWN-NAME
           MOVE 7 TO WS-OWN-SCORE
           DISPLAY WS-REC-NAME WS-REC-SCORE
           DISPLAY WS-CON-NAME WS-CON-SCORE
           DISPLAY WS-OWN-NAME WS-OWN-SCORE
           EXEC CICS PUT CONTAINER("C2") CHANNEL("CH") FROM(WS-CON)
               RESP(WS-RESP) END-EXEC
           EXEC CICS RETURN END-EXEC.
"""


def test_a_number_in_a_filled_group_stays_bytes(tmp_path: Path) -> None:
    """A record or container may hold non-digits (spaces) in a `PIC 9`: a typed number cannot give the same bytes
    back, and no source proves what the data holds. The text beside it, and a number only the program writes, stay
    typed."""
    res = _translate(tmp_path, FILLED)
    reasons = set(res.stats["lift_reasons"])
    assert {"WS-REC-NAME", "WS-CON-NAME", "WS-OWN-NAME", "WS-OWN-SCORE"} <= reasons
    assert "pack_wsRecScore()" not in res.java
    assert "pack_wsConScore()" not in res.java
