"""#11323: S3 credits a job only when its generated Spring Batch job ran every one of its steps equal."""

import pytest
import s3_job_proofs as s3


def _case(**got):
    case = {"steps": [{"case": "post", "forged_job": {"job": "POSTTRAN", "step": "STEP15"}}, {"case": "plain"}]}
    report = {"steps": [{"case": "post", "ok": True, **got}, {"case": "plain", "ok": True}]}
    return s3.program_steps(case, report)


def test_only_a_forged_step_that_ran_equal_counts():
    assert _case() == {("POSTTRAN", "STEP15")}


@pytest.mark.parametrize("got", [{"ok": False}, {"assumed": ["x"]}, {"model_only": True}, {"cobol_only": True}])
def test_an_unequal_or_assumed_forged_step_counts_nothing(got):
    assert _case(**got) == set()


def _launch(row=None, reference=None):
    case = {"steps": [{"case": "copy"}, {"case": "rpt", "forged_job": {"job": "RPT", "step": "S2"}}]}
    rows = {"S1.PRC001": {"case": "copy", "ok": True, **(row or {})}}
    steps = [{"case": "copy", "ok": True, **(reference or {})}, {"case": "rpt", "ok": True, "job_steps": rows}]
    return s3.program_steps(case, {"steps": steps})


def test_an_earlier_step_of_the_launch_counts_when_it_was_compared_equal():
    assert _launch() == {("RPT", "S1.PRC001"), ("RPT", "S2")}


@pytest.mark.parametrize(
    "change", [{"row": {"ok": False}}, {"reference": {"assumed": ["x"]}}, {"reference": {"model_only": True}}]
)
def test_an_earlier_step_that_differs_or_has_no_proven_reference_counts_nothing(change):
    assert _launch(**change) == {("RPT", "S2")}


def test_a_step_ibm_bypasses_counts_only_when_the_launch_bypassed_it_too():
    bypass = {"case": None, "bypassed": True}
    assert _launch(row=bypass) == {("RPT", "S1.PRC001"), ("RPT", "S2")}
    assert _launch(row={**bypass, "ok": False}) == {("RPT", "S2")}


def _mode(status="equal"):
    return {"modes": {"strict": {"status": status}}}


def _utility(kind="utility (forged)", row="equal", data="equal", step=None, compared="copy"):
    result = {
        "jobs": {"BKP": {"kind": kind}},
        "rows": [{"case": "copy", "job": "BKP", "jcl_steps": ["S1.PRC001", "S2"], **_mode(row)}],
        "datasets": [{"case": compared, "job": "BKP", **_mode(data)}],
    }
    report = {"steps": [{"case": "copy", "ok": True, "gdg_created": {"A.B": {}}, **(step or {})}]}
    return s3.utility_jobs(result, report)


def test_a_utility_job_equal_in_every_row_and_dataset_counts_its_steps():
    assert _utility() == {"BKP": {"S1.PRC001", "S2"}}


@pytest.mark.parametrize(
    "change",
    [
        {"kind": "application"},  # its program steps are stubs
        {"row": "differs"},
        {"data": "differs"},
        {"step": {"assumed": ["x"]}},
        {"compared": "other"},  # the step wrote a generation no dataset row compares
    ],
)
def test_a_utility_job_with_anything_unproven_counts_nothing(change):
    assert _utility(**change) == {}


def test_a_job_needs_every_forged_step_and_s2():
    forge = {"A": ["S1", "S2"], "B": ["S1"], "NOT_S2": ["S1"]}
    proven, missing = s3.credit(forge, {("A", "S1"), ("B", "S1"), ("NOT_S2", "S1")}, {"A", "B", "C"})
    assert proven == ["B"]
    assert missing == {
        "A": "not run equal through the generated job: S2",
        "C": "no forged run of the job",
    }


ALLOWED = {"JOB": {"register": "Z9"}}


def _whole(**row):
    made = {"job": "JOB", "steps": ["S1", "S2"], "ran": row.pop("ran", ["S1", "S2"])}
    return {"steps": [{"case": "c", "ok": True, "generated_job": made, **row}]}


def _record(monkeypatch, *reports, s2=()):
    monkeypatch.setattr(s3, "credited", lambda estate: ALLOWED)
    parts = []
    for n, report in enumerate(reports):
        steps, equal = s3.whole_job(report)
        done = set() if report["steps"][0].get("assumed") else equal
        parts.append(s3._part("whole", f"r{n}", steps, done, equal))
    return s3.record({"est": list(s2)}, [("est", {"parts": parts})])["estates"]["est"]


def test_a_whole_job_equal_on_its_stated_assumption_is_counted_apart(monkeypatch):
    got = _record(monkeypatch, _whole(assumed=["x"]))
    assert got == {"proven_jobs": [], "not_proven": {}, "assumed_jobs": {"JOB": {"register": "Z9"}}}


@pytest.mark.parametrize("row", [{"ok": False}, {"model_only": True}, {"cobol_only": True}, {"ran": ["S1"]}])
def test_an_assumed_job_passes_the_same_test_as_a_proven_one(monkeypatch, row):
    got = _record(monkeypatch, _whole(assumed=["x"], **row))
    assert "assumed_jobs" not in got and "JOB" in got["assumed_not"]


def test_two_members_with_one_job_name_both_have_to_run_equal(monkeypatch):
    got = _record(monkeypatch, _whole(assumed=["x"]), _whole(assumed=["x"], ok=False))
    assert "assumed_jobs" not in got and got["assumed_not"]["JOB"].startswith("r1: not run equal")


def test_an_assumed_step_never_proves_a_job(monkeypatch):
    got = _record(monkeypatch, _whole(assumed=["x"]), s2=["JOB"])
    assert got["proven_jobs"] == [] and "JOB" in got["not_proven"]


def test_no_record_is_not_measured_not_zero(tmp_path):
    assert s3.load(tmp_path / "absent.json") is None


CONFIG = """
    static final List<Dd> DDS_PREDEL = List.of(new Dd("DD1", "APP.OUT", "MOD", "DELETE", null).onAbend("DELETE"));
    static final List<Dd> DDS_STEP05 = List.of(new Dd("IN", "APP.IN", "SHR", null, null), new Dd("OUTFILE", "APP.OUT", "NEW", "CATLG", null));
                .start(new StepBuilder("PREDEL", jobRepository)
                        .tasklet(steps.dropping(steps.iefbr14("PREDEL", "PREDEL", null, null, null, DDS_PREDEL), DDS_PREDEL), tx).build())
                .next(new StepBuilder("STEP05", jobRepository)
                        .tasklet(steps.dropping(steps.program("STEP05", "STEP05", null, null, null, () -> x.runBatch(DDS_STEP05, null)), DDS_STEP05), tx).build())
"""  # noqa: E501


def test_the_generated_job_states_its_steps():
    assert s3.generated_steps(CONFIG) == [
        {"step": "PREDEL", "runs": "iefbr14", "always": True, "dds": {"DD1": "APP.OUT"}},
        {"step": "STEP05", "runs": "program", "always": True, "dds": {"IN": "APP.IN", "OUTFILE": "APP.OUT"}},
    ]


def test_a_step_that_cannot_be_read_is_an_error():
    with pytest.raises(ValueError, match="PREDEL"):
        s3.generated_steps(CONFIG.replace("steps.iefbr14(", "other("))


def test_a_delete_step_counts_when_the_proven_step_rewrites_what_it_names():
    assert s3.delete_steps(s3.generated_steps(CONFIG), "STEP05", {"OUTFILE"}) == {"PREDEL"}


@pytest.mark.parametrize(
    ("config", "compared"),
    [
        (CONFIG, set()),  # the rewritten data set is not compared
        (CONFIG.replace('"DD1", "APP.OUT"', '"DD1", "APP.ELSE"'), {"OUTFILE"}),
        (CONFIG.replace('"PREDEL", null,', '"PREDEL", "(0,NE)",'), {"OUTFILE"}),
        (CONFIG.replace("steps.iefbr14(", "steps.utility("), {"OUTFILE"}),
    ],
)
def test_any_other_step_before_the_program_counts_nothing(config, compared):
    assert s3.delete_steps(s3.generated_steps(config), "STEP05", compared) == set()


def test_a_step_after_the_program_counts_nothing():
    steps = s3.generated_steps(CONFIG)[::-1]
    assert s3.delete_steps(steps, "STEP05", {"OUTFILE"}) == set()


def test_a_program_job_is_read_from_the_run_it_kept(tmp_path):
    case = {"steps": [{"case": "p", "forged_job": {"job": "J", "step": "STEP05", "config": "JJobConfig"}}]}
    ran = {"case": "p", "ok": True, "outputs": {"OUTFILE": {}}}
    with pytest.raises(SystemExit, match="kept no generated"):
        s3.program_job(case, {"steps": [ran]}, tmp_path)
    kept = tmp_path / "step1-p/java/java_h2/src/main/java/com/batch"
    kept.mkdir(parents=True)
    (kept / "JJobConfig.java").write_text(CONFIG)
    assert s3.program_job(case, {"steps": [ran]}, tmp_path) == ({"J": ["PREDEL", "STEP05"]}, {("J", "PREDEL")})
    assert s3.program_job(case, {"steps": [{**ran, "ok": False}]}, tmp_path) == ({"J": ["PREDEL", "STEP05"]}, set())


def test_a_db2_step_opens_its_unit_of_work_inside_the_generated_job():
    """Spring Batch refuses to launch a job inside a transaction: the launch stays outside `db2Step`, the program inside."""
    import equivalence_java as ej

    forged = {"job": "J", "step": "S1", "config": "JJobConfig", "dds": "DDS_S1"}
    db2 = {"compare": ["S.T"]}
    clock = "2022/07/18 10:30:15.00"
    case = {"name": "c", "program": "PROG", "clock": clock, "datasets": {}, "db2": db2, "forged_job": forged}
    src = ej.equivalence_test(case)
    assert src.index("unitOfWork = this::db2Step;") < src.index('rc = forgedJob("J"')
    assert "db2Step(() ->" not in src and "bean instanceof com.gitgalaxy.modernized.service.ProgService" in src
    direct = ej.equivalence_test({k: v for k, v in case.items() if k != "forged_job"})
    assert "db2Step(() ->" in direct and "StepUnitOfWork" not in direct
