"""survivor_attack (#4628): attacking a survivor before excusing it, and `det_mutation.py state` refusing a verdict with
no attack behind it. No proof, translator or corpus."""

import base64
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import det_mutation as dm
import survivor_attack as sa

PORT = """\
public class XService {
    private static final byte[] IMAGE_USED = new byte[1];
    private static final byte[] IMAGE_UNUSED = new byte[2];
    public void runTask(CicsTask task) {
        step(IMAGE_USED);
    }
    public void handleLink(CicsTask task, byte[] area) {
        linked(area);
    }
    private void step(byte[] b) {
        leaf();
    }
    private void leaf() {
        int x = 1;
    }
    private void linked(byte[] area) {
        int y = 2;
    }
    private void condition(String name) {
        paragraph(1);
    }
    private void paragraph(int n) {
        int z = 3;
    }
}
"""
S1 = {"id": "aaaa000001", "op": "CON", "file": "service/X.java", "line": 10, "before": "x = 0;", "after": "x = 1;"}


def test_dead_code_is_dead_from_every_entry_point_not_from_the_tests():
    live = sa.live_methods(PORT)
    assert {"runTask", "step", "leaf"} <= live
    # a public overload no test calls is still an entry of the program, so it is live
    assert {"handleLink", "linked"} <= live
    # and what no entry reaches is dead, through a chain
    assert not {"condition", "paragraph"} & live


def test_a_runtime_class_call_does_not_keep_a_method_alive():
    text = PORT.replace("        int x = 1;\n", "        Cobol.condition(1);\n        task.paragraph(2);\n")
    live = sa.live_methods(text)
    assert "condition" not in live  # Cobol.condition is the runtime's
    assert "paragraph" in live  # task.paragraph could be ours: an unsure call keeps it live


def test_the_port_settles_only_what_its_text_shows():
    assert sa.port_fact(PORT, {"line": 23, "before": "int z = 3;"})["result"] == "no-entry-path"
    assert sa.port_fact(PORT, {"line": 17, "before": "int y = 2;"}) is None
    unused = "    private static final byte[] IMAGE_UNUSED = new byte[2];"
    assert sa.port_fact(PORT, {"line": 3, "before": unused})["result"] == "constant-unused"
    used = "    private static final byte[] IMAGE_USED = new byte[1];"
    assert sa.port_fact(PORT, {"line": 2, "before": used}) is None


@pytest.mark.parametrize("line, before", [
    (22, "int z = 3;"),  # the port moved the line down
    (24, "int z = 3;"),  # and up
    (23, "int z = 4;"),  # edited in place
    (0, "}"),
    (99, "int z = 3;"),
    (23, ""),
])  # fmt: skip
def test_a_moved_port_line_settles_nothing_11660(line, before):
    assert sa.port_fact(PORT, {"line": line, "before": before}) is None


def test_indentation_alone_does_not_move_a_line_11660():
    assert sa.port_fact(PORT, {"line": 23, "before": "\t  int z = 3;  "})["result"] == "no-entry-path"


def test_settle_skips_a_survivor_whose_own_line_moved_onto_an_identical_one_11660(tmp_path, monkeypatch):
    text = "public class X {\n    void a() {\n        x = 1;\n        x = 1;\n    }\n}\n"
    port = tmp_path / "det" / "c1" / "port"
    port.mkdir(parents=True)
    (port / "A.java").write_text(text, encoding="utf-8")
    (tmp_path / "c1").mkdir()
    (tmp_path / "c1" / "case.json").write_text('{"kind": "cics"}', encoding="utf-8")
    monkeypatch.setattr(sa.dm, "CASES", tmp_path)
    monkeypatch.setattr(sa, "det_port", lambda c, w: port)
    monkeypatch.setattr(sa.dm, "stated", lambda c: {})
    monkeypatch.setattr(sa, "port_fact", lambda t, s, k=None: {"result": "inert-image", "fact": "f"})
    own = {line: mid for mid, line in sa.moved_lines("A.java", text).items() if line in (3, 4)}
    survivors = [
        {"id": own[3], "file": "A.java", "line": 3, "before": "x = 1;"},
        {"id": own[4], "file": "A.java", "line": 3, "before": "x = 1;"},  # its line is 4 now: 3 is its twin
    ]
    assert list(sa.settle("c1", tmp_path, survivors)[0]) == [own[3]]


_SOLVER_FIELD = "f1_A = Field.alphanumeric(s_REC, 0, 1);"
_SOLVER_GLUE = "Cobol.putText(Field.alphanumeric(s_REC, 0, 1), f1_A, CS);"
_SOLVER_LINES = {"unread": _SOLVER_FIELD, "unobservable": _SOLVER_FIELD, "glue": _SOLVER_GLUE}


def _solver_case(tmp_path, monkeypatch, path, body):
    """A `call` case whose port has `body` in one method, with the solver's answers faked. Returns the port's text and
    the list of the solver passes settle() asked for."""
    text = "public class X {\n    private void pack_REC() {\n" + body + "    }\n}\n"
    port = tmp_path / "det" / "c1" / "port"
    port.mkdir(parents=True)
    (port / "A.java").write_text(text, encoding="utf-8")
    (tmp_path / "c1").mkdir()
    (tmp_path / "c1" / "case.json").write_text('{"kind": "cics"}', encoding="utf-8")
    asked = []

    class Obs:
        def judge(self, before, after):
            return "dead window"

    monkeypatch.setattr(sa.dm, "CASES", tmp_path)
    monkeypatch.setattr(sa.dm, "stated", lambda c: {})
    monkeypatch.setattr(sa, "det_port", lambda c, w: port)
    monkeypatch.setattr(sa, "port_fact", lambda t, s, k=None: None)
    unread = set() if path == "unobservable" else {("REC", "A"), ("REC", "REC")}
    monkeypatch.setattr(sa, "solver_unread", lambda c, w: asked.append("unread") or unread)
    monkeypatch.setattr(sa, "solver_observability", lambda c, w: asked.append("obs") or Obs())
    return text, asked


@pytest.mark.parametrize("path", sorted(_SOLVER_LINES))
@pytest.mark.parametrize("line, before, holds", [
    (3, "  {0}", True),  # indentation alone does not move a line
    (2, "{0}", False),  # the port moved the line down
    (4, "{0}", False),  # and up
    (3, "{0} // was", False),  # edited in place
    (99, "{0}", False),
    (0, "{0}", False),
])  # fmt: skip
def test_the_solver_settles_only_a_line_the_port_still_has_11660(tmp_path, monkeypatch, path, line, before, holds):
    code = _SOLVER_LINES[path]
    _, asked = _solver_case(tmp_path, monkeypatch, path, f"        {code}\n")
    survivor = {"id": "m1", "file": "A.java", "line": line, "before": before.format(code), "after": "x"}
    settled = sa.settle("c1", tmp_path, [survivor])[0]
    assert list(settled) == (["m1"] if holds else [])
    assert bool(asked) is holds  # an all-stale case builds no solver walk
    if holds:
        assert settled["m1"]["result"] == ("solver-unobservable" if path == "unobservable" else "solver-unread")


@pytest.mark.parametrize("path", sorted(_SOLVER_LINES))
def test_the_solver_skips_a_survivor_whose_own_line_moved_onto_an_identical_one_11660(tmp_path, monkeypatch, path):
    code = _SOLVER_LINES[path]
    text, _ = _solver_case(tmp_path, monkeypatch, path, f"        {code}\n" * 2)
    own = {line: mid for mid, line in sa.moved_lines("A.java", text).items() if line in (3, 4)}
    survivors = [
        {"id": own[3], "file": "A.java", "line": 3, "before": code, "after": "x"},
        {"id": own[4], "file": "A.java", "line": 3, "before": code, "after": "x"},  # its line is 4 now: 3 is its twin
    ]
    assert list(sa.settle("c1", tmp_path, survivors)[0]) == [own[3]]


@pytest.mark.parametrize("reason", [
    "handleLink(request, byte[] area) overload is never called by the equivalence test runner",
    "ca instanceof byte[] branch is unreachable because the harness passes a DTO, never raw byte[]",
    "the case has no scenario with a COMMAREA longer than the layout, so this stays unrun",
    "no scenario reaches this statement in the committed case for this program",
])  # fmt: skip
def test_unreachable_cannot_rest_on_what_the_tests_do(reason):
    assert any("about the program" in p for p in dm.reason_problems("unreachable", reason))


def test_a_reason_about_the_program_passes():
    reason = "p15 always throws Goback on its last line and no statement jumps to p16, so p16 never runs"
    assert dm.reason_problems("unreachable", reason) == []
    assert dm.reason_problems("equivalent", "WS-JUNK is never read: only its length bounds one copy") == []
    assert any("shorter" in p for p in dm.reason_problems("equivalent", "dead"))


def test_gaps_need_no_defence():
    assert dm.reason_problems("case-gap", "no scenario") == []
    assert dm.attempt_problems("case-gap", []) == []


def test_an_accounted_verdict_needs_an_attack_and_a_kill_wins():
    assert "no attack" in dm.attempt_problems("equivalent", [])[0]
    assert "no attack" in dm.attempt_problems("equivalent", [{"result": "refused"}, {"result": "stillborn"}])[0]
    assert dm.attempt_problems("equivalent", [{"result": "survived"}]) == []
    assert dm.attempt_problems("unreachable", [{"result": "no-entry-path"}]) == []
    assert "killed" in dm.attempt_problems("equivalent", [{"result": "survived"}, {"result": "killed"}])[0]
    assert "COBOL" in dm.attempt_problems("equivalent", [{"result": "survived"}, {"result": "port-differs"}])[0]


@pytest.mark.parametrize("base, mutant, want", [
    ({"verdict": "proven"}, {"verdict": "refuted"}, "killed"),
    ({"verdict": "proven"}, {"verdict": "timeout"}, "killed"),
    ({"verdict": "proven"}, {"verdict": "proven"}, "survived"),
    ({"verdict": "proven"}, {"verdict": "error"}, "refused"),
    ({"verdict": "refuted"}, {"verdict": "proven"}, "port-differs"),
    ({"verdict": "error"}, {"verdict": "proven"}, "refused"),
    ({"verdict": "timeout"}, {"verdict": "refuted"}, "refused"),
    ({"verdict": "refuted", "report": {"refused": {"X": "not modelled"}}}, {"verdict": "error"}, "refused"),
    # the committed port not compiling is the box (a JDK 21 shell), not a finding; a crash on the new input is one
    ({"verdict": "refuted", "report": {"java_failed": True, "feedback": "maven-compiler-plugin: error: release "
                                       "version 17 not supported"}}, {"verdict": "error"}, "refused"),
    ({"verdict": "refuted", "report": {"java_failed": True, "feedback": "java.lang.ArithmeticException at p3"}},
     {"verdict": "error"}, "port-differs"),
])  # fmt: skip
def test_the_attack_result(base, mutant, want):
    assert sa.judge(base, mutant) == want


def _outs(**fired):
    return {"outputs": {n: ({"fired": f} if f is not None else {}) for n, f in fired.items()}}


@pytest.mark.parametrize("report, want", [
    # an injected fault no side reached: no information, with or without a COMMAREA scenario beside it
    (_outs(with_ca={"cobol": [], "java": []}), "refused"),
    (_outs(no_ca={"cobol": [], "java": []}), "refused"),
    (_outs(a=None, b={"cobol": [], "java": []}), "refused"),
    # fired on both sides, the port differs elsewhere: a finding
    (_outs(a={"cobol": ["EXEC READ"], "java": ["EXEC READ"]}), "port-differs"),
    # fired on one side only: a finding
    (_outs(a={"cobol": ["EXEC READ"], "java": []}), "port-differs"),
    (_outs(a={"cobol": [], "java": ["EXEC READ"]}), "port-differs"),
    # no faults planned at all
    (_outs(a=None), "port-differs"),
    ({}, "port-differs"),
    # a batch fault run
    ({"faults": [{"name": "f", "fired": {"cobol": [], "java": []}}]}, "refused"),
    ({"faults": [{"name": "f", "fired": {"cobol": ["x"], "java": ["x"]}}]}, "port-differs"),
])  # fmt: skip
def test_an_unfired_fault_is_a_refusal_not_a_port_difference(report, want):
    for mutant in ({"verdict": "proven"}, {"verdict": "refuted"}):
        assert sa.judge({"verdict": "refuted", "report": report}, mutant) == want
    assert sa.judge({"verdict": "proven", "report": report}, {"verdict": "proven"}) == "survived"


def test_the_likeliest_wrong_verdicts_rank_first():
    plain = {"id": "b", "op": "CON", "before": "x = 0;", "verdict": "equivalent", "reason": "x" * 50, "tried": ["a"]}
    excuse = {**plain, "id": "a", "verdict": "unreachable", "reason": "never called by the test runner at all, ever"}
    resp = {**plain, "id": "c", "op": "DEL", "before": "ws.resp = run.respond();"}
    gap = {**plain, "id": "d", "verdict": "case-gap"}
    rows = sa.ranked({"z": [plain, excuse, resp, gap]})
    assert [r["id"] for r in rows] == ["a", "c"]


def test_attempts_accumulate(tmp_path):
    sa.add_attempts(tmp_path, {"m": {"result": "refused"}})
    sa.add_attempts(tmp_path, {"m": {"result": "survived"}, "n": {"result": "killed"}})
    assert [a["result"] for a in sa.load_attempts(tmp_path)["m"]] == ["refused", "survived"]
    assert json.loads((tmp_path / "attempts.json").read_text())["n"] == [{"result": "killed"}]


def _state_setup(monkeypatch, tmp_path):
    entry = {"survived": [S1], "counts": {"killed": 1, "survived": 1}, "inputs": {}, "program": "X", "chosen": 2,
             "mutants": 2, "seed": 0}  # fmt: skip
    monkeypatch.setattr(dm, "load", lambda path=dm.LEDGER, **_: {"cbsa-abndproc": entry})
    written = {}
    monkeypatch.setattr(dm, "write_survivors", lambda case, entries, path=dm.SURVIVORS: written.update({case: entries}))
    monkeypatch.setattr(dm, "load_survivors", lambda path=dm.SURVIVORS, **_: {})
    monkeypatch.setattr(dm, "write", lambda *a, **k: None)
    monkeypatch.setattr(dm, "stated", lambda case, survivors=None: {})
    return written


def test_state_refuses_a_verdict_with_no_attack(monkeypatch, tmp_path):
    written = _state_setup(monkeypatch, tmp_path)
    triage = {S1["id"]: {"verdict": "equivalent", "reason": "x is overwritten by the next MOVE before any read of it"}}
    with pytest.raises(SystemExit, match="no attack on record"):
        dm.state("cbsa-abndproc", triage)
    assert not written


def test_state_keeps_what_was_tried(monkeypatch, tmp_path):
    written = _state_setup(monkeypatch, tmp_path)
    triage = {S1["id"]: {"verdict": "equivalent", "reason": "x is overwritten by the next MOVE before any read of it"}}
    dm.state("cbsa-abndproc", triage, {S1["id"]: [{"result": "survived", "inputs": ["long-body", "empty"]}]})
    assert written["cbsa-abndproc"][0]["tried"] == ["empty", "long-body"]


def test_state_by_machine_writes_beside_the_runs_and_not_into_the_notes(monkeypatch, tmp_path):
    written = _state_setup(monkeypatch, tmp_path)
    paths = []
    monkeypatch.setattr(dm, "load_auto", lambda *a: {})
    monkeypatch.setattr(dm, "write_survivors", lambda case, entries, path=dm.SURVIVORS: paths.append(path))
    triage = {S1["id"]: {"verdict": "equivalent", "reason": "x is overwritten by the next MOVE before any read of it"}}
    dm.state("cbsa-abndproc", triage, {S1["id"]: [{"result": "survived", "inputs": ["long-body"]}]}, machine=True)
    assert paths == [dm.AUTO] and not written


def test_state_takes_a_gap_without_an_attack(monkeypatch, tmp_path):
    written = _state_setup(monkeypatch, tmp_path)
    dm.state("cbsa-abndproc", {S1["id"]: {"verdict": "case-gap", "reason": "a longer COMMAREA would kill it"}})
    assert written["cbsa-abndproc"][0]["verdict"] == "case-gap"
    assert "tried" not in written["cbsa-abndproc"][0]


def test_a_new_verdict_needs_its_attack_but_a_carried_one_does_not():
    old = {"id": "a", "before": "x", "after": "y", "verdict": "equivalent"}
    assert dm.regressions("c", None, [{**old, "id": "b"}], [old]) == []  # the same mutant, a new id
    new = {"id": "n", "before": "p", "after": "q", "verdict": "unreachable"}
    assert "1 new verdicts" in dm.regressions("c", None, [old, new], [old])[0]
    assert dm.regressions("c", None, [old, {**new, "tried": ["long-body"]}], [old]) == []
    assert dm.regressions("c", None, [old, {**new, "verdict": "case-gap"}], [old]) == []


# ---- what the COBOL settles (branch_solver.py, #4175): the verdicts are data here, no z3 ----------------------------
VERDICTS = {
    "POPULATE-TIME-DATE": "confirmed",
    "PTD010": "confirmed",
    "GET-ME-OUT-OF-HERE": "witness",
    "A010": "witness",
}


def test_a_reason_names_paragraphs_as_whole_words_in_a_negated_clause():
    reason = "POPULATE-TIME-DATE is never PERFORMed (PTD010 neither): the program runs A010 -> GET-ME-OUT-OF-HERE"
    assert sa.named_paragraphs(reason, VERDICTS) == ["POPULATE-TIME-DATE"]
    assert sa.named_paragraphs("PTD010 is not reached either", VERDICTS) == ["PTD010"]
    assert sa.named_paragraphs("POPULATE-TIME-DATE-X is not PERFORMed", VERDICTS) == []
    assert sa.named_paragraphs("used only where no paragraph PERFORMs it (the flow is A010)", VERDICTS) == []


def test_the_solver_settles_an_unreachable_paragraph_and_questions_an_entered_one():
    never = {"verdict": "unreachable", "reason": "POPULATE-TIME-DATE is never PERFORMed: it follows GET-ME-OUT-OF-HERE"}
    assert sa.solver_fact(never, VERDICTS)["result"] == "solver-unreachable"
    wrong = {"verdict": "unreachable", "reason": "GET-ME-OUT-OF-HERE is never reached"}
    assert sa.solver_fact(wrong, VERDICTS)["result"] == "solver-entered"
    assert sa.solver_fact({"verdict": "equivalent", "reason": never["reason"]}, VERDICTS) is None
    assert sa.solver_fact({"verdict": "unreachable", "reason": "no paragraph named here"}, VERDICTS) is None


def test_state_takes_a_solver_settlement_but_not_a_solver_question():
    assert dm.attempt_problems("unreachable", [{"result": "solver-unreachable"}]) == []
    assert "no attack" in dm.attempt_problems("unreachable", [{"result": "solver-entered"}])[0]


# ---- Field declarations no reachable statement uses (branch_solver.py fields, #4175) ----------------------------------
def test_a_field_declaration_names_its_item_and_record():
    assert sa.field_of("private final Field f84_WS_U_TIME = Field.packed(s_WS_U_TIME, 0, 15, 0, true);") == (
        "WS-U-TIME",
        "WS-U-TIME",
    )
    assert sa.field_of("private final Field f69_TITLE01L = Field.binary(s_COADM1AI, 23, 4, 0, true, false);") == (
        "TITLE01L",
        "COADM1AI",
    )
    assert sa.field_of("if (task.exactCommarea()) {") is None


def test_an_unread_item_settles_its_field_mutants_only():
    unread = {("COADM1AI", "TITLE01L")}
    hit = {"before": "private final Field f69_TITLE01L = Field.binary(s_COADM1AI, 23, 4, 0, true, false);"}
    other = {"before": "private final Field f70_TITLE02L = Field.binary(s_COADM1AI, 27, 4, 0, true, false);"}
    assert sa.unread_fact(hit, unread)["result"] == "solver-unread"
    assert sa.unread_fact(other, unread) is None
    assert dm.attempt_problems("equivalent", [{"result": "solver-unread"}]) == []


def test_the_solver_finds_an_item_no_reachable_statement_uses(tmp_path):
    pytest.importorskip("z3")
    pytest.importorskip("tree_sitter_language_pack")
    import branch_solver as bs

    src = tmp_path / "T.cbl"
    src.write_text(
        "\n".join(
            [
                "       IDENTIFICATION DIVISION.",
                "       PROGRAM-ID. T.",
                "       DATA DIVISION.",
                "       WORKING-STORAGE SECTION.",
                "       01 W-USED PIC X VALUE 'A'.",
                "       01 W-DEAD PIC X VALUE 'B'.",
                "       01 W-NEVER PIC X VALUE 'C'.",
                "       PROCEDURE DIVISION.",
                "       A000.",
                "           DISPLAY W-USED",
                "           GOBACK.",
                "       B000.",
                "           DISPLAY W-DEAD.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    got = bs.unread_items(bs.load_program(src, []), {})
    assert {x["item"] for x in got["unread"]} == {"W-DEAD", "W-NEVER"}


def test_dfhaid_counts_as_used_by_the_runtime():
    import branch_solver as bs

    assert "DFHAID" in bs.RUNTIME_RECORDS and "DFHEIBLK" in bs.RUNTIME_RECORDS


def test_try_takes_a_sibling_base_and_refuses_another_corpus(monkeypatch, tmp_path):
    import equivalence as eq

    cases = {"c": {"corpus": "x", "kind": "cics"}, "c-linked": {"corpus": "x", "kind": "cics", "linked": True},
             "other": {"corpus": "y", "kind": "cics"}}  # fmt: skip
    monkeypatch.setattr(eq, "load_case", lambda n: cases[n])
    inputs = tmp_path / "i.json"
    inputs.write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit, match="not a sibling"):
        sa.attack("c", ["x"], inputs, tmp_path, 1, 1, "other")


# ---- batch `try` (owner 2026-11-07: CBSTM03A, PAUDBLOD, PAUDBUNL, COBSWAIT had no attack at all) ------------------
LAYOUT = [{"name": "ACCT", "pic": "9(5)", "usage": None, "offset": 0, "bytes": 5},
          {"name": "NAME", "pic": "X(5)", "usage": None, "offset": 5, "bytes": 5}]  # fmt: skip


def _batch_case(tmp_path, monkeypatch):
    import strengthen as st

    (tmp_path / "in.txt").write_text("00001ALICE\n00002BOB\n", encoding="latin-1")
    monkeypatch.setattr(st, "input_layout", lambda case, corpus, dd: LAYOUT if dd == "IN" else None)
    return {"name": "b", "program": "P", "sysin": "OLD", "parm": None,
            "datasets": {"IN": {"input": "in.txt", "reclen": 10, "organization": "indexed",
                                "keys": [{"offset": 0, "length": 5}]},
                         "GEN": {"input": "@generate", "reclen": 10,
                                 "generate": {"records": 3, "fields": {"A": {"values": [1]}, "B": {"values": [2]}}}},
                         "OUT": {"organization": "sequential", "reclen": 10, "compare": True}},
            "faults": [{"name": "old", "plan": [{"dd": "IN", "op": "OPEN", "nth": 1, "status": "30"}]}]}  # fmt: skip


def test_a_batch_trial_is_the_committed_step_with_the_inputs_changes(tmp_path, monkeypatch):
    case = _batch_case(tmp_path, monkeypatch)
    trial = sa.batch_trial(case, tmp_path, [
        {"name": "high-acct", "dataset": "IN", "based_on": 1, "set": {"ACCT": 99999}},
        {"name": "gen-zero", "generate": {"GEN": {"fields": {"A": {"values": [0]}}, "records": 5}}},
        {"name": "sysin-blank", "sysin": ""},
        {"name": "out-write", "fault": {"plan": [{"dd": "OUT", "op": "WRITE", "nth": 1, "status": "34"}]}},
    ], tmp_path / "work")  # fmt: skip
    lines = Path(trial["datasets"]["IN"]["input"]).read_text(encoding="latin-1").split()
    assert lines == ["00001ALICE", "00002BOB", "99999ALICE"]  # the committed records stay, the new one is appended
    assert trial["datasets"]["GEN"]["generate"] == {
        "records": 5,
        "fields": {"A": {"values": [0]}, "B": {"values": [2]}},
    }
    assert trial["sysin"] == "" and trial["parm"] is None
    assert [f["name"] for f in trial["faults"]] == ["out-write"]  # only the proposed fault runs
    assert case["sysin"] == "OLD" and case["datasets"]["GEN"]["generate"]["records"] == 3  # the case is untouched


@pytest.mark.parametrize("inputs, why", [
    ([], "at least one input"),
    ([{"name": "Bad Name", "sysin": ""}], "kebab-case"),
    ([{"name": "a", "sysin": "", "parm": ""}], "exactly one of"),
    ([{"name": "a", "sysin": ""}, {"name": "a", "parm": ""}], "named twice"),
    ([{"name": "a", "sysin": ""}, {"name": "b", "sysin": "x"}], "one `sysin` per try"),
    ([{"name": "a", "generate": {"IN": {"fields": {}}}}], "not a `@generate` dataset"),
    ([{"name": "a", "generate": {"GEN": {"seed": 1}}}], "only `fields` and `records`"),
    ([{"name": "a", "fault": {"plan": []}}], "`fault` is"),
    ([{"name": "a", "dataset": "IN", "based_on": 1, "set": {"ACCT": 1}}], "already a record's"),
    ([{"name": "a", "dataset": "IN", "based_on": 1, "set": {"ACCT": 7}},
      {"name": "b", "dataset": "IN", "based_on": 2, "set": {"ACCT": 7}}], "same key"),
    ([{"name": "a", "dataset": "GEN", "based_on": 1, "set": {}}], "not an input with a known layout"),
])  # fmt: skip
def test_a_malformed_batch_input_is_refused_by_name(tmp_path, monkeypatch, inputs, why):
    with pytest.raises(SystemExit, match=why):
        sa.batch_trial(_batch_case(tmp_path, monkeypatch), tmp_path, inputs, tmp_path / "work")


@pytest.mark.parametrize("fault, want", [
    ({"plan": [{"dd": "DLI", "op": "GN", "nth": 1, "status": "AM"}]}, {}),
    ({"plan": [], "ims_seed": {"DBD1": {"insert": []}}}, {"ims_seed": {"DBD1": {"insert": []}}}),
    ({"sysin": "00 1"}, {"sysin": "00 1"}),
    ({"sysin": "00 1", "ims_seed": {"D": {}}}, {"sysin": "00 1", "ims_seed": {"D": {}}}),
])  # fmt: skip
def test_a_batch_fault_run_states_its_own_sysin_and_ims_records(tmp_path, monkeypatch, fault, want):
    case = _batch_case(tmp_path, monkeypatch)
    out = sa.batch_trial(case, tmp_path, [{"name": "a", "fault": fault}], tmp_path / "w")
    (run,) = out["faults"]
    assert run == {"name": "a", "plan": fault.get("plan", []), "why": "survivor_attack.py try", **want}


@pytest.mark.parametrize("fault", [
    {"plan": []}, {"plan": [], "ims_seed": {}}, {"plan": [], "sysin": 3}, {"plan": [], "ims_seed": []},
    {"plan": [{"op": "GN"}], "sysin": "x"}, {"sysin": "x", "parm": "y"}, "DLI",
])  # fmt: skip
def test_a_batch_fault_run_with_nothing_to_run_or_a_wrong_type_is_refused(tmp_path, monkeypatch, fault):
    case = _batch_case(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="`fault` is"):
        sa.batch_trial(case, tmp_path, [{"name": "a", "fault": fault}], tmp_path / "w")


def test_try_runs_a_batch_case_with_its_fault_runs_only_when_proposed(tmp_path, monkeypatch):
    import equivalence as eq
    import mainframe_corpus as mc
    import mutation as mu

    case = _batch_case(tmp_path, monkeypatch)
    monkeypatch.setattr(eq, "load_case", lambda n: {**case, "corpus": "x"})
    monkeypatch.setattr(mc, "select", lambda names: [object()])
    monkeypatch.setattr(mc, "require_clone", lambda entry: tmp_path)
    monkeypatch.setattr(sa, "det_port", lambda c, w: tmp_path / "port")
    monkeypatch.setattr(sa, "find_mutants", lambda c, p, ids: {})
    seen = []
    monkeypatch.setattr(mu, "prove", lambda c, port, d, t, flags: seen.append(flags) or {"verdict": "error"})
    for inputs, faults in (([{"name": "s", "sysin": "X"}], "none"),
                           ([{"name": "f", "fault": {"plan": [{"dd": "IN", "op": "READ"}]}}], "all")):  # fmt: skip
        f = tmp_path / "i.json"
        f.write_text(json.dumps(inputs), encoding="utf-8")
        sa.attack("b", [], f, tmp_path / f"w-{faults}", 1)
        flags = seen[-1]
        assert flags[flags.index("--faults") + 1] == faults
        written = json.loads(Path(flags[flags.index("--case-file") + 1]).read_text(encoding="utf-8"))
        assert [x["name"] for x in written["faults"]] == ([] if faults == "none" else ["f"])


# ---- reasons copied in bulk, and "unexercised" against the coverage (owner 2026-11-07, after #7981) --------------
FULL = "proven on 14 runs, covering 25/25 paragraphs and 43/46 branches"


def _gap(i, line, reason, **kw):
    return {"id": i, "op": "DEL", "line": line, "before": f"b{i}", "after": f"a{i}", "verdict": "case-gap",
            "reason": reason, **kw}  # fmt: skip


def test_a_template_keeps_names_and_drops_numbers_quotes_and_calls():
    a = "Execution path in paragraph or method p0() at line 1125: condition 'Cobol.move(x' is unexercised"
    b = "Execution path in paragraph or method p3() at line 7: condition 'f33 = y' is unexercised"
    assert dm.reason_template(a) == dm.reason_template(b)
    assert dm.reason_template("ABNDPROC's WS-A is moved") != dm.reason_template("ABNDPROC's WS-B is moved")


def test_one_reason_on_many_lines_is_refused_unless_attacked():
    many = [_gap(f"m{n}", n, f"Field declaration at line {n}: field variation is unexercised") for n in range(11)]
    assert "11 survivors on 11 lines" in dm.template_problems("c", many)[0]
    assert dm.template_problems("c", many[:10]) == []  # TEMPLATE_MAX lines
    one_line = [_gap(f"o{n}", 5, "every operator on line 5 changes the same unread pad") for n in range(30)]
    assert dm.template_problems("c", one_line) == []  # mutants of one line may share a fact
    assert dm.template_problems("c", [{**e, "tried": ["solver-unread"]} for e in many]) == []
    assert dm.template_problems("c", [{**e, "tried": ["high-acct"]} for e in many]) == []
    assert dm.template_problems("c", many, only={"elsewhere"}) == []
    assert dm.template_problems("c", many, only={"m3"})


def test_a_gap_that_says_covered_code_does_not_run_is_refused():
    said = "condition 'x' is unexercised by current test input scenarios"
    assert dm.reason_problems("case-gap", said, FULL)
    assert not dm.reason_problems("case-gap", said, "proven on 2 runs, covering 24/25 paragraphs")
    assert not dm.reason_problems("case-gap", "the false branch of IF X is not exercised", FULL)  # 3 branches left
    every = "proven on 2 runs, covering 25/25 paragraphs and 46/46 branches"
    assert dm.reason_problems("case-gap", "the false branch of IF X is not exercised", every)
    assert not dm.reason_problems("case-gap", "the record count is not compared by the proof", FULL)
    # code after a transfer runs in no input although its paragraph does: an accounted verdict answers to its attack
    assert not dm.reason_problems(
        "unreachable", "the MOVE after EXEC CICS RETURN in P0 is never reached by any input", FULL
    )


def test_a_change_that_writes_bulk_reasons_is_refused_and_a_carried_one_is_not():
    entry = {"chosen": 9, "coverage": FULL}
    old = [_gap(f"m{n}", n, f"Execution path at line {n}: condition 'q' is unexercised") for n in range(12)]
    out = dm.regressions("c", entry, old, [])
    assert any("12 survivors on 12 lines" in p for p in out)
    assert any("12 new reasons say the code does not run" in p for p in out)
    assert dm.regressions("c", entry, old, old) == []  # the same words carried: main's, not this change's
    names = "ACCT CUST ADDR CITY ZIP PHONE LIMIT BAL DATE TYPE CODE NOTE".split()
    ok = [
        _gap(f"m{n}", n, f"WS-{x} reaches the report line, which the proof does not compare")
        for n, x in enumerate(names)
    ]
    assert dm.regressions("c", entry, ok, []) == []


def test_state_refuses_a_bulk_reason_and_keeps_the_attack_a_gap_stays_open_after(monkeypatch, tmp_path):
    written = _state_setup(monkeypatch, tmp_path)
    many = [{**S1, "id": f"m{n}", "line": n} for n in range(11)]
    monkeypatch.setattr(dm, "load", lambda path=dm.LEDGER, **_: {"cbsa-abndproc": {
        "survived": many, "counts": {"killed": 1, "survived": 11}, "inputs": {}, "program": "X", "chosen": 12,
        "mutants": 12, "seed": 0}})  # fmt: skip
    triage = {e["id"]: {"verdict": "case-gap", "reason": f"line {e['line']}: an input the case lacks"} for e in many}
    with pytest.raises(SystemExit, match="11 survivors on 11 lines"):
        dm.state("cbsa-abndproc", triage)
    attempts = {e["id"]: [{"result": "survived", "inputs": ["long-body"]}] for e in many}
    dm.state("cbsa-abndproc", triage, attempts)
    assert {e["id"]: e.get("tried") for e in written["cbsa-abndproc"]} == {e["id"]: ["long-body"] for e in many}


# ---- generated infrastructure the port's text settles (#7955) ----
_INFRA = """\
class S {
    private final java.util.Map<String, String> heldKey = new java.util.HashMap<>();
    private final java.util.Map<String, String> used = new java.util.HashMap<>();
    private long f1_RESP;
    private long f2_OTHER;
    private static final byte[] IMAGE_s_REC = Base64.getDecoder().decode(String.join("",
            "IMGB64"));
    private final Storage s_REC = new Storage(IMAGE_s_REC.length);
    private final Field f3_L = Field.binary(s_REC, 12, 4, 0, true, false);
    private final Field f4_A = Field.alphanumeric(s_REC, 14, 1, false);
    private final Field f5_G = Field.group(s_REC, 0, 15);
    public void runTask(CicsTask task) {
        init();
        p1();
        p2();
        p3();
        p4();
    }
    private void init() {
        f1_RESP = 0L;
        f2_OTHER = 0L;
        System.arraycopy(IMAGE_s_REC, 0, s_REC.bytes, 0, IMAGE_s_REC.length);
    }
    private void p1() {
        java.util.Map<String, String> dead = new java.util.HashMap<>();
        dead.put("A", Cobol.text(x, CS));
        java.util.Map<String, String> live = new java.util.HashMap<>();
        live.put("A", Cobol.text(x, CS));
        send(live);
        heldKey.clear();
        String k = heldKey.get("A");
        String u = used.get("A");
        DetCics.subfields(sub, "NAME", f3_L, f4_A, null, null, CS);
    }
    private void p2() {
        f1_RESP = Cobol.binary(r, 8, true, false, CS);
        if (f1_RESP == 0L) { go(); }
        used.put("A", "B");
    }
    private void p3() {
        if (cond) { f2_OTHER = 1L; }
        use(f2_OTHER);
    }
    private void p4() {
        Cobol.moveFigurative(Figurative.LOW_VALUES, f5_G, CS);
    }
}
"""


def _image(*, attr=0x20, length=(0x00, 0x00)):
    import base64

    return base64.b64encode(b" " * 12 + bytes(length) + bytes([attr])).decode()


INFRA = _INFRA.replace("IMGB64", _image())


def _fact(before, after, line_of):
    line = next(i for i, ln in enumerate(INFRA.splitlines(), 1) if line_of in ln)
    return sa.port_fact(INFRA, {"line": line, "before": before, "after": after})


def test_a_local_map_only_put_into_is_settled_and_a_read_one_is_not():
    put = 'dead.put("A", Cobol.text(x, CS));'
    assert _fact(put, "/* " + put + " */", put)["result"] == "local-unread"
    live = 'live.put("A", Cobol.text(x, CS));'
    assert _fact(live, "/* " + live + " */", live) is None  # passed to send()


def test_a_map_nothing_puts_into_is_settled_and_a_populated_one_is_not():
    assert _fact("heldKey.clear();", "/* heldKey.clear(); */", "heldKey.clear();")["result"] == "never-populated"
    got = _fact('String u = used.get("A");', 'String u = used.get("B");', "used.get")
    assert got is None  # p2 puts into it


def test_an_initialiser_every_read_follows_a_store_of_is_settled():
    got = _fact("f1_RESP = 0L;", "/* f1_RESP = 0L; */", "f1_RESP = 0L;")
    assert got["result"] == "store-dominates-read"


def test_an_initialiser_read_after_a_conditional_store_is_not_settled():
    assert _fact("f2_OTHER = 0L;", "/* f2_OTHER = 0L; */", "f2_OTHER = 0L;") is None


def test_a_subfields_name_with_no_cursor_or_attribute_byte_is_settled():
    call = 'DetCics.subfields(sub, "NAME", f3_L, f4_A, null, null, CS);'
    got = _fact(call, call.replace('"NAME"', '"XAME"'), call)
    assert got["result"] == "subfield-unset"


def test_a_subfields_name_is_not_settled_when_its_attribute_is_stored_or_set_in_the_image():
    call = 'DetCics.subfields(sub, "NAME", f3_L, f4_A, null, null, CS);'
    mutant = {"before": call, "after": call.replace("NAME", "XAME")}
    stored = INFRA.replace("        used.put", '        f4_A.setString("X");\n        used.put')
    attr = _INFRA.replace("IMGB64", _image(attr=0xC8))  # a bright attribute byte already in the image
    cursor = _INFRA.replace("IMGB64", _image(length=(0xFF, 0xFF)))  # L is -1 in the image
    for text in (stored, attr, cursor):
        line = next(i for i, ln in enumerate(text.splitlines(), 1) if call in ln)
        assert sa.port_fact(text, {**mutant, "line": line}) is None


_ZERO = """\
class S {
    private static final byte[] IMAGE_s_RC = Base64.getDecoder().decode(String.join("",
            "IMGB64"));
    private final Storage s_RC = new Storage(IMAGE_s_RC.length);
    private final Field f1_RC = Field.binary(s_RC, 0, 4, 0, true, false);
    void init() { System.arraycopy(IMAGE_s_RC, 0, s_RC.bytes, 0, IMAGE_s_RC.length); }
    int rc() { return Cobol.num(f1_RC, CS).intValue(); }
}
"""
_DECL = "private final Field f1_RC = Field.binary(s_RC, 0, 4, 0, true, false);"


def _zero_fact(text, after):
    import base64

    text = text.replace("IMGB64", base64.b64encode(bytes(4)).decode()) if "IMGB64" in text else text
    line = next(i for i, ln in enumerate(text.splitlines(), 1) if _DECL in ln)
    return sa.port_fact(text, {"line": line, "before": _DECL, "after": after})


def test_a_binary_declaration_read_only_from_a_zero_image_is_settled():
    for after in (
        _DECL.replace("s_RC, 0, 4", "s_RC, 1, 4"),
        _DECL.replace("0, 4, 0", "0, 5, 0"),
        _DECL.replace("4, 0,", "4, 1,"),
    ):
        assert _zero_fact(_ZERO, after)["result"] == "zero-image-read"


def test_a_binary_declaration_is_not_settled_when_written_aliased_nonzero_or_out_of_the_storage():
    import base64

    after = _DECL.replace("s_RC, 0, 4", "s_RC, 1, 4")
    written = _ZERO.replace("int rc()", "void w() { Cobol.store(f1_RC, BigDecimal.ONE, false, CS); }\n    int rc()")
    alias = _ZERO.replace("    void init", "    private final Field f2_X = Field.group(s_RC, 0, 4);\n    void init")
    assert _zero_fact(written, after) is None
    assert _zero_fact(alias, after) is None
    assert _zero_fact(_ZERO.replace("IMGB64", base64.b64encode(b"\x00\x00\x00\x01").decode()), after) is None
    assert _zero_fact(_ZERO, _DECL.replace("s_RC, 0, 4", "s_RC, 3, 4")) is None  # a window past the 4 bytes


_AT = "Cobol.moveFigurative(Figurative.ZEROS, Field.{kind}(s.storage(), s.offset() + {at}, 4, 0, true), CS);"


def _offset_fact(before, after):
    return sa.port_fact(
        f"class S {{\n    void p() {{\n        {before}\n    }}\n}}\n", {"line": 3, "before": before, "after": after}
    )


@pytest.mark.parametrize("kind", ["packed", "binary", "zoned"])
def test_a_zero_offset_turned_into_minus_zero_is_settled(kind):
    before = _AT.format(kind=kind, at=0)
    assert _offset_fact(before, before.replace("+ 0,", "- 0,"))["result"] == "zero-offset"
    two = "Cobol.move(a.offset() + 0, b.offset() + 0);"
    assert _offset_fact(two, "Cobol.move(a.offset() + 0, b.offset() - 0);")["result"] == "zero-offset"


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("f(s.offset() + 1, 4);", "f(s.offset() - 1, 4);"),
        ("f(s.offset() + 10, 4);", "f(s.offset() - 10, 4);"),
        ("f(s.offset() + 0x1F, 4);", "f(s.offset() - 0x1F, 4);"),
        ("f(s.offset() + 0, 4);", "f(s.offset() + 1, 4);"),
        ("f(s.offset() + 0, 4);", "f(s.offset() - 0, 5);"),
        ("f(a.offset() + 0, b.offset() + 0);", "f(a.offset() - 0, b.offset() - 0);"),
        ("f(total + 0, 4);", "f(total - 0, 4);"),
        ('f("A" + 0, 4);', 'f("A" - 0, 4);'),
    ],
)
def test_any_other_change_of_an_addition_is_not_a_zero_offset(before, after):
    assert _offset_fact(before, after) is None


_FLOW = """\
public class XService {
    private static final int GOTO = 1 << 20;
    private final java.util.Map<String, Integer> handlers = new java.util.HashMap<>();
    private static final java.util.Map<String, Integer> PARAGRAPHS = java.util.Map.ofEntries(
        java.util.Map.entry("A", 1)
    );
    private int paragraph(String name) {
        Integer i = PARAGRAPHS.get(name);
        return i;
    }
    private int condition(String cond) {
        Integer h = handlers.get(cond);
        if (h != null) {
            return h;
        }
        return paragraph(cond.toLowerCase());
    }
    private void perform(int from, int thru) {
        int i = from;
        while (true) {
            int next = run(i);
            if (i == thru) {
                return;
            }
            for (int d = mine - 1; d >= 0; d--) {
                if (performThru[d] == i) {
                    throw new PerformExit(d);
                }
            }
            i = next;
        }
        } finally {
            performDepth = mine;
        }
    }
    public void runTask(CicsTask task) {
        perform(0, 1);
    }
    private int run(int i) {
        return i == 0 ? p0() : p1();
    }
    private int p0() {
        perform(1, 1);
        if (true) throw new Goback();
        return 1;
    }
    private int p1() {
        int to = condition("X");
        if (to >= 0) return GOTO | to;
        return 2;
    }
}
"""


def _flow(text, before, after):
    line = next(i for i, ln in enumerate(text.splitlines(), 1) if ln.strip() == before.strip())
    return sa.port_fact(text, {"line": line, "before": before, "after": after})


def test_dispatch_plumbing_of_a_program_with_no_handler_label_is_settled():
    assert _flow(_FLOW, "        return 1;", "        return 2;")["result"] == "dead-after-throw"
    guard = "        if (to >= 0) return GOTO | to;"
    assert _flow(_FLOW, guard, guard.replace(">= 0", "> 0"))["result"] == "flow-plumbing"
    loop = "            for (int d = mine - 1; d >= 0; d--) {"
    assert _flow(_FLOW, loop, loop.replace("- 1", "+ 1"))["result"] == "flow-plumbing"
    entry = '        java.util.Map.entry("A", 1)'
    assert _flow(_FLOW, entry, entry.replace('"A"', '"B"'))["result"] == "flow-plumbing"


def test_the_thru_of_a_perform_of_a_paragraph_that_only_throws_is_unread():
    call = "        perform(0, 1);"  # in runTask: p0 ends in Goback, so the thru is never compared
    for moved in ("perform(0, 2);", "perform(0, 0);"):
        fact = _flow(_FLOW, call, "        " + moved)
        assert fact["result"] == "flow-plumbing" and "never returns" in fact["fact"]
    # p0 throws only through its tail perform of a throwing p1
    tail = _FLOW.replace(
        "        perform(1, 1);\n        if (true) throw new Goback();\n", "        perform(1, 1);\n"
    ).replace("        return 2;", "        if (true) throw new Goback();\n        return 2;")
    assert _flow(tail, call, "        perform(0, 2);")["result"] == "flow-plumbing"


def test_a_thru_that_could_be_read_is_not_settled():
    call = "        perform(0, 1);"
    assert _flow(_FLOW, "        perform(1, 1);", "        perform(1, 2);") is None  # p1 falls through
    assert _flow(_FLOW, call, "        perform(1, 1);") is None  # the start moved, not the thru
    assert _flow(_FLOW, call, "        perform(0, 2); n++;") is None  # more than the PERFORM changed
    labelled = _FLOW.replace(
        "        int to = condition(", '        handlers.put("X", 1);\n        int to = condition('
    )
    assert _flow(labelled, call, "        perform(0, 2);") is None


def test_a_mutant_line_past_the_port_text_is_no_fact_not_a_crash():
    past = len(_FLOW.splitlines()) + 5
    assert sa.port_fact(_FLOW, {"line": past, "before": "        return 1;", "after": "        return 2;"}) is None


def test_dispatch_plumbing_is_not_settled_when_a_label_or_a_return_can_exist():
    guard = "        if (to >= 0) return GOTO | to;"
    for bad in (
        _FLOW.replace("handlers.get(cond)", "handlers.get(cond); handlers.put(cond, 1)"),  # a label can be put
        _FLOW.replace("    private int run", "    void h(CicsTask task) { task.handleAbend(1); }\n    private int run"),
        _FLOW.replace("return 2;", "return 2; /* x */").replace("int to = condition", "int to = 0; int u = condition"),
    ):
        assert _flow(bad, guard, guard.replace(">= 0", "> 0")) is None
    # the `to >= 0` test itself is live when its flip is `<`, and a live statement in perform() stays open
    assert _flow(_FLOW, guard, guard.replace(">= 0", "< 0")) is None
    live = "            if (i == thru) {"
    assert _flow(_FLOW, live, live.replace("==", "!=")) is None
    # an open PERFORM flow (p1 returns, a != b) keeps the loop's plumbing open, though not the label-free guard
    open_flow = _FLOW.replace("perform(1, 1);", "perform(1, 2);")
    assert _flow(open_flow, live, live.replace("==", "!=")) is None
    assert _flow(open_flow, guard, guard.replace(">= 0", "> 0"))["result"] == "flow-plumbing"


def _planned(cmd):
    """_FLOW with the `to` guard behind a planned fault of `cmd` (a RESP-less command that raised a condition)."""
    return _FLOW.replace(
        "        int to = condition",
        f'        int[] planned1 = task.planned("{cmd}", "M");\n        int to = condition',
    ).replace('int to = condition("X");', "int to = condition(DetCics.condition(planned1[0]));")


def test_an_inverted_dispatch_guard_is_settled_only_for_a_command_that_is_never_planned_ignorable():
    guard = "        if (to >= 0) return GOTO | to;"
    flips = (guard.replace(">= 0", "< 0"), guard.replace("(to >= 0)", "(!(to >= 0))"), guard.replace(">= 0", "== 0"))
    for cmd in ("SEND-MAP", "SEND-TEXT"):  # every planned condition throws by default
        for after in flips:
            assert _flow(_planned(cmd), guard, after)["result"] == "flow-plumbing"
    # EXPIRED and the EOC of an unplanned RECEIVE MAP return -1; an unlisted command is not argued
    for cmd in ("DELAY", "RECEIVE-MAP", "NO-SUCH-CMD"):
        for after in flips:
            assert _flow(_planned(cmd), guard, after) is None
    assert _flow(_FLOW, guard, flips[0]) is None  # no planned fault before the guard
    label = _planned("SEND-MAP").replace("handlers.get(cond)", "handlers.get(cond); handlers.put(cond, 1)")
    assert _flow(label, guard, flips[0]) is None  # a label can be put


def test_the_ignored_by_default_pair_is_the_runtimes():
    runtime = sa.REPO / "gitgalaxy/tools/cobol_to_java/det/cobolrt/cics/DetCics.java"
    body = runtime.read_text(encoding="utf-8").split("ignoredByDefault(String condition)")[1].split("}")[0]
    assert sorted(re.findall(r'"([A-Z]+)"', body)) == sorted(sa._IGNORED_BY_DEFAULT)


_PLUMB = """\
@SuppressWarnings("unchecked")
public class XService {
    private int[] performThru = new int[64];
    private static final byte[] IMAGE_s_Z = Base64.getDecoder().decode(String.join("",
            "AAAA"));
    private final Storage s_Z = new Storage(IMAGE_s_Z.length);
    private final Field f1_Z = Field.binary(s_Z, 2, 2, 0, true, false);
    private void initialState() {
        System.arraycopy(IMAGE_s_Z, 0, s_Z.bytes, 0, IMAGE_s_Z.length);
    }
    int rc() { return Cobol.num(f1_Z, CS).intValue(); }
    static class PerformExit extends RuntimeException {
        PerformExit(int d) {
            super(null, null, false, false);
        }
    }
    private void perform(int from, int thru) {
        int i = from;
        try {
            while (true) {
                int next = run(i);
                if (i == thru) {
                    return;
                }
                for (int d = mine - 1; d >= 0; d--) {
                    if (performThru[d] == i) {
                        throw new PerformExit(d);
                    }
                }
                if (next >= 2) {
                    throw new Goback();
                }
                if (mine == performThru.length) {
                    performThru = java.util.Arrays.copyOf(performThru, mine * 2);
                }
                i = next;
            }
        } finally {
            performDepth = mine;
        }
    }
    public void runTask(CicsTask task) {
        initialState();
        perform(0, 1);
    }
    private int run(int i) {
        switch (i) {
            case 0: return p0();
            case 1: return p1();
            default: throw new IllegalStateException("paragraph " + i);
        }
    }
    private int p0() {
        perform(1, 1);
        if (true) throw new Goback();
        return 1;
    }
    private int p1() {
        return 2;
    }
}
"""


def _plumb(text, before, after, **kw):
    lines = text.splitlines()
    line = next(i for i, ln in enumerate(lines, 1) if ln.strip() == before.strip())
    return sa.port_fact(text, {"line": line, "before": before, "after": after, **kw})


def test_generated_plumbing_every_program_carries_is_settled():
    for before, after, fact in (
        ('@SuppressWarnings("unchecked")', '@SuppressWarnings("Xnchecked")', "annotation-text"),
        (
            '            default: throw new IllegalStateException("paragraph " + i);',
            '            default: throw new IllegalStateException("Xaragraph " + i);',
            "flow-plumbing",
        ),
        (
            "    private int[] performThru = new int[64];",
            "    private int[] performThru = new int[65];",
            "flow-plumbing",
        ),
        (
            "                performThru = java.util.Arrays.copyOf(performThru, mine * 2);",
            "                performThru = java.util.Arrays.copyOf(performThru, mine * 3);",
            "flow-plumbing",
        ),
        ("            super(null, null, false, false);", "            /* DEL */", "flow-plumbing"),
        ("        System.arraycopy(IMAGE_s_Z, 0, s_Z.bytes, 0, IMAGE_s_Z.length);", "        /* DEL */", "inert-image"),
        ('            "AAAA"));', '            "XAAA"));', "inert-image"),
    ):
        got = _plumb(_PLUMB, before, after)
        assert got and got["result"] == fact, before


def test_generated_plumbing_is_not_settled_when_the_program_can_observe_it():
    arraycopy = "        System.arraycopy(IMAGE_s_Z, 0, s_Z.bytes, 0, IMAGE_s_Z.length);"
    literal = '            "AAAA"));'
    cap = "    private int[] performThru = new int[64];"
    dflt = '            default: throw new IllegalStateException("paragraph " + i);'
    assert _plumb(_PLUMB, cap, cap.replace("64", "2")) is None  # too small for the stack: observable
    assert _plumb(_PLUMB, dflt, dflt.replace("paragraph", "p").replace("throw", "return -1; //")) is None
    assert _plumb(_PLUMB.replace("case 1: return p1();", ""), dflt, dflt.replace("para", "Xara")) is None  # label gap
    assert _plumb(_PLUMB.replace("next >= 2", "next >= 3"), dflt, dflt.replace("para", "Xara")) is None
    assert _plumb(_PLUMB.replace("perform(1, 1);", "perform(1, 5);"), cap, cap.replace("64", "65")) is None
    written = _PLUMB.replace("int rc()", "void w() { Cobol.store(f1_Z, BigDecimal.ONE, false, CS); }\n    int rc()")
    assert _plumb(written, arraycopy, "        /* DEL */") is None  # the storage is written
    nonzero = _PLUMB.replace('"AAAA"', '"AAAB"')
    assert _plumb(nonzero, arraycopy, "        /* DEL */") is None  # a non-zero image is real state
    covered = '            "AAAA"));'
    assert _plumb(_PLUMB, covered, covered.replace("AAAA", "AAAB")) is None  # byte 2 lies in a read item f1_Z


_MAPLEN = """\
public class P {
    private static final byte[] IMAGE_s_M = Base64.getDecoder().decode(String.join("",
            "AAAAAAAAAAAAAAAAAAAA"));
    private final Storage s_M = new Storage(IMAGE_s_M.length);
    private final Field f1_M = Field.group(s_M, 0, 15);
    private final Field f3_AL = Field.binary(s_M, 0, 4, 0, true, false);
    private final Field f6_AA = Field.alphanumeric(s_M, 2, 1, false);
    private final Field f7_AI = Field.alphanumeric(s_M, 3, 4, false);
    void run() {
        Cobol.moveFigurative(Figurative.LOW_VALUES, f1_M, CS);
        DetCics.typed(f7_AI, f3_AL, "AB", CS);
        DetCics.subfields(sub, "A", f3_AL, f6_AA, null, null, CS);
    }
}
"""
_MAPLEN_DECL = "    private final Field f3_AL = Field.binary(s_M, 0, 4, 0, true, false);"


def test_map_length_scale_is_settled_only_while_the_item_is_a_stored_length_read_as_cursor():
    got = _plumb(_MAPLEN, _MAPLEN_DECL, _MAPLEN_DECL.replace("4, 0, true", "4, 1, true"))
    assert got and got["result"] == "map-length-scale"
    twice = _MAPLEN_DECL.replace("4, 0, true", "4, 2, true")
    assert _plumb(_MAPLEN, _MAPLEN_DECL, twice)["result"] == "map-length-scale"
    # a window or digits change is a different mutant: not this fact's
    moved = _MAPLEN_DECL.replace("s_M, 0, 4", "s_M, 1, 4")
    assert _plumb(_MAPLEN, _MAPLEN_DECL, moved) is None
    # the program names the item elsewhere (it could store -1): observable
    moves = _MAPLEN.replace("    void run() {", '    void run() {\n        Cobol.move("-1", f3_AL, CS);')
    assert _plumb(moves, _MAPLEN_DECL, twice) is None
    # a typed text's length is not the only write: another store into the item
    other = _MAPLEN.replace(
        "DetCics.subfields", "Cobol.store(f3_AL, BigDecimal.ONE, false, CS);\n        DetCics.subfields"
    )
    assert _plumb(other, _MAPLEN_DECL, twice) is None
    # an X'FF' byte in the item's image window reads -1 at scale 0
    ff = _MAPLEN.replace('"AAAAAAAAAAAAAAAAAAAA"', '"//8AAAAAAAAAAAAAAAAA"')
    assert _plumb(ff, _MAPLEN_DECL, twice) is None
    # a group move other than a LOW-VALUES fill can copy FF bytes in
    grp = _MAPLEN.replace("Cobol.moveFigurative(Figurative.LOW_VALUES, f1_M, CS);", "Cobol.move(f9_X, f1_M, CS);")
    assert _plumb(grp, _MAPLEN_DECL, twice) is None


_GOTOFLAG = """\
public class P {
    private static final int GOTO = 1 << 20;
    int p(int to) {
        if (to >= 0) return GOTO | to;
        return 1;
    }
    void perform(int i) {
        int next = run(i);
        boolean jumped = (next & GOTO) != 0;
        next &= ~GOTO;
        if (next >= 3) { throw new X(); }
    }
}
"""
_GOTO_DECL = "    private static final int GOTO = 1 << 20;"


def test_goto_flag_bit_is_settled_only_while_it_is_one_symbolic_flag():
    for after in ("2 << 20", "1 << 21", "1 << 30"):
        got = _plumb(_GOTOFLAG, _GOTO_DECL, _GOTO_DECL.replace("1 << 20", after))
        assert got and got["result"] == "goto-flag-bit"
    for after in ("0 << 20", "3 << 20", "1 << 31", "1 << 1", "1 << 20"):  # not a bit, too wide, collides, same
        assert _plumb(_GOTOFLAG, _GOTO_DECL, _GOTO_DECL.replace("1 << 20", after)) is None
    twice = _GOTO_DECL.replace("1 << 20", "1 << 21")
    masked = _GOTOFLAG.replace("return 1;", "return GOTO + 1;")  # another use of the value
    assert _plumb(masked, _GOTO_DECL, twice) is None
    other = _GOTOFLAG.replace("return 1;", "return 1 << 21;")  # another constant in the high bits
    assert _plumb(other, _GOTO_DECL, twice) is None
    assert _plumb(_GOTOFLAG.replace("next >= 3", "next >= 3000000"), _GOTO_DECL, twice) is None


# ---- EIBRESP / EIBRESP2: stored after SEND / RECEIVE MAP, read by nothing

_EIBTXT = (
    '    private static final byte[] IMAGE_s_DFHEIBLK = Base64.getDecoder().decode(String.join("",\n'
    '            "' + "A" * 112 + '"));\n'
    "    private final Storage s_DFHEIBLK = new Storage(IMAGE_s_DFHEIBLK.length);\n"
    "    private final Field f121_EIBCALEN = Field.binary(s_DFHEIBLK, 24, 4, 0, true, false);\n"
    "    private final Field f122_EIBAID = Field.alphanumeric(s_DFHEIBLK, 26, 1, false);\n"
    "    private final Field f142_EIBRESP = Field.binary(s_DFHEIBLK, 76, 8, 0, true, false);\n"
    "    private final Field f143_EIBRESP2 = Field.binary(s_DFHEIBLK, 80, 8, 0, true, false);\n"
    "    private long f111_WS_RESP;  // WS-RESP PIC S9(8) BINARY\n"
    "    void init() {\n"
    "        System.arraycopy(IMAGE_s_DFHEIBLK, 0, s_DFHEIBLK.bytes, 0, IMAGE_s_DFHEIBLK.length);\n"
    "        f111_WS_RESP = 0L;\n"
    "    }\n"
    "    void run() {\n"
    "        if (f122_EIBAID.get() == 1) { f121_EIBCALEN.get(); }\n"
    "        int resp7 = planned8[0] != 0 ? planned8[0] : received5.isPresent() ? 0 : 36;\n"
    "        Cobol.store(f142_EIBRESP, BigDecimal.valueOf(resp7), false, CS);\n"
    "        Cobol.store(f143_EIBRESP2, BigDecimal.valueOf(0), false, CS);\n"
    "        f111_WS_RESP = Cobol.binary(BigDecimal.valueOf(resp7), 8, true, false, CS);\n"
    "        Cobol.store(f142_EIBRESP, BigDecimal.valueOf(planned4[0]), false, CS);\n"
    "    }\n"
)
_ER = "        Cobol.store(f142_EIBRESP, BigDecimal.valueOf(planned4[0]), false, CS);"
_ER_DECL = "    private final Field f142_EIBRESP = Field.binary(s_DFHEIBLK, 76, 8, 0, true, false);"
_ER_LOCAL = "        int resp7 = planned8[0] != 0 ? planned8[0] : received5.isPresent() ? 0 : 36;"
_ER_KEEP = "        f111_WS_RESP = Cobol.binary(BigDecimal.valueOf(resp7), 8, true, false, CS);"


def _eib_settled(text, before, after):
    got = _plumb(text, before, after)
    return bool(got) and got["result"] == "eib-resp-unread"


def test_eib_resp_store_decl_local_and_keep_are_settled_while_nothing_reads_the_item():
    assert _eib_settled(_EIBTXT, _ER, _ER.replace("planned4[0]", "planned4[1]"))
    assert _eib_settled(_EIBTXT, _ER, "/* " + _ER.strip() + " */")
    assert _eib_settled(_EIBTXT, _ER, _ER.replace("false, CS", "true, CS"))
    assert _eib_settled(_EIBTXT, _ER_DECL, _ER_DECL.replace(" 76, 8,", " 72, 8,"))  # onto free bytes inside the image
    assert _eib_settled(_EIBTXT, _ER_DECL, _ER_DECL.replace(" 76, 8,", " 76, 4,"))
    assert _eib_settled(_EIBTXT, _ER_LOCAL, _ER_LOCAL.replace("? 0 : 36", "? 1 : 36"))
    assert _eib_settled(_EIBTXT, _ER_KEEP, "/* " + _ER_KEEP.strip() + " */")
    assert _eib_settled(_EIBTXT, _ER_KEEP, _ER_KEEP.replace(", 8, true", ", 7, true"))


def test_eib_resp_is_not_settled_when_anything_reads_it_or_the_edit_leaves_the_class():
    read = _EIBTXT.replace("f121_EIBCALEN.get(); }", "f121_EIBCALEN.get(); f142_EIBRESP.get(); }")
    assert not _eib_settled(read, _ER, "/* " + _ER.strip() + " */")
    raw = _EIBTXT.replace("void run() {", "void run() { s_DFHEIBLK.bytes[0] = 1;")
    assert not _eib_settled(raw, _ER, "/* " + _ER.strip() + " */")
    assert not _eib_settled(_EIBTXT, _ER, _ER.replace("f142_EIBRESP", "f143_EIBRESP2"))  # another target
    overlap = _ER_DECL.replace(" 76, 8,", " 24, 8,")  # onto the read EIBCALEN / EIBAID bytes
    assert not _eib_settled(_EIBTXT, _ER_DECL, overlap)
    assert not _eib_settled(_EIBTXT, _ER_DECL, _ER_DECL.replace(" 76, 8,", " 200, 8,"))  # past the image end
    assert not _eib_settled(_EIBTXT, _ER_DECL, _ER_DECL.replace("Field.binary", "Field.packed"))
    wsread = _EIBTXT.replace("void run() {", "void run() { if (f111_WS_RESP == 0L) {}")
    assert not _eib_settled(wsread, _ER_KEEP, "/* " + _ER_KEEP.strip() + " */")  # the HXATTR shape: WS-RESP is read
    unsafe = _EIBTXT.replace("received5.isPresent() ? 0 : 36", "sideEffect() ? 0 : 36")
    bad = _ER_LOCAL.replace("received5.isPresent()", "sideEffect()")
    assert not _eib_settled(unsafe, bad, bad.replace("? 0 : 36", "? 1 : 36"))
    readlocal = _EIBTXT.replace("void run() {", "void run() { use(resp7);")
    assert not _eib_settled(readlocal, _ER_LOCAL, _ER_LOCAL.replace("? 0 : 36", "? 1 : 36"))


# ---- the EIB facade stores: pure accessors into items nothing reads, the moves of the task's own ids (#11612)
_F11612_EIB = _EIBTXT.replace(
    "    private long f111_WS_RESP;",
    "    private final Field f150_EIBTRNID = Field.alphanumeric(s_DFHEIBLK, 8, 4, false);\n"
    "    private final Field f151_EIBTASKN = Field.packed(s_DFHEIBLK, 12, 7, 0, true);\n"
    "    private long f111_WS_RESP;",
).replace(
    "        Cobol.store(f142_EIBRESP, BigDecimal.valueOf(planned4[0]), false, CS);\n    }",
    "        Cobol.store(f142_EIBRESP, BigDecimal.valueOf(planned4[0]), false, CS);\n"
    "        Cobol.move(task.transid(), f150_EIBTRNID, CS);\n"
    "        Cobol.store(f151_EIBTASKN, BigDecimal.valueOf(task.taskNumber()), false, CS);\n"
    "        Cobol.store(f143_EIBRESP2, BigDecimal.valueOf(DetCics.resp(ts3.resp())), false, CS);\n"
    "        Cobol.store(f143_EIBRESP2, BigDecimal.valueOf(task.transferResp2()), false, CS);\n"
    "        Cobol.store(f143_EIBRESP2, BigDecimal.valueOf(counter2[1]), false, CS);\n"
    "    }",
)
_F11612_TR = "        Cobol.move(task.transid(), f150_EIBTRNID, CS);"
_F11612_TN = "        Cobol.store(f151_EIBTASKN, BigDecimal.valueOf(task.taskNumber()), false, CS);"
_F11612_TS = "        Cobol.store(f143_EIBRESP2, BigDecimal.valueOf(DetCics.resp(ts3.resp())), false, CS);"
_F11612_RESP = "        Cobol.store(f142_EIBRESP, BigDecimal.valueOf(planned4[0]), false, CS);"


def _f11612_gone(line):
    return "        /* " + line.strip() + " */"


def test_eib_facade_store_and_move_deleted_are_settled_while_the_item_is_only_written_11612():
    for line in (
        _F11612_TR,
        _F11612_TN,
        _F11612_TS,
        _F11612_TS.replace("DetCics.resp(ts3.resp())", "task.transferResp2()"),
        _F11612_RESP,
    ):
        assert _eib_settled(_F11612_EIB, line, _f11612_gone(line)), line
    counter = "        Cobol.store(f143_EIBRESP2, BigDecimal.valueOf(counter2[1]), false, CS);"
    assert _eib_settled(_F11612_EIB, counter, _f11612_gone(counter))
    assert _eib_settled(
        _F11612_EIB, _F11612_TR, _F11612_TR.replace("task.transid()", 'task.termid() == null ? "" : task.termid()')
    )
    # the unalias plumbing of SET ADDRESS OF does not make the EIB storage "touched"
    aliased = _F11612_EIB.replace("    void init() {", "    void init() {\n        s_DFHEIBLK.unalias();")
    assert _eib_settled(aliased, _F11612_TN, _f11612_gone(_F11612_TN))
    # the declaration of a written-only item moves onto free bytes
    decl = "    private final Field f151_EIBTASKN = Field.packed(s_DFHEIBLK, 12, 7, 0, true);"
    assert _eib_settled(_F11612_EIB, decl, decl.replace(" 12, 7,", " 13, 7,"))


def test_eib_facade_store_is_not_settled_when_the_item_is_read_or_the_value_is_not_a_pure_accessor_11612():
    readsrc = _F11612_EIB.replace("void run() {", "void run() { Cobol.move(f150_EIBTRNID, f111_X, CS);")
    assert not _eib_settled(readsrc, _F11612_TR, _f11612_gone(_F11612_TR))  # a move SOURCE is a read
    readnum = _F11612_EIB.replace("void run() {", "void run() { use(Cobol.num(f151_EIBTASKN, CS));")
    assert not _eib_settled(readnum, _F11612_TN, _f11612_gone(_F11612_TN))
    effect = _F11612_TN.replace("task.taskNumber()", "task.returnedBytes()")  # sets bytesTaken
    assert not _eib_settled(_F11612_EIB.replace(_F11612_TN, effect), effect, _f11612_gone(effect))
    call = _F11612_TS.replace("ts3.resp()", "ts3.send()")
    assert not _eib_settled(_F11612_EIB.replace(_F11612_TS, call), call, _f11612_gone(call))
    assert not _eib_settled(
        _F11612_EIB, _F11612_TR, _F11612_TR.replace("task.transid()", "task.xctlTransid()")
    )  # a changed source
    assert not _eib_settled(
        _F11612_EIB, _F11612_TR, _F11612_TR.replace("f150_EIBTRNID", "f151_EIBTASKN")
    )  # another target
    other = "        Cobol.move(task.somethingElse(), f150_EIBTRNID, CS);"
    assert not _eib_settled(_F11612_EIB.replace(_F11612_TR, other), other, _f11612_gone(other))
    raw = _F11612_EIB.replace("void run() {", "void run() { s_DFHEIBLK.bytes[0] = 1;")
    assert not _eib_settled(raw, _F11612_TN, _f11612_gone(_F11612_TN))
    inplace = _F11612_EIB.replace("    void init() {", "    void init() { s_DFHEIBLK.reset();")
    assert not _eib_settled(inplace, _F11612_TN, _f11612_gone(_F11612_TN))  # any other storage use is still a touch


def test_caback_reset_deleted_is_settled_only_while_caback_is_always_the_noop_11612():
    reset = "        caBack = () -> { };"
    assert _caback(_CABACK_TXT, reset, _f11612_gone(reset))
    bound = _CABACK_TXT.replace("        caBack.run();", "        caBack = ca::toCaller;\n        caBack.run();")
    assert not _caback(bound, reset, _f11612_gone(reset))  # the previous task's binding would survive
    assert not _caback(_CABACK_TXT, reset, "        caBack = () -> { }; caBack = () -> { };")  # not a deletion
    assert not _caback(_CABACK_TXT, reset, "        caBack = () -> { run(); };")


def _f11612_return_tail(text, before="            task.returnTransid(null, null);", after=None):
    got = _plumb(text, before, after or "            /* task.returnTransid(null, null); */")
    return bool(got) and got["result"] == "return-tail-deleted"


def test_return_tail_deleted_is_settled_while_the_tail_guard_is_never_true_11612():
    assert _f11612_return_tail(_TAIL)
    assert not _f11612_return_tail(
        _TAIL.replace('        task.returnTransid("X", null);\n', "")
    )  # a Goback that ends nothing
    assert not _f11612_return_tail(_TAIL.replace("    int rc()", "    Goback g() { throw abended(); }\n    int rc()"))
    assert not _f11612_return_tail(_TAIL, after="            task.returnTransid(null, null); x();")  # not a deletion
    assert not _f11612_return_tail(_TAIL.replace("if (!task.ended()) {", "if (task.ended()) {"))


_F11612_PARA = (
    "class P {\n"
    "    private Runnable caBack = () -> { };\n"
    "    public int runProgram() {\n"
    "        try {\n"
    "            perform(0, 1);\n"
    "        } catch (Goback g) {\n"
    "        }\n"
    "        return 0;\n"
    "    }\n"
    "    public void runTask(CicsTask task) {\n"
    "        try {\n"
    "            try {\n"
    "                perform(0, 1);\n"
    "            } catch (Goback g) {\n"
    "            }\n"
    "            if (!task.ended()) {\n"
    "                caBack.run();\n"
    "                task.returnTransid(null, null);  // a GOBACK is a RETURN\n"
    "            }\n"
    "        } finally {\n"
    "            Cobol.swapTruncBinary(true);\n"
    "        }\n"
    "    }\n"
    "    public int runBatch(List<Dd> dds, String parm) {\n"
    "        try {\n"
    "            perform(0, 1);\n"
    "        } catch (Goback g) {\n"
    "        } finally {\n"
    "            Cobol.swapNumprocPfd(true);\n"
    "        }\n"
    "        return 0;\n"
    "    }\n"
    "    public void go() {\n"
    "        p0();\n"
    "    }\n"
    "    private int p0() {\n"
    "        caBack.run();\n"
    "        task.returnTransid(null, null);\n"
    "        if (true) throw new Goback();\n"
    "        return 1;\n"
    "    }\n"
    "}\n"
)
_F11612_PARA_RET = "        task.returnTransid(null, null);"


def _f11612_para(text, after="        /* task.returnTransid(null, null); */"):
    return _f11612_return_tail(text, _F11612_PARA_RET, after)


def test_return_tail_deleted_in_the_paragraph_is_settled_while_the_tail_repeats_it_11612():
    assert _f11612_para(_F11612_PARA)
    bound = _F11612_PARA.replace(
        "    private Runnable caBack = () -> { };",
        "    private Runnable caBack = () -> { };\n    void b() {\n        caBack = ca::toCaller;\n    }",
    )
    assert _f11612_para(bound)  # the hand-back writes the same bytes again
    assert not _f11612_para(_F11612_PARA, after="        task.returnTransid(null, null); x();")  # not a deletion
    other = _F11612_PARA.replace(
        "    private Runnable caBack = () -> { };",
        "    private Runnable caBack = () -> { };\n    void b() { caBack = this::copy; }",
    )
    assert not _f11612_para(other)  # a hand-back that is not idempotent
    second = _F11612_PARA.replace("    public int runBatch(", "    public void again(CicsTask task) {\n        try { perform(0, 1); } catch (Goback g) { }\n    }\n    public int runBatch(")  # fmt: skip
    assert not _f11612_para(second)  # a second catch outside the stand-alone entries
    nocatch = _F11612_PARA.replace("            } catch (Goback g) {\n            }\n            if (!task", "            } finally {\n            }\n            if (!task")  # fmt: skip
    assert not _f11612_para(nocatch)
    nofinal = _F11612_PARA.replace("                task.returnTransid(null, null);  // a GOBACK is a RETURN\n", "                task.returnTransid(\"X\", null);\n")  # fmt: skip
    assert not _f11612_para(nofinal)  # the tail differs from the paragraph
    abend = _F11612_PARA.replace("        return 1;\n    }\n}", "        throw abended();\n    }\n}")
    assert not _f11612_para(abend)
    swapin = _F11612_PARA.replace(
        "    private int p0() {", "    private int p0() {\n        try { x(); } finally { y(); }"
    )
    assert not _f11612_para(swapin)  # a finally block between the throw and the catch
    notpara = _F11612_PARA.replace("        if (true) throw new Goback();", "        x();")
    assert not _f11612_para(notpara)


_DOM_TXT = """\
class P {
    private static final byte[] IMAGE_s_STAT = Base64.getDecoder().decode(String.join("",
        "ICA="));
    private final Storage s_STAT = new Storage(IMAGE_s_STAT.length);
    private final Field f1_STAT = Field.group(s_STAT, 0, 2);
    private final Field f2_STAT1 = Field.alphanumeric(s_STAT, 0, 1, false);
    private final Field f3_STAT2 = Field.alphanumeric(s_STAT, 1, 1, false);
    private void reset() {
        System.arraycopy(IMAGE_s_STAT, 0, s_STAT.bytes, 0, IMAGE_s_STAT.length);
    }
    public void run() {
        reset();
        show();
        deadStores();
        liveStore();
    }
    private void show() {
        Cobol.move("00", f1_STAT, CS);
        if (Cobol.compare(f2_STAT1, "9", CS) == 0) {
            Cobol.store(f3_STAT2, "1", false, CS);
        }
    }
    private void deadStores() {
        Cobol.store(f2_STAT1, "A", false, CS);
        Cobol.move("00", f1_STAT, CS);
        Cobol.compare(f3_STAT2, "0", CS);
    }
    private void liveStore() {
        Cobol.store(f2_STAT1, "A", false, CS);
        perform(1, 1);
        Cobol.move("00", f1_STAT, CS);
    }
}
"""


def test_inert_image_dominated_by_cobol_store_or_move():
    got_lit = _plumb(_DOM_TXT, '        "ICA="));', '        "XCA="));')
    assert got_lit and got_lit["result"] == "inert-image"
    got_copy = _plumb(
        _DOM_TXT,
        "        System.arraycopy(IMAGE_s_STAT, 0, s_STAT.bytes, 0, IMAGE_s_STAT.length);",
        "        /* System.arraycopy(IMAGE_s_STAT, 0, s_STAT.bytes, 0, IMAGE_s_STAT.length); */",
    )
    assert got_copy and got_copy["result"] == "inert-image"

    # Negative: if f2_STAT1 is read before any top-level store in another method, must not settle.
    unread_dom = _DOM_TXT.replace(
        "private void liveStore() {", 'private void liveStore() { Cobol.compare(f2_STAT1, "0", CS);'
    )
    assert _plumb(unread_dom, '        "ICA="));', '        "XCA="));') is None


def test_cobol_store_dominated():
    got_dead = _plumb(
        _DOM_TXT,
        '        Cobol.store(f2_STAT1, "A", false, CS);',
        '        /* Cobol.store(f2_STAT1, "A", false, CS); */',
    )
    assert got_dead and got_dead["result"] == "store-dominates-read"

    # Negative: perform() between store and overwrite blocks dominance.
    lines = _DOM_TXT.splitlines()
    live_line = next(i for i, ln in enumerate(lines, 1) if "private void liveStore()" in ln) + 1
    assert (
        sa.port_fact(
            _DOM_TXT,
            {
                "line": live_line,
                "before": '        Cobol.store(f2_STAT1, "A", false, CS);',
                "after": '        /* Cobol.store(f2_STAT1, "A", false, CS); */',
            },
        )
        is None
    )


def test_screen_command_detects_divergence_without_cobol(tmp_path, monkeypatch):
    import types

    import equivalence as eq
    import equivalence_java as ej
    import mainframe_corpus as mc
    import mutation as mu

    port = tmp_path / "port"
    (port / "service").mkdir(parents=True)
    src = "class P { int f() { return 1; } }\n"
    (port / "service" / "P.java").write_text(src, encoding="utf-8")
    off = src.index("1")
    inputs_file = tmp_path / "inputs.json"
    inputs_file.write_text('[{"name": "case1", "inputs": []}]', encoding="utf-8")

    monkeypatch.setattr(eq, "load_case", lambda name: {"corpus": "c", "kind": "call", "datasets": {}})
    monkeypatch.setattr(mc, "select", lambda names: [types.SimpleNamespace(name="c")])
    monkeypatch.setattr(mc, "require_clone", lambda entry: tmp_path)
    monkeypatch.setattr(sa, "attack_case", lambda case, props, ca, *_: {**case, "calls": props})
    monkeypatch.setattr(sa, "det_port", lambda case, work: port)
    monkeypatch.setattr(
        sa,
        "find_mutants",
        lambda case, p, ids: {
            "m_div": mu.Mutant("m_div", "service/P.java", 1, "LIT", "1", "2", off, 1, "2"),
            "m_same": mu.Mutant("m_same", "service/P.java", 1, "LIT", "1", "1", off, 1, "1"),
        },
    )
    monkeypatch.setattr(mu, "baseline_classpath", lambda b, w: "")
    monkeypatch.setattr(mu, "compiles", lambda p, cp, out, only_file=None: (True, ""))
    monkeypatch.setattr(ej, "entry_names", lambda trial: [])

    def fake_run_java(
        trial, corpus, work, inputs, envs, port=True, port_dir=None, faults=(), stop=None, entries=(), one_jvm=False
    ):
        txt = (port_dir / "service" / "P.java").read_text(encoding="utf-8")
        out = {"SYSOUT": b"2" if "return 2" in txt else b"1"}
        if stop:
            stop("default", out)
        return {"default": out}

    monkeypatch.setattr(ej, "run_java_environments", fake_run_java)
    res = sa.screen("dummy", ["m_div", "m_same"], inputs_file, tmp_path / "work")
    assert res["m_div"]["result"] == "diverged"
    assert res["m_div"]["diverged_on"] == ["default"]
    assert res["m_same"]["result"] == "survived-java"


_CX_TXT = """\
class C {
    public void run() {
        int calen = 0;
        calen = cx(task, 8);
        calen = cx(task, 4);
        use(calen);
        calen = cx(task, 10);
    }
}
"""


def test_local_assign_unread_for_calen():
    # Line 4 is overwritten at line 5 before any read
    overwritten = _plumb(_CX_TXT, "        calen = cx(task, 8);", "        /* calen = cx(task, 8); */")
    assert overwritten and overwritten["result"] == "local-unread"
    overwritten_con = _plumb(_CX_TXT, "        calen = cx(task, 8);", "        calen = cx(task, 9);")
    assert overwritten_con and overwritten_con["result"] == "local-unread"
    # Line 7 is never read before method return
    tail = _plumb(_CX_TXT, "        calen = cx(task, 10);", "        /* calen = cx(task, 10); */")
    assert tail and tail["result"] == "local-unread"
    # Line 5 IS read by use(calen) on line 6 -> must not settle
    assert _plumb(_CX_TXT, "        calen = cx(task, 4);", "        /* calen = cx(task, 4); */") is None


def test_auto_state_and_apply_inputs(tmp_path, monkeypatch):
    cases_dir = tmp_path / "cases"
    (cases_dir / "c1").mkdir(parents=True)
    (cases_dir / "c1" / "case.json").write_text('{"kind": "call", "calls": [{"name": "old"}]}\n', encoding="utf-8")
    monkeypatch.setattr(sa.dm, "CASES", cases_dir)

    inputs = tmp_path / "in.json"
    inputs.write_text('[{"name": "old"}, {"name": "new1"}]', encoding="utf-8")
    assert sa.apply_inputs("c1", inputs) == 1
    updated = json.loads((cases_dir / "c1" / "case.json").read_text(encoding="utf-8"))
    assert [c["name"] for c in updated["calls"]] == ["old", "new1"]

    work = tmp_path / "work"
    work.mkdir()
    (work / "attempts.json").write_text(
        json.dumps(
            {
                "m1": [{"result": "inert-image", "fact": "image byte(s) [0] never read"}],
                "m2": [{"result": "no-entry-path", "fact": "p99() is reached from no entry point"}],
            }
        ),
        encoding="utf-8",
    )
    recorded: dict[str, dict[str, object]] = {}
    monkeypatch.setattr(sa, "cmd_facts", lambda c, w: 0)
    monkeypatch.setattr(sa.dm, "stated", lambda c: {})
    monkeypatch.setattr(sa.dm, "load", lambda **_: {"c1": {"survived": [{"id": "m1"}, {"id": "m2"}]}})
    monkeypatch.setattr(sa.dm, "state", lambda c, t, a, **_: recorded.update(t) or 0)
    assert sa.cmd_auto_state("c1", work) == 0
    assert recorded["m1"]["verdict"] == "equivalent"
    assert recorded["m2"]["verdict"] == "unreachable"
    assert recorded["m1"]["tried"] == ["inert-image"]


def test_eib_time_and_date_unread_are_settled():
    t = _EIBTXT.replace(
        "private final Field f143_EIBRESP2 = Field.binary(s_DFHEIBLK, 80, 8, 0, true, false);",
        "private final Field f143_EIBRESP2 = Field.binary(s_DFHEIBLK, 80, 8, 0, true, false);\n"
        "    private final Field f144_EIBTIME = Field.packed(s_DFHEIBLK, 8, 7, 0, true);",
    )
    before = "        Cobol.store(f144_EIBTIME, BigDecimal.valueOf(now.getHour() * 10000L + now.getMinute() * 100L + now.getSecond()), false, CS);"
    t = t.replace("    }\n", before + "\n    }\n", 1)
    after = before.replace("* 10000L", "/ 10000L")
    assert _eib_settled(t, before, after)


# ---- refusal text and exception construction (#7955) ----
_PF = '        throw new DetCics.PastFrom("COMMAREA past EIBCALEN (" + calen + " bytes): not modelled");'
_EXC = """\
public class P {
    private static final class Goback extends RuntimeException {
        private static final long serialVersionUID = 1L;

        Goback() {
            super(null, null, false, false);
        }
    }
    void run() {
        try {
            go();
        } catch (Goback g) {
            // normal end
        }
    }
}
"""
_EXC_BEFORE = "super(null, null, false, false);"


def _exc(text=_EXC, after="/* default */"):
    return _plumb(text, "            " + _EXC_BEFORE, "            " + after)


def test_refusal_text_edit_inside_the_message_is_settled():
    t = "class P {\n    void f() {\n" + _PF + "\n    }\n}\n"
    got = _plumb(t, _PF, _PF.replace("not modelled", "not modeled"))
    assert got and got["result"] == "refusal-text"
    assert got["result"] in dm.ATTACK_SETTLED


def test_refusal_text_negatives():
    t = "class P {\n    void f() {\n" + _PF + "\n    }\n}\n"
    assert _plumb(t, _PF, _PF.replace("calen", "calen + 1")) is None  # code changed
    assert _plumb(t, _PF, _PF.replace("EIBCALEN", "EIBCALEM")) is None  # the kind() key lost
    assert _plumb(t, _PF, _PF.replace("not modelled", "stack overflow, possible PERFORM depth exceeded")) is None


def test_refusal_text_keys_are_the_ones_x6_judged_reads():
    import equivalence_cics as ec

    assert sa._PERFORM_DEPTH_TEXT == ec.PERFORM_DEPTH
    assert "EIBCALEN" in Path(ec.__file__).read_text(encoding="utf-8")


def test_exception_ctor_deleted_is_settled():
    got = _exc()
    assert got and got["result"] == "exception-ctor"
    assert got["result"] in dm.ATTACK_SETTLED


def test_exception_ctor_negatives():
    assert _exc(after="super(null, null, true, true);") is None  # not a deletion
    assert _exc(_EXC.replace("// normal end", "log(g.getMessage());")) is None  # a handler reads it
    assert _exc(_EXC.replace("// normal end", "throw g;")) is None  # a non-empty handler
    assert _exc(_EXC.replace("go();", "go(); Goback x = null;")) is None  # another use of the class
    assert (
        _exc(_EXC.replace("        }\n    }\n    void", "        }\n        int z;\n    }\n    void")) is None
    )  # shape


# ---- RETURN raw area: cut to LENGTH, so a bigger or smaller area at or above LENGTH is the same bytes

_RET = (
    '        task.returnTransid("HX01".strip(), out_WsCa(f_WS_CA.storage(), f_WS_CA.offset()), 1,'
    " Cobol.commarea(f_WS_CA, 1).bytes);"
)


def test_return_area_cut_is_settled_only_while_both_sizes_cover_the_length():
    text = "class P {\n" + _RET + "\n}\n"
    got = _plumb(text, _RET, _RET.replace("commarea(f_WS_CA, 1)", "commarea(f_WS_CA, 2)"))
    assert got and got["result"] == "return-area-cut"
    assert _plumb(text, _RET, _RET.replace("commarea(f_WS_CA, 1)", "commarea(f_WS_CA, 0)")) is None  # under LENGTH
    assert _plumb(text, _RET, _RET.replace(", 1, Cobol", ", 2, Cobol")) is None  # the LENGTH itself moved
    assert _plumb(text, _RET, _RET.replace("commarea(f_WS_CA", "commarea(f_OTHER")) is None


def test_a_cics_attack_is_proven_through_the_facades_too_8599(tmp_path):
    cf = tmp_path / "case.json"
    cics = sa.attack_flags("cics", cf, "none")
    assert "--no-facades" not in cics and cics[:2] == ("--case-file", str(cf))
    assert "--no-facades" in sa.attack_flags("batch", cf, "all")
    assert sa.attack_flags("batch", cf, "all")[-3:] == ("--faults", "all", "--one-jvm")


# ---- EIBCALEN: the entry chain's calen local feeds only an unread EIBCALEN (#7955)
_CALEN_TXT = _EIBTXT.replace(
    "        if (f122_EIBAID.get() == 1) { f121_EIBCALEN.get(); }\n",
    "        if (f122_EIBAID.get() == 1) { f142_EIBRESP.get(); }\n"
    "        int calen = 0;\n"
    "        if (ca instanceof AWs) {\n"
    "            calen = DetCics.eibCalen(task, 20);\n"
    "        } else if (ca instanceof BWs) {\n"
    "            calen = DetCics.eibCalen(task, 4);\n"
    "        }\n"
    "        if (calen == 0 && task.linkArea() != null) {\n"
    "            calen = DetCics.eibCalen(task, task.linkArea().length);\n"
    "        }\n"
    "        Cobol.store(f121_EIBCALEN, BigDecimal.valueOf(calen), false, CS);\n",
)
_CL = "            calen = DetCics.eibCalen(task, 20);"
_CI = "        int calen = 0;"
_CT = "        if (calen == 0 && task.linkArea() != null) {"


def _calen(text, before, after):
    got = _plumb(text, before, after)
    return bool(got) and got["result"] == "eib-calen-unread"


def test_eib_calen_chain_start_and_test_are_settled_while_eibcalen_is_unread():
    assert _calen(_CALEN_TXT, _CL, _CL.replace("20", "21"))
    assert _calen(_CALEN_TXT, _CL, _CL.replace("20", "0"))
    assert _calen(_CALEN_TXT, _CL, "        /* " + _CL.strip() + " */")
    assert _calen(_CALEN_TXT, _CI, _CI.replace("= 0", "= 1"))
    assert _calen(_CALEN_TXT, _CT, _CT.replace("== 0", "== 1"))
    single = "            calen = DetCics.eibCalen(task, 4);"  # both chain arms, single digit
    assert _calen(_CALEN_TXT, single, single.replace("4", "5"))


def test_eib_calen_is_not_settled_when_anything_reads_it_or_the_edit_leaves_the_class():
    read = _CALEN_TXT.replace("f142_EIBRESP.get(); }", "f142_EIBRESP.get(); f121_EIBCALEN.get(); }")
    assert not _calen(read, _CL, _CL.replace("20", "21"))  # EIBCALEN is read
    msg = _CALEN_TXT.replace("void run() {", 'void run() { say("n=" + calen);')
    assert not _calen(msg, _CL, _CL.replace("20", "21"))  # calen is read elsewhere (the PastFrom shape)
    assert not _calen(_CALEN_TXT, _CL, _CL.replace("(task, 20)", "(task, 20 + 1)"))
    assert not _calen(_CALEN_TXT, _CT, _CT.replace("&&", "||"))  # the guard that keeps linkArea() non-null
    assert not _calen(_CALEN_TXT, _CL, _CL.replace("calen =", "calen +="))


_CH1 = "        if (ca instanceof AWs) {"
_CH2 = "        } else if (ca instanceof BWs) {"
_CA_DECL = "        Object ca = task.hasCommarea() ? task.commarea(Object.class) : null;"


def _neg(line):
    return line.replace("if (ca instanceof", "if (!(ca instanceof").replace(") {", ")) {")


def test_a_negated_instanceof_arm_of_the_calen_chain_is_settled_while_eibcalen_is_unread_11612():
    for text in (_CALEN_TXT, _CALEN_TXT.replace("        int calen = 0;\n", _CA_DECL + "\n        int calen = 0;\n")):
        for head in (_CH1, _CH2):  # the first `if` arm and an `else if` arm
            assert _calen(text, head, _neg(head))
        assert not _calen(text, _CH2, _CH2.replace("BWs", "CWs"))  # not a negation
        assert not _calen(text, _CH1, _CH1.replace("ca instanceof", "ca == null || ca instanceof"))


def test_the_calen_chain_negation_is_withheld_when_ca_or_calen_escape_the_chain_11612():
    read = _CALEN_TXT.replace("f142_EIBRESP.get(); }", "f142_EIBRESP.get(); f121_EIBCALEN.get(); }")
    assert not _calen(read, _CH2, _neg(_CH2))  # EIBCALEN is read
    uses_ca = _CALEN_TXT.replace("        int calen = 0;\n", "        use(ca);\n        int calen = 0;\n")
    assert not _calen(uses_ca, _CH2, _neg(_CH2))  # ca is read outside the chain
    extra = _CALEN_TXT.replace(
        "calen = DetCics.eibCalen(task, 4);\n", "calen = DetCics.eibCalen(task, 4);\n            sideEffect();\n"
    )
    assert not _calen(extra, _CH2, _neg(_CH2))  # an arm does more than set calen
    open_chain = _CALEN_TXT.replace("        if (calen == 0 && task.linkArea() != null) {", "        if (calen > 0) {")
    assert not _calen(open_chain, _CH1, _neg(_CH1))  # the chain is not followed by the link-area test


def test_the_link_area_test_flipped_is_settled_while_eibcalen_is_unread_11612():
    for op in ("!=", "<", ">", "<=", ">="):
        assert _calen(_CALEN_TXT, _CT, _CT.replace("==", op))
    assert not _calen(_CALEN_TXT, _CT, _CT.replace("== 0", "!= 1"))  # a constant moved as well
    assert not _calen(_CALEN_TXT, _CT, _CT.replace("!= null", "== null"))  # the null guard flipped
    read = _CALEN_TXT.replace("f142_EIBRESP.get(); }", "f142_EIBRESP.get(); f121_EIBCALEN.get(); }")
    assert not _calen(read, _CT, _CT.replace("==", "!="))


_LINK = "            calen = DetCics.eibCalen(task, task.linkArea().length);"


def test_eib_calen_link_area_fallback_deleted_is_settled_9630():
    assert _calen(_CALEN_TXT, _LINK, "            /* " + _LINK.strip() + " */")
    assert not _calen(_CALEN_TXT, _LINK, _LINK.replace("length", "length + 1"))  # a changed fallback is not settled
    read = _CALEN_TXT.replace("f142_EIBRESP.get(); }", "f142_EIBRESP.get(); f121_EIBCALEN.get(); }")
    assert not _calen(read, _LINK, "            /* " + _LINK.strip() + " */")


_CABACK_TXT = (
    "class P {\n"
    "    private Runnable caBack = () -> { };\n"
    "    void runTask() {\n"
    "        caBack = () -> { };\n"
    "        caBack.run();\n"
    "    }\n"
    "}\n"
)
_CB = "        caBack.run();"


def _caback(text, before, after):
    got = _plumb(text, before, after)
    return bool(got) and got["result"] == "caback-noop"


def test_caback_run_deleted_is_settled_only_while_caback_is_always_the_noop_9630():
    assert _caback(_CABACK_TXT, _CB, "        /* caBack.run(); */")
    assert not _caback(_CABACK_TXT, _CB, "        caBack.run(); caBack.run();")  # not a deletion
    live = _CABACK_TXT.replace(
        "caBack = () -> { };\n        caBack.run", "caBack = () -> { copyBack(); };\n        caBack.run"
    )
    assert not _caback(live, _CB, "        /* caBack.run(); */")  # a real assignment makes it a copy-back
    other = _CABACK_TXT.replace("        caBack.run();", "        caBack = this::copy;\n        caBack.run();")
    assert not _caback(other, _CB, "        /* caBack.run(); */")


_TAIL = _PLUMB.replace(
    "        perform(0, 1);\n    }",
    "        perform(0, 1);\n        if (!task.ended()) {\n            caBack.run();\n            task.returnTransid(null, null);\n        }\n    }",
).replace(
    "        perform(1, 1);\n        if (true)",
    '        perform(1, 1);\n        task.returnTransid("X", null);\n        if (true)',
)


def _after_end(text, before="            caBack.run();", after="            /* caBack.run(); */"):
    got = _plumb(text, before, after)
    return bool(got) and got["result"] == "caback-after-end"


def test_caback_tail_deleted_is_settled_while_every_goback_ends_the_task_9630():
    assert _after_end(_TAIL)
    xctl = _TAIL.replace(
        "    private int p1() {\n        return 2;",
        '    private int p1() {\n        String xr1 = task.xctl("Y", null);\n        if ("NORMAL".equals(xr1)) throw new Goback();\n        return 2;',
    )
    assert _after_end(xctl)
    assert not _after_end(_TAIL.replace('        task.returnTransid("X", null);\n', ""))  # a Goback that ends nothing
    assert not _after_end(xctl.replace("task.xctl", "task.link"))
    assert not _after_end(_TAIL.replace("    int rc()", "    Goback g() { throw abended(); }\n    int rc()"))
    assert not _after_end(_TAIL, after="            caBack.run(); caBack.run();")  # not a deletion
    assert not _after_end(_TAIL.replace("if (!task.ended()) {", "if (task.ended()) {"))  # another guard
    assert not _after_end(
        _TAIL.replace("perform(1, 1);\n        task.returnTransid", "perform(1, 5);\n        task.returnTransid")
    )


def test_input_layout_reads_a_program_the_case_carries_8885(tmp_path, monkeypatch):
    """`program_source: @case/<file>` (a lowered JCL SORT step) is in no corpus: input_layout found no file for it."""
    import equivalence_common as common
    import strengthen as st

    monkeypatch.setattr(common, "CASES", tmp_path / "cases")
    cdir = tmp_path / "cases" / "c"
    cdir.mkdir(parents=True)
    (cdir / "P.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. P.\n"
        "       ENVIRONMENT DIVISION.\n"
        "       INPUT-OUTPUT SECTION.\n"
        "       FILE-CONTROL.\n"
        "           SELECT I1-FILE ASSIGN TO SORTIN.\n"
        "       DATA DIVISION.\n"
        "       FILE SECTION.\n"
        "       FD  I1-FILE.\n"
        "       01  I1-REC PIC X(10).\n"
        "       WORKING-STORAGE SECTION.\n"
        "       01  W-REC.\n"
        "           05  ACCT PIC 9(5).\n"
        "           05  NAME PIC X(5).\n"
        "       PROCEDURE DIVISION.\n"
        "           READ I1-FILE INTO W-REC.\n"
        "           GOBACK.\n",
        encoding="latin-1",
    )
    case = {"name": "c", "program_source": "@case/P.cbl", "datasets": {"SORTIN": {"input": "x", "reclen": 10}}}
    fields = st.input_layout(case, tmp_path / "corpus", "SORTIN")
    assert [(f["name"], f["offset"], f["bytes"]) for f in fields] == [("ACCT", 0, 5), ("NAME", 5, 5)]
    case["datasets"]["NOPE"] = {"input": "x", "reclen": 10}
    assert st.input_layout(case, tmp_path / "corpus", "NOPE") is None  # no SELECT for it: None, not a crash


# ---- the PERFORM stack / HANDLE CONDITION plumbing of a handler-free program (#7955) ---------------------------------
FLOW_PORT = """\
public class PcimmbService {
    private final java.util.Map<String, Integer> handlers = new java.util.HashMap<>();
    private static final java.util.Map<String, Integer> PARAGRAPHS = java.util.Map.ofEntries(
            java.util.Map.entry("LOG-B", 1),
            java.util.Map.entry("MAIN-PARA", 0)
    );

    private static int paragraph(String name) { return DetCics.paragraph(PARAGRAPHS, name); }
    private int condition(String cond) { return DetCics.resolveCondition(handlers, task, cond, PARAGRAPHS, this::abended); }

    /** GOBACK / STOP RUN. */
    private static final class Goback extends RuntimeException {
        private static final long serialVersionUID = 1L;

        Goback() {
            super(null, null, false, false);
        }
    }

    /** The active PERFORMs' last paragraphs, outermost first. */
    private int[] performThru = new int[64];
    private int performDepth = 0;

    /** Control reached the end of an outer active PERFORM's range: that PERFORM returns (`depth`). */
    private static final class PerformExit extends RuntimeException {
        private static final long serialVersionUID = 1L;
        final int depth;

        PerformExit(int depth) {
            super(null, null, false, false);
            this.depth = depth;
        }
    }

    /** PERFORM from THRU thru. When control falls off the end of a paragraph, the innermost active PERFORM
     *  whose range ends there returns -- this one, or an outer one a GO TO reached the end of, abandoning
     *  the PERFORMs inside it (GnuCOBOL, as IBM: test_det_programs.py, GOTOOUT). */
    private void perform(int from, int thru) {
        int mine = performDepth;
        if (mine == performThru.length) {
            performThru = java.util.Arrays.copyOf(performThru, mine * 2);
        }
        performThru[performDepth++] = thru;
        try {
            int i = from;
            while (true) {
                int next = run(i);
                boolean jumped = (next & GOTO) != 0;
                next &= ~GOTO;
                if (!jumped) {
                    if (i == thru) {
                        return;
                    }
                    for (int d = mine - 1; d >= 0; d--) {
                        if (performThru[d] == i) {
                            throw new PerformExit(d);
                        }
                    }
                }
                if (next >= 2) {
                    throw new Goback();
                }
                i = next;
            }
        } catch (PerformExit e) {
            if (e.depth != mine) {
                throw e;
            }
        } finally {
            performDepth = mine;
        }
    }

    private int run(int i) {
        switch (i) {
            case 0: return p0();
            case 1: return p1();
            default: throw new IllegalStateException("paragraph " + i);
        }
    }

    /** MAIN-PARA. */
    private int p0() {
        f1_WS_CALEN = Cobol.zoned(Cobol.num(f18_EIBCALEN, CS), 2, 0, false, false, CS);
        Cobol.move(f1_WS_CALEN, f6_BLOG_CALEN, CS);
        Cobol.move(f9_CA_TEXT, f4_BLOG_TEXT, CS);
        if (Cobol.compare(f8_CA_STAGE, "1", CS) == 0) {
            Cobol.move("B1 ", f3_BLOG_TAG, CS);
            perform(1, 1);
            Cobol.move("2", f8_CA_STAGE, CS);
            caBack.run();
            task.returnTransid("PC52".strip(), out_PcimmaWsCa(f7_DFHCOMMAREA.storage(), f7_DFHCOMMAREA.offset()), 8, Cobol.commarea(f7_DFHCOMMAREA, 8).bytes);
            if (true) throw new Goback();
        } else {
            Cobol.move("B2 ", f3_BLOG_TAG, CS);
            perform(1, 1);
            caBack.run();
            task.returnTransid(null, null);
            if (true) throw new Goback();
        }
        return 1;
    }

    /** LOG-B. */
    private int p1() {
        CicsTask.TsResult ts1 = task.writeqTs("PCLOG".strip(), DetCics.toRegion(DetCics.padded(f2_WS_BLOG, 15, "WRITEQ TS", CS), CS, REGION));
        Cobol.store(f39_EIBRESP, BigDecimal.valueOf(DetCics.resp(ts1.resp())), false, CS);
        Cobol.store(f40_EIBRESP2, BigDecimal.valueOf(0), false, CS);
        if (DetCics.resp(ts1.resp()) != 0) {
            int to = condition(DetCics.condition(DetCics.resp(ts1.resp())));
            if (to >= 0) return GOTO | to;
        }
        return 2;
    }

}
"""


def _flow_mutant(needle, after):
    line = next(k for k, ln in enumerate(FLOW_PORT.splitlines(), 1) if needle in ln)
    before = FLOW_PORT.splitlines()[line - 1]
    return {"id": "ffff000001", "op": "ROR", "file": "service/X.java", "line": line, "before": before, "after": after}


def test_a_program_with_no_handler_label_settles_its_perform_plumbing():
    # condition() passes the (never filled) handler map to DetCics.resolveCondition, and p0 ends in an IF / ELSE whose
    # two branches both throw Goback: the `return 1;` after it is dead, so perform(0, 1) never returns to its tail
    spans = sa.methods(FLOW_PORT)
    assert sa._no_label_flow(FLOW_PORT, spans) is not None
    fact = sa.flow_plumbing(FLOW_PORT, spans, _flow_mutant("if (performThru[d] == i) {", "if (performThru[d] != i) {"))
    assert fact and fact["result"] == "flow-plumbing"
    fact = sa.flow_plumbing(FLOW_PORT, spans, _flow_mutant("if (to >= 0) return", "if (to >= 1) return GOTO | to;"))
    assert fact and fact["result"] == "flow-plumbing"


def test_a_handle_abend_label_or_a_handler_put_keeps_the_plumbing_open():
    spans = sa.methods(FLOW_PORT)
    assert sa._no_label_flow(FLOW_PORT.replace("int to = ", 'task.handleAbend("X"); int to = '), spans) is None
    put = FLOW_PORT.replace("int to = ", 'handlers.put("A", 1); int to = ')
    assert sa._no_label_flow(put, sa.methods(put)) is None


def test_a_paragraph_that_can_return_is_not_a_throwing_paragraph():
    lines = FLOW_PORT.splitlines()
    spans = sa.methods(FLOW_PORT)
    assert sa._paragraph_kind(lines, *spans["p0"][0]) == "throws"
    assert sa._paragraph_kind(lines, *spans["p1"][0]) == "falls"
    first = FLOW_PORT.replace("            if (true) throw new Goback();\n        } else {", "        } else {", 1)
    assert sa._paragraph_kind(first.splitlines(), *sa.methods(first)["p0"][0]) == "falls"


_DFHCA_TXT = (
    "class P {\n"
    "    private final Storage s_DFHCOMMAREA = new Storage(IMAGE_s_DFHCOMMAREA.length);\n"
    "    private final Field f1_DFHCOMMAREA = Field.group(s_DFHCOMMAREA, 0, 32767);\n"
    "    private Runnable caBack = () -> { };\n"
    "    void runTask() {\n"
    "        in_X(x, s_DFHCOMMAREA, 0);\n"
    "        caBack = () -> fill_X(x, s_DFHCOMMAREA, 0);\n"
    "        Cobol.move(f1_DFHCOMMAREA.ref(1, Integer.valueOf(160)), f2_A, CS);\n"
    "        caBack.run();\n"
    "    }\n"
    "}\n"
)


def _dfhca(text):
    got = _plumb(text, _CB, "        /* caBack.run(); */")
    return bool(got) and got["result"] == "caback-commarea-unwritten"


def test_caback_deleted_is_settled_while_the_linkage_area_is_only_read_9630():
    assert _dfhca(_DFHCA_TXT)
    assert not _dfhca(
        _DFHCA_TXT.replace(
            "Cobol.move(f1_DFHCOMMAREA.ref(1, Integer.valueOf(160)), f2_A, CS);",
            "Cobol.move(f2_A, f1_DFHCOMMAREA, CS);",
        )
    )  # a target
    assert not _dfhca(
        _DFHCA_TXT.replace(
            "        caBack.run();", "        Cobol.store(f1_DFHCOMMAREA, x, false, CS);\n        caBack.run();"
        )
    )
    assert not _dfhca(
        _DFHCA_TXT.replace("        caBack.run();", "        s_DFHCOMMAREA.bytes[0] = 1;\n        caBack.run();")
    )
    assert not _dfhca(
        _DFHCA_TXT.replace(
            "        caBack.run();",
            "        Field.zoned(s_DFHCOMMAREA, 0, 1, 0, false, false, false);\n        caBack.run();",
        )
    )


def test_caback_deleted_is_settled_past_the_unalias_plumbing_9630():
    # det emits `<storage>.unalias();` in initialState() and the LOCAL-STORAGE reset for every storage of a SET ADDRESS OF program
    init = "    void initialState() {\n        s_DFHCOMMAREA.unalias();\n        System.arraycopy(IMAGE_s_DFHCOMMAREA, 0, s_DFHCOMMAREA.bytes, 0, IMAGE_s_DFHCOMMAREA.length);\n    }\n"
    with_init = _DFHCA_TXT.replace("    void runTask() {", init + "    void runTask() {")
    assert _dfhca(with_init)
    assert _dfhca(
        _DFHCA_TXT.replace(
            "    void runTask() {", "    void reset() {\n        s_DFHCOMMAREA.unalias();\n    }\n    void runTask() {"
        )
    )
    # unalias is plumbing only as the whole statement: a write beside it, or another call on the area, still withholds the verdict
    assert not _dfhca(
        with_init.replace("        caBack.run();", "        s_DFHCOMMAREA.bytes[0] = 1;\n        caBack.run();")
    )
    assert not _dfhca(with_init.replace("s_DFHCOMMAREA.unalias();", "s_DFHCOMMAREA.unalias(x);"))
    assert not _dfhca(with_init.replace("s_DFHCOMMAREA.unalias();", "s_DFHCOMMAREA.alias(other);"))


# the runTask det emits since #10975: the binding is cobolrt's CommareaBinding, one typed() for each DTO
_BOUND_TYPED = (
    "                .typed(X.class, 160, (dto, area) -> in_X(dto, area, 0), (dto, area) -> fill_X(dto, area, 0))\n"
)
_BOUND_HOLE = '                .typed(Y.class, 0, (dto, area) -> { throw new Hole("C9"); }, (dto, area) -> { })\n'


def _bound(*links):
    old = "        in_X(x, s_DFHCOMMAREA, 0);\n        caBack = () -> fill_X(x, s_DFHCOMMAREA, 0);\n"
    head = "        CommareaBinding ca = CommareaBinding.of(task, s_DFHCOMMAREA, CS)\n"
    new = head + "".join(links) + "                .bind();\n        caBack = ca::toCaller;\n        ca.run(() -> {\n"
    body = "        Cobol.store(f1_EIBCALEN, BigDecimal.valueOf(ca.calen()), false, CS);\n" + new
    return _DFHCA_TXT.replace(old, body).replace("        caBack.run();\n", "        });\n        caBack.run();\n")


@pytest.mark.parametrize(
    "links",
    [
        (),
        (_BOUND_TYPED,),
        (_BOUND_TYPED, _BOUND_TYPED.replace("X", "Z")),
        (_BOUND_HOLE,),
        (_BOUND_TYPED, "                .layouts()\n"),
    ],
    ids=["no-dto", "typed", "two-dtos", "hole", "layouts"],
)
def test_caback_deleted_is_settled_through_the_shared_commarea_binding_10910(links):
    text = _bound(*links)
    assert "CommareaBinding.of(" in text and "in_X(x," not in text  # the fixture is the new shape
    assert _dfhca(text)
    for write in (
        "Cobol.move(f2_A, f1_DFHCOMMAREA, CS);",
        "Cobol.store(f1_DFHCOMMAREA, x, false, CS);",
        "s_DFHCOMMAREA.bytes[0] = 1;",
        "Field.zoned(s_DFHCOMMAREA, 0, 1, 0, false, false, false);",
    ):
        assert not _dfhca(text.replace("        caBack.run();", f"        {write}\n        caBack.run();")), write


@pytest.mark.parametrize(
    "use",
    [
        "CommareaBinding.of(other, s_DFHCOMMAREA, CS).bind().toCaller();",
        "Other.of(task, s_DFHCOMMAREA, CS);",
        "helper(task, s_DFHCOMMAREA, CS);",
        "CommareaBinding.of(task, s_DFHCOMMAREA, CS).bind().fill(s_DFHCOMMAREA);",
    ],
)
def test_the_binding_head_excuses_no_other_use_of_the_area_10910(use):
    text = _bound(_BOUND_TYPED)
    assert not _dfhca(text.replace("        caBack.run();", f"        {use}\n        caBack.run();"))


# ---- paragraphCount() raised above the paragraph count (#9630) ----------------------------------------------------
def _count_port(*paragraphs, performs=("perform(0, 1);",), extra=""):
    """A port of `paragraphs` (each a list of statements) behind the generated paragraph switch."""
    n = len(paragraphs)
    cases = "".join(f"            case {i}: return p{i}();\n" for i in range(n))
    calls = "".join(f"        {c}\n" for c in performs)
    methods = "".join(
        f"    private int p{i}() {{\n" + "".join(f"        {s}\n" for s in body) + "    }\n\n"
        for i, body in enumerate(paragraphs)
    )
    return (
        "class P extends DetProgram {\n"
        f"{extra}    public void runTask() {{\n{calls}    }}\n\n"
        f"    @Override\n    protected int paragraphCount() {{ return {n}; }}\n\n"
        "    @Override\n    protected int run(int i) {\n        switch (i) {\n"
        f'{cases}            default: throw new IllegalStateException("paragraph " + i);\n'
        f"        }}\n    }}\n\n{methods}}}\n"
    )


def _count_fact(text, n=2, to=3):
    line = next(k for k, ln in enumerate(text.splitlines(), 1) if "int paragraphCount()" in ln)
    mutant = {
        "line": line,
        "before": f"protected int paragraphCount() {{ return {n}; }}",
        "after": f"protected int paragraphCount() {{ return {to}; }}",
    }
    return sa.paragraph_count_unread(text, sa.methods(text), mutant)


_THROWS = "if (true) throw new Goback();"
_GOES = "if (true) return GOTO | 0;"


@pytest.mark.parametrize(
    "port",
    [
        _count_port(["return 1;"], [_THROWS, "return 2;"]),  # ends in RETURN / GOBACK
        _count_port(["return 1;"], [_GOES, "return 2;"]),  # ends in an unconditional GO TO
        _count_port([_GOES, "return 1;"], [_THROWS, "return 2;"]),  # GO TO elsewhere, last paragraph throws
        _count_port(["return 1;"], ["return 2;"]),  # falls off, but only as a PERFORM's thru
        _count_port(["perform(1, 1);", "return 1;"], ["return 2;"]),
    ],
)
def test_a_raised_paragraph_count_no_path_can_see_is_settled(port):
    assert _count_fact(port)["result"] == "flow-plumbing"


@pytest.mark.parametrize(
    "port",
    [
        # falling last paragraph, and a way to reach it that is not a PERFORM's thru
        _count_port(["return 1;"], ["return 2;"], performs=("perform(1, 0);",)),  # descending range
        _count_port(["perform(1, 0);", "return 1;"], ["return 2;"]),
        _count_port([_GOES, "return 1;"], ["return 2;"]),  # a GO TO
        _count_port(["return 1;"], ["return 2;"], performs=("perform(a, b);",)),  # ranges not literal
        _count_port(["return 1;"], ["return 2;"], extra="    void h() { handlers.put(1, 2); }\n\n"),  # a label
        _count_port(["return 2;"], ["return 2;"]),  # not sequential
        # a `return 2;` outside the tail, or behind a conditional exit
        _count_port(["if (x) return 2;", "return 1;"], [_THROWS, "return 2;"], performs=("perform(1, 0);",)),
        _count_port(["return 1;"], ["if (x) throw new Goback();", "return 2;"], performs=("perform(1, 0);",)),
        # a second reader, and a dispatcher of its own
        _count_port(["return 1;"], [_THROWS, "return 2;"], extra="    int c() { return paragraphCount(); }\n\n"),
        _count_port(["return 1;"], [_THROWS, "return 2;"], extra="    private void perform(int a, int b) { }\n\n"),
        _count_port(["return next();"], [_THROWS, "return 2;"]),  # a return this does not read
    ],
)
def test_a_raised_paragraph_count_is_left_open_on_any_doubt(port):
    assert _count_fact(port) is None


def test_a_lowered_or_open_paragraph_count_is_left_open():
    port = _count_port(["return 1;"], [_THROWS, "return 2;"])
    assert _count_fact(port, to=1) is None
    assert _count_fact(port.replace("            case 1: return p1();\n", "")) is None


def test_the_runtime_reads_paragraph_count_only_at_the_next_check():
    """What `paragraph_count_unread` rests on."""
    src = Path(__file__).resolve().parents[2] / "gitgalaxy/tools/cobol_to_java/det/cobolrt"
    reads = [
        line.strip()
        for f in src.rglob("*.java")
        for line in f.read_text(encoding="utf-8").splitlines()
        if "paragraphCount()" in line and "protected int paragraphCount()" not in line
    ]
    assert reads == ["if (next >= paragraphCount()) {"]


def test_a_method_the_runtime_calls_back_is_not_dead():
    """An override (`run`, `paragraphCount`) or a `this::name` reference is never called by name in the port (#9630)."""
    text = (
        "class P extends DetProgram {\n"
        "    public void runTask() {\n        go(this::abended);\n    }\n\n"
        "    @Override\n    protected int paragraphCount() { return 1; }\n\n"
        "    private Goback abended() { return new Goback(); }\n\n"
        "    private void unused() { }\n}\n"
    )
    live = sa.live_methods(text)
    assert {"runTask", "paragraphCount", "abended"} <= live and "unused" not in live


# ---- #9630: the CommareaBinding entry shape (#10975) ----
_BOUND_TXT = _EIBTXT.replace(
    "f121_EIBCALEN.get(); }",
    "f142_EIBRESP.get(); }\n"
    "        CommareaBinding ca = CommareaBinding.of(task, s_DFHCOMMAREA, CS)\n"
    "                .typed(X.class, 13, a, b)\n"
    "                .bind();\n"
    "        Cobol.store(f121_EIBCALEN, BigDecimal.valueOf(ca.calen()), false, CS);",
)
_TS = "                .typed(X.class, 13, a, b)"
_BS = "        Cobol.store(f121_EIBCALEN, BigDecimal.valueOf(ca.calen()), false, CS);"


def _result(text, before, after):
    got = _plumb(text, before, after)
    return got["result"] if got else None


def test_bound_eibcalen_store_and_typed_size_are_settled_while_eibcalen_is_unread_9630():
    assert _result(_BOUND_TXT, _BS, "        /* " + _BS.strip() + " */") == "eib-resp-unread"
    assert _result(_BOUND_TXT, _TS, _TS.replace("13", "14")) == "eib-calen-unread"
    assert _result(_BOUND_TXT, _TS, _TS.replace("13", "12")) == "eib-calen-unread"


def test_bound_eibcalen_shapes_are_withheld_when_the_length_can_be_seen_9630():
    read = _BOUND_TXT.replace("f142_EIBRESP.get(); }", "f142_EIBRESP.get(); f121_EIBCALEN.get(); }")
    assert _result(read, _BS, "        /* " + _BS.strip() + " */") is None
    assert _result(read, _TS, _TS.replace("13", "14")) is None
    other = _BOUND_TXT.replace(_BS, _BS + "\n        say(ca.calen());")
    assert _result(other, _TS, _TS.replace("13", "14")) is None
    assert _result(_BOUND_TXT.replace(_BS + "\n", ""), _TS, _TS.replace("13", "14")) is None  # no use to vouch for
    assert _result(_BOUND_TXT, _TS, _TS.replace("13", "0")) is None  # 0 changes the layouts() test
    assert _result(_BOUND_TXT, _TS, _TS.replace("a, b", "b, b")) is None


_BIND = "        caBack = ca::toCaller;"
_DFHCA_BOUND = _DFHCA_TXT.replace("        caBack = () -> fill_X(x, s_DFHCOMMAREA, 0);", _BIND)


def _unbound(text):
    return _result(text, _BIND, "        /* caBack = ca::toCaller; */") == "caback-commarea-unwritten"


def test_caback_binding_deleted_is_settled_while_the_linkage_area_is_unwritten_9630():
    assert _unbound(_DFHCA_BOUND)
    write = _DFHCA_BOUND.replace(_BIND, _BIND + "\n        s_DFHCOMMAREA.bytes[0] = 1;")
    assert not _unbound(write)
    target = _DFHCA_BOUND.replace("f2_A, CS)", "f1_DFHCOMMAREA, CS)")
    assert not _unbound(target)
    nameless = _DFHCA_BOUND.replace(
        "    private final Field f1_DFHCOMMAREA = Field.group(s_DFHCOMMAREA, 0, 32767);\n", ""
    )
    nameless = nameless.replace("        Cobol.move(f1_DFHCOMMAREA.ref(1, Integer.valueOf(160)), f2_A, CS);\n", "")
    assert _unbound(nameless)  # no item over the area: nothing can write it
    assert not _unbound(nameless.replace(_BIND, _BIND + "\n        fill(s_DFHCOMMAREA);"))
    second = _DFHCA_BOUND.replace(_BIND, _BIND + "\n        caBack = this::copy;")
    assert not _unbound(second)


def test_a_paragraph_ending_in_a_perform_of_a_throwing_paragraph_throws():
    lines = ["    private int p0() {", "        perform(9, 9);", "        return 1;", "    }"]
    assert sa._paragraph_kind(lines, 1, 4) == "falls"
    assert sa._paragraph_kind(lines, 1, 4, frozenset({9})) == "throws"
    assert sa._paragraph_kind(lines, 1, 4, frozenset({8})) == "falls"
    lines[1] = "        perform(8, 9);"  # a THRU range is not one paragraph
    assert sa._paragraph_kind(lines, 1, 4, frozenset({9})) == "falls"


# ---- entry_fill: the entry paragraph blanks a table before anything reads it (#11193) ----
_B64 = base64.b64encode(b" " * 48).decode()  # 64 chars: 48 spaces
_FILL_TXT = """\
public class P {
    private static final byte[] IMAGE_s_T = Base64.getDecoder().decode(String.join("",
        "@@",
        "@@"));
    private final Storage s_T = new Storage(IMAGE_s_T.length);
    private final Field f1_TBL = Field.group(s_T, 0, 96);
    private final Field f2_ITEM = Field.alphanumeric(s_T, 0, 16, false);
    private void reset() {
        s_T.unalias();
        System.arraycopy(IMAGE_s_T, 0, s_T.bytes, 0, IMAGE_s_T.length);
    }
    public int run(int i) {
        switch (i) {
            case 0: return p0();
            default: throw new IllegalStateException("paragraph " + i);
        }
    }
    private int p0() {
        while (more()) {
            Sysout.display("x");
        }
        Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(f1_TBL.storage(), f1_TBL.offset() + 0, 16, false), CS);
        Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(f1_TBL.storage(), f1_TBL.offset() + 16, 16, false), CS);
        perform(1, 1);
        return 0;
    }
    private int p1() {
        Cobol.compare(f2_ITEM, "A", CS);
        return 0;
    }
}
""".replace("@@", _B64)
_FILL_1 = "        Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(f1_TBL.storage(), f1_TBL.offset() + 16, 16, false), CS);"


def test_entry_fill_settles_a_blanked_image_byte_and_a_noop_fill():
    lit = f'        "{_B64}",'
    got = _plumb(_FILL_TXT, lit, lit.replace("ICAg", "XCAg", 1))
    assert got and got["result"] == "inert-image"  # byte 0 is filled by the entry paragraph
    deleted = _plumb(_FILL_TXT, _FILL_1, "        /* " + _FILL_1.strip() + " */")
    assert deleted and deleted["result"] == "inert-image"  # image already holds spaces there
    moved = _plumb(_FILL_TXT, _FILL_1, _FILL_1.replace("+ 16, 16", "+ 16, 17"))
    assert moved and moved["result"] == "inert-image"


def test_entry_fill_refuses_when_the_byte_is_not_blanked_or_not_already_filled():
    lit = f'        "{_B64}",'
    # an image byte outside every fill (the second literal line lies past byte 48; the fills stop at 32) is read by p1
    lit2 = f'        "{_B64}"));'
    assert _plumb(_FILL_TXT, lit2, lit2.replace("ICAg", "XCAg", 1)) is None
    # a read of the table before the fills closes the storage
    read_first = _FILL_TXT.replace("        Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(f1_TBL.storage(), f1_TBL.offset() + 0", '        Cobol.compare(f2_ITEM, "A", CS);\n        Cobol.moveFigurative(Figurative.SPACES, Field.alphanumeric(f1_TBL.storage(), f1_TBL.offset() + 0', 1)  # fmt: skip
    assert _plumb(read_first, lit, lit.replace("ICAg", "XCAg", 1)) is None
    # a SET ADDRESS of an item of the storage may alias it
    aliased = _FILL_TXT.replace(
        "        while (more()) {", "        DetMvs.setAddress(f2_ITEM, f1_TBL, CS);\n        while (more()) {", 1
    )
    assert _plumb(aliased, lit, lit.replace("ICAg", "XCAg", 1)) is None
    # a moved range that leaves the storage, or covers bytes that are not the fill byte, is not a no-op
    assert _plumb(_FILL_TXT, _FILL_1, _FILL_1.replace("+ 16, 16", "+ 100, 16")) is None
    zeros = _FILL_TXT.replace("Figurative.SPACES", "Figurative.ZEROS")
    assert _plumb(zeros, _FILL_1.replace("SPACES", "ZEROS"), "        /* x */") is None


# ---- cached items (#11193): the shapes a translator change gave new mutant ids, settled from the port's text ----
_SP80 = " " * 80
_IMG = __import__("base64").b64encode(bytes(110)).decode()
_CACHED_TXT = f"""class P {{
    private static final byte[] IMAGE_s_WS = Base64.getDecoder().decode(String.join("",
        "{_IMG}"));
    private static final byte[] IMAGE_s_LIL = Base64.getDecoder().decode(String.join("",
        "AAAAAA=="));
    private final Storage s_WS = new Storage(IMAGE_s_WS.length);
    private final Storage s_LIL = new Storage(IMAGE_s_LIL.length);
    private final Field f9_ERRMSGO = Field.alphanumeric(s_MAP, 0, 78, false);
    private final Field f8_FLAGS = Field.alphanumeric(s_WS, 100, 4, false);
    private String f4_WS_MESSAGE;  // WS-MESSAGE PIC X(80)
    private String f5_WS_FILE;  // WS-FILE PIC X(08)
    private long f7_LILLIAN;  // LILLIAN PIC S9(9) BINARY
    private String f6_USR_ID;  // USR-ID PIC X(08)
    private Field pack_f4_WS_MESSAGE() {{
        Cobol.putText(Field.alphanumeric(s_WS, 12, 80, false), f4_WS_MESSAGE, CS);
        return Field.alphanumeric(s_WS, 12, 80, false);
    }}

    private void unpack_f4_WS_MESSAGE() {{
        f4_WS_MESSAGE = Cobol.text(Field.alphanumeric(s_WS, 12, 80, false), CS);
    }}

    private Field pack_f7_LILLIAN() {{
        Cobol.putBinary(Field.binary(s_LIL, 0, 9, 0, true, false), f7_LILLIAN);
        return Field.binary(s_LIL, 0, 9, 0, true, false);
    }}

    private void unpack_f7_LILLIAN() {{
        f7_LILLIAN = Cobol.num(Field.binary(s_LIL, 0, 9, 0, true, false), CS).longValue();
    }}

    private void initialState() {{
        System.arraycopy(IMAGE_s_WS, 0, s_WS.bytes, 0, IMAGE_s_WS.length);
        System.arraycopy(IMAGE_s_LIL, 0, s_LIL.bytes, 0, IMAGE_s_LIL.length);
        f4_WS_MESSAGE = "{_SP80}";
        f5_WS_FILE = "USRSEC  ";
        f7_LILLIAN = 0L;
    }}

    public void runTask(CicsTask task) {{
        initialState();
        Cobol.move(task.transid(), f1_EIBTRNID, CS);
        perform(0, 3);
    }}

    private void perform(int from, int thru) {{
        step(from);
    }}

    private int step(int i) {{
        switch (i) {{
            case 0: return p0();
            case 1: return p1();
            default: return 9;
        }}
    }}

    private int p0() {{
        // MOVE SPACES TO WS-MESSAGE
        f4_WS_MESSAGE = "{_SP80}";
        perform(1, 1);
        return 1;
    }}

    private int p1() {{
        f4_WS_MESSAGE = Cobol.fit(f3_INVALID_KEY, 80);
        f4_WS_MESSAGE = "{_SP80}";
        Cobol.move(f2_GREEN, f2_ERRMSGC, CS);
        // STRING 'User ' DELIMITED BY SIZE USR-ID DELIMITED BY SPACE INTO WS-MESSAGE
        Cobol.string(pack_f4_WS_MESSAGE(), null, CS, Cobol.StringPart.size("User ", CS), Cobol.StringPart.delimited(f6_USR_ID, " ", CS));
        unpack_f4_WS_MESSAGE();
        Cobol.move(f4_WS_MESSAGE, f9_ERRMSGO, CS);
        f7_LILLIAN = 0L;
        com.gitgalaxy.modernized.cobolrt.le.Ceedays.call(f1_DATE, f2_FMT, pack_f7_LILLIAN(), f3_FC);
        unpack_f7_LILLIAN();
        return 2;
    }}
}}
"""


def _at_mutant(text, nth, before, after):
    """The mutant on the `nth` (1-based) line whose text is `before`."""
    lines = [i for i, ln in enumerate(text.splitlines(), 1) if ln.strip() == before.strip()]
    return {"line": lines[nth - 1], "before": before, "after": after}


def _at(text, nth, before, after):
    """What the port's text settles about the mutant on the `nth` (1-based) line whose text is `before`."""
    return sa.port_fact(text, _at_mutant(text, nth, before, after))


def test_cached_item_stores_no_input_sees():
    sp, x = f'        f4_WS_MESSAGE = "{_SP80}";', '        f4_WS_MESSAGE = "X' + " " * 79 + '";'
    init = _at(_CACHED_TXT, 1, sp, x)  # initialState's value: p0 stores the item first
    assert init and init["result"] == "store-dominates-read" and "start of p0" in init["fact"]
    before_string = _at(_CACHED_TXT, 3, sp, x)  # the STRING right after writes 'User ' over byte 0
    assert before_string and "STRING INTO f4_WS_MESSAGE" in before_string["fact"]
    assert (
        _at(_CACHED_TXT, 3, sp, '        f4_WS_MESSAGE = "' + " " * 5 + "X" + " " * 74 + '";') is None
    )  # past 'User '
    assert _at(_CACHED_TXT, 2, sp, x) is None  # p0's own store: SEND reads it later
    read_first = _CACHED_TXT.replace("        // MOVE SPACES TO WS-MESSAGE\n", "        Cobol.move(f4_WS_MESSAGE, f9_ERRMSGO, CS);\n")  # fmt: skip
    assert _at(read_first, 1, sp, x) is None  # p0 reads the initial value before storing it


def test_cached_item_read_or_fitted_wider_than_every_reader():
    wide = _at(_CACHED_TXT, 1, "        f4_WS_MESSAGE = Cobol.text(Field.alphanumeric(s_WS, 12, 80, false), CS);",
               "        f4_WS_MESSAGE = Cobol.text(Field.alphanumeric(s_WS, 12, 81, false), CS);")  # fmt: skip
    assert wide and wide["result"] == "solver-unobservable"
    fit = _at(_CACHED_TXT, 1, "        f4_WS_MESSAGE = Cobol.fit(f3_INVALID_KEY, 80);", "        f4_WS_MESSAGE = Cobol.fit(f3_INVALID_KEY, 81);")  # fmt: skip
    assert fit and fit["result"] == "solver-unobservable"
    compared = _CACHED_TXT.replace("        return 2;\n", '        if (Cobol.compare(f4_WS_MESSAGE, "A", CS) == 0) {}\n        return 2;\n')  # fmt: skip
    assert _at(compared, 1, "        f4_WS_MESSAGE = Cobol.fit(f3_INVALID_KEY, 80);", "        f4_WS_MESSAGE = Cobol.fit(f3_INVALID_KEY, 81);") is None  # fmt: skip
    wider_map = _CACHED_TXT.replace(
        "Field.alphanumeric(s_MAP, 0, 78, false)", "Field.alphanumeric(s_MAP, 0, 90, false)"
    )
    assert _at(wider_map, 1, "        f4_WS_MESSAGE = Cobol.fit(f3_INVALID_KEY, 80);", "        f4_WS_MESSAGE = Cobol.fit(f3_INVALID_KEY, 81);") is None  # fmt: skip


def test_cached_item_pack_that_reaches_only_unread_bytes():
    put = "        Cobol.putText(Field.alphanumeric(s_WS, 12, 80, false), f4_WS_MESSAGE, CS);"
    longer = _at(_CACHED_TXT, 1, put, put.replace("12, 80", "12, 81"))
    assert longer and longer["result"] == "solver-unobservable" and "bytes 92-92 of s_WS" in longer["fact"]
    shifted = _at(_CACHED_TXT, 1, put, put.replace("12, 80", "13, 80"))  # the STRING after MOVE SPACES rewrites byte 12
    assert shifted and shifted["result"] == "solver-unobservable"
    ret = "        return Field.alphanumeric(s_WS, 12, 80, false);"
    assert _at(_CACHED_TXT, 1, ret, ret.replace("12, 80", "12, 81"))
    covered = _CACHED_TXT.replace("Field.alphanumeric(s_WS, 100, 4, false)", "Field.alphanumeric(s_WS, 92, 4, false)")
    m = _at_mutant(covered, 1, put, put.replace("12, 80", "12, 81"))
    assert sa.pack_spill_unread(covered, sa.methods(covered), m) is None  # byte 92 is an item's
    # ... yet putText pads nothing and WS-MESSAGE always holds exactly 80 characters: the write copies the same bytes
    assert sa.put_text_longer(covered, sa.methods(covered), m)
    passed = _CACHED_TXT.replace("        return 2;\n", "        DetCics.put(f1_X, s_WS.bytes);\n        return 2;\n")
    m = _at_mutant(passed, 1, put, put.replace("12, 80", "12, 81"))
    assert sa.pack_spill_unread(passed, sa.methods(passed), m) is None  # the storage handed on whole
    not_cleared = _CACHED_TXT.replace(
        f'        f4_WS_MESSAGE = "{_SP80}";\n        Cobol.move(f2_GREEN', "        Cobol.move(f2_GREEN"
    )
    assert _at(not_cleared, 1, put, put.replace("12, 80", "13, 80")) is None  # the moved bytes may not be spaces


def test_cached_item_that_is_only_an_output_argument():
    got = _at(_CACHED_TXT, 2, "        f7_LILLIAN = 0L;", "        /* f7_LILLIAN = 0L; */")
    assert got and "output argument of Ceedays.call" in got["fact"]
    assert _at(_CACHED_TXT, 1, "        unpack_f7_LILLIAN();", "        /* unpack_f7_LILLIAN(); */")
    body = "        f7_LILLIAN = Cobol.num(Field.binary(s_LIL, 0, 9, 0, true, false), CS).longValue();"
    assert _at(_CACHED_TXT, 1, body, "        /* " + body.strip() + " */")
    read = _CACHED_TXT.replace("        return 2;\n", "        Cobol.store(f1_OUT, BigDecimal.valueOf(f7_LILLIAN), false, CS);\n        return 2;\n")  # fmt: skip
    assert _at(read, 2, "        f7_LILLIAN = 0L;", "        /* f7_LILLIAN = 0L; */") is None
    first_arg = _CACHED_TXT.replace("Ceedays.call(f1_DATE, f2_FMT, pack_f7_LILLIAN(), f3_FC)", "Ceedays.call(pack_f7_LILLIAN(), f2_FMT, f1_DATE, f3_FC)")  # fmt: skip
    assert _at(first_arg, 2, "        f7_LILLIAN = 0L;", "        /* f7_LILLIAN = 0L; */") is None  # an input argument
    # the Field's own shape (scale, digits) is not this rule's: a wider write could throw
    shape = "        return Field.binary(s_LIL, 0, 9, 0, true, false);"
    assert _at(_CACHED_TXT, 1, shape, shape.replace("9, 0, true", "9, 1, true")) is None


def test_a_cics_attack_builds_its_records_and_apply_refuses_them(monkeypatch, tmp_path):
    """2026-12-18: a CICS scenario's `records` passed through `try` to a harness that ignores the key, so the attack
    ran without its new record and said nothing. They are built into the trial's files now, and `--apply` (which
    writes case.json, where the key would be ignored again) leaves such a scenario to be added by hand."""
    import strengthen as st

    case = {"kind": "cics", "scenarios": [{"name": "old"}], "datasets": {"USRSEC": {"input": "usrsec.txt"}}}
    monkeypatch.setattr(st, "validate", lambda *a: None)
    monkeypatch.setattr(st, "cics_inputs", lambda c, corpus: {"USRSEC": {}})
    monkeypatch.setattr(st, "proposal_records", lambda c, inputs, p: ({"USRSEC": [b"OPS"]}, None))
    built = {}

    def with_records(c, inputs, added, work):
        built.update(added)
        return {**c, "appended": True}

    monkeypatch.setattr(st, "cics_with_records", with_records)
    plain = sa.attack_case(case, [{"name": "a", "targets": ["x"]}], None, tmp_path, tmp_path)
    assert plain["scenarios"] == [{"name": "a"}] and "appended" not in plain
    rec = [{"name": "b", "records": [{"dataset": "USRSEC", "based_on": 1, "set": {"SEC-USR-ID": "OPS"}}]}]
    trial = sa.attack_case(case, rec, None, tmp_path, tmp_path)
    assert trial["appended"] and built == {"USRSEC": [b"OPS"]} and trial["scenarios"] == [{"name": "b"}]
    with pytest.raises(SystemExit, match="CICS"):
        sa.attack_case({**case, "kind": "call", "calls": []}, rec, None, tmp_path, tmp_path)
    monkeypatch.setattr(st, "proposal_records", lambda c, inputs, p: ({}, "a record with SEC-USR-ID is already there"))
    with pytest.raises(SystemExit, match="already there"):
        sa.attack_case(case, rec, None, tmp_path, tmp_path)

    (tmp_path / "eq" / "c").mkdir(parents=True)
    (tmp_path / "eq" / "c" / "case.json").write_text(json.dumps(case), encoding="utf-8")
    monkeypatch.setattr(sa.dm, "CASES", tmp_path / "eq")
    inputs = tmp_path / "in.json"
    inputs.write_text(json.dumps(rec + [{"name": "c", "targets": ["y"]}]), encoding="utf-8")
    assert sa.apply_inputs("c", inputs) == 1
    assert [s["name"] for s in json.loads((tmp_path / "eq" / "c" / "case.json").read_text())["scenarios"]] == [
        "old",
        "c",
    ]


def test_packet_shows_the_verdict_a_re_keyed_survivor_had(monkeypatch):
    """#11193: a re-run after a translator change gives a survivor a new id; the old entry naming the same item, the
    closest line first, is the reasoning to check against the new shape."""
    monkeypatch.setattr(sa.dm, "load", lambda **_: {"c": {"survived": [{"id": "new"}]}})
    old = [
        {"id": "decl", "before": "private final Field f4_WS_MESSAGE = Field.alphanumeric(s_WS, 0, 80, false);"},
        {"id": "move", "before": 'Cobol.move("User ID NOT found...", f4_WS_MESSAGE, CS);', "verdict": "equivalent"},
        {"id": "other", "before": 'Cobol.move("x", f9_OTHER, CS);'},
        {"id": "new", "before": 'f4_WS_MESSAGE = "User ID NOT found...";'},
    ]
    monkeypatch.setattr(sa.dm, "load_survivors", lambda **_: {"c": old})
    got = [e["id"] for e in sa.earlier_verdicts("c", '        f4_WS_MESSAGE = "User ID NOT found...    ";')]
    assert got == ["move", "decl"]  # the live survivor itself and an entry on another item are not shown
    assert sa.earlier_verdicts("c", "return 0;") == []


def test_runtime_identical_put_binary_layout_and_subscript_one_stride():
    """#11193: two changes cobolrt provably ignores. putBinary reads only the field's storage, offset, length and byte
    order, so a scale change, or a digits change within the same byte length, writes the same bytes; Field.at(1, s) is
    element 1 at the same offset whatever the stride."""
    put = "        Cobol.putBinary(Field.binary(s_N, 0, 8, 0, true, false), f1_N);"
    for after, settled in (
        (put.replace("8, 0, true", "8, 1, true"), True),  # scale
        (put.replace("8, 0, true", "9, 0, true"), True),  # 8 and 9 digits: both 4 bytes
        (put.replace("8, 0, true", "10, 0, true"), False),  # 10 digits: 8 bytes
        (put.replace("8, 0, true", "4, 0, true"), False),  # 4 digits: 2 bytes
        (put.replace("true, false", "true, true"), False),  # native: byte order
        (put.replace("s_N, 0,", "s_N, 1,"), False),  # offset
        (put.replace("f1_N)", "f2_M)"), False),  # the value written
    ):
        got = sa.put_binary_layout("", {}, {"line": 1, "before": put, "after": after})
        assert (got is not None and got["result"] == "runtime-identical") is settled, after
    assert sa.put_binary_layout("", {}, {"line": 1, "before": "x = Field.binary(s_N, 0, 8, 0, true, false);",
                                         "after": "x = Field.binary(s_N, 0, 8, 1, true, false);"}) is None  # fmt: skip
    un = "        Cobol.unstring(f22_T.at(1, 80), null, null, java.util.List.of(), CS, Cobol.Into.of(f1_A));"
    assert sa.subscript_one_stride("", {}, {"line": 1, "before": un, "after": un.replace("at(1, 80)", "at(1, 81)")})
    two = un.replace("at(1, 80)", "at(2, 80)")
    assert (
        sa.subscript_one_stride("", {}, {"line": 1, "before": two, "after": two.replace("at(2, 80)", "at(2, 81)")})
        is None
    )
    assert sa.subscript_one_stride("", {}, {"line": 1, "before": un, "after": un.replace("f1_A", "f2_B")}) is None


def _clusters_ledger(monkeypatch):
    surv = [
        {
            "id": f"m{i}",
            "op": "ROR",
            "before": "if (to >= 0) return GOTO | to;",
            "after": "if (to > 0) return GOTO | to;",
        }
        for i in range(3)
    ]
    monkeypatch.setattr(sa.dm, "load", lambda **_: {"c1": {"survived": surv[:2]}, "c2": {"survived": surv[2:]}})
    monkeypatch.setattr(sa.dm, "load_survivors", lambda **_: {"c1": [{"id": "m1"}]})


def test_clusters_json_counts_only_open_survivors(monkeypatch, capsys):
    _clusters_ledger(monkeypatch)
    assert sa.cmd_clusters([], 10, as_json=True) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["total_open"] == 2
    (row,) = got["clusters"]
    assert row["survivors"] == 2 and row["cases"] == ["c1", "c2"] and row["op"] == "ROR"


def test_clusters_text_output_is_unchanged_without_json(monkeypatch, capsys):
    _clusters_ledger(monkeypatch)
    assert sa.cmd_clusters([], 10) == 0
    out = capsys.readouterr().out
    assert out.lstrip().startswith("2 (  2 cases) ROR") and not out.lstrip().startswith("{")


def test_facts_counts_already_stated_apart_from_new(tmp_path, monkeypatch, capsys):
    port = tmp_path / "det" / "c1" / "port"
    port.mkdir(parents=True)
    (port / "A.java").write_text("x\n", encoding="utf-8")
    (tmp_path / "c1").mkdir()
    (tmp_path / "c1" / "case.json").write_text('{"kind": "cics"}', encoding="utf-8")
    monkeypatch.setattr(sa.dm, "CASES", tmp_path)
    monkeypatch.setattr(sa, "det_port", lambda c, w: port)
    monkeypatch.setattr(
        sa.dm,
        "load",
        lambda **_: {"c1": {"survived": [{"id": "m1", "file": "A.java"}, {"id": "m2", "file": "A.java"}]}},
    )
    monkeypatch.setattr(sa.dm, "stated", lambda c: {"m1": {}})
    monkeypatch.setattr(sa, "port_fact", lambda t, s, k=None: {"result": "inert-image", "fact": "f"})
    assert sa.cmd_facts("c1", tmp_path) == 0
    assert "settle 2 of 2 survivors (1 not yet stated, 1 already stated;" in capsys.readouterr().out
    written = sa.load_attempts(tmp_path)
    settled = sa.settle("c1", tmp_path, [{"id": "m3", "file": "A.java"}])[0]  # the dry run's call (#11660)
    assert list(settled) == ["m3"]
    assert sa.load_attempts(tmp_path) == written


def test_facts_blames_the_solver_only_when_it_was_asked(tmp_path, monkeypatch, capsys):
    port = tmp_path / "det" / "c1" / "port"
    port.mkdir(parents=True)
    (port / "A.java").write_text("x\n", encoding="utf-8")
    (tmp_path / "c1").mkdir()
    (tmp_path / "c1" / "case.json").write_text('{"kind": "cics"}', encoding="utf-8")
    monkeypatch.setattr(sa.dm, "CASES", tmp_path)
    monkeypatch.setattr(sa, "det_port", lambda c, w: port)
    monkeypatch.setattr(sa.dm, "load", lambda **_: {"c1": {"survived": [{"id": "m1", "file": "A.java"}]}})
    monkeypatch.setattr(sa, "port_fact", lambda t, s, k=None: None)
    monkeypatch.setattr(sa, "solver_paragraphs", lambda c, w: None)
    monkeypatch.setattr(sa.dm, "stated", lambda c: {})
    sa.cmd_facts("c1", tmp_path)
    assert "no branch_solver" not in capsys.readouterr().out  # nothing stated, so the solver was never asked
    monkeypatch.setattr(sa.dm, "stated", lambda c: {"m1": {}})
    sa.cmd_facts("c1", tmp_path)
    assert "no branch_solver" in capsys.readouterr().out


def test_the_goto_guard_needs_no_label_but_not_the_perform_flow(monkeypatch):
    # a program whose PERFORM flow is open (a PERFORM target returns) still has `to >= 0` never hold with no label:
    # a mutant that only narrows or drops the guard is inert, and one that needs the flow facts stays open
    monkeypatch.setattr(sa, "_no_label_flow", lambda *a, **k: None)
    spans = sa.methods(FLOW_PORT)
    for after in ("if (to >= 1) return GOTO | to;", "if (to > 0) return GOTO | to;", "/* dead */"):
        fact = sa.flow_plumbing(FLOW_PORT, spans, _flow_mutant("if (to >= 0) return", after))
        assert fact and fact["result"] == "flow-plumbing", after
    assert (
        sa.flow_plumbing(FLOW_PORT, spans, _flow_mutant("if (performThru[d] == i) {", "if (performThru[d] != i) {"))
        is None
    )
    put = FLOW_PORT.replace("int to = ", 'handlers.put("A", 0); int to = ')  # paragraph 0 is a label: `>= 1` drops it
    assert (
        sa.flow_plumbing(put, sa.methods(put), _flow_mutant("if (to >= 0) return", "if (to >= 1) return GOTO | to;"))
        is None
    )


_WRITEQ = 'CicsTask.TsResult ts1 = task.writeqTs("PCLOG".strip(),'


def _guard_fact(port, after):
    line = next(k for k, ln in enumerate(port.splitlines(), 1) if "if (to >= 0) return" in ln)
    mutant = {**_flow_mutant("if (to >= 0) return", after), "line": line}
    return sa.flow_plumbing(port, sa.methods(port), mutant)


@pytest.mark.parametrize(
    "rhs",
    [
        'CicsTask.TsResult ts1 = task.writeqTs("Q".strip(),',
        'CicsTask.LinkResult ts1 = task.link("P".strip(),',
        'int[] ts1 = task.planned("SEND-TEXT", "-"); x(',
    ],
)
def test_a_guard_whose_command_raises_no_ignorable_condition_never_runs(rhs):
    port = FLOW_PORT.replace(_WRITEQ, rhs)
    assert port != FLOW_PORT
    for after in ("if (to < 0) return GOTO | to;", "if (!(to >= 0)) return GOTO | to;"):
        fact = _guard_fact(port, after)
        assert fact and "never assigned" in fact["fact"], after


@pytest.mark.parametrize(
    "rhs",
    [
        "CicsTask.Received ts1 = task.receive(",  # EOC, ignored by default
        "CicsTask.Received ts1 = task.converse(",
        "int ts1 = task.delayOrInvreq(",  # EXPIRED
        "int ts1 = task.post(",
        'int[] ts1 = task.planned("DELAY", "-"); x(',
        'int[] ts1 = task.planned("RECEIVE-MAP", "-"); x(',
        'int[] ts1 = task.planned("NO-SUCH-COMMAND", "-"); x(',
        "CicsTask.TsResult ts1 = other(",
    ],
)
def test_a_guard_on_a_command_that_may_raise_an_ignorable_condition_stays_open(rhs):
    port = FLOW_PORT.replace(_WRITEQ, rhs)
    assert port != FLOW_PORT
    assert _guard_fact(port, "if (to < 0) return GOTO | to;") is None


def test_a_label_or_a_moved_line_keeps_the_guard_open():
    after = "if (to < 0) return GOTO | to;"
    for label in ('handlers.put("A", 1); ', 'task.handleAbend("LOG-B"); ', 'task.ignoreCondition(handlers, "EOC"); '):
        assert _guard_fact(FLOW_PORT.replace("int to = ", label + "int to = "), after) is None, label
    received = FLOW_PORT.replace(_WRITEQ, _WRITEQ + " x);\n        ts1 = task.receive(")
    assert _guard_fact(received, after) is None  # any assignment of the RESP counts
    spans = sa.methods(FLOW_PORT)
    moved = {**_flow_mutant("if (to >= 0) return", after)}
    moved["line"] += 1  # the ledger's line is not the guard in this port
    assert sa.flow_plumbing(FLOW_PORT, spans, moved) is None


def test_a_guard_above_every_label_index_takes_the_same_jumps():
    at_one = FLOW_PORT.replace("int to = ", 'handlers.put("A", 1); int to = ')
    abend = FLOW_PORT.replace("int to = ", 'task.handleAbend("LOG-B"); int to = ')
    for port in (at_one, abend):
        for after in ("if (to > 0) return GOTO | to;", "if (to >= 1) return GOTO | to;"):
            fact = _guard_fact(port, after)
            assert fact and "1 at the lowest" in fact["fact"], after
        for after in (
            "if (to >= 2) return GOTO | to;",
            "if (to > 1) return GOTO | to;",
            "if (to < 0) return GOTO | to;",
        ):
            assert _guard_fact(port, after) is None, after
    for label in ('handlers.put("A", NEXT); ', "task.handleAbend(name); ", 'task.handleAbend("ELSEWHERE"); '):
        port = at_one.replace("int to = ", label + "int to = ")
        assert _guard_fact(port, "if (to >= 1) return GOTO | to;") is None, label


def test_push_pop_handle_and_handle_aid_copies_of_an_unput_map_leave_no_label():
    """PUSH / POP HANDLE copy `handlers` and restore the copy: with no `put` it stays empty (#11612)."""

    def before_guard(port, statement):
        return port.replace("int to = ", statement + "\n                int to = ")

    mutants = ("if (to > 0) return GOTO | to;", "if (to >= 1) return GOTO | to;", "if (to < 0) return GOTO | to;")
    port = before_guard(
        FLOW_PORT,
        "pushed.push(new DetCics.Handlers(handlers, aids)); handlers.clear(); pushed.pop().restore(handlers, aids);",
    )
    for after in mutants:
        assert _guard_fact(port, after), after
    popped = port.replace(_WRITEQ, "int ts1 = DetCics.resp(task.popHandle(")
    assert popped != port
    assert _guard_fact(popped, "if (!(to >= 0)) return GOTO | to;")
    for leak in ("other.restore(handlers);", "keep(handlers);", "keep(to);"):
        for after in mutants:
            assert _guard_fact(before_guard(port, leak), after) is None, (leak, after)
    put = before_guard(port, 'handlers.put("A", 1);')
    assert _guard_fact(put, "if (to < 0) return GOTO | to;") is None  # a label: `to` can be its paragraph
    received = port.replace(_WRITEQ, "CicsTask.Received ts1 = task.receive(")
    assert received != port
    for after in ("if (to < 0) return GOTO | to;", "if (!(to >= 0)) return GOTO | to;"):
        assert _guard_fact(received, after) is None, after  # EOC is ignored by default: the mutant would jump


def test_no_harness_fault_plans_an_ignorable_condition_on_a_command_the_guard_fact_settles():
    import equivalence_cics_faults as ecf

    for command, conds in ecf.UI_FAULT_CONDITIONS.items():
        if set(conds) & set(sa._IGNORED_BY_DEFAULT):
            assert "RECEIVE" in command or command in {"DELAY", "POST", "CONVERSE"}, command
    assert not sa._NEVER_IGNORABLE & {"receive", "mapInputResp", "converse", "delay", "delayOrInvreq", "post"}


def test_a_raw_field_gives_a_numeric_display_item_non_digit_data():
    import strengthen as st

    fields = [
        {"name": "ACCT-ID", "pic": "9(3)", "usage": "DISPLAY", "offset": 0, "bytes": 3},
        {"name": "NAME", "pic": "X(4)", "usage": "DISPLAY", "offset": 3, "bytes": 4},
    ]
    inputs = {"F": {"fields": fields, "records": [b"123ABCD"], "spec": {}}}
    case = {"datasets": {"F": {}}}
    base = {"dataset": "F", "based_on": 1}
    rec, bad = st.build_record(case, inputs, {**base, "set": {"NAME": "ZZ"}, "raw": {"ACCT-ID": "9X"}})
    assert bad is None and rec == b"9X ZZ  "
    rec, bad = st.build_record(case, inputs, {**base, "set": {"ACCT-ID": "9X"}})
    assert rec is None and "not a number" in bad
    rec, bad = st.build_record(case, inputs, {**base, "set": {"ACCT-ID": 5}, "raw": {"ACCT-ID": "9X"}})
    assert rec is None and "both set and raw" in bad
    rec, bad = st.build_record(case, inputs, {**base, "raw": {"NOPE": "1"}})
    assert rec is None and "no field" in bad


# ---- GG_RETURN_CODE by case kind (#11612) ----
_RC_DECL_LINE = "    private final Field f70_GG_RETURN_CODE = Field.binary(s_GG_RETURN_CODE, 0, 4, 0, true, false);"
_RC_COPY_LINE = (
    "        System.arraycopy(IMAGE_s_GG_RETURN_CODE, 0, s_GG_RETURN_CODE.bytes, 0, IMAGE_s_GG_RETURN_CODE.length);"
)
_RC_TXT = f"""public class P {{
    private static final byte[] IMAGE_s_GG_RETURN_CODE = Base64.getDecoder().decode(String.join("",
            "AAE="));
    private final Storage s_GG_RETURN_CODE = new Storage(IMAGE_s_GG_RETURN_CODE.length);
{_RC_DECL_LINE}
    private void initialState() {{
        s_GG_RETURN_CODE.unalias();
{_RC_COPY_LINE}
    }}
    public int runProgram() {{
        initialState();
        return Cobol.num(f70_GG_RETURN_CODE, CS).intValue();
    }}
    public void runTask(CicsTask task) {{
        initialState();
    }}
    public int runBatch(List<Dd> dds, String parm) {{
        initialState();
        return Cobol.num(f70_GG_RETURN_CODE, CS).intValue();
    }}
}}
"""


def _rc(text, before, after, kind="cics"):
    line = next(i for i, ln in enumerate(text.splitlines(), 1) if ln == before)
    got = sa.port_fact(text, {"line": line, "before": before, "after": after}, kind)
    return got["result"] if got else None


def test_return_code_shadow_edits_are_settled_for_a_cics_case_11612():
    for a, b in [
        ("0, 4", "0, 3"),
        ("0, 4", "0, 5"),
        ("0, 4", "1, 4"),
        ("4, 0, true", "4, 1, true"),
        ("true, false", "false, true"),
    ]:
        assert _rc(_RC_TXT, _RC_DECL_LINE, _RC_DECL_LINE.replace(a, b)) == "return-code-unread", (a, b)
    assert _rc(_RC_TXT, _RC_COPY_LINE, "        /* " + _RC_COPY_LINE.strip() + " */") == "return-code-unread"
    assert (
        _rc(_RC_TXT, _RC_COPY_LINE, _RC_COPY_LINE.replace("IMAGE_s_GG_RETURN_CODE.length);", "2);"))
        == "return-code-unread"
    )


def test_return_code_shadow_is_withheld_outside_a_cics_case_or_out_of_bounds_11612():
    edit = _RC_DECL_LINE.replace("0, 4", "0, 3")
    assert _rc(_RC_TXT, _RC_DECL_LINE, edit, kind="batch") is None
    assert _rc(_RC_TXT, _RC_DECL_LINE, edit, kind="call") is None
    assert _rc(_RC_TXT, _RC_DECL_LINE, edit, kind=None) is None
    assert (
        _rc(
            _RC_TXT,
            _RC_DECL_LINE,
            "    private final Field f70_GG_RETURN_CODE = Field.binary(other, 0, 4, 0, true, false);",
        )
        is None
    )
    assert _rc(_RC_TXT, _RC_COPY_LINE, _RC_COPY_LINE.replace("bytes, 0,", "bytes, 1,")) is None  # throws
    assert (
        _rc(_RC_TXT, _RC_COPY_LINE, _RC_COPY_LINE.replace("IMAGE_s_GG_RETURN_CODE.length);", "3);")) is None
    )  # longer than the image
    assert _rc(_RC_TXT, _RC_COPY_LINE, _RC_COPY_LINE.replace("0, s_GG", "9, s_GG")) is None


def test_return_code_shadow_is_withheld_when_a_task_path_reads_or_calls_it_11612():
    edit = _RC_DECL_LINE.replace("0, 4", "0, 3")
    read = _RC_TXT.replace(
        "        initialState();\n    }\n    public int runBatch",
        "        initialState();\n        Cobol.num(f70_GG_RETURN_CODE, CS);\n    }\n    public int runBatch",
    )
    assert read != _RC_TXT and _rc(read, _RC_DECL_LINE, edit) is None  # read in runTask
    called = _RC_TXT.replace(
        "    public void runTask(CicsTask task) {\n",
        "    public void runTask(CicsTask task) {\n        runProgram();\n",
    )
    assert called != _RC_TXT and _rc(called, _RC_DECL_LINE, edit) is None


def test_commarea_names_takes_a_table_field_and_each_occurrence_11193(monkeypatch, tmp_path):
    import types

    import strengthen as st

    def fields(corpus, case, occurrences=False):
        names = ["ID", "KEY(1)", "KEY(2)"] if occurrences else ["ID", "KEY"]
        return [{"name": n} for n in names]

    monkeypatch.setattr(st, "eq_cics", lambda: types.SimpleNamespace(commarea_fields=fields))
    names = st.commarea_names({"kind": "cics", "commarea": {"segments": []}}, tmp_path)
    assert names == {"ID", "KEY", "KEY(1)", "KEY(2)"}


_STANDALONE = (
    "class Epsx {\n"
    "    public int runProgram() {\n"
    "        initialState();\n"
    "        perform(0, 4);\n"
    "        return 0;\n"
    "    }\n"
    "    public int handleCall(Dto epspdata) {\n"
    "        initialState();\n"
    "        perform(0, 4);\n"
    "        return 0;\n"
    "    }\n"
    "}\n"
)


def _standalone(text=_STANDALONE, line=4, before="        perform(0, 4);", after="        perform(1, 4);", kind="call"):
    return (sa.port_fact(text, {"line": line, "before": before, "after": after}, kind) or {}).get("result")


def test_standalone_entry_of_a_called_program_with_using_has_no_run_11664():
    assert _standalone() == "standalone-entry"  # changed range start
    assert _standalone(after="        /* deleted */") == "standalone-entry"
    assert _standalone(line=3, before="        initialState();", after="        /* deleted */") == "standalone-entry"
    assert "standalone-entry" in sa.dm.ATTACK_SETTLED
    assert "standalone-entry" in sa._UNREACHABLE_RESULTS


def test_standalone_entry_is_not_settled_on_any_doubt_11664():
    assert _standalone(line=9) != "standalone-entry"  # the same statement in handleCall
    assert _standalone(_STANDALONE.replace("handleCall(Dto epspdata)", "handleCall()")) != "standalone-entry"
    assert _standalone(_STANDALONE.replace("handleCall(", "other(")) != "standalone-entry"
    called = _STANDALONE.replace(
        "    public int handleCall", "    void go() {\n        runProgram();\n    }\n    public int handleCall"
    )
    assert _standalone(called) != "standalone-entry"
    for kind in ("batch", "cics", None):
        assert _standalone(kind=kind) != "standalone-entry"


# ---- group-typing glue (#10822 made --groups the default): pack_/unpack_ helpers and typed starting values ----------
GLUE = '''public class GlueService {
    private static final byte[] IMAGE_s_G = Base64.getDecoder().decode(String.join("",
        "ICAgICAgICAgICAgICAgICAgICA="));
    private final Storage s_G = new Storage(IMAGE_s_G.length);
    private String f2_G_A;  // G-A PIC X(04)
    private String f3_G_B;  // G-B PIC X(04)
    private BigDecimal f4_G_N;  // G-N PIC 9(02)

    private void initialState() {
        System.arraycopy(IMAGE_s_G, 0, s_G.bytes, 0, IMAGE_s_G.length);
        f2_G_A = "    ";
    }

    private Field pack_f1_G() {
        Cobol.putText(Field.alphanumeric(s_G, 0, 4, false), f2_G_A, CS);
        Cobol.putText(Field.alphanumeric(s_G, 4, 4, false), f3_G_B, CS);
        Cobol.store(Field.zoned(s_G, 8, 2, 0, false, false, false), f4_G_N, false, CS);
        Cobol.putText(Field.alphanumeric(s_G, 10, 4, false), f2_G_A, CS);
        return f1_G;
    }

    private void unpack_f1_G() {
        f2_G_A = Cobol.text(Field.alphanumeric(s_G, 0, 4, false), CS);
        f3_G_B = Cobol.text(Field.alphanumeric(s_G, 4, 4, false), CS);
    }
}
'''


def _glue_mutant(before: str, after: str) -> dict:
    line = next(i for i, ln in enumerate(GLUE.splitlines(), 1) if ln.strip() == before.strip())
    return {"line": line, "before": before, "after": after}


@pytest.mark.parametrize(
    ("before", "after", "settled"),
    [
        # longer text write, the spill (byte 4) rewritten by the next statement: nothing can see it
        ("Cobol.putText(Field.alphanumeric(s_G, 0, 4, false), f2_G_A, CS);",
         "Cobol.putText(Field.alphanumeric(s_G, 0, 5, false), f2_G_A, CS);", True),
        # a spill over the zoned item that the next statement rewrites
        ("Cobol.putText(Field.alphanumeric(s_G, 4, 4, false), f3_G_B, CS);",
         "Cobol.putText(Field.alphanumeric(s_G, 4, 6, false), f3_G_B, CS);", True),
        # the spill reaches past what the later statements write (bytes 14-15): seen
        ("Cobol.putText(Field.alphanumeric(s_G, 10, 4, false), f2_G_A, CS);",
         "Cobol.putText(Field.alphanumeric(s_G, 10, 6, false), f2_G_A, CS);", False),
        # moved, not longer: its own bytes change
        ("Cobol.putText(Field.alphanumeric(s_G, 0, 4, false), f2_G_A, CS);",
         "Cobol.putText(Field.alphanumeric(s_G, 1, 4, false), f2_G_A, CS);", False),
        # a zoned write made longer shifts its digits: never this fact
        ("Cobol.store(Field.zoned(s_G, 8, 2, 0, false, false, false), f4_G_N, false, CS);",
         "Cobol.store(Field.zoned(s_G, 8, 3, 0, false, false, false), f4_G_N, false, CS);", False),
    ],
)
def test_a_longer_pack_write_whose_spill_the_same_helper_rewrites_is_unobservable(before, after, settled):
    fact = sa.pack_neighbor_overwrite(GLUE, sa.methods(GLUE), _glue_mutant(before, after))
    assert bool(fact) is settled
    if settled:
        assert fact["result"] == "solver-unobservable"


def test_a_longer_pack_write_past_the_storage_end_is_seen():
    """The image is 20 bytes: a write reaching byte 20 fails at run time, which a test sees."""
    old, new = "Field.alphanumeric(s_G, 10, 4, false), f2_G_A", "Field.alphanumeric(s_G, 16, 4, false), f2_G_A"
    text = GLUE.replace(old, new)
    m = {"before": "Cobol.putText(Field.alphanumeric(s_G, 16, 4, false), f2_G_A, CS);",
         "after": "Cobol.putText(Field.alphanumeric(s_G, 16, 5, false), f2_G_A, CS);"}
    m["line"] = next(i for i, ln in enumerate(text.splitlines(), 1) if ln.strip() == m["before"])
    assert sa.pack_neighbor_overwrite(text, sa.methods(text), m) is None


def test_glue_item_names_the_item_record_and_group_of_each_glue_line():
    pack = _glue_mutant("Cobol.putText(Field.alphanumeric(s_G, 4, 4, false), f3_G_B, CS);", "/* DEL */")
    unpack = _glue_mutant("f3_G_B = Cobol.text(Field.alphanumeric(s_G, 4, 4, false), CS);", "/* DEL */")
    init = _glue_mutant('f2_G_A = "    ";', 'f2_G_A = "X   ";')
    assert sa.glue_item(GLUE, pack) == ("G-B", "G", "G")
    assert sa.glue_item(GLUE, unpack) == ("G-B", "G", "G")
    assert sa.glue_item(GLUE, init) == ("G-A", "G", None)
    assert sa.glue_item(GLUE, {**init, "line": init["line"] + 1}) is None  # moved: other code


def test_glue_of_an_unread_item_is_settled_only_when_its_helper_cannot_run():
    unpack = _glue_mutant("f3_G_B = Cobol.text(Field.alphanumeric(s_G, 4, 4, false), CS);", "/* DEL */")
    pack = _glue_mutant("Cobol.putText(Field.alphanumeric(s_G, 4, 4, false), f3_G_B, CS);", "/* DEL */")
    init = _glue_mutant('f2_G_A = "    ";', 'f2_G_A = "X   ";')
    assert sa.glue_unread_fact(GLUE, unpack, {("G", "G-B")})["result"] == "solver-unread"
    assert sa.glue_unread_fact(GLUE, init, {("G", "G-A")})["result"] == "solver-unread"
    assert sa.glue_unread_fact(GLUE, unpack, {("G", "G-A")}) is None  # another item unread
    # a pack line also needs its group unread: a used group runs the helper, and the write lands in bytes it shows
    assert sa.glue_unread_fact(GLUE, pack, {("G", "G-B")}) is None
    assert sa.glue_unread_fact(GLUE, pack, {("G", "G-B"), ("G", "G")})["result"] == "solver-unread"


# #12394: a program that builds a fresh COMMAREA (C) and fills a date group (D) by a whole-group MOVE. C-TO and C-N
# only ever hold their starting value; C-USER is set from the screen; C is written by the pack helper alone and only
# handed out at the XCTL. The image: 4 spaces, "0", 4 spaces, 4 spaces (EBCDIC); D is 4 bytes of spaces.
PACKED = '''public class PackService {
    private static final byte[] IMAGE_s_C = Base64.getDecoder().decode(String.join("",
        "QEBAQPBAQEBAQEBAQA=="));
    private static final byte[] IMAGE_s_D = Base64.getDecoder().decode(String.join("",
        "QEBAQA=="));
    private final Storage s_C = new Storage(IMAGE_s_C.length);
    private final Storage s_D = new Storage(IMAGE_s_D.length);
    private final Field f1_C = Field.group(s_C, 0, 13);
    private final Field f5_D = Field.group(s_D, 0, 4);
    private String f2_C_TO;  // C-TO PIC X(04)
    private BigDecimal f3_C_N;  // C-N PIC 9(01)
    private String f4_C_USER;  // C-USER PIC X(08)
    private String f6_D_YY;  // D-YY PIC X(04)

    private void initialState() {
        System.arraycopy(IMAGE_s_C, 0, s_C.bytes, 0, IMAGE_s_C.length);
        System.arraycopy(IMAGE_s_D, 0, s_D.bytes, 0, IMAGE_s_D.length);
        f2_C_TO = "    ";
        f3_C_N = new BigDecimal("0");
        f4_C_USER = "        ";
        f6_D_YY = "    ";
    }

    private Field pack_f1_C() {
        Cobol.putText(Field.alphanumeric(s_C, 0, 4, false), f2_C_TO, CS);
        Cobol.store(Field.zoned(s_C, 4, 1, 0, false, false, false), f3_C_N, false, CS);
        Cobol.putText(Field.alphanumeric(s_C, 5, 8, false), f4_C_USER, CS);
        return f1_C;
    }

    private Field pack_f5_D() {
        Cobol.putText(Field.alphanumeric(s_D, 0, 4, false), f6_D_YY, CS);
        return f5_D;
    }

    private void unpack_f5_D() {
        f6_D_YY = Cobol.text(Field.alphanumeric(s_D, 0, 4, false), CS);
    }

    public void run(CicsTask task) {
        f3_C_N = BigDecimal.ZERO;
        f4_C_USER = task.input("USERIDI");
        pack_f5_D();
        Cobol.move(DetCics.currentDate(task.now()), f5_D, CS);
        unpack_f5_D();
        pack_f1_C();
        String xr1 = task.xctl("N", out_C(f1_C.storage(), f1_C.offset()), null, Cobol.commarea(f1_C, 13).bytes);
    }
}
'''


def _packed(before: str, after: str, text: str = PACKED) -> dict:
    line = next(i for i, ln in enumerate(text.splitlines(), 1) if ln.strip() == before.strip())
    return {"line": line, "before": before, "after": after}


_TO = "Cobol.putText(Field.alphanumeric(s_C, 0, 4, false), f2_C_TO, CS);"
_N = "Cobol.store(Field.zoned(s_C, 4, 1, 0, false, false, false), f3_C_N, false, CS);"
_USER = "Cobol.putText(Field.alphanumeric(s_C, 5, 8, false), f4_C_USER, CS);"
_YY = "Cobol.putText(Field.alphanumeric(s_D, 0, 4, false), f6_D_YY, CS);"


@pytest.mark.parametrize(
    ("before", "after", "settled"),
    [
        (_TO, f"/* {_TO} */", True),  # deleted: the bytes already hold its spaces
        (_TO, _TO.replace("s_C, 0, 4", "s_C, 1, 4"), True),  # moved right: byte 4 is rewritten by C-N's write
        (_TO, _TO.replace("s_C, 0, 4", "s_C, 0, 2"), True),  # shorter: the rest still holds spaces
        (_N, f"/* {_N} */", True),  # a zoned zero, assigned only zero (BigDecimal.ZERO counts)
        (_N, _N.replace("s_C, 4, 1", "s_C, 4, 2"), True),  # its spill (byte 5) is rewritten by C-USER's write
        (_USER, f"/* {_USER} */", False),  # C-USER is set from input: not a constant
        (_TO, _TO.replace("s_C, 0, 4", "s_C, 10, 4"), False),  # past the storage's end
    ],
)
def test_a_pack_write_of_a_field_that_never_changes_into_pack_only_storage_is_unobservable(before, after, settled):
    fact = sa.pack_constant_field(PACKED, sa.methods(PACKED), _packed(before, after))
    assert bool(fact) is settled
    if settled:
        assert fact["result"] == "solver-unobservable"


def test_a_constant_field_is_not_one_when_the_storage_takes_other_writes():
    """A MOVE into the COMMAREA group (the incoming COMMAREA copied in) writes bytes the pack helper does not: the
    constant's bytes may hold anything then."""
    moved_in = "        Cobol.move(task.commarea(), f1_C, CS);\n        pack_f1_C();\n"
    text = PACKED.replace("        pack_f1_C();\n", moved_in)
    assert sa.pack_constant_field(text, sa.methods(text), _packed(_TO, f"/* {_TO} */", text)) is None


def test_a_constant_field_is_not_one_when_any_statement_gives_it_another_value():
    text = PACKED.replace("        f3_C_N = BigDecimal.ZERO;\n", '        f2_C_TO = "CC00";\n')
    assert sa.pack_constant_field(text, sa.methods(text), _packed(_TO, f"/* {_TO} */", text)) is None


@pytest.mark.parametrize(
    ("before", "after", "settled"),
    [
        (_YY, f"/* {_YY} */", True),  # deleted: the MOVE writes all four bytes next
        (_YY, _YY.replace("s_D, 0, 4", "s_D, 1, 3"), True),  # moved inside the group
        (_YY, _YY.replace("s_D, 0, 4", "s_D, 1, 4"), False),  # moved out of the group's four bytes
        ("pack_f5_D();", "/* pack_f5_D(); */", True),  # the call itself deleted at a site the MOVE follows
    ],
)
def test_a_pack_whose_every_call_a_whole_group_move_follows_is_unobservable(before, after, settled):
    fact = sa.pack_overwritten(PACKED, sa.methods(PACKED), _packed(before, after))
    assert bool(fact) is settled
    if settled:
        assert fact["result"] == "solver-unobservable"


def test_a_pack_is_not_overwritten_when_the_move_reads_its_own_bytes():
    text = PACKED.replace(
        "Cobol.move(DetCics.currentDate(task.now()), f5_D, CS);", "Cobol.move(Cobol.text(f5_D, CS).trim(), f5_D, CS);"
    )
    assert sa.pack_overwritten(text, sa.methods(text), _packed(_YY, f"/* {_YY} */", text)) is None


def test_a_pack_is_not_overwritten_when_another_call_is_not_followed_by_the_move():
    again = '        pack_f1_C();\n        pack_f5_D();\n        f6_D_YY = task.input("X");\n'
    text = PACKED.replace("        pack_f1_C();\n", again)
    assert sa.pack_overwritten(text, sa.methods(text), _packed(_YY, f"/* {_YY} */", text)) is None


# A program that carries its COMMAREA through (C2): MOVE DFHCOMMAREA TO the group, wrapped by pack / unpack; C2-FROM
# is only ever set from its bytes; C2-USER is set by the program; C2-ID (bytes 12-14) is an untyped zoned item.
CARRIED = '''public class CarryService {
    private static final byte[] IMAGE_s_C2 = Base64.getDecoder().decode(String.join("",
        "QEBAQEBAQEBAQEBA8PDw"));
    private final Storage s_C2 = new Storage(IMAGE_s_C2.length);
    private final Field f1_C2 = Field.group(s_C2, 0, 15);
    private final Field f4_C2_ID = Field.zoned(s_C2, 12, 3, 0, false, false, false);
    private String f2_C2_FROM;  // C2-FROM PIC X(04)
    private String f3_C2_USER;  // C2-USER PIC X(08)

    private void initialState() {
        System.arraycopy(IMAGE_s_C2, 0, s_C2.bytes, 0, IMAGE_s_C2.length);
        f2_C2_FROM = "    ";
        f3_C2_USER = "        ";
    }

    private Field pack_f1_C2() {
        Cobol.putText(Field.alphanumeric(s_C2, 0, 4, false), f2_C2_FROM, CS);
        Cobol.putText(Field.alphanumeric(s_C2, 4, 8, false), f3_C2_USER, CS);
        return f1_C2;
    }

    private void unpack_f1_C2() {
        f2_C2_FROM = Cobol.text(Field.alphanumeric(s_C2, 0, 4, false), CS);
        f3_C2_USER = Cobol.text(Field.alphanumeric(s_C2, 4, 8, false), CS);
    }

    public void run(CicsTask task) {
        pack_f1_C2();
        Cobol.move(f9_DFHCOMMAREA.ref(1, 15), f1_C2, CS);
        unpack_f1_C2();
        f3_C2_USER = Cobol.fit(Funcs.upperCase(task.input("U")), 8);
        pack_f1_C2();
        task.returnTransid("T", out_C2(f1_C2.storage(), f1_C2.offset()), null, Cobol.commarea(f1_C2, 15).bytes);
    }
}
'''

_FROM = "Cobol.putText(Field.alphanumeric(s_C2, 0, 4, false), f2_C2_FROM, CS);"
_USER2 = "Cobol.putText(Field.alphanumeric(s_C2, 4, 8, false), f3_C2_USER, CS);"


def test_a_deleted_pack_write_of_a_carried_field_copies_what_is_there():
    fact = sa.pack_synced_delete(CARRIED, sa.methods(CARRIED), _packed(_FROM, f"/* {_FROM} */", CARRIED))
    assert fact and fact["result"] == "solver-unobservable"


@pytest.mark.parametrize(
    "change",
    [
        # the program sets the field: its bytes lag it until the pack
        ('        pack_f1_C2();\n        task.', '        f2_C2_FROM = "CA00";\n        pack_f1_C2();\n        task.'),
        # a MOVE into the group that unpack does not follow at once
        ("        unpack_f1_C2();\n        f3", "        f3"),
        # an untyped item over the field's bytes (a REDEFINES)
        ("    private final Field f4_C2_ID", "    private final Field f5_C2_X = Field.alphanumeric(s_C2, 2, 2, false);\n"
         "    private final Field f4_C2_ID"),
    ],
)
def test_a_carried_field_is_not_in_sync_when_anything_else_reaches_its_bytes(change):
    text = CARRIED.replace(*change)
    assert text != CARRIED
    assert sa.pack_synced_delete(text, sa.methods(text), _packed(_FROM, f"/* {_FROM} */", text)) is None


def test_a_deleted_pack_write_of_a_field_the_program_sets_is_not_settled():
    assert sa.pack_synced_delete(CARRIED, sa.methods(CARRIED), _packed(_USER2, f"/* {_USER2} */", CARRIED)) is None


@pytest.mark.parametrize(
    ("before", "after", "settled"),
    [
        # always exactly 4 characters (a literal, its own bytes): the 5-byte write copies the same 4
        (_FROM, _FROM.replace("s_C2, 0, 4", "s_C2, 0, 5"), True),
        # set by Cobol.fit(..., 8): exactly 8
        (_USER2, _USER2.replace("s_C2, 4, 8", "s_C2, 4, 9"), True),
        # moved, not longer
        (_FROM, _FROM.replace("s_C2, 0, 4", "s_C2, 1, 4"), False),
        # past the storage's end
        (_USER2, _USER2.replace("s_C2, 4, 8", "s_C2, 4, 12"), False),
    ],
)
def test_a_longer_put_text_of_a_field_of_fixed_width_writes_the_same_bytes(before, after, settled):
    fact = sa.put_text_longer(CARRIED, sa.methods(CARRIED), _packed(before, after, CARRIED))
    assert bool(fact) is settled


def test_a_longer_put_text_is_not_settled_when_the_field_can_hold_more():
    text = CARRIED.replace("Cobol.fit(Funcs.upperCase(task.input(\"U\")), 8)", "Funcs.upperCase(task.input(\"U\"))")
    m = _packed(_USER2, _USER2.replace("s_C2, 4, 8", "s_C2, 4, 9"), text)
    assert sa.put_text_longer(text, sa.methods(text), m) is None


_UNFROM = "f2_C2_FROM = Cobol.text(Field.alphanumeric(s_C2, 0, 4, false), CS);"


def test_a_longer_unpack_read_of_a_field_only_packed_again_reaches_nothing():
    m = _packed(_UNFROM, _UNFROM.replace("s_C2, 0, 4", "s_C2, 0, 5"), CARRIED)
    fact = sa.unpack_longer_unread(CARRIED, sa.methods(CARRIED), m)
    assert fact and fact["result"] == "solver-unobservable"


@pytest.mark.parametrize(
    ("change", "after"),
    [
        # the field is compared: its extra character is seen
        (("        pack_f1_C2();\n        task.", '        if (f2_C2_FROM.equals("CA00")) f3_C2_USER = "X       ";\n'
          "        pack_f1_C2();\n        task."), "s_C2, 0, 5"),
        # moved, not longer
        (("", ""), "s_C2, 1, 4"),
        # past the storage's end
        (("", ""), "s_C2, 0, 16"),
    ],
)
def test_a_longer_unpack_read_is_left_to_a_run_when_anything_else_can_see_it(change, after):
    text = CARRIED.replace(*change) if change[0] else CARRIED
    m = _packed(_UNFROM, _UNFROM.replace("s_C2, 0, 4", after), text)
    assert sa.unpack_longer_unread(text, sa.methods(text), m) is None


@pytest.mark.parametrize("budget, minutes_per_step, settled, left", [
    (None, 100, ["a1", "a2", "b1"], []),
    (0, 1, [], ["a1", "a2", "b1"]),  # spent before the first corpus: nothing is translated
    (5, 6, ["a1"], ["a2", "b1"]),  # spent between two cases of one corpus
    (10, 7, ["a1", "a2"], ["b1"]),  # spent between corpora: the second is not translated
])  # fmt: skip
def test_facts_all_starts_nothing_past_its_budget_and_names_what_is_left(
    tmp_path, monkeypatch, capsys, budget, minutes_per_step, settled, left
):
    """#12392: the nightly's state step was killed at its limit, losing the list of what it had not reached."""
    now, ran, translated = [0.0], [], []

    def spend():
        now[0] += minutes_per_step * 60

    for case in ("a1", "a2", "b1"):
        (tmp_path / case).mkdir()
        (tmp_path / case / "case.json").write_text(json.dumps({"corpus": case[0]}), encoding="utf-8")
    monkeypatch.setattr(sa.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(sa.dm, "CASES", tmp_path)
    monkeypatch.setattr(sa.dm, "load", lambda: {c: {"survived": [{"id": "x"}]} for c in ("a1", "a2", "b1")})
    monkeypatch.setattr(sa.dm, "load_survivors", dict)
    monkeypatch.setattr(sa.dm, "translate", lambda batch, work: translated.append(batch[0][0]))
    monkeypatch.setattr(sa, "cmd_facts", lambda case, work: ran.append(case) or spend() or 0)

    assert sa.cmd_facts_all([], tmp_path / "work", budget_min=budget) == 0

    out = capsys.readouterr().out
    assert ran == settled
    assert translated == sorted({c[0] for c in settled})
    assert (f"{len(left)} case(s) not settled: {', '.join(left)}" in out) if left else ("budget" not in out)
