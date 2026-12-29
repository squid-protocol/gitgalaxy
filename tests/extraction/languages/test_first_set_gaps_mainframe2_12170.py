"""#12170: PL/I, HLASM, REXX, CLIST, Db2 SQL, Easytrieve, CSD and BMS forms the 2026-12-28 blind first set found
missing, each settled by its family's contract or a dated ruling, with the lookalikes that must stay out."""

import pytest

from tests.tools.family_planted_runner import run_snippet

HEADS = {"pli": " P1: PROC OPTIONS(MAIN);\n", "hlasm": "P1       CSECT\n", "rexx": "/* REXX */\n", "clist": "PROC 0\n"}

FOUND = [
    # PL/I
    ("pli", "bitwise_ops", " WS_FLAGS &= WS_KEEP;"),
    ("pli", "bitwise_ops", " IF (WS_FLAGS & '00110000'B) THEN X = 1;"),
    ("pli", "cleanup", " RELEASE RATEMOD;"),
    ("pli", "cleanup", " EXEC CICS FREEMAIN DATAPOINTER(P);"),
    ("pli", "concurrency", " CALL WORKER(REC) TASK(T1);"),
    ("pli", "concurrency", " WAIT THREAD(TH);"),
    ("pli", "events", " CALL MQCONN(QM, HC, CC, RC);"),
    ("pli", "explicit_casts", " X = CAST(:FIXED BIN(31), Y:);"),
    ("pli", "io", " CALL MQGET(HC, HO, MD);"),
    ("pli", "ipc_rpc_bridges", " EXEC CICS ALLOCATE SYSID('RMT1');"),
    ("pli", "memory_alloc", " CALL CEEGTST(HEAP, LEN, P, FC);"),
    ("pli", "memory_alloc", " P = ALLOCATE(STG(REC));"),
    ("pli", "panics_and_aborts", " ASSERT UNREACHABLE;"),
    ("pli", "pointers", " H=>TOTAL = 1;"),
    ("pli", "safety", " ASSERT TRUE(QTY > 0);"),
    ("pli", "safety_bypasses", " RAW = UNSPEC(AMT);"),
    ("pli", "state_mutation", " PUT STRING(LINE1) EDIT(A) (A);"),
    ("pli", "sync_locks", " EXEC CICS DEQ RESOURCE(KEY1);"),
    ("pli", "sync_locks", " IF CS(ADDR(A), ADDR(B), C) = 0 THEN X = 1;"),
    ("pli", "thread_sleeps", " CALL CEE3DLY(SECS, FC);"),
    ("pli", "ui_framework", " CALL ISPLINK('DISPLAY ', 'PNL1');"),
    # HLASM
    ("hlasm", "bitwise_ops", "         NILL  R4,X'00F0'"),
    ("hlasm", "bitwise_ops", "         OI    SWITCH1,X'10'"),
    ("hlasm", "branch", "         CIJNE R5,0,NEXT"),
    ("hlasm", "cleanup", "         CPOOL FREE,CPID=(R2),CELL=(R3)"),
    ("hlasm", "concurrency", "         STIMER REAL,TICK,BINTVL=TEN"),
    ("hlasm", "debug_prints", "         TPUT  LINE,80"),
    ("hlasm", "explicit_casts", "         LDGR  F2,R7"),
    ("hlasm", "io", "         EXCP  IOB1"),
    ("hlasm", "listeners", "         STAX  ATTNRTN"),
    ("hlasm", "memory_alloc", "         IARV64 REQUEST=GETSTOR,SEGMENTS=ONE,ORIGIN=PTR"),
    ("hlasm", "panics_and_aborts", "         SVC   13"),
    ("hlasm", "pointers", "         LARL  R6,TABLE1"),
    ("hlasm", "safety", "         CLGIT R3,99,H"),
    ("hlasm", "safety_bypasses", "         LGDR  R7,F2"),
    ("hlasm", "state_mutation", "         TR    BUF(80),TOUPPER"),
    ("hlasm", "sync_locks", "         LAA   R1,R2,COUNTER"),
    ("hlasm", "thread_sleeps", "         STIMER REAL,TICK,BINTVL=TEN"),
    # REXX
    ("rexx", "branch", "do 12\n  say 'x'\nend"),
    ("rexx", "cleanup", "address tso \"DELETE 'MY.WORK.DATA'\""),
    ("rexx", "cleanup", "address ispexec\n'TBCLOSE CUSTTAB'"),
    ("rexx", "high_risk_execution", "rc2 = bpxwunix(cmdline,,out.)"),
    ("rexx", "io", "x = listdsi(dsname)"),
    ("rexx", "io", "address syscall 'readfile (path) lines.'"),
    ("rexx", "ipc_rpc_bridges", "x = socket('CONNECT', sid, addr)"),
    ("rexx", "safety", "if datatype(n, 'W') then t = t + n"),
    ("rexx", "state_mutation", "'ISPEXEC VPUT (CUSTNO) SHARED'"),
    ("rexx", "telemetry", 'address ispexec "LOG MSG(ABC001)"'),
    ("rexx", "thread_sleeps", 'address syscall "sleep 9"'),
    ("rexx", "ui_framework", "address ispexec\n'TBDISPL CUSTTAB PANEL(P1)'"),
    # CLIST
    ("clist", "cleanup", "DELETE 'MY.WORK.DATA'"),
    ("clist", "high_risk_execution", "SUBMIT 'MY.JCL(RUN1)'"),
    ("clist", "io", "ISPEXEC LMOPEN DATAID(&D1)"),
    ("clist", "high_risk_execution", "IF &RC > 4 THEN EXIT CODE(8)"),
    ("clist", "safety", "IF &DATATYPE(&N) = NUM THEN GOTO OK"),
    ("clist", "safety_bypasses", "ERROR RETURN"),
    ("clist", "state_mutation", "SET &&ROW&I = 5"),
    ("clist", "time_date_logic", "SET &D = &SYS4DATE"),
    ("clist", "ui_framework", "ISPEXEC SELECT PANEL(MAIN1)"),
    # Db2 SQL
    ("db2_sql", "auth_middleware", "CREATE TRUSTED CONTEXT CTX1 BASED UPON CONNECTION USING SYSTEM AUTHID APP1;"),
    ("db2_sql", "cleanup", "CONNECT RESET;"),
    ("db2_sql", "comprehensions", "SELECT AVG(AMT) FROM T1;"),
    ("db2_sql", "events", "VALUES DB2MQ.MQSEND('SVC1', V_MSG);"),
    ("db2_sql", "explicit_casts", "SET V_N = INTEGER(V_TXT);"),
    ("db2_sql", "ipc_rpc_bridges", "CALL REMOTE1.SCH1.PROC1(V_A);"),
    ("db2_sql", "listeners", "CREATE TRIGGER T1 AFTER UPDATE OF AMT, QTY ON LEDG1"),
    ("db2_sql", "safety", "IF SQLCODE <> 0 THEN SET V_E = 1; END IF;"),
    ("db2_sql", "scientific", "SELECT STDDEV(AMT) FROM T1;"),
    ("db2_sql", "sync_locks", "SELECT A FROM T1 WITH RS USE AND KEEP EXCLUSIVE LOCKS;"),
    ("db2_sql", "time_date_logic", "SET V_D = V_START + 3 MONTHS;"),
    # Easytrieve, CSD, BMS
    ("easytrieve", "io", "  SQL FETCH C1 INTO :A"),
    ("easytrieve", "panics_and_aborts", "  CALL CEE3ABD USING (CODE1 CLN1)"),
    ("easytrieve", "state_mutation", "  MASTER:BALANCE = 0"),
    ("csd", "system_config_mutation", " APPEND LIST(L1) TO(L2)"),
    ("bms", "ui_framework", "PSET1    DFHPSD SUFFIX=A,VIEWPOS=(1,1)"),
]

NOT_FOUND = [
    ("pli", "bitwise_ops", " IF A ^= B THEN S ||= T;"),  # not-equal and append, no bit operation
    ("pli", "bitwise_ops", " IF OPEN1 & READY1 THEN X = 1;"),  # a plain logical AND
    ("pli", "concurrency", " EXEC CICS ENQ RESOURCE(KEY1);"),  # ruling 2026-12-29
    ("pli", "memory_alloc", " FREE NODE1;"),  # ruling 2026-12-29
    ("pli", "memory_alloc", " EXEC CICS ALLOCATE SYSID('RMT1');"),  # a session
    ("pli", "sync_locks", " X = CS(I, J);"),  # an array element
    ("hlasm", "memory_alloc", "         FREEMAIN RU,LV=80,A=(1)"),  # ruling 2026-12-29
    ("hlasm", "concurrency", "         EXEC CICS DEQ RESOURCE(KEY1)"),  # ruling 2026-12-29
    ("hlasm", "state_mutation", "         XR    R5,R5"),
    ("rexx", "branch", "do label outer\n  x = 1\nend"),
    ("rexx", "io", "say 'READ the manual'"),
    ("clist", "io", "WRITE JOB DONE"),  # ruling 2026-12-27: a console write
    ("clist", "io", "CLOSFILE INDD"),  # ruling 2026-12-11: closing is cleanup's
    ("clist", "panics_and_aborts", "WRITE PRESS PF3 TO EXIT"),
    ("db2_sql", "explicit_casts", "CREATE TABLE T1 (A DECIMAL(9,2), B VARCHAR(20), C TIMESTAMP(6));"),
    ("db2_sql", "time_date_logic", "CREATE TABLE T1 (C TIMESTAMP(6));"),
    ("db2_sql", "scientific", "SELECT FLOOR(AMT) FROM T1;"),  # ruling 2026-12-28
    ("db2_sql", "time_date_logic", "SELECT EXTRACT(YEAR FROM D1) FROM T1;"),  # ruling 2026-12-28
    ("db2_sql", "comprehensions", "SELECT MAX(A, B) FROM T1;"),  # the scalar form
    ("db2_sql", "cleanup", "RELEASE SAVEPOINT S1;"),
    ("easytrieve", "io", "  WS-READ-CNT = 0"),
    ("easytrieve", "panics_and_aborts", "  WS-EXIT-SW = 1"),
]


def _count(lang, family, code):
    return run_snippet(lang, family, f"{HEADS.get(lang, '')}{code}\n")


@pytest.mark.parametrize(("lang", "family", "code"), FOUND, ids=lambda v: v[:40])
def test_form_is_found(lang, family, code):
    assert _count(lang, family, code) > _count(lang, family, "")


@pytest.mark.parametrize(("lang", "family", "code"), NOT_FOUND, ids=lambda v: v[:40])
def test_lookalike_is_left_alone(lang, family, code):
    assert _count(lang, family, code) == _count(lang, family, "")
