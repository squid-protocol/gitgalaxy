"""#4891: the GENERATED `DatasetResolver` against the GDG answers (`tests/equivalence/jcl/gdg/scenarios.json`).

The answers were written from IBM's publications (`test_jcl_gdg_case.py` holds the engine's model to them). Here the
forge's own `Dd` + `DatasetResolver` Java is compiled and driven over each scenario's steps: `enter`, `allocate`,
`path`, `endStep(dds, abended)`, then `endJob`. Which steps run is the scenario's `given`. Each scenario is one of:

  * agreeing: every generation resolved is the one the answer names, and the catalog afterwards is `catalog_after`;
  * a named refusal (`REFUSED`): the resolver refuses, and what it resolved up to then agrees;
  * not driven (`NOT_DRIVEN`): it turns on something the forged job does not carry, listed with its reason.

The abnormal disposition and GDGBIAS= are also followed from a real scan, through the DB and `galaxy_ir`, to the forge.

What this does not show: the Spring step wrapping (checked here as text only), or the data in a generation.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import test_jcl_forged_job_carddemo as slice1  # noqa: E402
import test_jcl_forged_job_fixture as fixture  # noqa: E402
from scan_server import scan_to_db  # noqa: E402

from gitgalaxy.core import job_flow  # noqa: E402
from gitgalaxy.core.jcl_proc import expand_flow_rows  # noqa: E402
from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir  # noqa: E402
from gitgalaxy.tools.cobol_to_java import cobol_to_java_batch_forge as forge  # noqa: E402

DOC = json.loads(
    (Path(__file__).resolve().parents[1] / "equivalence" / "jcl" / "gdg" / "scenarios.json").read_text("utf-8")
)
TEXT = "\n".join(DOC["flow_jcl"]) + "\n"
BY_ID = {s["id"]: s for s in DOC["scenarios"]}

DEFERRED = "KEEP / UNCATLG: a deferred roll-in or uncatalogued generation"
REFUSED = {
    "new-keep-is-a-deferred-roll-in": DEFERRED,
    "new-uncatlg-is-rejected-and-treated-as-keep": DEFERRED,
    "pass-then-keep-is-a-deferred-roll-in": DEFERRED,
    "pass-then-uncatlg-is-a-deferred-roll-in": DEFERRED,
    "old-uncatlg-of-the-oldest-sms-is-ignored": DEFERRED,
    "old-uncatlg-of-the-oldest-non-sms-leaves-the-group": DEFERRED,
    "delete-whole-group-then-plus-one-keeps-the-anchor": "deleting a whole group",
    "delete-whole-group-before-any-relative-reference-restarts-at-one": "deleting a whole group",
    "wraparound-after-9999-takes-generation-1": "wraparound",
    "after-a-wraparound-zero-is-the-wrapped-generation": "wraparound",
    "gdg-all-reads-newest-first-by-default": "GDG ALL",
    "gdg-all-follows-a-fifo-catalog-entry": "GDG ALL",
    "absolute-name-names-its-own-generation": "absolute name",
}
MESSAGES = {
    DEFERRED: "is not modelled",
    "deleting a whole group": "deletes a whole generation data group",
    "wraparound": "wraps past G9999V00",
    "GDG ALL": "no generation number (GDG ALL)",
    "absolute name": "by its absolute name GnnnnVnn",
}
NOT_DRIVEN_JOBS = {
    **dict.fromkeys(
        ("STPJOB", "STEP2JB", "STPLIM", "STPABN", "PRCSTP"), "GDGBIAS=STEP: the forge refuses the job by name"
    ),
}
NOT_DRIVEN_IDS: dict[str, str] = {}  # every unrefused scenario is driven; restart jobs are refused whole (below)


def _not_driven(sc: dict) -> bool:
    return "restart" in sc or sc["job"] in NOT_DRIVEN_JOBS or sc["id"] in NOT_DRIVEN_IDS


DRIVEN = [sc for sc in DOC["scenarios"] if not _not_driven(sc)]


def _catalog(sc: dict) -> dict:
    return sc["catalog"] if "catalog" in sc else BY_ID[sc["catalog_from"]]["catalog_after"]


def _steps(rows: list[dict], job: str) -> list[tuple[str, list[dict]]]:
    flat = expand_flow_rows(rows, job)
    dds = [r for r in flat if r["kind"] == "DD" and r.get("dsn")]
    out = []
    for step in (r for r in flat if r["kind"] == "STEP"):
        name, proc = step["step_name"], step.get("in_proc")
        inner = name.rsplit(".", 1)[-1] if proc else name
        out.append((name, [d for d in dds if d["step_name"] == inner and d.get("in_proc") == proc]))
    return out


def _script(root: Path) -> str:
    rows = job_flow.jcl_job_flow(TEXT)
    lines = []
    for n, sc in enumerate(DRIVEN):
        lines.append(f"S|{sc['id']}|{root / str(n)}")
        for base, entry in _catalog(sc).items():
            lines.append(f"D|{base}|{entry['limit']}|{bool(entry.get('empty'))}|{bool(entry.get('scratch'))}")
            lines += [f"G|{base}|{g}" for g in entry["generations"]]
        for name, dds in _steps(rows, sc["job"]):
            given = sc["given"].get(name)
            if given is None:
                continue
            lines += [
                "L|"
                + "|".join(
                    d.get(k) or "-" for k in ("dd_name", "dsn", "disp", "disp_normal", "generation", "disp_abnormal")
                )
                for d in dds
            ]
            lines.append(f"E|{name}|{'abend' in given}")
        lines.append("F")
    return "\n".join(lines) + "\n"


DRIVER = """import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

public final class Drive {
    static String or(String s) { return s.equals("-") ? null : s; }

    public static void main(String[] a) throws Exception {
        var in = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        DatasetResolver r = null;
        Path root = null;
        String id = null;
        List<Dd> dds = new ArrayList<>();
        Set<String> bases = new TreeSet<>();
        boolean refused = false;
        long job = 0;
        for (String line; (line = in.readLine()) != null; ) {
            String[] f = line.split("\\\\|");
            switch (f[0]) {
                case "S" -> {
                    id = f[1];
                    root = Path.of(f[2]);
                    r = new DatasetResolver(f[2]);
                    r.enter(++job);
                    bases.clear();
                    dds.clear();
                    refused = false;
                }
                case "D" -> {
                    r.define(f[1], Integer.parseInt(f[2]), f[3].equals("True"), f[4].equals("True"));
                    bases.add(f[1]);
                    Files.createDirectories(root.resolve(f[1]));
                }
                case "G" -> Files.write(root.resolve(f[1]).resolve(
                        String.format("G%04dV00", Integer.parseInt(f[2]))), new byte[0]);
                case "L" -> dds.add(new Dd(f[1], f[2], or(f[3]), or(f[4]), or(f[5])).onAbend(or(f[6])));
                case "E" -> {
                    if (!refused) {
                        try {
                            r.enter(job);
                            r.allocate(dds);
                            for (Dd d : dds) {
                                Path p = r.path(d);  // a program opening the DD resolves it: a flat name too
                                if (d.generation() != null) {
                                    System.out.println(id + "|R|" + f[1] + "." + d.name() + "|" + p.getFileName());
                                }
                            }
                            r.endStep(dds, f[2].equals("True"));
                        } catch (UnsupportedOperationException e) {
                            refused = true;
                            System.out.println(id + "|X|" + e.getMessage());
                        }
                    }
                    dds.clear();
                }
                default -> {
                    r.endJob(job);
                    for (String base : bases) {
                        try (var files = Files.list(root.resolve(base))) {
                            System.out.println(id + "|C|" + base + "|" + String.join(",", files
                                    .map(p -> String.valueOf(Integer.parseInt(p.getFileName().toString().substring(1, 5))))
                                    .sorted(Comparator.comparingInt(Integer::parseInt)).toList()));
                        }
                        Path off = root.resolve("_ROLLEDOFF").resolve(base);  // rolled off, not scratched
                        if (Files.isDirectory(off)) {
                            try (var files = Files.list(off)) {
                                System.out.println(id + "|O|" + base + "|" + String.join(",", files
                                        .map(p -> String.valueOf(Integer.parseInt(p.getFileName().toString().substring(1, 5))))
                                        .sorted(Comparator.comparingInt(Integer::parseInt)).toList()));
                            }
                        }
                    }
                }
            }
        }
    }
}
"""


def _plain_java(name: str) -> str:
    """The forge's own source with only the Spring import lines and annotations taken out."""
    source = forge._RUNTIME[name].replace("{pkg}", "gg").replace("//{GDG_DEFINES}\n", "")
    source = re.sub(r"(?m)^(package|import org\.springframework)[^\n]*\n", "", source)
    return re.sub(r"@Component\n|@Value\([^)]*\) ", "", source)


@pytest.fixture(scope="module")
def driven(tmp_path_factory) -> dict[str, dict]:
    work = tmp_path_factory.mktemp("gdg")
    for name, source in (("Dd", _plain_java("Dd")), ("DatasetResolver", _plain_java("DatasetResolver"))):
        (work / f"{name}.java").write_text(source, encoding="utf-8")
    (work / "Drive.java").write_text(DRIVER, encoding="utf-8")
    javac = ["javac", "-encoding", "UTF-8", "-d", str(work), *map(str, sorted(work.glob("*.java")))]
    subprocess.run(javac, check=True, capture_output=True)
    done = subprocess.run(
        ["java", "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(work), "Drive"],
        input=_script(work / "roots"),
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 0, done.stderr
    out: dict[str, dict] = {sc["id"]: {"resolved": {}, "refused": None, "catalog": {}, "kept_off": {}} for sc in DRIVEN}
    for line in done.stdout.splitlines():
        if "|" not in line:
            continue
        sid, kind, *rest = line.split("|")
        if sid not in out:
            continue
        if kind == "X":
            out[sid]["refused"] = rest[0]
        elif kind == "R":
            out[sid]["resolved"].setdefault(rest[0], []).append(int(rest[1][1:5]))
        elif kind == "O":
            out[sid]["kept_off"][rest[0]] = [int(g) for g in rest[1].split(",") if g]
        else:
            out[sid]["catalog"][rest[0]] = [int(g) for g in rest[1].split(",") if g]
    return out


def test_every_scenario_is_driven_or_listed_with_its_reason():
    assert set(REFUSED) <= {sc["id"] for sc in DRIVEN}
    assert set(NOT_DRIVEN_IDS) <= set(BY_ID)
    assert {sc["id"] for sc in DOC["scenarios"] if "restart" in sc} == {i for i in BY_ID if i.startswith("restart-")}


@fixture.needs_javac
@pytest.mark.skipif(shutil.which("java") is None, reason="no JDK")
def test_the_generated_resolver_matches_the_answers_or_refuses_by_name(driven):
    wrong = []
    for sc in DRIVEN:
        got, sid = driven[sc["id"]], sc["id"]
        expect = {k: v if isinstance(v, list) else [v] for k, v in (sc.get("expect") or {}).items()}
        if sid in REFUSED:
            if MESSAGES[REFUSED[sid]] not in (got["refused"] or ""):
                wrong.append((sid, "not refused", got))
            wrong += [(sid, k, v, expect[k]) for k, v in got["resolved"].items() if v != expect.get(k, v)]
            continue
        after = {base: entry["generations"] for base, entry in sc["catalog_after"].items()}
        catalog = {base: got["catalog"].get(base) for base in after}
        resolved = {k: got["resolved"].get(k) for k in expect}
        if got["refused"] or catalog != after or resolved != expect:
            wrong.append((sid, got["refused"], resolved, expect, catalog, after))
    assert not wrong, "\n".join(map(str, wrong))


@fixture.needs_javac
@pytest.mark.skipif(shutil.which("java") is None, reason="no JDK")
def test_a_rolled_off_generation_has_the_fate_the_answer_names(driven):
    """SCRATCH deletes it, NOSCRATCH keeps it uncatalogued; where an answer names no fate it is not checked."""
    wrong, checked = [], 0
    for sc in DRIVEN:
        if sc["id"] in REFUSED:
            continue
        got = driven[sc["id"]]
        for base, entry in sc["catalog_after"].items():
            fate = entry.get("rolled_off", {})
            checked += bool(fate)
            scratched, recataloged = fate.get("scratched", []), fate.get("recataloged", [])
            if fate and got["kept_off"].get(base, []) != recataloged:  # silent answers (no SCRATCH given) name no fate
                wrong.append((sc["id"], base, "set aside", got["kept_off"].get(base), recataloged))
            if set(scratched) & set(got["catalog"].get(base, []) + got["kept_off"].get(base, [])):
                wrong.append((sc["id"], base, "scratched generation still on disk", scratched))
    assert not wrong, "\n".join(map(str, wrong))
    assert checked >= 3  # limit-roll-off-(no)scratch, empty-roll-off-scratch (step-bias ones are refused whole)


def test_a_define_gdg_deck_gives_the_limit_and_roll_off_options():
    deck = """  DEFINE GENERATIONDATAGROUP -                                          00010000
    (NAME(A.B.BKUP) -
     LIMIT(5) -
     SCRATCH -
    )
  /* NEXT */
  DEF GDG (NAME(A.C) LIM(3) EMPTY)
  DEFINE CLUSTER (NAME(A.D))
"""
    assert forge._gdg_defines(deck) == [("A.B.BKUP", 5, False, True), ("A.C", 3, True, False)]


@pytest.mark.parametrize(
    ("dd", "wrapped"),
    [
        ({"dsn": "A.B", "generation": "+1", "disp_normal": "CATLG"}, True),
        ({"dsn": "A.B", "generation": None, "disp_normal": "DELETE"}, True),  # a whole group
        ({"dsn": "A.C", "generation": None, "disp_normal": "DELETE"}, False),
        ({"dsn": "A.C", "generation": None, "disp_normal": "CATLG"}, False),
        ({"dsn": "A.B", "generation": "0", "disp_normal": None}, False),  # a read changes no catalog entry
        ({"dsn": "A.B", "generation": "-1", "disp_normal": "DELETE"}, True),
    ],
)
def test_a_step_naming_a_generation_has_its_dispositions_applied(dd, wrapped):
    built = SimpleNamespace(_const=str, _run_tasklet=lambda *_: "steps.program()", gdg_bases={"A.B"})
    built._changes_catalog = lambda d: forge.BatchForge._changes_catalog(built, d)
    tasklet = forge.BatchForge._tasklet(built, None, SimpleNamespace(name="S", dds=[dd]))
    assert tasklet == ("steps.dropping(steps.program(), DDS_S)" if wrapped else "steps.program()")


@pytest.fixture(scope="module")
def forged(tmp_path_factory):
    """The answers' jobs, scanned and forged: DISP's third subparameter and GDGBIAS= as the DB carries them."""
    tmp = tmp_path_factory.mktemp("gdgscan")
    (tmp / "repo" / "jcl").mkdir(parents=True)
    (tmp / "repo" / "jcl" / "GDG.jcl").write_text(TEXT, encoding="utf-8")
    ir = load_galaxy_ir(scan_to_db(tmp / "repo", tmp / "scan"))
    sections = {"job_steps": {"facts": ir.job_steps()}, "job_dds": {"facts": ir.job_dds()}}
    built = slice1.forge_mod.BatchForge({}, {"sections": sections}, "com.gitgalaxy", slice1.load_target(None))
    return {j.job: j for j in built.jobs}


def test_the_abnormal_disposition_reaches_the_forged_dd(forged):
    dds = forge.BatchForge._dds(forged["ABNJOB"].steps[0])
    assert 'new Dd("EOUT", "PAY.GDG", "NEW", "CATLG", "+1").onAbend("DELETE")' in dds
    assert "onAbend" not in forge.BatchForge._dds(forged["ABNJOB"].steps[1])  # FOUT codes none


def test_a_step_restart_is_taken_and_a_checkpoint_restart_with_a_gdg_is_refused(forged):
    """Step restart names generations by their present numbers (JCL Reference p. 431), as the forged job does from the
    catalog it finds; a checkpoint restart keeps the numbers of the run that made them (p. 432), which it cannot."""
    restarts = {sc["job"] for sc in DOC["scenarios"] if sc.get("restart")}
    assert restarts == {"RSTEP", "RSTEPN", "RSTAR", "RCHK", "RCHKEP"}
    for job in ("RSTEP", "RSTEPN", "RSTAR"):
        assert not any("RESTART=" in (st.job_refused or "") for st in forged[job].steps), job
    assert [st.jcl for st in forged["RSTEP"].steps][0] == "STEP3"
    for job in ("RCHK", "RCHKEP"):
        assert all("RESTART=" in (st.job_refused or "") for st in forged[job].steps), job


def test_a_gdgbias_step_job_is_refused_by_name(forged):
    for job in ("STPJOB", "STEP2JB", "STPLIM", "STPABN", "PRCSTP"):
        assert all("GDGBIAS=STEP" in (st.job_refused or "") for st in forged[job].steps), job
    assert not any("GDGBIAS" in (st.job_refused or "") for st in forged["ABNJOB"].steps)


def test_a_symbolic_abnormal_disposition_is_kept_not_read_as_none_coded():
    jcl = "//J JOB 1\n//S EXEC PGM=P\n//D DD DSN=A.B,DISP=(NEW,CATLG,&END)\n"
    assert [r.get("disp_abnormal") for r in job_flow.jcl_job_flow(jcl) if r["kind"] == "DD"] == ["&END"]


@pytest.mark.parametrize("word", ["DELETE", "UNCATLG"])
def test_an_abnormal_delete_of_a_generation_wraps_the_step(word):
    built = SimpleNamespace(gdg_bases={"A.B"})
    dd = {"dsn": "A.B", "generation": "0", "disp_normal": "KEEP", "disp_abnormal": word}
    assert forge.BatchForge._changes_catalog(built, dd)
