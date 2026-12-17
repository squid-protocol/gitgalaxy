#!/usr/bin/env python3
"""The `class_start` and `func_start` parser oracles (#11122): declarations per FILE, against `file_data.struct_*`.

The other families are scored per function (family_oracle.score). A declaration opens a unit instead of sitting inside
one (and `function_data` holds the engine's own units), so these two are scored per file. A parser counts the declarations and each file scores
`min(parser, engine)` hits: recall = hits / parser total, precision = hits / engine total. Counts cannot show that a hit is
the same declaration, so both figures are upper bounds.

The `class_start` reading (its rule contract, corollary C1): one declaration of a named type, at its defining keyword.
A forward declaration, a type use, a variable of a type, an alias and an unnamed type are not counted. Grammar node
types only; the engine's rule is never read here. Scored by `family_oracle_sweep.py` (`--family`).

The `func_start` reading (its rule contract: syntax that opens a block of logic under its own name): one named function,
method, constructor, destructor or operator that has a body; in JavaScript / TypeScript also a function or arrow
expression bound to a name. Prototypes, abstract / interface / deleted / defaulted signatures, function types, unnamed
closures, accessors without a `function` form and initializer blocks are not counted.
"""

from __future__ import annotations

import ast
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))  # before any gitgalaxy import: a shared venv may hold another checkout
sys.path.insert(0, str(HERE))
import family_oracle as fo  # noqa: E402
import family_oracle_ts  # noqa: E402

from gitgalaxy.core.source_text import read_source  # noqa: E402

FAMILY = "class_start"
COLUMN = "struct_class_start"
SENTENCE = "declarations of a named type (definitions, not forward declarations, type uses, aliases or unnamed types)"

_C_TYPES = frozenset({"struct_specifier", "union_specifier", "enum_specifier"})
NODE_TYPES: dict[str, frozenset[str]] = {
    "c": _C_TYPES,
    "cpp": _C_TYPES | {"class_specifier"},
    "java": frozenset(
        {
            "class_declaration",
            "interface_declaration",
            "enum_declaration",
            "record_declaration",
            "annotation_type_declaration",
        }
    ),
    "csharp": frozenset(
        {
            "class_declaration",
            "interface_declaration",
            "struct_declaration",
            "enum_declaration",
            "record_declaration",
            "record_struct_declaration",
        }
    ),
    # `class` is the class-expression node (the bare keyword token has the same type but no `name` field)
    "javascript": frozenset({"class_declaration", "class"}),
    "typescript": frozenset(
        {"class_declaration", "abstract_class_declaration", "class", "interface_declaration", "enum_declaration"}
    ),
    "kotlin": frozenset({"class_declaration", "object_declaration", "companion_object"}),
    "rust": frozenset({"struct_item", "enum_item", "union_item", "trait_item"}),
    "php": frozenset({"class_declaration", "interface_declaration", "trait_declaration", "enum_declaration"}),
    "go": frozenset({"type_spec"}),
}
LANGUAGES = ("python", *NODE_TYPES)

FUNC_FAMILY = "func_start"
FUNC_COLUMN = "struct_func_start"
FUNC_SENTENCE = (
    "named functions, methods and constructors that open a body (not prototypes, signatures or unnamed closures)"
)
FAMILIES = {FAMILY: (COLUMN, SENTENCE), FUNC_FAMILY: (FUNC_COLUMN, FUNC_SENTENCE)}

_JS_FUNCS = frozenset({"function_declaration", "generator_function_declaration", "method_definition"})
_JS_CLOSURES = frozenset({"arrow_function", "function_expression", "generator_function"})  # counted only when named
FUNC_NODE_TYPES: dict[str, frozenset[str]] = {
    "c": frozenset({"function_definition"}),
    "cpp": frozenset({"function_definition"}),
    "java": frozenset({"method_declaration", "constructor_declaration", "compact_constructor_declaration"}),
    "csharp": frozenset(
        {
            "method_declaration",
            "constructor_declaration",
            "destructor_declaration",
            "operator_declaration",
            "conversion_operator_declaration",
            "local_function_statement",
        }
    ),
    "javascript": _JS_FUNCS | _JS_CLOSURES,
    "typescript": _JS_FUNCS | _JS_CLOSURES,
    "kotlin": frozenset({"function_declaration", "secondary_constructor"}),
    "rust": frozenset({"function_item"}),
    "php": frozenset({"function_definition", "method_declaration"}),
    "go": frozenset({"function_declaration", "method_declaration"}),
}


def _declares(node, lang: str) -> bool:
    if not node.is_named or node.type not in NODE_TYPES[lang]:
        return False
    if lang in ("c", "cpp"):
        if node.child_by_field_name("body") is None:  # a forward declaration or a type use
            return False
        if node.child_by_field_name("name") is not None:
            return True
        return node.parent is not None and node.parent.type == "type_definition"  # `typedef struct {...} Name;`
    if lang in ("javascript", "typescript") and node.type == "class":
        return node.child_by_field_name("name") is not None
    if lang == "go":
        kind = node.child_by_field_name("type")
        return kind is not None and kind.type in ("struct_type", "interface_type")
    return True


def _opens_a_function(node, lang: str) -> bool:
    if not node.is_named or node.type not in FUNC_NODE_TYPES[lang]:
        return False
    if node.type in _JS_CLOSURES:
        return node.child_by_field_name("name") is not None or bool(family_oracle_ts._assigned_name(node)[0])
    if lang == "kotlin":  # the grammar has no `body` field
        opener = "function_body" if node.type == "function_declaration" else "{"
        return any(c.type == opener for c in node.children)
    return node.child_by_field_name("body") is not None


def exts(lang: str) -> tuple[str, ...]:
    return fo.get_oracle(lang).exts


def count_declarations(text: str, lang: str, path: str = "", family: str = FAMILY) -> int:
    """How many declarations of `family` a parser reads in `text`. Raises SyntaxError / ValueError where `ast` cannot read
    Python."""
    if lang == "python":
        kinds = ast.ClassDef if family == FAMILY else (ast.FunctionDef, ast.AsyncFunctionDef)
        return sum(isinstance(n, kinds) for n in ast.walk(ast.parse(text)))
    counts = _declares if family == FAMILY else _opens_a_function
    ts_name = "tsx" if path.lower().endswith(".tsx") else fo.get_oracle(lang).spec.ts_name
    root = family_oracle_ts.get_parser(ts_name).parse(text.encode("utf-8", "surrogateescape")).root_node
    total = 0
    stack = [root]
    while stack:
        node = stack.pop()
        total += counts(node, lang)
        stack.extend(node.children)
    return total


def score(db: Path, src: Path, lang: str, family: str = FAMILY) -> dict:
    """The `family` row for one language, in the shape `family_oracle.update_baseline` takes. `matched` = files."""
    suffixes = exts(lang)
    column, sentence = FAMILIES[family]
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute(f"SELECT file_path, {column} FROM file_data WHERE language = ?", (lang,)).fetchall()  # noqa: S608
    con.close()
    matched = unmatched = n_oracle = n_family = hits = 0
    for rel, value in rows:
        if not str(rel).lower().endswith(suffixes):
            continue
        path = fo.resolve_source(str(rel), src)
        try:
            want = count_declarations(read_source(path).text, lang, str(rel), family) if path else None
        except (SyntaxError, ValueError):
            want = None
        if want is None:
            unmatched += 1
            continue
        got = int(value or 0)
        matched += 1
        n_oracle += want
        n_family += got
        hits += min(want, got)
    recall = hits / n_oracle if n_oracle else None
    precision = hits / n_family if n_family else None
    row = {
        "family": column,
        "rule": family,
        "definition": sentence,
        "oracle_functions": n_oracle,
        "family_functions": n_family,
        "recall": None if recall is None else round(recall, 3),
        "precision": None if precision is None else round(precision, 3),
        "status": fo.status(
            n_oracle, n_family, recall, precision, recall_bar=fo.RECALL_BAR, precision_bar=fo.PRECISION_BAR
        ),
    }
    return {
        "language": lang,
        "matched": matched,
        "unmatched": unmatched,
        "unit": "declarations",
        "families": [row],
    }
