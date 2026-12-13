# C indirect calls: function pointers and dispatch tables (design, #9042)

Status: **accepted** (owner, 2026-12-04; Part of #9042, follow-on to #8956). **S1, S2, S2b, S3 and S4 have landed**
(`gitgalaxy/core/c_pointer_calls.py`; the "as landed" sections below). S5 (the final docs and the C report lines)
has landed too, so every slice is in. The measurements and the "today" column describe the engine before S1. It
answers the issue's four questions with measurements, and
splits the work into slices (last section).

## The gap

C dispatches through function pointers: a struct of function pointers is filled in a table, and code calls through a
field of it. The engine sees neither half today.

- **Call sites.** `cf->cft->do_recv(cf, data, buf)` has no function named `do_recv`, so the row lands in
  `fcall_external`. #8956 confirmed this on curl `01798a0`: 20 of 20 dispatch sites were external.
- **Table initializers.** `static const struct Curl_cftype Curl_cft_h2 = { ..., cf_h2_recv, ... }` is file-scope data.
  C has no file-scope unit to hang a row on (Python has `__global_context__`, `docs/function_call_graph.md`, "Edge
  kinds"), and C does not set `reference_edges`. So it emits nothing, and the implementations show fan-in 0.
- **The reference cannot score it.** The libclang C gate (`tests/tools/call_graph_resolution.py c`, the pinned hiredis
  and libuv in `tests/import_graph_corpus.json`) skips calls through pointers (`docs/graph_accuracy.md`). No gate
  moves when this changes. Precision has to be measured by reading source, as below.

## Class table

| shape | example | today | proposed |
|---|---|---|---|
| member dispatch | `cft->do_recv(...)`, `h->run->is_alive(...)` | external row | `dispatch` candidates (Q2) |
| explicit deref | `(*fp)(x)`, `(*s->cb)(x)` | external row | same as member dispatch when `s` is typed; else unchanged |
| pointer variable or parameter called by name | `cb(x)`, where `void (*cb)(int)` is a parameter | resolved down the ladder by name | guarded (Q3) |
| designated initializer | `{ .do_recv = cf_h2_recv }` | nothing | `reference` row from the file-scope unit (Q1) |
| positional initializer | `{ "H2", CF_TYPE_MULTIPLEX, ..., cf_h2_recv, ... }` | nothing | `reference` row, field from the struct declaration's order (Q1) |
| field assignment | `wildcard->dtor = wc_data_dtor;` | nothing (the name is not a call) | `reference` row from the enclosing function; binds (type, field) |
| callback argument | `uv_close(h, close_cb)`, `atexit(&cleanup)` | nothing | `reference` row, scoped steps only |

Sibling shapes in other languages, **unverified**: C++ virtual calls (partly typed already, #9328), Go and Rust
function values in struct fields, JavaScript object-literal handler maps. The proposal below is written for C, and
shares nothing language-specific with those.

## Measurements

Repos: hiredis `058ebcdf` and libuv `9be264a4` (the C gate pins), and curl `01798a0` (the #8956 repo; `tests/` and
`docs/` removed). A throwaway text prototype ran next to an engine scan of each (`GITGALAXY_DISABLE_GIT_HISTORY=1`).
The commands are in the PR body. "Bound" means the prototype found an initializer or assignment naming a repo
function for that field.

| | hiredis | libuv | curl |
|---|---|---|---|
| repo functions | 577 | 2,324 | 4,265 |
| initializer tables naming a repo function | 13 | 14 | 179 |
| initializer entries naming a repo function | 23 (11 designated, 12 positional) | 0 | 738 (all positional) |
| ... of those, found by a scoped step (`file` / `unique`) | 17 / 6 | - | 579 / 159 |
| field assignments `x->f = func` | 74 | 76 | 35 |
| ... whose right side is a parameter or local, not the function | 0 | **59** | 1 |
| member-dispatch call sites | 54 | 137 | 335 |
| ... with the field bound | 38 | 112 | 198 |
| ... external today | 29 | 112 | 198 |
| bound implementations with fan-in 0 today | 86 / 96 | 23 / 24 | 458 / 486 |
| pointer-variable calls by name (Q3) | 0 | 22 | 16 |
| ... where the name is also a repo function | 0 | 4 | 1 |
| ... linked wrongly today | 0 | 0 | 0 |
| bare-name callback arguments naming a repo function | 113 | 1,673 | 390 |

Hand-judged samples (read in source):

- **Positional binding (curl).** 180 of 180 rows were correct, where the entry's `/* field */` comment names a field and
  the prototype bound it from the struct's field order. One more (`Curl_cft_h2_proxy`, `keep_alive`) was checked by hand
  against the `Curl_cftype` layout. 44 of 738 entries could not be bound: the struct is declared in an external header,
  or a field sits under `#ifdef`.
- **Dispatch candidates (curl, 15 sites).** For 13, the candidate set was the right struct type's implementations.
  The other 2 were wrong because bindings were keyed by **field name alone**:
  - `he->dtor` (`lib/hash.c`) got `wc_data_dtor`, which came from `wildcard->dtor`, a different struct.
  - `pp->do_recv` (`lib/pingpong.c`) mixed `Curl_cftype.do_recv` implementations with `Curl_cf_recv`. Its real
    binding is `pp->do_recv = do_recv`, a parameter.
- **Callback arguments (libuv + curl, 30).** 27 were correct. The 3 wrong ones were all a parameter or variable with
  a function's name: `&timer` in `test/test-fs-event.c`, the parameter `read_cb` in `src/win/stream.c`, and the
  parameter `write_cb` in curl `lib/ws.c`.

### Compiler-labelled check (Q1, Q3)

`python tests/tools/c_fptr_measure.py <repo>` repeats this on the same three repos. libclang says what each name is on
its line; a text prototype of the rule proposes the references, resolved with the resolver's own C visibility
(`_c_visibility`). `file` and `import` are the scoped steps; "unjudged" is a line no libclang parse compiled.

| shape, step | correct | wrong (the name is a variable) | unjudged |
|---|---|---|---|
| initializer entry, `file` / `import` | 497 | 0 | 268 (all under `#if`: backends not configured) |
| field assignment, `file` / `import` | 74 | 2 (parameter) | 39 |
| callback argument, `file` / `import` | 1,475 | 35 (32 local, 3 global) | 339 |
| callback argument, `unique` | 13 | **153** (78 global, 75 local or parameter) | 25 |

- No initializer entry needed `unique`, and none was ambiguous. Recall of the entries libclang reads: hiredis 23 of 23,
  curl 474 of 474, libuv 0 of 71 (every one is a name built by a macro with `##`, which no text rule sees).
- Calls through a pointer variable or parameter by name: hiredis 0, libuv 32, curl 39 (more than the text prototype
  found above). In 7 the name is also a repo
  function; none is linked today (all 7 namesakes are `static` elsewhere).
- Planted fixture, **non-static** namesake: 6 of 6 `cb(x)` calls through a parameter or local (plain and typedef'd
  pointer types) get a confident `unique` link today. All 6 are wrong. `(*cb)(x)` records nothing.

What the numbers say:

1. The **initializer half is cheap and precise**. Almost all of it resolves by `file` or `unique`, positional binding
   was right every time it could be checked, and it lifts hundreds of curl implementations out of fan-in 0.
2. The **call-site half needs types**. Keyed by field name, candidate sets pick up same-named fields from other structs:
   6 curl field names are bound in 2 or more struct types. libuv's 112 "bound" sites come almost entirely from the 59
   parameter-to-field copies (`stream->read_cb = read_cb`) and are spurious.
3. The **wrong-link risk (Q3) is real but did not fire** on these repos. Every name collision was external, because
   the colliding definitions are `static` functions in other files, which the resolver already refuses
   (`_visible_statics`, #8161). With a non-static namesake the engine links wrongly (planted fixture above).

## Q1. Table initializers: what edge, and from where?

**Recommendation: a `reference` row from a synthetic C file-scope unit, kept only on scoped steps.**

- Reuse the Python mechanism: a calls-only unit per file (the detector's `_module_level_unit`, persisted in
  `synthetic_unit_data` so a delta scan resolves it the same). It owns the file-scope initializers. An initializer in a
  function body (a local `struct ops o = {...}`) is owned by that function.
- Set `reference_edges` for C. Only initializer entries, field-assignment right sides and (in S4) callback arguments
  emit reference names. Plain identifiers elsewhere stay unread.
- Keep the existing rule: a `reference` survives only on `class`, `qualified`, `typed`, `file` or `import`
  (`_REFERENCE_STEPS` in `gitgalaxy/core/call_resolver.py`), with no `unique` exception: the compiler-labelled check
  found no initializer entry that needs it (the first prototype's `unique` rows are visible through includes), and
  `unique` was wrong for 153 of 166 judged callback arguments. A field
  assignment or argument whose right side names a parameter or local of the enclosing function (the shadow filter)
  emits nothing.
- Each row also records the binding **(struct type, field)**:
  - designated `.f = impl`: the field is written;
  - positional: the field is the n-th field of the struct declaration, when the declaration is in the repo and has no
    `#if` between the first and the n-th field; otherwise no binding (the row still exists);
  - assignment `x->f = impl`: the type is `x`'s declared type, when known.
  The bindings go in a new table, `fptr_binding_data` (file, struct type, field, implementation).

Why `reference` and not `call`: the table does not run the function. A `reference` row already reaches fan-in and
PageRank and stays out of the file graph and the call-resolution rates, which is right for "this implementation is
reachable".

### S2 as landed

Only the file-scope initializers of the recommendation above are implemented, in the pass S1 added
(`mark_variable_calls`, C only: `.c` and C `.h`).

- **What is read.** Each `= {...}` at file scope (`extern "C"` braces are transparent; both branches of an `#if` are
  read). A name counts only when it is a whole entry: positional, `.field = fn`, nested, `[IDX] = fn`, `&fn`,
  `(cast)fn`. A field designator, a member, a struct tag, an operand, a macro's argument and an index are not.
- **What is dropped.** A name that is a file-scope variable or a macro of the same file. A span that holds a `;`, and
  every table of a file with a stray `}`, since the braces cannot be trusted.
- **The unit.** A file with such a name gets one calls-only `__global_context__` unit with no weight, which holds them
  as `references_to`. The pass builds it itself: C does not set `reference_edges`, unlike the proposal above.
  `synthetic_unit_data` stores `references_to` and `references_qualifiers`, so a delta scan resolves it like a fresh
  one, and the unit is left out of the file-archetype mix.
- **Resolution.** A `reference` row is kept for a function on the `file` step, or on `import` when exactly one visible
  file defines the name. No `unique` step, and no row for a same-file name defined twice under `#if`.

Measured against libclang (`c_fptr_measure.clang_truth`, PR #10137):

| repo | new `reference` rows | correct | wrong | unjudged | recall of libclang's entries |
|---|---|---|---|---|---|
| hiredis `058ebcdf` | 23 | 23 | 0 | 0 | 23 / 23 |
| curl `01798a0` (no `tests/`, `docs/`) | 573 | 354 | 0 | 219 | 354 / 354 |
| libuv `9be264a4` | 0 | 0 | 0 | 0 | 0 / 71 (names built with `##`) |

The unjudged rows are in translation units libclang could not fully read. Each was checked mechanically (a whole-entry
line in the caller, a definition in the target file), and 36 were read.

Not covered: initializers inside a function body (they need the shadow filter), a scalar `cb_t h = fn;`, field
assignments, callback arguments, macro-pasted names and entries wrapped in a macro, a compound literal that is itself the initializer
(`= &(struct ops){...}`; one nested inside a `= {...}` table is read), and C++
(including a `.h` classed as C++) or Objective-C tables. No `(struct type, field)` binding was recorded by this step.

### S2b as landed

The same pass (#10144) reads function bodies.

- **What is read.** The right side of a field assignment (`x->f = fn;`, `x.f[i] = &fn;`) and the entries of a
  function-local initializer. Each is a `reference` row from that function.
- **Shadow filter.** A name that is a parameter or local of the unit, a file-scope variable or a macro of the file
  emits nothing. `NULL`, `true`, `false` and `sizeof` are not names.
- **Bindings.** `fptr_binding_data` holds (unit, struct type, field, implementation, line, `names_function`). The type
  is the one the text declares. A designated entry and an assignment give a binding; a **positional** entry gives a
  reference but **no binding**. Most rows are constants (`names_function` 0).
- Not read: a scalar `cb_t h = fn;` or `fp = fn;`, ternary right sides, macro-pasted or macro-wrapped names, C++.

| repo | new `reference` rows | correct | wrong | unjudged | binding rows / `names_function` |
|---|---|---|---|---|---|
| hiredis `058ebcdf` | 76 | 61 | 0 | 15 | 151 / 87 |
| libuv `9be264a4` | 15 | 11 | 0 | 4 | 272 / 15 |
| curl `01798a0` (no `tests/`, `docs/`) | 57 | 31 | 0 | 26 | 913 / 27 |

### S4 as landed

The same pass reads callback arguments. A name is read when it is a whole argument of a call (`fn`, `&fn`,
`(cast)fn`, `(cast)&fn`), including a call through a member, a pointer or an array element. It is a `reference` row
from the calling function, behind the same shadow filter and the same resolution rule as S2b (`file`, or `import` with
exactly one visible definer; never `unique`). No binding is recorded.

- Not an argument of a call: `if`, `while`, `switch`, `for`, `return`, `sizeof`, a cast and a grouping parenthesis.
- Macro guard (these arguments name a field or a type): `offsetof`, `container_of`, the `va_*` macros, a function-like
  macro the file defines, and a call that has a `struct` or `union` argument. A macro of another file whose arguments
  are only names is read as a call; the resolution rule then drops any name that is not a visible function.
- Before `&`, a parenthesis is read as a cast only when it ends in `*` or is two or more names, so `(flags) & x` is an
  operand and `(cb_t)&fn` is not read.

Measured against libclang (`c_fptr_measure.clang_truth`), the rows this step adds:

| repo | new `reference` rows (`file` / `import`) | correct | wrong | unjudged |
|---|---|---|---|---|
| hiredis `058ebcdf` | 97 / 0 | 57 | 0 | 40 |
| libuv `9be264a4` | 1,201 / 0 | 1,170 | 0 | 31 |
| curl `01798a0` (no `tests/`, `docs/`) | 212 / 21 | 100 | 0 | 133 |

No `fcall_data` row is removed and no `fcall` file edge changes; function fan-in, fan-out and PageRank move. A seeded
sample of 30 libuv and curl rows and another of 30 unjudged rows were read at the call line, all callbacks. The three
rows the design's sample judged wrong (`&timer` in libuv `test/test-fs-event.c`, the parameter `read_cb` in
`src/win/stream.c`, the parameter `write_cb` in curl `lib/ws.c`) are not recorded. The design's sample list was not
kept, so these are new samples.

- Not read: a scalar `cb_t h = fn;` or `fp = fn;`, ternary arguments, `(fn)` in extra parentheses, a call at file
  scope, macro-pasted or macro-wrapped names, C++ and Objective-C.

## Q2. Member-dispatch calls: link, candidates, or nothing?

**Recommendation: a new `fcall_candidates` kind `dispatch`, never a confident edge.**

- A call `x->f(...)` or `(*x->f)(...)` whose receiver `x` has a known struct type T produces one candidate row per implementation bound to (T, f), with the
  binding's file and line. With no receiver type, or no binding for (T, f), the row stays external as today.
- C has no receiver typing today: `receiver_types_of` (`gitgalaxy/core/receiver_types.py`, #8161 X3) covers C++, Go,
  Rust, TypeScript and JavaScript, and the detector calls it only for those. S3 adds C to it first, reusing the C++
  scanner for `struct T *x` parameters, locals and fields, so the call records `x`'s type.
- It is never a confident edge: the target is a runtime value, and candidate sets are large (curl: 102 of 198 bound
  sites have 10 or more). It works like `variant` (#8161): stored, queryable, not read into PageRank or fan-in.
- Field-name-only keying is rejected, because the sample above showed it producing wrong candidates.

### S3 as landed

- **Typing: plain receivers only** (`x->f()`, `x.f()`). The S1 pass, not `receiver_types.py` (that is the resolver's
  typed-edge path; a C type must never make an edge). It records the declared type of `x` (a parameter or local of the
  unit, else a file-scope variable) and the struct types each file defines, in `calls_out_receiver_types` under `@recv:`
  and `@struct:` keys, so a delta scan sees them. A binding matches by the type **as written**.
- **Unknown, never guessed.** A name declared two ways has no type, and neither has a struct or typedef name that two
  files define. A file with no function and no table use records no definitions, so a duplicate in such a header is not
  seen.
- **Candidates.** `fcall_dispatch_candidates` (caller, field, struct type, implementation, binding file and line), a
  table of its own rather than a `fcall_candidates` kind, whose readers treat every row as a `variant`. The call keeps
  its `fcall_data` / `fcall_external` row; no step, rate, fan-in or PageRank changes, and no unit is added.
- **The `names_function` join.** A binding counts only when its file has a resolved `reference` row for the name, which
  also says which function it is. So a constant, and a binding S2b records but cannot reference, give nothing.

Measured, every row read in source:

| repo | call sites with candidates | rows | wrong | candidates per site |
|---|---|---|---|---|
| hiredis `058ebcdf` | 4 | 5 | 0 | 1: 3 sites, 2: 1 site |
| libuv `9be264a4` | 2 | 2 | 0 | 1: 2 sites |
| curl `01798a0` (no `tests/`, `docs/`) | 6 | 9 | 0 | 1: 3 sites, 2: 3 sites |

A candidate set is what the text binds, not all that can run: hiredis's default `malloc` is not a repo function, and a
value copied from a parameter (libuv `w->work = work`) is not seen. The two sites field-name keying got wrong (curl
`he->dtor`, `pp->do_recv`) get no candidate. The prototype's 15-site list was not kept, so it was not re-judged site by
site.

**Chains (`a->b->f()`) and typedef spellings are not followed.** A prototype that followed them across files gave 32
rows (23 sites, none wrong) on the same repos, hiredis 5 to 19. It needs the member types of every header, and a header
with no function has no unit to hold them. Adding one makes it a node of the function call graph
(`gitgalaxy/core/function_graph.py`), which moved PageRank across the golden repos. The next step is to give
facts-only units a place the function graph and the recorders skip.

Not covered:

- Chains, and a receiver type spelled differently from its binding (`ops_t` against `struct ops_s`), as above.
- **Positional tables have no binding**, so curl's `cf->cft->f()` (its largest dispatch family) would list nothing
  even with chains.
- A function prototyped through a function typedef (`static Curl_recv scp_recv;`) reads as a variable to the S2b
  shadow filter, so `conn->do_recv = scp_recv` records nothing.
- `(*x->f)()` records no call; `x[0].f()` has no receiver name.
- Receivers declared in a header (globals) or returned by a call; C++.

## Q3. Function-pointer variables and parameters: the wrong-link guard

**Recommendation: never resolve a call through a name the caller declares as a function-pointer parameter or local.**

- Today such a call (`cb(x)` with `void (*cb)(int)`, or a typedef'd pointer type such as `uv_close_cb cb`) resolves
  down the ladder by name. The collisions in the three repos all fell out as external, because the namesake was a
  `static` in another file. A non-static namesake is a wrong confident edge (planted fixture: 6 of 6). The guard turns
  "safe by accident" into a rule; its test cases are that fixture shape plus libuv `uv_walk` -> `walk_cb` and
  `uv__stream_eof` -> `read_cb`. This is the one slice that fixes a wrong answer, so it goes first.
- The same declaration list drives the shadow filter in Q1 and S4.

### S1 as landed

A bare call `x(...)` in C is marked, and resolved as external, when its unit sees a variable named `x`: a parameter
(prototype or K&R), a local anywhere in the unit, or a file-scope variable of that file. The call stays recorded. Any
variable of the name counts, so no typedef or type knowledge is needed. A block-scope prototype, a struct member and a
typedef are not variables. `(*x)(...)` records nothing, as before.

- Planted fixture: the 6 false `unique` links are gone; the one direct call keeps its edge.
- Scans before and after: libuv loses 2 edges and the pinned corpus's cpython 1, all three false (two calls through a
  variable, one `struct cpu (*cpus)[N]` declaration read as a call); hiredis and the rest of the pinned C corpus are
  unchanged. No edge is added.
- Not seen (left as before): a global declared in another file or a header, and a local that hides a function the same
  unit also calls directly in another block (both calls are then external).

## Q4. Gate and golden impact

- **Golden masters:** the S2 and S4 `reference` rows change C fan-in and PageRank, which moves C
  function rows and the blast-radius ranks. That needs a re-bless scoped to C, with the drift attributed in the PR.
  S3 candidates and the S1 guard move only `fcall_candidates` and external counts.
- **C call-resolution gate:** unchanged. libclang skips pointer calls, and `reference` and candidate rows are not scored
  (baseline `tests/call_graph_resolution_c_baseline.json` stays put). Report the new rows as their own lines, as the
  Python decorator and reference lines are.
- **Precision gate:** a hand-judged sample per slice (at least 30 rows, read in source, curl plus a gate repo),
  recorded in the PR. `tests/tools/c_fptr_measure.py` scores the Q1 and Q3 shapes against libclang as a report; it
  is not a gate.

## Implementation slices

Each slice is its own PR, and none needs a later one. S3 needs the bindings of S2b.

| slice | change | files (expected) | evidence |
|---|---|---|---|
| S1 (landed) | Q3 guard: function-pointer parameters and locals are never resolved by name | `gitgalaxy/core/c_pointer_calls.py` | "S1 as landed" |
| S2 (landed) | C file-scope unit and `reference` rows for file-scope initializer entries | `c_pointer_calls.py`, `call_resolver.py`, record schema, tests | "S2 as landed" |
| S2b (landed) | the rest of the original S2: field-assignment right sides, function-local initializers, the shadow filter, `fptr_binding_data` | `c_pointer_calls.py`, record schema, state rehydration, tests | "S2b as landed" |
| S3 (landed) | C receiver typing, then `dispatch` candidates from typed receivers and (type, field) bindings | `c_pointer_calls.py`, `call_resolver.py`, `record_keeper.py`, tests | "S3 as landed" |
| S4 (landed) | callback-argument `reference` rows (scoped steps, shadow filter) | `c_pointer_calls.py`, tests | "S4 as landed" |
| S5 (landed) | `docs/function_call_graph.md` and `docs/graph_accuracy.md` updated to the final state; report-only lines in `call_graph_resolution.py c` | docs, `call_graph_resolution.py`, test | `docs/graph_accuracy.md`, "C function pointers" |

C++ shares the parser (#9328 types its fields). Extending S2, S2b and S3 to C++ function-pointer members is a follow-on, not
part of these slices.
