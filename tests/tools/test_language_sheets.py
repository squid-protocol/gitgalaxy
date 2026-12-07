"""The per-language evidence sheets: independent stats, a fixed method vocabulary, no overall score.
The loaders read committed baselines, so these cases pin the rules (bins, the Rosetta pass/fail
rule, the vocabulary check) and one end-to-end build over the real baselines."""

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import language_sheets as ls


def test_chip_bins_follow_the_keyword_quality_chart():
    assert [ls.chip_bin(p) for p in (0, 49.9, 50, 79.9, 80, 89.9, 90, 97.9, 98, 100)] == [0, 0, 1, 1, 2, 2, 3, 3, 4, 4]


def test_keyword_bins_run_high_to_low_and_lower_edge_is_inclusive():
    assert [ls.kw_bin(s) for s in (1.0, 0.90, 0.899, 0.75, 0.749, 0.50, 0.499, 0.0)] == [0, 0, 1, 1, 2, 2, 3, 3]
    assert ls.KW_LABELS == (">90", "90-75", "75-50", "<50")


def test_rosetta_snapshot_counts_open_defects_and_variations(tmp_path):
    data = {
        "engine_commit": "abc1234567890",
        "languages": ["x", "y"],
        "ungated_metrics": ["loc"],
        "metrics": {
            "branch": {"x": 3, "y": 4},
            "io": {"x": 1, "y": None},  # y is n/a here: not comparable
            "loc": {"x": 9, "y": 9},  # ungated: not counted
            "doc": {"x": 2, "y": 2},
        },
        "cell_categories": {
            "branch/x": "extraction",  # open defect
            "doc/x": "inherency",  # validated variation, counts as passed
            "doc/y": "unexplained",  # open defect
        },
    }
    src, out = tmp_path / "bias_data.json", tmp_path / "snap.json"
    src.write_text(json.dumps(data))
    ls.refresh_rosetta(src, out)
    snap = json.loads(out.read_text())
    assert snap["engine_commit"] == "abc1234567890"
    assert snap["languages"]["x"] == {"comparable": 3, "open": 1, "variation": 1, "open_cells": ["branch (extraction)"]}
    assert snap["languages"]["y"] == {"comparable": 2, "open": 1, "variation": 0, "open_cells": ["doc (unexplained)"]}


def test_validate_rejects_unknown_methods_and_unexplained_ensembles():
    stats = {
        "functions": {
            "a": ls.Stat(method="magic"),
            "b": ls.Stat(method="ensemble"),
            "c": ls.Stat(method="ensemble"),
        },
    }
    notes = {"c": {"stat_notes": {"functions": "tree-sitter plus ctags; count a function only if both agree"}}}
    problems = ls.validate(stats, notes)
    assert any(p.startswith("a/functions") and "vocabulary" in p for p in problems)
    assert any(p.startswith("b/functions") and "note" in p for p in problems)
    assert not any(p.startswith("c/") for p in problems)


def test_validate_rejects_a_note_for_an_unknown_stat():
    problems = ls.validate({}, {"c": {"stat_notes": {"speed": "fast"}}})
    assert problems == ["notes/c.toml: unknown stat 'speed'"]


def test_every_loader_method_is_in_the_vocabulary():
    """A loader emitting a method outside METHODS would fail validate() at build time; catch it here."""
    _langs, stats = ls.load_all()
    used = {s.method for by_lang in stats.values() for s in by_lang.values()}
    assert used <= ls.METHODS, used - ls.METHODS


def test_build_covers_every_code_language_without_an_overall_score():
    files, problems = ls.build()
    assert problems == []
    langs, _stats = ls.load_all()
    assert {f"{lang}.md" for lang in langs} <= set(files)
    assert {"README.md", "matrix.svg"} <= set(files)
    for text in files.values():
        assert "overall score:" not in text.lower() or "no overall score" in text.lower()
    # the contrast the design exists for: a language with no reference tooling is not scored against one that has it
    assert "libclang" in files["c.md"]
    assert "not measured" in files["easytrieve.md"]


def test_build_is_deterministic():
    first, _ = ls.build()
    second, _ = ls.build()
    assert first == second


def _stat(**extra):
    return ls.Stat(extra=extra) if extra else ls.Stat()


def test_coverage_counts_measured_stats_and_ignores_decoy_only_keywords():
    stats = {name: {} for name in ls.STATS}
    stats["detection"]["a"] = ls.Stat()
    stats["functions"]["a"] = ls.Stat()
    stats["keywords"]["a"] = _stat(scored=0, decoy_only=9, defined=20, bins=[0, 0, 0, 0])  # decoy only: not counted
    stats["keywords"]["b"] = _stat(scored=3, decoy_only=0, defined=20, bins=[3, 0, 0, 0])
    assert ls.coverage("a", stats) == 2
    assert ls.coverage("b", stats) == 1
    assert ls.coverage("none", stats) == 0


def test_split_by_coverage_puts_well_measured_first_and_sorts_each_group_a_to_z():
    stats = {name: {} for name in ls.STATS}
    for lang in ("zig", "ada", "mid"):  # zig and ada reach the cutoff, mid does not
        for name in ls.STATS[: ls.COVERAGE_MIN] if lang != "mid" else ls.STATS[:1]:
            if name != "keywords":
                stats[name][lang] = ls.Stat()
    stats["keywords"]["zig"] = _stat(scored=1, decoy_only=0, defined=5, bins=[1, 0, 0, 0])
    stats["keywords"]["ada"] = _stat(scored=1, decoy_only=0, defined=5, bins=[1, 0, 0, 0])
    well, sparse = ls.split_by_coverage(["zig", "mid", "ada", "unmeasured"], stats)
    assert well == ["ada", "zig"]
    assert sparse == ["mid", "unmeasured"]


def test_build_writes_three_matrices_each_language_in_exactly_one():
    files, _problems = ls.build()
    langs, stats = ls.load_all()
    notes = ls.load_notes()
    well, legacy, sparse = ls.split_groups(langs, stats, notes)
    assert well and legacy and sparse
    assert set(well).isdisjoint(legacy) and set(well).isdisjoint(sparse) and set(legacy).isdisjoint(sparse)
    assert {"matrix.svg", "matrix_legacy.svg", "matrix_sparse.svg"} <= set(files)
    for group, name in ((well, "matrix.svg"), (legacy, "matrix_legacy.svg"), (sparse, "matrix_sparse.svg")):
        for lang in group:
            assert f">{lang}</text>" in files[name]
        for other in (g for g in (well, legacy, sparse) if g is not group):
            assert all(f">{lang}</text>" not in files[name] for lang in other)


def _ledger(tmp_path, boards):
    """boards: {corpus: {field: (got, tp, truth, tier)}}"""
    corpora = {}
    for name, fields in boards.items():
        corpora[name] = {
            "scoreboard": {
                f: {"engine": {"got": g, "tp": tp, "truth": t}, "forge": None, "truth": tier}
                for f, (g, tp, t, tier) in fields.items()
            },
            "mismatches": {},
        }
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps({"corpora": corpora}))
    return path


def test_ground_truth_sums_corpora_and_reports_the_weakest_tier(tmp_path):
    ledger = _ledger(
        tmp_path,
        {
            "a": {
                "program_id": (3, 3, 3, "cross_verified"),
                "units": (10, 10, 10, "cross_verified"),
                "intra-program edges": (8, 8, 10, "cross_verified"),
            },
            "b": {
                "program_id": (2, 2, 2, "cross_verified"),
                "units": (5, 5, 5, "cross_verified"),
                "intra-program edges": (4, 4, 5, "draft"),
            },
        },
    )
    out = ls.ground_truth_stats(ledger)
    fn = out["functions"]["cobol"]
    assert dict(fn.metrics) == {"precision": 100.0, "recall": 100.0}
    assert fn.n == 15 and fn.method == "answer-key"
    assert "2 corpora, 5 programs" in fn.reference and "weakest tier cross_verified" in fn.reference
    calls = out["calls"]["cobol"]
    assert dict(calls.metrics) == {"precision": 100.0, "recall": 80.0}  # 12 of 15 edges
    assert "weakest tier draft" in calls.reference
    assert "imports" not in out  # no copybook paths in this ledger: no stat, not a zero


def test_ground_truth_never_replaces_an_independent_measurement(monkeypatch):
    real = ls.Stat(metrics=[("recall", 90.0)], method="tree-sitter")
    fake = {"functions": {"cobol": ls.Stat(metrics=[("recall", 100.0)], method="answer-key")}}
    monkeypatch.setattr(ls, "ground_truth_stats", lambda: fake)
    monkeypatch.setitem(ls.LOADERS, "functions", lambda: {"cobol": real})
    _langs, stats = ls.load_all()
    assert stats["functions"]["cobol"] is real


def test_ground_truth_missing_ledger_is_no_stats(tmp_path):
    assert ls.ground_truth_stats(tmp_path / "absent.json") == {}


def test_split_groups_keeps_legacy_together_whatever_its_coverage():
    stats = {name: {} for name in ls.STATS}
    for name in ls.STATS[: ls.COVERAGE_MIN]:
        for lang in ("modern", "oldie"):
            stats[name][lang] = ls.Stat()
    stats["keywords"].pop("modern", None)
    stats["keywords"].pop("oldie", None)
    for lang in ("modern", "oldie"):
        stats["answer_key"][lang] = ls.Stat()
    notes = {"oldie": {"context": ls.LEGACY}}
    well, legacy, sparse = ls.split_groups(["oldie", "modern", "tiny"], stats, notes)
    assert (well, legacy, sparse) == (["modern"], ["oldie"], ["tiny"])


def test_answer_key_maps_fields_to_languages_and_leaves_out_the_by_design_fields(tmp_path):
    ledger = _ledger(
        tmp_path,
        {
            "k1": {
                "JCL job flow": (10, 10, 10, "cross_verified"),
                "JCL runner programs": (4, 4, 5, "draft"),
                "units": (20, 20, 20, "cross_verified"),
                "dead": (9, 3, 6, "cross_verified"),  # by design: the engine flags something else
                "PL/I call sites": (7, 7, 7, "sample_verified"),
            },
            "k2": {"JCL job flow": (6, 6, 6, "cross_verified"), "BMS screen fields": (3, 3, 3, "draft")},
        },
    )
    out = ls.answer_key_stats(ledger)
    assert set(out) == {"jcl", "cobol", "pli", "bms"}  # every other field is cobol's
    jcl = out["jcl"]
    assert jcl.n == 21 and jcl.method == "answer-key"
    assert dict(jcl.metrics) == {"precision": 100.0, "recall": 95.2}  # 20 matched of 20 reported, of 21 true
    assert jcl.extra["tiers"] == {"cross_verified": 16, "draft": 5}
    assert jcl.extra["weakest"] == "draft" and jcl.extra["corpora"] == 2
    cobol = out["cobol"]
    assert cobol.n == 20  # `dead` is listed on the sheet but not counted
    assert [r["field"] for r in cobol.extra["fields"]] == ["units", "dead"]
    assert cobol.extra["fields"][1]["by_design"] is True
    assert out["pli"].extra["weakest"] == "sample_verified"


def test_answer_key_cell_text_states_how_much_is_cross_verified(tmp_path):
    ledger = _ledger(
        tmp_path, {"k": {"JCL job flow": (10, 10, 10, "cross_verified"), "DD names": (10, 10, 10, "draft")}}
    )
    jcl = ls.answer_key_stats(ledger)["jcl"]
    text = ls.cell_text("answer_key", jcl)
    assert "50% of 20 facts cross-verified" in text and "weakest tier draft" in text


def test_answer_key_missing_ledger_is_no_stats(tmp_path):
    assert ls.answer_key_stats(tmp_path / "absent.json") == {}


def test_upper_bound_matches_the_cross_verify_formula():
    assert ls.upper_bound_95(0, 0) == 1.0
    assert ls.upper_bound_95(0, 100) == pytest.approx(1 - 0.05 ** (1 / 100))
    assert round(ls.upper_bound_95(2, 315), 3) == 0.019  # the figure dsf.json records for its PL/I calls sample
    assert ls.upper_bound_95(5, 5) <= 1.0


def _keys(tmp_path, census_by_key):
    d = tmp_path / "keys"
    d.mkdir()
    for name, census in census_by_key.items():
        (d / f"{name}.json").write_text(json.dumps({"sample_census": census}))
    return d


def test_sample_review_pools_each_languages_sections_and_skips_nested_or_unknown_ones(tmp_path):
    keys = _keys(
        tmp_path,
        {
            "a": {
                "pli_calls": {"asked": 100, "key_errors": 1},
                "pli_moves": {"asked": 50, "key_errors": 0},
                "dsns": {"asked": 20, "key_errors": 0},
                "layouts": {"sampled": {"ridfld": {"asked": 10, "key_errors": 0}}},  # nested: skipped
                "mystery": {"asked": 5, "key_errors": 0},  # no language owns it
            },
            "b": {
                "pli_layouts": {"sampled": {"asked": 30, "key_errors": 0}},
                "pli_calls": {"asked": 20, "key_errors": 1},
            },
        },
    )
    out = ls.sample_review(keys)
    assert set(out) == {"pli", "jcl"}
    assert out["pli"]["asked"] == 200 and out["pli"]["key_errors"] == 2
    assert out["pli"]["sections"]["pli_calls"] == {
        "asked": 120,
        "key_errors": 2,
        "upper_bound_95": out["pli"]["sections"]["pli_calls"]["upper_bound_95"],
    }
    assert out["jcl"]["upper_bound_95"] == round(ls.upper_bound_95(0, 20), 5)


def test_sample_review_missing_directory_is_empty(tmp_path):
    assert ls.sample_review(tmp_path / "absent") == {}


def test_answer_key_carries_the_sample_and_its_cell_text_says_what_it_does_not_prove(tmp_path):
    ledger = _ledger(tmp_path, {"k": {"PL/I call sites": (10, 10, 10, "sample_verified")}})
    keys = _keys(tmp_path, {"k": {"pli_calls": {"asked": 300, "key_errors": 2}}})
    pli = ls.answer_key_stats(ledger, keys)["pli"]
    assert pli.extra["sample"]["asked"] == 300
    text = ls.cell_text("answer_key", pli)
    assert "blind review of 300 sampled items found 2 key errors" in text and "at most" in text and "95%" in text


def test_the_sheet_explains_the_sample_and_that_counts_are_for_the_key_as_first_drafted():
    files, _ = ls.build()
    assert "### How much of the key was re-read" in files["pli.md"]
    assert "as first drafted" in files["pli.md"]
    assert "sample: key error" in files["matrix_legacy.svg"]


def test_keyword_bar_fills_the_gaps_with_decoy_tested_families_in_grey():
    """The keyword column spans every family the language has a rule for: parser bins in colour, decoy-tested ones in one grey, the rest empty."""
    stat = ls.Stat(
        n=100,
        unit="oracle functions",
        method="tree-sitter",
        reference="r",
        source="s",
        extra={"bins": [2, 1, 0, 0], "scored": 3, "decoy_only": 5, "decoy_spec": 2, "defined": 10},
    )
    assert ls.cell_text("keywords", stat) == "3 of 10 families: 2 >90, 1 90-75; 5 more decoy-tested only"
    stats = {name: {} for name in ls.STATS}
    stats["keywords"] = {"zz": stat}
    svg = ls.render_matrix_svg(["zz"], stats)
    assert f'fill="{ls.DECOY_GREY}"' in svg and "3 parser + 5 decoy of 10 families" in svg
    assert f'width="{ls.COL_W * 5 / 10:.1f}" height="9" fill="{ls.DECOY_GREY}"' in svg  # 5 of 10 families: half the bar
    none = ls.Stat(
        n=None,
        unit="",
        method="decoy-test",
        reference="",
        source="s",
        extra={"bins": [0] * 4, "scored": 0, "decoy_only": 0, "decoy_spec": 0, "defined": 4},
    )
    stats["keywords"] = {"zz": none}
    assert "not measured" in ls.render_matrix_svg(["zz"], stats)


def test_matrix_legend_texts_do_not_overlap():
    # #9617: the explanatory line ran under the "Answer key bar" legend at the same y.
    stats = {name: {} for name in ls.STATS}
    svg = ls.render_matrix_svg(["zz"], stats)
    spans: dict[str, list[tuple[float, float, str]]] = {}
    for x, y, text in re.findall(r'<text x="([\d.]+)" y="(\d+)" font-size="10.5"[^>]*>([^<]+)</text>', svg):
        spans.setdefault(y, []).append((float(x), float(x) + 5.8 * len(text), text))
    assert spans
    for items in spans.values():
        items.sort()
        for (_, end, a), (nxt, _, b) in zip(items, items[1:], strict=False):
            assert end <= nxt, f"legend text {a!r} runs into {b!r}"
        assert items[-1][1] <= ls.WIDTH
    assert ls.LEGEND_NOTE in svg


# ----------------------------------------------------------------------------- hover cards

SVG_NS = "{http://www.w3.org/2000/svg}"
MATRICES = ("matrix.svg", "matrix_legacy.svg", "matrix_sparse.svg")


@pytest.fixture(scope="module")
def built():
    files, problems = ls.build()
    assert problems == []
    return files


def _parse(text: str):
    root = ET.fromstring(text)
    vb = [float(v) for v in root.get("viewBox").split()]
    cells = [g for g in root.iter(f"{SVG_NS}g") if g.get("class") == "cell"]
    cards = {g.get("id"): g for g in root.iter(f"{SVG_NS}g") if g.get("class") == "card"}
    return root, vb, cells, cards


def _card_box(card):
    x, y = (float(v) for v in re.fullmatch(r"translate\(([-\d.]+) ([-\d.]+)\)", card.get("transform")).groups())
    rect = card.find(f"{SVG_NS}rect")
    return x, y, float(rect.get("width")), float(rect.get("height"))


def test_every_cell_has_a_title_a_focus_stop_and_a_card_that_stays_inside_the_viewbox(built):
    for name in MATRICES:
        root, vb, cells, cards = _parse(built[name])
        assert cells and len(cells) == len(cards) and len(cells) % 8 == 0  # language + seven stats per row
        for g in cells:
            cid = g.get("id")
            assert g.get("tabindex") == "0"
            assert (g.find(f"{SVG_NS}title").text or "").strip()
            assert g.find(f"{SVG_NS}rect[@class='hit']") is not None
            card = cards["k" + cid[1:]]
            x, y, w, h = _card_box(card)
            assert vb[0] <= x and x + w <= vb[0] + vb[2], (name, cid)
            assert vb[1] <= y and y + h <= vb[1] + vb[3], (name, cid)
            texts = [t for t in card.iter(f"{SVG_NS}text")]
            assert texts and all(float(t.get("y")) <= h for t in texts), (name, cid)


def test_the_hover_is_css_only_and_inline(built):
    for name in MATRICES:
        text = built[name]
        low = text.lower()
        assert "<script" not in low and "foreignobject" not in low
        assert "@import" not in low and "url(" not in low
        root0 = ET.fromstring(text)
        attrs = {k.split("}")[-1].lower() for el in root0.iter() for k in el.attrib}
        assert not {a for a in attrs if a == "href" or a.startswith("on")}, attrs  # no link, no event handler
        assert ":has(" not in text
        root, _vb, cells, cards = _parse(text)
        # cards are emitted after every cell, so no cell paints over a shown one
        kids = list(root)
        last_cell = max(i for i, k in enumerate(kids) if k.get("class") == "cell")
        first_card = min(i for i, k in enumerate(kids) if k.get("class") == "card")
        assert last_cell < first_card
        css = root.find(f"{SVG_NS}style").text
        assert ".card{display:none" in css
        for g in cells:
            n = g.get("id")[1:]
            assert f"#c{n}:hover~#k{n}" in css and f"#c{n}:focus~#k{n}" in css


def test_the_matrix_still_reads_with_the_cards_hidden(built):
    """GitHub shows the SVG as a plain image: the drawing and its numbers must not depend on hover."""
    _root, _vb, _cells, cards = _parse(built["matrix.svg"])
    text = re.sub(r'<g class="card".*?</g>', "", built["matrix.svg"], flags=re.S)
    assert "not measured" in text and "6 of 7 stats" in text and "1,715 functions" in text
    assert cards


def test_a_stat_with_no_data_says_not_measured_and_why():
    note = {"stat_notes": {"calls": "no call-link reference exists for this language"}}
    card = ls.stat_card("calls", "zz", None, note)
    rows = dict(card.rows)
    assert rows["Result"] == "not measured"
    assert rows["Why"] == "no call-link reference exists for this language"
    assert "Measures" in rows
    generic = dict(ls.stat_card("imports", "zz", None, {}).rows)
    assert generic["Result"] == "not measured" and "no row" in generic["Why"]
    assert all(dict(ls.stat_card(n, "zz", None, {}).rows)["Why"] for n in ls.STATS)
    assert "not measured" in ls.cell_title("rosetta", "zz", None, {})


def test_a_measured_card_carries_the_number_sample_method_reference_source_and_note():
    s = ls.Stat(
        metrics=[("recall", 97.5), ("precision", 90.0)],
        n=1200,
        unit="functions",
        method="tree-sitter",
        reference="tree-sitter functions",
        source="tests/x.json",
        extra={"detail": [("Functions", "9 of 10 found")]},
    )
    card = ls.stat_card("functions", "zz", s, {"stat_notes": {"functions": "hand written"}})
    rows = dict(card.rows)
    assert card.title == "Functions for zz"
    assert rows["Result"] == "97.5% recall / 90% precision" and rows["Sample"] == "1,200 functions"
    assert rows["Method"] == "tree-sitter" and rows["Against"] == "tree-sitter functions"
    assert rows["Source"] == "tests/x.json" and rows["Functions"] == "9 of 10 found" and rows["Note"] == "hand written"


def test_keyword_card_lists_the_five_weakest_families_with_their_planted_scores():
    weak = [
        {
            "family": f"fam{i}",
            "score": 50.0 + i,
            "side": "R" if i % 2 else "P",
            "n": 10 + i,
            "planted": 80.0 if i == 0 else None,
        }
        for i in range(5)
    ]
    s = ls.Stat(
        method="tree-sitter",
        extra={
            "bins": [1, 2, 3, 4],
            "scored": 10,
            "decoy_only": 3,
            "decoy_spec": 1,
            "defined": 20,
            "weakest": weak,
            "planted_families": 1,
        },
    )
    rows = ls.stat_card("keywords", "zz", s, {}).rows
    text = " | ".join(f"{a}:{b}" for a, b in rows)
    assert (
        ">90: 1, 90-75: 2, 75-50: 3, <50: 4" in text
        and "3 families checked only by decoy tests (1 at the SOP-002" in text
    )
    weakest = [b for a, b in rows if a == "Weakest 5" or (a == "" and b.startswith("fam"))]
    assert len(weakest) == 5 and "planted test 80%" in weakest[0] and "weaker side P" in weakest[0]
    assert "7 of 20 families" in text  # 20 defined, 10 parser-scored, 3 decoy-only: 7 untested


def test_planted_scores_tolerate_a_missing_section_and_several_shapes(tmp_path):
    assert ls.planted_scores(tmp_path / "absent.json") == {}
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"cells": {}}))
    assert ls.planted_scores(path) == {}
    path.write_text(
        json.dumps(
            {
                "planted": {
                    "c": {
                        "io": 0.5,
                        "branch": {"passed": 3, "total": 4},
                        "doc": {"recall": 1.0, "precision": 0.8},
                        "x": "?",
                    }
                }
            }
        )
    )
    assert ls.planted_scores(path) == {"c": {"io": 50.0, "branch": 75.0, "doc": 80.0}}


def test_rosetta_card_names_failed_cells_capped_at_five():
    e = {"comparable": 20, "open": 7, "variation": 1, "open_cells": [f"m{i} (extraction)" for i in range(7)]}
    rows = ls.stat_card("rosetta", "zz", ls.Stat(method="keyword-rosetta", extra=e), {}).rows
    failed = [b for a, b in rows if a == "Failed" or b.startswith("m") or b == "+2 more"]
    assert failed == [f"m{i} (extraction)" for i in range(5)] + ["+2 more"]
    e["open_cells"] = None  # a snapshot written before names were recorded
    rows = dict(ls.stat_card("rosetta", "zz", ls.Stat(method="keyword-rosetta", extra=e), {}).rows)
    assert "not recorded" in rows["Failed"]


def test_ledger_rows_cap_at_five_and_say_which_side_is_off(monkeypatch):
    entries = tuple(
        {
            "language": "zz",
            "symbol_type": "call",
            "metric": f"shape{i}",
            "last_seen_count": 10 - i,
            "status": "unvalidated",
            "agreeing_tools": ["gitgalaxy"] if i == 0 else ["tree_sitter"],
        }
        for i in range(8)
    ) + ({"language": "other", "symbol_type": "call", "metric": "x", "last_seen_count": 99, "status": "validated"},)
    monkeypatch.setattr(ls, "_ledger_entries", lambda: entries)
    rows = ls.ledger_rows("zz", "call")
    assert len(rows) == 6 and rows[0] == ("Disagreements", "engine only: shape0 x10 (unvalidated)")
    assert rows[1][1].startswith("reference only: shape1") and rows[-1] == ("", "+3 more shapes")
    assert ls.ledger_rows("zz", "import") == []


def test_cards_flip_and_clamp_to_stay_inside_the_viewbox():
    w, h = ls.WIDTH, 700
    x, y = ls.place_card((1116, 640, 170, 52), 200, w, h)  # bottom right: flips up and left
    assert x + ls.CARD_W <= w - 4 and y + 200 <= h - 4 and y == 640 - 200
    x, y = ls.place_card((4, 54, 122, 38), 300, w, h)  # top left: below the cell, at the cell's x
    assert (x, y) == (4, 92)
    x, y = ls.place_card((500, 100, 150, 38), 690, w, h)  # taller than the room below or above: clamped
    assert 4 <= y and y + 690 <= h - 4


def test_a_short_matrix_grows_until_its_tallest_card_fits(built):
    _root, vb, _cells, cards = _parse(built["matrix_legacy.svg"])
    tallest = max(_card_box(c)[3] for c in cards.values())
    assert vb[3] >= tallest + 8


def test_the_language_card_carries_the_context_and_the_what_was_possible_block():
    langs, stats = ls.load_all()
    notes = ls.load_notes()
    rows = dict(ls.language_card("c", stats, notes["c"]).rows)
    assert rows["Context"] == "modern-tooled" and "libclang" in rows["Reference"] and "Best method" in rows
    assert "no 'what was possible' note" in dict(ls.language_card("zig", stats, {}).rows)["Possible"]


def test_real_cards_name_the_sample_and_the_source(built):
    text = built["matrix.svg"]
    assert "tests/call_graph_resolution_c_baseline.json" in text and "7,249 confident links judged" in text
    assert "Weakest 5" in text and "Disagreements" in text


def _llm_baseline(tmp_path, lang="agc_assembly"):
    b = {
        "corpus": "Apollo 11",
        "readers": {
            "claude": {"model": "Claude", "keys": 3, "files": 4},
            "gemini": {"model": "Gemini", "keys": 1, "files": 2},
        },
        "functions": {
            "claude": {"truth": 90, "matched": 90, "reported": 100},
            "gemini": {"truth": 10, "matched": 8, "reported": 10},
        },
        "calls": {"claude": {"truth": 300, "matched": 299}, "gemini": {"truth": 100, "matched": 100}},
        "detail": {"calls": {"Jumps (not scored)": "5 of 5 matched"}},
    }
    (tmp_path / f"llm_read_baseline_{lang}.json").write_text(json.dumps(b), encoding="utf-8")
    return tmp_path


def test_llm_read_pools_every_reader_and_keeps_one_card_row_per_model(tmp_path):
    out = ls.llm_read_stats(_llm_baseline(tmp_path))
    fn = out["functions"]["agc_assembly"]
    assert fn.method == "llm-read"
    assert fn.n == 100
    assert dict(fn.metrics) == {"precision": 89.1, "recall": 98.0}  # 98 of 110 reported, 98 of 100 listed
    calls = out["calls"]["agc_assembly"]
    assert dict(calls.metrics) == {"recall": 99.8}  # key sites only: no precision without a reported count
    rows = dict(calls.extra["detail"])
    assert rows["Claude"].startswith("299 of 300 call sites matched")
    assert rows["Gemini"].endswith("(1 keys, 2 files)")
    assert rows["Jumps (not scored)"] == "5 of 5 matched"
    assert calls.source == "tests/llm_read_baseline_agc_assembly.json"


def test_llm_read_never_replaces_an_independent_measurement(monkeypatch):
    real = ls.Stat(metrics=[("recall", 90.0)], method="tree-sitter")
    fake = {"functions": {"agc_assembly": ls.Stat(metrics=[("recall", 100.0)], method="llm-read")}}
    monkeypatch.setattr(ls, "llm_read_stats", lambda: fake)
    monkeypatch.setitem(ls.LOADERS, "functions", lambda: {"agc_assembly": real})
    _langs, stats = ls.load_all()
    assert stats["functions"]["agc_assembly"] is real


def test_llm_read_without_a_baseline_is_no_stats(tmp_path):
    assert ls.llm_read_stats(tmp_path) == {}


def test_llm_read_stats_need_a_note(tmp_path):
    stats = ls.llm_read_stats(_llm_baseline(tmp_path))
    assert any("needs a note" in p for p in ls.validate(stats, {}))
    notes = {"agc_assembly": {"stat_notes": {"functions": "x", "calls": "y"}}}
    assert ls.validate(stats, notes) == []


def test_the_committed_agc_baseline_reaches_the_sheet():
    _langs, stats = ls.load_all()
    for stat in ("functions", "calls"):
        assert stats[stat]["agc_assembly"].method == "llm-read"


def test_llm_read_keys_fill_the_answer_key_column_at_the_llm_tier(tmp_path):
    base = _llm_baseline(tmp_path)
    b = json.loads((base / "llm_read_baseline_agc_assembly.json").read_text(encoding="utf-8"))
    b["transfers"] = {"claude": {"truth": 40, "matched": 38}}
    b["files_read"] = {"all": 5, "both_models": 1}
    (base / "llm_read_baseline_agc_assembly.json").write_text(json.dumps(b), encoding="utf-8")
    ak = ls.llm_read_answer_key_stats(base)["agc_assembly"]
    assert ak.method == "llm-read"
    assert ak.n == 540  # 100 routines + 400 call sites + 40 jump sites
    assert dict(ak.metrics) == {
        "recall": 99.1
    }  # 98 + 399 + 38 = 535 of 540; no precision: calls record no reported count
    assert ak.extra["tiers"] == {"llm_verified": 540}
    assert ak.extra["weakest"] == "llm_verified"
    assert [r["field"] for r in ak.extra["fields"]] == ["routines", "call sites", "jump sites"]
    text = ls.cell_text("answer_key", ak)
    assert "0% of 540 facts cross-verified, weakest tier llm_verified" in text
    rows = dict(ls._answer_key_rows(ak))
    assert rows["Overlap"].startswith("1 of 5 files read by both models; not counted cross-verified")
    assert "call sites: 399 of 400 matched" in [v for k, v in ls._answer_key_rows(ak) if v.startswith("call")][0]


def test_llm_read_answer_key_never_replaces_a_hand_built_key(monkeypatch):
    hand = ls.Stat(metrics=[("recall", 90.0)], method="answer-key")
    fake = ls.Stat(metrics=[("recall", 100.0)], method="llm-read")
    monkeypatch.setattr(ls, "llm_read_answer_key_stats", lambda: {"agc_assembly": fake})
    monkeypatch.setitem(ls.LOADERS, "answer_key", lambda: {"agc_assembly": hand})
    _langs, stats = ls.load_all()
    assert stats["answer_key"]["agc_assembly"] is hand


def test_the_committed_agc_baseline_reaches_the_answer_key_column():
    _langs, stats = ls.load_all()
    ak = stats["answer_key"]["agc_assembly"]
    assert ak.method == "llm-read"
    assert ak.extra["weakest"] == "llm_verified"
    assert ak.source == "tests/llm_read_baseline_agc_assembly.json"
