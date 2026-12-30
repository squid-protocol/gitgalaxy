"""#12622, #12623: a check that leaves something out says so, and lists every secret it finds.

Every value is made up and put together here, so no scanner reads this file as a leak.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import gitgalaxy.tools.supply_chain_security.vault_sentinel as sentinel
from gitgalaxy.recorders.sarif_recorder import SarifRecorder
from gitgalaxy.security.security_lens import SecurityLens

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "gh" + "p_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7"  # two characters short: each use adds its own


def _tokens(count: int) -> str:
    return "".join(f'k{i} = "{TOKEN}{i:02d}"\n' for i in range(count))


def _findings(tmp_path: Path, content: str, rule: str) -> list[dict]:
    found = SecurityLens().scan_content(content, language="python")
    telemetry = {
        "threat_snippets": found["snippets"],
        "threat_sites": found["sites"],
        "threat_counts": found["counts"],
    }
    out = tmp_path / "x_sarif.json"
    SarifRecorder(version="0").generate_report([{"path": "a.py", "telemetry": telemetry}], {}, {}, str(out))
    results = json.loads(out.read_text(encoding="utf-8"))["runs"][0]["results"]
    return [r for r in results if r["ruleId"] == rule]


def test_every_secret_is_listed_on_its_own_line(tmp_path):
    found = _findings(tmp_path, _tokens(15) + f'again = "{TOKEN}00"\n', "GG-SAST-HARDCODED_SECRETS")
    lines = [r["locations"][0]["physicalLocation"]["region"]["startLine"] for r in found]
    assert lines == list(range(1, 17))
    assert not any("listed:" in r["message"]["text"] for r in found)


def test_another_rule_says_how_many_matches_it_leaves_out(tmp_path):
    found = _findings(tmp_path, "get(url, verify=False)\n" * 5, "GG-SAST-SAFETY_BYPASSES")
    assert len(found) == 1
    assert found[0]["message"]["text"].endswith("(listed: 1 of 5 matches of this rule in this file)")


@pytest.fixture
def repo(tmp_path):
    for folder in ("src", "vendor", "node_modules/x"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "src/a.py").write_text("def f(a):\n    return a\n", encoding="utf-8")
    for leak in ("vendor/v.py", "node_modules/x/n.py"):
        (tmp_path / leak).write_text(_tokens(1), encoding="utf-8")
    return tmp_path


def _check(monkeypatch, *args) -> int:
    monkeypatch.setenv("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    monkeypatch.setattr(sys, "argv", ["vault_sentinel", *map(str, args)])
    try:
        sentinel.main()
    except SystemExit as stop:
        return int(stop.code or 0)
    return 0


def test_check_secrets_names_the_folders_it_did_not_read(repo, monkeypatch, capsys):
    assert _check(monkeypatch, repo) == 0
    shown = capsys.readouterr().out
    assert "Folders Not Read     : 2" in shown
    assert "-> node_modules/" in shown and "-> vendor/" in shown and "--include-vendor" in shown


def test_include_vendor_reads_vendor_but_not_packages(repo, monkeypatch, capsys):
    assert _check(monkeypatch, repo, "--include-vendor") == 1
    shown = capsys.readouterr().out
    assert "vendor/v.py" in shown and "Folders Not Read     : 1" in shown and "-> node_modules/" in shown


def test_the_audit_report_names_skipped_folders_without_git(repo, tmp_path_factory):
    out = tmp_path_factory.mktemp("out")
    env = {**os.environ, "PYTHONPATH": str(ROOT), "GITGALAXY_LICENSE_KEY": "COMMUNITY_FREE_TIER"}
    cmd = [sys.executable, "-m", "gitgalaxy.cli", "scan", str(repo), "--offline", "--audit-only", "--output", str(out)]
    subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", env=env, check=True)
    report = next(out.glob("*_audit.json")).read_text(encoding="utf-8")
    assert '"vendor/"' in report and '"node_modules/"' in report and "Folder not read" in report
