"""gitgalaxy#8009: SIGNAL_DISPLAY_NAMES contract -- one entry per SIGNAL_SCHEMA
signal, its column equal to the recorder's persisted column, unique names, and
docs/signals.md listing every signal."""

from __future__ import annotations

import pathlib

from gitgalaxy.recorders.record_keeper import RecordKeeper
from gitgalaxy.standards.analysis_lens import RECORDING_SCHEMAS, SIGNAL_DISPLAY_NAMES, signal_display_name

SIGNALS = RECORDING_SCHEMAS["SIGNAL_SCHEMA"]
DOC = pathlib.Path(__file__).resolve().parents[2] / "docs" / "signals.md"


def test_every_signal_has_exactly_one_entry():
    assert set(SIGNAL_DISPLAY_NAMES) == set(SIGNALS)


def test_columns_match_the_recorder():
    short = RecordKeeper().SHORT_KEY_MAP
    wrong = {k: (col, short.get(k, k)) for k, (col, _) in SIGNAL_DISPLAY_NAMES.items() if col != short.get(k, k)}
    assert not wrong, f"column drifted from RecordKeeper.SHORT_KEY_MAP: {wrong}"


def test_names_and_columns_are_unique_and_nonempty():
    cols = [c for c, _ in SIGNAL_DISPLAY_NAMES.values()]
    names = [n for _, n in SIGNAL_DISPLAY_NAMES.values()]
    assert all(n.strip() for n in names)
    assert len(set(cols)) == len(cols)
    assert len(set(names)) == len(names)


def test_lookup_accepts_rule_key_or_column():
    assert signal_display_name("structural_boundaries") == signal_display_name("struct_linear")
    assert "Structural Keywords" in signal_display_name("struct_linear")
    assert "Unsafe Constructs" in signal_display_name("state_safety_neg")
    assert signal_display_name("not_a_signal") == "not_a_signal"


def test_docs_table_lists_every_signal():
    text = DOC.read_text(encoding="utf-8")
    missing = [col for col, _ in SIGNAL_DISPLAY_NAMES.values() if f"`{col}`" not in text]
    assert not missing, f"docs/signals.md is missing: {missing}"


AUDIT_LABELLED = (
    "structural_boundaries args safety safety_bypasses api state_mutation reflection_metaprogramming "
    "panics_and_aborts thread_sleeps immutability_locks encapsulation"
).split()


def test_audit_labels_use_the_display_names():
    """gitgalaxy#8009 slice 2b: the audit JSON (FRIENDLY_MAP) labels the 11 misnamed signals
    with their display names, so the two label sources cannot drift apart."""
    friendly = RECORDING_SCHEMAS["FRIENDLY_MAP"]
    wrong = {k: friendly.get(k) for k in AUDIT_LABELLED if friendly.get(k) != SIGNAL_DISPLAY_NAMES[k][1]}
    assert not wrong


RETIRED_LABELS = (
    "Sequential Logic Declarations",
    "Type/Safety Bypasses",
    "Fatal Aborts",
    "Defensive Programming Constructs",
    "Private / Encapsulated Scopes",
    "Exposed API / Public Exports",
    "Immutable Data Declarations",
)


def test_how_to_add_a_language_uses_no_retired_labels():
    """gitgalaxy#8009: the language how-to names signals by their display names."""
    doc = DOC.parent.parent / "gitgalaxy" / "standards" / "how_to_add_a_language.md"
    text = doc.read_text(encoding="utf-8")
    assert not [label for label in RETIRED_LABELS if label in text]


def test_coverage_verdicts_doc_uses_canonical_display_names():
    """docs/signal_coverage_verdicts.md names each signal by its display name (#8009 slice 3)."""
    doc = DOC.parent / "signal_coverage_verdicts.md"
    names = {n for _, n in SIGNAL_DISPLAY_NAMES.values()}
    rows = [ln for ln in doc.read_text(encoding="utf-8").splitlines() if ln.startswith("| ")]
    cells = [ln.split(" | ")[0][2:] for ln in rows[2:]]
    assert cells
    stale = [p for c in cells for p in c.split("; ") if p not in names and p != "Feature Flags"]
    assert not stale, f"not canonical display names: {stale}"


def test_events_is_not_named_for_emitters_alone():
    """gitgalaxy#8009: the events rule also counts subscribers and event-loop polling
    (rust Sender/Receiver, go Subscribe, c epoll_wait/select/poll), so "Event Emitters"
    misdescribed it."""
    name = signal_display_name("events")
    assert name == "Event Channels (emit/subscribe/poll)"
    assert "Emitters" not in name
