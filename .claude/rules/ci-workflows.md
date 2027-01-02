---
description: "How to write or change a GitHub Actions workflow here: reach only the PRs it can affect, install only what runs, measure the cost"
paths:
  - ".github/workflows/**"
---
# Writing or changing a workflow (owner 2026-10-24)

CI is the factory's bottleneck: every job runs on one shared pool of GitHub-hosted runners for the whole squid-protocol
account, 40 at once since 2026-11-22 (it was 20; on 2026-10-24 40-70 jobs queued behind it, waits up to 37 min). Queues
are short since the raise, but a busy day still fills it, and a job a PR did not need delays every other PR. Treat speed as part of the change, not a follow-up.

1. **Reach: run only where a change can affect the result.** A PR-triggered workflow decides in a plan job, from the
   changed files, what it runs. Use `tests/tools/change_classifier.py` (`area()`, the docs-read-by-tests list) and a
   `*_plan.py` beside the existing ones (`ground_truth_plan.py`, `det_sweep_plan.py`, the suite plan, `sweep_plan.py`).
   Never use broad `paths:` like `gitgalaxy/**` or `gitgalaxy/standards/language_standards/**` as the selector: a
   COBOL rule edit must not start the Rust, Go and Java gates. Per-language gates select by the changed language.
   A required check whose plan says "nothing to run" reports success; no workflow-level `paths-ignore` on a required check.
   The plan never skips a job that reads a changed path (over-run, never under-run), and its tests pin both directions.
2. **Install only what the selected gates use.** Toolchain and dependency steps are conditional on the plan
   (`if: contains(needs.plan.outputs.gates, 'rust')`), cached with `actions/cache` keyed by the pin, and fetched once.
3. **Fewer runner requests.** Each job is a queue wait. Prefer one job with parallel lanes over many small jobs when
   setup is short (#5501 measured 5 jobs slower than 1); shard only work that is long in itself.
4. **Drafts and re-pushes.** Heavy jobs skip drafts (#5104, `docs/ci.md`); PR runs set
   `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` so a new push frees the runner.
5. **Measure it, in the PR body.** For a new or changed PR workflow give: runner-minutes per run (from its recent runs
   or `tests/tools/pr_runner_cost.py`), the share of recent PRs it would run on (replay the plan over the last ~50 merged PRs, as
   `sweep_plan.py --replay` does), and the before/after when the change is a speed change. A new gate adds load to every
   PR it reaches: say why it is worth that, and what it skips.
6. **Spend time on speed.** When you touch a workflow, look at its slowest step in the last runs and cut it (cache,
   narrower corpus or `--samples`, parallel lanes, a cheaper pre-check) before adding more steps.

Edits to `.github/workflows/*` are in scope under the owner's standing grant (2026-10-24), except the shepherd's own
workflows (`shepherd-*.yml`), which still need the owner's OK per PR. Workflow traps (YAML, `run:` quoting, retries):
`.claude/rules/python-test-traps.md` ("CI and workflow traps"); merge labels and the critical path: `docs/ci.md`.

**A new network command in a workflow step (`git fetch` included) goes through `tests/tools/ci_retry.sh`,** or
`test_ci_network_inventory.py` fails (#9984).
**After adding or removing a network step in a workflow (an artifact upload or download included)** run
`python tests/tools/ci_network_inventory.py --write`: `pr_gates --fast` passes while that test fails (#12356).

**`test_suite_shard_plan.py` reads every workflow line with `--splits ` that does not start with `#` as a pytest
run**, trailing comments included (#12823).

**A golden group merge can leave `tests/tools/docs_read_by_tests.txt` stale on main**, which fails the `derived`
gate on later PRs: run `python tests/tools/change_classifier.py --write` (#12918).

**A `muninn.yml` suppression matches on ANY of its selectors:** `id` + `rule-id` hides every finding under the path and that rule in every file (it hid our workflows and all private-key hits for six months). Use one selector form per entry; an exception for one rule in one file goes in `zizmor.yml`, `.poutine.yml` or `.checkov.yaml`, or a `fingerprint`. `test_muninn_scope.py` checks it.

**An oracle tool installed by apt (`universal-ctags`) pins its runner image, never `ubuntu-latest`** (#8158): the label moved
noble -> resolute (ctags 5.9 -> 6.2.1) and every doom-rosetta golden diff went red on every PR, while main (which does not run
the check) looked green. `test_a_job_that_installs_ctags_runs_on_a_pinned_image` pins it.

**A job whose result is compared with a committed file uses `setup-python`:** `ubuntu-latest` moves its default `python3`
without a repo change (#11042).

**An `actions/cache/save` key that calls `hashFiles` on a `*` glob can differ from the looked-up key** once the job has run
Python: save under the lookup step's `cache-primary-key` (#12742).

**Renaming a job leaves its old name in the CI time watch.** A nightly-only name goes once the latest nightly no longer
lists it. A job measured on pull requests stays in the median of its recent runs: drop its old key from
`tests/ci_time_baseline.json` in the renaming PR (#12865).
