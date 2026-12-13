# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Nativeness conformance scoring (#3123).

Measures how closely a scanned project's file-level composition archetype mix
matches a pinned, real-language reference corpus (e.g. idiomatic Spring Boot
Java) using the engine's shipped `FILE_ARCHETYPE_BRAIN` centroids.

Pure-Python (no numpy/scipy) so it runs in zero-dependency mode and works on
either in-memory `parsed_files` lists or scanned `*_galaxy_master.db` files.
"""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gitgalaxy.metrics import archetype_classifier, archetype_parity
from gitgalaxy.standards import analysis_lens

_BASELINES_PATH = Path(__file__).resolve().parents[1] / "standards" / "archetype_brains" / "nativeness_baselines.json"

_EXCLUDED_ARCHETYPES = frozenset(
    set(archetype_classifier.noncode_file_archetypes())
    | {archetype_parity.WITHHELD_LABEL, "", "Unknown", "Unclassified"}
)

# Verdict thresholds (nativeness_score = 1 - sqrt(JSD_base2), in [0, 1]).
_CONFORMANT_SCORE = 0.65
_MIXED_SCORE = 0.40
_CONFORMANT_MAX_OFFENDER_SHARE = 0.25
_MIXED_MAX_OFFENDER_SHARE = 0.50

# Data-driven offender bucket thresholds against the reference distribution.
_RARE_REF_SHARE = 0.02
_RARE_EXCESS_MIN_DELTA = 0.03
_EXCESS_MIN_DELTA = 0.10
_EXCESS_MIN_RATIO = 2.0


@dataclass(frozen=True)
class BucketDelta:
    bucket: str
    target_count: int
    target_share: float
    ref_share: float
    excess: float
    ratio: float | None
    offender: bool


@dataclass(frozen=True)
class FileOffender:
    path: str
    archetype: str
    fit_z_score: float
    target_share: float
    ref_share: float
    reason: str


@dataclass(frozen=True)
class NativenessResult:
    profile: str
    language: str
    file_count: int
    nativeness_score: float
    js_distance: float
    tv_distance: float
    cosine_similarity: float
    verdict_tier: str
    verdict_line: str
    low_sample: bool
    offender_count: int
    offender_share: float
    repo_archetype: str | None
    repo_archetype_expected: str | None
    bucket_deltas: tuple[BucketDelta, ...] = field(default_factory=tuple)
    offenders: tuple[FileOffender, ...] = field(default_factory=tuple)
    warnings: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "language": self.language,
            "file_count": self.file_count,
            "nativeness_score": self.nativeness_score,
            "js_distance": self.js_distance,
            "tv_distance": self.tv_distance,
            "cosine_similarity": self.cosine_similarity,
            "verdict_tier": self.verdict_tier,
            "verdict_line": self.verdict_line,
            "low_sample": self.low_sample,
            "offender_count": self.offender_count,
            "offender_share": self.offender_share,
            "repo_archetype": self.repo_archetype,
            "repo_archetype_expected": self.repo_archetype_expected,
            "bucket_deltas": [
                {
                    "bucket": b.bucket,
                    "target_count": b.target_count,
                    "target_share": b.target_share,
                    "ref_share": b.ref_share,
                    "excess": b.excess,
                    "ratio": b.ratio,
                    "offender": b.offender,
                }
                for b in self.bucket_deltas
            ],
            "offenders": [
                {
                    "path": o.path,
                    "archetype": o.archetype,
                    "fit_z_score": o.fit_z_score,
                    "target_share": o.target_share,
                    "ref_share": o.ref_share,
                    "reason": o.reason,
                }
                for o in self.offenders
            ],
            "warnings": list(self.warnings),
        }


def load_baselines(path: Path | None = None) -> dict[str, Any]:
    """Load the committed nativeness reference baselines JSON."""
    p = Path(path) if path is not None else _BASELINES_PATH
    return json.loads(p.read_bytes().decode("utf-8"))


def save_baseline(entry: dict[str, Any], path: Path | None = None) -> Path:
    """Persist one profile entry into `nativeness_baselines.json`."""
    p = Path(path) if path is not None else _BASELINES_PATH
    doc: dict[str, Any] = load_baselines(p) if p.exists() else {"schema": 1, "profiles": {}}
    profiles = dict(doc.get("profiles") or {})
    profiles[str(entry["profile"])] = entry
    doc["profiles"] = profiles
    p.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return p


def get_baseline(profile: str = "java-spring-boot", path: Path | None = None) -> dict[str, Any]:
    """Return one named reference profile from `nativeness_baselines.json`."""
    data = load_baselines(path)
    profiles = data.get("profiles") or {}
    if profile not in profiles:
        known = ", ".join(sorted(profiles)) or "(none)"
        raise KeyError(f"Unknown nativeness baseline profile {profile!r}; available: {known}")
    return profiles[profile]


def jensen_shannon_distance(p: dict[str, float], q: dict[str, float]) -> float:
    """Jensen-Shannon distance sqrt(JSD_base2(P || Q)) in [0.0, 1.0]."""
    if not p or not q:
        return 1.0
    keys = set(p) | set(q)
    jsd = 0.0
    for k in keys:
        pk = max(float(p.get(k, 0.0)), 0.0)
        qk = max(float(q.get(k, 0.0)), 0.0)
        m = 0.5 * (pk + qk)
        if pk > 0.0 and m > 0.0:
            jsd += 0.5 * pk * math.log2(pk / m)
        if qk > 0.0 and m > 0.0:
            jsd += 0.5 * qk * math.log2(qk / m)
    return math.sqrt(min(max(jsd, 0.0), 1.0))


def total_variation_distance(p: dict[str, float], q: dict[str, float]) -> float:
    """Total variation distance 0.5 * sum(|P(k) - Q(k)|) in [0.0, 1.0]."""
    if not p or not q:
        return 1.0
    keys = set(p) | set(q)
    return min(max(0.5 * sum(abs(float(p.get(k, 0.0)) - float(q.get(k, 0.0))) for k in keys), 0.0), 1.0)


def cosine_similarity(p: dict[str, float], q: dict[str, float]) -> float:
    """Cosine similarity between two non-negative distributions in [0.0, 1.0]."""
    if not p or not q:
        return 0.0
    keys = set(p) | set(q)
    dot = sum(float(p.get(k, 0.0)) * float(q.get(k, 0.0)) for k in keys)
    np_ = math.sqrt(sum(float(p.get(k, 0.0)) ** 2 for k in keys))
    nq_ = math.sqrt(sum(float(q.get(k, 0.0)) ** 2 for k in keys))
    if np_ == 0.0 or nq_ == 0.0:
        return 0.0
    return min(max(dot / (np_ * nq_), 0.0), 1.0)


def _normalize_row(item: dict[str, Any]) -> tuple[str, str, str, float]:
    """Extract (path, language, composition_file_archetype, fit_z_score) from either
    a `parsed_files` dict or a flat SQLite `file_data` row dict."""
    tel = item.get("telemetry") if isinstance(item.get("telemetry"), dict) else {}
    path = str(item.get("path") or item.get("file_path") or "")
    lang = str(item.get("lang_id") or item.get("language") or "").lower()
    arch = str(item.get("composition_file_archetype") or (tel.get("composition_file_archetype") if tel else None) or "")
    z_raw = item.get("composition_file_z")
    if z_raw is None and tel:
        z_raw = tel.get("composition_file_z")
    try:
        z = float(z_raw) if z_raw is not None else 0.0
    except (TypeError, ValueError):
        z = 0.0
    return path, lang, arch, z


def _is_offender_bucket(target_count: int, target_share: float, ref_share: float) -> bool:
    if target_count <= 0:
        return False
    excess = target_share - ref_share
    if ref_share == 0.0:
        return True
    if ref_share < _RARE_REF_SHARE:
        return excess >= _RARE_EXCESS_MIN_DELTA
    ratio = target_share / ref_share
    return excess >= _EXCESS_MIN_DELTA and ratio >= _EXCESS_MIN_RATIO


def score_files(
    files: list[dict[str, Any]],
    profile: str = "java-spring-boot",
    baseline: dict[str, Any] | None = None,
    *,
    min_files: int = 5,
    repo_archetype: str | None = None,
) -> NativenessResult:
    """Score a list of scanned file dicts against a reference nativeness baseline."""
    ref = baseline if baseline is not None else get_baseline(profile)
    ref_lang = str(ref.get("language", "")).lower()
    ref_dist: dict[str, float] = {k: float(v) for k, v in (ref.get("distribution") or {}).items()}
    expected_repo_arch = ref.get("repo_archetype")

    warnings: list[str] = []
    brain = analysis_lens.FILE_ARCHETYPE_BRAIN
    if brain and ref.get("brain_fingerprint"):
        live_fp = archetype_parity.brain_fingerprint(brain)
        if live_fp != ref["brain_fingerprint"]:
            warnings.append(
                f"baseline {profile!r} was measured on file brain {ref['brain_fingerprint']} "
                f"but live engine uses {live_fp}; rebuild nativeness_baselines.json"
            )

    eligible: list[tuple[str, str, float]] = []
    for item in files:
        path, lang, arch, z = _normalize_row(item)
        if ref_lang and lang != ref_lang:
            continue
        if arch in _EXCLUDED_ARCHETYPES:
            continue
        eligible.append((path, arch, z))

    file_count = len(eligible)
    low_sample = file_count < min_files
    if file_count == 0:
        verdict = f"NO_DATA (0 eligible {ref_lang or 'code'} files to score against {profile})"
        return NativenessResult(
            profile=profile,
            language=ref_lang,
            file_count=0,
            nativeness_score=0.0,
            js_distance=1.0,
            tv_distance=1.0,
            cosine_similarity=0.0,
            verdict_tier="NO_DATA",
            verdict_line=verdict,
            low_sample=True,
            offender_count=0,
            offender_share=0.0,
            repo_archetype=repo_archetype,
            repo_archetype_expected=expected_repo_arch,
            warnings=tuple(warnings),
        )

    counts: dict[str, int] = {}
    for _, arch, _ in eligible:
        counts[arch] = counts.get(arch, 0) + 1
    target_dist = {k: v / file_count for k, v in counts.items()}

    js_d = jensen_shannon_distance(target_dist, ref_dist)
    tv_d = total_variation_distance(target_dist, ref_dist)
    cos = cosine_similarity(target_dist, ref_dist)
    score = round(1.0 - js_d, 4)

    all_buckets = sorted(set(target_dist) | set(ref_dist))
    deltas: list[BucketDelta] = []
    offender_buckets: dict[str, BucketDelta] = {}
    for bucket in all_buckets:
        tc = counts.get(bucket, 0)
        ts = target_dist.get(bucket, 0.0)
        rs = ref_dist.get(bucket, 0.0)
        excess = ts - rs
        ratio = round(ts / rs, 2) if rs > 0.0 else (None if ts == 0.0 else float("inf"))
        is_off = _is_offender_bucket(tc, ts, rs)
        bd = BucketDelta(
            bucket=bucket,
            target_count=tc,
            target_share=round(ts, 4),
            ref_share=round(rs, 4),
            excess=round(excess, 4),
            ratio=None if (ratio is None or math.isinf(ratio)) else ratio,
            offender=is_off,
        )
        deltas.append(bd)
        if is_off:
            offender_buckets[bucket] = bd
    deltas.sort(key=lambda b: (-b.excess, -b.target_count, b.bucket))

    offenders: list[FileOffender] = []
    for path, arch, z in eligible:
        obd = offender_buckets.get(arch)
        if obd is None:
            continue
        reason = f"bucket share {obd.target_share:.1%} vs {obd.ref_share:.1%} in {profile} reference"
        offenders.append(
            FileOffender(
                path=path,
                archetype=arch,
                fit_z_score=round(z, 3),
                target_share=obd.target_share,
                ref_share=obd.ref_share,
                reason=reason,
            )
        )
    offenders.sort(key=lambda o: (-(o.target_share - o.ref_share), -o.fit_z_score, o.path))

    offender_count = len(offenders)
    offender_share = round(offender_count / file_count, 4)

    if score >= _CONFORMANT_SCORE and offender_share < _CONFORMANT_MAX_OFFENDER_SHARE:
        tier = "CONFORMANT"
    elif score >= _MIXED_SCORE and offender_share < _MIXED_MAX_OFFENDER_SHARE:
        tier = "MIXED"
    else:
        tier = "NON-NATIVE"

    top_off_bucket = next((b.bucket for b in deltas if b.offender), None)
    sample_note = f" [low sample: n={file_count} < {min_files}]" if low_sample else ""
    if offender_count == 0:
        off_note = "0 offender files"
    else:
        off_note = f"{offender_count}/{file_count} offender files (top: {top_off_bucket})"
    verdict_line = f"{tier} (nativeness {score:.2f} vs {profile}; {file_count} {ref_lang or 'code'} files; {off_note}){sample_note}"

    return NativenessResult(
        profile=profile,
        language=ref_lang,
        file_count=file_count,
        nativeness_score=score,
        js_distance=round(js_d, 4),
        tv_distance=round(tv_d, 4),
        cosine_similarity=round(cos, 4),
        verdict_tier=tier,
        verdict_line=verdict_line,
        low_sample=low_sample,
        offender_count=offender_count,
        offender_share=offender_share,
        repo_archetype=repo_archetype,
        repo_archetype_expected=expected_repo_arch,
        bucket_deltas=tuple(deltas),
        offenders=tuple(offenders),
        warnings=tuple(warnings),
    )


def _read_db_files(db_path: Path, path_contains: str | None = None) -> tuple[list[dict[str, Any]], str | None]:
    """Read file rows and optional repo_archetype from a scanned master SQLite DB."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(file_data)")}
        if "composition_file_archetype" not in cols:
            raise ValueError(f"{db_path} has no file_data.composition_file_archetype column")
        z_expr = "composition_file_z" if "composition_file_z" in cols else "0.0 AS composition_file_z"
        sql = f"SELECT file_path, language, composition_file_archetype, {z_expr} FROM file_data"  # noqa: S608 -- literal column choice
        params: tuple[Any, ...] = ()
        if path_contains:
            sql += " WHERE file_path LIKE ?"
            params = (f"%{path_contains}%",)
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

        repo_arch: str | None = None
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "repo_summary" in tables:
            rcols = {r["name"] for r in conn.execute("PRAGMA table_info(repo_summary)")}
            if "repo_archetype" in rcols:
                row = conn.execute("SELECT repo_archetype FROM repo_summary LIMIT 1").fetchone()
                if row and row[0]:
                    repo_arch = str(row[0])
        return rows, repo_arch
    finally:
        conn.close()


def score_db(
    db_path: Path | str,
    profile: str = "java-spring-boot",
    baseline: dict[str, Any] | None = None,
    *,
    path_contains: str | None = None,
    min_files: int = 5,
) -> NativenessResult:
    """Score a scanned `*_galaxy_master.db` against a nativeness reference baseline."""
    rows, repo_arch = _read_db_files(Path(db_path), path_contains=path_contains)
    return score_files(rows, profile=profile, baseline=baseline, min_files=min_files, repo_archetype=repo_arch)


def build_baseline_from_dbs(
    db_paths: list[Path | str],
    *,
    profile: str,
    language: str,
    repo: str,
    commit: str,
    scope: str,
    path_contains: str | None = None,
    engine_commit: str = "unknown",
) -> dict[str, Any]:
    """Aggregate one or more scanned reference DBs into a nativeness baseline profile."""
    lang_lc = language.lower()
    counts: dict[str, int] = {}
    total = 0
    for db_p in db_paths:
        rows, _ = _read_db_files(Path(db_p), path_contains=path_contains)
        for row in rows:
            _, lang, arch, _ = _normalize_row(row)
            if lang != lang_lc or arch in _EXCLUDED_ARCHETYPES:
                continue
            counts[arch] = counts.get(arch, 0) + 1
            total += 1
    if total == 0:
        raise ValueError(f"No eligible {lang_lc!r} files found across {db_paths}")

    dist = {k: round(v / total, 6) for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))}
    brain = analysis_lens.FILE_ARCHETYPE_BRAIN
    brain_fp = archetype_parity.brain_fingerprint(brain) if brain else ""
    return {
        "profile": profile,
        "language": lang_lc,
        "brain_fingerprint": brain_fp,
        "repo_archetype": None,
        "provenance": {
            "repo": repo,
            "commit": commit,
            "scope": scope,
            "file_count": total,
            "engine_commit": engine_commit,
            "measured_at": datetime.now(UTC).strftime("%Y-%m-%d"),
        },
        "counts": dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        "distribution": dist,
    }


def format_report(result: NativenessResult, max_offenders: int = 15) -> str:
    """Format a human-readable nativeness conformance report."""
    lines = [
        result.verdict_line,
        (
            f"  metrics: nativeness={result.nativeness_score:.4f}  "
            f"js_distance={result.js_distance:.4f}  "
            f"tv_distance={result.tv_distance:.4f}  "
            f"cosine={result.cosine_similarity:.4f}"
        ),
    ]
    if result.repo_archetype is not None or result.repo_archetype_expected is not None:
        lines.append(
            f"  repo_archetype: {result.repo_archetype or 'Unvalidated'} "
            f"(expected: {result.repo_archetype_expected or 'pending #4111 retrain'})"
        )
    lines.extend(f"  warning: {w}" for w in result.warnings)
    if result.bucket_deltas:
        lines.append("")
        lines.append("  Bucket mix (target vs reference):")
        for b in result.bucket_deltas:
            if b.target_count == 0 and b.ref_share < 0.01:
                continue
            flag = " [OFFENDER]" if b.offender else ""
            lines.append(
                f"    {b.bucket:<38s} target={b.target_share:6.1%} ({b.target_count:3d})  "
                f"ref={b.ref_share:6.1%}  delta={b.excess:+6.1%}{flag}"
            )
    if result.offenders:
        lines.append("")
        lines.append(f"  Top offender files ({min(len(result.offenders), max_offenders)} of {len(result.offenders)}):")
        lines.extend(
            f"    {o.path}  [{o.archetype}, z={o.fit_z_score:+.2f}] -- {o.reason}"
            for o in result.offenders[:max_offenders]
        )
    return "\n".join(lines)
