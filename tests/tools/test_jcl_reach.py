"""jcl_reach counts each construct once per member (#4891, c:446c2fa3)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jcl_reach as jr

JOB = """\
//J1       JOB (A),'X',RESTART=S2
//* //S0 EXEC PGM=COMMENTED
//S1       EXEC PGM=PGMA,PARM='A,B',
//         COND=(4,LT)
//OUT      DD DSN=A.B.GDG(+1),DISP=(NEW,CATLG)
//         DD DUMMY
//TMP      DD DSN=&&T,DISP=(,PASS)
//SYSOUT   DD SYSOUT=*
//         IF (S1.RC = 0) THEN
//S2       EXEC MYPROC
//         ENDIF
//CK       DD CHKPT=EOV
"""


def test_a_job_member_counts_each_construct():
    is_job, found = jr.member_constructs(JOB)
    assert is_job
    assert {
        "restart", "parm", "cond", "gdg", "dd_dummy", "dd_concat", "dd_temp", "dd_sysout",
        "if_then", "proc_call", "chkpt", "dd_disp",
    } <= found  # fmt: skip


def test_a_commented_statement_counts_nothing():
    is_job, found = jr.member_constructs("//* //S1 EXEC PGM=X,PARM='1'\n")
    assert not is_job
    assert found == set()
