"""#7065 (AIXAFES, estate-crucible H-0128): a READ, WRITE or REWRITE of a sequential file in an open mode that forbids it.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, File status key): 47 is a READ on a file not open INPUT or I-O,
48 a WRITE on a file not open for output, 49 a REWRITE on a file not open I-O. For a sequential file WRITE needs OUTPUT or
EXTEND (OPEN statement). Both sequential handles are held to it: fixed (Sequential) and variable length (VarSequential).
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
    public static void main(String[] args) throws Exception {
        Path dir = Path.of(System.getProperty("probe.dir"));
        byte[] fixed = "aaaabbbb".getBytes(StandardCharsets.ISO_8859_1);
        byte[] framed = {0, 4, 0, 0, 'a', 'a', 'a', 'a', 0, 4, 0, 0, 'b', 'b', 'b', 'b'};
        for (String kind : new String[] {"fixed", "var"}) {
            byte[] seed = kind.equals("fixed") ? fixed : framed;
            for (String mode : new String[] {"INPUT", "OUTPUT", "I-O", "EXTEND", "CLOSED"}) {
                for (String verb : new String[] {"READ", "WRITE", "REWRITE"}) {
                    Path p = dir.resolve(kind + mode + verb);
                    Files.write(p, seed);
                    Storage rec = new Storage(4);
                    java.util.Arrays.fill(rec.bytes, (byte) 'N');
                    CobolFiles files = new CobolFiles("", "");
                    DetFiles.DetFile f = kind.equals("fixed")
                            ? new DetFiles.Sequential(files, "DD", () -> p, rec, 0, 4)
                            : new DetFiles.VarSequential(files, "DD", () -> p, rec, 0, 2, 4);
                    f.open(mode.equals("CLOSED") ? "INPUT" : mode);
                    if (mode.equals("CLOSED")) {
                        f.close();
                    }
                    String st = switch (verb) {
                        case "READ" -> f.readNext();
                        case "WRITE" -> f.write(4);
                        default -> f.rewrite(4);
                    };
                    f.close();
                    long records = Files.size(p) / (kind.equals("fixed") ? 4 : 8);
                    System.out.println(kind + " " + mode + " " + verb + "\\t" + st + " " + records);
                }
            }
        }
    }
}
"""

# status, then the records in the file afterwards (two at the start; OUTPUT empties it)
EXPECTED = {
    "INPUT READ": "00 2",
    "INPUT WRITE": "48 2",
    "INPUT REWRITE": "49 2",
    "OUTPUT READ": "47 0",
    "OUTPUT WRITE": "00 1",
    "OUTPUT REWRITE": "49 0",
    "I-O READ": "00 2",
    "I-O WRITE": "48 2",
    "I-O REWRITE": "43 2",  # the right mode, but no READ came first
    "EXTEND READ": "47 2",
    "EXTEND WRITE": "00 3",
    "EXTEND REWRITE": "49 2",
    "CLOSED READ": "47 2",
    "CLOSED WRITE": "48 2",
    "CLOSED REWRITE": "49 2",
}


@pytest.fixture(scope="module")
def rows(tmp_path_factory) -> dict[str, str]:
    jdk = det._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    work = tmp_path_factory.mktemp("seqmode")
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


@pytest.mark.parametrize("kind", ["fixed", "var"])
def test_each_verb_answers_ibms_status_in_each_open_mode_and_leaves_the_file_alone_when_refused(rows, kind):
    assert {k: rows[f"{kind} {k}"] for k in EXPECTED} == EXPECTED
