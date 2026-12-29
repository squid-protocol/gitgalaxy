"""#5862: the nightly Evidence Refresh renews stale det_mutation ledgers (`det_mutation.py refresh`), so `current` holds
without a PR per port. The class: a ledger stale on an input fingerprint that nothing refreshes on a schedule. These
tests pin the wiring: the job exists, its ledgers reach the bot PR, a wrong claim blocks auto-merge, a moved port only warns.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "evidence-refresh.yml"


@pytest.fixture(scope="module")
def jobs():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]


def minutes(value):
    """A timeout as minutes: the literal, or the literal fallback of a planned `${{ fromJSON(... || '150') }}` (2026-11-23:
    job_cap_plan.py plans det-mutation's cap from its measured wall time; with no history the fallback is what runs)."""
    if isinstance(value, int):
        return value
    return int(re.search(r"\|\|\s*'(\d+)'", value).group(1))


def steps_text(job):
    return "\n".join(str(s.get("run", "")) + str(s.get("uses", "")) for s in job["steps"])


def test_the_job_refreshes_the_ledgers_on_the_pinned_commit(jobs):
    job = jobs["det-mutation"]
    assert job["needs"] == "lane" and "defer != 'true'" in job["if"]
    assert "timeout-minutes" in job
    assert "det_mutation.py refresh" in steps_text(job)
    checkout = next(s for s in job["steps"] if s.get("uses", "").startswith("actions/checkout@"))
    assert checkout["with"]["ref"] == "${{ needs.lane.outputs.sha }}"


def test_a_moved_port_warns_and_any_other_failure_fails_the_job(jobs):
    job = jobs["det-mutation"]
    step = next(s for s in job["steps"] if s.get("id") == "detmut")
    assert step.get("continue-on-error") is True
    assert "-eq 2" in step["run"] and "::warning" in step["run"] and 'exit "$rc"' in step["run"]
    assert any(s.get("if") == "steps.detmut.outcome == 'failure'" for s in job["steps"])


def test_the_lane_runs_the_moved_ports_within_a_budget_under_the_job_timeout(jobs):
    """A ledger whose det port moved stays stale until `run` records it: the lane runs them, oldest first (#5862)."""
    job = jobs["det-mutation"]
    step = next(s for s in job["steps"] if s.get("id") == "detmut")
    assert "--run-moved" in step["run"]
    budget = int(step["run"].split("--budget-min")[1].split()[0])
    assert (
        0 < budget <= minutes(job["timeout-minutes"]) - 20
    )  # setup, the oracle image and one case that runs past its estimate


def test_the_ledgers_reach_the_refresh_job_and_the_generated_branch_not_the_bot_pr(jobs):
    assert "det-mutation" in jobs["refresh"]["needs"]
    take = next(s for s in jobs["refresh"]["steps"] if s.get("id") == "detmut_in")
    # one artifact per shard (2026-11-07: the single runner ran past its limit), all merged into the refresh job
    assert take["with"]["pattern"] == "refresh-detmut-*" and take["with"]["merge-multiple"] is True
    assert "tests/equivalence/det_mutation" in steps_text(jobs["refresh"])
    shards = jobs["det-mutation"]["strategy"]["matrix"]["shard"]
    assert any(s.get("name") == "Keep the renewed ledgers" and s["with"]["name"] == "refresh-detmut-${{ matrix.shard }}" for s in jobs["det-mutation"]["steps"])  # fmt: skip
    assert f'--shard "${{{{ matrix.shard }}}}/{len(shards)}"' in steps_text(
        jobs["det-mutation"]
    )  # every shard of the matrix runs
    assert jobs["det-mutation"]["strategy"]["fail-fast"] is False  # one shard's failure keeps the others' ledgers
    cpr = next(s for s in jobs["refresh"]["steps"] if s.get("id") == "cpr")
    assert not [p for p in cpr["with"]["add-paths"].split() if "det_mutation" in p]  # L5 floats: never a PR
    publish = steps_text(jobs["publish-report"])
    assert "--stamp detmut-runs" in publish
    for name in ("det-mutation", "refresh", "cluster-audit"):
        assert "det_mutation.py fetch" in steps_text(jobs[name]), name


def test_a_failed_ledger_job_blocks_auto_merge(jobs):
    steps = jobs["refresh"]["steps"]
    auto = next(s for s in steps if s.get("name", "").startswith("Enable squash auto-merge"))
    assert "steps.shardloss.outputs.failed == 'false'" in auto["if"]  # #8590: markers, not the job result
    assert "--auto --squash" in auto["run"] and "shepherd:" not in auto["run"]  # #6693: own auto-merge, no label
    rehome = next(s for s in steps if s.get("name", "").startswith("Advance gitgalaxy to latest origin/main"))
    cpr = next(s for s in steps if s.get("id") == "cpr")
    assert steps.index(rehome) < steps.index(cpr) < steps.index(auto)
    hold = [s for s in steps if "steps.shardloss.outputs.failed != 'false'" in str(s.get("if", ""))]
    assert hold, "the run must fail when the ledger job failed"


def test_the_artifact_step_takes_only_ledger_json(jobs):
    step = next(s for s in jobs["refresh"]["steps"] if s.get("name", "").startswith("Put the renewed det mutation"))
    assert "! -name '*.json'" in step["run"] and "-type l" in step["run"]


def test_a_run_published_meanwhile_is_never_copied_over(jobs):
    """#11193: every hand-over is snapshot -> stage -> adopt, so a ledger only replaces the one it was derived from."""

    def run(job, name):
        return next(s for s in jobs[job]["steps"] if s.get("name", s.get("id", "")).startswith(name))["run"]

    shard = run("det-mutation", "Renew the stale det mutation")
    assert (
        shard.index("det_mutation.py fetch") < shard.index("det_mutation.py snapshot") < shard.index("refresh --shard")
    )
    assert "det_mutation.py stage" in run("det-mutation", "Stage the ledgers")
    fetch = run("refresh", "Fetch the published det mutation")
    assert fetch.index("det_mutation.py fetch") < fetch.index("det_mutation.py snapshot")
    assert "det_mutation.py adopt" in run("refresh", "Put the renewed det mutation")
    assert "det_mutation.py stage" in run("refresh", "Stage the det mutation runs")
    publish = run("publish-report", "Publish the det mutation runs")
    assert publish.index("det_mutation.py fetch") < publish.index("det_mutation.py adopt") < publish.index("publish --stamp")  # fmt: skip
    assert '"${runs[@]}"' in publish  # only what was adopted is pushed
    for job in ("det-mutation", "refresh", "publish-report"):
        for step in jobs[job]["steps"]:  # no raw copy of ledgers over the fetched ones
            assert not re.search(r"cp -r [^\n]*det_mutation(_auto)?\b(?!_receipts)", step.get("run", "")), step["name"]
            assert step.get("with", {}).get("name") != "detmut-runs" or "equivalence" not in step["with"]["path"]


def test_the_blocker_feed_failure_fails_the_run_after_the_records_are_kept(jobs):
    """#5054: a leak (or a leak scan that did not run) must turn the run red, but only at the last step."""
    steps = jobs["refresh"]["steps"]
    feed = next(s for s in steps if s.get("id") == "feed")
    assert feed.get("continue-on-error") is True and "--require-sources" in feed["run"]
    final = next(s for s in steps if s.get("name") == "Fail when a re-proof failed")
    assert "steps.feed.outcome == 'failure'" in final["if"]
    assert steps.index(final) > steps.index(feed)


def test_the_survey_includes_the_cics_crucible_clone(jobs):
    steps = jobs["refresh"]["steps"]
    survey = next(s for s in steps if s.get("id") == "survey")
    assert '--crucible "$GITHUB_WORKSPACE/cics-crucible"' in survey["run"]
    feed = next(s for s in steps if s.get("id") == "feed")
    assert '--extra-root "$GITHUB_WORKSPACE/cics-crucible"' in feed["run"]


def test_a_full_dispatch_stands_down_while_the_bot_pr_checks_run(jobs):
    """#6693: a dispatch must not force-push the full-lane bot PR while its head's checks are running."""
    lane = jobs["lane"]
    gate = next(s for s in lane["steps"] if s.get("id") == "full_gate")
    assert "!inputs.force" in gate["if"] and "auto/evidence-refresh-full" in gate["run"]
    assert 'select(.status != "completed")' in gate["run"]
    assert "full_gate.outputs.defer" in lane["outputs"]["defer"]
    assert "defer != 'true'" in jobs["db2-part"]["if"]
    for name in ("sweep", "records", "det-mutation", "refresh"):
        assert "defer != 'true'" in jobs[name]["if"], name
    on = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    assert "force" in on[True]["workflow_dispatch"]["inputs"]  # PyYAML reads the key `on` as True


def test_a_hung_refresh_ends_inside_the_job_so_the_renewed_ledgers_are_kept(jobs):
    """#8509: the step's own timeout sits between its run budget and the job limit, so the always() steps still run."""
    job = jobs["det-mutation"]
    step = next(s for s in job["steps"] if s.get("id") == "detmut")
    budget = int(step["run"].split("--budget-min")[1].split()[0])
    assert budget < minutes(step["timeout-minutes"]) < minutes(job["timeout-minutes"])
    after = job["steps"][job["steps"].index(step) + 1 :]
    assert [s.get("if") for s in after if s.get("name") in ("Stage the ledgers this job wrote", "Keep the renewed ledgers")] == ["always()", "always()"]  # fmt: skip


def test_fingerprint_only_moves_travel_as_receipts_not_in_the_bot_pr(jobs):
    # #8033: published receipts -> refresh --receipts -> per-shard artifact -> merge -> publish to `generated`
    receipts = "tests/equivalence/det_mutation_receipts.json"
    fetch = f"generated_branch.py fetch {receipts}"
    shard = jobs["det-mutation"]["steps"]
    run = next(s for s in shard if s.get("id") == "detmut")["run"]
    assert "--receipts" in run and run.index(fetch) < run.index("det_mutation.py refresh")
    stage = next(s for s in shard if s.get("name") == "Stage the ledgers this job wrote")["run"]
    assert f"receipts={receipts}" in stage and '"$out/receipts/shard-${{ matrix.shard }}.json"' in stage

    steps = jobs["refresh"]["steps"]
    names = [s.get("name", "") for s in steps]
    put = names.index("Put the renewed det mutation ledgers in place (#5862)")
    merge = names.index("Merge the det mutation receipts (#8033)")
    report = next(i for i, s in enumerate(steps) if s.get("id") == "report")
    assert put < merge < report and steps[merge]["if"] == "always()"  # pruned against the new ledgers
    assert steps[merge]["run"].index(fetch) < steps[merge]["run"].index("det_mutation.py receipts")
    keep = next(s for s in steps if s.get("with", {}).get("name") == "detmut-receipts")
    assert keep["with"]["path"] == f"gitgalaxy/{receipts}"
    cpr = next(s for s in steps if s.get("id") == "cpr")
    assert receipts not in cpr["with"]["add-paths"].split()

    publish = steps_text(jobs["publish-report"])
    assert "--stamp detmut-receipts" in publish and receipts in publish


def test_stating_the_survivors_ends_inside_its_step_and_still_writes_the_summary(jobs):
    """#12392: the step was killed at its limit, so its summary was lost. facts-all's budget < `timeout` < the step."""
    step = next(s for s in jobs["refresh"]["steps"] if s.get("name", "").startswith("State the renewed ledgers"))
    run = step["run"]
    budget = int(run.split("--budget-min")[1].split()[0])
    grace, limit = (int(x) for x in re.search(r"--kill-after=(\d+) (\d+)m", run).groups())
    assert 0 < budget < limit and limit * 60 + grace < step["timeout-minutes"] * 60
    assert '"$rc" -eq 124' in run and '"$rc" -eq 137' in run and "::warning" in run
    assert run.index("-eq 124") < run.index("GITHUB_STEP_SUMMARY") < run.index('exit "$rc"')
    assert "budget of" in run.split("grep -E")[1].split("\n")[0]
