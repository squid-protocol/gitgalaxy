"""A written-out password shorter than 16 characters fails both secret checks, and a public certificate fails neither.

Every password here is made up.
"""

import subprocess
import sys

import pytest
from _timing import REDOS_LIMIT_S, assert_cpu_below

from gitgalaxy.security.redaction import find_secrets, quoted_passwords
from gitgalaxy.security.security_lens import SecurityLens

CAUGHT = [
    'db_password = "Zk82hsQpLw01xT"',
    "DB_PASSWORD = 'tulip77field'",
    '  "password": "Zk82hsQpLw"',
    "password: 'Zk82hsQpLw'",
    'password: str = "Zk82hsQpLw"',
    'dbPassword := "Zk82hsQpLw"',
    "config['db_passwd'] = 'Zk82hsQpLw'",
    'String senha = "tulipa77campo";',
    '# old: password = "Zk82hsQpLw"',
]
CLEAN = [
    'password = ""',
    'password = "changeme"',
    'password = "abc123"',
    'password = os.environ["DB_PASSWORD_2"]',
    'password = "${DB_PASSWORD1}"',
    'password = "$DB_PASSWORD1"',
    'password = "{{ db_password1 }}"',
    'password = "<your-password1>"',
    'password_hasher = "pbkdf2_sha256"',
    'password_field = "password2_input"',
    'password_file = "secrets/db1.txt"',
    'password_label = "Enter password 2"',
    'if password == "": raise ValueError("code 1234 wrong")',
    'bypass = "Zk82hsQpLw"',
    'compass_id = "Zk82hsQpLw"',
    'PWD="build4linux"',
    'password = "correct horse battery 9"',
]


@pytest.mark.parametrize("line", CAUGHT)
def test_a_written_out_password_is_found_and_also_hidden(line):
    assert quoted_passwords(line) == 1
    value = [v for v in line.replace("'", '"').split('"') if any(map(str.isdigit, v))][-1]
    assert value in find_secrets(line, "python").every(), "what fails a build has to be hidden in the reports"


@pytest.mark.parametrize("line", CLEAN)
def test_a_name_a_variable_or_a_placeholder_is_no_password(line):
    assert quoted_passwords(line) == 0


def test_the_search_stays_linear():
    for text in (
        "password" * 40_000,
        "a_" * 150_000 + "password",
        'password = "' + "a1" * 150_000,
        "password " * 30_000,
    ):
        assert_cpu_below(lambda t=text: quoted_passwords(t), REDOS_LIMIT_S)


def _check(tmp_path):
    return subprocess.run(
        [sys.executable, "-m", "gitgalaxy.tools.supply_chain_security.vault_sentinel", str(tmp_path)],
        capture_output=True,
        text=True,
    )


def _scan(tmp_path, *more):
    out = tmp_path.parent / f"{tmp_path.name}-out"
    out.mkdir(exist_ok=True)
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "gitgalaxy.galaxyscope",
            str(tmp_path),
            "--fail-on-secrets",
            "--output",
            str(out / "r.json"),
            *more,
        ],
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize(
    ("name", "text", "check_fails", "scan_fails"),
    [
        ("app/settings.py", 'db_password = "Zk82hsQpLw01xT"\n', True, True),
        ("tests/test_login.py", 'password = "Zk82hsQpLw01xT"\n', False, False),  # ALLOWLIST_PATHS covers tests/
        ("infra/prod.tfvars", 'db_password = "Zk82hsQpLw01xT"\n', True, False),  # a scan leaves it closed
        ("app/ca.py", 'CA = """\n-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n"""\n', False, False),
        ("certs/ca.pem", "-----BEGIN CERTIFICATE-----\nMIIB\n-----END CERTIFICATE-----\n", False, False),
        ("app/key.py", 'K = """\n-----BEGIN PRIVATE KEY-----\nMIIB\n-----END PRIVATE KEY-----\n"""\n', True, True),
    ],
)
def test_what_each_check_says(tmp_path, name, text, check_fails, scan_fails):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("def main():\n    return 1\n")
    path = tmp_path / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    check, scan = _check(tmp_path), _scan(tmp_path)
    assert (check.returncode == 1) is check_fails, check.stdout[-800:]
    assert (scan.returncode == 1) is scan_fails, scan.stderr[-800:]
    for said in (check.stdout, check.stderr, scan.stdout, scan.stderr):
        assert "Zk82hsQpLw01xT" not in said


def test_an_ignore_comment_still_lets_the_scan_pass(tmp_path):
    (tmp_path / "a.py").write_text('# galaxyscope:ignore sec_hardcoded_secrets\npassword = "Zk82hsQpLw01xT"\n')
    assert _scan(tmp_path).returncode == 0


def test_a_public_certificate_scores_nothing():
    lens = SecurityLens()
    for block, hits in (("CERTIFICATE", 0), ("PRIVATE KEY", 1)):
        found = lens.scan_content(f"-----BEGIN {block}-----\nMIIB\n")
        assert found["counts"].get("hardcoded_secrets", 0) == hits
