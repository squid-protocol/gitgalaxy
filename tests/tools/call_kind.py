#!/usr/bin/env python3
"""Call-kind classifier for the graph-shape miner (#11136): the callee name and the binding kind of every call site.

    python tests/tools/call_kind.py <file> [--lang python]

A site is `(callee, kind, reason, line, span)`. `span` is the byte span of the call node, the same span the miner's
`Shape.span` carries, so `graph_shape_miner.with_call_kinds` pairs the two. The callee comes from the call node's
function child (never from text search); the kind from the receiver's structure plus a per-file symbol table.

Kinds: static, object, chained, inherited, constructor, other. `other` always carries a reason: that is the
"unknown" share the accuracy audit reports; nothing is guessed to avoid it.

Precedence (first row that matches wins):
  1. `new X()` / a call to a same-file class / (Go) `NewT(...)`        -> constructor
  2. receiver is self / cls / this / super, or `super()` / `super(..)` -> inherited   (`this.f.m()` is object)
  3. receiver is itself a call (any line layout, through parentheses)  -> chained     (`a[i].m()` is object)
  4. receiver root is an import, alias, same-file type or package      -> static
  5. receiver is any other name, field path, subscript or literal      -> object
  6. bare name: a same-file declaration, or no class with an ancestor  -> static
     bare name not declared in a file whose class has an ancestor      -> inherited (reason: ancestor-method)
  7. anything the symbol table cannot decide                           -> other, with a reason

Decidable without type inference: whether a name is an import/alias/same-file type (static) or a local/parameter
(object). Not decidable: an imported lowercase name in JavaScript/TypeScript (module or instance?), a bare call whose
ancestor lives in another file (the heuristic in row 6 is the only signal), Go `NewT` (convention only: stated in the
reason). Languages here: python, java, javascript, typescript, go. Remaining (same table): C#, Rust, Kotlin, C++, PHP.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NamedTuple

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

KINDS = ("static", "object", "chained", "inherited", "constructor", "other")
LANGUAGES = ("python", "java", "javascript", "typescript", "go")


class CallSite(NamedTuple):
    callee: str
    kind: str
    reason: str
    line: int
    span: tuple[int, int]


def _text(node: Any) -> str:
    return node.text.decode("utf-8", "replace") if node is not None else ""


def _walk(node: Any) -> Iterator[Any]:
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def _parse(source: bytes, lang: str) -> Any:
    import tree_sitter_language_pack  # lazy: a test extra

    root = tree_sitter_language_pack.get_parser(lang).parse(source).root_node
    if lang == "typescript" and root.has_error:
        tsx = tree_sitter_language_pack.get_parser("tsx").parse(source).root_node
        if not tsx.has_error:
            return tsx
    return root


def _site(node: Any, callee: str, kind: str, reason: str = "") -> CallSite:
    return CallSite(callee, kind, reason, node.start_point[0] + 1, (node.start_byte, node.end_byte))


def _unwrap(node: Any) -> Any:
    """Through parentheses and await/non-null wrappers: `(await a.b()).c()` has a call receiver."""
    while node is not None and node.type in ("parenthesized_expression", "await_expression", "non_null_expression"):
        inner = node.named_children[0] if node.named_children else None
        if inner is None:
            break
        node = inner
    return node


# ------------------------------------------------------------------------------------------------ python


def _py_symbols(root: Any) -> dict[str, Any]:
    imports: set[str] = set()
    classes: set[str] = set()
    methods: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type == "import_statement":
            for name in node.children_by_field_name("name"):
                alias = name.child_by_field_name("alias")
                dotted = name.child_by_field_name("name") if name.type == "aliased_import" else name
                imports.add(_text(alias) if alias is not None else _text(dotted).split(".")[0])
        elif node.type == "import_from_statement":
            for name in node.children_by_field_name("name"):
                alias = name.child_by_field_name("alias")
                inner = name.child_by_field_name("name") if name.type == "aliased_import" else name
                imports.add(_text(alias) if alias is not None else _text(inner))
        elif node.type == "class_definition":
            classes.add(_text(node.child_by_field_name("name")))
            bases = node.child_by_field_name("superclasses")
            has_ancestor = has_ancestor or (bases is not None and bool(bases.named_children))
        elif node.type == "function_definition":
            methods.add(_text(node.child_by_field_name("name")))
    return {"imports": imports, "classes": classes, "declared": methods | classes, "ancestor": has_ancestor}


def _py_root(node: Any) -> Any:
    while node.type == "attribute":
        node = node.child_by_field_name("object")
    return node


def _py_sites(root: Any) -> list[CallSite]:
    table = _py_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type != "call":
            continue
        function = node.child_by_field_name("function")
        if function.type == "identifier":
            name = _text(function)
            if name in table["classes"]:
                found.append(_site(node, name, "constructor", "same-file-class"))
            elif name == "super":
                found.append(_site(node, name, "other", "super-lookup"))
            elif name in table["declared"] or name in table["imports"] or not table["ancestor"]:
                found.append(_site(node, name, "static"))
            else:
                found.append(_site(node, name, "inherited", "ancestor-method"))
            continue
        if function.type != "attribute":
            found.append(_site(node, "", "other", f"callee-{function.type}"))
            continue
        name = _text(function.child_by_field_name("attribute"))
        receiver = _unwrap(function.child_by_field_name("object"))
        if receiver.type == "call":
            head = receiver.child_by_field_name("function")
            kind = "inherited" if head is not None and _text(head) == "super" else "chained"
            found.append(_site(node, name, kind))
        elif receiver.type == "identifier":
            word = _text(receiver)
            if word in ("self", "cls"):
                found.append(_site(node, name, "inherited", "self"))
            elif word in table["imports"] or word in table["classes"]:
                found.append(_site(node, name, "static"))
            else:
                found.append(_site(node, name, "object"))
        elif receiver.type == "attribute":
            head = _py_root(receiver)
            if head.type == "identifier" and _text(head) in table["imports"]:
                found.append(_site(node, name, "static", "dotted-module"))
            elif head.type == "call":
                found.append(_site(node, name, "chained"))
            else:
                found.append(_site(node, name, "object"))
        elif receiver.type in ("subscript", "string", "list", "dictionary", "tuple", "set", "integer", "float"):
            found.append(_site(node, name, "object", f"receiver-{receiver.type}"))
        else:
            found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
    return found


# ------------------------------------------------------------------------------------------------ java

_JAVA_TYPES = {"class_declaration", "interface_declaration", "enum_declaration", "record_declaration"}


def _java_symbols(root: Any) -> dict[str, Any]:
    types: set[str] = set()
    variables: set[str] = set()
    methods: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type in _JAVA_TYPES:
            types.add(_text(node.child_by_field_name("name")))
            has_ancestor = has_ancestor or any(c.type in ("superclass", "super_interfaces") for c in node.children)
        elif node.type == "import_declaration":
            path = next((c for c in node.named_children if c.type in ("scoped_identifier", "identifier")), None)
            if path is not None and not any(c.type == "asterisk" for c in node.children):
                types.add(_text(path).rsplit(".", 1)[-1])
        elif node.type in ("variable_declarator", "formal_parameter", "catch_formal_parameter", "resource"):
            name = node.child_by_field_name("name")
            if name is not None:
                variables.add(_text(name))
        elif node.type == "method_declaration":
            methods.add(_text(node.child_by_field_name("name")))
    return {"types": types - variables, "variables": variables, "declared": methods, "ancestor": has_ancestor}


def _java_static_path(node: Any, table: dict[str, Any]) -> bool:
    """`pkg.sub.Type` as a receiver: every segment is a name and the last is a known or capitalised type."""
    segments: list[str] = []
    while node.type == "field_access":
        segments.append(_text(node.child_by_field_name("field")))
        node = node.child_by_field_name("object")
    if node.type != "identifier" or _text(node) in table["variables"]:
        return False
    return segments[0][:1].isupper() or segments[0] in table["types"]


def _java_sites(root: Any) -> list[CallSite]:
    table = _java_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type == "object_creation_expression":
            found.append(_site(node, _text(node.child_by_field_name("type")), "constructor", "new"))
        elif node.type == "explicit_constructor_invocation":
            found.append(
                _site(node, _text(node.child_by_field_name("constructor")) or "super", "inherited", "ctor-chain")
            )
        elif node.type == "method_invocation":
            name = _text(node.child_by_field_name("name"))
            receiver = node.child_by_field_name("object")
            if receiver is None:
                if name in table["declared"] or not table["ancestor"]:
                    found.append(_site(node, name, "static", "bare"))
                else:
                    found.append(_site(node, name, "inherited", "ancestor-method"))
                continue
            receiver = _unwrap(receiver)
            if receiver.type in ("this", "super"):
                found.append(_site(node, name, "inherited", receiver.type))
            elif receiver.type in ("method_invocation", "object_creation_expression"):
                found.append(_site(node, name, "chained"))
            elif receiver.type == "identifier":
                word = _text(receiver)
                if word in table["types"] or (word[:1].isupper() and word not in table["variables"]):
                    found.append(_site(node, name, "static", "type-or-capitalised"))
                else:
                    found.append(_site(node, name, "object"))
            elif receiver.type == "field_access":
                if _java_static_path(receiver, table):
                    found.append(_site(node, name, "static", "qualified-type"))
                else:
                    found.append(_site(node, name, "object"))
            elif receiver.type in ("array_access", "string_literal", "cast_expression"):
                found.append(_site(node, name, "object", f"receiver-{receiver.type}"))
            else:
                found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
    return found


# ---------------------------------------------------------------------------------------------- javascript, typescript


def _js_symbols(root: Any) -> dict[str, Any]:
    namespaces: set[str] = set()
    named: set[str] = set()
    classes: set[str] = set()
    variables: set[str] = set()
    declared: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type == "namespace_import":
            namespaces.update(_text(c) for c in node.named_children if c.type == "identifier")
        elif node.type == "import_clause":
            named.update(_text(c) for c in node.named_children if c.type == "identifier")
        elif node.type == "import_specifier":
            alias = node.child_by_field_name("alias") or node.child_by_field_name("name")
            named.add(_text(alias))
        elif node.type in ("class_declaration", "class", "abstract_class_declaration"):
            name = node.child_by_field_name("name")
            if name is not None:
                classes.add(_text(name))
            has_ancestor = has_ancestor or any(c.type == "class_heritage" for c in node.children)
        elif node.type == "variable_declarator":
            name = node.child_by_field_name("name")
            value = node.child_by_field_name("value")
            if name is not None and name.type == "identifier":
                if value is not None and value.type in ("arrow_function", "function_expression", "function"):
                    declared.add(_text(name))
                else:
                    variables.add(_text(name))
        elif node.type in ("function_declaration", "method_definition", "generator_function_declaration"):
            name = node.child_by_field_name("name")
            if name is not None:
                declared.add(_text(name))
        elif node.type in ("required_parameter", "optional_parameter", "catch_clause"):
            pattern = node.child_by_field_name("pattern") or node.child_by_field_name("parameter")
            if pattern is not None and pattern.type == "identifier":
                variables.add(_text(pattern))
    # a parameter list of plain identifiers (JavaScript) is not wrapped in required_parameter
    for node in _walk(root):
        if node.type == "formal_parameters":
            variables.update(_text(c) for c in node.named_children if c.type == "identifier")
    return {
        "namespaces": namespaces,
        "named": named - variables,
        "classes": classes,
        "variables": variables,
        "declared": declared | classes,
        "ancestor": has_ancestor,
    }


def _js_root(node: Any) -> Any:
    while node.type in ("member_expression", "subscript_expression"):
        node = node.child_by_field_name("object")
    return node


def _js_sites(root: Any) -> list[CallSite]:
    table = _js_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type == "new_expression":
            found.append(_site(node, _text(node.child_by_field_name("constructor")), "constructor", "new"))
            continue
        if node.type != "call_expression":
            continue
        function = _unwrap(node.child_by_field_name("function"))
        if function.type == "super":
            found.append(_site(node, "super", "inherited", "super-call"))
        elif function.type == "identifier":
            name = _text(function)
            if name in table["declared"] or name in table["named"] or not table["ancestor"]:
                found.append(_site(node, name, "static"))
            else:
                found.append(_site(node, name, "inherited", "ancestor-method"))
        elif function.type == "member_expression":
            name = _text(function.child_by_field_name("property"))
            receiver = _unwrap(function.child_by_field_name("object"))
            if receiver.type in ("this", "super"):
                found.append(_site(node, name, "inherited", receiver.type))
            elif receiver.type == "call_expression":
                found.append(_site(node, name, "chained"))
            elif receiver.type == "new_expression":
                found.append(_site(node, name, "chained", "new-receiver"))
            else:
                head = _js_root(receiver)
                word = _text(head)
                if head.type != "identifier":
                    if head.type in ("this", "super"):
                        found.append(_site(node, name, "object", "field-path"))
                    elif head.type == "call_expression":
                        found.append(_site(node, name, "chained", "call-rooted-path"))
                    else:
                        found.append(_site(node, name, "object", f"receiver-{head.type}"))
                elif word in table["variables"]:
                    found.append(_site(node, name, "object"))
                elif word in table["namespaces"] or word in table["classes"]:
                    found.append(_site(node, name, "static"))
                elif word in table["named"]:
                    if word[:1].isupper():
                        found.append(_site(node, name, "static", "imported-capitalised"))
                    else:
                        found.append(_site(node, name, "other", "imported-binding-kind-unknown"))
                elif word[:1].isupper() and receiver is head:
                    found.append(_site(node, name, "static", "global-capitalised"))
                else:
                    found.append(_site(node, name, "object", "unbound-or-global"))
        else:
            found.append(_site(node, "", "other", f"callee-{function.type}"))
    return found


# ------------------------------------------------------------------------------------------------ go


def _go_symbols(root: Any) -> dict[str, set[str]]:
    packages: set[str] = set()
    types: set[str] = set()
    for node in _walk(root):
        if node.type == "import_spec":
            path = _text(node.child_by_field_name("path")).strip('"`')
            alias = node.child_by_field_name("name")
            segment = path.rsplit("/", 1)[-1]
            if segment[:1] == "v" and segment[1:].isdigit() and "/" in path:
                segment = path.rsplit("/", 2)[-2]
            packages.add(_text(alias) if alias is not None else segment)
        elif node.type == "type_spec":
            types.add(_text(node.child_by_field_name("name")))
    return {"packages": packages, "types": types}


def _go_sites(root: Any) -> list[CallSite]:
    table = _go_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type != "call_expression":
            continue
        function = _unwrap(node.child_by_field_name("function"))
        if function.type == "identifier":
            name = _text(function)
            if name.startswith("New") and name[3:4].isupper():
                found.append(_site(node, name, "constructor", "go-New-convention"))
            elif name in table["types"]:
                found.append(_site(node, name, "other", "conversion-or-type-call"))
            else:
                found.append(_site(node, name, "static"))
        elif function.type == "selector_expression":
            name = _text(function.child_by_field_name("field"))
            operand = function.child_by_field_name("operand")
            if operand.type == "identifier":
                word = _text(operand)
                if word in table["packages"]:
                    kind = "constructor" if name.startswith("New") and name[3:4].isupper() else "static"
                    found.append(_site(node, name, kind, "go-New-convention" if kind == "constructor" else "package"))
                elif word in table["types"]:
                    found.append(_site(node, name, "static", "method-expression"))
                else:
                    found.append(_site(node, name, "object"))
            elif operand.type == "call_expression":
                found.append(_site(node, name, "chained"))
            elif operand.type in ("selector_expression", "index_expression", "type_assertion_expression"):
                found.append(_site(node, name, "object", f"receiver-{operand.type}"))
            else:
                found.append(_site(node, name, "other", f"receiver-{operand.type}"))
        else:
            found.append(_site(node, "", "other", f"callee-{function.type}"))
    return found


_SITES = {
    "python": _py_sites,
    "java": _java_sites,
    "javascript": _js_sites,
    "typescript": _js_sites,
    "go": _go_sites,
}


def classify_calls(lang: str, source: bytes) -> list[CallSite]:
    """Every call site of `source` with its callee and binding kind, in source order."""
    if lang not in _SITES:
        raise ValueError(f"no call-kind classifier for {lang!r} (have: {', '.join(LANGUAGES)})")
    return sorted(_SITES[lang](_parse(source, lang)), key=lambda s: s.span)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("file")
    parser.add_argument("--lang", choices=LANGUAGES)
    args = parser.parse_args(argv)
    path = Path(args.file)
    lang = args.lang or {".py": "python", ".java": "java", ".js": "javascript", ".ts": "typescript", ".go": "go"}.get(
        path.suffix, ""
    )
    for site in classify_calls(lang, path.read_bytes()):
        print(f"{site.line}\t{site.kind}\t{site.callee}\t{site.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
