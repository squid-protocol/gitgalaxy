"""#8413 slice 5: IBM-written answers for data flow between steps.

`tests/equivalence/jcl/dataflow/scenarios.json` holds the `flow_jcl` lines (seven jobs: `&&` temporaries passed and
deleted, default dispositions, a bypassed creator, DUMMY / NULLFILE, concatenation read order, a concatenation of
temporaries, SYSOUT classes and OUTPUT references) and the answers: what each DD of a step that runs names, and each
temporary's creator, receivers and deletion. The answers were written from IBM's z/OS MVS JCL Reference (SA23-1385)
BEFORE `gitgalaxy.core.jcl_dataflow` ran on them; ASSUMED entries are named in the file. The last tests reproduce every
`expect` and `temporaries`, and each refusal.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gitgalaxy.core import job_flow
from gitgalaxy.core.jcl_dataflow import JclDataflowRefused, resolve_dataflow
from gitgalaxy.core.jcl_flow import JclFlow

ROOT = Path(__file__).resolve().parents[2]
DOC = json.loads((ROOT / "tests" / "equivalence" / "jcl" / "dataflow" / "scenarios.json").read_text(encoding="utf-8"))
ROWS = job_flow.jcl_job_flow("\n".join(DOC["flow_jcl"]) + "\n")
BY_ID = {s["id"]: s for s in DOC["scenarios"]}


def _run(text, job, given, msgclass=None):
    rows = job_flow.jcl_job_flow(text)
    return resolve_dataflow(rows, job, JclFlow(rows).run(job, given), msgclass)


def test_every_jcl_line_fits_columns_1_to_72():
    for n, ln in enumerate(DOC["flow_jcl"], 1):
        assert len(ln) <= 72, (n, ln)


def test_the_scenarios_cover_every_construct_of_the_checklist_line():
    ids = " ".join(BY_ID)
    for word in (
        "temp-pass",
        "temp-default",
        "bypassed",
        "dummy-and-nullfile",
        "concat-read",
        "concat-temp",
        "sysout-",
    ):
        assert word in ids, word
    assert len(BY_ID) == len(DOC["scenarios"])
    kinds = {r["kind"] for r in ROWS}
    assert {"DUMMY", "SYSOUT", "TEMP", "OUTPUT"} <= kinds
    assert any(r.get("dsn", "").startswith("&&") for r in ROWS if r["kind"] == "DD")
    assert any(r["dd_name"] == "IN" and r["step_name"] == "M1" for r in ROWS if r["kind"] == "DD")


def test_each_scenario_names_a_job_gives_a_basis_and_its_assumptions_exist():
    jobs = {r["name"] for r in ROWS if r["kind"] == "JOB"}
    assumed = {a["id"] for a in DOC["assumed"]}
    for sc in DOC["scenarios"]:
        assert sc["job"] in jobs and sc["basis"], sc["id"]
        assert {sc["assumed"]} <= assumed if "assumed" in sc else True


def test_what_is_not_answered_is_refused_by_name():
    refused = " ".join(r["construct"] for r in DOC["refused"])
    for name in (
        "before any step creates it",
        "CATLG",
        "DUMMY coded on a DD inside",
        "names no dataset",
        "DDs of different kinds",
        "SYSOUT with no class",
        "OUTPUT",
    ):
        assert name in refused, name


@pytest.mark.parametrize("sc", DOC["scenarios"], ids=lambda s: s["id"])
def test_the_resolver_reproduces_every_dd_and_temporary_answer(sc):
    flow = JclFlow(ROWS).run(sc["job"], sc["given"])
    answers, temps = resolve_dataflow(ROWS, sc["job"], flow, sc.get("msgclass"))
    assert answers == sc["expect"], sc["id"]
    assert temps == sc["temporaries"], sc["id"]


HEAD = "//J JOB\n"
MK = "//A EXEC PGM=X\n//O DD DSN=&&T,DISP=(NEW,PASS),UNIT=SYSDA,SPACE=(TRK,1)\n"


def test_a_temporary_received_before_creation_after_deletion_or_created_twice_is_refused():
    early = HEAD + "//A EXEC PGM=X\n//I DD DSN=&&T,DISP=OLD\n"
    with pytest.raises(JclDataflowRefused, match="before a step creates it"):
        _run(early, "J", {"A": {"rc": 0}})
    gone = HEAD + MK + "//B EXEC PGM=X\n//I DD DSN=&&T,DISP=(OLD,DELETE)\n//C EXEC PGM=X\n//I DD DSN=&&T,DISP=OLD\n"
    with pytest.raises(JclDataflowRefused, match="after it was deleted"):
        _run(gone, "J", {s: {"rc": 0} for s in "ABC"})
    twice = HEAD + MK + "//B EXEC PGM=X\n//O DD DSN=&&T,DISP=(NEW,PASS),UNIT=SYSDA,SPACE=(TRK,1)\n"
    with pytest.raises(JclDataflowRefused, match="created twice"):
        _run(twice, "J", {"A": {"rc": 0}, "B": {"rc": 0}})


def test_a_reader_of_a_bypassed_creators_temporary_is_refused():
    text = HEAD + "//Z EXEC PGM=X\n" + MK.replace("//A EXEC PGM=X", "//A EXEC PGM=X,COND=(0,LT,Z)")
    text += "//B EXEC PGM=X\n//I DD DSN=&&T,DISP=OLD\n"
    with pytest.raises(JclDataflowRefused, match="before a step creates it"):
        _run(text, "J", {"Z": {"rc": 4}, "B": {"rc": 0}})


def test_a_retained_temporary_a_dummy_in_a_concatenation_and_a_classless_sysout_are_refused():
    keep = HEAD + "//A EXEC PGM=X\n//O DD DSN=&&T,DISP=(NEW,CATLG),UNIT=SYSDA,SPACE=(TRK,1)\n"
    with pytest.raises(JclDataflowRefused, match="not answered"):
        _run(keep, "J", {"A": {"rc": 0}})
    cat = HEAD + "//A EXEC PGM=X\n//I DD DSN=P.Q,DISP=SHR\n// DD DUMMY\n"
    with pytest.raises(JclDataflowRefused, match="DUMMY inside a concatenation"):
        _run(cat, "J", {"A": {"rc": 0}})
    star = HEAD + "//A EXEC PGM=X\n//P DD SYSOUT=*\n"
    with pytest.raises(JclDataflowRefused, match="no class"):
        _run(star, "J", {"A": {"rc": 0}})
    blank = HEAD + "//A EXEC PGM=X\n//P DD SYSOUT=(,),OUTPUT=*.O1\n//O1 OUTPUT CLASS=B\n"
    with pytest.raises(JclDataflowRefused, match="no class"):
        _run(blank, "J", {"A": {"rc": 0}}, "X")


def test_an_output_reference_to_no_output_statement_is_refused():
    text = HEAD + "//A EXEC PGM=X\n//P DD SYSOUT=A,OUTPUT=*.NOPE\n"
    with pytest.raises(JclDataflowRefused, match="names no OUTPUT"):
        _run(text, "J", {"A": {"rc": 0}})


# z/OS MVS JCL Reference (SA23-1385), DISP, "Disposition of temporary data sets": the third subparameter is ignored and
# the normal disposition applies, abended step or not
ABNORMAL = ("", "DELETE", "KEEP", "CATLG", "UNCATLG")
NEW_NORMAL = {"": "A", "DELETE": "A", "PASS": "JOB"}  # normal word -> the step after which &&T is deleted
RECEIVED_NORMAL = {"": "JOB", "DELETE": "B", "PASS": "JOB"}  # none coded leaves it passed (ASSUMED A1)


def _disp(status, normal, abnormal):
    return f"({status},{normal},{abnormal})" if abnormal else f"({status},{normal})"


@pytest.mark.parametrize("abnormal", ABNORMAL)
@pytest.mark.parametrize("normal", NEW_NORMAL)
@pytest.mark.parametrize("end", [{"rc": 0}, {"abend": "S0C7"}], ids=["rc0", "abend"])
def test_a_new_temporary_ends_by_its_normal_disposition(end, normal, abnormal):
    text = HEAD + f"//A EXEC PGM=X\n//O DD DSN=&&T,DISP={_disp('NEW', normal, abnormal)},UNIT=SYSDA\n"
    assert _run(text, "J", {"A": end})[1]["&&T"]["deleted_after"] == NEW_NORMAL[normal]


@pytest.mark.parametrize("abnormal", ABNORMAL)
@pytest.mark.parametrize("normal", RECEIVED_NORMAL)
@pytest.mark.parametrize("status", ["OLD", "SHR", "MOD"])
@pytest.mark.parametrize("end", [{"rc": 0}, {"abend": "S0C7"}], ids=["rc0", "abend"])
def test_a_received_temporary_ends_by_its_normal_disposition(end, status, normal, abnormal):
    text = HEAD + MK + f"//B EXEC PGM=X\n//I DD DSN=&&T,DISP={_disp(status, normal, abnormal)}\n"
    assert _run(text, "J", {"A": {"rc": 0}, "B": end})[1]["&&T"]["deleted_after"] == RECEIVED_NORMAL[normal]


@pytest.mark.parametrize("normal", ["KEEP", "CATLG", "UNCATLG"])
@pytest.mark.parametrize("end", [{"rc": 0}, {"abend": "S0C7"}], ids=["rc0", "abend"])
def test_a_retained_normal_disposition_stays_refused_when_the_step_abends(end, normal):
    text = HEAD + f"//A EXEC PGM=X\n//O DD DSN=&&T,DISP=(NEW,{normal},DELETE),UNIT=SYSDA\n"
    with pytest.raises(JclDataflowRefused, match="not answered"):
        _run(text, "J", {"A": end})


# z/OS MVS JCL Reference (SA23-1385), DISP, status subparameter: MOD on a data set that does not exist creates it
def _absent(how):
    """-> (the JCL ahead of step M, the step results) for each way the job does not have &&T."""
    if how == "never-created":
        return HEAD, {}
    text = HEAD + "//Z EXEC PGM=X\n" + MK.replace("//A EXEC PGM=X", "//A EXEC PGM=X,COND=(0,LT,Z)")
    return text, {"Z": {"rc": 4}}


@pytest.mark.parametrize("abnormal", ABNORMAL)
@pytest.mark.parametrize("normal", NEW_NORMAL)
@pytest.mark.parametrize("how", ["never-created", "creator-bypassed"])
@pytest.mark.parametrize("end", [{"rc": 0}, {"abend": "S0C7"}], ids=["rc0", "abend"])
def test_mod_on_a_temporary_the_job_does_not_have_creates_it_as_new_does(end, how, normal, abnormal):
    text, given = _absent(how)
    text += f"//M EXEC PGM=X\n//O DD DSN=&&T,DISP={_disp('MOD', normal, abnormal)},UNIT=SYSDA\n"
    after = "M" if NEW_NORMAL[normal] == "A" else "JOB"
    temps = _run(text, "J", {**given, "M": end})[1]
    assert temps == {"&&T": {"created_by": "M.O", "received_by": [], "deleted_after": after}}


@pytest.mark.parametrize("status", ["OLD", "SHR", "MOD"])
def test_a_temporary_mod_created_is_received_like_any_other(status):
    text = HEAD + "//A EXEC PGM=X\n//O DD DSN=&&T,DISP=(MOD,PASS),UNIT=SYSDA\n"
    text += f"//I DD DSN=&&T,DISP={status}\n//B EXEC PGM=X\n//I DD DSN=&&T,DISP=({status},DELETE)\n"
    temps = _run(text, "J", {"A": {"rc": 0}, "B": {"rc": 0}})[1]
    assert temps == {"&&T": {"created_by": "A.O", "received_by": ["A.I", "B.I"], "deleted_after": "B"}}


@pytest.mark.parametrize("status", ["OLD", "SHR"])
@pytest.mark.parametrize("how", ["never-created", "creator-bypassed"])
def test_old_and_shr_on_a_temporary_the_job_does_not_have_stay_refused(how, status):
    text, given = _absent(how)
    text += f"//M EXEC PGM=X\n//I DD DSN=&&T,DISP={status}\n"
    with pytest.raises(JclDataflowRefused, match="before a step creates it"):
        _run(text, "J", {**given, "M": {"rc": 0}})


@pytest.mark.parametrize("status", ["NEW", "MOD"])
def test_a_second_lifetime_of_a_deleted_temporarys_name_is_refused(status):
    text = HEAD + MK + "//B EXEC PGM=X\n//I DD DSN=&&T,DISP=(OLD,DELETE)\n"
    text += f"//C EXEC PGM=X\n//O DD DSN=&&T,DISP=({status},PASS),UNIT=SYSDA\n"
    with pytest.raises(JclDataflowRefused, match="created twice"):
        _run(text, "J", {s: {"rc": 0} for s in "ABC"})


@pytest.mark.parametrize("normal", ["KEEP", "CATLG", "UNCATLG"])
def test_a_retained_disposition_on_a_mod_created_temporary_stays_refused(normal):
    text = HEAD + f"//A EXEC PGM=X\n//O DD DSN=&&T,DISP=(MOD,{normal}),UNIT=SYSDA\n"
    with pytest.raises(JclDataflowRefused, match="not answered"):
        _run(text, "J", {"A": {"rc": 0}})


# #10086: a concatenation is never answered with fewer members than it codes
DS = "//I DD DSN=P.Q,DISP=SHR\n"
THEN_DS = "// DD DSN=P.Q,DISP=SHR\n"
NO_DATASET = {
    "instream-last": DS + "// DD *\nx\n/*\n",
    "instream-first": "//I DD *\nx\n/*\n" + THEN_DS,
    "data-in-the-middle": DS + "// DD DATA\nx\n/*\n" + THEN_DS,
    "path": DS + "// DD PATH='/u/x'\n",
    "ddname": DS + "// DD DDNAME=LATER\n",
    "instream-after-sysout": "//I DD SYSOUT=A\n// DD *\nx\n/*\n",
}
MIXED_KINDS = {
    "temp-last": DS + "// DD UNIT=SYSDA,SPACE=(TRK,1)\n",
    "temp-first": "//I DD UNIT=SYSDA,SPACE=(TRK,1)\n" + THEN_DS,
    "sysout-last": DS + "// DD SYSOUT=A\n",
    "sysout-first": "//I DD SYSOUT=A\n" + THEN_DS,
}


@pytest.mark.parametrize(
    "dd,match",
    [(d, "names no dataset") for d in NO_DATASET.values()] + [(d, "different kinds") for d in MIXED_KINDS.values()],
    ids=[*NO_DATASET, *MIXED_KINDS],
)
def test_a_concatenation_it_cannot_list_whole_is_refused_by_name(dd, match):
    with pytest.raises(JclDataflowRefused, match=f"A.I: .*{match}"):
        _run(HEAD + "//A EXEC PGM=X\n" + dd, "J", {"A": {"rc": 0}})


def test_a_bypassed_steps_unlisted_concatenation_refuses_nothing():
    text = HEAD + "//Z EXEC PGM=X\n//A EXEC PGM=X,COND=(0,LT,Z)\n" + NO_DATASET["instream-last"]
    assert _run(text, "J", {"Z": {"rc": 4}}) == ({}, {})


def test_a_sysout_dd_repeated_by_steps_that_share_a_name_is_still_answered():
    step = "//A EXEC PGM=X\n//P DD SYSOUT=A\n"
    assert _run(HEAD + step + step, "J", {"A": {"rc": 0}})[0] == {"A.P": {"dd_class": "A"}}


PDS = "//O DD DSN=&&LIB(ONE),DISP=(NEW,PASS),UNIT=SYSDA,SPACE=(TRK,(1,1,1))\n"


def test_members_of_a_temporary_pds_are_one_temporary_created_passed_and_deleted_whole():
    # IBM (DSNAME): `&&LIB(ONE)` and `&&LIB(TWO)` are members of one temporary data set `&&LIB`, not two data sets
    text = HEAD + "//A EXEC PGM=X\n" + PDS
    text += "//B EXEC PGM=X\n//O DD DSN=&&LIB(TWO),DISP=(OLD,PASS)\n"
    text += "//C EXEC PGM=X\n//I DD DSN=&&LIB(TWO),DISP=(OLD,DELETE)\n"
    answers, temps = _run(text, "J", {s: {"rc": 0} for s in "ABC"})
    assert answers["A.O"] == {"datasets": ["&&LIB(ONE)"]}
    assert answers["C.I"] == {"datasets": ["&&LIB(TWO)"]}
    assert temps == {"&&LIB": {"created_by": "A.O", "received_by": ["B.O", "C.I"], "deleted_after": "C"}}


def test_a_member_of_a_deleted_temporary_pds_is_refused_and_a_second_new_pds_is_created_twice():
    gone = HEAD + "//A EXEC PGM=X\n" + PDS + "//B EXEC PGM=X\n//I DD DSN=&&LIB(ONE),DISP=(OLD,DELETE)\n"
    gone += "//C EXEC PGM=X\n//I DD DSN=&&LIB(TWO),DISP=OLD\n"
    with pytest.raises(JclDataflowRefused, match="after it was deleted"):
        _run(gone, "J", {s: {"rc": 0} for s in "ABC"})
    twice = HEAD + "//A EXEC PGM=X\n" + PDS + "//B EXEC PGM=X\n" + PDS.replace("ONE", "TWO")
    with pytest.raises(JclDataflowRefused, match="created twice"):
        _run(twice, "J", {"A": {"rc": 0}, "B": {"rc": 0}})


def test_a_whole_temporary_pds_read_names_the_pds_and_receives_it_whole():
    # IBM (DSNAME): `&&LIB` with no member is the whole temporary partitioned data set the members were created in
    text = HEAD + "//A EXEC PGM=X\n" + PDS + "//B EXEC PGM=X\n//I DD DSN=&&LIB,DISP=(OLD,DELETE)\n"
    answers, temps = _run(text, "J", {s: {"rc": 0} for s in "AB"})
    assert answers["B.I"] == {"datasets": ["&&LIB"]}
    assert temps == {"&&LIB": {"created_by": "A.O", "received_by": ["B.I"], "deleted_after": "B"}}


def test_a_member_written_by_an_abending_step_still_passes_the_temporary_pds_on():
    # IBM (DISP): for a temporary the abnormal-termination disposition is ignored, the normal PASS applies
    text = HEAD + "//A EXEC PGM=X\n//O DD DSN=&&LIB(ONE),DISP=(NEW,PASS,DELETE),UNIT=SYSDA,SPACE=(TRK,(1,1,1))\n"
    text += "//B EXEC PGM=X,COND=EVEN\n//I DD DSN=&&LIB(ONE),DISP=(OLD,DELETE)\n"
    answers, temps = _run(text, "J", {"A": {"abend": "S0C7"}, "B": {"rc": 0}})
    assert answers["B.I"] == {"datasets": ["&&LIB(ONE)"]}
    assert temps["&&LIB"] == {"created_by": "A.O", "received_by": ["B.I"], "deleted_after": "B"}


@pytest.mark.parametrize("operand", ["*", "DATA"])
def test_a_lone_in_stream_dd_is_answered_as_in_stream(operand):
    # #10086: JCL Reference, DD * / DD DATA: an input data set of the step, not an omitted DD
    text = f"//J JOB 1\n//S1 EXEC PGM=POSTIT\n//INFILE DD {operand}\nA\n/*\n//SYSIN DD *\nB\n/*\n"
    answers, temps = _run(text, "J", {"S1": {"rc": 0}})
    assert answers == {"S1.INFILE": {"instream": True}, "S1.SYSIN": {"instream": True}} and temps == {}


def test_a_bypassed_steps_in_stream_dd_has_no_answer():
    text = "//J JOB 1\n//S1 EXEC PGM=POSTIT\n//S2 EXEC PGM=POSTIT,COND=(0,LE)\n//SYSIN DD *\nB\n/*\n"
    assert "S2.SYSIN" not in _run(text, "J", {"S1": {"rc": 0}})[0]


def test_an_in_stream_member_of_a_concatenation_is_still_refused():
    text = "//J JOB 1\n//S1 EXEC PGM=POSTIT\n//IN DD DSN=A.B,DISP=SHR\n//  DD *\nB\n/*\n"
    with pytest.raises(JclDataflowRefused, match="names no dataset"):
        _run(text, "J", {"S1": {"rc": 0}})
