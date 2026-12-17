"""#11114 (register L8): CEEMGET, the det runtime's cobolrt/le/Ceecond.java against the oracle's twin in
tests/equivalence/le_conditions/ceecond.c. The message is a stand-in (IBM's text is not shipped).

Each scenario is one call, through a C driver linked with the oracle's model and through a Java probe; the message
area, msg_ptr and fc bytes, the exit code (98 = refused by name) and the refusal text must be equal on both sides. Item
widths are the Java side's alone (C sees addresses). The translator emits the call from `gen.le_call`."""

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
sys.path.insert(0, str(HERE))
from javac_server import javac as javac_run  # noqa: E402 -- a javac that stays up: no JVM start a compile

RT = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt"
MODEL = ROOT / "tests/equivalence/le_conditions/ceecond.c"
CC = shutil.which("gcc") or shutil.which("cc")


def _token(sev: int, number: int, facility: str = "CEE", flags: int | None = None, sev2: int | None = None) -> str:
    """A case-1 condition token as hex (CEENCOD's layout), its facility ID in EBCDIC."""
    flags = 0x40 | (sev << 3) | 1 if flags is None else flags
    head = (sev if sev2 is None else sev2).to_bytes(2, "big") + number.to_bytes(2, "big") + bytes([flags])
    return (head + facility.encode("cp037") + bytes(4)).hex().upper()


# a step is token-hex:msg_ptr[:omit-token|omit-area|omit-ptr|omit-fc]
OK = {f"severity-{s}": (f"{_token(s, 250)}:0", "CEE0250" + "IWESC"[s]) for s in range(5)}
OK["facility-igz"] = (f"{_token(3, 37, 'IGZ')}:0", "IGZ0037S")
OK["digits-and-9999"] = (f"{_token(1, 9999, 'A0Z')}:0", "A0Z9999W")
OK["omitted-fc"] = (f"{_token(2, 1)}:0:omit-fc", "CEE0001E")
REFUSED = {
    "cee000": ("0" * 24 + ":0", "not a case-1"),
    "case-2": (f"{_token(3, 1, flags=0x99)}:0", "not a case-1"),
    "severities-differ": (f"{_token(3, 1, sev2=2)}:0", "severities differ"),
    "severity-5": (f"{_token(5, 1)}:0", "above 4"),
    "number-10000": (f"{_token(1, 10000)}:0", "above 9999"),
    "facility-blank": (f"{_token(1, 1, 'CE ')}:0", "facility ID"),
    "second-segment": (f"{_token(1, 1)}:80", "not zero"),
    "omitted-token": (f"{_token(1, 1)}:0:omit-token", "condition token"),
    "omitted-area": (f"{_token(1, 1)}:0:omit-area", "message area"),
    "omitted-ptr": (f"{_token(1, 1)}:0:omit-ptr", "msg_ptr"),
}

DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int CEEMGET(unsigned char *, unsigned char *, unsigned char *, unsigned char *);
static void hex(const unsigned char *p, int n) { for (int i = 0; i < n; i++) printf("%02X", p[i]); }
int main(int argc, char **argv) {
    unsigned char token[12], area[80], ptr[4], fc[12];
    char digits[25] = "", opt[16] = "";
    long p = 0;
    sscanf(argv[1], "%24[0-9A-F]:%ld:%15s", digits, &p, opt);
    for (int i = 0; i < 12; i++) { unsigned b; sscanf(digits + 2 * i, "%2X", &b); token[i] = (unsigned char)b; }
    for (int i = 0; i < 4; i++) ptr[i] = (unsigned char)((unsigned long)p >> (24 - 8 * i));
    memset(area, '#', sizeof area);
    memset(fc, 0xAA, sizeof fc);
    CEEMGET(strcmp(opt, "omit-token") ? token : NULL, strcmp(opt, "omit-area") ? area : NULL,
            strcmp(opt, "omit-ptr") ? ptr : NULL, strcmp(opt, "omit-fc") ? fc : NULL);
    hex(area, 80);
    printf(" ");
    hex(ptr, 4);
    printf(" ");
    hex(fc, 12);
    printf("\n");
    return 0;
}
"""

# the same step; `width` (token area ptr fc byte counts) is the Java side's own
PROBE = r"""
package p;
import p.cobolrt.*;
import p.cobolrt.le.Ceecond;

public class Probe {
    static Field item(Storage s) { return Field.alphanumeric(s, 0, s.bytes.length, false); }
    static String hex(byte[] b) { StringBuilder x = new StringBuilder(); for (byte v : b) x.append(String.format("%02X", v & 0xff)); return x.toString(); }

    public static void main(String[] a) {
        String[] w = System.getProperty("width", "12 80 4 12").split(" ");
        String[] v = a[0].split(":");
        String opt = v.length > 2 ? v[2] : "";
        Storage token = new Storage(Integer.parseInt(w[0])), area = new Storage(Integer.parseInt(w[1]));
        Storage ptr = new Storage(Integer.parseInt(w[2])), fc = new Storage(Integer.parseInt(w[3]));
        for (int i = 0; i < Math.min(12, token.bytes.length); i++) token.bytes[i] = (byte) Integer.parseInt(v[0].substring(2 * i, 2 * i + 2), 16);
        int p = (int) Long.parseLong(v[1]);
        for (int i = 0; i < ptr.bytes.length; i++) ptr.bytes[i] = (byte) (p >> (8 * (ptr.bytes.length - 1 - i)));
        java.util.Arrays.fill(area.bytes, (byte) '#');
        java.util.Arrays.fill(fc.bytes, (byte) 0xAA);
        try {
            Ceecond.mget(opt.equals("omit-token") ? null : item(token), opt.equals("omit-area") ? null : item(area),
                    opt.equals("omit-ptr") ? null : item(ptr), opt.equals("omit-fc") ? null : item(fc),
                    java.nio.charset.StandardCharsets.ISO_8859_1);
        } catch (UnsupportedOperationException e) {
            System.out.println("@@rc=98\n@@err=" + e.getMessage());
            return;
        }
        System.out.println(hex(area.bytes) + " " + hex(ptr.bytes) + " " + hex(fc.bytes));
        System.out.println("@@rc=0\n@@err=");
    }
}
"""


def _jdk() -> Path | None:
    for var in ("JDK_17", "JAVA_HOME"):
        home = os.environ.get(var)
        if home and (Path(home) / "bin" / "javac").is_file():
            return Path(home)
    return None


pytestmark = pytest.mark.skipif(CC is None or sys.platform == "win32", reason="needs a C compiler on a POSIX host")


@pytest.fixture(scope="module")
def oracle(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("mgetc")
    (tmp / "driver.c").write_text(DRIVER, encoding="utf-8")
    exe = tmp / "driver"
    subprocess.run([CC, "-std=c99", "-Wall", "-Werror", "-o", str(exe), str(tmp / "driver.c"), str(MODEL)], check=True)

    def run(step):
        r = subprocess.run([str(exe), step], capture_output=True, text=True, encoding="utf-8", timeout=60)
        return r.stdout.splitlines(), r.returncode, r.stderr.strip()

    return run


@pytest.fixture(scope="module")
def port(tmp_path_factory):
    jdk = _jdk()
    if jdk is None:
        pytest.skip("no JDK 17")
    tmp = tmp_path_factory.mktemp("mgetj")
    pkg = tmp / "src" / "p"
    (pkg / "cobolrt" / "le").mkdir(parents=True)
    for src in [*RT.glob("*.java"), RT / "le" / "Ceecond.java"]:
        text = src.read_text(encoding="utf-8").replace("__PACKAGE__", "p")
        (pkg / src.relative_to(RT.parent)).write_text(text, encoding="utf-8")
    (pkg / "Probe.java").write_text(PROBE, encoding="utf-8")
    classes = tmp / "classes"
    sources = map(str, pkg.rglob("*.java"))
    javac_run([str(jdk / "bin" / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(classes), *sources], check=True)

    def run(step, width=None):
        opts = [f"-Dwidth={width}"] if width else []
        java = [str(jdk / "bin" / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", *opts]
        r = subprocess.run(
            [*java, "-cp", str(classes), "p.Probe", step],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
            check=True,
        )
        lines = r.stdout.splitlines()
        return lines[:-2], int(lines[-2].split("=")[1]), lines[-1].split("=", 1)[1]

    return run


@pytest.mark.parametrize("name", list(OK))
def test_both_twins_write_the_same_stand_in_message(oracle, port, name):
    step, prefix = OK[name]
    rows, rc, err = oracle(step)
    assert (rc, err) == (0, "")
    assert port(step) == (rows, 0, "")
    area, ptr, fc = rows[0].split()
    text = bytes.fromhex(area).decode("latin-1")
    assert text == f"{prefix} Stand-in: IBM message text is not modelled.".ljust(80)
    assert ptr == "0" * 8  # the whole message is out
    assert fc == ("AA" if step.endswith("omit-fc") else "00") * 12  # CEE000


@pytest.mark.parametrize("name", list(REFUSED))
def test_both_twins_refuse_the_same_call_by_name(oracle, port, name):
    step, fragment = REFUSED[name]
    rows, rc, err = oracle(step)
    assert (rows, rc) == ([], 98) and err.startswith("CEEMGET: ") and fragment in err, err
    assert port(step) == (rows, rc, err)


@pytest.mark.parametrize(
    ("width", "fragment"),
    [("11 80 4 12", "condition token"), ("12 79 4 12", "80 characters"), ("12 80 2 12", "fullword"),
     ("12 80 4 11", "feedback code")],
)  # fmt: skip
def test_an_item_of_the_wrong_width_is_refused_by_name(port, width, fragment):
    rows, rc, err = port(OK["severity-3"][0], width)
    assert (rows, rc) == ([], 98) and fragment in err, err


# ---- the translator ---------------------------------------------------------------------------------------------
def _mget(call: str, decl: str = "01 MSG-PTR PIC S9(9) BINARY."):
    """A program making one CEEMGET call, msg_ptr declared as `decl`."""
    from test_det_epscsmrd_holes_5106 import _translated

    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. HNDL.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01 WS-PGM PIC X(8).", "01 CND PIC X(12).", "01 MSG-PART PIC X(80).", decl, "01 FC PIC X(12).",
             "PROCEDURE DIVISION.", "MAIN-PARA.", f"    {call}", "    STOP RUN."]  # fmt: skip
    return _translated("\n".join(" " * 7 + ln for ln in lines) + "\n")


def test_ceemget_translates_to_the_stand_in():
    res = _mget("CALL 'CEEMGET' USING CND MSG-PART MSG-PTR FC")
    assert res.stats["holes"] == [], res.stats["holes"]
    assert "cobolrt.le.Ceecond.mget(" in res.java


@pytest.mark.parametrize(
    ("call", "decl", "fragment"),
    [
        ("CALL 'CEEMGET' USING CND MSG-PART MSG-PTR", None, "4 items BY REFERENCE"),
        ("CALL 'CEEMGET' USING CND MSG-PART MSG-PTR OMITTED", None, "4 items BY REFERENCE"),
        ("CALL 'CEEMGET' USING CND BY CONTENT MSG-PART MSG-PTR FC", None, "4 items BY REFERENCE"),
        (
            "CALL 'CEEMGET' USING CND MSG-PART MSG-PTR FC",
            "01 MSG-PTR PIC S9(9) COMP-5.",
            "CALL CEEMGET: MSG-PTR holds ",
        ),
    ],
)
def test_what_the_stand_in_does_not_take_is_refused_by_name(call, decl, fragment):
    holes = _mget(call, *([decl] if decl else [])).stats["holes"]
    assert len(holes) == 1 and fragment in holes[0], holes
