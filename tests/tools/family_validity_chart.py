#!/usr/bin/env python3
"""
family_validity_chart.py -- how much of the keyword-family signals is checked, and how well (#8863).

The counterpart of tri_comparison_chart.svg (function finding) and graph_coverage_chart.svg (call graph) for the keyword families. Two figures
from one baseline, because one picture cannot honestly carry both "how much is checked" and "how well":

  (Neither is committed: tests/tools/generated_docs.py renders them from the baseline and generated-docs.yml publishes them to the
  `generated` branch; the README points there.)
  docs/self_scan/family_validity_chart.svg    the README figure: a coverage bar, a table of every parser-measured cell with the score PRINTED in it,
                                              and the key to the decoy ladder. Few numbers, readable at README width, no hover needed.
  docs/self_scan/family_validity_matrix.svg   the maintainer matrix: every language the engine parses against every family with a written contract
                                              (signal_contracts.py), 73 x 71 cells, with hover tooltips. The detail behind the summary.

WHAT THE NUMBERS ARE
    Parser-measured cell: the family's count in each function against a parser's reading of the same functions (family_oracle.py, family_oracle_ts.py).
    Recall = of the functions where the parser sees the construct, the share where the family fired. Precision = of the functions where the family fired,
    the share where the parser sees the construct. The cell shows the LOWER of the two, in per cent, and a letter says which: R (it misses constructs) or
    P (it fires where there is none). A one-sided cell (the family never fires, or the parser never sees the construct) counts as 0.
    The parser's reading is our interpretation of the family's written contract: a measured agreement on one corpus, not ground truth.

    Decoy test (no parser): the family's keyword planted in a comment and in a string literal, in each language's own syntax, only where the bare keyword
    fires as code (a positive control). Comments should be ignored (they are); a string literal is masked by default in python, the brace-sliced languages and the 38 languages with their own shield (2026-11-29 / 11-30) and still counted elsewhere (#2535).
    A decoy test is not a measurement of the family, so it carries no score colour: every decoy cell is the one grey, the detail is in the hover. A stricter
    tier gets a grade in DECOY_TIERS (0 = grey, 1 = as thorough as a parser) and tints toward the parser blue, so colour grows with thoroughness.

    Planted-construct test (SOP-004, no parser): known constructs planted in several forms among fake-outs, run through the real pipeline and scored recall /
    precision / lower-of-the-two like a parser cell (baseline section `planted`). More rigorous than a decoy test, less than a parser: light green cells,
    score printed, ranked ahead of the blind-set and decoy cells.

    Blind set (SOP-003, no parser): forms and lookalikes written by a model that never saw the rules, scored once after the rules were frozen. Violet cells;
    the rows come from the keyword-depth ledger. Italic: only the family's total was kept.

    ONE result per cell (owner ruling 2026-12-29), the first it has: parser, SOP-005, SOP-004, SOP-003, SOP-002, then the SOP-007 prediction. Only an SOP-002
    cell can carry a second mark, the SOP-007 one. The matrix lists every result on hover.

    Predicted rating (SOP-007): a thin x (likely bad) or check mark (likely good) on a cell with no parser, planted, blind or model result. It is a statistical
    estimate made to rank work: no test of the cell was run, it has no fill of its own and it is not counted as tested.

    Score bins are fixed here, before the data is read again, and are not tuned to it: under 50%, 50-79%, 80-89%, 90-97%, 98-100%.

USAGE
    python tests/tools/family_validity_chart.py                 # markdown summary to stdout
    python tests/tools/family_validity_chart.py --write         # both SVGs, for reading locally (git-ignored)
    python tests/tools/family_validity_chart.py --history PATH  # append per-language rows to a history CSV
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import shutil
import statistics
import subprocess
import sys
from dataclasses import dataclass
from html import escape
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the shared hover-card module sits beside this file
import chart_scale  # noqa: E402
import predicted_marks  # noqa: E402
from svg_hover_cards import Card, HoverLayer  # noqa: E402

BASELINE = REPO_ROOT / "tests" / "family_validity_baseline.json"
CHART_PATH = REPO_ROOT / "docs" / "self_scan" / "family_validity_chart.svg"
MATRIX_PATH = REPO_ROOT / "docs" / "self_scan" / "family_validity_matrix.svg"
NOT_CODE = frozenset(
    {"csv", "json", "markdown", "pbtxt", "plaintext", "xml"}
)  # data or prose: no keyword families to measure
SMALL_N = 10  # fewer oracle functions than this: a cell is too thin to quote

# Score bins, fixed in advance: (upper edge, fill). One blue hue, dark to bright on the dark surface; the only accent colour is the red that flags failure.
BIN_EDGES = (0.50, 0.80, 0.90, 0.98)
BIN_FILLS = ("#3b1d1d", "#1f3b5c", "#2f6aa8", "#4f9be8", "#a9d1ff")
BIN_LABELS = ("under 50%", "50-79%", "80-89%", "90-97%", "98-100%")
FAIL = "#e5534b"
NEUTRAL = "#8b949e"
TRACK = "#30363d"
PARSER_BLUE = "#4f9be8"

CELL, GAP = 11, 1
PITCH = CELL + GAP
# The decoy-test ladder (owner ruling 2026-11-27): only a parser measures a family, so only parser cells carry the score colours. A decoy test plants a keyword
# in a comment and a string and says the lexer handles it; it does not say the family finds the construct. Every decoy tier is drawn in the one grey (the
# README figure's "decoy test only" grey), and the finer detail (which gates passed, which leaked) stays in the tooltip, not in the colour. A stricter tier is
# given a GRADE from 0 (grey) to 1 (as thorough as a parser: the score colours); its cells tint from the grey toward the parser blue in proportion, so the
# chart grows colour as the tests approach a parser's thoroughness. SOP-001 (first-pass, one trigger per cell) and SOP-002 (spec-grade, every comment form,
# every branch) are both grade 0 today: neither is closer to a parser than a keyword in a comment. A later tier that earns a grade is registered here; SOP-004 rows carry a score and live in the baseline's `planted` section instead.
DECOY_GREY = NEUTRAL
# SOP-004 (planted-construct test, docs/agents/planted-test-protocol.md; owner ruling 2026-11-29): known constructs planted in several forms among fake-outs,
# run through the real pipeline and scored recall / precision / lower-of-the-two like a parser cell. It is more rigorous than a decoy test (SOP-002) and
# less than a parser, so its cells are light green: ahead of the decoy grey, behind the parser blue. Its rows live in the baseline's `planted` section,
# not in DECOY_TIERS, because they carry a score.
PLANTED_GREEN = "#8fd694"
# SOP-005 (model-judged hit audit, docs/agents/model-judged-hit-audit-protocol.md): a local model judges lines the engine really counted in real code. It
# measures false alarms only (never misses); it is shown ahead of every result but a parser score (owner ruling 2026-12-29). A cell with MODEL_MIN_N judged lines and its
# language's own audit is amber; anything thinner is a grey outline, shown so the data can be read but not quoted. The number is followed by "m".
MODEL_AMBER = "#d9a05b"
# SOP-003 (blind set, docs/agents/blind-set-protocol.md): forms another model wrote without seeing the rules, sealed until the rules were frozen, scored once.
# The number is the lower of forms found and precision, on that first look. Rows come from the keyword-depth ledger, not from the baseline.
BLIND_VIOLET = "#b9a3e3"
MODEL_MIN_N = 30
DECOY_TIERS: dict[str, tuple[str, float]] = {
    "SOP-001-v1": ("first-pass", 0.0),
    "SOP-002-v1": ("spec-grade", 0.0),
}

# Matrix states, kept visibly apart: dark = not tested yet; grey = decoy test only (a tier's tint, see DECOY_TIERS); dotted = tested by a parser but the
# construct never occurs; the blue bins are the parser scores.
MATRIX_COLOR = {
    "na": "#12141a",
    "untested": "#2b2f3a",
    "decoy": DECOY_GREY,
    "empty": "#3b3f4a",
}


def _blend(a: str, b: str, t: float) -> str:
    """`a` blended toward `b` by `t` in [0, 1], as #rrggbb."""
    t = max(0.0, min(1.0, t))
    ca, cb = (tuple(int(h[i : i + 2], 16) for i in (1, 3, 5)) for h in (a, b))
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb, strict=True))


def decoy_tier(dec: dict) -> tuple[str, float]:
    """(label, grade) of a decoy row's protocol; a protocol not registered in DECOY_TIERS is a first-pass grade 0."""
    return DECOY_TIERS.get(dec.get("protocol", ""), ("untiered", 0.0))


def decoy_gate_pct(dec: dict) -> int | None:
    """Percent of the decoy test's gates that passed (comment forms, word boundary, string then comment); None when no gate ran."""
    run = [dec[key] for key, _ in _GATES if dec.get(key) is not None]
    return round(100 * sum(g == "pass" for g in run) / len(run)) if run else None


def _quotable(dec: dict) -> bool:
    """A decoy cell the README figure draws: only the spec-grade tier (SOP-002) and up; the first-pass tier is too light to quote."""
    return decoy_tier(dec)[0] not in ("first-pass", "untiered") and decoy_gate_pct(dec) is not None


def decoy_fill(dec: dict) -> str:
    """The cell colour of a decoy-only cell: the grey for grade 0, tinting toward the parser blue as the tier's grade rises."""
    return _blend(DECOY_GREY, PARSER_BLUE, decoy_tier(dec)[1])


@dataclass(frozen=True)
class Family:
    key: str
    phase: str
    status: str  # the contract's own status: stated / declared / draft


def engine_grid() -> tuple[list[Family], list[str], dict[str, set[str]]]:
    """(families by phase, languages, {language: families it has a rule for}) read from the engine's own registry."""
    from gitgalaxy.standards import signal_contracts as sc
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    families = [Family(k, c.phase, c.status) for ph in sc.PHASE_ORDER for k, c in sc.CONTRACTS.items() if c.phase == ph]
    languages = sorted(set(LANGUAGE_DEFINITIONS) - NOT_CODE)
    defined: dict[str, set[str]] = {}
    for lang in languages:
        rules = LANGUAGE_DEFINITIONS[lang].get("rules", {}) or {}
        defined[lang] = {k for k, v in rules.items() if v is not None and getattr(v, "pattern", "x") != ""}
    return families, languages, defined


def load_baseline(path: Path = BASELINE) -> dict[str, dict[str, dict]]:
    return json.loads(path.read_text(encoding="utf-8")).get("cells", {}) if path.exists() else {}


def load_decoys(path: Path = BASELINE) -> dict[str, dict[str, dict]]:
    """{language: {family: {comment: pass|leak, string_counts: bool|None, keyword, corpus}}} from the baseline's `decoys` section."""
    return json.loads(path.read_text(encoding="utf-8")).get("decoys", {}) if path.exists() else {}


def load_planted(path: Path = BASELINE) -> dict[str, dict[str, dict]]:
    """{language: {family: {score, side, recall, precision, n_plants, n_fakeouts, ...}}} from the baseline's `planted` section (SOP-004)."""
    return json.loads(path.read_text(encoding="utf-8")).get("planted", {}) if path.exists() else {}


def _planted_tip(lang: str, rule: str, row: dict) -> str:
    r = "-" if row.get("recall") is None else f"{row['recall']:.2f}"
    pr = "-" if row.get("precision") is None else f"{row['precision']:.2f}"
    return (
        f"{lang} / {rule}: planted-construct test (SOP-004): recall {r}, precision {pr}, score {round(100 * row['score'])}% (weaker side {row['side']}); "
        f"{row['n_plants']} planted constructs and {row['n_fakeouts']} fake-outs; no parser result"
    )


def cell_score(cell: dict) -> float | None:
    """The lower of recall and precision; None when the oracle saw nothing to score. A family that never fires where the oracle sees the
    construct scores 0, and one that fires where the oracle sees nothing scores 0."""
    if cell["status"] == "no-instances":
        return None
    r, p = cell.get("recall"), cell.get("precision")
    if r is None and p is None:
        return None
    return min(r, p) if r is not None and p is not None else 0.0


def cell_side(cell: dict) -> str:
    """Which side is the weaker: R (recall: it misses constructs) or P (precision: it fires where there is none)."""
    r, p = cell.get("recall"), cell.get("precision")
    if r is None:
        return "P"
    if p is None:
        return "R"
    return "R" if r < p else "P"


def score_bin(score: float) -> int:
    """0..4 into BIN_FILLS: under 50%, 50-79%, 80-89%, 90-97%, 98-100%."""
    return sum(score >= edge for edge in BIN_EDGES)


def load_model(path: Path = BASELINE) -> dict[str, dict[str, dict]]:
    """{language: {family: {n, real, corrected_precision, range95, audit, ...}}} from the baseline's `model_judged` section (SOP-005)."""
    return json.loads(path.read_text(encoding="utf-8")).get("model_judged", {}) if path.exists() else {}


def load_predicted() -> dict[str, dict[str, tuple[str, float]]]:
    """{language: {family: (rating, chance)}}: the SOP-007 ratings the charts draw, from the keyword-depth ledger."""
    from tests.tools import keyword_depth_ledger as kdl

    return kdl.shown_ratings(kdl.load_predictions())


def _predicted_caveats() -> tuple[str, str]:
    from tests.tools import keyword_depth_ledger as kdl

    return predicted_marks.caveats(kdl.load_predictions())


def load_blind() -> dict[str, dict[str, dict]]:
    """{language: {family: {counts, found, total, date, writer}}}: each cell's SOP-003 first look, from the keyword-depth ledger.
    `counts` is None where the round kept only the family's total; `found` / `total` are then the family's."""
    from tests.tools import keyword_depth_ledger as kdl

    out: dict[str, dict[str, dict]] = {}
    for path in sorted(kdl.LEDGER.glob("*.json")):
        ledger = json.loads(path.read_text(encoding="utf-8"))
        for lang in {la for row in ledger.get("rounds", ()) for la in (*row.get("cells", ()), *row.get("langs", ()))}:
            if look := kdl.cell_look(ledger, lang):
                row, counts = look["round"], look["counts"]
                found, total = counts[:2] if counts else (row["found"], row["total"])
                out.setdefault(lang, {})[ledger["family"]] = {
                    "counts": counts, "found": found, "total": total, "date": row["date"], "writer": row["writer"],
                }  # fmt: skip
    return out


def blind_score(row: dict) -> float:
    """The lower of recall (forms found) and precision (hits that were forms), like every other scored tier; 0 when nothing was found."""
    if not row["found"]:
        return 0.0
    false = row["counts"][2] if row["counts"] else 0
    return min(row["found"] / row["total"], row["found"] / (row["found"] + false))


def _blind_tip(lang: str, rule: str, row: dict) -> str:
    who = f"cases by {row['writer']}, first look {row['date']}"
    if row["counts"] is None:
        return (
            f"{lang} / {rule}: blind set (SOP-003): only the family's total was kept, {row['found']} of {row['total']} forms "
            f"found over all its languages; {who}"
        )
    _f, _t, false, fakes = row["counts"]
    return (
        f"{lang} / {rule}: blind set (SOP-003): {row['found']} of {row['total']} forms found, {false} of {fakes} lookalikes counted, "
        f"score {round(100 * blind_score(row))}%; {who}"
    )


def model_quotable(row: dict) -> bool:
    return row["n"] >= MODEL_MIN_N and row.get("audit") == "language"


def model_pct(row: dict) -> int:
    """Percent of counted lines that are right: audit-corrected when quotable, else the plain share the model judged right."""
    return round(100 * (row["corrected_precision"] if model_quotable(row) else row["real"] / row["n"]))


def _model_tip(lang: str, rule: str, row: dict) -> str:
    lo, hi = (round(100 * v) for v in row["range95"])
    thin = "" if model_quotable(row) else "; indicative only (under 30 lines or no audit of this language)"
    checked = f"; checked on engine {row['checked_on']}" if row.get("checked_on") else ""
    return (
        f"{lang} / {rule}: model-judged audit (SOP-005): {row['real']} of {row['n']} sampled lines (one per file) right "
        f"(95% range on that share {lo}-{hi}%), "
        f"{round(100 * row['corrected_precision'])}% after the audit correction; false alarms only, misses not measured{thin}{checked}"
    )


def _model_box(
    p: list[str], x: float, y: float, w: float, h: float, row: dict, tip: str, text_y: float, small: bool
) -> None:
    """One SOP-005 mark: amber when quotable, otherwise a grey outline."""
    if model_quotable(row):
        style, cls = f'fill="{MODEL_AMBER}"', "plantd" if small else "numd"
    else:
        style, cls = (
            f'fill="#0f1117" stroke="{NEUTRAL}" stroke-width="1"',
            "modelt",
        )  # opaque: readable on a bright parser cell
    p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" {style}><title>{escape(tip)}</title></rect>')
    text = f"{model_pct(row)}m" if model_quotable(row) else f"{row['real']}/{row['n']}"
    p.append(f'<text class="{cls}" x="{x + w / 2}" y="{text_y}">{text}</text>')


def cell_state(
    lang: str,
    rule: str,
    defined: dict[str, set[str]],
    cells: dict,
    decoys: dict | None = None,
    planted: dict | None = None,
    model: dict | None = None,
    blind: dict | None = None,
) -> tuple[str, dict | None]:
    """The ONE result a cell shows (owner ruling 2026-12-29), the first of these it has: a parser score ("scored"), a model-judged audit
    (SOP-005, "model"), a planted test (SOP-004, "planted"), a blind set (SOP-003, "blind"), a decoy test (SOP-002, "decoy"). Then "empty" (a parser
    ran and never saw the construct, and nothing else was tried), "untested" and "na". The cell comes with "scored" and "empty"."""
    cell = cells.get(lang, {}).get(rule)
    if cell is not None and cell_score(cell) is not None:
        return "scored", cell
    for state, rows in (("model", model), ("planted", planted), ("blind", blind), ("decoy", decoys)):
        if rule in (rows or {}).get(lang, {}):
            return state, None
    if cell is not None:
        return "empty", cell
    return ("untested" if rule in defined.get(lang, set()) else "na"), None


def tested_as(state: str, lang: str, rule: str, decoys: dict, planted: dict, model: dict, blind: dict) -> str:
    """How a shown state is COUNTED: a thin SOP-005 result is shown but is no test, so the cell counts under the next result it has."""
    if state != "model" or model_quotable(model[lang][rule]):
        return state
    return next(
        (n for n, rows in (("planted", planted), ("blind", blind), ("decoy", decoys)) if rule in rows.get(lang, {})),
        "untested",
    )


def summary(
    families: list[Family],
    languages: list[str],
    defined: dict[str, set[str]],
    cells: dict,
    decoys: dict | None = None,
    planted: dict | None = None,
    model: dict | None = None,
    blind: dict | None = None,
) -> dict:
    decoys, planted, model, blind = decoys or {}, planted or {}, model or {}, blind or {}
    counts = dict.fromkeys(("scored", "empty", "untested", "na", "decoy", "planted", "model", "blind"), 0)
    deep = 0  # decoy-only cells whose test is spec-grade: the README figure counts a first-pass decoy as not tested
    scored_langs: set[str] = set()
    scored_fams: set[str] = set()
    for lang in languages:
        for fam in families:
            shown = cell_state(lang, fam.key, defined, cells, decoys, planted, model, blind)[0]
            state = tested_as(shown, lang, fam.key, decoys, planted, model, blind)
            counts[state] += 1
            deep += state == "decoy" and _quotable(decoys[lang][fam.key])
            if state == "scored":
                scored_langs.add(lang)
                scored_fams.add(fam.key)
    tested = sum(counts[k] for k in ("scored", "model", "planted", "blind", "decoy"))
    defined_n = sum(counts.values()) - counts["na"]
    return {
        **counts,
        "defined": defined_n,
        "decoy_only": counts["decoy"],
        "decoy_deep": deep,
        "planted_only": counts["planted"],
        "model_only": counts["model"],
        "blind_only": counts["blind"],
        "indicative": sum(not model_quotable(row) for fams in model.values() for row in fams.values()),
        "tested": tested,
        "untested_any": defined_n - tested,
        "languages": len(languages),
        "families": len(families),
        "scored_languages": len(scored_langs),
        "scored_families": len(scored_fams),
    }


def decoy_totals(decoys: dict) -> dict:
    cells = [d for fams in decoys.values() for d in fams.values()]
    strings = [d for d in cells if d["string_counts"] is not None]
    return {
        "comment_total": len(cells),
        "comment_ignored": sum(d["comment"] == "pass" for d in cells),
        "string_total": len(strings),
        "string_counted": sum(bool(d["string_counts"]) for d in strings),
    }


def _order(
    languages: list[str], families: list[Family], defined: dict[str, set[str]], cells: dict, decoys: dict | None = None
) -> list[str]:
    """Parser-scored languages first (most scored cells first), then the rest alphabetically."""
    n = {
        lang: sum(cell_state(lang, f.key, defined, cells, decoys)[0] == "scored" for f in families)
        for lang in languages
    }
    return sorted(languages, key=lambda lang: (-n[lang], lang))


_STYLE = """<style>
  .surface { fill: #0f1117; }  /* house style: dark, matching the other charts */
  .title { font-size: 16px; font-weight: 600; fill: #f0efec; }
  .subtitle { font-size: 12px; fill: #c3c2b7; }
  .h { font-size: 12px; font-weight: 700; fill: #f0efec; }
  .legend { font-size: 10.5px; fill: #f0efec; }
  .lang { font-size: 11px; font-weight: 600; fill: #f0efec; }
  .fam { font-size: 10.5px; fill: #c3c2b7; }
  .num { font-size: 11px; font-weight: 700; fill: #f0efec; text-anchor: middle; }
  .numd { font-size: 11px; font-weight: 700; fill: #0f1117; text-anchor: middle; }
  .thin { font-size: 11px; font-style: italic; fill: #8b949e; text-anchor: middle; }
  .side { font-size: 7px; font-weight: 700; fill: #c9d1d9; opacity: 0.85; }
  .plantd { font-size: 9px; font-weight: 700; fill: #0f1117; text-anchor: middle; }
  .sided { font-size: 7px; font-weight: 700; fill: #0f1117; opacity: 0.8; }
  .modelt { font-size: 8px; font-weight: 700; font-style: italic; fill: #c9d1d9; text-anchor: middle; }
  .dim { font-size: 11px; fill: #56606f; text-anchor: middle; }
  .note { font-size: 10px; fill: #c3c2b7; }
  .big { font-size: 11px; font-weight: 600; fill: #f0efec; }
  .phase { font-size: 10px; font-weight: 700; fill: #f0efec; }
  .lang9 { font-size: 9px; fill: #c3c2b7; }
  .u { fill: #3b3f4a; }
</style>"""


# Which test a cell shows, as a symbol: color is only ever the score.
TEST_SYMBOL = {"scored": "\u25cf", "model": "\u25c6", "planted": "\u25b2", "blind": "\u25a0", "decoy": "\u25cb"}


def _cell(p: list[str], x: float, y: float, w: float, h: float, state: str, pct: int, text: str, tip: str, italic: bool = False) -> None:
    """One scored cell: the score's color, the number, and under it the symbol of the test."""
    ink, style = chart_scale.ink(pct), ' font-style="italic"' if italic else ""
    title = f"<title>{escape(tip)}</title>" if tip else ""
    p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{chart_scale.fill(pct)}">{title}</rect>')
    p.append(f'<text x="{x + w / 2}" y="{y + 13}" font-size="11" font-weight="700" text-anchor="middle" fill="{ink}"{style}>{text}</text>')
    p.append(f'<text x="{x + w / 2}" y="{y + h - 4}" font-size="8" text-anchor="middle" fill="{ink}">{TEST_SYMBOL[state]}</text>')


def _svg_open(width: int, height: int) -> list[str]:
    return [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            'font-family="system-ui, -apple-system, Segoe UI, sans-serif">'
        ),
        _STYLE,
        f'<rect class="surface" x="0" y="0" width="{width}" height="{height}"/>',
    ]


def _fmt_int(n: int) -> str:
    return f"{n:,}"


def render_summary_svg(
    families: list[Family],
    languages: list[str],
    defined: dict[str, set[str]],
    cells: dict,
    decoys: dict | None = None,
    planted: dict | None = None,
    model: dict | None = None,
    predicted: dict | None = None,
    blind: dict | None = None,
) -> str:
    """The README figure: coverage bar, the table of measured cells with scores printed in them (parser blue, then SOP-004 light green), and the rigor key."""
    decoys = decoys or {}
    planted = planted or {}
    model = model or {}
    predicted = predicted or {}
    blind = blind or {}
    s = summary(families, languages, defined, cells, decoys, planted, model, blind)
    # this figure draws only the spec-grade decoy cells; a first-pass (SOP-001) cell is counted with "not tested yet"
    s["decoy_only"], s["untested_any"] = s["decoy_deep"], s["untested_any"] + s["decoy_only"] - s["decoy_deep"]
    langs = [
        lang
        for lang in _order(languages, families, defined, cells)
        if any(cell_state(lang, f.key, defined, cells)[0] == "scored" for f in families)
    ]
    # the languages with only planted-construct (SOP-004) or decoy tests follow the parser languages, as narrow columns: planted first, then most decoy cells
    decoy_langs = sorted(
        (
            lang
            for lang in languages
            if lang not in langs
            and (
                planted.get(lang)
                or model.get(lang)
                or blind.get(lang)
                or any(map(_quotable, decoys.get(lang, {}).values()))
            )
        ),
        key=lambda lang: (
            -len(planted.get(lang, {})),
            -len(model.get(lang, {})),
            -len(blind.get(lang, {})),
            -sum(map(_quotable, decoys.get(lang, {}).values())),
            lang,
        ),
    )
    n_parser = len(langs)
    langs = langs + decoy_langs
    rows = []
    for fam in families:
        got = {lang: cell_state(lang, fam.key, defined, cells, decoys, planted, model, blind) for lang in langs}
        states = {st for st, _ in got.values()}
        scored = [cell_score(c) or 0.0 for st, c in got.values() if st == "scored" and c is not None]
        deep = any(st == "decoy" and _quotable(decoys[lang][fam.key]) for lang, (st, _) in got.items())
        # rows with a parser score first, best median first; then by the best result the row has
        rank = {"model": -0.25, "planted": -0.5, "blind": -0.75}
        if scored or deep or states & rank.keys():
            med = statistics.median(scored) if scored else max((rank[st] for st in states & rank.keys()), default=-1.0)
            rows.append((med, fam, got))
    rows.sort(key=lambda r: (-r[0], r[1].key))  # best first: what holds up at the top, the problems at the bottom

    left, label_w, cw, ch, cgap = 16, 188, 40, 18, 2
    # one result per cell; only a decoy cell can carry a second mark, the SOP-007 prediction, and then the rows are taller
    if any(
        st == "decoy" and _quotable(decoys[lang][fam.key]) and fam.key in predicted.get(lang, {})
        for _m, fam, got in rows
        for lang, (st, _c) in got.items()
    ):
        ch = 28
    gx = left + label_w
    narrow = 22
    colw = [cw if i < n_parser else narrow for i in range(len(langs))]
    colx = [gx + sum(w + cgap for w in colw[:i]) for i in range(len(langs))]
    table_w = sum(w + cgap for w in colw)
    width = max(gx + table_w + 16, 880)  # about the width GitHub shows a README image at: the text must stay readable
    top_a = 200
    height = top_a + (ch + cgap) * len(rows) + 276 + PREDICTED_KEY_H
    p = _svg_open(width, height)
    model_said = f"{_fmt_int(s['model_only'])} model-judged only (SOP-005), " if s["model_only"] else ""
    p.append(f'<text class="title" x="{left}" y="24">Keyword families: how much is checked, and how well</text>')
    p.append(
        f'<text class="subtitle" x="{left}" y="43">{_fmt_int(s["defined"])} rules defined: {s["scored"]} measured against a parser '
        f"({s['scored_languages']} languages), {_fmt_int(s['planted_only'])} planted test (SOP-004), {model_said}{_fmt_int(s['blind_only'])} blind set (SOP-003), {_fmt_int(s['decoy_only'])} decoy test only (SOP-002), "
        f"{_fmt_int(s['untested_any'])} untested or first-pass.</text>"
    )
    # every rule by its best score, worst to best
    tally = [0, 0, 0, 0]
    for lang in languages:
        for fam in families:
            shown, cell = cell_state(lang, fam.key, defined, cells, decoys, planted, model, blind)
            how = tested_as(shown, lang, fam.key, decoys, planted, model, blind)
            if how == "scored" and cell is not None:
                got_pct = 100 * (cell_score(cell) or 0.0)
            elif how == "model":
                got_pct = model_pct(model[lang][fam.key])
            elif how == "planted":
                got_pct = 100 * planted[lang][fam.key]["score"]
            elif how == "blind":
                got_pct = 100 * blind_score(blind[lang][fam.key])
            else:
                continue
            tally[chart_scale.level(round(got_pct))] += 1
    bar_x, bar_y, bar_w, bar_h = left, 56, width - left * 2, 16
    parts = (
        (s["untested_any"], chart_scale.UNTESTED, "not tested yet"),
        (s["decoy_only"], chart_scale.NO_SCORE, "decoy test only, no score"),
        *((n, color, label) for n, (color, label) in zip(tally, chart_scale.SCALE, strict=True)),
    )
    total = max(sum(n for n, _, _ in parts), 1)
    x, lx = float(bar_x), bar_x
    for n, color, label in parts:
        w = bar_w * n / total
        p.append(f'<rect x="{x:.1f}" y="{bar_y}" width="{max(w - 2, 0.5):.1f}" height="{bar_h}" fill="{color}"/>')
        x += w
        p.append(f'<rect x="{lx}" y="{bar_y + 24}" width="9" height="9" fill="{color}"/>')
        text = f"{_fmt_int(n)} {label}"
        p.append(f'<text class="legend" x="{lx + 14}" y="{bar_y + 32}">{escape(text)}</text>')
        lx += 22 + int(len(text) * 5.6)
    # panel A: parser table, language names rotated so 15+ columns stay narrow
    p.append(
        f'<text class="h" x="{left}" y="{top_a - 80}">Color = score. Symbol = test: \u25cf parser, \u25c6 model-judged, \u25b2 planted, \u25a0 blind set, \u25cb decoy only (gray: no score). Thin x / check = prediction, no test</text>'
    )
    for i, lang in enumerate(langs):
        cx = colx[i] + colw[i] / 2 + 4
        p.append(
            f'<text class="{"lang" if i < n_parser else "lang9"}" transform="translate({cx:.0f},{top_a - 8}) rotate(-90)">{escape(lang)}</text>'
        )
    y = top_a
    for _med, fam, got in rows:
        label = fam.key + (" (draft)" if fam.status == "draft" else "")
        p.append(f'<text class="fam" x="{left}" y="{y + 13}">{escape(label)}</text>')
        for i, lang in enumerate(langs):
            x0, cw = colx[i], colw[i]
            state, cell = got[lang]
            if state == "scored" and cell is not None:
                sc_ = cell_score(cell) or 0.0
                pct = round(sc_ * 100)
                if cell["n_oracle"] < SMALL_N:
                    p.append(
                        f'<rect x="{x0}" y="{y}" width="{cw}" height="{ch}" fill="none" stroke="{NEUTRAL}" stroke-width="1" stroke-dasharray="3 2"/>'
                    )
                    p.append(f'<text class="thin" x="{x0 + cw / 2}" y="{y + 13}">{pct}</text>')
                    continue
                dagger = "" if cell["pinned"] else "\u2020"
                _cell(p, x0, y, cw, ch, state, pct, f"{pct}{dagger}", "")
                p.append(f'<text x="{x0 + 3}" y="{y + 8}" font-size="7" font-weight="700" fill="{chart_scale.ink(pct)}">{cell_side(cell)}</text>')
            elif state == "planted":
                row = planted[lang][fam.key]
                pct = round(row["score"] * 100)
                _cell(p, x0, y, cw, ch, state, pct, str(pct), _planted_tip(lang, fam.key, row))
            elif state == "blind":
                row = blind[lang][fam.key]
                pct = round(100 * blind_score(row))
                _cell(p, x0, y, cw, ch, state, pct, str(pct), _blind_tip(lang, fam.key, row), italic=not row["counts"])
            elif state == "model":
                row = model[lang][fam.key]
                _model_box(p, x0 + 0.5, y + 0.5, cw - 1, ch - 1, row, _model_tip(lang, fam.key, row), y + 13, cw < 30)
            elif state == "empty":
                p.append(f'<text class="dim" x="{x0 + cw / 2}" y="{y + 13}">\N{EN DASH}</text>')
            elif state == "decoy" and _quotable(decoys[lang][fam.key]):
                dec = decoys[lang][fam.key]
                p.append(
                    f'<rect x="{x0}" y="{y}" width="{cw}" height="{ch}" fill="{chart_scale.NO_SCORE}" fill-opacity="0.55"><title>{escape(_decoy_tip(lang, fam.key, dec))}</title></rect>'
                )
                p.append(
                    f'<text class="{"numd" if cw >= 22 else "sided"}" x="{x0 + cw / 2}" y="{y + 13}">{decoy_gate_pct(dec)}</text>'
                )
                if rating := predicted.get(lang, {}).get(fam.key):
                    # under the number; this grey is half transparent, so it takes the light ink
                    p.append(predicted_marks.mark(x0 + (cw - 11) / 2, y + ch - 12, 11, rating[0]))
            elif state in ("untested", "decoy") and (rating := predicted.get(lang, {}).get(fam.key)):
                p.append(f"<g><title>{escape(f'{lang} / {fam.key}: {predicted_marks.tip(*rating)}')}</title>")
                p.append(f'<rect x="{x0}" y="{y}" width="{cw}" height="{ch}" fill="{MATRIX_COLOR["untested"]}"/>')
                p.append(predicted_marks.mark(x0 + (cw - 14) / 2, y + (ch - 14) / 2, 14, rating[0]) + "</g>")
            elif (
                state in ("untested", "decoy") and i < n_parser
            ):  # a tier-1 decoy cell is drawn like not tested: too light to quote
                p.append(f'<text class="dim" x="{x0 + cw / 2}" y="{y + 13}">\N{MIDDLE DOT}</text>')
        y += ch + cgap
    ya = y + 12
    key_lines = (
        "R = the family misses constructs the parser sees; P = it fires where the parser sees none. \u2020 corpus not pinned (exploratory).",
        f"Dashed grey italic: under {SMALL_N} functions. \N{MIDDLE DOT} not tested yet. \N{EN DASH} tested, construct never occurs. Rows best first.",
        "Gray cell with a number = a decoy test only (SOP-002): the number is the % of its checks passed, not a score.",
        "\u25a0 Blind set: the lower of forms found and precision, on the one look at a sealed set. Italic = only the family's total was kept.",
        "One result per cell, the first of: parser, SOP-005, SOP-004, SOP-003, SOP-002. The full matrix lists every result. Narrow columns at the right: languages with no parser score.",
        "SOP-005: sampled lines of real code (one per file) a model judged. False alarms only, misses not measured.",
        f"  Grey outline, right/judged: indicative, not quoted, not counted as tested ({s['indicative']} cells). \u25c6 = 30+ lines and language audited.",
        "Dark = not tested, or only a first-pass decoy test (SOP-001), which is too light to quote.",
        "Draft = the family's contract is a draft.",
    )
    for k, line in enumerate(key_lines):
        p.append(f'<text class="note" x="{left}" y="{ya + k * 13}">{escape(line)}</text>')
    p.extend(chart_scale.legend(left, ya + len(key_lines) * 13 + 2, "legend"))
    # the decoy ladder, then the footnotes: only the parser cells above carry score colours (owner ruling 2026-11-27)
    ladder_y = ya + len(key_lines) * 13 + 15
    _test_key(p, left, ladder_y + 4)
    ladder_y += PREDICTED_KEY_H
    for i, line in enumerate(
        (
            "One repository per language; the parser's reading is our interpretation of each family's contract, not ground truth.",
            f"Cells are measurements on one corpus, not proof a family is right everywhere. Full {len(languages)} x {len(families)} matrix: docs/self_scan/family_validity_matrix.svg",
        )
    ):
        p.append(f'<text class="note" x="{left}" y="{ladder_y + 88 + i * 13}">{escape(line)}</text>')
    p.append("</svg>")
    return "\n".join(p) + "\n"


# Test rigor, lowest to highest (owner ruling 2026-11-29). Each rung says what the test does, so the colours read without the docs.
PREDICTED_KEY_H = 46  # the SOP-007 rung and its two caveat lines
PREDICTED_ITEM = "Thin x = likely bad, check = likely good, SOP-007 predicted rating: an estimate to rank work. No test was run on the cell."
LADDER_ITEMS = (
    (
        DECOY_GREY,
        "Grey, SOP-002 decoy test: a keyword planted in a comment, string or identifier is handled. It gives no score.",
    ),
    (
        BLIND_VIOLET,
        "Violet, SOP-003 blind set: common forms and lookalikes written by a model that never saw the rules, sealed until they were frozen, scored once.",
    ),
    (
        PLANTED_GREEN,
        "Light green, SOP-004 planted-construct test: known constructs in several forms among fake-outs; score = lower of recall and precision.",
    ),
    (
        MODEL_AMBER,
        "Amber, SOP-005 model-judged audit: real counted lines judged against the contract. False alarms only. Grey outline = thin, indicative.",
    ),
    (PARSER_BLUE, "Blue, parser: scored against a real parser on a real corpus (the most rigorous)."),
)


def _ladder_legend(p: list[str], x0: int, y: int, items: tuple = LADDER_ITEMS) -> None:
    """The rigor ladder: one line per rung, lowest first, each with its colour and what the test actually does."""
    p.append(
        f'<text class="legend" x="{x0}" y="{y - 4}">What a cell shows, lowest to highest (the highest one it has):</text>'
    )
    y += 6
    for k, rating in enumerate(predicted_marks.INK):
        xx = x0 + 15 * k
        p.append(f'<rect x="{xx}" y="{y - 2}" width="13" height="{CELL}" fill="{MATRIX_COLOR["untested"]}"/>')
        p.append(predicted_marks.mark(xx + 1, y - 2, CELL, rating))
    p.append(f'<text class="legend" x="{x0 + 34}" y="{y + 6}">{escape(PREDICTED_ITEM)}</text>')
    for k, line in enumerate(_predicted_caveats()):
        p.append(f'<text class="note" x="{x0 + 34}" y="{y + 19 + 12 * k}">{escape(line)}</text>')
    y += PREDICTED_KEY_H - 6
    for k, (color, text) in enumerate(items):
        yy = y + 6 + k * 14
        p.append(
            f'<rect x="{x0}" y="{yy - 8}" width="14" height="{CELL}" fill="{color}" stroke="#4a4f5c" stroke-width="0.4"/>'
        )
        p.append(f'<text class="legend" x="{x0 + 20}" y="{yy}">{escape(text)}</text>')


TEST_ITEMS = (
    ("decoy", "Decoy test (SOP-002): a keyword planted in a comment, string or identifier is handled. It gives no score."),
    ("blind", "Blind set (SOP-003): forms and lookalikes written by a model that never saw the rules, sealed, scored once."),
    ("planted", "Planted test (SOP-004): known constructs in several forms among fake-outs."),
    ("model", "Model-judged audit (SOP-005): real counted lines judged against the contract. False alarms only."),
    ("scored", "Parser: scored against a real parser on a real corpus."),
)


def _test_key(p: list[str], x0: int, y: int) -> None:
    """Which test each symbol stands for. They are different tests, not levels."""
    p.append(f'<text class="legend" x="{x0}" y="{y}">The tests (different tests, not levels):</text>')
    y += 14
    for k, rating in enumerate(predicted_marks.INK):
        p.append(predicted_marks.mark(x0 + 13 * k, y - 9, CELL, rating))
    p.append(f'<text class="legend" x="{x0 + 34}" y="{y}">{escape(PREDICTED_ITEM)}</text>')
    for k, line in enumerate(_predicted_caveats()):
        p.append(f'<text class="note" x="{x0 + 34}" y="{y + 13 + 12 * k}">{escape(line)}</text>')
    y += 40
    for k, (state, text) in enumerate(TEST_ITEMS):
        p.append(f'<text class="legend" x="{x0 + 3}" y="{y + k * 14}">{TEST_SYMBOL[state]}</text>')
        p.append(f'<text class="legend" x="{x0 + 20}" y="{y + k * 14}">{escape(text)}</text>')


def _legend_row(p: list[str], x0: int, y: int, items: tuple) -> None:
    sx = float(x0)
    for color, label, dotted in items:
        p.append(
            f'<rect x="{sx:.0f}" y="{y}" width="{CELL}" height="{CELL}" fill="{color}" stroke="#4a4f5c" stroke-width="0.6"/>'
        )
        if dotted:
            p.append(f'<rect x="{sx:.0f}" y="{y}" width="{CELL}" height="{CELL}" fill="url(#dots)"/>')
        p.append(f'<text class="legend" x="{sx + 16:.0f}" y="{y + 9}">{label}</text>')
        sx += 30 + len(label) * 5.4


_GATES = (
    ("comment", "comment"),
    ("block_comment", "block comment"),
    ("inline_comment", "inline comment"),
    ("ident_boundary", "word boundary"),
    ("string_comment_boundary", "string then comment"),
)


def _decoy_tip(lang: str, rule: str, dec: dict) -> str:
    strings = {True: "counts", False: "does not count", None: "not tested"}[dec["string_counts"]]
    comment = "ignored (pass)" if dec["comment"] == "pass" else "LEAKS"
    label = decoy_tier(dec)[0]
    gates = "; ".join(f"{name} {dec[key]}" for key, name in _GATES if dec.get(key) is not None)
    return (
        f"{lang} / {rule}: decoy test ({label}) with '{dec['keyword']}': in a comment {comment}; in a string literal {strings}; "
        f"gates run: {gates} ({decoy_gate_pct(dec)}% passed); no parser result yet"
    )


def render_matrix_svg(
    families: list[Family],
    languages: list[str],
    defined: dict[str, set[str]],
    cells: dict,
    decoys: dict | None = None,
    planted: dict | None = None,
    model: dict | None = None,
    predicted: dict | None = None,
    blind: dict | None = None,
) -> str:
    """The maintainer matrix: every language against every contracted family, with tooltips."""
    decoys = decoys or {}
    planted = planted or {}
    order = _order(languages, families, defined, cells)
    model = model or {}
    predicted = predicted or {}
    blind = blind or {}
    s = summary(families, languages, defined, cells, decoys, planted, model, blind)
    left, label_w, top = 16, 176, 342 + PREDICTED_KEY_H
    grid_x = left + label_w
    rows: list[tuple[str, Family | str]] = []
    last = None
    for f0 in families:
        if f0.phase != last:
            rows.append(("phase", f0.phase))
            last = f0.phase
        rows.append(("fam", f0))
    width = max(grid_x + PITCH * len(order) + 16, 416)  # a card (400 wide) must fit even in a tiny chart
    min_height = top + PITCH * len(rows) + 84
    height = min_height  # `HoverLayer.finish` grows it if a card is taller than the picture
    p = _svg_open(width, height)
    p.insert(
        2,
        f'<defs><rect id="c" width="{CELL}" height="{CELL}"/><pattern id="hatch" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<line x1="0" y1="0" x2="0" y2="4" stroke="#0f1117" stroke-width="1.4"/></pattern>'
        '<pattern id="dots" width="4" height="4" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="0.8" fill="#aab2bd"/></pattern></defs>',
    )
    p.append(
        f'<text class="title" x="{left}" y="24">Keyword-family matrix (maintainers): every language against every family</text>'
    )
    p.append(
        f'<text class="subtitle" x="{left}" y="42">{_fmt_int(s["defined"])} cells have a rule: {s["scored"]} measured against a parser, {_fmt_int(s["planted_only"])} planted-construct test (SOP-004), {_fmt_int(s["model_only"])} model-judged, {_fmt_int(s["blind_only"])} blind set, {_fmt_int(s["decoy_only"])} decoy test only, '
        f"{_fmt_int(s['untested_any'])} not tested; {_fmt_int(s['na'])} cells are N/A. Open the raw file and hover over a cell for its card.</text>"
    )
    lx, ly = left, 56
    for i, fill in enumerate(BIN_FILLS):
        stroke = f' stroke="{FAIL}" stroke-width="1.2"' if i == 0 else ""
        p.append(f'<rect x="{lx + i * 70}" y="{ly}" width="12" height="10" fill="{fill}"{stroke}/>')
        p.append(f'<text class="legend" x="{lx + i * 70 + 16}" y="{ly + 9}">{BIN_LABELS[i]}</text>')
    legend2 = (
        (MATRIX_COLOR["untested"], "not tested yet", False),
        (MATRIX_COLOR["decoy"], "decoy test only (SOP-001 first-pass, SOP-002 spec-grade): grey", False),
        (
            PLANTED_GREEN,
            "planted-construct test (SOP-004), light green",
            False,
        ),
        (MODEL_AMBER, "model-judged (SOP-005): amber; grey outline = indicative", False),
        (BLIND_VIOLET, "blind set (SOP-003): violet, darker below 80%, red outline under 50%", False),
        (MATRIX_COLOR["empty"], "parser: construct never seen", True),
        (MATRIX_COLOR["na"], "N/A: no rule", False),
    )
    for row, items in (
        (ly + 20, legend2[:2]),
        (ly + 38, legend2[2:3]),
        (ly + 56, legend2[3:4]),
        (ly + 74, legend2[4:5]),
        (ly + 92, legend2[5:]),
    ):
        _legend_row(p, lx, row, items)
    _ladder_legend(p, lx, ly + 126)
    p.append(
        f'<text class="legend" x="{lx}" y="{ly + 204 + PREDICTED_KEY_H}">Parser cells: colour = the lower of recall and precision. Faded: under {SMALL_N} functions. Hatched: corpus not pinned (exploratory).</text>'
    )
    for i, lang in enumerate(order):
        cx = grid_x + i * PITCH + CELL / 2
        p.append(f'<text class="lang9" transform="translate({cx:.1f},{top - 6}) rotate(-90)">{escape(lang)}</text>')
    p.append(
        f'<rect x="{grid_x - 1}" y="{top - 1}" width="{PITCH * len(order) + 1}" height="{PITCH * len(rows) + 1}" fill="{MATRIX_COLOR["na"]}" stroke="#2a2d36" stroke-width="1"/>'
    )
    y = top
    layer = HoverLayer()
    cells_out: list[str] = []
    for ri, (kind, item) in enumerate(rows):
        if kind == "phase":
            p.append(f'<text class="phase" x="{left}" y="{y + 9}">{escape(str(item)).upper()}</text>')
            y += PITCH
            continue
        fam = item if isinstance(item, Family) else None
        if fam is None:
            continue
        p.append(
            f'<text class="fam" x="{left + 8}" y="{y + 9}">{escape(fam.key)}{" (draft)" if fam.status == "draft" else ""}</text>'
        )
        for i, lang in enumerate(order):
            state, cell = cell_state(lang, fam.key, defined, cells, decoys, planted, model, blind)
            x = grid_x + i * PITCH
            if state == "na":
                continue
            rating = predicted.get(lang, {}).get(fam.key) if state in ("untested", "decoy") else None
            if state == "untested":
                blank = f'<use href="#c" x="{x}" y="{y}" class="u"/>'
                if rating:
                    said = escape(f"{lang} / {fam.key}: {predicted_marks.tip(*rating)}")
                    blank = f"<g><title>{said}</title>{blank}{predicted_marks.mark(x, y, CELL, rating[0])}</g>"
                cells_out.append(blank)
                continue
            dec = decoys.get(lang, {}).get(fam.key)
            plant = planted.get(lang, {}).get(fam.key)
            row = model.get(lang, {}).get(fam.key)
            seen = blind.get(lang, {}).get(fam.key)
            title, card = _cell_card(lang, fam, state, cells.get(lang, {}).get(fam.key), dec, plant, row, seen)
            g: list[str] = []
            if state == "planted":
                g.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="{PLANTED_GREEN}"/>')
            elif state == "model" and row is not None:
                style = (
                    f'fill="{MODEL_AMBER}"'
                    if model_quotable(row)
                    else f'fill="{MATRIX_COLOR["untested"]}" stroke="{NEUTRAL}" stroke-width="1"'
                )
                g.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" {style}/>')
            elif state == "blind" and seen is not None:
                sc_ = blind_score(seen)
                red = f' stroke="{FAIL}" stroke-width="1.2"' if sc_ < BIN_EDGES[0] else ""
                fill = BLIND_VIOLET if sc_ >= BIN_EDGES[1] else _blend(BLIND_VIOLET, MATRIX_COLOR["untested"], 0.5)
                g.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="{fill}"{red}/>')
            elif state == "decoy" and dec is not None:
                g.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="{decoy_fill(dec)}"/>')
                if rating:
                    g.append(predicted_marks.mark(x, y, CELL, rating[0], on_grey=True))
                    card.rows.append(("PREDICTED", predicted_marks.tip(*rating)))
            elif cell is not None and state == "empty":
                g.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="{MATRIX_COLOR["empty"]}"/>')
                g.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="url(#dots)"/>')
            elif cell is not None:
                b = score_bin(cell_score(cell) or 0.0)
                fade = ' opacity="0.5"' if cell["n_oracle"] < SMALL_N else ""
                stroke = f' stroke="{FAIL}" stroke-width="1.2"' if b == 0 else ""
                g.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="{BIN_FILLS[b]}"{fade}{stroke}/>')
                if not cell["pinned"]:
                    g.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" fill="url(#hatch)"/>')
            cells_out.append(layer.cell(f"{ri}_{i}", title, (float(x), float(y), float(CELL), float(CELL)), g, card))
        y += PITCH
    ny = y + 18
    p.append(
        f'<text class="note" x="{left}" y="{ny}">A cell is agreement with the oracle\'s reading of the family\'s contract on one corpus, not proof the family is right everywhere. '
        "Oracles: Python ast and tree-sitter (tests/tools/family_oracle.py).</text>"
    )
    p.append(
        f'<text class="note" x="{left}" y="{ny + 14}">Languages without a tree-sitter grammar (COBOL, JCL, assembler, ...) need another oracle. (draft) = the family\'s contract is a draft.</text>'
    )
    new_height, css, card_layer = layer.finish(width, min_height)
    if (
        new_height != height
    ):  # a card taller than the picture: grow the picture (the svg header and the background rect)
        p = [
            part.replace(
                f'viewBox="0 0 {width} {height}" width="{width}" height="{height}"',
                f'viewBox="0 0 {width} {new_height}" width="{width}" height="{new_height}"',
            ).replace(f'width="{width}" height="{height}"/>', f'width="{width}" height="{new_height}"/>')
            for part in p
        ]
    p.insert(2, f"<style>{css}</style>")
    p.extend(cells_out)
    p.extend(card_layer)  # last layer: no cell paints over a shown card
    p.append("</svg>")
    return "\n".join(p) + "\n"


# ----------------------------------------------------------------------------- hover cards
# ----------------------------------------------------------------------------- hover cards: the content (the layout and CSS are svg_hover_cards.py)


def _contract_line(rule: str) -> str:
    """The first sentence of the family's written contract, for the card."""
    from gitgalaxy.standards import signal_contracts as sc

    c = sc.CONTRACTS.get(rule)
    text = " ".join(str(getattr(c, "contract", "")).split()) if c is not None else ""
    return (text.split(". ")[0] + ".") if text else ""


def _cell_card(
    lang: str,
    fam: Family,
    state: str,
    cell: dict | None,
    dec: dict | None,
    plant: dict | None,
    row: dict | None = None,
    seen: dict | None = None,
) -> tuple[str, Card]:
    """(title, card) for one cell: every measurement we hold for it, each with its sample size and method."""
    title = f"{lang} / {fam.key}"
    rows: list[tuple[str, str]] = [("Family", f"{fam.key} ({fam.phase}; contract {fam.status})")]
    if line := _contract_line(fam.key):
        rows.append(("Counts", line))
    if cell is not None and state == "scored":
        sc_ = cell_score(cell) or 0.0
        where = f"{cell['corpus']}{'' if cell['pinned'] else ' (not pinned, exploratory)'}"
        r = "-" if cell["recall"] is None else f"{100 * cell['recall']:.1f}%"
        pr = "-" if cell["precision"] is None else f"{100 * cell['precision']:.1f}%"
        rows.append(
            ("PARSER SCORE", f"{round(100 * sc_)}% (weaker side {cell_side(cell)}): recall {r}, precision {pr}")
        )
        unit = cell.get("unit", "functions")  # a per-file cell (class_start) counts declarations
        fired = "the family counted" if "unit" in cell else "the family fired on"
        rows.append(
            (
                "Parser sample",
                f"{cell['n_oracle']} {unit} the parser saw, {cell['n_family']} {fired}; {where}",
            )
        )
        if cell["n_oracle"] < SMALL_N:
            rows.append(("Caution", f"under {SMALL_N} parser {unit}: too thin to quote"))
    elif cell is not None:
        rows.append(("PARSER", "scored, but the parser saw no instance of the construct in the corpus"))
    if plant is not None:
        rows.extend(_planted_rows(plant, cell if state == "scored" else None))
    if row is not None:
        rows.append(("MODEL AUDIT", _model_tip(lang, fam.key, row).split(": ", 1)[1]))
    if seen is not None:
        rows.append(("BLIND SET", _blind_tip(lang, fam.key, seen).split(": ", 1)[1]))
    if dec is not None:
        label = decoy_tier(dec)[0]
        gates = "; ".join(f"{name} {dec[key]}" for key, name in _GATES if dec.get(key) is not None)
        strings = {True: "counts", False: "does not count", None: "not tested"}[dec["string_counts"]]
        comment = "ignored (pass)" if dec["comment"] == "pass" else "LEAKS"
        detail = f"; gates: {gates} ({decoy_gate_pct(dec)}% passed)" if gates else ""
        rows.append(("DECOY TEST", f"{label} with '{dec['keyword']}': in a comment {comment}{detail}"))
        rows.append(("In a string", f"the keyword {strings}"))
    if state == "scored" and plant is None and dec is None:
        rows.append(("Not yet", "no planted-construct (SOP-004) or decoy test on this cell"))
    return title, Card(title, rows)


def _planted_rows(plant: dict, cell: dict | None) -> list[tuple[str, str]]:
    r = "-" if plant.get("recall") is None else f"{100 * plant['recall']:.1f}%"
    pr = "-" if plant.get("precision") is None else f"{100 * plant['precision']:.1f}%"
    out = [
        (
            "PLANTED TEST",
            f"{round(100 * plant['score'])}% (weaker side {plant['side']}): recall {r}, precision {pr}  [SOP-004]",
        ),
        (
            "Planted cases",
            f"{plant['n_plants']} planted constructs, {plant['n_fakeouts']} fake-outs, {plant.get('n_mixed', 0)} mixed"
            + (
                f"; {plant['added_after_run']} more added after the run (not in the score)"
                if plant.get("added_after_run")
                else ""
            ),
        ),
    ]
    failing = sorted(k for k, v in (plant.get("classes") or {}).items() if v == "fail")
    out.append(("Failing classes", ", ".join(failing) if failing else "none"))
    if cell is not None and cell.get("recall") is not None and cell.get("precision") is not None:
        gap = round(100 * (cell_score(cell) or 0.0)) - round(100 * plant["score"])
        out.append(("Gap", f"{'+' if gap >= 0 else ''}{gap} points: parser score minus planted score"))
    return out


def render_markdown(
    families: list[Family],
    languages: list[str],
    defined: dict[str, set[str]],
    cells: dict,
    decoys: dict | None = None,
    planted: dict | None = None,
) -> str:
    s = summary(families, languages, defined, cells, decoys, planted)
    out = [
        (
            f"Keyword-family validity: {_fmt_int(s['defined'])} defined cells; {s['scored']} measured against a parser "
            f"({s['scored_languages']} of {s['languages']} languages, {s['scored_families']} of {s['families']} families), {s['decoy_only']} more by a decoy test only, {s['planted_only']} by a planted-construct test (SOP-004), "
            f"{_fmt_int(s['untested_any'])} not tested; {_fmt_int(s['na'])} N/A."
        ),
        "",
        "| language | scored | weakest family (recall / precision) |",
        "|---|---:|---|",
    ]
    for lang in _order(languages, families, defined, cells):
        scored = [
            (cell_score(c), f.key, c)
            for f in families
            for st, c in [cell_state(lang, f.key, defined, cells)]
            if st == "scored" and c is not None
        ]
        if not scored:
            continue
        low = min(scored, key=lambda t: (t[0] or 0.0, t[1]))
        out.append(f"| {lang} | {len(scored)} | {low[1]} ({low[2]['recall']} / {low[2]['precision']}) |")
    if decoys:
        d = decoy_totals(decoys)
        out += [
            "",
            (
                f"Decoy test: a keyword in a comment is ignored in {d['comment_ignored']} of {d['comment_total']} cells; "
                f"a keyword in a string literal is counted in {d['string_counted']} of {d['string_total']}."
            ),
        ]
    return "\n".join(out)


def history_rows(
    families: list[Family], languages: list[str], defined: dict[str, set[str]], cells: dict, sha: str, when: str
) -> list[dict]:
    rows = []
    for lang in languages:
        vals = [
            v
            for f in families
            for st, c in [cell_state(lang, f.key, defined, cells)]
            if st == "scored" and c is not None
            for v in [cell_score(c)]
            if v is not None
        ]
        rows.append(
            {
                "when": when,
                "sha": sha,
                "language": lang,
                "defined": sum(cell_state(lang, f.key, defined, cells)[0] != "na" for f in families),
                "scored": len(vals),
                "mean_weaker_side": round(sum(vals) / len(vals), 3) if vals else "",
            }
        )
    return rows


def _last_snapshot(path: Path) -> list[tuple[str, ...]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        data = list(csv.DictReader(fh))
    if not data:
        return []
    last = data[-1]["when"]
    return sorted((r["language"], r["defined"], r["scored"], r["mean_weaker_side"]) for r in data if r["when"] == last)


def append_history(path: Path, rows: list[dict]) -> bool:
    """Append one snapshot, unless it is identical to the last (so a no-change run adds no rows)."""
    fresh = sorted((r["language"], str(r["defined"]), str(r["scored"]), str(r["mean_weaker_side"])) for r in rows)
    if _last_snapshot(path) == fresh:
        return False
    new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        if new:
            w.writeheader()
        w.writerows(rows)
    return True


def _head_sha() -> str:
    git = shutil.which("git")
    if git is None:
        return ""
    try:
        return subprocess.run(  # noqa: S603  (git resolved by shutil.which, fixed arguments)
            [git, "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument(
        "--write",
        action="store_true",
        help=f"write {CHART_PATH.relative_to(REPO_ROOT)} and {MATRIX_PATH.relative_to(REPO_ROOT)}",
    )
    ap.add_argument("--history", metavar="PATH", help="append per-language rows to a history CSV")
    ap.add_argument(
        "--baseline", default=str(BASELINE), help="the baseline JSON (default tests/family_validity_baseline.json)"
    )
    a = ap.parse_args(argv)

    families, languages, defined = engine_grid()
    cells = load_baseline(Path(a.baseline))
    decoys = load_decoys(Path(a.baseline))
    planted = load_planted(Path(a.baseline))
    model = load_model(Path(a.baseline))
    predicted, blind = load_predicted(), load_blind()
    outputs = {
        CHART_PATH: render_summary_svg(families, languages, defined, cells, decoys, planted, model, predicted, blind),
        MATRIX_PATH: render_matrix_svg(families, languages, defined, cells, decoys, planted, model, predicted, blind),
    }
    if a.history:
        when = os.environ.get("FAMILY_VALIDITY_TIMESTAMP") or dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        wrote = append_history(Path(a.history), history_rows(families, languages, defined, cells, _head_sha(), when))
        print(f"family_validity_chart: history {'appended' if wrote else 'unchanged'}")
    if a.write:
        for path, svg in outputs.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(svg, encoding="utf-8")
            print(f"family_validity_chart: wrote {path.relative_to(REPO_ROOT)}")
    if not (a.write or a.history):
        print(render_markdown(families, languages, defined, cells, decoys, planted))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
