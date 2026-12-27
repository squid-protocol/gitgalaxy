"""#8888: tests for tests/tools/s2_job_proofs.py (S2 chain-proven job proof aggregation and fixture loading)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

sys.path.insert(0, str(TOOLS.parents[1]))

import job_class  # noqa: E402
import ladder_exclusions  # noqa: E402
import progress_report as pr  # noqa: E402
import s2_job_proofs as s2  # noqa: E402


def test_discover_job_cases_finds_committed_carddemo_jobs():
    cases = s2.discover_job_cases()
    names = {c["case"] for c in cases}
    assert "carddemo-job-tranrept" in names
    assert "carddemo-nightly" in names
    nightly = next(c for c in cases if c["case"] == "carddemo-nightly")
    assert nightly["corpus"] == "aws-mainframe-modernization-carddemo"
    assert {"POSTTRAN", "INTCALC", "TRANBKP", "TRANIDX", "COMBTRAN", "CREASTMT"} <= set(nightly["declared_jobs"])


def test_proven_jobs_filters_failing_cases_and_synthetic_variant_names():
    results = [
        {"case": "carddemo-nightly", "corpus": "carddemo", "declared_jobs": ["POSTTRAN", "INTCALC"], "passed": True},
        {"case": "carddemo-job-forged", "corpus": "carddemo", "declared_jobs": ["CREASTMT-FORGED"], "passed": True},
        {"case": "carddemo-failing", "corpus": "carddemo", "declared_jobs": ["TRANREPT"], "passed": False},
    ]
    census = {"carddemo": {"POSTTRAN", "INTCALC", "TRANREPT", "CREASTMT"}}
    proven = s2.proven_jobs_by_estate(results, census)
    assert proven == {"carddemo": ["INTCALC", "POSTTRAN"]}


def test_load_reads_fixture_and_returns_empty_when_missing(tmp_path):
    assert s2.load(tmp_path / "missing.json") == {}
    payload = s2.build_payload(
        [{"case": "c1", "corpus": "est", "declared_jobs": ["J2", "J1", "J1"], "passed": True}],
        census_by_estate={"est": {"J1", "J2"}},
        commit="abc123456",
    )
    out = tmp_path / "s2.json"
    out.write_text(json.dumps(payload), encoding="utf-8")
    assert s2.load(out) == {"est": ["J1", "J2"]}


# -- #10496: S2 is per JCL job, not per case -----------------------------------------------------------------------

NIGHTLY = {
    "case": "nightly",
    "corpus": "est",
    "declared_jobs": ["A", "B", "C", "D"],
    "steps": 6,
    "step_cases": ["a1", "b1", "b2", "c1", "c2", "d1"],
    "step_jobs": ["A", "B", "B", "C", "C", "D"],
}


def _step(case, ok=True, **kw):
    return {"case": case, "ok": ok, **kw}


def test_discovered_cases_carry_each_steps_job():
    nightly = next(c for c in s2.discover_job_cases() if c["case"] == "carddemo-nightly")
    assert nightly["step_cases"][0] == "carddemo-posttran"
    assert nightly["step_jobs"][0] == "POSTTRAN"
    # an untagged step belongs to the job of the tagged step before it (COMBTRAN STEP10, CREASTMT STEP020)
    jobs = dict(zip(nightly["step_cases"], nightly["step_jobs"]))
    assert jobs["combtran-step10-idcams"] == "COMBTRAN"
    assert jobs["creastmt-step020"] == "CREASTMT"
    assert jobs["carddemo-tranidx"] == "TRANIDX"


def test_every_step_equal_proves_every_job():
    rep = {"proven": True, "steps": [_step(c) for c in NIGHTLY["step_cases"]]}
    assert s2.jobs_from_report(NIGHTLY, rep) == (["A", "B", "C", "D"], [])


def test_a_later_jobs_refusal_keeps_the_earlier_jobs():
    steps = [_step(c) for c in NIGHTLY["step_cases"][:-1]]
    steps.append(_step("d1", ok=False, model_only=True, stopped="the IDCAMS model refuses: ... IDC1646I ..."))
    assert s2.jobs_from_report(NIGHTLY, {"steps": steps}) == (["A", "B", "C"], ["D"])


def test_a_failure_in_the_first_job_proves_nothing_after_it():
    rep = {"steps": [_step("a1", ok=False, stopped="DIFFERS")]}  # the chain stops: nothing later ran
    assert s2.jobs_from_report(NIGHTLY, rep) == ([], ["A"])


def test_a_failure_inside_a_job_fails_it_and_everything_downstream_is_unproven():
    steps = [_step("a1"), _step("b1"), _step("b2", ok=False)]
    assert s2.jobs_from_report(NIGHTLY, {"steps": steps}) == (["A"], ["B"])


def test_steps_ibm_bypasses_count_as_ibms_outcome():
    steps = [_step("a1"), _step("b1"), _step("d1")]  # IBM ends B at b1 (ICE043A): b2 is bypassed, D still runs
    rep = {"steps": steps, "ibm_stop": {"step": "b1", "job": "B", "not_reached": ["b2"]}}
    info = {**NIGHTLY, "step_cases": ["a1", "b1", "b2", "d1"], "step_jobs": ["A", "B", "B", "D"]}
    assert s2.jobs_from_report(info, rep) == (["A", "B", "D"], [])


def test_a_model_only_or_cobol_only_step_is_not_equal():
    for flag in ("model_only", "cobol_only"):
        steps = [_step("a1", **{flag: True})]
        info = {**NIGHTLY, "step_cases": ["a1"], "step_jobs": ["A"]}
        assert s2.jobs_from_report(info, {"steps": steps}) == ([], ["A"])


def test_a_job_failed_in_any_case_is_not_credited():
    rows = [
        {"case": "x", "corpus": "est", "declared_jobs": ["A", "B"], "passed": False,
         "proven_jobs": ["A", "B"], "failed_jobs": []},
        {"case": "y", "corpus": "est", "declared_jobs": ["B"], "passed": False, "proven_jobs": [], "failed_jobs": ["B"]},
    ]  # fmt: skip
    assert s2.proven_jobs_by_estate(rows) == {"est": ["A"]}


def test_a_synthetic_job_name_is_still_filtered_by_the_census():
    rows = [{"case": "x", "corpus": "est", "declared_jobs": ["A-FORGED", "A"], "passed": True,
             "proven_jobs": ["A", "A-FORGED"], "failed_jobs": []}]  # fmt: skip
    assert s2.proven_jobs_by_estate(rows, {"est": {"A"}}) == {"est": ["A"]}


def test_result_row_from_the_nightlys_report_shape():
    steps = [_step(c) for c in NIGHTLY["step_cases"][:-1]]
    steps.append(_step("d1", ok=False, model_only=True, stopped="refused (IDC1646I)"))
    row = s2.result_row(NIGHTLY, {"proven": False, "steps": steps}, False, "NOT_PROVEN", 5)
    assert row["proven_jobs"] == ["A", "B", "C"]
    assert row["failed_jobs"] == ["D"]
    assert row["stopped"] == ["d1: refused (IDC1646I)"]
    assert s2.proven_jobs_by_estate([row]) == {"est": ["A", "B", "C"]}


def test_result_row_with_no_report_uses_the_case_verdict():
    row = s2.result_row(NIGHTLY, None, False, "ERROR", 0)
    assert row["proven_jobs"] == []
    assert row["failed_jobs"] == ["A", "B", "C", "D"]
    assert s2.result_row(NIGHTLY, None, True, "ERROR", 0)["proven_jobs"] == ["A", "B", "C", "D"]


# -- #10497: an operating job that runs an excluded program is listed with its blocker ------------------------------

EXCLUDED = {"program": "bad.cbl", "kind": "source_defect", "issue": "#1"}


def _job(name, runs, cls="operating"):
    steps = [job_class.Step(f"S{i}", r[0] if r else "", runs=r) for i, r in enumerate(runs)]
    return job_class.JobClass("a.jcl", name, 0, cls, False, "", steps)


@pytest.fixture
def one_exclusion(monkeypatch):
    entry = {"kind": "source_defect", "issue": "#1", "reason": "r", "short": "s"}
    monkeypatch.setattr(ladder_exclusions, "EXCLUSIONS", {("est", "bad.cbl"): entry})


@pytest.mark.parametrize("kind", ladder_exclusions.KINDS)
def test_every_exclusion_kind_blocks(monkeypatch, kind):
    entry = {"kind": kind, "issue": "#2", "reason": "r", "short": "s"}
    monkeypatch.setattr(ladder_exclusions, "EXCLUSIONS", {("est", "zz.asm"): entry})
    assert s2.unprovable_jobs("est", [_job("J", [("ZZ",)])]) == {
        "J": {"program": "zz.asm", "kind": kind, "issue": "#2"}
    }


def test_only_an_operating_job_of_that_estate_that_runs_it_is_listed(one_exclusion):
    jobs = [
        _job("LATER", [("IDCAMS",), ("BAD",)]),
        _job("TSO", [("IKJEFT01", "OK", "BAD")]),
        _job("BUILD", [("BAD",)], cls="build"),
        _job("UNKNOWN", [("BAD",)], cls="unclassified"),
        _job("UTILS", [("IDCAMS",), ()]),
        _job("NEAR", [("BAD2",)]),
    ]
    assert s2.unprovable_jobs("est", jobs) == {"LATER": EXCLUDED, "TSO": EXCLUDED}
    assert s2.unprovable_jobs("other", jobs) == {}


def test_a_step_runs_its_program_through_a_proc_the_tso_monitor_and_an_ims_region(one_exclusion, tmp_path):
    (tmp_path / "bad.cbl").write_text("       IDENTIFICATION DIVISION.\n", encoding="utf-8")
    jcl = {
        "direct": "//DIRECT JOB\n//S1 EXEC PGM=BAD\n",
        "proc": "//PROCJ JOB\n//P PROC\n//S1 EXEC PGM=bad\n// PEND\n//GO EXEC P\n",
        "tso": "//TSOJ JOB\n//S1 EXEC PGM=IKJEFT01\n//SYSTSIN DD *\n  RUN PROGRAM(BAD) PLAN(P)\n/*\n",
        "ims": "//IMSJ JOB\n//S1 EXEC PGM=DFSRRC00,PARM='BMP,BAD,PSB'\n",
    }
    for name, text in jcl.items():
        (tmp_path / f"{name}.jcl").write_text(text, encoding="utf-8")
    jobs = job_class.measure_estate(tmp_path, "est").jobs
    assert sorted(s2.unprovable_jobs("est", jobs)) == ["DIRECT", "IMSJ", "PROCJ", "TSOJ"]


CARDDEMO = "aws-mainframe-modernization-carddemo"
UNLOAD = {"program": "DFSURGU0", "kind": "unpublished_output", "issue": "#10497"}


def test_every_way_of_running_the_hd_unload_is_listed_and_nothing_near_it(tmp_path):
    region = "EXEC PGM=DFSRRC00,PARM="
    jcl = {
        "region": f"//REGION JOB\n//S1 {region}(ULU,DFSURGU0,ZZDBD)\n",
        "proc": f"//PROCJ JOB\n//P PROC\n//S1 {region}(ULU,DFSURGU0,ZZDBD)\n// PEND\n//GO EXEC P\n",
        "reload": f"//RELOAD JOB\n//S1 {region}(ULU,DFSURGL0,ZZDBD)\n",
        "bmp": f"//BMPJ JOB\n//S1 {region}'BMP,OTHER,PSB'\n",
    }
    for name, text in jcl.items():
        (tmp_path / f"{name}.jcl").write_text(text, encoding="utf-8")
    jobs = job_class.measure_estate(tmp_path, CARDDEMO).jobs
    assert s2.unprovable_jobs(CARDDEMO, jobs) == {"PROCJ": UNLOAD, "REGION": UNLOAD}
    assert s2.unprovable_jobs("other", jobs) == {}
    assert s2.unprovable_jobs(CARDDEMO, [_job("B", [("DFSURGU0",)], cls="build")]) == {}
    with pytest.raises(FileNotFoundError):  # the estate has a blocking program, so it must be measured
        s2.measure_unprovable(tmp_path / "nowhere", {CARDDEMO})


TRANSFER = {"program": "FTP", "kind": "no_oracle", "issue": "#10493"}


def test_every_way_of_running_a_blocked_program_is_listed_and_nothing_near_it(tmp_path, monkeypatch):
    monkeypatch.setitem(s2.NO_ORACLE_STEP, (CARDDEMO, "FTP"), {"kind": "no_oracle", "issue": "#10493"})
    jcl = {
        "direct": "//DIRECT JOB\n//S1 EXEC PGM=FTP\n//SYSIN DD *\nQUIT\n/*\n",
        "lower": "//LOWER JOB\n//S1 EXEC PGM=ftp\n",
        "proc": "//PROCJ JOB\n//P PROC\n//S1 EXEC PGM=FTP\n// PEND\n//GO EXEC P\n",
        "later": "//LATER JOB\n//S1 EXEC PGM=IDCAMS\n//S2 EXEC PGM=FTP\n",
        "tftp": "//TFTPJ JOB\n//S1 EXEC PGM=TFTP\n",
        "longer": "//LONGER JOB\n//S1 EXEC PGM=FTPX\n",
        "sftp": "//SFTPJ JOB\n//S1 EXEC PGM=BPXBATCH,PARM='SH sftp -b cmds host'\n",
    }
    for name, text in jcl.items():
        (tmp_path / f"{name}.jcl").write_text(text, encoding="utf-8")
    jobs = job_class.measure_estate(tmp_path, CARDDEMO).jobs
    assert s2.unprovable_jobs(CARDDEMO, jobs) == dict.fromkeys(["DIRECT", "LATER", "LOWER", "PROCJ"], TRANSFER)
    assert s2.unprovable_jobs("other", jobs) == {}
    assert s2.unprovable_jobs(CARDDEMO, [_job("B", [("FTP",)], cls="build")]) == {}


def test_every_carddemo_operating_job_is_proven_unprovable_or_assumed():
    census = json.loads((TOOLS.parent / "fixtures" / "job_class.json").read_text(encoding="utf-8"))
    operating = set(census["estates"][CARDDEMO]["operating_jobs"])
    parts = [set(s2.load()[CARDDEMO]), set(s2.load_unprovable()[CARDDEMO]), set(s2.load_assumed()[CARDDEMO])]
    assert [sorted(operating - set().union(*parts)), sum(len(p & operating) for p in parts)] == [[], len(operating)]


@pytest.mark.parametrize("kind", sorted(s2.KIND_LABEL))
def test_the_report_labels_every_kind_that_can_block(kind):
    classes = {"counts": {"operating": 1}, "operating_keys": {"a.jcl#0": "K"}}
    why = {"program": "P", "kind": kind, "issue": "#1"}
    sy = pr.system_ladder(1, [], classes=classes, wired_keys=["a.jcl#0"], unprovable={"K": why})
    assert s2.KIND_LABEL[kind] in "\n".join(pr._system_ladder_lines({"est": {"system": sy}}, "src"))


def test_a_missing_corpus_is_an_error_not_an_empty_list(one_exclusion, tmp_path):
    with pytest.raises(FileNotFoundError):
        s2.measure_unprovable(tmp_path, {"est"})
    assert s2.measure_unprovable(tmp_path, {"no-exclusion"}) == {}


def test_the_payload_keeps_an_estate_with_only_unprovable_jobs(tmp_path):
    results = [{"case": "c", "corpus": "est", "declared_jobs": ["J"], "passed": True}]
    assert "unprovable_jobs" not in s2.build_payload(results, commit="x")["estates"]["est"]
    payload = s2.build_payload(results, commit="x", unprovable={"two": {"K": EXCLUDED}})
    assert payload["estates"]["two"] == {"proven_jobs": [], "passing_cases": [], "unprovable_jobs": {"K": EXCLUDED}}
    out = tmp_path / "s2.json"
    out.write_text(json.dumps(payload), encoding="utf-8")
    assert s2.load_unprovable(out) == {"two": {"K": EXCLUDED}}
    assert s2.load_unprovable(tmp_path / "missing.json") == {}


def test_the_committed_record_lists_the_carddemo_program_reads():
    estate = "aws-mainframe-modernization-carddemo"
    proven = set(s2.load()[estate])
    blocked = s2.load_unprovable()[estate]
    assert {"READACCT", "READCARD", "READCUST", "READXREF"} <= proven
    assert {"CBEXPORT", "CBIMPORT"} <= set(blocked)
    assert not proven & set(blocked)
    assert blocked["CBEXPORT"] == {"program": "cbexport.cbl", "kind": "source_defect", "issue": "#5866"}
    assert blocked["DBPAUTP0"] == UNLOAD


def test_the_report_names_an_unprovable_job_and_keeps_it_in_the_bar():
    classes = {"counts": {"operating": 1}, "operating_keys": {"a.jcl#0": "K"}}
    sy = pr.system_ladder(1, [], classes=classes, wired_keys=["a.jcl#0"], unprovable={"K": EXCLUDED})
    assert sy["of"] == 1 and sy["levels"]["S1"] == 1
    text = "\n".join(pr._system_ladder_lines({"est": {"system": sy}}, "src"))
    assert "`est` K (`bad.cbl`: source defect (source IBM rejects), #1)" in text
    plain = pr.system_ladder(1, [], classes=classes, wired_keys=["a.jcl#0"])
    assert "unprovable" not in plain
    assert "no job case can prove" not in "\n".join(pr._system_ladder_lines({"est": {"system": plain}}, "src"))


def _row(case, jobs=(), proven=(), estate="est"):
    return {"case": case, "corpus": estate, "declared_jobs": [*jobs, *proven], "passed": False,
            "assumed_jobs": list(jobs), "proven_jobs": list(proven)}  # fmt: skip


F9 = {"register": "F9", "issue": "#9"}


def test_an_assumed_job_is_listed_with_its_cases_and_never_proven(monkeypatch):
    monkeypatch.setattr(s2, "ASSUMED_BLOCKERS", {("est", "J"): F9, ("two", "K"): F9})
    # a clean run of the same job in another case does not lift the assumption
    results = [_row("a", jobs=["J"]), _row("b", proven=["J", "OK"]), _row("c", jobs=["J"])]
    est = s2.build_payload(results, commit="x")["estates"]["est"]
    assert est["proven_jobs"] == ["OK"]
    assert est["assumed_jobs"] == {"J": {"cases": ["a", "c"], **F9}}
    only = s2.build_payload([_row("k", jobs=["K"], estate="two")], commit="x")["estates"]["two"]
    assert only == {"proven_jobs": [], "passing_cases": [], "assumed_jobs": {"K": {"cases": ["k"], **F9}}}


def test_an_assumed_job_outside_the_census_or_unprovable_is_not_listed(monkeypatch):
    monkeypatch.setattr(s2, "ASSUMED_BLOCKERS", {})
    results = [_row("a", jobs=["J-FORGED", "K"], proven=["OK"])]
    payload = s2.build_payload(results, {"est": {"K", "OK"}}, commit="x", unprovable={"est": {"K": EXCLUDED}})
    assert "assumed_jobs" not in payload["estates"]["est"]


def test_an_assumed_job_with_no_stated_blocker_is_an_error(monkeypatch):
    monkeypatch.setattr(s2, "ASSUMED_BLOCKERS", {("other", "J"): F9})
    with pytest.raises(ValueError, match="ASSUMED_BLOCKERS"):
        s2.build_payload([_row("a", jobs=["J"])], commit="x")


def test_the_committed_record_lists_the_carddemo_assumed_jobs(tmp_path):
    estate = "aws-mainframe-modernization-carddemo"
    assumed = s2.load_assumed()[estate]
    registers = {job: why["register"] for job, why in assumed.items()}
    assert registers == {"FTPJCLS": "X89", "PRTCATBL": "F4", "TRANEXTR": "F7", "TRANIDX": "F4", "TXT2PDF1": "X88"}
    assert not set(assumed) & set(s2.load()[estate])
    assert s2.load_assumed(tmp_path / "missing.json") == {}


def test_the_report_names_an_assumed_job_and_keeps_it_in_the_bar():
    classes = {"counts": {"operating": 1}, "operating_keys": {"a.jcl#0": "K"}}
    sy = pr.system_ladder(1, [], classes=classes, wired_keys=["a.jcl#0"], assumed={"K": {"cases": ["c"], **F9}})
    assert sy["of"] == 1 and sy["levels"]["S1"] == 1
    assert "`est` K (register F9, #9)" in "\n".join(pr._system_ladder_lines({"est": {"system": sy}}, "src"))
    plain = pr.system_ladder(1, [], classes=classes, wired_keys=["a.jcl#0"])
    assert "assumed" not in plain
    assert "only on an assumption" not in "\n".join(pr._system_ladder_lines({"est": {"system": plain}}, "src"))


@pytest.mark.parametrize(
    ("passed", "verdict", "said"),
    [(False, "ERROR", True), (False, "NOT_PROVEN", True), (False, "ASSUMED", False), (True, "PROVEN", False)],
)
def test_a_failed_case_keeps_the_end_of_its_output(passed, verdict, said):
    """#12139: two full runs dropped a case and left nothing to say why."""
    row = {"case": "c1", "passed": passed, "verdict": verdict}
    text = s2.failure_output(row, "x" * 5000 + "out-tail", "err-tail")
    assert bool(text) is said
    if said:
        assert "out-tail" in text and "err-tail" in text and len(text) < 8200
