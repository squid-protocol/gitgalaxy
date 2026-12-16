"""#11114 (register L8): CEECMI, the det runtime's cobolrt/le/Ceecond.java against the oracle's twin in
tests/equivalence/le_conditions/ceecond.c.

Each scenario is a list of calls made in one process, through a C driver linked with the oracle's model and through a
Java probe that stands in for the translated program. After each call the token and fc bytes, and at the end the exit
code (98 = refused by name) and refusal text, must be equal on both sides. Item widths are the Java side's alone (C sees
addresses). The translator emits the call from `gen.le_call`, with the other Ceecond services."""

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

# A step is kind:seq:length[:option]. kind: new (a case-1 token with no instance information), keep (the token as the
# call before left it), other (a second new token in a second slot), back (the first slot again), cee000, case2,
# foreign (an instance id never issued), negative (I_S_info with its high bit set). option: omit-token, omit-seq,
# omit-data, omit-fc.
OK = {
    "first": ["new:1:8"],
    "same-and-next-sequence-keep-the-id": ["new:1:8", "keep:1:8", "keep:2:0"],
    "a-second-token-has-its-own-id": ["new:1:8", "other:1:8", "back:2:8", "other:2:8"],
    "lengths-0-and-254": ["new:1:0", "keep:2:254"],
    "a-large-sequence-number": ["new:2147483647:8"],
    "an-omitted-fc": ["new:1:8:omit-fc"],
}
REFUSED = {
    "cee000": (["cee000:1:8"], "not a case-1"),
    "case-2": (["case2:1:8"], "not a case-1"),
    "foreign-id": (["foreign:1:8"], "did not issue"),
    "foreign-id-after-one-issued": (["new:1:8", "foreign:1:8"], "did not issue"),
    "high-bit-id": (["negative:1:8"], "did not issue"),
    "sequence-0": (["new:0:8"], "below 1"),
    "sequence-negative": (["new:-1:8"], "below 1"),
    "length-255": (["new:1:255"], "254 bytes"),
    "length-negative": (["new:1:-1"], "254 bytes"),
    "omitted-token": (["new:1:8:omit-token"], "condition token"),
    "omitted-seq": (["new:1:8:omit-seq"], "sequence number"),
    "omitted-data": (["new:1:8:omit-data"], "insert data"),
}

DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int CEECMI(unsigned char *, unsigned char *, unsigned char *, unsigned char *);
static void hex(const unsigned char *p) { for (int i = 0; i < 12; i++) printf("%02X", p[i]); }
int main(int argc, char **argv) {
    unsigned char slot[2][12], seq[4], data[256], fc[12];
    int cur = 0;
    memset(slot, 0, sizeof slot);
    for (int a = 1; a < argc; a++) {
        char kind[16] = "", opt[16] = "";
        long s = 0;
        int len = 0;
        sscanf(argv[a], "%15[^:]:%ld:%d:%15s", kind, &s, &len, opt);
        if (!strcmp(kind, "other")) cur = 1;
        if (!strcmp(kind, "back")) cur = 0;
        unsigned char *t = slot[cur];
        if (strcmp(kind, "keep") && strcmp(kind, "back") && !(cur == 1 && !strcmp(kind, "other") && t[4])) {
            static const unsigned char fresh[12] = {0, 3, 1, 24, 0x59, 0xC9, 0xC7, 0xE9, 0, 0, 0, 0};
            memcpy(t, fresh, 12);
            if (!strcmp(kind, "cee000")) memset(t, 0, 12);
            if (!strcmp(kind, "case2")) t[4] = 0x99;
            if (!strcmp(kind, "foreign")) t[11] = 99;
            if (!strcmp(kind, "negative")) t[8] = 0x80;
        }
        for (int i = 0; i < 4; i++) seq[i] = (unsigned char)((unsigned long)s >> (24 - 8 * i));
        memset(data, 0x40, sizeof data);
        data[0] = (unsigned char)(len >> 8);
        data[1] = (unsigned char)len;
        memset(fc, 0xAA, 12);
        CEECMI(strcmp(opt, "omit-token") ? t : NULL, strcmp(opt, "omit-seq") ? seq : NULL,
               strcmp(opt, "omit-data") ? data : NULL, strcmp(opt, "omit-fc") ? fc : NULL);
        hex(t);
        printf(" ");
        hex(fc);
        printf("\n");
    }
    return 0;
}
"""

# the same steps; `width` (token seq data fc byte counts) is the Java side's own
PROBE = r"""
package p;
import p.cobolrt.*;
import p.cobolrt.le.Ceecond;

public class Probe {
    static Field item(Storage s) { return Field.alphanumeric(s, 0, s.bytes.length, false); }
    static String hex(byte[] b) { StringBuilder x = new StringBuilder(); for (int i = 0; i < 12; i++) x.append(String.format("%02X", b[i] & 0xff)); return x.toString(); }

    public static void main(String[] a) {
        String[] w = System.getProperty("width", "12 4 256 12").split(" ");
        Storage[] slot = {new Storage(Integer.parseInt(w[0])), new Storage(Integer.parseInt(w[0]))};
        int cur = 0;
        for (String step : a) {
            String[] v = step.split(":");
            String kind = v[0], opt = v.length > 3 ? v[3] : "";
            if (kind.equals("other")) cur = 1;
            if (kind.equals("back")) cur = 0;
            byte[] t = slot[cur].bytes;
            if (!kind.equals("keep") && !kind.equals("back") && !(cur == 1 && kind.equals("other") && t[4] != 0)) {
                byte[] fresh = {0, 3, 1, 24, 0x59, (byte) 0xC9, (byte) 0xC7, (byte) 0xE9, 0, 0, 0, 0};
                if (kind.equals("cee000")) fresh = new byte[12];
                if (kind.equals("case2")) fresh[4] = (byte) 0x99;
                if (kind.equals("foreign")) fresh[11] = 99;
                if (kind.equals("negative")) fresh[8] = (byte) 0x80;
                System.arraycopy(fresh, 0, t, 0, Math.min(12, t.length));
            }
            int s = (int) Long.parseLong(v[1]), len = Integer.parseInt(v[2]);
            Storage seq = new Storage(Integer.parseInt(w[1])), data = new Storage(Integer.parseInt(w[2]));
            Storage fc = new Storage(Integer.parseInt(w[3]));
            for (int i = 0; i < seq.bytes.length; i++) seq.bytes[i] = (byte) (s >> (8 * (seq.bytes.length - 1 - i)));
            java.util.Arrays.fill(data.bytes, (byte) 0x40);
            if (data.bytes.length > 1) { data.bytes[0] = (byte) (len >> 8); data.bytes[1] = (byte) len; }
            java.util.Arrays.fill(fc.bytes, (byte) 0xAA);
            try {
                Ceecond.cmi(opt.equals("omit-token") ? null : item(slot[cur]), opt.equals("omit-seq") ? null : item(seq),
                        opt.equals("omit-data") ? null : item(data), opt.equals("omit-fc") ? null : item(fc));
            } catch (UnsupportedOperationException e) {
                System.out.println("@@rc=98\n@@err=" + e.getMessage());
                return;
            }
            System.out.println(hex(t) + " " + hex(fc.bytes));
        }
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
    tmp = tmp_path_factory.mktemp("cmic")
    (tmp / "driver.c").write_text(DRIVER, encoding="utf-8")
    exe = tmp / "driver"
    subprocess.run([CC, "-std=c99", "-Wall", "-Werror", "-o", str(exe), str(tmp / "driver.c"), str(MODEL)], check=True)

    def run(steps):
        r = subprocess.run([str(exe), *steps], capture_output=True, text=True, encoding="utf-8", timeout=60)
        return r.stdout.splitlines(), r.returncode, r.stderr.strip()

    return run


@pytest.fixture(scope="module")
def port(tmp_path_factory):
    jdk = _jdk()
    if jdk is None:
        pytest.skip("no JDK 17")
    tmp = tmp_path_factory.mktemp("cmij")
    pkg = tmp / "src" / "p"
    (pkg / "cobolrt" / "le").mkdir(parents=True)
    for src in [*RT.glob("*.java"), RT / "le" / "Ceecond.java"]:
        text = src.read_text(encoding="utf-8").replace("__PACKAGE__", "p")
        (pkg / src.relative_to(RT.parent)).write_text(text, encoding="utf-8")
    (pkg / "Probe.java").write_text(PROBE, encoding="utf-8")
    classes = tmp / "classes"
    javac_run(
        [
            str(jdk / "bin" / "javac"),
            "-encoding",
            "UTF-8",
            "-nowarn",
            "-d",
            str(classes),
            *map(str, pkg.rglob("*.java")),
        ],
        check=True,
    )

    def run(steps, width=None):
        opts = [f"-Dwidth={width}"] if width else []
        r = subprocess.run(
            [
                str(jdk / "bin" / "java"),
                "-Dfile.encoding=UTF-8",
                "-Dstdout.encoding=UTF-8",
                *opts,
                "-cp",
                str(classes),
                "p.Probe",
                *steps,
            ],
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
def test_both_twins_give_the_same_token_and_fc(oracle, port, name):
    rows, rc, err = oracle(OK[name])
    assert (rc, err, len(rows)) == (0, "", len(OK[name]))
    assert port(OK[name]) == (rows, 0, "")


def test_the_instance_id_is_a_serial_kept_by_its_token(oracle):
    rows, _, _ = oracle(OK["a-second-token-has-its-own-id"])
    tokens = [r.split()[0] for r in rows]
    assert [t[16:] for t in tokens] == ["00000001", "00000002", "00000001", "00000002"]
    assert {t[:16] for t in tokens} == {"0003011859C9C7E9"}  # the rest of the token is untouched
    assert {r.split()[1] for r in rows} == {"0" * 24}  # CEE000


@pytest.mark.parametrize("name", list(REFUSED))
def test_both_twins_refuse_the_same_call_by_name(oracle, port, name):
    steps, fragment = REFUSED[name]
    rows, rc, err = oracle(steps)
    assert rc == 98 and err.startswith("CEECMI: ") and fragment in err, err
    assert len(rows) == len(steps) - 1
    assert port(steps) == (rows, rc, err)


@pytest.mark.parametrize(
    ("width", "steps", "fragment"),
    [
        ("11 4 256 12", ["new:1:8"], "condition token"),
        ("12 2 256 12", ["new:1:8"], "fullword"),
        ("12 4 1 12", ["new:1:8"], "insert data"),
        ("12 4 82 11", ["new:1:8"], "feedback code"),
        ("12 4 82 12", ["new:1:81"], "longer than its item"),
    ],
)
def test_an_item_of_the_wrong_width_is_refused_by_name(port, width, steps, fragment):
    rows, rc, err = port(steps, width)
    assert (rows, rc) == ([], 98) and fragment in err, err


# ---- the translator ---------------------------------------------------------------------------------------------
def _cmi(call: str = "CALL 'CEECMI' USING CND SEQ-NO VSTRING FC", replaced: str = "01 SEQ-NO PIC S9(9) BINARY."):
    """A program making one CEECMI call, the sequence number declared as `replaced`."""
    from test_det_epscsmrd_holes_5106 import _translated

    lines = ["IDENTIFICATION DIVISION.", "PROGRAM-ID. HNDL.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
             "01 WS-PGM PIC X(8).", "01 CND PIC X(12).", replaced, "01 VSTRING.",
             "   05 VLEN PIC S9(4) BINARY.", "   05 VDATA PIC X(80).", "01 FC PIC X(12).",
             "PROCEDURE DIVISION.", "MAIN-PARA.", *(f"    {s}" for s in call.split("|")), "    STOP RUN."]  # fmt: skip
    return _translated("\n".join(" " * 7 + ln for ln in lines) + "\n")


@pytest.mark.parametrize(
    "call",
    ["CALL 'CEECMI' USING CND SEQ-NO VSTRING FC", "MOVE 'CEECMI' TO WS-PGM|CALL WS-PGM USING CND SEQ-NO VSTRING FC"],
)
def test_ceecmi_translates_to_the_stand_in(call):
    res = _cmi(call)
    assert res.stats["holes"] == [], res.stats["holes"]
    assert "cobolrt.le.Ceecond.cmi(" in res.java


@pytest.mark.parametrize(
    ("call", "decl", "fragment"),
    [
        ("CALL 'CEECMI' USING CND SEQ-NO VSTRING", None, "4 items BY REFERENCE"),
        ("CALL 'CEECMI' USING CND SEQ-NO VSTRING OMITTED", None, "4 items BY REFERENCE"),
        ("CALL 'CEECMI' USING CND BY CONTENT SEQ-NO VSTRING FC", None, "4 items BY REFERENCE"),
        (None, "01 SEQ-NO PIC S9(9) COMP-5.", "CALL CEECMI: SEQ-NO holds "),
    ],
)
def test_what_the_stand_in_does_not_take_is_refused_by_name(call, decl, fragment):
    args = {k: v for k, v in (("call", call), ("replaced", decl)) if v}
    holes = _cmi(**args).stats["holes"]
    assert len(holes) == 1 and fragment in holes[0], holes
