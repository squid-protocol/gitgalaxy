# ==============================================================================
# GitGalaxy Core: Function Call Resolver (#3328, Epic #3265 step 1)
#
# PURPOSE:
# `calls_out_to` is a list of bare callee NAMES per function (the contract is
# docs/calls_out_rule_contract.md, #3327). A graph built on bare names pools
# every `save()` / `get()` / `run()` together, so a function-level PageRank
# would rank the most common names rather than the most depended-on functions.
# This module sees the whole repository and links each (caller, callee name)
# to the definition it most plausibly means, and says how sure it is.
#
# THE LADDER (first match wins, per (caller function, callee name)):
#   1. `class`   -- a method of the caller's own class, in the caller's file.
#   2. `file`    -- a definition in the caller's own file.
#   2b. `typed`  -- `x.save()` where this function shows x's class
#                   (`x = Store()`, `def f(x: Store)`; the detector's
#                   calls_out_receiver_types): Store's method, or its
#                   nearest ancestor's. Python, Java, and (#8161) C++/Go/Rust/TS/JS.
#   3. `import`  -- a definition in a file the caller's file imports (the
#                   resolved import graph, NetworkRiskSensor.dependency_edges).
#   4. `unique`  -- the name is defined exactly once in the repository.
#                   In a package-scoped language (#3443) a BARE call must also
#                   see that one definition -- imported, or in its own
#                   directory where a directory is a namespace -- or it is
#                   `unseen`: ambiguous, the definition kept as the guess.
#   5. `nearest` -- several definitions; the nearest by path wins
#                   (core/path_proximity.py, the rule both import and
#                   mainframe resolution already use).
#   6. `tie`     -- several definitions that are equally near: no target.
#   7. `none`    -- defined nowhere in the repository: a built-in, the
#                   standard library or a third-party package. Not an edge.
#                   This is what removes most built-in noise without a
#                   per-language ignore list (#3327 decision 1).
# `resolution` groups the steps into the four confidence classes #3331
# reports: scoped (1-3), unique (4), ambiguous (`unseen`, 5-6), external (7).
#
# AMBIGUOUS CALLS ARE NOT EDGES (the decision #3328 asked for). A name with k
# definitions is exactly the collision this module exists to defeat. Splitting
# the weight 1/k across the candidates would still hand every `init()` in the
# repository a share of every `init()` call, and summed over many callers that
# rebuilds the "most common name wins" ranking. So an ambiguous site is a ROW
# (fcall_data keeps the nearest guess, and the candidate count, for whoever
# wants to measure it -- #3330 and #3332) but never a confident edge. That
# matches the import resolver, where "an import that is still ambiguous draws
# nothing" (invocation_resolver.py's header).
#
# THE FILE GRAPH (#3333). The resolved pairs become fcall_data rows, and the
# CONFIDENT cross-file ones (confident_file_pairs) also join the dependency
# graph as edge_kind 'fcall' wherever no import already joins the two files --
# so pagerank_score, popularity, internal_dependency_links and blast radius see
# a C file that calls into another translation unit, or a same-package Java
# class, without an import statement. Ambiguous pairs never do, except an `overload`
# row (#8161): its file is known, only which overload in it is not. #3332 measured
# confident links at ~96% precision against pyan3 before this was switched on.
# ==============================================================================
import posixpath
import re
from collections import Counter
from collections.abc import Callable, Iterable
from typing import Any, NamedTuple

from gitgalaxy.core import overload_types
from gitgalaxy.core.c_module_text import C_MODULE_LANGS
from gitgalaxy.core.c_pointer_calls import PAREN_QUALIFIER, VARIABLE_QUALIFIER
from gitgalaxy.core.cobol_sections import COBOL_AT
from gitgalaxy.core.invocation_resolver import entry_point_programs
from gitgalaxy.core.java_arg_types import choose as java_choose
from gitgalaxy.core.legacy_targets import (
    AdaUnits,
    FortranNames,
    PliCompilations,
    Target,
    fortran_targets,
    pli_targets,
)
from gitgalaxy.core.python_outside_receivers import (
    NONE_PREFIX,
    ORIGIN_PREFIX,
    OUTSIDE_ORIGIN,
    class_body_facts,
    class_self_origins,
    drop_rebound_origins,
    inherit_self_facts,
    is_outside_class_attribute,
    is_outside_receiver,
    outside_names,
    repo_module_names,
)
from gitgalaxy.core.receiver_types import ZIG_FILE_PREFIX, ZIG_MADE_PREFIX, ZIG_TYPE_PREFIX
from gitgalaxy.standards.language_standards.identifiers import CAPITAL, ID_CONTINUE, ID_START

# #6266: the qualifier the detector gives a C++ constructor's bare initializer-list entry (`: Base(a)`, `: type(t)`)
INIT_LIST_QUALIFIER = "<init>"
# #10702: languages whose `Mod.f` qualifier names a module by its file's stem, with no import statement needed.
_MODULE_PATH_LANGS = frozenset({"ocaml"})
# #10700: an Elixir module name's CamelCase seam (`MyApp` -> `my_app`), to read the file stem it lives in.
_ELIXIR_SNAKE = re.compile(r"([a-z0-9])([A-Z])")
# #10128: the qualifier of a C++ `operator T()` call written in an expression.
CONVERSION_CALL_QUALIFIER = "<conv>"
# #8161 (X4): the `def_shape` of a C/C++ `static` free function (internal linkage: its own translation unit only)
C_STATIC_SHAPE = "static"
# #9327: the `def_shape` of a C/C++ unit written `MACRO(arg) {` where the repo `#define` pastes `arg` into the symbol
# (`TEST_IMPL(kill)` -> `run_test_kill`): named for `arg`, but no call of that name reaches it
C_MACRO_NAMED_SHAPE = "macro"
# #8161 (PR 5): the `def_shape` of a Kotlin extension function (`fun T.f()`: free, yet reached through a receiver) and a C# extension method
EXTENSION_SHAPE = "extension"
# #10123: the `def_shape` prefix of a Ruby/Crystal class-level `new` (`def self.new`, one in `class << self`),
# followed by the class it belongs to. An instance method `new` carries none: it does not construct the class.
SINGLETON_NEW_SHAPE = "singleton:"

# #5699: languages where a bare `f(` inside a method `f` is never the method (it needs `self.f` /
# `this.f` / `$this->f`), so it may reach a free `f`. The detector keeps such a call for a unit
# inside a class and this resolver prunes it when only the unit itself resolves. Not here:
# Kotlin, Swift, Java, Ruby and C# (a member shadows the free function, so it is recursion).
# Go qualifies by its receiver (`func (s *S) f(`) rather than an enclosing class: the detector
# keeps the call only for a unit whose header names one. Objective-C (and ObjC++) reaches a method
# by message send, so a bare `f(` is always the C function.
BARE_CALL_SKIPS_METHODS = frozenset({"rust", "php", "typescript", "javascript", "python", "go", "objective-c"})

# Languages whose identifiers are case-insensitive, so `CALL Foo` reaches a
# `FOO` definition. The detector's calls_out ignore uses the same list for its
# keywords (detector.py, `_CALLS_OUT_GLOBAL_IGNORE`'s comment).
CASE_INSENSITIVE_CALL_LANGS = frozenset(
    {"abap", "ada", "apex", "batch", "cobol", "db2_sql", "fortran", "hlasm", "jcl", "livecode", "pli"}
    | {"powershell", "rexx"}
)

# A call resolves only to a definition in a language it can link against. Most
# languages link only to themselves. These groups link across a real boundary:
# C/C++/Objective-C/yacc/assembly share one symbol table at link time,
# TypeScript calls JavaScript, the JVM languages call each other, and
# MicroPython is Python. Everything else is its own group.
_LINK_GROUPS = (
    frozenset({"c", "cpp", "objective-c", "yacc", "assembly"}),
    frozenset({"javascript", "typescript"}),
    frozenset({"java", "kotlin", "scala", "groovy"}),
    frozenset({"python", "embedded_python"}),
)
_GROUP_OF = {lang: min(group) for group in _LINK_GROUPS for lang in group}

RESOLUTION_OF_STEP = {
    "class": "scoped",
    "qualified": "scoped",
    "typed": "scoped",
    "file": "scoped",
    "import": "scoped",
    "unique": "unique",
    "unseen": "ambiguous",
    "nearest": "ambiguous",
    # #8161 (C5): C's nearest-path pick, which is confident there (see _ladder)
    "proximate": "unique",
    "tie": "ambiguous",
    "receiver": "ambiguous",
    "overload": "ambiguous",
    "none": "external",
}
CONFIDENT_RESOLUTIONS = frozenset({"scoped", "unique"})
# Best-first, for a callee reached through several qualifiers in one function:
# the ladder's own order, so `self.save()` beats `x.save()` in the same body.
_RANK = {
    step: i
    for i, step in enumerate(
        (
            "class",
            "qualified",
            "typed",
            "import",
            "file",
            "unique",
            "proximate",
            "unseen",
            "overload",
            "nearest",
            "receiver",
            "tie",
            "none",
        )
    )
}

# Receivers that mean "the caller's own object" / "its parent".
_SELF_RECEIVERS = frozenset({"self", "this", "Me", "me"})
_SUPER_RECEIVERS = frozenset({"super", "base", "parent"})


# #8161 (R1): languages whose calls name a PATH (`Type::f()`, `m::f()`, `Self::f()`, `super::f()`) with a
# different separator from a method call on a value (`x.f()`); the detector marks a path qualifier with a
# leading `::` (_SCOPE_QUALIFIER_PREFIX). A method's owner is the type its `impl` block names.
_PATH_QUALIFIED_LANGS = frozenset({"rust"})

# #3784: languages whose detector marks a `ns::f()` qualifier with a leading `::` (`::fmt`, `::` for a global
# `::f()`). A scope qualifier that is no known class is usually a NAMESPACE, which reaches free functions
# first: neither the import-stem step nor the untyped-receiver method ladder lands on a same-name member
# (`formatter<T>::format`) before a free `fmt::format` is tried.
_NAMESPACE_QUALIFIED_LANGS = frozenset({"cpp", "tcl"})

# #3401: names a BARE call always means as the language's built-in, whatever
# the repository defines. Perl's named operators and built-in functions take
# precedence over a user `sub` of the same name -- `sub map` in Mojo's
# Promise.pm is reachable only as `$promise->map`, `&map` or
# `Mojo::Promise::map` -- so a bare `map(` is never an edge to it. Measured on
# language-crucible: bugzilla's and spamassassin's `map(` all resolved
# `unique` to Mojo's Promise.pm, inflating its Popularity Rank. A language
# where a user definition CAN shadow a built-in (Python, Lua, JS) is not listed.
_BARE_BUILTINS: dict[str, frozenset[str]] = {
    "perl": frozenset(
        {
            "abs",
            "binmode",
            "bless",
            "caller",
            "chdir",
            "chmod",
            "chomp",
            "chop",
            "chown",
            "chr",
            "close",
            "closedir",
            "cos",
            "defined",
            "delete",
            "die",
            "each",
            "eof",
            "eval",
            "exec",
            "exists",
            "exit",
            "exp",
            "fork",
            "grep",
            "hex",
            "index",
            "int",
            "join",
            "keys",
            "kill",
            "lc",
            "lcfirst",
            "length",
            "local",
            "localtime",
            "gmtime",
            "lock",
            "log",
            "map",
            "mkdir",
            "oct",
            "open",
            "opendir",
            "ord",
            "pack",
            "pop",
            "pos",
            "print",
            "printf",
            "push",
            "quotemeta",
            "rand",
            "read",
            "readdir",
            "ref",
            "rename",
            "require",
            "return",
            "reverse",
            "rindex",
            "rmdir",
            "scalar",
            "seek",
            "select",
            "shift",
            "sin",
            "sleep",
            "sort",
            "splice",
            "split",
            "sprintf",
            "sqrt",
            "srand",
            "substr",
            "system",
            "tell",
            "tie",
            "tied",
            "time",
            "uc",
            "ucfirst",
            "undef",
            "unlink",
            "unpack",
            "unshift",
            "untie",
            "values",
            "wait",
            "waitpid",
            "wantarray",
            "warn",
        }
    ),
    # #8161 (X2): Go's predeclared functions. A same-package free function of the name shadows one
    # (see _resolve_one); a method of the name never does (prometheus' `(*memChunk).len` drew 248
    # bare `len(` calls, its #1 hub).
    "go": frozenset(
        {
            *("append", "cap", "clear", "close", "complex", "copy", "delete", "imag", "len", "make", "max"),
            *("min", "new", "panic", "print", "println", "real", "recover"),
        }
    ),
}

# #3756: methods of the JS/TS built-in classes (String, Array, Map, Set, WeakMap,
# Promise, Object, Number, Date, RegExp, Function). `s.trim()` on a receiver the
# scan cannot type is far more often the built-in than a repo class's method of
# the same name: tsc resolved 52 confident zod links (`input.data.trim()`,
# `seen.has(x)`, `set.add(x)`) to lib.d.ts only. A repo method with one of these
# names reached through an UNTYPED non-`this` receiver is therefore the ambiguous
# `receiver` guess, never `file`/`import`. `typed`, `class`, `qualified` and
# alias/import-stem steps (a receiver the scan does know) are unaffected.
_BUILTIN_INSTANCE_METHODS_JS = frozenset(
    {
        # String
        "at",
        "charAt",
        "charCodeAt",
        "codePointAt",
        "concat",
        "endsWith",
        "includes",
        "indexOf",
        "lastIndexOf",
        "localeCompare",
        "match",
        "matchAll",
        "normalize",
        "padEnd",
        "padStart",
        "repeat",
        "replace",
        "replaceAll",
        "search",
        "slice",
        "split",
        "startsWith",
        "substring",
        "substr",
        "toLocaleLowerCase",
        "toLocaleUpperCase",
        "toLowerCase",
        "toUpperCase",
        "trim",
        "trimEnd",
        "trimStart",
        # Array (and TypedArray)
        "copyWithin",
        "entries",
        "every",
        "fill",
        "filter",
        "find",
        "findIndex",
        "findLast",
        "findLastIndex",
        "flat",
        "flatMap",
        "forEach",
        "join",
        "keys",
        "map",
        "pop",
        "push",
        "reduce",
        "reduceRight",
        "reverse",
        "shift",
        "some",
        "sort",
        "splice",
        "unshift",
        "values",
        "with",
        "toReversed",
        "toSorted",
        "toSpliced",
        # Map / Set / WeakMap / WeakSet
        "add",
        "clear",
        "delete",
        "get",
        "has",
        "set",
        # Promise
        "catch",
        "finally",
        "then",
        # Object / Number / Date / RegExp / Function / Symbol
        "hasOwnProperty",
        "isPrototypeOf",
        "propertyIsEnumerable",
        "toLocaleString",
        "toString",
        "valueOf",
        "toFixed",
        "toPrecision",
        "toExponential",
        "getTime",
        "toISOString",
        "toJSON",
        "exec",
        "test",
        "apply",
        "bind",
        "call",
    }
)
# #4991: methods of the java.lang / java.util built-ins (Object, String/CharSequence,
# the Collection / List / Set / Map / Queue / Deque / Iterator families, Optional,
# StringBuilder, Stream, boxed numbers, Class). `list.add(x)` / `map.get(k)` /
# `s.equals(o)` on a receiver the scan cannot type is the JDK method far more often
# than a repo class's method of the same name (scip-java resolves them to the JDK only).
_BUILTIN_INSTANCE_METHODS_JAVA = frozenset(
    {
        # Object / Class / Comparable / boxed numbers
        "equals",
        "hashCode",
        "toString",
        "getClass",
        "compareTo",
        "compare",
        "getName",
        "getSimpleName",
        "isInstance",
        "cast",
        "intValue",
        "longValue",
        "doubleValue",
        "floatValue",
        "shortValue",
        "byteValue",
        "booleanValue",
        # String / CharSequence / StringBuilder
        "length",
        "isEmpty",
        "charAt",
        "substring",
        "indexOf",
        "lastIndexOf",
        "contains",
        "startsWith",
        "endsWith",
        "equalsIgnoreCase",
        "toLowerCase",
        "toUpperCase",
        "trim",
        "strip",
        "split",
        "replace",
        "replaceAll",
        "matches",
        "concat",
        "append",
        "insert",
        "reverse",
        "toCharArray",
        "getBytes",
        "isBlank",
        "format",
        # Collection / List / Set / Queue / Deque
        "add",
        "addAll",
        "remove",
        "removeAll",
        "removeIf",
        "retainAll",
        "containsAll",
        "clear",
        "size",
        "get",
        "set",
        "iterator",
        "listIterator",
        "stream",
        "forEach",
        "toArray",
        "subList",
        "sort",
        "offer",
        "poll",
        "peek",
        "push",
        "pop",
        "addFirst",
        "addLast",
        "removeFirst",
        "removeLast",
        "getFirst",
        "getLast",
        # Map
        "put",
        "putAll",
        "putIfAbsent",
        "containsKey",
        "containsValue",
        "keySet",
        "values",
        "entrySet",
        "getOrDefault",
        "computeIfAbsent",
        "computeIfPresent",
        "compute",
        "merge",
        "getKey",
        "getValue",
        # Iterator / Optional / Stream
        "hasNext",
        "next",
        "isPresent",
        "ifPresent",
        "orElse",
        "orElseGet",
        "orElseThrow",
        "map",
        "flatMap",
        "filter",
        "collect",
        "anyMatch",
        "allMatch",
        "noneMatch",
        "findFirst",
        "findAny",
    }
)
# #4991: methods of the Python built-in types (str / bytes, list, dict, set, tuple, file objects).
# `d.get(k)` / `s.strip()` / `items.append(x)` on a receiver the scan cannot type is the built-in
# far more often than a repo class's method of the same name.
_BUILTIN_INSTANCE_METHODS_PYTHON = frozenset(
    {
        # str / bytes
        *("capitalize", "casefold", "center", "count", "decode", "encode", "endswith", "expandtabs"),
        *("find", "format", "format_map", "hex", "index", "isalnum", "isalpha", "isascii", "isdecimal"),
        *("isdigit", "isidentifier", "islower", "isnumeric", "isprintable", "isspace", "istitle"),
        *("isupper", "join", "ljust", "lower", "lstrip", "partition", "removeprefix", "removesuffix"),
        *("replace", "rfind", "rindex", "rjust", "rpartition", "rsplit", "rstrip", "split"),
        *("splitlines", "startswith", "strip", "swapcase", "title", "translate", "upper", "zfill"),
        # list / tuple / set / frozenset
        *("append", "clear", "copy", "extend", "insert", "pop", "remove", "reverse", "sort"),
        *("add", "difference", "difference_update", "discard", "intersection", "intersection_update"),
        *("isdisjoint", "issubset", "issuperset", "symmetric_difference", "union", "update"),
        # dict
        *("fromkeys", "get", "items", "keys", "popitem", "setdefault", "values"),
        # file objects
        *("close", "flush", "read", "readline", "readlines", "seek", "tell", "write", "writelines"),
    }
)
# #4991: methods of the Kotlin stdlib built-ins (String/CharSequence, Collection / List / Set / Map,
# Sequence / Iterator, the Any scope functions). `s.trim()` / `map.getOrPut(k)` / `list.add(x)` on a
# receiver the scan cannot type is the stdlib method far more often than a repo class's method of the
# same name. Names that are mostly free functions (`run`, `with`, `lazy`) are left out.
_BUILTIN_INSTANCE_METHODS_KOTLIN = frozenset(
    {
        # String / CharSequence
        *("trim", "trimStart", "trimEnd", "split", "substring", "startsWith", "endsWith", "contains"),
        *("replace", "lowercase", "uppercase", "toInt", "toLong", "toDouble", "toIntOrNull", "isEmpty"),
        *("isBlank", "isNotEmpty", "isNotBlank", "padStart", "padEnd", "removePrefix", "removeSuffix"),
        *("lines", "toCharArray", "toBoolean", "toFloat", "toLongOrNull", "toDoubleOrNull"),
        # Collection / List / Set / Map
        *("add", "addAll", "remove", "removeAll", "clear", "get", "set", "put", "putAll", "getOrPut"),
        *("getOrDefault", "getOrElse", "getOrNull", "containsKey", "containsValue", "keys", "values"),
        *("entries", "forEach", "forEachIndexed", "map", "mapNotNull", "mapIndexed", "flatMap", "filter"),
        *("filterNot", "filterIsInstance", "first", "firstOrNull", "last", "lastOrNull", "single"),
        *("any", "all", "none", "count", "fold", "reduce", "sorted", "sortedBy", "sortedWith", "groupBy"),
        *("associate", "associateBy", "zip", "take", "drop", "distinct", "joinToString", "toList"),
        *("toMutableList", "toSet", "toMutableSet", "toMap", "toTypedArray", "asSequence", "indexOf"),
        *("iterator", "plus", "minus", "withIndex", "hasNext", "next"),
        # Any / scope functions
        *("let", "also", "apply", "takeIf", "takeUnless", "equals", "hashCode", "toString", "compareTo"),
    }
)
# #4991: methods of the C# BCL built-ins (string, List<T> / IEnumerable<T> / LINQ, Dictionary, HashSet,
# StringBuilder, object). `s.Trim()` / `dict.TryGetValue(k, out v)` / `list.Add(x)` on a receiver the scan
# cannot type is the BCL method far more often than a repo class's method of the same name.
_BUILTIN_INSTANCE_METHODS_CSHARP = frozenset(
    {
        # string / StringBuilder
        *("Trim", "TrimStart", "TrimEnd", "Split", "Substring", "StartsWith", "EndsWith", "Contains"),
        *("Replace", "ToLower", "ToUpper", "ToLowerInvariant", "ToUpperInvariant", "IndexOf", "PadLeft"),
        *("PadRight", "Insert", "Append", "AppendLine", "AppendFormat", "IsNullOrEmpty", "CompareTo"),
        # List / Dictionary / HashSet / collections
        *("Add", "AddRange", "Remove", "RemoveAt", "RemoveAll", "Clear", "Sort", "Reverse", "ToArray"),
        *("TryGetValue", "ContainsKey", "ContainsValue", "TryAdd", "GetValueOrDefault", "Push", "Pop"),
        *("Peek", "Enqueue", "Dequeue", "UnionWith", "IntersectWith", "ExceptWith", "IsSubsetOf"),
        *("GetEnumerator", "MoveNext", "CopyTo", "ForEach", "Exists", "FindAll", "BinarySearch"),
        # LINQ
        *("Select", "Where", "SelectMany", "OrderBy", "OrderByDescending", "ThenBy", "GroupBy", "Any"),
        *("All", "Count", "First", "FirstOrDefault", "Last", "LastOrDefault", "Single", "SingleOrDefault"),
        *("Skip", "Take", "Distinct", "Union", "Intersect", "Except", "Concat", "Zip", "Aggregate"),
        *("ToList", "ToDictionary", "ToHashSet", "Sum", "Min", "Max", "Average", "Cast", "OfType"),
        # object / IDisposable
        *("Equals", "GetHashCode", "GetType", "ToString", "Dispose"),
    }
)
# #4991: methods of the Ruby core classes (String, Array, Hash, Enumerable, Object). `s.strip` /
# `h.fetch(k)` / `list.map { ... }` on a receiver the scan cannot type is the core method far more
# often than a repo class's method of the same name. `[]` / `<<` are operators, not call names.
_BUILTIN_INSTANCE_METHODS_RUBY = frozenset(
    {
        # String / Symbol
        *("strip", "lstrip", "rstrip", "chomp", "chop", "chars", "upcase", "downcase", "capitalize"),
        *("swapcase", "start_with?", "end_with?", "include?", "gsub", "sub", "split", "scan", "tr"),
        *("to_s", "to_i", "to_f", "to_sym", "to_a", "to_h", "empty?", "length", "size", "slice"),
        *("index", "center", "ljust", "rjust", "format", "concat", "prepend", "freeze", "dup", "clone"),
        # Array / Hash / Enumerable
        *("each", "each_with_index", "each_with_object", "each_pair", "each_key", "each_value", "map"),
        *("collect", "select", "filter", "reject", "find", "detect", "find_all", "reduce", "inject"),
        *("flat_map", "group_by", "partition", "sort", "sort_by", "min_by", "max_by", "sum", "count"),
        *("first", "last", "take", "drop", "push", "pop", "shift", "unshift", "insert", "delete"),
        *("delete_if", "keep_if", "compact", "flatten", "uniq", "zip", "reverse", "rotate", "sample"),
        *("shuffle", "any?", "all?", "none?", "one?", "key?", "has_key?", "value?", "fetch", "dig"),
        *("keys", "values", "merge", "merge!", "update", "store", "tally", "min", "max", "join"),
        # Object / Kernel
        *("nil?", "is_a?", "kind_of?", "respond_to?", "instance_of?", "equal?", "eql?", "hash"),
        *("inspect", "tap", "then", "send", "public_send", "instance_variable_get", "freeze"),
    }
)
# #8161 (X2): standard-library / interface method names that an UNTYPED receiver far more often
# reaches in the standard library than in the repo: Go's `io.Closer`, `error`, `fmt.Stringer`,
# `sync.Mutex`, `atomic.*` and iterator methods (prometheus: 1,873 of 7,682 variable-receiver
# confident links), Rust's slice / `Option` / conversion traits, C++'s container and string members.
_BUILTIN_INSTANCE_METHODS_GO = frozenset(
    {"Close", "Error", "String", "Lock", "Unlock", "RLock", "RUnlock", "Load", "Store", "Next", "Err"}
)
# #11127 (CALL-RS-083): the Iterator, Option and Result adapters. A chain writes them on a value the scan cannot type,
# so on a call result they draw nothing (an ambiguous link is still a link); on a named receiver they are demoted like
# the other std names. Not `get` / `insert` / `next` / `parse`: real repos call their own by those names too.
_RUST_CHAIN_ADAPTERS = frozenset(
    {
        "collect",
        "sum",
        "product",
        "count",
        "map",
        "filter",
        "filter_map",
        "flat_map",
        "fold",
        "try_fold",
        "enumerate",
        "zip",
        "rev",
        "copied",
        "cloned",
        "peekable",
        "take_while",
        "skip_while",
        "position",
        "partition",
        "max_by_key",
        "min_by_key",
        "map_err",
        "map_or",
        "map_or_else",
        "and_then",
        "ok_or",
        "ok_or_else",
    }
)
_BUILTIN_INSTANCE_METHODS_RUST = frozenset(
    {
        "len",
        "iter",
        "clone",
        "into",
        "unwrap",
        "as_ref",
        "fmt",
        # #4991: core/std Option, Result, Slice, Iterator, str, float methods
        "is_empty",
        "iter_mut",
        "into_iter",
        "classify",
        "unwrap_or",
        "unwrap_or_else",
        "expect",
        "is_some",
        "is_none",
        "is_ok",
        "is_err",
        "as_str",
        "as_bytes",
        "as_mut",
        "to_string",
        "to_owned",
        "to_vec",
        "chars",
        "lines",
        "starts_with",
        "ends_with",
        "trim",
        *_RUST_CHAIN_ADAPTERS,
    }
)
_BUILTIN_INSTANCE_METHODS_CPP = frozenset(
    {
        "size",
        "data",
        "begin",
        "end",
        "cbegin",
        "cend",
        "rbegin",
        "rend",
        "empty",
        "clear",
        "push_back",
        "pop_back",
        "emplace_back",
        "resize",
        "reserve",
        "capacity",
        "front",
        "back",
        "find",
        "count",
        "substr",
        "c_str",
        "length",
        "append",
        "insert",
        "erase",
        "swap",
        "get",
        "reset",
        "release",
        "put",
        "write",
        "read",
        "flush",
        "str",
        "at",
    }
)
_BUILTIN_INSTANCE_METHODS: dict[str, frozenset[str]] = {
    "go": _BUILTIN_INSTANCE_METHODS_GO,
    "rust": _BUILTIN_INSTANCE_METHODS_RUST,
    "cpp": _BUILTIN_INSTANCE_METHODS_CPP,
    "typescript": _BUILTIN_INSTANCE_METHODS_JS,
    "javascript": _BUILTIN_INSTANCE_METHODS_JS,
    "java": _BUILTIN_INSTANCE_METHODS_JAVA,
    "python": _BUILTIN_INSTANCE_METHODS_PYTHON,
    "embedded_python": _BUILTIN_INSTANCE_METHODS_PYTHON,
    "kotlin": _BUILTIN_INSTANCE_METHODS_KOTLIN,
    "csharp": _BUILTIN_INSTANCE_METHODS_CSHARP,
    "ruby": _BUILTIN_INSTANCE_METHODS_RUBY,
}

# #3756: JS/TS global namespaces whose static members (`Number.isFinite`,
# `JSON.parse`, `Object.keys`) are the built-in unless the repo defines a class
# of that name (a repo class is found first by `owned`, so reaching the
# fallback means it does not).
_BUILTIN_NAMESPACES: dict[str, frozenset[str]] = {
    lang: frozenset(
        {
            "Object",
            "Array",
            "String",
            "Number",
            "Boolean",
            "Symbol",
            "BigInt",
            "Math",
            "JSON",
            "Date",
            "RegExp",
            "Promise",
            "Reflect",
            "Proxy",
            "Map",
            "Set",
            "WeakMap",
            "WeakSet",
            "Error",
            "Intl",
            "Atomics",
            "ArrayBuffer",
            "Buffer",
            "process",
            "console",
        }
    )
    for lang in ("typescript", "javascript")
}
_BUILTIN_NAMESPACES["java"] = frozenset(
    {
        # #4991: java.lang / java.util classes whose static members (`Arrays.asList`,
        # `Math.max`, `Objects.equals`) are the JDK's unless the repo defines a class of that name.
        "Arrays",
        "Collections",
        "Objects",
        "Math",
        "String",
        "Integer",
        "Long",
        "Double",
        "Float",
        "Boolean",
        "Character",
        "Byte",
        "Short",
        "System",
        "Optional",
        "List",
        "Set",
        "Map",
        "Collectors",
        "Thread",
        "Files",
        "Paths",
    }
)

# Languages where a directory is a namespace: a class in a sibling file is
# visible without an import (a Java/Kotlin/Scala/Groovy package, a Go package,
# a C# namespace by convention). Elsewhere (Python, JS/TS, Ruby, PHP, C++) a
# sibling file is not visible until imported, so an untyped receiver whose only
# candidate is in the same directory stays an ambiguous `receiver` guess --
# #3333 measured ~3.7k such same-directory Python pairs on cpython alone, which
# would otherwise have become file-graph edges.
_PACKAGE_DIR_LANGS = frozenset({"java", "kotlin", "scala", "groovy", "go", "csharp"})

# #3443: languages where a BARE call reaches only the caller's own module, what
# it imports, and (in _PACKAGE_DIR_LANGS) its own package directory. A name
# defined exactly once elsewhere is not `unique` there: bugzilla's bare
# `remove(` is not Mojo's IOLoop.pm `remove`, a TypeScript `pipe(` is not
# jQuery's. The global-namespace languages (C, Lua, PHP, Ruby, Swift's
# module-wide scope, the mainframe languages) keep `unique`. Measured on
# language-crucible: ~530 pairs moved, most of them links into another
# repository; allowing definitions one import hop (or any number) away
# rescued almost no correct link and let wrong cross-repository Zig links back.
_PACKAGE_SCOPED_LANGS = _PACKAGE_DIR_LANGS | frozenset(
    {"perl", "python", "embedded_python", "javascript", "typescript", "zig", "rust", "dart"}
)


def encode_qualifiers(calls_out_to: list[str], qualifiers: dict[str, list[str]]) -> list[Any] | None:
    """The persisted form of `calls_out_qualifiers` (#3329): a list aligned with
    `calls_out_to`, so the callee names are not stored twice. Each element is the
    single receiver chain as a string (`""` for a bare call -- the common case),
    or a list when one function reaches the callee through several. None when
    the language captures no qualifiers (the map is empty).
    """
    if not qualifiers:
        return None
    out: list[Any] = []
    for callee in calls_out_to:
        seen = qualifiers.get(callee) or [""]
        out.append(seen[0] if len(seen) == 1 else list(seen))
    return out


def decode_qualifiers(calls_out_to: list[str], encoded: Any) -> dict[str, list[str]]:
    """`encode_qualifiers`'s inverse; anything malformed decodes to "not captured"."""
    if not isinstance(encoded, list) or len(encoded) != len(calls_out_to):
        return {}
    out: dict[str, list[str]] = {}
    for callee, q in zip(calls_out_to, encoded, strict=True):
        if isinstance(q, str):
            out[callee] = [q]
        elif isinstance(q, list) and all(isinstance(x, str) for x in q):
            out[callee] = list(q)
        else:
            return {}
    return out


def _group(lang: str) -> str:
    return _GROUP_OF.get(lang, lang)


# #9964: an AGC program is assembled from the files of ONE directory (Virtual AGC's layout: `Comanche055/`,
# `Luminary099/`, each with its own MAIN.agc) and runs on its own computer, so a name resolves only inside its
# directory. Keyed on the directory rather than on MAIN.agc, which the aperture may exclude (Luminary's has no code).
_DIRECTORY_PROGRAM_LANGS = frozenset({"agc_assembly"})
# #9965: languages whose unit names are whole tokens even when they hold `.` or `::`.
# #11127: a shell `log::info` or `log.info` is one command name, never `info` of `log`.
_VERBATIM_NAME_LANGS = frozenset({"agc_assembly", "shell"})


def _scoped_group(lang: str, path: str) -> str:
    """The index group a file defines into and looks up from: its link group, plus its program for #9964's languages."""
    group = _group(lang)
    return f"{group}|{_dirname(path)}" if lang in _DIRECTORY_PROGRAM_LANGS else group


def _key(name: str, lang: str) -> str:
    return name.casefold() if lang in CASE_INSENSITIVE_CALL_LANGS else name


def _leaf(name: str) -> tuple[str, str | None]:
    """`Foo::bar` / `Foo.bar` -> (`bar`, `Foo`); a plain name -> (name, None).

    Out-of-line C++ definitions (`int Foo::bar(...)`) and some method forms are
    extracted under their qualified name; a call site only ever carries the bare
    name (contract C6), so the definition is indexed by its last segment and the
    prefix stands in for the owning class.
    """
    for sep in ("::", "."):
        if sep in name:
            owner, _, leaf = name.rpartition(sep)
            if leaf:
                return leaf, owner.rpartition(sep)[2] or None
    return name, None


def _stem(path: str) -> str:
    base = posixpath.basename(path.replace("\\", "/"))
    return base.split(".", 1)[0]


def _dirname(path: str) -> str:
    return posixpath.dirname(path.replace("\\", "/"))


# A Maven/Gradle source root: the package starts below `src/<set>/<language>/`, and
# `src/main` and `src/test` (or any other set) of one module share it.
_SOURCE_ROOT = re.compile(r"^(?P<module>(?:.*/)?)src/[^/]+/(?:java|kotlin|scala|groovy)(?:/(?P<rest>.*))?$")
_SOURCE_ROOT_LANGS = frozenset({"java", "kotlin", "scala", "groovy"})


def _package_dir(dir_: str, lang: str) -> str:
    """The directory a file's package lives in, for visibility without an import.

    Where a directory is the package it is `dir_` itself. The JVM languages split
    one package over the source sets of a module (`m/src/main/java/p` and
    `m/src/test/java/p`): both map to `m/` + `p`, so a test sees the class under
    test. The module prefix stays in the key: a same-named package of another
    module is not visible.
    """
    if lang in _SOURCE_ROOT_LANGS:
        m = _SOURCE_ROOT.match(dir_)
        if m:
            return m.group("module") + "|" + (m.group("rest") or "")
    return dir_


def _parts(dir_: str) -> tuple[str, ...]:
    return tuple(dir_.split("/")) if dir_ else ()


def _rank(src_parts: tuple[str, ...], d: "_Definition") -> tuple[int, int]:
    """`path_proximity.proximity_rank` over pre-split directories (same order,
    same ties) -- the resolver ranks millions of candidates on a large repo."""
    shared = 0
    # reason: path parts may differ in length
    for a, b in zip(src_parts, d.parts, strict=False):
        if a != b:
            break
        shared += 1
    return -shared, len(d.parts)


class _Definition:
    __slots__ = (
        "arg0_kind",
        "arity",
        "char_width",
        "dir",
        "ext_receiver",
        "is_const",
        "kind",
        "line",
        "max_arity",
        "min_arity",
        "name",
        "owner_key",
        "param_names",
        "params",
        "parts",
        "path",
        "pkg",
        "prop",
        "return_type",
        "shape",
        "stem",
    )

    def __init__(
        self,
        path: str,
        dir_: str,
        parts: tuple[str, ...],
        stem: str,
        name: str,
        line: int,
        owner_key: str | None,
        kind: str,
        shape: str | None = None,
        arity: int | None = None,
        pkg: str | None = None,
        params: list[str] | None = None,
        param_names: list[str] | None = None,
        return_type: str | None = None,
        ext_receiver: str | None = None,
        is_const: bool = False,
        char_width: str | None = None,
        arg0_kind: str | None = None,
    ) -> None:
        self.path = path
        self.dir = dir_
        self.pkg = dir_ if pkg is None else pkg  # the package directory (`_package_dir`)
        self.parts = parts
        self.stem = stem
        self.name = name
        self.line = line
        self.owner_key = owner_key  # the owning class's name key, None for a free function
        self.kind = kind  # 'function' | 'class'
        # typescript/javascript (#3757): 'binding' | 'member' (#10124: 'member:obj', 'member=>obj'); None elsewhere
        self.shape = shape
        # #3835: the declared parameter count (the detector's `args`), for choosing
        # among overloads in OVERLOAD_LANGS; None for a class
        self.arity = arity
        # #8161 (J1): the declared parameter types (java_arg_types), None when unread
        self.params = params
        self.param_names = param_names
        # #8161 (Y2): a Python `@property` / `@cached_property` getter: reading the attribute runs it
        self.prop = False
        # Declared return class name on the function header (for cross-function receiver typing)
        self.return_type = return_type
        # Kotlin extension function receiver type (`fun ArrayType.descriptor(...)` -> `"ArrayType"`)
        self.ext_receiver = ext_receiver
        # C++ `const`-qualified member function (`auto data() const -> const T*`)
        self.is_const = is_const
        # C++ narrow vs wide character parameter overload tag (`"narrow"` | `"wide"`)
        self.char_width = char_width
        # C++ first-parameter kind tag (`"str"` | `"non_str"` | `"compiled"`)
        self.arg0_kind = arg0_kind
        # #8161 (P5): the counts a call may pass (C++ defaults widen the fewest; a variadic has no most)
        self.min_arity: int | None = arity
        self.max_arity: int | None = arity

    def fits(self, n: int) -> bool:
        """Whether a call with `n` arguments can reach this definition (#3835, #8161 P5)."""
        if self.min_arity is None:
            return False
        return self.min_arity <= n and (self.max_arity is None or n <= self.max_arity)


class _Set:
    """One filtered candidate list with the lookups the ladder needs, built once."""

    __slots__ = ("_prefix", "by_dir", "by_path", "defs", "dup_paths", "n_paths", "owners")

    def __init__(self, defs: list[_Definition], signatures: tuple[_Definition, ...] = ()) -> None:
        self.defs = defs
        self.by_path: dict[str, _Definition] = {}  # path -> first definition in it
        self.by_dir: dict[str, list[_Definition]] = {}
        # path -> the distinct owners (classes; None = free) defining the name there.
        # #3836: a class that only DECLARES it (an interface, an `abstract` method)
        # counts too: a receiver may be that type, so it is one more candidate
        # class, though never a target itself.
        self.owners: dict[str, set[str | None]] = {}
        # paths holding the name more than once (C `#if` / `#else` variants of one function)
        self.dup_paths: set[str] = set()
        for d in signatures:
            self.owners.setdefault(d.path, set()).add(d.owner_key)
        for d in defs:
            self.owners.setdefault(d.path, set()).add(d.owner_key)
            if d.path not in self.by_path:
                self.by_path[d.path] = d
                self.by_dir.setdefault(d.pkg, []).append(d)
            elif d.kind == "function":
                self.dup_paths.add(d.path)
        self.n_paths = len(self.by_path)
        self._prefix: dict[tuple[str, ...], list[_Definition]] | None = None

    def nearest(self, src_parts: tuple[str, ...]) -> _Definition | None:
        """`_nearest_of` over the whole set, through a directory-prefix index.

        The deepest directory prefix of the caller that any candidate shares is
        the best shared depth; among the candidates at exactly that depth the
        shallowest wins, and two equally shallow ones are a tie -- the same
        order `_rank` defines, without ranking every candidate.
        """
        if self.n_paths < 16:
            return _nearest_of(list(self.by_path.values()), src_parts)
        if self._prefix is None:
            self._prefix = {}
            for d in self.by_path.values():
                for k in range(len(d.parts) + 1):
                    self._prefix.setdefault(d.parts[:k], []).append(d)
        for k in range(len(src_parts), -1, -1):
            group = self._prefix.get(src_parts[:k])
            if group:
                # every member shares exactly k directories (deeper prefixes were empty)
                return _nearest_of(group, src_parts)
        return None


def _object_of(shape: str | None) -> str | None:
    """#10124: the object a TS/JS member belongs to (`member:api`, `member=>api`), else None."""
    if shape and shape.startswith(("member:", "member=>")):
        return shape[8:] if shape[6] == "=" else shape[7:]
    return None


def _held_by_property(shape: str | None) -> bool:
    """#11127: a member of a literal another object holds (`member:.math`, `exports.math = {..}`): no module export."""
    return (_object_of(shape) or "").startswith(".")


def _set_arity_range(definition: _Definition, func: dict[str, Any]) -> None:
    """[fewest, most (None: variadic), the header's parameter count] (#8161 P5), where the detector read one."""
    rng = func.get("arity_range")
    if isinstance(rng, list) and len(rng) in (2, 3):
        definition.min_arity, definition.max_arity = int(rng[0]), (None if rng[1] is None else int(rng[1]))
        if len(rng) == 3:
            definition.arity = int(rng[2])


class _Bucket:
    """Every definition of one name in one link group. The lookup sets are built
    on first use -- most names in a repository are never called by that name:
    `all`, `free` (free functions and classes -- what a bare call may reach),
    `methods` (functions with an owner -- what a receiver may reach)."""

    __slots__ = ("_all", "_free", "_methods", "_objects", "by_owner", "defs", "signatures")

    def __init__(self) -> None:
        self.defs: list[_Definition] = []
        # owner key -> every definition of this name on a class of that name.
        # Several: two programs can share a PROGRAM-ID (zopeneditor's SAM1 and
        # SAM1LIB), two packages a class name -- `owned()` picks among them.
        self.by_owner: dict[str, list[_Definition]] = {}
        # #3836: bodyless declarations of the name on a class (an interface or
        # `abstract` method): never targets (#3757), but they say the call
        # dispatches to an override the scan cannot pick
        self.signatures: list[_Definition] = []
        self._all: _Set | None = None
        self._free: _Set | None = None
        self._methods: _Set | None = None
        self._objects: dict[tuple[str, str], list[_Definition]] | None = None

    def members_of(self, path: str, obj: str) -> list[_Definition]:
        """#10124: the definitions of this name that file `path`'s object `obj` holds."""
        if self._objects is None:
            self._objects = {}
            for d in self.defs:
                owner = _object_of(d.shape)
                if owner:
                    self._objects.setdefault((d.path, owner), []).append(d)
        return self._objects.get((path, obj), [])

    def add(self, d: _Definition) -> None:
        self.defs.append(d)
        if d.kind == "function" and d.owner_key is not None:
            self.by_owner.setdefault(d.owner_key, []).append(d)

    @property
    def all(self) -> _Set:
        if self._all is None:
            self._all = _Set(self.defs)
        return self._all

    @property
    def free(self) -> _Set:
        if self._free is None:
            # #3758/#3759: an object-literal method or a member assignment has no
            # owning class but binds no name either -- a bare call cannot reach it
            self._free = _Set(
                [
                    d
                    for d in self.defs
                    if (d.kind == "class" or d.owner_key is None) and not (d.shape or "").startswith("member")
                ]
            )
        return self._free

    @property
    def methods(self) -> _Set:
        if self._methods is None:
            self._methods = _Set(
                [
                    d
                    for d in self.defs
                    if d.kind == "function" and (d.owner_key is not None or d.shape == EXTENSION_SHAPE)
                ],
                tuple(self.signatures),
            )
        return self._methods


def _cpp_tie_order(functions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`functions` with every set of same-named ones reordered in the slots they hold, for the ties the first one wins.

    A free function comes before a class's member (`fmt::format(x)` is not `formatter<bytes>::format`), and among the
    free ones, or one class's, the last written comes first; classes keep their listed order. The detector lists a
    file's functions by weight, so without this a changed `branch` count moved C++ links (#12170).
    """
    groups: dict[str, dict[str, list[int]]] = {}  # name -> owner ("" = free) -> slots
    for i, fn in enumerate(functions):
        owner = str(fn.get("parent_class_name") or "")
        groups.setdefault(str(fn.get("name") or ""), {}).setdefault(owner, []).append(i)
    out = list(functions)
    for owners in groups.values():
        by_line = {
            owner: sorted(slots, key=lambda i: int(functions[i].get("start_line", 0) or 0), reverse=True)
            for owner, slots in owners.items()
        }
        slot_owner = sorted((i, owner) for owner, slots in owners.items() for i in slots)
        ranked = by_line.get("", []) + [by_line[owner].pop(0) for _, owner in slot_owner if owner]
        for (slot, _), i in zip(slot_owner, ranked, strict=True):
            out[slot] = functions[i]
    return out


def _index(parsed_files: list[dict[str, Any]]) -> dict[tuple[str, str], _Bucket]:
    """(link group, name key) -> every definition of that name, in scan order.

    Functions and classes share the index: a constructor call `Foo(...)` names
    the class (contract C3). Synthetic top-level slices are callers, never
    definitions.
    """
    index: dict[tuple[str, str], _Bucket] = {}
    entries: list[tuple[tuple[str, str], _Definition]] = []  # #10729: COBOL ENTRY names, added last
    for f in parsed_files:
        path = f.get("path", "")
        lang = str(f.get("lang_id", "")).lower()
        group = _scoped_group(lang, path)  # #9964
        dir_, stem = _dirname(path), _stem(path)
        parts = _parts(dir_)
        pkg = _package_dir(dir_, lang)
        for entry, cls in entry_point_programs(f):
            name = str(cls.get("name") or "")
            start = int(cls.get("start_line", 0) or 0)
            definition = _Definition(path, dir_, parts, stem, name, start, None, "class", pkg=pkg)
            entries.append(((group, _key(entry, lang)), definition))
        functions = f.get("functions", []) or []
        if lang == "cpp":
            functions = _cpp_tie_order(functions)
        for func in functions:
            if func.get("is_synthetic_slice"):
                continue
            shape = func.get("def_shape") or None
            if shape == "main_line":
                # #7170: a COBOL main line is named after its program but entered at the
                # program's start, never PERFORMed or called by that name: a caller, not a target.
                continue
            if shape == C_MACRO_NAMED_SHAPE:
                # #9327: `TEST_IMPL(kill) {` is `run_test_kill`: libc's `kill(...)` is not a call of it, and a
                # `kill` helper in the same file is not a recursion through it. A caller, never a target.
                continue
            name = str(func.get("name") or "")
            # #9965: an AGC label is one token, dots and slashes included (`CRS61.1`, `P34/P74A`): never `owner.leaf`.
            leaf, prefix = (name, None) if lang in _VERBATIM_NAME_LANGS else _leaf(name)
            if not leaf:
                continue
            owner = func.get("parent_class_name") or prefix
            owner_key = _key(_leaf(owner)[0], lang) if owner else None
            if shape == "signature":
                # #3757: an interface member, an `abstract` method, an overload
                # signature -- no code runs there, so no call lands there. A
                # class's declaration is kept aside (#3836, see _Bucket.signatures).
                if owner_key is not None:
                    declaration = _Definition(
                        path,
                        dir_,
                        parts,
                        stem,
                        name,
                        int(func.get("start_line", 0) or 0),
                        owner_key,
                        "function",
                        shape,
                        int(func.get("args", 0) or 0),
                        pkg=pkg,
                    )
                    _set_arity_range(declaration, func)
                    index.setdefault((group, _key(leaf, lang)), _Bucket()).signatures.append(declaration)
                continue
            definition = _Definition(
                path,
                dir_,
                parts,
                stem,
                name,
                int(func.get("start_line", 0) or 0),
                owner_key,
                "function",
                shape,
                int(func.get("args", 0) or 0),
                pkg=pkg,
                params=func.get("param_types"),
                param_names=func.get("param_names"),
                return_type=func.get("return_type"),
                ext_receiver=(
                    (func.get("calls_out_receiver_types") or {}).get("this")
                    if lang == "kotlin" and shape == EXTENSION_SHAPE
                    else None
                ),
                is_const=bool(func.get("is_const_method")) if lang == "cpp" else False,
                char_width=func.get("cpp_char_width") if lang == "cpp" else None,
                arg0_kind=func.get("cpp_arg0_kind") if lang == "cpp" else None,
            )
            definition.prop = bool(_PROPERTY_DECORATORS.intersection(func.get("decorated_by") or ()))
            _set_arity_range(definition, func)
            index.setdefault((group, _key(leaf, lang)), _Bucket()).add(definition)
        for cls in f.get("classes", []) or []:
            name = str(cls.get("name") or "")
            if name:
                index.setdefault((group, _key(name, lang)), _Bucket()).add(
                    _Definition(
                        path, dir_, parts, stem, name, int(cls.get("start_line", 0) or 0), None, "class", pkg=pkg
                    )
                )
                if lang in ("ruby", "crystal"):
                    # #10123: under its leaf with its full module path (`_path_class` reads it), and a nested
                    # class under that path too, so a call naming the path lands on this row
                    full = str(cls.get("qualified_name") or name)
                    if cls.get("is_module"):
                        # #10123: a namespace, which `.new` cannot construct: by leaf and by full path
                        md = _Definition(path, dir_, parts, stem, full, 0, None, "class", pkg=pkg)
                        for mk in ("@module::" + _leaf(full)[0], "@module|" + full):
                            index.setdefault((group, mk), _Bucket()).add(md)
                    d = _Definition(path, dir_, parts, stem, full, 0, None, "class", pkg=pkg)
                    index.setdefault((group, "::" + _leaf(full)[0]), _Bucket()).add(d)
                    # and a top-level class under `^::Name`, which no same-named nested class shares
                    key = full if full != name else "" if "::" in name else "^::" + name
                    if key:
                        d = _Definition(path, dir_, parts, stem, name, 0, None, "class", pkg=pkg)
                        index.setdefault((group, key), _Bucket()).add(d)
    # #10729: `ENTRY 'X'` is a second key into its program, and only for a name nothing else defines, so it
    # never shadows a paragraph or a PROGRAM-ID. A PERFORM cannot leave its program, so what is left is a CALL.
    taken = {slot for slot, _alias in entries if slot in index}
    for slot, alias in entries:
        if slot not in taken:
            index.setdefault(slot, _Bucket()).add(alias)
    return index


# What a language calls a class's constructor, when it is a method (#3642
# follow-up). A call that resolves to a class is linked to this method, so the
# function graph sees `Foo(...)` reach `Foo.__init__`. Languages not listed
# name the constructor after the class (java, c#, c++, dart); go, rust, c and
# the rest have no constructor method at all, and keep the class as the target.
_CONSTRUCTOR_NAMES: dict[str, tuple[str, ...]] = {
    "crystal": ("initialize",),
    "python": ("__init__", "__new__"),
    "embedded_python": ("__init__", "__new__"),
    "javascript": ("constructor",),
    "typescript": ("constructor",),
    "kotlin": ("constructor",),
    "php": ("__construct",),
    "ruby": ("initialize",),
    "swift": ("init",),
    "solidity": ("constructor",),
}
_CLASS_NAMED_CONSTRUCTOR_LANGS = frozenset({"java", "csharp", "cpp", "dart", "apex", "objective-c", "powershell"})


def _constructor_of(
    index: dict[tuple[str, str], "_Bucket"],
    cls: _Definition,
    lang: str,
    imports: dict[str, set[str]] | None = None,
) -> _Definition | None:
    """The constructor method of class definition `cls`, if the scan extracted one.

    One in the class's own file, else one beside it with the same stem (a C++
    `foo.h` class, its `Foo::Foo` in `foo.cpp`), or in C++ a same-stem `.cc`/`.cpp`
    implementation file that `#include`s the class's header (`include/fmt/os.h` -> `src/os.cc`), or (#9328) the
    only out-of-line definition, in a file of any stem that includes the header or is included by it.
    """
    leaf = _leaf(cls.name)[0]
    names = _CONSTRUCTOR_NAMES.get(lang) or ((leaf,) if lang in _CLASS_NAMED_CONSTRUCTOR_LANGS else ())
    group = _group(lang)
    owner = _key(leaf, lang)
    for n in names:
        bucket = index.get((group, _key(n, lang)))
        defs = [d for d in (bucket.by_owner.get(owner, []) if bucket else []) if d.kind == "function"]
        if not defs:
            continue
        for d in defs:
            if d.path == cls.path:
                return d
        for d in defs:
            if d.dir == cls.dir and d.stem == cls.stem:
                return d
        if lang == "cpp" and imports:
            for d in defs:
                if d.stem == cls.stem and cls.path in imports.get(d.path, ()):
                    return d
        # #9328: the one out-of-line `Class::Class` of a class sits in a file that includes the class's header or is
        # included by it, whatever its stem (fmt's `utf8_to_utf16` in format-inl.h, the class in format.h)
        if lang == "cpp" and imports and len(defs) == 1:
            d = defs[0]
            if cls.path in imports.get(d.path, ()) or d.path in imports.get(cls.path, ()):
                return d
    return None


def _include_closure(imports: dict[str, set[str]], path: str, memo: dict[str, set[str]]) -> set[str]:
    """#6266: every file `path` reaches through imports, transitively (a C++ include's own includes are visible too)."""
    if path not in memo:
        seen: set[str] = set()
        todo = list(imports.get(path, ()))
        while todo:
            nxt = todo.pop()
            if nxt not in seen:
                seen.add(nxt)
                todo.extend(imports.get(nxt, ()))
        memo[path] = seen
    return memo[path]


def _include_depths(imports: dict[str, set[str]], path: str) -> dict[str, int]:
    """#6266: how many include hops each file reachable from `path` is away (a direct include is 1)."""
    depth: dict[str, int] = {}
    level = list(imports.get(path, ()))
    hops = 1
    while level:
        level = [f for f in dict.fromkeys(level) if f not in depth]
        depth.update(dict.fromkeys(level, hops))
        level = [n for f in level for n in imports.get(f, ())]
        hops += 1
    return depth


# #6266: a type alias of a class (`typedef Private<PublicType> Base;` / `using Base = Private<P>;`). A ctor-init entry
# naming one (doomsday's DE_PIMPL `Impl(Public *i) : Base(i)`) calls the aliased base's constructor. Capitalised names
# only, and only where the target is a class the repo declares: `typedef int Bool;` shares its name with a data member.
_UID = "[" + ID_START + "][" + ID_CONTINUE + "]*"  # #8916: Unicode identifier, not `[A-Za-z_]\\w*`
_UQID = "[" + ID_START + "][" + ID_CONTINUE + ":]*"
_UCAP = "[" + CAPITAL + "][" + ID_CONTINUE + "]*"
_ALIAS_DECL = re.compile(
    r"\btypedef\b\s*(?:typename\s+)?(" + _UQID + r")\s*(?:<[^;{}()]*>)?[\s*&]*(" + _UCAP + r")\s*;"
    r"|\busing\s+(" + _UCAP + r")\s*=\s*(?:typename\s+)?(" + _UQID + r")"
)
_TYPE_ALIAS_DECL = re.compile(
    r"\btypedef\b\s*(?:typename\s+)?(" + _UQID + r")\s*(?:<[^;{}()]*>)?[\s*&]*(" + _UID + r")\s*;"
    r"|\busing\s+(" + _UID + r")\s*=\s*(?:typename\s+)?(" + _UQID + r")"
)
_CLASS_DECL = re.compile(r"\b(?:class|struct)\s+(?:[A-Z_]+\s+)?(" + _UID + r")\s*[:{<;]")
# a data member `PType *Type = nullptr;` (the declared type, then the name, at a line start)
_FIELD_DECL = re.compile(
    r"(?m)^[ \t]*(?:(?:static|mutable|const|constexpr|volatile|inline)[ \t]+)*("
    + _UQID
    + r"(?:<[^;{}()]*>)?)[ \t*&]+("
    + _UCAP
    + r")[ \t]*(?:=[^;{}]*|\{[^;{}]*\})?;"
)
_NOT_A_TYPE = frozenset({"return", "typedef", "using", "delete", "goto", "case", "else", "throw", "break", "continue"})
_COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


_CPP_WRAPPER_TYPES = frozenset({"unique_ptr", "shared_ptr", "weak_ptr", "optional", "expected"})
_CPP_WRAPPER_ARG = re.compile(r"\s*<\s*(?:const\s+)?(?:typename\s+)?(" + _UQID + r")")


def class_alias_names(texts: Any) -> frozenset[str]:
    """#6266: the names that alias a class the texts declare (`Base` of `typedef Private<P> Base;`), over C++ sources."""
    return class_alias_tables(("", t) for t in texts)[0]


def class_alias_tables_full(sources: Any) -> tuple[frozenset[str], dict[str, frozenset[str]], dict[str, str]]:
    """Like `class_alias_tables`, plus an unambiguous `alias -> target_class` map for C++
    receiver typing (`using string_view = basic_string_view<char>;` -> `string_view: basic_string_view`)."""
    declared: set[str] = set()
    aliases: set[tuple[str, str]] = set()
    type_aliases: set[tuple[str, str]] = set()
    by_path: dict[str, set[tuple[str, str]]] = {}
    fields: set[str] = set()
    for path, text in sources:
        clean = _COMMENT.sub(" ", text)
        declared.update(_CLASS_DECL.findall(clean))
        for m in _ALIAS_DECL.finditer(clean):
            pair = (m.group(2) or m.group(3), (m.group(1) or m.group(4)).rsplit("::", 1)[-1])
            aliases.add(pair)
            by_path.setdefault(path, set()).add(pair)
        for m in _TYPE_ALIAS_DECL.finditer(clean):
            alias_name = m.group(2) or m.group(3)
            target = (m.group(1) or m.group(4)).rsplit("::", 1)[-1]
            if target in _CPP_WRAPPER_TYPES and m.group(4):
                wm = _CPP_WRAPPER_ARG.match(clean, m.end())
                if wm is not None:
                    target = wm.group(1).rsplit("::", 1)[-1]
            type_aliases.add((alias_name, target))
        fields.update(
            m.group(2) for m in _FIELD_DECL.finditer(_ALIAS_DECL.sub(" ", clean)) if m.group(1) not in _NOT_A_TYPE
        )
    names = frozenset(name for name, target in aliases if target in declared and name not in fields)
    foreign = {
        path: frozenset(name for name, target in pairs if target not in declared and name not in fields)
        for path, pairs in by_path.items()
    }
    # Build unambiguous alias -> target map (only when an alias maps to a single declared class)
    targets_by_alias: dict[str, set[str]] = {}
    for name, target in type_aliases:
        if target in declared and name != target and name not in declared:
            targets_by_alias.setdefault(name, set()).add(target)
    alias_map = {name: next(iter(tgts)) for name, tgts in targets_by_alias.items() if len(tgts) == 1}
    return names, {path: names_ for path, names_ in foreign.items() if names_}, alias_map


def class_alias_tables(sources: Any) -> tuple[frozenset[str], dict[str, frozenset[str]]]:
    """#6266: over `(path, text)` C++ sources, the names that alias a class the sources declare (`Base` of
    `typedef Private<P> Base;`), and per path the names it aliases to a type no source declares (`using Base =
    std::vector<T>;` of doomsday's `List`)."""
    names, foreign, _ = class_alias_tables_full(sources)
    return names, foreign


def _init_entry_not_a_base(
    bucket: "_Bucket",
    callee: str,
    lang: str,
    src_path: str,
    caller_dir: str,
    imports: dict[str, set[str]],
    closures: dict[str, set[str]],
    step: str,
    class_aliases: frozenset[str] = frozenset(),
) -> bool:
    """#6266: a ctor-init entry names a base only when a class of that name is visible from the file (its own, its
    directory's, or its include closure's). A tie among several classes of that name (a nested `Node`, another
    platform's copy of a base) pins the one in the caller's own directory, else the one the include closure reaches
    (doomsday's `de::DialogWidget` beside `de::term::DialogWidget`); a class and its own constructor
    function tying is no ambiguity; failing both, the class fewest include hops away (`term::Widget`, not the `de::Widget`
    its header includes). A file with no includes at all reaches its bases some other way (doom3-bfg
    headers get `idException` from a precompiled header): visibility says nothing there, so its entries stay bases.
    An entry naming a class alias (`Base` of DE_PIMPL's `typedef Private<P> Base`, declared in a header the file need
    not include itself) is a base call whatever class of that name is in view."""
    if callee in class_aliases:
        return False
    visible = [
        d
        for d in bucket.defs
        if (d.kind == "class" or d.owner_key == _key(callee, lang))
        and (
            d.path == src_path
            or _dirname(d.path) == caller_dir
            or d.path in _include_closure(imports, src_path, closures)
        )
    ]
    if step == "tie" and sum(d.kind == "class" for d in bucket.defs) > 1:
        seen = [d for d in visible if d.kind == "class"]
        near = [d for d in seen if d.path == src_path or _dirname(d.path) == caller_dir]
        if not near and len(seen) > 1:  # none beside the caller: the one its includes reach first
            hops = _include_depths(imports, src_path)
            nearest = min(hops[d.path] for d in seen)
            seen = [d for d in seen if hops[d.path] == nearest]
        return len(near or seen) != 1
    return not visible and bool(imports.get(src_path))


def _imports_by_file(dependency_edges: list[dict[str, Any]] | None) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for e in dependency_edges or []:
        if e.get("edge_kind", "import") == "import":
            out.setdefault(e.get("src", ""), set()).add(e.get("dst", ""))
    return out


# Barrel files: a package's public face, which mostly re-exports what its
# modules define (`from .param_functions import Depends as Depends` in a
# package `__init__.py`, `export * from "./x"` in an `index.ts`). A caller that
# imports the barrel can see what the barrel imports.
_BARREL_BASENAMES = frozenset(
    {"__init__.py", "index.js", "index.ts", "index.tsx", "index.jsx", "index.mjs", "index.cjs", "index.mts"}
)
# Barrels import barrels (`pkg/__init__.py` -> `pkg/sub/__init__.py`); follow at most this many.
_BARREL_HOPS = 2


# #4253: `export * from` chains (zod: v4/index -> classic/index -> external -> schemas) are followed
# through any file, not just a barrel basename, this many hops (cycle-safe) and at most this many files.
_STAR_HOPS = 8
_STAR_FILES = 256


def _star_closure(start: set[str], star_exports: dict[str, set[str]] | None) -> set[str]:
    """The files reached from `start` by following `export * from` specifiers (bounded, cycle-safe)."""
    if not star_exports:
        return set()
    seen: set[str] = set()
    frontier = set(start)
    for _ in range(_STAR_HOPS):
        nxt: set[str] = set()
        for f in sorted(frontier):
            for d in sorted(star_exports.get(f, ())):
                if d not in seen and d not in start and len(seen) < _STAR_FILES:
                    seen.add(d)
                    nxt.add(d)
        frontier = nxt
        if not frontier:
            break
    return seen


def _with_reexports(
    imports: dict[str, set[str]], star_exports: dict[str, set[str]] | None = None
) -> dict[str, set[str]]:
    """#3642 follow-up: each file's imports plus what the barrels among them import.

    `from fastapi import Depends` resolves to `fastapi/__init__.py`, which only
    re-exports `Depends` from `fastapi/param_functions.py`. Without this the
    import step finds no definition in the barrel and the call falls through
    to a repository-wide name search. Only barrel files are expanded, and only
    `_BARREL_HOPS` deep, so importing an ordinary module never makes its own
    imports visible.
    """
    out: dict[str, set[str]] = {}
    for src, dsts in imports.items():
        seen = set(dsts)
        frontier = [d for d in dsts if posixpath.basename(d) in _BARREL_BASENAMES]
        for _ in range(_BARREL_HOPS):
            nxt = []
            for barrel in frontier:
                for d in imports.get(barrel, ()):
                    if d != src and d not in seen:
                        seen.add(d)
                        if posixpath.basename(d) in _BARREL_BASENAMES:
                            nxt.append(d)
            frontier = nxt
        seen |= _star_closure(seen, star_exports) - {src}
        out[src] = seen
    return out


# #8161 (J5): words in a recorded parent list that name no class (`extends X implements A, B`, `public Base`)
_PARENT_LIST_KEYWORDS = frozenset(
    {"extends", "implements", "with", "public", "protected", "private", "internal", "virtual", "sealed", "open"}
)
_PARENT_TYPE_ARGS = re.compile(r"<[^<>]*>|\[[^\[\]]*\]|\([^()]*\)")
_PARENT_NAME = re.compile(
    r"[" + ID_START + "$][" + ID_CONTINUE + r"$]*(?:(?:\.|::)[" + ID_START + "$][" + ID_CONTINUE + r"$]*)*"
)


def _parent_names(raw: Any) -> list[str]:
    """#8161 (J5): the class names in one recorded parent entry, leaf form. A header records its whole parent
    clause as one string (`Holder<String> implements Scaled, Serializable`, Python's `Base, Mixin, metaclass=M`,
    C#'s `Base<int>, IFoo`), which as one lineage key matched no class: type arguments and call parentheses
    go, the list splits on commas and keywords, and a `name=value` keyword argument is no parent."""
    text = str(raw)
    for _ in range(8):  # nested `<...>` / `[...]` / `(...)`, innermost first
        stripped = _PARENT_TYPE_ARGS.sub("", text)
        if stripped == text:
            break
        text = stripped
    # a header the detector cut inside the type arguments (`DoomColumnFunction<byte` of `<byte[],short[]>`) leaves
    # an unbalanced opener: the name is the identifier before it
    heads = (_PARENT_NAME.match(part) for part in re.split(r"[,\s]+", text) if part and "=" not in part)
    return [_leaf(m.group(0))[0] for m in heads if m and m.group(0) not in _PARENT_LIST_KEYWORDS]


def _qualified_parent_pairs(raw: Any) -> list[tuple[str, str]]:
    """Extract `(outer, inner)` pairs from qualified parent entries like `Annotatable.Builder<Builder>`."""
    text = str(raw)
    for _ in range(8):
        stripped = _PARENT_TYPE_ARGS.sub("", text)
        if stripped == text:
            break
        text = stripped
    out: list[tuple[str, str]] = []
    for part in re.split(r"[,\s]+", text):
        if not part or "=" in part:
            continue
        m = _PARENT_NAME.match(part)
        if not m or m.group(0) in _PARENT_LIST_KEYWORDS:
            continue
        tok = m.group(0)
        if "." in tok:
            outer, inner = tok.rsplit(".", 1)
            out.append((outer.rsplit(".", 1)[-1], inner))
    return out


# (link group, class key) -> its direct parents, an insertion-ordered set
_Parents = dict[tuple[str, str], dict[str, None]]


def _ancestry(parsed_files: list[dict[str, Any]]) -> _Parents:
    """(link group, class key) -> the names it inherits from, directly, in the order the class rows record them."""
    parents: _Parents = {}
    # #10123: (link group, module) -> what its `included do` (0) includes and (1) prepends into the including class
    hooks: dict[tuple[str, str], tuple[dict[str, None], dict[str, None]]] = {}
    for f in parsed_files:
        lang = str(f.get("lang_id", "")).lower()
        group = _group(lang)
        for cls in f.get("classes", []) or []:
            name = str(cls.get("name") or "")
            if not name:
                continue
            bases = [n for b in cls.get("inheritance", []) or [] for n in _parent_names(b)]
            # #11127: a Perl package `My::Child` owns its subs as `Child`, as the lineage spells it
            named = _leaf(name)[0] if lang == "perl" else name
            parents.setdefault((group, _key(named, lang)), {}).update(dict.fromkeys(_key(b, lang) for b in bases))
            # #10123: the bases this one class declares, for same-named classes whose leaf rows merge above
            own = f"@{f.get('path')}|{cls.get('qualified_name') or name}"
            parents.setdefault((group, own), {}).update(dict.fromkeys(_key(b, lang) for b in bases))
            # #10123: the modules this class prepends, which answer before its own methods
            pre = [_key(m, lang) for m in cls.get("prepends", []) or []]
            if pre:
                parents.setdefault((group, "^" + _key(name, lang)), {}).update(dict.fromkeys(pre))
                parents.setdefault((group, "^" + own), {}).update(dict.fromkeys(pre))
            held = [cls.get(k, []) for k in ("concern_includes", "concern_prepends")]
            if any(held):
                for into, mods in zip(hooks.setdefault((group, _key(name, lang)), ({}, {})), held, strict=True):
                    into.update(dict.fromkeys(_key(m, lang) for m in mods))
    if hooks:
        _run_included_hooks(parents, hooks)
    # #11127: a Swift `extension X: P` in any file, added after every class row so the superclass stays first
    for f in parsed_files:
        lang = str(f.get("lang_id", "")).lower()
        for key, parent in (f.get("namespace_imports") or {}).items() if lang == "swift" else ():
            if key.startswith(_SWIFT_CONFORMANCE_PREFIX):
                extended = key[len(_SWIFT_CONFORMANCE_PREFIX) :].partition(" ")[0]
                row = parents.setdefault((_group(lang), _key(extended, lang)), {})
                row.update(dict.fromkeys(_key(b, lang) for b in _parent_names(parent)))
    return parents


def _run_included_hooks(
    parents: _Parents, hooks: dict[tuple[str, str], tuple[dict[str, None], dict[str, None]]]
) -> None:
    """#10123: run each `ActiveSupport::Concern` `included do` on the classes that include the module. What it
    includes is searched before the concern, as Ruby orders it, and a concern it includes runs its own block too.
    `prepend`ing the concern runs no block. The concern's own methods reach the same modules (its `+` row), since
    they run on the including class."""

    def run(group: str, module: str, seen: set[str]) -> tuple[dict[str, None], dict[str, None]]:
        mixed: dict[str, None] = {}
        prepended: dict[str, None] = {}
        includes, prepends = hooks.get((group, module), ({}, {}))
        prepended.update(prepends)
        for inner in includes:
            if inner not in seen:
                seen.add(inner)
                deeper, pre = run(group, inner, seen)
                mixed.update(deeper)
                prepended.update(pre)
                mixed[inner] = None
        return mixed, prepended

    for (group, key), row in list(parents.items()):
        if key.startswith("^"):
            continue
        before = parents.get((group, "^" + key), {})
        ordered: dict[str, None] = {}
        for parent in row:
            if parent not in before:
                mixed, prepended = run(group, parent, {parent})
                ordered.update(mixed)
                if prepended:
                    parents.setdefault((group, "^" + key), {}).update(prepended)
            ordered[parent] = None
        parents[(group, key)] = ordered
    for group, module in hooks:
        mixed, prepended = run(group, module, {module})
        parents[(group, "+" + module)] = {**prepended, **mixed}


_PARENT_CTOR_WORDS = {"csharp": "base", "powershell": "base"}
_CSHARP_INTERFACE_NAME = re.compile(r"I[A-Z][a-z]")


def _expand_super_ctor(
    func: dict[str, Any],
    index: dict[tuple[str, str], "_Bucket"],
    parents: _Parents,
    group: str,
    lang: str,
    local: dict[str, set[str]],
) -> None:
    """#3772: a constructor's `super(...)` becomes a call to its in-repo superclass's constructor.

    C#'s and PowerShell's word is `base` (#12187, #10707). The detector keeps the word (with its argument counts) only in a
    constructor; here it is replaced by the direct parent classes the scan knows. A parent outside the repo
    (`Exception`) leaves no call. The counts move to the parent name for overload choice.
    """
    owner = func.get("parent_class_name") or _leaf(str(func.get("name") or ""))[1]
    okey = _key(_leaf(str(owner))[0], lang) if owner else ""
    # a nested class name repeats across files (`HiColor`): the declaration in the caller's own file wins
    direct = sorted(local.get(okey) or parents.get((group, okey)) or set()) if owner else []
    # an `extends Base<T>` is recorded with its type arguments: `Base` names the class
    # (a header broken after `extends A` can leave `A implements` as one recorded name)
    named = sorted({_leaf(p.split("<")[0].split()[0])[0] for p in direct if p.strip()})
    # #12187: a C# base list also names interfaces (`I` + capital + small), which have no constructor
    known = [
        p
        for p in named
        if _is_class(index, group, p, lang)
        and not (lang in ("csharp", "powershell") and _CSHARP_INTERFACE_NAME.match(p))
    ]
    # #12187: `X<T, K> : X<T>` beside `X<T> : Y` merges both base lists under one name: no guess
    if lang == "csharp" and len(known) > 1 and any(_key(p, lang) == okey for p in known):
        known = []
    arities = func.setdefault("calls_out_arities", {})
    quals = func.setdefault("calls_out_qualifiers", {})
    keyword = _PARENT_CTOR_WORDS.get(lang, "super")
    counts = arities.pop(keyword, None)
    quals.pop(keyword, None)
    calls = [c for c in func["calls_out_to"] if c != keyword]
    for p in known:
        if p not in calls:
            calls.append(p)
        if counts:
            arities.setdefault(p, []).extend(a for a in counts if a not in arities.get(p, []))
        quals.setdefault(p, [""])
    func["calls_out_to"] = calls


_FIELD_CHAIN_LANGS = ("javascript", "typescript", "java", "csharp", "kotlin", "go", "scala", "dart", "php", "rust")
# `T`, `E2`: a type parameter by convention, whose bound the walk does not read
_TYPE_PARAMETER = re.compile(r"[A-Z][0-9]?\Z")
_ClassFields = dict[str, tuple[str, dict[str, str], tuple[str, ...]]]


def _class_fields(parsed_files: list[dict[str, Any]], lang: str) -> _ClassFields:
    """#11127: class key -> (its file, field -> declared type, the file's imports), for class names only one file declares."""
    found: _ClassFields = {}
    shared: set[str] = set()
    for f in parsed_files:
        if str(f.get("lang_id", "")).lower() != lang:
            continue
        for cls in f.get("classes", []) or []:
            if name := str(cls.get("name") or ""):
                key = _key(_leaf(name)[0], lang)
                # Scala's `class Db` and its companion `object Db` are two rows of one file with one field map
                if key in found and (lang != "scala" or found[key][0] != str(f.get("path", ""))):
                    shared.add(key)
                raw = tuple(str(i) for i in f.get("raw_imports") or ())
                found[key] = (str(f.get("path", "")), cls.get("field_types") or {}, raw)
    return {k: v for k, v in found.items() if k not in shared and v[1]}


# the names every Rust file has without a `use`: a glob import cannot turn one into a repo alias
_RUST_PRELUDE = frozenset({"Box", "Option", "Result", "String", "Vec"})


def _rust_crate_may_name(ft: str, raw: tuple[str, ...]) -> bool:
    """#11127: whether a `use` of a path in this crate may bring `ft` in, say a `type` alias of a repo class."""
    local = [i for i in raw if i.startswith(("crate::", "super::", "self::"))]
    if any(i.endswith("::" + ft) for i in raw):
        return any(i.endswith("::" + ft) for i in local)
    return ft not in _RUST_PRELUDE and any(i.endswith("::*") for i in local)


def _field_type_visible(home: str, ft: str, owner_path: str, raw: tuple[str, ...], seen: set[str], lang: str) -> bool:
    """Whether the file declaring a field of type `ft` can mean the repo class in `home`."""
    if lang == "csharp" or home == owner_path or home in seen:
        return True  # C# namespaces are no paths: the one class of that name, as for a single typed receiver
    if lang not in ("java", "kotlin", "scala") or any(i.endswith("." + ft) for i in raw):
        return False  # Java: `import org.lib.Repo;` names another class than a neighbour's `Repo`
    return _package_dir(_dirname(home), lang) == _package_dir(_dirname(owner_path), lang)


def _swift_class_fields(parsed_files: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """#11127: class key -> property -> declared type, over the type's body and its extensions ("" where two differ)."""
    found: dict[str, dict[str, str]] = {}
    for f in parsed_files:
        if str(f.get("lang_id", "")).lower() != "swift":
            continue
        for cls in f.get("classes", []) or []:
            if (name := str(cls.get("name") or "")) and (fields := cls.get("field_types")):
                held = found.setdefault(_key(_leaf(name)[0], "swift"), {})
                for field, ftype in fields.items():
                    held[field] = ftype if held.get(field, ftype) == ftype else ""
    return found


def _swift_type_names(parsed_files: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """#11127: type key ("" the file level) -> name -> what a `typealias` names, "" for a type parameter or where
    two declarations differ."""
    found: dict[str, dict[str, str]] = {}
    for f in parsed_files:
        if str(f.get("lang_id", "")).lower() != "swift":
            continue
        for alias, to in (f.get("namespace_imports") or {}).items():
            if alias.startswith(_SWIFT_TYPE_PREFIX):
                scope, _, name = alias[len(_SWIFT_TYPE_PREFIX) :].partition(" ")
                held = found.setdefault("" if scope == "-" else _key(scope, "swift"), {})
                held[name] = to if held.get(name, to) == to else ""
    return found


def _swift_declared_type(
    name: str,
    names: dict[str, dict[str, str]],
    lineage: list[str],
    index: dict[tuple[str, str], "_Bucket"],
    group: str,
) -> str:
    """#11127: the type a written Swift name stands for in the caller's class: through aliases, "" for a type
    parameter. The class's own declarations hide a repo type of the same name, a file-level alias does not."""
    for _ in range(4):  # an alias of an alias; a cycle stops here
        to = next((held[name] for k in lineage if name in (held := names.get(k, {}))), None)
        if to is None:
            to = None if _is_class(index, group, name, "swift") else names.get("", {}).get(name)
        if to is None:
            break
        head, _, leaf = to.rpartition(".")
        if head and not _is_class(index, group, head.rsplit(".", 1)[-1], "swift"):
            return to  # `Foundation.Data`: a module's type, no repo class of the leaf name
        if leaf == name:
            break
        name = leaf
    return name


def _swift_self_fields(
    fields: dict[str, dict[str, str]],
    receiver_types: dict[str, str],
    qualifiers: Iterable[str],
    lineage: list[str],
) -> dict[str, str]:
    """#11127: `h` / `self.h` no local declares is the nearest property `h` of the caller's class or its ancestors."""
    out = dict(receiver_types)
    for q in qualifiers:
        name = q.removeprefix("self.")
        if q and q not in out:
            out[q] = next((held[name] for k in lineage if name in (held := fields.get(k, {}))), "")
    return out


# #11127: member names the Swift standard library gives its collections, optionals and results
_SWIFT_LIBRARY_MEMBERS = frozenset(
    {
        *("map", "flatMap", "compactMap", "mapError", "flatMapError", "filter", "reduce", "forEach", "get"),
        *("first", "last", "append", "insert", "remove", "removeAll", "contains", "joined", "sorted", "split"),
        *("min", "max", "index", "count", "enumerated", "reversed", "prefix", "suffix"),
    }
)


def _swift_library_receiver(
    qualifier: str,
    callee: str,
    target: "_Definition",
    held: str,
    index: dict[tuple[str, str], "_Bucket"],
    group: str,
    parents: "_Parents",
    owners: set[str],
    parameter: bool = False,
) -> bool:
    """#11127: True when `qualifier.callee()` is a library object's call that `target` cannot answer.

    A type no repo class is named after (`Result`, `[Tree]`, `JSONEncoder.`) is answered only by what the repo
    adds to it, to a type it conforms to, or to another library type (a superclass or protocol the scan cannot
    see). A receiver with no readable type is refused the standard library's member names only.
    """
    held = held or (qualifier if not parameter and qualifier[:1].isupper() and "." not in qualifier else "")
    if held == "Self":
        return False
    if not held:
        return callee in _SWIFT_LIBRARY_MEMBERS
    if _is_class(index, group, held, "swift"):
        return False
    if target.owner_key in _lineage(held, group, "swift", parents):
        return False
    added = target.owner_key in owners and not _is_class(index, group, str(target.owner_key), "swift")
    return not added or callee in _SWIFT_LIBRARY_MEMBERS


class _GoInterfaces:
    """#11127: the repo's Go interfaces and the method set of every type, by (package dir, type key).

    A Go type implements an interface by having its methods. A call on an interface runs whatever value it holds, so
    it links only when every implementation in the repo runs one and the same method."""

    def __init__(self, parsed_files: list[dict[str, Any]], fields: _ClassFields) -> None:
        # interface key -> (package dir, declared method keys, embedded interface keys)
        self.declared: dict[str, list[tuple[str, set[str], list[str]]]] = {}
        own: dict[tuple[str, str], set[str]] = {}
        for f in parsed_files:
            if str(f.get("lang_id", "")).lower() != "go":
                continue
            dir_ = _dirname(str(f.get("path", "")))
            for cls in f.get("classes", []) or []:
                if cls.get("is_interface"):
                    self.declared.setdefault(_key(str(cls.get("name") or ""), "go"), []).append(
                        (
                            dir_,
                            {_key(m, "go") for m in cls.get("interface_methods") or ()},
                            [_key(e, "go") for e in cls.get("interface_embeds") or ()],
                        )
                    )
            for func in f.get("functions", []) or []:
                leaf, prefix = _leaf(str(func.get("name") or ""))
                owner = func.get("parent_class_name") or prefix
                if leaf and owner and func.get("def_shape") != "signature":
                    own.setdefault((dir_, _key(_leaf(owner)[0], "go")), set()).add(_key(leaf, "go"))
        embedded = {
            (_dirname(path), key): [_key(typ, "go") for name, typ in members.items() if name.startswith("*")]
            for key, (path, members, _) in fields.items()
        }
        homes: dict[str, set[tuple[str, str]]] = {}
        for tid in [*own, *embedded]:
            homes.setdefault(tid[1], set()).add(tid)
        # method key -> type -> the type whose method it runs (its own, else the shallowest embedded one's)
        self.runs: dict[str, dict[tuple[str, str], tuple[str, str]]] = {}
        self.methods: dict[tuple[str, str], set[str]] = {}
        for tid in sorted({*own, *embedded}):
            level, seen = [tid], {tid}
            names = self.methods.setdefault(tid, set())
            while level:
                inner: list[tuple[str, str]] = []
                for at in level:
                    for method in own.get(at, ()):
                        if method not in names:
                            names.add(method)
                            self.runs.setdefault(method, {})[tid] = at
                    for key in embedded.get(at, ()):
                        there = (at[0], key)
                        if there not in own and there not in embedded:
                            if len(homes.get(key, ())) != 1:
                                continue
                            there = next(iter(homes[key]))
                        if there not in seen:
                            seen.add(there)
                            inner.append(there)
                level = inner

    def method_set(self, dir_: str, methods: set[str], embeds: list[str], seen: set[str]) -> set[str]:
        """An interface's methods with those of the repo interfaces it embeds (a library one adds none)."""
        found = set(methods)
        for key in embeds:
            if key not in seen:
                seen.add(key)
                decls = self.declared.get(key, [])
                for d, inner, more in [x for x in decls if x[0] == dir_] or decls:
                    found |= self.method_set(d, inner, more, seen)
        return found

    def definers(self, dirs: set[str], keys: list[str], method: str) -> set[tuple[str, str]]:
        """The types whose `method` a call on the interfaces `keys` of `dirs` may run."""
        found: set[tuple[str, str]] = set()
        for key in keys:
            for dir_, methods, embeds in self.declared.get(key, []):
                if dir_ in dirs and (needed := self.method_set(dir_, methods, embeds, {key})):
                    found |= {at for tid, at in self.runs.get(method, {}).items() if needed <= self.methods[tid]}
        return found


def _go_undeclared(
    caller: "_File", key: str, scope: set[str] | None, bucket: "_Bucket", owned: Callable[[str], "_Definition | None"]
) -> tuple[str, "_Definition | None"] | None:
    """#11127: a method the typed Go type `key` does not declare itself, looked for in the types it embeds,
    shallowest first. On an interface (the type, or an embedded one) the call draws the one method every
    implementation in the repo runs, else nothing: never a same-named method of a type that does not implement it.
    None: neither is in the chain."""
    dirs = {_dirname(p) for p in scope} if scope else {caller.dir}
    go = caller.go_interfaces
    level, seen = [key], {key}
    while level:
        if go is not None and (found := [k for k in level if any(x[0] in dirs for x in go.declared.get(k, ()))]):
            method = _key(_leaf(bucket.defs[0].name)[0], "go") if bucket.defs else ""
            definers = go.definers(dirs, found, method)
            if len(definers) == 1:
                ((dir_, owner_key),) = definers
                defs = [d for d in bucket.by_owner.get(owner_key, ()) if _dirname(d.path) == dir_]
                if defs:
                    return "typed", _nearest_of(defs, caller.parts) or min(defs, key=lambda d: d.path)
            return "none", None
        inner: list[str] = []
        for k in level:
            path, fields, _ = caller.go_fields.get(k, ("", {}, ()))
            if _dirname(path) not in dirs:
                continue
            for name, typ in fields.items():
                embedded = _key(typ, "go")
                if name.startswith("*") and embedded not in seen:
                    seen.add(embedded)
                    inner.append(embedded)
        for k in inner:
            d = owned(k)
            if d is not None:
                return "typed", d
        level = inner
    return None


def _field_walk(
    class_fields: _ClassFields,
    start: list[str] | None,
    hops: list[str],
    index: dict[tuple[str, str], "_Bucket"],
    group: str,
    parents: _Parents,
    imports: dict[str, set[str]],
    lang: str,
    go_aliases: dict[str, dict[str, str]],
    go_packages: dict[str, set[str]],
) -> tuple[list[str], str] | str | None:
    """#11127: (lineage, file) of the class `<start>.<hop>.<hop>` holds, one declared field type at a time.

    A field typed as something no repo class is named after returns that type name: the object is a library's.
    """
    classes, home = start or [], ""
    for hop in hops:
        if lang == "go":
            classes = _go_embedding(class_fields, classes, hop)
        owner = next((c for c in classes if hop in class_fields.get(c, ("", {}, ()))[1]), None)
        if owner is None:
            return None
        owner_path, fields, raw = class_fields[owner]
        ft = fields[hop]
        if lang == "php":
            # `Class|use\Path`: the declaring file's `use` line, which may name a class outside the repo
            ft, _, written = ft.partition("|")
            bucket = index.get((group, _key(ft, lang)))
            if not ft:
                return None
            if bucket is None or (
                written and _php_elsewhere(bucket, written, owner_path, imports.get(owner_path, set()))
            ):
                return f"{ft}|{written}" if written else ft
            php_homes = {d.path for d in bucket.defs if d.kind == "class"}
            if len(php_homes) != 1:
                return None
            classes, home = _lineage(ft, group, lang, parents), php_homes.pop()
            continue
        qualifier, _, leaf = ft.rpartition(".")
        if lang == "go" and qualifier:
            # `pkg.T` is read through the import names of the file that declares the field
            target = go_aliases.get(owner_path, {}).get(qualifier)
            if target is None:
                return None
            if not target or not _is_class(index, group, leaf, lang):
                return ft
            same = index.get((group, _key(leaf, lang)))
            files = go_packages.get(_dirname(target), {target})
            homes = [d.path for d in same.defs if d.kind == "class" and d.path in files] if same else []
            if not homes:
                return None
            classes, home = _lineage(leaf, group, lang, parents), homes[0]
            continue
        if _TYPE_PARAMETER.match(ft) and not _is_class(index, group, ft, lang):
            return None
        if qualifier and lang == "kotlin" and _is_class(index, group, leaf, lang):
            return None  # a fully qualified repo class: which one the walk does not read
        if not _is_class(index, group, ft, lang):
            return None if lang == "rust" and _rust_crate_may_name(ft, raw) else ft
        # a type name several classes share, or one the declaring file cannot see, types nothing
        same = index.get((group, _key(ft, lang)))
        homes = [d.path for d in same.defs if d.kind == "class"] if same else []
        if lang == "go":
            homes = [h for h in homes if _dirname(h) == _dirname(owner_path)]
            if not homes:
                return None
        elif len(set(homes) if lang == "scala" else homes) != 1 or not _field_type_visible(
            homes[0], ft, owner_path, raw, imports.get(owner_path, set()), lang
        ):
            return None
        classes, home = _lineage(ft, group, lang, parents), homes[0]
    return (classes, home) if home else None


def _go_embedding(class_fields: _ClassFields, classes: list[str], hop: str) -> list[str]:
    """#11127: `classes` and then the structs they embed, level by level, until one declares `hop`; an embedded
    struct is read from the embedding struct's own package."""
    seen = list(classes)
    for key in seen:  # grows while walked
        path, fields, _ = class_fields.get(key, ("", {}, ()))
        if hop in fields:
            break
        for name, typ in fields.items():
            inner = _key(typ, "go")
            embedded = name.startswith("*") and inner not in seen and inner in class_fields
            if embedded and _dirname(class_fields[inner][0]) == _dirname(path):
                seen.append(inner)
    return seen


def _php_returns(parsed_files: list[dict[str, Any]]) -> dict[tuple[str, str], str]:
    """#11127: (class key, method key) -> the class the method declares it returns, "" where two differ."""
    found: dict[tuple[str, str], str] = {}
    for f in parsed_files:
        if str(f.get("lang_id", "")).lower() != "php":
            continue
        for unit in f.get("functions", []) or []:
            if owner := str(unit.get("parent_class_name") or ""):
                key = (_key(_leaf(owner)[0], "php"), _key(_leaf(str(unit.get("name") or ""))[0], "php"))
                returned = str(unit.get("return_type") or "")
                found[key] = returned if found.get(key, returned) == returned else ""
    return found


def _php_deferred(
    value: str,
    lineage: list[str],
    class_fields: _ClassFields,
    returns: dict[tuple[str, str], str],
    index: dict[tuple[str, str], "_Bucket"],
    group: str,
    parents: _Parents,
    path: str,
    imported: Iterable[str],
) -> str:
    """#11127: `Class` / `Class|use\\Path` for what one PHP file cannot read, else "". `[]prop` is the element of a
    property an ancestor declares; `Class.make()|use\\Path` is what another class's static `make` returns."""
    if value.startswith("[]"):
        prop = value[2:]
        for key in lineage:
            fields = class_fields.get(key, ("", {}, ()))[1]
            if prop + "[]" in fields:
                return fields[prop + "[]"]
            if prop in fields:
                return ""  # redeclared with no element type
        return ""
    call, _, written = value.partition("|")
    cls, _, method = call.removesuffix("()").partition(".")
    bucket = index.get((group, _key(cls, "php")))
    if not _is_class(index, group, cls, "php") or (
        written and bucket is not None and _php_elsewhere(bucket, written, path, imported)
    ):
        return ""
    for depth, key in enumerate(_lineage(cls, group, "php", parents)):
        returned = returns.get((key, _key(method, "php")))
        if returned is not None:
            if returned == "self":
                return cls if depth == 0 else ""  # inherited: `new self` or `new static` is not told apart
            return returned
    return ""


def _is_class(index: dict[tuple[str, str], "_Bucket"], group: str, name: str, lang: str) -> bool:
    bucket = index.get((group, _key(name, lang)))
    return bucket is not None and any(d.kind == "class" for d in bucket.defs)


def _php_outside_use(
    index: dict[tuple[str, str], "_Bucket"],
    group: str,
    receiver_types: dict[str, str],
    receiver: str,
    caller: "_File",
) -> bool:
    """#11127: the receiver's class is written with a namespace (a `use` line or `\\A\\B`), and no file defining
    that name is this one, one it imports, or one at the namespace's PSR-4 tail (`Lib\\Pump` -> `lib/Pump.php`)."""
    name = str(receiver_types.get(receiver) or "")
    written = str(receiver_types.get(ORIGIN_PREFIX + receiver) or "")
    if not name or not written:
        return False
    bucket = index.get((group, _key(name, "php")))
    return bucket is not None and _php_elsewhere(bucket, written, caller.path, caller.imported)


def _php_elsewhere(bucket: "_Bucket", written: str, path: str, imported: Iterable[str]) -> bool:
    tail = "/" + "/".join(written.split("\\")[-2:]).lower() + ".php"
    return not any(
        d.kind == "class" and (d.path == path or d.path in imported or f"/{d.path}".lower().endswith(tail))
        for d in bucket.defs
    )


def _is_unique_class(index: dict[tuple[str, str], "_Bucket"], group: str, name: str, lang: str) -> bool:
    """True when `name` names exactly one class in the repository (avoids nested same-named
    classes like Kotlin's `AnnotationSpec.Builder` / `FunSpec.Builder` / `TypeSpec.Builder`)."""
    bucket = index.get((group, _key(name, lang)))
    return bucket is not None and sum(1 for d in bucket.defs if d.kind == "class") == 1


# #3641: Ruby and Crystal write a construction as a message to the class (`Const.new`), recorded as the
# callee `new` with the constant as its qualifier. An unscoped core class name is left alone: a repo
# class of that name is a reopening or nested in a module (class records carry no module path).
_NEW_MESSAGE_LANGS = frozenset({"ruby", "crystal"})
_CORE_CLASS_NAMES = frozenset(
    {
        "Array",
        "BasicObject",
        "Class",
        "Data",
        "Date",
        "DateTime",
        "Dir",
        "Enumerator",
        "Exception",
        "File",
        "Hash",
        "IO",
        "Logger",
        "Module",
        "Mutex",
        "Object",
        "OpenStruct",
        "Pathname",
        "Proc",
        "Queue",
        "Random",
        "Range",
        "Regexp",
        "Set",
        "StandardError",
        "String",
        "StringIO",
        "Struct",
        "Tempfile",
        "Thread",
        "Time",
    }
)


def _constructed_class(
    index: dict[tuple[str, str], "_Bucket"], group: str, chain: str, lang: str, owner: str | None = None
) -> str | None:
    """The leaf class `chain.new` constructs, or None when the scan cannot say it is a repository class.

    Every segment must be a constant naming a repository class or module (`Net::HTTP.new` is not a repo
    `HTTP`), and a scoped name's namespaces must be declared in the leaf's file. A class with its own
    `new` keeps the call. A repeated segment (`Cask::Cask`), same-named classes in one file, or a scoped
    leaf declared in several files cannot be told apart. Only a class-level `new` is the class's own (#10123).

    #10123: `self.class` (also what the detector records for a bare `new` in a `def self.x`) is the unit's own class,
    `owner`: it is read as that class's name, so a module (no class there) or an unowned unit draws nothing.
    """
    if chain == "self.class":
        if not owner:
            return None
        chain = _leaf(owner)[0]
    segments = chain.split(".")
    if len(set(segments)) != len(segments) or not all(
        s[:1].isupper() and _is_class(index, group, s, lang) for s in segments
    ):
        return None
    leaf = segments[-1]
    if len(segments) == 1 and leaf in _CORE_CLASS_NAMES:
        return None
    if (group, "@module::" + leaf) in index:  # #10123: a module of that name is no class (`Util.new` is an error)
        return None
    defs = index[(group, _key(leaf, lang))].defs
    paths = {d.path for d in defs}
    if any(d.kind != "class" for d in defs) or len(paths) != len(defs) or (len(segments) > 1 and len(paths) > 1):
        return None
    if any(paths.isdisjoint(d.path for d in index[(group, _key(s, lang))].defs) for s in segments[:-1]):
        return None
    news = index.get((group, _key("new", lang)))
    own_new = SINGLETON_NEW_SHAPE + leaf
    if news is not None and any(d.shape == own_new for d in news.defs):
        return None
    return leaf


def _path_class(index: dict[tuple[str, str], "_Bucket"], group: str, chain: str, lang: str) -> str | None:
    """#10123: the full module path `A::B.new` names, for the same-named classes the leaf cannot tell apart.

    The chain must be exactly one class's own path, with no longer path ending in it (Ruby would try the caller's
    namespace first). A file with two classes of the leaf is refused (methods are owned by leaf), as is a class
    with a `new` of its own.
    """
    segments = chain.split(".")
    if len(segments) < 2 or not all(s[:1].isupper() for s in segments):
        return None
    path, leaf = "::".join(segments), segments[-1]
    bucket = index.get((group, "::" + leaf))
    defs = bucket.defs if bucket else []
    found = [d for d in defs if d.name == path or d.name.endswith("::" + path)]
    if any((group, "@module|" + d.name) in index for d in found):
        return None  # #10123: a module is no class
    if not found or any(d.name != path for d in found) or not _one_file_class(index, group, found, defs, lang):
        return None
    return path


def _one_file_class(
    index: dict[tuple[str, str], "_Bucket"], group: str, found: list[_Definition], defs: list[_Definition], lang: str
) -> bool:
    """#10123: True when `found` (one class path, in one file or reopened in several) is the only class of its leaf
    (`defs`) in each of its files and has no `new` of its own."""
    mine = {d.path for d in found}
    if any(sum(d.path == p for d in defs) != 1 for p in mine):
        return False
    news = index.get((group, _key("new", lang)))
    elsewhere = {d.path for d in defs} - mine
    own_new = SINGLETON_NEW_SHAPE + _leaf(found[0].name)[0]
    return news is None or not any(d.shape == own_new and d.path not in elsewhere for d in news.defs)


class _Cref(NamedTuple):
    """#10123: where a unit is written, as constant lookup sees it."""

    scopes: list[str] | None  # enclosing module paths, innermost first; None when the file cannot say
    ancestors: list[str]  # the innermost scope's mixins and superclasses, in lookup order
    shared_name: bool  # another class has the innermost scope's name, so `ancestors` may be that one's
    lang: str


def _cref(
    index: dict[tuple[str, str], "_Bucket"],
    parents: _Parents,
    group: str,
    lang: str,
    classes: list[dict[str, Any]],
    func: dict[str, Any],
) -> _Cref:
    """#10123: the `_Cref` of `func`. `@scope` is the detector's fact for a `class << self` unit: the class it opens.
    Its superclass's constants are not searched there (Ruby walks the singleton class's ancestors instead)."""
    host = str((func.get("calls_out_receiver_types") or {}).get("@scope") or "")
    scopes = _lexical_scopes(classes, func.get("parent_class_name"), lang, host)
    if host or not scopes:
        return _Cref(scopes, [], False, lang)
    written = next((str(c["name"]) for c in classes if (c.get("qualified_name") or c.get("name")) == scopes[0]), "")
    found: dict[str, None] = {}
    for base in parents.get((group, _key(written, lang)), {}):
        found.update(dict.fromkeys(_lineage(base, group, lang, parents)))
    return _Cref(scopes, list(found), bool(_same_leaf_classes(index, group, _leaf(scopes[0])[0])), lang)


def _lexical_scopes(classes: list[dict[str, Any]], owner: str | None, lang: str, host: str = "") -> list[str] | None:
    """#10123: the module paths constant lookup searches from a unit owned by `owner`, innermost first.

    Ruby searches the nesting as written (`class A::B` does not open `A`); Crystal searches every namespace of the
    path. `host` replaces `owner` (a `class << self` unit). Empty at top level; None when the file has two different
    classes of the owner's name.
    """
    written: dict[str, str] = {}  # full path -> the name as written
    mine: set[str] = set()
    for cls in classes:
        name = str(cls.get("name") or "")
        full = str(cls.get("qualified_name") or name)
        written[full] = name
        if name == owner:
            mine.add(full)
    if host:
        mine = {host}
    if len(mine) != 1:
        return None if owner else []
    full = mine.pop()
    if lang == "crystal":
        parts = full.split("::")
        return ["::".join(parts[:n]) for n in range(len(parts), 0, -1)]
    scopes: list[str] = []
    while full in written and len(scopes) < 16:
        scopes.append(full)
        full = full[: -len(written[full]) - 2] if full != written[full] else ""
    return scopes


def _lexical_class(index: dict[tuple[str, str], "_Bucket"], group: str, chain: str, cref: _Cref) -> str | None:
    """#10123: the class `chain.new` names from `cref`, when two or more module paths end in its leaf.

    Returns the index key of the class `_scope_path` finds (`^::Name` for a top-level one), `""` when that class cannot
    be pinned (reopened, two of the leaf in its file, its own `new`, no such member), so no other same-named class is
    picked, and None when the lookup finds none (the other rules decide).
    """
    segments = chain.split(".")
    if cref.scopes is None or not all(s[:1].isupper() for s in segments):
        return None
    defs = _looked_up_classes(index, group, segments[-1])
    path = _scope_path(index, group, segments, defs, cref) if defs else None
    if not path:
        return path
    found = [d for d in defs if d.name == path]
    if any((group, "@module|" + d.name) in index for d in found):
        return ""  # #10123: the name the scope reaches is a module, which `.new` cannot construct
    if not found or not _one_file_class(index, group, found, defs, cref.lang):
        return ""
    return path if "::" in path else "^::" + path


def _looked_up_classes(index: dict[tuple[str, str], "_Bucket"], group: str, leaf: str) -> list[_Definition]:
    """#10123: the classes a constant lookup for `leaf` chooses between: `_same_leaf_classes`, and for a core class
    name also a single nested class (`Foo::Hash`), which the caller's scope reaches before the core class. A
    top-level one stays the core class (`_scope_path` refuses it)."""
    bucket = index.get((group, "::" + leaf))
    if bucket and leaf in _CORE_CLASS_NAMES and any("::" in d.name for d in bucket.defs):
        return bucket.defs
    return _same_leaf_classes(index, group, leaf)


def _same_leaf_classes(index: dict[tuple[str, str], "_Bucket"], group: str, leaf: str) -> list[_Definition]:
    """#10123: the classes named `leaf`, only when they have two or more module paths between them."""
    bucket = index.get((group, "::" + leaf))
    return bucket.defs if bucket and len({d.name for d in bucket.defs}) > 1 else []


def _scope_path(
    index: dict[tuple[str, str], "_Bucket"], group: str, segments: list[str], defs: list[_Definition], cref: _Cref
) -> str | None:
    """#10123: the full path `segments` names from `cref`: the enclosing scopes innermost first, the innermost scope's
    ancestors (Ruby: after every scope; Crystal: before the outer ones), then a top-level class.

    `""` when the name cannot be told apart (a scope declares the first segment but not the whole name, or the
    ancestor that declares it is not certain), None when nothing declares it.
    """
    if cref.scopes is None:
        return None
    head = index.get((group, "::" + segments[0]))
    inner = 1 if cref.lang == "crystal" else len(cref.scopes)
    for scopes, ancestors in ((cref.scopes[:inner], cref.ancestors), (cref.scopes[inner:], [])):
        for scope in scopes:
            path = "::".join([scope, *segments])
            if any(d.name == path for d in defs):
                return path
            if len(segments) > 1 and head and any(d.name == f"{scope}::{segments[0]}" for d in head.defs):
                return ""
        for base in ancestors:
            tail = "::".join([base, *segments])
            found = {d.name for d in defs if d.name == tail or d.name.endswith("::" + tail)}
            if found:
                return found.pop() if len(found) == 1 and not cref.shared_name else ""
    top = segments[0]
    if len(segments) == 1 and top not in _CORE_CLASS_NAMES and any(d.name == top for d in defs):
        return top
    return None


def _inherited_hits(
    index: dict[tuple[str, str], "_Bucket"],
    group: str,
    bucket: "_Bucket",
    caller: "_File",
    defs: list[_Definition],
    path: str,
    parents: _Parents,
) -> list[_Definition]:
    """#10123: the method of the nearest ancestor of class `path` that defines it, for a class that does not.

    Only the bases `path` itself declares are followed (mixins in lookup order, then the superclass). An ancestor
    whose leaf names classes in two paths, or two classes in one file, cannot be told apart: it ends the search.
    """
    lang = caller.lang
    found: dict[str, None] = {}
    for d in defs:
        if d.name == path:
            for base in parents.get((group, f"@{d.path}|{path}"), {}):
                found.update(dict.fromkeys(_lineage(base, group, lang, parents)))
    for anc in found:
        classes = (index.get((group, "::" + _leaf(anc)[0])) or _Bucket()).defs
        if len({d.name for d in classes}) > 1 or len({d.path for d in classes}) != len(classes):
            return []
        hits = bucket.by_owner.get(anc, [])
        if hits:
            return list(hits)
    return []


def _scoped_member(
    index: dict[tuple[str, str], "_Bucket"],
    group: str,
    bucket: "_Bucket | None",
    caller: "_File",
    receiver: str,
    cref: _Cref | None,
    parents: _Parents,
) -> tuple[bool, _Definition | None] | None:
    """#10123: the method a message reaches when its receiver's leaf names classes in two or more modules.

    `receiver` is a constant as written (`Widget`, `Alpha.Widget`, `::Widget`), the constructor chain of a local, or
    either followed by `.new`. It is looked up as `Const.new` is. None: this rule has nothing to say. (True, d): the
    method of that class, in any file that reopens it. (False, None): another same-named class defines the method and
    the named one does not, or the two cannot be told apart, so no edge.
    """
    chain = receiver.removeprefix("::")
    rooted, built = chain != receiver, chain.endswith(".new")
    segments = chain.removesuffix(".new").split(".")
    if bucket is None or cref is None or not all(s[:1].isupper() for s in segments):
        return None
    leaf = segments[-1]
    defs = _looked_up_classes(index, group, leaf)
    mine = bucket.by_owner.get(_key(leaf, caller.lang))
    if not defs:
        return None
    path = None if rooted else _scope_path(index, group, segments, defs, cref)
    if not mine and path:
        # no class of the leaf defines it: an ancestor of the one named may
        hits = _inherited_hits(index, group, bucket, caller, defs, path, parents)
        if not hits:
            return None
        here = [d for d in hits if d.path == caller.path]
        return True, here[0] if here else _nearest_of(hits, caller.parts) or min(hits, key=lambda d: d.path)
    if not mine:
        return None
    if path == "":
        return False, None
    if path is None and len(segments) == 1 and leaf in _CORE_CLASS_NAMES and all("::" in d.name for d in defs):
        return False, None  # the scope declares no `Foo::Hash`: an unscoped core name is the core class
    if path is None:
        # no scope declares it: the written path itself, unless a longer one also ends in it
        written = "::".join(segments)
        ends = {d.name for d in defs if d.name == written or d.name.endswith("::" + written)}
        if written not in ends or not (rooted or (len(segments) > 1 and len(ends) == 1)):
            return None
        path = written
    files = {d.path for d in defs if d.name == path}
    if files & {d.path for d in defs if d.name != path}:
        return False, None  # two of the leaf in one file: methods are owned by leaf
    news = index.get((group, _key("new", caller.lang)))
    if built and news and any(d.shape == SINGLETON_NEW_SHAPE + leaf and d.path in files for d in news.defs):
        return None  # its own `new` may return anything
    hits = [d for d in mine if d.path in files]
    if not hits:
        hits = _inherited_hits(index, group, bucket, caller, defs, path, parents)
    if not hits:
        return False, None
    here = [d for d in hits if d.path == caller.path]
    return True, here[0] if here else _nearest_of(hits, caller.parts) or min(hits, key=lambda d: d.path)


def _reopened_class(
    index: dict[tuple[str, str], "_Bucket"], group: str, bucket: "_Bucket | None", caller: "_File"
) -> tuple[bool, _Definition | None] | None:
    """#10123: the class a constructed module path names when `_lexical_class` or `_path_class` found it in several
    files (a reopened class). None: `bucket` is not that. (True, d): the file whose `initialize` runs, else the file
    nearest the caller. (False, None): two files define `initialize`, and which one wins is load order.
    """
    defs = bucket.defs if bucket else []
    if len(defs) < 2 or any(d.kind != "class" or d.name != defs[0].name for d in defs):
        return None
    if len({d.path for d in defs}) != len(defs):
        return None
    news = index.get((group, _key("initialize", caller.lang)))
    owned = news.by_owner.get(_key(_leaf(defs[0].name)[0], caller.lang), []) if news else []
    inits = [d for d in defs if any(o.path == d.path for o in owned)]
    if len(inits) > 1:
        return False, None
    if inits:
        return True, inits[0]
    here = [d for d in defs if d.path == caller.path]
    return True, here[0] if here else _nearest_of(defs, caller.parts) or min(defs, key=lambda d: d.path)


def _is_library_constant(index: dict[tuple[str, str], "_Bucket"], group: str, chain: str, lang: str) -> bool:
    """#10123: True when `chain` is a constant path (`Hash`, `::Net::HTTP`) whose leaf no repository class or module
    carries, so `chain.new` is a library class's constructor and no repository `new`."""
    segments = chain.removeprefix("::").split(".")
    if not all(s[:1].isupper() and s.isidentifier() for s in segments):
        return False
    leaf = segments[-1]
    return not _is_class(index, group, leaf, lang) and (group, "@module::" + leaf) not in index


def _expand_new_calls(
    calls: list[str],
    quals: dict[str, list[str]],
    index: dict[tuple[str, str], "_Bucket"],
    group: str,
    lang: str,
    owner: str | None,
    cref: _Cref,
) -> tuple[list[str], dict[str, list[str]]]:
    """#3641: one call per class a unit constructs with `Const.new`, in place of the `new` it covers.

    Returns new lists (the unit's recorded calls are left as extracted). `new` stays for any receiver
    that is not a known repository class (a variable, a library class, a bare `new`).

    #10123: constant lookup from where the caller is written (`cref`) comes first. A rooted `::Foo` skips
    that search, and its `::` is dropped here: no later rule reads it.
    """
    chains = quals.get("new") or []
    if not chains:
        return calls, quals
    built: dict[str, str | None] = {}
    for q in filter(None, chains):
        chain = q.removeprefix("::")
        hit = _lexical_class(index, group, chain, cref) if chain == q else None
        if hit is None:
            hit = _constructed_class(index, group, chain, lang, owner) or _path_class(index, group, chain, lang)
        built[q] = hit
    classes = list(dict.fromkeys(c for c in built.values() if c))
    if "new" in calls and not classes and all(_is_library_constant(index, group, q, lang) for q in chains):
        # #10123: `Hash.new`, `Net::HTTP.new`: a constant no repository class or module carries is a library class
        return [c for c in calls if c != "new"], {k: v for k, v in quals.items() if k != "new"}
    if "new" not in calls or not classes:
        return calls, {**quals, "new": list(dict.fromkeys(q.removeprefix("::") for q in chains))}
    rest = list(dict.fromkeys(q.removeprefix("::") for q in chains if not built.get(q)))
    out = [c for c in calls if c != "new" or rest]
    out += [c for c in classes if c not in out]
    new_quals = {**quals, "new": rest}
    for c in classes:
        new_quals.setdefault(c, [""])
    return out, new_quals


def _self_member(
    index: dict[tuple[str, str], "_Bucket"],
    group: str,
    bucket: "_Bucket | None",
    caller: "_File",
    cref: _Cref | None,
    lineage: list[str],
) -> tuple[bool, _Definition | None] | None:
    """#10123: the method a message to the caller's own object (`m()`, `self.m`, `self.class.m`) reaches when the
    caller's class leaf names classes in two or more modules (the leaf alone would take the nearest file's class).

    The caller's class is `cref.scopes[0]`: its own method is in a file that declares that path (it may be reopened).
    A method it lacks is looked up in its ancestors, unless the class name is shared or an ancestor's leaf names
    two paths (the bases cannot be told apart). None: this rule has nothing to say. (True, d): the method. (False,
    None): no edge, the class named is not certain or does not define it.
    """
    if bucket is None or cref is None or not lineage:
        return None
    if not cref.scopes or not _same_leaf_classes(index, group, _leaf(cref.scopes[0])[0]):
        # the caller's own class leaf is unique: only an ancestor of a shared leaf can be taken for the wrong class
        if bucket.by_owner.get(lineage[0]):
            return None
        for anc in lineage[1:]:
            hits = bucket.by_owner.get(anc)
            if not hits:
                continue
            shared = _same_leaf_classes(index, group, _leaf(anc)[0])
            # a shared leaf on which only one module path defines the method is still told apart
            hit_paths = {h.path for h in hits}
            return (False, None) if shared and len({d.name for d in shared if d.path in hit_paths}) != 1 else None
        return None
    path = cref.scopes[0]
    leaf = _leaf(path)[0]
    defs = _same_leaf_classes(index, group, leaf)
    mine = bucket.by_owner.get(_key(leaf, caller.lang)) or []
    files = {d.path for d in defs if d.name == path}
    if not files or files & {d.path for d in defs if d.name != path}:
        return (False, None) if mine else None  # two of the leaf in one file: methods are owned by leaf
    # a `class << self` method is owned by the singleton, in a file that declares the path
    hits = [d for d in [*mine, *bucket.by_owner.get(_key("<< self", caller.lang), ())] if d.path in files]
    if not hits:
        for anc in lineage[1:]:
            hits = list(bucket.by_owner.get(anc, ()))
            if hits:
                if cref.shared_name or _same_leaf_classes(index, group, _leaf(anc)[0]):
                    return False, None  # the bases cannot be told apart
                break
    if not hits:
        return (False, None) if mine else None
    here = [d for d in hits if d.path == caller.path]
    return True, here[0] if here else _nearest_of(hits, caller.parts) or min(hits, key=lambda d: d.path)


def _lineage(owner: str | None, group: str, lang: str, parents: _Parents) -> list[str]:
    """The caller's class followed by its ancestors, nearest first (bounded)."""
    if not owner:
        return []
    out = [_key(_leaf(owner)[0], lang)]
    if lang in ("ruby", "crystal", "swift", "perl"):
        # #11127: Perl's default method order is depth first, left to right
        # #3641, #10123 (Crystal looks up the same way): Ruby's order, depth first as recorded (mixins in lookup order, then the superclass): a mixin's own
        # mixins come before the superclass
        # #10707: Swift writes the superclass first, and its whole chain answers before a protocol's extension
        stack = list(reversed(parents.get((group, out[0]), {})))
        while stack and len(out) < 16:
            c = stack.pop()
            if c not in out:
                out.append(c)
                stack.extend(reversed(parents.get((group, c), {})))
        return out
    frontier = [out[0]]
    while frontier and len(out) < 16:
        nxt = []
        for c in frontier:
            # #10707: dart records its parents in lookup order (mixins last first, then the superclass)
            held = parents.get((group, c), {})
            for p in held if lang == "dart" else sorted(held):
                if p not in out:
                    out.append(p)
                    nxt.append(p)
        frontier = nxt
    return out


def _nearest_of(defs: list[_Definition], src_parts: tuple[str, ...]) -> _Definition | None:
    """The nearest of definitions in DISTINCT files, or None on an exact tie."""
    if len(defs) == 1:
        return defs[0]
    best: _Definition | None = None
    best_rank = second_rank = (1, 0)
    for d in defs:
        r = _rank(src_parts, d)
        if best is None or r < best_rank:
            best, second_rank, best_rank = d, best_rank, r
        elif r < second_rank:
            second_rank = r
    return None if second_rank == best_rank else best


def _alias_scope(
    target: str, imports: dict[str, set[str]], star_exports: dict[str, set[str]] | None = None
) -> set[str]:
    """#3788: the files a namespace alias bound to `target` can reach: the module itself, and
    what a barrel module (`index.ts`) re-exports, `_BARREL_HOPS` deep (see `_with_reexports`)."""
    seen = {target}
    frontier = [target] if posixpath.basename(target) in _BARREL_BASENAMES else []
    for _ in range(_BARREL_HOPS + 1):
        nxt = []
        for barrel in frontier:
            for d in imports.get(barrel, ()):
                if d not in seen:
                    seen.add(d)
                    if posixpath.basename(d) in _BARREL_BASENAMES:
                        nxt.append(d)
        frontier = nxt
    return seen | _star_closure(seen, star_exports)


class _File:
    """What one calling file brings to every lookup made from it."""

    __slots__ = (
        "ada_units",
        "aliases",
        "call_arities",
        "class_files",
        "depth",
        "dir",
        "go_fields",
        "go_interfaces",
        "imported",
        "imported_dirs",
        "imported_stems",
        "includes",
        "java_imports",
        "js_exports",
        "js_imports",
        "js_stars",
        "lang",
        "parts",
        "path",
        "pkg",
        "prepends",
        "rust",
        "rust_impls",
        "shadowed",
        "singleton",
        "super_lineage",
        "super_stems",
        "this_object",
    )

    def __init__(
        self,
        path: str,
        lang: str,
        imported: set[str],
        aliases: dict[str, set[str]] | None = None,
        depth: dict[str, int] | None = None,
        includes: set[str] | None = None,
    ) -> None:
        self.path = path
        self.super_stems: dict[str, set[str]] = {}
        # #10707 (Swift): what `super.` reaches, the superclass's lineage without the protocols; None: every parent
        self.super_lineage: list[str] | None = None
        # #3641 (CALL-PY-048): receiver heads the unit being resolved binds as variables (`def f(h): h.g()`)
        self.shadowed: frozenset[str] = frozenset()
        # #10124: the object the unit being resolved is a non-arrow member of: what its `this` is
        self.this_object: str | None = None
        self.prepends: list[str] = []  # #10123: the unit's class's prepended modules, nearest first
        self.singleton = False  # #10123: the unit is a Ruby/Crystal class-level method
        # #8161 (X4): C/C++ -- how many include hops away each visible file is (a header's paired source counts
        # one past its header), and the files the caller's translation unit actually includes (its closure)
        self.depth = depth
        self.includes = includes
        # #8161 (R4): the crate's module tree, for a Rust caller
        self.rust: _RustTree | None = None
        # #11127: type key -> the traits it implements, `*` the blanket impls (shared, repo-wide)
        self.rust_impls: dict[str, set[str]] = {}
        # #8161 (X3): class name key -> the files defining a class of that name (shared, repo-wide)
        self.class_files: dict[str, set[str]] = {}
        # #3788: a namespace alias (`import * as ns from "x"`) -> the files `ns.f()` may reach
        # #11127 (JS/TS): a name this file imports -> its `(exported name, module)`, `*` the whole module; and the
        # repo's export tables (`path -> exported -> (name, module)`, "" this file, None outside) and `export *`
        self.js_imports: dict[str, list[tuple[str, str]]] = {}
        self.js_exports: _JsExports = {}
        self.js_stars: dict[str, set[str]] = {}
        self.aliases = aliases or {}
        self.lang = lang
        self.dir = _dirname(path)
        self.parts = _parts(self.dir)
        self.pkg = _package_dir(self.dir, lang)
        self.imported = imported
        self.imported_stems = {_stem(p) for p in imported}
        self.imported_dirs = {posixpath.basename(_dirname(p)) for p in imported}
        self.java_imports: tuple[str, ...] = ()
        self.ada_units: AdaUnits | None = None  # #10713: the library units, with `includes` the files this one sees
        # #11127 (Go): the repo's struct field maps and its interfaces (shared, repo-wide)
        self.go_fields: _ClassFields = {}
        self.go_interfaces: _GoInterfaces | None = None
        # the current function's argument counts per callee (the detector's `calls_out_arities`)
        self.call_arities: dict[str, list[int]] = {}


_Cache = dict[tuple[str, str, int], _Definition | None]

# #10711: JDK classes whose statics hand back what the caller put in (generics), so the result can be a repo object
_JAVA_PASS_THROUGH_HOSTS = frozenset(
    {
        "AccessController",
        "Arrays",
        "Class",
        "Collections",
        "CompletableFuture",
        "Executors",
        "List",
        "Map",
        "MethodHandles",
        "Objects",
        "Optional",
        "ServiceLoader",
        "Set",
        "Stream",
        "ThreadLocal",
    }
)


# #11127: final java.lang classes, visible without an import, whose statics and instances hand back no repo object
_JAVA_LANG_HOSTS = frozenset(
    {
        "Boolean",
        "Byte",
        "Character",
        "Double",
        "Float",
        "Integer",
        "Long",
        "Math",
        "Short",
        "String",
        "StringBuffer",
        "StringBuilder",
        "System",
    }
)


def _java_jdk_import(name: str, java_imports: tuple[str, ...]) -> bool:
    """Whether a single-type import binds `name` to a JDK class (it shadows the package's and any wildcard's)."""
    return any(i.startswith(("java.", "javax.")) and i.rsplit(".", 1)[-1] == name for i in java_imports)


def _java_jdk_chain(chain: str, java_imports: tuple[str, ...]) -> bool:
    """#10711: a receiver chain `java.util.TimeZone.getDefault()` (or `TimeZone.getDefault()` under
    `import java.util.TimeZone;`) rooted at a JDK class that cannot hand back a repo object."""
    segments = chain.split("(", 1)[0].split(".")
    if segments[0] in ("java", "javax"):
        host = next((x for x in segments if x[:1].isupper()), "")
    else:
        host = segments[0]
        if host not in _JAVA_LANG_HOSTS and not _java_jdk_import(host, java_imports):
            return False
    return bool(host) and host not in _JAVA_PASS_THROUGH_HOSTS


def _java_static_member(bucket: _Bucket, caller: _File) -> _Definition | None:
    """#10713: the method a bare Java call reaches through `import static a.b.C.member;` (which shadows) or, failing
    that, `import static a.b.C.*;`: the member of class `C` in the file `a/b/C.java`. The capture drops `static`,
    but no other import makes a bare call reach a method. A same-named member in the caller's own file (an
    enclosing class's) shadows the import."""
    if any(d.path == caller.path for d in bucket.defs):
        return None
    name = _leaf(bucket.defs[0].name)[0]
    for member in (name, "*"):
        hits: list[_Definition] = []
        for imported in caller.java_imports:
            cls, _, leaf = imported.rpartition(".")
            if leaf != member or not cls:
                continue
            owner = _key(cls.rsplit(".", 1)[-1], "java")
            suffix = "/" + cls.replace(".", "/") + ".java"
            hits.extend(d for d in bucket.defs if d.owner_key == owner and ("/" + d.path).endswith(suffix))
        if hits:
            return min(hits, key=lambda d: (d.path, d.line)) if len({d.path for d in hits}) == 1 else None
    return None


def _java_jdk_static_host(qualifier: str, typed: dict[str, list[str]] | None) -> bool:
    """#10712: a Java qualifier that names a JDK class: a fully qualified `java.` / `javax.` path, or a capitalised
    type name (not an ALL_CAPS constant, not a typed local). The caller has already found no repo class of that
    name, so a static call through it is the JDK's and no repo method of the same name answers it."""
    if typed and qualifier in typed:
        return False
    if qualifier.startswith(("java.", "javax.")):
        return True
    return "." not in qualifier and qualifier[:1].isupper() and not (len(qualifier) > 1 and qualifier.isupper())


def _nearest(cset: _Set, caller: _File, cache: _Cache) -> _Definition | None:
    """Nearest file in the whole set; depends only on the caller's directory."""
    ck = ("dir", caller.dir, id(cset))
    if ck not in cache:
        cache[ck] = cset.nearest(caller.parts)
    return cache[ck]


def _nearest_imported(cset: _Set, caller: _File, cache: _Cache) -> _Definition | None:
    """Nearest file among those the caller imports; depends on the caller's file.
    A tie among imported files still picks one (first path): both are visible."""
    ck = ("imp", caller.path, id(cset))
    if ck not in cache:
        if len(caller.imported) < cset.n_paths:
            hits = [cset.by_path[p] for p in caller.imported if p in cset.by_path]
        else:
            hits = [d for p, d in cset.by_path.items() if p in caller.imported]
        if hits and caller.depth:
            # #8161 (X4): the nearest include hop first (a direct include over one its includes reach)
            best = min(caller.depth.get(d.path, 1 << 20) for d in hits)
            hits = [d for d in hits if caller.depth.get(d.path, 1 << 20) == best]
        cache[ck] = (_nearest_of(hits, caller.parts) or min(hits, key=lambda d: d.path)) if hits else None
    return cache[ck]


def _imported_definers(bucket: _Bucket | None, caller: _File) -> int:
    """How many of the files the caller sees define a function by the bucket's name."""
    if bucket is None:
        return 0
    return len({d.path for d in bucket.all.defs if d.kind == "function" and d.path in caller.imported})


def _nearest_local(cset: _Set, caller: _File, cache: _Cache) -> _Definition | None:
    """Nearest file in the caller's own directory (a package)."""
    ck = ("loc", caller.pkg, id(cset))
    if ck not in cache:
        local = cset.by_dir.get(caller.pkg)
        cache[ck] = (_nearest_of(local, caller.parts) or min(local, key=lambda d: d.path)) if local else None
    return cache[ck]


def _visible_receiver(cset: _Set, caller: _File, cache: _Cache) -> tuple[str, _Definition | None]:
    """An untyped receiver (`x.save()`): confident only when exactly ONE visible
    class defines the method -- in the caller's own file, else among the files
    it imports, else (package-scoped languages only) in its own directory. Several classes at the first level
    that has any (cython's Nodes.py defines `generate_execution_code` on ~40
    node classes; `self.body.generate_execution_code()` could be any of them)
    is the ambiguous `receiver` step, with the nearest as its guess (#3332)."""

    def classes(paths) -> int:
        return len({(p, o) for p in paths for o in cset.owners.get(p, ())})

    own = cset.by_path.get(caller.path)
    if own is not None:
        return ("file", own) if classes([caller.path]) == 1 else ("receiver", own)
    if caller.imported:
        hit = _nearest_imported(cset, caller, cache)
        if hit is not None:
            visible = [p for p in caller.imported if p in cset.owners]
            return ("import", hit) if classes(visible) == 1 else ("receiver", hit)
    hit = _nearest_local(cset, caller, cache) if caller.lang in _PACKAGE_DIR_LANGS else None
    if hit is not None:
        local = [d.path for d in cset.by_dir.get(caller.pkg, [])]
        return ("import", hit) if classes(local) == 1 else ("receiver", hit)
    return "receiver", _nearest(cset, caller, cache)


def _other_visible_class(cset: _Set, caller: _File) -> bool:
    """Whether a file the caller sees, other than its own, defines the name on a class."""
    if any(p in cset.owners for p in caller.imported if p != caller.path):
        return True
    if caller.lang in _PACKAGE_DIR_LANGS:
        return any(d.path != caller.path for d in cset.by_dir.get(caller.pkg, []))
    return False


# #8161 (C5): languages where the nearest-path pick among several definitions is confident. In C it almost
# always means "the variant in my own platform directory" (aix.c calling `uv_mutex_lock` links unix/thread.c,
# not win/thread.c): 363 of 363 judged picks agreed with libclang over 5 repos, 0 wrong. Elsewhere it stays the
# ambiguous `nearest` guess.
_PROXIMATE_CONFIDENT_LANGS = frozenset({"c"})


def _ladder(cset: _Set, caller: _File, visible_only: bool, cache: _Cache) -> tuple[str, _Definition | None]:
    """Steps file -> import -> unique -> nearest -> tie over an already-filtered set.

    `visible_only` is the unknown-receiver case: the method's defining file must
    be one the caller can see (its own, one it imports, or its own directory --
    a Java package or a Go package is a directory), or the best a name can do
    is the `receiver` guess.
    """
    if not cset.n_paths:
        return "none", None
    if visible_only:
        return _visible_receiver(cset, caller, cache)
    own = cset.by_path.get(caller.path)
    if own is not None:
        # a C file defining one name twice does it under `#if` / `#else`; which body a build links is the
        # preprocessor's call (libuv thread.c keeps the real one first, uv-common.c the fallback last), so a
        # name with no way to pick is a tie, not a confident edge
        if caller.lang in VARIANT_LANGS and caller.path in cset.dup_paths:
            return "tie", None
        return "file", own
    if caller.imported:
        hit = _nearest_imported(cset, caller, cache)
        if hit is not None:
            return "import", hit
    if cset.n_paths == 1:
        return "unique", cset.defs[0]
    near = _nearest(cset, caller, cache)
    if near is not None and caller.lang in _PROXIMATE_CONFIDENT_LANGS:
        return "proximate", near
    return ("nearest", near) if near is not None else ("tie", None)


# #11127: the alias-key prefix of a Swift `extension X: P` (network_risk_sensor.SWIFT_CONFORMANCE_PREFIX)
_SWIFT_CONFORMANCE_PREFIX = "extension conforms "
_SWIFT_TYPE_PREFIX = "swift type "  # network_risk_sensor.SWIFT_TYPE_PREFIX
_RUST_IMPL_PREFIX = "impl trait "  # network_risk_sensor.RUST_IMPL_PREFIX
# #8161 (G3): the alias-key prefix of a Go dot import (network_risk_sensor.GO_DOT_IMPORT_PREFIX)
_GO_DOT_IMPORT_PREFIX = ". "
# #10124: the alias-key prefix of a JS/TS name imported from a package outside the repo
# (network_risk_sensor.JS_IMPORT_NAME_PREFIX)
_JS_IMPORT_NAME_PREFIX = "import name "
# (network_risk_sensor.JS_IMPORT_OBJECT_PREFIX / JS_EXPORT_FROM_PREFIX / JS_EXPORT_LOCAL_PREFIX)
_JS_IMPORT_OBJECT_PREFIX = "import object "
_JS_EXPORT_FROM_PREFIX = "export from "
_JS_EXPORT_LOCAL_PREFIX = "export local "
# (network_risk_sensor.PERL_IMPORT_PREFIX / PERL_DEFAULT_IMPORT_PREFIX / PERL_EXPORT_PREFIX)
_PERL_IMPORT_PREFIX = "perl import "
_PERL_DEFAULT_IMPORT_PREFIX = "perl default "
_PERL_EXPORT_PREFIX = "perl export "
_JsExports = dict[str, dict[str, tuple[str, str | None]]]
# #11127: the receiver `require("./x").f()` is written on, as its expression chain spells it
_JS_INLINE_REQUIRE = "require()"
# #11127: the members of a promise, which most untyped call results are (`load().then(..)`)
_JS_PROMISE_MEMBERS = frozenset({"then", "catch", "finally"})


def _js_export_tables(parsed_files: list[dict[str, Any]], aliases: dict[str, dict[str, str]]) -> _JsExports:
    """#11127: each file's export table, a re-export's specifier read back as the repo file it resolved to."""
    tables: _JsExports = {}
    for f in parsed_files:
        path = str(f.get("path", ""))
        for key, value in (f.get("namespace_imports") or {}).items():
            if key.startswith(_JS_EXPORT_FROM_PREFIX):
                exported, _, origin = key[len(_JS_EXPORT_FROM_PREFIX) :].partition(" ")
                tables.setdefault(path, {})[exported] = (origin, aliases.get(path, {}).get(key))
            elif key.startswith(_JS_EXPORT_LOCAL_PREFIX):
                tables.setdefault(path, {})[key[len(_JS_EXPORT_LOCAL_PREFIX) :]] = (str(value), "")
    return tables


def _js_import_bindings(aliases: dict[str, str]) -> dict[str, list[tuple[str, str]]]:
    """#11127: a file's imported names -> `(exported name, module file)`; `*` for a namespace alias."""
    out: dict[str, list[tuple[str, str]]] = {}
    for alias, target in aliases.items():
        if alias.startswith(_JS_IMPORT_OBJECT_PREFIX):
            name, _, exported = alias[len(_JS_IMPORT_OBJECT_PREFIX) :].partition(" ")
            out.setdefault(name, []).append((exported, target))
        elif target and " " not in alias:
            out.setdefault(alias, []).append(("*", target))
    return out


def _js_nested(bucket: _Bucket, path: str, root: str, chain: list[str]) -> list[_Definition]:
    """#11127: the functions the literal `root.<chain>` of `path` holds (shape `member:.root.a`)."""
    return bucket.members_of(path, ".".join(["", root, *chain]))


def _js_instance_member(
    bucket: _Bucket, caller: _File, path: str, name: str, chain: list[str]
) -> list[_Definition] | None:
    """#11127: the method the export `name` (or its member) of `path` reaches where the module says it holds
    `new X()` (table entry `name()` / `name.member()`): the bucket's methods of `X`. None where it says no such thing."""
    if len(chain) > 1:
        return None
    entry = caller.js_exports.get(path, {}).get(".".join([name, *chain]) + "()")
    if entry is None:
        return None
    cls, module = entry
    if module is None:
        return []  # a class from outside the repo
    path = module or path
    seen: set[tuple[str, str]] = set()
    while (path, cls) not in seen and (renamed := caller.js_exports.get(path, {}).get(cls)):
        seen.add((path, cls))
        cls, module = renamed
        if module is None:
            return []
        path = module or path
    return [d for d in bucket.by_owner.get(_key(cls, caller.lang), ()) if d.path == path]


def _js_follow(
    bucket: _Bucket, caller: _File, path: str, name: str, chain: list[str], seen: set[tuple[str, str, int]]
) -> list[_Definition]:
    """#11127: the definitions `<path's export `name`>.<chain>.f` reaches, `f` the bucket's name. `name` `*` is the
    module itself. `seen` ends a cycle of re-exports and walks each module once."""
    if (path, name, len(chain)) in seen:
        return []
    seen.add((path, name, len(chain)))
    if name != "*" and (held := _js_instance_member(bucket, caller, path, name, chain)) is not None:
        return held
    if name == "*":
        if chain:
            return _js_follow(bucket, caller, path, chain[0], chain[1:], seen)
        # ns.f is the module's function, or the one it re-exports under the same name
        own = [
            d for d in bucket.all.defs if d.path == path and d.owner_key is None and _object_of(d.shape) in (None, "=")
        ]
        if own or not bucket.defs:
            return own
        f = bucket.defs[0].name
        entry = caller.js_exports.get(path, {}).get(f)
        if entry is not None:
            origin, module = entry
            return _js_follow(bucket, caller, module, "*", chain, seen) if module and origin == f else []
        return [
            d
            for star in sorted(caller.js_stars.get(path, ()))
            for d in _js_follow(bucket, caller, star, "*", chain, seen)
        ]
    entry = caller.js_exports.get(path, {}).get(name)
    if entry is not None:
        origin, module = entry
        if module is None:
            return []  # re-exported from outside the repo
        if module:
            return _js_follow(bucket, caller, module, origin, chain, seen)
        return _js_nested(bucket, path, origin, chain) if chain else bucket.members_of(path, origin)
    held = _js_nested(bucket, path, name, chain) if chain else bucket.members_of(path, name)
    if not held:
        # `module.exports = { math: { add } }`, `exports.math = {..}`, or the object `module.exports = api` names
        origin, module = caller.js_exports.get(path, {}).get("=", ("=", ""))
        if module == "":
            held = _js_nested(bucket, path, origin, [name, *chain])
    if held or name == "default":  # `export *` passes on no default
        return held
    return list(
        dict.fromkeys(
            d
            for star in sorted(caller.js_stars.get(path, ()))
            for d in _js_follow(bucket, caller, star, name, chain, seen)
        )
    )


def _js_imported_member(bucket: _Bucket, caller: _File, qualifier: str) -> _Definition | None:
    """#11127: the member `qualifier.f` names through this file's imports (`builder.f`, `m.builder.f`), when exactly
    one export holds it."""
    head, *chain = qualifier.split(".")
    if head in caller.shadowed:
        return None
    name = bucket.defs[0].name if bucket.defs else ""
    held = list(
        dict.fromkeys(
            d
            for exported, path in caller.js_imports.get(head, ())
            # `m.f()` is the namespace alias rung's, unless the module says it re-exports `f`
            if chain or exported != "*" or name in caller.js_exports.get(path, {})
            for d in _js_follow(bucket, caller, path, exported, chain, set())
        )
    )
    return held[0] if len(held) == 1 else None


def _js_cjs_members(
    named: Callable[[str], list[_Definition]], caller: _File, path: str, name: str
) -> list[_Definition]:
    """#11127: the functions `path`'s `module.exports = {..}` literal holds as `name` (shape `member:=`), unless the
    export table says `name` is something else there."""
    if name in caller.js_exports.get(path, {}):
        return []
    return [d for d in named(name) if d.path == path and _object_of(d.shape) == "="]


def _js_exported_functions(
    named: Callable[[str], list[_Definition]], caller: _File, path: str, name: str, seen: set[tuple[str, str]]
) -> list[_Definition] | None:
    """#11127: the functions `path`'s export `name` stands for, `named` giving a name's definitions. `[]`: the export
    was followed and leads to none. None: nothing says what `name` is."""
    if (path, name) in seen:
        return []
    seen.add((path, name))

    def own(local: str) -> list[_Definition]:
        return [d for d in named(local) if d.path == path and d.owner_key is None and not _object_of(d.shape)]

    entry = caller.js_exports.get(path, {}).get(name)
    if entry is not None:
        origin, module = entry
        if module is None:
            return []  # re-exported from outside the repo
        if module:  # `*`: the value is the other module itself
            return _js_exported_functions(named, caller, module, "=" if origin == "*" else origin, seen) or []
        return own(origin)
    if held := own(name) + _js_cjs_members(named, caller, path, name):
        return held
    if name in ("default", "="):  # `export *` passes on neither
        return None
    found = [_js_exported_functions(named, caller, star, name, seen) for star in sorted(caller.js_stars.get(path, ()))]
    if held := list(dict.fromkeys(d for defs in found for d in defs or ())):
        return held
    # `module.exports = api`: the module is that object, so its members are the module's exports
    origin, module = caller.js_exports.get(path, {}).get("=", ("", None))
    if module == "" and (held := [d for d in named(name) if d.path == path and _object_of(d.shape) == origin]):
        return held
    # a name only an object holds (`exports.math = { add }`) is no export: no other file's `add` answers for it
    if [] in found or any(d.path == path and _object_of(d.shape) not in (None, "=") for d in named(name)):
        return []
    return None


def _js_imported_bare(
    named: Callable[[str], list[_Definition]], caller: _File, callee: str
) -> tuple[str, _Definition | None] | None:
    """#11127: a bare `name()` of an imported name, read through the module's exports (`export { sum as add } from`,
    `module.exports = { add: sum }`). None where the imports and exports do not say."""
    if callee in caller.shadowed or any(d.path == caller.path for d in named(callee)):
        return None
    held: list[_Definition] = []
    dead_end = unknown = False
    for exported, path in caller.js_imports.get(callee, ()):
        entries = caller.js_exports.get(path, {})
        if exported == "*" or (exported == "default" and "default" not in entries):
            exported = "=" if "=" in entries else exported  # `const f = require("./x")`
        defs = None if exported == "*" else _js_exported_functions(named, caller, path, exported, set())
        unknown = unknown or defs is None
        dead_end = dead_end or defs == []
        held.extend(defs or ())
    held = list(dict.fromkeys(held))
    if len(held) == 1:
        return "import", held[0]
    return ("none", None) if dead_end and not unknown and not held else None


def _js_named_member(
    named: Callable[[str], list[_Definition]], caller: _File, head: str, callee: str
) -> tuple[str, _Definition | None] | None:
    """#11127: `m.add()` / `require("./m").add()` read through the module's export table, so `add` may name another
    function there (`exports.add = sum`). None where the imports and exports do not say."""
    if head in caller.shadowed:
        return None
    held: list[_Definition] = []
    outside = False
    bindings = caller.js_imports.get(head, ())
    # `export default { add: sum }`: the default import's `add` is that literal's member, not the module's own `add`
    member = f"default.{callee}"
    literal = {p for e, p in bindings if e == "default" and member in caller.js_exports.get(p, {})}
    for exported, path in bindings:
        entries = caller.js_exports.get(path, {})
        if path in literal:
            if exported == "default":
                outside = outside or entries[member][1] is None
                held.extend(_js_exported_functions(named, caller, path, member, set()) or ())
            continue
        if head == _JS_INLINE_REQUIRE:
            if exported != callee:
                continue
        elif exported != "*" and not (exported == "default" and "default" not in entries):
            continue
        elif callee not in entries:
            # a member under its own name is the namespace alias rung's, save one written in the exported literal
            held.extend(_js_cjs_members(named, caller, path, callee))
            continue
        outside = outside or entries.get(callee, ("", ""))[1] is None
        held.extend(_js_exported_functions(named, caller, path, callee, set()) or ())
    held = list(dict.fromkeys(held))
    if len(held) == 1:
        return "import", held[0]
    return ("none", None) if outside and not held else None


# #10711: Node core modules whose calls hand out, and pass to their callbacks, Node's own objects
_NODE_IO_MODULES = frozenset(
    {
        "child_process",
        "cluster",
        "dgram",
        "dns",
        "fs",
        "fs/promises",
        "http",
        "http2",
        "https",
        "net",
        "readline",
        "stream",
        "tls",
        "zlib",
    }
)


def _js_node_io_head(head: str, imports: dict[str, str]) -> bool:
    """Whether `head` is bound in this file to a Node core I/O module (or to one of its exports)."""
    spec = imports.get(_JS_IMPORT_NAME_PREFIX + head) or imports.get(head) or ""
    return spec.removeprefix("node:") in _NODE_IO_MODULES


def _js_node_io_chain(chain: str, imports: dict[str, str]) -> bool:
    """Whether an expression chain (`net.connect()`, `new net.Socket()` as `net.Socket()`) starts at a call on a
    Node core I/O binding."""
    return "()" in chain and _js_node_io_head(chain.partition(".")[0].removesuffix("()"), imports)


# #11127: a receiver declared as one of these answers its built-in methods itself (`this.cache.get(k)` on a `Map`)
_JS_BUILTIN_CONTAINERS = frozenset({"Array", "Map", "Set", "WeakMap", "WeakSet"})
_JS_HOST_STREAMS = frozenset({"process.stdin", "process.stdout", "process.stderr"})


def _js_builtin_receiver(
    qualifier: str, callee: str, receiver_types: dict[str, Any], caller: _File, is_repo_class: Callable[[str], bool]
) -> bool:
    """Whether `qualifier.callee()` is the platform's own method, so no repo function answers it."""
    if qualifier in _JS_HOST_STREAMS:
        return "process" not in caller.shadowed and "process" not in caller.imported_stems
    held = str(receiver_types.get(qualifier) or "")
    return held in _JS_BUILTIN_CONTAINERS and callee in _BUILTIN_INSTANCE_METHODS_JS and not is_repo_class(held)


def _js_outside_namespace(
    receiver: str, receiver_types: dict[str, Any], caller: _File, imports: dict[str, str]
) -> bool:
    """Whether `receiver`'s type was written under an outside module's name (`new net.Socket()`)."""
    ns = str(receiver_types.get(f"@ns:{receiver}") or "")
    return bool(ns) and (_JS_IMPORT_NAME_PREFIX + ns in caller.aliases or _js_node_io_head(ns, imports))


def _go_bare(cset: _Set, caller: _File, cache: _Cache) -> tuple[str, _Definition | None]:
    """#8161 (G3): a bare Go call by Go's scoping: the caller's own file, then its own package (a directory:
    confident even when other packages define the name), then the packages it dot-imports. An ordinary import
    never puts a name in bare scope; a definition reachable no other way is the ambiguous `unseen` guess."""
    if not cset.n_paths:
        return "none", None
    own = cset.by_path.get(caller.path)
    if own is not None:
        return "file", own
    for scope in (
        cset.by_dir.get(caller.pkg, []),
        [d for d in cset.defs if d.pkg in _go_dot_dirs(caller)],
    ):
        if scope:
            paths = {d.path for d in scope}
            # several files of one package defining it: build-tag variants (`_linux.go`, `_windows.go`)
            return ("import", scope[0]) if len(paths) == 1 else ("tie", None)
    return "unseen", _nearest(cset, caller, cache) or cset.defs[0]


def _matlab_package_call(bucket: _Bucket, caller: _File, qualifier: str) -> _Definition | None:
    """#10711: `a.b.fn(` names the package function in `+a/+b/fn.m` (`a.b.C(` the constructor in `+a/+b/C.m`), with no
    `import`. Only the file's own function answers, not a local one; without that package folder, nothing does."""
    folder = "".join(f"/+{part}" for part in qualifier.split("."))
    via = [
        d
        for d in bucket.defs
        if d.owner_key in (None, _key(d.stem, caller.lang))
        and _leaf(d.name)[0] == d.stem
        and ("/" + d.path).rsplit(".", 1)[0].endswith(f"{folder}/{d.stem}")
    ]
    return (_nearest_of(via, caller.parts) or min(via, key=lambda d: d.path)) if via else None


def _go_package_call(bucket: _Bucket, caller: _File, qualifier: str) -> tuple[str, _Definition | None] | None:
    """#8161 (G1): `pkg.F()` where `pkg` is one of the caller's import names: a function of THAT package (any file
    of its directory), never another imported package's or the caller's own; `pkg.T.M()` a method of type `T`
    there. A package outside the scan (`errors.New`, `http.Get`) reaches nothing in the repo. Several files of
    the package defining it are build-tag variants (`_linux.go`, `_windows.go`): a tie. None when `pkg` is no
    import name, or `pkg.x.M()` names no type of the package (a package-level variable: an untyped receiver)."""
    head, _, rest = qualifier.partition(".")
    if head not in caller.aliases or head.startswith(_GO_DOT_IMPORT_PREFIX):
        return None
    scope = caller.aliases[head]
    if not scope:
        return "none", None
    if rest:
        owner = _key(rest.rpartition(".")[2], caller.lang)
        defs = [d for d in bucket.by_owner.get(owner, []) if d.path in scope]
        if not defs:
            return None
    else:
        defs = [d for d in bucket.free.defs if d.path in scope]
    paths = {d.path for d in defs}
    if len(paths) == 1:
        return "import", defs[0]
    return ("tie", None) if paths else ("none", None)


def _go_package_files(parsed_files: list[dict[str, Any]]) -> dict[str, set[str]]:
    """#8161 (G1): each Go package directory -> its non-test files (what an importer of the package sees)."""
    out: dict[str, set[str]] = {}
    for f in parsed_files:
        path = str(f.get("path", ""))
        if str(f.get("lang_id", "")).lower() == "go" and path and not path.endswith("_test.go"):
            out.setdefault(_dirname(path), set()).add(path)
    return out


def _go_dot_dirs(caller: _File) -> set[str]:
    return {_dirname(p) for a, files in caller.aliases.items() if a.startswith(_GO_DOT_IMPORT_PREFIX) for p in files}


def _rust_parent_module_files(path: str) -> frozenset[str]:
    """#8161 (R3): the files that can hold the parent module of the Rust file at `path` (`super::`)."""
    d, base = _dirname(path), posixpath.basename(path)
    if base in ("mod.rs", "lib.rs", "main.rs"):
        d = _dirname(d)
    up = _dirname(d)
    files = {posixpath.join(d, f) if d else f for f in ("mod.rs", "lib.rs", "main.rs")}
    if d:
        files.add(posixpath.join(up, posixpath.basename(d) + ".rs") if up else posixpath.basename(d) + ".rs")
    return frozenset(files)


class _RustTree:
    """#8161 (R4): a Rust crate's module tree as the scan's file paths show it (`mod m;` is `m.rs` or `m/mod.rs`
    beside the declaring module's own directory), for resolving a call's module path to the module's FILE."""

    def __init__(self, paths: set[str], imports: dict[str, set[str]]) -> None:
        self.paths = paths
        self.imports = imports
        # a workspace crate's name (its directory, `-` read as `_`) -> its `src/` directory
        self.crates = {
            posixpath.basename(_dirname(_dirname(p))).replace("-", "_"): _dirname(p)
            for p in sorted(paths)
            if posixpath.basename(p) == "lib.rs" and posixpath.basename(_dirname(p)) == "src"
        }

    @staticmethod
    def module_dir(path: str) -> str:
        """The directory a file module's child modules live in (`src/a.rs` -> `src/a`; `src/a/mod.rs` -> `src/a`)."""
        d, base = _dirname(path), posixpath.basename(path)
        if base in ("mod.rs", "lib.rs", "main.rs"):
            return d
        stem = base[: -len(".rs")] if base.endswith(".rs") else base
        return posixpath.join(d, stem) if d else stem

    def crate_root(self, path: str) -> str | None:
        """The `src/`-style directory of the crate `path` belongs to: the nearest ancestor holding lib.rs/main.rs."""
        d = _dirname(path)
        while True:
            if any((posixpath.join(d, f) if d else f) in self.paths for f in ("lib.rs", "main.rs")):
                return d
            if not d:
                return None
            d = _dirname(d)

    def child(self, base: str, seg: str) -> str | None:
        for f in (f"{seg}.rs", f"{seg}/mod.rs"):
            p = posixpath.join(base, f) if base else f
            if p in self.paths:
                return p
        return None

    def module_file(self, caller_path: str, segs: list[str], up: int) -> str | None:
        """The file of the module `segs` names from `caller_path` (`up` leading `super`s), or None when a segment
        is no file module (an inline `mod`, an external crate, a type)."""
        if not segs:
            return None
        head = segs[0]
        if head == "crate":
            root = self.crate_root(caller_path)
            bases = [root] if root is not None else []
            segs = segs[1:]
        elif head == "self":
            bases, segs = [self.module_dir(caller_path)], segs[1:]
        elif up:
            base = self.module_dir(caller_path)
            for _ in range(up):
                base = _dirname(base)
            bases = [base]
        elif head in self.crates and self.child(self.module_dir(caller_path), head) is None:
            bases, segs = [self.crates[head]], segs[1:]
            if not segs:
                return posixpath.join(bases[0], "lib.rs")
        else:
            root = self.crate_root(caller_path)
            bases = [self.module_dir(caller_path)] + ([root] if root is not None else [])
        for base in dict.fromkeys(bases):
            found: str | None = None
            cur = base
            for seg in segs:
                found = self.child(cur, seg)
                if found is None:
                    break
                cur = self.module_dir(found)
            if found is not None:
                return found
        return None


def _rust_module_call(bucket: _Bucket, caller: _File, segs: list[str], up: int) -> _Definition | None:
    """#8161 (R4): `m::f()` / `crate::m::f()` / `super::m::f()` / `cratename::f()`: the free function `f` in the
    module's file, else in the one file the module imports it from (a `pub use` re-export)."""
    tree = caller.rust
    if tree is None:
        return None
    target = tree.module_file(caller.path, segs, up)
    if target is None:
        return None
    d = bucket.free.by_path.get(target)
    if d is not None:
        return d
    hits = [bucket.free.by_path[p] for p in sorted(tree.imports.get(target, ())) if p in bucket.free.by_path]
    return hits[0] if len(hits) == 1 else None


# #11127: Rust's primitive types are lowercase, so a path ending in one is a type only when it is the whole
# path (`u32::f`, `<u32>::f`) or a qualified one (`<u32 as Go>::f`): `std::str::f` is a module's function
_RUST_PRIMITIVES = frozenset("bool char str f32 f64 i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize".split())  # noqa: SIM905
# std answers these on a primitive: `u32::from(b)` is not the repo's `impl From<Mode> for u32`
_RUST_PRIMITIVE_STD_NAMES = frozenset(
    """from try_from from_str from_iter default max min clamp cmp partial_cmp eq ne lt le gt ge clone hash fmt
    into try_into to_string to_owned add sub mul div rem neg not bitand bitor bitxor shl shr sum product
    max_value min_value from_str_radix from_be_bytes from_le_bytes from_ne_bytes from_bits from_digit
    from_utf8""".split()  # noqa: SIM905
)


def _rust_impls(parsed_files: list[dict[str, Any]]) -> dict[str, set[str]]:
    """#11127: type key -> the traits some `impl` in the repo implements for it."""
    out: dict[str, set[str]] = {}
    for f in parsed_files:
        if str(f.get("lang_id", "")).lower() != "rust":
            continue
        for key, trait in (f.get("namespace_imports") or {}).items():
            if key.startswith(_RUST_IMPL_PREFIX):
                ty = key[len(_RUST_IMPL_PREFIX) :].partition(" ")[0]
                out.setdefault(_key(ty, "rust"), set()).add(_key(trait, "rust"))
    return out


def _rust_trait_method(caller: _File, owner_key: str, owned: Any) -> _Definition | None:
    """#11127: the body a type gets from a trait it implements (its default), when it has no
    method of its own; None when two of its traits have one (Rust then needs the trait named)."""
    traits = caller.rust_impls.get(owner_key, set())
    found = [d for t in sorted(traits) if (d := owned(t)) is not None]
    return found[0] if len(found) == 1 else None


def _rust_primitive_method(
    bucket: _Bucket, lang: str, segs: list[str], owned: Any, default: Callable[[str], _Definition | None]
) -> _Definition | None:
    """#11127: the repo's `impl .. for <primitive>` method a path on a primitive names, or the trait's own body
    when the path names the trait (`<u32 as Go>::hello`, a default `u32` does not override); else None."""
    trait = segs[0] if len(segs) == 3 and segs[1] == "as" else None
    if not segs or segs[-1] not in _RUST_PRIMITIVES or (len(segs) != 1 and trait is None):
        return None
    declared = owned(_key(trait, lang)) if trait else None
    if declared is None and bucket.defs and _leaf(bucket.defs[0].name)[0] in _RUST_PRIMITIVE_STD_NAMES:
        return None
    return owned(_key(segs[-1], lang)) or declared or default(_key(segs[-1], lang))


def _rust_path(bucket: _Bucket, caller: _File, path: str, owned: Any, cache: _Cache) -> tuple[str, _Definition | None]:
    """#8161 (R1, R3): a Rust call through a path (`a::B::f()`, `crate::m::f()`, `super::f()`; `path` is the
    qualifier without its `::` mark, segments joined by `.`).

    A path whose last segment is a type (CamelCase, as Rust names them) reaches that type's method (`qualified`)
    or nothing in the repo. `super::f()` names the parent MODULE: the caller's own file first (an inline `mod
    tests`' parent), then the files that can hold it (`mod.rs`, `lib.rs` / `main.rs`, `<dir>.rs`), a sibling
    module's `f` not reached; `super::m::f()` reads as `m::f()`. Any other module path reaches a free function
    of a module the caller imports by that name; else no edge (`std::mem::swap` is not a repo `swap`)."""
    segs = [s for s in path.split(".") if s]
    last = segs[-1] if segs else ""
    if last[:1].isupper() and last != "Self":
        d = owned(_key(last, caller.lang))
        if d is None and "as" in segs[1:-1]:
            # #11127: `<Pump as Go>::f` of a default `f` written in `trait Go`
            d = owned(_key(segs[segs.index("as", 1) - 1], caller.lang))
        if d is None:
            d = _rust_trait_method(caller, _key(last, caller.lang), owned)  # #11127: `Pump::f` of a trait default
        return ("qualified", d) if d is not None else ("none", None)
    d = _rust_primitive_method(bucket, caller.lang, segs, owned, lambda k: _rust_trait_method(caller, k, owned))
    if d is not None:
        return "qualified", d
    up = 0
    if segs and segs[0] == "super":
        while segs and segs[0] == "super":
            segs.pop(0)
            up += 1
        if not segs:
            own = bucket.free.by_path.get(caller.path)
            if own is not None:
                return "file", own
            parents = _rust_parent_module_files(caller.path)
            hits = [d for p, d in bucket.free.by_path.items() if p in parents]
            if len(hits) == 1:
                return "import", hits[0]
            step, d = _ladder(bucket.free, caller, False, cache)
            return ("unseen", d) if step == "unique" else (step, d)
    if segs == ["self"]:
        own = bucket.free.by_path.get(caller.path)
        return ("file", own) if own is not None else ("none", None)
    if segs == ["crate"]:
        root = caller.rust.crate_root(caller.path) if caller.rust is not None else None
        hits = [
            bucket.free.by_path[p]
            for p in (posixpath.join(root, f) if root else f for f in ("lib.rs", "main.rs"))
            if root is not None and p in bucket.free.by_path
        ]
        return ("import", hits[0]) if len(hits) == 1 else ("none", None)
    d = _rust_module_call(bucket, caller, segs, up)
    if d is not None:
        return ("file" if d.path == caller.path else "import"), d
    head, last = (segs[0], segs[-1]) if segs else ("", "")
    if head in caller.imported_stems or last in caller.imported_stems or last in caller.imported_dirs:
        via = [
            d
            for p, d in bucket.free.by_path.items()
            if p in caller.imported and (d.stem in (head, last) or posixpath.basename(d.dir) == last)
        ]
        if via:
            return "import", (_nearest_of(via, caller.parts) or min(via, key=lambda d: d.path))
    return "none", None


# #8161 (X3): languages whose typed receiver must name a class the caller can see: in its own file or one it imports
# (C/C++: its include closure). `new FormData()` in a JS test is the platform's FormData, not another test file's
# class of that name. Go's typing is scoped by package instead (`owned`, `typed_scope`); a Rust type name is always
# in scope where it is written (a `use`, a glob, a path), which the import graph does not fully see (-1.3 pp recall
# on serde-json when checked, no precision gained).
_TYPED_SEEN_LANGS = frozenset({"cpp", "typescript", "javascript"})


def _class_in_view(d: _Definition, owner_key: str, caller: _File) -> bool:
    """Whether method `d` of class `owner_key`, or a class definition of that name, is in a file the caller sees."""
    if d.path == caller.path or d.path in caller.imported:
        return True
    return any(p == caller.path or p in caller.imported for p in caller.class_files.get(owner_key, ()))


_TEST_DIRS = frozenset({"test", "tests", "__tests__"})


def _in_test_dir(path: str) -> bool:
    return any(seg in _TEST_DIRS for seg in path.lower().split("/")[:-1])


def _ps_module_function(bucket: "_Bucket | None", module: str) -> "_Definition | None":
    """#10714: the one function of this name in the module: its file (`lib.psm1`) or a folder above it."""
    wanted = module.lower()
    held = [
        d
        for d in (bucket.defs if bucket else [])
        if d.kind != "class" and not d.owner_key and wanted in _ps_module_names(d.path)
    ]
    return held[0] if len(held) == 1 else None


def _ps_module_names(path: str) -> set[str]:
    *folders, file = path.replace("\\", "/").lower().split("/")
    return {*folders, file.rsplit(".", 1)[0]}


def _resolve_one(
    bucket: _Bucket | None,
    caller: _File,
    lineage: list[str],
    qualifier: str | None,
    cache: _Cache,
    typed: dict[str, list[str]] | None = None,
    typed_scope: dict[str, set[str]] | None = None,
    qualified_lineage: Callable[[str], list[str]] | None = None,
    external_base: bool = False,
) -> tuple[str, _Definition | None]:
    """One (caller, callee, qualifier) lookup. `qualifier` None = not captured. `typed_scope` (#8161, Go) names the
    only files a typed receiver's class may be defined in (`x *pkg.T`: the package `pkg` binds)."""
    if bucket is None:
        return "none", None
    by_owner = bucket.by_owner

    def owned(owner_key: str, instance: bool = False) -> _Definition | None:
        """The caller's own file's definition on that class, else the nearest one. `instance`: a message the
        caller sends its own instance (#10123, Ruby/Crystal), which no class-level `def self.x` answers."""
        defs = by_owner.get(owner_key)
        if instance and defs and caller.lang in _NEW_MESSAGE_LANGS and not caller.singleton:
            defs = [d for d in defs if not (d.shape or "").startswith(SINGLETON_NEW_SHAPE)]
        if defs and caller.lang == "go":
            # #8161 (G1): a Go type's methods are in its own package; another package's type of the same name is
            # reached only through that package's import name (`_go_package_call`)
            defs = [d for d in defs if d.pkg == caller.pkg]
        if not defs:
            return None
        for d in defs:
            if d.path == caller.path:
                return d
        return _nearest_of(defs, caller.parts) or min(defs, key=lambda d: d.path)

    def walk(owners: list[str]) -> tuple[str, _Definition | None] | None:
        """The caller's lineage, nearest class first: the first class with a body
        for the name wins (`class`). #3836: a class that only DECLARES it -- an
        `abstract` method, an interface's -- ends the walk: the call dispatches to
        an override, which the scan cannot pick, so it is the ambiguous `receiver`
        step (an implementation as the guess), never a confident link. The
        caller's own class is checked in its own file, where it is defined."""
        if owners is lineage and caller.prepends:
            for pre_key in caller.prepends:
                d = owned(pre_key, True)
                if d is not None:
                    return "class", d
        for i, owner_key in enumerate(owners):
            d = owned(owner_key, True)
            if d is not None and (i or d.path == caller.path):
                return "class", d
            if any(s.owner_key == owner_key and (i or s.path == caller.path) for s in bucket.signatures):
                return "receiver", _ladder(bucket.methods, caller, True, cache)[1]
            if d is not None:
                return "class", d
        return None

    ns = False
    if qualifier is not None and qualifier.startswith("::") and caller.lang in _NAMESPACE_QUALIFIED_LANGS:
        ns, qualifier = True, qualifier[2:]
        if not qualifier:
            step, d = _ladder(bucket.free, caller, True, cache)  # a global `::f()`: a visible free function only
            return (step, d) if step in ("file", "import") else ("none", None)
        if caller.lang == "cpp" and (qualifier == "std" or qualifier.startswith("std.")):
            return "none", None  # C++ standard library (`std::move`, `std::chrono::...`), never a repo function

    if qualifier == VARIABLE_QUALIFIER and caller.lang == "objective-c":
        return "none", None  # #10712: `o.f(` / `o->f(` calls what a struct field holds, never the C function `f`

    if caller.lang == "objective-c":
        # #5639: a send's receiver is recorded as its qualifier, but objc methods carry no owner here, so
        # the receiver (`self`, an ivar) cannot narrow a lookup; resolved by selector name, as before.
        # #10706: except a local or parameter the unit declares as a repo class (`Helper *h`): that class's method
        # (or its nearest ancestor's) answers, and only when none does the selector name decides.
        if typed and qualifier in typed:
            for owner_key in typed[qualifier]:
                d = owned(owner_key)
                if d is not None:
                    return "typed", d
        qualifier = None

    if qualifier is not None and qualifier.startswith("!"):
        return "none", None  # #5634: a macro invocation `name!(..)` is never a call of a function `name`

    if caller.lang == "rust" and qualifier in _RUST_PRIMITIVES and qualifier not in (typed or {}):
        # #11127: `"s".f()`, `1u32.f()` reach a repo `impl .. for <primitive>` or a trait default. A string's else
        # stays as unknown as any expression (a `Deref` chain); a number, `bool` or `char` reaches nothing else
        d = owned(qualifier)
        if d is None and bucket.defs and _leaf(bucket.defs[0].name)[0] not in _RUST_PRIMITIVE_STD_NAMES:
            d = _rust_trait_method(caller, qualifier, owned)
        if d is not None:
            return "typed", d
        if qualifier != "str":
            return "none", None
        qualifier = "<expr>"

    if qualifier == VARIABLE_QUALIFIER:
        return "none", None  # #9042: a C call through a pointer variable, never the function of that name

    if (
        qualifier == ""
        and bucket.defs
        and _leaf(bucket.defs[0].name)[0] in _BARE_BUILTINS.get(caller.lang, ())
        # #8161: Go lets a package-level function shadow a predeclared one, in its own package only
        and not (caller.lang == "go" and any(d.pkg == caller.pkg for d in bucket.free.defs))
    ):
        return "none", None  # the built-in (#3401), external like any library call
    if caller.lang == "perl" and qualifier == "" and bucket.defs:
        # #11127: a bare call of a name this file imports is the sub of the module it came from, not a parent's
        # and not another package's of that name; a sub of the caller's own file still wins
        scope = caller.aliases.get(_PERL_IMPORT_PREFIX + _leaf(bucket.defs[0].name)[0])
        if scope and not any(d.path == caller.path for d in bucket.defs):
            hits = [d for d in bucket.defs if d.path in scope and d.owner_key in (None, _key(d.stem, "perl"))]
            if len(hits) == 1:
                return "import", hits[0]
    if (
        (qualifier is None or qualifier == "")
        and caller.aliases
        and bucket.defs
        and _JS_IMPORT_NAME_PREFIX + _leaf(bucket.defs[0].name)[0] in caller.aliases
        and not any(d.path == caller.path for d in bucket.defs)
    ):
        return (
            "none",
            None,
        )  # #10124: `Button()` imported from an outside package is that package's, not a repo `Button`
    if caller.lang == "php" and qualifier == "static":
        qualifier = "self"  # #8161 (PR 5): `static::m()` is the class's own (late-bound) method, as `self::m()`
    if qualifier is None or qualifier == "":
        # #8161 (PR 5): a bare PHP call never reaches a method (that takes `$this->` / `self::`): `count()`,
        # `unlink()` in a class with its own `count` / `unlink` method are the builtins
        hit = None if qualifier == "" and caller.lang == "php" else walk(lineage)
        if hit is not None:
            return hit
        jdk_name = qualifier == "" and bool(bucket.defs) and caller.lang == "java"
        if jdk_name and _java_jdk_import(_leaf(bucket.defs[0].name)[0], caller.java_imports):
            return "none", None  # #11127: `new ArrayList<>()` under `import java.util.ArrayList;`
        if caller.java_imports and qualifier == "" and bucket.defs:
            imported = _java_static_member(bucket, caller)
            if imported is not None:
                return "import", imported
        # A bare call cannot reach another class's method: only a free
        # function, a class (a constructor), or the caller's own lineage,
        # handled above. #8161: a Go method has no owner but is `member`-shaped,
        # which `free` leaves out, so Go bare calls reach free functions only too.
        cset = bucket.free if qualifier == "" else bucket.all
        if qualifier == "" and caller.lang == "go":
            return _go_bare(cset, caller, cache)
        step, d = _ladder(cset, caller, False, cache)
        if (
            step == "unique"
            and qualifier == ""
            and caller.lang in _PACKAGE_SCOPED_LANGS
            and not (caller.lang in _PACKAGE_DIR_LANGS and d is not None and d.pkg == caller.pkg)
        ):
            return "unseen", d  # #3443: the only definition, but not one this caller can see
        if step == "unique" and d is not None and _in_test_dir(d.path) and not _in_test_dir(caller.path):
            return "unseen", d  # production code never links to a test-only definition
        if step == "none" and qualifier == "" and caller.lang == "kotlin":
            # Kotlin `import pkg.ObjectName.fn` lets a singleton `object` / companion method be called bare.
            imp_methods = [m for p, m in bucket.methods.by_path.items() if p in caller.imported]
            if len(imp_methods) == 1:
                return "import", imp_methods[0]
        return step, d

    if caller.lang in _PATH_QUALIFIED_LANGS and qualifier is not None and qualifier.startswith("::"):
        # #8161 (R1): a Rust path. `Self::f()` is the caller's own type, like `self.f()`; `Type::f()` is a
        # method of an in-repo type (an `impl` block's) or nothing in the repo (`Vec::new`, `String::from`);
        # `m::f()` / `self::f()` / `super::f()` name a MODULE, so only a free function answers them
        path = qualifier[2:]
        if path == "Self":
            qualifier = "self"
        else:
            return _rust_path(bucket, caller, path, owned, cache)
    if caller.ada_units is not None and qualifier:
        in_unit = caller.ada_units.call(bucket.defs, caller.path, caller.includes or set(), qualifier)
        if in_unit is not None:
            return in_unit.step, in_unit.definition
    if caller.lang == "dart" and qualifier and caller.aliases.get(qualifier.split(".", 1)[0]) == {""}:
        return "none", None  # #10713: an import prefix of a library outside the repo names no repo function
    if caller.lang == "go" and qualifier and caller.aliases:
        pkg_hit = _go_package_call(bucket, caller, qualifier)
        if pkg_hit is not None:
            return pkg_hit
    if caller.lang in ("javascript", "typescript") and qualifier:
        # #10124 (CALL-JS-028): `api.run()` where this file binds `api` to an object that holds `run`, and
        # `this.run()` from a sibling member. The object's own member is the callee, whatever type `api` declares.
        obj = caller.this_object if qualifier == "this" else qualifier
        held = bucket.members_of(caller.path, obj) if obj else []
        if not held and "." in qualifier and qualifier.split(".", 1)[0] not in caller.shadowed:
            held = bucket.members_of(caller.path, "." + qualifier)  # #11127: `api.jobs.run()`
        if len(held) == 1:
            return "file", held[0]
        # before any repo-wide owner of the same name: the import says which object this is
        if caller.js_imports and (imported_member := _js_imported_member(bucket, caller, qualifier)) is not None:
            return "import", imported_member
    if qualifier in _SELF_RECEIVERS and not ns:
        hit = walk(lineage)
        if hit is not None:
            return hit
        if caller.lang == "rust" and lineage and (d := _rust_trait_method(caller, lineage[0], owned)) is not None:
            return "class", d
        if caller.lang == "java" and external_base:
            # #10711: Java's `this.m()` is an own or inherited member; with a library base that is the library's
            return "none", None
        return _ladder(bucket.methods, caller, True, cache)
    if qualifier in _SUPER_RECEIVERS:
        for owner_key in lineage[1:] if caller.super_lineage is None else caller.super_lineage:
            d = owned(owner_key)
            if d is not None:
                return "class", d
        if lineage and caller.super_stems:
            stems = caller.super_stems.get(lineage[0])
            if stems:
                hits = [
                    d
                    for d in by_owner.get(lineage[0], ())
                    if d.path != caller.path and _key(d.stem, caller.lang) in stems
                ]
                if hits:
                    visible = [d for d in hits if d.path in caller.imported or d.pkg == caller.pkg]
                    pool = visible or hits
                    if len({d.path for d in pool}) == 1 and (caller.lang != "kotlin" or len(pool) == 1):
                        return "class", pool[0]
        return "none", None
    if typed and qualifier in typed and not ns:
        # The receiver's class is known from this function (`app = FastAPI()`):
        # the method on that class, or on the nearest ancestor that has it.
        scope = (typed_scope or {}).get(qualifier)
        for owner_key in typed[qualifier]:
            if scope is not None:
                in_pkg = [d for d in by_owner.get(owner_key, ()) if d.path in scope]
                d = (_nearest_of(in_pkg, caller.parts) or min(in_pkg, key=lambda d: d.path)) if in_pkg else None
            else:
                d = owned(owner_key)
                if d is not None and caller.lang in _TYPED_SEEN_LANGS and not _class_in_view(d, owner_key, caller):
                    d = None
            if d is not None and caller.lang == "swift" and d.shape == C_STATIC_SHAPE:
                d = next((m for m in by_owner.get(owner_key, ()) if m.shape != C_STATIC_SHAPE), None)
                if d is None:
                    return "none", None  # #11127: an instance never calls a type method: the type is not this repo's
            if d is None and caller.lang == "rust":
                d = _rust_trait_method(caller, owner_key, owned)
            if d is not None:
                return "typed", d
        if caller.lang == "go":
            promoted = _go_undeclared(caller, typed[qualifier][0], scope, bucket, owned)
            if promoted is not None:
                return promoted
        if caller.lang in ("java", "kotlin"):
            # #10711: no body anywhere on the declared type, only a declaration (an interface's method): the compiler
            # binds the call to it, never to another class's same-named method
            for owner_key in typed[qualifier]:
                declared = [
                    s for s in bucket.signatures if s.owner_key == owner_key and (scope is None or s.path in scope)
                ]
                if caller.lang == "kotlin" and any(d.shape == EXTENSION_SHAPE for d in bucket.defs):
                    # a member wins over an extension only when the call's arguments fit it
                    counts = caller.call_arities.get(declared[0].name.rsplit(".", 1)[-1], []) if declared else []
                    declared = [s for s in declared if any(s.arity == n or s.fits(n) for n in counts)]
                if declared:
                    return "typed", _nearest_of(declared, caller.parts) or min(declared, key=lambda s: s.path)
    head = qualifier.split(".", 1)[0]
    last = qualifier.rsplit(".", 1)[-1]
    if caller.lang == "matlab":
        packaged = _matlab_package_call(bucket, caller, qualifier)
        if packaged is not None:
            return "import", packaged
    d = owned(_key(last, caller.lang))
    if d is not None:
        return "qualified", d
    if qualified_lineage is not None:
        for owner_key in qualified_lineage(last)[1:]:
            d = owned(owner_key)
            if d is not None:
                return "qualified", d
    local = head in caller.shadowed  # a variable of that name hides the module (CALL-PY-048)
    if not local and caller.aliases and qualifier in caller.aliases:
        # #3788: `import * as processors from "./json-schema-processors.js"`: the alias names that
        # module, whatever the file is called. Only the module itself (and, for a barrel, what it
        # re-exports) can hold `processors.f`.
        via = [d for d in bucket.all.defs if d.path in caller.aliases[qualifier] and d.owner_key is None]
        # #8161 (T3a): an object-literal / prototype member there (zod's `set(...)` in a descriptor,
        # `toJSONSchema(params)` in a class-less object) is no module export in TypeScript. JavaScript keeps one when
        # nothing else is there: a CommonJS module's exports ARE members (`exports.f = function`).
        exported = [d for d in via if not (d.shape or "").startswith("member")]
        firsts: dict[str, _Definition] = {}
        for d in exported if (exported or caller.lang == "typescript") else via:
            if not _held_by_property(d.shape):
                firsts.setdefault(d.path, d)
        via = list(firsts.values())
        if via:
            return "import", (_nearest_of(via, caller.parts) or min(via, key=lambda d: d.path))
    if not local and caller.lang in _MODULE_PATH_LANGS:
        # #10702: `Util.helper 1` names the module Util with no `open`: the file `util.ml` (its stem, case-folded).
        # Only a free function of that one module answers; no such file in the scan is a library module (`List.map`).
        via = [d for d in bucket.defs if d.owner_key is None and d.stem.casefold() == head.casefold()]
        if via:
            return "import", (_nearest_of(via, caller.parts) or min(via, key=lambda d: d.path))
    if not local and caller.lang == "elixir" and last[:1].isupper():
        # #10700: `Helper.help(x)` names the module Helper, which lives in the file `helper.ex` (`MyApp.Helper` too:
        # the leaf, snake-cased). Only a function of that file answers; a module the scan lacks is a library's.
        snake = _ELIXIR_SNAKE.sub(r"\1_\2", last).casefold()
        via = [d for d in bucket.defs if d.owner_key is None and d.stem.casefold() == snake]
        if via:
            return "import", (_nearest_of(via, caller.parts) or min(via, key=lambda d: d.path))
    # #4991: `util.propertyKeyTypes.has(k)`: the receiver is a PROPERTY of the imported module (a
    # Set), not the module, so a built-in method name is the built-in, not `util.has`.
    member_builtin = (
        head != last
        and last not in caller.imported_stems
        and last not in caller.imported_dirs
        and bool(bucket.defs)
        and _leaf(bucket.defs[0].name)[0] in _BUILTIN_INSTANCE_METHODS.get(caller.lang, ())
    )
    if not (local or member_builtin) and (
        head in caller.imported_stems or last in caller.imported_stems or last in caller.imported_dirs
    ):
        via = [
            d
            for p, d in bucket.all.by_path.items()
            if p in caller.imported
            and (d.stem in (head, last) or posixpath.basename(d.dir) == last)
            and not (d.owner_key is not None and ns)
            and not _held_by_property(d.shape)
        ]
        if via:
            return "import", (_nearest_of(via, caller.parts) or min(via, key=lambda d: d.path))
    # A receiver the engine cannot type: a variable, a call result, an external
    # module. Only a method can answer it (a free function is not reachable
    # through a receiver), and only a visible one confidently.
    if caller.lang == "zig" and qualifier is not None and (qualifier == "std" or qualifier.startswith("std.")):
        return "none", None  # #10126: Zig standard library (`std.mem.eql`), never a repo function
    if qualifier in _BUILTIN_NAMESPACES.get(caller.lang, ()) and bucket.defs:
        return "none", None  # #3756: `Number.isFinite`, `JSON.parse`: the global, not a repo method
    if caller.lang == "java" and qualifier and bucket.defs and _java_jdk_static_host(qualifier, typed):
        return (
            "none",
            None,
        )  # #10712: `BigDecimal.valueOf(..)`, `java.time.LocalTime.of(..)`: the JDK's, not a repo `valueOf`
    if ns:
        # only a free function the caller can see: `std::move(x)` must not reach a repo `move` elsewhere,
        # nor may a namespace-qualified call (`fmt::scan`) fall through to a class method (`scanner::scan`).
        step, d = _ladder(bucket.free, caller, True, cache)
        if step in ("file", "import"):
            return step, d
        return "none", None
    if (
        caller.lang == "rust"
        and qualifier == "<expr>"
        and bucket.defs
        and _leaf(bucket.defs[0].name)[0] in _RUST_CHAIN_ADAPTERS
    ):
        return "none", None  # #11127: `xs.iter().copied().collect::<Vec<u32>>()` is std's, not a repo `collect`
    cset = bucket.methods
    step, d = _ladder(cset, caller, True, cache)
    if (
        step in ("file", "import")
        and bucket.defs
        and _leaf(bucket.defs[0].name)[0] in _BUILTIN_INSTANCE_METHODS.get(caller.lang, ())
    ):
        # #3756: `input.data.trim()`, `seen.has(x)` on a receiver the scan cannot type.
        return "receiver", d
    if step == "file" and d is not None and d.owner_key in lineage and _other_visible_class(cset, caller):
        # #3837: `members.entrySet()` inside JsonObject, which has its own
        # entrySet. An explicit receiver other than `this` is usually ANOTHER
        # object: the caller's own class is only one candidate, so with another
        # visible class defining the name the call is ambiguous, not `file`.
        return "receiver", d
    if (
        d is not None
        and RESOLUTION_OF_STEP.get(step) in CONFIDENT_RESOLUTIONS
        and any(x.shape == EXTENSION_SHAPE for x in cset.defs)
        and len({(x.path, x.owner_key) for x in cset.defs}) > 1
    ):
        # #8161 (PR 5): a Kotlin extension answers a receiver it cannot type only as the one definition of the
        # name: `x.asTypeName()` near `fun ParameterizedType.asTypeName()` is as likely `Type.asTypeName()`
        return "receiver", d
    return step, d


def _ctor_scope_qualifier(scope: str, lang: str) -> str:
    """#9328: a C++ ctor site's scope (`fmt`, `a::b`; `cpp_ctor_forms._scope`) in the marked form a written call's
    qualifier has (`::fmt`, `::a.b`), so a namespace-qualified `fmt::memory_buffer buf;` takes the same
    namespace-qualified path as `fmt::file f(1, 2);` instead of the receiver ladder, which no class answers."""
    if lang != "cpp" or not scope or scope.startswith("::"):
        return scope
    return "::" + scope.replace("::", ".")


# #3759: languages where one file holds several bindings of a name only in
# different scopes -- a `const Node = ...` in each test callback, a helper nested
# in two functions. A second binding in ONE scope is an error there (an overload
# signature is not a binding, #3757), so the binding a bare call sees is the
# nearest one written before it, its own scope's or an enclosing one's, or, when
# none precedes, the last (a function declaration is hoisted). Python is not
# listed: a module-level redefinition is legal and the last one wins at runtime.
_BLOCK_SCOPED_LANGS = frozenset({"typescript", "javascript"})


def _in_scope_same_file(bucket: "_Bucket", path: str, caller_line: int) -> _Definition | None:
    """Among several same-file bindings a bare call can reach (`bucket.free`), the
    one a call at `caller_line` sees; None with fewer than two."""
    same = [d for d in bucket.free.defs if d.path == path and d.kind == "function"]
    if len(same) < 2:
        return None
    before = [d for d in same if d.line <= caller_line]
    return max(before or same, key=lambda d: d.line)


# #3835: languages with overloading -- several methods of one name on one class,
# told apart by their parameters. The resolver picks among them by the argument
# counts the caller used (the detector's `calls_out_arities`); when a count still
# matches several overloads, or none, the call is ambiguous (`overload`), a row
# but never an edge. #3784: C++ joins (libclang on fmt judged 220 links the wrong overload).
# Measured on gson vs scip-java: 1,653 of 1,923 wrong confident
# links were an arbitrary pick among overloads.
# #8161 (PR 5): C# and Kotlin join, with overload_types.py's argument types (577 of C#'s 623 and 88 of Kotlin's
# 98 wrong confident links on the LAWS survey repos were another overload).
OVERLOAD_LANGS = frozenset({"java", "cpp", "csharp", "kotlin"})


def _overloads(
    index: dict[tuple[str, str], "_Bucket"],
    dst: _Definition,
    group: str,
    lang: str,
    visible_paths: set[str] | None = None,
    src_path: str | None = None,
) -> list[_Definition]:
    """Every definition of `dst`'s name on `dst`'s class in `dst`'s file (itself included).

    For C++ free functions resolved via `file`/`import`, overloads live across the caller's
    `#include` closure (`visible_paths`), excluding `static` internal-linkage functions from
    other translation units.
    """
    bucket = index.get((group, _key(_leaf(dst.name)[0], lang)))
    if bucket is None:
        return [dst]
    if visible_paths is not None and lang == "cpp" and not dst.owner_key:
        return [
            d
            for d in bucket.defs
            if d.kind == "function"
            and not d.owner_key
            and d.path in visible_paths
            and not (d.shape == C_STATIC_SHAPE and d.path != src_path)
        ]
    if lang == "cpp" and dst.owner_key:
        # #9328: a class's members are defined in its header and again out of line in the header's own
        # translation unit (`file::file(cstring_view, int)` in os.cc beside the inline ctors in os.h): one
        # overload set, not two. The pair is the same owner class under the same file stem.
        return [
            d
            for d in bucket.defs
            if d.kind == "function"
            and d.owner_key == dst.owner_key
            and (d.path == dst.path or (d.stem == dst.stem and d.path != dst.path))
        ]
    return [d for d in bucket.defs if d.kind == "function" and d.path == dst.path and d.owner_key == dst.owner_key]


def _as_written(params: list[str], sites: list[list[str]], aliases: dict[str, str]) -> list[str]:
    """#9328: a parameter spelled by an alias (`format_args`) reads as its target class where a call site's argument
    in that slot is that class, as argument types already do. Only there: elsewhere the alias keeps what it says
    (`wstring_view` is wide, `basic_string_view` does not tell)."""
    return [
        aliases[p] if p in aliases and any(t[i : i + 1] == [aliases[p]] for t in sites) else p
        for i, p in enumerate(params)
    ]


def _choose_overloads(
    overloads: list[_Definition],
    arities: list[int],
    arg_types: list[list[str]] | None = None,
    subtype: Callable[[str, str], bool | None] | None = None,
    lang: str = "java",
    aliases: dict[str, str] | None = None,
) -> tuple[list[_Definition], bool]:
    """(the overloads the call's argument counts pick, whether any count stays ambiguous).

    Each count picks the one overload declaring that many parameters; a count that
    matches several, or none (a variadic method, an arity the detector miscounted),
    is ambiguous. No recorded count at all is ambiguous too. #8161 (J1): a count that
    matches several is decided by argument type: each call site of that count whose
    types pick one overload (java_arg_types.choose) picks it, and a site they do not
    decide leaves the count ambiguous as well.
    """
    picked: list[_Definition] = []
    ambiguous = not arities
    typed = lang in overload_types.LANGS
    named = aliases or {}
    for n in arities:
        # #8161 (PR 5): C# and Kotlin choose among every overload the count fits (a default or a `params` /
        # `vararg` makes it fit); their types decide, never a tier of counts
        match = [d for d in overloads if d.fits(n)] if typed else _arity_matches(overloads, n)
        if len(match) == 1:
            if match[0] not in picked:
                picked.append(match[0])
            continue
        sites = [t for t in arg_types or () if len(t) == n]
        if typed:
            chosen = [
                overload_types.choose(
                    [
                        None if d.params is None else (_as_written(d.params, sites, named), d.max_arity is None)
                        for d in match
                    ],
                    t,
                    lang,
                    subtype,
                    [d.min_arity if d.min_arity is not None else len(d.params or ()) for d in match],
                    [d.param_names for d in match],
                )
                for t in sites
            ]
        else:
            chosen = [java_choose([d.params for d in match], t, subtype) for t in sites] if match else []
        if not sites or any(k is None for k in chosen):
            if lang == "cpp":
                exact = _arity_matches(overloads, n)
                if len(exact) == 1 and (
                    exact[0].max_arity is not None
                    or not any(
                        d is not exact[0] and d.max_arity is None and d.arity is not None and d.arity < n for d in match
                    )
                ):
                    if exact[0] not in picked:
                        picked.append(exact[0])
                    continue
            ambiguous = True  # a site no type decides: the count keeps its `overload` row
        for k in chosen:
            if k is not None and match[k] not in picked:
                picked.append(match[k])  # each decided site is certain on its own
    return picked, ambiguous


# #8161 (Y2): decorators that make a method an attribute whose read runs it (`@x.getter` is the same getter)
_PROPERTY_DECORATORS = frozenset({"property", "cached_property", "getter", "cached_property_with_ttl"})


def _property_getter(
    index: dict[tuple[str, str], "_Bucket"], dst: _Definition, group: str, lang: str
) -> _Definition | None:
    """#8161 (Y2): the `@property` getter named like `dst` on `dst`'s class in `dst`'s file (a setter or deleter
    shares the name), or None when the attribute is no property."""
    if dst.prop:
        return dst
    for d in _overloads(index, dst, group, lang):
        if d.prop:
            return d
    return None


def _arity_matches(overloads: list[_Definition], n: int) -> list[_Definition]:
    """#8161 (P5): the overloads a call with `n` arguments may reach, best tier first.

    A parameter count equal to `n` wins (#3835; a variadic's pack or ellipsis then takes one argument); else an
    overload that takes `n` through its default arguments; else a variadic that takes `n` (an ellipsis or a pack
    ranks last in C++ overload resolution). Several in the winning tier stay ambiguous."""
    exact = [d for d in overloads if d.arity == n]
    by_default = [
        d for d in overloads if d.max_arity is not None and d.min_arity is not None and d.min_arity <= n < d.max_arity
    ]
    variadic = [d for d in overloads if d.max_arity is None and d.min_arity is not None and d.min_arity <= n]
    return exact or by_default or variadic


def _apply_declared_arities(index: dict[tuple[str, str], "_Bucket"], parsed_files: list[dict[str, Any]]) -> None:
    """#8161 (P5): a C++ member declared with a default or a variadic (`void emit(int a, int b = 0);`, in the
    class's header) widens its definition's range: the out-of-line `Printer::emit(int a, int b)` repeats no
    default. A definition takes a declared range of its class when the parameter counts agree."""
    for f in parsed_files:
        lang = str(f.get("lang_id", "")).lower()
        group = _group(lang)
        for cls in f.get("classes", []) or []:
            declared = cls.get("method_arities") or {}
            if not declared or not cls.get("name"):
                continue
            owner = _key(_leaf(str(cls["name"]))[0], lang)
            for method, ranges in declared.items():
                bucket = index.get((group, _key(method, lang)))
                if bucket is None:
                    continue
                for d in bucket.defs:
                    if d.kind != "function" or d.owner_key != owner:
                        continue
                    for fewest, most, count in ranges:
                        if d.arity == count:
                            d.min_arity = min(int(fewest), d.min_arity if d.min_arity is not None else int(fewest))
                            if most is None:
                                d.max_arity = None
        free_declared = f.get("free_func_arities") or {}
        if free_declared and lang == "cpp":
            hdr_path = str(f.get("path") or "")
            hdr_stem = _stem(hdr_path)
            for fname, ranges in free_declared.items():
                bucket = index.get((group, _key(fname, lang)))
                if bucket is None:
                    continue
                for d in bucket.defs:
                    if d.kind != "function" or d.owner_key:
                        continue
                    if d.path != hdr_path and d.stem != hdr_stem:
                        continue
                    for fewest, most, count in ranges:
                        if d.arity == count:
                            d.min_arity = min(int(fewest), d.min_arity if d.min_arity is not None else int(fewest))
                            if most is None:
                                d.max_arity = None


# #8161 (PR 5): C#'s keyword type names, a call qualifier that is always a library type (`char.IsWhiteSpace(c)`)
_CS_KEYWORD_TYPES = frozenset(overload_types.CS_PRIMITIVES | {"string", "object"})
# #8161 (PR 5): languages whose receiver types only keep a library-typed receiver off repo methods (the guard above);
# Kotlin's do not answer the `typed` step yet (its nested same-named `Builder` classes cost precision)
_GUARD_ONLY_RECEIVER_TYPES = frozenset({"kotlin"})


def _java_subtype(
    index: dict[tuple[str, str], "_Bucket"], parents: _Parents, group: str, lang: str
) -> Callable[[str, str], bool | None]:
    """#8161 (J1): is class `sub` a subtype of `sup`? Certain only when both name exactly one repo class:
    then `sub`'s in-repo lineage decides (a library class cannot extend a repo class). None otherwise."""

    def one_class(name: str) -> bool:
        bucket = index.get((group, _key(name, lang)))
        return bucket is not None and sum(1 for d in bucket.defs if d.kind == "class") == 1

    def subtype(sub: str, sup: str) -> bool | None:
        if not (one_class(sub) and one_class(sup)):
            return None
        lineage = _lineage(sub, group, lang, parents)
        if _key(sup, lang) in lineage:
            return True
        return None if len(lineage) >= 16 else False

    return subtype


# #8161 (X4): C and C++ see what the translation unit includes, transitively, and a header's own source file
_INCLUDE_VISIBILITY_LANGS = frozenset({"c", "cpp"})
_C_SOURCE_EXTS = (".c", ".cc", ".cpp", ".cxx", ".c++", ".cp")
_C_HEADER_EXTS = (".h", ".hh", ".hpp", ".hxx", ".h++", ".inl", ".ipp", ".tcc")


def _c_sources_by_stem(parsed_files: list[dict[str, Any]]) -> dict[str, list[str]]:
    """#8161 (X4): C/C++ source files (not headers) by file stem, for pairing a header with its body file."""
    out: dict[str, list[str]] = {}
    for f in parsed_files:
        path = str(f.get("path", ""))
        if str(f.get("lang_id", "")).lower() in _INCLUDE_VISIBILITY_LANGS and path.lower().endswith(_C_SOURCE_EXTS):
            out.setdefault(_stem(path), []).append(path)
    return out


def _c_visibility(
    imports: dict[str, set[str]],
    path: str,
    lang: str,
    sources: dict[str, list[str]],
    closures: dict[str, set[str]],
) -> tuple[set[str], dict[str, int], set[str]]:
    """#8161 (X4): (visible files, include depth of each, the include closure) for a C/C++ caller at `path`.

    The closure is every file the translation unit includes, transitively (`_include_closure`): a static inline
    helper in `alloc.h` reached through `hiredis.h` is in view. A header declares what its paired source file
    defines (`foo.h` -> `foo.c` / `foo.cc` beside it; in C++ also the repo's only source of that stem, as
    `include/fmt/format.h` -> `src/format.cc`), so that source is visible too, one hop past its header: a call
    through `foo.h` reaches the body in `foo.cc`. C pairs only beside the header: libuv's `include/uv/aix.h`
    declares no `src/unix/aix.c` functions to a Windows caller."""
    closure = _include_closure(imports, path, closures)
    depth = _include_depths(imports, path)
    visible = set(closure)
    for header in sorted(closure):
        if not header.lower().endswith(_C_HEADER_EXTS):
            continue
        same_stem = sources.get(_stem(header), [])
        paired = [p for p in same_stem if _dirname(p) == _dirname(header)] or (
            same_stem if lang == "cpp" and len(same_stem) == 1 else []
        )
        for p in paired:
            if p != path and p not in visible:
                visible.add(p)
                depth[p] = depth.get(header, 1) + 1
    return visible, depth, closure


def _visible_statics(
    bucket: "_Bucket | None", caller: _File, memo: dict[tuple[int, str], "_Bucket"]
) -> "_Bucket | None":
    """#8161 (X4): `bucket` without the C/C++ `static` free functions the caller's translation unit cannot see
    (another file's statics, unless the caller #includes that file). Memoised per (bucket, caller file);
    `resolve_calls` clears the memo and the `id()`-keyed lookup cache together, so the cache never sees a reused id."""
    if bucket is None or caller.includes is None:
        return bucket
    hidden = [
        d
        for d in bucket.defs
        if d.shape == C_STATIC_SHAPE and d.owner_key is None and d.path != caller.path and d.path not in caller.includes
    ]
    if not hidden:
        return bucket
    key = (id(bucket), caller.path)
    out = memo.get(key)
    if out is None:
        out = _Bucket()
        gone = {id(d) for d in hidden}
        for d in bucket.defs:
            if id(d) not in gone:
                out.add(d)
        out.signatures = list(bucket.signatures)
        memo[key] = out
    return out


# #8161 (C1, owner decision): languages whose tie across several definitions records every candidate as a
# `variant` edge (`fcall_candidates`): in C one external symbol defined once per platform or build option is one
# symbol, only one copy of which a given build links (libuv `uv__io_poll` in linux.c, kqueue.c, sunos.c, ...)
VARIANT_LANGS = frozenset({"c"})
# a path segment (directory, or a file name's `-`/`_`/`.` parts) that names the platform its code is built for
_PLATFORM_TOKENS = {
    **dict.fromkeys(("win", "win32", "win64", "windows", "mingw", "msvc"), "windows"),
    **dict.fromkeys(("darwin", "macos", "osx", "apple", "mac"), "darwin"),
    **dict.fromkeys(("kqueue", "bsd"), "bsd"),
    **dict.fromkeys(("sunos", "solaris", "illumos"), "sunos"),
    **dict.fromkeys(("os390", "zos", "mvs"), "zos"),
    **{
        t: t
        for t in (
            "unix",
            "posix",
            "linux",
            "android",
            "freebsd",
            "openbsd",
            "netbsd",
            "dragonfly",
            "aix",
            "ibmi",
            "qnx",
            "haiku",
            "cygwin",
            "hurd",
        )
    },
}
_PATH_TOKEN_SPLIT = re.compile(r"[-_.]")


def platform_of(path: str) -> str | None:
    """#8161: the platform a C file's path says its code is for (`src/unix/linux.c` -> `linux`, `src/win/fs.c` ->
    `windows`, `sockcompat_win32.c` -> `windows`), the file name first, then its directories nearest first; None
    when the path names none."""
    parts = path.replace("\\", "/").lower().split("/")
    for i, part in enumerate(reversed(parts)):
        tokens = _PATH_TOKEN_SPLIT.split(part.rsplit(".", 1)[0] if i == 0 else part)
        for t in tokens:
            if t in _PLATFORM_TOKENS:
                return _PLATFORM_TOKENS[t]
    return None


def _variants(cset: "_Set") -> list[dict[str, Any]]:
    """#8161: every function definition of a tied name, one per file, as `variant` edge targets."""
    return [
        {"dst_path": d.path, "dst_name": d.name, "dst_line": d.line, "platform": platform_of(d.path)}
        for d in sorted(cset.by_path.values(), key=lambda d: d.path)
        if d.kind == "function"
    ]


def _resolve_call_return_type(
    expr: str,
    index: dict[tuple[str, str], _Bucket],
    group: str,
    lang: str,
    caller: _File,
    lineage: list[str],
    cache: _Cache,
    parents: _Parents,
    typed: dict[str, list[str]],
    typed_scope: dict[str, set[str]],
    static_memo: dict[tuple[int, str], _Bucket],
    class_alias_targets: dict[str, str] | None = None,
) -> tuple[list[str], set[str] | None] | None:
    """Resolve a call expression or chain (`get_store()`, `svc.get_store()`) to `(return_lineage, scope_files)`."""
    if not expr:
        return None
    segments = [s for s in expr.split(".") if s]
    if not segments or len(segments) > 6:
        return None

    def _step(
        qual: str, callee_name: str, step_typed: dict[str, list[str]], step_scope: dict[str, set[str]]
    ) -> tuple[list[str], set[str] | None] | None:
        bkt = _visible_statics(index.get((group, _key(callee_name, lang))), caller, static_memo)
        st, d = _resolve_one(bkt, caller, lineage, qual, cache, step_typed, step_scope)
        if RESOLUTION_OF_STEP.get(st) not in CONFIDENT_RESOLUTIONS or d is None or not d.return_type:
            return None
        ret_raw = d.return_type
        if lang == "php" and ret_raw == "self":
            ret_raw = d.owner_key or ""  # `): self`, `): static`, `return new static`
        if "." in ret_raw:
            outer, _, inner = ret_raw.rpartition(".")
            outer_files = caller.class_files.get(_key(outer, lang), set())
            if outer_files and _is_class(index, group, inner, lang):
                return _lineage(inner, group, lang, parents), outer_files
            ret_raw = inner
        if lang == "cpp" and class_alias_targets:
            ret_raw = class_alias_targets.get(ret_raw, ret_raw)
        if not _is_class(index, group, ret_raw, lang):
            return None
        ret_lin = _lineage(ret_raw, group, lang, parents)
        ret_key = _key(ret_raw, lang)
        # If multiple files define `ret_raw` (e.g. Kotlin's nested `Builder`), scope to `d.path`
        files = caller.class_files.get(ret_key, set())
        scope = {d.path} if len(files) > 1 and d.path in files else None
        return ret_lin, scope

    def _temporary(seg: str) -> tuple[list[str], set[str] | None] | None:
        """#9328: a C++ `T(a)` / `T{a}` segment that no function answers constructs a repo class `T`."""
        if lang not in ("cpp", "csharp") or segments[0] == "std" or not seg.endswith("()"):
            return None
        name = seg[:-2]
        bkt = index.get((group, _key(name, lang)))
        # a function or method that only shares the class's name wins: only constructors may stand beside it
        if bkt is not None and any(d.kind == "function" and d.owner_key != _key(name, lang) for d in bkt.defs):
            return None
        cls = (class_alias_targets or {}).get(name, name)
        if not _is_class(index, group, cls, lang):
            return None
        return _lineage(cls, group, lang, parents), None

    if len(segments) == 1:
        seg = segments[0]
        fn_name = seg[:-2] if seg.endswith("()") else seg
        return _step("", fn_name, typed, typed_scope) or _temporary(seg)

    cur_lineage: list[str] | None = None
    cur_scope: set[str] | None = None
    first = segments[0]
    if first in _SELF_RECEIVERS and lineage:
        cur_lineage = lineage
    elif first in typed:
        cur_lineage = typed[first]
        cur_scope = typed_scope.get(first)
    elif first.endswith("()"):
        hit = _step("", first[:-2], typed, typed_scope) or _temporary(first)
        if hit is None:
            return None
        cur_lineage, cur_scope = hit

    for idx, seg in enumerate(segments[1:], start=1):
        is_last = idx == len(segments) - 1
        if not seg.endswith("()") and not is_last:
            if idx == 1 and (first in _SELF_RECEIVERS or lang == "cpp") and f"{first}.{seg}" in typed:
                cur_lineage = typed[f"{first}.{seg}"]
                cur_scope = typed_scope.get(f"{first}.{seg}")
                continue
            return None
        callee_name = seg[:-2] if seg.endswith("()") else seg
        if cur_lineage is not None:
            next_scope = {**typed_scope, "<chain>": cur_scope} if cur_scope is not None else typed_scope
            hit = _step("<chain>", callee_name, {**typed, "<chain>": cur_lineage}, next_scope)
        elif idx == 1:
            hit = _step(first, callee_name, typed, typed_scope)
            if hit is None and lang == "cpp":
                # `ns::T(a)`: the chain keeps `ns` as its first segment
                hit = _step("", callee_name, typed, typed_scope) or _temporary(seg)
        else:
            return None
        if hit is None:
            return None
        cur_lineage, cur_scope = hit
    return (cur_lineage, cur_scope) if cur_lineage is not None else None


def _resolve_call_return_name(
    expr: str,
    index: dict[tuple[str, str], _Bucket],
    group: str,
    lang: str,
    caller: _File,
    lineage: list[str],
    cache: _Cache,
    parents: _Parents,
    typed: dict[str, list[str]],
    typed_scope: dict[str, set[str]],
    static_memo: dict[tuple[int, str], _Bucket],
    class_alias_targets: dict[str, str] | None = None,
) -> str | None:
    """Resolve a call expression (`CodeBlock.of()`, `x.asTypeName()`) to its declared return class leaf name."""
    if not expr:
        return None
    if lang == "cpp" and expr.startswith("@"):
        # #9328: `auto buf = memory_buffer();` is typed only as the repo class it constructs, unless a function
        # shares the name; a factory's return type is not read (a std one would rule out a class it converts to)
        name = expr[1:-2]
        bkt = index.get((group, _key(name, lang)))
        if bkt is not None and any(d.kind == "function" and d.owner_key != _key(name, lang) for d in bkt.defs):
            return None
        cls = (class_alias_targets or {}).get(name, name)
        return cls if _is_class(index, group, cls, lang) else None
    segments = [s for s in expr.split(".") if s]
    if not segments or len(segments) > 6:
        return None

    def _step_raw(
        qual: str, callee_name: str, step_typed: dict[str, list[str]], step_scope: dict[str, set[str]]
    ) -> tuple[str, list[str], set[str] | None] | None:
        bkt = _visible_statics(index.get((group, _key(callee_name, lang))), caller, static_memo)
        st, d = _resolve_one(bkt, caller, lineage, qual, cache, step_typed, step_scope)
        if RESOLUTION_OF_STEP.get(st) not in CONFIDENT_RESOLUTIONS or d is None or not d.return_type:
            return None
        # If multiple overloads exist at `d`, only trust `d.return_type` when all overloads agree on it.
        ovs = _overloads(index, d, group, lang)
        ret_raw = d.return_type
        if len(ovs) > 1 and any((o.return_type or "").rsplit(".", 1)[-1] != ret_raw.rsplit(".", 1)[-1] for o in ovs):
            return None
        leaf = ret_raw.rsplit(".", 1)[-1]
        if "." in ret_raw:
            outer, _, inner = ret_raw.rpartition(".")
            outer_files = caller.class_files.get(_key(outer, lang), set())
            if outer_files and _is_class(index, group, inner, lang):
                return inner, _lineage(inner, group, lang, parents), outer_files
        if not _is_class(index, group, leaf, lang):
            return leaf, [], None
        ret_lin = _lineage(leaf, group, lang, parents)
        files = caller.class_files.get(_key(leaf, lang), set())
        scope = {d.path} if len(files) > 1 and d.path in files else None
        return leaf, ret_lin, scope

    if len(segments) == 1:
        seg = segments[0]
        hit = _step_raw("", seg[:-2] if seg.endswith("()") else seg, typed, typed_scope)
        return hit[0] if hit else None

    cur_name: str | None = None
    cur_lineage: list[str] | None = None
    cur_scope: set[str] | None = None
    first = segments[0]
    if first in _SELF_RECEIVERS and lineage:
        cur_lineage = lineage
    elif first in typed:
        cur_lineage = typed[first]
        cur_scope = typed_scope.get(first)
    elif first.endswith("()"):
        hit = _step_raw("", first[:-2], typed, typed_scope)
        if hit is None or not hit[1]:
            return None
        cur_name, cur_lineage, cur_scope = hit

    for idx, seg in enumerate(segments[1:], start=1):
        is_last = idx == len(segments) - 1
        if not seg.endswith("()") and not is_last:
            if idx == 1 and (first in _SELF_RECEIVERS or lang == "cpp") and f"{first}.{seg}" in typed:
                cur_lineage = typed[f"{first}.{seg}"]
                cur_scope = typed_scope.get(f"{first}.{seg}")
                continue
            return None
        callee_name = seg[:-2] if seg.endswith("()") else seg
        if cur_lineage:
            next_scope = {**typed_scope, "<chain>": cur_scope} if cur_scope is not None else typed_scope
            hit = _step_raw("<chain>", callee_name, {**typed, "<chain>": cur_lineage}, next_scope)
        elif idx == 1:
            hit = _step_raw(first, callee_name, typed, typed_scope)
        else:
            return None
        if hit is None:
            return None
        cur_name, cur_lineage, cur_scope = hit
    return cur_name


# the steps that name the factory itself, not a guess by its name
_FACTORY_STEPS = frozenset({"class", "qualified", "typed", "import", "file"})


def _unit_returns(parsed_files: list[dict[str, Any]]) -> dict[tuple[str, int], list[str]]:
    """(path, first line) -> the nested functions a JS/TS unit returns as an array, by position (`@returns`)."""
    return {
        (str(f.get("path") or ""), int(u.get("start_line") or 0)): held.split(",")
        for f in parsed_files
        for u in f.get("functions") or []
        if (held := (u.get("calls_out_receiver_types") or {}).get("@returns"))
    }


def _unit_ends(parsed_files: list[dict[str, Any]]) -> dict[tuple[str, int], int]:
    """(path, first line) -> last line of every JS/TS and Zig function unit."""
    return {
        (f.get("path", ""), int(u.get("start_line", 0) or 0)): int(u.get("end_line", 0) or 0)
        for f in parsed_files
        if str(f.get("lang_id", "")).lower() in ("javascript", "typescript", "zig")
        for u in f.get("functions", []) or []
        if u.get("name") != "__global_context__"  # the whole file, not a unit inside it
    }


def _zig_type_member(
    expr: str,
    member: _Bucket | None,
    index: dict[tuple[str, str], _Bucket],
    group: str,
    caller: _File,
    lineage: list[str],
    cache: _Cache,
    typed: dict[str, list[str]],
    typed_scope: dict[str, set[str]],
    static_memo: dict[tuple[int, str], _Bucket],
    unit_ends: dict[tuple[str, int], int],
) -> tuple[str, _Definition | None] | None:
    """#10710: the method called on a Zig type function's result (`Box(i32).make()`, `lib.Box(i32).make()`).

    Such a function (PascalCase by convention) builds its type inside its own body, so the method is a unit
    between its first and last line: never a same-named one elsewhere. Returns (the type function's step, the
    method or None), or None when `expr` is not one call of a repo type function.
    """
    qualifier, _, name = expr.removesuffix("()").rpartition(".")
    if not expr.endswith("()") or "(" in qualifier or not name[:1].isupper():
        return None
    found = _visible_statics(index.get((group, _key(name, "zig"))), caller, static_memo)
    step, factory = _resolve_one(found, caller, lineage, qualifier or None, cache, typed, typed_scope)
    if step not in _FACTORY_STEPS or factory is None or factory.kind != "function":
        return None
    end = unit_ends.get((factory.path, factory.line), 0)
    inside = [
        d
        for d in (member.all.defs if member else [])
        if d.path == factory.path and d.kind == "function" and factory.line < d.line <= end
    ]
    # the returned `struct { ... }` has no name of its own; a method of a named one is taken only when alone
    direct = [d for d in inside if not d.owner_key] or inside
    return step, direct[0] if len(direct) == 1 else None


def _zig_typed_member(
    receiver_types: dict[str, str],
    q: str,
    member: _Bucket | None,
    index: dict[tuple[str, str], _Bucket],
    group: str,
    caller: _File,
    lineage: list[str],
    cache: _Cache,
    typed: dict[str, list[str]],
    typed_scope: dict[str, set[str]],
    static_memo: dict[tuple[int, str], _Bucket],
    unit_ends: dict[tuple[str, int], int],
) -> _Definition | None:
    """#11127: the method a Zig receiver's repo type declares, or None when the type does not say.

    `p: *Parser` under `const Parser = @import("Parser.zig");` is that file's struct: its methods are the file's
    top-level functions. `const IntBox = Box(i32);` is what the type function `Box` builds (see `_zig_type_member`).
    #10711: `self: *Motor` under `const Motor = @This();` is this file's own struct.
    """
    if receiver_types.get(ZIG_FILE_PREFIX + q) and member is not None:
        # not a method of a struct a function of the file builds, which has no owning class either
        spans = [(line, end) for (path, line), end in unit_ends.items() if path == caller.path]
        own = [
            d
            for d in member.all.defs
            if d.path == caller.path
            and d.owner_key is None
            and d.kind == "function"
            and not any(line < d.line <= end for line, end in spans)
        ]
        return own[0] if len(own) == 1 else None
    made = receiver_types.get(ZIG_MADE_PREFIX + q)
    if made:
        found = _zig_type_member(
            made + "()",
            member,
            index,
            group,
            caller,
            lineage,
            cache,
            typed,
            typed_scope,
            static_memo,
            unit_ends,
        )
        return found[1] if found else None
    files = caller.aliases.get(receiver_types.get(ZIG_TYPE_PREFIX + q, ""))
    if not files or member is None:
        return None
    via = [d for d in member.all.defs if d.path in files and d.owner_key is None and d.kind == "function"]
    return via[0] if len(via) == 1 else None


def resolve_calls(
    parsed_files: list[dict[str, Any]],
    dependency_edges: list[dict[str, Any]] | None = None,
    namespace_aliases: dict[str, dict[str, str]] | None = None,
    star_exports: dict[str, set[str]] | None = None,
    class_aliases: frozenset[str] = frozenset(),
    foreign_aliases: dict[str, frozenset[str]] | None = None,
    class_alias_targets: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Resolve every (caller function, callee name) pair in the repository.

    `namespace_aliases` (#3788) maps a JS/TS file to the modules its namespace imports
    name (`{file: {alias: module path}}`), so `ns.f()` reaches the module `ns` is bound to.
    `class_aliases` (#6266) are the repo's class-typedef names (`class_alias_names`): a C++ ctor-init entry naming one is a base call.
    `foreign_aliases` (#6266) maps a file to the names it aliases to a type outside the repo (`class_alias_tables`): its
    ctor-init entries naming one call that type, not a repo class.

    Returns `(sites, stats)`:
      - `sites`: one row per distinct callee name per caller (calls_out_to is
        already deduplicated, contract decision 3), resolved or not. A resolved
        row names its definition by `(dst_path, dst_name, dst_line, dst_kind)`;
        `kind` is 'call', or 'transfer' for a COBOL GO TO target (#3362:
        resolved the same way, never counted in the call-resolution rates).
        `qualifier` is the receiver chain the winning lookup used (#3329), None
        where the language captures none. A callee reached through several
        receivers keeps the most confident of their resolutions. Self-resolution
        (a call that lands on the caller itself) is dropped, as the contract
        drops recursion.
      - `stats`: counts by step and by resolution, repo-wide and per language
        -- the numbers #3331 reports.
    """
    index = _index(parsed_files)
    _apply_declared_arities(index, parsed_files)
    cpp_class_fields: dict[str, dict[str, str]] = {}
    for f in parsed_files:
        if str(f.get("lang_id", "")).lower() != "cpp":
            continue
        for cls in f.get("classes", []) or []:
            cname = str(cls.get("name") or "")
            ftypes = cls.get("field_types") or {}
            if cname and ftypes:
                ckey = _key(_leaf(cname)[0], "cpp")
                bucket_f = cpp_class_fields.setdefault(ckey, {})
                for fname, ftype in ftypes.items():
                    if ftype and fname not in bucket_f:
                        resolved_ft = (class_alias_targets or {}).get(str(ftype), str(ftype))
                        bucket_f[fname] = resolved_ft
    chain_fields = {lang: _class_fields(parsed_files, lang) for lang in _FIELD_CHAIN_LANGS}
    swift_fields = _swift_class_fields(parsed_files)
    go_interfaces = _GoInterfaces(parsed_files, chain_fields["go"])
    php_returns = _php_returns(parsed_files)
    swift_names = _swift_type_names(parsed_files)
    # #11127: the types whose members some swift file writes; a library one (`extension String`) has no class row
    swift_owners = {
        _key(_leaf(str(u["parent_class_name"]))[0], "swift")
        for f in parsed_files
        if str(f.get("lang_id", "")).lower() == "swift"
        for u in f.get("functions", []) or []
        if u.get("parent_class_name")
    }
    parents = _ancestry(parsed_files)
    # proximity depends only on the caller's directory, so the nearest pick for
    # a candidate set is shared by every caller in that directory
    cache: _Cache = {}
    imports = _with_reexports(_imports_by_file(dependency_edges), star_exports)
    # #11127: a property assigned another class's factory is typed once every method's return type is known
    for key, (owner_path, fields, raw) in chain_fields["php"].items():
        if any(t.partition("|")[0].endswith("()") for t in fields.values()):
            chain_fields["php"][key] = (
                owner_path,
                {
                    n: _php_deferred(
                        t, [], {}, php_returns, index, "php", parents, owner_path, imports.get(owner_path, set())
                    )
                    if t.partition("|")[0].endswith("()")
                    else t
                    for n, t in fields.items()
                },
                raw,
            )
    closures: dict[str, set[str]] = {}
    sites: list[dict[str, Any]] = []
    by_step: Counter[str] = Counter()
    by_lang: dict[str, Counter[str]] = {}
    transfers: Counter[str] = Counter()
    decorators: Counter[str] = Counter()
    references: Counter[str] = Counter()
    ctors: Counter[str] = Counter()
    macros: Counter[str] = Counter()

    # #11876: repo-wide C/C++ `#define` index (name -> [(path, line), ...]) so unresolved calls
    # matching a repo macro are labeled `kind = "macro"` instead of falling into `fcall_external`.
    c_macro_index: dict[str, list[tuple[str, int]]] = {}
    for pf in parsed_files:
        plang = str(pf.get("lang_id") or "").lower()
        if plang not in ("c", "cpp"):
            continue
        mdefs = pf.get("macro_defs")
        if not mdefs:
            continue
        ppath = str(pf.get("path") or "")
        for mname, mline in mdefs.items():
            c_macro_index.setdefault(str(mname), []).append((ppath, int(mline or 0)))

    go_packages = _go_package_files(parsed_files)
    rust_paths = {str(f.get("path", "")) for f in parsed_files if str(f.get("lang_id", "")).lower() == "rust"}
    rust_tree = _RustTree(rust_paths, imports) if rust_paths else None
    rust_impls = _rust_impls(parsed_files)
    c_sources = _c_sources_by_stem(parsed_files)
    class_files: dict[str, set[str]] = {}
    for (_g, key), b in index.items():
        for d in b.defs:
            if d.kind == "class":
                class_files.setdefault(key, set()).add(d.path)
    static_memo: dict[tuple[int, str], _Bucket] = {}
    unit_ends = _unit_ends(parsed_files)
    unit_returns = _unit_returns(parsed_files)

    repo_class_self_types: dict[tuple[str, str], dict[str, str]] = {}
    repo_names = repo_module_names(str(f.get("path", "")) for f in parsed_files)
    self_bindings: list[tuple[tuple[str, str], dict[str, str], frozenset[str]]] = []  # #11127
    class_body_attrs: set[tuple[tuple[str, str], str]] = set()
    func_return_types: dict[tuple[str, str], str] = {}
    for pf in parsed_files:
        plang = str(pf.get("lang_id") or "").lower()
        if plang not in ("python", "embedded_python"):
            continue
        pgroup = _group(plang)
        file_outside = outside_names(pf, repo_names)
        for unit in pf.get("functions", []) or []:
            # #11127: a class body's bindings are the module unit's facts, one more binding of `self.x`
            for body_cls, facts in class_body_facts(unit.get("calls_out_receiver_types") or {}).items():
                body_key = (pgroup, _key(body_cls, plang))
                self_bindings.append((body_key, facts, file_outside))
                class_body_attrs.update(
                    (body_key, q) for q in facts if q.startswith("self.") and NONE_PREFIX + q not in facts
                )
            pcls = unit.get("parent_class_name")
            if pcls:
                cls_map = repo_class_self_types.setdefault((pgroup, _key(str(pcls), plang)), {})
                facts = unit.get("calls_out_receiver_types") or {}
                self_bindings.append(((pgroup, _key(str(pcls), plang)), facts, file_outside))
                for q, c in facts.items():
                    if q.startswith("self."):
                        if q in cls_map and cls_map[q] != c:
                            cls_map[q] = ""
                        else:
                            cls_map.setdefault(q, c)
            rtype = unit.get("return_type")
            uname = _leaf(str(unit.get("name") or ""))[0]
            if rtype and uname and _is_class(index, pgroup, str(rtype), plang):
                rkey = (pgroup, _key(uname, plang))
                if rkey in func_return_types and func_return_types[rkey] != rtype:
                    func_return_types[rkey] = ""
                else:
                    func_return_types.setdefault(rkey, str(rtype))

    for body_key, q in class_body_attrs:
        # a class-body binding also replaces a base class's origin for the name (`inherit_self_facts`)
        repo_class_self_types.setdefault(body_key, {}).setdefault(q, "")
    for origin_class, origins in class_self_origins(self_bindings).items():
        repo_class_self_types.setdefault(origin_class, {}).update(origins)
        for q, origin in origins.items():
            attr = q.removeprefix(ORIGIN_PREFIX)
            if (origin_class, attr) in class_body_attrs:
                repo_class_self_types[origin_class][ORIGIN_PREFIX + "cls." + attr[5:]] = origin

    js_exports = _js_export_tables(parsed_files, namespace_aliases or {})
    perl_exports = {
        str(f.get("path", "")): {
            name for alias, name in (f.get("namespace_imports") or {}).items() if alias.startswith(_PERL_EXPORT_PREFIX)
        }
        for f in parsed_files
        if str(f.get("lang_id", "")).lower() == "perl"
    }

    # #10713 / #10711: what the visibility rules of Ada, Fortran and PL/I prove (core/legacy_targets.py)
    def paths_of(language: str) -> list[str]:
        return [str(p.get("path", "")) for p in parsed_files if str(p.get("lang_id", "")).lower() == language]

    def definitions_in(language: str) -> Callable[[str], list[_Definition]]:
        def lookup(name: str) -> list[_Definition]:
            found = index.get((_group(language), _key(name, language)))
            return found.defs if found is not None else []

        return lookup

    ada_units = AdaUnits(paths_of("ada"), imports)
    fortran_names = FortranNames(parsed_files, imports, definitions_in("fortran"))
    pli_units = PliCompilations(paths_of("pli"), imports)

    for f in parsed_files:
        # Both memos answer for the calling file only. Kept for the whole run they are files x files, and a whole
        # candidate list per (name, calling file): gigabytes on freebsd-src, where 946 files each have a static `usage`.
        closures.clear()
        if static_memo:
            static_memo.clear()
            cache.clear()  # keyed by the id() of sets just freed, and an id can come back
        src_path = f.get("path", "")
        lang = str(f.get("lang_id", "")).lower()
        group = _scoped_group(lang, src_path)  # #9964
        outside: frozenset[str] = frozenset()
        if lang in ("python", "embedded_python"):
            outside = outside_names(f, repo_names) | {OUTSIDE_ORIGIN}
        file_aliases = (namespace_aliases or {}).get(src_path, {})
        if lang in _INCLUDE_VISIBILITY_LANGS:
            visible, depth, closure = _c_visibility(imports, src_path, lang, c_sources, closures)
            caller = _File(
                src_path,
                lang,
                visible,
                {a: _alias_scope(t, imports, star_exports) for a, t in file_aliases.items()},
                depth=depth,
                includes=closure,
            )
        elif lang == "go":
            # #8161 (G1): a Go package is its directory: an import (and an import name) sees every non-test file of
            # the package, not only the representative file the import edge names; `""` is a package outside the scan
            caller = _File(
                src_path,
                lang,
                {p for t in imports.get(src_path, set()) for p in go_packages.get(_dirname(t), {t})},
                {a: set(go_packages.get(_dirname(t), {t})) if t else set() for a, t in file_aliases.items()},
            )
        else:
            caller = _File(
                src_path,
                lang,
                imports.get(src_path, set()),
                {a: _alias_scope(t, imports, star_exports) for a, t in file_aliases.items()},
            )
        if lang == "perl":
            # #11127: `use M;` takes what M exports unasked; a name asked for by name keeps its own module
            for alias, target in file_aliases.items():
                if alias.startswith(_PERL_DEFAULT_IMPORT_PREFIX):
                    for name in perl_exports.get(target, ()):
                        if _PERL_IMPORT_PREFIX + name not in file_aliases:
                            caller.aliases.setdefault(_PERL_IMPORT_PREFIX + name, set()).add(target)
        if lang == "rust":
            caller.rust, caller.rust_impls = rust_tree, rust_impls
        if lang == "ada":
            caller.ada_units, caller.includes = ada_units, ada_units.visible(src_path)
        caller.class_files = class_files
        caller.go_fields, caller.go_interfaces = chain_fields["go"], go_interfaces
        if lang in ("javascript", "typescript"):
            caller.js_imports = _js_import_bindings(file_aliases)
            caller.js_exports, caller.js_stars = js_exports, star_exports or {}
        if lang == "java":
            caller.java_imports = tuple(str(i) for i in f.get("raw_imports") or ())
        lang_counts = by_lang.setdefault(lang, Counter())
        file_parents: dict[str, set[str]] = {}
        super_stems: dict[str, set[str]] = {}
        for cls in f.get("classes", []) or []:
            if cls.get("name"):
                cname_key = _key(str(cls["name"]), lang)
                bases = {n for b in cls.get("inheritance", []) or [] for n in _parent_names(b)}
                file_parents.setdefault(cname_key, set()).update(_key(b, lang) for b in bases)
                for b in cls.get("inheritance", []) or []:
                    for outer, inner in _qualified_parent_pairs(b):
                        if _key(inner, lang) == cname_key:
                            super_stems.setdefault(cname_key, set()).add(_key(outer, lang))
        caller.super_stems = super_stems
        # #10123: ruby's own top-level methods, which come before a module `main` includes
        main_defs = {
            _leaf(str(u.get("name") or ""))[0]
            for u in f.get("functions", []) or []
            if lang in ("ruby", "crystal") and not u.get("parent_class_name")
        }
        # A module's own receiver types (`app = FastAPI()` at top level) hold in
        # every function of the file that does not bind that name itself.
        # Similarly, `self.<attr>` types set in a class's methods (`self.router = APIRouter()`)
        # hold across other methods of that class and its subclasses.
        module_types: dict[str, str] = {}
        for unit in f.get("functions", []) or []:
            # #10124: not JS/TS, which records no shadowing: a module binding's type stays with the module unit.
            # #11127: nor ruby, whose class body and top-level locals no `def` can see
            if unit.get("calls_only") and lang not in ("javascript", "typescript", "ruby"):
                # `@...` keys are C type facts (#9042), no receiver of anything
                held = unit.get("calls_out_receiver_types") or {}
                module_types.update(
                    {q: c for q, c in held.items() if not q.startswith("@") or q.startswith(ORIGIN_PREFIX)}
                )

        def qual_lineage(cls_name: str, _g: str = group, _l: str = lang) -> list[str]:
            known = _is_class(index, _g, cls_name, _l) or (_l == "swift" and _key(cls_name, _l) in swift_owners)
            return _lineage(cls_name, _g, _l, parents) if known else []

        for func in f.get("functions", []) or []:
            # #3362: calls, then unconditional transfers (COBOL GO TO). A transfer
            # resolves by the same ladder (it names a unit the same way) but is
            # its own `kind`: it never counts toward the call-resolution rates.
            word = _PARENT_CTOR_WORDS.get(lang, "super")
            if (
                (lang in OVERLOAD_LANGS or lang == "powershell")
                and lang != "kotlin"
                and word in (func.get("calls_out_to") or [])
            ):
                _expand_super_ctor(func, index, parents, group, lang, file_parents)
            proven: dict[str, Target] = {}
            if lang == "fortran":
                proven = fortran_targets(func, src_path, fortran_names)
            elif lang == "pli":
                proven = pli_targets(func, src_path, pli_units, definitions_in("pli"))
            calls: list[str] = func.get("calls_out_to") or []
            qualifier_map = func.get("calls_out_qualifiers") or {}
            cref: _Cref | None = None
            if lang in _NEW_MESSAGE_LANGS:
                cref = _cref(index, parents, group, lang, f.get("classes") or [], func)
                calls, qualifier_map = _expand_new_calls(
                    calls, qualifier_map, index, group, lang, func.get("parent_class_name"), cref
                )
            callees = [(c, "call") for c in calls]
            callees += [(t, "transfer") for t in func.get("transfers_to") or []]
            # Decorators: the decorated function -> each decorator applied to it
            # (its wrapper runs around every call). Same ladder, own `kind`, and
            # like a transfer never counted in the call-resolution rates.
            callees += [(d, "decorator") for d in func.get("decorated_by") or []]
            # References: a function name used as a value (a callback, `Depends(f)`).
            # Most candidates are variables, so only a confident, scoped link to a
            # function becomes a row (see _REFERENCE_STEPS below).
            # #11127: C's `(name)(x)` comes with them: a call if it links like a reference, else it was a cast
            reference_forms: dict[str, list[str]] = func.get("references_qualifiers") or {}
            for r in func.get("references_to") or []:
                forms = reference_forms.get(r) or [""]
                if forms != [PAREN_QUALIFIER]:
                    callees.append((r, "reference"))
                if PAREN_QUALIFIER in forms:
                    callees.append((r, "paren_call"))
            # #8161 (P3): a C++ construction the text does not write as a call (`T x;`, `make_unique<T>()`):
            # the class's constructor, as its own kind
            ctor_forms = func.get("ctor_forms") or {}
            callees += [(c, "ctor") for c in ctor_forms]
            # #8161 (Y2): `self.x` read, not called: a call to x's getter when x is a `@property`
            callees += [(p, "property") for p in func.get("property_reads") or []]
            if not callees:
                continue
            caller_name = str(func.get("name") or "")
            caller_line = int(func.get("start_line", 0) or 0)
            caller_end = caller_line + int(func.get("loc", 0) or 0) - 1
            lineage = _lineage(func.get("parent_class_name") or _leaf(caller_name)[1], group, lang, parents)
            own_lineage = lineage
            caller.prepends = (
                [c for p in parents.get((group, "^" + lineage[0]), {}) for c in _lineage(p, group, lang, parents)[:1]]
                if lineage and lang in _NEW_MESSAGE_LANGS
                else []
            )
            # #10123: a top-level `include M` (the detector's `@mixins` fact) is searched after the unit's own class
            wrapped = [
                name
                for mod in str((func.get("calls_out_receiver_types") or {}).get("@mixins") or "").split()
                for name in (*parents.get((group, "+" + _key(mod, lang)), ()), mod)
            ]
            caller.super_lineage = None
            if lang == "swift" and lineage:
                first = next(iter(parents.get((group, lineage[0]), {})), None)
                caller.super_lineage = _lineage(first, group, lang, parents)
            # and the modules a concern's `included do` adds to whatever class runs the concern's own methods
            for mixed in [*(parents.get((group, "+" + lineage[0]), {}) if lineage else ()), *wrapped]:
                lineage = [*lineage, *(c for c in _lineage(mixed, group, lang, parents) if c not in lineage)]
            decorator_map = func.get("decorated_by_qualifiers") or {}
            reference_map = {r: [q for q in forms if q != PAREN_QUALIFIER] for r, forms in reference_forms.items()}
            # receiver -> its class's lineage, for receivers whose class the scan
            # knows (a factory function's name is not a class, and is ignored)
            # knows. A name the function binds itself with no known class ("")
            # hides the module's type for it rather than inheriting it.
            pcls = func.get("parent_class_name")
            self_types: dict[str, str] = {}
            if pcls and lang in ("python", "embedded_python"):
                # `self.<attr>` types set in any method of the class or a base hold in every method
                for owner_key in reversed(_lineage(str(pcls), group, lang, parents)):
                    inherit_self_facts(self_types, repo_class_self_types.get((group, owner_key), {}))
                drop_rebound_origins(self_types, func.get("calls_out_receiver_types") or {})
            receiver_types = {**module_types, **self_types, **(func.get("calls_out_receiver_types") or {})}
            chains: dict[str, str] = {}  # local -> the constructor chain it is bound to, as written
            if lang in _NEW_MESSAGE_LANGS:
                chains = {q: str(c) for q, c in receiver_types.items() if c and not q.startswith("@")}
                # #10123: the detector records the constructor chain a local is bound to; it is that class only
                # where `Const.new` is (the same guards: core names, a library namespace, an own `new`)
                receiver_types = {
                    q: c
                    if q.startswith("@") or not c
                    else _constructed_class(
                        index, group, str(c).removeprefix("::"), lang, func.get("parent_class_name")
                    )
                    or ""
                    for q, c in receiver_types.items()
                }
            local_heads = frozenset(
                k[len("@local:") :] for k in func.get("calls_out_receiver_types") or {} if k.startswith("@local:")
            )
            shape = str(func.get("def_shape") or "")
            own_object = _object_of(shape) if shape.startswith("member:") else None
            # #11127: a held literal answers `this` only where its whole path is known (`.api.jobs`, not `.jobs`)
            caller.this_object = None if own_object and own_object.rfind(".") == 0 else own_object
            caller.singleton = shape.startswith(SINGLETON_NEW_SHAPE)
            caller.call_arities = func.get("calls_out_arities") or {}
            caller.shadowed = local_heads  # before the return-type look-ups below, which resolve through it too
            if lang == "cpp" and cpp_class_fields and lineage:
                # Out-of-line C++ methods in `.cc` files inherit member field types declared in the class header.
                for cls_key in lineage:
                    for fname, ftype in (cpp_class_fields.get(cls_key) or {}).items():
                        # #9328: a file-wide field map that two classes disagree on (`FILE* file_` in one, `file file_`
                        # in another) types the name "": the caller's own class knows which field it means
                        if not receiver_types.get(fname):
                            receiver_types[fname] = ftype
            swift_parameters: frozenset[str] = frozenset()  # qualifiers that are a type parameter
            swift_aliases: dict[str, str] = {}  # type-name qualifier -> the type a `typealias` names
            if lang == "swift":
                written = {q for qs in qualifier_map.values() for q in qs if q}
                unit_types = func.get("calls_out_receiver_types") or {}
                if lineage:
                    receiver_types = _swift_self_fields(swift_fields, receiver_types, written, lineage)
                named = {
                    q: _swift_declared_type(q, swift_names, lineage, index, group)
                    for q in written
                    if q[:1].isupper() and "." not in q and q != "Self"
                }
                receiver_types = {
                    q: _swift_declared_type(str(c), swift_names, lineage, index, group) if c else c
                    for q, c in receiver_types.items()
                }
                # `Engine.make()` under `typealias Engine = Motor` is `Motor.make()`, a type's call, not an instance's
                swift_aliases = {q: c for q, c in named.items() if c and c != q and not receiver_types.get(q)}
                swift_parameters = frozenset(q for q, c in named.items() if not c or unit_types.get(q) == "")
            if lang == "cpp" and class_alias_targets:
                receiver_types = {q: class_alias_targets.get(str(c), c) if c else c for q, c in receiver_types.items()}
            if lang in ("python", "embedded_python"):
                # a factory's `-> ClassName` annotation types what it returns (`app = create_app()`)
                receiver_types = {
                    q: c
                    if not c or q.startswith("@") or _is_class(index, group, str(c), lang)
                    else func_return_types.get((group, _key(str(c), lang))) or c
                    for q, c in receiver_types.items()
                }
            if lang == "php":
                deferred = [q for q, c in receiver_types.items() if str(c).startswith("[]") or str(c).endswith("()")]
                for q in deferred:
                    value = str(receiver_types[q])
                    if value.endswith("()") and not value.startswith("[]"):  # `[]m()` is a member, not a factory
                        value += "|" + str(receiver_types.get(ORIGIN_PREFIX + q) or "")
                    cls, _, use_path = _php_deferred(
                        value,
                        lineage,
                        chain_fields["php"],
                        php_returns,
                        index,
                        group,
                        parents,
                        caller.path,
                        caller.imported,
                    ).partition("|")
                    receiver_types = {**receiver_types, q: cls, ORIGIN_PREFIX + q: use_path}
            typed = {
                q: _lineage(c, group, lang, parents)
                for q, c in receiver_types.items()
                if c
                and receiver_types.get(ORIGIN_PREFIX + q) not in outside  # #10711: `threading.Event()`
                and lang != "zig"  # #10126: a Zig type here is always a `std` one, no repo class
                and not (lang == "php" and _php_outside_use(index, group, receiver_types, q, caller))
                # #10711: a type imported from outside is that package's, not a repo class of the same name
                and not (
                    lang in ("javascript", "typescript")
                    and (
                        _JS_IMPORT_NAME_PREFIX + str(c) in caller.aliases
                        or _js_outside_namespace(q, receiver_types, caller, f.get("namespace_imports") or {})
                    )
                )
                and (
                    _is_unique_class(index, group, str(c), lang)
                    if lang in _GUARD_ONLY_RECEIVER_TYPES
                    else _is_class(index, group, str(c), lang)
                    or (lang == "swift" and _key(str(c), lang) in swift_owners)
                )
            }
            if lang == "cpp" and cpp_class_fields:
                # 1-hop C++ struct field chains (`pipe.read_end.descriptor()`, `pipe.read_end.fdopen().get()`).
                dotted_quals = {q for qs in qualifier_map.values() for q in qs if q and "." in q and q not in typed}
                for chs in (func.get("calls_out_expr_chains") or {}).values():
                    for ch in chs:
                        parts_ch = ch.split(".")
                        if len(parts_ch) >= 3 and not parts_ch[0].endswith("()") and not parts_ch[1].endswith("()"):
                            dotted_quals.add(f"{parts_ch[0]}.{parts_ch[1]}")
                for dq in dotted_quals:
                    base_q, _, fld_q = dq.partition(".")
                    if "." in fld_q:
                        continue
                    base_lin = typed.get(base_q)
                    if not base_lin:
                        continue
                    for cls_key in base_lin:
                        ft = (cpp_class_fields.get(cls_key) or {}).get(fld_q)
                        if ft and _is_class(index, group, ft, lang):
                            typed[dq] = _lineage(ft, group, lang, parents)
                            break
            if lang == "kotlin" and "this" in typed:
                lineage = list(dict.fromkeys((*lineage, *typed["this"])))
            typed_scope: dict[str, set[str]] = {}
            library_fields: dict[str, str] = {}  # #11127: chain -> the no-class type of its last field
            own_head = "self" if lang in ("go", "rust") else "this"
            if chain_fields.get(lang):
                for dq in {q for qs in qualifier_map.values() for q in qs if q and "." in q}:
                    # `db.users` starts at the type of `db`; `this.db.users` at the caller's own class
                    base_q, *hops = dq.split(".")
                    # a qualifier is at most four names, so a four-name one not rooted at `this` may be cut off
                    own = base_q == own_head or (lang == "php" and base_q in ("self", "static"))
                    if dq in typed or (len(hops) > 2 and not own):
                        continue
                    start = lineage if own else typed.get(base_q)
                    hit = _field_walk(
                        chain_fields[lang],
                        start,
                        hops,
                        index,
                        group,
                        parents,
                        imports,
                        lang,
                        namespace_aliases or {},
                        go_packages,
                    )
                    if isinstance(hit, str):
                        if lang == "php":
                            hit, _, use_path = hit.partition("|")
                            receiver_types = {**receiver_types, dq: hit, ORIGIN_PREFIX + dq: use_path}
                        elif lang in ("java", "csharp", "rust"):  # no repo method that shares the name answers it
                            receiver_types = {**receiver_types, dq: hit}
                        elif lang in ("go", "kotlin", "scala", "dart"):
                            library_fields[dq] = hit
                    elif hit is not None:
                        # the caller sees the class through the fields, not through its own imports
                        typed[dq], home = hit
                        if lang in ("javascript", "typescript"):
                            typed_scope[dq] = {home, *imports.get(home, ())}
                        elif lang == "go":
                            typed_scope[dq] = go_packages.get(_dirname(home), {home})
            for q, c in receiver_types.items():
                if lang == "rust" and c == "Self" and lineage:
                    typed[q] = lineage  # #8161 (X3): `let x = Self::new()` is the caller's own type
                elif lang == "go" and c and "." in str(c):
                    # #8161 (X3): `x *pkg.T` is T in the package that import name binds, nowhere else
                    alias, _, leaf = str(c).partition(".")
                    files = caller.aliases.get(alias)
                    if files and _is_class(index, group, leaf, lang):
                        typed[q] = _lineage(leaf, group, lang, parents)
                        typed_scope[q] = files
                elif lang in ("kotlin", "java", "csharp", "cpp") and c and "." in str(c):
                    # Qualified nested class (`builder: TypeSpec.Builder`): scope `Inner` to `Outer`'s file(s).
                    outer, _, inner = str(c).rpartition(".")
                    outer_files = caller.class_files.get(_key(outer, lang))
                    if outer_files and _is_class(index, group, inner, lang):
                        typed[q] = _lineage(inner, group, lang, parents)
                        typed_scope[q] = outer_files
                elif c and lang != "zig" and q not in typed and not _is_class(index, group, str(c), lang):
                    # Cross-function return type: `x = get_store()` where `get_store` has `return_type = "Store"`
                    ret_hit = _resolve_call_return_type(
                        str(c),
                        index,
                        group,
                        lang,
                        caller,
                        lineage,
                        cache,
                        parents,
                        typed,
                        typed_scope,
                        static_memo,
                        class_alias_targets,
                    )
                    if ret_hit is not None:
                        typed[q], ret_scope = ret_hit
                        if ret_scope is not None:
                            typed_scope[q] = ret_scope
            for q, call_expr in (func.get("calls_out_call_assigns") or {}).items():
                # #11127: Rust's `X::default()` is an `X` even outside the repo, not what a repo `default` returns
                if (
                    q not in typed
                    and call_expr
                    and not (lang == "rust" and str(receiver_types.get(q, ""))[:1].isupper())
                ):
                    ret_hit = _resolve_call_return_type(
                        str(call_expr),
                        index,
                        group,
                        lang,
                        caller,
                        lineage,
                        cache,
                        parents,
                        typed,
                        typed_scope,
                        static_memo,
                        class_alias_targets,
                    )
                    if ret_hit is not None:
                        typed[q], ret_scope = ret_hit
                        if ret_scope is not None:
                            typed_scope[q] = ret_scope
            expr_chains: dict[str, list[str]] = func.get("calls_out_expr_chains") or {}
            recursive: list[str] = []
            renames = func.get("calls_out_renames") or {}
            for callee, kind in callees:
                # a decorator runs outside the def, where the unit's own names do not exist
                caller.shadowed = local_heads if kind == "call" else frozenset()
                # #8161 (X5): `plus2()` after `import { add as plus2 }` is looked up as `add`
                looked_up = renames.get(callee, callee) if kind == "call" else callee
                bucket = _visible_statics(index.get((group, _key(str(looked_up), lang))), caller, static_memo)
                if (
                    lang == "cpp"
                    and kind in ("call", "ctor")
                    and class_alias_targets
                    and (
                        bucket is None
                        or (kind == "ctor" and not any(d.kind == "class" for d in bucket.defs))
                        # #9328: `buf()` after `using buf = basic_buf<char>;` is the aliased class's constructor
                        # when the only same-named functions live in files this caller never includes
                        or not any(
                            d.kind == "class" or d.path == src_path or d.path in caller.imported for d in bucket.defs
                        )
                    )
                ):
                    alias_target = class_alias_targets.get(str(looked_up))
                    if alias_target:
                        bucket = _visible_statics(index.get((group, _key(alias_target, lang))), caller, static_memo)
                quals = {
                    "call": qualifier_map,
                    "decorator": decorator_map,
                    "reference": reference_map,
                    "ctor": {
                        c: list(dict.fromkeys(_ctor_scope_qualifier(str(q), lang) for q, _ in forms))
                        for c, forms in ctor_forms.items()
                    },
                    "property": {p: ["self"] for p in func.get("property_reads") or []},
                }.get(kind, {})
                options: list[str | None] = list(quals.get(callee) or []) or [None]
                # #6266: a C++ constructor's bare initializer-list entry is a call only to a base class
                init_only = kind == "call" and bool(options) and all(q == INIT_LIST_QUALIFIER for q in options)
                # #10711: Solidity marks `new C(..)` and a constructor-header entry: only these run C's constructor
                runs_ctor = INIT_LIST_QUALIFIER in options
                if lang == "solidity" and runs_ctor and len(options) > 1:
                    options = [q for q in options if q != INIT_LIST_QUALIFIER]  # `new ns.C()` keeps its `ns`
                options = list(dict.fromkeys(None if q == INIT_LIST_QUALIFIER else q for q in options))
                if kind == "call" and lang in ("javascript", "typescript"):

                    def declares(cls: str, g: str = group, lg: str = lang) -> bool:
                        return _is_class(index, g, cls, lg)

                    kept = [
                        q
                        for q in options
                        if q is None or not _js_builtin_receiver(q, str(callee), receiver_types, caller, declares)
                    ]
                    if options and not kept:
                        continue
                    options = kept
                if kind == "call" and f"@param:{callee}" in receiver_types:
                    # #10709: the bare spelling calls the function's own parameter; only `x.cb()` can name a def
                    options = [q for q in options if q]
                    if not options:
                        # #11127: `const { add } = createAdder()`: the factory's own nested `add`
                        # `factory#member` after `const { add: plus } = createAdder()`: `plus` is the nested `add`
                        factory_expr, _, member = str(receiver_types.get(f"@factory:{callee}") or "").partition("#")
                        factory_qual, _, factory = factory_expr.rpartition(".")
                        if not factory or f"@param:{factory}" in receiver_types:
                            continue
                        found = index.get((group, _key(factory, lang)))
                        factory_step, factory_def = _resolve_one(
                            _visible_statics(found, caller, static_memo),
                            caller,
                            own_lineage if factory in main_defs else lineage,
                            factory_qual,
                            cache,
                            typed,
                            typed_scope,
                            qual_lineage,
                        )
                        if member.isdigit():
                            # `const [plus] = createAdder()`: what the factory's returned array holds at that place
                            at = int(member)
                            names = unit_returns.get((factory_def.path, factory_def.line), []) if factory_def else []
                            if at >= len(names) or not names[at]:
                                continue
                            member = names[at]
                        if member:
                            bucket = _visible_statics(index.get((group, _key(member, lang))), caller, static_memo)
                        if (
                            factory_step not in _FACTORY_STEPS
                            or factory_def is None
                            or factory_def.kind != "function"
                            or bucket is None
                        ):
                            continue
                        factory_end = unit_ends.get((factory_def.path, factory_def.line), 0)
                        returned = [
                            d
                            for d in bucket.all.defs
                            if d.path == factory_def.path
                            and d.kind == "function"
                            and factory_def.line < d.line <= factory_end
                        ]
                        if not returned:
                            continue
                        nested_def = min(returned, key=lambda d: d.line)
                        by_step[factory_step] += 1
                        lang_counts[RESOLUTION_OF_STEP[factory_step]] += 1
                        sites.append(
                            {
                                "src_path": src_path,
                                "src_name": caller_name,
                                "src_line": caller_line,
                                "src_synthetic": bool(func.get("is_synthetic_slice")),
                                "callee": callee,
                                "kind": kind,
                                "qualifier": "",
                                "step": factory_step,
                                "resolution": RESOLUTION_OF_STEP[factory_step],
                                "candidates": bucket.all.n_paths,
                                "dst_path": nested_def.path,
                                "dst_name": nested_def.name,
                                "dst_line": nested_def.line,
                                "dst_kind": nested_def.kind,
                                "dst_class_path": None,
                                "dst_class_name": None,
                            }
                        )
                        continue

                if lang == "zig":
                    # #10126: one row per (unit, callee): a `std` receiver gives no link and does not speak for the others
                    options = [q for q in options if not str(receiver_types.get(q) or q).startswith("std.")] or options

                js_imports: dict[str, str] = f.get("namespace_imports") or {}

                def _resolve_option(
                    q: str | None,
                    *,
                    _bucket: _Bucket | None = bucket,
                    _caller: _File = caller,
                    _lineage: list[str] = own_lineage if callee in main_defs else lineage,
                    _typed: dict[str, list[str]] = typed,
                    _typed_scope: dict[str, set[str]] = typed_scope,
                    _swift_parameters: frozenset[str] = swift_parameters,
                    _swift_aliases: dict[str, str] = swift_aliases,
                    _expr_chains: dict[str, list[str]] = expr_chains,
                    _callee: str = callee,
                    _kind: str = kind,
                    _group: str = group,
                    _lang: str = lang,
                    _js_imports: dict[str, str] = js_imports,
                    _receiver_types: dict[str, str] = receiver_types,
                    _where: _Cref | None = cref,
                    _chains: dict[str, str] = chains,
                    _qual_lineage: Callable[[str], list[str]] = qual_lineage,
                ) -> tuple[str, _Definition | None, str | None]:
                    if (
                        _lang in _NEW_MESSAGE_LANGS
                        and _kind == "call"
                        and (not q or q in ("self", "self.class"))
                        and _callee != "new"
                        and "::" not in _callee
                    ):
                        # #10123: a message to the caller's own object, from a class whose leaf two modules share
                        own = _self_member(index, _group, _bucket, _caller, _where, _lineage)
                        if own is not None:
                            return ("class" if own[0] else "none"), own[1], q
                    if _lang in _NEW_MESSAGE_LANGS and not q and _kind == "call" and "::" in _callee:
                        reopened = _reopened_class(index, _group, _bucket, _caller)
                        if reopened is not None:
                            return ("qualified" if reopened[0] else "none"), reopened[1], q
                    if _lang in _NEW_MESSAGE_LANGS and q:
                        # #10123: a same-named class is picked by the receiver's module path, not the nearest file
                        local = q in _chains
                        member = _scoped_member(index, _group, _bucket, _caller, _chains.get(q, q), _where, parents)
                        q = q.removeprefix("::")  # the root mark is read above only
                        if member is not None:
                            step_ = ("typed" if local else "qualified") if member[0] else "none"
                            return step_, member[1], q
                    if _lang in ("javascript", "typescript") and _kind == "call" and q and _caller.js_imports:
                        inline = q == "<expr>" and set(_expr_chains.get(_callee) or ()) == {_JS_INLINE_REQUIRE}

                        def _exported(wanted: str, g: str = _group, lg: str = _lang) -> list[_Definition]:
                            held = index.get((g, _key(wanted, lg)))
                            return held.all.defs if held else []

                        head = _JS_INLINE_REQUIRE if inline else q
                        if (renamed := _js_named_member(_exported, _caller, head, _callee)) is not None:
                            return renamed[0], renamed[1], q
                    if (
                        _lang in ("javascript", "typescript")
                        and q == "<expr>"
                        and _expr_chains.get(_callee)
                        and all(_js_node_io_chain(ch, _js_imports) for ch in _expr_chains[_callee])
                    ):
                        return "none", None, q  # #11127: chained on a Node call (`net.connect(80).once(`)
                    if q == "<expr>" and _kind == "call" and _expr_chains.get(_callee):
                        best: tuple[str, _Definition | None, str | None] = ("none", None, q)
                        if _lang == "zig":
                            results = [
                                _zig_type_member(
                                    ch,
                                    _bucket,
                                    index,
                                    _group,
                                    _caller,
                                    _lineage,
                                    cache,
                                    _typed,
                                    _typed_scope,
                                    static_memo,
                                    unit_ends,
                                )
                                for ch in _expr_chains[_callee]
                            ]
                            for hit in results:
                                if hit is not None and hit[1] is not None:
                                    return hit[0], hit[1], "<expr>"
                            if all(hit is not None for hit in results):
                                return "none", None, q  # the type is known and declares no such method
                        for ch in _expr_chains[_callee]:
                            ch_hit = _resolve_call_return_type(
                                ch,
                                index,
                                _group,
                                _lang,
                                _caller,
                                _lineage,
                                cache,
                                parents,
                                _typed,
                                _typed_scope,
                                static_memo,
                                class_alias_targets,
                            )
                            if ch_hit is not None:
                                ch_lineage, ch_scope = ch_hit
                                next_scope = (
                                    {**_typed_scope, "<chain>": ch_scope} if ch_scope is not None else _typed_scope
                                )
                                st, d = _resolve_one(
                                    _bucket,
                                    _caller,
                                    _lineage,
                                    "<chain>",
                                    cache,
                                    {**_typed, "<chain>": ch_lineage},
                                    next_scope,
                                )
                                if best[1] is None or _RANK[st] < _RANK[best[0]]:
                                    best = (st, d, "<expr>")
                        if best[1] is not None:
                            return best[0], best[1], best[2]
                        if (
                            _lang in ("javascript", "typescript")
                            and _callee in _JS_PROMISE_MEMBERS
                            and all(ch.endswith(")") for ch in _expr_chains[_callee])
                        ):
                            return "none", None, q  # #11127: an untyped result's `.then` is the promise's own
                        if _lang == "java" and all(
                            _java_jdk_chain(ch, _caller.java_imports) for ch in _expr_chains[_callee]
                        ):
                            return "none", None, q  # #10711: the JDK's result, not a repo method of the same name
                    if (
                        _lang == "kotlin"
                        and _kind == "call"
                        and q
                        and q != "<expr>"
                        and q not in _typed
                        and _bucket is not None
                    ):
                        ext_recv_t = str(_receiver_types.get(q) or "").rsplit(".", 1)[-1]
                        if ext_recv_t:
                            ext_defs = [
                                d
                                for d in _bucket.all.defs
                                if d.shape == EXTENSION_SHAPE
                                and d.ext_receiver == ext_recv_t
                                and (d.path == _caller.path or d.path in _caller.imported or d.pkg == _caller.pkg)
                            ]
                            if ext_defs:
                                same_f = [d for d in ext_defs if d.path == _caller.path]
                                pick_ext = (
                                    same_f[0]
                                    if same_f
                                    else (_nearest_of(ext_defs, _caller.parts) or min(ext_defs, key=lambda d: d.path))
                                )
                                return "typed", pick_ext, q
                    if q == CONVERSION_CALL_QUALIFIER:
                        # #10128: `operator T()` calls the caller's own class's (or a base's) `operator T` unit,
                        # never the class `T`, its constructor or another class's operator
                        ops = index.get((_group, _key("operator " + _callee, _lang)))
                        st, d = _resolve_one(ops, _caller, _lineage, None, cache)
                        return (st, d, q) if st in ("class", "receiver") else ("none", None, q)
                    if _lang == "zig" and _kind == "call" and q:
                        zig_hit = _zig_typed_member(
                            _receiver_types,
                            q,
                            _bucket,
                            index,
                            _group,
                            _caller,
                            _lineage,
                            cache,
                            _typed,
                            _typed_scope,
                            static_memo,
                            unit_ends,
                        )
                        if zig_hit is not None:
                            return "typed", zig_hit, q
                    external_base = (
                        _lang == "java"
                        and q == "this"
                        and any(not _is_class(index, _group, k, _lang) for k in _lineage[1:])
                    )
                    if _kind == "call" and not q and _callee in _caller.js_imports:

                        def _named(wanted: str, g: str = _group, lg: str = _lang) -> list[_Definition]:
                            held = index.get((g, _key(wanted, lg)))
                            return held.all.defs if held else []

                        if (imported_bare := _js_imported_bare(_named, _caller, _callee)) is not None:
                            return imported_bare[0], imported_bare[1], q
                    if _lang == "powershell" and q is not None:
                        if q:  # #10714: `Module\Name` reaches only that module's function
                            named = _ps_module_function(_bucket, q)
                            return ("qualified", named, q) if named else ("none", None, q)
                        q = None  # "" = the same name also run bare in this unit
                    written_q = _swift_aliases.get(q, q) if q else q
                    st, d = _resolve_one(
                        _bucket, _caller, _lineage, written_q, cache, _typed, _typed_scope, _qual_lineage, external_base
                    )
                    # #11127: a superclass outside the repo (`UITableViewController`) may inherit what an
                    # extension adds to a library type above it (`extension UIViewController`)
                    if (
                        st == "none"
                        and not q
                        and _lang == "swift"
                        and _kind == "call"
                        and _bucket is not None
                        and any(not _is_class(index, _group, k, _lang) for k in _lineage)
                    ):
                        added = [
                            m
                            for owner, held in _bucket.by_owner.items()
                            if owner in swift_owners and not _is_class(index, _group, owner, _lang)
                            for m in held
                        ]
                        if len(added) == 1:
                            return "unique", added[0], q
                    if (
                        d is not None
                        and _lang == "swift"
                        and _kind == "call"
                        and q
                        and q not in ("self", "super", "Self")
                        and st not in ("typed", "qualified", "class")
                        and not (q == "<expr>" and st == "file")  # `.count(min:)`: a leading-dot sibling
                        and _swift_library_receiver(
                            q,
                            _callee,
                            d,
                            _swift_aliases.get(q) or str(_receiver_types.get(q) or ""),
                            index,
                            _group,
                            parents,
                            swift_owners,
                            q in _swift_parameters,
                        )
                    ):
                        return "none", None, q
                    return st, d, q

                step, dst, used = _resolve_option(options[0])
                for q in options[1:]:
                    alt_step, alt_dst, alt_used = _resolve_option(q)
                    if _RANK[alt_step] < _RANK[step]:
                        step, dst, used = alt_step, alt_dst, alt_used
                if kind == "call" and dst is not None and dst.shape != EXTENSION_SHAPE and used and used not in typed:
                    recv_t = str(receiver_types.get(used) or "")
                    external_recv = False
                    if lang in ("javascript", "typescript"):
                        # #10711: `new PassThrough()` imported from outside, or a callback's `res` under
                        # `http.request(..)`: the package's object, whatever repo class has the method
                        origin = str(receiver_types.get(f"@from:{used}") or "")
                        file_imports: Any = f.get("namespace_imports") or {}
                        external_recv = (
                            _JS_IMPORT_NAME_PREFIX + recv_t in caller.aliases
                            or _js_node_io_head(origin, file_imports)
                            or _js_outside_namespace(used, receiver_types, caller, file_imports)
                        )
                    elif lang in ("csharp", "kotlin"):
                        # #8161 (PR 5): a receiver declared with a type the repo does not define (`BinaryReader _reader`,
                        # `PropertyInfo p`) or a keyword type (`char.IsWhiteSpace`) is a library object: only an
                        # extension method of the repo can answer it, never a repo method that shares the name.
                        external_recv = used in _CS_KEYWORD_TYPES or (
                            bool(recv_t) and not _is_class(index, group, recv_t, lang)
                        )
                    elif lang == "rust":
                        external_recv = bool(recv_t) and len(recv_t) > 1 and not _is_class(index, group, recv_t, lang)
                        impls = bucket.by_owner.get(_key(recv_t, lang)) if external_recv and bucket else None
                        if impls:  # #11127: `impl .. for str` in the repo: its method, not another type's
                            external_recv = False
                            step, dst = "typed", _nearest_of(impls, caller.parts) or min(impls, key=lambda d: d.path)
                    elif lang in ("java", "scala"):
                        external_recv = bool(recv_t) and not _is_class(index, group, recv_t, lang)
                    elif lang == "php":
                        external_recv = bool(recv_t) and (
                            not _is_class(index, group, recv_t, lang)
                            or _php_outside_use(index, group, receiver_types, used, caller)
                        )
                    elif lang == "dart":
                        external_recv = bool(recv_t) and not _is_class(index, group, recv_t, lang)
                        covering = (
                            [x for x in bucket.all.defs if x.shape == EXTENSION_SHAPE]
                            if (external_recv or used in library_fields) and bucket
                            else []
                        )
                        if len(covering) == 1:  # #11127: the repo's one extension of that name answers it
                            external_recv, step, dst = False, "typed", covering[0]
                            library_fields.pop(used, None)
                    elif lang in ("python", "embedded_python"):
                        # #10711/#10712: `sys.exit()`, or `done = threading.Event(); done.set()`
                        own = func.get("calls_out_receiver_types") or {}
                        external_recv = is_outside_receiver(
                            used, own, receiver_types, local_heads, outside
                        ) or is_outside_class_attribute(
                            used,
                            _lineage(used.split(".", 1)[0], group, lang, parents),
                            group,
                            repo_class_self_types,
                            local_heads,
                        )
                    elif lang == "cpp":
                        external_recv = recv_t.startswith("std::")
                    elif lang == "zig":
                        external_recv = recv_t.startswith("std.")  # #10126
                    elif lang == "go":
                        external_recv = (
                            used not in caller.aliases
                            and "." in recv_t
                            and recv_t.partition(".")[0] not in caller.aliases
                        )
                    if used in library_fields:
                        # Go's `type Users []User` is no class row, yet the repo's methods on it answer the call
                        impls = (
                            bucket.by_owner.get(_key(library_fields[used], lang)) if lang == "go" and bucket else None
                        )
                        if impls:
                            step, dst = "typed", _nearest_of(impls, caller.parts) or min(impls, key=lambda d: d.path)
                        else:
                            external_recv = True
                    if external_recv:
                        step, dst = "none", None
                if kind == "call" and callee in proven:
                    step, dst = proven[callee]
                facts = func.get("calls_out_receiver_types") or {}
                if (
                    lang == "ada"
                    and dst is not None
                    and step in ("import", "unique")
                    and qualifier_map.get(callee) == [""]
                ):
                    if ada_units.hidden(src_path, dst.path, callee, facts):
                        step, dst = "none", None
                elif lang == "cobol" and COBOL_AT + _key(callee, lang) in facts and bucket is not None:
                    # #10731: a paragraph name two sections hold, qualified or written inside one of them
                    line = int(facts[COBOL_AT + _key(callee, lang)])
                    step, dst = next(
                        (("file", d) for d in bucket.defs if (d.path, d.line) == (src_path, line)), (step, dst)
                    )
                by_name = kind in ("reference", "paren_call")
                if by_name and (step not in _REFERENCE_STEPS or dst is None or dst.kind != "function"):
                    continue  # a variable, a class, or a name the scope cannot see: no row
                if by_name and lang == "c" and step == "import" and _imported_definers(bucket, caller) > 1:
                    continue  # #9042: a C table entry two visible files define: which one links is not in the text
                if kind == "paren_call":
                    kind = "call"
                if kind in ("property", "reference") and dst is not None and dst.kind == "function":
                    getter = _property_getter(index, dst, group, lang) if step in ("class", "typed") else None
                    if kind == "reference" and getter is not None:
                        continue  # a property read in value position is the getter's call (below), no reference
                    if kind == "property":
                        if getter is None:
                            continue  # a data attribute (or a method read as a value: a `reference`)
                        dst, kind = getter, "call"
                elif kind == "property":
                    continue
                if (
                    kind in ("call", "reference")
                    and not used
                    and bucket is not None
                    and dst is not None
                    and dst.path == src_path
                    and caller_end > caller_line
                ):
                    # `wrapper(...)` / `return wrapper` inside a function that defines
                    # its own nested `wrapper`: that one, not the file's first.
                    nested = [
                        d
                        for d in bucket.all.defs
                        if d.path == src_path and d.kind == "function" and caller_line < d.line <= caller_end
                    ]
                    if nested and not (caller_line < dst.line <= caller_end):
                        dst = min(nested, key=lambda d: d.line)
                if (
                    kind in ("call", "reference")
                    and not used
                    and lang in _BLOCK_SCOPED_LANGS
                    and bucket is not None
                    and dst is not None
                    and dst.path == src_path
                    and dst.kind == "function"
                    and dst.owner_key is None
                    and not (caller_line < dst.line <= caller_end)
                ):
                    dst = _in_scope_same_file(bucket, src_path, caller_line) or dst
                if (
                    kind == "call"
                    and not used
                    and bucket is not None
                    and dst is not None
                    and dst.path == src_path
                    and dst.line == caller_line
                    and dst.name == caller_name
                    and bucket.free.defs
                    and lang not in ("csharp", "kotlin")
                ):
                    # #5628: a bare `f(` in `Scope::f` found the unit itself on the class rung; the
                    # detector keeps it because a free `f` (this file or another) may be the callee.
                    # If one resolves, that is the edge; if none does it stays recursion. #8161 (PR 5): not in
                    # Kotlin or C#, where the member shadows a top-level `f` (the detector keeps the call there
                    # for a sibling overload, not for a free function)
                    free_step, free_dst = _ladder(bucket.free, caller, False, cache)
                    if free_dst is not None:
                        step, dst = free_step, free_dst
                if (
                    kind == "call"
                    and dst is None
                    and not used
                    and callee == caller_name
                    and quals.get(callee) == [""]
                    and bucket is not None
                    and any(d.path == src_path and d.line == caller_line for d in bucket.defs)
                ):
                    # #8161: a Go method `f`'s bare `f(` with no free `f` to reach (a method is `member`-shaped,
                    # so no bare call reaches the unit itself): recursion through the name, as before (#5699)
                    recursive.append(callee)
                    continue
                # #10707: a Solidity header entry is a base constructor or a modifier (`lock(2)`), never a data member
                drop_init = init_only and lang != "solidity"
                if drop_init and str(callee) in (foreign_aliases or {}).get(src_path, ()):
                    recursive.append(callee)  # `: Base(n)` of `using Base = std::vector<T>`: the library's constructor
                    continue
                if (
                    drop_init
                    and str(callee) not in class_aliases
                    and not (bucket is not None and any(d.kind == "class" for d in bucket.defs))
                    and (dst is None or (dst.kind != "class" and dst.owner_key != _key(str(callee), lang)))
                ) or (
                    drop_init
                    and bucket is not None
                    and _init_entry_not_a_base(
                        bucket, str(callee), lang, src_path, caller.dir, imports, closures, step, class_aliases
                    )
                ):
                    recursive.append(callee)  # a data member `: type(t)`, not a call, whatever function shares its name
                    continue
                cls = None
                if dst is not None and dst.kind == "class":
                    # A constructor call reaches the class's constructor method.
                    # #10711: Solidity's `Helper(x)` / `Point(1)` converts or builds a value: no unit runs
                    if lang == "solidity" and kind == "call" and not runs_ctor:
                        continue
                    ctor = _constructor_of(index, dst, lang, imports=imports)
                    if ctor is not None:
                        cls, dst = dst, ctor
                if kind == "ctor" and (cls is None or dst is None):
                    continue  # not a repository class with a constructor of its own: no unit runs that we know
                if lang == "powershell" and dst is not None and dst.kind == "class":
                    continue  # #10710: a class without a constructor runs no unit, and a bare command never names one
                # #3835: a confident call to one of several overloads -> the overloads
                # its argument counts pick, each its own row; a count that cannot
                # choose leaves an ambiguous `overload` row (the first overload kept
                # as the guess), which is never an edge
                targets: list[tuple[str, _Definition | None]] = [(step, dst)]
                delegated = (func.get("calls_out_arities") or {}).get(callee) or []
                if lang == "kotlin" and callee == "constructor" and dst is not None and delegated:
                    # #12187: `: this(..)` that fits no other secondary constructor reaches the primary one,
                    # which is no unit of its own, so there is no edge to draw
                    others = [
                        d
                        for d in _overloads(index, dst, group, lang)
                        if not (d.path == src_path and d.line == caller_line)
                    ]
                    if not any(d.fits(int(n)) for d in others for n in delegated):
                        targets = []
                if (
                    targets
                    and kind in ("call", "ctor")
                    and lang in OVERLOAD_LANGS
                    and dst is not None
                    and dst.kind == "function"
                    and RESOLUTION_OF_STEP[step] in CONFIDENT_RESOLUTIONS
                ):
                    vis = (
                        ({src_path} | caller.imported)
                        if (lang == "cpp" and not dst.owner_key and step in ("file", "import"))
                        else None
                    )
                    overloads = _overloads(index, dst, group, lang, visible_paths=vis, src_path=src_path)
                    if (
                        len(overloads) > 1
                        and lang == "cpp"
                        and kind == "call"
                        and dst.owner_key
                        and any(d.is_const for d in overloads)
                        and any(not d.is_const for d in overloads)
                    ):
                        const_recvs = set(func.get("const_receivers") or ())
                        recv_key = used or "this"
                        const_match: list[_Definition] = []
                        if recv_key in const_recvs:
                            const_match = [d for d in overloads if d.is_const]
                        elif recv_key in typed or (recv_key == "this" and not func.get("is_const_method")):
                            const_match = [d for d in overloads if not d.is_const]
                        if const_match:
                            overloads = const_match
                            if len(overloads) == 1:
                                targets = [(step, overloads[0])]
                    if len(overloads) > 1 and lang == "cpp" and kind == "call":
                        cpp_arities = [int(a) for a in (func.get("calls_out_arities") or {}).get(callee) or []]
                        if cpp_arities and all(any(d.fits(a) for d in overloads) for a in cpp_arities):
                            arity_fits = [d for d in overloads if any(map(d.fits, cpp_arities))]
                            if arity_fits:
                                overloads = arity_fits
                                if len(overloads) == 1:
                                    targets = [
                                        (
                                            ("file" if overloads[0].path == src_path else "import")
                                            if vis is not None
                                            else step,
                                            overloads[0],
                                        )
                                    ]
                    if len(overloads) > 1 and lang == "cpp" and kind == "call":
                        a0s = (func.get("calls_out_arg0_kinds") or {}).get(callee)
                        if a0s and len(a0s) == 1:
                            ak = a0s[0]
                            if ak == "compiled_str" and any(d.arg0_kind == "compiled_str" for d in overloads):
                                overloads = [d for d in overloads if d.arg0_kind == "compiled_str"]
                                if len(overloads) == 1:
                                    targets = [
                                        (
                                            ("file" if overloads[0].path == src_path else "import")
                                            if vis is not None
                                            else step,
                                            overloads[0],
                                        )
                                    ]
                            elif (
                                ak == "str"
                                and any(d.arg0_kind == "str" for d in overloads)
                                and any(d.arg0_kind in ("non_str", "compiled_str", "compiled_fmt") for d in overloads)
                            ):
                                overloads = [d for d in overloads if d.arg0_kind == "str"]
                                if len(overloads) == 1:
                                    targets = [
                                        (
                                            ("file" if overloads[0].path == src_path else "import")
                                            if vis is not None
                                            else step,
                                            overloads[0],
                                        )
                                    ]
                    if len(overloads) > 1 and lang == "cpp" and kind == "call":
                        cws = (func.get("calls_out_char_widths") or {}).get(callee)
                        if cws and len(cws) == 1:
                            cw = cws[0]
                            excluded: tuple[str, ...] = ()
                            if cw == "wchar" and any(d.char_width == "wchar" for d in overloads):
                                excluded = ("narrow", "utf_wide")
                            elif cw == "utf_wide" and any(d.char_width == "utf_wide" for d in overloads):
                                excluded = ("narrow", "wchar")
                            elif cw == "narrow" and any(d.char_width == "narrow" for d in overloads):
                                excluded = ("wchar", "utf_wide")
                            if excluded and any(d.char_width in excluded for d in overloads):
                                narrowed = [d for d in overloads if d.char_width not in excluded]
                                if narrowed:
                                    overloads = narrowed
                                    if len(overloads) == 1:
                                        targets = [
                                            (
                                                ("file" if overloads[0].path == src_path else "import")
                                                if vis is not None
                                                else step,
                                                overloads[0],
                                            )
                                        ]
                    if (
                        len(overloads) > 1
                        and lang == "kotlin"
                        and kind == "call"
                        and len(options) == 1
                        and all(d.ext_receiver for d in overloads)
                    ):
                        recv_key = used or "this"
                        recv_t = str(receiver_types.get(recv_key) or "").rsplit(".", 1)[-1]
                        if recv_t:
                            ext_match = [d for d in overloads if d.ext_receiver == recv_t]
                            if ext_match:
                                overloads = ext_match
                                if len(overloads) == 1:
                                    targets = [(step, overloads[0])]
                    if len(overloads) > 1:
                        arities = (
                            list(dict.fromkeys(int(n) for _, n in ctor_forms.get(callee) or []))
                            if kind == "ctor"
                            else [int(a) for a in (func.get("calls_out_arities") or {}).get(callee) or []]
                        )
                        raw_arg_types = (func.get("calls_out_arg_types") or {}).get(callee)
                        if raw_arg_types and any(
                            a.startswith("@") or "=@" in a for site_t in raw_arg_types for a in site_t
                        ):
                            resolved_arg_types: list[list[str]] = []
                            for site_t in raw_arg_types:
                                row_t: list[str] = []
                                for a in site_t:
                                    if a.startswith("@"):
                                        rn = _resolve_call_return_name(
                                            a[1:],
                                            index,
                                            group,
                                            lang,
                                            caller,
                                            lineage,
                                            cache,
                                            parents,
                                            typed,
                                            typed_scope,
                                            static_memo,
                                            class_alias_targets,
                                        )
                                        row_t.append(rn or "")
                                    elif "=@" in a:
                                        lbl, _, expr = a.partition("=@")
                                        rn = _resolve_call_return_name(
                                            expr,
                                            index,
                                            group,
                                            lang,
                                            caller,
                                            lineage,
                                            cache,
                                            parents,
                                            typed,
                                            typed_scope,
                                            static_memo,
                                            class_alias_targets,
                                        )
                                        row_t.append(f"{lbl}={rn or ''}")
                                    else:
                                        row_t.append(a)
                                resolved_arg_types.append(row_t)
                            raw_arg_types = resolved_arg_types
                        if lang == "cpp" and class_alias_targets and raw_arg_types:
                            # #9328: an argument typed by an alias (`memory_buffer`) is its target class
                            # (`basic_memory_buffer`), so partial ordering can pick the specific overload
                            raw_arg_types = [
                                [
                                    (
                                        f"{a.partition('=')[0]}={class_alias_targets.get(a.partition('=')[2], a.partition('=')[2])}"
                                        if "=" in a
                                        else class_alias_targets.get(a, a)
                                    )
                                    for a in site_t
                                ]
                                for site_t in raw_arg_types
                            ]
                        picked, ambiguous = _choose_overloads(
                            overloads,
                            arities,
                            raw_arg_types,
                            _java_subtype(index, parents, group, lang),
                            lang,
                            class_alias_targets if lang == "cpp" else None,
                        )
                        targets = [
                            (("file" if d.path == src_path else "import") if vis is not None else step, d)
                            for d in picked
                        ]
                        if ambiguous:
                            # #8161 (J2): the guess is an overload the call's argument count fits, when one does
                            fits = [d for d in [dst, *overloads] if d not in picked and any(map(d.fits, arities))]
                            non_self = [d for d in fits if not (d.path == src_path and d.line == caller_line)]
                            pool = non_self or fits
                            guess = pool[0] if pool else (dst if dst not in picked else overloads[0])
                            targets.append(("overload", guess))
                for step, dst in targets:
                    if (
                        step != "overload"
                        and dst is not None
                        and dst.path == src_path
                        and dst.line == caller_line
                        and dst.name == caller_name
                    ):
                        # recursion through a qualified name (`Foo::bar` calling `bar`); a bare call
                        # that reaches only the unit itself is not a call (#3327, #5628); only where the
                        # detector recorded the bare qualifier (a shell `md5` is a binary, not recursion);
                        # #3772: an overload language's detector keeps a bare self-name call, and a count
                        # that picks only the unit itself is its recursion
                        if (
                            kind == "call"
                            and (callee != caller_name or lang in BARE_CALL_SKIPS_METHODS or lang in OVERLOAD_LANGS)
                            and len(targets) == 1
                            and quals.get(callee) == [""]
                        ):
                            recursive.append(callee)
                        continue
                    if (
                        kind == "call"
                        and lang in C_MODULE_LANGS
                        and caller_name == "__global_context__"
                        and func.get("is_synthetic_slice")
                        and not (step == "none" and callee in c_macro_index and not used)
                    ):
                        # #11127: nothing runs at C file scope, so its only calls are macro invocations
                        continue
                    if (
                        step == "none"
                        and kind == "call"
                        and lang in ("c", "cpp")
                        and not used
                        and callee in c_macro_index
                    ):
                        # #11876: local macro call — label as kind='macro' instead of external
                        m_defs = c_macro_index[callee]
                        same_file = [d for d in m_defs if d[0] == src_path]
                        if same_file:
                            m_step, m_dst = "file", same_file[0]
                        else:
                            visible_headers = caller.includes or caller.imported
                            in_imports = [d for d in m_defs if d[0] in visible_headers]
                            if len(in_imports) == 1:
                                m_step, m_dst = "import", in_imports[0]
                            elif len(m_defs) == 1:
                                m_step, m_dst = "unique", m_defs[0]
                            else:
                                m_step, m_dst = "tie", None
                        macros[m_step] += 1
                        sites.append(
                            {
                                "src_path": src_path,
                                "src_name": caller_name,
                                "src_line": caller_line,
                                "src_synthetic": bool(func.get("is_synthetic_slice")),
                                "callee": callee,
                                "kind": "macro",
                                "qualifier": used,
                                "step": m_step,
                                "resolution": RESOLUTION_OF_STEP[m_step],
                                "candidates": len(m_defs),
                                "dst_path": m_dst[0] if m_dst else None,
                                "dst_name": callee,
                                "dst_line": m_dst[1] if m_dst else None,
                                "dst_kind": "macro",
                                "dst_class_path": None,
                                "dst_class_name": None,
                            }
                        )
                        continue
                    resolution = RESOLUTION_OF_STEP[step]
                    if kind == "call":
                        by_step[step] += 1
                        lang_counts[resolution] += 1
                    elif kind == "decorator":
                        decorators[step] += 1
                    elif kind == "reference":
                        references[step] += 1
                    elif kind == "ctor":
                        ctors[step] += 1
                    else:
                        transfers[step] += 1
                    site: dict[str, Any] = {
                        "src_path": src_path,
                        "src_name": caller_name,
                        "src_line": caller_line,
                        "src_synthetic": bool(func.get("is_synthetic_slice")),
                        # #10123: a path-qualified construction is recorded under the class's own name
                        "callee": _leaf(callee)[0] if lang in _NEW_MESSAGE_LANGS and "::" in callee else callee,
                        "kind": kind,
                        "qualifier": used,
                        "step": step,
                        "resolution": resolution,
                        "candidates": bucket.all.n_paths if bucket else 0,
                        "dst_path": dst.path if dst else None,
                        "dst_name": dst.name if dst else None,
                        "dst_line": dst.line if dst else None,
                        "dst_kind": dst.kind if dst else None,
                        # the class a constructor call named, when dst is its constructor
                        "dst_class_path": cls.path if cls else None,
                        "dst_class_name": cls.name if cls else None,
                    }
                    if step == "tie" and kind == "call" and lang in VARIANT_LANGS and bucket is not None:
                        # #8161: the tie stays an ambiguous row; each candidate is a `variant` edge
                        variants = _variants(bucket.free if used == "" else bucket.all)
                        if len(variants) > 1:
                            site["variants"] = variants
                    sites.append(site)
            if recursive:
                func["calls_out_to"] = [c for c in func["calls_out_to"] if c not in recursive]
                for gone in recursive:
                    qualifier_map.pop(gone, None)
                    (func.get("calls_out_arities") or {}).pop(gone, None)
                    (func.get("calls_out_arg_types") or {}).pop(gone, None)
            # the marker is for this pass only: a kept base-class entry reads as the plain call it is
            for callee_quals in qualifier_map.values():
                if INIT_LIST_QUALIFIER in callee_quals:
                    callee_quals[:] = list(dict.fromkeys("" if q == INIT_LIST_QUALIFIER else q for q in callee_quals))

    _attach_c_dispatch(parsed_files, sites)
    by_resolution: Counter[str] = Counter()
    for step, n in by_step.items():
        by_resolution[RESOLUTION_OF_STEP[step]] += n
    stats = {
        "by_step": dict(by_step),
        "by_resolution": dict(by_resolution),
        "by_language": {lang: dict(c) for lang, c in sorted(by_lang.items()) if c},
        "transfers_by_step": dict(transfers),
        "ctors_by_step": dict(ctors),
        "decorators_by_step": dict(decorators),
        "references_by_step": dict(references),
        "macros_by_step": dict(macros),
    }
    return sites, stats


def _attach_c_dispatch(parsed_files: list[dict[str, Any]], sites: list[dict[str, Any]]) -> None:
    """#9042 (S3): give each C call through a struct member the implementations bound to (struct type, field).

    `site["dispatch"]` lists them with the binding's file and line. They are candidates, never an edge: the site's
    step, destination and the rates are untouched. The receiver's type is read from the facts
    `gitgalaxy/core/c_pointer_calls.py` records, for a plain receiver only (not `a->b->f()`), and matches a binding
    by the type as written; a type two files define is unknown.
    A binding counts only when its file has a resolved `reference` row for the name, which says which function it
    is (a constant, a variable or an invisible namesake has none)."""
    c_files = [f for f in parsed_files if str(f.get("lang_id", "")).lower() == "c"]
    definers: dict[str, set[str]] = {}
    for f in c_files:
        for unit in f.get("functions", []) or []:
            for key in unit.get("calls_out_receiver_types") or {}:
                if key.startswith("@struct:"):
                    definers.setdefault(key[len("@struct:") :], set()).add(str(f.get("path", "")))

    def settled(written: str | None) -> str | None:
        return None if not written or len(definers.get(written, ())) > 1 else written

    targets = {
        (s["src_path"], s["callee"]): (s["dst_path"], s["dst_name"], s["dst_line"])
        for s in sites
        if s["kind"] == "reference" and s["dst_path"]
    }
    bound: dict[tuple[str, str], dict[tuple[str, str, int], tuple[str, int]]] = {}
    units: dict[tuple[str, str, int], dict[str, Any]] = {}
    for f in c_files:
        path = str(f.get("path", ""))
        for unit in f.get("functions", []) or []:
            units[(path, str(unit.get("name") or ""), int(unit.get("start_line", 0) or 0))] = unit
            for b in unit.get("fptr_bindings") or []:
                owner = settled(b.get("struct_type"))
                target = targets.get((path, b["implementation"]))
                if owner and target:
                    bound.setdefault((owner, b["field"]), {}).setdefault(target, (path, int(b.get("line", 0) or 0)))
    if not bound:
        return

    for site in sites:
        unit_ = units.get((site["src_path"], site["src_name"], site["src_line"]))
        if unit_ is None or site["kind"] != "call":
            continue
        received = unit_.get("calls_out_receiver_types") or {}
        found: dict[tuple[str, str, int], dict[str, Any]] = {}
        for qualifier in (unit_.get("calls_out_qualifiers") or {}).get(site["callee"], []):
            owner = settled(received.get(f"@recv:{qualifier}"))
            if not owner:
                continue
            for (path, name, line), (binding_path, binding_line) in bound.get((owner, site["callee"]), {}).items():
                found.setdefault(
                    (path, name, line),
                    {
                        "struct_type": owner,
                        "dst_path": path,
                        "dst_name": name,
                        "dst_line": line,
                        "binding_path": binding_path,
                        "binding_line": binding_line,
                    },
                )
        if found:
            site["dispatch"] = [found[key] for key in sorted(found)]


# A reference is kept only when the name is in scope for certain: the caller's
# class, a qualified or typed receiver, its own file or a file it imports.
# `unique` is not enough -- a local variable named like the repository's one
# function of that name is still a variable.
_REFERENCE_STEPS = frozenset({"class", "qualified", "typed", "file", "import"})

RESOLUTION_CLASSES = ("scoped", "unique", "ambiguous", "external")

# Stated wherever a rate is shown (#3331): the rate is the resolver's confidence,
# not its accuracy -- #3332 measures correctness.
RATE_CAVEAT = (
    "A high scoped/unique share means the resolver made a confident choice, not that the choice "
    "was correct; resolution accuracy is measured separately (gitgalaxy#3332)."
)


def _rate_row(language: str, counts: dict[str, int]) -> dict[str, Any]:
    scoped = int(counts.get("scoped", 0))
    unique = int(counts.get("unique", 0))
    ambiguous = int(counts.get("ambiguous", 0))
    external = int(counts.get("external", 0))
    return {
        "language": language,
        "scoped": scoped,
        "unique": unique,
        "ambiguous": ambiguous,
        "external": external,
        "total": scoped + unique + ambiguous + external,
    }


def resolution_rates(stats: dict[str, Any]) -> list[dict[str, Any]]:
    """#3331: per-language rows plus a repository row (`language` '*'), each with
    the count of (caller, callee) pairs in every resolution class and their total.
    Languages with no pairs are omitted; an empty repository gives no rows."""
    rows = [_rate_row(lang, counts) for lang, counts in sorted((stats.get("by_language") or {}).items())]
    rows = [r for r in rows if r["total"]]
    if rows:
        repo = Counter[str]()
        for r in rows:
            for c in RESOLUTION_CLASSES:
                repo[c] += r[c]
        rows.insert(0, _rate_row("*", repo))
    return rows


def confident_file_pairs(sites: list[dict[str, Any]]) -> dict[tuple[str, str], int]:
    """#3333: (caller file, callee file) -> how many calling functions link to
    it confidently (scoped/unique), across files only. What the dependency
    graph adds as call edges. A constructor call that reached a class counts:
    the caller depends on the class's file either way."""
    pairs: Counter[tuple[str, str]] = Counter()
    for s in sites:
        dst = s.get("dst_path")
        # #3362: a transfer (COBOL GO TO) never joins the file graph.
        if s.get("kind", "call") != "call":
            continue
        # #8161 (J2): an `overload` row names the right FILE (every candidate overload is in it, on one class),
        # only the overload is unknown: it joins the file graph, never the function graph
        confident_file = s.get("resolution") in CONFIDENT_RESOLUTIONS or s.get("step") == "overload"
        if dst and confident_file and dst != s.get("src_path"):
            pairs[(s.get("src_path", ""), dst)] += 1
    return dict(pairs)
