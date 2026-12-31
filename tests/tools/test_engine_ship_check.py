"""engine_ship_check.py: a pass holds for one engine, and an engine change without one is refused."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import engine_ship_check as esc


def _run(tmp_path, tree="engine-1", changed="gitgalaxy/core/detector.py"):
    said = {"ls-tree": tree, "rev-parse": str(tmp_path / "stamp.json"), "diff": changed}
    return lambda argv: subprocess.CompletedProcess(argv, 0, said[argv[1]] + "\n", "")


def _stamp(tmp_path, run, **results):
    held = dict.fromkeys(esc.check_names(), "PASS") | results
    (tmp_path / "stamp.json").write_text(json.dumps({"engine": esc.engine_key(run), "results": held}))


def test_an_engine_change_with_no_pass_is_refused_and_names_every_check(tmp_path):
    why = esc.refusal(_run(tmp_path))
    assert all(name in why for name in ("golden", "doom-1", "call-names", "call-links-cpp", "signal-coverage"))


def test_a_full_pass_is_accepted_and_a_skip_is_not_a_failure(tmp_path):
    run = _run(tmp_path)
    _stamp(tmp_path, run, **{"call-links-typescript": "SKIP"})
    assert esc.refusal(run) == ""


def test_one_failed_check_is_refused_by_name(tmp_path):
    run = _run(tmp_path)
    _stamp(tmp_path, run, **{"call-links-cpp": "FAIL"})
    why = esc.refusal(run)
    assert "call-links-cpp" in why
    assert "doom-1" not in why


def test_a_pass_does_not_outlive_the_engine_it_checked(tmp_path):
    _stamp(tmp_path, _run(tmp_path))
    assert esc.refusal(_run(tmp_path, tree="engine-2"))


def test_a_branch_that_leaves_the_engine_alone_needs_no_pass(tmp_path):
    assert esc.refusal(_run(tmp_path, changed="")) == ""


@pytest.mark.parametrize("text", ["", "{", "[]"])
def test_a_broken_stamp_is_no_pass(tmp_path, text):
    path = tmp_path / "stamp.json"
    path.write_text(text)
    assert esc.load(path, "k") == {}


def test_every_doom_port_is_in_exactly_one_part():
    manifest = esc.REPO / "tests/doom_rosetta/manifest.csv"
    ports = ",".join(esc.doom_parts(manifest)).split(",")
    assert len(ports) == len(set(ports))
    assert set(ports) == set(esc.doom_parts(manifest, 1)[0].split(","))


def test_every_check_named_has_a_command():
    first, doom = esc.golden_checks("py", bless=False)
    assert [first.name, *(d.name for d in doom), *(a.name for a in esc.audit_checks("py"))] == esc.check_names()
    assert not any("--update" in c.command for c in [first, *doom])


# ------------------------------------------------------------------ what a merge of main keeps

ENGINE = "gitgalaxy/core/detector.py"
SNAP = "tests/golden_master_audit/a.json"


@pytest.fixture
def branch(tmp_path):
    """A repository whose branch changes line 2 of the engine; `main(text)` lands engine text on main and merges it in."""

    def run(argv):
        return subprocess.run(argv, cwd=tmp_path, capture_output=True, text=True, check=False)

    def git(*args):
        p = run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args])
        assert p.returncode == 0, p.stderr

    def write(rel, text):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
        git("add", "-A")
        git("commit", "-qm", rel)

    def main(text, rel=ENGINE):
        git("checkout", "-q", "main")
        write(rel, text)
        git("update-ref", "refs/remotes/origin/main", "main")
        git("checkout", "-q", "work")
        git("merge", "-q", "--no-edit", "main")

    git("init", "-q", "-b", "main")
    write(ENGINE, _engine())
    git("update-ref", "refs/remotes/origin/main", "main")
    git("checkout", "-qb", "work")
    write(ENGINE, _engine(l2="mine"))
    run.write, run.main = write, main
    return run


def _engine(**changed):
    return "\n".join(changed.get(f"l{i}", f"line {i}") for i in range(1, 21)) + "\n"


def _pass(run, tmp_path):
    results = dict.fromkeys(esc.check_names(), "PASS")
    path = tmp_path / run(["git", "rev-parse", "--git-path", "engine_ship_check.json"]).stdout.strip()
    path.write_text(json.dumps({"engine": esc.engine_key(run), "own": esc.own_change(run), "results": results}))


@pytest.fixture
def passed(branch, tmp_path, monkeypatch):
    monkeypatch.setattr(esc, "REPO", tmp_path)
    _pass(branch, tmp_path)
    return branch


def test_a_merge_of_main_keeps_the_pass_while_the_branchs_own_engine_change_is_the_same(passed):
    before = esc.engine_key(passed)
    passed.main(_engine(l18="theirs"))
    assert esc.engine_key(passed) != before
    assert esc.refusal(passed) == ""


def test_a_main_change_beside_the_branchs_own_lines_drops_the_pass(passed):
    passed.main(_engine(l5="theirs"))
    assert "golden" in esc.refusal(passed)


def test_a_new_rule_edit_drops_the_pass(passed):
    passed.write(ENGINE, _engine(l2="mine, again"))
    assert "doom-1" in esc.refusal(passed)


def test_after_a_merge_only_the_snapshots_the_branch_rewrote_are_checked_again(passed):
    passed.write(SNAP, "{}")
    assert esc.refusal(passed) == ""
    passed.main(_engine(l18="theirs"))
    assert esc.missing(esc.held(passed), esc.check_names()) == ["golden", "signal-coverage"]


def test_engine_markdown_does_not_drop_a_pass(passed):
    passed.write("gitgalaxy/standards/README.md", "words")
    assert esc.refusal(passed) == ""


def test_a_failure_is_never_carried_to_a_newer_main(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"engine": "old", "own": "x", "results": {"golden": "PASS", "doom-1": "FAIL"}}))
    assert esc.load(path, "new", "x") == {"golden": "PASS"}


# ------------------------------------------------------------------ the locks and the rerun


def test_a_doom_part_never_takes_the_golden_lock():
    golden = esc.lock_path("golden")
    parts = {esc.lock_path(f"doom-{i}") for i in range(1, esc.DOOM_PARTS + 1)}
    assert golden.name == "golden.lock"
    assert golden not in parts
    assert len(parts) == esc.DOOM_PARTS  # each part has its own work folder, which every worktree shares


def test_a_rerun_runs_only_what_did_not_pass(tmp_path, monkeypatch, capsys):
    ran, outcome = [], {"doom-2": "FAIL"}
    monkeypatch.setattr(esc, "engine_key", lambda run=None: "k")
    monkeypatch.setattr(esc, "own_change", lambda run=None: "own")
    monkeypatch.setattr(esc, "rewritten", lambda run=None: set())
    monkeypatch.setattr(esc, "stamp_path", lambda run=None: tmp_path / "s.json")
    monkeypatch.setattr(esc, "_git", lambda run, *a: "")
    monkeypatch.setattr(esc, "venv_python", lambda: "py")
    monkeypatch.setattr(esc, "environment", lambda py: {})
    monkeypatch.setattr(esc, "newly_excluded", list)
    monkeypatch.setattr(esc, "inputs", lambda name: "same")
    monkeypatch.setattr(esc, "CACHE", tmp_path / "cache")
    monkeypatch.setenv("GG_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setattr(esc, "execute", lambda c, e, d: (ran.append(c.name), (c.name, outcome.get(c.name, "PASS")))[1])

    assert esc.main([]) == 1
    assert sorted(ran) == sorted(esc.check_names())
    ran.clear()
    outcome.clear()
    assert esc.main([]) == 0
    assert ran == ["doom-2"]
    assert "KEPT  golden" in capsys.readouterr().out
    ran.clear()
    monkeypatch.setattr(esc, "inputs", lambda name: "edited" if name == "golden" else "same")
    esc.main([])
    assert ran == ["golden"]
    ran.clear()
    esc.main(["--again"])
    assert sorted(ran) == sorted(esc.check_names())


def test_an_owed_pr_needs_every_pass_but_the_snapshots(tmp_path):
    run = _run(tmp_path)
    assert "golden" not in (names := esc.check_names(owed=True)) and not any(n.startswith("doom-") for n in names)
    _stamp(tmp_path, run, golden="FAIL", **{"doom-1": "FAIL"})
    assert esc.refusal(run, owed=True) == ""
    assert "--bless" in esc.refusal(run)
    _stamp(tmp_path, run, parsers="FAIL")
    assert "--owed" in esc.refusal(run, owed=True)
