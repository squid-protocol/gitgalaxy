#!/usr/bin/env python3
"""SOP-003 pilot, step P0: draw the seeded uniform random function sample (phase R1) for one language (#8863).

    python tests/tools/sop003_draw_sample.py --lang python --crucible DIR [--m 300] [--seed 8863] [--write]

R1 is a uniform random sample of M functions from the pinned corpus, drawn with no reference to the engine, the parser oracle or any rule, so it
is independent of everything SOP-003 scores. Functions are enumerated with Python's `ast` (the independent boundary the protocol requires); the
join to the engine's own function units is by file and start line, as in family_oracle.py, and unmatched functions are counted later, not here.
The frame is exactly the parser oracle's file set: every file under the crucible's `data/` tree (all subdirectories, not only `data/<lang>`) whose
extension the language's oracle accepts, the same set `family_oracle_sweep.py` scores. A function is identified the way the oracle matches an engine
row: by (name, line), where a decorated function is reachable by its `def` line and by its first decorator's line, so both are recorded.
The output lists identities only (file, lines, name), never labels and never any engine output.
See docs/agents/labelled-sample-protocol.md section 4.1.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import random
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUPPORTED = {"python": (".py", ".pyi", ".pyw")}  # the same extensions as family_oracle's Python oracle


def enumerate_functions(data_dir: Path, exts: tuple[str, ...]) -> tuple[list[dict], dict]:
    """Every function or method definition in the oracle's file set under data_dir, in a stable order (sorted path, then start line).

    Returns (functions, frame): `frame` records the file list hash and the files that were skipped because they do not parse, so the frame can be
    compared with the engine's table and a changed corpus is detected.
    """
    found: list[dict] = []
    files: list[str] = []
    unparseable: list[str] = []
    for path in sorted(p for p in data_dir.rglob("*") if p.is_file() and p.name.lower().endswith(exts)):
        rel = path.relative_to(data_dir).as_posix()
        files.append(rel)
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, ValueError):
            unparseable.append(rel)  # no independent boundaries; reported, never dropped silently
            continue
        defs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for n in sorted(defs, key=lambda d: d.lineno):
            first_decorator = n.decorator_list[0].lineno if n.decorator_list else None
            found.append(
                {"file": rel, "start": n.lineno, "alias_start": first_decorator, "end": n.end_lineno, "name": n.name}
            )
    frame = {
        "files": len(files),
        "file_list_sha256": hashlib.sha256("\n".join(files).encode("utf-8")).hexdigest(),
        "unparseable_files": len(unparseable),
        "unparseable_list": unparseable,
    }
    return found, frame


def draw(functions: list[dict], m: int, seed: int) -> list[dict]:
    """A seeded uniform random sample without replacement; the whole list when it has no more than m functions (a census)."""
    if len(functions) <= m:
        return list(functions)
    return sorted(random.Random(seed).sample(functions, m), key=lambda f: (f["file"], f["start"]))


def _git_describe(path: Path) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(path), "describe", "--tags", "--exact-match"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _git_head(path: Path) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", required=True, choices=sorted(SUPPORTED))
    ap.add_argument("--crucible", required=True, help="the pinned language-crucible checkout")
    ap.add_argument("--m", type=int, default=300)
    ap.add_argument("--seed", type=int, default=8863)
    ap.add_argument("--write", action="store_true", help="write docs/agents/sop003-<lang>-r1-sample.json")
    a = ap.parse_args(argv)
    crucible = Path(a.crucible)
    funcs, frame = enumerate_functions(crucible / "data", SUPPORTED[a.lang])
    sample = draw(funcs, a.m, a.seed)
    out = {
        "protocol": "SOP-003-v1 (draft)",
        "phase": "R1",
        "language": a.lang,
        "corpus_commit": _git_head(crucible),
        "corpus_tag": _git_describe(crucible),
        "seed": a.seed,
        "m": a.m,
        "frame": {"root": "data/ (all subdirectories, the oracle's file set)", **frame},
        "population_functions": len(funcs),
        "census": len(funcs) <= a.m,
        "functions": sample,
    }
    text = json.dumps(out, indent=1) + "\n"
    if a.write:
        path = ROOT / "docs" / "agents" / f"sop003-{a.lang}-r1-sample.json"
        path.write_text(text, encoding="utf-8")
        print(f"sop003_draw_sample: wrote {path.relative_to(ROOT)} ({len(sample)} of {len(funcs)} functions)")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
