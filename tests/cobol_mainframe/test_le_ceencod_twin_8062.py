"""#8062 (register L8): CEENCOD, the det runtime's cobolrt/le/Ceencod.java against the oracle's twin,
tests/equivalence/le/ceencod.c.

Each argument vector goes through a C driver linked with the oracle's model and through a Java probe that stands in for
the translated program. Each row's token / fc bytes, exit code (98 = refused by name) and refusal text must be equal on
both sides, and the answered rows are pinned to IBM's token layout (Programming Guide, Figure 74). The translator
reaches the stand-in through its `cics_common.LIBRARY` entry (nine items BY REFERENCE and the charset)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests" / "tools"))
from javac_server import javac as javac_run  # noqa: E402 -- a javac that stays up: no JVM start a compile

RT = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt"
MODEL = ROOT / "tests/equivalence/le/ceencod.c"
CC = shutil.which("gcc") or shutil.which("cc")

# c_1 c_2 case severity control i_s_info facility [omit-token | omit-fc | omit-isi]
SCENARIOS = [
    ["1", "455", "1", "1", "1", "0", "CEE"],  # epscsmrd's own 88 CEE0E7
    ["3", "280", "1", "3", "1", "7", "IGZ"],  # the program's own call
    ["0", "0", "1", "0", "0", "0", "USR"],
    ["4", "32767", "1", "4", "0", "-1", "a1z"],  # lower case is upper-cased; ISI X'FFFFFFFF'
    ["2", "9", "1", "2", "1", "305419896", "XYZ", "omit-fc"],
    ["3", "280", "2", "3", "1", "0", "IGZ"],  # case 2
    ["5", "280", "1", "5", "1", "0", "IGZ"],  # severity above 4
    ["-1", "280", "1", "-1", "1", "0", "IGZ"],
    ["2", "280", "1", "3", "1", "0", "IGZ"],  # c_1 differs from the severity
    ["3", "280", "1", "3", "2", "0", "IGZ"],  # control 2
    ["3", "-1", "1", "3", "1", "0", "IGZ"],  # message number above 32767
    ["3", "280", "1", "3", "1", "0", "I.Z"],  # not a letter or digit (no blank: the vector line splits on blanks)
    ["3", "280", "1", "3", "1", "0", "I-Z"],
    ["3", "280", "1", "3", "1", "0", "IGZ", "omit-token"],
    ["3", "280", "1", "3", "1", "0", "IGZ", "omit-isi"],
]

DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int CEENCOD(unsigned char *, unsigned char *, unsigned char *, unsigned char *, unsigned char *, unsigned char *,
            unsigned char *, unsigned char *, unsigned char *);
static void h(unsigned char *p, int v) { p[0] = (unsigned char)(v >> 8); p[1] = (unsigned char)v; }
int main(int argc, char **argv) {
    unsigned char c1[2], c2[2], k[2], s[2], c[2], f[3], i[4], t[12], fc[12];
    if (argc < 8) return 2;
    h(c1, atoi(argv[1])); h(c2, atoi(argv[2])); h(k, atoi(argv[3])); h(s, atoi(argv[4])); h(c, atoi(argv[5]));
    long v = atol(argv[6]);
    i[0] = (unsigned char)(v >> 24); i[1] = (unsigned char)(v >> 16); i[2] = (unsigned char)(v >> 8); i[3] = (unsigned char)v;
    memcpy(f, argv[7], 3);
    memset(t, 0xAA, 12); memset(fc, 0xAA, 12);
    const char *o = argc > 8 ? argv[8] : "";
    CEENCOD(c1, c2, k, s, c, f, strcmp(o, "omit-isi") ? i : NULL, strcmp(o, "omit-token") ? t : NULL,
            strcmp(o, "omit-fc") ? fc : NULL);
    for (int j = 0; j < 12; j++) printf("%02X", t[j]);
    printf(" ");
    for (int j = 0; j < 12; j++) printf("%02X", fc[j]);
    printf("\n");
    return 0;
}
"""

PROBE = r"""
package p;
import p.cobolrt.*;
import p.cobolrt.le.Ceencod;
import java.io.*;
import java.nio.charset.StandardCharsets;

public class Probe {
    static Field item(Storage s) { return Field.alphanumeric(s, 0, s.bytes.length, false); }
    static Field h(int v) { Storage s = new Storage(2); s.bytes[0] = (byte) (v >> 8); s.bytes[1] = (byte) v; return item(s); }
    static String hex(byte[] b) { StringBuilder x = new StringBuilder(); for (byte y : b) x.append(String.format("%02X", y & 0xff)); return x.toString(); }

    public static void main(String[] a) throws IOException {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        PrintStream o = new PrintStream(System.out, false, "UTF-8");
        for (String line; (line = in.readLine()) != null; ) {
            String[] v = line.split(" ");
            String opt = v.length > 7 ? v[7] : "";
            Storage t = new Storage(12), fc = new Storage(12), i = new Storage(4), f = new Storage(3);
            java.util.Arrays.fill(t.bytes, (byte) 0xAA); java.util.Arrays.fill(fc.bytes, (byte) 0xAA);
            long n = Long.parseLong(v[5]);
            i.bytes[0] = (byte) (n >> 24); i.bytes[1] = (byte) (n >> 16); i.bytes[2] = (byte) (n >> 8); i.bytes[3] = (byte) n;
            System.arraycopy(v[6].getBytes(StandardCharsets.US_ASCII), 0, f.bytes, 0, 3);
            try {
                Ceencod.call(h(Integer.parseInt(v[0])), h(Integer.parseInt(v[1])), h(Integer.parseInt(v[2])),
                        h(Integer.parseInt(v[3])), h(Integer.parseInt(v[4])), item(f), opt.equals("omit-isi") ? null : item(i),
                        opt.equals("omit-token") ? null : item(t), opt.equals("omit-fc") ? null : item(fc), StandardCharsets.US_ASCII);
                o.print(hex(t.bytes) + " " + hex(fc.bytes) + "\n@@rc=0\n@@err=\n");
            } catch (UnsupportedOperationException e) {
                o.print("@@rc=98\n@@err=" + e.getMessage() + "\n");
            }
        }
        o.flush();
    }
}
"""


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


pytestmark = [
    pytest.mark.skipif(CC is None or sys.platform == "win32", reason="needs a C compiler (gcc / cc)"),
    pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)"),
]


def _c(exe: Path, args: list[str]) -> list[str]:
    p = subprocess.run([str(exe), *args], capture_output=True, text=True, encoding="utf-8", timeout=30)  # noqa: S603
    return [*p.stdout.splitlines(), f"@@rc={p.returncode}", f"@@err={p.stderr.strip()}"]


@pytest.fixture(scope="module")
def both(tmp_path_factory):
    d = tmp_path_factory.mktemp("ceencod_twin")
    (d / "driver.c").write_text(DRIVER, encoding="utf-8")
    subprocess.run(  # noqa: S603
        [CC, "-std=c99", "-Wall", "-Werror", "-o", str(d / "driver"), str(d / "driver.c"), str(MODEL)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    pkg = d / "src/p/cobolrt"
    (pkg / "le").mkdir(parents=True)
    for f in RT.glob("*.java"):
        (pkg / f.name).write_text(f.read_text(encoding="utf-8").replace("__PACKAGE__", "p"), encoding="utf-8")
    twin = RT / "le" / "Ceencod.java"
    (pkg / "le" / twin.name).write_text(twin.read_text(encoding="utf-8").replace("__PACKAGE__", "p"), encoding="utf-8")
    (d / "src/p/Probe.java").write_text(PROBE, encoding="utf-8")
    jdk = _jdk()
    assert jdk is not None
    javac_run(
        [str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(d / "classes"), *map(str, (d / "src").rglob("*.java"))],
        check=True,
    )  # fmt: skip
    feed = "".join(" ".join(a) + "\n" for a in SCENARIOS)
    got = subprocess.run(  # noqa: S603
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(d / "classes"), "p.Probe"],
        input=feed,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout.splitlines()
    rows: list[list[str]] = [[]]
    for ln in got:
        rows[-1].append(ln)
        if ln.startswith("@@err="):
            rows.append([])
    tail = rows.pop()
    assert tail == [] and len(rows) == len(SCENARIOS)
    return d / "driver", dict(zip(map(tuple, SCENARIOS), rows, strict=True))


@pytest.mark.parametrize("args", SCENARIOS, ids=lambda a: " ".join(a))
def test_the_java_stand_in_is_the_oracle_model_row_for_row(both, args):
    exe, java = both
    assert java[tuple(args)] == _c(exe, args)


def test_the_token_is_ibms_documented_layout(both):
    _, java = both
    cee000, untouched = "00" * 12, "AA" * 12
    # epscsmrd's 88 CEE0E7 VALUE X'000101C749C3C5C5' (sev 1, msg 455, case 1 / sev 1 / control 1, CEE): rebuilt
    assert java[tuple(SCENARIOS[0])][0] == "000101C749C3C5C5" + "00000000 " + cee000
    # severity 3, msg 280, control 1, facility IGZ in EBCDIC (C9 C7 E9), ISI 7
    assert java[tuple(SCENARIOS[1])][0] == "00030118" + "59C9C7E9" + "00000007 " + cee000
    assert java[tuple(SCENARIOS[3])][0] == "00047FFF" + "60C1F1E9" + "FFFFFFFF " + cee000
    assert java[tuple(SCENARIOS[4])][0] == "00020009" + "51E7E8E9" + "12345678 " + untouched  # omitted fc


@pytest.mark.parametrize(
    ("row", "what"),
    [
        (5, "a case-2 token (only case 1 is)"),
        (6, "a severity above 4"),
        (8, "c_1 that differs from the severity"),
        (9, "a control other than 0 or 1"),
        (10, "a message number outside 0 to 32767"),
        (11, "a facility id that is not three letters or digits"),
        (13, "an omitted or short condition token"),
        (14, "an i_s_info argument that is not a fullword binary item"),
    ],
)
def test_what_is_not_modelled_is_refused_by_name(both, row, what):
    _, java = both
    rc, err = java[tuple(SCENARIOS[row])][-2:]
    assert rc == "@@rc=98" and err.startswith("@@err=CEENCOD: ") and what in err and err.endswith("is not modelled"), (
        err
    )


def test_the_translator_reaches_the_stand_in():
    """The LIBRARY entry names the class, its arity is the C twin's and the charset is passed; no refusal is left."""
    from gitgalaxy.tools.cobol_to_java.det import cics_common, dyncall

    assert "CEENCOD" not in dyncall.REFUSED_BY_NAME
    assert cics_common.LIBRARY["CEENCOD"] == ("__PACKAGE__.cobolrt.le.Ceencod.call", 9)
    assert "CEENCOD" in cics_common.LIBRARY_CHARSET
