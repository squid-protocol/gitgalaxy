---
description: "> **One hit is the syntax that opens an executable block of logic under its own"
---
# The `func_start` rule contract (#2856)

> **One hit is the syntax that opens an executable block of logic under its own
> name — a function, method, procedure or subroutine declaration anchored to
> its naming syntax, or, where the language has no named-callable form, the
> instruction that begins an executable step.**

Stated 2026-09-07 by the #2856 audit (roadmap Phase 3, epic #2812), paired with
`docs/class_start_rule_contract.md`. Precedents: `docs/api_rule_contract.md`
(#2730), `docs/state_mutation_rule_contract.md` (#2765),
`docs/branch_rule_contract.md` (#2822), `docs/io_rule_contract.md` (#2841),
`docs/test_rule_contract.md` (#2852). The machine-readable row is
`gitgalaxy/standards/signal_contracts.py`; the cross-language pins are
`tests/extraction/languages/test_structure_contract_2856.py`.

`func_start` is a **declaration**-kind, structure-phase signal. Its consumers:
the `functions_found` structure count is its tally (n/a when the rule is
absent, #2792/#2795); `signal_processor` reads it as the `entities` term
(`func_start + class_start`) and the density metrics; `detector.py` uses it as
the slicer's function-boundary anchor. Before this contract it carried 2 of the
report's open-defect cells (dockerfile, html); after it, **zero** — both were
collective-ledger cross-product mis-marks, not rule defects, and the rules were
not changed.

## Why no rule changed

Under the sentence above the 43 existing rules already conform: they anchor
`def`/`function`/`func`/`sub`/`proc`/`procedure`/method signatures, and — for
the languages with no named-callable form — the instruction that begins an
executable step (dockerfile `RUN`/`CMD`/`ENTRYPOINT`/`HEALTHCHECK`, a makefile
recipe target, a yaml `run:`/`script:` step). The two red cells were caused by
collective ledger entries claiming the cell through a signal×language
cross-product, the exact A.4 mis-mark `batch4` was corrected for twice before.

## Corollaries

**C1 · A reference is not a declaration.** Calling a function, or naming it in
a comment or a string, is not a `func_start`; only the site that *opens* the
block counts. dockerfile's `func_start` excludes a bare instruction word inside
a comment or an `ARG` value.

**C2 · The named-callable form, or the block instruction where there is none.**
Most languages open a block by naming a callable. A language whose imperative
unit is an unnamed instruction (a Dockerfile layer, a make recipe, a CI step)
counts that instruction — it is the language's executable-block-start form.
This is why dockerfile reads `func_start` 17 against a corpus median of 13: a
Dockerfile is a sequence of build instructions (`RUN`/`CMD`/`ENTRYPOINT`/
`HEALTHCHECK` across its stages), not a twelve-probe function file. The count
is morphology, not a defect (ledger `func-start-dockerfile-instruction-blocks`,
intended-morphology).

**C3 · Deliberate dual: one instruction, two constructs.** dockerfile
`HEALTHCHECK` opens an executable block (its `CMD …` probe runs) **and** is a
health/reliability probe — it fires both `func_start` and `safety`, the same
genuine two-construct overlap as fortran `COMMON` (globals + safety_bypasses).
It is kept, not retired: `HEALTHCHECK` is `func_start`'s by C2 and `safety`'s by
its own contract, and both readings are correct on the language. (dockerfile
`safety` already reaches its median without this dual via the planted
`USER probe`, keyword-rosetta#59, so no cell depends on the overlap.)

**C4 · Stated absence.** A language with no executable-block morphology records
`func_start: None` — markdown (lit-plane markup, ledger
`markdown-lit-plane-morphology`); the scan confirms 0 and the count is n/a, not
red.

**C5 · Markup declares no functions.** html's `func_start` anchors the
`<script>`/`<style>` opening tags — markup has no function declaration, and the
tags are the corpus's planted analogue (9 of 13, ledger
`html-func-start-counts-script-elements`, intended-morphology). The report read
this cell red only because `batch5-tier2-morphology-shapes` names `func_start`
in its signal union for *css* and html in its language list for an unrelated
`doc+ownership` dual — the cross-product falsely crossed them. `func_start`
leaves that entry's union (css's `@media`/`@supports` func_start is in band at
14 vs 13, needs no entry), and the cell falls through to its true
intended-morphology cause.

## The audit (corpus values, no rule change)

`rule_probe.py func_start all` reads identically before and after (no regex
edited). crucible = hits across the control corpus; rosetta = hits across the 4
keyword-rosetta shell files (median plant 13). Every value below is unchanged by
this contract; the "verdict" column records how each out-of-band cell is now
categorized.

| language | rosetta | verdict |
|---|---|---|
| dockerfile | 17 | **intended-morphology** — instruction-blocks (C2); `func-start-dockerfile-instruction-blocks`. Was `extraction` via batch4's cross-product. |
| html | 9 | **intended-morphology** — script/style tags (C5); `html-func-start-counts-script-elements`. Was `extraction` via batch5's cross-product. |
| haskell | 15 | in band (+15%) — foreign-import/where forms; no entry needed |
| makefile | 14 | in band — recipe targets (C2); its batch4 dual is `cleanup`+`api`, not func_start |
| css | 14 | in band — `@media`/`@supports` at-rule blocks (C2) |
| markdown | n/a | stated absence (C4) |
| batch | n/a | **conforms since #3338** — a `:label` that the same file reaches with `call :label` (a subroutine), not every label; not in keyword-rosetta, so no rosetta cell. See "Update: batch" below. |
| the other 39 | 13 | conform — named-callable declarations |

## Ledger dispositions this contract settles

- `batch4-dual-keyword-overlaps` — loses `func_start` from its signal union;
  dockerfile leaves `languages_seen` (its only remaining duals, `HEALTHCHECK`
  and `FROM`, are now recorded here and in the class_start contract as
  deliberate). makefile stays for `cleanup`+`api`.
- `batch5-tier2-morphology-shapes` — loses `func_start` from its signal union
  (css's at-rule func_start is in band; the html mark was the cross-product).
- `func-start-dockerfile-instruction-blocks` — **new**, intended-morphology, the
  C2 morphology for dockerfile's 17.
- `html-func-start-counts-script-elements` — unchanged; now the sole explainer
  of html's cell.

## Update: batch (#3338) — 2026-09-23

`batch` had **no** `func_start` rule, and it was also missing from the table above.
That was an unaudited gap, not a stated absence: the engine extracted zero units from
every batch script. Now it has a rule.

**The scope question.** A batch `:label` is both a `goto` target and a
`call :label` subroutine, and the syntax doesn't distinguish the two. Measured on
language-crucible v1.4.0 (`data/batch/`, 5 scripts, 7 labels):

| label | file | reached by | what it is |
|---|---|---|---|
| `:CheckOpts` | build.bat, buildrelease.bat | `goto CheckOpts` (self-loop) | option-parsing loop head |
| `:Help` | build.bat, buildrelease.bat | `goto Help` | goto-reached usage block |
| `:builddoc` | buildrelease.bat | nothing (fall-through) | section marker |
| `:skipdoc` | buildrelease.bat | `goto skipdoc` | skip target |
| `:build` | buildrelease.bat | `call :build x86` / `x64` / `ARM64` | **subroutine**, ends `exit /B 0` |

Only 1 of the 7 opens a block under its own name in the contract's sense. The
other 6 are jump targets, like a C `label:`, which no language's `func_start`
counts. Counting every label would also make each goto-only label read as an
`unreferenced_by_name` orphan, because `calls_out` sees only `call` and never a
`goto`. So **`func_start` counts a label only when the same file reaches it with
`call :label`**, which is CMD's one invoke-by-name form.

**Mechanism.** The regex `^[ \t]*:([A-Za-z_][\w.-]{0,63})` matches every label
(`::` comments never match, because `:` is not in the name class), and the
registry-declared `batch_call_target` scope filter (detector.py) keeps only the
called ones. The count and the unit list honour the filter alike (the #3197
wiring). Units are sliced by Mode A: greedy to the next *called* label, then cut
back to the last line-start `exit /b` (the shared terminator vocabulary). As a
result, a subroutine's internal loop labels stay inside it, and a goto-reached
block after its `exit /b` isn't swallowed. On buildrelease.bat, `build` spans
lines 113–223 and `:Help` (225–261) is left out. The call-site match is
case-insensitive, and so are labels. batch also declares
`identifier_case: "insensitive"` and `identifier_extra_chars: "-."` (#3198).

**Known limits.** A subroutine that ends with `goto :eof` instead of `exit /b`
runs to the next called label or EOF, because `goto :eof` is not in the shared
terminator vocabulary. A label reached only from another script
(`call other.bat :label` trampolines) is not a unit.

## Update: makefile — 2026-12-29

A make rule is counted once, under its first target, whether the name is literal (`clean:`) or built from variables
(`$(BUILD)/%.o: %.c`). Not counted, because none of them defines a recipe:

- a declaration target (`.PHONY:`, `.SUFFIXES:`, BSD's `.PATH:`);
- a target-specific variable (`x.o: CFLAGS += -Os`);
- a `define` template's placeholder (`$(1): $(2)`).

The tree-sitter reader in `tree_sitter_accuracy_audit.py` follows the same definition. Before, it dropped every
variable-named rule and counted `.PHONY`, so the published 42.9% recall (12 of 28) compared two wrong counts. Against the
corrected 68 rules the old engine found 11; it now finds 68, and Universal Ctags finds the same 68.
