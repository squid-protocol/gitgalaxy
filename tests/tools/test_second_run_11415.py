"""#11415: a batch case's `second_run` -- the step again on the same service instance. No Docker, no Maven: the
comparison, the two readers and the generated JUnit's text."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import equivalence as eq  # noqa: E402
import equivalence_java as ej  # noqa: E402
import equivalence_job as ejob  # noqa: E402
import mutation  # noqa: E402


def _case(**extra: Any) -> dict[str, Any]:
    return {
        "name": "toy",
        "program": "TOY",
        "datasets": {
            "IN": {"input": "@case/in.txt", "organization": "sequential", "reclen": 4},
            "OUT": {"organization": "sequential", "reclen": 4, "compare": True, "copybook": "rec.cpy"},
        },
        **extra,
    }


SECOND = {"inputs": {"IN": "@case/second.txt"}, "why": "one record"}


def _side(rc: bytes = b"0", out: bytes = b"AAAA", sysout: bytes = b"", second: Any = None) -> eq.Outputs:
    res = eq.Outputs({"RETURN-CODE": rc, "OUT": out, "SYSOUT": sysout})
    res.second = second
    return res


@pytest.fixture(scope="module", autouse=True)
def corpus(tmp_path_factory: pytest.TempPathFactory) -> None:
    global CORPUS
    CORPUS = tmp_path_factory.mktemp("corpus")
    (CORPUS / "rec.cpy").write_bytes(b"       01 REC.\n          05 REC-TEXT PIC X(4).\n")


def _compare(cobol: Any, java: Any, case: Any = None, fault: Any = None) -> dict[str, Any]:
    return eq.compare_run(case or _case(second_run=SECOND), CORPUS, cobol, java, fault)


def test_equal_second_runs_pass() -> None:
    run = _compare(_side(b"4", second=_side()), _side(b"4", second=_side()))
    assert run["ok"] and run["second_run"]["ok"]


@pytest.mark.parametrize(
    ("java_second", "why"),
    [
        (_side(rc=b"4"), "RETURN-CODE"),  # the mutant's shape: the first run's code kept
        (_side(out=b"BBBB"), "OUT"),
        (_side(sysout=b"EXTRA\n"), "SYSOUT"),
        (eq.Outputs({"ABEND": b"U0999", "SYSOUT": b""}), "ABEND"),
        (None, "Java side did not run it"),
    ],
)
def test_a_differing_second_run_fails(java_second: Any, why: str) -> None:
    run = _compare(_side(second=_side()), _side(second=java_second))
    assert not run["ok"]
    assert "second run" in run["summary"] and why in run["summary"]
    assert not run["second_run"]["ok"]
    feedback = eq.feedback_md({"outputs": {}, "second_run": run["second_run"]})  # the next porting attempt's
    assert run["second_run"]["summary"] in feedback


def test_the_cobol_side_must_have_run_it() -> None:
    assert not _compare(_side(), _side(second=_side()))["ok"]


def test_another_launchers_outputs_are_compared_on_the_first_run_only() -> None:
    cobol = _side(second=_side())  # devin / thirdparty hand back a plain dict: their launcher runs a port once
    run = _compare(cobol, dict(cobol))
    assert run["ok"] and "second_run" not in run


def test_a_job_step_does_not_run_it() -> None:
    step = ejob.load_steps({"steps": [{"case": "toy"}]}, lambda name: _case(second_run=SECOND))["toy"]
    assert not eq.runs_second(step) and "second_run" not in step
    forged = eq.load_case("carddemo-posttran") | {"forged_job": {"job": "POSTTRAN"}}
    assert not eq.runs_second(forged)


def test_a_fault_run_and_a_case_without_the_key_compare_one_run_only() -> None:
    cobol, java = _side(second=_side()), _side()
    assert "second_run" not in _compare(cobol, java, case=_case())
    cobol["FAULTS"] = java["FAULTS"] = b"IN OPEN 1\n"
    run = _compare(cobol, java, fault={"name": "f", "plan": [{}]})
    assert run["ok"] and "second_run" not in run


def test_second_case_overrides_the_inputs_only() -> None:
    again = eq.second_case(_case(second_run=SECOND))
    assert "second_run" not in again
    assert again["datasets"]["IN"]["input"] == "@case/second.txt"
    assert again["datasets"]["OUT"] == _case()["datasets"]["OUT"]


@pytest.mark.parametrize(
    "case",
    [
        _case(second_run=SECOND, db2={"tables": []}),
        _case(second_run=SECOND, kind="cics"),
        _case(second_run={"inputs": {}}),
        _case(second_run={"inputs": {"OUT": "@case/second.txt"}}),
    ],
)
def test_unmodelled_cases_are_refused(case: dict[str, Any]) -> None:
    with pytest.raises(SystemExit, match="second_run"):
        eq.second_case(case)


def test_the_generated_test_runs_the_step_again_only_with_the_key() -> None:
    case = eq.load_case("carddemo-posttran")
    without = ej.equivalence_test({k: v for k, v in case.items() if k != "second_run"})
    with_key = ej.equivalence_test(case)
    assert "secondRun" not in without and "final Path in =" in without
    assert 'if (System.getProperty("gitgalaxy.faults.plan") == null) {\n            secondRun();' in with_key
    members = with_key.split("void secondRun()")[1]
    assert 'in = in.resolve("second");' in members
    assert "Repository.deleteAll();" in members
    assert members.count(".runBatch(") == without.count(".runBatch(")


def test_both_readers_read_the_second_run(tmp_path: Path) -> None:
    """The mutant path reads the COBOL baseline and the Java area from disk, not from run_cobol."""
    case = _case(second_run=SECOND)
    work, out = tmp_path / "work", tmp_path / "out"
    for d, names in ((work, ("OUT.out", "stdout.txt")), (work / "second", ("OUT.out", "stdout.txt"))):
        d.mkdir()
        for name in names:
            (d / name).write_bytes(b"AAAA")
        (d / "RETURN-CODE").write_text("0\n", encoding="ascii")
    assert ej.read_second(case, out) is None
    (out / "second").mkdir(parents=True)
    for name, data in (("OUT.out", b"AAAA"), ("SYSOUT", b"AAAA"), ("RETURN-CODE", b"0\n")):
        (out / "second" / name).write_bytes(data)
    cobol = mutation.baseline_cobol_outputs(case, work)
    java = _side(sysout=b"AAAA", second=ej.read_second(case, out))
    assert cobol.second == java.second
    assert _compare(cobol, java)["ok"]
