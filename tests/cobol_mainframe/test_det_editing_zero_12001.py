"""#12001: zero suppression in a numeric-edited item, run on the Java runtime (Editing.java), not the Python mirror.

IBM Enterprise COBOL for z/OS 6.4 Language Reference (SC27-8713-03), "Zero suppression and replacement editing":
when every digit position is a suppression symbol and the value is zero, Z leaves all spaces and ``*`` leaves all
asterisks but the decimal point; an insertion character is replaced only while suppression is under way."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.cobol.editing import EDITING_VECTORS
from gitgalaxy.tools.cobol_to_java.det import program as P

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from javac_server import javac as javac_run

# Zero into each of these is all spaces, BLANK WHEN ZERO or not: insertion characters, fixed and floating signs
# and currency, the decimal point (actual and V).
ALL_Z = [
    "Z",
    "ZZZ",
    "Z,ZZZ",
    "ZZ,ZZZ,ZZZ",
    "Z/ZZ",
    "ZZBZZ",
    "Z0ZZ",
    ".ZZ",
    "ZZ.ZZ",
    "ZZZ.ZZ",
    "ZZ,ZZZ.ZZ",
    "ZZVZZ",
    "+ZZZ",
    "-ZZZ",
    "+ZZZ.ZZ",
    "-ZZZ.ZZ",
    "+ZZZ,ZZZ,ZZZ.ZZ",
    "-ZZZ,ZZZ,ZZZ.ZZ",
    "ZZZ+",
    "ZZZ-",
    "ZZZ.ZZ+",
    "ZZZ.ZZ-",
    "ZZZCR",
    "ZZZ.ZZCR",
    "ZZZ.ZZDB",
    "$ZZZ",
    "$ZZ,ZZZ.ZZ",
    "+$ZZ.ZZ",
    "$ZZ.ZZ-",
    "$ZZ.ZZCR",
    "++++",
    "----",
    "+++.++",
    "---.--",
    "$$$$",
    "$$$.$$",
    "$,$$$.$$",
    "B/ZZZ.ZZ",
]

# Zero into each of these keeps only the actual decimal point among the asterisks.
ALL_STAR = [
    "*",
    "***",
    "**,***",
    "**/**",
    "**B**",
    ".**",
    "**.**",
    "***.**",
    "**,***.**",
    "+***.**",
    "-***,***.**",
    "***.**-",
    "***.**CR",
    "$***.**",
    "$B*,***.**BBDB",
]

FAMILY_IDS = ("BLANK-ALL-Z", "ALL-STAR", "STAR-B", "LEADING-", "V-ENDS", "ALL-ZERO")

HARNESS = """\
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;

public class Edit {
    public static void main(String[] args) {
        Charset cs = Charset.forName("ISO-8859-1");
        String[][] cases = {__CASES__};
        int wrong = 0;
        for (String[] c : cases) {
            Storage s = new Storage(48);
            Field f = Field.numericEdited(s, 0, c[2].length(), c[0], false);
            Cobol.move(new BigDecimal(c[1]), f, cs);
            String got = new String(s.bytes, 0, c[2].length(), cs);
            if (!got.equals(c[2])) {
                wrong++;
                System.out.println(c[0] + " " + c[1] + " [" + got + "] != [" + c[2] + "]");
            }
        }
        System.out.println("wrong " + wrong + " of " + cases.length);
    }
}
"""


def _cases() -> list[tuple[str, str, str]]:
    cases = [(pic, "0", " " * len(pic.replace("V", ""))) for pic in ALL_Z]
    cases += [(pic, "0", "".join(c if c == "." else "*" for c in pic)) for pic in ALL_STAR]
    cases += [(v.picture, str(v.value), v.expected) for v in EDITING_VECTORS if any(k in v.id for k in FAMILY_IDS)]
    return cases


def test_the_runtime_suppresses_zeros_as_ibm_does(tmp_path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    cases = _cases()
    rows = ", ".join("{" + ", ".join(f'"{part}"' for part in case) + "}" for case in cases)
    (tmp_path / "Edit.java").write_text(HARNESS.replace("__CASES__", rows), encoding="utf-8")
    out = tmp_path / "out"
    argv = [javac, "-encoding", "UTF-8", "-d", str(out), "-sourcepath", str(tmp_path), str(tmp_path / "Edit.java")]
    built = javac_run(argv, capture_output=True, encoding="utf-8")
    assert built.returncode == 0, built.stderr
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Edit"],
        capture_output=True,
        encoding="utf-8",
    )
    assert res.stdout.strip() == f"wrong 0 of {len(cases)}", res.stdout + res.stderr
