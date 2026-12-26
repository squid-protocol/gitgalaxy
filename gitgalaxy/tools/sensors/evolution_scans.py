# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Scan-mode series for `gitgalaxy evolution --db` and `--snapshots` (#8717).

Computes growth, language mix, births/deaths, age layers, Kaplan-Meier function lifetimes,
hubs (callers and PageRank centrality) with persistence and `git grep` verification of former
hubs, function archetypes and 1-year retention, and comment/debt density — using only Python
stdlib and `reach.open_scan_db` (immutable read-only opens, zero numpy/pandas).
"""

from __future__ import annotations

import bisect
import collections
import io
import json
import os
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from gitgalaxy.core.source_text import decode_bytes
from gitgalaxy.standards.analysis_lens import FUNCTION_ARCHETYPE_DEFINITIONS
from gitgalaxy.tools.sensors import reach

GROUPS: tuple[str, ...] = ("organic", "sweeps", "fixes", "mechanical")
CAT_GROUP: dict[str, str] = {
    "sweep": "sweeps",
    "revert": "mechanical",
    "tests only": "mechanical",
    "comment or whitespace only": "mechanical",
    "formatting, docs, licence (subject)": "mechanical",
}

_OLDER_ARCHETYPE_DEFS: dict[str, str] = {
    "I/O & Config Routines": "dominated by I/O and configuration handling (older engine set)",
    "Annotated Framework Methods": "decorator/annotation-driven framework method (older engine set)",
    "Tests & Verification": "assertion-heavy test or verification function (older engine set)",
    "Stateful Encapsulated Methods": "method that holds state behind private scope (older engine set)",
    "Annotated & Test Methods": "annotated or test method (older engine set)",
}

CALL_GRAPH_RELIABILITY: dict[str, str] = {
    "c": "checked against libclang: hubs, ranks and coupling agree (69% to 88% recall; lower bound)",
    "java": "hubs sensitive to overloaded names; indicative",
    "go": "not yet evaluated at scale (small-set VTA recall ~64%; lower bound)",
    "python": "not yet evaluated at scale (small-set pyan3 recall ~65%; lower bound)",
    "rust": "records about a third of resolvable calls in large projects; indicative",
    "fortran": "not yet evaluated",
}

_INTERVAL_RE = re.compile(r"^(\d+)([mdy])$", re.I)


def _git_stdout(repo: Path, *args: str) -> tuple[int, str]:
    res = subprocess.run(  # noqa: S603
        ["git", "-c", "core.quotepath=off", "-C", str(repo), *args],  # noqa: S607
        capture_output=True,
        check=False,
    )
    return res.returncode, decode_bytes(res.stdout)


def _name_call_ere(name: str) -> str:
    """`name(` as a whole word, as a POSIX ERE for `git grep -E`.

    git uses the platform's regex library, and `\\b` is a GNU extension: on macOS it is not a
    word boundary, so the search finds nothing. Only POSIX syntax is portable here.
    """
    literal = re.sub(r"[][\\.^$*+?(){}|]", r"\\\g<0>", name)
    return rf"(^|[^[:alnum:]_]){literal}\("


def _qlabel(ts: int) -> str:
    d = datetime.fromtimestamp(ts, UTC)
    return f"{d.year} Q{(d.month - 1) // 3 + 1}"


def load_snapshots(db_path: Path, repo: Path) -> list[dict[str, str]]:
    """Load either a JSON snapshots manifest or a single finished scan SQLite DB."""
    if not db_path.exists():
        raise RuntimeError(f"scan database or manifest not found: {db_path}")
    if db_path.suffix.lower() == ".json":
        raw = json.loads(db_path.read_text(encoding="utf-8"))
        if not isinstance(raw, list) or not raw:
            raise RuntimeError(f"snapshots manifest must be a non-empty JSON list: {db_path}")
        snaps: list[dict[str, str]] = []
        base_dir = db_path.parent
        for item in raw:
            db_item = Path(item["db"])
            if not db_item.is_absolute():
                db_item = (base_dir / db_item).resolve()
            snaps.append(
                {
                    "label": str(item["label"]),
                    "date": str(item["date"]),
                    "commit": str(item["commit"]),
                    "db": str(db_item),
                }
            )
        return snaps

    # Single SQLite scan DB: bind it to HEAD of REPO.
    rc, head_out = _git_stdout(repo, "rev-parse", "HEAD")
    if rc != 0 or not head_out.strip():
        raise RuntimeError(f"cannot resolve HEAD in {repo}")
    sha = head_out.strip()
    rc_ct, ct_out = _git_stdout(repo, "show", "-s", "--format=%ct", sha)
    if rc_ct != 0 or not ct_out.strip().isdigit():
        raise RuntimeError(f"cannot read commit timestamp for {sha[:10]} in {repo}")
    ts = int(ct_out.strip())
    dt = datetime.fromtimestamp(ts, UTC)
    return [
        {
            "label": _qlabel(ts),
            "date": dt.strftime("%Y-%m-%d"),
            "commit": sha,
            "db": str(db_path.resolve()),
        }
    ]


def scan_time(snap: dict[str, str], repo: Path) -> int:
    """Commit time of the commit a scan was made at."""
    rc, out = _git_stdout(repo, "show", "-s", "--format=%ct", snap["commit"])
    if rc != 0 or not out.strip().isdigit():
        raise RuntimeError(f"scan commit {snap['commit'][:10]} ({snap.get('label')}) is not in {repo}")
    return int(out.strip())


def parse_snapshot_interval_days(spec: str) -> int:
    """Parse an interval like '3m', '90d', or '1y' into approximate days."""
    m = _INTERVAL_RE.fullmatch(spec.strip())
    if not m:
        raise ValueError(f"invalid --snapshots interval {spec!r}; use e.g. 3m, 6m, 90d, 1y")
    n = int(m.group(1))
    unit = m.group(2).lower()
    if n <= 0:
        raise ValueError(f"--snapshots interval must be positive, got {spec!r}")
    return n * (30 if unit == "m" else (365 if unit == "y" else 1))


def select_snapshot_commits(repo: Path, interval_days: int) -> list[tuple[str, int]]:
    """Pick non-merge commits spaced by at least `interval_days`, always including HEAD."""
    rc, log_out = _git_stdout(repo, "log", "--no-merges", "--reverse", "--format=%H %ct")
    if rc != 0:
        raise RuntimeError(f"git log failed in {repo}")
    all_commits: list[tuple[str, int]] = []
    for line in log_out.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].isdigit():
            all_commits.append((parts[0], int(parts[1])))
    if not all_commits:
        raise RuntimeError(f"no commits found in {repo}")
    step_s = interval_days * 86400
    picked: list[tuple[str, int]] = [all_commits[0]]
    for sha, ts in all_commits[1:]:
        if ts - picked[-1][1] >= step_s:
            picked.append((sha, ts))
    if picked[-1][0] != all_commits[-1][0]:
        picked.append(all_commits[-1])
    return picked


def build_snapshots(repo: Path, interval: str, cache_dir: Path, name: str) -> Path:
    """Build multi-snapshot scan DBs at `interval` into `cache_dir` (read-only on REPO) and return manifest path."""
    days = parse_snapshot_interval_days(interval)
    commits = select_snapshot_commits(repo, days)
    snap_dir = cache_dir / f"snapshots_{name}_{interval}"
    snap_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, str]] = []

    for sha, ts in commits:
        db_file = snap_dir / f"{sha[:12]}_galaxy_master.db"
        if not db_file.exists():
            raw = subprocess.run(  # noqa: S603
                ["git", "-C", str(repo), "archive", "--format=tar", sha],  # noqa: S607
                capture_output=True,
                check=False,
            )
            if raw.returncode != 0:
                raise RuntimeError(f"git archive failed for {sha[:10]} in {repo}")
            with tempfile.TemporaryDirectory() as tmp:
                src_dir = Path(tmp) / "src"
                out_dir = Path(tmp) / "out"
                src_dir.mkdir()
                out_dir.mkdir()
                with tarfile.open(fileobj=io.BytesIO(raw.stdout)) as tf:
                    for member in tf.getmembers():
                        if member.isfile() and not member.name.startswith("/") and ".." not in Path(member.name).parts:
                            dest = src_dir / member.name
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            fh = tf.extractfile(member)
                            if fh is not None:
                                dest.write_bytes(fh.read())
                scan_env = {**os.environ, "GITGALAXY_DISABLE_GIT_HISTORY": "1"}
                scan_res = subprocess.run(  # noqa: S603
                    [
                        sys.executable,
                        "-m",
                        "gitgalaxy.galaxyscope",
                        str(src_dir),
                        "--db-only",
                        "--output",
                        str(out_dir),
                    ],
                    capture_output=True,
                    env=scan_env,
                    check=False,
                )
                if scan_res.returncode != 0:
                    msg = decode_bytes(scan_res.stderr or scan_res.stdout).strip()[-200:]
                    raise RuntimeError(f"galaxyscope failed for snapshot {sha[:10]}: {msg}")
                dbs = list(out_dir.glob("*_galaxy_master.db"))
                if not dbs:
                    raise RuntimeError(f"scan produced no database for snapshot {sha[:10]}")
                tmp_db = db_file.with_suffix(f".{os.getpid()}.tmp")
                tmp_db.write_bytes(dbs[0].read_bytes())
                os.replace(tmp_db, db_file)
        dt = datetime.fromtimestamp(ts, UTC)
        manifest.append(
            {
                "label": _qlabel(ts),
                "date": dt.strftime("%Y-%m-%d"),
                "commit": sha,
                "db": str(db_file),
            }
        )

    manifest_path = snap_dir / "snapshots.json"
    tmp_m = manifest_path.with_suffix(f".{os.getpid()}.tmp")
    tmp_m.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp_m, manifest_path)
    return manifest_path


def km(durations: list[float], events: list[bool], grid: list[float]) -> list[float]:
    """Pure-Python Kaplan-Meier survival estimate at each grid time point (years)."""
    if not durations:
        return [1.0 for _ in grid]
    pairs = sorted(zip(durations, events, strict=True), key=lambda x: x[0])
    d_sorted = [p[0] for p in pairs]
    n = len(pairs)
    death_counts: dict[float, int] = collections.Counter()
    for dur, ev in pairs:
        if ev:
            death_counts[dur] += 1
    uniq_deaths = sorted(death_counts)
    surv = 1.0
    ptr = 0
    out: list[float] = []
    for t in grid:
        while ptr < len(uniq_deaths) and uniq_deaths[ptr] <= t:
            t_ev = uniq_deaths[ptr]
            at_risk = n - bisect.bisect_left(d_sorted, t_ev)
            surv *= 1.0 - death_counts[t_ev] / max(at_risk, 1)
            ptr += 1
        out.append(surv)
    return out


def lifetimes(
    sn: list[dict[str, str]],
    keys_by_q: list[set[tuple[str, str]]],
    locs: dict[tuple[str, str], int],
) -> dict[str, Any]:
    """How long functions live across quarterly scans. Identity is (file, name)."""
    sizes = [len(k) for k in keys_by_q]
    start = next((i for i, n in enumerate(sizes) if n >= 100), 0)
    dts = [date.fromisoformat(x["date"]) for x in sn]

    def yrs(a: int, b: int) -> float:
        return (dts[b] - dts[a]).days / 365.25

    first: dict[tuple[str, str], int] = {}
    last: dict[tuple[str, str], int] = {}
    for i in range(start, len(keys_by_q)):
        for k in keys_by_q[i]:
            first.setdefault(k, i)
            last[k] = i
    n = len(keys_by_q)
    groups: dict[str, list[tuple[float, bool]]] = {"born": [], "initial": []}
    died: list[tuple[float, tuple[str, str], int, int, str]] = []
    for k, f in first.items():
        alive = last[k] == n - 1
        dur = yrs(f, n - 1) if alive else yrs(f, last[k] + 1)
        g = "initial" if f == start else "born"
        groups[g].append((dur, not alive))
        if not alive:
            died.append((dur, k, f, last[k] + 1, g))
    obs_years = yrs(start, n - 1)
    grid = [round(0.25 * j, 2) for j in range(0, int(obs_years / 0.25) + 1)]
    out: dict[str, Any] = {
        "since": sn[start]["label"],
        "years_observed": obs_years,
        "grid": grid,
        "curves": {},
        "survive": {},
        "counts": {},
    }
    for g, v in groups.items():
        if len(v) < 50 or obs_years <= 0:
            continue
        sv = km([d for d, _ in v], [e for _, e in v], grid)
        out["curves"][g] = sv
        out["counts"][g] = {
            "functions": len(v),
            "died": sum(1 for _, e in v if e),
            "alive": sum(1 for _, e in v if not e),
        }
        out["survive"][g] = {str(y): (sv[grid.index(float(y))] if float(y) in grid else None) for y in (1, 2, 5, 10)}
        below = [t for t, sval in zip(grid, sv, strict=True) if sval <= 0.5]
        out["counts"][g]["median_years"] = below[0] if below else None
    died.sort(reverse=True)
    out["longest_died"] = [
        {
            "function": k[1],
            "file": k[0],
            "years": round(d, 1),
            "born": sn[f]["label"] if g == "born" else "before " + sn[start]["label"],
            "died": sn[dq]["label"],
            "at_least": g == "initial",
        }
        for d, k, f, dq, g in died[:8]
    ]
    old = sorted(((locs.get(k, 0), k) for k, f in first.items() if f == start and last[k] == n - 1), reverse=True)[:8]
    out["oldest_alive"] = [{"function": k[1], "file": k[0], "lines": lines} for lines, k in old]
    out["initial_still_alive"] = sum(1 for k, f in first.items() if f == start and last[k] == n - 1)
    out["alive_now"] = len(keys_by_q[-1])
    out["alive_now_older_than_observed"] = out["initial_still_alive"] / max(len(keys_by_q[-1]), 1)
    ages = [yrs(f, n - 1) for k, f in first.items() if last[k] == n - 1]
    out["median_age_alive_years"] = float(statistics.median(ages)) if ages else None
    return out


def language_mix(rows: list[dict[str, tuple[int, int]]]) -> dict[str, Any] | None:
    """Share of code lines (and files) per language at each scan: 8 largest today, rest grouped."""
    if not rows or not rows[-1]:
        return None
    last = rows[-1]
    order = sorted(last, key=lambda k: -last[k][1])
    keep = [k for k in order if last[k][1] > 0][:8]
    if not keep:
        return None
    labels = [*keep, "other"]
    lines = {k: [r.get(k, (0, 0))[1] for r in rows] for k in keep}
    files = {k: [r.get(k, (0, 0))[0] for r in rows] for k in keep}
    lines["other"] = [sum(v[1] for kk, v in r.items() if kk not in keep) for r in rows]
    files["other"] = [sum(v[0] for kk, v in r.items() if kk not in keep) for r in rows]
    tot = [max(sum(lines[k][i] for k in labels), 1) for i in range(len(rows))]
    first_i = next((i for i, t in enumerate(tot) if t > 1000), 0)
    shift = sorted(
        ((lines[k][-1] / tot[-1] - lines[k][first_i] / tot[first_i], k) for k in keep),
        key=lambda x: -abs(x[0]),
    )[:3]
    return {
        "labels": labels,
        "lines": lines,
        "files": files,
        "biggest_shifts": [
            {"language": k, "from": lines[k][first_i] / tot[first_i], "to": lines[k][-1] / tot[-1]} for _, k in shift
        ],
    }


def archetypes(
    arch_f: list[dict[tuple[str, str], str]],
    arch_c: list[dict[str, str]],
    edited_by_q: list[set[tuple[str, str]]],
) -> dict[str, Any]:
    """Function archetypes now, over time, and 1-year retention for edited vs unedited functions and files."""
    defs: dict[str, str] = {**_OLDER_ARCHETYPE_DEFS, **FUNCTION_ARCHETYPE_DEFINITIONS}
    n = len(arch_f)
    last = collections.Counter(arch_f[-1].values())
    total = sum(last.values()) or 1
    order = [k for k, _ in last.most_common()]
    keep = order[:8]
    series: dict[str, list[int]] = {k: [sum(1 for v in arch_f[i].values() if v == k) for i in range(n)] for k in keep}
    series["Other types"] = [len(arch_f[i]) - sum(series[k][i] for k in keep) for i in range(n)]
    now = [
        {
            "label": k,
            "count": last[k],
            "share": last[k] / total,
            "meaning": defs.get(k, "no written definition for this label"),
        }
        for k in order
    ]
    lag = 4

    def _retention(maps: list[dict[Any, str]], is_edited: Any, min_n: int) -> dict[str, Any]:
        ed_same = ed_tot = un_same = un_tot = 0
        trans: collections.Counter[tuple[str, str]] = collections.Counter()
        for i in range(0, n - lag):
            a, b = maps[i], maps[i + lag]
            if len(a) < min_n:
                continue
            edited: set[tuple[str, str]] = (
                set().union(*edited_by_q[i : i + lag]) if i + lag <= len(edited_by_q) else set()
            )
            edp = {k[0] for k in edited}
            for k, v in a.items():
                w = b.get(k)
                if w is None:
                    continue
                if is_edited(k, edited, edp):
                    ed_tot += 1
                    ed_same += int(v == w)
                    if v != w:
                        trans[(v, w)] += 1
                else:
                    un_tot += 1
                    un_same += int(v == w)
        return {
            "edited_kept": ed_same / ed_tot if ed_tot else None,
            "edited_n": ed_tot,
            "unedited_kept": un_same / un_tot if un_tot else None,
            "unedited_n": un_tot,
            "transitions": [{"from": a, "to": b, "count": c} for (a, b), c in trans.most_common(6)],
        }

    ret_f = _retention(arch_f, lambda k, ed, _edp: k in ed, 1000)
    ret_c = _retention(arch_c, lambda k, _ed, edp: k in edp, 100)
    return {
        "definitions_source": "gitgalaxy.standards.analysis_lens.FUNCTION_ARCHETYPE_DEFINITIONS",
        "now": now,
        "mix": {"labels": list(series), "series": series},
        "retention_function": ret_f,
        "retention_file": ret_c,
        "years": lag / 4,
        "label_note": (
            "Labels are the engine's function archetypes; scans made by an older engine can carry older names. "
            "File-level file_cluster_N and unvalidated repo labels are intentionally withheld."
        ),
    }


def hubs(
    sn: list[dict[str, str]],
    fan: list[dict[str, tuple[int, float, str]]],
    first: dict[tuple[str, str], int],
    repo: Path | None = None,
    lang: str = "c",
) -> dict[str, Any]:
    """Hubs by callers (fan-in) and by centrality (PageRank), tracked by function NAME across moves."""
    n = len(fan)
    d_last = date.fromisoformat(sn[-1]["date"])
    first_name: dict[str, int] = {}
    for (_path, nm), f in first.items():
        first_name[nm] = min(f, first_name.get(nm, f))
    first_idx = min(first_name.values()) if first_name else 0

    def _top(fm: dict[str, tuple[int, float, str]], which: int, m: int) -> list[str]:
        if which == 0:
            return [k for k, _ in sorted(fm.items(), key=lambda kv: -kv[1][0])[:m]]
        return [k for k, _ in sorted(fm.items(), key=lambda kv: -kv[1][1])[:m]]

    def _row(nm: str, which: int) -> dict[str, Any]:
        f = first_name.get(nm, n - 1)
        v = fan[-1][nm]
        return {
            "function": nm,
            "file": v[2],
            "callers": int(v[0]),
            "centrality": float(v[1]),
            "age_years": round((d_last - date.fromisoformat(sn[f]["date"])).days / 365.25, 1),
            "since_first_scan": f == first_idx,
            "spark": [fan[i].get(nm, (0, 0.0, ""))[which] for i in range(n)],
            "spark_callers": [fan[i].get(nm, (0, 0.0, ""))[0] for i in range(n)],
        }

    now = {
        "callers": [_row(k, 0) for k in _top(fan[-1], 0, 10)],
        "centrality": [_row(k, 1) for k in _top(fan[-1], 1, 10)],
    }
    both = {r["function"] for r in now["callers"]} & {r["function"] for r in now["centrality"]}
    persist: dict[str, dict[str, Any]] = {}
    for lag, lab in ((4, "1 year"), (20, "5 years")):
        for which, kind in ((0, "callers"), (1, "centrality")):
            inc: list[float] = []
            sur: list[float] = []
            for i in range(0, n - lag):
                if len(fan[i]) < 1000:
                    continue
                a_set = set(_top(fan[i], which, max(int(len(fan[i]) * 0.01), 1)))
                b_set = set(_top(fan[i + lag], which, max(int(len(fan[i + lag]) * 0.05), 1)))
                alive = a_set & set(fan[i + lag])
                inc.append(len(a_set & b_set) / len(a_set))
                sur.append(len(a_set & b_set) / max(len(alive), 1))
            if inc:
                persist[f"{kind}_{lab}"] = {
                    "including_removed": sum(inc) / len(inc),
                    "among_survivors": sum(sur) / len(sur),
                    "n": len(inc),
                }

    now100 = set(_top(fan[-1], 0, 100))
    peak: dict[str, tuple[int, int, str]] = {}
    for i in range(n):
        for nm, v in fan[i].items():
            if v[0] > peak.get(nm, (0, 0, ""))[0]:
                peak[nm] = (v[0], i, v[2])
    former: list[dict[str, Any]] = []
    for nm, (fi, i, path) in sorted(peak.items(), key=lambda kv: -kv[1][0]):
        if nm in now100:
            continue
        former.append(
            {
                "function": nm,
                "file": path,
                "peak_callers": int(fi),
                "peak_quarter": sn[i]["label"],
                "callers_now": int(fan[-1][nm][0]) if nm in fan[-1] else None,
                "gone": nm not in fan[-1],
                "still_defined_in": None,
            }
        )
        if len(former) >= 5:
            break

    # Verify missing former hubs against `git grep` so functions in default-ignored directories
    # (e.g., `log/`, `logs/` per #8708) are not falsely reported as gone.
    for fh in former:
        if repo and fh["gone"]:
            pat = _name_call_ere(fh["function"])
            rc, grep_out = _git_stdout(repo, "grep", "-n", "-E", "-m1", pat, "HEAD")
            if rc == 0 and grep_out.strip():
                first_line = grep_out.splitlines()[0]
                if first_line.count(":") >= 2:
                    fh["still_defined_in"] = first_line.split(":")[1]

    return {
        "now": now,
        "in_both_lists": len(both),
        "persistence": persist,
        "former": former,
        "labels": [x["label"] for x in sn],
        "identity": "function name",
        "reliability": CALL_GRAPH_RELIABILITY.get(lang, "not evaluated"),
    }


def _n_functions(db_file: str) -> int:
    con = reach.open_scan_db(db_file)
    try:
        row = con.execute("SELECT count(*) FROM function_data").fetchone()
        return int(row[0]) if row else 0
    finally:
        con.close()


def scan_series(
    out: dict[str, Any],
    snaps: list[dict[str, str]],
    internal: dict[str, Any],
    repo: Path,
) -> dict[str, Any]:
    """Enrich a git-only evolution report with multi-snapshot (or single-snapshot) scan series."""
    sn = list(snaps)
    # Skip almost-empty initial scans (< 100 functions) so growth and age are not distorted.
    while len(sn) > 1 and _n_functions(sn[0]["db"]) < 100:
        sn = sn[1:]

    commits = internal["commits"]
    diff = internal["diff"]
    cat = internal["cat"]
    nf = internal["nf"]

    cts: list[int] = []
    keys_by_q: list[set[tuple[str, str]]] = []
    com_stats: list[dict[str, Any]] = []
    fan: list[dict[str, tuple[int, float, str]]] = []
    arch_f: list[dict[tuple[str, str], str]] = []
    arch_c: list[dict[str, str]] = []
    lang_rows: list[dict[str, tuple[int, int]]] = []
    last_extra: dict[str, Any] = {}
    locs: dict[tuple[str, str], int] = {}
    missing_notes: set[str] = set()

    for i, s in enumerate(sn):
        con = reach.open_scan_db(s["db"])
        try:
            files = {r[0]: r[1] for r in con.execute("SELECT id, file_path FROM file_data")}
            fc = {r[1] for r in con.execute("PRAGMA table_info(file_data)")}
            uc = {r[1] for r in con.execute("PRAGMA table_info(function_data)")}

            def sf(col: str, cols: set[str] = fc) -> str:
                return f"sum({col})" if col in cols else "0"

            def su(col: str, cols: set[str] = uc) -> str:
                return f"sum({col})" if col in cols else "0"

            keys = {(files[f], n) for f, n in con.execute("SELECT file_id, func_name FROM function_data") if f in files}
            _tl, cl, dl, pd_, fd_ = con.execute(
                f"SELECT {sf('total_loc')}, {sf('coding_loc')}, {sf('doc_loc')}, "  # noqa: S608
                f"{sf('state_planned_debt')}, {sf('state_fragile_debt')} FROM file_data"
            ).fetchone()
            has_hdr = "has_header_comment" in uc
            has_doc = "is_documented" in uc
            if not has_hdr:
                missing_notes.add("has_header_comment column absent in older scan DB (counted as unavailable)")
            nfun, hdr, docd = con.execute(
                f"SELECT count(*), {su('has_header_comment')}, {su('is_documented')} FROM function_data"  # noqa: S608
            ).fetchone()
            graph_cols = {"func_fan_in", "func_pagerank"} <= uc
            have_arch = "func_archetype" in uc
            if not graph_cols:
                missing_notes.add("func_fan_in/func_pagerank columns absent in older scan DB (hubs omitted)")
            if not have_arch:
                missing_notes.add("func_archetype column absent in older scan DB (function types omitted)")

            com_stats.append(
                {
                    "code_lines": cl or 0,
                    "comment_lines": dl or 0,
                    "planned": pd_ or 0,
                    "fragile": fd_ or 0,
                    "functions": nfun or 0,
                    "header": (hdr or 0) if has_hdr else None,
                    "documented": (docd or 0) if has_doc else None,
                }
            )

            fm: dict[str, tuple[int, float, str]] = {}
            q_fan = (
                "SELECT file_id, func_name, func_fan_in, func_pagerank FROM function_data"
                if graph_cols
                else "SELECT file_id, func_name, 0, 0 FROM function_data"
            )
            for f, nm, fi_, pr_ in con.execute(q_fan):
                if f in files:
                    cur = fm.get(nm)
                    if cur is None or (fi_ or 0) > cur[0]:
                        fm[nm] = (int(fi_ or 0), float(pr_ or 0.0), files[f])
            fan.append(fm)

            if "language" in fc:
                lang_rows.append(
                    {
                        (lg or "other"): (int(n_), int(l_ or 0))
                        for lg, n_, l_ in con.execute(
                            f"SELECT language, count(*), {sf('coding_loc')} FROM file_data GROUP BY language"  # noqa: S608
                        )
                    }
                )
            else:
                lang_rows.append({})

            af: dict[tuple[str, str], str] = {}
            if have_arch:
                for f, nm, ar in con.execute("SELECT file_id, func_name, func_archetype FROM function_data"):
                    if f in files and ar:
                        af[(files[f], nm)] = ar
            arch_f.append(af)

            if "composition_file_archetype" in fc:
                arch_c.append(
                    {
                        files[fid]: ar
                        for fid, ar in con.execute("SELECT id, composition_file_archetype FROM file_data")
                        if ar and fid in files and not str(ar).startswith("file_cluster_")
                    }
                )
            else:
                arch_c.append({})

            if i == len(sn) - 1:
                if "loc" in uc:
                    locs = {
                        (files[f], n): int(loc_ or 0)
                        for f, n, loc_ in con.execute("SELECT file_id, func_name, loc FROM function_data")
                        if f in files
                    }
                else:
                    locs = {}
                langs_c = (
                    collections.Counter(r[0] for r in con.execute("SELECT language FROM file_data") if r[0])
                    if "language" in fc
                    else collections.Counter()
                )
                pub_row = con.execute(f"SELECT {su('is_public')}, count(*) FROM function_data").fetchone()  # noqa: S608
                unref_row = con.execute(
                    "SELECT sum(func_fan_in = 0), count(*) FROM function_data"
                    if graph_cols
                    else "SELECT 0, count(*) FROM function_data"
                ).fetchone()
                last_extra = {
                    "languages": dict(langs_c.most_common(6)),
                    "files": len(files),
                    "public_share": (pub_row[0] or 0) / max(pub_row[1] or 1, 1),
                    "unreferenced_share": (unref_row[0] or 0) / max(unref_row[1] or 1, 1),
                    "graph_ok": graph_cols,
                    "archetypes_ok": have_arch and bool(af),
                }
        finally:
            con.close()

        keys_by_q.append(keys)
        cts.append(scan_time(s, repo))

    first: dict[tuple[str, str], int] = {}
    for i, keys in enumerate(keys_by_q):
        for k in keys:
            first.setdefault(k, i)
    years = sorted({sn[i]["date"][:4] for i in set(first.values())}) if first else []

    ct_sorted = sorted((c["ct"], s) for s, c in commits.items())
    ct_times = [t for t, _ in ct_sorted]

    quarters: list[dict[str, Any]] = []
    edited_by_q: list[set[tuple[str, str]]] = []
    prev: set[tuple[str, str]] | None = None
    for i, s in enumerate(sn):
        keys = keys_by_q[i]
        q: dict[str, Any] = {"label": s["label"], "date": s["date"], "functions": len(keys)}
        cnt = collections.Counter(sn[first[k]]["date"][:4] for k in keys)
        q["cohorts"] = {y: cnt.get(y, 0) for y in years}
        if prev is not None:
            lo, hi = cts[i - 1], cts[i]
            names_prev = collections.Counter(k[1] for k in prev)
            names_now = collections.Counter(k[1] for k in keys)
            q["births_new_code"] = sum(1 for k in keys - prev if k[1] not in names_prev)
            q["births_moved"] = sum(1 for k in keys - prev if k[1] in names_prev)
            q["deaths_removed"] = sum(1 for k in prev - keys if k[1] not in names_now)
            q["deaths_moved"] = sum(1 for k in prev - keys if k[1] in names_now)
            edited: set[tuple[str, str]] = set()
            e_cnt: collections.Counter[str] = collections.Counter()
            for _t, csha in ct_sorted[bisect.bisect_right(ct_times, lo) : bisect.bisect_right(ct_times, hi)]:
                g = CAT_GROUP.get(
                    cat[csha], "fixes" if cat[csha].startswith("fix") else ("organic" if cat[csha] != "none" else None)
                )
                if g:
                    e_cnt[g] += nf[csha]
                    edited.update((str(fp), str(fn)) for fp, fn in diff[csha]["funcs"])
            for g in GROUPS:
                q["edits_" + g] = e_cnt[g]
            edited_by_q.append(edited)
            q["edited_functions"] = len(edited & keys)
            recent = set().union(*edited_by_q[-4:]) if len(edited_by_q) >= 4 else None
            old_keys = keys & keys_by_q[i - 4] if i >= 4 else None
            q["untouched_4q_share"] = (
                (1.0 - len(recent & old_keys) / max(len(old_keys), 1)) if recent is not None and old_keys else None
            )
            q["partial"] = (cts[i] - cts[i - 1]) < 60 * 86400
        prev = keys
        quarters.append(q)

    for q, cs in zip(quarters, com_stats, strict=True):
        kloc = max(cs["code_lines"], 1) / 1000.0
        q["comments"] = {
            "density": cs["comment_lines"] / max(cs["code_lines"], 1),
            "planned_per_kloc": cs["planned"] / kloc,
            "fragile_per_kloc": cs["fragile"] / kloc,
            "header_share": (cs["header"] / cs["functions"]) if cs["functions"] and cs["header"] is not None else None,
            "documented_share": (cs["documented"] / cs["functions"])
            if cs["functions"] and cs["documented"] is not None
            else None,
        }

    out["mode"] = "scans"
    out["quarters"] = quarters
    out["cohort_years"] = years
    out["lifetimes"] = lifetimes(sn, keys_by_q, locs) if len(sn) >= 2 else None
    out["languages"] = language_mix(lang_rows)
    out["hubs"] = hubs(sn, fan, first, repo=repo, lang=out["lang"]) if last_extra.get("graph_ok") and fan[-1] else None
    out["archetypes"] = archetypes(arch_f, arch_c, edited_by_q) if last_extra.get("archetypes_ok") else None
    out["current_extra"] = last_extra
    out["current_extra"]["top_dirs"] = [
        {"dir": d, "functions": c}
        for d, c in collections.Counter("/".join(k[0].split("/")[:2]) for k in keys_by_q[-1]).most_common(8)
    ]
    out["current_extra"]["largest_functions"] = [
        {"function": k[1], "file": k[0], "lines": lines}
        for lines, k in sorted(((locs.get(k, 0), k) for k in keys_by_q[-1]), reverse=True)[:5]
    ]
    out["scan_notes"] = sorted(missing_notes)
    out["call_graph_reliability"] = CALL_GRAPH_RELIABILITY.get(out["lang"], "not evaluated")
    return out
