"""#12569: a function reached without a call the engine saw is not dead code.

One small repository holds every case. Each file pairs a reachable unit with one that nothing reaches, so a fix
that simply stopped flagging a language would fail too.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys

import pytest

# file -> (text, the units that must stay flagged, the units that must not be)
CASES: dict[str, tuple[str, set[str], set[str]]] = {
    # --- top-level code calls ---
    "work.bat": (
        "@echo off\ncall :work 1\nexit /b 0\n:work\necho hi\nexit /b 0\n",
        set(),
        {"work"},
    ),
    # --- the first unit is where execution starts ---
    "start.rexx": (
        '/* REXX */\nstart:\n  say "hi"\n  exit 0\nnever:\n  say "no"\n  return\n',
        {"never"},
        {"start"},
    ),
    "below.rexx": (  # the code above the first label ends the program
        '/* REXX */\nsay "hi"\nexit 0\nnever:\n  say "no"\n  return\n',
        {"never"},
        set(),
    ),
    "runs_on.rexx": (
        '/* REXX */\nfirst:\n  say "a"\nsecond:\n  say "b"\n  exit 0\nnever:\n  say "c"\n  return\n',
        {"never"},
        {"first", "second"},
    ),
    "whole_exec.rexx": ('/* REXX */\nsay "hi"\n"ISPEXEC VGET (A)"\n', set(), {"whole_exec"}),
    "start.clist": (
        "DISPATCH: PROC 1 RUNMODE\n  WRITE HI\n  EXIT\nEND\nNEVER: PROC 1 X\n  WRITE NO\nEND\n",
        {"NEVER"},
        {"DISPATCH"},
    ),
    "flow.cbl": (
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. FLOW.\n       PROCEDURE DIVISION.\n"
        "       FIRST-PARA.\n           DISPLAY 'A'.\n"
        "       NEXT-PARA.\n           DISPLAY 'B'.\n           STOP RUN.\n"
        "       DEAD-PARA.\n           DISPLAY 'C'.\n"
        "       AFTER-DEAD.\n           DISPLAY 'D'.\n",
        {"DEAD-PARA", "AFTER-DEAD"},
        {"FIRST-PARA", "NEXT-PARA"},
    ),
    # PERFORM returns at the paragraph's end: what follows a performed paragraph is not reached by it,
    # while a performed SECTION runs every paragraph in it and stops at the next section.
    "perform.cbl": (
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PERF.\n       PROCEDURE DIVISION.\n"
        "       MAIN-PARA.\n           PERFORM USED-PARA.\n           PERFORM USED-SECT.\n           STOP RUN.\n"
        "       USED-PARA.\n           DISPLAY 'A'.\n"
        "       UNUSED-PARA.\n           DISPLAY 'B'.\n"
        "       USED-SECT SECTION.\n       IN-ONE.\n           DISPLAY 'C'.\n       IN-TWO.\n           DISPLAY 'D'.\n"
        "       UNUSED-SECT SECTION.\n       OUT-ONE.\n           DISPLAY 'E'.\n",
        {"UNUSED-PARA", "UNUSED-SECT", "OUT-ONE"},
        {"MAIN-PARA", "USED-PARA", "USED-SECT", "IN-ONE", "IN-TWO"},
    ),
    "declaratives.cbl": (
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. DECL.\n       PROCEDURE DIVISION.\n"
        "       DECLARATIVES.\n       ERR-SECT SECTION.\n           USE AFTER ERROR PROCEDURE ON INPUT.\n"
        "       ERR-PARA.\n           DISPLAY 'E'.\n       END DECLARATIVES.\n"
        "       MAIN-SECT SECTION.\n       MAIN-PARA.\n           DISPLAY 'A'.\n           STOP RUN.\n"
        "       DEAD-PARA.\n           DISPLAY 'B'.\n",
        {"DEAD-PARA"},
        {"ERR-SECT", "ERR-PARA", "MAIN-SECT", "MAIN-PARA"},
    ),
    # --- a reference that is not a call ---
    "first.y": (
        "%token ONE\n%%\nstart_rule : used_rule ;\nused_rule : ONE { unused_rule(); } ;\nunused_rule : ONE { y(); } ;\n%%\n",
        set(),  # the action calls it
        {"start_rule", "used_rule", "unused_rule"},
    ),
    "declared.y": (
        "%token ONE\n%start real_start\n%%\nnot_first : ONE { x(); } ;\nreal_start : ONE { y(); } ;\n%%\n",
        {"not_first"},
        {"real_start"},
    ),
    "a.css": (
        "@media (min-width: 1px) { main { animation: 1s ease used-one; } }\n@supports (display: block) {}\n"
        "@keyframes used-one { from { top: 0 } }\n@keyframes used-elsewhere { from { top: 0 } }\n"
        "@keyframes used-by-variable { from { top: 0 } }\n@keyframes never { from { top: 0 } }\n"
        ":root { --animate-it: used-by-variable 1s; }\n",
        {"never"},
        {"media", "supports", "used-one", "used-elsewhere", "used-by-variable"},
    ),
    "b.css": (".a { animation-name: used-elsewhere; }\n", set(), set()),
    # --- public unless marked otherwise ---
    "Lib.fs": (
        "module Lib\n\nlet helper x =\n    x + 1\n\nlet private hidden x =\n    x + 2\n",
        {"hidden"},
        {"helper"},
    ),
    "K.kt": (
        "fun helper(x: Int): Int {\n    return x + 1\n}\nprivate fun hidden(x: Int): Int {\n    return x\n}\n"
        "class K {\n    fun meth(): Int {\n        return 1\n    }\n    private fun hidmeth(): Int {\n        return 2\n    }\n}\n",
        {"hidden", "hidmeth"},
        {"helper", "meth"},
    ),
    "G.groovy": (
        "class G {\n    def helper(x) {\n        return x + 1\n    }\n    private def hidden(x) {\n        return x\n    }\n}\n",
        {"hidden"},
        {"helper"},
    ),
    "p.php": (
        "<?php\nfunction helper($x) {\n    return $x + 1;\n}\nclass P {\n    function meth($x) {\n        return $x;\n    }\n"
        "    private static function hidden($x) {\n        return $x;\n    }\n}\n",
        {"hidden"},
        {"helper", "meth"},
    ),
    "c.cr": (
        "def helper(x : Int32)\n  x + 1\nend\n\nprivate def hidden(x : Int32)\n  x\nend\n",
        {"hidden"},
        {"helper"},
    ),
    "q.cpp": (
        "int helper(int x) {\n    return x + 1;\n}\nstatic int hidden(int x) {\n    return x;\n}\n"
        "namespace {\nint anon(int x) {\n    return x;\n}\n}\n"
        "class Q {\n    int first(int a) {\n        return a;\n    }\npublic:\n    int shown(int a) {\n        return a;\n    }\n"
        "private:\n    int later(int a) {\n        return a;\n    }\n};\n"
        "struct S {\n    int member(int a) {\n        return a;\n    }\n};\n"
        # two branches open one body
        "#ifdef A\nint split(int a) {\n#else\nint split(long a) {\n#endif\n    return a;\n}\n"
        "void Q::after(int a) {\n    a++;\n}\n",
        {"hidden", "anon", "first", "later"},
        {"helper", "shown", "member", "Q::after"},
    ),
    "r.rb": (
        "class R\n  def helper(x)\n    x + 1\n  end\n\n  private\n\n  def hidden(x)\n    x\n  end\nend\n\n"
        "class R2\n  def shown(x)\n    x\n  end\n\n  private def inline(x)\n    x\n  end\nend\n\ndef toplevel(x)\n  x\nend\n",
        {"hidden", "inline", "toplevel"},
        {"helper", "shown"},
    ),
    "e.ex": (
        "defmodule E do\n  def helper(x) do\n    x + 1\n  end\n\n  defp hidden(x) do\n    x\n  end\nend\n",
        {"hidden"},
        {"helper"},
    ),
    "o.ml": ("let helper x =\n  x + 1\n", set(), {"helper"}),
    "All.hs": ("module All where\n\nhelper :: Int -> Int\nhelper x = x + 1\n", set(), {"helper"}),
    "Some.hs": (
        "module Some (shown) where\n\nshown :: Int -> Int\nshown x = x + 1\n\nhidden :: Int -> Int\nhidden x = x + 2\n",
        {"hidden"},
        {"shown"},
    ),
    "t.ts": (
        "export class T {\n  meth(x: number): number {\n    return x;\n  }\n  private hidden(x: number): number {\n    return x;\n  }\n}\n"
        "class U {\n  inner(x: number): number {\n    return x;\n  }\n}\n",
        {"hidden", "inner"},
        {"meth"},
    ),
    "d.dart": (
        "int _hidden(int x) {\n  return x;\n}\nclass D {\n  int meth(int x) {\n    return x;\n  }\n}\n",
        {"_hidden"},
        {"meth"},
    ),
    "H.java": (
        "public interface H {\n    default int meth(int x) {\n        return x;\n    }\n}\nclass Z {\n    int pkg(int x) {\n        return x;\n    }\n}\n",
        {"pkg"},
        {"meth"},
    ),
    "h.sol": (
        "contract A {\n  function helper(uint x) returns (uint) {\n    return x;\n  }\n"
        "  function hidden(uint x) private returns (uint) {\n    return x;\n  }\n}\n",
        {"hidden"},
        {"helper"},
    ),
}


def _scan(src, out, *extra):
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(  # noqa: S603
        [sys.executable, "-m", "gitgalaxy.galaxyscope", str(src), "--db-only", "--output", str(out), *extra],
        check=True,
        env={**os.environ, "GITGALAXY_DISABLE_GIT_HISTORY": "1"},
        capture_output=True,
        timeout=600,
    )
    return out / f"{src.name}_galaxy_master.db"


def _flags(db) -> dict[str, dict[str, bool]]:
    con = sqlite3.connect(db)
    try:
        found: dict[str, dict[str, bool]] = {}
        for path, name, flag in con.execute(
            "SELECT f.file_path, n.func_name, n.is_unreferenced FROM function_data n JOIN file_data f "
            "ON f.id = n.file_id WHERE f.commit_hash = (SELECT commit_hash FROM file_data ORDER BY id DESC LIMIT 1)"
        ):
            found.setdefault(path, {})[name] = bool(flag)
        return found
    finally:
        con.close()


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    if shutil.which("git") is None:
        pytest.skip("git is required")
    root = tmp_path_factory.mktemp("dead12569") / "estate"
    root.mkdir()
    for name, (text, _, _) in CASES.items():
        (root / name).write_text(text, encoding="utf-8")
    (root / "other.py").write_text("def unrelated():\n    return 0\n", encoding="utf-8")
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "baseline"]):
        _git(root, *args)
    return root


def _git(root, *args):
    subprocess.run(  # noqa: S603
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args],  # noqa: S607
        cwd=root,
        check=True,
        capture_output=True,
    )


@pytest.fixture(scope="module")
def full_db(repo):
    return _scan(repo, repo.parent / "full")


@pytest.fixture(scope="module")
def flags(full_db):
    return _flags(full_db)


@pytest.mark.parametrize("name", [n for n, (_, dead, live) in CASES.items() if dead or live])
def test_only_the_unreached_units_are_flagged(flags, name):
    _, dead, live = CASES[name]
    seen = flags.get(name, {})
    assert dead | live <= set(seen), f"not extracted: {(dead | live) - set(seen)}"
    assert {u for u in dead | live if seen[u]} == dead


@pytest.mark.slow(
    reason="a full scan and a delta scan of every case (about 17 s on CI when a split part runs it alone)"
)
def test_a_delta_scan_flags_the_same_functions(repo, full_db, flags):
    (repo / "other.py").write_text("def unrelated():\n    return 1\n", encoding="utf-8")
    _git(repo, "commit", "-qam", "touch an unrelated file")
    assert _flags(_scan(repo, repo.parent / "delta", "--incremental", str(full_db))) == flags
