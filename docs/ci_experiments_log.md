# CI experiments log

What has been tried to make CI faster or cheaper, what was measured, and what was decided. **Read this before
proposing a CI change**, and add an entry when you try one. `docs/ci.md` describes how the pipeline works *now*; this
page records *why*, including the ideas that were measured and dropped, so nobody re-litigates a dead end from scratch.

## How to read and add an entry

Every entry has: the **hypothesis**, the **change** (or "not built"), the **measurement** with its method and sample,
the **verdict** (`shipped`, `open PR`, `rejected`, `measured, not built`, `deferred`), and a **follow-up** when the
after-number is still owed. Quote numbers with their sample and date. A claim without a measurement is a hypothesis,
not an entry. Newest first within each section.

## What limits CI (read this first)

- **The bottleneck is the runner pool, not compute.** The repo is public: about 20 concurrent jobs, all
  `ubuntu-latest`, 0 self-hosted runners (2026-10-25). The five required checks (`det`, `full-suite`, `ground-truth`,
  `mypy-audit`, `ruff-audit`) need ~5–7 min of compute but take 16–30 min wall, almost all of it queue wait
  (docs/ci.md, #5543 tables).
- **Count slot-minutes, not runner requests.** A job waiting in the queue does not hold a slot; only running time
  does. So the cost of a job to everyone else is its run time. Cutting a 0.2-min job saves ~0.2 slot-minutes no
  matter how long it queued. (This corrected a wrong estimate during the 2026-10-25 review: see "Combine the five
  accuracy audits" below.)
- **A non-required check's wall time never delays a merge.** Auto-merge waits on the five required checks only.
  For advisory workflows, only their slot-minutes matter.
- **Serial jobs matter for required checks.** Each `needs:` hop on a required check is one more queue wait on its
  critical path (#5543's warm-job / plan-fold measurements).

### Measurement methods that worked

| Question | Method |
|---|---|
| What a workflow costs per PR | `gh api repos/OWNER/REPO/actions/runs/RUN/jobs`; sum `completed_at - started_at` per job (slot-minutes). Queue wait is `started_at - created_at`, reported separately. |
| Whether a check ever catches anything | `gh api .../actions/workflows/ID/runs?event=pull_request&created=>=DATE&status=failure` `total_count`, per status. Success counts include draft runs whose jobs skipped. |
| Which tests a shard run duplicates | Temporary `--junitxml` + `upload-artifact` on both workflows, one branch dispatch each on the same commit, then compare per-test outcomes (passed in both / ran only in one). Drop the measurement commit afterwards. |
| What a planner would do | Replay it over the last N merged PRs: `gh pr list --state merged --json number,files,mergeCommit`, and `git diff --name-status SHA^ SHA` when the file status matters. |
| Queue depth | The `N PR jobs waiting for a runner` line that `tests/tools/ci_layout.py` prints in mainframe-ground-truth's `plan` job log. |
| Cache pressure | `gh api repos/OWNER/REPO/actions/cache/usage`, and the oldest entry's `last_accessed_at` (eviction age). |

---

## 2027-01-01 The engine coverage map outgrew one job (#12813)

### Split the instrumented run into four parts and merge their data — `open PR`

- **Hypothesis:** one instrumented run of the whole suite on one runner keeps growing with the suite, and coverage's
  per-test tracer makes it grow faster. Raising the cap again (120 to 180 in #10723) only delays the next red report.
- **Change:** four `pytest-split` parts, each under `--cov-context=test`, then a stdlib job that unions their
  coverage.py databases into the same map under the same cache key. A failed part publishes no map.
- **Measurement (suite step of nine runs, 2026-12-25 to 2027-01-01):** 83, 78, 108, 113, 103, 78, 79, 124 and
  164 min. The 164 min night was a 165 min job under a 180 min cap (1.1x; the cap report read 125.8 min, 1.4x, while it
  was still running). Tests passed under coverage went from 86.5k (12-30) to 90.3k (01-01).
  Split, dispatched on the branch (run 53168751998, one sample): parts of 50.5, 42.6, 39.7 and 29.3 min, all green,
  162 runner-minutes in total; the slowest is 2.4x under its 120 min cap.
- **Cost:** about the same slot-minutes plus three more job setups and a merge job of about a minute, once a night;
  four concurrent slots instead of one. No pull request runs it.
- **Follow-up:** six CPU-time and linearity tests fail under the tracer every night and one of them runs to the
  900 s timeout. Skipping or loosening them under coverage touches the ReDoS guards, so it is not done here.

## 2027-01-01 Generated Java seeding runs generated everything twice (#12728)

### A checkout that is its own base generates each path once — `open PR`

- **Hypothesis:** `java-base-generation.yml` runs `java_target_matrix.py --same-as` on its own checkout, so the head
  and base sides are the same two generations run twice, side by side.
- **Change:** `same_as` generates only the base side when the base is its own checkout and uses it for both; each
  generation prints its seconds. No workflow edit.
- **Measurement (local 12-thread box, shared with other work, 2027-01-01 05:29-05:40 local time, dsf, configs
  `default plain-records gradle`, empty caches, two alternated pairs):** before 174 s and 152 s, after 123 s and
  131 s. Load average ran 5-13, so read it as roughly a fifth to a quarter off, not as a precise figure. The runner
  has 4 cores, so the CI saving is not measured here. The plain path took 2 s and the `--scan` path 122 s and
  129 s: on dsf the cost is the engine scan.
- **Follow-up:** the first seeding run on main after the merge should print two generations and a shorter dsf step
  (286-501 s in four runs after #12742). This does not shorten a pull request's own check. `compile (dsf)` is the
  median of the latest pull-request runs, and on 2027-01-01 that window was still mostly from before #12742.

## 2026-12-16 Ports Compile estate builds that take 8.5 min (#11211)

### Fully qualified classpath goal, per-phase times, cap 40 -> 50 — `open PR`
- **Problem:** CI cap report run 49868376212 failed on one row: `committed ports compile`, cap 40, worst 30.8 min (1.3x).
- **Measurement:** the last 24 successful `ports-compile.yml` runs (2026-12-16 11:16-19:14 UTC): 3 took about 30 min
  (runs 49802454047, 49845092817, 49874416841; three refs, the same runner image), the rest 3.9-10 min. In the slow
  ones each of the 3 estate builds took 492-513 s against 10-48 s; the crucible builds (`mvn compile` only) were normal.
- **Hypothesis (not proven, mvn runs `-q`):** the short form `dependency:build-classpath`, which only the estate builds
  used, resolves the plugin prefix on every run and that can stall on the network.
- **Change:** the fully qualified 3.6.1 goal (`maven_exe.DEPENDENCY_CLASSPATH_GOAL`); each estate build prints its
  generate and maven seconds; cap 50 (1.5 x 30.9 = 46.4). No added runner; a hung run can now hold one 10 min longer.
- **Follow-up:** if a run is slow again, the two times say which phase stalled. Once a week of runs shows no slow one,
  the cap can go back to 40.

## 2026-11-04 Full Suite Gate red from unassigned macOS legs (#7719)

### Cancelled macOS legs that never got a runner — `measured, not built`
Question: are the two red Full Suite Gate runs on main (41875394140 dispatch, 41877985401 push, both sha 04fca55) a code failure?
Method: `gh run view --json jobs` and the job API for every non-success leg. Result: no. Each run has 13 legs; the only
non-success ones are 3 (dispatch) and 2 (push) macOS legs, `cancelled` after 24-34 min with no runner and no steps (the job
log is 404 BlobNotFound). The same macOS legs passed once a runner was assigned (7-13 min), and every Linux and Windows
leg passed. Verdict: macOS runner starvation, not a test result; `gh run rerun --failed` is the fix. No workflow change:
the leg timeouts (28 min) cover run time, not queue wait, and a longer timeout would not start a job sooner.
Sample: two runs, one SHA, 2026-11-04. Follow-up: if unassigned macOS legs recur on several SHAs, measure macOS
queue wait per run before cutting macOS legs.

## 2026-11-19 OS Smoke Grid red from an unassigned macOS leg (#8673)

### Second sample of macOS legs that never got a runner — `measured; watcher wording fixed`
Question: is OS Smoke Grid run 44540996202 (sha da739bbd0454, nightly) a code failure? Method: the attempt-1 jobs API.
Result: no. `smoke-test (macos-latest, 3.11)` was `cancelled` after 15 min (the job timeout) with an empty `steps` list: no
runner took it. The other five legs passed in about 1 min; attempt 2 passed all six. Same shape as #7719 (Full Suite Gate,
2026-11-04), so the #7719 follow-up trigger (recurs on several SHAs) is met across two workflows. Change: `main_watch.py`
labels a cancelled leg with no steps "never got a runner" instead of offering a hang as the cause; the workflow is
unchanged (a job timeout covers run time, not queue wait). Sample: two runs, two workflows. Next: measure macOS queue
wait per run before cutting macOS legs.

## 2026-11-04 merge queue re-check for red main

### Re-run the repo-wide guards in a merge queue — `open PR` (off until the ruleset enables it)
- **Hypothesis:** most red-main issues are merge skew: a PR green on an old main, broken by a sibling merged in between.
  Re-running the few tests that read repo-wide state on the merge result catches them before they land.
- **Measurement (25 `ci-red-main` issues, 2026-10-31..11-04, triaged from each failed run's log):** 13 merge skew (the
  suite plan's case cap x5, det pin/translator races x4, `docs_read_by_tests.txt` x2, ground-truth snapshots, time
  ratchet), 3 platform-only (py3.11 syntax, Windows bash x2), 4 flakes or cancelled legs, 2 nondeterministic test ids,
  3 other. The guard set (`MERGE_GUARDS` + `TREE_GUARDS`) replayed on 7 red merge commits failed on 6 (#7269, #7274,
  #7277, #7456, #7493, #7662; #7429 needs the mainframe corpora). It passes on main at 16b8562b1 and runs in 150 s
  serial locally. Merges, all PRs 10-20..11-04: median 5 per hour, p90 9, max 19.
- **Cost estimate:** one Smoke part (setup about 1.5 min + the guards) and four plan-only jobs per merge, about 6
  runner-min; about 700 runner-min a day at 120 merges (about 2.5% of the 20-runner pool) and 5-6 min more per merge.
- **Not built:** the shepherd posting `ci-gate` on the queue's commit (its own code, owner OK per PR) and the ruleset rule.
- **Follow-up (owed):** after the queue is on, red-main issues per 100 merges against the 2026-10-31..11-04 window, and
  the queue's wait per merge.

## 2026-11-01 admission floor and main's runs (#7455)

### Raise the admission floor — `shipped` (config, not code)
- **Hypothesis:** `target_util` sat at its 0.3 floor while PR jobs waited well under the 5 min target, so admission held
  launches CI could have taken. melek's 8 days to 11-01: slots full 16% of logged time, admission held 58.6 h, the largest cause.
- **Change:** `churn config ci.util_min 0.5` and `ci.util_init 0.5`. Set `util_init` too: a stored target below the new
  floor is dropped and restarts from `util_init`, which was 0.8. Rollback: `ci.util_min 0.3`, `ci.util_init 0.8`.
- **Measurement:** none yet. In 24 h, admission held 352 ticks, 33 of them with PR job wait p50 over 5 min. That is a
  hint only: holding back is partly why waits stay short, and the #94 cost bug inflated some of those hours.
- **Follow-up (owed):** after a few days compare merges per hour, `wait_p90` (15.4 min on 10-31) and held hours. Roll back
  if queues grow without more merges.

### Run main's heavy checks less often — `measured, not built`
- **Measurement (push runs on main, about 40 h to 11-01, job minutes on 5 successful runs each):** main was 20-39% of
  sampled runner time on 10-28 to 10-31. Three workflows make about half of it:

  | Workflow | Finished runs | Cancelled | Median | Runner-min a day |
  |---|---:|---:|---:|---:|
  | Equivalence E2E | 81 | 118 | 30.8 | ~1,530 |
  | GitGalaxy Smoke Tests | 97 | 101 | 15.7 | ~900 |
  | Mainframe Ground Truth | 90 | 108 | 14.7 | ~780 |

  That is about 3,200 runner-min a day, about 2.2 slots around the clock, or 11% of a ~28,000-min day. Cancelled runs cost
  ~0 min, so concurrency already collapses bursts. Each workflow finishes about twice an hour.
- **Why not built:** these runs catch what a PR cannot. On 11-01 they found a collision of two PRs that each passed.
  Running hourly saves about 1,600 runner-min a day (about 6%), but doubles the time to detect a red main.
- **If revisited:** decide from how long a red main costs. Agents building on it, as on 11-01, may cost more than the saving.

---

## 2026-10-25 review (one session: issues #6664, #6670, #6672, #6675)

Starting point, measured from ~700 job records of PR runs on 2026-10-25: **58% of PR slot-minutes (990 of 1,712) went
to checks that are not required.** Median queue wait 2–13 min per job.

### Equivalence E2E shards ran ground-truth's tests again — `open PR, shepherd:merge` #6669 (#6664)
- **Hypothesis:** the 4 shards re-run all of `tests/cobol_mainframe/`, which the required `ground-truth` already runs.
- **Measurement:** junit of one run of each on the same commit (E2E 40225533892, ground-truth 40225536142): of 7,822
  tests the shards ran, **7,126 also passed in ground-truth (1,810 s)**; **696 ran only in the shards (3,177 s)**, in
  46 files. 41 of the 46 read `EQUIVALENCE_E2E`; 5 skip in ground-truth for "no JDK 17" without reading it.
  (A file-text estimate had said 84% duplicate; the measured figure is ~36% of shard test time. Measure, don't grep.)
- **Change:** `tests/tools/equivalence_e2e_select.py` keeps files that read the variable or whose skip reason names
  Docker / GnuCOBOL / the oracle image / a JDK / Maven / a jar: 84 files, all 696 kept, 188 s of duplicates left.
  3 shards instead of 4, split over measured seconds (`tests/equivalence_e2e_durations.json`; `.test_durations`
  weighs these tests ~0 s because ground-truth records them skipped).
- **After (branch dispatch 40228310629 vs 40225533892):** shard slot-minutes **50.9 -> 33.2** (−35%), slowest
  shard 16.0 -> 11.4 min, one fewer runner.

### Equivalence E2E `db2` job on every E2E PR — `open PR, shepherd:merge` #6669 (#6664)
- **Measurement:** one runner, ~21 min median. Failed 10 times, all 2026-10-24 22:18Z–10-25 02:10Z (bring-up and a
  since-fixed corpus fetch); **0 failures in its last 58 PR runs**. The required `det` already re-proves Db2 det ports.
- **Change:** the planner runs `db2` on a PR only when a changed file is an input of the five Db2 files (their `ast`
  import closure, the cases they name, shared harness data, non-Python files under `gitgalaxy/`, the job's files).
  Main Watch now watches Equivalence E2E.
- **Replay (80 merged PRs):** `db2` runs on **21 instead of 45**, about 500 slot-minutes per 80 PRs.
- **Not done:** splitting `db2` into more shards. E2E is advisory, so its wall time does not matter; extra shards
  add slot-minutes (Db2 start ~1–1.5 min each).

### Four advisory checks that never failed on a PR — `shipped` #6671 (#6670)
- **Measurement (7 days to 2026-10-25, PR runs success / failure):** Fact Cross-check 702 / 0, unicode-gauntlet
  458 / 0, Estate Crucible 280 / 0, Crucible Path Independence 275 / 0. Job time ~3.4, 3, 0.5, 5.2 min.
- **Change:** their jobs skip on `pull_request`; they run from post-merge dispatch and nightly. The PR trigger and
  its `paths` stay (they are the dispatch's relevance filter and are proven by test_engine_reach_workflows /
  workflow_inputs). The three ratchets are still met before every push by `pr_gates.py --ratchets` / `--fast`.
- **Owner decision:** the security scans (CodeQL, Muninn, the Zero-Trust pre-gate) stay on every PR, though CodeQL
  was 0 / 622.
- **Follow-up:** confirm no `ci-red-main` issue from these four in the first week, or that any was caught within a
  cadence window.

### Ports Compile clean-install check on every PR — `open PR, shepherd:merge` #6673 (#6672)
- **Measurement:** ~3.1 of the job's ~7.9 min (median of 60 PR runs, 39%). **0 failures in ~420 runs** since it
  landed (2026-10-22); all 7 Ports Compile failures in that window were in a different step. Its post-publish twin
  runs only after a release is on PyPI, so it is not a per-merge backstop.
- **Change:** `tests/tools/assess_install_plan.py` runs it on a PR only for packaging changes, the assess command,
  a file added / removed / renamed under `gitgalaxy/`, or a modified file a `package-data` glob ships.
- **Replay (80 merged PRs):** 4 of the 31 that ran Ports Compile (3 added modules, 1 `pyproject.toml`); ~84
  slot-minutes per 80 PRs. A first draft also fired on `language_addition_costs.jsonl` and `.md` edits (6 more
  PRs); tightening to shipped data removed them.

### Actions cache over the 10 GB limit — `open PR, shepherd:merge` #6676 (#6675)
- **Measurement:** **10.69 GB / 127 entries, oldest last read 10.6 h earlier** (2026-10-25). Past 10 GB GitHub
  evicts least-recently-used, so main's caches lived ~half a day. The nightly prune (#4847) took 10.20 -> 5.96 GB
  planned; PRs refilled it within ~12 h.
- **Cause:** 20 combined `actions/cache` steps in 7 PR workflows saved under the PR's own ref, which no other PR
  reads: scip-java 2.18 GB (graph-accuracy never ran on main, so no shared copy existed and every PR started cold),
  9 PR copies of db2-odbc-cli, go / cargo / m2 / image copies.
- **Change:** restore + main-only save for each; setup-go cache off on a PR; graph-accuracy gets a nightly to seed
  its caches; `test_cache_keys.py` fails on any combined cache step or PR-reachable save in a PR workflow.
- **Follow-up (owed):** a day after merge, `actions/cache/usage` and the oldest entry's age. Expect well past
  10.6 h; if it is still under a day, look at the setup-python pip caches (2.8 GB for 3.12 alone, 6 entries).

### Combine the five engine accuracy audits — `rejected`
- **Hypothesis (wrong):** an engine PR starts up to 10 runners for tree-sitter / tri-comparison / call-graph /
  graph-accuracy / detection; one workflow with one plan would save 6–8 of them.
- **Measurement (15 PR runs each):** each `plan` 0.2 min; detection and tri-comparison audits with nothing to do
  0.1 min; tree-sitter 0.7; real work only in call-graph (3.5) and graph-accuracy (10.3, already one job by design,
  #5501). The plan + no-op jobs total **~1.5 slot-minutes per engine PR**.
- **Verdict:** not worth renaming five workflows that CLAUDE.md, the planner, its tests, Main Watch and the
  post-merge dispatch refer to. The runner-request count was the wrong metric (see "What limits CI").

### Merge ruff + mypy into one required job; fold the pre-gate into Small Audits — `rejected`
- ruff + mypy: ~0.5 slot-minutes per PR saved; needs the ruleset's required-check names changed by the owner.
- Pre-gate fold: the owner asked to leave the security checks as they are.

### DOOM-rosetta 4 shards -> 2 — `rejected`
- 4 shards x ~3.8 min; halving the count moves the same work onto fewer runners and saves only ~1 min of setup per
  run. Fewer runner requests, not fewer slot-minutes.

### More shard-count variants to "fit open slots" — `rejected`
- Slots are not shaped by duration: each runner takes one whole job, roughly first come, first served. The shard
  count is fixed when `plan` runs, minutes before the shards start. More shards add per-shard setup (smoke parts
  model ~300 s, Db2 ~1–1.5 min) and, when busy, more chances to wait at the back of the queue. The adaptive
  calm / busy layouts that exist (`ci_layout.py`, `ci_shard_plan.py` `pool_cap`, `suite_shard_plan.py`,
  `crucible_shard_plan.py`) already cover the useful part; #5543 measured that the layout choice barely moves a
  busy run's wall.

### Cancel advisory runs when a required check fails — `measured, not built`
- **Measurement (failed first-attempt required runs since 2026-10-22, 133 heads):** advisory work still to run after
  the failure **369 job-minutes total, mean 2.8 min per failed head**, 16 heads over 5 min: ~105 slot-minutes a day,
  about **2% of PR load**. Every PR workflow already cancels in progress on a new push, which is why it is small.
- **Cost if built:** a cancelled advisory run stops reporting its own failures, which agents use to fix several
  problems in one push.

### Advisory checks yield when the queue is deep — `measured, not built`
- **Measurement (queue depth from 47 ground-truth `plan` logs, 2026-10-25):** median **13** waiting PR jobs; > 8 on
  29 of 47, > 15 on 21, > 20 on 17, > 30 on 7, > 40 on 2. Hourly medians 5–34.
- **Why not built:** a threshold of 8 would skip advisory checks on most PRs, including Equivalence E2E and CICS
  Crucible, which do catch bugs. The post-merge dispatch fires only when nothing is queued, so a skipped PR run would
  usually be covered only by the nightly. If revisited, start at > 30 (~15% of runs).

### Docs-only record fast lane: measurement (#7963) — `built, sample empty, rescope pending`
`pr_runner_cost.py` has kind `record-only` (the `DOCS_ONLY_RECORDS` allowlist), `--prs N ...` (per-PR runner-min) and
`--next-record-only N` (the first N record-only PRs merged after #7968; lists near-misses; exit 1 if none).
- **Baseline before the lane (2026-11-07):** `--prs 7943 7944 7945 7958` (four record-only census PRs on the full PR CI):
  68 runs, 211 runner-min, **52.8 per PR** (Mainframe Ground Truth 96, Smoke 53, Zero-Trust 19, Det Sweep 12); 30 of the 68
  runs did no work. #7944 alone was quoted at 30-40.
- **Sample status (rechecked at ce36a0074, 2026-11-07):** 0 of 27 PRs merged after #7968 are record-only, none open, across
  six recounts (#7986, #7990, #7992, #8005, #8008, #8017). The census trial that produced the code-free PRs has ended.
- **Near-misses (a record file plus other files, full lane by design):** #7975, #7985, #7987, #7988, #8003. The common shape is a
  register or `det_mutation` case-data file beside engine code, tooling or tests. #7977 (`cobolrt_api.json` alone) is off the
  allowlist because `test_cobolrt_api.py` reads it.
- **Proxy, not the item's sample:** window mode (`--since 2026-11-07T02:43Z --until 2026-11-07T13:20Z`): 23 branches, 454 runs
  (173 did no work), 3272 runner-min, 142.3 per branch; the 3 docs-only-kind branches (prose, test-read docs, agent config)
  cost **27.7** each, the 20 code branches 159.4. A record-only PR runs the same jobs as a docs-only-kind branch, so 27.7 is
  an estimate of the lane's floor, about 48% under 52.8. It never went through the lane's allowlist.
- **Data-only near-miss (#7981, 2026-11-07):** two `det_mutation` / `det_mutation_survivors` JSONs and nothing else; it is off
  the allowlist, so it ran the full lane: 8 runs, **81 runner-min** (Equivalence E2E 30, Smoke 23, Ground Truth 16). It is the
  shape option (b) below would move onto the lane. Count at this entry: 0 of 31 record-only after #7968.
- **Replay (2026-11-07, `pr_runner_cost.py --replay 60 --also 'tests/equivalence/det_mutation/*.json' 'tests/equivalence/det_mutation_survivors/*.json'`):**
  prices each merged PR after #7968 from its own head-branch runs, with the shipped allowlist and with candidate globs.
  Of 32 merged PRs, the shipped allowlist moves **0**; widening to `det_mutation` case data would move **2** (#7981, #8004),
  **169 runner-min** priced from their full-lane runs (84.5 each, 6% of the 32 PRs). That is the whole size of option (b)
  on this sample. Not built: tests read those files (`test_det_mutation`, `test_evidence`, `test_det_sweep_fast`, and the
  `det_sweep_plan` / `equivalence_e2e_plan` planners), so the readers must be shown unreachable by a skipped lane first.
- **Owner call (the item cannot complete by waiting):** (a) accept the proxy and tick the item (recommended), or (b) widen
  `DOCS_ONLY_RECORDS` to `det_mutation` case data, which tests read and so needs their readers checked first. Until then
  `--next-record-only 10` is the only path to a real measurement; do not log another recount unless it returns a PR.

- **Option (b), partly built (2026-11-07, #7963):** a PR of only `det_mutation/` and `det_mutation_survivors/` JSON now plans
  Equivalence E2E `none` (11 test files name those directories; `equivalence_e2e_select` picks none of them, pinned by
  `test_no_shard_test_reads_the_mutation_data`) and the suite `select` (the readers, `survivors` added to `RECORD_DIRS`).
  Ground truth stays `full`: its tests (`test_mutation_scores`, the survivor tests) read the data. Priced on #7981 (81
  runner-min; Equivalence E2E 30 of it) and #8004 (88): the shard job and most of the full-suite part are what move, about
  a third of each PR; not measured on a live PR yet. The item still needs 10 record-only PRs or an owner rescope.
- **Lane-PR sample (2026-11-07, #7963):** `--next-record-only N --lane` also counts mutation-data-only PRs merged after
  #8031 (`pick_lane_prs`: record-only above #7968, or `det_mutation` / `det_mutation_survivors` JSON only above #8031;
  #7981 and #8004 merged before #8031 and ran the full lane, so they do not count). At 716c79574: 39 PRs merged after
  #7968, **0 of 10** lane PRs (7 near-misses, #8032 the newest), so no per-PR figure against 52.8 exists yet. Run the
  `--lane` mode, not another record-only recount, when this entry is next revisited.
- **First live lane sample (2026-11-07, #7963):** at 97ac1fa32, 46 PRs merged after #7968, **1 of 10** lane PRs: #8047
  (mutation data only, merged after #8031). 13 runs (5 idle), **40 runner-min** against the 52.8 pre-lane baseline,
  about 24% under; Mainframe Ground Truth is still 18 of the 40 (its tests read the mutation data), Smoke 10. One PR is
  not the item's sample: 9 more lane PRs are needed. `pr_runner_cost.py` had filed #8047 under `code`; `kind_of` now
  returns `mutation-lane` for mutation-data-only files so `by_kind` separates them.
- **Ground Truth `select` mode (2026-11-07, #7963):** a PR of only `det_mutation/` / `det_mutation_survivors/` JSON plans
  Ground Truth `select` (was `full`; #8047 spent 18 of its 40 runner-min there): one part (matrix group 2, so no ledger
  gate and no all-corpora scan) runs only the `tests/cobol_mainframe/` files that name the data or import a `tests/tools`
  module that does (`ground_truth_plan.mutation_readers`, 19 files of 449 at this entry). The list is one import level, not
  the transitive closure (144 files: every case test imports `equivalence`); a deeper reader is caught by main's push and
  nightly runs, which are always full. Not measured on a live PR yet: the next lane PR gives the first figure. The item
  still needs 9 more lane PRs or an owner acceptance of the 1-of-10 sample.

### Deferred, bigger changes
- **Batched merge queue** (native GitHub merge queue with grouping, or batching in the shepherd): the largest
  standard lever for a fleet of agent PRs. Measure first how many PRs sit approved and waiting at once.
- **More runner supply** (ephemeral self-hosted on the box, autoscaled cloud runners, larger paid runners): the
  limit every measurement points to. Self-hosted on a public repo must never run fork-PR code.
- **Test-result caching** (reuse a pass when a test's import closure and data hash equal a passing main run's): the
  ground-truth scans cache (#5616) is the existing instance. Needs exact input hashing including data files.
- **Prebuilt CI image** (toolchains baked into one image): setup measured at only 0.5–1.5 min per job; jobs that run
  Docker (GnuCOBOL oracle, Db2) would need the socket inside the container. Revisit if #6676 does not settle cache
  thrash.

---

## 2026-10-28 timeout-cap survey (#5156)

Question: which fixed `timeout-minutes` caps sit close to the measured wall time (the #5152 class)? Method: for every
non-shepherd workflow, the longest successful job over its 4 most recent completed runs (any branch), against the cap in
the YAML. Sharded jobs are planned (#5919) and were not hand-capped; the ones listed are the fixed caps.

| Job | Cap | Measured max | Ratio |
|---|---|---|---|
| evidence-refresh `db2 records` | 20 | 10.2 | 0.51 |
| graph-accuracy-audit | 25 | 12.5 | 0.50 |
| mainframe-ground-truth parts (cap 35, #5137) | 35 | 7.7 | 0.22 |
| smoke-test `full-suite` parts (planned) | planned | 6.3 | n/a |
| `plan` / gate jobs (cap 5) | 5 | 0.1-0.9 | <= 0.18 |
| publish.yml, os-smoke-grid, mirror-tag-sync, generated-docs | 10-15 | 1.1-1.8 | <= 0.12 |
| referee-panel | 240 | 21.1 | 0.09 |
| blocker-baseline | 60 | 7.9 | 0.13 |

Result: no fixed cap is above 0.51 of its measured wall time, so no re-cap and no new shard. Caps far above the
measurement (referee-panel 240, blocker-baseline 60, evidence-refresh `refresh` 60) are slack, not a risk: left alone
(a hang costs a runner for the cap; lowering them is a separate speed change). Dropped: re-capping at 1.5x measured,
since it would only tighten slack jobs. Sample is 4 runs per workflow: re-run the survey if a leg is cancelled at its cap.

---

## 2026-10-28 evidence-test cost survey (#5156, third item)

Question: are evidence tests still the root of full-suite growth (the #5152 note said 40-240 s each)? Method: the
committed `.test_durations` (last refreshed 2026-10-23, 23581 tests, 2808 s serial) filtered to paths naming `evidence`
or `equivalence`, plus a local `--durations` run of the slowest one.

| Measure | Value |
|---|---|
| Evidence/equivalence tests | 1146 tests, 155 s of 2808 s (5.5%) |
| Slowest evidence test | `test_evidence_components.py::test_the_components_partition_each_input`: 27.7 s recorded, 20.5 s local |
| Any evidence test at 40-240 s | none: the Docker/e2e proofs are gated off the suite (`EQUIVALENCE_E2E`) |
| Tests over 15 s, whole suite | 11, only 1 of them evidence |

Result: evidence tests are no longer the growth driver, so no marking or trimming is made. The one large test is
already in `time_ratchet.IGNORED`; a cProfile shows 47 of 64 profiled seconds in `evidence.component_shas` (recomputed
for every file x representative target). If it is ever worth cutting, memoise the per-component hash across edits
rather than re-hashing every component per file: a test-design change, left alone here. Sample is one durations file.

---

## 2026-10-28 evidence components: memoise the partition (#5156, fourth item)

Question: can the slowest evidence test be cut without loosening it? The survey above named the cost: `component_shas`
re-derived the component partition (an fnmatch per file per component) and the runtime-class edges (a regex per class
pair) for every file x representative target, though both are pure in their inputs. Change: `evidence._partition`
(memoised on the input name and matched files) and `evidence._names_class` (memoised per class pair); the fingerprints
are unchanged and the test asserts what it did.

| Measure | Before | After |
|---|---|---|
| `test_the_components_partition_each_input`, local | 20.5 s | 12.7 s |
| `test_evidence_components.py`, local | not measured | 32 s |

Dropped: caching per-file digests inside `tree_sha256` (8 s of hashing remains; the keys would hold every edited file's
bytes). Sample is one local run each; the committed `.test_durations` is refreshed by the nightly, not here.

---

## 2026-10-28 time baseline: re-lowered to the committed durations (#5156, fifth item)

Question: is anything still unmarked at 40-240 s? Method: `.test_durations` (2026-10-22, 23581 tests) by file and by
test. Result: no. The largest test files are `test_cics_runtimes.py` 159 s over many tests, `test_det_nondigit_zoned.py`
124 s over 497 tests (none over 6.2 s); evidence files hold 78 s (`test_evidence_report.py`, 76 tests, max 8.8 s) and
50 s (`test_evidence_components.py`, ignored). Every test over 15 s is `slow`-marked or baselined, `time_ratchet.py check`
reports 0 over the limit. What had drifted was the baseline: entries recorded at 56-67 s now measure 10-45 s.
Change: `time_ratchet.py update --times .test_durations` (lower-only): 29 entries -> 16, `suite_budget_s` 3415 -> 2758.3,
so the 2.5x guard and the nightly >10% budget fail at the current cost, not at the old one. No proof or test changed.

Dropped: marking more tests slow (nothing is over the limit); splitting `test_det_nondigit_zoned` (no single test cost).
Sample is one durations file; the nightly refreshes it.

---

## Earlier work (summaries; details in docs/ci.md)

| When | Issue | What | Measured result |
|---|---|---|---|
| 2026-11-01 | #7455 | aggregate gates `if: !cancelled()`, not `always()`: a cancelled run ends `cancelled`, not a false failure | sample of 108 cancelled PR runs: these 5 gates were the only jobs ending `failure`; 22 of 41 `env` fix runs (10-29..31) found only cancelled checks. To measure after merge (`docs/ci.md` "A cancelled run") |
| 2026-10-25 | #5543 | ground-truth layouts: warm job, 4 parts calm / 2 busy, `plan` / aggregate folds | calm cache hit 7.5 min wall / 10.9 slot-min; busy runs queue-bound (13–30 min of queue); folding `plan` or the aggregate measured and not done |
| 2026-10-22 | #5133 | full-suite parts balanced by `least_duration`, wall-calibrated durations | part 3 21.4 -> 4.3–5.9 min; balance after calibration still to be measured |
| 2026-10-18 | #5264 | ground-truth split into parts | one 14–16.5 min job -> two of ~11 min |
| 2026-10-15 | #5166 | ReDoS sweeps off PRs that cannot move them; per-test time ratchet | ~18 of tests/extraction's 19 min skipped on non-input PRs |
| 2026-10-14 | #5134 | no branch update just because a PR is behind | superseded-SHA runs were 27% of CI minutes |
| 2026-10 | #5136 | post-merge dispatch cadence (3 h, only when idle) | Full Suite Gate dispatched per SHA had taken 15.6% of all CI minutes |
| 2026-10 | #5132 | fewer PR jobs: pre-gate as one job; Muninn / CodeQL / golden-crucible path filters; Muninn sparse checkout | Muninn step 7m28s -> ~56 s |
| 2026-10 | #5104 | draft PRs start only the cheap audits | — |
| 2026-10 | #4935 / #4964 | tested-tree: skip a main push run when the PR tested the same tree | — |
| 2026-10 | #4518 | Full Suite Gate off the PR trigger (7-leg matrix on every PR starved the queue) | — |
| 2026-10-12 | #4847 | cache prune; hash-only pip keys | 10.6 GB / 208 caches -> pruned nightly |
| 2026-11-21 | #8701 | rebalance Windows 3.12 gate shards: speed factor 1.3 -> 1.6 (2 -> 3 parts) | part 1 measured 25:06 at 2 parts (planned 18.1 min); planned now ~14.8 min work + setup; one more nightly Windows runner; confirm on the next scheduled runs |
| 2026-12-05 | #10235 | Gate leg plan reads main's nightly **and** dispatched runs (20, every attempt), and judges a part count with no observations from the walls at more parts | Main was red: windows 3.12 part 3/3 cut at its 24 min step cap, no test failed; the rerun of the same leg took 12.3 min, so that runner was slow, and the cap left too little room for it. The plan read nightlies only (replay: 3 parts, 27/24). Sample: latest 20 completed main runs (18 dispatches, 2 nightlies, 12-03..12-05), 59 windows 3.12 parts: median 18.1, max 22.6 min, 10 over 20. Replay with them: 3 parts, 30/27; with the cut run too: 4 parts, 33/30. Cost at 4 parts: one more windows job per Gate run, about 3 slot-minutes (1 min job setup, ~2 min collection); no PR trigger, so no PR is affected |
| 2026-12-08 | #10552 | Gate parts split by `least_duration` (as Smoke, #5133), not contiguous chunks; a re-split leg's cap is never sized below the walls at fewer parts | Main was red: ubuntu 3.11 part 3/3 cut at its 17 min step cap near 98%, no test failed (parts 353 s / 391 s / over 1032 s). Replay over the per-test times of one green run (48088566583, 63,049 tests, 5,631 test-s; order approximated by file), 3 parts: chunks 1222 / 1451 / 2958 test-s, `least_duration` on the same committed `.test_durations` 1773 / 2023 / 1835. 39,964 ids are missing from that file. Test-seconds, not wall: confirm on the next Gate runs |
| 2026-12-09 | #8481 | a lockfile-only bump of the tree-sitter pack (`ci/requirements/treesitter.*`, `solver.*`) runs the pack-driven checks: the accuracy audit, its history, tri-comparison (#10274) and doom-rosetta (call-graph scope); the Dependabot hold on the pack is dropped | #8401 took 1.24.0 green because none of these ran, then main failed on #8477 / #8480. Replay `accuracy_audit_plan.py --audit tree-sitter --replay 50` (last 50 merged PRs, 2026-12-09): 14 -> 13 PRs run before/now (the planner's baseline moved with main; the lockfile paths add no run to a PR that does not touch a lockfile). Cost: one pack-bump PR a week runs those checks once. Verdict: shipped |
| 2026-12-25 | #12045 | A leg's Gate cap is never sized below the walls measured at **more** parts either (`worst_wall` takes `split_wall` too) | Main was red (runs 51780171257, 51793213996): every failed leg was the Full Suite step cut at its 17 min cap, no test failure seen. Run 51780171257: ubuntu 3.11 parts 1-4 passed in 15.9 / 15.5 / 14.5 / 12.0 min, part 5/5 cut at 17.2 (99%); the same SHA passed all legs at 6 parts, cap 31/28 (51778865374). Ubuntu had gone from 6 parts to 5 (6-part max 17.7 min, implied 21.2 < 23, no split) and the cap ignored those walls, so it fell to the 20/17 floor. Replay with main's history now: ubuntu 3.11 5 parts, cap 25/22. Cost: none unless a part count drops (a cap holds no slot). Confirm on the next Gate run |
| 2026-12-26 | #12141 | `GATE_TIMEOUT_CEILING` 35 -> 40 min, so the planner can cap a slow leg that has no part left to add | Main was red: windows 3.11 parts 3 and 6 of 6 walled 29.1 / 29.4 min against the 32 min step cap (run 51960365303; margin 2.9 / 2.6, under 3). No test failed. Over 233 windows legs the job took at most 1.5 min more than its Full Suite step (median 1.0), so `STEP_MARGIN_MIN` 3 holds. The same part walled 17 to 29 min across runs (runner speed, not the split). Replay on 20 main runs: windows 3.11 job / step 35 / 32 -> 39 / 36, 3.12 -> 38 / 35; `gate_leg_margin.py --replan` goes from two TIGHT legs to none (least margin 4.1 min). A cap holds no slot; a stalled windows leg can now hold one 3-4 min longer. **Rejected:** a seventh part (two more windows runners on every Gate run; the legs added for #10961 and #11392 turned tight again). |
| 2026-12-30 | #12585 | literal caps raised: cache-prune `prune` 10 -> 20 min, evidence-refresh `refresh` 60 -> 75, redos-recheck-sweep 90 -> 120 | Main was red (CI cap report run 52779932688): `prune` walled 7.8 of 10 min (1.3x, floor 1.5x). Its Prune step took 7m39s deleting about 870 caches one at a time (run 52737997191); the other nights sampled took 3-4 min or less. The other two sat at 1.51x (39.7 min, 59.6 min) on the same report, 0.4 min from red. Caps only: a normal run holds no extra slot, a hung one can hold it longer |
