"""#10496: BLDINDEX over RECORDSIZE (IDC1646I) runs only as a stated assumption, and an assumption is never a proof.

IBM says the alternate index record is created with the pointers that fit; it states no condition code and no rule for
which ones. By default the model and the Java step refuse. A caller that opts in gets the ASSUMED outcome (register F4:
the first pointers that fit, in base order, condition code 4), named in the result, and the S2 record credits nothing
that rests on it."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import equivalence_idcams_java as eij
import s2_job_proofs as s2

from gitgalaxy.tools.cobol_to_java.det import idcams_model as M
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused

BASE, AIX, PATH = "APP.TRAN.VSAM", "APP.TRAN.VSAM.AIX", "APP.TRAN.VSAM.AIX.PATH"
ASSUME = ("IDC1646I",)
# primary key (6), alternate key (4), filler; held here in arrival order, which is not primary-key order
ARRIVAL = [
    b"K00005AAAA..",
    b"K00002BBBB..",
    b"K00001AAAA..",
    b"K00006CCCC..",
    b"K00003AAAA..",
    b"K00004BBBB..",
]
POINTER = {"ksds": 6, "esds": 4}  # the base's primary key, or its RBA


def _catalog(kind: str) -> dict:
    if kind == "ksds":
        return {BASE: M.Cluster(BASE, True, 6, 0, 12, 12, sorted(ARRIVAL))}
    return {BASE: M.Cluster(BASE, False, 0, 0, 12, 12, list(ARRIVAL))}


def _deck(maximum: int, unique: str = "") -> str:
    return (
        f" DEFINE ALTERNATEINDEX (NAME({AIX}) RELATE({BASE}) -\n KEYS(4 6) {unique} -\n"
        f" RECORDSIZE({maximum} {maximum}))\n DEFINE PATH (NAME({PATH}) PATHENTRY({AIX}))\n"
        f" BLDINDEX INDATASET({BASE}) OUTDATASET({AIX})\n"
    )


def _size(kind: str, pointers: int) -> int:
    return 5 + 4 + pointers * POINTER[kind]  # SC23-6846: 5 + AIXKL + n x BCKL


def _first_of_each_key(rows: list[bytes], keep: int) -> list[bytes]:
    out: list[bytes] = []
    for key in (b"AAAA", b"BBBB", b"CCCC"):
        out += [r for r in rows if r[6:10] == key][:keep]
    return out


@pytest.mark.parametrize("kind", ["ksds", "esds"])
def test_a_record_that_exactly_fits_is_not_an_assumption(kind):
    for assume in ((), ASSUME):
        r = M.run(_deck(_size(kind, 3)), _catalog(kind), assume=assume)
        assert (r.rc, r.assumed, r.catalog[AIX].keep) == (0, [], 0)
        assert len(M.path_records(r.catalog, PATH)) == len(ARRIVAL)


@pytest.mark.parametrize("kind", ["ksds", "esds"])
@pytest.mark.parametrize(
    ("keep", "short", "over"),
    [(2, 1, 1), (1, 0, 2)],  # one byte under three pointers; room for exactly one
)
def test_the_assumed_outcome_keeps_the_first_pointers_that_fit_in_base_order(kind, keep, short, over):
    maximum = _size(kind, 3) - short if keep == 2 else _size(kind, keep)
    r = M.run(_deck(maximum), _catalog(kind), assume=ASSUME)
    assert (r.rc, r.catalog[AIX].keep, len(r.assumed)) == (4, keep, 1)
    assert r.assumed[0].startswith(f"ASSUMED IDC1646I {AIX}: {over} keys over") and r.assumed[0] in r.log
    held = _catalog(kind)[BASE].records
    assert M.path_records(r.catalog, PATH) == _first_of_each_key(held, keep)
    assert r.catalog[BASE].records == held  # only the index is short; the base keeps every record


@pytest.mark.parametrize("kind", ["ksds", "esds"])
def test_refused_by_default_and_when_not_one_pointer_fits(kind):
    with pytest.raises(Refused, match="IDC1646I"):
        M.run(_deck(_size(kind, 2)), _catalog(kind))
    with pytest.raises(Refused, match="IDC1646I"):
        M.run(_deck(_size(kind, 1) - 1), _catalog(kind), assume=ASSUME)


def test_the_assumption_lifts_nothing_else():
    with pytest.raises(Refused, match="IDC1645I"):
        M.run(_deck(80, "UNIQUEKEY"), _catalog("ksds"), assume=ASSUME)
    with pytest.raises(ValueError, match="IDC1645I"):
        M.run(_deck(80), _catalog("ksds"), assume=("IDC1645I",))


@pytest.mark.parametrize("kind", ["ksds", "esds"])
@pytest.mark.parametrize(
    ("pointers", "assume"),
    [(3, ASSUME), (2, ASSUME), (2, ()), (0, ASSUME)],  # fits, short, refused by default, none fits
)
def test_the_java_step_says_what_the_model_says(kind, pointers, assume):
    got = eij.compare(_deck(_size(kind, pointers)), _catalog(kind), {}, assume=assume)
    if got is None:
        pytest.skip("no JDK")
    assert got["equal"], got["differs"]


# -- the S2 record -----------------------------------------------------------------------------------------------

INFO = {
    "case": "chain",
    "corpus": "estate",
    "declared_jobs": ["FIRST", "INDEX", "LAST"],
    "steps": 3,
    "step_cases": ["a", "b", "c"],
    "step_jobs": ["FIRST", "INDEX", "LAST"],
}


def _report(**middle) -> dict:
    return {"proven": False, "steps": [{"case": "a", "ok": True}, {"case": "b", **middle}, {"case": "c", "ok": True}]}


def test_an_assumed_step_credits_neither_its_job_nor_a_later_one():
    rep = _report(ok=True, assumed=["ASSUMED IDC1646I"])
    assert s2.jobs_from_report(INFO, rep) == (["FIRST"], [])
    for passed in (True, False):  # whatever the runner's exit code said
        row = s2.result_row(INFO, rep, passed, "PROVEN" if passed else "NOT_PROVEN", 2)
        assert (row["verdict"], row["passed"]) == ("ASSUMED", False)
        assert (row["proven_jobs"], row["failed_jobs"], row["assumed_jobs"]) == (["FIRST"], [], ["INDEX"])
    elsewhere = {"corpus": "estate", "proven_jobs": ["INDEX", "LAST"]}  # another case cannot restore the job
    assert s2.proven_jobs_by_estate([row, elsewhere]) == {"estate": ["FIRST", "LAST"]}


def test_an_assumed_step_that_was_not_equal_is_still_a_failure():
    rep = _report(ok=False, assumed=["ASSUMED IDC1646I"])
    assert s2.jobs_from_report(INFO, rep) == (["FIRST"], ["INDEX"])


def test_a_row_without_an_assumption_is_unchanged():
    row = s2.result_row(INFO, _report(ok=True), True, "PROVEN", 3)
    assert (row["verdict"], row["passed"]) == ("PROVEN", True) and "assumed_jobs" not in row
    assert row["proven_jobs"] == ["FIRST", "INDEX", "LAST"]


def test_a_run_that_exits_zero_on_an_assumption_is_not_recorded_as_a_pass(tmp_path, monkeypatch):
    def fake_run(cmd, **_kw):
        keep = Path(cmd[-1])
        keep.mkdir(parents=True)
        (keep / "report.json").write_text(json.dumps(_report(ok=True, assumed=["x"])), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(s2.subprocess, "run", fake_run)
    row = s2.run_job_case(INFO, tmp_path)
    assert (row["verdict"], row["passed"], row["steps_passed"]) == ("ASSUMED", False, 2)
