---
name: ship-pr
description: Take a finished branch to a green pull request on GitGalaxy from a headed session. Pick the local checks from the files that changed, run them before the push, write the body, then hand the PR to pr_ship.py. Use before the first push of any PR, before pushing a fix to a red one, and when the owner says "open a PR", "push it", "ship it" or asks why PRs go red. Churn workers follow gitgalaxy-pr-worker.md instead.
---

# Ship a PR that is green the first time

From 2026-12-20 to 12-23, 10 of 44 headed PRs went red against 25 of 201 churn PRs. Churn workers have a checklist before the
push; headed sessions had none. Most of those reds were a check that also runs locally.

`$PY` is the project venv's python. Run from your worktree, with `origin/main` fetched. Never run two heavy checks at once
(`box-capacity` skill).

## 1. Every PR

```sh
git diff origin/main --stat                                  # only your files
tests/tools/box/heavy-run.sh $PY tests/tools/pr_gates.py --fast
$PY tests/dead_key_audit.py --ci
$PY tests/doc_refs_audit.py --ci
```

`--fast` covers ruff, mypy, X-Ray, secrets, workflow files, stale derived records and the tests your change reaches. It does
not run the two audits below it, or anything in step 2. It can take over ten minutes: start it with `tests/tools/box/bg-job.sh`. "Skipped" and "not available" are not passes: say so in the PR.

## 2. By what changed

| Changed | Also run | Seen red |
|---|---|---|
| A regex under `gitgalaxy/` | `npm ci --ignore-scripts --prefix ci/recheck`, then `$PY tests/tools/redos_recheck.py --base origin/main` | #11692, #11840 |
| Language rules, `detector.py`, `prism.py`, resolver, imports | `$PY tests/tools/engine_ship_check.py --bless` (section "Engine changes" below), `$PY -m pytest -q tests/planted/ tests/extraction/languages/test_<lang>* tests/extraction/languages/*boundary* tests/core_engine/test_signal_label_comments.py tests/tools/test_family_validity_refresh.py tests/tools/test_family_oracle_*.py` | #11840, #12412, #12484, #12539, #12560 |
| A workflow's `paths:`, or a new shared module an audit script imports | add the path to `EVERYTHING` in `tests/tools/accuracy_audit_plan.py`, then `$PY -m pytest -q tests/tools/test_accuracy_audit_plan.py tests/tools/test_graph_ledger.py tests/core_engine/test_pipeline_pins.py` | #12699 |
| A step in `small-audits.yml`, `ruff-audit.yml` or `mypy-audit.yml` | `$PY -m pytest -q tests/tools/test_audit_skip_plan.py`: every step must follow the plan's `mode` | #12708 |
| A graph-shape catalog | `$PY -m pytest -q tests/tools/test_graph_shapes.py -k every_entry_shape` | #12549 |
| A new or changed script in `tests/tools/` | `$PY -m pytest -q tests/tools/test_posix_only_imports_4934.py tests/test_source_reads.py`: no unguarded `fcntl` (CI also runs on Windows), no lossy text reads. `pr_gates.py --only affected` does not pick these two | #12493 |
| A new `^` or `$` arm inside a joined regex | write `(?<![^\n])` for `^`, `(?m:$)` for `$`: the `CodeQL` check blocks on its false alarm | #12347, #12484 |
| Call or import graph, or its corpus | `$PY tests/tools/call_graph_resolution.py <lang> --ci` | #11682 |
| `cobolrt` or `det/copy/` | the checklist in the `cobolrt` skill | #11779 |
| Java under `tests/java_targets/` | `$PY -m pytest -q tests/cobol_mainframe/test_cobolrt_api.py`; if it uses an internal member it must have, `cobolrt_api.py generate --promote-used` | #12664 |
| A port, case or evidence input | `$PY -m pytest -q tests/cobol_mainframe/test_evidence.py` | #11743 |
| Translator, harness, a ladder record or a ledger | `heavy-run.sh $PY tests/tools/pr_gates.py --ratchets` | |
| A test that reads a corpus | that test again with `GITGALAXY_MAINFRAME_CORPORA=/nonexistent`: CI's full suite has no corpora, so it must skip, not fail | #11837 |
| A test that starts Java | pass `-Dfile.encoding=UTF-8 -Dstdout.encoding=UTF-8` | #11692 |
| `galaxyscope.py`, the CLI or anything a scan imports | read the `scan-cost` result in CI first: it has no quick local run | #11838 |
| A `SKILL.md` | read the Muninn comment once the PR is ready: it skips drafts, and can flag a line you did not write | #11770 |

### Engine changes

`engine_ship_check.py` runs both golden sets, call names, call links, parsers and signal coverage in one go, with CI's package
versions. `pr_ship.py` refuses to push an engine change without its pass. #12484 was pushed five times to find those one by one.

**Default: do not bless.** Label the PR `golden:owed`, commit no snapshots, and run `engine_ship_check.py --owed` (about 5
minutes; no golden lock, no DOOM scans). `pr_ship.py` reads the label: the red golden checks are then expected, and exit 0
means everything else is green. Say in the PR body what should move and why. With `shepherd:merge` it is blessed and merged
with a group (`docs/ci.md`, "Golden groups"). Bless yourself only when the PR edits a workflow:

1. Commit the engine files first: the pass belongs to that engine.
2. Run it with `--bless`. Fix every failure and run it again: what passed is kept (`--again` reruns everything). A changed
   rule drops the pass.
   **Do not merge main again after a pass unless GitHub reports a conflict** (2026-12-30: a second merge voided a full pass
   and cost 67 minutes). If you must, the pass now survives, except for the snapshots your branch rewrote: rerun with `--bless`.
3. Read the golden movement and each "newly excluded" note, commit the goldens, push once.

### Large changes

- **Open the PR early.** Once the first slice works, mark it ready and let the full CI run. #12484 had about 60 commits on
  its branch before CI first saw it.
- **Freeze before the bless.** Decide what is in, then add nothing. Later work goes in the next PR.
- **Do not pause churn; hold only the PR that can collide** (owner, 2026-12-30). `churn stop` only stops new launches: the
  shepherd still merges open PRs. Before the bless, list the open PRs that touch `tests/golden_*`
  (`gh pr list --json number,mergeable,labels,files`) and check with `git merge-tree` which really conflict. If one could
  merge inside your bless and CI time, add `shepherd:hold` to it with a comment giving the reason and a line `Hold until: <UTC time, like 2027-01-02T14:30Z>`. Take it
  off when yours merges or the time is up. A PR about to merge goes first. Get the merge OK before the bless.
- **Never wait on load average.** Processes stuck on disk raise it while the CPU is idle. Read `/proc/pressure/cpu`: under
  about 10 for `avg60` is quiet. Give every wait a time limit, and report when it runs out.

A failure you think is not yours: `pr_gates.py --vs-main` labels it "caused by branch" or "pre-existing on main".

## 3. Open and ship

1. Commit named files only (`git add <file>`). Open a **draft** PR. The body says what changed and why, what you ran, and
   what you did not.
   **If the issue has a `- [ ]` list, report on it in the body**, one line per box this PR works on:
   `Checklist: done [c:<key>]`, or `Checklist: partial [c:<key>] -- <what is left>`. Name the issue with `Part of #N`, or with
   `Closes #N` only when every open box is done. The churn gate ticks the `done` boxes after the merge; don't edit the issue.
   33 of 35 headed PRs left this out, and their boxes stayed open. This prints the open boxes with their keys:

   ```sh
   gh issue view N --json body -q .body | python3 -c 'import hashlib, re, sys
   for t in re.findall(r"^\s*[-*]\s+\[ \]\s+(.*?)\s*$", sys.stdin.read(), re.M):
       print("[c:" + hashlib.sha1(" ".join(t.split()).lower().encode()).hexdigest()[:8] + "]", t[:100])'
   ```
2. `$PY tests/tools/pr_ship.py N` pushes, waits until GitHub has registered the runs, marks the PR ready and watches CI. Don't
   push and mark ready by hand: the draft's runs cancel the real ones (#11779). Exit 0 is green, 1 a failed check, 3 cancelled
   checks nothing replaced.
3. Merging is the owner's decision. When they approve it, add the `shepherd:merge` label and nothing else. Any later push
   drops that approval, so finish the fixes first. If you must push, take the label off first and put it back
   after: a push under the label makes the PR a draft and cancels its runs.

## 4. If it goes red

- A **cancelled** check is not a failure. Read the `ci-gate` line or the shepherd's digest comment for the real one.
- Fix every failure in one push, after rerunning the failing check locally. Each push to a ready PR costs a full CI run.
- `CONFLICTING`: `git merge origin/main` (no rebase). Take main's side of generated files, then regenerate them.
- A red that a local check would have caught and step 2 does not list: add the row in the same PR.
