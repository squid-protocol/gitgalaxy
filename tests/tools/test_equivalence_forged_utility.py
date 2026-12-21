"""#11323: the spec of a one-step IDCAMS job case is derived from the case and its JCL, or refused by name."""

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
    assert u.jcl_facts(JCL) == (["STEP05"], {"IN": "APP.IN.PS", "OUT": "APP.OUT.KSDS"})


@pytest.mark.parametrize(
    ("jcl", "why"),
    [
        (JCL + "//STEP10 EXEC PROC=REPROC\n", "procedure"),
        (JCL + "//STEP10 EXEC PGM=IDCAMS\n//IN DD DSN=APP.OTHER\n", "two data sets"),
    ],
)
def test_a_jcl_form_the_derivation_does_not_cover_is_refused(jcl, why):
    with pytest.raises(u.NotDerivable, match=why):
        u.jcl_facts(jcl)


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
