"""Strict extraction tests for CICS/mainframe (COBOL, CSD, JCL, PL/I, HLASM) and AGC assembly scarcity bounds (#11519)."""

import time

import pytest

from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


@pytest.mark.parametrize(
    "lang",
    ["cobol", "csd", "jcl", "pli", "hlasm", "agc_assembly"],
)
def test_cics_and_agc_dialects_declared_at_top_level(lang):
    lang_def = LANGUAGE_DEFINITIONS[lang]
    assert lang_def.get("scarcity_bounds_dialect") == lang
    assert "scarcity_bounds_dialect" not in lang_def["rules"]


def test_cobol_cics_delays_starts_and_perform_times():
    code = """       PROCEDURE DIVISION.
           EXEC CICS DELAY FOR SECONDS(5) END-EXEC.
           EXEC CICS START TRANSID('TRN1') INTERVAL(000100) END-EXEC.
           EXEC CICS DELAY INTERVAL(WS-WAIT-INT) END-EXEC.
           PERFORM PROCESS-ROW 20 TIMES.
           PERFORM RETRY-PARA WS-MAX-TRIES TIMES.
           GOBACK.
"""
    bounds = extract_scarcity_bounds("cobol", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("timeout", "EXEC CICS DELAY SECONDS", "5", "SECONDS", False) in summary
    assert ("timeout", "EXEC CICS START INTERVAL", "000100", None, False) in summary
    assert ("timeout", "EXEC CICS DELAY INTERVAL", "WS-WAIT-INT", None, True) in summary
    assert ("iteration", "PERFORM TIMES", "20", None, False) in summary
    assert ("iteration", "PERFORM TIMES", "WS-MAX-TRIES", None, True) in summary


def test_csd_pool_queue_and_timeout_bounds():
    code = """DEFINE TRANCLASS(TC01) GROUP(APP)
       MAXACTIVE(12) PURGETHRESH(50)
DEFINE FILE(ACCTFIL) GROUP(APP)
       STRINGS(20) STATUS(ENABLED)
DEFINE DB2ENTRY(DB2E) GROUP(APP)
       THREADLIMIT(10)
DEFINE TRANSACTION(TRN1) GROUP(APP)
       DTIMOUT(30) RUNAWAY(SYSTEM)
DEFINE TRANSACTION(TRN2) GROUP(APP)
       DTIMOUT(NO) RUNAWAY(NO)
DEFINE TCPIPSERVICE(HTTP) GROUP(APP)
       BACKLOG(100) SOCKETCLOSE(NO)
"""
    bounds = extract_scarcity_bounds("csd", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["symbolic"]) for b in bounds]
    assert ("pool", "MAXACTIVE", "12", False) in summary
    assert ("queue", "PURGETHRESH", "50", False) in summary
    assert ("pool", "STRINGS", "20", False) in summary
    assert ("pool", "THREADLIMIT", "10", False) in summary
    assert ("timeout", "DTIMOUT", "30", False) in summary
    assert ("timeout", "RUNAWAY", "SYSTEM", True) in summary
    assert ("queue", "BACKLOG", "100", False) in summary
    # `NO` entries must not be emitted as bounds
    assert all(b["literal"].upper() != "NO" for b in bounds)


def test_jcl_time_and_outlim_bounds():
    code = """//JOB1     JOB (ACCT),'RUN',TIME=(5,30)
//STEP1    EXEC PGM=MYPGM,TIME=10
//STEP2    EXEC PGM=OTHER,TIME=NOLIMIT
//SYSPRINT DD SYSOUT=*,OUTLIM=50000
//STEP3    EXEC PGM=SYM,TIME=&MAXTIME
"""
    bounds = extract_scarcity_bounds("jcl", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("timeout", "TIME", "(5,30)", "min,sec", False) in summary
    assert ("timeout", "TIME", "10", "min", False) in summary
    assert ("iteration", "OUTLIM", "50000", None, False) in summary
    assert ("timeout", "TIME", "&MAXTIME", "min", True) in summary
    assert all(b["literal"] != "NOLIMIT" for b in bounds)


def test_pli_delay_and_exec_cics():
    code = """PROC1: PROCEDURE OPTIONS(MAIN);
    /* DELAY(999); */
    DELAY(500);
    DELAY(WAIT_MS);
    EXEC CICS DELAY FOR MINUTES(2);
    S = 'DELAY(123)';
END PROC1;
"""
    bounds = extract_scarcity_bounds("pli", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["unit"], b["symbolic"]) for b in bounds]
    assert ("timeout", "DELAY", "500", None, False) in summary
    assert ("timeout", "DELAY", "WAIT_MS", None, True) in summary
    assert ("timeout", "EXEC CICS DELAY MINUTES", "2", "MINUTES", False) in summary
    assert len(bounds) == 3


def test_hlasm_dfhsit_stimer_and_exec_cics():
    code = """         DFHSIT MXT=100,ICVR=5000,ICV=1000,ICVTSD=500
         STIMER WAIT,BINTVL=WAITTIME
         EXEC CICS DELAY FOR SECONDS(3) END-EXEC
"""
    bounds = extract_scarcity_bounds("hlasm", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["symbolic"]) for b in bounds]
    assert ("pool", "MXT", "100", False) in summary
    assert ("timeout", "ICVR", "5000", False) in summary
    assert ("interval", "ICV", "1000", False) in summary
    assert ("interval", "ICVTSD", "500", False) in summary
    assert ("timeout", "BINTVL", "WAITTIME", True) in summary
    assert ("timeout", "EXEC CICS DELAY SECONDS", "3", False) in summary


def test_agc_assembly_apollo_bounds():
    code = """# APOLLO 11 EXECUTIVE / CONICS / AUTOPILOT BOUNDS
NO.CORES\tDEC\t6
COREINC\t\tDEC\t12
LTHVACA\t\tDEC\t44
DELTATT\t\tOCT\t37770\t\t# 80MS (TIME5)
DELAY200\tDEC\t16364\t\t# 200MS

\t\tUNIT\tSSP
\t\t\tITERCTR
\t\t\t20D

\t\tCA\tDELTATT
\t\tTS\tTIME5
\t\tCA\tDELTAT
\t\tTC\tWAITLIST
"""
    bounds = extract_scarcity_bounds("agc_assembly", code)
    summary = [(b["bound_kind"], b["construct"], b["literal"], b["symbolic"]) for b in bounds]
    assert ("pool", "NO.CORES", "6", False) in summary
    assert ("pool", "COREINC", "12", False) in summary
    assert ("pool", "LTHVACA", "44", False) in summary
    assert ("interval", "DELTATT", "37770", False) in summary
    assert ("interval", "DELAY200", "16364", False) in summary
    assert ("iteration", "SSP ITERCTR", "20D", False) in summary
    assert ("interval", "TIME5", "DELTATT", True) in summary
    assert ("timeout", "WAITLIST", "DELTAT", True) in summary


@pytest.mark.parametrize(
    "dialect,payload",
    [
        ("cobol", "EXEC CICS DELAY FOR SECONDS(" + " " * 20_000 + "5) END-EXEC"),
        ("csd", "MAXACTIVE(" + "1" * 20_000 + ")"),
        ("jcl", "TIME=(" + "1" * 20_000 + ")"),
        ("hlasm", "DFHSIT MXT=" + "1" * 20_000),
        ("agc_assembly", "NO.CORES" + " " * 20_000 + "DEC 6"),
    ],
    ids=["cobol_spaces", "csd_digits", "jcl_digits", "hlasm_digits", "agc_spaces"],
)
def test_cics_and_agc_redos_linear_scaling(dialect, payload):
    t0 = time.process_time()
    extract_scarcity_bounds(dialect, payload)
    assert time.process_time() - t0 < 0.25
