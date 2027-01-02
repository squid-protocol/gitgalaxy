"""#7065: Batch Badlands (estate-crucible) job cases: the committed files are what the level's own JCL states."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/tools"))
sys.path.insert(0, str(ROOT))

import equivalence_forged_spring  # noqa: E402
import equivalence  # noqa: E402
import equivalence_forged_utility  # noqa: E402
import equivalence_job  # noqa: E402
import mainframe_corpus  # noqa: E402
import s2_job_proofs  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import dfsort  # noqa: E402

CASE = ROOT / "tests/equivalence/est-bdld-sort-bdldset"
JOBS = ROOT / "tests/equivalence/jobs"


def test_the_committed_program_is_the_lowering_of_bdldsets_sort():
    lowered = dfsort.cobol_program(dfsort.parse(" SORT FIELDS=(1,10,CH,A)\n"), 40, ["SORTIN"])
    assert (CASE / "DFSORTST.cbl").read_text(encoding="utf-8") == lowered


def test_the_input_can_tell_a_right_sort_from_a_wrong_one():
    rows = (CASE / "sortin.txt").read_text(encoding="utf-8").splitlines()
    keys = [r[:10] for r in rows]
    assert {len(r) for r in rows} == {40}
    assert len(set(keys)) == len(keys), "no EQUALS: equal keys have no promised order (register F4)"
    ebcdic = sorted(keys, key=lambda k: k.encode("cp037"))
    assert keys != ebcdic and ebcdic != sorted(keys), "EBCDIC and ASCII order must differ on these keys"
    assert (JOBS / "bdld-trans-g1.txt").read_bytes() == (CASE / "sortin.txt").read_bytes()


def test_a_crucible_is_found_in_its_own_checkout_and_any_other_corpus_under_the_corpora(tmp_path, monkeypatch):
    monkeypatch.setenv("ESTATE_CRUCIBLE_PATH", str(tmp_path / "crucible"))
    monkeypatch.setenv("GITGALAXY_MAINFRAME_CORPORA", str(tmp_path / "corpora"))
    assert mainframe_corpus.corpus_root("estate-crucible", tmp_path) == tmp_path / "crucible"
    case = json.loads((JOBS / "estate-job-bdldset.json").read_text(encoding="utf-8"))
    assert equivalence_forged_utility.corpus_of(case) == tmp_path / "crucible"
    assert equivalence_forged_utility.corpus_of({"corpus": "zecs"}) == tmp_path / "corpora" / "zecs"


def test_the_file_the_generated_job_writes_is_compared():
    """A plain catalogued data set is compared only when the spec names it: without this the step's return code was all."""
    spec = json.loads((JOBS / "estate-job-bdldset.forged.json").read_text(encoding="utf-8"))
    assert [(f["dd"], f["dataset"]) for f in spec["final_outputs"]] == [("SORTOUT", "PROD.BDLD.SETOUT")]


@pytest.mark.parametrize(
    "case, card, inputs",
    [
        ("est-bdld-sort-bdldnite", " SORT FIELDS=(1,10,CH,A)\n INCLUDE COND=(35,1,CH,EQ,C'A')\n", ["SORTIN"]),
        ("est-bdld-sort-bdldgdg", " SORT FIELDS=(1,10,CH,A)\n", ["SORTIN1", "SORTIN2"]),
        ("est-bdld-sort-bdldchk-chk010", " SORT FIELDS=(1,10,CH,A)\n", ["SORTIN"]),
        ("est-bdld-sort-bdldchk-chk020", " SORT FIELDS=(1,10,CH,D)\n", ["SORTIN"]),
    ],
)
def test_each_committed_sort_is_the_lowering_of_its_jobs_card(case, card, inputs):
    """#12139: BDLDNITE's SORT010 (with INCLUDE), BDLDGDG's GEN010 (a concatenated SORTIN) and BDLDCHK's two sorts."""
    directory = ROOT / "tests/equivalence" / case
    lowered = dfsort.cobol_program(dfsort.parse(card), 40, inputs)
    assert (directory / "DFSORTST.cbl").read_text(encoding="utf-8") == lowered
    rows = [r for dd in inputs for r in (directory / f"{dd.lower()}.txt").read_text(encoding="utf-8").splitlines()]
    keys = [r[:10] for r in rows]
    assert {len(r) for r in rows} == {40}
    assert len(set(keys)) == len(keys), "no EQUALS: equal keys have no promised order (register F4)"
    assert sorted(keys, key=lambda k: k.encode("cp037")) != sorted(keys)


def test_the_committed_join_is_the_lowering_of_bdldut2s_cards():
    """#12139: BDLDUT2's JNK030. The job case is estate-job-bdldut2, recorded as assumed (X93)."""
    directory = ROOT / "tests/equivalence/est-bdld-sort-bdldut2"
    cards = (
        " JOINKEYS F1=SORTJNF1,FIELDS=(1,10,A)\n JOINKEYS F2=SORTJNF2,FIELDS=(1,10,A)\n"
        " REFORMAT FIELDS=(F1:1,40,F2:11,10)\n SORT FIELDS=COPY\n"
        " OUTFIL FNAMES=OUT1,INCLUDE=(35,1,CH,EQ,C'A')\n OUTFIL FNAMES=OUT2,SAVE\n"
    )
    lowered = dfsort.join_program(dfsort.parse(cards), (40, 40))
    assert (directory / "DFSORTST.cbl").read_text(encoding="utf-8") == lowered
    for name in ("sortjnf1", "sortjnf2"):
        rows = (directory / f"{name}.txt").read_text(encoding="utf-8").splitlines()
        keys = [r[:10] for r in rows]
        assert {len(r) for r in rows} == {40}
        assert len(set(keys)) == len(keys), "equal keys have no promised order (register F4)"
        assert sorted(keys, key=lambda k: k.encode("cp037")) != sorted(keys)


def test_bdldnites_sort_input_has_records_the_include_drops():
    statuses = [r[34] for r in (ROOT / "tests/equivalence/est-bdld-sort-bdldnite/sortin.txt").read_text().splitlines()]
    assert "A" in statuses and set(statuses) - {"A"}, "position 35, the byte the JCL reads"


def test_bdldincs_committed_program_is_the_lowering_of_its_iebgener_step():
    """#12139: BDLDINC's INC010 (SYSIN DUMMY) as the plain record copy. ERRMSG's records and LRECL are made up."""
    case = ROOT / "tests/equivalence/est-bdld-gener-bdldinc"
    lowered = dfsort.cobol_program(dfsort.iebgener(), 80, ["SYSUT1"], output="SYSUT2", program_id="IEBGENER")
    assert (case / "IEBGENER.cbl").read_text(encoding="utf-8") == lowered
    assert {len(r) for r in (case / "sysut1.txt").read_text(encoding="utf-8").splitlines()} == {80}


@pytest.mark.parametrize("spooled, status", [(b"a" * 80, "equal"), (b"a" * 79 + b"b", "differs"), (None, "differs")])
def test_the_spool_file_bdldincs_copy_goes_to_is_compared(tmp_path, spooled, status):
    """SYSUT2 is a SYSOUT DD: the spec names its spool file, and other bytes (or none) there must not pass."""
    spec = json.loads((JOBS / "estate-job-bdldinc.forged.json").read_text(encoding="utf-8"))
    (entry,) = spec["final_outputs"]
    chain = tmp_path / entry["case"] / entry["dd"]
    chain.parent.mkdir()
    chain.write_bytes(b"a" * 80)
    left = {} if spooled is None else {"size": len(spooled), "sha256": hashlib.sha256(spooled).hexdigest()}
    got = {entry["dataset"]: left} if left else {}
    run = {"datasets_by_job": {m: {entry["job"]: got} for m in ("strict", "skip")}}
    (row,) = equivalence_forged_spring.compare_final(spec, tmp_path, run)
    assert [row["modes"][m]["status"] for m in ("strict", "skip")] == [status, status]


def test_a_record_with_no_copybook_is_compared_byte_for_byte(tmp_path):
    """#12139: BDLDINC's SYSUT2 has no layout; one wrong byte in it, or a record short, still fails the step."""
    case = json.loads((ROOT / "tests/equivalence/est-bdld-gener-bdldinc/case.json").read_text(encoding="utf-8"))
    cobol = {"SYSUT2": b"a" * 80 + b"b" * 80}
    for java, equal in ((cobol["SYSUT2"], True), (b"a" * 80 + b"b" * 79 + b"c", False), (b"a" * 80, False)):
        run = equivalence.compare_one_run(case, tmp_path, cobol, {"SYSUT2": java}, None)
        assert run["ok"] is equal


@pytest.mark.parametrize(
    ("job", "program_step", "copy_step"), [("out", "OUT010", "OUT020"), ("sys", "SYS010", "SYS020")]
)
def test_the_program_and_copy_jobs_stage_the_file_only_the_copy_reads(job, program_step, copy_step):
    case = json.loads((JOBS / f"estate-job-bdld{job}.json").read_text(encoding="utf-8"))
    forged = case["steps"][0]["forged_job"]
    assert forged["step"] == program_step
    assert forged["whole_job"]["starts"] == {"PROD.BDLD.ERRMSG": {"step": "est-bdld-gener-bdldinc", "dd": "SYSUT1"}}
    assert forged["whole_job"]["writes"][copy_step] == {"step": "est-bdld-gener-bdldinc", "dd": "SYSUT2", "dsn": "*"}
    assert case.get("jcl_only", {}).get("deck", "").endswith("BDLDSYS.jcl") == (job == "sys")


XREFIN_SORT = " SORT FIELDS=(1,10,CH,A)\n INREC FIELDS=(1,40)\n SUM FIELDS=(21,5,ZD)\n OUTREC FIELDS=(1,25,15X)\n"


def test_bdldutils_committed_programs_are_the_lowerings_of_its_steps():
    """#12139: BDLDUTIL's GEN020 (SYSIN DUMMY), ICE030 (COPY with OMIT) and SRT040 (SUM and OUTREC)."""
    ctl, source, target = dfsort.parse_icetool(
        " COPY FROM(INDD) TO(OUTDD) USING(CTL1)\n", {"CTL1CNTL": " OMIT COND=(35,1,CH,EQ,C'X')\n"}
    )
    for case, program, lowered in (
        ("gener", "IEBGENER", dfsort.cobol_program(dfsort.iebgener(), 40, ["SYSUT1"], "SYSUT2", "IEBGENER")),
        ("icetool", "DFSORTST", dfsort.cobol_program(ctl, 40, [source], target)),
        ("sort", "DFSORTST", dfsort.cobol_program(dfsort.parse(XREFIN_SORT), 40, ["SORTIN"])),
    ):
        path = ROOT / f"tests/equivalence/est-bdld-{case}-bdldutil/{program}.cbl"
        assert path.read_text(encoding="utf-8") == lowered


def test_bdldutils_shared_input_loads_a_ksds_the_same_way_in_both_collations():
    """IDCAMS REPRO takes keys in order with no duplicate, and the model orders them as ASCII (register D1)."""
    rows = (JOBS / "bdld-xrefin.txt").read_bytes().splitlines()
    assert (JOBS / "bdld-xrefin.dat").read_bytes() == b"".join(rows), "IDCAMS reads fixed-block bytes"
    keys = [r[:10].decode("ascii") for r in rows]
    assert {len(r) for r in rows} == {40}
    assert keys == sorted(set(keys)) == sorted(set(keys), key=lambda k: k.encode("cp037"))
    assert b"X" in {r[34:35] for r in rows}, "a record ICE030's OMIT drops"


def _bdldut2_idc010() -> dict:
    return json.loads((JOBS / "estate-job-bdldut2.json").read_text(encoding="utf-8"))["steps"][0]


@pytest.mark.parametrize("renamed_to, ok", [("PROD.BDLD.XREF2", True), ("PROD.BDLD.OTHER", False)])
def test_bdldut2s_idc010_leaves_its_records_under_the_new_name(monkeypatch, renamed_to, ok):
    """#12139: the cluster holds the case's records before ALTER NEWNAME, and they are read back under the new name."""
    monkeypatch.setattr(equivalence_job, "_compare_java", lambda *a, **k: None)
    step = _bdldut2_idc010()
    step["idcams"]["dds"]["XREF"]["renamed_to"] = renamed_to
    outputs: dict = {}
    report: dict = {"steps": []}
    assert equivalence_job._idcams_step(step, outputs, report) is ok
    entry = report["steps"][0]
    if ok:
        records = (JOBS / step["inputs"]["XREF"]).read_bytes()
        rows = sorted(records[k : k + 40] for k in range(0, len(records), 40))
        assert outputs[step["case"]]["XREF"] == b"".join(rows)
        assert not entry.get("assumed")
    else:
        assert "was not renamed" in entry["stopped"]


@pytest.mark.parametrize("equal", [True, False])
def test_bdldut2_is_assumed_and_never_proven(equal):
    """#12139: CPY020 is an `ieb` step on an ASSUMED model (register X93), so the job is never proven, and only equal steps
    count it as assumed."""
    info = next(c for c in s2_job_proofs.discover_job_cases() if c["case"] == "estate-job-bdldut2")
    rep = {"steps": [{"case": case, "ok": equal} for case in info["step_cases"]]}
    next(s for s in rep["steps"] if s["case"] == "bdldut2-ieb")["assumed"] = ["X93"]  # as the ieb step reports
    said = "PROVEN" if equal else "NOT_PROVEN"
    row = s2_job_proofs.result_row(info, rep, equal, said, len(info["step_cases"]) if equal else 0)
    assert (row["verdict"], row["passed"], row["proven_jobs"]) == ("ASSUMED", False, [])
    assert row.get("assumed_jobs", []) == (["BDLDUT2"] if equal else [])
    key = ("estate-crucible", "BDLDUT2")
    assert s2_job_proofs.ASSUMED_BLOCKERS[key]["register"] == "X93" and key in s2_job_proofs.ASSUMED_CREDIT
