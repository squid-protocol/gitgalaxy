"""The per-estate work an equivalence run repeats for every case of a corpus, done once and kept.

These products depend only on the corpus, the engine and a target config, never on the case:

  scan      the engine's scan of the corpus (galaxy_ir.scan_to_db): a CICS case's file facts come from it;
  refactor  the corpus refactored into a clean room (java_target_matrix.refactor, with its own engine scan): the
            generated project every case's port is laid over is generated from it (and det_port.py's estate).
  generated that generated project (java_target_matrix.generate on the refactor), per target config as well (#8599).

Each is built once per key and copied into the run's work directory. The key is everything that decides the
product: the corpus clone's commit and its working-tree state (`git status --porcelain`), every file of the engine
(gitgalaxy/, read byte for byte, so an uncommitted change is a new key), the Python version, and the GITGALAXY_*
environment. A refactor's clean room records absolute paths of the corpus copy it was made from (the IR state
dumps' metadata.path, which the generator makes estate-relative); a copy has them rewritten to its own location, so
it is the clean room a fresh refactor in that directory writes, byte for byte apart from the dated directory name
(test_equivalence_cache.py checks this, and that the projects generated from both are identical).

The cache lives under ~/.cache/gitgalaxy-equivalence ($GITGALAXY_EQUIV_CACHE; "off" builds every time). A lock per
key lets parallel runs build it once; the newest KEEP entries of each kind are kept."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows: no flock; parallel runs may then build one entry twice (the same bytes)
    fcntl = None  # type: ignore[assignment]

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parent.parent
ENGINE = REPO_ROOT / "gitgalaxy"
CACHE_ENV = "GITGALAXY_EQUIV_CACHE"
KEEP = 8  # entries kept per kind (a key changes with every engine edit)

_ENGINE_HASH: str | None = None


def root() -> Path | None:
    """The cache directory, or None when caching is off."""
    value = os.environ.get(CACHE_ENV, "")
    if value.lower() == "off":
        return None
    return Path(value) if value else Path.home() / ".cache" / "gitgalaxy-equivalence"


def engine_hash() -> str:
    """Every file of the engine, path and bytes (bytecode caches aside)."""
    global _ENGINE_HASH
    if _ENGINE_HASH is None:
        h = hashlib.sha256()
        files = (p for p in ENGINE.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
        # (parts, case-sensitive: a bare Path sort is case-insensitive on Windows)
        for f in sorted(files, key=lambda p: p.relative_to(ENGINE).parts):
            h.update(f.relative_to(ENGINE).as_posix().encode() + b"\0")
            h.update(hashlib.sha256(f.read_bytes()).digest())
        _ENGINE_HASH = h.hexdigest()
    return _ENGINE_HASH


def _corpus_state(corpus: Path) -> str:
    def git(*args: str) -> str:
        proc = subprocess.run(["git", "-C", str(corpus), *args], capture_output=True, text=True, check=False)  # noqa: S603, S607
        return proc.stdout if proc.returncode == 0 else f"(no git: {proc.returncode})"

    return git("rev-parse", "HEAD") + git("status", "--porcelain")


def key(kind: str, corpus: Path, extra: str = "") -> str:
    env = {k: v for k, v in sorted(os.environ.items()) if k.startswith("GITGALAXY_") and k != CACHE_ENV}
    parts = [kind, str(corpus.resolve()), _corpus_state(corpus), engine_hash(), sys.version, json.dumps(env), extra]
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:24]


def _entry(kind: str, corpus: Path, build, extra: str = "") -> Path:  # noqa: ANN001
    """The cache entry of `kind` for the corpus, built by build(directory) under the key's lock when missing."""
    base = root() / kind  # type: ignore[operator]
    base.mkdir(parents=True, exist_ok=True)
    k = key(kind, corpus, extra)
    entry = base / f"{corpus.name}-{k}"
    with (base / f"{corpus.name}-{k}.lock").open("w") as fh:
        if fcntl is not None:
            fcntl.flock(fh, fcntl.LOCK_EX)
        if not (entry / "DONE").is_file():
            shutil.rmtree(entry, ignore_errors=True)
            entry.mkdir(parents=True)
            build(entry)
            (entry / "DONE").write_text(k + "\n", encoding="utf-8")
            _prune(base, corpus.name)
    os.utime(entry / "DONE")  # (the newest-used are the ones kept)
    return entry


def _prune(base: Path, corpus_name: str) -> None:
    used = []
    for done in base.glob(f"{corpus_name}-*/DONE"):
        try:
            used.append((done.stat().st_mtime, done))
        except FileNotFoundError:
            continue  # a parallel run (another key, so another lock) pruned it after the glob
    for _, old in sorted(used, reverse=True)[KEEP:]:
        shutil.rmtree(old.parent, ignore_errors=True)
        old.parent.with_name(old.parent.name + ".lock").unlink(missing_ok=True)


# ---- the port ------------------------------------------------------------------------------------------------
def port_entry(corpus: Path, extra: str, build) -> Path:  # noqa: ANN001
    """The cache entry of one case's translated port (det_port.port_case), built by build(directory) when missing.
    `extra` is what the translation reads besides the corpus and the engine; the caller states it."""
    return _entry("port", corpus, build, extra=extra)


# ---- the scan ------------------------------------------------------------------------------------------------
def scan_db(corpus: Path, out_dir: Path) -> Path:
    """galaxy_ir.scan_to_db(corpus, out_dir), from the cache: the master DB, as one file (its journal folded in)."""
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import scan_to_db

    if root() is None:
        return scan_to_db(corpus, out_dir)

    def build(entry: Path) -> None:
        db = scan_to_db(corpus, entry / "scan")
        con = sqlite3.connect(db)
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.execute("PRAGMA journal_mode=DELETE")  # one file: a copy is the whole database
        con.close()
        for side in db.parent.glob(db.name + "-*"):
            side.unlink()

    entry = _entry("scan", corpus, build)
    (db,) = (entry / "scan").glob("*_galaxy_master.db")
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(db, out_dir / db.name)
    return out_dir / db.name


# ---- the refactor ----------------------------------------------------------------------------------------------
_ROOT_FILE = "ROOT"  # the directory the cached refactor ran in (the absolute paths its clean room records)


def path_swaps(old: bytes, new: bytes) -> list[tuple[bytes, bytes]]:
    """The byte forms a recorded path takes, each paired with its replacement: the raw path, and its JSON-escaped
    form (`C:\\\\Users` for `C:\\Users` on Windows), which the raw form never matches."""
    swaps = [(old, new)]
    esc_old, esc_new = (json.dumps(x.decode())[1:-1].encode() for x in (old, new))
    if esc_old != old:
        swaps.append((esc_old, esc_new))
    return swaps


def refactor(corpus: Path, work: Path, scan: bool = False) -> Path:
    """java_target_matrix.refactor(corpus, work, scan), from the cache: the corpus copy and its clean room laid in
    `work`, their recorded paths rewritten to it; the clean room's path."""
    import java_target_matrix as jtm

    if root() is None:
        return jtm.refactor(corpus, work, scan=scan)

    def build(entry: Path) -> None:
        made = entry / "made"
        made.mkdir()
        jtm.refactor(corpus, made, scan=scan)
        (entry / _ROOT_FILE).write_text(str(made), encoding="utf-8")

    entry = _entry("refactor", corpus, build, extra=f"scan={scan}")
    made = entry / "made"
    old = (entry / _ROOT_FILE).read_text(encoding="utf-8").encode()
    new = str(work).encode()
    swaps = path_swaps(old, new)
    work.mkdir(parents=True, exist_ok=True)
    copied = []
    for item in made.iterdir():
        dest = work / item.name
        if item.is_dir():
            shutil.copytree(item, dest, symlinks=True)
        else:
            shutil.copy2(item, dest)
        copied.append(dest)
    try:
        for dest in copied:
            for f in [dest] if dest.is_file() else (p for p in dest.rglob("*") if p.is_file() and not p.is_symlink()):
                data = f.read_bytes()
                if not any(o in data for o, _ in swaps):
                    continue
                if b"\0" in data:  # a path inside a binary file (a database) cannot be rewritten in place
                    raise ValueError(f"{f} records the cached refactor's path")
                for o, n in swaps:
                    data = data.replace(o, n)
                f.write_bytes(data)
    except ValueError:  # never seen: refactor afresh rather than hand over a copy that is not the same
        for dest in copied:
            shutil.rmtree(dest) if dest.is_dir() else dest.unlink()
        return jtm.refactor(corpus, work, scan=scan)
    return next(work.glob(f"{corpus.name}_gitgalaxy_clean_*"))


# ---- the generated project -----------------------------------------------------------------------------------
# #8599: java_target_matrix.generate on a refactor() clean room, 2-4 s, was repeated by every proof of a batch. It
# writes only work/java_<name> and work/<name>.json, and records neither the work directory nor the time of the run
# (the one dated string it cites is the clean room's name, part of the key).
_FAILED = "[!] Failed to generate"  # the controller reports a schema / IR / job it could not generate, and goes on


class _NotKept(Exception):
    """A generated project that is returned to its caller and never cached."""


def generate(corpus: Path, clean: Path, name: str, config: dict, work: Path, scan: bool = False) -> Path:
    """java_target_matrix.generate(clean, name, config, work), from the cache, for a `clean` that is
    refactor(corpus, work, scan)'s and that nothing has changed since. A generation that reports a failure, or that
    records its work directory, is not kept."""
    import java_target_matrix as jtm

    if root() is None or not clean.is_dir():  # (no clean room on disk: nothing to key a cache entry on)
        return jtm.generate(clean, name, config, work)
    dest = work / f"java_{name}"
    made: list[Path] = []

    def build(entry: Path) -> None:
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            made.append(jtm.generate(clean, name, config, work))
        sys.stdout.write(said.getvalue())
        recorded = [old for old, _ in path_swaps(str(work).encode(), b"")]
        if _FAILED in said.getvalue() or any(
            o in f.read_bytes() for f in made[0].rglob("*") if f.is_file() for o in recorded
        ):
            raise _NotKept
        shutil.copytree(made[0], entry / "project", symlinks=True)

    tool = hashlib.sha256(Path(jtm.__file__).read_bytes()).hexdigest()
    extra = json.dumps([name, config, clean.name, scan, tool])
    try:
        entry = _entry("generated", corpus, build, extra=extra)
    except _NotKept:
        return made[0]
    if made:  # (this call built it, in place)
        return made[0]
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(entry / "project", dest, symlinks=True)
    (work / f"{name}.json").write_text(json.dumps(config), encoding="utf-8")
    return dest
