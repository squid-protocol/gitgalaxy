"""#4268: an IEBGENER / ICEGENER step of a generated JCL job runs as a copy only while its SYSIN is DUMMY or empty
(`dfsort.iebgener`, proven against GnuCOBOL in test_dfsort_4268.py); a control statement or a SYSIN dataset is refused by
name through `steps.utility`, never copied as if it were a plain copy.
#10086: a DUMMY / NULLFILE SYSUT1 is a copy too (it leaves SYSUT2 empty, IBM Support node 668887; with DISP=MOD
the tasklet appends nothing, run in test_jcl_forged_dataflow_4891.py)."""

import json

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.java_target import load_target

FILE = "jcl/GEN.jcl"


def _forge(program: str, decks: list[dict], dds: list[dict]) -> BatchForge:
    steps = [
        {"step": "RUN", "ordinal": 1, "line": 2, "program": "POSTIT"},
        {"step": "GEN", "ordinal": 2, "line": 4, "program": program},
    ]
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "GENJOB", "steps": steps}]},
        "job_dds": {"facts": [{"file": FILE, "ordinal": 2, "proc_step": None, **d} for d in dds]},
        "job_sysin": {"facts": [{"file": FILE, "ordinal": 2, "proc_step": None, "dd": "SYSIN", **d} for d in decks]},
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _gen_tasklet(forge: BatchForge) -> str:
    (src,) = forge.sources().values()
    (cfg,) = (t for k, t in src.items() if k.endswith("JobConfig"))
    (line,) = (ln for ln in cfg.splitlines() if 'steps.copy("GEN"' in ln or 'steps.utility("GEN"' in ln)
    return line.strip()


@pytest.mark.parametrize("program", ["IEBGENER", "ICEGENER"])
@pytest.mark.parametrize("decks", [[], [{"body": ""}], [{"body": "* a comment line\n"}]])
def test_a_step_with_no_control_statement_is_a_copy(program, decks):
    assert _gen_tasklet(_forge(program, decks, [])).startswith('.tasklet(steps.copy("GEN"')


@pytest.mark.parametrize(
    "card", ["GENERATE MAXFLDS=1", "RECORD FIELD=(80,1,,1)", "MEMBER NAME=X", "EXITS INHDR=A", "LABELS DATA=NO"]
)
def test_a_control_statement_is_refused_by_name(card):
    line = _gen_tasklet(_forge("IEBGENER", [{"body": f" {card}\n"}], []))
    assert 'steps.utility("GEN"' in line and f"the IEBGENER {card.split()[0]} statement" in line


def test_a_sysin_dataset_is_refused_not_copied():
    line = _gen_tasklet(_forge("IEBGENER", [], [{"dd": "SYSIN", "dsn": "APP.CTL(GEN)"}]))
    assert 'steps.utility("GEN"' in line and "its SYSIN is a dataset of control statements" in line


_DUMMY_IN = {"dd": "SYSUT1", "kind": "DUMMY"}
_OUT = {"dd": "SYSUT2", "dsn": "APP.OUT", "disp": "OLD"}


@pytest.mark.parametrize("program", ["IEBGENER", "ICEGENER"])
@pytest.mark.parametrize(
    "sysut2",
    [
        _OUT,
        {"dd": "SYSUT2", "dsn": "APP.OUT", "disp": "NEW"},
        {"dd": "SYSUT2", "dsn": "APP.OUT", "disp": "SHR"},
        {"dd": "SYSUT2", "dsn": "&&T", "disp": "NEW"},
        {"dd": "SYSUT2", "kind": "TEMP"},
        {"dd": "SYSUT2", "kind": "DUMMY"},
        {"dd": "SYSUT2", "kind": "SYSOUT", "sysout": "A"},
    ],
)
def test_a_dummy_sysut1_is_a_copy_that_empties_sysut2(program, sysut2):
    line = _gen_tasklet(_forge(program, [], [_DUMMY_IN, sysut2]))
    assert 'steps.copy("GEN"' in line and 'steps.utility("GEN"' not in line


_DATA_IN = {"dd": "SYSUT1", "dsn": "APP.IN", "disp": "SHR"}


@pytest.mark.parametrize("program", ["IEBGENER", "ICEGENER"])
@pytest.mark.parametrize("refs", [None, ["*.OUTSTEP.OUTDD"]])
def test_a_dataset_copied_to_a_sysout_sysut2_is_a_copy_onto_a_spool(program, refs):
    """#10086: IEBGENER to SYSOUT is a plain copy; the DD is the job's spool (`Dd.spool`), not a refused utility."""
    sysut2 = {"dd": "SYSUT2", "kind": "SYSOUT", "sysout": "A", **({"output_refs": refs} if refs else {})}
    forge = _forge(program, [], [_DATA_IN, sysut2])
    line = _gen_tasklet(forge)
    assert 'steps.copy("GEN"' in line and 'steps.utility("GEN"' not in line
    (src,) = forge.sources().values()
    cfg = next(t for k, t in src.items() if k.endswith("JobConfig"))
    want = f'Dd.spool("SYSUT2", "A", {json.dumps(",".join(refs)) if refs else "null"})'
    assert want in cfg


@pytest.mark.parametrize("dsn", ["APP.OUT", "&&T"])
def test_a_dummy_sysut1_onto_a_mod_sysut2_is_a_copy(dsn):
    line = _gen_tasklet(_forge("IEBGENER", [], [_DUMMY_IN, {"dd": "SYSUT2", "dsn": dsn, "disp": "MOD"}]))
    assert 'steps.copy("GEN"' in line and 'steps.utility("GEN"' not in line


@pytest.mark.parametrize("sysut1", [[], [{"dd": "SYSUT1", "kind": "TEMP"}], [_DUMMY_IN, _DUMMY_IN]])
def test_any_other_sysut1_without_a_dataset_is_refused(sysut1):
    line = _gen_tasklet(_forge("IEBGENER", [], [*sysut1, _OUT]))
    assert 'steps.utility("GEN"' in line and "so SYSUT2 would be left as it was" in line


def test_a_dummy_sysut1_with_control_statements_is_still_refused():
    line = _gen_tasklet(_forge("IEBGENER", [{"body": " GENERATE MAXFLDS=1\n"}], [_DUMMY_IN, _OUT]))
    assert 'steps.utility("GEN"' in line and "the IEBGENER GENERATE statement" in line


def test_a_refused_step_counts_as_a_utility_step_to_port():
    f = _forge("IEBGENER", [{"body": " GENERATE MAXFLDS=1\n"}], [])
    assert "1 utility steps to port" in f.audit_line()
    assert "0 utility steps to port" in _forge("IEBGENER", [], []).audit_line()
