"""The IDCAMS step model (det/idcams_model.py, #8880): authored decks run against a catalog and a step's datasets --
REPRO both directions, DELETE of a missing cluster with and without SET MAXCC = 0, DEFINE then REPRO, IF on the
condition codes -- and every command or keyword the model does not cover refused by name."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from gitgalaxy.tools.cobol_to_java.det import idcams_model as M
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused

DEFINE = """ DEFINE CLUSTER (NAME(APP.TRAN.VSAM) -
        INDEXED -
        KEYS(4 0) -
        RECORDSIZE(8 8) -
        CYLINDERS(1 1) -
        VOLUMES(VOL001))
"""


def rec(key: str, tail: str = "xxxx") -> bytes:
    return (key + tail).encode()


def ksds(*records: bytes) -> M.Cluster:
    return M.Cluster("APP.TRAN.VSAM", True, 4, 0, 8, 8, list(records))


# -- REPRO, both directions -----------------------------------------------------------------------------------------
def test_repro_a_ksds_to_a_sequential_dataset_in_key_order():
    cat = {"APP.TRAN.VSAM": ksds(rec("0001"), rec("0002"), rec("0009"))}
    dds = {"IN": M.Vsam("APP.TRAN.VSAM"), "OUT": M.Sequential(8, [rec("old!")])}
    r = M.run(" REPRO INFILE(IN) OUTFILE(OUT)\n", cat, dds)
    assert r.rc == 0
    assert r.datasets["OUT"].records == [rec("0001"), rec("0002"), rec("0009")]  # rewritten from the start
    assert dds["OUT"].records == [rec("old!")]  # the caller's datasets are not changed


def test_repro_a_sequential_dataset_into_an_empty_ksds_loads_it_in_key_order():
    cat = {"APP.TRAN.VSAM": ksds()}
    seq = M.Sequential(8, [rec("0003"), rec("0005"), rec("0007")])
    r = M.run(" REPRO INFILE(IN) OUTDATASET(APP.TRAN.VSAM)\n", cat, {"IN": seq})
    assert r.rc == 0 and r.catalog["APP.TRAN.VSAM"].records == seq.records
    assert cat["APP.TRAN.VSAM"].records == []


def test_the_key_is_read_at_its_offset_and_compared_as_bytes():
    cat = {"K": M.Cluster("K", True, 2, 3, 6, 6)}  # key = bytes 4-5
    r = M.run(" REPRO INFILE(IN) OUTDATASET(K)\n", cat, {"IN": M.Sequential(6, [b"zzzAB!", b"yyyAC!", b"xxxBA!"])})
    assert [x[3:5] for x in r.catalog["K"].records] == [b"AB", b"AC", b"BA"]


@pytest.mark.parametrize(
    ("records", "why"),
    [
        ([rec("0002"), rec("0001")], "out of key order"),
        ([rec("0001"), rec("0001", "yyyy")], "duplicate key"),
    ],
)
def test_a_load_out_of_key_order_or_with_a_duplicate_is_refused(records, why):
    with pytest.raises(Refused, match="out of key order or with a duplicate"):
        M.run(
            " REPRO INFILE(IN) OUTDATASET(APP.TRAN.VSAM)\n", {"APP.TRAN.VSAM": ksds()}, {"IN": M.Sequential(8, records)}
        )


def test_repro_an_esds_reads_in_arrival_order_and_appends():
    cat = {"E": M.Cluster("E", False, 0, 0, 8, 8, [rec("0009"), rec("0001")])}
    r = M.run(" REPRO INFILE(IN) OUTFILE(OUT)\n REPRO INFILE(MORE) OUTDATASET(E)\n", cat,
              {"IN": M.Vsam("E"), "OUT": M.Sequential(8), "MORE": M.Sequential(8, [rec("0005")])})  # fmt: skip
    assert r.datasets["OUT"].records == [rec("0009"), rec("0001")]
    assert r.catalog["E"].records == [rec("0009"), rec("0001"), rec("0005")]


def test_repro_a_ksds_into_an_empty_ksds_and_a_sequential_into_a_sequential():
    cat = {"A": M.Cluster("A", True, 4, 0, 8, 8, [rec("0001"), rec("0002")]), "B": M.Cluster("B", True, 4, 0, 8, 8)}
    r = M.run(" REPRO INDATASET(A) OUTDATASET(B)\n REPRO IFILE(S) OFILE(T)\n", cat,
              {"S": M.Sequential(8, [rec("zzzz")]), "T": M.Sequential(8)})  # fmt: skip
    assert r.catalog["B"].records == r.catalog["A"].records and r.datasets["T"].records == [rec("zzzz")]


def test_repro_continuation_and_comments_read_like_det_idcams():
    r = M.run("/* back it up */\n REPRO -\n   INFILE(IN) -\n   OUTFILE(OUT) /* done */\n", {},
              {"IN": M.Sequential(2, [b"ab"]), "OUT": M.Sequential(2)})  # fmt: skip
    assert r.datasets["OUT"].records == [b"ab"]


# -- DELETE and the condition codes ---------------------------------------------------------------------------------
def test_delete_of_a_missing_cluster_is_condition_code_8():
    r = M.run(" DELETE APP.NOT.THERE CLUSTER\n", {})
    assert (r.rc, r.lastcc, r.maxcc) == (8, 8, 8)


def test_delete_of_a_missing_cluster_with_set_maxcc_0_ends_with_return_code_0():
    r = M.run(" DELETE APP.NOT.THERE CLUSTER PURGE\n SET MAXCC = 0\n", {})
    assert (r.rc, r.lastcc, r.maxcc) == (0, 8, 0)  # LASTCC is the DELETE's, MAXCC what SET made it


def test_delete_removes_an_existing_cluster_and_its_records():
    cat = {"APP.TRAN.VSAM": ksds(rec("0001"))}
    r = M.run(" DELETE APP.TRAN.VSAM\n", cat)
    assert r.rc == 0 and r.catalog == {} and "APP.TRAN.VSAM" in cat


def test_the_if_lastcc_idiom_clears_only_a_not_found():
    for cat, rc in (({}, 0), ({"X.Y": M.Cluster("X.Y", False, 0, 0, 4, 4)}, 0)):
        r = M.run(" DELETE X.Y CLUSTER\n IF LASTCC = 8 THEN -\n   SET MAXCC = 0\n", cat)
        assert r.rc == rc
    # a duplicate DEFINE (12) is not cleared by a test for 8
    r = M.run(DEFINE + DEFINE + " IF LASTCC = 8 THEN SET MAXCC = 0\n", {})
    assert (r.rc, r.lastcc) == (12, 12)


def test_if_then_do_end_else_runs_the_branch_the_code_selects():
    deck = " DELETE A.B\n IF MAXCC GT 4 THEN DO\n   DEFINE CLUSTER(NAME(HIT) NONINDEXED RECORDSIZE(4 4))\n END\n ELSE DO\n" \
           "   DEFINE CLUSTER(NAME(MISS) NONINDEXED RECORDSIZE(4 4))\n END\n"  # fmt: skip
    assert set(M.run(deck, {}).catalog) == {"HIT"}
    assert set(M.run(deck, {"A.B": M.Cluster("A.B", False, 0, 0, 4, 4)}).catalog) == {"MISS"}


@pytest.mark.parametrize(("op", "num", "taken"), [("=", 8, True), ("EQ", 4, False), ("NE", 4, True), ("^=", 8, False),
                                                  (">", 7, True), ("GT", 8, False), (">=", 8, True), ("<", 9, True),
                                                  ("LT", 8, False), ("<=", 8, True), ("LE", 7, False)])  # fmt: skip
def test_every_comparison_operator(op, num, taken):
    r = M.run(f" DELETE NONE\n IF LASTCC {op} {num} THEN SET MAXCC = 1\n", {})
    assert r.rc == (1 if taken else 8)


def test_set_maxcc_does_not_hide_a_later_failure():
    r = M.run(" SET MAXCC = 0\n DELETE NONE\n", {})
    assert r.rc == 8


# -- DEFINE then REPRO ----------------------------------------------------------------------------------------------
def test_define_then_repro_loads_the_new_cluster():
    deck = " DELETE APP.TRAN.VSAM CLUSTER\n SET MAXCC = 0\n" + DEFINE + " REPRO INFILE(IN) OUTDATASET(APP.TRAN.VSAM)\n"
    r = M.run(deck, {}, {"IN": M.Sequential(8, [rec("0001"), rec("0002")])})
    assert (r.rc, r.lastcc) == (0, 0)
    c = r.catalog["APP.TRAN.VSAM"]
    assert (c.indexed, c.key_len, c.key_off, c.avg, c.max) == (True, 4, 0, 8, 8) and len(c.records) == 2


def test_define_replaces_nothing_a_duplicate_name_is_condition_code_12():
    cat = {"APP.TRAN.VSAM": ksds(rec("0001"))}
    r = M.run(DEFINE, cat)
    assert r.rc == 12 and r.catalog["APP.TRAN.VSAM"].records == [rec("0001")]


def test_define_a_nonindexed_cluster_is_an_esds_and_indexed_is_the_default():
    r = M.run(" DEFINE CLUSTER(NAME(E) NONINDEXED RECORDSIZE(80 80) TRACKS(1))\n"
              " DEFINE CLUSTER(NAME(K) KEYS(8 2) RECORDSIZE(80 80))\n", {})  # fmt: skip
    assert (
        not r.catalog["E"].indexed
        and r.catalog["K"].indexed
        and (r.catalog["K"].key_off, r.catalog["K"].key_len) == (2, 8)
    )


def test_delete_then_define_then_the_dd_of_the_old_cluster_is_stale():
    cat = {"APP.TRAN.VSAM": ksds(rec("0001"))}
    with pytest.raises(Refused, match="deleted in the step"):
        M.run(" DELETE APP.TRAN.VSAM\n" + DEFINE + " REPRO INFILE(IN) OUTFILE(OUT)\n", cat,
              {"IN": M.Vsam("APP.TRAN.VSAM"), "OUT": M.Sequential(8)})  # fmt: skip


# -- refusals, by name ----------------------------------------------------------------------------------------------
SEQ8 = {"IN": M.Sequential(8, [rec("0001")]), "OUT": M.Sequential(8)}
CAT = {"APP.TRAN.VSAM": ksds(rec("0001")), "V": M.Cluster("V", True, 4, 0, 4, 12, [b"abcd"])}


@pytest.mark.parametrize(
    ("deck", "why"),
    [
        ("", "no IDCAMS command"),
        (" VERIFY DATASET(A.B)\n", "the IDCAMS VERIFY command"),
        (" LISTCAT ALL\n", "an IDCAMS LISTCAT other than"),
        (" LISTCAT ENTRIES(A.B C.D)\n", "without one name"),
        (" LISTCAT ENTRIES(A.B) OUTFILE(OUT)\n", "an IDCAMS LISTCAT other than"),
        (" PRINT INFILE(IN)\n", "the IDCAMS PRINT INFILE parameter"),
        (" PRINT COUNT(1)\n", "without INDATASET"),
        (" PRINT INDATASET(A.B) OUTFILE(OUT)\n", "the IDCAMS PRINT OUTFILE parameter"),
        (" ALTER A.B FREESPACE(10 10)\n", "an IDCAMS ALTER other than"),
        (" ALTER A.B NEWNAME(C.D E.F)\n", "without one name"),
        (" SET LASTCC = 0\n", "only SET MAXCC is modelled"),
        (" SET MAXCC = 17\n", "the model covers 0 to 16"),
        (" SET MAXCC = 0 ELSE\n", "SET"),
        (" END\n", "END with no IF"),
        (" IF LASTCC = 8 THEN DO\n SET MAXCC = 0\n", "DO with no END"),
        (" IF LASTCC = 8\n", "IF with no THEN"),
        (" IF LASTCC = 8 THEN\n", "no command after"),
        (" IF RC = 8 THEN SET MAXCC = 0\n", "IF condition"),
        (" DELETE A.B GDG\n", "DELETE GDG parameter"),
        (" DELETE A.B NONVSAM\n", "DELETE NONVSAM parameter"),
        (" DELETE A.B/PW\n", "no password"),
        (" DELETE CLUSTER\n", "without one entry name"),
        (" DELETE (A.B C.D)\n", "with no keyword before it"),
        (" DELETE 'A.B'\n", "quoted string"),
        (" DEFINE ALIAS(NAME(A) RELATE(B))\n", "DEFINE ALIAS"),
        (" DEFINE GDG(NAME(A) LIMIT(3) EXTENDED)\n", "EXTENDED"),
        (
            " DEFINE CLUSTER(NAME(A) KEYS(4 0) RECORDSIZE(8 8)) -\n DATA(NAME(A.D) KEYS(1 0))\n",
            "on both CLUSTER and DATA",
        ),
        (" DEFINE CLUSTER(NAME(A) KEYS(4 0) RECORDSIZE(8 8)) -\n DATA(NAME(A.D) REUSE)\n", "DATA component operand"),
        (" DEFINE CLUSTER(NAME(A) KEYS(4 0) RECORDSIZE(8 8)) CATALOG(X)\n", "outside CLUSTER"),
        (" DEFINE CLUSTER(NAME(A) LINEAR)\n", "LINEAR parameter"),
        (" DEFINE CLUSTER(NAME(A) KEYS(4 0) SPANNED RECORDSIZE(8 8))\n", "SPANNED parameter"),
        (" DEFINE CLUSTER(NAME(A) KEYS(4 0) INDEXED NONINDEXED RECORDSIZE(8 8))\n", "organisation stated twice"),
        (" DEFINE CLUSTER(KEYS(4 0) RECORDSIZE(8 8))\n", "without a single NAME"),
        (" DEFINE CLUSTER(NAME(A) KEYS(4 0))\n", "without RECORDSIZE"),
        (" DEFINE CLUSTER(NAME(A) RECORDSIZE(8 8))\n", "INDEXED without KEYS"),
        (" DEFINE CLUSTER(NAME(A) KEYS(6 4) RECORDSIZE(8 8))\n", "not inside the shortest record"),
        (" DEFINE CLUSTER(NAME(A) KEYS(4 0) RECORDSIZE(9 8))\n", "average <= maximum"),
        (" DEFINE CLUSTER(NAME(A) NONINDEXED KEYS(4 0) RECORDSIZE(8 8))\n", "NONINDEXED with KEYS"),
        (" DEFINE CLUSTER(NAME(A.1) KEYS(4 0) RECORDSIZE(8 8))\n", "plain data set name"),
        (" REPRO INFILE(IN) OUTFILE(OUT) FROMKEY(1)\n", "REPRO FROMKEY parameter"),
        (" REPRO INFILE(IN) OUTFILE(OUT) SKIP(1)\n", "REPRO SKIP parameter"),
        (" REPRO INFILE(IN) OUTFILE(OUT) COUNT(1)\n", "REPRO COUNT parameter"),
        (" REPRO INFILE(IN) OUTFILE(OUT) REPLACE\n", "REPRO REPLACE parameter"),
        (" REPRO INFILE(IN) OUTFILE(OUT) REUSE\n", "REPRO REUSE parameter"),
        (" REPRO INFILE(IN)\n", "both an input and an output"),
        (" REPRO INFILE(IN) INFILE(IN) OUTFILE(OUT)\n", "names its input twice"),
        (" REPRO INFILE(IN/PW) OUTFILE(OUT)\n", "no password"),
        (" REPRO INFILE(NOPE) OUTFILE(OUT)\n", "not a dataset of the step"),
        (" REPRO INFILE(IN) OUTDATASET(NOPE.NOPE)\n", "not a cluster in the catalog"),
        (" REPRO INFILE(IN) OUTFILE(IN)\n", "onto itself"),
        (" REPRO INDATASET(V) OUTFILE(OUT)\n", "variable-length records"),
        (" REPRO INFILE(IN) OUTDATASET(APP.TRAN.VSAM)\n", "non-empty KSDS"),
        (" REPRO INFILE(SHORT) OUTFILE(OUT)\n", "between record lengths 4 and 8"),
        (" REPRO INFILE(EMPTY) OUTFILE(OUT)\n", "zero records"),
        (" REPRO INFILE(IN) OUTFILE(MOD)\n", "DISP=MOD"),
    ],
)
def test_what_the_model_does_not_cover_is_refused_by_name(deck, why):
    dds = {**SEQ8, "SHORT": M.Sequential(4, [b"abcd"]), "EMPTY": M.Sequential(8), "MOD": M.Sequential(8, [], "MOD")}
    with pytest.raises(Refused, match=why):
        M.run(deck, CAT, dds)


# #12139: estate-crucible BDLDUT2 step IDC010
IDC010 = (
    " LISTCAT ENTRIES(APP.TRAN.VSAM) ALL\n ALTER APP.TRAN.VSAM -\n       NEWNAME(APP.TRAN.VSAM2)\n"
    " PRINT INDATASET(APP.TRAN.VSAM2) COUNT(10)\n"
)


def test_listcat_alter_and_print_find_the_cluster_and_rename_it():
    r = M.run(IDC010, {"APP.TRAN.VSAM": ksds(rec("0001"))}, {})
    assert r.rc == 0 and not r.assumed
    assert list(r.catalog) == ["APP.TRAN.VSAM2"] and r.catalog["APP.TRAN.VSAM2"].name == "APP.TRAN.VSAM2"
    assert r.catalog["APP.TRAN.VSAM2"].records == [rec("0001")]


def test_an_entry_that_is_not_cataloged_gives_an_assumed_code_per_command():
    r = M.run(IDC010, {}, {})
    assert [line.rsplit(" ", 1)[1] for line in r.log] == ["4", "8", "12"] and r.rc == 12
    assert len(r.assumed) == 3 and all("(ASSUMED)" in a for a in r.assumed)


def test_alter_onto_a_cataloged_name_is_an_assumed_code_and_renames_nothing():
    r = M.run(" ALTER APP.TRAN.VSAM NEWNAME(V)\n", CAT, {})
    assert r.rc == 8 and r.assumed and set(r.catalog) == set(CAT)


def test_print_of_an_empty_cluster_is_refused():
    with pytest.raises(Refused, match="an empty cluster"):
        M.run(" PRINT INDATASET(APP.TRAN.VSAM)\n", {"APP.TRAN.VSAM": ksds()}, {})


def test_a_dd_naming_a_cluster_that_is_not_cataloged_is_refused():
    with pytest.raises(Refused, match="not in the catalog"):
        M.run(" REPRO INFILE(IN) OUTFILE(OUT)\n", {}, {"IN": M.Vsam("GONE"), "OUT": M.Sequential(8)})


def test_a_sequential_record_of_the_wrong_length_is_a_caller_bug_not_a_refusal():
    with pytest.raises(ValueError, match="not 8 bytes"):
        M.run(" DELETE A\n", {}, {"IN": M.Sequential(8, [b"short"])})


# ----- #10497: DUSRSECJ's DEFINE parameters, and the IEFBR14 / IEBGENER steps ahead of its IDCAMS steps --------------

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import equivalence_idcams_java as ej_java  # noqa: E402
import equivalence_job as ej_job  # noqa: E402

REUSE = " DEFINE CLUSTER(NAME(A) KEYS(4 0) RECORDSIZE(8 8) REUSE CISZ(8192))\n"
OVER_REUSE = REUSE + " DEFINE AIX(NAME(A.AIX) RELATE(A) KEYS(2 4) RECORDSIZE(20 20))\n"


def test_define_cluster_takes_reuse_and_a_control_interval_size():
    got = M.run(REUSE, {}, {})
    assert got.rc == 0
    assert got.catalog["A"].reusable
    assert not M.run(REUSE.replace("REUSE", "NRUS"), {}, {}).catalog["A"].reusable
    with pytest.raises(Refused, match="stated twice"):
        M.run(REUSE.replace("CISZ(8192)", "NRUS"), {}, {})
    with pytest.raises(Refused, match="CISZ parameter"):
        M.run(REUSE.replace("CISZ(8192)", "CISZ(X)"), {}, {})


def test_an_alternate_index_over_a_reuse_cluster_is_refused():
    with pytest.raises(Refused, match="RELATE.A. is a REUSE cluster"):
        M.run(OVER_REUSE, {}, {})


@pytest.mark.parametrize("deck", [REUSE, OVER_REUSE])
def test_the_java_runtime_reads_reuse_as_the_model_does(deck):
    got = ej_java.compare(deck, {}, {})
    if got is None:
        pytest.skip("no JDK")
    assert got["equal"], got["differs"]


PREDEL = "//PREDEL EXEC PGM=IEFBR14\n//DD01 DD DSN=A.PS,DISP=(MOD,DELETE,DELETE)\n"
GENER = (
    "//STEP01 EXEC PGM=IEBGENER\n"
    "//SYSUT1 DD *\n"
    "KEY1 one\n"
    "KEY2 two\n"
    "/*\n"
    "//SYSUT2 DD DSN=A.PS,DISP=(NEW,CATLG,DELETE),\n"
    "//          DCB=(LRECL=80,RECFM=FB,BLKSIZE=0),SPACE=(TRK,(1,1))\n"
    "//SYSPRINT DD SYSOUT=*\n"
    "//SYSIN DD DUMMY\n"
)
LOAD = (
    "//STEP02 EXEC PGM=IDCAMS\n"
    "//IN DD DSN=A.PS,DISP=SHR\n"
    "//SYSOUT DD SYSOUT=*\n"
    "//SYSIN DD *\n"
    " DEFINE CLUSTER(NAME(A.KSDS) KEYS(4 0) RECORDSIZE(80 80))\n"
    "/*\n"
)


def test_the_utility_steps_leave_the_records_the_idcams_steps_read():
    data, ran, named, rest = ej_job.jcl_utility_steps("//J JOB X\n" + PREDEL + GENER + LOAD)
    assert data == {"A.PS": (80, b"".join(c.ljust(80).encode("cp037") for c in ("KEY1 one", "KEY2 two")))}
    assert ran == ["PREDEL: A.PS deleted", "STEP01: A.PS kept (2 records)"]
    assert named == {"A.PS"}
    assert ej_job.jcl_idcams_steps(rest)[0][1] == {"IN": "A.PS"}  # the SYSOUT DD is spool, not a dataset
    assert ej_job.jcl_utility_steps(LOAD)[3] == LOAD


def test_disp_creates_keeps_and_deletes_and_mod_appends():
    again = GENER.replace("STEP01", "STEP03").replace("(NEW,CATLG,DELETE)", "MOD")
    assert len(ej_job.jcl_utility_steps(GENER + again)[0]["A.PS"][1]) == 4 * 80
    # DISP not coded is NEW,DELETE: nothing is left
    assert ej_job.jcl_utility_steps(PREDEL.replace(",DISP=(MOD,DELETE,DELETE)", ""))[0] == {}
    copy = (
        "//STEP04 EXEC PGM=IEBGENER\n//SYSUT1 DD DSN=A.PS,DISP=(OLD,DELETE)\n//SYSUT2 DD DSN=B.PS,DISP=(,CATLG)\n"
        "//SYSPRINT DD SYSOUT=*\n//SYSIN DD DUMMY\n"
    )
    left = ej_job.jcl_utility_steps(GENER + copy)[0]
    assert list(left) == ["B.PS"] and len(left["B.PS"][1]) == 2 * 80
    empty = GENER.replace("*\nKEY1 one\nKEY2 two\n/*", "DUMMY")
    assert ej_job.jcl_utility_steps(empty)[0] == {"A.PS": (80, b"")}


@pytest.mark.parametrize(
    "jcl, refused",
    [
        (GENER + GENER, "DISP=NEW of A.PS, which exists"),
        (PREDEL.replace("(MOD,DELETE,DELETE)", "OLD"), "no earlier step left"),
        (PREDEL.replace("(MOD,DELETE,DELETE)", "(MOD,PASS)"), "is not modelled"),
        (PREDEL.replace("PGM=IEFBR14", "PGM=IEFBR14,COND=(0,NE)"), "EXEC COND on a IEFBR14 step"),
        (PREDEL.replace("DSN=A.PS", "DSN=&&T"), "temporary, member"),
        (GENER.replace("DD DUMMY", "DD *\n GENERATE MAXFLDS=1\n/*"), "IEBGENER GENERATE statement"),
        (GENER.replace("DD DUMMY", "DD DSN=C.CNTL,DISP=SHR"), "neither DUMMY nor in-stream"),
        (GENER.replace("LRECL=80", "LRECL=100"), "record length"),
        (GENER.replace("RECFM=FB", "RECFM=VB"), "only fixed-length"),
        (GENER.replace("KEY1 one", "KEY1 \u00e9"), "not an ASCII card image"),
        (GENER.replace("//SYSPRINT DD SYSOUT=*\n", ""), "IEBGENER takes"),
    ],
)
def test_what_the_utility_steps_do_not_cover_is_refused_by_name(jcl, refused):
    with pytest.raises((Refused, ej_job.Unsupported), match=refused):
        ej_job.jcl_utility_steps(jcl)


def test_a_utility_step_after_an_idcams_step_is_still_refused():
    rest = ej_job.jcl_utility_steps(PREDEL + LOAD + GENER)[3]
    with pytest.raises(ej_job.Unsupported, match="only an unconditional EXEC PGM=IDCAMS"):
        ej_job.jcl_idcams_steps(rest)


def test_the_dusrsecj_case_is_a_job_of_idcams_steps_the_readers_accept():
    job = json.loads((TOOLS.parent / "equivalence" / "jobs" / "carddemo-job-dusrsecj.json").read_text("utf-8"))
    # #11323: the case leaves its cluster to the JCL, which the runner reads from the corpus clone
    clone = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", "")) / job["corpus"]
    if not clone.is_dir():
        pytest.skip("needs the CardDemo clone to read the DD wiring from its JCL")
    job = ej_job.read_dd_wiring(job, clone)
    ej_job.check_job(job, ej_job.load_steps(job, None))


# ----- #10497: ESDSRRDS's DEFINE CLUSTER NUMBERED, a fixed-length RRDS -----------------------------------------------

RRDS = " DEFINE CLUSTER(NAME(R) NUMBERED RECORDSIZE(8 8))\n"
FILL = RRDS + " REPRO INFILE(IN) OUTDATASET(R)\n"
UNSORTED = {"IN": M.Sequential(8, [rec("0009"), rec("0001"), rec("0009")]), "OUT": M.Sequential(8)}


@pytest.mark.parametrize("word", ["NUMBERED", "NUMD"])
def test_a_numbered_cluster_loads_in_input_order_and_reads_back_in_it(word):
    deck = FILL.replace("NUMBERED", word) + " REPRO INDATASET(R) OUTFILE(OUT)\n"
    got = M.run(deck, {}, UNSORTED)
    assert got.rc == 0 and got.catalog["R"].numbered and not got.catalog["R"].indexed
    assert got.log[0].startswith("DEFINE CLUSTER R NUMBERED")
    assert got.catalog["R"].records == got.datasets["OUT"].records == UNSORTED["IN"].records
    assert not M.run(RRDS.replace("NUMBERED", "NONINDEXED"), {}, {}).catalog["R"].numbered


RRDS_REFUSALS = [
    (RRDS.replace("NUMBERED", "NUMBERED KEYS(4 0)"), "NUMBERED with KEYS"),
    (RRDS.replace("(8 8)", "(4 8)"), "variable-length RRDS"),
    (FILL + " REPRO INFILE(IN) OUTDATASET(R)\n", "non-empty RRDS"),
    (RRDS + " DEFINE AIX(NAME(R.AIX) RELATE(R) KEYS(2 4) RECORDSIZE(20 20))\n", "or an RRDS"),
]


@pytest.mark.parametrize(("deck", "why"), RRDS_REFUSALS)
def test_what_an_rrds_does_not_cover_is_refused_by_name(deck, why):
    with pytest.raises(Refused, match=why):
        M.run(deck, {}, UNSORTED)


@pytest.mark.parametrize("deck", [FILL + " REPRO INDATASET(R) OUTFILE(OUT)\n", *(d for d, _ in RRDS_REFUSALS)])
def test_the_java_runtime_reads_numbered_as_the_model_does(deck):
    got = ej_java.compare(deck, {}, UNSORTED)
    if got is None:
        pytest.skip("no JDK")
    assert got["equal"], got["differs"]


# ----- #10497: DEFGDGD's DEFINE GENERATIONDATAGROUP (SC23-6846-60) ----------------------------------------------------

GDG = " DEFINE GENERATIONDATAGROUP -\n   (NAME(APP.BKUP) -\n    LIMIT(5) -\n    SCRATCH -\n   )\n"


@pytest.mark.parametrize(
    ("deck", "entry"),
    [
        (GDG, M.Gdg("APP.BKUP", 5, True, False)),
        (" DEFINE GDG(NAME(APP.BKUP) LIM(1))\n", M.Gdg("APP.BKUP", 1, False, False)),
        (" DEFINE GDG(NAME(APP.BKUP) LIMIT(255) NSCR EMP)\n", M.Gdg("APP.BKUP", 255, False, True)),
        (" DEFINE GDG(NAME(APP.BKUP) LIMIT(2) SCR NEMP)\n", M.Gdg("APP.BKUP", 2, True, False)),
    ],
)
def test_define_gdg_catalogs_a_base(deck, entry):
    got = M.run(deck, {}, {})
    assert got.rc == 0 and got.catalog["APP.BKUP"] == entry


def test_a_second_define_of_a_base_ends_12():
    got = M.run(GDG + GDG, {}, {})
    assert got.rc == 12 and "duplicate data set name" in got.log[-1]


@pytest.mark.parametrize(
    ("deck", "why"),
    [
        (" DEFINE GDG(NAME(A))\n", "without a single LIMIT"),
        (" DEFINE GDG(LIMIT(3))\n", "without a single NAME"),
        (" DEFINE GDG(NAME(A) LIMIT(0))\n", "outside 1..255"),
        (" DEFINE GDG(NAME(A) LIMIT(256))\n", "outside 1..255"),
        (" DEFINE GDG(NAME(A) LIMIT(3) PURGE)\n", "PURGE"),
        (" DEFINE GDG(NAME(A) LIMIT(3) FIFO)\n", "FIFO"),
        (" DEFINE GDG(NAME(A) LIMIT(3) TRK(1 1))\n", "TRK"),
        (" DEFINE GDG(NAME(A) LIMIT(3)) DATA(NAME(A.D))\n", "DATA"),
        (GDG + " DELETE APP.BKUP\n", "generation data group base"),
        (GDG + " REPRO INFILE(IN) OUTDATASET(APP.BKUP)\n", "generation data group base"),
    ],
)
def test_what_a_gdg_does_not_cover_is_refused_by_name(deck, why):
    with pytest.raises(Refused, match=why):
        M.run(deck, {}, SEQ8)


@pytest.mark.parametrize("deck", [GDG + GDG, " DEFINE GDG(NAME(APP.BKUP) LIM(255) EMPTY)\n"])
def test_the_java_step_catalogs_a_base_as_the_model_does(deck):
    got = ej_java.compare(deck, {}, {})
    if got is None:
        pytest.skip("no JDK")
    assert got["equal"], got["differs"]


# ----- #11322: GENAVSAM's deck states KEYS / RECORDSIZE on the DATA component and writes VOLUME -----------------------


def _data_define(cluster: str = "", data: str = "") -> str:
    return f" DEFINE CLUSTER (NAME(A.K) {cluster}) -\n  DATA (NAME(A.K.D) {data})\n"


DATA_ACCEPTED = [
    _data_define(data="KEYS(4 0) RECORDSIZE(8 8)"),
    _data_define("KEYS(4 0)", "RECSZ(8 8)"),
    _data_define("VOLUME(AAAAAA)", "KEYS(4 0) RECORDSIZE(8 8)"),
]
DATA_REFUSED = [
    (_data_define("KEYS(4 0)", "KEYS(4 0) RECORDSIZE(8 8)"), "which wins"),
    (_data_define("RECORDSIZE(8 8)", "KEYS(4 0) RECORDSIZE(8 8)"), "which wins"),
    (_data_define(data="KEYS(4 0) KEYS(4 0) RECORDSIZE(8 8)"), "twice"),
]


@pytest.mark.parametrize("deck", DATA_ACCEPTED)
def test_keys_and_record_size_are_taken_from_the_data_component(deck):
    made = M.run(deck, {}, {}).catalog["A.K"]
    assert (made.key_len, made.key_off, made.avg, made.max) == (4, 0, 8, 8)


@pytest.mark.parametrize(("deck", "why"), DATA_REFUSED)
def test_a_data_component_attribute_stated_twice_is_refused(deck, why):
    with pytest.raises(Refused, match=why):
        M.run(deck, {}, {})


@pytest.mark.parametrize("deck", [*DATA_ACCEPTED, *(d for d, _ in DATA_REFUSED)])
def test_the_java_runtime_reads_the_data_component_as_the_model_does(deck):
    got = ej_java.compare(deck, {}, {})
    if got is None:
        pytest.skip("no JDK")
    assert got["equal"], got["differs"]
