"""#10815: the programmer's own COBOL comments are carried into the det port where they annotate.

A comment block before a statement lands as `//` lines above its Java, before a WHEN above the branch's first
statement, before a paragraph above its `/** NAME. */` Javadoc (which stays exactly that, #8488), before a data item
above its field, before the DATA DIVISION above the class; banners are dropped. A COPY member's line that shares a
number with a commented program line never takes the program's comment.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import comments as CM
from gitgalaxy.tools.cobol_to_java.det import program as P

STUB = """package com.example.service;

public class NoteService {
    public int handleCall() {
        return 0;
    }
}
"""

COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. NOTE01.
      ******************************************************************
      * NOTE01 keeps a running total for the nightly report.
      * Copyright the authors; licensed for testing.
      ******************************************************************
       DATA DIVISION.
       WORKING-STORAGE SECTION.
      * the total carried between calls
       01 WS-TOTAL              PIC 9(5) VALUE 0.
       01 WS-CODE               PIC X VALUE 'A'.
       01 WS-OUT                PIC X(8) VALUE SPACES.
       PROCEDURE DIVISION.
      *-----------------------------------------------------------------
      * Main flow: add one, then classify.
      *-----------------------------------------------------------------
       MAIN-PARA.
      * bump the total before classifying
           ADD 1 TO WS-TOTAL
           EVALUATE WS-CODE
      * an A-code means the account is active
              WHEN 'A'
                 MOVE 'ACTIVE  ' TO WS-OUT
              WHEN OTHER
                 MOVE 'OTHER   ' TO WS-OUT
           END-EVALUATE
           MOVE SPACES TO WS-CODE    *> reset for the next call \\u0041
           GOBACK.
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


def test_comments_land_where_they_annotate_and_the_port_compiles(tmp_path: Path) -> None:
    src = tmp_path / "NOTE01.cbl"
    src.write_text(COBOL, encoding="utf-8")
    res = P.translate(src, [], STUB, "com.example", project=tmp_path, style="structured", typed=False)
    java = res.java
    lines = java.splitlines()

    def above(note: str, target: str) -> None:
        i = next(k for k, ln in enumerate(lines) if ln.strip() == f"// {note}")
        j = next(k for k, ln in enumerate(lines) if k > i and target in ln)
        between = [ln.strip() for ln in lines[i + 1 : j]]
        assert all(b.startswith("//") or b.startswith("/**") for b in between), (note, between)

    # the header, banners dropped, above the class
    assert java.index("// NOTE01 keeps a running total") < java.index("public class NoteService")
    assert "// ****" not in java and "// *---" not in java
    above("the total carried between calls", "Field wsTotal = ")
    above("Main flow: add one, then classify.", "/** MAIN-PARA. */")
    assert "    /** MAIN-PARA. */" in java  # #8488's Javadoc unchanged
    above("bump the total before classifying", "// ADD 1 TO WS-TOTAL")
    above("an A-code means the account is active", "// MOVE 'ACTIVE")
    # the inline *> comment, with javac's \\u escape made harmless
    assert "// reset for the next call \\ u0041" in java  # \\u0041 in the COBOL, javac would decode it
    # comments only: the statement trail is unchanged
    assert res.stats["translated"] == res.stats["statements"]

    if shutil.which("javac") is None:
        pytest.skip("javac not installed")
    proc = _javac(tmp_path, res)
    assert proc.returncode == 0, f"javac failed:\n{proc.stderr}"


def test_a_member_line_with_the_same_number_takes_no_program_comment() -> None:
    raw = [
        "       PROCEDURE DIVISION.",
        "       MAIN-PARA.",
        "      * why we display",
        "           DISPLAY 'HI'",
        "           GOBACK.",
    ]
    sc = CM.parse(raw)
    # a statement from a COPY member at line 4 whose verb is not the program's DISPLAY: nothing
    assert sc.for_statement(4, "MOVE A TO B") == []
    assert sc.for_statement(4, "DISPLAY 'HI'") == ["why we display"]
    assert sc.for_statement(4, "DISPLAY 'HI'") == []  # each comment written once


def test_parse_drops_banners_and_keeps_text_and_indentation() -> None:
    raw = [
        "       DATA DIVISION.",
        "      *=================",
        "      *   step one:",
        "      *     indented detail",
        "      *",
        "       01 WS-A PIC X.",
    ]
    sc = CM.parse(raw)
    assert sc.blocks[6] == ["step one:", "  indented detail"]
    assert sc.header == []
