"""
The Java side of the equivalence harness (#3624; see equivalence.py).

The case's corpus goes through the refractor and cobol-to-java (target config `h2`,
java_target_matrix's own helpers), the case's hand-ported sources (`port/`, laid out
under com/gitgalaxy/modernized) replace the generated ones, and a generated JUnit test
-- EquivalenceRunTest -- runs the step in a Spring context on H2:

  1. each input dataset with an `entity` is loaded record by record through that
     entity's generated codec (fromRecord) into its repository;
  2. the program's service runs `runBatch(dds, parm)`, the DDs mapped by the generated
     DatasetResolver to files under the work directory, the clock pinned by
     `gitgalaxy.clock`;
  3. each compared output is dumped: a VSAM store from its repository in key order
     through toRecord, a sequential dataset as the file the step wrote.

Maven runs offline when the local repository already holds the build's artifacts
(the compile matrix fills it), else online.
"""

from __future__ import annotations

import hashlib
import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import equivalence_common as common
import equivalence_ims
import java_target_matrix as jtm
from maven_exe import (
    JVM_SHORT_RUN_FLAGS,
    JVM_UTF8_FLAGS,
    decode_output,
    maven_utf8_env,
    mvn_executable,
    run_maven_retrying_resolution,
)

CASES = Path(__file__).resolve().parents[1] / "equivalence"  # == equivalence.CASES
PKG = "com.gitgalaxy.modernized"
PKG_DIR = PKG.replace(".", "/")
# The Spring properties every generated equivalence test starts its context with (batch, CICS, CALL). #8599: a context
# costs ~1 s and a mutant proof starts one per run (the test is @DirtiesContext); JPA repositories built on first use
# and no web layer (the test calls the service, never a controller; no generated class names a servlet type) take a
# warm start from 1.05 s to 0.40 s. A context these break fails its baseline proof, not a mutant.
SPRING_TEST_PROPERTIES = ('"spring.jpa.show-sql=false", "spring.data.jpa.repositories.bootstrap-mode=lazy", '
                          '"spring.main.web-application-type=none"')  # fmt: skip


# #3821: the JVM environments an equivalence claim can be made under -- a BCP-47 default locale and a
# default time zone, applied by the generated test before Spring starts. The mainframe's own zone is the
# case's `zone` (gitgalaxy.zone, #3824), never these: a port that reads the JVM's locale or zone shows
# up as a difference between environments. `default` pins what the harness used to inherit from the host.
ENVIRONMENTS: dict[str, dict[str, str]] = {
    "default": {"locale": "en-US", "tz": "UTC"},
    "turkish": {"locale": "tr-TR", "tz": "Europe/Istanbul"},  # dotless i: toUpperCase("i") is "İ"
    "arabic": {"locale": "ar-EG", "tz": "Africa/Cairo"},  # Arabic-Indic digits in String.format
    "thai": {"locale": "th-TH-u-nu-thai", "tz": "Asia/Bangkok"},  # Thai digits, Buddhist-era calendar
    "german": {"locale": "de-DE", "tz": "Europe/Berlin"},  # decimal comma in NumberFormat, DST
    "hindi": {"locale": "hi-IN", "tz": "Asia/Kolkata"},  # a +05:30 offset
}


def environment(name: str) -> dict[str, str]:
    """#3821: a named environment, or `LOCALE[/TZ]` (e.g. `sv-SE/Europe/Stockholm`) as written."""
    if name in ENVIRONMENTS:
        return {"name": name, **ENVIRONMENTS[name]}
    locale, _, tz = name.partition("/")
    return {"name": name, "locale": locale, "tz": tz or "UTC"}


def data_charset_arg(case: dict[str, Any]) -> str:
    """#4060: the port reads and writes record bytes in CobolRecords.charset(); the harness sets it to the case's
    data encoding -- the bytes the COBOL side wrote -- so a port that hard-codes another charset fails."""
    from gitgalaxy.core.ebcdic_codecs import java_charset_name

    return f"-Dgitgalaxy.data.charset={java_charset_name(common.data_encoding(case))}"


def jvm_args(env: dict[str, str]) -> str:
    """The system properties that put the generated test in `env` (see EquivalenceRunTest's static block)."""
    args = f"-Dequivalence.locale={env['locale']} -Dequivalence.tz={env['tz']}"
    return args + (f" -Dfile.encoding={env['encoding']}" if env.get("encoding") else "")


def _service_class(program: str) -> str:
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_names import java_class_base

    return java_class_base(program) + "Service"


def _clock(case: dict[str, Any]) -> str:
    """The case's COB_CURRENT_DATE (`YYYY/MM/DD hh:mm:ss.cc`) as an ISO local date-time."""
    date, _, time = case["clock"].partition(" ")
    return f"{date.replace('/', '-')}T{time}"


def run_parm(parm: str) -> str:
    """#5561: a run's own PARM, as it travels in a JVM argline: no whitespace or quote to split or end it."""
    if not re.fullmatch(r"[^\s'\"\\]+", parm):
        raise ValueError(f"a run's PARM {parm!r} has whitespace or a quote: it cannot travel in the JVM argline")
    return parm


def entry_names(case: dict[str, Any]) -> list[str]:
    """#4048 follow-up: the case's `entries` -- each a no-argument method of the service (a controller's entry,
    executeX) that runs the whole step. Each is an entry run: the step once more through that method instead of
    runBatch, compared with the same COBOL run, every output and the RETURN-CODE: the one the method returns (#4342:
    the generated executeX returns runBatch's), or 0 when it returns normally and is void. The method passes no PARM,
    so a case with one cannot have entries."""
    names = [e["method"] for e in case.get("entries", [])]
    if names and case.get("parm") is not None:
        raise SystemExit(
            f"{case['name']}: an entry method passes no PARM, so it is not the step the COBOL ran "
            f"(PARM={case['parm']!r}): drop `entries`"
        )
    bad = [n for n in names if not re.fullmatch(r"[a-z][A-Za-z0-9_]*", n)]
    if bad:
        raise SystemExit(f"{case['name']}: entries {bad} are not Java method names")
    return names


def _entry_returns(case: dict[str, Any], svc: str) -> dict[str, str]:
    """#4342: each entry method's declared return type (int: its RETURN-CODE), read from the case's port."""
    src = CASES / case.get("port_from", case["name"]) / "port" / "service" / f"{svc}.java"
    text = src.read_text(encoding="utf-8") if src.is_file() else ""
    return {m.group(2): m.group(1) for m in re.finditer(r"public\s+(int|void)\s+([a-z]\w*)\s*\(\s*\)", text)}


# #8886: a case's `forged_job` ({"job", "step", "config", "dds"}) runs the step as the forge's generated Spring Batch
# job: the JCL job launched by name (JclJobLauncher), the step's DDs resolved to datasets by DSN as the generated job
# names them. The step's RC is the one its tasklet records (`RC=n`); an abend the port raised is rethrown as itself.
# `present` (optional) lists the data sets the job takes as existing: each is staged with bytes no step writes, so a delete
# step that did nothing cannot pass for one that worked.
# A Db2 step (#11323): Spring Batch launches no job inside a transaction, so the step's unit of work (`db2Step`) opens where
# the job's own tasklet calls the program: the program's service is proxied, and `runBatch` runs in the unit of work.
def forged_unit_of_work(svc: str) -> str:
    return f"""
    static java.util.function.Consumer<Runnable> unitOfWork;

    @org.springframework.boot.test.context.TestConfiguration
    static class StepUnitOfWork {{
        @org.springframework.context.annotation.Bean
        static org.springframework.beans.factory.config.BeanPostProcessor stepUnitOfWork() {{
            return new org.springframework.beans.factory.config.BeanPostProcessor() {{
                @Override
                public Object postProcessAfterInitialization(Object bean, String name) {{
                    if (!(bean instanceof {PKG}.service.{svc})) {{
                        return bean;
                    }}
                    var proxy = new org.springframework.aop.framework.ProxyFactory(bean);
                    proxy.setProxyTargetClass(true);
                    proxy.addAdvice((org.aopalliance.intercept.MethodInterceptor) call -> {{
                        if (!call.getMethod().getName().equals("runBatch")) {{
                            return call.proceed();
                        }}
                        Object[] rc = new Object[1];
                        unitOfWork.accept(() -> {{
                            try {{
                                rc[0] = call.proceed();
                            }} catch (RuntimeException | Error e) {{
                                throw e;
                            }} catch (Throwable e) {{
                                throw new IllegalStateException(e);
                            }}
                        }});
                        return rc[0];
                    }});
                    return proxy.getProxy();
                }}
            }};
        }}
    }}
"""


# #11323: `whole_job` ({"starts": {DSN: {"step", "dd"}}, "writes": {JCL step: {"step", "dd", "dsn"}}}) holds the generated
# job's EARLIER steps too. The launch always runs them all; without it only the program step's outputs are compared. `starts`
# are the data sets the job finds, each the bytes an earlier step of the chain left; `writes` names, per earlier JCL step, the
# chain step and DD that is its reference and the data set the job wrote. equivalence_job resolves both (`stage`) and compares.
# `defines` (the same shape) are the IDCAMS steps that DELETE and DEFINE a cluster, so write no record: the job starts with an
# old cluster of that name holding a record (`catalog_seed`, `stage`), and what the job's catalog and file hold is compared.
def job_step_key(jcl_step: str) -> str:
    return f"JOB {jcl_step}"


JOB_STEP_CODES = "JOB STEPS"  # each step of the launch and its exit code, one "<name> RC=n" a line


_TEMPORARY = re.compile(r"&&[A-Z0-9@#$]{1,8}")  # a `&&name` data set the job deletes when it ends (#12139)


def _temporaries(whole: dict[str, Any]) -> dict[str, str]:
    """{JCL step: `&&name`} of the steps whose compared output is a temporary."""
    return {s: w["dsn"] for s, w in whole["writes"].items() if _TEMPORARY.fullmatch(str(w["dsn"]))}


SPOOL = "*"  # #12139: a `writes` dsn: the output is a SYSOUT DD, read from the job's spool, not from a data set


def _spools(whole: dict[str, Any]) -> dict[str, str]:
    """{JCL step: DD name} of the other steps whose compared output is a SYSOUT DD."""
    return {s: w["dd"] for s, w in whole["writes"].items() if w["dsn"] == SPOOL}


def whole_job_java(fj: dict[str, Any]) -> tuple[str, str]:
    """(before the launch, after it): stage the `starts`, then keep what each other step wrote and every exit code."""
    whole = fj.get("whole_job")
    if not whole:
        return "", ""
    defines = whole.get("defines", {})
    named = {**whole["writes"], **defines}
    temporaries, spools = _temporaries(whole), _spools(whole)
    aside = {*temporaries, *spools}
    names = [*whole["starts"], *named, *(w["dsn"] for s, w in named.items() if s not in aside), *spools.values()]
    if bad := [n for n in names if not re.fullmatch(r"[A-Z0-9@#$.-]{1,44}", str(n))]:
        raise SystemExit(f"forged_job whole_job: {bad} are not JCL step or data set names")
    stage = "".join(f'        Files.copy(Path.of("{Path(p).as_posix()}"), datasets.resolve("{dsn}"), '
                    "java.nio.file.StandardCopyOption.REPLACE_EXISTING);\n"
                    for dsn, p in fj.get("stage", {}).items())  # fmt: skip
    stage += "".join(
        f'        keepTemporary("{fj["job"]}", "{s}", "{d}", "{job_step_key(s)}");\n' for s, d in temporaries.items()
    )
    stage += "".join(
        f'        keepSpool("{fj["job"]}", "{d}", out.resolve("{job_step_key(s)}"));\n' for s, d in spools.items()
    )
    keep = "".join(f'        keepWritten("{w["dsn"]}", "{job_step_key(s)}");\n'
                   for s, w in whole["writes"].items() if s not in aside)  # fmt: skip
    keep += "".join(
        f'        keepDefined(ex.getId(), "{w["dsn"]}", "{job_step_key(s)}");\n' for s, w in defines.items()
    )
    codes = f"""        Files.writeString(out.resolve("{JOB_STEP_CODES}"), ex.getStepExecutions().stream()
                .map(s -> s.getStepName() + " " + s.getExitStatus().getExitCode() + "\\n")
                .collect(java.util.stream.Collectors.joining()));
"""
    return stage, codes + keep


def kept_at_end_java(fj: dict[str, Any], compared: list[str]) -> str:
    """The helpers that copy a file of the job's temporary area out as the job ends: a `&&` temporary a step wrote, and
    the spool of a program's output DD the JCL codes as SYSOUT (#12139). Spring Batch calls a later-registered
    listener's `afterJob` first, so it reads the file before the generated job's own listener deletes it. A DD name two
    steps spooled is not picked between: nothing is kept, and the output is missing."""
    whole = fj.get("whole_job")
    if not compared and not (whole and (_temporaries(whole) or _spools(whole))):
        return ""
    core = "org.springframework.batch.core"
    return f"""
    void keepTemporary(String job, String step, String dsn, String key) throws IOException {{
        // as the writing step ends: a later step's DISP=(OLD,DELETE) removes the temporary before the job ends
        Path target = out.resolve(key);
        Files.deleteIfExists(target);
        var writer = (({core}.step.AbstractStep) (({core}.step.StepLocator) theJob(job)).getStep(step));
        writer.registerStepExecutionListener(new {core}.StepExecutionListener() {{
            @Override
            public {core}.ExitStatus afterStep({core}.StepExecution done) {{
                keep(datasets.resolve("_TEMP").resolve("J" + done.getJobExecutionId()).resolve(dsn), target);
                return done.getExitStatus();
            }}
        }});
    }}

    void keepSpool(String job, String dd) throws IOException {{
        keepSpool(job, dd, datasets.resolve(dd));
    }}

    void keepSpool(String job, String dd, Path target) throws IOException {{
        keepAtEnd(job, dir -> {{
            try (var all = Files.list(dir)) {{
                var mine = all.filter(f -> f.getFileName().toString().startsWith("SYSOUT." + dd + ".")).toList();
                return mine.size() == 1 ? mine.get(0) : null;
            }} catch (IOException e) {{
                throw new java.io.UncheckedIOException(e);
            }}
        }}, target);
    }}

    void keepAtEnd(String job, java.util.function.Function<Path, Path> pick, Path target) throws IOException {{
        Files.deleteIfExists(target);
        (({core}.job.AbstractJob) theJob(job)).registerJobExecutionListener(new {core}.JobExecutionListener() {{
            @Override
            public void afterJob({core}.JobExecution done) {{
                Path dir = datasets.resolve("_TEMP").resolve("J" + done.getId());
                if (Files.isDirectory(dir)) {{
                    keep(pick.apply(dir), target);
                }}
            }}
        }});
    }}

    void keep(Path p, Path target) {{
        try {{
            if (p != null && Files.isRegularFile(p)) {{
                Files.copy(p, target, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            }}
        }} catch (IOException e) {{
            throw new java.io.UncheckedIOException(e);
        }}
    }}

    Object theJob(String job) {{
        try {{
            java.lang.reflect.Field held = jobLauncher.getClass().getDeclaredField("jobs");
            held.setAccessible(true);
            return ((java.util.Map<?, ?>) held.get(jobLauncher)).get(job);
        }} catch (ReflectiveOperationException e) {{
            throw new IllegalStateException(e);
        }}
    }}
"""


def defined_java(fj: dict[str, Any]) -> str:
    """The helper that keeps one cluster of the job's catalog in `cluster_text`'s form; only for a job with `defines`."""
    if not (fj.get("whole_job") or {}).get("defines"):
        return ""
    return f"""
    @Autowired {PKG}.batch.JclSteps jclSteps;

    void keepDefined(long job, String dsn, String key) throws IOException {{
        Files.deleteIfExists(out.resolve(key));
        try {{
            java.lang.reflect.Field held = jclSteps.getClass().getDeclaredField("catalogs");
            held.setAccessible(true);
            Object catalog = ((java.util.Map<?, ?>) held.get(jclSteps)).get(job);
            Object c = catalog == null ? null : ((java.util.Map<?, ?>) catalog).get(dsn);
            Path file = datasets.resolve(dsn);
            if (c == null || !c.getClass().getSimpleName().equals("Cluster") || !Files.isRegularFile(file)) {{
                return;
            }}
            Files.writeString(out.resolve(key), "INDEXED=" + of(c, "indexed") + " NUMBERED=" + of(c, "numbered")
                    + " KEYS(" + of(c, "keyLen") + " " + of(c, "keyOff") + ") RECORDSIZE(" + of(c, "avg") + " " + of(c, "max")
                    + ") REUSE=" + of(c, "reusable") + " RECORDS=" + ((List<?>) of(c, "records")).size()
                    + " BYTES=" + Files.size(file));
        }} catch (ReflectiveOperationException e) {{
            throw new IllegalStateException(e);
        }}
    }}

    static Object of(Object c, String name) throws ReflectiveOperationException {{
        java.lang.reflect.Field f = c.getClass().getDeclaredField(name);
        f.setAccessible(true);
        return f.get(c);
    }}
"""


def cluster_text(c: Any) -> str:
    """One cluster of the IDCAMS model's catalog, as `keepDefined` writes the generated job's."""
    yes = {True: "true", False: "false"}
    return (f"INDEXED={yes[c.indexed]} NUMBERED={yes[c.numbered]} KEYS({c.key_len} {c.key_off}) "
            f"RECORDSIZE({c.avg} {c.max}) REUSE={yes[c.reusable]} RECORDS={len(c.records)} "
            f"BYTES={sum(map(len, c.records))}")  # fmt: skip


def install_tokens(clean: Path, tokens: dict[str, str]) -> None:
    """The estate's install placeholders (`@BANK_PREFIX@`) as its install gives them, before the job is generated. A token
    the estate does not hold is refused."""
    path = clean / "06_skeleton" / "estate.json"
    text = path.read_text(encoding="utf-8")
    for token, value in tokens.items():
        if not re.fullmatch(r"@[A-Z0-9_]+@", token) or not re.fullmatch(r"[A-Z0-9#$.-]{1,44}", str(value)):
            raise SystemExit(f"forged_job tokens: {token} -> {value} is not @NAME@ -> a data set name")
        if token not in text:
            raise SystemExit(f"forged_job tokens: the estate holds no {token}")
        text = text.replace(token, value)
    path.write_text(text, encoding="utf-8")


FORGED_FIELD = f"\n    @Autowired {PKG}.batch.JclJobLauncher jobLauncher;"


def state_dcb(clean: Path, forged_job: dict[str, Any], corpus: Path | None = None) -> None:
    """#8886: a job case states a dataset's record format (`forged_job.dcb`: DSN -> {lrecl, recfm, source}) where the
    JCL job's own DDs do not, as the javac-forged harness does (`equivalence_forged_spring.dcb_facts`): the same
    `job_dds` rows, added to this work copy's estate facts before the forge reads them. `source` cites where the format
    is stated; a DSN no DD of the job names is refused."""
    from equivalence_forged_spring import dcb_facts

    job, stated = forged_job["job"], forged_job.get("dcb") or {}
    path = clean / "06_skeleton" / "estate.json"
    estate = json.loads(path.read_text(encoding="utf-8"))
    members = forged_job.get("control_members") or {}  # {`LIB(MEMBER)`: a corpus file}, as `.forged.json` states them
    if members:
        texts = {}
        for key, rel in members.items():
            if corpus is None or not (corpus / rel).is_file():
                raise SystemExit(f"forged_job control member {key}: the corpus ships no {rel}")
            texts[key] = (corpus / rel).read_text(encoding="utf-8")
        estate["control_members"] = {**(estate.get("control_members") or {}), **texts}
    if seed := forged_job.get("catalog_seed"):  # an IDCAMS deck: what the job's catalog holds when it starts
        estate["catalog_seeds"] = {**(estate.get("catalog_seeds") or {}), job: seed}
    rows = estate["sections"]["job_dds"]["facts"]
    mine = [r for r in rows if r.get("job") == job]
    for dsn, d in stated.items():
        if not (type(d.get("lrecl")) is int and d["lrecl"] > 0 and d.get("recfm") and d.get("source")):
            raise SystemExit(f"forged_job dcb {dsn}: needs lrecl (a positive number), recfm and source (the citation)")
        if not any(r.get("dsn") == dsn for r in mine):
            raise SystemExit(f"forged_job dcb {dsn}: no DD of job {job} names it")
    for file in sorted({r["file"] for r in mine}):
        added = dcb_facts({job: ""}, {dsn: {**d, "job": job} for dsn, d in stated.items()})
        rows.extend({**r, "file": file, "job": job} for r in added)
    path.write_text(json.dumps(estate), encoding="utf-8")


def forged_job_parts(case: dict[str, Any]) -> tuple[str, str]:
    """The test's entry call and the helper methods for a case run through its forged job."""
    fj = case["forged_job"]
    name = r"[A-Za-z][A-Za-z0-9_]*"
    qualified = {"step": rf"{name}(\.{name})*"}  # a proc's step is `<job step>.<proc step>` (#12139)
    bad = [k for k in ("job", "step", "config", "dds") if not re.fullmatch(qualified.get(k, name), str(fj.get(k, "")))]
    if bad:
        raise SystemExit(f"{case['name']}: forged_job {bad} are not names")
    if case.get("entries"):  # (the PARM is the JCL's own, the generated job passes it)
        raise SystemExit(f"{case['name']}: a forged job runs the step through no entry method")
    present = fj.get(
        "present", []
    )  # #11323: data sets the JCL takes as existing (a DISP=OLD delete step ahead of ours)
    if bad := [d for d in present if not re.fullmatch(r"[A-Z0-9@#$.-]{1,44}", str(d))]:
        raise SystemExit(f"{case['name']}: forged_job present {bad} are not data set names")
    stale = "".join(f'        Files.writeString(datasets.resolve("{d}"), "left by an earlier run");\n' for d in present)
    stage, kept = whole_job_java(fj)
    call = f'            rc = forgedJob("{fj["job"]}", "{fj["step"]}", "{fj["config"]}", "{fj["dds"]}");\n'
    compared = sorted(  # the outputs a SYSOUT DD of the step may hold; a name that is not a DD name is no DD's
        d
        for d, spec in case.get("datasets", {}).items()
        if spec.get("compare") and re.fullmatch(r"[A-Z0-9@#$]{1,8}", d)
    )
    spooled = "".join(
        f'            if ("SYSOUT".equals(dd.kind()) && "{d}".equals(dd.name())) {{\n'
        f"                keepSpool(job, dd.name());\n            }}\n"
        for d in compared
    )
    members = f"""
    @SuppressWarnings("unchecked")
    int forgedJob(String job, String step, String config, String dds) throws IOException {{
        List<Dd> steps;
        try {{
            java.lang.reflect.Field f = Class.forName("{PKG}.batch." + config).getDeclaredField(dds);
            f.setAccessible(true);
            steps = (List<Dd>) f.get(null);
        }} catch (ReflectiveOperationException e) {{
            throw new IllegalStateException(e);
        }}
        for (Dd dd : steps) {{  // the harness stages a sequential input under its DD name: the job names it by DSN
            Path named = datasets.resolve(dd.name());
            if (dd.dsn() != null && dd.generation() == null && Files.isRegularFile(named)) {{
                Files.copy(named, datasets.resolve(dd.dsn()), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            }}
{spooled}        }}
{stale}{stage}        org.springframework.batch.core.JobExecution ex = jobLauncher.launch(job);
{kept}        org.springframework.batch.core.StepExecution se = ex.getStepExecutions().stream()
                .filter(s -> s.getStepName().equals(step)).findFirst()
                .orElseThrow(() -> new IllegalStateException("job " + job + " ran no step " + step + "; it ran "
                        + ex.getStepExecutions().stream().map(s -> s.getStepName() + " " + s.getExitStatus().getExitCode()
                        + " " + s.getFailureExceptions()).toList()));
        for (Throwable t : se.getFailureExceptions()) {{
            if (t instanceof CobolAbend abend) {{
                throw abend;
            }}
        }}
        for (Dd dd : steps) {{  // an output the job wrote under its DSN (a GDG: its newest generation) is the DD's file
            if (dd.dsn() == null) {{
                continue;
            }}
            Path p = written(dd.dsn());
            if (p != null && Files.isRegularFile(p)) {{
                Files.copy(p, datasets.resolve(dd.name()), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            }}
        }}
        String code = se.getExitStatus().getExitCode();
        if (!code.startsWith("RC=")) {{
            throw new IllegalStateException("step " + step + " ended " + code + ": " + se.getFailureExceptions());
        }}
        return Integer.parseInt(code.substring(3));
    }}

    Path written(String dsn) throws IOException {{  // the data set's file; a GDG's newest generation
        Path p = datasets.resolve(dsn);
        if (Files.isDirectory(p)) {{
            try (var gens = Files.list(p)) {{
                return gens.filter(g -> g.getFileName().toString().matches("G\\\\d{{4}}V00")).max(java.util.Comparator.naturalOrder())
                        .orElse(null);
            }}
        }}
        return p;
    }}

    void keepWritten(String dsn, String key) throws IOException {{
        Path p = written(dsn);
        Files.deleteIfExists(out.resolve(key));
        if (p != null && Files.isRegularFile(p)) {{
            Files.copy(p, out.resolve(key), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
        }}
    }}
"""
    return call, members + defined_java(fj) + kept_at_end_java(fj, compared)


SECOND_CALL = """
        if (System.getProperty("gitgalaxy.faults.plan") == null) {
            secondRun();
        }"""


def second_run_members(case: dict[str, Any], loads: list[str], step: str) -> str:
    """#11415: a `second_run` case's step once more on the same service instance: the data reseeded from the second
    run's inputs (in/second, the bytes the COBOL side staged), its outputs, SYSOUT and MVSWAIT under out/second."""
    import equivalence

    equivalence.second_case(case)  # refuses what is not modelled
    reset = []
    for dd, spec in case["datasets"].items():
        ent = spec.get("entity")
        if ent:
            reset.append(f"        {ent[0].lower()}{ent[1:]}Repository.deleteAll();")
        reset.append(f'        Files.deleteIfExists(datasets.resolve("{dd}"));')
        if "input" in spec and not ent:
            reset.append(f'        Files.copy(in.resolve("{dd}.in"), datasets.resolve("{dd}"));')
    newline = chr(10)
    return f"""
    void secondRun() throws IOException {{
        in = in.resolve("second");
        out = Files.createDirectories(out.resolve("second"));
{newline.join(reset)}
        String sysout = System.getProperty("gitgalaxy.sysout");
        String mvswait = System.getProperty("gitgalaxy.mvswait.out");
        System.setProperty("gitgalaxy.sysout", out.resolve("SYSOUT").toString());
        System.setProperty("gitgalaxy.mvswait.out", out.resolve("MVSWAIT").toString());
        try {{
            secondStep();
        }} finally {{  // a session JVM (--one-jvm) runs on: put the run's own back
            restore("gitgalaxy.sysout", sysout);
            restore("gitgalaxy.mvswait.out", mvswait);
        }}
    }}

    void secondStep() throws IOException {{
{newline.join(loads)}
{step}
    }}

    static void restore(String name, String value) {{
        if (value == null) {{
            System.clearProperty(name);
        }} else {{
            System.setProperty(name, value);
        }}
    }}
"""


def read_second(case: dict[str, Any], out: Path) -> dict[str, bytes] | None:
    """What the `second_run` wrote under out/second (#11415), None when the Java side did not run it."""
    d = out / "second"
    if not ((d / "RETURN-CODE").is_file() or (d / "ABEND").is_file()):
        return None
    files = {dd: d / f"{dd}.out" for dd, spec in case["datasets"].items() if spec.get("compare")}
    files.update({k: d / k for k in ("RETURN-CODE", "ABEND", "SYSOUT", "MVSWAIT")})
    read = {k: f.read_bytes() for k, f in files.items() if f.is_file()}
    read.setdefault("SYSOUT", b"")
    for k in ("RETURN-CODE", "ABEND"):
        if k in read:
            read[k] = read[k].strip()
    return read


def equivalence_test(case: dict[str, Any], svc_text: str = "") -> str:
    """The generated JUnit test that loads, runs and dumps one case (see the module docstring).
    #11612: given the port's service text, the step runs under the OPPOSITE of the profile the program swaps in
    (equivalence_cics.jvm_profile_probe); a port that does not give it back ends ABEND JVM-PROFILE-LEAK."""
    svc = _service_class(case["program"])
    var = svc[0].lower() + svc[1:]
    fields, loads, dumps = [], [], []
    for dd, spec in case["datasets"].items():
        ent = spec.get("entity")
        if ent:
            fields.append(f"    @Autowired {PKG}.repository.vsam.{ent}Repository {ent[0].lower()}{ent[1:]}Repository;")
        repo_var = f"{ent[0].lower()}{ent[1:]}Repository" if ent else ""
        key0 = (spec.get("keys") or [{}])[0]
        framed = bool(ent) and spec.get("record_format") == "V"  # #11410: a variable-length KSDS
        if framed and "input" in spec:
            loads.append(f'        loadVarying("{dd}", {spec["reclen"]}, {key0.get("offset", 0)}, '
                         f"{key0.get('length', 1)}, {ent}::fromRecord, {repo_var});")  # fmt: skip
        elif ent and "input" in spec:
            loads.append(
                f'        load("{dd}", {spec["reclen"]}, {ent}::fromRecord, {ent[0].lower()}{ent[1:]}Repository);'
            )
        if spec.get("compare") and framed:
            dumps.append(f'        dumpVarying("{dd}", {spec["reclen"]}, {key0.get("offset", 0)}, '
                         f"{key0.get('length', 1)}, {repo_var}.findAll().stream()"
                         ".map(r -> r.toRecord(TEXT)).sorted(java.util.Arrays::compare).toList());")  # fmt: skip
        elif spec.get("compare") and ent:
            dumps.append(f'        dump("{dd}", {ent[0].lower()}{ent[1:]}Repository.findAll().stream()'
                         f'.map(r -> r.toRecord(TEXT)).sorted(java.util.Arrays::compare).toList());')  # fmt: skip
        elif spec.get("compare"):
            dumps.append(f'        if (Files.exists(datasets.resolve("{dd}"))) {{  // a stub may write nothing\n'
                         f'            Files.copy(datasets.resolve("{dd}"), out.resolve("{dd}.out"), '
                         "java.nio.file.StandardCopyOption.REPLACE_EXISTING);\n        }")  # fmt: skip
    dds = ", ".join(f'new Dd("{dd}", "{dd}", null, null, null)' for dd in case["datasets"])
    parm = f'"{case["parm"]}"' if case.get("parm") is not None else "null"
    parm = (
        f'System.getProperty("equivalence.parm", {parm})'
        if parm != "null"
        else 'System.getProperty("equivalence.parm")'
    )  # #5561: a run's own PARM
    imports = "".join(
        f"import {PKG}.entity.vsam.{s['entity']};\n" for s in case["datasets"].values() if s.get("entity")
    )
    entry_call = f"            rc = {var}.runBatch(List.of({dds}), {parm});\n"
    if case.get("entries"):  # an entry run (equivalence.entry): the step through the program's no-argument method
        returns = _entry_returns(case, svc)
        arms = "".join(f'                case "{e}" -> rc = {var}.{e}();\n' if returns.get(e) == "int"
                       # a void method returned normally: the step ends RETURN-CODE 0 (it returns none)
                       else f'                case "{e}" -> {{\n                    {var}.{e}();\n'
                            "                    rc = 0;\n                }\n"
                       for e in entry_names(case))  # fmt: skip
        entry_call = (
            '            String entry = System.getProperty("equivalence.entry", "");\n'
            "            if (entry.isEmpty()) {\n    " + entry_call + "            } else {\n"
            "                switch (entry) {\n"
            + arms
            + '                    default -> throw new IllegalStateException("no entry " + entry);\n'
            "                }\n"
            "            }\n"
        )
    db2_members = ""
    forged = forged_job_parts(case) if case.get("forged_job") else None
    if (
        forged
    ):  # #8886: the step runs as the forged Spring Batch job (JclJobLauncher), not through a direct runBatch call
        entry_call, db2_members = forged
    if forged and case.get("db2"):
        entry_call = "            unitOfWork = this::db2Step;\n" + entry_call
        db2_members += DB2_STEP + forged_unit_of_work(svc)
    elif case.get(
        "db2"
    ):  # #4269: the step is one Db2 unit of work (db2Step), the det runtime's COMMIT / ROLLBACK in it
        entry_call = ("            int[] step = new int[1];\n            db2Step(() -> {\n"
                      + re.sub(r"\brc = ", "step[0] = ", "".join("    " + ln for ln in entry_call.splitlines(True)))
                      + "            });\n            rc = step[0];\n")  # fmt: skip
        db2_members = DB2_STEP
    leak_decl, run_call, on_leak = "", entry_call, ""
    abend_code = "abend.code()"
    uncoded = '("UNCODED " + e).lines().findFirst().orElse("UNCODED")'
    import equivalence_cics as ec  # lazy: it imports this module

    before, after = ec.jvm_profile_probe(svc_text, PKG)
    if before:  # around the step only: the loads and dumps run under the test's own profile
        leak_decl = "        boolean jvmLeak = false;\n"
        run_call = f"{before}            try {{\n{entry_call}            }} finally {{\n{after}jvmLeak = profLeak;\n            }}\n"
        abend_code = f'jvmLeak ? "JVM-PROFILE-LEAK" : {abend_code}'
        uncoded = f'jvmLeak ? "JVM-PROFILE-LEAK" : {uncoded}'
        on_leak = ('\n        if (jvmLeak) {\n            Files.writeString(out.resolve("ABEND"), "JVM-PROFILE-LEAK");'
                   "\n        }")  # fmt: skip
    step = f"""        int rc;
{leak_decl}        try {{
{run_call}        }} catch (CobolAbend abend) {{  // the step ends ABEND Unnnn, with no return code
            Files.writeString(out.resolve("ABEND"), {abend_code});
            return;
        }} catch (RuntimeException e) {{  // an abend the port did not code as one: never equal to the COBOL's
            Files.writeString(out.resolve("ABEND"), {uncoded});
            return;
        }}
        Files.writeString(out.resolve("RETURN-CODE"), Integer.toString(rc));{on_leak}
{chr(10).join(dumps)}"""
    again, second_members, final = "", "", "final "
    import equivalence  # lazy: it imports this module

    if equivalence.runs_second(case):
        again, second_members, final = SECOND_CALL, second_run_members(case, loads, step), ""
    return f"""package {PKG};

import {PKG}.batch.CobolAbend;
import {PKG}.batch.Dd;
{imports}import java.io.IOException;
import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.function.BiFunction;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.test.annotation.DirtiesContext;

/** #3624: the equivalence run of {case["program"]} ({case["name"]}) -- generated by tests/tools/equivalence_java.py. */
@SpringBootTest(properties = {{{SPRING_TEST_PROPERTIES}{', "spring.batch.job.enabled=false"' if forged else ""}, "gitgalaxy.clock={_clock(case)}",
        "gitgalaxy.zone={case.get("zone", "UTC")}", "gitgalaxy.datasets.directory=${{equivalence.datasets}}"}})
@DirtiesContext  // a session JVM (--one-jvm) runs this class again: each run on a context of its own, as a fresh JVM has
class EquivalenceRunTest {{

    static {{  // #3821: the environment the claim is made under, before Spring reads the default locale
        java.util.Locale.setDefault(java.util.Locale.forLanguageTag(System.getProperty("equivalence.locale", "en-US")));
        java.util.TimeZone.setDefault(java.util.TimeZone.getTimeZone(System.getProperty("equivalence.tz", "UTC")));
    }}

    static final Charset TEXT = {common.java_charset(common.data_encoding(case))};
    {final}Path in = Path.of(System.getProperty("equivalence.in"));
    {final}Path out = Path.of(System.getProperty("equivalence.out"));
    final Path datasets = Path.of(System.getProperty("equivalence.datasets"));

    @Autowired {PKG}.service.{svc} {var};
{chr(10).join(fields)}{FORGED_FIELD if forged else ""}

    @Test
    void run() throws IOException {{
        String sysin = System.getProperty("equivalence.sysin");
        if (sysin != null) {{  // #5106: the step's SYSIN stream (surefire's fork owns the real stdin)
            System.setIn(new java.io.FileInputStream(sysin));
        }}
{chr(10).join(loads)}
{step}{again}
    }}
{second_members}
    <E> void load(String dd, int reclen, BiFunction<byte[], Charset, E> fromRecord, JpaRepository<E, ?> repo)
            throws IOException {{
        byte[] data = Files.readAllBytes(in.resolve(dd + ".in"));
        List<E> rows = new ArrayList<>();
        for (int i = 0; i + reclen <= data.length; i += reclen) {{
            rows.add(fromRecord.apply(java.util.Arrays.copyOfRange(data, i, i + reclen), TEXT));
        }}
        repo.saveAll(rows);
    }}

    /** #11410: a variable-length KSDS: each framed record (a halfword length and two zero bytes, then its data) is
     *  one entity padded to `reclen`; its length is remembered by primary key (DetFiles.seedKsdsLength). */
    <E> void loadVarying(String dd, int reclen, int keyOffset, int keyLength, BiFunction<byte[], Charset, E> fromRecord,
            JpaRepository<E, ?> repo) throws IOException {{
        byte[] data = Files.readAllBytes(in.resolve(dd + ".in"));
        {PKG}.cobolrt.batch.DetFiles.forgetKsdsLengths(dd);
        List<E> rows = new ArrayList<>();
        for (int i = 0; i + 4 <= data.length; ) {{
            int n = ((data[i] & 0xff) << 8) | (data[i + 1] & 0xff);
            byte[] rec = new byte[reclen];
            java.util.Arrays.fill(rec, (byte) ' ');
            System.arraycopy(data, i + 4, rec, 0, n);
            {PKG}.cobolrt.batch.DetFiles.seedKsdsLength(dd, java.util.Arrays.copyOfRange(rec, keyOffset, keyOffset + keyLength), n);
            rows.add(fromRecord.apply(rec, TEXT));
            i += 4 + n;
        }}
        repo.saveAll(rows);
    }}

    /** The dump of a variable-length KSDS: each record framed at the length it has. */
    void dumpVarying(String dd, int reclen, int keyOffset, int keyLength, List<byte[]> records) throws IOException {{
        try (var o = Files.newOutputStream(out.resolve(dd + ".out"))) {{
            for (byte[] r : records) {{
                int n = {PKG}.cobolrt.batch.DetFiles.ksdsLength(dd,
                        java.util.Arrays.copyOfRange(r, keyOffset, keyOffset + keyLength), reclen);
                o.write(new byte[] {{(byte) (n >> 8), (byte) n, 0, 0}});
                o.write(r, 0, n);
            }}
        }}
    }}

    void dump(String dd, List<byte[]> records) throws IOException {{
        try (var o = Files.newOutputStream(out.resolve(dd + ".out"))) {{
            for (byte[] r : records) {{
                o.write(r);
            }}
        }}
    }}
{db2_members}}}
"""


# #4269: a Db2 case's step runs as ONE Db2 unit of work, as Db2 for z/OS runs a batch program's (DSN / CAF): committed
# when the step ends normally, backed out when it abends (the exception passes on, the test records the abend). A
# det port's EXEC SQL COMMIT / ROLLBACK end that unit in between: the det runtime's DetSql.unitOfWork is given the
# step's connection (by reflection: a model port has no det runtime, an older det runtime no unit of work), and runs
# its savepoint statements there.
DB2_STEP = f"""
    @Autowired org.springframework.jdbc.core.namedparam.NamedParameterJdbcTemplate db2Jdbc;  // EquivalenceDb2Config

    void db2Step(Runnable step) {{
        javax.sql.DataSource ds = db2Jdbc.getJdbcTemplate().getDataSource();
        new org.springframework.transaction.support.TransactionTemplate(
                new org.springframework.jdbc.datasource.DataSourceTransactionManager(ds)).executeWithoutResult(t -> {{
            java.lang.reflect.Method set = detUnitOfWork();
            Object was = null;
            try {{
                if (set != null) {{
                    Class<?> type = set.getParameterTypes()[0];
                    was = set.invoke(null, java.lang.reflect.Proxy.newProxyInstance(type.getClassLoader(),
                            new Class<?>[] {{type}}, (p, m, a) -> {{
                                switch (m.getName()) {{
                                    case "commit" -> org.springframework.jdbc.datasource.DataSourceUtils
                                            .getConnection(ds).commit();
                                    case "rollback" -> org.springframework.jdbc.datasource.DataSourceUtils
                                            .getConnection(ds).rollback();
                                    case "execute" -> {{  // a savepoint statement, on the step's connection
                                        try (java.sql.Statement st = org.springframework.jdbc.datasource
                                                .DataSourceUtils.getConnection(ds).createStatement()) {{
                                            st.execute((String) a[0]);
                                        }}
                                    }}
                                    case "hashCode" -> {{
                                        return System.identityHashCode(p);
                                    }}
                                    case "equals" -> {{
                                        return p == a[0];
                                    }}
                                    case "toString" -> {{
                                        return "the step's Db2 unit of work";
                                    }}
                                    default -> {{
                                    }}
                                }}
                                return null;
                            }}));
                }}
            }} catch (ReflectiveOperationException e) {{
                throw new IllegalStateException(e);
            }}
            try {{
                step.run();
            }} finally {{
                if (set != null) {{
                    try {{
                        set.invoke(null, was);
                    }} catch (ReflectiveOperationException e) {{
                        throw new IllegalStateException(e);
                    }}
                }}
            }}
        }});
    }}

    static java.lang.reflect.Method detUnitOfWork() {{
        try {{
            Class<?> det = Class.forName("{PKG}.cobolrt.sql.DetSql");
            return det.getMethod("unitOfWork", Class.forName("{PKG}.cobolrt.sql.DetSql$UnitOfWork"));
        }} catch (ReflectiveOperationException e) {{
            return null;  // no det runtime (a model port), or one with no unit of work
        }}
    }}
"""


def prepare_project(case: dict[str, Any], corpus: Path, work: Path, test_source: str, port: bool = True,
                    port_dir: Path | None = None) -> Path:  # fmt: skip
    """The generated project (config `h2`) with the port overlaid and `test_source` as its
    EquivalenceRunTest. `port` False keeps the generated service as generated (the stub)."""
    work.mkdir(parents=True, exist_ok=True)
    # #3753: any candidate port, laid out the same way; #3804: a case may prove another case's port
    port_dir = port_dir or CASES / case.get("port_from", case["name"]) / "port"
    overlay = (
        sorted(f.relative_to(port_dir).as_posix() for f in port_dir.rglob("*.java"))
        if port and port_dir.is_dir()
        else []
    )
    # A program that CALLs another (COTRN02C -> CSUTLDTC) runs against that program's proven port, never its
    # generated stub: `uses_ports` names the cases whose ports are laid first; the case's own port is laid last.
    used = [(CASES / other / "port", rel) for other in case.get("uses_ports", [])
            for rel in sorted(f.relative_to(CASES / other / "port").as_posix()
                              for f in (CASES / other / "port").rglob("*.java"))]  # fmt: skip
    # #12139: the other program steps of a forged job run in this project too (`equivalence_job.launched_ports`)
    for also in [Path(d) for d in case.get("also_ports", [])] if port else []:
        for f in sorted(also.rglob("*.java")):
            rel = f.relative_to(also).as_posix()
            mine = [d / rel for d in [port_dir, *(d for d, r in used if r == rel)] if (d / rel).is_file()]
            if any(other.read_bytes() != f.read_bytes() for other in mine):
                raise SystemExit(f"{case['name']}: two steps of the forged job ship different {rel}")
            used.append((also, rel))
    # (merged before --reuse compares it with the earlier run's: both carry the borrowed files)
    overlay = list(dict.fromkeys(rel for _, rel in used if rel not in overlay)) + overlay
    earlier = common.reused(work)
    if earlier is not None:  # --reuse: the earlier run's project, built from the same estate by the same generator
        project = _reused_project(earlier, work, overlay)
    else:
        import equivalence_cache

        with common.phase("java_generate"):  # #5882
            clean = equivalence_cache.refactor(corpus, work, scan=True)  # (once per corpus and engine: every case's)
            # #3828: a case's `culture` (e.g. {"db2_date_format": "eur"}) is the Java side's target config too
            config = {**jtm.MATRIX["h2"], "culture": case["culture"]} if case.get("culture") else jtm.MATRIX["h2"]
            stated = case.get("forged_job") or {}
            if any(stated.get(k) for k in ("dcb", "control_members", "tokens", "catalog_seed")):
                install_tokens(clean, stated.get("tokens") or {})
                state_dcb(clean, stated, corpus)  # (edits the clean room: never the estate's kept project)
                project = jtm.generate(clean, "h2", config, work)
            else:
                project = equivalence_cache.generate(corpus, clean, "h2", config, work, scan=True)  # (#8599)
    (project / OVERLAY_FILE).write_text(json.dumps(overlay) + "\n", encoding="utf-8")
    sources = {rel: (port_dir / rel if (port_dir / rel).is_file() else next(d / r for d, r in used if r == rel))
               for rel in overlay}  # fmt: skip
    # #4188: a port proven with the programs its task LINKs to runs them as Java too, never as their stubs
    if port and port_dir.is_dir() and case.get("programs"):
        linked, origins = linked_programs(case, corpus, project, sources, work)
        overlay = overlay + [rel for rel in linked if rel not in sources]
        sources.update(linked)
        (work / LINKED_FILE).write_text(json.dumps(origins, indent=2) + "\n", encoding="utf-8")
    if port and port_dir.is_dir():  # #5856: a det port ships its service only; the runtime it names is this checkout's
        runtime = det_runtime(overlay, sources, project, work)
        overlay = overlay + [rel for rel in runtime if rel not in sources]
        sources.update(runtime)
    for rel in overlay:
        dest = project / "src/main/java" / PKG_DIR / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        keep_generated(dest, project, rel)
        shutil.copy(sources[rel], dest)
    if earlier is not None and overlay:
        _compile_overlay(project, earlier, overlay, work)
    if case.get("db2"):  # IBM's JDBC driver, and the Db2 repositories on the harness's Db2
        import equivalence_db2

        equivalence_db2.patch_project(project, PKG)
    test = project / "src/test/java" / PKG_DIR / "EquivalenceRunTest.java"
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_text(test_source, encoding="utf-8")
    return project


# #4048: the generated file each overlay file replaced, kept beside the project, so the evidence record can tell a
# method the port left as generated from one it ported (proof_reach's `generated`)
GENERATED_KEEP = "generated_before_overlay"


def keep_generated(dest: Path, project: Path, rel: str) -> None:
    """Before an overlay file replaces `dest`, keep the generated one (once) under ../generated_before_overlay/rel."""
    kept = project.parent / GENERATED_KEEP / rel
    if dest.is_file() and not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dest, kept)


OVERLAY_FILE = "equivalence_overlay.json"  # the port files laid over the generated project, for --reuse
LINKED_FILE = "linked_programs.json"  # #4188: where each LINKed program's Java came from, for the report


def linked_programs(case: dict[str, Any], corpus: Path, project: Path, sources: dict[str, Path],
                    work: Path) -> tuple[dict[str, Path], dict[str, str]]:  # fmt: skip
    """The Java of each program the case's task LINKs to (`"programs"`), for a port's proof (#4188): the port's own
    service when it carries one, else the program's committed model port (the case that proves it), else its
    deterministic translation from this checkout -- {published path: source}, and {program: origin}."""
    from gitgalaxy.tools.cobol_to_java.det import program as P

    files: dict[str, Path] = {}
    origins: dict[str, str] = {}
    for extra in case["programs"]:
        prog = extra["program"].upper()
        rel = f"service/{_service_class(prog)}.java"
        if rel in sources:
            origins[prog] = "the port under proof"
            continue
        proving = sorted(c.parent for c in CASES.glob("*/case.json")
                         if (c.parent / "port" / rel).is_file()
                         and json.loads(c.read_text(encoding="utf-8")).get("program", "").upper() == prog)  # fmt: skip
        if proving:
            other = proving[0] / "port"
            for f in sorted(other.rglob("*.java")):
                files.setdefault(f.relative_to(other).as_posix(), f)
            origins[prog] = f"committed model port ({proving[0].name})"
            continue
        dirs = [common.copy_dir(corpus, d) for d in case.get("copy_dirs", ["app/cpy"])]
        dirs += [common.copy_dir(corpus, d) for d in (case.get("db2") or {}).get("include_dirs", [])]
        # #4047: on --reuse the project's file is the earlier run's translation, not the stub: translate the kept stub
        kept = project.parent / GENERATED_KEEP / rel
        stub = (kept if kept.is_file() else project / "src/main/java" / PKG_DIR / rel).read_text(encoding="utf-8")
        r = P.translate(common.program_file(case, corpus, extra["program_source"]), dirs, stub, PKG, P.estate_files(project), project,
                        typed=True, groups=True,  # #10822: the product default, as det_port translates its callees
                        options=common.effective_options(case, program=extra["program"]).layers,
                        layouts=common.engine_layouts(project, corpus, extra["program_source"]))  # fmt: skip
        out = work / "linked" / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(r.java, encoding="utf-8")
        files[rel] = out
        for x in r.extra:  # #5106: the LINKed program's sibling programs (a CALL into the same source), each a service
            x_rel = f"service/{x.service}.java"
            (work / "linked" / x_rel).write_text(x.java, encoding="utf-8")
            files[x_rel] = work / "linked" / x_rel
        for rt, text in P.project_runtime(PKG, project).items():
            dest = work / "linked" / rt
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
            files.setdefault(rt, dest)
        origins[prog] = f"det port (translated from {extra['program_source']})"
    return files, origins


def det_runtime(overlay: list[str], sources: dict[str, Path], project: Path, work: Path) -> dict[str, Path]:
    """#5856: the det runtime (cobolrt/...) of this checkout, for a port whose Java names it and does not carry it
    (a committed det port is its services; the runtime is the translator's, fingerprinted by the evidence record)."""
    if any(rel.startswith("cobolrt/") for rel in overlay):
        return {}
    if not any(f"{PKG}.cobolrt" in sources[rel].read_text(encoding="utf-8") for rel in overlay):
        return {}
    from gitgalaxy.tools.cobol_to_java.det import program as P

    files: dict[str, Path] = {}
    for rt, text in P.project_runtime(PKG, project).items():
        dest = work / "det_runtime" / rt
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        files[rt] = dest
    return files


def _reused_project(earlier: Path, work: Path, overlay: list[str]) -> Path:
    """The earlier run's generated project, copied (its build too): only valid when the port covers the same
    files, so that every one the earlier port replaced is replaced again."""
    poms = sorted(earlier.glob(f"*/{OVERLAY_FILE}"))
    if len(poms) != 1:
        raise RuntimeError(f"--reuse: no single generated project under {earlier}")
    before = json.loads(poms[0].read_text(encoding="utf-8"))
    if before != overlay:
        raise RuntimeError(f"--reuse: the port's files {overlay} are not the earlier run's {before}")
    project = work / poms[0].parent.name
    shutil.copytree(poms[0].parent, project, dirs_exist_ok=True, ignore=shutil.ignore_patterns("surefire-reports"))
    kept = poms[0].parent.parent / GENERATED_KEEP  # #4047: the generated files the earlier overlay replaced (the stubs)
    if kept.is_dir():  # a LINKed program is translated from its stub, never from the earlier run's translation
        shutil.copytree(kept, work / GENERATED_KEEP, dirs_exist_ok=True)
    (project / PRECOMPILED).unlink(missing_ok=True)
    return project


# javac exactly as the generated pom's maven-compiler-plugin runs it (Spring Boot's parent: -parameters, release 17;
# Lombok found on the classpath)
JAVAC_OPTIONS = ["-g", "-parameters", "--release", "17", "-encoding", "UTF-8", "-nowarn"]
# #5882: the javac launcher's own JVM, C1 only and one GC thread: a compile is too short for C2 to pay back. A whole
# generated project (~210 sources, Lombok) took 13.9 CPU-s with the default JIT, 4.4 CPU-s like this, at the same wall
# time alone and ~2.3x faster four at once on four cores (a det shard's --jobs 4). Same compiler: the class files are
# byte-identical. (A warm javac_server JVM did not help: Lombok's processor reloads every compile.)
JAVAC_JVM_OPTIONS = ["-J-XX:TieredStopAtLevel=1", "-J-XX:+UseSerialGC"]
# #4904: timeouts for javac/java execution in equivalence tests
JAVAC_RUNNER_TIMEOUT = (
    300  # seconds: hang guard, well above the slowest honest run (normal single-file javac compile (~1-2s))
)
JAVA_DIRECT_TIMEOUT = (
    1200  # seconds: hang guard, well above the slowest honest run (normal Java equivalence test execution (~10-30s))
)
JAVAC_OVERLAY_TIMEOUT = (
    600  # seconds: hang guard, well above the slowest honest run (normal overlay javac compile (~3-10s))
)
MAVEN_TEST_TIMEOUT = (
    1200  # seconds: hang guard, well above the slowest honest run (normal mvn test execution (~20-60s))
)
JAVAC_PROJECT_TIMEOUT = (
    600  # seconds: hang guard, well above the slowest honest run (normal whole-project javac compile (~3-10s))
)
PRECOMPILED = "target/equivalence-precompiled"  # present: the main classes are built, Maven skips compiling them
TEST_CLASSPATH = "target/equivalence-test-classpath"  # --reuse: the classpath the tests run on, this project's
TEST_SOURCE = "target/equivalence-test-source"  # the EquivalenceRunTest source target/test-classes was built from
TEST_FILE = f"src/test/java/{PKG_DIR}/EquivalenceRunTest.java"
RUN_DONE = "@@EQUIVALENCE-RUN-DONE@@"  # --one-jvm: the line the session JVM ends each run's output with, then 0 / 1
PRECOMPILED_OVERLAY_ENV = "GITGALAXY_PRECOMPILED_OVERLAY"  # precompiled mutant classes dir adopted by _compile_overlay
PRECOMPILED_MANIFEST = ".gitgalaxy-overlay.json"  # sha256 + javac options manifest inside PRECOMPILED_OVERLAY_ENV
WARM_RUNNER_SRC = """import java.io.*;
import java.lang.reflect.*;
import java.net.*;
import java.nio.file.*;
import java.util.*;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.repository.Repository;
import org.springframework.transaction.PlatformTransactionManager;

/** Keeps one Spring Boot ApplicationContext alive across mutant runs on a worker JVM.
 *  Each run loads service.*, cobolrt.*, and EquivalenceRunTest child-first in a disposable URLClassLoader,
 *  wiring fresh DatasetResolver / CobolFiles and reusing the warm H2/Hibernate/JPA beans. */
public class EquivalenceWarmRunner {
    private static final String PKG = "com.gitgalaxy.modernized";
    private static final String SVC_PREFIX = PKG + ".service.";
    private static final String RT_PREFIX = PKG + ".cobolrt.";
    private static final String TEST_CLS = PKG + ".EquivalenceRunTest";

    private static URLClassLoader baseLoader;
    private static ConfigurableApplicationContext warmCtx;
    private static boolean disabled = false;

    private static final class FallbackException extends RuntimeException {
        FallbackException(String msg) { super(msg); }
    }

    public static void shutdown() {
        if (warmCtx != null) {
            try { warmCtx.close(); } catch (Throwable ignored) {}
            warmCtx = null;
        }
        if (baseLoader != null) {
            try { baseLoader.close(); } catch (Throwable ignored) {}
            baseLoader = null;
        }
    }

    private static URL[] toUrls(String[] parts) throws MalformedURLException {
        URL[] urls = new URL[parts.length];
        for (int i = 0; i < parts.length; i++) {
            urls[i] = Path.of(parts[i]).toUri().toURL();
        }
        return urls;
    }

    private static Class<?> findAppClass(String classesDir, ClassLoader loader) throws Exception {
        Path pkgDir = Path.of(classesDir, PKG.split("\\\\."));
        if (!Files.isDirectory(pkgDir)) return null;
        try (var stream = Files.list(pkgDir)) {
            for (Path p : stream.toList()) {
                String fn = p.getFileName().toString();
                if (!fn.endsWith("Application.class") || fn.contains("$")) continue;
                String clsName = PKG + "." + fn.substring(0, fn.length() - 6);
                Class<?> c = Class.forName(clsName, false, loader);
                for (var ann : c.getAnnotations()) {
                    if (ann.annotationType().getName().equals("org.springframework.boot.autoconfigure.SpringBootApplication")) {
                        return c;
                    }
                }
            }
        }
        return null;
    }

    private static boolean ensureWarmContext(String[] cpParts) {
        if (disabled) return false;
        if (warmCtx != null) return true;
        ClassLoader prev = Thread.currentThread().getContextClassLoader();
        try {
            URL[] urls = toUrls(cpParts);
            baseLoader = new URLClassLoader(urls, EquivalenceMain.class.getClassLoader());
            Thread.currentThread().setContextClassLoader(baseLoader);
            Class<?> testCls = Class.forName(TEST_CLS, false, baseLoader);
            SpringBootTest sbt = testCls.getAnnotation(SpringBootTest.class);
            if (sbt == null) { disabled = true; return false; }
            for (Field f : testCls.getDeclaredFields()) {
                if (!f.isAnnotationPresent(Autowired.class)) continue;
                Class<?> ft = f.getType();
                boolean ok = ft.getName().startsWith(SVC_PREFIX)
                        || Repository.class.isAssignableFrom(ft)
                        || PlatformTransactionManager.class.isAssignableFrom(ft);
                if (!ok) { disabled = true; return false; }
            }
            Class<?> appCls = findAppClass(cpParts[0], baseLoader);
            if (appCls == null) { disabled = true; return false; }
            Map<String, Object> props = new LinkedHashMap<>();
            for (String p : sbt.properties()) {
                int eq = p.indexOf('=');
                if (eq > 0) {
                    String k = p.substring(0, eq).trim();
                    String v = p.substring(eq + 1).trim();
                    if (!v.contains("${")) {
                        props.put(k, v);
                    }
                }
            }
            SpringApplication app = new SpringApplication(appCls);
            app.setWebApplicationType(WebApplicationType.NONE);
            app.setLogStartupInfo(false);
            app.setDefaultProperties(props);
            warmCtx = app.run();
            return true;
        } catch (Throwable t) {
            disabled = true;
            shutdown();
            return false;
        } finally {
            Thread.currentThread().setContextClassLoader(prev);
        }
    }

    private static final class WarmChildLoader extends URLClassLoader {
        private final boolean wantCov;

        WarmChildLoader(URL[] urls, ClassLoader parent, boolean wantCov) {
            super(urls, parent);
            this.wantCov = wantCov;
        }

        private static boolean isChildFirst(String name) {
            return name.startsWith(SVC_PREFIX)
                    || name.startsWith(RT_PREFIX)
                    || name.equals(TEST_CLS)
                    || name.startsWith(TEST_CLS + "$");
        }

        @Override
        protected Class<?> loadClass(String name, boolean resolve) throws ClassNotFoundException {
            synchronized (getClassLoadingLock(name)) {
                Class<?> c = findLoadedClass(name);
                if (c == null && isChildFirst(name)) {
                    try {
                        c = findClass(name);
                    } catch (ClassNotFoundException ignored) {
                        c = null;
                    }
                }
                if (c == null) {
                    c = getParent().loadClass(name);
                }
                if (resolve) resolveClass(c);
                return c;
            }
        }

        @Override
        protected Class<?> findClass(String name) throws ClassNotFoundException {
            String res = name.replace('.', '/') + ".class";
            URL url = findResource(res);
            if (url == null) throw new ClassNotFoundException(name);
            try (InputStream is = url.openStream()) {
                byte[] raw = is.readAllBytes();
                if (wantCov && name.startsWith(SVC_PREFIX)) {
                    raw = (byte[]) Class.forName("EquivalenceLineCov")
                            .getDeclaredMethod("instrument", byte[].class)
                            .invoke(null, (Object) raw);
                }
                return defineClass(name, raw, 0, raw.length);
            } catch (Throwable t) {
                throw new ClassNotFoundException(name, t);
            }
        }
    }

    private static Object newFresh(String clsName, Class<?>[] paramTypes, Object[] args) throws Exception {
        try {
            Class<?> c = Class.forName(clsName, true, baseLoader);
            return c.getDeclaredConstructor(paramTypes).newInstance(args);
        } catch (ClassNotFoundException e) {
            return null;
        }
    }

    private static Object instantiateService(
            Class<?> svcCls,
            ClassLoader child,
            Map<Class<?>, Object> cache,
            Object freshDatasets,
            Object freshFiles) throws Exception {
        Object existing = cache.get(svcCls);
        if (existing != null) return existing;
        Constructor<?>[] ctors = svcCls.getDeclaredConstructors();
        Constructor<?> chosen = null;
        for (Constructor<?> c : ctors) {
            if (c.isAnnotationPresent(Autowired.class)) { chosen = c; break; }
        }
        if (chosen == null) {
            if (ctors.length == 1) {
                chosen = ctors[0];
            } else {
                for (Constructor<?> c : ctors) {
                    if (chosen == null || c.getParameterCount() > chosen.getParameterCount()) chosen = c;
                }
            }
        }
        if (chosen == null) throw new FallbackException("no ctor for " + svcCls.getName());
        chosen.setAccessible(true);
        Class<?>[] pTypes = chosen.getParameterTypes();
        Type[] gTypes = chosen.getGenericParameterTypes();
        Object[] args = new Object[pTypes.length];
        for (int i = 0; i < pTypes.length; i++) {
            args[i] = resolveDep(pTypes[i], gTypes[i], child, cache, freshDatasets, freshFiles);
        }
        Object inst = chosen.newInstance(args);
        cache.put(svcCls, inst);
        for (Field f : svcCls.getDeclaredFields()) {
            if (f.isAnnotationPresent(Autowired.class)) {
                f.setAccessible(true);
                f.set(inst, resolveDep(f.getType(), f.getGenericType(), child, cache, freshDatasets, freshFiles));
            }
        }
        return inst;
    }

    private static Object resolveDep(
            Class<?> pType,
            Type gType,
            ClassLoader child,
            Map<Class<?>, Object> cache,
            Object freshDatasets,
            Object freshFiles) throws Exception {
        String name = pType.getName();
        if (name.equals(PKG + ".batch.DatasetResolver") && freshDatasets != null) {
            return freshDatasets;
        }
        if (name.equals(PKG + ".batch.CobolFiles") && freshFiles != null) {
            return freshFiles;
        }
        if (name.startsWith(SVC_PREFIX)) {
            return instantiateService(pType, child, cache, freshDatasets, freshFiles);
        }
        if (ObjectProvider.class.isAssignableFrom(pType) && gType instanceof ParameterizedType pt) {
            Type arg = pt.getActualTypeArguments()[0];
            if (arg instanceof Class<?> targetCls && targetCls.getName().startsWith(SVC_PREFIX)) {
                return new ObjectProvider<Object>() {
                    private Object get() {
                        try { return instantiateService(targetCls, child, cache, freshDatasets, freshFiles); }
                        catch (Exception e) { throw new RuntimeException(e); }
                    }
                    @Override public Object getObject(Object... a) { return get(); }
                    @Override public Object getIfAvailable() { return get(); }
                    @Override public Object getIfUnique() { return get(); }
                    @Override public Object getObject() { return get(); }
                };
            }
            if (arg instanceof Class<?> targetCls) {
                return warmCtx.getBeanProvider(targetCls);
            }
        }
        try {
            return warmCtx.getBean(pType);
        } catch (Throwable t) {
            throw new FallbackException("cannot resolve " + name + ": " + t);
        }
    }

    /** Returns Boolean.TRUE (passed), Boolean.FALSE (test threw), or null (not eligible: fall back to JUnit). */
    public static Boolean runOnce(String[] cpParts, boolean wantCov) {
        if (!ensureWarmContext(cpParts)) return null;
        if (wantCov) {
            try { Class.forName("EquivalenceLineCov").getMethod("resetAll").invoke(null); }
            catch (Throwable ignored) {}
        }
        ClassLoader prev = Thread.currentThread().getContextClassLoader();
        WarmChildLoader child = null;
        try {
            child = new WarmChildLoader(toUrls(cpParts), baseLoader, wantCov);
            Thread.currentThread().setContextClassLoader(child);
            try {
                Class<?> ct = Class.forName(PKG + ".cics.CicsTask", false, baseLoader);
                Field rl = ct.getField("RECORD_LENGTHS");
                Object m = rl.get(null);
                if (m instanceof Map<?, ?> map) map.clear();
            } catch (Throwable ignored) {}
            Class<?> testCls = Class.forName(TEST_CLS, true, child);
            Constructor<?> testCtor = testCls.getDeclaredConstructor();
            testCtor.setAccessible(true);
            Object test = testCtor.newInstance();
            Object freshDatasets = newFresh(
                    PKG + ".batch.DatasetResolver",
                    new Class<?>[] {String.class},
                    new Object[] {System.getProperty("equivalence.datasets", "datasets")});
            Object freshFiles = newFresh(
                    PKG + ".batch.CobolFiles",
                    new Class<?>[] {String.class, String.class},
                    new Object[] {
                        System.getProperty("gitgalaxy.faults.plan", ""),
                        System.getProperty("gitgalaxy.faults.log", "")
                    });
            Map<Class<?>, Object> svcCache = new HashMap<>();
            List<JpaRepository<?, ?>> repos = new ArrayList<>();
            for (Field f : testCls.getDeclaredFields()) {
                if (!f.isAnnotationPresent(Autowired.class)) continue;
                f.setAccessible(true);
                Class<?> ft = f.getType();
                if (ft.getName().startsWith(SVC_PREFIX)) {
                    f.set(test, instantiateService(ft, child, svcCache, freshDatasets, freshFiles));
                } else {
                    Object bean = warmCtx.getBean(ft);
                    f.set(test, bean);
                    if (bean instanceof JpaRepository<?, ?> jr) repos.add(jr);
                }
            }
            for (JpaRepository<?, ?> jr : repos) {
                jr.deleteAll();
            }
            Method runMethod = testCls.getDeclaredMethod("run");
            runMethod.setAccessible(true);
            try {
                runMethod.invoke(test);
                System.out.println("Tests run: 1, Failures: 0");
                return Boolean.TRUE;
            } catch (InvocationTargetException ite) {
                Throwable cause = ite.getCause() != null ? ite.getCause() : ite;
                cause.printStackTrace(System.out);
                System.out.println("Tests run: 1, Failures: 1");
                return Boolean.FALSE;
            }
        } catch (FallbackException fe) {
            return null;
        } catch (Throwable t) {
            t.printStackTrace(System.out);
            return null;
        } finally {
            Thread.currentThread().setContextClassLoader(prev);
            if (child != null) {
                try { child.close(); } catch (Throwable ignored) {}
            }
        }
    }
}
"""

LINE_COV_SRC = """import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import org.springframework.asm.*;

/** Bytecode line-hit recorder for com.gitgalaxy.modernized.service.* using spring-core's bundled ASM. */
public class EquivalenceLineCov {
    private static final String PREFIX = "com.gitgalaxy.modernized.service.";
    private static final Object LOCK = new Object();
    private static final List<String> FILES = new ArrayList<>();
    private static final List<Integer> LINES = new ArrayList<>();
    private static final Map<String, Integer> KEY_TO_ID = new HashMap<>();
    private static volatile boolean[] hits = new boolean[4096];
    private static volatile String currentScenario = null;
    private static final Map<String, BitSet> scenarioHits = new LinkedHashMap<>();

    public static void resetAll() {
        synchronized (LOCK) {
            FILES.clear();
            LINES.clear();
            KEY_TO_ID.clear();
            hits = new boolean[4096];
            currentScenario = null;
            scenarioHits.clear();
        }
    }

    public static void resetHits() {
        synchronized (LOCK) {
            Arrays.fill(hits, false);
            currentScenario = null;
            scenarioHits.clear();
        }
    }

    public static void markScenario(String name) {
        currentScenario = name;
        if (name != null) {
            synchronized (LOCK) {
                scenarioHits.computeIfAbsent(name, k -> new BitSet());
            }
        }
    }

    static int register(String file, int line) {
        String key = file + ":" + line;
        synchronized (LOCK) {
            Integer existing = KEY_TO_ID.get(key);
            if (existing != null) return existing;
            int id = FILES.size();
            FILES.add(file);
            LINES.add(line);
            KEY_TO_ID.put(key, id);
            if (id >= hits.length) {
                hits = Arrays.copyOf(hits, hits.length * 2);
            }
            return id;
        }
    }

    public static void hit(int id) {
        boolean[] h = hits;
        if (id >= 0 && id < h.length) {
            h[id] = true;
        }
        String sc = currentScenario;
        if (sc != null) {
            BitSet bs = scenarioHits.get(sc);
            if (bs != null) bs.set(id);
        }
    }

    public static void writeReport(String outPath) throws IOException {
        Map<String, TreeSet<Integer>> inst = new TreeMap<>();
        Map<String, TreeSet<Integer>> hitMap = new TreeMap<>();
        Map<String, Map<String, TreeSet<Integer>>> scMap = new LinkedHashMap<>();
        synchronized (LOCK) {
            boolean[] h = hits;
            for (int i = 0; i < FILES.size(); i++) {
                String f = FILES.get(i);
                int ln = LINES.get(i);
                inst.computeIfAbsent(f, k -> new TreeSet<>()).add(ln);
                if (i < h.length && h[i]) {
                    hitMap.computeIfAbsent(f, k -> new TreeSet<>()).add(ln);
                }
            }
            for (Map.Entry<String, BitSet> e : scenarioHits.entrySet()) {
                Map<String, TreeSet<Integer>> fm = new TreeMap<>();
                BitSet bs = e.getValue();
                for (int i = bs.nextSetBit(0); i >= 0 && i < FILES.size(); i = bs.nextSetBit(i + 1)) {
                    fm.computeIfAbsent(FILES.get(i), k -> new TreeSet<>()).add(LINES.get(i));
                }
                scMap.put(e.getKey(), fm);
            }
        }
        StringBuilder sb = new StringBuilder();
        sb.append("{\\"instrumented\\":");
        appendMap(sb, inst);
        sb.append(",\\"hit\\":");
        appendMap(sb, hitMap);
        sb.append(",\\"scenarios\\":{");
        boolean firstSc = true;
        for (Map.Entry<String, Map<String, TreeSet<Integer>>> e : scMap.entrySet()) {
            if (!firstSc) sb.append(',');
            firstSc = false;
            appendStr(sb, e.getKey());
            sb.append(':');
            appendMap(sb, e.getValue());
        }
        sb.append("}}\\n");
        Path p = Path.of(outPath);
        if (p.getParent() != null) Files.createDirectories(p.getParent());
        Files.writeString(p, sb.toString(), StandardCharsets.UTF_8);
    }

    private static void appendStr(StringBuilder sb, String s) {
        sb.append('"');
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '\\\\' || c == '"') sb.append('\\\\');
            sb.append(c);
        }
        sb.append('"');
    }

    private static void appendMap(StringBuilder sb, Map<String, TreeSet<Integer>> m) {
        sb.append('{');
        boolean first = true;
        for (Map.Entry<String, TreeSet<Integer>> e : m.entrySet()) {
            if (!first) sb.append(',');
            first = false;
            appendStr(sb, e.getKey());
            sb.append(":[");
            boolean fl = true;
            for (int ln : e.getValue()) {
                if (!fl) sb.append(',');
                fl = false;
                sb.append(ln);
            }
            sb.append(']');
        }
        sb.append('}');
    }

    public static URLClassLoader newClassLoader(URL[] urls, ClassLoader parent) {
        return new URLClassLoader(urls, parent) {
            @Override
            protected Class<?> findClass(String name) throws ClassNotFoundException {
                if (!name.startsWith(PREFIX)) {
                    return super.findClass(name);
                }
                String res = name.replace('.', '/') + ".class";
                try (InputStream is = getResourceAsStream(res)) {
                    if (is == null) return super.findClass(name);
                    byte[] raw = is.readAllBytes();
                    byte[] inst = instrument(raw);
                    return defineClass(name, inst, 0, inst.length);
                } catch (IOException e) {
                    throw new ClassNotFoundException(name, e);
                }
            }
        };
    }

    static byte[] instrument(byte[] raw) {
        ClassReader cr = new ClassReader(raw);
        ClassWriter cw = new ClassWriter(cr, ClassWriter.COMPUTE_MAXS);
        cr.accept(new ClassVisitor(Opcodes.ASM9, cw) {
            private String sourceFile = "";

            @Override
            public void visitSource(String source, String debug) {
                this.sourceFile = source != null ? source : "";
                super.visitSource(source, debug);
            }

            @Override
            public MethodVisitor visitMethod(int access, String name, String desc, String sig, String[] ex) {
                MethodVisitor mv = super.visitMethod(access, name, desc, sig, ex);
                if (mv == null || sourceFile.isEmpty()
                        || "<init>".equals(name) || "<clinit>".equals(name)
                        || (access & (Opcodes.ACC_ABSTRACT | Opcodes.ACC_NATIVE)) != 0) {
                    return mv;
                }
                final String sf = sourceFile;
                return new MethodVisitor(Opcodes.ASM9, mv) {
                    private int pendingLine = -1;
                    private int currentLine = -1;

                    // #11780: javac can list a line at the `goto` closing the branch before it, with the line's own
                    // code (an `else if` condition) after that goto. So the line is probed again after any
                    // unconditional transfer: a line may read as hit when it was not, never the reverse.
                    private void rearm() {
                        pendingLine = currentLine;
                    }

                    private void flushProbe() {
                        if (pendingLine >= 0) {
                            int id = register(sf, pendingLine);
                            pendingLine = -1;
                            super.visitLdcInsn(id);
                            super.visitMethodInsn(Opcodes.INVOKESTATIC, "EquivalenceLineCov", "hit", "(I)V", false);
                        }
                    }

                    @Override public void visitLineNumber(int line, Label start) {
                        currentLine = line;
                        pendingLine = line;
                        super.visitLineNumber(line, start);
                    }
                    @Override public void visitInsn(int op) {
                        flushProbe();
                        super.visitInsn(op);
                        if (op == Opcodes.ATHROW || op >= Opcodes.IRETURN && op <= Opcodes.RETURN) rearm();
                    }
                    @Override public void visitIntInsn(int op, int operand) { flushProbe(); super.visitIntInsn(op, operand); }
                    @Override public void visitVarInsn(int op, int var) { flushProbe(); super.visitVarInsn(op, var); }
                    @Override public void visitTypeInsn(int op, String t) {
                        // a frame names an uninitialized object by NEW's offset: the probe goes after the NEW
                        if (op != Opcodes.NEW) flushProbe();
                        super.visitTypeInsn(op, t);
                    }
                    @Override public void visitFieldInsn(int op, String o, String n, String d) { flushProbe(); super.visitFieldInsn(op, o, n, d); }
                    @Override public void visitMethodInsn(int op, String o, String n, String d, boolean itf) { flushProbe(); super.visitMethodInsn(op, o, n, d, itf); }
                    @Override public void visitInvokeDynamicInsn(String n, String d, Handle h, Object... a) { flushProbe(); super.visitInvokeDynamicInsn(n, d, h, a); }
                    @Override public void visitJumpInsn(int op, Label l) {
                        flushProbe();
                        super.visitJumpInsn(op, l);
                        if (op == Opcodes.GOTO) rearm();
                    }
                    @Override public void visitLdcInsn(Object v) { flushProbe(); super.visitLdcInsn(v); }
                    @Override public void visitIincInsn(int v, int inc) { flushProbe(); super.visitIincInsn(v, inc); }
                    @Override public void visitTableSwitchInsn(int min, int max, Label d, Label... l) { flushProbe(); super.visitTableSwitchInsn(min, max, d, l); rearm(); }
                    @Override public void visitLookupSwitchInsn(Label d, int[] k, Label[] l) { flushProbe(); super.visitLookupSwitchInsn(d, k, l); rearm(); }
                    @Override public void visitMultiANewArrayInsn(String d, int n) { flushProbe(); super.visitMultiANewArrayInsn(d, n); }
                };
            }
        }, 0);
        return cw.toByteArray();
    }
}
"""

RUNNER = f"""import org.junit.platform.launcher.core.LauncherDiscoveryRequestBuilder;
import org.junit.platform.launcher.core.LauncherFactory;
import org.junit.platform.launcher.listeners.SummaryGeneratingListener;
import org.junit.platform.launcher.listeners.TestExecutionSummary;
import static org.junit.platform.engine.discovery.DiscoverySelectors.selectClass;

/** --reuse: EquivalenceRunTest without Maven -- the JUnit Platform launcher surefire itself drives, in a fresh JVM.
 *  --session (--one-jvm): the same, once per line on stdin (tab-separated -Dname=value items, replacing the last
 *  run's), each run ended by a {RUN_DONE} line; "quit" or end of input ends the JVM.
 *  --mutant-session: persistent worker across mutants; accepts -Gepoch=<id> and -Gcp=<dir1;dir2> tokens alongside
 *  -Dname=value, reloading classes via an isolated child URLClassLoader whenever -Gepoch changes. */
public class EquivalenceMain {{
    public static void main(String[] args) throws Exception {{
        if (args.length > 0 && args[0].equals("--session")) {{
            session(false);
            return;
        }}
        if (args.length > 0 && args[0].equals("--mutant-session")) {{
            session(true);
            return;
        }}
        System.exit(runOnce(null) ? 0 : 1);
    }}

    static boolean runOnce(ClassLoader loader) throws ClassNotFoundException {{
        SummaryGeneratingListener listener = new SummaryGeneratingListener();
        org.junit.platform.engine.DiscoverySelector sel = loader == null
                ? selectClass("{PKG}.EquivalenceRunTest")
                : selectClass(Class.forName("{PKG}.EquivalenceRunTest", true, loader));
        LauncherFactory.create().execute(LauncherDiscoveryRequestBuilder.request()
                .selectors(sel).build(), listener);
        TestExecutionSummary s = listener.getSummary();
        s.printFailuresTo(new java.io.PrintWriter(System.out, true), 40);
        System.out.println("Tests run: " + s.getTestsFoundCount() + ", Failures: " + s.getTotalFailureCount());
        return s.getTestsSucceededCount() == 1 && s.getTotalFailureCount() == 0;
    }}

    static void clearSpringCaches(ClassLoader dead) {{
        ClassLoader parent = EquivalenceMain.class.getClassLoader();
        try {{
            Class<?> cir = Class.forName("org.springframework.beans.CachedIntrospectionResults", false, parent);
            cir.getMethod("clearClassLoader", ClassLoader.class).invoke(null, dead);
        }} catch (Throwable ignored) {{}}
        try {{
            Class<?> ru = Class.forName("org.springframework.util.ReflectionUtils", false, parent);
            ru.getMethod("clearCache").invoke(null);
        }} catch (Throwable ignored) {{}}
        try {{
            java.beans.Introspector.flushCaches();
        }} catch (Throwable ignored) {{}}
    }}

    static void session(boolean mutantMode) throws Exception {{
        java.io.BufferedReader in = new java.io.BufferedReader(
                new java.io.InputStreamReader(System.in, java.nio.charset.StandardCharsets.UTF_8));
        System.setIn(new java.io.ByteArrayInputStream(new byte[0]));  // the step's stdin is its SYSIN or nothing
        java.util.List<String> set = new java.util.ArrayList<>();
        String curEpoch = null;
        java.net.URLClassLoader curLoader = null;
        String line;
        while ((line = in.readLine()) != null && !line.equals("quit")) {{
            System.setIn(new java.io.ByteArrayInputStream(new byte[0]));  // previous run may have replaced System.in
            for (String k : set) {{
                System.clearProperty(k);
            }}
            set.clear();
            String epoch = null;
            String cp = null;
            String covOut = null;
            for (String kv : line.split("\\t")) {{
                if (kv.isEmpty()) continue;
                if (kv.startsWith("-Gepoch=")) {{
                    epoch = kv.substring(8);
                    continue;
                }}
                if (kv.startsWith("-Gcp=")) {{
                    cp = kv.substring(5);
                    continue;
                }}
                if (kv.startsWith("-Gcov=")) {{
                    covOut = kv.substring(6);
                    continue;
                }}
                int eq = kv.indexOf('=');
                String k = eq < 0 ? kv : kv.substring(0, eq);
                System.setProperty(k, eq < 0 ? "" : kv.substring(eq + 1));
                set.add(k);
            }}
            boolean ok;
            if (mutantMode) {{
                boolean wantCov = covOut != null && !covOut.isEmpty();
                Boolean warmOk = null;
                if (cp != null && !"0".equals(System.getProperty("gitgalaxy.warm.context", "1"))) {{
                    try {{
                        String[] parts = cp.split(java.util.regex.Pattern.quote(java.io.File.pathSeparator));
                        Class<?> wr = Class.forName("EquivalenceWarmRunner");
                        warmOk = (Boolean) wr.getMethod("runOnce", String[].class, boolean.class)
                                .invoke(null, parts, wantCov);
                    }} catch (Throwable ignored) {{
                        warmOk = null;
                    }}
                }}
                if (warmOk != null) {{
                    ok = warmOk.booleanValue();
                }} else {{
                    if (cp != null && (curLoader == null || epoch == null || !epoch.equals(curEpoch))) {{
                        if (curLoader != null) {{
                            clearSpringCaches(curLoader);
                            curLoader.close();
                        }}
                        String[] parts = cp.split(java.util.regex.Pattern.quote(java.io.File.pathSeparator));
                        java.net.URL[] urls = new java.net.URL[parts.length];
                        for (int i = 0; i < parts.length; i++) {{
                            urls[i] = java.nio.file.Path.of(parts[i]).toUri().toURL();
                        }}
                        if (wantCov) {{
                            try {{
                                Class<?> covCls = Class.forName("EquivalenceLineCov");
                                covCls.getMethod("resetAll").invoke(null);
                                curLoader = (java.net.URLClassLoader) covCls
                                        .getMethod("newClassLoader", java.net.URL[].class, ClassLoader.class)
                                        .invoke(null, urls, EquivalenceMain.class.getClassLoader());
                            }} catch (Throwable t) {{
                                curLoader = new java.net.URLClassLoader(urls, EquivalenceMain.class.getClassLoader());
                            }}
                        }} else {{
                            curLoader = new java.net.URLClassLoader(urls, EquivalenceMain.class.getClassLoader());
                        }}
                        curEpoch = epoch;
                    }} else if (wantCov) {{
                        try {{
                            Class.forName("EquivalenceLineCov").getMethod("resetHits").invoke(null);
                        }} catch (Throwable ignored) {{}}
                    }}
                    ClassLoader prev = Thread.currentThread().getContextClassLoader();
                    Thread.currentThread().setContextClassLoader(curLoader);
                    try {{
                        ok = runOnce(curLoader);
                    }} finally {{
                        Thread.currentThread().setContextClassLoader(prev);
                    }}
                }}
                if (wantCov) {{
                    try {{
                        Class.forName("EquivalenceLineCov").getMethod("writeReport", String.class).invoke(null, covOut);
                    }} catch (Throwable ignored) {{}}
                }}
            }} else {{
                ok = runOnce(null);
            }}
            System.out.println();
            System.out.println("{RUN_DONE} " + (ok ? 0 : 1));
            System.out.flush();
        }}
        if (curLoader != null) {{
            clearSpringCaches(curLoader);
            curLoader.close();
        }}
        try {{
            Class.forName("EquivalenceWarmRunner").getMethod("shutdown").invoke(null);
        }} catch (Throwable ignored) {{}}
        System.exit(0);
    }}
}}
"""


def _launcher(classpath: list[str]) -> Path | None:
    """The junit-platform-launcher jar of the platform version the tests run on (surefire resolved it into the
    local repository), or None."""
    import re

    for e in classpath:
        e = e.replace("\\", "/")  # Windows entries are backslash paths
        m = re.search(r"(.*)/junit-platform-engine/([^/]+)/junit-platform-engine-\2\.jar$", e)
        if m:
            jar = (
                Path(m.group(1)) / "junit-platform-launcher" / m.group(2) / f"junit-platform-launcher-{m.group(2)}.jar"
            )
            return jar if jar.is_file() else None
    return None


def _runner(launcher: Path, java_bin: Path, classpath: str, shell: dict[str, str]) -> Path:
    """EquivalenceMain (and EquivalenceLineCov / EquivalenceWarmRunner when Spring is on the classpath), compiled once
    per launcher version and runner source (shared by every mutant's proof)."""
    import hashlib
    import tempfile

    has_spring_asm = "spring-core" in classpath
    has_spring_boot = has_spring_asm and "spring-boot-test" in classpath and "spring-data-jpa" in classpath
    key = hashlib.sha256(
        (
            str(launcher)
            + RUNNER
            + (LINE_COV_SRC if has_spring_asm else "")
            + (WARM_RUNNER_SRC if has_spring_boot else "")
        ).encode()
    ).hexdigest()[:12]
    runner = Path(tempfile.gettempdir()) / f"gitgalaxy-equivalence-runner-{key}"
    if (
        (runner / "EquivalenceMain.class").is_file()
        and (not has_spring_asm or (runner / "EquivalenceLineCov.class").is_file())
        and (not has_spring_boot or (runner / "EquivalenceWarmRunner.class").is_file())
    ):
        return runner
    build = Path(tempfile.mkdtemp(prefix="equivalence-runner-"))
    (build / "EquivalenceMain.java").write_text(RUNNER, encoding="utf-8")
    sources = [str(build / "EquivalenceMain.java")]
    if has_spring_asm:
        (build / "EquivalenceLineCov.java").write_text(LINE_COV_SRC, encoding="utf-8")
        sources.append(str(build / "EquivalenceLineCov.java"))
    if has_spring_boot:
        (build / "EquivalenceWarmRunner.java").write_text(WARM_RUNNER_SRC, encoding="utf-8")
        sources.append(str(build / "EquivalenceWarmRunner.java"))
    try:
        subprocess.run([str(java_bin / "javac"), *JAVAC_JVM_OPTIONS, "-encoding", "UTF-8", "-nowarn", "-d", str(build), "-cp", classpath,  # noqa: S603
                        *sources], env=shell, check=True, capture_output=True,
                       timeout=JAVAC_RUNNER_TIMEOUT)  # fmt: skip
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(build, ignore_errors=True)
        raise RuntimeError(f"javac timed out after {JAVAC_RUNNER_TIMEOUT}s compiling EquivalenceMain") from exc
    try:
        build.rename(runner)  # atomic: a proof running beside this one may have made it first
    except OSError:
        shutil.rmtree(build, ignore_errors=True)
    return runner


def split_argline(argline: str, windows: bool | None = None) -> list[str]:
    """The -D properties of `argline` as argv items (#4939). POSIX mode treats a backslash as an escape, so it strips
    them out of a Windows path (`C:\\work\\in` -> `C:workin`); Windows takes the line as written."""
    return shlex.split(argline, posix=not (os.name == "nt" if windows is None else windows))


def _direct_parts(project: Path, shell: dict[str, str]) -> tuple[Path, str] | None:
    """The JDK bin directory and the classpath (tests, launcher, EquivalenceMain) of a plain-JVM run of this project's
    test, when the build is current (see `_run_direct`); else None."""
    test, snapshot, cp_file = project / TEST_FILE, project / TEST_SOURCE, project / TEST_CLASSPATH
    if not ((project / PRECOMPILED).is_file() and cp_file.is_file() and snapshot.is_file()
            and snapshot.read_bytes() == test.read_bytes()):  # fmt: skip
        return None
    classpath = cp_file.read_text(encoding="utf-8").split(os.pathsep)
    launcher = _launcher(classpath)
    if launcher is None:
        return None
    java_bin = Path(shell["JAVA_HOME"]) / "bin"
    runner = _runner(launcher, java_bin, os.pathsep.join([*classpath, str(launcher)]), shell)
    return java_bin, os.pathsep.join([*classpath, str(launcher), str(runner)])


class JvmSession:
    """--one-jvm: one JVM for all the runs of one proof. EquivalenceMain --session reads a run's -D properties from
    stdin, runs EquivalenceRunTest (a fresh Spring context each: the test class dirties it), and ends the run's
    output with RUN_DONE; the caller compares each run's outputs before sending the next, so --first-difference
    still stops where a fresh-JVM-per-run proof does."""

    def __init__(self, cmd: list[str], cwd: Path, env: dict[str, str]) -> None:
        self.cmd = cmd
        self.proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,  # noqa: S603
                                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", bufsize=1)  # fmt: skip
        self._lines: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def run(self, argline: str, timeout: float, epoch: str | None = None,
            cp: str | None = None, cov: str | None = None) -> subprocess.CompletedProcess[str]:  # fmt: skip
        """One run with the properties of `argline`: the JVM's output for it, and 0 / 1 (124 on a timeout, the JVM
        killed; the JVM's own status if it ended without finishing the run)."""
        assert self.proc.stdin is not None
        tokens: list[str] = []
        if epoch is not None:
            tokens.append(f"-Gepoch={epoch}")
        if cp is not None:
            tokens.append(f"-Gcp={cp}")
        if cov is not None:
            tokens.append(f"-Gcov={cov}")
        tokens.extend(a[2:] for a in split_argline(argline) if a.startswith("-D"))
        props = "\t".join(tokens)
        out: list[str] = []
        deadline = time.monotonic() + timeout
        try:
            self.proc.stdin.write(props + "\n")
            self.proc.stdin.flush()
        except OSError:
            return subprocess.CompletedProcess(self.cmd, 1, "", "the session JVM is gone")
        while True:
            try:
                line = self._lines.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                self.proc.kill()
                return subprocess.CompletedProcess(self.cmd, 124, "".join(out),
                                                   f"java EquivalenceMain --session timed out after {timeout}s")  # fmt: skip
            if line is None:
                return subprocess.CompletedProcess(self.cmd, self.proc.wait() or 1, "".join(out),
                                                   "the session JVM ended before the run finished")  # fmt: skip
            if line.startswith(RUN_DONE):
                return subprocess.CompletedProcess(self.cmd, int(line.split()[-1]), "".join(out), "")
            out.append(line)

    def close(self) -> None:
        try:
            assert self.proc.stdin is not None
            self.proc.stdin.write("quit\n")
            self.proc.stdin.flush()
            self.proc.stdin.close()
            self.proc.wait(timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()
            self.proc.wait()


def start_session(project: Path, env: dict[str, str]) -> JvmSession | None:
    """A session JVM in `env` (its locale and zone are fixed at JVM start) when `_run_direct` could run, else None."""
    shell = dict(os.environ, JAVA_HOME=jtm._jdk(17))
    shell["PATH"] = str(Path(shell["JAVA_HOME"]) / "bin") + os.pathsep + shell["PATH"]
    parts = _direct_parts(project, shell)
    if parts is None:
        return None
    java_bin, full = parts
    cmd = [str(java_bin / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", *JVM_SHORT_RUN_FLAGS.split(),
           *split_argline(jvm_args(env)), "-cp", full, "EquivalenceMain", "--session"]  # fmt: skip
    return JvmSession(cmd, project, shell)


def start_mutant_session(
    project: Path, env: dict[str, str], cwd: Path | None = None
) -> tuple[JvmSession, Path, Path] | None:
    """A cross-mutant session JVM in `env`: framework/test JARs on AppClassLoader; project/mutant classes are loaded per
    mutant through an isolated URLClassLoader (`-Gepoch`, `-Gcp`). Returns `(session, base_classes, test_classes)`."""
    shell = dict(os.environ, JAVA_HOME=jtm._jdk(17))
    shell["PATH"] = str(Path(shell["JAVA_HOME"]) / "bin") + os.pathsep + shell["PATH"]
    parts = _direct_parts(project, shell)
    if parts is None:
        return None
    java_bin, full = parts
    base_classes = (project / "target" / "classes").resolve()
    test_classes = (project / "target" / "test-classes").resolve()
    if not base_classes.is_dir() or not test_classes.is_dir():
        return None
    framework_cp = os.pathsep.join(
        e for e in full.split(os.pathsep) if e and Path(e).resolve() not in (base_classes, test_classes)
    )
    warm_flag = ["-Dgitgalaxy.warm.context=0"] if os.environ.get("GITGALAXY_MUTATION_NO_WARM_CTX") == "1" else []
    cmd = [str(java_bin / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", *JVM_SHORT_RUN_FLAGS.split(),
           *warm_flag, *split_argline(jvm_args(env)), "-cp", framework_cp, "EquivalenceMain", "--mutant-session"]  # fmt: skip
    return JvmSession(cmd, cwd or project, shell), base_classes, test_classes


def _run_direct(project: Path, argline: str, shell: dict[str, str]) -> subprocess.CompletedProcess[str] | None:
    """--reuse: the test in a fresh JVM without Maven, when that is the same run -- the main classes compiled from
    the port, the test classes from this very test source; else None (Maven runs it)."""
    parts = _direct_parts(project, shell)
    if parts is None:
        return None
    java_bin, full = parts
    try:
        return subprocess.run([str(java_bin / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", *split_argline(argline), "-cp", full, "EquivalenceMain"],  # noqa: S603
                              cwd=project, env=shell, capture_output=True, text=True, encoding="utf-8", check=False,
                              timeout=JAVA_DIRECT_TIMEOUT)  # fmt: skip
    except subprocess.TimeoutExpired as exc:
        return subprocess.CompletedProcess(
            args=[str(java_bin / "java"), *split_argline(argline), "-cp", full, "EquivalenceMain"],
            returncode=124,
            stdout=decode_output(exc.stdout),
            stderr=(
                decode_output(exc.stderr) + f"\njava EquivalenceMain timed out after {JAVA_DIRECT_TIMEOUT}s"
            ).lstrip(),
        )


def _surefire_classpath(report: Path, project: Path) -> list[str]:
    """The classpath surefire ran the tests on, from its report (the very `surefire.test.class.path` property)."""
    import xml.etree.ElementTree as ET

    props = {p.get("name"): p.get("value") for p in ET.parse(report).iter("property")}  # noqa: S314
    old = str(report.parents[2])  # the project the report was written in (a --reuse copy moves it)
    return [e.replace(old, str(project)) for e in props["surefire.test.class.path"].split(os.pathsep)]


# #5882: a project's first run went through Maven (its lifecycle and a surefire fork, ~5-10 s a case on top of the
# compile and the run), only to compile the sources and run the test. The dependency classpath depends only on the
# pom, so the first Maven run of a pom records it here, keyed by the pom's bytes (and the JDK); a later project with
# that pom compiles ALL its own sources with javac -- the options and annotation processing the pom's compiler plugin
# uses (JAVAC_OPTIONS: class files byte-identical to Maven's) -- and takes `_run_direct` from its first run. Nothing is
# shared between projects but the classpath. Anything unsure (no record, a jar gone, a resource Maven would filter,
# javac failing) falls back to Maven, which then reports as before. GITGALAXY_EQUIV_MAVEN_ONLY=1: always Maven.
CLASSPATH_CACHE = Path.home() / ".cache" / "gitgalaxy-equivalence" / "classpath"
MAVEN_ONLY_ENV = "GITGALAXY_EQUIV_MAVEN_ONLY"


def _pom_key(project: Path) -> str:
    """The pom's dependency identity: its bytes less the project's own top-level artifactId / name / description (a
    corpus's name: the only difference between two corpora's generated poms), and the JDK. A pom that does not parse
    is keyed by its raw bytes."""
    import xml.etree.ElementTree as ET

    raw = (project / "pom.xml").read_bytes()
    try:
        root = ET.fromstring(raw)  # noqa: S314 -- the generator's own pom
        for child in list(root):
            if child.tag.rsplit("}", 1)[-1] in ("artifactId", "name", "description"):
                root.remove(child)
        raw = ET.tostring(root)
    except ET.ParseError:
        pass
    return hashlib.sha256(raw + jtm._jdk(17).encode()).hexdigest()[:32]


def _save_classpath(project: Path, entries: list[str]) -> None:
    """The dependency jars of `entries` (a surefire classpath of `project`), recorded under the pom's key."""
    jars = [e for e in entries if not e.startswith(str(project))]
    CLASSPATH_CACHE.mkdir(parents=True, exist_ok=True)
    tmp = CLASSPATH_CACHE / f".{_pom_key(project)}.{os.getpid()}"
    tmp.write_text("\n".join(jars) + "\n", encoding="utf-8")
    tmp.replace(CLASSPATH_CACHE / f"{_pom_key(project)}.txt")


def _filtered(resources: Path) -> bool:
    """A resource spring-boot-starter-parent's filtering could change (an @...@ token): only Maven copies it right."""
    return resources.is_dir() and any(f.is_file() and b"@" in f.read_bytes() for f in resources.rglob("*"))


def _javac(args: list[str], env: dict[str, str]) -> bool:
    javac = str(Path(env["JAVA_HOME"]) / "bin" / "javac")
    try:
        return subprocess.run([javac, *JAVAC_JVM_OPTIONS, "-encoding", "UTF-8", *JAVAC_OPTIONS, *args], env=env, capture_output=True, text=True,  # noqa: S603
                              encoding="utf-8", check=False, timeout=JAVAC_PROJECT_TIMEOUT).returncode == 0  # fmt: skip
    except subprocess.TimeoutExpired:
        return False


# #8599: javac of a project's main and test sources (~10 s of a CICS case) is a pure function of the source bytes, the
# classpath jars, the options and the JDK. A build whose inputs all match an earlier one gets that build's class
# files (javac wrote them from the same inputs), so nothing is shared between projects that differ in any byte of
# any source. Off with GITGALAXY_EQUIV_CACHE=off.
CLASS_CACHE_KEEP = 6


def _class_cache_dir(project: Path, jars: list[str], shell: dict[str, str]) -> Path | None:
    import equivalence_cache as ec

    base = ec.root()
    if base is None:
        return None
    h = hashlib.sha256()
    h.update(json.dumps([JAVAC_OPTIONS, JAVAC_JVM_OPTIONS, shell["JAVA_HOME"]]).encode())
    for jar in jars:  # (a jar rewritten in place changes size or time)
        st = Path(jar).stat()
        h.update(f"{jar}\0{st.st_size}\0{st.st_mtime_ns}\0".encode())
    for sub in ("src/main/java", "src/test/java"):
        for f in sorted((project / sub).rglob("*.java")):
            h.update(
                f"{sub}/{f.relative_to(project / sub).as_posix()}\0".encode() + hashlib.sha256(f.read_bytes()).digest()
            )
    return base / "classes" / h.hexdigest()[:32]


def _keep_classes(kept: Path, classes: Path, test_classes: Path) -> None:
    """Record a finished build under `kept`, whole or not at all (a parallel run may be recording the same key)."""
    kept.parent.mkdir(parents=True, exist_ok=True)
    tmp = kept.parent / f".{kept.name}.{os.getpid()}"
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        shutil.copytree(classes, tmp / "classes")
        shutil.copytree(test_classes, tmp / "test-classes")
        (tmp / "DONE").write_text("", encoding="utf-8")
        shutil.rmtree(kept, ignore_errors=True)
        tmp.replace(kept)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)
        return
    done = sorted(kept.parent.glob("*/DONE"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in done[CLASS_CACHE_KEEP:]:
        shutil.rmtree(old.parent, ignore_errors=True)


def _javac_build(project: Path, shell: dict[str, str]) -> bool:
    """#5882: build `project` (main and test classes, resources) with javac on its pom's recorded classpath and mark it
    for `_run_direct`; False (nothing left behind) when Maven must build it."""
    if os.environ.get(MAVEN_ONLY_ENV) or not (project / "pom.xml").is_file():
        return False
    try:
        record = CLASSPATH_CACHE / f"{_pom_key(project)}.txt"
    except OSError:
        return False
    if not record.is_file():
        return False
    jars = [e for e in record.read_text(encoding="utf-8").splitlines() if e]
    main_res, test_res = project / "src/main/resources", project / "src/test/resources"
    if not all(Path(j).exists() for j in jars) or _filtered(main_res) or _filtered(test_res):
        return False
    classes, test_classes = project / "target" / "classes", project / "target" / "test-classes"
    main = sorted(str(f) for f in (project / "src/main/java").rglob("*.java"))
    tests = sorted(str(f) for f in (project / "src/test/java").rglob("*.java"))
    for d in (classes, test_classes):
        shutil.rmtree(d, ignore_errors=True)
    kept = _class_cache_dir(project, jars, shell)
    if kept is not None and (kept / "DONE").is_file():  # #8599: these very inputs were compiled before
        shutil.copytree(kept / "classes", classes)
        shutil.copytree(kept / "test-classes", test_classes)
    else:
        for d in (classes, test_classes):
            d.mkdir(parents=True)
        ok = _javac(["-d", str(classes), "-cp", os.pathsep.join(jars), *main], shell) and _javac(
            ["-d", str(test_classes), "-cp", os.pathsep.join([str(classes), *jars]), *tests], shell
        )
        if not ok:  # Maven builds it from scratch and says why
            for d in (classes, test_classes):
                shutil.rmtree(d, ignore_errors=True)
            return False
        if kept is not None:
            _keep_classes(kept, classes, test_classes)
    for res, dest in ((main_res, classes), (test_res, test_classes)):
        if res.is_dir():
            shutil.copytree(res, dest, dirs_exist_ok=True)
    (project / TEST_CLASSPATH).write_text(os.pathsep.join([str(test_classes), str(classes), *jars]), encoding="utf-8")
    (project / TEST_SOURCE).write_bytes((project / TEST_FILE).read_bytes())
    (project / PRECOMPILED).write_text("", encoding="utf-8")
    return True


def _record_direct(project: Path) -> None:
    """#4910: after the first Maven run of a project built here (main classes compiled, tests passed on surefire's
    classpath), keep that classpath so every later run of it takes `_run_direct` -- a fresh JVM, no Maven/Spring
    start-up. A project without a surefire report just keeps running through Maven."""
    reports = sorted(project.glob("target/surefire-reports/TEST-*.xml"))
    classes = project / "target" / "classes"
    if not reports or not classes.is_dir() or (project / TEST_CLASSPATH).is_file():
        return
    try:
        entries = _surefire_classpath(reports[0], project)
    except (OSError, KeyError, ValueError, SyntaxError):
        return
    (project / TEST_CLASSPATH).write_text(os.pathsep.join(entries), encoding="utf-8")
    (project / PRECOMPILED).write_text("", encoding="utf-8")
    try:
        _save_classpath(project, entries)  # #5882: the next project with this pom builds with javac
    except OSError:  # (no pom, an unwritable cache: the next project just runs Maven)
        pass


def _adopt_precompiled_overlay(project: Path, earlier: Path, overlay: list[str], classes: Path) -> bool:
    """When `PRECOMPILED_OVERLAY_ENV` holds `.class` files already compiled with `JAVAC_OPTIONS` for the mutated
    sources and all other overlay files match `earlier`'s bytes, copy them over `classes` instead of spawning javac."""
    pre_env = os.environ.get(PRECOMPILED_OVERLAY_ENV)
    if not pre_env:
        return False
    pre_dir = Path(pre_env)
    manifest_file = pre_dir / PRECOMPILED_MANIFEST
    if not manifest_file.is_file():
        return False
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if manifest.get("javac_options") != JAVAC_OPTIONS:
        return False
    compiled_srcs: dict[str, str] = manifest.get("sources") or {}
    if not compiled_srcs:
        return False
    earlier_src_root = earlier / project.name / "src/main/java" / PKG_DIR
    cur_src_root = project / "src/main/java" / PKG_DIR
    for rel in overlay:
        cur_src = cur_src_root / rel
        if not cur_src.is_file():
            return False
        if rel in compiled_srcs:
            if hashlib.sha256(cur_src.read_bytes()).hexdigest() != compiled_srcs[rel]:
                return False
        else:
            prev_src = earlier_src_root / rel
            if not prev_src.is_file() or prev_src.read_bytes() != cur_src.read_bytes():
                return False
    compiled_classes = list(pre_dir.rglob("*.class"))
    if not compiled_classes:
        return False
    pkg_classes = classes / PKG_DIR
    for rel in compiled_srcs:
        rel_path = Path(rel)
        cls_dir = pkg_classes / rel_path.parent
        stem = rel_path.stem
        if cls_dir.is_dir():
            (cls_dir / f"{stem}.class").unlink(missing_ok=True)
            for inner in cls_dir.glob(f"{stem}$*.class"):
                inner.unlink(missing_ok=True)
    for cf in compiled_classes:
        dest = classes / cf.relative_to(pre_dir)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cf, dest)
    return True


def _compile_overlay(project: Path, earlier: Path, overlay: list[str], work: Path) -> None:
    """--reuse: compile only the port's files into the copied build (the rest of it is the earlier run's, from the
    same sources), against the classpath the earlier run's tests ran on. A compile error is the Java side failing,
    as Maven's would be."""
    import xml.etree.ElementTree as ET

    reports = sorted(earlier.glob("*/target/surefire-reports/TEST-*.xml"))
    if reports:
        props = {p.get("name"): p.get("value") for p in ET.parse(reports[0]).iter("property")}  # noqa: S314
        old_dir = reports[0].parents[2]
        entries = props["surefire.test.class.path"].split(os.pathsep)
    else:  # #5882: a project `_javac_build` built ran no Maven, so no surefire report; it kept the classpath itself
        recorded = sorted(earlier.glob(f"*/{TEST_CLASSPATH}"))
        if not recorded:
            raise RuntimeError(f"--reuse: {earlier} has no surefire report or recorded classpath to take it from")
        old_dir = recorded[0].parents[1]
        entries = recorded[0].read_text(encoding="utf-8").split(os.pathsep)
    # The earlier run recorded the path it was given; `earlier` may be its resolved spelling (a symlinked scratch dir),
    # so a replace on one spelling alone silently keeps the baseline `target/classes` and no mutant is ever judged.
    # The spelling the entries themselves hold is the one before their first `/target/`.
    olds = {str(old_dir), str(old_dir.resolve())}
    olds |= {e.rsplit("/target/", 1)[0] for e in entries if e.endswith(("/target/classes", "/target/test-classes"))}
    olds = sorted(o for o in olds if o not in ("", os.sep, str(project)))
    olds.sort(key=len, reverse=True)
    for old in olds:
        entries = [e.replace(old, str(project)) for e in entries]
    classpath = os.pathsep.join(e for e in entries if not e.endswith("test-classes"))
    (project / TEST_CLASSPATH).write_text(os.pathsep.join(entries), encoding="utf-8")
    classes = project / "target" / "classes"
    if _adopt_precompiled_overlay(project, earlier, overlay, classes):
        (project / PRECOMPILED).write_text("", encoding="utf-8")
        return
    sources = [str(project / "src/main/java" / PKG_DIR / rel) for rel in overlay]
    env = dict(os.environ, JAVA_HOME=jtm._jdk(17))
    javac = str(Path(env["JAVA_HOME"]) / "bin" / "javac")
    try:
        proc = subprocess.run([javac, *JAVAC_JVM_OPTIONS, "-encoding", "UTF-8", *JAVAC_OPTIONS, "-d", str(classes), "-cp", classpath, *sources],  # noqa: S603
                              env=env, capture_output=True, text=True, encoding="utf-8", check=False,
                              timeout=JAVAC_OVERLAY_TIMEOUT)  # fmt: skip
    except subprocess.TimeoutExpired as exc:
        errors = [f"[ERROR] javac timed out after {JAVAC_OVERLAY_TIMEOUT}s compiling overlay"]
        (work / "maven.log").write_text("\n".join(errors) + "\n", encoding="utf-8")
        raise RuntimeError(f"Java side failed (see {work / 'maven.log'}):\n" + "\n".join(errors)) from exc
    if proc.returncode != 0:
        errors = [f"[ERROR] {x}" for x in proc.stderr.splitlines() if ": error: " in x]
        (work / "maven.log").write_text("\n".join(errors) + "\n" + proc.stderr, encoding="utf-8")
        raise RuntimeError(f"Java side failed (see {work / 'maven.log'}):\n" + "\n".join(errors[:20]))
    (project / PRECOMPILED).write_text("", encoding="utf-8")


def run_maven(project: Path, work: Path, inputs: Path, env: dict[str, str] | None = None, props: str = "",
              session: JvmSession | None = None) -> Path:  # fmt: skip
    """Run EquivalenceRunTest in `env` (#3821; default: `default`), with more system properties `props`; the
    directory it wrote its outputs to. With `session` (--one-jvm) the run is the next one of that JVM."""
    out, datasets = work / "out", work / "datasets"
    for d in (out, datasets):
        d.mkdir(parents=True, exist_ok=True)
    props = f"{jvm_args(env or environment('default'))} {props}".strip()
    shell = dict(os.environ, JAVA_HOME=jtm._jdk(17))
    shell["PATH"] = str(Path(shell["JAVA_HOME"]) / "bin") + os.pathsep + shell["PATH"]
    telemetry_arg = f"-Dcobolrt.telemetry.dump={out / 'RUNTIME-RULES'}" if session is None else ""
    if session is None and os.environ.get("GITGALAXY_TELEMETRY_SITES"):  # #10821: per-call-site counts, opt-in
        telemetry_arg += f" -Dcobolrt.telemetry.sites.dump={out / 'RUNTIME-RULE-SITES'}"
    argline = f"{JVM_SHORT_RUN_FLAGS} -Dequivalence.in={inputs} -Dequivalence.out={out} -Dequivalence.datasets={datasets} {telemetry_arg} {props}".strip()  # fmt: skip
    maven_argline = (
        f"{JVM_UTF8_FLAGS} {argline}"  # #5161: surefire's fork names its charset; an env's own file.encoding follows
    )
    if session is None and not (project / PRECOMPILED).is_file():
        with common.phase("java_javac"):  # #5882: a pom Maven built once before: javac, then the run below is direct
            _javac_build(project, shell)
    with common.phase("java_direct"):  # #5882: a run without Maven (None: Maven runs it, timed below)
        proc = session.run(argline, JAVA_DIRECT_TIMEOUT) if session else _run_direct(project, argline, shell)
    if proc is None:
        skip = ["-Dmaven.main.skip=true"] if (project / PRECOMPILED).is_file() else []  # --reuse: compiled already
        cmd = [mvn_executable(shell), "-q", "-B", "test", *skip, "-Dtest=EquivalenceRunTest", "-Dsurefire.failIfNoSpecifiedTests=false",
               f"-DargLine={maven_argline}"]  # fmt: skip
        try:
            with common.phase("java_maven"):  # #5882
                proc = run_maven_retrying_resolution(
                    cmd, cwd=project, env=maven_utf8_env(shell), check=False, timeout=MAVEN_TEST_TIMEOUT
                )
        except subprocess.TimeoutExpired as exc:
            proc = subprocess.CompletedProcess(
                args=cmd,
                returncode=124,
                stdout=decode_output(exc.stdout),
                stderr=(decode_output(exc.stderr) + f"\nmvn test timed out after {MAVEN_TEST_TIMEOUT}s").lstrip(),
            )
        if proc.returncode == 0 and (project / TEST_FILE).is_file():  # target/test-classes is this source's build
            (project / TEST_SOURCE).write_bytes((project / TEST_FILE).read_bytes())
            _record_direct(project)  # #4910: the later runs of this project skip Maven
    (work / "maven.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
    if proc.returncode != 0:
        tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-60:])
        raise RuntimeError(f"Java side failed (see {work / 'maven.log'}):\n{tail}")
    return out


def run_java(
    case: dict[str, Any], corpus: Path, work: Path, inputs: Path, port: bool = True, port_dir: Path | None = None
) -> dict[str, bytes]:
    """Generate, overlay, run; {dd: output bytes}. `inputs` holds the COBOL side's `<DD>.in`
    fixed-length files -- the very bytes the COBOL program read. `port` False runs the generated
    service as generated (the stub), the baseline the port is measured against."""
    return run_java_environments(case, corpus, work, inputs, [environment("default")], port, port_dir)["default"]


def run_java_environments(
    case: dict[str, Any], corpus: Path, work: Path, inputs: Path, envs: list[dict[str, str]], port: bool = True,
    port_dir: Path | None = None, faults: tuple[tuple[str, ...], ...] = (),
    stop: Callable[[str, dict[str, bytes]], bool] | None = None, entries: tuple[str, ...] = (),
    one_jvm: bool = False,
) -> dict[str, dict[str, bytes]]:  # fmt: skip
    """#3821: the project built once, run in each environment from a fresh work area; {env name: {dd: bytes}}.
    #4023 follow-up: each of `faults` ((name, plan text)) runs once more in the first environment with the
    plan as gitgalaxy.faults.plan, as `fault:<name>` -- its outputs, and ABEND / FAULTS (the faults that fired).
    `stop(name, outputs)` True after a run ends there: the runs not made are missing from the result.
    #4048 follow-up: each of `entries` (entry_names) runs once more in the first environment through that
    method, as `entry:<name>`.
    `one_jvm`: the first environment's runs (it, the faults, the entries) go through one JVM (JvmSession) instead
    of one each; a Db2 / IMS case, and a project that cannot run directly, keep a JVM per run."""
    project = prepare_project(case, corpus, work, equivalence_test(case), port, port_dir)
    probe_test(case, project)
    sessions = _Sessions(project, envs[0]) if one_jvm and not (case.get("db2") or case.get("ims")) else None
    try:
        return _run_all(case, project, work, inputs, envs, faults, stop, entries, sessions)
    finally:
        if sessions:
            sessions.close()


def probe_test(case: dict[str, Any], project: Path) -> None:
    """#11612: rewrite the generated test with the JVM-profile probe, read off the project's own service."""
    java_root = project / "src/main/java"
    if not java_root.is_dir():
        return
    svc = next(java_root.rglob(f"{_service_class(case['program'])}.java"), None)
    if svc is None:
        return
    text = equivalence_test(case, svc.read_text(encoding="utf-8"))
    if text != equivalence_test(case):
        next(project.rglob("EquivalenceRunTest.java")).write_text(text, encoding="utf-8")


class _Sessions:
    """The one session JVM of a proof (--one-jvm), in the first environment. It starts once the project can run
    directly -- after the first run, when that run had to build it through Maven."""

    def __init__(self, project: Path, env: dict[str, str]) -> None:
        self.project, self.env = project, env
        self.session: JvmSession | None = None

    def get(self) -> JvmSession | None:
        if self.session is None:
            self.session = start_session(self.project, self.env)
        return self.session

    def close(self) -> None:
        if self.session:
            self.session.close()


def _run_all(case: dict[str, Any], project: Path, work: Path, inputs: Path, envs: list[dict[str, str]],
             faults: tuple[tuple[str, ...], ...], stop: Callable[[str, dict[str, bytes]], bool] | None,
             entries: tuple[str, ...], sessions: _Sessions | None) -> dict[str, dict[str, bytes]]:  # fmt: skip
    runs: dict[str, dict[str, bytes]] = {}
    for env in envs:
        area = work if len(envs) == 1 else work / f"env-{env['name'].replace('/', '_')}"
        datasets = area / "datasets"
        datasets.mkdir(parents=True, exist_ok=True)
        for dd, spec in case["datasets"].items():  # a sequential input is a file the program opens itself
            if "input" in spec and not spec.get("entity"):
                shutil.copy(inputs / f"{dd}.in", datasets / dd)
        runs[env["name"]] = _run_area(
            case, project, area, inputs, env, session=sessions.get() if sessions and env is envs[0] else None
        )
        if stop and stop(env["name"], runs[env["name"]]):
            return runs
    for name, plan, *rest in faults:
        sql = rest[:1]
        area = work / "faults" / name
        (area / "out").mkdir(parents=True, exist_ok=True)
        (area / "fault.plan").write_text(plan, encoding="ascii")
        (area / "out" / "FAULTS").unlink(missing_ok=True)  # the log appends: a re-run of this area starts afresh
        props = f"-Dgitgalaxy.faults.plan={area / 'fault.plan'} -Dgitgalaxy.faults.log={area / 'out' / 'FAULTS'}"
        if len(rest) > 1 and rest[1]:  # #5561: this run's own PARM (rest[1]), not the case's
            props += f" -Dequivalence.parm={run_parm(rest[1])}"
        step = next((f["mvs_step"] for f in case.get("faults", []) if f["name"] == name and f.get("mvs_step")), None)
        if step is not None:  # this run's own job step, as the COBOL side read it
            props += f" -Dgitgalaxy.mvs.step={step}"
        if len(rest) > 2 and rest[2]:  # #5857: this run's own SYSIN (rest[2]), staged as the COBOL side read it
            sysin = rest[2]
            staged = (sysin if sysin.endswith("\n") else sysin + "\n").encode(common.data_encoding(case))
            (area / "SYSIN.in").write_bytes(staged)
            props += f" -Dequivalence.sysin={area / 'SYSIN.in'}"
        if sql and sql[0]:  # #4173: the run's SQL faults, to the det runtime's DetSql (the same log)
            (area / "sqlfaults.plan").write_text(sql[0] + "\n", encoding="ascii")
            props += (
                f" -Dgitgalaxy.sqlfaults.plan={area / 'sqlfaults.plan'}"
                f" -Dgitgalaxy.sqlfaults.log={area / 'out' / 'FAULTS'}"
            )
        own = {"dli_dir": Path(rest[3])} if len(rest) > 3 and rest[3] else {}  # #6967: this run's own IMS seed
        if len(rest) > 4 and rest[4]:  # #11412: this run's own queue manager (mq.cfg), as the COBOL side read it
            own["mq_cfg"] = rest[4]
        read = _run_area(case, project, area, inputs, envs[0], props, sessions.get() if sessions else None, **own)
        read.setdefault("FAULTS", b"")
        runs[f"fault:{name}"] = read
        if stop and stop(f"fault:{name}", read):
            return runs
    for name in entries:
        area = work / "entries" / name
        (area / "out").mkdir(parents=True, exist_ok=True)
        runs[f"entry:{name}"] = _run_area(
            case, project, area, inputs, envs[0], f"-Dequivalence.entry={name}", sessions.get() if sessions else None
        )
        if stop and stop(f"entry:{name}", runs[f"entry:{name}"]):
            return runs
    return runs


def _run_area(case: dict[str, Any], project: Path, area: Path, inputs: Path, env: dict[str, str],
              props: str = "", session: JvmSession | None = None,
              dli_dir: Path | None = None, mq_cfg: str | None = None) -> dict[str, bytes]:  # fmt: skip
    """One run of the step from a fresh datasets area: {dd: bytes}, RETURN-CODE or ABEND, and FAULTS."""
    datasets = area / "datasets"
    datasets.mkdir(parents=True, exist_ok=True)
    for dd, spec in case["datasets"].items():  # a sequential input is a file the program opens itself
        if "input" in spec and not spec.get("entity"):
            shutil.copy(inputs / f"{dd}.in", datasets / dd)
    sysout = area / "out" / "SYSOUT"  # #4056: what the port DISPLAYs (the generated Sysout appends to it)
    sysout.parent.mkdir(parents=True, exist_ok=True)
    sysout.unlink(missing_ok=True)
    shutil.rmtree(area / "out" / "second", ignore_errors=True)  # #11415: never an earlier run's
    if case.get("db2"):  # the tables as the seed has them, the Db2 repositories on the harness's Db2
        import equivalence_db2

        equivalence_db2.reset(case, Path("."))
        props = f"{props} {equivalence_db2.java_props(case)}"
        if case["db2"].get("compare_sql"):  # #4507: the run's statements as Db2 answered them (EquivalenceDb2Config)
            sqlout = area / "out" / "sqlout.txt"
            sqlout.unlink(missing_ok=True)
            props = f"{props} -Dgitgalaxy.db2.sqllog={sqlout}"
    if case.get("ims"):  # #4893: the databases the COBOL side was given (equivalence_ims.stage), written back here
        dliout = area / "out" / "dli"
        shutil.rmtree(dliout, ignore_errors=True)
        dliout.mkdir(parents=True)
        props = f"{props} -Dgitgalaxy.dli.dir={dli_dir or inputs / 'dli'} -Dgitgalaxy.dli.out={dliout}"
    if (case.get("mq") or {}).get("mode") == "batch":  # #11412 (W11): the step's queue manager, as the oracle's mq.cfg
        import equivalence_mq

        mqdir = area / "out" / "mq"
        shutil.rmtree(mqdir, ignore_errors=True)
        mqdir.mkdir(parents=True)
        (mqdir / "mq.cfg").write_text(mq_cfg or equivalence_mq.cfg(case["mq"], "ascii"), encoding="ascii")
        clock = re.match(r"(\d{4})/(\d\d)/(\d\d) (\d\d):(\d\d):(\d\d)\.(\d\d)", case.get("clock") or "")
        stamp = (
            f" -Dgitgalaxy.mq.date={''.join(clock.group(1, 2, 3))} -Dgitgalaxy.mq.time={''.join(clock.group(4, 5, 6, 7))}"
            if clock
            else ""
        )
        props = f"{props} -Dgitgalaxy.mq.cfg={mqdir / 'mq.cfg'} -Dgitgalaxy.mq.out={mqdir / 'mq.out'}{stamp}"
    mvswait = area / "out" / "mvswait.out"  # #11193: the wait value a CALL 'MVSWAIT' passed (Mvswait.java)
    mvswait.unlink(missing_ok=True)
    props = f"{props} -Dgitgalaxy.mvswait.out={mvswait}"
    if (
        case.get("mvs_step") is not None and "-Dgitgalaxy.mvs.step=" not in props
    ):  # #5856 (A2): the job step whose control blocks DetMvs lays
        props = f"{props} -Dgitgalaxy.mvs.step={case['mvs_step']}"
    if case.get("sysin") is not None and "-Dequivalence.sysin=" not in props:  # #5106: what the COBOL side read
        props = f"{props} -Dequivalence.sysin={inputs / 'SYSIN.in'}"
    out = run_maven(
        project, area, inputs, env, f"{props} -Dgitgalaxy.sysout={sysout} {data_charset_arg(case)}".strip(), session
    )
    outs = {dd: out / f"{dd}.out" for dd, spec in case["datasets"].items() if spec.get("compare")}
    whole = (case.get("forged_job") or {}).get("whole_job") or {}
    kept = (
        [JOB_STEP_CODES, *(job_step_key(s) for s in {**whole.get("writes", {}), **whole.get("defines", {})})]
        if whole
        else []
    )
    for extra in ("RETURN-CODE", "ABEND", "FAULTS", *kept):
        outs[extra] = out / extra
    read = {dd: f.read_bytes() for dd, f in outs.items() if f.is_file()}  # a stub may write nothing
    read["SYSOUT"] = sysout.read_bytes() if sysout.is_file() else b""
    if case.get("db2"):
        read.update(equivalence_db2.outputs(case))
        if case["db2"].get("compare_sql"):
            sqlout = area / "out" / "sqlout.txt"
            read["SQL"] = sqlout.read_bytes() if sqlout.is_file() else b""
    for name in (case.get("ims") or {}).get("compare", []):  # #4893: DetDli.leave's databases
        read[f"IMS {name}"] = equivalence_ims.read_output(area / "out" / "dli" / f"{name}.out")
    chkp = area / "out" / "dli" / "chkp.log"  # #11193: each EXEC DLI CHKP's ID (DetDli.leave)
    if chkp.is_file():
        read["DLI CHKP"] = chkp.read_bytes()
    if (case.get("mq") or {}).get("mode") == "batch":  # #11412 (W11): BatchMq's exit dump
        f = area / "out" / "mq" / "mq.out"
        read["MQ QUEUES"] = f.read_bytes() if f.is_file() else b""
    if mvswait.is_file():
        read["MVSWAIT"] = mvswait.read_bytes()
    for extra in ("RETURN-CODE", "ABEND"):  # a code, not a record: whitespace is not data
        if extra in read:
            read[extra] = read[extra].strip()
    import equivalence  # lazy: it imports this module

    if equivalence.runs_second(case):
        read = equivalence.Outputs(read)
        read.second = read_second(case, out)
    return read
