"""#4268: a DFSORT step (PGM=SORT / ICEMAN / DFSORT) whose job states the record length (`DCB=(LRECL=..,RECFM=FB)`,
the `lrecl` / `recfm` of a job_dds row) is lowered to the COBOL SORT / MERGE program `dfsort.cobol_program` writes
(proven against GnuCOBOL in test_dfsort_4268.py) and kept as a resource; the forge runs its det translation
(test_batch_sort_run_4268.py). What the job does not state, or states unusably, is refused by name: a named utility step."""

import json

import pytest

from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
from gitgalaxy.tools.cobol_to_java.det import dfsort
from gitgalaxy.tools.cobol_to_java.java_target import load_target

FILE = "jcl/SRT.jcl"
FB80 = {"lrecl": 80, "recfm": "FB"}


def _forge(dds: list[dict], sysin: str = " SORT FIELDS=(1,4,CH,A)\n", program: str = "SORT", symnames: str = "",
           other: list[dict] | None = None, estate: list[dict] | None = None, members: dict[str, str] | None = None) -> BatchForge:  # fmt: skip
    steps = [
        {"step": "PRE", "ordinal": 1, "line": 2, "program": "POSTIT"},
        {"step": "SRT", "ordinal": 2, "line": 4, "program": program},
    ]
    decks = [("SYSIN", sysin)] + ([("SYMNAMES", symnames)] if symnames else [])
    facts = [{"file": FILE, "ordinal": 2, "proc_step": None, **d} for d in dds]
    facts += [{"file": FILE, "ordinal": 1, "proc_step": None, **d} for d in other or []]
    facts += [{"file": "jcl/OTHER.jcl", "ordinal": 1, "proc_step": None, **d} for d in estate or []]  # another job
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "SRTJOB", "steps": steps}]},
        "job_dds": {"facts": facts},
        "job_sysin": {"facts": [{"file": FILE, "ordinal": 2, "proc_step": None, "dd": k, "body": b} for k, b in decks]},
    }
    skeletons = {"POSTIT": {"program": {"program_ids": ["POSTIT"], "file": "cbl/POSTIT.cbl"}}}
    return BatchForge(
        skeletons, {"sections": sections, "control_members": members or {}}, "com.gitgalaxy", load_target(None)
    )


def _sort_in(**dcb) -> list[dict]:
    return [{"dd": "SORTIN", "dsn": "APP.IN", **dcb}, {"dd": "SORTOUT", "dsn": "APP.OUT"}]


def _step(forge: BatchForge):
    (job,) = forge.applications
    return job.steps[1]


def _line(forge: BatchForge) -> str:
    src = forge.sources()[("base_pkg", "batch")]
    (cfg,) = (t for k, t in src.items() if k.endswith("JobConfig"))
    (line,) = (ln for ln in cfg.splitlines() if "steps." in ln and '("SRT"' in ln)
    return line.strip()


@pytest.mark.parametrize("program", ["SORT", "ICEMAN", "DFSORT"])
@pytest.mark.parametrize(
    ("sysin", "verb"),
    [(" SORT FIELDS=(1,4,CH,A)\n", "SORT"), (" SORT FIELDS=COPY\n", "COPY")],
)
def test_a_step_with_a_stated_lrecl_is_lowered(program, sysin, verb):
    f = _forge(_sort_in(**FB80), sysin, program)
    st = _step(f)
    assert st.refused is None and st.lowered == dfsort.cobol_program(dfsort.parse(sysin), 80, ["SORTIN"], "SORTOUT")
    assert "80-byte fixed records" in st.lowered_note
    assert st.sort_service and "steps.program(" in _line(f) and "steps.utility" not in _line(f)


def test_the_lowered_program_is_a_resource_and_no_longer_a_utility_step_to_port():
    f = _forge(_sort_in(**FB80))
    (path,) = (k for k in f.resources() if k.startswith("batch/sort/"))
    assert f.resources()[path] == _step(f).lowered and path.endswith("-SRT.cbl")
    assert "0 utility steps to port" in f.audit_line()
    assert json.loads(f.resources()["batch/jcl-jobs.json"])  # the job index is still written


def test_a_merge_takes_its_sortinnn_dds():
    dds = [{"dd": "SORTIN01", "dsn": "A", **FB80}, {"dd": "SORTIN02", "dsn": "B"}, {"dd": "SORTOUT", "dsn": "C"}]
    st = _step(_forge(dds, " MERGE FIELDS=(1,4,CH,A),EQUALS\n"))
    assert st.refused is None and "SORTIN01-FILE" not in st.lowered and "ASSIGN TO SORTIN02" in st.lowered


def test_a_merge_without_its_inputs_is_refused():
    line = _line(_forge(_sort_in(**FB80), " MERGE FIELDS=(1,4,CH,A),EQUALS\n"))
    assert "SORTINnn is not a dataset" in line


def test_a_concatenation_with_one_stated_length_is_lowered():
    dds = [{"dd": "SORTIN", "dsn": "A", **FB80}, {"dd": "SORTIN", "dsn": "B"}, {"dd": "SORTOUT", "dsn": "C"}]
    assert _step(_forge(dds)).lowered


def test_concatenated_lengths_must_agree():
    dds = [{"dd": "SORTIN", "dsn": "A", **FB80}, {"dd": "SORTIN", "dsn": "B", "lrecl": 100, "recfm": "FB"}]
    assert "states different LRECLs (80, 100)" in _line(_forge([*dds, {"dd": "SORTOUT", "dsn": "C"}]))


@pytest.mark.parametrize("recfm", ["F", "FB", "FBA", "FBM", "FBS", "fb"])
def test_every_fixed_recfm_is_lowered(recfm):
    assert _step(_forge(_sort_in(lrecl=80, recfm=recfm))).lowered


@pytest.mark.parametrize("recfm", ["VB", "V", "U", "VBA"])
def test_a_variable_or_undefined_recfm_is_refused(recfm):
    line = _line(_forge(_sort_in(lrecl=80, recfm=recfm)))
    assert f"RECFM={recfm}, not fixed-length records" in line


def test_a_length_without_a_recfm_is_not_guessed():
    assert "LRECL=80 but no RECFM" in _line(_forge(_sort_in(lrecl=80)))


@pytest.mark.parametrize("dds", [_sort_in(), _sort_in(recfm="FB")])
def test_no_stated_length_is_refused(dds):
    assert "the job facts carry no record length (LRECL)" in _line(_forge(dds))


def test_the_length_comes_from_the_step_that_wrote_the_dataset():
    other = [{"dd": "SORTOUT", "dsn": "APP.IN", **FB80}]
    st = _step(_forge(_sort_in(), other=other))
    assert st.lowered and "the same dataset elsewhere in the job" in st.lowered_note


def test_a_length_without_a_recfm_is_not_overruled_by_a_later_tier():
    other = [{"dd": "SORTOUT", "dsn": "APP.IN", "lrecl": 100, "recfm": "FB"}]
    line = _line(_forge(_sort_in(lrecl=80), other=other))
    assert "states LRECL=100, but the input DD states LRECL=80 but no RECFM" in line


def test_a_later_tier_supplies_the_recfm_of_the_same_length():
    st = _step(_forge(_sort_in(lrecl=80), other=[{"dd": "SORTOUT", "dsn": "APP.IN", **FB80}]))
    assert st.lowered and "the same dataset elsewhere in the job" in st.lowered_note


def test_the_length_comes_from_sortout_without_outrec_but_not_with_it():
    out = [{"dd": "SORTIN", "dsn": "APP.IN"}, {"dd": "SORTOUT", "dsn": "APP.OUT", **FB80}]
    assert _step(_forge(out)).lowered
    line = _line(_forge(out, " SORT FIELDS=(1,4,CH,A)\n OUTREC FIELDS=(1,4)\n"))
    assert "no record length (LRECL)" in line


@pytest.mark.parametrize("missing", ["SORTIN", "SORTOUT"])
def test_a_dd_that_is_not_a_dataset_is_refused(missing):
    dds = [d for d in _sort_in(**FB80) if d["dd"] != missing]
    assert f"{missing} is not a dataset" in _line(_forge(dds))


def test_a_field_outside_the_record_is_refused_by_lowering():
    line = _line(_forge(_sort_in(lrecl=2, recfm="FB")))
    assert "lowering refuses" in line and "outside the 2-byte record" in line


def test_the_modelled_refusals_still_come_first():
    assert "the OUTFIL statement" in _line(_forge(_sort_in(**FB80), " SORT FIELDS=(1,4,CH,A)\n OUTFIL FNAMES=O\n"))


def test_a_concatenated_sortin_is_every_dataset_in_order_and_the_dds_are_named_for_it():
    """#8886 slice 7: SORTIN followed by an unnamed DD is a concatenation. Both datasets are lowered inputs (before, the
    second was dropped and the SORT ran over the first alone); the generated Dd constants name the k-th `SORTIN<k>`."""
    dds = [
        {"dd": "SORTIN", "dsn": "A.BKUP", "generation": "0", **FB80},
        {"dd": "SORTIN", "dsn": "B.SYS", "generation": "0", **FB80},
        {"dd": "SORTOUT", "dsn": "C"},
    ]
    f = _forge(dds)
    st = _step(f)
    assert st.refused is None and st.concat == 2
    assert st.lowered == dfsort.cobol_program(dfsort.parse(" SORT FIELDS=(1,4,CH,A)\n"), 80, ["SORTIN", "SORTIN2"])
    src = f.sources()[("base_pkg", "batch")]
    (cfg,) = (t for k, t in src.items() if k.endswith("JobConfig"))
    assert 'new Dd("SORTIN", "A.BKUP"' in cfg and 'new Dd("SORTIN2", "B.SYS"' in cfg


def test_a_dcb_fact_with_no_generation_holds_for_every_generation_of_the_dataset():
    """A GDG's DCB stated elsewhere (no generation) answers `_sort_reclen` for the generation (0) a step reads; a row
    that names another generation does not."""
    gdg = {"dd": "SORTIN", "dsn": "A.BKUP", "generation": "0"}
    out = {"dd": "SORTOUT", "dsn": "C"}
    fact = {"dd": "DCB-A", "dsn": "A.BKUP", "ordinal": 9, **FB80}
    ok = _step(_forge([gdg, out], other=[fact]))
    assert ok.refused is None and "80-byte" in ok.lowered_note
    other_gen = _step(_forge([gdg, out], other=[{**fact, "generation": "+1"}]))
    assert other_gen.refused and "record length" in other_gen.refused


# #8886 slice 15: DFSORT ICE043A (SC23-6879, reason 9), register F4: OUTREC shorter than SORTOUT's fixed LRECL ends the step.
SHORT = " SORT FIELDS=(1,4,CH,A)\n OUTREC FIELDS=(1:1,4,5:1,4)\n"  # builds 8 bytes


def _out(**dcb) -> list[dict]:
    return [{"dd": "SORTIN", "dsn": "APP.IN", **FB80}, {"dd": "SORTOUT", "dsn": "APP.OUT", **dcb}]


def test_an_outrec_shorter_than_a_fixed_sortout_lrecl_ends_the_step_with_rc_16():
    f = _forge(_out(lrecl=20, recfm="FB"), SHORT)
    st = _step(f)
    assert "ICE043A reason 9" in st.ice043a and "builds 8 bytes" in st.ice043a and "LRECL=20" in st.ice043a
    assert not st.sort_service and "no pad is guessed" in st.ice043a
    line = _line(f)
    assert "steps.ended(" in line and ", 16, " in line and "steps.utility" not in line
    assert "DDS_" in line  # #12139: a normal end, so the DDs' dispositions apply
    assert "0 utility steps to port" in f.audit_line()  # IBM's stop is not a step left to port


@pytest.mark.parametrize(
    "sortout",
    [
        {"lrecl": 8, "recfm": "FB"},  # exactly the OUTREC length: no stop
        {"lrecl": 4, "recfm": "FB"},  # OUTREC longer than the LRECL is not this stop
        {"lrecl": 20},  # no RECFM stated: nothing claimed
        {"lrecl": 20, "recfm": "VB"},  # variable records are not the fixed-length rule
        {},  # no LRECL stated
    ],
)
def test_no_stop_is_claimed_unless_sortout_states_a_longer_fixed_lrecl(sortout):
    assert _step(_forge(_out(**sortout), SHORT)).ice043a == ""


def test_a_sort_without_outrec_is_never_ended_by_it():
    assert _step(_forge(_out(lrecl=20, recfm="FB"))).ice043a == ""


# #4890: a SORT whose SORTIN is `DCB=model` and whose own DDs state no LRECL is lowered with the length the job states
# for the model dataset (the whole path: JCL text -> job-flow DD rows -> the forge); disagreeing sources still refuse.
def _sort_dds_from_jcl(*models: str) -> list[dict]:
    from gitgalaxy.core.job_flow import jcl_job_flow

    jcl = "//J JOB 1\n//S0 EXEC PGM=POSTIT\n" + "".join(models)
    jcl += "//SRT EXEC PGM=SORT\n//SORTIN DD DSN=APP.IN,DISP=SHR,DCB=APP.MODEL\n//SORTOUT DD DSN=APP.OUT,DISP=NEW\n"
    rows = [r for r in jcl_job_flow(jcl) if r["kind"] == "DD" and r["step_name"] == "SRT"]
    return [{"dd": r["dd_name"], **{k: r[k] for k in ("dsn", "lrecl", "recfm") if k in r}} for r in rows]


def test_a_sort_with_no_stated_lrecl_is_lowered_with_the_length_of_its_dcb_model():
    dds = _sort_dds_from_jcl("//MODEL DD DSN=APP.MODEL,DISP=NEW,DCB=(LRECL=80,RECFM=FB)\n")
    assert dds[0] == {"dd": "SORTIN", "dsn": "APP.IN", "lrecl": 80, "recfm": "FB"}
    st = _step(_forge(dds))
    assert st.lowered and "80-byte fixed records" in st.lowered_note


def test_a_sort_whose_dcb_model_is_stated_two_ways_still_refuses():
    dds = _sort_dds_from_jcl(
        "//M1 DD DSN=APP.MODEL,DISP=NEW,DCB=(LRECL=80,RECFM=FB)\n",
        "//M2 DD DSN=APP.MODEL,DISP=OLD,DCB=(LRECL=100,RECFM=FB)\n",
    )
    assert "lrecl" not in dds[0]
    assert "no record length (LRECL)" in _line(_forge(dds))


# #4890: a SORT whose job states no LRECL takes the record length from the FD of the program that writes / reads the
# same dataset (SELECT ... ASSIGN TO ddname, FD RECORD CONTAINS n); an FD and a DCB that disagree, and an FD that is
# not fixed-length, refuse.
def _fd_forge_built(fd: dict, dcb: dict | None = None, assign: str = "UT-S-OUTFILE", sortin: dict | None = None,
                    members: dict[str, str] | None = None):  # fmt: skip
    steps = [
        {"step": "PRE", "ordinal": 1, "line": 2, "program": "WRITER"},
        {"step": "SRT", "ordinal": 2, "line": 4, "program": "SORT"},
    ]
    facts = [
        {"file": FILE, "ordinal": 2, "proc_step": None, "dd": "SORTIN", "dsn": "APP.IN", **(sortin or {})},
        {"file": FILE, "ordinal": 2, "proc_step": None, "dd": "SORTOUT", "dsn": "APP.OUT"},
        {"file": FILE, "ordinal": 1, "proc_step": None, "dd": "OUTFILE", "dsn": "APP.IN", **(dcb or {})},
    ]
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "SRTJOB", "steps": steps}]},
        "job_dds": {"facts": facts},
        "job_sysin": {
            "facts": [
                {"file": FILE, "ordinal": 2, "proc_step": None, "dd": "SYSIN", "body": " SORT FIELDS=(1,4,CH,A)\n"}
            ]
        },
    }
    writer = {
        "program": {"program_ids": ["WRITER"], "file": "cbl/WRITER.cbl"},
        "sections": {"file_control": {"facts": [{"select_name": "OUT-FILE", "assign": assign, "fd_clauses": fd}]}},
    }
    forge = BatchForge(
        {"WRITER": writer}, {"sections": sections, "control_members": members or {}}, "com.gitgalaxy", load_target(None)
    )
    return _step(forge)


def test_a_sort_with_no_dcb_takes_the_record_length_of_the_fd_of_the_program_that_writes_its_input():
    st = _fd_forge_built({"record_contains": [80, 80], "recording_mode": "F"})
    assert st.refused is None and "80-byte" in st.lowered_note and "FD of WRITER (OUT-FILE)" in st.lowered_note


def test_an_fd_and_a_dcb_that_agree_are_taken():
    st = _fd_forge_built({"record_contains": [80, 80]}, dcb=FB80)
    assert st.refused is None and "80-byte" in st.lowered_note


@pytest.mark.parametrize("dcb", [{"lrecl": 100, "recfm": "FB"}, {"lrecl": 100}])
def test_an_fd_and_a_dcb_that_disagree_refuse(dcb):
    st = _fd_forge_built({"record_contains": [80, 80]}, dcb=dcb)
    assert st.lowered is None and "FD of WRITER" in st.refused and "100" in st.refused and "not taken" in st.refused


def test_an_fd_that_disagrees_with_the_sort_steps_own_dcb_refuses():
    st = _fd_forge_built({"record_contains": [80, 80]}, sortin={"lrecl": 100, "recfm": "FB"})
    assert st.lowered is None and "says 80 bytes" in st.refused


@pytest.mark.parametrize(
    "fd",
    [
        {"record_contains": [10, 80]},
        {"varying": {"from": 1, "to": 80, "depending": "LEN"}},
        {"record_contains": [80, 80], "recording_mode": "V"},
    ],
)
def test_an_fd_that_is_not_fixed_length_refuses_even_beside_a_fixed_dcb(fd):
    st = _fd_forge_built(fd, dcb=FB80)
    assert st.lowered is None and "variable-length records" in st.refused


def test_an_fd_of_another_ddname_says_nothing_about_the_dataset():
    st = _fd_forge_built({"record_contains": [80, 80]}, assign="UT-S-OTHER")
    assert st.lowered is None and "record length" in st.refused


# #4890: without OUTREC the SORTOUT dataset's FD (a program that reads / writes it) states the record length too.
def _fd_forge_out(fd_in: dict | None, fd_out: dict | None, rebuilt: bool = False):
    steps = [
        {"step": "PRE", "ordinal": 1, "line": 2, "program": "WRITER"},
        {"step": "SRT", "ordinal": 2, "line": 4, "program": "SORT"},
        {"step": "RPT", "ordinal": 3, "line": 6, "program": "READER"},
    ]
    facts = [
        {"file": FILE, "ordinal": 2, "proc_step": None, "dd": "SORTIN", "dsn": "APP.IN"},
        {"file": FILE, "ordinal": 2, "proc_step": None, "dd": "SORTOUT", "dsn": "APP.OUT"},
        {"file": FILE, "ordinal": 1, "proc_step": None, "dd": "OUTFILE", "dsn": "APP.IN"},
        {"file": FILE, "ordinal": 3, "proc_step": None, "dd": "INFILE", "dsn": "APP.OUT"},
    ]
    body = " SORT FIELDS=(1,4,CH,A)\n" + (" OUTREC FIELDS=(1,80)\n" if rebuilt else "")
    sections = {
        "job_steps": {"facts": [{"file": FILE, "job": "SRTJOB", "steps": steps}]},
        "job_dds": {"facts": facts},
        "job_sysin": {"facts": [{"file": FILE, "ordinal": 2, "proc_step": None, "dd": "SYSIN", "body": body}]},
    }

    def prog(name: str, assign: str, fd: dict | None) -> dict:
        found = [{"select_name": "F", "assign": assign, "fd_clauses": fd}] if fd else []
        return {
            "program": {"program_ids": [name], "file": f"cbl/{name}.cbl"},
            "sections": {"file_control": {"facts": found}},
        }

    progs = {"WRITER": prog("WRITER", "UT-S-OUTFILE", fd_in), "READER": prog("READER", "UT-S-INFILE", fd_out)}
    return _step(BatchForge(progs, {"sections": sections}, "com.gitgalaxy", load_target(None)))


def test_a_sort_takes_its_record_length_from_the_fd_of_the_program_reading_sortout():
    st = _fd_forge_out(None, {"record_contains": [80, 80]})
    assert st.refused is None and "80-byte" in st.lowered_note and "FD of READER" in st.lowered_note


def test_a_sortout_fd_that_disagrees_with_the_input_fd_refuses():
    st = _fd_forge_out({"record_contains": [80, 80]}, {"record_contains": [100, 100]})
    assert st.lowered is None and "different record lengths" in st.refused


def test_a_variable_sortout_fd_refuses():
    st = _fd_forge_out({"record_contains": [80, 80]}, {"record_contains": [10, 80]})
    assert st.lowered is None and "variable-length records" in st.refused


def test_with_outrec_the_sortout_fd_is_not_the_input_length():
    st = _fd_forge_out({"record_contains": [80, 80]}, {"record_contains": [100, 100]}, rebuilt=True)
    assert st.refused is None and "80-byte" in st.lowered_note


# #4890: a SORT reading a dataset another job of the estate wrote (a GDG's writer is another job: CardDemo COMBTRAN /
# SORTTEST read TRANSACT.BKUP(0), which TRANBKP writes with LRECL=350,RECFM=FB) takes the DCB those jobs state.
def _written(dsn: str, generation: str = "+1", **dcb) -> dict:
    return {"dd": "FILEOUT", "dsn": dsn, "generation": generation, **dcb}


def test_a_sort_input_written_by_another_job_takes_the_dcb_that_job_states():
    st = _step(_forge(_sort_in(generation="0"), estate=[_written("APP.IN", **FB80)]))
    assert st.refused is None and "80-byte" in st.lowered_note and "other jobs of the estate" in st.lowered_note


def test_two_writers_that_state_the_same_dcb_agree():
    est = [_written("APP.IN", **FB80), _written("APP.IN", "+1", **FB80)]
    assert _step(_forge(_sort_in(), estate=est)).refused is None


@pytest.mark.parametrize(
    "estate",
    [
        [_written("APP.IN", lrecl=80, recfm="FB"), _written("APP.IN", lrecl=100, recfm="FB")],  # writers disagree
        [_written("APP.IN", lrecl=80)],  # no RECFM
        [_written("APP.IN", lrecl=80, recfm="VB")],  # variable records
        [_written("APP.IN")],  # the other job states nothing
        [_written("APP.OTHER", **FB80)],  # another dataset
    ],
)
def test_a_dcb_the_other_jobs_do_not_state_cleanly_still_refuses(estate):
    st = _step(_forge(_sort_in(), estate=estate))
    assert st.lowered is None and st.refused


def test_every_concatenated_input_dataset_must_be_stated_by_another_job():
    dds = [{"dd": "SORTIN", "dsn": "APP.IN"}, {"dd": "SORTIN", "dsn": "APP.IN2"}, {"dd": "SORTOUT", "dsn": "APP.OUT"}]
    assert _step(_forge(dds, estate=[_written("APP.IN", **FB80)])).lowered is None
    both = [_written("APP.IN", **FB80), _written("APP.IN2", **FB80)]
    assert _step(_forge(dds, estate=both)).refused is None


def test_this_jobs_own_dcb_comes_before_the_other_jobs():
    st = _step(_forge(_sort_in(lrecl=80, recfm="FB"), estate=[_written("APP.IN", lrecl=100, recfm="FB")]))
    assert st.refused is None and "80-byte" in st.lowered_note


# #4890: a SORT input no DCB states (CardDemo CREASTMT reads TRANSACT.VSAM.KSDS, which POSTTRAN's CBTRN02C opens through
# its own FD) takes the length of the FD of a program of ANOTHER job that opens the dataset; disagreement refuses.
def _fd_other_job(*fds: dict | None, sortin: dict | None = None, rebuilt: bool = False):
    jobs, dds, progs = (
        [],
        [{"file": FILE, "ordinal": 1, "proc_step": None, "dd": "SORTIN", "dsn": "APP.IN", **(sortin or {})}],
        {},
    )
    dds.append({"file": FILE, "ordinal": 1, "proc_step": None, "dd": "SORTOUT", "dsn": "APP.OUT"})
    jobs.append({"file": FILE, "job": "SRTJOB", "steps": [{"step": "SRT", "ordinal": 1, "line": 2, "program": "SORT"}]})
    for i, fd in enumerate(fds):
        f, name = f"jcl/OTHER{i}.jcl", f"READER{i}"
        jobs.append({"file": f, "job": f"OTH{i}", "steps": [{"step": "S", "ordinal": 1, "line": 2, "program": name}]})
        dds.append({"file": f, "ordinal": 1, "proc_step": None, "dd": "INFILE", "dsn": "APP.IN"})
        found = [{"select_name": "F", "assign": "UT-S-INFILE", "fd_clauses": fd}] if fd else []
        progs[name] = {
            "program": {"program_ids": [name], "file": f"cbl/{name}.cbl"},
            "sections": {"file_control": {"facts": found}},
        }
    body = " SORT FIELDS=(1,4,CH,A)\n" + (" OUTREC FIELDS=(1,4)\n" if rebuilt else "")
    sections = {
        "job_steps": {"facts": jobs},
        "job_dds": {"facts": dds},
        "job_sysin": {"facts": [{"file": FILE, "ordinal": 1, "proc_step": None, "dd": "SYSIN", "body": body}]},
    }
    forge = BatchForge(progs, {"sections": sections}, "com.gitgalaxy", load_target(None))
    return next(st for j in forge.jobs if j.job == "SRTJOB" for st in j.steps if st.program == "SORT")


def test_a_sort_input_takes_the_length_of_the_fd_of_a_program_of_another_job():
    st = _fd_other_job({"record_contains": [80, 80]})
    assert st.refused is None and "80-byte" in st.lowered_note and "FD of READER0" in st.lowered_note


def test_a_sort_input_whose_fds_in_other_jobs_disagree_refuses():
    st = _fd_other_job({"record_contains": [80, 80]}, {"record_contains": [100, 100]})
    assert st.lowered is None and "different record lengths" in st.refused


def test_a_variable_fd_in_another_job_refuses():
    st = _fd_other_job({"record_contains": [10, 80]})
    assert st.lowered is None and "variable-length records" in st.refused


def test_an_fd_of_another_job_that_disagrees_with_the_sort_steps_own_dcb_refuses():
    st = _fd_other_job({"record_contains": [80, 80]}, sortin={"lrecl": 100, "recfm": "FB"})
    assert st.lowered is None and "says 80 bytes" in st.refused


def test_another_job_with_no_fd_clause_states_nothing():
    assert "no record length" in _fd_other_job(None).refused


# #4890: a VSAM cluster's records are as long as the RECORDSIZE(avg max) of the IDCAMS DEFINE CLUSTER that creates it when
# the two are equal (CardDemo TRANBKP DEFINEs TRANSACT.VSAM.KSDS RECORDSIZE(350 350); CREASTMT sorts it).
def _define(name: str = "APP.IN", size: str = "RECORDSIZE(80 80)", extra: str = "") -> dict[str, str]:
    return {"DEFJOB": f" DEFINE CLUSTER (NAME({name}) INDEXED KEYS(16 0) {size}) -\n   {extra}\n"}


def test_a_sort_input_cluster_takes_the_recordsize_its_define_states():
    st = _step(_forge(_sort_in(), members=_define()))
    assert st.refused is None and "80-byte" in st.lowered_note and "DEFINE CLUSTER" in st.lowered_note


def test_a_define_with_data_and_index_parts_that_repeat_the_size_agrees():
    deck = " DEFINE CLUSTER (NAME(APP.IN) RECORDSIZE(80 80)) DATA (NAME(APP.IN.DATA) RECORDSIZE(80 80)) -\n INDEX (NAME(APP.IN.INDEX))\n"
    assert _step(_forge(_sort_in(), members={"D": deck})).refused is None


@pytest.mark.parametrize(
    ("members", "dds"),
    [
        (_define(size="RECORDSIZE(80 200)"), _sort_in()),  # variable-length records
        (_define("APP.OTHER"), _sort_in()),  # another cluster
        (_define(size="KEYS(16 0)"), _sort_in()),  # no RECORDSIZE
        ({"A": _define()["DEFJOB"], "B": _define(size="RECORDSIZE(100 100)")["DEFJOB"]}, _sort_in()),  # two lengths
        (_define(), [{"dd": "SORTIN", "dsn": "APP.IN"}, {"dd": "SORTIN", "dsn": "APP.IN2"}, {"dd": "SORTOUT"}]),
    ],
)
def test_a_cluster_size_that_is_not_one_fixed_length_still_refuses(members, dds):
    st = _step(_forge(dds, members=members))
    assert st.lowered is None and st.refused


def test_the_cluster_recordsize_must_agree_with_the_dcb_and_the_fd():
    assert _step(_forge(_sort_in(**FB80), members=_define("APP.IN", "RECORDSIZE(80 80)"))).refused is None
    st = _step(_forge(_sort_in(**FB80), members=_define(size="RECORDSIZE(100 100)")))
    assert st.lowered is None and "not taken" in st.refused


def test_the_cluster_recordsize_that_contradicts_an_fd_refuses():
    st = _fd_forge_built({"record_contains": [80, 80]}, members={"D": _define()["DEFJOB"].replace("80 80", "100 100")})
    assert st.lowered is None and "not taken" in (st.refused or "")


# #4890 [c:5a884043]: variable-length (V / VB) SORTIN and SORTOUT. A RECFM that is not fixed refuses on every DD of the
# step, with or without a stated LRECL, with or without OUTREC (the RDW is not modelled), never lowered as fixed records.
@pytest.mark.parametrize("recfm", ["VB", "V", "VBS", "U"])
def test_a_variable_sortin_with_no_lrecl_is_refused_not_lowered_as_fixed(recfm):
    dds = [{"dd": "SORTIN", "dsn": "A", "recfm": recfm}, {"dd": "SORTOUT", "dsn": "C", **FB80}]
    f = _forge(dds)
    assert _step(f).lowered is None
    assert f"the input DD states RECFM={recfm}, not fixed-length records" in _line(f)


@pytest.mark.parametrize("outrec", ["", " OUTREC FIELDS=(1,10)\n"])
@pytest.mark.parametrize("sortout", [{"recfm": "VB"}, {"lrecl": 84, "recfm": "VB"}, {"lrecl": 84, "recfm": "V"}])
def test_a_variable_sortout_is_refused_with_or_without_outrec(sortout, outrec):
    dds = [{"dd": "SORTIN", "dsn": "A", **FB80}, {"dd": "SORTOUT", "dsn": "C", **sortout}]
    f = _forge(dds, " SORT FIELDS=(1,4,CH,A)\n" + outrec)
    assert _step(f).lowered is None
    assert f"SORTOUT states RECFM={sortout['recfm']}, not fixed-length records" in _line(f)


def test_a_variable_member_of_a_concatenation_is_refused_whatever_its_position():
    dds = [
        {"dd": "SORTIN", "dsn": "A", **FB80},
        {"dd": "SORTIN", "dsn": "B", "recfm": "VB"},
        {"dd": "SORTOUT", "dsn": "C"},
    ]
    assert "RECFM=VB, not fixed-length records" in _line(_forge(dds))
