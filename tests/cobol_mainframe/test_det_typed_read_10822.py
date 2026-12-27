"""#10822: an I/O statement no longer keeps a group's typed text items byte storage because it has phrases (AT END,
INVALID KEY ...), and a typed FILE STATUS item takes the status as it is.

Everything the statement itself moves (status, record, INTO) is done before its phrases, so the group is unpacked
there. A number read from a file stays byte storage: its digits are not proven. A number the runtime itself counts
(a RELATIVE KEY slot, a record's length) is typed, and so is a FILE STATUS item that is a group member -- unless the
statement also writes that group's bytes, whose unpack would undo the store."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_det_programs as det  # noqa: E402

# KSF is relative in the program that runs (the batch runtime reads it as a plain dataset) and indexed in the one
# that is only translated (an indexed file needs the project's repository).
INDEXED = ["SELECT KSF ASSIGN TO KSF ORGANIZATION INDEXED", "    ACCESS DYNAMIC RECORD KEY K-ID",
           "    FILE STATUS WS-KS."]  # fmt: skip
RELATIVE = ["SELECT KSF ASSIGN TO KSF ORGANIZATION RELATIVE", "    ACCESS DYNAMIC RELATIVE KEY WS-SLOT",
            "    FILE STATUS WS-KS."]  # fmt: skip
FILES = [
    "FD  SEQF.",
    "01  S-REC.",
    "    05 S-TAG PIC X(4).",
    "    05 S-NUM PIC 9(3).",
    "FD  KSF.",
    "01  K-REC.",
    "    05 K-ID  PIC X(4).",
    "    05 K-NUM PIC 9(3).",
    "SD  SORTF.",
    "01  O-REC.",
    "    05 O-TAG PIC X(4).",
    "    05 O-NUM PIC 9(3).",
]
DATA = [
    "01  WS-SEQ-ST PIC XX.",
    "01  WS-KS.",
    "    05 KS1 PIC X.",
    "    05 KS2 PIC X.",
    "01  WS-LONG-ST PIC X(4).",
    "01  WS-SLOT   PIC 9(4).",
    "01  WS-REC.",
    "    05 W-TAG  PIC X(4).",
    "    05 W-NUM  PIC 9(3).",
    "01  WS-NOTE.",
    "    05 N-TEXT PIC X(8).",
    "    05 N-MORE PIC X(8).",
    "01  WS-EOF    PIC X VALUE 'N'.",
]


def _show(tag: str, end: str = ".") -> list[str]:
    return [f"    DISPLAY '{tag} ' WS-REC '/' W-TAG '/' N-TEXT '/' WS-SEQ-ST",
            f"        '/' KS1 KS2 '/' WS-LONG-ST{end}"]  # fmt: skip


def _source(indexed: bool) -> str:
    key = ["    MOVE 'K001' TO K-ID."] if indexed else ["    MOVE 1 TO WS-SLOT."]
    nokey = ["    MOVE 'Z999' TO K-ID."] if indexed else ["    MOVE 9 TO WS-SLOT."]
    selects = [
        "SELECT SEQF ASSIGN TO SEQF ORGANIZATION SEQUENTIAL",
        "    FILE STATUS WS-SEQ-ST.",
        *(INDEXED if indexed else RELATIVE),
        "SELECT LONGF ASSIGN TO LONGF ORGANIZATION SEQUENTIAL",
        "    FILE STATUS WS-LONG-ST.",
        "SELECT SORTF ASSIGN TO SORTF.",
    ]
    files = [*FILES[:8], "FD  LONGF.", "01  L-REC PIC X(7).", *FILES[8:]]
    proc = [
        "MAIN-PARA.",
        "    MOVE SPACES TO WS-NOTE.",
        "    OPEN OUTPUT SEQF.",
        "    MOVE 'AAAA001' TO S-REC.",
        "    WRITE S-REC.",
        "    MOVE 'BBBB002' TO S-REC.",
        "    WRITE S-REC.",
        "    CLOSE SEQF.",
        "    OPEN INPUT SEQF.",
        "    PERFORM UNTIL WS-EOF = 'Y'",
        "        READ SEQF INTO WS-REC",
        "            AT END MOVE 'Y' TO WS-EOF",
        "                MOVE 'ATEND' TO N-TEXT",
        "            NOT AT END MOVE W-TAG TO N-TEXT",
        "        END-READ",
        *_show("SEQ", ""),
        "    END-PERFORM.",
        "    CLOSE SEQF.",
        "    OPEN OUTPUT KSF.",
        *key,
        "    MOVE 'K001111' TO K-REC.",
        "    WRITE K-REC INVALID KEY MOVE 'BADW' TO W-TAG",
        "        NOT INVALID KEY MOVE 'GOOD' TO W-TAG.",
        *_show("WRITE"),
        "    WRITE K-REC INVALID KEY MOVE 'DUP ' TO W-TAG.",
        *_show("DUP"),
        "    CLOSE KSF.",
        "    OPEN I-O KSF.",
        *key,
        "    READ KSF INTO WS-REC",
        "        INVALID KEY MOVE 'MISS' TO N-TEXT",
        "        NOT INVALID KEY MOVE 'HIT' TO N-TEXT.",
        *_show("KEY"),
        "    REWRITE K-REC INVALID KEY MOVE 'BADR' TO W-TAG",
        "        NOT INVALID KEY MOVE 'RWOK' TO W-TAG.",
        *_show("REW"),
        *nokey,
        "    READ KSF INTO WS-REC",
        "        INVALID KEY MOVE 'MISS' TO N-TEXT.",
        *_show("NOKEY"),
        "    START KSF KEY IS EQUAL TO " + ("K-ID" if indexed else "WS-SLOT"),
        "        INVALID KEY MOVE 'NOST' TO N-TEXT.",
        *_show("START"),
        # an indexed DELETE needs more of the repository than the stub has
        *([] if indexed else ["    DELETE KSF INVALID KEY MOVE 'NODL' TO N-TEXT.", *_show("DEL")]),
        "    CLOSE KSF.",
        "    OPEN OUTPUT LONGF.",
        "    MOVE 'LLLL007' TO L-REC.",
        "    WRITE L-REC.",
        "    CLOSE LONGF.",
        "    OPEN INPUT LONGF.",
        "    READ LONGF INTO WS-REC",
        "        AT END MOVE 'ATEND' TO N-TEXT",
        "        NOT AT END MOVE 'LONG' TO N-TEXT.",
        *_show("LONG"),
        "    CLOSE LONGF.",
        "    SORT SORTF ON ASCENDING KEY O-TAG",
        "        INPUT PROCEDURE IS LOAD-PARA",
        "        OUTPUT PROCEDURE IS GIVE-PARA.",
        "    GOBACK.",
        "LOAD-PARA.",
        "    MOVE 'SSSS009' TO O-REC.",
        "    RELEASE O-REC.",
        "GIVE-PARA.",
        "    MOVE 'N' TO WS-EOF.",
        "    PERFORM UNTIL WS-EOF = 'Y'",
        "        RETURN SORTF INTO WS-REC",
        "            AT END MOVE 'Y' TO WS-EOF",
        "            NOT AT END MOVE W-TAG TO N-TEXT",
        "        END-RETURN",
        *_show("SORT", ""),
        "    END-PERFORM.",
    ]
    return det.fprogram("TREAD", [], selects, files, DATA, proc)


SRC = _source(False)


def _translate(tmp_path: Path, typed: bool, indexed: bool = False) -> str:
    from gitgalaxy.tools.cobol_to_java.det import program as P

    src = _source(indexed)
    (tmp_path / "TREAD.cbl").write_text(src, encoding="utf-8")
    project = tmp_path / "project"
    det._batch_package(project / "src/main/java")
    stub = "public class TreadService {\n}\n"
    if indexed:  # the project's repository for the file, as the forge writes it
        line = 1 + next(i for i, ln in enumerate(src.splitlines()) if "SELECT KSF" in ln)
        stub = (f"public class TreadService {{\n    /** DSN as BATCH SELECT KSF at TREAD.cbl:{line} */\n"
                "    KsfRepository ksf;\n    Object find() { return KsfRepository.class; }\n"
                "    Object of() { return KsfRepository.of(); }\n}\n")  # fmt: skip
    r = P.translate(tmp_path / "TREAD.cbl", [], stub, det.PKG, None, project,
                    typed=typed, groups=typed, zos_comp5=False, style="structured")  # fmt: skip
    assert not r.stats["holes"], r.stats["holes"]
    return r.java


def _statement(java: str, start: str) -> list[str]:
    """The Java lines of one COBOL statement, from its comment to the next DISPLAY's."""
    at = java.index(start)
    return [ln.strip() for ln in java[at : java.index("// DISPLAY", at)].splitlines()]


@pytest.mark.parametrize("indexed", [False, True], ids=["relative", "indexed"])
@pytest.mark.parametrize("proto", ["ports", "-ports"])
def test_the_unpack_is_before_the_phrases_and_text_stays_typed(tmp_path, monkeypatch, proto, indexed):
    monkeypatch.setenv("GITGALAXY_DET_PROTO", proto)
    java = _translate(tmp_path, True, indexed)
    for field in ("wTag", "nText", "wsSeqSt", "ks1", "wsLongSt"):
        assert re.search(rf"private String {field}\b", java), field
    assert not re.search(r"private (?:long|int|BigDecimal) wNum\b", java)  # a record's number: bytes
    assert "\x00" not in java
    for start in ("// READ SEQF", "// READ KSF", "// READ LONGF"):
        lines = _statement(java, start)
        unpack = lines.index("unpack_wsRec();")
        phrase = next(
            i for i, ln in enumerate(lines) if re.match(r"if \(st\d+\.(equals|startsWith)", ln) and i > unpack
        )
        assert unpack < phrase, lines
        assert lines.count("unpack_wsRec();") == 1


def test_a_typed_status_item_of_its_own_is_assigned_directly(tmp_path, monkeypatch):
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-ports")
    java = _translate(tmp_path, True)
    assert re.search(r"wsSeqSt = st\d+;", java)
    assert re.search(r"wsLongSt = Cobol\.fit\(st\d+, 4\);", java)  # a longer item is padded


def test_bytes_translation_has_no_marker(tmp_path):
    java = _translate(tmp_path, False)
    assert "\x00" not in java and "unpack_" not in java


@pytest.mark.skipif(det._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.slow(reason="compiles and runs the port three times")
def test_the_typed_port_prints_what_the_byte_port_does(tmp_path, monkeypatch):
    runs = {}
    for label, typed, proto in (("bytes", False, "-ports"), ("typed", True, "-ports"), ("ports", True, "ports")):
        monkeypatch.setenv("GITGALAXY_DET_PROTO", proto)
        work = tmp_path / label
        work.mkdir()
        runs[label] = det._java_run_batch("TREAD", SRC, work, ["SEQF", "KSF", "LONGF"], typed=typed, groups=typed)
    assert runs["typed"] == runs["bytes"]
    assert runs["ports"] == runs["bytes"]
    for text in ("/ATEND", "/HIT", "DUP ", "RWOK", "/MISS", "/LONG", "SSSS009"):
        assert text in runs["bytes"], text


def _counts_source(usage: str) -> str:
    """A relative file read NEXT into its key item, and a 105-byte record whose length is stored in PIC 9(2)."""
    selects = [
        "SELECT RELF ASSIGN TO RELF ORGANIZATION RELATIVE",
        "    ACCESS DYNAMIC RELATIVE KEY WS-SLOT",
        "    FILE STATUS ST-A.",
        "SELECT VARW ASSIGN TO VARF ORGANIZATION SEQUENTIAL",
        "    FILE STATUS ST-B.",
        "SELECT VARR ASSIGN TO VARF ORGANIZATION SEQUENTIAL",
        "    FILE STATUS IN-ST.",
        "SELECT SORTF ASSIGN TO SORTF.",
    ]
    vary = "    RECORD IS VARYING IN SIZE FROM 1 TO 150 DEPENDING ON "
    files = [
        "FD  RELF.",
        "01  R-REC PIC X(4).",
        "FD  VARW",
        f"{vary}WS-OUT.",
        "01  W-REC PIC X(150).",
        "FD  VARR",
        f"{vary}WS-LEN.",
        "01  V-REC PIC X(150).",
        "SD  SORTF.",
        "01  O-REC PIC X(150).",
        "01  O-KEY PIC X(1).",  # the shortest record: USING takes records of 1 to 150 bytes
    ]
    data = [
        "01  WS-STATS.",
        "    05 ST-A PIC XX.",
        "    05 ST-B PIC XX.",
        "01  WS-BUF.",  # READ INTO this group: at end nothing is moved, the status stays
        "    05 IN-ST  PIC XX.",
        "    05 IN-REC PIC X(12).",
        f"01  WS-SLOT PIC 9(4){usage}.",
        f"01  WS-OUT  PIC 9(3){usage}.",
        f"01  WS-LEN  PIC 9(2){usage}.",
        "01  WS-EOF PIC X VALUE 'N'.",
    ]
    proc = [
        "MAIN-PARA.",
        "    OPEN OUTPUT RELF.",
        "    MOVE 1 TO WS-SLOT.",
        "    MOVE 'ONE ' TO R-REC.",
        "    WRITE R-REC.",
        "    MOVE 2 TO WS-SLOT.",
        "    MOVE 'TWO ' TO R-REC.",
        "    WRITE R-REC.",
        "    CLOSE RELF.",
        "    DISPLAY 'ST ' ST-A.",
        "    OPEN INPUT RELF.",
        "    PERFORM UNTIL WS-EOF = 'Y'",
        "        READ RELF NEXT",
        "            AT END MOVE 'Y' TO WS-EOF",
        "        END-READ",
        "        DISPLAY 'SLOT ' WS-SLOT ' ' ST-A",
        "    END-PERFORM.",
        "    CLOSE RELF.",
        "    OPEN OUTPUT VARW.",
        "    MOVE 105 TO WS-OUT.",
        "    MOVE 'LONGONE' TO W-REC.",
        "    WRITE W-REC.",
        "    DISPLAY 'W ' ST-B.",
        "    MOVE 7 TO WS-OUT.",
        "    MOVE 'SHORTER' TO W-REC.",
        "    WRITE W-REC.",
        "    CLOSE VARW.",
        "    OPEN INPUT VARR.",
        "    MOVE 'N' TO WS-EOF.",
        "    PERFORM UNTIL WS-EOF = 'Y'",
        "        READ VARR INTO WS-BUF",
        "            AT END MOVE 'Y' TO WS-EOF",
        "        END-READ",
        "        DISPLAY 'LEN ' WS-LEN ' ' IN-ST ' ' IN-REC",
        "    END-PERFORM.",
        "    DISPLAY 'EOF ' IN-ST.",
        "    CLOSE VARR.",
        "    SORT SORTF ON ASCENDING KEY O-KEY",
        "        USING VARR",
        "        OUTPUT PROCEDURE IS GIVE-PARA.",
        "    DISPLAY 'LAST ' WS-LEN.",
        "    GOBACK.",
        "GIVE-PARA.",
        "    MOVE 'N' TO WS-EOF.",
        "    PERFORM UNTIL WS-EOF = 'Y'",
        "        RETURN SORTF",
        "            AT END MOVE 'Y' TO WS-EOF",
        "            NOT AT END DISPLAY 'SORT ' WS-LEN",
        "        END-RETURN",
        "    END-PERFORM.",
    ]
    return det.fprogram("TCNT", [], selects, files, data, proc)


@pytest.mark.parametrize(("usage", "java_type"), [("", "BigDecimal"), (" COMP", "long|int")], ids=["display", "comp"])
def test_the_runtime_s_counts_and_a_group_s_status_are_typed(tmp_path, monkeypatch, usage, java_type):
    from gitgalaxy.tools.cobol_to_java.det import program as P

    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-ports")
    (tmp_path / "TCNT.cbl").write_text(_counts_source(usage), encoding="utf-8")
    det._batch_package(tmp_path / "project/src/main/java")
    r = P.translate(tmp_path / "TCNT.cbl", [], "public class TcntService {\n}\n", det.PKG, None, tmp_path / "project",
                    typed=True, groups=True, zos_comp5=False, style="structured")  # fmt: skip
    assert not r.stats["holes"], r.stats["holes"]
    for field in ("wsSlot", "wsLen"):
        assert re.search(rf"private (?:{java_type}) {field}\b", r.java), field
    for field in ("stA", "stB"):  # members of a group no statement writes
        assert re.search(rf"private String {field}\b", r.java), field
    assert not re.search(r"private String inSt\b", r.java)  # the statement writes its group's bytes
    assert re.search(r"wsSlot = .*lastSlot\(\)", r.java)
    assert re.search(r"wsLen = .*lastLength\(\)", r.java)
    assert re.search(r"stA = st\d+;", r.java)


@pytest.mark.skipif(det._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.parametrize("usage", ["", " COMP"], ids=["display", "comp"])
def test_the_typed_counts_print_what_the_byte_port_does(tmp_path, monkeypatch, usage):
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-ports")
    runs = []
    for typed in (False, True):
        work = tmp_path / str(typed)
        work.mkdir()
        runs.append(det._java_run_batch("TCNT", _counts_source(usage), work, ["RELF", "VARF"],
                                        typed=typed, groups=typed))  # fmt: skip
    assert runs[1] == runs[0]
    for text in (
        "SLOT 0002 00",
        "LEN 05 LO NGONE",
        "LEN 07 SH ORTER",
        "EOF 10",
    ):  # 105 in PIC 9(2) loses its high digit
        if not usage or text.startswith("EOF"):
            assert text in runs[0], (text, runs[0])
