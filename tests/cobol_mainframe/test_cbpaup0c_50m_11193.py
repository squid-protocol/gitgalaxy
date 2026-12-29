"""#11193: CardDemo CBPAUP0C over 50,000,000 summaries, the only size that separates the det port from survivor
b830f930c2 (the default checkpoint frequency changed to 'X'). `IF WS-AUTH-SMRY-PROC-CNT > P-CHKP-FREQ` compares the
eight-digit count as text with '5    ', first true at 50,000,000.

The run is opt-in (GITGALAXY_DLI_50M=1): about 15 minutes a side of the port, 15 GB of Java heap and 16 GB of disk a
run. The fault is here and not in case.json, so no mutant or nightly run loads it:

    eval "$(python tests/tools/equivalence_env.py --shell)"
    GITGALAXY_DLI_50M=1 tests/tools/box/heavy-run.sh python -m pytest -s tests/cobol_mainframe/test_cbpaup0c_50m_11193.py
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
SUMMARIES = 50_000_000
# The line of the translated port that holds the default, and the mutant's edit of it.
DEFAULT = 'f35_P_CHKP_FREQ = "5    ";'
MUTANT = 'f35_P_CHKP_FREQ = "X    ";'


def _fault(summaries: int) -> dict[str, Any]:
    """`summaries` more root segments after the seed's last, P-CHKP-FREQ left blank (so it defaults), and the GN after
    the last of them answered AM to end the run."""
    insert = {
        "after": 223,
        "segment": "PAUTSUM0",
        "like": 0,
        "fields": {"PA-ACCT-ID": 90_000_000_000, "PA-APPROVED-AUTH-CNT": 1},
        "times": summaries,
        "count_up": "PA-ACCT-ID",
    }
    return {
        "name": "big",
        "why": "#11193: enough summaries for the default checkpoint frequency to matter",
        "sysin": "99       0000  N",
        "cobol_trace": False,
        "plan": [{"dd": "DLI", "op": "GN", "nth": summaries + 1, "status": "AM"}],
        "ims_seed": {"DBPAUTP0": {"insert": [insert]}},
    }


def test_the_big_database_stays_out_of_the_case():
    case = json.loads((CASE_DIR / "case.json").read_text(encoding="utf-8"))
    for fault in case["faults"]:
        for seed in (fault.get("ims_seed") or {}).values():
            assert all(i.get("times", 1) < 1_000_000 for i in seed.get("insert", []))
    # P-CHKP-FREQ is columns 4-8 of the SYSIN record: blank, so the program's default applies.
    assert _fault(SUMMARIES)["sysin"][3:8].strip() == ""


def _tool(*argv: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["JAVA_TOOL_OPTIONS"] = f"{env.get('JAVA_TOOL_OPTIONS', '')} -Xmx18g".strip()
    return subprocess.run([sys.executable, *argv], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")


def _prove(work: Path, case_file: Path, port: Path, name: str, *more: str) -> tuple[int, dict[str, Any]]:
    keep = work / name
    run = _tool(str(TOOLS / "equivalence.py"), "run", CASE, "--case-file", str(case_file), "--port", str(port),
                "--faults", "big", "--keep", str(keep), *more)  # fmt: skip
    print(run.stdout[-4000:])
    report = keep / "report.json"
    assert report.is_file(), run.stdout[-4000:] + run.stderr[-4000:]
    return run.returncode, json.loads(report.read_text(encoding="utf-8"))


@pytest.mark.skipif(
    os.environ.get("GITGALAXY_DLI_50M") != "1" or not shutil.which("docker"),
    reason="opt-in: GITGALAXY_DLI_50M=1 and Docker (15 minutes, 15 GB of memory, 32 GB of disk)",
)
def test_the_port_matches_cobol_and_the_default_frequency_mutant_does_not():
    if not (mc.cache_root() / "aws-mainframe-modernization-carddemo").is_dir():
        pytest.skip("needs the CardDemo corpus: mainframe_corpus.py fetch aws-mainframe-modernization-carddemo")
    work = Path(tempfile.mkdtemp(prefix="cbpaup0c-50m-"))
    try:
        case = json.loads((CASE_DIR / "case.json").read_text(encoding="utf-8"))
        case["faults"] = [_fault(SUMMARIES)]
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
