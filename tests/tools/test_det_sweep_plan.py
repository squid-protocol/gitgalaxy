"""#6278: the Det Sweep plan runs the Db2 runners only when the Db2 area (change_classifier.db2_area) or a Db2 case moved.

Real file lists: the PRs that ran Db2 for nothing (a skill / register / agent-config / probe-test edit) plan none; a
harness-core change keeps the full non-Db2 sweep but drops the Db2 half; every Db2-area file keeps it.
"""

import ast
import re
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import change_classifier as cc  # noqa: E402
import det_sweep_plan as dsp  # noqa: E402

CASES = {"alpha": {}, "beta": {"port_from": "alpha"}, "dbcase": {"db2": {}}, "dbdep": {"db2": {}, "port_from": "alpha"}}


@pytest.mark.parametrize(
    "files",
    [
        [".claude/skills/ladder-slice/SKILL.md"],
        [".claude/skills/det-port/SKILL.md", ".claude/rules/mainframe-evidence-policy.md", "CLAUDE.md"],
        ["README.md"],
        ["docs/language_status/cobol.md", "docs/language_status/zos_probes.json"],
        ["tests/tools/test_zos_probes.py", "tests/tools/ladder_refresh.py"],
        ["gitgalaxy/core/detector.py", ".github/workflows/smoke-test.yml"],
    ],
)
def test_a_pr_that_moves_no_det_input_plans_none_and_the_required_check_still_reports(files):
    p = dsp.plan(files, "pull_request", CASES)
    assert p["mode"] == "none" and p["cases"] == [] and p["db2_cases"] == []
    assert dsp.shards_for(p) == [] and dsp.db2_shards_for(p) == []  # det's gate treats 0 shards + 0 Db2 as a pass


@pytest.mark.parametrize(
    "path",
    [
        "tests/tools/equivalence.py",
        "tests/tools/equivalence_common.py",
        "tests/equivalence/gnucobol.Dockerfile",
        "tests/equivalence/faults/ggabend.c",
    ],
)
def test_a_full_plan_outside_the_db2_area_keeps_the_sweep_and_drops_the_db2_runners(path):
    p = dsp.plan([path], "pull_request", CASES)
    assert p["mode"] == "full" and p["cases"] == "all" and p["db2_cases"] == []
    assert dsp.db2_shards_for(p) == [] and "Db2 area" in p["reason"]


@pytest.mark.parametrize(
    "path",
    [
        "tests/equivalence/db2/ggsql.c",
        "tests/tools/equivalence_db2.py",
        "tests/tools/db2_shard_plan.py",
        "tests/tools/det_port.py",
        "tests/equivalence/odbc_cli.pin",
        "tests/equivalence/gnucobol-db2.Dockerfile",
        "gitgalaxy/tools/cobol_to_java/det/emit.py",
        "gitgalaxy/tools/cobol_to_java/det/cobolrt/Cobol.java",
        "gitgalaxy/tools/cobol_to_java/cobol_to_java_db2_forge.py",
        "tests/equivalence/dbcase/case.json",
        ".github/workflows/det-sweep.yml",
    ],
)
def test_a_db2_area_file_keeps_the_db2_runners(path):
    p = dsp.plan([path, "tests/equivalence/gnucobol.Dockerfile"], "pull_request", CASES)
    assert p["db2_cases"] == "all" or p["mode"] in ("ports", "narrow")
    assert cc.db2_area(path, ["dbcase"])
    if p["mode"] == "full":
        assert p["db2_cases"] == "all"


def test_a_db2_case_change_still_narrows_to_its_db2_runners():
    p = dsp.plan(["tests/equivalence/dbcase/case.json", "tests/equivalence/alpha/case.json"], "pull_request", CASES)
    assert p["mode"] == "narrow" and p["db2_cases"] == ["dbcase", "dbdep"] and dsp.db2_shards_for(p)


@pytest.mark.parametrize("event", ["schedule", "workflow_dispatch", "push"])
def test_every_other_event_is_unchanged(event):
    p = dsp.plan(["README.md"], event, CASES)
    assert p["mode"] == "full" and p["db2_cases"] == ([] if event == "schedule" else "all")


def test_the_merge_queue_proves_nothing_again():
    """The PR's own run proved its ports; the queue re-checks only suite_select_plan.MERGE_GUARDS."""
    p = dsp.plan(["tests/tools/equivalence.py"], "merge_group", CASES)
    assert p["mode"] == "none" and p["cases"] == [] and p["db2_cases"] == [] and not dsp.db2_shards_for(p)


def test_the_full_label_keeps_every_db2_case():
    p = dsp.plan(["tests/tools/equivalence.py"], "pull_request", CASES, ["shepherd:full"])
    assert p["db2_cases"] == "all"


# The db2 job runs on ubuntu; on a Windows runner `bash` is the WSL launcher (no distribution installed, UTF-16 output,
# no /usr/bin), so the script-behaviour tests are Linux-only like test_ci_retry.py and test_box_tools.py.
needs_linux_bash = pytest.mark.skipif(sys.platform != "linux", reason="the db2 job's bash runs on the Linux runners")


def _pool_for(tmp_path, cases, shard):
    """Run the db2 job's pool-sizing lines (up to the ready dir) the way the workflow does; return GITGALAXY_DB2_POOL."""
    import shutil
    import subprocess

    yaml = pytest.importorskip("yaml")
    if shutil.which("bash") is None:
        pytest.skip("needs bash")
    wf = TOOLS.parents[1] / ".github" / "workflows" / "det-sweep.yml"
    steps = yaml.safe_load(wf.read_text(encoding="utf-8"))["jobs"]["db2"]["steps"]
    run = next(s["run"] for s in steps if "GITGALAXY_DB2_POOL" in s.get("run", ""))
    script = run.split("mkdir -p")[0]
    env_file = tmp_path / "env"
    env_file.touch()
    subprocess.run(
        ["bash", "-c", script],
        check=True,
        env={"PATH": "/usr/bin:/bin", "CASES": cases, "SHARD": shard, "GITHUB_ENV": str(env_file)},
    )
    return int(dict(ln.split("=", 1) for ln in env_file.read_text().split())["GITGALAXY_DB2_POOL"])


@needs_linux_bash
@pytest.mark.parametrize(
    ("n_cases", "shard", "expected"),
    [
        (1, "1/1", 1),
        (3, "1/1", 3),
        (4, "1/1", 4),
        (12, "1/1", 4),
        (13, "1/6", 3),
        (6, "1/6", 1),
        (7, "2/6", 2),
        (70, "1/6", 4),
    ],
)
def test_a_db2_shard_creates_only_the_databases_its_share_of_cases_uses(tmp_path, n_cases, shard, expected):
    cases = ",".join(f"c{i}" for i in range(n_cases))
    assert _pool_for(tmp_path, cases, shard) == expected


@needs_linux_bash
def test_a_full_sweep_shard_keeps_the_whole_pool(tmp_path):
    assert _pool_for(tmp_path, "all", "3/6") == 4


def test_every_harness_path_and_the_modules_it_imports_for_numbers_is_a_det_input():
    """#6782: cobol_coverage.py changed branch counts for every case but planned 'none', so main went red."""
    import evidence

    missing = sorted(
        p
        for p in (*evidence.HARNESS, "tests/tools/le_out_size.py")
        if (TOOLS.parents[1] / p).is_file() and not dsp.det_input(p)
    )
    assert not missing, f"not in det_sweep_plan.DET_INPUTS: {missing}"


def test_a_cobol_coverage_edit_plans_a_sweep_not_none():
    p = dsp.plan(["tests/tools/cobol_coverage.py"], "pull_request", CASES)
    assert p["mode"] != "none"


def _narrow(cases: list[str], new: list[str] | None = None) -> dict:
    p = {"mode": "narrow", "cases": cases, "db2_cases": []}
    return {**p, "new_cases": new} if new else p


def test_cases_this_change_adds_do_not_count_as_unmeasured():
    """#7598 added three cruc-gt-* cases: none measured, past the allowance of two, and the plan crashed (the job then
    reported success with no outputs, and `det` failed with "no shard reported a sweep.json")."""
    durations = {"old-a": 30.0, "old-b": 40.0}
    added = ["new-a", "new-b", "new-c"]
    assert dsp.shards_for(_narrow(added, added), durations)
    assert dsp.shards_for(_narrow(["old-a", *added], added), durations)
    with pytest.raises(dsp._shard_plan().PlanError):  # the guard still holds for cases that exist at the base
        dsp.shards_for(_narrow(added), durations)


def test_new_cases_are_the_case_files_absent_at_the_base():
    texts = {
        "tests/equivalence/fresh/case.json": (None, "{}"),
        "tests/equivalence/old/case.json": ("{}", "{}"),
        "tests/equivalence/gone/case.json": ("{}", None),
        "tests/equivalence/fresh/expected/x.txt": (None, "x"),
        "tests/equivalence/det_sweep_baseline.json": ("{}", "{}"),
    }
    assert dsp.new_cases(list(texts), lambda f: texts[f]) == ["fresh"]


def _real_cases_and_durations() -> tuple[list[str], dict[str, float]]:
    durations = dsp.load_durations()
    # only the measured cases: the committed file lags the tree (the nightly records), so the question is the 5 added
    return sorted(n for n, c in dsp.case_dirs().items() if not dsp.is_db2(c) and n in durations), durations


def test_unlisted_cases_after_a_merge_fail_no_plan_on_the_committed_durations():
    """#8422: a PR never edits det_sweep_durations.json, so after the merge (no `new_cases` exemption on main) a few
    cases have no entry until the nightly records them. Neither the sweep plan nor the Db2 plan fails on that."""
    names, durations = _real_cases_and_durations()
    assert durations and names
    added = [f"unlisted-{i}" for i in range(5)]
    assert not set(added) & set(durations)
    assert dsp.shards_for(_narrow([*names, *added]), durations)
    db2_names = [n for n, c in dsp.case_dirs().items() if dsp.is_db2(c) and n in durations]
    db2 = {"mode": "narrow", "cases": [], "db2_cases": [*db2_names, *added]}
    assert dsp.db2_shards_for(db2, durations=durations)


def _evidence_tree(tmp_path, n: int) -> dict[str, float]:
    for i in range(n):
        d = tmp_path / f"case{i:03d}"
        d.mkdir()
        (d / "case.json").write_text("{}", encoding="utf-8")
    return {n_: 100.0 for n_, c in dsp.case_dirs().items() if dsp.is_db2(c)}


def test_the_evidence_plan_tolerates_a_few_unlisted_cases_but_not_a_stopped_feed(tmp_path):
    """#8422: 5 of 45 unlisted plans; half the cases unlisted (the nightly stopped recording) still fails loudly."""
    real_db2 = _evidence_tree(tmp_path, 45)
    measured = {f"case{i:03d}": 100.0 for i in range(40)}
    assert dsp.evidence_plan(measured | real_db2, cases_dir=tmp_path)["sweep_matrix"]
    stopped = {f"case{i:03d}": 100.0 for i in range(20)}
    with pytest.raises(dsp._shard_plan().PlanError):
        dsp.evidence_plan(stopped | real_db2, cases_dir=tmp_path)


def test_the_only_demand_for_a_durations_entry_is_the_stopped_feed_bound():
    """#8422: no test or gate asks a new case for its own det_sweep_durations.json line. The plan warns past
    MAX_UNMEASURED and fails only when more than GRACE_CASES and more than FAIL_UNMEASURED of the cases are unlisted
    (the nightly stopped recording)."""
    names, durations = _real_cases_and_durations()
    sp = dsp._shard_plan()
    grace = [f"unlisted-{i}" for i in range(sp.GRACE_CASES)]
    assert dsp.shards_for(_narrow([*names, *grace]), durations)  # the grace allowance alone never fails
    warn = [
        f"unlisted-{i}" for i in range(len(names) // 2 + sp.GRACE_CASES)
    ]  # over MAX_UNMEASURED: warns, plans at the median
    assert dsp.shards_for(_narrow([*names, *warn]), durations)
    over = [f"unlisted-{i}" for i in range(len(names) + sp.GRACE_CASES)]  # over half of all cases: the feed has stopped
    with pytest.raises(sp.PlanError):
        dsp.shards_for(_narrow([*names, *over]), durations)
    assert dsp.shards_for({**_narrow([*names, *over]), "new_cases": over}, durations)  # a PR's own cases are exempt


# #12618: a change only the job runner reads planned a full sweep (PR #12608: ~70 min of Db2 shards alone)

JOB_FILES = [f"tests/equivalence/jobs/carddemo-job{s}" for s in (".json", ".forged.json", ".idc", ".txt", ".dat")]


@pytest.mark.parametrize("path", [*JOB_FILES, *dsp.JOB_ONLY])
def test_a_job_runner_file_plans_no_sweep(path):
    p = dsp.plan([path], "pull_request", CASES)
    assert p["mode"] == "none" and p["cases"] == [] and p["db2_cases"] == []


@pytest.mark.parametrize(
    "other,mode",
    [
        ("gitgalaxy/tools/cobol_to_java/det/idcams_model.py", "ports"),
        ("tests/equivalence/alpha/case.json", "narrow"),
        ("tests/tools/equivalence.py", "full"),
        ("tests/equivalence/new_shared_file.json", "full"),
    ],
)
def test_job_runner_files_do_not_hide_what_else_a_change_moves(other, mode):
    assert dsp.plan([JOB_FILES[0], "tests/tools/equivalence_job.py", other], "pull_request", CASES)["mode"] == mode


def _sweep_modules() -> set[str]:
    """Every tests/tools module the Det Sweep workflow's scripts import or name, function-level imports included."""
    workflow = (TOOLS.parents[1] / ".github/workflows/det-sweep.yml").read_text(encoding="utf-8")
    mods = {p.stem: p for p in TOOLS.glob("*.py")}
    todo = [m for m in re.findall(r"tests/tools/(\w+)\.py", workflow) if m in mods] + ["proof_sweep", "det_port"]
    seen: set[str] = set()
    while todo:
        name = todo.pop()
        if name in seen or name == "det_sweep_plan":  # the planner names the job modules to ignore them
            seen.add(name)
            continue
        seen.add(name)
        source = mods[name].read_text(encoding="utf-8")
        used = re.findall(r"[\"'/](equivalence\w*)\.py[\"']", source)
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                used += [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                used.append(node.module)
        # equivalence.py imports the job runner for `kind: job` only, which the sweep never passes (pinned below)
        todo += [u for u in used if u in mods and (name, u) != ("equivalence", "equivalence_job")]
    return seen


def test_the_sweep_uses_no_ignored_job_module():
    import evidence

    used = _sweep_modules()
    assert {"proof_sweep", "equivalence", "equivalence_java", "equivalence_forged_spring"} <= used  # the walk works
    assert not [p for p in dsp.JOB_ONLY if Path(p).stem in used]
    assert not [p for p in dsp.JOB_ONLY if p in (*evidence.HARNESS, *evidence.ORACLE)]
    assert all((TOOLS.parents[1] / p).is_file() for p in dsp.JOB_ONLY)


def test_no_case_the_sweep_proves_is_a_job():
    assert not [n for n, c in dsp.case_dirs().items() if c.get("kind") == "job"]
