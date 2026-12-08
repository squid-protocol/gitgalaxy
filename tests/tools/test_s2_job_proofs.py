"""#8888: tests for tests/tools/s2_job_proofs.py (S2 chain-proven job proof aggregation and fixture loading)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import s2_job_proofs as s2  # noqa: E402


def test_discover_job_cases_finds_committed_carddemo_jobs():
    cases = s2.discover_job_cases()
    names = {c["case"] for c in cases}
    assert "carddemo-job-tranrept" in names
    assert "carddemo-nightly" in names
    nightly = next(c for c in cases if c["case"] == "carddemo-nightly")
    assert nightly["corpus"] == "aws-mainframe-modernization-carddemo"
    assert {"POSTTRAN", "INTCALC", "TRANBKP", "TRANIDX", "COMBTRAN", "CREASTMT"} <= set(nightly["declared_jobs"])


def test_proven_jobs_filters_failing_cases_and_synthetic_variant_names():
    results = [
        {"case": "carddemo-nightly", "corpus": "carddemo", "declared_jobs": ["POSTTRAN", "INTCALC"], "passed": True},
        {"case": "carddemo-job-forged", "corpus": "carddemo", "declared_jobs": ["CREASTMT-FORGED"], "passed": True},
        {"case": "carddemo-failing", "corpus": "carddemo", "declared_jobs": ["TRANREPT"], "passed": False},
    ]
    census = {"carddemo": {"POSTTRAN", "INTCALC", "TRANREPT", "CREASTMT"}}
    proven = s2.proven_jobs_by_estate(results, census)
    assert proven == {"carddemo": ["INTCALC", "POSTTRAN"]}


def test_load_reads_fixture_and_returns_empty_when_missing(tmp_path):
    assert s2.load(tmp_path / "missing.json") == {}
    payload = s2.build_payload(
        [{"case": "c1", "corpus": "est", "declared_jobs": ["J2", "J1", "J1"], "passed": True}],
        census_by_estate={"est": {"J1", "J2"}},
        commit="abc123456",
    )
    out = tmp_path / "s2.json"
    out.write_text(json.dumps(payload), encoding="utf-8")
    assert s2.load(out) == {"est": ["J1", "J2"]}
