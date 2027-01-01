"""Passwords written in sentences, commands and calls are hidden, and ordinary text is left alone (2.14.3).

Every value is made up and put together here, so no scanner reads this file as a leak.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.security.redaction import Redactor, find_secrets, redact_loose
from gitgalaxy.security.written_secrets import _sql_rows, dense, in_secret_file
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from tests._timing import assert_cpu_below

ROOT = Path(__file__).resolve().parents[2]
P = "Gran" + "ite" + "7Owl"  # the made-up password in most texts below
PW, PASS = "pass" + "word", "PASS" + "WORD"

WRITTEN = [
    f"The staging {PW} is {P}.",
    f"Log in as admin with {PW} {P} and open the page.",
    f"creds are ops / {P}, ask Dana for the token",
    f"TODO rotate the {PW} from {P} to something else",
    f"Use {P} as the {PW} for the demo box",
    f"{P} is the old {PW}",
    f"The vault asks for a {PW}. It's {P}",
    f"| user | {PW} |\n|---|---|\n| ops | {P} |",
    f"ask Sam for the login, or just use {P}",
    f"The {PW} for the billing box, since the move last spring, has been {P}",
    f"Das Passwort lautet {P}",
    f"* SIGNON WITH USERID/{PASS} OF RPTUSR/{P}",
    f"sqlcmd -S db1 -U sa -P {P} -i load.sql",
    f"plink -ssh ops@h1 -pw {P} uptime",
    f"smbclient //srv/share -U ops%{P}",
    f"echo '{P}' | sudo -S systemctl restart app",
    f"echo 'ops:{P}' | chpasswd",
    f"net use z: \\\\srv\\share /user:ops {P}",
    f"sqlplus app/{P}@prod @load.sql",
    f"htpasswd -b /etc/nginx/users ops {P}",
    f"$c = ConvertTo-SecureString '{P}' -AsPlainText -Force",
    f'smtp.login("ops@example.com", "{P}")',
    f'if (strcmp(input, "{P}") == 0) return 1;',
    f"const secret = process.env.JWT_SECRET || '{P}';",
    f"INSERT INTO users (id, name, {PW}) VALUES (1, 'O''Hara, A', '{P}');",
    f"USERS = {{'alice': '{P}'}}",
    f"           IF WS-{PASS} EQUAL TO '{P}'",
    f"USERID=(NDMOPER,{P}) NETMAP=PROD",
    f"//FTP EXEC PGM=FTP\n//INPUT    DD *\nftp.bank.example\nacmepay\n{P}\ncd /in\nquit\n/*\n",
    f"LOGON RPTADM/{P}",
    f"aws configure set aws_secret_access_key {P}{P}",
    f"kind: Secret\ndata:\n  stripe: {P}{P}\n",
]


@pytest.mark.parametrize("text", WRITTEN)
def test_a_written_password_is_hidden(text: str) -> None:
    assert P not in redact_loose(text)


KEPT = [
    "The password is hashed with bcrypt before storage.",
    "Use argon2id as the password hash for new accounts.",
    "The password must be at least 12 characters and changes every 90 days.",
    "Upgrade the login page from version2 of the schema",
    "UPDATES USER RECORDS USING DB2 AND VSAM",
    "SETROPTS PASSWORD(INTERVAL(90) HISTORY(12))",
    "PASS TOTALS",
    "The token is base64-encoded, see RFC6750 for the header",
    "Forgot password? Ask support to unlock the account.",
    "`OAuth2PasswordRequestForm` reads the username and password",
    "See class sk-loading-indicator-2x-large-wide here",
    "Commit 4f1c2ab9 changed the login page",
    "/* Set the mode bit for a esa/390 psw */",
    "ssh deploy@web1 and check the login log",
    '"license": "BSD-3-Clause"',
    "Build 2025.7.3-rc2 is shown on the login page",
    "################ FTP LOGIN####################",
    'raise AuthError("the password is wrong for user2")',
    "Copy it from https://ftp.example.org/gnu/wget-1.15.tar.gz with your login",
]


@pytest.mark.parametrize("text", KEPT)
def test_ordinary_text_about_credentials_stays(text: str) -> None:
    assert redact_loose(text) == text


def test_a_word_out_of_a_sentence_never_renames_code() -> None:
    found = find_secrets(f"# the {PW} is {P}\ndef {P}(): pass\n", "python")
    assert P in found.loose and P not in found.strong


def test_a_plain_word_password_is_hidden_in_other_files_unless_it_is_common() -> None:
    word = "persim" + "mons"
    for uses, hidden in ((1, True), (5, False)):
        redactor = Redactor()
        redactor.learn(find_secrets(f'DB_{PASS} = "{word}"\n', "python"))
        files = [{"path": f"{i}.py", "docstring": f"Uses {word} here."} for i in range(uses)]
        redactor.settle(files)
        redactor.walk(files)
        assert (word not in json.dumps(files)) is hidden


def test_what_makes_a_word_dense() -> None:
    assert all(map(dense, (P, "Marigold!24", "teapot" + "4411")))
    assert not any(
        map(dense, ("version2", "int64", "2026-12-31", "40-character", "stripe-v3", "foo.bar2(", "sunflower"))
    )


def test_a_file_that_is_a_secret() -> None:
    assert list(in_secret_file("secrets/db", P + "\n")) == [P]
    assert list(in_secret_file("home/.pgpass", f"db:5432:app:svc:{P}\n")) == [P]
    assert list(in_secret_file("notes/readme.txt", P + "\n")) == []


def test_sql_rows_are_read_in_linear_time() -> None:
    assert list(_sql_rows("(1, 'a, (b)', f(2, 3)), ('x''y')")) == [["1", "'a, (b)'", "f(2, 3)"], ["'x''y'"]]
    hostile = f"INSERT INTO t (a, {PW}) VALUES " + "(''" + "''''" * 900
    assert_cpu_below(lambda: find_secrets(hostile, "sql"), 5)


def _scan(repo: Path, out: Path, *more: str) -> str:
    env = {**os.environ, "PYTHONPATH": str(ROOT), "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER"}
    cmd = [sys.executable, "-m", "gitgalaxy.cli", "scan", str(repo), "--output", str(out / "o.json"), *more]
    done = subprocess.run(cmd, capture_output=True, encoding="utf-8", env=env, check=True)
    blobs = (p.read_bytes().decode("utf-8", "replace") for p in out.rglob("*") if p.is_file())
    return "\n".join((done.stdout, done.stderr, *blobs))


def test_a_scan_hides_the_passwords_of_files_it_does_not_read(tmp_path: Path) -> None:
    """A comment repeats a password that only an ignored, an unsupported or an uncommitted file defines."""
    repo, out = tmp_path / "repo", tmp_path / "out"
    repo.mkdir()
    out.mkdir()
    ignored, unsupported, uncommitted, code = (f"{name}{P}" for name in ("Env", "Ini", "New", "Tether"))
    (repo / ".gitignore").write_text(".env\n")
    (repo / ".env").write_text(f"DB_{PASS}={ignored}\n")
    (repo / "app.ini").write_text(f"[db]\n{PW} = {unsupported}\n")
    (repo / "a.py").write_text(
        f'def one():\n    """Staging falls back to {ignored} here."""\n    return 1\n\n\n'
        f"# Production still takes {unsupported}\ndef two():\n    return 2\n\n\n"
        f'def three():\n    """Same as {uncommitted} on the old box."""\n    return 3\n\n\n'
        f'def four():\n    # opens the door\n    door = "{code}"\n    return door\n'
    )
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
        subprocess.run([*git, *args], check=True, capture_output=True)
    (repo / "local.cfg").write_text(f"[db]\n{PW} = {uncommitted}\n")
    written = _scan(repo, out, "--read-env-files")
    assert "Staging falls back to" in written  # the comments are there, without their passwords
    assert [name for name in (ignored, unsupported, uncommitted) if name in written] == []


@pytest.mark.parametrize(
    ("language", "lines", "description"),
    [
        (
            "python",
            ["def f():", "    # Opens the door.", "    # Then waits.", "    key = 'x'"],
            "# Opens the door.\n# Then waits.",
        ),
        ("matlab", ["function f()", "% Opens the door.", "key = 1;"], "% Opens the door."),
        ("matlab", ["function f()", "%{", "Opens the door.", "%}", "key = 1;"], "%{\nOpens the door.\n%}"),
        (
            "python",
            ["def f():", '    """Opens', "    the door.", '    """', "    key = 'x'"],
            '"""Opens\nthe door.\n"""',
        ),
    ],
)
def test_a_description_ends_where_the_code_starts(language: str, lines: list[str], description: str) -> None:
    """The code after a `#` comment used to be stored as part of the function's description."""
    extractor = StructuralExtractor(language, LANGUAGE_DEFINITIONS)
    extractor.raw_content_lines = lines
    assert extractor._extract_documentation_tether(1, language) == description
