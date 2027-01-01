"""#11664: a DTO's binary property is a caller's bytes, so the det port stores them as they are.

A COBOL caller can hand over a COMP value larger than the PICTURE (S9(9)V99 COMP holds 8 bytes). The callee receives
those bytes: no MOVE runs, so no TRUNC(STD) may cut the value. COBOL statements in the port still truncate.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("tree_sitter_language_pack")

from gitgalaxy.tools.cobol_to_java.det import cics as C
from gitgalaxy.tools.cobol_to_java.det import gen as G
from gitgalaxy.tools.cobol_to_java.det import idiomatic as I
from gitgalaxy.tools.cobol_to_java.det import program as P

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from javac_server import javac as javac_run

# (property, Java type, PICTURE, USAGE, offset, bytes, OCCURS)
LEAVES = [
    ("amount", "BigDecimal", "S9(9)V99", "COMP", 0, 8, 1),
    ("rate", "BigDecimal", "S9(2)V9(3)", "BINARY", 8, 4, 1),
    ("half", "Integer", "S9(4)", "COMP-4", 12, 2, 1),
    ("count", "Integer", "9(4)", "COMP", 14, 2, 1),
    ("wide", "BigDecimal", "9(18)", "COMP", 16, 8, 1),
    ("table", "Integer", "S9(4)", "COMP", 24, 2, 2),
    ("native", "Integer", "S9(4)", "COMP-5", 28, 2, 1),
    ("packed", "Integer", "S9(3)", "COMP-3", 30, 2, 1),
    ("shown", "Integer", "9(3)", "DISPLAY", 32, 3, 1),
]


def _codec() -> str:
    cics = C.Cics.__new__(C.Cics)
    dto = C.Dto(cls="R", leaves=[C.Leaf(v, j, v.upper(), p, u, o, s, occurs=n) for v, j, p, u, o, s, n in LEAVES])
    factory = SimpleNamespace(dto_classes=False, trunc_opt=False)
    factory._factory = lambda it, storage, offset: G.Gen._factory(factory, it, storage, offset)
    factory.factory = lambda it, storage, offset: G.Gen.factory(factory, it, storage, offset)
    cics.codecs, cics.gp, cics.g = {}, SimpleNamespace(dto=lambda _cls: dto), factory
    cics.codec("R")
    return "\n".join(cics.codecs["R"])


def test_only_binary_loads_take_the_caller_bytes() -> None:
    lines = [ln for ln in _codec().split("\n") if "Cobol.move(" in ln]
    kept = {ln.split("d.get")[1].split("(")[0] for ln in lines if ").callerBytes(), CS)" in ln}
    assert kept == {"Amount", "Rate", "Half", "Count", "Wide", "Table"}  # COMP-5, COMP-3, DISPLAY are as they were
    assert "callerBytes" not in _codec().split("fill_R(")[1]


def test_the_idiomatic_helper_still_takes_the_load() -> None:
    line = next(ln for ln in _codec().split("\n") if "d.getAmount()" in ln)
    out, count = I.plain_number_move("class C {\n" + line + "\n}\n")
    assert count == 1
    assert "moveNumber(d.getAmount(), Field.binary(s, base + 0, 11, 2, true, false).callerBytes());" in out


PROBE = """
import com.example.cobolrt.*;
import java.math.BigDecimal;
import java.nio.charset.Charset;
import java.util.List;

public class Probe {
    static final Charset CS = Charset.forName("IBM037");

    public static class R {
        BigDecimal amount, rate, wide;
        Integer half, count, native_, packed, shown;
        List<Integer> table;
        BigDecimal getAmount() { return amount; }
        BigDecimal getRate() { return rate; }
        BigDecimal getWide() { return wide; }
        Integer getHalf() { return half; }
        Integer getCount() { return count; }
        Integer getNative() { return native_; }
        Integer getPacked() { return packed; }
        Integer getShown() { return shown; }
        List<Integer> getTable() { return table; }
        void setAmount(BigDecimal v) { amount = v; }
        void setRate(BigDecimal v) { rate = v; }
        void setWide(BigDecimal v) { wide = v; }
        void setHalf(Integer v) { half = v; }
        void setCount(Integer v) { count = v; }
        void setNative(Integer v) { native_ = v; }
        void setPacked(Integer v) { packed = v; }
        void setShown(Integer v) { shown = v; }
        void setTable(List<Integer> v) { table = v; }
    }

__CODEC__

    static String state(R d) {
        return d.amount + " " + d.rate + " " + d.half + " " + d.count + " " + d.wide + " " + d.table;
    }

    public static void main(String[] args) {
        Cobol.swapTruncBinary(true);  // TRUNC(STD), as the port runs a program compiled with it
        Probe p = new Probe();
        R d = new R();
        d.amount = new BigDecimal("1000200000.00");
        d.rate = new BigDecimal("105.000");
        d.half = -32768;
        d.count = 60000;
        d.wide = new BigDecimal("18000000000000000000");
        d.table = List.of(32767, -12345);
        Storage s = new Storage(35);
        p.in_R(d, s, 0);
        System.out.println(state(p.out_R(s, 0)));
        // the bytes are big-endian
        System.out.println(Cobol.rawUnsigned(Field.group(s, 0, 8)));
        // a value inside the PICTURE, and an absent one
        d.half = 1234;
        d.count = null;
        d.table = null;
        p.in_R(d, s, 0);
        R back = p.out_R(s, 0);
        System.out.println(back.half + " " + back.count + " " + back.table);
        // a COBOL MOVE into the same item still truncates
        Field f = Field.binary(s, 12, 4, 0, true, false);
        Cobol.move(new BigDecimal("12345"), f, CS);
        System.out.println(Cobol.num(f, CS));
        // TRUNC(OPT) keeps its stop
        Cobol.swapTruncOpt(true);
        d.half = 12345;
        try {
            p.in_R(d, s, 0);
            System.out.println("stored");
        } catch (RuntimeException e) {
            System.out.println("stopped");
        }
    }
}
"""


def test_the_port_keeps_a_value_past_the_picture(tmp_path: Path) -> None:
    javac, java = shutil.which("javac"), shutil.which("java")
    if not javac or not java:
        pytest.skip("no JDK")
    runtime = tmp_path / "com" / "example" / "cobolrt"
    runtime.mkdir(parents=True)
    for file in [*P.RUNTIME.glob("*.java"), *(P.RUNTIME / "standalone").glob("*.java")]:
        text = file.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example")
        (runtime / file.name).write_text(text, encoding="utf-8")
    (tmp_path / "Probe.java").write_text(PROBE.replace("__CODEC__", _codec()), encoding="utf-8")
    argv = [javac, "-encoding", "utf-8", "-d", str(tmp_path / "out"), str(tmp_path / "Probe.java")]
    argv += [str(p) for p in runtime.glob("*.java")]
    built = javac_run(argv, capture_output=True, encoding="utf-8")
    assert built.returncode == 0, built.stderr
    res = subprocess.run(
        [java, "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path / "out"), "Probe"],
        capture_output=True,
        encoding="utf-8",
        timeout=60,
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout.split("\n")[:5] == [
        "1000200000.00 105.000 -32768 60000 18000000000000000000 [32767, -12345]",
        "100020000000",
        "1234 0 [0, 0]",
        "2345",
        "stopped",
    ]
