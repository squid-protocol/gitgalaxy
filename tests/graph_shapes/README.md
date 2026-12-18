# Graph shape catalog

[GitGalaxy](../../README.md) / [tests](../README.md) / **graph_shapes**

Numbered syntactic shapes of imports and calls, each a tiny multi-file fixture with the edges it should produce
(#3641 step 4). The accuracy tools measure rates on pinned repositories; this catalog pins behavior per shape, so a
change that moves one shape fails by its ID. Python, JavaScript, TypeScript, Ruby, Go, Java, Rust, PHP, Scheme, C, C++, C#, Kotlin, Swift, Scala, Lua, Dart, Zig, Perl, shell, PowerShell, Objective-C, Solidity, Tcl, Fortran, Apex, Haskell, Elixir, Erlang, Julia, OCaml, F#, R, Groovy, Crystal, MATLAB, Ada, Nim, Makefile (`include` / `-include` / `sinclude`, and `$(call f)`, the only call the contract counts), HCL (imports only: its `module` source), COBOL, JCL, REXX, PL/I, HLASM, BMS and CICS CSD (imports only: `COPY` members and `PROGRAM(...)` resource attributes), HTML and CSS / SCSS / Less (imports only: `<script src>` / `<link href>` and `@import` / `@use` / `@forward`; the indented `.sass` syntax is not mined) Db2 SQL, Dockerfile (imports only: `FROM`, `COPY --from=`, `RUN --mount=...from=`; a context `COPY` / `ADD` is out of contract), Windows batch, CLIST (`SYSCALL`; `%name` and `EXEC` are file dependencies) and Easytrieve (`PERFORM`, `CALL`, `%macro`; a `.mac` member is not mined, the suffix is NASM's too) are seeded, as are PostgreSQL and SQLite (imports only: SQLite has no stored routines), both read without a grammar. Assembly (include directives; `call`, `bl`, `jal`, `jsr` and kin, never a jump), Apollo Guidance Computer assembly (`TC`, `TCR`, `CALL`, `STCALL`, the `CADR` after a dispatch helper, `$FILE.agc`) and Yacc / Lex (`#include`, the C calls inside braces) are read the same way. ACS, ZScript and M4 have no tree-sitter grammar, so the miner reads them lexically: ACS `#include` / `#import`, calls in script and function bodies and the `ACS_Execute` family; ZScript `#include`, plain, `self.`, `Super.`, member and state-line calls; M4 the `include` forms, macro and bare invocations, and `AC_REQUIRE` / `indir`. ABAP and LiveCode are read lexically too: ABAP `INCLUDE` / `TYPE-POOLS`, `PERFORM`, the `CALL` statements, `->` / `=>` / bare method calls and `NEW` (`.asddls` CDS source is not mined); LiveCode `start using` / `require` / `include` / `use`, commands and `name()` functions, and `send` / `dispatch` / `call` by name. YAML (`uses:`, `image:`, `include:`, Ansible includes, compose `extends`) and Markdown (links, images, references, wikilinks, HTML `href` / `src`, AsciiDoc `include::`, MDX `import`) are imports only and read lexically. HLO (`to_apply=`, `calls=`, `condition=` / `body=`, the branch computations, `custom_call_target`) and MLIR (`call`, the dialect call ops such as `func.call`, `llvm.call` and `gpu.launch_func`) are calls only and read lexically: their text loads no file. GLSL (`#include`, calls; the engine draws neither yet) and embedded Python (MicroPython; read by the python grammar, mined from a pool only when named, because its `.py` suffix is Python's) are seeded too. Every language the engine reads imports or calls from has an extractor and a catalog.

```bash
python tests/tools/graph_shapes.py python                  # the grid
python tests/tools/graph_shapes.py python --only IMP-PY-006
python -m pytest -q tests/tools/test_graph_shapes.py       # the per-PR gate
python tests/tools/graph_shape_miner.py <dir> --uncovered  # shapes real code uses that have no entry
python tests/tools/graph_shape_miner.py --pinned --lang java  # the same, over the pinned local corpora
```

## An entry

`<lang>/catalog.toml` holds `[[case]]` tables. All fixtures are our own code.

```toml
[[case]]
id = "IMP-PY-006"                       # IMP-<LANG>-NNN or CALL-<LANG>-NNN; permanent, never reused
kind = "import"                         # import | call
title = "from pkg import submodule"
shape = "import:from"                   # the miner's key; not needed on a decoy
status = "gap"
issue = 3641                            # gap only: the engine-fix issue for its mechanism
expect = ["app.py -> pkg/mod.py"]       # the right edges
observed = ["app.py -> pkg/__init__.py"]  # gap / out-of-contract only: what the engine draws today
[case.files]
"app.py" = "from pkg import mod\n"
"pkg/__init__.py" = ""
"pkg/mod.py" = "def run():\n    return 1\n"
```

Edges are compared exactly, as a set, so an extra edge fails as much as a missing one.

- Import: `<source file> -> <target file>` (a file's edge to itself is left out).
- Call: `<source file>:caller -> <target file>:callee`. The caller is `<module>` for a call outside a function. A link that is not a
  call ends in its kind, e.g. `[decorator]`. A name defined twice in the target file gets `@<line>`. A class with no
  constructor is named by the class.

Each case is scanned on its own, so names never resolve across cases.

A **decoy** (`decoy = "string" | "comment" | "name"`) is text that looks like an edge and is not one. Its fixture
defines the target it names, so that a false edge could be drawn.

## Statuses

| status | engine draws | needs | meaning |
|---|---|---|---|
| `supported` | `expect` | | works; a change is a regression |
| `gap` | `observed` | `issue`, `observed` | a known engine gap |
| `out-of-contract` | `observed` | `why`, `observed` | deliberately not drawn |
| `truth-bug` | `expect` | `why` | the engine is right and a referee is wrong; `why` names which |

A gap that starts drawing `expect` fails too: set it to `supported` and delete `issue` and `observed`. There is no
separate baseline file. The statuses and `observed` lists are the grid, so every change to it shows in the diff.
Never edit `expect` to match the engine without reading why they differ.

Gap cases are worked one mechanism at a time (super calls, calls outside a function body, calls in closures, ...):
each mechanism has one issue in milestone "Compiler call-graph comparison", and the `graph-shape-gaps` skill
(`.claude/skills/graph-shape-gaps/SKILL.md`) is the loop.

## Adding a case

1. Take the next free number. Write the smallest fixture that has the shape.
2. Set `expect` from the language's semantics, then run `graph_shapes.py --only <ID>`.
3. If it fails, decide which status is true. Do not change engine patterns in the same step unless that is the task.

## The miner

It parses real code with tree-sitter and counts shape keys: the structure of an import, call or decorator, never a
name, e.g. `import:from-relative+alias`, `call:self+in-fstring`. Beside each key is the family the accuracy bucketers
give it, and the catalog IDs that pin it or `UNCOVERED`. The most frequent uncovered shapes are the next entries to
write. `--examples N` prints `file:line` for each shape.

**tags.scm cross-check** (`--tags`, always on with `--pinned`). The grammar's own `tags.scm` query lists call
references independently of the miner's walk. Each one is paired with the shape of the same node; one with no shape is
listed by node types, as `UNSEEN` (the miner has a blind spot: fix the extractor) or with the reason it is left out (Ruby
`raise` and `attr_*`). It checks calls only: no query captures an import statement or a decorator without arguments.

**Token check** (run with it). For imports and decorators it reads the grammar's leaf tokens (`import`, the `from` of a
re-export, `require` and the Ruby load and mixin words, `@`, Zig's `@import` and `@cInclude`, Perl's `use`, `no`, `require` and `do`, shell's `source` and `.` where they are run, PowerShell's `Import-Module`, `ipmo`, `using`, the dot operator and `#Requires -Modules`, Objective-C's `#import`, `#include` and `@import`, Solidity's `import`, Tcl's `package require`, `source` and `load` where they are run, Fortran's `use`, `include`, `#include` and `submodule` in any letter case, and Apex's `forName` in any letter case; an Apex annotation loads nothing, so `@` is no head word there; and Haskell's `import` keyword, plain or literate source, where `@` is no head word either; and Elixir's `alias`, `import`, `require` and `use`, where `@` is a module attribute and no head word; and the keyword of Erlang's `-include`, `-include_lib`, `-import` and `-behaviour` (or `-behavior`) attributes, where an atom spelled the same is no head word; and Julia's `using` and `import` keywords and `include` where it is called, where `@` is a macro call and no head word; and F#'s `open` keyword (an `open type` too), and OCaml's `open` and `include` keywords, where `[@` and `[%` open an attribute or extension and are no head word; and R's `library`, `require`, `requireNamespace`, `loadNamespace` and `source` where they are called (quoted code is data, and `@` is a slot access, no head word)), not the node types the extractors switch on. Each is paired
with the shape that holds it; one with no shape is listed as `UNSEEN` or with the reason (`import.meta`, a method with a
receiver, ...). `test_the_recorded_report_leaves_no_token_unseen` fails the committed report if any
`UNSEEN` row is recorded. Both checks share the grammar's parse, so neither can show what the walk and the check both miss. Tcl is the exception: its extractor splits commands and words itself (the grammar reads braced data and `switch` patterns as commands), and a braced script handed to a command it does not know is not walked. COBOL is the other: the grammar loses what follows an `EXEC SQL INCLUDE`, so its extractor reads fixed, variable and free format itself, and its token check takes every `copy` and `include` word of the raw text and says why one loads nothing.

**Recorded run.** `--pinned` reads only tracked files of language-crucible and the `tests/import_graph_corpus.json`
repos, and refuses a missing, off-pin or modified checkout (`IMPORT_GRAPH_CORPUS_PATH` overrides where the repos are;
`import_graph_accuracy.py --fetch-only` fetches them). Record every seeded language that has source in a pin with
`python tests/tools/graph_shape_miner.py --write docs/graph_shape_mining.md`
([the report](../../docs/graph_shape_mining.md), a snapshot: nothing in CI regenerates it).

**Call kind** (#11136). `tests/tools/call_kind.py` gives each call site a callee name (from the call node's function
child) and a binding kind: `static`, `object`, `chained`, `inherited`, `constructor` or `other` (always with a reason: the
`unknown` share). Its docstring holds the precedence table; [the spec](call_kind_spec.md) has the overlapping cases, per-language decidability and constructor conventions.
`graph_shape_miner.with_call_kinds(lang, source, shapes)` fills `Shape.callee` and `.kind` by the call node's span; shape
keys, families and `pool_counts.json` are unchanged. Covered: Python, Java, JavaScript, TypeScript, Go, C#, Kotlin, PHP, Rust, C++, Swift, Scala, Dart, C, Objective-C, Ruby, Lua, Solidity, PowerShell
(`tests/tools/test_call_kind.py`, one fixture per language). Grammar pack: tree-sitter-language-pack 1.21.0, pinned by `call_kind.GRAMMAR_PACK` and checked by `test_the_grammar_pack_is_the_pinned_one`.
Not yet: the ~200-site hand-labelled accuracy audit per language.

**JCL** (#10722) has no tree-sitter grammar in the pack. `tests/tools/graph_shape_mainframe.py` reads it lexically
(statements, continuations, comment statements, in-stream data), each key cited to the z/OS MVS JCL Reference, and
`tests/tools/test_graph_shape_mainframe.py` tests every key. It is in `graph_shape_miner.GRAMMARLESS`, so the tags.scm
and token checks and the recorded report skip it. A step's program or procedure is a file-level edge, so a JCL case
lists `RUN.jcl -> A.cbl [exec]` rows from `edge_data` (`graph_shapes.INVOCATION_LANGS`).

**No pinned source.** A language in `graph_shape_miner.UNPINNED` (Dockerfile) has no file in any pinned corpus, so the
recorded report has no section for it. Mine a local directory instead: `--lang dockerfile --tags <dir>`.

**Batch** needs no grammar: `batch_shapes` reads it line by line (in `GRAMMARLESS`). `call :label`
is a call. A script run by name (`call x.bat`, `x.bat`, `start`, `cmd /c`) is the file dependency, listed as an
`import`, as shell `source` is: the engine draws none of those today (`IMP-BAT-*` gaps). A label is a unit only when the
same file calls it, so a case gives each label it needs a caller.

## Adding a language

1. `<lang>/catalog.toml`.
2. In `tests/tools/graph_shapes.py`, add the language's ID code to `LANG_CODES`.
3. In `tests/tools/graph_shape_miner.py`, add an extractor to `EXTRACTORS`.
4. In `tests/tools/test_graph_shapes.py`, add the language to the gate.
