"""#11114 (register L8): CEE3SRP / CEEMRCE, the LE resume-cursor pair, in the oracle's model (ceecond.c) and its Java twin
(cobolrt/le/Ceecond.java).

The same scenario vectors go through a C driver (standing in for GnuCOBOL) and a Java probe (standing in for the
translated program); each row's stdout, exit code (98 = refused by name) and refusal text must be equal. The rows
IBM documents are also pinned to its text: CEE3SRP gives CEE000 and a token; CEEMRCE gives CEE000, or CEE07V (severity 2,
message 255) for a token CEE3SRP never gave; a handler's result 10 resumes where the cursor was moved. Everything else
(CEEMRCE outside a handler, a freed point, a point of an earlier frame, a moved cursor nobody resumed at, CEE3SRP in a
handler, no frame source, omitted arguments) is refused by name. ASSUMED from the manuals; z/OS was not run.
The det translator does not reach the pair yet (SERVICE LABEL is the `le-recovery-point` refusal)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests" / "tools"))
sys.path.insert(0, str(HERE))
from javac_server import javac as javac_run  # noqa: E402 -- a javac that stays up: no JVM start a compile
from test_le_condition_oracle_8062 import CC, MODEL, tok  # noqa: E402 -- the C model and IBM's token layout

RT = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt"
CEE000 = "00" * 12

# argv after the scenario name: hN=R handler N sets result_code R; mN=K it calls CEEMRCE on token slot K; sN=1 it calls CEE3SRP
SCENARIOS = [
    ["no-frames"],
    ["set"],
    ["set-no-fc"],
    ["set-no-token"],
    ["resume", "h1=10", "m1=0"],
    ["two", "h1=10", "m1=0"],
    ["two", "h1=10", "m1=1"],
    ["percolate", "h2=20", "m2=0", "h1=10"],
    ["no-resume", "h1=20", "m1=0"],
    ["bogus", "h1=10", "m1=3"],
    ["outside"],
    ["freed", "h1=10", "m1=0"],
    ["earlier", "h1=10", "m1=0"],
    ["set-in-handler", "h1=10", "s1=1"],
    ["reset", "h1=10", "m1=0", "h2=10"],
    ["unmoved", "h1=10"],
]

DRIVER = r"""
#include <stdio.h>
#include <string.h>
typedef int (*gg_le_frames_fn)(void **, int);
void gg_le_set_frames(gg_le_frames_fn);
unsigned gg_le_resume_point(void);
int CEEHDLR(unsigned char *, unsigned char *, unsigned char *);
int CEESGL(unsigned char *, unsigned char *, unsigned char *);
int CEE3SRP(unsigned char *, unsigned char *);
int CEEMRCE(unsigned char *, unsigned char *);

static int A, B;
static void *live[2];
static int depth;
static int frames(void **chain, int max) { for (int i = 0; i < depth && i < max; i++) chain[i] = live[i]; return depth; }
static void in_b(void) { live[0] = &B; live[1] = &A; depth = 2; }
static void in_a(void) { live[0] = &A; depth = 1; }

static int answer[4], mrce[4], srp[4];
static unsigned char t[4][4], fc[12], hfc[12], tk[4];
static void hex(const char *tag, const unsigned char *b, int n) {
    printf("%s=", tag);
    for (int i = 0; i < n; i++) printf("%02X", b[i]);
    printf("\n");
}
static int run(int id, unsigned char *c, unsigned char *tt, unsigned char *rc, unsigned char *nc) {
    (void)c; (void)tt; (void)nc;
    printf("h%d\n", id);
    if (srp[id]) { CEE3SRP(t[2], hfc); }
    if (mrce[id] >= 0) { CEEMRCE(t[mrce[id]], hfc); hex("mrce-fc", hfc, 12); }
    if (answer[id]) memcpy(rc, &answer[id], 4);
    return 0;
}
#define H(n) static int h##n(unsigned char *c, unsigned char *x, unsigned char *r, unsigned char *y) { return run(n, c, x, r, y); }
H(1) H(2)
typedef int (*hp)(unsigned char *, unsigned char *, unsigned char *, unsigned char *);
static unsigned char P1[sizeof(hp)], P2[sizeof(hp)];

static void cond(unsigned char *c, int sev, int msg) {
    memset(c, 0, 12);
    c[1] = sev; c[2] = msg >> 8; c[3] = msg & 255; c[4] = 0x40 | (sev << 3); memcpy(c + 5, "USR", 3);
}
static void signal_(void) {
    unsigned char c[12];
    cond(c, 3, 9);
    CEESGL(c, NULL, fc);
    printf("resume=%u\n", gg_le_resume_point());
    hex("fc", fc, 12);
}

int main(int argc, char **argv) {
    hp f1 = h1, f2 = h2;
    memcpy(P1, &f1, sizeof f1); memcpy(P2, &f2, sizeof f2);
    for (int i = 0; i < 4; i++) mrce[i] = -1;
    t[3][3] = 99; /* a token CEE3SRP never gave */
    for (int i = 2; i < argc; i++) {
        int id, v;
        char k;
        if (sscanf(argv[i], "%c%d=%d", &k, &id, &v) == 3) { if (k == 'h') answer[id] = v; else if (k == 'm') mrce[id] = v; else srp[id] = v; }
    }
    const char *s = argv[1];
    if (strcmp(s, "no-frames") != 0) gg_le_set_frames(frames);
    in_a();
    if (!strcmp(s, "no-frames")) { CEE3SRP(t[0], fc); return 0; }
    if (!strcmp(s, "set")) { CEE3SRP(t[0], fc); hex("t0", t[0], 4); hex("fc", fc, 12); CEE3SRP(t[1], fc); hex("t1", t[1], 4); return 0; }
    if (!strcmp(s, "set-no-fc")) { CEE3SRP(t[0], NULL); hex("t0", t[0], 4); return 0; }
    if (!strcmp(s, "set-no-token")) { CEE3SRP(NULL, fc); return 0; }
    if (!strcmp(s, "resume") || !strcmp(s, "unmoved") || !strcmp(s, "no-resume") || !strcmp(s, "bogus") || !strcmp(s, "set-in-handler")) {
        CEEHDLR(P1, tk, fc); CEE3SRP(t[0], fc); signal_(); return 0;
    }
    if (!strcmp(s, "two")) { CEEHDLR(P1, tk, fc); CEE3SRP(t[0], fc); CEE3SRP(t[1], fc); signal_(); return 0; }
    if (!strcmp(s, "percolate")) { CEEHDLR(P1, tk, fc); CEE3SRP(t[0], fc); CEEHDLR(P2, tk, fc); signal_(); return 0; }
    if (!strcmp(s, "outside")) { CEE3SRP(t[0], fc); CEEMRCE(t[0], fc); return 0; }
    if (!strcmp(s, "freed")) { in_b(); CEE3SRP(t[0], fc); in_a(); CEEHDLR(P1, tk, fc); signal_(); return 0; }
    if (!strcmp(s, "earlier")) { CEE3SRP(t[0], fc); in_b(); CEEHDLR(P1, tk, fc); signal_(); return 0; }
    if (!strcmp(s, "reset")) { CEEHDLR(P1, tk, fc); CEE3SRP(t[0], fc); signal_(); CEEHDLR(P2, tk, fc); signal_(); return 0; }
    return 2;
}
"""

PROBE = r"""
package p;
import p.cobolrt.*;
import p.cobolrt.le.Ceecond;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

public class Probe {
    static final Object A = new Object(), B = new Object();
    static Object[] live;
    static final int[] answer = new int[4], mrce = new int[4], srp = new int[4];
    static Ceecond le;
    static StringBuilder out;
    static Storage[] ts = new Storage[4];
    static Storage fcs, hfcs;

    static Field item(Storage s) { return Field.alphanumeric(s, 0, s.bytes.length, false); }
    static String hex(byte[] b) { StringBuilder h = new StringBuilder(); for (byte x : b) h.append(String.format("%02X", x & 0xff)); return h.toString(); }

    static Ceecond.Handler h(int id) {
        return (c, t, rc, nc) -> {
            out.append("h" + id + "\n");
            if (srp[id] != 0) le.srp(item(ts[2]), item(hfcs));
            if (mrce[id] >= 0) { le.mrce(item(ts[mrce[id]]), item(hfcs)); out.append("mrce-fc=" + hex(hfcs.bytes) + "\n"); }
            if (answer[id] != 0) rc[0] = answer[id];
        };
    }

    static Storage cond(int sev, int msg) {
        Storage s = new Storage(12);
        s.bytes[1] = (byte) sev; s.bytes[2] = (byte) (msg >> 8); s.bytes[3] = (byte) msg; s.bytes[4] = (byte) (0x40 | (sev << 3));
        s.bytes[5] = 'U'; s.bytes[6] = 'S'; s.bytes[7] = 'R';
        return s;
    }

    static void signal() {
        le.sgl(item(cond(3, 9)), item(fcs));
        out.append("resume=" + le.resumePoint() + "\n");
        out.append("fc=" + hex(fcs.bytes) + "\n");
    }

    static int run(String[] argv) {
        Arrays.fill(answer, 0); Arrays.fill(mrce, -1); Arrays.fill(srp, 0);
        for (int i = 1; i < argv.length; i++) {
            int id = argv[i].charAt(1) - '0', v = Integer.parseInt(argv[i].substring(argv[i].indexOf('=') + 1));
            switch (argv[i].charAt(0)) { case 'h': answer[id] = v; break; case 'm': mrce[id] = v; break; default: srp[id] = v; }
        }
        for (int i = 0; i < 4; i++) ts[i] = new Storage(4);
        ts[3].bytes[3] = 99;
        fcs = new Storage(12); hfcs = new Storage(12);
        Storage tk = new Storage(4);
        Field fc = item(fcs);
        String s = argv[0];
        Ceecond.Handler p1 = h(1), p2 = h(2);
        le = new Ceecond(s.equals("no-frames") ? null : () -> live);
        live = new Object[] {A};
        try {
            switch (s) {
                case "no-frames": le.srp(item(ts[0]), fc); return 0;
                case "set": le.srp(item(ts[0]), fc); out.append("t0=" + hex(ts[0].bytes) + "\n"); out.append("fc=" + hex(fcs.bytes) + "\n"); le.srp(item(ts[1]), fc); out.append("t1=" + hex(ts[1].bytes) + "\n"); return 0;
                case "set-no-fc": le.srp(item(ts[0]), null); out.append("t0=" + hex(ts[0].bytes) + "\n"); return 0;
                case "set-no-token": le.srp(null, fc); return 0;
                case "resume": case "unmoved": case "no-resume": case "bogus": case "set-in-handler":
                    le.hdlr(p1, item(tk), fc); le.srp(item(ts[0]), fc); signal(); return 0;
                case "two": le.hdlr(p1, item(tk), fc); le.srp(item(ts[0]), fc); le.srp(item(ts[1]), fc); signal(); return 0;
                case "percolate": le.hdlr(p1, item(tk), fc); le.srp(item(ts[0]), fc); le.hdlr(p2, item(tk), fc); signal(); return 0;
                case "outside": le.srp(item(ts[0]), fc); le.mrce(item(ts[0]), fc); return 0;
                case "freed": live = new Object[] {B, A}; le.srp(item(ts[0]), fc); live = new Object[] {A}; le.hdlr(p1, item(tk), fc); signal(); return 0;
                case "earlier": le.srp(item(ts[0]), fc); live = new Object[] {B, A}; le.hdlr(p1, item(tk), fc); signal(); return 0;
                case "reset": le.hdlr(p1, item(tk), fc); le.srp(item(ts[0]), fc); signal(); le.hdlr(p2, item(tk), fc); signal(); return 0;
                default: return 2;
            }
        } catch (UnsupportedOperationException e) {
            err = e.getMessage();
            return 98;
        }
    }
    static String err = "";

    public static void main(String[] a) throws IOException {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        PrintStream o = new PrintStream(System.out, false, "UTF-8");
        for (String line; (line = in.readLine()) != null; ) {
            out = new StringBuilder(); err = "";
            int rc = run(line.split(" "));
            o.print(out); o.print("@@rc=" + rc + "\n@@err=" + err + "\n");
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
    p = subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=30)
    return [*p.stdout.splitlines(), f"@@rc={p.returncode}", f"@@err={p.stderr.strip()}"]


@pytest.fixture(scope="module")
def both(tmp_path_factory):
    d = tmp_path_factory.mktemp("ceecond_resume")
    (d / "driver.c").write_text(DRIVER, encoding="utf-8")
    subprocess.run(  # noqa: S603
        [CC, "-std=c99", "-Wall", "-Werror", "-o", str(d / "driver"), str(d / "driver.c"), str(MODEL)],
        check=True,
        capture_output=True,
        text=True,
    )
    pkg = d / "src/p/cobolrt"
    (pkg / "le").mkdir(parents=True)
    for f in RT.glob("*.java"):
        (pkg / f.name).write_text(f.read_text(encoding="utf-8").replace("__PACKAGE__", "p"), encoding="utf-8")
    twin = RT / "le" / "Ceecond.java"
    (pkg / "le" / twin.name).write_text(twin.read_text(encoding="utf-8").replace("__PACKAGE__", "p"), encoding="utf-8")
    (d / "src/p/Probe.java").write_text(PROBE, encoding="utf-8")
    jdk = _jdk()
    assert jdk is not None
    javac_run(
        [
            str(jdk / "javac"),
            "-encoding",
            "UTF-8",
            "-nowarn",
            "-d",
            str(d / "classes"),
            *map(str, (d / "src").rglob("*.java")),
        ],
        check=True,
    )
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
    trailing = rows.pop()
    assert trailing == [] and len(rows) == len(SCENARIOS)
    return d / "driver", dict(zip(map(tuple, SCENARIOS), rows, strict=True))


@pytest.mark.parametrize("args", SCENARIOS, ids=lambda a: " ".join(a))
def test_the_java_twin_is_the_oracle_model_row_for_row(both, args):
    exe, java = both
    assert java[tuple(args)] == _c(exe, args)


def refused(rows: list[str], what: str) -> bool:
    return rows[-2:] == ["@@rc=98", f"@@err={what} is not modelled"]


def test_the_pair_gives_ibms_documented_answers(both):
    _, java = both
    assert java[("set",)][:3] == ["t0=00000001", f"fc={CEE000}", "t1=00000002"]  # CEE3SRP: CEE000 and a token
    assert java[("resume", "h1=10", "m1=0")][:5] == ["h1", f"mrce-fc={CEE000}", "resume=1", f"fc={CEE000}", "@@rc=0"]
    assert java[("two", "h1=10", "m1=0")][2] == "resume=1" and java[("two", "h1=10", "m1=1")][2] == "resume=2"
    assert java[("bogus", "h1=10", "m1=3")][:4] == [
        "h1",
        f"mrce-fc={tok(2, 255)}",
        "resume=0",
        f"fc={CEE000}",
    ]  # CEE07V
    assert java[("percolate", "h2=20", "m2=0", "h1=10")][:4] == [
        "h2",
        f"mrce-fc={CEE000}",
        "h1",
        "resume=1",
    ]  # the cursor survives percolation
    assert java[("unmoved", "h1=10")][:2] == ["h1", "resume=0"]  # no CEEMRCE: after the CEESGL
    assert java[("reset", "h1=10", "m1=0", "h2=10")][-5:-2] == [
        "h2",
        "resume=0",
        f"fc={CEE000}",
    ]  # the cursor is per CEESGL


def test_everything_else_is_refused_by_name(both):
    _, java = both
    assert refused(java[("no-frames",)], "CEE3SRP: the caller's stack frame (no frame source for this runtime)")
    assert refused(java[("set-no-token",)], "CEE3SRP: an omitted resume_token")
    assert refused(java[("outside",)], "CEEMRCE: a call outside a condition handler")
    assert refused(java[("no-resume", "h1=20", "m1=0")], "CEESGL: a moved resume cursor that no handler resumed at")
    assert refused(
        java[("freed", "h1=10", "m1=0")], "CEEMRCE: a resume point whose stack frame has returned (IBM: unpredictable)"
    )
    assert refused(java[("earlier", "h1=10", "m1=0")], "CEESGL: resuming at a recovery point of an earlier stack frame")
    assert refused(java[("set-in-handler", "h1=10", "s1=1")], "CEE3SRP: setting a resume point inside a handler")


def test_the_translator_still_refuses_the_pair_by_name():
    """No SERVICE LABEL lowering exists: a translated program would resume after the CEESGL, not at the label."""
    from gitgalaxy.tools.cobol_to_java.det import dyncall

    assert all(n in dyncall.REFUSED_BY_NAME for n in ("CEEMRCE", "CEE3SRP"))
