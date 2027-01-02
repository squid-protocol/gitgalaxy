"""#5286: the COBOL-to-Java "where we stand" slide as one self-contained SVG (light and dark), a generated page.

Every number comes from the progress report (`progress_report.gather()` -> progress.json), so the slide cannot drift
from the page; the GitHub parts (milestones, title-search counts, Open World epic states) read "not measured" when the
issues cache is absent and no token is set -- never a number. The design is the owner-reviewed prototype (two rounds),
with its hand-typed runtime rows replaced by the capability ledger: every state there is computed, and the zeros stay.
Round three (owner, 2026-11-04, after a designer / buyer / auditor / editor review): one story top to bottom --
how to read it, results on real code (with our own test estates beside them, never in a total), results by age,
the planted-bug test, what the translator can do, how faithful its runtime is, and the work behind it.

    python tests/tools/progress_slide.py [--out FILE]      # default: stdout
"""

from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parents[1]))

import capability_ledger  # noqa: E402
import ladder_exclusions  # noqa: E402
import progress_report  # noqa: E402

W = 1280
PAD = 40
FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"
SUB_CHAR_W = 7.0  # px per character of 13.5px prose, for wrap(): section, band and fresh_section subtitles
NOTE_CHAR_W = 6.8  # the same, for the 13px notes under the ladder bars
WHY_W = 652  # room for a below-L4 reason: from its column at PAD + 460 to the issue number on the right

# Ladder: L0 neutral (inventoried only), then categorical slots yellow, magenta, violet, aqua, blue (searched: passes
# adjacent CVD + normal-vision both modes). These hues mean a ladder level and nothing else on the slide.
LADDER_LIGHT = ["#a3a29b", "#eda100", "#e87ba4", "#6250d6", "#1baf7a", "#1d3f6e", "#5b9be6"]
LADDER_DARK = ["#6b6a64", "#c98500", "#d55181", "#9085e9", "#199e70", "#2f5e9e", "#8fc1ff"]  # chart_scale.LADDER
LADDER_LABEL_CLS = ["on-light", "on-light", "on-light", "on-dark", "on-light", "on-dark", "on-light"]
# Runtime rule status, most settled to least: slate, light slate, brick, sand -- none a ladder hue, and the two warm
# statuses are no longer neighbours (round-three review: DIFFERS orange next to REFUSED amber failed the ΔE floor)
STATUSES = ["MATCHED", "ASSUMED", "DIFFERS", "REFUSED"]
STATUS_LIGHT = ["#2e4a62", "#9aa9b7", "#b4533a", "#e3c9a8"]
STATUS_DARK = ["#3f6584", "#a9b6c2", "#c0624a", "#d9bf9c"]
STATUS_LABEL_CLS = ["on-dark", "on-light", "on-dark", "on-light"]
SURFACE = "#0f1117"  # the README films' background

# The system ladder (#8888) is a second axis, per job: S0 shares L0's neutral (inventoried only), S1-S5 one cyan ramp,
# lightest = wired, darkest = a whole cycle proven. None is a ladder or status hue.
S_STATES = [
    ("S0", "jobs inventoried"),
    ("S1", "wired: the generated job leaves no hole"),
    ("S2", "chain proven, hand-wired"),
    ("S3", "chain proven from the JCL"),
    ("S4", "operating cycle proven"),
    ("S5", "all-Java cycle proven: each Java step reads what the Java step before wrote"),
]
S_LEGEND = [
    ("S0", "Inventoried", "jobs counted"),
    ("S1", "Wired", "no holes in job"),
    ("S2", "Chain proven", "hand-wired steps"),
    ("S3", "From JCL", "proven from JCL"),
    ("S4", "Full cycle", "cycle proven"),
    ("S5", "All-Java cycle", "Java feeds Java"),
]
SY_DARK = [LADDER_DARK[0], "#b8e6ec", "#66c3d1", "#2aa0b4", "#1b7a8b", "#105a67"]
SY_LABEL_CLS = ["on-light", "on-light", "on-light", "on-light", "on-dark", "on-dark"]

LEVELS = [
    ("L0", "Read", "scanned, not yet translated"),
    ("L1", "Translates whole", "every line becomes Java"),
    ("L2", "Same output", "equal on every test case"),
    ("L3", "Every paragraph", "tests run every paragraph"),
    ("L4", "Every branch", "tests take every branch"),
    ("L5", "Catches planted bugs", "a sample of planted bugs, each caught or explained"),
    ("L6", "Every planted bug", "all of them run, each caught or explained"),
]
LEVELS_LEGEND = [
    ("L0", "Read", "scanned only"),
    ("L1", "Translates", "whole to Java"),
    ("L2", "Same output", "equal on cases"),
    ("L3", "Every para", "all paragraphs"),
    ("L4", "Every branch", "all branches"),
    ("L5", "Planted bugs", "a sample"),
    ("L6", "All planted bugs", "every one"),
]
LEVELS_IDX = {lv: i for i, (lv, _, _) in enumerate(LEVELS)}
ERAS = [
    ("0", "~1969-80", "Macro-level CICS", "ANS 68 COBOL", "DFHxx macros, CSA/TCA"),
    ("1", "~1978-88", "CICS/VS command level", "OS/VS COBOL (74)", "BLL cells, HANDLE CONDITION"),
    ("2", "~1988-96", "CICS/MVS, CICS/ESA", "VS COBOL II / COBOL 85", "RESP/RESP2, EXEC SQL, DPL"),
    ("3", "~1996-2005", "CICS TS 1-2", "COBOL for OS/390, LE", "MQ, EXCI, 3270 bridge, web"),
    ("4", "2005+", "CICS TS 3+", "Enterprise COBOL", "channels, JSON, async, counters"),
]
ESTATE_NAMES = {
    "aws-mainframe-modernization-carddemo": "CardDemo",
    "cics-async-api-credit-card-application-example": "Async credit card",
    "cics-banking-sample-application-cbsa": "CBSA (banking)",
    "cics-genapp": "GenApp (insurance)",
    "dbb-mortgage-application": "DBB Mortgage",
    "zecs": "zECS",
    "example-health-apis": "Health APIs (Blind 1)",
}
TEST_ESTATE_NAMES = {"cics-crucible": "CICS test suite"}
# The runtime rule families, spelled out once (the codes are cobolrt_rules.json's)
FAMILY_NAMES = {
    "CBL": "COBOL core",
    "NUM": "numbers",
    "FUNC": "built-in functions",
    "LE": "LE date / time",
    "HFP": "hex floating point",
    "MVS": "OS calls",
    "DLI": "IMS DL/I & TM",
    "SQL": "Db2 SQL",
    "MQ": "IBM MQ",
    "IDC": "IDCAMS",
    "DSNT": "DSNTIAUL",
    "CICS": "CICS",
    "FILE": "files",
    "SORT": "sort",
    "EDIT": "editing",
    "DATA": "data items",
    "SYS": "system",
}
# Mainframe milestones shown, in story order, by plain name (the milestone titles are the project's own)
MILESTONES = [10, 13, 15, 20, 24, 18, 27, 28, 19, 29, 30]
NOT_MEASURED = "not measured"
WIDE_UNTIL = 5  # owner, 2026-11-13: a drawn blind panel is two cells wide until this many draws are made
MS_SHORT = {
    10: "Read mainframe code",
    13: "Score the evidence",
    15: "Many languages and code pages",
    20: "Our own test estates",
    24: "COBOL-to-Java translator",
    18: "Verified runs",
    27: "Evidence integrity",
    28: "Core engine",
    19: "Fresh codebases",
    29: "Open World: MQ, IMS, JCL, VSAM",
    30: "Gap Atlas: found, not yet built",
}


def esc(s) -> str:
    return html.escape(str(s), quote=True)


class Svg:
    def __init__(self) -> None:
        self.parts: list[str] = []

    def add(self, s: str) -> None:
        self.parts.append(s)

    def text(self, x, y, s, cls="t2", size=14, weight=400, anchor="start", title=None) -> None:
        t = f"<title>{esc(title)}</title>" if title else ""
        self.add(
            f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}">{t}{esc(s)}</text>'
        )

    def rect(self, x, y, w, h, cls, rx=0, title=None) -> None:
        if w <= 0:
            return
        t = f"<title>{esc(title)}</title>" if title else ""
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" class="{cls}">{t}</rect>')


def stacked(svg: Svg, x, y, w, h, values, classes, titles, label_min=26, label_cls=None, names=None, min_w=0,
            marks=None) -> None:  # fmt: skip
    """A 100%-width stacked bar with 2px surface gaps and in-segment counts where they fit. A non-zero segment is at
    least `min_w` wide (taken from the wider ones), so a single program never vanishes into a sliver.
    `marks`: per segment, what follows its count (a footnote's `*`)."""
    total = sum(values)
    if not total:
        svg.rect(x, y, w, h, "track", rx=4)
        return
    segs = [
        (v, c, t, lc, nm, mk)
        for v, c, t, lc, nm, mk in zip(
            values,
            classes,
            titles,
            label_cls or [None] * len(values),
            names or [None] * len(values),
            marks or [""] * len(values),
        )
        if v
    ]
    gap = 2
    usable = w - gap * (len(segs) - 1)
    widths = [usable * v / total for v, *_ in segs]
    if min_w:
        short = [i for i, sw in enumerate(widths) if sw < min_w]
        need = sum(min_w - widths[i] for i in short)
        room = sum(widths[i] for i in range(len(widths)) if i not in short)
        if short and room > need:
            widths = [min_w if i in short else sw - need * sw / room for i, sw in enumerate(widths)]
    cx = x
    for i, ((v, c, t, lc, nm, mk), sw) in enumerate(zip(segs, widths)):
        rx = 4 if i in (0, len(segs) - 1) else 0
        svg.rect(cx, y, sw, h, c, rx=rx, title=t)
        long = f"{nm} · {v}{mk}" if nm else None
        if long and sw >= 7.4 * len(long) + 14:  # a named label only where it fits inside its segment
            lab = long
        else:
            lab = f"{v}{mk}" if sw >= max(min(label_min, min_w or label_min), 7.4 * len(f"{v}{mk}") + 8) else None
        if lab is not None:
            svg.text(cx + sw / 2, y + h / 2 + 5, lab, cls=lc or "on-dark", size=13, weight=600, anchor="middle")
        cx += sw + gap


def _assumed_from(sy: dict[str, Any]) -> tuple[int, int, int, int]:
    """The jobs at S2, S3, S4 and S5 or above only on a named assumption, cumulative like the captions."""
    a2, a5 = sy.get("assumed_from_s1") or 0, sy.get("s5_assumed") or 0
    return a2, a2 - (sy.get("s2_assumed") or 0), (sy.get("s4_assumed") or 0) + a5 - (sy.get("assumed_from_s4") or 0), a5


def assumed_footnote(sy: dict[str, Any] | None) -> str:
    """What `*` means, with the split of the total row's starred counts (owner 2026-12-24); "" when nothing has one."""
    if not sy:
        return ""
    s2, s3, s4, s5 = (sy["levels"].get(lv) or 0 for lv in ("S2", "S3", "S4", "S5"))
    held = (s2 + s3 + s4 + s5, s3 + s4 + s5, s4 + s5, s5)
    split = [f"{lv}: {n} proven + {a} assumed"
             for lv, n, a in zip(("S2", "S3", "S4", "S5"), held, _assumed_from(sy), strict=True) if a]  # fmt: skip
    if not split:
        return ""
    return (f"* Includes jobs that match only on a named assumption about z/OS, so they are not proven. In all: "
            f"{'; '.join(reversed(split))}.")  # fmt: skip


def wrap(text: str, width: float, char_w: float) -> list[str]:
    """`text` broken at spaces into lines of at most `width` px, estimating each character at `char_w` px (the
    slide's sans at that size); a single word longer than a line stays whole on its own line."""
    limit = max(1, int(width // char_w))
    lines: list[str] = []
    for word in text.split():
        if lines and len(lines[-1]) + 1 + len(word) <= limit:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines or [""]


def pct(a, b) -> str:
    return f"{100 * a / b:.0f}%" if b else "-"


def state_icon(s: Svg, cx: float, cy: float, state: str) -> None:
    """Each state has its own shape, so none rests on colour alone."""
    if state == "works":
        s.add(f'<circle cx="{cx}" cy="{cy}" r="6" class="st-good"/>')
    elif state == "partial":
        s.add(f'<circle cx="{cx}" cy="{cy}" r="6" class="st-warn"/>')
        s.add(f'<path d="M {cx} {cy - 6} A 6 6 0 0 1 {cx} {cy + 6} Z" class="st-warn-fill"/>')
    elif state == "extract":
        s.add(f'<circle cx="{cx}" cy="{cy}" r="6" class="st-warn"/>')
        s.add(f'<circle cx="{cx}" cy="{cy}" r="2.5" class="st-warn-fill"/>')
    elif state == "refused":
        s.add(f'<circle cx="{cx}" cy="{cy}" r="6" class="st-none"/>')
        s.add(f'<line x1="{cx - 4}" y1="{cy + 4}" x2="{cx + 4}" y2="{cy - 4}" class="st-none"/>')
    else:
        s.add(f'<circle cx="{cx}" cy="{cy}" r="6" class="st-none"/>')


def _nice_prs(n: int) -> int:
    """A round x-axis end for the trial-PR scale shared by every draw panel."""
    for step in (10, 20, 25, 50, 100, 200, 250, 500):
        if n <= step * 5:
            return max(step, -(-n // step) * step)
    return n


def fresh_section(s: Svg, y: float, fr: dict[str, Any]) -> float:
    """Code we had never seen: the blind draws, first contact then the climb. Each draw is one panel on a shared scale
    (x: trial PRs since first contact; y: share of its programs), one measure per panel (L2 where cases were allowed,
    else L1), never both on one axis, labelled with the PRs and days it took. The draws not yet made are empty slots,
    so the pre-registered count shows and none can be left out; while fewer than WIDE_UNTIL are made, a drawn panel is
    two cells wide. The census rehearsal is a row of the ladder below (census_row), not part of this section."""
    blind, planned = fr.get("blind") or [], fr.get("planned") or 0
    s.text(PAD, y, f"Blind trials: {len(blind)} of {planned} drawn", cls="t1", size=21, weight=700)
    # Wrapped to the canvas, as section() and band() are: this subtitle had been one 209-character line running
    # off the right edge. An extra line pushes the panels below it down, so nothing overlaps.
    sub = wrap(
        "Measured from the first run on the estate, before any fix, then after each merged PR. First-contact "
        "scores stay apart from the totals below; closed draws graduate into the ladder. The translator uses "
        "no model.",
        W - 2 * PAD,
        SUB_CHAR_W,
    )
    for k, line in enumerate(sub):
        s.text(PAD, y + 24 + 20 * k, line, cls="t3", size=13.5)
    y += 46 + 20 * (len(sub) - 1)

    # two cards, every blind draw summed (so they scale to all draws)
    def l1_sum(key: str) -> tuple[int, int]:
        rows = [r["l1"] for r in blind if r.get("l1")]
        if key == "first":
            return sum(c["first"] for c in rows), sum(c["first_total"] for c in rows)
        return sum(c["now"] for c in rows), sum(c["total"] for c in rows)

    cards = []
    if blind:
        f0, ft = l1_sum("first"), l1_sum("now")
        fast = [r["l1_milestone"] for r in blind if r.get("l1_milestone")]
        cards.append((
            f"Blind draws at first contact ({len(blind)} so far)",
            f"{f0[0]}/{f0[1]} → {ft[0]}/{ft[1]}", "", "translate whole (L1)",
            "; ".join(f"{m['value']} / {m['total']} after {m['prs']} trial PRs ({m['days']} days)" for m in fast[:2]),
            "first contact: the engine as it was, before any fix",
        ))  # fmt: skip
        tries = [r["first_try"] for r in blind if r.get("first_try")]
        if tries:
            p1, j, fin = (sum(t[k] for t in tries) for k in ("proven_first", "judged", "proven_final"))
            elig = sum(t["eligible"] for t in tries)
            cards.append((
                "First try: one attempt, frozen engine",
                f"{p1} / {j}", pct(p1, j), "same output on the first try",
                f"{fin} / {elig} same output after engine fixes (never first-try)",
                "deterministic port vs GnuCOBOL, every scenario",
            ))  # fmt: skip
    gap, ch = 16, 150
    cw = (W - 2 * PAD - gap * (len(cards) - 1)) / max(len(cards), 1)
    for i, (head, big, p, lab, sub, sub2) in enumerate(cards):
        x = PAD + i * (cw + gap)
        s.rect(x, y, cw, ch, "card", rx=10)
        s.text(x + 18, y + 26, head, cls="t3", size=13, weight=600)
        s.text(x + 18, y + 62, big, cls="t1", size=28, weight=700)
        if p:
            s.text(x + cw - 16, y + 62, p, cls="hi", size=20, weight=700, anchor="end")
        s.text(x + 18, y + 88, lab, cls="t1", size=15, weight=600)
        s.text(x + 18, y + 110, sub, cls="t2", size=12.5)
        s.text(x + 18, y + 130, sub2, cls="t3", size=12.5)
    y += ch + 24

    # the key, one line above the panels
    xmax = _nice_prs(max([pt[0] for r in blind for c in (r.get("l2"), r.get("l1")) if c for pt in c["points"]] + [10]))
    s.text(PAD, y + 4, f"Each panel: across, trial PRs since first contact (0 to {xmax}, the same for every draw); up, "
           "the share of its programs.", cls="t2", size=13, weight=600)  # fmt: skip
    lx = W - PAD - 300
    s.add(f'<line x1="{lx}" x2="{lx + 22}" y1="{y}" y2="{y}" class="ln2"/>')
    s.text(lx + 28, y + 4, "L2 same output", cls="t3", size=12.5)
    s.add(f'<line x1="{lx + 140}" x2="{lx + 162}" y1="{y}" y2="{y}" class="ln1"/>')
    s.text(lx + 168, y + 4, "L1 translates whole", cls="t3", size=12.5)
    y += 18

    # the panels: 6 cells a row, every planned draw a slot; a drawn panel spans two cells while few are drawn
    cols, pg, ph = 6, 12, 150
    cell = (W - 2 * PAD - pg * (cols - 1)) / cols
    by_draw = {r["draw"]: r for r in blind if r.get("draw")}
    span = 2 if len(blind) < WIDE_UNTIL else 1
    col = row = 0
    for k in range(1, max(planned, len(blind)) + 1):
        r = by_draw.get(k)
        w_cells = span if r else 1
        if col + w_cells > cols:
            col, row = 0, row + 1
        x = PAD + col * (cell + pg)
        yy = y + row * (ph + pg)
        pw = w_cells * cell + (w_cells - 1) * pg
        col += w_cells
        if not r:
            s.add(f'<rect x="{x:.1f}" y="{yy:.1f}" width="{pw:.1f}" height="{ph}" rx="8" class="slot"/>')
            s.text(x + 12, yy + 22, f"Blind {k}", cls="t3", size=13, weight=700)
            s.text(x + pw / 2, yy + ph / 2 + 10, "not yet drawn", cls="t3", size=12, anchor="middle")
            continue
        c, lv = (r["l2"], "L2") if r.get("l2") else (r["l1"], "L1")
        s.rect(x, yy, pw, ph, "card", rx=8, title=f"Blind {k}: {r['name']}")
        s.text(x + 12, yy + 20, f"Blind {k}", cls="t1", size=13, weight=700)
        s.text(x + pw - 12, yy + 20, f"{r['basis']} programs", cls="t3", size=11.5, anchor="end")
        s.text(x + 12, yy + 36, r.get("estate") or "", cls="t3", size=11.5)
        x0, x1, top, bot = x + 14, x + pw - 14, yy + 50, yy + 96
        s.add(f'<line x1="{x0}" x2="{x1:.1f}" y1="{bot}" y2="{bot}" class="rule"/>')
        s.add(f'<line x1="{x0}" x2="{x1:.1f}" y1="{top}" y2="{top}" class="rule-soft"/>')
        pts = []
        for i, (px, pv) in enumerate(c["points"]):
            cx = x0 + (x1 - x0) * px / xmax
            cy = bot - (bot - top) * pv / c["total"]
            if i:
                pts.append(f"{cx:.1f},{pts[-1].split(',')[1]}")  # a step: the value holds until the PR that moves it
            pts.append(f"{cx:.1f},{cy:.1f}")
        tip = esc(f"Blind {k}: {lv} from {c['first']} to {c['now']} of {c['total']}")
        line_cls = "ln2" if lv == "L2" else "ln1"
        s.add(f'<polyline points="{" ".join(pts)}" class="{line_cls}"><title>{tip}</title></polyline>')
        fx, fy = (float(v) for v in pts[0].split(","))
        ex, ey = (float(v) for v in pts[-1].split(","))
        s.add(f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="3.5" class="lv{LEVELS_IDX[lv]}"/>')
        s.add(f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="3.5" class="lv{LEVELS_IDX[lv]}"/>')
        s.text(ex - 4, ey - 7, f"{c['now']}/{c['total']}", cls="t1", size=11.5, weight=700, anchor="end")
        # owner, 2026-11-13: two plain lines, what moved and how long it took
        name = dict((lv_, nm_) for lv_, nm_, _ in LEVELS)[lv]
        s.text(x + 12, yy + 118, f"{name} ({lv}): {c['first']} → {c['now']} of {c['total']}", cls="t1", size=13,
               weight=600)  # fmt: skip
        took = [f"{c['prs_to_now']} PRs"] + ([f"{c['days_to_now']:g} days"] if c.get("days_to_now") is not None else [])
        s.text(x + 12, yy + 138, " · ".join(took), cls="t2", size=12.5)
    y += (row + 1) * (ph + pg) + 6
    s.text(PAD, y + 8, "L2 needs cases, written only after first contact (owner amendment, blind 1). First try counts "
           "the frozen engine only: a later fix never turns a miss into a first-try pass.", cls="t3", size=13)  # fmt: skip
    return y + 56


def render(prog: dict[str, Any]) -> str:
    """The slide from a progress report (`progress_report.build()` / progress.json)."""
    lad, comp, eras, iss = prog["ladder"], prog["components"], prog["eras"], prog["issues"]
    measured = bool(iss.get("measured"))
    ms = {m["number"]: m for m in iss.get("milestones", [])}
    ic = iss.get("title_counts")
    rules = comp["cobolrt_rules"]
    estates = lad["estates"]
    tot = lad["total"]
    total = tot["levels"]
    n_prog = tot["programs"]
    l2p, l4p = tot["l2_plus"], tot["l4_plus"]
    det = comp["det_mutation"]
    caps = comp["capabilities"]
    fresh = prog.get("fresh") or {}

    s = Svg()
    y = PAD

    def section(title: str, sub: str, gap_after: int = 46) -> None:
        nonlocal y
        s.text(PAD, y, title, cls="t1", size=21, weight=700)
        # Wrapped to the canvas, like band(): several section subtitles were rendering as one line of 170-210
        # characters, running off the right edge. Each extra line pushes what follows, so nothing collides.
        lines = [w for given in sub.split("\n") for w in wrap(given, W - 2 * PAD, SUB_CHAR_W)]
        for k, line in enumerate(lines):
            s.text(PAD, y + 24 + 20 * k, line, cls="t3", size=13.5)
        y += gap_after + 20 * (len(lines) - 1)

    # ---------------------------------------------------------------- header: what this is, in one breath
    s.text(PAD, y + 26, "COBOL to Java: where we stand", cls="t1", size=32, weight=700)
    s.text(
        PAD,
        y + 56,
        "Real mainframe COBOL translated to Java by fixed rules, and checked one evidence step at a time.",
        cls="t2",
        size=15,
        weight=600,
    )
    # wrapped like every other run of prose on the slide, so a longer commit line cannot run off the edge
    strap = wrap(
        "'Same output' means equal to GnuCOBOL run under IBM's documented rules; not yet measured on a real IBM "
        f"mainframe (z/OS). Built from commit {prog['commit'][:9]}"
        + (f" on {iss['as_of'][:10]}." if measured else f"; GitHub counts {NOT_MEASURED}."),
        W - 2 * PAD,
        SUB_CHAR_W,
    )
    for k, line in enumerate(strap):
        s.text(PAD, y + 78 + 20 * k, line, cls="t3", size=13.5)
    y += 112 + 20 * (len(strap) - 1)

    # ---------------------------------------------------------------- headline: the four facts, real codebases first
    net = tot.get("netted") or {}
    n_net = sum(net.values())
    tests_ = lad.get("test_estates") or {}
    t_n = sum(e["programs"] for e in tests_.values())
    t_whole = sum(e["translated_whole"] for e in tests_.values())
    t_l2 = sum(e["l2_plus"] for e in tests_.values())
    t_l4 = sum(e["l4_plus"] for e in tests_.values())
    dt = det["total"]
    judged = dt["caught"] + dt["survived"]
    closed_run = dt.get("closed_caught", 0) + dt.get("closed_survived", 0)
    waiting = judged - closed_run
    ours = (lambda v: f"Our test suite: {v} / {t_n}") if t_n else (lambda v: "")
    gap = 16
    tw, th = (W - 2 * PAD - 3 * gap) / 4, 140
    tiles = [
        (f"{comp['translator']['whole']} / {comp['translator']['of']}",
         pct(comp["translator"]["whole"], comp["translator"]["of"]), "programs translate whole",
         "every line becomes Java (L1+)", ours(t_whole), False),
        (f"{l2p} / {n_prog}", pct(l2p, n_prog), "give the same output", "equal on their test cases (L2+)", ours(t_l2),
         False),
        (f"{l4p} / {n_prog}", pct(l4p, n_prog), "take every branch",
         f"net of {n_net} reviewed outcomes (L4+)" if n_net else "every branch outcome run (L4+)", ours(t_l4), True),
        # owner 2026-11-21: count only the finished programs (every planted bug caught or explained), and say how
        # many more wait, instead of a rate over every program still open
        (f"{closed_run:,}", pct(closed_run, closed_run), "planted bugs accounted for",
         f"caught or explained, in {dt['closed']} finished programs", f"{waiting:,} more waiting evaluation", False),
    ]  # fmt: skip

    y += 20  # the level key now sits over the codebase rows that use it (owner 2026-11-21), not here

    # ---------------------------------------------------------------- blind trials (owner: first, under the level key)
    if fresh.get("blind"):
        y = fresh_section(s, y, fresh)

    # ---------------------------------------------------------------- results: the four facts, then one row per estate
    section(
        f"Results: the {n_prog} training programs",
        "Each row is one codebase. Left: how far its programs have climbed (L0–L6). "
        "Right: its operating batch jobs on the system ladder (S0–S5). Our own test estates sit below, never in a total.",
    )
    for i, (big, p, lab, sub, sub2, hi) in enumerate(tiles):  # owner, 2026-11-13: the tiles belong to these results
        x = PAD + i * (tw + gap)
        s.rect(x, y, tw, th, "card-hi" if hi else "card", rx=10)
        s.text(x + 18, y + 44, big, cls="t1", size=30, weight=700)
        s.text(x + tw - 16, y + 44, p, cls="hi" if hi else "t2", size=20, weight=700 if hi else 600, anchor="end")
        s.text(x + 18, y + 74, lab, cls="t1", size=16, weight=600)
        s.text(x + 18, y + 96, sub, cls="t3", size=13)
        if sub2:
            s.add(f'<line x1="{x + 18}" x2="{x + tw - 18}" y1="{y + 110}" y2="{y + 110}" class="rule-soft"/>')
            s.text(x + 18, y + 128, sub2, cls="t2", size=13, weight=600)
    y += th + 30
    name_w, gutter, bar_h = 210, 28, 26
    bar_x = PAD + name_w
    bar_w = (W - 2 * PAD - name_w - gutter) / 2
    r_x = bar_x + bar_w + gutter
    r_w = bar_w

    def _sum_system(es: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
        sys_rows = [e["system"] for e in es.values() if e.get("system") and e["system"].get("jobs") is not None]
        if not sys_rows:
            return None
        measured_lv: list[str] = []
        for sr in sys_rows:
            for lv_ in sr.get("measured") or []:
                if lv_ not in measured_lv:
                    measured_lv.append(lv_)
        lv_sum: dict[str, int | None] = {}
        for lv_, _ in S_STATES:
            vals_ = [sr["levels"].get(lv_) for sr in sys_rows if sr["levels"].get(lv_) is not None]
            lv_sum[lv_] = sum(vals_) if vals_ else None
        has_op = any(sr.get("denominator") == "operating" for sr in sys_rows)
        cls_sum = {
            k: sum((sr.get("classes") or {}).get(k) or 0 for sr in sys_rows)
            for k in ("operating", "build", "unclassified")
        }
        return {
            "jobs": sum(sr["jobs"] for sr in sys_rows),
            "of": sum(sr.get("of", sr["jobs"]) for sr in sys_rows),
            "denominator": "operating" if has_op else "all jobs",
            "levels": lv_sum,
            "measured": measured_lv,
            "classes": cls_sum if has_op else None,
            "unprovable": {
                f"{i}:{k}": v for i, sr in enumerate(sys_rows) for k, v in (sr.get("unprovable") or {}).items()
            },
            "assumed": {f"{i}:{k}": v for i, sr in enumerate(sys_rows) for k, v in (sr.get("assumed") or {}).items()},
            **{
                k: sum(sr.get(k) or 0 for sr in sys_rows)
                for k in ("s2_assumed", "s3_assumed", "s4_assumed", "s5_assumed", "assumed_from_s1", "assumed_from_s4")
            },
        }

    def s_bar_right(sy: dict[str, Any] | None, nm: str) -> bool:
        """#8888: the estate's operating JCL jobs on the S0-S5 ladder, equal width beside L0-L5. Returns True if a
        sub-caption line was drawn underneath the bar."""
        if sy is None or sy.get("jobs") is None:  # no record is not "no jobs": cics-crucible holds setup jobs
            s.rect(r_x, y + 5, r_w, bar_h, "track", rx=4, title=f"{nm}: JCL jobs not measured")
            s.text(r_x + 12, y + 23, "Jobs: not measured", cls="t3", size=12.5)
            return False
        if sy["jobs"] == 0:
            s.rect(r_x, y + 5, r_w, bar_h, "track", rx=4, title=f"{nm}: no JCL job in the estate")
            s.text(r_x + 12, y + 23, "No JCL jobs", cls="t3", size=12.5)
            return False
        if sy.get("denominator") == "operating" and sy.get("of") == 0:  # #10208: every job is build / unclassified
            cl = sy.get("classes") or {}
            s.rect(r_x, y + 5, r_w, bar_h, "track", rx=4, title=f"{nm}: no operating batch job")
            s.text(r_x + 12, y + 23, f"No operating jobs (of {sy['jobs']}: {cl.get('build') or 0} build, "
                   f"{cl.get('unclassified') or 0} uncl.)", cls="t3", size=12)  # fmt: skip
            return False
        # A job is drawn at the rung it reaches (owner 2026-12-24); a count that holds one there on a named assumption has
        # a `*`, and the footnote under the bars says how many are proven. The record keeps such a job at the rung it is proven
        # at: S1, or S3 or S4 for some at a higher one.
        rung = [sy["levels"].get(lv) or 0 for lv, _ in S_STATES]
        from_s1 = sy.get("assumed_from_s1") or 0
        on = [0, 0, *(sy.get(f"s{n}_assumed") or 0 for n in (2, 3, 4, 5))]
        from_s4 = sy.get("assumed_from_s4") or 0
        from_s3 = sum(on) - from_s1 - from_s4  # at S4 or S5 on an assumption, proven at S3
        rung[1] -= from_s1
        rung[3] -= from_s3
        rung[4] -= from_s4
        stacked(
            s,
            r_x,
            y + 5,
            r_w,
            bar_h,
            [p + a for p, a in zip(rung, on)],
            [f"sy{i}" for i in range(6)],
            [
                f"{nm}: {p + a} job{'s' * (p + a != 1)} at {S_STATES[i][0]} "
                + (f"({p} proven + {a} assumed)" if a else f"({S_STATES[i][1]})")
                for i, (p, a) in enumerate(zip(rung, on))
            ],
            label_cls=SY_LABEL_CLS,
            names=[lv for lv, _ in S_STATES],
            min_w=24,  # "1*" fits
            marks=["*" if a else "" for a in on],
        )
        s1_n = sy["levels"].get("S1")
        s5_n = sy["levels"].get("S5") or 0
        s4_n = (sy["levels"].get("S4") or 0) + s5_n  # cumulative: an S5 job is an S4 job too
        s3_n = (sy["levels"].get("S3") or 0) + s4_n  # cumulative: an S4 job is an S3 job too
        s2_n = (sy["levels"].get("S2") or 0) + s3_n  # cumulative: an S3 job is an S2 job too
        of = sy.get("of", sy["jobs"])
        what = "operating" if sy.get("denominator") == "operating" else "jobs"
        a2, a3, a4, a5 = _assumed_from(sy)  # every job at the rung, cumulative; the `*` is the footnote's
        parts = []
        if s1_n is not None:
            parts.append(f"S1 {s1_n + s2_n}")
        rungs = [("S2", s2_n, a2), ("S3", s3_n, a3), ("S4", s4_n, a4), ("S5", s5_n, a5)]
        shown = [f"{lv} {n + a}{'*' * bool(a)}" for lv, n, a in rungs if n or a or lv == "S2"]
        parts.append(f"{' · '.join(shown)} / {of} {what}")
        cl = sy.get("classes") or {}
        if sy.get("denominator") == "operating" and cl:
            b_n, u_n = cl.get("build") or 0, cl.get("unclassified") or 0
            extra = [f"{b_n} build" if b_n else "", f"{u_n} uncl." if u_n else ""]
            extra = [x for x in extra if x]
            if extra:
                parts[-1] += f" ({', '.join(extra)})"
        n_unp = len(sy.get("unprovable") or {})
        n_asm = len(sy.get("assumed") or {})
        if n_unp:
            parts.append(f"{n_unp} unprovable")
        if n_asm and not (a2 or a4 or a5):  # none of them is on the bar past the rung it is proven at
            parts.append(f"{n_asm} assumed")
        if sy.get("job_cases") and not s2_n and not a2:
            n = len(sy["job_cases"])
            parts.append(f"{n} case{'s' * (n != 1)} not in CI")
        s.text(r_x, y + bar_h + 19, " · ".join(parts), cls="t3", size=11.5)
        return True

    def size_line(z: dict[str, Any] | None) -> str:
        if not z:
            return ""
        k = z["program_lines"] / 1000
        parts = [f"{k:.1f}k lines" if k < 10 else f"{k:.0f}k lines", f"{z['copybooks']} copybooks"]
        if z.get("jcl_jobs"):
            parts.append(f"{z['jcl_jobs']} jobs")
        return " · ".join(parts)

    def ladder_row(nm: str, e: dict[str, Any], bold: bool = False) -> None:
        nonlocal y
        lv = e["levels"]
        vals = [lv.get(nm_, 0) for nm_, _, _ in LEVELS]
        sub = size_line(e.get("size"))
        if sub:
            s.text(PAD, y + 18, nm, cls="t1", size=14.5, weight=700 if bold else 500)
            s.text(PAD, y + 35, sub, cls="t3", size=12)
        else:
            s.text(PAD, y + 23, nm, cls="t1", size=14.5, weight=700 if bold else 500)
        stacked(
            s,
            bar_x,
            y + 5,
            bar_w,
            bar_h,
            vals,
            [f"lv{i}" for i in range(len(LEVELS))],
            [f"{nm}: {v} at {LEVELS[i][0]} {LEVELS[i][1]}" for i, v in enumerate(vals)],
            label_cls=LADDER_LABEL_CLS,
            names=[lv_ for lv_, _, _ in LEVELS],
            min_w=22,
        )
        has_cap = s_bar_right(e.get("system"), nm)
        y += 54 if has_cap else 44

    def band(num: int, title: str, sub: str) -> None:
        nonlocal y
        if num > 1:
            s.add(f'<line x1="{PAD}" x2="{W - PAD}" y1="{y}" y2="{y}" class="rule"/>')
            y += 16
        s.text(PAD, y + 15, f"{num}. {title}", cls="t1", size=16.5, weight=700)
        # A subtitle is given as lines, and each is wrapped to the canvas: hand-split lines had been running off
        # the right edge (band 2 rendered one 296-character line). Unwrapped text lays out exactly as before.
        lines = [w for given in sub.split("\n") for w in wrap(given, W - 2 * PAD, SUB_CHAR_W)]
        for k, line in enumerate(lines):
            s.text(PAD, y + 35 + 20 * k, line, cls="t3", size=13.5)
        y += 28 + 20 * len(lines)

    # Aligned 50/50 legends directly above their corresponding bar columns (L0-L5 left, S0-S5 right)
    leg_h = 46 + 38 * max(-(-len(LEVELS_LEGEND) // 3), -(-len(S_LEGEND) // 3)) - 8
    cell_w = (bar_w - 28) / 3
    # Left legend card: Program ladder (L0-L5)
    s.rect(bar_x, y, bar_w, leg_h, "card", rx=8)
    s.text(bar_x + 14, y + 22, "Program ladder (L0–L6): per COBOL program", cls="t1", size=13.5, weight=700)
    for i, (lv, short, sub) in enumerate(LEVELS_LEGEND):
        r_, c_ = divmod(i, 3)
        cx, cy = bar_x + 14 + c_ * cell_w, y + 36 + r_ * 38
        _, full_name, full_desc = LEVELS[i]
        s.rect(cx, cy, 13, 13, f"lv{i}", rx=3, title=f"{lv} {full_name}: {full_desc}")
        s.text(cx + 19, cy + 11, f"{lv} {short}", cls="t1", size=12.5, weight=700)
        s.text(cx + 19, cy + 26, sub, cls="t3", size=11.5)
    # Right legend card: System ladder (S0-S5)
    s.rect(r_x, y, r_w, leg_h, "card", rx=8)
    s.text(r_x + 14, y + 22, "System ladder (S0–S5): per operating JCL job", cls="t1", size=13.5, weight=700)
    for i, (lv, short, sub) in enumerate(S_LEGEND):
        r_, c_ = divmod(i, 3)
        cx, cy = r_x + 14 + c_ * cell_w, y + 36 + r_ * 38
        s.rect(cx, cy, 13, 13, f"sy{i}", rx=3, title=f"{lv}: {S_STATES[i][1]}")
        s.text(cx + 19, cy + 11, f"{lv} {short}", cls="t1", size=12.5, weight=700)
        s.text(cx + 19, cy + 26, sub, cls="t3", size=11.5)
    s_measured = next((e["system"]["measured"] for e in estates.values() if e.get("system")), None)
    if s_measured is not None:  # said once here, not on every row: a level with no measure counts no job
        unmeasured = [lv for lv, _ in S_STATES if lv not in s_measured]
        if unmeasured:
            s.text(
                r_x + r_w - 14, y + 22, f"({', '.join(unmeasured)} not measured yet)", cls="t3", size=11.5, anchor="end"
            )
        elif any(e["system"].get("assumed_from_s1") for e in estates.values() if e.get("system")):
            s.text(r_x + r_w - 14, y + 22, "* see the footnote", cls="t3", size=11.5, anchor="end")
    y += leg_h + 24

    band(
        1,
        f"Training codebases: {len(estates)} IBM and AWS samples",
        "We develop against these, so they are not blind tests; "
        + ("code we had never seen is measured apart, from first contact (above)."
           if fresh.get("blind") else "no blind codebase has been measured yet."),
    )  # fmt: skip
    for key, e in sorted(estates.items(), key=lambda kv: -kv[1]["programs"]):
        ladder_row(ESTATE_NAMES.get(key, key), e)
    s.add(f'<line x1="{PAD + name_w}" x2="{W - PAD}" y1="{y + 4}" y2="{y + 4}" class="rule-soft"/>')
    y += 10
    ladder_row(
        "All real codebases",
        {"levels": total, "programs": n_prog, "size": tot.get("size"), "system": _sum_system(estates)},
        bold=True,
    )
    notes = []
    if star := assumed_footnote(_sum_system(estates)):
        notes.append(star)
    # #12139: a level app is in no total, so its starred jobs get their own split
    for lv in ((comp.get("crucibles") or {}).get("estate_crucible") or {}).get("levels") or []:
        if own := assumed_footnote(lv.get("system")):
            notes.append(f"* {lv['name']}, in no total: {own.split('In all: ', 1)[1]}")
    if n_net:
        parts = [f"{net[f]} {lab}" for f, lab in progress_report.NETTED_CLASSES if net.get(f)]
        notes.append(f"Every branch is net of {', '.join(parts)} outcomes, each named in its evidence report.")
    if tot.get("stale"):
        notes.append(f"{tot['stale']} levels carried while their inputs are stale (L*).")
    if dt["measured"]:
        notes.append(
            f"L5 so far: {dt['caught']:,} of the {judged:,} planted bugs run were caught by a test; "
            f"{dt['equivalent'] + dt['unreachable']:,} more are explained as harmless"
        )
        notes.append("(equivalent or unreachable: reviewed claims, not yet audited).")
        if dt.get("sampled_pct") is not None:  # no run published: the levels are read, the sample is not (L5 floats)
            notes.append(f"{dt['sampled_pct']:.0f}% of the {dt['mutants']:,} possible planted bugs have been run.")
        if dt.get("old_rule"):
            notes.append(
                f"{dt['old_rule']} of the L5 programs rest on an older, smaller sample and are being re-measured."
            )
    # the hand-written ports' score, always beside the L5 work so it is never read as the translator's
    m = comp["mutation"]
    notes.append(
        f"Separate from these: hand-written ports, not the translator, score {m['adjusted_kill_pct']:.1f}% adjusted "
        f"and {m['raw_kill_pct']:.1f}% raw over {m['ports']} ports. They feed no level."
    )
    for t in notes:
        for line in wrap(t, W - PAD - bar_x, NOTE_CHAR_W):  # they start at bar_x, so they have less room
            s.text(bar_x, y + 8, line, cls="t3", size=13)
            y += 20
    y += 14

    # the programs not at L4 yet, each named with its ruling, right under the bars they explain
    below = lad.get("below_l4") or []
    if below:
        groups: dict[tuple, list[str]] = {}
        for b in below:
            groups.setdefault((b["kind"], b["estate"], b["level"], b["why"], b["issue"]), []).append(b["program"])
        n_below = len(below)
        n_open = sum(1 for b in below if b["kind"] == "open")
        # A reason is wrapped, so a long ruling cannot run off the card (one read 577 characters). Each extra
        # line makes its own row taller, and the card grows to match.
        rows = [
            (key, progs, wrap(key[3], WHY_W, NOTE_CHAR_W))
            for key, progs in sorted(groups.items(), key=lambda kv: (kv[0][2], kv[0][1]))
        ]
        bh = 58 + 26 * len(rows) + 20 * sum(len(lines) - 1 for _, _, lines in rows)
        s.rect(PAD, y, W - 2 * PAD, bh, "card", rx=10)
        s.text(PAD + 18, y + 27, f"The {n_below} not at every branch yet, each named: none dropped", cls="t1",
               size=15.5, weight=700)  # fmt: skip
        s.text(
            PAD + 18,
            y + 47,
            f"All still count in the {n_prog}. {n_below - n_open} stop where a ruling stops them"
            + (f"; {n_open} still in progress." if n_open else "; every other program is at L4 or above."),
            cls="t3",
            size=13.5,
        )
        yy = y + 76
        for (kind, estate, lv, _why, issue), progs, why_lines in rows:
            s.rect(PAD + 18, yy - 13, 32, 18, f"lv{LEVELS_IDX[lv]}", rx=3)
            s.text(PAD + 34, yy + 1, lv, cls="on-dark" if lv in ("L3", "L5") else "on-light", size=12, weight=700,
                   anchor="middle")  # fmt: skip
            s.text(PAD + 60, yy, f"{ESTATE_NAMES.get(estate, estate)} {', '.join(progs)}", cls="t1", size=14,
                   weight=600)  # fmt: skip
            s.text(PAD + 340, yy, ladder_exclusions.KIND_SHORT.get(kind, kind), cls="t2", size=13.5, weight=700)
            for k, line in enumerate(why_lines):
                s.text(PAD + 460, yy + 20 * k, line, cls="t3", size=13)
            if issue:
                s.text(W - PAD - 18, yy, issue, cls="t2", size=13, weight=600, anchor="end")
            yy += 26 + 20 * (len(why_lines) - 1)
        y += bh + 22

    tests = lad.get("test_estates") or {}
    cc = (comp.get("crucibles") or {}).get("estate_crucible") or {}
    levels = cc.get("levels") or []
    if tests or levels:
        n_t = sum(e["programs"] for e in tests.values())
        lh = sum(lv["horrors"] for lv in levels)
        lp = sum(lv["pass"] for lv in levels)
        # #11407: the level apps' ladder ends at this level; no row draws a segment above it
        cap_lv = (cc.get("level_cap") or {}).get("level")
        parts = []
        if tests:
            parts.append(f"{n_t} CICS test programs, one CICS behaviour each")
        if levels:
            parts.append(f"{len(levels)} Open World practice codebases (pinned {cc.get('ref')})")
        band(
            2,
            "Our own test suites",
            f"Written by us to break the translator, never in a total: {' and '.join(parts)}.\n"
            f"The practice codebases were written before translator support existed. {progress_report.open_world_whole(levels)} Their first "
            "translate run is measured once (rule 5) and kept, and still sits on the right of each row.\n"
            + (
                f"The level apps climb the ladder as development estates, {cap_lv} and no further: no det mutation "
                "and no L5 for them (owner 2026-12-18, #11407). "
                if cap_lv
                else ""
            )
            + f"The scanner reads {lp} of their {lh} planted traps correctly.",
        )
        for key, e in tests.items():
            ladder_row(TEST_ESTATE_NAMES.get(key, key), e)
        for lv in levels:
            s.text(PAD, y + 18, lv["name"], cls="t1", size=14.5, weight=500)
            s.text(PAD, y + 35, f"Level {lv['region']} · {lv['about']}", cls="t3", size=12)
            n = lv["programs"]
            built = f"built {lv['built']} of {lv['constructs']} planned constructs ({lv['built_pct'] or 0:.0f}%)"
            fr = lv.get("first_run")
            tr = (fr or {}).get("translate")
            now = lv.get("latest_translate")
            # the first-time number is measured once (rule 5) and never replaced; a later re-measure is development data
            # and is shown beside it, both translate-only (L0/L1): nothing run or proven
            run = now or tr
            # #11407: a published evidence report is the measurement; levels.json's first_run / latest_translate are
            # hand-kept and say nothing above L1, so they never draw the bar once a ladder is there.
            lad = lv.get("ladder")
            if tr:
                right = f"first run {fr['date']}: {tr['whole']} of {tr['programs']} whole"
            else:
                right = "first run pending"
            if lad:
                left = f"{lad['translated_whole']} of {lad['programs']} translate whole" + (
                    f", {lad['l4_plus']} at L4" if lad["l4_plus"] else ""
                )
            elif now:
                left = f"translated {now['whole']} of {now['programs']} whole"
            elif tr:
                left = f"translated {tr['whole']} of {tr['programs']} whole"
            else:
                left = "Translate not yet run"
            if lad:
                # segments up to the cap, and up to any level actually reached if a report ever goes above it: a
                # program is never dropped from its own bar
                capped = LEVELS_IDX.get(cap_lv, len(LEVELS) - 1)
                used = max((i for i, (nm_, _, _) in enumerate(LEVELS) if lad["levels"].get(nm_)), default=0)
                top = max(capped, used) + 1
                vals = [lad["levels"].get(nm_, 0) for nm_, _, _ in LEVELS[:top]]
                stacked(
                    s,
                    bar_x,
                    y + 5,
                    bar_w,
                    bar_h,
                    vals,
                    [f"lv{i}" for i in range(top)],
                    [f"{lv['name']}: {v} at {LEVELS[i][0]} {LEVELS[i][1]}" for i, v in enumerate(vals)],
                    label_cls=LADDER_LABEL_CLS[:top],
                    names=[nm_ for nm_, _, _ in LEVELS[:top]],
                    min_w=22,
                )
            elif run and run.get("programs"):
                l1_n = run["whole"]
                l0_n = run["programs"] - l1_n
                stacked(
                    s,
                    bar_x,
                    y + 5,
                    bar_w,
                    bar_h,
                    [l0_n, l1_n],
                    ["lv0", "lv1"],
                    [
                        f"{lv['name']}: {l0_n} at L0 (not whole)",
                        f"{lv['name']}: {l1_n} at L1 Translates whole (translate only)",
                    ],
                    label_cls=["on-light", "on-light"],
                    names=["L0", "L1"],
                    min_w=22,
                )
            elif n:
                s.rect(bar_x, y + 5, bar_w, bar_h, "lv0", rx=4, title=f"{lv['name']}: {n} programs at L0")
                s.text(bar_x + 12, y + 23, f"L0 · {n} program{'s' * (n != 1)}", cls="on-light", size=12.5, weight=700)
            else:
                s.rect(bar_x, y + 5, bar_w, bar_h, "track", rx=4, title=f"{lv['name']}: no program at the pin yet")
                s.text(bar_x + 12, y + 23, "no program yet", cls="t2", size=12.5, weight=600)
            s.text(bar_x, y + bar_h + 19, left, cls="t3", size=11.5)
            s.text(bar_x + bar_w, y + bar_h + 19, right, cls="t3", size=11.5, anchor="end")
            # Right bar: S0-S5 batch job status for this practice level
            jobs_n = lv.get("jobs") or 0
            has_cap = False
            if lv.get("system"):  # #7065: the level's jobs are measured, so the bar is the record, like any codebase's
                has_cap = s_bar_right(lv["system"], lv["name"])
            elif jobs_n:
                s.rect(
                    r_x,
                    y + 5,
                    r_w,
                    bar_h,
                    "sy0",
                    rx=4,
                    title=f"{lv['name']}: {jobs_n} job{'s' * (jobs_n != 1)} at S0 (jobs inventoried; S1–S5 not measured yet)",
                )
                s.text(
                    r_x + 12, y + 23, f"S0 · {jobs_n} job{'s' * (jobs_n != 1)}", cls="on-light", size=12.5, weight=700
                )
                s.text(
                    r_x + r_w - 12,
                    y + 23,
                    "S1–S5 not measured yet",
                    cls="on-light",
                    size=11.5,
                    weight=600,
                    anchor="end",
                )
            else:
                s.rect(r_x, y + 5, r_w, bar_h, "track", rx=4, title=f"{lv['name']}: no JCL job at the pin")
                s.text(r_x + 12, y + 23, "No JCL jobs", cls="t3", size=12.5)
            s.text(r_x, y + bar_h + (33 if has_cap else 19), built, cls="t3", size=11.5)
            y += 68 if has_cap else 54
    y += 40

    # ---------------------------------------------------------------- results by age of code
    section(
        "Results by age of code",
        "Real codebases mix decades: 1980s programs LINK 1990s ones that call 2010s Db2 code. Each program is dated by "
        f"the features it uses (era_tags.py); {eras.get('none', {}).get('programs', 0)} show no dating clue"
        + "".join(
            f"; {ESTATE_NAMES.get(k, k)}'s {n} are not dated yet (no feature inventory)"
            for k, n in sorted((prog.get("eras_undated") or {}).items())
        )
        + ".",  # fmt: skip
        gap_after=42,
    )
    ew, eh, egap = (W - 2 * PAD - 4 * 14) / 5, 166, 14
    for i, (num_, when, cics, cobol, tells) in enumerate(ERAS):
        x = PAD + i * (ew + egap)
        e = eras.get(num_, {"programs": 0, "l2_plus": 0, "l4_plus": 0})
        s.rect(x, y, ew, eh, "card", rx=10)
        s.text(x + 16, y + 28, f"Era {num_}", cls="t1", size=18, weight=700)
        s.text(x + ew - 16, y + 28, when, cls="t3", size=13, anchor="end")
        s.text(x + 16, y + 50, cics, cls="t1", size=14, weight=600)
        s.text(x + 16, y + 68, cobol, cls="t3", size=13)
        if e["programs"]:
            s.text(x + 16, y + 96, f"{e['programs']} programs", cls="t1", size=15, weight=700)
            for k, (lab, v) in enumerate([("same output (L2+)", e["l2_plus"]), ("every branch (L4+)", e["l4_plus"])]):
                yy = y + 108 + k * 28
                s.rect(x + 16, yy, ew - 32, 7, "track", rx=3)
                s.rect(x + 16, yy, (ew - 32) * v / e["programs"], 7, "lv2" if k == 0 else "lv4", rx=3,
                       title=f"Era {num_}: {v} of {e['programs']} {lab}")  # fmt: skip
                s.text(x + 16, yy + 21, f"{lab}: {v} ({pct(v, e['programs'])})", cls="t2", size=13)
        else:
            s.text(x + 16, y + 96, "None in our codebases", cls="t1", size=15, weight=700)
            s.text(x + 16, y + 118, "refused by name (#5121);", cls="t3", size=13)
            s.text(x + 16, y + 136, "mapped in the Gap Atlas", cls="t3", size=13)
    y += eh + 50

    # ---------------------------------------------------------------- skills: what the translator can do
    rows = caps["rows"]
    counts = {st: sum(1 for r in rows if r["state"] == st) for st in capability_ledger.STATES}
    summary = ", ".join(f"{counts[st]} {capability_ledger.STATE_LABEL[st].lower()}" for st in capability_ledger.STATES
                        if counts[st])  # fmt: skip
    section(
        f"Capabilities: {len(rows)} mainframe areas",
        f"{summary[0].upper() + summary[1:]}. Counted from the code on every run; a bar appears only where IBM "
        "publishes a full list to count against.",
        gap_after=46,
    )
    lx = PAD
    for st in capability_ledger.STATES:
        state_icon(s, lx + 8, y - 4, st)
        s.text(lx + 22, y, capability_ledger.STATE_LABEL[st], cls="t2", size=13.5, weight=600)
        lx += 130
    y += 28
    for group in caps["groups"]:
        s.text(PAD, y + 4, group, cls="t1", size=15, weight=700)
        s.add(f'<line x1="{PAD}" x2="{W - PAD}" y1="{y + 11}" y2="{y + 11}" class="rule"/>')
        y += 32
        for r in (r for r in rows if r["group"] == group):
            state_icon(s, PAD + 8, y - 4, r["state"])
            s.text(PAD + 22, y, capability_ledger.STATE_LABEL[r["state"]], cls="t3", size=13)
            s.text(PAD + 110, y, r["name"], cls="t1", size=14, weight=600)
            bx, bw = W - PAD - 330, 110  # room for the unit after the count ("8 / 13 COND jobs checked")
            # owner 2026-11-21: a long line ran under the bar (JCL on MVS 3.8J): wrap it in the space left of the bar
            have = wrap(r["have"], (bx - 14 if r["of"] else W - PAD) - (PAD + 330), 6.4)
            for k, line in enumerate(have):
                s.text(PAD + 330, y + 17 * k, line, cls="t3", size=13)
            extra = 17 * (len(have) - 1)
            if r["of"]:
                s.rect(bx, y - 10, bw, 10, "track", rx=4)
                s.rect(bx, y - 10, bw * r["done"] / r["of"], 10, "meter", rx=4,
                       title=f"{r['name']}: {r['done']} of {r['of']}")  # fmt: skip
                count = f"{r['done']} / {r['of']}"
                s.text(bx + bw + 10, y, count, cls="t1", size=14, weight=700)
                unit = r["unit"].replace("modelled on both runtimes", "modelled").replace(
                    "modelled; the rest refused by name", "modelled")  # fmt: skip
                units = wrap(unit, (W - PAD) - (bx + bw + 10 + 8.0 * len(count) + 12), 5.9)
                for k, line in enumerate(units):
                    s.text(W - PAD, y + 15 * k, line, cls="t3", size=12.5, anchor="end")
                extra = max(extra, 15 * (len(units) - 1))
            y += extra
            if r["note"]:
                s.text(PAD + 330, y + 17, r["note"], cls="t3", size=12.5)
                y += 17
            if r.get("found"):  # what a fresh estate showed about this row: a gap it exposed, or a test it passed
                s.text(PAD + 330, y + 17, r["found"], cls="hi", size=12.5, weight=600)
                y += 17
            y += 27
        y += 8
    s.text(
        PAD,
        y + 4,
        f"{caps['register']['entries']} named limits in the register; {caps['register']['refused']} of them stop the "
        "run with a named error rather than guess.",
        cls="t2",
        size=13.5,
        weight=600,
    )
    y += 50

    # ---------------------------------------------------------------- how faithful the runtime is
    fams = rules.get("families", {})
    st_all = rules["status"]
    n_rules = rules["rules"]
    section(
        f"Runtime fidelity: {st_all.get('MATCHED', 0)} of {n_rules} rules match IBM",
        "Each rule is one documented COBOL or CICS behaviour, judged against IBM's documentation. "
        f"Measured on z/OS: {rules['measured_on_zos']} of {n_rules} so far (#4702).",
        gap_after=42,
    )
    defs = [
        ("MATCHED", "Matches IBM", "implements IBM's documented rule"),
        ("ASSUMED", "IBM is silent", "our choice, written down by name"),
        ("DIFFERS", "Follows GnuCOBOL", "a known difference from z/OS"),
        ("REFUSED", "Stops the run", "with a named error, never a guess"),
    ]
    dw = (W - 2 * PAD) / 4
    for i, (k, lab, desc) in enumerate(defs):
        x = PAD + i * dw
        s.rect(x, y, 16, 16, f"s{i}", rx=3)
        s.text(x + 24, y + 13, f"{lab}: {st_all.get(k, 0)} ({pct(st_all.get(k, 0), n_rules)})", cls="t1", size=14,
               weight=600)  # fmt: skip
        s.text(x + 24, y + 31, desc, cls="t3", size=13)
    y += 52
    fw = 250
    full = W - 2 * PAD - fw - 90
    maxn = max(sum(v.values()) for v in fams.values()) if fams else 1
    order = sorted(fams.items(), key=lambda kv: -sum(kv[1].values()))  # stable: ties keep the catalogue order
    for name, c in order:
        n = sum(c.values())
        s.text(
            PAD,
            y + 14,
            (f"{FAMILY_NAMES[name]} ({name})" if FAMILY_NAMES.get(name, name).lower() != name.lower() else name),
            cls="t1",
            size=13.5,
            weight=600,
        )
        s.text(PAD + fw - 10, y + 14, n, cls="t3", size=13, anchor="end")
        bw = full * n / maxn
        stacked(s, PAD + fw, y + 3, bw, 15, [c.get(k, 0) for k in STATUSES], [f"s{i}" for i in range(4)],
                [f"{name}: {c.get(k, 0)} {k}" for k in STATUSES], label_min=10_000)  # fmt: skip
        s.text(PAD + fw + bw + 8, y + 14, f"{pct(c.get('MATCHED', 0), n)} match", cls="t3", size=13)
        y += 23
    y += 44

    # ---------------------------------------------------------------- the work behind it
    section(
        "Work done",
        "Issue counts measure activity, not evidence. The Gap Atlas lists mainframe features found but not yet chosen "
        "to build.",
        gap_after=46,
    )
    mlw = (W - 2 * PAD - 30) * 0.62
    mx_name, mbar_x = PAD, PAD + 260
    mbar_w = mlw - 260 - 110
    my = y
    if not ms:
        s.text(mx_name, my + 13, f"Milestones: {NOT_MEASURED} (no issues cache and no token)", cls="t3", size=13.5)
        my += 26 * 4
    for n in MILESTONES:
        mm = ms.get(n)
        if not mm:
            continue
        c, t = mm["closed"], mm["total"]
        s.text(mx_name, my + 13, MS_SHORT.get(n, mm["title"]), cls="t1", size=13.5, weight=500, title=mm["title"])
        s.rect(mbar_x, my + 2, mbar_w, 14, "track", rx=4)
        s.rect(mbar_x, my + 2, mbar_w * c / t if t else 0, 14, "meter", rx=4, title=f"{mm['title']}: {c} of {t} closed")
        s.text(mbar_x + mbar_w + 10, my + 14, f"{pct(c, t)}  ({c}/{t})", cls="t2", size=13)
        my += 27
    ix = PAD + mlw + 30
    iw = W - PAD - ix

    def title_box(term: str, label: str) -> tuple[str, str, str, str]:
        c = (ic or {}).get(term)
        if not c:
            return NOT_MEASURED, "", label, f"issues with {term.upper()} in the title"
        return (
            f"{c['closed']} / {c['total']}",
            pct(c["closed"], c["total"]),
            label,
            f"issues with {term.upper()} in the title",
        )

    boxes = [
        title_box("cics", "CICS issues resolved"),
        title_box("cobol", "COBOL issues resolved"),
        (f"{iss['core']['closed']} / {iss['core']['total']}", "", "core issues closed", f"{iss['core']['open']} still open")
        if measured
        else (NOT_MEASURED, "", "core issues closed", "the core scope"),
        (f"{iss['frontier']['total']}", "", "gaps mapped (Gap Atlas)",
         f"{iss['frontier']['found_last_window']} found in the last {iss['window_days']} days")
        if measured
        else (NOT_MEASURED, "", "gaps mapped (Gap Atlas)", "Gap Atlas"),
    ]  # fmt: skip
    # a box keeps room for its two lines even when the milestone list beside it is empty (no token: "not measured"),
    # and an unmeasured value is a small grey note, never a big number-sized word over the label
    bh = max(52.0, (my - y - 3 * 10) / 4)
    for k, (big, p, lab, sub) in enumerate(boxes):
        by = y + k * (bh + 10)
        s.rect(ix, by, iw, bh, "card", rx=10)
        if big == NOT_MEASURED:
            s.text(ix + 16, by + bh / 2 + 5, big, cls="t3", size=13.5, weight=600)
        else:
            s.text(ix + 16, by + bh / 2 + 3, big, cls="t1", size=22, weight=700)
        if p:
            s.text(ix + iw - 16, by + bh / 2 + 3, p, cls="t2", size=18, weight=600, anchor="end")
        s.text(ix + 150, by + bh / 2 - 6, lab, cls="t1", size=13.5, weight=600)
        s.text(ix + 150, by + bh / 2 + 13, sub, cls="t3", size=12.5)
    y = max(my, y + 4 * bh + 3 * 10) + 26
    s.text(
        PAD,
        y,
        "Sources: progress.json (progress_report.py, which reads cobolrt_rules.json), GitHub milestones and issue search. "
        "Regenerated on every docs run; never hand-edited.",
        cls="t3",
        size=13,
    )
    H = y + PAD - 10

    # House style: dark, always (owner, 2026-11-08). GitHub shows this SVG through an <img>, where a
    # prefers-color-scheme switch follows the viewer's OS rather than GitHub's theme, so there is no light
    # variant to flip to. The surface matches the README films (#0f1117).
    style = f"""
  <style>
    svg {{ font-family: {FONT}; }}
    .bg {{ fill: {SURFACE}; }} .card {{ fill: #1b1e26; }} .track {{ fill: #2c2f38; }}
    .card-hi {{ fill: #1b1e26; stroke: {LADDER_DARK[4]}; stroke-width: 2.5; }} .hi {{ fill: #3ccf98; }}
    .meter {{ fill: #b5b4ad; }}
    .rule {{ stroke: #4a4b55; stroke-width: 1; }} .rule-soft {{ stroke: #2c2f38; stroke-width: 1; }}
    .t1 {{ fill: #f0efec; }} .t2 {{ fill: #dddcd6; }} .t3 {{ fill: #c3c2b7; }}
    .on-dark {{ fill: #ffffff; }} .on-light {{ fill: #0b0b0b; }}
    {"".join(f".lv{i} {{ fill: {c}; }} " for i, c in enumerate(LADDER_DARK))}
    {"".join(f".s{i} {{ fill: {c}; }} " for i, c in enumerate(STATUS_DARK))}
    {"".join(f".sy{i} {{ fill: {c}; }} " for i, c in enumerate(SY_DARK))}
    .st-good {{ fill: #3ccf98; }} .st-warn {{ fill: none; stroke: #c98500; stroke-width: 2; }}
    .st-warn-fill {{ fill: #c98500; }} .st-none {{ fill: none; stroke: #8a8984; stroke-width: 2; }}
    .slot {{ fill: none; stroke: #3a3d47; stroke-width: 1.5; stroke-dasharray: 5 5; }}
    .ln2 {{ fill: none; stroke: {LADDER_DARK[2]}; stroke-width: 2.5; stroke-linejoin: round; }}
    .ln1 {{ fill: none; stroke: {LADDER_DARK[1]}; stroke-width: 2.5; stroke-dasharray: 6 4; }}
  </style>"""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H:.0f}" width="{W}" height="{H:.0f}" '
        f'role="img" aria-labelledby="ttl"><title id="ttl">COBOL to Java: where we stand</title>{style}'
        f'<rect class="bg" width="{W}" height="{H:.0f}" rx="16"/>' + "".join(s.parts) + "</svg>"
    )


def render_page() -> str:
    import progress_report  # tests/tools/progress_report.py

    return render(progress_report.gather()) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    text = render_page()
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
