"""#8888: S4 credits a job only in a real cycle: batch and online over the same data, every step equal in its generated job."""

import copy
import json

import equivalence_job as ej
import pytest
import s4_cycle_proofs as s4

CASE = {
    "job": "CYCLE",
    "steps": [
        {"case": "post", "job": "POST"},
        {"case": "pay", "cics": {"shows": {"MSG": "paid"}}, "feeds": {"T": {"step": "post", "dd": "T"}}},
        {"case": "copy", "job": "BKP", "feeds": {"IN": {"step": "pay", "dd": "T"}}, "gdg_out": {"OUT": "B"}},
        {"case": "sort", "job": "COMB", "gdg_in": {"IN": {"base": "B", "gen": "0"}}},
        {"case": "load", "feeds": {"IN": {"step": "sort", "dd": "OUT"}}},
        {"case": "alone", "job": "ALONE"},
    ],
}
STEPS = {"POST": ["S1"], "BKP": ["S1"], "COMB": ["S1", "S2"], "ALONE": ["S1"]}
PARTS = [{"kind": "spec", "run": "r", "forge": STEPS, "covered": [[j, s] for j, ss in STEPS.items() for s in ss]}]


def _full(case=CASE, parts=PARTS, s3=frozenset(STEPS), held=None, **rows):
    report = {"steps": [{"case": s["case"], "ok": True, **rows.get(s["case"], {})} for s in case["steps"]]}
    return s4.credit(case, report, parts, set(s3), held)


def _credit(**kw):
    return _full(**kw)[:2]


def test_the_jobs_that_exchange_data_with_a_task_are_credited():
    proven, missing = _credit()
    assert proven == ["BKP", "COMB", "POST"]  # COMB only through BKP's generation
    assert missing == {"ALONE": "no data passed between it and an online task"}


def test_a_step_with_no_job_belongs_to_the_job_before_it():
    assert s4.job_steps(CASE)["COMB"] == ["sort", "load"]


@pytest.mark.parametrize("step", ["post", "pay", "load", "alone"])
def test_one_unequal_step_credits_nobody(step):
    assert _credit(**{step: {"ok": False}})[0] == []


def test_a_step_that_never_ran_credits_nobody():
    assert s4.credit(CASE, {"steps": []}, PARTS, set(STEPS))[0] == []


def test_an_assumed_step_takes_its_job_and_those_after_it():
    proven, missing = _credit(sort={"assumed": ["x"]})
    assert proven == ["BKP", "POST"] and "assumed" in missing["COMB"]
    assert _credit(copy={"assumed": ["x"]})[0] == ["POST"]


BLOCKER = {"register": "Z9", "issue": "#1"}


def _on_comb(monkeypatch, **kw):
    """COMB's generated job ran equal, but its S1 rests on COMB's stated assumption."""
    monkeypatch.setitem(s4.s2_job_proofs.ASSUMED_BLOCKERS, ("e", "COMB"), BLOCKER)
    case = copy.deepcopy(CASE) | {"corpus": "e"}
    case["steps"].append({"case": "after", "job": "LAST", "feeds": {"IN": {"step": "load", "dd": "OUT"}}})
    cov = [*(c for c in PARTS[0]["covered"] if c[0] != "COMB"), ["LAST", "S1"]]
    part = {**PARTS[0], "forge": {**STEPS, "LAST": ["S1"]}, "covered": cov, "assumed": [["COMB", "S1"], ["COMB", "S2"]]}
    base = {"parts": [part], "s3": {"POST", "BKP", "LAST"}, "held": {"COMB": {"register": "Z9"}}}
    return _full(case=case, **{"sort": {"assumed": ["x"]}, **base, **kw})


def test_an_assumed_job_and_every_job_that_reads_its_output_are_assumed_never_proven(monkeypatch):
    proven, missing, assumed = _on_comb(monkeypatch)
    assert proven == ["BKP", "POST"]
    assert assumed == {"COMB": ["Z9"], "LAST": ["Z9"]}  # LAST itself is proven at S3: it read what COMB left
    assert set(missing) == {"ALONE"}


def test_an_s3_assumed_job_stays_assumed_when_this_run_flags_no_step(monkeypatch):
    proven, _, assumed = _on_comb(monkeypatch, sort={})
    assert "COMB" not in proven and assumed["COMB"] == ["Z9"]


@pytest.mark.parametrize(
    "change",
    [
        {"held": {}},  # not at S3 (assumed)
        {"sort": {"assumed": ["x"], "model_only": True}},  # the Java side was not compared
        {"load": {"ok": False}},
        {
            "parts": [{**PARTS[0], "assumed": [["COMB", "S1"]], "covered": [["POST", "S1"], ["BKP", "S1"]]}]
        },  # S2 not equal
    ],
)
def test_s4_assumed_needs_what_a_proven_job_needs(monkeypatch, change):
    proven, _, assumed = _on_comb(monkeypatch, **change)
    assert "COMB" not in assumed and "COMB" not in proven


def test_an_assumption_with_no_register_entry_credits_nothing(monkeypatch):
    _, _, assumed = _on_comb(monkeypatch, copy={"assumed": ["unstated"]})
    assert assumed == {}


def test_a_job_alone_is_not_at_s4_assumed():
    _, missing, assumed = _full(s3=set(STEPS) - {"ALONE"}, held={"ALONE": {"register": "Z9"}})
    assert assumed == {} and "ALONE" in missing


def test_the_record_keeps_assumed_jobs_apart():
    row = {"case": "c", "corpus": "e", "spec_case": CASE}
    got = s4.record([(row, {"proven": ["POST"], "missing": {}, "assumed": {"COMB": ["Z9"]}})], {"e": ["POST"]})
    assert got["estates"]["e"]["proven_jobs"] == ["POST"]
    assert got["estates"]["e"]["assumed_jobs"] == {"COMB": {"registers": ["Z9"]}}


def test_a_generated_step_that_did_not_run_equal_or_a_job_below_s3_is_not_credited():
    part = {**PARTS[0], "covered": [c for c in PARTS[0]["covered"] if c != ["COMB", "S2"]]}
    proven, missing = _credit(parts=[part])
    assert proven == ["BKP", "POST"] and "S2" in missing["COMB"]
    assert _credit(s3={"POST"})[0] == ["POST"]


def _without(step, key):
    case = copy.deepcopy(CASE)
    case["steps"][step].pop(key)
    return case


def test_a_chain_that_does_not_cross_both_ways_is_no_cycle():
    for case in (_without(1, "feeds"), _without(2, "feeds")):  # the task reads no batch; no batch reads the task
        with pytest.raises(SystemExit, match="not a cycle"):
            s4.check(case)


def _one_way(**kw):
    case = copy.deepcopy(CASE) | {"corpus": "cics-genapp", "one_way": True}
    case["steps"] = case["steps"][:2]  # POST, then the task that reads it
    return case | kw


def test_one_way_is_for_the_named_estates_and_only_when_nothing_comes_back():
    s4.check(_one_way())
    for case, why in (
        (_one_way(corpus="aws-mainframe-modernization-carddemo"), "no batch job that reads online data"),
        (_one_way(steps=CASE["steps"]), "and not back"),
        (_one_way(one_way=False), "not a cycle"),
    ):
        with pytest.raises(SystemExit, match=why):
            s4.check(case)


def test_the_one_way_estates_have_no_job_that_could_read_back():
    """The exception holds only while it is true: a new operating job in one of these estates must be looked at."""
    jobs = json.loads(s4.JOB_CLASS.read_text(encoding="utf-8"))["estates"]
    assert {e: jobs[e]["operating_jobs"] for e in s4.ONE_WAY} == {
        "cics-genapp": ["GENADB2", "GENAVSAM"],
        "example-health-apis": ["HCZMDB2", "HCZMDB2"],
    }


def _shared_name(*members):
    rows = []
    for m in members:
        case = {"steps": [{"case": m, "job": "HCZMDB2", "dsntiad": {"jcl": m}}], "one_way": True}
        rows.append(({"case": m, "corpus": "example-health-apis", "spec_case": case},
                     {"proven": [], "missing": {}, "assumed": {"HCZMDB2": ["Q12"]}}))  # fmt: skip
    return s4.record(rows, {"example-health-apis": []})["estates"]["example-health-apis"]


def test_a_job_name_two_members_share_needs_both():
    assert "assumed_jobs" not in _shared_name("a.jcl")
    assert "assumed_jobs" not in _shared_name("a.jcl", "a.jcl")
    assert _shared_name("a.jcl", "b.jcl")["assumed_jobs"] == {"HCZMDB2": {"registers": ["Q12"]}}


def test_the_record_says_which_credit_is_one_way(tmp_path):
    rows = [({"case": c, "corpus": "e", "spec_case": {**CASE, "one_way": w}}, {"proven": p, "missing": {}})
            for c, w, p in (("x", True, ["POST", "BKP"]), ("y", False, ["BKP"]))]  # fmt: skip
    path = tmp_path / "r.json"
    path.write_text(json.dumps(s4.record(rows, {"e": ["POST", "BKP"]})))
    assert s4.load_one_way(path) == {"e": ["POST"]}  # BKP is in a both-ways cycle too


def test_s5_is_the_credit_of_the_all_java_cycles_only(tmp_path):
    rows = [({"case": c, "corpus": "e", "spec_case": CASE}, {"proven": p, "missing": {}, "assumed": a, "all_java": j})
            for c, p, a, j in (("x", ["POST"], {"COMB": ["Z9"]}, True), ("y", ["BKP", "COMB"], {}, False))]  # fmt: skip
    got = s4.record(rows, {"e": ["POST", "BKP", "COMB"]})
    assert got["estates"]["e"]["proven_jobs"] == ["BKP", "COMB", "POST"]
    path = tmp_path / "r.json"
    path.write_text(json.dumps(got))
    assert s4.load_s5(path) == {"e": ["POST"]}
    assert s4.load_s5_assumed(path) == {"e": {"COMB": {"registers": ["Z9"]}}}  # proven at S4 in y, assumed at S5
    assert [c.get("all_java") for c in got["cycles"]] == [True, None]


def test_a_record_from_before_s5_is_not_measured_not_zero(tmp_path):
    path = tmp_path / "r.json"
    path.write_text(json.dumps({"estates": {"e": {"proven_jobs": ["POST"], "not_proven": {}}}}))
    assert s4.load_s5(path) is None and s4.load_s5_assumed(path) == {}
    assert s4.load_s5(tmp_path / "absent.json") is None


def test_two_members_with_one_job_name_need_both_all_java():
    rows = []
    for m, java in (("a.jcl", True), ("b.jcl", False)):
        case = {"steps": [{"case": m, "job": "HCZMDB2", "dsntiad": {"jcl": m}}], "one_way": True}
        rows.append(({"case": m, "corpus": "example-health-apis", "spec_case": case},
                     {"proven": [], "missing": {}, "assumed": {"HCZMDB2": ["Q12"]}, "all_java": java}))  # fmt: skip
    row = s4.record(rows, {"example-health-apis": []})["estates"]["example-health-apis"]
    assert "HCZMDB2" in row["assumed_jobs"] and row["s5"]["assumed_jobs"] == {}


def test_a_task_that_does_not_say_what_it_shows_is_refused():
    case = copy.deepcopy(CASE)
    case["steps"][1]["cics"] = {}
    with pytest.raises(SystemExit, match="shows"):
        s4.check(case)


def test_the_screen_must_hold_what_the_task_says_it_shows():
    screens = [{"event": "SEND-MAP", "screen": {"MSG": "paid"}}, {"event": "SEND-MAP", "screen": {"MSG": "not found"}}]
    assert ej._not_shown({"MSG": "paid"}, screens[:1]) == []
    assert ej._not_shown({"MSG": "paid"}, screens) == ["MSG shows 'not found', not 'paid'"]  # the last screen counts
    assert ej._not_shown({"MSG": "paid"}, [])


def test_the_record_names_each_s3_job_no_cycle_credits():
    row = {"case": "c", "corpus": "e", "spec_case": CASE}
    got = s4.record(
        [(row, {"proven": ["POST"], "missing": {"ALONE": "why"}})], {"e": ["POST", "ALONE", "OTHER"], "f": ["X"]}
    )
    assert got["estates"]["e"] == {
        "proven_jobs": ["POST"],
        "not_proven": {"ALONE": "why", "OTHER": "in no cycle case"},
        "s5": {"proven_jobs": [], "assumed_jobs": {}},
    }
    assert got["estates"]["f"]["proven_jobs"] == []


def test_no_record_is_not_measured_not_zero(tmp_path):
    assert s4.load(tmp_path / "absent.json") is None


def test_the_committed_cycles_are_cycles_and_the_record_is_of_s3_jobs():
    assert s4.cycles()  # no corpus: CI has none
    s3 = json.loads(s4.s3_job_proofs.RECORD.read_text())["estates"]
    for estate, jobs in s4.load().items():
        assert set(jobs) <= set(s3[estate]["proven_jobs"])


def test_the_bill_payment_cycle_states_the_id_that_follows_the_posted_ones():
    """COBIL00C numbers the payment one past the highest posted id. The cycle writes that id by hand, and nothing in CI runs
    the cycle: #11884 added a daily transaction and left it stale. A changed input fails here instead."""
    cases = s4.REPO / "tests/equivalence"
    lines = (cases / "carddemo-posttran/dailytran.txt").read_text(encoding="latin-1").splitlines()
    after = f"{max(int(line[:16]) for line in lines if line.strip()) + 1:016d}"
    job = json.loads((cases / "jobs/carddemo-job-s4-billpay.json").read_text(encoding="utf-8"))
    steps = {s["case"]: s.get("cics") for s in job["steps"]}
    assert steps["carddemo-tranview"]["shows"]["TRNID"] == after
    assert after in steps["carddemo-billpay"]["shows"]["ERRMSG"]


def test_our_own_variant_of_the_jcl_credits_no_job_at_or_after_it(monkeypatch):
    case = copy.deepcopy(CASE)
    next(s for s in case["steps"] if s["case"] == "copy")["authored"] = "padded"
    proven, missing = _credit(case=case)
    assert proven == ["POST"]
    assert all("our own variant" in missing[job] for job in ("BKP", "COMB"))
    monkeypatch.setitem(s4.s2_job_proofs.ASSUMED_BLOCKERS, ("None", "COMB"), BLOCKER)
    assert _full(case=case, sort={"assumed": ["x"]}, held={"COMB": BLOCKER})[2] == {}


def test_every_committed_cycle_marks_the_authored_steps_it_runs():
    ran = 0
    for case in s4.cycles():
        for step in case["steps"]:
            path = s4.REPO / "tests/equivalence" / step["case"] / "case.json"
            if path.is_file() and "AUTHORED VARIANT" in json.loads(path.read_text(encoding="utf-8")).get("notes", ""):
                assert step.get("authored"), f"{case['name']}: {step['case']}"
                ran += 1
    assert ran == 1  # the business day's padded sort
