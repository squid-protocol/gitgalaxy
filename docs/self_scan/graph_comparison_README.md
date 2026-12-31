---
description: "The call graph and the import graph are compared against tree-sitter the way structural"
---
# Graph comparison: calls and imports, reconciled like the tri-comparison

The call graph and the import graph are compared against tree-sitter the way structural
extraction is compared against tree-sitter and ctags ([`tri_comparison_README.md`](tri_comparison_README.md)):
a disagreement is a **discrepancy**, not a GitGalaxy error, until someone reads the source and
records a verdict (#3641). Decided 2026-09-25 by Joe:

- **Same process, separate file.** Shapes live in `docs/self_scan/graph_comparison_ledger.json`,
  written and read through `tests/tools/tri_comparison_ledger.py`: the same schema, lifecycle and
  `credit_tools` geometry, and the same investigation guide
  ([`how_to_investigate_a_discrepancy.md`](how_to_investigate_a_discrepancy.md)). The structural
  ledger and its chart are untouched.
- **A shape** is `language / call / cause / agree[claiming reader]_vs[other reader]`. The cause is
  the syntactic label `call_graph_accuracy.py --buckets` assigns (`inner-named-function_definition`,
  `not-a-call-in-ts:tuple_struct_pattern<match_pattern`, `call_expression/template_function+generic`,
  ...), so one verdict covers every occurrence of one systematic cause.
- **Two numbers per language.** *Raw* agreement keeps the `--ci` regression gate. *Validated*
  precision and recall apply the verdicts, and are the only numbers to quote.

## The coverage chart

![Graph accuracy coverage](https://raw.githubusercontent.com/squid-protocol/gitgalaxy/generated/docs/self_scan/graph_coverage_chart.svg)

`tests/tools/graph_coverage_chart.py` (#3796) draws the chart above. It has one row per
measured language and three panels:
- **imports**;
- **callee names** (Level 1);
- **call resolution** (Level 2, against a compiler or analyser reference, see
  [`../graph_accuracy.md`](../graph_accuracy.md)).

**Unmeasured languages are named, not dropped.** The denominator is every language in the
engine's registry, bar pure data and prose formats. So the chart reports how much is measured,
as well as how well.

What a cell shows:
- **Imports and callee names:** the validated numbers above.
- **`*` on precision or recall:** that side still has a shape with no verdict.
- **Color is the score** (`tests/tools/chart_scale.py`); the label beside a bar says precision or recall. Faded bars: n below 100, too few to quote. n counts what recall is out of (import statements, calls or reference edges), with the repo and file counts, the function count, or the reference tool under it.
- **Call resolution:** "vs <tool> <version>", since it has no per-shape ledger yet.

It is a pure function of the committed baselines and this ledger, so it needs no scan.
`graph-comparison-history.yml` regenerates it after each ledger refresh. It also appends
`graph_coverage_history.csv` when a number or an n moved.

```sh
python tests/tools/graph_coverage_chart.py            # the same data as a markdown table
python tests/tools/graph_coverage_chart.py --write    # regenerate the SVG
python tests/tools/graph_coverage_chart.py --check    # is the committed SVG current?
```

## How a verdict moves the validated numbers

| shape | verdict | effect |
|---|---|---|
| `agree[gitgalaxy]` (GitGalaxy-only call) | `credit_tools: ["gitgalaxy"]` | GitGalaxy was right: the FP becomes a TP |
| | validated, no credit | GitGalaxy was wrong: stays an FP |
| `agree[tree_sitter]` (tree-sitter-only call) | `credit_tools: ["tree_sitter"]` | GitGalaxy missed it: stays an FN |
| | validated, no credit | tree-sitter was wrong: leaves the FN count |

With two readers there is no consensus (the tri-comparison's third reader), so an **unvalidated**
shape counts exactly as it does raw. The validated numbers only ever move on a recorded verdict,
and a language with any open shape carries a `*`: its number is not a claim. When a third reader
(a SCIP indexer, #3641 step 3) is added, the ctags model applies.

## The contract the comparison scores against

`docs/calls_out_rule_contract.md`. Two rulings shape the comparison itself:

- **C8**: a call inside an anonymous function belongs to the enclosing named unit, and a call
  inside a nested named function belongs to that unit only. The harness follows it: an anonymous
  function never becomes an owner of calls (before 2026-09-25 it silently dropped them, which
  read as 213 JavaScript and 505 TypeScript GitGalaxy "false positives").
- **C3**: constructors, conversions and macros are calls; a pattern (`Ok(t) =>`) is not. The
  harness counts go `type_conversion_expression` and names a generic call by its function, not its
  type argument (`collect::<Vec<_>>()` is `collect`).

Verdicts on setter assignments, shell wrapper prefixes, parenthesized callees, Scheme nested applications and
Scheme templates follow that contract's "Rulings on call forms" (#3799).

A mechanical harness bug is fixed in code; a judgment about which reader is right is a ledger
verdict, never a hard-coded exclusion.

## Running it

```sh
python tests/tools/call_graph_accuracy.py --buckets 3   # raw + validated, causes with examples
python tests/tools/call_graph_accuracy.py --ledger      # merge this run's shapes into the ledger
python tests/tools/call_graph_accuracy.py --ci          # raw regression gate
```

**Who writes what.** A PR adds verdicts. The count churn -- `last_seen_count`,
`last_seen_examples` (5 per shape, `LEDGER_EXAMPLES`), `still_reproduces` and new `unvalidated`
shapes -- is published to the `generated` branch after merge by `.github/workflows/graph-comparison-history.yml` (#4847; the ledger on `main` stays the verdict source and the seed), the twin
of `tri-comparison-history.yml`, which never touches a verdict or the raw baseline.

**Shape families.** Beside `entries` the ledger carries a top-level `families` block,
`{call | import: {language: {"fp:<family>" | "fn:<family>": count}}}`: each language's causes rolled
up into the families the bucketer reports (`--buckets`, "62% of javascript FPs are ..."). It is a count
with no verdict, so it never moves the validated numbers and nothing is validated there. `--ledger`
writes it (replacing only the languages that run measured; the other symbol type keeps its own), and a
test pins it to the `families` in the committed baselines (`call_graph_accuracy_baseline.json`,
`import_graph_accuracy_baseline.json`), which the `--ci` family gate ratchets.

Level 2 (call resolution) has a third key, `families.call_resolution`, with one row per reference language
and one per extra corpus (`python (import_graph)`). `call_graph_resolution.py <lang> --regenerate` writes it
with the baseline (`call_graph_resolution*_baseline.json`). After a merge that leaves the two apart,
`call_graph_resolution.py all --sync-ledger` copies the committed baselines' families, with no scan or
reference tool. A test pins the block to those baselines.

The ledger lives here, not in a sibling repo: an engine fix and the verdicts it retires land in
one PR, and the contract, issues, tool and gate it references are all in this repo. Bulk
per-occurrence evidence, if ever needed, belongs in `gitgalaxy-raw-output`.

Validate a shape by reading its recorded examples, then set `status`, `verdict`,
`investigated_by`, `investigated_at` and (only when the geometry above allows it)
`credit_tools` by hand. Never set them from a guess about whether a shape "should" hold.

## Imports

`import_graph_accuracy.py --buckets N` / `--ledger` put the import graph in the same ledger
(symbol type `import`; both tools share `tests/tools/graph_ledger.py`, and each refreshes only its
own symbol type's shapes). Precision counts engine edges, recall counts resolvable import
statements. Import causes name the LAYER that disagrees:

| cause | layer | meaning |
|---|---|---|
| `fn:capture-missed` / `fn:capture-none-in-file` | capture | no engine token names the target's file or declaration (none at all in the file). `capture-missed` is also the fallback for a captured token that spells something else, such as an R package name: read `raw_imports` |
| `fn:token-unresolved` | resolution | a token names the target file, but no edge |
| `fn:declaration-unresolved` | resolution | a dotted token names a declaration in the target's package |
| `fn:truth-names-several-files` | truth side | the parser's answer is several files (wildcard, package, duplicate) |
| `fn:several-files-path-picks-one` | resolution | Ada only, instead of the row above: one unit declared in several directories, and the importer's own directory or its build-variant name picks one |
| `fn:several-files-no-path-pick` | build config | Ada only: the importer's path picks none (a shared tree; the project file decides, so C8 owes no single edge) |
| `fp:same-name-other-path` | resolution | the engine linked a same-named file at another path |
| `fp:truth-sees-no-import-in-file` | capture / truth | the parser resolves no import in this file at all |
| `fp:target-is-test-file` / `fp:target-not-imported` | resolution | the target is not among the importer's real imports |

The truth side follows `docs/import_rule_contract.md`: a whole-package wildcard expects its
package object's edge or none (C7), and a build-variant copy is the importer's own variant (C8).
R and HCL are the one exception to C7: a package or module is its folder, so every file in it is a correct
target, and an engine that draws no edge there has missed it.
Two scala truth-side bugs fixed with C7 held most of scala's old 51.6% recall: every top-level
`import_declaration` was indexed as a declaration of its first name, and member imports cut back
into the enclosing package -- together 410 "missed" imports that were never GitGalaxy's.
