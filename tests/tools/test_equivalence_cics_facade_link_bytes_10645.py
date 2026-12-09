"""#10645: the facade reads a raw String / byte[] LINK COMMAREA as the bytes of the linked program's layout.

A model port that LINKs with `link("HCAZERRS", messageString, n)` passed a String where the facade wanted the target's
contract DTO and was refused ("no layout converts one into the other"). In CICS a COMMAREA is bytes: the facade now
reads a byte[] as the layout's bytes and a String as those bytes in the port's page, through the target's own
`fromCommarea`. A wrong length, or a target with no layout, is still refused by name, never padded or guessed.
The real `convertLayout` text is compiled against stub DTOs."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence_cics as ec  # noqa: E402

_JAVA = ec.FACADE_JAVA


def _convert_layout() -> str:
    start = _JAVA.index("Object convertLayout(String p, Object ca, Class<?> type) {")
    return _JAVA[start : _JAVA.index("void entry(String p, String method)", start)]


def test_the_facade_converts_a_string_or_bytes_through_the_target_layout():
    src = _convert_layout()
    assert "ca instanceof byte[] || ca instanceof String" in src
    assert 'type.getMethod("fromCommarea", byte[].class)' in src
    assert "ClassNotFoundException" in src


MAIN = """
import java.lang.reflect.Method;
public class Main {
    static class FacadeRefused extends RuntimeException { FacadeRefused(String m) { super(m); } }
    public static class Layout {
        public final String text;
        Layout(String t) { text = t; }
        public static Layout fromCommarea(byte[] rec) {
            if (rec.length < 4) { throw new IllegalStateException(rec.length + " bytes do not fill Layout's 4-byte record"); }
            return new Layout(new String(rec, 0, 4, java.nio.charset.StandardCharsets.US_ASCII));
        }
    }
    public static class NoLayout {}
    public static class Dto { public byte[] toCommarea() { return "ABCD".getBytes(); } }
    static class Facade {
__BODY__
    }
    static String run(Object ca, Class<?> type) {
        try {
            Object r = new Facade().convertLayout("TARGET", ca, type);
            return r instanceof Layout l ? "ok:" + l.text : "other";
        } catch (FacadeRefused e) {
            return "refused:" + e.getMessage();
        }
    }
    public static void main(String[] a) {
        System.out.println(run("WXYZ", Layout.class));
        System.out.println(run("WXYZ".getBytes(), Layout.class));
        System.out.println(run(new Dto(), Layout.class));
        System.out.println(run("WX", Layout.class));
        System.out.println(run(new byte[0], Layout.class));
        System.out.println(run("WXYZ", NoLayout.class));
    }
}
"""
RECORDS = """package pkg.entity.vsam;
public class CobolRecords { public static java.nio.charset.Charset charset() { return java.nio.charset.StandardCharsets.US_ASCII; } }
"""


@pytest.mark.skipif(shutil.which("javac") is None or shutil.which("java") is None, reason="needs a JDK")
def test_string_bytes_dto_wrong_length_and_no_layout(tmp_path):
    (tmp_path / "pkg" / "entity" / "vsam").mkdir(parents=True)
    (tmp_path / "pkg" / "entity" / "vsam" / "CobolRecords.java").write_bytes(RECORDS.encode())
    body = _convert_layout().replace("__PKG__", "pkg")
    (tmp_path / "Main.java").write_bytes(MAIN.replace("__BODY__", body).encode())
    classes = tmp_path / "classes"
    built = subprocess.run(  # noqa: S603
        ["javac", "-encoding", "UTF-8", "-d", str(classes), str(tmp_path / "Main.java"),
         str(tmp_path / "pkg" / "entity" / "vsam" / "CobolRecords.java")],
        capture_output=True, check=False)  # fmt: skip
    assert built.returncode == 0, built.stderr.decode("utf-8", "backslashreplace")
    out = subprocess.run(  # noqa: S603
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(classes), "Main"],
        capture_output=True, check=True).stdout.decode("utf-8").splitlines()  # fmt: skip
    assert out[0] == "ok:WXYZ"  # a String: the layout's bytes in the port's page
    assert out[1] == "ok:WXYZ"  # a byte[]: the layout's bytes as they are
    assert out[2] == "ok:ABCD"  # another DTO: unchanged, by toCommarea
    assert out[3].startswith("refused:") and "2 bytes do not fill Layout's 4-byte record" in out[3]
    assert out[4].startswith("refused:") and "0 bytes do not fill" in out[4]
    assert out[5].startswith("refused:") and "no layout converts one into the other" in out[5]
