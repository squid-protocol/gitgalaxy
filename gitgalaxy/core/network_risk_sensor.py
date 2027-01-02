# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
# ==============================================================================
import json
import logging
import math
import os
import posixpath
import re
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from gitgalaxy.core.ada_projects import AdaProjects
from gitgalaxy.core.copy_libraries import (
    CopyLibraries,
    DirectoryIndex,
    MemberIndex,
    declared_library_dirs,
    jcl_syslib_orders,
    named_library_dirs,
    pds_member_name,
)
from gitgalaxy.core.csharp_namespaces import CSharpNamespaces
from gitgalaxy.core.dart_packages import DartPackages
from gitgalaxy.core.fsharp_modules import FSharpModules
from gitgalaxy.core.go_modules import GoModules
from gitgalaxy.core.graph_engine import (
    GraphIndex,
    WorkBudget,
    WorkBudgetExceeded,
    articulation_point_count,
    betweenness_centrality,
    closeness_and_path_length,
    degree_assortativity,
    louvain_modularity,
    nodes_in_cycles,
    pagerank,
)
from gitgalaxy.core.invocation_resolver import PROGRAM_DECLARING_LANGUAGES
from gitgalaxy.core.matlab_packages import MatlabPackages
from gitgalaxy.core.package_self_reference import (
    Package,
    export_targets,
    import_targets,
    owning_package,
    split_specifier,
    workspace_packages,
)
from gitgalaxy.core.path_proximity import proximity_rank
from gitgalaxy.core.r_packages import RPackages
from gitgalaxy.core.rust_modules import RustModules
from gitgalaxy.core.solidity_imports import Remapping, ancestors, declared_remappings, remapped_path
from gitgalaxy.core.source_text import read_source
from gitgalaxy.core.tsconfig_paths import TsConfigPaths
from gitgalaxy.core.unicode_paths import nfc
from gitgalaxy.standards.analysis_lens import RECORDING_SCHEMAS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS
from gitgalaxy.standards.language_standards.identifiers import NAME
from gitgalaxy.standards.system_headers import is_system_header

# #4253: a JS/TS file's `export * from "spec"` rides in `namespace_imports` as `{PREFIX + spec: spec}`
STAR_EXPORT_PREFIX = "export * from "
# #11127: a Perl `use M qw(a b)`, as `{PERL_IMPORT_PREFIX + name: "M"}`; a `use M;`, as
# `{PERL_DEFAULT_IMPORT_PREFIX + "M": "M"}`; both resolve like an alias. `{PERL_EXPORT_PREFIX + name: name}` is an
# `@EXPORT` entry and names no specifier.
PERL_IMPORT_PREFIX = "perl import "
PERL_DEFAULT_IMPORT_PREFIX = "perl default "
PERL_EXPORT_PREFIX = "perl export "
# #8161 (G3): a Go dot import (`import . "pkg"`) in a file's namespace_imports, as `{GO_DOT_IMPORT_PREFIX + path: path}`;
# every other Go import as `{name: path}` (#8161 G1), and a name whose package is outside the scan aliases `""`
GO_DOT_IMPORT_PREFIX = ". "
# #3641 (IMP-PY-006): a Python file's absolute `from M import a, b` rides there as `{PY_FROM_PREFIX + M: "a,b"}`, so an
# import of M can reach its submodules; `*` among the names means M itself is imported as well
PY_FROM_PREFIX = "from "
# #10715: a Fortran file's `use, intrinsic :: M` rides there as `{INTRINSIC_PREFIX + m: M}`: the compiler's module,
# never the file of the repo that declares one of that name (ISO/IEC 1539-1, 14.2.2)
INTRINSIC_PREFIX = "intrinsic "
# the Python dialects: one import system, so the same from-names and module aliases
PY_IMPORT_LANGS = frozenset({"python", "embedded_python"})
# #10124: a JS/TS name bound by an import of a bare specifier rides there as `{JS_IMPORT_NAME_PREFIX + name: spec}`. It
# stays in `namespace_aliases` (as `""`) only when the specifier is a package outside the repo.
JS_IMPORT_NAME_PREFIX = "import name "
# #11127: `{JS_IMPORT_OBJECT_PREFIX + "local exported": spec}` for each imported name; kept in `namespace_aliases` when the
# specifier is a repo file.
JS_IMPORT_OBJECT_PREFIX = "import object "
# #11127: what a file exports under another name or from another module. `{JS_EXPORT_FROM_PREFIX + "exported origin":
# spec}` (origin `*` is the whole module) resolves like an alias; `{JS_EXPORT_LOCAL_PREFIX + exported: local name}`
# names no specifier.
JS_EXPORT_FROM_PREFIX = "export from "
JS_EXPORT_LOCAL_PREFIX = "export local "
# #11127: a Swift `extension X: P`, as `{SWIFT_CONFORMANCE_PREFIX + "X P": "P"}`: names no specifier (the call
# resolver adds P to X's ancestors, from whichever file declares it)
SWIFT_CONFORMANCE_PREFIX = "extension conforms "
# #11127: a Swift `typealias` or type parameter, as `{SWIFT_TYPE_PREFIX + "Scope Name": target}` (scope `-` is the
# file, target "" a type parameter): names no specifier either
SWIFT_TYPE_PREFIX = "swift type "
# #11127: a Rust `impl Tr for X`, as `{RUST_IMPL_PREFIX + "X Tr": "Tr"}` (X `*` for a blanket impl): no specifier
RUST_IMPL_PREFIX = "impl trait "
_DEPENDENCY_FIELDS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
_LOCAL_DEPENDENCY_PREFIXES = ("workspace:", "file:", "link:", "portal:", ".", "/")
_MAX_MANIFEST_BYTES = 1_000_000

# #2540: languages whose import/module references resolve case-insensitively
# (fortran `USE A` binds a.f90, cobol `COPY A.` binds a.cpy, haskell's
# necessarily-capitalized `import A` may live in a.hs). Declared per-language
# via the "case_insensitive_imports" flag on each language DEFINITION;
# resolution for every other language stays strictly case-sensitive.
# #3333: the weight of a call-implied edge -- a file that calls into another
# without importing it. The same as one plain import (1.0): a confident call is
# at least as real a dependency as an import statement, and no stronger. Only
# pairs no import already joins get one, so an import-and-call pair keeps its
# import weight and a pair is never counted twice.
CALL_EDGE_WEIGHT = 1.0
# #3237: the mainframe program-level edge kinds (invocation_resolver.py). In the graph
# since #3237; written to edge_data from the resolver's own list, never re-published.
_INVOCATION_KINDS = ("call", "exec", "possible", "screen", "csd")  # the last three: possible_links.py

CASE_INSENSITIVE_IMPORT_LANGS = frozenset(
    lang_id for lang_id, definition in LANGUAGE_DEFINITIONS.items() if definition.get("case_insensitive_imports")
)

# #3199: languages whose import statement names a library member that is pasted
# into the importing compilation unit -- cobol/hlasm/bms `COPY`, pli `%INCLUDE`.
# A member is source in the importing language by construction, so an ambiguous
# copied name is resolved within that language or not at all. Declared per
# language via the "imports_are_source_members" flag on each DEFINITION.
# #4265: "the copy-library declaration does not cover this COPY" -- resolve it the default way.
_NO_DECLARATION = object()

SOURCE_MEMBER_IMPORT_LANGS = frozenset(
    lang_id for lang_id, definition in LANGUAGE_DEFINITIONS.items() if definition.get("imports_are_source_members")
)

# #2668: leading relative-path markers are path syntax, not part of the
# imported target's name -- "./b.sh" and "../lib/helper.js" name b.sh and
# lib/helper.js. Anchored and bounded by the input's own length; no
# backtracking risk (single non-overlapping alternative, fixed-width group).
LEADING_RELATIVE_MARKER = re.compile(r"^(?:\.{1,2}/)+")

# #3665 (import contract C8): a directory that names a BUILD VARIANT -- a versioned
# toolchain tree (`scala-2`, `scala-2.13+`, `java11`, `py3`) or a platform tree
# (`jvm`, `js`, `native`, `android`). Only a variant axis decides between same-named
# files; sibling modules (`service_a/` vs `service_b/`, `cobol_src/` vs `cobol_copy/`)
# never do (#261: the nearest same-named file is a guess).
_VARIANT_TOOLCHAINS = ("scala", "java", "jdk", "kotlin", "python", "py", "swift", "dotnet", "net")
_VARIANT_PLATFORMS = (
    "jvm", "js", "native", "wasm", "android", "ios", "macos", "tvos", "watchos",
    "linux", "windows", "darwin", "posix", "unix", "win32",
)  # fmt: skip
_BUILD_VARIANT_DIR = re.compile(
    "(?:" + "|".join(_VARIANT_TOOLCHAINS) + r")-?\d[\w.]{0,12}\+?|" + "|".join(_VARIANT_PLATFORMS),
    re.IGNORECASE,
)

# #3553: languages whose import is resolved against the IMPORTING file's own
# directory before any search path -- C/C++/Objective-C `#include "x.h"`, Ruby
# `require_relative`, Zig `@import("x.zig")`. Declared per language via the
# "imports_resolve_from_importer_dir" flag on each DEFINITION. (A `./`/`../`
# token is resolved that way in every language.)
IMPORTER_DIR_FIRST_LANGS = frozenset(
    lang_id
    for lang_id, definition in LANGUAGE_DEFINITIONS.items()
    if definition.get("imports_resolve_from_importer_dir")
)

# #3641: the shell spellings of "the directory this script is in": `${BASH_SOURCE%/*}`,
# `$(dirname "$0")` and `$(cd "$(dirname "$0")/.." && pwd)` (`up` holds the `/..`s). The
# braces are optional because the extractor drops them from a token. Every repetition is
# bounded: linear.
_SHELL_SELF = r"""["']?\$\{?(?:0|BASH_SOURCE(?:\[0\])?)\}?["']?"""
_SHELL_DIRNAME = (
    rf"""(?:\$\(\s{{0,8}}dirname\s{{1,8}}(?:--\s{{1,8}})?{_SHELL_SELF}\s{{0,8}}\)"""
    rf"""|`dirname\s{{1,8}}(?:--\s{{1,8}})?{_SHELL_SELF}`)"""
)
_SHELL_SCRIPT_DIR = re.compile(
    r"\$\{?(?:0|BASH_SOURCE(?:\[0\])?)%/\*\}?"
    rf"|{_SHELL_DIRNAME}"
    rf"""|\$\(\s{{0,8}}cd\s{{1,8}}(?:(?:-P|--)\s{{1,8}}){{0,2}}["']?{_SHELL_DIRNAME}(?P<up>(?:/\.\.){{0,16}})/?["']?"""
    r"(?:\s{1,8}(?:[12&]?>\s{0,8}/dev/null|2>&1)){0,3}\s{0,8}(?:&&|;)\s{0,8}pwd(?:\s{1,8}-P)?\s{0,8}\)"
)
# The pieces that open, close or are a shell expansion.
_SHELL_EXPANSION = re.compile(r"\$[({]|[(){}]|\$|`[^`]*`")


def _after_last_expansion(token: str) -> str | None:
    """#3641: what follows a shell token's last outermost expansion, or None when one
    is left open. A `/` inside `${...}` or `$(...)` is not part of the path."""
    depth = start = 0
    for m in _SHELL_EXPANSION.finditer(token):
        piece = m.group()
        if piece in ("$(", "${", "(", "{"):
            depth += 1
        elif piece in (")", "}"):
            depth -= 1
            if depth == 0:
                start = m.end()
        elif depth == 0:
            start = m.end()
    return token[start:] if depth == 0 else None


# #3545: a Python module token as the import statement spells it -- `a.b`,
# `.a`, `..`, never a path. Bounded, linear: no nested quantifiers.
_DOTTED_MODULE = re.compile(r"\.{0,16}(?:[A-Za-z_]\w{0,255}(?:\.[A-Za-z_]\w{0,255}){0,64})?")

# #3554: the module name of a Rust `mod name;` declaration.
_MODULE_NAME = re.compile(NAME)
_MODULE_TREE_OWNERS = frozenset({"mod.rs", "lib.rs", "main.rs", "build.rs"})
# #4544: the languages whose import paths core/rust_modules.py resolves.
MODULE_TREE_LANGS = frozenset(
    lang_id for lang_id, definition in LANGUAGE_DEFINITIONS.items() if definition.get("imports_follow_module_tree")
)
# #3798: the languages whose import paths core/go_modules.py resolves.
GO_MODULE_LANGS = frozenset(
    lang_id for lang_id, definition in LANGUAGE_DEFINITIONS.items() if definition.get("imports_follow_go_modules")
)
# #10715: the languages whose `package:` URIs core/dart_packages.py resolves.
PUBSPEC_PACKAGE_LANGS = frozenset(
    lang_id for lang_id, definition in LANGUAGE_DEFINITIONS.items() if definition.get("imports_follow_pubspec_names")
)
MATLAB_PACKAGE_LANGS = frozenset(
    lang_id for lang_id, definition in LANGUAGE_DEFINITIONS.items() if definition.get("imports_follow_matlab_packages")
)
CSHARP_NAMESPACE_LANGS = frozenset(
    lang_id
    for lang_id, definition in LANGUAGE_DEFINITIONS.items()
    if definition.get("imports_follow_csharp_namespaces")
)
# #10126: the languages whose `open` core/fsharp_modules.py resolves by declared module.
FSHARP_MODULE_LANGS = frozenset(
    lang_id
    for lang_id, definition in LANGUAGE_DEFINITIONS.items()
    if definition.get("imports_follow_fsharp_declarations")
)
_CRATE_ROOT_DIRS = frozenset({"tests", "examples", "benches"})
# #8161: languages whose system-header includes (`<errno.h>`, `<sys/time.h>`) resolve only on the repo's include
# path: an include root is the repo root, an `include/` or `inc/` directory, or a directory a multi-segment include
# of the repo resolves through (`"uv/errno.h"` makes `include/` one). Never by bare name elsewhere.
C_INCLUDE_ROOT_LANGS = frozenset({"c", "cpp", "objective-c"})
_C_INCLUDE_DIR_NAMES = frozenset({"include", "inc"})

# #3552: an ESM import spells a TypeScript source by its EMITTED name
# (`./x.js` for x.ts); the compiler maps it back to one of these.
_ESM_EMITTED_EXTS = frozenset({".js", ".jsx", ".mjs", ".cjs"})
_ESM_SOURCE_EXTS = (".ts", ".tsx", ".mts", ".cts", ".d.ts", ".js", ".jsx", ".mjs", ".cjs")
# #10124: the declaration files a TypeScript import names when no source sits at the path, by the spelled extension.
_DECLARATION_EXTS = {"": (".d.ts", ".d.mts", ".d.cts"), ".js": (".d.ts",), ".mjs": (".d.mts",), ".cjs": (".d.cts",)}
# #10124: `.`, `..` and a trailing slash name a directory in JS/TS, never the file beside it.
_JS_DIRECTORY_SPEC = re.compile(r"(?:\A|/)(?:\.\.?)?\Z")

# #4943: languages whose files are configuration, data or prose -- never the module an
# import names. `_resolve_target` accepts one only when the token spells its extension.
NON_IMPORTABLE_LANGS = frozenset({"yaml", "json", "markdown", "plaintext", "csv", "pbtxt"})

# #10126: the importer suffixes Sass compiles, and the load targets that name no file of the repo.
_SASS_SUFFIXES = (".scss", ".sass")
# #10126: a URL with a scheme (`https:`, `data:`, `mailto:`) names no file of the repo; neither does one a
# template engine fills in (`{{x}}`, `<%= x %>`, `$root`, `@Url...`; capture has already dropped any braces).
_URL_SCHEME = re.compile(r"[A-Za-z][A-Za-z0-9+.-]{0,63}:")
_URL_TEMPLATE = re.compile(r"\A[%$@{]|[<{]")
_SASS_EXTERNAL = re.compile(r"[/~@]|[A-Za-z][\w+.-]{0,63}:")

_ELIXIR_ACRONYM_EDGE = re.compile(r"(?<![A-Z])([A-Z]+)([A-Z][a-z])")  # (?<![A-Z]): one start per run
_ELIXIR_WORD_EDGE = re.compile(r"([a-z\d])([A-Z])")


def _is_intrinsic(f: Any, token: Any) -> bool:
    """Whether the file takes `token` from the compiler only (`INTRINSIC_PREFIX`)."""
    return isinstance(token, str) and INTRINSIC_PREFIX + token.casefold() in (f.get("namespace_imports") or {})


def _elixir_underscore(segment: str) -> str:
    """#6572: `HTTPClient` -> `http_client` (Elixir's Macro.underscore for one module segment)."""
    return _ELIXIR_WORD_EDGE.sub(r"\1_\2", _ELIXIR_ACRONYM_EDGE.sub(r"\1_\2", segment)).lower()


# #3544: languages whose dotted/compound import token IS the target's path
# (`pkg.utils` lives at .../pkg/utils.*): a candidate must end in that path even
# when it is the only file with the name. Declared per language via the
# "import_path_mirrors_module_path" flag on each DEFINITION.
MODULE_PATH_MIRROR_LANGS = frozenset(
    lang_id for lang_id, definition in LANGUAGE_DEFINITIONS.items() if definition.get("import_path_mirrors_module_path")
)

# import-graph precision: a JS/TS path alias written in place of a relative path
# (`@/components/Button`, `~/utils`, `#internal/x` subpath imports). Only such a
# specifier -- or one of several segments -- can name a local file; a single bare
# segment (`ejs`, `lodash`, `node:fs`) is a package. Anchored, fixed alternatives.
_JS_ALIAS_PREFIX = re.compile(r"^(?:@/|~/|#)")

# #3596: languages whose import may name a DECLARATION (a Kotlin top-level
# function or property) that lives in a file not named after it. Declared per
# language via the "imports_may_name_declaration" flag.
DECLARATION_IMPORT_LANGS = frozenset(
    lang_id for lang_id, definition in LANGUAGE_DEFINITIONS.items() if definition.get("imports_may_name_declaration")
)

# #10715: a file's `package` / `namespace` header, carried in `declared_names` (so the DB and an incremental
# scan keep it) under a prefix no identifier can spell.
PACKAGE_HEADER_PREFIX = "package:"

# #10716: a C-family file's `#include NAME` uses and header-like `#define NAME` values, carried the same way.
MACRO_INCLUDE_PREFIX = "macro-include:"
MACRO_DEFINE_PREFIX = "macro-define:"

# #10123: languages whose mixin statement names a module by constant ("imports_name_modules_by_constant").
CONSTANT_IMPORT_LANGS = frozenset(
    lang_id
    for lang_id, definition in LANGUAGE_DEFINITIONS.items()
    if definition.get("imports_name_modules_by_constant")
)
_CONSTANT_PATH = re.compile(r"(?:::)?[A-Z]\w{0,255}(?:::[A-Z]\w{0,255}){0,15}")

# #3597: a URI scheme a language resolves as a package (`dart:io`, `package:`);
# the scheme name alone, anchored and bounded.
_URI_SCHEME = re.compile(r"[a-z][a-z0-9+.-]{0,31}:")

# #3037/#3038: the deterministic work budget for each hop-count path metric.
# Closeness and average path length share one search; betweenness and Louvain
# modularity (#3039) each run their own.
# It counts edges scanned across every file's breadth-first search. 50M is about
# 3 s of pure-Python search; past it the metric is None ("not computed"), never
# 0.0. It replaced node-count cutoffs and sampling -- closeness skipped above
# 1,500 files, path length and modularity above 5,000, betweenness sampled to 100 sources above
# 500 -- on graphs like the 2,817-file language-crucible one, whose searches take
# about 2 ms each.
PATH_METRICS_WORK_BUDGET = 50_000_000


def _is_test_path(path: str) -> bool:
    """A test source file, by the same structural heuristic the test-coverage
    map uses (a test directory, or a test_/_test/.spec./.test. name)."""
    low = "/" + path.replace("\\", "/").lower()
    return any(x in low for x in ("/test/", "/tests/", "test/", "test_", "_test", ".spec.", ".test.", "tests/"))


def _without_extension(path_str: str) -> str:
    """
    Drops a trailing file extension from a slash-separated token, leaving
    everything else untouched. Hand-rolled rather than
    `PurePosixPath.with_suffix("")` because import tokens are arbitrary
    captured text: `.`, `..` and `` all reach here and all raise from
    pathlib. A leading dot is a hidden-file marker, not an extension.
    """
    name = path_str.rsplit("/", 1)[-1]
    dot = name.rfind(".")
    if dot <= 0:
        return path_str
    return path_str[: len(path_str) - (len(name) - dot)]


class NetworkRiskSensor:
    """
    The GitGalaxy Network Risk Sensor (Graph Topology & Blast Radius).

    PURPOSE: Ingests the flat list of parsed files, wires them into a Directed Graph (DAG)
    using raw_imports, and calculates Ecosystem Roles, PageRank, and
    Vector-Weighted Systemic Threats.
    """

    def __init__(self, parent_logger: logging.Logger | None = None):
        self.logger = parent_logger.getChild("network_sensor") if parent_logger else logging.getLogger("network_sensor")
        self.RISK_SCHEMA = RECORDING_SCHEMAS.get("RISK_SCHEMA", [])
        # #2992: the resolved edge list of the most recent build_dependency_graph
        # call. The graph is discarded once its degree/centrality math is done;
        # this is the only copy that survives it, and record_keeper persists it
        # as the edge_data table. Deliberately not written into file telemetry
        # or the returned macro metrics -- both reach the audit/GPU JSON exports.
        self.dependency_edges: list[dict[str, Any]] = []
        # #10715: paths the scan saw and left out. No edge can name one, but it still shadows a directory's init file.
        self._unscanned: set[str] = set()
        # #3788: per importing file, the module each JS/TS namespace alias names
        # (`import * as ns from "./x"` -> {"ns": <x's path>}) from the latest
        # _resolve_edges pass; the call resolver reads it for `ns.f()` calls.
        self.namespace_aliases: dict[str, dict[str, str]] = {}
        # #4253: file -> the files its `export * from` specifiers resolve to
        self.star_exports: dict[str, set[str]] = {}
        # #perf: memoized extension-stripped candidate paths for Stage-2 import
        # disambiguation. On generated SDKs (many files share a stem) a single
        # token matches thousands of candidates, so _resolve_target stripped the
        # suffix millions of times -- via pathlib, the dominant cost of the whole
        # graph phase. Candidate paths are drawn from the repo's ~N files, so
        # memoizing collapses those millions of computes to one per unique path.
        self._stem_cache: dict[str, str] = {}
        # #3545/#3553: slash-normalized path -> the scan's own path string, for
        # the location-based stages of _resolve_target. Rebuilt with the
        # resolution map by _build_resolution_map.
        self._by_norm_path: dict[str, str] = {}
        # #8161: the C include path (`_c_roots`) and the paths by file name it is searched through, built on first use
        self._c_include_roots: frozenset[str] | None = None
        self._c_include_specs: set[str] = set()
        self._c_by_basename: dict[str, list[str]] | None = None
        # #3596: declared name -> the files declaring it (DECLARATION_IMPORT_LANGS).
        self._declared_in: dict[str, list[str]] = defaultdict(list)
        # #10715: (package header, top-level declared name) -> the files declaring it there.
        self._package_decls: dict[tuple[str, str], list[str]] = defaultdict(list)
        # #10123: path -> the leaf names of the classes and modules it declares (CONSTANT_IMPORT_LANGS).
        self._constants_in: dict[str, set[str]] = {}
        # #10715: full constant path (`N::M`) -> the files declaring it ("imports_name_modules_by_declaration").
        self._constant_paths: dict[str, set[str]] = defaultdict(set)
        # #4128: every trailing run of directory names (`circe/pointer`, `pointer`)
        # of the scanned files, built on first use -- does a dotted name spell a
        # package directory of this repo?
        self._dir_tails: set[str] | None = None
        # #4544: the Rust module resolver of the latest _build_resolution_map, or None.
        self._rust: RustModules | None = None
        # #3798: the Go module resolver of the latest _build_resolution_map, or None.
        self._go: GoModules | None = None
        self._dart: DartPackages | None = None
        self._matlab: MatlabPackages | None = None
        self._csharp: CSharpNamespaces | None = None
        self._fsharp: FSharpModules | None = None
        self._ada_projects: AdaProjects | None = None
        self._r_packages: RPackages | None = None
        # #3665: the scanned directory, when the caller has one (galaxyscope sets
        # it). Only used to tell two same-named candidates apart as ONE file: a
        # symlinked header (`include/X.h -> ../Core/X.h`) is scanned at both paths.
        self.root: str | None = None
        # #3789: scan-relative directory -> the package.json that owns it (None: none does)
        self._packages: dict[str, Package | None] = {}
        self._workspace_pkgs: dict[str, Package] | None = None
        # #10124: the tsconfig / jsconfig path mappings, read on first use
        self._tsconfig: TsConfigPaths | None = None
        # #10124: scan-relative directory -> the dependencies its package.json declares
        self._dependencies: dict[str, frozenset[str]] = {}
        # #10718: scan-relative directory -> the Solidity remappings declared there
        self._remappings: dict[str, list[Remapping]] = {}
        # #4265: the estate's declared COPY libraries (galaxyscope --copy-libraries), or None: the
        # default resolver. `copy_collisions` lists the members a program's search order finds in
        # more than one library (the first wins, as on z/OS) from the latest _resolve_edges pass.
        self.copy_libraries: CopyLibraries | None = None
        self.copy_collisions: list[dict[str, Any]] = []
        # #4420: the COPYs a declared SYSLIB cannot satisfy (a member in none of the importer's
        # libraries, or not in the one `IN LIB` names): no edge, and a row here instead.
        self.copy_gaps: list[dict[str, Any]] = []
        # #8412: PROGRAM -> the library names its compile JCL's SYSLIB lists; read once per scan, on first use
        self._jcl_syslib: dict[str, list[str]] | None = None
        self._named_cache: dict[str, dict[str, list[str]]] = {}
        self._flat_decl_langs: set[str] = set()

    def _build_resolution_map(self, files: list[dict[str, Any]]) -> dict[str, list[str]]:
        """
        Maps each lookup key (full path, filename, stem) to ALL candidate file
        paths sharing that key — never silently overwrites on duplicate
        filenames. Full-path keys are always unambiguous; name/stem keys may
        resolve to multiple candidates in monorepos with duplicate filenames
        across directories.
        """
        resolution_map: dict[str, list[str]] = defaultdict(list)
        self._by_norm_path = {}
        self._c_include_roots = None
        self._c_by_basename = None
        self._c_include_specs = {
            imp.replace("\\", "/").strip("/")
            for f in files
            if str(f.get("lang_id", "")).lower() in C_INCLUDE_ROOT_LANGS
            for imp in f.get("raw_imports", []) or []
            if isinstance(imp, str) and "/" in imp and not imp.startswith((".", "/"))
        }
        self._packages = {}
        self._workspace_pkgs = None
        self._dependencies = {}
        self._remappings = {}
        self._tsconfig = None
        self._declared_in = defaultdict(list)
        self._package_decls = defaultdict(list)
        self._declares: dict[str, set[str]] = {}
        self._flat_decl_langs = set()
        self._dir_tails = None
        self._constants_in = {}
        self._constant_paths = defaultdict(set)
        for f in files:
            path = f.get("path", "")
            if not path:
                continue
            self._by_norm_path.setdefault(path.replace("\\", "/"), path)
            if str(f.get("lang_id", "")).lower() in CONSTANT_IMPORT_LANGS:
                self._constants_in[path] = {
                    str(c.get("name") or "").split("(", 1)[0].rsplit("::", 1)[-1] for c in f.get("classes") or []
                }
            if LANGUAGE_DEFINITIONS.get(str(f.get("lang_id", "")).lower(), {}).get(
                "imports_name_modules_by_declaration"
            ):
                for c in f.get("classes") or []:
                    full = str(c.get("qualified_name") or c.get("name") or "").split("(", 1)[0]
                    self._constant_paths[full.removeprefix("::")].add(path)
            # #3596: where each declaration lives, for languages whose import
            # names a declaration rather than a file (Kotlin top-level functions,
            # Fortran modules, Tcl `package provide`).
            lang_low = str(f.get("lang_id", "")).lower()
            if lang_low in DECLARATION_IMPORT_LANGS:
                is_flat = bool(LANGUAGE_DEFINITIONS.get(lang_low, {}).get("imports_declaration_is_flat"))
                fold_decl = lang_low in CASE_INSENSITIVE_IMPORT_LANGS
                # #3798: a Swift file's `_declaration_capture` reads top-level names only; its units also
                # hold nested types (`struct BuildParameters` inside an enum), which a multi-file scoped
                # import must not link, so the captured names stand in for the units when present.
                # Flat module-declaration languages (Fortran, Tcl) index ONLY `_declaration_capture`.
                units: list[Any] | None = [] if (is_flat or (lang_low == "swift" and f.get("declared_names"))) else None
                # #10715: a quoted name (Kotlin ``class `in` ``) is imported as the bare identifier.
                quote = LANGUAGE_DEFINITIONS.get(lang_low, {}).get("import_name_quote") or ""

                def bare(name: Any, quote: str = quote) -> Any:
                    return name.replace(quote, "") if quote and name else name

                for unit in (f.get("functions") or []) + (f.get("classes") or []) if units is None else units:
                    name = bare(unit.get("name")) if isinstance(unit, dict) else None
                    if name:
                        self._declared_in[name].append(path)
                # #3660: top-level properties (`val KmConstructor.isPrimary`), which are
                # neither units nor classes: the language's `_declaration_capture`.
                declared = f.get("declared_names") or ()
                headers = [n[len(PACKAGE_HEADER_PREFIX) :] for n in declared if n.startswith(PACKAGE_HEADER_PREFIX)]
                declared = [n for n in declared if not n.startswith(PACKAGE_HEADER_PREFIX)]
                if headers:
                    # #10715: what another file can import from the package: never a method or other member.
                    top_level = {
                        bare(u.get("name"))
                        for u in (f.get("functions") or []) + (f.get("classes") or [])
                        if isinstance(u, dict) and not u.get("parent_class_name")
                    }
                    for package in headers:
                        for name in top_level.union(declared):
                            if name:
                                self._package_decls[(package, name)].append(path)
                for name in declared:
                    if is_flat:
                        self._flat_decl_langs.add(lang_low)
                        self._declares.setdefault(path, set()).add(name)
                    key = name.casefold() if (is_flat and fold_decl) else name
                    if path not in self._declared_in[key]:
                        self._declared_in[key].append(path)
            name = f.get("name", Path(path).name)
            stem = Path(path).stem

            resolution_map[path].append(path)
            if name:
                resolution_map[name].append(path)
            if stem:
                resolution_map[stem].append(path)
            if lang_low == "cobol" and name:
                pds = pds_member_name(name)
                if pds is not None and path not in resolution_map[pds[1]]:
                    resolution_map[pds[1]].append(path)

        # #4544: Rust paths resolve by the module tree and Cargo manifests (core/rust_modules.py).
        self._rust = (
            RustModules(files, self._by_norm_path, self.root)
            if any(str(f.get("lang_id", "")).lower() in MODULE_TREE_LANGS for f in files)
            else None
        )
        # #3798: Go import paths resolve by go.mod (core/go_modules.py).
        self._go = (
            GoModules(files, self._by_norm_path, self.root)
            if any(str(f.get("lang_id", "")).lower() in GO_MODULE_LANGS for f in files)
            else None
        )
        # #10715: Dart `package:` URIs resolve by pubspec.yaml names (core/dart_packages.py).
        self._dart = (
            DartPackages(files, self._by_norm_path, self.root)
            if any(str(f.get("lang_id", "")).lower() in PUBSPEC_PACKAGE_LANGS for f in files)
            else None
        )
        self._matlab = (
            MatlabPackages(files)
            if any(str(f.get("lang_id", "")).lower() in MATLAB_PACKAGE_LANGS for f in files)
            else None
        )
        self._csharp = (
            CSharpNamespaces(files, self.root)
            if any(str(f.get("lang_id", "")).lower() in CSHARP_NAMESPACE_LANGS for f in files)
            else None
        )
        # #10126: reads the `.gpr` files only when a unit is first left ambiguous (core/ada_projects.py).
        self._ada_projects = AdaProjects(self.root)
        self._r_packages = RPackages(self.root)
        self._fsharp = (
            FSharpModules(files, self.root)
            if any(str(f.get("lang_id", "")).lower() in FSHARP_MODULE_LANGS for f in files)
            else None
        )
        return resolution_map

    def _build_folded_resolution_map(self, files: list[dict[str, Any]]) -> dict[str, dict[str, list[str]]]:
        """
        #2540: derives per-language lowercase-keyed views of the resolution
        keys so imports from case-insensitive-resolution languages (fortran,
        cobol, haskell — see CASE_INSENSITIVE_IMPORT_LANGS) can fall back to a
        case-folded lookup. Kept separate from the exact-case map so
        case-sensitive languages never gain cross-case resolution, and so
        exact-case matches always win first even for the folding languages.

        Folding is a property of the *importing* language's resolution rules,
        so each language's folded view holds only that language's own files —
        haskell's `import Text.Pandoc.Generic` must not fold onto a go file
        named generic.go just because the stems collide case-insensitively.
        (The exact-case stages keep their long-standing language-agnostic
        stem matching; only the folded fallback is scoped.)
        """
        folded_maps: dict[str, dict[str, list[str]]] = {}
        for f in files:
            lang = str(f.get("lang_id", "")).lower()
            if lang not in CASE_INSENSITIVE_IMPORT_LANGS:
                continue
            path = f.get("path", "")
            if not path:
                continue
            lang_map = folded_maps.setdefault(lang, defaultdict(list))
            name = f.get("name", Path(path).name)
            stem = Path(path).stem
            lang_map[path.lower()].append(path)
            if name:
                lang_map[name.lower()].append(path)
            if stem:
                lang_map[stem.lower()].append(path)
            if lang == "cobol" and name:
                pds = pds_member_name(name)
                if pds is not None and path not in lang_map[pds[1].lower()]:
                    lang_map[pds[1].lower()].append(path)
        return folded_maps

    @staticmethod
    def _build_file_facts(files: list[dict[str, Any]]) -> dict[str, tuple[str, bool]]:
        """#3199: path -> (language id, declares a program), for Stage-3 narrowing.

        Both facts are already in the parsed file; this is only the lookup the
        resolver needs, keyed by the same path strings the resolution map
        stores. `declares a program` is "has at least one `classes` entry", and
        it is meaningful only for the languages where that means a compilation
        unit -- `_narrow_ambiguous` is what limits its use to those.
        """
        facts: dict[str, tuple[str, bool]] = {}
        for f in files:
            path = f.get("path", "")
            if path:
                facts[path] = (str(f.get("lang_id", "")).lower(), bool(f.get("classes")))
        return facts

    def _stem_path(self, candidate: str) -> str:
        """Extension-stripped, slash-normalized candidate path, memoized per path.

        Equal to `str(Path(candidate).with_suffix("")).replace("\\", "/")` for real
        file paths (verified 0 mismatches over 24,948 corpus paths), but computed
        with the existing pure-string `_without_extension` instead of constructing a
        pathlib.Path. Stage-2 disambiguation calls this once per candidate and a
        single token can match thousands of candidates, so the per-call cost and the
        cross-edge repetition both matter -- hence the cache.
        """
        stem = self._stem_cache.get(candidate)
        if stem is None:
            stem = _without_extension(candidate.replace("\\", "/"))
            self._stem_cache[candidate] = stem
        return stem

    def _resolve_target(
        self,
        target_token: str,
        resolution_map: dict[str, list[str]],
        curr_path: str,
        folded_maps: dict[str, dict[str, list[str]]] | None = None,
        fold_lang: str | None = None,
        src_lang: str | None = None,
        file_facts: dict[str, tuple[str, bool]] | None = None,
    ) -> str | None:
        """Resolves an import token to one file (see `_resolve_target_unguarded`), then
        refuses a target no import can name.

        #4943: a configuration / data / prose file is not a module. Once CI workflows were
        scanned (#4928), a Dart `dart` token's stem search found `.github/workflows/dart.yml`
        and five false edges appeared. A target in `NON_IMPORTABLE_LANGS` is accepted only
        when the token spells that file's own extension (`require("./data.json")`, `source
        ci.yml`), which is a positive statement that a data file is meant."""
        if src_lang == "swift" and "/" not in target_token:
            # #3798 (import contract C7): `import Foundation` names a module, which has no file of
            # its own; the stem search would hand it a local `Foundation.swift`. `import struct
            # Mod.Name` names a declaration in target Mod: the per-target declaration index.
            if "." not in target_token:
                return None
            return self._resolve_swift_scoped(target_token, resolution_map, curr_path, file_facts)
        # #10126: a URL reference names one file by its path, whatever that file is (`manifest.json?v=2`).
        if LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("imports_are_url_references"):
            return self._resolve_url_reference(target_token, curr_path, resolution_map)
        hit = self._resolve_target_unguarded(
            target_token, resolution_map, curr_path, folded_maps, fold_lang, src_lang, file_facts
        )
        if hit is None or not file_facts:
            return hit
        cand_lang = (file_facts.get(hit) or ("", False))[0]
        if cand_lang in NON_IMPORTABLE_LANGS and src_lang not in NON_IMPORTABLE_LANGS:
            token_ext = posixpath.splitext(target_token.replace("\\", "/"))[1].lower()
            if not token_ext or token_ext != posixpath.splitext(hit)[1].lower():
                return None
        return hit

    def _resolve_target_unguarded(
        self,
        target_token: str,
        resolution_map: dict[str, list[str]],
        curr_path: str,
        folded_maps: dict[str, dict[str, list[str]]] | None = None,
        fold_lang: str | None = None,
        src_lang: str | None = None,
        file_facts: dict[str, tuple[str, bool]] | None = None,
    ) -> str | None:
        """
        Resolves an import token to a single file path, refusing to guess when
        genuinely ambiguous rather than silently misattributing an edge.

        When `fold_lang` is set (the importing file's language resolves
        imports case-insensitively, #2540) and no exact-case key matches, the
        lookup retries against that language's own folded map with a
        lowercased token. Exact matches always win first, so mixed-case repos
        keep their precise edges.

        `src_lang` (the importing file's language) and `file_facts` (see
        `_build_file_facts`) feed #3199's Stage 3, which decides an otherwise
        ambiguous stem from the repository's own facts. Without them the
        resolver behaves exactly as it did before #3199 and drops the edge.
        """
        # #3815: the engine stores every path in NFC; an include / COPY the source spells
        # decomposed (NFD) must name the same file, so the token is compared in NFC too.
        target_token = nfc(target_token)
        src_def = LANGUAGE_DEFINITIONS.get(src_lang or "", {})
        # #10715: Apex `Outer.Inner` is the file of class `Outer`; a head that is a namespace or a class
        # outside the repository draws nothing.
        if src_def.get("imports_name_inner_classes") and "." in target_token:
            target_token = target_token.partition(".")[0]
        # #10716: `__DIR__/x.php` (PowerShell `Join-Path $PSScriptRoot x.ps1`) is that one file from the
        # importer's directory; a miss draws no edge.
        script_dir = src_def.get("import_script_dir_expression") or src_def.get("import_script_dir_groups")
        if script_dir and target_token.startswith("__DIR__/"):
            here = posixpath.dirname(curr_path.replace("\\", "/"))
            return self._by_norm_path.get(posixpath.normpath(posixpath.join(here, target_token[8:])))
        # #10716: perl `require "lib/x.pl"` names a file, never the `.pm` or `.t` sharing its stem.
        if src_def.get("import_file_tokens_are_paths") and posixpath.splitext(target_token)[1]:
            here = posixpath.dirname(curr_path.replace("\\", "/"))
            hit = self._by_norm_path.get(posixpath.normpath(posixpath.join(here, target_token)))
            if hit is not None or target_token.startswith(("/", "../")):
                return hit
            return self._resolve_path_tail(posixpath.normpath(target_token), resolution_map, curr_path)
        # #10126: a Sass load rule names a file by Sass's own lookup, never by the name search below.
        if src_def.get("imports_follow_sass_loading") and curr_path.lower().endswith(_SASS_SUFFIXES):
            return self._resolve_sass(target_token, curr_path, resolution_map)
        if src_def.get("imports_follow_css_rules"):
            return self._resolve_stylesheet(target_token, curr_path, resolution_map)
        # #10123: a mixed-in constant names the file mirroring it; a miss keeps the name search below.
        if src_def.get("imports_name_modules_by_constant") and _CONSTANT_PATH.fullmatch(target_token):
            claimed, hit = self._resolve_constant_module(target_token, curr_path, resolution_map, src_lang, file_facts)
            if claimed:
                return hit
        # #3641: Ada -- a token names a unit; no file-name lookup, dotted or not.
        if src_def.get("imports_name_only_declarations"):
            return self._resolve_unit(target_token, curr_path, file_facts, src_lang)
        # #3554: a language whose module separator is not `.` (perl
        # `HTTP::Headers` -> HTTP/Headers.pm) spells the path with it.
        separator = src_def.get("import_path_separator")
        if separator:
            target_token = target_token.replace(separator, "/")

        # #3545: Python resolves a module by its own rule (source roots and
        # package `__init__` files), never by a bare-stem search.
        # A path- or file-name-shaped token (`src/lib.py`, `f1.py` -- a caller
        # that already holds the file) keeps the name search below.
        init_file = src_def.get("package_init_file")
        if init_file and _DOTTED_MODULE.fullmatch(target_token) and not target_token.endswith((".py", ".pyi")):
            hit = self._resolve_package_module(target_token, curr_path, resolution_map, init_file)
            # `from . import name` (recorded as `.name`) is the submodule when one
            # exists, else a name the package's __init__ defines -- Python's own
            # lookup order. Only a one-segment relative token can be that form.
            dots = len(target_token) - len(target_token.lstrip("."))
            if hit is None and dots and target_token[dots:].isidentifier():
                hit = self._resolve_package_module(target_token[:dots], curr_path, resolution_map, init_file)
            return hit

        # #3554: a body-less Rust `mod name;` (recorded as `./name`) names name.rs
        # or name/mod.rs in its owner's module directory -- and nothing else. One
        # the tree cannot place (a `#[path]` module, a file outside the scan) draws
        # no edge: a name search would link it to any same-named file, any language.
        if src_def.get("imports_follow_module_tree") and target_token.startswith("./"):
            module = target_token[2:]
            if _MODULE_NAME.fullmatch(module):
                return self._resolve_module_tree(module, curr_path)
        # #4544: `#[path = "x.rs"] mod m;` (recorded `./x.rs` / `../x.rs`) is exactly that
        # file beside the declaring one; any other Rust token is a path (`crate::a::B`,
        # `super::x`, `other_crate::y`) the module tree and the Cargo manifests resolve --
        # never the name search, which read `crate::render::Node` as a file called Node.
        if src_def.get("imports_follow_module_tree"):
            if target_token.startswith(("./", "../")):
                here = posixpath.dirname(curr_path.replace("\\", "/"))
                return self._by_norm_path.get(posixpath.normpath(posixpath.join(here, target_token)))
            return self._rust.resolve(target_token, curr_path) if self._rust is not None else None

        # #3798: a Go import path is a module path: stdlib / external draw no edge.
        if src_def.get("imports_follow_go_modules"):
            return self._go.resolve(target_token) if self._go is not None else None

        if src_def.get("imports_follow_matlab_packages"):
            return self._matlab.resolve(target_token, curr_path) if self._matlab is not None else None

        if src_def.get("imports_follow_csharp_namespaces"):
            return self._csharp.resolve_token(target_token, curr_path) if self._csharp is not None else None

        if src_def.get("imports_follow_fsharp_declarations"):
            return self._fsharp.resolve_token(target_token, curr_path) if self._fsharp is not None else None

        # #6572: an Elixir module name (`MyApp.Accounts.User`) is the file lib/my_app/accounts/user.ex (Macro.underscore
        # per segment); stdlib / dependency modules have no such file and draw no edge.
        if src_def.get("import_module_names_snake_path"):
            tail = "/".join(_elixir_underscore(seg) for seg in target_token.split("."))
            for ext in (".ex", ".exs"):
                hit = self._resolve_path_tail(tail + ext, resolution_map, curr_path)
                if hit is not None:
                    return hit
            return None

        # #3597: Dart `package:name/path.dart` is <name>/lib/path.dart: under the package whose
        # pubspec declares `name` (#10715), else a path tail; `dart:io` is the SDK.
        scheme = src_def.get("import_package_scheme")
        # #10718: with exact relative imports, a scheme-less Dart URI is that one file or no file.
        if scheme and src_def.get("relative_imports_are_exact") and not _URI_SCHEME.match(target_token):
            return self._resolve_from_importer_dir(target_token, curr_path, resolution_map, src_lang, file_facts)
        if scheme and _URI_SCHEME.match(target_token):
            if not target_token.startswith(scheme):
                return None
            name, _, rest = target_token[len(scheme) :].partition("/")
            if not (name and rest):
                return None
            if self._dart is not None and self._dart.declares(name):
                return self._dart.resolve(name, rest, curr_path)
            return self._resolve_path_tail(f"{name}/lib/{rest}", resolution_map, curr_path)

        # #3598: `source "$DIR/lib/x.sh"` -- only the literal path after the last
        # variable names the file; `~/...` is the user's home directory.
        if src_def.get("import_path_may_start_with_variable") and (
            target_token.startswith("~") or "$" in target_token or "`" in target_token
        ):
            return self._resolve_variable_path(target_token, curr_path, resolution_map)

        # #3595: a Scala wildcard (`io.circe.syntax._`) of a package object is
        # that package's package.scala; of an object, the object's file (the
        # name search below, on the token without its wildcard).
        package_object = src_def.get("package_object_file")
        wildcard = bool(package_object) and target_token.endswith(("._", ".*"))
        if wildcard:
            target_token = target_token[:-2]
            owned = self._resolve_path_tail(
                f"{target_token.replace('.', '/')}/{package_object}", resolution_map, curr_path
            )
            if owned is not None:
                return owned

        # #3553/#3552: a `./`/`../` token -- and any token of a language that
        # searches the importing file's directory first -- names a location.
        # Try it before the name search, which drops a name that repeats
        # elsewhere in the repo even though the location pins it.
        is_relative = target_token.replace("\\", "/").startswith(("./", "../")) or (
            bool(src_def.get("bare_import_names_package")) and target_token in (".", "..")
        )
        if is_relative or src_lang in IMPORTER_DIR_FIRST_LANGS:
            located = self._resolve_from_importer_dir(target_token, curr_path, resolution_map, src_lang, file_facts)
            if located is not None:
                return located
            # #3660: in a language whose `./`/`../` import can only mean that one
            # location (solidity), a relative path naming no scanned file -- a
            # build-generated `../patched/X.sol` -- draws no edge. The name search
            # below would link the same-named file somewhere else.
            if is_relative and src_def.get("relative_imports_are_exact"):
                return None
            # #10124: nor does a JS/TS directory import with no entry name some other file.
            if src_def.get("bare_import_names_package") and _JS_DIRECTORY_SPEC.search(target_token):
                return None

        # #10718: a Solidity path with a directory in it is a path or a package, never a file name to search for.
        if src_def.get("imports_follow_solidity_paths") and not is_relative and "/" in target_token:
            return self._resolve_solidity_import(target_token, curr_path, resolution_map)

        # #8161: a system header's name (`<errno.h>`) is the toolchain's unless the repo's include path holds it:
        # libuv's `include/uv/errno.h` is reached as `uv/errno.h`, never as `errno.h`
        if (
            src_lang in C_INCLUDE_ROOT_LANGS
            and posixpath.splitext(target_token)[1]
            and is_system_header(target_token, posixpath.splitext(curr_path)[1])
        ):
            return self._resolve_on_include_path(target_token)

        # A JS/TS bare specifier names a package; only an aliased or multi-
        # segment one that mirrors a real file path is local (see the flag).
        if src_def.get("bare_import_names_package") and not is_relative and not target_token.startswith("/"):
            # #10124: an alias the manifest maps only to other packages is not a local file of the same name.
            if target_token.startswith("#") and self._is_external_alias(target_token, curr_path):
                return self._resolve_tsconfig(target_token, curr_path, resolution_map, src_lang, file_facts)
            return (
                self._resolve_tsconfig(target_token, curr_path, resolution_map, src_lang, file_facts)
                or self._resolve_subpath_import(target_token, curr_path)
                or self._resolve_self_reference(target_token, curr_path)
                or self._resolve_workspace_sibling(target_token, curr_path)
                or self._resolve_path_mirror(target_token, resolution_map, src_lang, file_facts)
            )

        # `#include <chrono>` names a file called exactly `chrono`, never chrono.h.
        if src_def.get("include_names_file_literally") and not posixpath.splitext(target_token)[1]:
            return self._resolve_literal_file(target_token, resolution_map) or self._resolve_header_forwarder(
                target_token, resolution_map
            )

        # #4128: an import here names source of these languages only. A resource
        # that mirrors the package path (circe's resources/io/circe/tests/examples/
        # glossary.json for `import io.circe.tests.examples.glossary`, a val) is not
        # its target, however well its path matches.
        target_langs = src_def.get("import_target_langs")

        def by_name(token: str) -> str | None:
            hit = self._resolve_by_name(token, resolution_map, curr_path, folded_maps, fold_lang, src_lang, file_facts)
            # #10717: a file that declares libraries, none of them `token`, is not the library named by its path
            # (Scheme `my/util.sld` holding `(define-library (my other))`).
            if (
                hit is not None
                and src_def.get("import_file_must_declare_name")
                and self._declares.get(hit)
                and token not in self._declares[hit]
            ):
                return None
            if (
                hit is not None
                and target_langs
                and file_facts
                and (file_facts.get(hit) or ("", False))[0] not in target_langs
                and not (src_def.get("import_named_file_any_language") and self._spells_file(token, hit))
            ):
                return None
            return hit

        resolved = None
        if src_def.get("imports_declaration_is_flat"):
            resolved = self._resolve_declaration(target_token, curr_path, file_facts, src_lang)
            # When the repo supplies flat declarations for this language (Tcl `package provide`,
            # Fortran `MODULE`), bare tokens (external/stdlib `package require msgcat`, `use mpi`)
            # only resolve via a matching declaration, never by falling back to an unrelated file
            # whose stem happens to match (`doctools2base/msgcat.tcl`). Synthetic fixtures without
            # `declared_names` and path/file forms (`source foo.tcl`, `INCLUDE 'bar.inc'`) still
            # fall through to `by_name`.
            if (
                resolved is None
                and src_lang in self._flat_decl_langs
                and "/" not in target_token
                and "." not in target_token
            ):
                return None
        if resolved is None:
            resolved = by_name(target_token)
        if resolved is None and src_def.get("import_module_first_segment") and "." in target_token:
            resolved = by_name(target_token.split(".", 1)[0])
        # #3554: a Java `import static a.b.C.member` / nested `a.b.Outer.Inner`
        # names something INSIDE a class file; when the full name resolves to
        # nothing, the class it belongs to is the file.
        if resolved is None and src_def.get("imports_may_name_member"):
            parts = target_token.split(".")
            # #4128: a Scala import may be RELATIVE to the enclosing package
            # (`import Decoder.state._` inside package io.circe), so its owner
            # can be one bare class name.
            min_owner = 1 if package_object else 2
            for cut in range(1, min(3, len(parts) - min_owner) + 1):
                # The owner of a member or nested class is a CLASS: `java.util.X`
                # failing never makes `java.util` (a lone util.kt) its file.
                if not parts[-cut - 1][:1].isupper():
                    continue
                owner = ".".join(parts[:-cut])
                resolved = by_name(owner)
                # #4128: an owner declared in a file not named after it
                # (`io.circe.DecodingFailure.Reason.X` -> DecodingFailure, in Error.scala).
                if resolved is None and src_def.get("imports_may_name_declaration"):
                    resolved = self._resolve_declaration(owner, curr_path, file_facts, src_lang)
                if resolved is not None:
                    break
        # #4128: a NAMED Scala import of a package object (`import io.circe.jawn`) or of
        # one of its members (`io.circe.jawn.decode`, `io.circe.syntax.EncoderOps`) is
        # that package's package.scala, as a wildcard of it is (#3595). A lower-case
        # member (a def or val, which Scala 2 only allows inside an object) tries it
        # before the declaration search, whose same-named class METHOD in the
        # package's directory (`JawnParser.parse`) is not what the import names; an
        # upper-case one after it, since `io.circe.DecodingFailure` is Error.scala's
        # class, not a member of io/circe/package.scala.
        # A wildcard was tried above, and a name that is itself a package directory
        # (`import io.circe.parser`, `io.circe.pointer._`) is never a member of its
        # parent's package object.
        segments = target_token.split(".")
        member = (
            bool(package_object)
            and resolved is None
            and len(segments) >= 3
            and not wildcard
            and not self._names_package_dir(segments)
        )
        lower_member = member and segments[-1][:1].islower()

        def package_object_of(names: list[str]) -> str | None:
            if not package_object or wildcard or len(names) < 2:
                return None
            return self._resolve_path_tail(f"{'/'.join(names)}/{package_object}", resolution_map, curr_path)

        if resolved is None:
            resolved = package_object_of(segments)
        if resolved is None and lower_member:
            resolved = package_object_of(segments[:-1])
        # #3596: a Kotlin top-level function/property (`a.b.asName`) lives in a
        # file not named after it: the one file that declares it under a
        # directory mirroring its package.
        if resolved is None and src_def.get("imports_may_name_declaration"):
            resolved = self._resolve_declaration(target_token, curr_path, file_facts, src_lang)
        if resolved is None and member and not lower_member:
            resolved = package_object_of(segments[:-1])
        # #10715: a module no file is named after may be a directory's init file (Lua `require("pkg")`). A token
        # that already names a file (`dofile("x.lua")`) or a relative path is not a module name.
        init_files = src_def.get("import_directory_init_files")
        if (
            resolved is None
            and init_files
            and not target_token.startswith((".", "/"))
            and not target_token.lower().endswith((".lua", ".luau"))
        ):
            module_dir = target_token.replace(".", "/")
            for init in init_files:
                resolved = self._resolve_path_tail(f"{module_dir}/{init}", resolution_map, curr_path)
                if resolved is not None:
                    # Lua loads `X.lua` before `X/init.lua`, scanned or not.
                    directory, _, name = resolved.rpartition("/")
                    if directory + Path(name).suffix in self._unscanned:
                        resolved = None
                    break
        return resolved

    def _names_package_dir(self, names: list[str]) -> bool:
        """#4128: whether `a.b.c` spells a directory some scanned file sits in."""
        if self._dir_tails is None:
            tails: set[str] = set()
            for path in self._by_norm_path:
                dirs = path.split("/")[:-1]
                for i in range(len(dirs)):
                    tails.add("/".join(dirs[i:]))
            self._dir_tails = tails
        return "/".join(names) in self._dir_tails

    @staticmethod
    def _is_source_member_lang(path: str, src_lang: str | None, file_facts: dict[str, tuple[str, bool]]) -> bool:
        """#8111: `path` is in the importer's language, or one a member is generated from (a BMS map for COBOL)."""
        generated_from = LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("source_members_generated_from", ())
        return (file_facts.get(path) or ("", False))[0] in (src_lang, *generated_from)

    def _c_named(self, base: str) -> list[str]:
        """#8161: the scan's normalised paths whose file name is `base`."""
        if self._c_by_basename is None:
            self._c_by_basename = defaultdict(list)
            for norm in self._by_norm_path:
                self._c_by_basename[posixpath.basename(norm)].append(norm)
        return self._c_by_basename.get(base, [])

    def _c_roots(self) -> frozenset[str]:
        """#8161: the directories the repo shows are on its C include path (see C_INCLUDE_ROOT_LANGS)."""
        if self._c_include_roots is None:
            roots = {""} | {
                posixpath.dirname(p)
                for p in self._by_norm_path
                if posixpath.basename(posixpath.dirname(p)) in _C_INCLUDE_DIR_NAMES
            }
            for spec in sorted(self._c_include_specs):
                tail = "/" + spec
                roots.update(p[: -len(tail)] for p in self._c_named(posixpath.basename(spec)) if p.endswith(tail))
            self._c_include_roots = frozenset(roots)
        return self._c_include_roots

    def _resolve_on_include_path(self, token: str) -> str | None:
        """#8161: the one repo file `token` names under an include root, else None (the system header)."""
        spec = posixpath.normpath(token.replace("\\", "/")).strip("/")
        roots = self._c_roots()
        tail = "/" + spec
        hits = [
            self._by_norm_path[norm]
            for norm in self._c_named(posixpath.basename(spec))
            if norm == spec or (norm.endswith(tail) and norm[: -len(tail)] in roots)
        ]
        return hits[0] if len(hits) == 1 else None

    def _within_include_roots(self, candidates: list[str], include_roots: tuple[str, ...], module: str) -> list[str]:
        """#10128: narrow `candidates` by what an include root says about their module names.

        Below the last directory named in `include_roots`, a file's path is its module name. A candidate there
        whose name is exactly `module` wins; a one-segment `module` names no file nested deeper there. Files with
        no such ancestor are left as they were."""
        rooted: dict[str, str] = {}
        for candidate in candidates:
            parts = self._stem_path(candidate).split("/")
            for i in range(len(parts) - 2, -1, -1):
                if parts[i] in include_roots:
                    rooted[candidate] = "/".join(parts[i + 1 :])
                    break
        exact = [c for c in candidates if rooted.get(c) == module]
        if exact:
            return exact
        if "/" not in module:
            return [c for c in candidates if "/" not in rooted.get(c, "")]
        return candidates

    def _resolve_by_name(
        self,
        target_token: str,
        resolution_map: dict[str, list[str]],
        curr_path: str,
        folded_maps: dict[str, dict[str, list[str]]] | None,
        fold_lang: str | None,
        src_lang: str | None,
        file_facts: dict[str, tuple[str, bool]] | None,
    ) -> str | None:
        """The name search: a token's full path, file name or stem, disambiguated
        by the path context the token carries (Stages 1-3 below)."""
        # The historical form: every dot becomes a separator, which is what
        # lets a package-style token ("pkg.utils") find utils.py.
        token_as_path = target_token.replace(".", "/").replace("\\", "/")
        bare_component = token_as_path.rsplit("/", 1)[-1]

        # #2668: that rewrite also shreds a relative import that carries its
        # own extension — "./b.sh" becomes "//b/sh", so the lookup key is the
        # *extension* ("sh"), nothing resolves, and shell/powershell/yaml/
        # javascript built no edges at all despite reporting dependency_links.
        # Read the token as a literal path first (leading "./" / "../"
        # stripped, dots left alone) and keep the dot rewrite as the last
        # fallback, so every token that resolved before still resolves the
        # same way — the path forms are only *tried* when they differ from
        # the token itself, i.e. exactly for relative and compound paths.
        literal_path = LEADING_RELATIVE_MARKER.sub("", target_token.replace("\\", "/"))
        literal_cmp = _without_extension(literal_path)

        # (lookup key, path context to disambiguate with in Stage 2), in
        # priority order and de-duplicated: exact token, literal relative
        # path, that path's final component, then the dot-rewritten
        # component. A key is compared against candidate paths with their
        # extension stripped, so the token's own extension comes off too.
        # A dict de-dupes by key with the first (highest-priority) context
        # winning, and preserves insertion order.
        lookup_forms: dict[str, str] = {}
        lookup_forms.setdefault(target_token, token_as_path)
        for form in (literal_path, literal_path.rsplit("/", 1)[-1]):
            if form and form != target_token:
                lookup_forms.setdefault(form, literal_cmp)
        # #10718: where a dot is part of the name (PowerShell `Az.Accounts`, ObjC `@import UIKit.UIView`), the
        # last dotted segment alone names another module: only the whole token is looked up.
        src_def = LANGUAGE_DEFINITIONS.get(src_lang or "", {})
        if not (src_def.get("dots_are_part_of_the_name") and "/" not in literal_path):
            lookup_forms.setdefault(bare_component, token_as_path)

        folded_hit = False
        match_cmp = token_as_path
        matched_key = None
        candidates = None

        # Stage 1: direct key lookup — handles full-path, bare-filename and
        # bare-stem tokens that match a stored key exactly (first form), the
        # #2668 literal-path forms next, and finally Stage 1b: compound
        # tokens (e.g. "service_b/utils" or "pkg.utils") are never stored as
        # map keys directly — resolution_map only holds full paths, bare
        # filenames and bare stems — so the dot-rewritten final component is
        # the last resort, giving Stage 2 something to disambiguate against.
        for key, cmp_context in lookup_forms.items():
            candidates = resolution_map.get(key)
            if candidates:
                match_cmp = cmp_context
                matched_key = key
                break

        # Stage 1c (#2540): case-insensitive-resolution languages retry the
        # same lookups case-folded, only after every exact-case form
        # misses — fortran `USE A` -> a.f90, cobol `COPY A.` -> a.cpy,
        # haskell `import A` -> a.hs. Scoped to the importing language's own
        # files so folding never invents a cross-language edge.
        # #8111: a source member is source in the importer's language, so exact-case candidates that are none of
        # that language (`COPY output` beside `output.txt`) do not stop the fold from finding `OUTPUT`.
        exact_candidates, exact_key = candidates, matched_key
        if (
            fold_lang
            and folded_maps is not None
            and (
                not candidates
                or (
                    file_facts
                    and src_lang in SOURCE_MEMBER_IMPORT_LANGS
                    and not any(self._is_source_member_lang(c, src_lang, file_facts) for c in candidates)
                )
            )
        ):
            lang_map = folded_maps.get(fold_lang)
            if lang_map:
                folded_hit = True
                candidates = None
                for key, cmp_context in lookup_forms.items():
                    candidates = lang_map.get(key.lower())
                    if candidates:
                        match_cmp = cmp_context
                        matched_key = key
                        break
                if not candidates and exact_candidates:
                    candidates, matched_key, folded_hit = exact_candidates, exact_key, False

        if not candidates:
            return None

        candidates = list(dict.fromkeys(candidates))  # de-dupe, preserve order
        target_langs = src_def.get("import_target_langs")
        if target_langs and file_facts and len(candidates) > 1:
            lang_filtered = [c for c in candidates if (file_facts.get(c) or ("", False))[0] in target_langs]
            if lang_filtered:
                candidates = lang_filtered
        target_exts = src_def.get("import_target_extensions")
        if target_exts:
            ext_filtered = [c for c in candidates if posixpath.splitext(c)[1].lower() in target_exts]
            candidates = ext_filtered
            if not candidates:
                return None
        include_roots = src_def.get("import_include_roots")
        if include_roots:
            candidates = self._within_include_roots(candidates, include_roots, match_cmp.strip("/"))
            if not candidates:
                return None
        preferred_ext = src_def.get("import_preferred_ext")
        if preferred_ext and len(candidates) > 1:
            stems = {self._stem_path(c) for c in candidates}
            if len(stems) == 1:
                pref = [c for c in candidates if posixpath.splitext(c)[1].lower() == preferred_ext]
                if len(pref) == 1:
                    candidates = pref
        if len(candidates) == 1:
            # #3544: in a language whose import path IS the file path, a token
            # that spells a package path (`starlette.requests`) only names a
            # file ending in that path. The one local `requests.py` is somebody
            # else's module, not a unique match. Only a match made through the
            # token's LAST SEGMENT is checked: a token that matched as a whole
            # file name or path (`dofile("x.lua")`) already named its file.
            if (
                src_lang in MODULE_PATH_MIRROR_LANGS
                and matched_key == bare_component
                and bare_component != target_token
                and "/" in match_cmp.strip("/")
            ):
                stem = self._stem_path(candidates[0])
                cmp_path = match_cmp.strip("/")
                if folded_hit:
                    stem, cmp_path = stem.lower(), cmp_path.lower()
                if not (stem == cmp_path or stem.endswith("/" + cmp_path)):
                    return None
            # #4265: a source member (COBOL COPY, PL/I %INCLUDE, HLASM COPY) is source in the
            # importer's own language -- the rule `_narrow_ambiguous` applies to several
            # candidates holds for one too. The only `A` in the repository being A.hlasm does
            # not make it what COBOL's `COPY A` copies (che4z lsp fixtures: TEST.CBL,
            # testing_A.cpy -> A.hlasm / B.hlasm); like #3001's Python `import base64` ->
            # base64.c, a cross-language name match is no edge.
            # A BMS mapset is the one exception for COBOL: its symbolic map is a copybook generated
            # from it (`source_members_generated_from`).
            if file_facts and src_lang in SOURCE_MEMBER_IMPORT_LANGS:
                cand_lang = (file_facts.get(candidates[0]) or ("", False))[0]
                generated_from = LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("source_members_generated_from", ())
                if cand_lang != src_lang and cand_lang not in generated_from:
                    return None
            return candidates[0]

        # Stage 2: multiple files share this name/stem — disambiguate using
        # any path context already present in the token, comparing against
        # each candidate's path with its extension stripped. A case-folded
        # hit compares case-folded here too, for consistency with Stage 1c.
        cmp_token = match_cmp.lower() if folded_hit else match_cmp
        if folded_hit:
            path_matches = [c for c in candidates if self._stem_path(c).lower().endswith(cmp_token)]
        else:
            path_matches = [c for c in candidates if self._stem_path(c).endswith(cmp_token)]
        # #3641: the preferred extension again, once the path context has left one stem
        # (`chibi/test` among every `test.*`: test.sld, not the test.scm it includes).
        if preferred_ext and len(path_matches) > 1 and len({self._stem_path(c) for c in path_matches}) == 1:
            path_matches = [
                c for c in path_matches if posixpath.splitext(c)[1].lower() == preferred_ext
            ] or path_matches
        if len(path_matches) == 1:
            return path_matches[0]

        # Stage 2b (#3665, import contract C8): still several -- two paths to one
        # file are one candidate, and the same file in parallel source trees for
        # different builds (`scala-2/` beside `scala-3/`, `jvm/` beside `js/`)
        # means the copy the importer's own build compiles.
        is_relative = target_token.replace("\\", "/").startswith(("./", "../"))
        if not is_relative:
            # A symlinked copy is the same file, not a second candidate -- only
            # once the token's own path context has failed to pick one, so
            # `<SDWebImage/X.h>` keeps naming the include/ path it spells. A bare
            # file name has no path context to fail (`"X.h"` compares as `X/h`
            # and matches nothing), so its collapsed pair is treated like any
            # single same-named file, which Stage 1 returns without context too.
            # A token that spells a directory no candidate has stays unmatched
            # (`<SDWebImage/X.h>` for a file that only lives under MapKit/).
            bare_name = "/" not in target_token.replace("\\", "/")
            pool = self._collapse_same_file(path_matches or (candidates if bare_name else []))
            if len(pool) == 1:
                return pool[0]
        if len(path_matches) > 1 and not is_relative:
            variant = self._build_variant(path_matches, curr_path)
            if variant is not None:
                return variant
            # #6266: a C-family include searched from the importer's own module tree
            if LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("include_names_file_literally"):
                nearest = self._nearest_tree(path_matches, curr_path)
                if nearest is not None:
                    return nearest
        elif (
            not path_matches
            and not is_relative
            and len(candidates) > 1
            and LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("include_names_file_literally")
        ):
            # #10128: the token's path context picked none -- a bare `"Utilities.h"`, or a framework prefix no
            # directory has (`<AsyncDisplayKit/ASVideoNode.h>`) -- so the same-named headers are all that is
            # left; the one in the importer's own tree is the one its include path reaches (same rule as
            # #6266). Needs a shared directory and no tie: `<SDWebImage/X.h>` for a file that lives only under
            # a sibling module (nothing shared) stays unmatched.
            nearest = self._nearest_tree(self._collapse_same_file(candidates), curr_path)
            if nearest is not None:
                return nearest

        # Stage 3 (#3199): the token carries no path context that separates
        # these candidates. Dropping the edge outright threw away most real
        # COBOL copybook dependencies -- every `COPY CUSTCOPY` in
        # zopeneditor-sample (the member exists under two libraries) and 36 of
        # CBSA's 119 (`ACCTCTRL` names a .cpy, a .cbl, a .jcl and a .lked).
        # Narrow on what the repository actually knows, and only then give up.
        #
        # SCOPED TO `SOURCE_MEMBER_IMPORT_LANGS`, deliberately. #261 decided
        # that an ambiguous bare stem draws no edge, and for an ordinary
        # `import utils` that is still the honest answer: the resolver has no
        # model of the language's own module search order, and the nearest
        # same-named file is a guess dressed up as a rule. A `COPY` names a
        # library MEMBER, which is a much narrower relation -- same-language
        # source, never a program, found by searching a library list -- and
        # that is what the steps below can actually reason about. Widening this
        # to another language means overturning #261 for it, with evidence.
        #
        # Two shapes are NOT narrowed even there, because both are positive
        # evidence against every candidate rather than an absence of evidence:
        # an empty `path_matches` (the token spelled out a path no candidate
        # has), and a token that led with `./` or `../`, which names one exact
        # location relative to the importer -- PL/I's `%INCLUDE` is the member
        # form that can carry a quoted path.
        if file_facts and path_matches and not is_relative and src_lang in SOURCE_MEMBER_IMPORT_LANGS:
            narrowed = self._narrow_ambiguous(path_matches, curr_path, src_lang, file_facts)
            if narrowed is not None:
                return narrowed

        # Still ambiguous — skip rather than misattribute.
        self.logger.debug(
            f"Ambiguous import token '{target_token}' matches {len(candidates)} "
            f"files {candidates}; skipping edge from '{curr_path}'."
        )
        return None

    def _resolve_url_reference(self, url: str, curr_path: str, resolution_map: dict[str, list[str]]) -> str | None:
        """#10126: the file a page's `src` / `href` URL names, or None. Never the name search.

        The query and fragment are dropped, `\\` reads as `/` and `%xx` is decoded. A relative
        reference is exactly that path from the page's directory. A root-absolute `/x` (Razor `~/x`)
        is `x` at the scan root, else under the page's nearest ancestor holding it, else the one
        path ending in it (a served `public/` or `static/` root). Scheme and `//host` URLs, template
        expressions, directory references and paths leaving the scan root draw no edge.
        """
        url = url.strip().replace("\\", "/")
        if url.startswith("//") or _URL_SCHEME.match(url) or _URL_TEMPLATE.search(url):
            return None
        path = nfc(unquote(url.split("#", 1)[0].split("?", 1)[0]))
        if path.rsplit("/", 1)[-1] in ("", ".", ".."):
            return None
        rooted = path.startswith(("/", "~/"))
        path = posixpath.normpath(path.removeprefix("~").lstrip("/") if rooted else path)
        here = posixpath.dirname(curr_path.replace("\\", "/"))
        if not rooted:
            return self._by_norm_path.get(posixpath.normpath(posixpath.join(here, path)))
        if path == ".." or path.startswith("../"):
            return None
        parts = here.split("/") if here else []
        for depth in (0, *range(len(parts), 0, -1)):
            hit = self._by_norm_path.get(posixpath.join(*parts[:depth], path))
            if hit is not None:
                return hit
        return self._resolve_path_tail(path, resolution_map)

    def _resolve_stylesheet(self, spec: str, curr_path: str, resolution_map: dict[str, list[str]]) -> str | None:
        """#10126: the file a CSS / Less / Stylus / PostCSS `@import` names, or None.

        The target is a URL (`_resolve_url_reference`): a miss, a package name or a `~pkg` path draws
        no edge. Less and Stylus also try their own suffix on a target written without one.
        """
        hit = self._resolve_url_reference(spec, curr_path, resolution_map)
        suffix = posixpath.splitext(curr_path)[1].lower()
        if hit is None and suffix in (".less", ".styl") and not posixpath.splitext(spec)[1] and "?" not in spec:
            return self._resolve_url_reference(spec + suffix, curr_path, resolution_map)
        return hit

    def _resolve_sass(self, spec: str, curr_path: str, resolution_map: dict[str, list[str]]) -> str | None:
        """#10126: the file a Sass `@use` / `@forward` / `@import` target loads, or None.

        From the importer's directory: `x` or its partial `_x` as `.scss` / `.sass`, then as
        `.css`, then the directory's `_index` / `index`. A written extension tries only that
        name and its partial. The first tier with a file wins; two files in it are ambiguous
        (Sass rejects that) and draw no edge. A miss that is not `./` / `../` may sit on a
        load path: only a multi-segment target with one matching path tail is claimed.
        `sass:` modules, URLs, `~` / `@scope` packages and interpolations draw no edge.
        """
        spec = spec.replace("\\", "/")
        if not spec or "#{" in spec or _SASS_EXTERNAL.match(spec):
            return None
        head, name = posixpath.split(spec.rstrip("/"))
        if name in ("", ".", ".."):
            tiers = [[posixpath.join(spec, i + e) for i in ("_index", "index") for e in _SASS_SUFFIXES]]
        elif name.lower().endswith((*_SASS_SUFFIXES, ".css")):
            tiers = [[spec, posixpath.join(head, "_" + name)]]
        else:
            tiers = [
                [posixpath.join(head, p + name + e) for p in ("", "_") for e in exts]
                for exts in (_SASS_SUFFIXES, (".css",))
            ]
            tiers.append([posixpath.join(spec, i + e) for i in ("_index", "index") for e in _SASS_SUFFIXES])

        here = posixpath.dirname(curr_path.replace("\\", "/"))
        for tier in tiers:
            paths = (posixpath.normpath(posixpath.join(here, t)) for t in tier)
            hits = {self._by_norm_path[p] for p in paths if p in self._by_norm_path}
            if hits:
                return hits.pop() if len(hits) == 1 else None

        if spec.startswith(".") or "/" not in spec.rstrip("/"):
            return None
        for tier in tiers:
            tails = [posixpath.normpath(t) for t in tier]
            hits = {
                c
                for tail in tails
                for c in resolution_map.get(posixpath.basename(tail), ())
                if self._path_ends_with(c, tail)
            }
            if hits:
                return hits.pop() if len(hits) == 1 else None
        return None

    def _resolve_from_importer_dir(
        self,
        target_token: str,
        curr_path: str,
        resolution_map: dict[str, list[str]],
        src_lang: str | None,
        file_facts: dict[str, tuple[str, bool]] | None,
    ) -> str | None:
        """#3553/#3552: the file a token names RELATIVE TO THE IMPORTER, or None.

        `dirname(importer)/token` exactly. A token without an extension
        (`./db`, `require_relative 'request'`) then takes the one file with that
        extension-less path, else that path's `index` file (`./lib` ->
        lib/index.ts); a token spelled with an emitted JS extension also takes a
        TypeScript source there -- `./x.js` is `x.ts` in an ESM package, whose
        compiler maps the emitted name back (#3552). Any other extension names
        exactly that file. Several same-path
        files (`x.ts` beside `x.js`) are narrowed to the importer's language;
        still several, and nothing is claimed.
        """
        token = target_token.replace("\\", "/")
        base = posixpath.normpath(posixpath.join(posixpath.dirname(curr_path.replace("\\", "/")), token))
        if base == ".." or base.startswith("../"):
            return None
        js = bool(LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("bare_import_names_package"))
        directory = js and _JS_DIRECTORY_SPEC.search(token) is not None
        if js and base == ".":
            base = ""
        exact = self._by_norm_path.get(base)
        if exact is not None:
            return exact
        if directory:
            return self._resolve_directory(base, curr_path, resolution_map, src_lang, file_facts)
        # #10128: `#include <ostream>` beside an `ostream.h` names the file `ostream`, never that header.
        if not posixpath.splitext(base)[1] and LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get(
            "include_names_file_literally"
        ):
            return None
        # A token WITH an extension names that file: `<poll.h>` is never poll.c.
        # The one exception is the ESM spelling of a TypeScript source (#3552).
        ext = posixpath.splitext(base)[1].lower()
        if ext and ext not in _ESM_EMITTED_EXTS:
            if not js:
                return None
            ext = ""  # #10124: a dotted module name (`./user.service`), not an extension
        allowed = _ESM_SOURCE_EXTS if ext else None
        target_exts = LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("import_target_extensions")
        stem = _without_extension(base) if ext else base
        for want in (stem, posixpath.join(base, "index")):
            name = posixpath.basename(want)
            same = [
                c
                for c in dict.fromkeys(resolution_map.get(name, ()))
                if self._stem_path(c) == want
                and (allowed is None or c.lower().endswith(allowed))
                and (not target_exts or posixpath.splitext(c)[1].lower() in target_exts)
            ]
            if len(same) > 1 and file_facts:
                same = [c for c in same if (file_facts.get(c) or ("", False))[0] == src_lang] or same
            if len(same) == 1:
                return same[0]
            if same or not js:
                continue
            # #10124: `x.d.ts` before `x/index`, as the compiler tries them; a directory's manifest before its index.
            if want == stem:
                hit = self._declaration_file(stem, ext, src_lang)
                if hit is None and not ext:
                    hit = self._manifest_entry(base, curr_path)
            else:
                hit = None if ext else self._declaration_file(want, ext, src_lang)
            if hit is not None:
                return hit
        return None

    def _declaration_file(self, stem: str, ext: str, src_lang: str | None) -> str | None:
        """#10124: the declaration file at `stem`, for a TypeScript importer only: it holds no code Node can load."""
        if src_lang != "typescript":
            return None
        for suffix in _DECLARATION_EXTS.get(ext, ()):
            hit = self._by_norm_path.get(stem + suffix)
            if hit is not None:
                return hit
        return None

    def _manifest_entry(self, directory: str, curr_path: str) -> str | None:
        """#10124: the file `<directory>/package.json` names with `module` / `main`."""
        if self.root is None:
            return None
        pkg = owning_package(self.root, directory, self._packages)
        if pkg is None or pkg.dir != directory:
            return None
        for target in pkg.main:
            hit = self._declared_file(pkg.dir, target)
            if hit is not None and hit != curr_path:
                return hit
        return None

    def _resolve_directory(
        self,
        directory: str,
        curr_path: str,
        resolution_map: dict[str, list[str]],
        src_lang: str | None,
        file_facts: dict[str, tuple[str, bool]] | None,
    ) -> str | None:
        """#10124: a JS/TS directory import (`.`, `..`, `./lib/`): its manifest's entry, else its `index`."""
        hit = self._manifest_entry(directory, curr_path)
        if hit is None:
            want = posixpath.join(directory, "index")
            same = [
                c for c in dict.fromkeys(resolution_map.get(posixpath.basename(want), ())) if self._stem_path(c) == want
            ]
            if len(same) > 1 and file_facts:
                same = [c for c in same if (file_facts.get(c) or ("", False))[0] == src_lang] or same
            hit = same[0] if len(same) == 1 else None
            if not same:
                hit = self._declaration_file(want, "", src_lang)
        return None if hit == curr_path else hit

    def _resolve_tsconfig(
        self,
        specifier: str,
        curr_path: str,
        resolution_map: dict[str, list[str]],
        src_lang: str | None,
        file_facts: dict[str, tuple[str, bool]] | None,
    ) -> str | None:
        """#10124: a bare specifier a tsconfig / jsconfig `paths` or `baseUrl` places in the repository."""
        if self.root is None:
            return None
        if self._tsconfig is None:
            self._tsconfig = TsConfigPaths(self.root)
        for path in self._tsconfig.candidates(specifier, curr_path, src_lang == "javascript"):
            # A scan-relative path is a relative import from the root.
            hit = self._resolve_from_importer_dir("./" + path, "", resolution_map, src_lang, file_facts)
            if hit is not None and hit != curr_path:
                return hit
        return None

    def _resolve_module_tree(self, module: str, curr_path: str) -> str | None:
        """#3554: the file a Rust `mod module;` in `curr_path` declares, or None.

        The owner's module directory is the file's own directory for a mod.rs or
        a crate root (lib.rs, main.rs, build.rs, a file directly in tests/,
        examples/ or benches/, a src/bin target), else `<dir>/<stem>/` (Rust 2018
        non-mod-rs modules); the module is `module.rs` or `module/mod.rs` there.
        """
        cur = curr_path.replace("\\", "/")
        directory, name = posixpath.split(cur)
        # A crate root (lib.rs, main.rs, build.rs, an integration test, example,
        # bench or src/bin target) and a mod.rs own their directory.
        owns_directory = (
            name in _MODULE_TREE_OWNERS
            or posixpath.basename(directory) in _CRATE_ROOT_DIRS
            or directory == "src/bin"
            or directory.endswith("/src/bin")
        )
        owner = directory if owns_directory else posixpath.join(directory, posixpath.splitext(name)[0])
        for rel in (posixpath.join(owner, module + ".rs"), posixpath.join(owner, module, "mod.rs")):
            hit = self._by_norm_path.get(posixpath.normpath(rel) if owner else rel)
            if hit is not None:
                return hit
        return None

    def _resolve_solidity_import(
        self, specifier: str, curr_path: str, resolution_map: dict[str, list[str]]
    ) -> str | None:
        """#10718: a non-relative Solidity import: a remapping, a path from a project root, a
        package in the repository, or a library's `src/` / `contracts/`; else no edge."""
        directories = ancestors(curr_path)
        if self.root is not None:
            importer = curr_path.replace("\\", "/")
            for directory in directories:
                if directory not in self._remappings:
                    self._remappings[directory] = declared_remappings(self.root, directory)
                within = importer[len(directory) + 1 :] if directory else importer
                mapped = remapped_path(self._remappings[directory], specifier, within)
                if mapped is not None:
                    # The project's own word: a target outside the scan draws no edge.
                    return self._by_norm_path.get(posixpath.normpath(posixpath.join(directory, mapped)))
        for directory in directories:
            hit = self._by_norm_path.get(posixpath.normpath(posixpath.join(directory, specifier)))
            if hit is not None:
                return hit
        hit = self._resolve_path_tail(specifier, resolution_map, curr_path)
        if hit is not None:
            return hit
        name, subpath = split_specifier(specifier)
        rest = subpath.removeprefix("./")
        if rest == ".":
            return None
        if self.root is not None:
            packaged = []
            for path in dict.fromkeys(resolution_map.get(rest.rsplit("/", 1)[-1], ())):
                norm = path.replace("\\", "/")
                if norm != rest and not norm.endswith("/" + rest):
                    continue
                directory = norm[: -len(rest)].rstrip("/")
                pkg = owning_package(self.root, directory, self._packages)
                if pkg is not None and pkg.dir == directory and pkg.name == name:
                    packaged.append(path)
            if len(packaged) == 1:
                return packaged[0]
        # Foundry's own default for a library: `forge-std/Test.sol` is lib/forge-std/src/Test.sol.
        for source_dir in ("src", "contracts"):
            hit = self._resolve_path_tail(f"{name}/{source_dir}/{rest}", resolution_map, curr_path)
            if hit is not None:
                return hit
        return None

    def _resolve_self_reference(self, specifier: str, curr_path: str) -> str | None:
        """#3789: `from "zod/v4"` inside zod -> the file zod's package.json `exports` declares.

        Only the nearest package.json (the importing file's own package) is consulted, and
        only when its `name` is the specifier's package. See core/package_self_reference.py.
        """
        if self.root is None:
            return None
        pkg = owning_package(self.root, posixpath.dirname(curr_path.replace("\\", "/")), self._packages)
        if pkg is None or not pkg.name:
            return None
        name, subpath = split_specifier(specifier.replace("\\", "/"))
        if name != pkg.name:
            return None
        for target in export_targets(pkg, subpath):
            hit = self._declared_file(pkg.dir, target)
            if hit is not None and hit != curr_path:
                return hit
        return None

    def _subpath_targets(self, specifier: str, curr_path: str) -> tuple[str, list[str]] | None:
        """#10124: (package dir, targets) the nearest package.json's `imports` declares for a `#alias`."""
        if self.root is None or not specifier.startswith("#"):
            return None
        pkg = owning_package(self.root, posixpath.dirname(curr_path.replace("\\", "/")), self._packages)
        if pkg is None:
            return None
        targets = import_targets(pkg, specifier)
        return None if targets is None else (pkg.dir, targets)

    def _is_external_alias(self, specifier: str, curr_path: str) -> bool:
        """#10124: `specifier` is a declared `#alias` none of whose targets is a file of its package."""
        declared = self._subpath_targets(specifier, curr_path)
        return declared is not None and not any(t.startswith("./") for t in declared[1])

    def _resolve_subpath_import(self, specifier: str, curr_path: str) -> str | None:
        """#10124: `from "#utils"` -> the file the package's own `imports` map declares for it."""
        declared = self._subpath_targets(specifier, curr_path)
        if declared is None:
            return None
        package_dir, targets = declared
        for target in targets:
            hit = self._declared_file(package_dir, target)
            if hit is not None and hit != curr_path:
                return hit
        return None

    def _resolve_workspace_sibling(self, specifier: str, curr_path: str) -> str | None:
        """#4254: `from "@scope/other"` in a monorepo workspace -> the sibling package's declared entry."""
        if self.root is None:
            return None
        if self._workspace_pkgs is None:
            self._workspace_pkgs = workspace_packages(self.root)
        if not self._workspace_pkgs:
            return None
        name, subpath = split_specifier(specifier.replace("\\", "/"))
        pkg = self._workspace_pkgs.get(name)
        if pkg is None:
            return None
        for target in export_targets(pkg, subpath):
            hit = self._declared_file(pkg.dir, target)
            if hit is not None and hit != curr_path:
                return hit
        return None

    def _is_declared_dependency(self, specifier: str, curr_path: str) -> bool:
        """#10124: `specifier` names a package outside the repo on the manifests' own word: `node:x`, or a dependency a
        package.json at or above the importer declares that is no workspace sibling and no local `file:` / `link:`
        path. Anything else (a tsconfig alias, a baseUrl path, an undeclared name) is not known to be external."""
        if specifier.startswith("node:"):
            return True
        if self.root is None:
            return False
        if self._workspace_pkgs is None:
            self._workspace_pkgs = workspace_packages(self.root)
        name = split_specifier(specifier)[0]
        if name in self._workspace_pkgs:
            return False
        directory = posixpath.dirname(curr_path.replace("\\", "/")).strip("/")
        while True:
            if name in self._manifest_dependencies(directory):
                return True
            if not directory:
                return False
            directory = posixpath.dirname(directory)

    def _manifest_dependencies(self, directory: str) -> frozenset[str]:
        """The registry packages `<directory>/package.json` depends on (empty with no readable manifest)."""
        if directory not in self._dependencies:
            names: set[str] = set()
            manifest = os.path.join(self.root or "", directory, "package.json")
            try:
                if os.path.isfile(manifest) and os.path.getsize(manifest) <= _MAX_MANIFEST_BYTES:
                    data = json.loads(read_source(manifest).text)
                    for field in _DEPENDENCY_FIELDS:
                        table = data.get(field) if isinstance(data, dict) else None
                        if isinstance(table, dict):
                            names.update(
                                k for k, v in table.items() if not str(v).startswith(_LOCAL_DEPENDENCY_PREFIXES)
                            )
            except (OSError, ValueError):
                logging.debug("Unreadable package.json in '%s': no dependencies read.", directory, exc_info=True)
            self._dependencies[directory] = frozenset(names)
        return self._dependencies[directory]

    def _declared_file(self, package_dir: str, target: str) -> str | None:
        """The scanned file a package.json target (`./src/index.ts`, `./v4/index.js`) names:
        that file, else, when it is build output (`./dist/x.js`), the source it is emitted from."""
        if not target.startswith("./") or ".." in target.split("/"):
            return None
        rel = posixpath.normpath(posixpath.join(package_dir, target))
        hit = self._scanned_spelling(rel)
        if hit is not None or self.root is None:
            return hit
        if self._tsconfig is None:
            self._tsconfig = TsConfigPaths(self.root)
        source = self._tsconfig.source_path(package_dir, rel)
        return None if source is None else self._scanned_spelling(source)

    def _scanned_spelling(self, rel: str) -> str | None:
        """The scanned file the path `rel` names: exactly that file, its emitted-spelling source (`.js` -> `.ts`),
        or, for an extensionless / directory path, the file with a source extension or an `index`."""
        stem, ext = posixpath.splitext(rel)
        exact = self._by_norm_path.get(rel)
        if exact is not None:
            return exact
        if ext in _ESM_EMITTED_EXTS:
            names = [stem + e for e in _ESM_SOURCE_EXTS if e not in _ESM_EMITTED_EXTS and e != ".d.ts"]
        elif not ext:
            names = [rel + e for e in _ESM_SOURCE_EXTS] + [posixpath.join(rel, "index" + e) for e in _ESM_SOURCE_EXTS]
        else:
            return None
        for name in names:
            hit = self._by_norm_path.get(name)
            if hit is not None:
                return hit
        return None

    def _resolve_path_mirror(
        self,
        target_token: str,
        resolution_map: dict[str, list[str]],
        src_lang: str | None,
        file_facts: dict[str, tuple[str, bool]] | None,
    ) -> str | None:
        """A JS/TS bare specifier's local file, or None (it names a package).

        Less an alias prefix (`@/`, `~/`, `#`), the specifier must be the TAIL of
        one file's path: `@/components/Button` -> src/components/Button.tsx, or
        its `index` file. An un-aliased single segment (`ejs`, `lodash`) is always
        a package -- the name search used to link it to express's
        test/acceptance/ejs.js -- and `zod/mini` is not zod's fixtures/mini.ts
        (that path does not end in `zod/mini`). An emitted `.js` spelling also
        takes a TypeScript source (#3552); several matches draw no edge.
        """
        token = target_token.replace("\\", "/")
        rest = _JS_ALIAS_PREFIX.sub("", token, count=1)
        if rest == token and "/" not in token:
            return None
        rest = rest.strip("/")
        ext = posixpath.splitext(rest)[1].lower()
        if ext and ext not in _ESM_EMITTED_EXTS:
            # `bootstrap/dist/css/bootstrap.css`: exactly that file name, at that path tail.
            name = rest.rsplit("/", 1)[-1]
            same = [c for c in dict.fromkeys(resolution_map.get(name, ())) if self._path_ends_with(c, rest)]
            return same[0] if len(same) == 1 else None
        allowed = _ESM_SOURCE_EXTS if ext else None
        stem = _without_extension(rest) if ext else rest
        for want in (stem, stem + "/index"):
            name = want.rsplit("/", 1)[-1]
            same = [
                c
                for c in dict.fromkeys(resolution_map.get(name, ()))
                if self._path_ends_with(self._stem_path(c), want) and (allowed is None or c.lower().endswith(allowed))
            ]
            if len(same) > 1 and file_facts:
                same = [c for c in same if (file_facts.get(c) or ("", False))[0] == src_lang] or same
            if len(same) == 1:
                return same[0]
        return None

    def _resolve_path_tail(
        self, tail: str, resolution_map: dict[str, list[str]], curr_path: str | None = None
    ) -> str | None:
        """The one file whose path ends with the whole `tail`, or None.

        #3665: several such files are narrowed the way Stage 2b narrows a name
        match -- one file behind several paths (a symlink), then the importer's
        own build variant (`scala-2/` vs `scala-3/`) when `curr_path` is given.
        """
        tail = tail.strip("/")
        name = tail.rsplit("/", 1)[-1]
        same = [c for c in dict.fromkeys(resolution_map.get(name, ())) if self._path_ends_with(c, tail)]
        if len(same) > 1:
            same = self._collapse_same_file(same)
            if len(same) > 1 and curr_path is not None:
                variant = self._build_variant(same, curr_path)
                return variant
        return same[0] if len(same) == 1 else None

    def _resolve_variable_path(
        self, target_token: str, curr_path: str, resolution_map: dict[str, list[str]]
    ) -> str | None:
        """#3598: a shell path behind a variable. What follows the last expansion's
        first `/` is literal: a bare name is tried beside the importing file (the
        common `$DIR` = the script's own directory), and any tail must be a whole
        path tail of one file. The stem alone never decides -- `$rvm_path/scripts/
        completion` is not lib/completion.bash.

        #3641: a spelled-out script directory (`_SHELL_SCRIPT_DIR`) names one location
        and nothing else. A `$DIR/../x` is tried from the importing file's directory;
        failing that, only a tail that still names a directory is searched. Any other
        command substitution is not assumed to be the script's directory."""
        if target_token.startswith("~"):
            return None
        here = posixpath.dirname(curr_path.replace("\\", "/"))
        script_dir = _SHELL_SCRIPT_DIR.match(target_token)
        if script_dir:
            rest = target_token[script_dir.end() :].replace('"', "").replace("'", "")
            if not rest.startswith("/"):
                return None
            up = (script_dir.group("up") or "").lstrip("/")
            return self._by_norm_path.get(posixpath.normpath(posixpath.join(here, up, rest.lstrip("/"))))
        literal = _after_last_expansion(target_token)
        if literal is None or "/" not in literal:
            return None
        tail = literal[literal.find("/") + 1 :].strip("/\"' ")
        # a `*` is a glob or an operator's pattern (`${DIR%/*}`): not a path to collapse
        if not tail or "*" in tail:
            return None
        tail = posixpath.normpath(tail)
        if tail in (".", ".."):
            return None
        substituted = "$(" in target_token or "`" in target_token
        climbs = tail.startswith("../")
        if climbs or "/" not in tail:
            if not substituted:
                beside = self._by_norm_path.get(posixpath.normpath(posixpath.join(here, tail)))
                if beside is not None:
                    return beside
            tail = LEADING_RELATIVE_MARKER.sub("", tail)
            if (climbs or substituted) and "/" not in tail:
                return None
        return self._resolve_path_tail(tail, resolution_map)

    def _resolve_swift_scoped(
        self,
        target_token: str,
        resolution_map: dict[str, list[str]],
        curr_path: str,
        file_facts: dict[str, tuple[str, bool]] | None,
    ) -> str | None:
        """The one file `_swift_scoped_hits` finds; zero or several give a single-target caller no file."""
        hits = self._swift_scoped_hits(target_token, resolution_map, curr_path, file_facts)
        return hits[0] if len(hits) == 1 else None

    def _swift_scoped_hits(
        self,
        target_token: str,
        resolution_map: dict[str, list[str]],
        curr_path: str,
        file_facts: dict[str, tuple[str, bool]] | None,
    ) -> list[str]:
        """#3798: `Mod.Name[.Nested]` -> every Swift file declaring `Name` (a nested name falls
        back to its owner) under a directory named `Mod`, the SwiftPM target's default location
        (`Sources/Mod/...`). A name declared in several files of the target (an `extension` in
        another file) gets an edge to each; none draws no edge."""
        parts = target_token.split(".")
        if len(parts) < 2:
            return []
        module, name = parts[0], parts[1]

        def in_target(candidates: Iterable[str]) -> list[str]:
            hits = [
                c
                for c in dict.fromkeys(candidates)
                if module in posixpath.dirname(c.replace("\\", "/")).split("/")
                and c.endswith(".swift")
                and (not file_facts or (file_facts.get(c) or ("", False))[0] == "swift")
            ]
            if not _is_test_path(curr_path):
                hits = [c for c in hits if not _is_test_path(c)]
            return hits

        hits = in_target(self._declared_in.get(name, ()))
        # No extracted declaration: the file named after the type, in the target's directory.
        if not hits:
            hits = in_target(resolution_map.get(name, ()))
        return hits

    def _resolve_declaration_hits(
        self,
        target_token: str,
        curr_path: str,
        file_facts: dict[str, tuple[str, bool]] | None,
        src_lang: str | None,
    ) -> list[str]:
        """#3596/#4125: every file of the importer's language that declares
        `parts[-1]` and sits under a directory ending in `a/b` (or, for flat
        module-declaration languages like Fortran/Tcl, declares `target_token` directly).

        #10715: where no directory mirrors the package, the files whose header names it and declare the
        name at top level. A language with `import_declaration_separator` (PHP) reads the header only."""
        if LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("imports_declaration_is_flat"):
            key = target_token.casefold() if src_lang in CASE_INSENSITIVE_IMPORT_LANGS else target_token
            hits = [
                c
                for c in dict.fromkeys(self._declared_in.get(key, ()))
                if not file_facts or (file_facts.get(c) or ("", False))[0] == src_lang
            ]
            if not _is_test_path(curr_path):
                non_test = [c for c in hits if not _is_test_path(c)]
                if non_test:
                    hits = non_test
            if len(hits) > 1:
                nearest = self._nearest_tree(hits, curr_path)
                if nearest is not None:
                    return [nearest]
            return hits
        separator = LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("import_declaration_separator")
        if separator and separator not in target_token:
            return []
        separator = separator or "."
        parts = target_token.strip(separator).split(separator)
        if len(parts) < 2:
            return []

        def importable(paths: list[str]) -> list[str]:
            same = [
                c for c in dict.fromkeys(paths) if not file_facts or (file_facts.get(c) or ("", False))[0] == src_lang
            ]
            # A test's helper of the same name is not what production code imports
            # (a Kotlin test `fun joinToCode()` beside an unextracted main one).
            return same if _is_test_path(curr_path) else [c for c in same if not _is_test_path(c)]

        mirrored: list[str] = []
        if separator == ".":
            package_dir = "/".join(parts[:-1])
            mirrored = importable(
                [
                    c
                    for c in self._declared_in.get(parts[-1], ())
                    if self._path_ends_with(posixpath.dirname(c.replace("\\", "/")), package_dir)
                ]
            )
        return mirrored or importable(self._package_decls.get((separator.join(parts[:-1]), parts[-1]), []))

    def _resolve_unit(
        self,
        target_token: str,
        curr_path: str,
        file_facts: dict[str, tuple[str, bool]] | None,
        src_lang: str | None,
    ) -> str | None:
        """#3641: the one file declaring the compilation unit `target_token`, or None.

        A spec (`.ads`) stands for its unit over the body. Several remaining declarers are picked
        by the path: the importer's own directory, else its parallel tree (contract C8), and
        where the path says nothing by the GNAT project files (#10126, core/ada_projects.py).
        No nearest-tree guess (#261).
        """
        key = target_token.casefold() if src_lang in CASE_INSENSITIVE_IMPORT_LANGS else target_token
        hits = [
            c
            for c in dict.fromkeys(self._declared_in.get(key, ()))
            if not file_facts or (file_facts.get(c) or ("", False))[0] == src_lang
        ]
        if not _is_test_path(curr_path):
            hits = [c for c in hits if not _is_test_path(c)] or hits
        hits = [c for c in hits if not c.lower().endswith(".adb")] or hits
        hits = self._collapse_same_file([c for c in hits if c != curr_path])
        if len(hits) <= 1:
            return hits[0] if hits else None
        here = posixpath.dirname(curr_path.replace("\\", "/"))
        beside = [c for c in hits if posixpath.dirname(c.replace("\\", "/")) == here]
        if len(beside) == 1:
            return beside[0]
        picked = None if beside else self._build_variant(hits, curr_path, named=False)
        if picked is None and src_lang == "ada" and self._ada_projects is not None:
            picked = self._ada_projects.pick(curr_path, hits)
        return picked

    def _resolve_declaration(
        self,
        target_token: str,
        curr_path: str,
        file_facts: dict[str, tuple[str, bool]] | None,
        src_lang: str | None,
    ) -> str | None:
        """#3596: `a.b.name` -> the one file of the importer's language that
        declares `name` and sits under a directory ending in a/b."""
        hits = self._resolve_declaration_hits(target_token, curr_path, file_facts, src_lang)
        return hits[0] if len(hits) == 1 else None

    def _resolve_literal_file(self, target_token: str, resolution_map: dict[str, list[str]]) -> str | None:
        """The one file whose name is exactly the token's last segment and whose
        path ends with the token (`<chrono>` -> .../chrono, `<QtCore/QString>`
        -> .../QtCore/QString), or None. A same-stem `chrono.h` never matches."""
        token = LEADING_RELATIVE_MARKER.sub("", target_token.replace("\\", "/")).strip("/")
        if not token:
            return None
        name = token.rsplit("/", 1)[-1]
        same = [c for c in dict.fromkeys(resolution_map.get(name, ())) if self._path_ends_with(c, token)]
        return same[0] if len(same) == 1 else None

    def _spells_file(self, target_token: str, path: str) -> bool:
        """#10715: the token carries `path`'s extension and `path` ends with it: an include, not a module name."""
        token = LEADING_RELATIVE_MARKER.sub("", target_token.replace("\\", "/")).strip("/")
        return bool(posixpath.splitext(token)[1]) and self._path_ends_with(path, token)

    def _resolve_header_forwarder(self, target_token: str, resolution_map: dict[str, list[str]]) -> str | None:
        """#6266: `<de/EmbeddedApp>` -> .../de/embeddedapp.h, or None.

        A directory-qualified, extensionless include with a capital in its name is a generated forwarder header
        (Doomsday's `de/`, Qt's `QtCore/QString`): the build writes it, so the repository holds only the lowercase
        header it forwards to. One such header under the token's directory is the file; several claim nothing.
        """
        token = LEADING_RELATIVE_MARKER.sub("", target_token.replace("\\", "/")).strip("/")
        directory, _, name = token.rpartition("/")
        if not directory or name == name.lower():
            return None
        same = [
            c
            for ext in (".h", ".hpp", ".hh", ".hxx")
            for c in dict.fromkeys(resolution_map.get(name.lower() + ext, ()))
            if self._path_ends_with(c, f"{directory}/{name.lower()}{ext}")
        ]
        return same[0] if len(same) == 1 else None

    @staticmethod
    def _nearest_tree(candidates: list[str], curr_path: str) -> str | None:
        """#6266: of several same-path headers, the one sharing the longest directory prefix with the importer, or None.

        `"hud/widgets/armoriconwidget.h"` exists under `libs/doom/include/` and `libs/doom64/include/`; the one in the
        importer's own module (`libs/doom/src/...`) is the one its include path reaches. A tie, or no shared directory
        at all, stays ambiguous.
        """
        here = curr_path.replace("\\", "/").split("/")[:-1]

        def shared(path: str) -> int:
            n = 0
            for a, b in zip(here, path.replace("\\", "/").split("/")[:-1], strict=False):
                if a != b:
                    break
                n += 1
            return n

        ranked = sorted(((shared(c), c) for c in dict.fromkeys(candidates)), reverse=True)
        if ranked[0][0] == 0 or (len(ranked) > 1 and ranked[0][0] == ranked[1][0]):
            return None
        return ranked[0][1]

    @staticmethod
    def _path_ends_with(path: str, tail: str) -> bool:
        """`path` is `tail`, or ends with `/tail` (whole segments only)."""
        path = path.replace("\\", "/")
        return path == tail or path.endswith("/" + tail)

    def _resolve_constant_module(
        self,
        target_token: str,
        curr_path: str,
        resolution_map: dict[str, list[str]],
        src_lang: str | None,
        file_facts: dict[str, tuple[str, bool]] | None,
    ) -> tuple[bool, str | None]:
        """#10123: `include Util::Helpers` -> (True, the file `util/helpers.<ext>` that declares `Helpers`).

        The file must mirror the constant's snake-cased path, be of the importer's language and declare the leaf
        name. Of several, the one the importer's own namespace directories reach first, else none (True, None).
        With no mirroring file, a scoped name may still name one declaring file (`_resolve_constant_declaration`).
        (False, None): neither, so the caller's name search decides.
        """
        segments = target_token.removeprefix("::").split("::")
        leaf = segments[-1]
        # A bare name the importing file declares is that declaration, not another file's.
        if len(segments) == 1 and leaf in self._constants_in.get(curr_path, ()):
            return True, None
        extension = posixpath.splitext(curr_path)[1]
        if extension not in LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("extensions", ()):
            extension = LANGUAGE_DEFINITIONS.get(src_lang or "", {}).get("extensions", [""])[0]
        tail = "/".join(_elixir_underscore(seg) for seg in segments) + extension
        hits = [
            c
            for c in dict.fromkeys(resolution_map.get(tail.rsplit("/", 1)[-1], ()))
            if c != curr_path
            and self._path_ends_with(c, tail)
            and leaf in self._constants_in.get(c, ())
            and (not file_facts or (file_facts.get(c) or ("", False))[0] == src_lang)
        ]
        if not hits:
            return self._resolve_constant_declaration("::".join(segments), curr_path, src_lang, file_facts)

        # Product code never mixes in a test's module: declared only by tests, it is claimed and draws nothing.
        # `spec/` is the test directory of both languages.
        if not self._is_spec_or_test(curr_path):
            hits = [c for c in hits if not self._is_spec_or_test(c)]
        hits = self._collapse_same_file(hits)
        if len(hits) == 1:
            return True, hits[0]
        by_path = {c.replace("\\", "/"): c for c in hits}
        scope = posixpath.splitext(curr_path.replace("\\", "/"))[0]
        while scope:
            if f"{scope}/{tail}" in by_path:
                return True, by_path[f"{scope}/{tail}"]
            scope = posixpath.dirname(scope)
        return True, by_path.get(tail)

    @staticmethod
    def _is_spec_or_test(path: str) -> bool:
        return _is_test_path(path) or "/spec/" in "/" + path.replace("\\", "/")

    def _resolve_constant_declaration(
        self,
        full: str,
        curr_path: str,
        src_lang: str | None,
        file_facts: dict[str, tuple[str, bool]] | None,
    ) -> tuple[bool, str | None]:
        """#10715: `include N::M` -> the one other file declaring `N::M`, whatever it is called (`m.cr`).

        No edge is guessed: a bare name, a path the importer declares itself, one several files reopen, or one that
        also ends a longer declared path (`A::N::M`, which Crystal's lexical lookup could prefer) is (False, None).
        """
        if "::" not in full or curr_path in self._constant_paths.get(full, ()):
            return False, None
        if any(name.endswith("::" + full) for name in self._constant_paths):
            return False, None
        hits = [
            c
            for c in sorted(self._constant_paths.get(full, ()))
            if (not file_facts or (file_facts.get(c) or ("", False))[0] == src_lang)
            and (self._is_spec_or_test(curr_path) or not self._is_spec_or_test(c))
        ]
        hits = self._collapse_same_file(hits)
        return (True, hits[0]) if len(hits) == 1 else (False, None)

    def _resolve_package_module(
        self,
        target_token: str,
        curr_path: str,
        resolution_map: dict[str, list[str]],
        init_file: str,
    ) -> str | None:
        """#3545/#3544: Python's own module rule, or None.

        `a.b` is `a/b.py` or the package `a/b/__init__.py` under a SOURCE ROOT --
        a directory that is not itself a package (the repo root, `src/`, ...). So
        `import types` is the stdlib, not `fastapi/types.py` (that file is
        `fastapi.types`: `fastapi/` has an `__init__.py`), and `from fastapi
        import X` is `fastapi/__init__.py`, which a stem search can never find.
        Leading dots are relative to the importing package. Several matches
        draw no edge (#261).
        """
        dotted = target_token.replace("\\", "/")
        level = len(dotted) - len(dotted.lstrip("."))
        parts = [p for p in dotted.lstrip(".").split(".") if p]
        cur = curr_path.replace("\\", "/")
        if level:
            pkg = posixpath.dirname(cur).split("/") if posixpath.dirname(cur) else []
            if level - 1 > len(pkg):
                return None
            root = "/".join(pkg[: len(pkg) - (level - 1)] + parts)
            for rel in (root + ".py", posixpath.join(root, init_file) if root else init_file):
                hit = self._by_norm_path.get(rel)
                if hit is not None:
                    return hit
            return None
        if not parts:
            return None
        rel = "/".join(parts)
        matches = []
        for tail in (rel + ".py", rel + ".pyi", rel + "/" + init_file):
            for c in dict.fromkeys(resolution_map.get(posixpath.basename(tail), ())):
                cn = c.replace("\\", "/")
                if cn != tail and not cn.endswith("/" + tail):
                    continue
                prefix = cn[: -len(tail)].rstrip("/")
                if prefix and posixpath.join(prefix, init_file) in self._by_norm_path:
                    continue  # the match sits inside a package: it is `<pkg>.<rel>`, not `<rel>`
                matches.append(c)
        matches = list(dict.fromkeys(matches))
        # Several source roots holding the same module (`service_a/utils.py`,
        # `service_b/utils.py`) are the #261 case: which one wins is sys.path,
        # which the repository does not record, so nothing is claimed.
        return matches[0] if len(matches) == 1 else None

    def _collapse_same_file(self, candidates: list[str]) -> list[str]:
        """#3665: candidates that are one file on disk, kept once.

        A symlinked header (SDWebImage's `include/SDWebImage/X.h` -> `Core/X.h`)
        is scanned at both paths, so `#import "X.h"` looked ambiguous and drew no
        edge. Candidates with the same real path collapse to the one that is not
        itself a link (the real file), order otherwise kept. Needs `self.root`;
        without it, or on any OS error, the candidates are returned unchanged.
        """
        if self.root is None:
            return candidates
        groups: dict[str, list[str]] = {}
        try:
            for c in candidates:
                groups.setdefault(os.path.realpath(os.path.join(self.root, c)), []).append(c)
            if len(groups) == len(candidates):
                return candidates
            return [
                next((c for c in group if not os.path.islink(os.path.join(self.root, c))), group[0])
                for group in groups.values()
            ]
        except OSError:
            return candidates

    @staticmethod
    def _build_variant(candidates: list[str], curr_path: str, named: bool = True) -> str | None:
        """#3665 (import contract C8): the candidate in the importer's own build variant, or None.

        Only for parallel source trees: every candidate has the same depth and
        they differ in exactly ONE directory segment, and every candidate's segment
        there names a build variant (`_BUILD_VARIANT_DIR`: `.../scala-2/io/circe/X`
        vs `.../scala-3/io/circe/X`). The candidate whose segment there is also a
        segment of the importer's own directory is the copy its build compiles.
        Anything else (different depths, several differing segments, the
        importer in none or several variants) is not this shape and stays
        ambiguous. `named=False` (Ada units, #3641) accepts any directory name there.
        """
        split = [c.replace("\\", "/").split("/") for c in candidates]
        if len({len(parts) for parts in split}) != 1:
            return None
        differing = [i for i in range(len(split[0]) - 1) if len({parts[i] for parts in split}) > 1]
        if len(differing) != 1:
            return None
        at = differing[0]
        if named and not all(_BUILD_VARIANT_DIR.fullmatch(parts[at]) for parts in split):
            return None
        importer_dirs = set(curr_path.replace("\\", "/").split("/")[:-1])
        hits = [c for c, parts in zip(candidates, split, strict=True) if parts[at] in importer_dirs]
        return hits[0] if len(hits) == 1 else None

    def _all_identical_bytes(self, paths: list[str]) -> bool:
        """#11988: True when every path in `paths` exists under `self.root` and holds identical bytes."""
        if self.root is None or len(paths) < 2:
            return False
        try:
            first = Path(self.root, paths[0]).read_bytes()
            return all(Path(self.root, p).read_bytes() == first for p in paths[1:])
        except OSError:
            return False

    def _narrow_ambiguous(
        self,
        candidates: list[str],
        curr_path: str,
        src_lang: str | None,
        file_facts: dict[str, tuple[str, bool]],
    ) -> str | None:
        """#3199: the one copied member the repository's own facts single out, or None.

        Called only for a `SOURCE_MEMBER_IMPORT_LANGS` importer (see the caller
        for why). Three narrowings, in order:

        1. **The importer's own language.** A copybook is source in the
           language that copies it, so `COPY CUSTOMER` in a COBOL program means
           CUSTOMER.cpy and not the CUSTOMER.java beside it -- and when NO
           candidate is in that language the edge is dropped rather than
           guessed across the boundary. CBSA proves what the alternative costs:
           `COPY BNK1CAM` names a BMS symbolic map generated at build time and
           absent from the repository, and the nearest same-named file is the
           map's build JCL. (That cross-language link belongs to #3122.)
        2. **Not itself a program**, for the languages whose `classes` entries
           are whole compilation units (`PROGRAM_DECLARING_LANGUAGES`, cobol
           today). COBOL's `COPY` names a library MEMBER, which is a fragment
           pasted into a program and therefore never a program itself: given
           ACCTCTRL.cpy and ACCTCTRL.cbl, the PROGRAM-ID disqualifies the .cbl.
           This is what step 3 alone gets wrong -- BANKDATA.cbl's nearest
           ACCTCTRL is the program in its own directory.
        3. **Nearest** (`proximity_rank`): the longest shared directory prefix,
           then the shallower path -- the closest stand-in for the library
           concatenation order a real COPY is resolved by. That is the
           zopeneditor reading the answer key records: `COBOL/SAM1.cbl` takes
           the repository-wide `COPYBOOK/` library and `multiroot/sam/SAM1.cbl`
           takes the `multiroot/copybooks/` one inside its own workspace root.

        If two candidates are still equally near and equally shallow, nothing
        in the repository distinguishes them and the edge is dropped, exactly
        as before. Alphabetical order is not a reason to believe an edge.
        """
        candidates = [c for c in candidates if (file_facts.get(c) or ("", False))[0] == src_lang]
        if not candidates:
            return None
        if len(candidates) > 1 and src_lang in PROGRAM_DECLARING_LANGUAGES:
            members = [c for c in candidates if not (file_facts.get(c) or ("", False))[1]]
            if members:
                candidates = members

        if len(candidates) == 1:
            return candidates[0]
        ranked = sorted(candidates, key=lambda c: proximity_rank(c, curr_path))
        best_rank = proximity_rank(ranked[0], curr_path)
        if best_rank != proximity_rank(ranked[1], curr_path):
            return ranked[0]
        tied = sorted(c for c in ranked if proximity_rank(c, curr_path) == best_rank)
        if self._all_identical_bytes(tied):
            return tied[0]
        return None

    def _folder_targets(self, token: Any, curr_path: str, src_lang: str) -> list[str] | None:
        """#10126 (import contract, R and HCL exception): a package or module is its folder, so an import of one
        held in the repo is an edge to each file of the folder. None when the language has no such import.

        HCL: a module `source` of `./m`, `../m`, `.` or `..` is the `.tf` files directly in that directory; a
        registry address or git URL names nothing in the scan, so []. R: `library(pkg)` of a package whose
        `DESCRIPTION` is in the repo is that package's `R/*.R` files (core/r_packages.py); any other name is [].
        """
        if src_lang not in ("hcl", "r") or not isinstance(token, str):
            return None
        if src_lang == "r":
            if token.lower().endswith(".r"):
                # #10705: `source("lib/util.R")` is a script file, relative to the importer.
                spec = nfc(token).replace("\\", "/")
                base = posixpath.normpath(posixpath.join(posixpath.dirname(curr_path.replace("\\", "/")), spec))
                target = self._by_norm_path.get(base)
                return [target] if target and target != curr_path else []
            if self._r_packages is None:
                return []
            paths = list(self._by_norm_path.values())
            return [t for t in self._r_packages.targets(token, curr_path, paths) if t != curr_path]
        spec = nfc(token)
        if not (spec.startswith(("./", "../")) or spec in (".", "..")):
            return []
        base = posixpath.normpath(posixpath.join(posixpath.dirname(curr_path.replace("\\", "/")), spec))
        if base == ".." or base.startswith("../"):
            return []
        prefix = "" if base == "." else base + "/"
        return sorted(
            path
            for norm, path in self._by_norm_path.items()
            if norm.startswith(prefix) and norm.endswith(".tf") and "/" not in norm[len(prefix) :] and path != curr_path
        )

    def _glob_targets(self, token: Any, curr_path: str, src_lang: str) -> list[str] | None:
        """#10123 (import contract C9): the files a file-glob import names, or None when `token` is no glob.

        `./d/*` is the language's scanned files directly in `d`, `./d/**` those of the whole tree, never
        the importer itself. Only a glob relative to the importer expands: any other names a search path
        outside the scan (stdlib, a shard), so it is [] and never falls back to a name search.
        """
        folder = self._folder_targets(token, curr_path, src_lang)
        if folder is not None:
            return folder
        definition = LANGUAGE_DEFINITIONS.get(src_lang, {})
        if not definition.get("imports_expand_globs") or not isinstance(token, str):
            return None
        head, _, last = nfc(token).rpartition("/")
        if last not in ("*", "**"):
            return None
        if head.split("/", 1)[0] not in (".", ".."):
            return []
        base = posixpath.normpath(posixpath.join(posixpath.dirname(curr_path.replace("\\", "/")), head))
        if base == ".." or base.startswith("../"):
            return []
        prefix = "" if base == "." else base + "/"
        extensions = tuple(definition.get("extensions", ()))
        return sorted(
            path
            for norm, path in self._by_norm_path.items()
            if norm.startswith(prefix)
            and norm.endswith(extensions)
            and (last == "**" or "/" not in norm[len(prefix) :])
            and path != curr_path
        )

    @staticmethod
    def _fold_lang(f: dict[str, Any]) -> str | None:
        """#2540: the file's language id if it resolves import targets case-insensitively, else None."""
        lang = str(f.get("lang_id", "")).lower()
        return lang if lang in CASE_INSENSITIVE_IMPORT_LANGS else None

    def extract_test_coverage_mapping(self, files: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
        """
        Maps function calls from test files to their imported production targets.
        Returns a dictionary mapping: production_file_path -> { production_function_name: [test_function_data] }

        DEFENSIVE DESIGN: Traditional code coverage only checks if a line was executed.
        By mapping outbound AST calls from tests to production targets, we can calculate
        the exact architectural "Dependency Blast Radius" of untested functions.
        """
        coverage_map: dict[str, dict[str, list[dict[str, Any]]]] = {}
        resolution_map = self._build_resolution_map(files)
        folded_maps = self._build_folded_resolution_map(files)
        file_facts = self._build_file_facts(files)

        # 2. Identify Test Files and extract their outgoing invocations
        for f in files:
            path = f.get("path", "")
            low_path = path.lower()

            # Structural heuristic for test files
            is_test = any(x in low_path for x in ["/test/", "/tests/", "test_", "_test", ".spec.", ".test."])
            if not is_test:
                continue

            # Identify which production files this test file imports
            src_lang = str(f.get("lang_id", "")).lower()
            target_paths = set()
            if src_lang in CSHARP_NAMESPACE_LANGS and self._csharp is not None and self._csharp.has_source(path):
                for resolved_group in self._csharp.resolve_file_imports(path):
                    for resolved_path in resolved_group:
                        if resolved_path and resolved_path != path:
                            target_paths.add(resolved_path)
            else:
                for imp in f.get("raw_imports", []):
                    target_token = imp[0] if isinstance(imp, tuple) and len(imp) == 2 else imp
                    if _is_intrinsic(f, target_token):
                        continue
                    globbed = self._glob_targets(target_token, path, src_lang)
                    if globbed is not None:
                        target_paths.update(globbed)
                        continue
                    target_path = self._resolve_target(
                        target_token,
                        resolution_map,
                        path,
                        folded_maps=folded_maps,
                        fold_lang=self._fold_lang(f),
                        src_lang=src_lang,
                        file_facts=file_facts,
                    )

                    for hit in self._python_from_targets(f, target_token, target_path, resolution_map) or (
                        [target_path] if target_path else []
                    ):
                        if hit and hit != path:
                            target_paths.add(hit)

            if not target_paths:
                continue

            # Map each test function's payload to the production functions it calls
            for test_func in f.get("functions", []):
                calls_out = test_func.get("calls_out_to", [])
                if not calls_out:
                    continue

                target_count = len(calls_out)
                test_payload = {
                    "impact": test_func.get("impact", 0.0),
                    "target_count": target_count,
                    "test_hits": test_func.get("hit_vector", {}).get("test", 0),
                    "test_skip_hits": test_func.get("hit_vector", {}).get("test_skip", 0),
                    "decorators": test_func.get("hit_vector", {}).get("decorators", 0),
                }

                for target_path in target_paths:
                    if target_path not in coverage_map:
                        coverage_map[target_path] = {}

                    for called_func_name in calls_out:
                        if called_func_name not in coverage_map[target_path]:
                            coverage_map[target_path][called_func_name] = []
                        coverage_map[target_path][called_func_name].append(test_payload)

        return coverage_map

    def _python_from_targets(
        self, f: dict[str, Any], token: Any, resolved: str | None, resolution_map: dict[str, list[str]]
    ) -> list[str] | None:
        """#3641 (IMP-PY-006/013/014): the files `from <token> import a, b` reaches when `token` is a package.

        Each imported name that is a module or subpackage inside the package is its own target. The package's
        `__init__.py` stays one only when some name is no submodule, or the package is imported another way.
        None: nothing to change (not Python, not a package, or no name is a submodule).
        """
        lang = str(f.get("lang_id", "")).lower()
        if lang not in PY_IMPORT_LANGS or not resolved or not isinstance(token, str):
            return None
        names = (f.get("namespace_imports") or {}).get(PY_FROM_PREFIX + token)
        init_file = LANGUAGE_DEFINITIONS.get(lang, {}).get("package_init_file")
        if not names or not init_file or posixpath.basename(resolved.replace("\\", "/")) != init_file:
            return None
        hits = [
            self._resolve_package_module("." + name, resolved, resolution_map, init_file) if name != "*" else None
            for name in names.split(",")
        ]
        found = [hit for hit in hits if hit]
        if not found:
            return None
        return found if len(found) == len(hits) else [*found, resolved]

    def _resolve_edges(self, parsed_files: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
        """
        #2992: resolves every file's raw_imports into directed file-to-file
        edges, keyed (importer, imported) in first-occurrence order. Repeated
        imports of the same target collapse into one edge that keeps count:
        `import_statements` (resolved captures), `entity_imports` (the Level 2
        tuple form among them) and `weight` (1.0 per plain import, 1.5 per
        entity import, summed in capture order -- the exact float the DiGraph
        accumulated before this was factored out).

        The single resolver behind both graph builders, so the persisted edge
        list cannot drift from the degrees and pagerank computed off it.
        """
        resolution_map = self._build_resolution_map(parsed_files)
        folded_maps = self._build_folded_resolution_map(parsed_files)
        file_facts = self._build_file_facts(parsed_files)
        edges: dict[tuple[str, str], dict[str, Any]] = {}
        self.namespace_aliases = {}
        self.star_exports = {}
        self.copy_collisions = []
        self.copy_gaps = []
        self._jcl_syslib = None
        self._named_cache = {}
        members = MemberIndex([f.get("path", "") for f in parsed_files]) if self.copy_libraries else None
        # #8111 slice 6: with no declaration, a COPY library is the directory it is named after, and the
        # directories the workspace declares are searched first for an unqualified COPY
        by_dir = DirectoryIndex([f.get("path", "") for f in parsed_files]) if self.copy_libraries is None else None
        declared_cache: dict[str, list[str]] = {}

        for f in parsed_files:
            curr_path = f.get("path", "")
            fold_lang = self._fold_lang(f)
            src_lang = str(f.get("lang_id", "")).lower()
            for alias, spec in (f.get("namespace_imports") or {}).items():
                if src_lang in PY_IMPORT_LANGS and alias.startswith(PY_FROM_PREFIX):
                    continue  # the names a `from M import` takes, not an alias (read by _python_from_targets)
                names_only = (JS_EXPORT_LOCAL_PREFIX, SWIFT_CONFORMANCE_PREFIX, SWIFT_TYPE_PREFIX, RUST_IMPL_PREFIX)
                if alias.startswith((*names_only, INTRINSIC_PREFIX, PERL_EXPORT_PREFIX)):
                    continue  # #11127: names, not specifiers (read by the call resolver)
                if alias.startswith(JS_IMPORT_NAME_PREFIX):
                    local = self._resolve_target(
                        spec, resolution_map, curr_path, src_lang=src_lang, file_facts=file_facts
                    )
                    if not local and self._is_declared_dependency(spec, curr_path):
                        self.namespace_aliases.setdefault(curr_path, {})[alias] = ""
                    continue
                aliased = self._resolve_target(
                    spec,
                    resolution_map,
                    curr_path,
                    folded_maps=folded_maps,
                    fold_lang=fold_lang,
                    src_lang=src_lang,
                    file_facts=file_facts,
                )
                # #3641: `from . import name` falls back to the package's __init__.py when `name` is no module
                # there; `name` is then an object of the package, and `name.f()` is not the package's function.
                if (
                    src_lang in PY_IMPORT_LANGS
                    and aliased
                    and spec.startswith(".")
                    and posixpath.basename(aliased) == "__init__.py"
                    and posixpath.basename(posixpath.dirname(aliased)) != spec.rsplit(".", 1)[-1]
                ):
                    continue
                if aliased and aliased != curr_path:
                    if alias.startswith(STAR_EXPORT_PREFIX):
                        self.star_exports.setdefault(curr_path, set()).add(aliased)
                    else:
                        self.namespace_aliases.setdefault(curr_path, {})[alias] = aliased
                elif not aliased and (src_lang in GO_MODULE_LANGS or src_lang == "dart"):
                    # #8161 (G1): a Go import name bound to a package outside the scan (`errors`, `net/http`): `""`,
                    # so the call resolver knows `errors.New()` names that package and no repo function.
                    # #10713: the same for a Dart prefix on such a library (`dart:math` as `math`)
                    self.namespace_aliases.setdefault(curr_path, {})[alias] = ""

            if src_lang in CSHARP_NAMESPACE_LANGS and self._csharp is not None and self._csharp.has_source(curr_path):
                for resolved_targets in self._csharp.resolve_file_imports(curr_path):
                    seen_targets: set[str] = set()
                    for target_path in resolved_targets:
                        if not isinstance(target_path, str) or target_path == curr_path or target_path in seen_targets:
                            continue
                        seen_targets.add(target_path)
                        edge = edges.setdefault(
                            (curr_path, target_path), {"weight": 0.0, "import_statements": 0, "entity_imports": 0}
                        )
                        edge["weight"] += 1.0
                        edge["import_statements"] += 1
                continue

            for imp in f.get("raw_imports", []):
                # Check if it's a Level 2 Tuple (Entity Import) or Level 1 String
                if isinstance(imp, tuple) and len(imp) == 2:
                    target_token, entity = imp
                else:
                    target_token = imp
                    entity = None

                if _is_intrinsic(f, target_token):
                    continue
                targets: list[Any] = []
                globbed = self._glob_targets(target_token, curr_path, src_lang)
                if globbed is not None:
                    targets = list(globbed)
                elif (
                    src_lang == "swift"
                    and isinstance(target_token, str)
                    and "/" not in target_token
                    and "." in target_token
                ):
                    # #3798: a name declared in several files of the target links each of them
                    targets = list(self._swift_scoped_hits(target_token, resolution_map, curr_path, file_facts))
                    if not targets:
                        continue
                elif members is not None and src_lang in SOURCE_MEMBER_IMPORT_LANGS and isinstance(target_token, str):
                    # #4265: each COPY form of the member (`COPY X` and `COPY X IN LIB` can both occur)
                    # resolves through the declared libraries; _NO_DECLARATION falls back below.
                    libs = (f.get("import_libraries") or {}).get(target_token.upper(), [""])
                    targets = [
                        self._resolve_in_libraries(target_token, lib, curr_path, src_lang, file_facts, members)
                        for lib in libs
                    ]
                elif by_dir is not None and src_lang in SOURCE_MEMBER_IMPORT_LANGS and isinstance(target_token, str):
                    targets = [
                        self._resolve_implicit_library(
                            target_token, lib, curr_path, src_lang, file_facts, by_dir, declared_cache
                        )
                        or _NO_DECLARATION
                        for lib in (f.get("import_libraries") or {}).get(target_token.upper(), [""])
                    ]
                if globbed is None and (not targets or _NO_DECLARATION in targets):
                    default = self._resolve_target(
                        target_token,
                        resolution_map,
                        curr_path,
                        folded_maps=folded_maps,
                        fold_lang=fold_lang,
                        src_lang=src_lang,
                        file_facts=file_facts,
                    )
                    if (
                        default is None
                        and not targets
                        and src_lang == "kotlin"
                        and isinstance(target_token, str)
                        and "." in target_token
                    ):
                        # #4125: Kotlin `import a.b.fn` imports every top-level overload of `fn`
                        # declared across files of package `a.b`. Prefer production files when
                        # both production and test files declare the same name.
                        multi = self._resolve_declaration_hits(target_token, curr_path, file_facts, src_lang)
                        multi = [c for c in multi if not _is_test_path(c)] or multi
                        if multi:
                            targets = multi
                    if not targets or _NO_DECLARATION in targets:
                        targets = [default if t is _NO_DECLARATION else t for t in targets] or [default]
                    targets = self._python_from_targets(f, target_token, default, resolution_map) or targets
                forms = (f.get("import_libraries") or {}).get(target_token.upper(), [""]) if members else []
                for n, target_path in enumerate(targets):
                    if not isinstance(target_path, str) or target_path == curr_path:
                        continue
                    if targets.index(target_path) != n:  # one edge per target; its forms still count below
                        if forms:
                            edges[(curr_path, target_path)].setdefault("copy_libraries", []).append(forms[n])
                        continue
                    edge = edges.setdefault(
                        (curr_path, target_path), {"weight": 0.0, "import_statements": 0, "entity_imports": 0}
                    )
                    if members is not None and n < len(forms) and src_lang in SOURCE_MEMBER_IMPORT_LANGS:
                        # #4265: the COPY form(s) that reached this target, for the record reader
                        libs = edge.setdefault("copy_libraries", [])
                        if forms[n] not in libs:
                            libs.append(forms[n])
                    # Edge weight can be increased if specific entities are highly coupled
                    edge["weight"] += 1.5 if entity else 1.0
                    edge["import_statements"] += 1
                    if entity:
                        edge["entity_imports"] += 1

        self._add_macro_include_edges(parsed_files, edges, resolution_map, folded_maps, file_facts)
        return edges

    def _add_macro_include_edges(
        self,
        parsed_files: list[dict[str, Any]],
        edges: dict[tuple[str, str], dict[str, Any]],
        resolution_map: dict[str, list[str]],
        folded_maps: Any,
        file_facts: dict[str, tuple[str, bool]],
    ) -> None:
        """#10716: `#include HDR` where an included header (at any depth) has the `#define HDR "x.h"`.

        Textual inclusion is transitive, so every definition on the file's include chain counts, as every
        `#if` branch's literal include does. A macro no included file defines (a build flag) draws nothing.
        The target resolves from the file that writes the `#include`, as the compiler searches from there.
        """
        uses: dict[str, set[str]] = {}
        defines: dict[str, dict[str, set[str]]] = {}
        for f in parsed_files:
            path = f.get("path", "")
            for entry in f.get("declared_names") or ():
                if entry.startswith(MACRO_INCLUDE_PREFIX):
                    uses.setdefault(path, set()).add(entry[len(MACRO_INCLUDE_PREFIX) :])
                elif entry.startswith(MACRO_DEFINE_PREFIX):
                    name, _, token = entry[len(MACRO_DEFINE_PREFIX) :].partition(":")
                    defines.setdefault(path, {}).setdefault(name, set()).add(token)
        if not uses or not defines:
            return
        # The literal include graph, fixed before any macro edge is added, so file order cannot matter.
        includes: dict[str, list[str]] = {}
        for src, dst in edges:
            includes.setdefault(src, []).append(dst)
        for f in parsed_files:
            path = f.get("path", "")
            if path not in uses:
                continue
            seen = {path}
            queue = list(includes.get(path, ()))
            for header in queue:  # grows while walked: the include chain, breadth first
                if header in seen:
                    continue
                seen.add(header)
                queue.extend(includes.get(header, ()))
                defined = defines.get(header, {})
                for name in sorted(uses[path] & defined.keys()):
                    for token in sorted(defined[name]):
                        target = self._resolve_target(
                            token,
                            resolution_map,
                            path,
                            folded_maps=folded_maps,
                            fold_lang=self._fold_lang(f),
                            src_lang=str(f.get("lang_id", "")).lower(),
                            file_facts=file_facts,
                        )
                        if target and target != path and (path, target) not in edges:
                            edges[(path, target)] = {"weight": 1.0, "import_statements": 1, "entity_imports": 0}
                            queue.append(target)  # a macro-included header may define further macros

    @staticmethod
    def _pick_source_members(
        paths: list[str], src_lang: str, generated_from: Any, file_facts: dict[str, tuple[str, bool]]
    ) -> list[str]:
        # a library member is source in the importer's language (#3199 / #4366), and never a program
        same = [p for p in paths if (file_facts.get(p) or ("", False))[0] in (src_lang, *generated_from)]
        if len(same) > 1:
            same = [p for p in same if not (file_facts.get(p) or ("", False))[1]] or same
        if len(same) > 1:
            same = [p for p in same if (file_facts.get(p) or ("", False))[0] == src_lang] or same
        return same

    def _resolve_implicit_library(
        self,
        member: str,
        library: str,
        importer: str,
        src_lang: str,
        file_facts: dict[str, tuple[str, bool]],
        by_dir: DirectoryIndex,
        declared_cache: dict[str, list[str]],
    ) -> str | None:
        """#8111 slice 6: the one file `COPY member [OF library]` names with no --copy-libraries: a qualified COPY
        reads the directory named `library`; an unqualified one reads the directories the workspace declares, first
        declared first. None (zero or several hits) leaves the COPY to the default resolver, so no edge is lost."""
        generated_from = LANGUAGE_DEFINITIONS.get(src_lang, {}).get("source_members_generated_from", ())
        if library:
            hits = self._pick_source_members(by_dir.named(library, member), src_lang, generated_from, file_facts)
            if not hits and self.root:  # #8412: a zapp.yaml names the library's directories (`IN MYLIB`)
                for directory in named_library_dirs(self.root, importer, library, self._named_cache):
                    hits = self._pick_source_members(
                        by_dir.in_dir(directory, member), src_lang, generated_from, file_facts
                    )
                    if hits:
                        break
            return hits[0] if len(hits) == 1 else None
        if not self.root:
            return None
        # #8412: the program's own compile JCL names its SYSLIB concatenation; it is the most specific declaration
        if self._jcl_syslib is None:
            self._jcl_syslib = jcl_syslib_orders(self.root)
        stem = os.path.splitext(os.path.basename(importer))[0].upper()
        for name in self._jcl_syslib.get(stem, []):
            hits = self._pick_source_members(by_dir.named(name, member), src_lang, generated_from, file_facts)
            if hits:
                return hits[0] if len(hits) == 1 else None
        for directory in declared_library_dirs(self.root, importer, declared_cache):
            hits = self._pick_source_members(by_dir.in_dir(directory, member), src_lang, generated_from, file_facts)
            if hits:
                return hits[0] if len(hits) == 1 else None
        return None

    def _resolve_in_libraries(
        self,
        member: str,
        library: str,
        importer: str,
        src_lang: str,
        file_facts: dict[str, tuple[str, bool]],
        members: MemberIndex,
    ) -> Any:
        """#4265: the file `COPY member [IN library]` in `importer` names under the declared copy
        libraries; None when the declaration says it is in none of them (no edge, as the compiler
        would not find it either); _NO_DECLARATION when the declaration does not cover it."""
        libs = self.copy_libraries
        if libs is None:
            return _NO_DECLARATION
        generated_from = LANGUAGE_DEFINITIONS.get(src_lang, {}).get("source_members_generated_from", ())

        def pick(paths: list[str]) -> list[str]:
            return self._pick_source_members(paths, src_lang, generated_from, file_facts)

        if library:
            if not libs.knows(library):
                return _NO_DECLARATION
            hits = pick(members.members(libs, library, member))
            if not hits:
                self._note_copy_gap(importer, member, [library.upper()])
            return hits[0] if len(hits) == 1 else None
        order = libs.order_for(importer)
        if order is None:
            return _NO_DECLARATION
        found = [(name, hits) for name in order for hits in [pick(members.members(libs, name, member))] if hits]
        if not found:
            # #4420: the importer's SYSLIB is declared and holds no such member (SQLCA, DFHAID: supplied
            # by the runtime), so the compiler finds none either. No fallback to the default resolver,
            # which could link the COPY to a PROGRAM source of the same name.
            self._note_copy_gap(importer, member, list(order))
            return None
        chosen = (
            found[0][1][0]
            if len(found[0][1]) == 1
            else (sorted(found[0][1])[0] if self._all_identical_bytes(sorted(found[0][1])) else None)
        )
        if len(found) > 1:
            self.copy_collisions.append(
                {
                    "importer": importer,
                    "member": member.upper(),
                    "resolved": chosen,
                    "library": found[0][0],
                    "shadowed": [{"library": name, "paths": hits} for name, hits in found[1:]],
                }
            )
            self.logger.warning(
                f"COPY {member.upper()} in {importer}: found in libraries "
                f"{', '.join(name for name, _ in found)}; the first in its search order wins ({found[0][0]})."
            )
        return chosen

    def _note_copy_gap(self, importer: str, member: str, searched: list[str]) -> None:
        gap = {"importer": importer, "member": member.upper(), "searched": searched}
        if gap not in self.copy_gaps:
            self.copy_gaps.append(gap)

    def _publish_edges(self, edges: dict[tuple[str, str], dict[str, Any]]) -> None:
        """#2992: exposes the resolved edges as `self.dependency_edges` for the recorder."""
        # An import edge carries no edge_kind of its own; a call edge (#3333)
        # says 'fcall', which the spread below keeps.
        self.dependency_edges = [
            {"src": src, "dst": dst, "edge_kind": "import", **attrs} for (src, dst), attrs in edges.items()
        ]

    def _network_metrics(
        self,
        f: dict[str, Any],
        pr_score: float | None,
        betweenness: float | None,
        closeness: float | None,
        in_d: int,
        out_d: int,
    ) -> dict[str, Any]:
        """
        One file's `network_metrics`, shared by both graph builders. #3027: a
        metric that was not computed (betweenness or closeness past its work
        budget, a failed computation) is None, never
        a 0.0 placeholder -- a 0.0 reads as a measurement and every consumer drew
        conclusions from it (a "Containment (Low Risk)" verdict, zero-score
        bottleneck rankings, zeroed archetype features).
        """
        total_edges = in_d + out_d
        if total_edges == 0:
            ecosystem_role = "Isolated/Orphan"
            producer_ratio = 0.0
        else:
            producer_ratio = in_d / total_edges
            if producer_ratio > 0.8:
                ecosystem_role = "Pure Producer (Foundation)"
            elif producer_ratio < 0.2:
                ecosystem_role = "Pure Consumer (Orchestrator)"
            else:
                ecosystem_role = "Transceiver (Middle-Tier)"

        # --- Multi-Dimensional Systemic Threat Vector ---
        # PageRank is usually a tiny decimal (e.g., 0.0005). We normalize it
        # by multiplying by 1000 to make the scale human/LLM readable.
        # Systemic Threat = Dependency Blast Radius * Local Vulnerability Severity
        pagerank_score: float | None = None
        blast_radius: float | None = None
        systemic_threat_vector: list[float] | None = None
        if pr_score is not None:
            pr_normalized = pr_score * 1000
            local_risk_vector = f.get("risk_vector", [0.0] * len(self.RISK_SCHEMA))
            pagerank_score = round(pr_score, 6)
            blast_radius = round(pr_normalized, 3)
            systemic_threat_vector = []
            for local_risk in local_risk_vector:
                # Systemic Threat = Dependency Blast Radius * Local Vulnerability Severity
                systemic_threat_vector.append(round(pr_normalized * (local_risk / 100.0), 3))

        return {
            "pagerank_score": pagerank_score,
            "normalized_blast_radius": blast_radius,
            "betweenness_score": None if betweenness is None else round(betweenness, 6),
            "closeness_score": None if closeness is None else round(closeness, 6),
            "in_degree": in_d,
            "out_degree": out_d,
            "producer_ratio": round(producer_ratio, 3),
            "ecosystem_role": ecosystem_role,
            "systemic_threat_vector": systemic_threat_vector,
        }

    @staticmethod
    def _graph_index(parsed_files: list[dict[str, Any]], edges: dict[tuple[str, str], dict[str, Any]]) -> GraphIndex:
        """
        #3034: the CSR index every native graph metric reads, built once per scan
        from the resolved edges: files in scan order, edges in first-occurrence
        order, each edge weighted as the DiGraph's.
        """
        return GraphIndex(
            (f.get("path", "") for f in parsed_files),
            ((src, dst, attrs["weight"]) for (src, dst), attrs in edges.items()),
        )

    def _native_pagerank(self, index: GraphIndex) -> dict[str, float]:
        """
        #3027: the ONE PageRank both graph builders use, fed the same index
        (file order, first-occurrence edge order), so the two modes produce
        the same floats, not merely the same rounded values. Full precision used to
        call nx.pagerank, which in networkx 3.x dispatches to a numpy/scipy backend
        that networkx itself does not install -- with networkx alone it raised and
        every file's PageRank was silently lost -- and whose implementation can
        change between networkx releases. One implementation means no mode split
        and no installed version can move the numbers. Empty on failure, so every
        file reads None ("not computed"), never 0.0.
        """
        try:
            return dict(zip(index.nodes, pagerank(index), strict=True))
        except Exception as e:
            self.logger.warning(f"PageRank failed to converge, leaving it unset (None): {e}")
            return {}

    def _betweenness(self, index: GraphIndex) -> dict[str, float | None]:
        """
        #3038: exact hop-count betweenness, native in both modes (see
        graph_engine.betweenness_centrality), so the two modes produce the same
        values. Past PATH_METRICS_WORK_BUDGET it is None ("not computed"),
        never 0.0.
        """
        try:
            values = betweenness_centrality(index, WorkBudget(PATH_METRICS_WORK_BUDGET))
        except WorkBudgetExceeded as e:
            self.logger.info(f"Betweenness past its work budget, leaving it unset (None): {e}")
            return dict.fromkeys(index.nodes)
        return dict(zip(index.nodes, values, strict=True))

    def _path_metrics(self, index: GraphIndex) -> tuple[dict[str, float | None], float | None]:
        """
        #3037: per-file closeness and the repo's average path length, from one
        native search in both modes (see graph_engine.closeness_and_path_length),
        so the two modes produce the same values. Computed at every graph size;
        past PATH_METRICS_WORK_BUDGET both are None ("not computed"), never 0.0.
        """
        try:
            closeness, avg_path_length = closeness_and_path_length(index, WorkBudget(PATH_METRICS_WORK_BUDGET))
        except WorkBudgetExceeded as e:
            self.logger.info(f"Closeness / avg path length past their work budget, leaving them unset (None): {e}")
            return dict.fromkeys(index.nodes), None
        return dict(zip(index.nodes, closeness, strict=True)), avg_path_length

    def _topology_metrics(self, index: GraphIndex) -> dict[str, float | None]:
        """
        The native repo-topology metrics, in both modes. All are None for a
        graph with no files, as the networkx path left them.
        - #3035: cyclic density (the share of files on a dependency cycle) and
          the articulation-point count, O(N + E)
        - #3036: degree assortativity, O(N + E). An undefined correlation (no
          edges, or a degree that never varies) is 0.0: the value stored when
          networkx returned NaN.
        - #3039: Louvain modularity, a faithful port of networkx's seeded
          `louvain_communities(U, seed=42)`. It is None when no file imports
          another (networkx divided by zero there), or past
          PATH_METRICS_WORK_BUDGET, which replaced the V > 5000 cutoff.
        """
        n = len(index.nodes)
        if n == 0:
            return {"modularity": None, "assortativity": None, "cyclic_density": None, "articulation_points": None}
        try:
            modularity = louvain_modularity(index, budget=WorkBudget(PATH_METRICS_WORK_BUDGET))
        except WorkBudgetExceeded as e:
            self.logger.info(f"Modularity past its work budget, leaving it unset (None): {e}")
            modularity = None
        assortativity = degree_assortativity(index)
        return {
            "modularity": None if modularity is None else round(modularity, 4),
            "assortativity": 0.0 if math.isnan(assortativity) else round(assortativity, 4),
            "cyclic_density": round(nodes_in_cycles(index) / n, 4),
            "articulation_points": articulation_point_count(index),
        }

    def resolve_import_edges(
        self, parsed_files: list[dict[str, Any]], unscanned: Iterable[str] = ()
    ) -> dict[tuple[str, str], dict[str, Any]]:
        """#3333: stage 1 of the graph, on its own -- the import edges, published on
        `self.dependency_edges` so the call resolver (#3328), which reads them
        to scope a call to an imported file, can run before the metrics do."""
        self.logger.info(f"Network Risk Sensor: resolving the import graph of {len(parsed_files)} files...")
        self._unscanned = set(unscanned)
        edges = self._resolve_edges(parsed_files)
        self._publish_edges(edges)
        return edges

    def build_dependency_graph(
        self,
        parsed_files: list[dict[str, Any]],
        call_pairs: dict[tuple[str, str], int] | None = None,
        import_edges: dict[tuple[str, str], dict[str, Any]] | None = None,
        invocation_edges: list[dict[str, Any]] | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """
        Builds the directed graph and calculates multi-dimensional risk vectors.
        Modifies the 'telemetry' dictionary of each file in place, and leaves
        the resolved edge list on `self.dependency_edges` (#2992).

        `call_pairs` (#3333) are the call resolver's confident cross-file pairs
        (`call_resolver.confident_file_pairs`), (caller file, callee file) ->
        calling-function count. A pair no import already joins becomes an edge
        of kind 'fcall' at CALL_EDGE_WEIGHT, so a file that uses another without
        importing it (C across translation units, PHP/Ruby globals, same-package
        Java/Go) is connected in every graph metric. `import_edges` reuses a
        `resolve_import_edges` result instead of resolving again.

        `invocation_edges` (#3237) are the mainframe program-level edges
        (`invocation_resolver.resolve_invocations`: a resolved COBOL CALL, CICS
        LINK / XCTL, JCL EXEC PGM=). The same rule as a function call: a pair
        that no import or function call already joins becomes an edge of its
        own kind ('call' / 'exec', or possible_links' 'possible' / 'screen' / 'csd') at CALL_EDGE_WEIGHT. They are not re-published
        on `dependency_edges`: the recorder writes every invocation edge from the
        resolver's own list, so a pair is one edge_data row per kind.
        """
        # 1. Resolve every file's imports into distinct directed edges (#2992),
        # then add the call-implied edges no import covers (#3333).
        edges = dict(import_edges) if import_edges is not None else self._resolve_edges(parsed_files)
        if import_edges is None:
            self.logger.info(f"Network Risk Sensor: resolving the import graph of {len(parsed_files)} files...")
        known = {f.get("path", "") for f in parsed_files}
        for (src, dst), n in (call_pairs or {}).items():
            if (src, dst) not in edges and src != dst and src in known and dst in known:
                edges[(src, dst)] = {
                    "edge_kind": "fcall",
                    "weight": CALL_EDGE_WEIGHT,
                    "import_statements": n,
                    "entity_imports": 0,
                }
        for e in invocation_edges or ():
            src, dst = e.get("src", ""), e.get("dst", "")
            if (src, dst) not in edges and src != dst and src in known and dst in known:
                edges[(src, dst)] = {
                    "edge_kind": e.get("edge_kind", "call"),
                    "weight": CALL_EDGE_WEIGHT,
                    "import_statements": int(e.get("call_sites", 0)),
                    "entity_imports": 0,
                }
        self._publish_edges({pair: a for pair, a in edges.items() if a.get("edge_kind") not in _INVOCATION_KINDS})

        # 2. Degree: distinct neighbouring files, one per edge (#3024).
        in_degrees = {f.get("path", ""): 0 for f in parsed_files}
        out_degrees = {f.get("path", ""): 0 for f in parsed_files}
        for src, dst in edges:
            out_degrees[src] = out_degrees.get(src, 0) + 1
            in_degrees[dst] = in_degrees.get(dst, 0) + 1

        # 3. Every graph metric, from the engine's own standard-library graph code
        # (#3027, #3034-#3040): one CSR index, then PageRank, betweenness,
        # closeness, avg path length and the repo topology. There is one builder
        # and no optional package: #3041 removed networkx, so every install
        # computes the same values.
        index = self._graph_index(parsed_files, edges)
        pagerank = self._native_pagerank(index)
        betweenness = self._betweenness(index)
        closeness, avg_path_length = self._path_metrics(index)
        topology = self._topology_metrics(index)

        # 4. Write telemetry back to each file.
        for f in parsed_files:
            path = f.get("path", "")
            if "telemetry" not in f:
                f["telemetry"] = {}
            f["telemetry"]["network_metrics"] = self._network_metrics(
                f,
                pagerank.get(path),
                betweenness.get(path),
                closeness.get(path),
                in_degrees.get(path, 0),
                out_degrees.get(path, 0),
            )
            # The strict directed in-degree replaces the old "popularity" integer.
            f["telemetry"]["popularity"] = in_degrees.get(path, 0)

        # 5. Repo-level topology. #473: a metric that was not computed is None,
        # never 0.0/0. A 0.0 modularity is a real score (no community structure),
        # so a failed or skipped computation must not look like one, and
        # consumers (record_keeper.py, llm_recorder.py) must not paper over None
        # with their own 0.0 fallback.
        macro_metrics: dict[str, float | None] = {
            "modularity": topology["modularity"],
            "assortativity": topology["assortativity"],
            "cyclic_density": topology["cyclic_density"],
            "avg_path_length": None if avg_path_length is None else round(avg_path_length, 4),
            "articulation_points": topology["articulation_points"],
        }

        self.logger.info("Network Risk Sensor: Vector Mathematics & Graph Topology Complete.")
        return parsed_files, macro_metrics
