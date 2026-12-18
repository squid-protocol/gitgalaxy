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
reason). Languages here: python, java, javascript, typescript, go, csharp, kotlin, php, rust, cpp, swift, scala,
dart, c, objective-c. The rest of the miner's languages are not covered.
Language notes: Rust `X::new(..)` and a capitalised bare Rust/Kotlin call are constructors by convention (stated in
the reason); C#/Java capitalised unbound receivers are types, so a C# property read as `Prop.M()` is object only when
the file declares `Prop`; C++ `.`/`->` receivers are always object (a static call is `::`), and a C++ declaration `Bar
b(1)` is not a call node. Swift and Scala parse `a[0]` / `a(0)` as a call of `a` (grammar), so that site is a bare
call. Dart chains are flat selector lists, so the call span is the argument part; Objective-C `[Cls alloc]`/`new` is a
constructor by convention and the callee is the full selector (`go:with:`); C has no receiver binding beyond
object/chained.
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
LANGUAGES = (
    "python",
    "java",
    "javascript",
    "typescript",
    "go",
    "csharp",
    "kotlin",
    "php",
    "rust",
    "cpp",
    "swift",
    "scala",
    "dart",
    "c",
    "objective-c",
)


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

    root = tree_sitter_language_pack.get_parser(_GRAMMAR.get(lang, lang)).parse(source).root_node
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


# ------------------------------------------------------------------------------------------------ c#

_CS_TYPES = {
    "class_declaration",
    "struct_declaration",
    "interface_declaration",
    "record_declaration",
    "enum_declaration",
}


def _cs_symbols(root: Any) -> dict[str, Any]:
    types: set[str] = set()
    usings: set[str] = set()
    variables: set[str] = set()
    methods: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type in _CS_TYPES:
            types.add(_text(node.child_by_field_name("name")))
            has_ancestor = has_ancestor or any(c.type == "base_list" for c in node.children)
        elif node.type == "using_directive":
            alias = node.child_by_field_name("name")
            target = next((c for c in node.named_children if c is not alias), None)
            if alias is not None:
                usings.add(_text(alias))
            elif target is not None:
                usings.add(_text(target).rsplit(".", 1)[-1])
        elif node.type in ("variable_declarator", "parameter", "property_declaration", "catch_declaration"):
            name = node.child_by_field_name("name")
            if name is not None:
                variables.add(_text(name))
        elif node.type == "method_declaration":
            methods.add(_text(node.child_by_field_name("name")))
    return {
        "types": (types | usings) - variables,
        "variables": variables,
        "declared": methods,
        "ancestor": has_ancestor,
    }


def _cs_name(node: Any) -> str:
    """`Gen<int>` is a generic_name whose first child is the identifier."""
    if node is not None and node.type == "generic_name":
        return _text(node.children[0])
    return _text(node)


def _cs_receiver(node: Any, name: str, receiver: Any, table: dict[str, Any]) -> CallSite:
    receiver = _unwrap(receiver)
    if receiver is None or receiver.type in ("this_expression", "base_expression", "this", "base"):
        return _site(node, name, "inherited", "this-or-base")
    if receiver.type in ("invocation_expression", "object_creation_expression"):
        return _site(node, name, "chained")
    if receiver.type == "identifier":
        word = _text(receiver)
        if word in table["types"] or (word[:1].isupper() and word not in table["variables"]):
            return _site(node, name, "static", "type-or-capitalised")
        return _site(node, name, "object")
    if receiver.type == "member_access_expression":
        head = receiver
        while head.type == "member_access_expression":
            head = _unwrap(head.child_by_field_name("expression"))
            if head is None:
                return _site(node, name, "object", "field-path")
        word = _text(head)
        if (
            head.type == "identifier"
            and word not in table["variables"]
            and (word in table["types"] or word[:1].isupper())
        ):
            return _site(node, name, "static", "qualified-type")
        if head.type in ("invocation_expression", "object_creation_expression"):
            return _site(node, name, "chained", "call-rooted-path")
        return _site(node, name, "object")
    if receiver.type in ("element_access_expression", "string_literal", "cast_expression"):
        return _site(node, name, "object", f"receiver-{receiver.type}")
    return _site(node, name, "other", f"receiver-{receiver.type}")


def _cs_sites(root: Any) -> list[CallSite]:
    table = _cs_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type == "object_creation_expression":
            found.append(_site(node, _text(node.child_by_field_name("type")), "constructor", "new"))
        elif node.type == "invocation_expression":
            function = node.child_by_field_name("function")
            if function.type in ("identifier", "generic_name"):
                name = _cs_name(function)
                if name in table["declared"] or not table["ancestor"]:
                    found.append(_site(node, name, "static", "bare"))
                else:
                    found.append(_site(node, name, "inherited", "ancestor-method"))
            elif function.type == "member_access_expression":
                name = _cs_name(function.child_by_field_name("name"))
                found.append(_cs_receiver(node, name, function.child_by_field_name("expression"), table))
            elif function.type == "conditional_access_expression":
                binding = next((c for c in function.named_children if c.type == "member_binding_expression"), None)
                name = _cs_name(binding.child_by_field_name("name")) if binding is not None else ""
                found.append(_cs_receiver(node, name, function.child_by_field_name("condition"), table))
            else:
                found.append(_site(node, "", "other", f"callee-{function.type}"))
    return found


# ------------------------------------------------------------------------------------------------ kotlin


def _kt_symbols(root: Any) -> dict[str, Any]:
    imports: set[str] = set()
    classes: set[str] = set()
    variables: set[str] = set()
    functions: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type == "import_header":
            alias = next((c for c in node.named_children if c.type == "import_alias"), None)
            path = next((c for c in node.named_children if c.type == "identifier"), None)
            if alias is not None:
                imports.add(_text(alias.named_children[0]))
            elif path is not None and path.named_children:
                imports.add(_text(path.named_children[-1]))
        elif node.type in ("class_declaration", "object_declaration"):
            name = next((c for c in node.named_children if c.type == "type_identifier"), None)
            if name is not None:
                classes.add(_text(name))
            has_ancestor = has_ancestor or any(c.type == "delegation_specifier" for c in node.children)
        elif node.type in ("parameter", "variable_declaration", "class_parameter"):
            name = next((c for c in node.named_children if c.type == "simple_identifier"), None)
            if name is not None:
                variables.add(_text(name))
        elif node.type == "function_declaration":
            name = next((c for c in node.named_children if c.type == "simple_identifier"), None)
            if name is not None:
                functions.add(_text(name))
    return {
        "imports": imports - variables,
        "classes": classes,
        "variables": variables,
        "declared": functions | classes,
        "ancestor": has_ancestor,
    }


def _kt_root(node: Any) -> Any:
    while node.type == "navigation_expression":
        node = node.named_children[0]
    return node


def _kt_sites(root: Any) -> list[CallSite]:
    table = _kt_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type == "constructor_invocation":  # `class A : Base()`: the superclass constructor call
            found.append(_site(node, _text(node.named_children[0]), "inherited", "ctor-chain"))
            continue
        if node.type != "call_expression":
            continue
        function = _unwrap(node.named_children[0])
        if function.type == "simple_identifier":
            name = _text(function)
            if name in table["classes"]:
                found.append(_site(node, name, "constructor", "same-file-class"))
            elif name[:1].isupper() and name not in table["declared"]:
                found.append(_site(node, name, "constructor", "capitalised-convention"))
            elif name in table["declared"] or name in table["imports"] or not table["ancestor"]:
                found.append(_site(node, name, "static"))
            else:
                found.append(_site(node, name, "inherited", "ancestor-method"))
        elif function.type == "navigation_expression":
            suffix = function.named_children[-1]
            name = _text(suffix.named_children[-1]) if suffix.named_children else ""
            receiver = _unwrap(function.named_children[0])
            if receiver.type in ("this_expression", "super_expression"):
                found.append(_site(node, name, "inherited", receiver.type))
            elif receiver.type == "call_expression":
                found.append(_site(node, name, "chained"))
            elif receiver.type == "simple_identifier":
                word = _text(receiver)
                if word in table["variables"]:
                    found.append(_site(node, name, "object"))
                elif word in table["imports"] or word in table["classes"] or word[:1].isupper():
                    found.append(_site(node, name, "static"))
                else:
                    found.append(_site(node, name, "object"))
            elif receiver.type == "navigation_expression":
                head = _kt_root(receiver)
                if head.type == "call_expression":
                    found.append(_site(node, name, "chained", "call-rooted-path"))
                elif head.type == "simple_identifier" and _text(head) in table["imports"] | table["classes"]:
                    found.append(_site(node, name, "static", "qualified-type"))
                else:
                    found.append(_site(node, name, "object"))
            elif receiver.type in ("indexing_expression", "string_literal"):
                found.append(_site(node, name, "object", f"receiver-{receiver.type}"))
            else:
                found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
        else:
            found.append(_site(node, "", "other", f"callee-{function.type}"))
    return found


# ------------------------------------------------------------------------------------------------ php

_PHP_CALLS = ("member_call_expression", "nullsafe_member_call_expression")


def _php_symbols(root: Any) -> dict[str, Any]:
    uses: set[str] = set()
    classes: set[str] = set()
    declared: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type == "namespace_use_clause":
            alias = node.child_by_field_name("alias")
            path = next((c for c in node.named_children if c.type in ("qualified_name", "name")), None)
            if alias is not None:
                uses.add(_text(alias))
            elif path is not None:
                uses.add(_text(path).rsplit("\\", 1)[-1])
        elif node.type in ("class_declaration", "interface_declaration", "trait_declaration", "enum_declaration"):
            classes.add(_text(node.child_by_field_name("name")))
            has_ancestor = has_ancestor or any(
                c.type in ("base_clause", "class_interface_clause") for c in node.children
            )
        elif node.type in ("method_declaration", "function_definition"):
            declared.add(_text(node.child_by_field_name("name")))
    return {"uses": uses, "classes": classes, "declared": declared | classes, "ancestor": has_ancestor}


def _php_sites(root: Any) -> list[CallSite]:
    table = _php_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type == "object_creation_expression":
            target = next((c for c in node.named_children if c.type in ("name", "qualified_name")), None)
            found.append(_site(node, _text(target), "constructor", "new"))
        elif node.type == "function_call_expression":
            function = node.child_by_field_name("function")
            if function.type == "name":
                name = _text(function)
                if name in table["declared"] or name in table["uses"] or not table["ancestor"]:
                    found.append(_site(node, name, "static"))
                else:
                    found.append(_site(node, name, "inherited", "ancestor-method"))
            elif function.type == "qualified_name":
                found.append(_site(node, _text(function).rsplit("\\", 1)[-1], "static", "qualified"))
            else:
                found.append(_site(node, "", "other", f"callee-{function.type}"))
        elif node.type == "scoped_call_expression":
            name = _text(node.child_by_field_name("name"))
            scope = node.child_by_field_name("scope")
            if scope.type == "relative_scope":
                found.append(_site(node, name, "inherited", _text(scope)))
            elif scope.type in ("name", "qualified_name"):
                found.append(_site(node, name, "static"))
            else:
                found.append(_site(node, name, "other", f"scope-{scope.type}"))
        elif node.type in _PHP_CALLS:
            name = _text(node.child_by_field_name("name"))
            receiver = _unwrap(node.child_by_field_name("object"))
            if receiver.type == "variable_name":
                kind = "inherited" if _text(receiver) == "$this" else "object"
                found.append(_site(node, name, kind, "this" if kind == "inherited" else ""))
            elif receiver.type in (*_PHP_CALLS, "function_call_expression", "scoped_call_expression"):
                found.append(_site(node, name, "chained"))
            elif receiver.type == "object_creation_expression":
                found.append(_site(node, name, "chained", "new-receiver"))
            elif receiver.type in ("member_access_expression", "subscript_expression", "string"):
                found.append(_site(node, name, "object", f"receiver-{receiver.type}"))
            else:
                found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
    return found


# ------------------------------------------------------------------------------------------------ rust

_RS_TYPES = {"struct_item", "enum_item", "trait_item", "type_item", "union_item"}


def _rs_use_names(node: Any, out: set[str]) -> None:
    if node.type == "use_as_clause":
        alias = node.child_by_field_name("alias")
        if alias is not None:
            out.add(_text(alias))
    elif node.type == "scoped_identifier":
        out.add(_text(node.child_by_field_name("name")))
    elif node.type == "identifier":
        out.add(_text(node))
    elif node.type in ("use_list", "scoped_use_list"):
        for child in node.named_children:
            _rs_use_names(child, out)


def _rs_pattern_names(node: Any, out: set[str]) -> None:
    for inner in _walk(node):
        if inner.type == "identifier":
            out.add(_text(inner))


def _rs_symbols(root: Any) -> dict[str, set[str]]:
    imports: set[str] = set()
    types: set[str] = set()
    variables: set[str] = set()
    for node in _walk(root):
        if node.type == "use_declaration":
            _rs_use_names(node.child_by_field_name("argument"), imports)
        elif node.type in _RS_TYPES:
            types.add(_text(node.child_by_field_name("name")))
        elif node.type in ("parameter", "let_declaration", "for_expression"):
            pattern = node.child_by_field_name("pattern")
            if pattern is not None:
                _rs_pattern_names(pattern, variables)
        elif node.type == "closure_parameters":
            _rs_pattern_names(node, variables)
    return {"imports": imports - variables, "types": types, "variables": variables}


def _rs_sites(root: Any) -> list[CallSite]:
    table = _rs_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type != "call_expression":
            continue
        function = node.child_by_field_name("function")  # `(self.cb)()` calls a field value: not unwrapped
        if function.type == "generic_function":
            function = function.child_by_field_name("function")
        if function.type == "identifier":
            name = _text(function)
            if name[:1].isupper():
                found.append(_site(node, name, "constructor", "capitalised-convention"))
            else:
                found.append(_site(node, name, "static"))
        elif function.type == "scoped_identifier":
            name = _text(function.child_by_field_name("name"))
            if name == "new":
                found.append(_site(node, name, "constructor", "rust-new-convention"))
            else:
                found.append(_site(node, name, "static", "path"))
        elif function.type == "field_expression":
            name = _text(function.child_by_field_name("field"))
            receiver = _unwrap(function.child_by_field_name("value"))
            if receiver.type == "self":
                found.append(_site(node, name, "inherited", "self"))
            elif receiver.type == "call_expression":
                found.append(_site(node, name, "chained"))
            elif receiver.type == "identifier":
                word = _text(receiver)
                if word not in table["variables"] and (word in table["imports"] or word in table["types"]):
                    found.append(_site(node, name, "static"))
                else:
                    found.append(_site(node, name, "object"))
            elif receiver.type in ("field_expression", "index_expression", "string_literal"):
                found.append(_site(node, name, "object", f"receiver-{receiver.type}"))
            else:
                found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
        else:
            found.append(_site(node, "", "other", f"callee-{function.type}"))
    return found


# ------------------------------------------------------------------------------------------------ c++


def _cpp_symbols(root: Any) -> dict[str, Any]:
    classes: set[str] = set()
    functions: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type in ("class_specifier", "struct_specifier"):
            name = node.child_by_field_name("name")
            if name is not None:
                classes.add(_text(name))
            has_ancestor = has_ancestor or any(c.type == "base_class_clause" for c in node.children)
        elif node.type == "function_declarator":
            inner = node.child_by_field_name("declarator")
            if inner is not None and inner.type in ("identifier", "field_identifier"):
                functions.add(_text(inner))
    return {"classes": classes, "declared": functions | classes, "ancestor": has_ancestor}


def _cpp_last_name(node: Any) -> str:
    while node.type == "qualified_identifier":
        node = node.child_by_field_name("name")
    if node.type == "template_function" or node.type == "template_method":
        node = node.child_by_field_name("name")
    return _text(node)


def _cpp_sites(root: Any) -> list[CallSite]:
    table = _cpp_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type == "new_expression":
            found.append(_site(node, _text(node.child_by_field_name("type")), "constructor", "new"))
        elif node.type == "call_expression":
            function = node.child_by_field_name("function")  # `(p->cb)()` calls a member value: not unwrapped
            if function.type in ("identifier", "template_function"):
                name = _cpp_last_name(function)
                if name in table["classes"]:
                    found.append(_site(node, name, "constructor", "same-file-class"))
                elif name in table["declared"] or not table["ancestor"]:
                    found.append(_site(node, name, "static"))
                else:
                    found.append(_site(node, name, "inherited", "ancestor-method"))
            elif function.type == "qualified_identifier":
                found.append(_site(node, _cpp_last_name(function), "static", "scope"))
            elif function.type == "field_expression":
                name = _cpp_last_name(function.child_by_field_name("field"))
                receiver = _unwrap(function.child_by_field_name("argument"))
                if receiver.type == "this":
                    found.append(_site(node, name, "inherited", "this"))
                elif receiver.type in ("call_expression", "new_expression"):
                    found.append(_site(node, name, "chained"))
                elif receiver.type in ("identifier", "field_expression", "subscript_expression", "pointer_expression"):
                    found.append(_site(node, name, "object"))
                else:
                    found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
            else:
                found.append(_site(node, "", "other", f"callee-{function.type}"))
    return found


# ------------------------------------------------------------------------------------------------ swift


def _sw_symbols(root: Any) -> dict[str, Any]:
    imports: set[str] = set()
    classes: set[str] = set()
    variables: set[str] = set()
    functions: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type == "import_declaration":
            path = next((c for c in node.named_children if c.type == "identifier"), None)
            if path is not None and path.named_children:
                imports.add(_text(path.named_children[-1]))
        elif node.type in ("class_declaration", "protocol_declaration"):
            name = node.child_by_field_name("name")
            if name is not None:
                classes.add(_text(name))
            has_ancestor = has_ancestor or any(c.type == "inheritance_specifier" for c in node.children)
        elif node.type == "parameter":
            name = node.child_by_field_name("name")
            if name is not None and name.type == "simple_identifier":
                variables.add(_text(name))
        elif node.type == "pattern":
            variables.update(_text(c) for c in _walk(node) if c.type == "simple_identifier")
        elif node.type == "function_declaration":
            name = node.child_by_field_name("name")
            if name is not None:
                functions.add(_text(name))
    return {
        "imports": imports - variables,
        "classes": classes,
        "variables": variables,
        "declared": functions | classes,
        "ancestor": has_ancestor,
    }


def _sw_root(node: Any) -> Any:
    while node.type == "navigation_expression":
        node = node.child_by_field_name("target")
    return node


def _sw_sites(root: Any) -> list[CallSite]:
    table = _sw_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type != "call_expression":
            continue
        function = _unwrap(node.named_children[0])
        if function.type == "simple_identifier":
            name = _text(function)
            if name in table["classes"]:
                found.append(_site(node, name, "constructor", "same-file-class"))
            elif name[:1].isupper() and name not in table["declared"]:
                found.append(_site(node, name, "constructor", "capitalised-convention"))
            elif name in table["declared"] or name in table["imports"] or not table["ancestor"]:
                found.append(_site(node, name, "static"))
            else:
                found.append(_site(node, name, "inherited", "ancestor-method"))
        elif function.type == "navigation_expression":
            name = _text(function.child_by_field_name("suffix").child_by_field_name("suffix"))
            receiver = _unwrap(function.child_by_field_name("target"))
            if receiver.type in ("self_expression", "super_expression"):
                found.append(_site(node, name, "inherited", receiver.type))
            elif receiver.type == "call_expression":
                found.append(_site(node, name, "chained"))
            elif receiver.type == "simple_identifier":
                word = _text(receiver)
                if word in table["variables"]:
                    found.append(_site(node, name, "object"))
                elif word in table["imports"] or word in table["classes"] or word[:1].isupper():
                    found.append(_site(node, name, "static"))
                else:
                    found.append(_site(node, name, "object"))
            elif receiver.type == "navigation_expression":
                head = _sw_root(receiver)
                if head.type == "call_expression":
                    found.append(_site(node, name, "chained", "call-rooted-path"))
                elif head.type == "simple_identifier" and _text(head) in table["imports"] | table["classes"]:
                    found.append(_site(node, name, "static", "qualified-type"))
                else:
                    found.append(_site(node, name, "object"))
            else:
                found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
        else:
            found.append(_site(node, "", "other", f"callee-{function.type}"))
    return found


# ------------------------------------------------------------------------------------------------ scala

_SC_TYPES = {"class_definition", "object_definition", "trait_definition", "enum_definition"}


def _sc_symbols(root: Any) -> dict[str, Any]:
    imports: set[str] = set()
    classes: set[str] = set()
    variables: set[str] = set()
    functions: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type == "import_declaration":
            paths = node.children_by_field_name("path")
            if paths:
                imports.add(_text(paths[-1]))
            for sel in node.named_children:
                if sel.type == "namespace_selectors":
                    for item in sel.named_children:
                        alias = item.child_by_field_name("alias")
                        imports.add(_text(alias) if alias is not None else _text(item))
        elif node.type in _SC_TYPES:
            classes.add(_text(node.child_by_field_name("name")))
            has_ancestor = has_ancestor or any(c.type == "extends_clause" for c in node.children)
        elif node.type in ("parameter", "class_parameter"):
            name = node.child_by_field_name("name")
            if name is not None:
                variables.add(_text(name))
        elif node.type in ("val_definition", "var_definition"):
            pattern = node.child_by_field_name("pattern")
            if pattern is not None:
                variables.update(_text(c) for c in _walk(pattern) if c.type == "identifier")
        elif node.type == "function_definition":
            functions.add(_text(node.child_by_field_name("name")))
    return {
        "imports": imports - variables,
        "classes": classes,
        "variables": variables,
        "declared": functions | classes,
        "ancestor": has_ancestor,
    }


def _sc_sites(root: Any) -> list[CallSite]:
    table = _sc_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type == "instance_expression":
            target = next((c for c in node.named_children if c.type != "arguments"), None)
            found.append(_site(node, _text(target), "constructor", "new"))
            continue
        if node.type != "call_expression":
            continue
        function = _unwrap(node.child_by_field_name("function"))
        if function.type == "identifier":
            name = _text(function)
            if name in table["classes"] or (name[:1].isupper() and name not in table["declared"]):
                found.append(_site(node, name, "constructor", "scala-apply-capitalised"))
            elif name in table["declared"] or name in table["imports"] or not table["ancestor"]:
                found.append(_site(node, name, "static"))
            else:
                found.append(_site(node, name, "inherited", "ancestor-method"))
        elif function.type == "field_expression":
            name = _text(function.child_by_field_name("field"))
            receiver = _unwrap(function.child_by_field_name("value"))
            if receiver.type == "identifier":
                word = _text(receiver)
                if word in ("this", "super"):
                    found.append(_site(node, name, "inherited", word))
                elif word in table["variables"]:
                    found.append(_site(node, name, "object"))
                elif word in table["imports"] or word in table["classes"] or word[:1].isupper():
                    found.append(_site(node, name, "static"))
                else:
                    found.append(_site(node, name, "object"))
            elif receiver.type in ("call_expression", "instance_expression"):
                found.append(_site(node, name, "chained"))
            elif receiver.type in ("field_expression", "string"):
                found.append(_site(node, name, "object", f"receiver-{receiver.type}"))
            else:
                found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
        else:
            found.append(_site(node, "", "other", f"callee-{function.type}"))
    return found


# ------------------------------------------------------------------------------------------------ dart

_DART_SELECTORS = ("selector", "unconditional_assignable_selector", "conditional_assignable_selector")


def _dart_symbols(root: Any) -> dict[str, Any]:
    imports: set[str] = set()
    classes: set[str] = set()
    variables: set[str] = set()
    functions: set[str] = set()
    has_ancestor = False
    for node in _walk(root):
        if node.type == "library_import":
            alias = next((c for c in _walk(node) if c.type == "identifier"), None)
            if alias is not None:
                imports.add(_text(alias))
        elif node.type in ("class_definition", "mixin_declaration", "enum_declaration", "extension_declaration"):
            name = node.child_by_field_name("name")
            if name is not None:
                classes.add(_text(name))
            has_ancestor = has_ancestor or any(c.type in ("superclass", "interfaces") for c in node.children)
        elif node.type in ("formal_parameter", "initialized_variable_definition", "initialized_identifier"):
            name = node.child_by_field_name("name") or next(
                (c for c in node.named_children if c.type == "identifier"), None
            )
            if name is not None:
                variables.add(_text(name))
        elif node.type == "function_signature":
            name = node.child_by_field_name("name")
            if name is not None:
                functions.add(_text(name))
    return {
        "imports": imports,
        "classes": classes,
        "variables": variables,
        "declared": functions | classes,
        "ancestor": has_ancestor,
    }


def _dart_chain(table: dict[str, Any], items: list[Any], found: list[CallSite]) -> None:
    """A Dart chain is flat: a primary then selectors (`a.b().c()` is identifier, selector, selector, ...)."""
    primary = items[0]
    # what the chain has produced so far: ("id", word) | ("self", word) | ("call",) | ("path",) | ("other", type)
    state: tuple[str, ...]
    if primary.type == "identifier":
        state = ("id", _text(primary))
    elif primary.type in ("this", "super"):
        state = ("self", primary.type)
    else:
        state = ("other", primary.type)
    name = ""
    pending = ""  # the member name waiting for its argument part
    pending_receiver: tuple[str, ...] = state
    for item in items[1:]:
        if (
            item.type == "unconditional_assignable_selector"
            or item.type == "conditional_assignable_selector"
            or (
                item.type == "selector" and item.named_children and "assignable_selector" in item.named_children[0].type
            )
        ):
            holder = item if item.type != "selector" else item.named_children[0]
            ident = next((c for c in holder.named_children if c.type == "identifier"), None)
            if holder.named_children and holder.named_children[0].type == "index_selector":
                state, pending = ("path",), ""
                continue
            pending_receiver = state
            pending = _text(ident) if ident is not None else ""
            state = ("path",)
            continue
        args = next((c for c in _walk(item) if c.type == "argument_part"), None)
        if args is None:
            continue
        if pending:
            name, receiver = pending, pending_receiver
            if receiver[0] == "self":
                found.append(_site(args, name, "inherited", receiver[1]))
            elif receiver[0] == "call":
                found.append(_site(args, name, "chained"))
            elif receiver[0] == "id":
                word = receiver[1]
                if word in table["variables"]:
                    found.append(_site(args, name, "object"))
                elif word in table["imports"] or word in table["classes"] or word[:1].isupper():
                    found.append(_site(args, name, "static"))
                else:
                    found.append(_site(args, name, "object"))
            elif receiver[0] == "path":
                found.append(_site(args, name, "object", "field-path"))
            else:
                found.append(_site(args, name, "other", f"receiver-{receiver[1]}"))
        elif state[0] == "id":
            word = state[1]
            if word in table["classes"] or (word[:1].isupper() and word not in table["declared"]):
                found.append(_site(args, word, "constructor", "dart-capitalised"))
            elif word in table["declared"] or word in table["imports"] or not table["ancestor"]:
                found.append(_site(args, word, "static"))
            else:
                found.append(_site(args, word, "inherited", "ancestor-method"))
        else:
            found.append(_site(args, "", "other", "callee-expression"))
        state, pending = ("call",), ""


def _dart_sites(root: Any) -> list[CallSite]:
    table = _dart_symbols(root)
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type in ("new_expression", "const_object_expression"):
            target = next((c for c in node.named_children if c.type == "type_identifier"), None)
            found.append(_site(node, _text(target), "constructor", "new"))
        children = node.named_children
        for index, child in enumerate(children):
            if child.type in _DART_SELECTORS or child.type == "cascade_section":
                continue
            if index + 1 < len(children) and children[index + 1].type in (*_DART_SELECTORS, "cascade_section"):
                chain = [child]
                for follower in children[index + 1 :]:
                    if follower.type not in _DART_SELECTORS:
                        break
                    chain.append(follower)
                _dart_chain(table, chain, found)
    for node in _walk(root):
        if node.type == "cascade_section":
            ident = next((c for c in _walk(node) if c.type == "identifier"), None)
            args = next((c for c in _walk(node) if c.type == "argument_part"), None)
            if args is not None:
                found.append(_site(args, _text(ident), "object", "cascade"))
    return found


# ------------------------------------------------------------------------------------------------ c


def _c_sites(root: Any) -> list[CallSite]:
    found: list[CallSite] = []
    for node in _walk(root):
        if node.type != "call_expression":
            continue
        function = node.child_by_field_name("function")
        if function.type == "identifier":
            found.append(_site(node, _text(function), "static"))
        elif function.type == "field_expression":
            name = _text(function.child_by_field_name("field"))
            receiver = _unwrap(function.child_by_field_name("argument"))
            if receiver.type == "call_expression":
                found.append(_site(node, name, "chained"))
            elif receiver.type in ("identifier", "field_expression", "subscript_expression", "pointer_expression"):
                found.append(_site(node, name, "object"))
            else:
                found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
        else:
            found.append(_site(node, "", "other", f"callee-{function.type}"))
    return found


# ------------------------------------------------------------------------------------------------ objective-c


def _objc_symbols(root: Any) -> dict[str, set[str]]:
    classes: set[str] = set()
    variables: set[str] = set()
    for node in _walk(root):
        if node.type in ("class_interface", "class_implementation", "protocol_declaration"):
            name = next((c for c in node.named_children if c.type == "identifier"), None)
            if name is not None:
                classes.add(_text(name))
        elif node.type == "method_parameter":
            name = node.named_children[-1] if node.named_children else None
            if name is not None and name.type == "identifier":
                variables.add(_text(name))
        elif node.type in ("parameter_declaration", "init_declarator"):
            declarator = node.child_by_field_name("declarator")
            if declarator is not None:
                variables.update(_text(c) for c in _walk(declarator) if c.type == "identifier")
    return {"classes": classes, "variables": variables}


def _objc_selector(node: Any) -> str:
    names = [_text(c) for i, c in enumerate(node.children) if node.field_name_for_child(i) == "method"]
    return "".join(f"{n}:" for n in names) if any(c.type == ":" for c in node.children) else "".join(names)


def _objc_sites(root: Any) -> list[CallSite]:
    table = _objc_symbols(root)
    found: list[CallSite] = [s for s in _c_sites(root)]
    for node in _walk(root):
        if node.type != "message_expression":
            continue
        name = _objc_selector(node)
        receiver = _unwrap(node.child_by_field_name("receiver"))
        if receiver.type == "identifier":
            word = _text(receiver)
            if word in ("self", "super"):
                found.append(_site(node, name, "inherited", word))
            elif word in table["variables"]:
                found.append(_site(node, name, "object"))
            elif word in table["classes"] or word[:1].isupper():
                if name in ("alloc", "new"):
                    found.append(_site(node, name, "constructor", "alloc-convention"))
                else:
                    found.append(_site(node, name, "static", "class-message"))
            else:
                found.append(_site(node, name, "object"))
        elif receiver.type in ("message_expression", "call_expression"):
            found.append(_site(node, name, "chained"))
        elif receiver.type in ("field_expression", "subscript_expression", "string_literal"):
            found.append(_site(node, name, "object", f"receiver-{receiver.type}"))
        else:
            found.append(_site(node, name, "other", f"receiver-{receiver.type}"))
    return found


_SITES = {
    "python": _py_sites,
    "java": _java_sites,
    "javascript": _js_sites,
    "typescript": _js_sites,
    "go": _go_sites,
    "csharp": _cs_sites,
    "kotlin": _kt_sites,
    "php": _php_sites,
    "rust": _rs_sites,
    "cpp": _cpp_sites,
    "swift": _sw_sites,
    "scala": _sc_sites,
    "dart": _dart_sites,
    "c": _c_sites,
    "objective-c": _objc_sites,
}
_GRAMMAR = {"objective-c": "objc"}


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
    lang = args.lang or {
        ".py": "python",
        ".java": "java",
        ".js": "javascript",
        ".ts": "typescript",
        ".go": "go",
        ".cs": "csharp",
        ".kt": "kotlin",
        ".php": "php",
        ".rs": "rust",
        ".cpp": "cpp",
        ".cc": "cpp",
        ".hpp": "cpp",
        ".swift": "swift",
        ".scala": "scala",
        ".dart": "dart",
        ".c": "c",
        ".m": "objective-c",
    }.get(path.suffix, "")
    for site in classify_calls(lang, path.read_bytes()):
        print(f"{site.line}\t{site.kind}\t{site.callee}\t{site.reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
