"""#11127: a file whose import names its own stem is not its own importer.

`use base qw(CGI)` in a CGI.pm names the CPAN module. Counted as an importer of itself, the file had its
uncalled subs credited as public surface instead of dead code.
"""

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_a_perl_self_named_import_leaves_dead_code_unreferenced(tmp_path):
    src = tmp_path / "proj"
    src.mkdir()
    (src / "CGI.pm").write_text(
        "package Local::CGI;\nuse strict;\nuse base qw(CGI);\n\nsub never_called_here {\n    return 1;\n}\n\n1;\n",
        encoding="utf-8",
    )
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT), "GITGALAXY_DISABLE_GIT_HISTORY": "1"}
    subprocess.run(
        [sys.executable, "-m", "gitgalaxy.galaxyscope", str(src), "--db-only", "--output", str(tmp_path / "out")],
        check=True,
        capture_output=True,
        env=env,
        cwd=tmp_path,
    )
    (db,) = tmp_path.rglob("*_master.db")
    con = sqlite3.connect(db)
    try:
        rows = con.execute("SELECT state_unreferenced FROM file_data").fetchall()
    finally:
        con.close()
    assert rows == [(1,)]
