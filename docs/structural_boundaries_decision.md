---
description: "Evidence brief for the owner: keep, compute or retire the structural_boundaries family (#11122), with the token mix the rule counts on the pinned crucible."
---
# `structural_boundaries`: keep, compute or retire? (#11122)

Status: **waiting for an owner ruling.** The contract (`signal_contracts.py`, `docs/domain_sensor_contracts.md`) is
`declared` and the family has no parser oracle and no cell on the validity chart. `class_start` (#11281) and `func_start`
(#11284) have both; this is the last family of #11122 without one. The family's display name is wrong too (the
column `struct_linear`, #8009).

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
3. **One consumer**: `control_flow_ratio`'s denominator (#2770), plus the function archetype features (about 0.47 of
   function pull, 0.56 of file pull, #11122).

## Options

| | what changes | oracle | cost |
|---|---|---|---|
| A. Keep as a keyword family | contract narrowed to one construct (for example the unconditional `return`/`break`/`continue` transfer) | one tree-sitter node kind per language: `return_statement` etc. | rules rewritten per language, golden re-bless, archetype retrain (the feature changes meaning) |
| B. Compute from leaves | `structural_boundaries = func_start + class_start + return + import` (composite, `docs/family_levels.md` rule 2) | inherited from the leaves | needs a `return` leaf and an `import` leaf first; the engine stops scanning this regex; golden re-bless, retrain |
| C. Retire | drop the signal; point `control_flow_ratio` at `branch + short_circuit` over `func_start` | none | schema change (`SIGNAL_SCHEMA`), golden re-bless with the drift attributed, retrain; rename issue #8009 closes as moot |

Recommendation: **B**. A is the narrowest edit but leaves a one-token family that duplicates a future `return` leaf; C
loses the straight-line vocabulary the archetypes lean on. B follows the level rule already decided on 2026-11-21 and
every part gets an oracle by inheritance. Do #8009's rename together with B, since the composite gets a new name.

Whichever is ruled, the next PR is: the oracle (or the retirement), the cell on the chart, and the contract moved from
`declared` to `stated` (or removed).

## Sibling gaps carried from #11122
`class_start` and `func_start` now have a cell for every top-volume language
(`tests/tools/test_family_declaration_coverage_11125.py` pins it); both contracts are `stated`. This decision is the one
open item of #11122.

Measured on the pinned crucible (`tests/family_validity_baseline.json`, 2026-12-19):
- `class_start` C is 0.978 precision (the `struct X` type-use miscount is fixed); C# is 0.909 and Kotlin 0.883.
- `func_start` over-counts in TypeScript (0.743), C# (0.728) and Kotlin (0.764), tied to the unsettled reading of a
  bodiless signature. JavaScript (0.877) and Rust (0.896) read `ok`.
