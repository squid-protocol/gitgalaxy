"""#11323: the spec of a one-step IDCAMS job case is derived from the case and its JCL, or refused by name."""

import hashlib

import equivalence_forged_spring as spring
import equivalence_forged_utility as u
import pytest

JCL = """//LOAD JOB 'X'
//STEP05 EXEC PGM=IDCAMS
//IN       DD DISP=SHR,DSN=APP.IN.PS
//OUT      DD DISP=OLD,DSN=APP.OUT.KSDS
//SYSIN    DD *
   REPRO INFILE(IN) OUTFILE(OUT)
/*
"""


def test_the_jcl_states_the_steps_and_the_data_sets():
    steps, dds = u.jcl_facts(JCL)
    assert steps == ["STEP05"]
    assert dds == {"IN": "APP.IN.PS", "OUT": "APP.OUT.KSDS", "STEP05.IN": "APP.IN.PS", "STEP05.OUT": "APP.OUT.KSDS"}


def test_a_dd_two_steps_give_two_data_sets_has_no_bare_name():
    _, dds = u.jcl_facts(JCL + "//STEP10 EXEC PGM=IDCAMS\n//IN DD DSN=APP.OTHER\n")
    assert "IN" not in dds and (dds["STEP05.IN"], dds["STEP10.IN"]) == ("APP.IN.PS", "APP.OTHER")


def test_a_procedure_call_is_refused():
    with pytest.raises(u.NotDerivable, match="procedure"):
        u.jcl_facts(JCL + "//STEP10 EXEC PROC=REPROC\n")


CARDS = """//MAKE JOB 'X'
//STEP01 EXEC PGM=IEBGENER
//SYSUT1   DD *
A CARD
/*
//SYSUT2   DD DSN=APP.IN.PS,DISP=(NEW,CATLG,DELETE)
"""


def _derive(tmp_path, jcl, dds, **step):
    (tmp_path / "jcl").mkdir()
    (tmp_path / "jcl/L.jcl").write_text(jcl)
    steps = [{"case": "a", "idcams": {"deck": "@corpus/jcl/L.jcl", "dds": dds}, **step}]
    return u.derive({"job": "MAKE", "corpus": "c", "steps": steps}, tmp_path)


KSDS = {"OUT": {"cluster": "APP.OUT.KSDS", "reclen": 80, "keys": [{"offset": 0, "length": 8}]}}


def test_only_a_step_copying_in_stream_cards_makes_its_input():
    assert u.instream_copies(CARDS) == {"APP.IN.PS"}
    assert u.instream_copies(CARDS.replace("DD *", "DD DSN=APP.SRC")) == set()
    assert u.instream_copies(CARDS.replace("IEBGENER", "OTHER")) == set()


def test_an_input_the_job_makes_is_compared_and_never_seeded(tmp_path):
    jcl = CARDS + JCL.split("\n", 1)[1]
    spec = _derive(tmp_path, jcl, {"IN": {"reclen": 80}, **KSDS})
    assert spec["datasets"] == {}
    assert [(f["dd"], f["dataset"], f["text"]) for f in spec["final_outputs"]] == [
        ("IN", "APP.IN.PS", "cp037"),
        ("OUT", "APP.OUT.KSDS", "cp037"),
    ]


def test_an_input_nothing_makes_or_ships_is_refused(tmp_path):
    with pytest.raises(u.NotDerivable, match="no shipped input"):
        _derive(tmp_path, JCL.replace("LOAD JOB", "MAKE JOB"), {"IN": {"reclen": 80}, **KSDS})


def test_text_is_compared_across_code_pages_and_a_changed_byte_differs(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a/OUT").write_bytes("CARD".encode("cp037"))
    final = {"case": "a", "dd": "OUT", "job": "J", "dataset": "D", "text": "cp037"}

    def status(got: bytes, **change) -> str:
        left = {"size": len(got), "sha256": hashlib.sha256(got).hexdigest()}
        run = {"datasets_by_job": {m: {"J": {"D": left}} for m in ("strict", "skip")}}
        (row,) = spring.compare_final({"final_outputs": [{**final, **change}]}, tmp_path, run)
        return row["modes"]["strict"]["status"]

    assert status(b"CARD") == "equal"
    assert status(b"CARE") == "differs"
    assert status(b"CARD", text=None) == "differs"


@pytest.mark.parametrize(
    "steps",
    [
        [{"case": "a"}],
        [{"case": "a", "idcams": {}}, {"case": "b", "idcams": {}}],
        [{"case": "a", "idcams": {}, "assume": ["IDC1646I"]}],
        [{"case": "a", "idcams": {"deck": "local.idc", "dds": {}}}],
    ],
)
def test_a_case_that_is_not_one_whole_idcams_member_is_refused(steps, tmp_path):
    with pytest.raises(u.NotDerivable):
        u.derive({"job": "J", "corpus": "c", "steps": steps}, tmp_path)


def test_a_case_that_runs_a_program_names_no_corpus():
    with pytest.raises(u.NotDerivable, match="program step"):
        u.corpus_of({"steps": []})


def test_a_path_is_compared_by_its_name(tmp_path):
    path = {"P": {"path": "APP.AIX.PATH", "reclen": 80}}
    (tmp_path / "in").write_bytes(b"")
    spec = _derive(tmp_path, JCL, {"IN": {"reclen": 80}, **KSDS, **path}, inputs={"IN": "@corpus/in"})
    assert [f["dataset"] for f in spec["final_outputs"]] == ["APP.OUT.KSDS", "APP.AIX.PATH"]


@pytest.mark.parametrize(("disp", "staged"), [("OLD", True), ("(SHR,KEEP)", True), ("(NEW,CATLG)", False)])
def test_a_made_up_input_is_text_and_an_output_the_jcl_takes_as_existing_starts_empty(tmp_path, disp, staged):
    spec = _derive(
        tmp_path,
        JCL.replace("DISP=OLD", f"DISP={disp}"),
        {"IN": {"reclen": 80}, "OUT": {"reclen": 80, "compare": True}},
        made_up={"IN": {"dsn": "APP.IN.PS", "file": "x.txt", "why": "w"}},
    )
    assert spec["datasets"]["APP.IN.PS"]["text"] == "cp037"
    assert spec["datasets"].get("APP.OUT.KSDS", {}).get("empty", False) is staged
    assert [f["dataset"] for f in spec["final_outputs"]] == ["APP.OUT.KSDS"]


def test_sources_are_seeded_and_install_tokens_travel_with_the_spec(tmp_path):
    (tmp_path / "jcl").mkdir()
    (tmp_path / "jcl/G.jcl").write_text(JCL.replace("APP.", "<HLQ>."))
    idcams = {
        "deck": "@corpus/jcl/G.jcl",
        "dds": {},
        "tokens": {"<HLQ>": "APP"},
        "sources": {"APP.IN.PS": {"file": "@corpus/d/in", "reclen": 60}},
        "generations": {"APP.BKUP": {"reclen": 60}},
    }
    spec = u.derive({"job": "G", "corpus": "c", "steps": [{"case": "a", "idcams": idcams}]}, tmp_path)
    assert spec["tokens"] == {"<HLQ>": "APP"}
    assert spec["datasets"]["APP.IN.PS"]["bytes"] == str(tmp_path / "d/in")
    assert spec["final_outputs"] == []  # the generations are compared from the chain's own record of them


def test_a_text_seed_is_encoded_and_a_short_line_is_refused(tmp_path):
    (tmp_path / "t").write_text("ABCD\nEFGH\n")
    seed = {"lrecl": 4, "bytes": str(tmp_path / "t"), "text": "cp037"}
    spring.seed_datasets({"A": seed, "B": {"lrecl": 4, "empty": True}}, tmp_path)
    assert (tmp_path / "A").read_bytes() == "ABCDEFGH".encode("cp037")
    assert (tmp_path / "B").read_bytes() == b""
    (tmp_path / "t").write_text("ABC\n")
    with pytest.raises(ValueError, match="not 4 characters"):
        spring.seed_datasets({"A": seed}, tmp_path)
