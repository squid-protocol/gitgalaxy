"""
#3213: the pinned real mainframe corpora (tests/cobol_mainframe/corpora.json) as
commands -- fetch each at its pinned ref, scan it into a master DB cached per
engine state, and score it against its answer key.

    python tests/tools/mainframe_corpus.py list
    python tests/tools/mainframe_corpus.py fetch [NAME ...]
    python tests/tools/mainframe_corpus.py scan  [NAME ...] [--force]
    python tests/tools/mainframe_corpus.py score [NAME ...] [--md out.md]
    python tests/tools/mainframe_corpus.py path  NAME [--db]
    python tests/tools/mainframe_corpus.py excerpt [NAME ...]

NAME defaults to every corpus in the manifest. `path` prints the clone (or, with
--db, the cached master DB) for composing with the other harnesses:

    python tests/tools/refraction_differential.py "$(... path NAME)" --db "$(... path NAME --db)"

CACHE. Clones and scans live under `.mainframe_corpora/` at the root of this
checkout (gitignored; a dot-directory, so galaxyscope's self-scan never walks
it), or under $GITGALAXY_MAINFRAME_CORPORA. The layout is

    <cache>/<name>/                               shallow clone, detached at `ref`
    <cache>/_scans/<name>/<ref12>-<engine>/        <name>_galaxy_master.db

`<engine>` is this checkout's HEAD, plus a hash of the uncommitted diff under
gitgalaxy/ when there is one, so an engine edit never reuses a stale DB.

ENGINE. The scan runs `python -m gitgalaxy.galaxyscope` in a subprocess. This
tool puts its own checkout first on PYTHONPATH, so a worktree scans with the
worktree's engine and not whatever the venv's editable install points at.

EXCERPTS. `excerpt` copies each corpus's `excerpt.files` (plus its LICENSE and
NOTICE files) from the pinned clone into tests/cobol_mainframe/refraction_excerpts/
<name>/, the committed input of the CI snapshot test (refraction_snapshot.py).
Edit the list in the manifest, never the copied files.

The clones are read-only inputs. `gitgalaxy cobol refractor` writes its clean room next to
its target, so run it on a copy (tests/tools/refraction_snapshot.py does).
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # Windows: no flock; parallel workers may then scan one corpus twice (the same bytes)
    fcntl = None  # type: ignore[assignment]

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = REPO_ROOT / "tests" / "cobol_mainframe" / "corpora.json"
EXCERPTS = REPO_ROOT / "tests" / "cobol_mainframe" / "refraction_excerpts"
PROVENANCE = "SOURCE.md"
CACHE_ENV = "GITGALAXY_MAINFRAME_CORPORA"

# #9631 (owner, 2026-12-02): pins whose upstream repository is gone, keyed by the pinned commit. The private archive
# holds the identical tree under a new commit, so a clone of it counts as the pin: that commit AND that tree, nothing
# else. It is here, not in corpora.json, because CI keys its corpora cache (the original clone; CI cannot read the
# archive) by that file's hash.
ARCHIVES = {
    "9cfe321e2028f4f91a780bbb7d4cbb8393565f76": {  # ibm/example-health-apis
        "url": "https://github.com/squid-protocol/example-health-apis-archive",
        "commit": "2e84b0d0105d37abf52283db45efb4d8a90debb5",
        "tree": "6951c06d498ce6d15f0ec77e1105ba45eea2907f",
    },
}

# In-process imports must see this checkout's engine (see ENGINE above; scan() does the same for its subprocess).
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def load_manifest(path: Path = MANIFEST) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))["corpora"]


def cache_root() -> Path:
    return Path(os.environ.get(CACHE_ENV) or REPO_ROOT / ".mainframe_corpora").resolve()


# #6072: corpora that are not in the manifest but that a ladder slice can name as a case's `corpus`. cics-crucible is
# a sibling checkout pinned in tests/crucible_pins.toml ([cics]), not a clone under the cache; `select([])` stays the
# manifest alone, so no manifest-wide loop (answer keys, completeness, refraction) sees it. A bare `fetch` does take
# it (fetch_targets): that one call is how every CI job with a case reading it gets the checkout. estate-crucible
# ([estate]) is one too: the Open World level estates (#7065), whose programs det batch cases prove.
CRUCIBLE_CORPORA = {"cics-crucible": "cics", "estate-crucible": "estate"}
CRUCIBLE_PATH_ENV = "CICS_CRUCIBLE_PATH"  # cics-crucible's; each crucible's own comes from its pin (path_env)
CRUCIBLE_UNPINNED_ENV = "CICS_CRUCIBLE_ALLOW_UNPINNED"


def _crucible_entry(name: str) -> dict[str, Any]:
    sys.path.insert(0, str(REPO_ROOT / "tests"))
    try:
        from _crucible_manifest import entry  # noqa: PLC0415 -- the pin, read only when a crucible is named
    finally:
        sys.path.remove(str(REPO_ROOT / "tests"))
    pin = entry(CRUCIBLE_CORPORA[name])
    return {
        "name": name,
        "ref": str(pin["ref"]),
        "url": pin["repo"],
        "crucible": CRUCIBLE_CORPORA[name],
        "path_env": pin["path_env"],
        "unpinned_env": pin["allow_unpinned_env"],
        "default_dir": pin["default_dir"],
    }


def select(names: list[str], corpora: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    corpora = load_manifest() if corpora is None else corpora
    if not names:
        return corpora
    by_name = {c["name"]: c for c in corpora}
    unknown = [n for n in names if n not in by_name and n not in CRUCIBLE_CORPORA]
    if unknown:
        sys.exit(f"unknown corpus {', '.join(unknown)}; the manifest has {', '.join(by_name)}")
    return [by_name[n] if n in by_name else _crucible_entry(n) for n in names]


def fetch_targets(names: list[str]) -> list[dict[str, Any]]:
    """What `fetch` takes: the named corpora, or with no names the manifest and the crucibles."""
    return select(names) if names else [*select([]), *select(list(CRUCIBLE_CORPORA))]


def _git(*args: str, cwd: Path, check: bool = True, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(  # noqa: S603 -- fixed "git" binary, argv only, no shell
        ["git", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )
    if check and result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {cwd}:\n{result.stderr.strip()}")
    return result.stdout.strip()


# #12360, #12361: what git says when the network or GitHub failed, not the pin. A removed repository or an unknown ref is
# not here: those fail at once (and _fetch_pin goes to the archive).
FETCH_TRANSIENT = re.compile(
    r"Could not resolve host|timed out|Failed to connect|Could not connect|Connection (?:reset|refused)|"
    r"returned error: (?:403|429|5\d\d)|RPC failed|early EOF|unexpected disconnect|expected 'packfile'|"
    r"bad pack header|Operation too slow|SSL_|gnutls",
    re.IGNORECASE,
)
FETCH_BACKOFF_S = (10, 30, 60)  # the waits between tries: four tries in all
# git gives up on a transfer under 1000 bytes/s for 60 s; without this a stalled one waits until the job's timeout
STALL_ENV = {"GIT_HTTP_LOW_SPEED_LIMIT": "1000", "GIT_HTTP_LOW_SPEED_TIME": "60"}


def _git_fetch(*args: str, cwd: Path) -> None:
    """A shallow `git fetch`, retried on a network failure. The last one carries ci_retry.sh's INFRASTRUCTURE marker, so
    the CI shepherd reruns the job instead of calling it a code defect."""
    for wait in (*FETCH_BACKOFF_S, None):
        try:
            _git("fetch", "-q", "--depth", "1", *args, cwd=cwd, env={**STALL_ENV, **os.environ})
            return
        except RuntimeError as exc:
            if not FETCH_TRANSIENT.search(str(exc)):
                raise
            if wait is None:
                tries = len(FETCH_BACKOFF_S) + 1
                raise RuntimeError(f"INFRASTRUCTURE (not a code defect): {tries} tries: {exc}") from exc
            print(f"{exc}\nretrying in {wait} s", file=sys.stderr, flush=True)
            time.sleep(wait)


def _crucible_checkout(corpus: dict[str, Any]) -> Path:
    """The pin's path_env ($CICS_CRUCIBLE_PATH ...), else its default_dir (../cics-crucible ...) beside the main
    checkout (a worktree's git-common-dir parent)."""
    env = corpus.get("path_env", CRUCIBLE_PATH_ENV)
    if os.environ.get(env):
        return Path(os.environ[env])
    common = _git("rev-parse", "--git-common-dir", cwd=REPO_ROOT, check=False)
    main = (
        (Path(common) if Path(common).is_absolute() else REPO_ROOT / common).resolve().parent if common else REPO_ROOT
    )
    return main.parent / corpus.get("default_dir", "cics-crucible")


def _fetch_crucible(corpus: dict[str, Any]) -> Path:
    """A checkout that exists is sync-pins.sh's, and `require_clone` judges its pin; only an absent one is cloned here."""
    dest = clone_path(corpus)
    if (dest / ".git").exists() and _git("rev-parse", "--verify", "--quiet", "HEAD", cwd=dest, check=False):
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    _git("init", "-q", cwd=dest)
    ref = corpus["ref"]
    is_sha = len(ref) == 40 and set(ref) <= set("0123456789abcdef")
    # The tag is kept under its own name: _require_crucible resolves `ref^{commit}`.
    spec = ref if is_sha else f"+refs/tags/{ref}:refs/tags/{ref}"
    _git_fetch(corpus["url"], spec, cwd=dest)
    _git("checkout", "-q", "--detach", "FETCH_HEAD", cwd=dest)
    return dest


def clone_path(corpus: dict[str, Any]) -> Path:
    if corpus.get("crucible"):
        return _crucible_checkout(corpus)
    return cache_root() / corpus["name"]


def corpus_root(name: str, corpora: Path) -> Path:
    """Where a case's corpus is: a crucible (CRUCIBLE_CORPORA) in its own checkout, any other one under `corpora`."""
    return clone_path(_crucible_entry(name)) if name in CRUCIBLE_CORPORA else corpora / name


def at_pin(corpus: dict[str, Any], dest: Path) -> bool:
    """Whether the clone at `dest` is at the pin: the pinned commit, or its archive copy (ARCHIVES)."""
    if not (dest / ".git").exists():
        return False
    head = _git("rev-parse", "HEAD", cwd=dest, check=False)
    if head == corpus["ref"]:
        return True
    archive = ARCHIVES.get(corpus["ref"])
    if not archive or head != archive["commit"]:
        return False
    return _git("rev-parse", "HEAD^{tree}", cwd=dest, check=False) == archive["tree"]


def _fetch_pin(corpus: dict[str, Any], dest: Path) -> None:
    """Check out the pin in `dest`: from origin, else from the archive of a removed upstream."""
    try:
        # GitHub serves any reachable commit by SHA, so no branch walk is needed.
        _git_fetch("origin", corpus["ref"], cwd=dest)
    except RuntimeError as gone:
        archive = ARCHIVES.get(corpus["ref"])
        if not archive:
            raise
        try:
            _git_fetch(archive["url"], archive["commit"], cwd=dest)
        except RuntimeError as denied:
            raise RuntimeError(
                f"{gone}\nand its archive {archive['url']} is private: `gh auth setup-git` with access to it\n{denied}"
            ) from denied
    _git("checkout", "-q", "--detach", "FETCH_HEAD", cwd=dest)


def unsafe_path_parts(path: Path) -> list[str]:
    """Components of `path` that galaxyscope treats as ignored directories. A corpus
    under one (e.g. a `tmp` scratch dir) silently loses documentation-coverage
    scoring for every file; see crucible_check.py's _check_unsafe_corpus_path."""
    from gitgalaxy.standards.gitgalaxy_config import APERTURE_CONFIG

    ignored = {d.lower() for d in APERTURE_CONFIG["IGNORED_DIRECTORIES"]}
    return [p for p in path.parts if p.lower() in ignored]


def fetch(corpus: dict[str, Any], force: bool = False) -> Path:
    """Shallow-clones `corpus` at its pinned ref (a no-op when already there) and
    returns the clone. Refuses to discard local edits unless `force`."""
    if corpus.get("crucible"):
        return _fetch_crucible(corpus)
    dest = clone_path(corpus)
    dest.mkdir(parents=True, exist_ok=True)
    if not (dest / ".git").exists():
        _git("init", "-q", cwd=dest)
        _git("remote", "add", "origin", corpus["url"], cwd=dest)
    dirty = _git("status", "--porcelain", cwd=dest, check=False)
    if dirty and _git("rev-parse", "HEAD", cwd=dest, check=False):
        if not force:
            sys.exit(f"{dest} has local changes; re-run fetch with --force to discard them:\n{dirty}")
        _git("reset", "-q", "--hard", cwd=dest)
        _git("clean", "-qfdx", cwd=dest)
    if not at_pin(corpus, dest):
        _fetch_pin(corpus, dest)
    if not at_pin(corpus, dest):
        raise RuntimeError(f"{dest} is at {_git('rev-parse', 'HEAD', cwd=dest)}, not the pinned {corpus['ref']}")
    return dest


def _require_crucible(corpus: dict[str, Any]) -> Path:
    dest = clone_path(corpus)
    if not (dest / ".git").exists():
        sys.exit(
            f"{corpus['name']}: no checkout at {dest}; set {corpus.get('path_env', CRUCIBLE_PATH_ENV)} or run "
            "tests/tools/box/sync-pins.sh"
        )
    unpinned = corpus.get("unpinned_env", CRUCIBLE_UNPINNED_ENV)
    if os.environ.get(unpinned):
        return dest
    head = _git("rev-parse", "HEAD", cwd=dest, check=False)
    pinned = _git("rev-parse", "--verify", "--quiet", f"{corpus['ref']}^{{commit}}", cwd=dest, check=False)
    if not head or head != pinned:
        sys.exit(f"{corpus['name']} at {dest} is not at the pinned {corpus['ref']}; run tests/tools/box/sync-pins.sh "
                 f"(or set {unpinned})")  # fmt: skip
    return dest


def require_clone(corpus: dict[str, Any]) -> Path:
    if corpus.get("crucible"):
        return _require_crucible(corpus)
    dest = clone_path(corpus)
    if not at_pin(corpus, dest):
        sys.exit(f"{corpus['name']} is not fetched at its pinned ref; run: mainframe_corpus.py fetch {corpus['name']}")
    return dest


def engine_key() -> str:
    """This checkout's HEAD, suffixed with a hash of any uncommitted diff under gitgalaxy/.

    MAINFRAME_ENGINE_KEY overrides it (#5543): CI keys the cached scans by a content hash of the engine, so a commit
    that changes nothing the scan reads finds the scans of an earlier one."""
    forced = os.environ.get("MAINFRAME_ENGINE_KEY")
    if forced:
        return forced
    head = _git("rev-parse", "--short=12", "HEAD", cwd=REPO_ROOT)
    diff = _git("diff", "HEAD", "--", "gitgalaxy", cwd=REPO_ROOT)
    untracked = _git("ls-files", "--others", "--exclude-standard", "--", "gitgalaxy", cwd=REPO_ROOT)
    if not diff and not untracked:
        return head
    h = hashlib.sha256(diff.encode())
    for rel in sorted(untracked.splitlines()):
        h.update(rel.encode())
        h.update((REPO_ROOT / rel).read_bytes())
    return f"{head}-dirty{h.hexdigest()[:8]}"


def db_path(corpus: dict[str, Any], engine: str | None = None) -> Path:
    scan_dir = cache_root() / "_scans" / corpus["name"] / f"{corpus['ref'][:12]}-{engine or engine_key()}"
    return scan_dir / f"{corpus['name']}_galaxy_master.db"


def scan(corpus: dict[str, Any], force: bool = False) -> Path:
    """The corpus's master DB for the current engine state, scanning only on a cache miss."""
    repo = require_clone(corpus)
    db = db_path(corpus)
    if db.is_file() and not force:
        return db
    db.parent.mkdir(parents=True, exist_ok=True)
    # #4825: parallel test workers (pytest -n) may miss the cache together; one scans, the others wait and reuse it
    with open(db.parent / ".scan.lock", "w") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        if db.is_file() and not force:
            return db
        return _scan_locked(repo, db)


def _scan_locked(repo: Path, db: Path) -> Path:
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import scan_to_db

    if db.exists():
        db.unlink()
    saved = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = os.pathsep.join(p for p in (str(REPO_ROOT), saved) if p)
    try:
        written = scan_to_db(repo, db.parent)
    finally:
        if saved is None:
            os.environ.pop("PYTHONPATH")
        else:
            os.environ["PYTHONPATH"] = saved
    if written != db:
        raise RuntimeError(f"scan wrote {written}, expected {db}")
    return db


def score(corpus: dict[str, Any], force_scan: bool = False) -> tuple[dict[str, Any], str]:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from cobol_answer_key import score as score_key

    if not corpus.get("answer_key"):
        raise ValueError(f"{corpus['name']} has no answer key")
    key = json.loads((REPO_ROOT / corpus["answer_key"]).read_text(encoding="utf-8"))
    if key["ref"] != corpus["ref"]:
        raise ValueError(
            f"{corpus['answer_key']} was verified at {key['ref'][:12]}, the manifest pins {corpus['ref'][:12]}"
        )
    return score_key(require_clone(corpus), key, scan(corpus, force=force_scan))


def excerpt(corpus: dict[str, Any], dest_root: Path = EXCERPTS) -> Path:
    """Rewrites `<dest_root>/<name>/` from the pinned clone: the manifest's excerpt
    files at their corpus paths, the corpus's LICENSE/NOTICE files, and a provenance note."""
    repo = require_clone(corpus)
    dest = dest_root / corpus["name"]
    if dest.exists():
        shutil.rmtree(dest)
    legal = sorted(p.name for p in repo.iterdir() if p.is_file() and p.name.upper().startswith(("LICENSE", "NOTICE")))
    for rel in [*corpus["excerpt"]["files"], *legal]:
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo / rel, target)
    # write_bytes: LF on every OS (write_text's newline= needs Python 3.10)
    (dest / PROVENANCE).write_bytes(
        f"# {corpus['name']} (excerpt)\n\n"
        f"{len(corpus['excerpt']['files'])} files from <{corpus['url']}> at `{corpus['ref']}`, "
        f"unmodified, under that project's license ({corpus['license']}; {', '.join(legal)} copied alongside).\n\n"
        f"{corpus['excerpt']['why']}\n\n"
        "Regenerate with `python tests/tools/mainframe_corpus.py excerpt "
        f"{corpus['name']}` after editing `excerpt.files` in tests/cobol_mainframe/corpora.json.\n".encode()
    )
    return dest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    f = sub.add_parser("fetch")
    f.add_argument("names", nargs="*")
    f.add_argument("--force", action="store_true", help="discard local changes in a clone")
    s = sub.add_parser("scan")
    s.add_argument("names", nargs="*")
    s.add_argument("--force", action="store_true", help="rescan even when a cached DB exists")
    sc = sub.add_parser("score")
    sc.add_argument("names", nargs="*")
    sc.add_argument("--force-scan", action="store_true")
    sc.add_argument("--md", type=Path, help="write the combined markdown here")
    e = sub.add_parser("excerpt")
    e.add_argument("names", nargs="*")
    p = sub.add_parser("path")
    p.add_argument("name")
    p.add_argument("--db", action="store_true", help="print the cached master DB instead of the clone")
    args = ap.parse_args()

    if args.cmd == "list":
        for c in load_manifest():
            key = c["answer_key"] or "no answer key"
            print(f"{c['name']:<40} {c['ref'][:12]} ({c['branch']})  {','.join(c['languages'])}  [{key}]")
        return 0

    if args.cmd == "path":
        corpus = select([args.name])[0]
        print(db_path(corpus) if args.db else clone_path(corpus))
        return 0

    bad = unsafe_path_parts(cache_root())
    if bad:
        print(f"⚠️  {cache_root()} has ignored-directory component(s) {bad}; set {CACHE_ENV} elsewhere.")

    if args.cmd == "fetch":
        for c in fetch_targets(args.names):
            print(f"{c['name']}: {fetch(c, force=args.force)} @ {c['ref'][:12]}")
        return 0

    if args.cmd == "excerpt":
        for c in select(args.names):
            print(f"{c['name']}: {excerpt(c).relative_to(REPO_ROOT)}")
        return 0

    if args.cmd == "scan":
        for c in select(args.names):
            print(f"{c['name']}: {scan(c, force=args.force)}")
        return 0

    chunks = []
    for c in select(args.names):
        if not c.get("answer_key"):
            print(f"{c['name']}: no answer key, skipped")
            continue
        _, md = score(c, force_scan=args.force_scan)
        chunks.append(md)
        print(md)
    if args.md:
        args.md.write_text("\n".join(chunks), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
