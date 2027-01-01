"""Tests for structured SECTION translation and idiomatic Java companion artifacts (Port, RecordCodec, Codec)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import program as P
from gitgalaxy.tools.cobol_to_java.det import stmt as S

STUB = """package com.example.service;

public class AccountService {
    public int handleCall() {
        return 0;
    }
}
"""

SECTION_COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. SECDEMO.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-COUNT             PIC S9(4) COMP VALUE 0.
       01 WS-MSG               PIC X(8) VALUE "INIT    ".
       PROCEDURE DIVISION.
       MAIN-SEC SECTION.
           PERFORM WORK-SEC
           IF WS-COUNT > 0
               GO TO EXIT-PARA
           END-IF
           GOBACK.
       WORK-SEC SECTION.
       WORK-STEP-1.
           ADD 1 TO WS-COUNT
           MOVE "DONE    " TO WS-MSG.
       EXIT-PARA.
           GOBACK.
"""

EXIT_SECTION_COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. EXITSEC.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-X                 PIC 9(4) VALUE 0.
       PROCEDURE DIVISION.
       A-SEC SECTION.
           IF WS-X = 0
               EXIT SECTION
           END-IF
           ADD 1 TO WS-X.
           GOBACK.
"""


def test_structurable_accepts_clean_sections_and_rejects_exit_section(tmp_path: Path) -> None:
    """Clean SECTION programs are structurable; EXIT SECTION stays on the dispatcher."""
    src_ok = tmp_path / "SECDEMO.cbl"
    src_ok.write_text(SECTION_COBOL, encoding="utf-8")
    proc_ok = S.parse(P.program_lines(src_ok, []))
    assert P.structurable(proc_ok) is True

    src_exit = tmp_path / "EXITSEC.cbl"
    src_exit.write_text(EXIT_SECTION_COBOL, encoding="utf-8")
    proc_exit = S.parse(P.program_lines(src_exit, []))
    assert P.structurable(proc_exit) is False


def test_structured_section_emits_named_methods_without_dispatcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Structured mode on a SECTION program emits named void methods and drops the int dispatcher."""
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "-lean")  # (#10900: what this checks is the emitter's own shape)
    src = tmp_path / "SECDEMO.cbl"
    src.write_text(SECTION_COBOL, encoding="utf-8")
    res = P.translate(src, [], STUB, "com.example", project=tmp_path, style="structured", typed=True)

    assert "private void mainSec()" in res.java
    assert "private void workSec()" in res.java
    assert "private void workStep1()" in res.java
    assert "private int p0()" not in res.java
    assert "private void perform(int" not in res.java
    assert "private int run(int i)" not in res.java


def test_companions_emit_port_and_compile(tmp_path: Path) -> None:
    """emit_companions=True generates a compilable <Service>Port interface the service implements; a service whose
    entries take no typed record gets no codec (no per-service copy of static helpers)."""
    src = tmp_path / "SECDEMO.cbl"
    src.write_text(SECTION_COBOL, encoding="utf-8")
    res = P.translate(
        src,
        [],
        STUB,
        "com.example",
        project=tmp_path,
        style="structured",
        typed=True,
        emit_companions=True,
    )

    assert res.stats["companions"] == ["AccountServicePort"]
    assert "implements AccountServicePort" in res.java
    by_name = {ex.service: ex for ex in res.extra}
    assert "AccountServicePort" in by_name
    assert "AccountServiceCodec" not in by_name and "RecordCodec" not in by_name
    assert "public interface AccountServicePort {" in by_name["AccountServicePort"].java
    assert "int handleCall();" in by_name["AccountServicePort"].java

    if shutil.which("javac") is None:
        pytest.skip("javac not installed")

    src_root = tmp_path / "src"
    svc_dir = src_root / "com/example/service"
    rt_dir = src_root / "com/example/cobolrt"
    standalone_dir = rt_dir / "standalone"
    vsam_dir = src_root / "com/example/entity/vsam"
    spring_dir = src_root / "org/springframework/stereotype"
    for d in (svc_dir, standalone_dir, vsam_dir, spring_dir):
        d.mkdir(parents=True, exist_ok=True)

    (svc_dir / f"{res.service}.java").write_text(res.java, encoding="utf-8")
    for ex in res.extra:
        (svc_dir / f"{ex.service}.java").write_text(ex.java, encoding="utf-8")
    for jf in P.RUNTIME.glob("*.java"):
        (rt_dir / jf.name).write_text(
            jf.read_text(encoding="utf-8").replace("__PACKAGE__", "com.example"), encoding="utf-8"
        )
    for jf in (P.RUNTIME / "standalone").glob("*.java"):
        (standalone_dir / jf.name).write_text(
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
        "package org.springframework.stereotype;\npublic @interface Service {}\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "classes"
    out_dir.mkdir()
    java_files = [str(p) for p in src_root.rglob("*.java")]
    proc = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-d", str(out_dir), *java_files],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"javac failed:\n{proc.stderr}"


def test_port_follows_extends_and_carries_wildcard_imports() -> None:
    """A det service `extends DetProgram` (#10799): `implements` goes after it, not before; and a facade typed with a
    COMMAREA DTO that the service imports by wildcard (`dto.contract.*`) keeps that import in the Port, which 125 of
    160 burned-estate programs needed."""
    from gitgalaxy.tools.cobol_to_java.det import companions as C

    svc = (
        "package com.example.service;\n\n"
        "import com.example.cics.CicsTask;\n"
        "import com.example.dto.contract.*;\n"
        "import com.example.cobolrt.DetProgram;\n\n"
        "public class XService extends DetProgram {\n"
        "    public XDfhcommarea handleTransaction(String transid, XDfhcommarea request) {\n"
        "        return request;\n"
        "    }\n"
        "}\n"
    )
    port, updated = C.build_port_interface("XService", "com.example", svc)
    assert "public class XService extends DetProgram implements XServicePort {" in updated
    assert "import com.example.dto.contract.*;" in port.java
    assert "XDfhcommarea handleTransaction(String transid, XDfhcommarea request);" in port.java
    _, twice = C.build_port_interface("XService", "com.example", updated)  # idempotent
    assert twice == updated
    joined = svc.replace("extends DetProgram {", "extends DetProgram implements Runnable {")
    _, both = C.build_port_interface("XService", "com.example", joined)
    assert "extends DetProgram implements XServicePort, Runnable {" in both


LINKAGE_COBOL = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. LNKDEMO.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-COUNT             PIC S9(4) COMP VALUE 0.
       LINKAGE SECTION.
       01 DFHCOMMAREA.
          05 CA-REQUEST-ID     PIC X(6).
          05 CA-RETURN-CODE    PIC 9(2).
          05 CA-AMOUNT         PIC S9(5)V99 COMP-3.
          05 CA-COUNT          PIC S9(4) COMP.
          05 CA-BALANCE        PIC S9(3)V9 SIGN LEADING SEPARATE.
          05 CA-BODY           PIC X(10).
          05 CA-BODY-NUM REDEFINES CA-BODY PIC 9(10).
          05 CA-ITEMS OCCURS 2 TIMES.
             10 CA-ITEM        PIC X(3).
       PROCEDURE DIVISION.
           ADD 1 TO WS-COUNT
           GOBACK.
"""


def _linkage_layouts(tmp_path: Path):
    from gitgalaxy.tools.cobol_to_java.det import companions as C
    from gitgalaxy.tools.cobol_to_java.det import idiomatic as I
    from gitgalaxy.tools.cobol_to_java.det import layout as L

    src = tmp_path / "LNKDEMO.cbl"
    src.write_text(LINKAGE_COBOL, encoding="utf-8")
    records = L.records(src, [])
    views = [v for v in I.record_views(records) if v.rec.section == "LINKAGE"]
    return records, tuple(lay for v in views if (lay := C.record_layout(v.type_name, v.rec, v.components)))


def test_linkage_record_names_only_fields_with_one_place() -> None:
    """A LINKAGE record view leaves out a REDEFINES and an OCCURS table, so its codec writes what it reads; a COMP-5
    field (its byte order is the program's profile) gives the record no codec."""
    import tempfile

    from gitgalaxy.tools.cobol_to_java.det import companions as C
    from gitgalaxy.tools.cobol_to_java.det import idiomatic as I
    from gitgalaxy.tools.cobol_to_java.det import layout as L

    with tempfile.TemporaryDirectory() as d:
        records, layouts = _linkage_layouts(Path(d))
        (lay,) = layouts
        assert [f.name for f in lay.fields] == [
            "caRequestId",
            "caReturnCode",
            "caAmount",
            "caCount",
            "caBalance",
            "caBody",
        ]
        assert [f.kind for f in lay.fields] == ["text", "zoned", "packed", "binary", "zoned-separate", "text"]
        assert lay.length == 35
        src = Path(d) / "C5.cbl"
        src.write_text(LINKAGE_COBOL.replace("PIC S9(4) COMP.", "PIC S9(4) COMP-5."), encoding="utf-8")
        (view,) = [v for v in I.record_views(L.records(src, [])) if v.rec.section == "LINKAGE"]
        assert C.record_layout(view.type_name, view.rec, view.components) is None


def test_typed_link_entry_round_trips_through_the_record_codec(tmp_path: Path) -> None:
    """With a LINKAGE DFHCOMMAREA record and the byte-carrying handleLink, the Port gets a typed `default link(...)`
    entry and the Codec a RecordCodec for the record: compiled with the generated CobolRecords and run, the record
    round-trips and the program's writes to the COMMAREA come back decoded."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_repository_forge import COBOL_RECORDS_JAVA
    from gitgalaxy.tools.cobol_to_java.det import companions as C
    from gitgalaxy.tools.cobol_to_java.det import idiomatic as I

    records, layouts = _linkage_layouts(tmp_path)
    svc = (
        "package com.example.service;\n\n"
        "import com.example.dto.contract.*;\n\n"
        "public class XService extends Base {\n"
        "    public XDfhcommarea handleLink(XDfhcommarea request) {\n"
        "        return request;\n"
        "    }\n\n"
        "    public XDfhcommarea handleLink(XDfhcommarea request, byte[] area) {\n"
        "        area[6] = (byte) '4';  // the program: CA-RETURN-CODE = 42, CA-COUNT += 1\n"
        "        area[7] = (byte) '2';\n"
        "        area[13] += 1;\n"
        "        return request;\n"
        "    }\n"
        "}\n"
    )
    port, updated = C.build_port_interface("XService", "com.example", svc, layouts)
    assert "public class XService extends Base implements XServicePort {" in updated
    assert updated.replace(" implements XServicePort", "") == svc  # the service body is untouched
    assert "default XServiceRecords.Dfhcommarea link(XServiceRecords.Dfhcommarea commarea) {" in port.java
    link = C.link_entry(updated, layouts)
    assert link is not None and link[0] == "XDfhcommarea"
    codec = C.build_codec_class("XService", "com.example", (link[1],))
    assert codec is not None
    assert "implements RecordCodec<XServiceRecords.Dfhcommarea>" in codec.java
    assert C.build_codec_class("XService", "com.example", ()) is None
    records_java = I.build_record_dtos("XService", "com.example", records)
    assert records_java is not None
    assert "public record Dfhcommarea(String caRequestId, BigDecimal caReturnCode" in records_java[1]

    if shutil.which("javac") is None or shutil.which("java") is None:
        pytest.skip("no JDK")
    src_root = tmp_path / "src"
    svc_dir = src_root / "com/example/service"
    dto_dir = src_root / "com/example/dto/contract"
    vsam_dir = src_root / "com/example/entity/vsam"
    for d in (svc_dir, dto_dir, vsam_dir):
        d.mkdir(parents=True, exist_ok=True)
    files = {
        svc_dir / "XService.java": updated,
        svc_dir / "Base.java": "package com.example.service;\n\npublic class Base {}\n",
        svc_dir / "XServicePort.java": port.java,
        svc_dir / "XServiceCodec.java": codec.java,
        svc_dir / "RecordCodec.java": C.build_record_codec_api("com.example").java,
        svc_dir / "XServiceRecords.java": records_java[1],
        dto_dir / "XDfhcommarea.java": "package com.example.dto.contract;\n\npublic class XDfhcommarea {}\n",
        vsam_dir / "CobolRecords.java": COBOL_RECORDS_JAVA.replace("__PACKAGE__", "com.example.entity.vsam")
        .replace("__POSITIVE__", "{ABCDEFGHI")
        .replace("__NEGATIVE__", "}JKLMNOPQR")
        .replace("__RECORD_CHARSET__", "ISO-8859-1")
        .replace("__BIDI_LAYOUT__", "auto"),
        svc_dir / "Probe.java": (
            "package com.example.service;\n\n"
            "import java.math.BigDecimal;\n\n"
            "public class Probe {\n"
            "    public static void main(String[] a) {\n"
            '        XServiceRecords.Dfhcommarea in = new XServiceRecords.Dfhcommarea("REQ1", new BigDecimal("7"),\n'
            '                new BigDecimal("-123.45"), 5L, new BigDecimal("-12.5"), "BODY");\n'
            "        RecordCodec<XServiceRecords.Dfhcommarea> c = XServiceCodec.DFHCOMMAREA;\n"
            '        System.out.println(c.length() + " " + c.decode(c.encode(in)));\n'
            "        System.out.println(new XService().link(in));\n"
            "    }\n"
            "}\n"
        ),
    }
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    out_dir = tmp_path / "classes"
    javac = subprocess.run(  # noqa: S603 -- javac over the generated files
        ["javac", "-encoding", "UTF-8", "-d", str(out_dir), *map(str, files)],  # noqa: S607
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert javac.returncode == 0, f"javac failed:\n{javac.stderr}"
    run = subprocess.run(  # noqa: S603 -- the probe just compiled
        [  # noqa: S607
            "java",
            "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8",
            "-Dstderr.encoding=UTF-8",
            "-cp",
            str(out_dir),
            "com.example.service.Probe",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    tail = "caAmount=-123.45, caCount={}, caBalance=-12.5, caBody=BODY      ]"
    assert run.stdout.splitlines() == [
        "35 Dfhcommarea[caRequestId=REQ1  , caReturnCode=7, " + tail.format(5),
        "Dfhcommarea[caRequestId=REQ1  , caReturnCode=42, " + tail.format(6),
    ]


def test_translate_records_linkage_and_leaves_the_body_alone(tmp_path: Path) -> None:
    """translate(idiomatic, emit_companions): the LINKAGE DFHCOMMAREA becomes a record with its layout on the Result;
    with no byte-carrying handleLink there is no typed entry, so only the Port is emitted; and the companions change
    nothing in the service but its implements clause."""
    src = tmp_path / "LNKDEMO.cbl"
    src.write_text(LINKAGE_COBOL, encoding="utf-8")
    kw = {"project": tmp_path, "style": "structured", "typed": True, "idiomatic": True}
    plain = P.translate(src, [], STUB, "com.example", **kw)
    res = P.translate(src, [], STUB, "com.example", emit_companions=True, **kw)
    assert [r.type_name for r in res.record_layouts] == ["Dfhcommarea"]
    records = next(ex for ex in res.extra if ex.service == "AccountServiceRecords")
    assert "public record Dfhcommarea(" in records.java
    assert res.stats["companions"] == ["AccountServicePort"]
    assert res.java.replace(" implements AccountServicePort", "") == plain.java
