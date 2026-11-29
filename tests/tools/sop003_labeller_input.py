#!/usr/bin/env python3
"""SOP-003 pilot, step P0: the frozen labeller input for a Python function (#8863).

    python tests/tools/sop003_labeller_input.py --data CRUCIBLE/data --sample docs/agents/sop003-python-r1-sample.json --index 0

What a labeller sees for one sampled function, and nothing else: the function's whole span (decorators through the last line, nested definitions included, as
the parser oracle counts it), the file's import block, and the headers of the classes that enclose it, each with the file's own line numbers. It never
contains the engine's output, the parser's verdict, the family names' scores, the stratum or the source. The rendering is deterministic and
`RENDERER_VERSION` is hashed into the labels file, so a change to what labellers see is detected. See docs/agents/labelled-sample-protocol.md (section 2, 5).
"""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

RENDERER_VERSION = "sop003-labeller-input-v1"


def _numbered(lines: list[str], first: int) -> str:
    return "\n".join(f"{first + i:>5}  {line}" for i, line in enumerate(lines))


def render(source: str, name: str, start: int, alias_start: int | None = None) -> dict | None:
    """The labeller input for the function (name, start line), or None when the function is not in the source (reported by the caller)."""
    tree = ast.parse(source)
    lines = source.splitlines()
    target = None
    parents: dict[ast.AST, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            first_decorator = node.decorator_list[0].lineno if node.decorator_list else None
            if node.lineno == start or (alias_start is not None and first_decorator == alias_start):
                target = node
    if target is None:
        return None
    first = target.decorator_list[0].lineno if target.decorator_list else target.lineno
    imports = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    import_lines = [(n.lineno, "\n".join(lines[n.lineno - 1 : n.end_lineno])) for n in imports]
    classes = []
    cur = parents.get(target)
    while cur is not None:
        if isinstance(cur, ast.ClassDef):
            classes.append(cur)
        cur = parents.get(cur)
    parts = []
    if import_lines:
        parts.append("# imports in this file\n" + "\n".join(f"{n:>5}  {t}" for n, t in import_lines))
    for cls in reversed(classes):  # outermost first
        parts.append(f"# enclosing class\n{cls.lineno:>5}  {lines[cls.lineno - 1]}")
    parts.append("# the function\n" + _numbered(lines[first - 1 : target.end_lineno], first))
    return {
        "renderer": RENDERER_VERSION,
        "name": name,
        "first_line": first,
        "last_line": target.end_lineno,
        "text": "\n\n".join(parts),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--sample", type=Path, required=True)
    ap.add_argument("--index", type=int, default=0)
    a = ap.parse_args(argv)
    item = json.loads(a.sample.read_text(encoding="utf-8"))["functions"][a.index]
    out = render(
        (a.data / item["file"]).read_text(encoding="utf-8", errors="replace"),
        item["name"],
        item["start"],
        item.get("alias_start"),
    )
    print(json.dumps(out, indent=2) if out else "function not found in source")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
