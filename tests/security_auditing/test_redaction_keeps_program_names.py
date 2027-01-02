"""A program name that stands near `Signon` or `login` stays readable, and a written password does not (#12872 follow-up).

2.14.3 read `| CC00 | COSGN00 | COSGN00C | Signon Screen |` in CardDemo's README as a login, and hid its sign-on program in
every report. Every password here is made up and put together here, so no scanner reads this file as a leak.
"""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.security.redaction import Redactor, find_secrets, redact_loose

ROOT = Path(__file__).resolve().parents[2]
P = "Gran" + "ite" + "7Owl"
WORD = "pass" + "word"
ROW = "| CC00 | COSGN00 | COSGN00C | Signon Screen |\n"


def _hidden(text: str, names: list[str], language: str = "markdown") -> str:
    redactor = Redactor()
    redactor.learn(find_secrets(text, language))
    redactor.keep_names(names)
    files = [{"path": "README.md", "docstring": text}]
    redactor.settle(files)
    redactor.walk(files)
    return json.dumps(files)


@pytest.mark.parametrize("name", ["COSGN00C", "cosgn00c"])
def test_a_scanned_program_near_a_signon_word_keeps_its_name(name: str) -> None:
    out = _hidden(ROW, [name, "COSGN00"])
    assert "COSGN00C" in out and "COSGN00 " in out


def test_the_same_word_is_hidden_when_no_program_has_that_name() -> None:
    assert "COSGN00C" not in _hidden(ROW, ["COMEN01C"])
    assert "COSGN00C" not in redact_loose(ROW)  # one text on its own: nothing says it is a name


@pytest.mark.parametrize(
    "text",
    [
        f"The staging {WORD} is {P}.",
        f"creds are ops / {P}, ask Dana",
        f"| user | {WORD} |\n|---|---|\n| ops | {P} |\n",
        f'{WORD} = "{P}"',
    ],
)
def test_a_written_password_is_hidden_even_if_a_file_has_its_name(text: str) -> None:
    assert P not in _hidden(text, [P])


def test_a_written_password_in_one_file_beats_a_near_word_in_another() -> None:
    redactor = Redactor()
    redactor.learn(find_secrets(f"| CC00 | {P} | Signon Screen |\n", "markdown"))
    redactor.learn(find_secrets(f"# the {WORD} is {P}\n", "python"))
    redactor.keep_names([P])
    assert P not in redactor.text(f"uses {P}", free=True)


def test_a_scan_keeps_the_signon_program_in_its_moves_and_hides_the_password(tmp_path: Path) -> None:
    repo, out = tmp_path / "repo", tmp_path / "out"
    (repo / "cbl").mkdir(parents=True)
    out.mkdir()
    (repo / "README.md").write_text(
        f"{ROW}| CC01 | COSGN01 | COSGN01C | Signon Help |\n\nLog in as ops with {WORD} {P}.\n"
    )
    (repo / "app.csd").write_text(
        "DEFINE TRANSACTION(CC01) GROUP(APP)\n       PROGRAM(COSGN01C)\n"
    )  # its source is absent
    body = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. {name}.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 NEXT-PGM PIC X(8).
       PROCEDURE DIVISION.
           MOVE 'COSGN00C' TO NEXT-PGM.
           MOVE 'COSGN01C' TO NEXT-PGM.
           MOVE '{p}' TO NEXT-PGM.
           EXEC CICS XCTL PROGRAM(NEXT-PGM) END-EXEC.
"""
    for name in ("COSGN00C", "COMEN01C"):
        (repo / "cbl" / f"{name}.cbl").write_text(body.format(name=name, p=P))
    env = {**os.environ, "PYTHONPATH": str(ROOT), "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER"}
    cmd = [sys.executable, "-m", "gitgalaxy.cli", "scan", str(repo), "--output", str(out / "o.json")]
    subprocess.run(cmd, capture_output=True, env=env, check=True)
    db = next(p for p in out.rglob("*.db") if "master" in p.name)
    with sqlite3.connect(db) as con:
        moved = {row[0] for row in con.execute("SELECT source FROM data_move_data")}
    assert {"'COSGN00C'", "'COSGN01C'"} <= moved
    assert not any(P.encode() in p.read_bytes() for p in out.rglob("*") if p.is_file())
