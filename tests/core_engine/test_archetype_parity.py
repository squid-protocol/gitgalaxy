# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""
Algorithmic parity + provenance gate for the composition archetype brains
(#3124 provenance, #3125 parity).

These tests fail a build if a committed brain drifts from the engine that
consumes it -- the class of bug that shipped in v2.8.0 (engine/model/trainer in
three feature spaces -> Unclassified flood). They validate the shipped brains,
not a live retrain: cheap, deterministic, no corpus required.
"""

import json
import logging

import pytest

from gitgalaxy.metrics import archetype_classifier as ac
from gitgalaxy.metrics import archetype_parity as ap
from gitgalaxy.standards import analysis_lens

# Pinned feature-contract shas: the exact feature space the engine at THIS commit
# was written against. A refrozen brain that changes the contract (feature names,
# order, weights, k, ...) changes these, and this test fails -- forcing the
# refreeze to be paired with a deliberate engine update rather than silently
# reinterpreting every classification (#3125, mechanism e). Never update these
# blindly to make the test pass.
EXPECTED_CONTRACT_SHA = {
    # Both contracts changed by the v2.13.0-corpus named-tower refreeze (#4111):
    # retrained on the 766-repo v2.13.0-cf75554968ac scan. The file brain's
    # inputs are the 14 named function archetypes (adds "Test Methods" and
    # "Branch-Dense Kernels"; cluster 11 renamed "Annotated / Decorated
    # Methods"), and the repo brain's c_<file-archetype> features follow the 15
    # retrained file composition archetypes. Engine review: check_archetype_tower
    # chains every level; parity scan has no dimension mismatch.
    "file": "e7dcd51b8c70252b",
    "repo": "a2fda3572185679a",
}

REQUIRED_PROVENANCE_KEYS = {
    "corpus",
    "corpus_sha256",
    "trainer_commit",
    "trainer_version",
    "engine_commit",
    "trained_at",
    "k",
    "feature_contract",
    "feature_contract_sha",
}

BRAINS = [
    ("file", analysis_lens.FILE_ARCHETYPE_BRAIN),
    ("repo", analysis_lens.REPO_ARCHETYPE_BRAIN),
]


@pytest.mark.parametrize("level,brain", BRAINS)
def test_brain_loads(level, brain):
    assert brain, f"{level} composition brain failed to load from archetype_brains/"


# ------------------------------------------------------------------ provenance (#3124)
@pytest.mark.parametrize("level,brain", BRAINS)
def test_provenance_present_and_nonempty(level, brain):
    prov = brain.get("provenance")
    assert prov, f"{level} brain ships with no provenance block (#3124)"
    missing = REQUIRED_PROVENANCE_KEYS - set(prov)
    assert not missing, f"{level} provenance missing required keys: {sorted(missing)}"
    # The parity-critical fields must be real, even on a backfilled brain.
    assert prov["feature_contract_sha"], f"{level} provenance has empty feature_contract_sha"
    assert prov["engine_commit"], f"{level} provenance has empty engine_commit"
    assert prov["trainer_version"], f"{level} provenance has empty trainer_version"


# ------------------------------------------------------------------ parity gate (#3125)
@pytest.mark.parametrize("level,brain", BRAINS)
def test_check_brain_clean(level, brain):
    problems = ap.check_brain(brain, level)
    assert problems == [], f"{level} brain fails engine parity: {problems}"


@pytest.mark.parametrize("level,brain", BRAINS)
def test_contract_sha_matches_pinned(level, brain):
    live = ap.feature_contract_sha(brain, level)
    assert live == EXPECTED_CONTRACT_SHA[level], (
        f"{level} feature contract changed (live {live} != pinned {EXPECTED_CONTRACT_SHA[level]}). "
        "If a refreeze intentionally changed the feature space, pair it with an engine review and "
        "update EXPECTED_CONTRACT_SHA deliberately."
    )
    # The trainer-baked sha must agree with the engine's live recomputation.
    assert brain["provenance"]["feature_contract_sha"] == live, (
        f"{level} brain's baked provenance sha disagrees with its live feature fields -- "
        "the brain was edited after freezing"
    )


def test_engine_aux_matches_shipped_file_brain():
    """The engine's declared computable aux set must equal the shipped file brain's
    aux_features -- otherwise the engine either can't score a declared feature or
    silently drops one it computes."""
    assert tuple(analysis_lens.FILE_ARCHETYPE_BRAIN["aux_features"]) == ap.ENGINE_FILE_AUX_FEATURES


# ------------------------------------------------------------------ runtime guards
def _synthetic_code_file():
    """A minimal file payload that clears classify_file's non-code gate."""
    return {
        "lang_id": "python",
        "coding_loc": 500,
        "doc_loc": 10,
        "functions": [{}] * 5,
        "classes": [{}],
        "raw_imports": ["os"],
        "telemetry": {
            "function_archetype_mix": {"Compute Cores": 3, "Defensive Guards": 1},
            "encapsulation_ratio": 0.5,
            "control_flow_ratio": 0.3,
            "network_metrics": {"pagerank_score": 0.1, "normalized_blast_radius": 0.2},
        },
    }


def test_unknown_aux_feature_degrades_not_crashes(monkeypatch, caplog):
    """A brain declaring an aux feature the engine can't compute must be withheld
    with a named warning -- never a KeyError crash mid-scan, never a silent 0.0
    column. Since #4100 the level is structurally INVALID, so its label is the
    explicit WITHHELD_LABEL rather than a bare None."""
    b = json.loads(json.dumps(analysis_lens.FILE_ARCHETYPE_BRAIN))  # deep copy
    b["aux_features"] = list(b["aux_features"]) + ["nonexistent_feature_xyz"]
    monkeypatch.setattr(analysis_lens, "FILE_ARCHETYPE_BRAIN", b)
    ac._logged_parity_warnings.clear()
    with caplog.at_level(logging.WARNING):
        result = ac.classify_file(_synthetic_code_file())
    assert result == (ap.WITHHELD_LABEL, 0.0)
    assert any("cannot compute" in r.getMessage() for r in caplog.records), (
        "expected a named parity warning naming the uncomputable feature"
    )


def test_classify_file_accumulates_drift():
    drift: dict = {}
    ac.classify_file(_synthetic_code_file(), drift=drift)
    assert drift, "expected the drift accumulator to record aux observations"
    assert set(drift).issubset(set(ap.ENGINE_FILE_AUX_FEATURES))


# ------------------------------------------------------------------ quantile canary (#3125c)
def test_drift_flags_systematic_out_of_range():
    ref = [float(i) for i in range(101)]  # trained range 0..100
    drift: dict = {}
    for _ in range(100):
        ac._record_drift(drift, "log_coding_loc", 500.0, ref)  # every value above max
    diags = ac.quantile_drift_diagnostics(drift)
    assert any("log_coding_loc" in d for d in diags), diags


def test_drift_quiet_when_in_range():
    ref = [float(i) for i in range(101)]
    drift: dict = {}
    for i in range(100):
        ac._record_drift(drift, "x", float(i), ref)
    assert ac.quantile_drift_diagnostics(drift) == []


def test_drift_ignores_small_sample():
    ref = [0.0, 1.0]
    drift: dict = {}
    for _ in range(5):  # below _DRIFT_MIN_SAMPLES
        ac._record_drift(drift, "x", 99.0, ref)
    assert ac.quantile_drift_diagnostics(drift) == []


def test_file_inference_model_vectors_agree_and_dna_resolves():
    """GENERAL_FILE_INFERENCE_MODEL: every vector is as wide as FEATURE_NAMES, and every density has a source (#4111)."""
    m = analysis_lens.GENERAL_FILE_INFERENCE_MODEL
    n = len(m["FEATURE_NAMES"])
    for key in ("FEATURE_WEIGHTS", "SCALER_MEDIANS", "SCALER_IQRS"):
        assert len(m[key]) == n, key
    for name, centroid in m["ARCHETYPES_K18"].items():
        assert len(centroid) == n, name
    for name in m["FEATURE_NAMES"]:
        if name.startswith("log_density_"):
            assert name in m["DNA_SOURCES"], name
    for source in m["DNA_SOURCES"].values():
        assert source in analysis_lens.RECORDING_SCHEMAS["SIGNAL_SCHEMA"], source


def test_feature_flags_signal_is_retired():
    """feature_flags had no detector anywhere; it is gone from the schema, the debt family and the file model (#4111)."""
    m = analysis_lens.GENERAL_FILE_INFERENCE_MODEL
    assert "feature_flags" not in analysis_lens.RECORDING_SCHEMAS["SIGNAL_SCHEMA"]
    assert "feature_flags" not in analysis_lens.SURFACE_FAMILIES["debt"]
    assert "log_density_arch_feature_flags" not in m["FEATURE_NAMES"]
    assert "feature_flags" not in m["DNA_SOURCES"].values()
