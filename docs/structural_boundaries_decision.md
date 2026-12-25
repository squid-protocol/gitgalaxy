---
description: "Evidence brief for the owner: keep, compute or retire the structural_boundaries family (#11122), with the token mix the rule counts on the pinned crucible."
---
# `structural_boundaries`: keep, compute or retire? (#11122)

Status: **ruled, C (retire)**, by the owner ruling of 2026-12-21 (#11125). Removal is in progress: the per-function
`control_flow_ratio` no longer reads the signal; the family itself is still scanned and in `SIGNAL_SCHEMA`
("Remaining removal" below). The evidence that led to the ruling is kept as it was written.

## What the rule counts (measured)

Each language's `structural_boundaries` regex (`gitgalaxy/standards/language_standards/languages/<lang>.py`, section
"3. structural_boundaries") run over the pinned language-crucible `data/<lang>` source, raw text (no Prism shielding, so
strings and comments are included; the shares are indicative, not a scored cell). Per 1,000 lines, and the top tokens:

| language | per kloc | top tokens (count) |
|---|---|---|
| c | 98 | `return` 3193, `void` 1223, `struct` 620, `break` 308 |
| cpp | 86 | `return` 1722, `auto` 584, `void` 568, `using` 82 |
| csharp | 121 | `return` 1855, `var` 1133, `using` 355, `class` 126 |
| go | 104 | `return` 1374, `go` 337, `type` 257, `range` 169 |
| java | 244 | `import` 448, `return` 313, `new` 310, `class` 208 |
| javascript | 84 | `return` 1309, `let` 462, `import` 302, `export` 271 |
| kotlin | 211 | `import` 329, `class` 298, `fun` 276, `package` 50 |
| php | 161 | `return` 3583, `function` 2094, `as` 685, `new` 627 |
| python | 185 | `def` 3906, `return` 3244, `type` 2846, `from` 2163 |
| rust | 217 | `let` 3268, `mut` 2574, `use` 932, `type` 518 |
| typescript | 247 | `return` 11445, `type` 8921, `=>` 4452, `export` 3583 |

What it shows:

1. **No one parser-recognisable thing.** The tokens are a mix of control transfer (`return`, `break`), declaration
   openers (`def`, `class`, `fun`, `function`, `struct`), imports (`import`, `use`, `from`), binding forms (`let`, `var`,
   `mut`, `auto`) and type words (`void`, `type`). Rates differ 3x across languages for reasons of spelling, not structure.
2. **Overlap with leaves that now have oracles.** `def`, `class`, `fun`, `function` and `struct` are what `func_start`
   and `class_start` count; `return` is a leaf candidate of its own. Python `type` and TypeScript `type` also match
   identifiers and type aliases (the contract's own caveat: `module` as an identifier rides along, #2899).
3. **One ratio consumer**: the per-function `control_flow_ratio` (the file-level one has divided by coding lines since
   #2770), plus the archetype features (about 0.47 of function pull, 0.56 of file pull, #11122).

## Options

| | what changes | oracle | cost |
|---|---|---|---|
| A. Keep as a keyword family | contract narrowed to one construct (for example the unconditional `return`/`break`/`continue` transfer) | one tree-sitter node kind per language: `return_statement` etc. | rules rewritten per language, golden re-bless, archetype retrain (the feature changes meaning) |
| B. Compute from leaves | `structural_boundaries = func_start + class_start + return + import` (composite, `docs/family_levels.md` rule 2) | inherited from the leaves | needs a `return` leaf and an `import` leaf first; the engine stops scanning this regex; golden re-bless, retrain |
| C. Retire | drop the signal; point `control_flow_ratio` at `branch + short_circuit` over `func_start` | none | schema change (`SIGNAL_SCHEMA`), golden re-bless with the drift attributed, retrain; rename issue #8009 closes as moot |

The brief recommended B (compute from leaves). The owner ruled **C** on 2026-12-21.

One correction to row C: `control_flow_ratio` divides by **coding lines**, not by `func_start`, at both levels: the
file level since #2770, the function level since #11125 (decision points / non-blank lines of the comment-stripped
block). It can exceed 1 where one line holds several decisions; the logic angle clamps it to 1.

## Remaining removal
One change, because the archetype brains read the signal (`log_density_struct_linear`) and cannot keep a column the
schema no longer has:
- the `structural_boundaries` rule in every `languages/<lang>.py`, its `SIGNAL_SCHEMA` entry, column and labels;
- the detector's `linear_hits` (function magnitude and keyword density), `statistical_auditor`, `llm_recorder`;
- the contract in `signal_contracts.py`, the strict tests, `how_to_add_a_language.md`;
- a retrain of the function and file brains, with the archetypes before and after compared before merge;
- a golden re-bless with the drift attributed. #8009 (the rename) is moot.

`tests/tools/test_structural_families_validity_11122.py` records the family as not scored while it still exists;
removing it makes that entry stale and fails the test.

## Sibling gaps carried from #11122
`class_start` and `func_start` now have a cell for every top-volume language
(`tests/tools/test_family_declaration_coverage_11125.py` pins it); both contracts are `stated`. This decision was the
last open item of #11122; its ruling settles it.

Measured on the pinned crucible (`tests/family_validity_baseline.json`, refreshed from main 2026-12-21, #11125):
- `class_start`: every top-volume language reads 0.92 to 1.0 precision and 0.99 to 1.0 recall (C 0.978, Rust 0.921, the
  rest 1.0); the C# and Kotlin gaps recorded earlier are closed. Rust's surplus is declarations in macro token trees
  (rule unchanged).
- `func_start`, top-volume languages (precision / recall): Python 1.0 / 1.0, PHP 0.999 / 1.0, JavaScript 0.996 / 1.0,
  C 0.993 / 0.957, C++ 0.991 / 0.998, C# 0.976 / 0.984, Go 0.97 / 1.0, Java 0.959 / 1.0, Rust 0.896 / 1.0,
  Kotlin 0.764 / 1.0 (`over-counts`), TypeScript 0.743 / 1.0 (`over-counts`).
- Other languages with the same surplus shape, all waiting on the bodiless-signature reading (owner ruling, open in
  `docs/family_oracle_readings.md`): Dart 0.837, Haskell 0.819, Nim 0.82, Objective-C 0.901, Solidity 0.924, Elixir 0.955.
  Recall is 1.0 in each, so the surplus is signatures with no body, not missed functions.

## Ruling still needed from the owner
1. Does a bodiless signature (abstract or interface method, trait method, overload or declaration-file signature,
   extern prototype) count as a `func_start`? Counting it would raise the oracle in 10 languages; not counting it
   narrows the engine rules there. Either way the cells move, so neither is a change to make unasked.
