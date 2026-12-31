"""The keyword-depth matrix as one picture (#12170): every family against every language, coloured by the level the cell has reached.

    python tests/tools/generated_docs.py render    # writes docs/keyword_depth/matrix.svg (git-ignored)

It is a pure function of the ledger data (`keyword_depth_ledger.all_cells()`): no clock, no network, so two renders match.
It is a generated page (tests/tools/generated_docs.py): never committed, because every ledger PR would conflict on it;
generated-docs.yml publishes it to the `generated` branch after a merge, and the README's "Keyword validation" section embeds it from there.

Colour follows the house charts (dark surface; the blues of the parser score bins; the green of the planted-construct tests):

    V0  grey          the language has a rule for the family, nothing more
    V1  deep blue     group taxonomy fixed
    V2  mid blue      vocabulary inventoried from an authority
    V3  bright blue   blind first set committed and scored
    V4  pale blue     hidden set committed, first look recorded
    V5  green         independent review of added and dropped lines on real code
    V6  bright green  locked

A thin x or check mark on a cell below V3 is a predicted rating (SOP-007): likely bad or likely good, estimated to rank work, with no test
run. It sits under the ladder and never changes a cell's level.

An N/A cell (slashed) is a language with no rule for the family: the engine's language standard defines none, which is how the keyword-validation matrix reads it too. A cell below V3 has only a plain tooltip; V3 and up have a hover card with the case counts. A small mark in a cell's top-right corner says a lower rung was skipped (the `~` of matrix.md). The column on the right is the
family's latest hidden-set first look: how much of the hidden vocabulary the rules found before any fix, with the earlier
score when one was recorded. It is per family, because that is how a round is scored; the hover card of a cell repeats it.
"""

from __future__ import annotations

import sys
from html import escape
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.tools import keyword_depth_ledger as kdl
from tests.tools import predicted_marks
from tests.tools.svg_hover_cards import Card, HoverLayer

LEVEL_FILL = ("#3b3f4a", "#1f3b5c", "#2f6aa8", "#4f9be8", "#a9d1ff", "#5fb86a", "#b6f0bb")
LEVEL_NAME = (
    "rule only",
    "taxonomy fixed",
    "inventoried",
    "blind first set",
    "hidden set, first look",
    "reviewed on real code",
    "locked",
)
NA = "#12141a"
NA_MARK = "#3b3f4a"
SKIPPED = "#e6b422"
TRACK = "#30363d"
BAR = "#4f9be8"
NEUTRAL = "#8b949e"

CARD_FROM = 3  # cells below V3 have no case counts to show, so only a plain tooltip
CELL, GAP = 11, 1
PITCH = CELL + GAP
ROW = 14
LEFT, LABEL_W, WAVE_GAP = 16, 168, 12
PCT_W = 190
HEAD = 244  # title, legend and the rotated language names

STYLE = """<style>
  .surface { fill: #0f1117; }
  .title { font-size: 16px; font-weight: 600; fill: #f0efec; }
  .subtitle { font-size: 12px; fill: #c3c2b7; }
  .h { font-size: 11px; font-weight: 700; fill: #f0efec; }
  .legend { font-size: 10.5px; fill: #f0efec; }
  .lang { font-size: 9px; fill: #c3c2b7; }
  .fam { font-size: 10.5px; fill: #c3c2b7; }
  .pct { font-size: 10.5px; font-weight: 700; fill: #f0efec; }
  .was { font-size: 9.5px; fill: #8b949e; }
  .note { font-size: 10px; fill: #8b949e; }
</style>"""


def level_fill(level: int) -> str:
    return LEVEL_FILL[level]


def column_order(data: dict[str, Any]) -> list[tuple[int, list[str]]]:
    """[(wave, languages)]: wave 1 and 2 in their committed order, wave 3 alphabetical; only languages that have a rule somewhere."""
    used = {lang for langs in data["cells"].values() for lang in langs}
    waves = data["waves"]
    first = [lang for lang in waves["1"] if lang in used]
    second = [lang for lang in waves["2"] if lang in used]
    rest = sorted(used - set(first) - set(second))
    return [(wave, langs) for wave, langs in ((1, first), (2, second), (3, rest)) if langs]


def hidden_look(data: dict[str, Any], family: str) -> tuple[int, int, int | None, int | None] | None:
    """(found, total, old_found, old_total) over the hidden rounds of the family's latest day, or None."""
    look = kdl.family_look(data["ledgers"][family])
    return (*look, look[1]) if look else None


def pct(found: int, total: int) -> int:
    return round(100 * found / total) if total else 0


def _card(data: dict[str, Any], family: str, lang: str) -> tuple[str, Card]:
    reached, unbroken = kdl.level_of(data, family, lang)
    fact = data["facts"].get((family, lang))
    level = f"V{reached}, {LEVEL_NAME[reached]}"
    if unbroken < reached:
        level += f" (rungs below V{unbroken + 1} skipped)"
    rows = [("Level", level)]
    if fact:
        rows.append(
            (
                "Cases",
                (
                    f"{fact['first']} first, {fact['holdout']} hidden; {fact['plants']} plants, "
                    f"{fact['lookalikes']} lookalikes; {fact['xfail']} known gap(s)"
                ),
            )
        )
    own = kdl.cell_look(data["ledgers"][family], lang)
    if own and own["counts"]:
        n = own["counts"]
        rows.append(
            (
                "This cell",
                f"{n[0]}/{n[1]} hidden forms found, {n[2]}/{n[3]} lookalikes counted ({own['round']['date']})",
            )
        )
    look = hidden_look(data, family)
    if look:
        found, total, old_found, old_total = look
        text = f"{found}/{total} = {pct(found, total)}%"
        if old_found is not None and old_total:
            text += f" (before the round: {old_found}/{old_total} = {pct(old_found, old_total)}%)"
        rows.append(("Hidden look", "whole family: " + text + ""))
    rows.append(("Issue", f"#{data['ledgers'][family]['child_issue']}"))
    return f"{family} / {lang}: V{reached}", Card(f"{family} / {lang}", rows)


def _predicted_legend(predictions: dict[str, Any], drawn: dict[str, int]) -> list[str]:
    """The SOP-007 key and its caveats, under the ladder's own legend."""
    out = [f'<text class="legend" x="{LEFT}" y="117">Below the ladder, predicted only (SOP-007):</text>']
    lx = LEFT + 236.0
    for rating, count in drawn.items():
        out.append(f'<rect x="{lx:g}" y="106" width="14" height="14" fill="{level_fill(0)}"/>')
        out.append(predicted_marks.mark(lx, 106, 14, rating))
        out.append(f'<text class="legend" x="{lx + 19:g}" y="117">{rating}: {count:,}</text>')
        lx += 120
    for k, line in enumerate(predicted_marks.caveats(predictions)):
        out.append(f'<text class="note" x="{LEFT}" y="{132 + 13 * k}">{escape(line)}</text>')
    return out


def render(data: dict[str, Any]) -> str:
    cols = column_order(data)
    xs: dict[str, int] = {}
    x = LEFT + LABEL_W
    bands: list[tuple[int, int, int]] = []  # wave, x0, x1
    for wave, langs in cols:
        x0 = x
        for lang in langs:
            xs[lang] = x
            x += PITCH
        bands.append((wave, x0, x - GAP))
        x += WAVE_GAP
    grid_end = x - WAVE_GAP
    pct_x = grid_end + 20
    width = pct_x + PCT_W + LEFT
    rows = len(data["order"])
    height = HEAD + rows * ROW + 46
    total = kdl.tally(data)
    ratings = kdl.shown_ratings(data["predictions"])
    drawn = {"likely bad": 0, "likely good": 0}
    legend_at = 0  # where the SOP-007 legend goes once the marks are counted

    p: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            'font-family="system-ui, -apple-system, Segoe UI, sans-serif">'
        ),
        STYLE,
        (
            f'<defs><pattern id="na" width="{CELL}" height="{CELL}" patternUnits="userSpaceOnUse">'
            f'<rect width="{CELL}" height="{CELL}" fill="{NA}"/>'
            f'<path d="M0 {CELL}L{CELL} 0" stroke="{NA_MARK}" stroke-width="1"/></pattern></defs>'
        ),
        f'<rect class="surface" x="0" y="0" width="{width}" height="{height}"/>',
        f'<text class="title" x="{LEFT}" y="26">Keyword vocabulary depth: how far each rule has been taken</text>',
        (
            f'<text class="subtitle" x="{LEFT}" y="45">{sum(total):,} cells (one family in one language that has a rule for it) in '
            f"{len(data['order'])} families. A cell shows the highest rung with evidence, not a claim of correctness.</text>"
        ),
    ]
    lx = LEFT
    for level in kdl.LEVELS:
        p.append(f'<rect x="{lx}" y="62" width="14" height="14" fill="{level_fill(level)}"/>')
        label = f"V{level} {LEVEL_NAME[level]}: {total[level]:,}"
        p.append(f'<text class="legend" x="{lx + 19}" y="73">{escape(label)}</text>')
        lx += 19 + 6.3 * len(label) + 18
    na_count = sum(len(xs) - len(data["cells"][family]) for family in data["order"])
    p.append(
        f'<rect x="{LEFT}" y="84" width="14" height="14" fill="url(#na)"/>'
        f'<text class="legend" x="{LEFT + 19}" y="95">N/A: the language has no rule for the family: {na_count:,}</text>'
        f'<rect x="{LEFT + 330}" y="84" width="14" height="14" fill="{level_fill(3)}"/>'
        f'<rect x="{LEFT + 340}" y="84" width="4" height="4" fill="{SKIPPED}"/>'
        f'<text class="legend" x="{LEFT + 349}" y="95">gold corner: a lower rung was skipped</text>'
    )
    legend_at = len(p)
    for wave, x0, x1 in bands:
        name = {1: "wave 1: core", 2: "wave 2: CICS estate", 3: "wave 3: the rest"}[wave]
        p.append(f'<text class="h" x="{x0}" y="{HEAD - 86}">{name}</text>')
        p.append(f'<rect x="{x0}" y="{HEAD - 80}" width="{x1 - x0}" height="1.5" fill="{TRACK}"/>')
    for lang, lx in xs.items():
        cx = lx + CELL / 2 + 3
        p.append(f'<text class="lang" transform="translate({cx:g} {HEAD - 4}) rotate(-90)">{escape(lang)}</text>')
    p.append(f'<text class="h" x="{pct_x}" y="{HEAD - 26}">Hidden-set first look</text>')
    p.append(f'<text class="was" x="{pct_x}" y="{HEAD - 13}">hidden vocabulary found before any fix</text>')

    layer = HoverLayer()
    cells_out: list[str] = []
    for ri, family in enumerate(data["order"]):
        y = HEAD + ri * ROW
        langs = set(data["cells"][family])
        p.append(f'<text class="fam" x="{LEFT}" y="{y + 10}">{escape(family)}</text>')
        for ci, lang in enumerate(xs):
            cx = xs[lang]
            if lang not in langs:
                p.append(f'<rect x="{cx}" y="{y}" width="{CELL}" height="{CELL}" fill="url(#na)"/>')
                continue
            reached, unbroken = kdl.level_of(data, family, lang)
            art = [f'<rect x="{cx}" y="{y}" width="{CELL}" height="{CELL}" fill="{level_fill(reached)}"/>']
            if unbroken < reached:
                art.append(f'<rect x="{cx + CELL - 4}" y="{y}" width="4" height="4" fill="{SKIPPED}"/>')
            title, card = _card(data, family, lang)
            rating = ratings.get(lang, {}).get(family) if reached < CARD_FROM else None
            if rating:
                title += f"; {predicted_marks.tip(*rating)}"
                drawn[rating[0]] += 1
            if reached < CARD_FROM:  # nothing to say beyond the level: a plain tooltip keeps the file small
                p.append(f"{art[0][:-2]}><title>{escape(title)}</title></rect>")
                if len(art) > 1:
                    p.append(art[1])
                if rating:
                    p.append(predicted_marks.mark(cx, y, CELL, rating[0]))
                continue
            cells_out.append(
                layer.cell(f"{ri}_{ci}", title, (float(cx), float(y), float(CELL), float(CELL)), art, card)
            )
        look = hidden_look(data, family)
        if look:
            found, tot, old_found, old_tot = look
            share = pct(found, tot)
            p.append(f'<rect x="{pct_x}" y="{y + 2}" width="60" height="7" fill="{TRACK}"/>')
            p.append(f'<rect x="{pct_x}" y="{y + 2}" width="{60 * found / tot:.1f}" height="7" fill="{BAR}"/>')
            p.append(f'<text class="pct" x="{pct_x + 66}" y="{y + 10}">{share}%</text>')
            if old_found is not None and old_tot:
                p.append(f'<text class="was" x="{pct_x + 98}" y="{y + 10}">was {pct(old_found, old_tot)}%</text>')
        else:
            p.append(f'<text class="was" x="{pct_x}" y="{y + 10}">-</text>')
    p[legend_at:legend_at] = _predicted_legend(data["predictions"], drawn)
    ny = HEAD + rows * ROW + 20
    p.append(
        f'<text class="note" x="{LEFT}" y="{ny}">Source: tests/extraction/keyword_depth/ledger. Ladder and plan: docs/keyword_depth/plan.md. '
        "Rendered by `python tests/tools/keyword_depth.py ledger render`.</text>"
    )
    p.append(
        f'<text class="note" x="{LEFT}" y="{ny + 13}">On a computer, open the image on its own and hover over a cell for its level and case counts.</text>'
    )
    new_height, css, card_layer = layer.finish(width, height)
    if new_height != height:
        p = [
            part.replace(f'viewBox="0 0 {width} {height}" width="{width}" height="{height}"',
                         f'viewBox="0 0 {width} {new_height}" width="{width}" height="{new_height}"')
            .replace(f'width="{width}" height="{height}"/>', f'width="{width}" height="{new_height}"/>')
            for part in p
        ]  # fmt: skip
    p.insert(2, f"<style>{css}</style>")
    p.extend(cells_out)
    p.extend(card_layer)
    p.append("</svg>")
    return "\n".join(p) + "\n"
