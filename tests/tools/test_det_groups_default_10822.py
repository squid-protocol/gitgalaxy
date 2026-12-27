"""Group typing is the det port's default (#10822): `det_port.py run` and `port_runner run` translate with it unless
`--no-groups` is given, and `det_port.py check` leaves each side its own default, so a change of the default reads as
moved ports, never as "nothing moved"."""

import argparse
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parent.parent))

import det_port as dp  # noqa: E402

from gitgalaxy.tools.cobol_to_java import port_runner as pr  # noqa: E402

FORMS = [([], True), (["--groups"], True), (["--no-groups"], False)]


@pytest.mark.parametrize(("flags", "groups"), FORMS)
def test_run_groups_is_the_default_and_can_be_turned_off(flags, groups):
    args = dp.arg_parser().parse_args(["run", "a-case", "--work", "w", *flags])
    assert (args.typed, args.groups) == (True, groups)


def test_the_byte_form_is_still_reachable():
    assert dp.arg_parser().parse_args(["run", "a-case", "--work", "w", "--no-typed"]).typed is False


@pytest.mark.parametrize(("flags", "groups"), FORMS)
def test_the_port_runner_has_the_same_default(monkeypatch, tmp_path, flags, groups):
    seen = []
    monkeypatch.setattr(pr, "cmd_run", lambda opts: seen.append((opts.typed, opts.groups)) or 0)
    assert pr.main(["run", str(tmp_path), "--ticket", "T", "--backend", "det", *flags]) == 0
    assert seen == [(True, groups)]


def test_groups_on_and_off_are_cached_apart():
    case = {"corpus": "a-corpus"}
    assert dp.translate_key(case, "dispatch", True, True) != dp.translate_key(case, "dispatch", True, False)


def _tree(root: Path, *, knows_off: bool) -> Path:
    tool = root / "tests" / "tools" / "det_port.py"
    tool.parent.mkdir(parents=True)
    tool.write_text('help="--no-groups"\n' if knows_off else 'help="--groups"\n', encoding="utf-8")
    case = root / "tests" / "equivalence" / "a-case" / "case.json"
    case.parent.mkdir(parents=True)
    case.write_text("{}\n", encoding="utf-8")
    return root


@pytest.mark.parametrize(
    ("given", "knows_off", "base_flags", "head_flags"),
    [
        (None, False, [], []),  # the base translates with its default (off), HEAD with its own (on)
        (None, True, [], []),
        (True, False, ["--groups"], ["--groups"]),
        (True, True, ["--groups"], ["--groups"]),
        (False, False, [], ["--no-groups"]),  # an older base rejects the flag, and is off already
        (False, True, ["--no-groups"], ["--no-groups"]),
    ],
)
def test_check_hands_each_side_the_flag_it_can_take(monkeypatch, tmp_path, given, knows_off, base_flags, head_flags):
    head = _tree(tmp_path / "head", knows_off=True)
    work = tmp_path / "work"
    sent: dict[str, list[str]] = {}

    def run(argv, **kwargs):
        if argv[0] == "git":
            if argv[4] == "add":
                _tree(work / "base-tree", knows_off=knows_off)
            return
        side = Path(argv[argv.index("--work") + 1]).name
        sent[side] = [a for a in argv if a.endswith("groups")]

    monkeypatch.setattr(dp, "REPO_ROOT", head)
    monkeypatch.setattr(dp.subprocess, "run", run)
    monkeypatch.setattr(dp, "compare", lambda old, new: [])
    argv = ["check", "a-case", "--work", str(work)]
    if given is not None:
        argv.append("--groups" if given else "--no-groups")
    args: argparse.Namespace = dp.arg_parser().parse_args(argv)
    assert dp.check(args) == 0
    assert sent == {"base": base_flags, "new": head_flags}
