"""#11114: a CALL to a sibling program of the same source with BY VALUE, POINTER and table-element operands.

DBB epscsmrd.cbl's EPSCSMRC passes its nested programs `BY VALUE` a length, a POINTER and one-byte text, each a table
element at a subscript, and the callees keep their work items in LOCAL-STORAGE. IBM Enterprise COBOL LR: with BY VALUE
"the value of the argument is passed, not a reference to the sending data item", and LOCAL-STORAGE items "are
reallocated" on each invocation.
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

_CALLER = ["WORKING-STORAGE SECTION.", "01 BUF PIC X(8) VALUE 'ABCDEFGH'.", "01 P POINTER.", "01 OPT PIC X VALUE 'K'.",
           "01 IX PIC 9(4) BINARY VALUE 2.", "01 TBL.", "   05 ENT OCCURS 3.", "      10 LEN PIC 9(9) COMP.",
           "      10 PTR POINTER.", "      10 TYP PIC X.", "01 N PIC 9(4)."]  # fmt: skip
_CALL = ["CALL 'SIB' USING BY VALUE OPT BY VALUE PTR(IX)", "    BY REFERENCE LEN(IX) BY VALUE TYP(IX)"]
_SHOW = ["MOVE LEN(IX) TO N", "DISPLAY OPT ' ' N ' ' TYP(IX) ' ' BUF"]
_MAIN = ["MOVE 4 TO LEN(2)", "MOVE 'T' TO TYP(2)", "SET P TO ADDRESS OF BUF", "SET PTR(2) TO P", *_CALL, *_SHOW, *_CALL,
         *_SHOW, "STOP RUN."]  # fmt: skip
_CALLEE = ["WORKING-STORAGE SECTION.", "01 N PIC 9(4).", "LOCAL-STORAGE SECTION.", "01 CNT PIC 9(4) VALUE 1.", "01 TXT PIC X(4) VALUE 'ZZZZ'.", "LINKAGE SECTION.",
           "01 WSP PIC X.", "01 CPTR POINTER.", "01 CLEN PIC 9(9) COMP.", "01 CTYP PIC X.", "01 VIEW-REC PIC X(8)."]  # fmt: skip
_BODY = ["MOVE CLEN TO N", "DISPLAY WSP ' ' N ' ' CTYP ' ' CNT ' ' TXT", "SET ADDRESS OF VIEW-REC TO CPTR",
         "MOVE 'xy' TO VIEW-REC(1:2)", "MOVE 'Q' TO WSP", "MOVE 'Q' TO CTYP", "SET CPTR TO NULL", "ADD 1 TO CNT",
         "ADD 1 TO CLEN", "MOVE 'USED' TO TXT", "GOBACK."]  # fmt: skip
_USING = " USING BY VALUE WSP CPTR\n               BY REFERENCE CLEN BY VALUE CTYP"
# the callee's BY VALUE changes stay its own, its write through the pointer and its BY REFERENCE length reach the
# caller, and its LOCAL-STORAGE starts afresh on the second CALL
_OUT = ("K 0004 T 0001 ZZZZ\nK 0005 T xyCDEFGH\n"
        "K 0005 T 0001 ZZZZ\nK 0006 T xyCDEFGH\n")  # fmt: skip


# A batch unit takes ADDRESS OF only when it registers an LE handler (register L8), so the port's source registers
# one that is never signalled. GnuCOBOL has no CEEHDLR: the oracle runs the same source without these lines.
_LE_DATA = ["01 ROUTINE PROCEDURE-POINTER.", "01 TOKEN POINTER.", "01 FC PIC X(12)."]
_REGISTER = ["SET ROUTINE TO ENTRY 'HAND'", "CALL 'CEEHDLR' USING ROUTINE TOKEN FC"]


def _progs(le: bool = True) -> dict[str, list[str]]:
    data, body = ([*_CALLER, *_LE_DATA], [*_REGISTER, *_MAIN]) if le else (_CALLER, _MAIN)
    progs = {"HNDL": h._le_program("HNDL", data, body), "SIB": h._le_program("SIB", _CALLEE, _BODY, _USING)}
    if le:
        progs["HAND"] = h._ptr_handler("HAND", 10)
    return progs


def _typed(progs: dict[str, list[str]], tmp_path):
    """The same source with typed fields, as the forge translates it (CNT and TXT become Java fields)."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    (tmp_path / "HNDL.cbl").write_text("".join(h._fixed(p) for p in progs.values()), encoding="utf-8")
    (tmp_path / "project/src/main/java" / h.PKG / "service").mkdir(parents=True)
    stub = "public class HndlService {\n}\n"
    return P.translate(tmp_path / "HNDL.cbl", [], stub, h.PKG, None, tmp_path / "project", typed=True)


def _holes(call: str, linkage: list[str], using: str) -> list[str]:
    progs = {"HNDL": h._le_program("HNDL", _CALLER, [call, "STOP RUN."]),
             "SIB": h._le_program("SIB", ["LINKAGE SECTION.", *linkage], ["GOBACK."], using)}  # fmt: skip
    return h._translated_program(progs).stats["holes"]


def test_the_by_value_call_translates_in_both_programs():
    r = h._translated_program(_progs())
    assert [x.stats["holes"] for x in (r, *r.extra)] == [[], [], []]
    sib = next(x for x in r.extra if x.service == "SibService")
    assert "System.arraycopy(IMAGE_" in sib.java.split("public int handleCall(")[1].split("callAreas")[0]


def test_a_lifted_local_storage_item_is_set_again_on_each_call(tmp_path):
    sib = next(x for x in _typed(_progs(), tmp_path).extra if x.service == "SibService")
    entry = sib.java.split("public int handleCall(")[1].split("callAreas")[0]
    assert 'CNT = new BigDecimal("1");' in entry and 'TXT = "ZZZZ";' in entry, entry


@pytest.mark.parametrize(
    ("call", "linkage", "using"),
    [
        ("CALL 'SIB' USING BY VALUE LEN(IX)", ["01 A PIC 9(9) COMP."], " USING BY VALUE A"),
        ("CALL 'SIB' USING LEN(IX)", ["01 A PIC 9(9) COMP."], " USING A"),
        ("CALL 'SIB' USING BY CONTENT TYP(3)", ["01 A PIC X."], " USING A"),
        ("CALL 'SIB' USING BY VALUE PTR(2) OPT", ["01 A POINTER.", "01 B PIC X."], " USING BY VALUE A B"),
    ],
)
def test_a_matching_operand_is_taken(call, linkage, using):
    assert _holes(call, linkage, using) == []


@pytest.mark.parametrize(
    ("call", "linkage", "using"),
    [
        # the CALL's mode is not the parameter's
        ("CALL 'SIB' USING OPT", ["01 A PIC X."], " USING BY VALUE A"),
        ("CALL 'SIB' USING BY VALUE OPT", ["01 A PIC X."], " USING A"),
        # BY VALUE takes no group, no longer text, no BY CONTENT header
        ("CALL 'SIB' USING BY VALUE BUF", ["01 A PIC X(8)."], " USING BY VALUE A"),
        ("CALL 'SIB' USING BY VALUE TBL", ["01 A.", "   05 B PIC X."], " USING BY VALUE A"),
        # another representation, a literal, a reference-modified operand
        ("CALL 'SIB' USING BY VALUE LEN(IX)", ["01 A PIC 9(9) COMP-5."], " USING BY VALUE A"),
        ("CALL 'SIB' USING BY VALUE 'K'", ["01 A PIC X."], " USING BY VALUE A"),
        ("CALL 'SIB' USING BY VALUE BUF(1:1)", ["01 A PIC X."], " USING BY VALUE A"),
    ],
)
def test_what_the_entry_does_not_take_stays_refused_by_name(call, linkage, using):
    holes = _holes(call, linkage, using)
    assert len(holes) == 1 and "SIB: a sibling program of this source" in holes[0], holes


def test_a_longer_operand_list_than_the_callee_takes_is_refused_with_ibms_rule():
    holes = _holes("CALL 'SIB' USING OPT BUF", ["01 A PIC X."], " USING A")  # (fewer is L8, test_det_short_call_11114)
    assert len(holes) == 1 and "SIB: a sibling program of this source" in holes[0], holes
    assert "number of operands in each USING phrase must be identical" in holes[0], holes


@pytest.mark.skipif(tdp._java() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
@pytest.mark.parametrize("typed", [False, True])
def test_the_port_prints_what_ibms_rules_say(typed, tmp_path):
    r = _typed(_progs(), tmp_path) if typed else h._translated_program(_progs())
    assert run_port(r, tmp_path) == _OUT


def run_port(r, tmp_path, callees: tuple[str, ...] = ("Hand", "Sib")) -> str:
    """Compile the translated services (a stand-in Spring and CobolRef) and run HNDL; its stdout."""
    pkg = h.PKG

    def plain(s: str) -> str:
        return s.replace("import org.springframework.stereotype.Service;\n", "").replace("@Service\n", "")

    files = {f"{pkg}/service/{x.service}.java": plain(x.java) for x in (r, *r.extra)}
    from gitgalaxy.tools.cobol_to_java.det import program as P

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
        + ", ".join(f"() -> new {pkg}.service.{c}Service()" for c in callees)
        + ").runProgram(); } }\n"
    )
    src = tmp_path / "java"
    for rel, text in files.items():
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / rel).write_text(text, encoding="utf-8")
    jdk = tdp._java()
    tdp.javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"),
                   *sorted(str(f) for f in src.rglob("*.java"))], check=True)  # fmt: skip
    out = subprocess.run([str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp",  # noqa: S603
                          str(tmp_path / "classes"), "Main"], capture_output=True, check=False)  # fmt: skip
    assert out.returncode == 0, out.stderr.decode("utf-8", "backslashreplace")
    return out.stdout.decode("utf-8")


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1" or not shutil.which("docker"),
                    reason="needs Docker (the GnuCOBOL oracle)")  # fmt: skip
def test_the_expected_output_is_gnucobols(tmp_path):
    out = tdp._cobol("".join(h._fixed(p) for p in _progs(le=False).values()), tmp_path)
    assert out[out.index("K ") :] == _OUT, out  # the compiler's warnings come first
