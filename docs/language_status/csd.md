---
description: "csd (CICS CSD/RDO) keyword-rosetta control folder: what it plants, what it reads, the ledger entries (#10245)"
---
# CSD (CICS CSD/RDO): keyword-rosetta control folder

Written 2026-12-07 with the control folder (#10245, keyword-rosetta#139, keyword-rosetta PR #190).
Source of the rules: `LANGUAGE_DEFINITIONS["csd"]` in
`gitgalaxy/standards/language_standards/languages/csd.py`.

## Control folder

`data/csd/` in keyword-rosetta follows the `data/bms/` template: `main.csd`, `a.csd`, `b.csd`,
`c.csd` and `expected_signals.json`. The dependency chain `main -> a -> b -> c` runs through the
`PROGRAM(...)` attribute of a `DEFINE TRANSACTION` (CSD has no COPY or import statement), and the
12 probes are 8-character transaction ids. Names resolve case-insensitively.

| Measured | Result |
|---|---|
| `verify_language.py csd` vs engine `6fd7521e33` | PASS, 100 assertions across 4 files |
| `decoy_check.py csd` | 5 (the prose decoy fires args, func_start, api, import and system_config_mutation when its marker is removed) |
| `rosetta_audit.py` (corpus = the PR branch, engine = main) | 58 languages checked, 0 regressions, 0 pre-existing, 0 broken |

## What the folder asserts

- `func_start`, `args`, `api` and `import` read the DEFINE TRANSACTION record; `class_start` is 0 by
  design (a planted `DEFINE PROGRAM` would add an `args` hit beyond the function count).
- `branch`, `io`, `high_risk_execution`, `globals`, `test`, `safety`, `safety_bypasses`, `telemetry`,
  `state_mutation`, `cleanup` and `doc` are `None` rules: a resource definition has no control flow,
  I/O or error channel. The ledger entry `csd-declarative-resource-morphology` reviews the absences.
- `csd` declares `invocation_model: positional`, so `unreferenced_by_name` is not computed and
  `api_orphan_credit` is 0 (same family as jcl and bms).

## Ledger entries (keyword-rosetta `deviation_ledger.json`)

- `csd-args-rule-has-no-capture-group-header-split`: the `args` rule had no capture group, so a
  record split into 2 tokens (`avg_func_args` 2.0 against a corpus median of 1.0). Resolved by
  gitgalaxy#10327 (`avg_func_args` now 1.0). Sibling shape: `sql-procedure-header-unwrapped-args-split`.
- `planted-comment-tags-exceed-zero-median` and `encapsulation_ratio`: csd joins them on the same
  terms as bms (`dead_code` 1 from the commented-out `DEFINE TRANSACTION(FLDDEAD)` plant).
