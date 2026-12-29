"""#11193: a kill only data too large for case.json can show is recorded by `det_mutation.py outside` from a real run of
a registered test, and counts only while the test, the case, the corpus and the port are the ones it ran. Fixtures only.
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import det_mutation as dm  # noqa: E402
import evidence  # noqa: E402
import l5_gap_report  # noqa: E402
import mutation  # noqa: E402

CASE = "big-case"
TEST = "tests/cobol_mainframe/test_big.py"
BEFORE, AFTER = 'x = "5    ";', 'x = "X    ";'
SOURCE = "DEFAULT = 'x = \"5    \";'\nMUTANT = 'x = \"X    \";'\n"
ID = "aaaaaaaaaa"


@pytest.fixture
def tree(tmp_path, monkeypatch):
    cases = tmp_path / "tests" / "equivalence"
    (cases / CASE).mkdir(parents=True)
    (cases / CASE / "case.json").write_text("{}", encoding="utf-8")
    (tmp_path / TEST).parent.mkdir(parents=True)
    (tmp_path / TEST).write_text(SOURCE, encoding="utf-8")
    now = {n: {"sha256": f"{n}-1"} for n in ("case", "corpus", "harness", "oracle")}
    monkeypatch.setattr(dm, "REPO", tmp_path)
    monkeypatch.setattr(dm, "CASES", cases)
    monkeypatch.setattr(dm, "OUTSIDE", cases / "det_mutation_outside")
    monkeypatch.setattr(dm, "OUTSIDE_PROOFS", {TEST: (CASE, "BIG", 2)})
    monkeypatch.setattr(dm, "fingerprints", lambda case: json.loads(json.dumps(now)))
    return SimpleNamespace(root=tmp_path, now=now)


def entry(sampled: bool) -> dict:
    live = [{"id": ID, "op": "LIT", "file": "S.java", "line": 3, "before": BEFORE, "after": AFTER}]
    return {
        "counts": {"killed": 1, "survived": int(sampled), "stillborn": 0},
        "killed": ["bbbbbbbbbb"],
        "stillborn": [],
        "survived": live if sampled else [],
        "every": f"{ID} bbbbbbbbbb",
        "inputs": {"port": "port-1", "case": "case-1", "corpus": "corpus-1"},
    }


def record(tree, **change) -> dict:
    r = {
        "id": ID, "op": "LIT", "line": 3, "before": BEFORE, "after": AFTER, "test": TEST,
        "test_sha": dm._digest(tree.root / TEST), "port": "port-1", "runtime": "rt-1",
        "inputs": {n: v["sha256"] for n, v in tree.now.items()}, "passed": ["a", "b"], "seconds": 5,
        "commit": "c0ffee", "date": "2026-12-29",
    }  # fmt: skip
    return {**r, **change}


def put(*records) -> None:
    dm.OUTSIDE.mkdir(parents=True, exist_ok=True)
    body = {"format": dm.OUTSIDE_FORMAT, "case": CASE, "kills": list(records)}
    (dm.OUTSIDE / f"{CASE}.json").write_text(json.dumps(body), encoding="utf-8")


def note(verdict: str = "case-gap", ident: str = ID) -> dict:
    return {
        CASE: [
            {"id": ident, "op": "LIT", "line": 3, "before": BEFORE, "after": AFTER, "verdict": verdict, "reason": "r"}
        ]
    }


def test_a_current_record_closes_the_gap_of_an_unsampled_mutant(tree):
    assert dm.orphaned(CASE, entry(False), note()) == [ID]
    put(record(tree))
    assert dm.orphaned(CASE, entry(False), note()) == []
    s = dm.summary(CASE, entry(False), note())
    assert s["l5"] and s["outside_kills"] == [f"{ID} ({TEST})"]
    assert (s["killed"], s["survived"]) == (1, 0)  # (not in the sample: the sample's counts do not move)
    assert TEST in dm.describe(s)


def test_a_current_record_kills_a_sampled_survivor_without_rewriting_the_run(tree):
    put(record(tree))
    run = entry(True)
    s = dm.summary(CASE, run, note())
    assert (s["killed"], s["survived"], s["unaccounted"], s["l5"]) == (2, 0, 0, True)
    assert run == entry(True)


def test_a_stated_equivalent_the_record_kills_is_refuted(tree):
    put(record(tree))
    assert dm.refuted(CASE, entry(False), note("equivalent")) == [ID]


@pytest.mark.parametrize(
    "moved",
    ["test", "case", "corpus", "port", "port_moved", "unregistered", "other edit", "missing field", "not a mutant"],
)
def test_a_record_that_no_longer_matches_counts_nothing(tree, monkeypatch, moved):
    put(record(tree))
    run = entry(True)
    if moved == "test":
        (tree.root / TEST).write_text(SOURCE + "# edited\n", encoding="utf-8")
    elif moved in ("case", "corpus"):
        tree.now[moved]["sha256"] = "2"
    elif moved == "port":
        run["inputs"]["port"] = "port-2"
    elif moved == "port_moved":
        run["port_moved"] = True
    elif moved == "unregistered":
        monkeypatch.setattr(dm, "OUTSIDE_PROOFS", {})
    elif moved == "other edit":
        put(record(tree, after='x = "9    ";'))
    elif moved == "missing field":
        put({k: v for k, v in record(tree).items() if k != "passed"})
    else:
        run["every"] = "bbbbbbbbbb"
    assert dm.apply_outside(CASE, run) == run
    assert not dm.summary(CASE, run, note())["l5"]
    _, warnings = dm.check({CASE: run}, note(), tracked=False)
    assert any("does not count now" in w for w in warnings)


@pytest.mark.parametrize("body", ["{", "[]", '{"format": "other", "kills": [1]}'])
def test_an_unreadable_record_file_counts_nothing_and_is_a_problem(tree, body):
    dm.OUTSIDE.mkdir(parents=True)
    (dm.OUTSIDE / f"{CASE}.json").write_text(body, encoding="utf-8")
    assert dm.apply_outside(CASE, entry(True)) == entry(True)
    problems, _ = dm.check({}, {}, tracked=False)
    assert any(CASE in p for p in problems)


def test_check_keeps_the_note_behind_a_current_record(tree):
    put(record(tree))
    for run in (entry(True), entry(False)):
        assert dm.check({CASE: run}, note(), tracked=False) == ([], [])


def test_the_gap_report_reads_the_record_too(tree, tmp_path):
    for name, body in (("survivors", {"case": CASE, "survivors": note()[CASE]}), ("runs", {"entry": entry(False)})):
        (tmp_path / name).mkdir()
        (tmp_path / name / f"{CASE}.json").write_text(json.dumps(body), encoding="utf-8")

    def bucket():
        row = l5_gap_report.collect(tmp_path / "survivors", tmp_path / "runs", measured=lambda case: {})[0]
        return (row["killed"], row["orphaned"])

    assert bucket() == (0, 1)
    put(record(tree))
    assert bucket() == (1, 0)


# ---- the subcommand --------------------------------------------------------------------------------------------------
def run_outside(tree, monkeypatch, *, after=AFTER, outcomes=("", ""), rc=0, during=None) -> int:
    """`outside` with the translation and the pytest run faked: `outcomes` is one junit child tag per test."""

    def fake_translate(cases, work, jobs):
        (work / "det" / CASE / "port").mkdir(parents=True, exist_ok=True)
        return work / "det"

    def fake_pytest(argv, **kw):
        assert kw["env"]["BIG"] == "1"
        xml = "".join(f'<testcase name="t{i}">{f"<{o}/>" if o else ""}</testcase>' for i, o in enumerate(outcomes))
        Path(argv[-1].partition("=")[2]).write_text(f"<testsuites>{xml}</testsuites>", encoding="utf-8")
        if during:
            during()
        return SimpleNamespace(returncode=rc)

    mutant = SimpleNamespace(id=ID, op="LIT", line=3, before=BEFORE, after=after)
    monkeypatch.setattr(dm, "_run_translate", fake_translate)
    monkeypatch.setattr(mutation, "all_mutants", lambda *a: [mutant])
    monkeypatch.setattr(dm, "case_kind", lambda case: "batch")
    monkeypatch.setattr(dm, "scope_filter", lambda *a: lambda ms: ms)
    monkeypatch.setattr(dm, "port_sha", lambda port: "port-1")
    monkeypatch.setattr(dm, "runtime_sha", lambda port: "rt-1")
    monkeypatch.setattr(dm.subprocess, "run", fake_pytest)
    monkeypatch.setattr(evidence, "harness_commit", lambda: "c0ffee")
    (tree.root / "work").mkdir(exist_ok=True)
    return dm.outside(CASE, ID, TEST, tree.root / "work")


def test_a_passing_run_is_recorded_and_counts(tree, monkeypatch):
    assert run_outside(tree, monkeypatch) == 0
    (r,) = dm.outside_records(CASE)
    assert (r["passed"], r["test_sha"]) == (["t0", "t1"], dm._digest(tree.root / TEST))
    assert dm.apply_outside(CASE, entry(False))["outside_killed"] == [ID]


@pytest.mark.parametrize(
    "bad",
    [
        {"after": 'x = "9    ";'},
        {"outcomes": ("", "skipped")},
        {"outcomes": ("failure", "")},
        {"outcomes": ("",)},
        {"rc": 1},
        {"during": "test"},
        {"during": "case"},
    ],
)
def test_nothing_is_recorded_unless_the_run_proves_it(tree, monkeypatch, bad):
    if bad.get("during") == "test":
        bad = {"during": lambda: (tree.root / TEST).write_text(SOURCE + "# edited\n", encoding="utf-8")}
    elif bad.get("during") == "case":
        bad = {"during": lambda: tree.now["case"].update(sha256="2")}
    assert run_outside(tree, monkeypatch, **bad) == 1
    assert not dm.OUTSIDE.exists()


def test_the_command_line_reaches_the_subcommand(tree, monkeypatch):
    seen = []
    monkeypatch.setattr(dm, "outside", lambda *a: seen.append(a) or 7)
    proof = next(iter(dm.OUTSIDE_PROOFS))
    assert dm.main(["outside", "case", ID, "--test", proof, "--work", "w"]) == 7
    assert seen == [("case", ID, proof, Path("w"))]


def test_every_registered_proof_names_a_case():
    for test, (case, variable, expected) in dm.OUTSIDE_PROOFS.items():
        assert test.startswith("tests/") and (dm.CASES / case / "case.json").is_file() and variable and expected
