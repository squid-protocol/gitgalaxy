"""#4891: the GENERATED Spring Batch jobs against the seven IBM-written data-flow answers (`&&` temporaries, system-named
temporaries, DUMMY / NULLFILE, concatenations, SYSOUT).

`tests/equivalence/jcl/dataflow/scenarios.json` was written from IBM's JCL Reference before any evaluator ran on it
(`test_jcl_dataflow_case.py` holds the evaluator to it). Here the jobs are scanned, read back through `galaxy_ir` and
forged, and each answer is set against the generated `List<Dd>` constants and the step tasklets; the runtime behaviour
(`DatasetResolver`, `JclSteps`) is run as Java.

A DD that names no dataset is carried too: `Dd.dummy`, `Dd.spool` (class and OUTPUT references as written: `*` and
`*.NAME` are not resolved here) and a system-named temporary as a `&&SYS..` dataset of its own step and DD. A DUMMY
reads empty and drops what is written; a SYSOUT DD is refused by name when opened (there is no spool).
"""

from __future__ import annotations

import json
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
# (job, step) refused by name because the program opens a concatenation
CONCAT_REFUSED = {("CATJOB", "M1"): "IN, IN2", ("CATJOB", "M2"): "IN", ("CATTMP", "K3"): "IN"}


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


def test_a_dummy_creates_nothing(configs):
    assert "PAY.REAL" not in configs["DUMJOB"]


@pytest.mark.parametrize("case", DOC["scenarios"], ids=lambda s: s["id"])
def test_a_temporary_is_deleted_after_the_answers_step(case, configs):
    config = configs[case["job"]]
    wrapped = set(re.findall(r'steps\.dropping\(steps\.\w+\("(\w+)"', config))
    named, deleting = set(), set()
    for step, body in re.findall(r"List<Dd> DDS_(\w+) = List\.of\((.*)\);", config):
        # a system-named temporary aside: job_dds records no disposition for it
        for status, end in re.findall(r'new Dd\("[^"]+", "&&(?!SYS)[^"]+", ([^,]+), ([^,]+), [^)]+\)', body):
            named.add(step)
            if end == '"DELETE"' or (end == "null" and status == '"NEW"'):
                deleting.add(step)
    assert wrapped == named  # every step naming a temporary is held to its lifetime
    want = {t["deleted_after"] for t in case.get("temporaries", {}).values()} - {"JOB"}
    assert deleting == want


def test_a_program_that_opens_a_concatenation_is_refused_by_name(forge):
    refused = {(j.job, st.jcl): st.concat_refused for j in forge.applications for st in j.steps if st.concat_refused}
    assert set(refused) == set(CONCAT_REFUSED)
    for where, names in CONCAT_REFUSED.items():
        assert refused[where].startswith(f"reads the concatenation {names},"), where
    todo = {forge._step_todo(st) for j in forge.applications for st in j.steps if st.concat_refused}
    assert all("not run: a utility step to port" in t for t in todo)


# ---- the generated runtime, run ----------------------------------------------------------------------------------

PROBE = """package com.gitgalaxy.batch;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.stream.Stream;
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
                resolver.path(nul.get(3));
            } catch (IOException e) {
                throw new UncheckedIOException(e);
            } catch (UnsupportedOperationException e) {
                System.out.println("SPOOL\\t" + e.getMessage());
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
                List.of(first, dd("SYSUT2", "OLD.OUT", "NEW", null)),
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


def test_a_dummy_reads_empty_and_a_sysout_is_refused_by_name(ran):
    rows, _, _ = ran
    assert ["DUMMY", "0"] in rows  # what was written to it is gone at the next open
    (message,) = [r[1] for r in rows if r[0] == "SPOOL"]
    assert message.startswith("OUT is a SYSOUT DD")


def test_a_temporary_outside_its_life_is_refused_by_name(ran):
    rows, _, _ = ran
    refused = {r[1]: r[2] for r in rows if r[0] == "REFUSED"}
    assert set(refused) == {"never", "twice", "deleted", "KEEP", "CATLG", "UNCATLG", "other job", "bypassed",
                            "mod member", "mod self"}  # fmt: skip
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
    assert seen["after refusals"] == seen["after append"]


def test_no_answer_job_is_refused_a_temporary(ran):
    rows, _, _ = ran
    assert ["ANSWERS", "allocated"] in rows
