#!/usr/bin/env python3
"""How the S2 and S3 recorders run their job cases: several at a time, and each result kept for reuse.

`s2_job_proofs.py` and `s3_job_proofs.py` prove one job case after another, and re-proved all of them when one changed.
Here a case is one unit of work: `run_all` runs units in parallel (`--jobs`), and `--reuse` takes a unit's kept result
instead of running it when nothing the run can read has changed.

The key (`run_key`) covers everything a run can read, and prefers a needless rerun to a stale credit:

  * the engine (every file under gitgalaxy/), the corpus clone's commit, the GITGALAXY_* environment and the Python version
    (`equivalence_cache.key`);
  * every file under tests/tools/ and tests/*.py that is not a test, and tests/crucible_pins.toml: the harness;
  * every file under tests/equivalence/ except the job specs (`jobs/*.json`) of OTHER cases, unless this one names them;
  * the oracle images' ids and the JDK's version.

So an edited or a new job spec reruns that case alone; an engine or harness edit reruns every case. Two rules keep the store
safe: a corpus clone with local changes is never kept or reused (its state is not in the key), and only a full pass is kept
(the caller says what that is), so a failure always runs again.

A result is always kept; it is only read with `--reuse`. A record written without `--reuse` is a full re-measure, which is
what a PR that moves the ladder should commit. The store is `s-ladder/` in the equivalence cache
(`$GITGALAXY_EQUIV_CACHE`, "off" keeps nothing).
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))

import equivalence_cache  # noqa: E402

CASES = REPO / "tests" / "equivalence"
JOB_CASES = CASES / "jobs"
KEPT_PER_CASE = 6
MAX_JOBS = 4  # each run holds a Maven or GnuCOBOL container and up to ~1 GB


def _listed(*paths: str) -> list[Path]:
    """The files git knows or would add under `paths` (new ones count, ignored ones do not)."""
    out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "--", *paths],  # noqa: S603, S607
                         cwd=REPO, capture_output=True, text=True, check=True).stdout  # fmt: skip
    return sorted({REPO / line for line in out.splitlines() if line and (REPO / line).is_file()})


def _digest(files: Iterable[Path], root: Path) -> str:
    h = hashlib.sha256()
    for f in files:
        h.update(f.relative_to(root).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


@functools.lru_cache(maxsize=1)
def harness_hash() -> str:
    """Every non-test file of the harness and every shared file of the equivalence cases."""
    tools = [f for f in _listed("tests/tools") if not f.name.startswith("test_") and f.suffix != ".md"]
    top = [f for f in _listed("tests/*.py", "tests/crucible_pins.toml") if f.parent == REPO / "tests"]
    shared = [f for f in _listed("tests/equivalence") if not (f.parent == JOB_CASES and f.suffix == ".json")]
    return _digest([*tools, *top, *shared], REPO)


def spec_files(case: str, jobs_dir: Path = JOB_CASES) -> list[Path]:
    """The job specs a run of `case` reads: its own, every `.forged.json` that states it, and any it names."""
    specs = {p.stem: p for p in jobs_dir.glob("*.json")}
    texts = {stem: p.read_text(encoding="utf-8") for stem, p in specs.items()}
    want = {s for s in specs if s == case or (s.endswith(".forged") and json.loads(texts[s]).get("case") == case)}
    named = {o for o in specs for s in want if f'"{o}"' in texts[s] or f"{o}.json" in texts[s]}
    return [specs[s] for s in sorted(want | named)]


@functools.lru_cache(maxsize=1)
def oracle_id() -> str:
    """The oracle images by id, and the Java the run compiles with. A tool that does not answer is part of the key."""

    def said(argv: list[str]) -> str:
        try:
            p = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=60)  # noqa: S603
        except (OSError, subprocess.TimeoutExpired) as e:
            return type(e).__name__
        return p.stdout + p.stderr

    images = said(["docker", "images", "--no-trunc", "--format", "{{.Repository}}:{{.Tag}} {{.ID}}"]).splitlines()
    java = Path(os.environ["JAVA_HOME"]) / "bin" / "java" if os.environ.get("JAVA_HOME") else "java"
    used = sorted(i for i in images if i.startswith("gitgalaxy-") or "db2" in i.split(" ")[0])
    return "\n".join([*used, said([str(java), "-version"])])


def clean_corpus(corpus: Path) -> bool:
    """No local change in the clone, besides the engine's own output directory at its root."""
    p = subprocess.run(["git", "-C", str(corpus), "status", "--porcelain"], capture_output=True, text=True, check=False)  # noqa: S603, S607
    return p.returncode == 0 and not [line for line in p.stdout.splitlines() if line != "?? .gitgalaxy/"]


def run_key(kind: str, case: str, corpus: Path, extra: str = "") -> str | None:
    """The key of one unit's result, or None when it must not be kept or reused."""
    if equivalence_cache.root() is None or not clean_corpus(corpus):
        return None
    parts = [case, harness_hash(), _digest(spec_files(case), JOB_CASES), oracle_id(), extra]
    return equivalence_cache.key(f"s-ladder-{kind}", corpus, "\0".join(parts))


@dataclass(frozen=True)
class Unit:
    """One job case to run: `run()` proves it and returns a JSON-able result, `full(result)` says it is a full pass."""

    case: str
    corpus: Path
    run: Callable[[], dict[str, Any]]
    full: Callable[[dict[str, Any]], bool]
    extra: str = ""


def _store(kind: str) -> Path | None:
    base = equivalence_cache.root()
    return None if base is None else base / "s-ladder" / kind


def _keep(path: Path, result: dict[str, Any], case: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(result), encoding="utf-8")
    tmp.replace(path)
    old = sorted(path.parent.glob(f"{case}@*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in old[KEPT_PER_CASE:]:
        p.unlink(missing_ok=True)


def run_all(
    kind: str, units: list[Unit], reuse: bool, jobs: int, say: Callable[[str], None] = print
) -> list[dict[str, Any]]:
    """Each unit's result, in the units' order. An error in one unit ends the whole measure: a record missing a case would
    drop its credit."""
    base = _store(kind)
    before = {u.case: run_key(kind, u.case, u.corpus, u.extra) for u in units} if base else {}

    def one(u: Unit) -> dict[str, Any]:
        key = before.get(u.case)
        path = base / f"{u.case}@{key}.json" if base and key else None
        if reuse and path and path.is_file():
            say(f"[reused] {u.case}")
            return dict(json.loads(path.read_text(encoding="utf-8")))
        result = u.run()
        if path and u.full(result):
            _keep(path, result, u.case)
        return result

    if not units:
        return []
    with ThreadPoolExecutor(max_workers=max(1, min(jobs, len(units)))) as pool:
        futures = [pool.submit(one, u) for u in units]
        try:
            results = [f.result() for f in futures]
        except BaseException:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
    return results


def default_jobs() -> int:
    """`heavy-run.sh`'s share of the cores when it started us, else a quarter of the box; at most `MAX_JOBS`."""
    cores = int(os.environ.get("GG_JOB_CORES") or 0) or (os.cpu_count() or 4)
    return max(1, min(MAX_JOBS, cores // 3))


def add_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--jobs", type=int, default=default_jobs(), help="cases run at a time (default: %(default)s)")
    ap.add_argument("--reuse", action="store_true", help="take kept results whose inputs are unchanged; a record for a "
                    "PR is written without it")  # fmt: skip
