"""#10727: a JCL step that runs a procedure member draws an `exec` edge from the job to that member."""

from gitgalaxy.core.invocation_resolver import resolve_invocations
from gitgalaxy.core.job_flow import jcl_job_flow

JOB = "//RUNJOB   JOB (ACCT),'TEST'\n"
MEMBER = "//MYPROC   PROC\n//S1       EXEC PGM=IEFBR14\n//         PEND\n"


def _file(path: str, text: str, lang: str = "jcl") -> dict:
    return {"path": path, "lang_id": lang, "job_flow": jcl_job_flow(text)}


def _edges(*files: dict) -> list[tuple[str, str, str, int]]:
    _sites, edges = resolve_invocations(list(files))
    return [(e["src"], e["dst"], e["edge_kind"], e["call_sites"]) for e in edges]


def test_positional_and_proc_keyword_calls_count_on_one_edge():
    job = _file("jcl/RUNJOB.jcl", JOB + "//A EXEC MYPROC,HLQ=X\n//B EXEC PROC=MYPROC\n")
    assert _edges(job, _file("proc/MYPROC.prc", MEMBER)) == [("jcl/RUNJOB.jcl", "proc/MYPROC.prc", "exec", 2)]


def test_a_member_without_a_proc_statement_is_still_a_procedure():
    job = _file("RUNJOB.jcl", JOB + "//A EXEC MYPROC\n")
    member = _file("MYPROC.prc", "//S1       EXEC PGM=IEFBR14\n")
    assert _edges(job, member) == [("RUNJOB.jcl", "MYPROC.prc", "exec", 1)]


def test_a_job_or_a_member_with_no_step_is_not_a_procedure():
    job = _file("RUNJOB.jcl", JOB + "//A EXEC MYPROC\n//B EXEC OUTDD\n")
    other_job = _file("MYPROC.jcl", JOB + "//S1 EXEC PGM=IEFBR14\n")
    include_only = _file("OUTDD.jcl", "//SYSOUT   DD SYSOUT=*\n")
    assert _edges(job, other_job, include_only) == []


def test_the_nearest_of_two_members_wins():
    job = _file("app/jcl/RUNJOB.jcl", JOB + "//A EXEC MYPROC\n")
    near = _file("app/proc/MYPROC.prc", MEMBER)
    far = _file("other/lib/deep/MYPROC.prc", MEMBER)
    assert [e[1] for e in _edges(job, far, near)] == ["app/proc/MYPROC.prc"]


def test_an_instream_procedure_shadows_a_member_only_in_its_own_job():
    job = _file(
        "RUNJOB.jcl",
        JOB + "//MYPROC PROC\n//S1 EXEC PGM=IEFBR14\n// PEND\n//A EXEC MYPROC\n" + JOB + "//B EXEC MYPROC\n",
    )
    assert _edges(job, _file("MYPROC.prc", MEMBER)) == [("RUNJOB.jcl", "MYPROC.prc", "exec", 1)]


def test_the_label_on_a_members_own_proc_statement_shadows_nothing():
    caller = _file("proc/REPORT.prc", "//MYPROC   PROC\n//A EXEC PROC=MYPROC\n//         PEND\n")
    assert _edges(caller, _file("proc/MYPROC.prc", MEMBER)) == [("proc/REPORT.prc", "proc/MYPROC.prc", "exec", 1)]


def test_symbolic_names_and_other_languages_draw_nothing():
    job = _file("RUNJOB.jcl", JOB + "//A EXEC &PNAME\n//B EXEC MYPROC\n")
    assert _edges(job, _file("MYPROC.cbl", MEMBER, lang="cobol")) == []


def test_a_procedure_call_adds_no_call_site_row():
    job = _file("RUNJOB.jcl", JOB + "//A EXEC MYPROC\n")
    sites, edges = resolve_invocations([job, _file("MYPROC.prc", MEMBER)])
    assert sites == [] and len(edges) == 1
