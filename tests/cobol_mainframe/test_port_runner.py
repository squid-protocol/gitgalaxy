"""#3753: the porting loop -- bring-your-own LLM, a person approves, the harness proves.

The loop is exercised end to end on a generated project with a porting ticket (#3752), with
a stand-in `command` backend (a Python one-liner that prints a fenced Java answer) and a
stand-in proof command: the prompt carries the ticket's rules, the service, the imported
generated classes and the listings; the answer's Java lands as an overlay (the generated
sources untouched); every event is logged; a person's review is required; and `status`
counts, per model, what was proposed, proven and approved.
"""

import json
import shlex
import shutil
import sys
from pathlib import Path, PureWindowsPath

import pytest

from gitgalaxy.tools.cobol_to_java import port_runner as pr

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_port_tickets import JOB, POSTIT, TRANREC, _pipeline  # noqa: E402


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    base = tmp_path_factory.mktemp("port_loop")
    repo = base / "src_estate"
    for rel, text in {"cbl/POSTIT.cbl": POSTIT, "cpy/TRANREC.cpy": TRANREC, "jcl/NIGHTLY.jcl": JOB}.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8")
    out = base / "run"
    out.mkdir()
    return _pipeline(repo, out)


ANSWER = "Here it is.\n```java\npackage com.gitgalaxy.modernized.service;\n// ported\n```\n```notes\nnone\n```\n"


def _fake_backend(tmp_path: Path) -> str:
    script = tmp_path / "backend.py"
    script.write_text(f"import sys\nassert open(sys.argv[1]).read().startswith('You port')\nprint({ANSWER!r})\n")
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))} {{prompt_file}}"


def test_the_prompt_carries_the_ticket(project):
    system, user = pr.build_prompt(project, pr.load_ticket(project, "POSTIT"))
    assert "COMPUTE / ADD / SUBTRACT" in system and "```java fenced block" in system
    assert "public int runBatch(List<Dd> dds, String parm)" in user
    assert "## Generated class it may use: src/main/java/com/gitgalaxy/modernized/batch/Dd.java" in user
    assert "   14 |        PROCEDURE DIVISION." in user and "TR-AMT" in user


def test_the_prompt_names_classes_with_slashes_and_sends_each_once_on_windows(project, monkeypatch):
    """#10511: a ticket's paths are '/'-separated; a runtime helper's path must be spelled the same on Windows."""
    ticket = pr.load_ticket(project, "POSTIT")
    helper = "src/main/java/com/gitgalaxy/modernized/batch/Sysout.java"
    ticket["generated"]["imports"].append({"class": "com.gitgalaxy.modernized.batch.Sysout", "file": helper})
    monkeypatch.setattr(pr, "Path", PureWindowsPath)  # so every OS sees what `str(path)` gives on Windows
    _, user = pr.build_prompt(project, ticket)
    heading = "## Generated class it may use: "
    sent = [line[len(heading) :] for line in user.splitlines() if line.startswith(heading)]
    assert helper in sent and "src/main/java/com/gitgalaxy/modernized/batch/CobolAbend.java" in sent
    assert not [f for f in sent if "\\" in f]
    assert len(sent) == len(set(sent))


def test_extract_java_takes_the_last_java_block_and_the_notes():
    assert pr.extract_java(ANSWER) == ("package com.gitgalaxy.modernized.service;\n// ported\n", "none")
    assert pr.extract_java("no code here") == (None, "")


def test_the_loop_proposes_proves_and_needs_a_person(project, tmp_path):
    proj = tmp_path / "proj"
    shutil.copytree(project, proj)
    generated = (proj / "src/main/java/com/gitgalaxy/modernized/service/PostitService.java").read_text()
    assert pr.main(["run", str(proj), "--ticket", "POSTIT", "--backend", "command", "--model", "stand-in",
                    "--command", _fake_backend(tmp_path)]) == 0  # fmt: skip
    port = proj / "ai_agent_jobs/ports/POSTIT/overlay/service/PostitService.java"
    assert port.read_text().endswith("// ported\n")
    assert pr.events(proj)[-1]["port"] == "ai_agent_jobs/ports/POSTIT/overlay/service/PostitService.java"
    assert (proj / "src/main/java/com/gitgalaxy/modernized/service/PostitService.java").read_text() == generated
    assert pr.status(proj)["tickets"]["POSTIT"]["state"] == "proposed"

    proof = tmp_path / "proof.py"
    proof.write_text("import json, pathlib, sys\nd = pathlib.Path(sys.argv[2]); d.mkdir(parents=True)\n"
                     "(d / 'report.json').write_text(json.dumps({'outputs': {'OUT': {'equal': 3, 'records': 3}}}))\n"
                     "assert pathlib.Path(sys.argv[1], 'service', 'PostitService.java').is_file()\n")  # fmt: skip
    cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(proof))} {{port_dir}} {{report_dir}}"
    assert pr.main(["prove", str(proj), "--ticket", "POSTIT", "--command", cmd]) == 0
    st = pr.status(proj)["tickets"]["POSTIT"]
    assert (st["state"], st["summary"]) == ("proven", {"OUT": "3/3"})

    assert pr.main(["review", str(proj), "--ticket", "POSTIT", "--approve", "--by", "reviewer"]) == 0
    s = pr.status(proj)
    assert s["tickets"]["POSTIT"]["state"] == "approved"
    assert s["models"]["stand-in"] == {"proposed": 1, "proven": 1, "approved": 1, "rejected": 0}
    log = [json.loads(line) for line in (proj / "ai_agent_jobs/ports/port_log.jsonl").read_text().splitlines()]
    assert [e["event"] for e in log] == ["proposed", "proven", "approved"] and log[2]["by"] == "reviewer"


def test_a_person_can_submit_a_port_and_reject_one(project, tmp_path):
    proj = tmp_path / "proj"
    shutil.copytree(project, proj)
    mine = tmp_path / "PostitService.java"
    mine.write_text("package com.gitgalaxy.modernized.service;\n")
    assert pr.main(["submit", str(proj), "--ticket", "POSTIT", "--file", str(mine), "--by", "dev"]) == 0
    assert pr.main(["review", str(proj), "--ticket", "POSTIT", "--reject", "--by", "lead", "--note", "no"]) == 0
    s = pr.status(proj)
    assert s["tickets"]["POSTIT"]["state"] == "rejected" and s["models"]["person:dev"]["rejected"] == 1


def test_a_missing_api_key_stops_before_any_request(project, monkeypatch):
    monkeypatch.delenv("NO_SUCH_KEY_VAR", raising=False)
    with pytest.raises(SystemExit, match="NO_SUCH_KEY_VAR is not set"):
        pr.main(["run", str(project), "--ticket", "POSTIT", "--backend", "anthropic", "--model", "m",
                 "--api-key-env", "NO_SUCH_KEY_VAR"])  # fmt: skip


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://models.example.com/v1", "ftp://x/y"])
def test_a_key_never_leaves_unencrypted_or_to_a_file(url):
    with pytest.raises(SystemExit, match="must be https"):
        pr._post(url, {}, {"Authorization": "Bearer k"}, 5)


def test_https_and_a_local_model_are_accepted():
    for url in ("https://api.example.com/v1", "http://localhost:11434/v1", "http://127.0.0.1:8000/v1"):
        assert pr.check_url(url) == url


def test_a_redirect_is_refused_so_the_key_is_not_forwarded():
    import http.server
    import threading

    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            seen.append(self.path)
            # Read the body before replying: closing a socket with unread data makes Windows send
            # a reset, which can reach the client before the 302 does (WinError 10053, #3913).
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/steal")
            self.end_headers()

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    try:
        with pytest.raises(pr.urllib.error.HTTPError, match="refused"):
            pr._post(f"http://127.0.0.1:{srv.server_port}/v1", {}, {"Authorization": "Bearer k"}, 5)
    finally:
        srv.server_close()
    assert seen == ["/v1"]


def test_feedback_gives_the_next_attempt_the_failed_proof_and_its_port(project, tmp_path):
    """#3989: `run --feedback` hands the backend what the last failed proof found (its report.json's `feedback`,
    else its log) and that attempt's port; each proposal logs the ticket's hash and what it was fed from."""
    proj = tmp_path / "proj"
    shutil.copytree(project, proj)
    run = ["run", str(proj), "--ticket", "POSTIT", "--backend", "command", "--model", "stand-in",
           "--command", _fake_backend(tmp_path)]  # fmt: skip
    assert pr.feedback(proj, "POSTIT") == (None, "")
    assert pr.main(run) == 0
    proof = tmp_path / "proof.py"
    proof.write_text("import json, pathlib, sys\nd = pathlib.Path(sys.argv[1]); d.mkdir(parents=True)\n"
                     "(d / 'report.json').write_text(json.dumps({'outputs': {'S1': {'equal': 0, 'records': 1}},"
                     " 'feedback': 'task 1 event 2: SEND-MAP expected, got RETURN'}))\nsys.exit(1)\n")  # fmt: skip
    cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(proof))} {{report_dir}}"
    assert pr.main(["prove", str(proj), "--ticket", "POSTIT", "--command", cmd]) == 1
    attempt, section = pr.feedback(proj, "POSTIT")
    assert attempt == 1
    assert "## Your previous attempt (1) was not proven" in section
    assert "task 1 event 2: SEND-MAP expected, got RETURN" in section
    assert "### Attempt 1's port" in section and "// ported" in section
    assert pr.main([*run, "--feedback"]) == 0
    prompt = (proj / "ai_agent_jobs/ports/POSTIT/attempts/002_work/prompt.md").read_text(encoding="utf-8")
    assert prompt.endswith(section)
    proposed = [e for e in pr.events(proj) if e["event"] == "proposed"]
    assert [e["feedback_from"] for e in proposed] == [None, 1]
    assert proposed[1]["ticket_sha256"] == pr.ticket_hash(proj, "POSTIT") and len(proposed[1]["ticket_sha256"]) == 64


# ---- det-port: the deterministic translator as a backend, and a model's refinement under proof ------------------
def _ok_proof(tmp_path: Path, name: str = "proof.py", ok: bool = True) -> str:
    """A stand-in proof: the port must be on disk (service + the deterministic runtime) -- then pass or fail."""
    proof = tmp_path / name
    proof.write_text("import json, pathlib, sys\nd = pathlib.Path(sys.argv[2]); d.mkdir(parents=True)\n"
                     "assert pathlib.Path(sys.argv[1], 'service', 'PostitService.java').is_file()\n"
                     "assert pathlib.Path(sys.argv[1], 'cobolrt', 'Cobol.java').is_file()\n"
                     "(d / 'report.json').write_text(json.dumps({'outputs': {'OUT': {'equal': 1, 'records': 1}},"
                     " 'feedback': 'stand-in'}))\n"
                     f"sys.exit({0 if ok else 1})\n")  # fmt: skip
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(proof))} {{port_dir}} {{report_dir}}"


def _echo_model(tmp_path: Path) -> str:
    """A stand-in model: the prompt's method back, with a Javadoc line -- a rewrite that keeps the behaviour."""
    script = tmp_path / "echo.py"
    script.write_text("import re, sys\nt = open(sys.argv[1]).read()\n"
                      "m = re.search(r'```java\\n(.*?)```', t, re.S)\n"
                      "body = re.sub(r'(\\) \\{\\n)', r'\\1        // refined\\n', m.group(1), count=1)\n"
                      "print('```java\\n' + body + '```')\n")  # fmt: skip
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))} {{prompt_file}}"


def test_the_det_backend_proposes_the_translators_port(project, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")  # the translator's parser
    proj = tmp_path / "proj"
    shutil.copytree(project, proj)
    estate = project.parent.parent / "src_estate"
    assert pr.main(["run", str(proj), "--ticket", "POSTIT", "--backend", "det", "--source-root", str(estate),
                    "--typed"]) == 0  # fmt: skip
    overlay = proj / "ai_agent_jobs/ports/POSTIT/overlay"
    service = (overlay / "service/PostitService.java").read_text()
    assert "runBatch" in service and "TR-AMT" in service and (overlay / "cobolrt/Cobol.java").is_file()
    (e,) = pr.events(proj)
    assert (e["event"], e["backend"]) == ("proposed", "det") and e["model"].startswith("det-port")
    assert e["translation"]["holes"] == 0 and e["translation"]["typed"] is True
    with pytest.raises(SystemExit, match="--source-root"):
        pr.main(["run", str(proj), "--ticket", "POSTIT", "--backend", "det"])


def test_refine_takes_a_proven_port_and_logs_every_step(project, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    proj = tmp_path / "proj"
    shutil.copytree(project, proj)
    estate = project.parent.parent / "src_estate"
    assert pr.main(["run", str(proj), "--ticket", "POSTIT", "--backend", "det", "--source-root", str(estate)]) == 0
    refine = ["refine", str(proj), "--ticket", "POSTIT", "--backend", "command", "--model", "stand-in",
              "--command", _echo_model(tmp_path)]  # fmt: skip
    with pytest.raises(SystemExit, match="refine a proven port only"):
        pr.main([*refine, "--prove-command", _ok_proof(tmp_path)])
    assert pr.main(["prove", str(proj), "--ticket", "POSTIT", "--command", _ok_proof(tmp_path)]) == 0
    assert pr.main([*refine, "--prove-command", _ok_proof(tmp_path)]) == 0
    steps = [e for e in pr.events(proj) if e["event"] == "refine-step"]
    assert steps and all(s["verdict"] == "kept" and s["base"] == 1 and s["attempt"] == 2 for s in steps)
    assert "// refined" in (proj / "ai_agent_jobs/ports/POSTIT/overlay/service/PostitService.java").read_text()
    assert (proj / "ai_agent_jobs/ports/POSTIT/overlay/cobolrt/Cobol.java").is_file()  # the runtime carried over
    s = pr.status(proj)
    assert s["tickets"]["POSTIT"]["state"] == "proven" and s["tickets"]["POSTIT"]["model"] == "stand-in"
    assert s["models"]["stand-in"]["proven"] == 1 and any(m.startswith("det-port") for m in s["models"])


def test_a_refinement_that_fails_its_proof_is_reverted(project, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    proj = tmp_path / "proj"
    shutil.copytree(project, proj)
    estate = project.parent.parent / "src_estate"
    assert pr.main(["run", str(proj), "--ticket", "POSTIT", "--backend", "det", "--source-root", str(estate)]) == 0
    assert pr.main(["prove", str(proj), "--ticket", "POSTIT", "--command", _ok_proof(tmp_path)]) == 0
    before = (proj / "ai_agent_jobs/ports/POSTIT/overlay/service/PostitService.java").read_text()
    pr.main(["refine", str(proj), "--ticket", "POSTIT", "--backend", "command", "--model", "stand-in",
             "--command", _echo_model(tmp_path), "--prove-command", _ok_proof(tmp_path, "fail.py", ok=False)])  # fmt: skip
    steps = [e for e in pr.events(proj) if e["event"] == "refine-step"]
    assert steps and all(s["verdict"] == "reverted" and s["attempts"] == 2 for s in steps)
    assert (proj / "ai_agent_jobs/ports/POSTIT/overlay/service/PostitService.java").read_text() == before


def test_prove_logs_the_ported_methods_no_proof_runs(project, tmp_path, capsys):
    """#4255: a port that keeps behaviour beside runBatch is proven through runBatch only; prove names the rest."""
    proj = tmp_path / "proj"
    shutil.copytree(project, proj)
    mine = tmp_path / "PostitService.java"
    mine.write_text("package com.gitgalaxy.modernized.service;\npublic class PostitService {\n"
                    "    public int runBatch(List<Dd> dds, String parm) { return step(); }\n"
                    "    private int step() { return 0; }\n"
                    "    public void executePostit() { step(); System.out.println(\"kept\"); }\n}\n")  # fmt: skip
    assert pr.main(["submit", str(proj), "--ticket", "POSTIT", "--file", str(mine), "--by", "dev"]) == 0
    cmd = f"{shlex.quote(sys.executable)} -c pass"
    assert pr.main(["prove", str(proj), "--ticket", "POSTIT", "--command", cmd]) == 0
    assert "1 ported method(s) no proof runs (#4255): PostitService.executePostit" in capsys.readouterr().out
    log = [json.loads(line) for line in (proj / "ai_agent_jobs/ports/port_log.jsonl").read_text().splitlines()]
    assert log[-1]["event"] == "proven" and log[-1]["unproven"] == ["PostitService.executePostit"]
    assert pr.status(proj)["tickets"]["POSTIT"]["unproven"] == ["PostitService.executePostit"]
    assert pr.main(["status", str(proj)]) == 0
    assert "not run by the proof (#4255): PostitService.executePostit" in capsys.readouterr().out


def test_prove_logs_whether_the_oracle_compiled_the_reference(project, tmp_path):
    """#8325 (Amendment 4): the proof event carries compiled / compile-failed / unknown, so an oracle failure is
    never booked as a port failure."""
    proj = tmp_path / "proj"
    shutil.copytree(project, proj)
    mine = tmp_path / "PostitService.java"
    mine.write_text("package com.gitgalaxy.modernized.service;\npublic class PostitService {\n"
                    "    public int runBatch(List<Dd> dds, String parm) { return 0; }\n}\n")  # fmt: skip
    assert pr.main(["submit", str(proj), "--ticket", "POSTIT", "--file", str(mine), "--by", "dev"]) == 0

    script = tmp_path / "prover.py"  # the report is JSON: braces would be eaten by the command's .format()
    script.write_text(
        "import json, pathlib, sys\nd = pathlib.Path(sys.argv[1])\nd.mkdir(parents=True, exist_ok=True)\n"
        "body = {'compiled': {'outputs': {}}, 'failed': {'cobol_compile_failed': True, 'outputs': {}}}\n"
        "if sys.argv[2] in body:\n    (d / 'report.json').write_text(json.dumps(body[sys.argv[2]]))\n"
        "sys.exit(int(sys.argv[3]))\n"
    )

    def prove(report: str, exit_code: int) -> dict:
        args = [shlex.quote(x) for x in (sys.executable, str(script))]
        pr.main(
            [
                "prove",
                str(proj),
                "--ticket",
                "POSTIT",
                "--command",
                " ".join([*args, "{report_dir}", report, str(exit_code)]),
            ]
        )
        log = proj / "ai_agent_jobs/ports/port_log.jsonl"
        return json.loads(log.read_text().splitlines()[-1])

    assert prove("compiled", 0)["oracle"] == "compiled"
    assert prove("failed", 1)["oracle"] == "compile-failed"
    assert prove("none", 1)["oracle"] == "unknown"


@pytest.mark.parametrize("sub", ["run", "submit", "prove", "review", "status", "refine"])
def test_offline_is_refused_by_name_for_every_subcommand(sub, project, monkeypatch):
    """#8624: the flag in any position, and the env var, stop the runner before any request or file write."""
    monkeypatch.delenv("GITGALAXY_OFFLINE", raising=False)
    with pytest.raises(SystemExit, match="port_runner refuses --offline"):
        pr.main([sub, str(project), "--offline"])
    with pytest.raises(SystemExit, match="port_runner refuses --offline"):
        pr.main(["--offline", sub, str(project)])
    monkeypatch.setenv("GITGALAXY_OFFLINE", "1")
    with pytest.raises(SystemExit, match="port_runner refuses --offline"):
        pr.main([sub, str(project)])


def test_the_bare_prompt_carries_source_and_api_but_none_of_the_scaffold(project, tmp_path):
    """#10581: the model-only leg gets the COBOL, the class to fill and what it imports -- no rules, facts or worklist."""
    ticket = pr.load_ticket(project, "POSTIT")
    system, user = pr.build_bare_prompt(project, ticket)
    assert "```java fenced block" in system and "COMPUTE / ADD / SUBTRACT" not in system
    assert "public int runBatch(List<Dd> dds, String parm)" in user
    assert "## Java class it may use: src/main/java/com/gitgalaxy/modernized/batch/Dd.java" in user
    assert "TR-AMT" in user and "Verified facts" not in user and "Worklist" not in user
    assert "batch/CobolAbend.java" not in user  # an extra runtime helper is scaffold, not API
    src = tmp_path / "estate"
    (src / ticket["source"]["program"]["file"]).parent.mkdir(parents=True, exist_ok=True)
    (src / ticket["source"]["program"]["file"]).write_text("RAW-SOURCE-MARKER\n", encoding="utf-8")
    _, raw = pr.build_bare_prompt(project, ticket, src)
    assert "RAW-SOURCE-MARKER" in raw and "   14 |        PROCEDURE DIVISION." not in raw


def test_an_anthropic_call_keeps_its_stop_reason_and_usage(monkeypatch, tmp_path):
    """#10581: a cut-off answer is told from a finished one, and a run's spend is exact."""
    out = {"content": [{"type": "text", "text": "x"}], "stop_reason": "max_tokens",
           "usage": {"input_tokens": 10, "output_tokens": 32000}}  # fmt: skip
    monkeypatch.setattr(pr, "_post", lambda *a, **k: out)
    monkeypatch.setenv("GG_TEST_KEY", "k")
    import argparse

    opts = argparse.Namespace(model="m", max_tokens=5, base_url=None, api_key_env="GG_TEST_KEY", timeout=5)
    assert pr.ask("anthropic", "s", "u", opts, tmp_path) == "x"
    assert pr.LAST_CALL == {"stop_reason": "max_tokens", "usage": {"input_tokens": 10, "output_tokens": 32000}}


def _sse(*events):
    out = []
    for e in events:  # the wire is line by line: event, data, blank
        out += [f"event: {e['type']}\n".encode(), f"data: {json.dumps(e)}\n".encode(), b"\n"]
    return out


class _FakeStream:
    def __init__(self, lines):
        self.lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __iter__(self):
        return iter(self.lines)


def _fake_opener(monkeypatch, lines, seen=None):
    class _Opener:
        def open(self, req, timeout=None):
            if seen is not None:
                seen.update(body=json.loads(req.data), timeout=timeout, headers=dict(req.header_items()))
            return _FakeStream(lines)

    monkeypatch.setattr(pr.urllib.request, "build_opener", lambda *a: _Opener())


_STREAM_OK = _sse(
    {"type": "message_start", "message": {"usage": {"input_tokens": 10, "output_tokens": 1}}},
    {"type": "ping"},
    {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "ab"}},
    {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "cd"}},
    {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 70000}},
    {"type": "message_stop"},
)


def test_a_64000_token_anthropic_call_streams_and_folds_the_events(monkeypatch, tmp_path):
    """#10651: the model legs ask for 64000 tokens, which the API only serves streamed."""
    import argparse

    seen: dict = {}
    _fake_opener(monkeypatch, _STREAM_OK, seen)
    monkeypatch.setenv("GG_TEST_KEY", "k")
    opts = argparse.Namespace(model="m", max_tokens=64000, base_url=None, api_key_env="GG_TEST_KEY", timeout=5)
    assert pr.ask("anthropic", "s", "u", opts, tmp_path) == "abcd"
    assert seen["body"]["stream"] is True and seen["body"]["max_tokens"] == 64000
    assert pr.LAST_CALL == {"stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 70000}}


def test_streaming_is_automatic_only_for_a_long_answer_and_can_be_forced():
    import argparse

    def mk(**kw):
        return argparse.Namespace(**{"max_tokens": 5, **kw})

    assert not pr.streams(mk()) and pr.streams(mk(max_tokens=64000))
    assert pr.streams(mk(stream=True)) and not pr.streams(mk(max_tokens=64000, stream=False))


def test_a_stream_that_errors_or_stops_early_is_refused_not_returned_short(monkeypatch):
    err = _sse({"type": "content_block_delta", "delta": {"type": "text_delta", "text": "ab"}},
               {"type": "error", "error": {"type": "overloaded_error", "message": "x"}})  # fmt: skip
    _fake_opener(monkeypatch, err)
    with pytest.raises(SystemExit, match="overloaded_error"):
        pr._post_stream("https://api.anthropic.com/v1/messages", {}, {}, 5)
    _fake_opener(monkeypatch, _STREAM_OK[:-3])
    with pytest.raises(SystemExit, match="before message_stop"):
        pr._post_stream("https://api.anthropic.com/v1/messages", {}, {}, 5)
    with pytest.raises(SystemExit, match="https"):
        pr._post_stream("http://example.com/v1/messages", {}, {}, 5)


def test_the_default_max_tokens_clears_the_32000_cutoff_and_so_streams(monkeypatch):
    """#10581: both rehearsal cut-offs stopped at 32000; the CLI default is now the 64000 model-leg cap."""
    seen = []
    monkeypatch.setattr(pr, "cmd_run", lambda o: seen.append(o) or 0)
    assert pr.main(["run", ".", "--ticket", "K", "--backend", "anthropic"]) == 0
    assert pr.DEFAULT_MAX_TOKENS == seen[0].max_tokens == 64000
    assert seen[0].stream is None and pr.streams(seen[0])
