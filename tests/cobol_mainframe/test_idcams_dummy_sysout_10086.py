"""#10086: an IDCAMS step's DUMMY (or DSN=NULLFILE) and SYSOUT DDs, which name no dataset, on all three surfaces:
the Python model (det/idcams_model.py), its Java twin (cobolrt/job/Idcams.java) and the batch forge.

A REPRO onto a DUMMY output takes every record with no I/O (code 0, register F6); a DUMMY input holds zero records and
a SYSOUT DD is a spool file whose record format and length are JES's (not modelled), so both are refused by name; a DD the deck does not name changes nothing."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from equivalence_idcams_java import _spec, model_lines  # noqa: E402
from javac_server import javac as javac_run  # noqa: E402 -- a javac that stays up
from javac_server import jdk_bin  # noqa: E402

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import idcams_model as M  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402
from gitgalaxy.tools.cobol_to_java.java_target import load_target  # noqa: E402

JOB_RT = ROOT / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt" / "job"
KSDS = "APP.K"
ROWS = [b"0001aaaa", b"0002bbbb"]


def catalog(rows=ROWS, max_len: int = 8) -> dict:
    return {KSDS: M.Cluster(KSDS, True, 4, 0, 8, max_len, list(rows))}


def seq(*records: bytes) -> M.Sequential:
    return M.Sequential(8, list(records))


PATH_DECK = (
    f" DEFINE AIX (NAME(APP.AIX) RELATE({KSDS}) KEYS(4 4) RECORDSIZE(40 40))\n"
    " DEFINE PATH (NAME(APP.PATH) PATHENTRY(APP.AIX))\n"
    f" BLDINDEX INDATASET({KSDS}) OUTDATASET(APP.AIX)\n"
    " REPRO INDATASET(APP.PATH) OUTFILE(NUL)\n"
)
COPY = " REPRO INFILE(IN1) OUTFILE(NUL)\n"

# name: (catalog, DDs, deck)
SCENARIOS: dict[str, tuple[dict, dict, str]] = {
    "dummy-out-sequential": (catalog(), {"IN1": seq(*ROWS), "NUL": M.Dummy()}, COPY),
    "dummy-out-ksds": (catalog(), {"IN1": M.Vsam(KSDS), "NUL": M.Dummy()}, COPY),
    "dummy-out-path": (catalog(), {"NUL": M.Dummy()}, PATH_DECK),
    "dummy-out-then-if": (
        catalog(),
        {"IN1": seq(*ROWS), "NUL": M.Dummy()},
        COPY + f" IF LASTCC = 0 THEN DELETE {KSDS}\n",
    ),
    "unnamed": (catalog([]), {"IN1": seq(*ROWS), "X": M.Dummy(), "P": M.Sysout()}, f" REPRO INFILE(IN1) ODS({KSDS})\n"),
    "empty-source": (catalog(), {"IN1": seq(), "NUL": M.Dummy()}, COPY),
    "variable-source": (catalog(max_len=9), {"IN1": M.Vsam(KSDS), "NUL": M.Dummy()}, COPY),
    "dummy-in-sequential": (catalog(), {"IN1": M.Dummy(), "OUT": seq()}, " REPRO INFILE(IN1) OUTFILE(OUT)\n"),
    "dummy-in-cluster": (catalog([]), {"IN1": M.Dummy()}, f" REPRO INFILE(IN1) OUTDATASET({KSDS})\n"),
    "dummy-both": (catalog(), {"IN1": M.Dummy(), "NUL": M.Dummy()}, COPY),
    "sysout-in": (catalog(), {"IN1": M.Sysout(), "NUL": seq()}, COPY),
    "sysout-out": (catalog(), {"IN1": seq(*ROWS), "NUL": M.Sysout()}, COPY),
}
RUNS = {
    "dummy-out-sequential": "REPRO 2 records: condition code 0",
    "dummy-out-ksds": "REPRO 2 records: condition code 0",
    "dummy-out-path": "REPRO 2 records: condition code 0",
    "dummy-out-then-if": "REPRO 2 records: condition code 0",
    "unnamed": "REPRO 2 records: condition code 0",
}
REFUSALS = {
    "empty-source": "of zero records",
    "variable-source": "variable-length records",
    "dummy-in-sequential": "INFILE(IN1) is a DUMMY DD: the IDCAMS REPRO of zero records",
    "dummy-in-cluster": "INFILE(IN1) is a DUMMY DD",
    "dummy-both": "INFILE(IN1) is a DUMMY DD",
    "sysout-in": "INFILE(IN1) is a SYSOUT DD",
    "sysout-out": "OUTFILE(NUL) is a SYSOUT DD",
}
ASSUME = ("SYSOUT-REPRO",)  # the caller's stated assumption: a REPRO to a SYSOUT DD runs, ASSUMED (register F6)
TWICE = COPY + COPY
SPOOL_SCENARIOS: dict[str, tuple[dict, dict, str]] = {
    "spool-out-sequential": (catalog(), {"IN1": seq(*ROWS), "NUL": M.Sysout()}, COPY),
    "spool-out-ksds": (catalog(), {"IN1": M.Vsam(KSDS), "NUL": M.Sysout()}, COPY),
    "spool-out-twice": (catalog(), {"IN1": seq(*ROWS), "NUL": M.Sysout()}, TWICE),
    "spool-in": (catalog(), {"IN1": M.Sysout(), "NUL": seq()}, COPY),  # a read of a SYSOUT DD stays refused
    "spool-empty-source": (catalog(), {"IN1": seq(), "NUL": M.Sysout()}, COPY),
}


@pytest.mark.parametrize("name", RUNS)
def test_the_model_runs_a_deck_with_a_dd_of_no_dataset(name):
    cat, dds, deck = SCENARIOS[name]
    r = M.run(deck, cat, dds)
    assert r.rc == 0 and RUNS[name] in r.log
    assert set(r.datasets) <= {"IN1"}  # a DUMMY / SYSOUT DD is no dataset of the result
    if name == "dummy-out-then-if":
        assert KSDS not in r.catalog


@pytest.mark.parametrize("name", REFUSALS)
def test_the_model_refuses_by_name(name):
    cat, dds, deck = SCENARIOS[name]
    with pytest.raises(Refused) as e:
        M.run(deck, cat, dds)
    assert REFUSALS[name] in str(e.value)


def test_a_repro_to_sysout_runs_only_as_a_stated_assumption():
    cat, dds, deck = SPOOL_SCENARIOS["spool-out-sequential"]
    with pytest.raises(Refused):
        M.run(deck, cat, dds)  # by default: refused
    r = M.run(deck, cat, dds, ASSUME)
    assert r.rc == 0 and r.datasets["NUL"].records == ROWS and r.datasets["NUL"].lrecl == 8
    assert len(r.assumed) == 1 and r.assumed[0].startswith("ASSUMED SYSOUT-REPRO NUL: 2 records of 8 bytes")
    assert r.assumed[0] in r.log and "REPRO 2 records: condition code 0" in r.log
    assert dds["NUL"] == M.Sysout()  # the caller's DDs are not changed


def test_a_cluster_feeds_the_spool_and_a_second_repro_continues_it():
    cat, dds, deck = SPOOL_SCENARIOS["spool-out-ksds"]
    assert M.run(deck, cat, dds, ASSUME).datasets["NUL"].records == ROWS
    cat, dds, deck = SPOOL_SCENARIOS["spool-out-twice"]
    r = M.run(deck, cat, dds, ASSUME)
    assert r.datasets["NUL"].records == ROWS * 2 and len(r.assumed) == 2


@pytest.mark.parametrize(
    ("name", "named"), [("spool-in", "INFILE(IN1) is a SYSOUT DD"), ("spool-empty-source", "of zero records")]
)
def test_the_assumption_lifts_only_the_sysout_output(name, named):
    cat, dds, deck = SPOOL_SCENARIOS[name]
    with pytest.raises(Refused) as e:
        M.run(deck, cat, dds, ASSUME)
    assert named in str(e.value)


def test_an_unknown_assumption_is_rejected():
    with pytest.raises(ValueError):
        M.run(COPY, catalog(), {}, ("SYSOUT",))


def test_the_java_twin_agrees(tmp_path):
    bin_dir = jdk_bin()
    if bin_dir is None:
        pytest.skip("no JDK")
    src = tmp_path / "src" / "Idcams.java"
    src.parent.mkdir()
    src.write_text((JOB_RT / "Idcams.java").read_text(encoding="utf-8").replace("__PACKAGE__", "p"), encoding="utf-8")
    javac_run(
        [str(bin_dir / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"), str(src)],
        check=True,
    )  # fmt: skip
    spec: list[str] = []
    everything = {**SCENARIOS, **SPOOL_SCENARIOS}
    for name, (cat, dds, deck) in everything.items():
        path = tmp_path / f"{name}.txt"
        path.write_text(deck, encoding="utf-8")
        named = {k: v for k, v in dds.items() if not isinstance(v, (M.Dummy, M.Sysout))}
        lines = _spec(cat, named, path, assume=ASSUME if name in SPOOL_SCENARIOS else ()).splitlines()
        extra = [f"{type(v).__name__.upper()} {k}" for k, v in dds.items() if k not in named]
        spec += [*lines[:-1], *extra, lines[-1]]  # the STEP line stays last
    (tmp_path / "spec").write_text("\n".join(spec) + "\n", encoding="utf-8")
    got = subprocess.run(
        [str(bin_dir / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path / "classes"),
         "p.cobolrt.job.Idcams", str(tmp_path / "spec")],
        check=True,
        capture_output=True,
        timeout=120,
    ).stdout.decode("utf-8")  # fmt: skip
    blocks = got.split("--\n")[1:]
    for name, block in zip(everything, blocks, strict=True):
        cat, dds, deck = everything[name]
        assert block.splitlines() == model_lines(deck, cat, dds, assume=ASSUME if name in SPOOL_SCENARIOS else ()), name


FILE = "jcl/IDC.jcl"
IN = {"dd": "IN1", "dsn": "APP.IN"}
OUT = {"dd": "OUT1", "dsn": "APP.OUT"}


def dummy(dd: str) -> dict:
    return {"dd": dd, "kind": "DUMMY"}


def sysout(dd: str) -> dict:
    return {"dd": dd, "kind": "SYSOUT", "sysout": "A"}


def _forge(deck: str, dds: list[dict]) -> BatchForge:
    steps = [
        {"step": "RUN", "ordinal": 1, "line": 2, "program": "POSTIT"},
        {"step": "IDC", "ordinal": 2, "line": 4, "program": "IDCAMS"},
    ]
    at = {"file": FILE, "ordinal": 2, "proc_step": None}
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "IDCJOB", "steps": steps}]},
        "job_dds": {"facts": [{**at, **d} for d in dds]},
        "job_sysin": {"facts": [{**at, "dd": "SYSIN", "body": deck}]},
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections, "control_members": {}}, "com.gitgalaxy", load_target(None))


def _source(forge: BatchForge, name: str) -> str:
    return next(t for k, t in forge.sources()[("base_pkg", "batch")].items() if k.endswith(name))


def _tasklet(forge: BatchForge) -> str:
    cfg = _source(forge, "JobConfig")
    (line,) = (ln for ln in cfg.splitlines() if any(f'steps.{m}("IDC"' in ln for m in ("copy", "utility", "idcams")))
    return line.strip()


ONE = " REPRO INFILE(IN1) OUTFILE(OUT1)\n"
TWO = ONE + " SET MAXCC = 0\n"


@pytest.mark.parametrize("deck", [ONE, TWO])
def test_a_dummy_output_runs_on_the_model_and_the_tasklet_hands_it_over(deck):
    forge = _forge(deck, [IN, dummy("OUT1")])
    assert 'steps.idcams("IDC"' in _tasklet(forge)
    assert "0 utility steps to port" in forge.audit_line()
    assert 'Dd.dummy("OUT1")' in _source(forge, "JobConfig")
    steps = _source(forge, "JclSteps")
    assert "new Idcams.Dummy()" in steps and "new Idcams.Sysout()" in steps


@pytest.mark.parametrize(
    ("dds", "named"),
    [
        ([dummy("IN1"), OUT], "reads the DUMMY DD IN1"),
        ([dummy("IN1"), dummy("OUT1")], "reads the DUMMY DD IN1"),
        ([sysout("IN1"), OUT], "names the SYSOUT DD IN1"),
        ([IN, sysout("OUT1")], "names the SYSOUT DD OUT1"),
        ([dummy("OUT1")], "names the DD IN1"),
        ([IN, IN, dummy("OUT1")], "reads the concatenation IN1"),
    ],
)
def test_the_one_repro_path_refuses_by_name(dds, named):
    line = _tasklet(_forge(ONE, dds))
    assert 'steps.utility("IDC"' in line and named in line


@pytest.mark.parametrize("dd", [dummy("IN1"), sysout("OUT1")])
def test_a_longer_deck_is_lowered_and_the_model_judges_the_dd_when_it_runs(dd):
    other = OUT if dd["dd"] == "IN1" else IN
    forge = _forge(TWO, [other, dd])
    assert 'steps.idcams("IDC"' in _tasklet(forge)
    assert f'Dd.{"dummy" if dd["kind"] == "DUMMY" else "spool"}("{dd["dd"]}"' in _source(forge, "JobConfig")
