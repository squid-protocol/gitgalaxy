"""#11322: CBSA's BANKDATA job as a job case (two IDCAMS steps, then the Db2 step), and DEFINE CLUSTER's LOG."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT))

import equivalence_job  # noqa: E402
import test_idcams_java_8881 as javaside  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import idcams_model as M  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402

JOBS = ROOT / "tests/equivalence/jobs"
JOB = json.loads((JOBS / "cbsa-job-bankdata.json").read_text())
UTILITY_STEPS = ("BANKDAT0", "BANKDAT1")


def _cases(job):
    def load(name):
        return json.loads((ROOT / "tests/equivalence" / name / "case.json").read_text())

    return equivalence_job.load_steps(job, load)


def test_the_db2_step_is_allowed_last_behind_the_idcams_steps():
    equivalence_job.check_job(JOB, _cases(JOB))


def test_the_db2_step_is_refused_anywhere_else():
    first = {**JOB, "steps": [JOB["steps"][2], *JOB["steps"][:2]]}
    first["steps"][0] = {"case": "cbsa-bankdata"}
    with pytest.raises(equivalence_job.Unsupported, match="db2 step is not modelled"):
        equivalence_job.check_job(first, _cases(first))
    other = {**JOB, "job": "OTHERJOB"}
    with pytest.raises(equivalence_job.Unsupported, match="db2 step is not modelled"):
        equivalence_job.check_job(other, _cases(other))


def test_the_decks_are_the_jcl_sysin_with_the_prefix_the_jcl_names():
    clone = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", "")) / JOB["corpus"]
    if not clone.is_dir():
        pytest.skip(f"no {JOB['corpus']} clone")
    jcl = read_source(clone / "etc/install/base/installjcl/BANKDATA.jcl").text.splitlines()
    for number, step in enumerate(UTILITY_STEPS):
        start = next(i for i, line in enumerate(jcl) if re.match(rf"//{step}\s+EXEC\s+PGM=IDCAMS", line))
        sysin = next(i for i in range(start, len(jcl)) if jcl[i].startswith("//SYSIN")) + 1
        end = next((i for i in range(sysin, len(jcl)) if jcl[i].startswith(("//", "/*"))), len(jcl))
        want = [line[:72].replace("@BANK_PREFIX@", "CBSA.CICSBSA").rstrip() for line in jcl[sysin:end]]
        deck = (JOBS / JOB["steps"][number]["idcams"]["deck"]).read_text().splitlines()
        assert [line.rstrip() for line in deck] == want, step


def _define(log):
    return f" DEFINE CLUSTER (NAME(A.K) KEYS(4 0) RECORDSIZE(8 8) {log})\n"


LOG_DECKS = {name: _define(name) for name in ("LOG(NONE)", "LOG(UNDO)", "LOG(ALL)", "LOG", "LOG(NONE UNDO)")}
ACCEPTED = ("LOG(NONE)", "LOG(UNDO)")


@pytest.mark.parametrize("name", list(LOG_DECKS))
def test_log_none_and_undo_are_accepted_and_every_other_form_refused(name):
    if name in ACCEPTED:
        assert M.run(LOG_DECKS[name], {}, {}).rc == 0
    else:
        with pytest.raises(Refused, match="LOG"):
            M.run(LOG_DECKS[name], {}, {})


def test_the_java_step_treats_log_as_the_model_does(tmp_path):
    bin_dir = javaside.jdk_bin()
    if bin_dir is None:
        pytest.skip("no JDK (JDK_17 / JAVA_HOME)")
    src = tmp_path / "Idcams.java"
    src.write_text(
        (javaside.JOB_RT / "Idcams.java").read_text(encoding="utf-8").replace("__PACKAGE__", "p"), encoding="utf-8"
    )
    classes = tmp_path / "classes"
    javaside.javac_run(
        [str(bin_dir / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(classes), str(src)], check=True
    )
    spec: list[str] = []
    for i, deck in enumerate(LOG_DECKS.values()):
        path = tmp_path / f"deck{i}.txt"
        path.write_text(deck, encoding="utf-8")
        spec += javaside.spec_lines({}, {}, [path])
    spec_file = tmp_path / "spec.txt"
    spec_file.write_text("\n".join(spec) + "\n", encoding="utf-8")
    got = subprocess.run(  # noqa: S603
        [
            str(bin_dir / "java"),
            "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8",
            "-cp",
            str(classes),
            "p.cobolrt.job.Idcams",
            str(spec_file),
        ],
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    chunks = [c.splitlines() for c in got.split("--\n")[1:]]
    assert chunks == [javaside.py_render({}, {}, [deck]) for deck in LOG_DECKS.values()]
