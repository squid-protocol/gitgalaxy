"""#4891: the GENERATED Spring Batch jobs against the seven IBM-written data-flow answers (`&&` temporaries, system-named
temporaries, DUMMY / NULLFILE, concatenations, SYSOUT).

`tests/equivalence/jcl/dataflow/scenarios.json` was written from IBM's JCL Reference before any evaluator ran on it
(`test_jcl_dataflow_case.py` holds the evaluator to it). Here the jobs are scanned, read back through `galaxy_ir` and
forged, and each answer is set against the generated `List<Dd>` constants and the step tasklets; the runtime behaviour
(`DatasetResolver`, `JclSteps`) is run as Java.

A DD that names no dataset is carried too: `Dd.dummy`, `Dd.spool` (class and OUTPUT references as written: `*` and
`*.NAME` are not resolved here) and a system-named temporary as a `&&SYS..` dataset of its own step and DD. A DUMMY
reads empty and drops what is written; a SYSOUT DD is a spool file of the job, emptied when its step allocates it (#10086).

A program step is run on `steps.bind(DDS_..)`: the entries of one DD name are their concatenation, read in the order
coded by the program's files and by those of a program it CALLs; opened any other way it is refused by name. So is one with a member that names no dataset (in-stream, PATH=), in any
position.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[0] / "tools"))
import equivalence_forged_spring as efs  # noqa: E402
import test_batch_sort_lowering_4268 as srt  # noqa: E402
import test_det_programs as det  # noqa: E402
import test_jcl_forged_job_carddemo as slice1  # noqa: E402
import test_jcl_forged_job_proc as proc  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402

DOC = json.loads((HERE.parent / "equivalence/jcl/dataflow/scenarios.json").read_text(encoding="utf-8"))
# the programs of the answer jobs (not utilities) and the DD names each opens: what `dataset_lineage` would state
PROGRAMS = {
    "RPT": ["IN"], "RPT2": ["IN"], "MAKE": ["OUT"], "USE": ["IN"], "USE2": ["IN"], "CHK": [], "COPY": ["SYSUT1"],
    "MERGE": ["IN", "IN2", "OUT"], "MERGE2": ["IN"],
}  # fmt: skip


@pytest.fixture(scope="module")
def forge(tmp_path_factory):
    """One forge over the seven jobs, from a real scan of them."""
    tmp = tmp_path_factory.mktemp("jclflow")
    repo = tmp / "repo"
    for job, lines in proc._jobs(DOC["flow_jcl"]).items():
        proc._write(repo / f"jcl/{job}.jcl", lines)
    ir = load_galaxy_ir(scan_to_db(repo, tmp / "scan"))
    skeletons = {
        name: {
            "program": {"program_ids": [name], "file": f"cbl/{name}.cbl"},
            "sections": {"dataset_lineage": {"facts": [{"dd_name": dd, "modes": ["INPUT"]} for dd in dds]}},
        }
        for name, dds in PROGRAMS.items()
    }
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": ir.job_dds()}}
    return slice1.forge_mod.BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))


@pytest.fixture(scope="module")
def configs(forge) -> dict[str, str]:
    """job name -> its generated JobConfig source."""
    (batch,) = [group for key, group in forge.sources().items() if key[1] == "batch"]
    return {j.job: batch[j.cls] for j in forge.applications}


def _generated(config: str) -> dict[str, list[tuple[str, str, str | None]]]:
    """STEP.DDNAME -> the (DD, dsn, generation) entries of the step's generated `List<Dd>`, in order."""
    out: dict[str, list] = {}
    for step, body in re.findall(r"List<Dd> DDS_(\w+) = List\.of\((.*)\);", config):
        for name, dsn, gen in re.findall(r'new Dd\("([^"]+)", "([^"]+)", [^,]+, [^,]+, ([^)]+)\)', body):
            out.setdefault(f"{step}.{name}", []).append((name, dsn, None if gen == "null" else gen.strip('"')))
    return out


def _unnamed(config: str) -> dict[str, list[tuple]]:
    """STEP.DDNAME -> the generated entries of a DD that names no dataset."""
    out: dict[str, list] = {}
    for step, body in re.findall(r"List<Dd> DDS_(\w+) = List\.of\((.*)\);", config):
        for name in re.findall(r'Dd\.dummy\("([^"]+)"\)', body):
            out.setdefault(f"{step}.{name}", []).append(("dummy",))
        for name, cls, refs in re.findall(r'Dd\.spool\("([^"]+)", "([^"]+)", (null|"[^"]*")\)', body):
            out.setdefault(f"{step}.{name}", []).append(("sysout", cls, None if refs == "null" else refs[1:-1]))
        for name, dsn in re.findall(r'new Dd\("([^"]+)", "(&&SYS[^"]+)"', body):
            out.setdefault(f"{step}.{name}", []).append(("temp", dsn))
    return out


def test_the_seven_answers_are_all_here(configs):
    assert len(DOC["scenarios"]) == 7
    assert {s["job"] for s in DOC["scenarios"]} == set(configs)


@pytest.mark.parametrize("case", DOC["scenarios"], ids=lambda s: s["id"])
def test_each_bound_dd_is_the_answers_and_each_unbound_one_is_named(case, configs):
    got = _generated(configs[case["job"]])
    for key, want in case["expect"].items():
        if "datasets" in want:
            read = [dsn if gen is None else f"{dsn}({gen})" for _, dsn, gen in got.get(key, [])]
            assert read == want["datasets"], key
            continue
        (bound,) = _unnamed(configs[case["job"]])[key]
        if want.get("dummy"):
            assert bound == ("dummy",), key
        elif want.get("temporary"):
            assert bound[0] == "temp" and bound[1].startswith("&&SYS") and bound[1].endswith(key), key
        else:  # the class and OUTPUT references as written: `*` is MSGCLASS, `*.NAME` an OUTPUT statement
            msgclass = case.get("msgclass")
            assert bound[0] == "sysout" and (msgclass if bound[1] == "*" else bound[1]) == want["dd_class"], key
            refs = [r.removeprefix("*.") for r in bound[2].split(",")] if bound[2] else []
            assert refs == want.get("output", []), key


# The answer file refuses a SYSOUT class it cannot name (`SYSOUT=*` with no MSGCLASS, `SYSOUT=(,)`) and does not say which
# class wins when a DD and its OUTPUT statement both code one. The forged job resolves no class: it carries each as
# written and spools the DD all the same (the class never reaches `DatasetResolver`), so it makes no claim to refuse.
_CLASSLESS = {
    "NOMSG": (["//NOMSG JOB (A),'X',CLASS=A", "//A EXEC PGM=RPT", "//P DD SYSOUT=*"], ("*", None)),
    "BLANK": (["//BLANK JOB (A),'X',MSGCLASS=H", "//A EXEC PGM=RPT", "//P DD SYSOUT=(,),OUTPUT=*.O1", "//O1 OUTPUT CLASS=B"],
              (None, "*.O1")),
    "BOTH": (["//BOTH JOB (A),'X',MSGCLASS=H", "//A EXEC PGM=RPT", "//P DD SYSOUT=A,OUTPUT=*.O1", "//O1 OUTPUT CLASS=B"],
             ("A", "*.O1")),
}  # fmt: skip


def test_a_sysout_class_the_answers_do_not_name_is_carried_as_written_and_never_resolved(tmp_path):
    for job, (lines, _) in _CLASSLESS.items():
        proc._write(tmp_path / f"repo/jcl/{job}.jcl", lines)
    ir = load_galaxy_ir(scan_to_db(tmp_path / "repo", tmp_path / "scan"))
    skeletons = {"RPT": {"program": {"program_ids": ["RPT"], "file": "cbl/RPT.cbl"},
                         "sections": {"dataset_lineage": {"facts": [{"dd_name": "P", "modes": ["OUTPUT"]}]}}}}  # fmt: skip
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": ir.job_dds()}}
    forge = slice1.forge_mod.BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    (batch,) = [group for key, group in forge.sources().items() if key[1] == "batch"]
    for job in forge.applications:
        cls, ref = _CLASSLESS[job.job][1]
        want = f'Dd.spool("P", {json.dumps(cls) if cls else "null"}, {json.dumps(ref) if ref else "null"})'
        assert want in batch[job.cls], job.job
    assert {j.job for j in forge.applications} == set(_CLASSLESS)


def test_a_dummy_creates_nothing(configs):
    assert "PAY.REAL" not in configs["DUMJOB"]


@pytest.mark.parametrize("case", DOC["scenarios"], ids=lambda s: s["id"])
def test_a_temporary_is_deleted_after_the_answers_step(case, configs):
    config = configs[case["job"]]
    wrapped = set(re.findall(r'steps\.dropping\(steps\.\w+\("(\w+)"', config))
    named, deleting = set(), set()
    for step, body in re.findall(r"List<Dd> DDS_(\w+) = List\.of\((.*)\);", config):
        for dsn, status, end in re.findall(r'new Dd\("[^"]+", "(&&[^"]+)", ([^,]+), ([^,]+), [^)]+\)', body):
            named.add(step)
            # a system-named temporary is held too, but job_dds records no disposition for the answers to check
            if not dsn.startswith("&&SYS") and (end == '"DELETE"' or (end == "null" and status == '"NEW"')):
                deleting.add(step)
    assert wrapped == named  # every step with a temporary is held to its lifetime
    want = {t["deleted_after"] for t in case.get("temporaries", {}).values()} - {"JOB"}
    assert deleting == want


def test_a_program_that_reads_a_concatenation_runs_on_its_bound_dds(forge, configs):
    assert not [st.jcl for j in forge.applications for st in j.steps if st.concat_refused]
    for job, step in (("CATJOB", "M1"), ("CATJOB", "M2"), ("CATTMP", "K3")):
        assert f".runBatch(steps.bind(DDS_{step}), " in configs[job], (job, step)
    assert "Dd.unbindable" not in "".join(configs.values())


def test_a_concatenation_the_call_overrides_is_not_bound_and_idcams_still_refuses_one():
    def row(name, source, line, proc_step="S1"):
        return {"dd": name, "source": source, "line": line, "proc_step": proc_step}

    forge_cls = slice1.forge_mod.BatchForge
    own = [row("IN", "p.prc", 3), row("IN", "p.prc", 4)]
    assert forge_cls._overridden(own) == []
    assert forge_cls._overridden([row("IN", "j.jcl", 9), row("IN", "p.prc", 4)]) == ["IN"]
    assert forge_cls._overridden([row("IN", "j.jcl", 9), row("IN", "j.jcl", 4)]) == ["IN"]  # an in-stream procedure
    assert forge_cls._overridden([row("IN", "j.jcl", 9, None), row("IN", "j.jcl", 4, None)]) == []  # no procedure


def test_a_merge_input_that_is_a_concatenation_is_not_lowered():
    dds = [{"dd": "SORTIN01", "dsn": d, "lrecl": 80, "recfm": "FB"} for d in ("A.ONE", "A.TWO")]
    step = srt._step(srt._forge([*dds, {"dd": "SORTOUT", "dsn": "C"}], " MERGE FIELDS=(1,4,CH,A),EQUALS\n"))
    assert step.lowered is None and "SORTIN01 is a concatenation (not modelled)" in step.refused


# step -> (its DD statements, whether the job holds the step's temporaries to their lifetime)
_HELD = {
    "SYSSPACE": (["//IN       DD SPACE=(TRK,1)"], True),
    "SYSUNIT": (["//IN       DD UNIT=SYSDA"], True),
    "SYSMIXED": (["//IN       DD DSN=A.B,DISP=SHR", "//WORK     DD UNIT=SYSDA,SPACE=(TRK,1)", "//OUT      DD DUMMY"], True),
    "NAMED": (["//IN       DD DSN=&&X,DISP=(NEW,PASS)"], True),
    "MEMBER": (["//IN       DD DSN=&&LIB(M),DISP=(NEW,PASS),SPACE=(TRK,(1,1,1))"], True),
    "PERM": (["//IN       DD DSN=A.B,DISP=(NEW,CATLG),UNIT=SYSDA,SPACE=(TRK,1)"], False),
    "NODSN": (["//IN       DD DUMMY", "//OUT      DD SYSOUT=*", "//SYSIN    DD *", "X", "/*"], False),
}  # fmt: skip


def test_every_step_with_a_temporary_named_or_not_is_held_to_its_lifetime(tmp_path):
    """#10086: a system-named temporary has no DSN in the facts, and its step is allocated and ended like any other, so
    one no program opens is still an empty data set. Written in the job and in a procedure it calls."""
    lines = ["//HELDJOB  JOB", "//WORKPROC PROC", "//INPROC   EXEC PGM=RPT", "//IN       DD UNIT=SYSDA", "// PEND"]
    for step, (dds, _) in _HELD.items():
        lines += [f"//{step:<8} EXEC PGM=RPT", *dds]
    lines.append("//CALL     EXEC WORKPROC")
    proc._write(tmp_path / "repo/jcl/HELDJOB.jcl", lines)
    ir = load_galaxy_ir(scan_to_db(tmp_path / "repo", tmp_path / "scan"))
    skeletons = {"RPT": {"program": {"program_ids": ["RPT"], "file": "cbl/RPT.cbl"},
                         "sections": {"dataset_lineage": {"facts": [{"dd_name": "IN", "modes": ["INPUT"]}]}}}}  # fmt: skip
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": ir.job_dds()}}
    forge = slice1.forge_mod.BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    (batch,) = [group for key, group in forge.sources().items() if key[1] == "batch"]
    (job,) = forge.applications
    config = batch[job.cls]
    steps = {st.name: st for j in forge.applications for st in j.steps}
    (inproc,) = [name for name in steps if name not in _HELD]
    want = {name: held for name, (_, held) in _HELD.items()} | {inproc: True}
    wrapped = set(re.findall(r'steps\.dropping\(steps\.\w+\("([^"]+)"', config))
    assert {name: name in wrapped for name in steps} == want


_MEMBERS = {"instream": ["DD *", "DATA", "/*"], "path": ["DD PATH='/u/x'"], "dataset": ["DD DSN=A.{n},DISP=SHR"]}


def _member(kind: str, ddname: str, n: int) -> list[str]:
    first, *body = _MEMBERS[kind]
    return [f"//{ddname:<8} {first.format(n=n)}", *body]


def test_an_instream_or_path_member_of_a_concatenation_is_carried_as_refused(tmp_path):
    """In first, middle and last position, and beside a single dataset; a concatenation of in-stream decks alone, which
    binds no dataset, is marked on every member too (#10086)."""
    shapes = {
        f"{kind[0].upper()}{at}{of}": [kind if i == at else "dataset" for i in range(of)]
        for kind in ("instream", "path")
        for of in (2, 3)
        for at in range(of)
    }
    lines = ["//CATJOB   JOB"]
    for step, kinds in shapes.items():
        lines.append(f"//{step:<8} EXEC PGM=RPT")
        for i, kind in enumerate(kinds):
            lines += _member(kind, "" if i else "IN", i)
    lines += ["//DECKS    EXEC PGM=RPT", *_member("instream", "SYSIN", 0), *_member("instream", "", 1)]
    proc._write(tmp_path / "repo/jcl/CATJOB.jcl", lines)
    ir = load_galaxy_ir(scan_to_db(tmp_path / "repo", tmp_path / "scan"))
    facts = ir.job_dds()
    for step, kinds in shapes.items():
        got = [d.get("kind") for d in facts if d["step"] == step]
        assert got == [None if k == "dataset" else "UNCARRIED" for k in kinds], step
    assert [d.get("kind") for d in facts if d["step"] == "DECKS"] == ["UNCARRIED", "UNCARRIED"]

    skeletons = {"RPT": {"program": {"program_ids": ["RPT"], "file": "cbl/RPT.cbl"},
                         "sections": {"dataset_lineage": {"facts": [{"dd_name": "IN", "modes": ["INPUT"]}]}}}}  # fmt: skip
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": facts}}
    built = slice1.forge_mod.BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    (batch,) = [group for key, group in built.sources().items() if key[1] == "batch"]
    config = batch[built.applications[0].cls]
    for step, kinds in shapes.items():
        (body,) = re.findall(rf"List<Dd> DDS_{step} = List\.of\((.*)\);", config)
        entries = re.findall(r'(new Dd|Dd\.unbindable)\("IN"', body)
        assert entries == ["new Dd" if k == "dataset" else "Dd.unbindable" for k in kinds], step
        assert f".runBatch(steps.bind(DDS_{step}), " in config, step


# ---- a det port's own files on a concatenation, run --------------------------------------------------------------

CALLED = """       IDENTIFICATION DIVISION.
       PROGRAM-ID. SUBR.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT INF ASSIGN TO INDD.
           SELECT VARF ASSIGN TO VARDD.
       DATA DIVISION.
       FILE SECTION.
       FD  INF.
       01  IN-REC PIC X(4).
       FD  VARF RECORD IS VARYING FROM 2 TO 8
           DEPENDING ON WS-LEN.
       01  VAR-REC PIC X(8).
       WORKING-STORAGE SECTION.
       01  WS-LEN PIC 9(4).
       LINKAGE SECTION.
       01  LS-A PIC X(4).
       PROCEDURE DIVISION USING LS-A.
           OPEN INPUT INF
           READ INF INTO LS-A
           CLOSE INF
           OPEN OUTPUT VARF
           CLOSE VARF
           GOBACK.
"""


@pytest.mark.parametrize("called", [True, False], ids=["called", "main"])
def test_only_a_called_programs_files_look_up_the_running_steps_dds(called, tmp_path):
    from gitgalaxy.tools.cobol_to_java.det import program as P

    (tmp_path / "SUBR.cbl").write_text(CALLED if called else CALLED.replace(" USING LS-A", ""), encoding="utf-8")
    det._batch_package(tmp_path / "project/src/main/java")
    entry = "    public int handleCall(CobolRef<String> a) {\n    }\n" if called else ""
    r = P.translate(tmp_path / "SUBR.cbl", [], f"public class SubrService {{\n{entry}}}\n", det.PKG, None,
                    tmp_path / "project", zos_comp5=False)  # fmt: skip
    bound = 'dd(datasets.bound(dds), "%s")' if called else 'dd(dds, "%s")'
    assert bound % "INDD" in r.java and bound % "VARDD" in r.java


DRIVE = """import p.batch.*;
import p.cobolrt.Storage;
import p.cobolrt.batch.DetFiles;
import java.util.List;

public class Main {
    static Dd dd(String dsn) {
        return new Dd("IN", dsn, "SHR", null, null);
    }

    /** What a program reads from IN when the running step binds `step` (a CALLed program: it was built with none). */
    static void run(String label, String mode, Dd... step) {
        DatasetResolver resolver = new DatasetResolver(System.getProperty("probe.dir"));
        resolver.bind(List.of(step));
        Storage rec = new Storage(4);
        DetFiles.Sequential file = new DetFiles.Sequential(new CobolFiles("", ""), "IN",
                () -> resolver.path(resolver.bound(List.of()).stream().filter(d -> d.name().equals("IN")).findFirst()
                        .orElse(null)), rec, 0, 4);
        try {
            StringBuilder read = new StringBuilder(file.open(mode));
            while (mode.equals("INPUT") && file.readNext().equals("00")) {
                read.append(new String(rec.bytes, java.nio.charset.StandardCharsets.ISO_8859_1));
            }
            file.close();
            System.out.println(label + "\\t" + read);
        } catch (UnsupportedOperationException e) {
            System.out.println(label + "\\t" + e.getMessage());
        }
        resolver.unbind();
        System.out.println(label + " after\\t" + resolver.bound(List.of()).size());
    }

    public static void main(String[] args) {
        run("coded", "INPUT", dd("TWO"), dd("ONE"));
        run("output", "OUTPUT", dd("ONE"), dd("TWO"));
        run("extend", "EXTEND", dd("ONE"), dd("TWO"));
        run("io", "I-O", dd("ONE"), dd("TWO"));
        run("dummy", "INPUT", dd("ONE"), Dd.dummy("IN"));
        run("missing", "INPUT", dd("ONE"), dd("NONE"));
        run("short", "INPUT", dd("ONE"), dd("SHORT"));
        run("override", "INPUT", dd("ONE"), Dd.unbindable("IN", "written in two places"));
        Dd none = Dd.unbindable("IN", "a DD that names no dataset");
        Dd[][] at = {{none, dd("ONE"), dd("TWO")}, {dd("ONE"), none, dd("TWO")}, {dd("ONE"), dd("TWO"), none},
                {none, dd("ONE")}, {dd("ONE"), none}};
        for (int i = 0; i < at.length; i++) {
            run("called " + i, "INPUT", at[i]);
            try {
                new DatasetResolver(System.getProperty("probe.dir"))
                        .path(Dd.concatenated(List.of(at[i])).get(0));
                System.out.println("step " + i + "\\tread");
            } catch (UnsupportedOperationException e) {
                System.out.println("step " + i + "\\t" + e.getMessage());
            }
        }
    }
}
"""


@pytest.fixture(scope="module")
def concatenated(tmp_path_factory) -> dict[str, str]:
    jdk = det._java()
    if jdk is None:
        pytest.skip("needs a JDK 17")
    work = tmp_path_factory.mktemp("concat")
    data = work / "datasets"
    data.mkdir()
    for name, content in (("ONE", b"one;"), ("TWO", b"two;2nd;"), ("SHORT", b"ab")):
        (data / name).write_bytes(content)
    (work / "Main.java").write_text(DRIVE, encoding="utf-8")
    rt = det._runtime_classes(True)
    det.javac_run(
        [str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-cp", str(rt), "-d", str(work), str(work / "Main.java")],
        check=True,
    )
    out = subprocess.run(
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", f"-Dprobe.dir={data}", "-cp",
         os.pathsep.join([str(work), str(rt)]), "Main"],
        capture_output=True, encoding="utf-8", check=True, timeout=60,
    )  # fmt: skip
    return dict(line.split("\t", 1) for line in out.stdout.splitlines())


def test_a_concatenation_is_read_in_the_order_coded_by_the_steps_binding(concatenated):
    assert concatenated["coded"] == "00two;2nd;one;"
    assert concatenated["coded after"] == "0"  # the binding ends with the step


def test_what_a_concatenation_cannot_bind_is_refused_by_name(concatenated):
    for label, mode in (("output", "OUTPUT"), ("extend", "EXTEND"), ("io", "I-O")):
        assert concatenated[label].startswith(f"OPEN {mode} of IN, a concatenation"), label
    assert concatenated["dummy"].startswith("IN concatenates a DUMMY DD")
    assert "is concatenated and is no dataset that exists" in concatenated["missing"]
    assert concatenated["short"].startswith("IN concatenates SHORT, whose length is no multiple")
    assert concatenated["override"].startswith("IN concatenates written in two places")
    for i in range(5):  # a member with no dataset, in every position: the CALLed program's lookup and the step's
        for who in ("called", "step"):
            assert concatenated[f"{who} {i}"].startswith("IN concatenates a DD that names no dataset"), (who, i)


# ---- the generated runtime, run ----------------------------------------------------------------------------------

PROBE = """package com.gitgalaxy.batch;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.stream.Stream;
import java.util.stream.Collectors;
import org.springframework.batch.core.Job;
import org.springframework.batch.core.Step;
import org.springframework.batch.core.job.builder.JobBuilder;
import org.springframework.batch.core.repository.JobRepository;
import org.springframework.batch.core.step.builder.StepBuilder;
import org.springframework.batch.core.step.tasklet.Tasklet;
import org.springframework.batch.repeat.RepeatStatus;
import org.springframework.transaction.PlatformTransactionManager;

public class ProbeJobConfig {
    private static Dd dd(String name, String dsn, String status, String end) {
        return new Dd(name, dsn, status, end, null);
    }

    /** Prints every file the datasets directory holds now, a job execution's number taken out of its directory. */
    private static Tasklet look(String label) {
        return (contribution, chunk) -> {
            Path root = Path.of(System.getProperty("probe.dir"));
            try (Stream<Path> all = Files.walk(root)) {
                all.filter(Files::isRegularFile).map(p -> root.relativize(p).toString().replace('\\\\', '/')).sorted()
                        .forEach(f -> System.out.println("SEEN\\t" + label + "\\t" + f.replaceAll("/J[0-9]+/", "/J/")
                                + "\\t" + read(root, f)));
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            return RepeatStatus.FINISHED;
        };
    }

    private static String read(Path root, String f) {
        try {
            return Files.readString(root.resolve(f));
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }

    /** The step, its refusal printed instead of failing the probe job. */
    private static Tasklet refused(String label, Tasklet t) {
        return (contribution, chunk) -> {
            try {
                return t.execute(contribution, chunk);
            } catch (UnsupportedOperationException e) {
                System.out.println("REFUSED\\t" + label + "\\t" + e.getMessage());
                return RepeatStatus.FINISHED;
            }
        };
    }

    private static void allocate(DatasetResolver resolver, String label, Dd one) {
        try {
            resolver.allocate(List.of(one));
        } catch (UnsupportedOperationException e) {
            System.out.println("REFUSED\\t" + label + "\\t" + e.getMessage());
        }
    }

    /** The generated DD lists of the seven answer jobs, allocated and ended step by step. */
    private static Tasklet answers() {
        return (contribution, chunk) -> {
            DatasetResolver resolver = new DatasetResolver(System.getProperty("probe.dir"));
//ANSWERS
            System.out.println("ANSWERS\\tallocated");
            return RepeatStatus.FINISHED;
        };
    }

    /** A program that opens none of its DDs: only the allocation acts (#10086). */
    private static Tasklet idle(JclSteps steps, String name, String cond, List<Dd> dds, String label) {
        return steps.dropping(steps.program(name, name, null, cond, null, () -> {
            try {
                look(label).execute(null, null);
            } catch (Exception e) {
                throw new IllegalStateException(e);
            }
            return 0;
        }), dds);
    }

    public Job probe(JobRepository repo, PlatformTransactionManager tx, JclSteps steps) {
        List<Dd> make = List.of(dd("K", "&&KEPT", "NEW", "PASS"), dd("G", "&&GONE", "NEW", null));
        List<Dd> join = List.of(dd("SYSUT1", "A.FIRST", "SHR", null), dd("SYSUT1", "A.SECOND", "SHR", null),
                dd("SYSUT2", "&&JOINED", "NEW", "PASS"));
        List<Dd> take = List.of(dd("SYSUT1", "&&JOINED", "OLD", "DELETE"), dd("SYSUT2", "SEEN", "NEW", "CATLG"));
        Tasklet unbound = (contribution, chunk) -> {
            try {
                new DatasetResolver(System.getProperty("probe.dir")).path(null);
            } catch (UnsupportedOperationException e) {
                System.out.println("UNBOUND\\t" + e.getMessage());
            }
            return RepeatStatus.FINISHED;
        };
        List<Dd> nul = List.of(Dd.dummy("SYSUT1"), dd("SYSUT2", "FROM.DUMMY", "NEW", "CATLG"),
                Dd.dummy("NUL"), Dd.spool("OUT", "A", null));
        Tasklet unnamed = (contribution, chunk) -> {
            DatasetResolver resolver = new DatasetResolver(System.getProperty("probe.dir"));
            try {
                Path p = resolver.path(nul.get(0));
                Files.writeString(p, "discarded");
                System.out.println("DUMMY\\t" + Files.size(resolver.path(nul.get(0))));
                resolver.allocate(nul);
                Path spool = resolver.path(nul.get(3));
                Files.writeString(spool, "spooled");
                System.out.println("SPOOL\\t" + Files.size(resolver.path(nul.get(3))));
                resolver.allocate(nul);
                System.out.println("RESPOOL\\t" + Files.size(resolver.path(nul.get(3))));
                System.out.println("EARLIER\\t" + Files.size(spool));
                for (String mode : List.of("INPUT", "I-O", "OUTPUT", "EXTEND")) {
                    try {
                        System.out.println("SPOOLOPEN\\t" + mode + "\\t" + (DatasetResolver.parts("OUT", mode, spool) == null));
                    } catch (UnsupportedOperationException e) {
                        System.out.println("SPOOLOPEN\\t" + mode + "\\trefused");
                    }
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            resolver.endJob(0);
            return RepeatStatus.FINISHED;
        };
        List<Dd> skipped = List.of(dd("S", "&&SKIPPED", "NEW", "PASS"));
        List<Dd> wants = List.of(dd("S", "&&SKIPPED", "OLD", null));
        List<Dd> modded = List.of(dd("M", "&&MODDED", "MOD", null));
        List<Dd> unopened = List.of(dd("P", "&&UNOPENED", "NEW", "PASS"), dd("D", "&&DROPPED", "NEW", null),
                dd("M", "&&UNMOD", "MOD", "PASS"), dd("S", "&&SYS0.IDLE.S", "NEW", null),
                dd("L", "&&LIB(ONE)", "NEW", "PASS"));
        List<Dd> receive = List.of(dd("SYSUT1", "&&UNOPENED", "OLD", "DELETE"),
                dd("SYSUT2", "FROM.UNOPENED", "NEW", "CATLG"));
        List<Dd> never = List.of(dd("N", "&&NOTRUN", "NEW", "PASS"));
        Dd first = dd("SYSUT1", "A.FIRST", "SHR", null);
        Dd second = dd("SYSUT1", "A.SECOND", "SHR", null);
        // DISP=MOD outputs (#10086): the steps run in this order, each onto what the ones before it left
        List<List<Dd>> appends = List.of(
                List.of(first, dd("SYSUT2", "MOD.OUT", "MOD", null)),  // missing: created
                List.of(second, dd("SYSUT2", "MOD.OUT", "MOD", null)),
                List.of(first, second, dd("SYSUT2", "MOD.OUT", "MOD", null)),
                List.of(Dd.dummy("SYSUT1"), dd("SYSUT2", "MOD.OUT", "MOD", null)),
                List.of(first, dd("SYSUT2", "&&APPEND", "MOD", "PASS")),
                List.of(second, dd("SYSUT2", "&&APPEND", "MOD", "PASS")),
                List.of(first, dd("SYSUT2", "&&NEWMOD", "NEW", "PASS")),
                List.of(second, dd("SYSUT2", "&&NEWMOD", "MOD", "PASS")),
                List.of(first, dd("SYSUT2", "MOD.LIB(ONE)", "MOD", null)),  // a new member
                List.of(first, dd("SYSUT2", "OLD.OUT", "NEW", "CATLG")),  // kept: a NEW with no disposition ends DELETE, and the OLD steps below need it
                List.of(second, dd("SYSUT2", "OLD.OUT", "OLD", null)),
                List.of(second, dd("SYSUT2", "OLD.OUT", "SHR", null)));
        Tasklet append = (contribution, chunk) -> {
            try {
                for (List<Dd> dds : appends) {
                    steps.dropping(steps.copy("APPEND", "APPEND", null, null, null, dds), dds)
                            .execute(contribution, chunk);
                }
                List<Dd> repro = List.of(dd("IN", "A.SECOND", "SHR", null), dd("OUT", "MOD.REPRO", "MOD", null));
                for (int i = 0; i < 2; i++) {
                    steps.copy("REPRO", "REPRO", null, null, null, repro, "IN", "OUT").execute(contribution, chunk);
                }
                look("after append").execute(contribution, chunk);
                refused("no dataset", steps.copy("NODS", "NODS", null, null, null, List.of(first,
                        Dd.unbindable("SYSUT1", "a DD that names no dataset"),
                        dd("SYSUT2", "MOD.OUT", "MOD", null)))).execute(contribution, chunk);
                refused("mod member", steps.copy("MEM", "MEM", null, null, null,
                        List.of(second, dd("SYSUT2", "MOD.LIB(ONE)", "MOD", null)))).execute(contribution, chunk);
                refused("mod self", steps.copy("SELF", "SELF", null, null, null,
                        List.of(first, dd("SYSUT1", "MOD.OUT", "SHR", null), dd("SYSUT2", "MOD.OUT", "MOD", null))))
                        .execute(contribution, chunk);
                look("after refusals").execute(contribution, chunk);
                Path root = Path.of(System.getProperty("probe.dir"));
                for (String left : List.of("MOD.OUT", "MOD.REPRO", "MOD.LIB(ONE)", "OLD.OUT")) {
                    Files.delete(root.resolve(left));
                }
            } catch (Exception e) {
                throw new IllegalStateException(e);
            }
            return RepeatStatus.FINISHED;
        };
        Tasklet kept = (contribution, chunk) -> {
            DatasetResolver resolver = new DatasetResolver(System.getProperty("probe.dir"));
            resolver.enter(7003);
            try {
                Dd made = dd("W", "&&WRITTEN", "NEW", "PASS");
                Path p = resolver.path(made);
                Files.writeString(p, "stale;");
                resolver.allocate(List.of(made));
                System.out.println("KEPT\tnew\t" + Files.size(p));
                Files.writeString(p, "data;");
                for (String status : List.of("OLD", "SHR", "MOD")) {
                    resolver.allocate(List.of(dd("W", "&&WRITTEN", status, "PASS")));
                    System.out.println("KEPT\t" + status + "\t" + Files.size(p));
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            resolver.endJob(7003);
            return RepeatStatus.FINISHED;
        };
        Tasklet members = (contribution, chunk) -> {
            DatasetResolver resolver = new DatasetResolver(System.getProperty("probe.dir"));
            resolver.enter(7004);
            try {
                for (String member : List.of("&&PDSM(ONE)", "&&PDSM(TWO)", "&&PDSMORE(ONE)")) {
                    Dd d = dd("M", member, member.equals("&&PDSM(TWO)") ? "MOD" : "NEW", "PASS");
                    resolver.allocate(List.of(d));
                    Files.writeString(resolver.path(d), "x;");
                }
                resolver.endStep(List.of(dd("M", "&&PDSM(TWO)", "OLD", "DELETE")));
                try (Stream<Path> all = Files.list(Path.of(System.getProperty("probe.dir"), "_TEMP", "J7004"))) {
                    System.out.println("MEMBERS\t" + all.map(f -> f.getFileName().toString()).sorted()
                            .collect(Collectors.joining(",")));
                }
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            }
            resolver.endJob(7004);
            return RepeatStatus.FINISHED;
        };
        Tasklet life = (contribution, chunk) -> {
            DatasetResolver resolver = new DatasetResolver(System.getProperty("probe.dir"));
            resolver.enter(7001);
            allocate(resolver, "never", dd("A", "&&NEVER", "OLD", null));
            allocate(resolver, "made", dd("B", "&&B", "NEW", "PASS"));
            allocate(resolver, "member", dd("B", "&&B(ONE)", "SHR", null));
            allocate(resolver, "twice", dd("C", "&&B", "NEW", "PASS"));
            resolver.endStep(List.of(dd("B", "&&B", "OLD", "DELETE")));
            allocate(resolver, "deleted", dd("D", "&&B", "SHR", null));
            allocate(resolver, "again", dd("D", "&&B", "NEW", "PASS"));
            for (String end : List.of("KEEP", "CATLG", "UNCATLG")) {
                allocate(resolver, end, dd("E", "&&E", "NEW", end));
            }
            resolver.enter(7002);
            allocate(resolver, "other job", dd("F", "&&B", "OLD", null));
            resolver.endJob(7001);
            resolver.endJob(7002);
            return RepeatStatus.FINISHED;
        };
        return new JobBuilder("probe", repo).listener(steps.abends())
                .start(step(repo, tx, "make", steps.dropping(
                        steps.iefbr14("MAKE", "MAKE", null, null, null, make), make)))
                .next(step(repo, tx, "after make", look("after make")))
                .next(step(repo, tx, "join", steps.dropping(
                        steps.copy("JOIN", "JOIN", null, null, null, join), join)))
                .next(step(repo, tx, "after join", look("after join")))
                .next(step(repo, tx, "take", steps.dropping(
                        steps.copy("TAKE", "TAKE", null, null, null, take), take)))
                .next(step(repo, tx, "after take", look("after take")))
                .next(step(repo, tx, "alloc", steps.iefbr14("ALLOC", "ALLOC", null, null, null, nul)))
                .next(step(repo, tx, "nulcopy", steps.copy("NULCOPY", "NULCOPY", null, null, null, nul)))
                .next(step(repo, tx, "empties", steps.copy("EMPTIES", "EMPTIES", null, null, null,
                        List.of(Dd.dummy("SYSUT1"), dd("SYSUT2", "STALE", "OLD", null)))))
                .next(step(repo, tx, "after empties", look("after empties")))
                .next(step(repo, tx, "unbound", unbound))
                .next(step(repo, tx, "unnamed", unnamed))
                .next(step(repo, tx, "skipped", steps.dropping(
                        steps.iefbr14("SKIP", "SKIP", null, "(0,LE)", null, skipped), skipped)))
                .next(step(repo, tx, "wants", refused("bypassed", steps.dropping(
                        steps.iefbr14("WANTS", "WANTS", null, null, null, wants), wants))))
                .next(step(repo, tx, "modded", steps.dropping(
                        steps.iefbr14("MODDED", "MODDED", null, null, null, modded), modded)))
                .next(step(repo, tx, "after mod", look("after mod")))
                .next(step(repo, tx, "idle", idle(steps, "IDLE", null, unopened, "during idle")))
                .next(step(repo, tx, "after idle", look("after idle")))
                .next(step(repo, tx, "receive", steps.dropping(
                        steps.copy("RECEIVE", "RECEIVE", null, null, null, receive), receive)))
                .next(step(repo, tx, "after receive", look("after receive")))
                .next(step(repo, tx, "notrun", idle(steps, "NOTRUN", "(0,LE)", never, "during notrun")))
                .next(step(repo, tx, "after notrun", look("after notrun")))
                .next(step(repo, tx, "append", append))
                .next(step(repo, tx, "kept", kept))
                .next(step(repo, tx, "members", members))
                .next(step(repo, tx, "life", life))
                .next(step(repo, tx, "answers", answers()))
                .build();
    }

    private static Step step(JobRepository repo, PlatformTransactionManager tx, String name, Tasklet t) {
        return new StepBuilder(name, repo).tasklet(t, tx).build();
    }
}
"""


def _replay(forge) -> str:
    """Java that allocates and ends each answer job's steps in order, from the generated `List<Dd>` constants."""
    (batch,) = [group for key, group in forge.sources().items() if key[1] == "batch"]
    lines = []
    for number, job in enumerate(forge.applications, 1):
        lines.append(f"resolver.enter({number});")
        for body in re.findall(r"List<Dd> DDS_\w+ = (List\.of\(.*\));", batch[job.cls]):
            lines.append(f"resolver.allocate({body});")
            lines.append(f"resolver.endStep({body});")
        lines.append(f"resolver.endJob({number});")
    return "\n".join(lines)


@pytest.fixture(scope="module")
def ran(forge, tmp_path_factory):
    """Every generated source (the seven JobConfigs included) compiled once, the probe job run once."""
    jars = efs.classpath()
    if jars is None or shutil.which("javac") is None or shutil.which("java") is None:
        pytest.skip("no JDK or no Spring jars in the local Maven repository")
    work = tmp_path_factory.mktemp("jclflowjava")
    src = work / "src" / "com" / "gitgalaxy"
    for (_, where), group in forge.sources().items():
        (src / where).mkdir(parents=True, exist_ok=True)
        for name, text in group.items():
            if name != "BatchJobController":
                (src / where / f"{name}.java").write_text(text, encoding="utf-8")
    (src / "service").mkdir(exist_ok=True)
    for name in PROGRAMS:
        cls = efs._service_class(name)
        (src / "service" / f"{cls}.java").write_text(efs.STUB.replace("{cls}", cls), encoding="utf-8")
    (src / "batch" / "ProbeJobConfig.java").write_text(PROBE.replace("//ANSWERS", _replay(forge)), encoding="utf-8")
    (src / "batch" / "SpringDrive.java").write_text(efs.DRIVE.replace("{pkg}", efs.PKG), encoding="utf-8")
    cp = ":".join(map(str, jars))
    classes = work / "classes"
    classes.mkdir()
    javac = subprocess.run(
        ["javac", "-encoding", "UTF-8", "-cp", cp, "-d", str(classes), *map(str, (work / "src").rglob("*.java"))],
        capture_output=True, encoding="utf-8", check=False,
    )  # fmt: skip
    assert javac.returncode == 0, javac.stderr[-4000:]
    ds = work / "datasets"
    ds.mkdir()
    (ds / "A.FIRST").write_bytes(b"one;")
    (ds / "A.SECOND").write_bytes(b"two;")
    (ds / "STALE").write_bytes(b"old;")
    out = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", f"-Dprobe.dir={ds}", "-cp", f"{classes}:{cp}",
         f"{efs.PKG}.SpringDrive", str(ds), "false", f"{efs.PKG}.ProbeJobConfig"],
        capture_output=True, encoding="utf-8", check=False, timeout=120,
    )  # fmt: skip
    assert out.returncode == 0, out.stderr[-4000:]
    rows = [line.split("\t") for line in out.stdout.splitlines()]
    seen: dict[str, dict[str, str]] = {}
    for row in rows:
        if row[0] == "SEEN":
            seen.setdefault(row[1], {})[row[2]] = row[3] if len(row) > 3 else ""
    left = sorted(p.relative_to(ds).as_posix() for p in ds.rglob("*") if p.is_file())
    return rows, seen, left


def test_the_probe_job_completes(ran):
    rows, _, _ = ran
    assert ["JOB", "probe", "COMPLETED", "COMPLETED"] in rows, [r for r in rows if r[0] != "SEEN"]


def test_a_temporary_is_the_jobs_own_and_goes_when_its_step_ends_it(ran):
    _, seen, _ = ran
    assert "_TEMP/J/&&KEPT" in seen["after make"] and "_TEMP/J/&&GONE" not in seen["after make"]
    assert "_TEMP/J/&&JOINED" in seen["after join"]
    assert "_TEMP/J/&&JOINED" not in seen["after take"] and "_TEMP/J/&&KEPT" in seen["after take"]


def test_a_concatenation_is_copied_whole_in_the_order_coded(ran):
    _, seen, _ = ran
    assert seen["after join"]["_TEMP/J/&&JOINED"] == "one;two;"
    assert seen["after take"]["SEEN"] == "one;two;"


def test_no_temporary_is_left_when_the_job_ends(ran):
    _, _, left = ran
    # ALLOC creates the dataset DD alone; NULCOPY and EMPTIES copy a DUMMY input onto their outputs
    assert left == ["A.FIRST", "A.SECOND", "FROM.DUMMY", "FROM.UNOPENED", "SEEN", "STALE"]


def test_a_dummy_input_leaves_the_output_empty(ran):
    _, seen, _ = ran
    assert seen["after take"]["STALE"] == "old;"
    assert seen["after empties"]["STALE"] == "" and seen["after empties"]["FROM.DUMMY"] == ""


def test_a_dd_the_job_binds_nothing_to_is_refused_by_name(ran):
    rows, _, _ = ran
    (message,) = [r[1] for r in rows if r[0] == "UNBOUND"]
    assert "it has no such DD, or an in-stream one" in message


def test_a_dummy_reads_empty_and_a_sysout_spools_what_is_written(ran):
    rows, _, _ = ran
    assert ["DUMMY", "0"] in rows  # what was written to it is gone at the next open
    assert ["SPOOL", "7"] in rows  # the spool keeps it (#10086) ...
    assert ["RESPOOL", "0"] in rows  # the next step's DD of that name is a new, empty spool ...
    assert ["EARLIER", "7"] in rows  # ... and the earlier step's spool still holds what it wrote (#10086)
    # an OPEN INPUT / I-O of a SYSOUT DD is refused by name (IBM refuses it); OUTPUT / EXTEND are not
    assert [r[2] for r in rows if r[0] == "SPOOLOPEN" and r[1] in ("INPUT", "I-O")] == ["refused", "refused"]
    assert [r[2] for r in rows if r[0] == "SPOOLOPEN" and r[1] in ("OUTPUT", "EXTEND")] == ["true", "true"]


def test_a_temporary_outside_its_life_is_refused_by_name(ran):
    rows, _, _ = ran
    refused = {r[1]: r[2] for r in rows if r[0] == "REFUSED"}
    assert set(refused) == {"never", "twice", "deleted", "KEEP", "CATLG", "UNCATLG", "other job", "bypassed",
                            "mod member", "mod self", "no dataset"}  # fmt: skip
    assert refused["never"].startswith("A (DSN=&&NEVER) is received while the job does not have it")
    assert "is NEW while the job still has the temporary" in refused["twice"]
    assert "IBM names only PASS or DELETE" in refused["KEEP"]
    assert refused["bypassed"].startswith("S (DSN=&&SKIPPED) is received")


def test_mod_on_a_temporary_the_job_does_not_have_creates_it_for_the_step(ran):
    _, seen, _ = ran
    assert "_TEMP/J/&&MODDED" not in seen["after mod"] and "_TEMP/J/&&KEPT" in seen["after mod"]


def test_a_new_temporary_no_program_opens_is_an_empty_data_set(ran):
    _, seen, _ = ran
    during = seen["during idle"]
    for name in ("&&UNOPENED", "&&DROPPED", "&&UNMOD", "&&SYS0.IDLE.S"):  # NEW, MOD-as-NEW, system-named
        assert during[f"_TEMP/J/{name}"] == "", name
    assert not [f for f in during if "&&LIB" in f]  # a new partitioned data set has no member
    after = seen["after idle"]
    assert "_TEMP/J/&&UNOPENED" in after and "_TEMP/J/&&UNMOD" in after
    assert "_TEMP/J/&&DROPPED" not in after and "_TEMP/J/&&SYS0.IDLE.S" not in after
    assert seen["after receive"]["FROM.UNOPENED"] == ""
    assert "_TEMP/J/&&UNOPENED" not in seen["after receive"]


def test_a_bypassed_step_creates_no_temporary(ran):
    _, seen, _ = ran
    assert "during notrun" not in seen
    assert not [f for f in seen["after notrun"] if "&&NOTRUN" in f]


def test_only_a_new_temporary_is_emptied(ran):
    rows, _, _ = ran
    sizes = {r[1]: r[2] for r in rows if r[0] == "KEPT"}
    assert sizes == {"new": "0", "OLD": "5", "SHR": "5", "MOD": "5"}


def test_a_mod_output_keeps_its_records_and_gets_the_input_after_them(ran):
    _, seen, _ = ran
    after = seen["after append"]
    assert after["MOD.OUT"] == "one;two;one;two;"  # created, appended, a concatenation, then nothing from a DUMMY
    assert after["MOD.REPRO"] == "two;two;"
    assert after["_TEMP/J/&&APPEND"] == after["_TEMP/J/&&NEWMOD"] == "one;two;"
    assert after["MOD.LIB(ONE)"] == "one;"
    assert after["OLD.OUT"] == "two;"  # NEW, OLD and SHR still replace
    assert not [f for f in after if "concat" in f]


def test_mod_onto_an_existing_member_or_an_input_is_refused_and_writes_nothing(ran):
    rows, seen, _ = ran
    refused = {r[1]: r[2] for r in rows if r[0] == "REFUSED"}
    assert "on a member that already exists" in refused["mod member"]
    assert "also an input" in refused["mod self"]
    assert refused["no dataset"].startswith("SYSUT1 is a DD that names no dataset")  # not copied without it
    assert seen["after refusals"] == seen["after append"]


def test_no_answer_job_is_refused_a_temporary(ran):
    rows, _, _ = ran
    assert ["ANSWERS", "allocated"] in rows


def test_deleting_a_temporary_partitioned_data_set_deletes_every_member(ran):
    rows, _, _ = ran
    (members,) = [r[1] for r in rows if r[0] == "MEMBERS"]
    assert members == "&&PDSMORE(ONE)"  # &&PDSM's two members go with it; another data set's member stays
