#!/usr/bin/env python3
"""Every CI check an engine rule change can turn red, in one command, before the push.

    python tests/tools/engine_ship_check.py --bless          # rewrite both golden sets, then run every audit
    python tests/tools/engine_ship_check.py                  # the same, comparing the goldens instead of writing them
    python tests/tools/engine_ship_check.py --only call-links-cpp signal-coverage
    python tests/tools/engine_ship_check.py --again          # rerun everything, also what already passed
    python tests/tools/engine_ship_check.py --owed           # for a PR labelled `golden:owed`: no goldens, no DOOM scans
    python tests/tools/engine_ship_check.py --status         # is there a pass for the engine as it is now?

Why it exists: PR #12484 was pushed five times on 2026-12-29. Each push found one more red check (the DOOM-rosetta golden,
call names, call links, signal coverage), every one of which runs locally, and `ship-pr` listed two of them. A list is
forgotten; `pr_ship.py` refuses to push an engine change without a pass from this tool.

It runs, with the package versions CI pins (a venv built once per worktree from `ci/requirements`):
  golden            crucible_check.py, both legs, alone on the box's golden lock
  doom-1..5         doom_rosetta_check.py, the ports in five parts, each with its own work folder and lock (not the golden
                    lock: on 2026-12-30 one run held that for an hour while its DOOM scans waited for heavy slots)
  signal-coverage   tests/test_signal_coverage.py, on the goldens as they are now
  call-names        call_graph_accuracy.py --ci
  call-links-LANG   call_graph_resolution.py LANG --ci, where this box has the reference (the rest is CI's)
  parsers           tree_sitter_accuracy_audit.py --all --ci
It also lists files the goldens newly exclude from the scan (a NOTE: explain them in the PR, or fix the rule).
Not here: `pr_gates.py --fast`, `redos_recheck.py` (see `ship-pr`), and CodeQL, which has no local run.

The pass is kept in the worktree's git folder, keyed on the engine's files (Markdown aside). What is reused:
  * a check that passed for this engine is not run again while the files it reads under tests/ are the same;
  * a merge of main keeps the passes while this branch's own engine change is the same, because main's engine passed its own
    checks and CI tests the two together. The exception is a snapshot this branch rewrote: its check runs again, since the
    committed file has to match the merged engine.
A changed rule drops everything. `--only` adds to the results already held.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import dataclasses
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # Windows: pr_ship.py imports this file there, and one user needs no lock
    fcntl = None  # type: ignore[assignment]

REPO = Path(__file__).resolve().parents[2]
# what the DOOM-rosetta workflow watches: a change here can move a scan's output
ENGINE_PATHS = (
    "gitgalaxy/core",
    "gitgalaxy/standards",
    "gitgalaxy/metrics",
    "gitgalaxy/security",
    "gitgalaxy/recorders",
    "gitgalaxy/galaxyscope.py",
)
GOLDENS = ("tests/golden_master_audit", "tests/golden_master_zero_dep_audit")
DOOM_GOLDEN = "tests/golden_doom_rosetta"
EXCLUDED = "5_unparsable_artifacts_excluded_artifacts_queue.json"
DOOM_PARTS = 5
AUDIT_JOBS = 4
LINK_LANGS = ("cpp", "c", "python", "typescript", "javascript")
CACHE = Path(os.environ.get("GG_SHIP_CACHE", Path.home() / ".cache" / "gitgalaxy" / "ship-check"))
Run = Callable[[list[str]], "subprocess.CompletedProcess[str]"]


@dataclasses.dataclass
class Check:
    name: str
    command: list[str]
    skip: str = ""


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, check=False)


def _git(run: Run, *args: str) -> str:
    p = run(["git", *args])
    if p.returncode:
        raise SystemExit(f"git {args[0]} failed: {p.stderr.strip()[:300]}")
    return p.stdout.strip()


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()[:16]


# ------------------------------------------------------------------ the recorded pass


def engine_key(run: Run = _run) -> str:
    """A hash of the committed engine files: goldens, tests and docs do not change it."""
    tree = _git(run, "ls-tree", "-r", "HEAD", "--", *ENGINE_PATHS).splitlines()
    return _digest("\n".join(line for line in tree if not line.endswith(".md")))


def own_change(run: Run = _run) -> str:
    """A hash of this branch's own engine change, without its line numbers; empty when it has none. A merge of main keeps
    it, unless main changed the lines around it."""
    diff = _git(run, "diff", "--binary", "origin/main...HEAD", "--", *ENGINE_PATHS, ":(exclude,glob)**/*.md")
    return _digest("\n".join(x for x in diff.splitlines() if not x.startswith(("@@", "index ")))) if diff else ""


def rewritten(run: Run = _run) -> set[str]:
    """The checks whose snapshots this branch rewrote: they must match the engine as merged."""
    files = _git(run, "diff", "--name-only", "origin/main...HEAD", "--", *GOLDENS, DOOM_GOLDEN).splitlines()
    out = {f"doom-{i}" for i in range(1, DOOM_PARTS + 1)} if any(f.startswith(DOOM_GOLDEN) for f in files) else set()
    return out | ({"golden", "signal-coverage"} if any(f.startswith(GOLDENS) for f in files) else set())


def stamp_path(run: Run = _run) -> Path:
    return REPO / _git(run, "rev-parse", "--git-path", "engine_ship_check.json")


def read_stamp(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load(path: Path, key: str, own: str = "", rewrote: Iterable[str] = ()) -> dict[str, str]:
    """The results that hold for this engine: all of them for the same engine files; for the same own change on a newer main,
    the passes whose snapshots this branch did not rewrite; otherwise none."""
    data = read_stamp(path)
    results = dict(data.get("results") or {})
    if data.get("engine") == key:
        return results
    if own and data.get("own") == own:
        return {k: v for k, v in results.items() if v == "PASS" and k not in rewrote}
    return {}


def held(run: Run = _run) -> dict[str, str]:
    return load(stamp_path(run), engine_key(run), own_change(run), rewritten(run))


def inputs(name: str) -> str:
    """A hash of the files under tests/ that a check reads, as they are on disk (a bless and its commit are the same)."""
    paths: tuple[str, ...] = ("tests", "ci/requirements")
    if name == "golden":
        paths = (
            *GOLDENS,
            "tests/crucible_pins.toml",
            ":(glob)tests/*.py",
            "tests/tools/crucible_check.py",
            "ci/requirements",
        )
    elif name.startswith("doom-"):
        paths = (DOOM_GOLDEN, "tests/doom_rosetta", "tests/tools/doom_rosetta_check.py", "tests/tools/doom_speedrun",
                 "tests/tools/clang_callgraph.py", "ci/requirements")  # fmt: skip
    listed = _git(_run, "ls-files", "-z", "-c", "-o", "--exclude-standard", "--", *paths).split("\0")
    total = hashlib.sha256()
    for rel in sorted({x for x in listed if x and (REPO / x).is_file()}):
        total.update(rel.encode() + b"\0" + hashlib.sha256((REPO / rel).read_bytes()).digest())
    return total.hexdigest()[:16]


def missing(results: dict[str, str], names: list[str]) -> list[str]:
    """The checks that have no pass; a skip is this box's limit, not a failure."""
    return [n for n in names if results.get(n) not in ("PASS", "SKIP")]


def changes_engine(run: Run = _run) -> bool:
    return bool(_git(run, "diff", "--name-only", "origin/main...HEAD", "--", *ENGINE_PATHS))


def refusal(run: Run = _run, owed: bool = False) -> str:
    """Why this branch must not be pushed yet; empty when it may. An owed PR's snapshots are its group's work (#9119)."""
    if not changes_engine(run):
        return ""
    left = missing(held(run), check_names(owed))
    if not left:
        return ""
    return (
        f"this branch changes the engine and has no local pass for: {', '.join(left)}. "
        f"Run `python tests/tools/engine_ship_check.py {'--owed' if owed else '--bless'}`, "
        "commit what it rewrites, then push once"
    )


# ------------------------------------------------------------------ the checks


def doom_parts(manifest: Path, parts: int = DOOM_PARTS) -> list[str]:
    with manifest.open() as fh:
        names = [row["name"] for row in csv.DictReader(line for line in fh if not line.startswith("#"))]
    return [",".join(names[i::parts]) for i in range(parts)]


def check_names(owed: bool = False) -> list[str]:
    names = [
        "golden",
        *(f"doom-{i}" for i in range(1, DOOM_PARTS + 1)),
        "signal-coverage",
        "call-names",
        *(f"call-links-{lang}" for lang in LINK_LANGS),
        "parsers",
    ]
    return [n for n in names if not (owed and (n == "golden" or n.startswith("doom-")))]


def golden_checks(py: str, bless: bool) -> tuple[Check, list[Check]]:
    write = ["--update", "--yes"] if bless else []
    first = Check("golden", [py, "tests/tools/crucible_check.py", *write])
    doom = [
        Check(
            f"doom-{i}",
            [py, "tests/tools/doom_rosetta_check.py", "--only", ports, "--work", str(CACHE / f"doom-{i}"), *write],
            "" if shutil.which("ctags") else "Universal Ctags is not on PATH",
        )
        for i, ports in enumerate(doom_parts(REPO / "tests/doom_rosetta/manifest.csv"), 1)
    ]
    return first, doom


def audit_checks(py: str) -> list[Check]:
    def link_skip(lang: str) -> str:
        if lang not in ("typescript", "javascript"):
            return ""
        found = shutil.which("node") and shutil.which("tsc")
        return "" if found else "the TypeScript compiler (npm install --global typescript) is not on PATH"

    return [
        Check("signal-coverage", [py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_signal_coverage.py"]),
        Check("call-names", [py, "tests/tools/call_graph_accuracy.py", "--ci", "--samples", "8"]),
        *(
            Check(
                f"call-links-{lang}",
                [py, "tests/tools/call_graph_resolution.py", lang, "--ci", "--samples", "5"],
                link_skip(lang),
            )
            for lang in LINK_LANGS
        ),
        Check("parsers", [py, "tests/tools/tree_sitter_accuracy_audit.py", "--all", "--ci"]),
    ]


def newly_excluded(run: Run = _run) -> list[str]:
    """`path: reason` for each file the goldens in this checkout exclude and origin/main's do not."""

    def paths(text: str) -> dict[str, str]:
        data = json.loads(text)
        rows = data["value"] if isinstance(data, dict) else data
        return {r["Path"]: str(r.get("Diagnostic Reason")) for r in rows if isinstance(r, dict) and "Path" in r}

    out: dict[str, str] = {}
    for golden in GOLDENS:
        name = f"{golden}/{EXCLUDED}"
        if (REPO / name).exists():
            old, new = paths(_git(run, "show", f"origin/main:{name}")), paths((REPO / name).read_text())
            out |= {k: v for k, v in new.items() if k not in old}
    return [f"{k}: {v}" for k, v in sorted(out.items())]


# ------------------------------------------------------------------ running them


def venv_python() -> str:
    """A venv with CI's pinned packages and this worktree installed; rebuilt when a pin changes."""
    reqs = [REPO / "ci/requirements" / f"{n}.txt" for n in ("bootstrap", "yaml", "pytest", "treesitter", "callgraph")]
    digest = hashlib.sha256(b"".join(p.read_bytes() for p in reqs)).hexdigest()[:12]
    venv = REPO / ".crucible_venvs" / f"ship-{digest}"
    py, done = venv / "bin" / "python", venv / ".complete"
    if done.exists():
        return str(py)
    shutil.rmtree(venv, ignore_errors=True)
    print("building the CI-matched venv (about a minute, once) ...", flush=True)
    base = shutil.which("python3.12") or sys.executable
    pip = [str(py), "-m", "pip", "install", "-q"]
    steps = [[base, "-m", "venv", str(venv)], [*pip, "--require-hashes", "-r", str(reqs[0])]]
    steps += [[*pip, "--require-hashes", "-r", str(r)] for r in reqs[1:]]
    steps += [[*pip, "--no-build-isolation", "--no-deps", "-e", str(REPO)]]
    for step in steps:
        p = _run(step)
        if p.returncode:
            raise SystemExit(f"could not build the venv: {' '.join(step)}\n{p.stderr[-1500:]}")
    done.touch()
    return str(py)


def environment(py: str) -> dict[str, str]:
    """CI's settings; the corpora are found beside the main checkout, which a worktree is not."""
    common = Path(_git(_run, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    beside = common.parent.parent
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PATH"] = f"{Path(py).parent}{os.pathsep}{env.get('PATH', '')}"
    env.setdefault("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    for var, name in (
        ("LANGUAGE_CRUCIBLE_PATH", "language-crucible"),
        ("CICS_CRUCIBLE_PATH", "cics-crucible"),
        ("ESTATE_CRUCIBLE_PATH", "estate-crucible"),
        ("IMPORT_GRAPH_CORPUS_PATH", "import-graph-corpus"),
    ):
        if (beside / name).is_dir():
            env.setdefault(var, str(beside / name))
    return env


@contextlib.contextmanager
def lock(path: Path) -> Iterator[None]:
    """Wait for the file lock, and say so: a silent wait looks like a hang."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as fh:
        if fcntl is not None:
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                print(f"WAIT  {path.name}: another run holds it", flush=True)
                fcntl.flock(fh, fcntl.LOCK_EX)
        yield


def lock_path(name: str) -> Path:
    """`golden` takes the lock of `box/golden-lock.sh` (two blesses at once fake regex timeouts). A DOOM part takes one for
    its work folder, which every worktree shares; its scans take heavy slots, so they need no turn of their own."""
    if name.startswith("doom-"):
        return CACHE / f"{name}.lock"
    return Path(os.environ.get("GG_LOCK_DIR", "/tmp/gitgalaxy-scratch/locks")) / "golden.lock"  # noqa: S108


def execute_locked(check: Check, env: dict[str, str], logs: Path) -> tuple[str, str]:
    if check.skip:
        return execute(check, env, logs)
    with lock(lock_path(check.name)):
        return execute(check, env, logs)


def execute(check: Check, env: dict[str, str], logs: Path) -> tuple[str, str]:
    """(name, PASS | FAIL | SKIP); the whole output goes to a log, its end is printed on a failure."""
    if check.skip:
        print(f"SKIP  {check.name:<22} {check.skip}", flush=True)
        return check.name, "SKIP"
    start, log = time.monotonic(), logs / f"{check.name}.log"
    if check.name.startswith("call-"):
        env = {**env, "PYTHONPATH": str(REPO)}
    with log.open("w") as fh:
        rc = subprocess.run(check.command, cwd=REPO, env=env, stdout=fh, stderr=subprocess.STDOUT, check=False)
    status = "FAIL" if rc.returncode else "PASS"
    print(f"{status}  {check.name:<22} {time.monotonic() - start:5.0f}s", flush=True)
    if rc.returncode:
        lines = [
            x
            for x in log.read_text(errors="backslashreplace").splitlines()
            if "[INFO]" not in x and "[WARNING]" not in x
        ]
        print("      " + "\n      ".join(x[:200] for x in lines[-12:]) + f"\n      full log: {log}", flush=True)
    return check.name, status


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bless", action="store_true", help="rewrite both golden sets instead of comparing them")
    ap.add_argument("--only", nargs="+", metavar="NAME", choices=check_names(), help="only these checks")
    ap.add_argument(
        "--owed", action="store_true", help="a `golden:owed` PR: leave out the snapshot checks (CI runs them)"
    )
    ap.add_argument("--again", action="store_true", help="also rerun the checks that already passed")
    ap.add_argument("--status", action="store_true", help="say whether the engine as committed has a pass; run nothing")
    args = ap.parse_args(argv)
    key, path = engine_key(), stamp_path()
    if args.status:
        why = refusal(owed=args.owed)
        print(why or "ok: nothing to check, or every check has passed for this engine")
        return 1 if why else 0
    if _git(_run, "status", "--porcelain", "--", *ENGINE_PATHS):
        raise SystemExit("commit the engine files first: a pass is recorded for the committed engine")
    py = venv_python()
    env, logs = environment(py), CACHE / "logs" / key
    logs.mkdir(parents=True, exist_ok=True)
    want = set(args.only or check_names(args.owed))
    first, doom = golden_checks(py, args.bless)
    old = read_stamp(path)
    results, read = held(), dict(old.get("inputs") or {})
    own = own_change()

    def record(done: Iterable[tuple[str, str]]) -> None:
        """Write each stage as it ends, so a run that is stopped keeps what it finished."""
        for name, status in done:
            results[name], read[name] = status, inputs(name)
        kept = {k: v for k, v in read.items() if k in results}
        path.write_text(json.dumps({"engine": key, "own": own, "results": results, "inputs": kept}, indent=2) + "\n")

    def todo(checks: list[Check]) -> list[Check]:
        out = []
        for c in (c for c in checks if c.name in want):
            if not (args.again or args.only) and results.get(c.name) == "PASS" and read.get(c.name) == inputs(c.name):
                print(f"KEPT  {c.name:<22} passed before, and nothing it reads has changed", flush=True)
            else:
                out.append(c)
        return out

    # the crucible leg first and alone on the golden lock: its scan has regex time limits a busy box trips
    record([execute_locked(c, env, logs) for c in todo([first])])
    with ThreadPoolExecutor(DOOM_PARTS) as pool:
        for one in pool.map(lambda c: execute_locked(c, env, logs), todo(doom)):
            record([one])
    with ThreadPoolExecutor(AUDIT_JOBS) as pool:
        record(pool.map(lambda c: execute(c, env, logs), todo(audit_checks(py))))
    for line in newly_excluded():
        print(f"NOTE  newly excluded from the scan: {line}")
    if dirty := _git(_run, "status", "--porcelain", "--", "tests"):
        print(f"NOTE  {len(dirty.splitlines())} file(s) under tests/ changed: read the movement, then commit them")
    left = missing(results, check_names(args.owed))
    print(f"\n{'not ready: ' + ', '.join(left) if left else 'ready to push'}")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
