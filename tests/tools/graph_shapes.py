#!/usr/bin/env python3
"""The graph shape catalog runner (#3641 step 4).

`tests/graph_shapes/<lang>/catalog.toml` holds numbered syntactic shapes of imports and calls, each a tiny
multi-file fixture with the edges it should produce, plus decoys that must produce none. Every case is scanned
on its own (nothing resolves across cases) and the engine's edges are compared exactly:

    supported        the engine's edges are `expect`
    gap              a known engine gap (`issue`): the edges are `observed`, not `expect`
    out-of-contract  deliberately not drawn (`why`): the edges are `observed`
    truth-bug        the engine is right and a referee is wrong (`why`): the edges are `expect`

A case whose edges move fails, in either direction: a fixed gap must be flipped to `supported`.

    python tests/tools/graph_shapes.py [lang] [--only ID ...] [--ci]

See tests/graph_shapes/README.md.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
SHAPES = REPO_ROOT / "tests" / "graph_shapes"

LANG_CODES = {
    "python": "PY",
    "javascript": "JS",
    "typescript": "TS",
    "ruby": "RB",
    "go": "GO",
    "java": "JV",
    "rust": "RS",
    "php": "PHP",
    "c": "C",
    "cpp": "CPP",
    "csharp": "CS",
    "objective-c": "OC",
    "kotlin": "KT",
    "swift": "SW",
    "scala": "SCA",
    "lua": "LUA",
    "dart": "DART",
    "zig": "ZIG",
    "perl": "PL",
    "scheme": "SC",
    "shell": "SH",
    "powershell": "PS",
    "solidity": "SOL",
    "tcl": "TCL",
    "fortran": "FTN",
    "apex": "APX",
    "haskell": "HS",
    "elixir": "EX",
    "erlang": "ERL",
    "julia": "JL",
    "ocaml": "ML",
    "fsharp": "FS",
    "r": "R",
    "groovy": "GV",
    "matlab": "MAT",
    "ada": "ADA",
    "hcl": "HCL",
    "html": "HTML",
    "css": "CSS",
    "makefile": "MK",
    "nim": "NIM",
    "crystal": "CR",
    "cobol": "COBOL",
    "jcl": "JCL",
    "rexx": "REXX",
    "pli": "PLI",
    "hlasm": "HLASM",
    "bms": "BMS",
    "csd": "CSD",
    "db2_sql": "SQL",
    "postgresql": "PG",
    "sqlite": "SQLITE",
    "dockerfile": "DKR",
    "batch": "BAT",
    "clist": "CLST",
    "easytrieve": "EZT",
    "assembly": "ASM",
    "agc_assembly": "AGC",
    "yacc": "YACC",
    "acs": "ACS",
    "zscript": "ZS",
    "m4": "M4",
    "abap": "ABAP",
    "livecode": "LC",
    "yaml": "YAML",
    "markdown": "MD",
    "hlo": "HLO",
    "mlir": "MLIR",
    "glsl": "GLSL",
    "embedded_python": "EPY",
}
# #10722: a JCL step's program or procedure is a file-level edge in edge_data (core/invocation_resolver.py: kind
# `exec`, and `call` for the programs a step reaches), not an fcall row. The JCL catalog pins those edges.
INVOCATION_LANGS = frozenset({"jcl"})
KINDS = {"import": "IMP", "call": "CALL"}
STATUSES = ("supported", "gap", "out-of-contract", "truth-bug")
DECOYS = ("string", "comment", "name")
_PINNED = ("gap", "out-of-contract")  # statuses whose edges differ from `expect` and are pinned in `observed`
_KEYS = frozenset({"id", "kind", "title", "shape", "decoy", "status", "issue", "why", "files", "expect", "observed"})

_CALLS_SQL = """
SELECT sf.file_path, sfn.func_name, df.file_path, dfn.func_name, dfn.start_line, dc.class_name, c.kind
FROM fcall_data c
JOIN file_data sf ON sf.id = c.src_file_id
JOIN file_data df ON df.id = c.dst_file_id
LEFT JOIN function_data sfn ON sfn.id = c.src_func_id
LEFT JOIN function_data dfn ON dfn.id = c.dst_func_id
LEFT JOIN class_data dc ON dc.id = c.dst_class_id
WHERE c.kind != 'macro'
"""
_IMPORTS_SQL = """
SELECT s.file_path, d.file_path
FROM edge_data e
JOIN file_data s ON s.id = e.src_file_id
JOIN file_data d ON d.id = e.dst_file_id
WHERE e.edge_kind = 'import' AND s.id != d.id
"""
# duplicate definitions of one name in one file: only these need `@line` to be told apart
_INVOCATIONS_SQL = """
SELECT s.file_path, d.file_path, e.edge_kind
FROM edge_data e
JOIN file_data s ON s.id = e.src_file_id
JOIN file_data d ON d.id = e.dst_file_id
WHERE e.edge_kind IN ('call', 'exec') AND s.id != d.id
"""
_DUPLICATES_SQL = """
SELECT f.file_path, fn.func_name FROM function_data fn JOIN file_data f ON f.id = fn.file_id
GROUP BY f.file_path, fn.func_name HAVING COUNT(*) > 1
"""


def catalog_path(lang: str) -> Path:
    return SHAPES / lang / "catalog.toml"


def case_errors(case: dict[str, Any], lang: str) -> list[str]:
    """Every way one catalog entry breaks the format."""
    cid = str(case.get("id", "<no id>"))
    errors = [f"unknown key {k!r}" for k in sorted(set(case) - _KEYS)]
    kind, status, decoy = case.get("kind"), case.get("status"), case.get("decoy")
    if kind not in KINDS:
        errors.append(f"kind must be one of {sorted(KINDS)}")
    elif not re.fullmatch(rf"{KINDS[kind]}-{LANG_CODES[lang]}-\d{{3}}", cid):
        errors.append(f"id must be {KINDS[kind]}-{LANG_CODES[lang]}-NNN")
    if not case.get("title"):
        errors.append("title is required")
    if decoy is not None and decoy not in DECOYS:
        errors.append(f"decoy must be one of {list(DECOYS)}")
    if decoy is None and not case.get("shape"):
        errors.append("shape (the miner's key) is required unless the case is a decoy")
    files = case.get("files")
    if not files:
        errors.append("files is required")
    for rel in files or {}:
        if os.path.isabs(rel) or ".." in Path(rel).parts:
            errors.append(f"file {rel!r} must stay inside the case")
    if not isinstance(case.get("expect"), list):
        errors.append("expect must be a list (empty when no edge is right)")
    if status not in STATUSES:
        errors.append(f"status must be one of {list(STATUSES)}")
        return [f"{cid}: {e}" for e in errors]
    if status in _PINNED:
        if "observed" not in case:
            errors.append(f"{status} needs `observed` (the engine's edges today)")
        elif sorted(case["observed"]) == sorted(case.get("expect") or []):
            errors.append(f"{status} with observed == expect is `supported`")
    elif "observed" in case:
        errors.append(f"{status} takes no `observed`")
    if status == "gap" and not isinstance(case.get("issue"), int):
        errors.append("gap needs `issue` (a number)")
    if status in ("out-of-contract", "truth-bug") and not case.get("why"):
        errors.append(f"{status} needs `why`")
    return [f"{cid}: {e}" for e in errors]


def load_catalog(lang: str, path: Path | None = None) -> list[dict[str, Any]]:
    cases = tomllib.loads((path or catalog_path(lang)).read_text(encoding="utf-8")).get("case", [])
    errors = [e for c in cases for e in case_errors(c, lang)]
    errors += [f"{i}: duplicate id" for i, n in Counter(c.get("id") for c in cases).items() if n > 1]
    if errors or not cases:
        raise ValueError("invalid shape catalog:\n" + "\n".join(errors or ["no cases"]))
    return cases


def verdict(case: dict[str, Any], edges: list[str]) -> str | None:
    """None when the engine's edges are the ones this entry's status pins, else why not."""
    got, want = sorted(edges), sorted(case["expect"])
    status = case["status"]
    if status not in _PINNED:
        return None if got == want else f"{status}: expected {want}, engine drew {got}"
    if got == sorted(case["observed"]):
        return None
    if got == want:
        return f"{status} now draws the expected edges: set status = 'supported' and drop `observed`"
    return f"{status}: pinned {sorted(case['observed'])}, engine drew {got}"


def write_case(case: dict[str, Any], root: Path) -> None:
    for rel, text in case["files"].items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def read_edges(db: Path, kind: str, lang: str = "") -> list[str]:
    conn = sqlite3.connect(db)
    try:
        if kind == "import":
            return sorted({f"{s} -> {d}" for s, d in conn.execute(_IMPORTS_SQL)})
        invocations = set()
        if lang in INVOCATION_LANGS:
            invocations = {f"{s} -> {d} [{k}]" for s, d, k in conn.execute(_INVOCATIONS_SQL)}
        duplicates = set(conn.execute(_DUPLICATES_SQL))
        edges = set()
        for src, caller, dst, func, line, cls, link in conn.execute(_CALLS_SQL):
            name = func or cls or "?"
            if (dst, name) in duplicates:
                name += f"@{line}"
            tag = "" if link == "call" else f" [{link}]"
            edges.add(f"{src}:{caller or '<module>'} -> {dst}:{name}{tag}")
        return sorted(edges | invocations)
    finally:
        conn.close()


def _scan_child(lang: str, out: Path, only: list[str]) -> None:
    """Scan every case in this process (one interpreter start for the whole catalog)."""
    sys.path.insert(0, str(TOOLS))
    from call_graph_resolution import _scan

    found: dict[str, list[str]] = {}
    for case in load_catalog(lang):
        if only and case["id"] not in only:
            continue
        with tempfile.TemporaryDirectory(prefix="shape_") as tmp:
            root = Path(tmp) / "repo"
            write_case(case, root)
            db = _scan(root)
            found[case["id"]] = read_edges(db, case["kind"], lang)
            shutil.rmtree(db.parent, ignore_errors=True)
    out.write_text(json.dumps(found), encoding="utf-8")


def scan_catalog(lang: str, only: list[str] | None = None) -> dict[str, list[str]]:
    """id -> the engine's edges. The scan settings go to a child process only, never this one."""
    env = dict(os.environ)
    env.update(PYTHONPATH=str(REPO_ROOT), GITGALAXY_DISABLE_GIT_HISTORY="1", GALAXYSCOPE_MAX_WORKERS="1")
    env.setdefault("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    with tempfile.TemporaryDirectory(prefix="shapes_") as tmp:
        out = Path(tmp) / "edges.json"
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), lang, "--scan-child", str(out), "--only", *(only or [])],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if proc.returncode != 0 or not out.exists():
            raise RuntimeError(f"shape scan failed ({proc.returncode}): {proc.stderr[-2000:]}")
        return json.loads(out.read_text(encoding="utf-8"))


def render(cases: list[dict[str, Any]], edges: dict[str, list[str]]) -> tuple[str, int]:
    """(the grid, how many cases moved off their pinned result)."""
    lines, failed = [], 0
    for case in cases:
        why = verdict(case, edges[case["id"]])
        failed += why is not None
        decoy = f" (decoy: {case['decoy']})" if case.get("decoy") else ""
        lines.append(
            f"{'FAIL' if why else 'ok  '} {case['id']:<12} {case['status']:<15} {case['title']}{decoy}"
            + (f"\n       {why}" if why else "")
        )
    totals = Counter(c["status"] for c in cases)
    lines.append(", ".join(f"{totals[s]} {s}" for s in STATUSES if totals[s]) + f"; {failed} moved")
    return "\n".join(lines), failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("lang", nargs="?", default="python", choices=sorted(LANG_CODES))
    parser.add_argument("--only", nargs="*", default=[], help="case ids")
    parser.add_argument("--ci", action="store_true", help="exit 1 when any case moved")
    parser.add_argument("--scan-child", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.scan_child:
        _scan_child(args.lang, args.scan_child, args.only)
        return 0
    cases = [c for c in load_catalog(args.lang) if not args.only or c["id"] in args.only]
    text, failed = render(cases, scan_catalog(args.lang, args.only))
    print(text)
    return 1 if args.ci and failed else 0


if __name__ == "__main__":
    sys.exit(main())
