"""#10922: the cleanup loop's overlay, its one verdict line and its iteration log (no Java, no COBOL run)."""

import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import java_cleanup as jc  # noqa: E402


@pytest.fixture(autouse=True)
def no_session(tmp_path, monkeypatch):
    """No test reads a real transcript: the ones that measure write their own."""
    monkeypatch.delenv(jc.session_usage.SESSION_ENV, raising=False)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "config"))


def _tree(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_the_overlay_drops_what_the_clean_tree_replaces_and_keeps_the_rest(tmp_path):
    det = _tree(tmp_path / "det", {
        "service/FooService.java": "det",
        "service/FooServiceParas.java": "det paragraphs",
        "service/BarOther.java": "kept",
        "cobolrt/Field.java": "kept",
    })  # fmt: skip
    clean = _tree(tmp_path / "clean", {"service/FooService.java": "clean", "account/Account.java": "record"})
    dest = tmp_path / "out"
    dropped = jc.lay_over(det, clean, dest)
    assert dropped == ["service/FooService.java", "service/FooServiceParas.java"]
    assert (dest / "service/FooService.java").read_text(encoding="utf-8") == "clean"
    assert not (dest / "service/FooServiceParas.java").exists()
    assert (dest / "service/BarOther.java").read_text(encoding="utf-8") == "kept"
    assert (dest / "cobolrt/Field.java").is_file() and (dest / "account/Account.java").is_file()
    assert (det / "service/FooService.java").read_text(encoding="utf-8") == "det"  # the det port is not touched


def test_a_second_overlay_starts_from_a_fresh_copy(tmp_path):
    det = _tree(tmp_path / "det", {"service/A.java": "det"})
    clean = _tree(tmp_path / "clean", {"service/A.java": "v1", "service/Extra.java": "x"})
    jc.lay_over(det, clean, tmp_path / "out")
    (clean / "service/Extra.java").unlink()
    jc.lay_over(det, clean, tmp_path / "out")
    assert not (tmp_path / "out/service/Extra.java").exists()


def test_a_batch_main_run_difference_names_the_field():
    report = {"proven": False, "return_code": {"cobol": 0, "java": 0}, "abend": {"cobol": None, "java": None},
              "outputs": {"OUTFILE": {"equal": 50, "records": 51, "diffs": [
                  {"record": 51, "fields": [{"field": "OUT-ACCT-CURR-CYC-DEBIT", "cobol": "0000002525", "java": ""}]}]}}}  # fmt: skip
    text = jc.verdict_text(report)
    assert text == ("NOT PROVED: main run, OUTFILE record 51, OUT-ACCT-CURR-CYC-DEBIT: "
                    "COBOL `0000002525`, Java ``")  # fmt: skip


def test_a_fault_run_is_named_when_the_main_run_is_equal():
    report = {"proven": False, "return_code": {"cobol": 0, "java": 0}, "abend": {"cobol": None, "java": None},
              "outputs": {"OUT": {"equal": 3, "records": 3, "diffs": []}}, "sysout": {"compared": True, "diffs": []},
              "faults": [{"name": "ok", "ok": True},
                         {"name": "read-35", "ok": False, "summary": "x", "return_code": {"cobol": 0, "java": 0},
                          "abend": {"cobol": "U0999", "java": None}, "outputs": {}}]}  # fmt: skip
    text = jc.verdict_text(report)
    assert "fault run read-35" in text and "ABEND" in text and "U0999" in text


def test_a_sysout_difference_names_the_line():
    report = {"proven": False, "outputs": {}, "return_code": {"cobol": 0, "java": 0},
              "sysout": {"compared": True, "diffs": [{"line": 7, "cobol": "A", "java": "B"}]}}  # fmt: skip
    assert "main run, SYSOUT line 7" in jc.verdict_text(report)


def test_a_cics_scenario_is_named():
    report = {"proven": False, "outputs": {
        "ok-1": {"equal": 4, "records": 4, "diffs": []},
        "bad-2": {"equal": 3, "records": 4, "diffs": [{"event": 4, "kind": "RETURN", "fields": [
            {"field": "COMMAREA", "cobol": "AA", "java": "AB"}]}]}}}  # fmt: skip
    text = jc.verdict_text(report)
    assert text.startswith("NOT PROVED: scenario bad-2 record 4, COMMAREA: COBOL `AA`, Java `AB`")


def test_a_proved_report_and_a_build_failure():
    assert jc.verdict_text({"proven": True, "runs": 16}) == "PROVED (16 runs)"
    text = jc.verdict_text({"java_failed": True, "error": "X.java:[1,1] cannot find symbol"})
    assert "does not build" in text and "cannot find symbol" in text


def _scenario(**extra) -> dict:
    return {"equal": 2, "records": 2, "diffs": [], **extra}


def _cics(outputs: dict, facade: dict | None = None, **extra) -> dict:
    report = {"kind": "cics", "program": "AAA", "proven": False, "outputs": outputs, **extra}
    if facade is not None:
        report["facade"] = facade
    return report


FAILING_PARTS = {  # each as equivalence_cics reports it -> what the verdict must say
    "fired": ({"fired": {"cobol": ["READ 1"], "java": []}}, "faults fired", "['READ 1']"),
    "nothing-fired": ({"fired": {"cobol": [], "java": []}}, "faults fired", "[]"),
    "sql-row": ({"sql": {"equal": 0, "statements": 1, "diffs": [
        {"statement": 1, "fields": [{"field": "CUST-NAME", "cobol": "A", "java": "B"}]}]}},
        "SQL statement 1, CUST-NAME", "COBOL `A`, Java `B`"),
    "sql-missing": ({"sql": {"equal": 0, "statements": 1, "diffs": [{"statement": 1, "missing": "java"}]}},
                    "SQL statement 1", "Java `missing`"),
    "sql-count": ({"sql": {"equal": 1, "statements": 2, "diffs": []}}, "SQL, (statements", "COBOL `2`, Java `1`"),
    "x6": ({"x6": {"cobol": "refused", "java": "ran", "ok": False, "assumes": "X6"}}, "only one side refused", "(X6)"),
    "link": ({"link_area": {"equal": False, "cobol": "C1", "java": "C2", "length": 1}}, "LINK area", "`C1`, Java `C2`"),
    "link-why": ({"link_area": {"equal": False, "why": "no LINK area"}}, "LINK area", "no LINK area"),
    "caller": ({"caller_bytes": {"cobol": "F0", "java": "F1"}}, "caller's COMMAREA", "`F0`, Java `F1`"),
    "caller-object": ({"caller_object": {"event": 1, "kind": "COMMAREA", "fields": [
        {"field": "commarea.CA-STAGE", "cobol": "2", "java": "1"}]}}, "request object record 1, commarea.CA-STAGE", "Java `1`"),
    "caller-object-missing": ({"caller_object": {"event": 1, "cobol": "COMMAREA", "java": None}},
        "request object", "COBOL `COMMAREA`"),
    "events": ({"equal": 1}, "(events)", "1 equal"),
    "files": ({"files": {"ACCT": {"equal": 0, "records": 1, "diffs": [
        {"record": 1, "fields": [{"field": "ACCT-ID", "cobol": "1", "java": "2"}]}]}}}, "ACCT record 1", "Java `2`"),
}  # fmt: skip


@pytest.mark.parametrize("side", ["runTask", "facade"])
@pytest.mark.parametrize("part", FAILING_PARTS)
def test_every_failing_part_of_a_cics_scenario_is_named_on_both_sides(part, side):
    extra, where, values = FAILING_PARTS[part]
    bad = _scenario(**extra)
    if side == "runTask":
        report = _cics({"s1": bad})
    else:
        entries = [{"program": "AAA", "method": "runTask"}, {"program": "AAA", "method": "handleLink"}]
        facade = {"proven": False, "outputs": {"s0": _scenario(**{"pass": True}), "s1": {**bad, "pass": False,
                  "entries": entries}}}  # fmt: skip
        report = _cics({"s1": _scenario()}, facade)
    text = jc.verdict_text(report)
    assert text.startswith("NOT PROVED: scenario s1") and where in text and values in text
    assert ("through the facade (AAA.handleLink)" in text) == (side == "facade")
    assert ("(the runTask side proves)" in text) == (side == "facade")
    assert "names no difference" not in text


def test_a_facade_that_refuses_or_does_not_run_is_said_and_runtask_is_read_first():
    refused = {"proven": False, "outputs": {"s1": {"pass": False, "refused": "no entry takes a CHANNEL"}}}
    text = jc.verdict_text(_cics({"s1": _scenario()}, refused))
    assert "scenario s1 through the facade refused: no entry takes a CHANNEL" in text
    broken = {"proven": False, "error": "FacadeRunner.java:[3,1] cannot find symbol", "outputs": {}}
    text = jc.verdict_text(_cics({"s1": _scenario()}, broken))
    assert "the facade run failed (the runTask side proves)" in text and "cannot find symbol" in text
    both = _cics({"s2": _scenario(equal=1)}, broken)
    assert jc.verdict_text(both).startswith("NOT PROVED: scenario s2,")


def test_a_proof_says_what_it_judged():
    facade = {"proven": True, "outputs": {"a": {"pass": True}, "b": {"pass": True}},
              "entry_points": [{"method": "handleLink", "scenarios": ["a"]}]}  # fmt: skip
    report = _cics({"a": {}, "b": {}}, facade, proven=True, refused={"c": "not modelled"})
    assert jc.verdict_text(report) == (
        "PROVED (2 scenarios through runTask; 2 through the facade, 1 entered by a facade method; 1 not judged)"
    )
    assert jc.verdict_text(_cics({"a": {}}, proven=True)) == "PROVED (1 scenario through runTask)"
    call = {"kind": "call", "proven": True, "outputs": {"CALLS": {"equal": 9, "records": 9, "diffs": []}}}
    assert jc.verdict_text(call) == "PROVED (9 calls)"


def test_a_further_database_environment_that_fails_is_named():
    main = {"name": "base", "ok": True, "outputs": {}}
    other = {"name": "empty-table", "ok": False, "return_code": {"cobol": 0, "java": 8}, "outputs": {}}
    report = {"proven": False, "return_code": {"cobol": 0, "java": 0}, "outputs": {}, "environments": [main, other]}
    assert "environment empty-table, RETURN-CODE: COBOL `0`, Java `8`" in jc.verdict_text(report)
    report["environments"][1] = {"name": "empty-table", "ok": False}
    assert "environment empty-table, (run)" in jc.verdict_text(report)


def test_brief_carries_the_contract_or_says_why_not(tmp_path: Path, monkeypatch):
    calls = []

    def det_port(case, work, translate_only=False):
        calls.append(translate_only)
        return _tree(work / case / "port", {"contract/AaaService.json": "{}", **contract})

    monkeypatch.setattr(jc, "_det_port", det_port)
    contract = {"contract/AaaService." + "md": "# Must-not-change contract: AaaService\n"}
    assert "Contract: AaaService" not in (text := jc.contract_section("aaa", tmp_path / "w", make=False))
    assert "`--corpus-dir` was given" in text and calls == []
    assert "Must-not-change contract: AaaService" in jc.contract_section("aaa", tmp_path / "w", make=True)
    assert calls == [True]  # no proof is run for a brief

    def no_port(case, work, translate_only=False):
        raise SystemExit("aaa: det_port left no port")

    monkeypatch.setattr(jc, "_det_port", no_port)
    text = jc.contract_section("aaa", tmp_path / "other", make=True)
    assert "Not included: the det port could not be made (SystemExit: aaa: det_port left no port)" in text


def test_the_det_port_of_a_brief_emits_the_contract_and_runs_no_proof(tmp_path: Path, monkeypatch):
    seen = []

    def det_port_py(cmd, **kwargs):
        seen.append(cmd)
        _tree(tmp_path / "aaa/port", {"service/A.java": "x"})

    monkeypatch.setattr(jc.subprocess, "run", det_port_py)
    jc._det_port("aaa", tmp_path, translate_only=True)
    assert "--emit-contract" in seen[0] and "--translate-only" in seen[0]


def test_the_log_counts_iterations_and_totals_spend(tmp_path):
    jc.append_log(
        tmp_path, {"case": "c", "seconds": 60.0, "proved": False, "tokens_in": 100, "tokens_out": 10, "usd": 0.5}
    )
    jc.append_log(
        tmp_path, {"case": "c", "seconds": 30.5, "proved": True, "tokens_in": 50, "tokens_out": 5, "usd": 0.25}
    )
    jc.append_log(tmp_path, {"case": "d", "seconds": 1, "proved": False})
    rows = jc.read_log(tmp_path)
    assert (
        len(rows) == 3
        and json.loads((tmp_path / jc.LOG_NAME).read_text(encoding="utf-8").splitlines()[0])["case"] == "c"
    )
    s = jc.summarize(rows)
    assert s["c"] == {"iterations": 2, "seconds": 90.5, "tokens_in": 150, "tokens_out": 15, "usd": 0.75,
                      "proved": True, "iterations_to_proof": 2}  # fmt: skip
    assert s["d"]["proved"] is False and "iterations_to_proof" not in s["d"]


def _cases(tmp_path: Path, monkeypatch, cases: dict) -> None:
    for name, case in cases.items():
        _tree(tmp_path / "cases", {f"{name}/case.json": json.dumps(case)})
    monkeypatch.setattr(jc, "CASES", tmp_path / "cases")
    monkeypatch.setattr(jc, "TARGETS", tmp_path / "targets")


def test_case_programs_covers_every_way_a_case_names_a_program(tmp_path: Path, monkeypatch):
    _cases(tmp_path, monkeypatch, {"one": {"program_source": "a.cbl", "subprograms": ["s.cbl"]}})
    _tree(tmp_path / "cases", {"jobs/job.json": json.dumps({"steps": [{"case": "one"}, {"idcams": "x"}]})})
    linked = {"program_source": "@case/m.cbl", "programs": [{"program_source": "l.cbl"}, {"program": "NOSRC"}]}
    assert jc.case_programs(linked) == ["@case/m.cbl", "l.cbl"]
    assert jc.case_programs(jc.load_case("job")) == ["a.cbl", "s.cbl"]


def _prompt(tmp_path: Path, case: str) -> str:
    return tmp_path.joinpath("w", case, "cleanup", "prompt.md").read_text(encoding="utf-8")


def _cobol(*lines: str) -> str:
    return "".join(f"{ln}\n" for ln in lines)


def test_brief_keeps_one_name_across_cases_and_hides_the_cases_own_target(tmp_path: Path, monkeypatch, capsys):
    pytest.importorskip("tree_sitter_language_pack")
    head = ("       IDENTIFICATION DIVISION.", "       PROGRAM-ID. {}.", "       DATA DIVISION.",
            "       WORKING-STORAGE SECTION.", "       COPY CUSTREC.")  # fmt: skip
    estate = _tree(
        tmp_path / "estate",
        {
            "cpy/CUSTREC.cpy": _cobol("       01  CUSTOMER-RECORD.", "           05 CUST-ID PIC 9(6)."),
            "cbl/AAA.cbl": _cobol(*head).format("AAA"),
            "cbl/BBB.cbl": _cobol(*head).format("BBB"),
        },
    )
    _cases(
        tmp_path,
        monkeypatch,
        {
            "aaa": {"corpus": "fake", "program_source": "cbl/AAA.cbl"},
            "bbb": {"corpus": "fake", "program_source": "cbl/BBB.cbl", "subprograms": ["@case/x.cbl"]},
        },
    )
    _tree(tmp_path / "targets", {"aaa/port/domain/Customer.java": "class Customer {}"})
    mine = _tree(tmp_path / "clean", {"account/Customer.java": "class Customer {}"})
    args = ["--work", str(tmp_path / "w"), "--corpus-dir", str(estate)]

    assert jc.main(["brief", "aaa", *args]) == 0
    first = _prompt(tmp_path, "aaa")
    assert "# Cleanup brief" in first and "### `Customer`" in first
    assert "Already written" not in first  # the only class written is this case's own target

    glossary = tmp_path / "w/shared_domain/fake/glossary.json"
    glossary.write_text(glossary.read_text(encoding="utf-8").replace('"Customer"', '"Client"'), encoding="utf-8")
    assert jc.main(["brief", "bbb", *args, "--shared", str(mine)]) == 0
    second = _prompt(tmp_path, "bbb")
    assert "### `Client`" in second and '"Client"' in glossary.read_text(encoding="utf-8")
    assert "`@case/x.cbl` is not a file of the estate" in second

    glossary.unlink()
    assert jc.main(["brief", "bbb", *args, "--shared", str(mine)]) == 0
    third = _prompt(tmp_path, "bbb")
    assert str((mine / "account/Customer.java").resolve()) in third
    assert str((tmp_path / "targets/aaa/port/domain/Customer.java").resolve()) in third


def test_prove_prints_and_logs_the_cobol_line_behind_the_difference(tmp_path: Path, monkeypatch, capsys):
    pytest.importorskip("tree_sitter_language_pack")
    program = _cobol(
        "       IDENTIFICATION DIVISION.",
        "       PROGRAM-ID. AAA.",
        "       DATA DIVISION.",
        "       WORKING-STORAGE SECTION.",
        "       01  OUT-AMT PIC 9(4).",
        "       PROCEDURE DIVISION.",
        "       100-FILL.",
        "           MOVE 25 TO OUT-AMT.",
    )
    estate = _tree(tmp_path / "estate", {"cbl/AAA.cbl": program})
    _cases(tmp_path, monkeypatch, {"aaa": {"corpus": "fake", "program_source": "cbl/AAA.cbl"}})
    monkeypatch.setattr(jc, "_corpus_dir", lambda name: estate)
    monkeypatch.setattr(jc, "_det_port", lambda case, work: _tree(tmp_path / "det", {"A.java": "class A {}"}))
    clean = _tree(tmp_path / "clean", {"A.java": "class A {}"})
    failed = {"proven": False, "return_code": {"cobol": 0, "java": 0}, "outputs": {
        "OUT": {"diffs": [{"record": 1, "fields": [{"field": "OUT-AMT", "cobol": "25", "java": "26"}]}]}}}  # fmt: skip

    def harness(cmd, **kwargs):
        _tree(Path(cmd[cmd.index("--keep") + 1]), {"report.json": json.dumps(failed)})
        return jc.subprocess.CompletedProcess(cmd, 1, "", "")

    monkeypatch.setattr(jc.subprocess, "run", harness)
    work = tmp_path / "w"
    args = ["prove", "aaa", "--clean", str(clean), "--work", str(work)]

    assert jc.main(args) == 1
    out = capsys.readouterr().out.splitlines()
    line = "COBOL sets it at AAA.cbl:8 (100-FILL): MOVE 25 TO OUT-AMT"
    assert "OUT-AMT: COBOL `25`, Java `26`" in out[0] and out[1] == f"  {line}"
    assert jc.read_log(work)[0]["first_difference"]["cobol_lines"] == [line]

    def no_corpus(name):
        raise SystemExit("corpus not fetched")

    monkeypatch.setattr(jc, "_corpus_dir", no_corpus)  # the verdict is still printed, with why there is no line
    assert jc.main(args) == 1
    assert "COBOL line: not located (SystemExit: corpus not fetched)" in capsys.readouterr().out


def test_prove_lays_shared_classes_first_and_the_target_over_them(tmp_path: Path, monkeypatch, capsys):
    _cases(tmp_path, monkeypatch, {"aaa": {"corpus": "fake", "program_source": "cbl/AAA.cbl"}})
    monkeypatch.setattr(jc, "_det_port", lambda case, work: _tree(tmp_path / "det", {"service/A.java": "det"}))
    first = _tree(tmp_path / "s1", {"online/Text.java": "first", "online/Screen.java": "screen"})
    second = _tree(tmp_path / "s2", {"online/Text.java": "second", "rules/Rule.java": "shared"})
    clean = _tree(tmp_path / "clean", {"service/A.java": "clean", "rules/Rule.java": "own"})
    seen = {}

    def harness(cmd, **kwargs):
        port = Path(cmd[cmd.index("--port") + 1])
        seen.update({f.relative_to(port).as_posix(): f.read_text() for f in port.rglob("*.java")})
        _tree(Path(cmd[cmd.index("--keep") + 1]), {"report.json": json.dumps({"proven": True})})
        return jc.subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(jc.subprocess, "run", harness)
    args = ["prove", "aaa", "--clean", str(clean), "--work", str(tmp_path / "w")]
    assert jc.main([*args, "--shared", str(first), "--shared", str(second)]) == 0
    assert seen == {
        "service/A.java": "clean",
        "online/Text.java": "second",
        "online/Screen.java": "screen",
        "rules/Rule.java": "own",
    }
    with pytest.raises(SystemExit, match="not a directory"):
        jc.main([*args, "--shared", str(tmp_path / "missing")])


def _session(tmp_path, monkeypatch, *ids):
    """A session transcript holding one message per id, each a minute in the future of the mark before it."""
    monkeypatch.setenv(jc.session_usage.SESSION_ENV, "s1")
    path = tmp_path / "config" / "projects" / "slug" / "s1.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    usage = {"input_tokens": 100, "output_tokens": 10, "cache_read_input_tokens": 1000}
    with path.open("a", encoding="utf-8") as fh:
        for mid in ids:
            msg = {"id": mid, "model": "claude-sonnet-5-5", "usage": usage}
            row = {"timestamp": jc.session_usage.now(), "message": msg}
            fh.write(json.dumps(row) + "\n" + json.dumps(row) + "\n")


def _row(work, case, stated=None):
    row = {
        "case": case,
        **jc.spend(jc.measure(work, case), stated or {"tokens_in": None, "tokens_out": None, "usd": None}),
    }
    jc.append_log(work, row)
    time.sleep(0.02)  # a coarse clock (Windows) must not give the next message this row's time
    return row


def _mark(work, case):
    assert jc.mark_start(work, case) == ""
    time.sleep(0.02)


def test_prove_measures_the_messages_since_brief_once_each(tmp_path, monkeypatch):
    work = tmp_path / "w"
    _session(tmp_path, monkeypatch, "before")
    time.sleep(0.02)
    _mark(work, "a")
    _session(tmp_path, monkeypatch, "one", "two")
    time.sleep(0.02)
    row = _row(work, "a")
    assert (row["tokens_in"], row["tokens_out"], row["usage_source"]) == (2200, 20, "transcript")
    assert row["model"] == "claude-sonnet-5-5" and row["usd"] > 0 and row["tokens_cache_read"] == 2000
    _session(tmp_path, monkeypatch, "three")
    time.sleep(0.02)
    assert _row(work, "a")["tokens_out"] == 10  # only what is new


def test_two_interleaved_cases_never_count_a_message_twice(tmp_path, monkeypatch):
    work = tmp_path / "w"
    _session(tmp_path, monkeypatch)
    _mark(work, "a")
    _session(tmp_path, monkeypatch, "one")
    time.sleep(0.02)
    _mark(work, "b")
    _session(tmp_path, monkeypatch, "two")
    time.sleep(0.02)
    first = _row(work, "b")
    _session(tmp_path, monkeypatch, "three")
    time.sleep(0.02)
    assert (first["tokens_out"], _row(work, "a")["tokens_out"]) == (10, 10)


def test_what_the_caller_states_wins(tmp_path, monkeypatch):
    work = tmp_path / "w"
    _session(tmp_path, monkeypatch)
    _mark(work, "a")
    _session(tmp_path, monkeypatch, "one")
    time.sleep(0.02)
    row = _row(work, "a", {"tokens_in": 7, "tokens_out": None, "usd": None})
    assert (row["tokens_in"], row["tokens_out"], row["usage_source"]) == (7, 10, "transcript+caller")
    assert "tokens_cache_read" not in row
    all_stated = _row(work, "b", {"tokens_in": 1, "tokens_out": 2, "usd": 3.0})
    assert all_stated["usage_source"] == "caller" and "usage_missing" not in all_stated


def test_an_unmeasured_row_is_null_with_the_reason_never_zero(tmp_path, monkeypatch):
    work = tmp_path / "w"
    none = _row(work, "a")
    assert (none["tokens_in"], none["tokens_out"], none["usd"]) == (None, None, None)
    assert "not a Claude Code session" in jc.spend_line(none)
    _session(tmp_path, monkeypatch, "one")
    assert "no `brief`" in _row(work, "b")["usage_missing"]
    s = jc.summarize(jc.read_log(work))
    assert s["a"]["not_measured"] == 1 and "not_priced" not in s["a"]


def test_a_transcript_that_cannot_be_read_does_not_stop_prove(tmp_path, monkeypatch):
    monkeypatch.setattr(jc.session_usage, "locate", lambda needles: (tmp_path / "gone.jsonl", ""))
    jc.append_log(tmp_path, {"case": "a", "transcript": "gone.jsonl", "usage_until": jc.session_usage.now()})
    assert jc.measure(tmp_path, "a")["usage_missing"].startswith("FileNotFoundError")


def test_the_brief_states_the_record_shapes_and_the_worked_example_has_them():
    """#10908: a written record is a row value, a carried field is explicit state, a fixed table is a List with EMPTY."""
    brief = " ".join(jc.BRIEF.read_text(encoding="utf-8").split())
    for rule in ("A written record is a row value", "A carried field is explicit state", "A fixed `OCCURS n` table"):
        assert rule in brief
    port = jc.TARGETS / "carddemo-readacct" / "port"
    extract = port / "accountextract"
    rules = (extract / "AccountExtract.java").read_text(encoding="utf-8")
    rows = (extract / "ExtractRows.java").read_text(encoding="utf-8")
    codec = (extract / "ExtractRecords.java").read_text(encoding="utf-8")
    for row, record in (
        ("snapshot", "Snapshot"),
        ("balances", "Balances"),
        ("statusRow", "StatusRow"),
        ("balanceRow", "BalanceRow"),
    ):
        assert (
            f"ExtractRecords.format(extracted.{row}())" in rules
        )  # the rules hand over a row, the codec makes its bytes
        assert f"record {record}(" in rows and f"static String format(ExtractRows.{record} row)" in codec
    assert "private BigDecimal snapshotDebit;" in rules
    assert "List<BalanceSlot> slots" in rows and "static final BalanceSlot EMPTY" in rows


_DET_SERVICE = """public class AaaService {
    public void runTask(CicsTask task) {
    }
    public int handleLink(Map<String, Object> area, CicsTask task) {
    }
}
"""


def _prove_with_contract(tmp_path: Path, monkeypatch, clean_java: str, quirk_case: str | None = None) -> int:
    contract = {
        "service": "AaaService",
        "entry_points": ["void runTask(CicsTask task)", "int handleLink(Map<String, Object> area, CicsTask task)"],
        "quirks": [{"id": "q-1", "line": 7, "case": quirk_case}] if quirk_case else [],
    }
    files = {"service/AaaService.java": _DET_SERVICE}
    if quirk_case != "none":
        files["contract/AaaService.json"] = json.dumps(contract)
    monkeypatch.setattr(jc, "_det_port", lambda case, work: _tree(tmp_path / "det", files))
    clean = _tree(tmp_path / "clean", {"service/AaaService.java": clean_java})

    def harness(cmd, **kwargs):
        _tree(Path(cmd[cmd.index("--keep") + 1]), {"report.json": json.dumps({"proven": True, "runs": 1})})
        return jc.subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(jc.subprocess, "run", harness)
    return jc.main(["prove", "aaa", "--clean", str(clean), "--work", str(tmp_path / "w")])


def test_prove_passes_a_cleaned_port_that_keeps_every_entry(tmp_path: Path, monkeypatch, capsys):
    clean = """public final class AaaService {
    public void runTask(final CicsTask t) { }

    public int handleLink(Map<String, Object> commarea,
            CicsTask task) {
    }
}
"""
    assert _prove_with_contract(tmp_path, monkeypatch, clean) == 0
    assert "contract:" not in capsys.readouterr().out
    assert "missing_entry_points" not in jc.read_log(tmp_path / "w")[0]


def test_prove_fails_and_names_a_lost_or_changed_entry(tmp_path: Path, monkeypatch, capsys):
    clean = """public class AaaService {
    public void runTask(Other task) { }
}
"""
    assert _prove_with_contract(tmp_path, monkeypatch, clean) == 1
    out = capsys.readouterr().out
    assert "entry point missing from the cleaned service: `void runTask(CicsTask task)`" in out
    assert "`int handleLink(Map<String, Object> area, CicsTask task)`" in out and "PROVED" in out
    assert len(jc.read_log(tmp_path / "w")[0]["missing_entry_points"]) == 2


@pytest.mark.parametrize(
    "quirk_case, said",
    [("aaa", ""), ("bbb", "quirk `q-1` (line 7) is compared by case `bbb`"), ("none", "the det port has none")],
)
def test_prove_names_what_the_contract_check_cannot_cover(tmp_path: Path, monkeypatch, capsys, quirk_case, said):
    assert _prove_with_contract(tmp_path, monkeypatch, _DET_SERVICE, quirk_case) == 0
    out = capsys.readouterr().out
    assert said in out if said else "contract:" not in out


def test_an_idcams_step_names_no_case_of_its_own():
    """The hand-written target of job TRANTYPE (three IDCAMS steps) made `brief` exit for every CardDemo case."""
    job = jc.load_case("carddemo-job-trantype")
    assert any("idcams" in step for step in job["steps"])
    assert jc.case_programs(job) == []
