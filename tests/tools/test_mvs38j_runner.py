"""MVS 3.8J job runner (#8414): the printer-file parser and the card-reader submit, over fixture text and a local socket."""

import json
import socket
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "box" / "mvs38j"))
import runner

LOG = """\
 IEF403I TESTJOB - STARTED - TIME=12.00.01
 IEF285I   SYS1.PROCLIB                                 KEPT
 IEF142I TESTJOB STEP1 - STEP WAS EXECUTED - COND CODE 0008
 IEF285I   SYS90001.T120001.RA000.TESTJOB.TEMP          DELETED
 IEF272I TESTJOB STEP2 - STEP WAS NOT EXECUTED.
 IEF202I TESTJOB STEP3 - STEP WAS NOT RUN BECAUSE OF CONDITION CODES
 IEF450I TESTJOB STEP4 P1 - ABEND S0C7 U0000 SYSTEM=0C7 USER=0000
 IEF999X TESTJOB something this parser has not been taught
 $HASP395 TESTJOB  ENDED
"""


def test_steps_dispositions_and_abends_are_parsed():
    job = runner.parse_log(LOG)["jobs"][0]
    assert job["job"] == "TESTJOB" and job["ended"] and not job["jcl_error"]
    assert [(s["step"], s["executed"], s["cond_code"]) for s in job["steps"]] == [
        ("STEP1", True, 8),
        ("STEP2", False, None),
        ("STEP3", False, None),
    ]
    assert job["abends"] == [{"step": "STEP4", "system": "S0C7", "user": "U0000"}]
    assert [d["disposition"] for d in job["dispositions"]] == ["KEPT", "DELETED"]


def test_provenance_and_unknown_messages_are_counted_not_guessed():
    out = runner.parse_log(LOG)
    assert out["provenance"] == "mvs38j-run"
    assert out["unparsed_ief"] == 1


def test_a_jcl_error_is_flagged_and_the_job_filter_selects():
    text = LOG + " IEF452I BADJOB - JOB NOT RUN - JCL ERROR\n"
    assert [j["job"] for j in runner.parse_log(text, "badjob")["jobs"]] == ["BADJOB"]
    assert runner.parse_log(text, "badjob")["jobs"][0]["jcl_error"]
    assert runner.parse_log(text, "nosuch")["jobs"] == []


def test_the_parse_command_prints_json(tmp_path, capsys):
    f = tmp_path / "prt.txt"
    f.write_text(LOG)
    assert runner.main(["parse", str(f), "TESTJOB"]) == 0
    assert json.loads(capsys.readouterr().out)["jobs"][0]["steps"][0]["cond_code"] == 8


def test_submit_sends_80_column_cards_and_refuses_a_non_jcl_deck(tmp_path):
    deck = tmp_path / "d.jcl"
    deck.write_text("//T JOB\n//S EXEC PGM=IEFBR14\n")
    got = []
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        srv.settimeout(10)

        def serve():
            c, _ = srv.accept()
            with c:
                got.append(b"".join(iter(lambda: c.recv(4096), b"")))

        # daemon and an accept timeout: a submit that raises must fail this test, not hang the pytest run
        t = threading.Thread(target=serve, daemon=True)
        t.start()
        runner.submit(deck, "127.0.0.1", srv.getsockname()[1])
        t.join(10)
        assert not t.is_alive()
    assert [len(x) for x in got[0].decode().splitlines()] == [80, 80]
    bad = tmp_path / "bad.txt"
    bad.write_text("hello\n")
    with pytest.raises(ValueError):
        runner.submit(bad)


def test_wait_ignores_an_earlier_run_of_the_same_job_name(tmp_path):
    f = tmp_path / "prt.txt"
    f.write_text(LOG)
    assert not runner.wait_for_job(f, "TESTJOB", 0.2, since=f.stat().st_size, interval=0.05)
    assert runner.wait_for_job(f, "TESTJOB", 0.2, since=0, interval=0.05)


LIVE_285 = """\
IEF403I CATDS - STARTED - TIME=15.16.56
IEF142I CATDS S1 - STEP WAS EXECUTED - COND CODE 0000
IEF285I   GG.TEST.CATD                                 CATALOGED     *--------0
IEF285I   VOL SER NOS= MVSRES.
IEF142I CATDS S2 - STEP WAS EXECUTED - COND CODE 0000
IEF285I   GG.TEST.CATD                                 UNCATALOGED   *--------0
IEF285I   VOL SER NOS= MVSRES.
IEF285I   SYS26323.T151707.RA000.CATDS.T               PASSED        *--------0
IEF285I   SYS26323.T151707.RA000.CATDS.T               DELETED
$HASP395 CATDS    ENDED
"""


def test_ief285i_with_the_live_trailing_marker_is_parsed():
    """A live 3.8J log (2026-11-19) ends a disposition line in a `*--------0` marker; VOL SER lines are not dispositions."""
    job = runner.parse_log(LIVE_285)["jobs"][0]
    assert [(d["dsn"], d["disposition"]) for d in job["dispositions"]] == [
        ("GG.TEST.CATD", "CATALOGED"),
        ("GG.TEST.CATD", "UNCATALOGED"),
        ("SYS26323.T151707.RA000.CATDS.T", "PASSED"),
        ("SYS26323.T151707.RA000.CATDS.T", "DELETED"),
    ]


PROC_LOG = """\
IEF403I PJOB - STARTED - TIME=10.00.00
IEF142I PJOB COMPILE STEP1 - STEP WAS EXECUTED - COND CODE 0004
IEF142I PJOB LKED STEP1 - STEP WAS EXECUTED - COND CODE 0000
IEF272I PJOB GO STEP1 - STEP WAS NOT EXECUTED.
IEF450I PJOB STEP2 GO - ABEND S0C7 U0000 SYSTEM=0C7 USER=0000
IEF142I PJOB STEP3 - STEP WAS EXECUTED - COND CODE 0000
$HASP395 PJOB     ENDED
"""


def test_proc_steps_keep_the_step_and_procstep_names_apart():
    """A PROC step line names the procedure step BEFORE the job step that called it (live, #8414): both are kept, and a plain step has procstep None."""
    out = runner.parse_log(PROC_LOG)
    job = out["jobs"][0]
    assert [(s["step"], s["procstep"], s["executed"], s["cond_code"]) for s in job["steps"]] == [
        ("STEP1", "COMPILE", True, 4),
        ("STEP1", "LKED", True, 0),
        ("STEP1", "GO", False, None),
        ("STEP3", None, True, 0),
    ]
    assert job["abends"] == [{"step": "STEP2", "system": "S0C7", "user": "U0000"}]
    assert [(s["job"], s["step"], s["procstep"]) for s in out["step_log"]] == [
        ("PJOB", s["step"], s["procstep"]) for s in job["steps"]
    ]
