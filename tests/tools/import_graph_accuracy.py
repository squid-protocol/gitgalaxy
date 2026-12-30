#!/usr/bin/env python3
# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""
Import-graph accuracy: the engine's file->file `import` edges against a parser's
own import statements, on pinned real repos, per language.

The import graph is what PageRank, blast radius, popularity and
`dependency_density` run on. Until this audit nothing checked its EDGES: the
graph maths are pinned against networkx (graph_parity.py), the import COUNT by
its contract (docs/import_rule_contract.md), but not whether an edge joins the
two files the source actually joins. Found missing while measuring #3544/#3545.

CORPUS
  tests/import_graph_corpus.json pins one or more real upstream repos per
  language, fetched shallow at a fixed commit (`--fetch`) into
  IMPORT_GRAPH_CORPUS_PATH (default ../import-graph-corpus). Not language-crucible:
  its samples are flattened into one directory per repo, so `py/compile.h`,
  `../core.js` or a PSR-4 namespace path no longer exist there and no parser can
  say what an import meant.

HOW
  Engine: each repo is scanned SEPARATELY, as the repo it is (one galaxyscope run
          per repo, in a subprocess pinned to this checkout), and its `edge_data`
          rows of kind `import` are read.
  Parser: every file the engine classified as the repo's language is parsed --
          Python with the stdlib `ast`, the rest with tree-sitter -- and each
          import statement is resolved by the LANGUAGE'S OWN rule (below) to the
          set of files in the same repo it can mean. An import that resolves to
          nothing in the repo is external (a library, the stdlib) and is not
          scored.

  precision = engine import edges whose target is in one of the source file's
              resolved import sets / all engine import edges from that language
  recall    = resolvable import statements with at least one engine edge into
              their set / all resolvable import statements
  Scored per import STATEMENT, not per edge, because a statement names a set:
  a Go import is a package (a directory of files), `from a import b` can mean
  `a/__init__.py` or `a/b.py`.

RESOLUTION RULES (the language's, never the engine's)
  python      `import a.b` / `from a.b import c`: a/b.py, a/b/__init__.py, and for
              `from`, a/b/c.py -- under any SOURCE ROOT (a directory that is not a
              package itself: the repo root, src/, ...). Relative imports resolve
              exactly against the importing package.
  go          import path p inside a go.mod's module -> every .go file in the
              module's directory joined with the rest of p (a package is its
              directory); outside every module, external.
  c, cpp      `#include "x/y.h"`: the including file's directory first, else any
              file ending in /x/y.h (the project's own -I dirs and header maps are
              build configuration the corpus does not carry). `<x/y.h>` searches the
              INCLUDE PATH only: a file ending in /x/y.h whose directory above x/y.h
              is an include root -- the repo root, a directory named include/ or
              inc/, or one a multi-segment include of the repo resolves through
              (`"uv/errno.h"` makes include/ one). Anything else is the system's
              header: `<errno.h>` in libuv is libc's, not include/uv/errno.h, which
              libuv's own `-Iinclude` reaches only as `uv/errno.h` (#8161).
  java        `a.b.C` -> .../a/b/C.java; `a.b.*` -> files in .../a/b; a static
              import drops the member, and a nested class `a.b.Outer.Inner`
              lives in .../a/b/Outer.java.
  javascript, typescript
              relative specifiers only (`./`, `../`): the path, with each JS/TS
              extension, a `.js` spelling of a `.ts` file, or its index file.
              A bare specifier naming the file's own package (`zod/v4` in zod) is the
              file its nearest package.json `exports` declares (Node self-reference,
              #3789), as is a sibling workspace package's name when the root package.json
              declares `workspaces` (#4254); a specifier the nearest tsconfig.json /
              jsconfig.json compilerOptions.paths maps (an @/* alias to the project root, relative to baseUrl or the config,
              a child's paths replacing its extends parent's) is the file its target names (#8962); any other bare
              specifier is a package, not scored.
  lua         `require "a.b"` -> a/b.lua, a/b/init.lua (suffix); dofile/loadfile
              string paths by suffix.
  php         include/require of a string literal (a leading __DIR__ . "/x"
              folds away): relative to the file, else by suffix. `use A\\B\\C` and
              a class-body trait `use T;` (resolved through the file's namespace
              and imports) -> the file composer.json's PSR-4 map gives the class,
              else a file ending in its last two segments.
  zig         `@import("x.zig")` / `@import("x.zon")` relative to the file; a module
              name -> the module root build.zig declares with `b.path("<name>.zig")`
              (by file name: build.zig is code, so the name->root binding is read
              by name, not evaluated). std/builtin/root and dependencies are external.
  ruby        require_relative exact; require under a load-path root (a lib/, test/
              or spec/ directory, or the repo root). `Kernel.require` / `Kernel.load`
              and `autoload`'s second argument count the same way (`load` only for a
              path with its `.rb`). A one-argument `autoload :C` under `extend
              ActiveSupport::Autoload` names the underscored namespace path. A path built from the file's own directory
              (`__dir__`, `__FILE__`: File.join, File.expand_path, `+`, `#{}`) with
              one literal is exact.
  rust        `mod a;` -> a.rs or a/mod.rs beside a mod.rs or crate root (lib/main/
              build.rs, a file in tests/, examples/, benches/ or src/bin/), else in
              the file's own stem directory; `#[path = "p"] mod a;` -> p beside the
              file. `use` paths (#4544), from the use tree: `crate::`/`self::`/`super::`
              (inline `mod x { }` blocks counted) or a child module, else a crate --
              a Cargo.toml path dependency, a `[workspace.dependencies]` one, or any
              package's lib name -- else external; Rust 2015 (no `edition`) is
              crate-relative. A path is the deepest module that is a file
              (a/b.rs, a/b/mod.rs under the crate dir), plus, for an item below it,
              what that module's own `use`s of the name and globs mean (re-exports,
              two hops). `extern crate x` -> x's lib root. A `[[bin]] path` is a crate
              root like src/main.rs (ripgrep's crates/core/main.rs).
  perl        `use A::B` / `require A::B` -> a file ending in A/B.pm; below a lib/ (or perl5/) directory a
              file's path is its module name, so the exact one wins and `use B` names no lib/A/B.pm.
              `use parent` / `use base` also load the modules they list, unless `-norequire` (#10715).
  objective-c the C rule (`#import` is `#include` once); `@import Module;` is a
              framework module, external. `<Fw/X.h>` with no such path in the repo, where Fw is a
              framework the repo builds (a `Fw.xcodeproj`, a `Fw.podspec`, a podspec's
              `header_dir` / `module_name`), is the files ending in X.h: the framework's headers
              are flattened (Objective-C++ `.mm` files included, same rule).
  dart        `package:p/x.dart` -> <p's pubspec.yaml directory>/lib/x.dart for a
              package in the repo, else external; `dart:` is the SDK; any other
              URI (import, export, part, part of) is relative to the file.
  kotlin, scala
              by PACKAGE and NAME, never by path: every file's package and its
              top-level declarations are indexed, and `a.b.C` is a file declaring
              C in package a.b. A member or nested import falls back to its
              owner's file; `a.b.*` / `a.b._` is the package's files (or an
              object's); Scala retries a name relative to each enclosing package.
              A Java class is found by Java's rule (a/b/C.java).
  haskell     `import A.B.C` -> a file ending in A/B/C.hs (.lhs, .hsc).
  shell       `source p` / `. p`: relative to the file, else by suffix; a path
              behind a variable (`"$DIR/lib/x.sh"`) keeps its literal tail and
              matches by suffix; the script's own directory (`$(dirname "$0")/x.sh`,
              `${0%/*}/x.sh`) is that file only.
  solidity    `./`/`../` relative to the file; `@scope/pkg/x.sol` through a
              package.json in the repo named @scope/pkg (npm remapping); else
              from the project root; otherwise a dependency.

  powershell  `Import-Module p` / `using module p` / `. p.ps1`: `$PSScriptRoot` and a plain relative
              path resolve against the file, a path behind another variable keeps its literal tail
              (suffix match), a bare name is a module (Name.psm1 / Name.psd1 anywhere). `using
              namespace|assembly` names no file; a `. $f` is dynamic.
  tcl         `source p`: a literal path against the file, else its literal tail by suffix
              (`[file join $d a b.tcl]` -> a/b.tcl); a fully dynamic path is not scored.
              `package require X`: the files that `package provide X` (or a `X-1.0.tm` module), including a
              provide a plugin manager `eval`s into its child interpreter. A require the grammar loses (before
              a `;# comment`, or after a parse error) is read from command position in the text.

  csharp      by NAMESPACE and NAME, never by path (a .cs file's directory means nothing):
              `using A.B;` names a namespace (block or file-scoped declaration), which has
              no file of its own: import contract C7, so no edge, never one per declaring
              file; `using static A.B.C;` the files declaring type C in A.B (a nested type
              falls back to its owner); `using X = A.B.C;` the same when C is a type;
              `global using` alike. `#if` / `#region` bodies are read, every branch. A using inside `namespace N { }` is also tried under each
              enclosing namespace of N. A namespace nothing in the repo declares (System.*) is external.

  swift       by MODULE and NAME, never by path: `import Mod` (also `@testable`, `@_exported`,
              `public import`) names a SwiftPM target, which has no file of its own: import
              contract C7, so no edge. `import struct|class|enum|protocol|typealias|func|var|let
              Mod.Name` the files in target Mod's directory declaring Name (a nested name falls
              back to its owner; an extension counts as a declaration). Targets and their
              directories come from Package.swift, read by pattern (it is code): `path:` else
              Sources/<Name>, Tests/<Name> (testTarget), Plugins/<Name> (plugin). `#if` bodies
              are read, every branch. A module no target names (Foundation, WinSDK) is external.

  groovy      `import` by PACKAGE and NAME, never by path (as Kotlin / Scala): `import a.b.C`, `import a.b.C as D`
              and `import static a.b.C.m` the files declaring C in a.b (a nested or member name falls
              back to its owner); `import a.b.*` names a package: import contract C7, so no edge;
              `import static a.b.C.*` is C's file. Read by pattern on text with comments and strings
              blanked (the tree-sitter grammar parses `import` as a generic command and breaks on
              `a.b.*` followed by another import). A script file with no class declares its file stem.
              A script load is by path: `new File("x.groovy")` given to loadScript / runScript /
              evaluate, or kept in a `File x =` (or in an untyped variable one of them takes later),
              from the loader's directory (`${scriptDir}/` is it). Gradle's `apply from: 'f'` (bare,
              `$projectDir/` or `file(..)`) and Jenkins' `load 'f.groovy'` are statements with a literal.
              A Java class is found by Java's rule (a/b/C.java); java.* / groovy.* are external.

  fortran     by MODULE NAME, never by path: `use m`, `use m, only: x` and `use :: m` are the files
              declaring `module m` (case-insensitive; a name two files declare is both). `use,
              intrinsic :: m` is the standard's module, no edge. `module procedure/subroutine/
              function` are not module declarations. `submodule (p) s` declares no usable name, but it
              depends on `module p`; `submodule (p:q) s` depends on submodule `q` of `p` as well.
              `include 'f'` / `#include "f"` are the file by path suffix. Comments
              blanked first (`!` to end of line; fixed-form `c`/`*` in column 1).

  matlab      by PACKAGE and NAME, never by path: `+a/+b/C.m` is `a.b.C` (a class or package function),
              `@C/C.m` is class C. `import a.b.C` is that file (`import C.m` a member: the owner's
              file); `import a.b.*` names a package: contract C7, no edge, unless a.b is a class (its
              static members: the class file). Several arguments on one line are each scored.
              `%` and `%{ %}` comments blanked. matlab.* / java.* / org.* match no file: external.

  elixir      by MODULE, never by path: `defmodule A.B` (a nested `defmodule C` is A.B.C) is the file that
              declares it. `alias` / `import` / `require` / `use` of a module name are that file;
              `alias A.{B, C}` (also across lines) is each of A.B, A.C; `alias __MODULE__.X` is
              the enclosing module's X. Heredocs and `#` comments blanked first. A module the repo
              does not declare (Enum, Plug.Conn, an Erlang `:atom`) and a namespace prefix are
              external: no file. A reference to the file's own module is no edge.

  erlang      by MODULE and by INCLUDE PATH: `-behaviour(m)` / `-behavior(m)` and `-import(m, [...])` are
              the `m.erl` file (a module is its file stem); `-include("x.hrl")` is the file beside this one,
              then `../include/x.hrl`, then any file by that path suffix; `-include_lib("app/include/x.hrl")`
              the file by that path suffix, or with the app directory dropped when the repo holds it. `%`
              comments blanked. OTP modules (gen_server, lists) and a dependency's header match no file:
              external. A reference to the file's own module is no edge.

  ocaml       by MODULE, never by path: a file's module is its stem with the first letter capitalised
              (`src/cmdliner_term.ml` is `Cmdliner_term`); the `.ml` and its `.mli` are one module.
              `open M` / `open! M` / `include M` / `let open M in` is that module's file(s); for a dotted
              path (`open Cmdliner.Term.Syntax`) the first component the repo has a file for (a
              submodule is no file of its own). `(* *)` comments (nested) and string literals blanked
              first. A qualified use `M.x` and `module X = M` are not import statements (contract:
              docs/import_rule_contract.md). Stdlib and a library's modules match no file: external.
              A reference to the file's own module is no edge.

  julia       by MODULE, never by path: `module A` / `baremodule A` is the file that declares it. `using` /
              `import` of `A`, `A: x`, `A as B` or `A, B.C` (each path scored; after `:` only the first). A
              relative path (`using .Local`, `using ..Parent`) is the deepest component the repo declares as
              a module; an absolute path is the package entry file `src/<Name>.jl` (then its deepest declared
              submodule), so `using Test` is the stdlib even if the repo declares a `module Test`. A statement-level
              `include("f.jl")`, `include(Mod, "f.jl")`, `Base.include(Mod, "f.jl")` or `include(joinpath(@__DIR__,
              "a", "f.jl"))` names the file relative to the including file (#10703; a computed path names none).
              `#=` `=#` (not nested) and `#` comments, strings and char literals blanked first. Other packages match no file: external. A
              reference to the file's own module is no edge.

  nim         by PATH: `import a/b` is `a/b.nim` relative to the importing file's directory, else under any root
              (the suffix match stands in for nimble's srcDir / --path); a bare `import m` is `m.nim` in the
              file's directory, else under any root. `import a, b`, `import p/[x, y/z]` (each leaf scored), `from m
              import x` (only m), `include f`, `import m as n` / `import m except x` (m) all name a module;
              `export` and a quoted path (`import "x"`, not an engine hit either) are not scored. `std/...` is the
              standard library: external, as is any module the repo has no file for. `#[ ]#` / `##[ ]##` (nested),
              `#` comments, strings (raw, triple-quoted) and char literals blanked first. A multi-line statement
              continues after a trailing `,`, an open `[`, or a bare `import`. A reference to the file's own
              module is no edge.

  r           by PATH or by PACKAGE: `source("a/b.R")` / `sys.source("f.R", ...)` with a literal path is that file,
              relative to the importing file's directory, else a suffix match under any root (R resolves it
              against the working directory, which the corpus does not carry). `library(p)`, `require(p)`,
              `requireNamespace("p")` and `loadNamespace("p")` name a PACKAGE, so they are scored only when `p`
              is the `Package:` of a DESCRIPTION file in the repo: every `R/*.R` file of that package is a right
              target (the importing file excluded). Any other package is external, as is `pkg::fn` (no
              statement) and a call whose argument is not a literal (`source(file.path(...))`, `library(p,
              character.only = TRUE)`). `#` comments and multi-line strings are blanked first, and a call spelled
              inside a string is not one. When several DESCRIPTIONs declare one `Package:` name, the package
              whose directory holds the importing file is the one named; when none holds it, none is (even if only
              one of them has `R/*.R` files).

  hcl         by DIRECTORY: a Terraform `module "x" { source = "./m" }` (or `../m`) names a directory, so every
              `.tf` file in it is a right target (the importing file excluded). A registry address, a `git::` or
              URL source and any directory the repo has no `.tf` for are external. `#`, `//`, `/* */` comments and
              heredoc bodies are blanked first; only a `source` of the module block itself (not of a nested
              block) counts.

    crystal  `require "./x"` / `"../x"` from the importer's directory: `x.cr`, else
         `x/x.cr`; a trailing `/*` is every `.cr` of the directory, `/**` of the tree.
         Any other name is a shard: this repo's own (the `name:` in a `shard.yml`)
         resolves under its `src/`; every other one is external.
         `include M` / `extend M` (read line by line: the grammar loses the nesting) name a module by Crystal's
         lexical lookup, the innermost enclosing namespace first; every file that
         declares or reopens that `module` is a right target. A name no scanned file
         declares is external. Outside spec/, declarations under spec/ are not seen.
         Ancestors' constants are not searched.
  css    `@import` (string or url(), comma lists, Less options) and Sass `@use` /
         `@forward`, from the importer's directory. A .scss / .sass target without a
         suffix also tries the partial `_x` and the directory's index; a .less one
         adds `.less`. URLs, `~pkg` and `sass:` modules are external. Comments do
         not count.
  makefile  `include` / `-include` / `sinclude` (not on a recipe line), one import per
         file name: from the makefile's directory, else any file ending in the name;
         a wildcard is every match in the directory. `$(TOP)/dir/x.mk` keeps its literal
         tail and matches by suffix; any other name built from a variable is not scored.
  html   `<script src>`, and `<link href>` whose rel loads a resource (stylesheet,
         preload, icon, manifest...), read by tree-sitter: from the page's directory;
         `/x` from the repo root, else any file ending in it. URLs and template
         expressions are external.
  ada    `with A.B, C;` (also `limited` / `private with`) by library unit name, case
         insensitive: the files declaring that package or subprogram at column one,
         specs before bodies. Aspects, record extensions and generic formals are not
         context clauses. Predefined units are external.
  fsharp `open A.B` (as written, or under an enclosing or earlier-opened namespace):
         the files declaring `module A.B`. A namespace has no file (contract C7), so
         it is not scored; `open type N.T` is the files declaring T in N. `#load`
         paths from the script's directory. Comments and strings do not count.
  scheme R7RS / R6RS `(import ...)` (through only / except / prefix / rename / for)
         and Guile `use-modules` / `#:use-module` by library name: the files with that
         `define-library`, `library` or `define-module`. `include`, `include-ci`,
         `include-library-declarations`, `load` and a Racket `require` string, from the
         file's directory. Quoted data, comments and other names are not scored.
  embedded_python
         the python rule.
  sqlite `.read` / `.load` / `.import` at the left margin, `ATTACH 'file'` and
         `load_extension('file')` naming a repo file: from the script's directory or
         one above it (the shell resolves against its working directory, which the
         corpus does not carry). Comments and string literals do not count.

NOT HERE: COBOL. tree-sitter-cobol has no EXEC SQL / EXEC CICS rule, so its
  error recovery swallows the COPY statements after one (CBSA's ACCTCTRL: one
  ERROR node spans lines 85-127, taking three COPYs with it) -- it found 64 of
  CBSA's ~148 COPY/INCLUDE statements. COBOL's copybook and call edges are scored
  against the hand-verified answer keys instead (tests/cobol_mainframe/, gated by
  ground_truth_ledger.py on every PR), a stronger truth than this parser gives.

  These are the rules a compiler or interpreter applies, minus configuration
  the corpus does not carry (include flags, tsconfig paths, GOPATH, @INC); where
  configuration would pick one root, the suffix match accepts any. Disagreements
  are leads to check against source, per CLAUDE.md's comparative-correctness
  rule: a dynamic import the parser cannot see (`__import__('x')`) shows up as a
  false positive the engine actually got right.

    python tests/tools/import_graph_accuracy.py --fetch-only   # clone the pinned repos (once)
    python tests/tools/import_graph_accuracy.py                # report
    python tests/tools/import_graph_accuracy.py --samples 5    # + example FP/FN
    python tests/tools/import_graph_accuracy.py --buckets 3    # + FP/FN by cause, raw + validated
    python tests/tools/import_graph_accuracy.py --ledger       # merge the shapes into the graph
                                                               # comparison ledger (#3641)
    python tests/tools/import_graph_accuracy.py --ci           # gate vs the baseline
    python tests/tools/import_graph_accuracy.py --regenerate   # rewrite the baseline
"""

from __future__ import annotations

import argparse
import ast
import bisect
import collections
import concurrent.futures
import fnmatch
import json
import os
import posixpath
import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from collections.abc import Callable, Iterable

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS = Path(os.environ.get("IMPORT_GRAPH_CORPUS_PATH", REPO_ROOT.parent / "import-graph-corpus"))
MANIFEST = REPO_ROOT / "tests" / "import_graph_corpus.json"
BASELINE = REPO_ROOT / "tests" / "import_graph_accuracy_baseline.json"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import graph_ledger as gl  # noqa: E402

from gitgalaxy.core.graph_engine import GraphIndex, pagerank
from gitgalaxy.core.source_text import decode_bytes, read_source

LANGS = (
    "python",
    "go",
    "c",
    "cpp",
    "java",
    "javascript",
    "typescript",
    "lua",
    "php",
    "zig",
    "ruby",
    "rust",
    "perl",
    "objective-c",
    "dart",
    "kotlin",
    "scala",
    "haskell",
    "shell",
    "solidity",
    "csharp",
    "swift",
    "powershell",
    "tcl",
    "groovy",
    "fortran",
    "matlab",
    "elixir",
    "erlang",
    "ocaml",
    "julia",
    "nim",
    "hcl",
    "r",
    "crystal",
    "css",
    "makefile",
    "html",
    "ada",
    "fsharp",
    "scheme",
    "embedded_python",
    "sqlite",
)

# Gate tolerance, in percentage points, before --ci calls a drop a regression.
TOLERANCE_PP = 0.5
# A language whose measurement has fewer resolvable imports than this is
# reported but not gated: one statement would swing it by several points.
MIN_GATED_IMPORTS = 5

_ZIG_B_PATH = re.compile(r'\bb\.path\(\s*"([^"\n]{1,200}\.zig)"\s*\)')
_RUBY_LOAD_ROOT = re.compile(r"(?:.*/)?(?:lib|test|spec)|")
_JS_EXTS = (".ts", ".tsx", ".d.ts", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")
# the C include path (Group.include_roots): include/ and inc/ are on it by convention, and a multi-segment
# include proves the directory it resolves through
_C_INCLUDE_DIR_NAMES = frozenset({"include", "inc"})
_C_INCLUDE_SPEC = re.compile(r'^[ \t]*#[ \t]*(?:include|import)[ \t]*[<"]([^>"\n]{1,300})[>"]', re.MULTILINE)
_C_FAMILY_EXTS = (".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".hxx", ".m", ".mm", ".inl", ".ipp", ".tcc")


# ----------------------------------------------------------------------------- file sets


class Group:
    """The files of one scanned repo group, by path relative to the group root."""

    def __init__(self, files: Iterable[str], root: Path | None = None):
        self.root = root
        self.files = set(files)
        self._cache: dict[str, Any] = {}
        self.by_dir: dict[str, set[str]] = collections.defaultdict(set)
        for f in self.files:
            self.by_dir[posixpath.dirname(f)].add(f)

    def exact(self, path: str) -> set[str]:
        path = posixpath.normpath(path)
        return {path} if path in self.files else set()

    def suffix(self, tail: str) -> set[str]:
        """Files whose path is `tail` or ends in `/tail` -- a match under any root."""
        tail = tail.strip("/")
        if not tail:
            return set()
        return {f for f in self.files if f == tail or f.endswith("/" + tail)}

    def read_json(self, rel: str) -> Any:
        if self.root is None or rel not in self.files:
            return None
        try:
            return json.loads(read_source(self.root / rel).text)
        except (OSError, ValueError):
            return None

    def go_modules(self) -> list[tuple[str, str]]:
        """(module path, its directory) for every go.mod, longest module first."""
        if "go" not in self._cache:
            mods = []
            # From disk: a scan does not record go.mod as a source file.
            for gomod in sorted(self.root.rglob("go.mod")) if self.root is not None else []:
                f = gomod.relative_to(self.root).as_posix()
                if "/vendor/" in f"/{f}" or "/testdata/" in f"/{f}":
                    continue
                try:
                    text = read_source(gomod).text
                except OSError:
                    continue
                module = next((ln.split()[1].strip('"') for ln in text.splitlines() if ln.startswith("module ")), None)
                if module:
                    mods.append((module, posixpath.dirname(f)))
            self._cache["go"] = sorted(mods, key=lambda m: -len(m[0]))
        return self._cache["go"]

    def zig_module_roots(self) -> list[str]:
        """Every file a build.zig names with `b.path("...")` -- module root sources."""
        if "zig" not in self._cache:
            roots = []
            for build in sorted(self.root.rglob("build.zig")) if self.root is not None else []:
                base = build.parent.relative_to(self.root).as_posix()
                try:
                    text = read_source(build).text
                except OSError:
                    continue
                for m in _ZIG_B_PATH.finditer(text):
                    roots.append(posixpath.normpath(posixpath.join("" if base == "." else base, m.group(1))))
            self._cache["zig"] = roots
        return self._cache["zig"]

    def psr4(self) -> list[tuple[str, str]]:
        """(namespace prefix, directory) from composer.json autoload(-dev) psr-4, longest first."""
        if "psr4" not in self._cache:
            pairs = []
            data = self.read_json("composer.json") or {}
            for section in ("autoload", "autoload-dev"):
                for prefix, dirs in ((data.get(section) or {}).get("psr-4") or {}).items():
                    for d in [dirs] if isinstance(dirs, str) else dirs:
                        pairs.append((prefix.strip("\\"), d.strip("/")))
            self._cache["psr4"] = sorted(pairs, key=lambda m: -len(m[0]))
        return self._cache["psr4"]

    def python_module(self, dotted: str) -> set[str]:
        """The files an absolute Python module path can be: `a/b.py` or
        `a/b/__init__.py` under a SOURCE ROOT -- a directory that is not itself a
        package. `import types` is the stdlib, not `fastapi/types.py`: that file is
        `fastapi.types`, because `fastapi/` has an `__init__.py`."""
        m = dotted.replace(".", "/")
        out = set()
        for tail in (m + ".py", m + "/__init__.py"):
            for f in self.suffix(tail):
                prefix = f[: -len(tail)].rstrip("/")
                if not prefix or posixpath.join(prefix, "__init__.py") not in self.files:
                    out.add(f)
        return out

    def include_roots(self) -> frozenset[str]:
        """The directories the repo shows are on its C include path (the c, cpp rule above): the root, every
        include/ or inc/ directory, and every directory a multi-segment `#include`/`#import` resolves through."""
        if "c_roots" not in self._cache:
            roots = {""} | {d for d in self.by_dir if posixpath.basename(d) in _C_INCLUDE_DIR_NAMES}
            for f in sorted(self.files) if self.root is not None else []:
                if not f.endswith(_C_FAMILY_EXTS):
                    continue
                try:
                    text = read_source(self.root / f).text
                except OSError:
                    continue
                for m in _C_INCLUDE_SPEC.finditer(text):
                    spec = posixpath.normpath(m.group(1).strip()).strip("/")
                    if "/" in spec and not spec.startswith(".."):
                        roots.update(g[: -len(spec)].rstrip("/") for g in self.suffix(spec))
            self._cache["c_roots"] = frozenset(roots)
        return self._cache["c_roots"]

    def include_path(self, spec: str) -> set[str]:
        """`<spec>`: the files ending in /spec whose directory above spec is an include root."""
        spec = posixpath.normpath(spec).strip("/")
        roots = self.include_roots()
        return {f for f in self.suffix(spec) if f[: -len(spec)].rstrip("/") in roots}

    def dirs_with_suffix(self, tail: str) -> list[str]:
        tail = tail.strip("/")
        return [d for d in self.by_dir if d and (tail == d or tail.endswith("/" + d))]


# ----------------------------------------------------------------------------- import statements


def _text(node: Any, src: bytes) -> str:
    return src[node.start_byte : node.end_byte].decode("utf-8", "replace")


def _string_value(node: Any, src: bytes) -> str | None:
    """The literal content of a string node (quotes stripped), or None."""
    raw = _text(node, src).strip()
    if len(raw) >= 2 and raw[0] in "\"'`" and raw[-1] == raw[0]:
        return raw[1:-1]
    return None


def _walk(node: Any) -> Iterable[Any]:
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(reversed(n.children))


def python_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError):
        return []
    pkg = posixpath.dirname(rel)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.append(group.python_module(alias.name))
        elif isinstance(node, ast.ImportFrom):
            names = [a.name for a in node.names if a.name != "*"]
            if node.level:
                base = pkg.split("/") if pkg else []
                base = base[: len(base) - (node.level - 1)] if node.level > 1 else base
                prefix = "/".join(base)
                mod = (node.module or "").replace(".", "/")
                root = posixpath.join(prefix, mod) if mod else prefix
                targets: set[str] = set()
                if mod:
                    targets |= group.exact(root + ".py") | group.exact(posixpath.join(root, "__init__.py"))
                for n in names:
                    targets |= group.exact(posixpath.join(root, n + ".py"))
                    targets |= group.exact(posixpath.join(root, n, "__init__.py"))
                if not mod and not targets:
                    targets |= group.exact(posixpath.join(root, "__init__.py"))
                out.append(targets)
            elif node.module:
                targets = group.python_module(node.module)
                for n in names:
                    targets |= group.python_module(f"{node.module}.{n}")
                out.append(targets)
    return out


def _ts_tree(lang: str, src: bytes) -> Any:
    import tree_sitter_language_pack

    return tree_sitter_language_pack.get_parser(lang).parse(src).root_node


def go_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    for n in _walk(_ts_tree("go", src)):
        if n.type == "import_spec":
            for c in n.children:
                if c.type in ("interpreted_string_literal", "raw_string_literal"):
                    path = _string_value(c, src) or ""
                    targets: set[str] = set()
                    # Go's rule: an import path inside a module is the module's
                    # directory plus the rest of the path; outside every go.mod
                    # it is another module (external).
                    for module, mdir in group.go_modules():
                        if path == module or path.startswith(module + "/"):
                            d = posixpath.normpath(posixpath.join(mdir, path[len(module) :].lstrip("/")))
                            d = "" if d == "." else d
                            targets = {f for f in group.by_dir.get(d, ()) if f.endswith(".go")}
                            break
                    out.append(targets)
    return out


def c_imports(lang: str) -> Callable[[bytes, str, Group], list[set[str]]]:
    def imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
        out = []
        for n in _walk(_ts_tree(lang, src)):
            if n.type != "preproc_include":
                continue
            for c in n.children:
                if c.type == "string_literal":
                    spec = _string_value(c, src) or ""
                    local = group.exact(posixpath.join(posixpath.dirname(rel), spec))
                    out.append(local or group.suffix(spec))
                elif c.type == "system_lib_string":
                    spec = _text(c, src).strip("<> ")
                    found = group.include_path(spec)
                    if not found and lang == "objc":
                        found = _objc_framework_header(spec, group)
                    out.append(found)
        return out

    return imports


def _objc_frameworks(group: Group) -> set[str]:
    """Framework names the repo itself builds: `Name.xcodeproj`, `Name.podspec`, a podspec's header_dir / module_name."""
    if "objc_fw" not in group._cache:
        names: set[str] = set()
        for f in group.files:
            stem, ext = posixpath.splitext(posixpath.basename(f))
            if ext == ".podspec" and group.root is not None:
                names.add(stem)
                text = read_source(group.root / f).text
                names.update(
                    m.group(1) for m in re.finditer(r"\b(?:header_dir|module_name)\s*=\s*['\"]([^'\"]+)['\"]", text)
                )
        for d in group.by_dir:
            for part in d.split("/"):
                if part.endswith(".xcodeproj"):
                    names.add(part[: -len(".xcodeproj")])
        group._cache["objc_fw"] = names
    return group._cache["objc_fw"]


def _objc_framework_header(spec: str, group: Group) -> set[str]:
    """`<Fw/X.h>` where Fw is a framework this repo builds: its headers are flattened into the framework, so X.h is
    found by its own path tail wherever the source tree keeps it (a CocoaPods header_dir or an Xcode header map)."""
    fw, _, rest = spec.partition("/")
    return group.suffix(rest) if rest and fw in _objc_frameworks(group) else set()


def java_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    for n in _walk(_ts_tree("java", src)):
        if n.type != "import_declaration":
            continue
        text = _text(n, src)
        ident = next((c for c in n.children if c.type == "scoped_identifier"), None)
        if ident is None:
            continue
        parts = _text(ident, src).split(".")
        if any(c.type == "asterisk" for c in n.children):
            targets = set()
            for d in group.dirs_with_suffix("/".join(parts)):
                targets |= {f for f in group.by_dir[d] if f.endswith(".java")}
            out.append(targets)
            continue
        if text.split()[1:2] == ["static"] and len(parts) > 1:
            parts = parts[:-1]
        targets = group.suffix("/".join(parts) + ".java")
        # A nested class (`a.b.Outer.Inner`) lives in its outer class's file.
        while not targets and len(parts) > 2 and parts[-2][:1].isupper():
            parts = parts[:-1]
            targets = group.suffix("/".join(parts) + ".java")
        out.append(targets)
    return out


def _exports_leaves(value: Any, depth: int = 0) -> list[str]:
    """Every string target of a package.json `exports` value, in declaration order."""
    if isinstance(value, str):
        return [value]
    if depth > 6:
        return []
    items = value if isinstance(value, list) else list(value.values()) if isinstance(value, dict) else []
    return [leaf for item in items for leaf in _exports_leaves(item, depth + 1)]


def _self_reference(spec: str, rel: str, group: Group) -> set[str] | None:
    """Node's self-reference (#3789): inside a package, `name/sub` is the file the nearest
    package.json's `exports["./sub"]` declares. None when the specifier is not one."""
    if group.root is None:
        return None
    here = posixpath.dirname(rel)
    while True:
        manifest = group.root / here / "package.json"
        if manifest.is_file():
            try:
                pkg = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            break
        if not here:
            return None
        here = posixpath.dirname(here)
    name = pkg.get("name")
    if not isinstance(name, str) or not (spec == name or spec.startswith(name + "/")):
        return None
    return _declared_export(pkg, here, spec[len(name) :], group)


def _declared_export(pkg: dict, pkg_dir: str, tail: str, group: Group) -> set[str] | None:
    """The file `pkg`'s `exports["." + tail]` names, or None."""
    exports = pkg.get("exports")
    sub = "." + tail
    if not isinstance(exports, dict):
        return None
    leaves = _exports_leaves(exports[sub]) if sub in exports else []
    if not leaves:  # a `"./dir/*": "./src/dir/*"` pattern: the `*` stands for the rest of the specifier
        for key, value in exports.items():
            if key.endswith("*") and sub.startswith(key[:-1]) and "*" not in key[:-1]:
                leaves = [t.replace("*", sub[len(key) - 1 :]) for t in _exports_leaves(value)]
                break
    return _declared_targets(leaves, pkg_dir, group)


def _declared_targets(leaves: list[str], pkg_dir: str, group: Group) -> set[str] | None:
    """The scanned file of the first package.json target that names one: the file itself, its TypeScript source, or the
    source a build output is emitted from (`outDir` -> `rootDir`)."""
    for target in leaves:
        base = posixpath.normpath(posixpath.join(pkg_dir, target))
        for path in (base, _built_source(base, pkg_dir, group)):
            if path is None:
                continue
            stem = posixpath.splitext(path)[0]
            found = {c for c in [path, *(stem + e for e in (".ts", ".tsx", ".mts", ".cts"))] if c in group.files}
            if found:
                return found
    return None


def _build_dirs(cfg: str, group: Group, depth: int = 0) -> dict[str, str]:
    """`outDir` / `rootDir` of one tsconfig as group-relative directories, inherited through relative `extends`."""
    try:
        data = _json_with_comments(read_source(group.root / cfg).text) if group.root is not None else None  # type: ignore[operator]
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    cfg_dir = posixpath.dirname(cfg)
    out: dict[str, str] = {}
    parent = data.get("extends")
    if depth < 4 and isinstance(parent, str) and parent.startswith("."):
        name = parent if parent.endswith(".json") else parent + ".json"
        out = _build_dirs(posixpath.normpath(posixpath.join(cfg_dir, name)), group, depth + 1)
    options = data.get("compilerOptions")
    for key in ("outDir", "rootDir"):
        value = options.get(key) if isinstance(options, dict) else None
        if isinstance(value, str):
            out[key] = posixpath.normpath(posixpath.join(cfg_dir, value))
    return out


def _built_source(path: str, pkg_dir: str, group: Group) -> str | None:
    """The path under `rootDir` that the package's tsconfig.json emits to `path`, or None."""
    dirs = _build_dirs(posixpath.join(pkg_dir, "tsconfig.json"), group)
    out, root = dirs.get("outDir"), dirs.get("rootDir")
    if out is None or root is None or not path.startswith(out + "/"):
        return None
    return posixpath.normpath(posixpath.join(root, path[len(out) + 1 :]))


def _subpath_import(spec: str, rel: str, group: Group) -> set[str] | None:
    """#10124: a `#alias` the nearest package.json's `imports` map declares (an exact key beats a pattern, the longest
    prefix wins). None when no key matches or no target is a scanned file of the package."""
    if group.root is None or not spec.startswith("#"):
        return None
    here = posixpath.dirname(rel)
    while True:
        if (group.root / here / "package.json").is_file():
            try:
                pkg = json.loads(read_source(group.root / here / "package.json").text)
            except (OSError, ValueError):
                return None
            break
        if not here:
            return None
        here = posixpath.dirname(here)
    imports = pkg.get("imports") if isinstance(pkg, dict) else None
    if not isinstance(imports, dict):
        return None
    leaves = _exports_leaves(imports[spec]) if spec in imports and "*" not in spec else []
    if not leaves:
        best = -1
        for key, value in imports.items():
            head, star, tail = key.partition("*")
            if (
                star
                and len(head) > best
                and len(spec) >= len(head) + len(tail)
                and spec.startswith(head)
                and spec.endswith(tail)
            ):
                best, capture = len(head), spec[len(head) : len(spec) - len(tail)]
                leaves = [t.replace("*", capture) for t in _exports_leaves(value)]
    return _declared_targets([t for t in leaves if t.startswith("./")], here, group)


def _workspace_sibling(spec: str, group: Group) -> set[str] | None:
    """#4254: in a repo whose root package.json declares `workspaces`, a bare `name/sub` naming another
    package.json's `name` is the file that package's `exports` declares for `./sub`."""
    if group.root is None:
        return None
    try:
        root_pkg = json.loads((group.root / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(root_pkg, dict) or not root_pkg.get("workspaces"):
        return None
    parts = spec.split("/")
    name = "/".join(parts[: 2 if spec.startswith("@") else 1])
    for manifest in sorted(group.root.rglob("package.json")):
        rel_dir = posixpath.dirname(manifest.relative_to(group.root).as_posix())
        if "node_modules" in rel_dir.split("/"):
            continue
        try:
            pkg = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(pkg, dict) and pkg.get("name") == name:
            return _declared_export(pkg, rel_dir, spec[len(name) :], group)
    return None


def _json_with_comments(text: str) -> Any:
    """tsconfig.json / jsconfig.json allow comments and trailing commas; strip both (outside strings) and parse."""
    text = re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m.group(1) or "", text, flags=re.S)
    return json.loads(re.sub(r",(\s*[}\]])", r"\1", text))


def _ts_path_map(cfg: str, group: Group, depth: int = 0) -> dict[str, list[str]]:
    """The effective `compilerOptions.paths` of one tsconfig, as {pattern: [group-relative target patterns]}: relative to its
    `baseUrl` when set, else to the config's own directory (TypeScript >= 4.1). A config that declares `paths` replaces its
    `extends` parent's; one that does not inherits them."""
    key = ("tsconfig-paths", cfg)
    if key in group._cache:
        return group._cache[key]
    out: dict[str, list[str]] = {}
    try:
        data = _json_with_comments(read_source(group.root / cfg).text) if group.root is not None else None  # type: ignore[operator]
    except (OSError, ValueError):
        data = None
    if isinstance(data, dict):
        cfg_dir = posixpath.dirname(cfg)
        parent = data.get("extends")
        if depth < 4 and isinstance(parent, str) and parent.startswith(".") and group.root is not None:
            target = posixpath.normpath(
                posixpath.join(cfg_dir, parent if parent.endswith(".json") else parent + ".json")
            )
            if (group.root / target).is_file():
                out = dict(_ts_path_map(target, group, depth + 1))
        options = data.get("compilerOptions")
        paths = options.get("paths") if isinstance(options, dict) else None
        if isinstance(paths, dict):
            base_url = options.get("baseUrl")
            base = posixpath.normpath(posixpath.join(cfg_dir, base_url)) if isinstance(base_url, str) else cfg_dir
            out = {
                pattern: [posixpath.normpath(posixpath.join(base, t)) for t in targets if isinstance(t, str)]
                for pattern, targets in paths.items()
                if isinstance(targets, list)
            }
    group._cache[key] = out
    return out


def _tsconfig_alias(spec: str, rel: str, group: Group) -> set[str] | None:
    """A bare specifier that the nearest tsconfig.json / jsconfig.json `paths` maps (an `@/*` alias to the project root): the
    files its targets name, by the compiler's rule (an exact key beats a wildcard, the longest prefix wins). None when no config
    maps it, or when the mapping names nothing in the repo (a generated or external target is not scored)."""
    if group.root is None:
        return None
    directory = posixpath.dirname(rel)
    while True:
        cfg = next(
            (
                posixpath.join(directory, n)
                for n in ("tsconfig.json", "jsconfig.json")
                if (group.root / directory / n).is_file()
            ),
            None,
        )
        if cfg is not None or not directory:
            break
        directory = posixpath.dirname(directory)
    if cfg is None:
        return None
    mapped = _ts_path_map(cfg, group)
    if not mapped:
        return None
    capture = None
    targets: list[str] = []
    if spec in mapped:
        targets = mapped[spec]
    else:
        best = -1
        for pattern, tgts in mapped.items():
            if pattern.count("*") != 1:
                continue
            head, tail = pattern.split("*")
            if (
                spec.startswith(head)
                and spec.endswith(tail)
                and len(spec) >= len(head) + len(tail)
                and len(head) > best
            ):
                best, capture, targets = len(head), spec[len(head) : len(spec) - len(tail)], tgts
    found: set[str] = set()
    for target in targets:
        base = target.replace("*", capture) if capture is not None else target
        cands = [base] + [base + e for e in _JS_EXTS] + [posixpath.join(base, "index" + e) for e in _JS_EXTS]
        found |= {c for c in cands if c in group.files}
    return found or None


def _manifest_entry(directory: str, group: Group) -> str | None:
    """The scanned file `<directory>/package.json` names with `module` or `main`, else None."""
    if group.root is None:
        return None
    try:
        pkg = json.loads((group.root / directory / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(pkg, dict):
        return None
    for key in ("module", "main"):
        target = pkg.get(key)
        if isinstance(target, str):
            hit = posixpath.normpath(posixpath.join(directory, target))
            if hit in group.files:
                return hit
    return None


_TS_REFERENCE_PATH = re.compile(r"""///\s*<reference\s+path\s*=\s*(?:"([^"\n]+)"|'([^'\n]+)')""")


def js_imports(lang: str) -> Callable[[bytes, str, Group], list[set[str]]]:
    def resolve(spec: str, rel: str, group: Group) -> set[str] | None:
        relative = spec in (".", "..") or spec.startswith(("./", "../"))
        if relative and (spec.endswith("/") or spec.split("/")[-1] in (".", "..")):
            # a directory (#10124): its package.json entry, else its index; never the file beside it
            base = posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))
            base = "" if base == "." else base
            entry = _manifest_entry(base, group)
            if entry:
                return {entry} - {rel}
            return {
                posixpath.join(base, "index" + e) for e in _JS_EXTS if posixpath.join(base, "index" + e) in group.files
            } - {rel}
        if not spec.startswith(("./", "../")):
            return (
                _tsconfig_alias(spec, rel, group)
                or _subpath_import(spec, rel, group)
                or _self_reference(spec, rel, group)
                or _workspace_sibling(spec, group)
            )  # else not scored
        base = posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))
        cands = [base] + [base + e for e in _JS_EXTS] + [posixpath.join(base, "index" + e) for e in _JS_EXTS]
        stem, ext = posixpath.splitext(base)
        if ext in (".js", ".jsx", ".mjs", ".cjs"):  # ESM spelling of a TS source: './a.js' -> a.ts
            cands += [stem + e for e in (".ts", ".tsx", ".mts", ".cts", ".d.ts")]
        return {c for c in cands if c in group.files}

    def imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
        out = []
        tree = _ts_tree(lang, src)
        if lang == "typescript":
            # `/// <reference path="x" />` (#10124): a file the compiler loads, read only before the first statement
            for n in tree.children:
                if n.type != "comment":
                    break
                m = _TS_REFERENCE_PATH.match(_text(n, src))
                if m:
                    path = m.group(1) or m.group(2)
                    targets = resolve(path if path.startswith(("./", "../")) else "./" + path, rel, group)
                    if targets is not None:
                        out.append(targets)
        for n in _walk(tree):
            spec = None
            if n.type in ("import_statement", "export_statement"):
                s = next((c for c in n.children if c.type == "string"), None)
                spec = _string_value(s, src) if s is not None else None
            elif n.type == "call_expression" and n.children:
                callee = n.children[0]
                if callee.type == "import" or (callee.type == "identifier" and _text(callee, src) == "require"):
                    args = next((c for c in n.children if c.type == "arguments"), None)
                    first = next((c for c in args.children if c.type == "string"), None) if args else None
                    spec = _string_value(first, src) if first is not None else None
            if spec:
                targets = resolve(spec, rel, group)
                if targets is not None:
                    out.append(targets)
        return out

    return imports


def _lua_shadowed(init: str, group: Group) -> bool:
    """Whether `X/init.lua` sits beside an `X.lua` the scan left out: Lua loads `?.lua` first, so
    `require "X"` names that file and never the directory's init.lua."""
    plain = init[: -len("/init.lua")] + ".lua"
    return group.root is not None and plain not in group.files and (group.root / plain).is_file()


def lua_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    for n in _walk(_ts_tree("lua", src)):
        if n.type != "function_call" or not n.children or n.children[0].type != "identifier":
            continue
        fn = _text(n.children[0], src)
        if fn not in ("require", "dofile", "loadfile"):
            continue
        args = next((c for c in n.children if c.type == "arguments"), None)
        s = next((c for c in _walk(args) if c.type == "string"), None) if args else None
        spec = _string_value(s, src) if s is not None else None
        if not spec:
            continue
        if fn == "require":
            m = spec.replace(".", "/")
            inits = {f for f in group.suffix(m + "/init.lua") if not _lua_shadowed(f, group)}
            out.append(group.suffix(m + ".lua") | inits)
        else:
            out.append(group.suffix(spec))
    return out


def _php_class_file(fqn: str, group: Group) -> set[str]:
    """The file PSR-4 (composer.json) maps a fully-qualified class to; without a
    mapping, a file ending in its last two name segments."""
    fqn = fqn.strip("\\")
    for prefix, d in group.psr4():
        if prefix and (fqn == prefix or fqn.startswith(prefix + "\\")):
            rest = fqn[len(prefix) :].strip("\\").replace("\\", "/")
            return group.exact(posixpath.join(d, rest + ".php"))
    parts = [p for p in fqn.split("\\") if p]
    return group.suffix("/".join(parts[-2:]) + ".php") if parts else set()


def php_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    tree = _ts_tree("php", src)
    namespace = ""
    aliases: dict[str, str] = {}  # alias (last segment or `as` name) -> FQN, from `use` imports
    uses: list[str] = []
    traits: list[str] = []
    for n in _walk(tree):
        if n.type == "namespace_definition":
            nm = next((c for c in n.children if c.type == "namespace_name"), None)
            namespace = _text(nm, src) if nm is not None else ""
        elif n.type in (
            "require_expression",
            "require_once_expression",
            "include_expression",
            "include_once_expression",
        ):
            strings = [c for c in _walk(n) if c.type in ("encapsed_string", "string")]
            if len(strings) != 1:
                continue  # a computed path: not a literal the rule can resolve
            spec = (_string_value(strings[0], src) or "").lstrip("/")
            if not spec or "$" in spec:
                continue
            local = group.exact(posixpath.join(posixpath.dirname(rel), spec))
            out.append(local or group.suffix(spec))
        elif n.type == "namespace_use_declaration":
            if any(c.type in ("function", "const") for c in n.children):
                continue  # `use function` / `use const` import a symbol, not a class file
            prefix = next((c for c in n.children if c.type == "namespace_name"), None)
            group_node = next((c for c in n.children if c.type == "namespace_use_group"), None)
            clauses = group_node.children if group_node is not None else n.children
            base = (_text(prefix, src) + "\\") if (group_node is not None and prefix is not None) else ""
            for clause in clauses:
                if clause.type != "namespace_use_clause":
                    continue
                names = [c for c in clause.children if c.type in ("qualified_name", "name")]
                if not names:
                    continue
                fqn = base + _text(names[0], src)
                alias = _text(names[1], src) if len(names) > 1 else fqn.split("\\")[-1]
                aliases[alias] = fqn
                uses.append(fqn)
        elif n.type == "use_declaration":  # a trait used inside a class body
            traits += [_text(c, src) for c in n.children if c.type in ("qualified_name", "name")]
    out += [_php_class_file(fqn, group) for fqn in uses]
    for t in traits:  # PHP name resolution: fully qualified, an imported alias, else the current namespace
        if t.startswith("\\"):
            fqn = t
        elif t.split("\\")[0] in aliases:
            head, _, tail = t.partition("\\")
            fqn = aliases[head] + ("\\" + tail if tail else "")
        else:
            fqn = (namespace + "\\" + t) if namespace else t
        out.append(_php_class_file(fqn, group))
    return out


def zig_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    for n in _walk(_ts_tree("zig", src)):
        if n.type == "builtin_identifier" and _text(n, src) == "@import" and n.parent is not None:
            args = next((c for c in n.parent.children if c.type == "arguments"), None)
            s = next((c for c in _walk(args) if c.type == "string"), None) if args else None
            spec = _string_value(s, src) if s is not None else None
            if spec and spec.endswith((".zig", ".zon")):
                out.append(group.exact(posixpath.join(posixpath.dirname(rel), spec)))
            elif spec and spec not in ("std", "builtin", "root"):
                # A build-configured module: the build.zig module root of that name.
                out.append(
                    {r for r in group.zig_module_roots() if posixpath.basename(r) == spec + ".zig"} & group.files
                )
    return out


_RUBY_OWN_DIR = frozenset({"__dir__", "File.dirname(__FILE__)"})


def _ruby_literal(node: Any, src: bytes) -> str | None:
    """A string node's text when it has no interpolation, else None."""
    if node is None or node.type != "string" or any(c.type == "interpolation" for c in node.children):
        return None
    return _string_value(node, src)


def _ruby_own_dir_path(node: Any, src: bytes) -> str | None:
    """The path, relative to the file's own directory, an expression builds from it and literals."""

    def own_dir(part: Any) -> bool:
        return part is not None and "".join(_text(part, src).split()) in _RUBY_OWN_DIR

    if node.type == "string":  # "#{__dir__}/x"
        parts = [c for c in node.children if c.type not in ('"', "'")]
        if len(parts) != 2 or parts[0].type != "interpolation" or parts[1].type != "string_content":
            return None
        inner, tail = parts[0].named_children, _text(parts[1], src)
        return tail[1:] if len(inner) == 1 and own_dir(inner[0]) and tail.startswith("/") else None
    if node.type == "binary":  # __dir__ + "/x"
        operator = node.child_by_field_name("operator")
        tail = _ruby_literal(node.child_by_field_name("right"), src)
        if operator is None or _text(operator, src) != "+" or not own_dir(node.child_by_field_name("left")):
            return None
        return tail[1:] if tail and tail.startswith("/") else None
    if node.type != "call":
        return None
    receiver, method = node.child_by_field_name("receiver"), node.child_by_field_name("method")
    arguments = node.child_by_field_name("arguments")
    if receiver is None or method is None or arguments is None or _text(receiver, src) not in ("File", "::File"):
        return None
    given = arguments.named_children
    if _text(method, src) == "join":  # #10123: any number of literals after the own directory
        if len(given) >= 2 and own_dir(given[0]):
            rest = given[1:]
        elif len(given) >= 3 and _text(given[0], src) == "__FILE__" and _ruby_literal(given[1], src) in ("..", "../"):
            rest = given[2:]
        else:
            return None
        parts = [_ruby_literal(p, src) for p in rest]
        if not all(parts):
            return None
        joined = posixpath.normpath("/".join(p.strip("/") for p in parts if p and p.strip("/")) or ".")
        return None if joined in (".", "..") or joined.endswith("/..") else joined
    if _text(method, src) == "expand_path" and given and given[0].type == "call":  # expand_path(File.join(..))
        inner = given[0].child_by_field_name("method")
        return _ruby_own_dir_path(given[0], src) if inner is not None and _text(inner, src) == "join" else None
    if len(given) != 2:
        return None
    if _text(method, src) == "expand_path":
        part = _ruby_literal(given[0], src)
        if part and own_dir(given[1]):
            return part
        if part and part.startswith("../") and _text(given[1], src) == "__FILE__":
            return part[3:]  # the first `../` steps from the file to its directory
    return None


_RUBY_AUTOLOAD_MODULES = ("ActiveSupport::Autoload", "ActiveSupport::Dependencies::Autoload")


def _ruby_scope(node: Any, src: bytes) -> tuple[str, dict[str, str | None]] | None:
    """(qualified namespace, innermost literal of each `autoload_under` / `autoload_at` block inside it) around
    `node`; None at top level and where `self` is another object."""
    names: list[str] = []
    blocks: dict[str, str | None] = {}
    rooted = False
    while node.parent is not None:
        node = node.parent
        if node.type in ("module", "class") and not rooted:
            name = _text(node.child_by_field_name("name"), src)
            names.insert(0, name.removeprefix("::"))
            rooted = name.startswith("::")
        elif node.type == "singleton_class":
            return None
        elif node.type == "call" and node.child_by_field_name("block") is not None:
            method = _text(node.child_by_field_name("method"), src)
            if method.endswith(("_eval", "_exec")) or method == "new":
                return None
            if method in ("autoload_under", "autoload_at") and not names:
                given = node.child_by_field_name("arguments")
                value = _ruby_literal(given.named_children[0], src) if given and given.named_children else None
                blocks.setdefault(method, value)
    return ("::".join(names), blocks) if names else None


def _ruby_underscore(name: str) -> str:
    """ActiveSupport's `underscore`, without its configured acronyms."""
    name = name.replace("::", "/").replace("-", "_")
    return re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])|(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def _ruby_autoload_path(call: Any, given: Any, src: bytes, extended: set[str]) -> str | None:
    """The path a one-argument `autoload` requires under `extend ActiveSupport::Autoload`, else None."""
    receiver = call.child_by_field_name("receiver")
    scope = _ruby_scope(call, src)
    if scope is None or scope[0] not in extended or (receiver is not None and _text(receiver, src) != "self"):
        return None
    namespace, blocks = scope
    constant = given.type == "simple_symbol" and _text(given, src)[1:] or _ruby_literal(given, src)
    if not constant or not constant[0].isupper() or None in blocks.values():
        return None
    if "autoload_at" in blocks:
        return blocks["autoload_at"]
    parts = [namespace, blocks.get("autoload_under"), constant]
    return _ruby_underscore("::".join(p for p in parts if p))


def _ruby_load_path(group: Group, spec: str) -> set[str]:
    """The load path: a lib/ (or test/, spec/) directory, or the repo root."""
    return {f for f in group.suffix(spec) if _RUBY_LOAD_ROOT.fullmatch(f[: -len(spec)].rstrip("/"))}


def ruby_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    extended: set[str] = set()  # namespaces that did `extend ActiveSupport::Autoload` so far
    for n in _walk(_ts_tree("ruby", src)):
        if n.type != "call":
            continue
        method, arguments = n.child_by_field_name("method"), n.child_by_field_name("arguments")
        if method is None or arguments is None:
            continue
        fn = _text(method, src)
        receiver = n.child_by_field_name("receiver")
        if fn == "extend" and receiver is None:
            scope = _ruby_scope(n, src)
            modules = {_text(a, src).removeprefix("::") for a in arguments.named_children}
            if scope and (
                modules.intersection(_RUBY_AUTOLOAD_MODULES)
                or ("Autoload" in modules and scope[0].split("::")[0] == "ActiveSupport")
            ):
                extended.add(scope[0])
            continue
        if fn == "autoload" and len(arguments.named_children) == 1:
            path = _ruby_autoload_path(n, arguments.named_children[0], src, extended)
            if path and not path.startswith("/"):
                out.append(_ruby_load_path(group, path if path.endswith(".rb") else path + ".rb"))
            continue
        if fn == "autoload":  # Module#autoload(const, path): any receiver
            index = 1
        elif fn in ("require", "require_relative", "load"):
            if receiver is not None and _text(receiver, src) not in ("Kernel", "::Kernel"):
                continue
            index = 0
        else:
            continue
        given = arguments.named_children
        if len(given) <= index:
            continue
        own = _ruby_own_dir_path(given[index], src)
        spec = own if own is not None else _ruby_literal(given[index], src)
        if not spec or spec.startswith("/"):
            continue
        if not spec.endswith(".rb"):
            if fn == "load":  # `load` appends no extension
                continue
            spec += ".rb"
        if own is not None or fn == "require_relative":
            out.append(group.exact(posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))))
        else:
            out.append(_ruby_load_path(group, spec))
    return out


# ----- rust (#4544): `mod`, `#[path]`, `use` and `extern crate`, by the module tree + Cargo.toml
_CARGO_SECTION = re.compile(r"^\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*$")
_CARGO_STR = re.compile(r'^\s*([A-Za-z0-9_\-]+)\s*=\s*"([^"]*)"')
_CARGO_DEP_PATH = re.compile(r'^\s*([A-Za-z0-9_\-]+)\s*=\s*\{[^}]*\bpath\s*=\s*"([^"]*)"')
_CARGO_DEP_WS = re.compile(r"^\s*([A-Za-z0-9_\-]+)(?:\.workspace\s*=\s*true|\s*=\s*\{[^}]*\bworkspace\s*=\s*true)")
_RUST_ROOT_DIRS = ("tests", "examples", "benches")


def _cargo(group: Group, d: str) -> dict[str, Any] | None:
    """The Cargo.toml in group directory `d` (from disk: a scan does not record it), or None:
    {package, edition, lib, deps: {name: dir}, ws_deps: {name: dir}, ws_inherit: {names}}."""
    cache = group._cache.setdefault("cargo", {})
    if d in cache:
        return cache[d]
    out: dict[str, Any] | None = None
    path = (group.root / d / "Cargo.toml") if group.root is not None else None
    if path is not None and path.is_file():
        out = {
            "package": None,
            "edition": False,
            "lib": "src/lib.rs",
            "deps": {},
            "ws_deps": {},
            "inherit": set(),
            "bins": [],
        }
        section = ""
        try:
            text = read_source(path).text
        except OSError:
            text = ""
        for line in text.splitlines():
            m = _CARGO_SECTION.match(line)
            if m:
                section = m.group(1).strip()
                continue
            kv = _CARGO_STR.match(line)
            if section == "package" and kv and kv.group(1) == "name":
                out["package"] = kv.group(2)
            if section == "package" and line.strip().startswith("edition"):
                out["edition"] = True
            if section == "bin" and kv and kv.group(1) == "path":
                out["bins"].append(posixpath.normpath(posixpath.join(d, kv.group(2))))
            if section == "lib" and kv and kv.group(1) in ("name", "path"):
                out["lib_" + kv.group(1)] = kv.group(2)
            dep = _CARGO_DEP_PATH.match(line)
            if dep and section.endswith("dependencies"):
                rel = posixpath.normpath(posixpath.join(d, dep.group(2)))
                (out["ws_deps"] if section == "workspace.dependencies" else out["deps"])[
                    dep.group(1).replace("-", "_")
                ] = rel
            ws = _CARGO_DEP_WS.match(line)
            if ws and section.endswith("dependencies") and section != "workspace.dependencies":
                out["inherit"].add(ws.group(1).replace("-", "_"))
        out["lib"] = out.get("lib_path", out["lib"])
        out["name"] = (out.get("lib_name") or out["package"] or "").replace("-", "_")
    cache[d] = out
    return out


def _rust_package(group: Group, d: str) -> str | None:
    """The directory of the nearest Cargo.toml with a [package] at or above `d`."""
    while True:
        c = _cargo(group, d)
        if c is not None and c["package"] is not None:
            return d
        if not d:
            return None
        d = posixpath.dirname(d)


def _rust_crate(rel: str, group: Group) -> tuple[str, str | None]:
    """(crate directory, crate root file) of file `rel`, by Cargo's target layout."""
    d = posixpath.dirname(rel)
    pkg = _rust_package(group, d)
    if pkg is None:
        cur = d
        while True:
            for name in ("lib.rs", "main.rs"):
                if posixpath.join(cur, name) in group.files:
                    return cur, posixpath.join(cur, name)
            if not cur:
                return d, None
            cur = posixpath.dirname(cur)
    parts = (rel[len(pkg) + 1 :] if pkg else rel).split("/")
    join = lambda *p: posixpath.normpath(posixpath.join(pkg, *p))  # noqa: E731
    if parts[0] == "src" and len(parts) >= 3 and parts[1] == "bin":
        if len(parts) == 3:
            return d, rel
        return join("src", "bin", parts[2]), (group.exact(join("src", "bin", parts[2], "main.rs")) or {None}).pop()
    if parts[0] in _RUST_ROOT_DIRS and len(parts) >= 2:
        if len(parts) == 2:
            return d, rel
        if join(parts[0], parts[1], "main.rs") in group.files:
            return join(parts[0], parts[1]), join(parts[0], parts[1], "main.rs")
        return join(parts[0]), None
    lib = join(_cargo(group, pkg)["lib"])
    bins = _cargo(group, pkg)["bins"]
    for root in (lib, join("src", "main.rs"), join("build.rs"), *bins):
        if root == rel:
            return d, rel
    for root in (lib, join("src", "main.rs"), *bins):
        rd = posixpath.dirname(root)
        if root in group.files and (not rd or rel.startswith(rd + "/")):
            return rd, root
    return (join("src") if rel.startswith(join("src") + "/") else d), None


def _rust_module_of(rel: str, crate_dir: str, root: str | None) -> list[str]:
    if rel == root:
        return []
    mods = [p for p in posixpath.splitext(rel[len(crate_dir) + 1 :] if crate_dir else rel)[0].split("/") if p]
    return mods[:-1] if mods and mods[-1] == "mod" else mods


def _rust_mod_file(group: Group, crate_dir: str, root: str | None, mods: list[str]) -> str | None:
    if not mods:
        return root
    stem = posixpath.join(crate_dir, *mods)
    return next(iter(group.exact(stem + ".rs") or group.exact(stem + "/mod.rs")), None)


def _rust_extern(group: Group, name: str, rel: str) -> tuple[str, str] | None:
    """(crate dir, lib root) of the scanned crate `name` the file's package can use."""
    pkg = _rust_package(group, posixpath.dirname(rel))
    target = None
    if pkg is not None:
        c = _cargo(group, pkg)
        target = c["deps"].get(name)
        if target is None and name in c["inherit"]:
            w = pkg
            while True:
                wc = _cargo(group, w)
                if wc is not None and name in wc["ws_deps"]:
                    target = wc["ws_deps"][name]
                    break
                if not w:
                    break
                w = posixpath.dirname(w)
        if target is None and c["name"] == name:
            target = pkg
    if target is None:
        names = group._cache.get("rust_libs")
        if names is None:
            names = {}
            for f in sorted(group.files):
                if f.endswith(".rs"):
                    p = _rust_package(group, posixpath.dirname(f))
                    if p is not None:
                        names.setdefault(_cargo(group, p)["name"], p)
            group._cache["rust_libs"] = names
        target = names.get(name)
    c = _cargo(group, target) if target is not None else None
    if c is None or c["package"] is None:
        return None
    lib = posixpath.normpath(posixpath.join(target, c["lib"]))
    return (posixpath.dirname(lib), lib) if lib in group.files else None


def _rust_use_paths(node: Any, src: bytes) -> list[list[str]]:
    """The full paths a use tree names (`a::{b, c::{self, *}}` -> a::b, a::c, a::c::*)."""
    t = node.type
    if t in ("identifier", "crate", "self", "super", "metavariable"):
        return [[_text(node, src)]]
    if t == "scoped_identifier":
        kids = [c for c in node.children if c.type != "::"]
        prefix = _rust_use_paths(kids[0], src)[0] if len(kids) == 2 else [""]
        return [prefix + [_text(kids[-1], src)]]
    if t == "use_as_clause":
        return _rust_use_paths(node.children[0], src)
    if t == "use_wildcard":
        kids = [c for c in node.children if c.type not in ("::", "*")]
        return [(_rust_use_paths(kids[0], src)[0] if kids else []) + ["*"]]
    if t == "use_list":
        return [p for c in node.named_children if c.type != "comment" for p in _rust_use_paths(c, src)]
    if t == "scoped_use_list":
        kids = [c for c in node.children if c.type != "::"]
        prefix = _rust_use_paths(kids[0], src)[0] if len(kids) == 2 else []
        return [prefix if item == ["self"] else prefix + item for item in _rust_use_paths(kids[-1], src)]
    return []


def _rust_items(rel: str, group: Group, src: bytes | None = None) -> dict[str, Any]:
    """Per file, parsed once: `uses` [(inline module path, path)], `mods` [(inline, name, #[path])],
    `externs` [names]. `src` is the file's text; another file (a re-export hop) is read from disk."""
    cache = group._cache.setdefault("rust_items", {})
    if rel in cache:
        return cache[rel]
    out: dict[str, Any] = {"uses": [], "mods": [], "externs": []}
    cache[rel] = out
    if src is None:
        try:
            src = (group.root / rel).read_bytes() if group.root is not None else b""
        except OSError:
            return out
    stack: list[tuple[Any, list[str]]] = [(_ts_tree("rust", src), [])]
    while stack:
        node, inline = stack.pop()
        for c in node.children:
            # #10791: grammar 1.28 holds an item's attributes in its own `attributes` child.
            attr_path = None
            for deco in (x for y in c.children if y.type == "attributes" for x in y.named_children):
                a = next((x for x in deco.named_children if x.type == "attribute"), None)
                if a is not None and a.children and _text(a.children[0], src) == "path":
                    lit = next((x for x in a.children if x.type == "string_literal"), None)
                    attr_path = _string_value(lit, src) if lit is not None else None
            if c.type == "mod_item":
                ident = next((x for x in c.children if x.type == "identifier"), None)
                body = next((x for x in c.children if x.type == "declaration_list"), None)
                if body is not None and ident is not None:
                    stack.append((body, inline + [_text(ident, src)]))
                elif ident is not None:
                    out["mods"].append((inline, _text(ident, src), attr_path))
            elif c.type == "use_declaration":
                arg = [x for x in c.named_children if x.type not in ("visibility_modifier", "attributes")]
                for p in _rust_use_paths(arg[0], src) if arg else []:
                    out["uses"].append((inline, p))
            elif c.type == "extern_crate_declaration":
                ident = next((x for x in c.children if x.type == "identifier"), None)
                if ident is not None:
                    out["externs"].append(_text(ident, src))
            elif c.type not in ("line_comment", "block_comment"):
                stack.append((c, inline))
    return out


def _rust_resolve(group: Group, rel: str, cur: list[str], path: list[str], hops: int = 0) -> set[str]:
    """The files a `use` path in module `cur` of file `rel` can mean: the deepest module of it
    that is a file, plus -- for an item below that module -- what the module's own `use`s of
    that name and globs resolve to (re-exports), two hops deep."""
    if not path:
        return set()
    if path[-1] == "*":
        path = path[:-1]
    if not path:
        return set()
    crate_dir, root = _rust_crate(rel, group)
    pkg = _rust_package(group, posixpath.dirname(rel))
    old = pkg is not None and not _cargo(group, pkg)["edition"]
    head = path[0]
    if head == "crate":
        base, rest = [], path[1:]
    elif head == "self":
        base, rest = cur, path[1:]
    elif head == "super":
        n = 0
        while n < len(path) and path[n] == "super":
            n += 1
        if n > len(cur):
            return set()
        base, rest = cur[: len(cur) - n], path[n:]
    elif head != "" and _rust_mod_file(group, crate_dir, root, cur + [head]) is not None:
        base, rest = cur, path
    else:
        names = path[1:] if head == "" else path
        ext = _rust_extern(group, names[0], rel) if names else None
        if ext is not None:
            crate_dir, root = ext
            base, rest = [], names[1:]
        elif old:
            base, rest = [], names
        else:
            return set()
    full = base + rest
    for k in range(len(full), -1, -1):
        hit = _rust_mod_file(group, crate_dir, root, full[:k])
        if hit is not None:
            break
    else:
        return set()
    out = {hit}
    if k < len(full) and hops < 2:
        name = full[k]
        hit_crate, hit_root = _rust_crate(hit, group)
        mod = _rust_module_of(hit, hit_crate, hit_root)
        for inline, p in _rust_items(hit, group)["uses"]:
            if not inline and p and p[-1] in (name, "*"):
                out |= _rust_resolve(group, hit, mod, p, hops + 1)
    return out


def rust_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    d, name = posixpath.split(rel)
    # A mod.rs and a crate root (lib/main/build.rs, tests/, examples/, benches/, src/bin/) own their directory.
    crate_root = posixpath.basename(d) in ("tests", "examples", "benches") or d == "src/bin" or d.endswith("/src/bin")
    owns = name in ("mod.rs", "lib.rs", "main.rs", "build.rs") or crate_root
    owner = d if owns else posixpath.join(d, posixpath.splitext(name)[0])
    items = _rust_items(rel, group, src)
    crate_dir, root = _rust_crate(rel, group)
    module = _rust_module_of(rel, crate_dir, root)
    for inline, m, attr_path in items["mods"]:
        if attr_path is not None:  # #4544: `#[path]` is relative to the declaring file's directory
            out.append(group.exact(posixpath.join(d, attr_path)) if not inline else set())
        else:
            out.append(group.exact(posixpath.join(owner, m + ".rs")) | group.exact(posixpath.join(owner, m, "mod.rs")))
    # #4544: a path naming this file itself (`mod tests { use super::*; }`) is no edge.
    for inline, p in items["uses"]:
        out.append(_rust_resolve(group, rel, module + inline, p) - {rel})
    for crate in items["externs"]:
        ext = _rust_extern(group, crate, rel)
        out.append({ext[1]} - {rel} if ext is not None else set())
    return out


def _perl_module(group: Group, module: str) -> set[str]:
    """The files perl's @INC search can mean by `module` (`A/B.pm`)."""
    hits = group.suffix(module)
    # the path below the nearest include root; "" for a file under none, whose layout says nothing
    below = {
        h: re.split(r"(?:^|/)(?:lib|perl5)/", h)[-1] if re.search(r"(?:^|/)(?:lib|perl5)/", h) else "" for h in hits
    }
    exact = {h for h in hits if below[h] == module}
    if exact:
        return exact
    return hits if "/" in module else {h for h in hits if "/" not in below[h]}


def _perl_bases(node: Any, src: bytes) -> list[str]:
    """#10715: the modules a `use parent` / `use base` statement lists (none under `-norequire`)."""
    words: list[str] = []
    for n in _walk(node):
        if n.type in ("quoted_word_list", "string_literal", "interpolated_string_literal"):
            text = _text(n, src)
            words += text[2:].strip()[1:-1].split() if text.startswith("qw") else [text[1:-1]]
    if b"-norequire" in src[node.start_byte : node.end_byte]:
        return []
    return [w for w in words if re.fullmatch(r"[A-Za-z_]\w*(?:::\w+)*", w)]


def perl_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    for n in _walk(_ts_tree("perl", src)):
        if n.type == "use_statement":
            pkg = next((c for c in n.children if c.type == "package"), None)
            name = _text(pkg, src) if pkg is not None else ""
            if name[:1].isupper():  # lower-case names are pragmas (strict, warnings, lib)
                out.append(_perl_module(group, name.replace("::", "/") + ".pm"))
            elif name in ("parent", "base"):
                out += [_perl_module(group, base.replace("::", "/") + ".pm") for base in _perl_bases(n, src)]
        elif n.type == "require_expression":
            bare = next((c for c in n.children if c.type == "bareword"), None)
            lit = next((c for c in n.children if c.type == "string_literal"), None)
            if bare is not None:
                out.append(_perl_module(group, _text(bare, src).replace("::", "/") + ".pm"))
            elif lit is not None and (spec := _string_value(lit, src)):
                out.append(group.suffix(spec))
    return out


# ----------------------------------------------------------------------------- package-scoped JVM languages


# Scala 3 top-level definitions: outside an object, only a Scala 3 file declares these.
_SCALA3_TOP_LEVEL = frozenset(
    {"function_definition", "val_definition", "var_definition", "given_definition", "extension_definition"}
)


def _package_segments(clause: Any, src: bytes) -> list[str]:
    ident = next((x for x in clause.children if x.type in ("identifier", "package_identifier")), None)
    if ident is None:
        return []
    # a backquoted segment (`io.circe.`export``) is the plain name
    return [p.strip("`") for p in re.split(r"[.\s]+", _text(ident, src)) if p.strip("`")]


def _index_members(
    children: Any,
    outer: list[str],
    f: str,
    src: bytes,
    by_name: dict[tuple[str, str], set[str]],
    by_pkg: dict[str, set[str]],
    pkg_object: dict[str, set[str]],
) -> None:
    """Index one package scope's top-level declarations. A flat `package a.b` clause extends
    the package for what follows it; a Scala packaging BLOCK `package p { ... }` is package
    `<outer>.p` for its body only (circe's tests/examples/package.scala declares `Foo` and `Wub`
    in one after its `package object examples`, #3799). The package's own file (import contract
    C7) is its `package object`, or a Scala 3 `package.scala` holding top-level definitions."""
    pkg_parts = list(outer)
    names: list[tuple[str, str]] = []  # (package, name)
    top_level_defs: set[str] = set()
    blocks: list[tuple[Any, list[str]]] = []  # (body, its package), indexed after this scope
    for c in children:
        t = c.type
        if t in ("package_header", "package_clause"):
            body = next((x for x in c.children if x.type == "template_body"), None)
            if body is not None:
                blocks.append((body, [*pkg_parts, *_package_segments(c, src)]))
            else:
                pkg_parts += _package_segments(c, src)
        elif t == "package_object":
            n = c.child_by_field_name("name")
            if n is not None:
                by_pkg[".".join([*pkg_parts, _text(n, src)])].add(f)
                pkg_object[".".join([*pkg_parts, _text(n, src)])].add(f)
                names.append((".".join(pkg_parts), _text(n, src)))
        else:
            n = c.child_by_field_name("name")
            if n is None:
                n = next(
                    (x for x in c.children if x.type in ("type_identifier", "simple_identifier", "identifier")),
                    None,
                )
            if n is None and t == "property_declaration":
                vd = next((x for x in c.children if x.type == "variable_declaration"), None)
                n = next((x for x in vd.children if x.type == "simple_identifier"), None) if vd else None
            # An import is not a declaration, though scala's node is `import_declaration`:
            # indexing it made every file importing `cats.x` "declare" `cats` (#3641).
            if (
                n is not None
                and t != "import_declaration"
                and t.endswith(("declaration", "definition", "type_alias", "object"))
            ):
                names.append((".".join(pkg_parts), _text(n, src)))
                if t in _SCALA3_TOP_LEVEL:
                    top_level_defs.add(".".join(pkg_parts))
    by_pkg[".".join(pkg_parts)].add(f)  # first: the file's own package is its import context
    for pkg, name in names:
        by_name[(pkg, name)].add(f)
    if f.rsplit("/", 1)[-1] == "package.scala":
        for pkg in top_level_defs:
            pkg_object[pkg].add(f)
    for body, pkg_of_block in blocks:
        _index_members(body.children, pkg_of_block, f, src, by_name, by_pkg, pkg_object)


def _jvm_java_finder(group: Group) -> Callable[[list[str]], set[str]]:
    def java_file(parts: list[str]) -> set[str]:
        for cut in range(0, min(3, len(parts))):
            head = parts[: len(parts) - cut]
            hit = group.suffix("/".join(head) + ".java") if head else set()
            if hit:
                return hit
        return set()

    return java_file


def _jvm_decl_index(group: Group, lang: str, exts: tuple[str, ...]) -> dict[str, Any]:
    """Kotlin / Scala: a declaration's file is found by PACKAGE and NAME, not by
    path -- neither language ties the directory or the file name to what it
    declares. Every file of the language is parsed once: its package, and the
    names it declares at top level (classes, objects, traits, functions,
    properties, type aliases; a Scala `package object p` adds package `pkg.p`)."""
    key = "decl:" + lang
    if key in group._cache:
        return group._cache[key]
    by_name: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    by_pkg: dict[str, set[str]] = collections.defaultdict(set)
    pkg_object: dict[str, set[str]] = collections.defaultdict(set)  # package -> its `package object` file
    for f in group.files:
        if not f.endswith(exts) or group.root is None:
            continue
        try:
            src = (group.root / f).read_bytes()
        except OSError:
            continue
        _index_members(_ts_tree(lang, src).children, [], f, src, by_name, by_pkg, pkg_object)

    group._cache[key] = {"name": by_name, "pkg": by_pkg, "pkg_object": pkg_object, "java": _jvm_java_finder(group)}
    return group._cache[key]


def _jvm_resolve(index: dict[str, Any], parts: list[str], wildcard: bool, context: str) -> set[str]:
    """`a.b.C` -> the files declaring C in package a.b; a member or nested import
    (`a.b.C.member`, `a.b.C.Inner`) -> C's file; `a.b.*` / `a.b._` -> package
    a.b's OWN file, its `package object`, and nothing when it has none (import
    contract C7, #3641: a whole-package wildcard is no edge to every file of the
    package); for an object (`a.b.C._`), C's file. A name not found absolutely is retried under
    each enclosing package of the importing file (Scala's relative imports)."""
    prefixes = [""]
    ctx = context.split(".") if context else []
    prefixes += [".".join(ctx[:i]) for i in range(len(ctx), 0, -1)]
    for prefix in prefixes:
        full = ([*prefix.split(".")] if prefix else []) + parts
        if wildcard:
            if ".".join(full) in index["pkg"]:
                return set(index["pkg_object"].get(".".join(full), ()))
            hit: set[str] = set()
            if len(full) > 1:
                hit = set(index["name"].get((".".join(full[:-1]), full[-1]), ()))
            # A NESTED object's members (`io.circe.DecodingFailure.Reason._`) are its
            # top-level owner's file, as a named member import's are (#3799).
            for cut in (1, 2):
                head = full[: len(full) - cut]
                if hit or len(head) < 2 or not head[-1][:1].isupper():
                    break
                hit = set(index["name"].get((".".join(head[:-1]), head[-1]), ()))
            if hit:
                return hit
            continue
        # A member or nested import drops trailing names to reach the declaring object:
        # `a.b.C.member` / `a.b.C.Inner.member` -> C, `a.b.pkgobj.Member` -> the package
        # object. Never into the enclosing-package prefix (`munit.FunSuite` retried under
        # io.circe must not become `io.circe`), and two names only down to a type (`C`), not
        # to a lowercase package (`io.circe.optics.JsonPath` is not in object io.circe) (#3641).
        for cut in range(0, min(3, len(parts))):
            head = full[: len(full) - cut]
            if cut == 2 and not head[-1][:1].isupper():
                break
            hit = index["name"].get((".".join(head[:-1]), head[-1]))
            if hit:
                return set(hit)
    # A JVM language also imports Java classes, by Java's rule (a/b/C.java).
    java = index["java"](parts)
    return java


def _jvm_package_of(index: dict[str, Any], rel: str) -> str:
    return next((p for p, fs in index["pkg"].items() if rel in fs), "")


def kotlin_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    index = _jvm_decl_index(group, "kotlin", (".kt", ".kts"))
    out = []
    for n in _walk(_ts_tree("kotlin", src)):
        if n.type != "import_header":
            continue
        ident = next((c for c in n.children if c.type == "identifier"), None)
        if ident is None:
            continue
        parts = [_text(s, src) for s in ident.children if s.type == "simple_identifier"]
        wildcard = any(c.type == "wildcard_import" for c in n.children)
        out.append(_jvm_resolve(index, parts, wildcard, ""))
    return out


def scala_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    index = _jvm_decl_index(group, "scala", (".scala", ".sc"))
    context = _jvm_package_of(index, rel)
    out = []
    for n in _walk(_ts_tree("scala", src)):
        if n.type != "import_declaration":
            continue
        # a backquoted segment (`io.circe.`export`.Exported`) is the plain name (#3799)
        path = [_text(c, src).strip("`") for c in n.children if c.type == "identifier"]
        selectors = next((c for c in n.children if c.type == "namespace_selectors"), None)
        if any(c.type == "namespace_wildcard" for c in n.children):
            out.append(_jvm_resolve(index, path, True, context))
        elif selectors is not None:
            for s in selectors.children:
                if s.type == "identifier":
                    out.append(_jvm_resolve(index, [*path, _text(s, src).strip("`")], False, context))
                elif s.type == "arrow_renamed_identifier":
                    first = next((x for x in s.children if x.type == "identifier"), None)
                    if first is not None:
                        out.append(_jvm_resolve(index, [*path, _text(first, src).strip("`")], False, context))
                elif s.type in ("namespace_wildcard", "wildcard"):
                    out.append(_jvm_resolve(index, path, True, context))
        elif path:
            out.append(_jvm_resolve(index, path, False, context))
    # `import AutoDerivedSuite._` beside `object AutoDerivedSuite` names the importer's own
    # declaration. When a build variant declares it too (scala-0/ and scala-2/ copies), the
    # importer's own variant is meant (import contract C8): no edge, never the other copy (#3799).
    return [set() if rel in hit else hit for hit in out]


# ----------------------------------------------------------------------------- dart, haskell, shell, solidity


def dart_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    """`package:p/x.dart` -> <p's pubspec directory>/lib/x.dart for a package in
    this repo (a pubspec.yaml whose `name:` is p), else external; `dart:` is the
    SDK; anything else is relative to the file. import, export, part, part of."""
    if "pubspec" not in group._cache:
        pkgs = {}
        for spec in sorted(group.root.rglob("pubspec.yaml")) if group.root is not None else []:
            try:
                text = read_source(spec).text
            except OSError:
                continue
            m = re.search(r"^name:\s*([\w.]+)", text, re.M)
            if m:
                base = spec.parent.relative_to(group.root).as_posix()
                pkgs[m.group(1)] = "" if base == "." else base
        group._cache["pubspec"] = pkgs
    pkgs = group._cache["pubspec"]
    out = []
    for n in _walk(_ts_tree("dart", src)):
        if n.type != "uri":
            continue
        spec = _string_value(n, src)
        if not spec or spec.startswith("dart:"):
            continue
        if spec.startswith("package:"):
            name, _, rest = spec[len("package:") :].partition("/")
            if name in pkgs:
                out.append(group.exact(posixpath.join(pkgs[name], "lib", rest)))
            continue
        out.append(group.exact(posixpath.join(posixpath.dirname(rel), spec)))
    return out


def haskell_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    """`import A.B.C` -> a file ending in A/B/C.hs (.lhs, .hsc) under any source
    directory (cabal's hs-source-dirs; the suffix accepts any)."""
    out = []
    for n in _walk(_ts_tree("haskell", src)):
        if n.type != "import":
            continue
        mod = next((c for c in n.children if c.type == "module"), None)
        if mod is not None:
            tail = _text(mod, src).replace(".", "/")
            out.append(set().union(*(group.suffix(tail + e) for e in (".hs", ".lhs", ".hsc"))))
    return out


_SHELL_EXPANSIONS = ("simple_expansion", "expansion", "command_substitution")
_SHELL_SELF_NAMES = ("$0", "${0}", "$BASH_SOURCE", "${BASH_SOURCE}", "${BASH_SOURCE[0]}")


def _shell_is_script_dir(node: Any, src: bytes) -> bool:
    """`$(dirname "$0")` or `${0%/*}` (also of BASH_SOURCE): the script's own directory."""
    text = _text(node, src)
    if node.type == "expansion":
        return text in {n[:-1] + "%/*}" for n in _SHELL_SELF_NAMES if n.endswith("}")}
    if node.type != "command_substitution":
        return False
    words = text.strip("`").removeprefix("$(").removesuffix(")").split()
    if words[1:2] == ["--"]:
        del words[1]
    return len(words) == 2 and words[0] == "dirname" and words[1].strip("\"'") in _SHELL_SELF_NAMES


def shell_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    """`source p` / `. p`: a literal path relative to the file's directory, else
    any file ending in it. A path behind a variable (`"$DIR/lib/x.sh"`) keeps its
    literal tail and matches by suffix -- the variable is configuration. Text inside
    an expansion is not part of the path. A path that starts with the script's own
    directory (`$(dirname "$0")/x.sh`, `${0%/*}/x.sh`) is exactly that file."""
    out = []
    for n in _walk(_ts_tree("bash", src)):
        if n.type != "command":
            continue
        name = next((c for c in n.children if c.type == "command_name"), None)
        if name is None or _text(name, src) not in ("source", "."):
            continue
        arg = next((c for c in n.children if c.type != "command_name"), None)
        if arg is None:
            continue
        expansions = [x for x in _walk(arg) if x.type in _SHELL_EXPANSIONS]
        if expansions:
            literals = [
                x
                for x in _walk(arg)
                if x.type in ("string_content", "word")
                and x is not arg
                and not any(e.start_byte <= x.start_byte < e.end_byte for e in expansions)
            ]
            literal = "".join(_text(x, src) for x in literals)
            first = expansions[0]
            if _shell_is_script_dir(first, src) and not src[arg.start_byte : first.start_byte].strip(b"\"'"):
                if all(e.end_byte <= first.end_byte for e in expansions):  # no second variable in the path
                    if literal.startswith("/"):
                        out.append(group.exact(posixpath.join(posixpath.dirname(rel), literal.lstrip("/"))))
                    continue
            tail = literal.strip("/").lstrip("./")
            if "/" in literal and tail:
                out.append(group.suffix(tail))
            continue
        spec = _string_value(arg, src) or _text(arg, src)
        if not spec or spec.startswith("-"):
            continue
        local = group.exact(posixpath.join(posixpath.dirname(rel), spec))
        out.append(local or group.suffix(spec.lstrip("./")))
    return out


def solidity_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    """`import "./x.sol"` relative to the file; `"@scope/pkg/x.sol"` through a
    package.json in this repo named @scope/pkg (npm remapping), else from the
    project root; otherwise a dependency."""
    if "npm" not in group._cache:
        names = {}
        for pj in sorted(group.root.rglob("package.json")) if group.root is not None else []:
            if "node_modules" in pj.parts:
                continue
            try:
                name = json.loads(read_source(pj).text).get("name")
            except (OSError, ValueError, AttributeError):
                continue
            if isinstance(name, str):
                base = pj.parent.relative_to(group.root).as_posix()
                names[name] = "" if base == "." else base
        group._cache["npm"] = sorted(names.items(), key=lambda kv: -len(kv[0]))
    out = []
    for n in _walk(_ts_tree("solidity", src)):
        if n.type != "import_directive":
            continue
        lit = next((c for c in n.children if c.type == "string"), None)
        spec = _string_value(lit, src) if lit is not None else None
        if not spec:
            continue
        if spec.startswith(("./", "../")):
            out.append(group.exact(posixpath.join(posixpath.dirname(rel), spec)))
            continue
        pkg = next(((nm, d) for nm, d in group._cache["npm"] if spec.startswith(nm + "/")), None)
        if pkg is not None:
            out.append(group.exact(posixpath.join(pkg[1], spec[len(pkg[0]) + 1 :])))
        else:
            out.append(group.exact(spec))
    return out


_CS_TYPES = frozenset(
    {
        "class_declaration",
        "struct_declaration",
        "interface_declaration",
        "enum_declaration",
        "record_declaration",
        "record_struct_declaration",
        "delegate_declaration",
    }
)


def _cs_strip_generics(text: str) -> str:
    if "<" not in text:
        return text
    out: list[str] = []
    depth = 0
    for ch in text:
        if ch == "<":
            depth += 1
        elif ch == ">" and depth > 0:
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def _cs_name(node: Any, src: bytes) -> list[str]:
    if node is None:
        return []
    txt = _cs_strip_generics(_text(node, src)).replace(" ", "")
    if "::" in txt:
        txt = txt.split("::", 1)[1]
    return [p.lstrip("@") for p in txt.split(".") if p]


def _cs_scan_children(
    children: Iterable[Any], src: bytes, nss: list[list[str]], on_type: Any, on_ns: Any, on_using: Any
) -> list[list[str]]:
    """Walk one compilation unit or namespace body's declarations across active namespaces `nss`.
    A file-scoped `namespace N;` replaces the active namespace within its preprocessor branch
    (`xunit`'s `MessagePartials/*.cs` declare `#if XUNIT_RUNNER_COMMON namespace Xunit.Runner.Common;
    #else namespace Xunit.v3; #endif`), and a `namespace N { ... }` block that tree-sitter wrapped
    in an `ERROR` node (when `#if`/`#else` splits a member header before a shared `{` body, as in
    `Newtonsoft.Json`'s `TestFixtureBase.cs`) still indexes its inner declarations."""
    for c in children:
        t = c.type
        if t == "namespace_declaration":
            parts = _cs_name(c.child_by_field_name("name"), src)
            inners: list[list[str]] = []
            for cur in nss:
                inner = [*cur, *parts]
                on_ns(inner)
                if inner not in inners:
                    inners.append(inner)
            body = c.child_by_field_name("body")
            if body is not None:
                _cs_scan_children(body.children, src, inners, on_type, on_ns, on_using)
        elif t == "ERROR":
            kids = c.children
            if (
                len(kids) >= 3
                and kids[0].type == "namespace"
                and kids[1].type in ("qualified_name", "identifier")
                and kids[2].type == "{"
            ):
                parts = _cs_name(kids[1], src)
                inners = []
                for cur in nss:
                    inner = [*cur, *parts]
                    on_ns(inner)
                    if inner not in inners:
                        inners.append(inner)
                _cs_scan_children(kids[3:], src, inners, on_type, on_ns, on_using)
        elif t == "file_scoped_namespace_declaration":
            parts = _cs_name(c.child_by_field_name("name"), src)
            on_ns(parts)
            nss = [parts]
        elif t in _CS_TYPES:
            name = c.child_by_field_name("name")
            if name is not None:
                nm = _text(name, src).lstrip("@")
                for cur in nss:
                    on_type(cur, nm)
        elif t == "using_directive":
            for cur in nss:
                on_using(c, cur)
        elif t == "preproc_if":
            entry = [list(x) for x in nss]
            branches: list[list[list[str]]] = []
            has_else = False
            if_kids = [gc for gc in c.children if gc.type not in ("preproc_elif", "preproc_else")]
            cur_branch = _cs_scan_children(if_kids, src, [list(x) for x in entry], on_type, on_ns, on_using)
            for gc in c.children:
                if gc.type in ("preproc_elif", "preproc_else"):
                    branches.append(cur_branch)
                    if gc.type == "preproc_else":
                        has_else = True
                    cur_branch = _cs_scan_children(gc.children, src, [list(x) for x in entry], on_type, on_ns, on_using)
            branches.append(cur_branch)
            merged: list[list[str]] = []
            for b in branches:
                for x in b:
                    if x not in merged:
                        merged.append(x)
            if not has_else:
                non_empty = [x for x in merged if x]
                if non_empty and entry == [[]]:
                    merged = non_empty
                else:
                    for x in entry:
                        if x not in merged:
                            merged.append(x)
            nss = merged or [[]]
        elif t.startswith("preproc_"):
            nss = _cs_scan_children(c.children, src, nss, on_type, on_ns, on_using)
    return nss


def _cs_scan(node: Any, src: bytes, ns: list[str], on_type: Any, on_ns: Any, on_using: Any) -> list[str]:
    res = _cs_scan_children(node.children, src, [ns], on_type, on_ns, on_using)
    return res[0] if res else ns


def _cs_index(group: Group) -> dict[str, Any]:
    """Every .cs file's declared namespaces and top-level types, parsed once."""
    if "cs" in group._cache:
        return group._cache["cs"]
    by_ns: dict[str, set[str]] = collections.defaultdict(set)
    by_type: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for f in sorted(group.files):
        if not f.endswith(".cs") or group.root is None:
            continue
        try:
            src = (group.root / f).read_bytes()
        except OSError:
            continue

        def on_ns(parts: list[str], f: str = f) -> None:
            by_ns[".".join(parts)].add(f)

        def on_type(ns: list[str], name: str, f: str = f) -> None:
            by_type[(".".join(ns), name)].add(f)

        _cs_scan(_ts_tree("csharp", src), src, [], on_type, on_ns, lambda *_: None)
    group._cache["cs"] = {"ns": by_ns, "type": by_type}
    return group._cache["cs"]


def _cs_resolve(
    index: dict[str, Any], parts: list[str], enclosing: list[str], static: bool, global_qual: bool = False
) -> set[str]:
    """`parts` as a namespace (unless `static`; import contract C7, so no file), else as `ns.Type`
    (a nested type falls back to its owner), tried under each enclosing namespace, innermost first."""
    cuts = [0] if global_qual else list(range(len(enclosing), -1, -1))
    for cut in cuts:
        full = [*enclosing[:cut], *parts]
        if not static and index["ns"].get(".".join(full)):
            return set()  # import contract C7: a whole-namespace import is no edge (C# has no namespace file)
        for drop in (0, 1, 2):
            head = full[: len(full) - drop]
            if len(head) >= 2 or (len(head) == 1 and head[0]):
                hit = index["type"].get((".".join(head[:-1]), head[-1]))
                if hit:
                    return set(hit)
    return set()


def csharp_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    index = _cs_index(group)
    found: list[tuple[Any, list[str]]] = []
    _cs_scan(_ts_tree("csharp", src), src, [], lambda *_: None, lambda *_: None, lambda c, ns: found.append((c, ns)))
    out = []
    for c, ns in found:
        static = any(x.type == "static" for x in c.children)
        # `using X = A.B;` names its target after the `=`; the alias is the `name` field.
        alias = c.child_by_field_name("name")
        target = next(
            (x for x in c.children if x.type in ("qualified_name", "identifier", "generic_name") and x != alias),
            None,
        )
        if target is None:
            continue
        raw_target = _text(target, src).replace(" ", "")
        global_qual = raw_target.startswith("global::")
        out.append(_cs_resolve(index, _cs_name(target, src), ns, static, global_qual=global_qual))
    return out


_SW_TARGET = re.compile(r"\.(target|executableTarget|testTarget|macro|plugin|systemLibrary)\(")
_SW_NAME = re.compile(r'\bname:\s*"([^"\n]{1,100})"')
_SW_PATH = re.compile(r'\bpath:\s*"([^"\n]{1,200})"')
_SW_SCOPED = frozenset({"struct", "class", "enum", "protocol", "typealias", "func", "var", "let"})
_SW_DEFAULT_DIR = {"testTarget": "Tests", "plugin": "Plugins"}


def _sw_call_text(text: str, start: int) -> str:
    """The text of the call whose `(` sits just before `start`, by paren depth (bounded)."""
    depth = 1
    end = min(len(text), start + 4000)
    for i in range(start, end):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[start:i]
    return text[start:end]


def _sw_targets(group: Group) -> dict[str, str]:
    """SwiftPM target name -> its directory (relative to the group root), from every Package.swift."""
    out: dict[str, str] = {}
    for pkg in sorted(f for f in group.files if f.endswith("Package.swift")):
        if group.root is None or posixpath.basename(pkg) != "Package.swift":
            continue
        try:
            text = read_source(group.root / pkg).text
        except OSError:
            continue
        base = posixpath.dirname(pkg)
        for m in _SW_TARGET.finditer(text):
            call = _sw_call_text(text, m.end())
            name = _SW_NAME.search(call)
            if name is None:
                continue
            path = _SW_PATH.search(call)
            rel = path.group(1) if path else posixpath.join(_SW_DEFAULT_DIR.get(m.group(1), "Sources"), name.group(1))
            out.setdefault(name.group(1), posixpath.normpath(posixpath.join(base, rel)))
    return out


def _sw_decls(node: Any, src: bytes, out: set[str]) -> None:
    """Names declared at one file's top level. `#if` is a flat directive, so its body is read as is."""
    for c in node.children:
        t = c.type
        if t in ("class_declaration", "protocol_declaration", "typealias_declaration", "function_declaration"):
            name = c.child_by_field_name("name")
            if name is not None:
                out.add(_text(name, src).strip().split(".")[0].split("<")[0])
        elif t == "property_declaration":
            for n in _walk(c):
                if n.type == "simple_identifier" and n.parent is not None and n.parent.type == "pattern":
                    out.add(_text(n, src))
        elif "if_config" in t or "compiler" in t:
            _sw_decls(c, src, out)


def _sw_index(group: Group) -> dict[str, dict[str, set[str]]]:
    """target name -> declared name -> the files of that target declaring it, parsed once."""
    if "sw" in group._cache:
        return group._cache["sw"]
    index: dict[str, dict[str, set[str]]] = {}
    targets = _sw_targets(group)
    for f in sorted(group.files):
        if not f.endswith(".swift") or group.root is None:
            continue
        owner = max(
            (n for n, d in targets.items() if f.startswith(d + "/")),
            key=lambda n: len(targets[n]),
            default=None,
        )
        if owner is None:
            continue
        try:
            src = (group.root / f).read_bytes()
        except OSError:
            continue
        names: set[str] = set()
        _sw_decls(_ts_tree("swift", src), src, names)
        for nm in names:
            index.setdefault(owner, {}).setdefault(nm, set()).add(f)
    for t in targets:
        index.setdefault(t, {})
    group._cache["sw"] = index
    return index


def swift_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    index = _sw_index(group)
    out = []
    for n in _ts_tree("swift", src).children:
        if n.type != "import_declaration":
            continue
        ident = next((c for c in n.children if c.type == "identifier"), None)
        if ident is None:
            continue
        parts = [p for p in _text(ident, src).replace(" ", "").split(".") if p]
        scoped = any(c.type in _SW_SCOPED for c in n.children)
        # import contract C7: `import Mod` names a module (a target), which has no file
        if not scoped or len(parts) < 2:
            out.append(set())
            continue
        decls = index.get(parts[0], {})
        out.append(set(decls.get(parts[1], ())))
    return out


_PS_MODULE_EXTS = (".psm1", ".psd1", ".ps1")
_PS_PARAM = re.compile(r"-(?:Name|Path|FullyQualifiedName|LiteralPath)\b[ \t:]*", re.I)


def _ps_path_arg(rest: str) -> str | None:
    """The module or script an `Import-Module` / `using module` line names: the value of
    -Name / -Path when given, else the first argument that is not a -Parameter."""
    m = _PS_PARAM.search(rest)
    if m:
        rest = rest[m.end() :]
    for tok in re.findall(r"'[^'\n]*'|\"[^\"\n]*\"|[^\s;|,)]+", rest):
        if not tok.startswith("-"):
            return tok.strip("'\"")
    return None


def _ps_resolve(spec: str, rel: str, group: Group) -> set[str]:
    """`$PSScriptRoot\\..\\x.psm1` is relative to the file; a path behind another
    variable keeps its literal tail and matches by suffix (the variable is
    configuration); a bare name is a module: Name.psm1 / Name.psd1 anywhere."""
    spec = spec.replace("\\", "/")
    here = posixpath.dirname(rel)
    if spec.lower().startswith("$psscriptroot"):
        spec = spec[len("$psscriptroot") :].lstrip("/")
        return group.exact(posixpath.join(here, spec)) or group.suffix(spec.lstrip("./"))
    if "$" in spec:
        tail = spec.rsplit("$", 1)[1]
        tail = tail.split("/", 1)[1] if "/" in tail else ""
        return group.suffix(tail.lstrip("./")) if tail.lower().endswith(_PS_MODULE_EXTS) else set()
    if "/" not in spec and not spec.lower().endswith(_PS_MODULE_EXTS):
        return set().union(*(group.suffix(spec + e) for e in _PS_MODULE_EXTS[:2]))
    return group.exact(posixpath.join(here, spec)) or group.suffix(spec.lstrip("./"))


def powershell_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    for n in _walk(_ts_tree("powershell", src)):
        if n.type != "command":
            continue
        name = n.child_by_field_name("command_name")
        text = _text(n, src)
        if name is not None and name.type == "command_name":
            verb = _text(name, src).lower()
            rest = text[len(_text(name, src)) :]
            if verb == "using":
                kind, _, rest = rest.strip().partition(" ")
                if kind.lower() != "module":
                    continue  # namespace and assembly name no file
            elif verb != "import-module":
                continue
            spec = _ps_path_arg(rest)
            if spec:
                out.append(_ps_resolve(spec, rel, group))
        elif any(c.type == "command_invokation_operator" and _text(c, src) == "." for c in n.children):
            expr = next((c for c in n.children if c.type == "command_name_expr"), None)
            spec = _text(expr, src).strip("'\"") if expr is not None else ""
            if spec.lower().endswith(".ps1"):  # `. $f` is dynamic
                out.append(_ps_resolve(spec, rel, group))
    return out


# a `package provide` at line start, or the one a plugin manager evals into its child interpreter
_TCL_PROVIDE = re.compile(r"(?:^|\beval[ \t]+\{)[ \t]*package[ \t]+provide[ \t]+([^\s\"'{}\[\]]+)", re.M)
# `package require` in command position: line start, after `;`, or opening a `catch {` body
_TCL_REQUIRE = re.compile(
    r"(?:^|;|\bcatch[ \t]+\{)[ \t]*package[ \t]+require[ \t]+(?:-exact[ \t]+)?([\w:.]+)(?![\w:.$\[-])", re.M
)
_TCL_COMMENT = re.compile(r"(?:^|;)[ \t]*#[^\n]*", re.M)


def _tcl_provides(group: Group) -> dict[str, set[str]]:
    """package name -> files that `package provide` it, or are its `name-1.0.tm` module file."""
    if "tcl" not in group._cache:
        index: dict[str, set[str]] = collections.defaultdict(set)
        for f in group.files:
            tm = re.fullmatch(r"(?:.*/)?([^/]+?)-\d[^/]*\.tm", f)
            if tm:  # a module file: `foo/bar-1.0.tm` provides foo::bar, and bar
                parent = posixpath.dirname(f).rsplit("/", 1)[-1]
                index[tm.group(1)].add(f)
                index[parent + "::" + tm.group(1)].add(f)
            if not f.endswith((".tcl", ".tm", ".tk")) or group.root is None:
                continue
            try:
                text = read_source(group.root / f).text
            except OSError:
                continue
            for m in _TCL_PROVIDE.finditer(text):
                index[m.group(1)].add(f)
        group._cache["tcl"] = index
    return group._cache["tcl"]


def _tcl_source_tail(arg: Any, src: bytes, keep: list[str]) -> str | None:
    """The literal path a `source` argument spells: `x.tcl`, `$dir/x.tcl` -> `x.tcl`,
    `[file join $dir a b.tcl]` -> `a/b.tcl`. Fully dynamic (`$f`, `[lindex ...]`) -> None."""
    text = _text(arg, src).strip()
    first = keep[0] if keep else ""
    text = text[text.index(first) :] if first and first in text else text  # drop leading -options
    if text.startswith("[") and text.endswith("]"):
        inner, nested = text[1:-1], True
        while nested:  # `[file dirname [info script]]` is one word of the join, a base directory (#10716)
            inner, nested = re.subn(r"\[[^\[\]]*\]", "$_", inner)
        words = [w for w in re.findall(r"\S+", inner)[1:] if w.lower() != "join"]
        if not words:
            return None
        tail = []
        for w in words:
            if w.startswith(("$", "[")) or w in (".", ".."):
                tail = []
            else:
                tail.append(w.strip('"{}'))
        return "/".join(tail) or None
    text = text.strip('"{}')
    if "$" in text or "[" in text:
        after = text.rsplit("$", 1)[1] if "$" in text else ""
        text = after.split("/", 1)[1] if "/" in after else ""
    return text or None


def tcl_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    out = []
    provides = _tcl_provides(group)
    seen: set[tuple[int, str]] = set()  # (line, package) the grammar already read
    for n in _walk(_ts_tree("tcl", src)):
        if n.type != "command":
            continue
        name = n.child_by_field_name("name")
        args = n.child_by_field_name("arguments")
        if name is None or args is None:
            continue
        verb = _text(name, src)
        words = args.named_children
        if verb == "source":
            words = [w for w in words if not _text(w, src).startswith("-")]
            tail = _tcl_source_tail(args, src, [_text(w, src) for w in words]) if words else None
            if tail and not tail.startswith("/"):
                out.append(group.exact(posixpath.join(posixpath.dirname(rel), tail)) or group.suffix(tail.lstrip("./")))
        elif verb == "package" and words and _text(words[0], src) == "require":
            names = [_text(w, src) for w in words[1:] if not _text(w, src).startswith("-")]
            if names and re.fullmatch(r"[\w:.]+", names[0]):
                seen.add((n.start_point[0], names[0]))
                out.append(set(provides.get(names[0], ())))
    # tree-sitter-tcl loses requires: a `;# comment` after one, and error recovery over a whole file
    text = _TCL_COMMENT.sub("", src.decode("utf-8", "replace"))  # keeps every newline
    for m in _TCL_REQUIRE.finditer(text):
        if (text.count("\n", 0, m.start(1)), m.group(1)) not in seen:
            out.append(set(provides.get(m.group(1), ())))
    return out


_GV_COMMENT_STRING = re.compile(
    r"/\*.*?\*/|//[^\n]*|\"\"\".*?\"\"\"|\'\'\'.*?\'\'\'|\"(?:\\.|[^\"\\\n]){0,500}\"|\'(?:\\.|[^\'\\\n]){0,500}\'",
    re.DOTALL,
)
_GV_IMPORT = re.compile(
    r"^[ \t]*import[ \t]+(static[ \t]+)?([A-Za-z_$][\w$]*(?:[ \t]*\.[ \t]*(?:[A-Za-z_$][\w$]*|\*))*)(?:[ \t]+as[ \t]+[A-Za-z_$][\w$]*)?",
    re.MULTILINE,
)
_GV_PACKAGE = re.compile(r"^[ \t]*package[ \t]+([A-Za-z_$][\w$]*(?:[ \t]*\.[ \t]*[A-Za-z_$][\w$]*)*)", re.MULTILINE)
_GV_DECL = re.compile(
    r"^[ \t]*(?:@[\w$.]+(?:\([^)\n]*\)[ \t]*|[ \t]+|(?=@))|[a-z]+[ \t]+)*(?:class|interface|trait|enum|record|@interface)[ \t]+([A-Za-z_$][\w$]*)",
    re.MULTILINE,
)


def _gv_mask(text: str) -> str:
    """Comments and string literals blanked (newlines kept), so an `import` inside one is not read."""
    return _GV_COMMENT_STRING.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def _gv_index(group: Group) -> dict[str, Any]:
    """package -> declared name -> files, over every .groovy / .gradle file, parsed once."""
    if "gv" in group._cache:
        return group._cache["gv"]
    by_name: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    by_pkg: dict[str, set[str]] = collections.defaultdict(set)
    for f in sorted(group.files):
        if not f.endswith((".groovy", ".gradle")) or group.root is None:
            continue
        try:
            text = _gv_mask(read_source(group.root / f).text)
        except OSError:
            continue
        pm = _GV_PACKAGE.search(text)
        pkg = re.sub(r"\s+", "", pm.group(1)) if pm else ""
        by_pkg[pkg].add(f)
        names = {m.group(1) for m in _GV_DECL.finditer(text)}
        if not names:
            names = {posixpath.basename(f).rsplit(".", 1)[0]}  # a script is a class named for its file
        for nm in names:
            by_name[(pkg, nm)].add(f)
    group._cache["gv"] = {"name": by_name, "pkg": by_pkg, "pkg_object": {}, "java": _jvm_java_finder(group)}
    return group._cache["gv"]


# a script load: `new File(..)` given to loadScript / runScript / evaluate, or kept in a `File x =`
_GV_LOAD = re.compile(
    r"(?:\b(?:loadScript|runScript|evaluate)\b[ \t]*\(?|\bFile[ \t]+\w+[ \t]*=)[ \t]*new[ \t]+File[ \t]*\(([^()\n]{1,400})\)"
)

# an untyped file variable, a load only where a loader takes that name further down
_GV_FILE_VAR = re.compile(
    r"^[ \t]*(?:@Field[ \t]+)?(?:(?:def|final)[ \t]+)?(\w+)[ \t]*=[ \t]*new[ \t]+File[ \t]*\(([^()\n]{1,400})\)", re.M
)
# Gradle `apply from:` and the Jenkins `load` step: the literal each names
_GV_STEPS = (
    re.compile(
        r"^[ \t]*apply\b[ \t]*\(?[ \t]*from[ \t]*:[ \t]*(?:(?:project\.)?file[ \t]*\([ \t]*)?"
        r"([\"'])(?:\$\{projectDir\}/|\$projectDir/)?([^\"'$:\n]+\.(?:gradle|groovy))\1(?![ \t]*\+)",
        re.M,
    ),
    re.compile(
        r"^[ \t]*(?:(?:def[ \t]+)?\w+[ \t]*=[ \t]*)?load\b[ \t]*\(?[ \t]*"
        r"([\"'])([^\"'$:\n]+\.groovy)\1(?![ \t]*\+)",
        re.M,
    ),
)


def _gv_load_imports(src_text: str, rel: str, group: Group) -> list[set[str]]:
    """The scripts loaded by path: comments blanked, strings kept (the path is one)."""
    code = _GV_COMMENT_STRING.sub(
        lambda m: re.sub(r"[^\n]", " ", m.group(0)) if m.group(0).startswith("/") else m.group(0), src_text
    )
    calls = [m.group(1) for m in _GV_LOAD.finditer(code)]
    for m in _GV_FILE_VAR.finditer(code):
        taken = rf"\b(?:loadScript|runScript|evaluate)\b[ \t]*\(?[ \t]*{re.escape(m.group(1))}\b"
        if re.search(taken, code[m.end() :]):
            calls.append(m.group(2))
    out = []
    for call in calls:
        args = [a.strip() for a in call.split(",")]
        if args[:-1] not in ([], ["scriptDir"]):
            continue
        literal = re.fullmatch(r"([\"'])(?:\$\{scriptDir\}/|\$scriptDir/)?([^\"'$]+\.groovy)\1", args[-1])
        if literal is None or literal.group(2).startswith("/"):
            continue
        out.append(group.exact(posixpath.join(posixpath.dirname(rel), literal.group(2))))
    for step in _GV_STEPS:
        for m in step.finditer(code):
            if not m.group(2).startswith("/"):
                out.append(group.exact(posixpath.join(posixpath.dirname(rel), m.group(2))))
    return out


def groovy_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    index = _gv_index(group)
    text = _gv_mask(decode_bytes(src))
    out = []
    for m in _GV_IMPORT.finditer(text):
        parts = [p.strip() for p in m.group(2).split(".")]
        wildcard = parts[-1] == "*"
        if wildcard:
            parts = parts[:-1]
        if not parts:
            continue
        # import contract C7: `import a.b.*` names a package, which has no file of its own
        if wildcard and not m.group(1):
            out.append(set())
            continue
        out.append(_jvm_resolve(index, parts, wildcard, ""))
    return out + _gv_load_imports(decode_bytes(src), rel, group)


_FT_EXTS = (".f90", ".f95", ".f03", ".f08", ".f18", ".f", ".for", ".f77", ".ftn", ".fpp")
_FT_FIXED = (".f", ".for", ".f77")
_FT_MODULE = re.compile(r"^[ \t]*module[ \t]+(\w+)[ \t]*$", re.MULTILINE | re.IGNORECASE)
_FT_USE = re.compile(
    r"^[ \t]*use(?:[ \t]*,[ \t]*(non_)?(intrinsic)[ \t]*::|[ \t]*::|[ \t]+)[ \t]*(\w+)",
    re.MULTILINE | re.IGNORECASE,
)
_FT_SUBMODULE = re.compile(
    r"^[ \t]*submodule[ \t]*\([ \t]*(\w+)[ \t]*(?::[ \t]*(\w+)[ \t]*)?\)[ \t]*(\w+)", re.MULTILINE | re.IGNORECASE
)
_FT_INCLUDE = re.compile(r"^[ \t]*#?[ \t]*include[ \t]*(?:\"([^\"\n]+)\"|'([^'\n]+)')", re.MULTILINE | re.IGNORECASE)


def _ft_mask(text: str, fixed: bool) -> str:
    """Comments blanked (newlines kept): `!` to end of line, and fixed-form `c` / `*` in column 1."""
    if fixed:
        text = re.sub(r"^[cC*][^\n]*", lambda m: " " * len(m.group(0)), text, flags=re.MULTILINE)
    return re.sub(r"![^\n]*", lambda m: " " * len(m.group(0)), text)


def _ft_index(group: Group) -> dict[str, set[str]]:
    """lower-case module name -> files declaring it, over every Fortran source file, parsed once. A submodule
    is under `module:submodule`, which no `use` can name."""
    if "ft" in group._cache:
        return group._cache["ft"]
    by_name: dict[str, set[str]] = collections.defaultdict(set)
    for f in sorted(group.files):
        if not f.lower().endswith(_FT_EXTS) or group.root is None:
            continue
        try:
            text = _ft_mask(read_source(group.root / f).text, f.lower().endswith(_FT_FIXED))
        except OSError:
            continue
        for m in _FT_MODULE.finditer(text):
            by_name[m.group(1).lower()].add(f)
        for m in _FT_SUBMODULE.finditer(text):
            by_name[f"{m.group(1)}:{m.group(3)}".lower()].add(f)
    group._cache["ft"] = by_name
    return by_name


def fortran_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    index = _ft_index(group)
    text = _ft_mask(decode_bytes(src), rel.lower().endswith(_FT_FIXED))
    out: list[tuple[int, set[str]]] = []
    for m in _FT_USE.finditer(text):
        # `use, intrinsic :: m` is the standard's module, not a repo file (`non_intrinsic` is)
        out.append((m.start(), set() if m.group(2) and not m.group(1) else set(index.get(m.group(3).lower(), ()))))
    for m in _FT_SUBMODULE.finditer(text):
        out.append((m.start(), set(index.get(m.group(1).lower(), ()))))
        if m.group(2):
            out.append((m.start(), set(index.get(f"{m.group(1)}:{m.group(2)}".lower(), ()))))
    here = posixpath.dirname(rel)
    for m in _FT_INCLUDE.finditer(text):
        spec = m.group(1) or m.group(2)
        out.append((m.start(), group.exact(posixpath.join(here, spec)) or group.suffix(spec)))
    return [t for _, t in sorted(out, key=lambda x: x[0])]


_ML_IMPORT = re.compile(r"^[ \t]*import[ \t]+([A-Za-z_][^\n;%]*)", re.MULTILINE)


def _ml_mask(text: str) -> str:
    """`%{ ... %}` block comments and `%` line comments blanked (newlines kept)."""
    text = re.sub(
        r"^[ \t]*%\{[ \t]*\n.*?^[ \t]*%\}[ \t]*$", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.M | re.S
    )
    return re.sub(r"%[^\n]*", lambda m: " " * len(m.group(0)), text)


def _ml_index(group: Group) -> dict[tuple[str, ...], set[str]]:
    """qualified name -> files: `+a/+b/C.m` is (a, b, C); `@C/C.m` is C's class file (a method file
    `@C/m.m` and a `private/` helper name nothing importable)."""
    if "ml" not in group._cache:
        index: dict[tuple[str, ...], set[str]] = collections.defaultdict(set)
        for f in sorted(group.files):
            if not f.endswith(".m"):
                continue
            dirs, stem = f.split("/")[:-1], posixpath.basename(f)[:-2]
            if dirs and dirs[-1] == "private":
                continue
            if dirs and dirs[-1].startswith("@"):
                if dirs[-1][1:] != stem:
                    continue
                dirs = dirs[:-1]
            pkg: list[str] = []
            for d in reversed(dirs):
                if not d.startswith("+"):
                    break
                pkg.insert(0, d[1:])
            index[(*pkg, stem)].add(f)
        group._cache["ml"] = index
    return group._cache["ml"]


def matlab_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    index = _ml_index(group)
    out = []
    for m in _ML_IMPORT.finditer(_ml_mask(decode_bytes(src))):
        for arg in m.group(1).split():
            if arg == "...":
                break
            parts = arg.split(".")
            wildcard = parts[-1] == "*"
            if wildcard:
                parts = parts[:-1]
            if not parts or not all(parts):
                continue
            if wildcard:
                # `import a.b.*` names a package (contract C7: no file, no edge) unless a.b is a
                # class, whose static members it imports: the class file
                out.append(set(index.get(tuple(parts), ())))
                continue
            # `import a.b.C` is a class or package function; `import C.m` a member: the owner's file
            out.append(
                next(
                    (set(index[tuple(parts[:k])]) for k in range(len(parts), 0, -1) if tuple(parts[:k]) in index), set()
                )
            )
    return out


_EX_MODULE = re.compile(r"^([ \t]*)defmodule[ \t]+([A-Z_][\w.]*)", re.MULTILINE)
_EX_DIRECTIVE = re.compile(
    r"^([ \t]*)(?:alias|import|require|use)[ \t]+((?:Elixir\.)?[A-Z_][\w]*(?:\.[A-Z_][\w]*)*)(?:\.\{([^}]*)\})?",
    re.MULTILINE,
)


def _ex_mask(text: str) -> str:
    """Heredocs (`\"\"\"` / `'''`, sigils included) and `#` comments blanked (newlines kept)."""
    blank = lambda m: re.sub(r"[^\n]", " ", m.group(0))  # noqa: E731
    text = re.sub(r'"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'', blank, text)
    return re.sub(r"#[^\n]*", blank, text)


def _ex_modules(text: str) -> list[tuple[int, str]]:
    """(offset, full name) of each defmodule; a short name nested inside another is prefixed."""
    out: list[tuple[int, str]] = []
    stack: list[tuple[int, str]] = []
    for m in _EX_MODULE.finditer(text):
        indent = len(m.group(1).expandtabs(2))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        name = m.group(2)
        if name.startswith("__MODULE__."):
            name = name[len("__MODULE__.") :]
        full = f"{stack[-1][1]}.{name}" if stack else name
        stack.append((indent, full))
        out.append((m.start(), full))
    return out


def _ex_index(group: Group) -> dict[str, set[str]]:
    """module name -> the files that declare it, read once."""
    if "ex" not in group._cache:
        index: dict[str, set[str]] = collections.defaultdict(set)
        for f in sorted(group.files):
            if not f.endswith((".ex", ".exs")) or group.root is None:
                continue
            try:
                text = _ex_mask(read_source(group.root / f).text)
            except OSError:
                continue
            for _, name in _ex_modules(text):
                index[name].add(f)
        group._cache["ex"] = index
    return group._cache["ex"]


def elixir_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    index = _ex_index(group)
    text = _ex_mask(decode_bytes(src))
    modules = _ex_modules(text)
    out = []
    for m in _EX_DIRECTIVE.finditer(text):
        owner = next((name for off, name in reversed(modules) if off < m.start()), "")
        base = m.group(2).removeprefix("Elixir.")
        if base == "__MODULE__" or base.startswith("__MODULE__."):
            if not owner:
                continue
            base = owner + base[len("__MODULE__") :]
        names = [base]
        if m.group(3) is not None:
            names = [f"{base}.{p.strip().removeprefix('Elixir.')}" for p in m.group(3).split(",") if p.strip()]
        for name in names:
            out.append(set(index.get(name, ())) - {rel})
    return out


_ERL_SKIP = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|\$.|(%[^\n]*)")
_ERL_DIRECTIVE = re.compile(
    r"^[ \t]*-[ \t]*(include_lib|include|behaviou?r|import)[ \t]*\(\s*(?:\"([^\"\n]*)\"|'([^'\n]*)'|([a-z]\w*))",
    re.MULTILINE,
)


def _erl_mask(text: str) -> str:
    """`%` comments blanked (newlines kept); strings, quoted atoms and `$%` are skipped over, not blanked."""
    return _ERL_SKIP.sub(lambda m: " " * len(m.group(0)) if m.group(1) else m.group(0), text)


def _erl_suffix(group: Group, path: str) -> set[str]:
    return {f for f in group.files if f == path or f.endswith("/" + path)}


def erlang_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    mods: dict[str, set[str]] = collections.defaultdict(set)
    for f in group.files:
        if f.endswith(".erl"):
            mods[posixpath.basename(f)[:-4]].add(f)
    here = posixpath.dirname(rel)
    top = {f.split("/")[0] for f in group.files if "/" in f}
    out = []
    for m in _ERL_DIRECTIVE.finditer(_erl_mask(decode_bytes(src))):
        kind = m.group(1)
        name = m.group(2) or m.group(3) or m.group(4)
        if kind.startswith(("behaviour", "behavior", "import")):
            out.append(set(mods.get(name, ())) - {rel})
            continue
        found: set[str] = set()
        if kind == "include":
            for cand in (
                posixpath.normpath(posixpath.join(here, name)),
                posixpath.normpath(posixpath.join(here, "..", "include", name)),
            ):
                if cand in group.files:
                    found = {cand}
                    break
        if not found:
            found = _erl_suffix(group, name)
        if not found and kind == "include_lib" and "/" in name:
            app, _, tail = name.partition("/")
            if app in top:
                found = _erl_suffix(group, tail)
        out.append(found - {rel})
    return out


_OC_TOKEN = re.compile(r"\(\*|\*\)|\"(?:[^\"\\]|\\[\s\S])*\"|'(?:\\[^\n]{1,3}|[^'\\\n])'")
_OC_OPEN = re.compile(
    r"(?:^[ \t]*|\blet[ \t]+)(?:open!?|include)[ \t]+([A-Z][\w']*(?:\.[A-Z][\w']*)*)",
    re.MULTILINE,
)


def _oc_mask(text: str) -> str:
    """Nested `(* *)` comments and string literals blanked (newlines kept); `'"'` is a char, not a string."""
    blank = lambda t: re.sub(r"[^\n]", " ", t)  # noqa: E731
    out: list[str] = []
    depth = pos = 0
    for m in _OC_TOKEN.finditer(text):
        if m.start() < pos:
            continue
        tok = m.group(0)
        out.append(blank(text[pos : m.start()]) if depth else text[pos : m.start()])
        if tok == "(*":
            depth += 1
        elif tok == "*)" and depth:
            depth -= 1
        elif tok == "*)":
            out.append(tok)
            pos = m.end()
            continue
        elif not depth and tok[0] == "'":
            out.append(tok)
            pos = m.end()
            continue
        out.append(blank(tok))
        pos = m.end()
    out.append(blank(text[pos:]) if depth else text[pos:])
    return "".join(out)


def _oc_module(path: str) -> str:
    stem = posixpath.basename(path).split(".", 1)[0]
    return stem[:1].upper() + stem[1:]


def ocaml_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    mods: dict[str, set[str]] = collections.defaultdict(set)
    for f in group.files:
        if f.endswith((".ml", ".mli")):
            mods[_oc_module(f)].add(f)
    own = _oc_module(rel)
    out = []
    for m in _OC_OPEN.finditer(_oc_mask(decode_bytes(src))):
        found: set[str] = set()
        for part in m.group(1).split("."):
            if part in mods:
                found = set() if part == own else set(mods[part])
                break
        out.append(found)
    return out


_JL_BLANK = re.compile(
    r"#=[\s\S]*?=#|\"\"\"[\s\S]*?\"\"\"|'(?:[^'\\\n]|\\.)'|#[^\n]*|\"(?:[^\"\\]|\\[\s\S])*\"",
)
_JL_MODULE = re.compile(r"^[ \t]*(?:bare)?module[ \t]+([^\W\d]\w*)", re.MULTILINE)
_JL_USING = re.compile(r"^[ \t]*(?:using|import)[ \t]+([^\n]*)", re.MULTILINE)
_JL_PATH = re.compile(r"(\.*)([^\W\d]\w*(?:\.[^\W\d]\w*)*)")


def _jl_mask(text: str) -> str:
    """`#=` block comments, `#` comments, strings and char literals blanked (newlines kept)."""
    return _JL_BLANK.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def _jl_index(group: Group) -> dict[str, set[str]]:
    """module name -> the files that declare it, read once."""
    if "jl" not in group._cache:
        index: dict[str, set[str]] = collections.defaultdict(set)
        for f in sorted(group.files):
            if not f.endswith(".jl") or group.root is None:
                continue
            try:
                text = _jl_mask(read_source(group.root / f).text)
            except OSError:
                continue
            for m in _JL_MODULE.finditer(text):
                index[m.group(1)].add(f)
        group._cache["jl"] = index
    return group._cache["jl"]


_JL_INCLUDE = re.compile(
    r"^[ \t]*(?:Base\.)?include\([ \t]*(?:[^\W\d][\w.]*[ \t]*,[ \t]*)?"
    r'(?:"([^"\n$\\]+)"|joinpath\([ \t]*@__DIR__[ \t]*,([ \t]*"[^"\n$\\]*"(?:[ \t]*,[ \t]*"[^"\n$\\]*"){0,20}[ \t]*,?[ \t]*)\))',
    re.MULTILINE,
)


def _jl_include_targets(text: str, rel: str, group: Group) -> list[set[str]]:
    """#10703: the file each statement-level `include` names, relative to the including file."""
    # Comments and multi-line strings blanked; a one-line string literal is kept (it holds the path).
    kept = _JL_BLANK.sub(
        lambda m: m.group(0) if m.group(0)[0] == '"' and "\n" not in m.group(0) else re.sub(r"[^\n]", " ", m.group(0)),
        text,
    )
    out = []
    for m in _JL_INCLUDE.finditer(kept):
        spec = m.group(1) or "/".join(re.findall(r'"([^"]*)"', m.group(2)))
        out.append(group.exact(posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))) - {rel})
    return out


def julia_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    index = _jl_index(group)
    out = _jl_include_targets(decode_bytes(src), rel, group)
    for m in _JL_USING.finditer(_jl_mask(decode_bytes(src))):
        clause = m.group(1)
        # `using A: x, y` / `import A: x` name only A; `using A, B.C` names each path.
        items = [clause.split(":", 1)[0]] if ":" in clause else clause.split(",")
        for item in items:
            p = _JL_PATH.match(item.strip())
            if not p:
                continue
            dots, names = p.group(1), p.group(2).split(".")
            found: set[str] = set()
            if dots:
                # Relative: the deepest component the repo declares as a module.
                for name in reversed(names):
                    if name in index:
                        found = set(index[name])
                        break
            else:
                # Absolute: only the package's own entry file `src/<Name>.jl` (`using Test` is the stdlib, even when
                # the repo declares a `module Test` of its own); then the deepest submodule the repo declares.
                entry = {f for f in index.get(names[0], ()) if f.endswith(f"src/{names[0]}.jl")}
                if entry:
                    found = entry
                    for name in reversed(names[1:]):
                        if name in index:
                            found = set(index[name])
                            break
            out.append(found - {rel})
    return out


_NIM_TOKEN = re.compile(
    r'##?\[|\]##?|"""[\s\S]*?"""|(?<=\w)"(?:[^"\n]|"")*"|"(?:[^"\\\n]|\\.)*"' r"|'(?:\\[^\n]{1,3}|[^'\\\n])'|#[^\n]*"
)
_NIM_STMT = re.compile(r"^[ \t]*(import|include|from)(?=[ \t\n])[ \t]*([^\n]*)", re.MULTILINE)
_NIM_FROM = re.compile(r"([^\n]+?)[ \t]+import(?:[ \t]|$)")
_NIM_LEAF = re.compile(r"(?:(?:\.\.?|\w+)/)*\w+")


def _nim_mask(text: str) -> str:
    """Comments (`#[ ]#` nested, `#` to end of line), strings and char literals blanked, newlines kept."""
    blank = lambda t: re.sub(r"[^\n]", " ", t)  # noqa: E731
    out: list[str] = []
    depth = pos = 0
    while True:
        m = _NIM_TOKEN.search(text, pos)
        if m is None:
            break
        tok = m.group(0)
        out.append(blank(text[pos : m.start()]) if depth else text[pos : m.start()])
        if tok in ("#[", "##["):
            depth += 1
        elif tok in ("]#", "]##") and depth:
            depth -= 1
        elif tok in ("]#", "]##"):
            # `a[b]#note`: a bracket, then a line comment
            out.append("]")
            pos = m.start() + 1
            continue
        elif not depth and tok[0] == "'":
            out.append(tok)
            pos = m.end()
            continue
        elif not depth and tok in ('"."', '".."') and text[m.end() : m.end() + 1] == "/":
            out.append(tok[1:-1])
            pos = m.end()
            continue
        out.append(blank(tok))
        pos = m.end()
    out.append(blank(text[pos:]) if depth else text[pos:])
    return "".join(out)


def _nim_split(clause: str) -> list[str]:
    """A comma list split at depth 0 of `[ ]`."""
    items, depth, cur = [], 0, []
    for ch in clause:
        depth += (ch == "[") - (ch == "]")
        if ch == "," and depth <= 0:
            items.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    items.append("".join(cur))
    return [i.strip() for i in items if i.strip()]


def _nim_expand(item: str) -> list[str]:
    """`p/[x, y/z]` -> `p/x`, `p/y/z` (a bracket group may nest)."""
    i, j = item.find("["), item.rfind("]")
    flat = item.replace(" ", "")
    if i < 0 or j < i:
        return [flat] if flat else []
    prefix, tail = item[:i].replace(" ", ""), item[j + 1 :].replace(" ", "")
    return [prefix + leaf + tail for sub in _nim_split(item[i + 1 : j]) for leaf in _nim_expand(sub)]


def _nim_statement(text: str, m: re.Match[str]) -> str:
    """The statement's text after its keyword, joined over continuation lines."""
    clause, end = m.group(2), m.end()
    while end < len(text):
        body = clause.rstrip()
        if body and not body.endswith(",") and body.count("[") <= body.count("]"):
            break
        nl = text.find("\n", end + 1)
        line_end = len(text) if nl == -1 else nl
        clause = body + " " + text[end + 1 : line_end]
        end = line_end
    return clause


def nim_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    text = _nim_mask(decode_bytes(src))
    base = posixpath.dirname(rel)
    out = []
    for m in _NIM_STMT.finditer(text):
        clause = _nim_statement(text, m)
        if m.group(1) == "from":
            f = _NIM_FROM.match(clause)
            if not f:
                continue
            items = [f.group(1).strip()]
        else:
            items = _nim_split(re.split(r"\bexcept\b", clause, maxsplit=1)[0])
        for item in items:
            for leaf in _nim_expand(re.split(r"[ \t]+as[ \t]", item, maxsplit=1)[0].strip()):
                if not _NIM_LEAF.fullmatch(leaf):
                    continue
                found: set[str] = set()
                if not leaf.startswith("std/"):
                    found = group.exact(posixpath.join(base, leaf) + ".nim")
                    if not found and not leaf.startswith("."):
                        found = group.suffix(leaf + ".nim")
                out.append(found - {rel})
    return out


_HCL_TOKEN = re.compile(
    r'#[^\n]*|//[^\n]*|/\*.*?\*/|<<-?([A-Za-z_]\w*)[^\n]*\n.*?^[ \t]*\1[ \t]*$|"(?:[^"\\\n]|\\.)*"',
    re.S | re.M,
)
_HCL_MODULE = re.compile(r'^[ \t]*module[ \t]+(?:"[^"\n]*"|\w+)[ \t]*\{', re.M)
_HCL_SOURCE = re.compile(r'^[ \t]*source[ \t]*=[ \t]*"([^"\n]+)"', re.M)


def _hcl_mask(text: str) -> str:
    """Comments and heredoc bodies blanked (newlines kept); quoted strings stay."""

    def blank(m: re.Match[str]) -> str:
        t = m.group(0)
        return t if t.startswith('"') else re.sub(r"[^\n]", " ", t)

    return _HCL_TOKEN.sub(blank, text)


def _hcl_body(text: str, start: int) -> str:
    """The text of the block whose `{` ends just before `start` (quoted strings skipped whole)."""
    depth, i = 1, start
    while i < len(text):
        ch = text[i]
        if ch == '"':
            j = text.find('"', i + 1)
            if j < 0:
                break
            i = j
        else:
            depth += (ch == "{") - (ch == "}")
            if depth == 0:
                return text[start:i]
        i += 1
    return text[start:]


def hcl_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    text = _hcl_mask(decode_bytes(src))
    base = posixpath.dirname(rel)
    out = []
    for m in _HCL_MODULE.finditer(text):
        body = _hcl_body(text, m.end())
        # only a `source` of the module block itself (outside any nested braces) names the module
        flat = re.sub(r"\{[^{}]*\}", "", body)
        s = _HCL_SOURCE.search(flat)
        if not s:
            continue
        spec = s.group(1)
        found: set[str] = set()
        if spec.startswith(("./", "../")) or spec in (".", ".."):
            d = posixpath.normpath(posixpath.join(base, spec))
            found = {f for f in group.by_dir.get("" if d == "." else d, set()) if f.endswith(".tf")}
        out.append(found - {rel})
    return out


_R_TOKEN = re.compile(r"#[^\n]*|\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'", re.S)
_R_CALL = re.compile(
    r"(?<![\w.$@:])(source|sys\.source|library|require|requireNamespace|loadNamespace)[ \t]*\([ \t]*"
    r"(?:(?:file|package)[ \t]*=[ \t]*)?(?:\"([^\"\n]*)\"|'([^'\n]*)'|([A-Za-z.][\w.]*)(?=[ \t]*[,)]))([^\n]*)"
)
_R_PACKAGE = re.compile(r"^Package:[ \t]*(\S+)", re.M)


def _r_mask(text: str) -> str:
    """Comments and multi-line strings blanked (newlines kept); single-line strings stay."""

    def blank(m: re.Match[str]) -> str:
        t = m.group(0)
        return t if t[0] != "#" and "\n" not in t else re.sub(r"[^\n]", " ", t)

    return _R_TOKEN.sub(blank, text)


def _r_packages(group: Group) -> dict[str, dict[str, set[str]]]:
    """Package name -> {package dir: its `R/*.R` files}, for every DESCRIPTION in the repo (read from disk)."""
    if "r" not in group._cache:
        pkgs: dict[str, dict[str, set[str]]] = {}
        for desc in sorted(group.root.rglob("DESCRIPTION")) if group.root is not None else []:
            f = desc.relative_to(group.root).as_posix()
            if "/vendor/" in f"/{f}":
                continue
            try:
                m = _R_PACKAGE.search(read_source(desc).text)
            except OSError:
                continue
            if m:
                pdir = posixpath.dirname(f)
                pkgs.setdefault(m.group(1), {})[pdir] = {
                    x for x in group.by_dir.get(posixpath.join(pdir, "R"), ()) if x.lower().endswith(".r")
                }
        group._cache["r"] = pkgs
    return group._cache["r"]


def r_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    text = _r_mask(decode_bytes(src))
    base = posixpath.dirname(rel)
    out = []
    # a call spelled inside a string (`"library(x)"`) is text; the one-line strings stay for their arguments
    strings = [t.span() for t in _R_TOKEN.finditer(text) if t.group(0)[0] != "#"]
    for m in _R_CALL.finditer(text):
        i = bisect.bisect_right(strings, (m.start(), len(text))) - 1
        if i >= 0 and m.start() < strings[i][1]:
            continue
        fn, dq, sq, bare, rest = m.groups()
        lit = dq if dq is not None else sq
        found: set[str] = set()
        if fn in ("source", "sys.source"):
            if lit is None or not lit or lit.startswith(("/", "~", "http")):
                continue
            found = group.exact(posixpath.join(base, lit))
            if not found and not lit.startswith("."):
                found = group.suffix(lit)
        else:
            if bare is not None and re.search(r"\bcharacter\.only[ \t]*=[ \t]*(?:TRUE|T)\b", rest):
                continue
            dirs = _r_packages(group).get(lit if lit is not None else bare or "", {})
            # several packages may declare one name (test fixtures): the one holding the importer wins,
            # and with none holding it the statement picks none, so there is no target
            own = [d for d in dirs if not d or rel.startswith(d + "/")]
            if own:
                found = dirs[max(own, key=len)]
            else:
                found = next(iter(dirs.values())) if len(dirs) == 1 else set()
        out.append(found - {rel})
    return out


_CRYSTAL_TOKEN = re.compile(
    r"""#[^\n]*|<<-'?(\w+)'?[^\n]*\n.*?^[ \t]*\1\b|"(?:[^"\\]|\\.)*"|'(?:\\[^'\n]+|[^'\\\n])'""", re.S | re.M
)
_CRYSTAL_REQUIRE = re.compile(r'^[ \t]*require[ \t]+"([^"\n]+)"', re.M)
_SHARD_NAME = re.compile(r"^name:[ \t]*['\"]?([\w-]+)", re.M)


def _blank_unless_string(token: re.Pattern[str], text: str) -> str:
    """Comments, heredocs and multi-line strings matched by `token` blanked (newlines kept); one-line strings stay."""

    def blank(m: re.Match[str]) -> str:
        t = m.group(0)
        return t if t[0] in "\"'" and "\n" not in t else re.sub(r"[^\n]", " ", t)

    return token.sub(blank, text)


def _shards(group: Group) -> dict[str, str]:
    """Shard name -> its `src/` directory, for every shard.yml of the repo (not installed ones in lib/)."""
    if "crystal" not in group._cache:
        shards: dict[str, str] = {}
        for yml in sorted(group.root.rglob("shard.yml")) if group.root is not None else []:
            f = yml.relative_to(group.root).as_posix()
            if "/lib/" in f"/{f}":
                continue
            try:
                m = _SHARD_NAME.search(read_source(yml).text)
            except OSError:
                continue
            if m:
                shards[m.group(1)] = posixpath.join(posixpath.dirname(f), "src")
        group._cache["crystal"] = shards
    return group._cache["crystal"]


def _crystal_files(group: Group, path: str) -> set[str]:
    path = posixpath.normpath(path)
    head, _, last = path.rpartition("/")
    if last in ("*", "**"):
        if last == "*":
            return {f for f in group.by_dir.get(head, ()) if f.endswith(".cr")}
        return {f for f in group.files if f.endswith(".cr") and (not head or f.startswith(head + "/"))}
    return (
        group.exact(path + ".cr")
        or group.exact(f"{path}/{last}.cr")
        or group.exact(path if path.endswith(".cr") else "")
    )


_CRYSTAL_HEADER = re.compile(
    r"([ \t]*)(?:(?:private|abstract)[ \t]+)*(module|class|struct)[ \t]+((?:::)?[A-Z]\w*(?:::[A-Z]\w*)*)"
)
_CRYSTAL_MIXIN = re.compile(
    r"[ \t]*(?:include|extend)(?:[ \t]+|[ \t]*\([ \t]*)((?:::)?[A-Z]\w*(?:::[A-Z]\w*)*)(?![.\[:\w])"
)
_CRYSTAL_HEREDOC = re.compile(r"<<-'?([A-Za-z_]\w*)")


def _crystal_lines(src: bytes) -> Iterable[tuple[str, tuple[str, ...], str | None]]:
    """(line, the namespace written around it, the qualified module it opens), heredoc bodies and comments skipped.
    Nesting is read from the formatter's indentation (`end` sits under its header): tree-sitter's Crystal grammar
    fails on too many real files to give it."""
    stack: list[tuple[int, tuple[str, ...]]] = []
    heredocs: list[str] = []
    for line in src.decode("utf-8", "replace").splitlines():
        if heredocs:
            if line.strip().startswith(heredocs[0]):
                heredocs.pop(0)
            continue
        text = line.strip()
        if text.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        scope = stack[-1][1] if stack else ()
        opened = None
        header = _CRYSTAL_HEADER.match(line)
        if header:
            name = header.group(3)
            inner = (() if name.startswith("::") else scope) + tuple(name.removeprefix("::").split("::"))
            if header.group(2) == "module":
                opened = "::".join(inner)
            if not re.search(r";[ \t]*end\b", line):
                stack.append((indent, inner))
        elif stack and indent == stack[-1][0] and re.match(r"end\b", text):
            stack.pop()
        heredocs.extend(_CRYSTAL_HEREDOC.findall(line))
        yield line, scope, opened


def _crystal_spec(path: str) -> bool:
    return "/spec/" in "/" + path


def _crystal_modules(group: Group) -> dict[str, set[str]]:
    """Qualified module name -> the files that declare or reopen it."""
    if "crystal_modules" not in group._cache:
        modules: dict[str, set[str]] = collections.defaultdict(set)
        for f in sorted(group.files):
            if not f.endswith(".cr") or group.root is None:
                continue
            try:
                src = (group.root / f).read_bytes()
            except OSError:
                continue
            for _, _, opened in _crystal_lines(src):
                if opened:
                    modules[opened].add(f)
        group._cache["crystal_modules"] = modules
    return group._cache["crystal_modules"]


def _crystal_mixins(src: bytes, rel: str, group: Group) -> list[set[str]]:
    """One set per `include` / `extend` of a named module (`extend self` names none)."""
    out = []
    for line, scope, _ in _crystal_lines(src):
        mixin = _CRYSTAL_MIXIN.match(line)
        if mixin is None:
            continue
        name = mixin.group(1)
        if name.startswith("::"):
            scope, name = (), name[2:]
        found: set[str] = set()
        for depth in range(len(scope), -1, -1):
            declared = _crystal_modules(group).get("::".join((*scope[:depth], name)), set())
            found = {f for f in declared if _crystal_spec(rel) or not _crystal_spec(f)}
            if found:
                break
        out.append(found - {rel})
    return out


def crystal_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    base = posixpath.dirname(rel)
    out = []
    for m in _CRYSTAL_REQUIRE.finditer(_blank_unless_string(_CRYSTAL_TOKEN, decode_bytes(src))):
        spec = m.group(1)
        found: set[str] = set()
        if spec.startswith(("./", "../")):
            found = _crystal_files(group, posixpath.join(base, spec))
        else:
            name, _, rest = spec.partition("/")
            root = _shards(group).get(name)
            if root is not None:
                found = _crystal_files(group, posixpath.join(root, rest or name))
                if rest and not found:
                    found = _crystal_files(group, posixpath.join(root, spec))
        out.append(found - {rel})
    return out + _crystal_mixins(src, rel, group)


_CSS_COMMENT = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|url\([^)\n]*\)|/\*.*?\*/|//[^\n]*", re.S)
_CSS_IMPORT = re.compile(r"@(import|use|forward)\b[ \t]*(\([^)\n]*\))?([^;{}\n]*(?:,[ \t]*\n[^;{}\n]*)*)")
_CSS_TARGET = re.compile(r"url\(\s*['\"]?([^'\"()\n]+?)['\"]?\s*\)|\"([^\"\n]*)\"|'([^'\n]*)'")


def _css_mask(text: str, line_comments: bool) -> str:
    def blank(m: re.Match[str]) -> str:
        t = m.group(0)
        comment = t.startswith("/*") or (line_comments and t.startswith("//"))
        return re.sub(r"[^\n]", " ", t) if comment else t

    return _CSS_COMMENT.sub(blank, text)


def _css_resolve(spec: str, rel: str, group: Group) -> set[str]:
    if not spec or spec.startswith(("//", "~", "/")) or re.match(r"[a-z][\w+.-]*:", spec) or "#{" in spec:
        return set()
    path = posixpath.join(posixpath.dirname(rel), spec)
    head, name = posixpath.split(path)
    suffix = posixpath.splitext(rel)[1]
    tries = [path]
    if suffix in (".scss", ".sass"):
        stems = [path] if name.endswith((".scss", ".sass", ".css")) else []
        if not stems:
            for ext in (".scss", ".sass", ".css"):
                tries += [path + ext, posixpath.join(head, "_" + name + ext)]
            tries += [f"{path}/{i}{ext}" for i in ("_index", "index") for ext in (".scss", ".sass")]
        else:
            tries.append(posixpath.join(head, "_" + name))
    elif suffix == ".less" and not posixpath.splitext(name)[1]:
        tries.append(path + ".less")
    for t in tries:
        found = group.exact(t)
        if found:
            return found
    return set()


def css_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    text = _css_mask(decode_bytes(src), not rel.endswith(".css"))
    out = []
    for m in _CSS_IMPORT.finditer(text):
        targets = [next(g for g in t.groups() if g is not None) for t in _CSS_TARGET.finditer(m.group(3))]
        if m.group(1) != "import":
            targets = targets[:1]  # `@use "x" with (...)`: only the first string names a module
        out += [_css_resolve(t.strip(), rel, group) - {rel} for t in targets]
    return out


_MAKE_INCLUDE = re.compile(r"^ *(?:-include|sinclude|include)[ \t]+([^\n]*)", re.M)


def makefile_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    # continuations joined first: make does it before it reads comments or directives
    text = re.sub(r"\\\r?\n", " ", decode_bytes(src))
    base = posixpath.dirname(rel)
    out = []
    for m in _MAKE_INCLUDE.finditer(text):
        operands = m.group(1).split("#", 1)[0]
        # a `$(call ...)` holds spaces: drop the whole expansion, with whatever it is glued to
        while True:
            operands, n = re.subn(r"\$[({][^(){}]*[)}]", "\x00", operands)
            if not n:
                break
        for name in operands.split():
            found: set[str] = set()
            if name.startswith("\x00/"):
                # `$(TOP)/dir/x.mk`: only make knows the variable, so the literal tail is matched (the shell rule)
                tail = posixpath.normpath(name[1:].lstrip("/"))
                if not re.search(r"[\x00$*?\[]", tail):
                    found = group.suffix(tail)
            elif "\x00" not in name and "$" not in name and not name.startswith("/"):
                if any(c in name for c in "*?["):
                    head, pat = posixpath.split(posixpath.normpath(posixpath.join(base, name)))
                    found = {f for f in group.by_dir.get(head, ()) if fnmatch.fnmatchcase(posixpath.basename(f), pat)}
                else:
                    found = group.exact(posixpath.join(base, name)) or group.suffix(posixpath.normpath(name))
            out.append(found - {rel})
    return out


_HTML_RESOURCE_RELS = frozenset(
    "stylesheet preload modulepreload prefetch icon apple-touch-icon manifest import".split()
)


def html_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    base = posixpath.dirname(rel)
    out = []
    for n in _walk(_ts_tree("html", src)):
        if n.type not in ("start_tag", "self_closing_tag"):
            continue
        tag, attrs = "", {}
        for c in n.children:
            if c.type == "tag_name":
                tag = _text(c, src).lower()
            elif c.type == "attribute":
                parts = {g.type: g for g in c.children}
                value = parts.get("quoted_attribute_value") or parts.get("attribute_value")
                if "attribute_name" in parts and value is not None:
                    attrs[_text(parts["attribute_name"], src).lower()] = _text(value, src).strip("\"'").strip()
        if tag == "script":
            spec = attrs.get("src")
        elif tag == "link" and _HTML_RESOURCE_RELS & set(attrs.get("rel", "").lower().split()):
            spec = attrs.get("href")
        else:
            continue
        if spec is None:
            continue
        spec = re.split(r"[?#]", spec, maxsplit=1)[0] if not spec.startswith(("{", "<")) else ""
        found: set[str] = set()
        if spec and not spec.startswith("//") and not re.match(r"[a-zA-Z][\w+.-]*:", spec) and "{{" not in spec:
            if spec.startswith("/"):
                tail = posixpath.normpath(spec).lstrip("/")
                found = group.exact(tail) or group.suffix(tail)
            else:
                found = group.exact(posixpath.join(base, spec))
        out.append(found - {rel})
    return out


_ADA_TOKEN = re.compile(r"--[^\n]*|\"(?:[^\"\n]|\"\")*\"|'.'")
_ADA_NAME = r"[A-Za-z]\w*(?:\s*\.\s*[A-Za-z]\w*)*"
_ADA_WITH = re.compile(
    rf"(?:\A|;)\s*(?:limited\s+)?(?:private\s+)?with\s+({_ADA_NAME}(?:\s*,\s*{_ADA_NAME})*)\s*(?=;)", re.I
)
_ADA_UNIT = re.compile(rf"^(?:private[ \t]+)?(?:package|procedure|function)\s+(body\s+)?({_ADA_NAME})", re.I | re.M)


def _ada_mask(text: str) -> str:
    """Comments, strings and character literals blanked (newlines kept)."""
    return _ADA_TOKEN.sub(lambda m: " " * len(m.group(0)), text)


def _ada_units(group: Group) -> dict[str, set[str]]:
    """Unit name (lower case) -> the files declaring it: specs, else (a subprogram with no spec) bodies."""
    if "ada" not in group._cache:
        specs: dict[str, set[str]] = {}
        bodies: dict[str, set[str]] = {}
        for f in sorted(group.files) if group.root is not None else []:
            if not f.lower().endswith((".ads", ".adb", ".ada")):
                continue
            try:
                text = _ada_mask(read_source(group.root / f).text)
            except OSError:
                continue
            for m in _ADA_UNIT.finditer(text):
                name = re.sub(r"\s", "", m.group(2)).lower()
                body = bool(m.group(1)) or f.lower().endswith(".adb")
                (bodies if body else specs).setdefault(name, set()).add(f)
        group._cache["ada"] = {**bodies, **specs}
    return group._cache["ada"]


def ada_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    units = _ada_units(group)
    out = []
    for m in _ADA_WITH.finditer(_ada_mask(decode_bytes(src))):
        for name in m.group(1).split(","):
            out.append(units.get(re.sub(r"\s", "", name).lower(), set()) - {rel})
    return out


# fsharp: comments blanked in the first pass, strings too in the second (`#load` needs its strings).
_FS_TOKEN = re.compile(
    r"""(?P<s>"{3}.*?(?:"{3}|\Z)|@"(?:[^"]|"")*"|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\\n])')|//[^\n]*|\(\*(?!\))""",
    re.S,
)
_FS_NAME = r"(?:``[^`\n]+``|[A-Za-z_][\w']*)(?:\.(?:``[^`\n]+``|[A-Za-z_][\w']*))*"
_FS_ACCESS = r"(?:(?:rec|internal|private|public)[ \t]+)*"
_FS_ATTR = r"(?:\[<[^\n]*?>\][ \t]*)*"
_FS_DECL = re.compile(
    rf"^([ \t]*){_FS_ATTR}(namespace|module|type|and)[ \t]+{_FS_ATTR}{_FS_ACCESS}({_FS_NAME})([ \t]*=)?", re.M
)
_FS_OPEN = re.compile(rf"^[ \t]*open[ \t]+(type[ \t]+)?(?:global\.)?({_FS_NAME})", re.M)
_FS_LOAD = re.compile(r"^[ \t]*#load[ \t]+((?:@?\"[^\"\n]*\"[ \t]*)+)", re.M)


def _fs_mask(text: str, strings: bool) -> str:
    """Comments (nested `(* *)` too) blanked, and string literals when `strings`; newlines kept."""
    out, pos = [], 0
    while m := _FS_TOKEN.search(text, pos):
        start, end = m.span()
        if m.group() == "(*":
            depth = 1
            for d in re.compile(r"\(\*|\*\)").finditer(text, end):
                depth += 1 if d.group() == "(*" else -1
                end = d.end()
                if not depth:
                    break
            else:
                end = len(text)
        keep = m.group("s") is not None and not strings
        chunk = text[start:end]
        out += [text[pos:start], chunk if keep else re.sub(r"[^\n]", " ", chunk)]
        pos = end
    return "".join(out) + text[pos:]


def _fs_declared(text: str) -> tuple[set[str], set[str], set[str]]:
    """(modules, types, namespaces) one masked file declares, fully qualified; nesting is by indentation."""
    modules: set[str] = set()
    types: set[str] = set()
    spaces: set[str] = set()
    top = ""
    stack: list[tuple[int, str]] = []
    for m in _FS_DECL.finditer(text):
        indent, kind, name, equals = len(m.group(1)), m.group(2), m.group(3).replace("`", ""), m.group(4)
        if kind == "namespace":
            top, stack = "" if name == "global" else name, []
            spaces.add(top)
            continue
        while stack and stack[-1][0] >= indent:
            stack.pop()
        outer = stack[-1][1] if stack else top
        full = f"{outer}.{name}" if outer else name
        if kind != "module":
            types.add(full)
        elif equals:
            if text[m.end() :].split("\n", 1)[0].strip():
                continue  # `module A = B.C` abbreviates a module, it declares none
            modules.add(full)
            stack.append((indent, full))
        else:  # the file's own top-level module
            modules.add(full)
            top, stack = full, []
    return modules, types, spaces


def _fs_index(group: Group) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    if "fsharp" not in group._cache:
        modules: dict[str, set[str]] = collections.defaultdict(set)
        types: dict[str, set[str]] = collections.defaultdict(set)
        for f in sorted(group.files) if group.root is not None else []:
            if not f.lower().endswith((".fs", ".fsi", ".fsx")):
                continue
            try:
                found = _fs_declared(_fs_mask(read_source(group.root / f).text, True))
            except OSError:
                continue
            for name in found[0]:
                modules[name].add(f)
            for name in found[1]:
                types[name].add(f)
        group._cache["fsharp"] = (modules, types)
    return group._cache["fsharp"]


def fsharp_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    modules, types = _fs_index(group)
    text = decode_bytes(src)
    code = _fs_mask(text, True)
    enclosing = set()
    for name in set().union(*_fs_declared(code)[::2]):  # its modules and namespaces
        parts = name.split(".")
        enclosing |= {".".join(parts[:i]) for i in range(1, len(parts) + 1)}
    out = []
    opened: list[str] = []
    for m in _FS_OPEN.finditer(code):
        name = m.group(2).replace("`", "")
        index = types if m.group(1) else modules
        found: set[str] = set()
        for prefix in ["", *sorted(enclosing), *opened]:
            found |= index.get(f"{prefix}.{name}" if prefix else name, set())
        opened.append(name)
        out.append(found - {rel})
    loads = _fs_mask(text, False)
    for m in _FS_LOAD.finditer(loads):
        if code[m.start() : m.end()].lstrip().startswith("#load"):  # not a line of a multi-line string
            for spec in re.findall(r'"([^"\n]*)"', m.group(1)):
                out.append(group.exact(posixpath.join(posixpath.dirname(rel), spec.replace("\\", "/"))) - {rel})
    return out


_SCM_TOKEN = re.compile(
    r"""(?P<comment>;[^\n]*)|(?P<block>\#\|)|(?P<datum>\#;)|(?P<string>"(?:\\.|[^"\\])*"?)|(?P<char>\#\\(?:\w+|.))
    |(?P<open>\#?[(\[])|(?P<close>[)\]])|(?P<quote>\#?['`]|,@?)|(?P<atom>[^\s()\[\]";'`,]+)""",
    re.S | re.X,
)
_SCM_BLOCK = re.compile(r"\#\||\|\#")


class _ScmString(str):
    """A string literal, told apart from a symbol."""


def _scm_read(text: str) -> list[Any]:
    """The file's forms as nested lists, without recursion. Comments and `#;` data are dropped;
    a quoted datum becomes ["quote", datum] and a vector is quoted data too."""
    stack: list[list[Any]] = [[]]
    wraps: list[list[str]] = [[]]  # per open list: the quote / `#;` prefixes waiting for their datum
    pos = 0

    def add(item: Any) -> None:
        while wraps[-1]:
            if wraps[-1].pop() == "#;":
                return
            item = ["quote", item]
        stack[-1].append(item)

    while m := _SCM_TOKEN.search(text, pos):
        kind, token, pos = m.lastgroup, m.group(), m.end()
        if kind == "block":
            depth = 1
            for d in _SCM_BLOCK.finditer(text, pos):
                depth += 1 if d.group() == "#|" else -1
                pos = d.end()
                if not depth:
                    break
            else:
                break
        elif kind == "datum":
            wraps[-1].append("#;")
        elif kind == "quote":
            wraps[-1].append("'")
        elif kind == "open":
            if token.startswith("#"):
                wraps[-1].append("'")
            stack.append([])
            wraps.append([])
        elif kind == "close":
            if len(stack) > 1:
                done = stack.pop()
                wraps.pop()
                add(done)
        elif kind == "string":
            add(_ScmString(token[1:].removesuffix('"')))
        elif kind != "comment":
            add(token)
    while len(stack) > 1:  # an unclosed form keeps what it holds
        done = stack.pop()
        wraps.pop()
        add(done)
    return stack[0]


def _scm_forms(forms: list[Any]) -> Iterable[list[Any]]:
    """Every list outside quoted data, in source order."""
    todo = list(reversed(forms))
    while todo:
        form = todo.pop()
        if isinstance(form, list) and form and form[0] not in ("quote", "quasiquote"):
            yield form
            todo.extend(reversed(form))


def _scm_name(form: Any) -> str:
    """`(scheme base)` / `(srfi 1)` / `(rnrs (6))` -> its parts joined; "" when it is no library name."""
    if not isinstance(form, list):
        return ""
    parts = [x for x in form if not isinstance(x, list)]
    ok = parts and all(type(x) is str and not x.startswith(("#:", ":")) for x in parts)
    return " ".join(parts) if ok else ""


def _scm_declared(forms: list[Any]) -> Iterable[str]:
    for form in _scm_forms(forms):
        # `(library (srfi 151))` with nothing after the name is a `cond-expand` requirement, not a declaration
        if form[0] == "library" and len(form) < 3:
            continue
        if form[0] in ("define-library", "library", "define-module") and len(form) > 1:
            if name := _scm_name(form[1]):
                yield name


def _scm_libraries(group: Group) -> dict[str, set[str]]:
    if "scheme" not in group._cache:
        libs: dict[str, set[str]] = collections.defaultdict(set)
        for f in sorted(group.files) if group.root is not None else []:
            if not f.lower().endswith((".scm", ".ss", ".rkt", ".sch", ".sld", ".sls", ".sps")):
                continue
            try:
                forms = _scm_read(read_source(group.root / f).text)
            except OSError:
                continue
            for name in _scm_declared(forms):
                libs[name].add(f)
        group._cache["scheme"] = libs
    return group._cache["scheme"]


def _scm_set_name(spec: Any) -> str:
    """The library an R7RS / R6RS import set names, through its wrappers."""
    while isinstance(spec, list) and len(spec) > 1 and spec[0] in ("only", "except", "prefix", "rename", "for"):
        spec = spec[1]
    if isinstance(spec, list) and len(spec) == 2 and spec[0] == "library":
        spec = spec[1]
    return _scm_name(spec)


def _scm_module_name(spec: Any) -> str:
    """A Guile module spec: `(a b)`, or `((a b) #:select (x))`."""
    if isinstance(spec, list) and spec and isinstance(spec[0], list):
        spec = spec[0]
    return _scm_name(spec)


def scheme_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    libs = _scm_libraries(group)
    base = posixpath.dirname(rel)
    names: list[str] = []
    paths: list[str] = []
    for form in _scm_forms(_scm_read(decode_bytes(src))):
        head, args = form[0], form[1:]
        if head == "import":
            names += [_scm_set_name(a) for a in args]
        elif head == "use-modules":
            names += [_scm_module_name(a) for a in args]
        elif head == "define-module":
            names += [_scm_module_name(b) for a, b in zip(args, args[1:], strict=False) if a == "#:use-module"]
        elif head in ("include", "include-ci", "include-library-declarations", "load"):
            paths += [a for a in args if isinstance(a, _ScmString)]
        elif head == "require":
            todo = list(args)
            while todo:
                a = todo.pop(0)
                if isinstance(a, _ScmString):
                    paths.append(a)
                elif isinstance(a, list) and a and a[0] not in ("quote", "planet", "lib"):
                    todo += a[1:]
    out = [libs.get(n, set()) - {rel} for n in names if n]
    out += [group.exact(posixpath.join(base, p)) - {rel} for p in paths]
    return out


# sqlite: comments blanked, strings kept (a file name is one). A dot-command line is the shell's, not SQL,
# so `--csv` there is an option and not a comment.
_SQL_TOKEN = re.compile(r"""^\.[^\n]*|'(?:[^']|'')*'|"[^"\n]*"|(?P<comment>--[^\n]*|/\*.*?(?:\*/|\Z))""", re.S | re.M)
_SQL_DOT = re.compile(r"""^\.(?:read|load|import)((?:[ \t]+--?\w+)*)[ \t]+("[^"\n]*"|'[^'\n]*'|[^\s'"|][^\s]*)""", re.M)
_SQL_CALL = re.compile(r"""\b(?:ATTACH\s+(?:DATABASE\s+)?|load_extension\s*\(\s*)('[^'\n]*'|"[^"\n]*")""", re.I)


def sqlite_imports(src: bytes, rel: str, group: Group) -> list[set[str]]:
    code = _SQL_TOKEN.sub(
        lambda m: re.sub(r"[^\n]", " ", m.group()) if m.group("comment") else m.group(), decode_bytes(src)
    )
    literals = [m.span() for m in _SQL_TOKEN.finditer(code)]

    def inside(at: int) -> bool:
        return any(a < at < b for a, b in literals)

    specs = [m.group(2) for m in _SQL_DOT.finditer(code) if not inside(m.start())]
    specs += [m.group(1) for m in _SQL_CALL.finditer(code) if not inside(m.start())]
    out = []
    for spec in specs:
        spec = spec.strip("'\"").replace("\\", "/")
        found: set[str] = set()
        directory = posixpath.dirname(rel)
        while spec and not spec.startswith("/"):
            found = group.exact(posixpath.join(directory, spec))
            if found or not directory:
                break
            directory = posixpath.dirname(directory)
        out.append(found - {rel})
    return out


EXTRACTORS: dict[str, Callable[[bytes, str, Group], list[set[str]]]] = {
    "python": python_imports,
    "go": go_imports,
    "c": c_imports("c"),
    "cpp": c_imports("cpp"),
    "java": java_imports,
    "javascript": js_imports("javascript"),
    "typescript": js_imports("typescript"),
    "lua": lua_imports,
    "php": php_imports,
    "zig": zig_imports,
    "ruby": ruby_imports,
    "rust": rust_imports,
    "perl": perl_imports,
    "objective-c": c_imports("objc"),
    "dart": dart_imports,
    "kotlin": kotlin_imports,
    "scala": scala_imports,
    "haskell": haskell_imports,
    "shell": shell_imports,
    "solidity": solidity_imports,
    "csharp": csharp_imports,
    "swift": swift_imports,
    "powershell": powershell_imports,
    "tcl": tcl_imports,
    "groovy": groovy_imports,
    "fortran": fortran_imports,
    "matlab": matlab_imports,
    "elixir": elixir_imports,
    "erlang": erlang_imports,
    "ocaml": ocaml_imports,
    "julia": julia_imports,
    "nim": nim_imports,
    "hcl": hcl_imports,
    "r": r_imports,
    "crystal": crystal_imports,
    "css": css_imports,
    "makefile": makefile_imports,
    "html": html_imports,
    "ada": ada_imports,
    "fsharp": fsharp_imports,
    "scheme": scheme_imports,
    "embedded_python": python_imports,
    "sqlite": sqlite_imports,
}


# ----------------------------------------------------------------------------- engine side

_SCAN = (
    "import sys, gitgalaxy\n"
    "from pathlib import Path\n"
    "root = Path(sys.argv[1]).resolve()\n"
    "if Path(gitgalaxy.__file__).resolve().parents[1] != root:\n"
    "    raise SystemExit(f'engine import resolved to {gitgalaxy.__file__}, not {root}')\n"
    "from gitgalaxy.galaxyscope import main\n"
    "sys.argv = ['galaxyscope', sys.argv[2], '--output', sys.argv[3], '--db-only']\n"
    "main()\n"
)


def scan_group(group_dir: Path, out_dir: Path) -> tuple[dict[str, str], set[tuple[str, str]], dict[str, list[str]]]:
    """(file path -> engine language, {(src, dst) import edges}, file path -> raw import tokens)
    for one group, scanned in a subprocess pinned to THIS checkout (the console-script trap)."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env.update(PYTHONPATH=str(REPO_ROOT), GITGALAXY_DISABLE_GIT_HISTORY="1")
    env.setdefault("GALAXYSCOPE_MAX_WORKERS", "1")  # scan_group runs --jobs at a time: no pool inside (#4896)
    out_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [sys.executable, "-c", _SCAN, str(REPO_ROOT), str(group_dir), str(out_dir / "g.json")],
        env=env,
        capture_output=True,
        text=True,
    )
    dbs = list(out_dir.glob("*_master.db"))
    if proc.returncode != 0 or not dbs:
        raise RuntimeError(f"scan of {group_dir} failed ({proc.returncode}): {proc.stderr[-800:]}")
    conn = sqlite3.connect(dbs[0])
    try:
        langs = {p: str(lang or "").lower() for p, lang in conn.execute("SELECT file_path, language FROM file_data")}
        ids = {i: p for i, p in conn.execute("SELECT id, file_path FROM file_data")}
        edges = {
            (ids[s], ids[d])
            for s, d in conn.execute("SELECT src_file_id, dst_file_id FROM edge_data WHERE edge_kind = 'import'")
            if s in ids and d in ids and s != d
        }
        raw = {p: _tokens(t) for p, t in conn.execute("SELECT file_path, raw_imports FROM file_data")}
    finally:
        conn.close()
    return langs, edges, raw


def _tokens(raw: str | None) -> list[str]:
    """The file's pre-resolution import tokens (#3220), flattened to strings."""
    try:
        items = json.loads(raw or "[]")
    except ValueError:
        return []
    return [str(x[0] if isinstance(x, list) and x else x) for x in items]


# ----------------------------------------------------------------------------- disagreement causes


def _stem(path: str) -> str:
    """`src/a/Foo.test.ts` -> `foo`: the bare name a token would spell."""
    return path.rsplit("/", 1)[-1].split(".", 1)[0].lower()


def _token_tail(token: str) -> str:
    """The last name a raw import token spells: `a.b.Foo` / `../foo.js` / `A\\B` / `pkg:x/y.dart` -> its stem."""
    t = token.strip().strip("'\"<>")
    for sep in ("\\", "::", ":"):
        t = t.replace(sep, "/")
    t = t.rstrip("/").rsplit("/", 1)[-1]
    parts = [p for p in t.split(".") if p]
    # `a.b.Foo` / `..a.foo` name Foo / foo; `foo.js` / `foo.h` name foo -- a source-file suffix.
    if len(parts) > 1 and parts[-1].lower() in _SOURCE_SUFFIXES:
        parts = parts[:-1]
    return (parts[-1] if parts else t).lower()


_SOURCE_SUFFIXES = frozenset(
    "py pyi js mjs cjs jsx ts tsx mts cts h hh hpp hxx c cc cpp cxx m mm rb rs go php lua pl pm "
    "dart kt kts scala hs sh bash sol zig java json cr css scss less sass mk ads adb ada html fsx scm sld rkt".split()
)


def _names_declaration_in(token: str, path: str) -> bool:
    """A dotted import of a DECLARATION (`com.x.metadata.isPrimary`, kotlin/scala/java) whose
    package path is the target file's directory: captured, but the name is not the file's. The
    name may be a member of a nested declaration (`io.circe.DecodingFailure.Reason.X`, whose
    DecodingFailure lives in io/circe/Error.scala), or the package itself (`import io.circe.jawn`,
    whose own file is io/circe/jawn/package.scala) -- captured too, not a capture miss (#3799)."""
    parts = [p for p in token.strip().split(".") if p and p not in ("_", "*")]
    dirs = path.rsplit("/", 1)[0].split("/") if "/" in path else []
    for k in range(len(parts), max(2, len(parts) - 3) - 1, -1):
        package = parts[:k]
        # below the token's own length, only a dotted name's owner chain (Upper-case) is cut away
        if k < len(parts) - 1 and not parts[k][:1].isupper():
            break
        if len(dirs) >= len(package) and dirs[-len(package) :] == package:
            return True
    return False


_TEST_PATH = re.compile(r"(^|/)(tests?|spec|__tests__|testdata|fixtures?)(/|$)|[._-](test|spec)\.", re.I)


def import_cause(kind: str, truth: set[str], union: set[str], tokens: list[str], has_edges: bool) -> str:
    """Why one side has this import and the other does not, by LAYER: capture (no engine
    token), resolution (a token, but no edge or the wrong file), or the truth side (a
    multi-file answer, or no import the parser can see). Leads, not verdicts.

    kind "fn": `truth` is one import statement's resolvable file set the engine hit none of.
    kind "fp": `truth` is {the engine's wrong target}; `union` is every file the parser
    resolved for that importer."""
    tails = {_token_tail(t) for t in tokens}
    if kind == "fn":
        if len(truth) > 1:
            return "fn:truth-names-several-files"
        if any(_stem(p) in tails for p in truth):
            return "fn:token-unresolved"
        if any(_names_declaration_in(t, p) for t in tokens for p in truth):
            return "fn:declaration-unresolved"
        return "fn:capture-missed" if has_edges or tokens else "fn:capture-none-in-file"
    (dst,) = truth
    if not union:
        return "fp:truth-sees-no-import-in-file"
    if _stem(dst) in {_stem(p) for p in union}:
        return "fp:same-name-other-path"
    if _TEST_PATH.search(dst):
        return "fp:target-is-test-file"
    return "fp:target-not-imported"


# The build, not the source, says which file is meant: the contract draws no edge and the truth has none to offer.
UNDECIDED_CAUSE = "fn:several-files-no-path-pick"


def ada_several_files_cause(importer: str, truth: set[str]) -> str:
    """Split Ada's several-file answers (#3799): one unit name declared in several directories, of which a
    build compiles one (its .gpr Source_Dirs). The importer's path picks it when exactly one candidate is in
    the importer's own directory, or the candidates are parallel trees differing in exactly one directory and
    exactly one of those directory names is on the importer's path (contract C8's shape). Otherwise nothing in
    the path picks, and the contract draws no edge (#261)."""
    here = posixpath.dirname(importer)
    if sum(posixpath.dirname(p) == here for p in truth) == 1:
        return "fn:several-files-path-picks-one"
    split = [p.split("/")[:-1] for p in truth]
    if len({len(parts) for parts in split}) == 1:
        differ = [i for i in range(len(split[0])) if len({parts[i] for parts in split}) > 1]
        on_path = set(here.split("/"))
        if len(differ) == 1 and sum(parts[differ[0]] in on_path for parts in split) == 1:
            return "fn:several-files-path-picks-one"
    return UNDECIDED_CAUSE


def import_shape(token: str | None) -> str:
    """The syntactic shape a raw import token is spelled in (#3641 step 1), not what it names."""
    if not token or not token.strip():
        return "no-token"
    t = token.strip().strip("'\"<>`")
    if t.startswith(("./", "../", ".\\", "..\\")) or t in (".", ".."):
        return "relative-path"
    if "::" in t or "\\" in t or t.startswith(("pkg:", "package:")):
        return "scoped-name"
    if "/" in t:
        return "path-with-dirs"
    if t.startswith(".") or "." in t.rstrip("."):
        return "dotted-module"
    return "bare-name"


def import_family(cause: str, truth: set[str], tokens: list[str]) -> str:
    """`import_cause` label + the shape of the token that spells the missed/wrong file, e.g.
    `fn:token-unresolved/relative-path`. A token matches a file when its tail is the file's stem;
    no match (or no token) is `no-token`."""
    stems = {_stem(p) for p in truth}
    for tok in tokens:
        if _token_tail(tok) in stems:
            return f"{cause}/{import_shape(tok)}"
    return f"{cause}/no-token"


# ----------------------------------------------------------------------------- scoring


HUB_K = 10


def _go_package(path: str) -> str:
    return posixpath.dirname(path) or "."


def _ocaml_module(path: str) -> str:
    return path.removesuffix(".mli").removesuffix(".ml")


# Languages whose import names a unit made of several files: (what the unit is called, file -> unit).
# The engine draws one edge to a representative file of the unit (contract C7, `core/go_modules.py`) and
# the parser truth names every file of it. Both are right, so on a FILE graph the truth's rank is spread
# over the unit's files while the engine's sits on one, and the hubs disagree with every edge correct.
# Hubs are therefore ranked over units. A set that is several CANDIDATES (Ada build variants, a Fortran
# module declared twice) is not a unit and stays per file: score_group settles it on the file the engine linked.
HUB_UNITS: dict[str, tuple[str, Callable[[str], str]]] = {
    "go": ("packages", _go_package),
    "ocaml": ("modules", _ocaml_module),
}


def _ranks(edges: set[tuple[str, str]], nodes: list[str]) -> dict[str, float] | None:
    """File -> rank (1 = top PageRank, ties averaged) from the engine's own pagerank, or None."""
    try:
        scores = pagerank(GraphIndex(nodes, ((s, d, 1.0) for s, d in sorted(edges))))
    except RuntimeError:  # did not converge
        return None
    order = sorted(range(len(nodes)), key=lambda i: (-scores[i], nodes[i]))
    ranks: dict[str, float] = {}
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        for x in order[i : j + 1]:
            ranks[nodes[x]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def _top(ranks: dict[str, float], k: int) -> list[str]:
    return sorted(ranks, key=lambda n: (ranks[n], n))[:k]


def _average_ranks(values: list[float]) -> list[float]:
    """1 = smallest, ties averaged."""
    order = sorted(values)
    return [order.index(v) + (order.count(v) + 1) / 2 for v in values]


def _spearman(a: list[float], b: list[float]) -> float | None:
    """Spearman's rho: both lists are ranked within the sample first. Correlating whole-graph ranks as they
    are is Pearson's r, and one file at rank 48 then outweighs nine hubs in the same order."""
    a, b = _average_ranks(a), _average_ranks(b)
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if not va or not vb:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b, strict=True)) / (va * vb) ** 0.5


def hub_agreement(
    engine_edges: set[tuple[str, str]],
    truth_edges: set[tuple[str, str]],
    nodes: Iterable[str],
    k: int = HUB_K,
    lang: str = "",
) -> dict[str, Any] | None:
    """Do the engine's top-k PageRank files match the top-k on the parser-truth graph (#3797)?

    Both graphs share one node set (the group's files of the language); edges are distinct pairs of
    weight 1.0 with both ends in it. `overlap_at_k` = |top-k & top-k| / k; `spearman` is the rank
    correlation over the union of the two top-k sets, ranked within that union. None when the group
    has fewer than k files, no truth edges, or a graph's PageRank does not converge.
    A `lang` in HUB_UNITS is ranked over its units instead of files, on both graphs; an edge inside
    one unit is dropped."""
    have = set(nodes)
    unit = HUB_UNITS[lang][1] if lang in HUB_UNITS else str
    names = sorted({unit(p) for p in have})

    def project(edges: set[tuple[str, str]]) -> set[tuple[str, str]]:
        kept = {(unit(s), unit(d)) for s, d in edges if s in have and d in have}
        return {(s, d) for s, d in kept if s != d}

    eng, tru = project(engine_edges), project(truth_edges)
    if len(names) < k or not tru:
        return None
    re, rt = _ranks(eng, names), _ranks(tru, names)
    if re is None or rt is None:
        return None
    te, tt = _top(re, k), _top(rt, k)
    union = sorted(set(te) | set(tt))
    rho = _spearman([re[n] for n in union], [rt[n] for n in union])
    return {
        "overlap_at_k": len(set(te) & set(tt)) / k,
        "spearman": None if rho is None else round(rho, 4),
        "k": k,
        "n": len(names),
    }


def score_group(
    group_dir: Path,
    langs: dict[str, str],
    edges: set[tuple[str, str]],
    wanted: tuple[str, ...],
    raw: dict[str, list[str]] | None = None,
) -> dict[str, dict[str, Any]]:
    group = Group(langs, group_dir)
    per: dict[str, dict[str, Any]] = collections.defaultdict(
        lambda: {
            "files": 0,
            "imports": 0,
            "found": 0,
            "edges": 0,
            "correct": 0,
            "fp": [],
            "fn": [],
            "causes": [],
            "shapes": [],
        }
    )
    out_edges: dict[str, set[str]] = collections.defaultdict(set)
    for s, d in edges:
        out_edges[s].add(d)
    truth_edges: dict[str, set[tuple[str, str]]] = collections.defaultdict(set)
    for rel, lang in langs.items():
        if lang not in wanted or lang not in EXTRACTORS:
            continue
        try:
            src = (group_dir / rel).read_bytes()
            sets = [t - {rel} for t in EXTRACTORS[lang](src, rel, group)]
        except (OSError, RecursionError):
            continue
        r = per[lang]
        r["files"] += 1
        resolvable = [t for t in sets if t]
        mine = out_edges.get(rel, set())
        tokens = (raw or {}).get(rel, [])
        union = set().union(*resolvable) if resolvable else set()
        for t in resolvable:
            r["imports"] += 1
            if mine & t:
                r["found"] += 1
                # Any file of the set is a right answer, here as in precision and recall. An edge to every
                # candidate would move PageRank to files the engine was right not to link.
                truth_edges[lang] |= {(rel, d) for d in mine & t}
            else:
                edge = f"{rel} -> {sorted(t)[0]}" + (f" (+{len(t) - 1})" if len(t) > 1 else "")
                r["fn"].append(edge)
                cause = import_cause("fn", t, union, tokens, bool(mine))
                if lang == "ada" and cause == "fn:truth-names-several-files":
                    cause = ada_several_files_cause(rel, t)
                if cause != UNDECIDED_CAUSE:  # a miss counts against the hubs, on every file it could mean
                    truth_edges[lang] |= {(rel, d) for d in t}
                r["causes"].append((cause, rel, edge))
                r["shapes"].append(import_family(cause, t, tokens))
        for d in mine:
            r["edges"] += 1
            if d in union:
                r["correct"] += 1
            else:
                r["fp"].append(f"{rel} -> {d}")
                cause = import_cause("fp", {d}, union, tokens, True)
                r["causes"].append((cause, rel, f"{rel} -> {d}"))
                r["shapes"].append(import_family(cause, {d}, tokens))
    for lang, r in per.items():
        hubs = hub_agreement(edges, truth_edges[lang], [p for p, lg in langs.items() if lg == lang], lang=lang)
        if hubs:
            r["hubs"] = hubs
    return per


def load_manifest() -> list[dict[str, str]]:
    return list(json.loads(MANIFEST.read_text())["repos"])


def repo_dir(corpus: Path, entry: dict[str, str]) -> Path:
    return corpus / entry["repo"].replace("/", "__")


def fetch(corpus: Path, entries: list[dict[str, str]]) -> None:
    """Clone each pinned repo shallow at its commit (idempotent)."""
    for e in entries:
        d = repo_dir(corpus, e)
        head = subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True)
        if head.returncode == 0 and head.stdout.strip() == e["commit"]:
            continue
        d.mkdir(parents=True, exist_ok=True)
        for cmd in (
            ["git", "-C", str(d), "init", "-q"],
            ["git", "-C", str(d), "fetch", "-q", "--depth", "1", f"https://github.com/{e['repo']}.git", e["commit"]],
            ["git", "-C", str(d), "checkout", "-q", "--force", "FETCH_HEAD"],
        ):
            subprocess.run(cmd, check=True)
        print(f"import_graph_accuracy: fetched {e['repo']}@{e['commit'][:12]}")


def measure(
    corpus: Path, langs: tuple[str, ...], jobs: int, samples: int, buckets: int = 0
) -> dict[str, dict[str, Any]]:
    # an entry with "import_graph": false is pinned for its call-graph lane only (composer, #8161)
    entries = [e for e in load_manifest() if e["language"] in langs and e.get("import_graph", True)]
    missing = [e["repo"] for e in entries if not (repo_dir(corpus, e) / ".git").is_dir()]
    if missing:
        raise SystemExit(f"import_graph_accuracy: not fetched: {missing} -- run with --fetch")
    totals: dict[str, dict[str, Any]] = {}
    with tempfile.TemporaryDirectory() as tmp:

        def run(e: dict[str, str]) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
            d = repo_dir(corpus, e)
            file_langs, edges, raw = scan_group(d, Path(tmp) / d.name)
            return e, score_group(d, file_langs, edges, (e["language"],), raw)

        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            for e, per in pool.map(run, entries):
                lang = e["language"]
                r = per.get(lang)
                if not r:
                    continue
                t = totals.setdefault(
                    lang,
                    {
                        "repos": [],
                        "files": 0,
                        "imports": 0,
                        "found": 0,
                        "edges": 0,
                        "correct": 0,
                        "fp": [],
                        "fn": [],
                        "causes": [],
                        "shapes": [],
                        "hubs": [],
                    },
                )
                t["repos"].append(e["repo"])
                if r.get("hubs"):
                    t["hubs"].append(r["hubs"])
                for k in ("files", "imports", "found", "edges", "correct"):
                    t[k] += r[k]
                name = e["repo"].split("/")[1]
                t["fp"] += [f"{name}/{x}" for x in r["fp"]]
                t["fn"] += [f"{name}/{x}" for x in r["fn"]]
                t["causes"] += [(c, f"{name}/{rel}", f"{name}/{edge}") for c, rel, edge in r["causes"]]
                t["shapes"] += r["shapes"]
    results = {}
    for lang in langs:
        t = totals.get(lang)
        if not t:
            continue
        results[lang] = {
            "repos": ", ".join(sorted(t["repos"])),
            "files": t["files"],
            "imports": t["imports"],
            "engine_edges": t["edges"],
            "precision_pct": round(100 * t["correct"] / t["edges"], 1) if t["edges"] else None,
            "recall_pct": round(100 * t["found"] / t["imports"], 1) if t["imports"] else None,
            "fp": t["edges"] - t["correct"],
            "fn": t["imports"] - t["found"],
            "sample_fp": sorted(t["fp"])[:samples],
            "sample_fn": sorted(t["fn"])[:samples],
            "correct": t["correct"],
            "found": t["found"],
            **_hub_means(t["hubs"], lang),
        }
        if buckets:
            counts = collections.Counter(c for c, _, _ in t["causes"])
            examples: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
            for c, rel, edge in sorted(t["causes"]):
                if len(examples[c]) < buckets:
                    examples[c].append({"file_path": rel, "name": edge, "line": None, "text": ""})
            results[lang]["top_causes"] = [
                {"cause": c, "count": k, "examples": examples[c]} for c, k in counts.most_common()
            ]
            results[lang]["top_families"] = [
                {"cause": c, "count": k} for c, k in collections.Counter(t["shapes"]).most_common()
            ]
    return results


def _hub_means(hubs: list[dict[str, Any]], lang: str = "") -> dict[str, Any]:
    """Language-level hub agreement: the mean over repos that have one (PageRank does not pool
    across repos). Absent when no repo qualified, so older baselines and exact-equality stay valid."""
    if not hubs:
        return {}
    rhos = [h["spearman"] for h in hubs if h["spearman"] is not None]
    out: dict[str, Any] = {
        "hub_overlap_at_10": round(sum(h["overlap_at_k"] for h in hubs) / len(hubs), 3),
        "hub_repos": len(hubs),
    }
    if rhos:
        out["hub_spearman"] = round(sum(rhos) / len(rhos), 3)
    if lang in HUB_UNITS:
        out["hub_unit"] = HUB_UNITS[lang][0]
    return out


def render(results: dict[str, dict[str, Any]]) -> str:
    def pct(v: float | None) -> str:
        return "n/a" if v is None else f"{v}%"

    def num(v: float | None) -> str:
        return "n/a" if v is None else f"{v:.2f}"

    lines = [
        "| language | repos | files | resolvable imports | engine edges | precision | recall | FP | FN | hub overlap@10 | hub Spearman |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for lang, r in results.items():
        lines.append(
            f"| {lang} | {r['repos']} | {r['files']} | {r['imports']} | {r['engine_edges']} | "
            f"{pct(r['precision_pct'])} | {pct(r['recall_pct'])} | {r['fp']} | {r['fn']} | "
            f"{num(r.get('hub_overlap_at_10'))} | {num(r.get('hub_spearman'))} |"
        )
    return "\n".join(lines)


def regressions(results: dict[str, dict[str, Any]], baseline: dict[str, dict[str, Any]]) -> list[str]:
    out = []
    for lang, base in baseline.items():
        cur = results.get(lang)
        if cur is None:
            out.append(f"{lang}: no longer measured (baseline had {base['imports']} resolvable imports)")
            continue
        if max(base.get("imports") or 0, base.get("engine_edges") or 0) < MIN_GATED_IMPORTS:
            continue
        out.extend(
            f"{lang}: {metric} {base[metric]} -> {cur.get(metric)}"
            for metric in ("precision_pct", "recall_pct")
            if base.get(metric) is not None and (cur.get(metric) or 0.0) < base[metric] - TOLERANCE_PP
        )
    return out + gl.family_regressions(results, baseline, COUNTS, TOLERANCE_PP)


def hub_drift(results: dict[str, dict[str, Any]], baseline: dict[str, dict[str, Any]]) -> list[str]:
    """Hub figures that no longer match the committed ones. They are charted but not gated, so without this
    note an engine fix leaves the chart on the old number (Groovy read 60% for weeks at a real 90%)."""
    return [
        f"{lang}: {key} {base.get(key)} -> {results[lang].get(key)}"
        for lang, base in baseline.items()
        if lang in results
        for key in ("hub_overlap_at_10", "hub_spearman")
        if base.get(key) != results[lang].get(key)
    ]


# The ledger plumbing is shared with call_graph_accuracy.py (graph_ledger.py, #3641):
# precision = correct edges / engine edges, recall = found imports / resolvable imports.
COUNTS = ("correct", "fp", "found", "fn")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("languages", nargs="*", help=f"default: {' '.join(LANGS)}")
    ap.add_argument("--samples", type=int, default=0, help="print N example FP/FN per language")
    ap.add_argument("--buckets", type=int, default=0, help="classify every FP/FN by cause, N examples each")
    ap.add_argument(
        "--ledger", action="store_true", help="merge the discrepancy shapes into the graph comparison ledger"
    )
    ap.add_argument("--jobs", type=int, default=max(1, min(8, (os.cpu_count() or 2))))
    ap.add_argument("--ci", action="store_true", help="fail on a drop beyond the baseline tolerance")
    ap.add_argument("--regenerate", action="store_true", help="rewrite the committed baseline")
    ap.add_argument("--fetch", action="store_true", help="clone the pinned repos first (idempotent)")
    ap.add_argument("--fetch-only", action="store_true", help="clone the pinned repos and stop")
    ap.add_argument("--json", metavar="PATH")
    ap.add_argument("--summary", metavar="PATH", help="append the markdown table here (e.g. $GITHUB_STEP_SUMMARY)")
    a = ap.parse_args(argv)
    langs = tuple(a.languages) or LANGS
    unknown = [lang for lang in langs if lang not in EXTRACTORS]
    if unknown:
        print(f"import_graph_accuracy: no parser rule for {unknown}")
        return 2
    if a.fetch or a.fetch_only:
        fetch(CORPUS, [e for e in load_manifest() if e["language"] in langs])
        if a.fetch_only:
            return 0
    buckets = max(a.buckets, gl.LEDGER_EXAMPLES) if a.ledger else a.buckets
    # The family gate and the baseline's `families` need the bucketer even when no report was asked for.
    results = measure(CORPUS, langs, a.jobs, a.samples, buckets or int(a.ci or a.regenerate))
    table = render(results)
    print(table)
    if buckets:
        print(gl.render_causes(results, COUNTS))
        print(gl.render_families(results, COUNTS))
        if a.ledger:
            if a.languages:
                print("import_graph_accuracy: --ledger merges every language; run it without a language list")
                return 2
            gl.merge(results, "import")
            print(f"\nimport_graph_accuracy: shapes merged into {gl.LEDGER.relative_to(REPO_ROOT)}")
        print("\n" + gl.render_validated(results, gl.validated(results, "import", COUNTS)))
    if a.samples:
        for lang, r in results.items():
            print(f"\n{lang}\n  FP: {r['sample_fp']}\n  FN: {r['sample_fn']}")
    if a.summary:
        with open(a.summary, "a", encoding="utf-8") as fh:
            fh.write("### Import-graph accuracy (engine import edges vs parser imports)\n\n" + table + "\n\n")
    if a.json:
        Path(a.json).write_text(json.dumps(results, indent=2) + "\n")
    # #2682: an audit that measured nothing must not pass.
    measured = [lang for lang, r in results.items() if r["imports"] or r["engine_edges"]]
    if not measured:
        print("import_graph_accuracy: FAIL -- measured 0 languages (scan or corpus problem)")
        return 1
    stripped = {
        k: {m: v for m, v in r.items() if not m.startswith(("sample_", "top_")) and m not in ("correct", "found")}
        for k, r in results.items()
    }
    for lang, fams in gl.family_baseline(results).items():
        stripped[lang]["families"] = fams
    if a.regenerate:
        if a.languages:
            print("import_graph_accuracy: --regenerate rewrites every language; run it without a language list")
            return 2
        BASELINE.write_text(json.dumps(stripped, indent=2, sort_keys=True) + "\n")
        print(f"import_graph_accuracy: baseline rewritten -> {BASELINE.relative_to(REPO_ROOT)}")
        return 0
    if a.ci:
        if not BASELINE.exists():
            print("import_graph_accuracy: no baseline; run --regenerate")
            return 1
        baseline = json.loads(BASELINE.read_text())
        if a.languages:
            baseline = {k: v for k, v in baseline.items() if k in langs}
        drift = hub_drift(stripped, baseline)
        if drift:
            print("import_graph_accuracy: NOTE -- hub figures moved, --regenerate the baseline\n  " + "\n  ".join(drift))
        bad = regressions(stripped, baseline)
        if bad:
            print("import_graph_accuracy: REGRESSION\n  " + "\n  ".join(bad))
            return 1
        print(f"import_graph_accuracy: OK -- {len(measured)} language(s) measured, none dropped beyond tolerance.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
