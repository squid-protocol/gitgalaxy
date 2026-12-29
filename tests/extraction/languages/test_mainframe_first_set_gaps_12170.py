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
FOUND += [
    ("high_risk_execution", "EXEC CICS LOAD PROGRAM(WS-MOD) SET(WS-P) END-EXEC."),
    ("telemetry", "EXEC CICS MONITOR POINT(10) DATA1(WS-N) END-EXEC."),
    ("ipc_rpc_bridges", "EXEC CICS CONVERSE CONVID(WS-C) FROM(WS-M) END-EXEC."),
]
NOT_FOUND = [
    ("ipc_rpc_bridges", "EXEC CICS CONVERSE MAP('M1') END-EXEC."),
    ("high_risk_execution", "EXEC CICS LOAD TABLE(WS-T) END-EXEC."),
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
    ("safety", "//CHK      IF (STEP1.RC > 4) THEN"),
    ("system_config_mutation", "//POL      EXEC PGM=IXCMIAPU"),
    ("high_risk_execution", "//         COMMAND 'START CICSPRD1'"),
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


def test_cobol_compiler_card_that_turns_a_check_off():
    on, off = "       CBL SSRANGE\n", "       CBL LIST,NOSSRANGE\n"
    assert run_snippet("cobol", "safety_bypasses", off + HEAD) == run_snippet("cobol", "safety_bypasses", on + HEAD) + 1


def test_jcl_if_without_a_status_test_is_no_safety_site():
    assert run_snippet("jcl", "safety", "//A        JOB 1\n//CHK      IF (STEP1.RUN = TRUE) THEN\n") == 0


FAILURE_PHRASES = [
    "ADD 1 TO WS-N ON SIZE ERROR DISPLAY 'BIG' END-ADD.",
    "READ F1 AT END SET WS-EOF TO TRUE END-READ.",
    "READ F1 INVALID KEY PERFORM 900-BAD END-READ.",
    "STRING A B DELIMITED BY SIZE INTO C ON OVERFLOW PERFORM 900-BAD END-STRING.",
    "CALL WS-P ON EXCEPTION PERFORM 900-BAD END-CALL.",
]


@pytest.mark.parametrize("stmt", FAILURE_PHRASES)
def test_cobol_failure_phrase_is_safety_and_branch(stmt):
    # owner ruling 2026-12-29
    for rule in ("safety", "branch"):
        assert run_snippet("cobol", rule, HEAD + "           " + stmt + "\n") == run_snippet("cobol", rule, HEAD) + 1


def test_cobol_success_arm_is_no_safety_site_and_swallowed_error_is_a_bypass():
    base = {r: run_snippet("cobol", r, HEAD) for r in ("safety", "safety_bypasses")}
    ok = HEAD + "           ADD 1 TO WS-N NOT ON SIZE ERROR DISPLAY 'OK' END-ADD.\n"
    assert run_snippet("cobol", "safety", ok) == base["safety"]
    swallowed = HEAD + "           ADD 1 TO WS-N ON SIZE ERROR CONTINUE END-ADD.\n"
    assert run_snippet("cobol", "safety_bypasses", swallowed) == base["safety_bypasses"] + 1


def _step(pgm, dd, command):
    return f"//A        JOB 1\n//S1       EXEC PGM={pgm}\n//{dd:<8} DD *\n{command}\n/*\n"


COMMANDS = [
    ("cleanup", "IDCAMS", "SYSIN", "  DELETE PROD.OLD.KSDS CLUSTER"),
    ("cleanup", "IEHPROGM", "SYSIN", "  UNCATLG DSNAME=PROD.OLD"),
    ("cleanup", "IKJEFT01", "SYSTSIN", "  FREE FILE(INDD)"),
    ("io", "IDCAMS", "SYSIN", "  REPRO INFILE(A) OUTFILE(B)"),
    ("io", "FTP", "INPUT", "PUT 'PROD.OUT' out.txt"),
    ("state_mutation", "IDCAMS", "SYSIN", "  ALTER PROD.KSDS NEWNAME(PROD.K2)"),
    ("safety", "IDCAMS", "SYSIN", "  IF LASTCC > 4 THEN PRINT INFILE(A)"),
    ("safety_bypasses", "IDCAMS", "SYSIN", "  SET MAXCC = 0"),
    ("high_risk_execution", "ICKDSF", "SYSIN", "  INIT UNITADDRESS(0A81) NOVERIFY"),
    ("system_config_mutation", "CSQUTIL", "SYSIN", "  DEFINE QLOCAL('Q1') REPLACE"),
]


@pytest.mark.parametrize("rule,pgm,dd,command", COMMANDS)
def test_jcl_utility_command_counts_only_under_its_own_step_and_dd(rule, pgm, dd, command):
    # owner ruling 2026-12-29, over #3002
    def gain(p, d):
        return run_snippet("jcl", rule, _step(p, d, command)) - run_snippet("jcl", rule, _step(p, d, "X"))

    assert gain(pgm, dd) == 1
    assert gain("MYPROG", dd) == 0
    assert gain(pgm, "MYDATA") == 0


def test_jcl_sql_delete_in_a_db2_step_is_not_a_dataset_delete():
    assert run_snippet("jcl", "cleanup", _step("IKJEFT01", "SYSIN", "  DELETE FROM PAY.T1;")) == 0


def test_jcl_command_under_a_procedure_step_is_not_guessed():
    src = "//A        JOB 1\n//S1       EXEC PGM=IDCAMS\n//S2       EXEC MYPROC\n//SYSIN    DD *\n  DELETE A.B\n/*\n"
    assert run_snippet("jcl", "cleanup", src) == 0


@pytest.mark.parametrize(
    "rule,stmt,n",
    [
        ("ipc_rpc_bridges", "CALL 'LOCALPGM' USING WS-A.", 0),
        ("ipc_rpc_bridges", "EXEC SQL SELECT A INTO :B FROM C END-EXEC.", 0),
        ("ipc_rpc_bridges", "EXEC SQL CALL PAY.PROC1(:A) END-EXEC.", 1),
        ("ipc_rpc_bridges", "CALL 'EZASOKET' USING WS-FN.", 1),
        ("high_risk_execution", "CALL 'CEE3ABD' USING WS-C WS-T.", 1),
        ("listeners", "EXEC CICS HANDLE ABEND LABEL(X-99) END-EXEC.", 0),
        ("calls_out", 'INVOKE WS-ACCT "debit" USING WS-A.', 1),
        ("calls_out", "MOVE FUNCTION TRIM(WS-A) TO WS-B.", 0),
    ],
)
def test_cobol_owner_rulings_2026_12_29(rule, stmt, n):
    assert run_snippet("cobol", rule, HEAD + "           " + stmt + "\n") - run_snippet("cobol", rule, HEAD) == n


def test_jcl_cond_is_a_branch():
    assert run_snippet("jcl", "branch", "//A        JOB 1\n//S1       EXEC PGM=P1,COND=(4,LT)\n") == 1
