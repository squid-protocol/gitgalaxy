"""#3805: fresh-estate trials -- the ledger, `trial start` / `sync` / `close` / `report`.

The committed ledger (tests/cobol_mainframe/trials.json) must validate and its page and chart must be
current. A synthetic trial runs end to end on a tiny estate WITHOUT a real model: `trial start` scans,
refracts and converts it (the tickets), freezes the system and declares eligibility; the porting loop
(port_runner) runs with a stand-in `command` backend and a stand-in proof -- one program right at once,
one wrong until a `Trial-Cause: generator` commit lands in a temporary engine repo -- and `sync` shows
proven@1 and proven@2(generator), which the report bins. Start refuses a development estate and a late
exclusion; an exclusion edited into the ledger afterwards fails validation.
"""

import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.source_text import read_source
from gitgalaxy.tools.cobol_to_java import port_runner as pr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import trial  # noqa: E402


def test_the_ledger_is_valid_and_the_report_is_current():
    ledger = trial.load()
    assert trial.validate(ledger) == []
    assert {e["id"] for e in ledger["estates"] if e["status"] == "development"} >= {
        "aws-mainframe-modernization-carddemo", "cics-banking-sample-application-cbsa", "zopeneditor-sample",
        "cics-genapp", "zecs", "dsf"}  # fmt: skip
    assert trial.PAGE.read_text(encoding="utf-8") == trial.render(ledger), (
        "stale: python tests/tools/trial.py report --write"
    )
    assert trial.CHART.read_text(encoding="utf-8") == trial.render_svg(ledger), "stale: trial.py report --write"


FORECAST = ["--forecast", "whole_first_contact=0-1", "--forecast", "whole_closeout=1-2",
            "--forecast", "accounted_closeout=2-2", "--forecast", "first_try_proof=0-2"]  # fmt: skip


def _batch(name: str) -> str:
    return f"""\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. {name}.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT IN-FILE ASSIGN TO INFILE.
           SELECT OUT-FILE ASSIGN TO OUTFILE.
       DATA DIVISION.
       FILE SECTION.
       FD  IN-FILE.
       01  IN-REC.
           COPY INREC.
       FD  OUT-FILE.
       01  OUT-REC.
           COPY INREC.
       WORKING-STORAGE SECTION.
       01  WS-EOF            PIC X VALUE 'N'.
       PROCEDURE DIVISION.
       000-MAIN.
           OPEN INPUT IN-FILE OUTPUT OUT-FILE
           PERFORM UNTIL WS-EOF = 'Y'
               READ IN-FILE AT END MOVE 'Y' TO WS-EOF
               NOT AT END
                   ADD 1 TO IN-AMT
                   WRITE OUT-REC FROM IN-REC
               END-READ
           END-PERFORM
           CLOSE IN-FILE OUT-FILE
           GOBACK.
"""


# #8119: online CICS is in scope; this one COPYs a member the estate does not hold, so its source is missing
ONLINE = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. ONLINE1.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01  WS-MSG            PIC X(20) VALUE 'HELLO'.
       01  WS-TOTAL          PIC S9(7)V99 VALUE 0.
           COPY NOSUCHM.
       PROCEDURE DIVISION.
       000-MAIN.
           ADD 1 TO WS-TOTAL
           EXEC CICS SEND TEXT FROM(WS-MSG) END-EXEC
           EXEC CICS RETURN END-EXEC.
"""
INREC = """\
           05  IN-ID            PIC X(8).
           05  IN-AMT           PIC S9(7)V99.
"""


def _git(repo: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com"}  # fmt: skip
    argv = ["git", "-C", str(repo), *args]
    return subprocess.run(argv, check=True, capture_output=True, text=True, env=env).stdout  # noqa: S603


def _ledger(path: Path) -> Path:
    """A fresh ledger holding the committed one's development estates (no trials)."""
    committed = trial.load()
    path.write_text(json.dumps({**committed, "trials": []}), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def started(tmp_path_factory):
    base = tmp_path_factory.mktemp("trial")
    estate = base / "estate"
    for rel, text in {"cbl/GOODPGM.cbl": _batch("GOODPGM"), "cbl/FIXPGM.cbl": _batch("FIXPGM"),
                      "cbl/ONLINE1.cbl": ONLINE, "cpy/INREC.cpy": INREC}.items():  # fmt: skip
        (estate / rel).parent.mkdir(parents=True, exist_ok=True)
        (estate / rel).write_text(text, encoding="utf-8")
    engine = base / "engine"  # stands in for the engine checkout: its commits are the fixes
    engine.mkdir()
    _git(engine, "init", "-q")
    (engine / "README").write_text("engine\n", encoding="utf-8")
    _git(engine, "add", "README")
    _git(engine, "commit", "-q", "-m", "the frozen system")
    ledger = _ledger(base / "trials.json")
    common = ["--ledger", str(ledger), "--repo", str(engine)]
    rc = trial.main([*common, "start", "tiny-estate", "--estate-path", str(estate), "--work", str(base / "work"),
                     "--model", "stand-in", "--backend", "command", "--repo-url", "https://example.com/tiny",
                     "--ref", "abc123", *FORECAST])  # fmt: skip
    assert rc == 0
    return {"base": base, "estate": estate, "engine": engine, "ledger": ledger, "common": common,
            "project": base / "work" / "java_h2"}  # fmt: skip


def test_start_freezes_the_system_and_declares_eligibility_up_front(started):
    ledger = trial.load(started["ledger"])
    (t,) = ledger["trials"]
    assert (
        t["estate"] == "tiny-estate"
        and t["system"]["engine_commit"] == _git(started["engine"], "rev-parse", "HEAD").strip()
    )
    assert t["system"]["porting_rules_hash"] == trial.porting_rules_hash()[0] and t["system"]["model"] == "stand-in"
    assert t["eligible"] == ["FIXPGM", "GOODPGM"]
    assert t["out_of_scope"]["ONLINE1"] == ("source missing from the repo: COPY member NOSUCHM is not in the estate")
    assert (started["project"] / "ai_agent_jobs" / "FIXPGM_port_ticket.json").is_file()
    estate = next(e for e in ledger["estates"] if e["id"] == "tiny-estate")
    assert (estate["status"], estate["trialled_by"], estate["repo"], estate["ref"]) == (
        "development", t["id"], "https://example.com/tiny", "abc123")  # fmt: skip


def test_start_refuses_a_development_estate_and_a_late_exclusion(started, tmp_path):
    common = started["common"]
    for estate in ("aws-mainframe-modernization-carddemo", "tiny-estate"):  # built against / already trialled
        with pytest.raises(SystemExit, match="development estate"):
            trial.main([*common, "start", estate, "--estate-path", str(started["estate"]), "--work", str(tmp_path),
                        "--model", "m", "--backend", "command", "--exclude", "FIXPGM=too hard"])  # fmt: skip
    ledger = trial.load(started["ledger"])
    t = ledger["trials"][0]
    t["out_of_scope"]["FIXPGM"] = "declared: too hard"  # hiding a failure after the fact
    t["eligible"].remove("FIXPGM")
    t["programs"].pop("FIXPGM")
    assert any("eligibility changed after start" in e for e in trial.validate(ledger))


@pytest.mark.slow(reason="rehearses a whole estate trial (10.5s on a CI runner, limit 15s)")
def test_preview_rehearses_any_estate_and_writes_no_ledger(started, tmp_path, capsys):
    ledger_path = started["ledger"]
    before = ledger_path.read_bytes()
    out_json = tmp_path / "decl.json"
    # a burned estate id and an already trialled one are both accepted: a rehearsal is never first-try
    for estate in ("aws-mainframe-modernization-carddemo", "tiny-estate"):
        rc = trial.main(["--ledger", str(ledger_path), "preview", estate, "--estate-path", str(started["estate"]),
                         "--work", str(tmp_path / f"w-{estate}"), "--json", str(out_json)])  # fmt: skip
        assert rc == 0
    text = capsys.readouterr().out
    assert "eligible: 2  out of scope: 1" in text and "source missing from the repo" in text
    decl = json.loads(out_json.read_text(encoding="utf-8"))
    assert decl["eligible"] == ["FIXPGM", "GOODPGM"] and list(decl["out_of_scope"]) == ["ONLINE1"]
    assert ledger_path.read_bytes() == before  # no trial, no status change
    ledger = trial.load(ledger_path)
    assert (
        next(e for e in ledger["estates"] if e["id"] == "aws-mainframe-modernization-carddemo")["status"]
        == "development"
    )


def test_preview_honours_declared_exclusions(started, tmp_path, capsys, monkeypatch):
    # Both calls scan the same estate: run the scan once (it is the whole cost; the declaration is what is under test).
    import java_target_matrix as jtm

    cache: dict[str, object] = {}
    for name in ("refactor", "generate"):
        real = getattr(jtm, name)

        def once(*a, _real=real, _name=name, **kw):
            if _name not in cache:
                cache[_name] = _real(*a, **kw)
            return cache[_name]

        monkeypatch.setattr(jtm, name, once)
    rc = trial.main(["--ledger", str(started["ledger"]), "preview", "x", "--estate-path", str(started["estate"]),
                     "--work", str(tmp_path / "w"), "--exclude", "FIXPGM=too hard"])  # fmt: skip
    assert rc == 0
    assert "declared: too hard" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="did not find"):
        trial.main(["--ledger", str(started["ledger"]), "preview", "x", "--estate-path", str(started["estate"]),
                    "--work", str(tmp_path / "w2"), "--exclude", "NOPE=why"])  # fmt: skip


def _backend(tmp_path: Path) -> str:
    """A stand-in model: GOODPGM right at once; FIXPGM right only once the engine repo has a FIXED marker."""
    script = tmp_path / "backend.py"
    script.write_text(
        "import sys, pathlib\n"
        "prompt = pathlib.Path(sys.argv[1]).read_text()\n"
        "right = 'port GOODPGM' in prompt or pathlib.Path(sys.argv[2], 'FIXED').is_file()\n"
        "print('```java\\npackage x;\\n// ' + ('RIGHT' if right else 'WRONG') + '\\n```')\n",
        encoding="utf-8",
    )
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))} {{prompt_file}} {shlex.quote(str(tmp_path))}"


def _proof(tmp_path: Path) -> str:
    """A stand-in harness: proven when the port says RIGHT."""
    script = tmp_path / "proof.py"
    script.write_text("import sys, pathlib\n"
                      "port = next(pathlib.Path(sys.argv[1]).rglob('*.java')).read_text()\n"
                      "sys.exit(0 if 'RIGHT' in port else 1)\n", encoding="utf-8")  # fmt: skip
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))} {{port_dir}} {{report_dir}}"


def _attempt(project: Path, key: str, backend: str, proof: str) -> None:
    assert pr.main(["run", str(project), "--ticket", key, "--backend", "command", "--model", "stand-in",
                    "--command", backend]) == 0  # fmt: skip
    pr.main(["prove", str(project), "--ticket", key, "--command", proof])


def test_a_synthetic_trial_end_to_end(started, tmp_path):
    project, engine, common = started["project"], started["engine"], started["common"]
    trial_id = trial.load(started["ledger"])["trials"][0]["id"]
    backend, proof = _backend(tmp_path), _proof(tmp_path)
    _attempt(project, "GOODPGM", backend, proof)
    _attempt(project, "FIXPGM", backend, proof)
    assert trial.main([*common, "sync", trial_id, "--project", str(project)]) == 0
    progs = trial.load(started["ledger"])["trials"][0]["programs"]
    assert (progs["GOODPGM"]["final"], progs["FIXPGM"]["final"]) == ("proven@1", "open")
    assert progs["FIXPGM"]["attempts"][0]["cause"] is None  # nothing has happened since the failure yet

    (tmp_path / "FIXED").write_text("", encoding="utf-8")  # the fix: the generator now gives the model what it needs
    (engine / "gen.py").write_text("fixed\n", encoding="utf-8")
    _git(engine, "add", "gen.py")
    _git(engine, "commit", "-q", "-m", "generator: carry the record layout\n\nTrial-Cause: generator FIXPGM")
    fix = _git(engine, "rev-parse", "HEAD").strip()
    _attempt(project, "FIXPGM", backend, proof)
    for _ in range(2):  # idempotent
        assert trial.main([*common, "attempt", trial_id, "--project", str(project)]) == 0
    ledger = trial.load(started["ledger"])
    fixpgm = ledger["trials"][0]["programs"]["FIXPGM"]
    assert fixpgm["final"] == "proven@2(generator)"
    assert [(a["n"], a["outcome"], a["cause"], a["fix_commit"]) for a in fixpgm["attempts"]] == [
        (1, "failed", "generator", fix), (2, "proven", None, None)]  # fmt: skip

    s = trial.summary(ledger)[ledger["trials"][0]["system"]["engine_version"]]
    assert s["bins"] == {"@1": {"tiny-estate": 1}, "@2": {"tiny-estate": 1}} and (s["first"], s["counted"]) == (1, 2)
    assert trial.headline(ledger).startswith("first-try proof rate: 1/2 (50%) on 1 fresh estates at engine ")
    assert trial.fixes_per_estate(ledger)["tiny-estate"]["generator"] == 1
    page, svg = trial.render(ledger), trial.render_svg(ledger)
    assert "| trial-001 | FIXPGM | unknown | proven@2(generator) | 1:failed/generator" in page
    assert "out-of-scope(source missing from the repo" in page
    assert "| program | status | oracle | final |" in trial.trial_page(ledger, ledger["trials"][0])
    ledger["trials"][0]["programs"]["FIXPGM"]["attempts"][0]["oracle"] = "bogus"  # #8325
    assert any("oracle must be one of" in e for e in trial.validate(ledger))
    del ledger["trials"][0]["programs"]["FIXPGM"]["attempts"][0]["oracle"]
    assert "tiny-estate: 1 @2" in svg and "training data" in svg and "declared up front" in svg

    assert trial.main([*common, "close", trial_id]) == 0
    with pytest.raises(SystemExit, match="closed"):
        trial.main([*common, "sync", trial_id, "--project", str(project)])


def test_a_retry_with_no_fix_is_the_models_and_a_recorded_attempt_is_never_rewritten():
    ev = [{"event": "proposed", "ticket": "P", "attempt": 1, "started": "2026-09-28T10:00:00+00:00",
           "at": "2026-09-28T10:00:05+00:00", "model": "m"},
          {"event": "proof-failed", "ticket": "P", "attempt": 1, "at": "2026-09-28T10:01:00+00:00"},
          {"event": "no-port", "ticket": "P", "attempt": 2, "started": "2026-09-28T10:02:00+00:00",
           "at": "2026-09-28T10:03:00+00:00", "model": "m", "error": "timeout"},
          {"event": "proposed", "ticket": "P", "attempt": 2, "started": "2026-09-28T10:04:00+00:00",
           "at": "2026-09-28T10:05:00+00:00", "model": "m"},
          {"event": "proven", "ticket": "P", "attempt": 2, "at": "2026-09-28T10:06:00+00:00"}]  # fmt: skip
    got = trial.attempts_from_log(ev, "P", [])
    assert [(a["outcome"], a["cause"]) for a in got] == [("failed", "model"), ("error", "model"), ("proven", None)]
    assert trial.final_of(got) == "proven@3(model,model)"
    t = {"id": "t", "programs": {"P": {"attempts": [{**got[0], "outcome": "no-port"}], "final": "open"}}}
    with pytest.raises(SystemExit, match="never rewritten"):
        trial.sync(t, ev, [])


def test_oracle_status_is_carried_and_a_compile_failure_is_not_a_model_failure():
    """#8325 (Amendment 4): cobc's compile status rides on the attempt; absent on old events; never a model cause."""
    ev = [{"event": "proposed", "ticket": "P", "started": "2026-09-28T10:00:00+00:00",
           "at": "2026-09-28T10:00:05+00:00", "model": "m"},
          {"event": "proof-failed", "ticket": "P", "at": "2026-09-28T10:01:00+00:00", "oracle": "compile-failed"},
          {"event": "proposed", "ticket": "P", "started": "2026-09-28T10:02:00+00:00",
           "at": "2026-09-28T10:03:00+00:00", "model": "m"},
          {"event": "proven", "ticket": "P", "at": "2026-09-28T10:04:00+00:00", "oracle": "compiled"}]  # fmt: skip
    got = trial.attempts_from_log(ev, "P", [])
    assert [a.get("oracle") for a in got] == ["compile-failed", "compiled"]
    assert got[0]["cause"] is None and trial.final_of(got) == "proven@2(oracle)"
    p = {"final": trial.final_of(got), "attempts": got}
    assert trial.program_state({"final": "open", "attempts": got[:1]}) == ("couldn't run", None)
    assert trial._oracle(p) == "compiled" and trial._oracle({"attempts": []}) == "-"
    old = trial.attempts_from_log([{**e, "oracle": None} for e in ev], "P", [])
    assert all("oracle" not in a for a in old) and old[0]["cause"] == "model"
    again = trial.attempts_from_log(ev, "P", [])
    assert again == got  # idempotent for sync


def _proc(body: str, data: str = "") -> str:
    return (
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. P1.\n       DATA DIVISION.\n"
        f"       WORKING-STORAGE SECTION.\n{data}       PROCEDURE DIVISION.\n{body}"
    )


def test_display_is_an_output_channel_but_only_as_a_statement():
    """#3806: SYSOUT is compared (#4056), so a program that only DISPLAYs is eligible; a USAGE DISPLAY clause,
    a DISPLAY-... name, a comment or a data-division mention is not a statement."""
    sk = {"program": {"language": "cobol"}}
    shows = _proc("           DISPLAY 'HELLO'\n           GOBACK.\n")
    assert trial.out_of_scope_reason(sk, shows, False) is None
    for text in (
        _proc("           GOBACK.\n", "       01  WS-A PIC 9 USAGE DISPLAY.\n"),
        _proc("           MOVE 1 TO DISPLAY-COUNT\n           GOBACK.\n"),
        _proc("      * DISPLAY 'NOT A STATEMENT'\n           GOBACK.\n"),
        _proc("           MOVE 1 TO X *> DISPLAY 'x'\n           GOBACK.\n"),
    ):
        assert "sets no RETURN-CODE" in trial.out_of_scope_reason(sk, text, False)
    writes = {"sections": {"datasets": {"facts": [{"internal_name": "O", "modes": ["OUTPUT"]}]}}, **sk}
    assert trial.out_of_scope_reason(writes, _proc("           GOBACK.\n"), False) is None


def test_return_code_is_an_output_channel_but_only_when_set():
    """#3806: the harness compares the step's RETURN-CODE, so a program that sets it is eligible; a read, a
    comment, a longer name or a data-division mention is not a set."""
    sk = {"program": {"language": "cobol"}}
    for body in (
        "           MOVE 4 TO RETURN-CODE\n           GOBACK.\n",
        "           ADD 1 TO RETURN-CODE\n           GOBACK.\n",
        "           COMPUTE RETURN-CODE = WS-A + 1\n           GOBACK.\n",
        "           ADD 1 TO WS-A GIVING RETURN-CODE\n           GOBACK.\n",
    ):
        assert trial.out_of_scope_reason(sk, _proc(body), False) is None, body
    for text in (
        _proc("           MOVE RETURN-CODE TO WS-A\n           GOBACK.\n"),
        _proc("      * MOVE 4 TO RETURN-CODE\n           GOBACK.\n"),
        _proc("           MOVE 4 TO WS-RETURN-CODE\n           GOBACK.\n"),
        _proc("           MOVE 4 TO RETURN-CODE-X\n           GOBACK.\n"),
        _proc("           GOBACK.\n", "       01  WS-A PIC 9.\n           MOVE 4 TO RETURN-CODE.\n"),
    ):
        assert "sets no RETURN-CODE" in trial.out_of_scope_reason(sk, text, False), text


def test_abend_is_an_output_channel_but_only_as_a_call_to_the_stub():
    """#3806: the harness records a CEE3ABD abend and a proof needs the same abend on both sides, so a program
    that calls the stub is eligible; a comment, a data-division mention, a variable target or ILBOABN0 (no stub)
    is not."""
    sk = {"program": {"language": "cobol"}}
    for body in (
        "           CALL 'CEE3ABD' USING WS-CODE WS-TIMING\n           GOBACK.\n",
        '           CALL "CEE3ABD" USING WS-CODE WS-TIMING\n           GOBACK.\n',
    ):
        assert trial.out_of_scope_reason(sk, _proc(body), False) is None, body
    for text in (
        _proc("      * CALL 'CEE3ABD' USING X\n           GOBACK.\n"),
        _proc("           CALL WS-CEE3ABD USING X\n           GOBACK.\n"),
        _proc("           CALL 'ILBOABN0' USING X\n           GOBACK.\n"),
        _proc("           GOBACK.\n", "       01  WS-A PIC X VALUE 'CEE3ABD'.\n           CALL 'CEE3ABD'.\n"),
    ):
        assert "does not abend" in trial.out_of_scope_reason(sk, text, False), text


def _fd_program(select_fd: str) -> str:
    return (
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. P1.\n       ENVIRONMENT DIVISION.\n"
        "       INPUT-OUTPUT SECTION.\n       FILE-CONTROL.\n           SELECT IN-FILE ASSIGN TO INFILE.\n"
        f"       DATA DIVISION.\n       FILE SECTION.\n{select_fd}"
        "       WORKING-STORAGE SECTION.\n       01  WS-A PIC X.\n       PROCEDURE DIVISION.\n"
        "           DISPLAY 'X'\n           GOBACK.\n"
    )


def test_an_inline_fd_record_is_a_layout_but_only_with_an_01_and_pictures():
    """#3806: layout_fields reads an FD record from the program itself, so an inline 01 with PICTURE items is a
    layout; an FD with no record, no picture or only a comment is not. A COPY in the FD still is."""
    sk = {
        "program": {"language": "cobol"},
        "sections": {
            "datasets": {"facts": [{"internal_name": "IN-FILE", "modes": ["INPUT"]}]},
            "file_control": {"facts": [{"select_name": "IN-FILE", "fd_copies": None}]},
        },
    }
    inline = (
        "       FD  IN-FILE.\n       01  IN-REC.\n           05 IN-ID  PIC 9(5).\n           05 IN-REST PIC X(10).\n"
    )
    assert trial.out_of_scope_reason(sk, _fd_program(inline), False) is None
    indexed = {
        **sk,
        "sections": {**sk["sections"], "datasets": {"facts": [{"internal_name": "IN-FILE", "modes": ["I-O"]}]}},
    }
    assert trial.out_of_scope_reason(indexed, _fd_program(inline), False) is None
    for fd in (
        "       FD  IN-FILE.\n",
        "       FD  IN-FILE\n           RECORD CONTAINS 80 CHARACTERS.\n       01  IN-REC.\n",
        "      * FD  IN-FILE.\n      * 01  IN-REC.\n      *     05 IN-ID PIC 9(5).\n",
        "       FD  OTHER-FILE.\n       01  O-REC.\n           05 O-ID PIC 9(5).\n",
    ):
        assert "no record layout" in trial.out_of_scope_reason(sk, _fd_program(fd), False), fd
    # the next FD's record is not this FD's layout
    two = "       FD  IN-FILE.\n       FD  OUT-FILE.\n       01  O-REC.\n           05 O-ID PIC 9(5).\n"
    assert "no record layout" in trial.out_of_scope_reason(sk, _fd_program(two), False)
    # shipped data needs no layout
    assert trial.out_of_scope_reason(sk, _fd_program("       FD  IN-FILE.\n"), True) is None


def test_online_db2_ims_and_mq_programs_are_in_scope():
    """#8119: pre-registration section 5 scopes CICS online and batch COBOL, and the harness has a CICS, Db2, IMS and
    MQ leg: a program is not out of scope for EXEC CICS, EXEC SQL, DL/I or MQI calls, and each is an output channel
    (the leg compares those calls). A program that is not COBOL is still out."""
    sk = {"program": {"language": "cobol"}}
    for body in ("           EXEC CICS SEND TEXT FROM(WS-A) END-EXEC\n           EXEC CICS RETURN END-EXEC.\n",
                 "           EXEC CICS READ FILE('F') INTO(WS-A) RIDFLD(WS-A) END-EXEC\n"
                 "           EXEC SQL SELECT A INTO :WS-A FROM T END-EXEC\n           GOBACK.\n",
                 "           EXEC SQL UPDATE T SET A = 1 END-EXEC\n           GOBACK.\n",
                 "           CALL 'CBLTDLI' USING WS-A WS-A WS-A\n           GOBACK.\n",
                 "           EXEC DLI GU USING PCB(1) END-EXEC\n           GOBACK.\n",
                 "           CALL 'MQPUT' USING WS-A WS-A\n           GOBACK.\n"):  # fmt: skip
        assert trial.out_of_scope_reason(sk, _proc(body), False, set()) is None, body
    other = {"program": {"language": "pli"}}
    assert trial.out_of_scope_reason(other, _proc("           EXEC CICS RETURN END-EXEC.\n"), False).startswith(
        "not COBOL"
    )


def test_a_resource_call_in_a_comment_is_no_output_channel():
    """#8119: EXEC CICS on a comment line or after `*>` is no call; a program with nothing else still has no output."""
    sk = {"program": {"language": "cobol"}}
    for body in ("      *    EXEC CICS RETURN END-EXEC\n           GOBACK.\n",
                 "           GOBACK. *> EXEC SQL COMMIT END-EXEC\n",
                 "           MOVE 'CALL ''MQPUT''' TO WS-A\n           GOBACK.\n"):  # fmt: skip
        assert "makes no CICS, SQL, DL/I or MQ call" in trial.out_of_scope_reason(sk, _proc(body), False), body


def test_a_copy_member_missing_from_the_estate_is_source_missing(tmp_path):
    """#8119 (section 5: source missing from the repo): a COPY or EXEC SQL INCLUDE member that is no estate file and
    that the translator does not ship puts the program out. A member of any extension or case, a BMS mapset's
    symbolic map, a shipped system member (DFHAID, SQLCA) or a register stand-in is in the estate; a COPY in a
    comment is no COPY."""
    (tmp_path / "cpy").mkdir()
    (tmp_path / "cpy" / "custrec.cpy").write_text("           05  C-ID PIC X(8).\n", encoding="utf-8")
    (tmp_path / "cpy" / "ACCTREC").write_text("           05  A-ID PIC X(8).\n", encoding="utf-8")
    (tmp_path / "bms").mkdir()
    (tmp_path / "bms" / "menu.bms").write_text("MNUSET   DFHMSD TYPE=&SYSPARM,LANG=COBOL\n", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "GITONLY").write_text("x\n", encoding="utf-8")
    members = trial.estate_members(tmp_path)
    assert {"CUSTREC", "ACCTREC", "MENU", "MNUSET", "DFHAID", "SQLCA", "CMQV"} <= members
    assert "GITONLY" not in members
    sk = {"program": {"language": "cobol"}}
    body = "           EXEC CICS RETURN END-EXEC.\n"
    for data in ("           COPY CUSTREC.\n", "           COPY ACCTREC.\n", "           COPY MNUSET.\n",
                 "           COPY DFHAID.\n", "           EXEC SQL INCLUDE SQLCA END-EXEC.\n",
                 "           COPY CMQV.\n", "      *    COPY NOSUCHM.\n"):  # fmt: skip
        assert trial.out_of_scope_reason(sk, _proc(body, data), False, members) is None, data
    for data, name in (("           COPY NOSUCHM.\n", "NOSUCHM"), ("           EXEC SQL INCLUDE DCLX END-EXEC.\n", "DCLX"),
                       ("           COPY DFHATTR.\n", "DFHATTR")):  # fmt: skip
        assert trial.out_of_scope_reason(sk, _proc(body, data), False, members) == (
            f"source missing from the repo: COPY member {name} is not in the estate"
        ), data


def test_every_equivalence_module_is_in_the_frozen_harness_or_named_outside_it():
    """#8119: the frozen system's harness commit covers each module a proof runs through; a new equivalence*.py
    module must join HARNESS_PATHS or NOT_HARNESS, and every listed path exists."""
    root = trial.REPO_ROOT
    modules = {p.relative_to(root).as_posix() for p in (root / "tests" / "tools").glob("equivalence*.py")}
    outside = {m for m in modules if any(fnmatch.fnmatch(m, pat) for pat in trial.NOT_HARNESS)}
    assert outside and modules <= set(trial.HARNESS_PATHS) | outside, sorted(
        modules - set(trial.HARNESS_PATHS) - outside
    )
    assert not set(trial.HARNESS_PATHS) & outside
    assert [p for p in trial.HARNESS_PATHS if not (root / p).exists()] == []
    assert all(any(fnmatch.fnmatch(m, pat) for m in modules) for pat in trial.NOT_HARNESS)


_UNLOCKED = ("CBACT01C", "CBACT02C", "CBACT03C", "CBACT04C", "CBCUS01C", "CBIMPORT", "CBTRN01C", "CBTRN02C", "CBTRN03C")
_FD_RECORD = re.compile(r"^.{6}\s*FD\s+([A-Z0-9-]+)[^\n]*\n(?:[^\n]*\n)*?.{6}\s*01\s+([A-Z0-9-]+)", re.M)


def test_every_inline_fd_record_of_the_unlocked_carddemo_programs_lays_out():
    """#3806: the nine CardDemo programs #5551 made eligible declare their records inline. Eligibility only says
    a layout exists; the generator must read it. Each FD record lays out through layout_fields, using the estate's
    copy directories. CBIMPORT's input record is built from COPY members (resolved only through app/cpy) and
    holds a REDEFINES (CVEXPORT): the generator fills the first alternative only (harness_report's `redefines`
    blocker), so that program's generated inputs need a hand rule. Burned estate only."""
    import equivalence_common as common

    base = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", "")) / "aws-mainframe-modernization-carddemo"
    if not (base / "app" / "cbl").is_dir():
        pytest.skip("CardDemo corpus not checked out")
    dirs = [base / "app" / "cpy", base / "app" / "cbl"]
    for prog in _UNLOCKED:
        rel = f"app/cbl/{prog}.cbl"
        found = _FD_RECORD.findall(read_source(base / rel).text)
        assert found, f"{prog}: no FD record found"
        for fd, record in found:
            assert common.layout_fields(base, rel, record, copy_dirs=dirs), f"{prog} {fd}: {record} has no fields"
    # without the estate's copy directory the COPY members do not resolve: named, not silent
    with pytest.raises(common.LayoutError):
        common.layout_fields(base, "app/cbl/CBIMPORT.cbl", "EXPORT-INPUT-RECORD")


# ---- #4493: the per-estate harness page ---------------------------------------------------
def _synthetic_ledger(private: bool = False) -> dict:
    def prog(final, attempts):
        return {"final": final, "attempts": attempts}

    def att(n, outcome, cause):
        return {"n": n, "outcome": outcome, "cause": cause, "fix_commit": None, "at": "2026-10-25", "model": "m"}

    estate = {
        "id": "fresh-1",
        "kind": "private",
        "status": "development",
        "label": "pilot-A",
        "trialled_by": "trial-001",
    }
    if not private:
        estate = {"id": "fresh-1", "kind": "public", "status": "development", "repo": "https://example.com/r",
                  "ref": "a" * 40, "trialled_by": "trial-001"}  # fmt: skip
    trial = {
        "id": "trial-001", "estate": "fresh-1", "started": "2026-10-25", "closed": None,
        "system": {"engine_version": "v", "model_version": "m", "backend": "command"},
        "eligible": ["A", "B", "C", "D"], "out_of_scope": {"E": "online (CICS)", "F": "online (CICS)"},
        "programs": {
            "A": prog("proven@1", [att(1, "proven", None)]),
            "B": prog("open", [att(1, "failed", "generator")]),
            "C": prog("open", [att(1, "no-port", "generator")]),
            "D": prog("open", []),
        },
    }  # fmt: skip
    return {"estates": [estate], "trials": [trial]}


def test_the_estate_page_puts_each_program_under_one_status_and_one_blocker():
    ledger = _synthetic_ledger()
    page = trial.trial_page(ledger, ledger["trials"][0])
    assert "programs in the estate: 6" in page and "proven: 1 of 4 eligible (25%)" in page
    assert "| B | differs |" in page and "| C | couldn't run |" in page and "| D | not attempted |" in page
    assert "online (CICS) (2): E, F" in page
    blockers = trial.trial_blockers(ledger["trials"][0])
    assert [(b["cause"], b["programs"]) for b in blockers] == [("generator", ["B", "C"]), ("undiagnosed", ["D"])]
    listed = [p for b in blockers for p in b["programs"]]
    assert sorted(listed) == ["B", "C", "D"]  # exactly one blocker each, the proven one under none
    assert "unlocks 2" in page


def test_fixing_a_blocker_drops_the_predicted_number_of_programs():
    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    before = trial.trial_blockers(t)[0]
    assert before["cause"] == "generator"
    predicted = len(before["programs"])
    for key in before["programs"]:  # the generator fix lands: both programs prove at attempt 2
        t["programs"][key]["attempts"].append(
            {"n": 2, "outcome": "proven", "cause": None, "fix_commit": None, "at": "2026-10-26", "model": "m"}
        )
        t["programs"][key]["final"] = "proven@2(generator)"  # fmt: skip
    after = trial.trial_blockers(t)
    assert [b["cause"] for b in after] == ["undiagnosed"]
    assert (
        sum(len(b["programs"]) for b in trial.trial_blockers(_synthetic_ledger()["trials"][0]))
        - sum(len(b["programs"]) for b in after)
        == predicted
    )


def test_a_private_estate_page_names_only_the_label():
    ledger = _synthetic_ledger(private=True)
    page = trial.trial_page(ledger, ledger["trials"][0])
    assert "pilot-A" in page and "fresh-1" not in page and "example.com" not in page
    assert list(trial.trial_pages(ledger)) == ["pilot-A.md"]


def test_the_estate_pages_are_checked_for_staleness_and_orphans(tmp_path):
    ledger = _synthetic_ledger()
    assert trial.stale_pages(ledger, tmp_path) == ["fresh-1.md"]
    trial.write_pages(ledger, tmp_path)
    assert trial.stale_pages(ledger, tmp_path) == []
    (tmp_path / "gone.md").write_text("x", encoding="utf-8")
    assert trial.stale_pages(ledger, tmp_path) == ["gone.md"]
    assert "[trial-001](trials/fresh-1.md)" in trial.render(ledger)


def test_preview_writes_a_rehearsal_page(started, tmp_path, capsys):
    page = tmp_path / "page.md"
    rc = trial.main([*started["common"], "preview", "tiny-estate", "--estate-path", str(started["estate"]),
                     "--work", str(tmp_path / "w"), "--page", str(page)])  # fmt: skip
    assert rc == 0
    text = page.read_text(encoding="utf-8")
    assert "(rehearsal)" in text and "not attempted" in text and "never first-try" in text


@pytest.mark.slow(reason="starts a whole estate trial (a scan and refract, 16s locally)")
def test_start_sync_close_regenerate_the_estate_pages(started, tmp_path, monkeypatch):
    """#4493: the page is part of the protocol -- no separate `report --write` between a step and `check`."""
    ledger_path = _ledger(tmp_path / "trials.json")
    pages = tmp_path / "pages"
    monkeypatch.setattr(trial, "LEDGER", ledger_path)
    monkeypatch.setattr(trial, "PAGE", tmp_path / ("trials" + ".md"))
    monkeypatch.setattr(trial, "CHART", tmp_path / "trials.svg")
    monkeypatch.setattr(trial, "PAGES", pages)
    common = ["--ledger", str(ledger_path), "--repo", str(started["engine"])]
    rc = trial.main([*common, "start", "tiny-estate", "--estate-path", str(started["estate"]),
                     "--work", str(tmp_path / "work"), "--model", "stand-in", "--backend", "command",
                     "--repo-url", "https://example.com/tiny", "--ref", "abc123", *FORECAST])  # fmt: skip
    assert rc == 0
    ledger = trial.load(ledger_path)
    assert trial.stale_pages(ledger, pages) == [] and (tmp_path / ("trials" + ".md")).is_file()
    page = (pages / ("tiny-estate" + ".md")).read_text(encoding="utf-8")
    assert "proven: 0 of 2 eligible" in page and "not attempted: 2" in page
    assert trial.main([*common, "check"]) == 0
    causes = [f"--cause={k}=generator" for k in ledger["trials"][0]["eligible"]]
    assert trial.main([*common, "close", ledger["trials"][0]["id"], *causes]) == 0
    assert trial.stale_pages(trial.load(ledger_path), pages) == []
    assert "not attempted" in (pages / ("tiny-estate" + ".md")).read_text(encoding="utf-8")
    assert trial.main([*common, "check"]) == 0


def test_sync_with_case_and_proof_blockers_writes_the_page_and_check_tracks_the_case(started, tmp_path, monkeypatch):
    """#4493 done-when 4, the CLI path: `sync --case --proof-blockers` records the harness block, regenerates the
    committed page with inputs, coverage and untranslated programs, `check` passes, and a case edit makes it stale."""
    import shutil

    import harness_report as hr

    ledger_path = tmp_path / "trials.json"
    shutil.copy(started["ledger"], ledger_path)
    ledger = trial.load(ledger_path)  # earlier tests attempt and close the shared trial: reset the copy
    ledger["trials"][0]["closed"] = None
    ledger["trials"][0]["programs"] = {k: {"final": "open", "attempts": []} for k in ledger["trials"][0]["programs"]}
    trial.save(ledger, ledger_path)
    cases = tmp_path / "cases"
    cases.mkdir()
    _cases(cases)
    monkeypatch.setattr(hr, "CASES", cases)
    monkeypatch.setattr(trial, "LEDGER", ledger_path)
    monkeypatch.setattr(trial, "PAGE", tmp_path / ("trials" + ".md"))
    monkeypatch.setattr(trial, "CHART", tmp_path / "trials.svg")
    monkeypatch.setattr(trial, "PAGES", tmp_path / "pages")
    pb = tmp_path / "pb.json"
    pb.write_text(json.dumps(_untranslated_res()), encoding="utf-8")
    common = ["--ledger", str(ledger_path), "--repo", str(started["engine"])]
    trial_id = trial.load(ledger_path)["trials"][0]["id"]
    rc = trial.main([*common, "sync", trial_id, "--project", str(tmp_path / "no-port-log"),
                     "--case", "GOODPGM=caseB", "--case", "FIXPGM=caseC", "--proof-blockers", str(pb)])  # fmt: skip
    assert rc == 0
    block = trial.load(ledger_path)["trials"][0]["harness"]
    assert block["cases"] == {"GOODPGM": "caseB", "FIXPGM": "caseC"}
    held = sorted(p for u in block["untranslated"] for p in u["programs"])
    assert held == ["a/NOCPY.cbl", "a/NOSTUB.cbl"]  # the non-burned program is dropped
    page = (tmp_path / "pages" / ("tiny-estate" + ".md")).read_text(encoding="utf-8")
    assert "| GOODPGM | caseB | 1 | IN (REC-B) | - | - |" in page
    assert "## Programs with no translation yet" in page and "a/NOSTUB.cbl" in page and "a/OTHER.cbl" not in page
    assert trial.main([*common, "check"]) == 0
    (cases / "caseB" / "case.json").write_text(json.dumps({"scenarios": [{}] * 3}), encoding="utf-8")
    assert trial.main([*common, "check"]) == 1  # the committed page no longer matches its case


def test_a_step_on_another_ledger_writes_no_repo_pages(started, tmp_path):
    before = trial.PAGE.read_bytes()
    assert trial.refresh_outputs(trial.load(started["ledger"]), started["ledger"]) == 0
    assert trial.PAGE.read_bytes() == before


def _cases(root):
    def write(name, case, cov=None):
        (root / name).mkdir(parents=True)
        (root / name / "case.json").write_text(json.dumps(case), encoding="utf-8")
        if cov:
            (root / name / "evidence.json").write_text(json.dumps({"coverage": cov}), encoding="utf-8")

    # generated + shipped + no-input datasets in one case; a big case for C, a small one for B
    write("caseB", {"scenarios": [{}], "datasets": {"IN": {"input": "@generate", "generate": {"record": "REC-B"}}}},
          {"paragraphs": {"covered": 3, "live": 4}, "branches": {"covered": 1, "total": 2}})  # fmt: skip
    write("caseC", {"scenarios": [{}] * 2, "scenario_generate": {"count": 8},
                    "datasets": {"A": {"input": "a.dat"}, "B": {}}})  # fmt: skip


def test_the_page_reports_inputs_coverage_and_sorts_blockers_by_tests_unlocked(tmp_path):
    _cases(tmp_path)
    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    t["programs"]["D"]["attempts"] = [
        {"n": 1, "outcome": "failed", "cause": "engine", "fix_commit": None, "at": "2026-10-25", "model": "m"}
    ]
    facts = trial.case_facts({"B": "caseB", "C": "caseC", "ZZ": "missing"}, tmp_path)
    assert sorted(facts) == ["B", "C"] and facts["B"]["tests"] == 1 and facts["C"]["tests"] == 10
    blockers = trial.trial_blockers(t, facts)
    assert [(b["cause"], b["tests_unlocked"]) for b in blockers] == [("generator", 11), ("engine", 0)]
    page = trial.trial_page(ledger, t, facts=facts)
    assert "paragraphs 3 of 4 (75%), branches 1 of 2 (50%) exercised, over 1 program" in page
    assert "| B | caseB | 1 | IN (REC-B) | - | - |" in page
    assert "| C | caseC | 10 | - | A | B |" in page
    assert "No equivalence case yet (inputs not measured): A, D." in page
    assert "unlocks 2 programs, 11 tests" in page


def test_a_page_without_cases_is_unchanged(tmp_path):
    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    assert trial.case_facts(None, tmp_path) == {}
    page = trial.trial_page(ledger, t, facts={})
    assert page == trial.trial_page(ledger, t)
    assert "## Input generation" not in page and "tests)" not in page and "not measured here" in page
    assert all("tests_unlocked" not in b for b in trial.trial_blockers(t))


def test_unlocked_test_count_matches_the_prediction_after_a_fix(tmp_path):
    _cases(tmp_path)
    t = _synthetic_ledger()["trials"][0]
    facts = trial.case_facts({"B": "caseB", "C": "caseC"}, tmp_path)
    top = trial.trial_blockers(t, facts)[0]
    proven_tests = sum(facts[k]["tests"] for k in top["programs"] if k in facts)
    for key in top["programs"]:
        t["programs"][key]["final"] = "proven@2(generator)"
        t["programs"][key]["attempts"].append(
            {"n": 2, "outcome": "proven", "cause": None, "fix_commit": None, "at": "2026-10-26", "model": "m"}
        )
    runnable = sum(f["tests"] for k, f in facts.items() if trial.program_state(t["programs"][k])[0] == "proven")
    assert runnable - 0 == top["tests_unlocked"] == proven_tests


def _limit_cases(root, corpora):
    """caseR: a generated record with a RENAMES; caseM: an MQ and a RECFM V input; the corpus holds the copybook."""
    cpy = corpora / "estate" / "ren.cpy"
    cpy.parent.mkdir(parents=True)
    cpy.write_text("       01 REC.\n          05 A PIC X.\n          66 R RENAMES A.\n", encoding="utf-8")
    ren = {"corpus": "estate", "scenarios": [{}],
           "datasets": {"REN": {"input": "@generate", "generate": {"copybook": "ren.cpy", "record": "REC"}}}}  # fmt: skip
    mq = {"scenarios": [{}] * 2, "mq": {}, "datasets": {"V": {"input": "v.dat", "record_format": "VB"}}}
    for name, case in (("caseR", ren), ("caseM", mq)):
        (root / name).mkdir(parents=True)
        (root / name / "case.json").write_text(json.dumps(case), encoding="utf-8")


def test_the_page_names_the_input_generation_limits_by_cause(tmp_path):
    cases, corpora = tmp_path / "cases", tmp_path / "corpora"
    _limit_cases(cases, corpora)
    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    facts = trial.case_facts({"B": "caseR", "C": "caseM"}, cases, [corpora])
    page = trial.trial_page(ledger, t, facts=facts)
    assert "## Input-generation limits" in page
    assert "RENAMES (#4266)" in page and "caseR: REN (REC)" in page
    assert "RECFM V" in page and "MQ queue model" in page
    # the layout is read only when the corpus is: without roots the RENAMES is not claimed
    bare = trial.trial_page(ledger, t, facts=trial.case_facts({"B": "caseR"}, cases))
    assert "RENAMES" not in bare and "## Input-generation limits" not in bare


def test_a_page_without_limits_has_no_limits_section(tmp_path):
    _cases(tmp_path)
    ledger = _synthetic_ledger()
    page = trial.trial_page(ledger, ledger["trials"][0], facts=trial.case_facts({"B": "caseB", "C": "caseC"}, tmp_path))
    assert "## Input-generation limits" not in page


def _untranslated_res():
    def row(corpus, prog, classes, burned=True, error=None):
        return {"corpus": corpus, "program": prog, "burned": burned, "classes": classes} | (
            {"error": error} if error else {}
        )

    return {"untranslated": [
        row("estate", "a/NOCPY.cbl", ["refused: CopyUnresolved"], error="CopyUnresolved COPY MYBOOK: not found"),
        row("estate", "a/NOSTUB.cbl", ["EXEC SQL SELECT"]),
        row("estate", "a/OTHER.cbl", ["EXEC SQL SELECT"], burned=False),
    ]}  # fmt: skip


def test_the_page_names_untranslated_programs_by_cause():
    import harness_report as hr

    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    page = trial.trial_page(ledger, t, untranslated=hr.untranslated_blockers(_untranslated_res()))
    assert "## Programs with no translation yet" in page
    assert "COPY MYBOOK" in page and "a/NOSTUB.cbl" in page
    assert "a/OTHER.cbl" not in page  # a non-burned program is never named
    assert page.count("a/NOCPY.cbl") == 2  # once in the fix line, once in its item: one blocker only


def test_a_page_without_untranslated_programs_is_unchanged():
    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    assert trial.trial_page(ledger, t, untranslated=[]) == trial.trial_page(ledger, t)
    assert "no translation yet" not in trial.trial_page(ledger, t)


def test_preview_reads_proof_blockers(started, tmp_path):
    pb = tmp_path / "pb.json"
    pb.write_text(json.dumps(_untranslated_res()), encoding="utf-8")
    page = tmp_path / "page.md"
    rc = trial.main([*started["common"], "preview", "tiny-estate", "--estate-path", str(started["estate"]),
                     "--work", str(tmp_path / "w"), "--page", str(page), "--proof-blockers", str(pb)])  # fmt: skip
    assert rc == 0 and "COPY MYBOOK" in page.read_text(encoding="utf-8")


# ---- #4493 Done-when 4: a committed trial's page carries what a rehearsal page does ---------
def _harness_error(e):  # the frozen-system error also names `harness_commit`
    return "harness." in e or "harness holds" in e


def _harnessed(tmp_path):
    _cases(tmp_path)
    ledger = _synthetic_ledger()
    pb = tmp_path / "pb.json"
    pb.write_text(json.dumps(_untranslated_res()), encoding="utf-8")
    trial.attach_harness(ledger["trials"][0], {"B": "caseB", "C": "caseC"}, pb)
    return ledger


def test_a_committed_trial_page_carries_inputs_coverage_and_untranslated_programs(tmp_path):
    ledger = _harnessed(tmp_path)
    assert not any(_harness_error(e) for e in trial.validate(ledger))
    page = trial.trial_pages(ledger, tmp_path)["fresh-1.md"]
    assert "paragraphs 3 of 4 (75%), branches 1 of 2 (50%) exercised" in page
    assert "| B | caseB | 1 | IN (REC-B) | - | - |" in page
    assert "## Programs with no translation yet" in page and "a/NOSTUB.cbl" in page
    assert "a/OTHER.cbl" not in page  # a non-burned program is never named
    assert "unlocks 2 programs, 11 tests" in page  # blockers sorted by tests unlocked


def test_a_trial_without_a_harness_block_renders_the_ledger_only_page(tmp_path):
    ledger = _synthetic_ledger()
    assert "harness" not in ledger["trials"][0]
    assert trial.trial_pages(ledger, tmp_path)["fresh-1.md"] == trial.trial_page(ledger, ledger["trials"][0])
    trial.attach_harness(ledger["trials"][0], {}, None)
    assert "harness" not in ledger["trials"][0]  # added only when non-empty


def test_the_harness_block_is_validated():
    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    for bad in ({}, {"cases": {"ZZ": "c"}}, {"cases": {"B": ""}}, {"untranslated": [{"fix": "x"}]}, {"other": 1}):
        t["harness"] = bad
        assert any(_harness_error(e) for e in trial.validate(ledger)), bad
    t["harness"] = {"cases": {"B": "caseB"}}
    assert not any(_harness_error(e) for e in trial.validate(ledger))


def test_a_case_edit_makes_the_committed_page_stale(tmp_path):
    ledger = _harnessed(tmp_path)
    case = tmp_path / "caseB" / "case.json"
    before = trial.trial_pages(ledger, tmp_path)["fresh-1.md"]
    case.write_text(json.dumps({"scenarios": [{}] * 3}), encoding="utf-8")
    assert trial.trial_pages(ledger, tmp_path)["fresh-1.md"] != before


# ---- #4493 Done-when 4: the first fresh estate's page reaches the `generated` branch ---------
def _publish_step() -> str:
    text = read_source(trial.REPO_ROOT / ".github" / "workflows" / "evidence-refresh.yml").text
    start = text.index("- name: Publish the fresh-estate trial pages to the generated branch")
    end = text.find("\n      - name:", start + 1)
    return text[start : end if end != -1 else len(text)]


def test_the_workflow_publishes_exactly_the_pages_the_trial_tool_writes():
    step = _publish_step()
    pages = trial.PAGES.relative_to(trial.REPO_ROOT).as_posix()
    index = trial.PAGE.relative_to(trial.REPO_ROOT).as_posix()
    publish = step[step.index("generated_branch.py publish") :]
    assert pages in publish and index in publish
    assert f"[ -d {pages} ]" in step and "exit 0" in step  # no trial yet: nothing to publish, not a failure
    assert "github.ref == 'refs/heads/main'" in step  # main only, never PR code
    assert "shepherd" not in step


@pytest.mark.parametrize("private", [False, True])
def test_a_fresh_estate_page_of_either_kind_carries_the_caveat_and_one_blocker_per_program(private):
    ledger = _synthetic_ledger(private=private)
    ((name, page),) = trial.trial_pages(ledger).items()
    assert all(c in page for c in trial.CAVEATS)
    assert "(rehearsal)" not in page  # a committed trial is not a rehearsal
    blockers = trial.trial_blockers(ledger["trials"][0])
    listed = [p for b in blockers for p in b["programs"]]
    assert sorted(listed) == ["B", "C", "D"] and len(listed) == len(set(listed))
    assert trial.stale_pages(ledger, trial.PAGES / "nonexistent-dir") == [name]


# ---- #4493: the wiki describes the REDEFINES selector detection that exists -----------------
def test_the_wiki_describes_the_redefines_selector_detection():
    wiki = read_source(trial.REPO_ROOT / "docs" / "wiki" / "05-20-equivalence-harness.md").text
    assert "is not decided" not in wiki
    assert "(selector SEL)" in wiki and "(selector not found)" in wiki


# ---- #4493 done-when 4: the protocol's page on a real (burned) estate's committed cases ------
def _burned_estate_ledger(names: list[str]) -> dict:
    """A trial over real CardDemo programs (one per committed `-generated` case): the first proves, the next
    differs on the generator, the next could not run (ticket), the rest are not attempted. No estate code is read."""

    def att(n, outcome, cause):
        return {"n": n, "outcome": outcome, "cause": cause, "fix_commit": None, "at": "2026-11-02", "model": "m"}

    steps = [("proven@1", [att(1, "proven", None)]), ("open", [att(1, "failed", "generator")]),
             ("open", [att(1, "no-port", "ticket")])]  # fmt: skip
    programs = {n: {"final": f, "attempts": a} for n, (f, a) in zip(names, steps, strict=False)}
    programs |= {n: {"final": "open", "attempts": []} for n in names[len(steps) :]}
    estate = {"id": "burned-rehearsal", "kind": "public", "status": "development", "repo": "https://example.com/r",
              "ref": "a" * 40, "trialled_by": "trial-001"}  # fmt: skip
    t = {"id": "trial-001", "estate": "burned-rehearsal", "started": "2026-11-02", "closed": None,
         "system": {"engine_version": "v", "model_version": "m", "backend": "command"},
         "eligible": list(names), "out_of_scope": {"ONLINE": "online (CICS)"}, "programs": programs}  # fmt: skip
    return {"estates": [estate], "trials": [t]}


@pytest.mark.parametrize(
    ("estate", "minimum"),
    [("carddemo", 6), ("cbsa", 6), ("genapp", 6), ("zecs", 6), ("asynccc", 6), ("mortgage", 3)],
)
def test_the_page_of_real_burned_cases_reports_each_program_once_and_the_unlock_counts_add_up(estate, minimum):
    import harness_report as hr

    # CardDemo / CBSA / GenApp commit `-generated` cases; zECS and the async credit-card estate commit plain ones;
    # DBB MortgageApplication mixes both (MLIST has a plain and a `-generated` case: one case per program, generated first)
    suffix = "-generated" if estate in ("carddemo", "cbsa", "genapp") else ""
    found = sorted(p.name for p in hr.CASES.glob(f"{estate}-*{suffix}")
                   if hr.scenario_count(hr.load_case(hr.CASES, p.name)) > 0)  # fmt: skip
    by_program: dict[str, str] = {}
    for c in found:
        key = c.removeprefix(f"{estate}-").removesuffix("-generated")
        if key not in by_program or c.endswith("-generated"):
            by_program[key] = c
    cases = [by_program[k] for k in sorted(by_program)]
    assert len(cases) >= minimum, f"the burned {estate} cases are committed"
    names = [k.upper() for k in sorted(by_program)]
    ledger = _burned_estate_ledger(names)
    t = ledger["trials"][0]
    facts = trial.case_facts(dict(zip(names, cases, strict=True)), None)
    assert set(facts) == set(names)
    tests = {n: hr.scenario_count(hr.load_case(hr.CASES, c)) for n, c in zip(names, cases, strict=True)}
    assert all(facts[n]["tests"] == tests[n] and tests[n] > 0 for n in names)
    page = trial.trial_page(ledger, t, facts=facts)
    rows = trial.trial_blockers(t, facts)
    listed = [p for b in rows for p in b["programs"]]
    assert sorted(listed) == sorted(names[1:]) and len(listed) == len(set(listed))  # the proven one under none
    for b in rows:  # the predicted unlock count is the sum of the held programs' tests
        assert b["tests_unlocked"] == sum(tests[p] for p in b["programs"])
    assert [b.get("tests_unlocked") for b in rows] == sorted((b["tests_unlocked"] for b in rows), reverse=True)
    assert all(c in page for c in trial.CAVEATS) and "(rehearsal)" not in page
    assert f"unlocks {len(rows[0]['programs'])} programs, {rows[0]['tests_unlocked']} tests" in page
    assert "## Input generation" in page and "No equivalence case yet" not in page
    # fixing the top blocker unlocks exactly the predicted tests
    top = rows[0]
    for p in top["programs"]:
        t["programs"][p] = {"final": "proven@2(generator)", "attempts": [
            {"n": 2, "outcome": "proven", "cause": None, "fix_commit": None, "at": "2026-11-02", "model": "m"}]}  # fmt: skip
    after = trial.trial_blockers(t, facts)
    assert top["cause"] not in {b["cause"] for b in after}
    held = sum(b["tests_unlocked"] for b in rows) - sum(b["tests_unlocked"] for b in after)
    assert held == top["tests_unlocked"]


def test_a_withdrawn_trial_reports_no_rate_instead_of_a_zero():
    """#8121: a registered trial whose proof phase never ran must not publish a 0% first-try rate.

    Closing counts every open program, so without a withdrawn state the 28 unattempted programs of
    trial-001 would have become `not-proven(<cause>)` -- a fabricated negative against a frozen engine
    that was never asked to try."""
    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    for key in t["eligible"]:  # the shape of a trial that was registered and never run
        t["programs"][key] = {"final": "open", "attempts": []}
    trial.close(t, {}, withdrawn="the proof phase never ran")
    assert t["closed"] and t["withdrawn"] == "the proof phase never ran"
    assert {p["final"] for p in t["programs"].values()} == {"withdrawn"}
    v = trial.summary(ledger)["v"]
    assert (v["counted"], v["first"], v["withdrawn"]) == (0, 0, 4), "withdrawn is unmeasured, not a failure"
    assert "not measured" in trial.headline(ledger) and "%" not in trial.headline(ledger)


def test_withdrawing_a_trial_still_declares_the_cause_of_an_attempted_program():
    """A program with real attempts stays measured: withdrawing the trial never erases its verdict."""
    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    t["programs"]["C"]["attempts"][-1]["cause"] = None  # an undiagnosed failure still needs its cause declared
    with pytest.raises(SystemExit):
        trial.close(t, {}, withdrawn="the proof phase never ran")
    trial.close(t, {"C": "harness"}, withdrawn="the proof phase never ran")
    assert t["programs"]["D"]["final"] == "withdrawn", "D was never attempted"
    assert t["programs"]["B"]["final"] == "not-proven(generator)", "B's own failed attempt names its cause"
    assert t["programs"]["C"]["final"] == "not-proven(harness)"
    v = trial.summary(ledger)["v"]
    assert (v["counted"], v["first"]) == (3, 1), "the denominator is A, B and C; D is withdrawn"


def test_withdrawn_needs_a_withdrawn_closed_trial_and_an_unattempted_program():
    ledger = _synthetic_ledger()
    t = ledger["trials"][0]
    t["programs"]["D"]["final"] = "withdrawn"  # no `withdrawn` reason, trial still open
    assert any("withdrawn needs a withdrawn, closed trial" in e for e in trial.validate(ledger))
    t["closed"], t["withdrawn"] = "2026-11-11", "the proof phase never ran"
    t["programs"]["B"]["final"] = "withdrawn"  # B has an attempt: it is measured, not withdrawable
    assert any("withdrawn is only for a program with no attempt" in e for e in trial.validate(ledger))


def _frozen(tmp_path):
    """A one-commit engine repo and a trial frozen on it."""
    engine = tmp_path / "engine"
    engine.mkdir()
    _git(engine, "init", "-q")
    (engine / "README").write_text("engine\n", encoding="utf-8")
    _git(engine, "add", "README")
    _git(engine, "commit", "-q", "-m", "freeze")
    sha = _git(engine, "rev-parse", "HEAD").strip()
    eligible, out = ["AAA"], {"BBB": "source missing"}
    t = {"system": {"engine_commit": sha, "harness_commit": sha, "porting_rules_hash": "r" * 64},
         "eligible": eligible, "out_of_scope": out, "declared": trial.declaration_hash(eligible, out)}  # fmt: skip
    return engine, t


def _failed(results):
    return {name for name, ok, _d in results if not ok}


def test_verify_passes_on_an_intact_frozen_system(tmp_path):
    engine, t = _frozen(tmp_path)
    good = {"matches_pin": True, "cobc": "3.2"}
    assert _failed(trial.verify_frozen(t, engine, good, rules="r" * 64)) == set()


def test_verify_fails_on_each_kind_of_drift(tmp_path):
    engine, t = _frozen(tmp_path)
    bad_oracle = {"matches_pin": False, "mismatches": ["cobc: the image has '3.1'"]}
    assert _failed(trial.verify_frozen(t, engine, bad_oracle, rules="r" * 64)) == {"oracle_matches_pin"}
    assert _failed(trial.verify_frozen(t, engine, None, rules="x" * 64)) == {"porting_rules_hash"}
    t["out_of_scope"] = {}
    assert _failed(trial.verify_frozen(t, engine, None, rules="r" * 64)) == {"declaration_hash"}
    t["system"]["engine_commit"] = "0" * 40
    assert {"engine_commit", "engine_is_ancestor_of_head"} <= _failed(trial.verify_frozen(t, engine, None, "r" * 64))


def test_verify_rebuild_check_compares_the_rebuild_with_the_local_oracle(tmp_path):
    engine, t = _frozen(tmp_path)
    local = {"matches_pin": True, "cobc": "3.1", "gnucobol3": "v1"}
    same = {"matches_pin": True, "cobc": "3.1", "gnucobol3": "v1"}
    assert _failed(trial.verify_frozen(t, engine, local, "r" * 64, rebuilt=same)) == set()
    moved = {**same, "gnucobol3": "v2"}
    assert _failed(trial.verify_frozen(t, engine, local, "r" * 64, rebuilt=moved)) == {"oracle_rebuild_reproduces"}
    off_pin = {**same, "matches_pin": False, "mismatches": ["base: x"]}
    assert _failed(trial.verify_frozen(t, engine, local, "r" * 64, rebuilt=off_pin)) == {"oracle_rebuild_reproduces"}
    assert "oracle_rebuild_reproduces" not in {n for n, _o, _d in trial.verify_frozen(t, engine, local, "r" * 64)}


def test_oracle_rebuild_removes_its_scratch_tag_on_success_and_failure(monkeypatch):
    import equivalence_common as common
    import equivalence_oracle as eo

    calls = []
    fail = {"on": False}

    def fake_build(*args, **_kw):
        calls.append(("build", args[-1]))
        if fail["on"]:
            raise RuntimeError("docker build failed: boom")

    monkeypatch.setattr(common, "docker_build", fake_build)
    monkeypatch.setattr(eo.subprocess, "run", lambda argv, **_kw: calls.append((argv[1], argv[-1])))
    monkeypatch.setattr(eo, "fingerprint", lambda image, refresh=False: {"image": image, "matches_pin": True})
    assert eo.rebuild("scratch:t")["image"] == "scratch:t"
    assert [c[0] for c in calls] == ["build", "rmi"]
    calls.clear()
    fail["on"] = True
    with pytest.raises(RuntimeError, match="docker build"):
        eo.rebuild("scratch:t")
    assert [c[0] for c in calls] == ["build", "rmi"]
    assert calls[1][1] == "scratch:t"


def test_verify_fails_when_the_ticket_source_changed_since_the_freeze(tmp_path):
    engine, t = _frozen(tmp_path)
    src = engine / trial.TICKET_SOURCE
    src.parent.mkdir(parents=True)
    src.write_text("RULES = 1\n", encoding="utf-8")
    _git(engine, "add", "-A")
    _git(engine, "commit", "-q", "-m", "rules moved")
    assert _failed(trial.verify_frozen(t, engine, None, rules="r" * 64)) == {"ticket_source_unchanged_since_freeze"}


def test_verify_command_is_read_only_and_reports_failure(tmp_path, capsys):
    engine, t = _frozen(tmp_path)
    ledger = _ledger(tmp_path / "trials.json")
    data = json.loads(ledger.read_text(encoding="utf-8"))
    data["trials"] = [{"id": "t-1", **t}]
    ledger.write_text(json.dumps(data), encoding="utf-8")
    before = ledger.read_bytes()
    rc = trial.main(["--ledger", str(ledger), "--repo", str(engine), "verify", "t-1", "--no-oracle"])
    assert rc == 1  # the synthetic rules hash is not the real one
    assert "FAIL porting_rules_hash" in capsys.readouterr().out
    assert ledger.read_bytes() == before
    assert trial.main(["--ledger", str(ledger), "--repo", str(engine), "verify", "nope", "--no-oracle"]) == 1


def _regen(tmp_path):
    _engine, t = _frozen(tmp_path)
    preview = {"eligible": list(t["eligible"]), "out_of_scope": dict(t["out_of_scope"])}
    return t, preview


def test_regenerated_tickets_pass_when_everything_matches(tmp_path):
    t, preview = _regen(tmp_path)
    assert _failed(trial.check_regenerated(t, preview, "r" * 64, {"AAA"}, "ref1", "ref1")) == set()


def test_regenerated_tickets_fail_on_each_kind_of_drift(tmp_path):
    t, preview = _regen(tmp_path)
    check = trial.check_regenerated
    assert _failed(check(t, preview, "x" * 64, {"AAA"}, "ref1", "ref1")) == {"frozen_rules_hash"}
    assert _failed(check(t, preview, "r" * 64, set(), "ref1", "ref1")) == {"every_eligible_program_has_a_ticket"}
    assert (
        _failed(check(t, preview, "r" * 64, {"AAA", "BBB"}, "ref1", "ref1")) == set()
    )  # an out-of-scope ticket is fine
    assert _failed(check(t, preview, "r" * 64, {"AAA"}, "ref2", "ref1")) == {"estate_at_pinned_ref"}
    assert _failed(check(t, preview, "r" * 64, {"AAA"}, None, None)) == {"estate_at_pinned_ref"}
    moved = {"eligible": ["AAA", "CCC"], "out_of_scope": {}}
    assert _failed(check(t, moved, "r" * 64, {"AAA"}, "ref1", "ref1")) == {"declaration_reproduces"}


def test_frozen_runs_use_the_frozen_tree_alone_on_the_python_path(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/some/main/checkout")
    assert trial._frozen_env(tmp_path)["PYTHONPATH"] == str(tmp_path)


def test_tickets_command_leaves_the_ledger_alone_and_writes_a_manifest(tmp_path, monkeypatch):
    engine, t = _frozen(tmp_path)
    ledger = _ledger(tmp_path / "trials.json")
    data = json.loads(ledger.read_text(encoding="utf-8"))
    data["trials"] = [{"id": "t-1", "estate": "e", **t}]
    data["estates"] = [{"id": "e", "kind": "public", "status": "development", "repo": "u", "ref": "ref1"}]
    ledger.write_text(json.dumps(data), encoding="utf-8")
    before = ledger.read_bytes()
    work = tmp_path / "work"
    (work / "frozen-engine").mkdir(parents=True)
    monkeypatch.setattr(trial, "git", lambda _repo, *a: "" if "status" in a else t["system"]["engine_commit"])
    monkeypatch.setattr(trial, "_estate_git", lambda *_a: "ref1")
    make_ticket = {"on": True}

    def fake(_tree, *argv):
        if "--json" in argv:
            if make_ticket["on"]:  # what the frozen engine's preview writes under --work
                jobs.mkdir(parents=True)
                (jobs / "AAA_port_ticket.json").write_text("{}", encoding="utf-8")
            Path(argv[argv.index("--json") + 1]).write_text(
                json.dumps({"eligible": ["AAA"], "out_of_scope": {"BBB": "source missing"}}), encoding="utf-8"
            )
        return "r" * 64

    monkeypatch.setattr(trial, "_in_frozen", fake)
    jobs = work / "java_h2" / "ai_agent_jobs"
    argv = ["--ledger", str(ledger), "--repo", str(engine), "tickets", "t-1", "--estate-path", str(tmp_path),
            "--work", str(work)]  # fmt: skip
    assert trial.main(argv) == 0
    assert json.loads((work / "tickets_manifest.json").read_text(encoding="utf-8"))["tickets"].keys() == {"AAA"}
    assert ledger.read_bytes() == before
    with pytest.raises(SystemExit, match="must be empty"):  # a second run over the first run's output
        trial.main(argv)
    make_ticket["on"] = False  # no ticket generated, in a fresh --work that only holds the tree
    work2 = tmp_path / "work2"
    (work2 / "frozen-engine").mkdir(parents=True)
    argv[-1] = str(work2)
    assert trial.main(argv) == 1


def test_one_forecast_per_trial_over_the_declared_set_8321(started, tmp_path):
    """#8321: start refuses without a forecast; check fails none, two, or one over another basis."""
    base = ["--ledger", str(_ledger(tmp_path / "t.json")), "--repo", str(started["engine"])]
    start = [
        "start",
        "tiny-estate",
        "--estate-path",
        str(started["estate"]),
        "--work",
        str(tmp_path / "w"),
        "--model",
        "m",
        "--backend",
        "command",
        "--repo-url",
        "https://example.com/tiny",
        "--ref",
        "abc123",
    ]
    with pytest.raises(SystemExit, match="missing"):
        trial.main([*base, *start, *FORECAST[:6]])  # a figure is missing
    with pytest.raises(SystemExit, match="twice"):
        trial.main([*base, *start, *FORECAST, *FORECAST[:2]])
    t = trial.load(started["ledger"])["trials"][0]
    assert t["forecast"]["over"] == len(t["eligible"]) and t["forecast"]["declared"] == t["declared"]
    ledger = {**trial.load(started["ledger"])}

    def errors(**edit):
        copy = json.loads(json.dumps(ledger))
        copy["trials"][0].update(edit)
        return trial.validate(copy)

    assert errors() == []
    assert any("no forecast" in e for e in errors(forecast=None))
    assert any("one forecast" in e for e in errors(forecasts=[1, 2]))
    over = {**t["forecast"], "over": 58}
    assert any("not over the declared" in e for e in errors(forecast=over))
    wide = {**t["forecast"], "figures": {**t["forecast"]["figures"], "whole_closeout": [0, 9]}}
    assert any("whole_closeout" in e for e in errors(forecast=wide))
    legacy = errors(forecast=None, started="2026-11-09")
    assert legacy == []


def test_the_forecast_range_sits_beside_the_measured_figure_8321(started):
    """#8321 slice 3: the report page and the trials page show each registered range beside its measured figure."""
    ledger = trial.load(started["ledger"])
    t = ledger["trials"][0]
    rows = {name: (rng, measured) for name, rng, measured in trial.forecast_rows(t)}
    assert list(rows) == list(trial.FORECAST_FIGURES)  # every figure, in registered order
    lo, hi = t["forecast"]["figures"]["first_try_proof"]
    assert rows["first_try_proof"][0] == f"{lo}-{hi} of {t['forecast']['over']}"
    assert rows["whole_closeout"][1] == "not measured here"  # never borrowed from another source
    page = trial.trial_page(ledger, t)
    assert "## Forecast (registered at start) beside measured" in page
    assert f"| first_try_proof | {rows['first_try_proof'][0]} | {rows['first_try_proof'][1]} |" in page
    assert f"| {t['id']} | first_try_proof | {rows['first_try_proof'][0]} |" in trial.render(ledger)
    assert "beside measured" not in trial.trial_page(ledger, t, rehearsal=True)
    legacy = {**t, "forecast": None}
    assert trial.forecast_rows(legacy) == []  # a pre-rule trial shows no forecast block
    assert "beside measured" not in trial.trial_page(ledger, legacy)


# ---- #10651: the comparison legs, registered before the draw ----------------------------------------------
def _legged_trial() -> dict:
    legs = trial.build_legs(["det", "scaffold", "bare"], "claude-sonnet-5-5", "claude-sonnet-5-5-20261201", 64000)
    declared = trial.declaration_hash(["A", "B"], {})
    return {"id": "trial-009", "declared": declared, "eligible": ["A", "B"], "system": {"legs": legs},
            "legs_hash": trial.legs_hash(declared, legs),
            "forecast": {"over": 2, "declared": declared, "legs": {"det": [0, 2], "scaffold": [0, 1], "bare": [0, 1]}}}  # fmt: skip


def test_legs_are_registered_with_their_exact_settings():
    legs = _legged_trial()["system"]["legs"]
    assert legs["det"] == {"translator": "det", "prompt": None, "model": None, "model_version": None,
                           "max_tokens": None, "samples": 1, "streams": False}  # fmt: skip
    assert (legs["scaffold"]["prompt"], legs["bare"]["prompt"]) == ("scaffold", "bare")
    for name in ("scaffold", "bare"):
        assert legs[name]["samples"] == 3 and legs[name]["streams"] is True and legs[name]["max_tokens"] == 64000
        assert legs[name]["model_version"] == "claude-sonnet-5-5-20261201"
    assert trial._validate_trial({"estates": []}, _legged_trial())  # estate/system problems exist...
    assert trial.validate_legs(_legged_trial()) == []  # ...but the legs themselves are valid
    assert trial.validate_legs({"system": {}}) == []  # a trial without legs is the old shape


def test_a_model_leg_needs_the_exact_version_and_unknown_or_repeated_legs_are_refused():
    with pytest.raises(SystemExit, match="exact version"):
        trial.build_legs(["bare"], "claude-sonnet-5-5", None, 64000)
    with pytest.raises(SystemExit, match="at most once"):
        trial.build_legs(["det", "det"], None, None, 64000)
    with pytest.raises(SystemExit, match="at most once"):
        trial.build_legs(["scaffolding"], "m", "v", 64000)
    assert list(trial.build_legs(["det"], None, None, 64000)) == ["det"]  # det needs no model


def test_a_leg_changed_after_the_draw_fails_the_check():
    for edit in (lambda legs: legs["bare"].update(prompt="scaffold"), lambda legs: legs["bare"].update(samples=5),
                 lambda legs: legs["scaffold"].update(model_version="other"),
                 lambda legs: legs["scaffold"].update(max_tokens=70000)):  # fmt: skip
        t = _legged_trial()
        edit(t["system"]["legs"])
        assert any("legs changed after the draw" in e or "prompt" in e for e in trial.validate_legs(t)), t
    t = _legged_trial()
    del t["system"]["legs"]["bare"]
    assert any("legs changed after the draw" in e for e in trial.validate_legs(t))
    t = _legged_trial()
    t["system"]["legs"]["bare"]["max_tokens"] = 32000  # below the registered floor, hash recomputed
    t["legs_hash"] = trial.legs_hash(t["declared"], t["system"]["legs"])
    assert any("max_tokens at least 64000 with streaming" in e for e in trial.validate_legs(t))
    t = _legged_trial()
    t["system"]["legs"]["scaffold"]["streams"] = False
    t["legs_hash"] = trial.legs_hash(t["declared"], t["system"]["legs"])
    assert any("with streaming" in e for e in trial.validate_legs(t))


def test_one_forecast_per_registered_leg():
    t = _legged_trial()
    del t["forecast"]["legs"]["bare"]
    assert any("one first_try_proof forecast per registered leg" in e for e in trial.validate_legs(t))
    t = _legged_trial()
    t["forecast"]["legs"]["det"] = [0, 3]  # above the 2 eligible programs
    assert any("leg forecast det" in e for e in trial.validate_legs(t))
    legs = _legged_trial()["system"]["legs"]
    assert trial.parse_leg_forecast(["det=0-2", "scaffold=0-1", "bare=1-1"], legs)["bare"] == [1, 1]
    for bad in (["det=0-2"], ["det=0-2", "det=0-2", "scaffold=0-1", "bare=0-1"], ["det=0-2", "x=0-1", "scaffold=0-1"]):
        with pytest.raises(SystemExit, match="--leg-forecast|one --leg-forecast"):
            trial.parse_leg_forecast(bad, legs)


def test_run_refuses_a_leg_or_sample_the_trial_did_not_register():
    t = _legged_trial()
    assert trial.registered_leg(t, "bare", 3)["prompt"] == "bare"
    with pytest.raises(SystemExit, match="not sample 4"):
        trial.registered_leg(t, "bare", 4)
    with pytest.raises(SystemExit, match="not sample 2"):
        trial.registered_leg(t, "det", 2)  # det is one deterministic sample
    del t["system"]["legs"]["bare"]
    with pytest.raises(SystemExit, match="registered legs .* not 'bare'"):
        trial.registered_leg(t, "bare", 1)
    with pytest.raises(SystemExit, match="registered no legs"):
        trial.registered_leg({"id": "trial-001", "system": {}}, "det", 1)


def test_start_with_legs_refuses_before_any_scan_without_a_leg_forecast_or_a_model_version(tmp_path):
    ledger = _ledger(tmp_path / "trials.json")
    common = ["--ledger", str(ledger), "start", "legs-estate", "--estate-path", str(tmp_path), "--work", str(tmp_path / "w"),
              "--repo-url", "https://example.com/x", "--ref", "abc", *FORECAST]  # fmt: skip
    before = ledger.read_bytes()
    with pytest.raises(SystemExit, match="one --leg-forecast per registered leg"):
        trial.main([*common, "--leg", "det"])
    with pytest.raises(SystemExit, match="exact version"):
        trial.main([*common, "--leg", "bare", "--leg-forecast", "bare=0-1"])
    with pytest.raises(SystemExit, match="--leg .* or --model and --backend"):
        trial.main(common)
    assert ledger.read_bytes() == before


def test_the_trial_page_lists_the_registered_legs():
    t = _legged_trial()
    t["forecast"]["figures"] = {f: [0, 2] for f in trial.FORECAST_FIGURES}
    t.update(estate="e", programs={k: {"attempts": [], "final": "open"} for k in "AB"}, out_of_scope={})
    t["system"].update(engine_version="v0", engine_commit="c", model="m", model_version="mv", backend="anthropic")
    page = trial.trial_page({"estates": [{"id": "e", "kind": "public", "status": "development"}]}, t)
    assert "## Registered comparison legs" in page
    assert "| bare | model | bare | claude-sonnet-5-5-20261201 | 64000 | 3 | yes | 0-1 of 2 |" in page
    assert "| det | det | - | - | - | 1 | no | 0-2 of 2 |" in page


def _leg_run(states):
    progs = {k: {"state": s, "oracle": "ok"} for k, s in states.items()}
    counts = {s: sum(1 for v in states.values() if v == s) for s in trial._LEG_STATES}
    return {"programs": progs, "counts": counts, "eligible": len(progs)}


def test_a_leg_sample_is_booked_beside_the_attempts_and_never_rewritten():  # #10651
    t = _legged_trial()
    t["programs"] = {k: {"attempts": [], "final": "open"} for k in "AB"}
    assert trial.book_leg_run(t, "bare", 2, _leg_run({"A": "proven", "B": "not-judged"}), "2026-12-10") is True
    assert t["leg_results"]["bare"]["2"]["counts"]["not-judged"] == 1
    assert t["programs"]["A"]["attempts"] == []  # the det port's attempts are untouched
    assert trial.book_leg_run(t, "bare", 2, _leg_run({"A": "proven", "B": "not-judged"}), "2026-12-11") is False
    with pytest.raises(SystemExit, match="never rewritten"):
        trial.book_leg_run(t, "bare", 2, _leg_run({"A": "proven", "B": "proven"}), "2026-12-10")
    assert trial._validate_leg_results(t) == []


def test_booking_refuses_an_unregistered_leg_sample_or_program_set():
    t = _legged_trial()
    t["programs"] = {k: {"attempts": [], "final": "open"} for k in "AB"}
    run = _leg_run({"A": "proven", "B": "proven"})
    with pytest.raises(SystemExit, match="not sample 4"):
        trial.book_leg_run(t, "bare", 4, run, "d")
    with pytest.raises(SystemExit, match="disagree"):
        trial.book_leg_run(t, "bare", 1, _leg_run({"A": "proven"}), "d")
    t["leg_results"] = {"bare": {"9": {"programs": {}}}, "nope": {}}
    assert len(trial._validate_leg_results(t)) == 2


def test_the_page_shows_each_leg_sample_and_the_spread_with_not_judged_apart():
    t = _legged_trial()
    t["programs"] = {k: {"attempts": [], "final": "open"} for k in "AB"}
    trial.book_leg_run(t, "bare", 1, _leg_run({"A": "proven", "B": "not-judged"}), "d")
    trial.book_leg_run(t, "bare", 2, _leg_run({"A": "not-proven", "B": "no-port"}), "d")
    page = "\n".join(trial.leg_results_rows(t))
    assert "| bare | 1 | 1 of 2 | 0 | 1 | 0 | 0 |" in page
    assert "| bare | 2 | 0 of 2 | 1 | 0 | 1 | 0 |" in page
    assert "| **bare** | spread over 2 of 3 | 0-1 of 2 |" in page


def test_the_svg_shows_each_leg_sample_with_not_judged_and_no_port_apart():  # #10651
    t = _legged_trial()
    t["programs"] = {k: {"attempts": [], "final": "open"} for k in "AB"}
    t.update(estate="e", out_of_scope={})
    t["system"].update(engine_version="v0", engine_commit="c", model="m", model_version="mv", backend="anthropic")
    ledger = {"estates": [{"id": "e", "kind": "public", "status": "development"}], "trials": [t]}
    assert "Comparison legs" not in trial.render_svg(ledger)  # nothing booked: the chart is unchanged
    trial.book_leg_run(t, "bare", 1, _leg_run({"A": "proven", "B": "not-judged"}), "d")
    trial.book_leg_run(t, "bare", 2, _leg_run({"A": "not-proven", "B": "no-port"}), "d")
    svg = trial.render_svg(ledger)
    assert "Comparison legs" in svg and "bare sample 2" in svg
    assert "bare: spread 0-1 of 2 over 2 of 3 samples" in svg
    assert "1 not-judged" in svg and "1 no-port" in svg and "1 not-proven" in svg
