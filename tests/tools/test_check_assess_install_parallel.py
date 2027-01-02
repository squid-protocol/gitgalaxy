"""#12837: the burned-estate `assess` runs of scripts/check_assess_install.py go side by side and judge as before.

`run` is faked (no build, no install): each case plants one fault and names the check that must fail.
"""

import importlib.util
import json
import subprocess
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location(
        "check_assess_install_12837", REPO / "scripts" / "check_assess_install.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


assess = _load()
FIRST, LAST = assess.BURNED[0], assess.BURNED[-1]


def _estates(root: Path, skip: str = "") -> Path:
    for i, name in enumerate(assess.BURNED):
        if name != skip:
            (root / name).mkdir(parents=True)
            (root / name / f"PROG{i}.cbl").write_text("x" * (i + 1))  # the LAST estate is the largest
    return root


def _fake(fault="", target=(FIRST, "--redact"), hold=None):
    """`assess.run`: writes the report a good `assess` would, but for `fault` on the run `target`."""

    def run(cmd, cwd, env):
        if cmd[1] != "assess":  # the schema validation of one report
            bad = fault == "schema" and Path(cmd[-1]).name == "".join(target) + ".json"
            return subprocess.CompletedProcess(cmd, int(bad), "", "")
        estate, out = Path(cmd[2]), Path(cmd[4])
        flag = "--redact" if "--redact" in cmd else ""
        if hold:
            hold(estate.name, flag)
        hit = (estate.name, flag) == target
        if hit and fault == "raise":
            raise subprocess.TimeoutExpired(cmd, 1200)
        if hit and fault == "changed":
            (estate / "NEW.txt").write_text("written by assess")
        report = {
            "totals": {"programs": 0 if hit and fault == "no programs" else 1, "translation": {}},
            "programs": [{"name": "PAYROLL" if hit and fault == "unlabelled" else "P-1"}],
        }
        if hit and fault == "no dry run":
            del report["totals"]["translation"]
        if hit and fault == "leak":
            report["note"] = next(estate.glob("*.cbl")).stem
        if not (hit and fault == "no report"):
            out.write_text(json.dumps(report))
        return subprocess.CompletedProcess(cmd, int(hit and fault == "exit"), "", "")

    return run


def _check(tmp_path, monkeypatch, run, jobs=4, skip=""):
    monkeypatch.setattr(assess, "run", run)
    root, work = _estates(tmp_path / "corpora", skip), tmp_path / "work"
    work.mkdir()
    failures: list[str] = []
    assess.check_burned(root, "py", "exe", work, {}, True, failures, jobs=jobs)
    return failures


def test_every_estate_passes_and_is_reported_in_burned_order(tmp_path, monkeypatch, capsys):
    assert _check(tmp_path, monkeypatch, _fake()) == []
    timed = [line.split()[1:3] for line in capsys.readouterr().out.splitlines() if line.startswith("time ")]
    assert timed == [[name, flag + ":"] for name in assess.BURNED for flag in ("plain", "--redact")]


def test_the_runs_overlap_and_the_largest_estate_starts_first(tmp_path, monkeypatch):
    barrier = threading.Barrier(2, timeout=30)  # both runs of one estate must be inside `run` together
    started: list[str] = []

    def hold(name, flag):
        started.append(name)
        barrier.wait()

    assert _check(tmp_path, monkeypatch, _fake(hold=hold), jobs=2) == []
    assert started[:2] == [LAST, LAST]


@pytest.mark.parametrize(
    "fault, message",
    [
        ("exit", "exits 0"),
        ("no report", "the report was written"),
        ("schema", "schema.validate accepts it"),
        ("no programs", "0 programs"),
        ("no dry run", "dry run present"),
        ("unlabelled", "names are labels"),
        ("leak", "no program name in the report"),
        ("changed", "the estate is unchanged"),
    ],
)
def test_a_fault_in_one_run_fails_that_check_only(tmp_path, monkeypatch, fault, message):
    failures = _check(tmp_path, monkeypatch, _fake(fault))
    assert len(failures) == 1 and failures[0].startswith(FIRST) and message in failures[0], failures


def test_a_missing_estate_fails_and_the_others_still_run(tmp_path, monkeypatch):
    failures = _check(tmp_path, monkeypatch, _fake(), skip=FIRST)
    assert failures == [f"{FIRST}: the estate directory exists"]


def test_a_run_that_times_out_fails_the_check(tmp_path, monkeypatch):
    with pytest.raises(subprocess.TimeoutExpired):
        _check(tmp_path, monkeypatch, _fake("raise"))
