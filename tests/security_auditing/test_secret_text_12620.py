"""#12620, #12621: a planted secret is in none of the files a scan writes, nor in its log, and still fails the build.

Every value is made up and put together here, so no scanner reads this file as a leak.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.security.secret_text import REDACTED, has_url_password, redact_secrets

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "gh" + "p_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
ADDRESS_WORD = "zq81mvk20xhw75tbnc93"  # a password in no known format
QUOTED = "Zx9-Planted-Value-77!"


def _scan(repo: Path, out: Path) -> tuple[int, str]:
    env = {**os.environ, "PYTHONPATH": str(ROOT), "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER"}
    cmd = [sys.executable, "-m", "gitgalaxy.cli", "scan", str(repo), "--offline", "--emit-gpu", "--fail-on-secrets"]
    done = subprocess.run(
        [*cmd, "--output", str(out)], capture_output=True, encoding="utf-8", errors="replace", env=env
    )
    return done.returncode, done.stdout + done.stderr


@pytest.fixture(scope="module")
def leaky(tmp_path_factory):
    repo = tmp_path_factory.mktemp("leaky")
    (repo / "a.py").write_text(
        f'# leading note {TOKEN}\ndef load(a, key="{TOKEN}"):\n    """Load it with {TOKEN} please."""\n'
        f'    db_password = "{QUOTED}"\n    # TODO rotate {TOKEN}\n    if a:\n        return save(db_password)\n'
        "    return key\n\n\ndef save(b):\n    return b\n",
        encoding="utf-8",
    )
    (repo / "run.sh").write_text(f"#!/bin/bash\n# uses {TOKEN}\ngo() {{\n  echo hi\n}}\ngo\n", encoding="utf-8")
    (repo / "requirements.txt").write_text(f"git+https://bot:{ADDRESS_WORD}@h.example/x.git\n", encoding="utf-8")
    package = {"name": "z", "version": "1.0.0", "dependencies": {"q": f"git+https://u:{ADDRESS_WORD}@h.example/q.git"}}
    (repo / "package.json").write_text(json.dumps(package), encoding="utf-8")
    out = tmp_path_factory.mktemp("out")
    code, log = _scan(repo, out)
    return code, log, out


def test_no_report_holds_a_planted_secret(leaky):
    _, log, out = leaky
    reports = sorted(out.iterdir())
    assert len(reports) == 7
    for report in reports:
        data = report.read_bytes()
        for secret in (TOKEN[4:24], QUOTED, ADDRESS_WORD):
            assert secret.encode() not in data, f"{secret[:4]}... in {report.name}"
    assert ADDRESS_WORD not in log and TOKEN not in log


def test_the_finding_is_still_reported_where_it_is(leaky):
    code, log, out = leaky
    sarif = json.loads(next(out.glob("*_sarif.json")).read_text(encoding="utf-8"))
    found = [r for r in sarif["runs"][0]["results"] if r["ruleId"] == "GG-SAST-HARDCODED_SECRETS"]
    places = {
        (
            r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"],
            *r["locations"][0]["physicalLocation"]["region"].values(),
        )
        for r in found
    }
    assert any(uri == "a.py" and line == 4 for uri, line, *_ in places), places
    assert all(REDACTED in r["message"]["text"] for r in found)
    assert code == 1 and "BUILD FAILED: Password in a dependency address in" in log


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        (f"use {TOKEN} here", f"use {REDACTED} here"),
        (f'DB_PASSWORD = "{QUOTED}"', f'DB_PASSWORD = "{REDACTED}"'),
        (f"see https://bot:{ADDRESS_WORD}@h.example/x", f"see https://{REDACTED}@h.example/x"),
        (f"-----BEGIN RSA {'PRIVATE'} KEY-----\nMIIabc\ndef", REDACTED),
        ("Load the file, then call save_everything_to_disk(path).", None),
        (f"see https://bot:ab@{ADDRESS_WORD}@h.example/x", f"see https://{REDACTED}@h.example/x"),  # an unescaped @
        ("clone ssh://git@h.example/x.git", None),
        ("See https://h.example/a/very/long/path?q=1#part", None),
        ("# ---------------------------------- setup", None),
        ("", None),
    ],
)
def test_only_the_secret_is_replaced(text, shown):
    assert redact_secrets(text) == (text if shown is None else shown)


@pytest.mark.parametrize(
    ("address", "leak"),
    [
        (f"git+https://bot:{ADDRESS_WORD}@h.example/x.git", True),
        (f"https://:{ADDRESS_WORD}@h.example/simple", True),
        ("git+ssh://git@h.example/x.git", False),
        ("https://${USER}:${TOKEN}@h.example/simple", False),
        ("https://bot:{{ token }}@h.example/x", False),
        ("https://bot:****@h.example/x", False),
        ("https://bot:%TOKEN%@h.example/x", False),
        ("https://$TOKEN:x-oauth-basic@h.example/x", False),
        (f"https://{ADDRESS_WORD}:x-oauth-basic@h.example/x", True),
        (f"https://bot:%40{ADDRESS_WORD}@h.example/x", True),  # %40 is an escaped @
        (f"https://bot:$9{ADDRESS_WORD}@h.example/x", True),
        ("https://h.example/x@1.2", False),
        ("^1.2.3", False),
    ],
)
def test_an_address_leaks_only_a_written_out_password(address, leak):
    assert has_url_password([address]) is leak


def test_check_secrets_reads_dependency_addresses(tmp_path, monkeypatch, capsys):
    import gitgalaxy.tools.supply_chain_security.vault_sentinel as sentinel

    monkeypatch.setenv("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    monkeypatch.setattr(sys, "argv", ["vault_sentinel", str(tmp_path)])
    line = f"git+https://bot:{ADDRESS_WORD}@h.example/x.git\n"
    (tmp_path / "notes.txt").write_text(line, encoding="utf-8")  # an example in prose is not a dependency
    sentinel.main()
    (tmp_path / "requirements.txt").write_text(line, encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        sentinel.main()
    assert stop.value.code == 1
    assert ADDRESS_WORD not in capsys.readouterr().out


# Every place an address can stand in a manifest the scan reads, and the file it stands in.
ADDRESS = f"https://bot:{ADDRESS_WORD}@h.example/x"
PLACES = {
    "requirements index": ("requirements.txt", f"--index-url {ADDRESS}\nflask==3.0\n"),
    "requirements named": ("requirements.txt", f"foo @ git+{ADDRESS}.git\n"),
    "requirements editable": ("requirements.txt", f"-e git+{ADDRESS}.git#egg=foo\n"),
    "pip.conf": ("pip.conf", f"[global]\nindex-url = {ADDRESS}\n"),
    "poetry url": ("pyproject.toml", f'[tool.poetry.dependencies]\nfoo = {{url = "{ADDRESS}.whl"}}\n'),
    "poetry source": ("pyproject.toml", f'[[tool.poetry.source]]\nname = "a"\nurl = "{ADDRESS}"\n'),
    "gradle": ("build.gradle", f'repositories {{\n  maven {{ url "{ADDRESS}" }}\n}}\n'),
    "yarn.lock": ("yarn.lock", f'foo@^1.0.0:\n  version "1.0.0"\n  resolved "{ADDRESS}.tgz"\n'),
    "package.json ssh": ("package.json", json.dumps({"dependencies": {"q": ADDRESS.replace("https", "ssh")}})),
    "package-lock.json": (
        "package-lock.json",
        json.dumps({"packages": {"node_modules/q": {"version": "1.0.0", "resolved": f"{ADDRESS}.tgz"}}}),
    ),
}


def test_an_address_is_caught_and_hidden_wherever_a_manifest_holds_it(tmp_path_factory):
    repo, out = tmp_path_factory.mktemp("places"), tmp_path_factory.mktemp("out")
    for number, (name, text) in enumerate(PLACES.values()):
        (repo / f"p{number}").mkdir()
        (repo / f"p{number}" / name).write_text(text, encoding="utf-8")
    code, log = _scan(repo, out)
    missed = [
        place
        for number, (place, (name, _)) in enumerate(PLACES.items())
        if f"Password in a dependency address in p{number}/{name}" not in log
    ]
    assert code == 1 and not missed
    assert ADDRESS_WORD not in log
    assert [r.name for r in out.iterdir() if ADDRESS_WORD.encode() in r.read_bytes()] == []
