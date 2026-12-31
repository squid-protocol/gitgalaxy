"""Unit tests for Muninn crashed-scanner detection and explicit workflow permissions (#12074)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parents[1]
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import check_muninn_log  # noqa: E402

CLEAN_LOG = """\
muninn: scanning . (formats=sarif,comment, fail-on=info)
muninn: gitleaks: 0 finding(s)
muninn: zizmor: 0 finding(s)
muninn: actionlint: 0 finding(s)
muninn: poutine: 0 finding(s)
muninn: pipeline-check disabled in config, skipping
muninn: semgrep: 0 finding(s)
muninn: osv-scanner: 0 finding(s)
muninn: trivy: 0 finding(s)
muninn: checkov: 7 finding(s)
muninn: skillspector: 3 finding(s)
muninn: wrote muninn.sarif
"""


def test_parse_enabled_scanners_matches_repo_muninn_yml():
    cfg = (REPO_ROOT / "muninn.yml").read_text(encoding="utf-8")
    enabled = check_muninn_log.parse_enabled_scanners(cfg)
    assert enabled == [
        "gitleaks",
        "zizmor",
        "actionlint",
        "poutine",
        "semgrep",
        "osv-scanner",
        "trivy",
        "checkov",
        "skillspector",
    ]


def test_clean_log_passes(tmp_path):
    log = tmp_path / "muninn.log"
    log.write_text(CLEAN_LOG, encoding="utf-8")
    assert check_muninn_log.main([str(log), "--config", str(REPO_ROOT / "muninn.yml")]) == 0


def test_crashed_scanner_with_zero_findings_fails(tmp_path):
    crashed = CLEAN_LOG.replace(
        "muninn: skillspector: 3 finding(s)",
        "muninn: skillspector: exit status 2",
    )
    log = tmp_path / "muninn.log"
    log.write_text(crashed, encoding="utf-8")
    assert check_muninn_log.main([str(log), "--config", str(REPO_ROOT / "muninn.yml")]) == 1


def test_crashed_scanner_with_partial_findings_still_fails():
    partial = CLEAN_LOG.replace(
        "muninn: checkov: 7 finding(s)",
        "muninn: checkov: signal: killed\nmuninn: checkov: 2 finding(s)",
    )
    expected = check_muninn_log.parse_enabled_scanners((REPO_ROOT / "muninn.yml").read_text(encoding="utf-8"))
    problems = check_muninn_log.check_log(partial, expected)
    assert any("checkov" in p and "signal: killed" in p for p in problems)


def test_missing_scanner_binary_fails():
    missing = CLEAN_LOG.replace(
        "muninn: trivy: 0 finding(s)",
        "muninn: trivy not found, skipping",
    )
    expected = check_muninn_log.parse_enabled_scanners((REPO_ROOT / "muninn.yml").read_text(encoding="utf-8"))
    problems = check_muninn_log.check_log(missing, expected)
    assert any("trivy" in p and "not found" in p for p in problems)


def test_silently_omitted_scanner_fails():
    omitted = CLEAN_LOG.replace("muninn: semgrep: 0 finding(s)\n", "")
    expected = check_muninn_log.parse_enabled_scanners((REPO_ROOT / "muninn.yml").read_text(encoding="utf-8"))
    problems = check_muninn_log.check_log(omitted, expected)
    assert any("semgrep" in p and "did not report completion" in p for p in problems)


def test_every_workflow_declares_top_level_permissions():
    """#12074: default GITHUB_TOKEN permission is `read`; every workflow must state its own top-level permissions."""
    yaml = pytest.importorskip("yaml")
    workflows_dir = REPO_ROOT / ".github" / "workflows"
    missing: list[str] = []
    for wf in sorted(workflows_dir.glob("*.yml")):
        doc = yaml.safe_load(wf.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or "permissions" not in doc:
            missing.append(wf.name)
    assert not missing, f"Workflows missing top-level `permissions:`: {missing}"
