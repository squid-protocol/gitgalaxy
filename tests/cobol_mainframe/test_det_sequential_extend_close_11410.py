"""#11410 (Open World L1-L4, AIXAFLK): the det sequential file's OPEN EXTEND, CLOSE and CLOSE WITH LOCK statuses.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, "File status key"): OPEN EXTEND of a non-OPTIONAL file that is not
there is 35, a CLOSE of a file that is not open is 42, an OPEN of a file closed WITH LOCK is 38. A status injected by the
equivalence harness answers for the statement and leaves the file alone (it creates no file and takes no lock), as the
oracle's fault wrapper does. Each row of the driver is one situation.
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
import java.nio.file.*;

public class Main {
    static DetFiles.Sequential seq(CobolFiles files, Path p) {
        return new DetFiles.Sequential(files, "LOG", () -> p, new Storage(4), 0, 4);
    }

    public static void main(String[] args) throws Exception {
        Path dir = Files.createTempDirectory("seqext");
        Path p = dir.resolve("absent.dat");
        DetFiles.Sequential f = seq(new CobolFiles("", ""), p);
        StringBuilder log = new StringBuilder("closeUnopened=").append(f.close());
        log.append(" lockUnopened=").append(f.closeWithLock()).append(f.open("OUTPUT"));
        f.close();
        Files.delete(p);
        DetFiles.Sequential g = seq(new CobolFiles("", ""), p);
        log.append(" extendAbsent=").append(g.open("EXTEND")).append(Files.exists(p));
        log.append(" outputThenExtend=").append(g.open("OUTPUT")).append(g.close()).append(g.open("EXTEND")).append(g.close());
        log.append(" lock=").append(g.open("EXTEND")).append(g.closeWithLock()).append(g.open("INPUT"));
        Path plan = dir.resolve("plan.txt");
        Files.writeString(plan, "LOG OPEN 1 00\\nLOG CLOSE 1 00\\nLOG OPEN 2 00\\n");
        Path q = dir.resolve("never.dat");
        DetFiles.Sequential h = seq(new CobolFiles(plan.toString(), ""), q);
        log.append(" injected=").append(h.open("EXTEND")).append(Files.exists(q)).append(h.closeWithLock());
        log.append(" reopen=").append(h.open("INPUT")).append(" real=").append(h.open("INPUT"));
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
    work = Path(tempfile.mkdtemp(prefix="seqext"))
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


def test_a_close_of_a_file_that_is_not_open_is_42_and_takes_no_lock(out):
    assert out.startswith("closeUnopened=42 ")
    assert " lockUnopened=4200 " in out  # no lock: the OPEN OUTPUT that follows is 00


def test_open_extend_of_an_absent_file_is_35_and_creates_nothing(out):
    assert " extendAbsent=35false " in out


def test_open_extend_of_a_file_that_is_there_is_00(out):
    assert " outputThenExtend=00000000 " in out


def test_an_open_after_close_with_lock_is_38(out):
    assert " lock=000038 " in out


def test_an_injected_open_or_close_status_leaves_the_file_alone_and_takes_no_lock(out):
    assert " injected=00false00 " in out  # OPEN EXTEND 00 injected: no file made; CLOSE WITH LOCK 00 injected
    assert " reopen=00 " in out  # the injected second OPEN answers before a lock could
    assert out.endswith(" real=35")  # the third OPEN is real: the file was never made, so 35, not 38
