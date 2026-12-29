"""#12170: COBOL and JCL forms the 2026-12-28 blind first set found missing, each settled by its family's contract or a ruling."""

import pytest

from tests.tools.family_planted_runner import run_snippet

HEAD = "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. A.\n       PROCEDURE DIVISION.\n       P000-MAIN.\n"

FOUND = [
    ("cleanup", "EXEC CICS FREEMAIN DATAPOINTER(WS-P) END-EXEC."),
    ("cleanup", "EXEC CICS DELETEQ TS QUEUE(WS-Q) END-EXEC."),
    ("cleanup", "CALL 'CEEFRST' USING WS-ADDR WS-FC."),
    ("memory_alloc", "CALL 'CEEGTST' USING WS-HEAP WS-LEN WS-PTR WS-FC."),
    ("sync_locks", "EXEC CICS DEQ RESOURCE(WS-KEY) END-EXEC."),
    ("sync_locks", "EXEC SQL LOCK TABLE PROD.ACCT IN EXCLUSIVE MODE END-EXEC."),
    ("sync_locks", "CALL 'ISGLREL' USING WS-SET WS-TOK."),
    ("thread_sleeps", "CALL 'CEE3DLY' USING WS-SECS WS-FC."),
    ("thread_sleeps", "EXEC CICS START TRANSID('RTRY') AFTER SECONDS(30) END-EXEC."),
    ("concurrency", "CALL 'BPX1PTC' USING WS-RTN WS-PARM."),
    ("safety", "CALL 'CEEHDLR' USING WS-HDLR WS-TOKEN WS-FC."),
    ("safety", "IF WS-AMT IS NOT NUMERIC MOVE 0 TO WS-AMT END-IF."),
    ("listeners", "CALL 'MQSUB' USING WS-HCONN WS-SD."),
    ("events", "CALL 'MQCONN' USING WS-QM WS-HCONN."),
    ("io", "CALL 'MQPUT' USING WS-HCONN WS-HOBJ."),
    ("io", "ACCEPT WS-RUN-PARM FROM SYSIN."),
    ("explicit_casts", "MOVE FUNCTION CHAR(WS-N) TO WS-C."),
    ("scientific", "CALL 'CEESDEXP' USING WS-X WS-Y WS-FC."),
    ("serialization_parsing", "CALL 'HWTJPARS' USING WS-RC WS-HNDL."),
    ("test", "CALL 'AZUASTFM' USING BY VALUE WS-LEN WS-PTR."),
    ("ui_framework", "CALL 'ISPLINK' USING BY CONTENT 'DISPLAY ' WS-PANEL."),
    ("auth_middleware", "EXEC CICS VERIFY TOKEN(WS-T) END-EXEC."),
    ("time_date_logic", "CALL 'CEEGMTO' USING WS-H WS-M WS-S WS-FC."),
]
NOT_FOUND = [
    ("io", "EXEC SQL INCLUDE SQLCA END-EXEC."),
    ("io", "ACCEPT WS-TODAY FROM DATE YYYYMMDD."),
    ("scientific", "COMPUTE WS-D = FUNCTION ABS(WS-A - WS-B)."),
    ("memory_alloc", "EXEC CICS ALLOCATE SYSID('REM1') END-EXEC."),
    ("test_skip", "EXEC CICS IGNORE CONDITION NOTFND END-EXEC."),
    ("thread_sleeps", "EXEC CICS START TRANSID('RTRY') END-EXEC."),
    ("ui_framework", "CALL 'ISPLINK' USING BY CONTENT 'VGET ' WS-NAMES."),
    ("sync_locks", "DISPLAY 'EXEC CICS DEQ'."),
    ("panics_and_aborts", "GOBACK."),
    ("safety_bypasses", "01 WS-NUM REDEFINES WS-RAW PIC S9(9) COMP."),
    ("concurrency", "EXEC CICS DEQ RESOURCE(WS-KEY) END-EXEC."),
    ("memory_alloc", "EXEC CICS FREEMAIN DATAPOINTER(WS-P) END-EXEC."),
    ("serialization_parsing", "STRING WS-A WS-B DELIMITED BY SIZE INTO WS-C."),
]
JCL_FOUND = [
    ("safety_bypasses", "//TAPEIN   DD DSN=EXT.ARCHIVE,UNIT=TAPE,LABEL=(1,BLP),DISP=OLD"),
    ("safety_bypasses", "//INFILE   DD DSN=PROD.TAPE,DISP=SHR,DCB=(EROPT=ACC)"),
    ("cleanup", "//WORKOUT  DD DSN=PROD.STAGE,DISP=SHR,FREE=CLOSE"),
    ("io", "//UXIN     DD PATH='/u/batch/orders.csv',"),
    ("high_risk_execution", "//ZAP      EXEC PGM=AMASPZAP"),
    ("high_risk_execution", "//SYSUT2   DD SYSOUT=(A,INTRDR)"),
]


@pytest.mark.parametrize(("family", "code"), FOUND, ids=lambda v: v[:40])
def test_cobol_form_is_found(family, code):
    assert run_snippet("cobol", family, f"{HEAD}           {code}\n") > run_snippet("cobol", family, HEAD)


@pytest.mark.parametrize(("family", "code"), NOT_FOUND, ids=lambda v: v[:40])
def test_cobol_lookalike_is_left_alone(family, code):
    assert run_snippet("cobol", family, f"{HEAD}           {code}\n") == run_snippet("cobol", family, HEAD)


@pytest.mark.parametrize(("family", "code"), JCL_FOUND, ids=lambda v: v[:40])
def test_jcl_form_is_found(family, code):
    assert run_snippet("jcl", family, f"//A        JOB 1\n{code}\n") > 0
