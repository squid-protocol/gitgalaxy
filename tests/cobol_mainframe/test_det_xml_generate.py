"""XML GENERATE (register X82, ASSUMED, oracle-unbacked, #6492): translated from IBM Enterprise COBOL 6.4 Language
Reference. The runtime is compiled and executed on real bytes; shapes outside the modelled slice are refused by name."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

pytest.importorskip("tree_sitter_language_pack")

from javac_server import javac as javac_run  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import program as P  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import stmt as S  # noqa: E402


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


DATA = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROG.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  REC.
           05  CUST-NAME  PIC X(8) VALUE 'A&B <1>'.
           05  FILLER     PIC X.
           05  AMT        PIC S9(3)V99 VALUE -12.5.
           05  ADDR.
               10  CITY   PIC X(4) VALUE 'Rome'.
       01  OUT  PIC X(200).
       01  N    PIC 9(4).
       PROCEDURE DIVISION.
"""


def _translate(tmp_path, *body: str, data: str = DATA):
    src = tmp_path / "PROG.cbl"
    src.write_text(data + "".join(f"           {b}\n" for b in body) + "           GOBACK.\n", encoding="utf-8")
    return P.translate(src, [], "public class ProgService { }", "t")


def test_xml_generate_translates_group_with_count_and_declaration(tmp_path):
    r = _translate(
        tmp_path,
        "XML GENERATE OUT FROM REC COUNT IN N",
        "    WITH XML-DECLARATION END-XML",
    )
    assert r.stats["holes"] == []
    assert "XmlGenerate.generate(" in r.java
    assert 'XmlGenerate.group("REC"' in r.java
    assert 'XmlGenerate.text("CUST-NAME"' in r.java
    assert 'XmlGenerate.number("AMT"' in r.java
    assert "CS, true)" in r.java


def test_xml_generate_with_attributes_and_type_of_and_name_of(tmp_path):
    r = _translate(
        tmp_path,
        "XML GENERATE OUT FROM REC WITH ATTRIBUTES",
        "    NAME OF CUST-NAME IS 'who'",
        "    TYPE OF AMT IS ELEMENT CITY IS CONTENT",
        "    SUPPRESS ADDR",
        "END-XML",
    )
    assert r.stats["holes"] == []
    line = next(x for x in r.java.splitlines() if "XmlGenerate.generate" in x)
    assert 'XmlGenerate.attribute(t.cobolrt.XmlGenerate.text("who"' in line
    assert 'XmlGenerate.number("AMT"' in line
    assert "XmlGenerate.attribute(t.cobolrt.XmlGenerate.number" not in line
    assert "ADDR" not in line


def test_xml_generate_exception_phrases_and_xml_code(tmp_path):
    r = _translate(
        tmp_path,
        "XML GENERATE OUT FROM REC COUNT IN N",
        "    ON EXCEPTION DISPLAY XML-CODE",
        "    NOT ON EXCEPTION DISPLAY 'OK'",
        "END-XML",
    )
    assert r.stats["holes"] == []
    assert "XmlGenerate.tryGenerate(" in r.java
    assert "XmlGenerate.CODE_TOO_SMALL" in r.java
    assert "GG-XML-CODE" in r.java or "GG_XML_CODE" in r.java


@pytest.mark.parametrize(
    "stmt, why",
    [
        ("XML GENERATE OUT FROM REC ENCODING 1208 END-XML", "ENCODING phrase"),
        ("XML GENERATE OUT FROM REC NAMESPACE IS 'urn:x' END-XML", "NAMESPACE phrase"),
        ("XML GENERATE OUT FROM REC WITH BOGUS END-XML", "WITH BOGUS"),
        ("XML GENERATE OUT FROM REC TYPE OF CUST-NAME IS BOGUS END-XML", "expected ATTRIBUTE, ELEMENT or CONTENT"),
    ],
)
def test_unmodelled_xml_generate_shapes_are_refused_by_name(tmp_path, stmt, why):
    r = _translate(tmp_path, stmt)
    assert len(r.stats["holes"]) == 1
    hole = str(r.stats["holes"][0])
    assert "XML GENERATE (Enterprise COBOL): not modelled" in hole and why in hole


def test_xml_generate_parser_unit():
    st = S._xml_generate(
        "XML GENERATE OUT FROM REC COUNT IN N WITH XML-DECLARATION ATTRIBUTES NAME OF CUST-NAME IS 'c' "
        "TYPE OF AMT IS ELEMENT SUPPRESS ADDR END-XML",
        1,
    )
    assert st.kind == "XMLGEN"
    assert st.data["xml_decl"] is True
    assert st.data["with_attributes"] is True
    assert st.data["names"][0][1] == "c"
    assert st.data["types"][0][1] == "ELEMENT"


def test_xml_generate_runtime_executes_and_escapes_correctly(tmp_path):
    jdk = _jdk()
    if jdk is None:
        pytest.skip("no JDK_17 or JAVA_HOME")
    rt = ROOT / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt"
    pkg_dir = tmp_path / "t" / "cobolrt"
    pkg_dir.mkdir(parents=True)
    for name in ("Field.java", "Storage.java", "Cobol.java", "Hole.java", "Hfp.java", "XmlGenerate.java"):
        src = (rt / name).read_text(encoding="utf-8").replace("__PACKAGE__", "t")
        (pkg_dir / name).write_text(src, encoding="utf-8")
    # Also copy any cobolrt helper dependencies referenced by Cobol.java
    for f in rt.glob("*.java"):
        dst = pkg_dir / f.name
        if not dst.exists():
            dst.write_text(f.read_text(encoding="utf-8").replace("__PACKAGE__", "t"), encoding="utf-8")
    driver = tmp_path / "Driver.java"
    driver.write_text(
        """import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.math.BigDecimal;
import t.cobolrt.*;

public class Driver {
    public static void main(String[] args) {
        Charset CS = StandardCharsets.US_ASCII;
        Storage st = new Storage(300);
        Field a = Field.alphanumeric(st, 0, 8, false);
        Field n = Field.zoned(st, 8, 5, 2, true, false, false);
        Field c = Field.alphanumeric(st, 13, 4, false);
        Field out = Field.alphanumeric(st, 20, 200, false);
        Field tiny = Field.alphanumeric(st, 220, 10, false);
        a.putRaw("A&B <1> ".getBytes(CS));
        Cobol.store(n, new BigDecimal("-12.50"), false, CS);
        c.putRaw("Rome".getBytes(CS));

        XmlGenerate.Node g = XmlGenerate.group("REC",
            XmlGenerate.text("CUST-NAME", a),
            XmlGenerate.number("AMT", n),
            XmlGenerate.group("ADDR", XmlGenerate.text("CITY", c))
        );
        int len = XmlGenerate.generate(out, g, CS, false);
        System.out.println("PLAIN=" + len + ":" + new String(st.bytes, 20, len, CS));

        XmlGenerate.Node gAttr = XmlGenerate.group("REC",
            XmlGenerate.attribute(XmlGenerate.text("who", a)),
            XmlGenerate.number("AMT", n),
            XmlGenerate.group("ADDR", XmlGenerate.content(XmlGenerate.text("CITY", c)))
        );
        int len2 = XmlGenerate.generate(out, gAttr, CS, true);
        System.out.println("ATTR=" + len2 + ":" + new String(st.bytes, 20, len2, CS));

        int ov = XmlGenerate.tryGenerate(tiny, g, CS, false);
        System.out.println("OVERFLOW=" + ov);
    }
}
""",
        encoding="utf-8",
    )
    java_files = [*sorted(pkg_dir.glob("*.java")), driver]
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", *(str(f) for f in java_files)], cwd=tmp_path, check=True)
    res = subprocess.run(
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path), "Driver"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    lines = dict(ln.split("=", 1) for ln in res.stdout.strip().splitlines())
    want_plain = "<REC><CUST-NAME>A&amp;B &lt;1&gt;</CUST-NAME><AMT>-12.50</AMT><ADDR><CITY>Rome</CITY></ADDR></REC>"
    want_attr = '<?xml version="1.0" encoding="UTF-8"?><REC who="A&amp;B &lt;1&gt;"><AMT>-12.50</AMT><ADDR>Rome</ADDR></REC>'
    assert lines["PLAIN"] == f"{len(want_plain)}:{want_plain}"
    assert lines["ATTR"] == f"{len(want_attr)}:{want_attr}"
    assert lines["OVERFLOW"] == "-1"
