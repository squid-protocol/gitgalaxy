"""The stale-proof check of the readable Java targets: what goes stale, what a pull request answers for, the one issue."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import java_cleanup as jc  # noqa: E402
import java_target_proofs as jp


class Estate:
    """Target `view` on the shared classes `lib`, with the case `view`."""

    def __init__(self, root: Path) -> None:
        self.targets = root / "java_targets"
        self.cases = root / "equivalence"
        self.target = self.targets / "view"
        self.clean = self.target / "port"
        self.shared = [self.targets / "lib" / "port"]
        self.java("view", "class A {}")
        self.java("lib", "class L {}")
        (self.targets / "lib" / jp.RECORD).write_text('{"not_a_target": "shared classes"}', encoding="utf-8")
        self.case("view", scenarios=[1])

    def java(self, name: str, text: str) -> None:
        f = self.targets / name / "port" / "a" / "A.java"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def case(self, name: str, **fields: object) -> None:
        f = self.cases / name / "case.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"corpus": "e", "program_source": "P.cbl", "notes": "n", **fields}), encoding="utf-8")

    def prove(self, proved: bool = True) -> None:
        entry = jp.before("view", self.clean, self.shared)
        jp.write("view", self.clean, entry, proved, "PROVED (1 run)")

    def stale(self) -> dict[str, list[str]]:
        return {n: [p["text"] for p in ps] for n, ps in jp.stale().items()}


@pytest.fixture
def tree(tmp_path, monkeypatch):
    estate = Estate(tmp_path)
    monkeypatch.setattr(jp, "TARGETS", estate.targets)
    monkeypatch.setattr(jp, "CASES", estate.cases)
    return estate


def test_a_target_without_a_record_is_named_and_a_proof_clears_it(tree):
    assert tree.stale() == {"view": ["no proof is recorded"]}
    tree.prove()
    assert tree.stale() == {}


def test_a_case_that_grew_is_stale_and_a_reworded_note_is_not(tree):
    tree.prove()
    tree.case("view", scenarios=[1], notes="reworded")
    assert tree.stale() == {}
    tree.case("view", scenarios=[1, 2])
    assert "the case changed" in tree.stale()["view"][0]


def test_a_changed_data_file_of_the_case_counts_and_its_licence_does_not(tree):
    (tree.cases / "view" / "acct.txt").write_text("1", encoding="utf-8")
    tree.prove()
    (tree.cases / "view" / "LICENSE").write_text("x", encoding="utf-8")
    assert tree.stale() == {}
    (tree.cases / "view" / "acct.txt").write_text("2", encoding="utf-8")
    assert "the case changed" in tree.stale()["view"][0]


def test_renewed_evidence_of_the_case_does_not_make_a_target_stale(tree):
    """evidence.json is what a run of the rule-based port wrote (#12727: renewing it flagged three targets just proved)."""
    (tree.cases / "view" / "evidence.json").write_text('{"at": "2026-12-30"}', encoding="utf-8")
    tree.prove()
    (tree.cases / "view" / "evidence.json").write_text('{"at": "2026-12-31"}', encoding="utf-8")
    assert tree.stale() == {}


@pytest.mark.parametrize("edited", ["view", "lib"])
def test_java_of_the_target_or_of_its_shared_classes_makes_it_stale(tree, edited):
    tree.prove()
    tree.java(edited, "class Changed {}")
    assert "the Java changed" in tree.stale()["view"][0]


def test_a_new_case_of_the_same_program_is_named_until_proved_or_skipped(tree):
    tree.prove()
    tree.case("view-linked")
    tree.case("other", program_source="Q.cbl")
    assert tree.stale() == {"view": ["`view-linked` runs the same program and was never proved"]}
    record = jp.load(tree.target)
    (tree.target / jp.RECORD).write_text(json.dumps({**record, "skipped": {"view-linked": "why"}}), encoding="utf-8")
    assert tree.stale() == {}


def test_two_cases_with_a_driver_of_their_own_are_not_the_same_program(tree):
    tree.case("view", program_source="@case/DRIVER.cbl")
    tree.case("other", program_source="@case/DRIVER.cbl")
    tree.prove()
    assert tree.stale() == {}


def test_a_failed_proof_drops_the_recorded_one(tree):
    tree.prove()
    tree.prove(proved=False)
    assert tree.stale() == {"view": ["no proof is recorded"]}


def test_an_edit_while_the_proof_runs_leaves_it_stale(tree):
    entry = jp.before("view", tree.clean, tree.shared)
    tree.java("view", "class Edited {}")
    jp.write("view", tree.clean, entry, True, "PROVED (1 run)")
    assert "the Java changed" in tree.stale()["view"][0]


def test_only_a_full_run_of_a_committed_target_is_recorded(tree, tmp_path):
    ok = (tree.clean, tree.shared, "all", False)
    assert jp.recordable(*ok) == ""
    assert "partial" in jp.recordable(tree.clean, tree.shared, "first", False)
    assert "partial" in jp.recordable(tree.clean, tree.shared, "all", True)
    assert "is not" in jp.recordable(tmp_path, [], "all", False)
    assert "is not" in jp.recordable(tree.clean, [tmp_path], "all", False)


def test_a_pull_request_answers_for_its_java_and_is_only_told_about_cases(tree):
    tree.prove()
    tree.case("view", scenarios=[1, 2])
    found = jp.stale()

    def of(path):
        return tuple(len(x) for x in jp.split(found, [path]))

    assert of("tests/java_targets/view/port/a/A.java") == (1, 0)
    assert of("tests/java_targets/lib/port/a/A.java") == (1, 0)
    assert of("tests/java_targets/view/proof.json") == (1, 0)
    assert of("tests/equivalence/view/case.json") == (0, 1)
    assert of("docs/x.md") == (0, 0)


def test_the_issue_is_opened_rewritten_and_closed_once(tree):
    found = jp.stale()
    created = jp.decide(found, None)
    assert created["op"] == "create" and "`view`" in created["body"]
    assert jp.decide(found, {"number": 7, "body": created["body"]}) is None
    assert jp.decide(found, {"number": 7, "body": "old"})["op"] == "update"
    assert jp.decide({}, {"number": 7, "body": "old"}) == {"op": "close", "number": 7}
    assert jp.decide({}, None) is None


@pytest.mark.parametrize(
    ("det_file", "said", "recorded"),
    [("a/A.java", "recorded in view/proof.json", True), ("a/Other.java", "not recorded", False)],
)
def test_prove_records_the_target_only_when_it_replaced_something(
    tree, tmp_path, monkeypatch, capsys, det_file, said, recorded
):
    """A case proved with another program's target passes too: the rule-based Java answers for it."""
    det = tmp_path / "det"
    (det / det_file).parent.mkdir(parents=True)
    (det / det_file).write_text("class Det {}", encoding="utf-8")
    monkeypatch.setattr(jc, "_det_port", lambda case, work: det)

    def harness(cmd, **kwargs):
        keep = Path(cmd[cmd.index("--keep") + 1])
        keep.mkdir(parents=True)
        (keep / "report.json").write_text(json.dumps({"proven": True, "runs": 1}), encoding="utf-8")
        return jc.subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(jc.subprocess, "run", harness)
    args = ["prove", "view", "--clean", str(tree.clean), "--work", str(tmp_path / "w"), "--record"]
    assert jc.main(args) == 0
    assert said in capsys.readouterr().out
    assert (tree.target / jp.RECORD).is_file() is recorded
