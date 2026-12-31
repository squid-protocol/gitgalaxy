"""#8886 slice 2: EXECUTE the forged Spring Batch jobs of a job case and compare each step with the COBOL chain.

`equivalence_forged_job.py` (slice 1) forges a job from the real JCL and REPLAYS its guard. This module runs the Java
the forge GENERATES: the estate's real `<Job>JobConfig` classes and the forge's own runtime (`JclSteps`, `JclConditions`,
`DatasetResolver`, `Dd`), compiled with javac against the Spring Batch 5.1 jars in the local Maven repository and run on
a real `JobRepository` (in-memory H2) and `TaskExecutorJobLauncher`. Each step's Spring exit status (`RC=n`,
`BYPASSED`, or the failure) is then read back and set against what the chain's step did.

The forge here is the REAL one for the estate: skeletons only for the estate's own COBOL programs, `job_steps` /
`job_dds` / `job_sysin` from a scan of the JCL. IDCAMS, SORT and IEFBR14 are the utilities they are, not estate programs
(slice 1's stand-in gave every program name a skeleton, so a utility-only job was forged there). Here a utility-only
job is generated when every step runs a utility the forge models (#10492, `Job.forged`); one with any other step is
"listed, not generated" and the report says so per step.

What is stood in, named in the result: a program step calls a stub service whose `runBatch` returns the chain's COBOL
return code for that step (the proven ports are not linked into THIS javac build: it has no JPA stack; #8886 slice 22
reads the generation the proven port wrote as the service of the same generated job from the chain's own run, a dataset
row's `ported`, see `equivalence_job.java_generations`). A utility step the forge cannot run
(`steps.utility`) FAILS the job as shipped (`strict`); with `gitgalaxy.batch.skip-unimplemented` it logs and returns 0
(`skip`): both are run and reported, neither is a pass for the chain's answer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PKG = "com.gitgalaxy.batch"
REPO = Path(__file__).resolve().parents[2]
M2 = Path.home() / ".m2" / "repository"
# (group path, artifact): the jars a generated job needs to compile and run on a real JobRepository.
_JARS = [
    ("org/springframework/batch", "spring-batch-core"), ("org/springframework/batch", "spring-batch-infrastructure"),
    ("org/springframework", "spring-beans"), ("org/springframework", "spring-context"),
    ("org/springframework", "spring-core"), ("org/springframework", "spring-jcl"), ("org/springframework", "spring-tx"),
    ("org/springframework", "spring-jdbc"), ("org/springframework", "spring-aop"),
    ("org/springframework", "spring-expression"), ("org/springframework/retry", "spring-retry"),
    ("io/micrometer", "micrometer-core"), ("io/micrometer", "micrometer-commons"),
    ("io/micrometer", "micrometer-observation"), ("org/slf4j", "slf4j-api"), ("com/h2database", "h2"),
    ("aopalliance", "aopalliance"), ("com/fasterxml/jackson/core", "jackson-databind"),
    ("com/fasterxml/jackson/core", "jackson-core"), ("com/fasterxml/jackson/core", "jackson-annotations"),
    ("com/fasterxml/jackson/datatype", "jackson-datatype-jsr310"),
]  # fmt: skip
_OPTIONAL = {"aopalliance", "jackson-datatype-jsr310", "spring-retry"}

DRIVE = """package {pkg};

import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import org.springframework.batch.core.Job;
import org.springframework.batch.core.JobExecution;
import org.springframework.batch.core.JobParametersBuilder;
import org.springframework.batch.core.StepExecution;
import org.springframework.batch.core.launch.support.TaskExecutorJobLauncher;
import org.springframework.batch.core.repository.JobRepository;
import org.springframework.batch.core.repository.support.JobRepositoryFactoryBean;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.jdbc.datasource.init.ResourceDatabasePopulator;
import org.springframework.transaction.PlatformTransactionManager;

/** args: datasets dir, skip-unimplemented, then one JobConfig class name per job. Prints JOB / STEP lines. */
public final class SpringDrive {
    /** A service the job config takes: the stub (no-arg) or a det-ported SORT (the resolver, file and clock runtime). */
    static Object make(Class<?> t, DatasetResolver resolver) throws Exception {
        Constructor<?> c = t.getDeclaredConstructors()[0];
        Object[] v = new Object[c.getParameterCount()];
        for (int i = 0; i < v.length; i++) {
            Class<?> p = c.getParameterTypes()[i];
            v[i] = p == DatasetResolver.class ? resolver : p == CobolFiles.class ? new CobolFiles("", "")
                    : p == MainframeClock.class ? new MainframeClock("", "") : p.getDeclaredConstructor().newInstance();
        }
        return c.newInstance(v);
    }

    /**
     * What each alternate-index path the job defined reads, as a file under the path's name (#11323): a path is no data
     * set, so the job leaves none. Read from the catalog the job's own IDCAMS steps left; a path whose index BLDINDEX
     * never built is refused by the runtime and gets no file. An estate with no such step has no IDCAMS runtime.
     */
    static void paths(JclSteps steps, long job, String root) throws Exception {
        java.lang.reflect.Field held;
        Class<?> idcams;
        try {
            held = JclSteps.class.getDeclaredField("catalogs");
            idcams = Class.forName("com.gitgalaxy.cobolrt.job.Idcams");
        } catch (NoSuchFieldException | ClassNotFoundException e) {
            return;
        }
        held.setAccessible(true);
        Object catalog = ((java.util.Map<?, ?>) held.get(steps)).get(job);
        if (catalog == null) {
            return;
        }
        for (java.util.Map.Entry<?, ?> e : ((java.util.Map<?, ?>) catalog).entrySet()) {
            if (!e.getValue().getClass().getSimpleName().equals("PathEntry")) {
                continue;
            }
            java.io.ByteArrayOutputStream all = new java.io.ByteArrayOutputStream();
            try {
                Method read = idcams.getMethod("pathRecords", java.util.Map.class, String.class);
                for (Object rec : (List<?>) read.invoke(null, catalog, e.getKey())) {
                    all.writeBytes((byte[]) rec);
                }
            } catch (java.lang.reflect.InvocationTargetException refused) {
                System.out.println("PATH\\t" + e.getKey() + "\\t" + refused.getCause().getMessage());
                continue;
            }
            java.nio.file.Files.write(Path.of(root, (String) e.getKey()), all.toByteArray(),
                    java.nio.file.StandardOpenOption.CREATE_NEW);
        }
    }

    /**
     * The spool files `gg.spool` names (`SYSOUT.<dd>.<n>`, #12139), copied beside the data sets as the job ends. A
     * later-registered listener's `afterJob` is called first, so this reads them before the job's own deletes them.
     */
    static void keepSpools(Job job, String root) {
        String names = System.getProperty("gg.spool", "");
        if (names.isEmpty()) {
            return;
        }
        ((org.springframework.batch.core.job.AbstractJob) job).registerJobExecutionListener(
                new org.springframework.batch.core.JobExecutionListener() {
            @Override
            public void afterJob(JobExecution ex) {
                for (String name : names.split(",")) {
                    Path file = Path.of(root, "_TEMP", "J" + ex.getId(), name);
                    try {
                        if (java.nio.file.Files.exists(file)) {
                            java.nio.file.Files.copy(file, Path.of(root, name));
                        }
                    } catch (java.io.IOException e) {
                        throw new java.io.UncheckedIOException(e);
                    }
                }
            }
        });
    }

    /** The Job a generated config builds, over this run's repository, runtime and services. */
    static Job build(String config, JobRepository repo, PlatformTransactionManager tx, JclSteps steps,
            DatasetResolver resolver) throws Exception {
        Object cfg = Class.forName(config).getDeclaredConstructor().newInstance();
        Method m = null;
        for (Method c : cfg.getClass().getDeclaredMethods()) {
            if (Job.class.isAssignableFrom(c.getReturnType())) {
                m = c;
            }
        }
        List<Object> args = new ArrayList<>();
        for (Class<?> t : m.getParameterTypes()) {
            if (t == JobRepository.class) {
                args.add(repo);
            } else if (t == PlatformTransactionManager.class) {
                args.add(tx);
            } else if (t == JclSteps.class) {
                args.add(steps);
            } else {
                args.add(make(t, resolver));
            }
        }
        return (Job) m.invoke(cfg, args.toArray());
    }

    static void print(String name, JobExecution ex) {
        System.out.println("JOB\\t" + name + "\\t" + ex.getStatus() + "\\t" + ex.getExitStatus().getExitCode());
        for (Throwable why : ex.getFailureExceptions()) {  // a submitted job that did not start is the job's own failure
            System.err.println("JOB " + name + " failed: " + why);
        }
        List<StepExecution> done = new ArrayList<>(ex.getStepExecutions());
        done.sort(Comparator.comparing(StepExecution::getId));
        for (StepExecution s : done) {
            String why = s.getFailureExceptions().isEmpty() ? "-"
                    : s.getFailureExceptions().get(0).getClass().getSimpleName() + ": "
                            + String.valueOf(s.getFailureExceptions().get(0).getMessage()).replace('\\n', ' ');
            System.out.println("STEP\\t" + s.getStepName() + "\\t" + s.getExitStatus().getExitCode() + "\\t" + why);
        }
    }

    public static void main(String[] a) throws Exception {
        DriverManagerDataSource ds = new DriverManagerDataSource("jdbc:h2:mem:gg;DB_CLOSE_DELAY=-1", "sa", "");
        new ResourceDatabasePopulator(new ClassPathResource("org/springframework/batch/core/schema-h2.sql")).execute(ds);
        PlatformTransactionManager tx = new DataSourceTransactionManager(ds);
        JobRepositoryFactoryBean f = new JobRepositoryFactoryBean();
        f.setDataSource(ds);
        f.setTransactionManager(tx);
        f.afterPropertiesSet();
        JobRepository repo = f.getObject();
        TaskExecutorJobLauncher launcher = new TaskExecutorJobLauncher();
        launcher.setJobRepository(repo);
        launcher.afterPropertiesSet();
        DatasetResolver resolver = new DatasetResolver(a[0]);
        JclSteps steps = new JclSteps(resolver, Boolean.parseBoolean(a[1]));
        String url = System.getProperty("gitgalaxy.db2.url");
        for (java.lang.reflect.Field field : JclSteps.class.getDeclaredFields()) {
            if (url != null && field.getName().equals("database")) {  // #10497: what a DSNTIAUL step connects to
                field.setAccessible(true);
                field.set(steps, new DriverManagerDataSource(url, System.getProperty("gitgalaxy.db2.user"),
                        System.getProperty("gitgalaxy.db2.password")));
            }
        }
        for (java.lang.reflect.Field field : JclSteps.class.getDeclaredFields()) {
            if (field.getName().equals("environment")) {  // an FTP step's configuration: the JVM's properties
                field.setAccessible(true);
                field.set(steps, new org.springframework.core.env.StandardEnvironment());
            }
        }
        // #11323: a job submitted through the internal reader is launched by the generated launcher, never by this driver
        java.util.Map<String, JobExecution> submitted = new java.util.LinkedHashMap<>();
        List<Job> held = new ArrayList<>();
        for (String config : System.getProperty("gg.submitted", "").split(",")) {
            if (!config.isEmpty()) {
                held.add(build(config, repo, tx, steps, resolver));
            }
        }
        for (java.lang.reflect.Field field : JclSteps.class.getDeclaredFields()) {
            if (field.getName().equals("submitter")) {
                org.springframework.beans.factory.support.DefaultListableBeanFactory beans =  // an application's own
                        new org.springframework.beans.factory.support.DefaultListableBeanFactory();
                beans.registerSingleton("jclJobLauncher", new JclJobLauncher(launcher, held) {
                    @Override
                    public JobExecution launch(String name) {
                        JobExecution ex = super.launch(name);
                        submitted.put(name, ex);
                        return ex;
                    }
                });
                field.setAccessible(true);
                field.set(steps, beans.getBeanProvider(JclJobLauncher.class));
            }
        }
        for (int i = 2; i < a.length; i++) {
            Job job = build(a[i], repo, tx, steps, resolver);
            submitted.clear();
            keepSpools(job, a[0]);
            JobExecution ex = launcher.run(job, new JobParametersBuilder().addLong("run.id", 1L).toJobParameters());
            print(job.getName(), ex);
            submitted.forEach(SpringDrive::print);  // #11323: the jobs it handed to the internal reader, as they ran
            paths(steps, ex.getId(), a[0]);
        }
        System.exit(0);
    }
}
"""

STUB = """package com.gitgalaxy.service;

import com.gitgalaxy.batch.Dd;
import java.util.List;

/** The chain's COBOL return code stands in for the ported program (system property gg.rc.<class>). */
public class {cls} {
    public int runBatch(List<Dd> dds, String parm) {
        return Integer.getInteger("gg.rc.{cls}", 0);
    }
}
"""


def _version_key(p: Path) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", p.parent.name))


def classpath() -> list[Path] | None:
    """The jars of `_JARS` (highest version of each) from the local Maven repository; None when one is missing."""
    jars = []
    for group, art in _JARS:
        found = sorted((M2 / group / art).glob(f"*/{art}-*.jar"), key=_version_key)
        found = [j for j in found if not j.name.endswith(("-sources.jar", "-javadoc.jar"))]
        if found:
            jars.append(found[-1])
        elif art not in _OPTIONAL:
            return None
    return jars


def dcb_facts(jcl_members: dict[str, str], datasets: dict[str, dict]) -> list[dict]:
    """A dataset's stated record format as a `job_dds` row of its job (#8886 slice 5), for a dataset a step reads whose
    own DD states none: CardDemo's TRANSACT KSDS is read by CREASTMT's SORT with no DCB, its RECORDSIZE(350 350) is in
    another job's deck (TRANFILE.jcl), and the forge reads a dataset's DCB only inside its own job. The row has an ordinal
    no step has, so it joins no step's DDs: it only answers `_sort_reclen`'s "same dataset elsewhere in the job"."""
    return [
        {"file": f"jcl/{jcl_members[d['job']]}", "ordinal": -1, "dd": "DCB-" + dsn[-8:], "dsn": dsn,
         "lrecl": d["lrecl"], "recfm": d["recfm"]}
        for dsn, d in datasets.items()
    ]  # fmt: skip


def jcl_instream_deck(jcl: str, step: str) -> str:
    """The in-stream SYSIN text (`SYSIN DD *` up to `/*`) of the named step of a JCL member (#8886 slice 10)."""
    lines, in_step, deck = jcl.splitlines(), False, None
    for ln in lines:
        if deck is not None:
            if ln.startswith("/*") or ln.startswith("//"):
                return "\n".join(deck)
            deck.append(ln.rstrip())
        elif ln.startswith("//"):
            if re.match(rf"//{re.escape(step)}\s+EXEC\b", ln):
                in_step = True
            elif in_step and re.match(r"//\w+\s+EXEC\b", ln):
                break
            elif in_step and re.match(r"//SYSIN\s+DD\s+\*", ln):
                deck = []
    if deck is None:
        raise ValueError(f"no in-stream SYSIN for step {step}")
    return "\n".join(deck)


def chain_generations(chain: Path | None, dsn: str) -> list[Path]:
    """The generations of a GDG base the COBOL chain catalogued (`equivalence_job` writes `<dir>/<base>/GnnnnV00`), oldest
    first; empty without a chain directory or when the chain never held the base."""
    return sorted(p for p in (chain / dsn).iterdir() if p.is_file()) if chain and (chain / dsn).is_dir() else []


def chain_fed(outputs: Path | None, d: dict) -> Path | None:
    """The file the chain's step output a dataset is fed from (`chain_feed`: {case, dd}), None when the spec names none or the
    chain did not export it."""
    f = d.get("chain_feed")
    p = outputs / f["case"] / f["dd"] if outputs and f else None
    return p if p is not None and p.is_file() else None


def from_chain(chain: Path | None, dsn: str, d: dict) -> list[Path]:
    """The chain's generations a GDG base is seeded with: none for one the spec starts as the case states it (`catalog`)."""
    return chain_generations(chain, dsn) if d.get("gdg") and d.get("catalog") != "case" else []


def catalog_decks(datasets: dict[str, dict] | None, case: dict) -> dict[str, str]:
    """{member: IDCAMS deck} for each GDG base the spec starts as the job case states it (`"catalog": "case"`, #12139): a
    job that reads (0) and writes (+1) must not be seeded with the generation the chain wrote, and an estate with no
    DEFINE GENERATIONDATAGROUP gives the forge no LIMIT, so the case's `gdgs` entry (the one the chain ran with) is stated
    as the forge reads it. The case's one starting generation must be the spec's seed."""
    out = {}
    for dsn, d in (datasets or {}).items():
        if d.get("catalog") != "case" or _preloaded_cluster(dsn, case):  # a cluster is `cluster_seeds`' to define
            continue
        entry = (case.get("gdgs") or {}).get(dsn) or {}
        start = [Path(g).name for g in entry.get("generations", ())]
        if not isinstance(entry.get("limit"), int) or start != [Path(d.get("seed", "")).name]:
            raise ValueError(f"{dsn}: the case states no LIMIT, or its starting generations are not the spec's seed")
        out[f"CATALOG({dsn})"] = f"  DEFINE GENERATIONDATAGROUP (NAME({dsn}) LIMIT({entry['limit']}))\n"
    return out


def _preloaded_cluster(dsn: str, case: dict) -> tuple[dict, str] | None:
    """(DD spec, starting records file) of the job case's IDCAMS cluster `dsn` that holds records before its step."""
    for st in case.get("steps", ()):
        for dd, d in (st.get("idcams") or {}).get("dds", {}).items():
            if d.get("cluster") == dsn and d.get("preloaded") is True:
                return d, st.get("inputs", {}).get(dd, "")
    return None


def cluster_seeds(datasets: dict[str, dict] | None, case: dict, seeds: dict[str, str] | None = None) -> dict[str, str]:
    """{job: IDCAMS deck} that catalogs each preloaded KSDS the spec starts as the job case states it (`"catalog":
    "case"`, #12139). A job that only ALTERs or PRINTs the cluster has no DEFINE, so the generated job's catalog would
    not hold it: the case's record length and key (the ones the chain ran with) are stated as a DEFINE, and the runtime
    loads the records from the seeded file, which must be the case's own. Added after the `seeds` a job already has."""
    out = dict(seeds or {})
    for dsn, d in (datasets or {}).items():
        if d.get("catalog") != "case" or not (found := _preloaded_cluster(dsn, case)):
            continue
        dd, start = found
        if Path(start).name != Path(d.get("bytes", "")).name or d.get("lrecl") != dd["reclen"]:
            raise ValueError(f"{dsn}: the spec's seed or LRECL is not the case's starting cluster")
        (key,) = dd["keys"]
        out[d["job"]] = out.get(d["job"], "") + (
            f" DEFINE CLUSTER (NAME({dsn}) INDEXED -\n"
            f"        KEYS({key['length']} {key['offset']}) RECORDSIZE({dd['reclen']} {dd['reclen']}))\n"
        )
    return out


def seed_datasets(
    datasets: dict[str, dict], root: Path, chain: Path | None = None, outputs: Path | None = None
) -> None:
    """Write each seeded input dataset as the file the DatasetResolver finds under `root` (DSN = file name): the seed's
    lines as `lrecl`-byte fixed records with no line ending, the form a RECFM=F(B) dataset has.

    #8886 slice 18: a GDG base the chain catalogued (`chain`) is seeded with the chain's own generations, byte for byte
    and under their own numbers, so (0) is the generation the COBOL step read; the fixture seed is the fallback."""
    for dsn, d in datasets.items():
        gens = from_chain(chain, dsn, d)
        fed = chain_fed(outputs, d)
        if fed is not None and not d.get("gdg"):  # #8886 slice 21: the bytes the chain's earlier step left this dataset
            if fed.stat().st_size % d["lrecl"]:
                raise ValueError(f"{fed}: not whole records of {d['lrecl']} bytes")
            shutil.copyfile(fed, root / dsn)
        elif gens:
            (root / dsn).mkdir(parents=True, exist_ok=True)
            for g in gens:
                if g.stat().st_size % d["lrecl"]:
                    raise ValueError(f"{g}: not whole records of {d['lrecl']} bytes")
                shutil.copyfile(g, root / dsn / g.name)
        elif d.get("cards"):  # #11323: a JCL library member, 80-byte card images in the generated job's own code page
            lines = Path(d["cards"]).read_text(encoding="ascii").splitlines()
            if any(len(ln) > 80 for ln in lines):
                raise ValueError(f"{d['cards']}: a card is past column 80")
            (root / dsn).write_bytes("".join(ln.ljust(80) for ln in lines).encode("ascii"))
        elif d.get("empty"):  # #11323: a data set the JCL takes as existing and the chain starts empty
            (root / dsn).write_bytes(b"")
        elif d.get("bytes"):  # #11323: a shipped fixed-block file (EBCDIC), byte for byte
            data = Path(d["bytes"]).read_bytes()
            if d.get(
                "text"
            ):  # one record per line, as a text-mode upload leaves it in this code page (never cut or padded)
                lines = data.decode("ascii").splitlines()
                if any(len(ln) != d["lrecl"] for ln in lines):
                    raise ValueError(f"{d['bytes']}: a line is not {d['lrecl']} characters")
                data = "".join(lines).encode(d["text"])
            if len(data) % d["lrecl"]:
                raise ValueError(f"{d['bytes']}: not whole records of {d['lrecl']} bytes")
            (root / dsn).write_bytes(data)
        elif d.get("seed"):
            lines = (REPO / d["seed"]).read_bytes().split(b"\n")
            recs = [ln for ln in lines if ln]
            if any(len(r) != d["lrecl"] for r in recs):
                raise ValueError(f"{d['seed']}: a record is not {d['lrecl']} bytes")
            data = b"".join(recs)
            if d.get("gdg"):  # a GDG base is a directory of generations: the seed is its current one, G0001V00
                (root / dsn).mkdir(parents=True, exist_ok=True)
                (root / dsn / "G0001V00").write_bytes(data)
            else:
                (root / dsn).write_bytes(data)


def _listing(ds: Path) -> dict[str, dict]:
    """The files under a datasets directory (size and digest); a GDG base is a directory, each generation `DSN(Gnnnn)`."""
    files = {p.name: {"size": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
             for p in sorted(ds.iterdir()) if p.is_file()}  # fmt: skip
    for gdg in sorted(p for p in ds.iterdir() if p.is_dir()):
        for g in sorted(gdg.iterdir()):
            files[f"{gdg.name}({g.name})"] = {
                "size": g.stat().st_size,
                "sha256": hashlib.sha256(g.read_bytes()).hexdigest(),
            }
    return files


def forge_estate(
    ir,
    corpus: Path,
    cbl_dir: str,
    jcl_members: dict[str, str],
    package: str = "com.gitgalaxy",
    datasets=None,
    utility_jobs=(),
    control_members=None,
    catalog_seeds=None,
):
    """The real forge over the estate: skeletons for the corpus's own COBOL programs, the scan's job rows.

    `utility_jobs` (#8886 slice 6) names utility-only jobs (IDCAMS / SORT steps, no program) to generate anyway. The
    forge lists those and generates none, by design (`BatchForge` docstring); here each is planned as an application
    job so its steps RUN under Spring and the forge's own named refusal for each step is read back, not assumed. The
    forge is untouched: only the classification of the named jobs is overridden, and the job keeps `forged_utility`."""
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge as _Forge
    from gitgalaxy.tools.cobol_to_java.java_target import load_target

    files = {f"jcl/{m}" for m in jcl_members.values()}
    steps = [f for f in ir.job_steps() if f["file"] in files]
    dds = [d for d in ir.job_dds() if d["file"] in files]
    sysin = ir.job_sysin()  # the whole estate's, as the controller reads it: other jobs DEFINE a GDG's LIMIT (#4891)
    dds += dcb_facts(jcl_members, datasets or {})
    programs = (corpus / cbl_dir).iterdir() if (corpus / cbl_dir).is_dir() or not utility_jobs else ()
    progs = sorted(p.stem.upper() for p in programs if p.suffix.lower() == ".cbl")
    skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in progs}
    sections = {
        "job_steps": {"facts": steps},
        "job_dds": {"facts": dds},
        "job_sysin": {"facts": sysin},
        "job_submissions": {"facts": [s for s in ir.job_submissions() if s["submitter"] in files]},
    }
    names = set(utility_jobs)

    class BatchForge(_Forge):
        def _plan(self, j, dds):
            job = super()._plan(j, dds)
            job.forged_utility = job.kind == "utility" and job.job in names
            if job.forged_utility:
                job.kind, job.reason = "application", f"utility-only, forged on request ({job.reason})"
            return job

    estate = {"sections": sections, "control_members": control_members or {}, "catalog_seeds": catalog_seeds or {}}
    return BatchForge(skeletons, estate, package, load_target(None))


def _kind(job) -> str:
    return (
        "utility (forged)"
        if getattr(job, "forged_utility", False) or (job.kind == "utility" and job.forged)
        else job.kind
    )


def _service_class(key: str) -> str:
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base

    return java_class_base(key) + "Service"


def compare_final(spec: dict, outputs: Path | None, run: dict) -> list[dict]:
    """The datasets a step leaves that no GDG catalogs (a KSDS after REPRO): per spec `final_outputs` entry
    `{case, dd, job, dataset}`, the bytes the COBOL chain's step wrote to that DD (`outputs/<case>/<DD>`) against the
    file the forged job left under the dataset's name, per mode. Same row shape as `compare_datasets`, so `render` and
    `differs` carry it: no chain output, or no file from the job, is `differs` and says so. `text` (#11323) names the code
    page of a chain file that is text only: the generated job writes its records in the target's own (latin-1), so the
    chain's bytes are compared as that text."""
    rows = []
    for f in spec.get("final_outputs", ()):
        want_file = outputs / f["case"] / f["dd"] if outputs else None
        want = None
        if want_file is not None and want_file.is_file():
            data = want_file.read_bytes()
            if f.get("text"):
                data = data.decode(f["text"]).encode("latin-1")
            want = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        row: dict = {"case": f["case"], "job": f["job"], "dataset": f["dataset"], "chain": want, "modes": {}}
        for mode in ("strict", "skip"):
            got = run.get("datasets_by_job", {}).get(mode, {}).get(f["job"], {}).get(f["dataset"])
            if want is None:
                issue = f"the chain exported no {f['case']}/{f['dd']}"
            elif got is None:
                issue = f"{f['job']} left no {f['dataset']}"
            elif (got["size"], got["sha256"]) != (want["size"], want["sha256"]):
                issue = f"{got['size']} bytes {got['sha256'][:12]}, chain {want['size']} bytes {want['sha256'][:12]}"
            else:
                issue = None
            row["modes"][mode] = {"status": "differs" if issue else "equal", "got": got, "issue": issue}
        rows.append(row)
    return rows


def compare_program_outputs(spec: dict, report: dict, outputs: Path | None, run: dict) -> list[dict]:
    """#8886 slice 25: the datasets a program step leaves that no GDG catalogs (POSTTRAN's ACCTFILE / TCATBALF / DALYREJS,
    INTCALC's ACCTFILE): per spec `program_outputs` entry `{case, dd, job, dataset}`, the bytes the COBOL chain's step wrote
    (`outputs/<case>/<DD>`) against (a) the bytes the proven port left in that DD when the chain's Java side ran the step as
    the generated job (`java_out` in the chain report, `ported`: re-compared here with the chain's file, not read off the
    report's own `equal`) and (b) the file the javac Spring run left under the dataset's name, per mode. That run has no port
    linked (no JPA stack), so its program steps write nothing and (b) differs, named, never rounded."""
    steps = {s["case"]: s for s in report.get("steps", ())}
    rows = []
    for f in spec.get("program_outputs", ()):
        want_file = outputs / f["case"] / f["dd"] if outputs else None
        want = None
        if want_file is not None and want_file.is_file():
            data = want_file.read_bytes()
            want = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        row: dict = {"case": f["case"], "job": f["job"], "dataset": f["dataset"], "chain": want, "modes": {}}
        java = ((steps.get(f["case"]) or {}).get("java_out") or {}).get(f["dd"])
        if java is not None and want is not None:
            same = (java["size"], java["sha256"]) == (want["size"], want["sha256"])
            row["ported"] = {"status": "equal" if same else "differs", "got": {k: java[k] for k in ("size", "sha256")}}
            if not same and java.get("filler_differs"):
                # every field equal, only FILLER bytes apart (diff_records counts a FILLER apart: IBM's INITIALIZE leaves one
                # untouched, so the bytes are the runtime's leftover): stated by name with its count, never "equal"
                row["ported"] = {
                    **row["ported"],
                    "status": "equal-outside-filler",
                    "filler_records": java["filler_differs"],
                }
        else:
            why = "the chain exported no bytes" if want is None else "the chain's Java run left no bytes"
            row["ported"] = {"status": "differs", "got": None, "issue": f"{f['case']}/{f['dd']}: {why}"}
        for mode in ("strict", "skip"):
            files = run.get("datasets_by_job", {}).get(mode, {}).get(f["job"], {})
            got = files.get(f["dataset"])
            if want is None:
                issue = f"the chain exported no {f['case']}/{f['dd']}"
            elif got is None:
                issue = f"{f['job']} left no {f['dataset']} (the stubbed program step wrote nothing)"
            elif (got["size"], got["sha256"]) != (want["size"], want["sha256"]):
                issue = f"{got['size']} bytes {got['sha256'][:12]}, chain {want['size']} bytes {want['sha256'][:12]}"
            else:
                issue = None
            row["modes"][mode] = {"status": "differs" if issue else "equal", "got": got, "issue": issue}
        rows.append(row)
    return rows


def run_forged(
    forge,
    rc_by_step: dict[tuple[str, str], int | None],
    datasets: Path,
    work: Path,
    seeds: dict | None = None,
    chain: Path | None = None,
    outputs: Path | None = None,
    jvm: tuple[str, ...] = (),
    extra_jars: tuple[Path, ...] = (),
    submitted: tuple[str, ...] = (),
    modes: tuple[str, ...] = ("strict", "skip"),
) -> dict | None:
    """Compile the forge's generated sources and run every generated job, strict and skip-unimplemented.

    `rc_by_step[(job, jcl step)]` is the chain's return code for a program step (the stub service returns it).
    Returns {mode: {job: {"status", "exit", "steps": {name: (exit code, failure)}}}, "datasets": {mode: {file: {size,
    sha256}}}} or None without Spring jars. `seeds` are the input datasets written before each run (`seed_datasets`, from `chain`'s generations where it has them). `jvm` are more JVM flags for the run (`gitgalaxy.db2.url` / `user` /
    `password` give `JclSteps` its DataSource) and `extra_jars` more classpath (a JDBC driver). A job in `submitted` is
    never launched by the driver: it has a result only when another job submitted it (#11323). `modes` is
    ("strict",) for a job whose second run would change what its first left in a database (#11322)."""
    jars = classpath()
    if jars is None or not shutil.which("javac") or not shutil.which("java"):
        return None
    sources = forge.sources()
    src = sources[("base_pkg", "batch")]
    srcdir = work / "src"
    for (
        _,
        where,
    ), group in sources.items():  # the batch classes, and the IDCAMS twin (cobolrt/job) when a step runs it
        for name, text in group.items():
            if name == "BatchJobController":  # the REST endpoint: needs spring-web, not part of a job's run
                continue
            d = srcdir / "com/gitgalaxy" / where
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{name}.java").write_text(text, "utf-8")
    sd = srcdir / "com/gitgalaxy/service"
    sd.mkdir(parents=True, exist_ok=True)
    if any(n.startswith("Dfsort") for n in sources.get(("base_pkg", "service"), {})):
        # a det-ported SORT imports CobolRecords, which the whole-estate forge (SkeletonForges) emits beside the entities
        from gitgalaxy.tools.cobol_to_java.cobol_to_java_repository_forge import RepositoryForge

        rec = RepositoryForge({}, {}, forge.package, forge.target).records_source(needed=True)
        (srcdir / "com/gitgalaxy/entity/vsam").mkdir(parents=True, exist_ok=True)
        (srcdir / "com/gitgalaxy/entity/vsam/CobolRecords.java").write_text(rec or "", "utf-8")
    rcs: dict[str, int] = {}
    for job in forge.applications:
        for st in job.steps:
            if st.key is None:
                continue
            cls = _service_class(st.key)
            want = rc_by_step.get((job.job, st.jcl)) or 0
            if rcs.setdefault(cls, want) != want:
                raise RuntimeError(f"{cls}: two steps ask for different return codes ({rcs[cls]}, {want})")
            (sd / f"{cls}.java").write_text(STUB.replace("{cls}", cls), "utf-8")
    (srcdir / "com/gitgalaxy/batch/SpringDrive.java").write_text(DRIVE.replace("{pkg}", PKG), "utf-8")
    cp = ":".join(map(str, [*jars, *extra_jars]))
    classes = work / "classes"
    classes.mkdir()
    files = [str(p) for p in srcdir.rglob("*.java")]
    r = subprocess.run(["javac", "-encoding", "UTF-8", "-cp", cp, "-d", str(classes), *files],
                       capture_output=True, text=True, encoding="utf-8")  # fmt: skip
    if r.returncode:
        raise RuntimeError(r.stderr[-4000:])
    held = {j.cls for j in forge.applications if j.job in submitted}
    configs = [f"{PKG}.{n}" for n in src if n.endswith("JobConfig") and n not in held]
    if held:
        jvm = (*jvm, f"-Dgg.submitted={','.join(f'{PKG}.{n}' for n in sorted(held))}")
    out: dict[str, dict] = {}
    for mode, skip in ((m, {"strict": "false", "skip": "true"}[m]) for m in modes):
        jobs: dict[str, dict] = {}
        by_job: dict[str, dict] = {}
        seeded_by_job: dict[str, dict] = {}
        for (
            config
        ) in configs:  # one JVM and a freshly seeded directory per job: each job is its own case (#8886 slice 8)
            ds = datasets / mode / config.rsplit(".", 1)[-1]
            ds.mkdir(parents=True)
            seed_datasets(seeds or {}, ds, chain, outputs)
            seeded = _listing(ds)
            cmd = ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", *(f"-Dgg.rc.{c}={v}" for c, v in rcs.items()),
                   *jvm, "-cp", f"{classes}:{cp}", f"{PKG}.SpringDrive", str(ds), skip, config]  # fmt: skip
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=300)
            if r.returncode:
                raise RuntimeError(r.stderr[-4000:])
            cur = None
            ran: list[str] = []
            for ln in r.stdout.splitlines():
                f = ln.split("\t")
                if f[0] == "JOB":
                    cur = jobs[f[1]] = {"status": f[2], "exit": f[3], "steps": {}}
                    ran.append(f[1])
                elif f[0] == "STEP" and cur is not None:
                    cur["steps"][f[1]] = (f[2], None if f[3] == "-" else f[3])
            after = _listing(ds)
            for name in ran:
                by_job[name], seeded_by_job[name] = after, seeded
        out[mode] = jobs
        # what the jobs left in their datasets directories (size and digest): `datasets_by_job` per job; `datasets` the
        # union, a job's output (a file it created or changed against its own seeds) overriding a seeded copy
        union: dict[str, dict] = {}
        for listing in by_job.values():
            for k, v in listing.items():
                union.setdefault(k, v)
        for name, listing in by_job.items():
            union.update({k: v for k, v in listing.items() if seeded_by_job[name].get(k) != v})
        out.setdefault("datasets", {})[mode] = union
        out.setdefault("datasets_by_job", {})[mode] = by_job
    return out


def _not_run(forge, job, jcl_step: str) -> str | None:
    """Why the forge runs no code for this step (its own `steps.utility` TODO), None when it runs one."""
    for st in job.steps:
        if st.jcl == jcl_step:
            todo = forge._step_todo(st)
            return todo.split(": ", 1)[-1] if todo else None
    return None


def step_rcs(spec: dict, report: dict) -> dict[tuple[str, str], int]:
    """(case step, JCL step) -> the code of each JCL step of an `ieb` case step (#12139): the model's list, one per
    `jcl_steps` entry. `chain_rcs` holds no single answer for such a step, and unchecked codes would prove nothing."""
    codes = {
        s["case"]: s["return_code"]["assumed"]
        for s in report.get("steps") or []
        if isinstance(s.get("return_code"), dict) and isinstance(s["return_code"].get("assumed"), list)
    }
    return {
        (m["case"], j): rc
        for m in spec["steps"]
        if m["case"] in codes
        for j, rc in zip(m["jcl_steps"], codes[m["case"]], strict=True)
    }


def compare_run(
    forge, spec: dict, rcs: dict, ran: set[str], run: dict, per_step: dict[tuple[str, str], int] | None = None
) -> list[dict]:
    """Per case step, what each Spring run did against what the chain did. `rcs` is `chain_rcs(report)`, `ran` the
    case steps IBM reached, `per_step` is `step_rcs(spec, report)`."""
    kinds = {j.job: j for j in forge.jobs}
    rows = []
    for m in spec["steps"]:
        cname = m["case"]
        job = kinds[m["job"]]
        wants = {
            j: f"RC={rc}"
            for j in m["jcl_steps"]
            if cname in ran and (rc := (per_step or {}).get((cname, j), rcs.get(cname))) is not None
        }
        row = {"case": cname, "job": m["job"], "jcl_steps": m["jcl_steps"], "kind": _kind(job), "modes": {}}
        for mode in ("strict", "skip"):
            issues: list[str] = []
            if not job.forged:
                issues.append(f"no forged job: {m['job']} is a {job.kind} job ({job.reason}), listed not generated")
                row["modes"][mode] = {"status": "no forged job", "issues": issues, "got": {}}
                continue
            jr = run[mode].get(m["job"], {"status": "never submitted", "steps": {}})  # #11323
            got = {}
            for j in m["jcl_steps"]:
                code, why = jr["steps"].get(j, (None, None))
                got[j] = code or "not started"
                if code is None:
                    issues.append(f"{j}: not started (job {jr['status']} before it)")
                elif code == "FAILED":
                    issues.append(f"{j}: failed: {why}")
                elif cname not in ran:
                    if code != "BYPASSED":
                        issues.append(f"{j}: forged job ran it ({code}), the chain never reached it")
                elif mode == "skip" and (why := _not_run(forge, job, j)):
                    # skip-unimplemented returns 0 for a step the forge cannot run: never an RC the chain's answer matches
                    issues.append(f"{j}: not run, skip-unimplemented returned {code}: {why}")
                elif (want := wants.get(j)) is not None and code != want:
                    issues.append(f"{j}: forged {code}, chain {want}")
            row["modes"][mode] = {
                "status": "differs" if issues else "equal", "issues": issues, "got": got, "job": jr["status"],
            }  # fmt: skip
        rows.append(row)
    return rows


def seeded_names(datasets: dict[str, dict] | None, chain: Path | None = None) -> set[str]:
    """The file names `seed_datasets` writes (a GDG base's seed is its generation G0001V00, or the chain's generations),
    as `_listing` names them."""
    names: set[str] = set()
    for dsn, d in (datasets or {}).items():
        gens = from_chain(chain, dsn, d)
        if gens:
            names |= {f"{dsn}({g.name})" for g in gens}
        elif d.get("bytes") or d.get("empty") or d.get("cards"):
            names.add(dsn)
        elif d.get("seed"):
            names.add(f"{dsn}(G0001V00)" if d.get("gdg") else dsn)
    return names


def compare_datasets(spec: dict, report: dict, run: dict, chain: Path | None = None) -> list[dict]:
    """Every dataset the chain's steps catalogued (`gdg_created` in the chain report: base -> size and digest of the
    generation a step wrote) against what the forged job left under Spring, per mode: the newest generation of that base
    the job wrote, beyond the seeded one. `equal` needs the same size and digest. A step that ran stubbed or on a seed
    that is not the chain's own input differs, and says so: the row names both digests, never rounds them."""
    case_job = {m["case"]: m["job"] for m in spec["steps"]}
    seeded = seeded_names(spec.get("datasets"), chain)
    rows = []
    for st in report["steps"]:
        for base, want in (st.get("gdg_created") or {}).items():
            job = case_job.get(st["case"])
            row: dict = {"case": st["case"], "job": job, "dataset": base, "chain": want, "modes": {}}
            if ported := (st.get("java_gdg") or {}).get(base):
                # #8886 slice 22: the generation the PROVEN PORT wrote as the step's service in the generated job (the
                # chain's own Java run, `equivalence_job.java_generations`), beside the stubbed Spring rows below
                row["ported"] = {
                    "status": "equal" if ported["equal"] else "differs",
                    "got": {k: ported[k] for k in ("size", "sha256")},
                }
            for mode in ("strict", "skip"):
                files = run.get("datasets_by_job", {}).get(mode, {}).get(job, {})
                new = sorted(k for k in files if k.startswith(f"{base}(") and k not in seeded)
                if not new:
                    issue = f"{job} wrote no new generation of {base}"
                    row["modes"][mode] = {"status": "differs", "got": None, "issue": issue}
                    continue
                got = files[new[-1]]
                same = (got["size"], got["sha256"]) == (want["size"], want["sha256"])
                row["modes"][mode] = {
                    "status": "equal" if same else "differs", "got": got, "generation": new[-1],
                    "issue": None if same else (
                        f"{new[-1]}: {got['size']} bytes {got['sha256'][:12]}, chain {want['size']} bytes {want['sha256'][:12]}"
                    ),
                }  # fmt: skip
            rows.append(row)
    return rows


def scan_and_run(
    spec: dict,
    case: dict,
    report: dict,
    corpus: Path,
    chain_rcs,
    chain: Path | None = None,
    outputs: Path | None = None,
) -> dict | None:
    """The whole slice-2 run for one job case; None when Spring or a JDK is missing. `chain` is the directory the COBOL
    chain exported its generations to (`report["generations_dir"]`): the Spring jobs read those bytes."""
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db

    work = Path(tempfile.mkdtemp(prefix="forged-spring-"))
    try:
        estate = work / "estate"
        for sub, d in (("jcl", spec["jcl_dir"]), ("proc", spec.get("proc_dir"))):
            if d:
                shutil.copytree(corpus / d, estate / sub)
        for member in spec["jobs"].values() if spec.get("tokens") else ():  # the install's own values (#11323)
            text = (estate / "jcl" / member).read_text(encoding="latin-1")
            for token, value in spec["tokens"].items():
                text = text.replace(token, value)
            (estate / "jcl" / member).write_text(text, encoding="latin-1")
        ir = load_galaxy_ir(scan_to_db(estate, work / "scan"))
        ir.source_root = estate  # #12139: an INCLUDE group's member text is read from the tree
        forge = forge_estate(
            ir,
            corpus,
            spec.get("cbl_dir", "app/cbl"),
            spec["jobs"],
            datasets=spec.get("datasets"),
            utility_jobs=spec.get("forge_utility_jobs", ()),
            # #8886 slice 9: the estate's own control-statement library (a SYSIN `LIB(MEMBER)`), read from the corpus
            control_members={m: (corpus / p).read_text("utf-8") for m, p in spec.get("control_members", {}).items()}
            | catalog_decks(spec.get("datasets"), case),
            # #8886 slice 10: a job's catalog starts with what another job's IDCAMS step DEFINEd (TRANIDX's KSDS)
            # #12139: and with the preloaded KSDS the job case states
            catalog_seeds=cluster_seeds(
                spec.get("datasets"),
                case,
                {
                    job: jcl_instream_deck((corpus / spec["jcl_dir"] / c["jcl"]).read_text("utf-8"), c["step"])
                    for job, c in spec.get("catalog_seeds", {}).items()
                },
            ),
        )
        rcs = chain_rcs(report)
        ran = {s["case"] for s in case["steps"]} - set((report.get("ibm_stop") or {}).get("not_reached") or [])
        # a program step's stub returns the RC of the case step that covers it
        rc_by_step = {(m["job"], j): rcs.get(m["case"]) for m in spec["steps"] for j in m["jcl_steps"]}
        # #12139: a compared output that is a SYSOUT DD's spool file (`SYSOUT.<dd>.<n>`), kept as the job ends
        spools = [f["dataset"] for f in spec.get("final_outputs", ()) if f["dataset"].startswith("SYSOUT.")]
        run = run_forged(forge, rc_by_step, work / "datasets", work / "build", spec.get("datasets"), chain, outputs,
                         jvm=(f"-Dgg.spool={','.join(spools)}",) if spools else (),
                         submitted=tuple(spec.get("submitted", ())))  # fmt: skip
        if run is None:
            return None
        rows = compare_run(forge, spec, rcs, ran, run, step_rcs(spec, report))
        return {
            "rows": rows,
            "datasets": compare_datasets(spec, report, run, chain)
            + compare_final(spec, outputs, run)
            + compare_program_outputs(spec, report, outputs, run),
            "jobs": {
                j.job: {"kind": _kind(j), "reason": j.reason, "steps": [st.jcl for st in j.steps]} for j in forge.jobs
            },
            "raw": run,
            "idcams_lowered": sorted(  # the steps the forge runs through the IDCAMS model, not a copy or `utility`
                f"{j.job}.{st.jcl}" for j in forge.applications for st in j.steps if st.idcams_deck
            ),
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


def render(res: dict, case_name: str) -> list[str]:
    out = []
    for r in res["rows"]:
        for mode in ("strict", "skip"):
            md = r["modes"][mode]
            out.append(
                f"{case_name} executed step {r['case']} [{r['job']}.{'+'.join(r['jcl_steps'])}] {mode}: {md['status']}"
            )
            out += [f"    differs: {i}" for i in md["issues"]]
    for d in res.get("datasets", ()):
        for mode in ("strict", "skip"):
            md = d["modes"][mode]
            out.append(f"{case_name} dataset {d['dataset']} [{d['job']}, step {d['case']}] {mode}: {md['status']}")
            if md["issue"]:
                out.append(f"    differs: {md['issue']}")
        if p := d.get("ported"):
            out.append(
                f"{case_name} dataset {d['dataset']} [{d['job']}, step {d['case']}] ported (linked port): {p['status']}"
            )
            if p.get("issue"):
                out.append(f"    differs: {p['issue']}")
            if p.get("filler_records"):
                out.append(f"    every field equal; FILLER bytes differ in {p['filler_records']} records (not a field)")
    for mode in ("strict", "skip"):
        n = sum(r["modes"][mode]["status"] == "equal" for r in res["rows"])
        out.append(
            f"{case_name}: executed Spring jobs equal to the chain over {n} of {len(res['rows'])} steps ({mode})"
        )
    return out


def differs(res: dict) -> list[str]:
    """Every row and dataset of a run that is not equal to the chain, in either mode: the lines a run must not round away."""
    out = [
        f"step {r['case']} [{r['job']}] {m}"
        for r in res["rows"]
        for m in ("strict", "skip")
        if r["modes"][m]["status"] != "equal"
    ]
    out += [
        f"dataset {d['dataset']} [{d['job']}] {m}"
        for d in res.get("datasets", ())
        for m in ("strict", "skip")
        if d["modes"][m]["status"] != "equal"
    ]  # fmt: skip
    out += [
        f"dataset {d['dataset']} [{d['job']}] ported"
        for d in res.get("datasets", ())
        if d.get("ported", {}).get("status", "equal") != "equal"
    ]  # a linked port's bytes that are not the chain's are never rounded away (#8886 slice 25)
    return out


def run_chain(case_name: str, keep: Path) -> Path:
    """Run the COBOL chain of a job case (`equivalence.py run CASE --keep DIR`) and return its report.json. A chain that is
    not proven still writes its report (the Spring run is compared with what the chain did, step by step), so only a missing
    report is an error."""
    subprocess.run(
        [sys.executable, str(Path(__file__).with_name("equivalence.py")), "run", case_name, "--keep", str(keep)],
        check=False,
    )
    report = keep / "report.json"
    if not report.is_file():
        raise SystemExit(f"{case_name}: the chain wrote no report.json under {keep}")
    return report


def main(argv: list[str] | None = None) -> int:
    """One command: the generated Spring Batch jobs of a job case, executed, set against the COBOL chain's report.
    Exit 1 when any step or dataset differs in either mode (the stubbed program rows included: never rounded)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spec", required=True, type=Path, help="tests/equivalence/jobs/<case>.forged.json")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--report", type=Path, help="the report.json of an `equivalence.py run <case>`")
    src.add_argument("--run-chain", type=Path, metavar="DIR", help="run the COBOL chain first, keeping it in DIR")
    ap.add_argument(
        "--corpus", type=Path, help="the corpus root (default: the spec's corpus under GITGALAXY_MAINFRAME_CORPORA)"
    )
    ap.add_argument("--json", type=Path, help="write the rows and datasets here")
    a = ap.parse_args(argv)
    repo = Path(__file__).resolve().parents[2]
    spec = json.loads(a.spec.read_text(encoding="utf-8"))
    case = json.loads((repo / "tests/equivalence/jobs" / f"{spec['case']}.json").read_text(encoding="utf-8"))
    report_path = a.report or run_chain(spec["case"], a.run_chain)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import equivalence_forged_job as efj
    import mainframe_corpus

    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", repo / ".mainframe_corpora"))
    corpus = a.corpus or mainframe_corpus.corpus_root(spec["corpus"], corpora)

    res = scan_and_run(
        spec,
        case,
        report,
        corpus,
        efj.chain_rcs,
        Path(report["generations_dir"]) if report.get("generations_dir") else None,
        Path(report["outputs_dir"]) if report.get("outputs_dir") else None,
    )
    if res is None:
        print("no Spring Batch jars or JDK: nothing was run", file=sys.stderr)
        return 2
    print("\n".join(render(res, spec["case"])))
    bad = differs(res)
    print(
        f"{spec['case']}: {len(bad)} step/dataset results differ from the chain"
        + (f": {'; '.join(bad)}" if bad else "")
    )
    if a.json:
        a.json.write_text(
            json.dumps({k: res[k] for k in ("rows", "datasets", "jobs")}, indent=2, default=str), encoding="utf-8"
        )
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
