---
name: chart-style
description: Make or restyle a GitGalaxy figure (README, docs or site chart, matrix, legend, status picture) in the project's one visual style -- color means the score, bars run worst to best from left to right, compact legends, dark background. Use before writing or changing any script that draws a chart or SVG, or when asked to make figures consistent. NOT for the README's wording (readme-maintenance) or the numbers behind a chart.
---

# Chart style

Every validation figure uses one scale, so a reader learns it once. The code is `tests/tools/chart_scale.py`: import it, and
never write a score color into a chart script.

## Rules

1. **Color is the score, and nothing else.**

   | Meaning | Name | Color |
   |---|---|---|
   | Not tested | `UNTESTED` | `#2b2f3a` |
   | Checked or counted, but no score | `NO_SCORE` | `#6b6f7b` |
   | Under 50% | `RED` | `#c93636` |
   | 50-79% | `AMBER` | `#cd9000` |
   | 80-97% | `GREEN` | `#199e70` |
   | 98-100% | `BLUE` | `#3568c0` |

   `fill(pct)` gives the color and `ink(pct)` the text color that reads on it. The background is `SURFACE` (`#0f1117`).
   Pass or fail uses the two ends: blue and red.
2. **Every horizontal bar runs worst to best, left to right.** The order is the table's, top to bottom. The legend uses the
   same order.
3. **Say what a mark is with a label, a symbol or its position, never a color.** A tool is a short label in a gutter (`GG`,
   `TS`, `CT`), and the higher-scoring one is white and bold. Precision or recall is a word. A test is a symbol (`TEST_SYMBOL` in
   `family_validity_chart.py`).
4. **Gray is not a bad score.** A plain count, or a result no other tool could confirm, is `NO_SCORE`. Red means measured and low.
   A score from too few samples keeps its color, faded, and the legend says what "too few" is.
5. **Only a real ladder gets level colors.** Use `LADDER` (the CICS to Java colors) when each level needs the one before it:
   the CICS to Java levels, or vocabulary depth V0 to V6. SOP-001 to SOP-007 are different tests, not levels: they get symbols.
   If one figure needs both scales, say on it which part uses which.
6. **Print the number.** Each cell or bar shows its value or its fraction, so nothing depends on color alone. Where a
   result has a precision and a recall, print both, precision first, and color by the lower one.
7. **The legend earns its space.** Where it can, the legend is the summary bar: `counted_bar` writes each count and
   label under its own segment (owner, 2026-12-31). `columns` lays out symbols with one line each, and `notes` sets fine print in
   even columns. Use the full width; do not stack a long list beside an empty area.
8. **Nothing is cut off or overlaps.** SVG text does not wrap: use `notes` or `textwrap`, and work out the margins from the
   line count. Text over a bar gets a dark outline (`paint-order: stroke`).
9. **Plain, neutral wording**: what was measured, against what, and how many.

## Steps

1. Pick the form by what the reader compares. The CICS to Java figure is the owner's model for a good one. If a sentence
   or a small table says it, skip the chart.
2. Draw it from the committed data with a script in `tests/tools/`. Never edit an SVG by hand.
3. Render it and look at the whole picture at README width (about 900 px) and at full size:

   ```bash
   google-chrome --headless=new --no-sandbox --hide-scrollbars --window-size=W,H --screenshot=out.png file://$PWD/chart.svg
   ```

   `W,H` is the width and height in the SVG's first line; a smaller window crops the picture. Check for cut-off text, overlaps, symbols too small to read, and an old color left in a legend or footnote.
4. Add the counts up: the parts of a bar must equal the total it prints.
5. Search the README and `docs/` for words that name the chart's old colors, and update them.
6. A new color, or a new neighbor in the order, needs a color-blindness and contrast check on `#0f1117`: at least 3:1
   against the background, and neighbors at least 8 apart (OKLab x100). Claude Code's built-in dataviz skill has a validator script for it.
7. When the look of a published figure changes, offer the owner before-and-after pictures.

## Where the pictures come from

The README shows most charts from the `generated` branch. Workflows redraw them after merge, so list a new chart's script
and `tests/tools/chart_scale.py` in its workflow's `paths:`, and in
that workflow's list in `tests/tools/accuracy_audit_plan.py` if it has one. The Rosetta chart is drawn by `tools/bias_report.py` in the
keyword-rosetta repo, which holds its own copy of the colors: change both together.
The docs site repeats them in `site/docs/explorer.css`; `tests/core_engine/test_build_docs.py` compares the two.
