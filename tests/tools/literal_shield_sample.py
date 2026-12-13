#!/usr/bin/env python3
"""Hand-read sample for a literal shield with no usable tree-sitter oracle (owner policy 2026-11-30: traps + 30 random literals read
by hand, 0 wrong spans).

    python tests/tools/literal_shield_sample.py --lang tcl --n 30 --seed 1130
    python tests/tools/literal_shield_sample.py --lang zscript --files a.zs b.zs --n 30

For every corpus file of the language (or the given files), the shield runs on `Prism.split_streams()`'s code stream, the text the
engine really shields. A literal is a maximal run of delimiter/interior characters (`MASK_DELIM` / `MASK_STRING`; a kept
interpolation hole splits it). `n` literals are drawn uniformly at random with a fixed seed and printed with their file, line
number, the source lines they cover (up to 6) and a caret row under the blanked characters, so a reader can mark each right or
wrong. Comments are not sampled (they are not literals).
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

from gitgalaxy.core import literal_shields as ls  # noqa: E402
from gitgalaxy.core.prism import Prism  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

_LIT = {ls.MASK_DELIM, ls.MASK_STRING}


def literal_spans(code: str, lang: str) -> list[tuple[int, int]]:
    mask = ls.literal_mask(code, lang) or bytearray(len(code))
    spans: list[tuple[int, int]] = []
    i, n = 0, len(mask)
    while i < n:
        if mask[i] in _LIT:
            j = i
            while j < n and mask[j] in _LIT:
                j += 1
            if code[i:j].strip():
                spans.append((i, j))
            i = j
        else:
            i += 1
    return spans


def render(code: str, a: int, b: int, max_lines: int = 6) -> str:
    ls0 = code.rfind("\n", 0, a) + 1
    le = code.find("\n", b)
    le = len(code) if le < 0 else le
    out = []
    pos = ls0
    for k, line in enumerate(code[ls0:le].split("\n")):
        if k >= max_lines:
            out.append(f"    ... ({code[ls0:le].count(chr(10)) + 1 - max_lines} more lines)")
            break
        marks = "".join("^" if a <= pos + c < b else " " for c in range(len(line)))
        out.append("    " + line)
        out.append("    " + marks.rstrip())
        pos += len(line) + 1
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--lang", required=True)
    ap.add_argument("--files", nargs="*", type=Path)
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=1130)
    args = ap.parse_args(argv)
    if args.files:
        files = args.files
    else:
        import literal_shield_oracle as lso

        files = lso.corpus_files(lso.default_root(), args.lang)
    prism = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    pool: list[tuple[Path, str, int, int]] = []
    for p in files:
        code = prism.split_streams(read_source(p).text, args.lang)["code_stream"]
        pool.extend((p, code, a, b) for a, b in literal_spans(code, args.lang))
    rnd = random.Random(args.seed)  # noqa: S311 -- a reproducible draw, not a secret
    pick = rnd.sample(pool, min(args.n, len(pool)))
    print(f"{args.lang}: {len(files)} files, {len(pool)} literals, {len(pick)} drawn (seed {args.seed})")
    for k, (p, code, a, b) in enumerate(pick, 1):
        line = code.count("\n", 0, a) + 1
        print(f"\n[{k}] {p.name}:{line} ({b - a} chars, {code.count(chr(10), a, b) + 1} lines)")
        print(render(code, a, b))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
