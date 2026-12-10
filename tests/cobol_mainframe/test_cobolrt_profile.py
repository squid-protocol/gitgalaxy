"""Tests for CobolProfile (#4714): explicit per-estate options profile, dual-profile execution, and staleness."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

REPO = Path(__file__).resolve().parents[2]
RT = REPO / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt"

DRIVER_JAVA = r"""package ggtest.cobolrt;

import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicReference;

public final class ProfileDriver {
    public static void main(String[] args) throws Exception {
        Charset cs = Cobol.recordCharset(StandardCharsets.ISO_8859_1);

        // 1. Fingerprint changes when options change (including ZONEDATA, DECIMAL_POINT, INTDATE, CODEPAGE)
        CobolProfile pBin = CobolProfile.defaults();
        CobolProfile pStd = pBin.withTrunc(CobolProfile.TruncMode.STD)
                .withNumproc(CobolProfile.NumprocMode.PFD)
                .withArith(CobolProfile.ArithMode.EXTEND)
                .withZonedata(CobolProfile.ZonedataMode.NOPFD);
        if (pBin.fingerprint().equals(pStd.fingerprint())) {
            throw new AssertionError("fingerprints must differ");
        }
        if (!pStd.fingerprint().contains("ZONEDATA=NOPFD")) {
            throw new AssertionError("expected ZONEDATA=NOPFD in fingerprint: " + pStd.fingerprint());
        }

        // 2. Same logic under two profiles: TRUNC(BIN) vs TRUNC(STD)
        Storage sBin = new Storage(2);
        Field fBin = Field.binary(sBin, 0, 4, 0, true, false);
        CobolProfile.runWith(pBin, () -> Cobol.store(fBin, new BigDecimal("12345"), false, cs));
        if (Cobol.num(fBin, cs).intValue() != 12345) {
            throw new AssertionError("expected 12345 under TRUNC(BIN)");
        }
        CobolProfile.runWith(pStd, () -> Cobol.store(fBin, new BigDecimal("12345"), false, cs));
        if (Cobol.num(fBin, cs).intValue() != 2345) {
            throw new AssertionError("expected 2345 under TRUNC(STD)");
        }

        // 3. NUMPROC(PFD) refuses non-preferred packed sign 0x0F on signed item, NOPFD accepts it
        Storage sPack = new Storage(2);
        Field fSignedPack = Field.packed(sPack, 0, 3, 0, true);
        sPack.bytes[0] = 0x01;
        sPack.bytes[1] = 0x2F; // unsigned F nibble on a signed item
        BigDecimal nopfdVal = CobolProfile.runWith(pBin, () -> Cobol.num(fSignedPack, cs));
        if (nopfdVal.intValue() != 12) {
            throw new AssertionError("expected 12 under NUMPROC(NOPFD)");
        }
        boolean refused = false;
        try {
            CobolProfile.runWith(pStd, () -> Cobol.num(fSignedPack, cs));
        } catch (UnsupportedOperationException e) {
            refused = e.getMessage().contains("NUMPROC(PFD)");
        }
        if (!refused) {
            throw new AssertionError("expected NUMPROC(PFD) refusal");
        }

        // 4. INTDATE(ANSI) vs INTDATE(LILIAN) through Funcs.integerOfDate / dateOfInteger
        CobolProfile pAnsi = pBin.withIntdateLilian(false);
        CobolProfile pLilian = pBin.withIntdateLilian(true);
        BigDecimal ymd = new BigDecimal("20261209");
        BigDecimal dAnsi = CobolProfile.runWith(pAnsi, () -> Funcs.integerOfDate(ymd));
        BigDecimal dLilian = CobolProfile.runWith(pLilian, () -> Funcs.integerOfDate(ymd));
        if (dLilian.subtract(dAnsi).intValue() != 6653) {
            throw new AssertionError("expected LILIAN - ANSI == 6653, got " + dLilian.subtract(dAnsi));
        }
        if (CobolProfile.runWith(pLilian, () -> Funcs.dateOfInteger(dLilian)).intValue() != 20261209) {
            throw new AssertionError("round-trip dateOfInteger failed under LILIAN");
        }

        // 5. DECIMAL-POINT IS PERIOD vs DECIMAL-POINT IS COMMA on the same Field
        CobolProfile pPeriod = pBin.withDecimalComma(false);
        CobolProfile pComma = pBin.withDecimalComma(true);
        Storage sEd = new Storage(7);
        Field fEdPeriod = Field.numericEdited(sEd, 0, 7, "9999.99", false);
        Field fEdComma = Field.numericEdited(sEd, 0, 7, "9999,99", false);
        String outPeriod = CobolProfile.runWith(pPeriod, () -> {
            Cobol.move(new BigDecimal("12.34"), fEdPeriod, cs);
            return Cobol.text(fEdPeriod, cs);
        });
        String outComma = CobolProfile.runWith(pComma, () -> {
            Cobol.move(new BigDecimal("12.34"), fEdComma, cs);
            return Cobol.text(fEdComma, cs);
        });
        if (!"0012.34".equals(outPeriod) || !"0012,34".equals(outComma)) {
            throw new AssertionError("decimal-point mismatch: period=" + outPeriod + " comma=" + outComma);
        }

        // 6. ZONEDATA(PFD) vs ZONEDATA(NOPFD) names active profile mode on dirty receiver
        Storage sDirty = new Storage(4);
        Field fDirty = Field.zoned(sDirty, 0, 4, 0, false, false, false);
        Cobol.moveFigurative(Figurative.SPACES, fDirty, cs);
        boolean sawNopfd = false;
        try {
            CobolProfile.runWith(pStd, () -> Cobol.receiverNum(fDirty, cs));
        } catch (UnsupportedOperationException e) {
            sawNopfd = e.getMessage().contains("ZONEDATA(NOPFD)");
        }
        if (!sawNopfd) {
            throw new AssertionError("expected active ZONEDATA(NOPFD) in receiverNum refusal");
        }

        // 7. CODEPAGE: profile.recordCharset() resolves IBM037 vs ISO-8859-1
        Charset ebcdic = pBin.withCodepage("IBM037").recordCharset();
        Charset latin1 = pBin.withCodepage("ISO-8859-1").recordCharset();
        if ("A".getBytes(ebcdic)[0] == "A".getBytes(latin1)[0]) {
            throw new AssertionError("expected distinct byte encodings for IBM037 vs ISO-8859-1");
        }

        // 8. Thread isolation: concurrent TRUNC(BIN) vs TRUNC(STD) never bleed across threads
        CountDownLatch start = new CountDownLatch(1);
        AtomicReference<Throwable> err = new AtomicReference<>();
        Thread t1 = new Thread(() -> {
            try {
                start.await();
                CobolProfile.runWith(pBin, () -> {
                    Storage s = new Storage(2);
                    Field f = Field.binary(s, 0, 4, 0, true, false);
                    for (int i = 0; i < 2000; i++) {
                        Cobol.store(f, new BigDecimal("12345"), false, cs);
                        if (Cobol.num(f, cs).intValue() != 12345) {
                            throw new AssertionError("thread 1 saw TRUNC(STD) bleed");
                        }
                    }
                });
            } catch (Throwable t) {
                err.compareAndSet(null, t);
            }
        });
        Thread t2 = new Thread(() -> {
            try {
                start.await();
                CobolProfile.runWith(pStd, () -> {
                    Storage s = new Storage(2);
                    Field f = Field.binary(s, 0, 4, 0, true, false);
                    for (int i = 0; i < 2000; i++) {
                        Cobol.store(f, new BigDecimal("12345"), false, cs);
                        if (Cobol.num(f, cs).intValue() != 2345) {
                            throw new AssertionError("thread 2 saw TRUNC(BIN) bleed");
                        }
                    }
                });
            } catch (Throwable t) {
                err.compareAndSet(null, t);
            }
        });
        t1.start();
        t2.start();
        start.countDown();
        t1.join();
        t2.join();
        if (err.get() != null) {
            throw new AssertionError(err.get());
        }
        System.out.println("PROFILE OK");
    }
}
"""


def test_cobol_profile_and_thread_isolation() -> None:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        dst = tmp / "ggtest" / "cobolrt"
        for p in list(RT.glob("*.java")) + list((RT / "standalone").glob("*.java")):
            rel = p.relative_to(RT)
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(p.read_text(encoding="utf-8").replace("__PACKAGE__", "ggtest"), encoding="utf-8")
        (dst / "ProfileDriver.java").write_text(DRIVER_JAVA, encoding="utf-8")
        files = [str(p) for p in dst.rglob("*.java")]
        comp = subprocess.run(  # noqa: S603
            ["javac", "-encoding", "UTF-8", "-d", d, *files],  # noqa: S607
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if comp.returncode != 0:
            raise AssertionError(f"javac failed:\n{comp.stderr}")
        run = subprocess.run(  # noqa: S603
            ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", d, "ggtest.cobolrt.ProfileDriver"],  # noqa: S607
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if run.returncode != 0:
            raise AssertionError(f"java failed:\n{run.stderr}\n{run.stdout}")
        if "PROFILE OK" not in run.stdout:
            raise AssertionError(run.stdout)


def test_det_translator_embeds_profile_and_estate_resolution(tmp_path: Path) -> None:
    from gitgalaxy.tools.cobol_to_java.det import program as det_prog

    cbl = tmp_path / "OPT1.cbl"
    cbl.write_text(
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. OPT1.\n"
        "       DATA DIVISION.\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01 WS-N PIC S9(4) COMP VALUE 1.\n"
        "       PROCEDURE DIVISION.\n"
        "           STOP RUN.\n",
        encoding="utf-8",
    )
    stub = "package com.example.service;\npublic class Opt1Service {}\n"

    r_default = det_prog.translate(cbl, [], stub, "com.example")
    r_pfd = det_prog.translate(
        cbl,
        [],
        stub,
        "com.example",
        options=["TRUNC(BIN)", "NUMPROC(PFD)", "INTDATE(LILIAN)", "ZONEDATA(NOPFD)"],
    )
    r_cbsa = det_prog.translate(cbl, [], stub, "com.example", estate_corpus="cics-banking-sample-application-cbsa")

    if "public static final CobolProfile PROFILE = new CobolProfile(" not in r_default.java:
        raise AssertionError("expected embedded PROFILE constant")
    if "CobolProfile.TruncMode.STD" not in r_default.java:
        raise AssertionError("expected TRUNC(STD) default")
    if "CobolProfile.ZonedataMode.PFD" not in r_default.java:
        raise AssertionError("expected ZONEDATA(PFD) default")
    if "CobolProfile.TruncMode.BIN" not in r_pfd.java or "CobolProfile.ZonedataMode.NOPFD" not in r_pfd.java:
        raise AssertionError("expected TRUNC(BIN) and ZONEDATA(NOPFD) in r_pfd")
    if r_default.stats["profile_fingerprint"] == r_pfd.stats["profile_fingerprint"]:
        raise AssertionError("profile fingerprints must differ")
    if (
        "INTDATE=LILIAN" not in r_pfd.stats["profile_fingerprint"]
        or "ZONEDATA=NOPFD" not in r_pfd.stats["profile_fingerprint"]
    ):
        raise AssertionError(f"unexpected fingerprint: {r_pfd.stats['profile_fingerprint']}")
    # CBSA estate resolves TRUNC(OPT) via #4704's single resolver
    if "CobolProfile.TruncMode.OPT" not in r_cbsa.java:
        raise AssertionError("expected CBSA estate profile to resolve TRUNC(OPT)")


def test_changing_estate_profile_stales_evidence(tmp_path: Path) -> None:
    import evidence
    from gitgalaxy.core import estate_options as eo

    t = evidence.equivalence_target("carddemo-dateutil")
    base_opt = evidence.options_input(t)
    # Simulate an estate profile change (e.g. TRUNC(STD) -> TRUNC(BIN))
    alt_dir = tmp_path / "estate_options"
    alt_dir.mkdir()
    src_file = eo.ESTATE_OPTIONS_DIR / f"{t.corpus['name']}.json"
    data = json.loads(src_file.read_text(encoding="utf-8"))
    data.setdefault("parm", {}).setdefault("default", []).append(
        {"option": "TRUNC", "value": "BIN", "source": "assumed: owner decision", "note": "profile switch test"}
    )
    (alt_dir / f"{t.corpus['name']}.json").write_text(json.dumps(data), encoding="utf-8")

    eff_alt = eo.effective_options(case={"corpus": t.corpus["name"], "program": t.program}, estate=data)
    alt_opt = {"sha256": evidence.json_sha256(eff_alt.values())}
    if "options" not in evidence.changed({"options": base_opt}, {"options": alt_opt}, names=("options",)):
        raise AssertionError("changing estate options profile must stale evidence on 'options'")
    if "options" not in evidence.BLOCKING:
        raise AssertionError("expected 'options' to be a blocking staleness input")
