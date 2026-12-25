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
import family_oracle_mainframe_decl as mainframe  # noqa: E402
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
    # Swift: one node for class, struct, enum and actor; an `extension` shares it and is told apart by its name (below)
    "swift": frozenset({"class_declaration", "protocol_declaration"}),
    "ruby": frozenset({"class", "module"}),
    "scala": frozenset({"class_definition", "object_definition", "trait_definition", "enum_definition"}),
    "dart": frozenset({"class_definition", "enum_declaration", "mixin_declaration"}),
    # Objective-C: `@interface` / `@protocol` declare a type; `@implementation` fills one in and is not counted (like a Swift
    # extension). The C `struct` / `enum` readings are shared with C (a body is required).
    "objective-c": frozenset({"class_interface", "protocol_declaration", "struct_specifier", "enum_specifier"}),
    "solidity": frozenset(
        {
            "contract_declaration",
            "interface_declaration",
            "library_declaration",
            "struct_declaration",
            "enum_declaration",
        }
    ),
    "powershell": frozenset({"class_statement", "enum_statement"}),
    # Julia: a `module` is a namespace, not a type
    "julia": frozenset({"struct_definition", "abstract_definition", "primitive_definition"}),
    # Haskell: `instance` fills in a class declared elsewhere (like an Objective-C `@implementation`) and is not counted
    "haskell": frozenset({"data_type", "newtype", "class", "type_synonym"}),
    # Elixir has no declaration nodes: `defmodule` is an ordinary call, read by its target (_ELIXIR_CLASS)
    "elixir": frozenset({"call"}),
    "zig": frozenset(
        {"VarDecl", "variable_declaration"}
    ),  # a const / var bound to a struct, enum, union or opaque container
    "ocaml": frozenset(
        {"module_binding", "module_type_definition", "type_binding", "class_binding", "exception_definition"}
    ),
    "fsharp": frozenset(
        {
            "anon_type_defn",
            "record_type_defn",
            "union_type_defn",
            "enum_type_defn",
            "type_abbrev_defn",
            "delegate_type_defn",
            "module_defn",
            "named_module",
            "namespace",
            "exception_definition",
        }
    ),
    "erlang": frozenset({"module_attribute", "behaviour_attribute", "record_decl"}),
    "perl": frozenset({"package_statement", "class_statement"}),
    "apex": frozenset({"class_declaration", "interface_declaration", "enum_declaration"}),
    # Crystal: a `lib` block (C bindings) and a `union` are not read; the grammar leaves them as call / ERROR nodes
    "crystal": frozenset({"class_def", "struct_def", "module_def", "enum_def", "annotation_def"}),
    # Fortran: a derived type, and the module / submodule that holds one (the file's container, as an OCaml module);
    # an `interface` block names a generic procedure, not a type, and a `program` is a main program
    "fortran": frozenset({"derived_type_definition", "module", "submodule"}),
    # R: no declaration node; `setClass("A", ...)` and `A <- R6Class(...)` are calls, read by their target (_R_CLASS)
    "r": frozenset({"call"}),
    "matlab": frozenset({"class_definition"}),
    # Nim: one `type` section holds many definitions, so each `primaryTypeDef` is read (an alias `A = int` has no body form)
    "nim": frozenset({"primaryTypeDef"}),
    # Ada: the object-oriented types (a tagged record, a record extension, an interface, their private views); a plain
    # record, an enumeration, a scalar `new Integer` and a task type are data types, not read
    "ada": frozenset({"full_type_declaration", "private_type_declaration", "private_extension_declaration"}),
    # Scheme: a `(define-record-type name ...)` list; Tcl: a `command` of `oo::class create` / `snit::type` / `itcl::class`
    "scheme": frozenset({"list"}),
    "tcl": frozenset({"command"}),
    # SQL: a table, a view (materialized too) and a `CREATE TYPE` name a stored structure or type; an index, a domain,
    # a sequence and an `ALTER` do not
    **{
        d: frozenset({"create_table", "create_view", "create_materialized_view", "create_type"})
        for d in ("postgresql", "sqlite", "db2_sql")
    },
}
_TCL_TYPE_COMMANDS = frozenset({"oo::class", "snit::type", "itcl::class"})
_SCHEME_LAMBDAS = frozenset({"lambda", "case-lambda", "named-lambda"})
_NIM_TYPE_BODIES = frozenset({"objectDecl", "enumDecl", "tupleDecl", "conceptDecl"})
_R_CLASS = frozenset({"setClass", "setRefClass", "setClassUnion"})
_ELIXIR_CLASS = frozenset({"defmodule", "defprotocol", "defimpl"})
_ELIXIR_FUNC = frozenset({"def", "defp", "defmacro", "defmacrop", "defguard", "defguardp", "defdelegate"})
# Languages with a declaration reading but no full `family_oracle_ts` Spec (the common families are not scored for them):
# (file suffixes, tree-sitter grammar name). `.h` is left out of Objective-C: the scan routes it to C or C++ as often.
EXTRA_PARSERS: dict[str, tuple[tuple[str, ...], str]] = {
    "objective-c": ((".m", ".mm"), "objc"),
    "solidity": ((".sol",), "solidity"),
    "powershell": ((".ps1", ".psm1"), "powershell"),
    "julia": ((".jl",), "julia"),
    "scheme": ((".scm", ".ss", ".sld", ".sls"), "scheme"),
    # `.mli` (ocaml) is left out: it holds signatures (`val f : ...`), which open no body
    "haskell": ((".hs",), "haskell"),
    "elixir": ((".ex", ".exs"), "elixir"),
    "zig": ((".zig",), "zig"),
    "ocaml": ((".ml",), "ocaml"),
    "fsharp": ((".fs",), "fsharp"),
    "erlang": ((".erl",), "erlang"),
    "perl": ((".pm", ".pl", ".PL", ".t"), "perl"),
    "apex": ((".cls",), "apex"),
    "crystal": ((".cr",), "crystal"),
    "fortran": ((".f90", ".f95", ".f03", ".f08", ".f", ".for", ".F90", ".F"), "fortran"),
    "r": ((".r", ".R"), "r"),
    "shell": ((".sh", ".bash"), "bash"),
    "matlab": ((".m",), "matlab"),
    "nim": ((".nim",), "nim"),
    "tcl": ((".tcl",), "tcl"),
    "ada": ((".adb", ".ads", ".ada"), "ada"),
    # The three SQL dialects share the pack's `sql` grammar (PostgreSQL-flavoured): one reading, scored per dialect
    "postgresql": ((".sql", ".pgsql"), "sql"),
    "sqlite": ((".sql",), "sql"),
    "db2_sql": ((".sql", ".ddl"), "sql"),
}
SQL_DIALECTS = ("postgresql", "sqlite", "db2_sql")
LANGUAGES = ("python", *NODE_TYPES)
# Lua has a `class_start` rule but no declaration form: a table assigned to a name is a naming habit, not a grammar node
# (#11122, stated absence of an oracle). It has a `func_start` oracle.
FUNC_LANGUAGES = (*LANGUAGES, "lua", "shell")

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
    "swift": frozenset({"function_declaration", "init_declaration", "deinit_declaration"}),
    "ruby": frozenset({"method", "singleton_method"}),
    "scala": frozenset({"function_definition"}),
    # Dart: a signature node and its body (`function_body`) are siblings; see _dart_signature_has_body
    "dart": frozenset(
        {
            "function_signature",
            "getter_signature",
            "setter_signature",
            "constructor_signature",
            "factory_constructor_signature",
            "operator_signature",
        }
    ),
    "lua": frozenset({"function_declaration"}),
    "objective-c": frozenset({"function_definition", "method_definition"}),
    "solidity": frozenset({"function_definition", "constructor_definition", "modifier_definition"}),
    "powershell": frozenset({"function_statement", "class_method_definition"}),
    "julia": frozenset(
        {"function_definition", "assignment"}
    ),  # `f(x) = ...` is an assignment whose left side is a call
    # Haskell: one `function` node per equation, so a run of equations of one function counts once (see _opens_a_function)
    "haskell": frozenset({"function", "bind"}),
    "elixir": frozenset({"call"}),
    "zig": frozenset({"FnProto", "function_declaration"}),
    "ocaml": frozenset({"let_binding"}),
    "fsharp": frozenset({"function_or_value_defn", "method_or_prop_defn"}),
    "erlang": frozenset({"function_clause"}),  # the engine rule fires on every clause head
    "perl": frozenset({"subroutine_declaration_statement", "method_declaration_statement"}),
    "apex": frozenset({"method_declaration", "constructor_declaration"}),
    "crystal": frozenset({"method_def"}),  # an `abstract def` is its own node; a macro is not a function
    "fortran": frozenset(
        {"function", "subroutine", "program"}
    ),  # a main program is an executable unit (#11125); an interface body opens no body
    "r": frozenset({"function_definition"}),  # counted only when bound to a name (see _opens_a_function)
    "shell": frozenset({"function_definition"}),
    "matlab": frozenset({"function_definition"}),  # an abstract method is a `function_signature`: no body, not read
    "nim": frozenset(
        {"routine"}
    ),  # proc, func, method, iterator, template, macro, converter; read only with a `= body`
    "tcl": frozenset({"procedure"}),
    # Scheme: a `(define (f x) ...)` or `(define f (lambda ...))` list, at any depth (an internal define opens a body too)
    "scheme": frozenset({"list"}),  # a `proc`; oo::class `method` is an ordinary command and is not read
    # Ada: a subprogram body, or an expression function; a spec (`subprogram_declaration`), a null or abstract procedure
    # and a generic instantiation have no body and are not read
    "ada": frozenset({"subprogram_body", "expression_function_declaration"}),
    # SQL: a stored function, procedure or trigger (the stored routines that open a body); a view or an index is a
    # structure, not a function, so a rule counting one over-counts here (#11125)
    **{
        d: frozenset({"create_function", "create_procedure", "create_trigger"})
        for d in ("postgresql", "sqlite", "db2_sql")
    },
}


def languages(family: str) -> tuple[str, ...]:
    """The languages `family` has a parser reading for."""
    return (LANGUAGES if family == FAMILY else FUNC_LANGUAGES) + mainframe.LANGUAGES


def _nim_is_distinct(node) -> bool:
    """`Id = distinct int`: a distinct type is a new nominal type (class_start contract: a named type), not an alias."""
    return any(c.type == "primaryPrefix" and c.text.strip() == b"distinct" for c in node.named_children)


def _dart_signature_has_body(node) -> bool:
    anchor = node.parent if node.parent is not None and node.parent.type == "method_signature" else node
    nxt = anchor.next_named_sibling
    while nxt is not None and nxt.type in ("comment", "documentation_comment"):
        nxt = nxt.next_named_sibling
    return nxt is not None and nxt.type == "function_body"


def _call_target(node) -> str:
    target = node.child_by_field_name("target")
    return target.text.decode("utf-8", "replace") if target is not None and target.type == "identifier" else ""


def _elixir_has_body(node) -> bool:
    for child in node.named_children:
        if child.type == "do_block":
            return True
        if child.type == "arguments":
            for arg in child.named_children:
                if arg.type == "keywords" and any(
                    p.child_by_field_name("key") is not None and p.child_by_field_name("key").text.startswith(b"do")
                    for p in arg.named_children
                ):
                    return True
    return False


_ZIG_CONTAINERS = ("struct_declaration", "enum_declaration", "union_declaration", "opaque_declaration")


def _zig_container(node):
    """The ContainerDecl a `const A = struct {...}` binds, or None."""
    for child in node.named_children:
        if child.type in _ZIG_CONTAINERS:  # the newer grammar (language pack 1.29): the container is a direct child
            return child
        if child.type in ("ErrorUnionExpr", "SuffixExpr"):
            return _zig_container(child)
        if child.type == "ContainerDecl":
            return child
    return None


def _r_class_call(node) -> bool:
    """`setClass("A", ...)` (a string name) or `A <- R6Class(...)` (bound to a name)."""
    fn = node.child_by_field_name("function")
    if fn is None:
        return False
    name = fn.text.decode("utf-8", "replace").rsplit("::", 1)[-1]
    if name in _R_CLASS:
        args = node.child_by_field_name("arguments")
        first = next((a for a in args.named_children if a.type == "argument"), None) if args is not None else None
        value = first.child_by_field_name("value") if first is not None else None
        return value is not None and value.type == "string"
    parent = node.parent
    return name == "R6Class" and parent is not None and parent.type == "binary_operator"


def _ada_object_oriented(node) -> bool:
    if node.type == "private_type_declaration":
        return any(c.type == "tagged" for c in node.children)
    if node.type == "private_extension_declaration":
        return True
    for c in node.named_children:
        if c.type == "record_type_definition":
            return any(k.type == "tagged" for k in c.children)
        if c.type == "derived_type_definition":
            return any(k.type == "record_extension_part" for k in c.named_children)
        if c.type == "interface_type_definition":
            return True
    return False


def _scheme_head(node) -> tuple[str, list]:
    """The leading symbol of a Scheme list (lower-cased) and its remaining named children."""
    kids = node.named_children
    if not kids or kids[0].type != "symbol":
        return "", []
    return kids[0].text.decode("utf-8", "replace").lower(), kids[1:]


def _scheme_names(item) -> bool:
    """A name position: a symbol, or a list whose first element is one (`(point mk)`, `(f x)`)."""
    if item.type == "symbol":
        return True
    first = item.named_children[0] if item.type == "list" and item.named_children else None
    return first is not None and first.type == "symbol"


def _scheme_defines_function(node) -> bool:
    head, rest = _scheme_head(node)
    if head != "define" or not rest:
        return False
    if rest[0].type == "list":
        return _scheme_names(rest[0])
    if rest[0].type == "symbol" and len(rest) > 1 and rest[1].type == "list":
        return _scheme_head(rest[1])[0] in _SCHEME_LAMBDAS
    return False


def _tcl_declares_type(node) -> bool:
    kids = node.named_children
    if len(kids) < 2 or kids[0].type != "simple_word" or kids[1].type != "word_list":
        return False
    if kids[0].text.decode("utf-8", "replace") not in _TCL_TYPE_COMMANDS:
        return False
    words = [w for w in kids[1].named_children if w.type == "simple_word"]
    if (
        kids[0].text == b"oo::class"
    ):  # `oo::class create Name`; `oo::class destroy` and `oo::class configure` are not types
        return len(words) > 1 and words[0].text == b"create"
    return bool(words) and kids[1].named_children[0].type == "simple_word"


def _declares(node, lang: str) -> bool:
    if not node.is_named or node.type not in NODE_TYPES[lang]:
        return False
    if lang == "scheme":
        head, rest = _scheme_head(node)
        return head == "define-record-type" and bool(rest) and _scheme_names(rest[0])
    if lang == "tcl":
        return _tcl_declares_type(node)
    if lang == "ada":
        return _ada_object_oriented(node)
    if lang == "r":
        return _r_class_call(node)
    if lang == "nim":
        return any(c.type in _NIM_TYPE_BODIES for c in node.named_children) or _nim_is_distinct(node)
    if lang == "elixir":
        return _call_target(node) in _ELIXIR_CLASS
    if lang == "zig":
        return node.type in ("VarDecl", "variable_declaration") and _zig_container(node) is not None
    if lang == "ocaml" and node.type == "type_binding":
        return node.child_by_field_name("name") is not None
    if lang in ("c", "cpp") or (lang == "objective-c" and node.type in _C_TYPES):
        if node.child_by_field_name("body") is None:  # a forward declaration or a type use
            return False
        if node.child_by_field_name("name") is not None:
            return True
        return node.parent is not None and node.parent.type == "type_definition"  # `typedef struct {...} Name;`
    if lang in ("javascript", "typescript") and node.type == "class":
        return node.child_by_field_name("name") is not None
    if (
        lang == "objective-c" and node.type == "class_interface"
    ):  # `@interface A (Cat)` and the class extension `@interface A ()` extend a type declared elsewhere (#11125)
        return not any(child.type == "(" for child in node.children)
    if lang == "swift" and node.type == "class_declaration":  # `extension Foo {}` names an existing type: no new type
        name = node.child_by_field_name("name")
        return name is not None and name.type == "type_identifier"
    if lang == "go":
        kind = node.child_by_field_name("type")
        return kind is not None and kind.type in ("struct_type", "interface_type")
    return True


def _haskell_is_function(node) -> bool:
    """A Haskell equation is a function when it takes patterns, binds a lambda (`\\x ->`, `\\case`), or is a top-level
    declaration (`main = do`). A nested `lhs = expr` in a `let` or `where` is a value, not a named executable block (#11122)."""
    if node.child_by_field_name("patterns") is not None:
        return True
    parent = node.parent
    if (
        parent is not None
        and parent.type == "declarations"
        and parent.parent is not None
        and parent.parent.type == "haskell"
    ):
        return True
    match = node.child_by_field_name("match")
    return match is not None and any(
        c.type in ("lambda", "lambda_case", "lambda_cases") for c in _descendants(match, depth=3)
    )


def _descendants(node, depth: int):
    stack = [(node, 0)]
    while stack:
        cur, level = stack.pop()
        yield cur
        if level < depth:
            stack.extend((c, level + 1) for c in cur.children)


def _opens_a_function(node, lang: str) -> bool:
    if not node.is_named or node.type not in FUNC_NODE_TYPES[lang]:
        return False
    if lang == "scheme":
        return _scheme_defines_function(node)
    if node.type in _JS_CLOSURES:
        return node.child_by_field_name("name") is not None or bool(family_oracle_ts._assigned_name(node)[0])
    if lang == "elixir":  # `def f(x)` with neither a `do` block nor a `do:` keyword is a bodiless head
        return _call_target(node) in _ELIXIR_FUNC and _elixir_has_body(node)
    if lang == "zig" and node.type == "function_declaration":  # newer grammar: a prototype has no `body`
        return node.child_by_field_name("body") is not None
    if lang == "zig":  # a prototype (`extern fn g() void;`) has no Block; a fn type has no name
        parent = node.parent
        return (
            parent is not None
            and parent.type == "Decl"
            and node.child_by_field_name("function") is not None
            and any(c.type == "Block" for c in parent.named_children)
        )
    if lang == "haskell":
        if node.child_by_field_name("match") is None:  # the type `Int -> Int` of a signature is also a `function` node
            return False
        if not _haskell_is_function(node):
            return False
        prev = node.prev_named_sibling
        name = node.child_by_field_name("name")
        same = prev is not None and prev.type == node.type and name is not None
        return not (
            same and prev.child_by_field_name("name") is not None and prev.child_by_field_name("name").text == name.text
        )
    if lang == "ocaml":  # `let f x = ...` and `let f = fun ...`; `let v = 1` is a value
        body = node.child_by_field_name("body")
        has_params = any(c.type == "parameter" for c in node.named_children)
        return has_params or (body is not None and body.type in ("fun_expression", "function_expression"))
    if lang == "fsharp":
        if node.type == "function_or_value_defn":
            return any(c.type == "function_declaration_left" for c in node.named_children)
        return True
    if lang == "perl":
        return node.child_by_field_name("body") is not None
    if lang == "fortran":
        return node.parent is None or node.parent.type != "interface"
    if lang == "r":  # `f <- function(x) ...`, `f = function ...`; an anonymous argument is a closure
        parent = node.parent
        if parent is None or parent.type != "binary_operator":
            return False
        names = [parent.child_by_field_name(k) for k in ("lhs", "rhs")]
        return any(n is not None and n.type in ("identifier", "string") for n in names if n is not node)
    if lang == "nim":  # a forward declaration or an `{.importc.}` prototype has no `= body` block
        return any(c.type == "block" for c in node.named_children)
    if lang in (
        "matlab",
        "tcl",
        "ada",
        *SQL_DIALECTS,
    ):  # a stored routine always has a body; `CREATE FUNCTION f()` alone is invalid SQL
        return True
    if lang == "crystal":
        return True  # an `abstract def` is a different node type: every method_def has a body
    if lang in ("apex", "shell"):
        return node.child_by_field_name("body") is not None
    if lang == "erlang":
        return True
    if lang == "dart":
        return _dart_signature_has_body(node)
    if lang == "julia" and node.type == "assignment":  # the short form: only `name(args) = body` declares a function
        left = node.named_children[0] if node.named_children else None
        return left is not None and left.type == "call_expression"
    if lang in ("lua", "ruby", "objective-c", "powershell", "julia"):
        return True  # the node is the definition (`def f; end` has no `body` field when empty; these have no bodiless form)
    if lang == "kotlin":  # the grammar has no `body` field
        opener = "function_body" if node.type == "function_declaration" else "{"
        return any(c.type == opener for c in node.children)
    return node.child_by_field_name("body") is not None


def exts(lang: str) -> tuple[str, ...]:
    if lang in mainframe.LANGUAGES:
        return mainframe.EXTS[lang]
    return EXTRA_PARSERS[lang][0] if lang in EXTRA_PARSERS else fo.get_oracle(lang).exts


# Languages whose grammar cannot read some real files: tree-sitter c_sharp stops at ERROR nodes (roslyn
# LanguageParser.cs: ERROR from line 1 and from line 5200, 157 declarations read against 474 real), so a parser count
# there is an undercount and the engine would read as over-counting (#11122). Such a file is unmeasurable, not scored.
# Objective-C (`#import` / macro-wrapped methods: AFURLSessionManager.m reads 38 of 104 methods, 857 error nodes) and
# JavaScript (Flow-typed files) are the same shape (#11122). Tcl is NOT listed: 30 of its 32 crucible files hold an
# error node (the grammar reads `[expr {...}]` and quoting poorly), so listing it would leave a 5-declaration cell (#11125).
GRAMMAR_ERROR_UNMEASURABLE = frozenset({"csharp", "objective-c", "javascript"})


def grammar_cannot_read(text: str, lang: str, path: str = "") -> bool:
    """True when `lang` is in GRAMMAR_ERROR_UNMEASURABLE and its parse of `text` holds an error node."""
    if lang not in GRAMMAR_ERROR_UNMEASURABLE:
        return False
    if lang in EXTRA_PARSERS:
        ts_name = EXTRA_PARSERS[lang][1]
    else:
        ts_name = "tsx" if path.lower().endswith(".tsx") else fo.get_oracle(lang).spec.ts_name
    return bool(family_oracle_ts.get_parser(ts_name).parse(text.encode("utf-8", "surrogateescape")).root_node.has_error)


def count_declarations(text: str, lang: str, path: str = "", family: str = FAMILY) -> int:
    """How many declarations of `family` a parser reads in `text`. Raises SyntaxError / ValueError where `ast` cannot read
    Python."""
    if lang in mainframe.LANGUAGES:
        found = mainframe.count(text, lang, family)
        if found is None:
            raise ValueError(f"{lang} reader refused the source")
        return found
    if lang == "python":
        kinds = ast.ClassDef if family == FAMILY else (ast.FunctionDef, ast.AsyncFunctionDef)
        return sum(isinstance(n, kinds) for n in ast.walk(ast.parse(text)))
    counts = _declares if family == FAMILY else _opens_a_function
    if lang in EXTRA_PARSERS:
        ts_name = EXTRA_PARSERS[lang][1]
    else:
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
            text = read_source(path).text if path else None
            unreadable = text is not None and grammar_cannot_read(text, lang, str(rel))
            want = None if text is None or unreadable else count_declarations(text, lang, str(rel), family)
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
