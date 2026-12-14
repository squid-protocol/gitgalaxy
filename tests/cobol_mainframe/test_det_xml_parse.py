"""XML PARSE (register X83, ASSUMED, oracle-unbacked, #6492): translated from IBM Enterprise COBOL 6.4 Language
Reference. The runtime is compiled and executed on real XML bytes; shapes outside the modelled slice are refused."""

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


PROG = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. XPARSE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  DOC   PIC X(120).
       01  LAST-EV PIC X(30).
       PROCEDURE DIVISION.
       MAIN-PARA.
{body}
           GOBACK.
       XML-HANDLER.
           MOVE XML-EVENT TO LAST-EV
           DISPLAY XML-TEXT.
       XML-HANDLER-END.
           EXIT.
"""


def _translate(tmp_path, *body: str):
    src = tmp_path / "XPARSE.cbl"
    src.write_text(PROG.format(body="\n".join(f"           {b}" for b in body)), encoding="utf-8")
    return P.translate(src, [], "public class XparseService { }", "t")


def test_xml_parse_translates_processing_procedure_and_special_registers(tmp_path):
    r = _translate(
        tmp_path,
        "XML PARSE DOC PROCESSING PROCEDURE XML-HANDLER",
        "    THRU XML-HANDLER-END",
        "    ON EXCEPTION DISPLAY XML-CODE",
        "    NOT ON EXCEPTION DISPLAY 'OK'",
        "END-XML",
    )
    assert r.stats["holes"] == []
    assert "XmlParse.tryParse(" in r.java
    assert "GG_XML_EVENT" in r.java or "GG-XML-EVENT" in r.java
    assert "GG_XML_TEXT" in r.java or "GG-XML-TEXT" in r.java
    assert "GG_XML_CODE" in r.java or "GG-XML-CODE" in r.java


@pytest.mark.parametrize(
    "lines, why",
    [
        (["XML PARSE DOC ENCODING 1208", "    PROCESSING PROCEDURE XML-HANDLER END-XML"], "ENCODING phrase"),
        (["XML PARSE DOC VALIDATING WITH XSD", "    PROCESSING PROCEDURE XML-HANDLER END-XML"], "VALIDATING phrase"),
        (["XML PARSE DOC PROCESSING XML-HANDLER END-XML"], "PROCESSING without PROCEDURE"),
        (["XML PARSE DOC END-XML"], "no PROCESSING PROCEDURE"),
    ],
)
def test_unmodelled_xml_parse_shapes_are_refused_by_name(tmp_path, lines, why):
    r = _translate(tmp_path, *lines)
    assert any("XML PARSE (Enterprise COBOL): not modelled" in str(h) and why in str(h) for h in r.stats["holes"])


def test_xml_parse_parser_unit():
    st = S._xml_parse("XML PARSE DOC PROCESSING PROCEDURE IS H1 THRU H2 END-XML", 1)
    assert st.kind == "XMLPARSE"
    assert st.data["proc"] == "H1" and st.data["thru"] == "H2"


def test_xml_parse_runtime_delivers_events_and_handles_stop_and_errors(tmp_path):
    jdk = _jdk()
    if jdk is None:
        pytest.skip("no JDK_17 or JAVA_HOME")
    rt = ROOT / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt"
    pkg_dir = tmp_path / "t" / "cobolrt"
    pkg_dir.mkdir(parents=True)
    for f in rt.glob("*.java"):
        (pkg_dir / f.name).write_text(f.read_text(encoding="utf-8").replace("__PACKAGE__", "t"), encoding="utf-8")
    driver = tmp_path / "Driver.java"
    driver.write_text(
        """import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.List;
import t.cobolrt.*;

public class Driver {
    public static void main(String[] args) {
        Charset CS = StandardCharsets.US_ASCII;
        Storage st = new Storage(600);
        Field doc = Field.alphanumeric(st, 0, 120, false);
        Field ev = Field.alphanumeric(st, 120, 30, false);
        Field tx = Field.alphanumeric(st, 150, 256, false);
        Field cd = Field.binary(st, 420, 4, 0, true, false);

        String xml = "<?xml version=\\"1.0\\"?><REC id=\\"7\\"><NAME>A&amp;B</NAME><EMPTY/></REC>";
        byte[] pad = new byte[120];
        java.util.Arrays.fill(pad, (byte) ' ');
        System.arraycopy(xml.getBytes(CS), 0, pad, 0, xml.length());
        doc.putRaw(pad);

        List<String> events = new ArrayList<>();
        int rc = XmlParse.tryParse(doc, ev, tx, cd, CS, () -> {
            String e = Cobol.text(ev, CS).trim();
            String v = Cobol.text(tx, CS).trim();
            events.add(e + ":" + v);
        });
        System.out.println("RC=" + rc);
        System.out.println("EVENTS=" + String.join("|", events));

        // Early stop via XML-CODE = -1
        List<String> stopped = new ArrayList<>();
        int rcStop = XmlParse.tryParse(doc, ev, tx, cd, CS, () -> {
            String e = Cobol.text(ev, CS).trim();
            stopped.add(e);
            if ("START-OF-ELEMENT".equals(e)) {
                Cobol.store(cd, BigDecimal.valueOf(-1), false, CS);
            }
        });
        System.out.println("STOP=" + rcStop + ":" + String.join(",", stopped));

        // Malformed XML -> EXCEPTION with XML-CODE 100
        String bad = "<A><B></A>";
        java.util.Arrays.fill(pad, (byte) ' ');
        System.arraycopy(bad.getBytes(CS), 0, pad, 0, bad.length());
        doc.putRaw(pad);
        List<String> badEv = new ArrayList<>();
        int rcBad = XmlParse.tryParse(doc, ev, tx, cd, CS, () -> {
            badEv.add(Cobol.text(ev, CS).trim() + "=" + Cobol.num(cd, CS).intValue());
        });
        System.out.println("BAD=" + rcBad + ":" + badEv.get(badEv.size() - 1));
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
    assert lines["RC"] == "0"
    assert (
        lines["EVENTS"]
        == 'START-OF-DOCUMENT:<?xml version="1.0"?><REC id="7"><NAME>A&amp;B</NAME><EMPTY/></REC>'
        "|VERSION-INFORMATION:1.0|START-OF-ELEMENT:REC|ATTRIBUTE-NAME:id|ATTRIBUTE-CHARACTERS:7"
        "|START-OF-ELEMENT:NAME|CONTENT-CHARACTERS:A&B|END-OF-ELEMENT:NAME"
        "|START-OF-ELEMENT:EMPTY|END-OF-ELEMENT:EMPTY|END-OF-ELEMENT:REC|END-OF-DOCUMENT:"
    )
    assert lines["STOP"] == "-1:START-OF-DOCUMENT,VERSION-INFORMATION,START-OF-ELEMENT"
    assert lines["BAD"] == "100:EXCEPTION=100"
