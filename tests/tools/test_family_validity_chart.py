# ruff: noqa: S101
"""#8863: the keyword-family validity charts are a pure function of the baseline and the engine's registry; every case here builds a small one."""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import chart_scale
import family_validity_chart as fvc

FAMILIES = [
    fvc.Family("branch", "structure", "stated"),
    fvc.Family("io", "safety", "stated"),
    fvc.Family("telemetry", "resources", "draft"),
]
LANGUAGES = ["c", "go", "zig"]
# go defines all three, c defines branch and io, zig defines only branch
DEFINED = {"c": {"branch", "io"}, "go": {"branch", "io", "telemetry"}, "zig": {"branch"}}


def _cell(recall, precision, status="ok", n_oracle=50, n_family=50, pinned=True, corpus="crucible v1"):
    return {
        "recall": recall,
        "precision": precision,
        "status": status,
        "n_oracle": n_oracle,
        "n_family": n_family,
        "functions": 100,
        "corpus": corpus,
        "pinned": pinned,
    }


CELLS = {
    "go": {
        "branch": _cell(0.99, 0.98),
        "io": _cell(0.33, 0.62, "both", pinned=False, corpus="prometheus"),
        "telemetry": _cell(None, None, "no-instances", n_oracle=0, n_family=0),
    },
    "c": {"branch": _cell(1.0, 0.03, "over-counts", n_oracle=4)},
}
DECOYS = {
    "c": {"io": {"comment": "pass", "string_counts": True, "keyword": "fopen", "corpus": "keyword-rosetta"}},
    "zig": {"branch": {"comment": "leak", "string_counts": None, "keyword": "if", "corpus": "keyword-rosetta"}},
    "go": {"telemetry": {"comment": "pass", "string_counts": False, "keyword": "log", "corpus": "keyword-rosetta"}},
}


def test_score_is_the_weaker_side_and_nothing_scores_when_the_oracle_sees_nothing():
    assert fvc.cell_score(_cell(1.0, 0.03)) == 0.03  # finds everything, fires on strings: not a good family
    assert fvc.cell_score(_cell(0.4, 0.9)) == 0.4
    assert fvc.cell_score(_cell(0.0, None, "dead")) == 0.0  # never fires where the oracle sees the construct
    assert fvc.cell_score(_cell(None, 0.0, "over-counts")) == 0.0  # fires where the oracle sees nothing
    assert fvc.cell_score(_cell(None, None, "no-instances")) is None


def test_which_side_is_weaker():
    assert fvc.cell_side(_cell(0.4, 0.9)) == "R"
    assert fvc.cell_side(_cell(0.9, 0.4)) == "P"
    assert fvc.cell_side(_cell(0.0, None)) == "R"  # never fires: it misses
    assert fvc.cell_side(_cell(None, 0.0)) == "P"  # fires on nothing: it over-counts


def test_the_shared_scale_is_fixed_and_runs_worst_to_best():
    assert chart_scale.EDGES == (50.0, 80.0, 98.0)  # fixed in advance, not tuned to the data
    assert [chart_scale.level(x) for x in (0, 49, 50, 79, 80, 97, 98, 100)] == [0, 0, 1, 1, 2, 2, 3, 3]
    assert [label for _color, label in chart_scale.SCALE] == ["under 50%", "50-79%", "80-97%", "98-100%"]
    colors = [chart_scale.UNTESTED, chart_scale.NO_SCORE, *(color for color, _label in chart_scale.SCALE)]
    assert len(set(colors)) == 6 and len(set(chart_scale.LADDER)) == 7


def test_the_counted_bar_draws_its_segments_in_the_order_given():
    drawn, _bottom = chart_scale.counted_bar(0, 0, 100, ((1, "#111111", "a"), (0, "#222222", "b"), (3, "#333333", "c")))
    bars = [d for d in drawn if 'height="16.0"' in d]
    assert ["#111111" in bars[0], "#333333" in bars[1]] == [True, True] and len(bars) == 2  # a zero draws no segment
    assert sum('text-anchor="middle"' in d for d in drawn) == 6  # but keeps its count and its label


def test_a_bar_label_sits_under_its_own_segment_and_crowded_ones_share_the_shift():
    assert chart_scale._spread([50, 200], [20, 20], 0, 300) == [40, 190]  # room enough: centered on the mark
    lefts = chart_scale._spread([100, 110], [40, 40], 0, 300)
    assert lefts == [65, 105]  # 40 apart, and the pair is still centered on 105
    edge = chart_scale._spread([1, 2, 299], [40, 40, 40], 0, 300)
    assert edge[0] == 0 and edge[1] >= 40 and edge[2] == 260  # nothing leaves the bar


def test_cell_states():
    assert fvc.cell_state("go", "branch", DEFINED, CELLS, DECOYS)[0] == "scored"
    assert fvc.cell_state("go", "telemetry", DEFINED, CELLS)[0] == "empty"  # scored, nothing to see
    assert fvc.cell_state("go", "telemetry", DEFINED, CELLS, DECOYS)[0] == "decoy"  # a parser with no score gives way
    assert fvc.cell_state("c", "io", DEFINED, CELLS, DECOYS)[0] == "decoy"  # no parser result, a decoy result
    assert fvc.cell_state("c", "io", DEFINED, CELLS)[0] == "untested"  # without the decoy section it is untested
    assert fvc.cell_state("zig", "io", DEFINED, CELLS, DECOYS)[0] == "na"  # the language has no rule for it


def test_summary_counts_every_cell_once_and_separates_the_evidence():
    s = fvc.summary(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS)
    assert (s["scored"], s["empty"], s["decoy"], s["untested"], s["na"]) == (3, 0, 3, 0, 3)
    assert s["scored"] + s["empty"] + s["decoy"] + s["untested"] + s["na"] == len(FAMILIES) * len(LANGUAGES)
    assert s["defined"] == 6
    assert s["decoy_only"] == 3  # c/io and zig/branch, plus go/telemetry (parser saw nothing, the decoy test ran)
    assert s["scored"] + s["decoy_only"] + s["untested_any"] == s["defined"]
    assert (s["scored_languages"], s["scored_families"]) == (2, 2)
    plain = fvc.summary(FAMILIES, LANGUAGES, DEFINED, CELLS)
    assert plain["decoy_only"] == 0 and plain["untested_any"] == plain["defined"] - plain["scored"]


def test_decoy_totals():
    t = fvc.decoy_totals(DECOYS)
    assert t == {"comment_total": 3, "comment_ignored": 2, "string_total": 2, "string_counted": 1}


def test_summary_figure_says_how_much_and_how_well_in_numbers():
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS)
    assert svg == fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS)  # deterministic
    assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>")
    assert "Keyword families: how much is checked, and how well" in svg
    assert "6 rules, one keyword family in one language each" in svg
    assert "Top: precision" in svg and "Bottom: recall" in svg
    assert "SOP-" not in svg and not any(s in svg for s in fvc.TEST_SYMBOL.values())  # the matrix names the tests
    assert "In a comment: ignored" not in svg and "In a string literal: counted" not in svg
    assert "The full matrix lists every result and names each test." in _words(svg)
    assert "hover" not in svg.lower()  # a README figure cannot depend on tooltips
    assert "<title>" not in svg


def _pr(svg):
    """Every (fill, (precision, weight), (recall, weight)) cell of the README figure."""
    cell = r'<rect [^>]*fill="(#\w+)"[^>]*>(?:<title>[^<]*</title>)?</rect>\n<text [^>]*font-weight="(\d+)"[^>]*>([^<]+)</text>\n<text [^>]*font-weight="(\d+)"[^>]*>([^<]+)</text>'
    return [(f, (p, pw), (r, rw)) for f, pw, p, rw, r in re.findall(cell, svg)]


def test_summary_table_prints_precision_over_recall_on_the_color_of_the_lower_one():
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS)
    got = _pr(svg)
    assert (chart_scale.BLUE, ("98", "700"), ("99", "400")) in got  # go/branch: precision is the lower one
    assert (chart_scale.RED, ("62", "400"), ("33", "700")) in got  # go/io: 62 alone would be amber
    assert (chart_scale.RED, ("3", "700"), ("100", "400")) in got  # c/branch, from only 4 functions
    assert svg.count('fill-opacity="0.45"') == 1  # and so it is faded


def test_summary_rows_are_best_first():
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS)
    # median(branch) = median(0.98, 0.03) = 0.505; median(io) = 0.33: what holds up is at the top, the problems at the bottom
    assert svg.index(">branch<") < svg.index(">io<")
    assert "Rows best first" in _words(svg)


def test_draft_contracts_are_marked_in_words_not_italics():
    cells = {"go": {"telemetry": _cell(0.5, 0.5, "ok")}}
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, cells, {})
    assert "telemetry (draft)" in svg


def _words(svg):
    """The picture's text with its line breaks taken out, so a wrapped note still reads as one sentence."""
    return " ".join(re.findall(r">([^<]+)</text>", svg))


def test_matrix_has_no_dots_no_rainbow_and_names_every_state():
    svg = fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS)
    assert svg == fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS)
    assert "Keyword families: every language against every family" in svg
    for label in (
        "not tested yet",
        "decoy test only, no score",
        "Decoy (SOP-001, 002)",
        "the parser never saw the construct",
        "Black: no rule",
        "Planted (SOP-004)",
    ):
        assert label in _words(svg)
    assert 'class="dg"' not in svg and "green dot" not in svg
    assert "recall 33.0%, precision 62.0%" in svg and "prometheus (not pinned, exploratory)" in svg
    assert "untiered with" in svg and "in a comment ignored (pass)" in svg and "the keyword counts" in svg
    assert "in a comment LEAKS" in svg  # the detail is in the hover, not in the colour
    assert all(color in svg for color, _label in chart_scale.SCALE)


def test_columns_put_scored_languages_first():
    assert fvc._order(LANGUAGES, FAMILIES, DEFINED, CELLS) == ["go", "c", "zig"]


def test_no_baseline_means_every_defined_cell_is_untested(tmp_path):
    assert fvc.load_baseline(tmp_path / "missing.json") == {}
    assert fvc.load_decoys(tmp_path / "missing.json") == {}
    s = fvc.summary(FAMILIES, LANGUAGES, DEFINED, {})
    assert s["scored"] == 0 and s["untested"] == 6 and s["na"] == 3


def test_load_decoys_reads_the_baseline_section(tmp_path):
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"cells": {}, "decoys": DECOYS}), encoding="utf-8")
    assert fvc.load_decoys(path) == DECOYS


def test_markdown_lists_only_scored_languages_and_the_decoy_result():
    md = fvc.render_markdown(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS)
    assert "3 measured against a parser" in md and "3 more by a decoy test only" in md
    assert "| go | 2 | io (0.33 / 0.62) |" in md
    assert "| c | 1 | branch (1.0 / 0.03) |" in md
    assert "zig" not in md
    assert "a keyword in a comment is ignored in 2 of 3 cells" in md and "counted in 1 of 2" in md


def test_history_appends_only_a_changed_snapshot(tmp_path):
    path = tmp_path / "h.csv"
    rows = fvc.history_rows(FAMILIES, LANGUAGES, DEFINED, CELLS, "abc", "2026-11-21T00:00:00Z")
    assert fvc.append_history(path, rows) is True
    again = fvc.history_rows(FAMILIES, LANGUAGES, DEFINED, CELLS, "def", "2026-11-22T00:00:00Z")
    assert fvc.append_history(path, again) is False  # same numbers on another day: no new rows
    more = {**CELLS, "zig": {"branch": _cell(1.0, 1.0)}}
    assert (
        fvc.append_history(path, fvc.history_rows(FAMILIES, LANGUAGES, DEFINED, more, "ghi", "2026-11-23T00:00:00Z"))
        is True
    )


def test_engine_grid_matches_the_contracts_and_registry():
    families, languages, defined = fvc.engine_grid()
    assert len(families) >= 71 and len(languages) >= 70
    assert set(defined) == set(languages)
    assert "bitwise_ops" in {f.key for f in families}
    assert all(lang not in languages for lang in fvc.NOT_CODE)


def test_committed_baseline_names_real_families_and_languages():
    families, languages, _ = fvc.engine_grid()
    keys, langs = {f.key for f in families}, set(languages)
    cells = fvc.load_baseline()
    assert cells, "tests/family_validity_baseline.json is empty"
    for lang, rows in cells.items():
        assert lang in langs, lang
        for rule, cell in rows.items():
            assert rule in keys, (lang, rule)
            assert cell["status"] in {"ok", "misses", "over-counts", "both", "dead", "no-instances"}
            assert isinstance(cell["pinned"], bool) and cell["corpus"]
    for lang, rows in fvc.load_decoys().items():
        assert lang in langs, lang
        for rule, dec in rows.items():
            assert rule in keys, (lang, rule)
            assert dec["comment"] in {"pass", "leak"} and dec["keyword"]


def test_the_charts_are_published_pages_not_committed_files():
    """They are rendered by generated_docs.py from the committed baseline, so a PR commits no SVG and cannot collide on one."""
    import generated_docs

    pages = {rel: fn for rel, fn in generated_docs.PAGES.items() if "family_validity" in rel}
    assert set(pages) == {"docs/self_scan/family_validity_chart.svg", "docs/self_scan/family_validity_matrix.svg"}
    for rel, fn in pages.items():
        svg = fn()
        assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>"), rel


def test_every_decoy_tier_is_the_one_grey_and_only_the_hover_tells_them_apart():
    """A decoy test gives no score, so first-pass (SOP-001) and spec-grade (SOP-002) cells are both the one gray, even when a gate leaked."""
    clean = {"comment": "pass", "string_counts": False, "keyword": "k", "corpus": "r", "protocol": "SOP-001-v1"}
    strings = {**clean, "string_counts": True, "protocol": "SOP-002-v1"}
    leak = {**clean, "comment": "leak", "ident_boundary": "leak"}
    assert (
        len({fvc.MATRIX_COLOR[k] for k in ("untested", "decoy", "empty", "na")}) == 4
    )  # still apart from the other states
    decoys = {"c": {"io": clean}, "go": {"io": strings}, "zig": {"branch": leak}}
    svg = fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, {}, decoys)
    assert svg.count(f'fill="{chart_scale.NO_SCORE}"/>') >= 3  # the decoy cells carry the grey
    assert "first-pass with" in svg and "spec-grade with" in svg
    assert "in a comment LEAKS" in svg and "gates:" in svg and "word boundary leak" in svg


def test_a_decoy_protocol_that_is_not_registered_is_untiered():
    assert fvc.decoy_tier({"protocol": "SOP-002-v1"}) == "spec-grade"
    assert fvc.decoy_tier({"protocol": "nope"}) == fvc.decoy_tier({}) == "untiered"


def _gates(**over):
    return {
        "comment": "pass",
        "block_comment": "pass",
        "inline_comment": "pass",
        "ident_boundary": "pass",
        "string_comment_boundary": "pass",
        **over,
    }


def test_the_readme_figure_draws_only_spec_grade_decoy_cells_and_gives_them_no_number():
    first = {
        "comment": "pass",
        "string_counts": True,
        "keyword": "k",
        "corpus": "r",
        "protocol": "SOP-001-v1",
        **_gates(),
    }
    spec = {**first, "protocol": "SOP-002-v1", **_gates(ident_boundary="leak")}
    decoys = {"c": {"io": first}, "zig": {"branch": spec}}
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, decoys)
    assert fvc.decoy_gate_pct(spec) == 80 and fvc.decoy_gate_pct(first) == 100
    assert ">80</text>" not in svg  # a share of gates passed is not a precision or a recall
    assert svg.count("<title>") == 1 and "decoy test (spec-grade)" in svg  # the first-pass cells are not drawn at all
    assert "decoy test (first-pass)" not in svg
    assert "decoy test only, no score" in " ".join(re.findall(r">([^<]+)</text>", svg))


def test_a_decoy_only_language_gets_a_column_only_with_a_spec_grade_cell():
    first = {
        "comment": "pass",
        "string_counts": True,
        "keyword": "k",
        "corpus": "r",
        "protocol": "SOP-001-v1",
        **_gates(),
    }
    spec = {**first, "protocol": "SOP-002-v1"}
    only_first = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, {"zig": {"branch": first}})
    with_spec = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, {"zig": {"branch": spec}})
    assert ">zig</text>" not in only_first
    assert ">zig</text>" in with_spec


PLANTED = {
    "c": {
        "io": {
            "protocol": "SOP-004-v1",
            "recall": 1.0,
            "precision": 0.8,
            "score": 0.8,
            "side": "P",
            "n_plants": 6,
            "n_fakeouts": 7,
            "n_mixed": 3,
            "hits": 6,
            "extra": 1,
        }
    },
    "go": {  # a parser cell: the parser wins, the planted row is not drawn over it
        "branch": {
            "protocol": "SOP-004-v1",
            "recall": 1.0,
            "precision": 1.0,
            "score": 1.0,
            "side": "R",
            "n_plants": 5,
            "n_fakeouts": 5,
            "n_mixed": 3,
            "hits": 5,
            "extra": 0,
        }
    },
}


def test_a_planted_cell_ranks_between_the_parser_and_the_decoy():
    assert (
        fvc.cell_state("c", "io", DEFINED, CELLS, DECOYS, PLANTED)[0] == "planted"
    )  # SOP-004 beats the SOP-002 decoy on the same cell
    assert fvc.cell_state("c", "io", DEFINED, CELLS, DECOYS)[0] == "decoy"
    assert fvc.cell_state("go", "branch", DEFINED, CELLS, DECOYS, PLANTED)[0] == "scored"  # a parser result wins


def test_summary_counts_planted_cells_once_and_apart_from_the_decoys():
    s = fvc.summary(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, PLANTED)
    assert (
        s["planted"] == 1 and s["planted_only"] == 1 and s["decoy"] == 2
    )  # c/io is planted, zig/branch and go/telemetry are decoy
    assert s["decoy_only"] == 2  # zig/branch and go/telemetry
    assert s["scored"] + s["decoy_only"] + s["planted_only"] + s["untested_any"] == s["defined"]
    assert s["scored"] + s["empty"] + s["decoy"] + s["untested"] + s["na"] + s["planted"] == len(FAMILIES) * len(
        LANGUAGES
    )


def test_the_readme_figure_colors_planted_cells_by_the_lower_side():
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, PLANTED)
    assert (chart_scale.GREEN, ("80", "700"), ("100", "400")) in _pr(svg)
    assert (
        "c / io: planted-construct test (SOP-004): recall 1.00, precision 0.80, score 80% (weaker side P); 6 planted constructs and 7 fake-outs"
        in svg
    )
    assert (
        fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS) != svg
    )  # without the section nothing is green


def test_planted_only_rows_sit_below_parser_rows_and_above_decoy_only_rows():
    first = {
        "comment": "pass",
        "string_counts": True,
        "keyword": "k",
        "corpus": "r",
        "protocol": "SOP-002-v1",
        **_gates(),
    }
    decoys = {"zig": {"telemetry": first}}  # a decoy-only row (zig has no parser result), beside the planted row c/io
    defined = {**DEFINED, "zig": {"branch", "telemetry"}}
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, defined, CELLS, decoys, PLANTED)
    order = [svg.index(f">{name}") for name in ("branch", "io", "telemetry")]
    assert order == sorted(order)  # parser row, then the planted row, then the decoy-only row


def test_load_planted_reads_the_baseline_section(tmp_path):
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"cells": {}, "planted": PLANTED}), encoding="utf-8")
    assert fvc.load_planted(path) == PLANTED
    assert fvc.load_planted(tmp_path / "missing.json") == {}


def test_the_matrix_draws_planted_cells_and_names_the_tier():
    svg = fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, PLANTED)
    assert f">{fvc.TEST_SYMBOL['planted']}</text>" in svg and "Planted (SOP-004): 1" in svg


def test_a_parser_cell_shows_only_the_parser_number():
    planted = {"go": {"branch": {**PLANTED["c"]["io"], "score": 0.77, "side": "R"}}}
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, planted)
    assert (
        ">98</text>" in svg and ">77" not in svg
    )  # owner ruling 2026-12-29: one result per cell; the matrix card keeps the rest
    assert (
        fvc.cell_state("go", "branch", DEFINED, CELLS, DECOYS, planted)[0] == "scored"
    )  # the parser still owns the cell
    matrix = fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, planted)
    assert "recall 98.0%" not in matrix and "recall 99.0%, precision 98.0%" in matrix
    assert (
        "PLANTED TEST" in matrix
        and "77% (weaker side R)" in matrix
        and "points: parser score minus planted score" in matrix
    )


def test_hover_cards_are_css_only_and_inside_the_picture():
    svg = fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, PLANTED)
    assert svg == fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, PLANTED)  # deterministic
    for bad in ("<script", "foreignObject", "onmouseover", 'href="http'):
        assert bad not in svg  # GitHub's raw-SVG policy blocks scripts; a card must work from CSS alone
    assert (
        'tabindex="0"' in svg and "<style>" in svg and svg.count("<title>") >= 4
    )  # a plain-text title is the fallback
    ids = re.findall(r'<g class="cell" id="c(\d+_\d+)"', svg)
    assert ids and all(
        f"#c{i}:hover~#k{i}" in svg and f"#c{i}:focus~#k{i}" in svg for i in ids
    )  # one sibling rule per cell
    width = int(svg.split('width="')[1].split('"')[0])
    height = int(svg.split('height="')[1].split('"')[0])
    for m in re.finditer(
        r'<g class="card" id="k\d+_\d+" transform="translate\((\d+) (\d+)\)"><rect width="(\d+)" height="(\d+)"', svg
    ):
        x0, y0, w, h = map(int, m.groups())
        assert x0 >= 0 and x0 + w <= width and y0 >= 0 and y0 + h <= height  # inside the picture, even at the edges


def test_every_card_is_drawn_after_every_cell_so_none_is_covered():
    svg = fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, PLANTED)
    last_cell = max(m.start() for m in re.finditer(r'<g class="cell" ', svg))
    first_card = min(m.start() for m in re.finditer(r'<g class="card" ', svg))
    assert first_card > last_cell  # SVG has no z-index: a card emitted before a later cell would be painted over


def test_a_card_says_what_the_family_counts_and_every_measurement_on_the_cell():
    svg = fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, PLANTED)
    assert "PARSER SCORE" in svg and "functions the parser saw" in svg
    assert "PLANTED TEST" in svg and "Failing classes" in svg and "DECOY TEST" in svg
    assert fvc.cell_state("zig", "io", DEFINED, CELLS, DECOYS, PLANTED)[0] == "na"  # an N/A cell has no card


def test_the_readme_figure_does_not_carry_hover_css():
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, PLANTED)
    assert "hover" not in svg.lower() and 'class="card"' not in svg


def test_model_judged_cells_rank_under_a_parser_and_stay_grey_until_quotable():
    lang, fam = LANGUAGES[-1], FAMILIES[-1].key
    thin = {"n": 12, "real": 3, "corrected_precision": 0.29, "range95": [0.09, 0.53], "audit": "run"}
    full = thin | {"n": 30, "real": 27, "corrected_precision": 0.86, "audit": "language"}
    assert not fvc.model_quotable(thin) and fvc.model_quotable(full)
    assert not fvc.model_quotable(full | {"audit": "run"})  # 30 lines without that language's audit is still grey
    assert (fvc.model_pct(thin), fvc.model_pct(full)) == (25, 86)  # raw share when thin, audit-corrected when quotable
    model = {lang: {fam: thin}}
    assert fvc.cell_state(lang, fam, DEFINED, {}, {}, {}, model)[0] == "model"
    assert fvc.cell_state(lang, fam, DEFINED, {}, {}, {lang: {fam: {}}}, model)[0] == "model"
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, model=model)
    assert ("25", "700") in [p for _f, p, r in _pr(svg) if r[0] == "\N{EN DASH}"] and "indicative only" in svg
    assert (
        fvc.summary(FAMILIES, LANGUAGES, DEFINED, {}, model=model)["model_only"] == 0
    )  # thin: shown, not counted as tested
    dec = {lang: {fam: {}}}
    assert fvc.cell_state(lang, fam, DEFINED, {}, dec, {}, model)[0] == "model"
    s = fvc.summary(FAMILIES, [lang], {lang: {fam}}, {}, dec, model=model)
    assert (s["decoy_only"], s["model_only"], s["tested"]) == (
        1,
        0,
        1,
    )  # thin: shown, but counted as the decoy test it also has
    assert fvc.cell_state(lang, fam, DEFINED, {}, dec, {}, {lang: {fam: full}})[0] == "model"
    assert "model-judged" in fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, model=model)


def test_a_predicted_rating_marks_only_cells_with_no_better_result():
    predicted = {
        "zig": {"branch": ("likely bad", 0.9)},  # a decoy test only: marked
        "c": {"io": ("likely good", 0.1)},  # a decoy test only: marked
        "go": {"branch": ("likely bad", 0.9)},  # a parser score: the measurement wins
    }
    draw = fvc.render_matrix_svg  # the README figure shows measurements only
    plain = draw(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS)
    svg = draw(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, predicted=predicted)
    assert svg == draw(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, predicted=predicted)
    assert "go / branch: predicted" not in svg
    assert "Predicted (SOP-007)" in svg and "no test was run" in _words(svg)
    assert svg.count('class="pm"') - plain.count('class="pm"') == 2  # the legend draws two either way
    # a prediction is not a test: the counts do not move
    counts = "Parser: "
    assert [t for t in re.findall(r">([^<]*)<", svg) if counts in t] == [
        t for t in re.findall(r">([^<]*)<", plain) if counts in t
    ]


def test_a_predicted_rating_gives_way_to_a_planted_test():
    predicted = {"zig": {"branch": ("likely bad", 0.9)}}
    svg = fvc.render_matrix_svg(
        FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, {"zig": PLANTED["go"]}, predicted=predicted
    )
    assert svg.count('class="pm"') == 2  # only the legend


def _blind(found, total, false=0, counts=True):
    row = {"found": found, "total": total, "date": "2026-12-29", "writer": "w"}
    return {**row, "counts": [found, total, false, 4] if counts else None}


def test_a_cell_shows_the_first_result_it_has():
    # owner ruling 2026-12-29: parser, SOP-005, SOP-004, SOP-003, SOP-002, then nothing
    tiers = [{"c": {"io": {}}} for _ in range(4)]  # model, planted, blind, decoys
    names = ["model", "planted", "blind", "decoy"]
    for k, name in enumerate(names):
        model, planted, blind, decoys = [row if i >= k else {} for i, row in enumerate(tiers)]
        assert fvc.cell_state("c", "io", DEFINED, {}, decoys, planted, model, blind)[0] == name
    model, planted, blind, decoys = tiers
    parser = {"c": {"io": _cell(0.9, 0.9)}}
    assert fvc.cell_state("c", "io", DEFINED, parser, decoys, planted, model, blind)[0] == "scored"
    never_seen = {"c": {"io": _cell(None, None, "no-instances", n_oracle=0, n_family=0)}}
    assert (
        fvc.cell_state("c", "io", DEFINED, never_seen, {}, {}, {}, blind)[0] == "blind"
    )  # a parser with no score gives way


def test_a_blind_score_is_the_weaker_side():
    assert fvc.blind_score(_blind(6, 8)) == 0.75
    assert fvc.blind_score(_blind(6, 6, false=2)) == 0.75
    assert fvc.blind_score(_blind(0, 6)) == 0.0
    assert fvc.blind_score(_blind(9, 10, counts=False)) == 0.9


def test_blind_cells_are_drawn_and_counted():
    blind = {"c": {"io": _blind(3, 4)}}
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, blind=blind)
    assert (chart_scale.AMBER, ("100", "400"), ("75", "700")) in _pr(svg)
    assert "3 of 4 forms found, 0 of 4 lookalikes counted" in svg
    total = {"c": {"io": _blind(3, 4, counts=False)}}  # only the family's total was kept, so there is no precision
    svg = fvc.render_summary_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, blind=total)
    assert (chart_scale.AMBER, ("\N{EN DASH}", "400"), ("75", "700")) in _pr(svg)
    assert "BLIND SET" in fvc.render_matrix_svg(FAMILIES, LANGUAGES, DEFINED, CELLS, DECOYS, blind=blind)


def test_the_published_charts_carry_every_sop():
    """The page builder must pass the planted, model-judged and predicted rows: SOP-004 and SOP-005 were once left out of the published charts."""
    import generated_docs

    baseline = json.loads(fvc.BASELINE.read_text(encoding="utf-8"))
    summary = generated_docs.PAGES["docs/self_scan/family_validity_chart.svg"]()
    matrix = generated_docs.PAGES["docs/self_scan/family_validity_matrix.svg"]()
    if baseline.get("planted"):
        assert "planted-construct test (SOP-004): recall" in summary
    assert "blind set (SOP-003):" in summary and "BLIND SET" in matrix
    if baseline.get("planted"):
        assert "PLANTED TEST" in matrix
    if baseline.get("model_judged"):
        assert "model-judged audit (SOP-005)" in summary
        assert "MODEL AUDIT" in matrix
    if fvc.load_predicted():
        assert 'class="pm"' not in summary and matrix.count('class="pm"') > 2
