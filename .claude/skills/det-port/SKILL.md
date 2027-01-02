---
name: det-port
description: Work on the deterministic COBOL->Java translator (det-port, gitgalaxy/tools/cobol_to_java/det) and its proofs -- translating a program with no model, proving it against GnuCOBOL (and real Db2), the readability layers (structured / typed / groups), and the checklists for a translator, runtime, harness or oracle change. Covers tests/tools/det_port.py (run, check), equivalence.py proofs, debugging a differing scenario, Db2 cases, and the oracle-assumptions register (docs/language_status/register/). Use when the user says "translate / det-port <program>", "prove <case>", "why does <case> differ", "add Db2 / a new statement to the translator", "did my change move any port", or works on the det-port, Db2 or oracle-assumption issues. For model-written ports and the loop, use the porting-loop skill.
---

The det-port translates a COBOL program to Java with no model: byte storage plus the `cobolrt` runtime, each
statement a call, and every statement it cannot translate a named `Hole`. The equivalence harness proves it against
the COBOL run by GnuCOBOL. Read first:
- `docs/language_status/det_port_design.md`: the method, the runtime contract, and what the proofs found;
- the oracle register, where the oracle may differ from z/OS: one entry file per assumption under
  `docs/language_status/register/`, rendered as `oracle_assumptions.md` (not committed, #5057; read it with
  `python tests/tools/generated_branch.py show docs/language_status/oracle_assumptions.md` or `register.py render`).

## Environment

```sh
PRIMARY=${GG_PRIMARY:-$(dirname "$(cd "$(git rev-parse --git-common-dir)" && pwd)")}   # gitgalaxy-pr-worker.md Setup 1
cd $PRIMARY/../gitgalaxy-worktrees/<worktree>
PY=${GG_PY:-$PRIMARY/../venvs/selfscan/bin/python}   # the shared venv (full + translator extras): an EDITABLE install of another checkout
export GITGALAXY_MAINFRAME_CORPORA=${GITGALAXY_MAINFRAME_CORPORA:-$PRIMARY/.mainframe_corpora}
export JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64 GITGALAXY_LICENSE_KEY=COMMUNITY_FREE_TIER
```

- **The venv's editable install points at another checkout.** `det_port.py` and `equivalence.py` put their own
  repository first on `sys.path`, but a one-off `python -c "import gitgalaxy"` does not. Check `gitgalaxy.__file__`.
- **Docker images.** `gitgalaxy-gnucobol:3` (batch, CICS) and `gitgalaxy-gnucobol-db2:3` (plus IBM's CLI driver)
  build on first use.
- **Db2.** The container `gitgalaxy-db2` (Db2 Community Edition, port 127.0.0.1:50000, database GGDB) starts on
  first use and stays up. The first start takes minutes.
  - Db2 cases run side by side on a pool of databases in it (GGDB, GGDB1 ..; `GITGALAXY_DB2_POOL`, default 4),
    one case a database (a lock file each under `~/.cache`; GGDB's is `gitgalaxy-db2.lock`, the one older checkouts
    take). A pool database is created on first use (about 30 s). The harness keeps each database active: an
    inactive one costs about a second a connect.
  - The test password lives in `equivalence_db2.py` and goes to containers through `docker -e`. Never write it
    into a generated script (CodeQL flags clear-text storage).
- **Estate cache.** The corpus scan and the corpus refactor every case starts from are built once and kept under
  `~/.cache/gitgalaxy-equivalence` (`equivalence_cache.py`), keyed by the corpus commit and state, every engine
  file, and the `GITGALAXY_*` environment. Any engine edit is a new key. `GITGALAXY_EQUIV_CACHE=off` builds every time.
- **Scratch.** Use the job's tmp directory for `--work` and `--keep`. A reused `--keep` directory carries state.

## Commands

| what | command |
|---|---|
| translate + prove cases | `$PY tests/tools/det_port.py run CASE... --work DIR [--style structured] [--no-typed] [--no-groups] [--jobs 2]` |
| translate every case only | `$PY tests/tools/det_port.py run --all-cases --translate-only --work DIR` |
| **did my change move a port?** | `$PY tests/tools/det_port.py check --work DIR` (base: `origin/main`; `--base-ref REF`, `--base DIR`). A runtime class counts only for the ports that name it, but a change to the shared `CicsTask.java` marks every port changed in `check`: re-prove the ones that can reach the changed code and name them in the report (#5147); `check` also marks every port changed after any `DetCics.java` edit, so read the per-port diff line (`DetCics.java N lines`) before assuming behaviour moved. `CicsTask.java` is the string `CICS_TASK_JAVA` in `cobol_to_java_transaction_forge.py`: re-prove only the ports whose `*Service.java` moved, plus a sample using the touched verb (#5185, #5187, #5204) |
| structural parity of one port | printed by `run` and `check` as `parity warning:` lines (`parity_warnings` in summary.json / check.json); `tests/tools/det_parity.py`, fit and bands in `det_port_design.md` |
| **run a det case** | `det_port.py run`: only it applies the deterministic port. `equivalence.py run` uses the generated skeleton, not the deterministic port (#5147) |
| prove one port by hand | `$PY tests/tools/equivalence.py run CASE --port DIR/CASE/port --keep DIR/proof --faults all` |
| **an evidence-ladder slice** (#6072) | the `ladder-slice` skill: `tests/tools/ladder_gaps.py CASE` lists the uncovered paragraphs and branch outcomes, `tests/tools/ladder_refresh.py CASE` reruns the sweep, ledger, evidence and pin tests after an edit |
| all CI gates | `$PY tests/tools/pr_gates.py` (`--fast` skips the golden masters and the suite) |
| **re-prove everything** (a runtime / harness / oracle change) | `$PY tests/tools/proof_sweep.py --work DIR` -- every det and model port, checked against the cases not proven on purpose; det ~9 min at `--jobs 4`, model ~12 min (2026-10-02) |

Results:
- `DIR/CASE/proof.log` ends with the coverage claim.
- `DIR/CASE/proof/report.json` holds `outputs` (per output or scenario: `records`, `equal`, `diffs`) and
  `java_failed`.
- The Java side's log is `DIR/CASE/proof/java/maven.log`.

## Debugging a differing scenario

1. **Read the diff.** `report.json` → `outputs[<scenario>].diffs` names the event, the field and both values.
2. **Find the paragraph.** Find the COBOL that sets the field. Find the same paragraph in the port, whose methods
   carry `/** <PARAGRAPH>. */` and `// <COBOL statement>` comments.
3. **Run that one scenario on the Java side,** fast, without regenerating:
   1. Keep a copy of `proof/java/in/scenarios.json`, then cut the file down to the one scenario.
   2. Add a `System.err.println("DBG ...")` to the port's copy under `proof/java/java_h2/src/main/java`.
   3. In `proof/java/java_h2`, run `mvn -q -B test -Dtest=EquivalenceRunTest "-DargLine=-Dequivalence.in=../in
      -Dequivalence.out=../dbgout -Dgitgalaxy.data.charset=ISO-8859-1 [Db2: equivalence_db2.java_props()]"`.
   4. Restore `scenarios.json` afterwards.
4. **Decide whose it is, then fix there:**

| owner | sign | fixed before |
|---|---|---|
| **translator** | the Java computes something the COBOL does not say | `WHEN NOT A AND B` negated whole; cursor host variables joined with spaces |
| **runtime** | a `cobolrt` call is wrong for a value | DIVIDE's intermediate; TRIM of all spaces |
| **harness** | the input or the comparison differs between the sides, not the logic | LOW-VALUES dropped on the way to the DTO; PROGRAM-ID read from the sequence columns |
| **case** | a scenario is not what its name says | — |
| **oracle** | GnuCOBOL or our model is not IBM | add or update an entry file in `docs/language_status/register/` (the page is rendered, not committed: #5057) |

A translator fix is never a hand edit of a port.

## Checklists

**A translator or runtime change** (`gitgalaxy/tools/cobol_to_java/det/**`):
- [ ] A failing test first: `tests/cobol_mainframe/test_det_translate.py` (translation) or `test_cobolrt.py`
      (runtime, checked against GnuCOBOL).
- [ ] `det_port.py check --work DIR`: every port that changed is re-proven with `det_port.py run`. An unchanged port
      needs no re-proof.
- [ ] Read any `parity warning:` lines from `check` before the proofs: a port whose methods or branch points left
      the estate's band dropped, duplicated or over-expanded something. A warning never fails a proof; a change
      that reshapes every port on purpose refits `det_parity.MODEL`.
- [ ] A change in the runtime's behaviour: re-prove every det port (`run --all-cases`). Model ports don't use
      `cobolrt`.
- [ ] Add a line under "What the proofs found" in `det_port_design.md` when a proof found the bug.

**A new EXEC CICS command or option (#4270 slices):** follow the `cics-command-slice` skill -- census
(`cics_census.py`), both runtimes, a hand-traced crucible case (`crucible_case.py`), the det-port proof
(`cics_case_ports.py`), before / after survey, and the crucible release / pin bump (`crucible_release.py`).

**A harness or oracle change** (`tests/tools/equivalence*.py`, `tests/equivalence/{cics,db2,faults,le}/**`):
- [ ] Every proof leans on the harness. Re-prove the det ports (`run --all-cases`) and the model ports the change
      can reach (`equivalence.py run CASE --faults all` for each case with a committed `port/`).
- [ ] A new model, refusal or known difference gets its entry file in `docs/language_status/register/` (`register.py next X` / `render`) in the same PR.
- [ ] A changed COBOL-side behaviour must also hold for the Java side's generated test (`equivalence_java.py`,
      `equivalence_cics.py` templates).

**A new case:**
- [ ] One program per PR; the cap exception is the orchestrator's to grant, never yours (worker rules, #8422).
- [ ] `tests/equivalence/<case>/case.json`, plus a NOTICE naming the corpus licence and what was derived.
- [ ] Scenarios that reach the error paths: file statuses, RESP conditions, SQLCODEs (+100, -803, -811,
      constraints), and faults. A Db2 case gets one SQL-fault task per statement it executes by default
      (`--sql-faults auto`, register M2); declare a scenario's own `sql_faults` (`line`, or `table` + `verb`) for a
      fault the default does not choose. Read the "not judged" lines: a path into a named hole is no proof.
- [ ] The coverage claim is quoted with the proof. Live code no scenario reaches is listed, or the case is
      strengthened (`tests/tools/strengthen.py`).
- [ ] Scenarios written by a model or a subagent are reviewed, then checked by the proof itself.
- [ ] Db2: a `"db2"` section with `ddl`, `seed`, `compare` and `include_dirs` (DCLGEN). The seed is the corpus's
      own INSERTs where it ships them.
      - A DDL or seed may be a z/OS job (`.jcl`): its in-stream SQL, z/OS-only clauses removed (CBSA, GenApp).
      - `"qualifier"`: the bind's QUALIFIER (the schema unqualified names resolve to). `"symbols"`: install symbols
        (`<DB2DBID>`).
      - `"clock_fields"`: values from `CURRENT TIMESTAMP` (register M4). Declare only what the program really takes
        from the clock.
- [ ] A LINKed program (CBSA, GenApp services): `"linked": true` compares the COMMAREA it leaves. When the generated
      DTO is the caller's record, describe the COMMAREA with the caller's record (the harness says so).
- [ ] A program that LINKs to others: `"programs": [{"program", "program_source"}]` runs them in the same task on both
      sides (no EXEC SQL in those yet). A LINK the case does not run is refused by name.

**Before the PR:**
- [ ] `pr_gates.py --fast` and `pr_gates.py --ratchets`. The full suite runs in CI, not locally (owner, 2026-10-07).
- [ ] `ruff format` again after the last edit.
- [ ] Commits and PRs are pre-authorized. Merge when CI is green: wait for `gh pr checks N` to show no pending row,
      parsing its text (no `--json`).
- [ ] Never approve a port on Joe's behalf. Never re-bless a golden master without reviewing what moved.

## Lessons (Db2 on three estates, 2026-10-02)

- **Most failures were the oracle's, not the translator's.** The oracle and the port agreed and both differed from
  IBM (TRUNC(BIN) for STD; the CLI's timestamp text; no backout on the Java side; every file treated as recoverable),
  or an output was never compared (a LINKed program's COMMAREA). Each new estate found such gaps: when a case
  "proves" too easily, ask what is not being compared. Every finding goes in the register (`docs/language_status/register/`, rendered to `oracle_assumptions.md`).
- **Real programs carry real defects; the port keeps them.** A FETCH into more host variables than columns, a WRITEQ
  past its FROM area, a reference modification 28K past its item, a misplaced END-IF. Where the outcome depends on
  storage layout, refuse by name (exit 98 / a Hole) rather than prove a guess.
- **A subagent writing scenarios works when it must stop, not work around**: every stop it made was a real gap.
- **The bottleneck is proof throughput** (one Db2 lock, a Maven build per proof). `det_port.py check` scopes a change;
  `proof_sweep.py` re-proves everything when the runtime or harness moves.
- **Process:** format, then test, then commit -- read the test result before committing; force-push only with the
  owner's OK (push a rebased branch under a new name instead).
- **Readability rules: measure the det output, not the model ports.** The construct map ranked "88 tests as named
  methods" first (~3,800 lines, from the model ports' shape); in the det output each test was already one expression,
  so naming them saved nothing (+0.4%). Counting the det lines by kind (field declarations 17.6%, storage images
  11.2%) found the real saving: one-line field declarations (-20.7%). Every rule ships only through the full sweep,
  a 3-run determinism check, and the parity / invariance tests. Typed values (B3) were measured the same way: a
  readability rule, size-neutral (+1.0%); the size lives in byte storage the proof needs, and in per-entry repetition
  (`initialState()`, −2.3%). The next count found that 10,083 of 17,436 byte `Field`s were named nowhere: views of
  copybook and map items the program never touches. Dropping a view keeps every stored byte, so it is free for the
  proof: −14.0% code lines, median ×3.21 → ×2.65 of the COBOL. Look for dead code the translator emits before
  looking for shorter spellings of live code.
- **A det port declares itself to the scanner.** Its first line is `// gitgalaxy-det-port: COBOL <PROGRAM> ...`.
  GitGalaxy's aperture admits it past the generated-noise gates (wiki 02-03, "Declared ports"); without that line a
  default scan drops most ports as machine output. Keep that line first, and keep emitted lines under 500
  characters where it is free: storage images go one 400-character piece per line.
- **Equivalence case traps.** A case's `"commarea"` is `{"segments": [{"copybook", "record"}]}` or null, never a name, and the segment's copybook field names must match the program's DFHCOMMAREA (#5185). A scenario meant to stay on a validation path must be checked in the COBOL trace (`proof/cobol/scenarios/*/trace.txt`): an EPSNBRVL error text does not zero the number it returns (#5188). When a field's justification changes, check what it does to every scenario's meaning (a NUM field with the length-typed assumption turns a short typed value into leading zeros under `<f>I(1:<f>L)`), not only which scenarios fail (#5193). In a proof run the GnuCOBOL oracle side refuses before the Java side runs, so fixing a Java failure can surface a different refusal (#5193). The commarea segment's `record` is the LINKAGE `DFHCOMMAREA` (the DTO is generated from it), not a WORKING-STORAGE copy of it (#11239). "The user typed nothing" (MAPFAIL) is a scenario with no `receive` key: `"receive": {"MAP": {}}` returns NORMAL and the proof passes without reaching the branch, so check the coverage counts (#11239).
- **A pointer tested for NULL needs no runtime change.** `Cobol.compareFigurative(Field, LOW_VALUES, CS)` already tests a pointer for NULL (all-zero handle) (#5203).
- **A relation involving NULL must skip `cond_relations` / `self.relation()`**, or the OSVS plan list goes out of step (#5203).
- **`docker save <name>@sha256:...` + `docker load` drops the digest name** (a digest cannot be a local tag): a
  cache-restored digest-pinned image needs a local alias; check `docker image inspect <digest-ref>` after a load (#5265).
- **Use a fresh `--work` dir for `det_port.py check`**: a reused scratch dir holds stale output that looks conclusive
  (#4884). It removes its `base-tree`; to compare against main again, re-run the base from a fresh worktree (#5290).
- **No equivalence case yet?** `det_survey.py --corpus <name> --program <path> --no-compile --work <scratch>`
  translates one program in seconds. Design-doc blocker prose can outlive the fix: confirm with a translation run
  before treating a program as blocked (#4949).
- **A facade-only runtime helper goes in the generated service, gated on a translator flag, not in `det/cobolrt/**`**:
  a `DetCics.java` edit moves ~every det port in `det_port.py check` (#5290). `FACADE_JAVA` in
  `tests/tools/equivalence_cics.py` is a plain string spliced into an f-string: use a `__PKG__` placeholder replaced at
  the call site, not `{pkg}` or doubled braces (#5290).
- **`equivalence.py run --record` writes evidence.json even when the proof fails**: check the status line says
  "proven" before committing (#5322). It prints "0/N events equal" for fault scenarios (java-facade mode, not a
  failure): `det_port.py run` is the real proof (#5324).
- **An unnamed option like `!1` aborts the whole CICS case run with an X8 bounds error**: name it in
  `bounds_refused` or leave the scenario out (#5322).
- **`proof_sweep.py --record-ledger` needs `--aggregate`**; otherwise `det_coverage_ledger.py update SWEEP_DIR`, rerun
  after any case.json edit (#5324).
- **A crucible port's overlay can contain the shared translator runtime**: sample only the port's own files or
  mutation scores measure nothing (#5326). PROVENANCE `files` counts the crucible sample (4-30 files), not the
  upstream tree (#5357).

## Lessons (det, Db2 and mutation traps promoted from the inbox)

- **`DetFiles.java` change**: `det_port.py check` lists ~80 ports; compare the DIFFERS to `det_sweep_baseline.json` (#5589).
- **A runtime class every det lane needs belongs at the cobolrt root**: `runtime_files()` drops `batch/` for standalone
  projects and `standalone/` for batch ones (#5868). A CALLed program's file handles were only built in `runBatch`: an NPE on
  `<FD>_FILE` is the symptom (#5589). Any new Lossless private-use mapping is mirrored in both Sysouts (#5737).
- **`register.py audit --ci` accepts only a citation matching `IBM_CITE`**: "z/OS MVS Data Areas" alone fails; include an
  `ibm.com/docs` URL (#5868).
- **`new String(b, cs)` is not injective for the JDK's IBM037 family** (X'15' and X'25' both decode to U+000A): a "lossless"
  charset view must handle duplicate decodes, not only unmapped bytes (#5513).
- **`det_port.py` printing DIFFERS can hide an unnamed X8 refusal**: read `DIR/<case>/proof.log` (#5765). Fault logs
  (`work/FAULTS`, CICS `{name}.faults`) are append-only: clear them before a rerun or `--reuse` step or entries double (#5748).
- **A Db2 case with no `port/` dir**: prove with `det_port.py run CASE --work DIR`; `equivalence.py run` takes the model-port
  path and reports every Java event unequal (#5811).
- **`det_coverage_ledger.py update` needs a `proof_sweep.py --det-only --cases CASE --work DIR --no-ratchet` dir**; a
  `det_port.py --work` dir has no `sweep.json` (#5811); `--record-ledger` alone does not write `det_sweep_coverage` (#5709).
- **`db2.generate`**: a program reading nullable columns without indicators needs `"null": false` on each, else a generated
  NULL gives -305 and an unjudgeable LGSTSQ link (#5880). A `sql_faults` entry whose SQLCODE has no built-in SQLSTATE raises
  Unsupported ("NOT PROVEN (no coverage line)"): give an explicit `"sqlstate"` (#5880). Scenarios reaching the DSNTIAC hole
  (-532 FK delete, +100 vanished row) cannot be in a Db2 case until modelled (#5765).
- **Case-draw traps.** A `commarea_length` scenario's commarea holds only fields wholly inside the cut (past the cut a field is
  blank in COBOL, set in Java) (#5544). A case-level `"maps"` key makes the COBOL oracle abend ABM0 but the java-facade does
  not check the mapset, so LIT `sendMap` mutants survive (#5552). Harness ASSIGN codegen space-pads the whole target, so a field
  wider than the ASSIGN width (SYSIDO 8 vs SYSID 4) differs from IBM (#5669). Typing an amount into a COMP-2 field exposes
  GnuCOBOL-vs-port MOVE differences: draw amounts a double holds exactly, and read the first DIFFERS before blaming the
  generator (#5703). Generated alphanumeric KSDS keys sort ASCII in GnuCOBOL vs EBCDIC in Java: use `"digits": true` unless
  collation is the point (#5658).
- **A new committed port for program P changes the proof inputs of every committed case listing P in `programs`** (#4188):
  check `evidence.py status` and re-prove them in the same PR (#5611). A model-written port that clamps WRITEQ LENGTH to FROM
  is not X6-faithful: the oracle stops at the refusal, Java that runs on fails the comparison (#5611).
- **A 4th SET TDQUEUE option**: update `at_most_one` in `queues.py`, the `given` lists in `det/cics.py` and
  `equivalence_cics.py`, and the "without ..." message pinned in `test_td_openstatus_translate_5168.py` (#5727).
- **Mutation.** A `-generated` case is a separate mutation row for the same port: give it the hand-proposed scenarios its
  sibling got (#5660). `mutation.py --only` takes another run's DIR (with `mutation.json` `results[].verdict`, else KeyError),
  not ids; use `--ops` to re-judge (#5669, #5861). Re-judge a few survivors after a full `--record` with a filtered
  `mutation.json` for `--only`, then `mutation_scores.py build --rejudged ... --keep-others` (#5660). Ledger mutant ids shift
  when the translator template changes: verdicts carry by (op, before, after) text; after `--record` on regenerated ports carry
  old triage the same way (#5472, #5528). `mutation.py run --record` and `mutation_scores.py retriage` rewrite
  `tests/equivalence/carddemo-tranlist/evidence.json`: `git checkout` it before staging (#5861).
- **Re-proof after a refusal becomes a model** un-hides what lay behind it: re-prove every port whose service file changed,
  not just the target (#5898). `equivalence.py run CASE` takes the bare case name and runs the facade, not the det port;
  `det_port.py run CASE --work DIR` is the proof (`--work` is required, #5972).
- **Det-mutation ledgers drift.** Re-run listed survivor ids with `mutation.py run --only DIR` against the current case before
  writing scenarios (#5921); `mutation_scores.json` equivalent counts drift from the issue text, count from the file (#6022).
  A full run with every mutant killed (687/0) can be wrong: cross-check with a small `--sample` run in a fresh `--work` dir
  (#6024). Use a private `TMPDIR`: a shared /tmp corrupts `mutation.py` baselines (#6165). `mutation_scores.py --rejudged`
  needs identical mutant ids, and any port edit shifts them: refresh with the port edit or not at all (#6053). A survivor in
  code no proof runs is not `unreachable` for that reason alone: code an input of the program reaches is `case-gap` (the
  `survivor-attack` skill). `test_proof_reach` pins the flagged count of the hand-port scores (#6217).
- **After a case change refresh together**: `proof_sweep.py --det-only --db2-only --cases CASE --no-ratchet
  --skip-ledger-check` then `det_coverage_ledger.py update` (`det_sweep_coverage/<case>.json`), and `equivalence.py run
  CASE --record` (`evidence.json`) (#6217). A PR adding a proven det case adds its ledger entry; the det-sweep summary
  lists expected NOT PROVEN cases, the real failure is the `coverage ledger: unexpected` line (#6161). **No mutation
  run or survivor restatement belongs in a PR**: L5 floats (evidence policy §13), the nightly re-measures.
- **Never edit `tests/equivalence/det_sweep_durations.json`** (#8422): the nightly owns it and a case with no entry weighs the median in `proof_sweep.py --shard`; no test or gate fails on it, and an added line conflicts with sibling PRs.
  Until the coverage ledger is updated after a case change, `pr_gates --fast` fails `derived` (#11177).
- **Case-draw traps (2).** A new LINKed-program scenario with no COMMAREA or a stated `commarea_length` fails the java-facade
  side: run `evidence.py prove <case>` before the long mutation run (#6024). A case with run-time-built file names needs
  `install_symbols` incl. `ID`; a KeyError on a dataset name is a file-lineage fix in galaxy_ir, not the case (#5972). A port's
  abendOn-style switch defaulting to INVREQ hides omitted conditions: a fault scenario (ILLOGIC, NOTAUTH) finds it (#6053).
  `equivalence.py run <case> --keep DIR` leaves COBOL oracle traces in `DIR/cobol/scenarios/<name>/`: use them to back an
  `unreachable` claim, and check the RETURN before claiming a branch unreachable (#6032).
  `equivalence.py run CASE --cobol-only --keep DIR` runs the oracle alone and keeps each scenario's ABNDFILE: enough to witness
  an abend-path quirk without building a port (#11057).
- **`det_survey.py` / old-vs-new traps (#11044).** `det_survey.py` defaults to the dispatch style: a same-output proof for
  structured-style code needs `--style structured`, or it cannot fail. It writes ports under `<work>/<corpus>/ports/`, not
  `<work>/ports`. To compare an old tree with a new one run each tree's own `tests/tools` script: they put their own repo
  root first on `sys.path`, so `PYTHONPATH` cannot swap engines.
- **Signed zoned items (#11050).** In GnuCOBOL and the det runtime a read of a signed zoned item can rewrite its sign byte: a
  sync scheme that unpacks only after writes is wrong for a signed view.
- **IMS cases.** `ims_gen_macros` needs a DBDGEN line; a new runtime method needs a `cobolrt_rules.json` entry (#6087). A
  repeated identical approve collides on the PAUTDTL1 key at the fixed clock (I004): only a path writing nothing to IMS can
  repeat. A `STRING ... WITH POINTER` whose pointer is never reset overruns a bounded buffer within a few loop iterations (#6153).
- **`det_port.py check` needs every pinned corpus at its ref:** use a private corpora dir, don't move the shared cache (#6087).
- **A new Java method in a catalogued runtime family** fails `test_cobolrt_rules` until `docs/language_status/cobolrt_rules.json` names it; count that file in the file cap (#6222). **Adding a line to a det port reseeds the 150-mutant sample:** `det_mutation.py check` warns about notes the run no longer matches; resolve `mutation_testing.md` conflicts by regenerating with `mutation_scores.py table` (#6233).
  `progress_report.gather()` in a test reads the translator (~12 s): use `build()` with stubs (#5948).
- **A det failure saying "coverage moved" on cases your PR doesn't touch is main drift:** merge main and take main's `det_sweep_coverage/*.json`; never re-sweep and commit ledgers on the PR branch (conflicts with evidence-refresh) (#6777).
- **`dto_for`'s fallback to the program's own contract is wrong for a LINK:** a LINK area of another size with no DTO travels as bytes, and a translation that "builds whole" can still fail Java-side with `#5053 ... no layout converts`: read `java_failed` in `report.json` (#7009).
- **`test_zuidstck_model_5945` needs every zecs-zecs001 scenario TOD unique in its first 12 hex digits:** re-check after merging main when a sibling PR adds scenarios (#7009).
- **Lowered HLASM programs are EBCDIC by data** (translate tables, `CLI X'..'`): a COBOL -> HLASM boundary needs its inputs in cp037, or both legs agree on a path z/OS never takes (#7009).
- **A forge test must hand `job_sysin` to the forge** (the `sysin` argument of `_plan` in `test_jcl_forged_job_proc.py`),
  or SYSTSIN decks are invisible and `st.parm` stays None (#10096).
- **`churn selfcheck` counts a regenerated committed port (`tests/equivalence/*/port/`) as hand-written,** so a runtime
  signature change that moves ports can read as over the file cap (#10101).
- **An all-case `det_port.py check` can outlast the tool time limit:** pass the affected case names as arguments (#10108).

**Running proofs**
- `equivalence.py run` takes `--keep DIR`, not `--work` (check `--help` before queuing for a slot). With no committed port
  it ends `refuted`: time det ports with `det_port.py run --translate-only`, then `--port DIR/CASE/port` (#9988, #10001).
- `det_port.py run` takes program case dirs under `tests/equivalence/` only; a job step name raises FileNotFoundError (#9088).
- Behind main, `det_port.py check --base-ref $(git merge-base HEAD origin/main)`, or sibling merges read as your moves (#10154).
- FILLER-only differences show as `outputs.<DD>.filler_differs` in the step report; raw byte equality hides them (#9396).
- A step the chain never reached is absent from `report.json` steps: derive "ran" from the case's steps minus
  `ibm_stop.not_reached` (#9081). `//STEP.PROCSTEP.DD` overrides are not in `galaxy_ir.job_dds`; `job_flow` files them
  under the PROC step name.
- A change to what the golden manifest carries must reach `_run_ports` (project, prove-mutant) and `_export_case` (#8283).
- Before speeding up a step in `tests/tools/equivalence*.py`, check `evidence.HARNESS`: an edit there stales proof
  records and mutation scores (#9992). Any byte of `tests/equivalence/ims/ggdli.c`, a comment included, stales IMS
  records (#10011).
- A conflicted `case.json` is rebuilt with `json.dumps(obj, indent=2, ensure_ascii=True) + "\n"`, which round-trips the
  committed file, not hand-merged (#7140).
- A new family-U entry in `infeasible_outcomes` also goes in the pinned set of
  `tests/cobol_mainframe/test_zecs_ttl_path_6839.py` (#9996).

**Runtime and spec**
- A new method in a catalogued `cobolrt` family file (`DetFiles.java` plumbing included) or in the batch forge's
  `_RUNTIME` classes needs its rules / visibility entry: run `python tests/tools/cobolrt_api.py generate`,
  `test_cobolrt_api.py` and `test_cobolrt_rules.py`. Grepping tests for the forge's name does not select them
  (#7035, #10053, #10132).
- Dropping a `required(...)` group from a CICS command spec raises KeyError in `equivalence_cics.py` `_rule`: grep
  `_rule(key, "required"` first (#7137).
- Offline Maven: surefire 3.1.2 is cached (3.2.x fails to resolve); compiler plugin 3.1 needs
  `maven.compiler.source` / `target`, not `release` (#8284).

**Oracle and fixtures**
- GnuCOBOL does not reset SORT-RETURN after a good sort and ignores a 16: measure before modelling IBM's register (#7018).
- cobc: REDEFINES directly follows its base item; `SD` is a reserved word; `FUNCTION ORD` is a det-port hole (compare with
  a hex literal) (#8668). An underscore in PROGRAM-ID silently drops data types in the det parser (#8929).
- Keep a second runtime copy of an oracle model honest with a row-for-row parity test over one scenario list (C driver +
  Java probe). Agreement between twins built from one unquoted description is not evidence about IBM: quote the manual
  before writing expected output (#9668, #10049). IBM IMS manuals are on the owner's box as text in
  `/home/joe/gitgalaxy/ibm-manuals/` (lines wrap: collapse whitespace before grep).
- A `ggdli.c` struct or stack change can expose an uninitialised read: compile with
  `cobc -A -ftrivial-auto-var-init=pattern` to make it repeatable (#10080).
- Don't change the arguments of a `tests/equivalence/ims/ggdli.c` entry point: hand-written COBOL in `test_det_dli.py`
  calls them directly. Add a new entry instead (#12333).
- A fixture JSON in `tests/equivalence/jcl/*/` with a `scenarios` key is read by `capability_ledger.jcl_answer_sets` and
  needs `given`; non-engine cases use another key, and new answer kinds go inside `scenarios` with a marker key
  (#8847, #8851). Never `mv expected.txt` in `tests/equivalence/vsam/fixture/`: RRDLVL's file lives there (#8849).
- COTRTLIC: filter-not-OK, filter-changed with a selection and count-failed leave WS-INFO-MSG blank at 2500 (X8): spend no
  scenarios there; PF10 / PF7 with an unchanged `U` row meets `WS-RETURN-MSG-OFF false` with no input error (#6560).
## Lessons (inbox, 2026-12)

**Runtime and `check`**
- Adding a generated runtime class makes `det_port.py check` mark every port without it CHANGED although no translated
  file differs: read the file names in its log before planning a re-proof (#10502). A `check` takes over 9 minutes per
  style: start it with `tests/tools/box/bg-job.sh` (#10728).
- Keep new `cobolrt` helpers package-private: a new public member fails `test_cobolrt_api.py` (#10521). A comment saying
  `register <ID>` fails `test_cobolrt_rules.py` unless a rule of that file's family carries the ID (#10577).
- Write a new placeholder in a Java template as a comment (`/*{name}*/`): `tests/tools/cobolrt_api.py` parses batch
  forge templates with only `{pkg}` filled (#10546). On a `git archive` export, `git init && git add -A -f` before
  `test_cobolrt_api.py`, else 1 false failure and 2 errors (#10548).
- A forge change that adds a JCL job kind keeps this invariant: a ported SORT service imports `CobolRecords`, which only
  an estate with COBOL skeletons emits (`test_batch_sort_estate_4268.py`) (#10507). A `run_forged` test on a one-JCL
  estate needs `utility_jobs`, or it fails with `KeyError: ('base_pkg', 'batch')` (#10820).
- A new forge TODO text needs a category in `cobol_to_java_worklist.py`. A new ASSUMED register entry needs a z/OS probe
  or a reason in `NOT_PROBED_IDS` (`tests/tools/test_zos_probes.py`; `pr_gates --fast` may not select it) (#10514, #10775).
- `cobc -x` refuses `PROCEDURE DIVISION USING` on a main program, so a z/OS probe of that shape records
  `oracle_expected ["rc=1"]` (#12751).
- To compile-check generated batch jobs run `gitgalaxy cobol refractor` with `--scan` or `--galaxy-db`; without one no JobConfig
  class is emitted and `mvn compile` still passes (#10528).

- `cobolrt_api.py generate` leaves a new member internal: one that emitter code calls needs `--promote-used` (#11149). A
  new `cobolrt` method changes `Cobol.java` in every port, so `check` lists nearly all: re-prove those with a Service diff
  (#11097).
- The `summary` counts in `cobolrt_api.json` can merge without a conflict and still be wrong when two PRs each add a
  member: run `python tests/tools/cobolrt_api.py --check` after merging main (#11205).
- A root `cobolrt/*.java` must not import `cobolrt/le/`: tests javac the root classes alone or with only part of `le/`
  (`test_cobolrt.py`). `le/` importing the root is safe (#11161).
- `res.stats["lift_reasons"]` is absent when nothing lifts: read it with `.get` (#11097).
- A `fact_crosscheck_ledger.json` id covers the whole refusal text: rewording what the translator refuses makes a new id and
  `update` drops the old cause. `assign` it again and run `test_fact_crosscheck.py` (#11169).

**JCL, IDCAMS and Db2 harness**
- `Idcams.main` keeps its DD map across `STEP` lines (only `RESET` clears it): override earlier DDs with `DUMMY`.
  Separate JCL steps are separate IDCAMS runs, and a DD's cluster is defined in an earlier step (#10512, #10534).
- A step model for a utility reading an in-stream DD needs the DD in `job_flow._CONTROL_DDS`; hand-written-fact tests
  pass without it, so add one test through a real scan (#10514).
- A new alternate-index, path or BLDINDEX refusal needs a `CASES` row in `test_idcams_aix_refusals_8881.py` (#10521,
  #10534). IDCAMS reads SYSIN to column 72: a long one-line test deck fails as an unbalanced parenthesis (#10521).
- `equivalence_db2._clp` treats an `SQLnnnnN` line as failure, including EXPORT's success `SQL3105N`: call it with
  `check=False` and look for that code (#10793).
- `s2_job_proofs.py --case NAME --write` replaces only that case's row in the record. S-ladder work: the
  `system-ladder-slice` skill (#10523, #10793).

**Survivors and CI**
- Batch and CALL proofs write `proof/coverage.json`, CICS proofs `proof/cobol/coverage.json`: code that reads a proof's
  coverage file must handle both (#12669).
- A stricter harness does not re-judge stated survivor claims: re-judge them in the same PR with
  `mutation.py run CASE --only DIR --port <det port>`. Mutant `proof/report.md` files hold NUL bytes: use `grep -a`
  (#10553).
- `evidence.py prove` proves the case's committed port, not the det port: a new fault can pass the det sweep and still fail
  the committed port. A failed prove writes a not-proven `evidence.json`: restore it before the next run (#11884).
- `equivalence.py run` on a case with no committed port compares an empty skeleton and reports false differences: use
  `det_port.py run CASE --work DIR` (#11730, #11881).
- `det_port.py check` and `run` translate typed groups by default (#10822), in dispatch style: a change that shows
  only in structured style needs `check --style structured` and `run CASES --style structured`. `check` exits 1 when
  ports move: read its `re-prove:` line (#11803, #11861, #11908, #12028, #12270).
- Any edit to a case directory stales its `det_sweep_coverage/<case>.json`: refresh it in the same commit. For a Db2 case:
  `proof_sweep.py --det-only --db2-only --cases CASE --no-ratchet --skip-ledger-check --work DIR`, then
  `det_coverage_ledger.py update DIR` (#12083).
- A new det-port `evidence.json` for a `carddemo-*` case with no committed port needs a `MUTATION_UNREVIEWED` entry in
  `tests/tools/test_estate_evidence.py` (#12058).
- A proof covers only the events the harness records: run an edited-copy control per command family before claiming one
  (#11848, #11852).
- A red `det` where many cases say `no result (its shard did not report)` is a failed shard: read that shard's
  annotations first (they can say INFRASTRUCTURE while the shepherd digest says "real") (#10577).
- A refusal hole reads `CALL ` plus its message and `refusal_map.json` matches it: a sibling refusal message starts with
  the program name (#11253). A batch unit takes `SET p TO ADDRESS OF x` only if it registers a `CEEHDLR` handler; a
  GnuCOBOL oracle run drops those lines (#11253).
- A COBOL item named `T` becomes a Java field `t` that shadows package `t` (javac: cannot find symbol `t.cobolrt`) in a det
  Java test (#11283).
- `det_survey`'s translated count does not show a port builds: after un-refusing a program, compile the main service with
  its `r.extra` sources and `CobolRef` (#11294).
- Lifting a refusal: run every test that names the statement; an old "this is a hole" assertion can sit in an unrelated
  file (#11313). To see why an item stays bytes, wrap `gen.Gen.violate` in a script running
  `det_port.py run --translate-only` with `GITGALAXY_EQUIV_CACHE=off` (#11317).
- A new fault case also runs against the hand port (`equivalence.py run CASE`, not only det); `--record` can write
  `not-proven`, so read the verdict: `pr_gates` skips the E2E tests (`EQUIVALENCE_E2E=1`) that catch it (#11258).

**Translator and idiomatic passes**
- `Field.binary(s, off, DIGITS, ...)` takes a digit count, not a byte length, and never bounds-checks: a
  declaration edit is invisible where the field is unread, and 4 to 5 digits doubles storage from 2 to 4 bytes (check what
  it overlaps). Only an arraycopy needs a bounds check. `native_=true` is COMP-5: byte order changes as well as
  truncation, so it is no "untruncated view" of a COMP item (#11685, #11890, #12241).
- `plain_*` idiomatic passes are textual over the service class: add a helper with `idiomatic._add_helper` (before the
  last top-level closing brace) (#11690).
- A lifted item used as two operands of one command is packed once. Pack helpers are emitted before the command methods:
  a test slicing the adapter cuts on the class text (#11715).
- `det/program.py` runs `idioms` before the `--idiomatic` passes, so a MOVE is still `Cobol.move(..)` there and proof
  output shows `putRaw`, not what `house_idioms.py` sees. `java_spot.py` proves only `--typed`: prove a byte-field
  `Cobol.move` rewrite also with `det_port.py run CASES --style structured --no-typed --idiomatic` (#11748, #12079).
- A text pass in `det/idiomatic.py` reads `name(` as a call, and `this::name` hides it: emit a lambda, and prove with and
  without `--idiomatic` (#11761).
- A statement handler that only reads an operand evaluates it under `Gen.reading()`, and a command module reads a typed
  item with `Gen.operand`, not `Gen.field_expr`: otherwise the group counts as written (a lift violation) and loses its
  typed numbers (#11827, #12028).
- An item of a REDEFINES 01 record has `record` = that redefining 01: compare `Gen.base_record(it)` to test shared
  storage (#11861).
- A group can be demoted by several statements: collect every demoting frame per item before planning a slice from one
  `Gen.violate` stack, or the fix moves nothing (#11810).
- A demotion probe lists read-only operands too (RIDFLD, FROM), not only what a command writes; `det_port.py check` then
  finds fewer surprises (#11943).
- `Stmt.text` (`det/stmt.py`) stops before EVALUATE's WHEN conditions: a pass that accounts for every mention also walks
  `s.whens` (#11888).
- A typed `PIC 9` item cannot stay typed across data read from a file or container: the pack rewrites bytes no source
  proves are digits (#11896).
- A constant-length `.ref(..)` view is alphanumeric whatever its base is, so an idiomatic byte rewrite may take it even
  when the base has no byte width (`_ref_info`) (#11902).
- Before widening a rewrite pass, run its "keeps the runtime" test rows: a row that now rewrites moves to the rewrite
  table with a byte comparison in the Java harness. A "kept" test of a numeric-edited move passes for the wrong reason when
  the declared width differs from the PICTURE's length (#11902, #12027).
- `Field.zoned(..., signed=false, ..., signSeparate=true)` has no sign byte: a text pass reading the constructor flags
  ANDs them (#11906).
- Test a text pass against real translated Java, not only short fixtures: emitted spellings include package-qualified
  `DetDli`, `CobolRef<String>.get()` and the two-argument `compareText(a, b)` for function results, which a pass matching
  `compareText(a, b, CS)` silently skips (#11898, #11956).
- `promote_single_paragraph_locals` drops a lifted item's PIC comment: a pass that needs widths collects them first
  (#11949).
- A pass that moves statements into a new method can change later passes that ask which method uses a field
  (`idiomatic.promote_single_paragraph_locals`): compare the Java with the switch off and on, not only the proofs
  (#12876).
- An idiomatic rewrite that emits a call to a member marked internal in `docs/language_status/cobolrt_api.json` marks it
  public and updates the summary counts; `test_det_idiomatic*` alone does not catch it (#12149).
- `det/sql.py` translates EXEC SQL only when the project holds its generated `repository/db2/*Repository.java`: a probe
  without them shows every statement as a hole and no demotion (#11900).
- In a det proof test, a helper emitting `MOVE ... .` with a period cannot stand inside IF / PERFORM: the structure
  changes and a refusal test can pass for the wrong reason (#11952).
- A word scan of a COBOL body for a reserved word also sees `EXEC SQL` column names (GenApp has a column ADDRESS)
  (#11892).
- The COBOL reader gives a non-OCCURS item `occurs == 1`: test for a table with `occurs > 1 or occurs_min is not None`.
  Generated COBOL input past column 72 is lost silently, so a one-line `EXEC CICS` drops its `RIDFLD` (#11720, #11724).
- `link_readonly._Callee.writes` returns None for the whole callee when a written area has `OCCURS DEPENDING ON`, and
  nothing says why: check for one before instrumenting the statement readers (#12034).
- A LINK / XCTL LENGTH longer than its COMMAREA lets another program reach the items after it: new typed lifting leaves
  them as bytes (#11818).
- `DetCics.padded` pads with spaces past an item's length (it does not read the following storage), and `DetMq` takes a
  field's bytes and offset and ignores its length (#11818, #12089).
- Before building a flow-analysis feature for typing, patch the refusal away in a scratch copy and run
  `det_typed_report.py`: newly reachable proofs often type nothing. To see what an idiomatic checklist line still covers,
  `java_spot.py --translate-only` every case (about 10 min, `--jobs 3`) and count the calls left in `*Service.java`
  (#12145, #12156).
- `--idiomatic` with `--typed` lifts items such as SQLCODE to `long`: a move tally from default-profile ports does not
  describe it. `det_typed_report.py` from an exported tree silently skips crucible cases unless the three
  `*_CRUCIBLE_PATH` variables are set: compare `programs_counted` before reading a delta (#12018, #12111, #12151).
- `res.stats["lift_reasons"]` lists the items that stay typed / lifted, not the demoted ones (#11908).
- `java_spot`'s `runtime_calls_per_100_loc` does not count `Cobol.move`: count the emitted statements. A runtime method
  name in an emitter string counts as a use for `test_cobolrt_api.py` (#11898).

**CICS, MQ, DL/I and the runtime**
- An MQ verb added to `standards/mq.py` `CALLS` needs both facades (`BatchMq`, `DetMq`), each `REASONS` code declared in
  `det/copy/CMQV.cpy` and a `cobolrt_rules.json` entry per runtime method: count those files before planning a slice. A
  CMQV edit moves every port copying it (run `det_port.py check`, re-prove) and adds BINARY items to those estates
  (`feature_inventory.py --all-burned --write`); `pr_gates --ratchets` misses that, CI ground-truth catches it (#11699,
  #11707, #11812).
- A new method in a `cobolrt` file fails `test_cobolrt_rules.py` unless the rule catalogue names it (#11699).
- `cobolrt_api.py generate` also rewrites unrelated `evidence` lists: splice only your entries into the committed file,
  and bump the summary counts for a hand-spliced entry (`test_cobolrt_api.py`) (#11843, #12111).
- A runtime method that replaces a byte-form read accepts every input `Field.ref` accepts (reference-modification length 0
  included); only the proofs catch a stricter one. A `cobolrt` change makes `det_port.py check` list every port: the ports
  whose generated code changed are the `CHANGED` lines naming more than `Field.java` (#12091, #12241).
- A `cobolrt` file is copied into the ports, so `check` lists nearly all of them after a `DetFiles.java` edit. When only
  a runtime class's behaviour changed, narrow the re-proof to the ports that construct that class (#12554).
- The oracle's fault injector does not perform an OPEN injected with status 00 (`tests/equivalence/faults/ggfault.c`):
  the det runtime must leave the file closed too, or a later OPEN or CLOSE answers differently (#12554).
- A runtime change to a file operation can stale the case's `det_sweep_coverage` ledger (`pr_gates --fast` `derived`
  names the fix). A hand-port edit makes the case's recorded mutation run stale, which moves the flagged-survivor pin in
  `test_proof_reach.py`: run it (#11730, #12237).
- `Storage.of(byte[])` copies its array (copy writes back from `storage.bytes`). The hand ports under `det/cobolrt/le/`
  compare some record bytes with Java char literals: check the record charset is not EBCDIC before comparing a typed rewrite
  against one (#11769, #11848).
- `test_det_translate.py` stubs (`_RbaCics`, also in the abend-injection test) override `Cics.field(text)`: add no
  parameter to `field`, and keep a changed receiver naming calling `self.field` underneath (#11706, #11777).
- det CICS family mixins (e.g. `FileControlCommands`) are unit-tested as bare instances with stubbed helpers
  (`tests/cics_crucible/test_file_update_events_det_7956.py`): a new `self.<helper>` call needs the stub, and a new `Gen`
  attribute read in a CICS arm needs `getattr(..., None)` for the stub `G`. Changing what a verb emits breaks exact-output
  pins in `test_det_translate.py` and `test_equivalence_cics_fileupdates.py` (#11731, #11875, #12245).
- The CICS operand-form audit (`test_det_cics_operand_forms_8058.py`) counts `ref` / `field` call sites in the source and
  keys them by method name: a new, rewritten or renamed operand site needs an `AUDITED` entry and a row in
  `docs/language_status/cics_operand_types.md`. It misses a call through a variable holding `read_field` / `into_field`:
  write both calls out (#11706, #11818, #11875, #11888, #11908).
- A CICS translation test or measurement stub needs `runTask(CicsTask task)`, else every `EXEC CICS` is a hole or
  DFHEIBLK is not loaded and every EIBRESP rule reads as having no effect (#11818, #11842).
- A new CICS event kind needs its own branch in `compare_events` (an unknown kind compares equal): check with a mutant
  that changes only that output (#12006).
- In a Java proof, don't put a reference to an overloaded method in one arm of a conditional (javac fails or crashes):
  assign the lambda in an `if` (#11989).
- A hand-written Java target testing the COMMAREA length uses the EIBCALEN the oracle gives (`calen % 10_000`), not
  `binding.calen()`; only generated cases with long rows show the difference (#11811).
- A det-port sweep scenario name is at most 41 characters (#11899).

**Proofs, cases and harness**
- `det_port.py check` can move ports outside your program: plan proof time from its `re-prove:` line (#12016).
- A `GITGALAXY_DET_PROTO` proof is evidence only if the proved port differs from the switch-off one: run
  `det_port.py check` first (#11742).
- No CI sweep proves the `structured` style: a change to it runs `proof_sweep.py --det-only --java-like --no-ratchet`.
  The profile has known failures, so compare the failing set with the switch off (#11799).
- `java_spot` can be red or BROKEN on main: rerun the failing cases with main's version of your pass (or from a
  `git archive origin/main` export) and compare each `proof.log` `events equal` line before calling it yours (#11929,
  #12044).
- A changed-case list built from directory names can hold non-cases (`java_spot` shows `error: no summary row` on every
  row): filter with `equivalence.load_case` (#12105).
- A before-change engine copied outside the repo translates only the cases whose corpora it finds (`det_port.compare`
  reports the rest as `new`): export `LANGUAGE_CRUCIBLE_PATH`, `CICS_CRUCIBLE_PATH` and `ESTATE_CRUCIBLE_PATH` (#11790).
- Editing a case (notes included) or adding a scenario stales its det coverage ledger and can break a scenario-count or
  scenario-list pin (`test_ladder_ledgers_7589.py`): re-run the sweep and the case's tests (#11702, #11765, #12168).
- Before writing a case for a program no JCL runs, check the port has no "no repository for this file" hole: a KSDS no job
  binds gets no entity or repository (#11691).
- An MQ CALL resets RETURN-CODE (`MOVE 4 TO RETURN-CODE` before MQCLOSE / MQDISC ends RC 0): read the whole program
  before writing a case's expected return code (#11699).
- `try` on `carddemo-cbstm03a` is refused if the inputs add a card: its COBOL card table is full (#11705).
- A blank message `format` in an MQ scenario separates the reply's `MQMD-FORMAT` store, which `MQSTR` hides. A
  browse-refused script opens with BROWSE and input, or the open error hides the refusal; a batch script ends a unit of work
  with BACK / CMIT, not `UOW()` (#11792, #11795).
- `FAULT_VERBS` in `tests/tools/equivalence_mq.py` has no MQCONN / MQCONNX: a case cannot plan a failing connect
  (#11813).
- A negative control on a length check can be vacuous: if the program touches a field past `commarea_length` before the
  check, the case is judged only to that reference (register X23). Check the control fails (#11806).
- A job step composed from a case inherits every case key: drop a key only the single-case proof models in
  `equivalence_job.load_steps` (#12038).
- A check walking only one side's field names passes extra entries on the other: test an over-long table, not only a
  short one (#12041).
- DL/I fault planning: a planned status drops the hold position (a DLET reached only after it never reads its segment); an
  empty fault `sysin` / `parm` is dropped on the Java side only (use one blank); a CHKP drops database position, so frequency
  `0000 ` rereads the first root until a planned status ends the loop (#12078).
  So an attack input that checkpoints after every summary while keeping one loops forever in both COBOL and Java,
  and reads as `port-differs` (#12913).
- Every `run["outputs"]` entry in `equivalence.py` needs `equal`, `records` and `diffs`: the report writers read them
  only when a run differs, so a passing proof hides the crash (a mutation `error`, "no report (exit 1)") (#12869).
- A blank card in a batch fault run is `"\n"`, not `""` (the empty string gives Java the case's base SYSIN)
  (#11903).
- An injected RETRIEVE LENGERR delivers no data (over-long start data raises a real one). A second authorization for one
  account in a COPAUA0C run fails on a duplicate detail key under the fixed clock (#12089).
- An injected RETURN fault does not fire on a RETURN without RESP; a `link_entry` scenario is refused when the run's
  RETURN names a TRANSID or COMMAREA (#11971, #12237).
- IBM MQ reference pages are readable with `curl -L "https://www.ibm.com/docs/en/ibm-mq/10.0.x?topic=<topic>"` (e.g.
  `calls-mqctl-control-callbacks`): check a fetch agent's summary of a reason code against the page (#11804).
- A new register entry needs `tests/tools/change_classifier.py --write` (`docs_read_by_tests.txt`), or the `derived`
  gate fails (#11804).
- An equivalence harness step runs under `ulimit -f` (4 GiB by default, `STEP_FILE_LIMIT_KB` in
  `tests/tools/equivalence_common.py`): a very large output is silently truncated and shows as exit 153 (#12417).
- `equivalence.py run --case-file` accepts absolute dataset input paths. Batch outputs land at `<keep>/cobol/<DD>.out`,
  CICS post-task files at `<keep>/cobol/scenarios/<sc>/files/<DSN>` (#11538). `run --keep` needs a fresh directory,
  else `FileExistsError` (#12405).
- `proof_sweep.py --cases` takes one comma-separated list, not repeated or space-separated names (#11753).
- In a composite (`segments`) case the top-level keys of `shape` are the parts, not the DTO's properties: test
  membership with `_leaves(shape)` (#11954).
- `equivalence_cics_compare._same` treats null as an empty string. Where the Java value is all the caller gets back,
  test for null itself (#12050).
- cobolrt `Field.java` must compile with the storage classes alone (`tests/cobol_mainframe/test_ims_tm_i7.py`): no
  Codec or CobolProfile reference. `pr_gates --ratchets` does not run that test (#12241).
- `db2 update db cfg ... immediate` needs a connection to that database, else the value stays pending while it is
  active (#12257). A case that fails only beside others may share a resource it never locked: check which database
  each process's `_clp` uses before blaming load (#12257).
- A measuring tool that forges from `load_galaxy_ir` must set `ir.source_root`, or it reports refusals the production
  path does not have (#12282).
- An in-stream `xxxxCNTL` deck is in `job_sysin` only, not in the step's `job_dds`: look it up in the batch forge's
  sysin map (#12373).
- IDCAMS job-step inputs are fixed-block bytes (no newlines) and other steps take text lines, so a shared input needs
  both files. The IDCAMS model orders KSDS keys as ASCII (register D1): use keys that order the same in EBCDIC (#12405).
- A job case with `restart` counts skipped steps as proven, and `s2_job_proofs.py` reads it so, though a skipped step's
  program is not compared in that run (#12461). Its `restart` must carry the JCL's checkid when the JCL states one, or
  the step reads as proven (#12471).
- **Editing a committed hand port stales `docs/language_status/mutation_scores.json`:** re-run
  `tests/tools/mutation.py run CASE --work DIR`, then `tests/tools/mutation_scores.py build --runs DIR --commit SHA
  --keep-others --triage docs/language_status/mutation_scores.json` (the triage keeps the verdicts) (#12619).
  `mutation.py run CASE --work DIR --record` records in one step: without `--sample` it runs every mutant and rewrites
  the mutation section of the case's `evidence.json`; a re-keyed mutant loses its verdict. The same edit also stales
  `det_sweep_coverage/<case>.json` (#12858).
- Don't import `cobolrt` into a hand port: the harness then copies the det runtime in and screen outputs differ. A helper
  that ports share belongs in `CicsTask` (#12858).
