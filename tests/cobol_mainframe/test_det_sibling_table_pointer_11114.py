"""#11114: a CALL to a sibling program of the same source whose record holds a fixed table, POINTERs or a REDEFINES.

DBB epscsmrd.cbl's EPSCSMRO passes EPSCSMRC `INSTRUCTIONS`, an `OCCURS 22` table with four POINTERs per element. IBM
Enterprise COBOL LR, CALL statement, BY REFERENCE: the calling program's data item "occupies the same storage area as
the data item in the called program". The port passes a copy and copies it back, so a POINTER leading back into an item passed BY REFERENCE is refused at run time
(register L8, ASSUMED).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import test_det_epscsmrd_holes_5106 as h  # noqa: E402
import test_det_programs as tdp  # noqa: E402
import test_det_sibling_by_value_11114 as bv  # noqa: E402

_TABLE = ["01 {0}.", "   05 {0}-E OCCURS 3 INDEXED BY {0}X.", "      10 {0}-P POINTER.", "      10 {0}-L PIC 9(9) COMP.",
          "      10 {0}-T PIC X(2)."]  # fmt: skip


def _table(name: str) -> list[str]:
    return [line.format(name) for line in _TABLE]


_CALLER = ["WORKING-STORAGE SECTION.", "01 BUF PIC X(8) VALUE 'ABCDEFGH'.", *_table("TAB"), "01 REC.",
           "   05 NUM PIC 9(4).", "   05 ALT REDEFINES NUM PIC X(4).", "01 N PIC 9(4)."]  # fmt: skip
_CALL = "CALL 'SIB' USING TAB REC"
_MAIN = ["SET TAB-P(2) TO ADDRESS OF BUF", "MOVE 4 TO TAB-L(2)", "MOVE 'ab' TO TAB-T(3)", "MOVE 12 TO NUM", _CALL,
         "MOVE TAB-L(2) TO N", "DISPLAY N ' ' TAB-T(1) ' ' TAB-T(3) ' ' ALT ' ' BUF", "STOP RUN."]  # fmt: skip
_CALLEE = ["WORKING-STORAGE SECTION.", "01 N PIC 9(4).", "LINKAGE SECTION.", *_table("LT"), "01 LR.",
           "   05 LNUM PIC 9(4).", "   05 LALT REDEFINES LNUM PIC X(4).", "01 VIEW-REC PIC X(8)."]  # fmt: skip
_BODY = ["MOVE LT-L(2) TO N", "DISPLAY N ' ' LT-T(3) ' ' LALT", "SET ADDRESS OF VIEW-REC TO LT-P(2)",
         "MOVE 'xy' TO VIEW-REC(1:2)", "ADD 1 TO LT-L(2)", "MOVE 'cd' TO LT-T(1)", "MOVE 'WXYZ' TO LALT",
         "GOBACK."]  # fmt: skip
# the callee reads the caller's table and redefinition, and its writes (one through a pointer) reach the caller
_OUT = "0004 ab 0012\n0005 cd ab WXYZ xyCDEFGH\n"


def _progs(le: bool = True, main: list[str] | None = None, callee: list[str] | None = None) -> dict[str, list[str]]:
    main = main or _MAIN
    data, body = ([*_CALLER, *bv._LE_DATA], [*bv._REGISTER, *main]) if le else (_CALLER, main)
    sib = h._le_program("SIB", callee or _CALLEE, _BODY, " USING LT LR")
    progs = {"HNDL": h._le_program("HNDL", data, body), "SIB": sib}
    if le:
        progs["HAND"] = h._ptr_handler("HAND", 10)
    return progs


def test_the_call_translates_in_both_programs():
    pytest.importorskip("tree_sitter_language_pack")
    r = h._translated_program(_progs())
    assert [x.stats["holes"] for x in (r, *r.extra)] == [[], [], []]
    # one POINTER per occurrence of the table, 10 bytes past the last (8 + 4 + 2 per element)
    assert 'DetMvs.refusePointerInto("SIB", ' in r.java and "new int[] {0, 14, 28}" in r.java
    assert "changed under the CALL" in r.java


def test_a_table_without_pointers_takes_no_check():
    pytest.importorskip("tree_sitter_language_pack")
    progs = {"HNDL": h._le_program("HNDL", ["WORKING-STORAGE SECTION.", "01 T.", "   05 E PIC X OCCURS 3."],
                                   ["CALL 'SIB' USING T", "STOP RUN."]),
             "SIB": h._le_program("SIB", ["LINKAGE SECTION.", "01 L.", "   05 F PIC X OCCURS 3."], ["GOBACK."],
                                  " USING L")}  # fmt: skip
    r = h._translated_program(progs)
    assert r.stats["holes"] == []
    assert "refusePointerInto" not in r.java and "changed under the CALL" not in r.java


@pytest.mark.parametrize(
    "item",
    [
        ["01 A.", "   05 C PIC 9.", "   05 B PIC X OCCURS 1 TO 3 DEPENDING ON C."],
        ["01 A.", "   05 B USAGE INDEX."],
        ["01 A.", "   05 B COMP-2."],
    ],
)
def test_a_layout_the_entry_does_not_take_stays_refused_by_name(item):
    pytest.importorskip("tree_sitter_language_pack")
    progs = {"HNDL": h._le_program("HNDL", ["WORKING-STORAGE SECTION.", *item], ["CALL 'SIB' USING A", "STOP RUN."]),
             "SIB": h._le_program("SIB", ["LINKAGE SECTION.", *item], ["GOBACK."], " USING A")}  # fmt: skip
    holes = h._translated_program(progs).stats["holes"]
    assert len(holes) == 1 and "SIB" in holes[0], holes


def test_a_cics_tasks_pointers_are_not_checked_so_its_call_stays_refused(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    progs = {"HNDL": h._le_program("HNDL", ["WORKING-STORAGE SECTION.", "01 T.", "   05 P POINTER."],
                                   ["CALL 'SIB' USING T", "STOP RUN."]),
             "SIB": h._le_program("SIB", ["LINKAGE SECTION.", "01 L.", "   05 Q POINTER."], ["GOBACK."],
                                  " USING L")}  # fmt: skip
    (tmp_path / "HNDL.cbl").write_text("".join(h._fixed(p) for p in progs.values()), encoding="utf-8")
    vsam = tmp_path / "project/src/main/java" / h.PKG / "entity/vsam"
    vsam.mkdir(parents=True)
    (vsam / "CobolRecords.java").write_text("public class CobolRecords {}\n", encoding="utf-8")
    stub = "public class HndlService {\n    public void runTask(CicsTask task) {}\n}\n"
    holes = P.translate(tmp_path / "HNDL.cbl", [], stub, h.PKG, {}, tmp_path / "project").stats["holes"]
    assert len(holes) == 1 and "SIB: a sibling program of this source" in holes[0], holes


def _run(r, tmp_path) -> subprocess.CompletedProcess[bytes]:
    from gitgalaxy.tools.cobol_to_java.det import program as P

    pkg = h.PKG

    def plain(s: str) -> str:
        return s.replace("import org.springframework.stereotype.Service;\n", "").replace("@Service\n", "")

    files = {f"{pkg}/service/{x.service}.java": plain(x.java) for x in (r, *r.extra)}
    files |= {
        f"{pkg}/{k}": v for k, v in P.runtime_files(pkg, batch=False).items() if not k.startswith("cobolrt/cics/")
    }
    files["org/springframework/beans/factory/ObjectProvider.java"] = (
        "package org.springframework.beans.factory;\npublic interface ObjectProvider<T> { T getObject(); }\n"
    )
    files.setdefault(f"{pkg}/call/CobolRef.java", (
        f"package {pkg}.call;\npublic final class CobolRef<T> {{ private T v; public CobolRef(T v) {{ this.v = v; }}"
        " public static <T> CobolRef<T> of(T v) { return new CobolRef<>(v); } public T get() { return v; }"
        " public void set(T v) { this.v = v; } }\n"
    ))  # fmt: skip
    files[f"{pkg}/entity/vsam/CobolRecords.java"] = (
        f"package {pkg}.entity.vsam;\npublic final class CobolRecords {{ public static java.nio.charset.Charset charset()"
        " { return java.nio.charset.StandardCharsets.ISO_8859_1; } }\n"
    )
    files["Main.java"] = (
        f"public class Main {{ public static void main(String[] a) {{ new {pkg}.service.HndlService("
        f"() -> new {pkg}.service.HandService(), () -> new {pkg}.service.SibService()).runProgram(); }} }}\n"
    )
    src = tmp_path / "java"
    for rel, text in files.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text(text, encoding="utf-8")
    jdk = tdp._java()
    tdp.javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),
                   *sorted(str(f) for f in src.rglob("*.java"))], check=True)  # fmt: skip
    return subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",  # noqa: S603
                           str(tmp_path / "classes"), "Main"], capture_output=True, check=False)  # fmt: skip


@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.parametrize("typed", [False, True])
def test_the_port_prints_what_ibms_rules_say(typed, tmp_path):
    r = bv._typed(_progs(), tmp_path) if typed else h._translated_program(_progs())
    out = _run(r, tmp_path)
    assert out.returncode == 0, out.stderr.decode("utf-8", "backslashreplace")
    assert out.stdout.decode("utf-8") == _OUT


@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_a_pointer_into_a_passed_item_is_refused_at_run_time(tmp_path):
    main = ["SET TAB-P(2) TO ADDRESS OF REC", _CALL, "STOP RUN."]
    out = _run(h._translated_program(_progs(main=main)), tmp_path)
    assert out.returncode != 0
    assert b"points into an item passed BY REFERENCE" in out.stderr, out.stderr


def _pair(data: list[str], main: list[str], linkage: list[str], body: list[str], using: str):
    progs = {"HNDL": h._le_program("HNDL", ["WORKING-STORAGE SECTION.", *data, *bv._LE_DATA], [*bv._REGISTER, *main, "STOP RUN."]),
             "SIB": h._le_program("SIB", ["LINKAGE SECTION.", *linkage], [*body, "GOBACK."], using),
             "HAND": h._ptr_handler("HAND", 10)}  # fmt: skip
    return h._translated_program(progs)


@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.parametrize(
    ("data", "main", "linkage", "body", "using", "said"),
    [
        # a POINTER passed BY VALUE (#11253) into an item of the same CALL
        (
            ["01 A PIC X(8).", "01 P POINTER."],
            ["SET P TO ADDRESS OF A", "CALL 'SIB' USING BY VALUE P BY REFERENCE A"],
            ["01 LP POINTER.", "01 LA PIC X(8)."],
            [],
            " USING BY VALUE LP BY REFERENCE LA",
            b"points into an item passed BY REFERENCE",
        ),
        # one that starts before the passed item and runs into it: seen by what it wrote
        (
            ["01 G.", "   05 G1 PIC X(4).", "   05 G2 PIC X(4).", "01 P POINTER."],
            ["SET P TO ADDRESS OF G", "CALL 'SIB' USING P G2"],
            ["01 LP POINTER.", "01 LA PIC X(4).", "01 VIEW-REC PIC X(8)."],
            ["SET ADDRESS OF VIEW-REC TO LP", "MOVE ALL 'z' TO VIEW-REC"],
            " USING LP LA",
            b"changed under the CALL",
        ),
    ],
)
def test_what_a_copy_would_get_wrong_is_refused_at_run_time(data, main, linkage, body, using, said, tmp_path):
    r = _pair(data, main, linkage, body, using)
    assert [x.stats["holes"] for x in (r, *r.extra)] == [[], [], []]
    out = _run(r, tmp_path)
    assert out.returncode != 0
    assert said in out.stderr, out.stderr


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"),
                    reason="needs Docker (the GnuCOBOL oracle)")  # fmt: skip
def test_the_expected_output_is_gnucobols(tmp_path):
    out = tdp._cobol("".join(h._fixed(p) for p in _progs(le=False).values()), tmp_path)
    assert out[out.index("0004 ") :] == _OUT, out  # the compiler's warnings come first
