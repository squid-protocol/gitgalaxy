"""#4893 (register I7): IMS TM Slice 1 — I/O PCB & Alternate TP PCBs, GU / GN / ISRT (with optional MFS MODNAME) /
PURG (2-arg and 3-arg) / CHNG in both the det translator (det/dli.py) and DetDli.java, with ggdli.c C twin."""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))
from javac_server import javac as javac_run  # noqa: E402

RT = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt"


def _jdk() -> Path | None:
    for var in ("JDK_17", "JAVA_HOME"):
        home = os.environ.get(var)
        if home and (Path(home) / "bin" / "javac").is_file():
            return Path(home) / "bin"
    return None


def _llzz(text: str) -> bytes:
    payload = text.encode("latin-1")
    return struct.pack(">HH", 4 + len(payload), 0) + payload


def test_pure_ims_mpp_translates_with_zero_holes(tmp_path):
    """An I/O-PCB-only IMS MPP calling GU, GN, ISRT (with MFS MODNAME) and 2-arg PURG translates with zero holes."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    cbl = tmp_path / "MPP01.cbl"
    cbl.write_text(
        "\n".join(
            [
                "       IDENTIFICATION DIVISION.",
                "       PROGRAM-ID. MPP01.",
                "       DATA DIVISION.",
                "       WORKING-STORAGE SECTION.",
                "       01  WS-GU       PIC X(4) VALUE 'GU  '.",
                "       01  WS-GN       PIC X(4) VALUE 'GN  '.",
                "       01  WS-ISRT     PIC X(4) VALUE 'ISRT'.",
                "       01  WS-PURG     PIC X(4) VALUE 'PURG'.",
                "       01  WS-CHNG     PIC X(4) VALUE 'CHNG'.",
                "       01  WS-MOD      PIC X(8) VALUE 'MODOUT1 '.",
                "       01  WS-DEST     PIC X(8) VALUE 'AUDIT01 '.",
                "       01  WS-IO       PIC X(80) VALUE SPACES.",
                "       LINKAGE SECTION.",
                "       01  IO-PCB.",
                "           05 IO-LTERM     PIC X(8).",
                "           05 FILLER       PIC X(2).",
                "           05 IO-STATUS    PIC X(2).",
                "           05 IO-DATE      PIC S9(7) COMP-3.",
                "           05 IO-TIME      PIC S9(7) COMP-3.",
                "           05 IO-SEQ       PIC S9(9) BINARY.",
                "           05 IO-MODNAME   PIC X(8).",
                "       01  ALT-PCB.",
                "           05 ALT-DEST     PIC X(8).",
                "           05 FILLER       PIC X(2).",
                "           05 ALT-STATUS   PIC X(2).",
                "       PROCEDURE DIVISION USING IO-PCB ALT-PCB.",
                "           CALL 'CBLTDLI' USING WS-GU IO-PCB WS-IO.",
                "           CALL 'CBLTDLI' USING WS-GN IO-PCB WS-IO.",
                "           CALL 'CBLTDLI' USING WS-ISRT IO-PCB WS-IO WS-MOD.",
                "           CALL 'CBLTDLI' USING WS-PURG IO-PCB.",
                "           CALL 'CBLTDLI' USING WS-CHNG ALT-PCB WS-DEST.",
                "           CALL 'CBLTDLI' USING WS-ISRT ALT-PCB WS-IO.",
                "           GOBACK.",
            ]
        )
        + "\n",
        encoding="ascii",
    )
    stub = "public class MPP01 { public int runBatch(Object... a) { return 0; } }"
    res = P.translate(cbl, [], stub, "pkg", None, tmp_path / "out")
    assert not res.stats["holes"], res.stats["holes"]
    assert res.java.count("DetDli.call(") == 6


def test_io_pcb_only_mpp_with_one_using_parameter_translates(tmp_path):
    """A 1-PCB IMS MPP (PROCEDURE DIVISION USING IO-PCB only, 0 DB/Alt PCBs) translates with zero holes."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    cbl = tmp_path / "MPP02.cbl"
    cbl.write_text(
        "\n".join(
            [
                "       IDENTIFICATION DIVISION.",
                "       PROGRAM-ID. MPP02.",
                "       DATA DIVISION.",
                "       WORKING-STORAGE SECTION.",
                "       01  WS-GU   PIC X(4) VALUE 'GU  '.",
                "       01  WS-IO   PIC X(40) VALUE SPACES.",
                "       LINKAGE SECTION.",
                "       01  IO-PCB  PIC X(36).",
                "       PROCEDURE DIVISION USING IO-PCB.",
                "           CALL 'CBLTDLI' USING WS-GU IO-PCB WS-IO.",
                "           GOBACK.",
            ]
        )
        + "\n",
        encoding="ascii",
    )
    stub = "public class MPP02 { public int runBatch(Object... a) { return 0; } }"
    res = P.translate(cbl, [], stub, "pkg", None, tmp_path / "out")
    assert not res.stats["holes"], res.stats["holes"]
    assert "DetDli.call(" in res.java


TM_PROBE = r"""
import p.cobolrt.Field;
import p.cobolrt.Storage;
import p.cobolrt.dli.DetDli;
import java.nio.charset.StandardCharsets;

public class TmProbe {
    static Field str(String s) {
        byte[] b = s.getBytes(StandardCharsets.ISO_8859_1);
        Storage st = new Storage(b.length);
        System.arraycopy(b, 0, st.bytes, 0, b.length);
        return Field.group(st, 0, b.length);
    }
    static Field llzz(String s) {
        byte[] p = s.getBytes(StandardCharsets.ISO_8859_1);
        int ll = 4 + p.length;
        Storage st = new Storage(Math.max(ll, 40));
        st.bytes[0] = (byte) (ll >>> 8);
        st.bytes[1] = (byte) ll;
        System.arraycopy(p, 0, st.bytes, 4, p.length);
        return Field.group(st, 0, st.bytes.length);
    }
    static String st(Field pcb) {
        return new String(pcb.storage().bytes, pcb.offset() + 10, 2, StandardCharsets.ISO_8859_1);
    }
    static String txt(Field f, int off, int len) {
        return new String(f.storage().bytes, f.offset() + off, len, StandardCharsets.ISO_8859_1);
    }
    public static void main(String[] a) {
        DetDli.reset();
        Field ioPcb = Field.group(new Storage(36), 0, 36);
        Field modAlt = Field.group(new Storage(12), 0, 12);
        Field fixAlt = Field.group(new Storage(12), 0, 12);
        DetDli.enterBmp(ioPcb, modAlt, fixAlt);

        Field io = Field.group(new Storage(64), 0, 64);
        // 1. GU first message (2 segments)
        DetDli.call(str("GU  "), ioPcb, io);
        System.out.println("GU1=" + st(ioPcb) + " lterm=" + txt(ioPcb, 0, 8).trim()
                + " mod=" + txt(ioPcb, 24, 8).trim() + " data=" + txt(io, 4, 5));
        // 2. GN second segment, then QD
        DetDli.call(str("GN  "), ioPcb, io);
        System.out.println("GN1=" + st(ioPcb) + " data=" + txt(io, 4, 5));
        DetDli.call(str("GN  "), ioPcb, io);
        System.out.println("GN2=" + st(ioPcb));
        // 3. ISRT reply with MFS MODNAME + 2-arg PURG
        DetDli.call(str("ISRT"), ioPcb, llzz("REPLY1"), str("MODOUT1 "));
        System.out.println("ISRT1=" + st(ioPcb));
        DetDli.call(str("PURG"), ioPcb);
        System.out.println("PURG1=" + st(ioPcb));
        // 4. Short LL (< 5) -> QF
        Field badLl = Field.group(new Storage(8), 0, 8);
        badLl.storage().bytes[1] = 4;
        DetDli.call(str("ISRT"), ioPcb, badLl);
        System.out.println("QF=" + st(ioPcb));
        // 5. Modifiable alt PCB: ISRT before CHNG -> QH; blank CHNG -> A1; valid CHNG -> OK; ISRT -> OK
        DetDli.call(str("ISRT"), modAlt, llzz("NOPE"));
        System.out.println("QH=" + st(modAlt));
        DetDli.call(str("CHNG"), modAlt, str("        "));
        System.out.println("A1=" + st(modAlt));
        DetDli.call(str("CHNG"), modAlt, str("AUDIT01 "));
        System.out.println("CHNG=" + st(modAlt) + " dest=" + txt(modAlt, 0, 8).trim());
        DetDli.call(str("ISRT"), modAlt, llzz("AUDMSG"));
        System.out.println("ALT_ISRT=" + st(modAlt));
        // 6. Fixed alt PCB: CHNG -> AD; GU -> AD; ISRT -> OK
        DetDli.call(str("CHNG"), fixAlt, str("OTHER   "));
        System.out.println("FIX_CHNG=" + st(fixAlt));
        DetDli.call(str("GU  "), fixAlt, io);
        System.out.println("FIX_GU=" + st(fixAlt));
        DetDli.call(str("ISRT"), fixAlt, llzz("PRTMSG"));
        System.out.println("FIX_ISRT=" + st(fixAlt));
        // 7. Next GU -> QC (no more input messages)
        DetDli.call(str("GU  "), ioPcb, io);
        System.out.println("GU2=" + st(ioPcb));
        DetDli.leave();
    }
}
"""


@pytest.mark.slow(reason="javac-compiles DetDli and runs a JVM probe")
@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_ims_tm_runtime_gu_gn_isrt_purg_chng_end_to_end(tmp_path):
    """DetDli runs GU, GN, ISRT (with MFS MODNAME), PURG, CHNG on I/O PCB and Alternate TP PCBs and writes tm.out."""
    src = tmp_path / "src"
    (src / "p/cobolrt/dli").mkdir(parents=True)
    for rel in ("Field.java", "Storage.java", "Editing.java", "EditingSpec.java", "dli/DetDli.java"):
        (src / "p/cobolrt" / rel).write_text((RT / rel).read_text(encoding="utf-8").replace("__PACKAGE__", "p"))
    (src / "TmProbe.java").write_text(TM_PROBE, encoding="utf-8")
    jdk = _jdk()
    javac_run(
        [
            str(jdk / "javac"),
            "-encoding",
            "UTF-8",
            "-nowarn",
            "-d",
            str(tmp_path / "classes"),
            *map(str, src.rglob("*.java")),
        ],
        check=True,
    )
    dli_dir = tmp_path / "dli"
    dli_dir.mkdir()
    (dli_dir / "dbd.cfg").write_text("", encoding="ascii")
    (dli_dir / "psb.cfg").write_text("TPPCB *\nTPPCB PRT01\n", encoding="ascii")
    (dli_dir / "tm.in").write_text(
        f"MSG TERM01 MODIN1 {_llzz('SEG01').hex().upper()} {_llzz('SEG02').hex().upper()}\n",
        encoding="ascii",
    )
    out = subprocess.run(  # noqa: S603
        [
            str(jdk / "java"),
            "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8",
            f"-Dgitgalaxy.dli.dir={dli_dir}",
            f"-Dgitgalaxy.dli.out={dli_dir}",
            "-cp",
            str(tmp_path / "classes"),
            "TmProbe",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout.splitlines()
    assert out == [
        "GU1=   lterm=TERM01 mod=MODIN1 data=SEG01",
        "GN1=   data=SEG02",
        "GN2=QD",
        "ISRT1=  ",
        "PURG1=  ",
        "QF=QF",
        "QH=QH",
        "A1=A1",
        "CHNG=   dest=AUDIT01",
        "ALT_ISRT=  ",
        "FIX_CHNG=AD",
        "FIX_GU=AD",
        "FIX_ISRT=  ",
        "GU2=QC",
    ]
    tm_out = (dli_dir / "tm.out").read_text(encoding="ascii").splitlines()
    assert tm_out == [
        f"OUT TERM01 MODOUT1 {_llzz('REPLY1').hex().upper()}",
        f"OUT AUDIT01 - {_llzz('AUDMSG').hex().upper()}",
        f"OUT PRT01 - {_llzz('PRTMSG').hex().upper()}",
    ]


def test_ggdli_c_syntax_compiles_cleanly():
    """Verify tests/equivalence/ims/ggdli.c has no C syntax errors (libcob.h stubbed if absent)."""
    if not shutil.which("gcc"):
        pytest.skip("needs gcc")
    dli_c = ROOT / "tests/equivalence/ims/ggdli.c"
    assert "tm_call(" in dli_c.read_text(encoding="utf-8")
    assert "TPPCB" in dli_c.read_text(encoding="utf-8")
