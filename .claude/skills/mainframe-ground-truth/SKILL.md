---
name: mainframe-ground-truth
description: Work with the mainframe ground-truth system -- the hand-verified COBOL answer keys (tests/cobol_mainframe/answer_key/), the ground-truth ledger CI gate (tests/tools/ground_truth_ledger.py, mainframe-ground-truth.yml), and blind LLM cross-verification / census (tests/tools/cross_verify.py). Use when the ledger fails in CI ("NEW mismatch", "no longer reproduces", "UNTRIAGED", "scoreboard differs"), when adding a corpus or an answer-key section, when running or grading a blind review or census, when a snapshot or ledger conflicts after a squash merge, when the user asks "how accurate is the COBOL extraction" or "how field-tested is X", and whenever an engine or forge defect is found on a mainframe / CICS estate (it must be logged in field_testing.json). Not for writing the extractor itself (add-fact-channel) or forge/refractor behaviour (cobol-modernization).
---

**The answer key is the oracle. Neither the engine nor the forge is.** Every claim about COBOL
extraction accuracy comes from the ledger's scoreboard, never from "the output looks right".

## The pieces

| piece | what it is |
|---|---|
| `tests/cobol_mainframe/corpora.json` | the pinned corpora (eight as of 2026-11: zopeneditor, CBSA, CardDemo, GenApp, zECS, DSF, DBB MortgageApplication, the cicsdev async credit-card example); each names its key |
| `tests/cobol_mainframe/answer_key/<corpus>.json` | per-program truth. `verification.tier` is `llm_verified` < `cross_verified` < `human_signed`, and `verification.census` marks a program read twice, blind |
| `tests/tools/cobol_answer_key.py` | the key's **own** reader (draft / add-* / score / sample). It never imports the engine or the forge; a runtime test enforces this |
| `tests/tools/ground_truth_ledger.py` + `ground_truth_ledger.json` | every engine/forge disagreement with the key → cause → kind (`defect` or `deliberate`) → issue |
| `tests/tools/cross_verify.py` | blind second reviewer: `brief` / `census` → `grade` → `sign`, plus `coverage` |
| `tests/tools/cross_verify_sections.py` | the same blind census for the per-file fact-channel sections (SQL access, CICS tasks, MQ, units of work, job submissions, TD triggers): every COBOL file asked, empty ones too; signing sets each section's `*_validated` flag and `cross_verified` tier |
| `.github/workflows/mainframe-ground-truth.yml` | every PR: fetch, scan, score and `check`; also runs `tests/cobol_mainframe/` with the corpora present |
| `.github/workflows/answer-key-guard.yml` | flags PRs that change a key or the ledger, with a semantic diff of what moved |
| `tests/cobol_mainframe/field_testing.json` + `tests/tools/field_testing.py` | the estate registry and defect log, and the per-field field-testing counters (see "Field testing" below) |

Environment: `GITGALAXY_MAINFRAME_CORPORA=<main checkout>/.mainframe_corpora` (it's shared
across worktrees; fetch once with `mainframe_corpus.py fetch`) and
`GITGALAXY_LICENSE_KEY=COMMUNITY_FREE_TIER`. Scans are cached per engine commit plus a dirty hash,
so a re-check on an unchanged engine takes seconds.
Use a process pool, not threads, for concurrent `mainframe_corpus.scan`: it sets and restores PYTHONPATH process-wide
(#5224). `evidence.status(..., live=True)` is fast (~1 s for all 49 records), so a roll-up can call it directly (#5231).

## A ledger failure in CI: triage

```sh
python tests/tools/ground_truth_ledger.py check          # what CI runs
```

- **`NEW mismatch`** means your change moved an engine or forge answer away from the key. Find out whether it's a regression or the key being wrong: **read the source**. If it's a regression, fix it. If the key is wrong, fix the key (and its reader, with a test), then re-census that program.
- **`no longer reproduces`** means you fixed something. Ratchet it in with `update`. That's the point of the gate: improvements get locked in.
- **`UNTRIAGED` after `update`**: `assign CAUSE 'corpus :: side | field | * | fp'` with `--kind defect --issue N` (something to fix) or `--kind deliberate --issue N` (by design; the issue records the decision). **Never mark a defect deliberate to get green.** The kind is visible in every report.
- **`cause … is used by no mismatch`**: `update` drops it, or it happened because a merge kept a cause that both sides emptied.
- **`pr_gates --ratchets` fact-crosscheck prints only the first 20 NEW rows** (#5236): run `fact_crosscheck.py check --json FILE` and diff the disagreement ids against the ledger before assigning a cause.

## Merging and rebasing: the ledger and snapshots are generated

After a sibling PR squash-merges, the ledger, `refraction_snapshot/**` and golden masters
conflict:
1. Take **main's side** of every generated file: `git checkout --theirs` for a merge.
2. Re-run `ground_truth_ledger.py update`. **Re-apply your cause assignments**, because main's ledger doesn't have them; `check` shows them as `UNTRIAGED`.
3. Regenerate snapshots with `refraction_snapshot.py update --excerpts` and `--corpus <name>`, and golden masters with `crucible_check.py --update --yes`.
4. Scope against **main**, not HEAD. After a merge, `bless_scope.py --from-head` compares against your own pre-merge commit. Instead: `golden_store.py export --rev origin/main <fixture> /tmp/m.json`, then `bless_scope.py /tmp/m.json <fixture>`.
5. For test files that both PRs appended to, **rebuild from main plus your block**. Don't regex conflict markers: the repo's `# =====` comment banners look like `=======`.

## Blessing a refraction snapshot

Run `refraction_snapshot.py check` first and **read the diff**. Every moved line must trace to your change. Known shapes:
- A column removed and re-added in the same file is just a trailing-comma move.
- An entity rename follows the forge's "table named after the last 01 group" rule.
- A type change can be a latent bug surfacing: `PIC 9(4).` used to include the period and type as DECIMAL.

Say what moved, and why, in the PR.

## Adding an answer-key section (a new channel under epic #3445)

1. Write an **independent** reader in `cobol_answer_key.py`: raw source, the key's own `Source`, no gitgalaxy import. Add an `add-<thing>` subcommand that leaves every other section and every signed-off entry untouched.
2. Draft it for every keyed corpus. Start the section's sign-off flag at `false` (`<x>_validated`), and list the flag in `ground_truth_ledger.TRUTH_FLAGS`.
3. Add the scored field in `score()`, and run `ground_truth_ledger.py update` and `assign`.
4. **Check it yourself** against the source: every disagreement between the key, the engine and the forge.
5. **Census it** (below), then set the flag.

## Blind review and census

The language-independent protocol (roles, the nine steps, the reviewer prompt, the ruling table, what you may claim,
the traps) is `.claude/skills/llm-language-review/SKILL.md`. This section is the mainframe command reference.

```sh
python tests/tools/cross_verify.py census --corpus <c> --out <dir> --stage <dir>/src   # every program, ~150 units a batch
python tests/tools/cross_verify.py grade  --corpus <c> --dir <dir>/<c>/batch_NN
#   settle each disagreement against the source; <dir>/.../rulings.json
python tests/tools/cross_verify.py sign   --corpus <c> --dir <dir>/<c>/batch_NN --by "<reviewer>" --model <model id>
python tests/tools/cross_verify.py coverage --corpus <c>        # must reach 100%
```

- **Reviewer.** Give a fresh-context agent **only** `brief.md` plus the staged source path. **Always `--stage`**: a brief pointing inside the gitgalaxy checkout (`$PRIMARY/…`) contradicts its own "don't read gitgalaxy" rule, and the reviewer's reads get denied. One reviewer per batch, run in parallel.
- **Cross-family reviewer.** Gemini through `agy -p "$(cat brief.md)" --dangerously-skip-permissions …` is stronger evidence, but the auto-mode classifier blocks Claude from launching it. The user has to run it or allow it. Never route around that block.
- **Rulings.** Rule `key_fixed` (the key was wrong: fix it and its reader, with a test) or `key_correct` (the reviewer was wrong, with the source evidence). `sign` refuses while anything is unruled or a `key_fixed` item still disagrees.
- **Provenance and grade output (#9240).** `answers.json` needs `"made_by"` (`read` / `grep` / `script`); `grade` and `sign` refuse it without. `grade.md` ends with the disagreement rate of every graded batch and warns when one is far out: check that batch's plan before ruling. In the line-window suites a reviewer row outside its window is listed apart and needs no ruling.
- **Structural reachability.** Reachability is **structural**: every condition may go either way, with no value analysis. A reviewer's data-flow argument is `key_correct` (the INQACCCU AH999 precedent).
- **Grader normalisations**, which are not key errors: CICS program names are blank-padded to 8 (`'INQCUST '`); a subscripted table operand (`X(WS-OPTION)`) is the table `X`.
- **Section census.** `cross_verify_sections.py census --corpus <c> --out <dir> --stage <dir>/src`, one reviewer per batch, then `grade` / `sign` / `coverage`. Before spending reviewers, prove the canonical forms round-trip: a reviewer built from the key's own rows must grade 0 disagreements. Reviewer slips seen so far and how they were handled: a null `verb` on a kind that fixes it (normalised in the grader), a value shifted into the next field and a brief placeholder copied literally (both ruled `key_correct` with the source line). Word the brief's templates with `<angle>` placeholders.
- **Suites.** `--suite channels` (default) is the six #3445 channel sections over every COBOL source; `--suite files` is file control, VSAM defines and JCL job flow over every COBOL program and JCL member; `--suite calls` is CALL USING and DL/I (calls + IMS segment access) over every COBOL source. More suites have been added since (`lineage`, `io`, `dynamic`, `web`, `jcics`, `resources`, `csd`, `records`, `bms`, `dsns`, `db2cols`, `layouts`, `runners` and the PL/I ones): the module docstring of `cross_verify_sections.py` says what each asks of which sources. `coverage --suite <s>` reports each separately.
- **Grader normalisations** (same fact, different spelling): a verb the kind fixes, blanks inside COND / IF / WHERE text, a bare generation `1`, `INTO(X)` / `FROM(X)` for the operand X, a DL/I function code (GN) for its access (read).
- **A reviewer can be right.** The files census found a real reader bug that engine and key shared: a `//*` comment inside a continued JCL statement (BUILDONL.prc) ended the statement in both. Rule it `key_fixed`, fix both readers with a test, refresh the key, then `sign`, which re-grades against the current key.
- **Engine and forge agree against the key? Suspect the key first.** Re-read the source before filing an engine defect.
- **A reviewer skipped part of a long file:** re-run a fresh reviewer told "read each file to its end"; never hand-rule the rest. Sample procedure code only.
- **A key refresh must DROP stale unvalidated entries.** Re-drafting a program drops its `commareas_validated`: re-run `add-commarea`.
- **Don't file one issue per differential delta**: the `refraction_differential_baseline.json` is the baseline. Commit-message stats are recomputed from `grade.json`, never typed by hand.
- **Census gate.** `test_small_corpus_keys_are_fully_censused` fails for any program lacking `verification.census`. Small corpora are censused; for a corpus too large to census, use sampled confidence (rule of three, reset per category on each `key_fixed`) and add a matching gate.

## Parallel census PRs

They edit the same `cross_verify_sections.py` dispatch lists and the same keys' `section_census`, so build them
serially. On a conflict: take main's `cross_verify_sections.py` and re-insert your suite block and registrations;
for the keys, take main's JSON and graft your section back. Verify with per-suite `coverage --suite <s>`,
`ground_truth_ledger.py update` / `check`, and a ledger diff against main showing only your tier flips.

## Pinning a new keyed corpus (in order)

1. `corpora.json` entry + `mainframe_corpus.py fetch`.
2. `cobol_answer_key.py draft` + every applicable `add-*`.
3. `cobol_answer_key.py score`; triage the deltas against the source.
4. `mainframe_corpus.py excerpt`, then `refraction_snapshot.py update --excerpts` and `--corpus <name>`.
5. `refraction_differential.py --update-baseline` for both scopes (excerpts, and `--corpus <name>`).
6. `cross_verify.py census` plus the `cross_verify_sections.py` suites; `grade` / `sign` until `coverage` is 100%.
7. Set each signed program's `verification.status` to `validated`.
8. `ground_truth_ledger.py update`, then `assign` every cause.
9. Pin the new numbers in `tests/cobol_mainframe/test_completeness.py` (`PINNED`).

## Field testing: the defect protocol (every mainframe / CICS defect goes through here)

`tests/cobol_mainframe/field_testing.json` is the memory the ledger lacks: the ledger forgets a
defect once it is fixed. `tests/tools/field_testing.py report --write` turns it into
`docs/language_status/cics_field_testing.md`: per ledger field, **tested on X public / Y private
estates**, fresh rounds, engine defects, clean fresh rounds and facts, a 95% bound, and
`field-tested` / `open` / `untested` with what an open field **needs**. `check` runs in CI
(`test_field_testing.py`) and fails when the record is invalid or the report is stale.

The rules. Apply them in the same PR as the change, not later:
1. **Every engine or forge defect found on a mainframe estate gets a `defects` entry.** That
   covers a pin, a census, the ledger, the refraction differential, or a customer scan. Give its
   `estate`, `side` (engine / forge), `severity` (`fact` = a fact wrong, missing or extra;
   `attribute` = a line number or label), the ledger `fields` it touches, the `issue` and
   `fixed_by` PR, and a one-line summary. A defect is logged even when it is fixed in the PR that
   found it.
2. **Census-brief gaps** (a rule the brief did not state and the key and engine hold) get
   `side: brief`.
3. **Key errors are not logged.** `field_testing.py` counts them from the census rulings
   (`key_fixed`). They are verification defects, not product ones, and never reset a field.
4. **A newly keyed corpus is a new round.** Add an `estates` entry: `kind: public`, the next
   `round`, `keyed_by`, date, languages.
5. **A new channel or ledger field gets a `fields` entry.** Give its `introduced` PR and
   `development_rounds`: how many of the round-ordered estates it was built or tuned against. Be
   honest. An estate you looked at while writing the extractor is a development round. Only later
   rounds are fresh, and only fresh rounds can make a field field-tested.
6. **A private (customer) estate** gets an `estates` entry with `kind: private`, an anonymised
   `label` (`private-01`), date and languages. Its `fields` list holds ONLY the ledger fields
   actually checked against truth there (reviewed, not just scanned). Never add a url, ref, path,
   program names or code. Defects found there are logged with anonymised summaries.
7. **After any key, ledger or record change**, run `field_testing.py report --write`.
8. **A defect found by review** (not on a pinned estate) is logged with `found_by: "review"`, no `estate`, and
   `after_round: N` (the last round checked before it).
9. **Quote coverage only from the generated report**, e.g. "units of work: tested on 6 public
   estates, field-tested (3 clean fresh rounds, 2,111 facts)". Never say "field-tested" for a
   field the report calls `open`.

The stopping rule: CLEAN_ROUNDS (2) fresh rounds after the field's last engine defect, carrying
CLEAN_FACTS (300) facts, which is a 95% bound of 1%. Growing the evidence means pinning more
unseen corpora (with a census) or reviewing a private estate.

**Port-side blockers are a separate ledger** (#5051). A det-port, transaction-forge, facade, harness or runtime blocker (not an
engine/forge fact defect) gets a row in `tests/cobol_mainframe/port_blockers.json` in the PR that finds or fixes it: `side`,
`class`, the burned `estate` (or `estate: null` with `found_by` review / crucible / sibling sweep and `after_round`), `programs`,
`issue` and/or `fixed_by`, `refused_by_name`. Burned estates only. A row's `issue` / `fixed_by` number must be unique across rows: with none, name the blocker in the PR body (#8233). Then `tests/tools/port_blockers.py report --write`;
`test_port_blockers.py` fails on an invalid ledger or a stale `docs/language_status/port_blockers.md`.

## COBOL reader traps that have bitten every reader (the key's, the forge's and the engine's)

- **`\b` before a verb matches after a hyphen.** `END-IF`, `END-PERFORM`, `END-CALL` and `X-CALL` read as `IF`, `PERFORM` and `CALL`. Use `(?<![A-Z0-9-])`. The engine has a registry-wide guard for this: `_hyphenated_words`.
- **Sequence areas.** Cols 1–6 on the *next* line (`002600     NAME.`), cols 73–80 on the same line, digit-only blank lines, and `R2` change markers. A COBOL word contains a letter; a digit-only token is a sequence number.
- **A period on the next line.** Paragraph headers, COPY statements, REPLACING clauses.
- **Any unconditional terminal sentence ends a unit**, not only the last one. `ALTER P TO PROCEED TO Q` makes Q a GO TO target.
- **A literal is data except where it names a callee.** `CALL 'X'` is a callee (the engine's `_calls_out_literal_callee`); `DISPLAY 'CALL X'` is not.
- **Assembler continuation** joins the rstripped columns 1-71 with columns 16-71 of the next line.
- **Park literals before splitting statements**, or a period or keyword inside a literal splits it.
- **In JCL, DISP decides create vs read**, not the GDG generation number.
- **A data-only copybook that another program copies is a dependency, not a data dump.** The #3417 auditor exemption applies.
