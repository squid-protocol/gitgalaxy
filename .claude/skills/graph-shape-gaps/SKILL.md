---
name: graph-shape-gaps
description: Work one graph-shape gap issue end to end -- the catalog cases (`IMP-<LANG>-NNN` / `CALL-<LANG>-NNN`, `status = "gap"`) grouped by engine mechanism in milestone "Compiler call-graph comparison" -- and grow the catalog from what real code writes. Covers sizing a case by how often the shape occurs in the corpus pool, reading real examples before calling it a bug, fixing the mechanism across every language the issue names, flipping the case to `supported`, adding catalog cases for the most frequent untested shapes of the same mechanism, and refreshing the pool counts. Use when the user or a churn worker picks up an issue whose checklist names catalog case ids, says "fix the graph-shape gaps", "work the <mechanism> gap issue", "add catalog cases for the uncovered shapes", or "re-mine the pool". NOT for buckets measured against a compiler reference (callgraph-miss-sweep), for adding a language's reference (callgraph-language-onboarding), or for the ledger-shape list on #10128.
---

# Graph-shape gaps

The catalog (`tests/graph_shapes/<lang>/catalog.toml`, rules in `tests/graph_shapes/README.md`) pins one tiny fixture
per import or call shape. A `gap` case records what the engine draws today (`observed`) next to the right edges
(`expect`), and its `issue` names the engine-fix issue for its **mechanism**, not its language: one issue per cause,
with its languages listed (super / base calls, calls outside a function body, calls inside closures, path-built
imports, ...). A language whose call graph is missing at the root has its own issue.

The miner (`tests/tools/graph_shape_miner.py`) says how often real code writes each shape. A count says how common a
shape is, not whether the engine gets it wrong: only a catalog case shows that.

## 0. Environment

- Work in a worktree off `origin/main`; never read committed files from a lagging checkout's working tree.
- Use CI's parser pack: `pip install --target <scratch> --require-hashes -r ci/requirements/treesitter.txt` and put
  `<scratch>` first on `PYTHONPATH`. A different `tree-sitter-language-pack` changes shape keys and counts.
- The traps in `.claude/skills/callgraph-miss-sweep/SKILL.md` ("Local measurement traps" and "Resolver / shield /
  extractor traps") apply here: read them before a resolver or shield change.
- Run the graph-shape pytest files from `/tmp` (not the repo root); the two take about 8 minutes (#10936).
- A fixture file under `docs/` can draw no edge for a link the engine draws under `sub/`: use a neutral directory name (#10883).
- `test_the_miner_registers_jcl_as_grammarless` pins the exact `GRAMMARLESS` set, so a new lexical miner extractor puts that test file in the PR (#10883).
- Zig tests need the pack pinned in `ci/requirements/treesitter.txt`: the selfscan venv's 1.21.0 fails nine `tests/tools` tests (#10898).

## Which gap next

The order is computed, not chosen: `python tests/tools/graph_shape_priority.py rank` (page `docs/graph_shapes/priority.md`
on `generated`). Score = language weight (share of the archetype-training corpus, so C before Erlang; COBOL / JCL
floored by owner policy) x graph weight x the share of that language's real uses the slice unlocks. A slice is one
engine-fix issue's `gap` cases in one language (fix), or the most-written untested shapes of a language (probe: write
catalog cases; a failing one becomes a gap). The anchor issue's checklist is that ranking: take the first unticked
line, tick it when its cases are `supported` or ruled out of contract. Knobs: `tests/graph_shapes/priority.toml`.
Regenerate the checklist with `issue-body --keep <old body>` after merges, a re-mine or an archetype retrain.

## 1. Read the case

```bash
python tests/tools/graph_shapes.py <lang> --only CALL-XX-NNN      # expect vs what the engine draws now
python tests/tools/graph_shapes.py <lang>                         # the language's whole grid
```

Before touching code, confirm the case is right. The fixture is the spec, but read `expect` against the
language's own documentation. A wrong `expect` becomes `truth-bug` with a `why`, never an engine change. Check the
contract (`docs/calls_out_rule_contract.md`) as well: a shape the engine deliberately leaves out becomes
`out-of-contract` with a `why`, and the checklist line says so.

## 2. Size it by real code

The scoreboard is the generated coverage pages (`tests/tools/graph_shape_coverage.py`, published at
`generated/docs/graph_shapes/`): per language, one bar per shape real code writes, most-written first, coloured by
its catalog status, and the share of real uses that are supported, partly supported, a known gap or untested. They
render from `docs/graph_shapes/pool_counts.json` (the committed counts) and the live catalogs, so a PR that flips a
case shows its effect in the generated-docs job summary. Locally: `python tests/tools/graph_shape_coverage.py
render` (git-ignored output in `docs/graph_shapes/`) or `... table`.

For file:line examples of one shape, run the miner on the pool:

```bash
python tests/tools/graph_shape_miner.py /nvme-data/gitgalaxy-data --lang <lang> --uncovered --examples 5
```

- Rank by **repositories** before occurrences: one generated or vendored repository can write a shape 10,000 times.
- Open five of the examples in source. A shape key is structure only: if the examples are not the mechanism the issue
  names (a decoy, a macro, generated code), the count does not belong to this issue.
- Refresh the counts only when the extractors or the pool change (a new language's extractor, a new key), never in a
  fix PR: `graph_shape_coverage.py mine /nvme-data/gitgalaxy-data --crucible <language-crucible> --jobs 10` with CI's
  parser pack and the sandbox off (about half an hour; `--lang X` re-mines one language and keeps the others). A
  grammar that aborts the process on a file (Crystal's scanner does) costs a retry, not the run: the file is skipped
  and counted as `crashed`.

## 3. Fix the mechanism, not the case

Find the layer with `explain_call.py` (the `callgraph-miss-sweep` skill, step 5): detector (units, spans,
`calls_out`), import graph, or resolver. Then:

- Fix it for **every language the issue lists that shares the code path**, in one PR when the fix is one change. A
  language-gated fix needs a guard test for the languages it leaves out, and the PR says why they were left out.
- **Never fix by adding a false edge.** A case whose `observed` has an extra edge (a wrong target) is a precision bug:
  fix those before the missing-edge cases of the same issue.
- Tests at the engine's layer (detector / resolver unit tests) as well as the catalog case.

## 4. Flip the case and check the whole grid

When a case draws `expect`: set `status = "supported"` and delete `issue` and `observed`. Then:

```bash
python -m pytest -q tests/tools/test_graph_shapes.py      # the per-PR gate: every language's grid
python tests/tools/graph_shapes.py <lang>                 # each language the code path touches
```

A shared resolver or shield change can move other languages' cases. Every case that moved must be explained in the PR,
and a `supported` case that broke is a regression, not a catalog edit. Then run the accuracy gates for each language
touched (`call_graph_accuracy.py` / `import_graph_accuracy.py --ci`, the net-change rule in `callgraph-miss-sweep`
step 7).

## 5. Grow the catalog from the same mechanism

Before closing a line, take the most frequent untested shapes of the languages you touched that **this fix's
mechanism** covers: each language's coverage page lists its most-written untested shapes, and the miner's `--uncovered`
gives examples. Add a case for each (our own code, a few lines, `shape` = the miner's key for the case's own files):

- it passes with your fix: `supported`;
- it does not: `gap`, `issue` = this issue's number, and a new checklist line on this issue.

The issue body's "Untested shapes" table lists candidates. Two or three cases per PR is enough. The point is that each
fix leaves the mechanism tested in the forms real code uses most.

## 6. Ship

- PR title: `graph shapes: <mechanism> in <languages> (Part of #N)`; `Fixes #N` only on the PR that ticks the last line.
- Body: the cases flipped, the cases added, every other case that moved and why, and the accuracy-gate numbers before
  and after.
- Tick the line on the issue when the PR merges. If the fix also clears a shape on #10128's ledger list, tick it there.

## Catalog case and miner traps

**Writing a case** (run `tests/tools/test_graph_shapes.py` after editing; the grid script does not check all of these):

- Before working an unticked checklist line, read the named cases' `status` in the catalog: a line can be unticked while
  its cases are already `supported` (#12546).
- `shape` must be a key the miner reports for that case's own files; an identifier passed as an argument adds
  `+name-argument`, so use literals when the shape does not name it (#10499, #10559, #10833).
- A new catalog needs a string, comment and name decoy for each edge kind (#10870).
- A `catalog.toml` `expect` (and `observed`) entry is a string, `"a.ext -> b.ext"`: a `[from, to]` pair fails the case
  (#12269).
- The case must give the engine something to draw: a REXX call sits inside a labelled routine (a main-level decoy
  passes vacuously, #10750); a Batch label needs a caller to count as a unit (#10827); a Haskell caller needs a
  signature with an arrow or `IO` (#10579); a C-family `.h` needs a `.c` file too, or no include edge is drawn (#10857).
  A JavaScript function on the same line as its object's `{` is detected only for a literal bound to a name or
  property (`const api = {`, `exports.math = {`), `export default {`, and literals nested in them. In a call argument or
  returned literal it is not, so a "draws nothing" case passes vacuously: add a positive control (#12250, #12263).
- SQL call labels drop the schema (`CALL S1.P2` is labelled `b.sql:P2`) (#10790).
- On a loaded box, narrow `test_shapes` (one test per 20 cases) with `-k "not test_shapes or <lang>-"`: the all-language
  run can pass 20 minutes (#10839).

**Adding or changing an extractor** (`tests/tools/graph_shape_miner.py`):

- Check the language's `tags.scm` has `reference.call` before adding it to `TAGS_QUERIES` (#10344).
- A new miner language needs `CALL_FIXTURES` and `HEAD_FIXTURES` entries in `test_graph_shapes.py`, even with no
  `tags.scm`; a grammar-read language with no file in the pinned corpora also needs an `UNPINNED` entry, or `--write`
  raises (#10530, #10544, #10827).
- `_CALLED_WORDS` is shared across languages (a colliding load keyword needs a `token_check` exemption), and
  `token_check` treats `@` as a decorator head and pairs a head word only through `_call_of`: add a new language in
  both places, or rows show UNSEEN (#10544, #10600).
- Elixir's `tags.scm` `@ignore` patterns do not apply to a raw query run: name special forms and definers in
  `_skip_reason` (#10586).
- Do not mine COBOL with the tree-sitter `cobol` grammar: `EXEC SQL INCLUDE` becomes an ERROR and later statements are
  lost (#10720).
- Grammars: Fortran reads fixed-form comments and column-6 continuations as code (rewrite first, keeping byte offsets,
  #10544); PowerShell loses following lines on a bare forward-slash path (#10490); Tcl parses braced data and `switch`
  patterns as commands and swallows the command after `;` (#10537); Erlang keeps `-ifdef` / `-endif` as siblings of the
  forms between them (#10589); `scss` turns `@use "x" with (...)` into an ERROR (blank the block, same length, #10808).

- A fixture under a directory named `freetype/` or `vendor/` is vendored and never scanned: the edge never appears
  (#11793, #12015).
- `graph_shapes.py <lang>` does not check a catalog case's `shape`; run `test_graph_shapes.py` after adding one, with
  `-k "every_entry_shape or CALL-JS or CALL-TS or IMP-JS or IMP-TS"` rather than `-k "JS or TS"` (#11889, #11917).
  Keep `every_entry_shape` in any `-k` filter: without it the test that checks each `shape` is skipped, and CI is the
  first to run it (#12338, #12343, #12371, #12428, #12549). Alone it takes 3 s.
- A receiver-typing fixture puts the namesake distractor in a file sorting before the right one (`motor.rs` before
  `pump.rs`), or a wrong name-only link passes (#11940).
- A Zig call through an import const links only when the const is named like its file (CALL-ZIG-048): name fixtures so
  (#12025).
- A resolved import never reaches `edge_data` if the statistical auditor excluded the target: check `excluded_artifacts`
  before debugging the resolver (#11978).
- A dotted import can name a repo file under a device's install path (`lib.logging`): check every part before calling a
  module outside (#11853).
- A call-pair count can move with no edge added (a self-recursion reading turns external once the receiver is known
  outside): diff `fcall_rate_data` / `fcall_external` / `fcall_data` from two `--db-only` scans (#11866).
- `call_graph_accuracy.py` has no `--lang` option (#11886).
- A call-resolution change that strips a qualifier needs the same rule in the callee reader of
  `tests/tools/call_graph_accuracy.py`, or `engine_ship_check.py` fails `call-names` (#12659).
- A new call form or shape in the engine needs the same in that audit's tree-sitter reference (`_callee` /
  `_is_call_node`), or real calls score as false positives (#12765). For Haskell, a `do` statement's `bind` is also a
  function node type there (#12761).
- The selfscan venv's parser pack is older than the CI pin and reports false Zig / Fortran / Tcl / Rust-import failures
  and doom-rosetta callgraph drift: `pip install --target <scratch>/pack -r ci/requirements/treesitter.txt` and put it
  first on `PYTHONPATH` (#11886, #12086).
- `pr_gates.py` overwrites `PYTHONPATH`, so that `--target` pack has no effect there: use a scratch venv whose `.pth`
  puts the pinned pack first (#12015).

- `fcall_data` stores only the callee name and step: to read a call site, grep the callee within the caller's
  `start_line` .. `start_line + loc` (#11331).
- Run a scratch control before cataloging a `decoy = "name"`: a Python false edge on a stdlib method name drew with no
  repo import in the file (#11336).
- `graph_shapes` counts an ambiguous edge as drawn, and the Rust `receiver` resolver step still draws one: closing a
  wrong-edge gap needs `none`, not a demotion (#12836).
- Objective-C: a detector-side qualifier mark does nothing until the resolver's objc branch (which sets
  `qualifier=None`) handles it. `tests/tools/explain_call.py` shows the `<var>` call going external (#11341).
- A Swift `_calls_out_rewrite` header blank must also cover a signature continued over lines (`) -> T {`) and a loop
  label (`Outer: for x in y {`): diff the golden `calls_out_to` added and removed callees before a bless (#11530).
- A Rust `use` capture that admits a bare `#` draws an edge from `quote!` interpolation (`use #path::Item;`); it shows
  as `imports_unknown` golden drift in `bevy_ecs_macros.rs` (#11832).
- A file-scope macro invocation with no semicolon and one identifier argument is not a `call_expression` to the miner:
  give the fixture a second argument or a literal (#11930).
- `call_graph_resolution.py javascript|typescript` needs `typescript@6.0.2`: `npm --prefix <scratch> install` it and set
  `NODE_PATH` (#12080).
- A TypeScript `class_body_spans` entry starts at the class name, not at `class`: prefix `class ` before passing the
  slice to `file_field_types`. The resolver's typed step drops a TypeScript class the caller does not import; a type
  reached through another file's field needs `typed_scope` set (#12297).
- A Swift receiver typed only for its class name (`Engine.make()`) must not go into the instance-typed receiver map,
  which refuses static methods: substitute the qualifier instead (#12506).

## Filing

- A new gap goes onto the open issue for its mechanism, as one checklist line, and its catalog case gets that issue
  number. If no issue fits, file one in milestone "Compiler call-graph comparison" with labels `bug`, `core-engine`,
  `call-graph`, `scope:infra`, and the case ids as its checklist.
- #10127 is for the tooling (miner, catalog coverage, the mining report), not for engine gaps.
