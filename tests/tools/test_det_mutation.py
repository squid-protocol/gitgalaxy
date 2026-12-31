"""det_mutation (#4628): the det-port mutation ledger, the reviewed survivors, and the L5 hook. Fingerprints are
stubbed; no proof, translator or corpus needed (the committed ledgers' own check needs git only)."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import det_mutation as dm

CASE = "cbsa-abndproc"  # a case that exists in the tree
FP = {"generator": "g", "case": "a", "corpus": "b", "harness": "c", "oracle": "d"}
S1 = {"id": "aaaa000001", "op": "CON", "file": "service/X.java", "line": 10, "before": "x = 0;", "after": "x = 1;"}
S2 = {"id": "aaaa000002", "op": "DEL", "file": "service/X.java", "line": 12, "before": "f();", "after": "/* f(); */"}


def entry(**over):
    return {"program": "ABNDPROC", "seed": 0, "mutants": 400, "chosen": 6, "mode": "fast",
            "counts": {"killed": 3, "timeout": 0, "survived": 2, "stillborn": 1, "error": 0, "pending": 0},
            "killed": ["k1", "k2", "k3"], "stillborn": ["s1"], "survived": [S1, S2],
            "inputs": {"port": "p", **FP}, **over}  # fmt: skip


def claim(s, verdict="equivalent", **over):
    return {**{k: s[k] for k in ("id", "op", "line", "before", "after")}, "verdict": verdict, "reason": "why", **over}


def test_summary_accounts_survivors():
    s = dm.summary(CASE, entry(), {})
    assert (s["killed"], s["survived"], s["accounted"], s["unaccounted"], s["l5"]) == (3, 2, 0, 2, False)
    assert s["score"] == 0.6
    s = dm.summary(CASE, entry(), {CASE: [claim(S1), claim(S2, "unreachable")]})
    assert (s["accounted"], s["unaccounted"], s["l5"]) == (2, 0, True)
    # a claim on a different Java line (the port moved) does not account for the survivor
    s = dm.summary(CASE, entry(), {CASE: [claim(S1), claim(S2, after="g();")]})
    assert (s["accounted"], s["unaccounted"], s["l5"]) == (1, 1, False)


def test_gap_verdicts_are_triaged_not_accounted():
    survivors = {CASE: [claim(S1), claim(S2, "harness-gap")]}
    s = dm.summary(CASE, entry(), survivors)
    assert (s["accounted"], s["unaccounted"], s["l5"]) == (1, 1, False)
    # a gap entry whose mutant is killed now is a closed gap, not a wrong claim: a warning to drop it
    gap = {**claim(S1, "case-gap"), "id": "k1"}
    assert dm.refuted(CASE, entry(), {CASE: [gap]}) == []
    problems, warnings = dm.check({CASE: entry()}, {CASE: [gap]}, tracked=False)
    assert not problems and "killed now" in warnings[0]


def test_gaps_is_exactly_the_complement_of_accounted():
    """Both lists come from VERDICTS, so a new verdict must join one of them and neither can drift (#11662)."""
    assert set(dm.GAPS) == set(dm.VERDICTS) - set(dm.ACCOUNTED)
    assert set(dm.GAPS) == {"harness-gap", "case-gap"}


def test_an_orphaned_gap_entry_keeps_the_case_out_of_l5():
    """#11662 (owner, 2026-12-21): a ledger keeps a gap entry after its mutant leaves the sample, and `account`
    walks only the entry's `survived`, so nothing read it and the case reached L5 with the gap still open."""
    accounted = [claim(S1), claim(S2, "unreachable")]
    assert dm.summary(CASE, entry(), {CASE: accounted})["l5"] is True
    # the same ledger, plus a gap entry whose mutant this run neither carries nor killed
    gone = {**claim(S1, "case-gap"), "id": "zzzz000009"}
    s = dm.summary(CASE, entry(), {CASE: [*accounted, gone]})
    assert s["orphaned_gaps"] == ["zzzz000009"]
    assert s["l5"] is False
    assert s["unaccounted"] == 0  # it is not an unaccounted survivor: the old check could not see it at all


def test_a_gap_entry_the_run_killed_is_not_orphaned():
    """The kill is the evidence the gap closed: stale bookkeeping to delete, not a reason to hold the program."""
    accounted = [claim(S1), claim(S2, "unreachable")]
    closed = {**claim(S1, "harness-gap"), "id": "k2"}  # k2 is in the entry's `killed`
    s = dm.summary(CASE, entry(), {CASE: [*accounted, closed]})
    assert s["orphaned_gaps"] == [] and s["l5"] is True


def test_a_live_gap_survivor_is_unaccounted_not_orphaned():
    s = dm.summary(CASE, entry(), {CASE: [claim(S1), claim(S2, "harness-gap")]})
    assert s["orphaned_gaps"] == [] and (s["unaccounted"], s["l5"]) == (1, False)


def test_only_gap_verdicts_orphan_an_accounted_one_that_left_the_sample_does_not():
    accounted = [claim(S1), claim(S2, "unreachable")]
    stale_equiv = {**claim(S1, "equivalent"), "id": "zzzz000009"}
    s = dm.summary(CASE, entry(), {CASE: [*accounted, stale_equiv]})
    assert s["orphaned_gaps"] == [] and s["l5"] is True


UND = {"item": "COMM-X PIC 9(4)", "input": "spaces-in-comm-x"}


def test_undefined_by_ibm_is_accounted_and_named_with_counts():
    survivors = {CASE: [claim(S1), claim(S2, dm.UNDEFINED, undefined=UND)]}
    s = dm.summary(CASE, entry(), survivors)
    assert (s["accounted"], s["unaccounted"], s["l5"]) == (2, 0, True)
    assert s["undefined_by_ibm"] == ["aaaa000002 (COMM-X PIC 9(4): spaces-in-comm-x)"]
    assert "undefined_by_ibm" not in dm.summary(CASE, entry(), {CASE: [claim(S1), claim(S2)]})
    line = dm.describe({**s, "current": True})
    assert "1 undefined by IBM" in line and "aaaa000002" in line and "COMM-X" in line
    # an entry on another Java line does not account, whatever its verdict
    moved = {CASE: [claim(S1), claim(S2, dm.UNDEFINED, undefined=UND, after="g();")]}
    assert dm.summary(CASE, entry(), moved)["unaccounted"] == 1


def test_undefined_by_ibm_needs_its_item_and_input():
    for bad in ({}, {"undefined": {"item": "X"}}, {"undefined": {"item": "X", "input": " "}}):
        problems = dm.problems_in_survivors({CASE: [claim(S1, dm.UNDEFINED, **bad)]})
        assert any("needs undefined.item and undefined.input" in p for p in problems), bad
    assert not dm.problems_in_survivors({CASE: [claim(S1, dm.UNDEFINED, undefined=UND)]})


def test_undefined_by_ibm_wants_a_kill_where_equivalent_refuses_one():
    killed = [{"result": "killed", "inputs": ["spaces-in-comm-x"]}]
    assert dm.attempt_problems(dm.UNDEFINED, killed) == []
    assert dm.attempt_problems(dm.UNDEFINED, [{"result": "survived"}])  # a survived mutant is not undefined
    assert dm.attempt_problems("equivalent", killed)
    # a case that comes to kill it still refutes the claim (the undefined input must stay out of the case)
    survivors = {CASE: [{**claim(S1, dm.UNDEFINED, undefined=UND), "id": "k1"}]}
    assert dm.refuted(CASE, entry(), survivors) == ["k1"]


def test_an_over_long_input_is_undefined_by_ibm_like_non_digit_data():
    # owner ruling 2026-12-15 (#9630): a mutant only an over-long input catches (out-of-range field reads)
    over = {"item": "COMM-LEN PIC S9(4) BINARY", "input": "over-long RECEIVE of 10001 bytes"}
    survivors = {CASE: [claim(S1), claim(S2, dm.UNDEFINED, undefined=over)]}
    assert not dm.problems_in_survivors(survivors)
    s = dm.summary(CASE, entry(), survivors)
    assert (s["unaccounted"], s["l5"]) == (0, True)
    assert "over-long" in s["undefined_by_ibm"][0]
    assert "2026-12-15" in dm.describe({**s, "current": True})
    assert "over-long" in dm.VERDICTS[dm.UNDEFINED]
    # the kill is still the evidence: a refused or survived attack on the over-long input accounts for nothing
    for result in ("refused", "survived", "port-differs", "stillborn"):
        assert "over-long" in dm.attempt_problems(dm.UNDEFINED, [{"result": result}])[0], result
    assert dm.attempt_problems(dm.UNDEFINED, [])


def test_a_ruled_mutant_wants_its_port_differs_attack_and_no_other_is_excused():
    # owner ruling 2026-12-17 (o545, #11193): no kill can be recorded where the unmutated port differs too
    differs = [{"result": "port-differs", "inputs": ["empty-parm"]}]
    # each ruled result accepts itself and nothing else (o571: the oracle's refusal, for CBSTM03B's KEY-LN 26)
    # (2026-12-31: `survived`, for COACTUPC's COMMAREA past EIBCALEN, where both sides stop)
    for ruled in ("port-differs", "refused", "survived"):
        assert dm.attempt_problems(dm.UNDEFINED, [{"result": ruled}], ruled=ruled) == []
        for result in {"port-differs", "refused", "survived", "stillborn", "killed"} - {ruled}:
            assert dm.attempt_problems(dm.UNDEFINED, [{"result": result}], ruled=ruled), (ruled, result)
        assert dm.attempt_problems(dm.UNDEFINED, [], ruled=ruled), ruled
    assert dm.attempt_problems(dm.UNDEFINED, [{"result": "refused"}])  # unruled: a refusal is no information
    assert dm.attempt_problems(dm.UNDEFINED, differs)  # unruled: a port difference is a finding, not a verdict
    assert dm.attempt_problems("equivalent", differs, ruled="port-differs")
    assert dm.attempt_problems("unreachable", differs, ruled="port-differs")
    # owner ruling 2026-12-22 (#11193): CBSTM03A's non-numeric ACCT-ID, which the unmutated port cannot load
    assert set(dm.RULED_UNDEFINED) == {("carddemo-intcalc", "8b0eeee56a"), ("carddemo-cbstm03b", "b0a0dbd3bf"),
                                       ("carddemo-cbstm03a", "f6287a0ed1"),
                                       ("carddemo-acctupdate", "e56d69dc07")}  # fmt: skip


def test_state_excuses_the_kill_for_the_ruled_case_and_id_only(monkeypatch):
    def run(case, mutant):
        monkeypatch.setattr(dm, "load", lambda **_: {case: {"survived": [{**S1, "id": mutant}]}})
        monkeypatch.setattr(dm, "load_survivors", lambda **_: {})
        written = []
        monkeypatch.setattr(dm, "write_survivors", lambda c, entries: written.extend(entries))
        monkeypatch.setattr(
            dm, "summary", lambda c, e: dict.fromkeys(("accounted", "unaccounted", "score", "l5", "case"), 0)
        )
        monkeypatch.setattr(dm, "_row", lambda s: "")
        triage = {
            mutant: {
                "verdict": dm.UNDEFINED,
                "reason": "IBM gives the PARM-DATE item no value when PARM-LENGTH is zero",
                "undefined": UND,
            }
        }
        dm.state(case, triage, {mutant: [{"result": "port-differs", "inputs": ["empty-parm"]}]})
        return written

    (e,) = run("carddemo-intcalc", "8b0eeee56a")
    assert e["tried"] == ["empty-parm"]
    for case, mutant in (("carddemo-intcalc", "aaaa000001"), ("carddemo-readacct", "8b0eeee56a")):
        with pytest.raises(SystemExit, match="no killing attack"):
            run(case, mutant)


def test_cbact04c_empty_parm_mutant_is_stated_undefined_citing_the_ruling():
    import json

    path = dm.CASES / "det_mutation_survivors" / "carddemo-intcalc.json"
    ledger = json.loads(path.read_text(encoding="utf-8"))["survivors"]
    (e,) = [s for s in ledger if s["id"] == "8b0eeee56a"]
    assert e["verdict"] == dm.UNDEFINED and e["tried"] == ["empty-parm"]
    assert "o545" in e["reason"] and "empty PARM" in e["undefined"]["input"]
    case = json.loads((dm.CASES / "carddemo-intcalc" / "case.json").read_text(encoding="utf-8"))
    assert all(s.get("parm") != "" for s in case.get("scenarios", []))  # the input stays out of the case
    # a kill recorded later still refutes the entry
    assert dm.refuted("carddemo-intcalc", {"killed": ["8b0eeee56a"]}) == ["8b0eeee56a"]


def test_cbstm03b_key_length_26_mutant_is_stated_undefined_citing_the_ruling():
    import json

    def ledger(case):
        path = dm.CASES / "det_mutation_survivors" / f"{case}.json"
        return {s["id"]: s for s in json.loads(path.read_text(encoding="utf-8"))["survivors"]}

    mine = ledger("carddemo-cbstm03b")
    e = mine["b0a0dbd3bf"]
    assert e["verdict"] == dm.UNDEFINED and e["tried"] == ["cust-key-len26"]
    assert "o571" in e["reason"] and "26" in e["undefined"]["input"] and "LK-M03B-KEY" in e["undefined"]["item"]
    # this mutant only: its neighbour, and the same ids in the caller's case, keep their own verdicts
    assert mine["9f2227302c"]["verdict"] == "equivalent"
    assert {ledger("carddemo-cbstm03a")[i]["verdict"] for i in ("b0a0dbd3bf", "9f2227302c")} == {"equivalent"}
    case = json.loads((dm.CASES / "carddemo-cbstm03b" / "case.json").read_text(encoding="utf-8"))
    assert all("002F" not in a for c in case["calls"] for a in c["args"])  # the input stays out of the case
    # reported by name, and a kill recorded later still refutes the entry
    assert dm.refuted("carddemo-cbstm03b", {"killed": ["b0a0dbd3bf"]}) == ["b0a0dbd3bf"]


def test_coactupc_commarea_past_eibcalen_mutant_is_stated_undefined_citing_the_ruling():
    import json

    path = dm.CASES / "det_mutation_survivors" / "carddemo-acctupdate.json"
    ledger = json.loads(path.read_text(encoding="utf-8"))["survivors"]
    (e,) = [s for s in ledger if s["verdict"] == dm.UNDEFINED]  # this mutant only
    assert e["id"] == "e56d69dc07" and "commarea-cut-at-160" in e["tried"]
    assert "2026-12-31" in e["reason"] and "EIBCALEN" in e["undefined"]["input"]
    case = json.loads((dm.CASES / "carddemo-acctupdate" / "case.json").read_text(encoding="utf-8"))
    assert all("commarea_length" not in s for s in case["scenarios"])  # the input stays out of the case


def test_hceoc_over_long_length_mutant_is_stated_undefined_and_none_is_open():
    """#9630: e6421ebb5a (WS-INLEN keeps 5 digits) shows only for a RECEIVE of 10000 bytes or more."""
    import json

    path = dm.CASES / "det_mutation_survivors" / "cruc-hc-terminal-eoc.json"
    ledger = json.loads(path.read_text(encoding="utf-8"))["survivors"]
    (e,) = [s for s in ledger if s["id"] == "e6421ebb5a"]
    assert e["verdict"] == dm.UNDEFINED and e["tried"] == ["over-long-10001"]
    assert "over-long" in e["undefined"]["input"]
    case = json.loads((dm.CASES / "cruc-hc-terminal-eoc" / "case.json").read_text(encoding="utf-8"))
    assert all(len(s.get("terminal") or "") < 10000 for s in case["scenarios"])  # the input stays out of the case


def test_a_killed_stated_mutant_warns_and_holds_nothing_down():
    killed = {**claim(S1), "id": "k2"}
    survivors = {CASE: [killed, claim(S2)]}
    assert dm.refuted(CASE, entry(), survivors) == ["k2"]
    assert dm.summary(CASE, entry(), survivors)["refuted"] == ["k2"]
    problems, warnings = dm.check({CASE: entry()}, survivors, tracked=False)
    assert problems == [] and any("the run killed it" in w for w in warnings)


def test_check_form_and_claims():
    assert dm.check({CASE: entry()}, {CASE: [claim(S1), claim(S2)]}, tracked=False) == ([], [])
    problems, _ = dm.check({}, {CASE: [claim(S1, verdict="dunno")]}, tracked=False)
    assert "unknown verdict" in problems[0]
    problems, _ = dm.check({}, {CASE: [claim(S1, reason="")]}, tracked=False)
    assert "lacks reason" in problems[0]
    problems, _ = dm.check({}, {CASE: [claim(S1), claim(S1)]}, tracked=False)
    assert "listed twice" in problems[0]
    problems, warnings = dm.check({"no-such-case": entry()}, {}, tracked=False)
    assert problems == [] and "no such case" in warnings[0]  # a published run is not the commit's problem
    problems, warnings = dm.check({CASE: entry()}, {CASE: [{**claim(S1), "id": "zz"}]}, tracked=False)
    assert not problems and "not judged" in warnings[0]


def test_status_is_none_when_stale(monkeypatch):
    monkeypatch.setattr(dm, "load", lambda path=dm.LEDGER, **_: {CASE: entry()})
    monkeypatch.setattr(dm, "load_survivors", lambda path=dm.SURVIVORS, **_: {CASE: [claim(S1), claim(S2)]})
    monkeypatch.setattr(dm, "fingerprints", lambda case: dict(FP))
    s = dm.status(CASE, "ABNDPROC")
    assert s is not None and s["l5"] and s["killed"] == 3 and s["accounted"] == 2
    assert dm.status(CASE, "OTHER") is None
    assert dm.status("carddemo-signon") is None  # no entry
    for n in dm.BLOCKING:  # an input that decides the score: stale (a "survivors" never recorded is not counted)
        if n in FP:
            monkeypatch.setattr(dm, "fingerprints", lambda case, n=n: {**FP, n: "moved"})
            assert dm.status(CASE) is None, n
    monkeypatch.setattr(dm, "fingerprints", lambda case: {**FP, "survivors": "moved"})
    assert dm.status(CASE) is not None  # (the entry predates the survivors fingerprint)
    monkeypatch.setattr(
        dm, "load", lambda path=dm.LEDGER, **_: {CASE: entry(inputs={"port": "p", **FP, "survivors": "s"})}
    )
    monkeypatch.setattr(dm, "fingerprints", lambda case: {**FP, "survivors": "s2"})
    assert dm.status(CASE)["l5"]  # a note written since the run is applied at once: writing one can raise a case
    monkeypatch.setattr(dm, "load", lambda path=dm.LEDGER, **_: {CASE: entry(port_moved=True)})
    monkeypatch.setattr(dm, "fingerprints", lambda case: dict(FP))
    assert dm.measured(CASE)["stale_inputs"] == ["port"]  # `refresh` found the det port's bytes moved


def test_generator_harness_oracle_drift_alone_does_not_stale(monkeypatch):
    """#5862 (owner 2026-10-23): the whole-tree generator / harness / oracle hashes are information, not staleness."""
    monkeypatch.setattr(dm, "load", lambda path=dm.LEDGER, **_: {CASE: entry()})
    monkeypatch.setattr(dm, "load_survivors", lambda path=dm.SURVIVORS, **_: {CASE: [claim(S1), claim(S2)]})
    for n in (i for i in dm.INFO if i in FP):
        monkeypatch.setattr(dm, "fingerprints", lambda case, n=n: {**FP, n: "moved"})
        s = dm.status(CASE)
        assert s is not None and s["l5"] and s["drifted"] == [n], n
        assert dm.stale(entry(), {**FP, n: "moved"}) == [] and dm.drifted(entry(), {**FP, n: "moved"}) == [n]
        assert f"{n} differ from the tree" in dm.describe(s)
    monkeypatch.setattr(dm, "fingerprints", lambda case: dict(FP))
    assert "drifted" not in dm.status(CASE)  # added only when non-empty
    assert set(dm.BLOCKING) | set(dm.INFO) | {"port"} == set(dm.INPUTS)


def test_member_spans_and_scope():
    text = ("class X {\n"
            "    public int runBatch(List<Dd> dds) {\n        if (x) { y(); }\n        return 0;\n    }\n"
            "    public void runTask(CicsTask t) {\n        z();\n    }\n}\n")  # fmt: skip
    assert dm.member_spans(text, ("runBatch",)) == [(2, 5)]
    assert dm.member_spans(text, ("runTask",)) == [(6, 8)]


def test_the_notes_are_tracked_and_the_runs_are_not():
    """`.gitignore` has `*.json`: the notes need their `!dir/*.json` exception, or a PR ships without them. The runs are
    the opposite since #11770 (published to `generated`): files `det_mutation.py fetch` left here must not fail this."""
    for d in (dm.LEDGER, dm.AUTO):
        held = subprocess.run(["git", "-C", str(dm.REPO), "ls-files", "--", str(d)], capture_output=True, text=True)
        assert held.stdout == "", f"a run is committed: {held.stdout.split()[:3]}"
        probe = subprocess.run(["git", "-C", str(dm.REPO), "check-ignore", "-q", str(d / f"{CASE}.json")])
        assert probe.returncode == 0, f"{d.name}: a fetched run would show up as untracked"
    for case in dm.load_survivors():
        assert dm._tracked(dm.SURVIVORS / f"{case}.json"), case


def test_per_case_files_round_trip(tmp_path):
    led, sv = tmp_path / "led", tmp_path / "sv"
    dm.write(CASE, entry(), led)
    dm.write_survivors(CASE, [claim(S1)], sv)
    assert dm.load(led) == {CASE: entry()}
    assert dm.load_survivors(sv) == {CASE: [claim(S1)]}
    dm.write_survivors(CASE, [], sv)  # none left: the file goes
    assert dm.load_survivors(sv) == {}


def test_describe_shows_the_raw_score():
    assert dm.describe(None).startswith("not measured")
    line = dm.describe(dm.summary(CASE, entry(), {CASE: [claim(S1)]}))
    assert "raw 60% (3/5 caught" in line and "1 of 2 survivors unaccounted" in line
    line = dm.describe(dm.summary(CASE, entry(), {CASE: [claim(S1), claim(S2)]}))
    assert "every survivor accounted for (2)" in line


def test_the_committed_ledgers_agree():
    problems, _ = dm.check(tracked=False)
    assert problems == []


def test_component_staleness_as_evidence_records():
    """#4731's rule: a stored-components input is stale only when a component the target uses moved."""
    e = entry(components={"harness": {"cics": "x", "db2": "y"}})
    now = {**{k: {"sha256": v} for k, v in FP.items()}, "harness": {"sha256": "c2", "components": {"cics": "x"}}}
    assert dm.drifted(e, now) == []  # the harness moved, but only in a component (db2) this case does not use
    now["harness"]["components"] = {"cics": "x2"}
    assert dm.drifted(e, now) == ["harness"]
    assert dm.drifted(entry(), {**FP, "harness": "c2"}) == ["harness"]  # no components stored: the whole input decides
    e = entry(components={"case": {"k": "x"}})
    assert dm.stale(
        e, {**{k: {"sha256": v} for k, v in FP.items()}, "case": {"sha256": "a2", "components": {"k": "y"}}}
    ) == ["case"]


def rr(s, verdict):
    return {"id": s["id"], "verdict": verdict, "before": s["before"], "after": s["after"]}


def test_merge_survivors_carries_verdicts():
    e = entry()
    m = dm.merge_survivors(e, [rr(S1, "survived"), rr(S2, "killed")])
    assert [s["id"] for s in m["survived"]] == [S1["id"]]
    assert S2["id"] in m["killed"] and m["killed"] == sorted(m["killed"])
    assert (m["counts"]["killed"], m["counts"]["survived"]) == (4, 1)
    assert e == entry()  # the input is not touched
    m = dm.merge_survivors(e, [rr(S1, "timeout"), rr(S2, "survived")])
    assert (m["counts"]["timeout"], m["counts"]["survived"]) == (1, 1)
    m = dm.merge_survivors(e, [rr(S1, "error"), rr(S2, "survived")])  # an error is kept and counted: no L5
    assert [s["id"] for s in m["survived"]] == [S1["id"], S2["id"]] and m["counts"]["error"] == 1
    assert dm.summary(CASE, m, {CASE: [claim(S1), claim(S2)]})["l5"] is False
    assert dm.merge_survivors(e, [rr(S1, "survived")]) is None  # one not re-run
    assert dm.merge_survivors(e, [rr(S1, "survived"), {**rr(S2, "survived"), "after": "g();"}]) is None


def refresh_env(monkeypatch, tmp_path, ported, fresh, verdicts):
    """refresh() with the translator, fingerprints and mutation.run stubbed; returns the entries written."""
    import evidence
    import mutation as mu

    port = tmp_path / "det" / CASE / "port"
    port.mkdir(parents=True)
    (port / "A.java").write_text("class A {}", encoding="utf-8")
    e = entry(inputs={"port": dm.port_sha(port) if ported else "other", "runtime": dm.runtime_sha(port), **FP})
    written, calls = {}, []
    monkeypatch.setattr(dm, "load", lambda path=dm.LEDGER, **_: {CASE: e})
    monkeypatch.setattr(dm, "load_survivors", lambda path=dm.SURVIVORS, **_: {CASE: [claim(S1), claim(S2)]})
    monkeypatch.setattr(dm, "fingerprints", lambda case: {k: {"sha256": v} for k, v in fresh.items()})
    monkeypatch.setattr(dm, "translate", lambda cases, work: tmp_path / "det")
    monkeypatch.setattr(dm, "scope_filter", lambda kind, p, case=None: lambda ms: ms)
    monkeypatch.setattr(dm, "write", lambda case, ent, path=None: written.update({case: ent}))
    monkeypatch.setattr(evidence, "harness_commit", lambda: "abc")

    def fake_run(case, work, jobs, n, seed, ops, timeout, keep, full, only=None, **kw):
        calls.append((seed, only))
        return {"results": [rr(S1, verdicts[0]), rr(S2, verdicts[1])], "coverage": "cov"}

    monkeypatch.setattr(mu, "run", fake_run)
    return written, calls


def test_refresh_carries_verdicts_across_case_drift(monkeypatch, tmp_path):
    written, calls = refresh_env(monkeypatch, tmp_path, True, {**FP, "case": "a2"}, ("survived", "survived"))
    assert dm.refresh([CASE], tmp_path) == 0
    assert calls and calls[0][0] == 0  # the entry's seed, only the recorded survivors
    e = written[CASE]
    assert e["inputs"]["case"] == "a2" and e["refreshed"]["survivors_rerun"] == 2 and e["coverage"] == "cov"
    assert dm.stale(e, {k: {"sha256": v} for k, v in {**FP, "case": "a2"}.items()}) == []
    assert dm.summary(CASE, e)["l5"] is True  # both survivors keep their stated verdicts


def test_refresh_warns_of_a_killed_stated_claim(monkeypatch, tmp_path, capsys):
    written, _ = refresh_env(monkeypatch, tmp_path, True, {**FP, "case": "a2"}, ("survived", "killed"))
    assert dm.refresh([CASE], tmp_path) == 0
    assert "warning" in capsys.readouterr().out
    assert written[CASE]["survived"] == [S1]


def test_refresh_info_drift_only_does_not_rerun(monkeypatch, tmp_path):
    drift = {**FP, "generator": "g2", "harness": "c2", "oracle": "d2"}
    written, calls = refresh_env(monkeypatch, tmp_path, True, drift, ("killed", "killed"))
    assert dm.refresh([CASE], tmp_path) == 0
    assert calls == [] and "refreshed" not in written[CASE] and written[CASE]["inputs"]["generator"] == "g2"
    assert written[CASE]["inputs"]["harness"] == "c2" and written[CASE]["inputs"]["oracle"] == "d2"


def test_refresh_leaves_a_current_entry_alone(monkeypatch, tmp_path, capsys):
    written, calls = refresh_env(monkeypatch, tmp_path, True, dict(FP), ("killed", "killed"))
    assert dm.refresh([CASE], tmp_path) == 0 and written == {} and calls == []
    assert "nothing stale" in capsys.readouterr().out


def test_a_current_ledger_is_never_translated_or_proven_again_8599(monkeypatch, tmp_path, capsys):
    """#8599: the detmut PR job (`stale-check`) only fingerprints, and the nightly `refresh` skips a current ledger before
    it translates: neither re-proves anything its fingerprints say has not changed."""
    import mutation as mu

    refresh_env(monkeypatch, tmp_path, True, dict(FP), ("killed", "killed"))
    boom = []
    monkeypatch.setattr(dm, "translate", lambda *a, **k: boom.append("translate"))
    monkeypatch.setattr(dm, "_run_translate", lambda *a, **k: boom.append("_run_translate"))
    monkeypatch.setattr(mu, "run", lambda *a, **k: boom.append("run"))
    monkeypatch.setattr(dm, "fingerprints", lambda case: {k: {"sha256": v} for k, v in FP.items()})
    monkeypatch.setattr(dm, "CASES", tmp_path)
    (tmp_path / CASE).mkdir()
    (tmp_path / CASE / "case.json").write_text("{}", encoding="utf-8")
    assert dm.refresh([CASE], tmp_path) == 0
    assert dm.stale_check() == 0
    assert boom == [] and "nothing stale" in capsys.readouterr().out


def test_refresh_refuses_when_the_port_moved(monkeypatch, tmp_path):
    written, calls = refresh_env(monkeypatch, tmp_path, False, {**FP, "case": "a2"}, ("survived", "survived"))
    assert dm.refresh([CASE], tmp_path) == 2
    assert calls == [] and written[CASE]["port_moved"] is True  # stale until `run` records the new port
    assert dm.stale(written[CASE], {k: {"sha256": v} for k, v in FP.items()}) == ["port"]


def test_refresh_finds_a_port_move_behind_info_drift(monkeypatch, tmp_path):
    """Generator drift alone no longer stales, but refresh still translates and compares the port's bytes."""
    written, calls = refresh_env(monkeypatch, tmp_path, False, {**FP, "generator": "g2"}, ("survived", "survived"))
    assert dm.refresh([CASE], tmp_path) == 2
    assert calls == [] and written[CASE]["port_moved"] is True


def moved_ledger(monkeypatch, cases, fail=()):
    """A ledger of port-moved entries (case -> date) and a fake `run` that records its arguments and, like `record`,
    drops the flag unless the case is in `fail`."""
    ledger = {c: entry(port_moved=True, date=d, chosen=40 + i, seed=i, mode="full" if i else None)
              for i, (c, d) in enumerate(cases.items())}  # fmt: skip
    calls = []

    def fake_run(cs, work, sample, seed, jobs, full):
        calls.append((cs, sample, seed, full))
        if cs[0] in fail:
            return 1
        ledger[cs[0]] = {k: v for k, v in ledger[cs[0]].items() if k != "port_moved"}
        return 0

    monkeypatch.setattr(dm, "load", lambda path=dm.LEDGER, **_: ledger)
    monkeypatch.setattr(dm, "run", fake_run)
    return ledger, calls


def test_rerun_moved_runs_oldest_first_with_the_entrys_own_sample(monkeypatch, tmp_path):
    ledger, calls = moved_ledger(monkeypatch, {"new": "2026-10-20", "old": "2026-10-01", "mid": "2026-10-10"})
    assert dm.rerun_moved(["new", "old", "mid"], tmp_path) == ([], 0)
    assert [c[0] for c in calls] == [["old"], ["mid"], ["new"]]
    assert calls[0] == (["old"], 41, 1, True) and calls[2] == (["new"], 40, 0, False)  # sample, seed, mode carried
    assert not any(e.get("port_moved") for e in ledger.values())


def ticking(step_s):
    """A clock that advances `step_s` seconds per reading."""
    t = [-step_s]

    def clock():
        t[0] += step_s
        return t[0]

    return clock


def test_rerun_moved_stops_starting_cases_when_the_budget_is_spent(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(dm, "SECONDS_PER_MUTANT", 0)  # (this test is about the clock, not a case's size)
    _, calls = moved_ledger(monkeypatch, {"a": "2026-10-01", "b": "2026-10-02", "c": "2026-10-03"})
    # readings: start 0, check a 1, t0 2, end 3 (a took 1 s); check b at 4 s, slowest 1: 4 + 1 >= 5 s budget
    left, rc = dm.rerun_moved(["a", "b", "c"], tmp_path, 5 / 60, clock=ticking(1))
    assert (left, rc) == (["b", "c"], 0) and [c[0] for c in calls] == [["a"]]
    assert "b, c left for the next run" in capsys.readouterr().out
    _, calls = moved_ledger(monkeypatch, {"a": "2026-10-01"})
    assert dm.rerun_moved(["a"], tmp_path, 0, clock=lambda: 0) == (["a"], 0) and calls == []  # a zero budget runs none


def test_rerun_moved_passes_over_a_case_too_large_for_the_budget_and_runs_the_next(monkeypatch, tmp_path, capsys):
    ledger, calls = moved_ledger(monkeypatch, {"huge": "2026-10-01", "small": "2026-10-02"})
    ledger["huge"]["chosen"] = 1992  # ASYNCPNT: about 5 h, the night's run ended at its time limit inside it
    left, rc = dm.rerun_moved(["huge", "small"], tmp_path, 90, clock=lambda: 0)
    assert (left, rc) == (["huge"], 0) and [c[0] for c in calls] == [["small"]]
    assert "too large for what was left of 90 min: huge" in capsys.readouterr().out


def test_the_nightly_keeps_the_ledgers_of_a_mutation_job_that_hit_its_time_limit():
    text = (dm.REPO / ".github" / "workflows" / "evidence-refresh.yml").read_text(encoding="utf-8")
    step = text[text.index("id: detmut_in") : text.index("uses:", text.index("id: detmut_in"))]
    assert "needs.det-mutation.result == 'cancelled'" in step


def test_rerun_moved_does_not_start_a_case_the_slowest_so_far_would_overrun(monkeypatch, tmp_path):
    _, calls = moved_ledger(monkeypatch, {"a": "2026-10-01", "b": "2026-10-02"})
    ticks = iter([0, 0, 0, 50 * 60, 50 * 60])  # start, check a, t0, end (a took 50 min), check b at 50 min
    dm.rerun_moved(["a", "b"], tmp_path, 90, clock=lambda: next(ticks))
    assert [c[0] for c in calls] == [["a"]]  # 50 + 50 >= 90: b would pass the budget


def test_rerun_moved_reports_each_case_and_the_total(monkeypatch, tmp_path, capsys):
    moved_ledger(monkeypatch, {"a": "2026-10-01", "b": "2026-10-02"}, fail=("b",))
    dm.rerun_moved(["a", "b"], tmp_path, clock=ticking(30))
    out = capsys.readouterr().out
    assert "a ran in 0.5 min (ok)" in out and "b ran in 0.5 min (failed)" in out
    assert "2 moved, 2 run in 1.0 min (slowest 0.5), 1 failed" in out


def test_rerun_moved_keeps_the_flag_of_a_failed_run(monkeypatch, tmp_path):
    _, calls = moved_ledger(monkeypatch, {"a": "2026-10-01", "b": "2026-10-02"}, fail=("a",))
    assert dm.rerun_moved(["a", "b"], tmp_path) == (["a"], 1)
    assert len(calls) == 2  # the batch goes on after a failure


def test_refresh_run_moved_clears_a_moved_port(monkeypatch, tmp_path):
    written, calls = refresh_env(monkeypatch, tmp_path, False, {**FP, "case": "a2"}, ("survived", "survived"))
    seen = []
    monkeypatch.setattr(dm, "rerun_moved", lambda cs, work, budget: (seen.append((cs, budget)) or [], 0))
    assert dm.refresh([CASE], tmp_path, run_moved=True, budget_min=30) == 0
    assert seen == [([CASE], pytest.approx(30, abs=1))] and calls == []
    monkeypatch.setattr(dm, "rerun_moved", lambda cs, work, budget: (cs, 0))  # the budget did not reach it
    assert dm.refresh([CASE], tmp_path, run_moved=True) == 2
    monkeypatch.setattr(dm, "rerun_moved", lambda cs, work, budget: ([], 1))  # a run failed or a claim was refuted
    assert dm.refresh([CASE], tmp_path, run_moved=True) == 1


def test_refresh_without_run_moved_never_runs(monkeypatch, tmp_path):
    refresh_env(monkeypatch, tmp_path, False, {**FP, "case": "a2"}, ("survived", "survived"))
    monkeypatch.setattr(dm, "rerun_moved", lambda *a, **k: pytest.fail("ran without --run-moved"))
    assert dm.refresh([CASE], tmp_path) == 2


def test_stale_check_reports_a_stale_run_and_never_fails_on_it(monkeypatch, capsys):
    """L5 floats (owner 2026-12-22): a stale run reads below L5 until re-measured; no PR is asked to re-run it."""
    now = {k: {"sha256": v} for k, v in FP.items()}
    monkeypatch.setattr(dm, "load", lambda **_: {CASE: entry()})
    monkeypatch.setattr(dm, "fingerprints", lambda c: {**now, "case": {"sha256": "changed"}})
    assert dm.stale_check() == 0
    assert f"1 stale run(s), read below L5 until re-measured: {CASE}" in capsys.readouterr().out
    monkeypatch.setattr(dm, "fingerprints", lambda c: now)
    assert dm.stale_check() == 0 and "stale" not in capsys.readouterr().out


def _git(root, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=root, check=True,
                   capture_output=True)  # fmt: skip


def test_changed_cases_reads_real_git_and_cases_to_rerun_keeps_the_ledgered(monkeypatch, tmp_path):
    eq = tmp_path / "tests" / "equivalence"
    for d in ("a", "b", "det_mutation"):
        (eq / d).mkdir(parents=True)
        (eq / d / "case.json").write_text("{}", encoding="utf-8")
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "checkout", "-q", "-b", "pr")
    for d in ("a", "b", "det_mutation"):
        (eq / d / "case.json").write_text('{"x": 1}', encoding="utf-8")
    (eq / "c").mkdir(parents=True)
    (eq / "c" / "evidence.json").write_text('{"refreshed": 1}', encoding="utf-8")
    (eq / "c" / "evidence.md").write_text("report", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qam", "change")
    monkeypatch.setattr(dm, "REPO", tmp_path)
    assert dm.changed_cases("main") == {
        "a",
        "b",
    }  # the ledger directory and refreshed evidence.json/md are not case inputs


def test_stale_check_fails_a_branch_only_for_its_own_bad_note(monkeypatch, tmp_path, capsys):
    """Real git: a new `equivalent` note with no attack on record fails; a changed case with no note does not."""
    eq = tmp_path / "tests" / "equivalence"
    (eq / "a").mkdir(parents=True)
    (eq / "a" / "case.json").write_text("{}", encoding="utf-8")
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "checkout", "-q", "-b", "pr")
    notes = eq / "det_mutation_survivors"
    monkeypatch.setattr(dm, "REPO", tmp_path)
    monkeypatch.setattr(dm, "CASES", eq)
    monkeypatch.setattr(dm, "SURVIVORS", notes)
    monkeypatch.setattr(dm, "AUTO", eq / "det_mutation_auto")
    monkeypatch.setattr(dm, "load", lambda **_: {})
    (eq / "a" / "case.json").write_text('{"strengthened": 1}', encoding="utf-8")
    assert dm.stale_check("main") == 0
    dm.write_survivors("a", [claim(S1)], notes)
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-qm", "note")
    assert dm.stale_check("main") == 1
    assert "no attack on record" in capsys.readouterr().out
    dm.write_survivors("a", [{**claim(S1), "tried": ["long-body"]}], notes)
    assert dm.stale_check("main") == 0


# ---- L5 floats (owner 2026-12-22) ------------------------------------------------------------------------------------
def floating_env(monkeypatch, tmp_path):
    for name, d in (("LEDGER", "det_mutation"), ("SURVIVORS", "det_mutation_survivors"), ("AUTO", "det_mutation_auto")):
        monkeypatch.setattr(dm, name, tmp_path / d)


def test_machine_verdicts_are_read_with_the_notes_and_never_written_into_them(monkeypatch, tmp_path):
    floating_env(monkeypatch, tmp_path)
    machine, note = claim(S1, reason="the port's text settles it"), claim(S2)
    dm.write_survivors(CASE, [machine], dm.AUTO)
    dm.write_survivors(CASE, [note], dm.SURVIVORS)
    both = dm.load_survivors(dm.SURVIVORS)[CASE]
    assert both == [note, machine] and dm.summary(CASE, entry(), {CASE: both})["l5"] is True
    dm.write_survivors(CASE, both, dm.SURVIVORS)  # what `state` / `rejudge` do with a loaded list
    assert json.loads((dm.SURVIVORS / f"{CASE}.json").read_text(encoding="utf-8"))["survivors"] == [note]
    mine = claim(S1, reason="a person's own words about the same mutant")
    dm.write_survivors(CASE, [note, mine], dm.SURVIVORS)
    assert dm.load_survivors(dm.SURVIVORS)[CASE] == [note, mine]  # the note wins


def test_a_missing_or_unreadable_run_is_not_measured_never_an_error(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(dm, "LEDGER", tmp_path / "det_mutation")
    monkeypatch.setattr(dm, "RECEIPTS", tmp_path / "receipts.json")
    assert dm.load(dm.LEDGER) == {}
    dm.LEDGER.mkdir()
    (dm.LEDGER / f"{CASE}.json").write_text("{half", encoding="utf-8")
    assert dm.committed(dm.LEDGER) == {} and "is not measured" in capsys.readouterr().err


def test_fetch_takes_the_published_runs_and_seeds_from_history_before_the_first_publish(monkeypatch, tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True, capture_output=True)
    rel = f"tests/equivalence/det_mutation/{CASE}.json"
    (work / rel).parent.mkdir(parents=True)
    (work / rel).write_text("tracked once\n", encoding="utf-8")
    _git(work, "add", ".")
    _git(work, "commit", "-qm", "tracked")
    _git(work, "rm", "-q", rel)
    _git(work, "commit", "-qm", "L5 floats")
    _git(work, "push", "-q", "origin", "HEAD:main")
    assert dm.fetch(work) == [rel] and (work / rel).read_text(encoding="utf-8") == "tracked once\n"
    import generated_branch as gb

    (work / rel).write_text("measured later\n", encoding="utf-8")
    gb.publish([rel], "a run", root=work)
    (work / rel).unlink()
    assert dm.fetch(work) == [rel] and (work / rel).read_text(encoding="utf-8") == "measured later\n"


def test_fetch_seeds_what_was_merged_in_not_what_the_branch_deleted(tmp_path):
    """#11765 restated ledgers on main after the deletion was committed: the seed is main's restated copy."""
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "clone", "-q", str(origin), str(work)], check=True, capture_output=True)
    rel = f"tests/equivalence/det_mutation/{CASE}.json"
    (work / rel).parent.mkdir(parents=True)
    (work / rel).write_text("old\n", encoding="utf-8")
    _git(work, "add", ".")
    _git(work, "commit", "-qm", "tracked")
    _git(work, "checkout", "-q", "-b", "floats")
    _git(work, "rm", "-q", rel)
    _git(work, "commit", "-qm", "L5 floats")
    _git(work, "checkout", "-q", "-")
    (work / rel).write_text("restated\n", encoding="utf-8")
    _git(work, "commit", "-qam", "restate")
    _git(work, "push", "-q", "origin", "HEAD:main")
    restated = subprocess.run(["git", "rev-parse", "HEAD"], cwd=work, capture_output=True, text=True).stdout.strip()
    _git(work, "checkout", "-q", "floats")
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "merge", "-q", restated], cwd=work, capture_output=True
    )  # fmt: skip  (modify/delete: resolved by keeping the deletion)
    _git(work, "rm", "-q", "--cached", "--ignore-unmatch", rel)
    (work / rel).unlink(missing_ok=True)
    _git(work, "commit", "-qm", "merge")
    assert dm.fetch(work) == [rel] and (work / rel).read_text(encoding="utf-8") == "restated\n"


def test_updacc_typed_dto_entry_scenarios_and_no_open_case_gap():
    """#4049: UPDACC's typed-DTO entry is driven by dto_entry scenarios (the link-area bytes hide an in_ defect), the
    failing run carries every caller field, and no survivor of the case is left a case-gap but the two held out."""
    import json

    root = dm.CASES / "cbsa-updacc"
    scenarios = {s["name"]: s for s in json.loads((root / "case.json").read_text())["scenarios"]}
    dto = [n for n, s in scenarios.items() if s.get("dto_entry")]
    assert len(dto) >= 6 and all(n.startswith("dto-entry-") for n in dto)
    kept = scenarios["dto-entry-caller-fields-kept-on-failure"]["commarea"]
    for field in (
        "COMM-CUSTNO",
        "COMM-OPENED",
        "COMM-LAST-STMT-DT",
        "COMM-NEXT-STMT-DT",
        "COMM-AVAIL-BAL",
        "COMM-ACTUAL-BAL",
    ):
        assert kept[field] not in ("", "0")
    survivors = json.loads((dm.CASES / "det_mutation_survivors" / "cbsa-updacc.json").read_text())["survivors"]
    # owner ruling 2026-11-03 (#7495, #7607): the mutant that dies only on non-digit data is undefined by IBM
    # (bee9666e07, the short-EIBCALEN row, was stated so too until slice 20's scenarios killed it)
    assert not [s for s in survivors if s["verdict"] == "case-gap"]
    assert {s["id"] for s in survivors if s["verdict"] == dm.UNDEFINED} == {"eb7aa72523"}


def test_updcust_non_digit_mutants_are_undefined_by_ibm():
    """Owner ruling 2026-11-03 (#7495, #7607): the two UPDCUST mutants that die only on non-digit data in a numeric
    DISPLAY item are `undefined-by-ibm`, each citing the item and the input, and no case-gap is left."""
    ledger = json.loads((dm.CASES / "det_mutation_survivors" / "cbsa-updcust.json").read_text())["survivors"]
    undefined = {s["id"]: s for s in ledger if s["verdict"] == dm.UNDEFINED}
    # 0e4d7d1e73 left this set 2026-11-17 (#8513): the 64-scenario case's past-storage LINKs kill it (java), so it no
    # longer dies only on non-digit data; the owner's ruling covers a mutant killed only that way
    assert set(undefined) == {"ab6f13f763"}
    assert all(s["undefined"]["item"].strip() and s["undefined"]["input"].strip() for s in undefined.values())
    assert not [s for s in ledger if s["verdict"] == "case-gap"]


DRIFT = {**FP, "generator": "g2"}  # a translated port or runtime only moves with the generator


def carry_env(monkeypatch, tmp_path, every, results):
    """refresh() of an entry whose translated program moved: `every` = the ids in the new port."""
    import mutation as mu

    written, calls = refresh_env(monkeypatch, tmp_path, False, DRIFT, ("survived", "survived"))
    known = dm.load()[CASE]
    known["every"] = " ".join(["k1", "k2", "k3", "s1", S1["id"], S2["id"]])
    known["chosen"] = known["mutants"]  # (not sampled)
    monkeypatch.setattr(dm, "mutant_ids", lambda case, port: set(every))

    def fake_run(case, work, jobs, n, seed, ops, timeout, keep, full, only=None, **kw):
        calls.append(json.loads((only / "mutation.json").read_text(encoding="utf-8"))["results"])
        return {"results": results, "coverage": "cov"}

    monkeypatch.setattr(mu, "run", fake_run)
    return written, calls


def test_refresh_carries_a_moved_program_and_runs_only_the_new_mutants(monkeypatch, tmp_path):
    new = {"id": "new0000001", "op": "CON", "file": "service/X.java", "line": 90, "before": "y = 1;", "after": "y = 2;"}
    every = ["k1", "k2", "s1", S1["id"], S2["id"], new["id"]]  # k3 went with its line, one mutant is new
    written, calls = carry_env(
        monkeypatch, tmp_path, every, [rr(S1, "survived"), rr(S2, "survived"), {**new, "verdict": "killed"}]
    )
    assert dm.refresh([CASE], tmp_path) == 0
    assert [r["id"] for r in calls[0]] == [new["id"]]  # nothing carried is run again
    e = written[CASE]
    assert e["killed"] == ["k1", "k2", new["id"]] and e["counts"]["killed"] == 3 and "port_moved" not in e
    assert e["mutants"] == 6 and sorted(e["every"].split()) == sorted(every) and e["refreshed"]["fresh"] == 1
    assert dm.summary(CASE, e)["l5"] is True


def test_a_new_survivor_withholds_l5_until_it_is_accounted_for(monkeypatch, tmp_path):
    new = {"id": "new0000001", "op": "CON", "file": "service/X.java", "line": 90, "before": "y = 1;", "after": "y = 2;"}
    every = ["k1", "k2", "k3", "s1", S1["id"], S2["id"], new["id"]]
    written, _ = carry_env(
        monkeypatch, tmp_path, every, [rr(S1, "survived"), rr(S2, "survived"), {**new, "verdict": "survived"}]
    )
    assert dm.refresh([CASE], tmp_path) == 0
    s = dm.summary(CASE, written[CASE])
    assert (s["unaccounted"], s["l5"]) == (1, False)


def test_a_new_mutant_with_no_verdict_leaves_the_entry_stale(monkeypatch, tmp_path):
    new = {"id": "new0000001", "op": "CON", "file": "service/X.java", "line": 90, "before": "y = 1;", "after": "y = 2;"}
    every = ["k1", "k2", "k3", "s1", S1["id"], S2["id"], new["id"]]
    written, _ = carry_env(
        monkeypatch, tmp_path, every, [rr(S1, "survived"), rr(S2, "survived"), {**new, "verdict": "error"}]
    )
    assert dm.refresh([CASE], tmp_path) == 1
    assert written == {}


def test_a_move_too_large_to_carry_is_a_full_run(monkeypatch, tmp_path):
    every = [f"n{i}" for i in range(100)]
    written, calls = carry_env(monkeypatch, tmp_path, every, [])
    assert dm.refresh([CASE], tmp_path) == 2
    assert calls == [] and written[CASE]["port_moved"] is True


def test_an_entry_from_before_every_is_a_full_run():
    assert dm.fresh_mutants({}, {"a"}) is None
    assert dm.fresh_mutants({"every": "a", "chosen": 1, "mutants": 1}, {"a"}) == []


def test_a_spent_budget_leaves_a_moved_program_flagged_for_the_next_run(monkeypatch, tmp_path, capsys):
    written, calls = carry_env(monkeypatch, tmp_path, ["k1"], [])
    assert dm.refresh([CASE], tmp_path, budget_min=0) == 2
    assert calls == [] and written == {} and "left for the next run" in capsys.readouterr().out


def test_a_runtime_move_is_recorded_and_runs_nothing(monkeypatch, tmp_path):
    written, calls = refresh_env(monkeypatch, tmp_path, True, DRIFT, ("survived", "survived"))
    dm.load()[CASE]["inputs"]["runtime"] = "another"
    assert dm.refresh([CASE], tmp_path) == 0
    assert calls == [] and written[CASE]["inputs"]["runtime"] != "another"


def test_a_case_move_still_reruns_the_survivors_of_a_moved_program(monkeypatch, tmp_path):
    written, calls = carry_env(
        monkeypatch, tmp_path, ["k1", S1["id"], S2["id"]], [rr(S1, "survived"), rr(S2, "killed")]
    )
    dm.load()[CASE]["inputs"]["case"] = "an older case"
    assert dm.refresh([CASE], tmp_path) == 0  # S2 is stated equivalent and the re-run killed it: warned, not failed
    assert sorted(r["id"] for r in calls[0]) == sorted([S1["id"], S2["id"]])


def test_a_sampled_entry_samples_its_new_mutants_at_its_own_rate():
    ids = [hashlib.sha1(str(i).encode(), usedforsecurity=False).hexdigest()[:10] for i in range(800)]
    e = {"every": " ".join(ids[:640]), "chosen": 150, "mutants": 3000}
    kept = dm.fresh_mutants(e, set(ids))
    assert kept == dm.fresh_mutants(e, set(ids))  # repeatable
    assert 0 < len(kept) < 30 and set(kept) <= set(ids[640:])  # about 5% of the 160 new ones


def test_the_port_fingerprint_leaves_out_the_runtime(tmp_path):
    (tmp_path / "service").mkdir()
    (tmp_path / "cobolrt").mkdir()
    (tmp_path / "service" / "X.java").write_text("class X {}", encoding="utf-8")
    (tmp_path / "cobolrt" / "Cobol.java").write_text("class Cobol {}", encoding="utf-8")
    port, runtime = dm.port_sha(tmp_path), dm.runtime_sha(tmp_path)
    (tmp_path / "cobolrt" / "Cobol.java").write_text("/* reworded */ class Cobol {}", encoding="utf-8")
    assert dm.port_sha(tmp_path) == port and dm.runtime_sha(tmp_path) != runtime
    (tmp_path / "service" / "X.java").write_text("class X { int y; }", encoding="utf-8")
    assert dm.port_sha(tmp_path) != port


def test_a_mutant_keeps_its_id_when_a_line_is_added_above_it():
    import mutation as mu

    ops = set(mu.OPERATORS)
    code = "class X {\n  int f(int a) {\n    if (a > 1) {\n      return 2;\n    }\n    return a + 1;\n  }\n}\n"
    before = {m.id: m.before for m in mu.mutants_of("service/X.java", code, ops)}
    assert before
    moved = code.replace("  int f(int a) {\n", "  int f(int a) {\n    g();\n")
    after = {m.id: m.before for m in mu.mutants_of("service/X.java", moved, ops)}
    assert set(before) <= set(after) and {v for k, v in after.items() if k not in before} == {"g();"}
    edited = code.replace("return a + 1;", "return a + 7;")
    now = mu.mutants_of("service/X.java", edited, ops)
    assert {m.id for m in now} != set(before)  # an edited line's mutants are new


def test_identical_lines_keep_apart_ids():
    import mutation as mu

    code = "class X {\n  void f(int a) {\n    a = a + 1;\n    a = a + 1;\n  }\n}\n"
    ms = mu.mutants_of("service/X.java", code, set(mu.OPERATORS))
    assert len({m.id for m in ms}) == len(ms)


def test_resync_lines_moves_a_carried_survivor_to_the_moved_ports_line(tmp_path):
    """#7955: an id hashes the change, not its line, so a survivor `refresh` carried across a moved port kept the old
    line and `survivor_attack facts` read the wrong text (or past the file's end). `resync_lines` renews it."""
    import mutation as mu

    port = tmp_path / "service"
    port.mkdir()
    code = "class X {\n  void f(int a) {\n    a = a + 1;\n  }\n}\n"
    (port / "X.java").write_text(code, encoding="utf-8")
    found = mu.all_mutants(tmp_path, set(mu.OPERATORS), dm.FILES)
    assert found
    m = found[0]
    stale = {"id": m.id, "op": m.op, "file": m.file, "line": m.line + 40, "before": m.before, "after": m.after}
    gone = {**stale, "id": "ffffffffff", "line": 99}  # not in the port: left as it was
    out = dm.resync_lines({"survived": [stale, gone]}, tmp_path)
    assert out["survived"][0]["line"] == m.line
    assert out["survived"][1]["line"] == 99


# ---- sibling cases (#6166) ---------------------------------------------------------------------------------------
def sibling_env(monkeypatch, verdicts, sib_sha="s1"):
    written, stated = {}, {}
    survivors = [claim(S1, "case-gap"), claim(S2, "case-gap")]
    fresh = entry(inputs={"port": "p", **FP})
    monkeypatch.setattr(dm, "load", lambda path=dm.LEDGER, **_: {CASE: written.get(CASE) or fresh})
    monkeypatch.setattr(dm, "load_survivors", lambda path=dm.SURVIVORS, **_: {CASE: stated.get(CASE, survivors)})
    monkeypatch.setattr(dm, "fingerprints", lambda case: {"case": {"sha256": sib_sha}})
    monkeypatch.setattr(dm, "write", lambda case, ent, path=None: written.update({case: ent}))
    monkeypatch.setattr(dm, "write_survivors", lambda case, ents, path=None: stated.update({case: ents}))
    results = [{**s, "verdict": v} for s, v in zip((S1, S2), verdicts, strict=True)]
    return written, stated, results


def test_a_sibling_kill_leaves_survived_and_drops_its_claim(monkeypatch):
    written, stated, results = sibling_env(monkeypatch, ("killed", "survived"))
    assert dm.apply_sibling(CASE, "other-case", results) == 0
    e = written[CASE]
    assert [s["id"] for s in e["survived"]] == [S2["id"]]
    assert S1["id"] in e["killed"] and e["counts"]["survived"] == 1
    assert e["siblings"]["other-case"]["killed"] == [S1["id"]]
    assert e["siblings"]["other-case"]["ran"] == 2
    assert [c["id"] for c in stated[CASE]] == [S2["id"]]  # the killed mutant's stated verdict is gone


def test_a_sibling_that_kills_nothing_exits_nonzero_and_keeps_every_claim(monkeypatch):
    written, stated, results = sibling_env(monkeypatch, ("survived", "survived"))
    assert dm.apply_sibling(CASE, "other-case", results) == 1
    assert len(written[CASE]["survived"]) == 2
    assert written[CASE]["siblings"]["other-case"]["killed"] == []
    assert len(stated[CASE]) == 2


def test_a_sibling_run_that_missed_a_survivor_is_refused(monkeypatch):
    written, _, results = sibling_env(monkeypatch, ("killed", "killed"))
    assert dm.apply_sibling(CASE, "other-case", results[:1]) == 1
    assert CASE not in written


def test_a_survivor_the_sibling_kind_never_runs_stays_a_survivor(monkeypatch):
    """#11193: a call-kind sibling leaves `dd` / `runBatch` out of scope, so those survivors are not judged."""
    written, _, results = sibling_env(monkeypatch, ("killed", "survived"))
    padded, n = dm.pad_unreached(CASE, results[:1])
    assert n == 1 and [r["verdict"] for r in padded] == ["killed", "survived"]
    assert dm.apply_sibling(CASE, "other-case", padded) == 0
    assert [s["id"] for s in written[CASE]["survived"]] == [S2["id"]]


def test_a_moved_sibling_case_stales_the_entry(monkeypatch):
    sibling_env(monkeypatch, ("killed", "survived"), sib_sha="now")
    e = entry(siblings={"other-case": {"case": "then", "killed": ["x"], "ran": 2}}, inputs={"port": "p", **FP})
    assert dm.stale(e, {k: v for k, v in FP.items()}) == ["sibling:other-case"]
    e["siblings"]["other-case"]["case"] = "now"
    assert dm.stale(e, dict(FP)) == []


def test_a_moved_sibling_is_renewed_when_its_kills_still_die(monkeypatch):
    monkeypatch.setattr(dm, "fingerprints", lambda case: {"case": {"sha256": "now"}})
    e = entry(siblings={"other-case": {"case": "then", "killed": ["a", "b"], "ran": 3}})
    got = {"other-case": [{"id": "a", "verdict": "killed"}, {"id": "b", "verdict": "timeout"}]}
    assert dm.renew_siblings(e, got) == []
    assert e["siblings"]["other-case"]["case"] == "now"


def test_a_sibling_that_stops_killing_stays_stale_and_is_named(monkeypatch):
    monkeypatch.setattr(dm, "fingerprints", lambda case: {"case": {"sha256": "now"}})
    e = entry(siblings={"other-case": {"case": "then", "killed": ["a", "b"], "ran": 3}})
    got = {"other-case": [{"id": "a", "verdict": "killed"}, {"id": "b", "verdict": "survived"}]}
    assert dm.renew_siblings(e, got) == ["other-case:b"]
    assert e["siblings"]["other-case"]["case"] == "then"  # still stale: the claim is wrong
    e2 = entry(siblings={"other-case": {"case": "then", "killed": ["a"], "ran": 3}})
    assert dm.renew_siblings(e2, {"other-case": []}) == ["other-case:a"]  # not re-run is not killed


def test_rebase_prunes_the_sibling_kills_the_moved_port_no_longer_has():
    """#11007: `siblings[*].killed` kept mutant ids the moved port had dropped, and the re-judge then reported each as
    a kill that "no longer dies", which failed the nightly."""
    sib = {"case": "then", "ran": 9, "date": "2026-11-27"}
    e = entry(siblings={"some": {**sib, "killed": ["k1", "gone1"]}, "none": {**sib, "killed": ["k2"]},
                        "all": {**sib, "killed": ["gone1", "gone2"]}})  # fmt: skip
    out = dm.rebase_entry(e, {"k1", "k2", "k3", "s1", S1["id"], S2["id"]})
    assert out["siblings"] == {"some": {**sib, "killed": ["k1"]}, "none": {**sib, "killed": ["k2"]}}
    assert e["siblings"]["some"]["killed"] == ["k1", "gone1"]  # the input is not changed
    assert "siblings" not in dm.rebase_entry(entry(), {"k1"})


def test_a_rebased_entry_only_loses_the_sibling_kills_that_exist_and_survive(monkeypatch):
    monkeypatch.setattr(dm, "fingerprints", lambda case: {"case": {"sha256": "now"}})
    e = entry(siblings={"other-case": {"case": "then", "killed": ["k1", "k2", "gone"], "ran": 3}})
    out = dm.rebase_entry(e, {"k1", "k2"})
    got = {"other-case": [{"id": "k1", "verdict": "killed"}, {"id": "k2", "verdict": "survived"}]}
    assert dm.renew_siblings(out, got) == ["other-case:k2"]


# 2026-11-07: COSGN00C's 718 recorded survivors re-ran for ~100 min, past the job's limit; the night was cancelled.


def test_shards_split_every_stale_case_once_balanced_by_survivors():
    ledger = {"big": {"survived": list(range(700))}, "mid": {"survived": list(range(300))},
              "a": {"survived": list(range(250))}, "b": {"survived": list(range(250))}, "tiny": {}}  # fmt: skip
    cases = ["a", "b", "big", "mid", "tiny"]
    parts = [dm.shard_cases(cases, ledger, (i, 3)) for i in (1, 2, 3)]
    assert sorted(c for p in parts for c in p) == sorted(cases)  # each case in exactly one shard
    assert parts[0] == ["big"]  # the largest alone
    assert [dm.shard_cases(cases, ledger, (i, 3)) for i in (1, 2, 3)] == parts  # deterministic
    assert dm.shard_cases(cases, ledger, None) == cases
    assert dm._shard_arg("2/3") == (2, 3)
    for bad in ("0/3", "4/3", "x"):
        with pytest.raises(Exception):
            dm._shard_arg(bad)


def test_a_case_whose_survivor_rerun_cannot_fit_the_budget_is_left_before_it_starts(monkeypatch, tmp_path, capsys):
    written, calls = refresh_env(monkeypatch, tmp_path, True, {**FP, "case": "a2"}, ("survived", "survived"))
    monkeypatch.setattr(dm, "SECONDS_PER_MUTANT", 3600)  # 2 survivors: ~2 h, more than the 90 min budget
    assert dm.refresh([CASE], tmp_path, budget_min=90) == 2  # a warning for the lane, never a cancelled job
    assert calls == [] and written == {}
    assert "does not fit what is left of the budget of 90 min" in capsys.readouterr().out
    monkeypatch.setattr(dm, "SECONDS_PER_MUTANT", 1)
    assert dm.refresh([CASE], tmp_path, budget_min=90) == 0 and calls  # it fits: it runs


def test_refresh_runs_only_its_shard(monkeypatch, tmp_path, capsys):
    written, calls = refresh_env(monkeypatch, tmp_path, True, {**FP, "case": "a2"}, ("survived", "survived"))
    monkeypatch.setattr(dm, "shard_cases", lambda todo, ledger, shard: [] if shard == (2, 2) else todo)
    assert dm.refresh([CASE], tmp_path, shard=(2, 2)) == 0 and calls == []
    assert "shard 2/2: 0 of the 1 stale" in capsys.readouterr().out
    assert dm.refresh([CASE], tmp_path, shard=(1, 2)) == 0 and calls


def test_compiles_only_file_passes_program_sources_and_sourcepath(monkeypatch, tmp_path):
    """#8599: the program's files (B too: a constant mutated in A is inlined into B), never the runtime's."""
    import subprocess
    import javac_server
    import mutation as mu

    port = tmp_path / "port"
    (port / "service").mkdir(parents=True)
    (port / "cobolrt").mkdir(parents=True)
    (port / "service" / "A.java").write_text("class A {}\n", encoding="utf-8")
    (port / "service" / "B.java").write_text("class B {}\n", encoding="utf-8")
    (port / "cobolrt" / "R.java").write_text("class R {}\n", encoding="utf-8")
    seen: list[list[str]] = []

    def fake_javac(cmd, **kw):
        seen.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(javac_server, "javac", fake_javac)
    monkeypatch.setattr(mu, "_java_env", lambda: {"JAVA_HOME": str(tmp_path)})
    ok, _ = mu.compiles(port, "/cp/classes", tmp_path / "out", only_file="service/A.java")
    assert ok and len(seen) == 1
    assert str(port / "service" / "A.java") in seen[0]
    assert str(port / "service" / "B.java") in seen[0]
    assert str(port / "cobolrt" / "R.java") not in seen[0]
    assert "-sourcepath" in seen[0]


def test_write_mutant_hardlinks_without_mutating_source(tmp_path):
    import mutation as mu

    port = tmp_path / "port"
    (port / "service").mkdir(parents=True)
    orig_a = port / "service" / "A.java"
    orig_b = port / "service" / "B.java"
    orig_a.write_text("class A { int x = 1; }\n", encoding="utf-8")
    orig_b.write_text("class B {}\n", encoding="utf-8")
    m = mu.Mutant("m1", "service/A.java", 1, "LIT", "1", "2", orig_a.read_text().index("1"), 1, "2")
    dest = mu.write_mutant(port, m, tmp_path / "dest")
    assert "int x = 2;" in (dest / "service" / "A.java").read_text(encoding="utf-8")
    assert "int x = 1;" in orig_a.read_text(encoding="utf-8")
    assert (dest / "service" / "B.java").stat().st_ino == orig_b.stat().st_ino


def _results(killed=0, survived=0, **other):
    return [{"id": f"{v}{i:05d}", "verdict": v} for v, n in (("killed", killed), ("survived", survived), *other.items())
            for i in range(n)]  # fmt: skip


def test_a_run_that_kills_every_judged_mutant_is_refused_as_a_broken_judge(monkeypatch):
    """#7954 (2026-11-18): the one-JVM runner lost the X23 stop mark and reported every UPDCUST / ABNDPROC mutant killed.
    30 judged and none surviving is refused; fewer judged, any survivor, or the override is not."""
    monkeypatch.delenv(dm.ALLOW_ALL_KILLED_ENV, raising=False)
    assert "all 30 judged mutants were killed" in dm.all_killed_reason(_results(killed=30))
    assert dm.all_killed_reason(_results(killed=29)) is None  # too few to say
    assert dm.all_killed_reason(_results(killed=400, survived=1)) is None
    # stillborn / timeout / error are not judged by the proof: they neither make nor break the tripwire
    assert dm.all_killed_reason(_results(killed=29, stillborn=50, timeout=5)) is None
    assert dm.all_killed_reason(_results(killed=30, stillborn=50)) is not None
    monkeypatch.setenv(dm.ALLOW_ALL_KILLED_ENV, "1")
    assert dm.all_killed_reason(_results(killed=30)) is None


def test_record_writes_no_ledger_for_an_all_killed_run(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv(dm.ALLOW_ALL_KILLED_ENV, raising=False)
    (tmp_path / "mutation.json").write_text(json.dumps({"results": _results(killed=40)}), encoding="utf-8")
    monkeypatch.setattr(dm, "write", lambda *a, **k: pytest.fail("an all-killed run was written as a ledger"))
    assert dm.record(CASE, tmp_path, tmp_path / "port") == 1
    assert f"{CASE}: not recorded: all 40 judged mutants were killed" in capsys.readouterr().out


def test_refresh_skip_db2_leaves_a_db2_ledger_alone(monkeypatch, tmp_path, capsys):  # #9209
    written, calls = refresh_env(monkeypatch, tmp_path, False, {**FP, "case": "a2"}, ("survived", "survived"))
    monkeypatch.setattr(dm, "is_db2", lambda case: True)
    monkeypatch.setattr(dm, "translate", lambda cases, work: pytest.fail("a Db2 case must not be translated"))
    assert dm.refresh([CASE], tmp_path, skip_db2=True) == 0
    assert written == {} and calls == []
    assert "left for a run with Db2" in capsys.readouterr().out


def test_refresh_skip_db2_runs_a_non_db2_case_as_before(monkeypatch, tmp_path):  # #9209
    written, calls = refresh_env(monkeypatch, tmp_path, True, {**FP, "case": "a2"}, ("survived", "survived"))
    monkeypatch.setattr(dm, "is_db2", lambda case: False)
    assert dm.refresh([CASE], tmp_path, skip_db2=True) == 0
    assert calls and CASE in written


def test_is_db2_reads_the_case_section():
    cases = {c.parent.name: c for c in dm.CASES.glob("cbsa-*/case.json")}
    assert dm.is_db2("cbsa-acctctrl") and dm.is_db2("cbsa-custctrl") and dm.is_db2("cbsa-updacc")
    assert "cbsa-abndproc" in cases and not dm.is_db2("cbsa-abndproc")


def test_the_nightly_det_mutation_step_skips_db2_cases():  # #9209: that job has no Db2 container
    text = (dm.REPO / ".github" / "workflows" / "evidence-refresh.yml").read_text(encoding="utf-8")
    step = text[text.index("python -u tests/tools/det_mutation.py refresh") :].split("\n", 1)[0]
    assert "--skip-db2" in step
    assert dm.main(["refresh", "--work", "x", "--skip-db2", "nosuchcase"]) == 0  # the flag parses; nothing stale


def test_no_workflow_runs_a_det_mutation_batch_without_skipping_db2():  # #9209 class: every runner here has no Db2
    import re

    seen = 0
    for wf in sorted((dm.REPO / ".github" / "workflows").glob("*.yml")):
        text = wf.read_text(encoding="utf-8").replace("\\\n", " ")
        for line in text.splitlines():
            if line.lstrip().startswith("#") or not re.search(r"det_mutation\.py\s+(refresh|run)\b", line):
                continue
            seen += 1
            assert "--skip-db2" in line, f"{wf.name}: a det mutation batch on a runner with no Db2: {line.strip()}"
    assert seen, "the nightly det-mutation refresh step moved: update this pin"


# ---- receipts (#8033) -------------------------------------------------------------------------------------------------
def receipt_env(monkeypatch, tmp_path, ported=True, drift=None, verdicts=("survived", "survived"), **over):
    """`refresh_env` plus a committed entry as `refresh` would leave it and a receipts file in tmp_path."""
    written, calls = refresh_env(monkeypatch, tmp_path, ported, drift or {**FP, "generator": "g2"}, verdicts)
    live = dm.load()[CASE]
    every = {*live["killed"], *live["stillborn"], S1["id"], S2["id"]}
    live.update({"every": " ".join(sorted(every)), "mutants": len(every), **over})
    committed = json.loads(json.dumps(live))
    monkeypatch.setattr(dm, "mutant_ids", lambda case, port: set(every))
    monkeypatch.setattr(dm, "committed", lambda path=None, case=None: {CASE: json.loads(json.dumps(committed))})
    monkeypatch.setattr(dm, "RECEIPTS", tmp_path / "receipts.json")
    return written, calls, committed


@pytest.mark.parametrize("ported", [True, False])  # False: the port's bytes moved, same mutants and lines
def test_refresh_receipts_leaves_a_fingerprint_only_move_out_of_the_ledger(monkeypatch, tmp_path, ported):
    written, calls, committed = receipt_env(monkeypatch, tmp_path, ported)
    assert dm.refresh([CASE], tmp_path, receipts=True) == 0
    assert written == {} and calls == []
    r = dm.load_receipts()[CASE]
    assert r["claim"] == dm.claim_digest(committed) and r["inputs"]["generator"] == "g2"
    applied = dm.apply_receipts({CASE: committed}, dm.load_receipts())[CASE]
    assert applied["inputs"]["generator"] == "g2" and applied["inputs"]["port"] != "other"
    assert dm.claim_digest(applied) == dm.claim_digest(committed)
    assert committed["inputs"]["generator"] == "g"


@pytest.mark.parametrize(
    "drift, verdicts, over",
    [
        ({**FP, "case": "a2"}, ("survived", "survived"), {}),  # a case move re-runs: date, commit and `refreshed`
        ({**FP, "corpus": "b2"}, ("survived", "killed"), {}),  # a verdict and the counts move
        ({**FP, "generator": "g2"}, ("survived", "survived"), {"port_moved": True}),  # the flag is cleared
        ({**FP, "generator": "g2"}, ("survived", "survived"), {"every": ""}),  # the mutant list moves
    ],
)
def test_refresh_receipts_still_writes_a_moved_claim(monkeypatch, tmp_path, drift, verdicts, over):
    written, _, committed = receipt_env(monkeypatch, tmp_path, True, drift, verdicts, **over)
    if over.get("every") == "":  # the committed file lists none; refresh records the port's
        committed["every"] = ""
    dm.write_receipts({CASE: {"claim": "old", "inputs": {}}})
    dm.refresh([CASE], tmp_path, receipts=True)
    assert CASE in written and CASE not in dm.load_receipts()


def test_refresh_without_receipts_writes_the_ledger(monkeypatch, tmp_path):
    written, _, _ = receipt_env(monkeypatch, tmp_path)
    assert dm.refresh([CASE], tmp_path) == 0
    assert written[CASE]["inputs"]["generator"] == "g2" and not dm.RECEIPTS.exists()


def test_a_receipt_applied_keeps_refresh_from_translating_again(monkeypatch, tmp_path, capsys):
    _, _, committed = receipt_env(monkeypatch, tmp_path)
    assert dm.refresh([CASE], tmp_path, receipts=True) == 0
    applied = dm.apply_receipts({CASE: committed}, dm.load_receipts())
    monkeypatch.setattr(dm, "load", lambda path=None, **_: applied)
    monkeypatch.setattr(dm, "_run_translate", lambda *a, **k: pytest.fail("translated again"))
    capsys.readouterr()
    assert dm.refresh([CASE], tmp_path, receipts=True) == 0
    assert "nothing stale" in capsys.readouterr().out


def receipt(committed, at, **inputs):
    return {"claim": dm.claim_digest(committed), "inputs": {**committed["inputs"], **inputs}, "at": at}


def test_a_receipt_for_another_claim_or_blocking_input_is_ignored(monkeypatch, tmp_path):
    e = entry()
    good = receipt(e, "t", generator="g2")
    assert dm.apply_receipts({CASE: e}, {CASE: good})[CASE]["inputs"]["generator"] == "g2"
    for bad in (
        {**good, "claim": "another"},
        receipt(e, "t", case="a2"),
        receipt(e, "t", corpus="b2"),
        {**good, "inputs": None},
    ):
        assert dm.apply_receipts({CASE: e}, {CASE: bad}) == {CASE: e}
    path = tmp_path / "led"
    dm.write(CASE, e, path)
    monkeypatch.setattr(dm, "LEDGER", path)
    monkeypatch.setattr(dm, "RECEIPTS", tmp_path / "receipts.json")
    assert dm.load() == {CASE: e}  # no file: the committed entries
    dm.write_receipts({CASE: good})
    assert dm.load()[CASE]["inputs"]["generator"] == "g2" and dm.committed()[CASE] == e


def test_merging_shard_receipts_keeps_the_newest_and_prunes(monkeypatch, tmp_path):
    e = entry()
    monkeypatch.setattr(
        dm, "committed", lambda path=None, case=None: {CASE: e, "same": e, "moved": entry(date="2027-01-01")}
    )
    monkeypatch.setattr(dm, "RECEIPTS", tmp_path / "receipts.json")
    dm.write_receipts({CASE: receipt(e, "2026-12-01", generator="old"), "moved": receipt(e, "x", generator="g2")})
    shard = tmp_path / "shard-1.json"
    dm.write_receipts({CASE: receipt(e, "2026-12-02", generator="new"), "same": receipt(e, "t")}, shard)
    older = tmp_path / "shard-2.json"
    dm.write_receipts({CASE: receipt(e, "2026-11-30", generator="older")}, older)
    assert dm.main(["receipts", str(shard), str(older), str(tmp_path / "absent.json")]) == 0
    kept = dm.load_receipts()
    assert list(kept) == [CASE] and kept[CASE]["inputs"]["generator"] == "new"


def sibling_refresh(monkeypatch, tmp_path, port_moved, sib_verdict, sib_case="same"):
    """refresh() of an entry with one recorded sibling kill (k1); returns the entry written and the sibling runs."""
    import mutation as mu

    every = ["k1", "k2", "k3", "s1", S1["id"], S2["id"]]
    if port_moved:
        written, _ = carry_env(monkeypatch, tmp_path, every, [rr(S1, "survived"), rr(S2, "survived")])
    else:  # only the generator drifted: the port's bytes are the entry's
        written, _ = refresh_env(monkeypatch, tmp_path, True, DRIFT, ("survived", "survived"))
    dm.load()[CASE]["siblings"] = {"sib": {"case": "a" if sib_case == "same" else "old", "ran": 3, "killed": ["k1"]}}
    ran = []
    own = mu.run

    def fake_run(case, *args, **kw):
        if case != "sib":
            return own(case, *args, **kw)
        ran.append(case)
        return {"results": [{"id": "k1", "verdict": sib_verdict}]}

    monkeypatch.setattr(mu, "run", fake_run)
    return written, ran


def test_a_moved_port_rejudges_the_kills_of_an_unmoved_sibling(monkeypatch, tmp_path):
    """#11153: the port moved and made a sibling-killed mutant equivalent; the claim was carried until the sibling
    case next changed."""
    written, ran = sibling_refresh(monkeypatch, tmp_path, True, "killed")
    assert dm.refresh([CASE], tmp_path) == 0
    assert ran == ["sib"] and written[CASE]["siblings"]["sib"]["killed"] == ["k1"]
    assert dm.sibling_moved(written[CASE]) == []


def test_a_kill_lost_to_a_moved_port_warns_withholds_l5_and_stays_stale(monkeypatch, tmp_path, capsys):
    """Owner 2026-12-28: what a run finds is a report warning, not a failed night; the lost kill still withholds L5,
    so a stale entry (which keeps the level it measured) cannot keep L5 on a kill it no longer has."""
    written, _ = sibling_refresh(monkeypatch, tmp_path, True, "survived")
    assert dm.refresh([CASE], tmp_path) == 0
    assert "warning: sibling kill sib:k1 no longer dies" in capsys.readouterr().out
    assert dm.sibling_moved(written[CASE]) == ["sibling:sib"]  # though the sibling's case.json did not move
    assert written[CASE]["lost_kills"] == ["sib:k1"]
    s = dm.summary(CASE, written[CASE])
    assert s["lost_kills"] == ["sib:k1"] and not s["l5"] and "sibling kills no longer die" in dm.describe(s)


def test_an_unmoved_port_leaves_an_unmoved_sibling_alone(monkeypatch, tmp_path):
    _, ran = sibling_refresh(monkeypatch, tmp_path, False, "survived")
    assert dm.refresh([CASE], tmp_path) == 0 and ran == []


def test_an_unmoved_port_still_rejudges_a_moved_sibling(monkeypatch, tmp_path):
    written, ran = sibling_refresh(monkeypatch, tmp_path, False, "killed", sib_case="moved")
    assert dm.refresh([CASE], tmp_path) == 0 and ran == ["sib"]
    assert written[CASE]["siblings"]["sib"]["case"] == "a"


def test_a_port_not_proven_on_the_sibling_fails_the_case_only(monkeypatch, tmp_path, capsys):
    import mutation as mu

    written, _ = sibling_refresh(monkeypatch, tmp_path, True, "killed")
    own = mu.run

    def unproven(case, *args, **kw):
        if case == "sib":
            raise SystemExit("sib: the det port is not proven")
        return own(case, *args, **kw)

    monkeypatch.setattr(mu, "run", unproven)
    assert dm.refresh([CASE], tmp_path) == 1
    assert "not proven" in capsys.readouterr().out and CASE not in written


def test_rejudge_runs_only_the_matching_survivors(monkeypatch, tmp_path):
    written, calls = refresh_env(monkeypatch, tmp_path, True, FP, ("survived", "killed"))
    assert dm.rejudge([CASE], r"^f\(\);", tmp_path) == 0  # S2's stated `equivalent` claim is refuted: warned
    only = json.loads((calls[0][1] / "mutation.json").read_text(encoding="utf-8"))
    assert [r["id"] for r in only["results"]] == [S2["id"]]
    e = written[CASE]
    assert e["survived"] == [S1] and S2["id"] in e["killed"] and e["refreshed"]["survivors_rerun"] == 1


def test_rejudge_writes_nothing_without_a_kill_or_a_match(monkeypatch, tmp_path):
    written, calls = refresh_env(monkeypatch, tmp_path, True, FP, ("survived", "survived"))
    assert dm.rejudge([CASE], r"f\(\)", tmp_path) == 0 and written == {} and len(calls) == 1
    assert dm.rejudge([CASE], "nothing", tmp_path) == 0 and len(calls) == 1


@pytest.mark.parametrize("ported, fresh", [(False, FP), (True, {**FP, "case": "a2"})])
def test_rejudge_refuses_a_moved_port_or_a_stale_entry(monkeypatch, tmp_path, ported, fresh):
    written, calls = refresh_env(monkeypatch, tmp_path, ported, fresh, ("killed", "killed"))
    assert dm.rejudge([CASE], r"f\(\)", tmp_path) == 1
    assert written == {} and calls == []


def test_rejudge_drop_refuted_removes_the_wrong_claim(monkeypatch, tmp_path):
    written, _ = refresh_env(monkeypatch, tmp_path, True, FP, ("survived", "killed"))
    kept = {}
    monkeypatch.setattr(dm, "write_survivors", lambda case, entries, path=None: kept.update({case: entries}))
    monkeypatch.setattr(dm, "survivors_sha", lambda case: "new")
    assert dm.rejudge([CASE], r"f\(\)", tmp_path, drop_refuted=True) == 0
    assert kept[CASE] == [claim(S1)] and written[CASE]["inputs"]["survivors"] == "new"


# ---- a verdict follows a re-keyed mutant only when nothing is in doubt ------------------------------------------------
def _sv(i, method="p10", twins=1, before="x = 1;", after="x = 2;", line=5):
    return {"id": i, "op": "CON", "file": "service/X.java", "line": line, "before": before, "after": after,
            "method": method, "twins": twins}  # fmt: skip


def _entry(*survivors, every=""):
    return {"survived": list(survivors), "killed": [], "stillborn": [], "every": every}


def _verdict(i="old", **over):
    return {"id": i, "op": "CON", "line": 5, "before": "x = 1;", "after": "x = 2;", "verdict": "equivalent",
            "reason": "x is overwritten by the next MOVE before any read of it", **over}  # fmt: skip


def test_a_verdict_is_carried_to_the_same_line_of_the_same_method_under_a_new_id():
    old, new = _entry(_sv("old"), every="old k"), _entry(_sv("new", line=9), every="new k")
    (got,) = dm.carried(old, new, {"old": _verdict()}, {"old"})
    assert (got["id"], got["line"], got["verdict"], got["carried_from"], got["carried_note"]) == (
        "new", 9, "equivalent", "old", True)  # fmt: skip
    (again,) = dm.carried(new, _entry(_sv("third"), every="third"), {"new": got}, set())
    assert again["carried_from"] == "old" and again["carried_note"] is True  # still tied to the note


@pytest.mark.parametrize(
    ("was", "now", "verdict", "every"),
    [
        (_sv("old"), _sv("new", method="p20"), _verdict(), "new"),  # another paragraph
        (_sv("old"), _sv("new", before="x = 3;"), _verdict(), "new"),  # another line
        (_sv("old"), _sv("new", after="x = 0;"), _verdict(), "new"),  # another mutation
        (_sv("old", twins=2), _sv("new"), _verdict(), "new"),  # two such sites before: which one was it?
        (_sv("old"), _sv("new", twins=2), _verdict(), "new"),  # two such sites now
        ({k: v for k, v in _sv("old").items() if k != "twins"}, _sv("new"), _verdict(), "new"),  # not stamped
        (_sv("old"), _sv("new"), _verdict(), "new old"),  # the old site is still there
        (_sv("old"), _sv("new"), _verdict(verdict="case-gap"), "new"),
        (_sv("old"), _sv("new"), _verdict(verdict=dm.UNDEFINED), "new"),
        (_sv("old"), _sv("new"), _verdict(before="y = 1;"), "new"),  # the verdict was about another line
    ],
)
def test_any_doubt_leaves_the_new_mutant_unstated(was, now, verdict, every):
    assert dm.carried(_entry(was, every="old"), _entry(now, every=every), {"old": verdict}, {"old"}) == []


def test_a_mutant_judged_before_or_already_stated_takes_nothing():
    old = _entry(_sv("old"), every="old new")
    assert dm.carried(old, _entry(_sv("new"), every="new"), {"old": _verdict()}, {"old"}) == []
    old = _entry(_sv("old"), every="old")
    stated = {"old": _verdict(), "new": _verdict("new", verdict="case-gap")}
    assert dm.carried(old, _entry(_sv("new"), every="new"), stated, {"old"}) == []


def test_carry_writes_beside_the_runs_and_goes_when_its_note_goes(monkeypatch, tmp_path):
    floating_env(monkeypatch, tmp_path)
    dm.write_survivors("a", [_verdict()], dm.SURVIVORS)
    assert dm.carry("a", _entry(_sv("old"), every="old"), _entry(_sv("new"), every="new")) == 1
    assert [e["id"] for e in dm.load_survivors(dm.SURVIVORS)["a"]] == ["old", "new"]
    assert [e["id"] for e in dm._entries(dm.SURVIVORS)["a"]] == ["old"]  # the notes are not written
    dm.write_survivors("a", [_verdict(verdict="case-gap")], dm.SURVIVORS)
    assert [e["id"] for e in dm.load_survivors(dm.SURVIVORS)["a"]] == ["old"]  # the note changed: not carried
    dm.write_survivors("a", [], dm.SURVIVORS)
    assert dm.load_survivors(dm.SURVIVORS)["a"] == []
    assert dm.carry("a", None, _entry(_sv("new"))) == 0


def test_stamp_sites_names_the_method_and_counts_identical_changes_in_it(tmp_path):
    import mutation as mu

    (tmp_path / "service").mkdir()
    (tmp_path / "service" / "X.java").write_text(
        "class X {\n    void p10() {\n        a = 7;\n        a = 7;\n    }\n    void p20() {\n        a = 7;\n    }\n}\n",
        encoding="utf-8",
    )
    every = mu.all_mutants(tmp_path, {"CON"}, "service/*.java")
    entry = dm.stamp_sites({"survived": [{"id": m.id} for m in every]}, every, tmp_path)
    assert [(s["method"], s["twins"]) for s in entry["survived"]] == [("p10", 2), ("p10", 2), ("p20", 1)]


def test_a_question_about_one_case_reads_only_its_files(tmp_path):
    """#11750: every per-case lookup read and decoded every case's ledger. A sibling's file that cannot be decoded
    shows one that still does."""
    led, sur = tmp_path / "det_mutation", tmp_path / "det_mutation_survivors"
    dm.write(CASE, entry(), led)
    dm.write_survivors(CASE, [claim(S1)], sur)
    every, every_sur = dm.load(led), dm.load_survivors(sur)
    for d in (led, sur):
        (d / "other-case.json").write_text("not JSON", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        dm.load_survivors(sur)  # a note on main that cannot be read is an error; a run is only not measured
    for read in (dm.load, dm.committed):
        assert list(read(led)) == [CASE]
    assert dm.load(led, CASE) == every and dm.committed(led, CASE) == every
    assert dm.load_survivors(sur, CASE) == every_sur
    assert dm.load(led, "no-such-case") == {} == dm.load_survivors(sur, "no-such-case")
    assert dm.load(tmp_path / "nothing", CASE) == {}


def test_the_per_case_readers_ask_for_their_case_only(monkeypatch, tmp_path):
    """`stated`, `survivors_sha` and `measured` over the repo's own ledger and notes agree with the all-cases read, and
    never make it."""
    floating_env(monkeypatch, tmp_path)
    monkeypatch.setattr(dm, "RECEIPTS", tmp_path / "receipts.json")
    dm.write(CASE, entry(), dm.LEDGER)
    dm.write_survivors(CASE, [claim(S1)], dm.SURVIVORS)
    every, every_sur = dm.load(), dm.load_survivors()
    case = CASE
    files = dm._case_files

    def one_case(path, asked):
        assert asked is not None, f"{path.name}: read every case's file"
        return files(path, asked)

    monkeypatch.setattr(dm, "_case_files", one_case)
    assert dm.load(case=case) == {case: every[case]}
    assert dm.stated(case) == {e["id"]: e for e in every_sur[case]}
    body = json.dumps(every_sur[case], sort_keys=True, ensure_ascii=False).encode("utf-8")
    assert dm.survivors_sha(case) == hashlib.sha256(body).hexdigest()
    assert dm.measured(case) is not None
    assert dm.measured("no-such-case") is None and dm.stated("no-such-case") == {}


# ---- a reason about our instrument (#12118) ----
@pytest.mark.parametrize(
    "reason",
    [  # the first four were stated `equivalent` and died once the MQ stub recorded the interval
        "at scale 1 it holds 50000 for 5000: the MQ stub acts on the interval only when it is -1 or negative",
        "the MQ stub reads it only as be32(gmo,12), to refuse -1. Bytes 16-19 of the GMO are never read",
        "the MQ stub uses the interval only when it is -1 (refused) or negative (refused)",
        "the runtime reads WaitInterval only to refuse -1 or a smaller value on an empty queue",
        "the stub ignores this option, so the changed value shows nowhere",
        "the queue model does not record MQMD-PRIORITY",
        "the value goes out on the SEND but the proof does not compare it",
        "the option differs and no event carries it",
    ],
)
def test_a_reason_about_the_instrument_is_refused(reason):
    for verdict in ("equivalent", "unreachable"):
        assert any("harness-gap" in p for p in dm.reason_problems(verdict, reason)), verdict
    assert dm.reason_problems("harness-gap", reason) == []


@pytest.mark.parametrize(
    "reason",
    [
        "COUSR01C never reads EIBDATE / EIBTIME and DFHEIBLK is not compared, so their values cannot show",
        "GETSCODE references no EIBDATE, and the proof compares output, COMMAREA and abend, not DFHEIBLK",
        "WS-SAVE-CARD is assigned before its first compare, so the initial image is never compared",
        "both arms end in EXEC CICS RETURN, which throws Goback, so the range end is never compared",
        "HCOPT has no ASSIGN PROGRAM, LINK or XCTL that reads it, and no output carries it",
        "with no HANDLE label condition() throws, and the harness plans no such condition on this command",
    ],
)
def test_a_reason_about_the_program_stands(reason):
    assert dm.instrument_problems(reason) == []


def test_a_hand_edited_note_is_held_to_the_same_rule():
    old = {**claim(S1), "tried": ["x"]}
    new = {**old, "reason": "the stub ignores this option, so the changed value shows nowhere"}
    assert any("our model" in p for p in dm.regressions(CASE, entry(), [new], [old]))
    assert not any(
        "our model" in p for p in dm.regressions(CASE, entry(), [new], [new])
    )  # carried words are not re-read


def test_a_rerun_is_planned_by_the_cases_own_last_run_when_that_was_slower():
    """2026-12-28: the flat rate planned PAUDBUNL to fit and it ran past the step's limit; a case's own measured cost
    (mutant_seconds, over the workers) wins when it is the larger."""
    assert dm.run_seconds({"chosen": 10}, 4) == 10 * dm.SECONDS_PER_MUTANT
    assert dm.run_seconds({"chosen": 10, "mutant_seconds": 40_000}, 4) == 10_000
    assert dm.run_seconds({"chosen": 10, "mutant_seconds": 8}, 4) == 10 * dm.SECONDS_PER_MUTANT
