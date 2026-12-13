"""Tests for cobolrt RuleTelemetry (#4713, #4716), overhead bench, and cobolrt_exit_report."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cobolrt_bench
import cobolrt_exit_report

REPO = Path(__file__).resolve().parents[2]
RT = REPO / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt"
CBPAUP0C_PORT = REPO / "tests" / "equivalence" / "carddemo-cbpaup0c" / "port" / "service" / "Cbpaup0cService.java"

DRIVER_JAVA = r"""package ggtest.cobolrt;

import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;

public final class TelemetryDriver {
    public static void main(String[] args) {
        if (args.length > 0 && "dump-mode".equals(args[0])) {
            if (!RuleTelemetry.isEnabled()) {
                throw new AssertionError("expected -Dcobolrt.telemetry.dump to enable telemetry");
            }
            Charset cs = Cobol.recordCharset(StandardCharsets.ISO_8859_1);
            Storage s = new Storage(4);
            Field f = Field.packed(s, 0, 7, 2, true);
            Cobol.store(f, new BigDecimal("42.00"), false, cs);
            return;
        }

        if (RuleTelemetry.isEnabled()) {
            throw new AssertionError("telemetry must be off by default");
        }
        Charset cs = Cobol.recordCharset(StandardCharsets.ISO_8859_1);
        Storage sPack = new Storage(4);
        Field fPack = Field.packed(sPack, 0, 7, 2, true);
        Cobol.store(fPack, new BigDecimal("12.34"), false, cs);
        if (!RuleTelemetry.snapshot().isEmpty()) {
            throw new AssertionError("snapshot must stay empty while telemetry is off");
        }

        // Clean run with telemetry on: no quirks fire
        RuleTelemetry.reset();
        boolean prev = RuleTelemetry.swapEnabled(true);
        try {
            Cobol.store(fPack, new BigDecimal("10.00"), false, cs);
            BigDecimal v = Cobol.num(fPack, cs);
            Cobol.store(fPack, Cobol.add(v, new BigDecimal("5.25")), false, cs);
            Storage sTxtA = new Storage(4);
            Field fTxtA = Field.alphanumeric(sTxtA, 0, 4, false);
            Cobol.move("ABCD", fTxtA, cs);
            Cobol.compare(fTxtA, "ABCD", cs);
            System.out.println("CLEAN=" + RuleTelemetry.toJson());

            // Now trigger quirks: overflow truncation, binary COMP-5 wrap, divide-by-zero NaN,
            // non-digit zoned arithmetic, and LOW-VALUES comparison
            RuleTelemetry.reset();
            Storage sSmall = new Storage(2);
            Field fSmall = Field.packed(sSmall, 0, 3, 0, true);
            Cobol.store(fSmall, new BigDecimal("1234"), false, cs);  // truncates -> RT-NUM-TRUNC-BINARY
            Storage sComp5 = new Storage(2);
            Field fComp5 = Field.binary(sComp5, 0, 4, 0, true, true);
            Cobol.store(fComp5, new BigDecimal("40000"), false, cs); // wraps 16-bit signed -> RT-NUM-TRUNC-BINARY
            Cobol.divide(new BigDecimal("10"), BigDecimal.ZERO);     // NaN -> RT-CBL-ZERO-DIVISOR-NAN
            Storage sZoned = new Storage(4);
            Field fZoned = Field.zoned(sZoned, 0, 4, 0, false, false, false);
            Cobol.moveFigurative(Figurative.SPACES, fZoned, cs);
            Cobol.num(fZoned, cs);                                   // dirty -> RT-NUM-NONDIGIT-GET-SIGN/ARITHMETIC
            Cobol.compareFigurative(fTxtA, Figurative.LOW_VALUES, cs); // low-values -> RT-CBL-COMPARE-FIGURATIVE
            System.out.println("QUIRKS=" + RuleTelemetry.toJson());
        } finally {
            RuleTelemetry.swapEnabled(prev);
            RuleTelemetry.reset();
        }
    }
}
"""


def _compile_driver(tmp: Path) -> None:
    dst = tmp / "ggtest" / "cobolrt"
    for p in list(RT.glob("*.java")) + list((RT / "standalone").glob("*.java")):
        rel = p.relative_to(RT)
        out = dst / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(p.read_text(encoding="utf-8").replace("__PACKAGE__", "ggtest"), encoding="utf-8")
    (dst / "TelemetryDriver.java").write_text(DRIVER_JAVA, encoding="utf-8")
    files = [str(p) for p in dst.rglob("*.java")]
    comp = subprocess.run(  # noqa: S603
        ["javac", "-encoding", "UTF-8", "-d", str(tmp), *files],  # noqa: S607
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if comp.returncode != 0:
        raise AssertionError(f"javac failed:\n{comp.stderr}")


def _run_driver() -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        _compile_driver(tmp)
        run = subprocess.run(  # noqa: S603
            ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", d, "ggtest.cobolrt.TelemetryDriver"],  # noqa: S607
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if run.returncode != 0:
            raise AssertionError(f"java failed:\n{run.stderr}\n{run.stdout}")
        lines = dict(line.split("=", 1) for line in run.stdout.strip().splitlines() if "=" in line)

        dump_file = tmp / "out" / "telemetry.json"
        dump_run = subprocess.run(  # noqa: S603, S607
            [
                "java",
                "-Dfile.encoding=UTF-8",
                "-Dstdout.encoding=UTF-8",
                f"-Dcobolrt.telemetry.dump={dump_file}",
                "-cp",
                d,
                "ggtest.cobolrt.TelemetryDriver",
                "dump-mode",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if dump_run.returncode != 0:
            raise AssertionError(f"java dump-mode failed:\n{dump_run.stderr}\n{dump_run.stdout}")
        dumped = json.loads(dump_file.read_text(encoding="utf-8"))
        return json.loads(lines["CLEAN"]), json.loads(lines["QUIRKS"]), dumped


def test_rule_telemetry_and_exit_report() -> None:
    clean_counts, quirk_counts, dumped_counts = _run_driver()

    assert dumped_counts.get("RT-NUM-PACKED-SIGN", 0) >= 1

    if "RT-NUM-PACKED-SIGN" not in clean_counts:
        raise AssertionError(f"expected RT-NUM-PACKED-SIGN in clean run: {clean_counts}")
    for q in (
        "RT-NUM-TRUNC-BINARY",
        "RT-CBL-ZERO-DIVISOR-NAN",
        "RT-NUM-NONDIGIT-ARITHMETIC",
        "RT-CBL-COMPARE-FIGURATIVE",
    ):
        if q in clean_counts:
            raise AssertionError(f"quirk {q} should not fire in clean run: {clean_counts}")

    clean_report = cobolrt_exit_report.build_report(clean_counts)
    assert clean_report["format"] == cobolrt_exit_report.REPORT_FORMAT
    assert clean_report["evidence"]["total_rules_exercised"] >= 1
    safe_ids = {item["id"] for item in clean_report["exit_route"]["safe_to_simplify"]}
    assert {"RT-NUM-TRUNC-BINARY", "RT-CBL-ZERO-DIVISOR-NAN", "RT-CBL-COMPARE-FIGURATIVE"} <= safe_ids
    md = cobolrt_exit_report.render_markdown(clean_report)
    assert "Safe Plain-Java Simplifications (#4716" in md

    for expected in (
        "RT-NUM-TRUNC-BINARY",
        "RT-CBL-ZERO-DIVISOR-NAN",
        "RT-NUM-NONDIGIT-GET-SIGN",
        "RT-NUM-NONDIGIT-ARITHMETIC",
        "RT-CBL-COMPARE-FIGURATIVE",
    ):
        if expected not in quirk_counts:
            raise AssertionError(f"expected {expected} in quirk run: {quirk_counts}")
    assert quirk_counts["RT-NUM-TRUNC-BINARY"] >= 2  # packed trunc + COMP-5 wrap

    quirk_report = cobolrt_exit_report.build_report(quirk_counts)
    kept_ids = {item["id"] for item in quirk_report["exit_route"]["keep_runtime"]}
    assert {
        "RT-NUM-TRUNC-BINARY",
        "RT-CBL-ZERO-DIVISOR-NAN",
        "RT-NUM-NONDIGIT-ARITHMETIC",
        "RT-CBL-COMPARE-FIGURATIVE",
    } <= kept_ids


def test_per_program_exit_report_on_cbpaup0c() -> None:
    counts = {
        "RT-CBL-COMPARE-FIGURATIVE": 2,
        "RT-CBL-MOVE-SAME-ZONED-SHAPE": 2,
        "RT-NUM-BINARY-BYTE-ORDER": 1242,
        "RT-NUM-PACKED-SIGN": 325,
    }
    report = cobolrt_exit_report.build_report(counts, program="CBPAUP0C", source_path=CBPAUP0C_PORT)
    prog = report["program"]
    assert prog["name"] == "CBPAUP0C"
    assert prog["total_sites"] > 0
    assert prog["safe_sites"] > 0
    assert prog["keep_sites"] > 0
    assert all(s["status"] == "safe_to_simplify" and s["test_to_keep"] for s in prog["suggestions"])
    assert all(s["evidence"]["total_telemetry_hits"] == 1571 for s in prog["suggestions"])
    assert any(k["category"] == "figurative_compare" for k in prog["kept"])

    md = cobolrt_exit_report.render_markdown(report)
    assert "Per-Program Call-Site Analysis: `CBPAUP0C`" in md
    assert "Suggested Simplifications" in md
    assert "Call Sites Keeping `cobolrt` Semantics" in md


def test_telemetry_overhead_benchmark_mode() -> None:
    res = cobolrt_bench.run(mode="telemetry", iters=1_000, fuzz=0)
    assert res.returncode == 0, f"telemetry bench failed:\n{res.stderr}\n{res.stdout}"
    assert "TELEMETRY_OVERHEAD packed_add_store" in res.stdout
    assert "TELEMETRY_OVERHEAD compare_alnum" in res.stdout
