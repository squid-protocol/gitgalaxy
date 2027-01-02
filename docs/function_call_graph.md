---
description: "GitGalaxy's file graph is built from import statements. Its function graph is"
---
# The function call graph (Epic #3265)

GitGalaxy's file graph is built from import statements. Its function graph is
built from calls: each function's `calls_out_to` (the names its body invokes,
contract in `docs/calls_out_rule_contract.md`, #3327) is linked to the
definition each name most plausibly means, and the confident links form a
directed graph with its own PageRank, and they also connect files in the
file dependency graph (#3333). It runs without an AST, so it is a
heuristic approximation of a real call graph. What it can and cannot get right
is measured, not assumed: see *Accuracy* below.

## How a call is linked (`core/call_resolver.py`, #3328/#3329)

Every (caller, callee name) pair goes down the ladder until one step matches:

| step | meaning | class |
|---|---|---|
| `class` | a method of the caller's own class, or an ancestor's (via `self`/`this`/a bare call) | scoped |
| `qualified` | `Store.make()` / `Store::make()`: a method of the named class | scoped |
| `typed` | `x.save()` where the same function shows `x`'s class (`x = Store()`, `def f(x: Store)`, `with Store() as x`): a method of that class or its nearest ancestor. Python and Java, and (#8161, X3) C++, Go, Rust and TypeScript/JavaScript from parameters, locals, constructions and struct/class fields (core/receiver_types.py); the evidence is `function_data.calls_out_receiver_types`. Zig (#10126) types only receivers rooted in `std`, and such a receiver (or a written `std.x.f(`) gets no edge | scoped |
| `file` | defined in the caller's own file. For an explicit receiver other than `this`/`self` (`members.entrySet()`), not when the definition is on the caller's own class (or an ancestor) and another visible file, imported or in the caller's package directory, also defines the name on a class: that call is a `receiver` row (#3837) | scoped |
| `import` | defined in a file the caller imports, or its own directory for an untyped receiver | scoped |
| `unique` | the only definition of the name in the repository | unique |
| `proximate` | C only (#8161): several definitions, and the nearest by path is picked; the same pick is a guess (`nearest`) in every other language | unique |
| `unseen` | the only definition, but a bare call in a package-scoped language (Python, JS/TS, Perl, Zig, Rust, Dart; Go and the JVM languages outside the caller's directory) cannot see it: not imported, not its own package (#3443) | ambiguous |
| `nearest` | several definitions; the nearest by path is recorded as a guess | ambiguous |
| `receiver` | `obj.m()` with an untyped `obj`, and `m` not visible to the caller; or visible on both the caller's own class and another visible class (#3837) | ambiguous |
| `overload` | the class is known, but several of its overloads take that many arguments | ambiguous |
| `tie` | several definitions, equally near | ambiguous |
| `none` | defined nowhere in the repository (built-in, stdlib, package) | external |

The receiver chain written before a C-style call (`utils.parse`, `self.save`,
`$this->load`) is captured as `function_data.calls_out_qualifiers`, and is what
keeps `d.get()` on a dictionary from landing on the repository's one `get`
method. **Ambiguous pairs are never graph edges.**

In Java, `->` only ever ends a lambda's parameters, so `() -> toJson(gson, x)` records a bare
call to `toJson`, not a call on an `<expr>` receiver (#3837). Kotlin, Groovy and Scala read `->`
the same way, but they keep the old reading until a compiler reference measures them.

In TypeScript and JavaScript the detector also records what each definition is
(`function_data.def_shape`, #3757), because only some shapes can be called by name:

- **`binding`**: `function f`, `const/let/var f = ...`. The only shape a bare call
  `f()` can reach. When a file has several bindings of the name in different
  scopes (a `const Node = ...` in each test callback), the call goes to the
  nearest one written before it, or to the last one when none precedes it,
  because a function declaration is hoisted (#3759).
- **`member`**: an object-literal method `f() {}`, an object property
  `f: () => ...`, or a member assignment `x.f = () => ...`. Only reachable through
  its object, so a bare call never lands on it (#3758).
- **`signature`**: an interface member, an `abstract` method, or an overload
  signature. No code runs there, so it is never a call target (#3757). A call to
  an overloaded function reaches its implementation.

Java records `signature` too (#3836): an interface method or an `abstract` method,
which ends in `;` with no body. A `native` method has no Java body either, but it
runs, so it stays a target. A signature still tells the resolver something:

- a bare or `this.` call to a method the caller's own class (or an ancestor) only
  declares is a virtual dispatch to an override. It is an ambiguous `receiver` row,
  not a link to another class that happens to share the name;
- a class or interface that declares the method counts as one more candidate class
  for an untyped receiver, so an interface plus one visible implementation is
  ambiguous, not a confident link to that implementation.

Other languages leave `def_shape` NULL and resolve as before. C# and Kotlin
interfaces have the same shape, but no compiler reference measures them yet.

## Edge kinds

`fcall_data.kind` says what a row's link is. Every kind resolves down the same ladder;
only `call` counts toward the call-resolution rates (`fcall_rate_data`, #3331).
Every row also carries its confidence (the resolver step), and an open question gets a kind of its own
rather than no edge or one guess (`docs/calls_out_rule_contract.md`, "Edge kinds", #8161).

| kind | from -> to | recorded for | why it is an edge |
|---|---|---|---|
| `call` | caller -> callee | every C-style language, and the per-language paradigms | the callee runs when the caller does |
| `transfer` | paragraph -> paragraph | COBOL `GO TO` (#3362) | control reaches the target without returning |
| `decorator` | decorated function -> decorator | Python, JavaScript, TypeScript (`decorated_by`) | the decorator's wrapper runs around every call to the function (`@retry(3)`, `@provide_bucket_name`), or registers it (`@app.post(...)`) |
| `reference` | function -> function it uses as a value | Python (`references_to`); C initializer tables, field assignments and callback arguments (#9042) | a callback the framework or caller will invoke: `Depends(get_db)`, `key=sort_key`, `callback=self.on_done`, `return wrapper`, `{.open = my_open}` |
| `ctor` | function -> the constructor it runs | C++ (`ctor_forms`, #8161 P3) | a construction the text does not write as a call: `T x;`, `T x{a, b};`, `T x = "lit";`, `std::make_unique<T>(a)`; only a repository class with a constructor of its own, chosen by argument count. A written one (`T x(a)`, `T(a)`, `new T(a)`) stays a `call` (C3) |

A `reference` row exists only when the name reaches a function through a scoped step
(`class`, `qualified`, `typed`, `file`, `import`): a bare name is far more often a
variable than a function, so `unique` is not enough. Every kind reaches function
fan-in and PageRank (#3330); only `call` rows join the file graph as `fcall` edges
(`confident_file_pairs`), so file-level metrics measure calls alone.

Python also records the code a module runs at import (`app = FastAPI()`,
`@app.post("/items")`, `if __name__ == "__main__": main()`) as a calls-only
`__global_context__` unit: a synthetic caller with no weight, persisted in
`synthetic_unit_data` so a delta scan resolves it like a fresh scan.

C gets the same kind of unit for one thing: a function named as a whole entry of a file-scope aggregate initializer
(a dispatch or vtable table) is a `reference` row from the file's `__global_context__`. Inside a function, a name
that is the whole right side of a field assignment (`x->f = func;`, `x.f = &func;`) or a whole entry of a local
aggregate initializer, or a whole argument of a call (`uv_close(h, close_cb)`, `atexit(&cleanup)`), is a `reference`
row from that function, unless the name is its parameter or local, or a variable or macro of the file. Either way the row is kept on the `file` step, or on `import` only when exactly one
visible file defines the name. A bare C call through a parameter or variable of the same name stays external.
The arguments of `offsetof`, `container_of`, the `va_*` macros, a function-like macro of the file and a call that takes
a `struct` or `union` type are not read, since they name fields and types.

Where the field is written (an assignment or a `.f = func` designator) the master DB also keeps a
`fptr_binding_data` row: the unit, the struct type when the text states it, the field, the name and the line. It is
a reading of the text, not a resolution: most stored values are constants, `names_function = 1` marks the rows whose
name some unit of the repo has, and the file's `reference` rows say which function it is.
Positional table entries and arguments have no binding.

A call through a field (`x->f()`, `x.f()`) never gets an edge: its target is a runtime value. When the text declares
the struct type of `x`, each implementation bound to that (type, field) whose binding has a resolved `reference` row
is listed in `fcall_dispatch_candidates`, and the call keeps its external or other row as before. No candidates means
nothing was read, not that nothing is called. A receiver declared two ways, or a struct name two files define, has no
type.

Not read: a scalar `cb_t h = fn;` or `fp = fn;`, ternaries, an argument in extra parentheses, a call at file scope,
names built or wrapped by a macro, call chains (`a->b->f()`), a receiver type spelled differently from its binding,
and C++ (a `.h` classed as C++ included) or Objective-C. `docs/c_indirect_calls_design.md` (#9042) has the entry
shapes, each shape's guard and the measurements.

## What the call graph adds to a parser

A parser such as tree-sitter reports syntax: there is a call named `post` here. It does
not say which `post`. Everything below is resolution, which a parser does not attempt, so
none of it is a claim that GitGalaxy parses more accurately than tree-sitter (that
narrower kind of claim lives in `docs/why_gitgalaxy_beats_ast_here.md`, one measured
case at a time). It is what the graph knows on top of the names.

| capability | what it resolves | Python measurement (pyan3, language-crucible) |
|---|---|---|
| definition linking (the ladder above) | `utils.parse()` -> `pkg/utils.py:parse` | 99.8% precision over 1,806 judged confident links |
| barrel re-exports (#3689) | `from fastapi import Depends` -> `fastapi/param_functions.py`, through `fastapi/__init__.py` | resolution recall 71.8% -> 90.2% at higher precision |
| constructors (#3690) | `Foo(...)` -> `Foo.__init__` (or the language's constructor) | edge recall 36.1% -> 39.3% on its own |
| local receiver types (#3693) | `app = FastAPI()` ... `app.post(...)` -> `FastAPI.post` | resolution recall 90.2% -> 96.9% |
| module-level code (#3704) | route registration and wiring at import time | fastapi: 416 of 417 module-level call pairs confident; pyan has no module node, so not scored against it |
| decorators (#3708) | `@provide_bucket_name` on `get_key` -> `provide_bucket_name` | 100.0% precision over 575 judged |
| references (#3712) | `Depends(get_db)` -> `get_db`; `return wrapper` -> the nested `wrapper` | 99.7% precision over 323 judged |
| explicit receivers (#3837) | `members.entrySet()` inside a class that also has `entrySet` is not taken as a self-call | Java vs scip-java 0.12.3 on gson: confident precision 99.4% -> 99.7%, strict 91.9% -> 92.8%, recall 63.3% -> 64.9%; Python 99.8% -> 99.9% precision |
| nested definitions (#3712) | a function's own nested `wrapper`, not the file's first | call precision 99.4% -> 99.8% |

Together: recall of pyan3's function edges across calls, decorators and references is
77.3% (calls alone: 51.6%). Read the numbers with their limits:

- **One reference tool per language.** pyan3 is a reference, not ground truth:
  `tests/tools/call_graph_resolution.py` categorizes `pyan3`'s denominator into
  `linked_call`, `linked_decorator`, `linked_reference`, `ambiguous_call`,
  `missed_unlinked`, `missed_unextracted`, and two systematic `pyan3` artifacts
  (reported as `pyan_denominator` and `recall_adjusted_pct`):
  1. `artifact_init_self`: `pyan3` links methods that use `self` to `Class.__init__`
     even when the method never instantiates the class or calls `__init__` (e.g.
     ~200 edges in `airflow`).
  2. `artifact_line_mismatch`: `pyan3` overwrites `@property` getter nodes with
     their `@prop.setter` line (or collapses same-named nested `wrapper` defs),
     causing a line mismatch beyond `_LINE_SLACK = 3` even when GitGalaxy linked
     the right `(file, name)` getter (e.g. `dtype` and `shape` in `numpy/core.py`).
  3. **Transitive value flow**: `pyan3` attributes module-level bindings (`app = make_app()`)
     as edges from functions that merely reference `app` (`test_router2 -> make_app`).
  TypeScript is measured
  against the compiler's own type checker on zod: 99.9% confident precision over 1,617
  judged links, 60.7% recall, 78.1% resolution recall. The checker had shown 52
  confident links pointing into the repo for a call that runs a built-in (`str.trim()`,
  `map.get()`, strict precision 96.8%); an untyped non-`this` receiver's call to a name
  of a String/Array/Map/Set/Promise/Object method is now an ambiguous `receiver` row,
  and a global's static (`Number.isFinite`) no edge: 1 left, strict precision 99.9% (#3756). Java is measured against
  scip-java (javac-resolved SCIP) on gson: 93.2% confident precision over 3,727 judged
  links, and 44.2% recall. A call to an overloaded method links to the overload with that
  many parameters (#3835). When several overloads take that many, the call is ambiguous:
  a row, not an edge (`docs/graph_accuracy.md`, "Call resolution in Java, and SCIP").
  JavaScript, Rust, Go, C and C++ are measured too, each against its own reference (the
  table at the top of `docs/graph_accuracy.md`); the remaining languages run the same
  machinery unmeasured.
- **Tuned on the corpus it is scored on.** Every change above was found and verified on
  language-crucible's Python repos; a held-out check has not been run.
- **What stays out of reach without types.** `x.method()` where `x` comes from a loop over
  mixed types or a function's return value; dynamic dispatch (`getattr`, dicts of
  callables); a receiver bound in an enclosing scope's loop. These stay ambiguous rows,
  never edges.
- **`@property` reads.** `self.x` where `x` is a property runs a function. The reference
  kind records many of them; a call site it misses is a plain attribute read to the
  engine, and pyan does not count these at all.

The per-kind numbers are regenerated by `python tests/tools/call_graph_resolution.py python`
and kept in `tests/call_graph_resolution_baseline.json` (the call metrics gated, the
decorator and reference lines reported). The other measured languages each have their own
mode and baseline (`typescript` and `tests/call_graph_resolution_typescript_baseline.json`, and
so on for `javascript`, `java`, `rust`, `go`, `c`, `cpp`).

## Where it lands in the master DB

- `fcall_data`: one row per (caller, callee) pair the repository defines, with
  its `step`, `candidates` count and the destination file/function/class ids.
  External pairs are not rows. They are the function's `calls_out_to` entries
  that have no row.
- `edge_data` rows of kind `'fcall'` (#3333): confident cross-file calls
  between two files that no import joins. They are **part of the dependency
  graph**, at the weight of one plain import (`CALL_EDGE_WEIGHT` = 1.0), so
  `pagerank_score`, `popularity`, `internal_dependency_links`, betweenness,
  closeness and blast radius all see them. `import_statements` holds the number
  of calling functions.
- `edge_data` rows of kind `'call'`/`'exec'` (#3200, in the graph since #3237):
  the mainframe program-level edges -- a resolved COBOL `CALL`, CICS
  `LINK`/`XCTL` or JCL `EXEC PGM=`. The same rule as `'fcall'`: a pair no import
  or function call already joins becomes a graph edge at `CALL_EDGE_WEIGHT`, so
  every graph metric above sees them; an unresolved target has no edge. The
  table keeps one row per (src, dst, kind) with its `call_sites` count, so a pair
  can have an import row and a call row; per file, distinct neighbours over every
  kind equal `internal_dependency_links` / `popularity`.
- `edge_data` rows of kind `'possible'`, `'screen'` and `'csd'` (`core/possible_links.py`), also in the graph:
  a CALL / LINK / XCTL through a data name to each program its VALUE, its MOVEs or a menu table can name (one of them
  runs, decided at run time); a program to the BMS file of a mapset it sends or receives; a CSD deck to the programs it
  defines. An unknown source ("back to the caller") adds no edge, and `call_site_data.target` stays the one certain name.
- `fcall_candidates` (#8161): the `variant` edges. When a C call ties across several definitions (one
  function defined per platform: libuv's `uv__io_poll` in `linux.c`, `kqueue.c`, `sunos.c`, ...; `uv_run` in
  `src/unix/` and `src/win/`), its `fcall_data` row stays the ambiguous `tie` and every candidate becomes a
  row here: `src_file_id`, `src_func_id`, `callee`, `dst_file_id`, `dst_func_id`, and `platform` where the
  definition's path names one (`windows`, `unix`, `linux`, `darwin`, `bsd`, `sunos`, `aix`, ...; NULL when
  it does not). Nothing reads them into PageRank, fan-in or the file graph: the confident graph is
  unchanged, and a consumer takes the union (every row) or one platform's view (`platform IN (..)` plus
  the NULL rows). Same cascade as `fcall_data` (hangs off the calling file).
- `fptr_binding_data` (#9042, C): where a field is written (`x->f = name;` or a `.f = name` designator): the file,
  `unit_name` and `unit_start_line`, `struct_type` (when the text states it), `field`, `implementation` (the name as
  written), `line` and `names_function`. A reading of the text: most rows store constants.
- `fcall_dispatch_candidates` (#9042, C): what a call through a typed field may run: `src_file_id`, `src_func_id`,
  `callee` (the field), `struct_type`, `dst_file_id`, `dst_func_id`, and the binding's `binding_file_id` and
  `binding_line`. Never read into fan-in, PageRank, the file graph or the call-resolution rates. It is a table of its
  own, not `fcall_candidates` rows.
- `fcall_external`: the external calls, aggregated. A call the resolver could not tie to a definition in the
  repository (standard library, macros, third-party packages, built-ins; resolution class `external`, step
  `none`) is not a `fcall_data` row. One row per (calling file, callee name): `src_file_id`, `callee` and
  `callers`, the number of calling functions (or top-level slices) in that file that make the call. Only
  `call` kind, never a reference. Nothing reads them into PageRank, fan-in or the file graph, and the
  confident graph and `fcall_rate_data` are unchanged (the rate table still counts every external
  caller-callee pair; this table holds the same calls, one row per file and name). Same cascade as
  `fcall_data` (hangs off the calling file). A consumer uses them to scope a rename or removal of a name the
  repository does not define (`free` to a wrapper) and to list the libraries a file leans on.
- `fcall_rate_data` (#3331): scoped / unique / ambiguous / external counts per
  language and for the repository (`language = '*'`). The brief's section 15
  shows the same figures.
- The brief's sections 16 (reach) and 17 (libraries) (#8529) read the finished `*_master.db` (`gitgalaxy reach`, `gitgalaxy libraries`; wiki 08-24 and 08-25): they add no table and no column, are absent when the scan wrote no database, and never stop the brief from being written.
- `function_data` (#3330):
  - `func_pagerank`: PageRank over the confident links.
  - `func_fan_in` / `func_fan_out`: distinct confident callers and callees. These are structural counts, not
    validated fix-risk predictors. In an exploratory study (temporal-crucible `docs/fix_radius_orchestrators.md`, 30 repositories in C, Go and Java),
    fan-out carried a small size-adjusted lift in change and fix counts (partial Spearman about +0.10, positive in
    all 29 repositories with a result), also with no fix label at all; fan-in did not (median about -0.03) and reads as
    the cost of changing a function. `func_pagerank` was not tested.
  - The transitive blast radius is a query (below), not a column. An all-nodes
    reachability pass is O(N^2) and exceeded any reasonable budget on real
    repositories.

COBOL `GO TO` targets are transfers, not calls (#3362). They're held in
`function_data.transfers_to` and linked as `fcall_data` rows with `kind = 'transfer'`.
Function fan-in, PageRank and the blast-radius query follow them, so a paragraph reached
only by `GO TO` is not orphaned. The call-resolution rates (`fcall_rate_data`) count
calls only.

Module-level code is a caller node: it gives fan-in and PageRank but has no row
of its own. A constructor call that resolved to a class has no function node,
so it adds no edge.

## Queries

The busiest functions:

```sql
SELECT fd.file_path, fn.func_name, fn.func_fan_in, fn.func_fan_out, fn.func_pagerank
FROM function_data fn JOIN file_data fd ON fd.id = fn.file_id
ORDER BY fn.func_pagerank DESC LIMIT 20;
```

Everything upstream of one function (what a change to it can break). The same
query runs as `python tests/tools/function_blast_radius.py <db> <function>`
(`--downstream` for the other direction):

```sql
WITH RECURSIVE reach(func_id, depth) AS (
    SELECT id, 0 FROM function_data WHERE func_name = 'parse_config'
    UNION
    SELECT c.src_func_id, r.depth + 1
    FROM fcall_data c JOIN reach r ON c.dst_func_id = r.func_id
    WHERE c.step IN ('class', 'qualified', 'typed', 'file', 'import', 'unique', 'proximate')
      AND c.src_func_id IS NOT NULL AND r.depth < 50
)
SELECT fd.file_path, fn.func_name, MIN(r.depth)
FROM reach r JOIN function_data fn ON fn.id = r.func_id JOIN file_data fd ON fd.id = fn.file_id
GROUP BY r.func_id HAVING MIN(r.depth) > 0 ORDER BY 3;
```

The steps in that list are the confident ones: every step the table above classes as scoped or unique. The tools use
`CONFIDENT_STEPS` in `gitgalaxy/tools/sensors/neighbourhood.py`. A test holds that list and this query to the resolver's
own steps, so they count the links that `func_fan_in`, `func_fan_out` and `func_pagerank` count. Before #8955 the
query left out `proximate` and the tool also left out `typed`. The function itself is not listed, even when it is part of
a call cycle.

Callers and callees together, two calls out, with the file and the link each was found by:
`gitgalaxy calls <db> <function>` ([Call Neighbourhood](wiki/08-30-call-neighbourhood.md)).

## Accuracy

A confident link is one the resolver chose, not one that was verified.
`tests/tools/call_resolution_rates.py` tracks the confidence shares on
language-crucible (`docs/self_scan/call_resolution_history.csv`). Correctness,
meaning precision and recall of callee names and of resolved targets against
tree-sitter and type-aware call graphs, is #3332. Both levels are gated per PR
against committed baselines; see `docs/graph_accuracy.md`, which also covers the
import graph. Until that is published, no README claim or badge uses these numbers
(CLAUDE.md).

## Cost

Measured on elasticsearch (39.5k files, 305k functions, 1.5M call pairs)
against the pre-#3328 engine: scan wall 144 s -> ~160 s. The resolver takes ~8 s,
the function-graph pass (#3330: PageRank + fan-in/out over the confident links)
~2.4 s, and the rest is extraction and recording. The master DB grows 262 MB ->
~375 MB, almost all of it the `fcall_data` relation. cpython: 31 s -> ~35 s.
