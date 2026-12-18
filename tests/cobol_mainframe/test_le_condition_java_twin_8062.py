"""#8062 (register L8): the det runtime's Java twin of the LE condition model, cobolrt/le/Ceecond.java, against the oracle's
model, tests/equivalence/le_conditions/ceecond.c.

The scenarios are the ones test_le_condition_oracle_8062.py drives through a C driver; here the same argument vectors also
go through a Java probe that stands in for the translated program (it states the live frames, hands a handler per
PROCEDURE-POINTER, reads the feedback code). Each row's stdout, exit code (98 = refused by name) and refusal text must be
equal on both sides; a scenario the C side answers is additionally pinned to IBM's documented token (the C test pins the
rest). The Java side is not yet reached by the det translator: CEEHDLR / CEEHDLU / CEESGL stay refused in `det/dyncall.py`
until `SET ... TO ENTRY` and the call sites exist (L8, Remaining slices)."""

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
from test_le_condition_oracle_8062 import CC, DRIVER, MODEL, tok  # noqa: E402 -- the C driver and IBM's token layout

RT = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt"
CEE000, CEE069 = "00" * 12, tok(0, 201)

# the C driver's scenario vectors (argv after the program name)
SCENARIOS = [
    ["no-frames"],
    ["signal", "h1=10"],
    ["signal"],
    *[[f"fc-sev{s}"] for s in range(5)],
    ["frames", "h1=10"],
    ["frames", "h3=21", "h1=10"],
    ["frames", "h3=10"],
    ["frame-gone"],
    ["twice"],
    ["null-entry"],
    ["unregister"],
    ["unregister-other-frame"],
    ["hdlu-no-fc"],
    ["hdlr-no-fc-dup"],
    ["hdlr-no-fc"],
    *[[f"nofc-sev{s}"] for s in range(4)],
    ["mismatch"],
    ["nested", "h1=77"],
    # nested conditions: a CEESGL inside a handler
    ["signal", "g2=3", "h2=10"],
    ["signal", "g2=2"],
    ["signal", "g2=4", "h2=10"],
    ["frames", "g3=1", "h1=10"],
    ["frames", "g3=1", "h3=21", "h1=10"],
    ["frames", "g3=2", "h3=30", "n3=2", "h1=10"],
    ["signal", "g2=3", "g1=3", "h2=10"],
    *[["signal", f"h2={c}"] for c in ("60", "11", "33", "-1")],
    # promote (30 / 31 / 32): the new condition, the frames, the restart, the unhandled severity, the invalid forms
    ["frames", "h3=30", "n3=2", "h1=10"],
    ["frames", "h3=31", "n3=1", "h1=10"],
    ["frames", "h3=32", "s3=10", "n3=1"],
    ["frames", "h3=32", "s3=20", "n3=1", "h1=10"],
    ["signal", "h2=30", "n2=1"],
    ["signal", "h2=30", "n2=4"],
    *[["signal", f"h2={c}"] for c in ("30", "31", "32")],
    ["signal", "h2=30", "n2=i"],
    ["frames", "h3=32", "n3=1"],
    # a handler (un)registered inside a handler, on the handler's own frame
    ["signal", "x2=r3s", "h3=10", "h2=10"],
    ["signal-twice", "x2=r3s", "h3=10", "h2=10"],
    ["signal", "x2=r3r3s", "h3=10", "h2=10"],
    ["signal", "x2=n", "h2=10"],
    ["signal", "x2=r3u3s", "h2=10"],
    ["signal", "x2=u1", "h2=10"],
    ["frames", "x3=r2s", "h2=10", "h3=10"],
]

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
    static final int[] nest = new int[8], answer = new int[8], second = new int[8], newmode = new int[8], calls = new int[8];
    static Ceecond le;
    static final String[] script = new String[8];
    static final boolean[] ran = new boolean[8];
    static Ceecond.Handler[] ph;
    static final Object HF = new Object();
    static StringBuilder out;

    static Field item(Storage s) { return Field.alphanumeric(s, 0, s.bytes.length, false); }
    static String hex(byte[] b) { StringBuilder h = new StringBuilder(); for (byte x : b) h.append(String.format("%02X", x & 0xff)); return h.toString(); }

    static Ceecond.Handler h(int id) {
        return (c, t, rc, nc) -> {
            out.append(String.format("h%d preset=%d token=%s\n", id, rc[0], hex(t)));
            out.append("ctok=" + hex(c) + "\n");
            if (!ran[id] && script[id] != null) { ran[id] = true; runScript(id); }
            if (++calls[id] == 1 && nest[id] > 0) {
                Storage nf = new Storage(12);
                le.sgl(item(cond(nest[id] - 1, 60 + id)), item(nf));
                out.append("nfc=" + hex(nf.bytes) + "\n");
            }
            int ans = (calls[id] > 1 && second[id] != 0) ? second[id] : answer[id];
            if (ans != 0) rc[0] = ans;
            if (newmode[id] > 0) { Storage u = cond(newmode[id] - 1, 40 + id); System.arraycopy(u.bytes, 0, nc, 0, 12); }
            if (newmode[id] < 0) { Storage u = cond(1, 40 + id); System.arraycopy(u.bytes, 0, nc, 0, 12); nc[5] = (byte) 0xC9; nc[6] = (byte) 0xC2; nc[7] = (byte) 0xD4; }
            if (answer[id] == 77) { Storage s = new Storage(12); System.arraycopy(c, 0, s.bytes, 0, 12); le.sgl(item(s), item(new Storage(12))); }
        };
    }

    /** The handler is an activation: its registrations sit on a frame of its own, innermost for the script. */
    static void runScript(int id) {
        Object[] saved = live;
        live = new Object[saved.length + 1];
        live[0] = HF;
        System.arraycopy(saved, 0, live, 1, saved.length);
        Storage t = new Storage(4); t.bytes[3] = 9;
        Storage f = new Storage(12);
        String o = script[id];
        for (int i = 0; i < o.length(); i++) {
            char ch = o.charAt(i);
            if (ch == 'r') { le.hdlr(ph[o.charAt(++i) - '0'], item(t), item(f)); out.append("rfc=" + hex(f.bytes) + "\n"); }
            else if (ch == 'n') { le.hdlr(null, item(t), item(f)); out.append("rfc=" + hex(f.bytes) + "\n"); }
            else if (ch == 'u') { le.hdlu(ph[o.charAt(++i) - '0'], item(f)); out.append("ufc=" + hex(f.bytes) + "\n"); }
            else if (ch == 's') { Storage nf = new Storage(12); le.sgl(item(cond(2, 70 + id)), item(nf)); out.append("nfc=" + hex(nf.bytes) + "\n"); }
        }
        live = saved;
    }

    static Storage cond(int sev, int msg) {
        Storage s = new Storage(12);
        s.bytes[1] = (byte) sev; s.bytes[2] = (byte) (msg >> 8); s.bytes[3] = (byte) msg; s.bytes[4] = (byte) (0x40 | (sev << 3));
        s.bytes[5] = 'U'; s.bytes[6] = 'S'; s.bytes[7] = 'R';
        return s;
    }

    static int run(String[] argv) {
        Arrays.fill(nest, 0); Arrays.fill(answer, 0); Arrays.fill(second, 0); Arrays.fill(newmode, 0); Arrays.fill(calls, 0); Arrays.fill(script, null); Arrays.fill(ran, false);
        for (int i = 1; i < argv.length; i++) {
            int id = argv[i].charAt(1) - '0';
            String v = argv[i].substring(argv[i].indexOf('=') + 1);
            switch (argv[i].charAt(0)) {
                case 'h': answer[id] = Integer.parseInt(v); break;
                case 'g': nest[id] = v.charAt(0) - '0' + 1; break;
                case 'x': script[id] = argv[i].substring(3); break;
                case 's': second[id] = Integer.parseInt(v); break;
                default: newmode[id] = v.equals("i") ? -1 : v.charAt(0) - '0' + 1;
            }
        }
        String s = argv[0];
        Storage fcs = new Storage(12), toks = new Storage(4);
        toks.bytes[3] = 7;
        Field fc = item(fcs), tok = item(toks);
        Ceecond.Handler p1 = h(1), p2 = h(2), p3 = h(3);
        ph = new Ceecond.Handler[] {null, p1, p2, p3};
        le = new Ceecond(s.equals("no-frames") ? null : () -> live);
        live = new Object[] {A};
        try {
            switch (s) {
                case "no-frames": le.hdlr(p1, tok, fc); return 0;
                case "signal": le.hdlr(p1, tok, fc); le.hdlr(p2, tok, fc); le.sgl(item(cond(3, 9)), fc); out.append("fc=" + hex(fcs.bytes) + "\n"); return 0;
                case "frames":
                    le.hdlr(p1, tok, fc); live = new Object[] {B, A}; le.hdlr(p2, tok, fc); le.hdlr(p3, tok, fc);
                    le.sgl(item(cond(2, 9)), fc); out.append("fc=" + hex(fcs.bytes) + "\n"); return 0;
                case "frame-gone":
                    live = new Object[] {B, A}; le.hdlr(p2, tok, fc); live = new Object[] {A};
                    le.sgl(item(cond(3, 9)), fc); out.append("fc=" + hex(fcs.bytes) + "\n"); return 0;
                case "twice":
                    le.hdlr(p1, tok, fc); out.append("fc1=" + hex(fcs.bytes) + "\n"); le.hdlr(p1, tok, fc); out.append("fc2=" + hex(fcs.bytes) + "\n");
                    le.sgl(item(cond(1, 9)), fc); out.append("fc=" + hex(fcs.bytes) + "\n"); return 0;
                case "null-entry": le.hdlr(null, tok, fc); out.append("fc=" + hex(fcs.bytes) + "\n"); return 0;
                case "unregister":
                    le.hdlu(p1, fc); out.append("fc1=" + hex(fcs.bytes) + "\n"); le.hdlr(p1, tok, fc); le.hdlu(p1, fc); out.append("fc2=" + hex(fcs.bytes) + "\n");
                    le.sgl(item(cond(3, 9)), fc); out.append("fc=" + hex(fcs.bytes) + "\n"); return 0;
                case "unregister-other-frame":
                    le.hdlr(p1, tok, fc); live = new Object[] {B, A}; le.hdlu(p1, fc); out.append("fc=" + hex(fcs.bytes) + "\n"); return 0;
                case "hdlu-no-fc": le.hdlu(p1, null); return 0;
                case "hdlr-no-fc-dup": le.hdlr(p1, tok, null); le.hdlr(p1, tok, null); return 0;
                case "hdlr-no-fc": le.hdlr(p1, tok, null); out.append("ok\n"); return 0;
                case "mismatch": { Storage c = cond(3, 9); c.bytes[1] = 1; le.sgl(item(c), fc); return 0; }
                case "signal-twice":
                    le.hdlr(p1, tok, fc); le.hdlr(p2, tok, fc);
                    le.sgl(item(cond(3, 9)), fc); out.append("fc=" + hex(fcs.bytes) + "\n"); le.sgl(item(cond(3, 9)), fc); out.append("fc=" + hex(fcs.bytes) + "\n"); return 0;
                case "nested": le.hdlr(p1, tok, fc); le.sgl(item(cond(1, 9)), fc); return 0;
                default:
                    if (s.startsWith("nofc-sev")) { le.sgl(item(cond(s.charAt(8) - '0', 9)), null); out.append("resumed\n"); return 0; }
                    if (s.startsWith("fc-sev")) { le.sgl(item(cond(s.charAt(6) - '0', 9)), fc); out.append("fc=" + hex(fcs.bytes) + "\n"); return 0; }
                    return 2;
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
    err = p.stderr.strip()
    return [*p.stdout.splitlines(), f"@@rc={p.returncode}", f"@@err={err}"]


@pytest.fixture(scope="module")
def both(tmp_path_factory):
    d = tmp_path_factory.mktemp("ceecond_twin")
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
    tail = rows.pop()
    assert tail == [] and len(rows) == len(SCENARIOS)
    return d / "driver", dict(zip(map(tuple, SCENARIOS), rows, strict=True))


@pytest.mark.parametrize("args", SCENARIOS, ids=lambda a: " ".join(a))
def test_the_java_twin_is_the_oracle_model_row_for_row(both, args):
    exe, java = both
    assert java[tuple(args)] == _c(exe, args)


def test_the_twin_gives_ibms_documented_answers(both):
    _, java = both
    assert java[("fc-sev3",)][0] == f"fc={CEE069}"  # Table 34: unhandled, with an fc: CEE069 and resume
    assert java[("signal", "h1=10")][-3] == f"fc={CEE000}"  # resumed by a handler (assumed CEE000, L8)
    assert java[("twice",)][0] == f"fc1={CEE000}" and java[("twice",)][1] == f"fc2={tok(1, 256)}"  # CEE080
    assert java[("null-entry",)][0] == f"fc={tok(3, 257)}"  # CEE081
    assert java[("unregister",)][0] == f"fc1={tok(1, 252)}"  # CEE07S
    assert java[("nofc-sev3",)][-2:] == [
        "@@rc=98",
        "@@err=CEESGL: an unhandled condition promoted to T_I_U (thread termination) is not modelled",
    ]


def test_the_twin_is_not_reached_by_the_translator_yet():
    """The three services stay refused by name until the call sites and SET ... TO ENTRY exist: the twin is no proof."""
    from gitgalaxy.tools.cobol_to_java.det import dyncall

    assert all(n in dyncall.REFUSED_BY_NAME for n in ("CEEHDLR", "CEEHDLU", "CEESGL"))
    assert "Ceecond" not in (ROOT / "gitgalaxy/tools/cobol_to_java/det/cics_common.py").read_text(encoding="utf-8")
