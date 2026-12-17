---
name: cics-command-slice
description: Land one #4270 CICS command slice end to end -- census of the command's options over the burned and non-burned corpora, the spec entry (gitgalaxy/standards/cics) and the det translator (outcome()/condition() with RESP2), BOTH runtimes (CicsTask/DetCics and ggcics.c), an additive cics-crucible SPEC change if needed, a hand-traced crucible case, the proofs (cobol-stub and the det port), the X-register entry, the before/after survey, ratchets, the two draft PRs and the crucible release / pin bump. Also the equivalence harness's working rules (Db2 generated rows, where reports land, re-proving evidence). Use when the user says "next #4270 slice", "add EXEC CICS <verb> / <option> to the translator", "census of <verb>", "new crucible case for <command>", "cut a cics-crucible release" or "bump the cics-crucible pin".
---

A slice teaches the det translator (`gitgalaxy/tools/cobol_to_java/det`) one more slice of EXEC CICS, proves it
against a hand-traced cics-crucible case, and measures what it unlocked in real estates. The tools below replace the
scratch scripts every slice used to rebuild (env.sh, count_*.py, survey.sh + compare.py, det_overlays.py,
gen_expected.py). Merged slices to copy conventions from: #4575 (channels / containers), #4578 (START / RETRIEVE),
#4582 (ASSIGN); release flow: cics-crucible `RELEASING.md` and gitgalaxy #4581 (a pin bump).

## 0. Environment (once per worktree)

```sh
PY=/path/to/venv/bin/python        # needs the full AND translator extras
eval "$($PY tests/tools/equivalence_env.py --shell)"                      # PYTHONPATH, corpora, crucibles, JDK 17
eval "$($PY tests/tools/equivalence_env.py --shell --crucible-dir $SCRATCH/crucible --unpinned)"  # a case branch
$PY tests/tools/equivalence_env.py --check                                 # PASS / FAIL per item
export CICS_CENSUS_CORPORA=$SCRATCH/census     # clones of the non-burned census repos (see "Burned / non-burned")
```

Traps `--check` exists for:
- **JDK 17.** Under the default JDK 21 every forge-compile / java cell FALSELY fails ("release version 17 not
  supported"). The tool exports JAVA_HOME / JDK_17 = a verified JDK 17 and refuses (exit 2) when there is none.
- **LANGUAGE_CRUCIBLE_PATH** wrong or off its pin: the golden check fails falsely. Checked against
  `tests/_crucible_pin.py`.
- **cics-crucible off the pin** (`tests/_cics_crucible_pin.py`): phantom cells. A case branch or an untagged release
  commit is deliberately off-pin: `--crucible-dir DIR --unpinned` (CICS_CRUCIBLE_ALLOW_UNPINNED=1), never the shared
  pin checkout.
- **tree_sitter_language_pack missing:** the det tests SKIP silently. Say so if they skip.

## 1. Checklist for one slice

- [ ] **Census.** `$PY tests/tools/cics_census.py usage VERB [VERB ...]` -- per program the options each
      `EXEC CICS VERB` uses, totals per option, burned / non-burned. Multi-word verbs: `"SEND TEXT"` or `SEND-TEXT`.
      `--pli` adds PL/I programs (flagged: the det translator takes COBOL only). Names and counts only.
- [ ] **Which command needs a crucible case next (#7956).** `$PY tests/tools/cics_crucible_gap.py [--top N]` lists the
      det-modelled commands and options no cics-crucible case issues, ranked by burned programs (census as counts only).
- [ ] **Pick by blockers, not by frequency** -- the `blocker-slice` skill is the loop and its rules: measure on
      the baseline first (`cics_census.py blockers --baseline`, `--unmask GAPKEY` for a `*` row) to RANK the work
      (a guide, not a gate: work needed again lands even if it moves no program today), the
      proof-level ranking (`proof_blockers.py`), the honest-refusal patterns and the brief template. A gap may be
      a CICS verb, a grammar gap (#4462) or a missing copybook; the census above is the tiebreaker. Note what you
      leave refused and why.
- [ ] **Spec entry first** (`gitgalaxy/standards/cics`): promote the command's name-only entry to a full one
      (options, refusals with reasons and register, groups, outcomes with RESP2, facts); `det/cics.py` and the stub
      read it. The runtimes stay hand-written, and no crucible log is derived from the spec. Do not commit
      `cics_spec_status.md` (git-ignored; generated-docs.yml publishes it to `generated`, #5057).
- [ ] **Before survey** (now, on the unchanged branch): `$PY tests/tools/cics_census.py survey --out $SCRATCH/s
      --label before --verb VERB` (det_survey.py, translation only; ~minutes per estate; background it with
      `tests/tools/box/heavy-run.sh`).
- [ ] **Translator** (the family's `dispatch` in `det/cics_<family>.py`; `det/cics.py` holds the registry and shared lookups, #5274): OPTIONS and the refusals come from the spec entry (spec PR 2); every option it
      does not honour refused BY NAME with the entry's reason; conditions through
      `outcome()` / `conditions()` with the RESP2 IBM documents; HANDLE CONDITION / NOHANDLE / RESP all honoured.
      Read IBM's command page (WebFetch `ibm.com/docs/en/cics-ts/6.x?topic=summary-...`) for a condition's exact
      semantics before modelling it as REFUSED: LENGERR on GET / QUERY COUNTER is a warning that completes the
      operation (#5213).
      A failing test first in `tests/cobol_mainframe/test_det_translate.py`.
- [ ] **BOTH runtimes**, the same semantics: the Java `CicsTask` / `DetCics` (cobolrt) AND the stub
      `tests/equivalence/cics/ggcics.c` (+ the family's `command` in `tests/tools/equivalence_cics_<family>.py`; the host `_translate_command` is only the registry loop, #5274). A fact the runtime cannot know (a
      start code, a user id, a terminal) is STATED by whoever runs the task (`CicsTask.withX`, `$GGCICS_X`), never
      guessed; an unstated fact is refused at run time.
- [ ] **SPEC** (cics-crucible): only if a log must say something new. Additive optional keys only (SPEC rule 5:
      a meaning change bumps the format major); update `schema/*.json` and `tools/validate.py` in the same PR.
- [ ] **Crucible case**, hand-traced:
  - `$PY tests/tools/crucible_case.py new <trap>/<case-id> --programs A,B --transids GT41,GT42
    --crucible $SCRATCH/crucible --gen $SCRATCH/gen_expected.py` (on a case branch of your own clone).
  - Write the programs (original code only; a breadcrumb in a TS queue or on the screen for every behaviour that is
    not an event -- ASSIGN, HANDLE, ... are not events), the CSD, NOTES.md (every section; quote IBM with URLs).
  - Trace every log BY HAND from IBM's documentation into the gen script, using `tests/tools/crucible_events.py`
    (event constructors checked against SPEC 6.2: a missing or unknown key fails in the script).
  - `$PY tests/tools/crucible_case.py check-hand-derived $SCRATCH/gen_expected.py` -- fails if the script imports
    anything beyond the stdlib + crucible_events. Then `python3 tools/validate.py cases/<trap>/<case-id>`.
- [ ] **Proofs** (with `--crucible-dir ... --unpinned`):
  - cobol-stub: `$PY tests/tools/cics_crucible.py --cases <case> --sides cobol-stub --offline --keep W1 --out O1`.
  - det port: `$PY tests/tools/cics_case_ports.py <crucible>/cases/<trap>/<case> --work W2 --forge --ports P`
    (forge-compile, then each program's det overlay + `P/summary.json`: statements / translated / holes), then
    `$PY tests/tools/cics_crucible.py --cases <case> --sides cobol-stub java-ported --offline --ports P --keep W3
    --out O3`. A hole on a path no scenario runs is not proven by a passing cell.
  - A divergence is a bug report against the runtime / translator, never a reason to edit the log.
- [ ] **Refusals registered:** a new X-number: `register.py next X` (take it when the issue is filed), then one file
      `docs/language_status/register/Xnn.md` (front matter incl. the summary-table fields; body: ASSUMED / REFUSED, what
      IBM says, which case proves it). `oracle_assumptions.md` is rendered, never committed (#5057). `register.py next X` can skip ids held by open PRs (it returned X61 with no X59 on main): use what it says (#5189).
- [ ] **After survey:** `... survey --out $SCRATCH/s --label after --verb VERB`, then
      `$PY tests/tools/cics_census.py compare $SCRATCH/s --verb VERB`: per program translated / statements before ->
      after, the holes left (deduped, line numbers stripped), "translated whole N -> M (non-burned a -> b)" and the
      holes naming the verb. Quote the summary lines in the PR; name the next blocking holes as follow-ups.
- [ ] **Ratchets:** `tests/tools/box/heavy-run.sh $PY tests/tools/pr_gates.py --ratchets`, then
      `pr_gates.py --fast` (JDK 17 via equivalence_env). The full suite is CI's job (owner, 2026-10-07): never run it locally, and never two gate
      runs at once in one worktree; `pr_check.py --merge` merges only on green CI (a draft is only marked ready; run it again once its CI is green). A skip is not a pass. When the runtime changed: `det_port.py check` first, then sweep only the changed ports (`proof_sweep.py --det-only --skip-db2`); no full re-sweep after a main merge.
- [ ] **Durations:** **Never edit `tests/equivalence/det_sweep_durations.json`** (#8422): the nightly owns it and a case with no entry weighs the median in `proof_sweep.py --shard`; no test or gate fails on it, and an added line conflicts with sibling PRs.
- [ ] **After merge:** `pr_check.py N` before merging (`--merge` squash-merges only when green; on a draft the first call only marks it ready), then
      nothing for the census: its rows come from the generated series, never a PR (blocker-slice section 4, #7962).
- [ ] **Two draft PRs:** gitgalaxy ("Part of #4270 (slice N: ...)", labels enhancement / testing /
      legacy-modernization) and the cics-crucible case PR (a "Cross-repo" note: companion PR, merge order, what
      re-runs). No tag or pin bump in either.
- [ ] **Release (only on an orchestrator/owner instruction):** see section 3. Never tag or bump the pin on your own.

## 2. Traps (each cost a slice a round trip)

- **A new option on a command spec is silently accepted by the harness allow-list:** if the stub lacks it, add an explicit `_stub_only` refusal in the same PR (#7361).
- **The runner stub keeps TD queues as `td-<hex>` beside the TS queue dirs:** anything iterating the TS root must skip them (#5277).
- **importorskip.** Any test that touches the translator (det, tree-sitter) starts with
  `pytest.importorskip("tree_sitter_language_pack")`: the ground-truth CI job installs no `translator` extra
  (#4560 / #4563 broke on it).
- **`python -m gitgalaxy.standards.cics regen --check`** (#5103) says quickly whether a spec edit needs the generated
  runtime tables regenerated (`regen` without `--check` rewrites them).
- **IBM macro reference** (#5153): FCT/DCT/TST macros are in the CICS TS for OS/390 R3 Resource Definition Guide
  (publibfp.dhe.ibm.com/epubs/pdf/dfha400.pdf, ch.13 macros, ch.16 macro->RDO table). PCT/PPT macros are in no
  reachable IBM doc: say so rather than guess.
  IBM doc URLs guessed from topic names return the docs index, and IBM PDFs come back unreadable through WebFetch:
  a search result is not an opened page, so never mark a cite verified from one (#5266). When the web-fetch agent saved a
  manual PDF but could not read it, run `pdftotext -layout` on the saved file (#10095).
- **test_tool_regex_redos** (#4477) is flaky under load: rerun once before blaming your regex.
- **The full-suite OS grid does not run on PRs** (#4518). For a path- or OS-sensitive harness change dispatch it:
  `gh workflow run full-suite-gate.yml --ref <branch>`.
- **Never derive an expected log from an implementation** -- not the stub, not a port, not an emulator (crucible
  AGENTS.md rules 2-3). `check-hand-derived` guards the script; you guard the values.
- **Known local-only failure:** `test_porting_loop_tooling.py::test_the_loops_committed_ports_are_proven[*]`.
- A pin-bump PR in flight moves `tests/_cics_crucible_pin.py`, `tests/cics_crucible/{baseline,coverage}.json` and the
  port evidence: never touch those in a slice PR.
- **`parse_exec` treats `WAIT` as a bare option**, so an EXEC CICS command starting with WAIT reads as no verb: check `words` is non-empty before indexing the verb (#5185).
- **A new stub event kind needs a branch in `equivalence_cics_compare.cobol_events` too (moved there from `equivalence_cics`, #7677)**, or the COBOL side drops it and the case DIFFERS ("COBOL `START`, Java `ENQ`") (#5187).
- **A stub refusal prints "not modelled" on stdout and exits nonzero**: strip that line when comparing stub output with CicsTask's (#5189).
- **The harness trims trailing spaces from a SEND TEXT event's text**: a hand-traced expected string with trailing spaces fails even when the case is proven (#5196).
- **After a cics-crucible pin bump**, run `tests/tools/evidence.py prove` on the stale `crucible:` keys as well as `crucible_port_provenance.py reprove`; reprove leaves `evidence.json` stale (#5192).
- **The stub receives `LENGTH OF RIDFLD` as keylen when the program codes no KEYLENGTH**: a stub check that needs to know KEYLENGTH was given must get it as a GG-FLAGS word set in `tests/tools/equivalence_cics.py` (#5201).
- **GG-FLAGS is shared across stub calls** (FETCH also puts NOSUSPEND there): use a distinct token and clear it after reading (#6228). **A generated Java `main` inlining many scenarios hits "code too large" (64 KB):** wrap each in a method (`new Object() { void go() {...} }.go()`) (#6228).
- **`equivalence_cics.outputs()` collects a WRITEQ-TD record only when its resp is 0**, else a failed write shifts later records (#5202).
- **Abend vs SYNCPOINT in unit scenarios**: a test expecting an abend to restore a LOGICAL queue must touch it after the last SYNCPOINT (#5202).
- **Failed CICS writes (INVREQ, NOTOPEN) belong in the e2e program**, not only the stub unit lists: harness bugs show only end to end (#5202).
- **An `Outcome` with `resp2=None` (e.g. the shared `_NOTFND`) must be replaced once both runtimes record a RESP2**, or the "spec states each RESP2" tests fail (#5204).
- **A new ggcics stub event for an INVREQ logs RIDFLD with zero bytes, not KEYLENGTH bytes**: KEYLENGTH may exceed the buffer (#5204).
- **ASSIGN STARTCODE values are a closed list** in `gitgalaxy/standards/cics/commands/assign.py`: a DPL (LINKed) case needs `D` stated there plus the X19 summary edit (#5251).
- **A BMS test line over 71 chars without a `|` continuation swallows the next statement** in the `_bms` helper (#7877).

## 3. Release flow (cics-crucible RELEASING.md, done for v0.4.0 and v0.5.0)

1. Batch: several case PRs merged on the crucible's main, each green on `tools/validate.py`.
2. Draft the notes: `$PY tests/tools/crucible_release.py notes $SCRATCH/crucible --since vPREV --tag vNEXT` --
   counts and deltas, added cases by trap with scenarios, the SPEC diff flagged additive or NOT (old cases
   validated under the new validator), "no log corrected" (no file under a pre-existing case changed), validate.py,
   the RELEASING.md row. Fill in the TODO sentences.
3. **Phase A** (gitgalaxy, ledger only): with the crucible checked out at the UNTAGGED commit and
   `CICS_CRUCIBLE_ALLOW_UNPINNED=1`, run `cics_crucible.py --update-baseline` and review every moved cell (new cells
   only for new cases; a newly failing cell on an unchanged case is a gitgalaxy regression). Do not move the pin.
   `--update-baseline` refuses `--cases`: it needs the full run (can pass the 10-min foreground limit, so background
   it) and rewrites `coverage.json` and `docs/language_status/cics_crucible.md` too; commit all three (#5285). On a
   `cics_crucible.md` merge conflict take main's copy and regenerate it with `cics_crucible.py`, never hand-merge.
4. **Tag** (crucible): only after the owner approves -- `git tag -a vX.Y.Z <commit>`, push, `gh release create`.
5. **Phase B** (gitgalaxy, one PR): `PINNED_REF`, baseline / coverage, re-prove the committed ports
   (`crucible_port_provenance.py reprove`), evidence (`evidence.py prove`; no rendered report), then
   `$PY tests/tools/crucible_release.py pin-check vPREV` -- every mention of the old tag left, provenance history
   excluded, other repos' tags listed apart. Then the RELEASING.md row in the crucible.

## 4. Burned / non-burned

One source: `tests/tools/estate4_draw.py`. BURNED = the burned estates (`BURNED_NAMES`: CardDemo, CBSA, GenApp,
zECS, DBB MortgageApplication, the cicsdev async credit-card example); everything else is non-burned. The census repos (`INELIGIBLE_LIST` minus the burned
ones) are cloned into a scratch dir and given as `--census-corpora` / `$CICS_CENSUS_CORPORA`; they are read ONLY
through translator output and option counts, and nothing from them is ever committed (names and counts in a PR body
are fine). `cics_census.py` warns about a census-root corpus that is not on the list: reading a possible blind
4th-estate candidate through the translator burns it. Never open estate4 candidates (`estate4_candidates.json`).

## 5. Equivalence harness

- **Db2 generated rows** (#4507, #4577): a case's `"db2"` section may say `"seed": "@generate"` -- rows generated from
  the tables' declarations (columns, NOT NULL, keys, foreign keys) with each type's boundary values and NULLs --
  and `"compare_sql": true` compares, per task, what Db2 answered each side (SQLCODE, SQLSTATE, rows), not only the
  tables left behind (`tests/tools/equivalence_db2.py` docstring).
- **Where results land:** `equivalence.py run CASE --keep DIR` -> `DIR/report.json` (`outputs[<scenario>].diffs`,
  `java_failed`), the Java side's log `DIR/java/maven.log`; `det_port.py run` -> `WORK/<case>/proof/report.json` and
  `proof.log`; `cics_crucible.py --out O` -> `O/results.json` + `O/report.md`, `--report-dir R` -> `R/report.json`
  (a port proof); `--keep W` keeps `W/<case>/{forge,cobol,java}`.
- **Re-proving evidence:** `$PY tests/tools/evidence.py status` shows what is stale; re-prove with
  `evidence.py prove KEY ...` (or `refresh --stale`) (main holds no rendered report: it is published on `generated`, read it via `python tests/tools/generated_branch.py show docs/language_status/evidence_report/<estate>/report.md`, #5206). Never hand-edit an evidence record or
  a `reproven` entry, and never drop or write an approval -- only a person runs `evidence.py approve`.
- Debugging a differing scenario, Db2 cases and the checklists for a translator / runtime / harness change: the
  `det-port` skill.
- **A new comparison rule for the Java run's events must reach child and grandchild events too:** `_java_events`
  (`equivalence_cics.py`) walks `CHILD` events in its own `child()`, apart from the root task's loop (#11241).
- **A new two-word CICS command needs a `_FORM_OPTION` entry in `det/cics.py`,** or det_survey reports "EXEC CICS VERB not modelled" (#6902).
- **A new modelled CICS command bumps the pinned counts in `tests/core_engine/test_cics_spec.py`** and needs a `_RESP_SAMPLES` entry in `test_det_translate.py` (#6902).
- **A fault command key must be <=15 chars** (the stub parses `%15s`), and a new `FAULT_COMMANDS` member needs entries in `test_strengthen_loop.py` (`_FAULT_RESP`, `_NAMELESS`) (#6986).
