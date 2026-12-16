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

Zero required install dependencies: reads/writes standard `.npz` archives (pickle-free)
and runs queries with Python stdlib alone, automatically accelerating with `numpy` when
available. Read-only on input scan databases; zero source code is uploaded or required.
"""

from __future__ import annotations

import argparse
import ast
import collections
import importlib
import json
import math
import random
import re
import sqlite3
import struct
import sys
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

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
CURE_IDX: tuple[int, ...] = tuple(IDX[c] for c in CURE_AXES)
_MASKED_EXCLUSIONS = frozenset(CURE_AXES) | {
    "bitwise_ops",
    "def_auth",
    "lazy_evaluation",
    "vectorized_math",
}
MASKED_IDX: tuple[int, ...] = tuple(i for i, c in enumerate(SIGNAL_COLS) if c not in _MASKED_EXCLUSIONS)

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

_NPY_MAGIC = b"\x93NUMPY"


def _try_import_numpy() -> Any | None:
    """Return the `numpy` module if installed, else None (zero-dependency fallback)."""
    try:
        return importlib.import_module("numpy")
    except ImportError:
        return None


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

    vecs: list[tuple[int, ...]]  # N rows of 61 uint16 signal counts
    fam: list[str]
    loc: list[int]
    repo: list[str]
    path: list[str]
    fname: list[str]
    nname: list[str]
    policy: dict[str, Any]
    _np_vecs: Any = None  # optional cached numpy (N, 61) uint16 array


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


# ---------------------------------------------------------------------------
# Pure-Python `.npy` / `.npz` v1.0/v2.0 codec (zero external dependencies)
# ---------------------------------------------------------------------------


def _encode_npy_header(descr: str, shape: tuple[int, ...]) -> bytes:
    header_meta = {"descr": descr, "fortran_order": False, "shape": shape}
    header_str = repr(header_meta)
    header_bytes = header_str.encode("latin1")
    # Use v1.0 if header fits in uint16, else v2.0 (uint32 length).
    if len(header_bytes) + 11 <= 65535:
        pad = (64 - (10 + len(header_bytes) + 1) % 64) % 64
        padded = header_bytes + (b" " * pad) + b"\n"
        return _NPY_MAGIC + b"\x01\x00" + struct.pack("<H", len(padded)) + padded
    pad = (64 - (12 + len(header_bytes) + 1) % 64) % 64
    padded = header_bytes + (b" " * pad) + b"\n"
    return _NPY_MAGIC + b"\x02\x00" + struct.pack("<I", len(padded)) + padded


def _encode_npy_uint16_2d(rows: list[tuple[int, ...]], ncols: int) -> bytes:
    header = _encode_npy_header("<u2", (len(rows), ncols))
    if not rows:
        return header
    flat = [min(max(x, 0), 65535) for r in rows for x in r]
    return header + struct.pack(f"<{len(flat)}H", *flat)


def _encode_npy_uint32_1d(vals: list[int]) -> bytes:
    header = _encode_npy_header("<u4", (len(vals),))
    if not vals:
        return header
    clamped = [min(max(x, 0), 0xFFFFFFFF) for x in vals]
    return header + struct.pack(f"<{len(clamped)}I", *clamped)


def _encode_npy_str_1d(vals: list[str]) -> bytes:
    max_len = max((len(s) for s in vals), default=1)
    max_len = max(max_len, 1)
    header = _encode_npy_header(f"<U{max_len}", (len(vals),))
    chunks = [s.ljust(max_len, "\x00").encode("utf-32-le") for s in vals]
    return header + b"".join(chunks)


def _encode_npy_str_scalar(val: str) -> bytes:
    width = max(len(val), 1)
    header = _encode_npy_header(f"<U{width}", ())
    return header + val.ljust(width, "\x00").encode("utf-32-le")


def _decode_npy(raw: bytes) -> tuple[str, tuple[int, ...], bytes]:
    if not raw.startswith(_NPY_MAGIC):
        raise ValueError("Invalid .npy entry inside .npz archive")
    major, _minor = raw[6], raw[7]
    if major == 1:
        hlen = struct.unpack("<H", raw[8:10])[0]
        body_start = 10 + hlen
        hdr_bytes = raw[10:body_start]
    elif major in (2, 3):
        hlen = struct.unpack("<I", raw[8:12])[0]
        body_start = 12 + hlen
        hdr_bytes = raw[12:body_start]
    else:
        raise ValueError(f"Unsupported .npy format version: {major}")
    meta = ast.literal_eval(hdr_bytes.decode("latin1").strip())
    return str(meta["descr"]), tuple(meta["shape"]), raw[body_start:]


def _decode_npy_str_list(descr: str, shape: tuple[int, ...], body: bytes) -> list[str]:
    if not descr.startswith("<U"):
        raise ValueError(f"Expected <U unicode string array in .npz, got {descr!r}")
    width = int(descr[2:])
    stride = width * 4
    if shape == ():
        return [body[:stride].decode("utf-32-le").rstrip("\x00")]
    count = shape[0]
    return [body[i * stride : (i + 1) * stride].decode("utf-32-le").rstrip("\x00") for i in range(count)]


def _save_npz_stdlib(
    out_npz: Path,
    *,
    vecs: list[tuple[int, ...]],
    fam: list[str],
    loc: list[int],
    repo: list[str],
    path: list[str],
    fname: list[str],
    nname: list[str],
    policy_json: str,
) -> None:
    with zipfile.ZipFile(out_npz, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("vecs.npy", _encode_npy_uint16_2d(vecs, len(SIGNAL_COLS)))
        zf.writestr("fam.npy", _encode_npy_str_1d(fam))
        zf.writestr("loc.npy", _encode_npy_uint32_1d(loc))
        zf.writestr("repo.npy", _encode_npy_str_1d(repo))
        zf.writestr("path.npy", _encode_npy_str_1d(path))
        zf.writestr("fname.npy", _encode_npy_str_1d(fname))
        zf.writestr("nname.npy", _encode_npy_str_1d(nname))
        zf.writestr("policy_json.npy", _encode_npy_str_scalar(policy_json))


def _load_npz_stdlib(npz_path: Path) -> BlastAtlas:
    with zipfile.ZipFile(npz_path, mode="r") as zf:
        v_descr, v_shape, v_body = _decode_npy(zf.read("vecs.npy"))
        if v_descr != "<u2" or len(v_shape) != 2:
            raise ValueError(f"Unexpected vecs array format: {v_descr} {v_shape}")
        nrows, ncols = v_shape
        if nrows > 0:
            flat = struct.unpack(f"<{nrows * ncols}H", v_body[: nrows * ncols * 2])
            vecs = [tuple(flat[i * ncols : (i + 1) * ncols]) for i in range(nrows)]
        else:
            vecs = []

        l_descr, l_shape, l_body = _decode_npy(zf.read("loc.npy"))
        if l_descr != "<u4":
            raise ValueError(f"Unexpected loc array format: {l_descr}")
        loc = list(struct.unpack(f"<{l_shape[0]}I", l_body[: l_shape[0] * 4])) if l_shape[0] > 0 else []

        fam = _decode_npy_str_list(*_decode_npy(zf.read("fam.npy")))
        repo = _decode_npy_str_list(*_decode_npy(zf.read("repo.npy")))
        path = _decode_npy_str_list(*_decode_npy(zf.read("path.npy")))
        fname = _decode_npy_str_list(*_decode_npy(zf.read("fname.npy")))
        nname = _decode_npy_str_list(*_decode_npy(zf.read("nname.npy")))
        policy_raw = "{}"
        if "policy_json.npy" in zf.namelist():
            policy_raw = _decode_npy_str_list(*_decode_npy(zf.read("policy_json.npy")))[0]

        return BlastAtlas(
            vecs=vecs,
            fam=fam,
            loc=loc,
            repo=repo,
            path=path,
            fname=fname,
            nname=nname,
            policy=json.loads(policy_raw),
        )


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
        parsed.append(
            (
                str(r[0] or ""),
                str(r[1] or ""),
                normalize_lang_family(str(r[2] or "")),
                str(r[3] or ""),
                int(r[4] or 0),
                vec,
            )
        )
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

    rng = random.Random(pol.seed)  # noqa: S311
    kept_records: list[tuple[str, str, str, str, str, int, tuple[int, ...]]] = []
    repos_capped = 0
    for repo in sorted(by_repo):
        recs = by_repo[repo]
        if pol.max_per_repo > 0 and len(recs) > pol.max_per_repo:
            repos_capped += 1
            sel = sorted(rng.sample(range(len(recs)), pol.max_per_repo))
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
                sel = sorted(rng.sample(range(len(lrecs)), pol.max_per_lang))
                lrecs = [lrecs[i] for i in sel]
            balanced.extend(lrecs)
        kept_records = balanced

    out_npz.parent.mkdir(parents=True, exist_ok=True)
    policy_json = json.dumps(asdict(pol))
    vecs_list = [r[6] for r in kept_records]
    fam_list = [r[2] for r in kept_records]
    loc_list = [r[5] for r in kept_records]
    repo_list = [r[0] for r in kept_records]
    path_list = [r[1] for r in kept_records]
    fname_list = [r[3] for r in kept_records]
    nname_list = [r[4] for r in kept_records]

    np_mod = _try_import_numpy()
    if np_mod is not None:
        vecs_arr = (
            np_mod.array(vecs_list, dtype=np_mod.uint16)
            if vecs_list
            else np_mod.zeros((0, len(SIGNAL_COLS)), dtype=np_mod.uint16)
        )
        payload = {
            "vecs": vecs_arr,
            "fam": np_mod.asarray(fam_list, dtype=str),
            "loc": np_mod.array(loc_list, dtype=np_mod.uint32),
            "repo": np_mod.asarray(repo_list, dtype=str),
            "path": np_mod.asarray(path_list, dtype=str),
            "fname": np_mod.asarray(fname_list, dtype=str),
            "nname": np_mod.asarray(nname_list, dtype=str),
            "policy_json": np_mod.asarray(policy_json, dtype=str),
        }
        np_mod.savez_compressed(out_npz, **payload)
    else:
        _save_npz_stdlib(
            out_npz,
            vecs=vecs_list,
            fam=fam_list,
            loc=loc_list,
            repo=repo_list,
            path=path_list,
            fname=fname_list,
            nname=nname_list,
            policy_json=policy_json,
        )

    lang_counts = dict(sorted(collections.Counter(fam_list).items()))
    return AtlasBuildStats(
        preset=pol.preset,
        rows_scanned=len(raw_rows),
        rows_kept=len(kept_records),
        repos_kept=len(set(repo_list)),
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
    np_mod = _try_import_numpy()
    if np_mod is None:
        return _load_npz_stdlib(npz_path)
    with np_mod.load(npz_path, allow_pickle=False) as z:
        policy_raw = str(z["policy_json"].item()) if "policy_json" in z.files else "{}"
        vecs_np = z["vecs"].astype(np_mod.uint16, copy=False)
        return BlastAtlas(
            vecs=[tuple(int(x) for x in row) for row in vecs_np.tolist()],
            fam=[str(x) for x in z["fam"].tolist()],
            loc=[int(x) for x in z["loc"].tolist()],
            repo=[str(x) for x in z["repo"].tolist()],
            path=[str(x) for x in z["path"].tolist()],
            fname=[str(x) for x in z["fname"].tolist()],
            nname=[str(x) for x in z["nname"].tolist()],
            policy=json.loads(policy_raw),
            _np_vecs=vecs_np,
        )


def classify_mutation_operators(
    target_vec: tuple[int, ...] | list[int], atlas_vec: tuple[int, ...] | list[int]
) -> list[str]:
    """Evaluate composable multi-axis mutation operators between target and atlas twin."""
    ops: list[str] = []
    if any(int(target_vec[IDX[c]]) == 0 and int(atlas_vec[IDX[c]]) > 0 for c in CURE_AXES):
        ops.append("defense-gain")
    if (
        int(atlas_vec[IDX["def_sync_locks"]]) - int(target_vec[IDX["def_sync_locks"]]) > 0
        or int(atlas_vec[IDX["arch_concurrency"]]) - int(target_vec[IDX["arch_concurrency"]]) > 0
    ):
        ops.append("lock-gain")
    if int(atlas_vec[IDX["def_cleanup"]]) - int(target_vec[IDX["def_cleanup"]]) > 0 and int(
        atlas_vec[IDX["struct_branch"]]
    ) == int(target_vec[IDX["struct_branch"]]):
        ops.append("leak-cure")
    d_br = int(atlas_vec[IDX["struct_branch"]]) - int(target_vec[IDX["struct_branch"]])
    d_bw = int(atlas_vec[IDX["bitwise_ops"]]) - int(target_vec[IDX["bitwise_ops"]])
    if d_br * d_bw < 0:
        ops.append("branch-bitwise")
    if int(atlas_vec[IDX["state_fragile_debt"]]) != int(target_vec[IDX["state_fragile_debt"]]):
        ops.append("warning-fossil")
    return ops


def _l1_log1p_dists_for_indices(
    atlas: BlastAtlas,
    indices: list[int],
    query_vec: tuple[int, ...],
    cols: tuple[int, ...] | None = None,
) -> list[float]:
    np_mod = _try_import_numpy()
    if np_mod is not None and atlas._np_vecs is not None:
        sub = atlas._np_vecs[indices]
        if cols is not None:
            sub = sub[:, cols]
            qv = np_mod.array([query_vec[c] for c in cols], dtype=np_mod.float32)
        else:
            qv = np_mod.array(query_vec, dtype=np_mod.float32)
        dists = np_mod.abs(np_mod.log1p(sub.astype(np_mod.float32)) - np_mod.log1p(qv)).sum(axis=1)
        return [float(x) for x in dists.tolist()]

    if cols is None:
        q_log = [math.log1p(x) for x in query_vec]
        return [sum(abs(math.log1p(atlas.vecs[i][c]) - q_log[c]) for c in range(len(SIGNAL_COLS))) for i in indices]
    q_log = [math.log1p(query_vec[c]) for c in cols]
    return [sum(abs(math.log1p(atlas.vecs[i][c]) - q_log[pos]) for pos, c in enumerate(cols)) for i in indices]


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
    if not atlas.vecs:
        return []

    target_rows = _fetch_function_rows(target_db, min_loc=min_loc)
    fam_indices: dict[str, list[int]] = collections.defaultdict(list)
    for i, f in enumerate(atlas.fam):
        fam_indices[f].append(i)

    hits: list[TwinHit] = []
    for trepo, tpath, tfam, tname, tloc, tvec in target_rows:
        if is_test_path(tpath):
            continue
        tnz = sum(1 for x in tvec if x > 0)
        if tnz < min_nz:
            continue
        f_idx = fam_indices.get(tfam)
        if not f_idx:
            continue

        dists = _l1_log1p_dists_for_indices(atlas, f_idx, tvec, cols=None)
        ranked = sorted(
            ((d, f_idx[pos]) for pos, d in enumerate(dists) if d <= max_l1),
            key=lambda pair: pair[0],
        )
        for dist, ai in ranked:
            if exclude_same_repo and atlas.repo[ai].lower() == trepo.lower():
                continue
            ops = classify_mutation_operators(tvec, atlas.vecs[ai])
            if mutation_op != "any" and mutation_op not in ops:
                continue
            deltas = {
                c: int(atlas.vecs[ai][IDX[c]]) - int(tvec[IDX[c]])
                for c in CURE_AXES
                if int(atlas.vecs[ai][IDX[c]]) != int(tvec[IDX[c]])
            }
            hits.append(
                TwinHit(
                    l1_distance=round(float(dist), 4),
                    target_repo=trepo,
                    target_path=tpath,
                    target_func=tname,
                    target_loc=tloc,
                    target_nz=tnz,
                    atlas_repo=atlas.repo[ai],
                    atlas_path=atlas.path[ai],
                    atlas_func=atlas.fname[ai],
                    atlas_loc=atlas.loc[ai],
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
    if not atlas.vecs:
        return []

    target_rows = _fetch_function_rows(target_db, min_loc=min_loc)
    fam_indices: dict[str, list[int]] = collections.defaultdict(list)
    for i, f in enumerate(atlas.fam):
        fam_indices[f].append(i)

    hits: list[OutlierHit] = []
    for trepo, tpath, tfam, tname, tloc, tvec in target_rows:
        if is_test_path(tpath):
            continue
        tbr = int(tvec[IDX["struct_branch"]])
        if tbr < min_branches:
            continue
        f_idx = fam_indices.get(tfam)
        if not f_idx:
            continue

        cand = [
            i
            for i in f_idx
            if atlas.loc[i] <= 1.5 * tloc
            and tloc <= 1.5 * atlas.loc[i]
            and (not exclude_same_repo or atlas.repo[i].lower() != trepo.lower())
        ]
        if len(cand) < k_peers:
            continue

        d52 = _l1_log1p_dists_for_indices(atlas, cand, tvec, cols=MASKED_IDX)
        peers = [cand[pos] for pos, _ in sorted(enumerate(d52), key=lambda pair: pair[1])[:k_peers]]

        for cname in CURE_AXES:
            c_col = IDX[cname]
            if tvec[c_col] != 0:
                continue
            has_cure = [idx for idx in peers if atlas.vecs[idx][c_col] > 0]
            pr = len(has_cure) / len(peers)
            if pr < min_peer_rate:
                continue
            bg = sum(1 for idx in cand if atlas.vecs[idx][c_col] > 0) / len(cand)
            lift = pr / max(bg, 0.01)
            bp = has_cure[0] if has_cure else peers[0]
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
                    blueprint_repo=atlas.repo[bp],
                    blueprint_path=atlas.path[bp],
                    blueprint_func=atlas.fname[bp],
                    blueprint_loc=atlas.loc[bp],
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
