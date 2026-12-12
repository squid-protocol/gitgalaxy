"""#10821: RuleTelemetry's per-call-site counts, and the exit report judging each call by them.

A rule that fires at one call of a program must not keep every other call of that program on cobolrt.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cobolrt_exit_report  # noqa: E402
import equivalence  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
RT = REPO / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt"

# A "port" outside the runtime package: line 13 truncates (RT-NUM-TRUNC-BINARY fires there), line 14 does not.
PORT_JAVA = """\
package ggtest.port;

import ggtest.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;

public final class ToyService {
    public static void main(String[] args) {
        Charset cs = Cobol.recordCharset(StandardCharsets.ISO_8859_1);
        Field small = Field.packed(new Storage(2), 0, 3, 0, true);
        Field roomy = Field.packed(new Storage(4), 0, 7, 0, true);
        Cobol.store(small, new BigDecimal("1234"), false, CS(cs));
        Cobol.store(roomy, new BigDecimal("1234"), false, CS(cs));
    }

    private static Charset CS(Charset cs) {
        return cs;
    }
}
"""


def _run_port(tmp: Path, java: str = PORT_JAVA) -> tuple[dict[str, int], dict[str, dict[str, int]]]:
    rt = tmp / "src" / "ggtest" / "cobolrt"
    for p in list(RT.glob("*.java")) + list((RT / "standalone").glob("*.java")):
        out = rt / p.relative_to(RT)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(p.read_text(encoding="utf-8").replace("__PACKAGE__", "ggtest"), encoding="utf-8")
    port = tmp / "src" / "ggtest" / "port" / "ToyService.java"
    port.parent.mkdir(parents=True)
    port.write_text(java, encoding="utf-8")
    classes = tmp / "classes"
    files = [str(p) for p in (tmp / "src").rglob("*.java")]
    comp = subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(classes), *files],  # noqa: S603, S607
                          capture_output=True, text=True, encoding="utf-8")  # fmt: skip
    assert comp.returncode == 0, comp.stderr
    rules, sites = tmp / "out" / "RUNTIME-RULES", tmp / "out" / "RUNTIME-RULE-SITES"
    run = subprocess.run(["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
                          f"-Dcobolrt.telemetry.dump={rules}", f"-Dcobolrt.telemetry.sites.dump={sites}",  # noqa: S603, S607
                          "-cp", str(classes), "ggtest.port.ToyService"], capture_output=True, text=True, encoding="utf-8")  # fmt: skip
    assert run.returncode == 0, run.stderr
    return json.loads(rules.read_text()), json.loads(sites.read_text())


@pytest.mark.skipif(shutil.which("javac") is None, reason="needs a JDK")
def test_hits_are_counted_at_the_port_line_that_caused_them(tmp_path: Path) -> None:
    counts, sites = _run_port(tmp_path)
    assert counts.get("RT-NUM-TRUNC-BINARY", 0) >= 1  # the per-rule dump is unchanged
    assert sites.get("ToyService.java:13", {}).get("RT-NUM-TRUNC-BINARY", 0) >= 1
    assert "RT-NUM-TRUNC-BINARY" not in sites.get("ToyService.java:14", {})
    assert not any(k.startswith(("Cobol.java", "Codec.java")) for k in sites)  # never a runtime frame


@pytest.mark.skipif(shutil.which("javac") is None, reason="needs a JDK")
def test_exit_report_judges_each_call_by_its_own_hits(tmp_path: Path) -> None:
    counts, sites = _run_port(tmp_path)
    by_program = cobolrt_exit_report.build_report(counts, program="TOY", source_text=PORT_JAVA,
                                                  source_path=Path("ToyService.java"))["program"]  # fmt: skip
    by_site = cobolrt_exit_report.build_report(counts, program="TOY", source_text=PORT_JAVA,
                                               source_path=Path("ToyService.java"), site_counts=sites)["program"]  # fmt: skip
    status = {s["line"]: s["status"] for s in by_site["suggestions"] + by_site["kept"]}
    assert status[13] == "keep_runtime" and status[14] == "safe_to_simplify"
    assert {s["line"] for s in by_program["kept"]} >= {13, 14}  # program-wide: one truncation keeps both
    assert by_site["suggestions"][0]["evidence"]["granularity"] == "site"
    assert sites["ToyService.java:14"].get("#ran", 0) >= 1  # the clean call is known to have run


def test_a_call_with_no_record_of_running_is_unobserved_not_safe() -> None:
    java = PORT_JAVA.replace("        Cobol.store(roomy", "        if (args.length > 9) Cobol.store(roomy")
    counts = {"RT-NUM-TRUNC-BINARY": 1}
    sites = {"ToyService.java:13": {"RT-NUM-TRUNC-BINARY": 1, "#ran": 1}}  # line 14 never ran
    prog = cobolrt_exit_report.build_report(counts, program="TOY", source_text=java,
                                            source_path=Path("ToyService.java"), site_counts=sites)["program"]  # fmt: skip
    assert [s["line"] for s in prog["unobserved"]] == [14] and prog["unobserved_sites"] == 1
    assert [s["line"] for s in prog["kept"]] == [13]
    # a call whose rules fired nowhere in the program is safe whether or not it ran
    clean = cobolrt_exit_report.build_report({}, program="TOY", source_text=java, source_path=Path("ToyService.java"),
                                             site_counts={})["program"]  # fmt: skip
    assert clean["unobserved_sites"] == 0 and clean["safe_sites"] == clean["total_sites"]
    assert "Not Observed" in cobolrt_exit_report.render_markdown(
        cobolrt_exit_report.build_report(counts, program="TOY", source_text=java, source_path=Path("ToyService.java"),
                                         site_counts=sites))  # fmt: skip


def test_proof_run_merges_site_dumps(tmp_path: Path) -> None:
    for i, hits in enumerate((2, 3)):
        d = tmp_path / f"run{i}" / "out"
        d.mkdir(parents=True)
        (d / "RUNTIME-RULE-SITES").write_text(json.dumps({"A.java:7": {"RT-X": hits}, "A.java:9": {"RT-Y": 0}}))
    assert equivalence._collect_runtime_rule_sites(tmp_path) == {"A.java:7": {"RT-X": 5}, "A.java:9": {}}


# line 14 MOVEs a zoned sender holding spaces into a binary item (RT-CBL-MOVE-NONDIGIT-TO-BINARY); line 17 a clean one.
MOVE_JAVA = """\
package ggtest.port;

import ggtest.cobolrt.*;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

public final class ToyService {
    public static void main(String[] args) {
        Charset cs = Cobol.recordCharset(StandardCharsets.ISO_8859_1);
        Storage dirty = new Storage(4);
        Arrays.fill(dirty.bytes, (byte) ' ');
        Field spaces = Field.zoned(dirty, 0, 4, 0, false, false, false);
        Cobol.move(spaces, Field.binary(new Storage(4), 0, 4, 0, false, false), cs);
        Storage clean = new Storage(4);
        Arrays.fill(clean.bytes, (byte) '1');
        Cobol.move(Field.zoned(clean, 0, 4, 0, false, false, false), Field.binary(new Storage(4), 0, 4, 0, false, false), cs);
    }
}
"""


@pytest.mark.skipif(shutil.which("javac") is None, reason="needs a JDK")
def test_a_dirty_zoned_move_to_binary_hits_its_own_site(tmp_path: Path) -> None:
    counts, sites = _run_port(tmp_path, MOVE_JAVA)
    assert counts.get("RT-CBL-MOVE-NONDIGIT-TO-BINARY", 0) == 1
    assert sites.get("ToyService.java:14", {}).get("RT-CBL-MOVE-NONDIGIT-TO-BINARY", 0) == 1
    assert "RT-CBL-MOVE-NONDIGIT-TO-BINARY" not in sites.get("ToyService.java:17", {})


# line 14 MOVEs a dirty zoned sender into an item of its own shape (a byte copy); line 17 a clean one.
SAME_SHAPE_JAVA = MOVE_JAVA.replace("Field.binary(new Storage(4), 0, 4, 0, false, false)",
                                    "Field.zoned(new Storage(4), 0, 4, 0, false, false, false)")  # fmt: skip


@pytest.mark.skipif(shutil.which("javac") is None, reason="needs a JDK")
def test_a_dirty_same_shape_zoned_move_hits_its_own_site(tmp_path: Path) -> None:
    counts, sites = _run_port(tmp_path, SAME_SHAPE_JAVA)
    assert counts.get("RT-CBL-MOVE-NONDIGIT", 0) == 1
    assert sites.get("ToyService.java:14", {}).get("RT-CBL-MOVE-NONDIGIT", 0) == 1
    assert "RT-CBL-MOVE-NONDIGIT" not in sites.get("ToyService.java:17", {})
    assert "RT-NUM-NONDIGIT-GET-SIGN" not in counts  # the look records only the MOVE: no sign was read
