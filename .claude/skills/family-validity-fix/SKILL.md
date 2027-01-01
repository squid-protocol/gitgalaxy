---
name: family-validity-fix
description: Work one language's red cells in the keyword-family validity grid (epic #8863) -- re-measure each cell, decide whether the rule, the oracle or the contract is wrong, fix the smallest thing, prove it with the oracle, CPU time, keyword-rosetta and a clean-venv golden bless, and open one draft PR. Use when the user or churn says "work the <lang> red squares", "fix <lang> keyword families", picks up a `- [ ] **<lang>**` line on #8863, or a #8868-style per-language difference. NOT for adding a language (add-language), a new family (add-signal), or the oracle for a language that has none (extend tests/tools/family_oracle_ts.py first).
---

# Fix one language's red keyword-family cells

A cell is red when the weaker of recall and precision is under 0.8 on at least 10 oracle functions
(`python tests/tools/family_red_cells.py --lang <lang>`). **One language per PR.** The reference page
`docs/agents/family-validity-checklist.md` holds the rulings, the cause table, the recipes and the PR checklist; read it first.

## The loop, per cell

1. **Re-measure on current `origin/main` before touching anything.** About half of what the list says is already fixed or was never
   the engine's. Use the pinned crucible for numbers you will quote (`family_oracle_sweep.py`); a real repository
   (`/nvme-data/gitgalaxy-data/<repo>`) is for triage only.
2. **Name the cause class** (table in the checklist page): oracle too broad, oracle misses a form, the rule counts another
   construct, a named construct is missing, or the contract is silent. Say which in the PR.
3. **Read the contract** (`signal_contracts.py`, `docs/<family>_rule_contract.md`) and the rulings already made. If it answers
   the question, apply it. If it is draft, silent or contradictory: file the question on #8863 with the numbers, and **move to the
   next cell**. Never wait for the owner and never pick a reading that moves a count without a ruling.
4. **Trace before you edit.** Find the functions where family and oracle disagree and read the actual lines. Do not infer the cause
   from the numbers: Go `closures` looked like "lambdas missed" and was method declarations; C `panics` looked like `assert` and
   was `return -1`; Rust `exit` looked like missing process exits and was `span.exit()`.
   A tree-sitter parse error can stretch one function node to the end of the file, so one helper seems to hold dozens of
   sites: check `has_error` and the node's end line before blaming the reading or the engine (seen in Swift, #11243).
   When the cause is a missing keyword, read the cell's token table in `docs/family_missing_keywords.md` (mining report) for
   candidates; each is timed on keyword-rosetta and language-crucible before it is added.
5. **Fix the smallest thing.** A wrong oracle is fixed in `tests/tools/family_oracle.py` (Python) or `family_oracle_ts.py`
   (everything else), with a comment citing the contract. A wrong rule is fixed in
   `gitgalaxy/standards/language_standards/languages/<lang>.py`, with a comment citing the issue. Prefer narrowing a rule to
   an operative form over deleting it; prefer anchoring on what must be next to the match over a longer alternation.
6. **Test both directions.** Add cases to a test beside the rule: the forms that must count and the false-positive forms that
   motivated the change (`tests/test_python_cleanup_rule.py` is the shape).
7. **Re-score** the cell. It must move toward 0.8 and nothing else in that language may fall; read the whole language's rows, not
   one.

## Then, once for the PR

8. **CPU**: three alternating runs base vs branch on `<crucible>/data/<lang>`, mean `user` seconds. Not worse beyond noise.
9. **keyword-rosetta**: dry-run or `verify_language.py` for this language (checklist page). Moves mean `rosetta:rebless-owed`.
10. **Goldens**: `crucible_check.py --update --yes` in clean venvs, and **attribute the diff**: unmodified `origin/main` blesses to
    zero changed files, and the file-level differences are this language's (knock-ons are listed in the checklist page).
11. **Open a draft PR** with the checklist filled in, "Part of #8863". Heavy CI skips drafts (#5104): the owner or churn marks it
    ready; if checks stay skipped after that, push an empty commit.
12. **If main moved and the fixtures conflict**: merge `origin/main`, take main's golden directories, re-bless
    (checklist page). Never stack a second PR on a language file that has an open PR.

## Do not
- change a family to match an oracle you have not checked against the contract
- touch more than one language, or a family outside the red list, in one PR (note it as "not in this PR" instead)
- quote a number from an unpinned repository, or a cell under 10 functions
- hand-edit a golden fixture, `git stash` in the repo, or reuse a venv whose editable install points at another checkout
  (`PYTHONPATH=<worktree>` for scans; clean venvs for blessing)
- leave a surprise unreported: a family that fell, a language that moved that you did not touch, a rosetta cell that shifted

## Family-oracle traps
- `family_oracle.py` baseline cells can lag main: measure main yourself before quoting a "before" figure (#12684).
- `family_oracle.py --update-baseline` / `update_baseline` rewrites EVERY family of the language you pass: to record one
  cell, update a copy and splice that cell (`indent=1, sort_keys=True`), or pinned cells silently become unpinned
  (#11277, #11304, #11310).
- A cell at `no-instances` can hide an engine over-count: cross-check on a second real repo (#11288). When widening a
  rule, read the hits it adds in production code, not only the corpus score (#11275).
- The oracle's per-function walk starts at the function's children: a site on the function node itself (a hook value, a
  declaration) is added in `count()`; a property hook (`beforeEach: function () {}`) has its key outside the function:
  attribute it to the value (#11293).
- Check a test oracle's function index, not only totals: tree-sitter C reads `Test(suite, name) {}` as a call plus a
  block, and macro blocks without `;` swallow following calls (#11310). tree-sitter-dart `function_signature` and
  `function_body` are siblings, and an empty Ruby `def f; end` has no `body` field: `child_by_field_name("body")`
  misreads both as bodiless (#11358).
- `family_oracle_sweep.py` without `--db` strands its scan DB in `/tmp/family-sweep-*`: reuse with `--db ... --family X
  --write` (#11475).

- A cell's `n_family` counts functions with a hit, so more hits in a counted function leave the cell unchanged: measure
  raw hits too (#11802).
- `family_oracle_sweep.py --write` rewrites every cell that drifted on main, including languages and families you did not
  touch: splice in only your own and diff the baseline (#11808, #11816, #11863, #12012).
- `--write --db <earlier sweep db>` can give a different cell than a fresh scan of the same tree: take committed cells
  from a fresh scan (#11816).
- Without `--write` the sweep prints only match counts: score with `family_oracle.score` to see a family's cells before
  changing a rule (#11854).
- `tests/family_validity_baseline.json` is written with `indent=1, sort_keys=True`; another indent reflows the whole file
  (#11854).
- `OracleA` (`family_oracle_specs_a.py`: C#, Kotlin, Swift, Scala) and `BOracle` (`family_oracle_specs_b.py`: PHP, Ruby,
  Lua, shell) have their own `count()` that never calls `TreeSitterOracle.count`: a new tree-sitter family needs a hook in
  each, and C# also its family row in `OracleA.__init__`. Adding lua to `_FREEZE_LANGS` in `family_oracle_ts.py` alone
  does nothing (#12101, #12273).
- So a new per-language parser-oracle family costs a `family_oracle_specs_a.py` or `family_oracle_specs_b.py` file in the PR file cap
  (#12385).
- A new oracle language is named by its registry id in `docs/family_oracle_readings.md` and listed in
  `test_every_spec_lists_families_the_tool_can_score` (`tests/tools/test_family_oracle.py`) (#12407).
- Test parser oracles in a scratch venv installed from `ci/requirements/treesitter.txt`: an older local
  `tree-sitter-language-pack` has a different Java grammar from CI's pin, and a venv with no pack silently skips those
  tests (#12273). The sweep's scan still runs `gitgalaxy` by name, so keep the selfscan `bin` on PATH too, or it fails
  with `FileNotFoundError: 'gitgalaxy'` (#12312).
- A new `Family` entry in a `family_oracle_*.py` spec breaks the family-list pin in that language's
  `tests/tools/test_family_oracle*.py`: update the pin in the same PR (#12312).
- A reading written up in `docs/family_oracle_readings.md` is not a committed cell: check
  `tests/family_validity_baseline.json` before counting a cell as measured (#12547).
- A dialect that shares an extension (`embedded_python` with `.py`) needs a `language` attribute on its family oracle,
  or the sweep scores the parent language's files too (#12564).
- `tests/family_validity_baseline.json` has many stale cells: update only your own, never commit a full `--write` (#12634).

## Report back
Per cell: before and after (recall / precision, functions), the cause class, and what you left. Plus CPU, rosetta, bless
attribution, and the PR link. Plain words: say what each rule now counts.
