---
name: callgraph-miss-sweep
description: The fix loop for the Level 2 call graph (epic #3772) -- triage one language's missed and wrong call links against its compiler reference, pick the biggest bucket, recognise it against the known-pattern table, verify samples against source, root-cause one with explain_call.py, file or find the issue in milestone "Compiler call-graph comparison", fix it, and prove the NET change (fixed minus newly broken) before shipping. Use when the user says "work the call-graph misses", "improve <lang> call-graph recall/precision", "fix the next call-graph bucket", "run a call-graph sweep", or picks up a bug in that milestone. NOT for adding a language's reference (callgraph-language-onboarding), not for the graph-shape catalog's gap cases (graph-shape-gaps), and not for Level 1 callee-name accuracy vs tree-sitter.
---

# Call-graph miss sweep

The tools: `callgraph_triage.py` (where the gap is), `explain_call.py` (why one link resolved as
it did), `callgraph_check.py` (is it ready). They're described in `docs/graph_accuracy.md`.
The mechanical part (run triage, report buckets, draft issue text) can go to the
`callgraph-triage-scout` agent (Haiku). Judgement stays here: which bucket, what the source
really says, and whether a fix is net positive.

A reference is not ground truth. Nothing is called an engine bug until a sample was read in
source (CLAUDE.md, "Comparative claims and AST comparison").

## 1. Start green, and keep a "before"

```
python tests/tools/callgraph_check.py --langs <lang> --skip crucible,tree-sitter   # gates must pass first
python tests/tools/callgraph_triage.py <lang> --samples 5 --json /tmp/before.json
```

Keep `/tmp/before.json`: it's the denominator for the net-change rule (step 7).

### Local measurement traps (call and import graph)

- **Graph-ledger counts go stale.** `last_seen_count` in `docs/self_scan/graph_comparison_ledger.json` can be far
  off (nim: 135 recorded, 10 live): run the accuracy tool and read the current instances before sizing a slice (#9895).
  `still_reproduces` can be false for most of a round's open shapes: count the reproducing ones first (#10077).
- **Before judging graph-ledger shapes, read "Left open (needs an owner ruling)" in the earlier #3799 PR bodies:** a later
  round re-judged shapes that were held on an unanswered question (#10077).
- **A "zero wrong links" measurement needs a planted positive control:** one caught a script that read the wrong column
  (the `fcall_data` bullet below) and so counted no links (#10079).
- **Before calling a C/C++ callee that the unit never writes an engine error, look for a function-like macro it invokes:**
  the unit gets the macro body's callees on purpose (#6770, #10089).
- **A unit the slicer adds outside `func_start` (the JS/TS keyword-named class methods) must also be merged into the
  rule-loop count, and needs its own argument count:** the `args` rule excludes the same names (#10100).
- **The shape miner reads Ruby `autoload` only with no receiver or `Kernel`:** a catalog case with another receiver can't
  carry an `import:autoload` shape (#10104).
- **`graph_shapes.py <lang>` passes with a wrong catalog `shape` key:** run `tests/tools/test_graph_shapes.py` after
  editing a catalog (#10107).
- **Match CI's parser pack.** A local venv's `tree-sitter-language-pack` can trail the pin (1.21.0 vs 1.24.0), which
  shows as a failing tree-sitter step (php, powershell) that is not drift. Measure and regenerate graph baselines with
  `ci/requirements/treesitter.txt` in a private venv, or in a scratch `pip --target` dir first on `PYTHONPATH`
  (`heavy-run.sh` keeps your `PYTHONPATH`; `pr_gates.py` replaces it with its own checkout) (#9896, #9902).
- **C++: local libclang can score slightly differently from CI.** Fill a call-resolution baseline from a dispatched
  Graph Accuracy Audit log, not a local run (#9900).
- **PHP on a box without PHP:** put `php` / `composer` wrappers on `PATH` that `docker run` an image of php:8.4-cli
  plus composer:2, mounting `/tmp` and the scip-php cache (#9909).
- **`import_graph_accuracy.py --ledger` rewrites every language's entries.** For a new language merge only its own
  results: `graph_ledger.merge(iga.measure(iga.CORPUS, (lang,), 1, 0, graph_ledger.LEDGER_EXAMPLES), "import")` (#9905).
  The CLI refuses a language list with `--ledger` or `--regenerate`; `--ci` accepts one (#9957). After a hand change to
  a baseline `families` block, run that merge for the language too (#10068). `--regenerate` therefore writes every
  language: another language's drift fails `test_graph_ledger.py`, so keep only your language's baseline entry, or
  refresh the ledger too (#10104).
- **A regenerated `call_graph_accuracy.py` baseline needs `--ledger` too,** or `test_graph_ledger` fails: the ledger's
  `families` must match the baseline's. `--ledger` rewrites timestamps and examples across the whole ledger, so when
  another open PR touches it, copy over only your changed entries (#10057, #10059).
- **A label split changes the baseline's `families` counts, or `--ci` fails.** When main already drifts from the
  baseline, edit only the affected families: `--regenerate` carries the drift into your PR (#10063).
- **A new `_declaration_capture` rule must be allowed in that language's strict-suite schema test,** which rejects a
  rules key outside its baseline schema (`test_<lang>_strict.py`) (#10068).
- **A change to what counts as a call** also moves `CONTRACT_NON_CALLS` / `ts_functions` in
  `tests/tools/call_graph_accuracy.py`: only CI runs that audit (on the pinned tree-sitter), not `pr_gates`. Grep the tests
  for the construct before settling the file list; an older test in another file can pin the old behaviour (#12555).
- **A new per-file fact on `_File` in `call_resolver.py`** goes in its `__slots__` too (#12549).
- **Read every new resolver edge on the real corpus, not only the golden counts:** a module recorded as a class made a
  false edge that every unit test missed (#10044).
- **A graph-shape catalog case without `decoy = "string"|"comment"|"name"` needs a `shape`,** and it must be a key the
  miner reports for the case's own files (#10044).
- **A committed baseline's `families` block can be stale while the gate passes.** Before blaming your diff for a family
  change, measure `origin/main` in a detached scratch worktree (set `IMPORT_GRAPH_CORPUS_PATH`) (#9907).
- **To attribute drift in a call-resolution row,** run today's `tests/tools` against `git archive <sha> gitgalaxy`
  unpacked in a scratch tree; the cached reference is reused (#9909).
- **A file the scan excludes can push an import-truth extractor to the wrong fallback target.** Check the disk before
  taking a second candidate (#9914).
- **A truth fix that moves instances between shape families trips the per-family baseline.** Regenerate the whole
  baseline and check that only the expected rows moved (#9914).
- **`callgraph_check.py --regenerate` writes nothing when any step fails,** including a miss family that grew only
  because the reference grew. Run `call_graph_resolution.py <lang> --regenerate` and say why in the PR (#9961).
- **Python's gate needs `pyan3==2.9.0`, which the selfscan venv lacks:** `pip install --target <scratch> pyan3==2.9.0`
  and add it to `PYTHONPATH`. A control worktree also needs the sibling import-graph corpus path (#10028).
- **Self-scan DB call links are in `fcall_data`,** where `src_func_name` is kept only for a synthetic top-level slice
  (`src_func_id` NULL). Get the caller by joining `function_data.id` to `src_func_id` (#9954).
- **A graph-comparison example's line is where the callee name first appears in the function,** not the line the engine
  matched: find the matched position before judging (#9983).
- **A cause label in `call_graph_accuracy.py` tests call nodes with `_is_call_node`,** as `ts_functions` does, not bare
  `CALL_NODE_TYPES`: otherwise language-specific call nodes are labelled `?` (#9983).
- **tree-sitter-tcl is not a reliable truth reader:** `package require X;  # comment` or any parse error silently drops
  commands (#9957).
- **`tags.scm`:** the JavaScript query captures a member call's `arguments` child (a `template_string` for a tagged
  template), so step up by the parent's `arguments` field, not by node type. The pack's TypeScript query only adds to the
  JavaScript one: concatenate both, as `graph_shape_miner.TAGS_QUERIES` does (#9991).
- **C++: do not map every parameter alias to its target class** (`wstring_view` / `format_string` lose meaning); map
  only where an argument is exactly the target (#9978).
- **Resolver / shield / extractor traps (2026-12):**
  - Spans: a C unit can run to end of file when `#if` branches split its braces (#10144); `_call_scan_shield` /
    `_apply_literal_shield` do not preserve length, so cut raw code by unit offsets first, then shield (#10176);
    `_blank_nested_units` returns None for keyword-sliced (Mode D) units (#10195); prism output can hold unbalanced
    quotes, so never pair quotes across lines unchecked (#10180); the shared literal shield assumes C/Python quoting
    (doubled-quote strings need their own pattern, #10236); Ada's shield runs before `_calls_out_rewrite` (#10168).
  - A rewrite or mask that blanks one word can hand the match to the word before it (`a b {` -> `a {`): blank the
    whole run or break the delimiter instead (#10200, #10228). A pre-shield that restores text can expose false calls:
    diff `calls_out` per unit in both directions, on the corpus, not hand snippets (#10191, #10176).
  - Resolver: this/self receivers return early in `_resolve_one`'s `_SELF_RECEIVERS` branch (#10197); the JS
    `func_start` captures no group (`match.lastindex` is unusable, #10197); `extract_raw_imports` strips `{}`, so
    accept `$0%/*` and `${0%/*}` and test through the extractor (#10130).
  - Never append a unit to `functions` (even a calls-only carrier) unless it carries something: it adds a graph node,
    moves PageRank and breaks function-count tests; a file-sized unit also runs every per-function regex, so time a
    minified input (#10151, #10172).
  - A ledger example records only the first textual occurrence of a callee, and a row can point at a comment: re-read
    the unit and check the code stream dropped the line before blaming the engine (#10161, #10221).
  - A shield fix that changes which units exist moves the baseline's FN families and the ledger together (#10135); a
    change to a persisted per-file fact also bumps that language in `state_rehydrator.FACT_VERSIONS` (#10192); a
    change that moves occurrences into an already-ruled ledger shape needs the bucket split (`_OWN_FAMILY_FN`, #10191).
  - Settle TypeScript syntax with the pinned compiler, not tree-sitter (`run<T>!(x)`, #10164); tree-sitter Crystal
    errors on real files, so no nesting oracle (#10183). scip-go skips `testdata`, gives each `func init()` of a
    package one symbol, and `go` is off PATH (use the cached toolchain; GOPATH/GOCACHE in scratch, #10238).
  - Bucketing one-sided compare edges: key by the full tuple and check the bucket sum equals the difference (#10238).
    A resolver change can move the call-pair total (self-named calls leave recursion for external, #10230).

- **Traps in `calls_out` passes (2026-12, second batch):**
  - Haskell: an indentation-dependent step runs before `_calls_out_masked_blocks` (it blanks definition heads and fakes
    indents, #10485); blank a guarded head in the rewrite, after the layout passes, or the bare `|` line makes the line
    above read as a clause head (#10522); earlier patterns are already blanked, so keep a look-ahead after `}` on one
    line (#10529); test a quote-masking change with two adjacent char literals including `'\''` (#10513).
  - Java: `_anonymous_literals`' parenthesised pattern must refuse `->` inside the list (a `when` guard lambda is eaten);
    the brace-safe stream blanks char literals, so `case 'c' ->` reads as `case ->` (#10535).
  - A false-call shape and a lost-call shape in one language can be one bug: check whether the literal shield's quote
    pairing flipped before editing the call regex (#10542).
  - Blanking type syntax or a qualifier must keep every length and newline (the call scan and the nested-unit rescan
    read offsets) and can erase the `<expr>` marker: test marker values first (#10721, #10805).
  - Before adding a callee filter, search the tests for a decided rule (`size_t(h())` is pinned as a call); classify
    C/C++ ledger sites as dead-branch or live, many sit in `#ifdef` toggles the crucible excerpt never defines (#10779).
  - `calls_out` tests are in `tests/core_engine/` and `tests/extraction/languages/test_calls_out_*`: run both (#10801).
  - Before blessing a slicer change, compare per-function output over the crucible's files between `origin/main` and
    your branch (#10583).
  - A mixin applied to whatever runs a module's own methods needs a separately keyed row in `call_resolver`, not the
    module's parents row (#10835).
  - A new C-family call form also goes in `callgraph_oracle.callee_node`, or the DOOM check calls it engine-only
    (#10863).
- **Regenerating baselines and ledgers (2026-12, second batch):**
  - `call_graph_accuracy.py --ledger` cuts each shape's `last_seen_examples` to the default cap: pass `--buckets 500`
    (#10506). With `LANGS` narrowed, `--regenerate` writes only that language: merge the entry back (#10788).
  - Baselines on main can be stale: take only the rows your change causes, and measure a control from a full
    `git archive origin/main` export (a partial one lacks the crucible pin file) (#10559, #10737).
  - Ledger examples are capped and do not show which pairs moved: collect the engine-only (file, unit, callee) pairs
    with the new predicate patched off and on in one script (#10788).
  - A grammar bump can start scoring functions that were silently unmatched: a new "miss" is not always a new bug
    (#10642).

## 2. Pick one bucket

Rank by edges at stake (the count column), with two adjustments:
- **Precision before recall of the same size.** A `wrong` or `external` link is a confident
  edge: it feeds function PageRank, fan-in and cross-file `fcall` edges. A missed link only
  under-counts.
- **A bucket that matches a known pattern** (step 3) is cheaper than a new one.

Broad buckets (`resolved_outside`, `not_extracted/other`, `ambiguous/receiver`) mix causes, so
**split them before choosing:** `python tests/tools/callgraph_triage.py <lang> --split <bucket>`
classifies every sample's call site by shape (spread, `new X`, qualified with its receiver,
chained `)`, bare, template) and counts shape:receiver pairs. The first `resolved_outside` on
zod (269 edges) split into:
- `z.x()` self-imports: 133 (#3789);
- `processors.x()` namespace aliases: 53 (#3788);
- spreads: 64, 40 `...f()` and 24 `...errorUtil.f()` (#3787);
- the rest (19): `util.x()`, bare calls and noise.

## 3. Known patterns (check before diagnosing from scratch)

| triage bucket / shape | root cause | where to fix | issue |
|---|---|---|---|
| `unmapped_dst` on `x;`-terminated lines | links to bodyless signatures (interface / abstract / overload) | detector `def_shape` = `signature`, resolver skips it | #3757 (fixed) |
| `wrong`: bare call lands on an object-literal method | member treated as bare-callable | `def_shape` = `member` kept out of `bucket.free` | #3758 (fixed) |
| `wrong` among same-name defs in one file | block scopes (`const Node` per callback) | TS/JS nearest-preceding binding | #3759 (fixed) |
| `external` | untyped receiver's built-in (`str.trim()`, `map.get()`) hits a repo method | resolver untyped-receiver fallback: JS/TS `_BUILTIN_INSTANCE_METHODS` -> `receiver`, `_BUILTIN_NAMESPACES` -> `none` | #3756 (fixed, ts/js; other languages unmeasured) |
| `caller_unmapped` for `async "key"()` | modifier captured as the name | detector quoted-key naming | #3760 (fixed) |
| `resolved_outside`, site `...f()` | spread recorded as qualifier `<expr>` | TS/JS qualifier capture | #3787 (fixed) |
| `resolved_outside`, `ns.f()` with an alias ≠ file stem | namespace-import alias not mapped | import graph / resolver | #3788 (fixed) |
| `resolved_outside`, `pkg.f()` for the repo's own package name | self-import by package name unresolved | import graph (`package.json` exports, workspaces) | #3789 (fixed) |
| `explain_call` WARNING: `class` fresh vs `file` rehydrated | delta scans lose class inheritance | `state_rehydrator.py` | #3786 (fixed) |
| `not_extracted/in_string` | calls inside template-literal interpolation are blanked with the string | prism / detector calls_out | none yet |
| `not_extracted/after_nested_def` | the caller's span ends where a nested function starts | detector span / loc | none yet |
| `not_extracted/same_name` | a call to a different function of the caller's own name, dropped like recursion | detector calls_out | none yet |
| `ambiguous/receiver` | `x.m()` with an untyped receiver | receiver typing (Python has `typed`, #3693) | per language |
| `wrong` / `confident_other_target`, target in the same file as the reference's | a different overload of the right method (Java: 1,653 of 1,923 wrong on gson) | overload choice by argument count (`calls_out_arities`, resolver `OVERLOAD_LANGS`); ties become `ambiguous/overload` | #3835 (fixed, java; add a language to both lists) |
| `unmapped_dst` on Java interface / abstract methods | links to bodyless Java declarations | extend #3757's `def_shape` = `signature` beyond TS/JS | #3836 (fixed, java) |
| `wrong` / `external`: `field.m()` inside a class that also has `m` | the explicit receiver is ignored and the caller's own class wins | resolver: an explicit non-`this` receiver whose `file` answer is the caller's own class becomes an ambiguous `receiver` when another visible class defines `m`; java `->` is a lambda arrow, not a qualifier separator (Kotlin/Groovy/Scala left out: unmeasured) | #3837 (fixed) |
| `ambiguous/unseen` on `new X()` / bare calls between `src/test` and `src/main` | a package split over a module's source sets is two directories, and visibility was per directory | resolver `_package_dir`: java/kotlin/scala/groovy map `m/src/<set>/<lang>/p` to one package key (module-aware); gson 64.9% -> 71.5% recall | #3772 (fixed; real `package` declarations unused) |
| `resolved_outside`, site `self.m()` (rust: 239 of 424 on serde-rs/json) | `impl` methods have no owner, so `self` has no class to walk | resolver `_IMPL_SELF_LANGS`: a `self` receiver reaches any definition; other receivers stay closed (widening all gave `external` 40 -> 138); rust recall 39.9% -> 60.1% | #3772 (fixed) |
| `caller_unmapped` / `not_extracted`, C++ `Foo<T>::bar() {` named `::bar` | the name tokenizer splits at the class template's `<`, `,`, `>` and keeps the tail; the header's `Foo<T>::m(` then reads as a self-call | detector `_extract_name`: strip a template argument list followed by `::` (cpp only); own-header filter strips it too; fmt recall 21.5% -> 22.0% | #3772 (fixed) |
| C++ `not_extracted/other` (fmt, 870 vs libclang 18, #9328, measured 2026-11-26) | not alias typing: macro-expanded callees (`FMT_ASSERT` -> `assert_fail`, ~445), implicit conversion operators with no call text (~155), `T x(args);` / `T x;` declarator constructs (~30), and alias-named ctor calls (`string_view(s)`, `memory_buffer()`, ~50) that DO link (alias map, #9299) but to a different ctor of the class than the reference's (`basic_string_view(const Char*)` @537 vs the template ctor @549: an overload choice by argument type) | macro: preprocessor-blind by design; conversion operator: no text to extract; declarator construct: detector `calls_out` (not the resolver); ctor choice: see the `ambiguous/overload` row below | none yet |
| C++ `wrong` / `confident_other_target` on `x.begin()` / `x.end()` in one caller (fmt `color.h:format`) | one edge per (caller, callee name): `emphasis.begin()` and `reset_color.begin()` are different classes' `begin`, the resolver keeps the best-ranked receiver only; the triage also keys several same-named `format` overloads as one caller. Not alias typing (`auto v = Alias(..)` receivers type correctly, checked with a fixture) | resolver: one row per (caller, callee, receiver class) would be a schema change | none yet |
| C++ `caller_unmapped` on gtest `TEST(a, b) {` (fmt 128 -> 33, #9328) | a lone scope macro line (`FMT_END_NAMESPACE`, `FMT_BEGIN_EXPORT`, `G_END_DECLS`) before the definition was read as a return type by the generic `func_start` branch: the unit was named `TEST`, or started at the macro | `cpp.py` `_SCOPE_MACRO_LINE` lookahead (BEGIN/END/NAMESPACE/DECLS word); recall 54.9 -> 55.3%, but resolution recall 79.9 -> 78.9% (newly mapped test callers add 26 overload-ambiguous named calls to its denominator), so the baseline was regenerated and the PR says so |
| C++ `ambiguous/overload`, `file f(path, flags)` / `buffered_file(...)` (fmt 330 -> 314, #9328) | a class's ctors are inline in the header and the 2-argument one is defined out of line in the header's own `.cc` (`file::file`): the overload set was per file, so the call fit no header overload | `_overloads`: cpp members of one owner join across files of the same stem (`os.h` + `os.cc`); recall 55.3 -> 55.8%, strict precision 91.7 -> 91.8%, `confident_wrong_overload` 8 -> 8. The rest of the bucket is template free-function overloads (`format`, `format_to`, `to_string`, `join`: ~250) chosen by argument type, not arity | none yet || C++ `ambiguous/overload`, `file f(path, flags)` / `buffered_file(...)` (fmt 330 -> 314, #9328) | a class's ctors are inline in the header and the 2-argument one is defined out of line in the header's own `.cc` (`file::file`): the overload set was per file, so the call fit no header overload | `_overloads`: cpp members of one owner join across files of the same stem (`os.h` + `os.cc`); recall 55.3 -> 55.8%, strict precision 91.7 -> 91.8%, `confident_wrong_overload` 8 -> 8. The rest of the bucket is template free-function overloads (`format`, `format_to`, `to_string`, `join`: ~250) chosen by argument type, not arity | none yet |
| C++ `ambiguous/overload`, argument typing (fmt 314 -> 309, #9328 slice 2) | the chooser's C++ argument types were wrong or missing: `L"x"`/`u"x"`/`U"x"` read as `char*` (a wide literal picked a narrow-string overload), and `std::move(x)`, `std::forward<T>(x)`, `static_cast<T>(e)`, `&x` had no type | `overload_types.py`: a wide literal is `wchar_t*`/`char16_t*`/`char32_t*` and is compatible only with its own string classes; the cast/move/address forms are typed. Small: recall 55.8 -> 56.8%, resolution 79.0 -> 79.2%. The bucket is mostly SFINAE (`enable_if`) overloads, `std::locale` vs `format_string`, and lowercase `T(...)` ctor expressions (needs repo class names) | none yet |
| C++ `ambiguous/overload`, alias-typed argument (fmt 309 -> 308, #9328 slice 4) | a call argument typed by a `using X = Y<..>` alias (`memory_buffer buf; to_string(buf)`) was compared to the parameter's class `Y` by its alias name, so the specific overload never beat the bare-`T` template by partial ordering | `call_resolver.py`, before `_choose_overloads`: map each C++ argument type through `class_alias_targets` (same map the receiver typing uses) | `test_call_resolver_cpp_alias_arg_9328.py`; the rest of fmt's 308 are SFINAE (`FMT_ENABLE_IF`) sets and locale-vs-format-string `format`/`print`, which stay ambiguous on purpose |
| C++ `caller_unmapped`, reference callers `format_string_checker<Char, N, ...>`, `fstring<T...>`, `value<Context>`, `operator char *` (fmt 33 -> 28, #9328) | not an engine defect: the clang adapter cut `<...>` only for CONSTRUCTOR / DESTRUCTOR / CONVERSION_FUNCTION, and a constructor *template* is kind FUNCTION_TEMPLATE; a conversion operator is spelled `operator char *`, the engine writes `operator char*` | `clang_callgraph.engine_member_name` (reference side). Recall 56.8 -> 57.0%; judged links +12 and 7 of them are `basic_string_view@549` for `string_view("lit")`: the template ctor's reference twin was an unknown name, so the wrong overload read `unmapped_dst` and now reads `wrong` (strict precision 91.3 -> 90.7, `confident_wrong_overload` 8 -> 15: exposed, not new). Engine sibling: `operator const char *` is named `operator const` | none yet |
| C++ `not_extracted/other`, `fmt::memory_buffer buf;` / `fmt::basic_memory_buffer<char, 5> b{};` (#9328 slice 3) | a namespace-qualified construction with no written `T(`: the ctor site's scope (`fmt`, `a::b`) was the bare text, but the resolver reads a namespace qualifier marked `::fmt` / `::a.b`, so the site fell to the receiver ladder, which no class answers, and the `ctor` edge was dropped (unqualified `T x;` linked) | resolver `_ctor_scope_qualifier`, applied where `quals["ctor"]` is built; `cpp_ctor_forms.ctor_sites` output is pinned and unchanged. The triage tool skips `ctor` edges (kind not `call`): measure it in `callgraph_check` (fmt: `ctor` judged 22 -> 30, precision 95.5% -> 96.7%, the reference's `ctor` edges linked 216 -> 223 of 625, labelled-kinds recall 25.3% -> 25.8%; call recall and precision unchanged) | #9328 |
| C++ `not_extracted/other` split (fmt 764 -> 39, #9328 slice 6, triage tool only) | most of the bucket never had call text for an extractor: `macro_expanded` 360 (`FMT_COMPILE` -> `operator()` / `compile_string_to_view`, `EXPECT_WRITE`, `FMT_ASSERT`), `operator_syntax` 229 (`a = b`, `*it`, `it++`), `implicit_construction` 136 (`string_view` from a literal, `fstring`, `locale_ref`) | `callgraph_triage._no_call_text_bucket` (c/cpp only; the callee's name absent from the site line, split by macro call / operator symbol); no engine or baseline change. The 39 left are the extractable leads (a call nested in another's arguments in a local-struct caller) | none yet |
| C/C++ `resolved_outside` / `external`, `fmt::system_error(..)` (fmt, #9328 slice 7) | a `struct X {` inside a `\`-continued `#define` body (fmt `FMT_STRING_IMPL`: `struct FMT_VISIBILITY("hidden") FMT_COMPILE_STRING : base {`) was read as a class that owned every later function of the file, so a namespace-qualified call (free functions only) reached nothing | detector class loop: `_c_directive_spans` skips a class match inside a multi-line directive (c, cpp). fmt linked 1887 -> 1895 of 3311 (recall 57.0 -> 57.2%), `wrong` 29 -> 28; `external` 165 -> 183 is 5 unqualified `system_error(..)` inside `FMT_THROW(..)` that now link to `fmt::system_error`, which is right by source (the reference expands `FMT_THROW` away) | none yet |
| C++ `wrong` / `confident_other_target`, `string_view("lit")` -> `basic_string_view@549` (fmt, #9328 slice 8) | the chooser read `const Char*` (a char-type template parameter) as a pointer to an unknown class, so a string literal fit only the `const S&` template ctor, which libclang drops (SFINAE) for an array | `overload_types._cpp_compat`: a narrow or wide literal binds `Char*` / `CharT*` / `Ch*`. fmt recall 57.2 -> 57.4%, resolution 79.2 -> 79.7%, `wrong` 28 -> 21, `confident_wrong_overload` 15 -> 8; strict precision 90.0 -> 90.3% against main (the 90.7% in the old baseline predates #9737's 18 `external` links) | none yet |
| C++ `missed` / `ambiguous`, `file_.close()` in an inline method whose class shares a field name with another class of the file (fmt `os.h`, #9328 slice 9) | the detector's file-wide field map types a name `""` when two classes disagree (`FILE* file_` in `buffered_file`, `file file_` in `ostream`), and the resolver's lineage merge kept the empty type (`fname not in receiver_types`), so `ostream::close` never reached `file::close` in os.cc | `call_resolver.py` cpp lineage merge: an empty receiver type yields to the caller's own class field type (`if not receiver_types.get(fname)`); recall 57.4 -> 57.6%, resolution 79.7 -> 79.9%, precision unchanged. The +2 `external` / +2 `unconfirmed` that appeared were read against the source: correct engine links on dependent (template) types, libclang's reference blind spot, not wrong links. A local declared with the field name keeps its own type (test pins it). The principled home is the detector's per-class field map (sibling gap) |
| C++ `resolved_outside` / `ambiguous/overload`, `fmt::weekday(6)` inside `TEST(chrono_test, weekday)` (fmt, #9328 slice 10) | a gtest unit is named for the macro's argument and was an ordinary free function: it shadowed the real `weekday` in its own file, took links from other callers, and a same-named call in its body was dropped as recursion | detector `_named_by_test_macro` (c, cpp): the unit gets `def_shape` `C_MACRO_NAMED_SHAPE` (#9327: a caller, never a target) and keeps its same-named calls. fmt linked 1907 -> 1984 of 3311, `ambiguous/overload` 308 -> 246, `resolved_outside` 47 -> 35, `wrong` 21 -> 17. Open: `BOOST_FIXTURE_TEST_CASE(name, Fixture)` names the unit `Fixture` | none yet |
| C++ `ambiguous/receiver` / `resolved_outside`, member call on a temporary: `T(a).m()`, `T{a}.m()`, `static_cast<T&>(e).m()` (fmt, #9328 slice 11) | the receiver's type is written at the site, but `X()` was only typed through `X`'s return type (a class has none), a `{}` temporary gave no chain, and a named cast read as a call to `static_cast` | `extract_expr_chain(cpp=True)` writes `T()` for braces and named casts; resolver `_temporary` types it as the class when no non-ctor function shares the name, never `std::`. fmt linked 1984 -> 1989 of 3311. libclang files 4 of the new links `external` although it maps no call at all to those three members (reference gap) | none yet |
| C++ `missed` / `ambiguous/overload`, one unreadable parameter (fmt, #9328 slice 12) | `param_types` returns None when ANY parameter of ANY candidate is unread, so the chooser drops the whole set: `T *name`, `::std::T*`, `unsigned long long`, `T (&a)[N]`, function / member pointers, `X<C>::type`, attribute macros; the C#/Kotlin modifier strip also ate `val` / `internal` | `overload_types._cpp_param_type`: read the spelling, or return "" (unknown), never None. Typing a new argument kind (`char buf[N]`) wakes old compat rules (`T*` rejected a `char*`): read every NEW link, `unconfirmed` too (+2 linked) |
| C++ `external` on a receiver call whose callee is plainly in the repo (fmt, #9328 slice 13) | the REFERENCE, not the engine: a header function was walked only from the first includer, a C++20 module unit, where libclang gives a namespace `export`ed declaration a USR without the namespace (`external` links 190 -> 32, judged 2009 -> 2167) | `clang_callgraph._build_cpp`: union over every parse, as C does (strict 90.6 -> 97.8). Still open: `pattern()` unwinds ONE specialization level, so a member template of a class template (`Buf<char>::append<U>`) reads `external` |
| C++ `ambiguous/overload`, `auto buf = memory_buffer(); to_string(buf)` and a parameter spelled `format_args` (fmt 249 -> 241, #9328 slice 14) | an `auto` local built by a construction had no type; slice 4 read aliases on arguments only, so the alias-spelled parameter never matched its own target class | `overload_types.declared_value_types` marks `auto x = Name(..)`, the resolver types it only as a repo class; `_as_written` reads a parameter alias only where an argument is exactly its target. Two broader tries were dropped: mapping every parameter alias lost `format_string` / wide information (+1 wrong), and typing a factory's return (`std::locale`) ruled out `locale_ref`, a class it converts to | `test_call_resolver_cpp_auto_construct_9328.py` |

A pattern found in one language usually exists in its neighbours. Bodyless signatures apply to
Java, C#, Go interfaces and Rust traits. String interpolation applies to Kotlin, Swift and Ruby.
When a fix is language-gated, say which languages it deliberately leaves out, and why.

## 4. Verify against source

For 10-20 samples of the chosen shape, open the site (`path:line` from triage) and decide:
- **engine defect:** the reference is right;
- **reference blind spot:** e.g. `any`, uninstalled packages, pyan's getter inferences;
- **both defensible.**

Only engine defects count. If the reference is wrong, record it in the issue and move on; don't
"fix" the engine toward it.

## 5. Root-cause one representative

```
python tests/tools/explain_call.py <master.db | repo> <file>:<function>[@line] <callee>
gitgalaxy scan <repo> --db-only --debug --output /tmp/x && grep "WORKER-TRACE] extracted functions for <file>" <log>
```

`explain_call` prints the step, the qualifiers tried, and every candidate with owner,
`def_shape` and reach (bare/receiver). It also checks its re-run against the scan's recorded
rows; a WARNING there is itself a finding (that's how #3786 surfaced). Decide the layer:
- **detector:** names, spans, `calls_out_to`, qualifiers;
- **import graph:** which files the caller sees;
- **resolver:** the ladder.

## 6. File or find the issue, then fix

- **Issue:** search milestone "Compiler call-graph comparison" first. A new issue needs the
  bucket, count, 2-3 source-verified samples, the `explain_call` output and the likely fix.
  Labels `bug`, `core-engine`.
- **Fix:** the smallest change at the layer from step 5. Tests at that layer:
  - detector: `_slice_by_braces` names/shapes, as in `test_detector.py`;
  - resolver: a minimal `_file(...)`/`_fn(...)` universe, as in `test_call_resolver.py`.
- **A new persisted per-function field** needs all of: the recorder column, a `_heal_column`
  for old DBs, and a round-trip test in `test_fcall_data.py`. The rehydrator copies every
  column; `def_shape` in #3767 is the precedent.
- **Language scoping differs:** a rule that is right for TS/JS (nearest preceding binding) is
  wrong for Python (the last redefinition wins). Gate by language and add a guard test for the
  languages you left out.

## 7. The net-change rule (the one that bites)

Score the fix on the whole corpus, **fixed and newly broken**, not only on the shape it targets.
#3759's first attempt fixed 3 links and broke 3, which is zero net. It only worked once the
root cause (members counted as bindings) was fixed instead of the symptom.

```
python tests/tools/callgraph_triage.py <lang> --samples 5 --json /tmp/after.json
```

- **Compare bucket counts and precision verdicts, before against after.** Every bucket that
  grew needs an explanation.
- **Gated metrics:** `confident_precision_pct`, `recall_pct` and `resolution_recall_pct` must
  not drop more than 0.5 points in **any** language. Resolver changes are shared.
- **Ungated metrics** (ambiguous precision, strict precision, unmapped) can legitimately move.
  Say why in the PR. #3767 moved ambiguous precision from 54.5% to 32.1% because signature
  targets became ambiguous rows, and ambiguous rows are never edges.

## 8. Verify and ship

```
python tests/tools/callgraph_check.py --regenerate      # every gate + tests + crucible + tree-sitter + lint, then baselines
```

- **Golden masters:** confident links feed the blast-radius fields. `callgraph_check` runs
  crucible in both modes when tiktoken's encoding is reachable and zero-dependency otherwise.
  If it's zero-only, CI's `crucible-audit (full-precision)` is the check for the other half.
  Say so in the PR.
- **PR body:**
  - a before/after table covering every gated metric, the bucket it targeted, and the ungated
    moves with reasons;
  - `Fixes #N`;
  - milestone "Compiler call-graph comparison".
- **After pushing,** watch CI. The Windows matrix (`full-suite-gate.yml`) runs only on labelled
  PRs. A Windows-only failure in code you didn't touch is diagnosed on the PR with a proposed
  patch, not silently fixed in scope.
