"""The one color scale of the README's validation charts: color says how good a result is, and nothing else.

Worst to best runs gray (not tested), red, amber, green, blue, and every stacked bar is drawn in that order from left to right.
Which tool, which test or which side (precision, recall) a mark belongs to is said with a label, a symbol or its position.
Tuned from the CICS to Java figure's level colors; validated as an ordered set on the dark surface (adjacent CVD dE 8.5,
normal vision 19.9, all over 3:1), and every cell or bar still prints its number.
"""

from __future__ import annotations

import textwrap
from collections.abc import Sequence
from html import escape

SURFACE = "#0f1117"
UNTESTED = "#2b2f3a"
NO_SCORE = "#6b6f7b"  # something was checked, but it gives no score
RED, AMBER, GREEN, BLUE = "#c93636", "#cd9000", "#199e70", "#3568c0"
SCALE = ((RED, "under 50%"), (AMBER, "50-79%"), (GREEN, "80-97%"), (BLUE, "98-100%"))
EDGES = (50.0, 80.0, 98.0)


def level(pct: float) -> int:
    """0..3 into SCALE for a score in percent."""
    return sum(pct >= edge for edge in EDGES)


def fill(pct: float) -> str:
    return SCALE[level(pct)][0]


def ink(pct: float) -> str:
    """The readable text color on `fill(pct)`: dark on amber and green, white on red and blue."""
    return SURFACE if level(pct) in (1, 2) else "#ffffff"


def legend(x: float, y: float, cls: str, lead: tuple[tuple[str, str], ...] = ()) -> list[str]:
    """The key, worst first; `lead` entries (color, label) come before the scale."""
    out = []
    for color, label in (*lead, *SCALE):
        out.append(
            f'<rect x="{x:.0f}" y="{y - 8:.0f}" width="14" height="9" rx="2" fill="{color}" stroke="#6b6f7b" stroke-width="0.5"/>'
        )
        out.append(f'<text class="{cls}" x="{x + 19:.0f}" y="{y:.0f}">{label}</text>')
        x += 40 + 5.8 * len(label)
    return out


# The CICS to Java level colors, for a chart whose cells climb a real ladder; the last one is for a seventh rung.
LADDER = ("#6b6a64", "#c98500", "#d55181", "#9085e9", "#199e70", "#2f5e9e", "#8fc1ff")

INK, SOFT = "#f0efec", "#c3c2b7"


def _text(x: float, y: float, size: float, body: str, color: str = INK, bold: bool = False) -> str:
    weight = ' font-weight="700"' if bold else ""
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:.1f}" fill="{color}"{weight}>{escape(body)}</text>'


def _wrapped(x: float, y: float, size: float, body: str, width: float) -> tuple[list[str], float]:
    lines = textwrap.wrap(body, max(int(width / (size * 0.54)), 10))
    return [_text(x, y + i * size * 1.3, size, t, SOFT) for i, t in enumerate(lines)], y + len(lines) * size * 1.3


def counted_bar(
    x: float, y: float, w: float, items: Sequence[tuple[int, str, str]], k: float = 1.0
) -> tuple[list[str], float]:
    """A stacked bar, worst first, over an even row of (count, color, label): the bar's labels are also the color key."""
    out, total, cx = [], max(sum(n for n, _, _ in items), 1), x
    for n, color, _label in items:
        sw = w * n / total
        if n:
            out.append(
                f'<rect x="{cx:.1f}" y="{y:.1f}" width="{max(sw - 2, 1):.1f}" height="{16 * k:.1f}" fill="{color}"/>'
            )
        cx += sw
    col, ty = w / len(items), y + 34 * k
    for i, (n, color, label) in enumerate(items):
        lx = x + i * col
        out.append(
            f'<rect x="{lx:.1f}" y="{ty - 10 * k:.1f}" width="{12 * k:.1f}" height="{24 * k:.1f}" rx="2" fill="{color}" stroke="{NO_SCORE}" stroke-width="0.5"/>'
        )
        out.append(_text(lx + 18 * k, ty, 14 * k, f"{n:,}", bold=True))
        out.append(_text(lx + 18 * k, ty + 13 * k, 10.5 * k, label, SOFT))
    return out, ty + 18 * k


def columns(
    x: float, y: float, w: float, items: Sequence[tuple[str, str, str]], k: float = 1.0
) -> tuple[list[str], float]:
    """An even row of (mark, heading, text). A mark is a symbol, or ready svg drawn in a 12 by 12 box at the origin."""
    out, col, bottom = [], w / len(items), y
    for i, (mark, heading, body) in enumerate(items):
        cx = x + i * col
        if mark.startswith("<"):
            out.append(f'<g transform="translate({cx:.1f} {y - 10 * k:.1f}) scale({k:g})">{mark}</g>')
        else:
            out.append(_text(cx, y, 13 * k, mark))
        out.append(_text(cx + 18 * k, y, 11 * k, heading, bold=True))
        lines, end = _wrapped(cx + 18 * k, y + 14 * k, 10 * k, body, col - 30 * k)
        out += lines
        bottom = max(bottom, end)
    return out, bottom


def notes(x: float, y: float, w: float, texts: Sequence[str], cols: int, k: float = 1.0) -> tuple[list[str], float]:
    """Fine print in even columns, filled left to right."""
    out, col, per, bottom = [], w / cols, -(-len(texts) // cols), y
    for c in range(cols):
        cy = y
        for body in texts[c * per : (c + 1) * per]:
            lines, cy = _wrapped(x + c * col, cy, 10 * k, body, col - 16 * k)
            out += lines
            cy += 5 * k
        bottom = max(bottom, cy)
    return out, bottom
