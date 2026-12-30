#!/usr/bin/env python3
"""Keyword-family validity test (#8863): does each per-function signal count what its name says?

    python tests/tools/family_oracle.py SCAN_DB --src ROOT              # report, every family, Python
    python tests/tools/family_oracle.py SCAN_DB --src ROOT --lang go    # another language (go rust javascript typescript java c)
    python tests/tools/family_oracle.py SCAN_DB --src ROOT --json OUT   # the same, machine readable
    python tests/tools/family_oracle.py SCAN_DB --src ROOT --gate FLOORS.json   # exit 1 when a family falls below its floor
    python tests/tools/family_oracle.py SCAN_DB --src ROOT --lang go --corpus NAME [--pinned] --update-baseline   # record the cells for the grid
    python tests/tools/family_oracle.py --list-families                 # each family and the sentence it is scored against

GitGalaxy's per-function signals (`function_data.arch_io`, `arch_regex`, `bitwise_ops`, ...) are regex families, written per language in
`gitgalaxy/standards/language_standards/languages/`. A name such as "File & Network I/O" is a promise; this tool checks it. For every
function in a finished scan it asks a real parser what the function does (the oracle), joins the answer to the family column on the same
function (file and start line), and reports per family:

  recall      of the functions where the oracle sees the construct, the share where the family fired
  precision   of the functions where the family fired, the share where the oracle sees the construct
  rho         Spearman rank correlation of the family count with the oracle count
  missed      the tokens most common in the functions the family missed: the candidates for missing keywords

and a status: ok, misses (recall under the bar), over-counts (precision under the bar), both, dead (never fires although the oracle sees the
construct) or no-instances (the oracle never sees it, so nothing can be said).

What the numbers mean, and do not. The oracle is a reading of the family NAME written in `FAMILIES` below, one sentence each. Where a family is
narrow on purpose (`arch_serialization` is unsafe deserialization only), the sentence says so, and the score is against that sentence. A low
recall against a sentence nobody agreed to is a definition question, not a bug: the contracts answer most of #8862, and docs/family_oracle_readings.md records each sentence's verdict against its contract.
Python's oracle is `ast`; Go, Rust, JavaScript, TypeScript, Java and C use tree-sitter (`family_oracle_ts.py`, the `translator` extra); any other language raises a clear error rather than scoring against nothing. Report only: nothing here
runs in CI, and `--gate` is the hook for a ratchet once the floors are agreed.

SCAN_DB is a finished `*_master.db`; `--src` is the directory that was scanned (the database's file paths are looked up under it, then with
leading path parts dropped, so a scan of a copy still resolves). A function the oracle cannot find (a file that no longer parses, a start line
that moved) is counted as unmatched and left out of every ratio.
"""

from __future__ import annotations

import argparse
import ast
import collections
import json
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gitgalaxy.core.source_text import read_source  # noqa: E402

SMALL_N = 10  # fewer oracle functions than this: a cell is too thin to quote
RECALL_BAR = 0.8
PRECISION_BAR = 0.8

# Names the oracle reads. Kept apart from the rules in standards/ on purpose: the oracle is the independent reading.
_FILE_METHODS = frozenset(
    {
        "read",
        "write",
        "readline",
        "readlines",
        "writelines",
        "read_text",
        "write_text",
        "read_bytes",
        "write_bytes",
        "listdir",
        "glob",
        "rglob",
        "iterdir",
        "mkdir",
        "makedirs",
        "unlink",
        "copyfile",
        "rmtree",
    }
)
_REGEX_METHODS = frozenset({"search", "match", "fullmatch", "finditer", "findall", "sub", "subn"})
_CLOCKS = frozenset(
    {
        "time",
        "perf_counter",
        "perf_counter_ns",
        "monotonic",
        "process_time",
        "time_ns",
        "now",
        "utcnow",
        "strftime",
        "strptime",
        "timedelta",
        "today",
        "fromtimestamp",
        "utcfromtimestamp",
        "localtime",
        "gmtime",
        "timezone",
        # #8863: formatting / conversion calls the time_date_logic contract names, not any call on a `time` / `datetime` base
        "isoformat",
        "fromisoformat",
        "mktime",
        "ctime",
        "asctime",
        "timegm",
        "thread_time",
    }
)
_DANGER_CALLS = frozenset({"eval", "exec", "system", "popen", "Popen", "unsafe_load", "_exit", "abort", "exit"})
_SUBPROCESS_CALLS = frozenset({"call", "run", "Popen", "check_output", "check_call"})
_LOG_METHODS = frozenset({"debug", "info", "warning", "warn", "error", "exception", "critical", "log"})
_LOG_OBJECTS = frozenset({"logger", "logging", "log", "_log", "_logger", "LOG"})
_THREAD_NAMES = frozenset(
    {
        "Thread",
        "Pool",
        "Process",
        "ThreadPoolExecutor",
        "ProcessPoolExecutor",
        "Queue",
        "submit",
        "imap",
        "apply_async",
        "create_task",  # #8863: the concurrency contract names async / await tasks
        "gather",
    }
)
_LOCK_NAMES = frozenset({"Lock", "RLock", "Semaphore", "BoundedSemaphore", "acquire", "release", "allocate_lock"})
_SERIAL_BASES = frozenset({"json", "yaml", "pickle", "marshal", "csv", "toml", "tomllib", "ET", "etree", "plistlib"})
_SERIAL_CALLS = frozenset(
    {
        "dump",
        "dumps",
        "load",
        "loads",
        "safe_load",
        "safe_dump",
        "full_load",
        "reader",
        "writer",
        "DictReader",
        "DictWriter",
        "parse",
        "fromstring",
        "tostring",
        "Unpickler",
    }
)
_LAZY_ANNOTATIONS = frozenset({"Generator", "AsyncGenerator", "Iterator", "AsyncIterator"})
_CASTS = frozenset({"int", "str", "float", "bool", "bytes", "list", "dict", "set", "tuple", "cast", "bytearray"})
_TEST_ROOTS = frozenset(
    {"unittest", "pytest"}
)  # a testing framework named: one site per import line or dotted chain (C4, #9623)
_TEST_NAMES = frozenset(
    {"TestCase", "fixture", "patch", "Mock", "MagicMock", "AsyncMock"}
)  # the frameworks' own objects, bare
_BITWISE_OPS = (ast.LShift, ast.RShift, ast.BitXor, ast.BitAnd, ast.BitOr)


@dataclass(frozen=True)
class Family:
    column: str  # function_data column
    oracle: str  # key in the oracle's counts
    sentence: str  # what the oracle counts: the family's contract (gitgalaxy/standards/signal_contracts.py) as the oracle reads it
    rule: str = ""  # the contract family this column reports, so a result can be placed on the language x family grid


FAMILIES: tuple[Family, ...] = (
    Family(
        "struct_branch",
        "branch",
        "decision points: if/elif arms, loops (a comprehension's `for` included), conditional expressions, comprehension filters (not boolean operators: those are short_circuit's, corollary 0; not except handlers, assert, return or break: corollaries 1 and 3)",
        "branch",
    ),
    Family(
        "struct_short_circuit",
        "short_circuit",
        "boolean operators whose right operand is evaluated only when the left does not decide: and, or",
        "short_circuit",
    ),
    Family("args", "args", "declared parameters", "args"),
    Family(
        "struct_closures",
        "closures",
        "anonymous callables: lambdas (nested named functions are declarations, not closures)",
        "closures",
    ),
    Family(
        "struct_comprehensions",
        "comprehensions",
        "comprehensions, generator expressions and map/filter/reduce calls",
        "comprehensions",
    ),
    Family("struct_decorators", "decorators", "decorators on the function itself", "decorators"),
    Family(
        "arch_io",
        "io",
        "opens or reads/writes a file, lists or globs a directory (not path string work, not process exit)",
        "io",
    ),
    Family(
        "arch_regex",
        "regex",
        "evaluates a regular expression: re.* module calls or a match/search/fullmatch/finditer/findall/sub/subn call",
        "regex_execution",
    ),
    Family(
        "arch_time",
        "time",
        "instantiates or computes with a clock or calendar value: now/time/date constructors, durations, formatting and timezone calls",
        "time_date_logic",
    ),
    Family(
        "arch_serialization",
        "serialization",
        "encodes to or decodes from a structured interchange format: json, yaml, csv, xml, pickle, marshal, protobuf calls",
        "serialization_parsing",
    ),
    Family(
        "state_danger",
        "danger",
        "hands control out of the program's semantics: eval, exec, subprocess calls, os.system, process exit",
        "high_risk_execution",
    ),
    Family("state_halt_hits", "sleep", "blocks the thread or forces a delay: sleep calls", "thread_sleeps"),
    Family(
        "state_bailout_hits",
        "bailout",
        "ends the execution context: raise statements and process-exit calls",
        "panics_and_aborts",
    ),
    Family("state_print_hits", "print", "ad-hoc debug output: print calls", "debug_prints"),
    Family(
        "state_cast_hits",
        "cast",
        "explicit type conversion: int, str, float, bool, bytes, list, dict, set, tuple calls",
        "explicit_casts",
    ),
    Family("bitwise_ops", "bitwise", "bitwise operators in operator position: << >> ^ & | ~", "bitwise_ops"),
    Family(
        "lazy_evaluation",
        "lazy",
        "deferred execution: yield / yield from, or a Generator / Iterator annotation (generator expressions are not listed in the contract)",
        "lazy_evaluation",
    ),
    Family("def_telemetry", "telemetry", "logger calls", "telemetry"),
    Family("arch_concurrency", "threads", "threads, pools, processes, queues, executor submits", "concurrency"),
    Family("def_sync_locks", "locks", "locks, semaphores, acquire and release", "sync_locks"),
    Family(
        "arch_globals", "globals", "global / nonlocal statements and reads of os.environ, sys.argv, sys.path", "globals"
    ),
    Family("arch_import", "imports", "import statements inside the function", "import"),
    Family(
        "def_cleanup",
        "cleanup",
        "destroys state or releases a held resource: with blocks, try/finally, close/remove/unlink/rmtree calls, del",
        "cleanup",
    ),
    Family(
        "def_test",
        "test",
        "a site that engages a testing framework: a `test_` case declaration, a unittest `self.assertX(` call, a framework or mock object (unittest, pytest, TestCase, fixture, patch, Mock), one site per import line or dotted chain (not the bare `assert` statement: safety's, corollary 1)",
        "test",
    ),
    Family("is_documented", "doc", "has a docstring (structured documentation)", "doc"),
    Family(
        "def_freeze_hits",
        "freeze",
        "a marker or call that keeps a binding or value from changing: a `Final` annotation, a `frozenset(..)` or "
        "`MappingProxyType(..)` call, `@dataclass(frozen=True)` (not `@final`, which locks a class or a method)",
        "immutability_locks",
    ),
    Family(
        "state_flux",
        "mutation",
        "a write into state that already exists: rebinding a name its scope already bound, an augmented assignment, an attribute or item assignment, a write to a `global` / `nonlocal` name, an in-place container mutator call (not the first binding of a name, not an annotated declaration, not the `global` statement itself)",
        "state_mutation",
    ),
    Family(
        "def_encapsulation",
        "encapsulation",
        "Declaration-position markers that keep a name out of the public surface (#2766): a `_name` def or class "
        "and a `self._x` / `cls._x` binding; a dunder or a use of the name declares nothing",
        "encapsulation",
    ),
    Family(
        "state_pointers",
        "pointer",
        "a site that takes, holds or dereferences a raw memory address through `ctypes` (by the file's import), cffi's "
        "`ffi` or numpy's `.ctypes.data` (not `cast`: safety's, not `ffi.new`: memory_alloc's)",
        "pointers",
    ),
)


class _Counts:
    """Per-function oracle counts and, for each, the tokens that triggered it (for the missed-token list)."""

    def __init__(self) -> None:
        self.n: collections.Counter[str] = collections.Counter()
        self.tokens: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)

    def add(self, key: str, token: str | None = None) -> None:
        self.n[key] += 1
        if token:
            self.tokens[key][token] += 1


def _call_names(call: ast.Call) -> tuple[str | None, str | None]:
    """(method or function name, base name) of a call: `re.search(..)` -> ("search", "re"); `f(..)` -> ("f", None)."""
    func = call.func
    if isinstance(func, ast.Attribute):
        base = func.value
        return func.attr, base.id if isinstance(base, ast.Name) else None
    if isinstance(func, ast.Name):
        return func.id, None
    return None, None


def _is_calendar_constructor(name: str, base: str | None) -> bool:
    """A calendar value built by its constructor, which the time_date_logic contract names ("a now/time/date constructor").

    #9611: bare `datetime(..)` / `date(..)` and the `datetime.date/combine(..)` / `date.fromordinal(..)` constructors. Only the bare name or a
    `datetime` / `date` base counts: an `x.date()` method call (a datetime's date part, not a construction) and a `def date` stay out."""
    if base is None:
        return name in ("datetime", "date")
    return base in ("datetime", "date") and name in ("date", "combine", "fromordinal")


def _count_call(call: ast.Call, c: _Counts) -> None:
    name, base = _call_names(call)
    if name is None:
        return
    if name == "print":
        c.add("print", name)
    if name == "open" or name in _FILE_METHODS:
        c.add("io", name)
    if base == "re" or name in _REGEX_METHODS:
        c.add("regex", name)
    if name in _CLOCKS or _is_calendar_constructor(name, base):
        c.add("time", name)
    if (base in _SERIAL_BASES and name in _SERIAL_CALLS) or name in (
        "literal_eval",
        "unsafe_load",
        "SerializeToString",
        "ParseFromString",
        "MessageToJson",
    ):
        c.add("serialization", name)
    if name in ("map", "filter", "reduce", "starmap"):
        c.add("comprehensions", name)
    # #12170: `xs.remove(x)` takes an entry out of a live container, which is `state_mutation`'s (cleanup contract C5b)
    if name in ("close", "unlink", "rmtree", "rmdir", "removedirs") or (name == "remove" and base in (None, "os")):
        c.add("cleanup", name)
    if (
        (
            name in _DANGER_CALLS and (name not in ("system", "abort") or base == "os")
        )  # `platform.system()` / `ota.abort()` are not (#8863)
        or (base == "subprocess" and name in _SUBPROCESS_CALLS)
        or (base == "os" and name.startswith(("exec", "spawn")))
    ):
        c.add("danger", name)
    if name == "sleep":
        c.add("sleep", name)
    if name in ("exit", "_exit", "abort", "quit"):
        c.add("bailout", name)
    # `self.logger.info(..)` / `cls._log.debug(..)`: the receiver's last name decides, not only a bare `logger.` (#8862 contract:
    # a call that records a log line through a logging framework)
    recv = call.func.value if isinstance(call.func, ast.Attribute) else None
    recv_name = recv.attr if isinstance(recv, ast.Attribute) else base
    if name in _LOG_METHODS and recv_name in _LOG_OBJECTS:
        c.add("telemetry", name)
    if name in _THREAD_NAMES or base in ("threading", "multiprocessing"):
        c.add("threads", name)
    # #8863: `x.release(code)` / `x.acquire(var)` with arguments is another API (a Cython temp release), not a lock
    if (
        name in _LOCK_NAMES
        and not (name == "release" and (call.args or call.keywords))
        and (name != "acquire" or all(isinstance(a, ast.Constant) for a in call.args))
    ):
        c.add("locks", name)
    if isinstance(call.func, ast.Name) and name in _CASTS:
        c.add("cast", name)


def _test_sites(fn: ast.FunctionDef | ast.AsyncFunctionDef, c: _Counts) -> None:
    """The `test` family (docs/test_rule_contract.md): framework-engaging sites, each import line or dotted chain counted once."""
    if fn.name.startswith("test_"):
        c.add("test", "test_")
    inner: set[int] = set()  # members of a chain already counted whole
    for node in ast.walk(fn):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            mods = [node.module or ""] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
            named = [a.name for a in node.names] if isinstance(node, ast.ImportFrom) else []
            if any(m.split(".")[0] in _TEST_ROOTS for m in mods) or any(n in _TEST_NAMES for n in named):
                c.add("test", "import")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            f = node.func
            if (
                isinstance(f.value, ast.Name)
                and f.value.id in ("self", "cls")
                and re.match(r"assert[A-Z]", f.attr)
                and id(f) not in inner
            ):
                c.add("test", f.attr)
    for node in ast.walk(fn):
        if isinstance(node, ast.Attribute) and id(node) not in inner:
            root: ast.expr = node
            chain = [node]
            while isinstance(root, ast.Attribute):
                root = root.value
                if isinstance(root, ast.Attribute):
                    chain.append(root)
            if isinstance(root, ast.Name) and root.id in _TEST_ROOTS:
                inner.update(id(x) for x in chain)
                inner.add(id(root))
                c.add("test", root.id)
    for node in ast.walk(fn):
        if isinstance(node, ast.Name) and id(node) not in inner and (node.id in _TEST_ROOTS or node.id in _TEST_NAMES):
            c.add("test", node.id)


_MUTATOR_METHODS = frozenset(
    {
        "append",
        "appendleft",
        "extend",
        "insert",
        "pop",
        "popleft",
        "popitem",
        "remove",
        "discard",
        "clear",
        "add",
        "update",
        "setdefault",
        "sort",
        "reverse",
    }
)
_FILE_MODULES = frozenset({"os", "shutil"})  # `os.remove(path)` mutates no container


def _write_sites(fn: ast.FunctionDef | ast.AsyncFunctionDef, c: _Counts) -> None:
    """`state_mutation` (#11125): first binding or write, scope by scope, in source order.

    "First" is textual, so an assignment in an `else:` arm after one in the `if:` arm reads as a write.
    One assignment statement is one site, however many targets it has.
    """

    def scope(owner: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        bound: set[str] = set()
        outer: set[str] = set()  # names this scope declares `global` / `nonlocal`: they exist already
        if not isinstance(owner, ast.ClassDef):
            a = owner.args
            params = (*a.posonlyargs, *a.args, *a.kwonlyargs, a.vararg, a.kwarg)
            bound.update(p.arg for p in params if p is not None)

        def writes(target: ast.expr) -> bool:
            if isinstance(target, ast.Name):
                return target.id in bound or target.id in outer
            if isinstance(target, (ast.Tuple, ast.List)):
                return any(writes(e) for e in target.elts)
            if isinstance(target, ast.Starred):
                return writes(target.value)
            return isinstance(target, (ast.Attribute, ast.Subscript))

        def visit(node: ast.AST) -> None:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                bound.add(node.name)
                scope(node)
                return
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                outer.update(node.names)
            elif isinstance(node, ast.Assign) and any(writes(t) for t in node.targets):
                c.add("mutation", "=")
            elif isinstance(node, ast.AugAssign):
                c.add("mutation", "augmented")
            elif isinstance(node, ast.Delete) and isinstance(node.targets[0], ast.Subscript):
                c.add("mutation", "del")
            elif isinstance(node, ast.NamedExpr) and writes(node.target):
                c.add("mutation", ":=")
            elif isinstance(node, ast.Call):
                name, base = _call_names(node)
                method = isinstance(node.func, ast.Attribute) and base not in _FILE_MODULES
                if (name == "setattr" and base is None) or (method and name in _MUTATOR_METHODS):
                    c.add("mutation", name)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                bound.add(node.id)
            elif isinstance(node, ast.alias):
                bound.add(node.asname or node.name.split(".")[0])
            elif isinstance(node, ast.ExceptHandler) and node.name:
                bound.add(node.name)
            # an assignment's value runs before its targets bind
            children = list(ast.iter_child_nodes(node))
            if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
                children.sort(key=lambda child: child is not node.value)
            for child in children:
                visit(child)

        for statement in owner.body:
            visit(statement)

    scope(fn)


_FREEZE_CALLS = frozenset({"frozenset", "MappingProxyType", "mappingproxy"})


def _freeze_sites(fn: ast.FunctionDef | ast.AsyncFunctionDef, c: _Counts) -> None:
    """`immutability_locks` (#11125). An annotation that only names an immutable type (`x: frozenset[str]`) locks nothing."""
    for node in ast.walk(fn):
        if isinstance(node, (ast.arg, ast.AnnAssign)) and node.annotation is not None:
            for part in ast.walk(node.annotation):
                if getattr(part, "id", getattr(part, "attr", None)) == "Final":
                    c.add("freeze", "Final")
        elif isinstance(node, ast.Call):
            name, _base = _call_names(node)
            if name in _FREEZE_CALLS:
                c.add("freeze", name)
            elif name == "dataclass" and any(
                k.arg == "frozen" and isinstance(k.value, ast.Constant) and k.value.value is True for k in node.keywords
            ):
                c.add("freeze", "frozen=True")


def _private_name(name: str) -> bool:
    """`_single` and `__mangled` keep a name off the public surface; dunders are the public protocol (C1)."""
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def _encapsulation_sites(fn: ast.AST, c: _Counts) -> None:
    """Declarations of a private name (docs/encapsulation_rule_contract.md, C1): a `_name` def or class, and a
    `self._x` / `cls._x` binding. A read, a call or a plain local declares no member."""
    for node in ast.walk(fn):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if _private_name(node.name):
                c.add("encapsulation", "def" if not isinstance(node, ast.ClassDef) else "class")
            continue
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        while targets:
            target = targets.pop()
            if isinstance(target, (ast.Tuple, ast.List, ast.Starred)):
                targets.extend(ast.iter_child_nodes(target))
            elif (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id in ("self", "cls")
                and _private_name(target.attr)
            ):
                c.add("encapsulation", "self._")


# the ctypes names that build, hold or follow an address (`cast` is safety's; `create_string_buffer` allocates)
_CTYPES_POINTER_NAMES = frozenset(
    {"POINTER", "pointer", "byref", "addressof", "c_void_p", "c_char_p", "c_wchar_p", "string_at", "wstring_at"}
    | {"memmove", "memset", "CFUNCTYPE", "PYFUNCTYPE", "WINFUNCTYPE"}
)
_FFI_POINTER_METHODS = frozenset({"addressof", "from_buffer", "memmove", "string", "unpack", "buffer"})
_NO_CTYPES_IMPORT: tuple[dict[str, str], frozenset[str]] = ({}, frozenset({"ctypes"}))


def _ctypes_bindings(tree: ast.AST) -> tuple[dict[str, str], frozenset[str]]:
    """The names a file's imports bind to ctypes pointer names, and the names that mean the module itself."""
    names: dict[str, str] = {}
    modules = {"ctypes"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(a.asname for a in node.names if a.name == "ctypes" and a.asname)
        elif isinstance(node, ast.ImportFrom) and node.module == "ctypes" and not node.level:
            for alias in node.names:
                if alias.name == "*":
                    names.update((n, n) for n in _CTYPES_POINTER_NAMES)
                elif alias.name in _CTYPES_POINTER_NAMES:
                    names[alias.asname or alias.name] = alias.name
    return names, frozenset(modules)


def _pointer_sites(fn: ast.FunctionDef | ast.AsyncFunctionDef, c: _Counts) -> None:
    """`pointers` (#11125): a name counts by what the file's import binds it to, not by its spelling."""
    names, modules = getattr(fn, "_ctypes", _NO_CTYPES_IMPORT)
    for node in ast.walk(fn):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in names:
            c.add("pointer", names[node.id])
        elif isinstance(node, ast.Attribute):
            base = node.value
            owner = base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else ""
            from_module = isinstance(base, ast.Name) and base.id in modules and node.attr in _CTYPES_POINTER_NAMES
            from_ffi = owner.endswith("ffi") and node.attr in _FFI_POINTER_METHODS
            array_data = owner == "ctypes" and isinstance(base, ast.Attribute) and node.attr in ("data", "data_as")
            if from_module or from_ffi or array_data or node.attr == "from_address":
                c.add("pointer", node.attr)


def python_oracle(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> _Counts:
    """What `fn` (its whole span, nested definitions included) does, counted from its syntax tree."""
    c = _Counts()
    annotation_nodes: set[int] = (
        set()
    )  # `str | None` in a type annotation is a type union, not a bitwise operator on values
    for node in ast.walk(fn):
        ann = getattr(node, "annotation", None) if isinstance(node, (ast.arg, ast.AnnAssign)) else None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            ann = node.returns  # a nested def's return annotation too (#8863)
        if ann is not None:
            annotation_nodes.update(id(x) for x in ast.walk(ann))
    for node in ast.walk(fn):
        if isinstance(
            node, (ast.If, ast.For, ast.While, ast.AsyncFor, ast.IfExp)
        ):  # not handlers or assert: branch contract corollary 1
            c.add("branch")
        elif isinstance(node, ast.BoolOp):
            c.n["short_circuit"] += (
                len(node.values) - 1
            )  # boolean operators are short_circuit's (branch corollary 0, #8939)
        elif isinstance(node, ast.comprehension):
            c.n["branch"] += 1 + len(node.ifs)  # a comprehension's `for` is a loop, each `if` a filter
        if isinstance(node, ast.Lambda):
            c.add("closures", "lambda")
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            c.add("comprehensions")
        if isinstance(node, (ast.Yield, ast.YieldFrom)):
            c.add("lazy", "yield")
        if isinstance(node, ast.Raise):
            c.add("bailout", "raise")
        if isinstance(node, (ast.With, ast.AsyncWith)):
            c.add("cleanup", "with")
        if isinstance(node, ast.Try) and node.finalbody:
            c.add("cleanup", "finally")
        if isinstance(node, ast.Delete) and not isinstance(
            node.targets[0], ast.Subscript
        ):  # `del d[k]` is a write (C5b)
            c.add("cleanup", "del")
        if isinstance(node, (ast.Global, ast.Nonlocal)):
            c.add("globals", "global")
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and (node.value.id, node.attr)
            in {
                ("os", "environ"),
                ("sys", "argv"),
                ("sys", "path"),
            }
        ):
            c.add("globals", f"{node.value.id}.{node.attr}")
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            c.add("imports")
        if id(node) not in annotation_nodes and (
            (isinstance(node, (ast.BinOp, ast.AugAssign)) and isinstance(node.op, _BITWISE_OPS))  # `m |= x` too (#8863)
            or (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert))
        ):
            c.add("bitwise", type(node.op).__name__)
        if isinstance(node, (ast.AsyncFunctionDef, ast.Await, ast.AsyncFor, ast.AsyncWith)):
            c.add("threads", type(node).__name__)  # #8863: async / await is the concurrency family's
        if isinstance(node, ast.Call):
            _count_call(node, c)
    a = fn.args
    c.n["args"] = len(a.posonlyargs) + len(a.args) + len(a.kwonlyargs) + (a.vararg is not None) + (a.kwarg is not None)
    for dec in fn.decorator_list:
        c.add("decorators", ast.unparse(dec).split("(")[0])
    annotations = [
        a.annotation for a in (*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs) if a.annotation is not None
    ]
    for ann in (*annotations, *([fn.returns] if fn.returns is not None else [])):
        for n in ast.walk(ann):
            ident = n.id if isinstance(n, ast.Name) else n.attr if isinstance(n, ast.Attribute) else None
            if ident in _LAZY_ANNOTATIONS:
                c.add("lazy", ident)
    _test_sites(fn, c)
    _write_sites(fn, c)
    _freeze_sites(fn, c)
    _encapsulation_sites(fn, c)
    _pointer_sites(fn, c)
    c.n["doc"] = 1 if ast.get_docstring(fn) else 0
    return c


class _PythonOracle:
    """The interface every language oracle has: `exts`, `families`, `index(text)` -> {(name, line): node}, `count(node)` -> (counts, tokens)."""

    exts = (".py", ".pyi", ".pyw")
    families = FAMILIES

    @staticmethod
    def index(text: str) -> dict:
        tree = ast.parse(text)
        index = _index_functions(tree)
        bindings = _ctypes_bindings(tree)
        for fn in index.values():
            fn._ctypes = bindings  # type: ignore[attr-defined]  # the file's imports, for `_pointer_sites`
        return index

    @staticmethod
    def count(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[collections.Counter, dict]:
        c = python_oracle(node)
        return c.n, c.tokens


# the MicroPython / CircuitPython hardware writes the embedded_python rule names
_HARDWARE_SWITCHES = frozenset({"on", "off", "high", "low", "toggle"})


class _EmbeddedPythonOracle(_PythonOracle):
    """`embedded_python` (#11125): Python's reading plus the hardware writes, for the families the crucible's
    firmware holds sites of. `pin.value(1)` and `led.on()` write; `pin.value()` reads, and `bus.on(name, fn)`
    subscribes."""

    families = tuple(f for f in FAMILIES if f.rule in ("state_mutation", "encapsulation"))
    # shares `.py` with python, so only the files the scan detected as the dialect are scored
    language = "embedded_python"

    @staticmethod
    def count(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[collections.Counter, dict]:
        c = python_oracle(node)
        for call in ast.walk(node):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
                continue
            name, empty = call.func.attr, not call.args and not call.keywords
            if (name == "value" and not empty) or (name in _HARDWARE_SWITCHES and empty):
                c.add("mutation", name)
        return c.n, c.tokens


def get_oracle(lang: str):
    """The oracle for `lang`: Python's `ast`, or a tree-sitter one from family_oracle_ts (languages listed there)."""
    if lang == "python":
        return _PythonOracle
    if lang == "embedded_python":
        return _EmbeddedPythonOracle
    if lang == "cobol":  # the translator's own parser (a paragraph is the function), not a tree-sitter grammar
        import family_oracle_cobol

        return family_oracle_cobol.get_oracle()
    if lang == "jcl":  # the job-flow statement reader (an EXEC step is the function)
        import family_oracle_jcl

        return family_oracle_jcl.get_oracle()
    if lang == "hlasm":  # the translator's assembler statement reader (a CSECT or macro is the function)
        import family_oracle_hlasm

        return family_oracle_hlasm.get_oracle()
    import family_oracle_ts

    oracle = family_oracle_ts.get_oracle(lang)
    if oracle is None:
        raise SystemExit(
            f"no oracle for language {lang!r} yet (available: python, cobol, jcl, hlasm, {', '.join(family_oracle_ts.languages())}); see #8863"
        )
    return oracle


def _index_functions(tree: ast.AST) -> dict[tuple[str, int], ast.FunctionDef | ast.AsyncFunctionDef]:
    """(name, line) -> function node; a decorated function is reachable by its `def` line and by its first decorator's line."""
    index: dict[tuple[str, int], ast.FunctionDef | ast.AsyncFunctionDef] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            index[(node.name, node.lineno)] = node
            if node.decorator_list:
                index[(node.name, node.decorator_list[0].lineno)] = node
    return index


def resolve_source(rel_path: str, src: Path) -> Path | None:
    """The file a scan row names, looked up under `src`, then with leading path parts dropped (a scan of a copy)."""
    parts = Path(rel_path.replace("\\", "/")).parts
    for start in range(len(parts)):
        cand = src.joinpath(*parts[start:])
        if cand.is_file():
            return cand
    return None


def spearman(a: list[float], b: list[float]) -> float | None:
    """Spearman rank correlation (average ranks for ties); None when either side is constant."""

    def ranks(v: list[float]) -> list[float]:
        order = sorted(range(len(v)), key=v.__getitem__)
        out = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return out

    if len(a) < 2:
        return None
    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb, strict=True))
    va, vb = sum((x - ma) ** 2 for x in ra), sum((y - mb) ** 2 for y in rb)
    return None if va == 0 or vb == 0 else cov / (va * vb) ** 0.5


def status(
    n_oracle: int,
    n_family: int,
    recall: float | None,
    precision: float | None,
    *,
    recall_bar: float,
    precision_bar: float,
) -> str:
    if n_oracle == 0:
        return "no-instances" if n_family == 0 else "over-counts"
    if n_family == 0:
        return "dead"
    low_r = recall is not None and recall < recall_bar
    low_p = precision is not None and precision < precision_bar
    return "both" if low_r and low_p else "misses" if low_r else "over-counts" if low_p else "ok"


def score(
    db: Path,
    src: Path,
    lang: str = "python",
    *,
    top: int = 5,
    recall_bar: float = RECALL_BAR,
    precision_bar: float = PRECISION_BAR,
) -> dict:
    """Score every family of the language's oracle found in the scan; returns {"matched", "unmatched", "families": [...]}."""
    oracle = get_oracle(lang)
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    have = {r[1] for r in con.execute("PRAGMA table_info(function_data)")}
    fams = [f for f in oracle.families if f.column in have]
    cols = ",".join(f"u.{f.column}" for f in fams)
    only = getattr(oracle, "language", None)
    where = " WHERE f.language = ?" if only else ""
    rows = con.execute(
        f"SELECT f.file_path, u.func_name, u.start_line, {cols} FROM function_data u JOIN file_data f ON f.id = u.file_id{where}",  # noqa: S608
        (only,) if only else (),
    )
    trees: dict[str, dict | None] = {}
    fam_vals: dict[str, list[float]] = {f.column: [] for f in fams}
    orc_vals: dict[str, list[float]] = {f.column: [] for f in fams}
    missed: dict[str, collections.Counter[str]] = {f.column: collections.Counter() for f in fams}
    missed_fns: dict[str, collections.Counter[str]] = {f.column: collections.Counter() for f in fams}
    matched = unmatched = 0
    exts = oracle.exts
    for row in rows:
        rel, name, line = row[0], row[1], row[2]
        if not str(rel).lower().endswith(exts):
            continue
        if rel not in trees:
            path = resolve_source(str(rel), src)
            try:
                trees[rel] = oracle.index(read_source(path).text) if path else None
            except (SyntaxError, ValueError):
                trees[rel] = None
        funcs = trees[rel] or {}
        node = funcs.get((name, line)) or funcs.get((str(name).replace("::", ".").split(".")[-1], line))
        if node is None:
            unmatched += 1
            continue
        matched += 1
        counts, tokens = oracle.count(node)
        for fam, value in zip(fams, row[3:], strict=True):
            o = counts.get(fam.oracle, 0)
            v = value or 0
            fam_vals[fam.column].append(float(v))
            orc_vals[fam.column].append(float(o))
            if o > 0 and not v > 0:
                seen = tokens.get(fam.oracle, {})
                missed[fam.column].update(seen)
                missed_fns[fam.column].update(set(seen))  # distinct functions: one per token per function
    out = []
    for fam in fams:
        fv, ov = fam_vals[fam.column], orc_vals[fam.column]
        n_o = sum(1 for x in ov if x > 0)
        n_f = sum(1 for x in fv if x > 0)
        both = sum(1 for x, y in zip(fv, ov, strict=True) if x > 0 and y > 0)
        recall = both / n_o if n_o else None
        precision = both / n_f if n_f else None
        row = {
            "family": fam.column,
            "rule": fam.rule,
            "definition": fam.sentence,
            "oracle_functions": n_o,
            "family_functions": n_f,
            "recall": None if recall is None else round(recall, 3),
            "precision": None if precision is None else round(precision, 3),
            "rho": None if (r := spearman(fv, ov)) is None else round(r, 3),
            "status": status(n_o, n_f, recall, precision, recall_bar=recall_bar, precision_bar=precision_bar),
            "missed_tokens": missed[fam.column].most_common(top),
        }
        if missed_fns[fam.column]:  # added only when non-empty: an always-present empty key breaks equality tests
            row["missed_token_functions"] = {t: missed_fns[fam.column][t] for t, _ in row["missed_tokens"]}
        out.append(row)
    return {"language": lang, "matched": matched, "unmatched": unmatched, "families": out}


def _fmt(x: float | None) -> str:
    return "  -  " if x is None else f"{x:5.2f}"


def render(result: dict) -> str:
    lines = [
        f"language {result['language']}: {result['matched']} functions matched to the oracle, {result['unmatched']} unmatched (left out)",
        "",
        f"{'family':22s}{'oracle':>8s}{'family':>8s}{'recall':>8s}{'prec':>7s}{'rho':>7s}  {'status':13s} missed tokens",
    ]
    for f in result["families"]:
        miss = ", ".join(f"{t}:{n}" for t, n in f["missed_tokens"])
        lines.append(
            f"{f['family']:22s}{f['oracle_functions']:8d}{f['family_functions']:8d}{_fmt(f['recall']):>8s}{_fmt(f['precision']):>7s}"
            f"{_fmt(f['rho']):>7s}  {f['status']:13s} {miss}"
        )
    return "\n".join(lines)


def check_gate(result: dict, floors: dict) -> list[str]:
    """Failures of {family: {"recall": x, "precision": y}} floors; a family named in the floors but absent from the scan fails."""
    by = {f["family"]: f for f in result["families"]}
    bad = []
    for name, want in sorted(floors.items()):
        got = by.get(name)
        if got is None:
            bad.append(f"{name}: not in this scan")
            continue
        bad.extend(
            f"{name}: {metric} {got[metric]} below floor {want[metric]}"
            for metric in ("recall", "precision")
            if metric in want and (got[metric] is None or got[metric] < want[metric])
        )
    return bad


BASELINE = ROOT / "tests" / "family_validity_baseline.json"
BASELINE_SCHEMA = 1


def _keeps_old(old: dict | None, new: dict) -> bool:
    """An informative cell is not displaced by a `no-instances` or a too-thin (< SMALL_N functions) one from a different corpus, and a pinned
    cell is not displaced by an unpinned one. A pinned cell from another pin (an older release) is replaced."""
    if old is None:
        return False
    if old["pinned"] and new["pinned"] and old["corpus"] != new["corpus"]:
        return False  # a re-pin supersedes: a cell measured at an older pin is a stale claim, even where the new pin sees nothing
    old_informative = old["status"] != "no-instances"
    if old_informative and new["status"] == "no-instances" and old["corpus"] != new["corpus"]:
        return True
    if old_informative and old["n_oracle"] >= SMALL_N and new["n_oracle"] < SMALL_N and old["corpus"] != new["corpus"]:
        return True  # too few functions to quote: keep the cell with real numbers behind it
    return bool(old["pinned"] and old_informative and not new["pinned"])


def update_baseline(path: Path, result: dict, corpus: str, *, pinned: bool) -> int:
    """Merge one language's result into the committed baseline: cells[language][contract family] -> {recall, precision, n_oracle, n_family, status,
    functions, corpus, pinned}. Returns the number of cells written."""
    data: dict[str, Any] = (
        json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"schema": BASELINE_SCHEMA, "cells": {}}
    )
    cells = data.setdefault("cells", {}).setdefault(result["language"], {})
    wrote = 0
    for fam in result["families"]:
        if not fam["rule"]:
            continue
        cell = {
            "recall": fam["recall"],
            "precision": fam["precision"],
            "n_oracle": fam["oracle_functions"],
            "n_family": fam["family_functions"],
            "status": fam["status"],
            "functions": result["matched"],
            "corpus": corpus,
            "pinned": pinned,
        }
        if result.get("unit"):  # what n_oracle counts, where it is not functions (family_oracle_declarations.py)
            cell["unit"] = result["unit"]
        if _keeps_old(cells.get(fam["rule"]), cell):
            continue
        cells[fam["rule"]] = cell
        wrote += 1
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return wrote


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Score each keyword family against a real parser's reading of the same function (#8863)."
    )
    ap.add_argument("db", nargs="?", help="a finished *_master.db")
    ap.add_argument("--src", help="the directory that was scanned")
    ap.add_argument("--lang", default="python", help="oracle language (python; others from family_oracle_ts)")
    ap.add_argument("--json", dest="json_out", help="also write the result here")
    ap.add_argument("--gate", help="JSON {family: {recall, precision}} floors; exit 1 when one is not met")
    ap.add_argument("--top", type=int, default=5, help="missed tokens listed per family")
    ap.add_argument(
        "--update-baseline",
        nargs="?",
        const=str(BASELINE),
        metavar="PATH",
        help="merge this result into the family-validity baseline (default tests/family_validity_baseline.json)",
    )
    ap.add_argument("--corpus", default="", help="name of the scanned corpus, recorded with each baseline cell")
    ap.add_argument(
        "--pinned", action="store_true", help="the corpus is a pinned crucible release (tests/crucible_pins.toml)"
    )
    ap.add_argument(
        "--list-families", action="store_true", help="print each family and its scoring sentence, then exit"
    )
    args = ap.parse_args(argv)
    if args.list_families:
        for f in get_oracle(args.lang).families:
            print(f"{f.column:22s} {f.sentence}")
        return 0
    if not args.db or not args.src:
        ap.error("SCAN_DB and --src are required")
    result = score(Path(args.db), Path(args.src), args.lang, top=args.top)
    print(render(result))
    if args.update_baseline:
        if not args.corpus:
            ap.error("--update-baseline needs --corpus NAME")
        n = update_baseline(Path(args.update_baseline), result, args.corpus, pinned=args.pinned)
        print(
            f"baseline: {n} cells written for {result['language']} ({args.corpus}{', pinned' if args.pinned else ', not pinned'})"
        )
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    if args.gate:
        bad = check_gate(result, json.loads(Path(args.gate).read_text(encoding="utf-8")))
        for line in bad:
            print("GATE:", line, file=sys.stderr)
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
