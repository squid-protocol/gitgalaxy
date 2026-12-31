"""The clock card and the time-blindness grade stay out of the reports until they pass the separation test (#11526)."""

import re
from pathlib import Path

import pytest

from gitgalaxy.core import clock_card


def _scan_reports(tmp_path: Path, monkeypatch) -> dict[str, str]:
    monkeypatch.setenv("GITGALAXY_DISABLE_GIT_HISTORY", "1")
    monkeypatch.setenv("GALAXYSCOPE_MAX_WORKERS", "1")
    repo = tmp_path / "sample"
    repo.mkdir()
    (repo / "client.py").write_text(
        "import requests\n\n\ndef fetch(url):\n    return requests.get(url)\n", encoding="utf-8"
    )
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.chdir(out)

    from gitgalaxy.galaxyscope import Orchestrator
    from gitgalaxy.standards.config_resolver import resolve_config
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    resolved = resolve_config()
    cfg = {
        "LANGUAGE_DEFINITIONS": LANGUAGE_DEFINITIONS,
        "APERTURE_CONFIG": resolved.APERTURE_CONFIG,
        "PRIORITY_WHITELIST": resolved.PRIORITY_WHITELIST,
        "GUIDESTAR_CONFIG": resolved.GUIDESTAR_CONFIG,
        "WORKERS": 1,
    }
    Orchestrator(str(repo), cfg).execute_pipeline(output_file=str(out / "galaxy.json"))
    return {
        kind: "\n".join(p.read_text(encoding="utf-8") for p in out.rglob(pattern))
        for kind, pattern in (("audit", "*_audit.json"), ("brief", "*_llm.md"))
    }


_VERDICT = re.compile(r"clock[ _]card|time[- _]blind|scarcity[ _]bound|dispatch[ _]role", re.IGNORECASE)


def test_what_failed_the_test_is_hidden_by_default(tmp_path, monkeypatch):
    reports = _scan_reports(tmp_path, monkeypatch)
    assert all(reports.values()), "a report was not written"
    assert {kind: _VERDICT.findall(text) for kind, text in reports.items()} == {"audit": [], "brief": []}


@pytest.mark.parametrize("grade", [False, True])
def test_each_switch_brings_back_its_own_verdict(tmp_path, monkeypatch, grade):
    monkeypatch.setattr(clock_card, "SHOW_CLOCK_CARD", True)
    monkeypatch.setattr(clock_card, "SHOW_TIME_BLINDNESS_GRADE", grade)
    reports = _scan_reports(tmp_path, monkeypatch)
    audit = reports["audit"]
    assert ("**Time-Blindness Grade**" in reports["brief"]) is grade
    assert '"Clock Card"' in audit
    assert ('"Time-Blindness Grade"' in audit) is grade
