"""#10821: the exit-route report only lets a fired rule keep a site whose operand kinds can trigger that rule.

RuleTelemetry counts per program, so before this a single overpunch on one zoned field kept every MOVE of the
program on cobolrt, MOVEs of a Java String into an alphanumeric field included (CBSA UPDACC's COMMAREA unpack).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cobolrt_exit_report as cer  # noqa: E402

JAVA = """\
public class ToyService {
    private final Field f1_AMT = Field.zoned(s_W, 0, 6, 2, true, false, false);
    private final Field f2_NAME = Field.alphanumeric(s_W, 6, 10, false);
    private final Field f3_CNT = Field.binary(s_W, 16, 4, 0, true, false);

    void unpack(byte[] s, int base) {
        Cobol.move(d.getName() == null ? "" : d.getName(), Field.alphanumeric(s, base + 0, 4, false), CS);
        Cobol.move("A, B", f2_NAME, CS);
        Cobol.move(f1_AMT, f2_NAME, CS);
        Cobol.move(BigDecimal.ONE, f1_AMT, CS);
        Cobol.move(f2_NAME, f3_CNT, CS);
        Cobol.move(f9_ELSEWHERE.sub(1, 2), f2_NAME, CS);
        Cobol.store(f3_CNT, BigDecimal.valueOf(task.taskNumber()), false, CS);
        Cobol.store(f1_AMT, BigDecimal.ONE, false, CS);
        if (Cobol.compare(f2_NAME, "X", CS) == 0) {
        }
    }
}
"""

FIRED = {"RT-NUM-ZONED-OVERPUNCH": 126, "RT-NUM-TRUNC-BINARY": 3, "RT-CBL-MOVE-NONDIGIT": 0,
         "RT-NUM-NONDIGIT-GET-SIGN": 2, "RT-NUM-NONDIGIT-COMPARE": 1}  # fmt: skip
RUNTIME = Path(__file__).resolve().parents[2] / "gitgalaxy" / "tools" / "cobol_to_java" / "det" / "cobolrt"


def _sites() -> dict[int, dict]:
    prog = cer._analyze_program(FIRED, program="TOY", source_text=JAVA, source_name="ToyService.java")
    return {s["line"]: s for s in prog["suggestions"] + prog["kept"]}


def test_field_kinds_from_declarations() -> None:
    assert cer.field_kinds(JAVA) == {"f1_AMT": "zoned", "f2_NAME": "alnum", "f3_CNT": "binary"}


def test_value_into_alphanumeric_is_safe_despite_program_overpunch() -> None:
    s = _sites()
    for line in (7, 8):  # a Java String into an alphanumeric field: no numeric rule can fire
        assert s[line]["status"] == "safe_to_simplify", s[line]
        assert set(s[line]["evidence"]["not_applicable"]) == {
            "RT-CBL-MOVE-NONDIGIT",
            "RT-CBL-MOVE-NONDIGIT-TO-BINARY",
            "RT-NUM-NONDIGIT-GET-SIGN",
            "RT-NUM-TRUNC-BINARY",
            "RT-NUM-ZONED-OVERPUNCH",
        }


def test_zoned_operands_and_numeric_receivers_still_governed() -> None:
    s = _sites()
    assert s[9]["status"] == "keep_runtime"  # zoned sender: overpunch decode applies
    assert "RT-NUM-TRUNC-BINARY" in s[9]["evidence"]["not_applicable"]  # but an alphanumeric receiver never truncates
    assert s[10]["status"] == "keep_runtime"  # a value into a zoned receiver: overpunch + truncation
    assert s[11]["status"] == "keep_runtime"  # binary receiver: truncation applies
    assert s[12]["status"] == "keep_runtime"  # a sender read some other way: unknown kind, every sender rule applies
    assert set(s[12]["evidence"]["rule_counts"]) == {
        "RT-CBL-MOVE-NONDIGIT",
        "RT-NUM-NONDIGIT-GET-SIGN",
        "RT-NUM-ZONED-OVERPUNCH",
    }


def test_store_and_compare_drop_nondigit_rules_without_a_zoned_operand() -> None:
    s = _sites()
    assert s[13]["evidence"]["rule_counts"] == {"RT-NUM-TRUNC-BINARY": 3}  # binary target, no zoned operand
    assert s[14]["evidence"]["rule_counts"]["RT-NUM-NONDIGIT-GET-SIGN"] == 2  # zoned target: sign read applies
    cmp = s[15]["evidence"]
    assert "RT-NUM-NONDIGIT-COMPARE" in cmp["not_applicable"] and "RT-CBL-COMPARE-FIGURATIVE" in cmp["rule_counts"]


def test_call_args_respects_strings_and_nesting() -> None:
    assert cer._call_args('Cobol.move("a, (b", f(x, y), CS);', "Cobol.move") == ['"a, (b"', "f(x, y)", "CS"]
    assert cer._call_args("Cobol.move(a,", "Cobol.move") == []  # continues on the next line: no verdict


def test_nondigit_to_binary_governs_only_a_zoned_sender_into_a_binary_receiver() -> None:
    java = JAVA.replace("Cobol.move(f2_NAME, f3_CNT, CS);", "Cobol.move(f1_AMT, f3_CNT, CS);")
    prog = cer._analyze_program({"RT-CBL-MOVE-NONDIGIT-TO-BINARY": 1}, program="TOY", source_text=java,
                                source_name="ToyService.java")  # fmt: skip
    s = {x["line"]: x for x in prog["suggestions"] + prog["kept"]}
    assert s[11]["status"] == "keep_runtime"  # zoned sender, binary receiver
    assert all(s[n]["status"] == "safe_to_simplify" for n in (7, 8, 9, 10, 12))


def test_every_rule_the_runtime_counts_governs_a_call_or_says_why_not() -> None:
    hit = set()
    for java in RUNTIME.rglob("*.java"):
        hit |= set(re.findall(r'RuleTelemetry\.hit\("(RT-[A-Z0-9-]+)"\)', java.read_text(encoding="utf-8")))
    governed = {r for spec in cer._CALL_PATTERNS for r in spec["governing_rules"]}
    assert hit - governed - set(cer.TELEMETRY_ONLY) == set()
    assert not governed & set(cer.TELEMETRY_ONLY)
    assert governed <= hit and set(cer.TELEMETRY_ONLY) <= hit  # no rule is listed that nothing counts
    assert governed <= set(cer.QUIRK_SIMPLIFICATIONS)


@pytest.mark.parametrize(
    ("rule", "call"),
    [
        ("RT-NUM-NONDIGIT-ARITHMETIC", 'Cobol.compare(f1_AMT, "1", CS)'),
        ("RT-NUM-NONDIGIT-GET-SIGN", 'Cobol.compare(f1_AMT, "1", CS)'),
        ("RT-NUM-NONDIGIT-GET-SIGN", "Cobol.move(f1_AMT, f2_NAME, CS)"),
        ("RT-CBL-DIVIDE-INTERMEDIATE", "Cobol.divide(BigDecimal.ONE, BigDecimal.TEN)"),
    ],
)
def test_a_dirty_or_divide_rule_keeps_the_call_it_fires_in(rule: str, call: str) -> None:
    java = JAVA.replace('Cobol.move("A, B", f2_NAME, CS)', call)
    prog = cer._analyze_program({rule: 1}, program="TOY", source_text=java, source_name="ToyService.java")
    assert 8 in {s["line"] for s in prog["kept"]}


def test_sweep_totals_counts_only_proven_cases_with_telemetry(tmp_path: Path) -> None:
    rows = [{"case": f"toy-{c}", "program": "TOY", "proved": c != "b"} for c in "abc"]
    (tmp_path / "summary.json").write_text(json.dumps(rows), encoding="utf-8")
    port, proof = tmp_path / "toy-a" / "port" / "x", tmp_path / "toy-a" / "proof"
    port.mkdir(parents=True)
    proof.mkdir()
    (port / "ToyService.java").write_text(JAVA, encoding="utf-8")
    (port / "CalleeService.java").write_text(JAVA, encoding="utf-8")  # a called program: not this case's sites
    (proof / "report.json").write_text(json.dumps({"runtime_rules": {"counts": FIRED}}), encoding="utf-8")
    (proof / "runtime_rule_sites.json").write_text(json.dumps({"ToyService.java:7": {"#ran": 1}}), encoding="utf-8")
    out = cer.sweep_totals(tmp_path)
    assert (out["cases"], out["not_proven"], out["no_telemetry"]) == (1, ["toy-b"], ["toy-c"])
    for granularity in ("program", "site"):
        total = out[granularity]
        assert total["total_sites"] == 9 == total["safe_sites"] + total["keep_sites"] + total["unobserved_sites"]
    assert out["estates"]["toy"]["site"] == out["site"]
    nested = tmp_path / "sweep"
    nested.mkdir()
    (tmp_path / "toy-a").rename(nested / "toy-a")
    (tmp_path / "summary.json").rename(nested / "summary.json")
    nested.rename(tmp_path / "det")
    assert cer.sweep_totals(tmp_path) == out
