"""#8888 S4: a Db2 table handed from step to step of a job case, and what the hand-over refuses."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(ROOT))

import equivalence_job as ej  # noqa: E402
import equivalence_job_db2 as job_db2  # noqa: E402

CYCLE = json.loads((ROOT / "tests/equivalence/jobs/carddemo-job-s4-transaction-types.json").read_text(encoding="utf-8"))
T = "DB2 CARDDEMO.TRANSACTION_TYPE"
C = "DB2 CARDDEMO.TRANSACTION_TYPE_CATEGORY"
DUMP = b"K|D\n[01]|[PURCHASE]\n[02]|[O'NEIL  ]\n[03]|NULL\n"


def _check(job):
    def load(case):
        return json.loads((ROOT / "tests/equivalence" / case / "case.json").read_text(encoding="utf-8"))

    ej.check_job(job, ej.load_steps(job, load))


def _step(job, case):
    return next(s for s in job["steps"] if s["case"] == case)


# the cluster TRANTYPE.jcl names for its DD: read from the corpus when the case runs (`read_dd_wiring`), which CI has not
_step(CYCLE, "carddemo-trantype-idcams")["idcams"]["dds"]["TTYPVSAM"]["cluster"] = "AWS.M2.CARDDEMO.TRANTYPE.VSAM.KSDS"


def test_the_transaction_type_cycle_passes_the_job_rules():
    _check(CYCLE)


def _unfeed(job):
    del _step(job, "carddemo-cotrtlic")["feeds"]


def _unfeed_the_unload(job):
    del _step(job, "tranextr")["feeds"][T]


def _unfeed_a_table_the_task_did_not_change(job):
    del _step(job, "tranextr")["feeds"][C]


def _skip_the_task(job):
    _step(job, "tranextr")["feeds"][T]["step"] = "carddemo-cobtupdt"


def _a_table_nobody_left(job):
    _step(job, "carddemo-cotrtlic")["feeds"][C] = {"step": "carddemo-cobtupdt", "dd": C}


def _another_table(job):
    _step(job, "carddemo-cotrtlic")["feeds"][T]["dd"] = C


def _a_table_the_case_lacks(job):
    _step(job, "carddemo-cotrtlic")["feeds"]["DB2 X.Y"] = {"step": "carddemo-cobtupdt", "dd": "DB2 X.Y"}


def _no_job(job):
    del _step(job, "carddemo-cobtupdt")["job"]


def _unload_without_its_job(job):
    del _step(job, "tranextr")["job"]


def _unload_fed_a_file(job):
    _step(job, "tranextr")["feeds"]["SYSREC00"] = {"step": "carddemo-cobtupdt", "dd": "SYSOUT"}


def _not_a_cycle(job):
    del job["cycle"]


def _another_record_length(job):
    _step(job, "tranextr")["dsntiaul"]["leaves"] = {"AWS.M2.CARDDEMO.TRANTYPE.PS": 80}


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (_unfeed, "the case's seed is not it"),  # it would silently go back to the shipped rows
        (_unfeed_the_unload, "the case's seed is not it"),
        (_unfeed_a_table_the_task_did_not_change, "the case's seed is not it"),
        (_skip_the_task, "last left by carddemo-cotrtupc"),
        (_a_table_nobody_left, "last left by None"),
        (_another_table, "feed DB2 CARDDEMO.TRANSACTION_TYPE is"),
        (_a_table_the_case_lacks, "X.Y was last left by None"),
        (_no_job, "db2 step is not modelled"),
        (_unload_without_its_job, "names its JCL job"),
        (_unload_fed_a_file, "Db2 tables only"),
        (_not_a_cycle, "only step"),
        (_another_record_length, "record length"),
    ],
)
def test_a_broken_hand_over_is_refused(change, why):
    job = copy.deepcopy(CYCLE)
    change(job)
    with pytest.raises(ej.Unsupported, match=why):
        _check(job)


def test_a_restart_is_refused():
    with pytest.raises(ej.Unsupported, match="restart is not modelled"):
        job_db2.check({**CYCLE, "restart": {"step": "tranextr"}}, {})


def test_a_dump_becomes_the_insert_that_puts_its_rows_back():
    (sql,) = job_db2.inserts("S.T", DUMP, "X.S_T")
    assert sql == "INSERT INTO X.S_T (K, D) VALUES\n('01', 'PURCHASE'),\n('02', 'O''NEIL  '),\n('03', NULL)"
    assert job_db2.inserts("S.T", b"K|D\n", "X.S_T") == []  # an empty table stays empty


def test_many_rows_are_split_over_statements_and_none_is_lost():
    rows = [f"[{k:05d}]|[{'x' * 40}]" for k in range(3000)]
    made = job_db2.inserts("S.T", ("K|D\n" + "\n".join(rows) + "\n").encode(), "X.S_T")
    assert len(made) > 1 and max(map(len, made)) < 2 * job_db2.ROWS_TEXT
    assert [k for sql in made for k in re.findall(r"\('(\d{5})'", sql)] == [f"{k:05d}" for k in range(3000)]


def test_a_row_that_does_not_split_is_refused():
    with pytest.raises(ej.Unsupported, match="does not split"):
        job_db2.inserts("S.T", b"K|D\n[01]|[a]|[b]\n", "X.S_T")


def test_the_fed_rows_stand_where_the_seeds_did():
    seed = ["INSERT INTO S.T VALUES (1)", "INSERT INTO s.t VALUES (2)", "INSERT INTO S.CHILD VALUES (1)"]
    assert job_db2.seeded(seed, {"S.T": ["NEW"]}) == ["NEW", seed[2]]  # none of the shipped rows, parents first
    assert job_db2.seeded(seed[2:], {"S.T": ["NEW"]}) == ["NEW", seed[2]]
    assert job_db2.seeded(seed, {"S.T": []}) == seed[2:]


@pytest.fixture
def run(tmp_path, monkeypatch):
    """hand_over with no Db2: `back` is what the tables hold once loaded."""

    sent: list[str] = []

    def go(
        feeds, back=DUMP, seed="INSERT INTO S.T VALUES ('09','X');", identity=False, load=None, start=2, name="seed.sql"
    ):
        db2 = job_db2.equivalence_db2
        sent.clear()
        monkeypatch.setattr(db2, "_clp", lambda script, check=True: (sent.append(script), f"START={start}\n"))
        monkeypatch.setattr(db2, "hold_lock", lambda: None)
        monkeypatch.setattr(db2, "create", lambda case, corpus: None)
        monkeypatch.setattr(db2, "columns", lambda table: ["K", "D"])
        monkeypatch.setattr(db2, "_load_meta", lambda tables: None)
        monkeypatch.setattr(db2, "_META", {("S", "T"): [("K", identity), ("D", False)]})
        monkeypatch.setattr(db2, "reset", load or (lambda case, corpus: None))
        monkeypatch.setattr(db2, "dumps", lambda case, tables: dict.fromkeys(tables, back))
        (tmp_path / name).write_text(seed)
        case = {"name": "x", "db2": {"seed": str(tmp_path / name), "compare": ["S.T"]}}
        step = {"case": "b", "feeds": feeds}
        return job_db2.hand_over(case, step, {"a": {"DB2 S.T": DUMP}}, tmp_path, tmp_path / "feeds" / "2-b")

    go.sent = sent
    return go


FED = {"DB2 S.T": {"step": "a", "dd": "DB2 S.T"}}


def test_the_next_step_is_seeded_with_what_the_last_left(run):
    case, said = run(FED)
    seed = Path(case["db2"]["seed"]).read_text()
    assert seed == "INSERT INTO S.T (K, D) SELECT K, D FROM GGHAND.S_T;\n"  # and none of the shipped rows
    assert "CREATE TABLE GGHAND.S_T LIKE S.T" in run.sent[-1] and "'O''NEIL  '" in run.sent[-1]
    assert said == {"DB2 S.T": "a.DB2 S.T (3 rows)"}


def test_a_table_whose_counter_has_not_moved_is_handed_on(run):
    """Every number is below START WITH: INSERTs wrote them all, so a fresh table's counter is the right one."""
    assert run(FED, identity=True, start=4)[1] == {"DB2 S.T": "a.DB2 S.T (3 rows)"}


def test_a_jobs_inserts_are_a_seed(run):
    """GenApp's cases are seeded by the JCL itself, install symbols in it: only its INSERTs are kept, the fed ones replaced."""
    seed = "SET CURRENT SQLID='ME' ;\nCREATE TABLE S.T (K INT);\nINSERT INTO S.T VALUES ('09','X');\nINSERT INTO S.U VALUES (1);"
    case, _ = run(FED, seed=f"//J JOB 1\n//SYSIN DD *\n{seed}\n/*\n", name="seed.jcl")
    made = Path(case["db2"]["seed"]).read_text()
    assert made == "INSERT INTO S.T (K, D) SELECT K, D FROM GGHAND.S_T;\nINSERT INTO S.U VALUES (1);\n"


def test_a_table_the_seed_does_not_fill_and_the_case_does_not_name_is_not_fed(run):
    """A seed can fill a table the case does not compare (Example Health's PATIENT): only the seed's text shows it."""
    other = {"DB2 X.Y": {"step": "a", "dd": "DB2 X.Y"}}
    with pytest.raises(ej.Unsupported, match="starts with no table X.Y"):
        run(FED | other)


def test_a_date_reads_the_same_in_either_form():
    """The batch side's dump and the online side's write a DATE differently; another date is still another date."""
    us, iso = b"K|D\n[1]|[02/07/2005]\n", b"K|D\n[1]|[2005-02-07]\n"
    same = [job_db2._same_dates(job_db2._rows(d)) for d in (us, iso, b"K|D\n[1]|[07/02/2005]\n")]
    assert same[0] == same[1] != same[2]


def _refuses_load(case, corpus):
    raise RuntimeError("SQL0530N")


@pytest.mark.parametrize(
    ("feeds", "how", "why"),
    [
        (FED, {"back": DUMP.replace(b"O'NEIL  ", b"O'NEIL")}, "does not come back"),  # a lost trailing blank is seen
        (FED, {"back": DUMP.replace(b"\n[03]|NULL", b"")}, "does not come back"),
        (FED, {"identity": True}, "identity column K has given out numbers"),  # START WITH 2, and 02 and 03 are there
        (FED, {"load": _refuses_load}, "do not load: SQL0530N"),
        ({}, {}, "its seed fills S.T"),
        ({"DB2 S.T": {"step": "z", "dd": "DB2 S.T"}}, {}, "z left no DB2 S.T"),
    ],
)
def test_what_cannot_be_handed_on_is_refused(run, feeds, how, why):
    with pytest.raises(ej.Unsupported, match=why):
        run(feeds, **how)


# ---- CBSA: a DSNTEP2 job as a cycle's step ---------------------------------------------------------------------------
ACCOUNTS = json.loads((ROOT / "tests/equivalence/jobs/cbsa-job-s4-accounts.json").read_text(encoding="utf-8"))
A = "DB2 IBMUSER.ACCOUNT"


def test_the_account_cycle_passes_the_job_rules():
    _check(ACCOUNTS)


def _report_unfed(job):
    del _step(job, "btchsql")["feeds"]


def _report_skips_the_task(job):
    _step(job, "btchsql")["feeds"][A]["step"] = "cbsa-bankdata"


def _report_without_its_job(job):
    del _step(job, "btchsql")["job"]


def _report_fed_a_file(job):
    _step(job, "btchsql")["feeds"]["SYSIN"] = {"step": "cbsa-bankdata", "dd": "VSAM"}


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (_report_unfed, "the case's seed is not it"),
        (_report_skips_the_task, "last left by cbsa-bnk1cra"),
        (_report_without_its_job, "names its JCL job"),
        (_report_fed_a_file, "Db2 tables only"),
        (_not_a_cycle, "only step"),
    ],
)
def test_a_report_job_that_would_not_read_the_tasks_rows_is_refused(change, why):
    job = copy.deepcopy(ACCOUNTS)
    change(job)
    with pytest.raises(ej.Unsupported, match=why):
        _check(job)


# ---- GenApp, Example Health: a DSNTIAD job as a cycle's first step ------------------------------------------------------
SCHEMA = json.loads((ROOT / "tests/equivalence/jobs/genapp-job-s4-db2.json").read_text(encoding="utf-8"))
P = "DB2 GENASA1.POLICY"


@pytest.mark.parametrize("name", ["genapp-job-s4-db2", "hcaz-job-s4-patient", "hcaz-job-s4-patient-db1s"])
def test_the_one_way_cycles_pass_the_job_rules(name):
    _check(json.loads((ROOT / f"tests/equivalence/jobs/{name}.json").read_text(encoding="utf-8")))


def _policy_unfed(job):
    del _step(job, "genapp-lgtestp1")["feeds"][P]


def _the_schema_job_unnamed(job):
    del _step(job, "genadb2")["job"]


def _leaves_not_said(job):
    del _step(job, "genadb2")["dsntiad"]["leaves"]


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (_policy_unfed, "POLICY was left by genadb2; feed it"),
        (_the_schema_job_unnamed, "names its JCL job"),
        (_leaves_not_said, "names the tables it leaves"),
        (_not_a_cycle, "only step"),
    ],
)
def test_a_schema_job_whose_rows_would_not_be_read_is_refused(change, why):
    job = copy.deepcopy(SCHEMA)
    change(job)
    with pytest.raises(ej.Unsupported, match=why):
        _check(job)
