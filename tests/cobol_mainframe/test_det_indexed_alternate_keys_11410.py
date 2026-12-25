"""#11410 (Open World L1-L4, AIXAKS2): alternate record keys on an indexed file in the det runtime.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, WRITE and REWRITE statements, file status 02 and 22): a record
whose primary key is on file, or whose UNIQUE alternate key another record holds, is refused with 22 and nothing is
stored; a repeat of an alternate key declared WITH DUPLICATES is stored and answers 02. Each row is one situation.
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
    static List<byte[]> store = new ArrayList<>();

    static String show() {
        StringBuilder sb = new StringBuilder();
        for (byte[] b : store) {
            sb.append(new String(b, StandardCharsets.ISO_8859_1)).append('|');
        }
        return sb.toString();
    }

    static void put(Storage rec, String s) {
        System.arraycopy(s.getBytes(StandardCharsets.ISO_8859_1), 0, rec.bytes, 0, 6);
    }

    static DetFiles.Indexed<byte[]> file(Storage rec) {
        // record: id (2) + tax (2) + name (2); tax is unique, name WITH DUPLICATES
        return new DetFiles.Indexed<byte[]>(new CobolFiles("", ""), "IN", rec, 0, 6, 0, 2, () -> store,
                b -> b, b -> b, e -> {
                    store.removeIf(o -> o[0] == e[0] && o[1] == e[1]);
                    store.add(e.clone());
                }, StandardCharsets.ISO_8859_1).withAlternates(2, 2, false, 4, 2, true);
    }

    public static void main(String[] args) {
        Storage rec = new Storage(6);
        DetFiles.Indexed<byte[]> f = file(rec);
        StringBuilder log = new StringBuilder(f.open("I-O"));
        String[][] steps = {
            {"W", "01aaxx"}, {"W", "02bbxx"}, {"W", "03aayy"}, {"W", "01ccxx"}, {"W", "04ccxx"},
            {"R", "02bbxy"}, {"R", "01aaxx"}, {"R", "02aaxx"}, {"R", "05ddzz"},
        };
        for (String[] s : steps) {
            put(rec, s[1]);
            log.append(' ').append(s[0]).append(s[1]).append('=').append(s[0].equals("W") ? f.write(6) : f.rewrite(6));
        }
        System.out.println(log + " close" + f.close() + " store=" + show());
    }
}
"""


@pytest.fixture(scope="module")
def out() -> str:
    jdk = det._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    work = Path(tempfile.mkdtemp(prefix="altkeys"))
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


def test_a_new_record_is_00_and_a_repeat_of_a_duplicates_alternate_key_is_stored_with_02(out):
    assert out.startswith("00 W01aaxx=00 W02bbxx=02 ")  # name xx repeats, WITH DUPLICATES
    assert " W04ccxx=02 " in out
    assert "04ccxx|" in out.split("store=")[1]


def test_a_repeat_of_a_unique_alternate_key_or_the_primary_key_is_22_and_nothing_is_stored(out):
    assert " W03aayy=22 " in out and " W01ccxx=22 " in out
    store = out.split("store=")[1]
    assert "03aayy" not in store and "01ccxx" not in store


def test_rewrite_ignores_the_record_itself_and_refuses_a_taken_unique_key(out):
    assert " R02bbxy=00 " in out  # its own keys are not a clash
    assert " R01aaxx=02 " in out  # unchanged keys; name xx is shared (WITH DUPLICATES)
    assert " R02aaxx=22 " in out  # tax aa is record 01's
    assert " R05ddzz=23 " in out  # no such record
    assert "02bbxy|" in out.split("store=")[1] and "02aaxx" not in out.split("store=")[1]
