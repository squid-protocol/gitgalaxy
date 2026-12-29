#!/usr/bin/env python3
"""Every CI check an engine rule change can turn red, in one command, before the push.

    python tests/tools/engine_ship_check.py --bless          # rewrite both golden sets, then run every audit
    python tests/tools/engine_ship_check.py                  # the same, comparing the goldens instead of writing them
    python tests/tools/engine_ship_check.py --only call-links-cpp signal-coverage
    python tests/tools/engine_ship_check.py --status         # is there a pass for the engine as it is now?

Why it exists: PR #12484 was pushed five times on 2026-12-29. Each push found one more red check (the DOOM-rosetta golden,
call names, call links, signal coverage), every one of which runs locally, and `ship-pr` listed two of them. A list is
forgotten; `pr_ship.py` refuses to push an engine change without a pass from this tool.

It runs, with the package versions CI pins (a venv built once per worktree from `ci/requirements`):
  golden            crucible_check.py, both legs, alone on the box's golden lock
  doom-1..5         doom_rosetta_check.py, the ports in five parts, each with its own work folder
  signal-coverage   tests/test_signal_coverage.py, on the goldens as they are now
  call-names        call_graph_accuracy.py --ci
  call-links-LANG   call_graph_resolution.py LANG --ci, where this box has the reference (the rest is CI's)
  parsers           tree_sitter_accuracy_audit.py --all --ci
It also lists files the goldens newly exclude from the scan (a NOTE: explain them in the PR, or fix the rule).
Not here: `pr_gates.py --fast`, `redos_recheck.py` (see `ship-pr`), and CodeQL, which has no local run.

The pass is kept in the worktree's git folder, keyed on the engine's files: a commit of goldens keeps it, a changed rule or a
merge that brings engine code drops it. `--only` adds to the results already held for the same engine.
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
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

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


# ------------------------------------------------------------------ the recorded pass


def engine_key(run: Run = _run) -> str:
    """A hash of the committed engine files: goldens, tests and docs do not change it."""
    return hashlib.sha256(_git(run, "ls-tree", "-r", "HEAD", "--", *ENGINE_PATHS).encode()).hexdigest()[:16]


def stamp_path(run: Run = _run) -> Path:
    return REPO / _git(run, "rev-parse", "--git-path", "engine_ship_check.json")


def load(path: Path, key: str) -> dict[str, str]:
    """The results held for this engine; none when the file is missing, unreadable or for another engine."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("engine") != key:
        return {}
    return dict(data.get("results") or {})


def missing(results: dict[str, str], names: list[str]) -> list[str]:
    """The checks that have no pass; a skip is this box's limit, not a failure."""
    return [n for n in names if results.get(n) not in ("PASS", "SKIP")]


def changes_engine(run: Run = _run) -> bool:
    return bool(_git(run, "diff", "--name-only", "origin/main...HEAD", "--", *ENGINE_PATHS))


def refusal(run: Run = _run) -> str:
    """Why this branch must not be pushed yet; empty when it may."""
    if not changes_engine(run):
        return ""
    left = missing(load(stamp_path(run), engine_key(run)), check_names())
    if not left:
        return ""
    return (
        f"this branch changes the engine and has no local pass for: {', '.join(left)}. "
        "Run `python tests/tools/engine_ship_check.py --bless`, commit what it rewrites, then push once"
    )


# ------------------------------------------------------------------ the checks


def doom_parts(manifest: Path, parts: int = DOOM_PARTS) -> list[str]:
    with manifest.open() as fh:
        names = [row["name"] for row in csv.DictReader(line for line in fh if not line.startswith("#"))]
    return [",".join(names[i::parts]) for i in range(parts)]


def check_names() -> list[str]:
    return [
        "golden",
        *(f"doom-{i}" for i in range(1, DOOM_PARTS + 1)),
        "signal-coverage",
        "call-names",
        *(f"call-links-{lang}" for lang in LINK_LANGS),
        "parsers",
    ]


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
def golden_lock() -> Iterator[None]:
    """The lock `box/golden-lock.sh` takes: two blesses at once fake regex timeouts."""
    folder = Path(os.environ.get("GG_LOCK_DIR", "/tmp/gitgalaxy-scratch/locks"))  # noqa: S108
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "golden.lock").open("w") as fh:
        if fcntl is not None:
            fcntl.flock(fh, fcntl.LOCK_EX)
        yield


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
    ap.add_argument("--status", action="store_true", help="say whether the engine as committed has a pass; run nothing")
    args = ap.parse_args(argv)
    key, path = engine_key(), stamp_path()
    if args.status:
        why = refusal()
        print(why or "ok: nothing to check, or every check has passed for this engine")
        return 1 if why else 0
    if _git(_run, "status", "--porcelain", "--", *ENGINE_PATHS):
        raise SystemExit("commit the engine files first: a pass is recorded for the committed engine")
    py = venv_python()
    env, logs = environment(py), CACHE / "logs" / key
    logs.mkdir(parents=True, exist_ok=True)
    want = set(args.only or check_names())
    first, doom = golden_checks(py, args.bless)
    results = load(path, key)
    # the crucible leg runs alone: its scan has regex time limits a busy box trips
    if first.name in want or any(d.name in want for d in doom):
        with golden_lock():
            results |= dict([execute(first, env, logs)] if first.name in want else [])
            with ThreadPoolExecutor(DOOM_PARTS) as pool:
                results |= dict(pool.map(lambda c: execute(c, env, logs), [d for d in doom if d.name in want]))
    with ThreadPoolExecutor(AUDIT_JOBS) as pool:
        results |= dict(pool.map(lambda c: execute(c, env, logs), [a for a in audit_checks(py) if a.name in want]))
    path.write_text(json.dumps({"engine": key, "results": results}, indent=2) + "\n")
    for line in newly_excluded():
        print(f"NOTE  newly excluded from the scan: {line}")
    if dirty := _git(_run, "status", "--porcelain", "--", "tests"):
        print(f"NOTE  {len(dirty.splitlines())} file(s) under tests/ changed: read the movement, then commit them")
    left = missing(results, check_names())
    print(f"\n{'not ready: ' + ', '.join(left) if left else 'ready to push'}")
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
