<!-- Rendered by `python tests/tools/keyword_depth.py ledger render`. Do not edit by hand. -->

# Keyword depth: `short_circuit`

Child issue #12211 (epic #12170). Contract status `declared`; doc `docs/short_circuit_rule_contract.md`.

> A boolean operator whose right operand is evaluated only when the left does not already decide the result: `&&`/`||`, `and`/`or`, `and then`/`or else`, and the shell's `&&`/`||` chaining

Group taxonomy: not yet fixed (V1).

## Rounds

| date | kind | writer | score | rules before | PR |
|---|---|---|---|---|---|
| 2026-12-29 | hidden | claude-opus | 107/108 (99%) | 102/108 (94%) | 12484 |
| 2026-12-29 | hidden | gemini-4-neon-high | 12/12 (100%) | 12/12 (100%) | 12484 |

## Cells

`hidden look` is the cell's own first look: forms found, and lookalikes wrongly counted. `family` means only the family's total was kept.

| language | wave | level | hidden look | false hits | first set | hidden set | plants | lookalikes | open xfail |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|
| acs | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ada | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| apex | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| c | 1 | V4~ | 9/9 | 0/3 | 14 | 12 | 19 | 7 | 0 |
| cpp | 1 | V4~ | 10/10 | 0/2 | 14 | 12 | 20 | 6 | 0 |
| crystal | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| csharp | 1 | V4~ | 10/10 | 0/4 | 14 | 14 | 20 | 8 | 0 |
| dart | 3 | V4~ | 2/2 | 0/4 | 9 | 6 | 7 | 8 | 0 |
| dockerfile | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| elixir | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| embedded_python | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| erlang | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| fortran | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| fsharp | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| go | 1 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| groovy | 3 | V4~ | 2/2 | 0/4 | 9 | 6 | 7 | 8 | 0 |
| haskell | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| hcl | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| java | 1 | V4~ | 10/10 | 0/3 | 14 | 13 | 20 | 7 | 0 |
| javascript | 1 | V4~ | 8/8 | 0/3 | 14 | 11 | 18 | 7 | 0 |
| julia | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| kotlin | 1 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| livecode | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| lua | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| makefile | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| matlab | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| nim | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| objective-c | 3 | V4~ | 2/2 | 0/4 | 9 | 6 | 7 | 8 | 0 |
| ocaml | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| perl | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| php | 1 | V4~ | 10/10 | 0/3 | 14 | 13 | 20 | 7 | 0 |
| powershell | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| python | 1 | V4~ | 8/8 | 0/3 | 14 | 11 | 18 | 7 | 0 |
| r | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| ruby | 1 | V4~ | 7/7 | 0/3 | 14 | 10 | 17 | 7 | 0 |
| rust | 1 | V4~ | 8/9 | 0/4 | 14 | 13 | 19 | 8 | 1 |
| scala | 3 | V4~ | 2/2 | 0/4 | 9 | 6 | 7 | 8 | 0 |
| scheme | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| shell | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| solidity | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| swift | 1 | V4~ | 9/9 | 0/4 | 14 | 13 | 19 | 8 | 0 |
| tcl | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| typescript | 3 | V4~ | 2/2 | 0/4 | 11 | 6 | 9 | 8 | 0 |
| yaml | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |
| zig | 3 | V4~ | 2/2 | 0/4 | 9 | 6 | 7 | 8 | 0 |
| zscript | 3 | V0 | - | - | 0 | 0 | 0 | 0 | 0 |

408 more cases, counted above and not listed: `tests/extraction/keyword_depth/batch/short_circuit.json`.
