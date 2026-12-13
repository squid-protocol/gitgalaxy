"""#10127: the Level 2 shape families (call_graph_resolution) are in graph_comparison_ledger.json too."""

import argparse
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import call_graph_resolution as cgr  # noqa: E402
import graph_ledger as gl  # noqa: E402
import tri_comparison_ledger as tl  # noqa: E402


_ENTRY = {"language": "rust", "symbol_type": "import", "status": "validated"}


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    """A scratch ledger and scratch Level 2 baselines: nothing here writes a committed file."""
    path = tmp_path / "ledger.json"
    seed = {"entries": {"k": _ENTRY}, "families": {"call": {"go": {"fp:a": 1}}, "import": {}}}
    path.write_text(json.dumps(seed))
    monkeypatch.setattr(gl, "LEDGER", path)
    monkeypatch.setattr(cgr, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(cgr, "BASELINES", {lang: tmp_path / f"{lang}.json" for lang in cgr.REFERENCES})
    return path


def _row(families=None, **lane_rows):
    row = {"confident_judged": 1, **lane_rows}
    if families is not None:
        row["families"] = families
    return row


def test_merge_keeps_unbucketed_rows_and_every_other_block(ledger):
    gl.merge_resolution_families({"go": {"families": {"fn:a": 2}}, "zig": {"families": {"fp:z": 1}}}, ledger)
    gl.merge_resolution_families({"go": {}, "zig": {"families": {}}}, ledger)
    got = tl.load_ledger(ledger)
    # go was not bucketed the second time; zig was, and is clean now
    assert got["families"]["call_resolution"] == {"go": {"fn:a": 2}, "zig": {}}
    assert got["families"]["call"] == {"go": {"fp:a": 1}}
    assert got["entries"] == {"k": _ENTRY}


def test_a_level_1_merge_keeps_the_level_2_families(ledger):
    gl.merge_resolution_families({"go": {"families": {"fn:a": 2}}}, ledger)
    gl.merge({"go": {"top_causes": [], "top_families": [{"cause": "fp:b", "count": 3}]}}, "call", ledger)
    got = tl.load_ledger(ledger)["families"]
    assert got["call_resolution"] == {"go": {"fn:a": 2}}
    assert got["call"] == {"go": {"fp:b": 3}}


def _lane_language():
    lang = next(lang for lang in sorted(cgr.REFERENCES) if cgr.lanes(lang))
    return lang, cgr.lanes(lang)[0]


@pytest.mark.parametrize(("ci", "regenerate"), [(True, False), (False, False), (False, True)])
def test_only_regenerate_writes_the_ledger_with_each_lane(ledger, monkeypatch, ci, regenerate):
    lang, lane = _lane_language()
    monkeypatch.setattr(cgr, "render", lambda *a: "")
    monkeypatch.setattr(cgr, "regressions", lambda *a: [])
    current = _row({"fp:a": 1}, **{lane: _row({"fn:b": 2})})
    cgr.BASELINES[lang].write_text(json.dumps(current))
    before = ledger.read_text()
    assert cgr._gate(lang, current, argparse.Namespace(ci=ci, regenerate=regenerate, summary=None)) == 0
    if regenerate:
        got = tl.load_ledger(ledger)["families"]["call_resolution"]
        assert got == {lang: {"fp:a": 1}, f"{lang} ({lane})": {"fn:b": 2}}
    else:
        assert ledger.read_text() == before


def test_sync_ledger_copies_the_baselines_without_a_scan(ledger, monkeypatch):
    def no_scan(*a, **k):
        raise AssertionError("--sync-ledger must not scan")

    monkeypatch.setattr(cgr, "score_language", no_scan)
    for lang, path in cgr.BASELINES.items():
        path.write_text(json.dumps(_row({f"fp:{lang}": 1})))
    assert cgr.main(["all", "--sync-ledger"]) == 0
    got = tl.load_ledger(ledger)["families"]["call_resolution"]
    assert got == {lang: {f"fp:{lang}": 1} for lang in cgr.REFERENCES}


def test_sync_ledger_refuses_what_it_cannot_do(ledger):
    before = ledger.read_text()
    assert cgr.main([sorted(cgr.REFERENCES)[0], "--sync-ledger"]) == 1  # no baseline
    assert cgr.main(["cobol", "--sync-ledger"]) == 2
    for flag in ("--ci", "--regenerate"):
        with pytest.raises(SystemExit):
            cgr.main(["all", "--sync-ledger", flag])
    assert ledger.read_text() == before


def test_committed_ledger_matches_every_committed_level_2_baseline():
    """A baseline regenerated without the ledger (or the reverse) is caught here. To repair:
    `python tests/tools/call_graph_resolution.py all --sync-ledger`."""
    want = {}
    for lang, path in cgr.BASELINES.items():
        row = json.loads(path.read_text())
        for label, cur, _ in cgr._sections(row, row, lang):
            assert "families" in cur, f"{label}: baseline row has no shape families (the gate skips it)"
            want[label] = cur["families"]
    assert tl.load_ledger(gl.LEDGER).get("families", {}).get("call_resolution") == want
