# Code factory bottlenecks

What limits how much the agent factory merges, what was tried, what was measured, and what was decided. **Read this
before proposing a change to churn, the shepherd or how work is sliced**, and add an entry when you try one.
`docs/ci_experiments_log.md` does the same for CI alone. The RSI lane's weekly jobs (`churn rsi`) feed this page.

## How to add an entry

Use the CI log's format: hypothesis, change, measurement with its method and sample, verdict (`shipped`, `open PR`,
`rejected`, `measured, not built`, `deferred`), and any follow-up owed. A claim without a measurement is a hypothesis,
not an entry. Newest first. Record what failed as carefully as what worked: a dead end is the most useful entry here.

## Where the factory loses time

Measured 2026-11-01. Re-measure with `churn rsi conflicts`; replace these figures rather than adding to them.

| Limit | Measure | Note |
|---|---|---|
| CI capacity | 20 shared runners, about 95% used on 2026-10-30 | The main limit on most days (`docs/ci_experiments_log.md`) |
| Plan holds | 30 held runs in 7 days: 54 of 75 file-level holds on data files, 12 on code, 7 on tests, 2 on docs | Most data holds are hand-written `case.json` and are real conflicts |
| Repeat fix rounds | #7389: 22 rounds on one blocker | Stopped by `fix_loop_stop` |
| False reds | 22 of 41 `env` fix runs, 10-29 to 10-31, found only cancelled checks | Stopped by #7432, #7465 and promoter-bot #96 |

## Reading the numbers

Each of these misled someone on 2026-11-01.

- **A cancelled run is not lost capacity.** 6,544 of 9,321 shepherd reconcile runs were cancelled, but all 100 sampled
  had no job, so they took no runner. Count runner minutes, not runs.
- **A failed check may not be a failed test.** Read the run's conclusion first. Until #7465 a superseded run's gates
  ended `failure`.
- **"Unknown" means no reading, not a hold.** The 10-29 and 10-31 gaps on the limits chart were nyx offline.
- **A file-level hold count overstates a fix.** 54 data holds sounded like the top target; a replay of the fix removed
  4 of 30 held runs. Replay a change against real history before ranking it.
- **Check the example that prompted the work.** See the approval entry below.

## Entries, newest first

### The det port's file and sibling-CALL families out of program.py (2026-12-21): open PR (Part of #7444)

- **Hypothesis:** `det/program.py` was still the top code hold in the week to 12-21: 6 of 17 held runs, 34 commits,
  3,524 lines. Two families account for most of its commits, and each family's edits also land in its own region of
  `_translate`. FILE-CONTROL (`file_control`, `fd_entries`, the FD loop, `_record_io`) and sibling CALLs / LE handlers
  (`_sibling_service`, `_fits`, `_le_pointers` and the callee wiring) would each stop holding the other's slices, and
  every other slice's, if each moved out together with its `_translate` region.
- **Change:** both families moved byte for byte, each with its region of `_translate` as one keyword-only function.
  The file family went to `det/batch_files.py` (`file_handles`) and the call family to `det/sibling_calls.py`
  (`wire_callees`). `program.py` imports every name back. `_sibling_service` reads `translate` from the host when it
  runs, so a test that patches `program.translate` still works. No registry was needed: no if/elif chain is edited by
  both families. `program.py` is now 2,897 lines.
- **Measurement:** we sorted the 30 commits to `program.py` from 12-14 to 12-21 by the hunks they touched. 7 were
  file-family commits and 10 were sibling/LE commits. 16 of the 30 edited only text that now sits in a family file. The
  one exception, 6fd5c55589, also edited the host's `with_trunc` frame. The remaining 13 belong to families that stay
  in the host: typed and REDEFINES lifting, idiomatic one-liners, MQ raw LINKAGE, `_image_decl` and the docsize
  pruning. Jumps re-measure, from the 12-14 entry: no commit has touched `det/jumps.py` since #11044, so that week
  gives no evidence either way. This split is not yet replayed against holds.
- **Verdict:** open PR.
- **Follow-up:** re-measure `program.py`, `det/batch_files.py` and `det/sibling_calls.py` holds in the 12-28 conflict job.
  The idiomatic one-liners (5 commits, spread across `_translate`'s emission) are the next candidate.
  `docs/java_like/README.md` was the top hold of the week (7). Splitting it would not help, because every finding
  appends to one table. Per-finding files with a generated index would end those holds.

### The det port's jumps out of program.py (2026-12-14): open PR (Part of #7444)

- **Hypothesis:** `det/program.py` held 7 of 63 plan-held runs in the week to 12-14. Its GO TO structuring family
  (`structurable`, `jump_plan`, `exit_gotos`, `handle_exits` and their helpers) is the one seam whose commits rarely
  leave it, so in its own module a jumps slice no longer waits on a typed-lifting, variants or CICS slice.
- **Change:** the family (26 top-level names, 517 lines) moved byte for byte to `det/jumps.py`; `program.py` imports
  every name back, so `program.structurable` and the rest still resolve. No registry: no chain every slice edits.
- **Measurement:** of the 7 jumps commits to `program.py` since 11-16, 3 edited only the family (3f6256ef07,
  98086f35a1, 0e2a4db7b5). 135404cf42's host lines were the one-time move of the setup into `jump_plan`. The other
  3 also edited `_translate`'s Java emission (the Leave class, the depth guard), which stays in the generator. Not yet
  replayed against holds.
- **Verdict:** open PR.
- **Follow-up:** re-measure `program.py` holds in the 12-21 conflict job. The variants family (`variant_code`,
  `record_views`) is the next seam, but each of its 3 commits also edited `_translate` (12 to 17 lines), so moving it
  alone would not end the holds. `gitgalaxy/core/detector.py` (9 holds) needs its 8 literal workflow path filters
  turned into a glob before a family module can leave it.

### Full CI run twice on one commit (2026-12-06): measured, not built (#7497)

- **Hypothesis:** when the shepherd drops a head it cancels the runs, `shepherd:retrying` re-runs them and
  `ready_for_review` starts a fresh set, so an older set runs on beside the newer one and `ci-gate` waits for it (#7465, #7439).
- **Change:** none. `_attempts` / `sibling_live` in `tests/tools/shepherd_gh.py` (#6971, #7026) already holds a rerun
  while another run of the same workflow is queued or running on the branch.
- **Measurement:** GitHub API, `pull_request` runs created 2026-11-30 to 12-05, listed per half day (11,303 runs; a
  half day lists at most 1,000, so the busiest windows are cut short: the figures are floors). A run is "real" when it
  is not cancelled and ran over 120 s (a draft's skipped jobs end in seconds). Of 4,209 real runs, 0 were still running
  after a run of the same workflow on a newer commit of that branch had started. Of 6,699 workflow-and-commit pairs, 148
  had more than one real run, and 137 of those 148 were reruns (`run_attempt` above 1) of the same commit: Smoke Tests
  43, Mainframe Ground Truth 42, Generated Docs 18, CICS Crucible 11, Det Sweep 10. The shorter run of each pair
  summed to about 20 wall-clock hours over the 6 days (wall time, not runner minutes).
- **Verdict:** measured, not built. The pattern in the issue (an older head's set outliving a newer set) did not occur
  in the sample, so there is no stale-rerun fix to make. What remains are same-commit reruns, which the shepherd's
  infra/flake rerun does on purpose (up to 3, `INFRA_RERUNS`).
- **Follow-up:** the 11 pairs that are not reruns were not classified. If the #7465/#7439 pattern shows again, replay
  that PR's run list (`created` and `head_sha` per run) before changing the shepherd. Smoke Tests and Mainframe Ground
  Truth reruns are the top cost: check whether their reruns are flakes worth fixing at source.

### Attack survivors before excusing them (2026-11-01): shipped (#7474)

- **Hypothesis:** L5 counted a label the same as a kill, and no tool could aim at a det port's survivors, so survivors
  were labelled instead of tested.
- **Change:** `tests/tools/survivor_attack.py` and the `survivor-attack` skill. `det_mutation.py state` now refuses an
  `equivalent` / `unreachable` verdict with no attack on record, or a reason that only says what the tests do.
- **Measurement:** origin/main e444a35ac: 3,966 survivors in 34 programs, all accounted, none open. 141 of the 145 gaps
  open on 2026-10-23 still survive with the same Java line, relabelled on 10-30 with no case file changed. Audit of 24
  random verdicts: 3 killed by a new input on the real oracle, 1 mislabelled, 20 held (range for 3 of 24: about 3-32%).
  Lint refuses 80 of the 3,966 stated reasons. Ranking puts 2 of the 3 kills in the top 10%, measured on the examples it
  was written from, so treat it as an order of work and not a detector.
- **Verdict:** shipped as tooling. L5 still means every survivor accounted for, and the kill rate is published beside it. The 3,966 stated verdicts stand until re-attacked.
- **Follow-up:** re-attack ZECS003, COSGN00C and the 141 relabelled mutants. `strengthen.py --case-gaps` reads only
  `mutation_scores.json`, so batch det cases still have no attack route.

### Keep approval on a merge-only update (2026-11-01): rejected

- **Hypothesis:** PRs that only take main lose approval and re-run CI, as #7441 and #7439 seemed to.
- **Change:** #7464 let approval survive when the PR's own patch was unchanged, including files main also touched.
- **Measurement:** replayed over the 72 recent approval drops: 2 kept, 70 still dropped (52 were real commits, 9 merges
  changed the patch, 7 approved heads were further back than a parent, 1 unreadable head, 1 patch already on main).
  Both #7441 drops were conflict resolutions and #7439's was a real commit, so all three were correct.
- **Verdict:** rejected, closed unmerged. `clean_main_merge` already keeps approval on a clean merge and refuses files
  both sides touched. Allowing those overlaps loosens a safety gate for almost no gain.
- **Follow-up:** the PR found a small gap: a mode change inside a merge, on a file main touched, is not compared.
  Worth a small fix of its own if it ever matters.

### Calm the shepherd's reconcile runs (2026-11-01): shipped (#7463)

- **Hypothesis:** 319 of the 500 most recent cancelled runs were reconcile, so it wastes much of the pool.
- **Change:** a `skipped` completion takes no pass and cannot replace a real pending one.
- **Measurement:** all 9,321 reconcile runs, 10-25 to 11-01. Real passes use about 5.4 runner-hours a day, about 0.2 of
  one slot. Replay of 10-31: cancelled rows 1,399 to 951, passes 260 to 253, wait 58 s to 59 s.
- **Verdict:** shipped as tidiness, not capacity. The hypothesis was wrong: those runs were nearly free.
- **Follow-up:** after merge, confirm skipped completions show as `skipped`.

### Cancelled gates ending as failed (2026-11-01): shipped (#7465)

- **Hypothesis:** gates using `always()` report `failure` when their run is cancelled, which sends workers to fix nothing.
- **Change:** five required gates use `!cancelled()`. A skipped required job reads as green, so this was tested live:
  gates in a cancelled run ended `cancelled`, not `skipped`, and a job timeout still fails its gate.
- **Measurement:** across 108 cancelled PR runs, those five were the only jobs ending `failure`.
- **Verdict:** shipped.
- **Follow-up:** any gate showing `skipped` in a cancelled run means revert at once.

### Repeat fix loops (2026-11-01): shipped (promoter-bot #98)

- **Hypothesis:** merge-only fix rounds on a blocked PR repeat with no progress.
- **Change:** after 2 rounds with the same red checks and no hand-written change, hold the PR and name the blocker.
- **Measurement:** #7389 had 22 rounds; this leaves 2, saving 20 rounds and 236 workflow runs.
- **Verdict:** shipped. Known cost: replayed further back it would also have paused #5805, #5836 and #5838 on 10-21,
  which merged that day, so each would have needed a release.

### Plan holds on data files (2026-11-01): shipped (promoter-bot #97)

- **Hypothesis:** data files cause most holds, and regenerated ones need none.
- **Change:** tool-written files stop holding; a ladder slice waits at launch for a live worker on its estate.
- **Measurement:** replay of 7 days: held runs 30 to 26, data holds 54 to 38.
- **Verdict:** shipped, modest effect. `case.json` and `infeasible_outcomes/` still hold, correctly.
- **Follow-up:** at least 6 remaining ladder holds were slices whose labelled estate was finished, so the worker moved
  into another estate. A line in the ladder brief ("stay in this estate; if nothing is left, report and stop") may fix these.

### Splitting the CICS hot files (2026-10-16 to 11-01): shipped (#5274)

- **Hypothesis:** plan holds are per file, so splitting files many slices edit lets slices run side by side.
- **Change:** family modules and registries across the harness, det translator, C stub and tests. Recipe: the
  `hot-file-split` skill.
- **Measurement:** holds on the hot files fell from about 4.6 a day (10-13 to 10-19) to about 0.85 a day. Part of that
  may come from other changes, and the gate now also waits without spending a plan run.
- **Verdict:** shipped. Worth finishing, but these files were only 11 of 96 held runs by then.
- **Follow-up:** a family hook for the harness's run pipeline was dropped: almost none of its commits would have landed
  in one. The weekly conflict job decides what comes next.
