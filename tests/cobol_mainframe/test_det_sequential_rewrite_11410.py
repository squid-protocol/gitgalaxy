"""#11410 (Open World L1-L4, AIXAESU): REWRITE of a sequential (QSAM) file opened I-O in the det runtime.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, REWRITE statement): the record replaced is the one the last
successful READ returned, and that READ must be the last request on the file, else status 43. DetFiles.Sequential holds
an I-O file's records, replaces one in place and writes them back on CLOSE. Each row below is one situation.
"""

from __future__ import annotations

import os
import subprocess
import sys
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
    static String text(Storage rec) {
        return new String(rec.bytes, StandardCharsets.ISO_8859_1);
    }

    static void put(Storage rec, String s) {
        System.arraycopy(s.getBytes(StandardCharsets.ISO_8859_1), 0, rec.bytes, 0, 4);
    }

    static String run(String label, Path p, String mode, String script) throws Exception {
        Storage rec = new Storage(4);
        DetFiles.Sequential f = new DetFiles.Sequential(new CobolFiles("", ""), "IN", () -> p, rec, 0, 4);
        StringBuilder log = new StringBuilder(f.open(mode));
        for (String step : script.split(",")) {
            switch (step) {
                case "R" -> log.append(' ').append(f.readNext()).append(text(rec));
                case "W" -> { put(rec, "NEW!"); log.append(" rw").append(f.rewrite(4)); }
                default -> throw new IllegalStateException(step);
            }
        }
        log.append(" close").append(f.close());
        return label + "\\t" + log + " file=" + new String(Files.readAllBytes(p), StandardCharsets.ISO_8859_1);
    }

    public static void main(String[] args) throws Exception {
        Path dir = Path.of(System.getProperty("probe.dir"));
        String[][] rows = {
            {"match", "R,R,W,R,R", "I-O"},
            {"first", "R,W", "I-O"},
            {"last", "R,R,R,W", "I-O"},
            {"noread", "W", "I-O"},
            {"twice", "R,W,W", "I-O"},
            {"afterend", "R,R,R,R,W", "I-O"},
            {"readonly", "R,R,R", "INPUT"},
        };
        for (String[] row : rows) {
            Path p = dir.resolve(row[0]);
            Files.write(p, "aaaabbbbcccc".getBytes(StandardCharsets.ISO_8859_1));
            try {
                System.out.println(run(row[0], p, row[2], row[1]));
            } catch (UnsupportedOperationException e) {
                System.out.println(row[0] + "\\t" + e.getMessage());
            }
        }
    }
}
"""


@pytest.fixture(scope="module")
def rows(tmp_path_factory) -> dict[str, str]:
    jdk = det._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    work = tmp_path_factory.mktemp("seqrewrite")
    data = work / "datasets"
    data.mkdir()
    (work / "Main.java").write_text(DRIVE, encoding="utf-8")
    rt = det._runtime_classes(True)
    det.javac_run(
        [str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-cp", str(rt), "-d", str(work), str(work / "Main.java")],
        check=True,
    )
    out = subprocess.run(
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", f"-Dprobe.dir={data}", "-cp",
         os.pathsep.join([str(work), str(rt)]), "Main"],
        capture_output=True, encoding="utf-8", check=True, timeout=60,
    )  # fmt: skip
    return dict(line.split("\t", 1) for line in out.stdout.splitlines())


def test_a_rewrite_replaces_the_record_the_last_read_returned_and_close_writes_it_back(rows):
    assert rows["match"] == "00 00aaaa 00bbbb rw00 00cccc 10cccc close00 file=aaaaNEW!cccc"
    assert rows["first"].endswith("rw00 close00 file=NEW!bbbbcccc")
    assert rows["last"].endswith("rw00 close00 file=aaaabbbbNEW!")


def test_a_rewrite_with_no_read_just_before_it_is_status_43_and_changes_nothing(rows):
    assert rows["noread"] == "00 rw43 close00 file=aaaabbbbcccc"
    assert " rw00 rw43 " in rows["twice"] and rows["twice"].endswith("file=NEW!bbbbcccc")
    assert " 10cccc rw43 " in rows["afterend"] and rows["afterend"].endswith("file=aaaabbbbcccc")


def test_a_file_opened_for_input_is_read_as_before_and_never_rewritten_on_close(rows):
    assert rows["readonly"] == "00 00aaaa 00bbbb 00cccc close00 file=aaaabbbbcccc"
