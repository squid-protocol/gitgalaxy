#!/usr/bin/env python3
"""
svg_hover_cards.py -- CSS-only hover cards shared by the generated SVG charts (the keyword matrix and the language-sheets matrix).

WHY
    A chart cell can carry far more than its colour and number. A card is a small panel with a title and label / value rows that
    appears when the viewer hovers (or keyboard-focuses) the cell. It must work in a raw SVG served by GitHub, whose policy allows
    inline style and no script, so everything here is plain SVG plus one stylesheet. Shown inside an <img> tag or on a GitHub blob page
    nothing hovers, so the cell drawings themselves must still carry the chart; the card is extra.

HOW
    Every cell is `<g class="cell" id="cN" tabindex="0">`: a plain <title> (the fallback for a viewer that cannot hover), a transparent
    hit rect, and the cell's own drawing. Its card is a separate `<g class="card" id="kN">` emitted after ALL the cells (SVG has no
    z-index, so a later cell would paint over an earlier card). A CSS general-sibling rule per cell (`#cN:hover ~ #kN`) shows it. No
    script, no `:has()`, nothing external.

USAGE
    layer = HoverLayer()
    svg_cells.append(layer.cell("3_1", title, (x, y, w, h), art_svg_pieces, Card("python / branch", [("Parser", "99%")])))
    ...
    height, css, card_layer = layer.finish(width, min_height)   # css goes in <style>; card_layer is appended last in the <svg>
"""

from __future__ import annotations

import textwrap
from dataclasses import dataclass, field
from html import escape

CARD_W = 400
CARD_PAD = 10
CARD_LABEL_W = 88
CARD_CHARS = 52  # value column width in characters at font-size 10.5; conservative for a wide fallback font
CARD_TITLE_CHARS = 42
CARD_LINE = 13.5
CARD_GAP = 3.5
CARD_FILL = "#161b22"
CARD_EDGE = "#4f9be8"
CARD_LABEL = "#8b949e"

CARD_CSS = (
    ".cell{outline:none}.cell .hit{fill:#fff;fill-opacity:0}"
    ".cell:hover .hit,.cell:focus .hit{fill-opacity:.07}.cell:focus .hit{stroke:#4f9be8;stroke-width:1.5}"
    ".card{display:none;pointer-events:none}"
    f".card rect{{fill:{CARD_FILL};stroke:{CARD_EDGE}}}"
    ".card text{font-size:10.5px;fill:#c9d1d9}"
    f".card .t{{font-size:13px;font-weight:700;fill:#f0efec}}.card .l{{font-size:10px;font-weight:600;fill:{CARD_LABEL}}}"
)

Hit = tuple[float, float, float, float]  # x, y, width, height


@dataclass
class Card:
    title: str
    rows: list[tuple[str, str]] = field(default_factory=list)  # (label, text); an empty label continues the row above


def wrap(text: str, chars: int) -> list[str]:
    return textwrap.wrap(text, width=chars, break_long_words=True, break_on_hyphens=False) or [""]


def card_layout(card: Card) -> tuple[list[tuple[float, float, str, str]], float]:
    """([(x, y, kind, text)] relative to the card's top-left, height). kind is title / label / value."""
    items: list[tuple[float, float, str, str]] = []
    y = float(CARD_PAD)
    for line in wrap(card.title, CARD_TITLE_CHARS):
        items.append((CARD_PAD, y + 12, "title", line))
        y += 16
    y += 3
    for label, text in card.rows:
        lines = wrap(text, CARD_CHARS)
        if label:
            items.append((CARD_PAD, y + 10, "label", label))
        for i, line in enumerate(lines):
            items.append((CARD_PAD + CARD_LABEL_W, y + 10 + i * CARD_LINE, "value", line))
        y += len(lines) * CARD_LINE + CARD_GAP
    return items, y + CARD_PAD - CARD_GAP


def card_svg(cid: str, card: Card, x: float, y: float, h: float) -> str:
    """One card as a group moved to (x, y); the look is in the inline stylesheet (CARD_CSS), which keeps it small."""
    items, _ = card_layout(card)
    out = [
        f'<g class="card" id="{cid}" transform="translate({x:.0f} {y:.0f})"><rect width="{CARD_W}" height="{h:.0f}" rx="7"/>'
    ]
    out.extend(
        f'<text class="{kind[0]}" x="{dx:g}" y="{dy:g}">{escape(text, quote=False)}</text>'
        for dx, dy, kind, text in items
    )
    out.append("</g>")
    return "".join(out)


def place_card(hit: Hit, h: float, width: float, height: float) -> tuple[float, float]:
    """Top-left of a card for the hit rect (x, y, w, h): below the cell, flipped above near the bottom, shifted left to
    the cell's right edge near the right, and clamped so it is always inside the viewBox."""
    hx, hy, hw, hh = hit
    x = hx if hx + CARD_W <= width - 4 else hx + hw - CARD_W
    y = hy + hh if hy + hh + h <= height - 4 else hy - h
    return max(4.0, min(x, width - 4 - CARD_W)), max(4.0, min(y, height - 4 - h))


class HoverLayer:
    """Collects the cells of one chart and their cards; `finish` returns what the chart has to emit last."""

    def __init__(self) -> None:
        self._cards: list[tuple[str, Card, Hit]] = []

    def cell(self, key: str, title: str, hit: Hit, art: list[str], card: Card) -> str:
        """The cell group: a plain <title>, the transparent hit rect, then the cell's own drawing."""
        self._cards.append((key, card, hit))
        return (
            f'<g class="cell" id="c{key}" tabindex="0"><title>{escape(title)}</title>'
            f'<rect class="hit" x="{hit[0]:.0f}" y="{hit[1]:.0f}" width="{hit[2]:.0f}" height="{hit[3]:.0f}"/>'
            + "".join(art)
            + "</g>"
        )

    def finish(self, width: float, min_height: float) -> tuple[int, str, list[str]]:
        """(height, css, card layer): the height grows until the tallest card fits; the card layer goes last in the <svg>."""
        sizes = [card_layout(card)[1] for _k, card, _hit in self._cards]
        height = int(max(min_height, max(sizes, default=0) + 8) + 0.999)
        css = CARD_CSS + "".join(f"#c{k}:hover~#k{k},#c{k}:focus~#k{k}{{display:block}}" for k, _c, _h in self._cards)
        layer = []
        for (k, card, hit), h in zip(self._cards, sizes, strict=True):
            cx, cy = place_card(hit, h, width, height)
            layer.append(card_svg(f"k{k}", card, cx, cy, h))
        return height, css, layer
