"""The soft x and check mark of a predicted rating (SOP-007), shared by the keyword-family charts and the keyword-depth matrix.

A mark is a guess about a cell that nobody has measured, made to rank work. So it is drawn thin, on top of the cell's own colour, and
never as a fill: a fill on these charts means a test was run. Protocol: docs/agents/predicted-rating-protocol.md.
"""

from __future__ import annotations

from typing import Any

# (on a dark cell, on the decoy grey): the shape carries the meaning, the tint only helps
INK = {"likely bad": ("#e8a09a", "#5a1f1b"), "likely good": ("#a8d8b0", "#123d1c")}


def mark(x: float, y: float, size: float, rating: str, on_grey: bool = False) -> str:
    """One mark in the square of side `size` at (x, y). It takes no pointer events, so the cell's tooltip still works."""
    a, b, mid = size * 0.24, size * 0.76, size * 0.54
    if rating == "likely bad":
        path = f"M{x + a:.1f} {y + a:.1f}L{x + b:.1f} {y + b:.1f}M{x + b:.1f} {y + a:.1f}L{x + a:.1f} {y + b:.1f}"
    else:
        path = f"M{x + a:.1f} {y + mid:.1f}L{x + size * 0.43:.1f} {y + b:.1f}L{x + b:.1f} {y + a:.1f}"
    ink = INK[rating][on_grey]
    return f'<path class="pm" d="{path}" fill="none" stroke="{ink}" stroke-width="1.2" pointer-events="none"/>'


def tip(rating: str, chance: float) -> str:
    return f"predicted {rating} ({chance:.0%} chance the rule is bad), SOP-007: a guess to rank work, no test was run"


def caveats(predictions: dict[str, Any]) -> tuple[str, str]:
    """The two lines a chart prints beside its marks."""
    bad, good = predictions["backtest_bands"]["likely bad"], predictions["backtest_bands"]["likely good"]
    return (
        (
            f"SOP-007 estimate of {predictions['date']}, made to rank which rules to check first. It reads the family's record in other languages, "
            "the size of the rule and its hit density, not the cell itself."
        ),
        (
            f"In a back-test {round(100 * bad['bad'] / bad['cells'])}% of the cells marked x were bad, against {predictions['backtest_all_bad_pct']}% of all cells and "
            f"{round(100 * good['bad'] / good['cells'])}% of those marked with a check. Not counted as tested. A mark goes away when its cell is scored."
        ),
    )
