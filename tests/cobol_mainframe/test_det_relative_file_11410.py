"""#11410 (Open World L1-L4, AIXARRD): the relative file (VSAM RRDS, ORGANIZATION IS RELATIVE) in the det runtime.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, "File status key"): a WRITE to an occupied slot is 22, a READ or
REWRITE of an empty slot 23, an operation on a file that is not open 47 (WRITE on an INPUT file 48, REWRITE on a file
not open I-O 49), an OPEN of an open file 41 and a CLOSE of a closed one 42. READ NEXT, START (= > >=) and DELETE are
modelled (AIXARRS); a slot outside 1 to 9999 is a hole (the port stops by name). Each row of the driver is one situation.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_det_programs as det  # noqa: E402

DRIVE = """import p.batch.*;
import p.cobolrt.Storage;
import p.cobolrt.batch.DetFiles;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;

public class Main {
    static void put(Storage rec, String s) {
        System.arraycopy(s.getBytes(StandardCharsets.ISO_8859_1), 0, rec.bytes, 0, 4);
    }

    static String get(Storage rec) {
        return new String(rec.bytes, 0, 4, StandardCharsets.ISO_8859_1);
    }

    static String hole(java.util.function.Supplier<String> s) {
        try {
            return s.get();
        } catch (RuntimeException e) {
            return "HOLE";
        }
    }

    public static void main(String[] args) throws Exception {
        Path p = Files.createTempFile("rrds", ".dat");
        Files.writeString(p, "0005abcd0012wxyz", StandardCharsets.ISO_8859_1);
        Storage rec = new Storage(4);
        DetFiles.Relative f = new DetFiles.Relative(new CobolFiles("", ""), "SLOTS", () -> p, rec, 0, 4);
        StringBuilder log = new StringBuilder();
        log.append("beforeOpen=").append(f.readSlot(5)).append(f.writeSlot(3, 4)).append(f.rewriteSlot(5, 4));
        log.append(" close=").append(f.close());
        log.append(" open=").append(f.open("I-O")).append(f.open("I-O"));
        log.append(" read5=").append(f.readSlot(5)).append(get(rec));
        log.append(" read9=").append(f.readSlot(9));
        put(rec, "NEW3");
        log.append(" write3=").append(f.writeSlot(3, 4)).append(f.writeSlot(3, 4));
        put(rec, "NEW9");
        log.append(" rewrite9=").append(f.rewriteSlot(9, 4));
        put(rec, "ABCX");
        log.append(" rewrite5=").append(f.rewriteSlot(5, 4));
        log.append(" slot0=").append(hole(() -> f.readSlot(0))).append(hole(() -> f.writeSlot(10000, 4)));
        log.append(" next=").append(f.readNext()).append(f.lastSlot()).append(f.readNext()).append(f.lastSlot());
        log.append(" start=").append(f.startSlot(">=", 12)).append(f.readNext()).append(f.lastSlot());
        log.append(" end=").append(f.readNext()).append(f.startSlot(">", 12)).append(f.startSlot("=", 4));
        log.append(" delete=").append(f.writeSlot(7, 4)).append(f.deleteSlot(7)).append(f.deleteSlot(7));
        log.append(" closeOk=").append(f.close());
        log.append(" file=").append(Files.readString(p, StandardCharsets.ISO_8859_1));
        log.append(" input=").append(f.open("INPUT"));
        put(rec, "NOPE");
        log.append(" w=").append(f.writeSlot(20, 4)).append(" rw=").append(f.rewriteSlot(5, 4));
        log.append(" r12=").append(f.readSlot(12)).append(get(rec));
        f.close();
        log.append(" fileKept=").append(Files.readString(p, StandardCharsets.ISO_8859_1));
        f.open("OUTPUT");
        log.append(" outputRead=").append(f.readSlot(5));
        put(rec, "ONLY");
        f.writeSlot(2, 4);
        f.close();
        log.append(" output=").append(Files.readString(p, StandardCharsets.ISO_8859_1));
        Path q = Files.createTempFile("rrds", ".dat");
        Files.writeString(q, "0005abcd0123wxyz", StandardCharsets.ISO_8859_1);
        DetFiles.Relative g = new DetFiles.Relative(new CobolFiles("", ""), "SLOTS", () -> q, rec, 0, 4).withKeyDigits(2);
        StringBuilder more = new StringBuilder("keyOpen=").append(g.open("INPUT"));
        more.append(" n1=").append(g.readNext()).append(" n2=").append(g.readNext()).append(" n3=").append(g.readNext());
        more.append(" lock=").append(g.closeWithLock()).append(g.open("INPUT")).append(g.open("OUTPUT"));
        System.out.println(more);
        System.out.println(log);
    }
}
"""


@pytest.fixture(scope="module")
def out() -> str:
    pytest.importorskip("tree_sitter_language_pack")
    jdk = det._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    work = Path(tempfile.mkdtemp(prefix="relfile"))
    (work / "Main.java").write_text(DRIVE, encoding="utf-8")
    rt = det._runtime_classes(True)
    det.javac_run(
        [str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-cp", str(rt), "-d", str(work), str(work / "Main.java")],
        check=True,
    )
    res = subprocess.run(
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",
         os.pathsep.join([str(work), str(rt)]), "Main"],
        capture_output=True, encoding="utf-8", check=True, timeout=60,
    )  # fmt: skip
    return res.stdout.strip()


def test_a_file_not_open_answers_47_and_an_open_or_close_out_of_turn_41_and_42(out):
    assert "beforeOpen=474747 " in out  # READ, WRITE, REWRITE on a file not open
    assert " close=42 " in out
    assert " open=0041 " in out


def test_read_write_and_rewrite_answer_by_slot_with_ibm_statuses(out):
    assert " read5=00abcd " in out
    assert " read9=23 " in out  # an empty slot
    assert " write3=0022 " in out  # stored, then the slot is taken
    assert " rewrite9=23 " in out  # an empty slot is not replaced
    assert " rewrite5=00 " in out


def test_a_slot_out_of_range_is_a_hole_not_a_guess(out):
    assert " slot0=HOLEHOLE " in out


def test_sequential_read_start_and_delete_walk_the_occupied_slots(out):
    assert " next=003005 " in out  # READ NEXT skips empty slots, the slot number follows each record
    assert " start=000012 " in out  # START >= 12 positions on slot 12
    assert " end=102323 " in out  # past the last slot 10; START > 12 and START = 4 find none: 23
    assert " delete=000023 " in out  # a slot stored, deleted, then deleted again (empty: 23)


def test_close_writes_the_slots_back_in_slot_order_and_an_input_file_is_left_alone(out):
    assert " file=0003NEW30005ABCX0012wxyz " in out
    assert " w=48 rw=49 " in out  # a WRITE on an INPUT file, a REWRITE on one not open I-O
    assert " r12=00wxyz " in out
    assert " fileKept=0003NEW30005ABCX0012wxyz" in out
    assert " outputRead=47 " in out  # an OUTPUT file cannot be READ
    assert out.endswith(" output=0002ONLY")


def test_a_slot_wider_than_the_key_item_answers_14_and_a_locked_file_answers_38_on_open(out):
    assert "keyOpen=00 n1=00 n2=14 n3=10 " in out  # slot 123 does not fit PIC 9(2): 14; the walk goes on to the end
    assert " lock=003838" in out  # CLOSE WITH LOCK, then an OPEN of that file: 38 (IBM file status 38)
