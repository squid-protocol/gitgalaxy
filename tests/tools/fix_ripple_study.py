#!/usr/bin/env python3
"""Fix history vs call graph (#8958): a rerunnable study, C, Go and Java.

    python tests/tools/fix_ripple_study.py run --manifest docs/research/fix_ripple_manifest.json \
        --corpora ../fix-ripple-corpora --out /tmp/gitgalaxy-scratch/claude/fix_ripple.json [--drop-noise] [--only NAME]
    python tests/tools/fix_ripple_study.py analyze --repo PATH --db SCAN_DB --name NAME --out OUT.json
    python tests/tools/fix_ripple_study.py check RESULTS.json      # exit 1 when a hypothesis verdict differs from the recorded one

Hypotheses and decision rules: docs/research/fix-ripple-preregistration.md (committed before this code). Research only: it reads public
repositories and writes a results file; it changes no engine output and no score, and an association here is never a risk claim.

Method. Graph = `function_data` + resolved `fcall_data` rows of a galaxyscope scan (GITGALAXY_DISABLE_GIT_HISTORY=1 in the child only).
Fixes = commit subjects matched by keyword (defs orig / B / D). Touches = git hunk-header function names mapped to `function_data` by
(path, name); a name that is not unique in its file is dropped. Lift = observed / Poisson-predicted touches (size model on log(1+LOC),
log(1+complexity)). Standard library only (the original used numpy and networkx; neither is a project dependency). Functions are sorted
and the bootstrap seeded, so a rerun at the same engine SHA and repository SHA is byte-identical. Verdicts are decided on unrounded
values; the results file is rounded.

`--drop-noise` removes test / doc / vendored directories from a COPY before the scan (history is still read from the original). It changes
the graph, so it is off by default and recorded in the results JSON next to every number.

Go and Java attribution: git's builtin `golang` / `java` diff drivers name the function, `LANGS` holds the per-language name rule (`--lang`,
manifest `lang`).

Distance (H5): pairs of functions changed together in one def-B commit (a commit naming more than `MAX_PAIR_FUNCS` functions is
skipped), and the share within `MAX_HOPS` undirected call hops, against three nulls that replace one member of the pair with
another fix-touched function: `repo` (any), `dir` (the replaced member's directory; its file for a same-file pair; the
pre-registered null) and `dir_size` (`dir`, with LOC+1 within a factor of `SIZE_FACTOR`). Each null is the exact expectation
over its candidates and both replaced sides, so there is no sampling.

Not in this slice: Kotlin / C# attribution, bug-introducing commits.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(
    0, str(REPO_ROOT)
)  # before any gitgalaxy import, so a shared venv's editable install of another checkout never runs

SINCE = "2021-01-01"
BOOTSTRAP = 500
SEED = 8958
DEFS = ("orig", "B", "D")
MAX_HOPS = 2
MAX_PAIR_FUNCS = 12
MIN_PAIRS = 100
H5_LIFT = 1.5
SIZE_FACTOR = 2
NULLS = ("repo", "dir", "dir_size")
CONFIDENT_STEPS = ("class", "qualified", "typed", "file", "import", "unique", "proximate")
NOISE_DIRS = frozenset(
    {"test", "tests", "doc", "docs", "vendor", "third_party", "thirdparty", "deps", "contrib", "examples", "fuzz"}
)

_MEM = r"overflow|leak|uaf|use-after-free|heap|stack|memory|oob|out-of-bounds"
_ORIG = re.compile(r"fix|bug|cve|crash|" + _MEM, re.I)
_B_POS = re.compile(r"fix|bug|regression", re.I)
_B_NEG = re.compile(_MEM, re.I)
_LIFECYCLE = re.compile(r"(^|_)(free|close|destroy|release|cleanup|dispose|deinit|fini|shutdown|teardown)(_|$)", re.I)
_HUNK = re.compile(r"^@@ [^@]*@@ ?(.*)$")
_IDENT_CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")


def fix_flags(subject: str) -> dict[str, bool]:
    return {
        "orig": bool(_ORIG.search(subject)),
        "B": bool(_B_POS.search(subject)) and not _B_NEG.search(subject),
        "D": True,
    }


def hunk_name(context: str) -> str | None:
    """The function a C hunk header names: the first identifier followed by `(`. C only: for Go (`func (r *T) m(`) it returns `func`."""
    m = _IDENT_CALL.search(context)
    return m.group(1) if m else None


_GO_FUNC = re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)")
_JAVA_CALL = re.compile(r"([A-Za-z_$][\w$]*)\s*(?:<[^()]*>\s*)?\(")
_JAVA_NOT_NAMES = frozenset({"if", "for", "while", "switch", "catch", "synchronized", "return", "new", "super", "this"})


def go_hunk_name(context: str) -> str | None:
    """The function a Go hunk header names: `func name(` or `func (r *T) name(` (the receiver is skipped)."""
    m = _GO_FUNC.match(context.strip())
    return m.group(1) if m else None


def java_hunk_name(context: str) -> str | None:
    """The method a Java hunk header names: the identifier before the first `(`. A class or field line has none (dropped)."""
    m = _JAVA_CALL.search(context)
    return m.group(1) if m and m.group(1) not in _JAVA_NOT_NAMES else None


# lang -> (git pathspecs, git builtin diff driver per pattern, name rule). The driver is forced through a throwaway attributes file,
# so a repository's own .gitattributes never changes what a hunk header says.
LANGS: dict[str, tuple[tuple[str, ...], dict[str, str], Callable[[str], str | None]]] = {
    "c": (("*.c", "*.h"), {"*.c": "cpp", "*.h": "cpp"}, hunk_name),
    "go": (("*.go",), {"*.go": "golang"}, go_hunk_name),
    "java": (("*.java",), {"*.java": "java"}, java_hunk_name),
}


Commit = tuple[dict[str, bool], set[tuple[str, str]]]  # (fix flags, the (path, function name) keys its hunks name)


def mine_commits(repo: Path, since: str = SINCE, exts: tuple[str, ...] | None = None, lang: str = "c") -> list[Commit]:
    """One entry per non-merge commit for one language profile (`LANGS`)."""
    if lang not in LANGS:
        raise SystemExit(f"unknown lang {lang!r}: one of {sorted(LANGS)}")
    pathspecs, drivers, namer = LANGS[lang]
    with tempfile.TemporaryDirectory() as td:
        attrs = Path(td) / "attributes"
        attrs.write_text("".join(f"{k} diff={v}\n" for k, v in drivers.items()), encoding="utf-8")
        out = _git_log(repo, since, exts or pathspecs, attrs)
    commits: list[Commit] = []
    for chunk in out.split("\x01")[1:]:
        head, _, body = chunk.partition("\n")
        flags = fix_flags(head.partition("\x02")[2])
        seen: set[tuple[str, str]] = set()
        path = ""
        for line in body.splitlines():
            if line.startswith("+++ b/"):
                path = line[6:]
            elif line.startswith("@@"):
                m = _HUNK.match(line)
                name = namer(m.group(1)) if m else None
                if name and path:
                    seen.add((path, name))
        commits.append((flags, seen))
    return commits


def touches_of(commits: list[Commit]) -> dict[str, dict[tuple[str, str], int]]:
    """{definition: {(path, function name): number of distinct commits touching it}}."""
    touches: dict[str, dict[tuple[str, str], int]] = {d: {} for d in DEFS}
    for flags, seen in commits:
        for d in DEFS:
            if flags[d]:
                for key in seen:
                    touches[d][key] = touches[d].get(key, 0) + 1
    return touches


def mine_touches(
    repo: Path, since: str = SINCE, exts: tuple[str, ...] | None = None, lang: str = "c"
) -> dict[str, dict[tuple[str, str], int]]:
    """`touches_of(mine_commits(...))`."""
    return touches_of(mine_commits(repo, since, exts, lang))


def _git_log(repo: Path, since: str, exts: tuple[str, ...], attrs: Path) -> str:
    return subprocess.run(
        [
            "git",
            "-c",
            f"core.attributesFile={attrs}",
            "-C",
            str(repo),
            "log",
            "--no-merges",
            f"--since={since}",
            "--no-color",
            "-U0",
            "--format=%x01%H%x02%s",
            "--",
            *exts,
        ],
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8", "replace")


def load_graph(db: Path, strip: str = "") -> list[dict]:
    """One dict per function: id, path, name, loc, cx, fan_in, fan_out (distinct resolved callers / callees, self-calls dropped)
    and nbr (the ids on either end of those edges)."""
    con = sqlite3.connect(str(db))
    try:
        rows = con.execute(
            "SELECT f.id, fd.file_path, f.func_name, f.loc, f.complexity FROM function_data f JOIN file_data fd ON f.file_id = fd.id"
        ).fetchall()
        marks = ",".join("?" * len(CONFIDENT_STEPS))
        edges = con.execute(
            f"SELECT DISTINCT src_func_id, dst_func_id FROM fcall_data WHERE dst_func_id IS NOT NULL AND src_func_id IS NOT NULL "
            f"AND step IN ({marks})",
            CONFIDENT_STEPS,
        ).fetchall()
    finally:
        con.close()
    fin: dict[int, int] = {}
    fout: dict[int, int] = {}
    nbr: dict[int, set[int]] = {}
    for s, d in edges:
        if s == d:
            continue
        fout[s] = fout.get(s, 0) + 1
        fin[d] = fin.get(d, 0) + 1
        nbr.setdefault(s, set()).add(d)
        nbr.setdefault(d, set()).add(s)
    funcs = []
    for fid, path, name, loc, cx in rows:
        p = (path or "").replace("\\", "/")
        if strip and p.startswith(strip):
            p = p[len(strip) :].lstrip("/")
        funcs.append(
            {
                "id": fid,
                "nbr": nbr.get(fid, set()),
                "path": p,
                "name": name,
                "loc": loc or 0,
                "cx": cx or 0,
                "fan_in": fin.get(fid, 0),
                "fan_out": fout.get(fid, 0),
            }
        )
    # scan row order varies between runs, and the seeded bootstrap draws by position
    funcs.sort(key=lambda f: (f["path"], f["name"] or "", f["loc"], f["cx"]))
    return funcs


def attach(funcs: list[dict], touches: dict[str, dict[tuple[str, str], int]]) -> list[dict]:
    """Add `t_<def>` counts; a (path, name) held by more than one function is ambiguous and dropped."""
    count: dict[tuple[str, str], int] = {}
    for f in funcs:
        count[(f["path"], f["name"])] = count.get((f["path"], f["name"]), 0) + 1
    kept = [f for f in funcs if count[(f["path"], f["name"])] == 1]
    for f in kept:
        for d in DEFS:
            f["t_" + d] = touches[d].get((f["path"], f["name"]), 0)
    return kept


def co_change_pairs(funcs: list[dict], commits: list[Commit], d: str = "B") -> list[tuple[int, int]]:
    """Index pairs into `funcs` (the `attach` output) of functions changed together in one commit of definition `d`. Each
    unordered pair counts once per commit; a commit naming more than `MAX_PAIR_FUNCS` of these functions is skipped."""
    index = {(f["path"], f["name"]): i for i, f in enumerate(funcs)}
    pairs: list[tuple[int, int]] = []
    for flags, keys in commits:
        if not flags[d]:
            continue
        hit = sorted(index[k] for k in keys if k in index)
        if len(hit) <= MAX_PAIR_FUNCS:
            pairs.extend((a, b) for n, a in enumerate(hit) for b in hit[n + 1 :])
    return pairs


def _reach(start: int, adj: dict[int, set[int]]) -> set[int]:
    """Function ids within `MAX_HOPS` undirected hops of `start`; any function may be the one in between."""
    seen = frontier = {start}
    for _ in range(MAX_HOPS):
        frontier = {m for n in frontier for m in adj.get(n, ())} - seen
        seen = seen | frontier
    return seen


def distance_nulls(funcs: list[dict], pairs: list[tuple[int, int]]) -> dict:
    """Observed share of `pairs` within `MAX_HOPS` hops against each of `NULLS`. A pair's null probability is the mean, over the
    sides that have a candidate, of the share of candidates within reach of the member that stays. A pair with no candidate on
    either side is left out of that null, so `observed` and `null` are always over the same `pairs`. `funcs` is the `attach`
    output: a function it dropped can still be the one in between (it is named in its neighbours' `nbr`)."""
    adj: dict[int, set[int]] = {}
    for f in funcs:
        for m in f["nbr"]:
            adj.setdefault(f["id"], set()).add(m)
            adj.setdefault(m, set()).add(f["id"])
    pool = [f for f in funcs if f["t_B"] > 0]
    by_dir: dict[str, list[dict]] = {}
    by_file: dict[str, list[dict]] = {}
    for f in pool:
        by_file.setdefault(f["path"], []).append(f)
        by_dir.setdefault(os.path.dirname(f["path"]), []).append(f)
    everywhere = {f["id"] for f in pool}
    reaches: dict[int, set[int]] = {}
    candidates: dict[tuple[int, bool], dict[str, set[int]]] = {}

    def reach(fid: int) -> set[int]:
        if fid not in reaches:
            reaches[fid] = _reach(fid, adj)
        return reaches[fid]

    def replacements(gone: int, same_file: bool) -> dict[str, set[int]]:
        if (gone, same_file) not in candidates:
            path = funcs[gone]["path"]
            near = by_file.get(path, []) if same_file else by_dir.get(os.path.dirname(path), [])
            size = funcs[gone]["loc"] + 1
            candidates[gone, same_file] = {
                "repo": everywhere,
                "dir": {f["id"] for f in near},
                "dir_size": {
                    f["id"] for f in near if f["loc"] + 1 <= SIZE_FACTOR * size and size <= SIZE_FACTOR * (f["loc"] + 1)
                },
            }
        return candidates[gone, same_file]

    total = {k: [0, 0.0, 0.0] for k in NULLS}  # pairs, observed, null
    for a, b in pairs:
        ends = (funcs[a]["id"], funcs[b]["id"])
        hit = float(ends[1] in reach(ends[0]))
        same_file = funcs[a]["path"] == funcs[b]["path"]
        probs: dict[str, list[float]] = {k: [] for k in NULLS}
        for kept, gone in ((a, b), (b, a)):
            near_kept = reach(funcs[kept]["id"])
            for kind, cands in replacements(gone, same_file).items():
                own = [e for e in ends if e in cands]  # the pair's members are never their own replacement
                n = len(cands) - len(own)
                if n:
                    probs[kind].append((len(cands & near_kept) - sum(e in near_kept for e in own)) / n)
        for kind, ps in probs.items():
            if ps:
                total[kind][0] += 1
                total[kind][1] += hit
                total[kind][2] += sum(ps) / len(ps)
    out: dict = {"pairs": len(pairs), "nulls": {}}
    for kind, (n, obs, null) in total.items():
        out["nulls"][kind] = {
            "pairs": n,
            "observed": obs / n if n else None,
            "null": null / n if n else None,
            "lift": obs / null if null > 0 else None,
        }
    return out


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[piv] = m[piv], m[c]
        if abs(m[c][c]) < 1e-12:
            m[c][c] = 1e-12
        for r in range(n):
            if r != c:
                k = m[r][c] / m[c][c]
                for j in range(c, n + 1):
                    m[r][j] -= k * m[c][j]
    return [m[i][n] / m[i][i] for i in range(n)]


def poisson_predict(funcs: list[dict], key: str) -> list[float]:
    """Predicted touches per function from an IRLS Poisson fit on [1, log(1+LOC), log(1+complexity)]."""
    x = [(1.0, math.log1p(f["loc"]), math.log1p(f["cx"])) for f in funcs]
    y = [f[key] for f in funcs]
    mean = max(sum(y) / max(len(y), 1), 1e-9)
    beta = [math.log(mean), 0.0, 0.0]
    for _ in range(30):
        eta = [max(min(sum(bj * xj for bj, xj in zip(beta, r, strict=True)), 20.0), -20.0) for r in x]
        mu = [math.exp(e) for e in eta]
        hess = [[1e-8 if i == j else 0.0 for j in range(3)] for i in range(3)]
        grad = [0.0] * 3
        for r, yi, mi in zip(x, y, mu, strict=True):
            for i in range(3):
                grad[i] += r[i] * (yi - mi)
                for j in range(3):
                    hess[i][j] += mi * r[i] * r[j]
        step = _solve(hess, grad)
        beta = [bi + si for bi, si in zip(beta, step, strict=True)]
        if max(abs(s) for s in step) < 1e-8:
            break
    return [math.exp(max(min(sum(bj * xj for bj, xj in zip(beta, r, strict=True)), 20.0), -20.0)) for r in x]


def _ranks(v: list[float]) -> list[float]:
    order = sorted(range(len(v)), key=lambda i: v[i])
    rank = [0.0] * len(v)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            rank[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return rank


def _resid(y: list[float], cols: list[list[float]]) -> list[float]:
    n = len(y)
    x = [[1.0, cols[0][i], cols[1][i]] for i in range(n)]
    a = [[sum(r[i] * r[j] for r in x) + (1e-9 if i == j else 0.0) for j in range(3)] for i in range(3)]
    b = [sum(r[i] * yi for r, yi in zip(x, y, strict=True)) for i in range(3)]
    beta = _solve(a, b)
    return [yi - sum(bj * xj for bj, xj in zip(beta, r, strict=True)) for r, yi in zip(x, y, strict=True)]


def partial_spearman(x: list[float], y: list[float], ctrl1: list[float], ctrl2: list[float]) -> float:
    """Spearman correlation of x and y after removing the (rank) linear effect of two controls."""
    c = [_ranks(ctrl1), _ranks(ctrl2)]
    rx, ry = _resid(_ranks(x), c), _resid(_ranks(y), c)
    num = sum(a * b for a, b in zip(rx, ry, strict=True))
    den = math.sqrt(sum(a * a for a in rx) * sum(b * b for b in ry))
    return num / den if den else 0.0


def groups(f: dict) -> list[str]:
    out = []
    if f["fan_in"] < 8 and f["fan_out"] >= 8:
        out.append("orchestrator")
    if _LIFECYCLE.search(f["name"] or "") and f["fan_in"] >= 8:
        out.append("lifecycle")
    deg = f["fan_in"] + f["fan_out"]
    if deg:
        ratio = f["fan_in"] / deg
        if ratio < 0.2:
            out.append("consumer")
        elif ratio > 0.8:
            out.append("producer")
    return out


def _lift(pairs: list[tuple[float, float]]) -> float | None:
    pred = sum(p for _, p in pairs)
    return sum(o for o, _ in pairs) / pred if pred > 0 else None


def _ci(strata: list[list[tuple[float, float]]], rng: random.Random) -> list[float | None]:
    """Within-stratum bootstrap of the pooled lift: 2.5th and 97.5th percentile."""
    strata = [s for s in strata if s]
    if not strata:
        return [None, None]
    vals = []
    for _ in range(BOOTSTRAP):
        obs = pred = 0.0
        for s in strata:
            n = len(s)
            for _i in range(n):
                o, p = s[rng.randrange(n)]
                obs += o
                pred += p
        vals.append(obs / pred if pred > 0 else 0.0)
    vals.sort()
    return [vals[int(0.025 * BOOTSTRAP)], vals[int(0.975 * BOOTSTRAP) - 1]]


def repo_pairs(funcs: list[dict], d: str) -> dict[str, list[tuple[float, float]]]:
    pred = poisson_predict(funcs, "t_" + d)
    out: dict[str, list[tuple[float, float]]] = {"all": []}
    for f, p in zip(funcs, pred, strict=True):
        pair = (float(f["t_" + d]), p)
        for g in groups(f):
            out.setdefault(g, []).append(pair)
    return out


def summarize(repos: dict[str, list[dict]], commits: dict[str, list[Commit]] | None = None) -> dict:
    """Per-repo and pooled lifts for each definition, plus H3 per repo. `repos` maps name to attached function dicts; `commits`
    (name to `mine_commits` output) adds the H5 distance nulls."""
    rng = random.Random(SEED)
    res: dict = {"repos": {}, "pooled": {}}
    pooled: dict[str, dict[str, list[list[tuple[float, float]]]]] = {d: {} for d in DEFS}
    for name in sorted(repos):
        funcs = repos[name]
        entry: dict = {
            "functions": len(funcs),
            "touches": {d: sum(f["t_" + d] for f in funcs) for d in DEFS},
            "lift": {},
        }
        for d in DEFS:
            per = repo_pairs(funcs, d)
            entry["lift"][d] = {}
            for g, pairs in sorted(per.items()):
                if g == "all":
                    continue
                lift = _lift(pairs)
                entry["lift"][d][g] = {"n": len(pairs), "lift": lift, "ci": _ci([pairs], rng)}
                pooled[d].setdefault(g, []).append(pairs)
        active = [f for f in funcs if f["fan_out"] or f["fan_in"]]
        entry["h3_partial_spearman"] = (
            partial_spearman(
                [f["fan_out"] for f in active],
                [f["t_B"] for f in active],
                [f["loc"] for f in active],
                [f["cx"] for f in active],
            )
            if len(active) > 5
            else None
        )
        if commits is not None:
            entry["h5"] = distance_nulls(funcs, co_change_pairs(funcs, commits[name]))
        res["repos"][name] = entry
    for d in DEFS:
        res["pooled"][d] = {}
        for g in sorted(pooled[d]):
            strata = pooled[d][g]
            flat = [p for s in strata for p in s]
            lift = _lift(flat)
            res["pooled"][d][g] = {"n": len(flat), "lift": lift, "ci": _ci(strata, rng)}
    res["verdicts"] = verdicts(res)  # before rounding: 1.495 is not >= 1.5
    return _rounded(res)


def _rounded(value, places: int = 2):
    """The output form of a results tree: lifts, CIs and correlations to 2 places, `observed` / `null` shares to 4."""
    if isinstance(value, dict):
        return {k: _rounded(v, 4 if k in ("observed", "null") else 2) for k, v in value.items()}
    if isinstance(value, list):
        return [_rounded(v, places) for v in value]
    return round(value, places) if isinstance(value, float) else value


def _excl1(cell: dict | None) -> bool:
    return bool(cell and cell["ci"][0] is not None and (cell["ci"][0] > 1 or cell["ci"][1] < 1))


def verdicts(res: dict) -> dict:
    """The pre-registered decision rules (docs/research/fix-ripple-preregistration.md), def B, on whatever repositories were run."""
    repos = res["repos"]
    n = len(repos)
    orch = {r: e["lift"]["B"].get("orchestrator") for r, e in repos.items()}
    pooled = res["pooled"]["B"]
    h1_pooled = bool(
        pooled.get("orchestrator")
        and pooled["orchestrator"]["lift"]
        and _excl1(pooled["orchestrator"])
        and pooled["orchestrator"]["lift"] > 1
    )
    h1_repos = sum(1 for c in orch.values() if _excl1(c) and c["lift"] > 1)
    h3_pos = sum(1 for e in repos.values() if (e["h3_partial_spearman"] or 0) > 0)
    cons, prod = pooled.get("consumer"), pooled.get("producer")
    # pre-registered: consumer CI above 1 and producer CI below 1, or the two CIs do not overlap (consumer higher)
    h4 = bool(
        cons
        and prod
        and cons["lift"]
        and prod["lift"]
        and ((cons["ci"][0] > 1 and prod["ci"][1] < 1) or cons["ci"][0] > prod["ci"][1])
    )
    h4_repos = sum(
        1
        for e in repos.values()
        if e["lift"]["B"].get("consumer")
        and e["lift"]["B"].get("producer")
        and (e["lift"]["B"]["consumer"]["lift"] or 0) > (e["lift"]["B"]["producer"]["lift"] or 0)
    )
    life = pooled.get("lifecycle")
    out = {
        "H1": {
            "pooled": "pass" if h1_pooled else "fail",
            "repos_ci_excl_1": h1_repos,
            "of": n,
            "per_repo_majority": "pass" if n and h1_repos * 2 > n else "fail",
        },
        "H2": {"pooled": "pass" if _excl1(life) and life["lift"] > 1 else "fail"},
        "H3": {"positive_repos": h3_pos, "of": n, "verdict": "pass" if n and h3_pos * 2 > n else "fail"},
        "H4": {"pooled": "pass" if h4 else "fail", "consumer_gt_producer_repos": h4_repos, "of": n},
    }
    if any("h5" in e for e in repos.values()):
        out["H5"] = _h5_verdict(repos, "dir")
        out["H5_size_matched"] = _h5_verdict(repos, "dir_size")  # secondary: not pre-registered
    return out


def _h5_verdict(repos: dict, kind: str) -> dict:
    """Majority of the repositories with at least `MIN_PAIRS` matched pairs have lift >= `H5_LIFT` against null `kind`. A null
    share of 0 with a pair observed within reach has no finite lift but is above any threshold."""
    cells = [e["h5"]["nulls"][kind] for e in repos.values() if "h5" in e]
    eligible = [c for c in cells if c["pairs"] >= MIN_PAIRS]
    k = sum(1 for c in eligible if (c["lift"] >= H5_LIFT if c["lift"] is not None else c["observed"] > 0))
    verdict = "no_data" if not eligible else "pass" if k * 2 > len(eligible) else "fail"
    return {"repos_ge_1_5": k, "of": len(eligible), "verdict": verdict}


def drop_noise_copy(repo: Path, dest: Path) -> list[str]:
    """Copy `repo` to `dest` without test / doc / vendored directories and `.git`. Returns the directory names that were removed."""
    removed: set[str] = set()

    def ignore(d: str, names: list[str]) -> list[str]:
        skip = [x for x in names if x == ".git" or (x.lower() in NOISE_DIRS and os.path.isdir(os.path.join(d, x)))]
        removed.update(x for x in skip if x != ".git")
        return skip

    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(repo, dest, ignore=ignore, symlinks=True)  # a clone's link is never followed out of the tree
    return sorted(removed)


def scan(path: Path, out: Path) -> Path:
    # child only, never process-wide. REPO_ROOT first and `-P` (no cwd on sys.path): the engine scanned is the one `engine_sha` names
    env = dict(os.environ, GITGALAXY_DISABLE_GIT_HISTORY="1")
    env["PYTHONPATH"] = os.pathsep.join(x for x in (str(REPO_ROOT), os.environ.get("PYTHONPATH")) if x)
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-P",
            "-c",
            "import sys; from gitgalaxy.galaxyscope import main; sys.exit(main())",
            str(path),
            "--db-only",
            "--output",
            str(out),
        ],
        check=True,
        env=env,
    )
    dbs = sorted(out.rglob("*_galaxy_master.db"))
    if not dbs:
        raise SystemExit(f"no *_galaxy_master.db under {out}")
    return dbs[0]


def engine_sha() -> str:
    """The last commit that changed the engine package, so a commit to this tool or its results does not change the output."""
    try:
        return subprocess.run(
            ["git", "-C", str(REPO_ROOT), "log", "-1", "--format=%H", "--", "gitgalaxy"],
            capture_output=True,
            check=True,
            text=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def cmd_analyze(a: argparse.Namespace) -> int:
    commits = mine_commits(Path(a.repo), a.since, lang=a.lang)
    funcs = attach(load_graph(Path(a.db), a.strip), touches_of(commits))
    res = summarize({a.name: funcs}, {a.name: commits})
    res["config"] = {
        "since": a.since,
        "drop_noise": False,
        "strip": a.strip,
        "langs": {a.name: a.lang},
        "engine_sha": engine_sha(),
        "bootstrap": BOOTSTRAP,
        "seed": SEED,
    }
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(res["verdicts"], sort_keys=True))
    return 0


def refuse_shallow(name: str, src: Path) -> None:
    """A shallow clone's boundary commits look parentless, so the fixes they hold are attributed to no function."""
    out = subprocess.run(
        ["git", "-C", str(src), "rev-parse", "--is-shallow-repository"], capture_output=True, check=True, text=True
    ).stdout.strip()
    if out != "false":
        raise SystemExit(f"{name}: {src} is a shallow clone; the counts depend on the full history")


def cmd_run(a: argparse.Namespace) -> int:
    manifest = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
    scratch = Path(os.environ.get("TMPDIR", "/tmp")) / "gitgalaxy-scratch" / "claude" / "fix_ripple"
    repos: dict[str, list[dict]] = {}
    commits: dict[str, list[Commit]] = {}
    cfg: dict = {
        "since": a.since,
        "drop_noise": a.drop_noise,
        "removed_dirs": [],
        "engine_sha": engine_sha(),
        "bootstrap": BOOTSTRAP,
        "seed": SEED,
        "pins": {},
        "langs": {},
    }
    for entry in manifest["repos"]:
        name = entry["name"]
        if a.only and name not in a.only:
            continue
        src = Path(a.corpora) / name
        if not src.is_dir():
            raise SystemExit(f"{src} missing: clone {entry['url']} there (outside this repo) at the pinned sha")
        head = subprocess.run(
            ["git", "-C", str(src), "rev-parse", "HEAD"], capture_output=True, check=True, text=True
        ).stdout.strip()
        if entry.get("sha") and entry["sha"] != head:
            raise SystemExit(f"{name}: HEAD {head} is not the pinned {entry['sha']}")
        refuse_shallow(name, src)
        cfg["pins"][name] = head
        lang = entry.get("lang", "c")
        cfg["langs"][name] = lang
        target = src
        if a.drop_noise:
            target = scratch / "copies" / name
            cfg["removed_dirs"] = sorted(set(cfg["removed_dirs"]) | set(drop_noise_copy(src, target)))
        db = scan(target, scratch / "scans" / name)
        strip = str(target).replace("\\", "/")
        commits[name] = mine_commits(src, a.since, lang=lang)
        repos[name] = attach(load_graph(db, strip), touches_of(commits[name]))
    res = summarize(repos, commits)
    res["config"] = cfg
    Path(a.out).write_text(json.dumps(res, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(res["verdicts"], sort_keys=True))
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    got = json.loads(Path(a.results).read_text(encoding="utf-8"))
    want = json.loads(Path(a.expected).read_text(encoding="utf-8")) if a.expected else None
    if want is None:
        print(json.dumps(got["verdicts"], indent=1, sort_keys=True))
        return 0
    bad = [k for k in want if got["verdicts"].get(k) != want[k]]
    for k in bad:
        print(f"VERDICT CHANGED {k}: recorded {want[k]} now {got['verdicts'].get(k)}", file=sys.stderr)
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--manifest", required=True)
    r.add_argument(
        "--corpora",
        required=True,
        help="directory holding one clone per manifest name (a sibling of the repo, never inside it)",
    )
    r.add_argument("--out", required=True)
    r.add_argument("--only", action="append")
    r.add_argument("--since", default=SINCE)
    r.add_argument(
        "--drop-noise",
        action="store_true",
        help="scan a copy without test/doc/vendored dirs (changes the graph; default off)",
    )
    r.set_defaults(fn=cmd_run)
    an = sub.add_parser("analyze")
    an.add_argument("--repo", required=True)
    an.add_argument("--db", required=True)
    an.add_argument("--name", required=True)
    an.add_argument("--out", required=True)
    an.add_argument("--strip", default="")
    an.add_argument("--lang", default="c", choices=sorted(LANGS))
    an.add_argument("--since", default=SINCE)
    an.set_defaults(fn=cmd_analyze)
    c = sub.add_parser("check")
    c.add_argument("results")
    c.add_argument(
        "--expected", help="JSON of recorded verdicts (a subset of the results' `verdicts`); exit 1 on any change"
    )
    c.set_defaults(fn=cmd_check)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
