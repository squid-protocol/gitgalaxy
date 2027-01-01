"""#12139 (register X93, ASSUMED): an IEBCOPY library copy no later step reads is generated as a member copy, and the
job it is in is generated. Any other shape leaves the job a build job."""

import shutil
import subprocess
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.det import iebutil
from gitgalaxy.tools.cobol_to_java.java_target import load_target

JAVA = Path(__file__).resolve().parents[2] / "gitgalaxy/tools/cobol_to_java/det/cobolrt/job/IebUtil.java"

FILE = "jcl/UTIL.jcl"
DECK = " COPY OUTDD=SYSUT2,INDD=SYSUT1\n SELECT MEMBER=(APPRPT,APPDB2)\n"
LIBS = {"SYSUT1": "APP.LOADLIB", "SYSUT2": "APP.LOADBAK"}


def _forge(deck: str = DECK, *, parm: str | None = None, later: str | None = None) -> BatchForge:
    steps = [{"step": "CPY", "ordinal": 1, "line": 1, "program": "IEBCOPY", "parm": parm}]
    where = {"file": FILE, "ordinal": 1, "proc_step": None}
    rows = [{**where, "dd": dd, "kind": "DATASET", "dsn": dsn} for dd, dsn in LIBS.items()]
    rows.append({**where, "dd": "SYSIN", "kind": "INSTREAM"})
    if later:
        steps.append({"step": "NEXT", "ordinal": 2, "line": 9, "program": "IEFBR14"})
        rows.append({"file": FILE, "ordinal": 2, "proc_step": None, "dd": "IN", "kind": "DATASET", "dsn": later})
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "UTILJOB", "steps": steps}]},
        "job_dds": {"facts": rows},
        "job_sysin": {"facts": [{**where, "dd": "SYSIN", "body": deck}]},
    }
    run = {"step": "RUN", "ordinal": 1, "line": 1, "program": "POSTIT"}  # a utility job is generated beside an app job
    sections["job_steps"]["facts"].append({"file": "jcl/APP.jcl", "job": "APPJOB", "steps": [run]})
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _job(forge: BatchForge):
    return next(j for j in forge.jobs if j.job == "UTILJOB")


def test_a_library_copy_is_generated_as_a_member_copy():
    forge = _forge()
    job = _job(forge)
    assert job.forged and job.kind == "utility"
    assert forge._step_todo(job.steps[0]) is None
    assert "APP.LOADBAK" in job.steps[0].assumed and "X93" in job.steps[0].assumed
    cfg = next(t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith("UtiljobJobConfig"))
    assert "steps.iebcopy(" in cfg and 'Copy("SYSUT2", "SYSUT1", java.util.List.of("APPRPT", "APPDB2")' in cfg
    assert "IEBCOPY library copy not run (ASSUMED, X93)" in cfg  # logged when the input library is not there


@pytest.mark.parametrize(
    "deck, parm",
    [
        (" COPYMOD OUTDD=SYSUT2,INDD=SYSUT1\n", None),
        (" COPY OUTDD=SYSUT3,INDD=SYSUT1\n", None),
        (" SELECT MEMBER=(APPRPT)\n", None),
        (DECK, "SIZE=4096K"),
        (" COPY OUTDD=SYSUT1,INDD=SYSUT1\n", None),
        (DECK + " EXCLUDE MEMBER=APPX\n", None),
    ],
)
def test_another_shape_stays_a_build_job(deck, parm):
    job = _job(_forge(deck, parm=parm))
    assert not job.forged and job.kind == "build" and not job.steps[0].assumed


@pytest.mark.parametrize("later", ["APP.LOADBAK", "APP.LOADBAK(APPRPT)", "*.CPY.SYSUT2"])
def test_a_copy_a_later_step_reads_is_not_assumed(later):
    job = _job(_forge(later=later))
    assert not job.steps[0].assumed and job.steps[0].ieb is None and "then reads" in job.steps[0].refused
    assert not job.forged


def test_a_later_step_reading_something_else_keeps_the_assumption():
    assert _job(_forge(later="APP.OTHER")).steps[0].assumed


@pytest.mark.parametrize(
    "deck, read",
    [
        (DECK, [("SYSUT2", "SYSUT1", ["APPRPT", "APPDB2"], [])]),
        (" COPY OUTDD=O,INDD=I\n", [("O", "I", [], [])]),
        (" COPY OUTDD=O,INDD=I\n EXCLUDE MEMBER=A\n EXCLUDE MEMBER=(B,C)\n", [("O", "I", [], ["A", "B", "C"])]),
    ],
)
def test_the_copy_statements_that_are_read(deck, read):
    assert iebutil.library_copies(deck) == read


@pytest.mark.parametrize(
    "deck",
    ["", " SELECT MEMBER=A\n", " COPY OUTDD=O,INDD=(I,(J,R))\n", DECK + " SELECT MEMBER=APPRPT\n",
     " COPY OUTDD=O,INDD=I\n SELECT MEMBER=((A,B,R))\n"],
)  # fmt: skip
def test_the_copy_statements_that_are_refused(deck):
    with pytest.raises(iebutil.Refused):
        iebutil.library_copies(deck)


PROBE = """
import java.nio.file.*;
import java.util.List;
public class Probe {
    static void run(String in, String out, List<String> select, List<String> exclude) throws Exception {
        try {
            System.out.println(IebUtil.copy(Path.of(in), Path.of(out), select, exclude));
        } catch (UnsupportedOperationException e) {
            System.out.println("refused");
        }
    }
    public static void main(String[] a) throws Exception {
        run("NONE", "OUT", List.of("A"), List.of());
        Files.writeString(Path.of("LIB(A)"), "a");
        Files.writeString(Path.of("LIB(B)"), "b");
        run("LIB", "OUT", List.of("A", "Z"), List.of());  // Z is not there: nothing is written
        System.out.println(Files.exists(Path.of("OUT(A)")));
        run("LIB", "OUT", List.of("A"), List.of());
        System.out.println(Files.readString(Path.of("OUT(A)")) + Files.exists(Path.of("OUT(B)")));
        run("LIB", "OUT", List.of(), List.of());  // A is already there: not replaced
        System.out.println(Files.exists(Path.of("OUT(B)")));
        run("LIB", "ALL", List.of(), List.of("A"));
        System.out.println(Files.exists(Path.of("ALL(A)")) + " " + Files.readString(Path.of("ALL(B)")));
    }
}
"""


@pytest.mark.skipif(not shutil.which("javac"), reason="needs a JDK")
def test_the_runtime_copies_the_members_and_refuses_what_it_does_not_model(tmp_path):
    (tmp_path / "IebUtil.java").write_text(
        JAVA.read_text(encoding="utf-8").replace("package __PACKAGE__.cobolrt.job;", "")
    )
    (tmp_path / "Probe.java").write_text(PROBE)
    flags = ["-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8"]
    subprocess.run(["javac", "-d", ".", "IebUtil.java", "Probe.java"], cwd=tmp_path, check=True, timeout=60)
    got = subprocess.run(["java", *flags, "-cp", ".", "Probe"], cwd=tmp_path, check=True, timeout=60,
                         capture_output=True, encoding="utf-8")  # fmt: skip
    assert got.stdout.split("\n")[:-1] == [
        "false",
        "refused",
        "false",
        "true",
        "afalse",
        "refused",
        "false",
        "true",
        "false b",
    ]
