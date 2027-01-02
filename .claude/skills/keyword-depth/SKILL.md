---
name: keyword-depth
description: Measure and deepen how many common forms of a construct each language's keyword-family rule finds (#12170) -- blind cases from another model, score, write rules, read real code, freeze, one hidden-set look, commit the cases. Use when asked for "another round" of keyword depth, whether a family meets its contract across languages, or to work a #12170 checklist line. NOT for exact counts of one cell (family-planted-test) or one red validity cell (family-validity-fix).
---

# Keyword depth round

Method, results and traps: `docs/agents/keyword-depth-method.md`. Read it first. Tool: `tests/tools/keyword_depth.py`.

One round is two or three neighbouring families in the twelve languages of round 1, split six and six.

## 1. Brief

```bash
python tests/tools/keyword_depth.py brief FAMILY FAMILY --langs python,javascript,java,go,rust,csharp --out DIR/a/brief.md
```

- Fill in every "Does NOT count" line: neighbours, declarations, type names, and every ruling on #12170.
- A border no contract settles: ask the owner, with a recommendation. Go on with the parts that do not depend on it.
- The brief allows at most 2 third-party plants per language. Where a language has no standard-library form for the
  family, lift that cap in the brief (#12276).
- Read the family's ledger rulings (`tests/extraction/keyword_depth/ledger/`) before labelling a new set: the blind writer
  does not know them, so some of its labels need changing (#12566).
- Give the author only the brief, in a folder of its own. It must not see the repository. Use a different model from the one
  writing the rules. If its quota runs out, wait for the reset; do not substitute the rule writer.

## 2. First set

```bash
python tests/tools/keyword_depth.py score first-a.json first-b.json
```

Sort each miss: a real gap, a form another family owns, or a bad case. Record the scores before changing a rule.
- A blind set can score 100% on the old rules: before the freeze, probe neighbouring forms from the construct inventory
  that the set did not try (#12498).
- Say in the brief that a lookalike (fake-out) must not contain a guarded-region opener: a "catch-all except" one carries a `try:` that the `safety` contract counts.

- A language outside the twelve of round 1 (scala, groovy, yacc and the like) needs a `WRAP` entry in
  `tests/extraction/test_keyword_depth.py` before scoring, or `score` wraps it as a C function. `pytest
  tests/extraction/keyword_depth` does not run that test. Commit its cases in a standalone test file, not `cases.json`:
  there it fails `test_depth` with a `KeyError` and breaks the measured-cells pin (#12381, #12396, #12412).

## 3. Rules

- Work in a worktree. Rules live in `gitgalaxy/standards/language_standards/languages/<lang>.py`; regex rules 5-18 are in
  `gitgalaxy/standards/how_to_add_a_language.md`. Bound every repeat.
- Count the call or keyword form, not a type name, an import or a declaration.
- Change the twins too, and share a constant where the vocabulary is the same.
- `python tests/tools/keyword_depth.py real FAMILY --base origin/main` for each family. Read the gained and lost lines. Fix what is wrong.
- `real` shows a random sample of 10 lines per direction by default: before the rule freeze, run it with a high `--show`
  so every lost line is read (#12452).
- Widening a family rule can move planted counts: run `pytest tests/planted/` before the rule freeze, not only with the
  tests after it (#12560).
- `real` runs the bare regex and ignores the language's `_scope_filters`: confirm a gain or loss with a detector run
  (a real scan) (#12516).
- `real` also matches unmasked text, so a gained line inside a string literal may not count in a scan: check with a scan
  before changing the rule (#12606).
- The `yacc` rules also read lex files (`.l`, `.ll`, `.lpp`): check their real-code movement too (#12604).
- `real objective-c` globs every `*.m` file, MATLAB's included: a bare C-call arm that allows a space before `(` also
  matches MATLAB help text, so check which corpus folder a gained line comes from (#12665).
- A C-family write rule: look in `real` for aliases of stderr (`err`, `errstream`) as `fprintf`'s first argument
  (#12473).
- A `debug_prints` change can move `io`: score `python tests/tools/keyword_depth.py real io` too (#12391).
- A new `io` exclusion needs every arm that can match the line: an `os.write(2, ...)` was still counted through the
  generic `.write` arm (#12391).
- Java `io` typed-receiver arms are filtered only in the detector, and `test_java_strict.py` runs the raw regex: keep a
  new arm off `task` and SCREAMING_CASE receivers (#12415).
- `python tests/tools/redos_recheck.py --base origin/main`.
- A rule for a bare postfix `!` needs a follow-set lookahead, or the `!` inside a string ("goodbye!") counts.

## 4. Freeze, then one look

1. Commit the rules. Note the hash.
2. Have the hidden set written from the same brief plus the new rulings. It may be written earlier, but nobody opens it before the commit.
3. Score the hidden files as totals only. `keyword_depth.py score` also prints the code of every miss, which shows you
   the hidden set (#12524). Run this from the worktree root:
   ```bash
   python -c 'import sys; sys.path.insert(0, "tests/tools"); import keyword_depth as k
   cases = k.load_cases(sys.argv[1:])
   for hits in ([k.count_hits(c) for c in cases], k.base_hits("origin/main", cases)):
       print(k.summarise(cases, hits)[0])' hidden-a.json hidden-b.json
   ```
   The first line is this checkout, the second `origin/main`; each pair is [right, total].
4. Write down both numbers now. If the set comes in two halves, change no rule between them.

## 5. Finish

- Fix the leftovers worth fixing. `keyword_depth.py add FILE... --set first`, then `--set holdout`. `add` restarts case
  numbering on each call, so pass all answer files of one set in one call, or it stops on "already committed" (#12276).
  For the same reason it cannot append a second round to a family and set that already has cases: add those to
  `cases.json` with ids that continue its numbering (#12442).
- `keyword_depth.py real` knows only the languages in its `EXTENSIONS`: leave one it lacks (`embedded_python`) out of
  `--langs`, or it raises `KeyError` once that rule has changed (#12442).
  The same holds for cobol, pli, jcl, rexx and clist: diff their old and new rules over the corpora by script (#12786).
  `real` also needs `LANGUAGE_CRUCIBLE_PATH` exported (#12859).
- A new rule for a family / language pair also needs a ledger entry (a `test_skip` cell needs a form inventory) and,
  where the language has a decoy suite, a decoy. `pr_gates --fast` misses both: run `tests/decoys` and
  `tests/tools/test_keyword_depth*.py` for a rule change (#12722).
- `acs` in the language registry is Action Code Script (Doom), not IBM ACS: check the `target_version` in
  `languages/<lang>.py` before writing a form inventory (#12922).
- `agy-worker` takes `AGY_TIMEOUT` as a bare number of seconds: `600s` reaches agy as `600ss` and it exits 2
  (#12922).
- `add` imports every family in an answer file: cut a shared round's `cases.json` down to your family first (#12348).
- For each case marked `xfail`: leave it as a known gap, or replace the mark with `expected: 0` and a `ruling` naming the owner.
- Update the contract doc with each ruling, and the results table in the method page.
- Run the language, extraction, planted and family-validity tests in parallel groups. A failing old test is overturned by a named
  ruling or it stands.
- keyword-rosetta `tools/verify_language.py LANG --engine WORKTREE` for each language touched.
- Bless goldens (`ci-push-checklist`), read the movement by language and every archetype change, run the gates, open a draft PR
  (`ship-pr`). Merging is the owner's call.
  Read the hits themselves: a wrong form can pass both blind sets and show only there (a bare `::verb(` arm in a Rust
  rule also matches module functions, such as proc-macro code generators, #12295).
- Record the round in `tests/extraction/keyword_depth/ledger/<family>.json` (`rounds`: writer model id, first-look score, the frozen-rules commit and the hidden file's sha256, PR), attest any V1/V2/V5/V6 step done, then run `python tests/tools/keyword_depth.py ledger render` to see that the pages render (a new hidden round needs `old_total`, or render fails with KeyError). The family's child issue and [`matrix.md` on the `generated` branch](https://github.com/squid-protocol/gitgalaxy/blob/generated/docs/keyword_depth/matrix.md) are the tracker; #12170 no longer is.
- Give the hidden round its `cells`: `{language: [forms found, forms, lookalikes counted, lookalikes]}`. The charts show that number (SOP-003).
- After any rule change run `python tests/tools/keyword_depth.py unmark`: it drops the stale `xfail` marks in `batch/`.
  It reads only the `batch/` files: remove stale `xfail` marks in `tests/extraction/keyword_depth/cases.json` by hand
  (#12611).
- `unmark` drops stale marks in every family, not only yours: revert the other batch files (#12786).
- Never commit `matrix.md`, `log.md` or `families/*.md` under `docs/keyword_depth/`: they are git-ignored, and main publishes them to
  the `generated` branch after the merge (#12802). A branch from before that conflicts on them once: `git rm` them in the merge.
- If the cell has a predicted rating (`keyword_depth.py ledger predictions`), record its score on the old rules under `outcomes` in
  `ledger/predictions.json`, before rendering (SOP-007, `docs/agents/predicted-rating-protocol.md`).
- Say which model wrote the cases. A hidden set from a different writer than the first set is an extra independence check, not a replacement.
## Scoring and oracle traps

- `family_oracle_sweep.py --write` rewrites cells, declaration cells included, for every language, the ones your change
  cannot reach too: merge back only your own (#11808, #12407).
- `--write --db <earlier sweep db>` can give a different cell from a fresh scan of the same tree (Rust `generics` 0.904
  vs 0.999): take committed cells from a fresh scan (#11816).
- Without `--write` the sweep prints only match counts: score with `family_oracle.score` to see a family's cells before
  changing a rule (#11854).
- `tests/family_validity_baseline.json` is written with `indent=1, sort_keys=True`: another indent reflows the whole file
  (#11854).
- C#, PHP and several other languages count in their own walkers (`OracleA.count`, `BOracle.count`), not
  `TreeSitterOracle.count`: a new tree-sitter oracle family needs a hook in each, and C# also needs its family row in
  `OracleA.__init__` (#12273).
- A family's first parser cell can read dead on a language whose contract table says "agrees" (C++ encapsulation, #12273).
- Name a new oracle language by its registry id in `docs/family_oracle_readings.md`, and list it in
  `test_every_spec_lists_families_the_tool_can_score` (#12407).
