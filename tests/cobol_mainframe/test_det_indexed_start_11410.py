"""#11410 (Open World L1-L4, AIXAKSD): START of an indexed file by its primary or an alternate key.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, START statement): START positions the file at the first record
whose key satisfies the condition (=, > or NOT LESS), and READ NEXT goes on from there in that key's order; status 23
when no record satisfies it. Each row is one situation of the whole class.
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
import java.util.*;

public class Main {
    // record: id (2) + customer (2, an alternate key WITH DUPLICATES) + tag (2)
    static List<byte[]> store = new ArrayList<>();

    static void put(Storage rec, String s) {
        System.arraycopy(s.getBytes(StandardCharsets.ISO_8859_1), 0, rec.bytes, 0, 6);
    }

    static String get(Storage rec) {
        return new String(rec.bytes, 0, 6, StandardCharsets.ISO_8859_1);
    }

    static DetFiles.Indexed<byte[]> file(Storage rec) {
        return new DetFiles.Indexed<byte[]>(new CobolFiles("", ""), "IN", rec, 0, 6, 0, 2, () -> store,
                b -> b, b -> b, e -> {
                    store.removeIf(o -> o[0] == e[0] && o[1] == e[1]);
                    store.add(e.clone());
                }, StandardCharsets.ISO_8859_1).withAlternates(2, 2, true);
    }

    static String browse(DetFiles.Indexed<byte[]> f, Storage rec) {
        StringBuilder sb = new StringBuilder();
        for (String st = f.readNext(); st.equals("00"); st = f.readNext()) {
            sb.append(get(rec).substring(0, 4)).append(',');
        }
        return sb.toString();
    }

    static String run(String keyPut, int off, int len, String op, boolean open) {
        Storage rec = new Storage(6);
        DetFiles.Indexed<byte[]> f = file(rec);
        f.open("I-O");
        // added in this order: 03/bb, 01/bb, 02/aa, 04/cc (so primary order differs from the order added)
        for (String r : new String[] {"03bbxx", "01bbxx", "02aaxx", "04ccxx"}) {
            put(rec, r);
            f.write(6);
        }
        if (!open) {
            f.close();
        }
        put(rec, keyPut);
        String st = f.start(op, off, len);
        return st + " " + (st.equals("47") ? "" : browse(f, rec));
    }

    public static void main(String[] args) {
        System.out.println("altEq " + run("00bb00", 2, 2, "=", true));
        System.out.println("altGt " + run("00bb00", 2, 2, ">", true));
        System.out.println("altGe " + run("00ab00", 2, 2, ">=", true));
        System.out.println("altNone " + run("00zz00", 2, 2, "=", true));
        System.out.println("altPast " + run("00zz00", 2, 2, ">", true));
        System.out.println("primEq " + run("02    ", 0, 2, "=", true));
        System.out.println("primGt " + run("02    ", 0, 2, ">", true));
        System.out.println("primGe " + run("05    ", 0, 2, ">=", true));
        System.out.println("closed " + run("02    ", 0, 2, "=", false));
    }
}
"""


@pytest.fixture(scope="module")
def out() -> dict[str, str]:
    jdk = det._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    work = Path(tempfile.mkdtemp(prefix="indexedstart"))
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
    return {line.split(" ", 1)[0]: line.split(" ", 1)[1] for line in res.stdout.strip().splitlines()}


def test_start_on_an_alternate_key_reads_next_in_that_keys_order_duplicates_as_added(out):
    # aa < bb < cc; the two bb records come in the order they were added (03 then 01), not in primary order
    assert out["altEq"] == "00 03bb,01bb,04cc,"
    assert out["altGt"] == "00 04cc,"
    assert out["altGe"] == "00 03bb,01bb,04cc,"  # no `ab` record: the first one not less


def test_start_with_no_record_satisfying_the_condition_is_23(out):
    assert out["altNone"].startswith("23 ")
    assert out["altPast"].startswith("23 ")
    assert out["primGe"].startswith("23 ")


def test_start_on_the_primary_key(out):
    assert out["primEq"] == "00 02aa,03bb,04cc,"
    assert out["primGt"] == "00 03bb,04cc,"


def test_start_on_a_file_that_is_not_open_is_47(out):
    assert out["closed"].startswith("47")
