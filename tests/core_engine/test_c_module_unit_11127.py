# ruff: noqa: S101
"""#11127: a C macro invocation at file scope is recorded as a macro use, and nothing else there becomes a call."""

from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

from gitgalaxy.core.c_module_text import c_module_text

_REPO_ROOT = Path(__file__).resolve().parents[2]


def _names(source: str) -> list[str]:
    kept = c_module_text(source, source)
    assert len(kept) == len(source)
    return re.findall(r"(\w+)\(", kept)


def test_macro_invocations_are_kept() -> None:
    source = 'SLOT(first, "x")\nstatic DOC(update_doc,\n    "text");\nstatic struct n a[] = { ID(enter) };\n'
    assert _names(source) == ["SLOT", "DOC", "ID"]
    assert _names("static DEFINE_MUTEX(lock);\n") == ["DEFINE_MUTEX"]


def test_directives_declarators_and_unsliced_bodies_are_blanked() -> None:
    assert _names("#define A(x) \\\n    b(x)\n") == []
    assert _names("int util(int x);\nchar *name(void);\nstatic int\nlater(int x);\n") == []
    assert _names("void frob(void)\n{\n    helper(1);\n}\n") == []


def test_type_words_and_pointer_declarators_are_no_calls() -> None:
    assert _names("void (*handler)(int);\nlong (*L_fp)(void);\nDW_Proc (*proc)(void);\n") == []
    assert _names("fixnum (*table[])(void) = { FN(a) };\n") == ["FN"]
    # a blanked name must not leave the word before it looking like the callee
    assert _names("EXTERN_C long SystemCall(long, long);\nEXTERN_C __attribute__((x)) void Go(long);\n") == []


def test_extern_block_and_struct_body_are_read() -> None:
    assert _names('extern "C" {\nEXPORT(a)\n}\n') == ["EXPORT"]
    assert _names("struct s {\n    FIELD(x);\n};\n") == ["FIELD"]


def test_scan_records_file_scope_macro_uses_and_no_call_edge(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    out = tmp_path / "out"
    repo.mkdir()
    out.mkdir()
    (repo / "util.c").write_text("int util(int x) { return x + 1; }\n", encoding="utf-8")
    (repo / "main.c").write_text(
        "#define SLOT(n) static int n;\n"
        "int util(int x);\n"
        "static const int size = sizeof(util(1));\n"
        "SLOT(first)\n"
        "SLOT(second)\n",
        encoding="utf-8",
    )
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "gitgalaxy.galaxyscope", "--db-only", str(repo)],
        cwd=str(out),
        env=dict(os.environ, PYTHONPATH=str(_REPO_ROOT)),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    con = sqlite3.connect(next(out.rglob("*.db")))
    try:
        kinds = [row[0] for row in con.execute("SELECT kind FROM fcall_data")]
    finally:
        con.close()
    assert kinds == ["macro"]
