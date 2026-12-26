# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Optional pieces for `gitgalaxy evolution` (#8719): blame sampling, repair radius, and soft-failing GIF embedding.

All three pieces are pure Python stdlib (zero heavy dependencies):
- `blame_sample()`: parallel, time-bounded `git blame -w -M` over removed lines at `fix^`.
- `repair_radius()`: 1-hop / 2-hop / caller / callee hit ratios against a same-file similar-size baseline with bootstrap 95% CIs.
- `load_gif()`: soft-failing GIF loader/base64 encoder capped at 9 MB.
"""

from __future__ import annotations

import base64
import bisect
import collections
import random
import re
import statistics
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from gitgalaxy.core.source_text import decode_bytes
from gitgalaxy.tools.sensors import reach

MAX_GIF_BYTES = 9_000_000
# Commits touching more functions than this are sweeps: their neighbourhood is most of the program.
MAX_CAUSE_FUNCS = 60
MAX_FIX_FUNCS = 30
RADIUS_LABELS = {
    "either1": "Within 1 call, any direction",
    "either2": "Within 2 calls",
    "callers1": "Callers, 1 call",
    "callees1": "Callees, 1 call",
}
_HUNK_OLD = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+")
_BLAME_SHA = re.compile(r"^([0-9a-f]{40})\s+\d+\s+\d+")


def _git_bytes(repo: Path, *args: str, timeout: float = 30.0) -> tuple[int, bytes]:
    try:
        res = subprocess.run(  # noqa: S603
            ["git", "-c", "core.quotepath=off", "-C", str(repo), *args],  # noqa: S607
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        return res.returncode, res.stdout
    except subprocess.TimeoutExpired:
        return 124, b""


def _removed_line_ranges(repo: Path, sha: str, exts: tuple[str, ...]) -> list[tuple[str, int, int]]:
    """Return `(file_path, start_line, end_line)` for removed lines in `sha` over code files."""
    rc, raw = _git_bytes(repo, "show", "--format=", "-U0", "-M", "--no-color", sha)
    if rc != 0 or not raw:
        return []
    ranges: list[tuple[str, int, int]] = []
    cur_old: str | None = None
    in_header = False
    for raw_line in raw.splitlines():
        line = decode_bytes(raw_line)
        if line.startswith("diff --git "):
            cur_old, in_header = None, True
        elif in_header and line.startswith("--- "):
            p = line[4:].split("\t")[0].strip().strip('"')
            if p.startswith("a/"):
                p = p[2:]
            cur_old = p if p != "/dev/null" and p.endswith(exts) else None
        elif line.startswith("@@"):
            in_header = False
            if cur_old:
                m = _HUNK_OLD.match(line)
                if m:
                    start = int(m.group(1))
                    count = int(m.group(2)) if m.group(2) is not None else 1
                    if count > 0 and start > 0:
                        ranges.append((cur_old, start, start + count - 1))
    return ranges


def _blame_one(
    repo: Path,
    fix_sha: str,
    exts: tuple[str, ...],
    commits: dict[str, dict[str, Any]],
    deadline: float,
) -> tuple[str, str | None]:
    """Find the single earlier commit owning the most removed lines of `fix_sha` via `git blame -w -M`."""
    if time.monotonic() >= deadline:
        return fix_sha, None
    fix_ct = commits[fix_sha]["ct"]
    ranges = _removed_line_ranges(repo, fix_sha, exts)
    if not ranges:
        return fix_sha, None
    counts: collections.Counter[str] = collections.Counter()
    for path, lo, hi in ranges[:20]:
        rem = deadline - time.monotonic()
        if rem <= 0:
            break
        rc, out = _git_bytes(
            repo,
            "blame",
            "-w",
            "-M",
            "--line-porcelain",
            f"-L{lo},{hi}",
            f"{fix_sha}^",
            "--",
            path,
            timeout=min(15.0, max(1.0, rem)),
        )
        if rc != 0 or not out:
            continue
        for raw_line in out.splitlines():
            m = _BLAME_SHA.match(decode_bytes(raw_line))
            if m:
                cand = m.group(1)
                if cand != fix_sha and cand in commits and commits[cand]["ct"] < fix_ct:
                    counts[cand] += 1
    if not counts:
        return fix_sha, None
    return fix_sha, counts.most_common(1)[0][0]


def blame_sample(
    repo: Path,
    exts: tuple[str, ...],
    unnamed: list[str],
    commits: dict[str, dict[str, Any]],
    sample_n: int,
    *,
    timeout_seconds: float = 120.0,
    max_workers: int = 4,
    seed: int = 7,
) -> tuple[list[tuple[str, str]], set[str], dict[str, Any]]:
    """Parallel, time-bounded blame sampling over up to `sample_n` unnamed fix-like commits."""
    if sample_n <= 0 or not unnamed:
        return (
            [],
            set(),
            {"sampled": 0, "found": 0, "unnamed_fix_like": len(unnamed), "coverage": 0.0, "timed_out": False},
        )
    pool = list(unnamed)
    random.Random(seed).shuffle(pool)  # noqa: S311
    selected = pool[:sample_n]
    deadline = time.monotonic() + max(timeout_seconds, 1.0)
    pairs: list[tuple[str, str]] = []
    sampled_set: set[str] = set()
    timed_out = False

    with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(selected)))) as ex:
        futs = {ex.submit(_blame_one, repo, sha, exts, commits, deadline): sha for sha in selected}
        for fut in as_completed(futs):
            sha = futs[fut]
            sampled_set.add(sha)
            try:
                fix_sha, cause_sha = fut.result()
            except (OSError, RuntimeError, ValueError):
                cause_sha = None
            if cause_sha is not None:
                pairs.append((fix_sha, cause_sha))
            if time.monotonic() >= deadline:
                timed_out = True
                break

    info = {
        "sampled": len(sampled_set),
        "found": len(pairs),
        "unnamed_fix_like": len(unnamed),
        "coverage": len(sampled_set) / max(len(unnamed), 1),
        "timed_out": timed_out,
    }
    return pairs, sampled_set, info


def _load_call_graph(
    db: str | Path,
) -> tuple[
    dict[tuple[str, str], int],
    dict[str, list[tuple[tuple[str, str], int]]],
    dict[tuple[str, str], set[tuple[str, str]]],
    dict[tuple[str, str], set[tuple[str, str]]],
]:
    """Load `(file, func) -> loc`, per-file function lists, callers map, and callees map from a scan DB."""
    con = reach.open_scan_db(db)
    try:
        files = dict(con.execute("SELECT id, file_path FROM file_data"))
        uc = {r[1] for r in con.execute("PRAGMA table_info(function_data)")}
        has_loc = "loc" in uc
        id_to_key: dict[int, tuple[str, str]] = {}
        locs: dict[tuple[str, str], int] = {}
        by_file: dict[str, list[tuple[tuple[str, str], int]]] = collections.defaultdict(list)
        q_fn = (
            "SELECT id, file_id, func_name, loc FROM function_data"
            if has_loc
            else "SELECT id, file_id, func_name, 10 FROM function_data"
        )
        for fid, file_id, nm, loc_ in con.execute(q_fn):
            if file_id in files:
                key = (files[file_id], str(nm))
                id_to_key[int(fid)] = key
                loc_val = int(loc_ or 1)
                locs[key] = max(locs.get(key, 0), loc_val)
                by_file[files[file_id]].append((key, loc_val))

        callers: dict[tuple[str, str], set[tuple[str, str]]] = collections.defaultdict(set)
        callees: dict[tuple[str, str], set[tuple[str, str]]] = collections.defaultdict(set)
        has_fcall = con.execute("SELECT name FROM sqlite_master WHERE name='fcall_data'").fetchone() is not None
        if has_fcall:
            for src_id, dst_id in con.execute(
                "SELECT src_func_id, dst_func_id FROM fcall_data "
                "WHERE kind = 'call' AND dst_func_id IS NOT NULL AND COALESCE(candidates, 1) <= 1"
            ):
                if src_id in id_to_key and dst_id in id_to_key and src_id != dst_id:
                    s_k, d_k = id_to_key[src_id], id_to_key[dst_id]
                    callees[s_k].add(d_k)
                    callers[d_k].add(s_k)
    finally:
        con.close()
    return locs, by_file, callers, callees


def _size_deciles(locs: dict[tuple[str, str], int]) -> dict[tuple[str, str], int]:
    """Each function's size decile (0-9) by line count within its scan."""
    if len(locs) < 2:
        return dict.fromkeys(locs, 0)
    cuts = statistics.quantiles(locs.values(), n=10, method="inclusive")
    return {k: bisect.bisect_left(cuts, v) for k, v in locs.items()}


def _neighbours(
    start: set[tuple[str, str]],
    callers: dict[tuple[str, str], set[tuple[str, str]]],
    callees: dict[tuple[str, str], set[tuple[str, str]]],
) -> dict[str, set[tuple[str, str]]]:
    """Functions near `start`, excluding `start`. Two calls means a call chain in one direction, not a shared caller."""

    def _step(front: set[tuple[str, str]], edges: dict[tuple[str, str], set[tuple[str, str]]]) -> set[tuple[str, str]]:
        return {n for k in front for n in edges.get(k, ())}

    up1 = _step(start, callers) - start
    down1 = _step(start, callees) - start
    up2 = up1 | (_step(up1, callers) - start)
    down2 = down1 | (_step(down1, callees) - start)
    return {"either1": up1 | down1, "either2": up2 | down2, "callers1": up1, "callees1": down1}


def _chance_any_near(peer_sets: list[list[tuple[str, str]]], near: set[tuple[str, str]]) -> float:
    """Chance that at least one fixed function lands in `near` if each were a random pick from its own peers."""
    miss = 1.0
    for peers in peer_sets:
        miss *= 1.0 - sum(k in near for k in peers) / len(peers)
    return 1.0 - miss


def _bootstrap_ratio(
    obs: list[float],
    base: list[float],
    rng: random.Random,
    n_boot: int = 400,
) -> tuple[float, float, float] | None:
    """Ratio `sum(obs)/sum(base)` with 95% percentile bootstrap CI."""
    total_base = sum(base)
    if not obs or total_base <= 0:
        return None
    point = sum(obs) / total_base
    n = len(obs)
    boots: list[float] = []
    for _ in range(n_boot):
        so = 0.0
        sb = 0.0
        for _ in range(n):
            idx = rng.randrange(n)
            so += obs[idx]
            sb += base[idx]
        if sb > 0:
            boots.append(so / sb)
    if not boots:
        return (point, point, point)
    boots.sort()
    lo = boots[int(0.025 * len(boots))]
    hi = boots[min(int(0.975 * len(boots)), len(boots) - 1)]
    return (point, lo, hi)


def repair_radius(
    pairs: list[tuple[str, str]],
    diff: dict[str, dict[str, Any]],
    commit_times: dict[str, int],
    scans: list[tuple[int, str]],
    *,
    seed: int = 2982,
) -> dict[str, Any] | None:
    """Measure how much closer than chance fixes land to their causing change (1-hop, 2-hop, callers, callees).

    `pairs` is `(fix, cause)`; `scans` is `(commit time, scan DB)`. Each pair is read against the first scan at or
    after its cause. The observed value is whether ANY fixed function outside the changed set is near, so the
    baseline is the chance of any, from same-file functions within one size decile of each fixed function.
    """
    ordered = sorted(scans)
    times = [t for t, _ in ordered]
    by_scan: dict[int, list[tuple[set[tuple[str, str]], set[tuple[str, str]]]]] = collections.defaultdict(list)
    sweeps = after_last = 0
    for fix_sha, cause_sha in pairs:
        fixed = {(str(p), str(fn)) for p, fn in diff[fix_sha]["funcs"]}
        changed = {(str(p), str(fn)) for p, fn in diff[cause_sha]["funcs"]}
        if not fixed or not changed:
            continue
        if len(changed) > MAX_CAUSE_FUNCS or len(fixed) > MAX_FIX_FUNCS:
            sweeps += 1
            continue
        idx = bisect.bisect_left(times, commit_times[cause_sha])
        if idx == len(ordered):
            after_last += 1
            continue
        by_scan[idx].append((changed, fixed))

    measured = same_func_hits = 0
    rows: dict[str, tuple[list[float], list[float]]] = {rel: ([], []) for rel in RADIUS_LABELS}
    for idx, items in sorted(by_scan.items()):
        locs, by_file, callers, callees = _load_call_graph(ordered[idx][1])
        decile = _size_deciles(locs)
        file_funcs = {path: {k for k, _ in funcs} for path, funcs in by_file.items()}
        for changed_all, fixed_all in items:
            changed, fixed = changed_all & locs.keys(), fixed_all & locs.keys()
            if not changed or not fixed:
                continue
            measured += 1
            same_func_hits += bool(changed & fixed)
            outside = fixed - changed
            peer_sets = [
                [k for k in file_funcs[f[0]] if k != f and k not in changed and abs(decile[k] - decile[f]) <= 1]
                for f in outside
            ]
            if not outside or not all(peer_sets):
                continue
            for rel, near in _neighbours(changed, callers, callees).items():
                rows[rel][0].append(1.0 if outside & near else 0.0)
                rows[rel][1].append(_chance_any_near(peer_sets, near))

    if measured == 0:
        return None

    rng = random.Random(seed)  # noqa: S311
    res: dict[str, Any] = {
        "measured": measured,
        "outside_set": len(rows["either1"][0]),
        "same_function_share": same_func_hits / measured,
        "scans_used": len(by_scan),
        "sweeps_dropped": sweeps,
        "after_last_scan_dropped": after_last,
    }
    for rel, lab in RADIUS_LABELS.items():
        rr = _bootstrap_ratio(*rows[rel], rng)
        res[rel] = (
            None
            if rr is None
            else {"label": lab, "ratio": round(rr[0], 3), "lo": round(rr[1], 3), "hi": round(rr[2], 3)}
        )
    return res


def load_gif(gif_path: Path, max_bytes: int = MAX_GIF_BYTES) -> tuple[str | None, int | None, str | None]:
    """Soft-failing GIF loader: returns `(data_uri, byte_len, warning_note)` and never raises."""
    if not gif_path.is_file():
        msg = f"GIF not embedded: file not found ({gif_path})"
        print(f"gitgalaxy evolution: {msg}", file=sys.stderr)
        return None, None, msg
    try:
        raw = gif_path.read_bytes()
    except OSError as exc:
        msg = f"GIF not embedded: could not read {gif_path} ({exc})"
        print(f"gitgalaxy evolution: {msg}", file=sys.stderr)
        return None, None, msg
    if not (raw.startswith(b"GIF87a") or raw.startswith(b"GIF89a")):
        msg = f"GIF not embedded: {gif_path} is not a valid GIF file"
        print(f"gitgalaxy evolution: {msg}", file=sys.stderr)
        return None, None, msg
    if len(raw) > max_bytes:
        msg = f"GIF not embedded: {len(raw):,} bytes exceeds {max_bytes:,}-byte limit ({gif_path})"
        print(f"gitgalaxy evolution: {msg}", file=sys.stderr)
        return None, len(raw), msg
    uri = "data:image/gif;base64," + base64.b64encode(raw).decode("ascii")
    return uri, len(raw), None
