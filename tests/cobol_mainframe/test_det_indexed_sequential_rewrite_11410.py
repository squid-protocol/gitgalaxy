"""#11410 (Open World L1-L4, AIXAKS3): REWRITE of an indexed file in sequential access.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, REWRITE statement, file status 43): with ACCESS MODE IS
SEQUENTIAL the last request on the file must be a successful READ, else the REWRITE answers 43 and nothing is
replaced. A dynamic-access file has no such rule. Each row is one situation.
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

    static String run(boolean sequential) {
        Storage rec = new Storage(6);
        DetFiles.Indexed<byte[]> f = file(rec);
        if (sequential) {
            f.withSequentialRewrite();
        }
        StringBuilder log = new StringBuilder(f.open("I-O"));
        put(rec, "01aaxx");
        log.append(" W=").append(f.write(6));
        f.close();
        f.open("I-O");                                    // the cursor starts at the stored record
        put(rec, "01aabb");
        log.append(" blind=").append(f.rewrite(6));      // no READ before it
        log.append(" read=").append(f.readNext());
        put(rec, "01aacc");
        log.append(" afterRead=").append(f.rewrite(6));
        put(rec, "01aadd");
        log.append(" again=").append(f.rewrite(6));      // the READ was used up
        log.append(" read=").append(f.readNext());
        put(rec, "02bbee");
        log.append(" afterWrite=").append(f.write(6));
        log.append(" rewrite=").append(f.rewrite(6));
        log.append(" readEnd=").append(f.readNext());
        log.append(" afterEnd=").append(f.rewrite(6));
        return log + " close" + f.close() + " store=" + show();
    }

    public static void main(String[] args) {
        System.out.println(run(true));
        store.clear();
        System.out.println(run(false));
    }
}
"""


@pytest.fixture(scope="module")
def out() -> str:
    jdk = det._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    work = Path(tempfile.mkdtemp(prefix="seqrewrite"))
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


def test_sequential_access_rewrite_needs_a_successful_read_as_the_last_request(out):
    seq = out.splitlines()[0]
    assert " blind=43 " in seq  # no READ yet: 43, nothing replaced
    assert " afterRead=00 " in seq
    assert " again=43 " in seq  # the READ answered one REWRITE only
    assert " rewrite=43 " in seq  # a WRITE sits between
    assert " afterEnd=43 " in seq  # the READ at end of file is not a successful one


def test_a_refused_rewrite_replaces_nothing_and_a_dynamic_file_has_no_such_rule(out):
    seq, dyn = out.splitlines()
    assert seq.split("store=")[1].startswith("01aacc|")  # only the REWRITE after the READ replaced the record
    assert " blind=00 " in dyn and " again=00 " in dyn and " rewrite=00 " in dyn
