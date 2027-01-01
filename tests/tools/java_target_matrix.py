"""
Compile-check the COBOL -> Java generator under a matrix of target configs (#3613).

For each config below, generate the Spring Boot project from one refactored staging
directory and run the real build (`mvn compile` or `gradle compileJava`). A config
passes only when the generated project compiles. Needs a JDK (JAVA_HOME, per Java
version: JDK_17 / JDK_21 env vars override) plus Maven, and Gradle for the gradle rows.

    python tests/tools/java_target_matrix.py <corpus dir> [--work DIR] [--only NAME ...] [--scan]

--scan refactors against a fresh engine scan, so the generator also builds from the
verified skeleton (#3614): CICS endpoints and COMMAREA / channel DTOs (#3615).

    python tests/tools/java_target_matrix.py <corpus dir> --same-as <base checkout> [--only ...]

--same-as decides whether a build is needed at all: it generates the Java (both the
plain and the --scan path, every selected config) with this checkout's code and with
the code at <base checkout>, and exits 0 when every file is identical -- the base
already compiled, so compiling again proves nothing. It exits 1 when anything differs
or either side fails to generate (then build). With GITHUB_OUTPUT set it writes
`identical=true|false`. --no-build generates without compiling. GITGALAXY_CODE_ROOT
chooses the checkout whose `gitgalaxy` package is imported (default: this one). With
<base checkout> = this checkout, each path is generated once (it is its own base).

The same runner is what #3121 puts in CI.
"""

from __future__ import annotations

import argparse
import filecmp
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(os.environ.get("GITGALAXY_CODE_ROOT") or Path(__file__).resolve().parents[2]).resolve()
sys.path.insert(0, str(REPO_ROOT))
from launcher_exe import launcher_executable  # noqa: E402
from maven_exe import (  # noqa: E402
    GRADLE_DAEMON_ARG,
    gradle_utf8_env,
    maven_utf8_env,
    mvn_executable,
    run_gradle_retrying_resolution,
    run_maven_retrying_resolution,
)

_TIMESTAMP = re.compile(rb"gitgalaxy_(clean|java_spring)_[0-9]{8}_[0-9]{6}")

MATRIX: dict[str, dict] = {
    "default": {},
    "java21": {"java": {"version": 21}},
    "plain-classes": {"java": {"data_classes": "plain"}},
    "plain-records": {"java": {"data_classes": "plain", "dto_style": "record"}},
    "lombok-records": {"java": {"dto_style": "record"}},
    "boot-3.3": {"spring_boot": {"version": "3.3.5"}},
    "db2": {"database": {"engine": "db2", "ddl_auto": "validate"}},
    "oracle": {"database": {"engine": "oracle"}},
    "mysql": {"database": {"engine": "mysql"}},
    "h2": {"database": {"engine": "h2", "ddl_auto": "create-drop"}},
    "minimal": {
        "features": {
            "batch": False,
            "ebcdic_decoder": False,
            "rest_controllers": False,
            "mock_services": False,
            "agent_tickets": False,
        }
    },  # fmt: skip
    "gradle": {"java": {"build_tool": "gradle"}},
    "gradle-plain-21": {"java": {"build_tool": "gradle", "data_classes": "plain", "version": 21}},
    "ui-thymeleaf": {"ui": {"flavour": "thymeleaf"}},  # #3619: BMS screens as web pages
    "ui-openapi-plain": {"ui": {"flavour": "openapi-only"}, "java": {"data_classes": "plain"}},  # + REST, plain
    "messaging-jms": {"integration": {"messaging": "jms"}},  # #3620: MQ / TD on a JMS broker, @JmsListener
    "messaging-kafka-plain": {"integration": {"messaging": "kafka"}, "java": {"data_classes": "plain"}},
}


def _jdk(version: int) -> str:
    return os.environ.get(f"JDK_{version}") or os.environ.get("JAVA_HOME", "")


# What decides an engine scan: the whole package, but not the translator and the two controllers (the generation side),
# except the stand-in copybooks and the CICS container table the scan itself reads (#5142).
_SCAN_FREE = (
    "gitgalaxy/tools/cobol_to_java/",
    "gitgalaxy/cobol_to_java_controller.py",
    "gitgalaxy/cobol_refractor_controller.py",
)
_SCAN_READS = ("gitgalaxy/tools/cobol_to_java/det/copy/", "gitgalaxy/tools/cobol_to_java/cics_task_containers.py")


def scan_key(root: Path, corpus: Path) -> str:
    """A digest of everything an engine scan of `corpus` depends on: the scan-deciding files of the checkout at
    `root`, the corpus bytes and the Python version. A scan kept under it is the scan this code would make."""
    h = hashlib.blake2b(digest_size=16)
    h.update(f"{sys.version_info[:2]}|{corpus.name}".encode())
    for base, is_code in ((root, True), (corpus, False)):
        for f in sorted(base.rglob("*")):
            rel = f.relative_to(base).as_posix()
            if not f.is_file() or "__pycache__" in f.parts or ".git" in f.parts or f.suffix == ".pyc":
                continue
            if is_code and (
                not rel.startswith("gitgalaxy/") or (rel.startswith(_SCAN_FREE) and not rel.startswith(_SCAN_READS))
            ):
                continue
            h.update(f"{'E' if is_code else 'C'}:{rel}\0".encode())
            h.update(f.read_bytes())
    return h.hexdigest()


def refactor(corpus: Path, work: Path, scan: bool = False, scan_cache: Path | None = None) -> Path:
    """Refactor `corpus` into a clean room. With `scan_cache`, the engine scan (about 90 s on dsf) is kept under
    `scan_key` and reused by any run whose scan-deciding code and corpus are the same (#5142)."""
    from gitgalaxy import cobol_refractor_controller
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import scan_to_db

    src = work / corpus.name
    if src.exists():  # a clean room left by an earlier run in the same --work: start it again from the corpus
        shutil.rmtree(src)
    shutil.copytree(corpus, src, ignore=shutil.ignore_patterns(".git"))
    args = [str(src)]
    if scan and scan_cache is not None:
        kept = scan_cache / scan_key(REPO_ROOT, corpus)
        db = kept / f"{corpus.name}_galaxy_master.db"
        if not (kept / ".complete").is_file():
            # the head and the base side scan side by side and may share this key: build aside, publish by rename
            aside = scan_cache / f"{kept.name}.{os.getpid()}.tmp"
            shutil.rmtree(aside, ignore_errors=True)
            made = scan_to_db(src, aside)
            if made.name != db.name:
                raise FileNotFoundError(f"scan wrote {made}, not {db.name}")
            (aside / ".complete").write_text("", encoding="utf-8")
            try:
                aside.rename(kept)
            except OSError:  # the other side published first (or a stale half dir is there): ours is the same scan
                if not (kept / ".complete").is_file():
                    shutil.rmtree(kept, ignore_errors=True)
                    aside.rename(kept)
                else:
                    shutil.rmtree(aside, ignore_errors=True)
        mine = work / "scan_db" / db.name  # the refactor may write beside its DB: never the kept copy
        mine.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(db, mine)
        args += ["--galaxy-db", str(mine)]
    elif scan:
        args.append("--scan")
    with patch("sys.argv", ["cobol-refractor", *args]):
        cobol_refractor_controller.main()
    return next(work.glob(f"{corpus.name}_gitgalaxy_clean_*"))


def generate(clean: Path, name: str, config: dict, work: Path, header: Path | None = None) -> Path:
    """cobol-to-java on a clean room under `config`; `header` is a text file every generated Java
    file starts with (as a block comment), none by default."""
    import json

    from gitgalaxy import cobol_to_java_controller

    cfg = work / f"{name}.json"
    cfg.write_text(json.dumps(config), encoding="utf-8")
    for old in clean.parent.glob(f"{clean.name.replace('clean', 'java_spring')}"):
        shutil.rmtree(old)
    head = header or work / "none.txt"
    with patch("sys.argv", ["cobol-to-java", str(clean), "--config", str(cfg), "--header", str(head)]):
        cobol_to_java_controller.main()
    out = clean.parent / clean.name.replace("clean", "java_spring")
    dest = work / f"java_{name}"
    if dest.exists():
        shutil.rmtree(dest)
    out.rename(dest)
    return dest


def normalize(project: Path) -> None:
    """Blank the run's timestamps (the clean-room name the audit and tickets cite) so two runs compare."""
    for f in project.rglob("*"):
        if f.is_file():
            data = f.read_bytes()
            fixed = _TIMESTAMP.sub(rb"gitgalaxy_\1_TIMESTAMP", data)
            if fixed != data:
                f.write_bytes(fixed)


def _same_tree(a: Path, b: Path) -> list[str]:
    """Relative paths that differ between two trees (missing on either side, or different bytes)."""
    diffs: list[str] = []

    def walk(cmp: filecmp.dircmp, rel: str) -> None:
        diffs.extend(f"{rel}{n}" for n in cmp.left_only + cmp.right_only + cmp.funny_files)
        _match, mismatch, errors = filecmp.cmpfiles(cmp.left, cmp.right, cmp.common_files, shallow=False)
        diffs.extend(f"{rel}{n}" for n in mismatch + errors)
        for name, sub in cmp.subdirs.items():
            walk(sub, f"{rel}{name}/")

    walk(filecmp.dircmp(a, b), "")
    return diffs


def build_input(rel: str) -> bool:
    """Whether a generated project's file is read by the build: the sources and resources
    under src/, and the Maven / Gradle build files. Porting tickets, worklists, audits and
    traceability are reports -- a change there cannot break a compile."""
    top = rel.split("/", 1)[0]
    return top in ("src", "gradle", "pom.xml", "gradle.properties") or top.endswith((".gradle", ".gradle.kts"))


def _cached(cache: Path | None, name: str) -> Path | None:
    """A base generation kept from an earlier run of the same base commit, or None."""
    tree = cache / name if cache else None
    return tree if tree and (tree / ".complete").is_file() else None


def _keep(cache: Path | None, tree: Path) -> None:
    """Keep a base generation's projects (not the corpus copy or the clean room) for the next run."""
    if cache is None:
        return
    dest = cache / tree.name
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    for project in tree.glob("java_*"):
        shutil.copytree(project, dest / project.name)
    (dest / ".complete").write_text("", encoding="utf-8")


def same_as(
    corpus: Path,
    base: Path,
    only: list[str] | None,
    work: Path,
    base_cache: Path | None = None,
    scan_cache: Path | None = None,
) -> tuple[bool, str]:
    """(identical, why): generate with this checkout and with `base`, both paths, and compare
    what the build reads (`build_input`). The generations are independent processes, so they
    run side by side; the base's come from `base_cache` when an earlier run of the same base
    commit kept them there (the caller keys the cache on that commit). When `base` is this
    checkout (the run that seeds main's caches), the two sides are the same generation, so it
    runs once, as the base, and stands for both (#12728). Each generation prints its time."""
    me = Path(__file__).resolve()
    runs = []
    trees: dict[str, Path] = {}
    own_base = base.resolve() == REPO_ROOT
    sides = [("base", base.resolve())] if own_base else [("head", REPO_ROOT), ("base", base.resolve())]
    for side, root in sides:
        for scan in (False, True):
            out = work / f"{side}{'_scan' if scan else ''}"
            kept = _cached(base_cache, out.name) if side == "base" else None
            if kept:
                trees[out.name] = kept
                continue
            cmd = [sys.executable, str(me), str(corpus), "--work", str(out), "--no-build"]
            cmd += (["--scan"] if scan else []) + (["--only", *only] if only else [])
            cmd += ["--scan-cache", str(scan_cache)] if scan and scan_cache else []
            env = dict(os.environ, GITGALAXY_CODE_ROOT=str(root), PYTHONPATH=str(root))
            runs.append((side, scan, out, cmd, env))

    def run(item):
        out, cmd, env = item[2], item[3], item[4]
        started = time.monotonic()
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=3600)  # noqa: S603
        print(f"generated {out.name} in {time.monotonic() - started:.0f} s", flush=True)
        return item, proc

    with ThreadPoolExecutor(max_workers=max(len(runs), 1)) as pool:
        for (side, scan, out, _cmd, _env), proc in pool.map(run, runs):
            if proc.returncode != 0:
                return False, f"{side} failed to generate ({'scan' if scan else 'plain'} path): {proc.stderr[-400:]}"
            trees[out.name] = out
            (out / ".complete").write_text("", encoding="utf-8")  # the build step may reuse it (--generated)
            if side == "base":
                _keep(base_cache, out)
    if own_base:
        trees.update({f"head{path}": trees[f"base{path}"] for path in ("", "_scan")})
    diffs: list[str] = []
    reports: list[str] = []
    for path in ("", "_scan"):
        head, base_tree = trees[f"head{path}"], trees[f"base{path}"]
        projects = sorted(p.name for p in head.glob("java_*")) or ["(none)"]
        if projects != sorted(p.name for p in base_tree.glob("java_*")):
            return False, f"different configs generated{path}"
        for name in projects:
            for d in _same_tree(head / name, base_tree / name):
                (diffs if build_input(d) else reports).append(f"{name}{path}/{d}")
    if diffs:
        return False, f"{len(diffs)} build input(s) differ, e.g. {', '.join(diffs[:5])}"
    if reports:
        return True, (
            f"every build input is identical to the base's; {len(reports)} report file(s) differ and need no "
            f"compile, e.g. {', '.join(reports[:3])}"
        )
    return True, "every generated file is identical to the base's"


_ERROR_MARKERS = ("ERROR", "error:", "FAILURE:", "What went wrong", "Could not ", "Execution failed")


def build_errors(output: str) -> str:
    """The lines that say why a build failed. Gradle's failure text carries neither ERROR nor
    `error:`, so it is matched by its own markers; output with no marker falls back to its last
    lines, never an empty cause (#8090). A "What went wrong" block is kept whole, up to Gradle's
    next `* ` header: the `> cause` follows a line that carries a marker itself (#10056)."""
    lines = output.splitlines()
    keep: list[str] = []
    in_wrong = False
    for ln in lines:
        if "What went wrong" in ln:
            in_wrong = True
        elif ln.startswith("* "):
            in_wrong = False
        if any(m in ln for m in _ERROR_MARKERS) or (in_wrong and ln.strip()):
            keep.append(ln)
    if not keep:
        keep = [ln for ln in lines if ln.strip()][-8:]
    return "\n".join(keep[:12])


def build(project: Path, version: int, m2: Path) -> tuple[bool, str]:
    env = dict(os.environ, JAVA_HOME=_jdk(version))
    env["PATH"] = str(Path(env["JAVA_HOME"]) / "bin") + os.pathsep + env["PATH"]
    if (project / "build.gradle").exists():
        cmd = [
            launcher_executable("gradle", env),
            "-q",
            "--no-daemon",
            "compileJava",
            f"-Dorg.gradle.java.installations.paths={env['JAVA_HOME']}",
            GRADLE_DAEMON_ARG,
        ]
        env = gradle_utf8_env(env)
        run = run_gradle_retrying_resolution  # #8671
    else:
        run = run_maven_retrying_resolution  # #8674: a Central hiccup earns one -U rerun with backoff
        cmd = [mvn_executable(), "-q", "-B", "compile", f"-Dmaven.repo.local={m2}"]
        env = maven_utf8_env(env)
    proc = run(cmd, cwd=project, env=env, timeout=1800)
    return proc.returncode == 0, build_errors(proc.stdout + proc.stderr)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("corpus", type=Path)
    ap.add_argument("--work", type=Path, default=None)
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--m2", type=Path, default=Path.home() / ".m2" / "repository")
    ap.add_argument("--scan", action="store_true", help="refactor against an engine scan (the skeleton path)")
    ap.add_argument(
        "--summary", type=Path, default=None, help="append a Markdown results table (e.g. $GITHUB_STEP_SUMMARY)"
    )
    ap.add_argument("--no-build", action="store_true", help="generate (and normalize) without compiling")
    ap.add_argument("--same-as", type=Path, default=None, metavar="BASE", help="exit 0 when the Java is unchanged")
    ap.add_argument(
        "--base-cache", type=Path, default=None, help="with --same-as: keep / reuse the base's generation here"
    )
    ap.add_argument(
        "--scan-cache",
        type=Path,
        default=None,
        help="keep / reuse the engine scan here, keyed on the scan-deciding code and the corpus (#5142)",
    )
    ap.add_argument(
        "--generated",
        type=Path,
        default=None,
        metavar="DIR",
        help="build the java_<config> projects a --same-as run already generated in DIR (skips the refactor)",
    )
    args = ap.parse_args()
    unknown = sorted(set(args.only or []) - set(MATRIX))
    if unknown:
        ap.error(f"unknown config(s) {unknown}; configs are {', '.join(MATRIX)}")
    work = args.work or Path(tempfile.mkdtemp(prefix="java_matrix_"))
    work.mkdir(parents=True, exist_ok=True)
    if args.same_as:
        identical, why = same_as(args.corpus.resolve(), args.same_as, args.only, work, args.base_cache, args.scan_cache)
        print(f"{'IDENTICAL' if identical else 'CHANGED'}: {args.corpus.name}: {why}", flush=True)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
                fh.write(f"identical={'true' if identical else 'false'}\n")
        if args.summary:
            with args.summary.open("a", encoding="utf-8") as fh:
                verdict = (
                    "unchanged: compile skipped (the base already compiles)" if identical else "changed: compiling"
                )
                fh.write(f"### Generated Java: {args.corpus.name}: {verdict}\n\n{why}\n\n")
        return 0 if identical else 1
    spec = importlib.util.find_spec("gitgalaxy")
    origin = Path(spec.origin).resolve() if spec and spec.origin else None
    if origin is None or origin.parents[1] != REPO_ROOT:
        print(f"error: gitgalaxy would be imported from {origin}, not {REPO_ROOT}", file=sys.stderr)
        return 2
    clean = (
        None if args.generated else refactor(args.corpus.resolve(), work, scan=args.scan, scan_cache=args.scan_cache)
    )
    failed = 0
    rows = [
        f"### Generated Java compiles: {args.corpus.name}{' (engine scan)' if args.scan else ''}",
        "",
        "| config | result |",
        "|---|---|",
    ]
    for name, config in MATRIX.items():
        if args.only and name not in args.only:
            continue
        project = args.generated / f"java_{name}" if args.generated else generate(clean, name, config, work)
        if args.no_build:
            normalize(project)
            continue
        version = config.get("java", {}).get("version", 17)
        ok, errors = build(project, version, args.m2) if project.is_dir() else (False, f"{project} was not generated")
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"\n{errors}" if errors and not ok else ""), flush=True)
        detail = "" if ok else " -- " + " / ".join(errors.splitlines()[:3]).replace("|", "/")
        rows.append(f"| `{name}` | {'PASS' if ok else 'FAIL'}{detail} |")
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(rows) + "\n\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
