"""#11193: a Db2 case can compare the character values each statement was given (compare_sql_params). Db2 reads two
different strings as one value (a TIMESTAMP_FORMAT input), so only the bound bytes tell the two sides apart."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence_db2 as db2  # noqa: E402


def _hex(v: str) -> str:
    return v.encode("latin-1").hex() or "-"


def _cobol(*statements: tuple[str, dict[int, str] | None]) -> list[dict]:
    """ggsql.c's log: (outcome line, {position: value} or None for a case that does not ask)."""
    lines = []
    for line, params in statements:
        lines.append(line)
        if params is not None:
            lines += ["PARAMS", *(f"PARAM {i} {_hex(v)}" for i, v in params.items())]
    return db2.cobol_outcomes("\n".join(lines))


def _java(*statements: tuple[str, dict[int, str] | None]) -> list[dict]:
    lines = []
    for line, params in statements:
        lines.append(line)
        if params is not None:
            lines += ["PARAMS", *(f"PARAM {i} {_hex(v)}" for i, v in params.items())]
    return db2.java_outcomes("\n".join(lines))


INSERT_C = "EXEC - INSERT 0 00000 1 0"
INSERT_J = "INSERT 0 00000 1 0 U"


def _diffs(cobol: dict[int, str] | None, java: dict[int, str] | None) -> list[str]:
    d = db2.compare_outcomes(_cobol((INSERT_C, cobol)), _java((INSERT_J, java)))["diffs"]
    return [f["field"] for x in d for f in x["fields"]]


def test_the_same_values_are_equal():
    values = {1: "4222222222222222", 2: "22-10-07 10.30.15876000"}
    assert _diffs(values, values) == []
    assert _diffs({1: ""}, {1: ""}) == []
    assert _diffs({}, {}) == []


@pytest.mark.parametrize(
    ("cobol", "java"),
    [
        ("10.30.15876000", "10.30.15 87600"),  # one byte, which Db2 reads as the same instant
        ("ab ", "ab"),  # a trailing blank
        (" ab", "ab"),
        ("", " "),
        ("a\x00", "a "),
    ],
)
def test_any_byte_that_differs_is_a_difference(cobol, java):
    assert _diffs({1: cobol}, {1: java}) == ["param 1"]


def test_a_missing_or_extra_value_is_a_difference_and_positions_sort_as_numbers():
    assert _diffs({1: "a", 2: "b"}, {1: "a"}) == ["param 2"]
    assert _diffs({1: "a"}, {1: "a", 2: "b"}) == ["param 2"]
    assert _diffs({1: "a"}, None) == ["param 1"]
    assert _diffs({2: "a", 10: "b"}, {}) == ["param 2", "param 10"]


def test_a_case_that_does_not_ask_compares_no_values():
    assert _diffs(None, None) == []
    assert _diffs(None, {1: "a"}) == []
    assert "params" not in _cobol((INSERT_C, None))[0]


def test_values_stay_with_their_statement_across_cursors_and_skipped_lines():
    log = "\n".join(
        [
            "OPEN C1 SELECT 0 00000 0 0",
            "PARAMS",
            f"PARAM 1 {_hex('open')}",
            "FETCH C1 SELECT 0 00000 1 0",
            "EXEC - INSERT 0 00000 1 0",
            "PARAMS",
            f"PARAM 1 {_hex('insert')}",
            "COMMIT - - 0 00000 0 0",
            "PARAMS",
            "FETCH C1 SELECT 100 02000 0 0",
            "SELECT1 - SELECT 100 02000 0 0",
            "PARAMS",
            f"PARAM 1 {_hex('single')}",
        ]
    )
    assert [e.get("params") for e in db2.cobol_outcomes(log)] == [{"1": "open"}, {"1": "insert"}, {"1": "single"}]


def test_an_injected_fault_or_a_value_the_driver_refused_compares_no_values():
    fault = _cobol(("EXEC - INSERT -904 57011 0 1", None))
    assert "params" not in fault[0]
    refused = _cobol(("EXEC - INSERT -180 22007 0 0", {1: "    -  -  "}))
    assert db2.compare_outcomes(refused, _java(("INSERT -180 22007 0 0 U", None)))["diffs"] == []
    # any other failure still binds its values on both sides
    dup = _cobol(("EXEC - INSERT -803 23505 0 0", {1: "a"}))
    assert db2.compare_outcomes(dup, _java(("INSERT -803 23505 0 0 U", {1: "b"})))["diffs"]


@pytest.mark.parametrize("asks", [True, False])
def test_both_sides_log_values_only_for_a_case_that_asks(asks):
    case = {"db2": {"compare_sql": True, "compare_sql_params": asks}}
    assert ("GGSQL_PARAMS=1" in db2.cobol_docker_args(case)) is asks
    assert ("-Dgitgalaxy.db2.sqlparams=true" in db2.java_props(case)) is asks
