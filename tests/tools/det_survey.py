#!/usr/bin/env python3
"""How far the deterministic translator (gitgalaxy/tools/cobol_to_java/det) gets on whole estates -- every COBOL
program of each mainframe corpus, not only the ones with an equivalence case.

    python tests/tools/det_survey.py --work DIR [--corpus NAME ...] [--no-compile]

Per corpus: the estate is generated once (java_target_matrix, config h2) and built (`mvn -o compile`); each
program is translated onto its generated service and the port compiled (javac) against the built estate. Per
program: its statements, how many translate, the holes by reason, whether the port compiles. A survey measures
translation, not correctness -- proving a port needs its equivalence case (tests/tools/det_port.py).
DIR/survey.json, DIR/survey.md.

What-if mode (#4270 `cics_census.py blockers --unmask`): `--unmask CHECK` translates with ONE refusal check of the
det translator switched off (det.source.UNMASKABLE, through det.source.survey_unmask -- this tool is its only caller),
`--program PATH` (repeatable, relative to its corpus) limits the run to those programs, and `--estate-from DIR` reuses
the generated estates of an earlier survey (DIR/<corpus>/estate) instead of generating them again. Every row of an
--unmask run carries "unmasked": CHECK -- a what-if, not a translation."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parent.parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO_ROOT))
import job_cores  # noqa: E402
from maven_exe import DEPENDENCY_CLASSPATH_GOAL, maven_utf8_env, mvn_executable  # noqa: E402

PKG = "com.gitgalaxy.modernized"
PKG_DIR = PKG.replace(".", "/")
EXTS = {".cbl", ".cob", ".cobol"}
COPY_EXTS = {".cpy", ".copy", ".cbl", ".cob", ""}
# (estate, program basename lower-cased) -> copy libraries borrowed from another corpus, relative to the estate's root,
# searched after the estate's own. Each entry is an owner ruling (evidence policy section 11).
BORROWED_COPY_DIRS: dict[tuple[str, str], tuple[str, ...]] = {
    # #11170, owner 2026-12-16, register X85: LGCMAREA, which example-health-apis does not publish
    ("example-health-apis", "hcp1bu01.cbl"): ("../cics-genapp/base/src",),
}


def is_program_path(rel_parts: tuple[str, ...]) -> bool:
    """#8075: a program of the corpus is not under a hidden directory. The scan (aperture) skips `.expanded/` (IBM's
    compile-listing copies of each program, with the COPY members spliced in), so the estate's forge builds one Db2
    repository per program from the real source; surveying the copy as a second program keyed its statements by the
    expanded file's line numbers and found no repository method (10 of 58 programs on example-health-apis)."""
    return not any(part.startswith(".") for part in rel_parts[:-1]) and ".git" not in rel_parts


# #4904: timeouts for mvn and javac operations
MVN_COMPILE_TIMEOUT = (
    900  # seconds: hang guard, well above the slowest honest run (normal estate mvn compile time (~30-60s))
)
MVN_CLASSPATH_TIMEOUT = 600  # seconds: hang guard, well above the slowest honest run (normal dependency:build-classpath resolution (~15-30s))
JAVAC_PORT_TIMEOUT = (
    300  # seconds: hang guard, well above the slowest honest run (normal javac compilation of translated port (~5-10s))
)


def jdk() -> str:
    return os.environ.get("JDK_17") or os.environ.get("JAVA_HOME") or "/usr/lib/jvm/java-17-openjdk-amd64"


def _mvn_compile_estate(project: Path, work: Path) -> bool:
    env = maven_utf8_env(dict(os.environ, JAVA_HOME=jdk()))
    log = work / "mvn.log"
    with log.open("wb") as fh:
        try:
            rc = subprocess.run([mvn_executable(env), "-q", "-o", "compile", "-DskipTests"], cwd=project, env=env, stdout=fh,  # noqa: S607
                                stderr=subprocess.STDOUT, check=False,
                                timeout=MVN_COMPILE_TIMEOUT).returncode  # fmt: skip
        except subprocess.TimeoutExpired:
            fh.write(f"\n[ERROR] mvn compile timed out after {MVN_COMPILE_TIMEOUT}s\n".encode())
            rc = 124
    return rc == 0


def estate(
    corpus: Path,
    work: Path,
    *,
    compile_estate: bool = True,
    scan_cache: Path | None = None,
) -> tuple[Path, bool]:
    """(the generated project, whether it built). Skips `mvn compile` when `compile_estate=False` (--no-compile)
    and reuses `equivalence_cache.refactor` for git-backed corpora (#5142)."""
    done = work / "project.txt"
    if done.is_file():
        project_str, status = done.read_text(encoding="utf-8").split()[:2]
        project = Path(project_str)
        if status == "built":
            return project, True
        if status == "generated" and compile_estate:
            ok = _mvn_compile_estate(project, work)
            done.write_text(f"{project} {'built' if ok else 'failed'}\n", encoding="utf-8")
            return project, ok
        return project, False
    import equivalence_cache
    import java_target_matrix as jtm

    work.mkdir(parents=True, exist_ok=True)
    if scan_cache is not None:
        clean = jtm.refactor(corpus, work, scan=True, scan_cache=scan_cache)
    elif (corpus / ".git").exists():
        clean = equivalence_cache.refactor(corpus, work, scan=True)
    else:
        clean = jtm.refactor(corpus, work, scan=True)
    project = jtm.generate(clean, "h2", jtm.MATRIX["h2"], work)
    if not compile_estate:
        done.write_text(f"{project} generated\n", encoding="utf-8")
        return project, False
    ok = _mvn_compile_estate(project, work)
    done.write_text(f"{project} {'built' if ok else 'failed'}\n", encoding="utf-8")
    return project, ok


def copy_dirs(corpus: Path) -> list[Path]:
    """Every directory holding a copybook-like member, the program's own first."""
    dirs = sorted({p.parent for p in corpus.rglob("*") if p.is_file() and p.suffix.lower() in COPY_EXTS
                   and ".git" not in p.parts})  # fmt: skip
    return dirs


def classpath(project: Path) -> str:
    """The estate's compile classpath: its built classes and the dependencies its pom declares (#4172) --
    resolved by Maven from the local repository, offline, once per estate. Never every jar under ~/.m2: another
    project's javac plugins there (built for a newer Java) crash javac."""
    out = project / "target" / "survey-classpath.txt"
    if not out.is_file():
        env = maven_utf8_env(dict(os.environ, JAVA_HOME=jdk()))
        goal = DEPENDENCY_CLASSPATH_GOAL
        argv = [mvn_executable(env), "-q", goal, "-Dmdep.includeScope=compile", f"-Dmdep.outputFile={out}"]
        try:
            res = subprocess.run([argv[0], "-o", *argv[1:]], cwd=project, env=env, capture_output=True, text=True, encoding="utf-8",  # noqa: S603, S607
                                 check=False, timeout=MVN_CLASSPATH_TIMEOUT)  # fmt: skip
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"{project}: mvn dependency:build-classpath timed out after {MVN_CLASSPATH_TIMEOUT}s"
            ) from exc
        if res.returncode:  # the plugin not yet in the local repository: fetched once
            try:
                res = subprocess.run(
                    argv,
                    cwd=project,
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=False,
                    timeout=MVN_CLASSPATH_TIMEOUT,
                )  # noqa: S603, S607
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    f"{project}: mvn dependency:build-classpath timed out after {MVN_CLASSPATH_TIMEOUT}s"
                ) from exc
        if res.returncode or not out.is_file():
            raise RuntimeError(f"{project}: mvn dependency:build-classpath failed: {(res.stdout + res.stderr)[-400:]}")
    deps = out.read_text(encoding="utf-8").strip()
    return os.pathsep.join(p for p in [str(project / "target/classes"), deps] if p)


def work_key(program: str) -> str:
    """A program's work directory name: its path in the corpus, not its file name -- two members called SAM1 in
    different folders would otherwise share (and race on) one directory under --jobs (#4172)."""
    return program.replace("\\", "/").replace("/", "__")


_CICS_TRANSFER = re.compile(r"\bEXEC\s+CICS\s+(?:LINK|XCTL)\b(.*?)\bEND-EXEC\b", re.S)
_CICS_PROGRAM_OPT = re.compile(r"\bPROGRAM\s*\(\s*([^)]+?)\s*\)")
_PROGRAM_NAME = re.compile(r"^[A-Z0-9@#$]{1,8}$")


def static_cics_links(source_text: str) -> list[str]:
    """Static EXEC CICS LINK / XCTL PROGRAM(...) targets from COBOL source text (#4803)."""
    import cics_census as cc

    src = cc.fixed_format_text(source_text)
    data_div, _, proc_div = src.partition("PROCEDURE DIVISION")
    body = proc_div if proc_div else src
    targets: set[str] = set()
    for m in _CICS_TRANSFER.finditer(body):
        pm = _CICS_PROGRAM_OPT.search(m.group(1))
        if not pm:
            continue
        arg = pm.group(1).strip()
        if len(arg) >= 2 and arg[0] == arg[-1] and arg[0] in ("'", '"'):
            cand = arg[1:-1].strip()
        elif re.fullmatch(r"[A-Z][A-Z0-9-]*", arg) and proc_div:
            vals = re.findall(
                rf"\b{re.escape(arg)}\b[^.]*?\bVALUE\s+(?:IS\s+)?['\"]([A-Z0-9@#$ _-]+)['\"]",
                data_div,
            )
            cands = {v.strip() for v in vals if v.strip()}
            cand = next(iter(cands)) if len(cands) == 1 else ""
        else:
            cand = ""
        if cand and _PROGRAM_NAME.fullmatch(cand):
            targets.add(cand)
    return sorted(targets)


def survey_program(
    program: Path,
    corpus: Path,
    project: Path,
    dirs: list[Path],
    work: Path,
    unmask: str | None = None,
    layouts: str | None = "engine",
    *,
    estate_files: dict[str, Any] | None = None,
    source_text: str | None = None,
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """`profile`: the translation profile (`--style`, `--typed`, `--groups`, `--idiomatic`, `--telemetry`); None is
    the product default (typed groups). `layouts` (#5649): the translator's record-layout mode: "engine" (the engine's layouts taken; a record
    that does not pair with the engine's fields is the row's error, LayoutDisagrees), or None (the translator's own alone)."""
    import contextlib

    import equivalence_java as ej
    from equivalence_common import engine_layouts  # #5649: the engine's record layouts, shared with det_port

    from gitgalaxy.tools.cobol_to_java.det import source as S

    from gitgalaxy.core.cics_macro_level import ASSEMBLER_SUFFIXES
    from gitgalaxy.tools.cobol_to_java.det import hlasm
    from gitgalaxy.tools.cobol_to_java.det import program as P

    row: dict[str, Any] = {"program": str(program.relative_to(corpus))}
    if unmask:
        row["unmasked"] = unmask  # a what-if: one refusal check was off (det.source.survey_unmask)
    svc = ej._service_class(program.stem.upper())
    stub_file = project / "src/main/java" / PKG_DIR / "service" / f"{svc}.java"
    stub = stub_file.read_text(encoding="utf-8") if stub_file.is_file() else f"public class {svc} {{\n}}\n"
    row["stub"] = stub_file.is_file()
    if not row["stub"] and program.suffix.lower() in ASSEMBLER_SUFFIXES:
        stub = hlasm.service_stub(program.stem, PKG)  # #5859: the forge makes none for an HLASM program
    borrowed = BORROWED_COPY_DIRS.get((corpus.name, program.name.lower()), ())
    # resolved: the engine's layouts must read a borrowed member as outside the estate
    own = [program.parent, *[d for d in dirs if d != program.parent], *[(corpus / d).resolve() for d in borrowed]]
    what_if = S.survey_unmask(unmask) if unmask else contextlib.nullcontext()
    cics_links: list[str] = []
    if program.suffix.lower() in EXTS:
        if source_text is None:
            from gitgalaxy.core.source_text import read_source

            try:
                source_text = read_source(program).text
            except OSError:
                source_text = None
        if source_text is not None:
            cics_links = static_cics_links(source_text)
    files_map = P.estate_files(project) if estate_files is None else estate_files
    try:
        with what_if:
            lay = engine_layouts(project, corpus, row["program"], layouts) if layouts else None
            r = P.translate(
                program, own, stub, PKG, files_map, project, layouts=lay, **translate_options(program, profile)
            )
    except Exception as e:  # a program the translator cannot take is a result
        row["error"] = f"{type(e).__name__}: {str(e)[:300]}"
        row["where"] = traceback.extract_tb(e.__traceback__)[-1].name
        if cics_links:
            row["cics_links"] = cics_links
        return row
    port = work / "ports" / work_key(row["program"]) / "service"
    port.mkdir(parents=True, exist_ok=True)
    (port / f"{r.service}.java").write_text(r.java, encoding="utf-8")
    companions = [x for x in getattr(r, "extra", []) if x.stats.get("companion")]  # the idiomatic passes' record DTOs
    for x in companions:
        (port / f"{x.service}.java").write_text(x.java, encoding="utf-8")
    row.update({"statements": r.stats["statements"], "translated": r.stats["translated"],
                "holes": list(r.stats["holes"]), "inferred": r.stats.get("inferred", []),
                "kind": "cics" if "runTask(CicsTask" in stub else "call" if "handleCall(" in stub else
                "batch" if "runBatch(" in stub else "other"})  # fmt: skip
    if r.stats.get("program"):
        row["program_id"] = r.stats["program"]
    if r.stats.get("callees"):
        row["callees"] = sorted(r.stats["callees"])
    if cics_links:
        row["cics_links"] = cics_links
    if r.stats.get("engine_layouts"):
        row["engine_layouts"] = r.stats[
            "engine_layouts"
        ]  # {"engine": records laid by the engine, "own": by the translator}
    if r.stats.get("readability"):
        row["readability"] = r.stats["readability"]
    if profile:
        row["style"] = r.stats.get("style")
        if r.stats.get("idiomatic"):
            row["idiomatic"] = r.stats["idiomatic"]
        if companions:
            row["companions"] = [x.service for x in companions]
    return row


def translate_options(program: Path, profile: dict[str, Any] | None) -> dict[str, Any]:
    """det.program.translate keyword arguments for `profile` (empty: the product default, typed groups, #10822, which
    the API itself leaves off). Telemetry is per program: the
    counts recorded for its PROGRAM-ID (the file stem), else none -- the exit route never rewrites without evidence."""
    opts: dict[str, Any] = {"typed": True, "groups": True}
    if not profile:
        return opts
    opts.update({k: profile[k] for k in ("style", "typed", "groups", "idiomatic", "emit_companions") if k in profile})
    counts = (profile.get("telemetry") or {}).get(program.stem.upper())
    if counts is not None:
        opts["telemetry_counts"] = counts
    return opts


def _survey_worker(
    task: tuple[
        Path,
        Path,
        Path,
        list[Path],
        Path,
        str | None,
        str | None,
        dict[str, Any] | None,
        str | None,
        dict[str, Any] | None,
    ],
) -> dict[str, Any]:
    """Top-level worker wrapper for ProcessPoolExecutor parallel translation."""
    prog, corpus, project, dirs, work, unmask, layouts, estate_files, source_text, profile = task
    return survey_program(
        prog,
        corpus,
        project,
        dirs,
        work,
        unmask,
        layouts,
        estate_files=estate_files,
        source_text=source_text,
        profile=profile,
    )


def assembler_rows(
    corpus: Path, only: set[str] | None = None, translate: Callable[[Path], dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    """#5158: one row per CICS Assembler / macro-level assembler member of `corpus` (.asm / .mac ..., the suffixes of
    gitgalaxy.core.cics_macro_level), refused by name exactly as det refuses the same text (source.assembler_refusal),
    so the census counts them with the COBOL programs. A member with no evidence (a macro table, a BMS map source, a plain
    assembler program, a non-CICS .mac) has no row. `only`: corpus-relative paths. #5859: a CICS Assembler member inside
    the HLASM subset (det/hlasm.py) is lowered to COBOL and is no refusal: its row is `translate(member)` (the survey
    row of the lowered program), or a name-only row when no `translate` is given."""
    from gitgalaxy.core.cics_macro_level import ASSEMBLER_SUFFIXES
    from gitgalaxy.core.source_text import read_source
    from gitgalaxy.tools.cobol_to_java.det import source as S

    rows = []
    members = sorted(
        p
        for p in corpus.rglob("*")
        if p.is_file() and p.suffix.lower() in ASSEMBLER_SUFFIXES and ".git" not in p.relative_to(corpus).parts
    )
    for member in members:
        rel = member.relative_to(corpus).as_posix()
        if only is not None and rel not in only:
            continue
        try:
            raw = read_source(member).text.splitlines()
        except OSError:
            continue
        why = S.assembler_refusal(raw, str(member))
        if not why:
            continue
        try:
            lowered = S.assembler_lowered(raw, str(member)) is not raw
        except S.MacroLevelCics as e:
            why, lowered = str(e), False
        if lowered:
            rows.append(translate(member) if translate else {"program": rel, "kind": "cics"})
        else:
            rows.append({"program": rel, "error": f"{S.MacroLevelCics.__name__}: {why}", "kind": "assembler"})
    return rows


def compile_port(row: dict[str, Any], work: Path, runtime: Path, cp: str) -> None:
    src = work / "ports" / work_key(row["program"])
    out = work / "classes" / work_key(row["program"])
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    files = [str(p) for p in src.rglob("*.java")] + [str(p) for p in runtime.rglob("*.java")]
    try:
        res = subprocess.run([str(Path(jdk()) / "bin/javac"), "-nowarn", "-encoding", "UTF-8", "--release", "17",  # noqa: S603
                              "-proc:none", "-cp", cp, "-d", str(out), *files], capture_output=True, text=True, encoding="utf-8",
                             check=False, timeout=JAVAC_PORT_TIMEOUT)  # fmt: skip
        row["compiles"] = res.returncode == 0
        if res.returncode:
            row["compile_errors"] = [ln for ln in res.stderr.splitlines() if ": error:" in ln][:5]
    except subprocess.TimeoutExpired:
        row["compiles"] = False
        row["compile_errors"] = [f"javac timed out after {JAVAC_PORT_TIMEOUT}s"]


def hole_reason(h: str) -> str:
    """'line 123: EXEC EXEC CICS: X not modelled' -> a reason without the specifics."""
    why = h.split(": ", 1)[1] if ": " in h else h
    why = re.sub(r"'[^']*'|\"[^\"]*\"", "'…'", why)
    why = re.sub(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b", "<name>", why)  # data / paragraph names
    return why[:90]


def markdown(rows_by: dict[str, list[dict[str, Any]]]) -> str:
    lines = ["# Deterministic translation survey", "",
             ("Every COBOL program of each corpus translated onto its generated service and compiled against the "
             "built estate. Translation only: a port is proven by its equivalence case (tests/tools/det_port.py)."), "",
             "| corpus | programs | translated whole | with holes | refused | statements | translated | compiles |",
             "|---|---|---|---|---|---|---|---|"]  # fmt: skip
    reasons: Counter[str] = Counter()
    refusals: Counter[str] = Counter()
    tot = Counter()
    for corpus, all_rows in rows_by.items():
        rows = [r for r in all_rows if "copy_member" not in r and "not_program" not in r]  # #7901, #8112
        ok = [r for r in rows if "statements" in r]
        whole = sum(1 for r in ok if not r["holes"])
        st = sum(r["statements"] for r in ok)
        tr = sum(r["translated"] for r in ok)
        comp = sum(1 for r in ok if r.get("compiles"))
        tot.update({"p": len(rows), "w": whole, "h": len(ok) - whole, "e": len(rows) - len(ok), "s": st, "t": tr,
                    "c": comp})  # fmt: skip
        lines.append(f"| {corpus} | {len(rows)} | {whole} | {len(ok) - whole} | {len(rows) - len(ok)} | {st:,} | "
                     f"{tr:,} ({100 * tr / max(st, 1):.1f}%) | {comp} |")  # fmt: skip
        for r in ok:
            for h in r["holes"]:
                reasons[hole_reason(h)] += 1
        for r in rows:
            if "error" in r:
                refusals[re.sub(r"/\S+", "<path>", r["error"])[:110]] += 1
    lines.append(f"| **all** | **{tot['p']}** | **{tot['w']}** | **{tot['h']}** | **{tot['e']}** | **{tot['s']:,}** | "
                 f"**{tot['t']:,} ({100 * tot['t'] / max(tot['s'], 1):.1f}%)** | **{tot['c']}** |")  # fmt: skip
    copies: Counter[str] = Counter(
        r["copy_member"] for all_rows in rows_by.values() for r in all_rows if "copy_member" in r
    )
    if copies:  # #7901: listed with the reason, not counted (a count, so a census member is never named)
        lines += ["", "## Copy members (not counted as programs)", "", "| members | why |", "|---|---|"]
        lines += [f"| {n} | {why} |" for why, n in copies.most_common()]
    others: Counter[str] = Counter(
        r["not_program"] for all_rows in rows_by.values() for r in all_rows if "not_program" in r
    )
    if others:  # #8112: listed with the reason, not counted
        lines += ["", "## Listings and duplicates (not counted as programs)", "", "| files | why |", "|---|---|"]
        lines += [f"| {n} | {why} |" for why, n in others.most_common()]
    lines += ["", "## Holes by reason", "", "| statements | reason |", "|---|---|"]
    lines += [f"| {n} | {why} |" for why, n in reasons.most_common(40)]
    lines += ["", "## Programs not translated at all", "", "| programs | why |", "|---|---|"]
    lines += [f"| {n} | {why} |" for why, n in refusals.most_common(30)]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--corpus", action="append", help="a corpus name (default: every fetched one)")
    ap.add_argument("--no-compile", action="store_true")
    ap.add_argument("--jobs", type=job_cores.jobs, default=job_cores.default_jobs(8))
    ap.add_argument("--program", action="append", help="only this program (its path in the corpus; repeatable)")
    ap.add_argument("--unmask", help="WHAT-IF: translate with this refusal check off (det.source.UNMASKABLE)")
    ap.add_argument("--layouts", choices=["engine", "off"], default="engine",
                    help="record layouts (#5649): the engine's alone (default), or the translator's own alone")  # fmt: skip
    ap.add_argument("--estate-from", type=Path, help="reuse DIR/<corpus>/estate of an earlier survey")
    ap.add_argument("--scan-cache", type=Path, help="optional engine scan cache directory (#5142)")
    ap.add_argument("--style", choices=("dispatch", "structured"), help="translation profile: paragraph style")
    ap.add_argument(
        "--typed", action=argparse.BooleanOptionalAction, default=None, help="translation profile: typed fields"
    )
    ap.add_argument(
        "--groups",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="translation profile: typed groups (with --typed; on unless --no-groups)",
    )
    ap.add_argument(
        "--idiomatic", action="store_true", default=None, help="translation profile: the #10728 idiomatic passes"
    )
    ap.add_argument(
        "--emit-companions", action="store_true", default=None, help="translation profile: #10696 Port/Codec companions"
    )
    ap.add_argument(
        "--telemetry",
        type=Path,
        help="translation profile: JSON {PROGRAM-ID: {rule: hits}} of cobolrt RuleTelemetry, the exit route's evidence",
    )
    args = ap.parse_args()
    profile: dict[str, Any] | None = {k: v for k in ("style", "typed", "groups", "idiomatic", "emit_companions")
                                      if (v := getattr(args, k)) is not None}  # fmt: skip
    if args.telemetry:
        profile["telemetry"] = json.loads(args.telemetry.read_text(encoding="utf-8"))
    profile = profile or None
    import mainframe_corpus as mc

    root = mc.cache_root() if hasattr(mc, "cache_root") else Path(os.environ["GITGALAXY_MAINFRAME_CORPORA"])
    names = args.corpus or sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.startswith("_"))
    from gitgalaxy.tools.cobol_to_java.det import program as P
    from gitgalaxy.tools.cobol_to_java.det.source import bms_copybooks

    rows_by: dict[str, list[dict[str, Any]]] = {}
    for name in names:
        corpus = root / name
        work = args.work / name
        reuse = args.estate_from / name / "estate" / "project.txt" if args.estate_from else None
        if reuse is not None and reuse.is_file() and not (work / "estate" / "project.txt").is_file():
            (work / "estate").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(reuse, work / "estate" / "project.txt")
        try:
            project, built = estate(
                corpus,
                work / "estate",
                compile_estate=not args.no_compile,
                scan_cache=args.scan_cache,
            )
        except (Exception, SystemExit) as e:  # an estate the generator cannot take is a result too -- also when the
            # refactor controller sys.exit()s ("No executable COBOL files found"), which silently ended the whole
            # survey with status 0 and no survey.json
            # #4735: when the corpus's COBOL-named files are saved ISPF editor screens, say so (not `SystemExit: 0`)
            from gitgalaxy.core.cobol_source_format import ispf_screens

            screens = ispf_screens(corpus)
            msg = (f"generation failed: not a COBOL program: ISPF editor screen ({screens[0][0]}: {screens[0][1]})"
                   if screens else f"generation failed: {type(e).__name__}: {e}")  # fmt: skip
            rows_by[name] = [{"program": "(estate)", "error": msg}]
            continue
        # the runtime for this estate (needed only when compiling ports)
        runtime = work / "runtime"
        if not args.no_compile:
            shutil.rmtree(runtime, ignore_errors=True)
            for rel, text in P.project_runtime(PKG, project).items():
                (runtime / rel).parent.mkdir(parents=True, exist_ok=True)
                (runtime / rel).write_text(text, encoding="utf-8")
        # symbolic maps the estate does not check in, generated from its BMS sources (after its own copybooks)
        bms = [p for p in corpus.rglob("*") if p.is_file() and p.suffix.lower() == ".bms" and ".git" not in p.parts]
        made = bms_copybooks(bms, work / "bms-copy")
        dirs = [*copy_dirs(corpus), work / "bms-copy"]
        print(f"{name}: {len(made)} symbolic maps generated from BMS", flush=True)
        progs = sorted(
            p
            for p in corpus.rglob("*")
            if p.is_file() and p.suffix.lower() in EXTS and is_program_path(p.relative_to(corpus).parts)
        )
        if args.program:
            wanted = {Path(p).as_posix() for p in args.program}
            progs = [p for p in progs if p.relative_to(corpus).as_posix() in wanted]
        import cics_census as cc

        from gitgalaxy.core.source_text import read_source

        # #7901: a copy member has no program row
        srcs = {p: read_source(p).text for p in progs}
        copies = {p: cc.copy_member_reason(srcs[p]) for p in progs}
        # #8112: compile listings, expanded copies and duplicate PROGRAM-IDs are listed, never surveyed as programs
        others = cc.not_program_rows(
            {p.as_posix(): srcs[p] for p in progs if not copies[p]},
            {p.as_posix(): p.relative_to(corpus).parts for p in progs},
        )
        layouts_mode = None if args.layouts == "off" else args.layouts
        estate_files_map = P.estate_files(project)
        rows: list[dict[str, Any]] = [{}] * len(progs)
        todo_idx: list[int] = []
        todo_tasks: list[
            tuple[
                Path,
                Path,
                Path,
                list[Path],
                Path,
                str | None,
                str | None,
                dict[str, Any] | None,
                str | None,
                dict[str, Any] | None,
            ]
        ] = []
        for idx, p in enumerate(progs):
            rel = p.relative_to(corpus).as_posix()
            if copies[p]:
                rows[idx] = {"program": rel, "copy_member": copies[p]}
            elif p.as_posix() in others:
                rows[idx] = {"program": rel, "not_program": others[p.as_posix()]}
            else:
                todo_idx.append(idx)
                todo_tasks.append(
                    (p, corpus, project, dirs, work, args.unmask, layouts_mode, estate_files_map, srcs[p], profile)
                )
        if args.jobs > 1 and len(todo_tasks) > 1:
            with ProcessPoolExecutor(max_workers=min(args.jobs, len(todo_tasks))) as ex:
                translated_rows = list(ex.map(_survey_worker, todo_tasks))
        else:
            translated_rows = [_survey_worker(t) for t in todo_tasks]
        for idx, row in zip(todo_idx, translated_rows, strict=True):
            rows[idx] = row
        if args.unmask != "cics-macro-level":  # that what-if reads them as COBOL: they are no COBOL
            rows += assembler_rows(
                corpus,
                {Path(p).as_posix() for p in args.program} if args.program else None,
                partial(
                    survey_program,
                    corpus=corpus,
                    project=project,
                    dirs=dirs,
                    work=work,
                    unmask=args.unmask,
                    layouts=layouts_mode,
                    estate_files=estate_files_map,
                    profile=profile,
                ),
            )
        if built and not args.no_compile:
            cp = classpath(project)
            todo = [r for r in rows if "statements" in r]
            with ThreadPoolExecutor(max_workers=args.jobs) as ex:
                list(ex.map(compile_port, todo, [work] * len(todo), [runtime] * len(todo), [cp] * len(todo)))
        for r in rows:
            r["estate_built"] = built
        rows_by[name] = rows
        n_copies = sum(1 for r in rows if "copy_member" in r)  # #7901
        n_other = sum(1 for r in rows if "not_program" in r)  # #8112
        print(
            f"{name}: {len(rows) - n_copies - n_other} programs"
            + (f", {n_copies} copy members" if n_copies else "")
            + (f", {n_other} listings/duplicates" if n_other else ""),
            flush=True,
        )
    (args.work / "survey.json").write_text(json.dumps(rows_by, indent=1) + "\n", encoding="utf-8")
    (args.work / "survey.md").write_text(markdown(rows_by), encoding="utf-8")
    print((args.work / "survey.md").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
