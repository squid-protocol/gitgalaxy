"""
Call-graph accuracy, Level 1: callee-name extraction (#3332, Epic #3265 step 5).

Precision and recall of the engine's per-function `calls_out_to` against
tree-sitter call nodes, on language-crucible, per language.

WHAT IS COMPARED
  For every function both sides find (same file, same name, start lines within
  a few lines of each other), the SET of callee names:
    engine: function_data.calls_out_to, from one in-process scan of the crucible
            with THIS checkout's engine;
    tree-sitter: every call node inside the function, attributed to its
            INNERMOST enclosing function, named by its callee's rightmost
            identifier (`a.b.save()` -> `save`, `new Foo()` -> `Foo`,
            `Store::make()` -> `make`, `println!()` -> `println`).
  Both sides follow the #3327 contract: names are deduplicated, and the
  function's own name is dropped (recursion). Built-ins count as calls on both
  sides (#3361 removed the engine's built-in filter).
  Keyword captures (#3359) and nested-declaration captures (#3360) show up as
  lost precision. Function detection is NOT scored here: a function only one
  side finds is skipped. tree_sitter_accuracy_audit.py scores that.

  Tree-sitter works at the same unresolved-name level as calls_out, so this is
  a like-for-like comparison. It is NOT a resolution benchmark; that is Level 2
  (call_graph_resolution.py). Disagreements are leads, to be checked against
  source (CLAUDE.md's comparative-correctness rule), not verdicts.

    python tests/tools/call_graph_accuracy.py                # report
    python tests/tools/call_graph_accuracy.py --samples 8    # + top FP/FN names
    python tests/tools/call_graph_accuracy.py --buckets 3    # + FP/FN by CAUSE, 3 examples each
    python tests/tools/call_graph_accuracy.py --ledger       # merge the shapes into the ledger

RECONCILED, NOT GRADED (#3641)
  Like the structural tri-comparison (docs/self_scan/tri_comparison_README.md), a
  disagreement is a discrepancy until someone reads the source. `--buckets` groups each
  one into a SHAPE (language / `call` / cause label / which reader claims it), and
  `--ledger` merges the shapes into docs/self_scan/graph_comparison_ledger.json through
  tri_comparison_ledger.py -- the same module, schema and lifecycle, a separate file. A
  validated entry moves the VALIDATED numbers with the ledger's own credit geometry:
    agree[gitgalaxy]   credit gitgalaxy   -> GitGalaxy was right  (FP becomes TP)
                       no credit          -> GitGalaxy was wrong  (stays FP)
    agree[tree_sitter] credit tree_sitter -> GitGalaxy missed it  (stays FN)
                       no credit          -> tree-sitter was wrong (leaves FN)
  With two readers there is no consensus, so an unvalidated shape counts exactly as it
  does raw: the validated numbers only ever move on a recorded verdict. The --ci gate
  stays on the raw numbers.
    python tests/tools/call_graph_accuracy.py --ci           # gate vs the baseline
    python tests/tools/call_graph_accuracy.py --regenerate   # rewrite the baseline
"""

from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
CRUCIBLE = Path(os.environ.get("LANGUAGE_CRUCIBLE_PATH", REPO_ROOT.parent / "language-crucible"))
BASELINE = REPO_ROOT / "tests" / "call_graph_accuracy_baseline.json"
sys.path.insert(0, str(TOOLS))
import graph_ledger as gl  # noqa: E402

LEDGER = gl.LEDGER

# The languages #3329 scoped for qualifier capture, plus C and Rust: the
# C-style invocation family where tree-sitter's call node is unambiguous.
LANGS = (
    "python",
    "javascript",
    "typescript",
    "java",
    "go",
    "c",
    "cpp",
    "csharp",
    "php",
    "ruby",
    "rust",
    "kotlin",
    "scala",
    "swift",
    "lua",
    "zig",
    "dart",
    "haskell",
    "perl",
    "solidity",
    "apex",
    "powershell",
    "tcl",
    "objective-c",
    "shell",
    "groovy",
    "ada",
    "fortran",
    "matlab",
    "scheme",
    "crystal",
    "fsharp",
    "embedded_python",
)

# Languages measured here for Level-1 call extraction that are not in tree_sitter_accuracy_audit.NODE_MAPS.
_CALL_ONLY_NODE_MAPS: dict[str, dict[str, Any]] = {
    "groovy": {"ts_lang": "groovy", "func_node_types": {"block"}},
    "ada": {"ts_lang": "ada", "func_node_types": {"subprogram_body"}},
    "scheme": {"ts_lang": "scheme", "func_node_types": {"list"}},
}

_GROOVY_CONTROL_KEYWORDS = frozenset(
    {"if", "for", "while", "switch", "catch", "synchronized", "assert", "return", "throw", "super", "this"}
)
_SCHEME_SPECIAL_FORMS = frozenset(
    {
        "define",
        "define-public",
        "define*",
        "define-syntax",
        "define-record-type",
        "define-values",
        "lambda",
        "case-lambda",
        "named-lambda",
        "let",
        "let*",
        "letrec",
        "letrec*",
        "let-values",
        "let*-values",
        "let-syntax",
        "letrec-syntax",
        "if",
        "cond",
        "case",
        "else",
        "when",
        "unless",
        "and",
        "or",
        "begin",
        "do",
        "set!",
        "quote",
        "quasiquote",
        "unquote",
        "unquote-splicing",
        "syntax-rules",
        "syntax-case",
        "import",
        "export",
        "library",
        "include",
        "cond-expand",
        "guard",
        "parameterize",
    }
)
_SCHEME_QUOTED_FORMS = frozenset({"quote", "quasiquote", "syntax-rules"})
# `(import (only (scheme base) car))` holds library names, never a call (#12170)
_SCHEME_DEPENDENCY_FORMS = frozenset({"import", "use-modules", "require"})

CALL_NODE_TYPES = frozenset(
    {
        "call",  # python, ruby
        "call_expression",  # js/ts, c/cpp, go, rust, kotlin, scala, swift, objc
        "constructor_expression",  # swift generic constructor `DownloadResponse<T, E>(...)`
        "message_expression",  # objective-c `[obj msg:x]`
        "new_expression",  # js/ts constructor
        "method_invocation",  # java
        "object_creation_expression",  # java, c#, php
        "invocation_expression",  # c#
        "function_call_expression",  # php
        "member_call_expression",  # php
        "nullsafe_member_call_expression",  # php
        "scoped_call_expression",  # php
        "macro_invocation",  # rust
        "function_call",  # lua
        "instance_expression",  # scala `new Foo(1)`
        "method_call_expression",  # perl `$o->meth(1)`
        "ambiguous_function_call_expression",  # perl `print "x"`, `save $x`
        "func1op_call_expression",  # perl unary built-ins: `shift`, `defined $x`
        "apply",  # haskell `f x y` (curried: the outer applies share the leftmost callee)
        "application_expression",  # f# `f x y`, `Foo(1)` (pipes are `infix_expression`, f# only)
        "infix",  # haskell `f $ x` (any other operator is no call)
        "builtin_function",  # zig: `@intCast(x)` is not a call_expression
        "argument_part",  # dart: the argument list of `f(x)`, `a.f(x)`, `a?.f(x)`, `a..f(x)`
        "const_object_expression",  # dart `const Foo(1)`
        "type_conversion_expression",  # go `[]byte(s)` -- a conversion is a call (C3)
        "command",  # powershell `Get-Item $x`, tcl `puts $x`
        "invokation_expression",  # powershell `$o.Save(1)`, `[Foo]::Make(2)`
        "func",  # groovy `foo(1)`, `a.b.save(x)`
        "procedure_call_statement",  # ada `Foo(1);`, `Init;`
        "subroutine_call",  # fortran `call foo(x)`
    }
)
_CALLEE_FIELDS = ("function", "method", "name", "macro", "constructor", "type", "subroutine")
_MEMBER_FIELDS = ("property", "field", "name", "attribute", "method", "suffix", "selector_name")
_LEAF_SUFFIXES = ("identifier", "constant")
_QUALIFIED_TYPES = frozenset({"scoped_identifier", "qualified_identifier", "scoped_type_identifier"})
_LINE_SLACK = 3  # decorators/annotations/doc comments can move a start line

# #3359: names tree-sitter parses as a call node but the #3327 contract says are
# keywords, never calls (C2) -- language constructs and operator keywords the
# engine's `_calls_out_ignore` now drops. Removed from the tree-sitter side so
# both sides score the same contract instead of the engine losing "recall" for
# following it. Built-ins are NOT here: they are calls (decision 1, #3361).
CONTRACT_NON_CALLS: dict[str, frozenset[str]] = {
    "php": frozenset({"isset", "empty", "unset", "die", "exit", "array", "list"}),
    "csharp": frozenset({"nameof"}),
    # #12170 (owner 2026-12-28): the named casts are keywords, in cpp.py's `_calls_out_ignore`
    "cpp": frozenset({"static_cast", "dynamic_cast", "const_cast", "reinterpret_cast"}),
    "matlab": frozenset({"error", "elseif", "parfor", "case", "spmd", "arguments"}),
    # #10128: Kernel#raise is an error exit, in ruby.py's and crystal.py's `_calls_out_ignore`
    "ruby": frozenset({"raise"}),
    "crystal": frozenset({"raise"}),
    # #5640: shell control-flow keywords and builtins excluded by shell.py's `_calls_out_ignore`,
    # plus POSIX shell special builtins `:` / `[` / `.` (dot-sourcing).
    "shell": frozenset(
        {
            ":",
            "[",
            ".",
            "echo",
            "printf",
            "cd",
            "read",
            "test",
            "eval",
            "exec",
            "exit",
            "return",
            "shift",
            "set",
            "unset",
            "export",
            "local",
            "readonly",
            "declare",
            "typeset",
            "source",
            "true",
            "false",
            "trap",
            "wait",
            "break",
            "continue",
            "pushd",
            "popd",
        }
    ),
    # Tcl control-flow and declaration keywords excluded by tcl.py's `_calls_out_ignore` and
    # `_CALLS_OUT_GLOBAL_IGNORE` (C2).
    "tcl": frozenset(
        {
            "proc",
            "namespace",
            "source",
            "if",
            "elseif",
            "else",
            "for",
            "foreach",
            "while",
            "switch",
            "return",
            "variable",
            "package",
            "global",
            "then",
            "break",
            "continue",
            "error",
            "try",
            "catch",
            "finally",
        }
    ),
}

# tree-sitter-tcl gives these built-in commands dedicated AST node types instead of `command`;
# scoped to `tcl` only so `set` never collides with Python's set literal node (C3 / #3361).
_TCL_BUILTIN_NODE_TYPES: dict[str, str] = {
    "set": "set",
    "expr_cmd": "expr",
    "regexp": "regexp",
}

# Gate tolerance, in percentage points, before --ci calls a drop a regression.
TOLERANCE_PP = 0.5


# ----------------------------------------------------------------------------- tree-sitter side


def _leaf_name(node: Any, depth: int = 0) -> str | None:
    """The rightmost identifier a callee expression names."""
    if node is None or depth > 8:
        return None
    # An IIFE (`func() { ... }()`), curried / multi-arg-list outer call (`f(a)(b)`), or computed
    # subscript / dynamic-field call (`obj[method](x)`, matlab `s.(field)(x)`) has no static callee
    # name of its own (the inner call is visited independently). Walking its children would grab an
    # argument or body identifier.
    if node.type in (
        "func_literal",
        "function_definition",
        "call_expression",
        "call",
        "function_call",
        "subscript_expression",
        "indexing_expression",  # kotlin `xs[i](v)`, `xs[i]!!(v)`: `i` is the index, not the callee
        "indirect_access",
    ):
        return None
    if node.type == "destructor_name":  # c++ `p->~AABB()` calls `~AABB`, not the type `AABB` (#10128)
        return "".join(node.text.decode("utf-8", "replace").split())
    if node.type == "generic_function":  # rust `collect::<Vec<_>>()`: the function, not the type
        return _leaf_name(node.child_by_field_name("function"), depth + 1)
    if node.type in (
        "generic_name",
        "generic_type",
        "user_type",
    ):  # c# `OfType<T>()`, java `new HashMap<K, V>()`, swift `DownloadResponse<T, E>()`
        return _leaf_name(node.named_children[0], depth + 1) if node.named_children else None
    if node.type == "stable_type_identifier" and node.named_children:  # scala `new util.HashSet[T]()`
        return _leaf_name(node.named_children[-1], depth + 1)
    if node.type in _QUALIFIED_TYPES:  # `ControlFlow::Continue`, `OS::get_singleton`
        child = node.child_by_field_name("name")
        return _leaf_name(child, depth + 1) if child is not None else None
    # solidity `t.call{value: v}(d)` names the call, not `value`
    if node.type == "struct_expression" and node.named_children:
        return _leaf_name(node.named_children[0], depth + 1)
    if node.type in ("function", "method") and not node.named_children:  # perl `Foo::bar` -> `bar`
        return node.text.decode("utf-8", "replace").rsplit("::", 1)[-1]
    if node.type.endswith(_LEAF_SUFFIXES) or node.type == "name":
        return node.text.decode("utf-8", "replace")
    for field in _MEMBER_FIELDS:
        child = node.child_by_field_name(field)
        if child is not None:
            return _leaf_name(child, depth + 1)
    for child in reversed(node.named_children):
        got = _leaf_name(child, depth + 1)
        if got:
            return got
    return None


def _is_subscript(node: Any) -> bool:
    """swift parses `headers["k"]` as a call whose argument list opens with `[`, and tree-sitter-matlab
    parses cell-array indexing `v{i}` / `g.params{:}` as a `function_call` delimited by `{`: an index is no call (C3)."""
    if node.type == "function_call" and any(c.type == "{" for c in node.children):
        return True
    suffix = next((c for c in node.named_children if c.type == "call_suffix"), None)
    args = suffix.named_children[0] if suffix is not None and suffix.named_children else None
    return args is not None and args.type == "value_arguments" and args.children[0].type == "["


def _hs_callee(node: Any) -> str | None:
    """haskell `f x y` is apply(apply(f, x), y): the callee is the leftmost function of the chain.
    `f $ x` applies its left operand and `x & f` its right one, so those two infixes are calls too."""
    if node.type == "infix":
        op = node.child_by_field_name("operator")
        if op is None or op.text not in (b"$", b"&"):
            return None
        fn = node.child_by_field_name("left_operand" if op.text == b"$" else "right_operand")
    else:
        fn = node.child_by_field_name("function")
    for _ in range(64):
        if fn is None or fn.type != "apply":
            break
        fn = fn.child_by_field_name("function")
    if fn is not None and fn.type == "qualified":  # `Map.insert`: the id after the module
        fn = fn.child_by_field_name("id")
    return fn.text.decode("utf-8", "replace") if fn is not None and fn.type in ("variable", "constructor") else None


def _hs_unapplied_callee(node: Any) -> str | None:
    """haskell calls that have no application node (#10714): a backtick operator (``a `go` b``, ``(`go` 1)``) and a
    `do` statement, bare or bound, that is one name (`act`, `r <- act`). Not the operator a clause or a fixity
    declaration names (``x `plus` y = ..``), and not a name the declaration binds (a local value)."""
    if node.type == "infix_id":
        par = node.parent
        if par.type == "fixity" or (par.type == "infix" and par.parent.type == "function"):
            return None
        fn = node.named_children[0] if node.named_children else None
    elif node.type in ("exp", "bind") and node.parent is not None and node.parent.type == "do":
        fn = node.named_children[-1] if node.named_children else None
    else:
        return None
    if fn is not None and fn.type == "qualified":
        fn = fn.child_by_field_name("id")
    if fn is None or fn.type != "variable" or fn.text in _hs_bound_names(node):
        return None
    return fn.text.decode("utf-8", "replace")


def _hs_bound_names(node: Any) -> set[bytes]:
    """The parameters, pattern variables and local names of the top-level declaration holding `node`."""
    top = node
    while top.parent is not None and top.parent.type != "declarations":
        top = top.parent
    names: set[bytes] = set()
    stack = [(top, False)]
    while stack:
        cur, binds = stack.pop()
        if binds and cur.type == "variable":
            names.add(cur.text)
        if cur.type in ("function", "bind") and cur.id != top.id:
            name = cur.child_by_field_name("name")
            if name is not None:
                names.add(name.text)
        pattern = cur.child_by_field_name("pattern")
        for child in cur.children:
            is_pattern = child.type == "patterns" or (pattern is not None and child.id == pattern.id)
            stack.append((child, binds or is_pattern))
    return names


_HS_PATTERN_SPINE = frozenset({"apply", "parens", "infix", "tuple", "list", "as_pattern", "irrefutable"})


def _hs_is_pattern(node: Any) -> bool:
    """haskell `isPara (Para _) = True`, `Left e -> ..`, `\\(Just x) -> ..`: tree-sitter parses a constructor
    pattern as an `apply`, but a pattern is no call (C3). True when `node` sits in a pattern position."""
    cur = node
    while cur.parent is not None:
        par = cur.parent
        if par.type == "patterns":
            return True
        pat = par.child_by_field_name("pattern")
        if pat is not None and pat.id == cur.id:
            return True
        if par.type not in _HS_PATTERN_SPINE:
            return False
        cur = par
    return False


def _dart_wraps_callee(node: Any) -> bool:
    """A selector between the callee and its arguments: the `!` of `f!(x)`, or the `<T>` of `f<T>!(x)`."""
    if node is None or node.type != "selector":
        return False
    if not node.named_children:
        return node.text == b"!"
    return node.named_children[0].type == "type_arguments"


def _dart_callee(node: Any) -> str | None:
    """dart has no call node: `a.b.save(x)` is identifier, selector(.b), selector(.save), selector(argument_part).

    The call is the `argument_part`; its callee is the name just before it: the identifier, or the
    selector (`.save`, `?.save`) or cascade selector (`..save`) holding one. A null assertion (`f!(x)`) and
    explicit type arguments before one (`f<T>!(x)`) are selectors of their own, stepped over (#10126).
    """
    if node.type != "argument_part":
        # `const Foo(1)` opens with a `const_builtin` token; `const Foo.named(1)` names `named` (the
        # rightmost identifier, as for `a.b.save()`): the callee is the last name before `arguments` (#6454)
        named = [c for c in node.named_children if c.type in ("identifier", "type_identifier")]
        return _leaf_name(named[-1]) if named else None
    parent = node.parent
    prev = parent.prev_named_sibling if parent is not None and parent.type == "selector" else node.prev_named_sibling
    while _dart_wraps_callee(prev):
        prev = prev.prev_named_sibling
    if prev is None:
        return None
    if prev.type == "identifier":
        return prev.text.decode("utf-8", "replace")
    holder = prev.named_children[0] if prev.type == "selector" and prev.named_children else prev
    ident = next((c for c in holder.named_children if c.type == "identifier"), None)
    return ident.text.decode("utf-8", "replace") if ident is not None else None


_PS_QUALIFIED = re.compile(r"^[A-Za-z_][\w.]*\\([A-Za-z]\w*-[\w-]+)$")


def _ps_tcl_callee(node: Any) -> str | None:
    """powershell and tcl `command` nodes and powershell `invokation_expression`.

    powershell: the callee is the `command_name` field when it is a plain `command_name` token; a
    `command_name_expr` (`& $g`, `. ./a.ps1`) is dynamic or dot-sourcing, no named call. A method call
    names the `member_name` (`$o.Save(1)`, `[Foo]::Make(2)`); a property read has no `argument_list`.
    tcl: the callee is the first word (`name` field); `ns::k` names its rightmost segment, as the engine does.
    """
    if node.type == "invokation_expression":
        member = next((c for c in node.named_children if c.type == "member_name"), None)
        has_args = any(c.type == "argument_list" for c in node.named_children)
        return member.text.decode("utf-8", "replace") if member is not None and has_args else None
    name = node.child_by_field_name("name")
    if name is not None:  # tcl, bash (shell)
        if name.type == "simple_word":
            return name.text.decode("utf-8", "replace").rsplit("::", 1)[-1]
        if name.type == "command_name" and name.named_children and name.named_children[0].type == "word":
            return name.named_children[0].text.decode("utf-8", "replace")
        return None
    cname = node.child_by_field_name("command_name")
    if cname is not None and cname.type == "command_name":
        # `Module\Verb-Noun` names the module's function, as the engine does (#11127). A path keeps its text.
        return _PS_QUALIFIED.sub(r"\1", cname.text.decode("utf-8", "replace"))
    return None


def _ps_constructed(node: Any) -> str | None:
    """The class powershell's `[Box]::new(1)` or `New-Object [-TypeName] Box` constructs (#10710).

    A dotted name (`[System.Text.StringBuilder]`) is a library type and names nothing here, as in the engine.
    """
    if node.type == "invokation_expression":
        if _ps_tcl_callee(node) != "new" or node.named_children[0].type != "type_literal":
            return None
        name = node.named_children[0].text.decode("utf-8", "replace").strip("[] \t")
    else:
        if (_ps_tcl_callee(node) or "").lower() != "new-object":
            return None
        elements = next((c for c in node.named_children if c.type == "command_elements"), None)
        args = [c for c in elements.named_children if c.type != "command_argument_sep"] if elements is not None else []
        if args and args[0].type == "command_parameter" and args[0].text.lower().rstrip(b":") == b"-typename":
            args = args[1:]
        if not args or args[0].type != "generic_token":
            return None
        name = args[0].text.decode("utf-8", "replace")
    return name if re.fullmatch(r"[^\W\d]\w*", name) else None


def _fs_name(node: Any) -> str | None:
    """The name an F# applied expression ends in: `f`, `List.map`, `obj.M<int>`, `a.B().C`.

    A curried inner application, a parenthesised expression, a lambda, an index or an operator
    section names nothing here (an inner application is visited on its own).
    """
    if node.type == "typed_expression" and node.named_children:  # `List<int>()`, `f<int> x`
        node = node.named_children[0]
    if node.type == "dot_expression":  # `a.B().C(1)`: the member after the last dot
        node = node.child_by_field_name("field") or node
    if node.type != "long_identifier_or_op" or not node.named_children:
        return None
    inner = node.named_children[0]
    if inner.type == "long_identifier":
        inner = inner.named_children[-1]
    return inner.text.decode("utf-8", "replace") if inner.type == "identifier" else None


def _fs_callee(node: Any) -> str | None:
    """F# calls: the head of an application, and the applied side of `|>` / `<|`."""
    if node.type == "application_expression":
        return _fs_name(node.named_children[0]) if node.named_children else None
    op = next((c for c in node.named_children if c.type == "infix_op"), None)
    if op is None or len(node.named_children) < 3:
        return None
    if op.text.endswith(b"|>"):  # `x |> f`, `x ||> f`
        return _fs_name(node.named_children[-1])
    return _fs_name(node.named_children[0]) if op.text.startswith(b"<|") else None


def _callee(node: Any) -> str | None:
    if node.type == "modifier_invocation":  # solidity `f() public onlyOwner`, `constructor() Base(1)` (#10714)
        return _leaf_name(node.named_children[0]) if node.named_children else None
    if node.type == "implicit_object_call":  # crystal `map(&.name)` (#10123): the identifier carries the dot
        head = node.named_children[0]
        return head.text.decode("utf-8", "replace").lstrip(".") if head.type == "identifier" else None
    if node.type in ("command", "invokation_expression"):
        return _ps_tcl_callee(node)
    if (
        node.type == "subroutine_call" and node.named_children[:1]
    ):  # fortran `call err%handle(x)` calls `handle` (#10711)
        chain = node.named_children[0]
        if chain.type == "derived_type_member_expression":
            return re.sub(r"\(.*", "", chain.text.decode("utf-8", "replace").rpartition("%")[2], flags=re.S).strip()
    kids = node.named_children if node.type == "infix_expression" else []
    if len(kids) == 3 and kids[1].type == "simple_identifier":  # kotlin `a to b` calls `to` (#12187)
        name = kids[1].text.decode("utf-8", "replace")
        return None if name in ("and", "or", "xor", "shl", "shr", "ushr") else name
    if len(kids) == 3 and kids[1].type == "identifier":  # scala `0 until n` calls `until` (#11127)
        return kids[1].text.decode("utf-8", "replace")  # a symbolic operator is an `operator_identifier`
    if node.type in ("application_expression", "infix_expression"):  # f# (see ts_functions)
        return _fs_callee(node)
    if node.type in ("apply", "infix"):
        return _hs_callee(node)
    if node.type == "func1op_call_expression":  # perl `shift`, `defined $x`: the built-in is the first token
        if not node.children:
            return None
        tok = node.children[0].text.decode("utf-8", "replace")
        # File-test unary operators (`-e`, `-f`, `-d`, `-x`, ...) are operators, not function calls.
        return None if tok.startswith("-") else tok
    if node.type == "builtin_function":
        # the engine names a builtin without its sigil: `@intCast(x)` -> `intCast`
        return node.named_children[0].text.decode("utf-8", "replace").lstrip("@")
    if node.type in ("argument_part", "const_object_expression") or (
        node.type == "new_expression" and node.child_by_field_name("constructor") is None
    ):
        return _dart_callee(node)  # js `new Foo()` has a `constructor` field; dart's does not
    if _is_subscript(node):
        return None
    for field in _CALLEE_FIELDS:
        child = node.child_by_field_name(field)
        if child is not None:  # js/ts `super(x)` is a call (owner ruling 2026-12-28, #12170)
            return "super" if node.type == "call_expression" and child.type == "super" else _leaf_name(child)
    if node.type == "func" and node.named_children and node.named_children[0].type == "identifier":  # groovy
        nm = node.named_children[0].text.decode("utf-8", "replace")
        # `super(x)` / `this(x)` chain to a constructor: a call (owner ruling 2026-12-28, #12170)
        return None if nm in _GROOVY_CONTROL_KEYWORDS - {"super", "this"} else nm
    if node.type in ("call_expression", "instance_expression", "constructor_expression") and node.named_children:
        # kotlin, swift `f(x)` / `Foo<T>(x)` and scala `new Foo(x)` carry no callee field: the callee comes first
        return _leaf_name(node.named_children[0])
    if node.type == "object_creation_expression":  # php: `new Foo(...)` has no field
        for child in node.named_children:
            if child.type in ("name", "qualified_name"):
                name = _leaf_name(child)
                if name in ("self", "static"):
                    # Mirror detector._php_new_self (#8161): `new self()` / `new static()` construct
                    # the enclosing class.
                    cur = node.parent
                    while cur is not None:
                        if cur.type in ("class_declaration", "trait_declaration", "enum_declaration"):
                            cls_name = cur.child_by_field_name("name")
                            if cls_name is not None:
                                return cls_name.text.decode("utf-8", "replace")
                            break
                        cur = cur.parent
                return name
    return None


_UNIT_NAME_SEPARATORS = ("::", ".", "->")


def _is_own_leaf_call(node: Any, callee: str, owner: str) -> bool:
    """#3644: is this call recursion on a qualified unit (`Class::method` calling `method(`)?

    `_pair` drops the unit's own name, but a C++ out-of-class unit is named
    `Class::method` while its recursive call names the bare `method`. Mirrors the
    engine: the leaf is dropped when the call is bare, `this->`/`self.`-qualified
    or qualified by the unit's own class; `child->method(` is another object's
    method and stays a call.
    """
    parts = [owner]
    for sep in _UNIT_NAME_SEPARATORS:
        parts = [p for part in parts for p in part.split(sep)]
    if len(parts) < 2 or callee != parts[-1]:
        return False
    fn = node.child_by_field_name("function")
    if fn is None or fn.type == "identifier":
        return True
    if fn.type in ("field_expression", "member_expression", "attribute"):
        recv = fn.child_by_field_name("argument") or fn.child_by_field_name("object")
        return recv is not None and recv.type in ("this", "self")
    if fn.type == "qualified_identifier":
        scope = fn.child_by_field_name("scope")
        return scope is not None and scope.text.decode("utf-8", "replace") in parts[:-1]
    return False


_KEEP_TREE: list[Any] = [None]


def _body_of(node: Any) -> Any:
    """dart `*_signature` holds no body: it is the next sibling (of the wrapper)."""
    if node.type.endswith("_signature") or node.type == "local_function_declaration":
        top = node
        while top.parent is not None and top.parent.type.endswith("_signature"):
            top = top.parent  # method_signature wraps function_signature
        nxt = top.next_named_sibling
        return nxt if nxt is not None and nxt.type == "function_body" else None
    return None


def _bodies_of(node: Any) -> list[Any]:
    """Every subtree that belongs to `node`'s unit: its body, plus a dart constructor's initializer list (#6454).

    The dart grammar puts `initializers` beside `constructor_signature`, not inside it, so
    `: x = x ?? const Foo(), y = bar()` is outside the signature and the body: the call there
    would otherwise read as a not-a-call (the callee's first textual occurrence is its parameter type).
    """
    bodies = []
    if node.type == "constructor_signature":
        nxt = node.next_named_sibling
        if nxt is not None and nxt.type == "initializers":
            bodies.append(nxt)
    body = _body_of(node)
    if body is not None:
        bodies.append(body)
    return bodies


def _func_name_for_lang(node: Any, lang: str, audit: Any) -> str | None:
    """Function name for `node` under `lang`, handling languages whose grammar nests the name."""
    if lang == "fsharp":
        # C8: a value binding and an argument-less property are no units; their calls stay outside.
        kinds = {c.type for c in node.named_children}
        if node.type == "function_or_value_defn" and "function_declaration_left" not in kinds:
            return None
        if node.type == "method_or_prop_defn" and node.child_by_field_name("args") is None:
            return None
    if lang == "ada" and node.type == "subprogram_body":
        spec = next(
            (c for c in node.named_children if c.type in ("procedure_specification", "function_specification")),
            None,
        )
        nm = spec.child_by_field_name("name") if spec is not None else None
        return nm.text.decode("utf-8", "replace") if nm is not None else None
    if lang == "fortran" and node.type in ("subroutine", "function", "program"):
        hdr = next((c for c in node.named_children if c.type.endswith("_statement")), None)
        nm = hdr.child_by_field_name("name") if hdr is not None else None
        return nm.text.decode("utf-8", "replace") if nm is not None else None
    if lang == "groovy" and node.type == "block" and node.named_children:
        first = node.named_children[0]
        if first.type == "unit" and len(first.named_children) == 1 and first.named_children[0].type == "func":
            fn_node = first.named_children[0]
            if fn_node.named_children and fn_node.named_children[0].type == "identifier":
                nm = fn_node.named_children[0].text.decode("utf-8", "replace")
                return None if nm in _GROOVY_CONTROL_KEYWORDS else nm
        return None
    return audit._get_node_name(node)


def _ts_functions_scheme(root: Any) -> list[tuple[str, int, set[str], Any]]:
    """Scheme S-expression walker: `(define (f x) ...)` / `(define f (lambda ...))` and `(callee ...)`."""
    out: list[tuple[str, int, set[str], Any]] = []
    stack: list[tuple[Any, list[tuple[str, set[str]]]]] = [(root, [])]
    while stack:
        node, owners = stack.pop()
        if node.type == "list" and node.named_children:
            head = node.named_children[0]
            if head.type == "symbol":
                sym = head.text.decode("utf-8", "replace")
                if sym in ("define", "define-public", "define*") and len(node.named_children) >= 2:
                    sig = node.named_children[1]
                    fname: str | None = None
                    if sig.type == "list" and sig.named_children and sig.named_children[0].type == "symbol":
                        fname = sig.named_children[0].text.decode("utf-8", "replace")
                    elif (
                        sig.type == "symbol" and len(node.named_children) >= 3 and node.named_children[2].type == "list"
                    ):
                        rhs = node.named_children[2]
                        if rhs.named_children and rhs.named_children[0].text in (
                            b"lambda",
                            b"case-lambda",
                            b"named-lambda",
                        ):
                            fname = sig.text.decode("utf-8", "replace")
                    if fname:
                        calls: set[str] = set()
                        out.append((fname, node.start_point[0] + 1, calls, node))
                        owners = [*owners, (fname, calls)]
                        stack.extend((child, owners) for child in reversed(node.named_children[2:]))
                        continue
                if sym in _SCHEME_QUOTED_FORMS | _SCHEME_DEPENDENCY_FORMS:
                    continue
                if sym in ("lambda", "named-lambda") and len(node.named_children) >= 3:
                    # Skip parameter list (`named_children[1]`); walk only body expressions.
                    stack.extend((child, owners) for child in reversed(node.named_children[2:]))
                    continue
                if sym in ("let", "let*", "letrec", "letrec*") and len(node.named_children) >= 3:
                    # Named let `(let loop ((x init)) body...)` vs plain `(let ((x init)) body...)`.
                    idx = 2 if node.named_children[1].type == "symbol" else 1
                    bindings = node.named_children[idx]
                    body_children = node.named_children[idx + 1 :]
                    stack.extend((child, owners) for child in reversed(body_children))
                    if bindings.type == "list":
                        for b in reversed(bindings.named_children):
                            if b.type == "list" and len(b.named_children) >= 2:
                                stack.extend((val, owners) for val in reversed(b.named_children[1:]))
                    continue
                if owners and sym not in _SCHEME_SPECIAL_FORMS and sym != owners[-1][0]:
                    owners[-1][1].add(sym)
        stack.extend((child, owners) for child in reversed(node.children))
    return out


def ts_functions(source: bytes, lang: str, audit: Any) -> list[tuple[str, int, set[str], Any]]:
    """(name, start_line, callee names, node) for every function tree-sitter finds."""
    import tree_sitter_language_pack

    spec = audit.NODE_MAPS.get(lang) or _CALL_ONLY_NODE_MAPS[lang]
    grammar = audit._grammar_for(lang, spec["ts_lang"], source)
    tree = tree_sitter_language_pack.get_parser(grammar).parse(source)
    _KEEP_TREE[0] = tree  # the returned nodes are only valid while their tree lives
    if lang == "scheme":
        return _ts_functions_scheme(tree.root_node)
    func_types = {"subroutine", "function", "program"} if lang == "fortran" else spec["func_node_types"]
    non_calls = CONTRACT_NON_CALLS.get(lang, frozenset())
    out: list[tuple[str, int, set[str], Any]] = []
    # Haskell defines a multi-clause function as consecutive sibling `function` nodes with the
    # same name (`compactify [] = []` followed by `compactify items = ...`); merge their calls
    # into the first clause so the whole function is compared like-for-like against the engine.
    hs_last_by_parent: dict[int, tuple[str, set[str]]] = {}
    roots = [tree.root_node]
    if lang == "tcl" and tree.root_node.type == "ERROR":  # #10791
        roots = audit._tcl_chunk_roots(tree_sitter_language_pack.get_parser(grammar), source)
    stack: list[tuple[Any, list[tuple[str, set[str]]]]] = [(root, []) for root in reversed(roots)]
    # iterative walk; `owners` is the chain of enclosing function call-sets
    body_owners: dict[int, list[tuple[str, set[str]]]] = {}
    while stack:
        node, owners = stack.pop()
        owners = body_owners.pop(node.id, owners)
        # apart from the chain below: a `do` statement's `bind` is also a function node type there
        if lang == "haskell" and owners and (bare := _hs_unapplied_callee(node)) and bare != owners[-1][0]:
            owners[-1][1].add(bare)
        if node.type in func_types:
            name = _func_name_for_lang(node, lang, audit)
            # C8 (#3641): an anonymous function is no unit of its own -- its calls stay with the
            # enclosing named unit. Only a named function starts a new owner.
            if name:
                parent_id = node.parent.id if node.parent is not None else -1
                prev = hs_last_by_parent.get(parent_id) if lang == "haskell" else None
                if prev is not None and prev[0] == name:
                    calls = prev[1]
                else:
                    calls = set()
                    start_node = node.named_children[0] if lang == "groovy" and node.named_children else node
                    if lang == "rust":  # #10791: 1.28 puts attributes and doc comments inside function_item
                        start_node = next((c for c in node.children if c.type != "attributes"), node)
                    out.append((name, start_node.start_point[0] + 1, calls, node))
                    if lang == "haskell":
                        hs_last_by_parent[parent_id] = (name, calls)
                owners = [*owners, (name, calls)]
                for body in _bodies_of(node):
                    body_owners[body.id] = owners
                if lang == "groovy":
                    stack.extend((child, owners) for child in reversed(node.named_children[1:]))
                    continue
        elif lang == "ruby" and node.type == "super" and owners:
            owners[-1][1].add("super")  # `super`, `super(x)`: a call (owner 2026-12-28, #12170)
        elif (_is_call_node(node, lang) or (lang == "tcl" and node.type in _TCL_BUILTIN_NODE_TYPES)) and owners:
            if lang == "fortran" and node.type != "subroutine_call":
                pass
            else:
                name = (
                    _TCL_BUILTIN_NODE_TYPES[node.type]
                    if lang == "tcl" and node.type in _TCL_BUILTIN_NODE_TYPES
                    else _callee(node)
                )
                owner, calls = owners[-1]
                if lang == "haskell" and node.type == "apply" and _hs_is_pattern(node):
                    name = None
                if name and name not in non_calls and not _is_own_leaf_call(node, name, owner):
                    if lang == "ruby":
                        calls.update(n for n in _ruby_write_names(node, name) if n != owner)
                    else:
                        calls.add(name)
                if lang == "powershell" and (built := _ps_constructed(node)):
                    calls.add(built)
        stack.extend((child, owners) for child in reversed(node.children))
    return out


def _ruby_write_names(node: Any, name: str) -> list[str]:
    """What a Ruby `call` node calls (#10123): an assigned `a.x` calls `x=`; `a.x += v` calls `x` and `x=`."""
    parent = node.parent
    if node.type != "call" or parent is None or node.child_by_field_name("receiver") is None:
        return [name]
    # `a.x, b.y = ...`, `*a.x = ...`, `(a.x, b) = ...`, `rescue => a.x`
    if parent.type in ("left_assignment_list", "rest_assignment", "destructured_left_assignment", "exception_variable"):
        return [name + "="]
    if parent.type == "for":  # `for a.x in list`
        pattern = parent.child_by_field_name("pattern")
        return [name + "=" if pattern is not None and pattern.id == node.id else name]
    left = parent.child_by_field_name("left")
    if left is None or left.id != node.id:
        return [name]
    if parent.type == "assignment":
        return [name + "="]
    return [name, name + "="] if parent.type == "operator_assignment" else [name]


# ----------------------------------------------------------------------------- engine side


def engine_functions(crucible: Path) -> dict[tuple[str, str], list[tuple[str, int, list[str]]]]:
    """(language, path relative to the scan root) -> [(name, start_line, calls_out_to)]."""
    sys.path.insert(0, str(REPO_ROOT))
    import gitgalaxy
    from gitgalaxy.galaxyscope import main as galaxyscope_main

    if Path(gitgalaxy.__file__).resolve().parents[1] != REPO_ROOT:
        raise SystemExit(f"engine import resolved to {gitgalaxy.__file__}, not {REPO_ROOT} -- set PYTHONPATH")
    out: dict[tuple[str, str], list[tuple[str, int, list[str]]]] = collections.defaultdict(list)
    with tempfile.TemporaryDirectory() as tmp:
        argv = sys.argv
        sys.argv = ["galaxyscope", str(crucible / "data"), "--output", f"{tmp}/c.json", "--db-only"]
        try:
            galaxyscope_main()
        finally:
            sys.argv = argv
        (db,) = Path(tmp).glob("*_master.db")
        conn = sqlite3.connect(db)
        try:
            rows = conn.execute(
                "SELECT fd.language, fd.file_path, fn.func_name, fn.start_line, fn.calls_out_to "
                "FROM function_data fn JOIN file_data fd ON fd.id = fn.file_id"
            ).fetchall()
        finally:
            conn.close()
    for lang, path, name, line, calls in rows:
        lang = str(lang or "").lower()
        if lang in LANGS:
            out[(lang, path)].append((name, int(line or 0), json.loads(calls or "[]")))
    return out


# ----------------------------------------------------------------------------- comparison


def _unscored_chaining(node: Any) -> set[str]:
    """#12187: the names a C# `: base(..)` constructor could chain to (its class's base list).

    The engine lists the parent class there only when the repository declares it; one parsed file cannot
    say whether it does. So neither side scores those names in that constructor.
    """
    if getattr(node, "type", None) != "constructor_declaration" or not any(
        c.type == "constructor_initializer" and any(t.type == "base" for t in c.children) for c in node.children
    ):
        return set()
    owner = node.parent.parent if node.parent is not None else None
    bases = [c for c in (owner.named_children if owner is not None else []) if c.type == "base_list"]
    return {name for base in bases for c in base.named_children if (name := _leaf_name(c))}


def _pair(
    gg: list[tuple[str, int, list[str]]], ts: list[tuple[str, int, set[str], Any]]
) -> list[tuple[str, set[str], set[str], Any]]:
    """Match functions by name, then nearest start line within the slack."""
    by_name: dict[str, list[tuple[int, set[str], Any]]] = collections.defaultdict(list)
    for name, line, calls, node in ts:
        by_name[name].append((line, calls, node))
    pairs = []
    for name, line, calls in gg:
        cands = by_name.get(name)
        if not cands:
            continue
        i = min(range(len(cands)), key=lambda k: abs(cands[k][0] - line))
        if abs(cands[i][0] - line) > _LINE_SLACK:
            continue
        _, ts_calls, node = cands.pop(i)
        unscored = {name} | _unscored_chaining(node)
        pairs.append((name, set(calls) - unscored, set(ts_calls) - unscored, node))
    return pairs


# ----------------------------------------------------------------------------- disagreement causes


def _walk(node: Any):
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.children))


def _owner(node: Any, func_types: frozenset[str], top: Any, audit: Any) -> Any:
    """The innermost NAMED function node enclosing `node`, stopping at `top` (C8: an
    anonymous function is part of the unit it is written in)."""
    p = node.parent
    while p is not None and p.id != top.id:
        if p.type in func_types and audit._get_node_name(p):
            return p
        p = p.parent
    return top


_ERROR_SPANS: dict[tuple[int, int], list[tuple[int, int]]] = {}


def _overlaps_parse_error(fn: Any, body: Any) -> bool:
    """True when tree-sitter's tree has an ERROR or MISSING node over the function (a grammar that
    cannot parse the construct, e.g. zig tuple destructuring `_, const x = f();`): the callee is
    absent from the tree because the tree is broken there, not because the call is not one."""
    root = fn
    while root.parent is not None:
        root = root.parent
    key = (root.id, root.end_byte)
    if key not in _ERROR_SPANS:
        _ERROR_SPANS[key] = [
            (n.start_point[0], n.end_point[0]) for n in _walk(root) if n.type == "ERROR" or n.is_missing
        ]
    # rows, not bytes: a broken body starts after the signature ends, on the same line
    lo, hi = fn.start_point[0], (body if body is not None else fn).end_point[0]
    return any(start <= hi and end >= lo for start, end in _ERROR_SPANS[key])


_CRYSTAL_KEYWORDS = frozenset({"as", "begin", "def", "end", "for", "in", "uninitialized"})


def _crystal_split(kind: str, callee: str, fn: Any, bodies: list[Any]) -> str | None:
    """The Crystal labels read off the source text rather than the node shape (None: use the node shape)."""
    if kind == "fn":
        if callee in _CRYSTAL_KEYWORDS:  # the grammar reads a keyword as a call (macro misparse, `uninitialized`)
            return "fn:keyword-read-as-call"
        return "fn:in-ts-parse-error" if fn.has_error else None
    text = b"\n".join(n.text for n in (fn, *bodies))
    if re.search(rb"\." + re.escape(callee.encode()) + rb"[ \t]*=(?![=~>])", text):
        return "fp:setter-assignment"  # `a.x = v` calls `x=`, so `a.x` is the wrong name (calls_out ruling R1)
    if callee[:1].isupper() or callee == "self?":  # a constant or `self?` names a type, never a method
        return "fp:type-name"
    return None


def _is_call_node(node: Any, lang: str) -> bool:
    """A node the callee reader is asked about. F# pipes and Kotlin and Scala named infix calls are infix nodes; other
    grammars' infix is no call. A Solidity modifier or base constructor named in a header runs with the function
    (#10714)."""
    if node.type == "implicit_object_call":  # crystal's `&.name` block shorthand only, not `when .name?`
        return node.parent is not None and node.parent.type == "block_argument"
    if lang == "solidity" and node.type == "modifier_invocation":
        return True
    return node.type in CALL_NODE_TYPES or (lang in ("fsharp", "kotlin", "scala") and node.type == "infix_expression")


def _base_cause(kind: str, callee: str, fn: Any, lang: str, audit: Any, engine_elsewhere: bool) -> tuple[str, Any]:
    """Why one side has `callee` in `fn` and the other does not, as a shape label.

    `kind` is "fp" (engine only) or "fn" (tree-sitter only). Returns the label and
    the node that exemplifies it (None when the name has no node in the function).
    The labels are leads for a person to verify, not verdicts (CLAUDE.md's
    comparative-correctness rule): a `ts-...` label says the ground truth side
    may be the one that is wrong.
    """
    spec = audit.NODE_MAPS.get(lang) or _CALL_ONLY_NODE_MAPS[lang]
    func_types = frozenset({"subroutine", "function", "program"} if lang == "fortran" else spec["func_node_types"])
    bodies = _bodies_of(fn)
    calls = [
        n
        for n in [*_walk(fn), *(n for b in bodies for n in _walk(b))]
        if _is_call_node(n, lang) and _callee(n) == callee
    ]
    # #3799: Crystal's mixed shapes split by what the source says, so each can be judged on its own.
    if lang == "crystal" and (split := _crystal_split(kind, callee, fn, bodies)):
        return split, calls[0] if calls else None
    if kind == "fp":
        if callee in CONTRACT_NON_CALLS.get(lang, ()):
            return "fp:contract-non-call", None
        for n in calls:  # tree-sitter sees the call, but gives it to an inner function
            inner = _owner(n, func_types, fn, audit)
            if inner.id != fn.id:
                return f"fp:inner-named-{inner.type}", n
        scope = [*_walk(fn), *(n for b in bodies for n in _walk(b))]
        ids = [n for n in scope if n.text == callee.encode() and not n.children]
        if ids:
            parent = ids[0].parent
            grand = parent.parent if parent is not None else None
            shape = f"{parent.type if parent else '?'}<{grand.type if grand else '?'}"
            return f"fp:not-a-call-in-ts:{shape}", ids[0]
        if _overlaps_parse_error(fn, bodies[-1] if bodies else None):
            return "fp:ts-parse-error", None
        return "fp:outside-ts-function", None
    if engine_elsewhere:
        return "fn:engine-attributes-to-another-function", calls[0] if calls else None
    if not calls:
        return "fn:?", None
    n = calls[0]
    field = next((n.child_by_field_name(f) for f in _CALLEE_FIELDS if n.child_by_field_name(f) is not None), None)
    shape = f"{n.type}/{field.type if field is not None else '-'}"
    text = (field.text if field is not None else n.text).decode("utf-8", "replace")
    flags = "".join(
        f for f, hit in (("+generic", "<" in text), ("+bang", callee.endswith("!") or "!" in text[-2:])) if hit
    )
    return f"fn:{shape}{flags}", n


# #3799: shapes that mix two answers split by what the source says. Labels only: no count changes.
_FORTRAN_MIXED_NODES = tuple(f"call_expression<{p}" for p in ("assignment_", "math_", "logical_", "relational_"))
_SHELL_KEYWORDS = frozenset({"then", "fi", "do", "done", "else", "elif", "esac"})
_OBJC_PLATFORMS = frozenset({"ios", "macos", "macosx", "tvos", "watchos"})
_SHELL_PREFIXES = frozenset({"sudo", "nohup", "nice", "time"})  # #5640: they name the command after them
_POWERSHELL_KEYWORDS = frozenset({"else", "elseif"})
_FORTRAN_INTRINSICS = frozenset({"loc", "alog", "alog10"})
# #3799: read in `x = name(..)` and relations too; math_ and logical_ keep the set their verdicts were read on.
_FORTRAN_MORE_INTRINSICS = _FORTRAN_INTRINSICS | {"c_associated", "sngl"}
_OBJC_DIRECTIVES = frozenset({"protocol", "selector", "encode"})
_TEXT_SPLITS = (  # (language, shape, what the unit's text shows (NAME is the callee), the narrower label)
    ("groovy", "fp:not-a-call-in-ts:unit<command", r"(?<![\w.])(?=null\b)NAME\b", "fp:literal-read-as-call"),
    # `Plain{}:_ ->` matches a constructor; `Stream{ .. }` builds one.
    ("haskell", "fp:not-a-call-in-ts:record<infix", r"\bNAME\s*\{[^{}]*\}\s*(?::\s*\w+\s*)?->", "fp:record-pattern"),
    (
        "shell",
        "fp:not-a-call-in-ts:command<compound_statement",
        r"(?m)^[ \t]*(?:exec|nice|nohup|sudo|time)[ \t]+NAME(?![\w-])",
        "fp:command-after-wrapper-prefix",
    ),
    # `... as (i _) { }` names match bindings, in any position.
    ("shell", "fp:ts-parse-error", r"\bas[ \t]*\((?:[^)\n]*[ \t])?NAME(?![\w:])", "fp:match-binding-name"),
    # A macro with no `;` swallows the next statement into one declaration.
    (
        "c",
        "fp:not-a-call-in-ts:function_declarator<declaration",
        r"(?m)^[ \t]*[A-Z]\w*_[A-Z0-9_]+[ \t]*\r?\n[ \t]*NAME[ \t]*\(",
        "fp:statement-joined-to-macro-line",
    ),
    # `p->~Type()` calls the destructor; the member call is in the text.
    ("cpp", "fp:ts-parse-error", r"(?:\.|->)\s*(?=~)NAME\s*\(", "fp:explicit-destructor-call"),
)
_OBJC_AVAILABILITY = re.compile(r"[A-Z]+(?:_[A-Z]+)*_(?:AVAILABLE|UNAVAILABLE|DEPRECATED)\w*")


def _is_indexed_target(start: int, end: int, source: bytes) -> bool:
    """`name(...) = ...` opening a Fortran statement, not a line that continues the one above."""
    before = source[:start].decode("utf-8", "replace").split("\n")
    if before[-1].strip():
        return False
    code = [ln.split("!")[0].rstrip() for ln in before[:-1]]
    if next((ln for ln in reversed(code) if ln), "").endswith("&"):
        return False
    rest = source[end : end + 400].decode("utf-8", "replace").lstrip()
    depth = 0
    for i, ch in enumerate(rest):
        depth += (ch == "(") - (ch == ")")
        if depth == 0:
            return i > 0 and re.match(r"\s*=(?!=)", rest[i + 1 :]) is not None
    return False


def _is_later_selector_keyword(text: str, start: int) -> bool:
    """The `name:` at `start` follows another keyword of the same Objective-C message."""
    depth, seen = 0, []
    for ch in reversed(text[:start]):
        if ch in ")]}":
            depth += 1
        elif ch in "([{":
            if depth == 0:
                return ch == "[" and re.search(r"\w:", "".join(seen)) is not None
            depth -= 1
        elif depth == 0:
            if ch == ";":
                return False
            seen.insert(0, ch)
    return False


def _in_attribute(node: Any) -> bool:
    while node is not None:
        if node.type == "attribute":
            return True
        node = node.parent
    return False


def _fortran_name_split(callee: str, unit: bytes, source: bytes) -> str | None:
    """What settles `name(..)` in an expression: a form only a call takes, or the file showing an array."""
    if callee.lower() in _FORTRAN_MORE_INTRINSICS:
        return "fp:intrinsic-function"
    word = re.escape(callee.encode())
    code = re.sub(rb"(?m)![^\n'\"]*$", b"", unit)
    arguments = []
    for m in re.finditer(rb"(?i)(?<![\w%%])%s\s*\(" % word, code):
        depth, end = 1, m.end()
        while depth and end < len(code):
            depth += {b"(": 1, b")": -1}.get(code[end : end + 1], 0)
            end += 1
        arguments.append(code[m.end() : end - 1])
    for argument in arguments:
        top = re.sub(rb"'[^'\n]*'|\"[^\"\n]*\"", b"", argument)
        while (flat := re.sub(rb"\([^()]*\)", b"", top)) != top:
            top = flat
        if re.search(rb"(?:^|,)[\s&]*[A-Za-z]\w*\s*=(?!=)", top):
            return "fp:keyword-argument-call"  # `f(rc=rc)`: a subscript takes no name
    typed = rb"(?im)^\s*(?:character|logical|real|type\s*\()[^!\n]*::[^!\n]*(?<![\w%%])%s(?![\w(])"
    for argument in arguments:
        name = argument.strip()
        if re.fullmatch(rb"[A-Za-z]\w*", name) and re.search(typed % name, code):
            return "fp:non-integer-argument-call"  # a subscript is an integer
    if re.search(rb"(?i)\bsize\s*\(\s*%s\s*[,)]" % word, re.sub(rb"(?m)![^\n'\"]*$", b"", source)):
        return "fp:array-the-file-sizes"  # `SIZE(name)` asks for an array's extent
    return None


def _fortran_use_only(callee: str, source: bytes) -> bool:
    """The file imports `callee` by name on a `use M, only:` list (continuation lines joined)."""
    code = re.sub(rb"(?m)!.*$", b"", source)
    code = re.sub(rb"&[ \t]*\r?\n[ \t]*&?", b" ", code)
    for names in re.findall(rb"(?im)^[ \t]*use\b[^\n]*?\bonly[ \t]*:([^\n]*)", code):
        local = [item.split(b"=>")[0].strip().lower() for item in names.split(b",")]
        if callee.lower().encode() in local:
            return True
    return False


def _split_cause(
    label: str, node: Any, callee: str, fn: Any, lang: str, audit: Any, calls: list[Any], corpus: Any = None
) -> str:
    """A narrower label for one occurrence of a mixed shape, or `label` unchanged."""
    elsewhere = label == "fn:engine-attributes-to-another-function"
    if lang == "fortran" and elsewhere and calls:
        # The ground truth's unit runs on past its own `end` and holds a sibling's calls.
        name = _func_name_for_lang(fn, lang, audit) or ""
        end = re.search(rb"(?im)^\s*end\s*(?:subroutine|function)\s+%s\b" % re.escape(name).encode(), fn.text)
        if name and end and all(n.start_byte - fn.start_byte >= end.end() for n in calls):
            return "fn:engine-attributes-past-unit-end"
    if lang == "fortran" and label.startswith("fp:not-a-call-in-ts:") and node is not None:
        if not any(part in label for part in _FORTRAN_MIXED_NODES):
            return label
        root = node
        while root.parent is not None:
            root = root.parent
        source = root.text
        scope = [*_walk(fn), *(n for b in _bodies_of(fn) for n in _walk(b))]
        ids = [n for n in scope if n.text == callee.encode() and not n.children]
        at = root.start_byte
        if any(_is_indexed_target(n.start_byte - at, n.end_byte - at, source) for n in ids):
            return "fp:indexed-assignment-target"
        declared = rb"(?im)^(?!\s*end\b)[^!\n'\"]*\b(?:function|subroutine)\s+%s\b" % re.escape(callee).encode()
        if re.search(declared, source):
            return "fp:function-of-this-file"
        if "<math_" in label or "<relational_" in label:
            if callee.lower() in _FORTRAN_INTRINSICS:
                return "fp:intrinsic-function"
            if re.search(rb"(?<![\w%%])%s\s*\(\s*\)" % re.escape(callee).encode(), fn.text):
                return "fp:empty-argument-call"  # `OS_TYPE()`: an array reference needs a subscript
        if "<assignment_" in label or "<relational_" in label:
            split = _fortran_name_split(callee, fn.text, source)
            if split:
                return split
        if "<assignment_" in label and _fortran_use_only(callee, source):
            return "fp:use-only-imported-name"
    other = _more_splits(label, callee, fn, lang, calls)
    if other:
        return other
    if lang == "ada" and elsewhere and any(n.type == "procedure_call_statement" for n in calls):
        # A statement that is a name can only be a call; `X (I)` in an expression may be indexing.
        return "fn:engine-attributes-statement-call"
    if lang == "ada" and label.startswith("fn:") and calls:
        ada = (
            _ada_split(elsewhere, callee, calls)
            or (_ada_corpus_split(callee, fn, calls, corpus) if elsewhere else None)
            or _ada_own_bounds(callee, calls)
        )
        if ada:
            return ada
    if lang == "powershell" and label == "fp:outside-ts-function":
        return _powershell_non_call(callee, fn) or label
    if lang == "ada" and callee == "Class" and label.startswith("fp:not-a-call-in-ts:attribute_designator<"):
        return "fp:class-wide-conversion"  # `T'Class (X)` converts to a class-wide type; `Class` is no function
    if lang == "objective-c" and label.startswith("fp:not-a-call-in-ts:ERROR<") and callee in _OBJC_PLATFORMS:
        annotation = rf"_AVAILABLE\w*\([^;{{]*(?<![\w.]){callee}\("  # `API_AVAILABLE(ios(10), ...)`
        if re.search(annotation.encode(), fn.text):
            return "fp:availability-annotation"
    if lang == "objective-c" and label.startswith("fp:not-a-call-in-ts:method_declaration"):
        if _OBJC_AVAILABILITY.fullmatch(callee):
            return "fp:availability-annotation"
        text = fn.text.decode("utf-8", "replace")
        word = re.escape(callee)
        keywords = [m.start() for m in re.finditer(rf"(?<![\w.@]){word}:", text)]
        called = re.search(rf"(?<![\w@]){word}\s*\(", text)
        if keywords and not called and all(_is_later_selector_keyword(text, i) for i in keywords):
            return "fp:selector-keyword"
    if lang == "shell" and label == "fn:command/command_name":
        if callee in _SHELL_KEYWORDS:
            return "fn:keyword-read-as-call"
        if "*" in callee:
            return "fn:pattern-read-as-command"
        if calls and all(any(c.type == "ERROR" for c in n.children) for n in calls):
            return "fn:in-ts-parse-error"
        if callee in _SHELL_PREFIXES:
            return "fn:wrapper-prefix-word"
    if lang == "powershell" and label == "fn:command/-":
        if callee.lower() in _POWERSHELL_KEYWORDS:
            return "fn:keyword-read-as-call"
        # `--diff-filter=d`, `-R2RVerification`: the "command" is part of a parameter word.
        if callee.endswith("..") or (calls and all(_in_parameter_word(n) for n in calls)):
            return "fn:fragment-read-as-command"
    if lang == "powershell" and elsewhere and calls and all(_in_attribute(n) for n in calls):
        return "fn:engine-attributes-inside-attribute"
    return label


def _more_splits(label: str, callee: str, fn: Any, lang: str, calls: list[Any]) -> str | None:
    """Further #3799 splits, each settled by the unit's own text."""
    word = re.escape(callee)
    if lang == "crystal" and label == "fn:in-ts-parse-error" and calls:
        return _crystal_parse_error_split(word, fn, calls)
    if lang == "javascript" and label == "fn:call_expression/identifier":
        if callee == "if":
            return "fn:keyword-read-as-call"
        if callee == "require":  # the `import` contract owns it
            return "fn:load-form-read-as-call"
    if lang == "powershell" and label == "fp:ts-parse-error":
        why = _powershell_non_call(callee, fn)
        return why if why == "fp:braced-variable-name" else None
    if lang == "objective-c" and label == "fn:call_expression/identifier" and callee in _OBJC_DIRECTIVES:
        text = fn.text.decode("utf-8", "replace")
        if re.search(rf"@{word}\s*\(", text) and not re.search(rf"(?<![\w@]){word}\s*\(", text):
            return "fn:compiler-directive-read-as-call"
    if lang == "groovy" and label == "fn:func/-" and calls and (split := _groovy_func_split(calls)):
        return split
    if lang == "cpp" and label == "fp:ts-parse-error" and _from_macro_body(callee, fn):
        return "fp:callee-from-macro-body"
    for in_lang, shape, pattern, new in _TEXT_SPLITS:
        if (
            lang == in_lang
            and label.startswith(shape)
            and re.search(pattern.replace("NAME", word), fn.text.decode("utf-8", "replace"))
        ):
            return new
    return None


def _groovy_func_split(calls: list[Any]) -> str | None:
    """What tree-sitter's `func` node is when the source around every one of them says it plainly."""
    root = calls[0]
    while root.parent is not None:
        root = root.parent
    found: set[str | None] = set()
    for n in calls:
        at = n.start_byte - root.start_byte
        head, rest = root.text[:at], root.text[at:]
        line = head.rsplit(b"\n", 1)[-1]
        modifiers = rb"\s*(?:(?:public|protected|private|static|final|synchronized)\s+)*"
        body = rb"\w+\s*\([^()]*\)\s*(?:throws\s+[\w.]+(?:\s*,\s*[\w.]+)*\s*)?\{"
        if head.count(b'"""') % 2:  # a `"""` GString: only `${..}` inside it is code
            interpolated = re.search(rb"\$\{[^}]*$", line)
            found.add("fn:call-in-gstring-interpolation" if interpolated else "fn:string-content-read-as-call")
        elif re.fullmatch(modifiers + rb"(?:void|boolean|[A-Z][\w.<>\[\]]*)\s+", line) and re.match(body, rest):
            found.add("fn:method-declaration-read-as-call")
        elif re.match(rb"\w+[ \t]*\?[ \t]*\r?\n", rest):  # `flag ?` with the branches on the next line
            found.add("fn:ternary-condition-read-as-call")
        else:
            found.add(None)
    return found.pop() if len(found) == 1 else None


def _from_macro_body(callee: str, fn: Any) -> bool:
    """The unit never writes `callee`, but invokes a macro of this file whose body calls it."""
    word = re.escape(callee.encode())
    if re.search(rb"(?<![\w~])%s(?!\w)" % word, fn.text):
        return False
    root = fn
    while root.parent is not None:
        root = root.parent
    code = re.sub(rb"\\\r?\n", b" ", root.text)
    for name, body in re.findall(rb"(?m)^[ \t]*#[ \t]*define[ \t]+(\w+)\([^)\n]*\)(.*)$", code):
        if re.search(rb"(?<!\w)%s\s*\(" % word, body) and re.search(rb"(?<!\w)%s\s*\(" % name, fn.text):
            return True
    return False


def _crystal_parse_error_split(word: str, fn: Any, calls: list[Any]) -> str | None:
    """A unit the broken parse ran past its own `end`, or a parameter it read as a call."""
    root = fn
    while root.parent is not None:
        root = root.parent
    line = root.text[: fn.start_byte - root.start_byte].rsplit(b"\n", 1)[-1]
    indent = len(line) - len(line.lstrip(b" \t"))
    end = re.search(rb"(?m)^[ \t]{%d}end\b" % indent, fn.text)
    if end and all(n.start_byte - fn.start_byte >= end.end() for n in calls):
        return "fn:ts-unit-runs-past-end"
    text = fn.text.decode("utf-8", "replace")
    head = text.split("\n", 1)[0]
    parameter = re.search(rf"\bdef\b[^(]*\((?:[^)]*[,(\s])?{word}\s*[,):=]", head)
    if parameter and not re.search(rf"(?<![\w.]){word}\(|\.{word}\b", text):
        return "fn:parameter-read-as-call"
    return None


def _ada_split(elsewhere: bool, callee: str, calls: list[Any]) -> str | None:
    """The Ada call shapes the source settles by itself. `X (I)` of a name this file does not declare as a
    function may be indexing, so it stays in the mixed label."""
    root = calls[0]
    while root.parent is not None:
        root = root.parent
    source = root.text
    word = re.escape(callee.encode())
    ticks = [
        re.match(rb"(?:[\w.]*\.)?%s\s*'\s*([A-Za-z_]+)" % word, source[n.start_byte - root.start_byte :]) for n in calls
    ]
    if all(ticks):
        if all(t.group(1).lower() == b"class" for t in ticks):  # `T'Class (X)` converts to a class-wide type
            return "fn:engine-attributes-class-wide-conversion" if elsewhere else None
        if all(t.group(1).lower() != b"class" for t in ticks):  # `Natural'Image (N)` applies `Image`
            return "fn:attribute-prefix-read-as-call"
    if not elsewhere:
        return None
    code = re.sub(rb"(?m)--.*$", b"", source)
    declared = rb"(?im)^\s*(?:(?:not\s+)?overriding\s+)?function\s+%s\b" % word
    shadowed = rb"(?im)(?:^|[(;])\s*(?:\w+\s*,\s*)*%s\s*(?:,\s*\w+\s*)*:(?!=)|\bfor\s+%s\s+(?:of|in)\b" % (word, word)
    if re.search(declared, code) and not re.search(shadowed, code):
        return "fn:engine-attributes-function-of-this-file"
    return None


def _ada_own_bounds(callee: str, calls: list[Any]) -> str | None:
    """`Line (Line'First)`: what an array attribute of the same name opens indexes or slices that array."""
    root = calls[0]
    while root.parent is not None:
        root = root.parent
    word = re.escape(callee.encode())
    shape = rb"(?i)(?:[\w.]*\.)?%s\s*\(\s*(?:[\w.]*\.)?%s\s*'\s*(?:first|last|length|range)\b" % (word, word)
    if all(re.match(shape, root.text[n.start_byte - root.start_byte :]) for n in calls):
        return "fn:own-bounds-indexing"
    return None


def _ada_code(source: bytes) -> bytes:
    return re.sub(rb"(?m)--.*$", b"", source)


def _ada_declares_function(word: bytes, code: bytes) -> bool:
    return re.search(rb"(?im)^\s*(?:(?:not\s+)?overriding\s+)?function\s+%s\b" % word, code) is not None


def ada_declarations(sources: list[bytes]) -> dict[str, Any]:
    """What the Ada corpus declares: every function name, and each package spec's code by unit name."""
    functions: set[bytes] = set()
    specs: dict[bytes, bytes] = {}
    for source in sources:
        code = _ada_code(source)
        functions |= {n.lower() for n in re.findall(rb"(?im)^\s*(?:(?:not\s+)?overriding\s+)?function\s+(\w+)", code)}
        unit = re.search(rb"(?im)^(?:private\s+)?package\s+(?!body\b)([\w.]+)", code)
        if unit and not re.search(rb"(?im)^package\s+body\b", code):
            specs[unit.group(1).lower()] = code
    return {"functions": frozenset(functions), "specs": specs}


def _ada_corpus_split(callee: str, fn: Any, calls: list[Any], corpus: Any) -> str | None:
    """The `X (..)` shapes this file cannot settle alone: its spec, the corpus's functions, or the form decide."""
    root = calls[0]
    while root.parent is not None:
        root = root.parent
    code = _ada_code(root.text)
    word = re.escape(callee.encode())
    written = [root.text[n.start_byte - root.start_byte : n.end_byte - root.start_byte] for n in calls]
    # a literal or a `=>` name opening the list: an index is an expression of a discrete type
    if all(re.match(rb"(?i)(?:[\w.'\s]*\.\s*)?%s\s*\(\s*(?:\"|\w+\s*=>)" % word, w) for w in written):
        return "fn:engine-attributes-argument-cannot-index"
    unit_text = _ada_code(fn.text)
    mutated = rb"(?i)\bThis\.%s\.(?:Include|Insert|Replace|Replace_Element|Append|Delete)\b" % word
    # only a variable takes a mutating container operation, so `This.Map (Key)` indexes it (its spec may be absent)
    on_component = all(re.match(rb"(?i)This\.%s\b" % word, w) for w in written)
    if on_component and re.search(mutated, code) and not _ada_declares_function(word, code):
        return "fn:engine-attributes-component-indexed"
    if re.search(rb"(?i)\bfor\s+%s\s+of\b" % word, unit_text) and re.search(
        rb"\b%s\s*\(\s*%s\s*'" % (word, word), unit_text
    ):
        return "fn:engine-attributes-loop-element-indexed"
    if not corpus:
        return None
    body = re.search(rb"(?im)^package\s+body\s+([\w.]+)", code)
    spec = corpus["specs"].get(body.group(1).lower(), b"") if body else b""
    records = b"".join(re.findall(rb"(?is)(?<!end )\brecord\b(.*?)\bend\s+record\b", spec + b"\n" + code))
    component = re.search(rb"(?im)^\s*%s\s*:\s*[\w.]+\s*(?::=[^;]*)?;" % word, records)
    indexed = component is not None and not _ada_declares_function(word, spec + b"\n" + code)
    if indexed and all(re.match(rb"(?i)This\.%s\b" % word, w) for w in written):
        return "fn:engine-attributes-component-indexed"  # `This.Map (Key)` indexes the record's component
    # `This.Name (..)` and `Name (This)` hand over the object itself: a local `Name` elsewhere hides neither
    on_this = all(re.match(rb"(?i)This\.%s\b" % word, w) for w in written)
    if on_this and not component and _ada_declares_function(word, spec + b"\n" + code):
        return "fn:engine-attributes-declared-function"
    if callee.lower().encode() not in corpus["functions"]:
        return None
    of_this = all(re.match(rb"(?i)%s\s*\(\s*This\s*\)" % word, w) for w in written)
    shadowed = rb"(?im)(?:^|[(;])\s*(?:\w+\s*,\s*)*%s\s*(?:,\s*\w+\s*)*:(?!=)|\bfor\s+%s\s+(?:of|in)\b" % (word, word)
    if of_this or not re.search(shadowed, code):
        return "fn:engine-attributes-declared-function"
    return None


def _powershell_non_call(callee: str, fn: Any) -> str | None:
    """Why GitGalaxy has a call tree-sitter has no node for: what the function's own source says the name is."""
    text = bytearray(fn.text)
    for n in _walk(fn):
        if n.type == "comment":
            start, end = n.start_byte - fn.start_byte, n.end_byte - fn.start_byte
            text[start:end] = re.sub(rb"[^\n]", b" ", bytes(text[start:end]))
    code = text.decode("utf-8", "replace")
    word = re.escape(callee)
    if re.search(rf"(?i)\bNew-Object\s+(?:-TypeName\s+)?(?:\w+\.)*{word}\s*\(", code):
        return "fp:new-object-constructor"
    if re.search(rf"(?<![\w.\\/-]){word}\\[A-Za-z]+-\w", code):
        return "fp:module-qualifier"
    whole = rf"(?<![\w-]){word}(?![\w-])"
    unbraced = re.sub(r"\$\{[^}\n]*\}", " ", code)
    command = rf"(?m)(?:^|[|;(&={{])[ \t]*{word}(?![\w.:\\-])"
    if re.search(rf"\$\{{{word}[:}}]", code) and not re.search(command, unbraced):
        return "fp:braced-variable-name"
    if re.search(whole, fn.text.decode("utf-8", "replace")) and not re.search(whole, code):
        return "fp:comment-word"
    return None


def _in_parameter_word(node: Any) -> bool:
    """The whitespace-delimited word `node` starts in opens with `-`."""
    root = node
    while root.parent is not None:
        root = root.parent
    before = root.text[max(0, node.start_byte - 200) - root.start_byte : node.start_byte - root.start_byte]
    return re.search(rb"(?:^|\s)-\S*$", before) is not None


# Where a Scheme `(name ...)` list can sit without applying `name`. Pattern-matching forms map to the index of
# their first clause.
_SCHEME_CLAUSE_FORMS = {"case": 2, "match": 2, "record-case": 2, "nanopass-case": 3, "syntax-case": 3}
_SCHEME_DEFINES = ("define", "define-public", "define*")
_SCHEME_UNSYNTAX = ("unsyntax", "unsyntax_splicing")
_SCHEME_VALUES_FORMS = ("let-values", "let*-values", "letrec-values")


def _scheme_kids(node: Any) -> list[Any]:
    return [c for c in node.named_children if c.type not in ("comment", "block_comment")]


def _scheme_head(node: Any) -> str | None:
    if node.type == "list":
        kids = _scheme_kids(node)
        if kids and kids[0].type == "symbol":
            return str(kids[0].text.decode("utf-8", "replace"))
    return None


def _scheme_index(parent: Any, child: Any) -> int:
    return next((i for i, k in enumerate(_scheme_kids(parent)) if k.id == child.id), -1)


def _scheme_is_signature(signature: Any) -> bool:
    parent = signature.parent
    return parent is not None and _scheme_head(parent) in _SCHEME_DEFINES and _scheme_index(parent, signature) == 1


def _scheme_position(form: Any, fn: Any) -> str:
    """What the list `form` is, inside the define `fn`: "call", or why its head is not applied there."""
    x = form
    while x.id != fn.id and x.parent is not None:
        p = x.parent
        escaped = any(a.type in _SCHEME_UNSYNTAX for a in _scheme_up(form, x))
        if (x.type == "quote" or _scheme_head(x) == "quote") and not escaped:
            return "quoted"
        unquoted = any(a.type in ("unquote", "unquote_splicing") for a in _scheme_up(form, x))
        if (x.type == "quasiquote" or _scheme_head(x) == "quasiquote") and not unquoted:
            return "quoted"
        head, at = _scheme_head(p), _scheme_index(p, x)
        if x.id == form.id:
            if head == "make-port-handler":
                return "method-clause"
            if head in _SCHEME_DEFINES and at == 1:
                return "declaration"
            # `[test body]` in a cond: a bare symbol in front is a value that is tested, not applied.
            if (head == "cond" and at >= 1) or (head == "syntax-case" and at >= 3):
                return "clause-head"
            if head in ("lambda", "case-lambda") and at == 1:
                return "binder"
            # `#:name [name default]` in a define's formals.
            before = x.prev_named_sibling
            if _scheme_is_signature(p) and before is not None and before.text.startswith(b"#:"):
                return "binder"
            if head in ("nanopass-case", "with-output-language") and at == 1:
                return "clause-head"
        g = p.parent
        if g is not None:
            outer, i = _scheme_head(g), _scheme_index(g, p)
            first = _scheme_index(p, x) == 0
            if first and outer in _SCHEME_CLAUSE_FORMS and i >= _SCHEME_CLAUSE_FORMS[outer]:
                return "clause-head"
            if first and outer == "case-lambda" and i >= 1:
                return "binder"
            gg = g.parent
            if first and gg is not None:
                form_name, j = _scheme_head(gg), _scheme_index(gg, g)
                if form_name == "with-syntax" and j == 1:
                    return "clause-head"
                if form_name in _SCHEME_VALUES_FORMS and j == 1:
                    return "binder"
            if x.id == form.id and first:
                named = outer == "let" and len(_scheme_kids(g)) > 2 and _scheme_kids(g)[1].type == "symbol"
                binds = i == (2 if named else 1) and outer in ("let", "let*", "letrec", "letrec*", "do")
                if binds or (outer or "").startswith("for"):
                    return "binder"
        x = p
    # An argument of nanopass `%seq`, or code inside a syntax template, that no unquote or unsyntax evaluates. "syntax" is `#'` in older packs.
    x = form
    while x.id != fn.id and x.parent is not None and x.type not in ("unquote", "unquote_splicing", *_SCHEME_UNSYNTAX):
        if _scheme_head(x.parent) == "%seq" or x.parent.type in ("syntax_quote", "syntax", "quasisyntax"):
            return "template"
        x = x.parent
    return "call"


def _scheme_up(node: Any, top: Any) -> list[Any]:
    """The ancestors of `node` below `top`."""
    out = []
    while node.id != top.id and node.parent is not None:
        node = node.parent
        if node.id != top.id:
            out.append(node)
    return out


def _scheme_defined_name(node: Any) -> bytes | None:
    """The name a `(define (name ...) ...)` or `(define name (lambda ...))` gives its procedure, else None."""
    kids = _scheme_kids(node)
    if _scheme_head(node) not in _SCHEME_DEFINES or len(kids) < 2:
        return None
    if kids[1].type == "list":
        signature = _scheme_kids(kids[1])
        return signature[0].text if signature else None
    if len(kids) > 2 and _scheme_head(kids[2]) in ("lambda", "case-lambda"):
        return kids[1].text
    return None


def _scheme_in_inner_define(form: Any, fn: Any) -> bool:
    """Whether the nearest named procedure around `form` is one nested in `fn` under another name.

    A nested define that repeats `fn`'s name is not told apart: the edge is keyed by that name.
    """
    p = form.parent
    while p is not None and p.id != fn.id:
        name = _scheme_defined_name(p)
        if name is not None:
            return name != _scheme_defined_name(fn)
        p = p.parent
    return False


# Used when no occurrence applies the name; the first position in the source picks the label.
_SCHEME_FN_LABELS = {
    "method-clause": "fn:method-clause-read-as-call",
    "binder": "fn:binding-formals-read-as-call",
    "clause-head": "fn:clause-head-read-as-call",
    "quoted": "fn:quoted-template-read-as-call",
}


def _scheme_split(kind: str, callee: str, fn: Any, label: str) -> str:
    """A narrower label for a Scheme shape, read from where the name sits in the define (#3799).

    A tree-sitter-only name keeps `label` when any occurrence applies it: the label then means a real call."""
    forms = [n for n in _walk(fn) if n.id != fn.id and _scheme_head(n) == callee]
    forms.sort(key=lambda n: n.start_byte)
    positions = [(n, _scheme_position(n, fn)) for n in forms]
    if kind == "fn":
        seen = [q for _, q in positions if q != "declaration"]
        if not seen or "call" in seen:
            return label
        return "fn:output-template-form" if "template" in seen else _SCHEME_FN_LABELS[seen[0]]
    if not label.startswith("fp:not-a-call-in-ts"):
        return label
    applied = [n for n, q in positions if q == "call"]
    if any(not _scheme_in_inner_define(n, fn) for n in applied):
        return "fp:applied-form-the-walker-skips"
    if applied:
        return "fp:inner-named-define"
    if any(q in ("quoted", "template") for _, q in positions):
        return label
    return "fp:reference-not-applied"


def _cause(
    kind: str, callee: str, fn: Any, lang: str, audit: Any, engine_elsewhere: bool, corpus: Any = None
) -> tuple[str, Any]:
    """`_base_cause`, narrowed where one syntactic shape holds two different answers."""
    label, node = _base_cause(kind, callee, fn, lang, audit, engine_elsewhere)
    if lang == "scheme":  # its calls are plain `list` nodes, which `_is_call_node` cannot see
        return _scheme_split(kind, callee, fn, label), node
    calls = [
        n
        for n in [*_walk(fn), *(n for b in _bodies_of(fn) for n in _walk(b))]
        if _is_call_node(n, lang) and _callee(n) == callee
    ]
    return _split_cause(label, node, callee, fn, lang, audit, calls, corpus), node


# A function node type that is no named unit: a call inside one is a callback's, and C8 gives it to the
# enclosing function (#3641). Substring match over every grammar's spelling (arrow_function, lambda_expression,
# closure_expression, function_literal, anonymous_function, do_block, ...); `function` alone is the JS expression.
_ANON_UNIT_HINTS = ("arrow", "lambda", "closure", "anonymous", "literal", "function_expression", "block")
_RECEIVER_HINTS = ("member", "attribute", "field", "selector", "navigation", "scoped", "qualified", "dot", "access")
_BARE_HINTS = ("identifier", "name", "simple")


_OWN_FAMILY_FN = (
    "?",
    "in-ts-parse-error",
    "keyword-read-as-call",
    "pattern-read-as-command",
    "wrapper-prefix-word",
    "fragment-read-as-command",
    "method-clause-read-as-call",
    "binding-formals-read-as-call",
    "own-bounds-indexing",
    "clause-head-read-as-call",
    "quoted-template-read-as-call",
    "output-template-form",
    "attribute-prefix-read-as-call",
    "load-form-read-as-call",
    "compiler-directive-read-as-call",
    "ts-unit-runs-past-end",
    "parameter-read-as-call",
)


# #10127: `<call node>/<callee field type>` pairs whose grammar spelling the hints above do not read. Exact
# pairs, read only when no hint matched; a pair not listed stays `other-call-shape`.
_PAIR_FAMILIES = {
    "receiver-qualified-call": (
        "procedure_call_statement/selected_component function_call/selected_component "  # ada
        "function_call/method_index_expression "  # lua `o:m()`
        "method_call_expression/method"  # perl
    ),
    "bare-name-call": (
        "function_call_expression/function ambiguous_function_call_expression/function "  # perl
        "call_expression/template_function "  # c++ `f<T>()`
        "apply/variable"  # haskell
    ),
    "constructor-call": (
        "object_creation_expression/generic_type "  # apex `new List<T>()`
        "apply/constructor"  # haskell, the head of a curried `Con a b`
    ),
    "computed-callee-call": (  # the callee is an expression's value, not a written name
        "call/subscript call/parenthesized_expression "  # python
        "call_expression/parenthesized_expression new_expression/parenthesized_expression "  # c, c++, js, ts
        "call_expression/assignment_expression "  # javascript
        "call_expression/compound_literal_expression "  # c++ `T{}(x)`
        "member_call_expression/encapsed_string function_call_expression/parenthesized_expression"  # php
    ),
}


def _read_through_wrapper(label: str, node: Any) -> str:
    """`label` with its callee type read through a wrapper node: solidity wraps every callee in `expression`,
    and haskell's curried `f a b` nests `apply`. For the family only: the cause label (the ledger key) is kept."""
    kind, _, rest = label.partition(":")
    shape, plus, flags = rest.partition("+")
    if kind != "fn" or node is None or shape not in ("call_expression/expression", "apply/apply"):
        return label
    callee = node.child_by_field_name("function")
    while callee is not None and callee.type in ("expression", "apply"):
        if callee.type == "apply":
            callee = callee.child_by_field_name("function")
        else:
            callee = callee.named_children[0] if len(callee.named_children) == 1 else None
    return label if callee is None else f"fn:{node.type}/{callee.type}{plus}{flags}"


def cause_family(label: str, node: Any = None) -> str:
    """Group a `_cause` label into a named syntactic shape family (#3641 step 1), so a report can say
    "N% of JS FPs are callback attribution" instead of listing one label per node type. `node` is the
    occurrence's call node, needed only where the grammar wraps the callee."""
    kind, _, rest = _read_through_wrapper(label, node).partition(":")
    if kind == "fp":
        if rest.startswith("inner-named-"):
            node = rest[len("inner-named-") :]
            anon = node == "function" or any(h in node for h in _ANON_UNIT_HINTS)
            return "fp:callback-attribution" if anon else "fp:nested-named-function"
        if rest.startswith("not-a-call-in-ts"):
            return "fp:not-a-call-in-ts"
        return label
    if rest.startswith("engine-attributes") or rest in _OWN_FAMILY_FN:
        return label
    shape, plus, _ = rest.partition("+")
    field = shape.partition("/")[2]
    if field in ("-", ""):
        fam = "no-callee-field"
    elif any(h in field for h in _RECEIVER_HINTS):
        fam = "receiver-qualified-call"
    # perl `func1op_call_expression`: the "field" is the built-in's own token
    elif any(h in field for h in _BARE_HINTS) or shape.startswith("func1op_call_expression/"):
        fam = "bare-name-call"
    else:
        fam = next((f for f, pairs in _PAIR_FAMILIES.items() if shape in pairs.split()), "other-call-shape")
    return f"fn:{fam}" + (("+" + rest.partition("+")[2]) if plus else "")


def _example(src: bytes, path: str, node: Any) -> str:
    if node is None:
        return path
    line = src.splitlines()[node.start_point[0]].decode("utf-8", "replace").strip()
    return f"{path}:{node.start_point[0] + 1}: {line[:110]}"


def measure(crucible: Path, samples: int = 0, buckets: int = 0) -> dict[str, dict[str, Any]]:
    sys.path.insert(0, str(TOOLS))
    import tree_sitter_accuracy_audit as audit

    engine = engine_functions(crucible)
    results: dict[str, dict[str, Any]] = {}
    for lang in LANGS:
        tp = fp = fn = funcs = parse_failures = 0
        fps: collections.Counter[str] = collections.Counter()
        fns: collections.Counter[str] = collections.Counter()
        causes: collections.Counter[str] = collections.Counter()
        families: collections.Counter[str] = collections.Counter()
        examples: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
        corpus = None
        if buckets and lang == "ada":
            paths = [crucible / "data" / p for elang, p in sorted(engine) if elang == lang]
            corpus = ada_declarations([p.read_bytes() for p in paths if p.is_file()])
        for (elang, path), gg in sorted(engine.items()):
            if elang != lang:
                continue
            src = crucible / "data" / path
            if not src.is_file():
                continue
            try:
                ts = ts_functions(src.read_bytes(), lang, audit)
            except Exception:  # a parse failure is tree_sitter_accuracy_audit's to report
                parse_failures += 1
                continue
            source = src.read_bytes() if buckets else b""
            engine_names = {c for _, _, calls in gg for c in calls}
            for fname, mine, theirs, node in _pair(gg, ts):
                funcs += 1
                tp += len(mine & theirs)
                fp += len(mine - theirs)
                fn += len(theirs - mine)
                fps.update(mine - theirs)
                fns.update(theirs - mine)
                if not buckets:
                    continue
                for kind, names in (("fp", mine - theirs), ("fn", theirs - mine)):
                    for callee in names:
                        label, ex = _cause(kind, callee, node, lang, audit, callee in engine_names, corpus)
                        causes[label] += 1
                        families[cause_family(label, ex)] += 1
                        if len(examples[label]) < buckets:
                            examples[label].append(
                                {
                                    "file_path": path,
                                    "name": f"{fname} -> {callee}",
                                    "line": ex.start_point[0] + 1 if ex is not None else None,
                                    "text": _example(source, path, ex),
                                }
                            )
        if not funcs:
            continue
        results[lang] = {
            "matched_functions": funcs,
            "parse_failures": parse_failures,
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision_pct": round(100.0 * tp / (tp + fp), 1) if tp + fp else None,
            "recall_pct": round(100.0 * tp / (tp + fn), 1) if tp + fn else None,
        }
        if samples:
            results[lang]["top_fp"] = fps.most_common(samples)
            results[lang]["top_fn"] = fns.most_common(samples)
        if buckets:
            results[lang]["top_causes"] = [
                {"cause": c, "count": k, "examples": examples[c]} for c, k in causes.most_common()
            ]
            results[lang]["top_families"] = [{"cause": c, "count": k} for c, k in families.most_common()]
    return results


# ----------------------------------------------------------------------------- ledger

# The ledger plumbing is shared with import_graph_accuracy.py (graph_ledger.py).
COUNTS = ("tp", "fp", "tp", "fn")


def validated(results: dict[str, dict[str, Any]], ledger_path: Path = LEDGER) -> dict[str, dict[str, Any]]:
    return gl.validated(results, "call", COUNTS, ledger_path)


def render(results: dict[str, dict[str, Any]]) -> str:
    lines = ["| language | functions | precision | recall | TP | FP | FN |", "|---|---|---|---|---|---|---|"]
    for lang, r in results.items():
        lines.append(
            f"| {lang} | {r['matched_functions']} | {r['precision_pct']}% | {r['recall_pct']}% | "
            f"{r['tp']} | {r['fp']} | {r['fn']} |"
        )
    return "\n".join(lines)


def regressions(results: dict[str, dict[str, Any]], baseline: dict[str, dict[str, Any]]) -> list[str]:
    out = []
    for lang, base in baseline.items():
        cur = results.get(lang)
        if cur is None:
            out.append(f"{lang}: no longer measured (baseline had {base['matched_functions']} functions)")
            continue
        out.extend(
            f"{lang}: {metric} {base[metric]} -> {cur.get(metric)}"
            for metric in ("precision_pct", "recall_pct")
            if base.get(metric) is not None and (cur.get(metric) or 0.0) < base[metric] - TOLERANCE_PP
        )
    return out + gl.family_regressions(results, baseline, COUNTS, TOLERANCE_PP)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--samples", type=int, default=0, help="print the N most frequent FP/FN names per language")
    ap.add_argument("--buckets", type=int, default=0, help="classify every FP/FN by cause, N examples each")
    ap.add_argument("--ledger", action="store_true", help="merge the discrepancy shapes into the ledger")
    ap.add_argument("--ci", action="store_true", help="fail on a drop beyond the baseline tolerance")
    ap.add_argument("--regenerate", action="store_true", help="rewrite the committed baseline")
    ap.add_argument("--json", metavar="PATH")
    a = ap.parse_args(argv)
    if not (CRUCIBLE / "data").is_dir():
        print(f"call_graph_accuracy: no crucible at {CRUCIBLE} (set LANGUAGE_CRUCIBLE_PATH)")
        return 2
    buckets = max(a.buckets, gl.LEDGER_EXAMPLES) if a.ledger else a.buckets
    # The family gate and the baseline's `families` need the bucketer even when no report was asked for.
    results = measure(CRUCIBLE, a.samples, buckets or int(a.ci or a.regenerate))
    print(render(results))
    if buckets:
        print(gl.render_causes(results, COUNTS))
        print(gl.render_families(results, COUNTS))
        if a.ledger:
            gl.merge(results, "call")
            print(f"\ncall_graph_accuracy: shapes merged into {LEDGER.relative_to(REPO_ROOT)}")
        print("\n" + gl.render_validated(results, validated(results)))
    if a.samples:
        for lang, r in results.items():
            print(f"\n{lang}  FP: {r['top_fp']}\n{' ' * len(lang)}  FN: {r['top_fn']}")
    if a.json:
        Path(a.json).write_text(json.dumps(results, indent=2) + "\n")
    stripped = {k: {m: v for m, v in r.items() if not m.startswith("top_")} for k, r in results.items()}
    for lang, fams in gl.family_baseline(results).items():
        stripped[lang]["families"] = fams
    if a.regenerate:
        BASELINE.write_text(json.dumps(stripped, indent=2, sort_keys=True) + "\n")
        print(f"call_graph_accuracy: baseline rewritten -> {BASELINE.relative_to(REPO_ROOT)}")
        return 0
    if a.ci:
        if not BASELINE.exists():
            print("call_graph_accuracy: no baseline; run --regenerate")
            return 1
        bad = regressions(stripped, json.loads(BASELINE.read_text()))
        if bad:
            print("call_graph_accuracy: REGRESSION\n  " + "\n  ".join(bad))
            return 1
        print("call_graph_accuracy: OK -- no language dropped beyond the baseline tolerance.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
