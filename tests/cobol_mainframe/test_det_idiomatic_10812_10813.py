"""#10812 / #10813: the #10728 idiomatic passes must leave a port that compiles.

#10812: `promote_single_paragraph_locals` promoted a field that a one-line 88-level helper still read (CardDemo COBIL00C:
`isConfPayYes()` on `wsConfPayFlg`); its sibling, `parameterize_leaf_methods`, missed call sites in one-line members.
#10813: `build_record_dtos` named a record after a digit-leading 01 item (zECS ZECS001: `record 50702Message`).
#10822: a LINKAGE record with an OCCURS DEPENDING ON table got no record at all; the fields ahead of it have one.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import idiomatic as IDIOM
from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = """package com.example.service;

public class FlagService {
    public int handleCall() {
        return 0;
    }
}
"""

# WS-FLG is assigned first thing in SET-PARA and read nowhere else in the PROCEDURE DIVISION -- except through its
# 88 FLG-YES, which MAIN-PARA tests: the 88's helper method reads the field, so it must stay a field.
COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. FLAG01.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-FLG                PIC X VALUE 'N'.
          88 FLG-YES            VALUE 'Y'.
       01 WS-OUT                PIC X(8) VALUE SPACES.
       01 50702-MESSAGE.
          05 50702-KEY          PIC X(8) VALUE SPACES.
          05 50702-TEXT         PIC X(20) VALUE SPACES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM SET-PARA
           IF FLG-YES
              MOVE 'YES     ' TO WS-OUT
           END-IF
           GOBACK.
       SET-PARA.
           MOVE 'Y' TO WS-FLG.
"""


def _javac(tmp_path: Path, res: P.Result) -> subprocess.CompletedProcess[str]:
    src_root = tmp_path / "src"
    svc_dir = src_root / "com/example/service"
    rt_dir = src_root / "com/example/cobolrt"
    vsam_dir = src_root / "com/example/entity/vsam"
    spring_dir = src_root / "org/springframework/stereotype"
    for d in (svc_dir, rt_dir / "standalone", vsam_dir, spring_dir):
        d.mkdir(parents=True, exist_ok=True)
    (svc_dir / f"{res.service}.java").write_text(res.java, encoding="utf-8")
    for ex in res.extra:
        (svc_dir / f"{ex.service}.java").write_text(ex.java, encoding="utf-8")
    for sub in ("", "standalone"):
        for jf in (P.RUNTIME / sub).glob("*.java"):
            (rt_dir / sub / jf.name).write_text(
                jf.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example"), encoding="utf-8"
            )
    (vsam_dir / "CobolRecords.java").write_text(
        "package com.example.entity.vsam;\n"
        "import java.nio.charset.Charset;\n"
        "import java.nio.charset.StandardCharsets;\n"
        "public final class CobolRecords {\n"
        "    public static Charset charset() { return StandardCharsets.ISO_8859_1; }\n"
        "}\n",
        encoding="utf-8",
    )
    (spring_dir / "Service.java").write_text(
        "package org.springframework.stereotype;\npublic @interface Service {}\n", encoding="utf-8"
    )
    out_dir = tmp_path / "classes"
    out_dir.mkdir()
    return subprocess.run(  # noqa: S603 -- javac with generated file paths
        ["javac", "-encoding", "UTF-8", "-d", str(out_dir), *[str(p) for p in src_root.rglob("*.java")]],  # noqa: S607
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def test_a_field_an_88_helper_reads_stays_a_field_and_a_digit_led_record_is_named_legally(tmp_path: Path) -> None:
    src = tmp_path / "FLAG01.cbl"
    src.write_text(COBOL, encoding="utf-8")
    res = P.translate(src, [], STUB, "com.example", project=tmp_path, style="structured", typed=True, idiomatic=True)
    ist = res.stats["idiomatic"]
    # #10812: the 88 helper reads the field, so it is not promoted
    assert "wsFlg" not in ist["promoted_locals"]
    assert "    private String wsFlg;" in res.java
    # #10813: 01 50702-MESSAGE -> a legal record name, prefixed as its components are
    dto = next(ex for ex in res.extra if ex.service == ist["record_dtos"])
    assert "public record R50702Message(" in dto.java
    assert "record 50702" not in dto.java

    if shutil.which("javac") is None:
        pytest.skip("javac not installed")
    proc = _javac(tmp_path, res)
    assert proc.returncode == 0, f"javac failed:\n{proc.stderr}"


def test_promotion_counts_one_line_members() -> None:
    """The pass itself: a one-line member naming the field blocks promotion; without it the field is promoted."""
    body = (
        "public class S {\n"
        "    private String wsFlg;\n"
        "\n"
        "    private void setPara() {\n"
        '        wsFlg = "Y";\n'
        "    }\n"
        "\n"
        '    private boolean isFlgYes() { return wsFlg.equals("Y"); }\n'
        "}\n"
    )
    kept, promoted = IDIOM.promote_single_paragraph_locals(body)
    assert promoted == [] and kept == body
    without_helper = body.replace('    private boolean isFlgYes() { return wsFlg.equals("Y"); }\n', "")
    out, promoted = IDIOM.promote_single_paragraph_locals(without_helper)
    assert promoted == ["wsFlg"]
    assert '        String wsFlg = "Y";' in out


def test_parameterized_leaf_call_in_a_one_line_member_is_rewritten() -> None:
    """#10812's sibling: a call to a parameterized leaf inside a one-line member gets the arguments too."""
    body = (
        "public class S {\n"
        "    private String wsLabel;\n"
        "\n"
        "    private void mainPara() {\n"
        "        formatLeaf();\n"
        "    }\n"
        "\n"
        "    private void formatLeaf() {\n"
        "        System.out.println(wsLabel);\n"
        "    }\n"
        "\n"
        "    private void again() { formatLeaf(); }\n"
        "}\n"
    )
    out, changes = IDIOM.parameterize_leaf_methods(body)
    assert changes == [{"method": "formatLeaf", "params": ["wsLabel"], "call_sites": 2}]
    assert "private void again() { formatLeaf(wsLabel); }" in out
    assert "formatLeaf();" not in out


ODO_COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. FLAG02.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-OUT                PIC X(8) VALUE SPACES.
       LINKAGE SECTION.
       01 LS-LIST.
          05 LS-COUNT           PIC S9(8) BINARY.
          05 LS-FLAG            PIC X.
          05 LS-ROW OCCURS 1 TO 5 TIMES DEPENDING ON LS-COUNT.
             10 LS-ROW-ID       PIC 9(8).
          05 LS-TAIL            PIC X(4).
       01 LS-PLAIN.
          05 LS-NAME            PIC X(8).
       PROCEDURE DIVISION USING LS-LIST LS-PLAIN.
       MAIN-PARA.
           MOVE LS-FLAG TO WS-OUT
           GOBACK.
"""


def test_the_fields_ahead_of_a_variable_table_are_a_record_with_no_codec(tmp_path: Path) -> None:
    src = tmp_path / "FLAG02.cbl"
    src.write_text(ODO_COBOL, encoding="utf-8")
    res = P.translate(src, [], STUB, "com.example", project=tmp_path, style="structured", typed=True, idiomatic=True)
    dto = next(ex for ex in res.extra if ex.service == res.stats["idiomatic"]["record_dtos"])
    # the table's rows, and what follows them, have no fixed place
    assert "public record LsList(long lsCount, String lsFlag) {}" in dto.java
    # no codec for it: a typed entry would hand back a record without the table
    assert [lay.cobol_name for lay in res.record_layouts] == ["LS-PLAIN"]

    if shutil.which("javac") is None:
        pytest.skip("javac not installed")
    proc = _javac(tmp_path, res)
    assert proc.returncode == 0, f"javac failed:\n{proc.stderr}"


def test_a_field_a_port_adapter_assigns_through_a_helper_is_not_passed_as_a_parameter() -> None:
    """GenApp LGUCUS01 (the det port failed its own proof): the FORMATTIME adapter ends in `unpack_wsDate()`, which is
    what assigns `wsDate`, so `writeErrorMessage` was given the blank value its caller held (the 01011900 date and the
    time of the error record came out as spaces). The guard for fields a port assigns looked only at assignments written
    in the adapter itself."""
    body = (
        "public class S {\n"
        "    private String wsDate;\n"
        "    private String emDate;\n"
        "    private String wsLabel;\n"
        "\n"
        "    private void unpack_wsDate() {\n"
        "        wsDate = Cobol.text(area);\n"
        "    }\n"
        "\n"
        "    private void mainPara() {\n"
        "        writeMsg();\n"
        "    }\n"
        "\n"
        "    private void writeMsg() {\n"
        "        ports.formattime();\n"
        "        emDate = Cobol.fit(wsDate, 8);\n"
        "        System.out.println(wsLabel);\n"
        "    }\n"
        "\n"
        "    private final class PortsAdapter implements Ports {\n"
        "        public void formattime() {\n"
        "            unpack_wsDate();\n"
        "        }\n"
        "    }\n"
        "}\n"
    )
    out, changes = IDIOM.parameterize_leaf_methods(body)
    assert changes == [{"method": "writeMsg", "params": ["wsLabel"], "call_sites": 1}], changes
    assert "writeMsg(String wsLabel)" in out
    assert "wsDate," not in out.split("writeMsg(")[1].split(")")[0]
