"""#11410 (Open World L1-L4, AIXAFSQ): WRITE to an indexed file in sequential access, out of key order.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, WRITE statement, file status 21): with ACCESS MODE IS
SEQUENTIAL the records are written in ascending key order, else the WRITE answers 21 and the record is not stored.
A dynamic-access file has no such rule. Each row is one situation.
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
import java.util.*;

public class Main {
    static List<byte[]> store = new ArrayList<>();

    static String show() {
        StringBuilder sb = new StringBuilder();
        for (byte[] b : store) {
            sb.append(new String(b, StandardCharsets.ISO_8859_1)).append('|');
        }
        return sb.toString();
    }

    static String write(DetFiles.Indexed<byte[]> f, Storage rec, String key) {
        System.arraycopy((key + "dd").getBytes(StandardCharsets.ISO_8859_1), 0, rec.bytes, 0, 4);
        return " " + key + "=" + f.write(4);
    }

    static String run(boolean sequential, String mode, CobolFiles files, String... keys) {
        store.clear();
        Storage rec = new Storage(4);
        DetFiles.Indexed<byte[]> f = new DetFiles.Indexed<byte[]>(files, "IN", rec, 0, 4, 0, 2, () -> store,
                b -> b, b -> b, e -> store.add(e.clone()), StandardCharsets.ISO_8859_1);
        if (sequential) {
            f.withSequentialRewrite();
        }
        StringBuilder log = new StringBuilder(f.open(mode));
        for (String key : keys) {
            log.append(write(f, rec, key));
        }
        log.append(" store=").append(show());
        f.close();
        store.clear();
        f.open(mode);                                      // a new OPEN starts the order again
        return log + write(f, rec, "01");
    }

    public static void main(String[] args) throws Exception {
        CobolFiles none = new CobolFiles("", "");
        String[] keys = {"05", "03", "05", "04", "07"};
        System.out.println(run(true, "OUTPUT", none, keys));
        System.out.println(run(false, "OUTPUT", none, keys));
        // EBCDIC order: letters sort before digits
        System.out.println(run(true, "OUTPUT", none, "AA", "11"));
        System.out.println(run(true, "OUTPUT", none, "11", "AA"));
        // a planned fault on the second WRITE answers before the sequence check
        Path plan = Files.createTempFile("plan", ".txt");
        Files.writeString(plan, "IN WRITE 2 30\\n");
        Path log = Files.createTempFile("faults", ".log");
        System.out.println(run(true, "OUTPUT", new CobolFiles(plan.toString(), log.toString()), "05", "03"));
    }
}
"""


@pytest.fixture(scope="module")
def out() -> list[str]:
    jdk = det._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    work = Path(tempfile.mkdtemp(prefix="ksdsseq"))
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
    return res.stdout.strip().splitlines()


def test_a_sequential_write_below_or_at_the_last_key_is_21_and_is_not_stored(out):
    seq = out[0]
    assert " 05=00 03=21 05=21 04=21 07=00 " in seq
    assert "store=05dd|07dd| 01=00" in seq  # the refused three are not there; a new OPEN starts again


def test_a_dynamic_file_takes_keys_in_any_order(out):
    assert " 05=00 03=00 05=22 04=00 07=00 " in out[1]


def test_the_key_order_is_the_files_ebcdic_order(out):
    assert " AA=00 11=00 " in out[2]
    assert " 11=00 AA=21 " in out[3]


def test_a_planned_fault_answers_before_the_sequence_check(out):
    assert " 05=00 03=30 " in out[4]
