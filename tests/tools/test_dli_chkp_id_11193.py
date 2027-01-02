"""#11193: the ID of EXEC DLI CHKP ID(area) is recorded by both DL/I runtimes (chkp.log) and compared.

python -m pytest -q tests/tools/test_dli_chkp_id_11193.py   (the end-to-end leg needs EQUIVALENCE_E2E=1 and docker)
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (REPO_ROOT, REPO_ROOT / "tests" / "tools", REPO_ROOT / "tests" / "cobol_mainframe"):
    sys.path.insert(0, str(_p))

import equivalence  # noqa: E402
import test_equivalence_bmp_dli as bmp  # noqa: E402

CHK1 = "43484B5030303031"  # CHKP0001
CHK2 = "43484B5030303032"  # CHKP0002


def _compare(cobol: list, java: list) -> dict:
    sides = [{"DLI CHKP": "".join(f"{i}\n" for i in ids).encode("ascii")} if ids else {} for ids in (cobol, java)]
    case = {"datasets": {}, "sysout": False}
    return equivalence.compare_one_run(case, REPO_ROOT, sides[0], sides[1])


@pytest.mark.parametrize(
    "cobol, java",
    [
        ([CHK1], [CHK2]),  # another ID
        ([CHK1], []),  # Java took no checkpoint
        ([], [CHK1]),
        ([CHK1, CHK2], [CHK2, CHK1]),  # order
        ([CHK1], [CHK1, CHK1]),  # count
    ],
)
def test_a_checkpoint_id_difference_fails_the_run(cobol, java):
    run = _compare(cobol, java)
    out = run["outputs"]["DLI CHKP"]
    assert out["records"] == max(len(cobol), len(java)) and out["equal"] < out["records"] and out["diffs"]
    assert run["summary"].startswith("DLI CHKP: ") and not run["ok"]
    # the report writers read this shape: a difference must reach the feedback, not crash it
    assert "DLI CHKP" in "\n".join(equivalence._run_feedback("run", run))


def test_a_wait_value_difference_reaches_the_feedback():
    case = {"datasets": {}, "sysout": False}
    run = equivalence.compare_one_run(case, REPO_ROOT, {"MVSWAIT": b"00000001\n"}, {"MVSWAIT": b"00000002\n"})
    assert not run["ok"] and "00000002" in "\n".join(equivalence._run_feedback("run", run))


@pytest.mark.parametrize("ids", [[], [CHK1], [CHK1, CHK2]])
def test_equal_checkpoint_ids_pass(ids):
    run = _compare(ids, ids)
    assert "DLI CHKP" not in run["outputs"] and run["ok"]


@bmp.E2E
def test_the_stub_records_each_performed_checkpoint(tmp_path):
    log = tmp_path / "dliout" / "chkp.log"
    got = bmp._run(tmp_path, bmp.STEPS)
    assert got.returncode == 0, got.stderr
    assert log.read_text(encoding="ascii").split() == [CHK1]


@bmp.E2E
def test_a_faulted_checkpoint_records_nothing(tmp_path, monkeypatch):
    (tmp_path / "faults").write_text("CHKP 1 XD\n", encoding="ascii")
    real = subprocess.run

    def with_plan(args, **kwargs):
        return real([*args[:2], "-e", "GGDLI_FAULTS=/w/faults", *args[2:]], **kwargs)

    monkeypatch.setattr(subprocess, "run", with_plan)
    got = bmp._run(tmp_path, bmp.STEPS)
    assert "CHKP [XD]" in got.stdout, got.stdout + got.stderr
    assert not (tmp_path / "dliout" / "chkp.log").exists()
