"""#10922: the cleanup loop's overlay, its one verdict line and its iteration log (no Java, no COBOL run)."""

import json
import sys
from pathlib import Path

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
