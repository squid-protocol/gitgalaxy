"""The one color scale of the README's validation charts: color says how good a result is, and nothing else.

Worst to best runs gray (not tested), red, amber, green, blue, and every stacked bar is drawn in that order from left to right.
Which tool, which test or which side (precision, recall) a mark belongs to is said with a label, a symbol or its position.
Tuned from the CICS to Java figure's level colors; validated as an ordered set on the dark surface (adjacent CVD dE 8.5,
normal vision 19.9, all over 3:1), and every cell or bar still prints its number.
"""

from __future__ import annotations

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
        out.append(f'<rect x="{x:.0f}" y="{y - 8:.0f}" width="14" height="9" rx="2" fill="{color}" stroke="#6b6f7b" stroke-width="0.5"/>')
        out.append(f'<text class="{cls}" x="{x + 19:.0f}" y="{y:.0f}">{label}</text>')
        x += 40 + 5.8 * len(label)
    return out
