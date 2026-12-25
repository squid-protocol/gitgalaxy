"""#11193 (CBSTM03A OPEN status 04): an injected successful status leaves the file open and the record read.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, "File status key"): a first digit of 0 is successful completion, so
a program that accepts `'00' OR '04'` after OPEN goes on to READ the file. The det sequential handle answered the planned
04 without opening the file; it now opens it and answers 04. IBM documents 04 for a READ, not an OPEN, so the injected
status is ASSUMED (register F1). A READ 04 transfers the record (IBM). An injected 00 or failure status still answers for the statement and leaves the file
alone. The oracle side (faults/ggfault.c) has the same rule and is proven by the case `carddemo-cbstm03a`.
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
    static DetFiles.Sequential open(Path plan, String line, Path p, Storage rec) throws Exception {
        Files.writeString(plan, line);
        return new DetFiles.Sequential(new CobolFiles(plan.toString(), ""), "LOG", () -> p, rec, 0, 4);
    }

    public static void main(String[] args) throws Exception {
        Path dir = Files.createTempDirectory("open04");
        Path plan = dir.resolve("plan.txt");
        Path there = dir.resolve("there.dat");
        Files.writeString(there, "ABCD");
        Storage rec = new Storage(4);
        StringBuilder log = new StringBuilder();
        DetFiles.Sequential f = open(plan, "LOG OPEN 1 04\\n", there, rec);
        log.append("warned=").append(f.open("INPUT")).append(',').append(f.readNext()).append(f.close());
        DetFiles.Sequential g = open(plan, "LOG OPEN 1 04\\n", dir.resolve("absent.dat"), rec);
        log.append(" absent=").append(g.open("INPUT"));
        DetFiles.Sequential h = open(plan, "LOG OPEN 1 30\\n", there, rec);
        log.append(" failed=").append(h.open("INPUT")).append(',').append(h.close());
        DetFiles.Sequential i = open(plan, "LOG OPEN 1 00\\n", dir.resolve("never.dat"), rec);
        log.append(" zero=").append(i.open("OUTPUT")).append(Files.exists(dir.resolve("never.dat")));
        DetFiles.Sequential r = open(plan, "LOG READ 1 04\\n", there, rec);
        log.append(" read=").append(r.open("INPUT")).append(',').append(r.readNext()).append(',');
        log.append(new String(rec.bytes)).append(',').append(r.readNext());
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
    work = Path(tempfile.mkdtemp(prefix="open04"))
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


def test_an_injected_open_04_opens_the_file_and_answers_04(out):
    assert out.startswith("warned=04,0000 ")


def test_an_injected_open_04_of_a_file_that_is_not_there_keeps_the_real_failure(out):
    assert " absent=35 " in out


def test_an_injected_failure_or_00_still_leaves_the_file_alone(out):
    assert " failed=30,42 " in out
    assert " zero=00false " in out


def test_an_injected_read_04_still_transfers_the_record(out):
    assert out.endswith(" read=00,04,ABCD,10")
