# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""`gitgalaxy blast`: local `.npz` sidecar atlas builder and two-mode BLAST queries (#11147).

    gitgalaxy blast build SCAN_DB --out ATLAS.npz [--preset twins|outliers]
    gitgalaxy blast twins TARGET_DB --atlas ATLAS.npz [--max-l1 1.0] [--op any|defense-gain|lock-gain|leak-cure|branch-bitwise|warning-fossil]
    gitgalaxy blast outliers TARGET_DB --atlas ATLAS.npz [--min-loc 50] [--min-branches 8] [--min-peer-rate 0.72]

Two empirically validated operating regimes (see `temporal-crucible`,
`docs/blast_ubc_controls_exploratory.md`):
  1. `twins` — Shared-lineage twin & patch-drift radar using 61-signal `log1p` L1
     distance (`L1 <= 1.0`, `nz >= 8`), plus composable multi-axis mutation operators.
  2. `outliers` — Extreme high-complexity, zero-defense audit triage against a
     deduplicated, repo-capped reference atlas, always reporting the same-language +
     same-LOC background rate alongside structural peer adoption and a concrete
     hardened peer blueprint for human/agent inspection.

Read-only on input scan databases; zero source code is uploaded or required.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import re
import sqlite3
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np

SIGNAL_COLS: tuple[str, ...] = (
    "struct_branch",
    "struct_short_circuit",
    "def_safety",
    "state_safety_neg",
    "state_danger",
    "arch_io",
    "arch_api",
    "state_flux",
    "state_graveyard",
    "def_doc",
    "def_test",
    "arch_concurrency",
    "arch_ui_framework",
    "struct_closures",
    "arch_globals",
    "struct_decorators",
    "struct_generics",
    "struct_comprehensions",
    "arch_scientific",
    "state_heat_triggers",
    "arch_import",
    "def_ownership",
    "state_planned_debt",
    "state_fragile_debt",
    "def_spec_exposure",
    "arch_ssr_boundaries",
    "arch_events",
    "arch_dependency_injection",
    "struct_macros",
    "state_pointers",
    "state_memory_alloc",
    "arch_inline_asm",
    "def_telemetry",
    "state_print_hits",
    "state_cast_hits",
    "state_bailout_hits",
    "state_halt_hits",
    "bitwise_ops",
    "def_sync_locks",
    "def_freeze_hits",
    "def_cleanup",
    "def_encapsulation",
    "def_listeners",
    "def_test_skip",
    "arch_hardware",
    "arch_crypto",
    "def_auth",
    "arch_ipc",
    "arch_serialization",
    "arch_regex",
    "arch_time",
    "llm_api",
    "llm_orchestrator",
    "llm_vector_store",
    "llm_local_compute",
    "ml_traditional",
    "dl_frameworks",
    "lazy_evaluation",
    "vectorized_math",
    "struct_var_decl",
    "arch_sys_config",
)
IDX: dict[str, int] = {col: i for i, col in enumerate(SIGNAL_COLS)}

CURE_AXES: tuple[str, ...] = (
    "def_safety",
    "def_cleanup",
    "def_telemetry",
    "state_bailout_hits",
    "def_sync_locks",
)
CURE_IDX = np.array([IDX[c] for c in CURE_AXES], dtype=np.int32)
_MASKED_EXCLUSIONS = frozenset(CURE_AXES) | {
    "bitwise_ops",
    "def_auth",
    "lazy_evaluation",
    "vectorized_math",
}
MASKED_IDX = np.array([i for i, c in enumerate(SIGNAL_COLS) if c not in _MASKED_EXCLUSIONS], dtype=np.int32)

MUTATION_OPERATORS: tuple[str, ...] = (
    "any",
    "defense-gain",
    "lock-gain",
    "leak-cure",
    "branch-bitwise",
    "warning-fossil",
)

LANG_FAMILY: dict[str, str] = {
    "c": "c_cpp",
    "cpp": "c_cpp",
    "c++": "c_cpp",
    "h": "c_cpp",
    "python": "python",
    "go": "go",
    "javascript": "js_ts",
    "typescript": "js_ts",
    "rust": "rust",
    "csharp": "csharp",
    "java": "java",
    "php": "php",
    "dart": "dart",
    "kotlin": "kotlin",
    "zig": "zig",
    "ruby": "ruby",
    "swift": "swift",
    "cobol": "cobol",
    "fortran": "fortran",
}

_TEST_TOKENS: tuple[str, ...] = (
    "/test/",
    "/tests/",
    "/testing/",
    "/testdata/",
    "/spec/",
    "/fixtures/",
    "/benchmarks/",
    "/examples/",
    "/test_",
    "_test.",
)
_VENDOR_TOKENS: tuple[str, ...] = (
    "/vendor/",
    "/third_party/",
    "/3rdparty/",
    "/extern/",
    "/external/",
    "/deps/",
    "/node_modules/",
    "/submodules/",
)
_GENERATED_TOKENS: tuple[str, ...] = (
    "/generated/",
    "/gen/",
    ".pb.",
    "_pb2.",
    ".generated.",
    "/autogen/",
)


@dataclass(frozen=True)
class AtlasPolicy:
    """Principled curation policy for building a BLAST sidecar atlas."""

    preset: str = "outliers"
    min_loc: int = 25
    min_nz: int = 5
    min_signal_sum: int = 12
    exclude_tests: bool = True
    exclude_vendor: bool = True
    exclude_generated: bool = True
    dedup_exact_clones: bool = True
    max_per_repo: int = 3000
    max_per_lang: int = 0  # 0 = unlimited
    seed: int = 42


def policy_for_preset(preset: str) -> AtlasPolicy:
    """Return the built-in curation policy for `twins` or `outliers`."""
    if preset == "twins":
        return AtlasPolicy(
            preset="twins",
            min_loc=20,
            min_nz=8,
            min_signal_sum=12,
            exclude_tests=True,
            exclude_vendor=False,
            exclude_generated=True,
            dedup_exact_clones=False,
            max_per_repo=0,
            max_per_lang=0,
        )
    if preset == "outliers":
        return AtlasPolicy(preset="outliers")
    raise ValueError(f"Unknown atlas preset: {preset!r} (expected 'twins' or 'outliers')")


@dataclass
class AtlasBuildStats:
    """Summary metrics produced when building an `.npz` sidecar atlas."""

    preset: str
    rows_scanned: int
    rows_kept: int
    repos_kept: int
    dropped_test: int
    dropped_vendor: int
    dropped_generated: int
    dropped_sparse: int
    dropped_exact_clone: int
    repos_capped: int
    language_counts: dict[str, int]
    out_path: str


@dataclass
class BlastAtlas:
    """In-memory compact sidecar atlas loaded from `.npz`."""

    vecs: np.ndarray  # (N, 61) uint16
    fam: np.ndarray  # (N,) unicode str
    loc: np.ndarray  # (N,) uint32
    repo: np.ndarray  # (N,) unicode str
    path: np.ndarray  # (N,) unicode str
    fname: np.ndarray  # (N,) unicode str
    nname: np.ndarray  # (N,) unicode str
    policy: dict[str, Any]


@dataclass
class TwinHit:
    """A shared-lineage twin / patch-drift match found via 61-signal log1p L1."""

    l1_distance: float
    target_repo: str
    target_path: str
    target_func: str
    target_loc: int
    target_nz: int
    atlas_repo: str
    atlas_path: str
    atlas_func: str
    atlas_loc: int
    lang_family: str
    matched_operators: list[str]
    defense_deltas: dict[str, int]


@dataclass
class OutlierHit:
    """An extreme high-complexity, zero-defense triage alert for human/agent review."""

    triage_score: float
    target_repo: str
    target_path: str
    target_func: str
    target_loc: int
    target_branches: int
    lang_family: str
    missing_axis: str
    peer_adoption_pct: float
    lang_loc_baseline_pct: float
    lift_over_lang_loc: float
    blueprint_repo: str
    blueprint_path: str
    blueprint_func: str
    blueprint_loc: int


def normalize_func_name(name: str) -> str:
    if not name:
        return ""
    base = name.split("::")[-1].split(".")[-1].lower()
    return re.sub(r"[^a-z0-9]", "", base)


def normalize_lang_family(lang: str) -> str:
    low = (lang or "").strip().lower()
    return LANG_FAMILY.get(low, low or "unknown")


def is_test_path(fp: str) -> bool:
    low = "/" + fp.replace("\\", "/").lstrip("/").lower()
    return any(tok in low for tok in _TEST_TOKENS)


def is_vendor_path(fp: str) -> bool:
    low = "/" + fp.replace("\\", "/").lstrip("/").lower()
    return any(tok in low for tok in _VENDOR_TOKENS)


def is_generated_path(fp: str) -> bool:
    low = "/" + fp.replace("\\", "/").lstrip("/").lower()
    return any(tok in low for tok in _GENERATED_TOKENS)


def _open_ro_sqlite(db_path: Path) -> sqlite3.Connection:
    if not db_path.is_file():
        raise FileNotFoundError(f"Scan database not found: {db_path}")
    return sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)


def _fetch_function_rows(
    db_path: Path,
    min_loc: int,
) -> list[tuple[str, str, str, str, int, tuple[int, ...]]]:
    """Read (repo, path, lang_family, func_name, loc, vec61) from a GitGalaxy SQLite DB."""
    conn = _open_ro_sqlite(db_path)
    try:
        cols_present = {row[1] for row in conn.execute("PRAGMA table_info(function_data)").fetchall()}
        sig_exprs = [f"COALESCE(fn.{c}, 0)" if c in cols_present else "0" for c in SIGNAL_COLS]
        # SIGNAL_COLS is a static compile-time tuple of schema column identifiers, not user input.
        sql = (
            "SELECT f.repo_name, f.file_path, lower(f.language), fn.func_name, COALESCE(fn.loc, 0), "  # noqa: S608
            + ", ".join(sig_exprs)
            + " FROM function_data fn JOIN file_data f ON fn.file_id = f.id"
            + " WHERE COALESCE(fn.loc, 0) >= ?"
        )
        rows = conn.execute(sql, (min_loc,)).fetchall()
    finally:
        conn.close()

    parsed: list[tuple[str, str, str, str, int, tuple[int, ...]]] = []
    for r in rows:
        vec = tuple(int(x) for x in r[5:])
        parsed.append((str(r[0] or ""), str(r[1] or ""), normalize_lang_family(str(r[2] or "")), str(r[3] or ""), int(r[4] or 0), vec))
    return parsed


def build_atlas_from_db(
    db_path: Path,
    out_npz: Path,
    *,
    preset: str = "outliers",
    policy: AtlasPolicy | None = None,
    exclude_repos: tuple[str, ...] = (),
) -> AtlasBuildStats:
    """Build a curated `.npz` sidecar atlas from a GitGalaxy SQLite database."""
    pol = policy or policy_for_preset(preset)
    excl_lower = {r.lower() for r in exclude_repos}
    raw_rows = _fetch_function_rows(db_path, min_loc=pol.min_loc)

    dropped_test = 0
    dropped_vendor = 0
    dropped_generated = 0
    dropped_sparse = 0
    dropped_exact_clone = 0

    seen_exact: set[tuple[str, str, tuple[int, ...]]] = set()
    by_repo: dict[str, list[tuple[str, str, str, str, str, int, tuple[int, ...]]]] = collections.defaultdict(list)

    for repo, fp, fam, fname, loc, vec in raw_rows:
        if excl_lower and repo.lower() in excl_lower:
            continue
        if pol.exclude_tests and is_test_path(fp):
            dropped_test += 1
            continue
        if pol.exclude_vendor and is_vendor_path(fp):
            dropped_vendor += 1
            continue
        if pol.exclude_generated and is_generated_path(fp):
            dropped_generated += 1
            continue
        nz = sum(1 for x in vec if x > 0)
        if nz < pol.min_nz or sum(vec) < pol.min_signal_sum:
            dropped_sparse += 1
            continue
        nname = normalize_func_name(fname)
        if pol.dedup_exact_clones and len(nname) >= 6:
            key = (fam, nname, vec)
            if key in seen_exact:
                dropped_exact_clone += 1
                continue
            seen_exact.add(key)
        by_repo[repo].append((repo, fp, fam, fname, nname, loc, vec))

    rng = np.random.default_rng(pol.seed)
    kept_records: list[tuple[str, str, str, str, str, int, tuple[int, ...]]] = []
    repos_capped = 0
    for repo in sorted(by_repo):
        recs = by_repo[repo]
        if pol.max_per_repo > 0 and len(recs) > pol.max_per_repo:
            repos_capped += 1
            sel = sorted(rng.choice(len(recs), pol.max_per_repo, replace=False).tolist())
            recs = [recs[i] for i in sel]
        kept_records.extend(recs)

    if pol.max_per_lang > 0:
        by_lang: dict[str, list[tuple[str, str, str, str, str, int, tuple[int, ...]]]] = collections.defaultdict(list)
        for rec in kept_records:
            by_lang[rec[2]].append(rec)
        balanced: list[tuple[str, str, str, str, str, int, tuple[int, ...]]] = []
        for lang in sorted(by_lang):
            lrecs = by_lang[lang]
            if len(lrecs) > pol.max_per_lang:
                sel = sorted(rng.choice(len(lrecs), pol.max_per_lang, replace=False).tolist())
                lrecs = [lrecs[i] for i in sel]
            balanced.extend(lrecs)
        kept_records = balanced

    n_kept = len(kept_records)
    if n_kept > 0:
        vecs_arr = np.array([r[6] for r in kept_records], dtype=np.uint16)
        loc_arr = np.array([r[5] for r in kept_records], dtype=np.uint32)
        repo_arr = np.asarray([r[0] for r in kept_records], dtype=str)
        path_arr = np.asarray([r[1] for r in kept_records], dtype=str)
        fam_arr = np.asarray([r[2] for r in kept_records], dtype=str)
        fname_arr = np.asarray([r[3] for r in kept_records], dtype=str)
        nname_arr = np.asarray([r[4] for r in kept_records], dtype=str)
    else:
        vecs_arr = np.zeros((0, len(SIGNAL_COLS)), dtype=np.uint16)
        loc_arr = np.zeros((0,), dtype=np.uint32)
        repo_arr = np.asarray([], dtype=str)
        path_arr = np.asarray([], dtype=str)
        fam_arr = np.asarray([], dtype=str)
        fname_arr = np.asarray([], dtype=str)
        nname_arr = np.asarray([], dtype=str)

    out_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out_npz,
        vecs=vecs_arr,
        fam=fam_arr,
        loc=loc_arr,
        repo=repo_arr,
        path=path_arr,
        fname=fname_arr,
        nname=nname_arr,
        policy_json=np.asarray(json.dumps(asdict(pol)), dtype=str),
    )

    lang_counts = dict(sorted(collections.Counter(r[2] for r in kept_records).items()))
    repos_kept = len({r[0] for r in kept_records})
    return AtlasBuildStats(
        preset=pol.preset,
        rows_scanned=len(raw_rows),
        rows_kept=n_kept,
        repos_kept=repos_kept,
        dropped_test=dropped_test,
        dropped_vendor=dropped_vendor,
        dropped_generated=dropped_generated,
        dropped_sparse=dropped_sparse,
        dropped_exact_clone=dropped_exact_clone,
        repos_capped=repos_capped,
        language_counts=lang_counts,
        out_path=str(out_npz),
    )


def load_atlas(npz_path: Path) -> BlastAtlas:
    """Load a compact `.npz` sidecar atlas without pickle deserialization."""
    if not npz_path.is_file():
        raise FileNotFoundError(f"Atlas sidecar not found: {npz_path}")
    with np.load(npz_path, allow_pickle=False) as z:
        policy_raw = str(z["policy_json"].item()) if "policy_json" in z.files else "{}"
        return BlastAtlas(
            vecs=z["vecs"].astype(np.uint16, copy=False),
            fam=z["fam"].astype(str, copy=False),
            loc=z["loc"].astype(np.uint32, copy=False),
            repo=z["repo"].astype(str, copy=False),
            path=z["path"].astype(str, copy=False),
            fname=z["fname"].astype(str, copy=False),
            nname=z["nname"].astype(str, copy=False),
            policy=json.loads(policy_raw),
        )


def classify_mutation_operators(target_vec: np.ndarray, atlas_vec: np.ndarray) -> list[str]:
    """Evaluate composable multi-axis mutation operators between target and atlas twin."""
    t = target_vec.astype(np.int32)
    a = atlas_vec.astype(np.int32)
    d = a - t  # positive means atlas twin has MORE of that signal than target
    ops: list[str] = []
    if any(t[IDX[c]] == 0 and a[IDX[c]] > 0 for c in CURE_AXES):
        ops.append("defense-gain")
    if d[IDX["def_sync_locks"]] > 0 or d[IDX["arch_concurrency"]] > 0:
        ops.append("lock-gain")
    if d[IDX["def_cleanup"]] > 0 and d[IDX["struct_branch"]] == 0:
        ops.append("leak-cure")
    if int(d[IDX["struct_branch"]]) * int(d[IDX["bitwise_ops"]]) < 0:
        ops.append("branch-bitwise")
    if d[IDX["state_fragile_debt"]] != 0:
        ops.append("warning-fossil")
    return ops


def query_twins(
    atlas: BlastAtlas,
    target_db: Path,
    *,
    max_l1: float = 1.0,
    min_nz: int = 8,
    min_loc: int = 20,
    mutation_op: str = "any",
    exclude_same_repo: bool = True,
    top: int = 25,
) -> list[TwinHit]:
    """Mode A: Shared-lineage twin & patch-drift radar using 61-signal log1p L1."""
    if mutation_op not in MUTATION_OPERATORS:
        raise ValueError(f"Unknown mutation operator: {mutation_op!r} (expected one of {MUTATION_OPERATORS})")
    if len(atlas.vecs) == 0:
        return []

    target_rows = _fetch_function_rows(target_db, min_loc=min_loc)
    atlas_l1 = np.log1p(atlas.vecs.astype(np.float32))
    fam_indices: dict[str, np.ndarray] = {}
    for f in np.unique(atlas.fam):
        fam_indices[str(f)] = np.where(atlas.fam == f)[0]

    hits: list[TwinHit] = []
    for trepo, tpath, tfam, tname, tloc, tvec_tuple in target_rows:
        if is_test_path(tpath):
            continue
        tvec = np.array(tvec_tuple, dtype=np.uint16)
        tnz = int(np.sum(tvec > 0))
        if tnz < min_nz:
            continue
        f_idx = fam_indices.get(tfam)
        if f_idx is None or len(f_idx) == 0:
            continue

        ql1 = np.log1p(tvec.astype(np.float32))
        dists = np.abs(atlas_l1[f_idx] - ql1).sum(axis=1)
        cand_local = np.where(dists <= max_l1)[0]
        if len(cand_local) == 0:
            continue
        cand_local = cand_local[np.argsort(dists[cand_local])]

        for loc_pos in cand_local:
            ai = int(f_idx[loc_pos])
            if exclude_same_repo and str(atlas.repo[ai]).lower() == trepo.lower():
                continue
            ops = classify_mutation_operators(tvec, atlas.vecs[ai])
            if mutation_op != "any" and mutation_op not in ops:
                continue
            deltas = {
                c: int(atlas.vecs[ai, IDX[c]]) - int(tvec[IDX[c]])
                for c in CURE_AXES
                if int(atlas.vecs[ai, IDX[c]]) != int(tvec[IDX[c]])
            }
            hits.append(
                TwinHit(
                    l1_distance=round(float(dists[loc_pos]), 4),
                    target_repo=trepo,
                    target_path=tpath,
                    target_func=tname,
                    target_loc=tloc,
                    target_nz=tnz,
                    atlas_repo=str(atlas.repo[ai]),
                    atlas_path=str(atlas.path[ai]),
                    atlas_func=str(atlas.fname[ai]),
                    atlas_loc=int(atlas.loc[ai]),
                    lang_family=tfam,
                    matched_operators=ops,
                    defense_deltas=deltas,
                )
            )
            break

    hits.sort(key=lambda h: (h.l1_distance, -h.target_nz, h.target_path, h.target_func))
    return hits[:top]


def query_outliers(
    atlas: BlastAtlas,
    target_db: Path,
    *,
    min_loc: int = 50,
    min_branches: int = 8,
    min_peer_rate: float = 0.72,
    k_peers: int = 25,
    exclude_same_repo: bool = True,
    top: int = 25,
) -> list[OutlierHit]:
    """Mode B: Extreme high-complexity, zero-defense triage against curated same-lang peers."""
    if len(atlas.vecs) == 0:
        return []

    target_rows = _fetch_function_rows(target_db, min_loc=min_loc)
    atlas_m52 = np.log1p(atlas.vecs[:, MASKED_IDX].astype(np.float32))
    atlas_cures = (atlas.vecs[:, CURE_IDX] > 0).astype(np.float32)
    atlas_loc = atlas.loc.astype(np.int32)
    fam_indices: dict[str, np.ndarray] = {}
    for f in np.unique(atlas.fam):
        fam_indices[str(f)] = np.where(atlas.fam == f)[0]

    hits: list[OutlierHit] = []
    for trepo, tpath, tfam, tname, tloc, tvec_tuple in target_rows:
        if is_test_path(tpath):
            continue
        tvec = np.array(tvec_tuple, dtype=np.uint16)
        tbr = int(tvec[IDX["struct_branch"]])
        if tbr < min_branches:
            continue
        f_idx = fam_indices.get(tfam)
        if f_idx is None or len(f_idx) == 0:
            continue

        loc_ok = (atlas_loc[f_idx] <= 1.5 * tloc) & (tloc <= 1.5 * atlas_loc[f_idx])
        if exclude_same_repo:
            loc_ok = loc_ok & (np.char.lower(atlas.repo[f_idx]) != trepo.lower())
        cand = f_idx[loc_ok]
        if len(cand) < k_peers:
            continue

        q52 = np.log1p(tvec[MASKED_IDX].astype(np.float32))
        d52 = np.abs(atlas_m52[cand] - q52).sum(axis=1)
        top_local = np.argpartition(d52, k_peers - 1)[:k_peers]
        top_local = top_local[np.argsort(d52[top_local])]
        peers = cand[top_local]

        peer_rates = atlas_cures[peers].mean(axis=0)
        bg_rates = atlas_cures[cand].mean(axis=0)

        for ci, cname in enumerate(CURE_AXES):
            if tvec[IDX[cname]] == 0 and float(peer_rates[ci]) >= min_peer_rate:
                pr = float(peer_rates[ci])
                bg = float(bg_rates[ci])
                lift = pr / max(bg, 0.01)
                has_cure = [int(idx) for idx in peers if atlas_cures[idx, ci] > 0]
                bp = has_cure[0] if has_cure else int(peers[0])
                score = pr * lift * math.log1p(tbr)
                hits.append(
                    OutlierHit(
                        triage_score=round(score, 4),
                        target_repo=trepo,
                        target_path=tpath,
                        target_func=tname,
                        target_loc=tloc,
                        target_branches=tbr,
                        lang_family=tfam,
                        missing_axis=cname,
                        peer_adoption_pct=round(pr * 100.0, 1),
                        lang_loc_baseline_pct=round(bg * 100.0, 1),
                        lift_over_lang_loc=round(lift, 2),
                        blueprint_repo=str(atlas.repo[bp]),
                        blueprint_path=str(atlas.path[bp]),
                        blueprint_func=str(atlas.fname[bp]),
                        blueprint_loc=int(atlas.loc[bp]),
                    )
                )

    hits.sort(key=lambda h: (-h.triage_score, h.target_path, h.target_func))
    return hits[:top]


def add_arguments(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="blast_mode", required=True)

    pb = sub.add_parser("build", help="build a curated .npz sidecar atlas from a GitGalaxy scan DB")
    pb.add_argument("scan_db", type=Path, help="input GitGalaxy SQLite scan database")
    pb.add_argument("--out", type=Path, required=True, help="output .npz sidecar atlas path")
    pb.add_argument("--preset", choices=("twins", "outliers"), default="outliers", help="curation policy preset")
    pb.add_argument("--max-per-repo", type=int, default=None, help="override per-repo function cap (0 = unlimited)")
    pb.add_argument("--max-per-lang", type=int, default=None, help="override per-language function cap (0 = unlimited)")
    pb.add_argument("--exclude-repo", action="append", default=[], help="repository name to exclude from the atlas")
    pb.add_argument("--json", action="store_true", help="emit build statistics as JSON")

    pt = sub.add_parser("twins", help="shared-lineage twin & patch-drift radar (61-signal log1p L1)")
    pt.add_argument("target_db", type=Path, help="target GitGalaxy SQLite scan database")
    pt.add_argument("--atlas", type=Path, required=True, help="curated .npz sidecar atlas")
    pt.add_argument("--max-l1", type=float, default=1.0, help="maximum 61-signal log1p L1 distance (default: 1.0)")
    pt.add_argument("--min-nz", type=int, default=8, help="minimum active signals out of 61 (default: 8)")
    pt.add_argument("--op", choices=MUTATION_OPERATORS, default="any", help="composable mutation-operator filter")
    pt.add_argument("--top", type=int, default=25, help="maximum hits to print")
    pt.add_argument("--json", action="store_true", help="emit hits as JSON")

    po = sub.add_parser("outliers", help="extreme high-complexity, zero-defense outlier triage (for inspection)")
    po.add_argument("target_db", type=Path, help="target GitGalaxy SQLite scan database")
    po.add_argument("--atlas", type=Path, required=True, help="curated .npz sidecar atlas")
    po.add_argument("--min-loc", type=int, default=50, help="minimum function LOC (default: 50)")
    po.add_argument("--min-branches", type=int, default=8, help="minimum branch count (default: 8)")
    po.add_argument("--min-peer-rate", type=float, default=0.72, help="minimum peer adoption fraction (default: 0.72)")
    po.add_argument("--k-peers", type=int, default=25, help="number of same-language neighbors (default: 25)")
    po.add_argument("--top", type=int, default=25, help="maximum triage alerts to print")
    po.add_argument("--json", action="store_true", help="emit triage alerts as JSON")


def run(args: argparse.Namespace) -> int:
    mode = args.blast_mode
    if mode == "build":
        base_pol = policy_for_preset(args.preset)
        pol = AtlasPolicy(
            preset=base_pol.preset,
            min_loc=base_pol.min_loc,
            min_nz=base_pol.min_nz,
            min_signal_sum=base_pol.min_signal_sum,
            exclude_tests=base_pol.exclude_tests,
            exclude_vendor=base_pol.exclude_vendor,
            exclude_generated=base_pol.exclude_generated,
            dedup_exact_clones=base_pol.dedup_exact_clones,
            max_per_repo=base_pol.max_per_repo if args.max_per_repo is None else args.max_per_repo,
            max_per_lang=base_pol.max_per_lang if args.max_per_lang is None else args.max_per_lang,
            seed=base_pol.seed,
        )
        stats = build_atlas_from_db(
            args.scan_db,
            args.out,
            policy=pol,
            exclude_repos=tuple(args.exclude_repo),
        )
        if args.json:
            print(json.dumps(asdict(stats), indent=2))
        else:
            print(
                f"Built {stats.preset} atlas {stats.out_path}: {stats.rows_kept:,} functions across {stats.repos_kept} repos "
                f"(scanned {stats.rows_scanned:,}; dropped test={stats.dropped_test:,}, vendor={stats.dropped_vendor:,}, "
                f"gen={stats.dropped_generated:,}, sparse={stats.dropped_sparse:,}, clones={stats.dropped_exact_clone:,}; "
                f"capped={stats.repos_capped} repos)"
            )
        return 0

    atlas = load_atlas(args.atlas)
    if mode == "twins":
        hits = query_twins(
            atlas,
            args.target_db,
            max_l1=args.max_l1,
            min_nz=args.min_nz,
            mutation_op=args.op,
            top=args.top,
        )
        if args.json:
            print(json.dumps([asdict(h) for h in hits], indent=2))
        else:
            print(f"Twins radar ({len(hits)} hits, max_l1={args.max_l1}, min_nz={args.min_nz}, op={args.op}):")
            for h in hits:
                ops_str = ",".join(h.matched_operators) or "clone"
                print(
                    f"  L1={h.l1_distance:.2f} [{ops_str}] {h.target_path}::{h.target_func} (LOC={h.target_loc}, nz={h.target_nz}) "
                    f"<-> {h.atlas_repo}/{h.atlas_path}::{h.atlas_func} (LOC={h.atlas_loc})"
                )
        return 0

    outliers = query_outliers(
        atlas,
        args.target_db,
        min_loc=args.min_loc,
        min_branches=args.min_branches,
        min_peer_rate=args.min_peer_rate,
        k_peers=args.k_peers,
        top=args.top,
    )
    if args.json:
        print(json.dumps([asdict(o) for o in outliers], indent=2))
    else:
        print(
            f"Outlier triage ({len(outliers)} alerts for inspection, min_loc={args.min_loc}, "
            f"min_branches={args.min_branches}, min_peer_rate={args.min_peer_rate:.0%}):"
        )
        for o in outliers:
            print(
                f"  [{o.missing_axis}] {o.target_path}::{o.target_func} (LOC={o.target_loc}, br={o.target_branches}) | "
                f"peers={o.peer_adoption_pct:.0f}% vs ({o.lang_family}+LOC)={o.lang_loc_baseline_pct:.0f}% "
                f"({o.lift_over_lang_loc:.2f}x) | blueprint: {o.blueprint_repo}/{o.blueprint_path}::{o.blueprint_func}"
            )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="gitgalaxy blast")
    add_arguments(parser)
    return run(parser.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
