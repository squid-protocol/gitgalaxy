#!/usr/bin/env python3
"""The graph shape miner (#3641 step 4): which import and call shapes does real code write, and which of
them has no entry in the shape catalog (`tests/graph_shapes/<lang>/catalog.toml`)?

A shape key is structure only, never a name (`import:from-relative+alias`, `call:self+await`). Each row also
carries the family the accuracy bucketers use (`call_graph_resolution.shape_family`,
`import_graph_accuracy.import_shape`), so a shape lines up with the miss buckets.

    python tests/tools/graph_shape_miner.py <dir> [<dir> ...] [--lang python] [--examples 2] [--uncovered] [--tags]
    python tests/tools/graph_shape_miner.py --pinned [--lang python]
    python tests/tools/graph_shape_miner.py --write docs/graph_shape_mining.md

`--tags` runs two cross-checks of the extractor: the grammar's `tags.scm` (calls only), and its import and decorator
tokens.
`--pinned` reads only the tracked files of the pinned corpora; `--write` records all languages from them.
Needs tree-sitter-language-pack (a test extra). A new language is one extractor in `EXTRACTORS`.
JavaScript and TypeScript share one; a TypeScript file with JSX is parsed with the tsx grammar. In Ruby a
bare word is counted as a call only in statement position and when the file never binds the name.
See tests/graph_shapes/README.md.
"""

from __future__ import annotations

import argparse
import bisect
import contextlib
import os
import posixpath
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator
from functools import cache
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import crucible_pins  # noqa: E402
import graph_shape_mainframe as mainframe  # noqa: E402
import graph_shapes  # noqa: E402
from gitgalaxy.core.source_text import decode_bytes  # noqa: E402

SKIP_DIRS = frozenset({".git", "node_modules", "venv", ".venv", "__pycache__", "site-packages", "build", "dist"})


class Shape(NamedTuple):
    key: str
    family: str
    line: int
    span: tuple[int, int] | None = None  # bytes of the call node, to pair it with a tags.scm reference
    anchor: tuple[int, int] | None = None  # bytes of an import or decorator node, to pair it with its token
    callee: str = ""  # the called name and its binding kind (call_kind.py, #11136); filled by with_call_kinds
    kind: str = ""


def with_call_kinds(lang: str, source: bytes, shapes: list[Shape]) -> list[Shape]:
    """`shapes` with `callee` and `kind` set on each call shape whose span is a call site `call_kind` classifies.

    The shape key, family and every other field are untouched. A language `call_kind` does not cover, or a shape with
    no matching site, keeps the empty defaults."""
    import call_kind

    if lang not in call_kind.LANGUAGES:
        return shapes
    sites = {site.span: site for site in call_kind.classify_calls(lang, source)}
    out = []
    for shape in shapes:
        site = sites.get(shape.span) if shape.span is not None and shape.key.startswith("call:") else None
        out.append(shape._replace(callee=site.callee, kind=site.kind) if site is not None else shape)
    return out


def _span(node: Any) -> tuple[int, int]:
    return node.start_byte, node.end_byte


class ProjectNames(NamedTuple):
    """What a repository's files say about a name: it is called (a procedure, a type, a binding) or it is data."""

    calls: frozenset[str]
    data: frozenset[str]


# `NAME(i)` is an array element and a function call in Ada, Fortran and PL/I, and the declaration that decides may be
# in another file. Set by `project_names` while one repository is mined; None for a lone file, which keeps the shape.
_PROJECT: ProjectNames | None = None


def _is_project_data(name: str) -> bool:
    return _PROJECT is not None and name in _PROJECT.data and name not in _PROJECT.calls


@contextlib.contextmanager
def project_names(lang: str, paths: Iterable[Path]) -> Iterator[None]:
    """Within the block, `lang`'s extractor knows the names every file of `paths` declares."""
    global _PROJECT
    collect = PROJECT_NAMES.get(lang)
    if collect is None:
        yield
        return
    calls: set[str] = set()
    data: set[str] = set()
    for path in paths:
        try:
            found = collect(path.read_bytes())
        except Exception:  # noqa: S112 -- an unparsable file is counted by the mine itself; it declares nothing here
            continue
        calls |= found.calls
        data |= found.data
    _PROJECT = ProjectNames(frozenset(calls), frozenset(data))
    mainframe.PLI_PROJECT_CALLS = _PROJECT.calls if lang == "pli" else None
    try:
        yield
    finally:
        _PROJECT = mainframe.PLI_PROJECT_CALLS = None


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
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type == "call":
            if ancestors and ancestors[-1].type == "decorator":
                continue  # counted as the decorator
            key, name = _py_call(node, ancestors)
            row = node.child_by_field_name("arguments").start_point[0]
            loads = key.startswith("import:")
            family = "dynamic-import" if loads else shape_family(lines[row], name)
            found.append(Shape(key, family, line, _span(node), _span(node) if loads else None))
        elif node.type == "decorator" and node.named_children:
            key, name = _py_decorator(node)
            family = shape_family(lines[node.start_point[0]], name)
            found.append(Shape(key, family, line, _span(node.named_children[0]), _span(node)))
    return found


# ------------------------------------------------------------------------------------ javascript / typescript

_JS_FUNCTIONS = frozenset(
    {
        "function_declaration",
        "function_expression",
        "generator_function",
        "generator_function_declaration",
        "arrow_function",
        "method_definition",
    }
)
_JS_BLOCKS = {**dict.fromkeys(_JS_FUNCTIONS, "in-function"), "try_statement": "in-try", "if_statement": "in-if"}
_JS_CONTEXTS = {"await_expression": "await", "template_substitution": "in-template", "jsx_expression": "in-jsx"}
_TS_TYPE_POSITIONS = frozenset({"type_annotation", "type_alias_declaration", "type_query", "type_arguments"})


def _literal(node: Any) -> str:
    """The text of a string literal, without its quotes."""
    return _text(node).strip("'\"`")


def _path_features(token: str) -> set[str]:
    if token in (".", ".."):
        return {"bare-directory"}
    if token.startswith("../"):
        return {"parent"}
    if token.startswith("./"):
        return {"relative"}
    return {"package"}


def _block_feature(ancestors: list[Any]) -> set[str]:
    return next(({_JS_BLOCKS[a.type]} for a in reversed(ancestors) if a.type in _JS_BLOCKS), set())


def _js_statement(node: Any, ancestors: list[Any]) -> tuple[str, str] | None:
    """(shape key, the module token) of an `import` or `export ... from` statement."""
    source = node.child_by_field_name("source")
    head = "static" if node.type == "import_statement" else "reexport"
    kids = list(node.children)
    for child in node.children:
        if child.type == "import_require_clause":
            head, source = "equals", child.child_by_field_name("source")
        elif child.type in ("import_clause", "export_clause"):
            kids.extend(child.children)
    if source is None:
        return None  # a plain export
    types = {k.type for k in kids}
    inside = [n for n, _ in _walk(node)]
    features: set[str] = set()
    if head == "static" and "identifier" in types:
        features.add("default")
    if types & {"named_imports", "export_clause"}:
        features.add("named")
    if types & {"namespace_import", "namespace_export"}:
        features.add("namespace")
    elif "*" in types:
        features.add("star")
    if head == "static" and "import_clause" not in types:
        features.add("side-effect")
    if any(n.type == "type" for n in inside):
        features.add("type")
    if any(n.type in ("import_specifier", "export_specifier") and n.child_by_field_name("alias") for n in inside):
        features.add("alias")
    if node.start_point[0] != node.end_point[0]:
        features.add("multiline")
    token = _literal(source)
    return _key("import", head, features | _path_features(token) | _block_feature(ancestors)), token


def _js_load(node: Any, head: str, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the module token) of `require(...)` or `import(...)`."""
    arguments = node.child_by_field_name("arguments")
    first = arguments.named_children[0] if arguments is not None and arguments.named_children else None
    features = _block_feature(ancestors)
    token = ""
    if first is not None and first.type == "string":
        token = _literal(first)
        features |= _path_features(token)
    else:
        features.add("template" if first is not None and first.type == "template_string" else "computed")
    if head == "dynamic" and any(a.type in _TS_TYPE_POSITIONS for a in ancestors):
        head = "type-query"
    depth = len(ancestors) - 1
    if depth >= 0 and ancestors[depth].type == "await_expression":
        features.add("await")
        depth -= 1
    if head == "require" and depth >= 0:
        above = ancestors[depth]
        if above.type == "member_expression":
            features.add("member")
        name = above.child_by_field_name("name")
        if name is not None and name.type == "object_pattern":
            features.add("destructured")
    return _key("import", head, features), token


def _js_callee(function: Any) -> tuple[str, set[str], str]:
    """(how the callee is written, its features, the called name)."""
    if function is None:
        return "other", set(), ""
    if function.type in ("identifier", "type_identifier"):
        return "name", set(), _text(function)
    if function.type == "super":
        return "super", {"constructor"}, "super"
    if function.type != "member_expression":
        inner = function.named_children[0] if function.type == "parenthesized_expression" else function
        return ("iife" if inner.type in _JS_FUNCTIONS else "other"), set(), ""
    receiver = function.child_by_field_name("object")
    name = _text(function.child_by_field_name("property"))
    features = {"optional"} if any(c.type in ("optional_chain", "?.") for c in function.children) else set()
    if receiver.type == "non_null_expression":
        features.add("non-null")
        receiver = receiver.named_children[0]
    if receiver.type == "parenthesized_expression" and receiver.named_children[0].type == "as_expression":
        return "attribute", features | {"cast"}, name
    heads = {
        "identifier": "attribute",
        "this": "this",
        "super": "super",
        "call_expression": "chained",
        "new_expression": "chained",
        "member_expression": "dotted-attribute",
    }
    return heads.get(receiver.type, "expression-attribute"), features, name


def _js_context(ancestors: list[Any]) -> set[str]:
    features = {_JS_CONTEXTS[a.type] for a in ancestors if a.type in _JS_CONTEXTS}
    for index in range(len(ancestors) - 1, 0, -1):
        if ancestors[index].type in _JS_FUNCTIONS:
            if ancestors[index - 1].type == "arguments":
                features.add("in-callback")
            break
    return features


def _js_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a call, `new` or tagged template."""
    kind = "new" if node.type == "new_expression" else "call"
    head, features, name = _js_callee(node.child_by_field_name("constructor" if kind == "new" else "function"))
    features |= _js_context(ancestors)
    arguments = node.child_by_field_name("arguments")
    if node.child_by_field_name("type_arguments") is not None:
        features.add("type-args")
    if arguments is not None and arguments.type == "template_string":
        kind = "tagged"
    elif arguments is not None:
        if any(a.type == "spread_element" for a in arguments.children):
            features.add("spread")
        if any(a.type in ("identifier", "member_expression") for a in arguments.named_children):
            features.add("name-argument")
        if arguments.start_point[0] != arguments.end_point[0]:
            features.add("multiline")
    return _key(kind, head, features), name


def _parse(source: bytes, grammar: str) -> tuple[Any, str]:
    """(root node, the grammar that parsed it): TypeScript with JSX falls back to tsx."""
    import tree_sitter_language_pack  # lazy: only mining needs it

    root = tree_sitter_language_pack.get_parser(grammar).parse(source).root_node
    if grammar == "typescript" and root.has_error:
        tsx = tree_sitter_language_pack.get_parser("tsx").parse(source).root_node
        if not tsx.has_error:
            return tsx, "tsx"
    return root, grammar


def javascript_shapes(source: bytes, grammar: str = "javascript") -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, grammar)
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []

    def call(key: str, name: str, at: Any, node: Any, anchor: Any = None) -> None:
        row = at.start_point[0]
        anchored = _span(anchor) if anchor is not None else None
        found.append(Shape(key, shape_family(lines[row], name), row + 1, _span(node), anchored))

    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type in ("import_statement", "export_statement"):
            statement = _js_statement(node, ancestors)
            if statement:
                found.append(Shape(statement[0], import_shape(statement[1]), line, anchor=_span(node)))
        elif node.type == "call_expression":
            function = node.child_by_field_name("function")
            loader = "dynamic" if function.type == "import" else "require" if _text(function) == "require" else ""
            if loader:
                key = _js_load(node, loader, ancestors)[0]
                found.append(Shape(key, "dynamic-import", line, _span(node), _span(node)))
            elif not (ancestors and ancestors[-1].type == "decorator"):
                call(*_js_call(node, ancestors), node.child_by_field_name("arguments") or node, node)
        elif node.type == "new_expression":
            call(*_js_call(node, ancestors), node, node)
        elif node.type == "decorator" and node.named_children:
            target = node.named_children[0]
            features = set()
            if target.type == "call_expression":
                features.add("call")
                target = target.child_by_field_name("function")
            head, _, name = _js_callee(target)
            call(_key("decorator", head, features), name, node, node.named_children[0], node)
        elif node.type in ("jsx_opening_element", "jsx_self_closing_element"):
            tag = node.child_by_field_name("name")
            if tag is not None and (tag.type == "member_expression" or _text(tag)[:1].isupper()):
                head, _, name = _js_callee(tag)
                call(_key("jsx", head, set()), name, node, node)
    return found


def typescript_shapes(source: bytes) -> list[Shape]:
    return javascript_shapes(source, "typescript")


# ------------------------------------------------------------------------------------------------ ruby

# Operators, `a[0]`, `defined?` and `yield` are not keyed: by the calls_out contract they draw no edge.
_RB_LOADS = frozenset({"require", "require_relative", "load", "autoload"})
_RB_MIXINS = frozenset({"include", "extend", "prepend"})
_RB_KEYWORDS = frozenset({"raise", "attr_accessor", "attr_reader", "attr_writer", "module_function"})
_RB_DISPATCH = frozenset({"send", "public_send", "__send__", "method"})
_RB_BLOCKS = {"method": "in-method", "if": "in-if", "if_modifier": "in-if", "rescue": "in-rescue", "begin": "in-rescue"}
_RB_BLOCK_NODES = frozenset({"block", "do_block"})
_RB_STATEMENT_PARENTS = frozenset({"program", "body_statement", "then", "else", "block_body", "do"})
_RB_PARAMETERS = frozenset({"method_parameters", "block_parameters", "lambda_parameters"})
_RB_RECEIVERS = {
    "identifier": "local",
    "instance_variable": "ivar",
    "constant": "constant",
    "scope_resolution": "scoped",
    "self": "self",
    "call": "chained",
}


def _rb_load(node: Any, name: str, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the file token) of `require`, `require_relative`, `load` or `autoload`."""
    arguments = node.child_by_field_name("arguments")
    given = arguments.named_children if arguments is not None else []
    first = given[1 if name == "autoload" and len(given) > 1 else 0] if given else None
    features = {_RB_BLOCKS[a.type] for a in ancestors if a.type in _RB_BLOCKS}
    if any(a.type in _RB_BLOCK_NODES for a in ancestors):
        features.add("in-block")
    if arguments is not None and _text(arguments).startswith("("):
        features.add("parenthesized")
    if node.child_by_field_name("receiver") is not None:
        features.add("kernel")
    token = ""
    if first is None or first.type != "string":
        features.add("computed")
    elif any(c.type == "interpolation" for c in first.children):
        features.add("interpolated")
    else:
        token = _literal(first)
        if token.startswith("../"):
            features.add("parent")
        elif token.startswith("./"):
            features.add("relative")
        else:
            features.add("path" if "/" in token else "bare-name")
        if token.endswith(".rb"):
            features.add("suffix")
    return _key("import", name.replace("_", "-"), features), token


def _rb_context(ancestors: list[Any]) -> set[str]:
    features = set()
    if any(a.type in _RB_BLOCK_NODES for a in ancestors):
        features.add("in-block")
    if any(a.type == "interpolation" for a in ancestors):
        features.add("in-interpolation")
    return features


def _rb_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a `call` node that is not a load."""
    receiver = node.child_by_field_name("receiver")
    method = node.child_by_field_name("method")
    arguments = node.child_by_field_name("arguments")
    name = _text(method)
    features = _rb_context(ancestors)
    operator = _text(node.child_by_field_name("operator"))
    if method is not None and method.type == "super":
        head = "super"
    elif receiver is None:
        head = "name"
    elif name == "new":
        head = "new"
    else:
        head = _RB_RECEIVERS.get(receiver.type, "expression-attribute")
    if method is None:
        features.add("dot-call")
    if operator == "&.":
        features.add("safe-nav")
    elif operator == "::":
        features.add("double-colon")
    if name.endswith("?"):
        features.add("predicate")
    elif name.endswith("!"):
        features.add("bang")
    if name in _RB_DISPATCH:
        features.add("symbol-dispatch")
    block = node.child_by_field_name("block")
    if block is not None:
        features.add("block")
    if arguments is None:
        if method is not None:
            features.add("no-parens")
    else:
        if method is not None:
            features.add("parenthesized" if _text(arguments).startswith("(") else "command")
        kinds = {a.type for a in arguments.named_children}
        if kinds & {"splat_argument", "hash_splat_argument"}:
            features.add("spread")
        if "block_argument" in kinds:
            features.add("block-pass")
    last = arguments or method
    if last is not None and node.start_point[0] != last.end_point[0]:
        features.add("multiline")
    return _key("call", head, features), name


def ruby_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("ruby").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    nodes = list(_walk(root))
    # a bare word is only maybe a call: not when the file binds the name as a variable or parameter
    bound = set()
    for node, _ in nodes:
        if node.type in ("assignment", "operator_assignment"):
            bound.update(_text(n) for n, _ in _walk(node.child_by_field_name("left")) if n.type == "identifier")
        elif node.type in _RB_PARAMETERS:
            bound.update(_text(n) for n, _ in _walk(node) if n.type == "identifier")
    found: list[Shape] = []

    def call(key: str, name: str, at: Any, node: Any) -> None:
        row = at.start_point[0]
        found.append(Shape(key, shape_family(lines[row], name), row + 1, _span(node)))

    for node, ancestors in nodes:
        line = node.start_point[0] + 1
        parent = ancestors[-1] if ancestors else None
        written = parent is not None and parent.type in ("assignment", "operator_assignment")
        written = written and parent.child_by_field_name("left") == node
        if node.type == "call":
            receiver = node.child_by_field_name("receiver")
            name = _text(node.child_by_field_name("method"))
            arguments = node.child_by_field_name("arguments")
            given = arguments.named_children if arguments is not None else []
            if written and receiver is not None:
                call(_key("call", "writer", _rb_context(ancestors)), name + "=", node, node)
            elif name in _RB_LOADS and (receiver is None or _text(receiver) == "Kernel"):
                key, token = _rb_load(node, name, ancestors)
                found.append(Shape(key, import_shape(token), line, _span(node), _span(node)))
            elif (
                name in _RB_MIXINS and receiver is None and given and given[0].type in ("constant", "scope_resolution")
            ):
                features = {"scoped"} if given[0].type == "scope_resolution" else set()
                family = import_shape(_text(given[0]))
                found.append(Shape(_key("import", name, features), family, line, _span(node), _span(node)))
            elif name not in _RB_KEYWORDS:
                call(*_rb_call(node, ancestors), node.child_by_field_name("method") or node, node)
        elif node.type == "super" and not (parent is not None and parent.type == "call"):
            call(_key("call", "super", _rb_context(ancestors)), "super", node, node)
        elif node.type == "identifier" and parent is not None and parent.type != "call":
            name = _text(node)
            if name.endswith(("?", "!")):
                features = {"no-parens", "predicate" if name.endswith("?") else "bang"}
                call(_key("call", "name", features | _rb_context(ancestors)), name, node, node)
            elif parent.type in _RB_STATEMENT_PARENTS and name not in bound and name not in _RB_KEYWORDS:
                call(_key("call", "bare", _rb_context(ancestors)), name, node, node)
    return found


# ------------------------------------------------------------------------------------------------ go

_GO_FUNCTIONS = {"function_declaration": "in-func", "method_declaration": "in-func", "func_literal": "in-literal"}
_GO_STATEMENTS = {"go_statement": "in-go", "defer_statement": "in-defer"}
# the predeclared functions: a call to one is no edge to a definition in the source
_GO_BUILTINS = frozenset(
    ("append cap clear close complex copy delete imag len make max min new panic print println real recover").split()
)


def _go_path(spec: Any) -> Any:
    return spec.child_by_field_name("path")


def _go_import(node: Any) -> tuple[str, str]:
    """(shape key, the first path) of an `import` declaration, single or grouped."""
    specs = [n for n, _ in _walk(node) if n.type == "import_spec"]
    features = {"grouped"} if any(c.type == "import_spec_list" for c in node.named_children) else set()
    for spec in specs:
        name = spec.child_by_field_name("name")
        path = _go_path(spec)
        if name is not None:
            features.add({"dot": "dot", "blank_identifier": "blank"}.get(name.type, "alias"))
        if path is not None and path.type == "raw_string_literal":
            features.add("raw")
        if path is not None and _text(path).strip('"`') == "C":
            features.add("cgo")
    first = _go_path(specs[0]) if specs else None
    return _key("import", "decl", features), _text(first).strip('"`') if first is not None else ""


def _go_callee(function: Any) -> tuple[str, str]:
    """(head, the called name) of a Go call's callee."""
    kind = function.type
    while kind == "parenthesized_expression" and function.named_children:
        function = function.named_children[0]
        kind = function.type
    if kind == "identifier":
        name = _text(function)
        return ("builtin" if name in _GO_BUILTINS else "name"), name
    if kind == "selector_expression":
        operand = function.child_by_field_name("operand")
        field = function.child_by_field_name("field")
        head = (
            "selector" if operand is not None and operand.type in ("identifier", "selector_expression") else "chained"
        )
        return head, _text(field)
    if kind == "func_literal":
        return "literal", ""
    if kind == "index_expression":  # `fns[i](x)`; `F[int](x)` parses as a type conversion, not a call
        return "indexed", ""
    return "other", ""


def _go_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a call."""
    head, name = _go_callee(node.child_by_field_name("function"))
    features = set()
    for ancestor in ancestors:  # the nearest function boundary decides in-func / in-literal
        if ancestor.type in _GO_FUNCTIONS:
            features = {_GO_FUNCTIONS[ancestor.type]}
    parent = ancestors[-1] if ancestors else None
    if parent is not None and parent.type in _GO_STATEMENTS:
        features.add(_GO_STATEMENTS[parent.type])
    if node.child_by_field_name("type_arguments") is not None:
        features.add("type-args")
    arguments = node.child_by_field_name("arguments")
    if arguments is not None:
        if any(a.type == "variadic_argument" for a in arguments.named_children):
            features.add("spread")
        if arguments.start_point[0] != arguments.end_point[0]:
            features.add("multiline")
    return _key("call", head, features), name


def go_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("go").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "import_declaration":
            key, token = _go_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type == "call_expression":
            key, name = _go_call(node, ancestors)
            arguments = node.child_by_field_name("arguments")
            row = (arguments or node).start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ java

_JAVA_FUNCTIONS = {
    "method_declaration": "in-method",
    "constructor_declaration": "in-ctor",
    "static_initializer": "in-static-init",
    "lambda_expression": "in-lambda",
}


def _java_import(node: Any) -> tuple[str, str]:
    """(shape key, the dotted name) of an `import` declaration."""
    features = set()
    if any(c.type == "static" for c in node.children):
        features.add("static")
    if any(c.type == "asterisk" for c in node.named_children):
        features.add("wildcard")
    name = next((c for c in node.named_children if c.type in ("scoped_identifier", "identifier")), None)
    return _key("import", "decl", features), _text(name)


def _java_context(node: Any, ancestors: list[Any]) -> set[str]:
    features = set()
    for ancestor in ancestors:  # the nearest function boundary decides; a class body inside it is in-anon-class
        if ancestor.type in _JAVA_FUNCTIONS:
            features = {_JAVA_FUNCTIONS[ancestor.type]}
        elif ancestor.type == "class_body" and ancestor.parent is not None:
            if ancestor.parent.type == "object_creation_expression":
                features = {"in-anon-class"}
        elif ancestor.type == "field_declaration":
            features = {"in-field-init"}
    arguments = node.child_by_field_name("arguments")
    if arguments is not None and arguments.start_point[0] != arguments.end_point[0]:
        features.add("multiline")
    return features


def _java_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a method call, `new`, or `this(...)` / `super(...)`."""
    features = _java_context(node, ancestors)
    if node.type == "object_creation_expression":
        kind = node.child_by_field_name("type")
        if node.child_by_field_name("object") is not None:
            features.add("qualified")
        while kind is not None and kind.type in ("generic_type", "scoped_type_identifier"):
            if kind.type == "generic_type":
                features.add("type-args")
            kind = kind.named_children[-1] if kind.type == "scoped_type_identifier" else kind.named_children[0]
        if any(c.type == "class_body" for c in node.named_children):
            features.add("anon-body")
        return _key("call", "new", features), _text(kind)
    if node.type == "explicit_constructor_invocation":
        word = _text(node.child_by_field_name("constructor"))
        return _key("call", f"{word}-ctor", features), word
    name = _text(node.child_by_field_name("name"))
    if node.child_by_field_name("type_arguments") is not None:
        features.add("type-args")
    receiver = node.child_by_field_name("object")
    if receiver is None:
        head = "name"
    elif receiver.type in ("this", "super"):
        head = receiver.type
    elif receiver.type in ("identifier", "field_access"):
        head = "selector"
    elif receiver.type == "method_invocation":
        head = "chained"
    else:
        head = "other"
    return _key("call", head, features), name


def java_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("java").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "import_declaration":
            key, token = _java_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type in ("method_invocation", "object_creation_expression", "explicit_constructor_invocation"):
            key, name = _java_call(node, ancestors)
            arguments = node.child_by_field_name("arguments")
            row = (arguments or node).start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ rust

_RS_FUNCTIONS = {
    "function_item": "in-fn",
    "closure_expression": "in-closure",
    "const_item": "in-const",
    "static_item": "in-const",
}


def _rs_import(node: Any) -> tuple[str, str]:
    """(shape key, the path) of a `use` declaration, `mod name;` or `extern crate`."""
    features = set()
    if any(c.type == "visibility_modifier" for c in node.children):
        features.add("pub")
    if node.type == "mod_item":
        return _key("import", "mod", features), _text(node.child_by_field_name("name"))
    if node.type == "extern_crate_declaration":
        return _key("import", "extern-crate", features), _text(node.child_by_field_name("name"))
    path = node.child_by_field_name("argument")
    token = _text(path)
    for sub, _ in _walk(path):
        if sub.type == "use_list":
            features.add("list")
        elif sub.type == "use_as_clause":
            features.add("alias")
        elif sub.type == "use_wildcard":
            features.add("wildcard")
    first = re.match(r"\s*(crate|self|super)\b", token)
    if first:
        features.add(first.group(1))
    return _key("import", "use", features), token


def _rs_callee(function: Any) -> tuple[Any, str, set[str]]:
    """(the callee node with a turbofish removed, the called name, features)."""
    features = set()
    if function.type == "generic_function":
        features.add("turbofish")
        function = function.child_by_field_name("function")
    if function.type == "identifier":
        name = _text(function)
    elif function.type == "scoped_identifier":
        name = _text(function.child_by_field_name("name"))
    elif function.type == "field_expression":
        name = _text(function.child_by_field_name("field"))
    else:
        name = ""
    return function, name, features


def _rs_context(ancestors: list[Any]) -> set[str]:
    features = set()
    for ancestor in reversed(ancestors):
        if ancestor.type in _RS_FUNCTIONS:
            features.add(_RS_FUNCTIONS[ancestor.type])
            break
    if ancestors and ancestors[-1].type == "await_expression":
        features.add("await")
    return features


def _rs_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a call expression or macro invocation."""
    features = _rs_context(ancestors)
    if node.type == "macro_invocation":
        macro = node.child_by_field_name("macro")
        if macro.type == "scoped_identifier":
            features.add("scoped")
            macro = macro.child_by_field_name("name")
        return _key("call", "macro", features), _text(macro)
    callee, name, more = _rs_callee(node.child_by_field_name("function"))
    features |= more
    arguments = node.child_by_field_name("arguments")
    if arguments is not None and arguments.start_point[0] != arguments.end_point[0]:
        features.add("multiline")
    if callee.type == "identifier":
        head = "name"
    elif callee.type == "scoped_identifier":
        path = callee.child_by_field_name("path")
        head = "self-type" if path is not None and _text(path) == "Self" else "scoped"
    elif callee.type == "field_expression":
        value = callee.child_by_field_name("value")
        if value.type == "self":
            head = "self"
        elif value.type in ("call_expression", "await_expression", "try_expression", "macro_invocation"):
            head = "chained"
        elif value.type in ("identifier", "field_expression", "scoped_identifier"):
            head = "selector"
        else:
            head = "other"
    else:
        head = "other"
    return _key("call", head, features), name


def rust_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("rust").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "mod_item" and node.child_by_field_name("body") is not None:
            continue  # an inline module loads no file
        if node.type in ("use_declaration", "mod_item", "extern_crate_declaration"):
            key, token = _rs_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type in ("call_expression", "macro_invocation"):
            key, name = _rs_call(node, ancestors)
            arguments = node.child_by_field_name("arguments")
            row = (arguments or node).start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ php

_PHP_FUNCTIONS = {
    "function_definition": "in-fn",
    "method_declaration": "in-method",
    "anonymous_function": "in-closure",
    "arrow_function": "in-closure",
}
_PHP_INCLUDES = {
    "include_expression": "include",
    "include_once_expression": "include-once",
    "require_expression": "require",
    "require_once_expression": "require-once",
}
_PHP_CALLS = (
    "function_call_expression",
    "member_call_expression",
    "nullsafe_member_call_expression",
    "scoped_call_expression",
    "object_creation_expression",
)


def _php_import(node: Any) -> tuple[str, str]:
    """(shape key, the token) of a namespace `use`, a trait `use`, or an include / require."""
    features = set()
    if node.type in _PHP_INCLUDES:
        argument = node.named_children[-1] if node.named_children else None
        if argument is not None and argument.type == "binary_expression":
            features.add("concat")
        elif argument is not None and argument.type != "string":
            features.add("dynamic")
        return _key("import", _PHP_INCLUDES[node.type], features), _text(argument)
    if node.type == "use_declaration":
        return _key("import", "trait", features), _text(node.named_children[0] if node.named_children else None)
    clauses = [sub for sub, _ in _walk(node) if sub.type == "namespace_use_clause"]
    words = {c.type for clause in clauses for c in clause.children}
    for sub, _ in _walk(node):
        if sub.type == "namespace_use_group":
            features.add("group")
    features |= words & {"function", "const"}
    if "as" in words:
        features.add("alias")
    if len([c for c in node.children if c.type == "namespace_use_clause"]) > 1:
        features.add("multiple")
    return _key("import", "use", features), _text(node)


def _php_context(ancestors: list[Any]) -> set[str]:
    for ancestor in reversed(ancestors):
        if ancestor.type in _PHP_FUNCTIONS:
            return {_PHP_FUNCTIONS[ancestor.type]}
    return set()


def _php_name(node: Any) -> str:
    if node is None:
        return ""
    if node.type == "qualified_name":
        return _text(node.children[-1])
    return _text(node) if node.type == "name" else ""


def _php_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a call expression or `new`."""
    features = _php_context(ancestors)
    arguments = node.child_by_field_name("arguments")
    if arguments is not None and arguments.start_point[0] != arguments.end_point[0]:
        features.add("multiline")
    if node.type == "object_creation_expression":
        target = next((c for c in node.named_children if c.type != "arguments"), None)
        if target is not None and target.type == "relative_scope":
            features.add("relative")
        elif target is not None and target.type == "qualified_name":
            features.add("qualified")
        elif target is not None and target.type not in ("name", "arguments"):
            features.add("dynamic")
        return _key("call", "new", features), _php_name(target) or _text(target)
    if node.type == "function_call_expression":
        callee = node.child_by_field_name("function")
        name = _php_name(callee)
        if callee.type == "name":
            head = "name"
        elif callee.type == "qualified_name":
            head = "qualified"
        else:
            head = "other"
        return _key("call", head, features), name
    if node.type == "scoped_call_expression":
        scope = node.child_by_field_name("scope")
        if scope.type == "relative_scope":
            head = _text(scope)  # self / parent / static
        elif scope.type in ("name", "qualified_name"):
            head = "scoped"
        else:
            head = "other"
        return _key("call", head, features), _php_name(node.child_by_field_name("name"))
    if node.type == "nullsafe_member_call_expression":
        features.add("nullsafe")
    obj = node.child_by_field_name("object")
    name = _php_name(node.child_by_field_name("name"))
    if obj.type == "variable_name" and _text(obj) == "$this":
        head = "this"
    elif obj.type in _PHP_CALLS:
        head = "chained"
    elif obj.type in ("variable_name", "member_access_expression", "scoped_property_access_expression"):
        head = "selector"
    else:
        head = "other"
    return _key("call", head, features), name


def php_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("php").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type in ("namespace_use_declaration", "use_declaration", *_PHP_INCLUDES):
            key, token = _php_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type in _PHP_CALLS:
            key, name = _php_call(node, ancestors)
            arguments = node.child_by_field_name("arguments")
            row = (arguments or node).start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ scheme
# The grammar is generic s-expressions: a `list` node whose first child is a `symbol`. Quoted data and `#;` datums are
# no code. The shape keys on the head symbol's role, never on its name.

_SCM_LOADS = frozenset({"include", "include-ci", "include-library-declarations", "load"})
_SCM_IMPORTS = frozenset({"import", "use-modules", "define-module", "require"}) | _SCM_LOADS
_SCM_WRAPPERS = frozenset({"only", "except", "prefix", "rename", "for", "library"})
_SCM_DEFINERS = frozenset({"define", "define-values", "define-syntax", "define-integrable"})
_SCM_LETS = frozenset({"let", "let*", "letrec", "letrec*", "let-values", "let*-values", "do"})
_SCM_CLAUSED = frozenset({"cond", "case", "guard", "case-lambda", "cond-expand"})
_SCM_FORMS = (
    _SCM_IMPORTS
    | _SCM_DEFINERS
    | _SCM_LETS
    | _SCM_CLAUSED
    | frozenset(
        {
            "lambda", "if", "and", "or", "when", "unless", "begin", "set!", "else", "=>", "delay", "delay-force",
            "make-promise", "parameterize", "define-record-type", "define-library", "library", "export", "syntax-rules",
            "syntax-case", "quote", "quasiquote", "unquote", "unquote-splicing", "let-syntax", "letrec-syntax",
            "define-structure", "fluid-let", "named-lambda", "receive", "assert", "include-shared", "module",
        }
    )
)  # fmt: skip
_SCM_POSITIONAL = _SCM_DEFINERS | _SCM_LETS | _SCM_CLAUSED | frozenset({"lambda", "named-lambda"})
_SCM_OPAQUE = frozenset({"quote", "quasiquote", "syntax-rules", "define-record-type", "export"})
_SCM_CONTEXTS = {
    "define": "in-define",
    "define-values": "in-define",
    "lambda": "in-lambda",
    "named-lambda": "in-lambda",
}


def _scm_head(node: Any) -> str:
    """The head symbol of a list, or ''."""
    kids = node.named_children
    return _text(kids[0]) if kids and kids[0].type == "symbol" else ""


def _scm_import(node: Any, head: str) -> tuple[str, str]:
    """(shape key, the token) of an import, include, load, use-modules, define-module or require form."""
    features: set[str] = set()
    args = [c for c in node.named_children[1:] if c.type != "comment"]
    if head in _SCM_LOADS or head == "require":
        shape = _key("import", head, set())
        strings = [a for a in args if a.type == "string"]
        if head == "require":
            if any(a.type == "list" for a in args):
                features.add("nested")
            if any(a.type == "list" and _scm_head(a) in ("lib", "planet") for a in args):
                features.add("named-collection")
        if not strings and head != "require":
            features.add("dynamic")
        elif len(strings) > 1:
            features.add("multiple")
        elif not strings:
            features.add("no-string")
        return _key("import", head, features), _text(strings[0]) if strings else _text(args[0] if args else None)
    if head == "define-module":
        marks = [a for a in args if a.type == "keyword" and _text(a) == "#:use-module"]
        if marks:
            features.add("use-module")
        return _key("import", head, features), _text(node)
    sets = [a for a in args if a.type == "list"]
    for spec in sets:
        for sub, _ in _walk(spec):
            if sub.type == "list" and _scm_head(sub) in _SCM_WRAPPERS:
                features.add(_scm_head(sub))
            if sub.type == "keyword":
                features.add("keyword")
    if len(sets) > 1:
        features.add("multiple")
    return _key("import", head, features), _text(sets[0] if sets else None)


def _scm_positions(node: Any, head: str) -> list[Any]:
    """The lists inside this form that name something instead of calling it: a signature, a binding, a clause."""
    kids = [c for c in node.named_children[1:] if c.type == "list"]
    if head in _SCM_DEFINERS:
        found = kids[:1]
        while found and found[-1].named_children and found[-1].named_children[0].type == "list":
            found.append(found[-1].named_children[0])  # a curried define: ((f a) b)
        return found
    if head in ("lambda", "named-lambda", "define-library", "library"):
        return kids[:1]  # a library's name `(a b)` is no call
    if head in _SCM_LETS:
        rest = node.named_children[1:]
        named = bool(rest) and rest[0].type == "symbol"
        table = next((c for c in rest[1 if named else 0 :] if c.type == "list"), None)
        return [table, *(b for b in table.named_children if b.type == "list")] if table is not None else []
    if head in _SCM_CLAUSED:
        return kids
    return []


# `#;(..)` is `sexp_comment` in tree-sitter-language-pack 1.21 and `comment` in 1.20: no code inside either name
_SCM_UNREAD = ("sexp_comment", "comment", "quote", "quasiquote")


def scheme_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("scheme").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    names: set[tuple[int, int]] = set()  # lists that are not calls
    opaque: list[tuple[int, int]] = []
    for node, ancestors in _walk(root):
        if node.type in _SCM_UNREAD or node.type != "list":
            if node.type in _SCM_UNREAD:
                opaque.append(_span(node))
            continue
        span = _span(node)
        if any(a <= span[0] and span[1] <= b for a, b in opaque):
            continue
        head = _scm_head(node)
        if head in _SCM_OPAQUE:
            opaque.append(span)
            continue
        names.update(_span(c) for c in _scm_positions(node, head))
        if span in names:
            continue
        if head in _SCM_IMPORTS:
            key, token = _scm_import(node, head)
            found.append(Shape(key, import_shape(token.strip('"')), node.start_point[0] + 1, anchor=span))
            opaque.append(span)  # the import sets and file names inside are no calls
            continue
        if head in _SCM_FORMS or not node.named_children:
            continue
        features: set[str] = set()
        for ancestor in reversed(ancestors):
            if ancestor.type == "list" and _scm_head(ancestor) in _SCM_CONTEXTS:
                features.add(_SCM_CONTEXTS[_scm_head(ancestor)])
                break
        first = node.named_children[0]
        if node.start_point[0] != node.end_point[0]:
            features.add("multiline")
        if first.type == "symbol":
            key, name = _key("call", "name", features), head
        elif first.type == "list":
            key, name = _key("call", "other", features), ""
        else:
            continue
        found.append(
            Shape(
                key,
                shape_family(lines[node.start_point[0]], name) if name else "no-name",
                node.start_point[0] + 1,
                span,
            )
        )
    return found


# ------------------------------------------------------------------------------------------------ c


def _c_import(node: Any) -> tuple[str, str]:
    """(shape key, the token) of a `#include`: `<sys>`, `"local"` or a macro-computed target."""
    target = next((c for c in node.named_children if c.type != "comment"), None)
    if target is None:
        return _key("import", "include", {"dynamic"}), ""
    if target.type == "system_lib_string":
        return _key("import", "include-sys", set()), _text(target)
    if target.type == "string_literal":
        return _key("import", "include-local", set()), _text(target)
    return _key("import", "include", {"dynamic"}), _text(target)


def _c_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a call expression."""
    features = set()
    if any(a.type == "function_definition" for a in ancestors):
        features.add("in-fn")
    arguments = node.child_by_field_name("arguments")
    if arguments is not None and arguments.start_point[0] != arguments.end_point[0]:
        features.add("multiline")
    callee = node.child_by_field_name("function")
    if callee.type == "identifier":
        return _key("call", "name", features), _text(callee)
    if callee.type == "field_expression":
        features.add("arrow" if "->" in [c.type for c in callee.children] else "dot")
        field = callee.child_by_field_name("field")
        return _key("call", "selector", features), _text(field)
    if callee.type == "call_expression":
        return _key("call", "chained", features), ""
    return _key("call", "other", features), ""  # `(*fp)(3)`, `tbl[i](3)`: a function pointer


def _cpp_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a C++ call expression: the C shapes plus `ns::f()` and `f<T>()`."""
    features = set()
    if any(a.type in ("function_definition", "lambda_expression") for a in ancestors):
        features.add("in-fn")
    arguments = node.child_by_field_name("arguments")
    if arguments is not None and arguments.start_point[0] != arguments.end_point[0]:
        features.add("multiline")
    callee = node.child_by_field_name("function")
    if callee.type == "template_function":
        features.add("template")
        callee = callee.child_by_field_name("name") or callee
    if callee.type == "identifier":
        return _key("call", "name", features), _text(callee)
    if callee.type == "qualified_identifier":
        return _key("call", "qualified", features), _text(callee).rsplit("::", 1)[-1]
    if callee.type == "field_expression":
        features.add("arrow" if "->" in [c.type for c in callee.children] else "dot")
        field = callee.child_by_field_name("field")
        if field is not None and field.type == "template_method":
            features.add("template")
            field = field.child_by_field_name("name") or field
        return _key("call", "selector", features), _text(field)
    if callee.type == "call_expression":
        return _key("call", "chained", features), ""
    return _key("call", "other", features), ""  # `(*fp)(3)`, `tbl[i](3)`, a lambda called in place


def c_shapes(source: bytes, grammar: str = "c") -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    call_of = _cpp_call if grammar == "cpp" else _c_call
    root = tree_sitter_language_pack.get_parser(grammar).parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "preproc_include":
            key, token = _c_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type == "call_expression":
            key, name = call_of(node, ancestors)
            arguments = node.child_by_field_name("arguments")
            row = (arguments or node).start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


def cpp_shapes(source: bytes) -> list[Shape]:
    return c_shapes(source, "cpp")


def glsl_shapes(source: bytes) -> list[Shape]:
    return c_shapes(source, "glsl")


# ------------------------------------------------------------------------------------------------ objective-c

_OBJC_FUNCTIONS = frozenset({"function_definition", "method_definition"})
_OBJC_RECEIVERS = {"field_expression": "member", "message_expression": "chained"}


def _objc_import(node: Any) -> tuple[str, str]:
    """(shape key, the token) of a `#import` / `#include` (local, system or macro-named) or an `@import Module;`."""
    if node.type == "module_import":
        names = [_text(c) for c in node.children_by_field_name("path") if c.type == "identifier"]
        return _key("import", "module", {"submodule"} if len(names) > 1 else set()), ".".join(names)
    key, token = _c_import(node)
    if any(c.type == "#import" for c in node.children):
        key = key.replace("import:include", "import:import")  # include once: the same forms, its own directive
    return key, token


def _objc_context(ancestors: list[Any]) -> set[str]:
    found = set()
    if any(a.type in _OBJC_FUNCTIONS for a in ancestors):
        found.add("in-fn")
    if any(a.type == "block_literal" for a in ancestors):
        found.add("in-block")
    return found


def _objc_send(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the first selector keyword) of a message send, by what receives it."""
    receiver = node.child_by_field_name("receiver")
    features = _objc_context(ancestors)
    if any(c.type == ":" for c in node.children):
        features.add("keyword")  # `[a b:x c:y]`: the selector takes arguments
    if node.start_point[0] != node.end_point[0]:
        features.add("multiline")
    name = _text(receiver)
    if receiver.type != "identifier":
        head = _OBJC_RECEIVERS.get(receiver.type, "other")  # a call, a literal, a cast, parentheses
    elif name in ("self", "super"):
        head = name
    else:
        head = "class" if name[:1].isupper() else "name"
    return _key("call", f"send-{head}", features), _text(node.child_by_field_name("method"))


def objc_shapes(source: bytes) -> list[Shape]:
    """C calls and `#include`, plus `#import`, `@import` and message sends. `@selector(..)`, `@class X;` and a
    dot-syntax property read are written like no call or import, so they get no shape."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "objc")
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type in ("preproc_include", "module_import"):
            key, token = _objc_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type == "message_expression":
            key, name = _objc_send(node, ancestors)
            row = node.child_by_field_name("method").start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
        elif node.type == "call_expression":
            if _text(node.child_by_field_name("function")) == "__has_include":
                continue  # a preprocessor test, not a call
            key, name = _c_call(node, ancestors)
            head, *features = key.partition(":")[2].split("+")
            key = _key("call", head, set(features) - {"in-fn"} | _objc_context(ancestors))
            row = (node.child_by_field_name("arguments") or node).start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ csharp

_CS_FUNCTIONS = {
    "method_declaration": "in-method",
    "constructor_declaration": "in-ctor",
    "local_function_statement": "in-local-fn",
    "lambda_expression": "in-lambda",
    "anonymous_method_expression": "in-lambda",
    "accessor_declaration": "in-accessor",
}


def _cs_import(node: Any) -> tuple[str, str]:
    """(shape key, the token) of a `using` directive."""
    features = {c.type for c in node.children if c.type in ("static", "global")}
    if node.child_by_field_name("name") is not None:
        features.add("alias")
    alias = node.child_by_field_name("name")
    target = next((c for c in node.named_children if c != alias), None)
    return _key("import", "using", features), _text(target)


def _cs_name(node: Any) -> str:
    """The called name of an identifier, a generic name or a qualified name."""
    if node is None:
        return ""
    if node.type == "generic_name":
        return _text(node.named_children[0])
    if node.type == "qualified_name":
        return _cs_name(node.named_children[-1])
    return _text(node)


def _cs_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of an invocation or a `new`."""
    features = set()
    for ancestor in reversed(ancestors):
        if ancestor.type in _CS_FUNCTIONS:
            features.add(_CS_FUNCTIONS[ancestor.type])
            break
    arguments = node.child_by_field_name("arguments")
    if arguments is not None and arguments.start_point[0] != arguments.end_point[0]:
        features.add("multiline")
    if node.type == "object_creation_expression":
        kind = node.child_by_field_name("type")
        if kind is not None and kind.type == "qualified_name":
            features.add("qualified")
        elif kind is not None and kind.type == "generic_name":
            features.add("type-args")
        return _key("call", "new", features), _cs_name(kind)
    callee = node.child_by_field_name("function")
    if callee.type == "generic_name":
        features.add("type-args")
    if callee.type in ("identifier", "generic_name"):
        return _key("call", "name", features), _cs_name(callee)
    if callee.type == "conditional_access_expression":
        features.add("nullsafe")
        callee = next((c for c in callee.named_children if c.type == "member_binding_expression"), callee)
        return _key("call", "selector", features), _cs_name(callee.child_by_field_name("name"))
    if callee.type != "member_access_expression":
        return _key("call", "other", features), ""
    receiver = callee.child_by_field_name("expression")
    if receiver is None:
        head = "other"
    elif receiver.type in ("this", "base"):
        head = receiver.type
    elif receiver.type in ("identifier", "member_access_expression", "qualified_name"):
        head = "selector"
    elif receiver.type == "invocation_expression":
        head = "chained"
    else:
        head = "other"
    return _key("call", head, features), _cs_name(callee.child_by_field_name("name"))


def csharp_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("csharp").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "using_directive":
            key, token = _cs_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type in ("invocation_expression", "object_creation_expression"):
            key, name = _cs_call(node, ancestors)
            arguments = node.child_by_field_name("arguments")
            row = (arguments or node).start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ kotlin

_KT_FUNCTIONS = {
    "function_declaration": "in-method",
    "secondary_constructor": "in-ctor",
    "anonymous_initializer": "in-init",
    "lambda_literal": "in-lambda",
    "anonymous_function": "in-lambda",
    "getter": "in-accessor",
    "setter": "in-accessor",
}


def _kt_import(node: Any) -> tuple[str, str]:
    """(shape key, the token) of an `import` header."""
    features = set()
    if any(c.type == "wildcard_import" for c in node.children):
        features.add("wildcard")
    if any(c.type == "import_alias" for c in node.children):
        features.add("alias")
    target = next((c for c in node.named_children if c.type == "identifier"), None)
    token = _text(target)
    return _key("import", "import", features), token + (".*" if "wildcard" in features else "")


def _kt_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a call expression, a constructor delegation or a supertype call."""
    features = set()
    for ancestor in reversed(ancestors):
        if ancestor.type in _KT_FUNCTIONS:
            features.add(_KT_FUNCTIONS[ancestor.type])
            break
    arguments = next((c for c in node.named_children if c.type in ("call_suffix", "value_arguments")), None)
    if node.type == "constructor_delegation_call":
        head, name = node.children[0].type, node.children[0].type
    elif node.type == "constructor_invocation":
        kind = node.named_children[0]
        head, name = "new", _text(kind.named_children[-1] if kind.named_children else kind)
    else:
        callee = node.named_children[0]
        if callee.type == "simple_identifier":
            head, name = "name", _text(callee)
        elif callee.type == "navigation_expression":
            receiver = callee.named_children[0]
            tail = callee.named_children[-1]
            name = _text(tail.named_children[-1]) if tail.named_children else ""
            if any(c.type == "?." for c in tail.children):
                features.add("nullsafe")
            if receiver.type == "this_expression":
                head = "this"
            elif receiver.type == "super_expression":
                head = "super"
            elif receiver.type in ("simple_identifier", "navigation_expression"):
                head = "selector"
            elif receiver.type == "call_expression":
                head = "chained"
            else:
                head = "other"
        else:
            head, name = "other", ""
    if arguments is not None:
        if any(c.type == "type_arguments" for c in arguments.children):
            features.add("type-args")
        if any(c.type == "annotated_lambda" for c in arguments.children):
            features.add("trailing-lambda")
        values = next((c for c in arguments.children if c.type == "value_arguments"), arguments)
        if values.start_point[0] != values.end_point[0]:
            features.add("multiline")
    return _key("call", head, features), name


def kotlin_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("kotlin").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "import_header":
            key, token = _kt_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type in ("call_expression", "constructor_delegation_call", "constructor_invocation"):
            key, name = _kt_call(node, ancestors)
            arguments = next((c for c in node.named_children if c.type in ("call_suffix", "value_arguments")), None)
            row = (arguments or node).start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ swift

_SW_FUNCTIONS = {
    "function_declaration": "in-method",
    "init_declaration": "in-init",
    "deinit_declaration": "in-init",
    "lambda_literal": "in-lambda",
    "computed_property": "in-accessor",
    "computed_getter": "in-accessor",
    "computed_setter": "in-accessor",
}


def _sw_import(node: Any) -> tuple[str, str]:
    """(shape key, the token) of an `import` declaration."""
    features = set()
    if any(c.type in ("struct", "class", "enum", "protocol", "func", "var", "let", "typealias") for c in node.children):
        features.add("kind")
    if any(c.type == "modifiers" for c in node.children):
        features.add("attribute")
    target = next((c for c in node.named_children if c.type == "identifier"), None)
    return _key("import", "import", features), _text(target)


def _sw_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a call expression or a generic constructor call."""
    features = set()
    for ancestor in reversed(ancestors):
        if ancestor.type in _SW_FUNCTIONS:
            features.add(_SW_FUNCTIONS[ancestor.type])
            break
    suffix = next((c for c in node.named_children if c.type in ("call_suffix", "constructor_suffix")), None)
    callee = node.named_children[0]
    if node.type == "constructor_expression":
        head = "generic"
        name = _text(callee.named_children[0] if callee.named_children else callee)
    elif callee.type == "simple_identifier":
        head, name = "name", _text(callee)
    elif callee.type == "navigation_expression":
        receiver = callee.named_children[0]
        tail = callee.named_children[-1]
        name = _text(tail.named_children[-1]) if tail.named_children else ""
        if any(c.type == "?" for c in callee.children):
            features.add("nullsafe")
        if receiver.type == "self_expression":
            head = "self"
        elif receiver.type == "super_expression":
            head = "super"
        elif receiver.type in ("simple_identifier", "navigation_expression"):
            head = "selector"
        elif receiver.type == "call_expression":
            head = "chained"
        else:
            head = "other"
    elif callee.type == "prefix_expression":
        head, name = "implicit-member", _text(callee.named_children[-1])
    else:
        head, name = "other", ""
    if suffix is not None:
        if any(c.type == "lambda_literal" for c in suffix.children):
            features.add("trailing-closure")
        values = next((c for c in suffix.children if c.type == "value_arguments"), suffix)
        if values.start_point[0] != values.end_point[0]:
            features.add("multiline")
    return _key("call", head, features), name


def swift_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("swift").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "import_declaration":
            key, token = _sw_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type in ("call_expression", "constructor_expression"):
            key, name = _sw_call(node, ancestors)
            suffix = next((c for c in node.named_children if c.type in ("call_suffix", "constructor_suffix")), None)
            row = (suffix or node).start_point[0]
            found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ scala

_SC_FUNCTIONS = {
    "function_definition": "in-method",
    "lambda_expression": "in-lambda",
    "given_definition": "in-given",
    "class_definition": "in-body",
    "object_definition": "in-body",
    "trait_definition": "in-body",
}


def _sc_import(node: Any) -> tuple[str, str]:
    """(shape key, the token) of an `import` declaration: the dotted path before any `*`, `given` or `{...}`."""
    features = set()
    parts = []
    for child in node.named_children:
        if child.type == "identifier":
            parts.append(_text(child))
        elif child.type == "namespace_wildcard":
            features.add("given" if any(c.type == "given" for c in child.children) else "wildcard")
        elif child.type == "namespace_selectors":
            features.add("selectors")
            if any(c.type in ("arrow_renamed_identifier", "as_renamed_identifier") for c in child.named_children):
                features.add("rename")
        elif child.type in ("arrow_renamed_identifier", "as_renamed_identifier"):
            features.add("rename")
            parts.append(_text(child.named_children[0]))
    token = ".".join(parts)
    return _key("import", "import", features), token + (".*" if features & {"wildcard", "given"} else "")


def _sc_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a call, an `new` expression or an infix call."""
    features = set()
    for ancestor in reversed(ancestors):
        if ancestor.type in _SC_FUNCTIONS:
            features.add(_SC_FUNCTIONS[ancestor.type])
            break
    arguments = None
    if node.type == "instance_expression":
        kind = next(
            (c for c in node.named_children if c.type in ("type_identifier", "generic_type", "stable_type_identifier")),
            None,
        )
        head = "new"
        name = _text(
            kind.named_children[-1]
            if kind is not None and kind.type != "type_identifier" and kind.named_children
            else kind
        )
        arguments = next((c for c in node.named_children if c.type == "arguments"), None)
    elif node.type == "infix_expression":
        head, name = "infix", _text(node.named_children[1])
    else:
        callee = node.named_children[0]
        arguments = next((c for c in node.named_children[1:] if c.type in ("arguments", "block", "case_block")), None)
        if callee.type == "generic_function":
            features.add("type-args")
            callee = callee.named_children[0]
        if callee.type == "identifier":
            head, name = "name", _text(callee)
        elif callee.type == "field_expression":
            receiver = callee.named_children[0]
            name = _text(callee.named_children[-1])
            if receiver.type == "identifier" and _text(receiver) in ("this", "super"):
                head = _text(receiver)
            elif receiver.type in ("identifier", "field_expression"):
                head = "selector"
            elif receiver.type == "call_expression":
                head = "chained"
            else:
                head = "other"
        elif callee.type == "call_expression":
            head, name = "curried", ""
        else:
            head, name = "other", ""
    if arguments is not None:
        if arguments.type in ("block", "case_block"):
            features.add("trailing-block")
        elif arguments.start_point[0] != arguments.end_point[0]:
            features.add("multiline")
    return _key("call", head, features), name


def scala_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("scala").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "import_declaration":
            key, token = _sc_import(node)
            found.append(Shape(key, import_shape(token), line, anchor=_span(node)))
        elif node.type in ("call_expression", "instance_expression") or (
            node.type == "infix_expression"
            and len(node.named_children) > 1
            and node.named_children[1].type == "identifier"
        ):
            key, name = _sc_call(node, ancestors)
            found.append(Shape(key, shape_family(lines[node.start_point[0]], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ lua

_LUA_LOADS = frozenset({"require", "dofile", "loadfile"})
_LUA_FUNCTIONS = {"function_declaration": "in-function", "function_definition": "in-closure"}


def _lua_load(node: Any) -> tuple[str, str] | None:
    """(shape key, the module token) of a `require` / `dofile` / `loadfile` call with a string argument, or None."""
    callee = node.named_children[0]
    arguments = node.named_children[1] if len(node.named_children) > 1 else None
    if callee.type != "identifier" or _text(callee) not in _LUA_LOADS or arguments is None:
        return None
    given = arguments.named_children
    if len(given) != 1 or given[0].type != "string":
        return None
    content = next((c for c in given[0].named_children if c.type == "string_content"), None)
    token = _text(content)
    word = _text(callee)
    features = set()
    if not any(c.type == "(" for c in arguments.children):
        features.add("bare")
    if word == "require" and "." in token:
        features.add("dotted")
    return _key("import", word, features), token


def _lua_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of a function call."""
    features = set()
    for ancestor in reversed(ancestors):
        if ancestor.type in _LUA_FUNCTIONS:
            features.add(_LUA_FUNCTIONS[ancestor.type])
            break
    callee = node.named_children[0]
    arguments = next((c for c in node.named_children[1:] if c.type == "arguments"), None)
    if callee.type == "identifier":
        head, name = "name", _text(callee)
    elif callee.type in ("dot_index_expression", "method_index_expression"):
        receiver = callee.named_children[0]
        name = _text(callee.named_children[-1])
        method = callee.type == "method_index_expression"
        if receiver.type == "function_call":
            head = "chained"
        elif receiver.type == "identifier" and _text(receiver) == "self":
            head = "self"
        elif receiver.type in ("identifier", "dot_index_expression"):
            head = "method" if method else "selector"
        else:
            head = "other"
    else:
        head, name = "other", ""
    if arguments is not None:
        first = arguments.named_children[0] if arguments.named_children else None
        if (
            first is not None
            and first.type == "table_constructor"
            and not any(c.type == "(" for c in arguments.children)
        ):
            features.add("table-arg")
        elif first is not None and first.type == "string" and not any(c.type == "(" for c in arguments.children):
            features.add("string-arg")
        elif arguments.start_point[0] != arguments.end_point[0]:
            features.add("multiline")
    return _key("call", head, features), name


def lua_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("lua").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        if node.type != "function_call" or not node.named_children:
            continue
        line = node.start_point[0] + 1
        load = _lua_load(node)
        if load is not None:  # a load is a call too: the span pairs it with tags.scm, the anchor with its token
            found.append(Shape(load[0], import_shape(load[1]), line, _span(node), _span(node)))
            continue
        key, name = _lua_call(node, ancestors)
        found.append(Shape(key, shape_family(lines[node.start_point[0]], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ dart

_DART_FUNCTIONS = {"function_body": "in-function", "function_expression_body": "in-closure"}
_DART_MEMBERS = ("unconditional_assignable_selector", "conditional_assignable_selector")
_DART_DIRECTIVES = frozenset({"import", "export", "part"})


def _dart_import(node: Any) -> tuple[str, str] | None:
    """(shape key, the uri token) of an import, export, part or part of directive that names a uri, or None."""
    if node.type == "library_import":
        word = "import"
    elif node.type == "library_export":
        word = "export"
    elif node.type == "part_directive":
        word = "part"
    else:
        word = "part-of"
    uri = next((n for n, _ in _walk(node) if n.type == "uri"), None)
    if uri is None:
        return None
    token = _text(uri).strip("'\"")
    features = set()
    if token.startswith("package:"):
        features.add("package")
    elif token.startswith("dart:"):
        features.add("sdk")
    spec = next((n for n in node.children if n.type == "import_specification"), node)
    kinds = {c.type for c in spec.children}
    if "configuration_uri" in {c.type for n, _ in _walk(spec) for c in n.children}:
        features.add("conditional")
    if any(c.type == "deferred" for c in spec.children):
        features.add("deferred")
    if word == "import" and "identifier" in kinds:
        features.add("as")
    if "combinator" in kinds or any(c.type == "combinator" for c in node.children):
        features.add("combinator")
    return _key("import", word, features), token


def _dart_member(node: Any) -> tuple[str, bool]:
    """(the member's name, whether it is `?.`) of an assignable selector, or ("", False) when it is none."""
    if node.type == "selector" and node.named_children:
        node = node.named_children[0]
    if node.type not in _DART_MEMBERS:
        return "", False
    name = next((c for c in node.named_children if c.type == "identifier"), None)
    return (_text(name) if name is not None else ""), node.type == "conditional_assignable_selector"


def _dart_receiver(node: Any) -> str:
    """The head of a member call, from what stands before the member."""
    if node is None:
        return "other"
    if node.type == "selector":
        inner = node.named_children[0] if node.named_children else None
        if inner is not None and inner.type == "argument_part":
            return "chained"
        return "selector" if inner is not None and inner.type in _DART_MEMBERS else "other"
    if node.type in ("this", "super"):
        return node.type
    return "selector" if node.type == "identifier" else "other"


def _dart_context(ancestors: list[Any]) -> set[str]:
    for ancestor in reversed(ancestors):
        if ancestor.type in _DART_FUNCTIONS:
            return {_DART_FUNCTIONS[ancestor.type]}
    return set()


def _dart_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the called name) of an `argument_part`: Dart has no call node, the arguments follow the callee."""
    features = _dart_context(ancestors)
    if any(c.type == "type_arguments" for c in node.named_children):
        features.add("generic")
    arguments = next((c for c in node.named_children if c.type == "arguments"), None)
    if arguments is not None and arguments.start_point[0] != arguments.end_point[0]:
        features.add("multiline")
    parent = ancestors[-1]
    name = ""
    if parent.type == "cascade_section":
        head = "cascade"
        selector = next((c for c in parent.named_children if c.type == "cascade_selector"), None)
        name = _text(selector) if selector is not None else ""
    elif parent.type != "selector" or len(ancestors) < 2:
        head = "other"
    else:
        siblings = ancestors[-2].children
        at = next(i for i, c in enumerate(siblings) if c == parent)
        before = siblings[at - 1] if at else None
        member, null_aware = _dart_member(before) if before is not None else ("", False)
        if before is not None and before.type == "identifier":
            head, name = "name", _text(before)
        elif member:
            head, name = _dart_receiver(siblings[at - 2] if at > 1 else None), member
            if null_aware:
                features.add("null-aware")
        else:
            head = "other"
    return _key("call", head, features), name


def _dart_construct(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(shape key, the class name) of `new G(..)` / `const G(..)`."""
    features = _dart_context(ancestors)
    head = "new" if node.type == "new_expression" else "const"
    if any(c.type == "type_arguments" for c in node.named_children):
        features.add("generic")
    names = [c for c in node.named_children if c.type in ("type_identifier", "identifier")]
    if len(names) > 1:
        features.add("named")
    arguments = next((c for c in node.named_children if c.type == "arguments"), None)
    if arguments is not None and arguments.start_point[0] != arguments.end_point[0]:
        features.add("multiline")
    return _key("call", head, features), _text(names[-1] if names else node)


def dart_shapes(source: bytes) -> list[Shape]:
    import tree_sitter_language_pack  # lazy: only mining needs it

    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root = tree_sitter_language_pack.get_parser("dart").parse(source).root_node
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type in ("library_import", "library_export", "part_directive", "part_of_directive"):
            load = _dart_import(node)
            if load is not None:
                found.append(Shape(load[0], import_shape(load[1]), line, anchor=_span(node)))
        elif node.type == "argument_part" and ancestors:
            key, name = _dart_call(node, ancestors)
            found.append(Shape(key, shape_family(lines[node.start_point[0]], name), line, _span(node)))
        elif node.type in ("new_expression", "const_object_expression"):
            key, name = _dart_construct(node, ancestors)
            found.append(Shape(key, shape_family(lines[node.start_point[0]], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ zig

_ZIG_LOADS = frozenset({"@import", "@cInclude"})
_ZIG_LOAD_WRAPPERS = _ZIG_LOADS | {"@cImport"}  # the import contract owns these: no call shape
_ZIG_SDK = frozenset({"std", "builtin", "root"})
_ZIG_SUFFIX_OPS = {
    "dereference_expression": "deref",
    "null_coercion_expression": "optional",
    "index_expression": "index",
}
_ZIG_CALLS = ("call_expression", "builtin_function")  # a builtin is its own node type, not a call


def _zig_context(ancestors: list[Any]) -> set[str]:
    for depth in range(len(ancestors) - 1, -1, -1):
        node = ancestors[depth]
        if node.type == "test_declaration":
            return {"in-test"}
        in_body = depth + 1 < len(ancestors) and ancestors[depth + 1].type == "block"
        if node.type == "function_declaration" and in_body:
            return {"in-function"}
    return set()


def _zig_arguments(node: Any) -> Any:
    return next((c for c in node.children if c.type == "arguments"), None) if node is not None else None


def _zig_literal(arguments: Any) -> str | None:
    """The one string literal an argument list holds, without its quotes, or None."""
    if arguments is None or len(arguments.named_children) != 1:
        return None
    text = _text(arguments.named_children[0])
    return text[1:-1] if len(text) > 1 and text.startswith('"') and text.endswith('"') else None


def _zig_import(node: Any, ancestors: list[Any]) -> tuple[str, str, Any] | None:
    """(shape key, the module token, the argument list) of `@import("x")` / `@cInclude("x.h")`, or None."""
    arguments = _zig_arguments(ancestors[-1])
    token = _zig_literal(arguments)
    if token is None:
        return None
    features = _zig_context(ancestors)
    word = _text(node)[1:]
    if word == "import":
        if token in _ZIG_SDK:
            features.add("sdk")
        elif token.endswith(".zon"):
            features.add("zon")
        elif not token.endswith(".zig"):
            features.add("module")
        if len(ancestors) > 1 and ancestors[-2].type == "field_expression":
            features.add("member")
        if any(a.type == "using_namespace_declaration" for a in ancestors):
            features.add("usingnamespace")
    return _key("import", word.lower(), features), token, arguments


def _zig_receiver(function: Any) -> tuple[str, set[str]]:
    """(head, suffix features) of a `a.b.f` callee, from what stands left of `f`."""
    features: set[str] = set()
    calls: list[Any] = []
    receiver = function.child_by_field_name("object")
    node = receiver
    while node is not None:
        if node.type in _ZIG_SUFFIX_OPS:
            features.add(_ZIG_SUFFIX_OPS[node.type])
            node = node.named_children[0] if node.named_children else None
        elif node.type == "field_expression":
            node = node.child_by_field_name("object")
            if node is None:
                return ("chained" if calls else "dot-literal"), features
        elif node.type == "call_expression":
            calls.append(node)
            node = node.child_by_field_name("function")
        else:
            break
    if node is not None and node.type == "builtin_function":
        calls.append(node)
    if calls:
        loaded = len(calls) == 1 and calls[0].type == "builtin_function" and _text(calls[0]).startswith("@import")
        return ("import-member" if loaded else "chained"), features
    if receiver is None:
        return "dot-literal", features
    if node is None or node.type != "identifier":
        return "other", features
    return ("self" if node == receiver and _text(node) == "self" else "selector"), features


def _zig_call(node: Any, ancestors: list[Any]) -> tuple[str, str, tuple[int, int]] | None:
    """(shape key, the called name, the call's byte span) of a call or a builtin call."""
    arguments = _zig_arguments(node)
    if arguments is None:
        return None
    features = _zig_context(ancestors)
    if arguments.start_point[0] != arguments.end_point[0]:
        features.add("multiline")
    outer = node
    if ancestors and ancestors[-1].type == "async_expression":
        features.add("async")
        outer = ancestors[-1]
    name = ""
    head = "other"
    if node.type == "builtin_function":
        name = _text(node.named_children[0])
        if name in _ZIG_LOAD_WRAPPERS:
            return None
        head = "at-call" if name == "@call" else "builtin"
        if head == "at-call" and len(arguments.named_children) > 1:
            name = _text(arguments.named_children[1]).rsplit(".", 1)[-1]
        name = name.lstrip("@")
    else:
        function = node.child_by_field_name("function")
        if function is not None and function.type == "identifier":
            name, head = _text(function), "name"
        elif function is not None and function.type == "field_expression":
            name = _text(function.child_by_field_name("member"))
            head, suffixes = _zig_receiver(function)
            features |= suffixes
    return _key("call", head, features), name, (outer.start_byte, node.end_byte)


def zig_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "zig")
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "builtin_identifier" and _text(node) in _ZIG_LOADS:
            load = _zig_import(node, ancestors)
            if load is not None:
                anchor = (node.start_byte, load[2].end_byte)
                found.append(Shape(load[0], import_shape(load[1]), line, anchor=anchor))
        elif node.type in _ZIG_CALLS:
            call = _zig_call(node, ancestors)
            if call is not None:
                arguments = _zig_arguments(node)
                line = arguments.start_point[0] + 1
                found.append(Shape(call[0], shape_family(lines[line - 1], call[1]), line, call[2]))
    return found


# ------------------------------------------------------------------------------------------------ perl

_PERL_LOADS = frozenset({"use", "no", "require", "do"})
_PERL_STRINGS = ("string_literal", "interpolated_string_literal")
_PERL_SUBS = ("subroutine_declaration_statement", "method_declaration_statement")
_PERL_SELF = frozenset({"$self", "$class", "$this"})


def _perl_context(ancestors: list[Any]) -> set[str]:
    types = {a.type for a in ancestors}
    found = set()
    if types.intersection(_PERL_SUBS):
        found.add("in-sub")
    if "anonymous_subroutine_expression" in types:
        found.add("in-closure")
    if types.intersection(("interpolated_string_literal", "heredoc_content")):
        found.add("in-string")
    if "phaser_statement" in types:
        found.add("in-phaser")
    if any(a.type == "eval_expression" and a.children[0].type == "eval" for a in ancestors):
        found.add("in-eval")
    return found


def _perl_literal(node: Any) -> bool:
    """A string that spells its own value: nothing in it is interpolated."""
    return node.type in _PERL_STRINGS and not any(c.named_child_count for c in node.named_children)


def _perl_import(node: Any, ancestors: list[Any]) -> tuple[str, str] | None:
    """(key, raw token) of a `use`, `no`, `require` or `do FILE` that names what it loads, or None."""
    head = node.children[0].type
    args = node.named_children
    features = _perl_context(ancestors)
    if node.type == "use_statement":
        name = next((c for c in args if c.type == "package"), None)
        if name is None:
            return None
        token = _text(name)
        if token in ("parent", "base"):
            features.add(token)
        elif token.islower():
            features.add("pragma")
        elif "::" in token:
            features.add("qualified")
        rest = [c for c in args if c != name]
        listed = rest[0].named_children if rest and rest[0].type == "list_expression" else rest
        if any(_text(c) == "-norequire" for c in listed):
            features.add("norequire")
        if any(c.type == "quoted_word_list" for c in listed):
            features.add("qw")
        if any(c.type in _PERL_STRINGS for c in listed):
            features.add("string-arg")
        if any(c.type == "number" for c in rest):
            features.add("version")
        if any(c.type == "stub_expression" for c in rest):
            features.add("empty-list")
        return _key("import", head, features), token
    if not args:
        return None
    target = args[0]
    if target.type in ("parenthesized_expression", "filename") and target.named_children:
        features |= {"parens"} if target.type == "parenthesized_expression" else set()
        target = target.named_children[0]
    if target.type == "bareword" and head == "require":
        if "::" in _text(target):
            features.add("qualified")
        return _key("import", "require", features | {"bareword"}), _text(target)
    if _perl_literal(target):
        token = _text(target)[1:-1]
        return _key("import", "do-file" if head == "do" else "require", features | {"string"}), token
    return None


def _perl_call(node: Any, ancestors: list[Any]) -> tuple[str, str, Any] | None:
    """(key, callee as written, the node holding it) for a call node, or None."""
    parent = ancestors[-1]
    features = _perl_context(ancestors)
    if node.start_point[0] != node.end_point[0]:
        features.add("multiline")
    if node.type == "coderef_call_expression":
        return _key("call", "coderef", features), "", node
    if node.type == "bareword":
        value = parent.type == "assignment_expression" and parent.named_children[-1] == node
        if parent.type not in ("expression_statement", "return_expression") and not value:
            return None
        return _key("call", "bareword", features), _text(node), node
    if node.type == "sort_expression":
        name = next((c for c in node.named_children if c.type == "function"), None)
        return None if name is None else (_key("call", "sort-sub", features), _text(name), name)
    if node.type == "method_call_expression":
        invocant = node.children[0]
        method = next((c for c in node.named_children[1:] if c.type == "method"), None)
        if method is None:
            return None
        name = _text(method)
        if not any(c.type == "(" for c in node.children):
            features.add("no-parens")
        if method.named_child_count:
            head, name = "dynamic-method", ""
        elif name.startswith("SUPER::"):
            head, name = "super", name.rsplit("::", 1)[1]
        elif "::" in name:
            head, name = "qualified-method", name.rsplit("::", 1)[1]
        elif invocant.type in ("bareword", "func0op_call_expression"):
            head = "class-method" if invocant.type == "bareword" else "package-method"
        elif invocant.type == "scalar":
            head = "self-method" if _text(invocant) in _PERL_SELF else "method"
        elif invocant.type.endswith("call_expression"):
            head = "chained-method"
        else:
            head = "expression-method"
        return _key("call", head, features), name, method
    function = node.named_children[0] if node.named_children else None
    if function is None or function.type != "function":
        return None
    if parent.type == "func1op_call_expression" and parent.children[0].type in ("defined", "undef"):
        return None  # `defined &f` asks about the sub: it does not run it
    if parent.type == "ambiguous_function_call_expression" and _text(parent.named_children[0]) == "new":
        if parent.named_children[1:2] == [node]:
            return None  # `new Foo(1)`: the class name of the indirect object, no call of its own
    name = _text(function)
    if node.type == "ambiguous_function_call_expression":
        features.add("no-parens")
    if parent.type == "goto_expression":
        features.add("goto")
    if function.children and function.children[0].type == "&":
        inner = function.named_children[0] if function.named_children else None
        if inner is None or inner.type != "varname" or inner.named_child_count:
            return _key("call", "amp-deref", features), "", function
        return _key("call", "amp", features), _text(inner), function
    first = node.named_children[1] if len(node.named_children) > 1 else None
    if name == "new" and first is not None and first.type in ("bareword", "function_call_expression"):
        return _key("call", "indirect-object", features - {"no-parens"}), name, function
    if name.startswith("SUPER::"):
        return _key("call", "super", features), name.rsplit("::", 1)[1], function
    if "::" in name:
        return _key("call", "qualified", features), name.rsplit("::", 1)[1], function
    return _key("call", "name", features), name, function


def perl_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "perl")
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        if not ancestors or not node.is_named:
            continue
        line = node.start_point[0] + 1
        loads = node.type in ("use_statement", "require_expression")
        if loads or (node.type == "eval_expression" and node.children[0].type == "do"):
            load = _perl_import(node, ancestors)
            if load is not None:
                found.append(Shape(load[0], import_shape(load[1]), line, anchor=_span(node)))
        elif node.type.endswith("call_expression") or node.type in ("bareword", "sort_expression"):
            call = _perl_call(node, ancestors)
            if call is not None:
                row = call[2].start_point[0]
                found.append(Shape(call[0], shape_family(lines[row], call[1]), row + 1, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ shell

_SH_LOADS = frozenset({"source", "."})
_SH_WRAPPERS = frozenset({"builtin", "command", "exec", "nice", "nohup", "sudo", "time"})
_SH_WRAPPER_VALUES = {"nice": {"-n"}, "sudo": {"-g", "-u"}}  # flags whose next word is their value, not the command
_SH_NOT_COMMANDS = frozenset(
    {"{", "}", "@test", "if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case", "esac", "in"}
)  # reserved words, and what the grammar reads as a command in a bats `@test` block
_SH_EXPANSIONS = frozenset({"simple_expansion", "expansion", "command_substitution", "arithmetic_expansion"})
_SH_STRINGS = frozenset({"string", "raw_string"})


def _shell_context(node: Any, ancestors: list[Any]) -> set[str]:
    """The nearest construct around a command that changes when or where it runs."""
    chain = [*ancestors, node]
    for depth in range(len(ancestors) - 1, -1, -1):
        outer, inner = chain[depth], chain[depth + 1]
        if outer.type == "command_substitution":
            if any(a.type == "heredoc_body" for a in chain[:depth]):
                return {"in-heredoc"}
            if depth and chain[depth - 1].type == "string":
                return {"in-string-substitution"}
            return {"in-backtick" if outer.children[0].type == "`" else "in-substitution"}
        if outer.type in ("if_statement", "elif_clause"):
            then = next((c for c in outer.children if c.type == "then"), None)
            return {"condition" if then is not None and inner.start_byte < then.start_byte else "in-if"}
        if outer.type == "while_statement" and inner.type != "do_group":
            return {"condition"}
        found = {
            "case_item": "in-case",
            "function_definition": "in-function",
            "heredoc_body": "in-heredoc",
            "list": "in-list",
            "pipeline": "in-pipeline",
            "process_substitution": "in-process-substitution",
            "subshell": "in-subshell",
        }.get(outer.type)
        if found:
            return {found}
    return set()


def _shell_unquoted(node: Any) -> str:
    text = _text(node)
    return text[1:-1] if node.type in _SH_STRINGS else text


def _shell_target(operand: Any) -> tuple[str, set[str]] | None:
    """(path as written, features) of the file a `source` operand names, or None when it names none."""
    text = _shell_unquoted(operand)
    features = {"quoted"} if operand.type in _SH_STRINGS else set()
    expansions = [n for n, _ in _walk(operand) if n.type in _SH_EXPANSIONS] if operand.type != "raw_string" else []
    if expansions:
        # only a literal `/name` after the last expansion names a file
        tail = operand.text[max(n.end_byte for n in expansions) - operand.start_byte :].decode("utf-8", "replace")
        tail = tail.rstrip("\"'")
        if "/" not in tail or not tail.rsplit("/", 1)[1]:
            return None
        here = any(mark in text for mark in ("dirname", "BASH_SOURCE", "0%/*"))
        features.add("script-dir" if here else "variable-prefix")
        return text, features
    if not text:
        return None
    if text.startswith("~"):
        features.add("home")
    elif text.startswith("/"):
        features.add("absolute")
    elif text.startswith(("./", "../")):
        features |= _path_features(text)
    else:
        features.add("path" if "/" in text else "name")
    if "*" in text:
        features.add("glob")
    return text, features


def _shell_wrapped(wrapper: str, args: list[Any]) -> int | None:
    """The index of the command a wrapper runs, or None (`command -v f` only asks about f)."""
    skip = False
    for index, arg in enumerate(args):
        text = _text(arg)
        if skip:
            skip = False
        elif text.startswith("-"):
            if wrapper == "command" and text in ("-v", "-V"):
                return None
            skip = text in _SH_WRAPPER_VALUES.get(wrapper, ())
        elif arg.type != "variable_assignment":
            return index
    return None


def _shell_command(node: Any, ancestors: list[Any]) -> list[tuple[str, str, str]]:
    """(kind, key, raw token or callee) for what one command loads or calls."""
    from call_graph_accuracy import CONTRACT_NON_CALLS

    command_name = next((c for c in node.children if c.type == "command_name"), None)
    if command_name is None or not command_name.named_children:
        return []
    head = command_name.named_children[0]
    args = [c for c in node.named_children if c.start_byte >= command_name.end_byte]
    features = _shell_context(node, ancestors)
    if any(c.type == "variable_assignment" for c in node.children[:1]):
        features.add("assignment-prefix")
    if node.start_point[0] != node.end_point[0]:
        features.add("multiline")
    if head.type != "word":
        if head.type == "concatenation" and "/" in _text(head):
            return [("call", _key("call", "path", features | {"variable"}), "")]
        return [("call", _key("call", "dynamic", features), "")]
    name = _text(head)
    if name in _SH_WRAPPERS:
        at = _shell_wrapped(name, args)
        if at is None or args[at].type != "word":
            return []
        features.add(name)
        name, args = _text(args[at]), args[at + 1 :]
        if name not in _SH_LOADS:
            if name in CONTRACT_NON_CALLS["shell"] or name in _SH_NOT_COMMANDS:
                return []
            return [("call", _key("call", "wrapped", features), name)]
    if name in _SH_LOADS:
        target = _shell_target(args[0]) if args else None
        if target is None:
            return []
        load = "source" if name == "source" else "dot"
        return [("import", _key("import", load, features | target[1]), target[0])]
    if name in ("trap", "eval") and args:
        if name == "trap" and (len(args) < 2 or _text(args[0]).startswith("-")):
            return []
        words = _shell_unquoted(args[0]).split()
        if not words or "$" in words[0] or words[0] in CONTRACT_NON_CALLS["shell"]:
            return []
        form = "string" if args[0].type in _SH_STRINGS else "word"
        return [("call", _key("call", f"{name}-{form}", features), words[0])]
    if name in ("compgen", "complete"):
        flag = next((i for i, a in enumerate(args[:-1]) if _text(a) == "-F"), None)
        return [] if flag is None else [("call", _key("call", "function-argument", features), _text(args[flag + 1]))]
    if name in CONTRACT_NON_CALLS["shell"] or name in _SH_NOT_COMMANDS:
        return []
    if "/" in name:
        form = "path"
    elif "::" in name:
        form = "namespaced"
    elif "." in name:
        form = "dotted"
    else:
        form = "hyphenated" if "-" in name else "name"
    return [("call", _key("call", form, features), name)]


def shell_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "bash")
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in sorted(_walk(root), key=lambda row: row[0].start_byte):
        if node.type != "command":
            continue
        name = next((c for c in node.children if c.type == "command_name"), node)
        line = name.start_point[0]  # the command's name, not an assignment above it
        for kind, key, token in _shell_command(node, ancestors):
            if kind == "import":
                found.append(Shape(key, import_shape(token), line + 1, anchor=_span(node)))
            else:
                family = shape_family(lines[line], token) if token else "dynamic-call"
                found.append(Shape(key, family, line + 1, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ powershell

_PS_LOADS = frozenset({"import-module", "ipmo", "using", ".", "#requires"})  # lower case: names are case-insensitive
_PS_IMPORT_COMMANDS = frozenset({"import-module", "ipmo"})
# parameters of Import-Module whose next word is their value, not the module
_PS_VALUE_PARAMETERS = (
    "-alias", "-argumentlist", "-cmdlet", "-function", "-maximumversion", "-minimumversion", "-prefix",
    "-requiredversion", "-scope", "-variable", "-version",
)  # fmt: skip
_PS_REQUIRES = re.compile(r"#requires\b.*?\s-modules?\s+(.+)", re.I)
_PS_SCRIPT_EXTS = (".ps1", ".psm1", ".psd1")
_PS_VERB_NOUN = re.compile(r"[A-Za-z]+-[A-Za-z0-9_]+")
# a bare `./x.ps1` or `$PSScriptRoot/x` word
_PS_SLASH_PATH = re.compile(rb"(?:(?<![^\s=({|;&])\.{1,2}/|\$\{?PSScriptRoot\}?(?=/))[^\s;|(){}'\",]*", re.I)


def _ps_source(source: bytes) -> bytes:
    """The source with backslashes for `/` in bare path words, byte for byte as long: the grammar reads `./x.ps1` as the dot
    operator on a broken operand and loses the lines after it; PowerShell takes either separator."""
    return _PS_SLASH_PATH.sub(lambda m: m.group(0).replace(b"/", b"\\"), source)


def _ps_value(node: Any) -> Any:
    """The operand under the grammar's one-child expression wrappers."""
    while node.named_child_count == 1 and (
        node.type == "command_name_expr"
        or (node.type.endswith("expression") and node.type[:6] not in ("script", "parent"))
    ):
        if node.type == "invokation_expression":
            break
        node = node.named_children[0]
    return node


def _ps_target(operand: Any) -> tuple[str, set[str]] | None:
    """(path or module name as written, features) of what a load operand names, or None when it names none."""
    node = _ps_value(operand)
    features: set[str] = set()
    if node.type == "parenthesized_expression":
        inner = [n for n, _ in _walk(node) if n.type == "command_name"]
        strings = sorted((n for n, _ in _walk(node) if n.type == "string_literal"), key=lambda n: n.start_byte)
        if not inner or _text(inner[0]).lower() != "join-path" or not strings:
            return None
        node, features = strings[-1], {"join-path"}
    elif node.type not in ("string_literal", "generic_token", "command_name", "path_command_name") and not (
        node.type == "member_access" and re.match(r"\$[\w:{}]+[\\/]", _text(node))  # an unquoted `$dir\x.psm1`
    ):
        return None
    text = _text(node).strip()
    if node.type == "string_literal":
        features.add("quoted")
        text = text.strip("\"'")
    path = text.replace("\\", "/")
    lowered = path.lower()
    if lowered.startswith(("$psscriptroot/", "${psscriptroot}/")):
        features.add("script-dir")
    elif "$" in path:
        # only a literal `/name` after the last variable names a file
        tail = path.rsplit("$", 1)[1]
        if "/" not in tail or not tail.rsplit("/", 1)[1]:
            return None
        features.add("variable-prefix")
    elif path.startswith(("./", "../")):
        features |= _path_features(path)
    elif "join-path" not in features:
        features.add("path" if "/" in path else "file" if lowered.endswith(_PS_SCRIPT_EXTS) else "name")
    return (path, features) if path else None


def _ps_arguments(command: Any) -> list[Any]:
    elements = next((c for c in command.named_children if c.type == "command_elements"), None)
    return [] if elements is None else [c for c in elements.children if c.type != "command_argument_sep"]


def _ps_module_operand(command: Any) -> tuple[Any, set[str]]:
    """(the operand of an Import-Module that names the module or None, features of how it is given)."""
    args = _ps_arguments(command)
    skip = False
    for index, arg in enumerate(args):
        text = _text(arg).lower()
        if arg.type == "command_parameter":
            name = text.rstrip(":")
            if name in ("-name", "-path", "-fullyqualifiedname") and index + 1 < len(args):
                return args[index + 1], {"named-parameter"}
            skip = name in _PS_VALUE_PARAMETERS
        elif skip:
            skip = False
        else:
            return arg, set()
    return None, set()


def _ps_context(node: Any, ancestors: list[Any]) -> set[str]:
    """The nearest construct around a call that changes when or where it runs."""
    chain = [*ancestors, node]
    for depth in range(len(ancestors) - 1, -1, -1):
        outer, inner = chain[depth], chain[depth + 1]
        if outer.type == "sub_expression":
            quoted = depth and chain[depth - 1].type.startswith("expandable")
            return {"in-string" if quoted else "in-subexpression"}
        if outer.type in ("if_statement", "elseif_clause", "while_statement") and inner.type == "pipeline":
            return {"condition"}
        if outer.type == "pipeline_chain" and any(
            c.type == "|" and c.end_byte <= inner.start_byte for c in outer.children
        ):
            return {"piped"}
        found = {
            "assignment_expression": "assigned",
            "class_method_definition": "in-method",
            "foreach_statement": "in-loop",
            "for_statement": "in-loop",
            "while_statement": "in-loop",
            "function_statement": "in-function",
            "if_statement": "in-if",
            "script_block_expression": "in-script-block",
            "switch_statement": "in-switch",
            "try_statement": "in-try",
        }.get(outer.type)
        if found:
            return {found}
    return set()


def _ps_command(node: Any, ancestors: list[Any]) -> list[tuple[str, str, str]]:
    """(kind, key, raw token or callee) for what one command loads or calls."""
    from gitgalaxy.standards.language_standards.languages.powershell import DEFINITION

    keywords = DEFINITION["rules"]["_calls_out_ignore"]
    operator = next((c for c in node.children if c.type == "command_invokation_operator"), None)
    name_node = next((c for c in node.children if c.type in ("command_name", "command_name_expr")), None)
    if name_node is None:
        return []
    features = _ps_context(node, ancestors)
    if node.start_point[0] != node.end_point[0]:
        features.add("multiline")
    if operator is not None:
        value = _ps_value(name_node)
        invoke = "dot" if _text(operator) == "." else "amp"
        if value.type == "script_block_expression":
            return [("call", _key("call", "script-block", features | {invoke}), "")]
        target = _ps_target(value) if value.type != "parenthesized_expression" or invoke == "dot" else None
        if invoke == "dot" and target is not None and target[0].lower().endswith(".ps1"):
            return [("import", _key("import", "dot-source", features | target[1]), target[0])]
        text = _text(value).strip("\"'")
        features.add(invoke)
        if value.type == "parenthesized_expression" or (text.startswith("$") and "\\" not in text and "/" not in text):
            return [("call", _key("call", "dynamic", features), "")]
        if "$" in text:
            features.add("variable")
        if value.type == "string_literal":
            features.add("quoted")
        script = "\\" in text or "/" in text or text.lower().endswith(".ps1")
        return [("call", _key("call", "script-path" if script else "name", features), text)]
    name = _text(name_node)
    lowered = name.lower()
    args = _ps_arguments(node)
    if lowered in _PS_IMPORT_COMMANDS:
        operand, how = _ps_module_operand(node)
        target = None if operand is None else _ps_target(operand)
        if target is None:
            return []
        if any(c.type == "," for c in operand.children) or node.parent.type == "ERROR":
            how.add("list")
        head = "ipmo" if lowered == "ipmo" else "import-module"
        return [("import", _key("import", head, features | target[1] | how), target[0])]
    if lowered == "using":
        kind = _text(args[0]).lower() if args else ""
        target = _ps_target(args[1]) if len(args) > 1 and kind in ("assembly", "module", "namespace") else None
        if target is None:
            return []
        return [("import", _key("import", f"using-{kind}", features | target[1]), target[0])]
    if lowered in keywords or not re.search(r"[A-Za-z]", name):
        return []
    if lowered == "new-object":
        made = next((a for a in args if a.type != "command_parameter"), None)
        return [("call", _key("call", "new-object", features), _text(made).strip("\"'"))]
    if re.match(r"(?:global|script|local|private):", lowered):
        features.add("scoped")
        name = name.split(":", 1)[1]
    if name.startswith((".", "/", "$")) or lowered.endswith(".ps1"):
        form = "script-path"
    elif "\\" in name:
        form = "module-qualified"
    elif _PS_VERB_NOUN.fullmatch(name):
        form = "verb-noun"
    elif "." in name:
        form = "executable"
    else:
        form = "hyphenated" if "-" in name else "name"
    return [("call", _key("call", form, features), name.rsplit("\\", 1)[-1] if form == "module-qualified" else name)]


def _ps_invocation(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """(key, callee) of a `.Method()` or `[Type]::Static()` invocation."""
    receiver = node.named_children[0]
    member = next((c for c in node.named_children[1:] if c.type == "member_name"), None)
    features = _ps_context(node, ancestors)
    if node.start_point[0] != node.end_point[0]:
        features.add("multiline")
    if member is None or not member.named_children or member.named_children[0].type != "simple_name":
        return _key("call", "dynamic-method", features), ""
    name = _text(member)
    if any(c.type == "::" for c in node.children):
        if receiver.type != "type_literal":
            return _key("call", "dynamic-static", features), name
        if name.lower() == "new":
            return _key("call", "constructor", features), _text(receiver)[1:-1].rsplit(".", 1)[-1]
        return _key("call", "static", features), name
    written = _text(receiver).lower()
    if written == "$this":
        head = "this-method"
    elif written in ("$_", "$psitem"):
        head = "pipeline-item-method"
    elif receiver.type == "variable":
        head = "method"
    elif receiver.type == "invokation_expression":
        head = "chained-method"
    elif receiver.type == "member_access":
        head = "member-method"
    elif written.startswith("([") and written.endswith("$this)"):
        head = "base-method"
    else:
        head = "expression-method"
    return _key("call", head, features), name


def powershell_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    source = _ps_source(source)
    root, _ = _parse(source, "powershell")
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in sorted(_walk(root), key=lambda row: row[0].start_byte):
        line = node.start_point[0]
        if node.type == "command":
            for kind, key, token in _ps_command(node, ancestors):
                if kind == "import":
                    found.append(Shape(key, import_shape(token), line + 1, anchor=_span(node)))
                else:
                    family = shape_family(lines[line], token) if token else "dynamic-call"
                    found.append(Shape(key, family, line + 1, _span(node)))
        elif node.type == "comment":
            needed = _PS_REQUIRES.match(_text(node))
            if needed:
                name = needed.group(1).split(",")[0].strip().strip("\"'")
                features = {"list"} if "," in needed.group(1) else set()
                if name.startswith("@{"):
                    features.add("table")
                found.append(
                    Shape(_key("import", "requires", features), import_shape(name), line + 1, anchor=_span(node))
                )
        elif node.type == "invokation_expression" and node.named_children:
            key, callee = _ps_invocation(node, ancestors)
            row = next((c for c in node.named_children if c.type == "member_name"), node).start_point[0]
            family = shape_family(lines[row], callee) if callee else "dynamic-call"
            found.append(Shape(key, family, row + 1, _span(node)))
        elif node.type == "ERROR" and ancestors and ancestors[-1].type == "class_method_definition":
            # the grammar has no rule for a constructor's `: base(...)`
            words = [_text(c).strip().lower() for c in node.children[:2]]
            if words == [":", "base"]:
                found.append(Shape("call:base-ctor", "other-call-shape", line + 1, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ solidity

_SOLIDITY_BODIES = {
    "function_definition": "in-function",
    "constructor_definition": "in-constructor",
    "modifier_definition": "in-modifier",
    "fallback_receive_definition": "in-fallback",
}


def _solidity_inner(node):
    """The node inside the grammar's `expression` wrapper."""
    while node is not None and node.type == "expression" and node.named_child_count == 1:
        node = node.named_child(0)
    return node


def _solidity_import(node) -> tuple[str, set]:
    """(path text, features) of an `import_directive`."""
    words = [c.type for c in node.children if not c.is_named]
    path = next((_text(c)[1:-1] for c in node.named_children if c.type == "string"), "")
    features = {"named"} if "{" in words else {"star"} if "*" in words else set()
    if "as" in words and "*" not in words:
        features.add("alias")
    if "," in words:
        features.add("list")
    if path.startswith("../"):
        features.add("parent")
    elif path.startswith("./"):
        features.add("relative")
    elif path.startswith("@"):
        features.add("package")
    else:
        features.add("bare")
    if node.start_point[0] != node.end_point[0]:
        features.add("multiline")
    return path, features


def _solidity_callee(node) -> tuple[str | None, str, set]:
    """(head, called name, features) of a callee. A None head is no call: a built-in type is made, not called."""
    features: set = set()
    node = _solidity_inner(node)
    if node is not None and node.type == "struct_expression":  # `f{value: v}(x)`
        features.add("options")
        node = _solidity_inner(node.named_child(0))
    if node is None:
        return None, "", features
    if node.type == "identifier":
        name = _text(node)
        return ("type-named" if name[:1].isupper() else "name"), name, features
    if node.type == "new_expression":
        made = node.named_child(0)
        user = made.named_child(0) if made is not None else None
        if user is None or user.type != "user_defined_type":
            return None, "", features
        return "new", _text(user), features
    if node.type == "member_expression":
        receiver = _solidity_inner(node.named_child(0))
        while receiver.type in ("binary_expression", "unary_expression", "ternary_expression"):
            # the grammar binds `a || b.f()` as `(a || b).f()`: the receiver written is the last operand
            receiver = _solidity_inner(receiver.named_children[-1])
        text = _text(receiver)
        if receiver.type == "primitive_type":
            word = "type"
        elif receiver.type == "identifier":
            word = text if text in ("this", "super") else "type" if text[:1].isupper() else "name"
        else:
            kinds = {"member_expression": "member", "call_expression": "chained", "array_access": "index"}
            kinds |= {"type_cast_expression": "cast", "payable_conversion_expression": "cast"}
            word = kinds.get(receiver.type, "expression")
        features.add(f"receiver-{word}")
        return "member", _text(node.named_children[-1]), features
    return "computed", "", features | {node.type.removesuffix("_expression").replace("_", "-")}


def solidity_shapes(source: bytes) -> list[Shape]:
    """`import` directives, calls, modifier uses and base constructor arguments. `emit E()` and `revert E()` raise a
    declared event or error, a built-in type cast makes a value and Yul inside `assembly` calls opcodes: no shape."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "solidity")
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        multiline = node.start_point[0] != node.end_point[0]
        if node.type == "import_directive":
            path, features = _solidity_import(node)
            found.append(Shape(_key("import", "import", features), import_shape(path), line, anchor=_span(node)))
            continue
        within = next((_SOLIDITY_BODIES[a.type] for a in reversed(ancestors) if a.type in _SOLIDITY_BODIES), None)
        if node.type == "call_expression":
            head, name, features = _solidity_callee(node.named_child(0))
            if head is None:
                continue
            features.add(within or "outside-function")
        elif node.type == "modifier_invocation":  # on a constructor, also how a base constructor is run
            head = "modifier"
            name = _text(node.named_child(0))
            features = {within or "outside-function", "args" if any(c.type == "(" for c in node.children) else "bare"}
        elif node.type == "inheritance_specifier" and any(c.type == "(" for c in node.children):
            head, name, features = "base", _text(node.named_child(0)), {"in-inheritance"}
        else:
            continue
        if multiline:
            features.add("multiline")
        found.append(Shape(_key("call", head, features), shape_family(lines[line - 1], name), line, _span(node)))
    return found


# ------------------------------------------------------------------------------------------------ tcl

# The pack's Tcl grammar reads every braced word as a script (so data and `switch` patterns become commands) and
# loses the command after a `;`. Tcl's own syntax is small, so the extractor splits commands and words itself and
# walks a braced word only where a known command runs it. The grammar still drives the token check below.

_TCL_LOADS = frozenset({"require", "source", "load"})
_TCL_SYNTAX = frozenset(  # control flow, declarations and variable words: the language, not a call to count
    "break catch class constructor continue destructor expr for foreach global if incr lmap method namespace "
    "package proc return set switch try typemethod upvar variable while".split()
)
_TCL_ENSEMBLES = frozenset({"array", "binary", "chan", "clock", "dict", "encoding", "file", "image", "info", "interp",
                            "namespace", "oo::class", "string"})  # fmt: skip
_TCL_METHODS = frozenset({"classmethod", "constructor", "destructor", "method", "typemethod"})
# a class body: `oo::class create`, and any namespaced `...::define` / `...::class` / snit type or widget
_TCL_DEFINER = re.compile(r".*::(?:define|objdefine|class)|snit::(?:type|widget|widgetadaptor)")
_TCL_SPACE = b" \t\r"
_TCL_DEPTH = 100  # deeper nesting than any real file: stop rather than overflow the stack


class _TclWord(NamedTuple):
    kind: str  # bare | brace | quote
    start: int
    end: int
    subs: tuple  # the `[...]` scripts run while this word is substituted
    expand: bool


def _tcl_gap(src: bytes, at: int, end: int) -> int:
    """Past blanks and backslash-newlines."""
    while at < end:
        if src[at] in _TCL_SPACE:
            at += 1
        elif src.startswith((b"\\\n", b"\\\r\n"), at):
            at = src.index(b"\n", at) + 1
        else:
            break
    return at


def _tcl_script(src: bytes, at: int, end: int, nested: bool = False, depth: int = 0) -> tuple[list, int]:
    """([(words, whether a `;` came before it)], where it stopped). `nested` stops past the closing `]`."""
    commands: list = []
    semicolon = False
    while at < end and depth < _TCL_DEPTH:
        at = _tcl_gap(src, at, end)
        if at >= end:
            break
        char = src[at : at + 1]
        if char in (b"\n", b";"):
            semicolon = char == b";"
            at += 1
        elif nested and char == b"]":
            return commands, at + 1
        elif char == b"#":
            while at < end and src[at : at + 1] != b"\n":
                at += 2 if src[at : at + 1] == b"\\" else 1
        else:
            words: list[_TclWord] = []
            while at < end:
                at = _tcl_gap(src, at, end)
                if at >= end or src[at : at + 1] in (b"\n", b";") or (nested and src[at : at + 1] == b"]"):
                    break
                word = _tcl_word(src, at, end, nested, depth)
                words.append(word)
                at = max(word.end, at + 1)
            if words:
                commands.append((words, semicolon))
            semicolon = False
    return commands, at


def _tcl_word(src: bytes, at: int, end: int, nested: bool, depth: int) -> _TclWord:
    start = at
    expand = src.startswith(b"{*}", at) and at + 3 < end and src[at + 3] not in b" \t\r\n;"
    if expand:
        at += 3
    opener = src[at : at + 1]
    subs: list = []
    if opener == b"{":
        level = 0
        while at < end:
            char = src[at : at + 1]
            if char == b"\\":
                at += 1
            elif char == b"{":
                level += 1
            elif char == b"}":
                level -= 1
                if not level:
                    return _TclWord("brace", start, at + 1, (), expand)
            at += 1
        return _TclWord("brace", start, end, (), expand)
    quoted = opener == b'"'
    at += quoted
    while at < end:
        char = src[at : at + 1]
        if char == b"\\":
            if not quoted and src[at + 1 : at + 2] in (b"\n", b"\r"):
                break
            at += 2
            continue
        if char == b"[":
            commands, at = _tcl_script(src, at + 1, end, nested=True, depth=depth + 1)
            subs.append(commands)
            continue
        if src.startswith(b"${", at):
            close = src.find(b"}", at, end)
            at = end if close < 0 else close + 1
            continue
        if quoted and char == b'"':
            return _TclWord("quote", start, at + 1, tuple(subs), expand)
        if not quoted and (char in (b" ", b"\t", b"\r", b"\n", b";") or (nested and char == b"]")):
            break
        at += 1
    return _TclWord("quote" if quoted else "bare", start, min(at, end), tuple(subs), expand)


def _tcl_value(src: bytes, word: _TclWord) -> str:
    """The word as written, without its quotes or braces."""
    text = src[word.start : word.end].decode("utf-8", "replace")
    return text[1:-1] if word.kind in ("brace", "quote") else text


def _tcl_list(src: bytes, word: _TclWord) -> list[_TclWord]:
    """The elements of a braced list (a `switch` body, an `apply` lambda): newlines separate nothing."""
    at, end = word.start + 1, word.end - 1
    found: list[_TclWord] = []
    while at < end:
        at = _tcl_gap(src, at, end)
        if src[at : at + 1] == b"\n":
            at += 1
        elif at < end:
            element = _tcl_word(src, at, end, False, 0)
            found.append(element)
            at = max(element.end, at + 1)
    return found


def _tcl_name(src: bytes, words: list[_TclWord]) -> str:
    first = words[0]
    text = src[first.start : first.end].decode("utf-8", "replace")
    return text.removeprefix("::") if first.kind == "bare" else ""


def _tcl_bodies(src: bytes, name: str, words: list[_TclWord]) -> tuple[list, list]:
    """([(braced script word, where it runs)], [braced expression words]) of one command."""
    args = words[1:]
    values = [_tcl_value(src, w) for w in args]
    scripts: list[tuple[_TclWord, str]] = []
    exprs: list[_TclWord] = []

    def run(index: int, where: str = "") -> None:
        if -len(args) <= index < len(args) and args[index].kind == "brace":
            scripts.append((args[index], where))

    if name == "proc" and len(args) == 3:
        run(2, "in-proc")
    elif name in _TCL_METHODS and args:
        run(-1, "in-proc")
    elif name in ("body", "itcl::body") and len(args) == 3:
        run(2, "in-proc")
    elif name == "if":
        at = 0
        while at < len(args):
            exprs.append(args[at])
            at += 1 + (values[at + 1 : at + 2] == ["then"])
            run(at)
            at += 1
            if values[at : at + 1] == ["elseif"]:
                at += 1
                continue
            at += values[at : at + 1] == ["else"]
            run(at)
            break
    elif name == "expr":
        exprs.extend(args)
    elif name == "while" and len(args) == 2:
        exprs.append(args[0])
        run(1)
    elif name == "for" and len(args) == 4:
        exprs.append(args[1])
        for index in (0, 2, 3):
            run(index)
    elif name in ("foreach", "lmap") and len(args) >= 3:
        run(-1)
    elif name == "dict" and values[:1] and values[0] in ("for", "map", "update", "with") and len(args) >= 3:
        run(-1)
    elif name == "switch":
        at = 0
        while at < len(args) and values[at].startswith("-"):
            if values[at] == "--":
                at += 1
                break
            at += 2 if values[at] in ("-matchvar", "-indexvar") else 1
        arms = args[at + 1 :]
        if len(arms) == 1 and arms[0].kind == "brace":
            arms = _tcl_list(src, arms[0])
        scripts.extend((arm, "in-switch") for arm in arms[1::2] if arm.kind == "brace")
    elif name == "catch":
        run(0, "in-catch")
    elif name == "try":
        run(0)
        at = 1
        while at < len(args):
            if values[at] in ("on", "trap"):
                run(at + 3)
                at += 4
            else:
                run(at + 1)
                at += 2
    elif name in ("eval", "uplevel") and args:
        if name == "eval" and len(args) == 1:
            run(0, "in-eval")
        elif name == "uplevel":
            run(-1, "in-uplevel")
    elif name == "after" and len(args) == 2:
        run(1, "in-after")
    elif (name == "bind" and len(args) == 3) or (name == "fileevent" and len(args) == 3):
        run(2, "in-callback")
    elif name in ("time", "timerate"):
        run(0)
    elif name == "namespace" and values[:1] == ["eval"] and len(args) == 3:
        run(2)
    elif _TCL_DEFINER.fullmatch(name) and len(args) >= 2:
        if len(args) > 2 and values[1] in _TCL_METHODS:
            run(-1, "in-proc")
        else:
            run(-1)
    return scripts, exprs


def _tcl_expr_subs(src: bytes, word: _TclWord) -> list:
    """The `[...]` scripts of a braced expression."""
    at, end = word.start + 1, word.end - 1
    found = []
    while at < end:
        char = src[at : at + 1]
        if char == b"\\":
            at += 2
        elif char == b"[":
            commands, at = _tcl_script(src, at + 1, end, nested=True)
            found.append(commands)
        elif char == b"{":  # a braced operand is literal text
            at = _tcl_word(src, at, end, False, 0).end
        else:
            at += 1
    return found


def _tcl_commands(src: bytes) -> Iterator[tuple[list[_TclWord], frozenset[str]]]:
    """(words, where it sits) for every command the file runs, in no particular order."""
    stack: list[tuple[list, frozenset[str], str]] = [(_tcl_script(src, 0, len(src))[0], frozenset(), "")]
    while stack:
        commands, inherited, opened = stack.pop()
        for words, semicolon in commands:
            where = set(inherited)
            if semicolon:
                where.add("after-semicolon")
            elif opened and b"\n" not in src[int(opened) : words[0].start]:
                where.add("one-line-body")
            name = _tcl_name(src, words)
            if name in ("private", "protected", "public") and len(words) > 1:  # Itcl: the rest is the command
                words, name = words[1:], _tcl_name(src, words[1:])
            yield words, frozenset(where)
            kept = frozenset(inherited - {"in-substitution", "in-quotes"})
            scripts, exprs = _tcl_bodies(src, name, words)
            for body, context in scripts:
                if len(stack) < 100_000:
                    below = kept | ({context} if context else set())
                    if context == "in-proc":
                        below = frozenset({"in-proc"})
                    stack.append((_tcl_script(src, body.start + 1, body.end - 1)[0], below, str(body.start)))
            for word in words:
                position = {"in-substitution", "in-quotes"} if word.kind == "quote" else {"in-substitution"}
                stack.extend((sub, kept | position, "") for sub in word.subs)
            for expr in exprs:
                subs = _tcl_expr_subs(src, expr) if expr.kind == "brace" else []
                stack.extend((sub, kept | {"in-substitution", "in-expr"}, "") for sub in subs)


def _tcl_import(src: bytes, name: str, words: list[_TclWord]) -> tuple[str, set[str], str] | None:
    """(head, features, the module or file as written) of a load, or None when no name is written."""
    args = words[1:]
    features: set[str] = set()
    if name == "package":
        if [_tcl_value(src, w) for w in args[:1]] != ["require"]:
            return None
        args = args[1:]
        if args and _tcl_value(src, args[0]) == "-exact":
            features.add("exact")
            args = args[1:]
        if not args or args[0].subs or "$" in _tcl_value(src, args[0]):
            return None
        if len(args) > 1:
            features.add("version")
        return "package-require", features, _tcl_value(src, args[0])
    if name == "source" and len(args) > 2 and _tcl_value(src, args[0]) == "-encoding":
        features.add("encoding")
        args = args[2:]
    if name == "load":
        args = [a for a in args if _tcl_value(src, a) not in ("-global", "-lazy", "--")][:1]
    if len(args) != 1:
        return None
    word = args[0]
    target = _tcl_value(src, word)
    if word.subs and target.startswith("["):
        inner, _ = word.subs[0][0] if word.subs[0] else ([], False)
        if [_tcl_value(src, w) for w in inner[:2]] == ["file", "join"]:
            features.add("file-join")
            target = _tcl_value(src, inner[-1])
    elif word.subs or "$" in target:
        features.add("interpolated")
        target = target.rpartition("/")[2] if "/" in target else ""
    else:
        features.add("literal")
    if not target or "$" in target or "[" in target:
        return None
    return name, features, target


def _tcl_callee(src: bytes, words: list[_TclWord]) -> tuple[str, str, set[str]] | None:
    """(head, called name, features) of a command, or None for the language's own syntax."""
    first = words[0]
    text = src[first.start : first.end].decode("utf-8", "replace")
    second = _tcl_value(src, words[1]) if len(words) > 1 and words[1].kind == "bare" else ""
    method = second if re.fullmatch(r"[A-Za-z_][\w:-]*", second) else ""
    if first.expand:
        return "expand", "", set()
    if text.startswith("$") and first.kind == "bare":
        return ("object-method", method, set()) if method else ("variable", "", set())
    if text.startswith("["):
        return "computed-receiver", method, set()
    if first.kind != "bare" or first.subs or "$" in text:
        return "computed-name", "", set()
    name = text.removeprefix("::")
    if name in _TCL_SYNTAX or name in ("source", "load"):
        return None
    if name == "my":
        return "my", method, set()
    if name == "next":
        return "next", name, set()
    if text.startswith(".") and len(text) > 1:
        return "widget-path", method, set()
    if second in ("create", "new") and name not in _TCL_ENSEMBLES:
        return "instance", name, {second}
    if "::" in name:
        return "qualified", name.rpartition("::")[2], {"absolute"} if text.startswith("::") else set()
    return ("absolute" if text.startswith("::") else "command"), name, set()


def tcl_shapes(source: bytes) -> list[Shape]:
    """`package require`, `source`, `load` and every command a script runs. Braced data, `switch` patterns, comments
    and the language's own syntax words make no shape; a script handed to an unknown command is not walked."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    lines = source.decode("utf-8", "replace").split("\n")
    found: list[tuple[int, Shape]] = []
    for words, where in _tcl_commands(source):
        start, end = words[0].start, words[-1].end
        row = source.count(b"\n", 0, start)
        name = _tcl_name(source, words)
        features = set(where)
        if b"\n" in source[start:end] and any(source.startswith((b"\\\n", b"\\\r\n"), w.end + g)
                                               for w in words[:-1] for g in (0, 1)):  # fmt: skip
            features.add("multiline")
        if name in ("package", "source", "load"):
            load = _tcl_import(source, name, words)
            if load is not None:
                head, written, target = load
                kept = {f for f in features if f.startswith("in-") and f != "in-substitution"}
                shape = Shape(_key("import", head, written | kept), import_shape(target), row + 1, anchor=(start, end))
                found.append((start, shape))
            continue
        callee = _tcl_callee(source, words)
        if callee is None:
            continue
        head, called, extra = callee
        family = shape_family(lines[row], called) if called else "dynamic-call"
        found.append((start, Shape(_key("call", head, features | extra), family, row + 1, (start, end))))
    return [shape for _, shape in sorted(found, key=lambda pair: pair[0])]


def _tcl_runs(node: Any, ancestors: list[Any]) -> bool:
    """Whether the grammar reads this word as a load word: a command's name, or `package`'s `require`."""
    parent = ancestors[-1]
    if _text(node) != "require":
        return parent.type in ("command", "ERROR") and parent.children[0] == node
    command = ancestors[-2] if parent.type == "word_list" else parent
    return command.children[0] != node and _text(command.children[0]).removeprefix("::") == "package"


def _tcl_reason(node: Any, ancestors: list[Any]) -> str:
    """Why a Tcl load word the grammar reads as run names no file or module."""
    written = ancestors[0].text.split(b"\n")[node.start_point[0]].strip()
    if written.startswith(b"#"):
        return "on a comment line the grammar misreads as code"
    if _text(node) != "require" and written == node.text + b" {":
        return "a braced block follows: a switch arm or a list key, no file is named"
    for depth, outer in enumerate(ancestors):
        if outer.type != "braced_word" or depth == 0:
            continue
        owner = next((a for a in reversed(ancestors[:depth]) if a.type == "command"), None)
        name = _text(owner.children[0]).removeprefix("::") if owner is not None else ""
        if owner is not None and name not in ("for", "switch", "after", "uplevel", "eval", "bind", "time", "dict",
                                              "foreach", "lmap", "method", "constructor") and not _TCL_DEFINER.fullmatch(name):  # fmt: skip
            return "inside a braced word of a command that may read it as data"
    line = node.parent.text.split(b"\n")[0].decode("utf-8", "replace")
    if any(a.type == "ERROR" and a.text.count(b"\n") > 1 for a in ancestors):
        return "inside a region the grammar could not parse"
    joined = re.search(r"\[file join [^;]*\s[\w.-]+\]+\s*$", line)  # a literal file name ends it: it is named
    if not joined and ("$" in line or "[" in line):
        return "the operand is an expression: no file or module is named"
    return "no operand: nothing is named" if line.strip() == _text(node) else "UNSEEN"


# ------------------------------------------------------------------------------------------------ fortran

# A column-1 `c` / `*` line of a fixed form source. `c = 1`, `c(i) = 1` and `c%x = 1` are free form statements.
_FTN_COMMENT = re.compile(rb"(?m)^(?:\*|[cC](?![A-Za-z0-9_])(?![ \t]*(?:=(?!=)|\(|%)))")
_FTN_COLUMN_6 = re.compile(rb"(?m)^(     )(?:[$+*.#>&]|[1-9](?=[ \t]))")
# The miner's own list, not the engine's `_calls_out_ignore`: an extractor that shares it cannot disagree with it.
_FTN_INTRINSICS = frozenset(
    "abs achar acos acosh adjustl adjustr aimag aint all allocated alog alog10 amax0 amax1 amin0 amin1 amod anint "
    "any asin asinh associated atan atan2 atanh bit_size btest c_associated c_f_pointer c_funloc c_loc c_sizeof "
    "cabs ceiling char cmplx command_argument_count conjg cos cosh count cpu_time cshift dabs dacos dasin datan "
    "datan2 date_and_time dble dcmplx dconjg dcos dcosh dexp digits dim dimag dint dlog dlog10 dmax1 dmin1 dmod "
    "dnint dot_product dprod dsign dsin dsinh dsqrt dtan dtanh eoshift epsilon erf erfc exp exponent findloc "
    "float floor fraction gamma huge hypot iabs iachar iall iand iany ibclr ibits ibset ichar idim idint idnint "
    "ieor ifix index int ior iparity is_contiguous ishft ishftc isign kind lbound leadz len len_trim lge lgt lle "
    "llt log log10 log_gamma logical matmul max max0 max1 maxexponent maxloc maxval merge min min0 min1 "
    "minexponent minloc minval mod modulo move_alloc mvbits nearest new_line nint norm2 not null num_images "
    "pack parity popcnt precision present product radix random_number random_seed range rank real repeat reshape "
    "rrspacing scale scan selected_char_kind selected_int_kind selected_real_kind set_exponent shape shifta "
    "shiftl shiftr sign sin sinh size sngl spacing spread sqrt storage_size sum system_clock tan tanh this_image "
    "tiny trailz transfer transpose trim ubound unpack verify loc sizeof".split()
)
_FTN_UNITS = {
    "subroutine": "in-subroutine",
    "function": "in-function",
    "program": "in-program",
    "module_procedure": "in-module-procedure",
}


def _ftn_source(source: bytes) -> bytes:
    """Fixed form spelled for the grammar, byte offsets unchanged: column-1 comments and column-6 continuations."""
    if not _FTN_COMMENT.search(source):
        return source
    return _FTN_COLUMN_6.sub(rb"\1&", _FTN_COMMENT.sub(b"!", source))


# A statement's own word before a `(`. Inside a region the grammar could not parse, `IF (N.GT.1)` or `INTENT(IN)` reads
# as an expression, and the word as a function.
_FTN_STATEMENT_WORDS = frozenset(
    "allocate associate backspace bind block call case character class close codimension common complex critical data "
    "deallocate dimension do double else elseif elsewhere end endfile endif entry equivalence error exit extends "
    "flush forall format function generic go goto if implicit inquire integer intent interface namelist nullify open "
    "parameter pass precision print procedure program public private read result return rewind save select stop "
    "subroutine then to type use wait where while write".split()
)
_FTN_UNIT_LINE = re.compile(
    rb"(?im)^[ \t]*(?:(?P<end>end(?:[ \t]*(?:program|subroutine|function|procedure)\b[^\n]*|[ \t]*(?:!.*)?$))"
    rb"|(?!end\b)(?P<module>module[ \t]+(?!procedure\b|subroutine\b|function\b)\w)"
    rb"|(?!end\b)[^\n'\"=!%]{0,120}?\b(?P<unit>subroutine|function|program)[ \t]+\w)"
)


def _ftn_units(source: bytes) -> list[tuple[int, str | None]]:
    """(byte, the feature of the program unit open from there on), read from the unit lines alone: after a region the
    grammar cannot parse, its tree no longer says which unit a statement is in."""
    out: list[tuple[int, str | None]] = [(0, None)]
    stack: list[str | None] = []
    for m in _FTN_UNIT_LINE.finditer(source):
        if m.group("end"):
            del stack[-1:]
        elif m.group("module"):
            stack = [None]
        else:
            stack.append(_FTN_UNITS[m.group("unit").decode().lower()])
        out.append((m.start(), stack[-1] if stack else None))
    return out


def _ftn_unit_at(units: list[tuple[int, str | None]], byte: int, features: set[str]) -> set[str]:
    """`features` with the open unit when the tree gave none."""
    if features & set(_FTN_UNITS.values()):
        return features
    unit = units[bisect.bisect_right(units, byte, key=lambda u: u[0]) - 1][1]
    return features | {unit} if unit else features


def _ftn_context(ancestors: list[Any]) -> set[str]:
    unit = next((_FTN_UNITS[a.type] for a in reversed(ancestors) if a.type in _FTN_UNITS), None)
    features = {unit} if unit else set()
    if any(a.type == "if_statement" for a in ancestors):
        features.add("in-if")
    return features


def _ftn_arrays(root: Any) -> tuple[set[str], set[str], set[str]]:
    """The names this file declares as an array variable, an array component and a derived type (lower case)."""
    variables: set[str] = set()
    components: set[str] = set()
    types: set[str] = set()
    for node, ancestors in _walk(root):
        inside = components if any(a.type == "derived_type_definition" for a in ancestors) else variables
        if node.type in ("sized_declarator", "sized_allocation") and node.named_children:
            inside.add(_text(node.named_children[0]).lower())
        elif node.type in ("variable_declaration", "variable_modification"):
            qualifiers = " ".join(_text(c).lower() for c in node.named_children if c.type == "type_qualifier")
            if "dimension" in qualifiers or "allocatable" in qualifiers:
                inside.update(_text(c).lower() for c in node.named_children if c.type == "identifier")
        elif node.type == "type_name" and ancestors and ancestors[-1].type == "derived_type_statement":
            types.add(_text(node).lower())
    return variables, components, types


def _ftn_project_names(source: bytes) -> ProjectNames:
    """What a Fortran file tells the other files of its repository: its module arrays and array components, and its
    procedures and type-bound names."""
    root, _ = _parse(_ftn_source(source), "fortran")
    data: set[str] = set()
    calls: set[str] = set()
    for node, ancestors in _walk(root):
        above = {a.type for a in ancestors}
        if node.type in ("subroutine_statement", "function_statement", "module_procedure_statement"):
            calls.update(_text(c).lower() for c in node.named_children if c.type == "name")
        elif (
            node.type in ("procedure_statement", "binding", "generic_statement") and "derived_type_procedures" in above
        ):
            calls.update(_text(n).lower() for n, _ in _walk(node) if n.type in ("method_name", "binding_name"))
        elif node.type == "sized_declarator" and not above & {"subroutine", "function", "program"}:
            data.add(_text(node.named_children[0]).lower())
        elif node.type == "variable_declaration" and not above & {"subroutine", "function", "program"}:
            qualifiers = " ".join(_text(c).lower() for c in node.named_children if c.type == "type_qualifier")
            if "dimension" in qualifiers or "allocatable" in qualifiers:
                data.update(_text(c).lower() for c in node.named_children if c.type == "identifier")
    return ProjectNames(frozenset(calls), frozenset(data))


def _ftn_import(node: Any, ancestors: list[Any]) -> tuple[str, set[str], str] | None:
    """(head word, features, the name or path loaded) for a load statement, else None."""
    features = _ftn_context(ancestors)
    if node.type == "use_statement":
        module = next((c for c in node.named_children if c.type == "module_name"), None)
        if module is None:
            return None
        words = {c.type for c in node.children}
        features |= words & {"intrinsic", "non_intrinsic"}
        if "::" in words:
            features.add("double-colon")
        inside = {n.type for n, ancestors_ in _walk(node) if ancestors_}  # a rename needs no `only` list
        for kind, feature in (("only", "only"), ("use_alias", "rename"), ("operator", "operator")):
            if kind in inside:
                features.add(feature)
        if "assignment" in inside:
            features.add("operator")
        return "use", features, _text(module)
    if node.type in ("include_statement", "preproc_include"):
        operand = node.named_children[0] if node.named_children else None
        if operand is None:
            return None
        if operand.type == "system_lib_string":
            features.add("system")
        head = "include" if node.type == "include_statement" else "#include"
        return head, features, _text(operand).strip("\"'<>")
    if node.type == "submodule_statement":
        parents = [c for c in node.named_children if c.type == "module_name"]
        if not parents:
            return None
        if len(parents) > 1:
            features.add("nested-parent")
        return "submodule", features, _text(parents[0])
    return None


def _ftn_member(node: Any) -> tuple[str, set[str]]:
    """(component name, features) of `a%b`."""
    name = next((c for c in node.named_children if c.type == "type_member"), None)
    base = node.named_children[0]
    features = {"chained"} if base.type == "derived_type_member_expression" else set()
    if base.type == "call_expression":
        features.add("element-receiver")
    return _text(name) if name is not None else "", features


def _ftn_call(node: Any, ancestors: list[Any], arrays: tuple[set[str], set[str], set[str]]) -> tuple | None:
    """(head word, features, callee) for a `call` statement or a function reference, else None.

    `a(i)` and `f(x)` are spelled alike. A type this file declares, written so, is a constructor (a call to the
    name written, contract C3). Not a call: an array this file declares, an array section or
    substring, a store target, a `read` / `data` item, an element that is itself subscripted or a receiver,
    and an intrinsic. An array another file declares is told apart only when a whole repository is mined
    (`project_names`): alone, `f(i)` counts as a function reference and `a%b(i)` as a `member-reference`.
    """
    if node.type not in ("subroutine_call", "call_expression") or not node.named_children:
        return None
    callee = node.named_children[0]
    arguments = next((c for c in node.named_children[1:] if c.type == "argument_list"), None)
    features = _ftn_context(ancestors)
    statement = node.type == "subroutine_call"
    variables, components, types = arrays
    if not statement:
        parent = ancestors[-1]
        if parent.type in ("derived_type_member_expression", "call_expression", "assignment_statement"):
            if parent.named_children[0] == node:
                return None
        if parent.type in ("input_item_list", "pointer_association_statement"):
            return None
        if any(a.type == "data_statement" for a in ancestors):
            return None
        if arguments is not None and any(c.type == "extent_specifier" for c in arguments.named_children):
            return None
    if callee.type == "identifier":
        name = _text(callee)
        if not statement and name.lower() in variables | _FTN_INTRINSICS | _FTN_STATEMENT_WORDS:
            return None
        head = "subroutine" if statement else "constructor" if name.lower() in types else "function"
    elif callee.type == "derived_type_member_expression":
        name, more = _ftn_member(callee)
        if not statement and name.lower() in components:
            return None
        features |= more
        head = "type-bound" if statement else "member-reference"  # a bound function, or a component element
    else:
        return None
    if not statement and _is_project_data(name.lower()):
        return None  # an element of an array another file of the repository declares
    if statement and (arguments is None or not arguments.named_children):
        features.add("no-args")
    if node.start_point[0] != node.end_point[0]:
        features.add("multiline")
    return head, features, name


def fortran_shapes(source: bytes) -> list[Shape]:
    """The import and call shapes of one Fortran file, free or fixed form. `.inc` is not read: PHP and C use it too."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    text = _ftn_source(source)
    root, _ = _parse(text, "fortran")
    lines = source.decode("utf-8", "replace").split("\n")
    arrays, units = _ftn_arrays(root), _ftn_units(text)
    shapes = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        load = _ftn_import(node, ancestors)
        if load is not None:
            head, features, target = load
            features = _ftn_unit_at(units, node.start_byte, features)
            shapes.append(Shape(_key("import", head, features), import_shape(target), line, anchor=_span(node)))
            continue
        call = _ftn_call(node, ancestors, arrays)
        if call is not None:
            head, features, name = call
            features = _ftn_unit_at(units, node.start_byte, features)
            shapes.append(Shape(_key("call", head, features), shape_family(lines[line - 1], name), line, _span(node)))
    return shapes


# ------------------------------------------------------------------------------------------------ apex

_APEX_CALLS = ("method_invocation", "object_creation_expression", "explicit_constructor_invocation")


def _apex_type_loader(node: Any) -> bool:
    """`Type.forName` / `System.Type.forName` in any letter case: the language's one load form."""
    receiver = node.child_by_field_name("object")
    return _text(node.child_by_field_name("name")).lower() == "forname" and "".join(
        _text(receiver).split()
    ).lower() in ("type", "system.type")


def _apex_import(node: Any) -> tuple[str, str] | None:
    """(shape key, the class name) of a `Type.forName` whose arguments are string literals, else None."""
    arguments = node.child_by_field_name("arguments")
    given = [c for c in arguments.named_children if "comment" not in c.type] if arguments is not None else []
    if not _apex_type_loader(node) or len(given) not in (1, 2) or any(c.type != "string_literal" for c in given):
        return None
    names = [_text(c)[1:-1] for c in given]
    features = {"namespaced"} if len(names) == 2 else set()
    if "." in names[-1]:
        features.add("dotted")
    return _key("import", "forname", features), names[-1]


def _apex_call(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """Java's call shapes plus Apex's own contexts: triggers, property accessors, `System.runAs`, SOQL binds, `?.`."""
    key, name = _java_call(node, ancestors)
    head, *features = key.split("+")
    found = set(features)
    above = {a.type for a in ancestors}
    if "accessor_declaration" in above:
        found.discard("in-field-init")
        found.add("in-accessor")
    elif "trigger_declaration" in above and not found - {"multiline", "type-args"}:
        found.add("in-trigger")
    if "run_as_statement" in above:
        found.add("in-run-as")
    if "bound_apex_expression" in above:
        found.add("soql-bind")
    if any(c.type == "safe_navigation_operator" for c in node.children):
        found.add("safe-nav")
    return _key("call", head.partition(":")[2], found), name


def apex_shapes(source: bytes) -> list[Shape]:
    """Calls, `new`, constructor chaining and `Type.forName`. DML, SOQL, annotations and the `{...}` initialiser of a
    platform collection or an array's `new T[n]` call nothing."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "apex")
    lines = source.decode("utf-8", "replace").split("\n")
    found: list[Shape] = []
    for node, ancestors in _walk(root):
        if node.type not in _APEX_CALLS:
            continue
        line = node.start_point[0] + 1
        if node.type == "method_invocation":
            load = _apex_import(node)
            if load is not None:
                found.append(Shape(load[0], import_shape(load[1]), line, anchor=_span(node)))
        key, name = _apex_call(node, ancestors)
        row = (node.child_by_field_name("arguments") or node).start_point[0]
        found.append(Shape(key, shape_family(lines[row], name), line, _span(node)))
    return found


def _apex_reason(node: Any, parent: Any) -> str:
    """Why a `forName` word heads no import, or UNSEEN."""
    if parent.type != "method_invocation" or parent.child_by_field_name("name") != node:
        return "`forName` is named, not called"
    if not _apex_type_loader(parent):
        return "a `forName` of another receiver loads no class"
    arguments = parent.child_by_field_name("arguments")
    if any(c.type != "string_literal" for c in arguments.named_children if "comment" not in c.type):
        return "an argument is not a string literal: no class is named"
    return "UNSEEN"


# ------------------------------------------------------------------------------------------------ haskell

_HS_LATEX = re.compile(rb"^\\begin\{code\}", re.M)
_HS_BIRD = re.compile(rb"^>[ \t]", re.M)
_HS_PLAIN = re.compile(rb"^(?:module|import)\b", re.M)
# subtrees that hold types, patterns or names: nothing in them is a call
_HS_TYPES = frozenset({"data_type", "newtype", "type_synonym", "type_family", "type_instance", "kind_signature",
                       "context", "type_patterns", "type_application", "deriving", "exports", "imports",
                       "foreign_import", "foreign_export", "fixity", "pragma"})  # fmt: skip
_HS_UNREAD_FIELDS = frozenset({"pattern", "patterns", "type"})
_HS_SCOPES = {"let": "in-let", "let_in": "in-let", "guards": "in-guard", "lambda": "in-lambda",
              "lambda_case": "in-lambda", "do": "in-do"}  # fmt: skip
_HS_APPLY_OPS = {"$": "dollar", "$!": "dollar"}
# operator -> which side of it is run or applied: -1 the operand on its left, 1 the one on its right
_HS_FUNCTION_SIDES = {"<$>": (-1,), "<&>": (1,), "&": (1,), "=<<": (-1,), ">>=": (-1, 1), ">>": (-1, 1),
                      ">=>": (-1, 1), "<=<": (-1, 1)}  # fmt: skip


def _hs_source(source: bytes) -> bytes:
    """A literate file with its prose blanked (line numbers kept); any other file as it is."""
    latex = _HS_LATEX.search(source) is not None
    if not latex and (_HS_BIRD.search(source) is None or _HS_PLAIN.search(source) is not None):
        return source
    lines, inside = [], False
    for line in source.split(b"\n"):
        if latex:
            marker = line.startswith((b"\\begin{code}", b"\\end{code}"))
            if marker:
                inside = line.startswith(b"\\begin")
            lines.append(line if inside and not marker else b"")
        else:
            lines.append(b" " + line[1:] if line.startswith(b">") else b"")
    return b"\n".join(lines)


def _hs_cpp_lines(source: bytes) -> set[int]:
    """The 1-based lines inside a CPP conditional. The grammar keeps `#if` beside the code, not around it."""
    depth, found = 0, set()
    for number, line in enumerate(source.split(b"\n"), 1):
        word = re.match(rb"#[ \t]*(\w+)", line)
        if word and word[1] in (b"if", b"ifdef", b"ifndef"):
            depth += 1
        elif word and word[1] == b"endif":
            depth = max(0, depth - 1)
        elif depth:
            found.add(number)
    return found


def _hs_import(node: Any, conditional: set[int]) -> tuple[str, str] | None:
    """(shape key, the module) of one `import` declaration."""
    module = node.child_by_field_name("module")
    if module is None:
        return None
    words = {c.type: c.start_byte for c in node.children if not c.is_named}
    head = "module"
    if "qualified" in words:
        head = "qualified-post" if words["qualified"] > module.start_byte else "qualified"
    features = set()
    if node.child_by_field_name("alias") is not None:
        features.add("as")
    if "hiding" in words:
        features.add("hiding")
    elif any(c.type == "import_list" for c in node.children):
        features.add("list")
    if any(c.type == "import_package" for c in node.children):
        features.add("package")
    if any(c.type == "pragma" and "SOURCE" in _text(c) for c in node.children):
        features.add("source")
    if "safe" in words or any(c.type == "ERROR" and _text(c) == "safe" for c in node.children):
        features.add("safe")
    if node.end_point[0] > node.start_point[0]:
        features.add("multiline")
    if node.start_point[0] + 1 in conditional:
        features.add("in-cpp")
    return _key("import", head, features), _text(module)


def _hs_walk(root: Any) -> Iterator[tuple[Any, list[Any], str | None]]:
    """(node, its ancestors, its field) for every node of an expression position."""
    stack: list[tuple[Any, list[Any], str | None]] = [(root, [], None)]
    while stack:
        node, ancestors, field = stack.pop()
        yield node, ancestors, field
        below = [*ancestors, node]
        for index, child in enumerate(node.children):
            name = node.field_name_for_child(index)
            if child.type in _HS_TYPES or (name in _HS_UNREAD_FIELDS and node.type != "view_pattern"):
                # a view pattern is the one expression written inside a pattern
                stack.extend((n, [*below, child], "expression") for n in _hs_views(child))
                continue
            if node.type == "function" and name is None and child.type == "infix":
                continue  # `x <+> y = ...`: the left side of an operator's definition
            stack.append((child, below, name))


def _hs_views(node: Any) -> list[Any]:
    return [
        n.child_by_field_name("expression")
        for n, _ in _walk(node)
        if n.type == "view_pattern" and n.child_by_field_name("expression") is not None
    ]


def _hs_named(node: Any) -> tuple[str, str] | None:
    """(head, the last segment of the name) of a variable or constructor, plain or module-qualified."""
    if node is None:
        return None
    if node.type in ("variable", "constructor"):
        return ("name" if node.type == "variable" else "constructor"), _text(node)
    if node.type == "qualified" and node.named_children:
        last = node.named_children[-1]
        if last.type in ("variable", "constructor"):
            return ("qualified" if last.type == "variable" else "qualified-constructor"), _text(last)
    return None


def _hs_bound(ancestors: list[Any]) -> set[str]:
    """The names the enclosing patterns bind: a bare use of one is a value, not a top-level function run by name."""
    found: set[str] = set()
    for above in ancestors:
        patterns = [above.child_by_field_name(f) for f in ("patterns", "pattern")]
        if above.type == "do":
            patterns += [c.child_by_field_name("pattern") for c in above.named_children if c.type == "bind"]
        for pattern in patterns:
            if pattern is not None:
                found.update(_text(n) for n, _ in _walk(pattern) if n.type == "variable")
    return found


def _hs_operator(node: Any) -> str:
    return _text(node.child_by_field_name("operator"))


def _hs_beside(node: Any, ancestors: list[Any]) -> tuple[str, str]:
    """The operators written just left and right of an operand. The grammar applies no precedence, so an infix
    chain nests to one side: the neighbour is found in the nearest infix that holds the operand on that side."""
    sides = ["", ""]
    child = node
    for above in reversed(ancestors):
        if above.type != "infix":
            break
        if child == above.child_by_field_name("left_operand"):
            sides[1] = sides[1] or _hs_operator(above)
        elif child == above.child_by_field_name("right_operand"):
            sides[0] = sides[0] or _hs_operator(above)
        child = above
    return sides[0], sides[1]


def _hs_reference(node: Any, ancestors: list[Any], field: str | None) -> tuple[str, str] | None:
    """(head, name) of a function run without being written before its arguments: `f $ x`, `x & f`, `f . g`,
    `f <$> x`, `x >>= f`, a bare action of a `do` block."""
    named = _hs_named(node)
    if named is None or not ancestors:
        return None
    parent = ancestors[-1]
    kind, name = named
    if parent.type == "infix" and field in ("left_operand", "right_operand"):
        left, right = _hs_beside(node, ancestors)
        if "." in (left, right):
            head = "composed"
        elif right in _HS_APPLY_OPS:
            return (_HS_APPLY_OPS[right], name)  # a parameter applied with `$` is still a call
        elif -1 in _HS_FUNCTION_SIDES.get(right, ()) or 1 in _HS_FUNCTION_SIDES.get(left, ()):
            head = "operator-arg"
        else:
            return None
    elif (
        len(ancestors) > 1
        and ancestors[-2].type == "do"
        and (parent.type == "exp" or (parent.type == "bind" and field == "expression"))
    ):
        head = "do-action"
    else:
        return None
    if kind not in ("name", "qualified"):
        return None  # a bare constructor is a value
    return None if kind == "name" and name in _hs_bound(ancestors) else (head, name)


def _hs_call(node: Any, ancestors: list[Any], field: str | None) -> tuple[str, str] | None:
    """(head, name) of the call one node writes, else None."""
    if node.type == "apply":
        function = node.child_by_field_name("function")
        if function is None or (field == "function" and ancestors[-1].type == "apply"):
            return None  # a type, or the inside of a longer application
        while function.type == "apply":
            function = function.child_by_field_name("function")
        return _hs_named(function)
    if node.type == "record":
        named = _hs_named(node.child_by_field_name("expression"))
        return ("record", named[1]) if named and named[0].endswith("constructor") else None
    if node.type == "infix_id" and node.named_children:
        named = _hs_named(node.named_children[0])
        return ("infix", named[1]) if named else None
    return _hs_reference(node, ancestors, field)


def _hs_contexts(node: Any, ancestors: list[Any]) -> set[str]:
    """The nearest scope the call is written in, and the instance or class that holds it."""
    found = set()
    for index in range(len(ancestors) - 1, -1, -1):
        above = ancestors[index]
        scope = _HS_SCOPES.get(above.type)
        if above.type == "local_binds":
            scope = "in-let" if ancestors[index - 1].type in ("let", "let_in") else "in-where"
        if scope:
            found.add(scope)
            break
    types = {a.type for a in ancestors}
    found |= {label for kind, label in (("instance", "in-instance"), ("class", "in-class")) if kind in types}
    if node.end_point[0] > node.start_point[0]:
        found.add("multiline")
    return found


def haskell_shapes(source: bytes) -> list[Shape]:
    """The imports and calls of one Haskell file, plain or literate. A symbolic operator (`<+>`) is not counted,
    nor a function only passed as a value (`map f xs`)."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    source = _hs_source(source)
    root, _ = _parse(source, "haskell")
    lines = source.decode("utf-8", "replace").split("\n")
    conditional = _hs_cpp_lines(source)
    shapes = []
    for node, _ancestors in _walk(root):
        if node.type == "import" and node.is_named:
            load = _hs_import(node, conditional)
            if load is not None:
                line = node.start_point[0] + 1
                shapes.append(Shape(load[0], import_shape(load[1]), line, anchor=_span(node)))
    for node, ancestors, field in _hs_walk(root):
        call = _hs_call(node, ancestors, field)
        if call is not None:
            line = node.start_point[0] + 1
            key = _key("call", call[0], _hs_contexts(node, ancestors))
            shapes.append(Shape(key, shape_family(lines[line - 1], call[1]), line, _span(node)))
    return shapes


# ------------------------------------------------------------------------------------------------ elixir

_EX_LOADS = frozenset({"alias", "import", "require", "use"})
_EX_DEFINERS = frozenset(
    {"def", "defp", "defmacro", "defmacrop", "defguard", "defguardp", "defdelegate", "defn", "defnp"}
)
_EX_NOT_CALLS = _EX_DEFINERS | frozenset(
    "defmodule defprotocol defimpl defstruct defexception defoverridable case cond if unless with for try receive "
    "quote unquote unquote_splicing super raise reraise throw else".split()
)
_EX_TYPESPECS = frozenset({"spec", "type", "typep", "opaque", "callback", "macrocallback"})
_EX_TESTS = frozenset({"test", "setup", "setup_all"})


def _ex_target(node: Any) -> str:
    """The name of a call whose target is a bare identifier, else ''."""
    target = node.child_by_field_name("target") if node.type == "call" else None
    return _text(target) if target is not None and target.type == "identifier" else ""


def _ex_args(node: Any) -> Any:
    return next((child for child in node.named_children if child.type == "arguments"), None)


def _ex_operator(node: Any) -> str:
    operator = node.child_by_field_name("operator") if node.type in ("binary_operator", "unary_operator") else None
    return operator.type if operator is not None else ""


def _ex_attribute(node: Any) -> str:
    """The attribute name of an `@name ...` node, else ''."""
    if _ex_operator(node) != "@":
        return ""
    operand = node.child_by_field_name("operand")
    if operand is None:
        return ""
    return _ex_target(operand) or _text(operand)


def _ex_is_head(node: Any, ancestors: list[Any]) -> bool:
    """Whether a call is the name and parameters a `def` (or `defdelegate`, `defguard`) declares."""
    child = node
    for parent in reversed(ancestors):
        if parent.type == "binary_operator" and _ex_operator(parent) == "when":
            if parent.child_by_field_name("left") != child:
                return False
            child = parent
            continue
        return parent.type == "arguments" and parent.parent is not None and _ex_target(parent.parent) in _EX_DEFINERS
    return False


def _ex_skipped(node: Any, ancestors: list[Any]) -> str:
    """Why a call-shaped node is no call at all ('' when it may be one)."""
    chain = [*ancestors, node]
    for index, parent in enumerate(chain[:-1]):
        if _ex_attribute(parent) in _EX_TYPESPECS:
            return "a typespec, not code"
        if parent.type == "bitstring":
            for inner, child in zip(chain[index + 1 :], chain[index + 2 :], strict=False):
                if _ex_operator(inner) == "::" and inner.child_by_field_name("right") == child:
                    return "a bitstring type specifier"
    if ancestors and _ex_attribute(ancestors[-1]):
        return "a module attribute, not a call"
    if _ex_is_head(node, ancestors):
        return "the head a definition declares"
    if node.type == "call":
        target = node.child_by_field_name("target")
        if target is not None and target.type == "dot" and _ex_args(node) is None:
            left, right = target.child_by_field_name("left"), target.child_by_field_name("right")
            module = left is not None and (left.type in ("alias", "atom") or _text(left) == "__MODULE__")
            piped = bool(ancestors) and _ex_operator(ancestors[-1]) == "|>"
            if right is not None and not module and not piped:
                return "a field read on a value (no parentheses)"
    return ""


def _ex_contexts(node: Any, ancestors: list[Any]) -> set[str]:
    contexts: set[str] = set()
    child = node
    for parent in reversed(ancestors):
        operator = _ex_operator(parent)
        if child == node and operator == "|>" and parent.child_by_field_name("right") == node:
            contexts.add("in-pipe")
        elif operator == "when" and parent.child_by_field_name("right") == child:
            contexts.add("in-guard")
        elif parent.type == "pair" and parent.named_children and _text(parent.named_children[0]).strip() == "do:":
            contexts.add("in-do-keyword")
        elif parent.type == "anonymous_function":
            contexts.add("in-fn")
        elif parent.type == "interpolation":
            contexts.add("in-interpolation")
        elif _ex_attribute(parent):
            contexts.add("in-attribute")
        elif _ex_target(parent) == "quote":
            contexts.add("in-quote")
        elif _ex_target(parent) in _EX_TESTS:
            contexts.add("in-test")
        child = parent
    args = _ex_args(node) if node.type == "call" else None
    if args is not None and args.start_point[0] != args.end_point[0]:
        contexts.add("multiline")
    return contexts


def _ex_import(node: Any, head: str, ancestors: list[Any]) -> tuple[set[str], str]:
    """(features, module text) of one `alias` / `import` / `require` / `use`."""
    args = _ex_args(node)
    module, *rest = args.named_children
    features: set[str] = set()
    text = _text(module)
    if module.type == "dot" and any(child.type == "tuple" for child in module.named_children):
        features.add("multi")
    if text.startswith("__MODULE__"):
        features.add("module-self")
    elif module.type == "atom":
        features.add("erlang")
    elif module.type not in ("alias", "dot") or "unquote" in text:
        features.add("dynamic")
    for options in (child for child in rest if child.type == "keywords"):
        for pair in options.named_children:
            name = _text(pair.named_children[0]).strip().rstrip(":")
            features.add(name if name in ("as", "only", "except") else "opts")
    for parent in ancestors:
        if _ex_target(parent) in _EX_DEFINERS:
            features.add("in-function")
        elif _ex_target(parent) == "quote":
            features.add("in-quote")
    if node.start_point[0] != node.end_point[0]:
        features.add("multiline")
    return features, text


def _ex_call_head(node: Any) -> tuple[str, str]:
    """(shape head, callee name) of a call node that is a call."""
    target = node.child_by_field_name("target")
    if target.type == "identifier":
        return ("apply" if _text(target) == "apply" else "name"), _text(target)
    if target.type != "dot":
        return "chained", _text(target)
    left, right = target.child_by_field_name("left"), target.child_by_field_name("right")
    if right is None:
        return "anonymous", _text(left)
    name = _text(right)
    if left.type == "alias":
        return "remote", name
    if left.type == "atom":
        return "erlang", name
    if _text(left) == "__MODULE__":
        return "self-module", name
    if left.type == "call" and _ex_args(left) is not None:
        return "chained", name
    return "variable-module", name


def elixir_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "elixir")
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []
    captured: set[tuple[int, int]] = set()  # the `M.f` inside `&M.f/1`, already reported as the capture

    def call(node: Any, head: str, name: str, ancestors: list[Any], span: tuple[int, int]) -> None:
        line = node.start_point[0] + 1
        key = _key("call", head, _ex_contexts(node, ancestors))
        shapes.append(Shape(key, shape_family(lines[line - 1], name), line, span))

    for node, ancestors in _walk(root):
        if node.type == "call":
            head = _ex_target(node)
            if head == "defdelegate" and _ex_args(node) is not None:
                call(node, "delegate", head, ancestors, _span(node))
            if _ex_skipped(node, ancestors):
                continue
            if head in _EX_LOADS:
                args = _ex_args(node)
                if args is not None and args.named_children:
                    features, text = _ex_import(node, head, ancestors)
                    line = node.start_point[0] + 1
                    shapes.append(Shape(_key("import", head, features), import_shape(text), line, anchor=_span(node)))
                continue
            if head in _EX_NOT_CALLS or _span(node) in captured:
                continue
            call(node, *_ex_call_head(node), ancestors, _span(node))
        elif _ex_operator(node) == "|>":
            right = node.child_by_field_name("right")
            if right is not None and right.type == "identifier" and not _ex_skipped(node, ancestors):
                call(node, "pipe-bare", _text(right), ancestors, _span(node))
        elif _ex_operator(node) == "&":
            slash = node.child_by_field_name("operand")
            if slash is None or _ex_operator(slash) != "/" or slash.child_by_field_name("right").type != "integer":
                continue
            callee = slash.child_by_field_name("left")
            if callee.type == "identifier":
                call(node, "capture", _text(callee), ancestors, _span(node))
            elif callee.type == "call":
                captured.add(_span(callee))
                call(node, "capture", _ex_call_head(callee)[1], ancestors, _span(callee))
    return shapes


# ------------------------------------------------------------------------------------------------ erlang

_ERL_LOADS = {
    "pp_include": "include",
    "pp_include_lib": "include_lib",
    "import_attribute": "import",
    "behaviour_attribute": "behaviour",
}
_ERL_HEAD_WORDS = frozenset({"include", "include_lib", "import", "behaviour", "behavior"})
# Forms that write call-shaped text which never runs: types, name/arity lists, attribute terms, preprocessor tests.
_ERL_NOT_CODE = frozenset(
    {
        "spec",
        "callback",
        "type_alias",
        "opaque",
        "nominal",
        "field_type",
        "export_attribute",
        "export_type_attribute",
        "compile_options_attribute",
        "wild_attribute",
        "pp_if",
        "pp_elif",
    }
)
_ERL_CONTEXTS = {
    "anonymous_fun": "in-fun",
    "guard": "in-guard",
    "pp_define": "in-macro-definition",
    "macro_call_args": "in-macro-argument",
    "list_comprehension": "in-comprehension",
    "binary_comprehension": "in-comprehension",
    "map_comprehension": "in-comprehension",
    "record_decl": "in-record-default",
}
_ERL_SPAWNS = frozenset({"spawn", "spawn_link", "spawn_monitor", "spawn_opt"})
_ERL_APPLIES = frozenset({"apply", "apply_after", "apply_interval", "apply_repeatedly"})


def _erl_conditional_forms(root: Any) -> set[tuple[int, int]]:
    """Spans of the top-level forms between an `-ifdef` / `-ifndef` / `-if` and its `-endif`. The grammar keeps
    them siblings of the directives, so nesting is counted in source order."""
    depth = 0
    inside: set[tuple[int, int]] = set()
    for form in root.named_children:
        if form.type in ("pp_ifdef", "pp_ifndef", "pp_if"):
            depth += 1
        elif form.type == "pp_endif":
            depth = max(depth - 1, 0)
        elif depth:
            inside.add(_span(form))
    return inside


def _erl_mfa(node: Any, name: str) -> str:
    """'apply' or 'spawn-mfa' when a call names its target as module, function, arguments, else ''."""
    if name not in _ERL_SPAWNS and name not in _ERL_APPLIES:
        return ""
    args = node.child_by_field_name("args")
    values = args.named_children if args is not None else []
    if name == "spawn_opt":
        values = values[:-1]  # the options come after the argument list
    if len(values) < 3:
        return ""
    module, function, arguments = values[-3:]
    named = module.type in ("atom", "var", "macro_call_expr") and function.type in ("atom", "var")
    if not named or arguments.type not in ("list", "var"):
        return ""
    return "spawn-mfa" if name in _ERL_SPAWNS else "apply"


def _erl_module_head(module: Any) -> str:
    if module.type == "atom":
        return "remote"
    if module.type == "var":
        return "variable-module"
    if module.type == "macro_call_expr":
        return "self-module" if _text(module) == "?MODULE" else "macro-module"
    return "expression-module"


def _erl_call(node: Any, ancestors: list[Any]) -> tuple[str, str, set[str]] | None:
    """(shape head, callee name, features) of a node that calls or names a function, else None."""
    parent = ancestors[-1] if ancestors else None
    if node.type == "remote":
        target = node.child_by_field_name("fun")
        qualifier = node.child_by_field_name("module")
        module = qualifier.child_by_field_name("module") if qualifier is not None else None
        if target is None or module is None or target.type not in ("call", "macro_call_expr"):
            return None  # `m:f` with no arguments calls nothing
        head = _erl_module_head(module)
        if target.type == "macro_call_expr":
            return head, _text(target.child_by_field_name("name")), {"macro-function"}
        callee = target.child_by_field_name("expr")
        name = _text(callee)
        features = {"variable-function"} if callee.type == "var" else set()
        mfa = _erl_mfa(target, name)
        return (mfa, name, {"qualified"}) if mfa else (head, name, features)
    if parent is not None and parent.type == "remote":
        return None  # the module or function half of a qualified call, reported as the whole
    if node.type == "call":
        callee = node.child_by_field_name("expr")
        if callee.type == "var":
            return "variable", _text(callee), set()
        if callee.type != "atom":
            return "expression", _text(callee), set()
        return _erl_mfa(node, _text(callee)) or "local", _text(callee), set()
    if node.type == "macro_call_expr":
        if node.child_by_field_name("args") is None:
            return None  # `?NAME`: a constant, not a call
        if parent is not None and parent.type == "function_clause" and parent.child_by_field_name("name") == node:
            return None  # a clause head
        return "macro", _text(node.child_by_field_name("name")), set()
    if node.type == "internal_fun":
        function = node.child_by_field_name("fun")
        return "fun-ref", _text(function), set()
    if node.type == "external_fun":
        qualifier = node.child_by_field_name("module")
        module = qualifier.child_by_field_name("name") if qualifier is not None else None
        function = node.child_by_field_name("fun")
        if module is None:
            return None
        features = {"variable-function"} if function.type == "var" else set()
        if _erl_module_head(module) != "remote":
            features.add(_erl_module_head(module))
        return "external-fun-ref", _text(function), features
    return None


def _erl_contexts(node: Any, ancestors: list[Any]) -> set[str]:
    contexts = {_ERL_CONTEXTS[a.type] for a in ancestors if a.type in _ERL_CONTEXTS}
    if node.start_point[0] != node.end_point[0]:
        contexts.add("multiline")
    return contexts


def erlang_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "erlang")
    lines = source.decode("utf-8", "replace").split("\n")
    conditional = _erl_conditional_forms(root)
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        if any(a.type in _ERL_NOT_CODE for a in ancestors):
            continue
        line = node.start_point[0] + 1
        if node.type in _ERL_LOADS:
            head = _ERL_LOADS[node.type]
            operand = node.child_by_field_name({"import": "module", "behaviour": "name"}.get(head, "file"))
            if operand is None:
                continue
            if head == "behaviour" and any(c.type == "behavior" for c in node.children):
                head = "behavior"
            features = {"in-conditional"} if _span(node) in conditional else set()
            if operand.type == "macro_call_expr":
                features.add("macro-operand")
            if node.start_point[0] != node.end_point[0]:
                features.add("multiline")
            shapes.append(Shape(_key("import", head, features), import_shape(_text(operand)), line, anchor=_span(node)))
            continue
        found = _erl_call(node, ancestors)
        if found is None:
            continue
        head, name, features = found
        key = _key("call", head, features | _erl_contexts(node, ancestors))
        shapes.append(Shape(key, shape_family(lines[line - 1], name), line, _span(node)))
    return shapes


# ------------------------------------------------------------------------------------------------ julia

_JL_HEAD_WORDS = frozenset({"using", "import", "include"})
_JL_QUOTES = frozenset({"quote_statement", "quote_expression"})  # code held as data, not run
_JL_CALLS = frozenset({"call_expression", "broadcast_call_expression"})
_JL_IMPORT_CONTEXTS = {
    "module_definition": "in-module",
    "function_definition": "in-function",
    "macro_definition": "in-function",
    "if_statement": "in-if",
    "try_statement": "in-try",
    "macro_argument_list": "in-macro",
}
_JL_CONTEXTS = {
    "macro_argument_list": "in-macro",
    "comprehension_expression": "in-comprehension",
    "generator": "in-comprehension",
    "string_interpolation": "in-string",
    "arrow_function_expression": "in-lambda",
}


def _jl_defines(call: Any, ancestors: list[Any]) -> bool:
    """Whether a call node is the head of a definition: a `function` / `macro` signature or `f(x) = ...`,
    seen through `where` and a return type."""
    node = call
    for above in reversed(ancestors):
        if above.type == "signature":
            return True
        first = above.named_children[0] if above.named_children else None
        if first != node:
            return False
        if above.type == "assignment":
            return any(c.type == "operator" and _text(c) == "=" for c in above.children)
        if above.type not in ("where_expression", "typed_expression"):
            return False
        node = above
    return False


def _jl_import(node: Any) -> tuple[set[str], str]:
    """(features, the first module as written) of a `using` or `import` statement."""
    features: set[str] = set()
    operands = node.named_children
    if len(operands) == 1 and operands[0].type == "selected_import":
        features.add("selected")
        operands = operands[0].named_children
        if any(o.type == "import_alias" for o in operands):
            features.add("alias")
        operands = operands[:1]
    elif len(operands) > 1:
        features.add("list")
    if any(o.type == "import_alias" for o in operands):
        features.add("alias")
    module = operands[0] if operands else None
    if module is not None and module.type == "import_alias":
        module = module.named_children[0]
    token = _text(module)
    dots = len(token) - len(token.lstrip("."))
    if dots:
        features.add("relative" if dots == 1 else "parent")
    if "." in token[dots:]:
        features.add("dotted")
    return features, token


def _jl_include(callee: Any, arguments: Any) -> tuple[set[str], str] | None:
    """(features, the path as written) when a call is `include(...)`, else None."""
    features: set[str] = set()
    if callee.type == "field_expression":
        features.add("qualified")
        callee = callee.named_children[-1]
    if callee.type != "identifier" or _text(callee) != "include" or arguments is None:
        return None
    given = arguments.named_children
    if not given:
        return None
    if len(given) > 1:
        features.add("two-arguments")  # `include(mod, path)` or `include(mapexpr, path)`
    path = given[-1]
    if path.type == "call_expression" and _text(path.named_children[0]) == "joinpath":
        features.add("joinpath")
    elif path.type != "string_literal" or any(c.type == "string_interpolation" for c in path.named_children):
        features.add("computed")
    return features, _text(path).strip('"')


def _jl_callee(callee: Any) -> tuple[str, str]:
    """(shape head, callee name)."""
    if callee.type == "identifier":
        return "name", _text(callee)
    if callee.type == "field_expression":
        last = callee.named_children[-1]
        return ("qualified-operator" if last.type == "quote_expression" else "qualified"), _text(last).lstrip(":")
    if callee.type == "parametrized_type_expression":
        return "parametrized", _jl_callee(callee.named_children[0])[1]
    if callee.type == "interpolation_expression":
        return "interpolated", _text(callee)
    return "expression", _text(callee)


def _jl_call(node: Any, ancestors: list[Any]) -> tuple[str, str, set[str]] | None:
    """(shape head, callee name, features) of a node that calls a function or macro, else None."""
    if node.type in _JL_CALLS:
        if _jl_defines(node, ancestors):
            return None
        head, name = _jl_callee(node.named_children[0])
        features = {"broadcast"} if node.type == "broadcast_call_expression" else set()
        if any(c.type == "do_clause" for c in node.named_children):
            features.add("do-block")
        arguments = next((c for c in node.named_children if c.type == "argument_list"), None)
        if arguments is not None and any(a.type == "splat_expression" for a in arguments.named_children):
            features.add("splat")
        return head, name, features
    if node.type == "macrocall_expression":
        callee = node.named_children[0]
        features = set()
        if callee.type == "field_expression":
            features.add("qualified")
            callee = callee.named_children[-1]
        return "macro", _text(callee).lstrip("@"), features
    if node.type == "prefixed_string_literal":
        return "string-macro", _text(node.named_children[0]), set()
    if node.type == "binary_expression":
        values = node.named_children
        if len(values) != 3 or _text(values[1]) not in ("|>", ".|>"):
            return None
        if values[2].type not in ("identifier", "field_expression", "parametrized_type_expression"):
            return None  # a lambda or a call that returns the function: counted where it is written
        head, name = _jl_callee(values[2])
        features = {"broadcast"} if _text(values[1]) == ".|>" else set()
        if head != "name":
            features.add(head)
        return "pipe", name, features
    return None


def julia_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "julia")
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        if not node.is_named or node.type in _JL_QUOTES or any(a.type in _JL_QUOTES for a in ancestors):
            continue
        line = node.start_point[0] + 1
        multiline = {"multiline"} if node.start_point[0] != node.end_point[0] else set()
        contexts = {_JL_IMPORT_CONTEXTS[a.type] for a in ancestors if a.type in _JL_IMPORT_CONTEXTS}
        head, found = "", None
        if node.type in ("using_statement", "import_statement"):
            head, found = node.type.partition("_")[0], _jl_import(node)
        elif node.type == "call_expression" and not _jl_defines(node, ancestors):
            arguments = next((c for c in node.named_children if c.type == "argument_list"), None)
            head, found = "include", _jl_include(node.named_children[0], arguments)
        if found is not None:
            features, token = found
            key = _key("import", head, features | contexts | multiline)
            shapes.append(Shape(key, import_shape(token), line, anchor=_span(node)))
            continue
        called = _jl_call(node, ancestors)
        if called is None:
            continue
        head, name, features = called
        features |= {_JL_CONTEXTS[a.type] for a in ancestors if a.type in _JL_CONTEXTS}
        key = _key("call", head, features | multiline)
        shapes.append(Shape(key, shape_family(lines[line - 1], name), line, _span(node)))
    return shapes


# ------------------------------------------------------------------------------------------------ ocaml

_ML_HEAD_WORDS = frozenset({"open", "include"})
_ML_LOADS = {
    "open_module": "open",
    "open_module_signature": "open",
    "include_module": "include",
    "include_module_type": "include",
}
_ML_NOT_CODE = frozenset({"comment", "string", "quoted_string", "character"})
_ML_IMPORT_CONTEXTS = {
    "let_expression": "in-expression",
    "signature": "in-signature",
    "structure": "in-module",
    "module_definition": "in-module",
    "functor": "in-functor",
}
_ML_CONTEXTS = {
    "fun_expression": "in-lambda",
    "function_expression": "in-lambda",
    "extension": "in-extension",
    "attribute_payload": "in-extension",
    "local_open_expression": "in-local-open",
}
_ML_PIPES = {"|>": "forward", "@@": "backward"}


def _ml_callee(callee: Any) -> tuple[str, str]:
    """(shape head, callee name) of the function half of an application."""
    if callee.type == "value_path":
        names = [c for c in callee.named_children if c.type == "value_name" or c.type == "parenthesized_operator"]
        name = _text(names[-1]) if names else _text(callee)
        return ("qualified" if any(c.type == "module_path" for c in callee.named_children) else "name"), name
    if callee.type == "method_invocation":
        method = callee.child_by_field_name("method")
        return "method", _text(method) if method is not None else _text(callee)
    if callee.type == "parenthesized_expression":
        return "expression", _text(callee)
    return "expression", _text(callee)


def _ml_pipe(node: Any) -> tuple[str, set[str]] | None:
    """(callee name, features) of `x |> f` or `f @@ x` when the function is a plain name, else None. A function that
    is itself an application, a lambda or a method is counted where it is written."""
    parts = node.children
    operators = [c for c in parts if c.type in ("rel_operator", "concat_operator")]
    if len(operators) != 1 or _text(operators[0]) not in _ML_PIPES:
        return None
    direction = _ML_PIPES[_text(operators[0])]
    operands = [c for c in node.named_children if c != operators[0]]
    if len(operands) != 2:
        return None
    callee = operands[1] if direction == "forward" else operands[0]
    if callee.type != "value_path":
        return None
    head, name = _ml_callee(callee)
    features = {direction}
    if head != "name":
        features.add(head)
    return name, features


def _ml_reason(node: Any, parent: Any) -> str:
    """Why an `open` / `include` keyword heads no shape."""
    if parent.type == "ERROR":
        return "the grammar could not parse the statement"
    if parent.type in _ML_LOADS and not any(c.type.endswith("_path") for c in parent.named_children):
        return "the operand is a structure, functor application or signature: no module path is named"
    return "UNSEEN"


def ocaml_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "ocaml")
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        if not node.is_named or node.type in _ML_NOT_CODE or any(a.type in _ML_NOT_CODE for a in ancestors):
            continue
        line = node.start_point[0] + 1
        multiline = {"multiline"} if node.start_point[0] != node.end_point[0] else set()
        if node.type in _ML_LOADS:
            head = _ML_LOADS[node.type]
            operand = next((c for c in node.named_children if c.type.endswith("_path")), None)
            if operand is None:
                continue
            features = {_ML_IMPORT_CONTEXTS[a.type] for a in ancestors if a.type in _ML_IMPORT_CONTEXTS}
            if node.type in ("open_module_signature", "include_module_type"):
                features.add("in-signature")
            if any(c.type == "!" for c in node.children):
                features.add("override")
            shapes.append(
                Shape(
                    _key("import", head, features | multiline), import_shape(_text(operand)), line, anchor=_span(node)
                )
            )
            continue
        head, name, features = "", "", set()
        if node.type == "application_expression":
            callee = node.child_by_field_name("function")
            if callee is None or callee.type in ("constructor_path", "tag", "new_expression"):
                continue  # a variant constructor builds a value, and `new c a` is counted as the `new`
            head, name = _ml_callee(callee)
            if any(c.type == "labeled_argument" for c in node.named_children):
                features.add("labeled")
        elif node.type == "infix_expression":
            piped = _ml_pipe(node)
            if piped is None:
                continue
            head, (name, features) = "pipe", piped
        elif node.type == "new_expression":
            head, name = "new", _text(node.named_children[-1]) if node.named_children else ""
        else:
            continue
        features |= {_ML_CONTEXTS[a.type] for a in ancestors if a.type in _ML_CONTEXTS}
        shapes.append(
            Shape(_key("call", head, features | multiline), shape_family(lines[line - 1], name), line, _span(node))
        )
    return shapes


# ------------------------------------------------------------------------------------------------ fsharp

_FS_HEAD_WORDS = frozenset({"open"})
_FS_NOT_CODE = frozenset({"line_comment", "block_comment", "string", "triple_quoted_string", "verbatim_string"})
_FS_CONTEXTS = {
    "fun_expression": "in-lambda",
    "module_defn": "in-module",
    "namespace": "in-namespace",
}
_FS_PIPES = {"|>": "forward", "||>": "forward", "|||>": "forward", "<|": "backward", "<||": "backward"}


def _fs_callee(node: Any) -> Any:
    """The function half of a curried application: `f a b` parses as application(application(f, a), b)."""
    while node.type == "application_expression" and node.named_children:
        node = node.named_children[0]
    return node


def _fs_name(callee: Any) -> tuple[str, str]:
    """(shape head, callee name) of an application's function."""
    if callee.type == "long_identifier_or_op":
        path = next((c for c in callee.named_children if c.type == "long_identifier"), None)
        if path is not None:
            names = [c for c in path.named_children if c.type == "identifier"]
            return ("qualified" if len(names) > 1 else "name"), _text(names[-1]) if names else _text(path)
        return "name", _text(callee)
    if callee.type == "dot_expression":
        field = callee.child_by_field_name("field")
        return "method", _text(field) if field is not None else _text(callee)
    return "expression", _text(callee)


def _fs_pipe(node: Any) -> tuple[str, set[str]] | None:
    """(callee name, features) of `x |> f` or `f <| x` when the function is a plain name, else None."""
    operators = [c for c in node.children if c.type == "infix_op"]
    if len(operators) != 1 or _text(operators[0]) not in _FS_PIPES:
        return None
    direction = _FS_PIPES[_text(operators[0])]
    operands = [c for c in node.named_children if c != operators[0]]
    if len(operands) != 2:
        return None
    callee = operands[1] if direction == "forward" else operands[0]
    if callee.type != "long_identifier_or_op":
        return None
    head, name = _fs_name(callee)
    features = {direction}
    if head != "name":
        features.add(head)
    return name, features


def _fs_reason(node: Any, parent: Any) -> str:
    """Why an `open` keyword heads no shape."""
    if parent.type == "ERROR":
        return "the grammar could not parse the statement"
    return "UNSEEN"


def fsharp_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "fsharp")
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        if not node.is_named or node.type in _FS_NOT_CODE or any(a.type in _FS_NOT_CODE for a in ancestors):
            continue
        line = node.start_point[0] + 1
        multiline = {"multiline"} if node.start_point[0] != node.end_point[0] else set()
        contexts = {_FS_CONTEXTS[a.type] for a in ancestors if a.type in _FS_CONTEXTS}
        if node.type == "import_decl":
            operand = next((c for c in node.named_children if c.type == "long_identifier"), None)
            if operand is None:
                continue
            features = contexts | multiline
            if any(c.type == "type" for c in node.children):
                features.add("type")
            shapes.append(
                Shape(_key("import", "open", features), import_shape(_text(operand)), line, anchor=_span(node))
            )
            continue
        head, name, features = "", "", set()
        if node.type == "application_expression":
            parent = ancestors[-1] if ancestors else None
            if parent is not None and (
                parent.type == "application_expression"
                and parent.named_children
                and parent.named_children[0] == node  # the inner half of a curried application
                or parent.type == "prefixed_expression"
                and any(c.type == "new" for c in parent.children)
            ):
                continue
            head, name = _fs_name(_fs_callee(node))
        elif node.type == "prefixed_expression" and any(c.type == "new" for c in node.children):
            inner = next((c for c in node.named_children if c.type == "application_expression"), None)
            head, name = "new", _text(_fs_callee(inner)) if inner is not None else ""
        elif node.type == "infix_expression":
            piped = _fs_pipe(node)
            if piped is None:
                continue
            head, (name, features) = "pipe", piped
        else:
            continue
        shapes.append(
            Shape(
                _key("call", head, features | (contexts & {"in-lambda"}) | multiline),
                shape_family(lines[line - 1], name),
                line,
                _span(node),
            )
        )
    return shapes


# ------------------------------------------------------------------------------------------------ r

_R_LOADS = frozenset({"library", "require", "requireNamespace", "loadNamespace", "source"})
_R_QUOTERS = frozenset({"quote", "expression", "substitute"})  # code held as data, not run
_R_ASSIGNS = frozenset({"<-", "<<-", "=", "->", "->>"})
_R_PIPES = frozenset({"|>", "%>%", "%<>%", "%T>%", "%!>%"})


def _r_name(node: Any) -> str:
    return _text(node).strip("`")


def _r_function(call: Any) -> Any:
    return call.child_by_field_name("function")


def _r_load_word(call: Any) -> tuple[str, bool] | None:
    """(load word, written `pkg::word`) when a call is a package or file load, else None."""
    callee = _r_function(call)
    if callee is None:
        return None
    if callee.type == "identifier" and _text(callee) in _R_LOADS:
        return _text(callee), False
    if callee.type == "namespace_operator":
        rhs = callee.child_by_field_name("rhs")
        if rhs is not None and rhs.type == "identifier" and _text(rhs) in _R_LOADS:
            return _text(rhs), True
    return None


def _r_operand(call: Any, word: str) -> tuple[Any, set[str]]:
    """(the node naming the package or file, the argument names present) of a load call."""
    arguments = call.child_by_field_name("arguments")
    given = [a for a in (arguments.named_children if arguments is not None else []) if a.type == "argument"]
    named = {_r_name(a.child_by_field_name("name")): a for a in given if a.child_by_field_name("name") is not None}
    first = "file" if word == "source" else "package"
    chosen = named.get(first) or next((a for a in given if a.child_by_field_name("name") is None), None)
    value = chosen.child_by_field_name("value") if chosen is not None else None
    return value, set(named)


def _r_import(call: Any, word: str) -> tuple[set[str], str] | None:
    """(features, the operand as written) of a load call, or None when it names nothing (`library()`)."""
    value, named = _r_operand(call, word)
    if value is None:
        return None
    features: set[str] = set()
    if value.type == "string":
        token = "".join(_text(c) for c in value.named_children if c.type == "string_content")
    else:
        token = _text(value)
        features.add("bare" if value.type == "identifier" and word in ("library", "require") else "computed")
    if "character.only" in named:
        features.add("character-only")
    if word == "source":
        features |= {"local", "chdir"} & named
    return features, token


def _r_named_function(function: Any, parent: Any) -> bool:
    """A `function` written as the value of an assignment names a definition; any other one is a lambda."""
    if parent is None or parent.type != "binary_operator":
        return False
    operator = parent.child_by_field_name("operator")
    if operator is None or _text(operator) not in _R_ASSIGNS:
        return False
    side = "lhs" if _text(operator).startswith("->") else "rhs"
    return parent.child_by_field_name(side) == function


def _r_in_lambda(ancestors: list[Any], node: Any) -> bool:
    chain = [*ancestors, node]
    return any(
        chain[i].type == "function_definition" and not _r_named_function(chain[i], chain[i - 1] if i else None)
        for i in range(len(chain))
    )


def _r_quoted(ancestors: list[Any]) -> bool:
    for a in ancestors:
        if a.type == "call":
            callee = _r_function(a)
            if callee is not None and callee.type == "identifier" and _text(callee) in _R_QUOTERS:
                return True
    return False


def _r_callee(callee: Any) -> tuple[str, str, set[str]]:
    """(shape head, callee name, features)."""
    if callee.type == "identifier":
        return "name", _r_name(callee), set()
    if callee.type == "string":
        return "name", "".join(_text(c) for c in callee.named_children if c.type == "string_content"), {"string"}
    if callee.type == "namespace_operator":
        rhs = callee.child_by_field_name("rhs")
        features = {"internal"} if any(c.type == ":::" for c in callee.children) else set()
        return "qualified", _r_name(rhs) if rhs is not None else _text(callee), features
    if callee.type == "extract_operator":
        rhs = callee.child_by_field_name("rhs")
        features = {"slot"} if any(c.type == "@" for c in callee.children) else set()
        return "method", _r_name(rhs) if rhs is not None else _text(callee), features
    return "expression", _text(callee), set()


def _r_pipe_target(node: Any) -> Any:
    """The right-hand operand of a pipe operator, else None."""
    if node is None or node.type != "binary_operator":
        return None
    operator = node.child_by_field_name("operator")
    return node.child_by_field_name("rhs") if operator is not None and _text(operator) in _R_PIPES else None


def r_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "r")
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        if not node.is_named or node.type in ("comment", "string") or _r_quoted(ancestors):
            continue
        line = node.start_point[0] + 1
        multiline = {"multiline"} if node.start_point[0] != node.end_point[0] else set()
        parent = ancestors[-1] if ancestors else None
        if node.type == "call":
            loaded = _r_load_word(node)
            found = _r_import(node, loaded[0]) if loaded else None
            if loaded and found:
                features, token = found
                features |= multiline
                if loaded[1]:
                    features.add("qualified")
                if any(a.type == "function_definition" for a in ancestors):
                    features.add("in-function")
                if any(a.type == "if_statement" for a in ancestors):
                    features.add("in-if")
                if parent is not None and parent.type == "argument":
                    features.add("in-call")
                shapes.append(Shape(_key("import", loaded[0], features), import_shape(token), line, anchor=_span(node)))
                continue
            head, name, features = _r_callee(_r_function(node))
            if _r_pipe_target(parent) == node:
                features.add("piped")
        elif node.type == "binary_operator":
            target = _r_pipe_target(node)
            if target is None or target.type not in ("identifier", "namespace_operator", "extract_operator"):
                continue  # a call on the right is counted where it is written
            kind, name, features = _r_callee(target)
            head = "pipe"
            if kind != "name":
                features.add(kind)
        else:
            continue
        if _r_in_lambda(ancestors, node):
            features.add("in-lambda")
        shapes.append(
            Shape(_key("call", head, features | multiline), shape_family(lines[line - 1], name), line, _span(node))
        )
    return shapes


def _r_called(node: Any, ancestors: list[Any]) -> bool:
    """Is this load-word leaf the thing a call calls, bare or `pkg::`-qualified?"""
    callee, above = node, ancestors
    if above[-1].type == "namespace_operator" and above[-1].child_by_field_name("rhs") == node:
        callee, above = above[-1], above[:-1]
    return bool(above) and above[-1].type == "call" and _r_function(above[-1]) == callee


def _r_reason(word: str, node: Any, ancestors: list[Any]) -> str:
    """Why an R load word heads no import."""
    if _r_quoted(ancestors):
        return "quoted code is data, not run"
    if not _r_called(node, ancestors):
        return f"`{word}` is named, not called"
    at = -2 if ancestors[-1].type == "namespace_operator" else -1
    if _r_import(ancestors[at], word) is None:
        return "no operand: no package or file is named"
    return "UNSEEN"


# ------------------------------------------------------------------------------------------------ groovy

_GV_LOADS = frozenset({"import", "evaluate", "loadScript", "runScript", "load", "apply"})
_GV_STATEMENT_LOADS = frozenset({"load", "apply"})  # Jenkins and Gradle steps: the engine reads them at a line's start
_GV_CONTROL = frozenset(
    {"if", "for", "while", "switch", "catch", "synchronized", "assert", "return", "throw", "super", "this"}
)
_GV_NOT_A_TYPE = frozenset({"new", "return", "throw", "else", "assert"})  # a unit before a block that is no declarator


def _gv_line_tail(source: bytes, node: Any) -> str:
    """The rest of the line a leaf starts, comment stripped."""
    end = source.find(b"\n", node.end_byte)
    tail = source[node.end_byte : len(source) if end < 0 else end].decode("utf-8", "replace")
    return re.split(r"//|/\*", tail, maxsplit=1)[0].strip()


def _gv_leader(source: bytes, node: Any) -> bool:
    """Is this leaf the first thing on its line?"""
    start = source.rfind(b"\n", 0, node.start_byte) + 1
    return not source[start : node.start_byte].strip()


def _gv_import(source: bytes, node: Any) -> tuple[set[str], str]:
    tail = _gv_line_tail(source, node)
    features: set[str] = set()
    if re.match(r"static\b", tail):
        features.add("static")
        tail = tail[6:].strip()
    if re.search(r"\bas\s+\w+\s*;?$", tail):
        features.add("as")
        tail = re.sub(r"\s+as\s+\w+\s*;?$", "", tail)
    tail = tail.rstrip(";").strip()
    if tail.endswith("*"):
        features.add("star")
    return features, tail


def _gv_load_features(source: bytes, node: Any, word: str) -> tuple[set[str], str]:
    tail = _gv_line_tail(source, node)
    features: set[str] = set()
    if "new File" in tail:
        features.add("new-file")
    if word == "apply":
        features.add("from")
        tail = re.sub(r"^\(?\s*from\s*:\s*", "", tail)
    literal = re.search(r"[\"']([^\"']*)[\"']", tail)
    if literal is None:
        features.add("computed")
    return features, literal.group(1) if literal else tail


def _gv_func_name(func: Any) -> str:
    first = func.named_children[0] if func.named_children else None
    return _text(first) if first is not None and first.type == "identifier" else ""


def _gv_class_names(ancestors: list[Any]) -> set[str]:
    """The names of the classes around a node."""
    names = set()
    for a in ancestors:
        if (
            a.type == "command"
            and len(a.named_children) > 1
            and _text(a.named_children[0]) in ("class", "interface", "enum")
        ):
            body = a.named_children[1]
            if body.type == "block" and body.named_children:
                names.add(_text(body.named_children[0]))
    return names


def _gv_opens_body(unit: Any, ancestors: list[Any]) -> bool:
    """Is this unit the head of a method body: `def f() {`, `String f() {`, or a constructor `K() {`?"""
    if not ancestors or ancestors[-1].type != "block" or ancestors[-1].named_children[:1] != [unit]:
        return False
    if len(ancestors) < 2 or ancestors[-2].type != "command":
        return False
    before = [c for c in ancestors[-2].named_children if c.end_byte <= ancestors[-1].start_byte]
    if before:
        return before[-1].type == "unit" and _text(before[-1]) not in _GV_NOT_A_TYPE
    func = next((c for c in unit.named_children if c.type == "func"), None)
    return func is not None and _gv_func_name(func) in _gv_class_names(ancestors)


def _gv_in_closure(ancestors: list[Any]) -> bool:
    for i, a in enumerate(ancestors):
        if a.type != "block":
            continue
        if any(c.type == "operators" and _text(c) == "->" for c in a.named_children):
            return True
        parent = ancestors[i - 1] if i else None
        first = a.named_children[0] if a.named_children else None
        opens_command = parent is not None and parent.type == "command" and parent.named_children[:1] == [a]
        if opens_command and first is not None and first.type == "unit":
            func = next((c for c in first.named_children if c.type == "func"), None)
            if func is None or (
                _gv_func_name(func) not in _GV_CONTROL and not _gv_opens_body(first, [*ancestors[:i], a])
            ):
                return True
    return False


def _gv_call(func: Any, unit: Any, ancestors: list[Any]) -> tuple[str, str, set[str]] | None:
    """(head, callee name, features) of a `func` node, or None for a keyword or a declaration."""
    name = _gv_func_name(func)
    if not name or name in _GV_CONTROL:
        return None
    parts = unit.named_children if unit is not None and unit.type == "unit" else [func]
    receivers = [p for p in parts[: parts.index(func)] if p.type == "identifier"]
    features: set[str] = set()
    if unit is not None and _gv_opens_body(unit, ancestors[:-1]):
        return None
    before = unit.parent.named_children if unit is not None and unit.parent is not None else []
    index = before.index(unit) if unit in before else 0
    if index and before[index - 1].type == "unit" and _text(before[index - 1]) == "new":
        return "constructor", name, features
    if not receivers:
        if any(p.type == "func" for p in parts[: parts.index(func)]):
            return "method", name, {"chained"}
        return "name", name, features
    if any(p.type == "func" for p in parts[: parts.index(func)]):
        features.add("chained")
    first = _text(receivers[0])
    if first in ("this", "super"):
        features.add(first)
    elif len(receivers) > 1:
        features.add("dotted")
    return "method", name, features


def groovy_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "groovy")
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        multiline = {"multiline"} if node.start_point[0] != node.end_point[0] else set()
        if node.type == "identifier" and _text(node) in _GV_LOADS and ancestors:
            word = _text(node)
            if not _gv_loads(source, node, ancestors, word):
                continue
            features, token = _gv_import(source, node) if word == "import" else _gv_load_features(source, node, word)
            end = source.find(b"\n", node.end_byte)
            anchor = (node.start_byte, len(source) if end < 0 else end)
            shapes.append(Shape(_key("import", word, features), import_shape(token), line, anchor=anchor))
        elif node.type == "func" and ancestors:
            if _gv_func_name(node) in _GV_LOADS and _gv_loads(
                source, node.named_children[0], [*ancestors, node], _gv_func_name(node)
            ):
                continue  # a load call is an import shape, counted above
            unit = ancestors[-1] if ancestors[-1].type == "unit" else None
            found = _gv_call(node, unit, ancestors)
            if found is None:
                continue
            head, name, features = found
            if _gv_in_closure(ancestors):
                features.add("in-closure")
            shapes.append(
                Shape(_key("call", head, features | multiline), shape_family(lines[line - 1], name), line, _span(node))
            )
    return shapes


def _gv_loads(source: bytes, node: Any, ancestors: list[Any], word: str) -> bool:
    """Does this identifier head an import or a script load?"""
    if word == "import":
        return _gv_leader(source, node) and ancestors[-1].type == "unit" and len(ancestors[-1].named_children) == 1
    callee_of_func = ancestors[-1].type == "func" and ancestors[-1].named_children[0] == node
    head_of_command = ancestors[-1].type == "unit" and ancestors[-1].named_children[0] == node
    if word in _GV_STATEMENT_LOADS:
        return (callee_of_func or head_of_command) and _gv_leader(source, node) and _gv_literal_after(source, node)
    return callee_of_func and "new File" in _gv_line_tail(source, node)


def _gv_literal_after(source: bytes, node: Any) -> bool:
    return bool(re.match(r"\(?\s*(?:from\s*:\s*)?(?:(?:project\.)?file\s*\(\s*)?[\"']", _gv_line_tail(source, node)))


def _gv_reason(word: str, node: Any, ancestors: list[Any]) -> str:
    """Why a Groovy load word heads no import, or UNSEEN."""
    if _gv_loads(ancestors[0].text, node, ancestors, word):
        return "UNSEEN"
    if ancestors[-1].type == "ERROR":
        return "the grammar could not parse the statement"
    if word == "import":
        return "`import` is a name, not a statement"
    if word in _GV_STATEMENT_LOADS:
        return f"`{word}` loads a file only as a statement with a literal path"
    return "no `new File(...)` given: no script file is named"


# ------------------------------------------------------------------------------------------------ crystal

_CR_MIXINS = frozenset({"include", "extend"})
_CR_LOADS = frozenset({"require"}) | _CR_MIXINS
# words the grammar parses as a call but that declare something or are language forms: no call edge.
# A macro's body is counted: the engine draws its calls from the macro.
_CR_DECLARERS = frozenset(
    {
        "macro", "private", "protected", "getter", "setter", "property", "class_getter", "class_setter",
        "class_property", "record", "lib", "fun", "annotation", "raise", "typeof", "sizeof", "instance_sizeof",
        "pointerof", "previous_def", "super", "forward_missing_to", "delegate",
    }
)  # fmt: skip


def _cr_path(node: Any) -> str | None:
    """The literal path a `require` names: a plain string, no interpolation."""
    string = next((c for c in node.named_children if c.type == "string"), None)
    if string is None or any(c.type == "interpolation" for c in string.named_children):
        return None
    return _text(string)[1:-1]


def _cr_mixin(node: Any) -> tuple[set[str], str] | None:
    """(features, module name) of an `include X` / `extend X` call with no receiver, or None."""
    callee = node.child_by_field_name("method")
    arguments = node.child_by_field_name("arguments")
    if (
        node.child_by_field_name("receiver") is not None
        or callee is None
        or _text(callee) not in _CR_MIXINS
        or arguments is None
        or not arguments.named_children
    ):
        return None
    target = arguments.named_children[0]
    if target.type not in ("constant", "generic_instance_type"):
        return None
    features = {"generic"} if target.type == "generic_instance_type" else set()
    name = _text(target.named_children[0]) if features else _text(target)
    if "::" in name:
        features.add("scoped")
    return features, name


def _cr_head(node: Any) -> tuple[str, set[str]]:
    receiver = node.child_by_field_name("receiver")
    name = _text(node.child_by_field_name("method"))
    if receiver is None:
        return "name", set()
    if receiver.type == "self":
        return "self", set()
    if receiver.type == "constant":
        return ("new" if name == "new" else "constant"), ({"scoped"} if "::" in _text(receiver) else set())
    if receiver.type == "call":
        return "chained", set()
    if receiver.type in ("instance_var", "class_var"):
        return "ivar", set()
    return "method", set()


def crystal_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "crystal")
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "require" and node.child_count > 1:
            path = _cr_path(node)
            if path is None:
                continue
            features = {"relative"} if path.startswith(("./", "../")) else set()
            if "*" in path:
                features.add("star")
            shapes.append(Shape(_key("import", "require", features), import_shape(path), line, anchor=_span(node)))
        elif node.type == "call":
            method = node.child_by_field_name("method")
            if method is None:
                continue
            mixin = _cr_mixin(node)
            if mixin is not None:
                features, name = mixin
                key = _key("import", _text(method), features)
                shapes.append(Shape(key, import_shape(name), line, anchor=_span(node)))
                continue
            name = _text(method)
            if name in _CR_DECLARERS or name in _CR_MIXINS or not (name[:1].isalpha() or name[:1] == "_"):
                continue
            head, features = _cr_head(node)
            if any(a.type in ("block", "proc") for a in ancestors):
                features.add("in-block")
            if any(a.type == "param" for a in ancestors):
                features.add("in-default")
            if node.start_point[0] != node.end_point[0]:
                features.add("multiline")
            if node.child_by_field_name("arguments") is None:
                features.add("no-parens")
            shapes.append(Shape(_key("call", head, features), shape_family(lines[line - 1], name), line, _span(node)))
    return shapes


def _cr_loads(node: Any, ancestors: list[Any]) -> bool:
    """Does this head token start an import the extractor counts?"""
    parent = ancestors[-1]
    if parent.type == "require":
        return _cr_path(parent) is not None
    return parent.type == "call" and _cr_mixin(parent) is not None and parent.child_by_field_name("method") == node


def _cr_reason(word: str, node: Any, ancestors: list[Any]) -> str:
    """Why a Crystal load word heads no import, or UNSEEN."""
    parent = ancestors[-1]
    if _cr_loads(node, ancestors):
        return "UNSEEN"
    if parent.type == "require":
        return "the path is not a plain string: no file is named"
    if parent.type != "call" or parent.child_by_field_name("method") != node:
        return f"`{word}` is a name here, not a statement"
    if parent.child_by_field_name("receiver") is not None:
        return f"`{word}` is a method of another object, not a mixin"
    return "the operand is no module name: nothing is mixed in"


# ------------------------------------------------------------------------------------------------ matlab

_MAT_LOADS = frozenset({"import"})  # `addpath`, `run` and `load` are calls: the engine reads only the `import` command


def _mat_import(node: Any, ancestors: list[Any]) -> tuple[set[str], str] | None:
    """(features, first token) of an `import` command, or None when it is another command or names nothing."""
    name = next((c for c in node.named_children if c.type == "command_name"), None)
    args = [_text(c) for c in node.named_children if c.type == "command_argument"]
    if name is None or _text(name) not in _MAT_LOADS or not args:
        return None
    features: set[str] = set()
    if len(args) > 1:
        features.add("multi")
    if any(a.endswith(".*") for a in args):
        features.add("star")
    if any(a.type == "function_definition" for a in ancestors):
        features.add("in-function")
    return features, args[0].removesuffix(".*")


def _mat_call(node: Any, ancestors: list[Any]) -> tuple[str, str, set[str]] | None:
    """(head, callee name, features) of a `function_call`, or None for an index or a callee that is no name."""
    if any(c.type == "{" for c in node.children):
        return None  # `v{i}` is a cell index (C3)
    first = node.named_children[0] if node.named_children else None
    if first is None or first.type != "identifier":
        return None  # `c{1}(3)` and `s.(f)(3)`: the callee is an expression
    features: set[str] = set()
    parent = ancestors[-1] if ancestors else None
    second = node.named_children[1] if len(node.named_children) > 1 else None
    if second is not None and second.type == "superclass":
        return "superclass", _text(second), features  # `obj@Base(x)` calls the superclass constructor
    head = "name"
    if parent is not None and parent.type == "field_expression":
        before = parent.named_children[: parent.named_children.index(node)]
        if before:
            head = "method"
            if before[0].type == "function_call":
                features.add("chained")
            elif len(before) > 1:
                features.add("dotted")
    if any(a.type == "lambda" for a in ancestors):
        features.add("in-lambda")
    return head, _text(first), features


def matlab_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "matlab")
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "command":
            found = _mat_import(node, ancestors)
            if found is not None:
                shapes.append(
                    Shape(_key("import", "import", found[0]), import_shape(found[1]), line, anchor=_span(node))
                )
        elif node.type == "function_call":
            call = _mat_call(node, ancestors)
            if call is None:
                continue
            head, name, features = call
            if node.start_point[0] != node.end_point[0]:
                features.add("multiline")
            shapes.append(Shape(_key("call", head, features), shape_family(lines[line - 1], name), line, _span(node)))
    return shapes


def _mat_reason(node: Any, ancestors: list[Any]) -> str:
    """Why a MATLAB `import` command heads no import, or UNSEEN."""
    command = ancestors[-1]
    if _mat_import(command, ancestors[:-1]) is not None:
        return "UNSEEN"
    return "no operand: no class or package is named"


# ------------------------------------------------------------------------------------------------ ada

_ADA_LOADS = frozenset({"with"})  # `use` opens a package already named by a `with`: the engine reads only `with`
_ADA_CALLS = frozenset({"procedure_call_statement", "function_call"})


def _ada_names(node: Any) -> list[Any]:
    """The unit names of a `with` clause: identifiers and dotted names, no punctuation."""
    return [c for c in node.named_children if c.type in ("identifier", "selected_component")]


def _ada_callee(node: Any) -> Any | None:
    """The name a call is made on, or None when the callee is no plain or dotted name."""
    first = node.named_children[0] if node.named_children else None
    return first if first is not None and first.type in ("identifier", "selected_component") else None


_ADA_DECLARES = ("object_declaration", "number_declaration", "parameter_specification", "component_declaration")
_ADA_SUBPROGRAMS = ("procedure_specification", "function_specification")


def _ada_project_names(source: bytes) -> ProjectNames:
    """The objects, parameters and components an Ada file declares, and its subprograms and types (whose names are
    called: a conversion is a call to the name written, contract C3)."""
    root, _ = _parse(source, "ada")
    data: set[str] = set()
    calls: set[str] = set()
    for node, _ancestors in _walk(root):
        names = [c for c in node.named_children if c.type == "identifier"]
        if node.type in _ADA_DECLARES:
            for child in node.children:  # the names before the colon
                if child.type == ":":
                    break
                if child.type == "identifier":
                    data.add(_text(child).lower())
        elif node.type in _ADA_SUBPROGRAMS and node.named_children:
            calls.add(_text(node.named_children[0]).rsplit(".", 1)[-1].lower())
        elif node.type in ("full_type_declaration", "subtype_declaration", "private_type_declaration") and names:
            calls.add(_text(names[0]).lower())
        elif node.type == "generic_instantiation" and node.named_children:
            calls.add(_text(node.named_children[0]).rsplit(".", 1)[-1].lower())
    return ProjectNames(frozenset(calls), frozenset(data))


def ada_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "ada")
    lines = source.decode("utf-8", "replace").split("\n")
    own = _ada_project_names(source)
    shapes: list[Shape] = []
    for node, _ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type == "with_clause":
            names = _ada_names(node)
            if not names:
                continue
            features = {c.type for c in node.children if not c.is_named} & {"limited", "private"}
            if len(names) > 1:
                features.add("multi")
            if names[0].type == "selected_component":
                features.add("dotted")
            shapes.append(
                Shape(_key("import", "with", features), import_shape(_text(names[0])), line, anchor=_span(node))
            )
        elif node.type in _ADA_CALLS:
            callee = _ada_callee(node)
            if callee is None:
                continue
            features = set()
            if node.type == "procedure_call_statement":
                features.add("statement")
                if not any(c.type == "actual_parameter_part" for c in node.named_children):
                    features.add("no-parens")
            if node.start_point[0] != node.end_point[0]:
                features.add("multiline")
            if callee.type == "selected_component":
                head, name = "qualified", _text(callee.named_children[-1])
            else:
                head, name = "name", _text(callee)
            if node.type != "procedure_call_statement":
                low = name.lower()
                if (head == "name" and low in own.data - own.calls) or _is_project_data(low):
                    continue  # `Table (I)`: an element, spelled like a function call
            shapes.append(Shape(_key("call", head, features), shape_family(lines[line - 1], name), line, _span(node)))
    return shapes


def _ada_reason(word: str, node: Any, ancestors: list[Any]) -> str:
    """Why an Ada `with` heads no import, or UNSEEN."""
    parent = ancestors[-1]
    if parent.type == "with_clause":
        return "UNSEEN" if _ada_names(parent) else "no unit is named"
    if parent.type == "aspect_specification":
        return "an aspect specification: no unit is loaded"
    if parent.type == "record_extension_part":
        return "a type extension: no unit is loaded"
    return "a generic formal or other `with` form: no unit is loaded"


# ------------------------------------------------------------------------------------------------ hcl

_HCL_LOADS = frozenset({"module"})  # the only import: a top-level `module` block's `source` (calls are unsupported)


def _hcl_module_source(block: Any) -> tuple[Any | None, set[str]]:
    """(the `source` attribute of a module block, the features of how it is placed), or (None, {})."""
    body = next((c for c in block.named_children if c.type == "body"), None)
    if body is None:
        return None, set()
    features: set[str] = set()
    for attr in body.named_children:
        if attr.type != "attribute":
            features.add("after-block")
            continue
        if _text(attr.named_children[0]) == "source":
            return attr, features
        value = attr.named_children[-1]
        features.add("after-nested" if any(n.type == "object" for n, _a in _walk(value)) else "after-attrs")
    return None, set()


def _hcl_literal(attr: Any) -> tuple[str | None, bool]:
    """(the literal text of a `source` value or None, whether it holds an interpolation or is a heredoc)."""
    holes = False
    parts: list[str] = []
    for node, _ancestors in _walk(attr.named_children[-1]):
        if node.type in ("template_interpolation", "template_directive", "heredoc_template"):
            holes = True
        elif node.type == "template_literal":
            parts.append(_text(node))
    return ("".join(parts) if parts else None), holes


def _hcl_kind(token: str) -> str:
    """How a module source is spelled: the engine draws edges only for the path forms."""
    if token in (".", ".."):
        return "dot"
    if token.startswith("./"):
        return "local"
    if token.startswith("../"):
        return "parent"
    if token.startswith(("git::", "git@", "hg::")):
        return "git"
    if token.startswith(("github.com/", "bitbucket.org/")):
        return "host"
    if token.startswith(("http://", "https://")) or "::" in token:
        return "url"
    return "registry"


def hcl_shapes(source: bytes) -> list[Shape]:
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "hcl")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        if node.type != "block" or len(ancestors) != 2 or ancestors[0].type != "config_file":
            continue  # a module call is a top-level block
        if not node.named_children or _text(node.named_children[0]) != "module":
            continue
        attr, features = _hcl_module_source(node)
        if attr is None:
            continue
        token, holes = _hcl_literal(attr)
        if holes:
            features.add("interpolated")
        if token is None:
            continue
        if not holes:
            features.add(_hcl_kind(token))
        shapes.append(
            Shape(_key("import", "module", features), import_shape(token), attr.start_point[0] + 1, anchor=_span(node))
        )
    return shapes


def _hcl_reason(node: Any, ancestors: list[Any]) -> str:
    """Why an HCL `module` word heads no import, or UNSEEN."""
    parent = ancestors[-1]
    if len(ancestors) != 3:
        return "a module block nested in another block: no module is called"
    body = next((c for c in parent.named_children if c.type == "body"), None)
    if body is None or not any(
        a.type == "attribute" and _text(a.named_children[0]) == "source" for a in body.named_children
    ):
        return "a module block with no `source`: nothing is named"
    return "UNSEEN"


# ------------------------------------------------------------------------------------------------ makefile

_MAKE_LOADS = frozenset({"include", "-include", "sinclude"})
# GNU make's own names carry no suffix: an entry with no leading dot is a whole file name (`named_by`)
_MAKE_SUFFIXES = (".mk", ".mak", ".make", "Makefile", "makefile", "GNUmakefile", "Kbuild", "Makeconf", "Makevars")
_MAKE_CALL = re.compile(rb"(\$+)[({]call(?:[ \t]|\\\r?\n)+")
_MAKE_CALL_PLACES = {  # the innermost construct around a `call` -> where it sits
    "recipe_line": "in-recipe",
    "variable_assignment": "in-variable",
    "shell_assignment": "in-variable",
    "define_directive": "in-define",
    "prerequisites": "in-prerequisite",
    "targets": "in-target",
    "ifeq_directive": "in-condition",
    "ifneq_directive": "in-condition",
}


def _make_directive(node: Any) -> bool:
    """Whether blank space follows the keyword. The grammar also reads the rule `include:` as a directive."""
    keyword = node.children[0]
    return node.text[keyword.end_byte - node.start_byte :][:1] in (b" ", b"\t", b"\\")


def _make_import(node: Any, ancestors: list[Any]) -> Shape | None:
    """An `include` / `-include` / `sinclude` line. One shape per directive, spelled by its first path."""
    paths = next((c for c in node.named_children if c.type == "list"), None)
    if paths is None or not paths.named_children or not _make_directive(node):
        return None
    from import_graph_accuracy import import_shape

    first = paths.named_children[0]
    token = _text(first)
    word = _text(node.children[0])
    features: set[str] = set()
    if word != "include":
        features.add("sinclude" if word == "sinclude" else "optional")
    if len(paths.named_children) > 1:
        features.add("multiple")
    if "$(" in token or "${" in token:
        features.add("variable")
    if "*" in token or "?" in token:
        features.add("wildcard")
    elif "." not in token.rsplit("/", 1)[-1] and first.type == "word":
        features.add("no-extension")
    if b"\\\n" in node.text or b"\\\r\n" in node.text:
        features.add("continuation")
    if node.start_point[1] > 0:
        features.add("indented")
    if any(a.type == "conditional" for a in ancestors):
        features.add("in-conditional")
    return Shape(_key("import", "include", features), import_shape(token), node.start_point[0] + 1, anchor=_span(node))


def _make_calls(source: bytes, root: Any) -> list[Shape]:
    """Every `$(call f,...)`. Found in the text, because the grammar keeps a `define` body as raw text and reads
    `${call f,x}` as a variable; the tree then says where each one sits, and drops the ones a comment holds."""
    from call_graph_resolution import shape_family

    shapes: list[Shape] = []
    lines = source.decode("utf-8", "replace").split("\n")
    for match in _MAKE_CALL.finditer(source):
        dollars = len(match.group(1))
        if dollars % 2 == 0:  # `$$(call ...)` is a literal dollar: make calls nothing
            continue
        start = match.start() + dollars - 1
        node = root.descendant_for_byte_range(start, start + 1)
        features: set[str] = set()
        place = ""
        comment = False
        while node is not None:
            comment = comment or node.type == "comment"
            place = place or _MAKE_CALL_PLACES.get(node.type, "")
            if node.type == "function_call" and node.start_byte < start and len(node.children) > 1:
                features.add("in-eval" if any(c.type == "eval" for c in node.children) else "nested")
            node = node.parent
        if comment:
            continue
        if place:
            features.add(place)
        if source[start + 1 : start + 2] == b"{":
            features.add("braces")
        if b"\n" in match.group():
            features.add("continuation")
        written = re.match(rb"[^,(){}$\s]*", source[match.end() :]).group()  # type: ignore[union-attr]
        line = source.count(b"\n", 0, start) + 1
        if source[match.end() + len(written) :].startswith(b"$"):
            family = "dynamic-call"
            features.add("computed-name")
        elif written:
            name = written.decode("utf-8", "replace")
            family = shape_family(lines[line - 1], name)
            if "." in name:
                features.add("dotted-name")
            elif not re.fullmatch(r"[\w-]+", name):
                features.add("punctuated-name")
        else:
            continue
        shapes.append(Shape(_key("call", "call", features), family, line, (start, match.end() + len(written))))
    return shapes


def makefile_shapes(source: bytes) -> list[Shape]:
    root, _ = _parse(source, "make")
    shapes = [
        shape
        for node, ancestors in _walk(root)
        if node.type == "include_directive" and (shape := _make_import(node, ancestors)) is not None
    ]
    return sorted([*shapes, *_make_calls(source, root)], key=lambda s: (s.line, s.span or s.anchor or (0, 0)))


def _make_reason(node: Any, ancestors: list[Any]) -> str:
    """Why a Makefile `include` word heads no import, or UNSEEN."""
    root = ancestors[0]
    if node.type == "word" or root.text[node.end_byte - root.start_byte :][:1] == b":":
        return "a name here: no file is included"
    if not any(c.type == "list" for c in ancestors[-1].named_children):
        return "no operand: no file is named"
    return "UNSEEN"


# ------------------------------------------------------------------------------------------------ html

_HTML_LOADS = {"script": "src", "link": "href"}  # tag -> the attribute that names a file
_HTML_SUFFIXES = (".html", ".htm", ".xhtml", ".cshtml", ".vue", ".svelte", ".astro", ".ejs")


def _html_start_tag(node: Any, ancestors: list[Any]) -> bool:
    """Whether a `tag_name` leaf opens a tag (an end tag names nothing)."""
    return node.type == "tag_name" and ancestors[-1].type not in ("end_tag", "erroneous_end_tag")


def _html_attributes(tag: Any) -> dict[str, tuple[str, str]]:
    """lower-cased attribute name -> (its value, how the value is quoted), the first spelling winning."""
    found: dict[str, tuple[str, str]] = {}
    for attr in tag.named_children:
        if attr.type != "attribute":
            continue
        name = _text(attr.named_children[0]).lower()
        value, quoting = "", ""
        if len(attr.named_children) > 1:
            node = attr.named_children[-1]
            value, quoting = _text(node), "unquoted"
            if node.type == "quoted_attribute_value":
                quoting = "single-quoted" if value.startswith("'") else ""
                value = value[1:-1]
        found.setdefault(name, (value, quoting))
    return found


def _html_kind(url: str) -> str:
    """How a URL is spelled: the engine draws edges only for the forms that name a file of the repo."""
    url = url.strip()
    if any(mark in url for mark in ("{{", "{%", "<%", "<?", "${")) or url.startswith("@"):
        return "template"
    if url.startswith("//"):
        return "protocol-relative"
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", url):
        return "scheme"
    if url.startswith("#"):
        return "fragment-only"
    if url.startswith("~/"):
        return "app-rooted"
    if url.startswith("/"):
        return "rooted"
    if url.split("#")[0].split("?")[0].endswith("/"):
        return "directory"
    if url.startswith("./"):
        return "dot"
    if url.startswith("../"):
        return "parent"
    return "relative"


def html_shapes(source: bytes) -> list[Shape]:
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "html")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        if node.child_count or not ancestors or not _html_start_tag(node, ancestors):
            continue
        head = _text(node).lower()
        if head not in _HTML_LOADS:
            continue
        tag = ancestors[-1]
        attributes = _html_attributes(tag)
        url, quoting = attributes.get(_HTML_LOADS[head], ("", ""))
        if not url.strip():
            continue
        kind = _html_kind(url)
        features = {kind}
        if quoting:
            features.add(quoting)
        if kind in ("relative", "dot", "parent", "rooted", "app-rooted"):
            if "?" in url or "#" in url:
                features.add("query")
            if "%" in url:
                features.add("escaped")
            if "\\" in url:
                features.add("backslash")
        if _text(node) != head:
            features.add("uppercase")
        if head == "link" and attributes.get("rel", ("", ""))[0].strip().lower() != "stylesheet":
            features.add("other-rel")
        if tag.start_point[0] != tag.end_point[0]:
            features.add("multiline")
        shapes.append(
            Shape(_key("import", head, features), import_shape(url), tag.start_point[0] + 1, anchor=_span(tag))
        )
    return shapes


def _html_reason(word: str, ancestors: list[Any]) -> str:
    """Why an HTML `script` / `link` start tag names no file, or UNSEEN."""
    url, _ = _html_attributes(ancestors[-1]).get(_HTML_LOADS[word], ("", ""))
    if url.strip():
        return "UNSEEN"
    if word == "script":
        return "a script with no `src`: inline code"
    return "a link with no `href`: nothing is named"


# ------------------------------------------------------------------------------------------------ css

_CSS_LOADS = frozenset({"@import", "@use", "@forward"})
_CSS_STATEMENTS = ("import_statement", "use_statement", "forward_statement", "postcss_statement")
# read with the SCSS grammar, which also reads plain CSS and Less loads; it cannot read the indented `.sass` syntax
_CSS_SUFFIXES = (".css", ".scss", ".less", ".pcss")


# Sass `with (...)` configuration: the scss grammar turns the whole `@use` / `@forward` statement into an ERROR, so it
# is blanked (same length, newlines kept) before the parse. One level of nested parentheses (a map value).
_CSS_WITH = re.compile(rb"(?<![\w-])with\s*\([^()]*(?:\([^()]*\)[^()]*)*\)")


def _css_source(source: bytes) -> bytes:
    return _CSS_WITH.sub(lambda m: re.sub(rb"[^\n]", b" ", m.group()), source)


def _css_targets(statement: Any) -> list[tuple[str, Any, bool]]:
    """(target, its node, whether it is a `url()`) for each file the statement names, in source order."""
    found: list[tuple[str, Any, bool]] = []
    stack = list(reversed(statement.children))
    while stack:
        node = stack.pop()
        url = node.type == "call_expression" and _text(node).lower().startswith("url(")
        if not url and node.type != "string_value":
            stack.extend(reversed(node.children))
            continue
        if found:  # a further target only directly after a comma: anything else is a condition or `with` value
            between = statement.text[
                found[-1][1].end_byte - statement.start_byte : node.start_byte - statement.start_byte
            ]
            if between.strip() != b",":
                break
        text = _text(node)[4:-1].strip() if url else _text(node)
        if text[:1] in ("'", '"'):
            text = text[1:-1]
        found.append((text, node, url))
    return found


def _css_kind(target: str) -> str:
    """How a load target is spelled."""
    if "#{" in target or "@{" in target:
        return "interpolated"
    if target.startswith("sass:"):
        return "builtin"
    if target.startswith("//") or re.match(r"[A-Za-z][A-Za-z0-9+.-]+:", target):
        return "external"
    if target.startswith(("~", "@")):
        return "package"
    if target.startswith("/"):
        return "rooted"
    if target.startswith(("./", "../")):
        return "dot"
    return "path" if "/" in target else "bare"


def css_shapes(source: bytes) -> list[Shape]:
    from import_graph_accuracy import import_shape

    root, _ = _parse(_css_source(source), "scss")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        if node.type not in _CSS_STATEMENTS or not node.children:
            continue
        keyword = _text(node.children[0])
        head = keyword.lower()
        if head not in _CSS_LOADS:
            continue
        targets = _css_targets(node)
        if not targets:
            continue
        shared: set[str] = set()
        if keyword != head:
            shared.add("uppercase")
        if any(a.type == "block" for a in ancestors):
            shared.add("nested")
        if len(targets) > 1:
            shared.add("list")
        if node.text[len(keyword) : targets[0][1].start_byte - node.start_byte].strip().startswith(b"("):
            shared.add("options")
        tail = source[targets[-1][1].end_byte : node.end_byte].decode("utf-8", "replace").split("(")[0]
        rest = tail.strip(" \t\r\n;")
        if rest and head == "@import":
            shared.add("conditions")
        elif rest:
            shared.update(w for w in ("as", "with", "show", "hide") if re.search(rf"(?<![\w-]){w}(?![\w-])", rest))
        target, _node, url = targets[0]  # one shape per statement (one keyword): a list keys by its first
        kind = _css_kind(target)
        features = shared | {kind}
        if url:
            features.add("url")
        if kind in ("dot", "path", "bare", "rooted"):
            if posixpath.splitext(target.split("?")[0])[1].lower() in (*_CSS_SUFFIXES, ".sass"):
                features.add("ext")
            if posixpath.basename(target).startswith("_"):
                features.add("partial")
        shapes.append(
            Shape(_key("import", head, features), import_shape(target), node.start_point[0] + 1, anchor=_span(node))
        )
    return shapes


def _css_reason(ancestors: list[Any]) -> str:
    """Why a stylesheet load keyword heads no import, or UNSEEN."""
    statement = ancestors[-1]
    if statement.type == "ERROR":
        return "the grammar did not parse the statement: no target is named"
    if statement.type in _CSS_STATEMENTS and not _css_targets(statement):
        return "a load rule with no string or `url()`: nothing is named"
    return "UNSEEN"


# ------------------------------------------------------------------------------------------------ cobol
# Read from the source, not tree-sitter: the grammar turns `EXEC SQL INCLUDE` into an ERROR and loses what follows.

_COB_LOADS = frozenset({"copy", "include", "-inc"})  # `COPY`, `EXEC SQL INCLUDE`, `++INCLUDE` and `-INC`
# #10726: the library-manager directives, and what may stand before each on its line: CA Panvalet's `++INCLUDE` in
# column 1 or the code area, CA Librarian's `-INC` never with the `-` in column 7 (a continuation line)
_COB_DIRECTIVES = {"++INCLUDE": "panvalet", "-INC": "librarian"}
_COB_BEFORE_DIRECTIVE = {
    "++INCLUDE": re.compile(rb"(?:.{6}[ \t])?[ \t]*"),
    "-INC": re.compile(rb"(?:.{6} [ \t]*|.{0,6}\t[ \t]*)?"),
}
# written left of column 8, where fixed format otherwise reads a sequence number
_COB_LEFT_DIRECTIVE = re.compile(rb"(?i)(?:[ \t]*\+\+include|-inc)(?=\s)")


def _cob_directive(source: bytes, start: int, word: str) -> bool:
    """Whether the upper-cased `word` at byte `start` stands where a library-manager directive does."""
    if word not in _COB_DIRECTIVES:
        return False
    begin = source.rfind(b"\n", 0, start) + 1
    return _COB_BEFORE_DIRECTIVE[word].fullmatch(source[begin:start]) is not None


_COB_NOT_A_PARAGRAPH = frozenset({"UNTIL", "VARYING", "WITH", "TEST", "FOREVER"})  # what opens an inline PERFORM
# a statement in the sequence area is only free format
_COB_FREE = re.compile(
    rb"(?im)^(?:[ \t]*>>SOURCE\s+(?:FORMAT\s+)?(?:IS\s+)?FREE"
    rb"|[ \t]{0,5}(?:IDENTIFICATION|PROCEDURE|DATA|ENVIRONMENT|PROGRAM-ID|WORKING-STORAGE|COPY|CALL|PERFORM|MOVE|EXEC)\b)"
)
_COB_TOKEN = re.compile(
    rb"""(?P<lit>"(?:[^"]|"")*(?:"|$)|'(?:[^']|'')*(?:'|$))|(?P<comment>\*>)|(?P<pseudo>==)"""
    rb"""|(?P<dot>\.(?=\s|$))|(?P<punct>[():])|(?P<word>(?:[^\s"'():.,;=*]|\*(?!>)|=(?!=)|[.,;](?!\s|$))+)"""
)


class _CobTok(NamedTuple):
    kind: str  # word | lit | dot | punct
    text: str
    start: int
    end: int


def _cob_tokens(source: bytes) -> list[_CobTok]:
    """The code tokens of a fixed, variable or free format source: no sequence or identification area, no comment
    line, no `*>` comment and no pseudo-text; a continued word or literal is one token."""
    free = _COB_FREE.search(source) is not None
    tokens: list[_CobTok] = []
    open_quote = b""  # the quote of a literal the line before left open
    pseudo = False
    offset = 0
    for line in source.splitlines(keepends=True):
        base, offset = offset, offset + len(line)
        body = line.rstrip(b"\r\n")
        first, last, indicator = 0, len(body), b" "
        if not free and not _COB_LEFT_DIRECTIVE.match(body):
            tab = body[:7].find(b"\t")
            if tab >= 0:
                first = tab + 1
            else:
                first, last, indicator = 7, min(len(body), 72), body[6:7] or b" "
        if indicator in (b"*", b"/", b"D", b"d", b"$") or body[first:last].lstrip().startswith((b"*>", b">>")):
            continue
        code = body[first:last]
        continued = indicator == b"-"
        if continued:
            skip = len(code) - len(code.lstrip())
            if open_quote and code[skip : skip + 1] == open_quote and tokens and tokens[-1].kind == "lit":
                skip += 1
                rest = code.find(open_quote, skip)
                close = len(code) if rest < 0 else rest + 1
                before = tokens[-1]
                tokens[-1] = before._replace(
                    text=before.text + code[skip:close].decode("utf-8", "replace"), end=base + first + close
                )
                open_quote = open_quote if rest < 0 else b""
                code = b" " * close + code[close:]
                continued = False
        for match in _COB_TOKEN.finditer(code):
            kind, raw = match.lastgroup or "word", match.group()
            if kind == "comment":
                break
            if kind == "pseudo":
                pseudo = not pseudo
                continue
            if kind == "lit" and (len(raw) < 2 or raw[-1:] != raw[:1]):
                open_quote = raw[:1]
            if pseudo:
                continue
            text = raw.decode("utf-8", "replace")
            start, end = base + first + match.start(), base + first + match.end()
            if continued and kind == "word" and tokens and tokens[-1].kind == "word":
                tokens[-1] = tokens[-1]._replace(text=tokens[-1].text + text, end=end)
            else:
                tokens.append(_CobTok(kind, text, start, end))
            continued = False
    return tokens


def _cob_word(tokens: list[_CobTok], i: int) -> str:
    """The upper-cased word at `i`, or "" for anything else."""
    return tokens[i].text.upper() if 0 <= i < len(tokens) and tokens[i].kind == "word" else ""


def _cob_name(tokens: list[_CobTok], i: int) -> tuple[str, set[str]] | None:
    """(the name at `i`, how it is written) when a word or a literal is there."""
    if not 0 <= i < len(tokens) or tokens[i].kind not in ("word", "lit"):
        return None
    if tokens[i].kind == "lit":
        return tokens[i].text[1:].rstrip("\"'"), {"literal"}
    return tokens[i].text, set()


def _cob_qualified(tokens: list[_CobTok], i: int) -> set[str]:
    return {"qualified"} if _cob_word(tokens, i + 1) in ("OF", "IN") else set()


def _cob_call_features(tokens: list[_CobTok], i: int) -> set[str]:
    """USING and the exception phrase of the CALL whose operand is at `i`."""
    features: set[str] = set()
    for j in range(i + 1, len(tokens)):
        word = _cob_word(tokens, j)
        if tokens[j].kind == "dot" or word in ("CALL", "END-CALL", "PERFORM", "MOVE", "IF", "DISPLAY", "GOBACK"):
            break
        if word == "USING":
            features.add("using")
        if word in ("EXCEPTION", "OVERFLOW"):
            features.add("on-exception")
    return features


def _cob_perform(tokens: list[_CobTok], i: int) -> set[str] | None:
    """The phrases of the out-of-line PERFORM at `i`, or None when it is inline and names no paragraph."""
    name = _cob_word(tokens, i + 1)
    if (
        not name
        or name in _COB_NOT_A_PARAGRAPH
        or _cob_word(tokens, i + 2) == "TIMES"
        or _cob_word(tokens, i - 1) == "EXIT"
    ):
        return None
    features = _cob_qualified(tokens, i + 1)
    j = i + (4 if features else 2)
    if _cob_word(tokens, j) in ("THRU", "THROUGH"):
        features.add("thru")
        j += 4 if _cob_qualified(tokens, j + 1) else 2
    if _cob_word(tokens, j) == "WITH":
        j += 1
    if _cob_word(tokens, j) == "TEST":
        j += 2
    if _cob_word(tokens, j) in ("UNTIL", "VARYING"):
        features.add(_cob_word(tokens, j).lower())
    elif _cob_word(tokens, j + 1) == "TIMES":
        features.add("times")
    return features


def _cob_go(tokens: list[_CobTok], i: int) -> tuple[str, set[str]] | None:
    """(the first target, features) of the GO TO at `i`; `TO` is optional."""
    at = i + 2 if _cob_word(tokens, i + 1) == "TO" else i + 1
    target = _cob_word(tokens, at)
    if not target:
        return None
    features = _cob_qualified(tokens, at)
    if at == i + 1:
        features.add("without-to")
    for j in range(at, len(tokens)):
        if tokens[j].kind == "dot":
            break
        if _cob_word(tokens, j) == "DEPENDING":
            features.add("depending")
    return tokens[at].text, features


def cobol_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    tokens = _cob_tokens(source)
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []

    def load(head: str, name: tuple[str, set[str]], features: set[str], start: int, end: int) -> None:
        row = source.count(b"\n", 0, start)
        key = _key("import", head, name[1] | features)
        shapes.append(Shape(key, import_shape(name[0]), row + 1, anchor=(start, end)))

    def call(head: str, name: str, features: set[str], start: int, end: int) -> None:
        row = source.count(b"\n", 0, start)
        family = shape_family(lines[row], name) if name else "dynamic-call"
        shapes.append(Shape(_key("call", head, features), family, row + 1, (start, end)))

    i = -1
    while i + 1 < len(tokens):
        i += 1
        word, start = _cob_word(tokens, i), tokens[i].start
        if word == "COPY":
            name = _cob_name(tokens, i + 1)
            if name is None:
                continue
            features = {"library"} if _cob_qualified(tokens, i + 1) else set()
            for j in range(i + 2, len(tokens)):
                if tokens[j].kind == "dot":
                    break
                if _cob_word(tokens, j) in ("REPLACING", "SUPPRESS"):
                    features.add(_cob_word(tokens, j).lower())
            load("copy", name, features, start, tokens[i + 1].end)
            i += 1
        elif _cob_directive(source, start, word):
            name = _cob_name(tokens, i + 1)
            if name is not None and source.count(b"\n", start, tokens[i + 1].start) == 0:
                load(_COB_DIRECTIVES[word], name, set(), start, tokens[i + 1].end)
                i += 1
        elif word == "EXEC":
            end = next((j for j in range(i + 1, len(tokens)) if _cob_word(tokens, j) == "END-EXEC"), len(tokens) - 1)
            system, verb = _cob_word(tokens, i + 1), _cob_word(tokens, i + 2)
            if system == "SQL" and verb == "INCLUDE":
                name = _cob_name(tokens, i + 3)
                if name is not None:
                    load("include", name, set(), start, tokens[end].end)
            elif system == "CICS" and verb in ("LINK", "XCTL"):
                at = next((j for j in range(i + 3, end) if _cob_word(tokens, j) == "PROGRAM"), end)
                name = _cob_name(tokens, at + 2)
                if name is not None:
                    call(f"cics-{verb.lower()}", name[0], name[1] or {"identifier"}, start, tokens[end].end)
            i = end
        elif word == "CALL":
            name = _cob_name(tokens, i + 1)
            if name is not None:
                features = (name[1] or {"identifier"}) | _cob_call_features(tokens, i + 1)
                call("call", name[0], features, start, tokens[i + 1].end)
        elif word == "PERFORM":
            phrases = _cob_perform(tokens, i)
            if phrases is not None:
                call("perform", tokens[i + 1].text, phrases, start, tokens[i + 1].end)
        elif word == "PROCEDURE" and _cob_word(tokens, i - 1) in ("INPUT", "OUTPUT"):
            at = i + 2 if _cob_word(tokens, i + 1) == "IS" else i + 1
            if _cob_word(tokens, at):
                features = {_cob_word(tokens, i - 1).lower()}
                if _cob_word(tokens, at + 1) in ("THRU", "THROUGH"):
                    features.add("thru")
                call("sort-procedure", tokens[at].text, features, start, tokens[at].end)
        elif word == "GO":
            jump = _cob_go(tokens, i)
            if jump is not None:
                call("go-to", jump[0], jump[1], start, tokens[i].end)
    return shapes


def _cob_head_tokens(source: bytes) -> list[tuple[str, Any, list[Any]]]:
    """Every COPY, INCLUDE and -INC word in the raw text, wherever it stands: independent of the reader above."""
    found = []
    for match in re.finditer(rb"(?i)(?<![\w$#@-])(copy|include|-inc)(?![\w$#@-])", source):
        node = SimpleNamespace(start_byte=match.start(), end_byte=match.end(), source=source)
        found.append((match.group().decode().lower(), node, [SimpleNamespace(type="text")]))
    return found


def _cob_reason(node: Any) -> str:
    """Why a COBOL `copy` or `include` word loads nothing, judged from its own line."""
    source = node.source
    begin = source.rfind(b"\n", 0, node.start_byte) + 1
    before = source[begin : node.start_byte]
    if before[6:7] in (b"*", b"/") or b"*>" in before:
        return "inside a comment"
    if before.count(b'"') % 2 or before.count(b"'") % 2:
        return "inside a literal"
    if len(before) >= 72 and _COB_FREE.search(source) is None:
        return "in the identification area, columns 73 and on"
    word = source[node.start_byte : node.end_byte].upper()
    directive = b"-INC" if word == b"-INC" else b"++INCLUDE" if before.endswith(b"++") else b""
    end = len(source)
    if directive:
        if not _cob_directive(source, node.end_byte - len(directive), directive.decode()):
            return "not where a library-manager directive stands"
        line_end = source.find(b"\n", node.end_byte)
        end = len(source) if line_end < 0 else line_end
    if not any(node.end_byte <= t.start < end and t.kind in ("word", "lit") for t in _cob_tokens(source)):
        return "no operand: no member is named"
    return "UNSEEN"


# ------------------------------------------------------------------------------------------------ nim

_NIM_LOADS = frozenset({"import", "from", "include"})  # `export` re-exports a module already imported


def _nim_import(node: Any) -> tuple[str, set[str], str] | None:
    """(head, features, first token) of an import, from or include statement, or None when it names no module."""
    if node.type == "includeStmt":
        head, names = "include", []
        exprs = [c for c in node.named_children if c.type == "expr"]
    elif node.type == "fromStmt":
        inner = next((c for c in node.named_children if c.type == "importStmt"), None)
        head = "from"
        exprs = [c for c in node.named_children if c.type == "expr"][:1]
        names = [c for c in inner.named_children if c.type == "expr"] if inner is not None else []
    else:
        head, names = "import", []
        exprs = [c for c in node.named_children if c.type == "expr"]
    if not exprs:
        return None
    first = exprs[0]
    features: set[str] = set()
    if len(exprs) > 1 or len(names) > 1:
        features.add("multi")
    if any(c.type == "importExceptStmt" for c in node.named_children):
        features.add("except")
    if any(o.type == "operator" and _text(o) == "as" for o in first.named_children):
        features.add("as")
    if any(o.type == "operator" and _text(o) == "/" for o in first.named_children):
        features.add("path")
    if any(n.type == "arrayConstr" for p in first.named_children for n in [p, *p.named_children]):
        features.add("bracket")
    if _text(first).startswith(("./", "../")):
        features.add("relative")
    if _text(first).startswith(('"', "'")):
        features.add("string")
    token = _text(first).split(" as ")[0]
    return head, features, token


def _nim_calls(node: Any) -> Iterator[tuple[str, str, set[str], Any]]:
    """(head, callee name, features, call node) for each call a `primary` chain makes on a plain or dotted name."""
    callee: Any | None = None
    qualified = chained = False
    for child in node.named_children:
        if child.type == "symbol":
            callee, qualified, chained = child, False, False
            continue
        if child.type != "primarySuffix" or not child.named_children:
            continue
        suffix = child.named_children[0]
        if suffix.type == "qualifiedSuffix":
            name = next((c for c in suffix.named_children if c.type == "symbol"), None)
            if callee is not None or chained:
                callee, qualified = name, True
            continue
        if suffix.type in ("functionCall", "cmdCall") and callee is not None:
            features = set()
            if suffix.type == "cmdCall":
                features.add("command")
            if callee.start_point[0] != child.end_point[0]:
                features.add("multiline")
            if chained:
                features.add("chained")
            yield ("qualified" if qualified else "name"), _text(callee), features, child
        # a call or an index result is no name: a following `.m(...)` is a chained call
        callee, chained = None, suffix.type == "functionCall"
        qualified = False
        continue


def nim_shapes(source: bytes) -> list[Shape]:
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "nim")
    lines = source.decode("utf-8", "replace").split("\n")
    shapes: list[Shape] = []
    for node, ancestors in _walk(root):
        line = node.start_point[0] + 1
        if node.type in ("importStmt", "fromStmt", "includeStmt") and not (
            node.type == "importStmt" and ancestors and ancestors[-1].type == "fromStmt"
        ):
            found = _nim_import(node)
            if found is not None:
                head, features, token = found
                shapes.append(Shape(_key("import", head, features), import_shape(token), line, anchor=_span(node)))
        elif node.type == "primary":
            for head, name, features, call in _nim_calls(node):
                at = call.start_point[0] + 1
                shapes.append(Shape(_key("call", head, features), shape_family(lines[at - 1], name), at, _span(call)))
    return shapes


def _nim_reason(word: str, node: Any, ancestors: list[Any]) -> str:
    """Why a Nim import word heads no import, or UNSEEN."""
    parent = ancestors[-1]
    if parent.type in ("importStmt", "fromStmt", "includeStmt") and _nim_import(parent) is None:
        return "no operand: no module is named"
    if parent.type == "ERROR":
        return "the grammar did not parse the statement: no module is named"
    return "UNSEEN"


# ------------------------------------------------------------------------------------------------ dockerfile

# the engine's own file names (`exact_matches` of its dockerfile definition): an entry with no leading dot is a whole name
_DKR_SUFFIXES = (
    ".dockerfile",
    ".containerfile",
    "Dockerfile",
    "Containerfile",
    "Dockerfile.prod",
    "Dockerfile.dev",
    "Dockerfile.build",
    "Dockerfile.test",
    "Dockerfile.local",
)
_DKR_LOADS = frozenset({"FROM", "COPY", "ADD", "RUN"})  # the keyword leaf's type, whatever its case in the source


def _dkr_features(node: Any, ancestors: list[Any]) -> set[str]:
    features: set[str] = set()
    if not _text(node.children[0]).isupper():
        features.add("lower-case")
    if b"\\\n" in node.text or b"\\\r\n" in node.text:
        features.add("continuation")
    if any(a.type == "onbuild_instruction" for a in ancestors):
        features.add("in-onbuild")
    return features


def _dkr_reference(value: str, stages: set[str], features: set[str]) -> None:
    """What `--from=` / `from=` names: an earlier stage, its index, or an image."""
    if "$" in value:
        features.add("variable")
    elif value.isdigit():
        features.add("index")
    elif value.lower() in stages:
        features.add("stage")
    else:
        features.add("image")


def dockerfile_shapes(source: bytes) -> list[Shape]:
    """`FROM`, `COPY --from=`, `RUN --mount=...from=` and the context files `COPY` / `ADD` read. Dockerfile has no calls."""
    from import_graph_accuracy import import_shape

    root, _ = _parse(source, "dockerfile")
    shapes: list[Shape] = []
    stages: set[str] = set()  # the `AS` names declared so far, in source order
    for node, ancestors in sorted(_walk(root), key=lambda x: x[0].start_byte):
        head, token, features = "", "", _dkr_features(node, ancestors) if node.child_count else set()
        if node.type == "from_instruction":
            spec = next((c for c in node.named_children if c.type == "image_spec"), None)
            name = next((c for c in spec.named_children if c.type == "image_name"), None) if spec else None
            if name is None:
                continue
            head, token = "from", _text(name)
            if token == "scratch":
                features.add("scratch")
            elif token.lower() in stages:
                features.add("stage")
            if "$" in token:
                features.add("variable")
            elif "/" in token:
                features.add("registry-path")
            if any(c.type == "image_tag" for c in spec.named_children):
                features.add("tag")
            if any(c.type == "image_digest" for c in spec.named_children):
                features.add("digest")
            if any(c.type == "param" for c in node.named_children):
                features.add("platform")
            alias = next((c for c in node.named_children if c.type == "image_alias"), None)
            if alias is not None:
                features.add("named")
                stages.add(_text(alias).lower())
        elif node.type in ("copy_instruction", "add_instruction"):
            params = [_text(c) for c in node.named_children if c.type == "param"]
            given = next((p[len("--from=") :] for p in params if p.startswith("--from=")), None)
            if given is not None:
                head, token = "copy-from", given
                _dkr_reference(given, stages, features)
            else:
                paths = [_text(c) for c in node.named_children if c.type == "path"]
                if len(paths) < 2 or paths[0].startswith("<<"):  # an inline here-document: no file is read
                    continue
                head = "copy-context" if node.type == "copy_instruction" else "add-context"
                token = paths[0].lstrip('["').rstrip('",]')
                if paths[0].startswith("["):
                    features.add("exec-form")
                if "://" in token:
                    features.add("url")
                if "*" in token or "?" in token:
                    features.add("wildcard")
        elif node.type == "mount_param":
            pairs = [_text(c) for c in node.named_children if c.type == "mount_param_param"]
            given = next((p[len("from=") :] for p in pairs if p.startswith("from=")), None)
            if given is None:
                continue
            instruction = ancestors[-1]
            head, token, features = "run-mount-from", given, _dkr_features(instruction, ancestors[:-1])
            _dkr_reference(given, stages, features)
            node = instruction
        else:
            continue
        line = node.start_point[0] + 1
        shapes.append(Shape(_key("import", head, features), import_shape(token), line, anchor=_span(node)))
    return shapes


def _dkr_reason(word: str, ancestors: list[Any]) -> str:
    """Why a Dockerfile keyword heads no import, or UNSEEN."""
    parent = ancestors[-1]
    if word == "RUN" and not any(n.type == "mount_param" and b"from=" in n.text for n, _ in _walk(parent)):
        return "a RUN with no `--mount=...from=`: it reads no stage or image"
    if word in ("COPY", "ADD") and any(c.type == "heredoc_block" for c in parent.named_children):
        return "the source is an inline here-document: no file is read"
    return "UNSEEN"


# ------------------------------------------------------------------------------------------------ batch

_BAT_SUFFIXES = (".bat", ".cmd", ".BAT", ".CMD")
# text that is never run: `rem`, `::`, and the `echo` of one command segment (the segments are split first)
_BAT_TEXT = re.compile(r"(?i)^(?:rem\b|::|echo\b)")
_BAT_IF_FOR = re.compile(r"(?i)^(?:if|for)\b")
_BAT_VERB = re.compile(r'(?i)(?<![\w.:%~\\/-])(call|start|cmd(?:\.exe)?[ \t]+/[ck])(?=[ \t"])')
_BAT_SCRIPT = re.compile(r"(?i)\.(?:bat|cmd)$")
_BAT_FOR_SET = re.compile(r"(?i)(\bin[ \t]*)\(([^()]*)\)(?=[ \t]*do\b)")  # a `for` set's parentheses hold no commands


def _bat_segments(line: str) -> Iterator[tuple[str, bool, int]]:
    """(command text, it follows `&` / `|`, parentheses closed or opened before it) for one line. A quoted or `^`
    escaped operator is text, and so is a parenthesis inside an `echo` or a `rem`."""
    start, depth, quoted, chained, i = 0, 0, False, False, 0
    while i < len(line):
        char = line[i]
        if char == '"':
            quoted = not quoted
        elif quoted:
            pass
        elif char == "^":
            i += 1
        else:
            text = _BAT_TEXT.match(line[start:i].lstrip(" \t@"))
            opens = char == "(" and not text and (not line[start:i].strip(" \t@") or line[i - 1] in " \t")
            if char in "&|" or opens or (char == ")" and not text):
                if line[start:i].strip():
                    yield line[start:i], chained, depth
                    chained = False
                depth += 1 if char == "(" else -1 if char == ")" else 0
                chained = chained or char in "&|"
                start = i + 1
        i += 1
    if line[start:].strip():
        yield line[start:], chained, depth


def _bat_script(token: str, features: set[str]) -> str:
    """The file token of an invocation without its quotes and `%~dp0`, adding what its spelling says."""
    if token.startswith('"'):
        features.add("quoted")
        token = token.strip('"')
    if token.lower().startswith("%~dp0"):
        features.add("script-dir")
        token = token[len("%~dp0") :]
    if "%" in token or "!" in token:
        features.add("variable")
    if "\\" in token or "/" in token:
        features.add("path")
    return token


def batch_shapes(source: bytes) -> list[Shape]:
    """`call :label` (a call), and a script run by name: `call x.bat`, `x.bat`, `start x.bat`, `cmd /c x.bat` (the file
    dependency). `goto` is a transfer, not a call (docs/calls_out_rule_contract.md C4). Read line by line."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    shapes: list[Shape] = []
    text = re.sub(r"\^\r?\n", "\x00", source.decode("utf-8", "replace"))  # a `^` continuation, kept countable
    number, blocks, labelled = 1, 0, False
    for raw in text.split("\n"):
        line, here = raw.rstrip("\r").replace("\x00", " "), number
        number += 1 + raw.count("\x00")
        if line.lstrip(" \t@").startswith("::") or re.match(r"(?i)[ \t@]*rem\b", line):
            continue
        if re.match(r"[ \t]*:[A-Za-z_]", line):
            labelled = True
            continue
        line = _BAT_FOR_SET.sub(r"\1 \2 ", line)
        for segment, chained, change in _bat_segments(line):
            depth = max(blocks + change, 0)
            command = segment.strip()
            features: set[str] = set()
            if command.startswith("@"):
                features.add("at-prefix")
                command = command.lstrip("@ \t")
            clause = re.match(r"(?i)^(else|do)\b[ \t]*", command)
            if clause:
                features.add("in-if" if clause.group(1).lower() == "else" else "in-for")
                command = command[clause.end() :]
            if _BAT_TEXT.match(command):
                continue
            guard = _BAT_IF_FOR.match(command)
            verb = _BAT_VERB.search(command) if guard else _BAT_VERB.match(command)
            if guard:
                features.add("in-" + guard.group(0).lower())
                if verb and re.search(r"(?i)\b(?:echo|rem)\b", re.sub(r'"[^"]*"', "", command[: verb.start()])):
                    continue  # `if x echo call :a` prints the words
            if chained:
                features.add("chained")
            if depth:
                features.add("in-block")
            if "\x00" in raw:
                features.add("continuation")
            if verb is None:
                bare = re.match(r'"[^"]*"|[^ \t"=<>]+', command)
                if guard or bare is None or not _BAT_SCRIPT.search(bare.group(0).strip('"')):
                    continue
                token = _bat_script(bare.group(0), features)
                shapes.append(Shape(_key("import", "run-script", features), import_shape(token), here))
                continue
            word = verb.group(1)
            if word != word.lower():
                features.add("upper-case")
            rest = command[verb.end() :].strip()
            if word.lower() != "call":  # `start` / `cmd /c` run a command line: only a named script is a file
                found = re.search(r'(?i)(?:%~dp0)?[^ \t"]*\.(?:bat|cmd)(?=["\s]|$)', rest)
                if found is None:
                    continue
                token = _bat_script(found.group(0), features)
                head = "start-script" if word.lower() == "start" else "cmd-script"
                shapes.append(Shape(_key("import", head, features), import_shape(token), here))
                continue
            target = re.match(r':?"[^"]*"|[^ \t<>]+', rest)
            if target is None:
                continue
            if target.group(0).startswith(":"):
                label = target.group(0)[1:]
                if not label or label.lower() == "eof":
                    continue
                if "%" in label or "!" in label:
                    features.add("variable")
                if "." in label:
                    features.add("dotted")
                if "-" in label:
                    features.add("hyphenated")
                if not labelled:
                    features.add("top-level")
                if rest[target.end() :].strip():
                    features.add("with-args")
                shapes.append(Shape(_key("call", "label", features), shape_family(line, label), here))
                continue
            token = _bat_script(target.group(0), features)
            name = token.replace("\\", "/").rsplit("/", 1)[-1]
            suffix = _BAT_SCRIPT.search(name)
            if suffix is None and "." in name and "variable" not in features:
                continue  # `call mvn.exe`, `call x.vbs`: a program, no batch file
            features.add(suffix.group(0)[1:].lower() if suffix else "no-extension")
            shapes.append(Shape(_key("import", "call-script", features), import_shape(token), here))
        opened = [c for _, _, c in _bat_segments(line + " x")]
        blocks = max(blocks + (opened[-1] if opened else 0), 0)
    return shapes


# CLIST and Easytrieve have no grammar; both are read line by line. The engine's `.mac` is Easytrieve only on evidence
# (#4975), so the miner leaves it out rather than count an assembler's `%` directives.
_CLIST_SUFFIXES = (".clist", ".CLIST")
_EZT_SUFFIXES = (".ezt", ".ezp", ".EZT", ".EZP")
_CLIST_LABEL = re.compile(r"^[ \t]*[A-Za-z@#$_][\w@#$]*[ \t]*:[ \t]*")
_CLIST_CLAUSE = re.compile(r"(?i)(?<![\w@#$&%])(THEN|ELSE|OTHERWISE|WHEN[ \t]*\([^()]*\))(?![\w@#$])")
_CLIST_PERCENT = re.compile(r"(?<![\w@#$&%])%(&?[A-Za-z@#$_][\w@#$]*)")
_CLIST_EXEC = re.compile(r"(?i)^(EXEC|EX)[ \t]+('[^']*'|[^ \t]+)")
_CLIST_SYSCALL = re.compile(r"(?i)^SYSCALL[ \t]+([A-Za-z@#$_][\w@#$]*)")
_CLIST_STR = re.compile(r"(?i)&STR\((?:[^()]|\([^()]*\))*\)")


def _joined_lines(text: str, comments: bool) -> Iterator[tuple[int, str, bool]]:
    """(first line number, logical line, it was continued): a trailing `+` or `-` joins the next line. With
    `comments`, `/* ... */` is removed first; an unclosed one runs to the end of its line, and on through a
    continuation."""
    held, start, continued, in_comment = "", 0, False, False
    for number, raw in enumerate(text.split("\n"), 1):
        line = raw.rstrip()
        mark = line[-1:] if line[-1:] in ("+", "-") else ""
        body = line[: len(line) - len(mark)]
        if comments:
            if in_comment:
                _, closed, body = body.partition("*/")
                in_comment = not closed
            body = re.sub(r"/\*.*?\*/", " ", body)
            body, opened, _ = body.partition("/*")
            in_comment = in_comment or (bool(opened) and bool(mark))
        start = start or number
        held += body
        if mark:
            continued = True
            continue
        yield start, held, continued
        held, start, continued = "", 0, False
    if held:
        yield start, held, continued


def clist_shapes(source: bytes) -> list[Shape]:
    """`SYSCALL name` (a sub-procedure call), and another member run by name: `%name`, `EXEC` / `EX` (the file
    dependency). `GOTO` is a transfer, not a call; `WRITE` text and quoted operands are text."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    shapes: list[Shape] = []
    for here, line, continued in _joined_lines(source.decode("utf-8", "replace"), comments=True):
        label = _CLIST_LABEL.match(line)
        parts = _CLIST_CLAUSE.split(line[label.end() :] if label else line)
        for index in range(0, len(parts), 2):
            command = parts[index].strip()
            clause = parts[index - 1].upper() if index else ""
            features: set[str] = set()
            if clause:
                features.add("in-if" if clause in ("THEN", "ELSE") else "in-select")
            if label and not clause:
                features.add("labelled")
            if continued:
                features.add("continuation")
            if re.match(r"(?i)(?:WRITE|WRITENR)(?![\w@#$])", command):
                continue
            verb = re.match(r"[A-Za-z]+", command)
            if verb and verb.group(0) != verb.group(0).upper():
                features.add("lower-case")
            called = _CLIST_SYSCALL.match(command)
            if called:
                if command[called.end() :].strip():
                    features.add("with-args")
                shapes.append(Shape(_key("call", "syscall", features), shape_family(line, called.group(1)), here))
                continue
            run = _CLIST_EXEC.match(command)
            if run:
                token = run.group(2)
                if token.startswith("'"):
                    features.add("quoted")
                    token = token.strip("'")
                if "&" in token:
                    features.add("variable")
                if "(" in token:
                    features.add("member")
                if run.group(1).upper() == "EX":
                    features.add("abbreviated")
                shapes.append(Shape(_key("import", "exec", features), import_shape(token), here))
                continue
            code = _CLIST_STR.sub(" ", re.sub(r"'[^']*'", "''", command))
            for found in _CLIST_PERCENT.finditer(code):
                name = found.group(1)
                extra = set(features)
                if name.startswith("&"):
                    extra.add("variable")
                if found.start():
                    extra.add("operand")  # `ISPEXEC SELECT CMD(%name)`: not at the head of its statement
                else:
                    if name != name.upper():
                        extra.add("lower-case")
                    if code[found.end() :].strip():
                        extra.add("with-args")
                shapes.append(Shape(_key("import", "run-member", extra), import_shape(name), here))
    return shapes


def easytrieve_shapes(source: bytes) -> list[Shape]:
    """`PERFORM proc` and `CALL program` (calls), `%name` (a macro member, the file dependency). A line that opens with
    `*` is a comment; a period ends a statement; `EXEC SQL` holds SQL, no Easytrieve call."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    shapes: list[Shape] = []
    for here, line, continued in _joined_lines(source.decode("utf-8", "replace"), comments=False):
        if line.lstrip().startswith("*"):
            continue
        code = re.sub(r"'[^']*'", "''", line)
        for statement in re.split(r"\.(?=[ \t]|$)", code):
            statement = statement.strip()
            if re.match(r"(?i)SQL\b|EXEC[ \t]+SQL\b", statement):
                break  # the rest of the line is SQL
            for found in re.finditer(r"(?i)(?<![\w%-])(?:(PERFORM|CALL)[ \t]+|(%))([A-Za-z@#$][\w@#$-]*)", statement):
                verb, percent, name = found.groups()
                features: set[str] = {"continuation"} if continued else set()
                if (verb or name) != (verb or name).upper():
                    features.add("lower-case")
                rest = statement[found.end() :].strip()
                if percent:
                    if rest:
                        features.add("with-args")
                    shapes.append(Shape(_key("import", "macro", features), import_shape(name), here))
                    continue
                if verb.upper() == "CALL" and re.match(r"(?i)USING\b", rest):
                    features.add("using")
                if "-" in name:
                    features.add("hyphenated")
                shapes.append(Shape(_key("call", verb.lower(), features), shape_family(line, name), here))
    return shapes


# Assembly: a statement is read from the start of its line (after an optional `label:`), so a comment or a string
# that merely mentions a mnemonic is never one, whatever the dialect's comment character is.
_ASM_SUFFIXES = (".asm", ".s", ".S", ".inc", ".nasm", ".s64", ".masm", ".arm", ".a51")
_ASM_SKIP = re.compile(r'("(?:\\.|[^"\\\n])*")|/\*.*?\*/|(?://|;)[^\n]*', re.S)
_ASM_LABEL = r"^[ \t]*(?:[\w.$@?]+:[ \t]*)?"
_ASM_INCLUDE = re.compile(
    _ASM_LABEL + r"(?P<verb>#[ \t]*include|%include|\.include|\.incbin|(?i:includelib|include|incbin))"
    r"(?![\w.])[ \t]*(?P<token>\"[^\"]*\"|'[^']*'|<[^>]*>|[\w$./\\-]+(?=[ \t]*(?:$|[;#@])))"
)
_ASM_INCLUDE_HEADS = {
    "#include": "hash-include",
    "%include": "percent-include",
    ".include": "dot-include",
    ".incbin": "incbin",
    "incbin": "incbin",
    "include": "include",
    "includelib": "includelib",
}
# `bls`, `blt`, `ble`, `blo` are conditional branches (b + condition), so only the four-letter forms of those are `bl`.
_ASM_ARM_CONDITIONS = "eq ne cs hs cc lo mi pl vs vc hi ls ge lt gt le al".split()
_ASM_CALL = re.compile(
    _ASM_LABEL + r"(?:(?P<x86>call)(?P<width>[lqw])?"
    r"|(?P<cond>bl(?:" + "|".join(_ASM_ARM_CONDITIONS) + r"))"
    r"|(?P<verb>blraaz|blrabz|blraa|blrab|blx|blr|bl|jalr|jal|bal|jsr|bsr|rcall|tail)(?P<size>\.[bwls])?)"
    r"[ \t]+(?P<operand>[^ \t\n][^\n]*)",
    re.I,
)
_ASM_Z80_CONDITION = re.compile(r"(?i)^(?:nz|z|nc|c|po|pe|p|m)[ \t]*,[ \t]*")
_ASM_SIZE_WORD = re.compile(r"(?i)^(?:(?:near|far|short|word|dword|qword|ptr)[ \t]+)+")
_ASM_REGISTER = re.compile(
    r"(?i)^%?(?:[er]?(?:ax|bx|cx|dx|si|di|bp|sp)|r\d{1,2}[dwb]?|[xw]\d{1,2}|lr|ip|ra|t\d|\$\w+)$"
)


def assembly_shapes(source: bytes) -> list[Shape]:
    """The call instructions (`call`, `bl`, `jal`, `jsr`, ...) and the include directives of the common dialects.
    A jump is a transfer, not a call (docs/calls_out_rule_contract.md C4)."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    text = _ASM_SKIP.sub(lambda m: m.group(1) or "\n" * m.group(0).count("\n") or " ", decode_bytes(source))
    shapes: list[Shape] = []
    for here, line in enumerate(text.split("\n"), 1):
        line = line.rstrip()
        found = _ASM_INCLUDE.match(line)
        if found:
            verb = re.sub(r"[ \t]", "", found.group("verb").lower())
            token = found.group("token")
            features = {"angle"} if token[0] == "<" else set() if token[0] in "\"'" else {"unquoted"}
            head = _ASM_INCLUDE_HEADS[verb]
            shapes.append(Shape(_key("import", head, features), import_shape(token), here))
            continue
        found = _ASM_CALL.match(line)
        if not found:
            continue
        operand = re.split(r"[ \t]*(?:#(?![\w(-])|@[ \t]|![ \t]|\|)", found.group("operand"))[0].strip()
        verb = (found.group("x86") or found.group("cond") or found.group("verb")).lower()
        features = set()
        if found.group("width") or found.group("size"):
            features.add("suffix")
        if found.group("cond"):
            verb, features = "bl", features | {"conditional"}
        condition = _ASM_Z80_CONDITION.match(operand)
        if verb == "call" and condition:
            features.add("conditional")
            operand = operand[condition.end() :]
        sized = _ASM_SIZE_WORD.match(operand)
        if sized:
            features.add("sized")
            operand = operand[sized.end() :]
        # `bsr eax, ecx` is x86's bit scan; a call names one target. `jal ra, f` names its link register first.
        if "," in operand and "(" not in operand and "[" not in operand:
            first, _, rest = operand.partition(",")
            if verb not in ("jal", "jalr", "bal") or not _ASM_REGISTER.match(first.strip()):
                continue
            features.add("link-register")
            operand = rest.strip()
        if not operand:
            continue
        callee = re.search(r"[A-Za-z_.][\w.$]*|\d+[fb]\b", operand.lstrip("*%"))
        if operand[0] in "*([" or "(%" in operand or _ASM_REGISTER.match(operand) or verb.startswith(("blr", "jalr")):
            features.add("memory" if "[" in operand or "(" in operand else "indirect")
        elif re.match(r"\d+[fb]$|\.", operand):
            features.add("local-label")
        elif re.search(r"(?i)@plt\b|\(plt\)", operand):
            features.add("plt")
        elif re.match(r"[A-Za-z_]\w*\(", operand):
            features.add("wrapped")  # `call CNAME(memcpy)`: a preprocessor macro spells the symbol
            callee = re.search(r"(?<=\()[\w.$]+", operand) or callee
        name = callee.group(0) if callee else operand
        shapes.append(Shape(_key("call", verb, features), shape_family(line, name), here))
    return shapes


# The Apollo Guidance Computer: column 1 is the label, `#` opens a comment.
_AGC_TARGET_WORDS = frozenset({"CADR", "2CADR", "FCADR", "2FCADR", "2BCADR", "GENADR", "ADRES"})
_AGC_INCLUDE = re.compile(r"^\$([\w+\-./]+\.agc)\b")


def agc_shapes(source: bytes) -> list[Shape]:
    """`TC` / `TCR`, interpretive `CALL` / `STCALL`, the address word after a dispatch helper (`TC BANKCALL` /
    `CADR X`), and `$FILE.agc`. `TCF`, `BZF` and `GOTO` are transfers; `TC Q` returns; `TC +2` is an offset."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    from gitgalaxy.standards.language_standards import agc_syntax

    lines = decode_bytes(source).split("\n")
    code: list[tuple[int, str, bool, list[str]]] = []  # (line number, text, labelled, tokens after the label)
    shapes: list[Shape] = []
    for here, raw in enumerate(lines, 1):
        line = raw.split("#", 1)[0].rstrip()
        included = _AGC_INCLUDE.match(line)
        if included:
            shapes.append(Shape(_key("import", "dollar-include", set()), import_shape(included.group(1)), here))
            continue
        tokens = line.split()
        if not tokens:
            continue
        labelled = line[0] not in " \t"
        tokens = tokens[1:] if labelled else tokens
        if len(tokens) > 1 and re.match(r"[+-]\d+$", tokens[0]):
            labelled, tokens = True, tokens[1:]  # ` +2  TC X`: a location offset in the label field
        code.append((here, line, labelled, tokens))

    def names(token: str) -> bool:
        return token not in agc_syntax.RETURN_REGISTERS and not re.match(r"[+-]?\d+D?$", token)

    def call(head: str, features: set[str], index: int, name: str) -> None:
        here, line = code[index][0], code[index][1]
        shapes.append(Shape(_key("call", head, features), shape_family(line, name), here))

    for index, (_here, _line, labelled, tokens) in enumerate(code):
        if not tokens:
            continue
        features = {"labelled"} if labelled else set()
        op = tokens[0]
        if op in ("TC", "TCR") and len(tokens) > 1 and names(tokens[1]):
            if len(tokens) > 2 and re.match(r"[+-]\d+D?$", tokens[2]):
                features.add("offset")
            call(op.lower(), features, index, tokens[1])
            if tokens[1] not in agc_syntax.DISPATCH_HELPERS:
                continue
            after = index + 1
            while after < len(code) and code[after][3][:1] in (["EBANK="], ["SBANK="]):
                after += 1
            if after < len(code):
                word = code[after][3]
                if len(word) > 1 and word[0] in _AGC_TARGET_WORDS and names(word[1]):
                    call("dispatch", {word[0].lower()}, after, word[1])
        elif op == "STCALL" and index + 1 < len(code):
            target = code[index + 1][3]
            if len(target) == 1 and names(target[0]):
                call("stcall", features, index + 1, target[0])
        elif "CALL" in tokens[:2]:
            # an interpretive pair (`DLOAD CALL`) takes its operands in order on the lines below
            owed = len(agc_syntax.interpretive_operands(op) or ()) if tokens.index("CALL") else 0
            after = index + 1 + owed
            if after < len(code) and len(code[after][3]) == 1 and names(code[after][3][0]):
                call("interpretive-call", features | ({"paired"} if owed else set()), after, code[after][3][0])
    return sorted(shapes, key=lambda s: s.line)


# Yacc and Lex: C inside braces and the prologue / epilogue; the grammar and the patterns are not calls.
_YACC_SUFFIXES = (".y", ".yy", ".ypp", ".l", ".ll", ".lpp")
_YACC_TOKEN = re.compile(r"""(/\*.*?\*/|//[^\n]*)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])+')|\\.""", re.S)
_YACC_INCLUDE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*(?:"([^"\n]+)"|<([^>\n]+)>)', re.M)
_YACC_CALL = re.compile(
    r"(?:(?P<member>->|\.)[ \t]*)?(?<![\w$@])(?P<name>[A-Za-z_]\w*)[ \t]*\(|(?P<brace>(?<!%)[{}])|^%%", re.M
)
_C_NOT_CALLS = frozenset("if for while switch return sizeof do else case defined typeof alignof __attribute__".split())


def yacc_shapes(source: bytes) -> list[Shape]:
    """`#include`, and the C calls written in actions, the `%{ %}` prologue and the epilogue (inside braces)."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    def blank(match: re.Match) -> str:
        return "\n" * match.group(0).count("\n") or " "

    text = decode_bytes(source).replace("\r", "")
    kept = _YACC_TOKEN.sub(lambda m: blank(m) if m.group(1) else m.group(0), text)
    shapes: list[Shape] = []
    for found in _YACC_INCLUDE.finditer(kept):
        features = {"angle"} if found.group(2) else set()
        here = kept.count("\n", 0, found.start()) + 1
        shapes.append(Shape(_key("import", "include", features), import_shape(found.group(1) or found.group(2)), here))
    code = _YACC_TOKEN.sub(blank, text)
    code = re.sub(r"^[ \t]*#(?:[^\n]*\\\n)*[^\n]*", blank, code, flags=re.M)
    lines = text.split("\n")
    depth, section, counted, here = 0, 0, 0, 1
    for found in _YACC_CALL.finditer(code):
        here += code.count("\n", counted, found.start())
        counted = found.start()
        if found.group("brace"):
            depth = max(depth + (1 if found.group("brace") == "{" else -1), 0)
        elif found.group("name") is None:
            section, depth = section + 1, 0
        elif depth and found.group("name") not in _C_NOT_CALLS:
            where = ("prologue", "action", "epilogue")[min(section, 2)]
            features = {"member"} if found.group("member") else set()
            shapes.append(
                Shape(_key("call", where, features), shape_family(lines[here - 1], found.group("name")), here)
            )
    return sorted(shapes, key=lambda s: s.line)


# YAML and Markdown (#10127). Neither calls anything; both name other files. Read lexically, so the keys do not move
# with a grammar, and a comment, block scalar, fence or code span is blanked before anything is read.
_YAML_COMMENT = re.compile(r"""("(?:\\.|[^"\\])*"|'(?:''|[^'])*')|(?:(?<=\s)|^)#.*""")
_YAML_LINE = re.compile(
    r"^(?P<lead>[ \t]*(?:-[ \t]+)*)(?:(?P<key>[A-Za-z_][\w.-]*)[ \t]*:(?=\s|$))?[ \t]*(?P<value>.*)$"
)
_YAML_BLOCK = re.compile(r"(?:^|[:\-])[ \t]*[|>][0-9+-]*$")
_YAML_VALUE_KEYS = frozenset({"uses", "image"})
_YAML_TASK_KEYS = frozenset({"include_tasks", "import_tasks", "import_playbook", "include_vars"})
_YAML_INCLUDE_KEYS = frozenset({"local", "file", "template", "remote", "component"})  # GitLab `include:` entries


def _yaml_lines(source: bytes) -> list[tuple[int, int, str, str]]:
    """(line number, column, key, value) for each line that holds YAML: no comments, no block scalar bodies."""
    rows: list[tuple[int, int, str, str]] = []
    block = None
    for number, raw in enumerate(decode_bytes(source).replace("\r", "").split("\n"), 1):
        if block is not None:
            if not raw.strip() or len(raw) - len(raw.lstrip(" ")) > block:
                continue
            block = None
        line = _YAML_COMMENT.sub(lambda m: m.group(1) or "", raw).rstrip()
        found = _YAML_LINE.match(line)
        if not line.strip() or found is None:
            continue
        lead = found.group("lead")
        if _YAML_BLOCK.search(line):
            block = len(lead) if found.group("key") else len(lead) - len(lead.lstrip(" "))
        rows.append((number, len(lead), found.group("key") or "", found.group("value")))
    return rows


def yaml_shapes(source: bytes) -> list[Shape]:
    """What a YAML file pulls in: `uses:` and `image:`, GitLab's top-level `include:`, Ansible's task and playbook
    includes, and compose's `extends.file`."""
    from import_graph_accuracy import import_shape

    rows = _yaml_lines(source)
    shapes: list[Shape] = []

    def add(number: int, head: str, value: str, features: set[str]) -> None:
        token = value.strip()
        if token[:1] in "\"'":
            features = features | {"quoted"}
            token = token[1:].split(token[:1], 1)[0]
        if not token or token[0] in "|>&*{[" or token.startswith("${{"):
            return
        if token.startswith("./"):
            features = features | {"local"}
        elif token.startswith("docker://"):
            features = features | {"docker"}
        shapes.append(Shape(_key("import", head, features), import_shape(token), number))

    def values(number: int, head: str, value: str, features: set[str]) -> None:
        flow = value.strip()
        if flow.startswith("[") and flow.endswith("]"):
            for item in flow[1:-1].split(","):
                add(number, head, item, features | {"flow-list"})
        else:
            add(number, head, value, features)

    for at, (number, column, key, value) in enumerate(rows):
        name = key.rsplit(".", 1)[-1]  # `ansible.builtin.include_tasks`
        children = []
        for row in rows[at + 1 :]:
            # a sequence under a key may sit at the key's own column
            if row[1] < column or (row[1] == column and not (column == 0 and key == "include" and not row[2])):
                break
            children.append(row)
        if name in _YAML_VALUE_KEYS:
            if value:
                values(number, name, value, set())
            elif children and not children[0][2]:
                add(children[0][0], name, children[0][3], {"next-line"})
            elif name == "image":
                for child in children:
                    if child[2] == "name":
                        add(child[0], name, child[3], {"mapping"})
        elif name in _YAML_TASK_KEYS or (key == "include" and column and value.endswith((".yml", ".yaml"))):
            head = name.replace("_", "-")
            if value:
                values(number, head, value.split(" ", 1)[0] if value[:1] not in "\"'[" else value, set())
            for child in children:
                if child[2] == "file" and not value:
                    add(child[0], head, child[3], {"mapping"})
        elif key == "include" and column == 0:
            if value:
                values(number, "include", value, set())
            for child in children:
                if not child[2]:
                    values(child[0], "include", child[3], {"list"})
                elif child[2] in _YAML_INCLUDE_KEYS:
                    values(child[0], "include", child[3], {child[2] + "-key"})
        elif key == "extends":
            for child in children:
                if child[2] == "file":
                    add(child[0], "extends", child[3], {"mapping"})
    return sorted(shapes, key=lambda s: s.line)


_MD_FENCE = re.compile(r"^(?:[ \t]{0,3}>[ \t]?)*[ \t]*(`{3,}|~{3,})")
_MD_HIDDEN = re.compile(r"<!--.*?(?:-->|\Z)|(?<!`)(`+)(?!`)[^\n]*?(?<!`)\1(?!`)", re.S)
_MD_LINK = re.compile(
    r"(?=(?:(?P<image>!\[)|(?<!!)\[)(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]\([ \t]*"
    r"(?P<target><[^<>\n]*>|[^()\s<>]+)(?P<title>[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'))?[ \t]*\))"
)
_MD_REFERENCE = re.compile(r"^ {0,3}\[(?!\^)[^\[\]\n]+\]:[ \t]*(?P<target><[^<>\n]*>|\S+)", re.M)
_MD_WIKI = re.compile(r"\[\[(?P<target>[^\[\]|\n]+)(?P<alias>\|[^\[\]\n]*)?\]\](?!\()")
_MD_HTML = re.compile(r"<[A-Za-z][^<>]*?\s(?P<attr>href|src)[ \t]*=[ \t]*([\"'])(?P<target>[^\"'<>\n]+)\2", re.I)
_MD_ASCIIDOC = re.compile(r"^include::(?P<target>[^\[\n]+)\[", re.M)
_MD_MDX = re.compile(r"^import[ \t]+(?:[\w*{}, \t]+[ \t]from[ \t]+)?([\"'])(?P<target>[^\"'\n]+)\1;?[ \t]*$", re.M)
_MD_URL = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.-]*:|//|#)")


def _md_source(source: bytes) -> str:
    """The text with fenced blocks, HTML comments and code spans blanked."""
    fence = ""
    lines = []
    for line in decode_bytes(source).replace("\r", "").split("\n"):
        found = _MD_FENCE.match(line)
        if fence:
            if found and found.group(1).startswith(fence) and not line[found.end() :].strip():
                fence = ""
            line = ""
        elif found:
            fence, line = found.group(1), ""
        lines.append(line)
    return _MD_HIDDEN.sub(_blanked, "\n".join(lines))


def markdown_shapes(source: bytes) -> list[Shape]:
    """Links, images, reference definitions, wikilinks, HTML `href` / `src`, AsciiDoc includes and MDX imports that
    name a file. A URL or a bare `#anchor` names none."""
    from import_graph_accuracy import import_shape

    text = _md_source(source)
    found: list[tuple[int, str, str, set[str]]] = []
    for link in _MD_LINK.finditer(text):
        features = {"titled"} if link.group("title") else set()
        found.append((link.start(), "image" if link.group("image") else "link", link.group("target"), features))
    for pattern, head in ((_MD_REFERENCE, "reference"), (_MD_ASCIIDOC, "asciidoc-include"), (_MD_MDX, "mdx-import")):
        found += [(m.start(), head, m.group("target"), set()) for m in pattern.finditer(text)]
    for m in _MD_HTML.finditer(text):
        found.append((m.start(), "html-" + m.group("attr").lower(), m.group("target"), set()))
    for m in _MD_WIKI.finditer(text):
        found.append((m.start(), "wikilink", m.group("target"), {"alias"} if m.group("alias") else set()))
    shapes: list[Shape] = []
    for offset, head, target, features in sorted(found, key=lambda f: f[0]):
        if target.startswith("<"):
            target, features = target[1:-1], features | {"angle"}
        if _MD_URL.match(target):
            continue
        if "#" in target:
            target, features = target.split("#", 1)[0], features | {"fragment"}
        line = text.count("\n", 0, offset) + 1
        shapes.append(Shape(_key("import", head, features), import_shape(target), line))
    return shapes


# ACS, ZScript and M4 (the pack has no grammar for any of them). ACS and ZScript share C's comments and literals.
_CURLY_TOKEN = re.compile(r"""(/\*.*?\*/|//[^\n]*)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')""", re.S)
_CURLY_INCLUDE = re.compile(r'^[ \t]*#[ \t]*(?P<verb>include|import)[ \t]+(?P<token>"[^"\n]+")', re.M | re.I)


def _blanked(match: re.Match) -> str:
    """A comment or literal as blanks of the same length, so offsets and line numbers hold."""
    return re.sub(r"[^\n]", " ", match.group(0))


def _curly_source(source: bytes) -> tuple[str, str, list[Shape]]:
    """The text without comments, the same text without literals either, and its `#include` / `#import` shapes."""
    from import_graph_accuracy import import_shape

    text = decode_bytes(source).replace("\r", "")
    kept = _CURLY_TOKEN.sub(lambda m: _blanked(m) if m.group(1) else m.group(0), text)
    shapes = [
        Shape(
            _key("import", found.group("verb").lower(), set()),
            import_shape(found.group("token")),
            kept.count("\n", 0, found.start()) + 1,
        )
        for found in _CURLY_INCLUDE.finditer(kept)
    ]
    return text, _CURLY_TOKEN.sub(_blanked, text), shapes


_ACS_CALL = re.compile(
    r"(?P<brace>[{}])|(?P<header>(?<![\w])(?:script|function)(?![\w]))|(?<![\w])(?P<name>[A-Za-z_]\w*)[ \t]*\(", re.I
)
_ACS_NOT_CALLS = frozenset("if while until for switch return script function".split())
_ACS_SCRIPT_RUN = re.compile(r"(?i)acs_(?:named)?(?:locked)?(?:execute|suspend|terminate)\w*$")


def acs_shapes(source: bytes) -> list[Shape]:
    """`#include` / `#import`, and the calls inside `script` and `function` bodies. The `ACS_Execute` family runs a
    script by number or name, so it has its own key."""
    from call_graph_resolution import shape_family

    text, code, shapes = _curly_source(source)
    lines = text.split("\n")
    depth, unit, pending, counted, here = 0, "", "", 0, 1
    for found in _ACS_CALL.finditer(code):
        here += code.count("\n", counted, found.start())
        counted = found.start()
        if found.group("brace"):
            if found.group("brace") == "{":
                unit = unit or pending
                depth += 1
            else:
                depth = max(depth - 1, 0)
                unit = unit if depth else ""
                pending = pending if depth else ""
        elif found.group("header"):
            if not depth:
                pending = found.group("header").lower()
        elif depth and found.group("name").lower() not in _ACS_NOT_CALLS:
            name = found.group("name")
            head = "script-run" if _ACS_SCRIPT_RUN.match(name) else "function"
            features = {f"in-{unit}"} if unit else set()
            shapes.append(Shape(_key("call", head, features), shape_family(lines[here - 1], name), here))
    return sorted(shapes, key=lambda s: s.line)


_ZS_CALL = re.compile(
    r"(?P<brace>[{}])|(?P<states>(?<![\w.])states(?![\w]))"
    r"|(?:(?P<receiver>[A-Za-z_]\w*|\)|\])[ \t]*(?P<dot>\.)[ \t]*)?(?<![\w])(?P<name>[A-Za-z_]\w*)[ \t]*\(",
    re.I,
)
# A state line: sprite, frames, duration, flags, then the action: `PISG A 4 Bright A_FirePistol;`
_ZS_STATE_ACTION = re.compile(
    r"^[ \t]*(?:[A-Za-z_][\w.]*:[ \t]*)?(?:\"[^\"\n]{4}\"|[A-Z0-9_#\-]{4})[ \t]+(?:\"[^\"\n]*\"|[A-Z\[\]\\^#]+)[ \t]+"
    r"(?:-?\d+|random[ \t]*\([^)\n]*\))[ \t]+"
    r"(?:(?:bright|fast|slow|nodelay|canraise|(?:light|offset)[ \t]*\([^)\n]*\))[ \t]+)*"
    r"(?P<action>[A-Za-z_]\w*)(?P<paren>[ \t]*\()?",
    re.M | re.I,
)
_ZS_NOT_CALLS = frozenset("if while until for foreach switch return new states light offset random".split())
# `void Name(`, `override int Name(`, `Array<int> Name(`: a type before the name makes it a declaration.
_ZS_DECLARATION = re.compile(
    r"(?:^|[{};])[ \t]*(?:(?!(?:return|else|case|do)\b)[A-Za-z_][\w.]*+(?:\([^()\n]*\))?+(?:<[^;(){}\n]*>)?+"
    r"(?:[ \t]*,[ \t]*|[ \t]+))++$",
    re.I,
)


def zscript_shapes(source: bytes) -> list[Shape]:
    """`#include`, the calls inside class bodies, and the action a state line runs (with or without parentheses).
    ZScript names are case-insensitive."""
    from call_graph_resolution import shape_family

    text, code, shapes = _curly_source(source)
    lines = text.split("\n")
    actions = {
        m.start("action"): m
        for m in _ZS_STATE_ACTION.finditer(text)
        if m.group("action").lower() not in ("loop", "stop", "wait", "fail", "goto")
        and code[m.start("action")] != " "  # not in a comment
    }
    depth, states_depth, states_next, counted, here = 0, 0, False, 0, 1
    found_calls: list[tuple[int, str, set[str], str]] = []  # (offset, head, features, name)
    for found in _ZS_CALL.finditer(code):
        if found.group("brace"):
            if found.group("brace") == "{":
                depth += 1
                if states_next:
                    states_depth, states_next = depth, False
            else:
                states_depth = 0 if depth == states_depth else states_depth
                depth = max(depth - 1, 0)
            continue
        if found.group("states"):
            states_next = True
            continue
        name, at = found.group("name"), found.start("name")
        if not depth or at in actions or name.lower() in _ZS_NOT_CALLS:
            continue
        receiver = (found.group("receiver") or "").lower()
        if not found.group("dot") and _ZS_DECLARATION.search(code[code.rfind("\n", 0, at) + 1 : at]):
            continue
        if not found.group("dot"):
            head = "plain"
        elif receiver in ("self", "invoker", "super"):
            head = "super" if receiver == "super" else "self"
        else:
            head = "chained" if receiver in (")", "]") else "member"
        found_calls.append((at, head, {"in-state"} if states_depth else set(), name))
    for at, match in actions.items():
        found_calls.append((at, "state-action", {"parenthesized"} if match.group("paren") else set(), match["action"]))
    for at, head, features, name in sorted(found_calls):
        here += code.count("\n", counted, at)
        counted = at
        shapes.append(Shape(_key("call", head, features), shape_family(lines[here - 1], name), here))
    return sorted(shapes, key=lambda s: s.line)


# M4: `dnl` and `#` comment to the end of the line; `[...]` and `` `...' `` quote.
_M4_COMMENT = re.compile(r"(?<![\w$])(?:dnl\b|#)[^\n]*")
_M4_INCLUDE = re.compile(
    r"(?<![\w$])(?P<verb>(?:m4_)?s?include)\([ \t]*(?P<quote>[\[`]*)(?P<token>[^\s\]`'\")]+)['\]]*[ \t]*\)"
)
_M4_DEFINERS = r"(?:m4_)?(?:push)?define|AC_DEFUN(?:_ONCE)?|AU_DEFUN|m4_defun"
_M4_DEFINITION = re.compile(r"(?<![\w$])(?:" + _M4_DEFINERS + r")\([ \t]*[\[`]*([A-Za-z_]\w*)")
_M4_NOT_CALLS = re.compile(
    r"(?:" + _M4_DEFINERS + r"|(?:m4_)?(?:popdef|undefine|ifelse|ifdef|if|case|cond|s?include)|dnl)$"
)
_M4_CALL = re.compile(r"(?<![\w$])(?P<name>[A-Za-z_]\w*)\(")
_M4_DISPATCH = {"AC_REQUIRE": "require", "m4_require": "require", "indir": "indirect", "m4_indir": "indirect"}


def m4_shapes(source: bytes) -> list[Shape]:
    """The include macros, `name(...)` macro calls, `AC_REQUIRE` / `indir` dispatch by name, and a macro this file
    defines invoked without parentheses (any other bare word is output text)."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    text = decode_bytes(source).replace("\r", "")
    code = _M4_COMMENT.sub(_blanked, text)
    lines = text.split("\n")
    found_shapes: list[tuple[int, str, str, set[str], str]] = []  # (offset, kind, head, features, name or token)
    for found in _M4_INCLUDE.finditer(code):
        quote = found.group("quote")
        features = {"bracket"} if quote.startswith("[") else {"backtick"} if quote else {"unquoted"}
        if code[code.rfind("\n", 0, found.start()) + 1 : found.start()].strip():
            features.add("mid-line")
        found_shapes.append((found.start(), "import", found.group("verb"), features, found.group("token")))
    for found in _M4_CALL.finditer(code):
        name = found.group("name")
        if name in _M4_DISPATCH:
            target = re.compile(r"[ \t]*[\[`]*([A-Za-z_]\w*)['\]]*[ \t]*[,)]").match(code, found.end())
            if target:
                found_shapes.append((found.start(), "call", _M4_DISPATCH[name], set(), target.group(1)))
        elif not _M4_NOT_CALLS.match(name):
            found_shapes.append((found.start(), "call", "macro", set(), name))
    defined = {m.group(1) for m in _M4_DEFINITION.finditer(code)}
    if defined:
        bare = r"(?<![\w$\[`])(?:" + "|".join(sorted(map(re.escape, defined))) + r")(?![\w('\]])"
        found_shapes += [(m.start(), "call", "bare", set(), m.group(0)) for m in re.finditer(bare, code)]
    shapes: list[Shape] = []
    for at, kind, head, features, name in sorted(found_shapes, key=lambda f: f[0]):
        here = code.count("\n", 0, at) + 1
        family = import_shape(name) if kind == "import" else shape_family(lines[here - 1], name)
        shapes.append(Shape(_key(kind, head, features), family, here))
    return shapes


# ---- ABAP and LiveCode (#10127) ----------------------------------------------------------------
# Read lexically (GRAMMARLESS): no grammar is pinned for either.
_ABAP_LEXICAL = re.compile(
    r"""(?P<comment>^\*[^\n]*|"[^\n]*)|(?P<template>\|(?:\\.|\{[^{}\n]*\}|[^|\\{}\n])*\|)|(?P<string>'[^'\n]*'|`[^`\n]*`)""",
    re.M,
)
_ABAP_STATEMENT = r"(?:^|(?<=\.))[ \t]*"
_ABAP_INCLUDE = re.compile(
    _ABAP_STATEMENT + r"(?P<verb>INCLUDE|TYPE-POOLS)(?![\w-])[ \t]*(?P<chain>:)?\s*(?P<body>[^.]*)\.", re.I | re.M
)
_ABAP_PERFORM = re.compile(_ABAP_STATEMENT + r"PERFORM(?![\w-])[ \t]*(?P<chain>:)?\s*(?P<body>[^.]*)\.", re.I | re.M)
_ABAP_CALL = re.compile(r"(?<![\w-])CALL\s+(?P<verb>FUNCTION|METHOD|TRANSACTION)\s+(?P<target>'[^'\n]*'|[^\s.]+)", re.I)
_ABAP_MEMBER = re.compile(r"(?P<recv>[\w/]+|\))(?P<arrow>->|=>)(?P<name>(?:[\w/]+~)?[\w/]+)\((?=[\s)])")
_ABAP_BARE = re.compile(r"(?<![\w/>~\-<])(?P<name>[A-Za-z_/][\w/]*)\((?=[\s)])")
_ABAP_NEW = re.compile(r"(?<![\w-])NEW\s+(?P<name>[A-Za-z_/][\w/]*)\(", re.I)
# An operator, aggregate or built-in function written like a call, and the words whose operand is a type.
_ABAP_NOT_METHODS = frozenset(
    "abs ceil floor frac sign trunc lines strlen xstrlen numofchar condense concat_lines_of shift_left shift_right "
    "substring substring_after substring_before replace to_upper to_lower to_mixed from_mixed contains matches "
    "match find count sum avg min max nmin nmax boolc boolx xsdbool line_exists line_index value conv new cast ref "
    "cond switch corresponding exact reduce filter data field-symbol and or not coalesce".split()
)
_ABAP_TYPED = re.compile(r"(?i)(?<![\w-])(?:VALUE|CONV|NEW|CAST|REF|COND|SWITCH|CORRESPONDING|EXACT|REDUCE|FILTER)\s+$")


def _abap_blank(match: re.Match) -> str:
    """Comments and literals as blanks; the expressions inside a `|...{ }...|` template stay code."""
    if not match.group("template"):
        return _blanked(match)
    kept = list(_blanked(match))
    for inner in re.finditer(r"\{([^{}\n]*)\}", match.group(0)):
        kept[inner.start(1) : inner.end(1)] = inner.group(1)
    return "".join(kept)


def abap_shapes(source: bytes) -> list[Shape]:
    """`INCLUDE` / `TYPE-POOLS`, `PERFORM`, the `CALL` statements, `->` / `=>` / bare method calls and `NEW`."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    text = decode_bytes(source).replace("\r", "")
    code = _ABAP_LEXICAL.sub(_abap_blank, text)
    lines = text.split("\n")
    # The statements that read a literal name need it back: same offsets, comments still blank.
    quoted = _ABAP_LEXICAL.sub(lambda m: m.group(0) if m.group("string") else _abap_blank(m), text)
    found: list[tuple[int, str, str, set[str], str]] = []  # (offset, kind, head, features, name or token)
    for statement in _ABAP_INCLUDE.finditer(code):
        verb = statement.group("verb").lower()
        for part in re.finditer(r"[^,]+", statement.group("body")):
            words = part.group(0).split()
            if not words or (verb == "include" and words[0].upper() in ("TYPE", "STRUCTURE")):
                continue
            features = {"chain"} if statement.group("chain") else set()
            if words[0].startswith("/"):
                features.add("namespace")
            if [w.upper() for w in words[1:3]] == ["IF", "FOUND"]:
                features.add("if-found")
            found.append((statement.start("body") + part.start(), "import", verb, features, words[0]))
    for statement in _ABAP_PERFORM.finditer(code):
        for part in re.finditer(r"[^,]+", statement.group("body")):
            form = re.match(r"\s*([A-Za-z_/][\w/]*)(\()?", part.group(0))
            if not form:
                continue  # `PERFORM (name)`: the source writes no callee
            features = {"chain"} if statement.group("chain") else set()
            if form.group(2):
                features.add("external")
            if re.search(r"(?i)\bIN\s+PROGRAM\b", part.group(0)):
                features.add("in-program")
            found.append(
                (statement.start("body") + part.start() + form.start(1), "call", "perform", features, form.group(1))
            )
    for call in _ABAP_CALL.finditer(quoted):
        if not code[call.start() : call.start() + 4].strip():
            continue  # written inside a literal
        verb, target = call.group("verb").lower(), call.group("target")
        if verb == "method":
            features = {"static"} if "=>" in target else {"instance"} if "->" in target else {"bare"}
            name = re.split(r"->|=>|~", target)[-1].split("(")[0]
        else:
            features = {"literal"} if target.startswith("'") else {"variable"}
            name = target.strip("'")
        if re.fullmatch(r"[\w/]+", name):
            found.append((call.start(), "call", f"call-{verb}", features, name))
    for call in _ABAP_MEMBER.finditer(code):
        if re.search(r"(?i)\bCALL\s+METHOD\s+$", code[: call.start()][-40:]):
            continue
        features = {"static"} if call.group("arrow") == "=>" else {"instance"}
        if call.group("recv").lower() in ("me", "super"):
            features = {call.group("recv").lower()}
        elif call.group("recv") == ")":
            features.add("chained")
        if "~" in call.group("name"):
            features.add("interface")
        found.append((call.start("name"), "call", "method", features, call.group("name").split("~")[-1]))
    for call in _ABAP_BARE.finditer(code):
        name = call.group("name")
        before = code[code.rfind("\n", 0, call.start()) + 1 : call.start()]
        if name.lower() in _ABAP_NOT_METHODS or _ABAP_TYPED.search(before):
            continue
        if re.search(r"(?i)\b(?:METHODS|METHOD|FORM|FUNCTION|MODULE|PERFORM)\s+$", before):
            continue
        found.append((call.start(), "call", "method", {"bare"}, name))
    for made in _ABAP_NEW.finditer(code):
        found.append((made.start(), "call", "new", set(), made.group("name")))
    shapes: list[Shape] = []
    for at, kind, head, features, name in sorted(found, key=lambda f: f[0]):
        here = code.count("\n", 0, at) + 1
        family = import_shape(name) if kind == "import" else shape_family(lines[here - 1], name)
        shapes.append(Shape(_key(kind, head, features), family, here))
    return shapes


_LIVECODE_LEXICAL = re.compile(r'(?P<string>"[^"\n]*")|/\*.*?\*/|(?:--|//|#)[^\n]*', re.S)
_LIVECODE_LINE_COMMENT = re.compile(r'(?P<string>"[^"\n]*")|/\*(?s:.*?)\*/|(?:--|//|#)[^\n]*')
_LIVECODE_IMPORT = re.compile(
    r"""^[ \t]*(?P<verb>start[ \t]+using|require|include|use)[ \t]+(?:(?P<what>stack|behavior)[ \t]+)?"""
    r"""(?P<token>"[^"\n]+"|[^"\s]+)""",
    re.I | re.M,
)
_LIVECODE_COMMAND = re.compile(
    r"(?:^|(?P<sep>;)|\b(?P<branch>then|else)\b)[ \t]*(?P<name>[A-Za-z_][\w-]*)"
    r"(?![\w.(\[:-])(?![ \t]*(?:=|\())",
    re.I | re.M,
)
_LIVECODE_FUNCTION = re.compile(r"(?<![\w.$-])(?P<name>[A-Za-z_]\w*)[ \t]*(?<![ \t])\(")
_LIVECODE_DISPATCH = re.compile(
    r"(?:^|;|\b(?:then|else)\b)[ \t]*(?P<verb>send|dispatch|call)[ \t]+(?P<function>function[ \t]+)?"
    r'(?P<target>"[^"\n]*"|[A-Za-z_]\w*)(?P<rest>[^\n]*)',
    re.I | re.M,
)
_LIVECODE_BYTECODE = re.compile(r"(?ims)^[ \t]*(?:begin[ \t]+)?bytecode[ \t]*$.*?^[ \t]*end[ \t]+bytecode\b")
_LIVECODE_DECLARED = re.compile(r"(?i)\b(?:on|command|function|getprop|setprop|handler|before|after|end)[ \t]+$")
# Control words, declarations and the engine's own commands and functions: written like a call, never one of ours.
_LIVECODE_WORDS = frozenset(
    "on end if then else repeat switch case break default try catch finally throw exit next pass return returns "
    "local global constant variable property metadata module library widget script handler foreign public private "
    "command function getprop setprop before after begin unsafe use require include start stop send dispatch call "
    "put set get add subtract multiply divide answer ask go open close read write seek create delete clone copy cut "
    "paste move show hide lock unlock wait do value sort filter replace split combine convert post load unload "
    "launch kill export import print play beep click type drag focus select find mark unmark reset save revert "
    "quit enable disable insert remove push pop log it me the there not and or is of in into to with for from by "
    "while until times each format abs round trunc random min max sum average length offset itemoffset lineoffset "
    "wordoffset keys extents matchtext matchchunk replacetext param params paramcount environment platform result "
    "shell merge date time seconds milliseconds ticks char chartonum numtochar toupper tolower upper lower "
    "md5digest base64encode base64decode urlencode urldecode exists numtobyte bytetonum numtocodepoint "
    "codepointtonum binaryencode binarydecode textencode textdecode files folders specialfolderpath uuid "
    "queryregistry compress decompress encrypt decrypt reverse accept syntax bytecode".split()
)


def livecode_shapes(source: bytes) -> list[Shape]:
    """`start using` / `require` / `include` / `use`, commands at the start of a statement, `name(...)` functions
    and `send` / `dispatch` / `call` by name."""
    from call_graph_resolution import shape_family
    from import_graph_accuracy import import_shape

    text = decode_bytes(source).replace("\r", "")
    lines = text.split("\n")
    quoted = _LIVECODE_LINE_COMMENT.sub(lambda m: m.group(0) if m.group("string") else _blanked(m), text)
    code = _LIVECODE_LEXICAL.sub(_blanked, quoted)
    code = _LIVECODE_BYTECODE.sub(_blanked, code)  # LCB assembler lines are opcodes, not commands
    found: list[tuple[int, str, str, set[str], str]] = []  # (offset, kind, head, features, name or token)
    for load in _LIVECODE_IMPORT.finditer(quoted):
        if not code[load.start("verb") : load.end("verb")].strip():
            continue  # written inside a block comment or a literal
        token = load.group("token")
        features = {"quoted"} if token.startswith('"') else {"expression"} if token.startswith("(") else {"unquoted"}
        if load.group("what"):
            features.add(load.group("what").lower())
        verb = "-".join(load.group("verb").lower().split())
        found.append((load.start("verb"), "import", verb, features, token.strip('"')))
    for call in _LIVECODE_COMMAND.finditer(code):
        name = call.group("name")
        line_start = code.rfind("\n", 0, call.start("name")) + 1
        if name.lower() in _LIVECODE_WORDS or code[:line_start].rstrip().endswith("\\"):
            continue
        features = {"after-then"} if call.group("branch") else {"after-semicolon"} if call.group("sep") else set()
        found.append((call.start("name"), "call", "command", features, name))
    for call in _LIVECODE_FUNCTION.finditer(code):
        name = call.group("name")
        line_start = code.rfind("\n", 0, call.start()) + 1
        if name.lower() in _LIVECODE_WORDS or _LIVECODE_DECLARED.search(code[line_start : call.start()]):
            continue
        found.append((call.start(), "call", "function", set(), name))
    for sent in _LIVECODE_DISPATCH.finditer(quoted):
        if not code[sent.start("verb") : sent.end("verb")].strip():
            continue
        target, rest = sent.group("target"), sent.group("rest")
        features = {"literal"} if target.startswith('"') else {"variable"}
        if sent.group("function"):
            features.add("function")
        if re.search(r"(?i)\bto[ \t]", rest):
            features.add("to")
        if re.search(r"(?i)\bin[ \t]+\S+[ \t]+(?:seconds?|secs?|milliseconds?|ticks?)\b", rest):
            features.add("delayed")
        name = (target.strip('"').split() or [""])[0]
        if name:
            found.append((sent.start("verb"), "call", sent.group("verb").lower(), features, name))
    shapes: list[Shape] = []
    for at, kind, head, features, name in sorted(found, key=lambda f: f[0]):
        here = code.count("\n", 0, at) + 1
        family = import_shape(name) if kind == "import" else shape_family(lines[here - 1], name)
        shapes.append(Shape(_key(kind, head, features), family, here))
    return shapes


# ---- HLO and MLIR (#10127) ----------------------------------------------------------------------
# Compiler IR text, read lexically (GRAMMARLESS: the pack has no HLO grammar, and a key must not move with its MLIR one).
# Neither loads a file, so there are calls only.
_HLO_LEXICAL = re.compile(r'(?P<string>"(?:\\.|[^"\\\n])*")|//[^\n]*|/\*.*?\*/', re.S)
_MLIR_LEXICAL = re.compile(r'(?P<string>"(?:\\.|[^"\\\n])*")|//[^\n]*')
# The attributes that name a computation: one name, or a braced list of them.
_HLO_ATTRIBUTE = re.compile(
    r"(?<![\w.%-])(?P<attr>to_apply|calls|condition|body|true_computation|false_computation|branch_computations|"
    r"called_computations|select|scatter)[ \t]*=[ \t]*(?:\{(?P<names>[^{}]*)\}|(?P<name>%?[A-Za-z_][\w.-]*))"
)
_HLO_TARGET = re.compile(r'(?<![\w.%-])(?P<attr>custom_call_target)[ \t]*=[ \t]*"(?P<name>[^"\n]*)"')
_MLIR_SYMBOL = r'@(?:"[^"\n]*"|[\w$.-]+)'
_MLIR_CALL = re.compile(
    r"(?<![\w.$@%#!^-])(?P<op>(?:[A-Za-z_]\w*\.)?(?:call_indirect|call_opaque|call|invoke|launch_func|FunctionCall)"
    r"|transform\.include)(?![\w.$-])(?:[ \t]+(?:fastcc|coldcc|ccc|tail|musttail|notail))*[ \t]+"
    rf'(?P<target>{_MLIR_SYMBOL}(?:::{_MLIR_SYMBOL})*|%[\w$.#-]+|"[^"\n]*")'
)
# The generic form writes the op as a string and the callee as an attribute.
_MLIR_GENERIC = re.compile(
    r'(?<![\\\w])"(?P<op>(?:func|llvm|async)\.call)"[ \t]*\([^()\n]{0,400}\)[^\n]{0,400}?\bcallee[ \t]*=[ \t]*'
    rf"(?P<target>{_MLIR_SYMBOL})"
)


def _ir_text(source: bytes, lexical: re.Pattern) -> tuple[str, str]:
    """The source with its comments blanked, and with its strings blanked too; offsets hold in both."""
    text = decode_bytes(source).replace("\r", "")
    quoted = lexical.sub(lambda m: m.group(0) if m.group("string") else _blanked(m), text)
    return quoted, lexical.sub(_blanked, text)


def _ir_shapes(source: bytes, found: list[tuple[int, str, set[str], str]]) -> list[Shape]:
    from call_graph_resolution import shape_family

    lines = decode_bytes(source).replace("\r", "").split("\n")
    shapes: list[Shape] = []
    for at, head, features, name in sorted(found, key=lambda f: f[0]):
        shapes.append(Shape(_key("call", head, features), shape_family(lines[at], name), at + 1))
    return shapes


def hlo_shapes(source: bytes) -> list[Shape]:
    """The computation attributes (`to_apply=`, `calls=`, `condition=`, ...) and `custom_call_target="..."`."""
    quoted, code = _ir_text(source, _HLO_LEXICAL)
    found: list[tuple[int, str, set[str], str]] = []  # (line index, head, features, callee)
    for use in _HLO_ATTRIBUTE.finditer(code):
        head = use.group("attr").replace("_", "-")
        group = "names" if use.group("names") is not None else "name"
        for name in re.finditer(r"%?[A-Za-z_][\w.-]*", use.group(group)):
            features = {"list"} if group == "names" else set()
            if name.group(0).startswith("%"):
                features.add("percent")
            at = code.count("\n", 0, use.start(group) + name.start())
            found.append((at, head, features, name.group(0).lstrip("%")))
    for target in _HLO_TARGET.finditer(quoted):
        if code[target.start("attr") : target.end("attr")].strip():  # not written inside a string
            at = code.count("\n", 0, target.start())
            found.append((at, "custom-call-target", {"string"}, target.group("name")))
    return _ir_shapes(source, found)


def mlir_shapes(source: bytes) -> list[Shape]:
    """`call` and the dialect call ops (`func.call`, `llvm.call`, `gpu.launch_func`, ...), in the custom and the
    generic form. `func.constant @f` takes a reference and is no call."""
    quoted, code = _ir_text(source, _MLIR_LEXICAL)
    found: list[tuple[int, str, set[str], str]] = []
    for call in _MLIR_CALL.finditer(quoted):
        if not code[call.start("op") : call.end("op")].strip():
            continue  # written inside a string
        target = call.group("target")
        symbols = re.findall(_MLIR_SYMBOL, target) if target.startswith("@") else []
        if symbols:
            features = {"nested"} if len(symbols) > 1 else set()
            if '"' in symbols[-1]:
                features.add("quoted")
            name = symbols[-1][1:].strip('"')
        else:
            features = {"indirect"} if target.startswith("%") else {"string"}
            name = target.strip('"')
        at = code.count("\n", 0, call.start("op"))
        found.append((at, call.group("op").replace("_", "-"), features, name))
    for call in _MLIR_GENERIC.finditer(quoted):
        at = code.count("\n", 0, call.start())
        found.append((at, call.group("op"), {"generic"}, call.group("target")[1:].strip('"')))
    return _ir_shapes(source, found)


EXTRACTORS: dict[str, tuple[tuple[str, ...], Callable[[bytes], list[Shape]]]] = {
    "python": ((".py",), python_shapes),
    "javascript": ((".js", ".jsx", ".mjs", ".cjs"), javascript_shapes),
    "typescript": ((".ts", ".tsx", ".mts", ".cts"), typescript_shapes),
    "ruby": ((".rb", ".rake", ".gemspec", ".ru"), ruby_shapes),
    "go": ((".go",), go_shapes),
    "java": ((".java",), java_shapes),
    "rust": ((".rs",), rust_shapes),
    "php": ((".php", ".phtml"), php_shapes),
    "c": ((".c", ".h"), c_shapes),
    "cpp": ((".cc", ".cpp", ".cxx", ".hpp", ".hh", ".hxx", ".inl", ".ipp", ".tcc"), cpp_shapes),
    "objective-c": ((".m", ".mm", ".h"), objc_shapes),
    "csharp": ((".cs",), csharp_shapes),
    "kotlin": ((".kt", ".kts"), kotlin_shapes),
    "swift": ((".swift",), swift_shapes),
    "scala": ((".scala", ".sc"), scala_shapes),
    "lua": ((".lua",), lua_shapes),
    "dart": ((".dart",), dart_shapes),
    "zig": ((".zig",), zig_shapes),
    "perl": ((".pl", ".pm", ".t", ".plx", ".cgi"), perl_shapes),
    "scheme": ((".scm", ".ss", ".sld", ".sls", ".sps", ".sch"), scheme_shapes),
    "shell": ((".sh", ".bash", ".zsh", ".bats"), shell_shapes),
    "solidity": ((".sol",), solidity_shapes),
    "powershell": ((".ps1", ".psm1"), powershell_shapes),
    "tcl": ((".tcl", ".itcl", ".tm"), tcl_shapes),
    "fortran": (
        (".f", ".F", ".f90", ".F90", ".f77", ".for", ".fpp", ".f95", ".f03", ".f08", ".f18", ".ftn"),
        fortran_shapes,
    ),
    "apex": ((".cls", ".trigger"), apex_shapes),
    "haskell": ((".hs", ".lhs", ".hsc"), haskell_shapes),
    "elixir": ((".ex", ".exs"), elixir_shapes),
    "erlang": ((".erl", ".hrl", ".escript"), erlang_shapes),
    "julia": ((".jl",), julia_shapes),
    "ocaml": ((".ml", ".mli"), ocaml_shapes),
    "fsharp": ((".fs", ".fsi", ".fsx"), fsharp_shapes),
    "r": ((".r", ".R"), r_shapes),
    "groovy": ((".groovy", ".gradle"), groovy_shapes),
    "crystal": ((".cr",), crystal_shapes),
    "matlab": ((".m",), matlab_shapes),
    "ada": ((".adb", ".ads", ".ada"), ada_shapes),
    "html": (_HTML_SUFFIXES, html_shapes),
    "css": (_CSS_SUFFIXES, css_shapes),
    "hcl": ((".tf", ".tfvars", ".hcl"), hcl_shapes),
    "makefile": (_MAKE_SUFFIXES, makefile_shapes),
    "dockerfile": (_DKR_SUFFIXES, dockerfile_shapes),
    "batch": (_BAT_SUFFIXES, batch_shapes),
    "cobol": ((".cbl", ".cob", ".cpy", ".CBL", ".COB", ".CPY"), cobol_shapes),
    "nim": ((".nim", ".nims", ".nimble"), nim_shapes),
    "jcl": (
        mainframe.JCL_SUFFIXES,
        lambda source: [Shape(x.key, x.family, x.line) for x in mainframe.jcl_shapes(source)],
    ),
    "rexx": (
        mainframe.REXX_SUFFIXES,
        lambda source: [Shape(x.key, x.family, x.line) for x in mainframe.rexx_shapes(source)],
    ),
    "pli": (
        mainframe.PLI_SUFFIXES,
        lambda source: [Shape(x.key, x.family, x.line) for x in mainframe.pli_shapes(source)],
    ),
    "hlasm": (
        mainframe.HLASM_SUFFIXES,
        lambda source: [Shape(x.key, x.family, x.line) for x in mainframe.hlasm_shapes(source)],
    ),
    "bms": (
        mainframe.BMS_SUFFIXES,
        lambda source: [Shape(x.key, x.family, x.line) for x in mainframe.bms_shapes(source)],
    ),
    "csd": (
        mainframe.CSD_SUFFIXES,
        lambda source: [Shape(x.key, x.family, x.line) for x in mainframe.csd_shapes(source)],
    ),
    "db2_sql": (
        mainframe.SQL_SUFFIXES,
        lambda source: [Shape(x.key, x.family, x.line) for x in mainframe.db2_sql_shapes(source)],
    ),
    "postgresql": (
        mainframe.POSTGRESQL_SUFFIXES,
        lambda source: [Shape(x.key, x.family, x.line) for x in mainframe.postgresql_shapes(source)],
    ),
    "sqlite": (
        mainframe.SQL_SUFFIXES,
        lambda source: [Shape(x.key, x.family, x.line) for x in mainframe.sqlite_shapes(source)],
    ),
    "clist": (_CLIST_SUFFIXES, clist_shapes),
    "easytrieve": (_EZT_SUFFIXES, easytrieve_shapes),
    "assembly": (_ASM_SUFFIXES, assembly_shapes),
    "agc_assembly": ((".agc",), agc_shapes),
    "yacc": (_YACC_SUFFIXES, yacc_shapes),
    "acs": ((".acs",), acs_shapes),
    "zscript": ((".zs",), zscript_shapes),
    "m4": ((".m4", ".at", ".ac"), m4_shapes),
    "abap": ((".abap",), abap_shapes),
    "livecode": ((".lc", ".livecodescript", ".lcb", ".livecode"), livecode_shapes),
    "yaml": ((".yml", ".yaml"), yaml_shapes),
    "markdown": ((".md", ".markdown", ".mdown", ".mkd", ".mdx", ".adoc", ".asciidoc"), markdown_shapes),
    "hlo": ((".hlo",), hlo_shapes),
    "mlir": ((".mlir",), mlir_shapes),
    "glsl": ((".glsl", ".vert", ".frag", ".geom", ".comp", ".fp", ".vp"), glsl_shapes),
    "embedded_python": ((".py",), python_shapes),
}
# The engine routes a file to these by its content, not its suffix, which another language owns: a mine of a mixed pool
# by suffix would count that language's files twice, so it takes them only when named.
PROFILE_ROUTED = frozenset({"embedded_python"})
# Read without a tree-sitter grammar (the pack has none for JCL, REXX, PL/I, HLASM, BMS or CSD, and its SQL one is not
# Db2 SQL PL, nor PL/pgSQL bodies or the psql and sqlite3 client commands: graph_shape_mainframe.py reads them; batch, CLIST and Easytrieve are read line by line, so their keys do
# not move with the pack), so
# the tags.scm and head-token cross-checks and the recorded report skip these; their own tests test their keys.
GRAMMARLESS = frozenset(
    {"batch", "bms", "clist", "csd", "db2_sql", "easytrieve", "hlasm", "jcl", "pli", "postgresql", "rexx", "sqlite"}
    | {"agc_assembly", "assembly", "yacc"}
    | {"markdown", "yaml"}
    | {"acs", "m4", "zscript"}
    | {"abap", "livecode"}
    | {"hlo", "mlir"}
)
# Read by a grammar, but no pinned corpus holds a file of it (language-crucible's `data/dockerfile` is Go source and it
# has no `data/glsl`): the recorded report has no section for it, and any other language with no pinned file still fails
# the write.
UNPINNED = frozenset({"dockerfile", "glsl"})


# ------------------------------------------------------------------------------------------------ tags.scm

# The pack's TypeScript query only adds to the JavaScript one. No query captures an import statement.
TAGS_QUERIES = {
    "python": ("python",),
    "embedded_python": ("python",),
    "javascript": ("javascript",),
    "typescript": ("javascript", "typescript"),
    "ruby": ("ruby",),
    "go": ("go",),
    "java": ("java",),
    "rust": ("rust",),
    "php": ("php",),
    "lua": ("lua",),
    "apex": ("apex",),
    "elixir": ("elixir",),
}
_TAGS_CALLS = ("reference.call", "reference.class")  # not reference.type / reference.implementation: no call


@cache
def _compiled_query(grammar: str, text: str) -> Any:
    """Compiled once: it costs far more than matching one file, and a catalog holds hundreds of files."""
    import tree_sitter
    import tree_sitter_language_pack

    return tree_sitter.Query(tree_sitter_language_pack.get_language(grammar), text)


def tags_references(source: bytes, lang: str) -> list[Any]:
    """The call nodes the grammar's `tags.scm` captures, each once, in source order."""
    import tree_sitter
    import tree_sitter_language_pack

    root, grammar = _parse(source, _GRAMMARS.get(lang, lang))
    queries = [tree_sitter_language_pack.get_tags_query(name) for name in TAGS_QUERIES[lang]]
    if lang == "typescript" and "(call_expression" in queries[-1]:
        queries = queries[-1:]  # pack 1.28: self-contained, and the JavaScript one no longer compiles for TypeScript
    text = "\n".join(queries)
    found: dict[tuple[int, int], Any] = {}
    for _, captures in tree_sitter.QueryCursor(_compiled_query(grammar, text)).matches(root):
        for capture in _TAGS_CALLS:
            for node in captures.get(capture, []):
                parent = node.parent  # the JavaScript query captures a member call's arguments (or template)
                if parent is not None and parent.child_by_field_name("arguments") == node:
                    node = parent
                found[_span(node)] = node
    return [found[span] for span in sorted(found)]


def _tags_key(node: Any) -> str:
    """The structure of a reference the extractor has no shape for: node types, never a name."""
    for field in ("function", "constructor", "method"):
        callee = node.child_by_field_name(field)
        if callee is not None:
            return f"{node.type}/{callee.type}"
    return node.type


def _skip_reason(node: Any, lang: str) -> str:
    """Why the extractor drops this reference on purpose, or UNSEEN."""
    # pack 1.28's queries capture superclasses as `reference.class`
    if node.type in ("class_heritage", "extends_clause", "superclass", "class_declaration") or (
        lang in ("python", "embedded_python")
        and node.type == "argument_list"
        and node.parent.type == "class_definition"
    ):
        return "a superclass clause is not a call"
    if lang == "ruby":
        name = _text(node.child_by_field_name("method"))
        if name in _RB_KEYWORDS:
            return f"`{name}` is not counted as a call"
    if lang == "apex" and node.type == "local_variable_declaration":
        return "a declared variable's type is not a call"
    if lang == "elixir":
        ancestors: list[Any] = []
        parent = node.parent
        while parent is not None:
            ancestors.insert(0, parent)
            parent = parent.parent
        skipped = _ex_skipped(node, ancestors)
        if not skipped and _ex_target(node) in _EX_NOT_CALLS | _EX_LOADS:
            # the query's `@ignore` patterns name these, but a raw query run does not apply them
            skipped = "a directive, definer or special form, not a call"
        return skipped or "UNSEEN"
    return "UNSEEN"


def tags_check(paths: Iterable[Path], lang: str) -> tuple[Counter[str], Counter[tuple[str, str]]]:
    """(shape -> how many of its occurrences tags.scm captured, (structure, reason) -> unpaired references)."""
    extract = EXTRACTORS[lang][1]
    seen: Counter[str] = Counter()
    unpaired: Counter[tuple[str, str]] = Counter()
    if lang not in TAGS_QUERIES:
        return (
            seen,
            unpaired,
        )  # the grammar ships no call references in tags.scm (Scheme: no tags.scm; C: definitions only)
    for path in paths:
        source = path.read_bytes()
        shapes: dict[tuple[int, int], list[str]] = defaultdict(list)
        for shape in extract(source):
            if shape.span is not None:
                shapes[shape.span].append(shape.key)
        for node in tags_references(source, lang):
            keys = shapes.get(_span(node))
            if keys:
                seen[keys.pop(0)] += 1
            else:
                unpaired[_tags_key(node), _skip_reason(node, lang)] += 1
    return seen, unpaired


# ------------------------------------------------------------------------------------------------ tokens
# The second check for what no tags.scm captures: import statements and decorators without arguments. It reads the
# grammar's leaf tokens, not the node types the extractors switch on. Every head token has one shape of its own.

_HEAD_WORDS = {
    "python": frozenset({"import", "__import__", "import_module"}),
    "embedded_python": frozenset({"import", "__import__", "import_module"}),
    "glsl": frozenset({"#include"}),
    "javascript": frozenset({"import", "from", "require"}),
    "typescript": frozenset({"import", "from", "require"}),
    "ruby": _RB_LOADS | _RB_MIXINS,
    "go": frozenset({"import"}),
    "java": frozenset({"import"}),
    "rust": frozenset({"use", "mod", "extern"}),
    "c": frozenset({"#include"}),
    "cpp": frozenset({"#include"}),
    "objective-c": frozenset({"#import", "#include", "@import"}),
    "php": frozenset({"use", "include", "include_once", "require", "require_once"}),
    "csharp": frozenset({"using"}),
    "kotlin": frozenset({"import"}),
    "swift": frozenset({"import"}),
    "scala": frozenset({"import"}),
    "lua": _LUA_LOADS,
    "dart": _DART_DIRECTIVES,
    "zig": _ZIG_LOADS,
    "perl": _PERL_LOADS,
    "shell": _SH_LOADS,
    "powershell": _PS_LOADS,
    "solidity": frozenset({"import"}),
    "tcl": _TCL_LOADS,
    "fortran": frozenset({"use", "include", "#include", "submodule"}),
    "apex": frozenset({"forname"}),  # an annotation is metadata, never a decorator: `@` is not a head word
    "haskell": frozenset({"import"}),  # `@` is an as-pattern or a type argument, never a decorator
    "scheme": frozenset({"import", "use-modules", "define-module", "require", *_SCM_LOADS}),
    "elixir": _EX_LOADS,  # `@` is a module attribute, never a decorator
    "erlang": _ERL_HEAD_WORDS,  # the anonymous keyword leaf: an atom so spelled is named
    "julia": _JL_HEAD_WORDS,  # `@` calls a macro, never heads a decorator
    "fsharp": _FS_HEAD_WORDS,  # the anonymous `open` leaf
    "r": _R_LOADS,  # `@` is a slot access, never a decorator
    "groovy": _GV_LOADS,  # `@Annotation` is no import
    "html": frozenset(_HTML_LOADS),  # the start tag name; `@` is no HTML token
    "css": _CSS_LOADS,  # the at-keyword leaf
    "hcl": _HCL_LOADS,  # a `module` identifier; `@` is no HCL token
    "makefile": _MAKE_LOADS,  # `@` silences a recipe line, never a decorator
    "dockerfile": _DKR_LOADS,  # the keyword leaves; `@` starts a digest, never a decorator
    "cobol": _COB_LOADS,  # raw words; `@` is no COBOL token
    "ada": _ADA_LOADS,  # `@` is no Ada token
    "nim": _NIM_LOADS,  # `@` is the sequence-literal prefix, never a decorator
    "matlab": _MAT_LOADS,  # `@` is a function handle, never a decorator
    "crystal": _CR_LOADS,  # `@[Annotation]` is metadata, never a decorator here
    "ocaml": _ML_HEAD_WORDS,  # the anonymous keyword leaf; `@`, `[@` are attributes, never decorators here
}
# words that are a name, not a keyword: they head an import only as the thing called
_CALLED_WORDS = frozenset({"__import__", "import_module", "require"}) | _RB_LOADS | _RB_MIXINS | _LUA_LOADS


_GRAMMARS = {
    "embedded_python": "python",
    "shell": "bash",
    "objective-c": "objc",
    "css": "scss",
    "makefile": "make",
}  # where the grammar's name is not the language's


def head_tokens(source: bytes, lang: str) -> list[tuple[str, Any, list[Any]]]:
    """(word, leaf, its ancestors) for each token that can head an import or a decorator, in source order."""
    if lang == "cobol":
        return _cob_head_tokens(source)
    if lang == "powershell":
        source = _ps_source(source)
    if lang == "fortran":
        source = _ftn_source(source)
    if lang == "haskell":
        source = _hs_source(source)
    if lang == "css":
        source = _css_source(source)
    root, _ = _parse(source, _GRAMMARS.get(lang, lang))
    words = _HEAD_WORDS[lang]
    found = []
    for node, ancestors in _walk(root):
        if node.child_count or not ancestors:
            continue
        if lang == "powershell":
            word = _ps_head_word(node, ancestors)
            if word in words:
                found.append((word, node, ancestors))
            continue
        if lang == "shell":
            if node.type == "word" and _text(node) in words and _shell_runs(node, ancestors):
                found.append((_text(node), node, ancestors))
            continue
        if lang == "tcl":
            if node.type == "simple_word" and _text(node) in words and _tcl_runs(node, ancestors):
                found.append((_text(node), node, ancestors))
            continue
        if lang == "dockerfile":  # the instruction's keyword leaf only
            if not node.is_named and node.type in words:
                found.append((node.type, node, ancestors))
            continue
        if lang in ("ocaml", "fsharp"):  # the keyword leaf only: `open` and `include` are reserved words, never names
            if not node.is_named and node.type in words:
                found.append((node.type, node, ancestors))
            continue
        if lang == "haskell":  # the keyword leaf only: the declaration node has the same type name
            if not node.is_named and node.type in words:
                found.append((node.type, node, ancestors))
            continue
        if lang == "html":
            word = _text(node).lower()
            if word in words and _html_start_tag(node, ancestors):
                found.append((word, node, ancestors))
            continue
        if lang == "css":  # the keyword leaf, or the `at_keyword` an upper-cased spelling reads as
            word = _text(node).lower()
            if word in words and (node.type == "at_keyword" or not node.is_named):
                found.append((word, node, ancestors))
            continue
        if lang == "hcl":  # the identifier that heads a block: `module` as an attribute or a traversal is no block
            if node.type == "identifier" and _text(node) in words and ancestors[-1].type == "block":
                found.append((_text(node), node, ancestors))
            continue
        if lang == "makefile":  # the directive's leaf, or a name spelled like one
            if (not node.is_named or node.type == "word") and _text(node) in words:
                found.append((_text(node), node, ancestors))
            continue
        if lang == "ada":  # the keyword leaf only: `with` also heads an aspect, a type extension and a generic formal
            if not node.is_named and node.type in words:
                found.append((node.type, node, ancestors))
            continue
        if lang == "nim":  # the keyword leaf of a statement; `from x import y` is one import, headed by `from`
            if (
                node.type == "keyw"
                and _text(node) in words
                and not (_text(node) == "import" and ancestors[-2].type == "fromStmt")
            ):
                found.append((_text(node), node, ancestors))
            continue
        if lang == "matlab":  # `import` is the name of a command: a call named `import` is no leaf of that type
            if node.type == "command_name" and _text(node) in words:
                found.append((_text(node), node, ancestors))
            continue
        if lang == "elixir":  # the directive is an identifier: an `alias` node is a module name
            if node.type == "identifier" and _text(node) in words:
                found.append((_text(node), node, ancestors))
            continue
        if lang == "apex":  # case-blind, and only the loader's name
            if node.type == "identifier" and _text(node).lower() in words:
                found.append((_text(node).lower(), node, ancestors))
            continue
        if lang == "fortran":  # case-blind: a keyword leaf, or a name spelled like one
            word = _text(node).lower() if node.type == "identifier" or not node.is_named else ""
            if word in words:
                found.append((word, node, ancestors))
            continue
        if lang == "zig":  # a builtin's name is the head word, never a decorator
            if node.type == "builtin_identifier" and _text(node) in words:
                found.append((_text(node), node, ancestors))
            continue
        if node.is_named and node.type not in ("identifier", "import", "symbol"):
            continue  # a comment, a string's content, a property name
        word = _text(node) if node.is_named else node.type
        if word == "@" and lang not in (
            "ruby",
            "swift",
            "perl",
            "objective-c",
            "julia",
            "r",
            "crystal",
        ):  # Swift: attribute, Perl: sigil, ObjC: `@class`, Julia: a macro call
            found.append((word, node, ancestors))
            continue
        if word not in words:
            continue
        if lang == "scheme" and any(a.type in _SCM_UNREAD for a in ancestors):
            continue  # quoted data and `#;` datums are no code, like a comment
        parent = ancestors[-1].type
        if word == "from" and parent != "export_statement":
            continue  # an `import ... from` is headed by `import`; `yield from` and `raise from` load nothing
        if word == "require" and parent == "import_require_clause":
            continue  # `import x = require(...)` is headed by `import`
        found.append((word, node, ancestors))
    return sorted(found, key=lambda row: row[1].start_byte)


def _ps_head_word(node: Any, ancestors: list[Any]) -> str:
    """The load word a PowerShell leaf spells: a command's name, the dot operator, or a `#Requires -Modules`."""
    if node.type == "command_name" and ancestors[-1].type == "command":
        return _text(node).lower()
    if node.type == "." and ancestors[-1].type == "command_invokation_operator":
        return "."
    if node.type == "comment" and _PS_REQUIRES.match(_text(node)):
        return "#requires"
    return ""


def _ps_reason(word: str, ancestors: list[Any]) -> str:
    """Why a PowerShell load word names no file or module."""
    if word == "#requires":
        return "UNSEEN"  # the head word is matched only when it names a module
    command = ancestors[-2] if word == "." else ancestors[-1]
    if word == ".":
        name = next((c for c in command.children if c.type in ("command_name", "command_name_expr")), None)
        if name is None:
            return "no operand: no file is named"
        value = _ps_value(name)
        if value.type == "script_block_expression":
            return "a script block runs in the current scope: no file is loaded"
        target = _ps_target(value)
        if target is not None:
            return "UNSEEN" if target[0].lower().endswith(".ps1") else "the operand is no script file"
        return "the operand is an expression: no file is named"
    args = _ps_arguments(command)
    if word == "using":
        if not args or _text(args[0]).lower() not in ("assembly", "module", "namespace"):
            return "`using` is a name here, not a statement"
        operand = args[1] if len(args) > 1 else None
    else:
        operand = _ps_module_operand(command)[0]
    if operand is None:
        return "no operand: no module is named"
    return "the operand is an expression: no module is named" if _ps_target(operand) is None else "UNSEEN"


def _ftn_reason(word: str, node: Any, ancestors: list[Any]) -> str:
    """Why a Fortran load word names no module or file."""
    parent = ancestors[-1].type
    if parent == "end_submodule_statement":
        return "`end submodule` closes a unit, loads nothing"
    if any(a.type == "ERROR" for a in ancestors):
        return "inside a region the grammar could not parse"
    if node.type == "identifier" or parent == "identifier":
        return f"`{word}` is a name here, not a statement"
    return "UNSEEN"


def _shell_runs(node: Any, ancestors: list[Any]) -> bool:
    """Whether this word is run: the command's name, or what `command` / `builtin` runs."""
    parent = ancestors[-1]
    if parent.type == "command_name":
        return True
    if parent.type != "command":
        return False
    args = [c for c in parent.named_children if c.type != "variable_assignment"][1:]
    wrapper = _text(parent.child_by_field_name("name"))
    at = _shell_wrapped(wrapper, args) if wrapper in ("builtin", "command") else None
    return at is not None and args[at] == node


def _call_of(node: Any, ancestors: list[Any]) -> Any:
    """The call this name is the callee of, or None."""
    name, parent = node, ancestors[-1]
    if parent.type == "attribute" and parent.child_by_field_name("attribute") == node:
        name, parent = parent, ancestors[-2]
    if parent.type == "function_call":  # Lua: the callee is the first child
        return parent if parent.children and parent.children[0] == node else None
    if parent.type not in ("call", "call_expression"):
        return None
    return parent if name in (parent.child_by_field_name("function"), parent.child_by_field_name("method")) else None


def _scheme_reason(word: str, node: Any, ancestors: list[Any]) -> str:
    """Why a Scheme load word heads no import: it names something, or is an argument."""
    parent = ancestors[-1]
    if parent.type != "list" or parent.named_children[0] != node:
        return f"`{word}` is a name or an argument, not a form head"
    if len(ancestors) > 1 and ancestors[-2].type == "list" and _scm_head(ancestors[-2]) in _SCM_POSITIONAL:
        return "a signature or binding names it, it is no form"
    if any(a.type == "list" and _scm_head(a) in _SCM_OPAQUE for a in ancestors[:-1]):
        return "it sits inside an export list, a syntax-rules pattern or template, or a record form: data, no call"
    return "UNSEEN"


def _perl_reason(word: str, parent: Any) -> str:
    """Why a Perl `use`, `no`, `require` or `do` loads nothing the source names."""
    if parent.type == "use_version_statement":
        return "a version requirement loads no module"
    if parent.type == "do_expression":
        return "`do` runs a block: no file is loaded"
    target = parent.named_children[0] if parent.named_children else None
    if word in ("require", "do") and target is not None:
        if target.type == "filename" and target.named_children:
            target = target.named_children[0]
        if target.type in ("scalar", "func1op_call_expression", "binary_expression", "function_call_expression"):
            return "the operand is an expression: no module is named"
        if target.type == "interpolated_string_literal" and not _perl_literal(target):
            return "the string interpolates: no module is named"
        if target.type in ("number", "version"):
            return "a version requirement loads no module"
    return "UNSEEN"


def _ex_reason(word: str, node: Any, ancestors: list[Any]) -> str:
    """Why an Elixir `alias`, `import`, `require` or `use` loads nothing."""
    call = ancestors[-1]
    if call.type != "call" or call.child_by_field_name("target") != node:
        return f"`{word}` is a name here, not a directive"
    skipped = _ex_skipped(call, ancestors[:-1])
    if skipped:
        return skipped
    args = _ex_args(call)
    return "no operand: no module is named" if args is None or not args.named_children else "UNSEEN"


def _jl_called(node: Any, ancestors: list[Any]) -> bool:
    """Is this `include` leaf the thing a call calls, bare or qualified?"""
    callee, above = node, ancestors
    if above[-1].type == "field_expression" and above[-1].named_children[-1] == node:
        callee, above = above[-1], above[:-1]
    return above[-1].type == "call_expression" and above[-1].named_children[0] == callee


def _jl_reason(word: str, node: Any, ancestors: list[Any]) -> str:
    """Why a Julia `using`, `import` or `include` token loads nothing."""
    if any(a.type in _JL_QUOTES for a in ancestors):
        return "quoted code is data, not run"
    if word != "include":
        return "UNSEEN"
    if not _jl_called(node, ancestors):
        return "`include` is named, not called"
    at = -2 if ancestors[-1].type == "field_expression" else -1
    call = ancestors[at]
    if _jl_defines(call, ancestors[:at]):
        return "a method definition"
    arguments = next((c for c in call.named_children if c.type == "argument_list"), None)
    return "no operand: no file is named" if arguments is None or not arguments.named_children else "UNSEEN"


def _token_reason(word: str, node: Any, ancestors: list[Any], lang: str) -> str:
    """Why an unpaired token heads no import or decorator, or UNSEEN."""
    parent = ancestors[-1]
    if lang == "powershell":
        return _ps_reason(word, ancestors)
    if lang == "tcl":
        return _tcl_reason(node, ancestors)
    if lang == "fortran":
        return _ftn_reason(word, node, ancestors)
    if lang == "apex":
        return _apex_reason(node, parent)
    if lang == "elixir":
        return _ex_reason(word, node, ancestors)
    if lang == "julia":
        return _jl_reason(word, node, ancestors)
    if lang == "ocaml":
        return _ml_reason(node, parent)
    if lang == "fsharp":
        return _fs_reason(node, parent)
    if lang == "r":
        return _r_reason(word, node, ancestors)
    if lang == "groovy":
        return _gv_reason(word, node, ancestors)
    if lang == "ada":
        return _ada_reason(word, node, ancestors)
    if lang == "html":
        return _html_reason(word, ancestors)
    if lang == "css":
        return _css_reason(ancestors)
    if lang == "hcl":
        return _hcl_reason(node, ancestors)
    if lang == "makefile":
        return _make_reason(node, ancestors)
    if lang == "dockerfile":
        return _dkr_reason(word, ancestors)
    if lang == "cobol":
        return _cob_reason(node)
    if lang == "nim":
        return _nim_reason(word, node, ancestors)
    if lang == "matlab":
        return _mat_reason(node, ancestors)
    if lang == "crystal":
        return _cr_reason(word, node, ancestors)
    if lang == "haskell" and parent.type == "foreign_import":
        return "a foreign import binds a foreign symbol: it loads no module"
    if lang == "shell":
        command = ancestors[-2] if parent.type == "command_name" else parent
        after = [c for c in command.named_children if c.start_byte >= node.end_byte]
        if not after:
            return "no operand: no file is named"
        return "the operand is an expression: no file is named" if _shell_target(after[0]) is None else "UNSEEN"
    if lang == "zig":
        if _zig_literal(_zig_arguments(parent)) is None:
            return "the argument is not one string literal: no module is named"
        return "UNSEEN"
    if lang == "perl":
        return _perl_reason(word, parent)
    if word == "@" and lang == "dart":
        return "an annotation is metadata: it loads no module and is no call"
    if word == "@":
        return "UNSEEN" if parent.type == "decorator" else "`@` as an operator"
    if lang == "dart" and parent.type not in (
        "library_import",
        "library_export",
        "part_directive",
        "import_specification",
    ):
        return f"`{word}` is a name here, not a directive"
    if parent.type == "meta_property":
        return "`import.meta` loads no module"
    if parent.type == "import_alias":
        return "a namespace alias loads no module"
    if lang == "rust" and parent.type == "token_tree":
        return "a word inside a macro body is not parsed as code"
    if lang == "rust" and parent.type == "use_bounds":
        return "`use<..>` names captured generics, loads no module"
    if lang == "rust" and word == "mod" and parent.child_by_field_name("body") is not None:
        return "an inline module loads no file"
    if lang == "rust" and word == "extern" and parent.type != "extern_crate_declaration":
        return "`extern` ABI or block loads no crate"
    if lang in ("c", "cpp", "glsl", "objective-c") and parent.type == "ERROR":
        return "the grammar did not parse the directive (a syntax error in the file)"
    if lang == "php" and parent.type == "ERROR":
        return "the grammar did not parse the statement (a syntax error in the file)"
    if lang == "php" and parent.type == "anonymous_function_use_clause":
        return "a closure's `use (...)` binds variables, loads no file"
    if lang == "csharp" and parent.type == "ERROR":
        return "the grammar did not parse the statement (a syntax error in the file)"
    if lang == "csharp" and parent.type in ("using_statement", "local_declaration_statement"):
        return "a `using` statement or declaration disposes a resource, loads no file"
    if lang == "scheme":
        return _scheme_reason(word, node, ancestors)
    if lang in ("php", "c", "cpp", "csharp", "glsl", "objective-c", "erlang") or word not in _CALLED_WORDS:
        return "UNSEEN"  # a PHP include is a keyword, never a call
    call = _call_of(node, ancestors)
    if call is None:
        defines = parent.type in ("method", "singleton_method") and parent.child_by_field_name("name") == node
        return "a method definition" if defines else f"`{word}` is named, not called"
    if lang == "lua":
        given = next((c for c in call.named_children if c.type == "arguments"), None)
        if given is None or len(given.named_children) != 1 or given.named_children[0].type != "string":
            return "the argument is not one string literal: no module is named"
    if lang == "ruby":
        receiver = call.child_by_field_name("receiver")
        if receiver is not None and (word in _RB_MIXINS or _text(receiver) != "Kernel"):
            return "a method with a receiver, not a load or mixin"
        if word in _RB_MIXINS:
            arguments = call.child_by_field_name("arguments")
            given = arguments.named_children if arguments is not None else []
            if not given or given[0].type not in ("constant", "scope_resolution"):
                return "the mixin's argument is not a constant"
    return "UNSEEN"


def token_check(paths: Iterable[Path], lang: str) -> tuple[Counter[str], Counter[tuple[str, str]]]:
    """(shape -> how many of its occurrences a token confirmed, (structure, reason) -> unpaired tokens)."""
    extract = EXTRACTORS[lang][1]
    seen: Counter[str] = Counter()
    unpaired: Counter[tuple[str, str]] = Counter()
    for path in paths:
        source = path.read_bytes()
        free: dict[str, list[tuple[tuple[int, int], str]]] = {"import": [], "decorator": []}
        for shape in extract(source):
            if shape.anchor is not None:
                free[shape.key.partition(":")[0]].append((shape.anchor, shape.key))
        for word, node, ancestors in head_tokens(source, lang):
            anchors = free["decorator" if word == "@" else "import"]
            # a name that is not called heads nothing: it must not take the anchor of the statement around it
            heads = (
                lang
                in (
                    "php",
                    "scheme",
                    "perl",
                    "tcl",
                    "fortran",
                    "erlang",
                    "ocaml",
                    "fsharp",
                    "nim",
                    "cobol",
                    "makefile",
                    "dockerfile",
                )  # `include` is a Ruby mixin word too
                or word not in _CALLED_WORDS
                or _call_of(node, ancestors) is not None
                or (lang == "julia" and _jl_called(node, ancestors))
                # Elixir names the callee `target`
                or (lang == "elixir" and ancestors[-1].child_by_field_name("target") == node)
            )
            if lang == "r":  # a load word that is only named heads nothing
                heads = _r_called(node, ancestors)
            if lang == "groovy":
                heads = _gv_loads(source, node, ancestors, word)
            if lang == "crystal":
                heads = _cr_loads(node, ancestors)
            around = [a for a in anchors if heads and a[0][0] <= node.start_byte and node.end_byte <= a[0][1]]
            if around:
                best = min(around, key=lambda a: a[0][1] - a[0][0])
                anchors.remove(best)
                seen[best[1]] += 1
            else:
                unpaired[f"{word}/{ancestors[-1].type}", _token_reason(word, node, ancestors, lang)] += 1
    return seen, unpaired


# ------------------------------------------------------------------------------------------------ pinned corpora


class Corpus(NamedTuple):
    name: str  # `repo@ref`, never a path
    checkout: Path
    subdir: str


def pinned_corpora(lang: str) -> list[Corpus]:
    """The pinned local checkouts that hold `lang` source. Refuses a missing, off-pin or modified one."""
    import import_graph_accuracy

    entry = crucible_pins.pin_of("language", crucible_pins.manifest.MANIFEST)
    crucible = crucible_pins.checkout_path("language", entry)
    wanted = [("language-crucible", crucible, f"data/{lang}", entry["ref"])]
    root = os.environ.get("IMPORT_GRAPH_CORPUS_PATH")
    corpus = Path(root) if root else crucible_pins.primary_checkout().parent / "import-graph-corpus"
    for repo in import_graph_accuracy.load_manifest():
        if repo["language"] == lang:
            wanted.append((repo["repo"], import_graph_accuracy.repo_dir(corpus, repo), "", repo["commit"]))
    return [_pinned(*row) for row in wanted]


def _pinned(name: str, checkout: Path, subdir: str, ref: str) -> Corpus:
    if not crucible_pins.is_checkout(checkout) or not (checkout / subdir).is_dir():
        raise SystemExit(f"graph_shape_miner: {name}: no checkout of {subdir or 'it'} at {checkout}")
    want = crucible_pins.rev(checkout, ref)
    if want is None or want != crucible_pins.rev(checkout, "HEAD"):
        raise SystemExit(f"graph_shape_miner: {name}: {checkout} is not at its pin {ref}")
    if crucible_pins.tracked_dirty(checkout):
        raise SystemExit(f"graph_shape_miner: {name}: {checkout} has modified tracked files")
    return Corpus(f"{name}@{ref}", checkout, subdir)


def named_by(path: Path, suffixes: tuple[str, ...]) -> bool:
    """Whether an extractor reads this file: by its suffix, or by its whole name (`Makefile`)."""
    return path.suffix in suffixes or path.name in suffixes


def tracked_files(corpus: Corpus, suffixes: tuple[str, ...]) -> list[Path]:
    """The committed source files of a pinned corpus: an untracked file is not part of the pin."""
    listed = crucible_pins.git(corpus.checkout, "ls-files", "-z", "--", corpus.subdir or ".", check=True).stdout
    found = []
    for name in sorted(listed.split("\0")):
        path = corpus.checkout / name
        if named_by(path, suffixes) and not SKIP_DIRS & set(Path(name).parts):
            if path.is_file() and not path.is_symlink():
                found.append(path)
    return found


# ------------------------------------------------------------------------------------------------ report


def source_files(roots: list[Path], suffixes: tuple[str, ...]) -> Iterator[Path]:
    for root in roots:
        if root.is_file():
            yield root
            continue
        for path in sorted(root.rglob("*")):
            if named_by(path, suffixes) and path.is_file() and not SKIP_DIRS & set(path.relative_to(root).parts):
                yield path


def mine(roots: list[Path], lang: str) -> tuple[Counter[str], dict[str, Counter[str]], dict[str, list[str]]]:
    """(shape -> count, shape -> family counts, shape -> `file:line` examples)."""
    paths = list(source_files(roots, EXTRACTORS[lang][0]))
    with project_names(lang, paths):
        return mine_files(paths, lang)


PROJECT_NAMES: dict[str, Callable[[bytes], ProjectNames]] = {
    "ada": _ada_project_names,
    "fortran": _ftn_project_names,
    "pli": lambda source: ProjectNames(mainframe.pli_procedures(source), frozenset()),
}


def mine_files(paths: Iterable[Path], lang: str) -> tuple[Counter[str], dict[str, Counter[str]], dict[str, list[str]]]:
    extract = EXTRACTORS[lang][1]
    counts: Counter[str] = Counter()
    families: dict[str, Counter[str]] = defaultdict(Counter)
    examples: dict[str, list[str]] = defaultdict(list)
    for path in paths:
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


def tags_report(seen: Counter[str], unpaired: Counter[tuple[str, str]], title: str = "tags.scm call references") -> str:
    lines = [f"{title}: {sum(seen.values())} have a shape, {sum(unpaired.values())} do not"]
    for (structure, reason), count in sorted(unpaired.items(), key=lambda kv: (-kv[1], kv[0])):
        lines.append(f"{count:>7}  {structure:<44} {reason}")
    return "\n".join(lines)


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _unpaired_table(what: str, unpaired: Counter[tuple[str, str]]) -> list[str]:
    lines = ["", f"{what} with no shape: {sum(unpaired.values())}."]
    if unpaired:
        lines += ["", "| count | node structure | why |", "|---:|---|---|"]
        for (structure, reason), count in sorted(unpaired.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"| {count} | `{structure}` | {reason} |")
    return lines


def language_section(
    lang: str,
    names: list[str],
    files: int,
    counts: Counter[str],
    families: dict[str, Counter[str]],
    seen: Counter[str],
    unpaired: Counter[tuple[str, str]],
    tokens: Counter[str],
    loose: Counter[tuple[str, str]],
) -> str:
    """One language of the recorded report. No paths and no names from the source."""
    ids = covered_ids(lang)
    total = sum(counts.values())
    inside = sum(n for key, n in counts.items() if key in ids)
    uncovered = sum(1 for key in counts if key not in ids)
    lines = [
        f"## {lang}",
        "",
        "Source: " + ", ".join(f"`{name}`" for name in names) + f" ({files} files).",
        "",
        f"{len(counts)} shapes, {uncovered} uncovered; {inside} of {total} occurrences "
        f"({100 * inside / total if total else 0:.1f}%) have a catalog entry.",
        "",
        "| count | tags.scm | tokens | shape | family | catalog |",
        "|---:|---:|---:|---|---|---|",
    ]
    for key, count in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        family = min(families[key].items(), key=lambda kv: (-kv[1], kv[0]))[0]
        covered = ", ".join(ids.get(key, [])) or "**UNCOVERED**"
        lines.append(f"| {count} | {seen[key]} | {tokens[key]} | `{_cell(key)}` | {_cell(family)} | {covered} |")
    lines += _unpaired_table("tags.scm call references", unpaired)
    lines += _unpaired_table("Import and decorator tokens", loose)
    return "\n".join(lines) + "\n"


_REPORT_HEAD = """# Graph shapes in pinned source

<!-- Generated by `python tests/tools/graph_shape_miner.py --write docs/graph_shape_mining.md`. Do not edit. -->

Which import and call shapes the pinned local corpora write, by frequency, and which have no entry in the
[shape catalog](../tests/graph_shapes/README.md) (#3641 step 4). A shape key is structure only, never a name.

- **count**: occurrences found by the miner's walk of the grammar.
- **tags.scm**: how many of those the grammar's `tags.scm` query also captures. The four queries capture calls only: an
  import statement reads 0, and only a load written as a call can be captured.
- **tokens**: for imports and decorators, how many a head token of the grammar confirms (`import`, `from` of a re-export,
  `require` and the other load words, `@`). Calls read 0. A token with no shape is listed with why, or as `UNSEEN`.
  Both checks share the grammar's parse, so neither can show what the walk and the check both miss.
- **catalog**: the entries that pin the shape. `UNCOVERED` shapes are candidates for the next entries.

This is a small sample (language-crucible and the import-graph corpus repos), a snapshot at the pins below. The broad
external sample (The Stack v2 / Software Heritage) has **not** been mined. A count says how often a shape is written,
not whether the engine draws its edge.
"""


def write_report(target: Path) -> None:
    sections = [_REPORT_HEAD]
    for lang in (x for x in EXTRACTORS if x not in GRAMMARLESS | UNPINNED):  # parsed by a grammar, with pinned source
        corpora = pinned_corpora(lang)
        paths = [p for c in corpora for p in tracked_files(c, EXTRACTORS[lang][0])]
        if not paths:
            raise SystemExit(f"graph_shape_miner: no {lang} file in the pinned corpora")
        counts, families, _ = mine_files(paths, lang)
        seen, unpaired = tags_check(paths, lang)
        tokens, loose = token_check(paths, lang)
        names = [c.name for c in corpora]
        sections.append(language_section(lang, names, len(paths), counts, families, seen, unpaired, tokens, loose))
    target.write_text("\n".join(sections), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("roots", nargs="*", type=Path)
    parser.add_argument("--lang", default="python", choices=sorted(EXTRACTORS))
    parser.add_argument("--examples", type=int, default=0, help="file:line examples per shape")
    parser.add_argument("--uncovered", action="store_true", help="only shapes with no catalog entry")
    parser.add_argument("--tags", action="store_true", help="cross-check against tags.scm and tokens")
    parser.add_argument("--pinned", action="store_true", help="mine the pinned corpora instead of <dir>")
    parser.add_argument("--write", type=Path, help="record every language from the pinned corpora")
    args = parser.parse_args(argv)
    if args.roots and (args.pinned or args.write):
        parser.error("--pinned and --write take no <dir>")
    if args.write:
        write_report(args.write)
        return 0
    if not args.roots and not args.pinned:
        parser.error("give a <dir>, --pinned or --write")
    missing = [str(r) for r in args.roots if not r.exists()]
    if missing:
        parser.error(f"no such path: {', '.join(missing)}")
    suffixes = EXTRACTORS[args.lang][0]
    if args.pinned:
        paths = [p for c in pinned_corpora(args.lang) for p in tracked_files(c, suffixes)]
    else:
        paths = list(source_files(args.roots, suffixes))
    counts, families, examples = mine_files(paths, args.lang)
    print(report(counts, families, examples, covered_ids(args.lang), args.examples, args.uncovered))
    if args.tags or args.pinned:
        print(tags_report(*tags_check(paths, args.lang)))
        print(tags_report(*token_check(paths, args.lang), title="import and decorator tokens"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
