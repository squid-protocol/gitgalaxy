"""No output of a scan holds a secret the scan can recognize, and ordinary text is left alone (2.14.2).

Every value is made up and put together here, so no scanner reads this file as a leak.
"""

import contextlib
import json
import logging
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.security.redaction import LogFilter, Redactor, find_secrets, redact_loose
from gitgalaxy.security.secret_text import REDACTED, has_url_password, redact_secrets
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import redacted_literals, scan_to_db
from gitgalaxy.tools.log_scanning.pii_leak_hunter import mask_pii

ROOT = Path(__file__).resolve().parents[2]
GH = "gh" + "p_"
IMPORT, NAMED, REMOTE, HOST = (GH + c * 6 + "1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P" for c in "abcd")
SHORT = "Kite9" + "Zebra4"
SLASH = "Ab/3x" + "Mango8Reef"
COBOL, JCL = "Qv4" + "Hawk1", "Tn7" + "Lynx2"
KEY_LINES = [f"{n:02d}" + "aB3dE6gH9jK2mN5pQ8sT1vW4yZ7" * 2 for n in range(30)]
PLANTED = (IMPORT, NAMED, REMOTE, HOST, SHORT, SLASH, COBOL, JCL, KEY_LINES[-1])


def _cli(*args: object) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(ROOT), "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER"}
    cmd = [sys.executable, "-m", "gitgalaxy.cli", *map(str, args)]
    return subprocess.run(cmd, capture_output=True, encoding="utf-8", env=env)


def _git(repo: Path, *args: str) -> None:
    who = ("-c", "user.name=t", "-c", "user.email=t@example.com")
    subprocess.run(["git", "-C", str(repo), *who, *args], check=True, capture_output=True)


def _plant(repo: Path) -> None:
    key = "\n".join(
        f"# {line}" for line in ("-----BEGIN RSA " + "PRIVATE KEY-----", *KEY_LINES, "-----END RSA KEY-----")
    )
    (repo / "a.js").write_text(
        f'import x from "https://{IMPORT}@h.example/y.js";\nexport function go(a) {{ return a; }}\n'
    )
    (repo / "b.py").write_text(
        f'API_KEY = "{NAMED}"\n\n\n# {NAMED} was rotated\ndef one():\n    return 1\n\n\n'
        f"# DB_PASSWORD={SHORT}\ndef two():\n    # TODO drop DB_PASSWORD={SHORT}\n    return 2\n\n\n{key}\ndef three():\n    return 3\n"
    )
    (repo / "requirements.txt").write_text(f"git+https://ci:{SLASH}@h.example/x.git\n")
    (repo / "PAY.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PAY.\n       DATA DIVISION.\n       WORKING-STORAGE SECTION.\n"
        f"       01  WS-PASSWORD PIC X(8) VALUE '{COBOL}'.\n       01  WS-TITLE PIC X(9) VALUE 'QUARTERLY'.\n"
        "       PROCEDURE DIVISION.\n       MAIN-PARA.\n           GOBACK.\n"
    )
    (repo / "P.jcl").write_text(f"//PAYJOB JOB (A),'P',USER=PAYU,PASSWORD={JCL}\n//S1 EXEC PGM=PAY\n")


def _column(path: Path, query: str) -> set[str]:
    with contextlib.closing(sqlite3.connect(path)) as db:  # an open one leaves side files beside the reports
        return {str(row[0]) for row in db.execute(query)}


def _holding(folder: Path, secrets=PLANTED) -> list[str]:
    return [
        f"{path.name}: {secret[:5]}..."
        for path in sorted(folder.rglob("*"))
        if path.is_file()
        for secret in secrets
        if secret.lower().encode() in path.read_bytes().lower()
    ]


@pytest.fixture(scope="module")
def scanned(tmp_path_factory):
    repo, out = tmp_path_factory.mktemp("repo"), tmp_path_factory.mktemp("out")
    _plant(repo)
    _git(repo, "init", "-q")
    _git(repo, "remote", "add", "origin", f"https://x-access-token:{REMOTE}@h.example/r.git")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "one")
    done = _cli("scan", repo, "--offline", "--emit-gpu", "--fail-on-secrets", "--output", f"{out}/")
    return repo, out, done


def test_no_output_and_no_log_holds_a_planted_secret(scanned):
    _, out, done = scanned
    assert len(names := sorted(p.name for p in out.iterdir() if not p.name.endswith(("-shm", "-wal")))) == 7, names
    assert _holding(out) == []
    assert [s[:5] for s in PLANTED if s in done.stdout + done.stderr] == []
    assert done.returncode == 1  # still reported


def test_ordinary_literals_and_links_survive(scanned):
    _, out, _ = scanned
    db = next(out.glob("*_master.db"))
    values = _column(db, "SELECT value_literal FROM record_data")
    assert any("QUARTERLY" in v for v in values) and any(REDACTED in v for v in values)
    assert _column(db, "SELECT file_name FROM file_data") >= {"a.js", "b.py"}


def test_a_delta_scan_cleans_what_an_older_database_holds(scanned, tmp_path):
    repo, out, _ = scanned
    base = tmp_path / "base.db"
    base.write_bytes(next(out.glob("*_master.db")).read_bytes())
    db = sqlite3.connect(base)
    db.execute("UPDATE function_data SET docstring = ?", (f"DB_PASSWORD={SHORT}",))
    db.execute(
        "UPDATE file_data SET raw_imports = ? WHERE file_name = 'a.js'", (json.dumps([f"https://{IMPORT}@h/y"]),)
    )
    db.commit()
    db.close()
    (repo / "new.py").write_text("x = 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "two")
    new = tmp_path / "new"
    new.mkdir()
    done = _cli("scan", repo, "--offline", "--incremental", base, "--output", f"{new}/")
    assert done.returncode == 0, done.stderr[-2000:]
    assert _holding(new) == []


def test_the_translator_gets_true_literals_and_refuses_redacted_ones(scanned, tmp_path):
    repo, out, _ = scanned
    private = scan_to_db(repo, tmp_path / "private")
    values = _column(private, "SELECT value_literal FROM record_data")
    assert any(COBOL in v for v in values)
    assert redacted_literals(private) is None
    assert redacted_literals(next(out.glob("*_master.db"))) == "record_data.value_literal"


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        (f'# os.getenv("DB_PASSWORD", "{SHORT}")', SHORT),
        (f"curl -u bob:{SHORT} https://h.example", SHORT),
        (f"Authorization: Bearer {SHORT}{SHORT}", SHORT),
        (f"Server=db;User Id=bob;Password={SHORT};", SHORT),
        (f"https://h.example/x?access_token={SHORT}", SHORT),
        ("xoxb-" + "441868494581-8988943983285-jfIZ4SOcMz9CPVNPkNa1Hedc", "jfIZ4SOcMz9CPVNPkNa1Hedc"),
        (f'# password = \\\n#   "{SHORT}{SHORT}"', SHORT),
        (f'k = "{GH}F4z69vQJX9fE3ozdn8" + "iZZyHYHXrYdQ7p5a3E"', "iZZyHYHXrYdQ7p5a3E"),
        (f"IDENTIFIED BY '{SHORT}'", SHORT),
    ],
)
def test_a_common_shape_is_hidden(text, secret):
    assert secret not in redact_loose(text)


@pytest.mark.parametrize(
    "text",
    [
        "see https://example.com?to=bob@widgets.io for help",
        "Listens on http://localhost:8080,questions=team@example.com go here",
        "clone https://contoso@dev.azure.com/p/_git/r and https://git@github.com/o/r.git",
        "Clone https://${GIT_USER}:${GIT_TOKEN}@git.example.com/a.git first",
        "Reads docker://alpine:3.19@sha256:0123456789abcdef for it.",
        "password = hash_password(raw_password)",
        "Set the password, then call login(user, password=password).",
        "token: String, secret: Optional[str] = None",
        "require ABSPATH . WPINC . '/global-styles-and-settings.php'",
        'Get pass "path" name from URIMAP.',
        'UT-PASSED PIC X(11) VALUE "PASS: "',
        "an unconditional path clause, identified by clause",
    ],
)
def test_ordinary_text_stays(text):
    assert redact_loose(text) == text


def test_prose_after_a_key_header_stays():
    text = "drops the -----BEGIN RSA " + "PRIVATE KEY----- line,\nthen returns the base64 body only"
    assert "then returns the base64 body only" in redact_secrets(text)


def test_a_password_with_an_unescaped_slash_is_a_leak():
    assert has_url_password([f"git+https://ci:{SLASH}@h.example/x.git"])
    assert not has_url_password(["http://localhost:8080/x@1.2"])


def test_equal_secrets_share_a_mark_and_others_do_not():
    redactor = Redactor()
    redactor.learn(find_secrets(f"{IMPORT} {NAMED}"))
    first, again, other = redactor.walk([IMPORT, IMPORT, NAMED])
    assert first == again != other and first.startswith(REDACTED)


def test_a_secret_cut_by_a_length_limit_is_hidden():
    redactor = Redactor()
    redactor.learn(find_secrets(IMPORT))
    record = redactor.walk({"docstring": f"a long comment that uses {IMPORT[:15]}"})
    assert IMPORT[:15] not in record["docstring"]


def test_the_log_filter_hides_a_secret_in_its_arguments():
    record = logging.LogRecord("x", logging.INFO, "f", 1, "read %s", (f"https://ci:{SLASH}@h.example",), None)
    LogFilter().filter(record)
    assert SLASH not in record.getMessage()


@pytest.mark.parametrize("text", ["卡号" + "4111111111" + "111111", "clé" + "123-45-" + "6789"])
def test_a_number_beside_a_letter_outside_ascii_is_masked(text):
    assert "MASKED" in mask_pii(text) or "XXX-XX" in mask_pii(text)
