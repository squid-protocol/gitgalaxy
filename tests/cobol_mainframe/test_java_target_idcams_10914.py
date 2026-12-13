"""The hand-written Java target for CardDemo's IDCAMS reload jobs (#10914) against the IDCAMS model, on the real control
cards and the shipped files. The equivalence harness cannot take a hand-written IDCAMS step, so this is the proof:
compared with the model (GnuCOBOL has no IDCAMS), step by step. tests/java_targets/carddemo-job-trantype/README.md."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
for entry in (str(REPO), str(REPO / "tests" / "tools")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from javac_server import javac, jdk_bin  # noqa: E402

from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import idcams_model as idc  # noqa: E402

PORT = REPO / "tests" / "java_targets" / "carddemo-job-trantype" / "port"
PREFIX = "AWS.M2.CARDDEMO."
# job -> RECORDSIZE, KEYS length, KEYS offset, as each job's DEFINE CLUSTER says
JOBS = {"TRANTYPE": (60, 2, 0), "TRANCATG": (60, 6, 0), "DISCGRP": (50, 16, 0), "TCATBALF": (50, 17, 0)}

SERVICE_STUB = "package org.springframework.stereotype;\npublic @interface Service {}\n"
# `job`: the service as it stands. `reload`: the three rules with another job's definition. `define`: DEFINE alone.
DRIVER = """
import com.gitgalaxy.modernized.service.TrantypeJobService;
import com.gitgalaxy.modernized.vsam.KsdsReload;
import com.gitgalaxy.modernized.vsam.RecordStore;
import java.nio.file.Path;

public class Driver {
    public static void main(String[] a) {
        RecordStore store = new RecordStore.InDirectory(Path.of(a[1]));
        KsdsReload reload = new KsdsReload(store);
        var d = new KsdsReload.Definition(a[2], a[3], Integer.parseInt(a[4]), Integer.parseInt(a[5]),
                Integer.parseInt(a[6]));
        try {
            switch (a[0]) {
                case "job" -> {
                    var r = new TrantypeJobService(store).run();
                    System.out.println(r.delete() + " " + r.define() + " " + r.load());
                }
                case "define" -> System.out.println(reload.define(d));
                default -> System.out.println(reload.delete(d) + " " + reload.define(d) + " " + reload.load(d));
            }
        } catch (KsdsReload.Refused e) {
            System.out.println("refused");
        }
    }
}
"""


@pytest.fixture(scope="module")
def classes(tmp_path_factory) -> tuple[Path, Path]:
    """(the JDK's bin, the compiled target and its driver)."""
    bin_dir = jdk_bin()
    if bin_dir is None:
        pytest.skip("no JDK (JDK_17 / JAVA_HOME)")
    work = tmp_path_factory.mktemp("target")
    stub = work / "Service.java"
    stub.write_text(SERVICE_STUB, encoding="utf-8")
    driver = work / "Driver.java"
    driver.write_text(DRIVER, encoding="utf-8")
    sources = [str(p) for p in sorted(PORT.rglob("*.java"))] + [str(stub), str(driver)]
    out = work / "classes"
    javac([str(bin_dir / "javac"), "-encoding", "UTF-8", "-d", str(out), *sources], check=True)
    return bin_dir, out


@pytest.fixture(scope="module")
def estate() -> tuple[Path, object]:
    """(the CardDemo checkout, the harness's job reader)."""
    equivalence_job = pytest.importorskip("equivalence_job")
    from mainframe_corpus import cache_root

    root = cache_root() / "aws-mainframe-modernization-carddemo"
    if not (root / "app" / "jcl").is_dir():
        pytest.skip("the CardDemo corpus is not fetched")
    return root, equivalence_job


def _steps(estate, job: str) -> list[tuple[str, dict]]:
    root, reader = estate
    text = read_source(root / "app" / "jcl" / f"{job}.jcl").text
    steps = reader.jcl_idcams_steps(reader.jcl_utility_steps(text)[3])
    assert len(steps) == 3, "DELETE, DEFINE, REPRO"
    return steps


def _shipped(estate, job: str) -> bytes:
    return (estate[0] / "app" / "data" / "EBCDIC" / f"{PREFIX}{job}.PS").read_bytes()


def _records(data: bytes, length: int) -> list[bytes]:
    return [data[i : i + length] for i in range(0, len(data), length)]


def _model(steps, job: str, source: bytes, catalog: dict) -> tuple[str, bytes | None]:
    """The model's answer over the job's steps: the condition codes (or `refused`) and the cluster's bytes."""
    length = JOBS[job][0]
    codes: list[str] = []
    for deck, dds in steps:
        wired = {
            dd: idc.Sequential(length, _records(source, length)) if dsn == f"{PREFIX}{job}.PS" else idc.Vsam(dsn)
            for dd, dsn in dds.items()
        }
        try:
            result = idc.run(deck, catalog, wired)
        except idc.Refused:
            codes = ["refused"]
            break
        codes.append(str(result.rc))
        catalog = result.catalog
    cluster = catalog.get(f"{PREFIX}{job}.VSAM.KSDS")
    return " ".join(codes), None if cluster is None else b"".join(cluster.records)


def _target(classes, work: Path, mode: str, job: str, source: bytes, stale: bytes | None) -> tuple[str, bytes | None]:
    bin_dir, out = classes
    length, key_length, key_offset = JOBS[job]
    cluster, flat = work / f"{PREFIX}{job}.VSAM.KSDS", work / f"{PREFIX}{job}.PS"
    flat.write_bytes(source)
    if stale is not None:
        cluster.write_bytes(stale)
    run = subprocess.run(  # noqa: S603
        [str(bin_dir / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(out), "Driver",
         mode, str(work), cluster.name, flat.name, str(length), str(key_length), str(key_offset)],
        capture_output=True, encoding="utf-8", check=True,
    )  # fmt: skip
    return run.stdout.strip(), cluster.read_bytes() if cluster.exists() else None


def _cluster(job: str, records: list[bytes]) -> dict:
    length, key_length, key_offset = JOBS[job]
    name = f"{PREFIX}{job}.VSAM.KSDS"
    return {name: idc.Cluster(name, True, key_length, key_offset, length, length, records=records)}


@pytest.mark.parametrize("present", [False, True], ids=["absent", "stale"])
@pytest.mark.parametrize("job", JOBS)
def test_reload_matches_the_model(classes, estate, tmp_path, job, present):
    source = _shipped(estate, job)
    stale = b"\xff" * JOBS[job][0] if present else None
    expected = _model(_steps(estate, job), job, source, _cluster(job, [stale]) if stale else {})
    assert expected == ("0 0 0", source), "the model reloads the shipped file whole"
    mode = "job" if job == "TRANTYPE" else "reload"
    assert _target(classes, tmp_path, mode, job, source, stale) == expected


@pytest.mark.parametrize("fault", ["out-of-order", "duplicate-key", "zero-records"])
def test_a_source_the_model_refuses_is_refused(classes, estate, tmp_path, fault):
    records = _records(_shipped(estate, "TRANTYPE"), JOBS["TRANTYPE"][0])
    source = b"".join(
        {
            "out-of-order": [records[1], records[0], *records[2:]],
            "duplicate-key": [records[0], *records],
            "zero-records": [],
        }[fault]
    )
    expected = _model(_steps(estate, "TRANTYPE"), "TRANTYPE", source, {})
    assert expected == ("refused", b""), "the cluster is left as DEFINE made it"
    assert _target(classes, tmp_path, "job", "TRANTYPE", source, None) == expected


def test_define_of_an_existing_cluster_answers_the_models_code(classes, estate, tmp_path):
    stale = b"\xff" * JOBS["TRANTYPE"][0]
    expected = _model(_steps(estate, "TRANTYPE")[1:2], "TRANTYPE", b"", _cluster("TRANTYPE", [stale]))
    assert expected == ("12", stale)
    assert _target(classes, tmp_path, "define", "TRANTYPE", b"", stale) == expected
