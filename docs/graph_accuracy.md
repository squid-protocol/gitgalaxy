---
description: "GitGalaxy's two graphs, the file-level **import graph** (PageRank, blast radius, popularity,"
---
# Graph accuracy gates

GitGalaxy's two graphs, the file-level **import graph** (PageRank, blast radius, popularity,
`dependency_density`) and the function-level **call graph** (`fcall_data`, function PageRank),
are measured against parser ground truth on every pull request that touches parsing or
resolution. Each check reads a committed baseline and fails a PR that moves a number the wrong
way by more than 0.5 percentage points. A fix that improves a number is locked in by regenerating
that baseline in the same PR.

| Check | Tool | Ground truth | Corpus | Baseline | Workflow |
|---|---|---|---|---|---|
| Callee names (call graph, Level 1) | `tests/tools/call_graph_accuracy.py` | tree-sitter call nodes | language-crucible | `tests/call_graph_accuracy_baseline.json` | `call-graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py python` | pyan3 2.9.0 call graph | two lanes, each gated on its own: language-crucible Python (flattened), and the unflattened python repos of `tests/import_graph_corpus.json` (flask; the baseline's `import_graph` section) | `tests/call_graph_resolution_baseline.json` | `graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py typescript` | the TypeScript 6.0.2 type checker (`tests/tools/ts_callgraph.js`) | pinned typescript repos, `tests/import_graph_corpus.json` (zod) | `tests/call_graph_resolution_typescript_baseline.json` | `graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py javascript` | the TypeScript 6.0.2 type checker with `allowJs` (`tests/tools/ts_callgraph.js --js`) | pinned javascript repos, `tests/import_graph_corpus.json` (express) | `tests/call_graph_resolution_javascript_baseline.json` | `graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py java` | scip-java 0.12.3 (javac-resolved SCIP, through `tests/tools/scip_callgraph.py`) | pinned java repos, `tests/import_graph_corpus.json` (gson) | `tests/call_graph_resolution_java_baseline.json` | `graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py rust` | rust-analyzer (pinned toolchain 1.90.0; SCIP, through `tests/tools/scip_callgraph.py`) | pinned rust repos, `tests/import_graph_corpus.json` (serde-rs/json) | `tests/call_graph_resolution_rust_baseline.json` | `graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py csharp` | scip-dotnet 0.2.16 (.NET SDK 10.0.403; SCIP, conventions in `tests/tools/scip_lang.py`) | `tests/import_graph_corpus.json` (Newtonsoft.Json, net10.0), LAWS M3 scope | `tests/call_graph_resolution_csharp_baseline.json` | `graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py kotlin` | scip-java v0.13.2 release binary (scip-kotlinc; JDK 21, Gradle) | `tests/import_graph_corpus.json` (kotlinpoet, JVM source sets), LAWS M3 scope | `tests/call_graph_resolution_kotlin_baseline.json` | `graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py php` | scip-php 0.0.2 (PHP 8.4, Composer) | `tests/import_graph_corpus.json` (composer, call gate only), LAWS M3 scope | `tests/call_graph_resolution_php_baseline.json` | local only |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py go` | golang.org/x/tools 0.37.0 VTA call graph (`tests/tools/go_callgraph`, Go 1.24+; a repo's `go_toolchain` pin runs it under that release: gin under go1.26.10) | pinned go repos, `tests/import_graph_corpus.json` (cobra, one package; gin, many) | `tests/call_graph_resolution_go_baseline.json` | `graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py c` | libclang 18.1.1 resolved calls (`tests/tools/clang_callgraph.py`, pip `libclang`) | pinned c repos, `tests/import_graph_corpus.json` (hiredis, libuv) | `tests/call_graph_resolution_c_baseline.json` | `graph-accuracy-audit.yml` |
| Call resolution (call graph, Level 2) | `tests/tools/call_graph_resolution.py cpp` | libclang 18.1.1 resolved calls, linked by USR (`tests/tools/clang_callgraph.py cpp`, pip `libclang` plus a host g++ for the C++ system headers) | pinned c++ repo, `tests/import_graph_corpus.json` (fmtlib/fmt, its bundled `test/gtest/` scored as vendored) | `tests/call_graph_resolution_cpp_baseline.json` | `graph-accuracy-audit.yml` |
| Import edges | `tests/tools/import_graph_accuracy.py` | each language's import statements (Python `ast`, tree-sitter), resolved by the language's own rule | pinned real repos, `tests/import_graph_corpus.json` | `tests/import_graph_accuracy_baseline.json` | `graph-accuracy-audit.yml` |
| Span anchoring | `tests/tools/span_anchor_audit.py` | the declaration line in the raw source | language-crucible | `tests/span_anchor_baseline.json` | `graph-accuracy-audit.yml` |

**Shape-family gate (#3641 step 1).** The Level-1 call and the import baselines also hold, per language, the
count of each disagreement shape family (`families`: `fp:callback-attribution`, `fn:...`). `--ci` fails a family
that grew past the baseline by more than 3 occurrences or 0.5% of its side's total (whichever is larger), a new
family counting from 0, even when precision and recall stay inside tolerance, so a trade of one shape for another
is visible. Every baseline row with a disagreement now carries `families` (the last 7 call and 12 import rows were
backfilled by `--regenerate`, and `test_every_baseline_row_is_family_gated` keeps it so); the gate still skips a row
that has none, so a new language's row needs a `--regenerate` before it is gated.

A Level-1 `fn:` family is read from the call node and its callee field (`cause_family`): `bare-name-call`,
`receiver-qualified-call`, `constructor-call`, `computed-callee-call` (the callee is an expression's value, such as
`table[k](x)` or `(*fp)(x)`) or `no-callee-field`. A grammar that spells these differently is mapped by exact
`<call node>/<field type>` pair, and solidity's `expression` wrapper and haskell's curried `apply` are read through
to the callee. A pair nothing maps is `other-call-shape`. Cause labels, and so ledger entry keys, are the raw
pair.

**Level-2 shape families (#3641 step 1).** `call_graph_resolution.py` gates its families the same way, per language
and lane. `fp:` is a confident link the reference judges wrong or external (`family_fp`), `fn:` a reference edge no
confident link reaches (`family_fn`). A family is how the call is written (`bare-name-call`,
`receiver-qualified-call`, `self-receiver-call`, `scoped-call`, `chained-call`, `constructor-call`, `spread-call`,
`template-call`, `other-call-shape`), never the callee's name, or why there is no shape to read:
`wrong-overload`, `caller-not-extracted`, `not-extracted` (Level 1's miss), `callee-not-written` (no line spells the
call). The site is the reference's own call line where it reports one, else the caller's first call of that name.
`callgraph_triage.py <lang> --split` goes one level deeper into a single bucket.
PHP's `new Name;` and `new \Ns\Name(` are `constructor-call`. PHP's gate is local only (no scip-php in the audit
workflow), so a `--ci` run there needs `php` 8.4 and `composer` on PATH (the `php` and `composer:2` container images do).

**Shapes real source uses (#3641 step 4).** [`graph_shape_mining.md`](graph_shape_mining.md) lists, for Python,
JavaScript, TypeScript and Ruby, every import and call shape of the pinned local corpora by frequency, and marks those
with no entry in the [shape catalog](../tests/graph_shapes/README.md). It is a small sample: The Stack v2 / Software
Heritage has not been mined. It counts how code is written and measures no edge.

**Level-1 coverage limits (#3641 step 2).** F# counts the head of an application and the applied side of `|>` /
`<|`, including a union case applied to a value (`Some x`); its low recall is the engine's C-style rule not reading
`f x`. Value bindings and argument-less members are no units (C8). The Crystal grammar misreads some stdlib macro
code, so a few of its misses are not calls. The engine's make rule reads only `$(call name,...)`, and no make unit
matched on the pinned crucible holds one, so make has no row.

Every step appends its table to the workflow's job summary, so the current numbers are on the
PR's checks page. The committed baselines hold the numbers on `main`.

Span anchoring is the longest single gate (about 5 min on a CI runner), so it can run as parallel shards
(#5501): `span_anchor_audit.py --shard I/N --json part.json` scans every Nth language directory, and
`--merge part*.json --ci` sums the counts and applies the one baseline. A shard cannot gate on its own: a
language's files sit in several directories (a `.h` file under `c/` can be C or a makefile), so only the summed
counts give the real rate. The merged shards equal the unsharded run exactly (51 languages, same counts).

**Coverage at a glance:**
[`self_scan/graph_coverage_chart.svg`](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/self_scan/graph_coverage_chart.svg) shows the checks
above for every language on one chart, with n. Languages that no check measures yet are listed
by name. How it's drawn is in
[`self_scan/graph_comparison_README.md`](self_scan/graph_comparison_README.md#the-coverage-chart).

## Per-kind metrics (#8161)

Every call and import edge has a kind and a confidence, and the gates report each kind on its own
(`docs/calls_out_rule_contract.md` and `docs/import_rule_contract.md`, "Edge kinds"). The gated numbers stay
what they were: confident `call` edges for the call graph, `import` edges for the import graph. The per-kind
lines are reported in the job summary and the `--json` output. They are not baselined or gated.

- **Per resolver step.** For each step (`class` ... `unique` confident; `nearest`, `unseen`, `receiver`,
  `overload` ambiguous): verdicts, precision, strict precision, unmapped, and the **recall share**, the share of
  reference edges a link of that step lands on. An ambiguous step's share is the recall it would add if
  promoted. A step with good precision and a large share is the lever, and a confident step with poor precision
  is the risk (fmt's `file` step: 74.7% over 383 judged).
- **Per fcall kind.** `call`, `decorator`, `reference`: confident precision and recall share, plus the recall the
  ambiguous links alone would add.
- **Per reference call kind (C, C++).** `clang_callgraph.py` labels each reference edge from libclang's cursors:
  `named` (the text names the callee), `ctor`, `dtor`, `conversion`, `operator`, or `macro` (inside a macro
  expansion whose invocation does not spell the callee). The gate reports **named-call recall**, **labelled-kinds
  recall** and **full-reference recall**, with the engine's misses per kind. On the gate corpus: C named 45.6%,
  macro 55.0%; C++ named 47.1%, ctor 12.5%, macro 12.6%, operator 0%, conversion 0%. The Go reference
  labels `dynamic` edges (next bullet); for the other languages every reference edge is `named`, and the table is omitted.
- **Direct-call recall (C, C++, Go).** Recall over the calls whose text names one callee. It is baselined as
  `direct_recall_pct` with its denominator, `direct_edges`, and is not gated. The gated `recall_pct` still counts every
  reference edge. Quote it only with both counts:

  | language | direct-call recall | direct calls / all reference edges | recall over all of them | left out |
  |---|---|---|---|---|
  | Go (cobra, gin) | 95.5% | 3,855 / 4,706 | 79.5% | `dynamic`: no site names the callee (an interface or func-value call), from ssa's `StaticCallee` |
  | C (hiredis, libuv) | 98.6% | 4,712 / 12,521 | 57.9% | `macro` edges, and a callee name the reference defines in more than one file |
  | C++ (fmt) | 83.5% | 2,129 / 3,545 | 60.8% | `ctor`, `dtor`, `conversion`, `operator`, `macro` edges |

  Measured 2027-01-02. What is left out is decided from the reference alone, never from what the engine linked.
  **The C figure covers 38% of the calls.** Most of the rest are libuv functions with one copy per platform: the engine
  keeps every copy as a `variant` row and, when they are equally near, links none, so those callers are missing. A C++ constructor
  call written in the source is left out too, and the engine links 40% of the `ctor` edges. Go cross-check: scored against scip-go
  v0.2.10, which records direct calls only, the same scans read 95.6% over 3,849 edges.

A study (temporal-crucible's WIRE, CGT, CGN, CGK, CGR, LAWS) quotes the kind set it uses. A recall with no kind
set named is not comparable to another.

## Import edges

The import graph had no edge-level check before this one. `graph_parity.py` pins the graph
*maths* against networkx, and `docs/import_rule_contract.md` pins the import *count*, but neither
asks whether an edge joins the two files the source actually joins.

- **Scoring is per import statement.** A statement names a set of files: a Go import is a
  package, a directory of files; `from a import b` can mean `a/__init__.py` or `a/b.py`.
  Precision is the share of engine import edges that land in one of the source file's resolved
  sets. Recall is the share of resolvable statements with at least one engine edge into their set.
- **Imports that resolve outside the repo are not scored.** That covers packages, the stdlib,
  bare npm specifiers and tsconfig aliases.
- **Resolution follows each language's rule, not the engine's.** Examples: Go's module path
  from `go.mod`, PHP's PSR-4 map from `composer.json`, Python's source roots (`import types` is
  the stdlib even when `pkg/types.py` exists), and a quoted C include tried in the including
  file's directory first. An angle-bracket C include searches only the include path the repo shows (its root,
  `include/` or `inc/`, or a directory one of its multi-segment includes resolves through): libuv's `<errno.h>` is
  libc's, not `include/uv/errno.h` (#8161). The tool's docstring lists every rule.
- **Why pinned repos and not language-crucible.** The crucible's samples are flattened into one
  directory per repo. `py/compile.h`, `../core.js` or a PSR-4 namespace path no longer exist
  there, so no parser can say what an import meant.
  `python tests/tools/import_graph_accuracy.py --fetch-only` clones the pinned repos into
  `IMPORT_GRAPH_CORPUS_PATH` (default `../import-graph-corpus`, a sibling of the checkout). Moving
  a pin moves the numbers, so regenerate the baseline in the same PR.
- **Each repo is scanned on its own**, in a subprocess pinned to the checkout under test.
  Scanning several repos as one lets an import resolve into a different repo, which no real scan
  can do.
- **Hub agreement (#3797).** Edge precision and recall do not say whether the engine's most
  depended-on files are the right ones. Per repo and language, both graphs (engine edges; the
  parser's resolved sets) go through the engine's own
  `graph_engine.pagerank` over the same file set. `hub_overlap_at_10` is the share of the top 10
  the two agree on; `hub_spearman` is the rank correlation over the union of both top 10s, ranked within that union. The
  language figure is the mean over repos with at least 10 files and a truth edge (PageRank does
  not pool across repos). It is recorded in the baseline, not yet gated; `--ci` prints a note when a figure has moved.
  **When a statement could mean several files**, the parser graph follows the scoring rule above: any file of the set
  is a right answer, so it takes the one the engine linked. Hub agreement therefore cannot show that the engine picked
  the wrong candidate, just as precision and recall cannot. A missed statement counts against the engine on every file
  of its set. The one exception is an Ada unit whose importer's path picks no file (`several-files-no-path-pick`, 180
  of 1,903 imports): the `.gpr` project decides, contract C8 draws no edge, and the statement is left out.
  **Go ranks packages and OCaml ranks modules** (`HUB_UNITS`; `hub_unit` in the baseline). A Go import names a
  package and an OCaml reference names a `.ml` + `.mli` pair. The engine links one representative file of it, and
  the parser's set holds every file. Ranked by file, the two graphs disagreed with every edge correct: Go read 47%
  and -0.46 at 100% precision and recall. Ranked by unit, the graphs of the three Go repos are identical, but only
  client_golang has the 10 packages the score needs (cobra has 2, gin 7), so Go's figure is over one repo. File-level
  PageRank in a Go scan still sits on the representative file (`prometheus/doc.go`): it ranks the package.

A disagreement is a lead, not a verdict. Check it against the source before quoting a number
(CLAUDE.md, "Comparative-correctness claims"). The known ones: a dynamic import the parser cannot
see (`__import__('x')`) counts against precision even when the engine got it right, and PHP
references to same-namespace classes that no `use` statement names are not statements, so an
engine edge for one counts as a false positive.

### Import coverage: the gap map (#3641 step 2)

Every tree-sitter-comparable language with an import statement that names files has a baseline row.
(Languages outside that set are not this sweep's: the mainframe ones are scored by their own ledger.)
The rows added last are listed here; the numbers move, so read them from `tests/import_graph_accuracy_baseline.json`.
No burned mainframe estate needs any of these gaps. Each is what the pinned repos showed.

| language | what the engine misses or gets wrong |
|---|---|
| fsharp | an external namespace matches a repo file by its last segment (`open Newtonsoft.Json` draws an edge to `Json.fs`); a module whose name differs from its file name is not found; a namespace `open` draws an edge to a like-named file (the open C# shape, contract C7) |
| scheme | none measured on the pinned sample (precision and recall 100%): every import set, `include` / `include-library-declarations` and the load words are read, and a library resolves to the file that declares it, not the file named for it (#10109, #10300). Open: Racket `lib` / `planet` paths, Guile renamers, `load` with a computed path, and a path-qualified import resolving to a same-named file that declares another library (catalog IMP-SC-027) |
| embedded_python | `from . import x` resolves to the package's `__init__.py`, not the submodule `x` (the capture is narrower than python's) |
| sqlite | no disagreement on the pinned repos, which only use `.read`; the sample is small |
| css | unquoted `.sass` imports, `*.import.scss` files, `meta.load-css()` and configured load paths are not read; outside Sass a target is read as a URL, so a package or bundler search path draws no edge |
| html | `<base href>` is not read; a file name holding a comma or ` as ` is split at capture; inline `import` statements and import maps are not read; `<link rel>` values that load nothing (`canonical`, `alternate`) are captured too |
| ada | a unit declared by several files draws an edge only when the path or the `.gpr` `Source_Dirs` pick one: no edge for a source shared by projects that take different files, or under a project with computed or external directories, `Naming`, or excluded or listed source files; a build defined outside the repo's `.gpr` files is not seen |
| makefile | no disagreement on the pinned repo |
| hcl | no disagreement on the pinned repo (#10126): a relative module `source` is an edge to each `.tf` file of the folder (contract C7, R and HCL exception); a registry address or git URL draws none; `.hcl` and `.tfvars` files in the folder are not targets, and a `source` in Terragrunt `terraform {}` blocks is not captured |
| r | no disagreement on the pinned repo (#10126): `library(pkg)` of a package whose `DESCRIPTION` is in the repo is an edge to each `R/*.R` file; `source()` of a script is not captured by the engine, and a package built from a `DESCRIPTION` outside the scan has no edge |

Not measured, with the reason: apex has only the reflective `Type.forName(`, which names a class at run
time; dockerfile's capture names images and build stages, not files in the repo.

## Call resolution in TypeScript

The Python check scores the engine's links against pyan3, a static analyser that infers edges
without full types. The TypeScript check uses the compiler itself: `tests/tools/ts_callgraph.js`
builds a program from every `.ts`/`.tsx` file of the repo under its root `tsconfig.json`, and asks
the type checker which declaration each call and `new` resolves to. Scoring is the same (`agree`,
`wrong`, `unconfirmed`, per confident and ambiguous link), with one verdict pyan cannot give:

- **`external`**: the checker resolved the call only to declarations outside the repo, such as
  `lib.d.ts` or `node_modules`. `input.data.trim()` on a string is `String.prototype.trim`, so an
  engine link to the repo's own `ZodString.trim()` is provably wrong. These are reported as
  `confident_strict_precision_pct`, which is agree / (agree + wrong + external). The number is
  baselined but not gated yet.
- **`unmapped`** counts engine links with an end the checker has no function for. Before
  `def_shape` (#3757) there were 216 of these on zod, almost all links to bodyless signatures
  (interface methods, `abstract` methods, type members). Now 10 remain.
- **The corpus is the pinned import-graph repos, not language-crucible.** The crucible's
  TypeScript samples are flattened, so no relative import resolves and the checker would see
  almost nothing. Fetch with `import_graph_accuracy.py --fetch-only`. The checker's version is
  pinned (`TYPESCRIPT_VERSION`). A different version prints a warning under `--ci`, and
  `--regenerate` refuses to run with it. TypeScript 7 (the native Go port, npm's `latest`) can't serve as the reference:
  its package ships no JavaScript compiler API. The script exits with a message saying so.
- **It is a reference, not ground truth.** An `any` receiver or an unresolved package import
  (zod is not `npm install`ed) leaves the checker silent. Those links count as `unconfirmed`,
  never as `wrong`.

## Call resolution in Java, and SCIP (#3783)

Java is scored against **scip-java**. It's the SCIP index (<https://github.com/sourcegraph/scip>)
that javac's own symbol resolution produces, read by one shared adapter,
`tests/tools/scip_callgraph.py`. The adapter decodes the protobuf itself, so it needs no
dependency. Every language with a SCIP indexer can use the same adapter.

How it reads an index:
- **Edges:** a reference in call position (`f(`, `f<T>(`, `new X(`) inside a named callable
  definition's `enclosing_range` becomes an edge. A method reference (`Foo::bar`), a type and
  a field are not calls.
- **Callers:** calls inside an anonymous function belong to the named unit around it (C8).
- **External calls:** a callable defined outside the repo (the JDK) makes the call
  `external`.
- **Names follow the engine:** a constructor takes its class's name, each overload keeps its
  own line, an anonymous class's methods are units, and abstract or interface methods are
  not.

How the index is built: `scip-java index` re-runs the Maven build with a forked javac, and
that breaks on builds that turn warnings into errors. So the adapter builds it itself:
1. one reactor `mvn -fae compile dependency:build-classpath`;
2. javac with the `semanticdb-javac` plugin, per module, main and test sources together;
3. `scip-java index-semanticdb`.

A module that doesn't compile is listed under `skipped` in the contract. The first run
fetches the pinned jars from Maven Central, which rate-limits bursts; `MAVEN_FLAGS` retries
429s. After that, gson builds in about 45 seconds.

**Numbers vs scip-java on gson** (7,858 reference edges):

| metric | first (#3783) | after overload choice (#3835) | after generic constructors (#4124) |
|---|---|---|---|
| confident precision | 59.8% (4,778 judged) | 92.7% (3,474 judged) | 93.2% (3,727 judged) |
| recall | 36.3% | 41.0% | 44.2% |
| resolution recall | 38.7% | 43.6% | 45.3% |
| strict precision (JDK calls counted wrong) | 54.4% | 82.9% | 84.0% |

#4124 has two parts:
- **Generic constructors are extracted.** `calls_out` now takes `new TypeToken<X>() {}` and
  `new ArrayList<>(xs)`.
- **The reference picks the right constructor.** For an anonymous subclass, scip-java
  references the class, not a constructor. The adapter used to map every such reference to
  the class's last constructor. It now picks the constructor by argument count. Without that
  fix, 137 right links to `TypeToken()` scored as wrong overloads.

**Overloads were most of the first gap.** 1,653 of the first 1,923 `wrong` links went to
a different **overload of the right method** in the same class, which is why
`call_graph_resolution.py` reports an overload-blind view for `OVERLOADED_LANGS` (baselined,
not gated).

#3835 made the resolver choose an overload by argument count:
- **What the detector records:** for Java, the argument counts each callee is called with
  (`calls_out_arities`).
- **One match:** the call links to the one overload declaring that many parameters. A
  method that calls two overloads links to both.
- **Several matches, or none:** a count that matches several overloads (`fromJson(String,
  Class)` vs `fromJson(Reader, Type)`) or none (varargs) becomes the ambiguous step
  `overload`. That's a row, never an edge: triage's `ambiguous/overload`, 1,396 reference
  edges.

The overload-blind view now equals the strict one: no confident link lands on the wrong
overload.

**What scip-java can't see:** calls through an abstract type or an interface (`typeAdapter.read()`)
point at a bodyless declaration. Those links come out `unconfirmed`, not `wrong`.

**SCIP or a native tool, per language?** The deciding check ran scip-typescript 0.4.0 on
zod through the same adapter and compared it edge by edge with `ts_callgraph.js`:
- **Its edges are trustworthy:** 96.5% of them are in tsc's graph too.
- **It covers only 52.4% of tsc's edges.** 88% of the gap is callers that scip-typescript
  doesn't record as definitions with an extent: zod's `inst.refine = (...) =>` member
  assignments, quoted keys, and object-literal methods.

**The decision:**
- Use a SCIP indexer when it runs the language's compiler and records definitions fully,
  as scip-java does.
- Keep a native adapter where one already sees more, as tsc does for TypeScript.
- Before adopting SCIP for a new language, repeat the cross-check where a native reference
  exists:

```sh
python tests/tools/scip_callgraph.py contract <index.scip> <source-root> --lang <lang> > scip.json
python tests/tools/callgraph_refs.py <lang> <repo> > native.json
python tests/tools/scip_callgraph.py compare native.json scip.json
```

`compare` splits each side's one-sided edges by why the other side lacks them: the caller is
not a def there, the callee is not, or both are defs and there is no edge.

### The SCIP pilot for TypeScript, JavaScript and Python (#3641)

**Verdict (2026-12-02): neither indexer replaces a reference.** tsc 6.0.2 and pyan3 2.9.0 stay.
The rule was fixed before the numbers were read: replace only if the new edges hold up in
source **and** the indexer covers at least 90% of the incumbent's correct edges. The JS/TS
precision gap that #3641 recorded (79.5% / 86.2% against tree-sitter) was closed by other
work; SCIP had no part in it. These are one-off measurements, not a gate.

Pinned: `@sourcegraph/scip-typescript@0.6.2` and `@sourcegraph/scip-python@0.6.8` (npm).
Corpora: the pinned zod, express, axios and flask of `tests/import_graph_corpus.json`, and
the language-crucible Python folders. Index a **copy**: the indexers read or need a
`tsconfig.json` (give it an explicit `files` list) and write beside the source.

```sh
scip-typescript index --output index.scip        # in the copy
scip-python index . --project-name p --environment env.json --output index.scip   # env.json: []
```

**TypeScript and JavaScript** (reference: tsc, `allowJs` for JavaScript):

| corpus | tsc edges | SCIP edges | in both | only tsc: caller / callee / no edge | only SCIP | SCIP covers |
|---|---|---|---|---|---|---|
| zod | 2661 | 1206 | 1169 | 1226 / 164 / 102 | 37 | 43.9% |
| axios | 499 | 143 | 117 | 331 / 45 / 6 | 26 | 23.4% |
| express | 29 | 1 | 1 | 23 / 5 / 0 | 0 | 3.4% |

All 63 SCIP-only edges (37 zod, 26 axios) are calls tsc has too, at the same line, under a
nested function inside the caller SCIP names. scip-typescript gives a local function a
`local` symbol with no `enclosing_range`, so its calls go to the surrounding method. It adds
no call here, and names the caller less precisely. The zod figures are not comparable with
#3783's (another indexer version and `tsconfig.json`).

**Python** (reference: pyan3):

| corpus | pyan3 edges | SCIP edges | in both | only pyan3 | only SCIP |
|---|---|---|---|---|---|
| flask | 749 | 863 | 311 | 438 | 552 |
| fastapi | 1758 | 825 | 688 | 1070 | 137 |
| the other 18 folders | 1807 | 1300 | 1181 | 626 | 119 |

- **SCIP finds real calls pyan3 misses.** 808 edges are SCIP's only; 758 of them are between
  two functions pyan3 also defines. Two deterministic samples of 24 of those were correct, 24 of
  24 each: calls through a module attribute (`flask.jsonify(...)`), construction of an imported
  class (`FastAPI()`), decorator factories called inside a test body.
- **Most pyan3-only edges are not calls in the caller's body.** Of the 2,000 with both ends
  known: 822 are in the caller's decorator, 629 name the callee without calling it (165 of
  those targets are a `@property`, which does run), 292 never name it in the caller, 152 are
  only in the signature and 105 are called in the body. Samples of the last group are mostly
  pyan3 errors (the built-in `open`, `unittest.mock.patch` and `app.get` linked to same-named
  repo functions); SCIP does miss inherited constructors and some instance-method calls.
- **Why it still does not replace pyan3.** `call_graph_resolution.py` also judges the engine's
  decorator and reference links against the reference's edges, and a call-only SCIP contract
  has neither. Coverage of pyan3's *correct* edges is not established: the raw figure is
  50.5% (2,180 of 4,314), and how far the rest are real calls rests on samples, not on a
  ruled ledger.
- **Use it as a second opinion:** `compare` a pyan3 contract with a scip-python one when a
  Python link is in dispute.

**Traps** (the adapter handles the first two):
- scip-python marks only the first `def` of a name as its definition, so an `@overload`
  implementation or a property setter has no extent.
- A nested function can get the enclosing method's symbol.
- A repo module named like a standard-library one (twisted has its own `http` module) is indexed as the
  library's: 5 defs where pyan3 finds 148.
- A `src/` layout needs `pyrightconfig.json` with `{"extraPaths": ["src"]}`, and flask's
  `pyproject.toml` failed to parse. With both fixed in a copy, flask went from 307 edges to 855.
- Not followed: an inherited `__init__`, and a call in a nested function's parameter default
  (it is given to the nested function; Python runs it in the outer one).

## Call resolution in Go (#3782)

Go is scored against the call graph of `golang.org/x/tools` 0.37.0, built by
`tests/tools/go_callgraph/main.go` (run through `go run -C`, so it needs a Go 1.24+ toolchain on
PATH; the repo's own `go.sum` pins the module). It type-checks every package of the repo,
`_test.go` files included (the engine scans them too, and leaving them out left 1,019 engine
ends unmapped against 2 with them), builds SSA, and takes the VTA graph over a CHA seed.
Functions are named bare (`Execute`, not `Command.Execute`) at the line of their `func`
keyword, as the engine names them. A closure's calls belong to its enclosing function, a
generic instantiation to its declaration, and a call that resolves to a function without a
body in the repo is `external` (the strict-precision count).

**What the Go reference cannot see (cobra, 1,636 reference edges):** build tags are the host's
(linux/amd64), so a call in a file a build constraint excludes (a `_windows.go`) is not in the reference. VTA only follows an interface
call to types that reach it in the analysed program, so a library method called by clients
outside the repo has no incoming edge. Calls through `reflect` or a value that comes from
outside get none. Read those as the reference's blind spot, not engine error. The `external`
verdicts are the engine's: 123 confident links land on a name (`Len`, `Error`) that the checker
resolves to the standard library, the bare-name collision the strict precision counts.

**A package is its directory (#8161, G1).** The import edge names one representative file of a
package (`go_modules.py`), but every non-test file of the directory is visible to an importer. Each
Go file maps its import names (an alias, else the path's last element without a `/vN` or `.vN`
suffix) to the package: `pkg.F()` resolves among that package's files only (several of them
defining `F` are build-tag variants, a `tie`), `pkg.T.M()` to type `T`'s method there, and a name
bound to a package outside the scan (`errors.New`, `http.Get`) reaches nothing in the repo. A
method is owned by its receiver type (`func (s *S) f(`), and the receiver variable is recorded as
`self`, so `s.g()` is the `class` step and two `Close` methods in one file are two classes (an
untyped `x.Close()` stays the ambiguous `receiver` guess). Measured on cobra + gin: confident
precision 98.9% -> 99.5% (3,397 -> 3,541 judged), strict 94.6% -> 96.4%, recall 71.4% -> 74.8%,
resolution recall 80.0% -> 83.9%; ambiguous precision 58.0% -> 48.4%, as the easy ambiguous rows
became confident ones. Not yet read: a package clause that differs from its directory (`package
lib` in `lib2/`), which still falls back to the import-stem match.

### The SCIP pilot for Go (#10127)

**Verdict (2026-12-05): scip-go does not replace go-callgraph.** It adds no edge, and it
cannot follow a call through an interface or a func value. The rule is the one of the pilot
above: replace only if the new edges hold up in source **and** the indexer covers at least
90% of the incumbent's correct edges. A one-off measurement, not a gate.

Pinned: `scip-go` v0.2.10 (`github.com/scip-code/scip-go/cmd/scip-go`), go1.26.10, against
go-callgraph on `golang.org/x/tools` 0.37.0 (VTA). Corpora: the pinned cobra and gin of
`tests/import_graph_corpus.json`. Index a **copy**:

```sh
scip-go --output index.scip                                          # in the copy
python tests/tools/scip_callgraph.py contract index.scip <copy> --lang go > scip.json
python tests/tools/scip_callgraph.py compare <go-callgraph.json> scip.json
```

| corpus | defs (go-callgraph / scip-go) | go-callgraph edges | scip-go edges | in both | only scip-go | raw coverage | external calls |
|---|---|---|---|---|---|---|---|
| cobra | 594 / 594 | 1636 | 1519 | 1519 | 0 | 92.8% | 1021 / 977 |
| gin | 1319 / 1294 | 3070 | 2330 | 2330 | 0 | 75.9% | 3113 / 3000 |

- **Every scip-go edge is a go-callgraph edge.** It is an independent confirmation of those
  edges and finds none that VTA misses.
- **cobra clears the bar** even if every missing edge is real. 113 of its 117 are calls of a
  func value (`c.Run(c, args)`).
- **gin does not.** Its 740 missing edges: 379 calls of a func value, 253 through a repo
  interface, 68 through an outside interface (`w.WriteHeader` on an `http.ResponseWriter`), 34
  `err.Error()` and 6 from `testdata`. To reach 90%, no more than 258 of them could be real.
- **Samples of 24, ordered by a hash of the edge, judged in source:** 23 of 24 repo-interface
  edges name a method that can run there (one is possible by type only), and 8 of 24
  func-value edges do. Those two buckets alone then hold about 370 real calls, so coverage of
  correct edges is about 86% at most. This is a sample estimate, not a ruled ledger. The
  outside-interface and `err.Error()` buckets were not ruled.
- **go-callgraph over-approximates func values.** 151 of the 379 are one line,
  `value.handlers[0](nil)` in `tree_test.go`. Every tree that line sees is built from
  `fakeHandler`, so at most one of the 151 targets can run there. All 11 of them in the sample
  were wrong. The other 5 wrong ones are handlers a test registers and never runs.

**Traps** (the adapter handles the first two):
- A generic call `f[T](x)` has its type arguments between the name and the `(` (34 gin edges).
- Every `func init()` of a package shares one symbol.
- `scip-go` does not index `testdata` packages: gin's 25 missing defs are all in one such file.

### The SCIP pilot for C and C++ (#10127)

**Verdict (2026-12-05): scip-clang clears the bar on all three corpora; it adds edges libclang
lacks, and it needs more adapter work than any earlier lane.** The rule is the one of the pilots
above: replace only if the new edges hold up in source **and** the indexer covers at least 90%
of the incumbent's correct edges. A one-off measurement, not a gate; nothing in the engine, the
reference or a golden changed. Whether to retire `clang_callgraph.py` is the owner's call.

Pinned: `scip-clang` v0.4.3 (x86_64 release binary), libclang 18.1.1 (`clang_callgraph.py`),
host gcc/g++ for the builtin headers (no clang on the box). Corpora: the pinned hiredis and libuv
(C) and fmt (C++) of `tests/import_graph_corpus.json`. Index a **copy**; scip-clang needs a
compilation database, which the adapter writes with the flags libclang parses with:

```sh
python tests/tools/scip_callgraph.py compdb <copy> --lang c > compdb.json   # or --lang cpp
scip-clang --compdb-path=compdb.json --index-output-path=index.scip          # in the copy
python tests/tools/scip_callgraph.py contract index.scip <copy> --lang c > scip.json
python tests/tools/scip_callgraph.py compare <clang_callgraph.json> scip.json
```

| corpus | defs (libclang / scip) | libclang edges | scip-clang edges | in both | raw coverage | share of scip edges libclang has |
|---|---|---|---|---|---|---|
| hiredis | 584 / 584 | 981 | 1066 | 980 | 99.9% | 91.9% |
| libuv | 3376 / 3231 | 11392 | 11447 | 10747 | 94.3% | 93.9% |
| fmt (with vendored gtest) | 4231 / 3022 | 9039 | 9935 | 8208 | 90.8% | 82.6% |
| fmt (without it) | 2745 / 1601 | 2901 | 4090 | 2732 | 94.2% | 66.8% |

- **Coverage is raw, so a lower bound** on the share of libclang's correct edges. fmt with
  vendored gtest is marginal (90.8%); without gtest it is 94.2%.
- **Source check:** 24 scip-only edges (8 per corpus, a fixed-seed hash order) were read in
  source: 23 are real calls. The one debatable is a template specialisation linked to the
  primary template. scip-clang also sees what libclang's single parse cannot: a `#ifdef _WIN32`
  body, a call in a template that is only instantiated elsewhere.
- **Residual gaps:** macro-generated definitions (libuv `RB_GENERATE_STATIC`,
  `UV_LOOP_WATCHER_DEFINE`: the braces are in the macro, so no def); libclang's implicit
  conversion ctor / operator edges (no source token); scip-clang merges one file's platform
  builds, so a few scip-only edges hold for the Windows build only.

**Traps** (the adapter handles all of them, with tests in `test_scip_callgraph.py`):
- scip-clang writes no enclosing range, so a def's extent comes from source (C braces, ctor
  `: a{0} {` initialisers, raw strings, `= default` is no body).
- A reference inside a macro's arguments lands on the macro-name token; a name only *passed*
  there (`CHECK(start(h, on_close))` passes `on_close`) is no call.
- A class-template ctor/dtor definition is spelled `` Box#`Box<T>`(h) `` while its references are
  `Box#Box(h)`; a `using ns::f;` creates a bodyless global symbol that swallows `f`'s calls.
- A def macro (`TEST_IMPL(kill) {`) sits at the macro token: named by its argument; a wrapper
  macro that expands to a second function (`*_iouring`) gets no extent of its own.
- Per-platform files define one external name; a call links the bodies of its own build only
  (a Windows-only caller links Windows bodies; a file naming `_WIN32` links all). One compdb
  entry is written per platform build a file names, with `-D_MSC_VER=1800` for Windows-only sources.

### The SCIP pilot for Ruby (#10127)

**Verdict (2026-12-06): scip-ruby is a usable Level-2 reference for Ruby, and it is a lower bound.** Ruby
has no incumbent reference (Level 1 only, against tree-sitter), so the comparison side is the engine's own call
graph, with a source check of both sides' disagreements. A one-off measurement, not a gate: nothing in the
engine, the baselines or a golden changed, and Ruby is not a gate lane. Whether to build the lane is the owner's call.

Pinned: `scip-ruby` 0.5.1 (`scip-ruby-x86_64-linux` release binary, sha256
`3b0eec58c00d2c742e182fc9070a048d933ff6485098bcc3e3c8b28fbcf32c8e`, Sorbet 0.6 inside; no Ruby install needed). Corpus: the pinned
`rack/rack` (`a9833c8f`) of `tests/import_graph_corpus.json` (95 `.rb` files, `lib/` and `test/`). Index a **copy**:

```sh
scip-ruby --index-file index.scip --gem-metadata rack@3.2 .          # in the copy; 0.3 s
python tests/tools/scip_callgraph.py contract index.scip <copy> --lang ruby > scip.json
python tests/tools/scip_callgraph.py compare <engine-contract.json> scip.json
```

| | defs | edges | in both | share of the side's edges |
|---|---|---|---|---|
| gitgalaxy (engine) | 817 | 694 | 351 | 50.6% |
| scip-ruby | 779 | 530 | 351 | 66.2% |

- **scip-ruby's extra edges are real.** 24 scip-only edges (a fixed-seed hash order) were read in source: all 24
  are calls (paren-less `forwarded_priority.each`, `hash[k] = v` as `[]=`, `include?` resolved through an alias, a call
  in a default argument, `self.new(...)` as `initialize`).
- **The engine-only edges are mostly name matches.** Of 24 engine-only edges read in source, about 5 are real
  (`req.POST`, `@h.update` on a `Rack::Headers`, `parser.result`, `default_query_parser.new_depth_limit`); the rest link
  `headers.each`, `params.map`, `lines.size`, `body.bytesize`, `@env.has_key?` or `@condition.call` to a same-named rack
  method although the receiver is an array, hash, string or lambda. That puts the engine's correct edges near 420 and
  scip-ruby's raw coverage of them near 83% (a sample estimate, not a ruled ledger).
- **scip-ruby misses calls on a receiver Sorbet cannot type** (an instance variable assigned elsewhere): the five real
  engine-only edges are of that kind. It is a precision reference, and its recall is a lower bound.
- **Engine gaps this found** (no gate or burned estate needs them): no def at all for `lib/rack/directory.rb` (scip-ruby
  has 10); a `def self.[](...)` operator def is named `self`, and `def []`, `[]=`, `<<`, `=~` are missing; the engine counts
  the inline JavaScript of `show_exceptions.rb` and workflow YAML steps as defs.

**Traps** (the adapter, `scip_lang.py`, handles them; tests in `test_scip_lang.py`):
- scip-ruby writes an `enclosing_range` for an `attr_accessor` line, a `let` and a spec block (`<it '...'>`) as well as a
  `def ... end`; only a range that starts with `def` is a body.
- It writes no symbol kinds, and a reference to a method is a call with no `(` (`obj.name`, `name?`, `puts x`); a symbol
  literal (`:name`, `method(:name)`) is not one.
- A singleton method is `` Mod#`<Class:Mod>`#name(). ``; the engine names it `name`.

## Call resolution in C (#3784)

C is scored against **libclang** (`tests/tools/clang_callgraph.py`, the pip `libclang==18.1.1`
bindings with a bundled library; `pip install libclang==18.1.1`). Each `.c` file is one translation
unit, with every directory holding a header as an `-I` path; no compilation database is needed for a
call graph. Directories named `win` are not parsed (they need `<windows.h>`).

- A def is a function with a body, in a `.c` file or a header. A prototype is not (#3757).
- A static callee is that translation unit's own definition; any other callee is linked by symbol name to
  every external-linkage def, which is the link group across translation units. Where per-platform files
  define one external name (`uv__io_poll`), the reference links the call to each.
- A callee with no def in the repo (libc, a system header) is `external`. A call through a function
  pointer names no function and is skipped. A macro that expands to a call is a call.

**First numbers vs libclang** (hiredis + libuv, 2,163 confident links judged): precision 100.0%, recall
25.3%, resolution recall 58.8%, 2,790 confident links unmapped.

**What the reference cannot see:** it parses one preprocessor configuration (Linux), so code under
another platform's branch has no reference def (its engine links are `unmapped`); Windows-only sources are a second link group since #3784 (below). The libclang adapter also skips calls through function pointers and dispatch tables (`cft->do_connect(...)`, `conn->scheme->run->connect_it(...)`), so the C recall gate does not score indirect calls at all: before #9042, a hand-checked sample on curl (`01798a0`, #8956) found 20/20 sampled dispatch call sites (10 `cft->`, 10 `->run->`) landed in `fcall_external` (0 linked, 0 wrong) and 0/10 dispatch-table initializers produced edges to their implementations (33/36 sampled implementations had `func_fan_in = 0`). And
the recall gap has engine-side causes the reference is right about: libuv's `TEST_IMPL(name)` functions
(612 reference defs the engine does not extract) and libuv's docs code directory (113 defs, files the engine does not ingest).
Headers libclang cannot find (the bundled build has no compiler headers) leave some types unknown, but a
call to a declared function still resolves.

**Miss triage on hiredis + libuv (#9327, libclang 18.1.1).** Recall 53.0% -> 56.1% (resolution recall 55.2% ->
58.5%), 13,286 -> 12,544 reference edges, confident links unchanged (7,040 -> 7,041 judged, precision and strict
precision 100.0% / 100.0%). The gain is reference-side: two adapter defects scored one engine link as several misses.
The engine did not change.

- A def's key is its start line, and a leading `__attribute__((destructor))` under `#if defined(__GNUC__) && !defined(_WIN32)`
  moved libuv's `uv_library_shutdown` from line 1131 (Linux parse) to 1133 (Windows parse): two def keys, every edge scored
  twice (465 `confident_other_target`). The adapter now keys a def by its name's own line.
- A caller in a translation unit that defines the callee externally (`linux.c` calling `uv_get_free_memory`) was also linked to
  every other platform's copy (132 edges). The unit's own def now wins; a caller with no def of its own still links every variant.

| bucket (missed edges) | before | after | status |
|---|---|---|---|
| `ambiguous/tie` | 4,724 | 4,729 | per-platform definitions, kept as `variant` edges by design (#8161) |
| `confident_other_target` | 836 | 103 | residual: hiredis `hi_malloc` / `hi_free` (`static inline` in `alloc.h` against `alloc.c` under `#if`; both defensible), `uv_barrier_wait` |
| `caller_unmapped` | 375 | 363 | open: functions a multi-function macro defines (`TEST_FS_IMPL`, `UV_LOOP_WATCHER_DEFINE`, X-macros) |
| `resolved_outside` | 129 | 129 | open: the callees of the same macro-defined functions (`uv_idle_init`, `uv__run_check`) |
| `not_extracted/other` | 137 | 137 | open: macro aliases (`uv__stream_fd` -> `uv___stream_fd`) and `RB_GENERATE` tree functions |

The open rows are one class, a def written by macro expansion, which needs expanding a macro's definition into units
(related to the macro-body work in #6770). Calls through function pointers are in no bucket: the adapter skips them (#9042; see "C function pointers" below).

**Declaration-wrapper macros (#9327, second slice).** `#define HEAP_EXPORT(declaration) __attribute__((unused)) static declaration`
takes a whole declaration, so `HEAP_EXPORT(void heap_init(struct heap* heap)) {` never matched `func_start` (its macro branch
accepts plain identifiers only) and libuv's `heap-inl.h` lost the unit. The detector now blanks the wrapper's `HEAP_EXPORT(` and
closing `)` (same length) when the file defines it as `[attrs] [static] <param>` in every variant, so the inner declarator names
the unit. C recall 57.6% -> 57.8%, resolution recall 58.5% -> 58.7%, strict precision 100.0% -> 100.0% (7,227 -> 7,248 judged).
The next buckets, with counts from the same run: the standalone function generators (`UV_LOOP_WATCHER_DEFINE`, `RB_GENERATE`:
about 129 `resolved_outside` and 78 `caller_unmapped` edges) stay out on purpose, since #9293 weighed them as `extra_functions`
in the tree-sitter and DOOM-rosetta audits; the 4,854 `ambiguous/tie` rows are the by-design variant edges; `hi_malloc` (103)
and the `#if`-variant aliases such as `uv__stream_fd` (99) are configuration choices of the reference parse.

**Macro-named defs are not by-name call targets (#9327, third slice, reference side).** The adapter names `TEST_IMPL(kill) {`
(which defines `run_test_kill`) `kill`, as the engine does, and then linked every libc `kill` / `uname` / `dlerror` /
`clock_gettime` / `getaddrinfo` / `gettimeofday` call to that test unit by name: 22 false reference edges (14 of them the
`ambiguous/unseen` bucket, 8 of them also linked by the engine). A def whose compiler symbol differs from its engine name no
longer takes calls by name. The engine did not change: 12,544 -> 12,522 reference edges, recall 57.8% -> 57.8% (7,242 -> 7,234
linked, `ambiguous/unseen` 14 -> 0), judged confident links 7,248 -> 7,234, strict precision 100.0% -> 99.9% (the 8 `external`
are real: the resolver's `unique` step links a bare `kill(...)` to the only repo def of that name, a macro-named test unit;
the old reference made the same false link, so it scored `agree`). Open, engine side: those 8 edges (a unit named by a macro
argument is not callable under that name) and 13 `not_extracted/same_name` (`TEST_FS_IMPL(fs_file_sync)` calling the static
helper `fs_file_sync`: two units, one name, one file, a tie after #9574).

**Macro-named units are not by-name call targets (#9327, fourth slice, engine side).** The detector tags a unit written
`MACRO(arg) {` whose repo `#define` pastes `arg` into the symbol (`run_test_##name`, found through the same sig-template and
body-function tables as slice 2) with `def_shape` `macro`. The resolver's index skips that shape as a target (the unit stays
a caller), and the detector keeps the unit's own-name calls: `TEST_FS_IMPL(fs_file_sync) { fs_file_sync(); }` calls the
static helper, it is not recursion. Both slice-3 leftovers close: `external` 8 -> 0 and `not_extracted/same_name` 13 -> 0;
recall 57.8% -> 57.9%, judged confident links 7,234 -> 7,249, strict precision 99.9% -> 100.0%.

**Remaining C buckets, counted, and one rejected fix (#9327, fifth slice, no engine change).** Run on hiredis + libuv at
libclang 18.1.1, 12,522 reference edges, recall 57.9%. Every remaining bucket is by design, a reference configuration
choice, or a known-open class:

| bucket | edges | what it is |
|---|---|---|
| `ambiguous/tie` | 4,876 | per-platform definitions kept as `variant` edges (#8161) |
| `resolved_outside` | 111 | callees of macro-generated functions (`UV_LOOP_WATCHER_DEFINE`: `uv_idle_*`, `uv_prepare_*`, `uv_check_*`), kept out by #9293 |
| `not_extracted/other` | 99 | `uv__stream_fd` `#if` alias (20), `RB_GENERATE` tree functions (about 40), `RETURN_SKIP_IN_APPCONTAINER` (5) |
| `confident_other_target` | 94 | hiredis `hi_free` / `hi_malloc` / `hi_calloc` / `hi_strdup` (32, `alloc.h` static inline against `alloc.c`), libuv `uv_barrier_*` (31), `uv_sem_*`, os390 (the rest): one name defined under `#if` / `#else` |
| `caller_unmapped` | 78 | callers a macro generates (`X(n)` in benchmark-udp-pummel, `DEFINE_GLOBALS_AND_CBS`, `SOCKOPT_SETTER`, `UV_LOOP_WATCHER_DEFINE`) |

**Rejected: a tie for a name one file defines twice, on the `unique` / `import` / `proximate` rungs** (#9574 did it for the
caller's own file). It removed the 31 `uv_barrier_*` confident wrong picks, but the same 41 edges were `agree` rows
(`agree` 7,249 -> 7,208, recall 57.9% -> 57.6%, `ambiguous/tie` +83): the first arm is the one the reference scores in
about as many edges as it does not, so a tie only trades links for links. It also contradicts the pinned behaviour of
`test_c_variants_in_another_file_do_not_tie_the_caller_elsewhere`. Not shipped; choosing the arm needs the `#if`
condition, which the engine does not evaluate.


### C function pointers (#9042): reported, not gated

The engine records four things about C function pointers (`docs/function_call_graph.md`, "Edge kinds"). The libclang
call graph above scores none of them, so no gated metric measures them and the C baseline does not hold them.

- A bare call through a parameter or variable stays external instead of linking a function of the same name. It adds
  no row, so it has no count.
- A function used as a value (a table initializer, a field assignment, a local initializer, a callback argument) is a
  `reference` row.
- A field written with a name is a `fptr_binding_data` row.
- A call through a typed field may get `fcall_dispatch_candidates` rows, never an edge.

`call_graph_resolution.py c` counts the last three on its pinned repos and prints them under its tables (`--json`:
`c_pointer_rows`). A row with an end in a file the reference does not score is left out. These are counts, not
precision: a drop or a rise fails nothing.

| hiredis + libuv, libclang 18.1.1 | rows |
|---|---|
| `reference` rows from file-scope tables, `file` / `import` step | 17 / 6 |
| `reference` rows from functions, `file` / `import` step | 1,387 / 2 |
| field bindings (of them, naming a function) | 423 (102) |
| dispatch candidates (caller/callee pairs) | 7 (6) |

Precision was measured once per slice, not by this gate. `reference` rows were compared with libclang by
`tests/tools/c_fptr_measure.py`, and every candidate row was read in source:

| shape | hiredis + libuv rows | correct | wrong | unjudged | PR |
|---|---|---|---|---|---|
| file-scope initializer entries | 23 | 23 | 0 | 0 | #10137 |
| field assignments and local initializers | 91 | 72 | 0 | 19 | #10144 |
| callback arguments | 1,298 | 1,227 | 0 | 71 | #10157 |
| dispatch candidates (read in source) | 7 | 7 | 0 | 0 | #10151 |

Unjudged rows are ones libclang gave no verdict on, not rows shown correct. The curl measurements, what each shape
does not read and the hand samples are in `docs/c_indirect_calls_design.md`.

## Call resolution in C++ (#3784)

C++ is scored against the same **libclang** adapter in `cpp` mode (`tests/tools/clang_callgraph.py cpp`,
`pip install libclang==18.1.1`; the wheel ships no C++ system headers, so the host g++'s `#include <...>`
list is passed as `-isystem`). Each `.cc`, `.cpp` or `.cxx` file is one translation unit.

- Edges link by USR, so an overload resolves exactly; a call to a template resolves to the pattern, whatever the
  instantiation. Internal linkage (`static`, an anonymous namespace) stays the translation unit's own definition.
- A definition is named as the engine names it: bare, except an out-of-line member (`int Foo::bar() {...}`) is
  `Foo::bar`. A callee with no def in the repo (std, libc) is `external`.

**First numbers vs libclang** (fmt, 1,741 confident links judged): precision 91.1% (96.3% overload-blind, 81.5%
strict), recall 16.3%, resolution recall 63.8%, 90 wrong-overload links, 204 external, 1,680 unmapped.

**What the reference cannot see:** it parses one preprocessor configuration, and it deliberately does not mimic
the engine's leading `::name` for out-of-line members of template classes, so those links count as unmapped.
The low recall is mostly engine-side and is not tuned away: gtest `TEST` macros in `test/`, the `::name`
convention and template-overload line mismatches. They feed a later miss sweep. A template conversion operator is
named without its template arguments (`operator Box`), as the engine does.

**gtest bodies (#3784):** a `TEST(suite, name)` body is the reference's `suite_name_Test::TestBody`; the adapter now
reads the macro line and names it `name`, as the engine does, so 6,117 of the former 6,409 `caller_unmapped` misses map.
That alone dropped confident precision 91.1% -> 79.1%: their `fmt::format(...)` calls reached an unrelated `format`
member such as `formatter<X>::format` through the import-stem step. With a namespace-qualified call no longer landing
on a class member there (`_NAMESPACE_QUALIFIED_LANGS`, C++ only), the first numbers on the larger judged set
(2,325 confident links, was 1,741) are precision 84.1% (92.9% overload-blind, 75.2% strict), recall 20.1% (was 16.3%),
resolution recall 58.8%, 203 wrong-overload links. The `import` links to chrono/ranges `formatter::format` are gone.
**Scope marker (#3784):** the detector also marks a C++ call written `ns::f()` by prefixing its qualifier with `::`
(`::fmt`, `::a.b`, `::` for a global `::f()`); `x.f()` and `p->f()` stay unmarked. The resolver then tries a free
function the caller can see (its own file, or one it imports) before the untyped-receiver method ladder, so `fmt::format`
no longer lands on a `format` member of the caller's own file (the `file` step), and an unmarked `x.f()` can reach a
member by import stem again. A marked call with no visible free definition falls back to the method ladder; a free
function the caller cannot see is never linked (`std::move` must not reach a repo `move`). Measured on fmt (2,479
confident links judged, was 2,325): precision 84.1% (unchanged), recall 21.5% (was 20.1%), resolution recall 63.3% (was
58.8%), ambiguous precision 35.1% (was 34.1%), 220 wrong-overload links (was 203; more links are judged).

**Lock-annotation tail (#3772):** `void Mock::AllowLeak(const void* p)` followed on its own indented line by
`GTEST_LOCK_EXCLUDED_(mu) {` was named after the macro, so its callers were unmapped. The `func_start` tail now
accepts an indented annotation macro with arguments from the LOCK / EXCLUDE / REQUIRE / ACQUIRE / RELEASE / GUARDED
vocabulary. Before -> after: confident precision 91.1% -> 91.4%, recall 16.3% -> 17.0%, ambiguous precision
41.5% -> 47.1%, 162 fewer `caller_unmapped`, 67 more links. Resolution recall reads 63.8% -> 62.6% because the 162
newly mapped callers enter its denominator and only 67 of their edges link; the other 95 fall in buckets already open
(`ambiguous/receiver` +33, `not_extracted/other` +28, `resolved_outside` +22). Linked edges rose by a net 67; confident-wrong links did not rise (wrong-overload 90 -> 89).

**Overload choice (#3784):** C++ joins `OVERLOAD_LANGS`: the detector records each callee's argument counts
(`calls_out_arities`), and the resolver picks the same-class, same-file overload declaring that many parameters. A
count that matches several overloads or none (a default argument, a variadic, an uncounted `Type x(args)`
construction) leaves an ambiguous `overload` row, never an edge. Measured on fmt (2,188 confident links judged, was
2,479): precision 92.3% (was 84.1%), strict 82.0% (was 74.9%), wrong-overload links 23 (was 220), recall 20.8% (was
21.5%), resolution recall 60.5% (was 63.3%). The recall dip is the trade: calls the counts cannot choose are no longer
guessed. **C (hiredis, libuv)** has no overloads; the reference run is unchanged (2,163 judged, precision 100.0%,
recall 25.3%, resolution recall 58.8%), so the unmapped links (2,789) are the open C item.

**Overload choice by argument type (#8161, J1):** Java overloads of one arity (`indexOf(int[], int)` /
`indexOf(long[], long)`) are chosen by type. The detector records each call site's argument types
(`calls_out_arg_types`: literals, typed locals / parameters / fields, `new T(..)`, casts, `xs.length`) and each
method's declared `param_types`; the resolver (`core/java_arg_types.choose`) picks what Java picks (strict, then loose
invocation, then the most specific method), only when certain: every argument typed, every candidate's parameters
read, and no candidate maybe applicable (two reference types whose subtyping the scan cannot see; repo classes decide
by their lineage). A site it cannot decide keeps the `overload` row. Measured on gson (scip-java):
recall 72.9% -> 82.5%, confident precision 99.8% -> 99.8% (3 new wrong-overload links, all one gson test helper whose
other overload takes a protobuf-generated type scip-java did not attribute).

**Class-template member names (#3772):** `Foo<T>::bar(...) {` was named `::bar`: the name tokenizer split at the
`<`, `,` and `>` of the class's argument list and kept the tail. The detector now strips a class-template argument list
that is directly followed by `::` (three nesting levels, as the `func_start` rule), so the unit is `Foo::bar` as libclang
names it (constructors, destructors, operators, `ns::Foo<T>::m` and `template<>` specialisations alike; `operator<`,
`operator<<` and a return type's `<...>` keep theirs). The own-header filter strips the same list, so the header's
`Foo<T>::m(` is not read as a call to `m`. Measured on fmt, before -> after: linked edges 2,089 -> 2,139, recall 21.5% ->
22.0%, resolution recall 59.8% -> 61.3%, `caller_unmapped` 1,249 -> 1,226, confident precision 92.5% -> 92.2% (inside the
0.5-point tolerance), wrong 170 -> 180 and `unmapped_src` 504 -> 544: callers that were unnamed enter the judged set
with their links, 10 of them wrong (not read in source one by one). Test:
`tests/extraction/languages/test_cpp_template_member_names_3772.py`.

**One-line namespace members (#3772):** `func_start` is anchored at the start of a line, so a definition written after
its namespace opener (`namespace n { template<class T> T Box<T>::get() {...} }`) was not extracted at all. `cpp` now
accepts up to three `namespace [qualified::name] {` openers before the definition. fmt call-graph metrics are unchanged
(no such line there) and neither crucible golden nor any doom-rosetta port moves. Not covered: the same shape after
`extern "C" {` (the one-line form is not reached by the cpp rule; the multi-line form works). Test:
`tests/extraction/languages/test_cpp_namespace_oneline_member_3772.py`.

**C macro-defined functions (#3784):** libuv defines its tests as `TEST_IMPL(kill) {`, which declares `run_test_kill`;
the engine names the unit `kill`. The adapter now names a def written as a one-argument macro by the argument (the
same idea as the gtest names above), so those engine ends map. Adapter only, no engine change. Before -> after
(hiredis + libuv): confident links judged 2,163 -> 3,532, unmapped 2,789 -> 1,356, precision 100.0% (unchanged),
recall 25.3% -> 41.5%. Resolution recall reads 58.8% -> 53.6% because the newly mapped callers enter its denominator.
**C Windows link group (#3784):** libuv `src/win/` (25 files), `test/runner-win.c` and hiredis `sockcompat.c` were not
parsed because their names collide with the Unix ones. The adapter now parses them as a second group under
`-D_WIN32`: a Windows caller links to the Windows definitions of a name, falling back to the shared ones (not under
`unix/`); a Unix caller never links to a Windows definition. No `windows.h` on the host, so a Win32 API call is
`external`, never an edge. Adapter only, no engine change. Before -> after (hiredis + libuv): confident links judged
3,532 -> 3,942, unmapped 1,356 -> 635, precision 100.0% (unchanged), recall 41.5% -> 42.3%, resolution recall
53.6% -> 55.2%.
**C platform link groups (#3784, slice 6):** a file that names a platform macro (`_WIN32`, `__APPLE__`/`__MACH__`,
`_AIX`, `__sun`) is now parsed once more with it defined, besides the Linux parse (a Windows-only source is parsed only
under `-D_WIN32`). That covers the in-file branches the file-name rule missed: libuv `fsevents.c`, `aix.c`, `sunos.c`,
the `uv_barrier_*` fallbacks in `thread-common.c`, and the `_WIN32` bodies of `test/test-tty-escape-sequence-processing.c`,
`test-fs.c`, `test-fs-event.c`, `test-spawn.c`. A def only a platform parse saw belongs to that platform's group; a
platform caller links its group's definitions first, then the shared ones; a Linux caller never links to a platform
def. One function written as several `#if` variants in one file is one unit to the engine, so an edge to one variant
links all of them (without that, 20 links were judged `wrong` for picking the other variant). The Windows-only sources also
get `-D_MSC_VER=1800` (libuv's `snprintf.c` fallback); other files do not (it made hiredis `ffc.h` calls resolve
outside the repo). Adapter only, no engine change. Before -> after (hiredis + libuv): confident links judged
3,942 -> 4,264, unmapped 635 -> 237, precision 100.0% (unchanged). **Recall reads 42.3% -> 36.7% and resolution recall
55.2% -> 49.4%** because the reference now holds the per-platform edges (9,314 -> 11,608): the denominator grew, the
engine's links did not get worse.
**What stays unmapped (237):** the `REDIS_TEST` and SSL-only test bodies, the Qt adapter and example, `m4/` macros, and
other platforms' branches with no macro on the list. C++ (fmt) has no platform-only sources and was measured in the
section above; its adapter needs no change for this slice.
**C more platform rows (#3784, slice 7):** `__FreeBSD__`, `__QNX__` and `__MVS__` join `PLATFORMS` (libuv `freebsd.c`,
`qnx.c` and the in-file branches of `kqueue.c`, `tty.c`, `fs.c`). Measured honestly, the gain is small: confident links
judged 4,264 -> 4,266, unmapped 237 -> 236, reference edges 11,608 -> 11,617, precision 100.0%, recall 36.7% and
resolution recall 49.4% unchanged. Most of those files are already parsed through an existing row, or their
platform-only defs are not called from elsewhere. Adapter only; the baseline is regenerated.

**C/C++ include visibility (#8161, X4).** The resolver's `import` step now sees the caller's include
CLOSURE (`_include_closure`, ranked by include depth: a direct include before one it reaches), not only
its direct includes, plus each header's paired source file one hop past it (`api.h` -> `api.c` beside
it; in C++ also the repo's only source of that stem, as `include/fmt/format.h` -> `src/format.cc`, which
is how a declaration in a header reaches its out-of-line body). A C/C++ `static` free function
(`def_shape = "static"`) has internal linkage: it is a candidate only for its own file and files that
#include it, so another translation unit's `static helper` no longer ties with the one external
`helper`. C pairs only beside the header: pairing across directories made libuv's `include/uv/aix.h`
expose `src/unix/aix.c` to Windows callers (5 confident wrong links). Before -> after: C confident
links judged 6,653 -> 6,724, precision 100.0% (unchanged), recall 50.1% -> 50.6%, resolution recall
54.6% -> 55.2%; C++ precision 86.7% -> 89.1%, strict 76.8% -> 79.1%, ambiguous 32.4% -> 41.3%, recall
31.2% -> 35.9%, resolution recall 54.2% -> 60.9%.

**`variant` edges (#8161, owner decision).** A C call that ties across several definitions (one function per
platform: libuv's `uv__io_poll` in `linux.c`, `kqueue.c`, `sunos.c`, ...) keeps its ambiguous `tie` row, and
every candidate becomes a `variant` edge in `fcall_candidates`, with the platform its path names
(`call_resolver.platform_of`; `docs/function_call_graph.md`). The confident graph is unchanged. The gate
reports them, not gated: on hiredis + libuv 6,073 variant edges are judged, 72.3% of them agree with
libclang's single (Linux, plus the per-platform parses) configuration, and recall is 50.6% without them,
83.7% with them. A variant the reference counts `wrong` is mostly another platform's copy, which no one
build links: read the union as "every build", not as one build's call graph.

### The three expected findings (#3784 acceptance)

| Expected finding | Where the reference handles it | Pinned by |
|---|---|---|
| Calls into header prototypes (bodyless declarations, #3757) | C: a prototype is no def, the call links to the body in whichever `.c` file or header defines it. C++: edges link by USR, which a prototype and its definition share | `test_clang_callgraph_resolves_c_calls_across_translation_units`, `..._cpp_calls_by_usr_with_engine_names` |
| The C/C++ link group across translation units | C: a non-static callee links by symbol name to every external-linkage def; static callees stay in their own unit; Windows and per-platform parses are further groups. C++: USR linking; an anonymous-namespace or `static` callee stays in its own unit | the same two tests, plus `..._links_windows_sources_as_their_own_group`, `..._parses_a_file_naming_a_platform_macro_once_more_per_platform`, `..._parses_freebsd_qnx_and_mvs_branches_as_platform_groups` |
| Macros that look like calls | Judged as the compiler sees them: `SQ(x)` expanding to arithmetic is not a call, `VIA(x)` expanding to `helper(x)` is. A def written as a one-argument macro (`TEST_IMPL(kill) {`) is named by the argument, as is a gtest body | the C test above (`SQ` / `VIA`), `..._names_a_one_argument_macro_def_as_the_engine_does`, `..._names_a_gtest_body_by_its_test_name` |

All three are covered and gated by `graph-accuracy-audit.yml` against `tests/call_graph_resolution_c_baseline.json` and
`tests/call_graph_resolution_cpp_baseline.json`. Open engine-side gaps the reference exposes (unextracted libuv docs code directory,
the `::name` template-member convention, 236 unmapped C ends) are miss-sweep leads for the engine, not reference work.

## Span anchoring

A unit is mis-anchored when its `start_line` opens before the declaration, on lines that belong
to other code: blank lines, comments, or lines that end a previous construct (`{`, `}`, `,`, `;`,
`*/`). Annotation, attribute, decorator, `template <...>` and C return-type lines are part of the
declaration and are not counted. Lower is better. The shape comes from #3543, where a
`func_start` pattern swallows the newline before the declaration.

## Adding a language, and finding what to fix (#3772)

Each reference is an adapter registered in `tests/tools/callgraph_refs.py`. It emits one
JSON contract: `defs`, `edges` (each with its first call site), and optionally `external`.
The scorer never changes per language. A new language is an adapter, a registry entry
(tool, pinned version, corpus) and a baseline.

The reference graph depends only on the corpus repo's content (its git tree), the tool
version and the adapter's code, so it's cached (`GITGALAXY_CALLGRAPH_CACHE`, default
`~/.cache/gitgalaxy/callgraph_refs`). Re-running a gate after an engine change costs only
the engine scan: zod's reference loads in about 1 second, where building it takes about 20.

| tool | question it answers |
|---|---|
| `callgraph_triage.py <lang>` | Where is the gap? Every missed reference edge goes into one bucket (`not_extracted/in_string`, `not_extracted/implicit_conversion`, C/C++ `not_extracted/operator_syntax` / `macro_expanded` / `implicit_construction`, `ambiguous/receiver`, `resolved_outside`, …), and every confident link gets a precision verdict. Buckets are ranked by count, with source lines, and add up exactly to the recall gap. `--split <bucket>` breaks one bucket down by call-site shape and receiver (`z.x()`, `...f()`, `new X()`), and `--json` adds each sample's source line. |
| `explain_call.py <db\|repo> <file>:<function> [callee]` | Why did one call resolve the way it did? It re-runs the real resolver on the scan's own inputs, checks the result against the recorded rows, and lists every candidate with its `def_shape` and whether a bare call or a receiver can reach it. |
| `callgraph_check.py` | Is the PR ready? It runs the per-language gates, the focused tests, crucible, the tree-sitter audit and the lint audits, one line per step, with logs on disk. A missing tool or pin fails the run, and `--regenerate` rewrites baselines only when everything passes. |

Two skills turn these into a routine. `callgraph-language-onboarding` is the checklist for
adding a language's reference, and `callgraph-miss-sweep` is the fix loop: triage, then the
known-pattern table, then source verification, then the fix, then the net-change rule. The
Haiku `callgraph-triage-scout` agent does their mechanical runs.
The graph-shape catalog's `gap` cases have their own loop, `graph-shape-gaps`: one issue per
mechanism, sized by how often the corpus pool writes the shape, fixed across the languages that
share the code path, and each fix adds cases for the most frequent untested shapes it covers.

A fresh Claude Code on the web session installs all of this at CI's pins through
`.claude/hooks/session-start.sh`. That covers pyan3, typescript 6.0.2, the test and lint
tools, and both corpora, and it reports up front when the environment can't run
full-precision golden masters.

### What the JavaScript reference cannot see (#3781)

`javascript` runs the TypeScript checker with `allowJs` over express's `.js/.cjs/.mjs` files
(`ts_callgraph.js --js`). CommonJS `require` and `exports.f = function` /
`module.exports = function` declarations resolve and are named as the engine names them
(no unmapped ends). The checker has little to go on without types: `this.route(...)` inside a
function assigned to `app.x` and calls on untyped parameters get no edge, so those engine
links come back `unconfirmed` or the reference edge is simply absent (express: 29 reference
edges in 341 definitions). Read those as the reference's blind spot, not engine error. All
numbers are "vs tsc (allowJs)".

### What the Rust reference cannot see (#3785)

`rust` reads rust-analyzer's SCIP index of serde-rs/json through the shared adapter
(`scip_callgraph.rust_analyzer_contract`). An `impl` method is named by its method name, a
trait method without a default body is not a definition (#3757), and a macro reference is not
a call. Macro-generated calls (the `serde` derives, `format_args!` expansions) are invisible
to a text extractor and to the index's call positions: a deliberate limit, not an engine
defect. Calls through a trait object or a generic bound resolve to the bodyless trait
declaration, so they count as neither an edge nor `external`. All numbers are "vs
rust-analyzer".

Measured against rust-analyzer 1.90.0 on serde-rs/json: confident precision 93.8% (694 judged),
ambiguous 60.4%, recall 60.1%, resolution recall 64.9%; 41 confident links resolve outside the
repo and 207 end at a function the index has none for. Read from the real index:

- **`impl` blocks own their methods (#8161, R1/R2).** `impl X` and `impl Tr for X` give every method
  inside the owner `X` (a blanket `impl<T: B> Tr for T`, or an unnamed type like `[T]`, is owned by
  `Tr`), and a tuple or unit struct's span ends at its `;` instead of reaching the next block and
  owning its methods (`pub struct Unit;` before `impl b::Thing`). The detector marks a Rust path
  qualifier with a leading `::` as for C++ (`::Other`, `::a.b`), so the resolver tells `Type::f()`
  (that type's method, `qualified`, or nothing in the repo: `Vec::new`, `String::from`) and `m::f()`
  (a free function of a module the caller imports) from a method call on a value (`x.f()`, methods
  only). A bare call reaches free functions only, and `self.m()` walks the caller's own type, then
  the visible methods. Before, `impl` methods had no owner and a `self` receiver reached any
  definition (`_IMPL_SELF_LANGS`, #3785: recall 39.9% -> 60.1%); with owners: confident precision
  93.7% -> 98.3% (858 judged), strict 88.6% -> 91.6%, ambiguous 56.7% -> 69.3%, recall 60.7% ->
  77.8%, resolution recall 61.2% -> 78.4%. A typed receiver (`de.m()`) still needs receiver typing.

- **Module paths follow the module tree (#8161, R4).** `crate::m::f()`, `self::m::f()`, `super::m::f()`,
  `m::f()` (a child module, else one at the crate root) and a workspace crate's `engine::f()` resolve to
  the module's FILE (`m.rs` / `m/mod.rs` beside the declaring module; `<crate>/src/lib.rs`), then to its
  free `f`, or to the one file the module imports `f` from (a `pub use` re-export). A segment that is no
  file module stops the walk, so an inline `mod m { .. }` and an external crate (`std::mem::swap`) are
  not resolved this way. serde_json, which seldom calls through paths: recall 77.8% -> 78.0%,
  resolution recall 78.4% -> 78.6%, precision 98.3% unchanged. Not done: a BARE call to a name a prelude
  glob brings in (`use super::*` of a crate root that `pub(crate) use`s it), still `unseen`.

- rust-analyzer emits **no `enclosing_range`**, so the adapter reads a fn's extent from the
  source (`scip_callgraph._rust_enclosing`: to the `;` of a bodyless declaration, else through
  the matching `}`).
- Code behind a `cfg` feature the index was not built with (`arbitrary_precision`) is not
  indexed: its links are unmapped.
- A call through a generic bound or trait object (`visitor.visit_bool(v)`, `R::set_failed`)
  resolves to the trait declaration or a dependency, so the engine's link to one concrete impl
  is `external` or `unconfirmed`, not wrong. A bare `Type::new(` the engine ties to the wrong
  `new` (`from_slice` -> `IoRead::new`, not `SliceRead::new`) and a same-name fn in a sibling
  module (`normalize`, `iadd_impl` in `lexical/math.rs`) are real engine errors.
- A call inside a `macro_rules!` body (libuv's test.rs) is a macro limit.

The baseline is committed, the CI gate runs it (`graph-accuracy-audit.yml`, toolchain 1.90.0), and the session hook installs the toolchain.

### C#, Kotlin and PHP: the LAWS admission survey's references (#8161, PR 5)

The three languages the LAWS many-labs panel admitted by its dev-repo survey (temporal-crucible
`docs/laws_hypotheses.md`, Amendment 2, item 4) are scored on the survey's repos, references and
conventions (`tests/tools/scip_lang.py`), so the gate's numbers are the survey's: each rebuilt reference
equals the survey's contract, and the PR 4 engine scored exactly the survey's numbers.

- **References.** C#: scip-dotnet 0.2.16 on Newtonsoft.Json @52fa3ae, the `Src/Newtonsoft.Json` project
  built for net10.0 only (code under `#if` for other frameworks is invisible to it). Kotlin: scip-java
  v0.13.2's release binary (it is not on Maven Central; fetched and checked by sha256) with its
  scip-kotlinc plugin, running kotlinpoet @d438267's Gradle build under JDK 21; only JVM source sets
  compile, so other source sets are out of scope. PHP: scip-php 0.0.2 (its only release) on composer
  @3a5137b after `composer install --no-scripts --no-plugins`; main @71a5b11 resolves more phpdoc-typed
  receivers (36% of v0.0.2's confident links are `unconfirmed`) and is a sensitivity run only. A corpus
  entry's `callgraph_build` holds the per-repo build settings.
- **Extents and names.** scip-dotnet and scip-php write no `enclosing_range` and no symbol kinds: a def's
  extent is read from the source (a body, a C# `=> expr;`), and a bodyless declaration is no def. C#
  `.ctor` / `.cctor` take the class's name, an explicit interface method is `IList.Add`, and a def's line
  is its first attribute line. PHP keeps `__construct`. scip-java 0.13 writes typed ranges (SCIP
  Occurrence fields 8 to 11), which `scip_callgraph.read_index` now reads; a Kotlin def's line is after
  its KDoc, a constructor is its `constructor` keyword, and synthesized members are no defs.
- **Kotlin call rule.** A reference is a call when its source token is the callee's name: trailing
  lambdas and infix calls count; a getter, an operator, `::f` and a KDoc `[f]` do not.
- **Scope (LAWS M3).** Test, example, doc, bench, vendored and generated code is out on both sides, and
  only the files the reference indexed are scored (`indexed` in the contract).
- **CI.** csharp and kotlin run in `graph-accuracy-audit.yml` (about 35 s and 145 s with their reference
  builds). php is local-only: the pinned static PHP build used locally is not reproducible from its
  download site, and the reference was not checked under the runner's PHP.

## Running locally

```sh
PYTHONPATH="$PWD" python tests/tools/import_graph_accuracy.py --fetch-only       # once
PYTHONPATH="$PWD" python tests/tools/import_graph_accuracy.py --samples 5        # report + examples
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py python --ci       # needs pyan3==2.9.0
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py typescript --ci   # needs node + typescript@6.0.2
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py javascript --ci   # same checker, allowJs
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py rust --ci         # needs rustup toolchain 1.90.0 + rust-analyzer
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py go --ci           # needs Go 1.24+ on PATH
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py c --ci            # needs libclang==18.1.1
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py cpp --ci          # libclang==18.1.1 plus a host g++
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py csharp --ci       # .NET SDK 10.0.403 + scip-dotnet 0.2.16
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py kotlin --ci       # a JDK 21 (scip-java v0.13.2 is fetched)
PYTHONPATH="$PWD" python tests/tools/call_graph_resolution.py php --ci          # php 8.4 + composer (scip-php 0.0.2 is fetched)
PYTHONPATH="$PWD" python tests/tools/span_anchor_audit.py --ci
python tests/tools/call_graph_accuracy.py --buckets 2             # Level-1 FP/FN by cause, then rolled up into shape families with their share (#3641); the largest family per side is restated as a headline ("62% of JS FPs are fp:callback-attribution")
python tests/tools/import_graph_accuracy.py --buckets 2           # + FP/FN by cause and import-token shape (relative-path, dotted-module, ...) with their share (#3641)
python tests/tools/callgraph_triage.py typescript --samples 3     # ranked buckets of misses and wrong links
python tests/tools/callgraph_check.py                             # the whole chain, one line per step
# after an intended improvement: the same commands with --regenerate, committed with the fix
```

All of them refuse to pass on an empty measurement (#2682).

**Which gates run (#6501).** `graph-accuracy-audit.yml` starts with a `plan` job (`tests/tools/graph_accuracy_plan.py`, stdlib) that maps the
changed files to the gates they can move: a language's standard selects its call gate (if it has one), import-graph (if the language is in
`tests/import_graph_corpus.json`) and span anchoring; a gate's tool or baseline selects that gate, and a shared adapter selects every gate on it;
shared core, the workflow and the corpus list select all; anything else selects none. Toolchains and corpora install only for the selected
gates. A failed plan runs every gate; the check name `graph-accuracy-audit` is unchanged.

**Call-graph and detection audits (#6501).** `call-graph-accuracy-audit.yml` and `detection-accuracy-audit.yml` each start with a `plan` job
(`tests/tools/accuracy_audit_plan.py --audit call-graph|detection`, stdlib). A change to a shared input (the tool, its baseline, the crucible pins,
`detector.py`/`prism.py` or `language_lens.py`/`gitgalaxy_config.py`, any `language_standards` file that is not one language's) runs the audit. A
language file runs it only when the diff moves something the audit reads: for call-graph, any code line of a baseline language, else a detection
key; for detection, a `rules` entry (every rule is scored) or a key the lens reads. Comments, `_meta` and underscore-prefixed rules skip it. A hunk
the planner cannot place, a new file, a non-PR event or a failed plan runs it. The saving is small for detection by construction.

**Tree-sitter audit and history (#6501).** `tree-sitter-accuracy-audit.yml` and `tree-sitter-accuracy-history.yml` also start with a `plan` job
(`accuracy_audit_plan.py --audit tree-sitter|tree-sitter-history`) that outputs `langs`: a language's file selects that language (an underscore rule
counts, `_dependency_capture` is read), a baseline file selects its language, a key the lens reads or any shared input selects all; comments and `_meta` select none.
The history plans the diff since the last successful run, not `github.event.before` (a replaced queued run would drop its push).
