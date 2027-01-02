"""#11193: CardDemo CBPAUP0C over 10,000,000 checkpoints, the only count that separates the det port from survivor
f27c49a9d6 (WS-NO-CHKP given one decimal place, so seven integer digits). `IF WS-NO-CHKP >= P-CHKP-DIS-FREQ` compares
the eight-digit count as text with '1    ', first true at 10,000,000, which seven digits never reach.

A basic CHKP loses the database position, so each checkpoint is followed by a read of the seed's first summary again:
no big database is needed, only a GN answered AM after the last checkpoint. The run is opt-in (GITGALAXY_DLI_10M=1).
The fault is here and not in case.json, so no mutant or nightly run loads it:

    eval "$(python tests/tools/equivalence_env.py --shell)"
    GITGALAXY_DLI_10M=1 tests/tools/box/heavy-run.sh python -m pytest -s \
        tests/cobol_mainframe/test_cbpaup0c_10m_chkp_11193.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import mainframe_corpus as mc  # noqa: E402

CASE = "carddemo-cbpaup0c"
CASE_DIR = ROOT / "tests" / "equivalence" / CASE
TOOLS = ROOT / "tests" / "tools"
CHECKPOINTS = 10_000_000
# The line of the translated port that counts a checkpoint, and the mutant's edit of it.
DEFAULT = "f10_WS_NO_CHKP.add(t21), 8, 0,"
MUTANT = "f10_WS_NO_CHKP.add(t21), 8, 1,"
# The harness stops a Java run after 1200 s, which a loaded box passes on this one: this run only, four hours.
EQUIVALENCE = """
import sys
sys.path.insert(0, "tests/tools")
import equivalence_java
equivalence_java.JAVA_DIRECT_TIMEOUT = equivalence_java.MAVEN_TEST_TIMEOUT = 14_400
import equivalence
sys.exit(equivalence.main())
"""


def _fault(checkpoints: int) -> dict[str, Any]:
    """A checkpoint after every summary (P-CHKP-FREQ '0000 '), nothing expiring, a display frequency of '1    ', and
    the GN after the last checkpoint answered AM to end the run."""
    return {
        "name": "big",
        "why": "#11193: enough checkpoints for the eighth digit of WS-NO-CHKP to matter",
        "sysin": "99 0000  1     N",
        "cobol_trace": False,
        "plan": [{"dd": "DLI", "op": "GN", "nth": checkpoints + 1, "status": "AM"}],
    }


def test_the_long_run_stays_out_of_the_case():
    case = json.loads((CASE_DIR / "case.json").read_text(encoding="utf-8"))
    for fault in case["faults"]:
        assert all(p.get("nth", 1) < 1_000_000 for p in fault.get("plan", []))
    # P-CHKP-FREQ is columns 4-8 of the SYSIN record, P-CHKP-DIS-FREQ columns 10-14: both are kept, not defaulted.
    sysin = _fault(CHECKPOINTS)["sysin"]
    assert (sysin[3:8], sysin[9:14]) == ("0000 ", "1    ")


def _tool(*argv: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["JAVA_TOOL_OPTIONS"] = f"{env.get('JAVA_TOOL_OPTIONS', '')} -Xmx12g".strip()
    return subprocess.run([sys.executable, *argv], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")


def _prove(work: Path, case_file: Path, port: Path, name: str, *more: str) -> tuple[int, dict[str, Any]]:
    keep = work / name
    run = _tool("-c", EQUIVALENCE, "run", CASE, "--case-file", str(case_file), "--port", str(port),
                "--faults", "big", "--keep", str(keep), *more)  # fmt: skip
    print(run.stdout[-4000:])
    report = keep / "report.json"
    assert report.is_file(), run.stdout[-4000:] + run.stderr[-4000:]
    return run.returncode, json.loads(report.read_text(encoding="utf-8"))


@pytest.mark.skipif(
    os.environ.get("GITGALAXY_DLI_10M") != "1" or not shutil.which("docker"),
    reason="opt-in: GITGALAXY_DLI_10M=1 and Docker (10,000,000 checkpoints a side)",
)
def test_the_port_matches_cobol_and_the_checkpoint_count_mutant_does_not():
    if not (mc.cache_root() / "aws-mainframe-modernization-carddemo").is_dir():
        pytest.skip("needs the CardDemo corpus: mainframe_corpus.py fetch aws-mainframe-modernization-carddemo")
    work = Path(tempfile.mkdtemp(prefix="cbpaup0c-10m-"))
    try:
        case = json.loads((CASE_DIR / "case.json").read_text(encoding="utf-8"))
        case["faults"] = [_fault(CHECKPOINTS)]
        case_file = work / "case.json"
        case_file.write_text(json.dumps(case), encoding="utf-8")

        made = _tool(str(TOOLS / "det_port.py"), "run", CASE, "--translate-only", "--work", str(work / "det"))
        port = work / "det" / CASE / "port"
        assert made.returncode == 0 and port.is_dir(), made.stdout[-4000:] + made.stderr[-4000:]

        rc, report = _prove(work, case_file, port, "port")
        (big,) = report["faults"]
        assert rc == 0 and big["ok"], big["summary"]
        assert big["return_code"] == {"cobol": "16", "java": "16"}
        assert big["sysout"]["equal"] == big["sysout"]["lines"]
        sysout = (work / "port" / "faults" / "big" / "cobol" / "stdout.txt").read_bytes()
        assert sysout.count(b"CHKP SUCCESS") == 1

        mutant = work / "mutant-port"
        shutil.copytree(port, mutant)
        (service,) = mutant.rglob("Cbpaup0cService.java")
        text = service.read_text(encoding="utf-8")
        assert text.count(DEFAULT) == 1
        service.write_text(text.replace(DEFAULT, MUTANT), encoding="utf-8")

        rc, report = _prove(work, case_file, mutant, "mutant", "--reuse", str(work / "port"))
        (big,) = report["faults"]
        assert rc != 0 and not big["ok"], big["summary"]
        assert report["environments"][0]["ok"], "the case's own run must not see the mutant"
        print(big["summary"], big["sysout"]["diffs"])
        assert any("CHKP SUCCESS" in str(d["cobol"]) and "CHKP SUCCESS" not in str(d["java"])
                   for d in big["sysout"]["diffs"])  # fmt: skip
    finally:
        shutil.rmtree(work, ignore_errors=True)
