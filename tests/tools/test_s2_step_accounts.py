"""Every `EXEC` step of an S2 job case's JCL is run, assumed, bypassed or a listed gap (#12139)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import mainframe_corpus
import s1_wired
import s2_job_proofs as s2
import s2_step_accounts as acct

CASES = s2.discover_job_cases()


def _account(name: str, job: str, edit=None) -> dict[str, str]:
    """step -> how, for one job of one committed case, its declaration changed by `edit`."""
    data = json.loads((s2.JOB_CASES / f"{name}.json").read_text(encoding="utf-8"))
    data.setdefault("job", name)
    if edit:
        edit(data)
    case = next(c for c in CASES if c["case"] == name)
    members = acct.load_fixture()[case["corpus"]][job]
    (member,) = acct.pick_member(data, members)
    return {step: how for step, how, _ in acct.account(data, job, member, members[member])}


def _without(case: str):
    def edit(data):
        data["steps"] = [s for s in data["steps"] if s["case"] != case]

    return edit


def test_every_job_case_accounts_for_every_jcl_step():
    rows, problems = acct.evaluate(acct.load_fixture(), CASES)
    assert problems == []
    # the only cases with no row name no JCL job at all, just their own chain
    chains = {
        c["case"] for c in CASES if set(c["declared_jobs"]) | set(c["step_jobs"]) <= acct.NO_JCL.get(c["case"], set())
    }
    assert {r[0] for r in rows} == {c["case"] for c in CASES} - chains
    assert {r[3] for r in rows} <= {"run", "assumed", "bypass", "gap"}


def test_a_dropped_case_step_is_a_gap():
    assert _account("carddemo-nightly", "COMBTRAN")["STEP10"] == "run"
    assert _account("carddemo-nightly", "COMBTRAN", _without("combtran-step10-idcams"))["STEP10"] == "gap"


def test_a_dropped_assumption_is_a_gap():
    without = _without("bdldut2-ieb")

    def assume(data):
        without(data)
        data["assumed_steps"] = {"CPY020": "X93"}

    assert _account("estate-job-bdldut2", "BDLDUT2")["CPY020"] == "run"
    assert _account("estate-job-bdldut2", "BDLDUT2", assume)["CPY020"] == "assumed"
    assert _account("estate-job-bdldut2", "BDLDUT2", without)["CPY020"] == "gap"


def test_a_stale_known_gap_fails(monkeypatch):
    stale = ("carddemo-nightly", "COMBTRAN", "STEP10")
    monkeypatch.setitem(acct.KNOWN_GAPS, stale, "not a gap")
    _, problems = acct.evaluate(acct.load_fixture(), CASES)
    assert problems == [f"KNOWN_GAPS {stale} is no longer a gap: delete it"]


def test_a_job_the_fixture_lacks_fails():
    _, problems = acct.evaluate({}, [c for c in CASES if c["case"] == "estate-job-bdldut2"])
    assert any("no JCL of job BDLDUT2" in p for p in problems)


def test_iefbr14_is_unread_only_when_no_step_reads_its_datasets():
    delete = ("CLEAN", "A.B", "MOD", "DELETE")
    assert acct.unread_iefbr14("CLEAN", [delete, ("LOAD", "A.B", "NEW", "CATLG")])
    assert not acct.unread_iefbr14("CLEAN", [delete, ("READ", "A.B", "SHR", "")])
    assert not acct.unread_iefbr14("ALLOC", [("ALLOC", "A.B", "NEW", "CATLG"), ("READ", "A.B", "SHR", "")])


def test_commands_names_what_each_idcams_command_acts_on():
    deck = (
        " DELETE A.B CLUSTER\n DEFINE CLUSTER (NAME(A.B) -\n   RECORDSIZE(10 10))\n"
        " REPRO INFILE(X) OUTFILE(Y)\n DELETE\n"
    )
    assert acct.commands(deck) == ["DELETE A.B", "DEFINE CLUSTER A.B"]


def _corpora_or_skip() -> Path:
    """The burned corpora, the level estate's checkout among them; skips on a machine without them."""
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or "not-set")
    wanted = set(acct.wanted_jobs(CASES))
    if not all((corpora / corpus).is_dir() for corpus in wanted - {s1_wired.LEVEL_ESTATE}):
        pytest.skip("needs the burned corpora (GITGALAXY_MAINFRAME_CORPORA)")
    if s1_wired.LEVEL_ESTATE in wanted:
        entry = mainframe_corpus.select([s1_wired.LEVEL_ESTATE])[0]
        try:
            mainframe_corpus.require_clone(entry)
        except SystemExit as missing:
            pytest.skip(str(missing))
    return corpora


def test_the_fixture_matches_the_corpora():
    corpora = _corpora_or_skip()
    names = {(c["corpus"], n) for c in CASES for n in acct.NO_JCL.get(c["case"], ())}
    with_jcl = {(corpus, job) for corpus, jobs in acct.jcl_steps(CASES, corpora).items() for job in jobs}
    assert not names & with_jcl
    assert acct.FIXTURE.read_text(encoding="utf-8") == acct.fixture_text(acct.jcl_steps(CASES, corpora)), (
        "run python tests/tools/s2_step_accounts.py --write"
    )
