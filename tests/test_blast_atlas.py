# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Unit tests for `gitgalaxy similar` (.npz sidecar atlas builder, L1 twin radar, outlier triage)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from gitgalaxy.cli import main as cli_main
from gitgalaxy.tools.sensors import blast_atlas
from gitgalaxy.tools.sensors.blast_atlas import (
    IDX,
    SIGNAL_COLS,
    AtlasPolicy,
    build_atlas_from_db,
    classify_mutation_operators,
    load_atlas,
    query_outliers,
    query_twins,
)


def _create_scan_db(db_path: Path, rows: list[dict[str, object]]) -> None:
    """Create a minimal GitGalaxy-compatible SQLite DB with file_data & function_data."""
    conn = sqlite3.connect(db_path)
    sig_ddl = ", ".join(f"{c} INTEGER DEFAULT 0" for c in SIGNAL_COLS)
    conn.executescript(
        f"""
        CREATE TABLE file_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            repo_name TEXT,
            file_path TEXT,
            language TEXT
        );
        CREATE TABLE function_data (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_id INTEGER,
            func_name TEXT,
            loc INTEGER,
            {sig_ddl}
        );
        """
    )
    for row in rows:
        cur = conn.execute(
            "INSERT INTO file_data (repo_name, file_path, language) VALUES (?, ?, ?)",
            (row["repo"], row["path"], row["lang"]),
        )
        file_id = cur.lastrowid
        sigs: dict[str, int] = row.get("sigs", {})  # type: ignore[assignment]
        cols = ["file_id", "func_name", "loc", *sigs.keys()]
        vals = [file_id, row["func"], row["loc"], *sigs.values()]
        placeholders = ", ".join("?" for _ in cols)
        conn.execute(f"INSERT INTO function_data ({', '.join(cols)}) VALUES ({placeholders})", vals)
    conn.commit()
    conn.close()


def _rich_sigs(**overrides: int) -> dict[str, int]:
    base = {
        "struct_branch": 10,
        "struct_short_circuit": 4,
        "state_flux": 8,
        "arch_io": 3,
        "arch_api": 4,
        "def_doc": 2,
        "struct_var_decl": 6,
        "arch_serialization": 2,
    }
    base.update(overrides)
    return base


def test_build_atlas_outliers_curation_gates_and_roundtrip(tmp_path: Path) -> None:
    db = tmp_path / "corpus.db"
    rows = [
        # Valid function
        {
            "repo": "repoA",
            "path": "src/parser.py",
            "lang": "python",
            "func": "parse_packet",
            "loc": 60,
            "sigs": _rich_sigs(def_safety=2),
        },
        # Exact clone in another repo -> should be deduped in outliers preset
        {
            "repo": "repoB",
            "path": "src/parser.py",
            "lang": "python",
            "func": "parse_packet",
            "loc": 60,
            "sigs": _rich_sigs(def_safety=2),
        },
        # Test path -> excluded
        {
            "repo": "repoA",
            "path": "tests/test_parser.py",
            "lang": "python",
            "func": "test_parse",
            "loc": 60,
            "sigs": _rich_sigs(),
        },
        # Vendor path -> excluded in outliers preset
        {
            "repo": "repoA",
            "path": "vendor/lib/util.py",
            "lang": "python",
            "func": "vendor_util",
            "loc": 60,
            "sigs": _rich_sigs(arch_crypto=1),
        },
        # Generated path -> excluded
        {
            "repo": "repoA",
            "path": "src/proto_pb2.py",
            "lang": "python",
            "func": "gen_msg",
            "loc": 60,
            "sigs": _rich_sigs(arch_ipc=1),
        },
        # Sparse function (nz < 5) -> excluded
        {
            "repo": "repoA",
            "path": "src/tiny.py",
            "lang": "python",
            "func": "tiny_fn",
            "loc": 40,
            "sigs": {"struct_branch": 2, "state_flux": 1},
        },
        # Repo cap test: 3 extra distinct funcs in repoC capped at 2
        {
            "repo": "repoC",
            "path": "src/a.py",
            "lang": "python",
            "func": "alpha_worker",
            "loc": 55,
            "sigs": _rich_sigs(def_cleanup=1),
        },
        {
            "repo": "repoC",
            "path": "src/b.py",
            "lang": "python",
            "func": "beta_worker",
            "loc": 58,
            "sigs": _rich_sigs(def_cleanup=2),
        },
        {
            "repo": "repoC",
            "path": "src/c.py",
            "lang": "python",
            "func": "gamma_worker",
            "loc": 62,
            "sigs": _rich_sigs(def_cleanup=3),
        },
    ]
    _create_scan_db(db, rows)

    out_npz = tmp_path / "outliers.npz"
    pol = AtlasPolicy(preset="outliers", max_per_repo=2, seed=7)
    stats = build_atlas_from_db(db, out_npz, policy=pol)

    assert stats.dropped_test == 1
    assert stats.dropped_vendor == 1
    assert stats.dropped_generated == 1
    assert stats.dropped_sparse == 1
    assert stats.dropped_exact_clone == 1
    assert stats.repos_capped == 1
    assert stats.rows_kept == 3  # 1 from repoA + 2 capped from repoC

    atlas = load_atlas(out_npz)
    assert len(atlas.vecs) == 3
    assert atlas.policy["preset"] == "outliers"
    assert set(atlas.fam) == {"python"}


def test_twins_preset_keeps_vendor_and_mutation_operators(tmp_path: Path) -> None:
    corpus_db = tmp_path / "corpus.db"
    target_db = tmp_path / "target.db"

    # Atlas contains a vendored hardened copy (+def_sync_locks) and a leak-cured copy (+def_cleanup, same branch)
    _create_scan_db(
        corpus_db,
        [
            {
                "repo": "upstream-lib",
                "path": "vendor/cjson/parse.c",
                "lang": "c",
                "func": "parse_value",
                "loc": 80,
                "sigs": _rich_sigs(def_sync_locks=1, def_cleanup=1, state_fragile_debt=1),
            }
        ],
    )
    _create_scan_db(
        target_db,
        [
            {
                "repo": "my-app",
                "path": "src/cjson_copy.c",
                "lang": "c",
                "func": "parse_value",
                "loc": 78,
                "sigs": _rich_sigs(),  # missing def_sync_locks, def_cleanup, state_fragile_debt
            }
        ],
    )

    twins_npz = tmp_path / "twins.npz"
    stats = build_atlas_from_db(corpus_db, twins_npz, preset="twins")
    assert stats.dropped_vendor == 0
    assert stats.rows_kept == 1

    atlas = load_atlas(twins_npz)
    hits = query_twins(atlas, target_db, max_l1=2.5, min_nz=8, mutation_op="lock-gain")
    assert len(hits) == 1
    hit = hits[0]
    assert hit.atlas_repo == "upstream-lib"
    assert "lock-gain" in hit.matched_operators
    assert "leak-cure" in hit.matched_operators
    assert "warning-fossil" in hit.matched_operators
    assert "defense-gain" in hit.matched_operators
    assert hit.defense_deltas["def_sync_locks"] == 1


def test_classify_branch_bitwise_swap() -> None:
    t = [0] * len(SIGNAL_COLS)
    a = [0] * len(SIGNAL_COLS)
    t[IDX["struct_branch"]] = 6
    a[IDX["struct_branch"]] = 4
    a[IDX["bitwise_ops"]] = 3
    ops = classify_mutation_operators(t, a)
    assert "branch-bitwise" in ops


def test_stdlib_npz_roundtrip_without_numpy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(blast_atlas, "_try_import_numpy", lambda: None)
    corpus_db = tmp_path / "corpus.db"
    target_db = tmp_path / "target.db"
    atlas_npz = tmp_path / "stdlib_atlas.npz"
    _create_scan_db(
        corpus_db,
        [
            {
                "repo": "libZ",
                "path": "src/z.c",
                "lang": "c",
                "func": "inflate_block",
                "loc": 64,
                "sigs": _rich_sigs(def_safety=3),
            }
        ],
    )
    _create_scan_db(
        target_db,
        [
            {
                "repo": "appQ",
                "path": "src/z.c",
                "lang": "c",
                "func": "inflate_block",
                "loc": 64,
                "sigs": _rich_sigs(def_safety=3),
            }
        ],
    )
    stats = build_atlas_from_db(corpus_db, atlas_npz, preset="twins")
    assert stats.rows_kept == 1
    atlas = load_atlas(atlas_npz)
    assert atlas._np_vecs is None
    hits = query_twins(atlas, target_db, max_l1=0.1, min_nz=8)
    assert len(hits) == 1
    assert hits[0].l1_distance == 0.0
    assert hits[0].atlas_repo == "libZ"


def test_query_outliers_reports_peer_rate_baseline_and_blueprint(tmp_path: Path) -> None:
    corpus_db = tmp_path / "corpus.db"
    target_db = tmp_path / "target.db"

    # 10 hardened peers with def_cleanup=2 and matching structure, plus
    # 10 different-skeleton functions without def_cleanup so background rate is 50% (lift = 2.0x)
    corpus_rows: list[dict[str, object]] = [
        {
            "repo": f"peer_repo_{i}",
            "path": f"src/handler_{i}.py",
            "lang": "python",
            "func": f"handle_stream_{i}",
            "loc": 70 + i,
            "sigs": _rich_sigs(struct_branch=12, arch_io=5, def_cleanup=2),
        }
        for i in range(10)
    ] + [
        {
            "repo": f"other_repo_{i}",
            "path": f"src/math_{i}.py",
            "lang": "python",
            "func": f"compute_matrix_{i}",
            "loc": 70 + i,
            "sigs": _rich_sigs(struct_branch=12, arch_io=0, arch_scientific=15, vectorized_math=8),
        }
        for i in range(10)
    ]
    _create_scan_db(corpus_db, corpus_rows)
    _create_scan_db(
        target_db,
        [
            {
                "repo": "target_app",
                "path": "src/unhardened.py",
                "lang": "python",
                "func": "stream_without_cleanup",
                "loc": 74,
                "sigs": _rich_sigs(struct_branch=12, arch_io=5, def_cleanup=0),
            }
        ],
    )

    atlas_npz = tmp_path / "outliers.npz"
    build_atlas_from_db(corpus_db, atlas_npz, preset="outliers")
    atlas = load_atlas(atlas_npz)

    alerts = query_outliers(atlas, target_db, min_loc=50, min_branches=8, min_peer_rate=0.80, k_peers=10)
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.missing_axis == "def_cleanup"
    assert alert.peer_adoption_pct == pytest.approx(100.0)
    assert alert.lang_loc_baseline_pct == pytest.approx(50.0)
    assert alert.lift_over_lang_loc == pytest.approx(2.0)
    assert alert.blueprint_repo.startswith("peer_repo_")


def test_cli_blast_end_to_end_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    corpus_db = tmp_path / "corpus.db"
    target_db = tmp_path / "target.db"
    atlas_npz = tmp_path / "atlas.npz"
    _create_scan_db(
        corpus_db,
        [
            {
                "repo": "libX",
                "path": "src/a.c",
                "lang": "c",
                "func": "decode_frame",
                "loc": 50,
                "sigs": _rich_sigs(def_safety=2),
            }
        ],
    )
    _create_scan_db(
        target_db,
        [
            {
                "repo": "appY",
                "path": "src/a.c",
                "lang": "c",
                "func": "decode_frame",
                "loc": 50,
                "sigs": _rich_sigs(def_safety=2),
            }
        ],
    )

    assert cli_main(["similar", "build", str(corpus_db), "--out", str(atlas_npz), "--preset", "twins", "--json"]) == 0
    build_out = json.loads(capsys.readouterr().out)
    assert build_out["rows_kept"] == 1

    assert cli_main(["similar", "twins", str(target_db), "--atlas", str(atlas_npz), "--max-l1", "0.5", "--json"]) == 0
    twins_out = json.loads(capsys.readouterr().out)
    assert len(twins_out) == 1
    assert twins_out[0]["l1_distance"] == 0.0
    assert twins_out[0]["atlas_repo"] == "libX"
