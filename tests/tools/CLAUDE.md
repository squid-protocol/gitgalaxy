# tests/tools: CI and fleet tooling, with their tests

Every `.py` here is a standalone script AND an importable module. There is no package (no `__init__.py`): tools and
tests import each other by bare module name, and each one puts this directory on `sys.path` itself so the import
works from any caller (pytest, a script, a test in another directory such as `tests/core_engine/`):

```python
sys.path.insert(0, str(Path(__file__).resolve().parent))  # in tests/tools/test_ci_digest.py and ci_digest.py
import ci_digest as cd  # noqa: E402
```

A tool that also imports `gitgalaxy` inserts the repo root first (`# noqa: E402`), or a shared venv's editable
install of another checkout runs silently (`CLAUDE.md`). Keep test basenames unique across `tests/` (no packages,
so pytest imports each test by bare name; there are no duplicates today). Most tools
document their commands in the module docstring: read the first 20 lines before grepping.

## Map by purpose (entry points first)

- **PR gates and ratchets:** `pr_gates.py` (every CI gate locally; `--fast`, `--ratchets`, `--only affected`),
  `audit_check.py` (ruff, mypy, dead-key and other baseline audits; `--regenerate`), `crucible_check.py` (golden
  masters, own venvs), `derived_check.py`, `time_ratchet.py`, `scope_check.py`, `preflight.py` (Java/mainframe PRs).
- **CI planners** (the `plan` job of a workflow; stdlib only): `change_classifier.py` (path to area, docs readers),
  `suite_select_plan.py`, `suite_shard_plan.py`, `ci_shard_plan.py`, `matrix_plan.py`, `sweep_plan.py`,
  `ground_truth_plan.py`, `det_sweep_plan.py`, `affected_tests.py` (local: the tests this branch can break).
- **Shepherd, main-watch, PR state:** `shepherd_gh.py` (label-driven merging; `decide()` is pure), `main_watch.py`
  (`ci-red-main` issues), `post_merge_dispatch.py`, `ci_digest.py` (what failed and the local repro),
  `pr_check.py` (merge readiness; holds the shared `gh_api` / `paged` / `gh_graphql` helpers), `merge_main.py`.
- **Equivalence, det ports, Db2:** `equivalence.py` (COBOL vs Java on recorded inputs; `equivalence_common.py` is
  the leaf it builds on), `equivalence_cics*.py`, `equivalence_db2.py`, `equivalence_env.py --shell` (env + JDK 17),
  `det_port.py`, `det_mutation.py` (L5), `proof_sweep.py` (re-prove every port), `mutation.py`, `ladder_refresh.py`, `s2_step_accounts.py`
  (every `EXEC` step of an S2 job case's JCL is run, assumed, bypassed or a listed gap).
- **CICS:** `cics_crucible.py` (runner against cics-crucible), `cics_census.py` (`check`, `survey`, `blockers`),
  `cics_preflight.py`, `cics_spec_status.py`. Census runs: `census_nightly.py`, `census_check.py`.
- **Family validity** (#8863): `family_oracle.py` (does each signal count what its name says), the
  `family_oracle_*.py` language specs, `family_decoy_runner.py`, `family_planted_runner.py`, `family_sweep_nightly.py`,
  `family_validity_refresh.py` (main regenerates the planted and SOP-001 decoy rows; a PR is gated on regressions only).
- **Call graph and accuracy:** `callgraph_check.py` (the chain in one command), `call_graph_accuracy.py`,
  `call_graph_resolution.py`, `tri_comparison_*.py`, `ground_truth_ledger.py`, `fact_crosscheck.py`.
- **Reports and generated docs:** `generated_docs.py` (pages rendered in CI, never committed), `generated_branch.py`
  (`show` reads bot output from the `generated` branch), `progress_report.py`, `evidence_report.py`, `port_blockers.py`.
  `baselines_register.py`: what each data file at `tests/` root is and how to regenerate it (published as
  `docs/agents/baselines-register.md`; `--check` fails on an undescribed file).
- **Crucible pins:** `crucible_pins.py` (`get`, `check`, `sync`; reads `tests/crucible_pins.toml`).
- **Gate controls:** `gate_controls.py` (every check that can hold a PR and the test proving it can fail),
  `canary_control.py` (weekly real PR with planted defects), `review_controls.py` (defects only a reviewer catches).
- **`box/`** (the shared machine): `heavy-run.sh` (one of N slots for heavy work), `golden-lock.sh` (exclusive lock,
  golden bless/check only), `box_status.py` (RED / YELLOW verdict before launching), `bg-job.sh` (detached job with
  pid, log and exit code), `wait-pids.sh`, `kill-by-cwd.sh` (instead of `pkill -f`), `setup-env.sh` + `env_check.py`
  (make a machine run the opt-in tests), `sync-pins.sh`. `box/ci_shepherd.py` is retired: fallback only.
- **`referees/`:** independent COBOL parsers scored against the engine (`referees/README.md`, `referees/run_panel.py`).
- **`doom_speedrun/`:** the DOOM port study harness (`doom_speedrun/README.md`). `devin/`, `ibm_wca4z/`,
  `thirdparty/` hold translator adapters; `go_callgraph/` is a Go helper program.

## Before you write a new tool

- Search here first (`ls tests/tools | grep <word>`): most needs already have a tool, often with a subcommand.
- GitHub calls: `from pr_check import gh_api, paged` (and `gh_graphql`). Do not add another private `_gh` helper;
  over a dozen copies exist already (`cache_prune.py`, `matrix_plan.py`, `ci_rerun_stats.py`, ...).
- "What did this branch change / what does it touch": use `change_classifier.py` (`area()`, `readers_of()`), not a
  new `git diff` parser.
- Put commands in the module docstring, take arguments with `argparse`, and write `test_<tool>.py` beside it.
- If your tool or test reads a file under `docs/` or `.claude/` (or any `*.md`), regenerate
  `tests/tools/docs_read_by_tests.txt` with `python tests/tools/change_classifier.py --write`;
  `test_change_classifier.py` fails when it is stale (`--check` tells you first).

## How to run

```bash
tests/tools/box/heavy-run.sh python tests/tools/pr_gates.py --fast       # lint, audits, gen-docs, derived (no goldens)
tests/tools/box/heavy-run.sh python tests/tools/pr_gates.py --ratchets   # every ratchet, with the update command per failure
tests/tools/box/golden-lock.sh python tests/tools/crucible_check.py --update --yes   # golden bless, after a real-scan proof
python -m pytest -q tests/tools/test_<tool>.py                            # one tool's tests; all of tests/tools is ~22 min (bg-job)
python tests/tools/box/box_status.py                                      # can the box take a heavy run now?
```

Use the project venv's python (`$PY` in `.claude/agents/gitgalaxy-pr-worker.md`), never a venv shared across worktrees.

## Traps

- Heavy work (pr_gates, a sweep, the full suite) goes through `heavy-run.sh`; golden bless/check goes through
  `golden-lock.sh` and nothing else does. Load-induced regex timeouts once faked 2,911 golden diffs (#4247).
- Never hand-edit golden fixtures or generated files; run their writer (`CLAUDE.md`, "The Differential Scan").
- Workflows and the churn fleet (outside this repo) call tools by path: `pr_gates.py`, `box/heavy-run.sh`,
  `box/box_status.py`, `branch_solver.py`, `strengthen.py`, `ladder_refresh.py`, `self_scan.py`. Never rename or
  move a tool without grepping `.github/workflows` and asking.
- `pr_gates.py --ratchets` prints "not available: why" for a skipped ratchet: that is a skip, not a pass.
- Never `git stash` in this repo, and never `pkill -f` (it kills your own shell): use `box/kill-by-cwd.sh`.
- A test calling a GitHub-reading tool's `main()` must monkeypatch its `gh` calls, or it shells out to `gh`
  (`test_shepherd_gh.py` case in `.claude/rules/python-test-traps.md`).
- `pr_gates.py --only-ratchets` takes space-separated names; a comma list is rejected as an unknown ratchet (#9982).
- `~/.cache/gitgalaxy/ruff-*/bin/ruff` matches several installed ruff versions and fails as an unknown subcommand: name
  the version pinned in `ci/requirements/lint.in` (#10022).
- Untested, read from the `suite_select_plan.py` docstring: a scan run in a child process may not show in the per-test
  coverage map, so a change to an engine module outside `core` / `standards` may not select a gate that scans that way
  (#9954).
- keyword-rosetta: its `tools/rebless.py` refuses the javascript and java manifests (no round-trip), so edit those two as
  text. `rosetta_audit.py` takes `--corpus` and has no `--ci`; run `verify_language.py` without `--report` to see only
  mismatches (keyword-rosetta#193).
- `redos_recheck.py --all` runs out of its time budget before most patterns: to compare verdicts, call `judge()` on just
  the subset (#10558).
- `port_blockers.json` takes one entry per issue (`test_port_blockers.py`): extend the existing summary (#10749).
- `graph_shape_coverage.py mine --lang X` replaces the file-wide `about` block of `docs/graph_shapes/pool_counts.json` with
  that run's local roots: mine with `--out <scratch>` and copy only that language's entry (#10750, #10761).
- A workflow Main Watch subscribes to may not use a `workflow_run` trigger (`test_main_watch.py`); use a schedule (#10800).
- A history study on a shallow clone silently loses changes (boundary commits look parentless): use full clones (#10865).

## Deeper docs

`docs/ci.md` (workflows, shepherd, planners), `.claude/agents/gitgalaxy-pr-worker.md` (worker checklist, box tools),
`.claude/rules/python-test-traps.md`, `.claude/rules/golden-master-guidelines.md`, `docs/agents/differential-scan.md`.
Skills: `ci-push-checklist`, `box-capacity`, `det-port`, `family-validity-fix`.
