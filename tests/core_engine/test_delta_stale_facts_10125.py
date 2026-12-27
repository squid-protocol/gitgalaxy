"""#10125: a delta scan from a state saved by an older engine equals a full scan.

An unchanged file is rebuilt from the baseline DB, not re-read, so a fact the engine learned to extract after the
save (a Python module alias, a JS namespace import, a Go import name) was missing until the file changed. The save
now records its fact version by language, and a delta scans an older file again.
"""

import os
import shutil
import sqlite3
import subprocess
import sys

import pytest

from gitgalaxy.core.state_rehydrator import FACT_VERSIONS, StateRehydrator

_FILES = {
    # two definitions of each name, so only the import alias can say which one a call reaches
    "pkg/__init__.py": "",
    "pkg/helpers.py": "def run():\n    return 1\n",
    "pkg/decoy.py": "def run():\n    return 2\n",
    "use_as.py": "import pkg.helpers as h\n\n\ndef a():\n    return h.run()\n",
    "use_from.py": "from pkg import helpers\n\n\ndef b():\n    return helpers.run()\n",
    "use_dyn.py": 'import importlib\n\nh = importlib.import_module("pkg.helpers")\n\n\ndef c():\n    return h.run()\n',
    "use_assign.py": "from pkg import helpers\n\nalias = helpers\n\n\ndef d():\n    return alias.run()\n",
    "use_shadow.py": "import pkg.helpers as h\n\n\ndef e(h):\n    return h.run()\n",
    "web/helpers.js": "export function go() {\n  return 1;\n}\n",
    "web/decoy.js": "export function go() {\n  return 2;\n}\n",
    "web/main.js": 'import * as util from "./helpers";\n\nexport function f() {\n  return util.go();\n}\n',
    "go.mod": "module example.com/m\n\ngo 1.21\n",
    "gohelp/help.go": "package gohelp\n\nfunc Work() int {\n\treturn 1\n}\n",
    "godecoy/help.go": "package godecoy\n\nfunc Work() int {\n\treturn 2\n}\n",
    "main.go": 'package main\n\nimport gh "example.com/m/gohelp"\n\nfunc main() {\n\tgh.Work()\n}\n',
    "native.c": "int native(void) {\n    return 1;\n}\n",
    "gone.py": "def gone():\n    return 0\n",
}


def _git(root, *args):
    subprocess.run(  # noqa: S603
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
    )


def _scan(src, out, config, *extra):
    out.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "GITGALAXY_DISABLE_GIT_HISTORY": "1"}
    cmd = [sys.executable, "-m", "gitgalaxy.galaxyscope", str(src), "--config", str(config)]
    subprocess.run(  # noqa: S603
        [*cmd, "--db-only", "--output", str(out), *extra], check=True, env=env, capture_output=True, timeout=600
    )
    return out / f"{src.name}_galaxy_master.db"


def _query(db, sql, params=()):
    con = sqlite3.connect(db)
    try:
        rows = con.execute(sql, params).fetchall()
        con.commit()
        return rows
    finally:
        con.close()


def _facts(db):
    """Everything an import alias decides: the saved facts, the call edges and the file edges."""
    return {
        "aliases": sorted(_query(db, "SELECT file_path, namespace_imports FROM file_data"), key=repr),
        "receivers": sorted(
            _query(
                db,
                "SELECT f.file_path, fn.func_name, fn.calls_out_receiver_types FROM function_data fn "
                "JOIN file_data f ON f.id = fn.file_id",
            ),
            key=repr,
        ),
        "calls": sorted(
            _query(
                db,
                "SELECT s.file_path, c.src_func_name, c.callee, c.step, d.file_path FROM fcall_data c "
                "JOIN file_data s ON s.id = c.src_file_id LEFT JOIN file_data d ON d.id = c.dst_file_id",
            ),
            key=repr,
        ),
        "imports": sorted(
            _query(
                db,
                "SELECT s.file_path, d.file_path FROM edge_data e JOIN file_data s ON s.id = e.src_file_id "
                "JOIN file_data d ON d.id = e.dst_file_id",
            )
        ),
    }


def _stale(db):
    return StateRehydrator(str(db)).load_state("estate")["stale_paths"]


@pytest.fixture(scope="module")
def scans(tmp_path_factory):
    """A current baseline, the same save as an older engine left it, and the tree one commit later."""
    if shutil.which("git") is None:
        pytest.skip("git is required")
    tmp = tmp_path_factory.mktemp("stale_facts")
    root = tmp / "estate"
    for path, text in _FILES.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    cfg = tmp / "cfg.yaml"
    cfg.write_text("galaxyscope: {}\n")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "baseline")
    current = _scan(root, tmp / "baseline", cfg)

    old = tmp / "old.db"
    shutil.copy(current, old)
    _query(old, "UPDATE repo_data SET fact_versions = NULL")
    _query(old, "UPDATE file_data SET namespace_imports = NULL")
    _query(old, "UPDATE function_data SET calls_out_receiver_types = NULL")

    # one change no stale file takes part in, and one stale file deleted
    (root / "native.c").write_text("int native(void) {\n    return 2;\n}\n")
    (root / "gone.py").unlink()
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "change")
    return {"root": root, "cfg": cfg, "tmp": tmp, "current": current, "old": old}


def test_stale_paths_are_the_files_of_a_language_saved_at_an_older_version(scans, tmp_path):
    everything = {p for p in _FILES if p.endswith((".py", ".js", ".go"))}
    assert _stale(scans["current"]) == []
    assert set(_stale(scans["old"])) == everything, "C and go.mod carry no versioned fact"

    db = tmp_path / "partial.db"
    shutil.copy(scans["current"], db)
    lower = '{"embedded_python": 1, "go": 1, "javascript": 0, "python": 1, "typescript": 1}'
    _query(db, "UPDATE repo_data SET fact_versions = ?", (lower,))
    assert FACT_VERSIONS["javascript"] > 0
    assert _stale(db) == ["web/decoy.js", "web/helpers.js", "web/main.js"]

    # a save from before the column existed, and an unreadable record
    _query(db, "UPDATE repo_data SET fact_versions = 'not json'")
    assert set(_stale(db)) == everything
    _query(db, "ALTER TABLE repo_data DROP COLUMN fact_versions")
    assert set(_stale(db)) == everything


@pytest.mark.slow(reason="two whole scans in subprocesses (a full one and a delta), about 7 s each")
def test_delta_from_an_older_save_equals_a_full_scan(scans):
    root, cfg, tmp = scans["root"], scans["cfg"], scans["tmp"]
    full_db = _scan(root, tmp / "full", cfg)
    delta_db = _scan(root, tmp / "delta", cfg, "--incremental", str(scans["old"]))
    full, delta = _facts(full_db), _facts(delta_db)

    aliased = {src for src, _, callee, _, dst in full["calls"] if dst and callee in ("run", "go", "Work")}
    assert {"use_as.py", "use_from.py", "web/main.js", "main.go"} <= aliased, "sanity: aliases decide these edges"
    for key in full:
        assert delta[key] == full[key], key
    assert "gone.py" not in {path for path, _ in delta["aliases"]}, "a deleted stale file is not brought back"
    assert _stale(delta_db) == [], "the delta's own save is current, so the next delta re-reads nothing"
