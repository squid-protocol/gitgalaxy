# ruff: noqa: S101
"""The shared CSS-only hover cards: layout, placement inside the picture, the sibling-selector wiring, and nothing a raw-SVG policy would block."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import svg_hover_cards as hc


def _layer(n=3, width=900, height=120):
    layer = hc.HoverLayer()
    cells = [
        layer.cell(
            f"{i}_0",
            f"cell {i}",
            (float(10 + 300 * i), 20.0, 60.0, 30.0),
            [f'<rect x="{10 + 300 * i}" y="20" width="60" height="30" fill="#333"/>'],
            hc.Card(f"cell {i}", [("Result", "99% " * 40), ("Source", "tests/x.json")]),
        )
        for i in range(n)
    ]
    grown, css, cards = layer.finish(width, height)
    return cells, grown, css, cards


def test_a_card_wraps_long_values_and_keeps_every_label():
    card = hc.Card("python / branch", [("Result", "word " * 60), ("Source", "tests/x.json")])
    items, h = hc.card_layout(card)
    kinds = [k for _x, _y, k, _t in items]
    assert kinds.count("label") == 2 and kinds[0] == "title" and kinds.count("value") > 2
    assert h > 100 and all(
        len(t) <= hc.CARD_CHARS for _x, _y, k, t in items if k == "value"
    )  # wrapped, never one long line


def test_placement_flips_and_clamps_so_a_card_is_always_inside_the_picture():
    w, h = 1000.0, 400.0
    x, y = hc.place_card((960, 380, 30, 14), 200, w, h)  # bottom right: shifts left and flips up
    assert x + hc.CARD_W <= w - 4 and y + 200 <= h - 4 and y == 380 - 200
    x, y = hc.place_card((4, 54, 100, 30), 300, w, h)  # top left: below the cell, at the cell's x
    assert (x, y) == (4, 84)
    x, y = hc.place_card((500, 100, 40, 30), 690, w, h)  # taller than the picture: clamped to the top
    assert y == 4.0


def test_each_cell_has_a_title_a_hit_rect_a_focus_stop_and_a_card_after_every_cell():
    cells, height, css, cards = _layer()
    assert len(cells) == len(cards) == 3
    for i, cell in enumerate(cells):
        assert f'id="c{i}_0"' in cell and 'tabindex="0"' in cell and "<title>cell" in cell and 'class="hit"' in cell
        assert (
            f"#c{i}_0:hover~#k{i}_0" in css and f"#c{i}_0:focus~#k{i}_0" in css
        )  # the sibling rule that shows the card
        assert f'id="kk{i}_0"'.replace("kk", "k") in cards[i]
    for card in cards:  # every card is inside the picture
        tx, ty = map(int, re.search(r"translate\((\d+) (\d+)\)", card).groups())
        ch = int(re.search(r'<rect width="\d+" height="(\d+)"', card).group(1))
        assert tx >= 0 and tx + hc.CARD_W <= 900 and ty >= 0 and ty + ch <= height


def test_a_short_chart_grows_until_its_tallest_card_fits():
    _cells, height, _css, cards = _layer(height=60)
    tallest = max(int(re.search(r'<rect width="\d+" height="(\d+)"', c).group(1)) for c in cards)
    assert height >= tallest + 8 > 60


def test_nothing_a_raw_svg_policy_blocks_and_output_is_deterministic():
    a = _layer()
    assert a == _layer()
    blob = "".join(a[0]) + a[2] + "".join(a[3])
    for bad in ("<script", "foreignObject", "onmouseover", "onclick", "href=", ":has("):
        assert bad not in blob
    assert (
        ".card{display:none;pointer-events:none}" in a[2]
    )  # hidden until a sibling rule shows it, and it never steals the hover


def test_text_is_escaped_in_titles_and_cards():
    layer = hc.HoverLayer()
    cell = layer.cell("0_0", "a <b> & c", (0.0, 0.0, 10.0, 10.0), [], hc.Card("t <x>", [("L", "v & <w>")]))
    _h, _css, cards = layer.finish(500, 100)
    assert "a &lt;b&gt; &amp; c" in cell and "<b>" not in cell
    assert "t &lt;x&gt;" in cards[0] and "v &amp; &lt;w&gt;" in cards[0]
