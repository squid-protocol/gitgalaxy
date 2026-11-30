"""#8430: the XGBoost malware classifier is removed; no shipped CI surface may still name it or gate on it."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SURFACE = [
    "action.yml",
    "azure-pipelines.yml",
    "bitbucket-pipelines.yml",
    ".github/workflows/gitgalaxy.yml",
    "templates/scan.yml",
    "templates/gitlab/scan.yml",
    "templates/azure/azure-pipelines.yml",
    "templates/bitbucket/bitbucket-pipelines.yml",
    "templates/github/gitgalaxy-pipeline.yml",
]
GONE = ("fail-on-malware", "ML Malware Gate", "ML Threat Inference", "xgboost")


@pytest.mark.parametrize("rel", SURFACE)
def test_shipped_surface_has_no_removed_classifier_claim(rel):
    text = (ROOT / rel).read_text(encoding="utf-8").lower()
    found = [g for g in GONE if g.lower() in text]
    assert not found, f"{rel} still mentions the removed classifier: {found}"


# The published site (docs/wiki is mkdocs' docs_dir) is shipped surface too: 106 agents pages still said the XGBoost
# audits "flagged 0 malicious artifacts" two weeks after the removal. Only the two pages that explain the removal may
# name the classifier, and no page may report a malware count.
WIKI = ROOT / "docs" / "wiki"
EXPLAINS_REMOVAL = {"02-20-security-auditor.md", "04-00-security_landscape.md"}
CLAIMS = ("malicious artifacts", "ai threats & malware:** **")


def test_the_published_site_reports_no_malware_result():
    bad = []
    for page in sorted(WIKI.rglob("*.md")):
        text = page.read_text(encoding="utf-8").lower()
        if page.name not in EXPLAINS_REMOVAL and "xgboost" in text:
            bad.append(f"{page.relative_to(ROOT)}: names xgboost")
        bad += [f"{page.relative_to(ROOT)}: {c!r}" for c in CLAIMS if c in text]
    assert not bad, "pages still report a result from the removed classifier:\n" + "\n".join(bad[:20])
