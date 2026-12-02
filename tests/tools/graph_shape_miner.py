#!/usr/bin/env python3
"""The graph shape miner (#3641 step 4): which import and call shapes does real code write, and which of
them has no entry in the shape catalog (`tests/graph_shapes/<lang>/catalog.toml`)?

A shape key is structure only, never a name (`import:from-relative+alias`, `call:self+await`). Each row also
carries the family the accuracy bucketers use (`call_graph_resolution.shape_family`,
`import_graph_accuracy.import_shape`), so a shape lines up with the miss buckets.

    python tests/tools/graph_shape_miner.py <dir> [<dir> ...] [--lang python] [--examples 2] [--uncovered]

Needs tree-sitter-language-pack (a test extra). A new language is one extractor in `EXTRACTORS`.
See tests/graph_shapes/README.md.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import graph_shapes  # noqa: E402

SKIP_DIRS = frozenset({".git", "node_modules", "venv", ".venv", "__pycache__", "site-packages", "build", "dist"})


class Shape(NamedTuple):
    key: str
    family: str
    line: int


def _key(kind: str, head: str, features: set[str]) -> str:
    return "+".join([f"{kind}:{head}", *sorted(features)])


def _walk(node: Any) -> Iterator[tuple[Any, list[Any]]]:
    """(node, its ancestors) for every node, without recursion."""
    stack: list[tuple[Any, list[Any]]] = [(node, [])]
    while stack:
        current, ancestors = stack.pop()
        yield current, ancestors
        below = [*ancestors, current]
        stack.extend((child, below) for child in current.children)


def _text(node: Any) -> str:
    return node.text.decode("utf-8", "replace") if node is not None else ""


# ------------------------------------------------------------------------------------------------ python

_PY_BLOCKS = {"function_definition": "in-function", "try_statement": "in-try", "if_statement": "in-if"}
_PY_CONTEXTS = {
    "await": "await",
    "interpolation": "in-fstring",
    "list_comprehension": "in-comprehension",
    "set_comprehension": "in-comprehension",
    "dictionary_comprehension": "in-comprehension",
    "generator_expression": "in-comprehension",
    "default_parameter": "in-default",
    "typed_default_parameter": "in-default",
}


def _py_import(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the module token as written) of an import statement."""
    features: set[str] = set()
    for above in reversed(ancestors):
        if above.type in _PY_BLOCKS:
            features.add(_PY_BLOCKS[above.type])
            break
    text = _text(node)
    if "\\\n" in text or "\\\r\n" in text:
        features.add("backslash")
    names = node.children_by_field_name("name")
    if any(n.type == "aliased_import" for n in names):
        features.add("alias")
    if len(names) > 1:
        features.add("list")
    if node.type == "import_statement":
        first = names[0] if names else None
        if first is not None and first.type == "aliased_import":
            first = first.child_by_field_name("name")
        if "." in _text(first):
            features.add("dotted")
        return _key("import", "module", features), _text(first)
    module = node.child_by_field_name("module_name")
    token = _text(module) if module is not None else "__future__"
    dots = len(token) - len(token.lstrip("."))
    rest = token[dots:]
    head = "from-parent" if dots > 1 else "from-relative" if dots else "from"
    if dots and not rest:
        features.add("bare")
    if "." in rest:
        features.add("dotted")
    if any(c.type == "wildcard_import" for c in node.children):
        features.add("star")
    if any(c.type == "(" for c in node.children):
        features.add("parenthesized")
    return _key("import", head, features), token


def _py_callee(function: Any) -> tuple[str, str]:
    """(how the callee is written, the called name)."""
    if function.type == "identifier":
        return "name", _text(function)
    if function.type != "attribute":
        return "other", ""
    receiver = function.child_by_field_name("object")
    name = _text(function.child_by_field_name("attribute"))
    if receiver.type == "identifier":
        return ("self" if _text(receiver) in ("self", "cls") else "attribute"), name
    if receiver.type == "call":
        inner = receiver.child_by_field_name("function")
        return ("super" if _text(inner) == "super" else "chained"), name
    if receiver.type == "attribute":
        return "dotted-attribute", name
    return "expression-attribute", name


def _py_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a call."""
    function = node.child_by_field_name("function")
    head, name = _py_callee(function)
    if name in ("__import__", "import_module"):
        return ("import:dynamic-dunder" if name == "__import__" else "import:dynamic-import-module"), name
    features = {_PY_CONTEXTS[a.type] for a in ancestors if a.type in _PY_CONTEXTS}
    arguments = node.child_by_field_name("arguments")
    if arguments is not None:
        if any(a.type in ("list_splat", "dictionary_splat") for a in arguments.children):
            features.add("spread")
        if arguments.start_point[0] != arguments.end_point[0]:
            features.add("multiline")
    return _key("call", head, features), name


def _py_decorator(node: Any) -> tuple[str, str]:
    target = node.named_children[0]
    features = set()
    if target.type == "call":
        features.add("call")
        target = target.child_by_field_name("function")
    head, name = _py_callee(target)
    return _key("decorator", "name" if head == "name" else "attribute", features), name


def python_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("python").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type in ("import_statement", "import_from_statement", "future_import_statement"):
            key, token = _py_import(node, ancestors)
            found.append(Shape(key, import_shape(token), line))
        elif node.type == "call":
            if ancestors and ancestors[-1].type == "decorator":
                continue  # counted as the decorator
            key, name = _py_call(node, ancestors)
            row = node.child_by_field_name("arguments").start_point[0]
            family = "dynamic-import" if key.startswith("import:") else shape_family(lines[row], name)
            found.append(Shape(key, family, line))
        elif node.type == "decorator" and node.named_children:
            key, name = _py_decorator(node)
            found.append(Shape(key, shape_family(lines[node.start_point[0]], name), line))
    return found


EXTRACTORS: dict[str, tuple[tuple[str, ...], Callable[[bytes], list[Shape]]]] = {
    "python": ((".py",), python_shapes),
}


# ------------------------------------------------------------------------------------------------ report


def source_files(roots: list[Path], suffixes: tuple[str, ...]) -> Iterator[Path]:
    for root in roots:
        if root.is_file():
            yield root
            continue
        for path in sorted(root.rglob("*")):
            if path.suffix in suffixes and path.is_file() and not SKIP_DIRS & set(path.relative_to(root).parts):
                yield path


def mine(roots: list[Path], lang: str) -> tuple[Counter[str], dict[str, Counter[str]], dict[str, list[str]]]:
    """(shape -> count, shape -> family counts, shape -> `file:line` examples)."""
    suffixes, extract = EXTRACTORS[lang]
    counts: Counter[str] = Counter()
    families: dict[str, Counter[str]] = defaultdict(Counter)
    examples: dict[str, list[str]] = defaultdict(list)
    for path in source_files(roots, suffixes):
        for shape in extract(path.read_bytes()):
            counts[shape.key] += 1
            families[shape.key][shape.family] += 1
            examples[shape.key].append(f"{path}:{shape.line}")
    return counts, families, examples


def covered_ids(lang: str) -> dict[str, list[str]]:
    """shape key -> the catalog ids that pin it."""
    ids: dict[str, list[str]] = defaultdict(list)
    for case in graph_shapes.load_catalog(lang):
        if case.get("shape"):
            ids[case["shape"]].append(case["id"])
    return ids


def report(
    counts: Counter[str],
    families: dict[str, Counter[str]],
    examples: dict[str, list[str]],
    ids: dict[str, list[str]],
    shown: int = 0,
    uncovered_only: bool = False,
) -> str:
    lines = []
    for key, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        if uncovered_only and key in ids:
            continue
        family = families[key].most_common(1)[0][0]
        lines.append(f"{count:>7}  {key:<44} {family:<22} {', '.join(ids.get(key, [])) or 'UNCOVERED'}")
        lines.extend(f"           {example}" for example in examples[key][:shown])
    total = sum(counts.values())
    inside = sum(n for key, n in counts.items() if key in ids)
    uncovered = sum(1 for key in counts if key not in ids)
    lines.append(
        f"{len(counts)} shapes, {uncovered} uncovered; {inside} of {total} occurrences "
        f"({100 * inside / total if total else 0:.1f}%) have a catalog entry"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("roots", nargs="+", type=Path)
    parser.add_argument("--lang", default="python", choices=sorted(EXTRACTORS))
    parser.add_argument("--examples", type=int, default=0, help="file:line examples per shape")
    parser.add_argument("--uncovered", action="store_true", help="only shapes with no catalog entry")
    args = parser.parse_args(argv)
    missing = [str(r) for r in args.roots if not r.exists()]
    if missing:
        parser.error(f"no such path: {', '.join(missing)}")
    counts, families, examples = mine(args.roots, args.lang)
    print(report(counts, families, examples, covered_ids(args.lang), args.examples, args.uncovered))
    return 0


if __name__ == "__main__":
    sys.exit(main())
