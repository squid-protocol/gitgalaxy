---
description: "Guidelines and traps to avoid when updating golden masters"
# Always loaded (no `paths`): blessing runs as a shell command that reads none of these files.
---
# Golden Master Generation Guidelines

**A PR that moves output does not have to bless (#9119).** Label it `golden:owed` and commit no snapshots. Its golden checks
stay red and ci-gate waits. Once it has `shepherd:merge` and every other check is green, `golden-group.yml` combines it with
other owed PRs, blesses once on GitHub's runners and merges them together. `golden:needs-fix` means the bless disagreed with
what the members showed: read the comment, fix the PR it names. A PR that edits a workflow cannot join: bless it as below.
Map positions, PageRank, the unreferenced ratio and the repo z-score no longer cause it by themselves: if it lists one, its cause did not move.

**CRITICAL INSTRUCTION: Bless only via `tests/tools/box/golden-lock.sh python tests/tools/crucible_check.py --update --yes`** (both legs, CI-matched venvs). Never run `update_golden_master.py` from a personal venv (py3.12 vs the CI pin gave ~2.9k phantom diffs, #4258).

### 1. Untracked File Poisoning
`GalaxyScope` scans the local filesystem. Untracked scratch files or shadow clones (an internal `language-crucible/` checkout) get baked into the local `golden_master_audit/` fixture, and the clean CI checkout then mismatches by hundreds of lines.
* **Rule:** Keep scratch files outside the repo (`/tmp/gitgalaxy-scratch/`) and bless in a clean worktree. Never `git clean -fdx` in the primary checkout: it deletes `.crucible_venvs/` (the CI-matched bless venvs).

### 2. Environment Symmetry & Local Bypasses (The Timeout Trap)
`GalaxyScope` uses a hardcoded 60-second `SIGALRM` ReDoS fuse. Slower CI runners may timeout on large files (like `frames.ts`) even if your local CPU doesn't, yielding `0` results on CI versus your locally generated master. Temporarily editing the local fuse to bypass the timeout locally guarantees a CI mismatch.
* **Rule:** NEVER bypass test configurations, timeouts, or constraints locally. If an execution timeout is tripping, you must increase the timeout in the committed codebase (e.g., `gitgalaxy/galaxyscope.py`) so the CI and local environments behave symmetrically.

### 3. Ghost Clones (Language Crucible Location)
The test scripts resolve the `LANGUAGE_CRUCIBLE_PATH` corpus relative to the repo. If cloned inside the repo directory, it becomes untracked and poisons the scanner.
* **Rule:** Ensure the `language-crucible` corpus is cloned as a **sibling** directory (e.g., `../language-crucible`) to the repo, never inside the repository root.

### 4. Worktree env for the bless
* `golden-lock.sh` and `heavy-run.sh` exec `python` by name: put the selfscan venv's bin dir on PATH (re-export it in EVERY Bash call: a worker shell loses it between calls) or they fail with
  `python: No such file` (#5426, #5528). `audit_check.py` shells out to `mypy` the same way (FileNotFoundError 'mypy').
  A `bg-job.sh` command needs it too: put the bin dir on PATH before the `env_check.py --exports` eval (#12272).
  `pr_gates.py --ratchets` runs its checks with the interpreter that launched it: put the selfscan bin dir FIRST, ahead of
  any tool dir with its own `python`, or ratchets fail or skip (#10057).
* `heavy-run.sh` passes your environment through and sets no `PYTHONPATH`: the preset one names one checkout, so for
  another pass it explicitly (`heavy-run.sh env PYTHONPATH=<checkout> python ...`), or the tool imports that other
  engine (#10057).
* The box's local `keyword-rosetta` checkout (the `pr_gates` default) can be months old and report false regressions:
  audit against a git worktree of its `origin/main` via `KEYWORD_ROSETTA_PATH` (#10068), not a `git archive` export:
  the fidelity-table freshness test fails on corpus sha "unknown" (#10999).
  `/srv/storage_16tb/projects/keyword-rosetta-main-wt` on the owner's box is not that worktree: its gitdir is missing, and
  a unicode-gauntlet test can fail in `pr_gates` against it. Make a fresh one (#12440).
* `crucible_check.py` from a worktree needs `LANGUAGE_CRUCIBLE_PATH`, `CICS_CRUCIBLE_PATH` and `ESTATE_CRUCIBLE_PATH` set
  to the sibling checkouts (`/srv/storage_16tb/projects/gitgalaxy/<name>` on the owner's box; run `sync-pins.sh` first).
  A background shell loses them: pass them explicitly (#5426, #5435, #5471).
* Before blessing a golden after a pack or callgraph-oracle change, diff the engine-only edge list between the old and new pack (#8938).
* The golden scan reads all repos together: after a call-graph change, diff the combined scan for cross-repo edges, not
  only each repo alone (#12404).
* Never run `rebless_batch.py` or any bless under `heavy-run.sh` (`golden-lock.sh` alone): its `doom_rosetta_check.py`
  step takes a heavy slot itself, and on a one-slot box waits on yours forever (#12399).
* An aperture change can move a pinned corpus's ground truth with the pin unchanged: check the language baseline when an
  aperture PR merges (#5481, #5504).
* A fast lane that skips the detector on an ambiguous-extension `.h` file gets the file banished by
  `statistical_auditor`; skip only the Security Lens (#5441).
* `crucible_check.py` on pristine HEAD can show ~11k differences when box load is above 6: compare against an
  unchanged-engine control before reading drift as yours (#6298). `doom_speedrun.py scan` reuses `<work>/scans/<engine-sha>`
  at the same HEAD: `rm -rf` it to rescan after an engine edit (#6298). A frozen-engine run must override `PYTHONPATH` (the preset one points at main) or it silently regenerates at main (#8340).
* Format with the CI-pinned ruff, not the selfscan venv's: the venv's ruff (0.16) differs from CI's (0.17.8) and reformats
  unrelated lines (`det_mutation.py`). Call `~/.cache/gitgalaxy/ruff-0.17.8/bin/ruff format <file>` directly
  (`pr_gates.pinned_ruff_lint(env)` takes an env argument), and revert hunks outside your change (#10244, #10293, #10433).
* `pr_gates --ratchets` fails `estate` and `fact-crosscheck` with a pin mismatch when the estate-crucible checkout trails
  the pin: run `sync-pins.sh`, then `--only-ratchets estate fact-crosscheck` (#10244). `*_CRUCIBLE_PATH` can be empty in a
  worker: export all three before `crucible_check.py` (#10263).
* A new `job_flow` row kind moves both golden legs through GenApp's JCL even when `job_dds` and refusals do not: run
  `crucible_check.py` before calling a parser change golden-neutral (#10196).
* `det_port.py check` in a worktree can list ~120 ports for `DatasetResolver.java` drift unrelated to your change:
  re-prove only the ports whose diff names a file you edited (#10371).
* Long jobs: `bg-job.sh start NAME -- tests/tools/box/heavy-run.sh ...` needs the full path to `heavy-run.sh` (not on PATH,
  exit 127, #10194). `bg-job.sh start` takes no `--timeout`: it is
  read as the command and the job dies at once; bound the wait with `bg-job.sh wait NAME SECONDS` (#12678). A `bg-job.sh wait` over 10 minutes is killed and takes a `( gate1; gate2 ) &` chain with it: start each
  long gate with its own `bg-job.sh start` (#10782). `heavy-run.sh` has nproc/4 slots (1 on the 6-core box): a job can
  queue 40+ minutes behind another worker's `pr_gates` or `proof_sweep`, so start it at once and do other work
  (#10648, #10834). Foreground `heavy-run.sh pytest` of `test_det_dli.py` or a Java-probe file (`test_jcl_forged_dataflow_4891.py`)
  passes 600 s: run `-k` subsets or a bg-job (#10239, #10260). `test_det_dli.py` E2E tests skip silently without
  `EQUIVALENCE_E2E=1` and the `equivalence_env.py --shell` environment (#10250). `bg-job.sh` has no `stop`: to stop a
  job you started, signal its process group (`kill -TERM -- -<pid>`, the pid `start` recorded) (#12875).
* In a fresh setup run `import_graph_accuracy.py --fetch-only` before `engine_ship_check.py --owed`, or the call-link
  checks fail with `callgraph_refs: not fetched` (#12810).
* Blanking text in Prism can join surrounding words into a fake declaration: compare function name/line sets before
  accepting a bless (#10531).
* Killing a first `crucible_check.py` run while it builds `.crucible_venvs/` leaves `full_precision` without tiktoken, and
  the next bless silently writes the zero-dependency fixture twice: delete that venv and rerun (#10878).
* keyword-rosetta is at `/srv/storage_16tb/projects/keyword-rosetta` on the owner's box, not under `projects/gitgalaxy/`.
  The selfscan venv lacks `networkx`, so it scans that corpus in zero-dependency mode and still passes: use
  `v6/.crucible_venvs/full_precision` with `PYTHONPATH` on your worktree, as its CI runs full precision (#10245, #10596,
  #10863).
* That same venv can carry an old `tree-sitter-language-pack` (1.15.8 where CI had 1.29.0), and a DOOM-rosetta bless from
  it adds false `callgraph_precision` / `unscored` summary diffs: bless that one from a scratch venv built from
  `ci/requirements` (#12320).
* A Kotlin extraction change (code shared with Scala included) also moves DOOM-rosetta, where `kocoa-doom` is Kotlin,
  and `crucible_check.py` does not cover it: run `doom_rosetta_check.py --only kocoa-doom` from such a venv (#12500).
* `git commit` / `fetch` can take minutes and print `task gc failed` (a stale `HEAD.lock` under the primary's
  `.git/worktrees` breaks auto-gc); the command still succeeds. Never remove another session's lock (#10457).
* `git diff` shows the golden JSON parts as binary: use `git diff --text` to attribute a bless (#11275).
* `GITGALAXY_DISABLE_GIT_HISTORY=1` (needed to bless) fails three `test_chronometer` tests in `pr_gates --fast`: unset
  it for the gates (#11798).
* A one-unit change of the repo z-score moves every row hash in the golden `graph_sqlite` snapshot (#11798).
* `pr_gates` installs every checkout into one shared mypy venv (`~/.cache/gitgalaxy/mypy-*`): concurrent runs can break
  each other's install. Check `.editable-root` and rerun before suspecting your branch (#11804).
* After a long gate run, fetch the PR branch again before pushing: another session may have pushed the same fix (#12052).
  Fetch it before a conflict fix too: the mechanical re-bless can land the same merge meanwhile (#12766).
* In a worktree, `equivalence_env.py --shell` can point `LANGUAGE_CRUCIBLE_PATH` at a stale checkout under
  `/home/joe/gitgalaxy`: set it after the eval (#12766).
* `pr_gates --fast` can crash in the shared `~/.cache/gitgalaxy/mypy-*` venv (`pip install -e` TypeError on a
  distribution with no version): use a private venv with CI's ruff and mypy pins, first on PATH (#12098).
* The keyword-rosetta path above did not exist on the owner's box on 2026-12-27; the checkout was at
  `/home/joe/nyx_projects/keyword-rosetta` (#12269, #12451). Check which exists before setting `KEYWORD_ROSETTA_PATH`.
* `pr_gates --ratchets` runs `port-surface` in the fixed `/tmp/gitgalaxy-port-surface`, which can fail with
  `FileExistsError`: recheck with `port_surface.py equivalence --check --work <private dir>` (#12310).
* `sync-pins.sh` and `crucible_check.py` do not show which call edges moved: scan the corpus folder with a `git archive`
  of the base engine too and diff `fcall_data` (#12371).
* `doom_rosetta_check.py` runs longer than 10 minutes: start it with `bg-job.sh` (#12456).
* `engine_ship_check.py --bless` refuses uncommitted engine files. Run the pinned `ruff format` before it: a format-only
  engine commit afterwards drops the pass and costs a second run (#12604).
* A merge of main that changes the engine keeps only PASS results, so recorded SKIPs (the TypeScript / JavaScript call
  links without `tsc`) are dropped and `--status` says there is no local pass: rerun
  `engine_ship_check.py --only call-links-typescript call-links-javascript` (#12701).
* It waits silently on the golden lock (empty log, no CPU): `lslocks | grep golden` shows who holds it (#12633).
* Its `--bless` reports PASS even when a DOOM summary gets worse (`expected_fails_met` false, more engine-only edges): read
  the summaries in the blessed `tests/golden_doom_rosetta/` files (#12613).
* `rebless_batch.py` can wait on the golden lock for over an hour, and a source PR can merge meanwhile: recheck every
  batched PR's state after it returns (#12577).
* For a base-engine scan from your worktree use `env -C <base> python -m ...`: `python -m` puts the current directory
  ahead of `PYTHONPATH` (#12634).
* `engine_ship_check.py` takes the golden lock itself: wrapped in `golden-lock.sh` it deadlocks on `WAIT golden.lock`
  (#12690).
* `sync-pins.sh` also waits silently on the golden lock: run inline ahead of `bg-job.sh start`, it looks like a hung gate
  (#12735).
* A golden group PR red on `rosetta-audit`: no member carried `rosetta:rebless-owed` (the group takes the label from its
  members). Prefer re-planting with a form that both the old and the new engine count (#12776).
* `rebless_batch.py` blesses with the selfscan venv, whose older tree-sitter pack moved `helion` and `room4doom` falsely:
  recheck moved DOOM-rosetta goldens with a venv built from `ci/requirements` (#12794).
