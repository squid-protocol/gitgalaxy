"""#10822: a statement that writes a group's storage and can then transfer control (a HANDLE exit, a RETURN, a
jump) no longer keeps the group's typed text items byte storage. It is wrapped in try / finally, so the typed
fields are unpacked on every exit."""

import os
import subprocess
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

PKG = "com.example"

STUB = (
    "package com.example.service;\nimport com.example.cics.CicsTask;\n"
    "public class TrnService {\n    public void runTask(CicsTask task) {}\n}\n"
)

# READQ TS of a 12-byte item into the 6-byte WS-REC: the data is moved, then LENGERR leaves for ERR
SRC = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. TRN.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-REC.
          05 WS-A               PIC X(4) VALUE "ABCD".
          05 WS-B               PIC X(2) VALUE "EF".
       01 WS-BIG                PIC X(12) VALUE "QRSTUVWXYZ12".
       PROCEDURE DIVISION.
       MAIN-PARA.
           EXEC CICS WRITEQ TS QUEUE('Q') FROM(WS-BIG) END-EXEC
           EXEC CICS HANDLE CONDITION LENGERR(ERR) END-EXEC
           EXEC CICS READQ TS QUEUE('Q') INTO(WS-REC) ITEM(1) END-EXEC
           DISPLAY "NOT REACHED"
           EXEC CICS RETURN END-EXEC.
       ERR.
           DISPLAY WS-A "/" WS-B
           EXEC CICS RETURN END-EXEC.
"""

# the same read with RESP: nothing transfers
NO_TRANSFER = SRC.replace("ITEM(1) END-EXEC", "ITEM(1)\n               RESP(WS-RC) END-EXEC").replace(
    "       PROCEDURE DIVISION.",
    "       01 WS-RC                 PIC S9(8) COMP.\n       PROCEDURE DIVISION.",
)


def _translate(tmp_path: Path, src: str, typed: bool) -> str:
    from gitgalaxy.tools.cobol_to_java.det import program as P

    (tmp_path / "proj/src/main/java/com/example").mkdir(parents=True)
    (tmp_path / "TRN.cbl").write_text(src, encoding="utf-8")
    r = P.translate(tmp_path / "TRN.cbl", [], STUB, PKG, {}, tmp_path / "proj", typed=typed, groups=typed,
                    zos_comp5=False, style="structured")  # fmt: skip
    assert not r.stats["holes"], r.stats["holes"]
    return r.java


def test_a_transferring_write_unpacks_in_finally(tmp_path):
    java = _translate(tmp_path, SRC, True)
    assert "private String wsA" in java
    read = java[java.index("// EXEC CICS READQ TS") : java.index('// DISPLAY "NOT REACHED"')]
    lines = [ln.strip() for ln in read.splitlines()]
    assert lines.index("pack_wsRec();") < lines.index("try {") < lines.index("} finally {")
    assert lines[lines.index("} finally {") + 1] == "unpack_wsRec();"
    assert "throw new Jump(" in read


def test_a_write_that_cannot_transfer_gets_no_try(tmp_path):
    java = _translate(tmp_path, NO_TRANSFER, True)
    read = java[java.index("// EXEC CICS READQ TS") : java.index('// DISPLAY "NOT REACHED"')]
    assert "unpack_wsRec();" in read
    assert "finally" not in read


def _jdk() -> Path | None:
    home = os.environ.get("JDK_17") or os.environ.get("JAVA_HOME")
    return Path(home) / "bin" if home and (Path(home) / "bin/javac").is_file() else None


def _run(tmp_path: Path, typed: bool) -> str:
    """Compile the det port with the generated CICS classes and run one task of it."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_transaction_forge import CICS_SPEC_JAVA, CICS_TASK_JAVA
    from gitgalaxy.tools.cobol_to_java.det import program as P

    java = _translate(tmp_path, SRC, typed)
    files = {
        "cics/CicsTask.java": CICS_TASK_JAVA.replace("__PACKAGE__", PKG).replace("__ZONE__", "UTC"),
        "cics/CicsSpec.java": CICS_SPEC_JAVA.replace("__PACKAGE__", PKG),
        "entity/vsam/CobolRecords.java": f"package {PKG}.entity.vsam;\npublic final class CobolRecords {{\n"
        "    public static java.nio.charset.Charset charset() {\n"
        "        return java.nio.charset.StandardCharsets.ISO_8859_1;\n    }\n}\n",
        "service/TrnService.java": java.replace("import org.springframework.stereotype.Service;\n", "").replace(
            "@Service\n", ""
        ),
        "Main.java": f"package {PKG};\npublic class Main {{\n    public static void main(String[] a) {{\n"
        f'        new {PKG}.service.TrnService().runTask(new {PKG}.cics.CicsTask("TRN", "ENTER", null, '
        "java.util.Map.of()).withClock(java.time.LocalDateTime.of(2026, 1, 1, 0, 0)));\n    }\n}\n",
        **{k: v for k, v in P.runtime_files(PKG, batch=False).items() if not k.startswith("cobolrt/sql/")},
    }
    src = tmp_path / "java"
    for rel, text in files.items():
        (src / PKG.replace(".", "/") / rel).parent.mkdir(parents=True, exist_ok=True)
        (src / PKG.replace(".", "/") / rel).write_text(text, encoding="utf-8")
    jdk = _jdk()
    classes = tmp_path / "classes"
    built = subprocess.run(  # noqa: S603
        [str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(classes), *map(str, src.rglob("*.java"))],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert built.returncode == 0, built.stderr
    return subprocess.run(  # noqa: S603
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(classes), f"{PKG}.Main"],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout  # fmt: skip


@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_handle_exit_reads_what_the_command_wrote(tmp_path):
    """LENGERR moves the data and leaves for ERR: ERR must see it in the typed fields, as the byte port does."""
    plain = _run(tmp_path / "bytes", False)
    typed = _run(tmp_path / "typed", True)
    assert typed == plain
    assert "QRST/UV" in typed
