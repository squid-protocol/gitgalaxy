"""#10922: the cleanup loop's overlay, its one verdict line and its iteration log (no Java, no COBOL run)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import java_cleanup as jc  # noqa: E402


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
