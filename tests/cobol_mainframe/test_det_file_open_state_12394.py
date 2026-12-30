"""#12394: every det file kind answers a second OPEN with 41 and a CLOSE of a file that is not open with 42.

IBM (Enterprise COBOL for z/OS 6.4 Language Reference, "File status key"): 41 is an OPEN attempted for a file in the open
mode, 42 a CLOSE attempted for a file not in the open mode. A status injected by the equivalence harness answers first,
and an OPEN that fails leaves the file closed.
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
    static DetFiles.DetFile make(String kind, CobolFiles files, Path p) {
        switch (kind) {
            case "seq":
                return new DetFiles.Sequential(files, "F", () -> p, new Storage(4), 0, 4);
            case "var":
                return new DetFiles.VarSequential(files, "F", () -> p, new Storage(4), 0, 1, 4);
            case "unbound":
                return new DetFiles.Unbound(files, "F");
            default:
                return new DetFiles.Relative(files, "F", () -> p, new Storage(4), 0, 4);
        }
    }

    public static void main(String[] args) throws Exception {
        Path dir = Files.createTempDirectory("openstate");
        for (String kind : new String[] {"seq", "var", "unbound", "rel"}) {
            Path p = dir.resolve(kind + ".dat");
            Files.createFile(p);
            DetFiles.DetFile f = make(kind, new CobolFiles("", ""), p);
            StringBuilder log = new StringBuilder(kind + " cycle=");
            log.append(f.close()).append(f.open("INPUT")).append(f.open("INPUT")).append(f.close()).append(f.close());
            log.append(f.open("INPUT")).append(f.close());
            Path plan = dir.resolve(kind + ".plan");
            Files.writeString(plan, "F OPEN 1 37\\nF OPEN 3 30\\nF CLOSE 1 37\\n");
            DetFiles.DetFile g = make(kind, new CobolFiles(plan.toString(), ""), p);
            log.append(" injected=").append(g.open("INPUT")).append(g.open("INPUT")).append(g.open("INPUT"));
            log.append(g.close()).append(g.close()).append(g.close());
            System.out.println(log);
        }
    }
}
"""


@pytest.fixture(scope="module")
def out() -> dict[str, str]:
    pytest.importorskip("tree_sitter_language_pack")
    jdk = det._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    work = Path(tempfile.mkdtemp(prefix="openstate"))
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
    return dict(line.split(" ", 1) for line in res.stdout.strip().splitlines())


@pytest.mark.parametrize("kind", ["seq", "var", "unbound", "rel"])
def test_a_second_open_is_41_and_a_close_of_a_closed_file_is_42(out, kind):
    # CLOSE unopened, OPEN, OPEN, CLOSE, CLOSE, OPEN, CLOSE
    assert out[kind].startswith("cycle=42004100420000 ")


@pytest.mark.parametrize("kind", ["seq", "var", "unbound", "rel"])
def test_an_injected_status_answers_first_and_a_failed_open_or_close_keeps_the_state(out, kind):
    # OPEN 37 (still closed), OPEN 00, OPEN 30 injected on the open file, CLOSE 37 (still open), CLOSE 00, CLOSE 42
    assert out[kind].endswith(" injected=370030370042")
