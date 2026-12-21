---
name: ladder-slice
description: Land one evidence-ladder slice (#6072) -- lift burned programs L2->L3 (every live paragraph run) or L3->L4 (every net branch outcome taken, or a reviewed infeasible outcome) by adding equivalence scenarios. Plan with GitGalaxy itself as the scanner (galaxyscope on the program: paragraph PERFORM graph, complexity), check the slice's premise against live ledgers and open PRs, list the real gaps the way CI measures them, then the scenario / infeasible / refresh / pin-test loop and the known oracle refusals and harness limits so a run does not rediscover them. Use for any #6072 slice, "ladder climb", "L2->L3", "L3->L4", "branch coverage for PROGRAM", "infeasible outcome", or a worker brief that names #6072.
---

A ladder slice adds scenarios to a program's equivalence case (`tests/equivalence/<case>/case.json`) until the det
sweep runs every live paragraph (L3) and every net branch outcome (L4), or states, with its reason, the outcomes no
input can reach (`tests/equivalence/infeasible_outcomes/<case>.json`, one file per case, #4602). Levels and bars: `tests/tools/evidence_report.py`.
Burned estates only; evidence levels, never "proven"; the oracle is GnuCOBOL + IBM documentation
(`.claude/rules/mainframe-evidence-policy.md`). Written from 33 ladder runs on 2026-10-22/23 (churn-runs/6072-*).

## 0. Environment

```sh
PY=/srv/storage_16tb/projects/gitgalaxy/venvs/selfscan/bin/python   # full + translator extras (tree-sitter-language-pack)
eval "$($PY tests/tools/equivalence_env.py --shell)"; $PY tests/tools/equivalence_env.py --check   # JDK 17, corpora, pins
```
Heavy runs (sweeps, Db2) go through `tests/tools/box/heavy-run.sh` (it needs `python` on PATH: put `$(dirname $PY)` first).
A venv without tree-sitter-language-pack gives a FALSE "not proven" -- `--check` first.

## 1. Premise check (before any plan) -- a third of stale items were already done

- `gh pr list -R squid-protocol/gitgalaxy --state all --search "6072 PROGRAM"` and the issue's latest comments: is
  the program already lifted, or in an open PR? Then stop and report "premise false" -- no PR.
- **Stay in your labelled estate** (#7497). The task's `[ladder:<estate>]` tag (`<estate>/<family>` for cics-crucible)
  bounds the slice. If nothing is left to land there, stop and report why: no PR, and never move into another estate
  or family (another slice may be working it; the next measure queues it).
- The coverage you plan from must be today's: `det_sweep_coverage/<case>.json` `measured_at`, not the issue text
  (the issue's numbers are a snapshot).
- Infeasible entries are one file per case (`tests/equivalence/infeasible_outcomes/<case>.json`): if another live
  run's plan lists your case's file, keep your slice to scenarios, or say in the plan that you need it (the gate holds
  overlapping plans).

## 2. Plan with GitGalaxy as the scanner

Scan the program with the product itself before reading the source by hand -- it gives the paragraph graph in a second:

```sh
mkdir -p $SCRATCH/scan/src && cp .mainframe_corpora/<estate>/<path>/PROGRAM.cbl $SCRATCH/scan/src/
$PY -m gitgalaxy.galaxyscope $SCRATCH/scan/src --db-only --output $SCRATCH/scan/out
sqlite3 -readonly $SCRATCH/scan/out/src_galaxy_master.db \
  "SELECT func_name, start_line, loc, complexity, calls_out_to, transfers_to FROM function_data ORDER BY start_line"
```
`func_name` = paragraph, `calls_out_to` = its PERFORM targets, `transfers_to` = GO TO / XCTL / LINK. Use it to:
- trace the PERFORM path from the entry paragraph to each uncovered paragraph (which scenario input steers there);
- size the slice: high-`complexity` paragraphs with many open outcomes are their own slice;
- spot paragraphs nothing PERFORMs (likely dead / after-transfer: cobol_coverage already sets true dead code apart).
Say in the plan what the scan showed. If the scan is wrong about a COBOL construct, that is an engine bug: file it.

## 3. The gaps, measured the way CI measures

`tests/tools/ladder_gaps.py CASE|PROGRAM...` prints each uncovered paragraph / branch outcome with file:line,
condition, arm, PERFORM path and existing infeasible entries (`--json` for `ladder-gaps/1`; `--sweep DIR` reads a
`proof_sweep --det-only` work dir, else the fresh ledger entry; `--no-scan` skips galaxyscope). With no fresh
measurement it prints the `heavy-run.sh ... proof_sweep.py --det-only` command to run first. By hand, the same numbers:
```sh
$PY tests/tools/proof_sweep.py --work $SCRATCH/sw --det-only --cases CASE --faults all   # CI's numbers (SQL-fault tasks count)
$PY tests/tools/proof_blockers.py --sweep $SCRATCH/sw --branches ...                       # what is open
$PY tests/tools/equivalence.py run CASE --keep $SCRATCH/k   # then $SCRATCH/k/coverage.json (not k/cobol/): branches.uncovered
```
Plain `equivalence.py run` leaves out the SQL-fault tasks (lgapdb01 read 6/7 there vs 7/7 in the sweep): never take
before/after numbers from it. `det_port.py run` does not write the ledger.
Known traps: `ladder_gaps.py` crashes on a paragraph entry from a copybook (`NAME:None`, no source line; `_split_outcome` does `int(line)`, #6364); `ladder_refresh.py`'s test `test_burned_generated_inputs_need_no_class_1_or_3_cause` can fail in a worktree with `LayoutError` (`COPY CIPAUSMY` unresolved, PAUDBLOD.CBL; uninvestigated, #6377); a bare `cics_crucible.py --ci` takes over 2 min, so run it through `heavy-run.sh` in the background (#6348).

## 4. Close each gap

- **Ask the solver first** (`tests/tools/branch_solver.py`, #4175; z3 is the `solver` extra: `pip install -e .[solver]`).
  It walks the det reading of the program, so it costs seconds, not a proof:
  - `branch_solver.py reach CASE LINE:OUTCOME --inputs` -- `witness`: the values that take the arm, already in the
    scenario input format (COMMAREA fields, AID, RECEIVE MAP fields). Start the scenario from them; the oracle still
    decides. `confirmed`: no input of the program reaches it -- go to the infeasible entry instead of hunting inputs.
  - Before writing an infeasible entry, `branch_solver.py check CASE`: a `confirmed` claim rests on the program alone
    (say so in the reason: "branch_solver confirms"); a `witness` on a family C claim means the reason is wrong or
    rests on callers / IBM (family G / R) -- re-read it before writing it. `inconclusive` names what the walk could not
    follow (ALTER, NEXT SENTENCE, an EVALUATE whose arms it cannot name).
  - RESP-driven arms: the input carries the `faults` plan (command, resource, NOTFND / IOERR / ...) the solver chose
    among the conditions the harness can plan (`equivalence_cics_faults.py`); an arm that needs an unplannable
    response says so in `why` (#6271). Each fault is `nth: 1`: raise it when the command runs earlier in the task.
  - Many gaps at once: `strengthen.py run CASE --work DIR --no-mutation --backend-command "python
    tests/tools/branch_solver.py backend CASE {prompt_file}"` -- the solver answers strengthen's prompt instead of a
    model, and the oracle proves each input alone (no model tokens spent).
  - What it does not model shows as `witness`, never as `confirmed`: STRING results, a plain `PERFORM UNTIL` counter's
    bounds, caller context, IBM response sets, Db2 data. A witness is a lead, not a refutation.
- **Scenario first.** Add the input that reaches the arm. Before you add a fault, check nothing downstream resets the
  return code on the path you want measured (a later CLOSE-PCURSOR reset it once: a $1.67 run covered nothing).
- **Oracle refusals look like gaps** (X6, X8, X23, `bounds_refused`): read the refusal before calling a branch
  unreachable. Known workarounds: restate a refused ENTER input under PF7/PF8 (COCRDLIC line 518); set
  `commarea_length` for short-COMMAREA arms; invalid COMP-3 bytes via the `hex` input rule (`equivalence_inputs.py`).
- **Harness limits** (#6271 -- don't rediscover, cite it): abend injection, failing SEND MAP / RECEIVE MAP / RETURN /
  SYNCPOINT, DELAY faults, CEEDAYS. (A WRITEQ past FROM is padded, X6, #6573: no task is judged up to it.) Leave those outcomes open, cite #6271, move on.
- **Infeasible outcomes**: only when no input can reach it (data-flow fact), each with its reason. WRITE THE ENTRY
  INTO THE FILE AS SOON AS YOU HAVE THE REASON -- reasons kept only in context were lost to a summary (0448Z). A
  scenario that reaches a stated outcome refutes it. Write and list entries with
  `tests/tools/infeasible_outcomes.py add CASE (--line N --arm OUTCOME | --paragraph NAME) --family G|C|R --reason WHY`
  and `show [CASE ...]` (PR #6279, merged: one file per case, paragraph entries kind `PARAGRAPH`), then run
  `branch_solver.py check CASE` on the entries you add. CBPAUP0C `6000-EXIT` has been rediscovered 5+ times: check the
  infeasible entries first (`ladder_gaps.py` lists them).
- **Owner holds**: BANKDATA held (PR #5958). CRECUST is back in the ladder (owner 2026-10-27: its CEEDAYS slack is
  blank, register L1, CRECUST only; any other CEEDAYS overrun stays refused). EPSMPMT's `**` / ANNUITY are IEEE
  binary64 (owner 2026-10-27, register C6, #5867): its callers mortgage-csmrt / mortgage-cmort are L3; EPSMPMT itself is
  L1, held on an oracle stand-in for that binary64 and the owner's word on its COMP-1 rate (GnuCOBOL binary32, det HFP).

## 5. Refresh chain (after every edit AND after every `git merge origin/main`)

`tests/tools/ladder_refresh.py CASE...` runs steps 1-3 below as one command and prints the before/after paragraph and
net-branch table for the PR body (`--dry-run` lists the chain, `--work DIR`, `--help` shows how to leave out the pin tests; burned estates only; the
ledger is updated only if every case proved). Its "before" column reads the working-tree ledger: take before numbers from `git show origin/main:tests/equivalence/det_sweep_coverage/<case>.json` (#6292). Run it again after every `git merge origin/main`. By hand, in order:
1. `proof_sweep.py --det-only --cases CASE --faults all --work DIR`, then `det_coverage_ledger.py update DIR`
   (update takes a proof_sweep work dir, not a det_port run).
2. `evidence.py prove KEY` when the case has an evidence record -- a missed re-prove is the most common CI send-back
   (`test_every_committed_record_is_current`).
3. Pin tests that name the case or program: `grep -rln "CASE\|PROGRAM" tests/ --include=test_*.py` -- e.g.
   `test_carddemo_copaus1c_5233.py` pins scenario lists and fault counts (grep BEFORE adding scenarios to an existing case, #6273); a new input rule must join `STATED_RULES` in
   `tests/tools/test_harness_report.py`.
4. A Db2 case with a new `seed.sql` needs its `-generated` twin (`test_cbsa_generated_siblings.py`, #4507).
Run targeted tests, not the whole `tests/cobol_mainframe` (it times out); CI runs the rest.

## 6. PR

- **Estate-sized, data-only (owner 2026-10-23: CI is the limit).** One estate per PR, one or both rungs, every
  program in it. Case data -- `case.json`, scenario input files, infeasible entries -- and generated files (ledgers,
  evidence records, `-generated` twins) don't count toward the file cap. Data-only ladder PRs merged in 9-53 min at
  any size; the slow ones (78-158 min, 4-13 commits) all changed code.
- **Not the new-case rule:** a NEW equivalence case is one program per PR (#8422); a ladder slice adds scenarios to existing cases, one estate per PR.
- **No code in a ladder PR.** A harness / tool / translator change it needs is its own small PR first (this slice
  queues after it), or the outcome stays open citing #6271.
- **Never let one program hold the estate:** a program that won't close in the run is dropped to **Remaining
  slices** with what's left; ship the rest.
- **Never edit `tests/equivalence/det_sweep_durations.json`** (#8422): the nightly owns it and a case with no entry weighs the median in `proof_sweep.py --shard`; no test or gate fails on it, and an added line conflicts with sibling PRs.
- No per-slice JSON-only test file: the det-sweep ratchet already checks the cases.
- Body: before/after table per program (paragraphs live/run, net branches, infeasible added with reasons), the
  outcomes left open and why (#6271 cite, owner hold), "Part of #6072".

## 7. Traps from earlier slices
- Before planning an L3->L4 slice, check each open branch for needed seed / abend / CEEDAYS faults the harness cannot inject: most remaining CardDemo gaps do (#6072). For CBSA, read #6788's table and the X26, X8, X54 register entries first: the open outcomes are catalogued.
- A brief can name a block an earlier slice already moved: check the forge's `CICS_TASK_JAVA +=` lines and `git log` before planning (#6719).
- Before writing a scenario for an uncovered outcome, read the scenario's trace: if the program already takes the path, the gap is measurement (line skew after lone-`.` lines), not data.
- A ladder report entry can be a data-dependent IF (e.g. a response code), not the named test: read the source line before choosing a scenario.
- `equivalence.py run CASE --keep DIR` leaves uncovered lists in `DIR/coverage.json`; sweep `--cases` and `ladder_gaps.py --sweep` need comma-separated cases plus a sweep dir.
- `ladder_refresh` diffs that only change the oracle sha are not coverage movement: discard them.
- `evidence_report.build_program` picks ONE case per program, with no coverage merge: a sibling-case workaround does not lift the level.
- A cics-crucible program whose service takes `Object request` cannot carry a per-scenario COMMAREA: check `handleTransaction(` in the generated service before writing scenarios (#7392).
- `ggcics_web.c` caps WEB OPEN sessions at 64 per task; a scenario needing more is refused Unsupported (#6725).
- Re-measure before planning, not from the report: `evidence_report.py --deltas --live` plus origin/main's `det_sweep_coverage` ledgers (`generated_branch.py report` and `ladder_gaps.py` rows lag until swept, #7408). If every remaining outcome is harness-blocked (no data lifts it), stop with no PR. On an estate path where `generated_branch.py show` fails use `git show origin/generated:<path>` (genapp is `cics-genapp`).
- A linked callee is lifted by a direct-entry root case, not by more scenarios on its caller (#7448). `equivalence.py run` uses the scaffold port: judge proof from `proof_sweep.py --det-only`.
- cics-crucible cases: a linked program may generate `handleTransaction(String)` / `(String, byte[])` with no Object request, so the forge names the DTO `<Program><Record>`: read the generated signature first. A program with no WORKING-STORAGE fails translate ("no WORKING-STORAGE SECTION to hold the EIB"). A scenario's `commarea_hex` cannot combine with `commarea` / `commarea_length`, and a typed case needs a valid packed key and digit fields or the Java file write fails on a null key (#8043).
- A generated `s_DFHCOMMAREA` is the shared 1985-byte storage, not the record size: a raw-entry scenario must exceed 1985 bytes to exercise `beyond`. A new scenario can kill a stated `equivalent` row: remove the entry, then `proof_sweep.py --det-only` and `det_coverage_ledger.py update` (#8069).
- `ladder_refresh` with two cases in one call fails the read-set Java side: run cases one at a time (#7616).
- A stub only takes shapes it models: GGCECBW accepts only GETMAIN blocks as an ECB list (GETMAIN plus a LINKAGE pointer table), and the harness refuses `GETMAIN SET(table-element)` (GETMAIN into a plain pointer, then `SET ECB-ENT(i) TO ptr`, #7419).
- A channel program started by a terminal transaction needs `"linked": true` in its case, else the java-facade leg refuses
  it; `ladder_refresh.py` prints only NOT PROVEN, the reason is in `<work>/det/<case>/proof.log` (#11261).
- `ladder_gaps.py --sweep DIR CASE` takes one case per call (a comma list is rejected); `proof_sweep.py --cases` takes ONE
  comma-separated argument (space-separated exits 2) (#11269, #11285). `proof_sweep --record-ledger` alone writes nothing:
  `det_coverage_ledger.py update <sweep DIR>` records a new `det_sweep_coverage` entry (#11494).
- A C stub change needs a `_WIN32` branch for POSIX-only calls: PR CI is Linux only (#11270).
- An `http_request` with no query string states `"query": ""`; `null` is refused as malformed (#11315).

## cics-crucible as a ladder corpus (owner OK 2026-10-31, #6072)
cics-crucible counts as a burned estate for the ladder. A case names it with `"corpus": "cics-crucible"` and a
`program_source` relative to the checkout (`cases/<trap>/<case>/src/PROG.cbl`). `mainframe_corpus.select/require_clone`
resolve it to `$CICS_CRUCIBLE_PATH` (else the sibling `cics-crucible`), refusing a checkout off the `tests/crucible_pins.toml`
pin (run `tests/tools/box/sync-pins.sh`). It is not in `corpora.json` and not in `estate4_draw.BURNED_NAMES`; only
`ladder_refresh.case_problems` accepts it. Ghost-tasks and commarea-mismatch slices queue behind this tool PR.
