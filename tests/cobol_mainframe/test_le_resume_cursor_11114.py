"""#11114 (register L8): CEE3SRP / CEEMRCE, the LE resume-cursor pair, in the oracle's model (ceecond.c) and its Java twin
(cobolrt/le/Ceecond.java).

The same scenario vectors go through a C driver (standing in for GnuCOBOL) and a Java probe (standing in for the
translated program); each row's stdout, exit code (98 = refused by name) and refusal text must be equal. The rows
IBM documents are also pinned to its text: CEE3SRP gives CEE000 and a token; CEEMRCE gives CEE000, or CEE07V (severity 2,
message 255) for a token CEE3SRP never gave; a handler's result 10 resumes where the cursor was moved. Everything else
(CEEMRCE outside a handler, a freed point, a point of an earlier frame, a moved cursor nobody resumed at, CEE3SRP in a
handler, no frame source, omitted arguments) is refused by name. ASSUMED from the manuals; z/OS was not run.
The det-port rows at the end translate `CALL 'CEE3SRP'` / `SERVICE LABEL` / `CALL 'CEEMRCE'` (DBB epscsmrd's EPSCSMRO
shape), compile the Java and run it; GnuCOBOL has no SERVICE LABEL, so their expected output is IBM's text (ASSUMED)."""

from __future__ import annotations

import atexit
import os
import re
import shutil
import subprocess
import sys
import tempfile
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
PKG = "t"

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


# -- the det port: CEE3SRP + SERVICE LABEL as a paragraph a CEESGL goes to when a handler resumed there -------------
# The class: every way a resume can reach a label (same paragraph, a PERFORMed one, two labels, after a percolation),
# every way it does not (no CEEMRCE, a token CEE3SRP never gave) and every shape that is refused by name.

_DATA = ["WORKING-STORAGE SECTION.", "01 ROUTINE PROCEDURE-POINTER.", "01 PERC PROCEDURE-POINTER.",
         "01 TOK PIC X(4).", "01 TOK1 PIC X(4).", "01 TOK2 PIC X(4).", "01 FC PIC X(12).", "01 CND PIC X(12).",
         "01 N1 PIC 9 VALUE 0.", "01 N2 PIC 9 VALUE 0."]  # fmt: skip
_SIGNAL = "CALL 'CEESGL' USING CND OMITTED FC"


_PARAGRAPHS = ("MAIN-PARA.", "RAISE-IT.", "SETIT.", "HANDLE-EVENT.", "HANDLE-EXIT.", "DRIVE-IT.")


def _point(n: int) -> list[str]:
    """Recovery point n, then a count of the times control has stood there; the second time ends the run."""
    return [f"CALL 'CEE3SRP' USING TOK{n} FC", "SERVICE LABEL", f"ADD 1 TO N{n}", f"DISPLAY 'P{n}=' N{n}",
            f"IF N{n} > 1 STOP RUN END-IF"]  # fmt: skip


def _register(token: str = "TOK1", routine: str = "ROUTINE", entry: str = "HAND") -> list[str]:
    return [f"SET {routine} TO ENTRY '{entry}'", f"CALL 'CEEHDLR' USING {routine} {token} FC"]


def _source(name: str, data: list[str], body: list[str], using: str = "") -> list[str]:
    lines = ["IDENTIFICATION DIVISION.", f"PROGRAM-ID. {name}.", "DATA DIVISION.", *data,
             f"PROCEDURE DIVISION{using}."]  # fmt: skip
    lines += [s if s in _PARAGRAPHS else f"    {s}" for s in body]
    assert all(len(ln) <= 65 for ln in lines), [ln for ln in lines if len(ln) > 65]  # fixed form: column 72
    return [*lines, f"END PROGRAM {name}."]


def _handler(name: str, result: int, move_cursor: bool) -> list[str]:
    data = ["WORKING-STORAGE SECTION.", "01 MFC PIC X(12).", "LINKAGE SECTION.", "01 A PIC X(12).",
            "01 B PIC X(4).", "01 C PIC S9(9) BINARY.", "01 D PIC X(12)."]  # fmt: skip
    body = [f"DISPLAY '{name}'"]
    if move_cursor:
        body += ["CALL 'CEEMRCE' USING B MFC", "IF MFC = LOW-VALUES", "DISPLAY 'MOVED'", "ELSE",
                 "DISPLAY 'CEE07V'", "END-IF"]  # fmt: skip
    return _source(name, data, [*body, f"MOVE {result} TO C", "GOBACK."], " USING A B C D")


def _translate(progs: list[list[str]], style: str = "dispatch"):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    tmp = Path(tempfile.mkdtemp(prefix="t11114r"))
    atexit.register(shutil.rmtree, tmp, True)
    (tmp / "HNDL.cbl").write_text("".join(" " * 7 + ln + "\n" for prog in progs for ln in prog))
    project = tmp / "project"
    (project / "src/main/java" / PKG / "service").mkdir(parents=True)
    r = P.translate(tmp / "HNDL.cbl", [], "public class HndlService {\n}\n", PKG, None, project, style=style)
    return r, tmp


def _holes(progs: list[list[str]]) -> list[str]:
    from gitgalaxy.tools.cobol_to_java.det.bll import Refused

    try:
        r, _ = _translate(progs)
    except Refused as e:  # the program the recovery point is in is refused whole
        return [str(e)]
    return [h for x in (r, *r.extra) for h in x.stats["holes"]]


def _run_port(progs: list[list[str]], style: str) -> subprocess.CompletedProcess:
    from gitgalaxy.tools.cobol_to_java.det import program as P

    r, work = _translate(progs, style)
    assert [h for x in (r, *r.extra) for h in x.stats["holes"]] == []
    src = work / "java"
    files = {f"{PKG}/service/{x.service}.java": x.java.replace("import org.springframework.stereotype.Service;\n", "")
             .replace("@Service\n", "") for x in (r, *r.extra)}  # fmt: skip
    files |= {f"{PKG}/{k}": v for k, v in P.runtime_files(PKG, batch=False).items()
              if not k.startswith("cobolrt/cics/")}  # fmt: skip
    files["org/springframework/beans/factory/ObjectProvider.java"] = (
        "package org.springframework.beans.factory;\npublic interface ObjectProvider<T> { T getObject(); }\n")  # fmt: skip
    files.setdefault(f"{PKG}/call/CobolRef.java", (
        f"package {PKG}.call;\npublic final class CobolRef<T> {{ private T v; public CobolRef(T v) {{ this.v = v; }}"
        " public static <T> CobolRef<T> of(T v) { return new CobolRef<>(v); } public T get() { return v; }"
        " public void set(T v) { this.v = v; } }\n"))  # fmt: skip
    files[f"{PKG}/entity/vsam/CobolRecords.java"] = (
        f"package {PKG}.entity.vsam;\npublic final class CobolRecords {{ public static java.nio.charset.Charset "
        "charset() { return java.nio.charset.StandardCharsets.ISO_8859_1; } }\n")  # fmt: skip
    wired = re.search(r"public HndlService\(([^)]*)\)", r.java)
    args = ", ".join(f"() -> new {PKG}.service.{cls}()"
                     for cls in re.findall(r"ObjectProvider<(\w+)>", wired.group(1) if wired else ""))  # fmt: skip
    files["Main.java"] = (f"public class Main {{ public static void main(String[] a) {{ "
                          f"new {PKG}.service.HndlService({args}).runProgram(); }} }}\n")  # fmt: skip
    for rel, text in files.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text(text, encoding="utf-8")
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(work / "classes"),
               *sorted(str(f) for f in src.rglob("*.java"))], check=True)  # fmt: skip
    return subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",  # noqa: S603
                           str(work / "classes"), "Main"], capture_output=True, text=True, encoding="utf-8", check=False)  # fmt: skip


_MOVES = [_handler("HAND", 10, True)]
_PORT = {
    # signalled in the recovery point's own paragraph; signalled in a PERFORMed one (the GO TO leaves the PERFORM)
    "same_paragraph": (["MAIN-PARA.", *_point(1), *_register(), _SIGNAL, "DISPLAY 'AFTER'", "STOP RUN."], _MOVES,
                       ["P1=1", "HAND", "MOVED", "P1=2"]),
    "performed": (["MAIN-PARA.", *_point(1), *_register(), "PERFORM RAISE-IT", "DISPLAY 'AFTER'", "STOP RUN.",
                   "RAISE-IT.", f"{_SIGNAL}.", "DISPLAY 'NEVER'."], _MOVES, ["P1=1", "HAND", "MOVED", "P1=2"]),
    # two points: the handler resumes at the one whose token CEEHDLR was given
    "first_of_two": (["MAIN-PARA.", *_point(1), *_point(2), *_register("TOK1"), _SIGNAL, "STOP RUN."], _MOVES,
                     ["P1=1", "P2=1", "HAND", "MOVED", "P1=2"]),
    "second_of_two": (["MAIN-PARA.", *_point(1), *_point(2), *_register("TOK2"), _SIGNAL, "STOP RUN."], _MOVES,
                      ["P1=1", "P2=1", "HAND", "MOVED", "P2=2"]),
    # the newest handler percolates (20); the one below moves the cursor
    "percolated": (["MAIN-PARA.", *_point(1), *_register(), *_register("TOK1", "PERC", "PERCO"), _SIGNAL,
                    "STOP RUN."], [*_MOVES, _handler("PERCO", 20, False)], ["P1=1", "PERCO", "HAND", "MOVED", "P1=2"]),
    # result 10 with the cursor unmoved resumes after the CEESGL
    "not_moved": (["MAIN-PARA.", *_point(1), *_register(), _SIGNAL, "DISPLAY 'AFTER'", "STOP RUN."],
                  [_handler("HAND", 10, False)], ["P1=1", "HAND", "AFTER"]),
    # a token CEE3SRP never gave (registered before any point wrote it): CEE07V, cursor unmoved
    "no_such_token": (["MAIN-PARA.", "MOVE 'ZZZZ' TO TOK", *_register("TOK"), *_point(1), _SIGNAL,
                       "DISPLAY 'AFTER'", "STOP RUN."], _MOVES, ["P1=1", "HAND", "CEE07V", "AFTER"]),
}  # fmt: skip


def _arm_point(n: int = 1) -> list[str]:
    """Recovery point n as it stands inside a statement: no period, and a STOP RUN the second time."""
    return [f"CALL 'CEE3SRP' USING TOK{n} FC", "SERVICE LABEL", f"ADD 1 TO N{n}", f"DISPLAY 'P{n}=' N{n}",
            f"IF N{n} > 1 STOP RUN END-IF"]  # fmt: skip


def _nested(opening: list[str], closing: list[str], signal: list[str] | None = None) -> list[str]:
    """A point inside a statement, the statement's own flow, then a signal after it."""
    # the handler is registered after the statement: its token is what CEE3SRP wrote there
    return ["MAIN-PARA.", *opening, *_arm_point(), "DISPLAY 'lower Case'", *closing, *_register(),
            "DISPLAY 'AFTER'", "IF N1 < 2", *(signal or [_SIGNAL]), "END-IF", "STOP RUN."]  # fmt: skip


# the recovery point one level inside an EVALUATE arm or an IF branch: a resume runs the rest of the arm, then what
# follows the statement (the other arms are not run again)
_ARM = ["P1=1", "lower", "Case", "AFTER", "HAND", "MOVED", "P1=2"]
_PORT |= {
    "first_arm": (_nested(["EVALUATE N1", "WHEN 0"], ["WHEN 1", "DISPLAY 'OTHER'", "END-EVALUATE"]), _MOVES, _ARM),
    "middle_arm": (_nested(["EVALUATE N1", "WHEN 5", "DISPLAY 'NO'", "WHEN 0"],
                           ["WHEN OTHER", "DISPLAY 'OTHER'", "END-EVALUATE"]), _MOVES, _ARM),
    "last_arm": (_nested(["EVALUATE N1", "WHEN 0"], ["END-EVALUATE."]), _MOVES, _ARM),
    "then_branch": (_nested(["IF N1 = 0"], ["ELSE", "DISPLAY 'OTHER'", "END-IF"]), _MOVES, _ARM),
    "else_branch": (_nested(["IF N1 = 1", "DISPLAY 'NO'", "ELSE"], ["END-IF"],
                            ["PERFORM RAISE-IT"])[:-1] + ["STOP RUN.", "RAISE-IT.", f"{_SIGNAL}."], _MOVES, _ARM),
    # never resumed: the statement runs once, as written
    "arm_not_resumed": (["MAIN-PARA.", "EVALUATE N1", "WHEN 0", *_arm_point(), "DISPLAY 'TAIL'", "WHEN 1",
                         "DISPLAY 'OTHER'", "END-EVALUATE", "DISPLAY 'AFTER'", "STOP RUN."], _MOVES,
                        ["P1=1", "TAIL", "AFTER"]),
    # the point's paragraph starts a THRU range: set on the first pass, resumed from a signal on the second
    "thru_start": (["MAIN-PARA.", "PERFORM HANDLE-EVENT THRU HANDLE-EXIT 2 TIMES",
                    "DISPLAY 'DONE'", "STOP RUN.", "HANDLE-EVENT.", "ADD 1 TO N2", "EVALUATE N2", "WHEN 1",
                    *_arm_point(), "DISPLAY 'SET'", "WHEN 2", *_register(), _SIGNAL, "DISPLAY 'NEVER'", "END-EVALUATE.",
                    "HANDLE-EXIT.", "EXIT."], _MOVES, ["P1=1", "SET", "HAND", "MOVED", "P1=2"]),
}  # fmt: skip


@pytest.mark.slow(reason="translates, javac-compiles and runs a program (#11114)")
@pytest.mark.parametrize("style", ["dispatch", "structured"])
def test_a_resume_inside_an_xml_parse_processing_procedure(style):
    """EPSCSMRI's shape: the point is set in a WHEN arm on the first event of PROCESSING PROCEDURE p THRU q, and a
    later event of the same parse signals."""
    data = [*_DATA, "01 DOC PIC X(12) VALUE '<a><b/></a>'."]
    body = ["MAIN-PARA.", "XML PARSE DOC", "PROCESSING PROCEDURE HANDLE-EVENT THRU HANDLE-EXIT",
            "END-XML", "DISPLAY 'DONE'", "STOP RUN.", "HANDLE-EVENT.", "EVALUATE XML-EVENT",
            "WHEN 'START-OF-DOCUMENT'", *_arm_point(), "DISPLAY 'SET'", "WHEN 'END-OF-ELEMENT'", "IF N2 = 0",
            "ADD 1 TO N2", *_register(), _SIGNAL, "END-IF", "END-EVALUATE.", "HANDLE-EXIT.", "EXIT."]  # fmt: skip
    run = _run_port([_source("HNDL", data, body), *_MOVES], style)
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == ["P1=1", "SET", "HAND", "MOVED", "P1=2"]


@pytest.mark.slow(reason="translates, javac-compiles and runs a program per case (#11114)")
@pytest.mark.parametrize("style", ["dispatch", "structured"])
@pytest.mark.parametrize("name", list(_PORT))
def test_the_det_port_resumes_where_the_handler_moved_the_cursor(name, style):
    body, handlers, want = _PORT[name]
    run = _run_port([_source("HNDL", _DATA, body), *handlers], style)
    assert run.returncode == 0, run.stderr
    assert run.stdout.split() == want


@pytest.mark.slow(reason="translates, javac-compiles and runs a program (#11114)")
def test_a_signal_in_a_called_program_cannot_resume_in_its_caller():
    """The recovery point belongs to HNDL's frame, the CEESGL to RAISER's: refused by name at run time (L8)."""
    raiser = _source("RAISER", ["WORKING-STORAGE SECTION.", "01 CND PIC X(12).", "01 FC PIC X(12)."],
                     [_SIGNAL, "GOBACK."])  # fmt: skip
    body = ["MAIN-PARA.", *_point(1), *_register(), "CALL 'RAISER'", "STOP RUN."]
    run = _run_port([_source("HNDL", _DATA, body), *_MOVES, raiser], "dispatch")
    assert run.returncode != 0
    assert "resuming at a recovery point of an earlier stack frame is not modelled" in run.stderr, run.stderr


_SRP = "CALL 'CEE3SRP' USING TOK1 FC"
_REFUSED = {
    "two_levels": (["IF N1 = 0", "EVALUATE N2", "WHEN 0", _SRP, "SERVICE LABEL", "END-EVALUATE", "END-IF"],
                   "inside a conditional or iterated statement"),
    "period_closed_if": (["IF N1 = 0", _SRP, "SERVICE LABEL", "CONTINUE."], "not closed by END-IF"),
    "conditional_phrase": (["CALL 'X' ON EXCEPTION", _SRP, "SERVICE LABEL", "END-CALL"],
                           "inside a conditional or iterated statement"),
    "signal_in_the_tail": (["IF N1 = 0", _SRP, "SERVICE LABEL", _SIGNAL, "END-IF"], "calls an LE recovery service"),
    "next_sentence": (["IF N1 = 0", _SRP, "SERVICE LABEL", "NEXT SENTENCE", "END-IF"], "holds NEXT SENTENCE"),
    "exit_paragraph": ([_SRP, "SERVICE LABEL", "EXIT PARAGRAPH"], "holds EXIT PARAGRAPH"),
    "range_end": (["PERFORM HANDLE-EVENT THRU SETIT", "STOP RUN.", "HANDLE-EVENT.", "CONTINUE.", "SETIT.",
                   "IF N1 = 0", _SRP, "SERVICE LABEL", "END-IF"], "its paragraph SETIT is named by a PERFORM"),
    "inline_perform": (["PERFORM UNTIL N1 > 0", _SRP, "SERVICE LABEL", "ADD 1 TO N1", "END-PERFORM"],
                       "inside a conditional or iterated statement"),
    "performed_paragraph": (["PERFORM SETIT", "STOP RUN.", "SETIT.", _SRP, "SERVICE LABEL", "CONTINUE"],
                            "its paragraph SETIT is named by a PERFORM"),
    "label_alone": (["SERVICE LABEL", "CONTINUE"], "the resume point after CEE3SRP, not BLL addressing"),
    "call_alone": ([_SRP], "no SERVICE LABEL follows it"),
    "one_of_two_unlabelled": ([_SRP, "SERVICE LABEL", "CALL 'CEE3SRP' USING TOK2 FC"],
                              "without its own SERVICE LABEL"),
    "signal_with_a_phrase": ([_SRP, "SERVICE LABEL", _SIGNAL, "ON EXCEPTION CONTINUE", "END-CALL"],
                             "which a resume could not be taken after"),
    "omitted_token": (["CALL 'CEE3SRP' USING OMITTED FC", "SERVICE LABEL"], "an omitted resume_token"),
}  # fmt: skip


@pytest.mark.parametrize("name", list(_REFUSED))
def test_what_the_resume_link_does_not_cover_is_refused_by_name(name):
    stmts, why = _REFUSED[name]
    holes = _holes([_source("HNDL", _DATA, ["MAIN-PARA.", *stmts, "STOP RUN."])])
    assert holes and any(why in h for h in holes), holes


def test_a_dynamic_call_of_cee3srp_through_a_written_item_stays_refused_by_name():
    """CEE3SRP's SERVICE LABEL is made from a literal CALL's text; an item written elsewhere is no alias (#11114)."""
    data = [*_DATA, "01 PGM PIC X(8) VALUE 'CEE3SRP'."]
    stmts = ["MAIN-PARA.", "MOVE 'CEE3SRP' TO PGM", "CALL PGM USING TOK1 FC", "STOP RUN."]
    holes = _holes([_source("HNDL", data, stmts)])
    assert len(holes) == 1 and "CEE3SRP:" in holes[0] and "only a literal one is" in holes[0], holes


def test_an_alias_item_of_cee3srp_is_read_as_the_literal_call():
    """An item that only ever holds 'CEE3SRP' is the literal CALL, so it needs its SERVICE LABEL (#11114)."""
    data = [*_DATA, "01 PGM PIC X(8) VALUE 'CEE3SRP'."]
    holes = _holes([_source("HNDL", data, ["MAIN-PARA.", "CALL PGM USING TOK1 FC", "STOP RUN."])])
    assert len(holes) == 1 and "no SERVICE LABEL follows it" in holes[0], holes


def test_the_lowering_accepts_the_real_epscsmri_recovery_point():
    """DBB epscsmrd's EPSCSMRI: the point in a WHEN arm of XML-HANDLER, the start of its PROCESSING PROCEDURE range.
    The unit stays refused for its national text (PIC N), so only the lowering is read."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.core.source_text import read_source
    from gitgalaxy.tools.cobol_to_java.det import bll as B
    from gitgalaxy.tools.cobol_to_java.det.source import expand, logical_lines

    root = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or ROOT / ".mainframe_corpora")
    src = root / "dbb-mortgage-application/zBuilder/MortgageApplication/cobol/epscsmrd.cbl"
    if not src.is_file():
        pytest.skip("no dbb-mortgage-application corpus")
    lines = expand(logical_lines(read_source(src).text.splitlines(), "x"), [])
    at = next(i for i, ln in enumerate(lines) if re.search(r"PROGRAM-ID\.\s+'?EPSCSMRI", ln.text.upper()))
    end = next(i for i in range(at, len(lines)) if re.search(r"END\s+PROGRAM\s+'?EPSCSMRI", lines[i].text.upper()))
    unit = lines[at - 1 : end + 1]
    plan = B.plan(unit, [], "x")  # (no records: the national item has no layout; this program has no BLL cells)
    out = [t.strip() for i, ln in enumerate(unit) for t in plan.edits.get(i, [ln.text])]
    after = out.index("GGC-LE-AFTER-1.")
    assert out[out.index("GGC-LE-LABEL-1.") - 1] == "GO TO GGC-LE-AFTER-1."
    assert out[after - 1] == "CONTINUE."
    assert out[after + 1].startswith("GO TO GENERAL-LOGIC-EXIT")
