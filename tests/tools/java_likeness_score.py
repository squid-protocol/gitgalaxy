#!/usr/bin/env python3
"""Java-likeness of Java trees: how much translated Java reads like Java written by people (#10822 measures by it).

For each tree: the file composition-archetype mix and its nativeness against real-Java baselines
(`gitgalaxy.metrics.nativeness`), composition-fit z over code files, and code markers of COBOL residue (cobolrt calls
and dispatch markers per 100 lines, COBOL-style names, the share of fields still held as mainframe bytes, method sizes).

    python tests/tools/java_likeness_score.py --manifest M.json --out DIR [--baselines B.json] [--jobs N]

M.json: [{"name": ..., "group": ..., "dir": ..., "exclude": ["cobolrt/", ...]}, ...]
B.json: [{"profile": ..., "dir": ... | "db": ..., "path_contains": "/src/main/java/", "repo": url, "commit": sha}, ...]
        extra baselines built from scanned reference trees (java-spring-boot, the shipped one, is always scored).
Writes DIR/<name>/ (the staged tree, its scan DB, per_file.json) and DIR/scores.json.

Reading it: two independently written Java applications (Apache Fineract, Spring PetClinic) score 0.74 against
java-spring-boot and 0.61 against each other (cobol_to_java_examples java-likeness/, 2026-12-10).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import shutil
import sqlite3
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.metrics import nativeness as N  # noqa: E402
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import scan_to_db  # noqa: E402

COBOLRT = ROOT / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt"
TYPE_DECL = re.compile(r"\b(?:class|record|enum|interface)\s+([A-Z]\w*)")
# Runtime helpers a det port calls that are not cobolrt classes: the generated entity codec helper, the call facade's
# reference type, and the CICS task API.
RUNTIME_EXTRA = ("CobolRecords", "CobolRef", "Packed", "Binary", "CobolFiles")
STATIC_CALL = re.compile(r"\b([A-Z]\w*)\.\w+\(")
CONSTANT_DECL = re.compile(r"\bstatic\s+final\s+[\w<>\[\], ?]+?\s+([A-Z][A-Z0-9_]*)\s*[=;]")
ENUM_HEAD = re.compile(r"\benum\s+\w+[^{]*\{")
ENUM_CONSTANT = re.compile(r"^\s*([A-Z][A-Z0-9_]*)\s*(?:\(|,|;|\{|$)")
DISPATCH = re.compile(r"\b(perform|run)\(int\b|case \d+ ->|\bp\d+\(\)")
COBOL_NAME = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+){2,}\b")  # WS_CUST_REC_ID-style identifiers
METHOD = re.compile(
    r"^\s{2,8}(?:public|private|protected|static|final|synchronized|\s)+[\w<>\[\], ?]+\s+\w+\([^;]*\)\s*(?:throws [\w., ]+)?\{\s*$"
)
BYTES_FIELD = re.compile(r"\bprivate (?:final )?Field \w+")
TYPED_FIELD = re.compile(r"\bprivate (?:final )?(?:String|long|int|BigDecimal|boolean|LocalDate|[A-Z]\w*Record)\s+\w+")


def stage(src: Path, dest: Path, exclude: list[str]) -> int:
    shutil.rmtree(dest, ignore_errors=True)
    n = 0
    for f in sorted(src.rglob("*.java")):
        rel = f.relative_to(src).as_posix()
        if any(x in rel for x in exclude) or "/target/" in f"/{rel}":
            continue
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, out)
        n += 1
    return n


def runtime_types() -> set[str]:
    """Every type cobolrt declares (top-level and nested: `StringPart`, `Clause`, `Into` are called unqualified), plus
    the det port's other runtime helpers and the CICS task API (`Cics*`, matched by prefix)."""
    names = set(RUNTIME_EXTRA)
    for f in COBOLRT.rglob("*.java"):
        names.update(TYPE_DECL.findall(read_source(f).text))
    return names


def _declared(texts: list[str]) -> tuple[set[str], set[str]]:
    """The types a tree declares itself, and its constant names (static final fields and enum constants): Java's own
    UPPER_SNAKE names, not COBOL residue."""
    types: set[str] = set()
    constants: set[str] = set()
    for text in texts:
        types.update(TYPE_DECL.findall(text))
        constants.update(CONSTANT_DECL.findall(text))
        for m in ENUM_HEAD.finditer(text):  # enum constants: from the brace to the first `;` or closing brace
            body = re.sub(r"(?s)/\*.*?\*/|//[^\n]*|@\w+(?:\([^()]*\))?", " ", text[m.end() :])
            depth, end = 0, len(body)
            for i, ch in enumerate(body):
                if ch in "({":
                    depth += 1
                elif ch in ")}":
                    if depth == 0:
                        end = i
                        break
                    depth -= 1
                elif ch == ";" and depth == 0:
                    end = i
                    break
            for part in re.sub(r"\([^()]*\)", "", body[:end]).split(","):
                c = ENUM_CONSTANT.match(part.strip().split("{")[0] + " ")
                if c:
                    constants.add(c.group(1))
    return types, constants


def code_markers(tree: Path) -> dict:
    """COBOL residue per 100 code lines. A runtime call is a static call on a cobolrt type (or another det runtime
    helper) that the tree does not declare itself -- a target's own `Result` record is not cobolrt's `Result`; a
    COBOL-style name is an UPPER_SNAKE identifier with 3+ parts that is not one of the tree's constants."""
    loc = calls = dispatch = cobol_names = bytes_f = typed_f = 0
    sizes: list[int] = []
    files = [f for f in sorted(tree.rglob("*.java")) if "/cobolrt/" not in f"/{f.relative_to(tree).as_posix()}"]
    texts = [read_source(f).text for f in files]
    own_types, constants = _declared(texts)
    runtime = runtime_types() - own_types
    for text in texts:
        lines = text.splitlines()
        depth, cur = 0, None
        for ln in lines:
            s = ln.strip()
            if not s or s.startswith(("//", "*", "/*", "import ", "package ")):
                continue
            loc += 1
            calls += sum(t in runtime or (t.startswith("Cics") and t not in own_types) for t in STATIC_CALL.findall(ln))
            dispatch += len(DISPATCH.findall(ln))
            cobol_names += sum(n not in constants for n in COBOL_NAME.findall(ln))
            bytes_f += bool(BYTES_FIELD.search(ln))
            typed_f += bool(TYPED_FIELD.search(ln))
            if cur is None and METHOD.match(ln):
                cur, depth = 0, 0
            if cur is not None:
                cur += 1
                depth += ln.count("{") - ln.count("}")
                if depth <= 0:
                    sizes.append(cur)
                    cur = None
    k = max(loc, 1) / 100
    return {
        "loc": loc,
        # raw counts behind the rates: totals over many trees add up exactly (the likeness ratchet, #10917)
        "counts": {
            "runtime_calls": calls,
            "dispatch_markers": dispatch,
            "cobol_style_names": cobol_names,
            "byte_fields": bytes_f,
            "typed_fields": typed_f,
            "methods": len(sizes),
            "methods_over_60_lines": sum(s > 60 for s in sizes),
        },
        "runtime_calls_per_100_loc": round(calls / k, 2),
        "dispatch_markers_per_100_loc": round(dispatch / k, 3),
        "cobol_style_names_per_100_loc": round(cobol_names / k, 2),
        "byte_backed_field_share": round(bytes_f / max(bytes_f + typed_f, 1), 3),
        "methods": len(sizes),
        "method_lines_median": statistics.median(sizes) if sizes else 0,
        "method_lines_p90": sorted(sizes)[int(0.9 * (len(sizes) - 1))] if sizes else 0,
        "methods_over_60_lines_share": round(sum(s > 60 for s in sizes) / max(len(sizes), 1), 3),
    }


INTERFACE_LABEL = "Interface Declarations Files"
_COMMENT_OR_STRING = re.compile(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\\n])*"', re.S)
_ANY_CLASSLIKE = re.compile(r"\b(?:class|record|enum)\s+\w")
_INSTANCE_FIELD = re.compile(r"^\s*(?:private|protected)\s+[\w<>\[\], ?.]+\s+\w+\s*(?:=|;)", re.M)


def is_interface_only(text: str) -> bool:
    """True when the file declares interfaces and nothing with state: no class, record or enum, no instance field.

    The file brain labels a stateless Port companion "State Mutators"; an interface with no state is an interface.
    """
    code = _COMMENT_OR_STRING.sub(" ", text)
    return (
        re.search(r"\binterface\s+\w", code) is not None
        and not _ANY_CLASSLIKE.search(code)
        and not _INSTANCE_FIELD.search(code)
    )


def archetypes(db: Path, tree: Path | None = None) -> dict:
    con = sqlite3.connect(str(db))
    try:
        cols = {r[1] for r in con.execute("PRAGMA table_info(file_data)")}
        query = (  # older scan DBs have no z column: NULL for every file
            "SELECT file_path, composition_file_archetype, composition_file_z FROM file_data WHERE language='java'"
            if "composition_file_z" in cols
            else "SELECT file_path, composition_file_archetype, NULL FROM file_data WHERE language='java'"
        )
        rows = con.execute(query).fetchall()
        repo = None
        with contextlib.suppress(sqlite3.Error):  # no repo summary in a --db-only scan of a small tree
            repo = con.execute("SELECT repo_archetype FROM repo_summary LIMIT 1").fetchone()
    finally:
        con.close()
    remapped = 0
    if tree is not None:
        fixed = []
        for p, a, zz in rows:
            f = tree / p
            if a != INTERFACE_LABEL and f.is_file() and is_interface_only(read_source(f).text):
                remapped += 1
                a = INTERFACE_LABEL
            fixed.append((p, a, zz))
        rows = fixed
    mix: dict[str, int] = {}
    zs = []
    for _, a, zz in rows:
        mix[a or "Unknown"] = mix.get(a or "Unknown", 0) + 1
        if zz is not None:
            zs.append(float(zz))
    return {
        "files": len(rows),
        "archetype_mix": dict(sorted(mix.items(), key=lambda kv: -kv[1])),
        "fit_z_mean": round(statistics.fmean(zs), 3) if zs else None,
        "fit_z_median": round(statistics.median(zs), 3) if zs else None,
        "within_1_sigma_share": round(sum(abs(v) < 1.0 for v in zs) / len(zs), 3) if zs else None,
        **code_z([(a, zz) for _, a, zz in rows]),
        "interface_remapped": remapped,
        "repo_archetype": repo[0] if repo else None,
        "per_file": [{"path": p, "archetype": a, "z": zz} for p, a, zz in rows],
    }


def code_z(pairs: list) -> dict:
    """z over code files only: a non-code / declarative file has no composition fit (z = 0) and would flatter the mean."""
    zs = [float(z) for a, z in pairs if z is not None and (a or "Unknown") not in N._EXCLUDED_ARCHETYPES]
    return {
        "code_files": len(zs),
        "code_fit_z_mean": round(statistics.fmean(zs), 3) if zs else None,
        "code_fit_z_median": round(statistics.median(zs), 3) if zs else None,
        "code_within_1_sigma_share": round(sum(abs(v) < 1.0 for v in zs) / len(zs), 3) if zs else None,
    }


def scan(name: str, src: Path, out: Path, exclude: list[str]) -> tuple[Path, Path, int]:
    tree = out / name / "java"
    n = stage(src, tree, exclude)
    db = out / name / "scan" / "java_galaxy_master.db"
    if n and not db.is_file():
        scan_to_db(tree, out / name / "scan")
    return tree, db, n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--baselines", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args(argv)
    items = json.loads(a.manifest.read_text())
    baselines = {"java-spring-boot": N.get_baseline("java-spring-boot")}
    for b in json.loads(a.baselines.read_text()) if a.baselines else []:
        db = (
            Path(b["db"])
            if b.get("db")
            else scan(f"baseline-{b['profile']}", Path(b["dir"]), a.out, b.get("exclude", []))[1]
        )
        baselines[b["profile"]] = N.build_baseline_from_dbs(
            [str(db)],
            profile=b["profile"],
            language="java",
            repo=b.get("repo", ""),
            commit=b.get("commit", ""),
            scope=b.get("scope", ""),
            path_contains=b.get("path_contains"),
        )
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "baselines.json").write_text(json.dumps(baselines, indent=1) + "\n")

    def one(it: dict) -> dict:
        tree, db, n = scan(it["name"], Path(it["dir"]), a.out, it.get("exclude", []))
        res = {"name": it["name"], "group": it.get("group", ""), "dir": it["dir"], "java_files": n}
        if not n:
            return res
        res.update(code_markers(tree))
        arch = archetypes(db, tree)
        (a.out / it["name"] / "per_file.json").write_text(json.dumps(arch.pop("per_file"), indent=1) + "\n")
        res.update(arch)
        res["nativeness"] = {}
        for prof, base in baselines.items():
            r = N.score_db(db, profile=prof, baseline=base, min_files=3).to_dict()
            res["nativeness"][prof] = {
                k: r.get(k)
                for k in (
                    "nativeness_score",
                    "verdict_tier",
                    "js_distance",
                    "tv_distance",
                    "cosine_similarity",
                    "offender_share",
                    "low_sample",
                    "repo_archetype_expected",
                )
            }
        return res

    with ThreadPoolExecutor(a.jobs) as ex:
        results = list(ex.map(one, items))
    (a.out / "scores.json").write_text(json.dumps(results, indent=1) + "\n")
    for r in results:
        nat = r.get("nativeness", {}).get("java-spring-boot", {})
        print(
            f"{r['name']:40s} files={r['java_files']:5d} z_mean={r.get('fit_z_mean')} nat={nat.get('nativeness_score')} "
            f"rt/100={r.get('runtime_calls_per_100_loc')}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
