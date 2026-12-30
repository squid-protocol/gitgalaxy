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
