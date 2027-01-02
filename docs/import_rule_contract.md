---
description: "> **One hit is a statement or directive that binds an external unit — a"
---
# The `import` rule contract (#2875)

> **One hit is a statement or directive that binds an external unit — a
> module, package, header, library, file, stage or base image — into the
> current unit, in the language's own dependency form.**

Stated 2026-09-08 by the #2875 audit (roadmap Phase 3, epic #2812).
Precedents: `docs/api_rule_contract.md` (#2730), `docs/args_rule_contract.md`
(#2773), `docs/state_mutation_rule_contract.md` (#2765),
`docs/branch_rule_contract.md` (#2822), `docs/io_rule_contract.md` (#2841),
`docs/test_rule_contract.md` (#2852), `docs/func_start_rule_contract.md` and
`docs/class_start_rule_contract.md` (#2856), `docs/globals_rule_contract.md`
(#2858), `docs/safety_rule_contract.md` (#2869). The machine-readable row is
`gitgalaxy/standards/signal_contracts.py`; the cross-language pins are
`tests/extraction/languages/test_import_contract_2875.py`.

`import` is a **declaration**-kind signal. Its consumers: the
`statistical_auditor` extraction-density group (`SIGNAL_KEYS`), the
"Dependency Resolution" display row, and two per-language fidelity
coefficients (`fidelity_table.py`: dockerfile `0.75`, embedded_python
`0.4286` — exactly 3/4 and 3/7, the table pricing the two cells this audit
settles). The dependency graph itself — popularity, pagerank, blast radius,
`dependency_density`, orphan→api conversion — is built by the sibling
`_dependency_capture`, not by this count (`test_dependency_density_floor.py`
pins that split: the count keeps every capture, the density reads resolved
edges). That independence is what makes the count's unit a choice this
contract has to make rather than inherit. Before this contract it carried 2
of the corpus's 17 open-defect cells (dockerfile 4, embedded_python 7, both
against a median of 3); after it, dockerfile reads **3** and
embedded_python's 7 is ledgered as the classifier's own floor (C4 below).

## Corollaries

**C1 · The dependency form — re-exports and loader calls included.** The
statement that brings a unit into the current one counts whatever it is
spelled: `import`, `#include`, `use`, `using`, `require`, `with`, `COPY`,
`INCLUDE`, `FROM`, `uses:`, `@import`, `<link rel="stylesheet">`. A
re-export counts (`export { b } from './b.js'`, `pub use`, dart `export`,
`part`/`part of`): it binds the unit in order to re-publish it. Where the
language's load form is a call, the call is the statement: `require(`,
`import(`, `__import__(`, `importlib.import_module(`, `Type.forName(`,
`dofile(`, `loadfile(`, `load_extension(`, `@import(`, and groovy's `loadScript(` /
`runScript(`. Rust's body-less `mod name;` (the module's source is another file), `extern crate name;` and `include!(`
bind a unit; `extern crate self` names the crate itself and `mod name { ... }` names no file. Ruby's Gemfile, gemspec
and Podfile declarations (`gem`, `add_dependency`, `add_runtime_dependency`, `add_development_dependency`, `pod`) and
a podspec's `s.dependency`, and Rails' `require_dependency`, count in statement position with a literal name (#10807). A `require` / `load` literal is read within its own statement (C2; the next line only after `(`, `,`, `+` or `\\`). In JavaScript / TypeScript a comment between the `(` and the specifier (`import(/* webpackChunkName: "x" */ './m')`) does not hide the load, and the host's own loader (`module?.require(`, `require.main.require(`, `process.mainModule.require(`) is one; the test framework's loaders (`jest.requireActual(`, `jest.requireMock(`, `vi.importActual(`, `vi.importMock(`, `vi.requireActual(`) read a file at run time and are loads; `require.resolve(`, `import.meta.resolve(`, `jest.mock(` and AMD `define([...])` name a path without loading it and draw no edge (#10124). A TypeScript type argument on one of those loaders or on `require` (`jest.requireActual<Mod>('./m')`) does not hide the load. A `#` specifier is looked up in the `imports` map of the nearest `package.json` (exact key, then the longest `*` pattern); an alias the map points only at other packages draws no edge (#10124). A loader word after a dot with blank space around it (`loader . require(`, `loader.` at the end of a line) is a member of that object and draws no edge, while the host receivers above are read however they are wrapped (#10124). A `package.json` target that names build output (`./dist/x.js`) which was not scanned is read as the source under `rootDir`, when that package's `tsconfig.json` declares both `outDir` and `rootDir`; neither is inferred (#10124). `import.meta.glob(` and `require.context(` name a set of files, not one, and stay outside the contract. A TypeScript `/// <reference path="x.d.ts" />` in the leading comment block (before any code) is a file load and draws an edge to the file (`./` assumed); `types=` / `lib=` name packages and draw none (#10124). csharp's alias directive
`using Alias = Target.Namespace;` binds a unit and was already captured for
the graph; it joins the count (crucible 95 → 96). go's single-line aliased
form `import _ "embed"` / `import f "fmt"` joins for the same reason.

**C2 · The unit is the statement, not the edge.** `import (…)`,
`use a::{b, c};`, `import a, b`, `with a, b;`, `import java.lang.{Long =>
JLong}` are **one hit each**; the graph's edges are `_dependency_capture`'s
and are counted there. The reverse failure is the one the crucible measured:
scala's class `[\w.{}\s,]+` included `\s`, so a block of eight `import` lines
and the `def` after them was one match — **16 → 275** crucible hits once the
rule reads one statement per line (the corpus's 3 never moved, because each
shell file has one import followed by a blank line). A regex for this signal
must not be able to span statements.

**C3 · A binding, not a reference or a self-declaration.** A qualified name
(`acct.Id`, `Account.Name`, `LoggingLevel.INFO`), a call through an imported
symbol, a type annotation, the file's own `module`/`package`/`library`
header and host association are invisible. apex has no import statement at
all — every class in the org is visible — and its second alternation counted
any `receiver.Member` reference (#2671 had scoped the `[A-Z]` guard that
re.IGNORECASE neutralised; the contract retires the arm: **22 → 0**, the
`Type.forName(` chain the corpus plants is the language's one load form).
livecode's `module com.livecode.array` declares the file's *own* module and
`end module` closes it (35 of 83 hits); the LCB import form `use
com.livecode.foreign` was not counted at all (83 → 33, the 27 real imports
plus `start using`). fortran's `IMPORT` is host association inside an
interface body — nothing external is bound. abap's `INCLUDE TYPE` /
`INCLUDE STRUCTURE` binds a type's components into a structure, not a unit.

**C4 · A named unit.** A form that names nothing binds nothing: dockerfile
`FROM scratch` (the reserved empty base — no image is pulled, no layer
bound, and `_dependency_capture` recorded an edge to a unit that cannot
exist; `class_start` still opens the stage, #2856's dual); agc_assembly's
bare `BANK` and numeric `BANK 31` are location-counter directives (the
capture's own reading is a symbolic operand in opcode position: 104 → 50).
The other side of C4 is **embedded_python**: the language's detection regex
is `^[ \t]*(?:import|from)\s+(?:machine|board|…)\b`, so a file *is*
embedded_python only by carrying an import of a hardware module. Every one of
its seven corpus lines is a genuine hit under this sentence, its floor is 4 by
construction, and a rule that did not count `import machine` would be wrong on
the wild corpus — the cell is the classifier's inherency, ledgered as such
(`embedded-python-classifier-import-floor`), not an extraction defect.

**C5 · Statement or command position** (io C1, test C3, globals C3). An
everyday word fires only in its loading form: `include` inside an abap
template string, `use ysu (option1)` inside a fortran string literal, m4's
`include/Makefile \` (a path whose first component is a directory), shell's
lone `.` after a plain space (`find -s . -mindepth`, `--init-path . name`,
`rsync … .`: 103 → 41), makefile's tab-initial `include` (a recipe command, never a directive — #844 fixed func_start and the capture and deliberately left this rule), a doctest `>>> import numpy` line. python and
embedded_python anchor to `(?:^|;)` with the loader calls unanchored —
twin parity with the already-anchored twin; on the code stream this moves
one crucible hit (1541 → 1540), because Prism strips docstrings before rules
run, so the 279 doctest lines in numpy's docstrings were never counted. The same holds for the seven rules built by `_py_package_import` (llm_api, the four AI/ML rules, hardware_bridge, cryptography): a `>>>` / `...` prefixed import does not count, decided in #4250 and pinned by `test_doctest_import_policy_4250.py`. shell's
anchor closed the two "known limitation" pins in `test_shell.py` (a
commented-out `# source .env` and a spaced string lookalike no longer
capture) — by the boundary set, not by string-awareness (#2535 still holds:
strings count uniformly).

**C6 · One owner, with the stated duals kept.** dockerfile `FROM` is
class_start's *and* import's (the fortran-COMMON shape, #2856); html's `<link
rel="stylesheet" href>` is io's attribute reading and import's element
reading (manifest-recorded since the corpus was locked); sqlite `.read` /
`.import` are import's alone since io C2 (#2841). agc_assembly's `EBANK=` is
args' token (`[EFB]BANK=`) and an addressing directive — out of both the
count and the capture. markdown records the stated absence (None).

**C7 · A whole-package wildcard is an edge to the package's own file, or to nothing**
(#3641, decided by Joe 2026-09-25). `import io.circe._` / `import a.b.*` makes every declaration
of the package available; which files the importer really needs depends on the names it uses,
and an AST-free engine does not track use. So the edge is to the package's own file when it has
one (a Scala `package object`, the resolver's #3595 rule) and otherwise there is none -- never
one edge per file of the package, which would hand a 40-file package 40 edges per importer and
tilt PageRank and blast radius toward big packages. A wildcard over an object's members
(`a.b.C._`) is an edge to C's file, as any named import is. The graph comparison
(`import_graph_accuracy.py`) scores Scala and Kotlin by this rule, and C# by it too (#3798: `using A.B;` imports a
namespace, which has no file of its own, so only `using static` and an alias of a type are scored; the engine's
edge from a `using` to a file named like the namespace's last segment is an open FP shape in the graph comparison
ledger, not yet ruled on) and Groovy (#3798: `import a.b.*` names a package, so no edge; `import a.b.C`, `as`, `static` forms
are scored against the files declaring C in a.b, read by pattern on masked text) and Swift (#3798: `import Mod` names a SwiftPM target, so no edge; only `import struct|class|...
Mod.Name` is scored, against the files of Mod declaring Name; the engine no longer draws an edge from `import Foundation` to a file named
`Foundation.swift`, ruled in the same PR; the engine resolves `Mod.Name` through the declarations indexed per file
(`_declaration_capture`) under a directory named `Mod`, else the file named `Name.swift` there, and a name declared in several files of the target draws an edge to each); Java and Go, where the
engine's edge already lands inside the package and nothing disagrees, keep the "any file of the
package" scoring.

**Exception, R and HCL only** (#3799, owner decision 2026-12-04; principle: capture every real call and
dependency, never at the cost of false edges). In R and HCL a package or module *is* its folder, so every
file in that folder is a correct import target: a Terraform `source = "../.."` and an R `library(pkg)` of a
package held in the repository depend on those files, and there is no one package file to point at. No other
language gets this exception. The graph comparison scores both that way. The engine draws that edge (#10126): an HCL module `source` of `./m`, `../m`, `.` or `..` is one edge to each `.tf`
file directly in the folder, and an R `library(pkg)` (or `require`, `requireNamespace`, `loadNamespace`) of a package
whose `DESCRIPTION` is in the repo is one edge to each `R/*.R` file of it (`core/r_packages.py`), the importer
excluded. A package name several `DESCRIPTION` files declare resolves to the one holding the importer, else to none.
A registry address, a git URL or a package outside the repo draws no edge, and no name search runs for either.

**C8 · A build variant resolves to the importer's own variant** (#3641, decided by Joe
2026-09-25). When the same file exists in parallel source trees for different builds
(`scala-2/` and `scala-3/`, `jvm/` and `js/`, a symlinked `include/` copy of `Core/`), the
import means the copy the importer's own build compiles: the candidate that shares the
importer's variant directory. Several such copies are one choice, not an ambiguity that draws no
edge.
Implemented by #3665 in `network_risk_sensor.py`, once the token's own path context has failed to
pick one candidate:
- Paths that are one file on disk collapse to the real file (not the link).
- Parallel trees that differ in exactly one directory, whose names are all build variants
  (`_BUILD_VARIANT_DIR`: `scala-2`, `scala-2.13+`, `java11`, `jvm`, `js`, `native`, …), take the
  importer's variant.
- Sibling modules (`service_a/` vs `service_b/`) are not variants and stay ambiguous (#261).
- An importer in a shared tree (`src/main/scala/`) compiles against every variant, so no single
  copy is its own and it draws no edge.
- C-family includes (`include_names_file_literally`): when the token's path context picks none of several
  same-named headers (a bare `"Utilities.h"`, or a framework prefix no directory has, `<AsyncDisplayKit/X.h>`),
  the header in the importer's own tree is the one its include path reaches (the #6266 rule, #10128). It needs a
  shared directory and no tie; a header only a sibling module holds (`<SDWebImage/X.h>` for a file under
  `SDWebImageMapKit/`) stays unmatched.

**C9 · A file glob is an edge to each file it names** (#10123). Crystal's `require "./d/*"` is every
`.cr` file directly in `d`, and `require "./d/**"` every one in the tree under it; the compiler itself
expands the pattern, so each file is owed, the importer excluded. This is not C7's whole-package
wildcard, and not a further exception to it: C7 is about a package or namespace, where the names the
importer uses pick the files, while a file glob names files by path and loads all of them. Only a glob
relative to the importer expands. One that names a search path (the stdlib, a shard) draws no edge and
never falls back to a name search. A language opts in with `imports_expand_globs`.

## Edge kinds: every import edge has a kind and a confidence (#8161)

Owner-approved 2026-11-09 with epic #8161, the same principle as `docs/calls_out_rule_contract.md` ("Edge
kinds"). It applies to the graph `_dependency_capture` builds, not to this count.

- **Kind.** `edge_data.kind` says what a file edge is: `import` (this contract), `fcall` (a confident cross-file
  call, #3333), `call` / `exec` (a program invocation, #3200).
- **Confidence.** An import resolves to one file, to a set the language itself names (a Go package; C8's
  variant choice), or to several files with nothing to pick between them. Today that last case draws no edge
  (#261's sibling modules).
- **Metrics are per kind.** `tests/tools/import_graph_accuracy.py` scores `import` edges per language, against
  each language's own resolution rule. A kind the scorer cannot judge is reported as its own line, never
  folded into another kind's rate.
- **An open question becomes a labelled kind, never no-link and never a single guess.** If a statement has
  more than one defensible target, the candidates are recorded under a kind of their own (for example a C
  header defined per platform, the import-side twin of the call graph's `variant`). They are not dropped, and
  one is not picked by a heuristic, so a consumer can read the confident graph, the union, or one reading.
  The no-edge cases above are the backlog this rule names; none is converted yet.
- **The scorer follows the language, so a wrong edge shows.** An angle-bracket C include searches only the
  include path the repo shows (#8161, `import_graph_accuracy.py`'s C rule). libuv's `<errno.h>` is libc's, so
  the engine's edge from it to `include/uv/errno.h` counts as a false positive. It is not credited.
- **The engine follows it too (#8161).** A C/C++ include naming a system header (`system_headers.is_system_header`:
  `<errno.h>`, `<poll.h>`, `<sys/time.h>`, `<mach/task.h>`) resolves only to a file beside the includer, or to
  the one repo file at `<root>/<spelled path>` where the root is on the include path the repo shows (its root,
  an `include/` or `inc/` directory, or a directory one of its multi-segment includes resolves through), never
  by bare name. The token keeps no quote/angle distinction, so the rule keys on the header's name: a repo
  header that shadows a system header is reached only through its directory (`"uv/errno.h"`). libuv + hiredis:
  C import precision 92.8% -> 100.0% (63 false positives -> 0), recall 100.0%.

## Deliberate duals and deferred residue

- **dockerfile `FROM`** (class_start) and **html `<link href>`** (io) — kept,
  pinned in the contract module.
- **sqlite `.import`** — `.import FILE TABLE` ingests CSV rows, which reads
  as data (io) rather than a unit of code; #2841 C2 assigned it to import a
  day before this audit and the corpus plants `.read`, so nothing moves
  today. Recorded here as the one owner question this contract inherits
  rather than reverses; io's call.
- **html inline `<script type="module">` / `<script type="importmap">`** —
  an inline module script binds nothing by itself (its inner `import`
  statements are javascript's hits via Prism's partition) and an import map is
  a resolution table; `<script src>` binds a unit but is io's `src=` hit.
  No cell evidence; left in place.
- **zig `callconv(@import("std").os.windows.WINAPI)`** — 54 of zig's 440
  hits are the `@import("std")` expression used inline as a namespace; Zig has
  no declaration form, `@import` is the load form wherever it appears, and
  each is one call (C1). Morphology, rule untouched.
- **perl pragmas** (`use strict`, `use warnings`, `no strict 'refs'`) load
  `strict.pm` and are `use` statements by the language's own definition;
  kept.
- **javascript/typescript `[^;]*?\bfrom\b`** — the lazy scan across a
  `from`-less payload is quadratic (the contract module's detonation found
  it); bounded to `{0,2000}` characters with no semantic change on the
  crucible.
- **shell `wrapper … source file`** — a wrapper function that evals its
  arguments (kubernetes' `log-wrap 'Name' source file`) hides the source from
  command position; two crucible edges lost, recorded in the bless scope.
- **go `import (…)` groups** count 1 (C2) — the same shape as rust's
  `use a::{b, c}`; the graph counts the specs.
- **ruby computed paths** (#10123) — `require path`, `File.join(root, "x")`,
  an interpolated (`"#{root}/x"`) or concatenated (`"x/" + name`) literal and a
  single-quoted `'#{__dir__}/x'` record no module: the path exists only at run
  time, and the written text would draw a guessed edge. `__dir__` and
  `File.dirname(__FILE__)` around literals stay read. `$LOAD_PATH` changes do
  not steer resolution (a literal `require` still resolves by name). The
  `import` count is unchanged, and counts `Object.autoload` with a literal path.

## The 46-language audit

`rule_probe.py import all --samples 8` before → after. crucible = hits across
the real-world corpus (Prism code stream, comments stripped); rosetta = hits
across the 4 keyword-rosetta shell files (median plant: 3, the
main→a→b→c chain). Languages not listed: rule `None` by stated absence
(markdown) or no import morphology declared (batch, blp, csv, glsl, hlo,
json, mlir, nix, pbtxt, plaintext, proto, td, xml).

| language | crucible | rosetta | verdict |
|---|---|---|---|
| abap | 7 → 6 | 3 | **C5/C3**: statement position; `INCLUDE TYPE|STRUCTURE` out |
| ada | — | 3 | conforms (`with a, b;` one hit; pragma names excluded) |
| agc_assembly | 104 → 50 | 3 | **C4/C6**: symbolic BANK/SETLOC operand only; `EBANK=` is args' |
| apex | 22 → 0 | 3 | **C3**: reference arm retired; `Type.forName(` only |
| assembly | 81 | 3 | conforms (`%include`/`.include`/`INCLUDE` forms) |
| c | 306 | 3 | conforms (`#include`/`#embed`) |
| cobol | 494 | 3 | conforms (`COPY`, `INCLUDE`; `COPY … REPLACING` one hit) |
| cpp | 743 | 3 | conforms (`#include`, `import x;`, `export import`) |
| csharp | 95 → 96 | 3 | **C1**: alias directive joins; `using (…)`/`using var` stay out |
| css | 9 | 3 | conforms (`@import`; the url() io dual is #2752's) |
| dart | 195 | 3 | conforms (`import`/`export`/`part`/`part of`) |
| dockerfile | 113 → 103 | 4 → 3 | **C4**: `FROM scratch` out (c.dockerfile 1 → 0); `COPY --from=` stays |
| embedded_python | 65 | 7 | **C4/C5**: classifier floor (ledgered inherency); loader calls join |
| fortran | 309 → 269 | 3 | **C5/C3**: statement position; `IMPORT` out; `#include` in |
| go | 14 | 3 | **C1**: aliased single-line form `import _ "embed"` joins (no crucible instance; groups count 1) |
| groovy | 693 | 3 | conforms (`import`/`as`/`static`; package wildcard is C7, no edge) |
| haskell | 138 | 3 | conforms (`import qualified … as`) |
| html | 36 | 3 | conforms; inline module/importmap left (residue) |
| java | 336 | 3 | conforms (`import static`) |
| javascript | 450 | 3 | conforms; scan bounded (ReDoS) |
| jcl | 93 | 3 | conforms (`// INCLUDE MEMBER=`) |
| kotlin | 25 | 3 | conforms |
| livecode | 83 → 33 | 3 | **C3**: own `module` header and `end module` out; `use` in |
| lua | 156 | 3 | conforms (`require`/`dofile` call forms) |
| m4 | 2 → 0 | 3 | **C5**: `include(` form; `include/Makefile` was a path |
| makefile | — | 3 | **C5**: a tab-initial `include` is a recipe command (the #844 fix, applied to this rule at last) |
| matlab | 0 | 3 | conforms (`import pkg.*`) |
| objective-c | 41 | 3 | conforms (`#import`/`#include`/`@import`) |
| perl | 426 | 3 | conforms (`use`/`require`/`no`; pragmas kept) |
| php | 760 | 3 | conforms (`use`, `require`/`include` family) |
| powershell | 22 | 3 | conforms (`Import-Module`, `using module`, dot-source) |
| python | 1541 → 1540 | 3 | **C5**: statement position + loader calls (twin parity) |
| ruby | 21 | 3 | conforms (`require`/`require_relative`/`load`/`autoload`); #10807 added `gem`, `add_*dependency`, `pod`, `require_dependency` |
| rust | 401 | 3 | conforms (`use`/`pub use`; `use a::{b, c}` one hit); #10807 added `mod x;`, `extern crate`, `include!(` |
| scala | 16 → 275 | 3 | **C2**: one statement per line (the class swallowed newlines) |
| scheme | 17 | 3 | conforms (`(import`/`(use-modules`/`(require`) |
| shell | 103 → 41 | 3 | **C5**: command position; `.` as a path argument out |
| solidity | 26 | 3 | conforms |
| sqlite | 14 | 3 | conforms (`.read`/`.load`/`.import`, `ATTACH DATABASE`, `load_extension`) |
| swift | 6 | 3 | conforms (`@_exported import`) |
| tcl | 70 | 3 | conforms (`package require`, `source`, `load`) |
| typescript | 511 | 3 | conforms; scan bounded (ReDoS) |
| yacc | 11 | 3 | conforms (`#include` in the prologue) |
| yaml | 0 | 3 | conforms (`uses:`/`image:`) |
| zig | 440 | 3 | conforms by morphology (`@import(` is the load form wherever it appears) |

## Ledger dispositions this contract settles

- `batch4-dual-keyword-overlaps` — **import half retired**: the two cells it
  excused by cross-product were never keyword overlaps (dockerfile's was
  `FROM scratch`, embedded_python's is the classifier floor); `import` leaves
  the signal union and dockerfile leaves `languages_seen` (its ENV,
  HEALTHCHECK and FROM halves are all stated elsewhere).
- New: `import-contract-2875` (upstream-bug, resolved; dockerfile c
  re-blessed 1 → 0, the verifying scan).
- New: `embedded-python-classifier-import-floor` (intended-morphology,
  still reproduces by design; C4).
- `apex-import-ignorecase-type-guard` — already resolved by #2671; cited as
  the precedent C3 completes.
- `sqlite-dot-read-dual-import-io`, `css-import-url-io-triple-overlap` —
  unchanged, cited as the C6 owner decisions this contract inherits.
- `embedded-python-per-file-classification` — retired 2026-09-06; its
  verdict is the evidence for C4's floor.
- `markdown-lit-plane-morphology` — unchanged (stated absence).

## Bless scope

Golden-master movement (both fixtures): 294 diffs, **0 topological**, 294
substantive, all in the import family or the graph it feeds — 98 per-file
`Module Dependencies (Imports)` cells and 86 `Extracted Dependencies` lists
(livecode 107 entries, shell 106, agc_assembly 30, fortran 12, scala 7, moby
6, apex 4, abap/csharp/python 1 each), the dependency-network keys that
re-solve from those captures (`Direct/Total Upstream`, `Direct/Total
Downstream`, `Popularity Rank` — which is why two cpp, two rust, one perl,
one lua and one typescript file move an upstream count without any rule of
theirs changing: shell's old capture turned comment prose such as `# $1
source path of kube-proxy manifest.` into edges named `path`, and those
resolved by stem across the scan), two `Tech Debt Exposure` cells plus the
ecosystem `tech_debt`/`avg_tech_debt` (the orphan→api conversion reads
popularity) and one `Unreferenced By Name`. Newly parsed: none. Newly
excluded: none. The one non-signal line is the `Unparsable Artifacts` queue's
`PROVENANCE.json` entry (`imports_unknown`), a graph-total echo.

One narrowing is recorded rather than worked around: kubernetes'
`log-wrap 'SourceConfigureKubeApiserver' source ${KUBE_BIN}/configure-kubeapiserver.sh`
sources a file through a wrapper function that evals its arguments; under C5
`source` is an argument there, not a command, and the two edges are lost
(`configure-helper.sh` Direct Upstream 11 → 3 — the other eight were the
comment-prose phantoms). A wrapper-aware form would need the wrapper's
semantics; shell's residue, with #2875's issue thread as its home.
