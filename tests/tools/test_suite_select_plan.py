import datetime as dt

"""#6278 item 3: the Smoke full-suite selection -- prose skips, test-read docs / agent config run only their readers,
everything else (and every doubt) runs the whole suite. Real changed-file lists pin both directions."""

import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
import change_classifier as cc  # noqa: E402
import suite_select_plan as sp  # noqa: E402

REFS = cc.load()


def plan(files, event="pull_request", labels=()):
    return sp.plan(files, event, tuple(labels), REFS)


def max_selected(case_data=False):
    """The most paths a select plan may hold: the name hits are capped at HELPER_MAX, the planner adds the tree guards
    (and, for case.json / evidence.json, the evidence readers) after the cap (#7277, #7286)."""
    cap = sp.CASE_MAX if case_data else sp.HELPER_MAX
    return cap + len(sp.TREE_GUARDS) + (len(sp.CASE_EVIDENCE_READERS) if case_data else 0)


def test_prose_nothing_reads_skips():
    # today the whole-tree readers (`**/*.md`, `docs/**`: post_merge_dispatch, test_workflow_inputs) name every doc, so
    # no real file is prose yet; lift them out to pin the skip for the day those tests stop enumerating
    refs = {k: v for k, v in REFS.items() if k not in ("**/*.md", "docs/**")}
    p = sp.plan(["docs/zz_unread_note.md"], "pull_request", (), refs)
    assert p["mode"] == "skip" and p["paths"] == []


def test_today_every_doc_is_read_by_the_enumerating_tests():
    p = plan(["docs/zz_unread_note.md"])
    assert p["mode"] == "select" and "tests/tools/test_workflow_inputs.py" in p["paths"]


def test_readme_only_runs_its_reader():
    p = plan(["README.md"])
    assert p["mode"] == "select"
    assert "tests/core_engine" in p["paths"]


def test_docs_only_record_pr_runs_the_consistency_set():
    for files in (
        ["docs/language_status/register/x.md"],
        ["docs/language_status/blockers_history.jsonl"],
        ["docs/language_status/register/C7.md", "docs/language_status/blockers_history.jsonl"],
    ):
        p = plan(files)
        assert p["mode"] == "select"
        assert p["paths"] == sorted(sp.DOCS_ONLY_SUITE)
        assert "tests/cobol_mainframe" not in p["paths"]
    assert all((REPO / t).exists() for t in sp.DOCS_ONLY_SUITE)


@pytest.mark.parametrize(
    "extra",
    [
        "gitgalaxy/core/prism.py",
        "tests/tools/test_generated_docs.py",
        ".github/workflows/smoke-test.yml",
        "tests/fixtures/gap_prevalence/census_summary.json",
        "docs/language_status/cobol.md",
    ],
)
def test_a_record_plus_any_other_file_is_not_the_lane(extra):
    p = plan(["docs/language_status/register/x.md", extra])
    assert p["paths"] != sorted(sp.DOCS_ONLY_SUITE)


@pytest.mark.parametrize(
    "event,labels",
    [("push", ()), ("schedule", ()), ("pull_request", ("shepherd:full",))],
)
def test_docs_only_lane_is_pull_request_without_the_full_label(event, labels):
    assert plan(["docs/language_status/register/x.md"], event, labels)["mode"] == "full"


def test_agent_config_runs_only_tests_that_name_it():
    p = plan([".claude/agents/gitgalaxy-pr-worker.md", ".claude/rules/test-writing.md"])
    assert p["mode"] == "select"
    assert "tests/tools/test_workflow_inputs.py" in p["paths"]
    assert all(t.startswith("tests/tools/test_") for t in p["paths"])


def test_selected_paths_exist_and_have_no_nested_duplicates():
    root = TOOLS.parents[1]
    p = plan(["docs/language_status/register/x.md", "README.md"])
    assert all((root / t).exists() for t in p["paths"])
    assert not any(a != b and b.startswith(a + "/") for a in p["paths"] for b in p["paths"])


@pytest.mark.parametrize(
    "files",
    [
        ["gitgalaxy/core/prism.py"],
        ["tests/tools/equivalence.py"],  # a helper: no test module to map it to
        ["tests/conftest.py"],
        ["tests/fixtures/evidence_report/x.json"],
        ["tests/tools/test_zos_probes.py", "gitgalaxy/core/prism.py"],  # a test module beside an engine file
        [".github/dependabot.yml"],  # only .github/workflows/*.yml is mapped (slice 10)
        ["pyproject.toml"],
        ["README.md", "gitgalaxy/core/prism.py"],  # one engine file beside a doc
        ["docs/language_status/register/x.md", "tests/tools/change_classifier.py"],
    ],
)
def test_anything_else_runs_everything(files):
    p = plan(files)
    assert p["mode"] == "full" and p["paths"] == []


@pytest.mark.parametrize("event", ["push", "schedule", "workflow_dispatch"])
def test_other_events_run_everything(event):
    assert plan(["README.md"], event)["mode"] == "full"


def test_the_merge_queue_reruns_only_the_repo_wide_guards():
    """The merge queue's commit is main + the PR: only what a sibling merge can break is re-run (MERGE_GUARDS)."""
    p = sp.plan(["gitgalaxy/core/prism.py"], "merge_group")
    assert p["mode"] == "select" and p["paths"] == sp.merge_group_paths()
    assert p["paths"][: len(sp.MERGE_GUARDS)] == list(sp.MERGE_GUARDS)  # every guard exists: a rename drops none
    assert set(sp.TREE_GUARDS) <= set(p["paths"]) and len(p["paths"]) == len(set(p["paths"]))
    assert (
        "tests/cobol_mainframe/test_evidence_components.py" not in p["paths"]
    )  # ~226 s: ground truth's, not the queue's


def test_merge_group_paths_skip_a_missing_guard(tmp_path):
    (tmp_path / "tests/tools").mkdir(parents=True)
    (tmp_path / sp.MERGE_GUARDS[0]).write_text("", encoding="utf-8")
    assert sp.merge_group_paths(tmp_path) == [sp.MERGE_GUARDS[0]]


# Every required check (the ruleset's GitHub Actions ones) must report on the queue's commit, or the queue waits forever.
REQUIRED_WORKFLOWS = (
    "smoke-test.yml",
    "det-sweep.yml",
    "mainframe-ground-truth.yml",
    "mypy-audit.yml",
    "ruff-audit.yml",
)


@pytest.mark.parametrize("name", REQUIRED_WORKFLOWS)
def test_every_required_workflow_reports_on_the_merge_queue(name):
    yaml = pytest.importorskip("yaml")
    wf = yaml.safe_load((REPO / ".github/workflows" / name).read_text(encoding="utf-8"))
    assert wf[True]["merge_group"] == {"types": ["checks_requested"]}


def test_smoke_plans_the_queue_with_the_guards_on_one_part_and_skips_the_advisory_job():
    text = (REPO / ".github/workflows/smoke-test.yml").read_text(encoding="utf-8")
    assert "suite_select_plan.py --event merge_group" in text and "steps.queue.outputs.mode" in text
    assert 'if [ "$GITHUB_EVENT_NAME" = "merge_group" ]; then printf \'matrix={"group": [1]}' in text
    assert "if: ${{ github.event_name != 'merge_group' && " in text  # evidence-deltas: 20 min advisory, not per merge


@pytest.mark.parametrize("name", ["mypy-audit.yml", "ruff-audit.yml"])
def test_the_audits_report_success_on_the_queue_without_running(name):
    text = (REPO / ".github/workflows" / name).read_text(encoding="utf-8")
    assert 'if [ "$GITHUB_EVENT_NAME" = "merge_group" ]; then echo "mode=none" >> "$GITHUB_OUTPUT"; exit 0; fi' in text


def test_full_label_and_empty_diff_run_everything():
    assert plan(["README.md"], labels=["shepherd:full"])["mode"] == "full"
    assert plan([])["mode"] == "full"


def test_a_reader_no_test_maps_to_runs_everything():
    refs = {"docs/zz.md": ["gitgalaxy"], "docs/yy.md": ["tests/signal_contract_audit.py"]}
    for f in ("docs/zz.md", "docs/yy.md"):
        assert sp.plan([f], "pull_request", (), refs)["mode"] == "full"


def test_helper_scope_runs_the_tests_that_name_it():
    assert "tests/tools/test_post_merge_dispatch.py" in sp.test_target("tests/tools/post_merge_dispatch.py")
    assert sp.test_target("tests/tools/test_sweep_plan.py") == ["tests/tools/test_sweep_plan.py"]
    assert sp.test_target("tests/cobol_mainframe") == ["tests/cobol_mainframe"]
    assert sp.test_target("gitgalaxy") is None


def test_the_cli_writes_the_github_output(tmp_path):
    out = tmp_path / "o"
    sys.argv = ["x", "--files", "README.md", "--github-output", str(out)]
    assert sp.main() == 0
    mode, paths = out.read_text().splitlines()
    assert mode == "mode=select"
    # README.md's readers change as tests are added: pin the format and one stable reader, not the whole list
    assert paths.startswith("paths=") and "tests/core_engine" in paths.split("=", 1)[1].split()


def _smoke():
    yaml = pytest.importorskip("yaml")
    path = TOOLS.parents[1] / ".github" / "workflows" / "smoke-test.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_the_workflow_wires_the_plan_to_skip_select_and_full():
    wf = _smoke()
    jobs = wf["jobs"]
    plan_job = jobs["suite-plan"]
    plan_step = next(s for s in plan_job["steps"] if s.get("id") == "plan")
    assert "suite_select_plan.py" in plan_step["run"] and "--github-output" in plan_step["run"]
    assert '"mode=full"' not in plan_step["run"] or "|| {" in plan_step["run"]  # a planner failure falls back to full
    assert "shepherd:full" in plan_step["run"] or "--labels" in plan_step["run"]
    assert plan_job["outputs"] == {  # the merge queue's step (`queue`) plans when the PR step (`plan`) did not run
        "mode": "${{ steps.plan.outputs.mode || steps.queue.outputs.mode }}",
        "paths": "${{ steps.plan.outputs.paths || steps.queue.outputs.paths }}",
        "deltas": "${{ steps.plan.outputs.deltas }}",  # evidence-deltas' gate (ground_truth_plan.py --deltas)
    }
    # only a pull request is planned; every other event leaves mode empty, which is the full suite
    assert "pull_request" in plan_job["if"]
    part = jobs["full-suite-part"]
    assert "suite-plan" in part["needs"] and "!= 'skip'" in part["if"]  # skip starts no part
    pytest_step = next(s for s in part["steps"] if s.get("name", "").startswith("Golden Record Integration Test"))
    # #11754: every part runs its share of a select run, sized by the plan job from the same selection
    assert "if" not in pytest_step and '"${paths[@]}" --splits "$SPLITS"' in pytest_step["run"]
    sizing = jobs["shard-plan"]
    assert sizing["env"]["SELECTED"] == "${{ needs.suite-plan.outputs.paths }}"
    assert '--select "$SELECTED"' in "\n".join(s.get("run", "") for s in sizing["steps"])
    assert '[ "$PLAN" = "select" ]' in pytest_step["run"] and "$SELECTED" in pytest_step["run"]
    # the required check passes on a skipped part only for a skip plan (or the tested-tree gate)
    agg = jobs["full-suite"]
    assert "suite-plan" in agg["needs"]
    assert 'test "$PLAN" = "skip"' in agg["steps"][0]["run"]
    # the suite-time budget never totals a select / skip run's partial times
    assert "suite-plan.outputs.mode == 'full'" in jobs["suite-time"]["if"]


def test_the_pull_request_trigger_no_longer_ignores_docs():
    wf = _smoke()
    assert "paths-ignore" not in wf[True]["pull_request"]  # the planner decides (register edits run their readers)
    assert "push" not in wf[True]  # main: post_merge_dispatch.HOURLY, which leaves docs-only merges out


def test_replay_of_known_change_lists():
    # #6245's file list is not provable here without its diff; the three shapes the workflow relies on:
    assert plan(["docs/language_status/register/x.md"])["mode"] == "select"
    assert plan(["gitgalaxy/core/detector.py"])["mode"] == "full"
    assert plan([], "pull_request")["mode"] == "full"  # a short or empty file list is full


def test_replay_acceptance_shapes_of_6278():
    # #6245 (four agent-config / skill files): a select run, every reader a test, never the whole suite
    agent = [
        ".claude/agents/gitgalaxy-pr-worker.md",
        ".claude/rules/python-test-traps.md",
        ".claude/rules/test-writing.md",
        ".claude/skills/det-port/SKILL.md",
    ]
    p = plan(agent)
    assert p["mode"] in ("skip", "select")
    assert all(x.startswith("tests/") for x in p["paths"])
    # README.md only: its readers run (tests/core_engine among them), not the suite
    r = plan(["README.md"])
    assert r["mode"] == "select" and r["paths"]
    # a tests/tools data file is read by the tests that name it (slice 11); the probe record selects its own test
    z = plan(["tests/tools/test_zos_probes.py", "tests/tools/zos_probes.json"])
    assert z["mode"] == "select" and "tests/tools/test_zos_probes.py" in z["paths"]


def _pr(n, *paths):
    return {"number": n, "files": [{"path": x} for x in paths]}


def test_replay_counts_each_mode_and_runs_full_when_in_doubt():
    prs = [
        _pr(1, "README.md"),
        _pr(2, "gitgalaxy/core/detector.py"),
        _pr(3),  # no files: unreadable
        _pr(4, *[f"docs/x{i}.md" for i in range(100)]),  # gh may have cut the list short
    ]
    r = sp.replay(prs, REFS)
    assert (r["prs"], r["skip"] + r["select"], r["full"]) == (4, 1, 3)
    assert r["select_share"] + r["skip_share"] == 0.25 and r["full_share"] == 0.75
    assert sp.replay([], REFS)["full_share"] == 0.0


def test_replay_with_a_map_counts_the_engine_prs_that_select():
    cmap = {
        "version": 1,
        "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "tests": 100,
        "always": ["tests/test_source_reads.py"],
        "modules": {"gitgalaxy/core/prism.py": ["tests/core_engine/test_prism.py"]},
    }
    prs = [_pr(1, "gitgalaxy/core/prism.py"), _pr(2, "gitgalaxy/core/detector.py"), _pr(3, "README.md")]
    with_map = sp.replay(prs, REFS, cmap=cmap)
    assert (with_map["engine_prs"], with_map["engine_select"]) == (2, 1)
    without = sp.replay(prs, REFS)
    assert (without["engine_prs"], without["engine_select"]) == (2, 0)


def test_the_replay_cli_reports_and_a_gh_failure_is_exit_1(monkeypatch, capsys):
    monkeypatch.setattr(sp, "run_replay", lambda n, cmap=None: {"prs": n})
    monkeypatch.setattr(sys, "argv", ["x", "--replay", "3"])
    assert sp.main() == 0 and '"prs": 3' in capsys.readouterr().out

    def boom(n, cmap=None):
        raise RuntimeError("no gh")

    monkeypatch.setattr(sp, "run_replay", boom)
    assert sp.main() == 1 and "replay failed" in capsys.readouterr().err


def test_a_test_module_runs_itself_its_importers_and_the_tree_guards():
    p = plan(["tests/tools/test_zos_probes.py"])
    assert p["mode"] == "select"
    assert "tests/tools/test_zos_probes.py" in p["paths"]
    assert set(sp.TREE_GUARDS) <= set(p["paths"])
    assert p["paths"] == sorted(p["paths"]) and len(p["paths"]) < 14


def test_a_mainframe_test_edit_runs_the_ground_truth_reach_guards():
    """#11982: #11969 edited only a mainframe test's comment and a tools test, and its selected suite ran neither guard."""
    p = plan(["tests/cobol_mainframe/test_hlasm_diff_5859.py"])
    assert p["mode"] == "select"
    assert {"tests/tools/test_ground_truth_plan.py", "tests/tools/test_change_classifier.py"} <= set(p["paths"])


def test_a_test_module_that_others_import_runs_those_importers():
    p = plan(["tests/cics_crucible/test_cics_runtimes.py", "README.md"])
    assert p["mode"] == "select"
    assert "tests/cics_crucible/test_file_events_4443.py" in p["paths"]


def test_a_deleted_test_module_runs_only_the_guards_and_every_path_exists():
    root = TOOLS.parents[1]
    p = plan(["tests/tools/test_no_such_module_6278.py"])
    assert p["mode"] == "select" and "tests/tools/test_no_such_module_6278.py" not in p["paths"]
    assert all((root / t).exists() for t in p["paths"])


def test_the_tree_guards_exist():
    root = TOOLS.parents[1]
    assert all((root / g).exists() for g in sp.TREE_GUARDS)


def test_a_helper_runs_the_tests_that_name_it_and_the_tree_guards():
    p = plan(["tests/tools/audit_skip_plan.py"])
    assert p["mode"] == "select"
    assert "tests/tools/test_audit_skip_plan.py" in p["paths"]
    assert set(sp.TREE_GUARDS) <= set(p["paths"])
    assert len(p["paths"]) <= max_selected()


def test_a_helper_reaches_the_tests_that_name_a_helper_naming_it(tmp_path):
    for rel, text in {
        "tests/tools/inner.py": "X = 1\n",
        "tests/tools/outer.py": "import inner\n",
        "tests/tools/test_outer_user.py": "import outer\n",
        "tests/tools/test_unrelated.py": "import os\n",
    }.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    assert sp.helper_targets("tests/tools/inner.py", tmp_path) == ["tests/tools/test_outer_user.py"]


def test_a_helper_named_by_too_many_tests_runs_everything(tmp_path):
    (tmp_path / "tests/tools").mkdir(parents=True)
    (tmp_path / "tests/tools/spine.py").write_text("", encoding="utf-8")
    for i in range(4):
        (tmp_path / f"tests/tools/test_{i}.py").write_text("import spine\n", encoding="utf-8")
    assert sp.helper_targets("tests/tools/spine.py", tmp_path, limit=3) is None
    assert len(sp.helper_targets("tests/tools/spine.py", tmp_path, limit=4)) == 4


@pytest.mark.parametrize(
    "f",
    ["tests/tools/conftest.py", "tests/tools/__init__.py", "tests/tools/data.json", "tests/tools/run.sh", "tests/x.py"],
)
def test_only_a_python_helper_module_is_mapped_by_name(f):
    assert not sp.is_helper_module(f)
    if f.endswith(".py"):
        assert plan([f])["mode"] == "full"


def test_a_helper_beside_an_engine_file_runs_everything():
    assert plan(["tests/tools/audit_skip_plan.py", "gitgalaxy/core/prism.py"])["mode"] == "full"


def test_the_spine_helper_equivalence_stays_full():
    assert plan(["tests/tools/equivalence.py"])["mode"] == "full"


@pytest.mark.parametrize("f", ["tests/doom_rosetta/manifest.csv", "tests/golden_doom_rosetta/doomsday.json.gz"])
def test_doom_rosetta_data_selects_the_tests_that_name_the_tree(f):
    p = plan([f])
    assert p["mode"] == "select"
    assert "tests/doom_rosetta/test_doom_rosetta.py" in p["paths"]
    assert "tests/test_source_reads.py" in p["paths"]  # the tree guards ride along
    assert len(p["paths"]) < 40


def test_doom_rosetta_data_beside_an_unmapped_file_runs_everything():
    assert plan(["tests/doom_rosetta/manifest.csv", "tests/equivalence/cbsa-x/seed.sql"])["mode"] == "full"


@pytest.mark.parametrize(
    "f",
    [
        "tests/equivalence/db2/dynsql/seed.sql",
        "tests/equivalence/asynccc-crdtchk/abndfile.bin",
        "tests/equivalence/asynccc-crdtchk/LICENSE",
        "tests/equivalence/cics/ggcics_taskcontrol.c",
    ],
)
def test_other_equivalence_case_data_stays_full(f):
    # a fixture or source is read by helpers (equivalence.py, det_port.py) no name search reaches
    assert plan([f])["mode"] == "full"


@pytest.mark.parametrize(
    "f",
    [
        "tests/equivalence/asynccc-crdtchk/case.json",
        "tests/equivalence/zecs-zecs001/case.json",
        "tests/equivalence/carddemo-acctview/evidence.json",
    ],
)
def test_a_case_json_or_evidence_selects_the_tests_that_name_the_case_or_the_file(f):
    p = plan([f])
    assert p["mode"] == "select"
    assert "tests/test_source_reads.py" in p["paths"]
    assert 1 < len(p["paths"]) <= max_selected(True) and all((sp.REPO_ROOT / x).exists() for x in p["paths"])


SAMPLED_PLANS = 24


def test_sampled_case_json_and_evidence_plans_stay_within_the_cap():
    # a fixed-size spread, not every Nth file: each plan() scans all the tests, so a sample that grows with the cases
    # crosses the time ratchet; the parametrized test above pins named examples
    root = sp.REPO_ROOT / "tests" / "equivalence"
    files = sorted(
        f.relative_to(sp.REPO_ROOT).as_posix()
        for name in ("case.json", "evidence.json")
        for f in root.glob(f"*/{name}")
    )
    assert files
    for f in files[:: -(-len(files) // SAMPLED_PLANS)]:  # ceiling stride: at most SAMPLED_PLANS files
        p = plan([f])
        if p["mode"] == "select":
            assert len(p["paths"]) <= max_selected(True), f
            assert all((sp.REPO_ROOT / x).exists() for x in p["paths"]), f


def test_a_case_named_by_exactly_the_cap_selects_and_one_more_runs_everything(tmp_path):
    (tmp_path / "tests" / "tools").mkdir(parents=True)
    for i in range(sp.CASE_MAX):
        (tmp_path / "tests" / "tools" / f"test_n{i}.py").write_text("case = 'cbsa-x'\n")
    hit = sp.named_data_targets("tests/equivalence/cbsa-x/case.json", tmp_path)
    assert hit is not None and len(hit) == sp.CASE_MAX
    (tmp_path / "tests" / "tools" / "test_over.py").write_text("case = 'cbsa-x'\n")
    assert sp.named_data_targets("tests/equivalence/cbsa-x/case.json", tmp_path) is None


def test_case_files_map_by_case_id_and_file_name(tmp_path):
    (tmp_path / "tests" / "tools").mkdir(parents=True)
    (tmp_path / "tests" / "cobol_mainframe").mkdir()
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("glob('*/case.json')\n")
    (tmp_path / "tests" / "tools" / "test_b.py").write_text("case = 'cbsa-x'\n")
    (tmp_path / "tests" / "tools" / "test_c.py").write_text("open('evidence.json')\n")
    (tmp_path / "tests" / "cobol_mainframe" / "test_evidence.py").write_text("x = 1\n")
    assert sp.named_data_targets("tests/equivalence/cbsa-x/case.json", tmp_path) == [
        "tests/tools/test_a.py",
        "tests/tools/test_b.py",
    ]
    # an evidence record also runs test_evidence.py (stale-port check), whether or not it names the file
    assert sp.named_data_targets("tests/equivalence/cbsa-x/evidence.json", tmp_path) == [
        "tests/cobol_mainframe/test_evidence.py",
        "tests/tools/test_b.py",
        "tests/tools/test_c.py",
    ]
    assert sp.named_data_targets("tests/equivalence/cbsa-x/case.json", tmp_path, limit=1) is None
    # a case nobody names and no test globs: full
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("x\n")
    assert sp.named_data_targets("tests/equivalence/cbsa-y/case.json", tmp_path) is None


@pytest.mark.parametrize(
    "f", ["tests/equivalence/case.json", "tests/equivalence/a/b/case.json", "tests/equivalence/a/seed.json"]
)
def test_only_a_cases_case_and_evidence_json_are_case_files(f):
    assert not sp.is_case_file(f)


def test_a_data_tree_reader_set_is_direct_only(tmp_path):
    (tmp_path / "tests" / "doom_rosetta").mkdir(parents=True)
    (tmp_path / "tests" / "tools").mkdir()
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("import doom_speedrun\n")
    (tmp_path / "tests" / "tools" / "test_b.py").write_text("import bugfix_kit\n")  # names a helper that names the tree
    (tmp_path / "tests" / "tools" / "bugfix_kit.py").write_text("import doom_speedrun\n")
    assert sp.data_targets("tests/doom_rosetta/manifest.csv", tmp_path) == ["tests/tools/test_a.py"]


@pytest.mark.parametrize(
    "f",
    [
        "tests/cobol_mainframe/ground_truth_ledger.json",
        "tests/cobol_mainframe/field_testing.json",
        "tests/ruff_audit_baseline.json",
        "tests/equivalence/det_sweep_coverage/asynccc-getname.json",
        "tests/equivalence/infeasible_outcomes/zecs-zecs002.json",
        "tests/equivalence/det_mutation/carddemo-userdel.json",
    ],
)
def test_a_named_data_file_selects_the_tests_that_name_it(f):
    p = plan([f])
    assert p["mode"] == "select"
    assert "tests/test_source_reads.py" in p["paths"]  # the tree guards ride along
    assert 1 < len(p["paths"]) < 60 and all((sp.REPO_ROOT / x).exists() for x in p["paths"])


def test_named_data_with_no_direct_reader_or_beside_an_unmapped_file_runs_everything(tmp_path):
    (tmp_path / "tests" / "tools").mkdir(parents=True)
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("import other\n")
    assert sp.named_data_targets("tests/x_baseline.json", tmp_path) is None
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("run('ruff_audit --ci')  # x\n")
    assert sp.named_data_targets("tests/ruff_audit_baseline.json", tmp_path) == ["tests/tools/test_a.py"]
    assert sp.named_data_targets("tests/ruff_audit_baseline.json", tmp_path, limit=0) is None
    assert plan(["tests/cobol_mainframe/field_testing.json", "tests/equivalence/cbsa-x/seed.sql"])["mode"] == "full"


@pytest.mark.parametrize("f", ["tests/cobol_mainframe/x.py", "tests/equivalence/db2/seed.json", "tests/a/b.json"])
def test_only_top_level_baselines_and_sweep_records_are_named_data(f):
    assert not sp.is_named_data_file(f)


SLICE7 = ["cics/DetJustify.java", "cics/DetMq.java", "mq/QueueManager.java", "dli/DetDli.java", "sql/DetSql.java"]
SLICE7 += ["batch/DetFiles.java", "DetMvs.java"]


@pytest.mark.parametrize("name", ["cics/DetCics.java", "Sort.java", *SLICE7])
def test_det_runtime_file_selects_the_tests_that_name_its_class(name):
    p = plan([sp.RUNTIME_DIR + name])
    assert p["mode"] == "select"
    assert set(sp.RUNTIME_TREE_READERS) <= set(p["paths"])
    assert "tests/test_source_reads.py" in p["paths"]  # the tree guards ride along
    assert len(p["paths"]) <= max_selected()  # the planner's own cap: each new DetCics test raises the count


def test_det_runtime_class_readers_differ_per_file():
    cics = set(plan([sp.RUNTIME_DIR + "cics/DetCics.java"])["paths"])
    sort = set(plan([sp.RUNTIME_DIR + "Sort.java"])["paths"])
    assert "tests/cobol_mainframe/test_dfsort_4268.py" in sort - cics
    assert "tests/cobol_mainframe/test_det_translate.py" in cics - sort


def test_every_mapped_runtime_file_exists_and_names_its_own_class():
    for rel, rx in sp.RUNTIME_READERS.items():
        assert (sp.REPO_ROOT / sp.RUNTIME_DIR / rel).is_file(), rel
        if rel != "Sort.java":
            assert rx == rf"\b{rel.rsplit('/', 1)[-1][:-5]}\b"


@pytest.mark.parametrize("name", ["Cobol.java", "Field.java", "sql/Sql.java", "le/Ceedate.java", "Hole.java"])
def test_other_det_runtime_files_stay_full(name):
    assert plan([sp.RUNTIME_DIR + name])["mode"] == "full"


def test_det_runtime_beside_an_unmapped_file_runs_everything():
    assert plan([sp.RUNTIME_DIR + "Sort.java", "tests/equivalence/cbsa-x/seed.sql"])["mode"] == "full"


def test_runtime_reader_set_is_direct_and_capped(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("x = 'new Sort.Key(r -> 1)'\n")
    (tmp_path / "tests" / "test_b.py").write_text("x = 'Sort of'\n")  # the bare word is not a reader
    f = sp.RUNTIME_DIR + "Sort.java"
    assert sp.runtime_targets(f, tmp_path) == ["tests/test_a.py"]
    assert sp.runtime_targets(f, tmp_path, limit=0) is None


def test_engine_module_selects_the_tests_the_coverage_map_names():
    cmap = {
        "version": 1,
        "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "tests": 100,
        "always": ["tests/test_source_reads.py"],
        "modules": {"gitgalaxy/core/prism.py": ["tests/core_engine/test_prism.py"]},
    }
    root = TOOLS.parents[1]
    p = sp.plan(["gitgalaxy/core/prism.py"], "pull_request", (), REFS, root, cmap)
    assert p["mode"] == "select"
    assert "tests/test_source_reads.py" in p["paths"]
    assert all((root / t).exists() for t in p["paths"])
    mixed = sp.plan(["gitgalaxy/core/prism.py", "README.md"], "pull_request", (), REFS, root, cmap)
    assert mixed["mode"] == "select"


@pytest.mark.parametrize(
    "files",
    [
        ["gitgalaxy/core/detector.py"],  # not in the map
        ["gitgalaxy/core/prism.py", "gitgalaxy/standards/gitgalaxy_config.py"],  # one unmapped member
        ["gitgalaxy/core/prism.py", "tests/conftest.py"],  # a mapped module beside a file nothing maps
        ["gitgalaxy/standards/archetype_brains/x.json"],  # engine data: not a .py module
    ],
)
def test_engine_changes_the_map_cannot_prove_stay_full(files):
    cmap = {
        "version": 1,
        "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "tests": 100,
        "always": [],
        "modules": {"gitgalaxy/core/prism.py": ["tests/core_engine/test_prism.py"]},
    }
    assert sp.plan(files, "pull_request", (), REFS, TOOLS.parents[1], cmap)["mode"] == "full"


def test_an_engine_change_is_full_without_a_map():
    assert sp.plan(["gitgalaxy/core/prism.py"], "pull_request", (), REFS, TOOLS.parents[1], None)["mode"] == "full"


def test_a_case_record_is_read_by_its_directory_name_or_its_case_id(tmp_path):
    for d in ("infeasible_outcomes", "det_mutation"):
        (tmp_path / "tests" / "equivalence" / d).mkdir(parents=True)
    (tmp_path / "tests" / "tools").mkdir()
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("root / 'infeasible_outcomes'\n")
    (tmp_path / "tests" / "tools" / "test_b.py").write_text("case = 'cbsa-bnk1cac'\n")
    (tmp_path / "tests" / "tools" / "test_c.py").write_text("det_mutation\n")
    assert sp.named_data_targets("tests/equivalence/infeasible_outcomes/cbsa-bnk1cac.json", tmp_path) == [
        "tests/tools/test_a.py",
        "tests/tools/test_b.py",
    ]
    assert sp.named_data_targets("tests/equivalence/det_mutation/x.json", tmp_path) == ["tests/tools/test_c.py"]


@pytest.mark.parametrize("f", ["tests/equivalence/infeasible_outcomes/x.py", "tests/equivalence/carddemo-a.json"])
def test_other_equivalence_files_are_not_case_records(f):
    assert not sp.is_named_data_file(f)


def test_a_workflow_is_read_by_the_tests_that_name_the_directory_or_the_file(tmp_path):
    (tmp_path / "tests" / "tools").mkdir(parents=True)
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("root / '.github' / 'workflows'\n")
    (tmp_path / "tests" / "tools" / "test_b.py").write_text("name = 'det-sweep.yml'\n")
    (tmp_path / "tests" / "tools" / "test_c.py").write_text("unrelated\n")
    assert sp.workflow_targets(".github/workflows/det-sweep.yml", tmp_path) == [
        "tests/tools/test_a.py",
        "tests/tools/test_b.py",
    ]
    assert sp.workflow_targets(".github/workflows/x.yml", tmp_path, limit=0) is None


def test_a_workflow_change_selects_and_other_github_files_stay_full(tmp_path):
    (tmp_path / "tests" / "tools").mkdir(parents=True)
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("'workflows'\n")
    got = sp.plan([".github/workflows/ci.yml"], "pull_request", (), REFS, tmp_path)
    assert got["mode"] == "select" and got["paths"] == ["tests/tools/test_a.py"]
    for f in (".github/dependabot.yml", ".github/workflows/sub/x.yml", ".github/workflows/run.sh"):
        assert not sp.is_workflow_file(f)
        assert sp.plan([f], "pull_request", (), REFS, tmp_path)["mode"] == "full"


def test_a_tools_data_or_script_file_is_read_by_the_tests_that_name_it(tmp_path):
    (tmp_path / "tests" / "tools" / "box").mkdir(parents=True)
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("open('wrapper_labels.json')\n")
    (tmp_path / "tests" / "tools" / "test_b.py").write_text("run('heavy-run.sh')\n")
    (tmp_path / "tests" / "tools" / "test_c.py").write_text("unrelated\n")
    got = sp.plan(["tests/tools/wrapper_labels.json"], "pull_request", (), REFS, tmp_path)
    assert got["mode"] == "select" and got["paths"] == ["tests/tools/test_a.py"]
    got = sp.plan(["tests/tools/box/heavy-run.sh"], "pull_request", (), REFS, tmp_path)
    assert got["mode"] == "select" and got["paths"] == ["tests/tools/test_b.py"]
    # no test names it (a glob or a workflow reads it): full
    assert sp.plan(["tests/tools/worktree_env.sh"], "pull_request", (), REFS, tmp_path)["mode"] == "full"


@pytest.mark.parametrize(
    "f",
    [
        "tests/tools/doom_speedrun/README.md",  # prose stem `README` names every doc
        "tests/tools/doom_speedrun/callgraph_baseline.json",  # read through a helper, not by a test
        "tests/tools/go_callgraph/main.go",
        "tests/tools/ibm_wca4z/shim/com/ibm/jzos/fields/StringField.java",
        "tests/tools/README.md",
    ],
)
def test_other_tools_files_are_not_named_data(f):
    assert not sp.is_named_data_file(f)


def test_golden_snapshot_parts_select_the_tests_that_name_the_fixture_or_golden_store(tmp_path):
    (tmp_path / "tests" / "tools").mkdir(parents=True)
    (tmp_path / "tests" / "tools" / "test_a.py").write_text("p = 'golden_master_audit'\n")
    (tmp_path / "tests" / "tools" / "test_b.py").write_text("import golden_store\n")
    (tmp_path / "tests" / "tools" / "test_c.py").write_text("p = 'golden_master_zero_dep_audit'\n")
    for f, want in [
        ("tests/golden_master_audit/12_scan_output_snapshots/sarif.json", ["test_a.py", "test_b.py"]),
        ("tests/golden_master_zero_dep_audit/_layout.json", ["test_b.py", "test_c.py"]),
    ]:
        assert sp.is_named_data_file(f)
        assert sp.named_data_targets(f, tmp_path) == [f"tests/tools/{n}" for n in want]
    assert sp.named_data_targets("tests/golden_master_audit/x.json", tmp_path, limit=1) is None
    assert not sp.is_named_data_file("tests/golden_master_audit_notes/x.json")


def test_a_golden_bless_beside_an_unmapped_file_runs_everything():
    f = "tests/golden_master_audit/_layout.json"
    assert plan([f])["mode"] == "select"
    assert plan([f, "tests/equivalence/cbsa-x/seed.sql"])["mode"] == "full"


def test_a_case_json_named_past_the_helper_cap_still_selects(tmp_path):
    # #7662: 121 tests name the word `case.json`; the helper cap (120) sent every case PR to a full suite
    (tmp_path / "tests" / "tools").mkdir(parents=True)
    for i in range(sp.HELPER_MAX + 1):
        (tmp_path / "tests" / "tools" / f"test_n{i}.py").write_text("g = 'case.json'\n")
    hit = sp.named_data_targets("tests/equivalence/cbsa-x/case.json", tmp_path)
    assert hit is not None and len(hit) == sp.HELPER_MAX + 1
    # a non-case named file keeps the helper cap
    assert sp.named_data_targets("tests/tools/zz_data.json", tmp_path) is None
    assert sp.CASE_MAX > sp.HELPER_MAX
