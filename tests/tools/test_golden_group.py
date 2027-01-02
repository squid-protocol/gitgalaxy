"""golden_group.py (#9119): who joins a group, what is combined, what is taken from the bless, and who is closed."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import golden_diff
import golden_group as gg
import golden_movement
import rebless_batch as rb
import shepherd_gh as sg
from test_pr_check import OLD, PHANTOM, suite
from test_shepherd_gh import Gh, by_op, kinds, snap

GOLDEN = [
    {"check": "crucible-audit (full-precision)", "triage": "real"},
    {"check": "shard 2 (1675695 LOC)", "triage": "main"},
]


def owing(**kw):
    s = {"labels": [sg.MERGE, sg.OWED], "failed": GOLDEN, "gate_pending": [], "required_missing": [], "gate_now": None}
    return snap(**{**s, **kw})


# ------------------------------------------------------------------ the label


def test_an_owed_pr_is_never_merged_alone_and_is_not_called_broken():
    acts = sg.decide(owing(auto_merge=True))
    assert by_op(acts, "automerge") == [{"op": "automerge", "on": False}]
    assert (by_op(acts, "gate")[0]["state"], by_op(acts, "gate")[0]["description"]) == ("pending", sg.OWED_TEXT)
    assert "labels" not in kinds(acts) and "comment" not in kinds(acts)


def test_an_owed_pr_with_no_red_check_is_held_too():
    assert by_op(sg.decide(owing(failed=[])), "gate")[0]["state"] == "pending"


def test_taking_the_label_off_makes_the_red_golden_check_block_again():
    acts = sg.decide(owing(labels=[sg.MERGE]))
    assert by_op(acts, "gate")[0]["state"] == "failure"
    assert by_op(acts, "labels")[0]["add"][0] == sg.NEEDS


def test_an_approved_owed_draft_is_marked_ready_so_its_checks_run():
    assert "ready" in kinds(sg.decide(owing(draft=True, failed=[])))
    assert "ready" not in kinds(sg.decide(owing(draft=True, failed=[], labels=[sg.MERGE, sg.OWED, sg.HOLD])))


def test_another_red_check_still_needs_a_fix():
    s = owing(failed=[*GOLDEN, {"check": "full-suite", "triage": "real"}])
    assert by_op(sg.decide(s), "gate")[0]["state"] == "failure"
    assert "full-suite" in sg.group_ready(s)


@pytest.mark.parametrize(
    "change",
    [
        {"approved": False},
        {"labels": [sg.OWED]},
        {"labels": [sg.MERGE]},
        {"labels": [sg.MERGE, sg.OWED, sg.HOLD]},
        {"draft": True},
        {"state": "merged"},
        {"head_fork": True},
        {"depends_open": [5]},
        {"gate_pending": ["det"]},
        {"required_missing": ["det"]},
        {"matrix_implied": ["x"], "matrix": "running"},
        {"failed": [{"check": "crucible-audit (full-precision)", "triage": "infra"}]},
    ],
)
def test_only_a_finished_approved_pr_joins(change):
    assert sg.group_ready(owing()) == ""
    assert sg.group_ready(owing(**change))


# ------------------------------------------------------------------ choosing


def _waiting(*minutes):
    return [{"number": i, "since": 10_000 - 60 * m} for i, m in enumerate(minutes, 1)]


def test_a_group_goes_when_it_is_large_enough_or_the_first_has_waited():
    assert gg.due(_waiting(1, 2), 10_000) == []
    assert [m["number"] for m in gg.due(_waiting(1, 2, 3), 10_000)] == [3, 2, 1]
    assert [m["number"] for m in gg.due(_waiting(gg.WAIT_MIN), 10_000)] == [1]
    assert len(gg.due(_waiting(*range(30)), 10_000)) == gg.GROUP_MAX


def _group(labels=(), author="b[bot]"):
    return {"number": 9, "head": {"ref": "golden-group/1-abc", "repo": {"full_name": gg.REPO}},
            "user": {"login": author}, "labels": [{"name": x} for x in labels]}  # fmt: skip


@pytest.mark.parametrize(
    ("group", "state", "locks"),
    [
        (_group(), "blocked", True),
        (_group(), "unknown", True),
        (_group(), "dirty", False),  # a merge to main made its bless void (#12655)
        (_group([sg.GROUP_FIX]), "blocked", True),  # its difference waits for a fix
        (_group([sg.GROUP_FIX]), "dirty", False),  # its bless is void all the same (#12788)
        (_group(author="someone"), "dirty", True),
    ],
)
def test_an_open_group_is_the_lock_until_main_puts_it_in_conflict(monkeypatch, group, state, locks):
    monkeypatch.setattr(gg.pr_check, "paged", lambda *a, **k: [group])
    monkeypatch.setattr(sg, "trusted_bots", lambda api: {"b[bot]"})
    said, ran = [], []
    api = lambda path: [] if "?state=closed" in path else {"mergeable_state": state}  # noqa: E731
    assert gg.plan(api, 0.0, said.append) == []
    assert ("one group at a time" in said[0]) == locks
    gg.settle(api, lambda argv: (ran.append(argv), subprocess.CompletedProcess(argv, 0, "", ""))[1], said.append)
    assert [a[:4] for a in ran] == ([] if locks else [["gh", "pr", "close", "9"]])


def test_only_the_bots_own_comment_leaves_a_head_out():
    text = f"<!-- golden-group:left-out sha={'a' * 40} -->"
    said = [{"user": {"login": "someone"}, "body": text}]
    assert gg.left_out_heads(said, {"b[bot]"}) == set()
    assert gg.left_out_heads([{"user": {"login": "b[bot]"}, "body": text}], {"b[bot]"}) == {"a" * 40}


def test_a_bless_that_keeps_failing_stops_after_its_tries():
    said = [{"user": {"login": "b[bot]"}, "body": f"<!-- golden-group:bless-failed sha={'a' * 40} -->"}]
    assert gg.left_out_heads(said, {"b[bot]"}) == set()
    assert gg.left_out_heads(said * gg.BLESS_TRIES, {"b[bot]"}) == {"a" * 40}


def _rest_view(suites):
    """Every check run as REST lists it: nothing says which run replaced which."""
    return [
        {"id": r["databaseId"], "name": r["name"], "status": r["status"].lower(), "app": {"slug": "github-actions"},
         "conclusion": r["conclusion"].lower() if r["conclusion"] else None, "details_url": "", "html_url": "",
         "completed_at": "2026-10-10T20:00:00Z"}
        for s in suites
        for r in s["checkRuns"]["nodes"]
    ]  # fmt: skip


REQUIRED = [(name, "SUCCESS") for name in sg.REQUIRED_CHECKS]


@pytest.mark.parametrize(
    ("suites", "joins"),
    [
        ([OLD, suite(2, "SUCCESS", REQUIRED)], True),  # a matrix job cancelled before it expanded
        ([suite(1, "CANCELLED", [("old name", "CANCELLED")]), suite(2, "SUCCESS", REQUIRED)], True),
        ([OLD, suite(2, "SUCCESS", REQUIRED), suite(3, "CANCELLED", [(PHANTOM, "CANCELLED")], workflow=88),
          suite(4, "SUCCESS", [("x", "SUCCESS")], workflow=88)], True),  # two workflows, each replaced
        ([OLD, suite(2, "FAILURE", [*REQUIRED, ("x", "FAILURE")])], False),  # the replacement is red itself
        ([OLD, suite(2, None, REQUIRED, status="IN_PROGRESS")], False),  # nothing has replaced it yet
        ([OLD, suite(2, "SUCCESS", REQUIRED, workflow=88)], False),  # another workflow replaces nothing
    ],
)  # fmt: skip
def test_the_cancelled_checks_of_a_replaced_run_do_not_keep_an_owed_pr_out(monkeypatch, suites, joins):
    gh = Gh()
    gh.pr.update(title="t", body="Fixes #70", labels=[{"name": sg.MERGE}, {"name": sg.OWED}])
    gh.runs = _rest_view(suites)

    def graphql(query, variables):
        doc = gh.graphql(query, variables)
        if query == sg.PR_QUERY:
            commit = doc["repository"]["pullRequest"]["commits"]["nodes"][0]["commit"]
            commit["checkSuites"] = {"totalCount": len(suites), "nodes": suites}
        return doc

    monkeypatch.setattr(gg.pr_check, "gh_graphql", graphql)
    monkeypatch.setattr(gg, "merged_groups", lambda api, bots: [])

    def digest(n, api, runs, **kw):  # the real one reads logs: keep its verdict (which checks of `runs` failed)
        bad = sorted(gg.pr_check.failed_names(runs))
        failed = [{"check": x, "triage": "real", "conclusion": "cancelled", "url": "", "repro": "", "tests": [],
                   "cases": [], "errors": [], "tail": []} for x in bad]  # fmt: skip
        return {"number": n, "head_sha": kw["pr"]["head"]["sha"], "failed": failed}

    monkeypatch.setattr(sg.ci_digest, "digest", digest)
    said = []
    go = gg.plan(gh.api, 4e9, said.append)  # long after the checks, so one ready PR is a group
    assert [m["number"] for m in go] == ([7] if joins else []), said


# ------------------------------------------------------------------ building, in a real repository


@pytest.fixture
def repo(tmp_path):
    """`origin` with a main; `member(n, files)` makes a branch off main there and returns the plan's entry for it."""
    origin, here = tmp_path / "origin", tmp_path / "here"

    def git(where, *args):
        ident = ["-c", "user.name=t", "-c", "user.email=t@t"]
        return subprocess.run(["git", *ident, *args], cwd=where, capture_output=True, text=True, check=True).stdout

    def commit(files, message):
        for rel, text in files.items():
            (origin / rel).parent.mkdir(parents=True, exist_ok=True)
            (origin / rel).write_text(text)
        git(origin, "add", "-A")
        git(origin, "commit", "-qm", message)
        return git(origin, "rev-parse", "HEAD").strip()

    def member(n, files):
        git(origin, "checkout", "-q", "-b", f"pr{n}", "main")
        sha = commit(files, f"pr {n}")
        git(origin, "checkout", "-q", "main")
        return {"number": n, "sha": sha, "title": f"change {n}", "since": 0, "closes": [n * 10]}

    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    git(origin, "config", "uploadpack.allowAnySHA1InWant", "true")
    snaps = {f"{d}part.json": "{}" for d in rb.SNAPSHOT_DIRS}
    commit({"a.py": "one\ntwo\nthree\n", "b.py": "b\n", **snaps}, "start")
    git(tmp_path, "clone", "-q", str(origin), "here")
    git(here, "config", "user.name", "t")
    git(here, "config", "user.email", "t@t")
    here_git = lambda *a: git(here, *a)  # noqa: E731

    def land(files, message):
        commit(files, message)
        git(here, "fetch", "-q", "origin")

    member.land = land
    return here, member, here_git


def test_members_are_combined_without_their_snapshots(repo, tmp_path):
    here, member, git = repo
    one = member(1, {"a.py": "ONE\ntwo\nthree\n", "tests/golden_master_audit/part.json": '{"stale": 1}'})
    built = gg.build([one, member(2, {"b.py": "B\n"})], here, tmp_path / "out")
    assert [m["number"] for m in built["members"]] == [1, 2]
    assert ((here / "a.py").read_text(), (here / "b.py").read_text()) == ("ONE\ntwo\nthree\n", "B\n")
    assert (here / "tests/golden_master_audit/part.json").read_text() == "{}"
    assert git("log", "--format=%s", "origin/main..HEAD").splitlines() == ["change 2 (#2)", "change 1 (#1)"]
    assert (tmp_path / "out/group.bundle").stat().st_size


def test_a_member_that_clashes_with_another_waits_for_the_next_group_and_the_rest_go(repo, tmp_path):
    here, member, _ = repo
    prs = [
        member(1, {"a.py": "ONE\ntwo\nthree\n"}),
        member(2, {"a.py": "UNO\ntwo\nthree\n"}),
        member(3, {"b.py": "B\n"}),
    ]
    built = gg.build(prs, here, tmp_path / "out")
    assert [m["number"] for m in built["members"]] == [1, 3]
    assert built["left_out"] == [] and [m["number"] for m in built["later"]] == [2]
    assert (here / "a.py").read_text().startswith("ONE") and (here / "b.py").read_text() == "B\n"


def test_a_member_that_clashes_with_main_is_left_out(repo, tmp_path):
    here, member, _ = repo
    prs = [member(1, {"b.py": "B\n"}), member(2, {"a.py": "UNO\ntwo\nthree\n"})]
    member.land({"a.py": "ONE\ntwo\nthree\n"}, "main moved")
    built = gg.build(prs, here, tmp_path / "out")
    assert [m["number"] for m in built["members"]] == [1] and built["later"] == []
    assert built["left_out"][0]["number"] == 2 and "does not apply on main" in built["left_out"][0]["why"]


def test_two_members_that_each_add_a_changelog_entry_both_go(repo, tmp_path):
    here, member, _ = repo
    old = "# Changes\n\n## v1\n\n- old\n"
    member.land({"CHANGELOG.md": old}, "a changelog")
    new = lambda n: {"CHANGELOG.md": old.replace("## v1", f"## Unreleased\n\n- entry {n}\n\n## v1"), f"{n}.py": "x\n"}  # noqa: E731
    built = gg.build([member(1, new(1)), member(2, new(2))], here, tmp_path / "out")
    assert [m["number"] for m in built["members"]] == [1, 2]
    text = (here / "CHANGELOG.md").read_text()
    assert text.count("## Unreleased") == text.count("entry 1") == text.count("entry 2") == text.count("- old") == 1


def test_a_workflow_edit_or_a_snapshot_only_change_is_left_out(repo, tmp_path):
    here, member, _ = repo
    prs = [member(1, {".github/workflows/x.yml": "x\n"}), member(2, {"tests/golden_master_audit/part.json": "[]"})]
    built = gg.build(prs, here, tmp_path / "out")
    assert built["members"] == [] and len(built["left_out"]) == 2
    assert not (tmp_path / "out/group.bundle").exists()


# ------------------------------------------------------------------ comparing


def test_the_group_must_move_exactly_what_the_members_showed():
    members = {1: {"g": {"files/a.py/loc", "total"}}, 2: {"g": {"files/b.py/loc", "total"}}}
    same = {"g": {"files/a.py/loc", "files/b.py/loc", "total"}}
    assert gg.difference(members, same) == {"unexpected": [], "absent": [], "knock_on": []}
    assert gg.explain(gg.difference(members, same), members) == ""
    off = gg.difference(members, {"g": {"files/a.py/loc", "files/b.py/calls", "total"}, "doom-x": {"file y"}})
    assert off == {
        "unexpected": ["doom-x: file y", "g: files/b.py/calls"],
        "absent": ["g: files/b.py/loc"],
        "knock_on": [],
    }
    text = gg.explain(off, members)
    assert "`g: files/b.py/calls` (nearest: #2)" in text
    assert "`doom-x: file y`\n" in text


def _at(file, rest):
    return f"6. Parsed Files (Scanned Artifacts)/d/Files/d/{file}/{rest}"


_TOTALS = "2. Global Ecosystem Summary/summary/unreferenced_functions_"
_Z = "2. Global Ecosystem Summary/summary/repo_composition_z"
_GRAPH = "12. Scan Output Snapshots/Graph SQLite/"


@pytest.mark.parametrize(
    ("here", "there", "cause"),
    [
        (
            _at("Can.php", "2. Topological Coordinates/X"),
            _at("Emitter.js", "2. Topological Coordinates/Z"),
            _at("a.c", "3. Architectural Profile/Structural Magnitude"),
        ),
        (
            _at("a.py", "11. Scan DB Snapshot/PageRank/get@1567"),
            _at("b.c", "11. Scan DB Snapshot/PageRank/end@4"),
            _at("c.sol", "11. Scan DB Snapshot/Fan In/f@68"),
        ),
        (_TOTALS + "ratio", _TOTALS + "ratio", _TOTALS + "count"),
        (_Z, _Z, "2. Global Ecosystem Summary/File Composition Distribution/Compute Cores Files"),
        (_Z, _Z, _at("a.py", "11. Scan DB Snapshot/PageRank/get@1567")),
        (_GRAPH + "Artifacts/c/a.c", _GRAPH + "Artifacts/d/b.d", _GRAPH + "Meta/repo_z_score"),
    ],
)
def test_a_whole_graph_value_may_move_elsewhere_only_while_its_cause_moves(here, there, cause):
    """#12803: the group moved positions in one folder, the member's older record in another."""
    off = gg.difference({1: {"g": {there, cause}}}, {"g": {here, cause}})
    assert off["unexpected"] == off["absent"] == []
    assert off["knock_on"] == ([] if here == there else [f"g: {here}", f"g: {there}"])
    still = gg.difference({1: {"g": {"x"}}}, {"g": {here, "x"}})
    assert still["unexpected"] == [f"g: {here}"] and still["knock_on"] == []
    other = gg.difference({1: {"g": {"x"}, "h": {cause}}}, {"g": {here, "x"}, "h": {cause}})
    assert other["unexpected"] == [f"g: {here}"], "the cause must move in the same snapshot"


def test_a_rounded_z_score_two_members_tipped_and_the_group_did_not_is_no_difference():
    """#12899: -0.268 to -0.267 in each of two members, unchanged in the group, and a row for every one of 4,149 files."""
    z = {
        "12. Scan Output Snapshots/Graph SQLite/Meta/repo_z_score",
        "2. Global Ecosystem Summary/Repository Composition Fit (Z-Score)",
        "2. Global Ecosystem Summary/Repository Ecosystem Baseline (Architecture)/Architectural Drift (Z-Score)",
        "2. Global Ecosystem Summary/repo_macro_species/z_score",
        _Z,
    }
    shared = "2. Global Ecosystem Summary/File Composition Distribution/Compute Cores Files"
    rows = {f"{_GRAPH}Artifacts/c/{i}.c" for i in range(20)}
    own = {f"{_GRAPH}Artifacts/c/0.c", shared}
    off = gg.difference({1: {"g": rows | z | {shared}}, 2: {"g": rows | z | {shared}}}, {"g": own})
    assert off["unexpected"] == off["absent"] == [] and len(off["knock_on"]) == 19 + len(z)
    # a file's row without the z-score is that file's own movement
    still = gg.difference({1: {"g": rows}}, {"g": own})
    assert len(still["absent"]) == 19 and still["unexpected"] == [f"g: {shared}"]


def test_a_cause_no_member_showed_still_stops_the_group():
    size, place = (
        _at("a.c", x) for x in ("3. Architectural Profile/Structural Magnitude", "2. Topological Coordinates/X")
    )
    off = gg.difference({1: {"g": {"x"}}}, {"g": {"x", size, place}})
    assert off["unexpected"] == [f"g: {size}"] and off["knock_on"] == [f"g: {place}"]


def test_the_groups_pr_says_which_whole_graph_values_moved():
    note = gg.knock_on_note([f"g: {_at('a.c', '2. Topological Coordinates/X')}", f"g: {_TOTALS}ratio"])
    assert "2 whole-graph value(s)" in note and "map position 1, unreferenced-functions ratio 1" in note
    member = [{"number": 7, "sha": "1" * 40, "closes": []}]
    assert note in gg.body(member, "", note) and "and nothing else" not in gg.body(member, "", note)
    assert gg.knock_on_note([]) == "" and "and nothing else" in gg.body(member, "")


@pytest.mark.parametrize("owed", [True, False])
@pytest.mark.parametrize("problem", ["", "they disagree"])
def test_a_members_rosetta_label_goes_on_the_group(monkeypatch, tmp_path, owed, problem):
    """#12803: `rosetta-audit` was red on the group for what #12755's label had declared."""
    monkeypatch.setattr(rb, "run", lambda *a, **k: "")
    monkeypatch.setattr(gg, "take_snapshots", lambda *a: [])
    ran = []
    run = lambda argv: (ran.append(argv), subprocess.CompletedProcess(argv, 0, "https://x/pull/50", ""))[1]  # noqa: E731
    members = [{"number": n, "sha": "1" * 40, "closes": [], "rosetta_owed": owed and n == 7} for n in (6, 7)]
    assert gg.publish({"members": members}, tmp_path, tmp_path, problem, tmp_path, run) == 0
    assert (["gh", "pr", "edit", "50", "-R", gg.REPO, "--add-label", "rosetta:rebless-owed"] in ran) == owed


def test_a_member_with_no_record_is_named(tmp_path):
    (tmp_path / "1").mkdir()
    (tmp_path / "1/g.json").write_text(json.dumps({"name": "g", "moved": []}))
    (tmp_path / "2").mkdir()
    assert gg.member_movement([{"number": 1}, {"number": 2}], tmp_path)[1] == [2]


def test_movement_is_written_only_when_asked_for_and_holds_paths_not_values(tmp_path, monkeypatch):
    monkeypatch.delenv(golden_movement.DIR_ENV, raising=False)
    written = golden_movement.write("g", ["x"])
    assert written is None
    monkeypatch.setenv(golden_movement.DIR_ENV, str(tmp_path))
    old, new = {"files": {"a/b.py": {"loc": 10}}, "gone": 1}, {"files": {"a/b.py": {"loc": 11}}}
    golden_movement.write("g", map(golden_movement.golden_key, golden_diff.deep_compare(old, new)))
    assert golden_movement.read(tmp_path) == {"g": {"files/a/b.py/loc", "gone"}}


@pytest.mark.parametrize(
    ("line", "key"),
    [
        ("summary.loc: 1 -> 2", "summary.loc"),
        ("file added: src/a: b.c", "file src/a: b.c"),
        ("file src/a.c: loc 1 -> 2, func_hash 'x' -> 'y'", "file src/a.c"),
        ("exclusion removed: z", "exclusion z"),
        ("new port", "new port"),
    ],
)
def test_a_doom_line_becomes_its_field_or_file(line, key):
    assert golden_movement.doom_key(line) == key


# ------------------------------------------------------------------ taking the bless


def _bless(root, extra=()):
    for rel in [*(f"{d}new.json" for d in rb.SNAPSHOT_DIRS), *extra]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("{}")
    return root


def test_a_bless_replaces_the_snapshot_folders_whole(tmp_path):
    repo = tmp_path / "repo"
    _bless(repo)
    (repo / rb.SNAPSHOT_DIRS[0] / "dropped.json").write_text("{}")
    gg.take_snapshots(_bless(tmp_path / "bless"), repo)
    assert [p.name for p in (repo / rb.SNAPSHOT_DIRS[0]).iterdir()] == ["new.json"]


@pytest.mark.parametrize("rel", ["gitgalaxy/core/x.json", "tests/golden_master_audit/x.py", ".github/workflows/x.json"])
def test_a_bless_can_bring_nothing_but_snapshots(tmp_path, rel):
    with pytest.raises(rb.Refused, match="outside the snapshots"):
        gg.take_snapshots(_bless(tmp_path / "bless", [rel]), tmp_path / "repo")


def test_a_link_or_a_missing_part_is_refused(tmp_path):
    bless = _bless(tmp_path / "bless")
    (bless / rb.SNAPSHOT_DIRS[0] / "l.json").symlink_to("/etc/hostname")
    with pytest.raises(rb.Refused, match="link"):
        gg.take_snapshots(bless, tmp_path / "repo")
    (tmp_path / "part" / rb.SNAPSHOT_DIRS[0]).mkdir(parents=True)
    (tmp_path / "part" / rb.SNAPSHOT_DIRS[0] / "a.json").write_text("{}")
    with pytest.raises(rb.Refused, match="incomplete"):
        gg.take_snapshots(tmp_path / "part", tmp_path / "repo")


# ------------------------------------------------------------------ settling


def _settle(monkeypatch, author="b[bot]", head="1" * 40, merged="2026-12-31"):
    monkeypatch.setattr(sg, "trusted_bots", lambda api: {"b[bot]"})
    group = {
        "number": 50, "merged_at": merged, "merge_commit_sha": "f" * 40, "user": {"login": author},
        "head": {"ref": "golden-group/7", "repo": {"full_name": gg.REPO}},
        "body": gg.body([{"number": 7, "sha": "1" * 40, "closes": [70]}], ""),
    }  # fmt: skip
    ran = []
    pr = {"state": "open", "head": {"sha": head}}
    monkeypatch.setattr(gg.pr_check, "paged", lambda *a, **k: [])
    api = lambda path: [group] if "?state=closed" in path else pr  # noqa: E731
    gg.settle(api, lambda argv: (ran.append(argv), subprocess.CompletedProcess(argv, 0, "", ""))[1], lambda text: None)
    return ran, group["body"]


def test_the_members_of_a_merged_group_are_closed_and_their_issues_named(monkeypatch):
    ran, text = _settle(monkeypatch)
    assert ran[0][:4] == ["gh", "pr", "close", "7"]
    assert "Fixes #70" in text


@pytest.mark.parametrize("change", [{"author": "someone"}, {"head": "2" * 40}, {"merged": None}])
def test_a_member_that_moved_or_a_group_that_is_not_ours_is_left_alone(monkeypatch, change):
    assert _settle(monkeypatch, **change)[0] == []


def test_a_member_whose_group_just_merged_is_not_grouped_again(monkeypatch):
    member = lambda sha: {"number": 7, "labels": [{"name": sg.OWED}], "head": {"ref": "x", "sha": sha}, "title": "t"}  # noqa: E731
    monkeypatch.setattr(gg, "merged_groups", lambda api, bots: [({"number": 50}, [("7", "1" * 40)])])
    monkeypatch.setattr(sg, "trusted_bots", lambda api: set())
    monkeypatch.setattr(
        sg, "gather", lambda n, api, **kw: pytest.fail("asked again") if landed else {"head_sha": "2" * 40}
    )
    monkeypatch.setattr(sg, "group_ready", lambda s: "not yet")
    said = []
    for landed, sha in ((True, "1" * 40), (False, "2" * 40)):
        monkeypatch.setattr(gg.pr_check, "paged", lambda *a, sha=sha, **k: [member(sha)])
        assert gg.plan(lambda path: None, 0.0, said.append) == []
    assert "on main already" in said[0] and "not yet" in said[1]
