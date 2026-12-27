"""Go calls a flat regex cannot name: import-bound packages and method calls on typed values (#9810, #9815, #9821, #9827,
#9916-#9929).

Go's family rules are vocabularies of package-qualified spellings (`fmt.Println`, `time.Sleep`, `reflect.ValueOf`). Three
shapes lie outside them, and this module resolves each from the file's own declarations instead of from a spelling:

* a package imported under another name (`import f "fmt"`, `import r "reflect"`, `import pg "github.com/jackc/pgx/v5"`):
  `f.Println(x)` is `fmt.Println(x)`. Every renaming import of the file is bound to its package (the last non-version
  path segment), whatever the package; the call `alias.Name(...)` is then read by each vocabulary family's own rule as
  `package.Name(...)`;
* a method call on a value whose type only a declaration shows: `t.In(loc)` on a `time.Time`, `v.NumField()` on a
  `reflect.Value`, `wg.Wait()` on a `sync.WaitGroup`, `db.Query(q)` on a `*sql.DB`, `t.Errorf(..)` on a `*testing.T`,
  `c.hits.Add(1)` on an `atomic.Int64` field, `l.Info(..)` or `l.Fatal(..)` on a `*zap.Logger`, `re.Match(b)` on a
  `*regexp.Regexp`;
* a conversion to a type the same file declares (`Celsius(f)`, `Handler(fn)`): owner ruling Q21, 2026-12-02.

A value is bound to a kind by a declaration of its type (a parameter, a `var`, a struct field: `t time.Time`,
`wg *sync.WaitGroup`, `hits atomic.Int64`) or by an assignment from a constructor of the kind (`now := time.Now()`,
`wg := &sync.WaitGroup{}`, `re := regexp.MustCompile(p)`) or from a deriving method of a bound value (`f := v.Field(i)`,
`tx, err := db.Begin()`). Scope: a parameter or local binds inside its top-level function; a struct field binds file-wide
as the last selector (`e.Created.Format(..)`, `s.db.Query(..)`; a field name that another struct of the file declares
with a different type is dropped as ambiguous); a package-level `var` binds file-wide by bare name. A package's local
name is the file's import alias for it, or its default name when the file does not rename it.

A kind's vocabulary is the package's complete method set for the family: each table below says which methods the
family's contract counts and which it leaves out. Two texts are read: `code` (strings intact, for the import lines'
path strings) and `safe` (the same length, string and comment content blanked, for every call match). Bounded and
linear: every pattern uses disjoint character classes, a call's closing paren is found by one bounded walk.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass, field
from typing import Any

# ---- imports -------------------------------------------------------------------------------------------------------

_IMPORT_SPEC = re.compile(r'(?m)^[ \t]*(?:import[ \t]+)?([A-Za-z_]\w*)[ \t]+"([\w./~+-]{1,200})"[ \t]*(?://[^\n]*)?$')
_PREFILTER_IMPORT = re.compile(r"\bimport\b")
_VERSION_SEGMENT = re.compile(r"v\d+")
_DOTTED_VERSION = re.compile(r"\.v\d+$")


def package_name(path: str) -> str:
    """The package name an import path declares by convention: the last path segment, past a `/vN` major-version
    segment and without a `.vN` suffix (`github.com/jackc/pgx/v5` -> `pgx`, `gopkg.in/yaml.v3` -> `yaml`)."""
    parts = path.split("/")
    name = parts[-1]
    if _VERSION_SEGMENT.fullmatch(name) and len(parts) > 1:
        name = parts[-2]
    return _DOTTED_VERSION.sub("", name)


def import_paths(code: str) -> dict[str, str]:
    """Local alias -> import path for every renaming import of `code` (any package; `_` binds nothing)."""
    if not _PREFILTER_IMPORT.search(code):
        return {}
    out: dict[str, str] = {}
    for m in _IMPORT_SPEC.finditer(code):
        alias, path = m.group(1), m.group(2)
        if alias != "_":
            out[alias] = path
    return out


def alias_bindings(code: str) -> dict[str, str]:
    """Local alias -> package name for the renaming imports of `code`, whatever the package (#9810)."""
    return {a: package_name(p) for a, p in import_paths(code).items() if a != package_name(p)}


# every family whose rule is (in part) a vocabulary of `package.Name` spellings: a call through an alias is probed
# against each of them as `package.Name(`; a rule that does not name the package does not match, nothing is counted
ALIAS_FAMILIES = (
    "debug_prints",
    "io",
    "thread_sleeps",
    "time_date_logic",
    "regex_execution",
    "panics_and_aborts",
    "telemetry",
    "high_risk_execution",
    "reflection_metaprogramming",
    "serialization_parsing",
    "scientific",
    "comprehensions",
    "ipc_rpc_bridges",
    "auth_middleware",
    "explicit_casts",
    "sync_locks",
    "concurrency",
    "cleanup",
    "state_mutation",
    "memory_alloc",
    "pointers",
    "test",
    "test_skip",
    "globals",
)


def _alias_hits(code: str, safe: str, rules: dict[str, Any]) -> dict[str, list[tuple[int, int]]]:
    hits: dict[str, list[tuple[int, int]]] = {}
    for alias, pkg in alias_bindings(code).items():
        call = re.compile(r"(?<![\w.])" + re.escape(alias) + r"\.([A-Za-z_]\w*)")
        for m in call.finditer(safe):
            probe = pkg + "." + m.group(1) + safe[m.end() : m.end() + 40]
            for fam in ALIAS_FAMILIES:
                rule = rules.get(fam)
                if rule is None:
                    continue
                pm = rule.match(probe)
                if pm is not None and pm.end() > len(pkg):
                    hits.setdefault(fam, []).append((m.start(), m.end()))
    return hits


# ---- typed values: the vocabularies --------------------------------------------------------------------------------

_LOG_LEVEL = re.compile(
    r"(?:Debug|Info|Warn|Warning|Error|Trace|Print|Notice)(?:f|ln|w)?(?:Context)?|Log(?:Attrs|f|ln)?"
)
# regexp.Regexp: every evaluating method (Longest, Copy, Expand, String, NumSubexp ... evaluate nothing)
_REGEXP_METHODS = frozenset(
    {
        "Match",
        "MatchString",
        "MatchReader",
        "Find",
        "FindAll",
        "FindAllIndex",
        "FindAllString",
        "FindAllStringIndex",
        "FindAllStringSubmatch",
        "FindAllStringSubmatchIndex",
        "FindAllSubmatch",
        "FindAllSubmatchIndex",
        "FindIndex",
        "FindReaderIndex",
        "FindReaderSubmatchIndex",
        "FindString",
        "FindStringIndex",
        "FindStringSubmatch",
        "FindStringSubmatchIndex",
        "FindSubmatch",
        "FindSubmatchIndex",
        "ReplaceAll",
        "ReplaceAllFunc",
        "ReplaceAllLiteral",
        "ReplaceAllLiteralString",
        "ReplaceAllString",
        "ReplaceAllStringFunc",
        "Split",
    }
)
# database/sql: every call that sends a statement, opens or ends a transaction, or probes the connection. The cursor
# types (Rows, Row) only read what a counted Query / QueryRow call already fetched, so they carry no vocabulary.
_SQL_STATEMENT = frozenset(
    {"Exec", "ExecContext", "Query", "QueryContext", "QueryRow", "QueryRowContext", "Prepare", "PrepareContext"}
)
_SQL_DB = _SQL_STATEMENT | {"Begin", "BeginTx", "Ping", "PingContext", "Conn"}
_SQL_TX = _SQL_STATEMENT | {"Commit", "Rollback", "Stmt", "StmtContext"}
_SQL_CONN = _SQL_STATEMENT | {"BeginTx", "PingContext", "Raw"}
# sync/atomic typed values (Int32 .. Pointer[T], Value): every method; the writes are also state_mutation's
_ATOMIC_ALL = frozenset({"Add", "And", "Or", "CompareAndSwap", "Load", "Store", "Swap"})
_ATOMIC_WRITES = frozenset({"Add", "And", "Or", "CompareAndSwap", "Store", "Swap"})
# testing.T / B / F / TB (not M: `m.Run()` in TestMain is the harness entry the declaration already counts): a failing
# assertion, a case declaration (Run, Fuzz, the fuzz seed Add) and a fixture. Logging, skipping (test_skip's), timing and introspection calls do not engage the framework.
_TESTING = frozenset(
    {
        "Error",
        "Errorf",
        "Fatal",
        "Fatalf",
        "Fail",
        "FailNow",
        "Run",
        "Fuzz",
        "Add",
        "Cleanup",
        "Setenv",
        "TempDir",
        "Chdir",
    }
)
# the calls on a testing value that stop the running test whatever happened before (panics_and_aborts, ruling 2026-12-11).
# Error / Errorf / Fail let the test go on; SkipNow and the Skips are test_skip's
_TESTING_FATAL = frozenset({"Fatal", "Fatalf", "FailNow"})
# a logger's calls that end the process or panic (zap, logrus, zerolog; zap's DPanic panics only in development)
_LOGGER_FATAL = re.compile(r"(?:Fatal|Panic)(?:f|ln|w)?")
# time.Time: arithmetic, formatting, a zone call, an epoch conversion, a derived calendar position. A plain field read
# (Year, Month, Day, Hour, Minute, Second, Nanosecond, Date, Clock), a comparison and String are not.
_TIME_METHODS = frozenset(
    {
        "Add",
        "AddDate",
        "Sub",
        "Truncate",
        "Round",
        "Format",
        "AppendFormat",
        "In",
        "UTC",
        "Local",
        "Zone",
        "ZoneBounds",
        "IsDST",
        "Unix",
        "UnixMilli",
        "UnixMicro",
        "UnixNano",
        "Weekday",
        "YearDay",
        "ISOWeek",
    }
)
_TIME_DERIVE = dict.fromkeys(("Add", "AddDate", "In", "Truncate", "Round", "UTC", "Local"), "time.Time")
_TIME_DERIVE["Sub"] = "time.Duration"
_REFLECT_DERIVE = dict.fromkeys(
    (
        "Field",
        "FieldByName",
        "FieldByNameFunc",
        "FieldByIndex",
        "Elem",
        "Index",
        "MapIndex",
        "Method",
        "MethodByName",
        "Addr",
        "Type",
        "Slice",
        "Slice3",
        "Convert",
        "In",
        "Out",
        "Key",
    ),
    "reflect.Value",
)
_LOGGER_DERIVE = dict.fromkeys(
    (
        "With",
        "WithField",
        "WithFields",
        "WithError",
        "WithContext",
        "WithGroup",
        "WithLazy",
        "WithOptions",
        "WithTime",
        "Named",
        "Sugar",
        "Desugar",
    ),
    "logger",
)
_LOGGER_TYPES = re.compile(r"\A\w*(?:Logger|Entry|Event)")
# the name is the whole word holding `logger`: found by a lookahead, then read once (#3641)
_LOGGER_NAME = re.compile(r"(?<![\w])(?:[A-Za-z_]\w*+\.)*((?=[Ll]ogger|[A-Za-z_]\w*?[Ll]ogger)\w++)(?=[ \t]*\.)")


@dataclass(frozen=True)
class _Pkg:
    """Packages the typed values come from: their import paths and the names a file that does not rename them uses."""

    paths: tuple[str, ...]
    defaults: tuple[str, ...]


@dataclass(frozen=True)
class _Kind:
    """A type of value: where it comes from, how it is made, which of its methods each family counts and what a method
    returns (`derive`: method -> kind name; a method not listed returns something else, which ends the chain)."""

    name: str
    pkg: str
    types: frozenset[str] | re.Pattern[str]
    funcs: dict[str, str] = field(default_factory=dict)  # package function -> name of the kind it returns
    any_func: bool = False  # every exported package function makes this kind (reflect)
    methods: dict[str, frozenset[str] | re.Pattern[str] | None] = field(default_factory=dict)  # family -> methods
    derive: dict[str, str] = field(default_factory=dict)
    name_re: re.Pattern[str] | None = None  # a receiver named like the kind (a `...Logger` field) binds it

    def is_type(self, name: str) -> bool:
        if isinstance(self.types, frozenset):
            return name in self.types
        return bool(self.types.fullmatch(name))

    def counts(self, family: str, method: str) -> bool:
        spec = self.methods[family]
        if spec is None:
            return True
        if isinstance(spec, frozenset):
            return method in spec
        return bool(spec.fullmatch(method))


_PKGS: dict[str, _Pkg] = {
    "time": _Pkg(("time",), ("time",)),
    "reflect": _Pkg(("reflect",), ("reflect",)),
    "sql": _Pkg(("database/sql",), ("sql",)),
    "sync": _Pkg(("sync",), ("sync",)),
    "atomic": _Pkg(("sync/atomic",), ("atomic",)),
    "errgroup": _Pkg(("golang.org/x/sync/errgroup",), ("errgroup",)),
    "testing": _Pkg(("testing",), ("testing",)),
    "regexp": _Pkg(("regexp",), ("regexp",)),
    "json": _Pkg(("encoding/json", "github.com/goccy/go-json"), ("json",)),
    "xml": _Pkg(("encoding/xml",), ("xml",)),
    "gob": _Pkg(("encoding/gob",), ("gob",)),
    "yaml": _Pkg(("gopkg.in/yaml.v2", "gopkg.in/yaml.v3", "sigs.k8s.io/yaml"), ("yaml",)),
    "csv": _Pkg(("encoding/csv",), ("csv",)),
    "html": _Pkg(("golang.org/x/net/html",), ("html",)),
    "logging": _Pkg(
        ("go.uber.org/zap", "github.com/sirupsen/logrus", "github.com/rs/zerolog", "log/slog", "golang.org/x/exp/slog"),
        ("zap", "logrus", "zerolog", "slog"),
    ),
}
_ALL_PATHS = frozenset(p for pkg in _PKGS.values() for p in pkg.paths)

_KIND_LIST: tuple[_Kind, ...] = (
    _Kind(
        "time.Time",
        "time",
        frozenset({"Time"}),
        {
            "Now": "time.Time",
            "Parse": "time.Time",
            "ParseInLocation": "time.Time",
            "Date": "time.Time",
            "Unix": "time.Time",
            "UnixMilli": "time.Time",
            "UnixMicro": "time.Time",
            "Since": "time.Duration",
            "Until": "time.Duration",
            "ParseDuration": "time.Duration",
        },
        methods={"time_date_logic": _TIME_METHODS},
        derive=_TIME_DERIVE,
    ),
    _Kind(
        "time.Duration",
        "time",
        frozenset({"Duration"}),
        methods={"time_date_logic": frozenset({"Round", "Truncate", "Abs"})},
        derive={"Round": "time.Duration", "Truncate": "time.Duration", "Abs": "time.Duration"},
    ),
    _Kind(
        "reflect.Value",
        "reflect",
        frozenset({"Value", "Type", "StructField", "Method"}),
        any_func=True,
        methods={"reflection_metaprogramming": None},
        derive=_REFLECT_DERIVE,
    ),
    _Kind(
        "sql.DB",
        "sql",
        frozenset({"DB"}),
        {"Open": "sql.DB", "OpenDB": "sql.DB"},
        methods={"io": _SQL_DB},
        derive={
            "Begin": "sql.Tx",
            "BeginTx": "sql.Tx",
            "Conn": "sql.Conn",
            "Prepare": "sql.Stmt",
            "PrepareContext": "sql.Stmt",
        },
    ),
    _Kind(
        "sql.Tx",
        "sql",
        frozenset({"Tx"}),
        methods={"io": _SQL_TX},
        derive={"Prepare": "sql.Stmt", "PrepareContext": "sql.Stmt", "Stmt": "sql.Stmt", "StmtContext": "sql.Stmt"},
    ),
    _Kind("sql.Stmt", "sql", frozenset({"Stmt"}), methods={"io": _SQL_STATEMENT}),
    _Kind(
        "sql.Conn",
        "sql",
        frozenset({"Conn"}),
        methods={"io": _SQL_CONN},
        derive={"BeginTx": "sql.Tx", "PrepareContext": "sql.Stmt"},
    ),
    _Kind("sync.WaitGroup", "sync", frozenset({"WaitGroup"}), methods={"concurrency": frozenset({"Wait"})}),
    _Kind(
        "errgroup.Group",
        "errgroup",
        frozenset({"Group"}),
        {"WithContext": "errgroup.Group"},
        methods={"concurrency": frozenset({"Wait", "TryGo"})},
    ),
    _Kind(
        "atomic.Value",
        "atomic",
        frozenset({"Int32", "Int64", "Uint32", "Uint64", "Uintptr", "Bool", "Pointer", "Value"}),
        methods={"sync_locks": _ATOMIC_ALL, "state_mutation": _ATOMIC_WRITES},
    ),
    _Kind(
        "testing.T",
        "testing",
        frozenset({"T", "B", "F", "TB"}),
        methods={"test": _TESTING, "panics_and_aborts": _TESTING_FATAL},
    ),
    _Kind(
        "regexp.Regexp",
        "regexp",
        frozenset({"Regexp"}),
        {
            "Compile": "regexp.Regexp",
            "MustCompile": "regexp.Regexp",
            "CompilePOSIX": "regexp.Regexp",
            "MustCompilePOSIX": "regexp.Regexp",
        },
        methods={"regex_execution": _REGEXP_METHODS},
    ),
    _Kind(
        "logger",
        "logging",
        _LOGGER_TYPES,
        dict.fromkeys(
            (
                "L",
                "S",
                "New",
                "NewNop",
                "NewExample",
                "NewProduction",
                "NewDevelopment",
                "Must",
                "StandardLogger",
                "WithField",
                "WithFields",
                "WithError",
                "WithContext",
                "WithTime",
                "Default",
                "With",
                "Nop",
            ),
            "logger",
        ),
        methods={"telemetry": _LOG_LEVEL, "panics_and_aborts": _LOGGER_FATAL},
        derive=_LOGGER_DERIVE,
        name_re=_LOGGER_NAME,
    ),
)


def _codec(pkg: str, type_name: str, *methods: str) -> _Kind:
    """A decoder / encoder / reader of a structured format (#12209): building one reads and writes nothing, so only its
    `methods` count. Its constructor is the package's `New<Type>`."""
    name = f"{pkg}.{type_name}"
    return _Kind(
        name,
        pkg,
        frozenset({type_name}),
        {"New" + type_name: name},
        methods={"serialization_parsing": frozenset(methods)},
    )


_KIND_LIST += (
    _codec("json", "Decoder", "Decode", "Token"),
    _codec("json", "Encoder", "Encode"),
    _codec("xml", "Decoder", "Decode", "DecodeElement", "Token", "RawToken"),
    _codec("xml", "Encoder", "Encode", "EncodeElement", "EncodeToken"),
    _codec("gob", "Decoder", "Decode", "DecodeValue"),
    _codec("gob", "Encoder", "Encode", "EncodeValue"),
    _codec("yaml", "Decoder", "Decode"),
    _codec("yaml", "Encoder", "Encode"),
    _codec("csv", "Reader", "Read", "ReadAll"),
    _codec("csv", "Writer", "Write", "WriteAll"),
    _codec("html", "Tokenizer", "Next"),
)
_KINDS: dict[str, _Kind] = {k.name: k for k in _KIND_LIST}

# ---- typed values: binding and walking -------------------------------------------------------------------------------

_METHOD_CALL = re.compile(r"[ \t]*\.[ \t]*([A-Za-z_]\w*)[ \t]*\(")
_ASSIGN = re.compile(
    r"(?:^|[;{(])[ \t]*(?:(?:if|for|switch|var)[ \t]+)?([A-Za-z_]\w*)(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*[ \t]*(?::=|=)[ \t]*",
    re.M,
)
_CHAIN_HEAD = re.compile(r"([A-Za-z_]\w*)[ \t]*\.[ \t]*([A-Za-z_]\w*)[ \t]*\(")
_NAMES_TYPE = re.compile(
    r"([A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*)[ \t]+\*?([A-Za-z_]\w*)\.([A-Z]\w*)\b(?![ \t]*\()"
)
_NEW = re.compile(r"new[ \t]*\([ \t]*\*?([A-Za-z_]\w*)\.([A-Z]\w*)[ \t]*\)")
_QUAL = re.compile(r"[&*]?([A-Za-z_]\w*)\.([A-Za-z_]\w*)[ \t]*([({])")
_QUAL_CALL = re.compile(r"(?<![\w.])([A-Za-z_]\w*)\.([A-Za-z_]\w*)[ \t]*\(")
_FIELD_LINE = re.compile(r"(?m)^[ \t]+([A-Za-z_]\w*(?:[ \t]*,[ \t]*[A-Za-z_]\w*)*)[ \t]+([^\n/`]+)")
_FIELD_TYPE = re.compile(r"\A\*?[ \t]*([A-Za-z_]\w*)\.([A-Z]\w*)")
_ITEM = re.compile(r"(?m)^(?:func|type|var|const|import)\b")
_MAX_WALK = 4000


def _close(s: str, open_idx: int) -> int:
    """Index just past the `)` matching the `(` at `open_idx`, or -1 (bounded walk)."""
    depth = 0
    end = min(len(s), open_idx + _MAX_WALK)
    for i in range(open_idx, end):
        ch = s[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i + 1
    return -1


class _Context:
    """What one file's imports say: the local name of each package the typed values come from."""

    def __init__(self, code: str, safe: str) -> None:
        paths = import_paths(code)
        self.locals: dict[str, str] = {}  # local name -> package key
        for key, pkg in _PKGS.items():
            for alias, path in paths.items():
                if path in pkg.paths:
                    self.locals[alias] = key
        claimed = {alias for alias, path in paths.items() if path not in _ALL_PATHS}
        for key, pkg in _PKGS.items():
            for name in pkg.defaults:
                if name not in claimed:
                    self.locals.setdefault(name, key)
        names = "|".join(sorted(map(re.escape, self.locals), key=len, reverse=True))
        self.mention = re.compile(r"(?<![\w.])(?:" + names + r")\.")
        self.active = bool(self.mention.search(safe))

    def kind_of_type(self, local: str, type_name: str) -> _Kind | None:
        key = self.locals.get(local)
        if key is None:
            return None
        for kind in _KIND_LIST:
            if kind.pkg == key and kind.is_type(type_name):
                return kind
        return None

    def kind_of_call(self, local: str, name: str) -> _Kind | None:
        """The kind a package function call `local.name(...)` returns."""
        key = self.locals.get(local)
        if key is None:
            return None
        for kind in _KIND_LIST:
            if kind.pkg != key:
                continue
            target = kind.funcs.get(name)
            if target is not None:
                return _KINDS[target]
            if kind.any_func and name[:1].isupper():
                return kind
        return None


def _walk_chain(
    s: str, pos: int, kind: _Kind, out: dict[str, list[tuple[int, int]]], base: int, first: int | None = None
) -> _Kind | None:
    """Follow `.M(...)` links from `pos`; record the counted ones (the first link's span starts at `first`, the
    receiver's start, so a family rule that already counted the call by its receiver name overlaps it). The kind the
    chain's value ends as, or None."""
    while True:
        m = _METHOD_CALL.match(s, pos)
        if not m:
            return kind
        method = m.group(1)
        start = pos if first is None else first
        first = None
        for fam in kind.methods:
            if kind.counts(fam, method):
                out.setdefault(fam, []).append((start + base, m.end() + base))
        nxt = kind.derive.get(method)
        close = _close(s, m.end() - 1)
        if nxt is None or close < 0:
            return None
        kind = _KINDS[nxt]
        pos = close


def _ctor_at(ctx: _Context, s: str, pos: int) -> tuple[_Kind, int] | None:
    """The kind of the constructor expression starting at `pos` (`pkg.Func(..)`, `&pkg.Type{}`, `new(pkg.Type)`) and the
    index just past it, or None."""
    nm = _NEW.match(s, pos)
    if nm:
        kind = ctx.kind_of_type(nm.group(1), nm.group(2))
        return (kind, nm.end()) if kind else None
    m = _QUAL.match(s, pos)
    if not m:
        return None
    if m.group(3) == "{":
        kind = ctx.kind_of_type(m.group(1), m.group(2))
        end = s.find("}", m.end())
        return (kind, end + 1) if kind and end > 0 else None
    kind = ctx.kind_of_call(m.group(1), m.group(2))
    if kind is None:
        return None
    close = _close(s, m.end() - 1)
    return (kind, close) if close > 0 else None


def _declared(ctx: _Context, chunk: str) -> dict[str, _Kind]:
    """Names a chunk binds to a kind: a type declaration (`wg *sync.WaitGroup`), then constructors and deriving methods,
    iterated so `a := ctor(); b := a.Derive()` binds both."""
    bound: dict[str, _Kind] = {}
    for tm in _NAMES_TYPE.finditer(chunk):
        kind = ctx.kind_of_type(tm.group(2), tm.group(3))
        if kind is not None:
            for n in tm.group(1).split(","):
                bound[n.strip()] = kind
    for _ in range(3):
        grew = False
        for am in _ASSIGN.finditer(chunk):
            name = am.group(1)
            if name in bound:
                continue
            rest = am.end()
            result: _Kind | None = None
            got = _ctor_at(ctx, chunk, rest)
            if got is not None:
                result = _walk_chain(chunk, got[1], got[0], {}, 0)
            else:
                hm = _CHAIN_HEAD.match(chunk, rest)
                if hm and hm.group(1) in bound:
                    head = bound[hm.group(1)]
                    if hm.group(2) in head.derive:
                        close = _close(chunk, hm.end() - 1)
                        if close > 0:
                            result = _walk_chain(chunk, close, _KINDS[head.derive[hm.group(2)]], {}, 0)
            if result is not None:
                bound[name] = result
                grew = True
        if not grew:
            break
    return bound


def _struct_fields(ctx: _Context, seg: str, fields: dict[str, _Kind], other: set[str]) -> None:
    """Field names a `type X struct {...}` segment binds (`fields`) and the ones it declares with another type."""
    for tm in _NAMES_TYPE.finditer(seg):
        kind = ctx.kind_of_type(tm.group(2), tm.group(3))
        if kind is not None:
            for n in tm.group(1).split(","):
                fields[n.strip()] = kind
    for lm in _FIELD_LINE.finditer(seg):
        qm = _FIELD_TYPE.match(lm.group(2).strip())
        if qm and ctx.kind_of_type(qm.group(1), qm.group(2)) is not None:
            continue
        other.update(n.strip() for n in lm.group(1).split(","))


def _typed_hits(ctx: _Context, safe: str, out: dict[str, list[tuple[int, int]]]) -> None:
    starts = [m.start() for m in _ITEM.finditer(safe)]
    bounds = [0, *starts, len(safe)] if not starts or starts[0] != 0 else [*starts, len(safe)]
    items = [(a, safe[a:b]) for a, b in itertools.pairwise(bounds)]
    fields: dict[str, _Kind] = {}
    other: set[str] = set()
    globals_: dict[str, _Kind] = {}
    for _a, seg in items:
        if seg.startswith("type") and "struct" in seg:
            _struct_fields(ctx, seg, fields, other)
        elif seg.startswith("var") and ctx.mention.search(seg):
            globals_.update(_declared(ctx, seg))
    for n in other:
        fields.pop(n, None)
    field_re = re.compile(r"\.[ \t]*(" + "|".join(map(re.escape, fields)) + r")(?=[ \t]*\.)") if fields else None
    for a, seg in items:
        if seg.startswith(("type", "import", "const")):
            continue
        mentions = ctx.mention.search(seg) is not None
        bound = dict(globals_)
        if mentions and not seg.startswith(
            "var"
        ):  # a function (or the text before the first declaration): its own scope
            bound.update(_declared(ctx, seg))
        if bound:
            name_re = re.compile(r"(?<![\w.])(" + "|".join(map(re.escape, bound)) + r")(?=[ \t]*\.)")
            for nm in name_re.finditer(seg):
                _walk_chain(seg, nm.end(), bound[nm.group(1)], out, a, nm.start())
        if field_re is not None:
            for fm in field_re.finditer(seg):
                _walk_chain(seg, fm.end(), fields[fm.group(1)], out, a, fm.start())
        if mentions:
            # the chain after a constructor call (`time.Now().Format(..)`, `zap.L().Info(..)`)
            for cm in _QUAL_CALL.finditer(seg):
                got = _ctor_at(ctx, seg, cm.start())
                if got is not None:
                    _walk_chain(seg, got[1], got[0], out, a)
        if "ogger" in seg:
            for kind in _KIND_LIST:
                if kind.name_re is None:
                    continue
                for lm in kind.name_re.finditer(seg):
                    if lm.group(1) != "log":
                        _walk_chain(seg, lm.end(), kind, out, a, lm.start())


# ---- conversions to a type declared in the same file ----------------------------------------------------------------

_TYPE_ONE = re.compile(r"(?m)^[ \t]*type[ \t]+([A-Za-z_]\w*)\b")
_TYPE_GROUP = re.compile(r"(?ms)^[ \t]*type[ \t]*\((.*?)^\)")
_TYPE_MEMBER = re.compile(r"(?m)^[ \t]+([A-Za-z_]\w*)\b(?:\[[^\]\n]*\])?[ \t]+(?!\()")


def _declared_types(safe: str) -> set[str]:
    """Names the file declares with a `type` declaration (the single form and a `type ( ... )` group)."""
    names = {m.group(1) for m in _TYPE_ONE.finditer(safe)}
    for gm in _TYPE_GROUP.finditer(safe):
        names.update(lm.group(1) for lm in _TYPE_MEMBER.finditer(gm.group(1)))
    names.discard("_")
    return names


def _conversion_hits(safe: str) -> list[tuple[int, int]]:
    """Calls of a type the file declares: `Celsius(f)` converts, it does not call (owner ruling Q21)."""
    names = _declared_types(safe)
    if not names:
        return []
    call = re.compile(r"(?<![\w.])(?:" + "|".join(sorted(map(re.escape, names))) + r")(?:\[[^\]\n]*\])?[ \t]*\(")
    out = []
    for m in call.finditer(safe):
        line_start = safe.rfind("\n", 0, m.start()) + 1
        if re.match(r"\A[ \t]*+(?:func|type)\b", safe[line_start : m.start()]):  # a declaration, not a conversion
            continue
        out.append((m.start(), m.end()))
    return out


def extra_hits(code: str, safe: str, rules: dict[str, Any]) -> dict[str, list[tuple[int, int]]]:
    """`{family: [(start, end), ...]}` for the aliased-package, typed-value and same-file-type calls of one Go segment."""
    hits = _alias_hits(code, safe, rules)
    ctx = _Context(code, safe)
    if ctx.active or "ogger" in safe:
        _typed_hits(ctx, safe, hits)
    conversions = _conversion_hits(safe)
    if conversions:
        hits.setdefault("explicit_casts", []).extend(conversions)
    for fam, spans in hits.items():
        hits[fam] = sorted(set(spans))
    return hits
