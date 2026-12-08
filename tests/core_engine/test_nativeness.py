"""Tests for nativeness conformance scoring (#3123)."""

from __future__ import annotations

import math
import sqlite3

import pytest

from gitgalaxy.metrics import archetype_parity, nativeness
from gitgalaxy.standards import analysis_lens


def _synthetic_baseline() -> dict:
    return {
        "profile": "java-spring-boot",
        "language": "java",
        "brain_fingerprint": archetype_parity.brain_fingerprint(analysis_lens.FILE_ARCHETYPE_BRAIN),
        "repo_archetype": None,
        "distribution": {
            "Encapsulated Accessors Files": 0.30,
            "Generic / Templated Code Files": 0.20,
            "State Mutators Files": 0.15,
            "Parameter Forwarders Files": 0.15,
            "Large Core Modules (3)": 0.10,
            "Interface Declarations Files": 0.05,
            "Callbacks & Closures Files": 0.05,
        },
    }


def test_distance_metrics_bounds_and_identities():
    p = {"a": 0.6, "b": 0.4}
    q = {"c": 1.0}
    assert nativeness.jensen_shannon_distance(p, p) == pytest.approx(0.0, abs=1e-12)
    assert nativeness.jensen_shannon_distance(p, q) == pytest.approx(1.0, abs=1e-12)
    assert nativeness.jensen_shannon_distance(p, q) == pytest.approx(
        nativeness.jensen_shannon_distance(q, p), abs=1e-12
    )
    assert nativeness.total_variation_distance(p, p) == pytest.approx(0.0, abs=1e-12)
    assert nativeness.total_variation_distance(p, q) == pytest.approx(1.0, abs=1e-12)
    assert nativeness.cosine_similarity(p, p) == pytest.approx(1.0, abs=1e-12)
    assert nativeness.cosine_similarity(p, q) == pytest.approx(0.0, abs=1e-12)


def test_committed_baseline_matches_shipped_file_brain():
    data = nativeness.load_baselines()
    assert data["schema"] == 1
    ref = nativeness.get_baseline("java-spring-boot")
    assert ref["language"] == "java"
    assert ref["provenance"]["file_count"] > 100
    assert ref["provenance"]["commit"]
    assert ref["brain_fingerprint"] == archetype_parity.brain_fingerprint(analysis_lens.FILE_ARCHETYPE_BRAIN)

    dist = ref["distribution"]
    assert math.isclose(sum(dist.values()), 1.0, abs_tol=1e-3)
    brain_centroids = set(analysis_lens.FILE_ARCHETYPE_BRAIN["centroids"])
    assert set(dist) <= brain_centroids


def test_score_files_conformant_native_java():
    ref = _synthetic_baseline()
    files = (
        [
            {
                "path": f"Acc{i}.java",
                "lang_id": "java",
                "telemetry": {"composition_file_archetype": "Encapsulated Accessors Files"},
            }
            for i in range(6)
        ]
        + [
            {
                "path": f"Gen{i}.java",
                "lang_id": "java",
                "telemetry": {"composition_file_archetype": "Generic / Templated Code Files"},
            }
            for i in range(4)
        ]
        + [
            {
                "path": f"Mut{i}.java",
                "lang_id": "java",
                "telemetry": {"composition_file_archetype": "State Mutators Files"},
            }
            for i in range(3)
        ]
        + [
            {
                "path": f"Fwd{i}.java",
                "lang_id": "java",
                "telemetry": {"composition_file_archetype": "Parameter Forwarders Files"},
            }
            for i in range(3)
        ]
        + [
            {
                "path": f"Core{i}.java",
                "lang_id": "java",
                "telemetry": {"composition_file_archetype": "Large Core Modules (3)"},
            }
            for i in range(2)
        ]
        + [
            {
                "path": "Iface.java",
                "lang_id": "java",
                "telemetry": {"composition_file_archetype": "Interface Declarations Files"},
            }
        ]
        + [
            {
                "path": "Cb.java",
                "lang_id": "java",
                "telemetry": {"composition_file_archetype": "Callbacks & Closures Files"},
            }
        ]
        + [
            {
                "path": "README.md",
                "lang_id": "markdown",
                "telemetry": {"composition_file_archetype": "Declarative / Non-Code"},
            }
        ]
    )
    res = nativeness.score_files(files, baseline=ref)
    assert res.file_count == 20
    assert res.nativeness_score == pytest.approx(1.0, abs=1e-4)
    assert res.verdict_tier == "CONFORMANT"
    assert res.offender_count == 0
    assert not res.low_sample
    assert not res.warnings
    assert "CONFORMANT" in res.verdict_line


def test_score_files_flags_cobol_shaped_java_offenders():
    ref = _synthetic_baseline()
    files = [
        {
            "path": f"Proc{i}.java",
            "lang_id": "java",
            "telemetry": {"composition_file_archetype": "Large Core Modules", "composition_file_z": float(i)},
        }
        for i in range(8)
    ] + [
        {
            "path": f"Work{i}.java",
            "lang_id": "java",
            "telemetry": {
                "composition_file_archetype": "Many-Argument Workhorses Files",
                "composition_file_z": 1.5,
            },
        }
        for i in range(2)
    ]
    res = nativeness.score_files(files, baseline=ref)
    assert res.file_count == 10
    assert res.verdict_tier == "NON-NATIVE"
    assert res.nativeness_score == pytest.approx(0.0, abs=1e-4)
    assert res.offender_count == 10
    assert res.offenders[0].archetype == "Large Core Modules"
    assert res.offenders[0].path == "Proc7.java"  # highest z_score within top excess bucket
    assert "NON-NATIVE" in res.verdict_line
    report = nativeness.format_report(res)
    assert "Top offender files" in report and "Large Core Modules" in report


def test_score_files_handles_empty_and_low_sample():
    ref = _synthetic_baseline()
    empty = nativeness.score_files([], baseline=ref)
    assert empty.verdict_tier == "NO_DATA"
    assert empty.low_sample

    small = nativeness.score_files(
        [
            {
                "path": "Only.java",
                "lang_id": "java",
                "telemetry": {"composition_file_archetype": "Encapsulated Accessors Files"},
            }
        ],
        baseline=ref,
        min_files=5,
    )
    assert small.low_sample
    assert "low sample" in small.verdict_line


def test_score_db_round_trip(tmp_path):
    db = tmp_path / "sample_galaxy_master.db"
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE file_data ("
        "id INTEGER PRIMARY KEY, file_path TEXT, language TEXT, composition_file_archetype TEXT)"
    )
    rows = [
        ("src/main/java/A.java", "java", "Large Core Modules"),
        ("src/main/java/B.java", "java", "Large Core Modules"),
        ("src/main/java/C.java", "java", "Large Core Modules"),
        ("src/main/java/D.java", "java", "Large Core Modules"),
        ("src/main/java/E.java", "java", "Large Core Modules"),
        ("src/test/java/T.java", "java", "Tests & Verification Files"),
        ("README.md", "markdown", "Data / Markup / Trivial"),
    ]
    conn.executemany(
        "INSERT INTO file_data (file_path, language, composition_file_archetype) VALUES (?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()

    res = nativeness.score_db(db, path_contains="src/main/java/")
    assert res.file_count == 5
    assert res.verdict_tier == "NON-NATIVE"
    assert res.offender_count == 5
    payload = res.to_dict()
    assert payload["verdict_tier"] == "NON-NATIVE"
    assert len(payload["offenders"]) == 5


def test_unknown_profile_raises_key_error():
    with pytest.raises(KeyError, match="Unknown nativeness baseline profile"):
        nativeness.get_baseline("does-not-exist")
