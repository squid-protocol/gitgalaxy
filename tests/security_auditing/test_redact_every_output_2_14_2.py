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

from gitgalaxy.security.redaction import _NEXT_SETTING, LogFilter, Redactor, find_secrets, redact_loose, values_regex
from gitgalaxy.security.secret_text import REDACTED, has_url_password, key_spans, redact_secrets
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import redacted_literals, scan_to_db
from gitgalaxy.tools.log_scanning.pii_leak_hunter import mask_pii
from tests._timing import assert_cpu_below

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


# --- the second review: cases an outside model found after the first fix ---


MADE_UP = {
    "{A}": "Kx9Tr4" + "Mp2Qv7",
    "{B}": "Qv4Hawk" + "9Lynx",
    "{C}": "velvet" + "mango",
    "{D}": "cobalt" + "bridge",
    "{E}": "Velvet!" + "Mango#Sky",
    "{F}": "$ecret" + "99!Mango",
}


def _fill(text: str) -> str:
    for mark, value in MADE_UP.items():
        text = text.replace(mark, value)
    return text


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("<password>{A}</password>", "{A}"),
        ('<add key="DbPassword" value="{A}" />', "{A}"),
        ("- name: DB_PASSWORD\n  value: {A}\n", "{A}"),
        ('{"name": "DB_PASSWORD", "value": "{A}"}', "{A}"),
        ("api_token: |-\n  {A}\n", "{A}"),
        ("ENV DB_PASSWORD {A}\n", "{A}"),
        ("docker login -u ci -p {A} registry.example.com", "{A}"),
        ("redis-cli -h cache.internal -a {A} ping", "{A}"),
        ("curl -k \\\n  -u deploy:{A} https://api.example.com", "{A}"),
        ("Authorization: Token {A}Wn3Ys6", "{A}Wn3Ys6"),
        ('ds.setPassword("{C}");', "{C}"),
        ('apiSecret := []byte("{B}2Mp")', "{B}2Mp"),
        ('var password = @"{A}";', "{A}"),
        ('let db_password = r#"{B}"#;', "{B}"),
        ('os.getenv("DB_PASSWORD", "{C}")', "{C}"),
        ("CREATE ROLE app LOGIN PASSWORD '{D}';", "{D}"),
        ("spring.datasource.password={E}\n", "{E}"),
        ("db.password     = {A}\n", "{A}"),
        ('DB_PASSWORD = "{F}"', "{F}"),
        ('pw = "{A}"', "{A}"),
        ('db_psw = "{A}"', "{A}"),
        ('SIGNING_KEY = "{A}Wn3Ys6Zb8Cd1"', "{A}Wn3Ys6Zb8Cd1"),
        ('\u0130stanbul\nDB_PASSWORD = "{A}"', "{A}"),
        ("mail ops@example.com for appuser:{A}@db.prod.local", "{A}"),
    ],
)
def test_ways_to_write_a_password_the_first_fix_missed(text: str, secret: str) -> None:
    secret = _fill(secret)
    found = find_secrets(_fill(text), "")
    assert any(secret in value for value in found.every())


@pytest.mark.parametrize(
    ("text", "language", "name"),
    [
        ("from oauth2token import OAuth2Token\ndef verify(token: OAuth2Token): ...\n", "python", "OAuth2Token"),
        ("def sha256_hash(raw): ...\npassword = sha256_hash\n", "python", "sha256_hash"),
        ('password = "argon2id"\n', "python", "argon2id"),
        ('import x from "xapp-frame-python";\n', "javascript", "xapp-frame-python"),
        ('import { B } from "@acme/sk-ComponentLibrary-core";\n', "typescript", "sk-ComponentLibrary-core"),
        ("http://[2001:db8::1]:8080/users/bob@example.com\n", "python", "2001:db8::1"),
        ("https://azure-devops-2026@dev.azure.com/org\n", "python", "azure-devops-2026"),
        ("https://docs.example.com/auth?key=oauth2_pkce\n", "python", "oauth2_pkce"),
        ("EXEC CICS SIGNON USERID(WS-USER) PASSWORD(WS-PASSWORD1) END-EXEC\n", "cobol", "WS-PASSWORD1"),
        ('password = "account1"\naccount10_total()\n', "python", "account10_total"),
    ],
)
def test_names_and_imports_stay_readable(text: str, language: str, name: str) -> None:
    redactor = Redactor()
    redactor.learn(find_secrets(text, language))
    assert name in redactor.text(text)


def test_a_word_that_starts_a_secret_stays_at_the_end_of_a_sentence() -> None:
    redactor = Redactor()
    redactor.learn(find_secrets('DB_PASSWORD = "production' + '2026!"', "python"))
    text = "Load the daily ledger totals of every branch office for production."
    assert redactor.walk({"docstring": text}) == {"docstring": text}


def test_a_token_used_as_a_function_name_is_still_hidden() -> None:
    token = "ghp_" + "OcRpKz2x8WFWisKwS5jS6cYvK0"
    assert token in find_secrets(f"def {token}(): ...\npassword = {token}\n", "python").strong


def test_a_thousand_secrets_that_share_a_start() -> None:
    values = ["a" * n + "1" for n in range(12, 1100)]
    pattern = values_regex(values, bounded=False)
    assert pattern is not None
    assert pattern.sub("", values[-1]) == ""


def test_a_key_line_of_plus_signs_is_read_in_linear_time() -> None:
    text = "-----BEGIN RSA PRIVATE KEY-----\n" + "+" * 200_000 + "@"
    assert_cpu_below(lambda: key_spans(text), 2, what="key_spans")


def test_a_traceback_in_the_log_is_cleaned() -> None:
    try:
        raise ValueError(_fill('password = "{A}"'))
    except ValueError:
        record = logging.LogRecord("x", logging.ERROR, "x", 1, "failed", None, sys.exc_info())
    LogFilter().filter(record)
    assert _fill("{A}") not in logging.Formatter().format(record)


@pytest.mark.parametrize(
    "token",
    [
        "cf" + "ut_" + "aB3dE6gH9j" * 4 + "1a2b3c4d",
        "sntr" + "yu_" + "0a1b2c3d" * 8,
        "xw" + "fp-" + "123456789012-1a2b3c4d5e6f",
        "shp" + "ua_" + "0a1b2c3d" * 4,
    ],
)
def test_token_formats_their_vendors_publish(token: str) -> None:
    assert token not in redact_loose(f"call with {token} now")


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("num_tokens = CreateCompressed2Tree(tree, tokens);\n", "CreateCompressed2Tre"),
        ("pass_mask = _mm_castsi128_ps(p32_0);\n", "_mm_castsi128_p"),
        ("secretnext = EndGame1\n", "EndGame1"),
        ("MF_SECRET = 0x00080000,\n", "0x00080000"),
        ("VK_SUBPASS_DEPENDENCY = VK_STRUCTURE_TYPE_SUBPASS_DEPENDENCY_2,\n", "VK_STRUCTURE_TYPE_SUBPASS_DEPENDENCY_2"),
        ("tls://127.0.0.1:443?key=private.key&cert=x\n", "private.key"),
        ("the attribute identified by 'attr_name'\n", "attr_name"),
        ("BASIC Lokhttp3/logging/HttpLogging\n", "Lokhttp3/logging/HttpLogging"),
        ("AWS_SECRET_ACCESS_KEY=\nAWS_DEFAULT_REGION=us-east-1\n", "us-east-1"),
        ('S3_SECRET_KEY = "s3_secret_key"\n', "s3_secret_key"),
    ],
)
def test_names_in_code_are_left_in_the_graph(text: str, name: str) -> None:
    redactor = Redactor()
    redactor.learn(find_secrets(text, "cpp"))
    assert redactor.walk({"calls": [name, f"{name}s"], "path": name}) == {"calls": [name, f"{name}s"], "path": name}


def test_a_password_that_may_be_a_name_is_hidden_in_any_files_text() -> None:
    redactor = Redactor()
    redactor.learn(find_secrets(f"DB_PASSWORD={SHORT}\n", "python"))
    assert SHORT not in redactor.walk({"docstring": f"uses {SHORT} here"})["docstring"]


def test_a_password_in_an_address_is_hidden_in_names_too() -> None:
    redactor = Redactor()
    redactor.learn(find_secrets(f". https://h.example/x.ps1?token={SHORT}\n", "powershell"))
    assert SHORT not in str(redactor.walk({"calls": [f"https://h.example/x.ps1?token={SHORT}", SHORT]}))


def test_the_next_setting_pattern_is_linear() -> None:
    attack = "A.A_0.__A.0" + "_" * 200_000 + "\0"
    assert_cpu_below(lambda: _NEXT_SETTING.match(attack), 1, what="_NEXT_SETTING")
