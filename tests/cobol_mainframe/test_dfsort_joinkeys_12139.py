"""#12139: a DFSORT JOINKEYS / REFORMAT / OUTFIL step (BDLDUT2 JNK030) lowered to a COBOL program (det/dfsort.py
`join_program`): the parser and its refusals, the forge wiring with the record length taken from an IEBGENER copy
(register X95, ASSUMED), and the program run -- the det port's Java, and GnuCOBOL when the e2e environment is on."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from test_det_programs import _cobol
from test_dfsort_4268 import _java_step

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.det import dfsort as D
from gitgalaxy.tools.cobol_to_java.java_target import load_target

# estate-crucible BDLDUT2 JNK030
CARDS = """ JOINKEYS F1=SORTJNF1,FIELDS=(1,10,A)
 JOINKEYS F2=SORTJNF2,FIELDS=(1,10,A)
 REFORMAT FIELDS=(F1:1,40,F2:11,10)
 SORT FIELDS=COPY
 OUTFIL FNAMES=OUT1,INCLUDE=(35,1,CH,EQ,C'A')
 OUTFIL FNAMES=OUT2,SAVE
"""


def _record(key: str, flag: str, fill: str) -> bytes:
    return (key.ljust(10) + fill * 24 + flag + fill * 5).encode("ascii")


def _inputs() -> dict[str, bytes]:
    """Unordered keys, a key on one side only (each side), and a record repeated on each side of one key."""
    one = [_record("K3", "A", "c"), _record("K1", "A", "a"), _record("K9", "A", "z"), _record("K2", "B", "b")]
    two = [_record("K2", "x", "2"), _record("K0", "x", "0"), _record("K3", "x", "3"), _record("K1", "x", "1")]
    return {"SORTJNF1": b"".join([*one, one[1]]), "SORTJNF2": b"".join([*two, two[3]])}


def _expected() -> list[bytes]:
    """The paired records in key order (K1 twice by twice, K2, K3), each F1:1,40 then F2:11,10, split by the flag."""
    one = {"K1": _record("K1", "A", "a"), "K2": _record("K2", "B", "b"), "K3": _record("K3", "A", "c")}
    two = {"K1": "1", "K2": "2", "K3": "3"}
    joined = [one[k] + two[k].encode() * 10 for k in ["K1"] * 4 + ["K2", "K3"]]
    return [b"".join(r for r in joined if r[34:35] == b"A"), b"".join(r for r in joined if r[34:35] != b"A")]


def test_the_cards_parse_to_a_join():
    join = D.parse(CARDS).join
    assert join is not None and join.inputs == ("SORTJNF1", "SORTJNF2") and join.length == 50
    assert join.keys == ((D.Field(1, 10, "CH"),), (D.Field(1, 10, "CH"),))
    assert join.fields == ((1, D.Field(1, 40, "CH")), (2, D.Field(11, 10, "CH")))
    assert [dd for dd, _ in join.outputs] == ["OUT1", "OUT2"] and join.outputs[1][1] is None


@pytest.mark.parametrize(
    "old, new, said",
    [
        ("FIELDS=(1,10,A)\n JOINKEYS F2", "FIELDS=(1,10,D)\n JOINKEYS F2", "ascending"),
        ("F2=SORTJNF2,FIELDS=(1,10,A)", "F2=SORTJNF2,FIELDS=(1,9,A)", "different lengths"),
        ("SORT FIELDS=COPY", "SORT FIELDS=(1,2,CH,A)", "the SORT statement"),
        (" SORT FIELDS=COPY\n", " SORT FIELDS=COPY\n JOIN UNPAIRED,F1\n", "the JOIN statement"),
        (" SORT FIELDS=COPY\n", " SORT FIELDS=COPY\n INCLUDE COND=(1,1,CH,EQ,C'A')\n", "the INCLUDE statement"),
        ("F1:1,40,", "F1:1,40,?,", "REFORMAT FIELDS"),
        ("FNAMES=OUT2,SAVE", "FNAMES=OUT2", "OUTFIL"),
        ("FNAMES=OUT2,SAVE", "FNAMES=OUT1,SAVE", "used twice"),
        (" JOINKEYS F2=SORTJNF2,FIELDS=(1,10,A)\n", "", "without its F1 and F2"),
    ],
)
def test_another_join_shape_is_refused_by_name(old, new, said):
    assert old in CARDS
    with pytest.raises(D.Refused, match=said):
        D.parse(CARDS.replace(old, new))


def test_a_field_outside_its_record_is_refused():
    with pytest.raises(D.Refused, match="outside the 15-byte F2"):
        D.join_program(D.parse(CARDS), (40, 15))


def _forge(*, sysin: str | None = None, lengths: tuple[int, ...] = (40,), joined: int = 50) -> BatchForge:
    """A JOINKEYS job, and a job copying its first input with IEBGENER: SORTJNF2's length is stated, SORTJNF1's only
    by that copy."""
    jnk = {"file": "jcl/JOIN.jcl", "ordinal": 1, "proc_step": None}
    rows = [
        {**jnk, "dd": "SORTJNF1", "dsn": "APP.XREFIN", "disp": "SHR"},
        {**jnk, "dd": "SORTJNF2", "dsn": "APP.XREFOUT", "disp": "SHR", "lrecl": 40, "recfm": "FB"},
        {**jnk, "dd": "OUT1", "dsn": "APP.JOINED", "disp": "NEW", "lrecl": joined, "recfm": "FB"},
        {**jnk, "dd": "OUT2", "dsn": "APP.JOINREST", "disp": "NEW", "lrecl": joined, "recfm": "FB"},
        {**jnk, "dd": "SYSIN", "kind": "INSTREAM"},
    ]
    jobs = [{"file": "jcl/JOIN.jcl", "job": "JOINJOB", "steps": [{"step": "JNK", "ordinal": 1, "program": "SORT"}]}]
    decks = [{**jnk, "dd": "SYSIN", "body": CARDS}]
    for n, length in enumerate(lengths):
        gen = {"file": f"jcl/GEN{n}.jcl", "ordinal": 1, "proc_step": None}
        jobs.append(
            {"file": gen["file"], "job": f"GENJOB{n}", "steps": [{"step": "GEN", "ordinal": 1, "program": "IEBGENER"}]}
        )
        rows += [
            {**gen, "dd": "SYSUT1", "dsn": "APP.XREFIN", "disp": "SHR"},
            {**gen, "dd": "SYSUT2", "dsn": "APP.XREFBAK", "disp": "NEW", "lrecl": length, "recfm": "FB"},
            {**gen, "dd": "SYSIN", "kind": "INSTREAM" if sysin else "DUMMY"},
        ]
        if sysin:
            decks.append({**gen, "dd": "SYSIN", "body": sysin})
    jobs.append({"file": "jcl/APP.jcl", "job": "APPJOB", "steps": [{"step": "RUN", "ordinal": 1, "program": "POSTIT"}]})
    sections = {"job_steps": {"facts": jobs}, "job_dds": {"facts": rows}, "job_sysin": {"facts": decks}}
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(skeletons, {"sections": sections}, "com.gitgalaxy", load_target(None))


def _step(forge: BatchForge):
    return next(j for j in forge.jobs if j.job == "JOINJOB").steps[0]


def test_the_step_is_lowered_with_the_length_of_the_iebgener_copy():
    forge = _forge()
    st = _step(forge)
    assert forge._step_todo(st) is None, st.refused
    assert "PIC X(40)" in st.lowered
    assert "SORTJNF1: 40-byte fixed records, LRECL from an IEBGENER copy of APP.XREFIN" in st.lowered_note


@pytest.mark.parametrize(
    "shape, said",
    [
        ({"lengths": ()}, "no record length"),
        ({"lengths": (40, 80)}, "no record length"),
        ({"sysin": " GENERATE MAXFLDS=1\n"}, "no record length"),
        ({"joined": 60}, "REFORMAT builds 50 bytes"),
    ],
)
def test_without_one_agreed_length_the_step_is_not_lowered(shape, said):
    st = _step(_forge(**shape))
    assert not st.lowered and said in st.refused


@pytest.mark.slow(reason="translates, compiles and runs the lowered program")
def test_the_port_joins_and_splits_the_records(tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    src = D.join_program(D.parse(CARDS), (40, 40))
    assert _java_step(src, tmp_path, _inputs(), ("OUT1", "OUT2")) == _expected()


@pytest.mark.skipif(os.environ.get("EQUIVALENCE_E2E") != "1", reason="needs the GnuCOBOL container")
@pytest.mark.slow(reason="runs GnuCOBOL in a container")
def test_the_oracle_writes_the_same_records(tmp_path):
    for dd, body in _inputs().items():
        (tmp_path / dd).write_bytes(body)
    _cobol(D.join_program(D.parse(CARDS), (40, 40)), tmp_path)
    assert [(tmp_path / o).read_bytes() for o in ("OUT1", "OUT2")] == _expected()
