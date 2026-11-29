#!/usr/bin/env python3
"""SOP-003 pilot, step P0: draw the seeded uniform random function sample (phase R1) for one language (#8863).

    python tests/tools/sop003_draw_sample.py --lang python --crucible DIR [--m 300] [--seed 8863] [--write]

R1 is a uniform random sample of M functions from the pinned corpus, drawn with no reference to the engine, the parser oracle or any rule, so it
is independent of everything SOP-003 scores. Functions are enumerated with Python's `ast` (the independent boundary the protocol requires); the
join to the engine's own function units is by file and start line, as in family_oracle.py, and unmatched functions are counted later, not here.
The output lists identities only (file, start and end line, name), never labels and never any engine output.
See docs/agents/labelled-sample-protocol.md section 4.1.
"""

from __future__ import annotations

import argparse
import ast
import json
import random
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUPPORTED = {"python": "*.py"}


def enumerate_functions(data_dir: Path, pattern: str) -> list[dict]:
    """Every function or method definition under data_dir, in a stable order (sorted path, then start line)."""
    found: list[dict] = []
    for path in sorted(data_dir.rglob(pattern)):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, ValueError):
            continue  # a file that does not parse has no independent boundaries
        rel = path.relative_to(data_dir).as_posix()
        defs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for n in sorted(defs, key=lambda d: d.lineno):
            found.append({"file": rel, "start": n.lineno, "end": n.end_lineno, "name": n.name})
    return found


def draw(functions: list[dict], m: int, seed: int) -> list[dict]:
    """A seeded uniform random sample without replacement; the whole list when it has no more than m functions (a census)."""
    if len(functions) <= m:
        return list(functions)
    return sorted(random.Random(seed).sample(functions, m), key=lambda f: (f["file"], f["start"]))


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
    funcs = enumerate_functions(crucible / "data" / a.lang, SUPPORTED[a.lang])
    sample = draw(funcs, a.m, a.seed)
    out = {
        "protocol": "SOP-003-v1 (draft)",
        "phase": "R1",
        "language": a.lang,
        "corpus_commit": _git_head(crucible),
        "seed": a.seed,
        "m": a.m,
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
