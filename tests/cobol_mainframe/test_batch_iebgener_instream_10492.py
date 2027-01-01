"""#10492: IEBGENER / ICEGENER with an in-stream SYSUT1 is a copy of 80-byte card images, or refused by name.

IBM: a `DD *` / `DD DATA` data set is the card images in the input stream (z/OS MVS JCL Reference, DD * parameter);
IEBGENER with no control statement copies records unchanged (z/OS DFSMSdfp Utilities, IEBGENER). So a new fixed
SYSUT2 holds each card padded to 80 bytes, with no line ending, and a later IDCAMS REPRO reads those records.
Every case here is a real scan of JCL, then the forge: the engine must carry the cards and the forge must bind them.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_forged_spring as efs  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402

SKELETONS = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
APP = "//APPJOB JOB 1\n//RUN EXEC PGM=POSTIT\n"
NEW = "DSN=T.CARDS.PS,DISP=(NEW,CATLG),DCB=(LRECL=80,RECFM=FB)"
LONG = "X" * 80


def _job(pgm: str = "IEBGENER", sysut1: str = "*\nONE\n  TWO\n/*", sysut2: str = NEW, name: str = "GEN") -> str:
    return (
        f"//{name} JOB 1\n//S1 EXEC PGM={pgm}\n//SYSPRINT DD SYSOUT=*\n//SYSUT1 DD {sysut1}\n"
        f"//SYSUT2 DD {sysut2}\n//SYSIN DD DUMMY\n"
    )


def _forge(root: Path, jobs: dict[str, str]) -> BatchForge:
    repo = root / "jobs"
    repo.mkdir(parents=True)
    for name, jcl in {"APP": APP, **jobs}.items():
        (repo / f"{name}.jcl").write_text(jcl, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(repo, root / "scan"))
    sections = {
        "job_steps": {"facts": ir.job_steps()},
        "job_dds": {"facts": ir.job_dds()},
        "job_sysin": {"facts": ir.job_sysin()},
    }
    return BatchForge(SKELETONS, {"sections": sections, "control_members": {}}, "com.gitgalaxy", load_target(None))


# one scan of one estate holds every shape: each is its own job
ACCEPTED = {
    "STAR": (_job(), ["ONE", "  TWO"]),
    "ICE": (_job("ICEGENER"), ["ONE", "  TWO"]),
    "DATA": (_job(sysut1="DATA,DLM=ZZ\n//NOT A STATEMENT\n/*\nZZ"), ["//NOT A STATEMENT", "/*"]),
    "EMPTY": (_job(sysut1="*\n/*"), []),
    "BLANKEND": (_job(sysut1="*\nONE\n\n/*"), ["ONE", ""]),
    "COL80": (_job(sysut1=f"*\n{LONG}\n/*"), [LONG]),
    "MOD": (_job(sysut2="DSN=T.CARDS.PS,DISP=MOD"), ["ONE", "  TWO"]),
    "BLOCKED": (_job(sysut1="*,DCB=BLKSIZE=80\nA\n/*"), ["A"]),
}
REFUSED = {
    "COL81": (_job(sysut1=f"*\n{LONG}Y\n/*"), "column 80"),
    "TAB": (_job(sysut1="*\nA\tB\n/*"), "tab or non-ASCII"),
    "ACCENT": (_job(sysut1="*\ncafé\n/*"), "tab or non-ASCII"),
    "OLD": (_job(sysut2="DSN=T.CARDS.PS,DISP=SHR"), "DISP is not NEW or MOD"),
    "LRECL": (_job(sysut2="DSN=T.CARDS.PS,DISP=(NEW,CATLG),DCB=(LRECL=100,RECFM=FB)"), "LRECL=80"),
    "VB": (_job(sysut2="DSN=T.CARDS.PS,DISP=(NEW,CATLG),DCB=(LRECL=80,RECFM=VB)"), "LRECL=80"),
    "SPOOL": (_job(sysut2="SYSOUT=*"), "not one plain named data set"),
    "MEMBER": (_job(sysut2="DSN=T.LIB(MEM),DISP=SHR"), "not one plain named data set"),
    "TEMP": (_job(sysut2="DSN=&&T,DISP=(NEW,PASS)"), "not one plain named data set"),
    "CONCAT": (_job(sysut1="*\nA\n/*\n//  DD DSN=T.MORE,DISP=SHR"), "concatenates"),
    "SYMBOLS": (_job(sysut1="*,SYMBOLS=JCLONLY\n&A\n/*"), "SYSUT1 is not a dataset"),
    "NOUT1": (_job(sysut1="UNIT=SYSDA", sysut2="SYSOUT=*"), "SYSUT1 is not a dataset"),
}


@pytest.fixture(scope="module")
def estate(tmp_path_factory):
    cases = {**ACCEPTED, **REFUSED}
    jobs = {k: v[0].replace("//GEN JOB", f"//{k} JOB") for k, v in cases.items()}
    forge = _forge(tmp_path_factory.mktemp("cards"), jobs)
    return {j.job: j.steps[0] for j in forge.applications}


@pytest.mark.parametrize("case", ACCEPTED)
def test_the_cards_are_bound_padded_to_80(estate, case):
    st = estate[case]
    assert st.refused is None
    ((_, dd, body),) = st.instream
    assert (dd, body) == ("SYSUT1", "\n".join(c.ljust(80) for c in ACCEPTED[case][1]))
    assert 'Dd.instream("SYSUT1", ' in BatchForge._dds(st)


@pytest.mark.parametrize("case", REFUSED)
def test_a_shape_the_model_does_not_cover_is_refused_by_name(estate, case):
    assert REFUSED[case][1] in (estate[case].refused or "")


def test_another_programs_sysut1_data_is_not_bound_as_cards(tmp_path):
    forge = _forge(tmp_path, {"GEN": _job("IEBCOPY")})
    st = forge.applications[0].steps[0]
    assert not st.instream and not forge.card_datasets  # #10086: a fact, never IEBGENER's card deck


def test_cards_are_not_read_as_control_statements(tmp_path):
    forge = _forge(tmp_path, {"GEN": _job(sysut1="*\n DEFINE CLUSTER(NAME(T.X) RECORDSIZE(9 9))\n/*")})
    assert not forge.cluster_sizes


LOAD = (
    _job(sysut1="*\nK1 first\nK2 second\n/*")
    + """//S2 EXEC PGM=IDCAMS
//SYSIN DD *
  DEFINE CLUSTER(NAME(T.K) KEYS(2 0) RECORDSIZE(80 80) INDEXED)
/*
//S3 EXEC PGM=IDCAMS
//IN DD DSN=T.CARDS.PS,DISP=SHR
//OUT DD DSN=T.BACK,DISP=(NEW,CATLG)
//SYSIN DD *
  REPRO INFILE(IN) OUTDATASET(T.K)
  REPRO INDATASET(T.K) OUTFILE(OUT)
/*
"""
)


def _run(tmp_path: Path, forge: BatchForge, job_name: str, staged: dict[str, bytes]) -> tuple[list[str], Path]:
    """Compile the generated project and run job `job_name` over `staged` data sets: (each step's RC, data sets)."""
    jars = efs.classpath()
    if jars is None or shutil.which("javac") is None or shutil.which("java") is None:
        pytest.skip("no JDK or no Spring jars in the local Maven repository")
    src = tmp_path / "src"
    for (_, where), group in forge.sources().items():
        (src / where).mkdir(parents=True, exist_ok=True)
        for name, text in group.items():
            if name != "BatchJobController":
                (src / where / f"{name}.java").write_text(text, encoding="utf-8")
    (src / "service").mkdir(exist_ok=True)
    cls = efs._service_class("POSTIT")
    (src / "service" / f"{cls}.java").write_text(efs.STUB.replace("{cls}", cls), encoding="utf-8")
    (src / "batch" / "SpringDrive.java").write_text(efs.DRIVE.replace("{pkg}", efs.PKG), encoding="utf-8")
    cp = ":".join(map(str, jars))
    classes, ds = tmp_path / "classes", tmp_path / "datasets"
    classes.mkdir()
    ds.mkdir()
    for dsn, raw in staged.items():
        (ds / dsn).write_bytes(raw)
    javac = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-cp", cp, "-d", str(classes), *map(str, src.rglob("*.java"))],
        capture_output=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert javac.returncode == 0, javac.stderr[-4000:]
    (job,) = (j for j in forge.applications if j.job == job_name)
    out = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", f"{classes}:{cp}",
         f"{efs.PKG}.SpringDrive", str(ds), "false", f"{efs.PKG}.{job.cls}"],
        capture_output=True, encoding="utf-8", check=False, timeout=120,
    )  # fmt: skip
    assert out.returncode == 0, out.stderr[-4000:]
    steps = [line.split("\t") for line in out.stdout.splitlines() if line.startswith("STEP\t")]
    return [s[2] for s in steps], ds


def test_the_copy_writes_fixed_records_and_idcams_reads_them(tmp_path):
    """The generated job, compiled and run: SYSUT2 is two 80-byte records and REPRO loads them as two records."""
    codes, ds = _run(tmp_path, _forge(tmp_path, {"GEN": LOAD}), "GEN", {})
    assert codes == ["RC=0"] * 3
    cards = b"K1 first".ljust(80) + b"K2 second".ljust(80)
    assert (ds / "T.CARDS.PS").read_bytes() == cards
    # two records came out of the KSDS: REPRO read two 80-byte records, not one 160-byte line
    assert (ds / "T.BACK").read_bytes().split(b"\n") == [b"K1 first".ljust(80), b"K2 second".ljust(80), b""]


FB40 = ",DCB=(LRECL=40,RECFM=FB)"


def _flat(name: str, dcb: str, out: str = "") -> str:
    return f"""//{name} JOB 1
//S1 EXEC PGM=IDCAMS
//IN DD DSN=T.{name}.FLAT,DISP=SHR{dcb}
//OUT DD DSN=T.{name}.BACK,DISP=(NEW,CATLG){out}
//SYSIN DD *
  DEFINE CLUSTER(NAME(T.{name}.K) KEYS(2 0) RECORDSIZE(40 40) INDEXED)
  REPRO INFILE(IN) OUTDATASET(T.{name}.K)
  REPRO INDATASET(T.{name}.K) OUTFILE(OUT)
/*
"""


FLAT = b"K1 first".ljust(40) + b"K2 second".ljust(40)


def test_only_one_stated_fixed_length_is_used(tmp_path):
    jobs = {
        "ONE": _flat("ONE", FB40),
        "VAR": _flat("VAR", ",DCB=(LRECL=40,RECFM=VB)"),
        "BARE": _flat("BARE", ""),
        "TWO": _flat("TWO", FB40),
        "TWOB": _flat("TWO", ",DCB=(LRECL=80,RECFM=FB)").replace("//TWO JOB", "//TWOB JOB"),
    }
    assert _forge(tmp_path, jobs)._idcams_fixed_lengths() == [("T.ONE.FLAT", 40)]


# #12139: a staged fixed-block data set has no line ending; its DCB says where each record ends
def test_idcams_reads_a_flat_file_by_its_stated_lrecl(tmp_path):
    forge = _forge(tmp_path, {"LEN": _flat("LEN", FB40, FB40)})
    codes, ds = _run(tmp_path, forge, "LEN", {"T.LEN.FLAT": FLAT})
    assert codes == ["RC=0"]
    # the new output states LRECL=40 too, so a program reads it: the records alone, no line ending
    assert (ds / "T.LEN.BACK").read_bytes() == FLAT


def test_without_a_stated_lrecl_the_same_bytes_are_one_record_and_the_step_fails(tmp_path):
    codes, _ = _run(tmp_path, _forge(tmp_path, {"BARE": _flat("BARE", "", FB40)}), "BARE", {"T.BARE.FLAT": FLAT})
    assert codes != ["RC=0"]
