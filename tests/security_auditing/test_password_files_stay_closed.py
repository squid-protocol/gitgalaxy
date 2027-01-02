"""A scan does not open a password file (`.env` and the like) unless `--read-env-files` is given, and never reports its contents.

Every scan here runs as a user runs it, in its own process. An audit hook in that process and in every worker records each
file Python opens, so a new reader anywhere in the package fails the first test, whatever it does with the text.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.security.password_files import is_password_file

ROOT = Path(__file__).resolve().parents[2]
NAMES = [
    ".env",
    ".env.local",
    ".env.production",
    ".env.staging",
    ".env.example",
    ".env.json",
    ".env.yaml",
    ".env.py",
    ".env.sh",
    ".env.bak",
    ".envrc",
    "prod.env",
    "app/.env",
    "config/deep/.env.test",
    ".netrc",
    "_netrc",
    ".pgpass",
    ".npmrc",
    ".pypirc",
    ".my.cnf",
    ".htpasswd",
    ".git-credentials",
    "deploy/id_rsa",
    "deploy/id_ed25519_sk",
    "deploy/id_rsa.bak",
    "deploy/putty.ppk",
    "terraform.tfvars",
    "prod.auto.tfvars.json",
    "terraform.tfstate",
    "terraform.tfstate.backup",
    ".terraformrc",
    ".aws/credentials",
    "application_default_credentials.json",
    "deploy/billing-service-account.json",
    "deploy/service_account_key.json",
    ".docker/config.json",
    ".kube/config",
    "prod.kubeconfig",
    ".cargo/credentials.toml",
    ".m2/settings.xml",
    ".vault-token",
    "rclone.conf",
    ".streamlit/secrets.toml",
    ".dev.vars",
    "local.settings.json",
]
HOOK = """
import os, sys
LOG = os.environ["OPENED_LOG"]
def seen(event, args):
    if event == "open" and isinstance(args[0], (str, bytes)) and os.fsdecode(args[0]) != LOG:
        fd = os.open(LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        os.write(fd, os.fsencode(args[0]) + b"\\n")
        os.close(fd)
sys.addaudithook(seen)
"""


def _git(repo: Path, *args: str) -> None:
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, *args], check=True, capture_output=True)


def _canaries(number: int) -> list[str]:
    """Made-up contents that no rule takes for a secret, so that only a closed file keeps them out of a report."""
    return [f"remark{number}walnut", f"plain{number}marmalade", f"Odd{number}Velvet47", f"two{number}words"]


def _repo(tmp_path: Path, kind: str) -> Path:
    repo = tmp_path / "repo"
    for number, name in enumerate(NAMES):
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        remark, plain, odd, words = _canaries(number)
        path.write_text(f'# {remark} for ops\nCOLOUR={plain}\nexport ODD={odd}\nNOTE="{words} here"\n')
    (repo / "main.py").write_text("def one():\n    # opens the seen door\n    return 1\n")
    if kind == "ignored":
        (repo / ".gitignore").write_text("".join(f"/{name}\n" for name in NAMES))
    if kind != "no git":
        _git(repo, "init", "-q")
        _git(repo, "add", "-A")
        _git(repo, "commit", "-qm", "x")
    return repo


def _run(tmp_path: Path, *args: str) -> tuple[set[str], str]:
    """Run the command line. The files of the repo it opened, and everything it printed and wrote."""
    hook, out, log = tmp_path / "hook", tmp_path / "out", tmp_path / "opened.log"
    hook.mkdir(exist_ok=True)
    out.mkdir(exist_ok=True)
    log.unlink(missing_ok=True)
    (hook / "sitecustomize.py").write_text(HOOK)
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join((str(hook), str(ROOT))),
        "OPENED_LOG": str(log),
        "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER",
    }
    done = subprocess.run(
        [sys.executable, "-m", "gitgalaxy.cli", *args], capture_output=True, encoding="utf-8", env=env, cwd=out
    )
    assert done.returncode == 0, done.stderr[-2000:]
    repo = (tmp_path / "repo").as_posix() + "/"
    opened = {os.fsdecode(line).replace("\\", "/") for line in log.read_bytes().splitlines()}
    blobs = (p.read_bytes().decode("utf-8", "replace") for p in out.rglob("*") if p.is_file())
    return {o.removeprefix(repo) for o in opened if o.startswith(repo)}, "\n".join((done.stdout, done.stderr, *blobs))


def _leaked(written: str) -> list[str]:
    return [f"{name}: {c}" for number, name in enumerate(NAMES) for c in _canaries(number) if c in written]


def _scan(tmp_path: Path, *more: str) -> tuple[set[str], str]:
    return _run(
        tmp_path, "scan", str(tmp_path / "repo"), "--output", str(tmp_path / "out" / "o.json"), "--emit-gpu", *more
    )


@pytest.mark.parametrize("kind", ["committed", "ignored", "no git"])
def test_a_scan_neither_opens_nor_reports_a_password_file(tmp_path: Path, kind: str) -> None:
    _repo(tmp_path, kind)
    opened, written = _scan(tmp_path)
    assert "main.py" in opened and "opens the seen door" in written  # the hook and the search both work
    assert sorted(opened & set(NAMES)) == []
    assert _leaked(written) == []
    if kind != "ignored":
        assert "--read-env-files" in written  # the scan says what it left closed


def test_a_delta_scan_leaves_password_files_closed_too(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "committed")
    _scan(tmp_path)
    (baseline,) = (tmp_path / "out").rglob("*_master.db")
    with (repo / ".env.staging").open("a") as env, (repo / "main.py").open("a") as code:
        env.write("MORE=1\n")
        code.write("\n\ndef two():\n    return 2\n")
    _git(repo, "commit", "-qam", "y")
    opened, written = _scan(tmp_path, "--incremental", str(baseline))
    assert "main.py" in opened
    assert sorted(opened & set(NAMES)) == []
    assert _leaked(written) == []


@pytest.mark.parametrize("tool", ["binaries", "apis"])
def test_the_other_checks_leave_them_closed(tmp_path: Path, tool: str) -> None:
    repo = _repo(tmp_path, "no git")
    (repo / "openapi.json").write_text(
        '{"openapi": "3.0.0", "info": {}, "paths": {}}'
    )  # `check apis` stops without one
    opened, written = _run(tmp_path, "check", tool, str(repo))
    assert "main.py" in opened
    assert sorted(opened & set(NAMES)) == []
    assert _leaked(written) == []


def test_the_flag_gives_permission(tmp_path: Path) -> None:
    """With the flag the scan opens an ignored `.env` to learn its password, and then hides the copy in a comment."""
    repo = _repo(tmp_path, "ignored")
    value = "Gran" + "ite" + "7Owl"
    (repo / ".env").write_text("DB_PASS" + f"WORD={value}\n")
    (repo / "main.py").write_text(f'def one():\n    """Staging falls back to {value} here."""\n    return 1\n')
    opened, written = _scan(tmp_path, "--read-env-files")
    assert ".env" in opened
    assert "Staging falls back to" in written and value not in written


@pytest.mark.parametrize("name", [*NAMES, ".ENV", "a\\.env"])
def test_these_names_are_password_files(name: str) -> None:
    assert is_password_file(name)


@pytest.mark.parametrize(
    "name",
    ["env.py", ".environment", "environment.yml", "env", "src/env/a.py", ".env/bin/a", "a.envelope"]
    + ["id_rsa.pub", "config.json", "app/config.json", "kube/config", "settings.xml", "secrets.yaml", "variables.tf"]
    + ["service-accounts.md", "service_account.py", "serviceaccount.yaml", "my_id_rsa_helper.py", "settings.json"],
)
def test_these_names_are_not(name: str) -> None:
    assert not is_password_file(name)
