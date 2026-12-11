"""
The contract sheet's own invariants (gitgalaxy/standards/signal_contracts.py).

signal_contract_audit.py checks the sheet against the registry and the authoring
doc; these tests pin the lifecycle rules the sheet promises about itself, so a
row cannot be flipped to `declared` or `stated` without the evidence the state
names (#2897: the declared state).
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tests"))

import signal_contract_audit as audit  # noqa: E402

from gitgalaxy.standards import signal_contracts as sc  # noqa: E402

STATES = ("draft", "declared", "stated")
# The AI/ML pack rules are import-anchored regexes (#4150): they fire on the import
# statement, never on a use, so their unit is the import contract's.
IMPORT_ANCHORED = (
    "llm_orchestrator",
    "llm_vector_store",
    "ml_traditional",
    "dl_frameworks",
    "hardware_bridge",
    "cryptography",
)


def _rows(status: str) -> list[sc.SignalContract]:
    return [c for c in sc.CONTRACTS.values() if c.status == status]


# ==============================================================================
# TEST 1: THE LIFECYCLE HAS EXACTLY THREE STATES
# ==============================================================================
def test_every_row_has_a_known_status():
    bad = {c.name: c.status for c in sc.CONTRACTS.values() if c.status not in STATES}
    assert bad == {}


# ==============================================================================
# TEST 2: A DECLARED OR STATED ROW POINTS AT EVIDENCE THAT EXISTS
# ==============================================================================
@pytest.mark.parametrize("status", ["declared", "stated"])
def test_non_draft_rows_have_an_existing_doc(status):
    missing = [c.name for c in _rows(status) if not c.doc or not (REPO_ROOT / c.doc).is_file()]
    assert missing == [], f"{status} rows without an evidence doc on disk: {missing}"


def test_non_draft_rows_name_their_issue():
    missing = [c.name for c in sc.CONTRACTS.values() if c.status != "draft" and not c.issue]
    assert missing == []


# ==============================================================================
# TEST 3: DECLARED IS THE STATE FOR UNPLANTED, UNGATED ROWS ONLY
# ==============================================================================
# The five planted drafts #8862 declared by sentence so the oracle has a reading to score against; their full family
# audit (rules edited to agree, `stated`) is still owed, and the contradictions are listed in the doc.
PLANTED_DECLARED = frozenset({"safety_bypasses", "doc", "planned_debt", "fragile_debt", "telemetry"})


def test_declared_rows_are_unplanted():
    """A planted row has a corpus cell to hold equal -- it needs the family audit, not a batch sentence."""
    planted = [c.name for c in _rows("declared") if c.planted and c.name not in PLANTED_DECLARED]
    assert planted == []


def test_encapsulation_is_carved_out_of_the_batch():
    """The #2897 batch carved encapsulation out as `draft` because it governs
    _calc_api_exposure and a sentence without the rule audit would have been the
    false `stated`. The family audit landed with #2766 (46 languages, rules edited
    in the same PR, docs/encapsulation_rule_contract.md) -- the carve-out's exit
    condition -- so the row is `stated` now, and this test pins that the promotion
    came WITH its doc rather than by sentence alone."""
    assert sc.CONTRACTS["encapsulation"].status == "stated"
    assert sc.CONTRACTS["encapsulation"].issue == 2766
    assert sc.CONTRACTS["encapsulation"].doc == "docs/encapsulation_rule_contract.md"


# ==============================================================================
# TEST 4: THE SENTENCE IS WHAT THE AUTHORING PROMPT SAYS (the audit's containment check,
#         pinned here for declared rows so a later prompt edit cannot silently drift)
# ==============================================================================
def test_declared_sentences_are_contained_in_the_schema_comment():
    comments = audit.schema_comments()
    drift = []
    for c in _rows("declared"):
        if c.name in sc.EXTENSION_SIGNALS:
            continue  # documented as pack bullets, not `# key:` lines; allowlisted by the audit
        comment = comments.get(c.name)
        if comment is None or audit._normalise(c.contract) not in audit._normalise(comment):
            drift.append(c.name)
    assert drift == []


# ==============================================================================
# TEST 5: KIND FOLLOWS THE RULE'S ANCHOR
# ==============================================================================
def test_import_anchored_pack_rows_are_declarations():
    assert {n: sc.CONTRACTS[n].kind for n in IMPORT_ANCHORED} == dict.fromkeys(IMPORT_ANCHORED, "declaration")
    assert {sc.CONTRACTS[n].unit for n in IMPORT_ANCHORED} == {"declarations"}


def test_structural_boundaries_is_the_only_tally():
    """A tally is never a denominator (count contract corollary 5); #2770 is the one formula that divides by it."""
    assert [c.name for c in sc.CONTRACTS.values() if c.kind == "tally"] == ["structural_boundaries"]


# ==============================================================================
# TEST 6: THE BATCH DID NOT REGRESS THE AUDIT
# ==============================================================================
def test_audit_has_no_findings_outside_its_baseline():
    baseline = audit.load_baseline()
    new = sorted(audit._key(f) for f in audit.run_audit() if audit._key(f) not in baseline)
    assert new == []


# ==============================================================================
# TEST 7: THE RENDERED SHEET IS IN SYNC, AND --ci CATCHES DRIFT (#3341)
# ==============================================================================
def test_committed_render_matches_the_module():
    assert not audit.render_is_stale(), "run `python tests/signal_contract_audit.py --render`"


def test_ci_mode_fails_on_a_stale_render(tmp_path, monkeypatch, capsys):
    stale = tmp_path / "signal_contracts.md"
    stale.write_text(audit.render() + "hand edit\n", encoding="utf-8")
    monkeypatch.setattr(audit, "RENDER_PATH", stale)
    monkeypatch.setattr(audit, "REPO_ROOT", tmp_path)
    assert audit.main(["--ci"]) == 1
    assert "--render" in capsys.readouterr().out

    stale.write_text(audit.render(), encoding="utf-8")
    assert audit.main(["--ci"]) == 0


# ==============================================================================
# TEST 8: THE THREE RESOURCE/CONCURRENCY ROWS WERE DECLARED WITH THEIR EVIDENCE (#8862)
# ==============================================================================
@pytest.mark.parametrize("name", ["debug_prints", "sync_locks", "concurrency"])
def test_resource_family_rows_are_declared_with_their_doc(name):
    c = sc.CONTRACTS[name]
    assert (c.status, c.kind, c.issue, c.planted) == ("declared", "site", 8862, False)
    assert c.doc == "docs/resource_family_contracts.md"
    assert (REPO_ROOT / c.doc).read_text(encoding="utf-8").count(c.contract) == 1


# ==============================================================================
# TEST 9: THE FOUR UNPLANTED DRAFTS WERE DECLARED WITH THEIR EVIDENCE (#8862)
# ==============================================================================
@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("dead_code", "annotation"),
        ("reflection_metaprogramming", "site"),
        ("spec_exposure", "annotation"),
        ("llm_api", "site"),
    ],
)
def test_unplanted_family_rows_are_declared_with_their_doc(name, kind):
    c = sc.CONTRACTS[name]
    assert (c.status, c.kind, c.issue, c.planted) == ("declared", kind, 8862, False)
    assert c.doc == "docs/unplanted_family_contracts.md"
    assert (REPO_ROOT / c.doc).read_text(encoding="utf-8").count(c.contract) == 1


# ==============================================================================
# TEST 10: THE FIVE PLANTED DRAFTS WERE DECLARED WITH THEIR EVIDENCE (#8862)
# ==============================================================================
@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("safety_bypasses", "site"),
        ("doc", "annotation"),
        ("planned_debt", "annotation"),
        ("fragile_debt", "annotation"),
        ("telemetry", "site"),
    ],
)
def test_planted_family_rows_are_declared_with_their_doc(name, kind):
    c = sc.CONTRACTS[name]
    assert (c.status, c.kind, c.issue, c.planted) == ("declared", kind, 8862, True)
    assert c.name in PLANTED_DECLARED
    assert c.doc == "docs/planted_family_contracts.md"
    assert (REPO_ROOT / c.doc).read_text(encoding="utf-8").count(c.contract) == 1


# ==============================================================================
# TEST 11: THE OWNER'S 2026-11-24 RULINGS ON assert AND doc ARE RECORDED (#8862)
# ==============================================================================
def test_assert_and_doc_rulings_are_recorded_not_left_open():
    text = (REPO_ROOT / "docs/resource_family_contracts.md").read_text(encoding="utf-8")
    assert "Left open" not in text
    assert "`assert` is not an abort" in text
    assert "N/A for `doc`" in text
    # The sentence itself never names assert: the ruling excludes it by omission.
    assert "assert" not in sc.CONTRACTS["panics_and_aborts"].contract.lower()


# ==============================================================================
# TEST 12: THE OWNER'S 2026-12-11 EDGE-CASE RULINGS ARE RECORDED AND RENDERED (#8863)
# ==============================================================================
@pytest.mark.parametrize(
    ("name", "needle"),
    [
        ("io", "closing a file, socket or connection is not io"),
        ("cleanup", "closing a file, socket or connection is cleanup"),
        ("concurrency", "wg.Wait()"),
        ("thread_sleeps", "is concurrency, not a sleep"),
        ("thread_sleeps", "setTimeout"),
        ("concurrency", "debounce"),
        ("panics_and_aborts", "t.Fatal"),
    ],
)
def test_2026_12_11_rulings_are_recorded(name, needle):
    c = sc.CONTRACTS[name]
    assert any(r.startswith("2026-12-11") and needle in r for r in c.rulings)
    assert needle in (REPO_ROOT / "docs/signal_contracts.md").read_text(encoding="utf-8")
    # A ruling reads the sentence; the sentence itself is unchanged (and still never names assert).
    assert "assert" not in sc.CONTRACTS["panics_and_aborts"].contract.lower()
