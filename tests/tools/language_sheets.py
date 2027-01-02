#!/usr/bin/env python3
"""
language_sheets.py -- one evidence sheet per language: six independent stats, no overall score.

WHY
    How well GitGalaxy reads a language is not one number. Call links can be checked against a compiler
    for C and not at all for Easytrieve, and the corpora differ by orders of magnitude. A tier ladder
    would punish a language for the tooling that exists. So each language gets a sheet of independent
    stats. Every stat carries its value, its sample size, its method and its source. A separate,
    hand-written "what was possible" block says what the best available method for that language is,
    so a thin number reads as "at the ceiling" or "not yet" and never as a ranking.

THE SIX STATS (each a pure function of a committed file; nothing is measured here)
    detection   tests/detection_accuracy_baseline.json           vs a labelled corpus
    functions   tests/tree_sitter_accuracy_baseline_<lang>.json   vs tree-sitter (python: ast)
    calls       tests/call_graph_resolution_<lang>_baseline.json  vs a compiler/analyser reference,
                else tests/call_graph_accuracy_baseline.json      vs tree-sitter call nodes
    imports     tests/import_graph_accuracy_baseline.json         vs import statements
    keywords    tests/family_validity_baseline.json               families by score, plus decoy-only
    rosetta     docs/language_sheets/rosetta_snapshot.json        probe cells passed / failed

    A legacy language with no parser also draws its functions, calls and imports from the mainframe answer key
    (LEDGER_STATS): the key's own rows answer the same question, so the cell carries the engine's score against them
    instead of a blank. Where the key counts more than the stat asks (JCL's job flow holds JOB, STEP and DD rows), the
    stat quotes the subset it is about, and only when the whole field matched exactly -- see KeySubset.

    A cell can also be `n/a`: not a gap but a question this language does not have. The engine's own language standard
    says so (a `func_start`, `calls_out` or `import` rule it does not define -- BMS and CSD call nothing, CLIST and
    Easytrieve import nothing), and notes/<lang>.toml can declare more by hand. An `n/a` cell leaves the coverage
    denominator, so "4 of 6 that apply" never counts a stat the language cannot have.

    A language no parser or analyser can check (AGC) may instead carry tests/llm_read_baseline_<lang>.json: its
    functions and calls graded against blind LLM readers' keys (method `llm-read`, which needs a note). Like the
    answer-key ledger, it never replaces an independent measurement. The same keys fill its answer-key column
    (every fact at tier llm_verified) when the ledger has no hand-built key for the language.

    Every number here is as the baseline holds it. The functions and imports figures are raw (before the
    disagreement ledgers are applied); graph_coverage_chart.py shows the ledger-validated ones.

HOVER CARDS
    In the matrix SVGs every cell (and the language name) opens a card on hover or keyboard focus: what the stat
    measures, each number with its sample and unit, the method, the reference, the source file, the hand-written
    note, and extra rows from the baselines (call-link levels, disagreement shapes, weakest keyword families,
    failed Rosetta cells, answer-key fields). It is inline CSS, no script, so it works in a raw SVG on GitHub;
    in an <img> or a blob page nothing hovers and the matrix reads from the drawing and each cell's <title>.

LLM-ONLY ORACLES
    Every number whose reference is an answer key or a blind LLM read carries a `*`: no parser, compiler or person
    confirmed it. The mainframe keys were drafted by a separately written reader and re-read by blind LLM reviewers,
    which is the strongest check these languages have and still not an independent tool. `human_signed` facts, if any
    ever land, drop the star.

HAND-WRITTEN PART
    docs/language_sheets/notes/<lang>.toml : context group, the "what was possible" block, per-stat notes, and a
    `[not_applicable]` table (stat = why this language cannot have it).
    The generator refuses a method outside METHODS, an `ensemble` or `llm-read` stat with no note, and a stat that is
    both measured and declared not applicable.

USAGE
    python tests/tools/language_sheets.py --write                 # sheets, index and matrix under docs/language_sheets/
    python tests/tools/language_sheets.py --check                 # fail if the committed output is stale
    python tests/tools/language_sheets.py --refresh-rosetta PATH  # rebuild the Rosetta snapshot from keyword-rosetta's docs/bias_data.json
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cache
from html import escape
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parents[1]
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import chart_scale  # noqa: E402
from svg_hover_cards import (  # noqa: E402,F401  (CARD_W and place_card are re-exported for the tests)
    CARD_W,
    Card,
    HoverLayer,
    place_card,
)

TESTS = REPO_ROOT / "tests"
OUT_DIR = REPO_ROOT / "docs" / "language_sheets"
NOTES_DIR = OUT_DIR / "notes"
ROSETTA_SNAPSHOT = OUT_DIR / "rosetta_snapshot.json"
COMPARISON_LEDGER = REPO_ROOT / "docs" / "self_scan" / "graph_comparison_ledger.json"

STATS = ("detection", "functions", "calls", "imports", "keywords", "rosetta", "answer_key")
STAT_TITLE = {
    "detection": "Detection",
    "functions": "Functions",
    "calls": "Call links",
    "imports": "Imports",
    "keywords": "Keywords",
    "rosetta": "Rosetta",
    "answer_key": "Answer key",
}

# The fixed method vocabulary. `none` is split by reason in the notes ("none exists" / "not run").
METHODS = frozenset(
    {
        "exact-parser",
        "tree-sitter",
        "ctags",
        "analyser",
        "ensemble",
        "llm-read",
        "decoy-test",
        "hand-audit",
        "corpus-label",
        "answer-key",
        "keyword-rosetta",
        "none",
    }
)
NEEDS_NOTE = frozenset({"ensemble", "llm-read"})
# Methods whose reference is an LLM reading the source, not a parser, a compiler or a person: every number they
# produce is starred. `answer-key` is the mainframe keys (a separately written reader, re-read by blind LLM
# reviewers); `llm-read` is a blind reader's key standing in for a missing parser (AGC).
LLM_ORACLE_METHODS = frozenset({"answer-key", "llm-read"})
STAR = "*"
STAR_NOTE = (
    "* no parser, compiler or person checked this number: the reference is an answer key drafted by a separately "
    "written reader and re-read by blind LLM reviewers (method answer-key), or a blind LLM reader's own key (llm-read)."
)


def llm_only(s: Stat | None) -> bool:
    """Is this number's only oracle an LLM? A `human_signed` key would not be, so the star drops when one appears."""
    return s is not None and s.method in LLM_ORACLE_METHODS and s.extra.get("weakest") != "human_signed"


def star(s: Stat | None) -> str:
    return STAR if llm_only(s) else ""


# Colour is the score on every chart (chart_scale.py); gray means no score.
GREY = "#8b949e"
DECOY_GREY = chart_scale.NO_SCORE  # a decoy-tested family: checked, but with no score
TRACK = "#30363d"
# The keyword histogram's four bins, high to low, on the shared scale's own edges
KW_EDGES = (0.98, 0.80, 0.50)
KW_LABELS = ("98-100", "80-97", "50-79", "<50")
KW_FILL = tuple(color for color, _label in reversed(chart_scale.SCALE))


@dataclass
class Stat:
    """One measurement. `metrics` is [(label, pct)]; a stat with no numbers has an empty list and a `text`."""

    metrics: list[tuple[str, float]] = field(default_factory=list)
    n: int | None = None
    unit: str = ""
    method: str = "none"
    reference: str = ""
    source: str = ""
    text: str = ""
    extra: dict = field(
        default_factory=dict
    )  # keywords bins / rosetta counts; `detail` = [(label, text)] rows for the hover card


# ----------------------------------------------------------------------------- loaders


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _n(d: dict, key: str) -> int:
    return int(d.get(key) or 0)


@cache
def _ledger_entries() -> tuple[dict, ...]:
    """The live disagreement shapes between the engine and its references (docs/self_scan/graph_comparison_ledger.json)."""
    data = _read(COMPARISON_LEDGER) or {}
    return tuple(e for _k, e in sorted(data.get("entries", {}).items()) if e.get("still_reproduces"))


def ledger_rows(lang: str, symbol_type: str, top: int = 5) -> list[tuple[str, str]]:
    """The `top` biggest live disagreement shapes for one language and kind (call / import), as card rows.
    Each says which side is off (the engine alone reports it, or only the reference does), how often, and whether a verdict is in."""
    live = [e for e in _ledger_entries() if e.get("language") == lang and e.get("symbol_type") == symbol_type]
    live.sort(key=lambda e: (-_n(e, "last_seen_count"), e.get("metric", "")))
    rows = []
    for i, e in enumerate(live[:top]):
        side = "engine only" if e.get("agreeing_tools") == ["gitgalaxy"] else "reference only"
        rows.append(
            (
                "Disagreements" if i == 0 else "",
                f"{side}: {e['metric']} x{_n(e, 'last_seen_count'):,} ({e.get('status', '?')})",
            )
        )
    if len(live) > top:
        rows.append(("", f"+{len(live) - top} more shapes"))
    return rows


def detection_stats() -> dict[str, Stat]:
    data = _read(TESTS / "detection_accuracy_baseline.json") or {}
    out = {}
    for lang, r in data.get("languages", {}).items():
        out[lang] = Stat(
            metrics=[("recall", round(100 * r["recall"], 1)), ("precision", round(100 * r["precision"], 1))],
            n=int(r["support"]),
            unit="files",
            method="corpus-label",
            reference="labelled language-crucible files",
            source="tests/detection_accuracy_baseline.json",
            extra={
                "detail": [
                    (
                        "Files",
                        f"{_n(r, 'support'):,} labelled; {_n(r, 'predicted'):,} predicted as this language; {_n(r, 'correct'):,} of those right",
                    ),
                    (
                        "Errors",
                        f"{_n(r, 'support') - _n(r, 'correct'):,} files of this language missed; {_n(r, 'predicted') - _n(r, 'correct'):,} files wrongly claimed for it",
                    ),
                    (
                        "Whole corpus",
                        f"{_n(data, 'correct'):,} of {_n(data, 'scored'):,} scored files right across {len(data.get('languages', {}))} languages; {_n(data, 'refusals')} refusals",
                    ),
                ]
            },
        )
    return out


def _ratio(num: float, den: float) -> float | None:
    return round(100.0 * num / den, 1) if den > 0 else None


def _function_detail(b: dict, corpus: str) -> list[tuple[str, str]]:
    real, found = _n(b, "real_functions"), _n(b, "found_functions")
    return [
        (
            "Functions",
            f"{found:,} of {real:,} reference functions found; {real - found:,} missed; {_n(b, 'extra_functions'):,} found that the reference did not",
        ),
        ("Classes", f"{_n(b, 'found_classes'):,} of {_n(b, 'real_classes'):,} found; {_n(b, 'extra_classes'):,} extra"),
        (
            "Arguments",
            f"{_n(b, 'args_exact_match'):,} of {_n(b, 'args_comparable'):,} comparable argument lists match exactly",
        ),
        ("Corpus", f"{_n(b, 'files_scanned'):,} files scanned; {corpus}"),
    ]


def functions_stats() -> dict[str, Stat]:
    out = {}
    for path in sorted(TESTS.glob("tree_sitter_accuracy_baseline_*.json")):
        lang = path.stem.removeprefix("tree_sitter_accuracy_baseline_")
        b = _read(path)
        recall = _ratio(b["found_functions"], b["real_functions"])
        precision = _ratio(b["found_functions"], b["found_functions"] + b["extra_functions"])
        metrics = [(k, v) for k, v in (("recall", recall), ("precision", precision)) if v is not None]
        if metrics:
            out[lang] = Stat(
                metrics=metrics,
                n=int(b["real_functions"]),
                unit="functions",
                method="tree-sitter",
                reference="tree-sitter functions on language-crucible",
                source=f"tests/{path.name}",
                extra={"detail": _function_detail(b, f"corpus {b.get('corpus_path', 'language-crucible')}")},
            )
    ast = _read(TESTS / "ast_accuracy_baseline.json")
    if ast:
        metrics = [
            (k, v)
            for k, v in (
                ("recall", _ratio(ast["found_functions"], ast["real_functions"])),
                ("precision", _ratio(ast["found_functions"], ast["found_functions"] + ast["extra_functions"])),
            )
            if v is not None
        ]
        out["python"] = Stat(
            metrics=metrics,
            n=int(ast["real_functions"]),
            unit="functions",
            method="exact-parser",
            reference="Python ast on the stdlib corpus",
            source="tests/ast_accuracy_baseline.json",
            extra={"detail": _function_detail(ast, f"stdlib corpus {ast.get('corpus_ref', '')}".strip())},
        )
    return out


def _pct(v) -> str:
    return "n/a" if v is None else f"{v:g}%"


def _name_level_detail(raw: dict, c) -> list[tuple[str, str]]:
    """Level 1: callee names against tree-sitter call nodes, from the raw baseline row and the validated cell."""
    rows = [
        (
            "Callee names",
            f"{_n(raw, 'tp'):,} calls matched; {_n(raw, 'fn'):,} missed; {_n(raw, 'fp'):,} extra; "
            + f"{_n(raw, 'matched_functions'):,} functions compared; {_n(raw, 'parse_failures')} parse failures",
        )
    ]
    if (c.raw_precision, c.raw_recall) != (c.precision, c.recall):
        rows.append(
            (
                "Validated",
                f"{_pct(c.precision)} precision / {_pct(c.recall)} recall after disagreement verdicts "
                + f"(raw {_pct(c.raw_precision)} / {_pct(c.raw_recall)}); {c.open_shapes} shapes still without a verdict",
            )
        )
    return rows


def _resolution_detail(b: dict, c) -> list[tuple[str, str]]:
    rows = [
        (
            "Resolution",
            f"{_n(b, 'confident_judged'):,} confident links judged: {_pct(b.get('confident_precision_pct'))} land on the "
            + f"reference's target; links the engine marks ambiguous: {_pct(b.get('ambiguous_precision_pct'))}",
        ),
        (
            "Reference",
            f"{c.reference}; {_n(b, 'pyan_edges'):,} edges. Recall {_pct(b.get('recall_pct'))} of all its edges, "
            + f"{_pct(b.get('resolution_recall_pct'))} counting named calls only",
        ),
    ]
    if b.get("direct_recall_pct") is not None:
        rows.append(
            (
                "Direct calls",
                f"{_pct(b['direct_recall_pct'])} recall over the {_n(b, 'direct_edges'):,} reference edges that are direct "
                + "calls (docs/graph_accuracy.md, Direct-call recall); the rest are left out, not scored as found",
            )
        )
    if b.get("confident_strict_precision_pct") is not None:
        rows.append(
            (
                "Strict",
                f"{_pct(b['confident_strict_precision_pct'])} precision counting links the reference resolves outside the repo "
                + f"({_n(b, 'confident_external'):,}) as wrong; {_n(b, 'confident_unmapped'):,} links end where the reference has no function",
            )
        )
    if b.get("confident_wrong_overload") is not None:
        rows.append(
            (
                "Overloads",
                f"{_n(b, 'confident_wrong_overload'):,} wrong-overload links; ignoring overloads precision "
                + f"{_pct(b.get('confident_overload_blind_precision_pct'))}, recall {_pct(b.get('recall_overload_blind_pct'))}",
            )
        )
    if b.get("recall_with_decorators_pct") is not None:
        rows.append(
            (
                "More edge kinds",
                f"recall {_pct(b['recall_with_decorators_pct'])} with decorator edges, {_pct(b.get('recall_all_kinds_pct'))} "
                + f"with function-as-value edges too; {_n(b, 'decorator_judged'):,} decorator links judged "
                + f"({_pct(b.get('decorator_precision_pct'))})",
            )
        )
    if b.get("recall_adjusted_pct") is not None and isinstance(b.get("pyan_denominator"), dict):
        pd = b["pyan_denominator"]
        artifacts = int(pd.get("artifact_init_self") or 0) + int(pd.get("artifact_line_mismatch") or 0)
        adj_n = _n(b, "pyan_edges") - artifacts
        rows.append(
            (
                "Adjusted recall",
                f"{_pct(b['recall_adjusted_pct'])} over {adj_n:,} edges after excluding {artifacts:,} "
                + f"deterministic {c.reference} artifacts ({int(pd.get('artifact_init_self') or 0):,} self->__init__, "
                + f"{int(pd.get('artifact_line_mismatch') or 0):,} line mismatch)",
            )
        )
    return rows


def calls_stats() -> dict[str, Stat]:
    import graph_coverage_chart as gcc

    raw_calls = _read(TESTS / "call_graph_accuracy_baseline.json") or {}
    out = {}
    for lang, c in gcc.call_cells().items():  # level 1: callee names vs tree-sitter call nodes
        metrics = [(k, v) for k, v in (("precision", c.precision), ("recall", c.recall)) if v is not None]
        if metrics:
            out[lang] = Stat(
                metrics=metrics,
                n=c.n_recall,
                unit="calls",
                method="tree-sitter",
                reference="tree-sitter call nodes (which names a function calls)",
                source="tests/call_graph_accuracy_baseline.json",
                extra={"detail": [*_name_level_detail(raw_calls.get(lang, {}), c), *ledger_rows(lang, "call")]},
            )
    for lang, c in gcc.resolution_cells().items():  # level 2 wins: which definition a call reaches
        metrics = [(k, v) for k, v in (("precision", c.precision), ("recall", c.recall)) if v is not None]
        if metrics:
            file = (
                "call_graph_resolution_baseline.json"
                if lang == "python"
                else f"call_graph_resolution_{lang}_baseline.json"
            )
            b = _read(TESTS / file) or {}
            level1 = out.get(lang)
            detail = _resolution_detail(b, c)
            if level1 is not None:  # keep the name-level result beside it: both are measured
                detail += [
                    ("Also measured", "callee names vs tree-sitter call nodes, shown below"),
                    *level1.extra["detail"],
                ]
            out[lang] = Stat(
                metrics=metrics,
                n=c.n_recall,
                unit="reference edges",
                method="analyser",
                reference=c.reference,
                source=f"tests/{file}",
                extra={"detail": detail},
            )
    return out


def _import_detail(r: dict, lang: str) -> list[tuple[str, str]]:
    edges, fp, imports, fn = _n(r, "engine_edges"), _n(r, "fp"), _n(r, "imports"), _n(r, "fn")
    rows = [
        ("Import stmts", f"{imports - fn:,} of {imports:,} found by the engine; {fn:,} missed"),
        ("Engine edges", f"{edges - fp:,} of {edges:,} real; {fp:,} not backed by an import statement"),
        ("Corpus", f"{_n(r, 'files'):,} files in {r.get('repos', 'pinned repos')}"),
    ]
    if r.get("hub_overlap_at_10") is not None:
        rho = r.get("hub_spearman")
        rows.append(
            (
                "Hub files",
                f"top-10 hub {r.get('hub_unit', 'files')} overlap "
                f"{100 * r['hub_overlap_at_10']:.0f}% with the parser graph"
                + (f", rank correlation {rho:g}" if rho is not None else "")
                + f", over {_n(r, 'hub_repos')} repos",
            )
        )
    return [*rows, *ledger_rows(lang, "import")]


def imports_stats() -> dict[str, Stat]:
    data = _read(TESTS / "import_graph_accuracy_baseline.json") or {}
    out = {}
    for lang, r in data.items():
        metrics = [(k, r[f"{k}_pct"]) for k in ("precision", "recall") if r.get(f"{k}_pct") is not None]
        if metrics:
            out[lang] = Stat(
                metrics=metrics,
                n=int(r.get("imports") or 0),
                unit="imports",
                method="tree-sitter",
                reference=f"import statements in {r.get('repos', 'pinned repos')}",
                source="tests/import_graph_accuracy_baseline.json",
                extra={"detail": _import_detail(r, lang)},
            )
    return out


def kw_bin(score: float) -> int:
    """0..3 into KW_LABELS: 98-100, 80-97, 50-79, <50."""
    return sum(score < edge for edge in KW_EDGES)


def _planted_score(v) -> float | None:
    """One planted-construct (SOP-004) result as a percent. Tolerant of the shape: a bare number (a fraction), a
    {score} / {recall, precision} / {passed, total} object. Anything else is None (recorded but not quotable)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return round(100 * v, 1) if v <= 1 else round(float(v), 1)
    if isinstance(v, dict):
        if isinstance(v.get("score"), (int, float)):
            return _planted_score(v["score"])
        if v.get("total"):
            return round(100 * (v.get("passed") or 0) / v["total"], 1)
        r, p = v.get("recall"), v.get("precision")
        if isinstance(r, (int, float)) and isinstance(p, (int, float)):
            return _planted_score(min(r, p))
    return None


def planted_scores(path: Path | None = None) -> dict[str, dict[str, float]]:
    """{language: {family: percent}} from the baseline's top-level `planted` section (SOP-004 planted-construct tests).
    The section only exists once those tests land, so its absence is an empty result, not an error."""
    data = _read(path or TESTS / "family_validity_baseline.json") or {}
    out: dict[str, dict[str, float]] = {}
    section = data.get("planted")
    for lang, fams in section.items() if isinstance(section, dict) else ():
        for fam, v in fams.items() if isinstance(fams, dict) else ():
            score = _planted_score(v)
            if score is not None:
                out.setdefault(lang, {})[fam] = score
    return out


def keywords_stats() -> dict[str, Stat]:
    import family_validity_chart as fvc

    families, languages, defined = fvc.engine_grid()
    cells, decoys = fvc.load_baseline(), fvc.load_decoys()
    planted = planted_scores()
    out = {}
    for lang in languages:
        bins = [0, 0, 0, 0]
        scored = 0
        weak = []
        for fam in families:
            cell = cells.get(lang, {}).get(fam.key)
            score = fvc.cell_score(cell) if cell else None
            if score is not None:
                bins[kw_bin(score)] += 1
                scored += 1
                weak.append((score, fam.key, fvc.cell_side(cell), int(cell.get("n_oracle") or 0)))
        weak.sort()
        n_defined = len(defined.get(lang, set()))
        gap_rows = [
            row
            for k, row in decoys.get(lang, {}).items()
            if not (k in cells.get(lang, {}) and fvc.cell_score(cells[lang][k]) is not None)
        ]
        decoy_only = len(gap_rows)
        decoy_spec = sum(1 for row in gap_rows if row.get("protocol") == "SOP-002-v1")
        if not scored and not decoy_only:
            continue  # nothing measured for this language
        method = "tree-sitter" if scored else "decoy-test"
        out[lang] = Stat(
            n=sum(int(c.get("n_oracle") or 0) for c in cells.get(lang, {}).values()) or None,
            unit="oracle functions",
            method=method,
            reference="parser-labelled functions, lower of recall and precision per family" if scored else "",
            source="tests/family_validity_baseline.json",
            extra={
                "bins": bins,
                "scored": scored,
                "decoy_only": decoy_only,
                "decoy_spec": decoy_spec,
                "defined": n_defined,
                "weakest": [
                    {
                        "family": key,
                        "score": round(100 * score, 1),
                        "side": side,
                        "n": n,
                        "planted": planted.get(lang, {}).get(key),
                    }
                    for score, key, side, n in weak[:5]
                ],
                "planted_families": len(planted.get(lang, {})),
            },
        )
    return out


def rosetta_stats() -> dict[str, Stat]:
    snap = _read(ROSETTA_SNAPSHOT)
    if not snap:
        return {}
    out = {}
    for lang, r in snap["languages"].items():
        out[lang] = Stat(
            n=r["comparable"],
            unit="comparable cells",
            method="keyword-rosetta",
            reference=f"the 12-probe program, engine {snap['engine_commit'][:10]}",
            source="docs/language_sheets/rosetta_snapshot.json",
            extra={
                "comparable": r["comparable"],
                "open": r["open"],
                "variation": r["variation"],
                "open_cells": r.get("open_cells"),  # failed probe cells by name; None when the snapshot predates them
            },
        )
    return out


def refresh_rosetta(bias_data: Path, out: Path = ROSETTA_SNAPSHOT) -> None:
    """Per language: comparable cells (a gated metric with a value for the language), open defects (cause
    unexplained, extraction or correlation, as keyword-rosetta's OPEN_DEFECT_CATEGORIES) and validated
    variations (the other out-of-band causes). Everything else is in band."""
    d = json.loads(bias_data.read_text(encoding="utf-8"))
    open_cats = {"unexplained", "extraction", "correlation"}
    ungated = set(d.get("ungated_metrics", []))
    cats = d.get("cell_categories", {})
    langs = {}
    for lang in d["languages"]:
        comparable = open_n = variation = 0
        open_cells: list[str] = []
        for metric, values in d["metrics"].items():
            if metric in ungated or not isinstance(values.get(lang), (int, float)):
                continue
            comparable += 1
            cat = cats.get(f"{metric}/{lang}")
            if cat in open_cats:
                open_n += 1
                open_cells.append(f"{metric} ({cat})")
            elif cat:
                variation += 1
        if comparable:
            langs[lang] = {"comparable": comparable, "open": open_n, "variation": variation}
            if open_cells:
                langs[lang]["open_cells"] = sorted(open_cells)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "engine_commit": d.get("engine_commit", ""),
                "source": "keyword-rosetta docs/bias_data.json",
                "languages": langs,
            },
            indent=1,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )


GROUND_TRUTH = TESTS / "cobol_mainframe" / "ground_truth_ledger.json"
TIER_ORDER = ("draft", "sample_verified", "llm_verified", "cross_verified", "human_signed")


@dataclass(frozen=True)
class KeySubset:
    """The rows of one ledger field that a stat is actually about, counted in the answer keys themselves.

    WHY. A ledger field can answer more than one question at once: `JCL job flow` holds a row per JOB card, per EXEC
    step and per DD statement, but the functions stat asks only about the steps. Quoting 1,784 job-flow rows in the
    functions column would overstate what was checked about JCL's units.

    WHEN IT IS SAFE. Only when the whole field matched exactly in the ledger (tp == truth == got, no mismatch listed):
    if every row matched, so did every subset of them, and 100% / 100% over the smaller count is the same claim, told
    straight. The moment a field has one disagreement the subset is dropped and the whole field is reported with its
    real numbers, so a subset can never hide a miss."""

    field: str  # the ledger field this replaces the count of
    section: str  # the answer key's own section, e.g. job_flow
    rows: str  # the list inside each of that section's entries
    pick: Callable[[dict], bool]  # which of those rows this stat is about
    what: str  # how the cell names them


@dataclass(frozen=True)
class LedgerStat:
    """One (language, stat) cell served by the mainframe answer key: which ledger fields answer that stat's question."""

    lang: str
    stat: str
    fields: tuple[str, ...]
    what: str
    unit: str
    subset: KeySubset | None = None


# Which answer-key evidence stands in for a stat a parser cannot check. A real tree-sitter or analyser measurement is
# never overridden (load_all uses setdefault): this only fills cells that would otherwise read "not measured" while
# the key has been checking them all along. Every field named here is in tests/cobol_mainframe/ground_truth_ledger.json.
LEDGER_STATS = (
    LedgerStat("cobol", "functions", ("units",), "paragraphs and sections", "units"),
    LedgerStat("cobol", "calls", ("intra-program edges",), "PERFORM and GO TO edges inside a program", "edges"),
    LedgerStat("cobol", "imports", ("copybook paths",), "COPY members resolved to a file", "copybook paths"),
    LedgerStat(
        "jcl",
        "functions",
        ("JCL job flow",),
        "EXEC steps -- the unit JCL's func_start rule extracts",
        "steps",
        KeySubset("JCL job flow", "job_flow", "rows", lambda r: r.get("kind") == "STEP", "EXEC steps"),
    ),
    LedgerStat(
        "jcl",
        "calls",
        ("JCL job flow", "JCL runner programs"),
        "each step's EXEC PGM= / PROC edge, plus the program a runner step runs -- IKJEFT01 SYSTSIN, DFSRRC00 PARM",
        "edges",
        KeySubset(
            "JCL job flow",
            "job_flow",
            "rows",
            lambda r: r.get("kind") == "STEP" and bool(r.get("pgm") or r.get("proc")),
            "steps naming a program or a procedure",
        ),
    ),
    LedgerStat(
        "jcl",
        "imports",
        ("JCL resolved DSNs",),
        "DD bindings with their symbolic-parameter-resolved DSN: what a job pulls in, JCL's dependency edge",
        "DD bindings",
    ),
    LedgerStat(
        "bms",
        "functions",
        ("BMS screen fields",),
        "DFHMDI maps -- the unit BMS's func_start rule extracts",
        "maps",
        KeySubset("BMS screen fields", "bms_maps", "fields", lambda r: r.get("kind") == "map", "maps"),
    ),
    LedgerStat(
        "csd",
        "functions",
        ("CSD resources",),
        "DEFINE TRANSACTION resources -- the unit CSD's func_start rule extracts",
        "transactions",
        KeySubset(
            "CSD resources",
            "csd_decks",
            "resources",
            lambda r: r.get("resource_type") == "TRANSACTION",
            "DEFINE TRANSACTION resources",
        ),
    ),
    LedgerStat(
        "pli",
        "calls",
        ("PL/I call sites",),
        "CALLs leaving the program, and EXEC CICS LINK / XCTL / RETURN, START and RUN TRANSID",
        "call sites",
    ),
)


def key_subset_count(sub: KeySubset, keys_dir: Path | None = None) -> int:
    """How many of the answer keys' own rows a subset is about. Truth side only: the engine's score for them comes
    from the ledger, which is why a subset is read only when its field matched exactly."""
    keys_dir = ANSWER_KEY_DIR if keys_dir is None else keys_dir
    total = 0
    for path in sorted(keys_dir.glob("*.json")) if keys_dir.exists() else []:
        key = json.loads(path.read_text(encoding="utf-8"))
        for entry in (key.get(sub.section) or {}).values():
            total += sum(1 for row in (entry.get(sub.rows) or []) if isinstance(row, dict) and sub.pick(row))
    return total


def ground_truth_stats(ledger: Path = GROUND_TRUTH, keys_dir: Path | None = None) -> dict[str, dict[str, Stat]]:
    """{stat: {language: Stat}} from the mainframe ground-truth ledger: the engine against hand-built answer keys that
    a separately written reader drafted and blind LLM reviewers re-read. Summed over the keyed corpora."""
    keys_dir = ANSWER_KEY_DIR if keys_dir is None else keys_dir
    data = _read(ledger)
    if not data:
        return {}
    corpora = data.get("corpora", {})
    programs = sum(
        (rec["scoreboard"].get("program_id") or {}).get("engine", {}).get("truth", 0)
        for rec in corpora.values()
        if (rec.get("scoreboard", {}).get("program_id") or {}).get("engine")
    )
    out: dict[str, dict[str, Stat]] = {}
    for spec in LEDGER_STATS:
        got = tp = truth = 0
        seen: set[str] = set()
        tiers: set[str] = set()
        by_field: dict[str, int] = {}
        for name, rec in corpora.items():
            for fld in spec.fields:
                row = rec.get("scoreboard", {}).get(fld)
                if not row or not row.get("engine"):
                    continue
                e = row["engine"]
                got, tp, truth = got + e["got"], tp + e["tp"], truth + e["truth"]
                by_field[fld] = by_field.get(fld, 0) + e["truth"]
                seen.add(name)
                tiers.add(row["truth"])
        if not truth:
            continue
        weakest = min(tiers, key=TIER_ORDER.index)
        exact = tp == truth == got  # every listed fact matched, nothing extra reported
        n, unit, what = truth, spec.unit, spec.what
        detail = [
            ("Answer key", f"{tp:,} of {truth:,} matched; {got:,} reported ({', '.join(sorted(by_field))})"),
        ]
        if spec.lang == "cobol":
            detail.append(("Keyed corpora", f"{len(seen)} corpora, {programs} programs"))
        if spec.subset and exact and spec.subset.field in by_field:
            counted = key_subset_count(spec.subset, keys_dir)
            n = counted + sum(v for f, v in by_field.items() if f != spec.subset.field)
            detail.append(
                (
                    "Counted",
                    f"{counted:,} {spec.subset.what} of the field's {by_field[spec.subset.field]:,} "
                    f"{spec.subset.field} rows; the whole field matched exactly, so these did too",
                )
            )
        elif spec.subset:
            unit = f"{spec.subset.field} rows"
            what += f" -- counted as whole {spec.subset.field} rows, because that field has a disagreement"
        metrics = [(k, v) for k, v in (("precision", _ratio(tp, got)), ("recall", _ratio(tp, truth))) if v is not None]
        out.setdefault(spec.stat, {})[spec.lang] = Stat(
            metrics=metrics,
            n=n,
            unit=unit,
            method="answer-key",
            reference=f"answer key over {len(seen)} corpora ({what}); weakest tier {weakest}",
            source="tests/cobol_mainframe/ground_truth_ledger.json",
            extra={"detail": detail, "weakest": weakest},
        )
    return out


LLM_READ_GLOB = "llm_read_baseline_*.json"
# (stat, baseline section, unit, what the readers listed)
LLM_READ_STATS = (
    ("functions", "functions", "routines", "routine entries"),
    ("calls", "calls", "call sites", "call sites"),
)


def llm_read_stats(tests_dir: Path = TESTS) -> dict[str, dict[str, Stat]]:
    """{stat: {lang: Stat}} from tests/llm_read_baseline_<lang>.json: the engine graded against blind LLM readers'
    keys, for a language no parser or analyser can check. Pooled over every reader; one card row per model.

    A baseline section holds, per model, `truth` (items the readers listed, inside the contract), `matched` (of those,
    found by the engine) and optionally `reported` (what the engine produced over the same files, for precision)."""
    out: dict[str, dict[str, Stat]] = {}
    for path in sorted(tests_dir.glob(LLM_READ_GLOB)):
        lang = path.stem.removeprefix("llm_read_baseline_")
        b = _read(path)
        if not b:
            continue
        readers = b.get("readers", {})
        for stat, section, unit, what in LLM_READ_STATS:
            by_model = b.get(section) or {}
            truth = sum(r["truth"] for r in by_model.values())
            if not truth:
                continue
            matched = sum(r["matched"] for r in by_model.values())
            reported = sum(r.get("reported", 0) for r in by_model.values())
            metrics = [
                (k, v)
                for k, v in (
                    ("precision", _ratio(matched, reported) if reported else None),
                    ("recall", _ratio(matched, truth)),
                )
                if v is not None
            ]
            detail = [
                (
                    readers.get(model, {}).get("model", model),
                    f"{r['matched']:,} of {r['truth']:,} {what} matched"
                    + (f"; {r['reported']:,} reported" if r.get("reported") else "")
                    + f" ({readers.get(model, {}).get('keys', '?')} keys, {readers.get(model, {}).get('files', '?')} files)",
                )
                for model, r in by_model.items()
            ]
            detail += [(k, v) for k, v in (b.get("detail", {}).get(section) or {}).items()]
            out.setdefault(stat, {})[lang] = Stat(
                metrics=metrics,
                n=truth,
                unit=unit,
                method="llm-read",
                reference=f"blind LLM readers' keys ({', '.join(r.get('model', m) for m, r in readers.items())}) on {b.get('corpus', 'its corpus')}",
                source=f"tests/{path.name}",
                extra={"detail": detail},
            )
    return out


# (baseline section, answer-key field) for the answer-key column of a language graded by blind LLM readers.
LLM_READ_KEY_FIELDS = (("functions", "routines"), ("calls", "call sites"), ("transfers", "jump sites"))


def llm_read_answer_key_stats(tests_dir: Path = TESTS) -> dict[str, Stat]:
    """{language: Stat} for the answer-key column from tests/llm_read_baseline_<lang>.json: the readers' blind keys ARE
    the answer key for a language with no reader and no parser (AGC). Every fact is one model's reading of the source,
    so every field sits at tier llm_verified. The files both models read are not counted cross_verified: that tier
    needs every reader-vs-reader disagreement settled against the source, and the baseline does not record that.
    Facts are pooled per model, as on the functions and calls cells: a file both models read counts once per key.
    Precision is given only when every field records what the engine reported."""
    out: dict[str, Stat] = {}
    for path in sorted(tests_dir.glob(LLM_READ_GLOB)):
        lang = path.stem.removeprefix("llm_read_baseline_")
        b = _read(path)
        if not b:
            continue
        rows = []
        for section, fld in LLM_READ_KEY_FIELDS:
            by_model = b.get(section) or {}
            truth = sum(r["truth"] for r in by_model.values())
            if not truth:
                continue
            has_got = all("reported" in r for r in by_model.values())
            rows.append(
                {
                    "field": fld,
                    "truth": truth,
                    "tp": sum(r["matched"] for r in by_model.values()),
                    "got": sum(r["reported"] for r in by_model.values()) if has_got else None,
                    "tiers": {"llm_verified": truth},
                    "by_design": False,
                }
            )
        if not rows:
            continue
        truth = sum(r["truth"] for r in rows)
        tp = sum(r["tp"] for r in rows)
        got = None if any(r["got"] is None for r in rows) else sum(r["got"] for r in rows)
        metrics = [
            (k, v)
            for k, v in (("precision", _ratio(tp, got) if got else None), ("recall", _ratio(tp, truth)))
            if v is not None
        ]
        readers = b.get("readers", {})
        reader_rows = [
            (
                "Readers" if i == 0 else "",
                f"{r.get('model', m)}: {r.get('keys', '?')} keys over {r.get('files', '?')} files",
            )
            for i, (m, r) in enumerate(readers.items())
        ]
        files_read = b.get("files_read") or {}
        if files_read.get("both_models"):
            reader_rows.append(
                (
                    "Overlap",
                    f"{files_read['both_models']} of {files_read.get('all', '?')} files read by both models; "
                    + "not counted cross-verified (their disagreements are not all ruled against the source)",
                )
            )
        out[lang] = Stat(
            metrics=metrics,
            n=truth,
            unit="facts",
            method="llm-read",
            reference=f"blind LLM readers' keys ({', '.join(r.get('model', m) for m, r in readers.items())}) on "
            + f"{b.get('corpus', 'its corpus')}, {len(rows)} fields; weakest tier llm_verified",
            source=f"tests/{path.name}",
            extra={
                "tiers": {"llm_verified": truth},
                "fields": rows,
                "corpora": 1,
                "weakest": "llm_verified",
                "sample": None,
                "readers": reader_rows,
            },
        )
    return out


# Which language each ledger field is evidence for. A field not listed here belongs to cobol: COBOL itself and the CICS,
# IMS, MQ and Db2 calls inside it.
ANSWER_KEY_FIELDS = {
    "jcl": ("JCL job flow", "JCL resolved DSNs", "JCL runner programs", "DD names", "job submissions"),
    "bms": ("BMS screen fields", "symbolic maps"),
    "csd": ("CSD resources",),
    "pli": ("PL/I call sites", "PL/I data moves", "PL/I layouts", "PL/I record fields"),
    "db2_sql": ("DB2 table access", "DB2 table columns"),
}
# The engine's "dead" flag means unreferenced by name, the key's means unreachable: a different question, so these two
# fields are listed on the sheet but left out of the aggregate (ledger cause engine_dead_is_unreferenced_by_name).
BY_DESIGN_FIELDS = frozenset({"dead", "dead (non-trivial)"})
TIER_FILL = {
    "human_signed": chart_scale.LADDER[6],
    "cross_verified": chart_scale.BLUE,
    "llm_verified": chart_scale.GREEN,
    "sample_verified": chart_scale.AMBER,
    "draft": chart_scale.NO_SCORE,
}
TIER_BAR = ("draft", "sample_verified", "llm_verified", "cross_verified")  # least checked first, left to right
TIER_SHORT = {
    "human_signed": "signed",
    "cross_verified": "cross",
    "llm_verified": "LLM",
    "sample_verified": "sample",
    "draft": "draft",
}


ANSWER_KEY_DIR = TESTS / "cobol_mainframe" / "answer_key"
# Which sample_census sections in the answer keys review which language's facts. A section whose result is nested
# (no direct `asked`) is skipped, so every number here is one a key records directly.
SAMPLE_SECTIONS = {
    "bms": ("bms",),
    "jcl": ("dsns",),
    "pli": ("pli_calls", "pli_layouts", "pli_moves", "pli_resources", "pli_uow"),
    "cobol": ("data_moves", "layouts", "records"),
}


def upper_bound_95(errors: int, n: int) -> float:
    """One-sided 95% upper bound on an error rate from `errors` in `n` items: what a sample does and does not prove.
    The same formula as tests/tools/cross_verify_sections.py (exact for zero errors, a Wilson bound otherwise), so a
    pooled figure here agrees with each key's own."""
    if n == 0:
        return 1.0
    if errors == 0:
        return 1 - 0.05 ** (1 / n)
    z, p = 1.645, errors / n
    return min(1.0, (p + z * z / (2 * n) + z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5) / (1 + z * z / n))


def sample_review(keys_dir: Path = ANSWER_KEY_DIR) -> dict[str, dict]:
    """{language: {asked, key_errors, upper_bound_95, sections}}: what blind reviewers were asked about a sample of each
    key's facts and how many errors they found. The counts are findings against the key AS FIRST DRAFTED (a reader
    defect found by a census was fixed afterwards), so the bound is a conservative one for the key as it is now."""
    out: dict[str, dict] = {}
    if not keys_dir.exists():
        return out
    owner = {sec: lang for lang, secs in SAMPLE_SECTIONS.items() for sec in secs}
    for path in sorted(keys_dir.glob("*.json")):
        sc = json.loads(path.read_text(encoding="utf-8")).get("sample_census") or {}
        for sec, v in sc.items():
            lang = owner.get(sec)
            if lang is None or not isinstance(v, dict):
                continue
            res = (
                v
                if "asked" in v
                else (v.get("sampled") if isinstance(v.get("sampled"), dict) and "asked" in v["sampled"] else None)
            )
            if not res:
                continue
            a = out.setdefault(lang, {"asked": 0, "key_errors": 0, "sections": {}})
            sec_row = a["sections"].setdefault(sec, {"asked": 0, "key_errors": 0})
            for tgt in (a, sec_row):
                tgt["asked"] += int(res["asked"])
                tgt["key_errors"] += int(res.get("key_errors", 0))
    for a in out.values():
        a["upper_bound_95"] = round(upper_bound_95(a["key_errors"], a["asked"]), 5)
        for r in a["sections"].values():
            r["upper_bound_95"] = round(upper_bound_95(r["key_errors"], r["asked"]), 5)
    return out


# Which section_census suites re-read which language's facts; every other suite, and cross_verification, is COBOL.
REVIEW_SUITES = {
    "bms": "bms",
    "csd": "csd",
    "db2cols": "db2_sql",
    "dsns": "jcl",
    "runners": "jcl",
    "plicalls": "pli",
    "plilayouts": "pli",
    "plimoves": "pli",
    "pliresources": "pli",
    "pliuow": "pli",
}


def review_provenance(keys_dir: Path = ANSWER_KEY_DIR) -> dict[str, dict]:
    """{language: {batches, made_by, models}} for the signed blind reviews (#9240). A language with no signed batch
    that records how it was made is left out; its earlier batches count as `not recorded` once one does."""
    out: dict[str, dict] = {}
    for path in sorted(keys_dir.glob("*.json")) if keys_dir.exists() else []:
        key = json.loads(path.read_text(encoding="utf-8"))
        records = [("cobol", r) for r in key.get("cross_verification", [])]
        records += [(REVIEW_SUITES.get(r.get("suite"), "cobol"), r) for r in key.get("section_census", [])]
        for lang, rec in records:
            a = out.setdefault(lang, {"batches": 0, "made_by": {}, "models": set()})
            review = rec.get("review") or {}
            how = review.get("made_by", "not recorded")
            a["batches"] += 1
            a["made_by"][how] = a["made_by"].get(how, 0) + 1
            if review.get("model"):
                a["models"].add(review["model"])
    return {lang: dict(a, models=sorted(a["models"])) for lang, a in out.items() if a["models"]}


def _review_text(r: dict) -> str:
    order = ("read", "grep", "script", "not recorded")
    mix = ", ".join(f"{r['made_by'][how]} {how}" for how in order if how in r["made_by"])
    return f"{r['batches']} signed batches: {mix}; model ids: {', '.join(r['models'])}"


def answer_key_stats(ledger: Path = GROUND_TRUTH, keys_dir: Path = ANSWER_KEY_DIR) -> dict[str, Stat]:
    """{language: Stat} from the ground-truth ledger: the engine against hand-built answer keys (a separately written
    reader plus blind LLM review), summed over the keyed corpora. Each field carries the tier of the weakest review
    behind it, so the bar shows how much of the evidence is cross-verified and how much is still a draft."""
    data = _read(ledger)
    if not data:
        return {}
    owner = {fld: lang for lang, flds in ANSWER_KEY_FIELDS.items() for fld in flds}
    samples = sample_review(keys_dir)
    reviews = review_provenance(keys_dir)
    acc: dict[str, dict[str, dict]] = {}
    corpora_by_lang: dict[str, set[str]] = {}
    for corpus, rec in data.get("corpora", {}).items():
        for fld, row in rec.get("scoreboard", {}).items():
            e = row.get("engine")
            if not e or not e.get("truth"):
                continue
            lang = owner.get(fld, "cobol")
            a = acc.setdefault(lang, {}).setdefault(fld, {"truth": 0, "tp": 0, "got": 0, "tiers": {}})
            a["truth"] += e["truth"]
            a["tp"] += e["tp"]
            a["got"] += e["got"]
            a["tiers"][row["truth"]] = a["tiers"].get(row["truth"], 0) + e["truth"]
            corpora_by_lang.setdefault(lang, set()).add(corpus)
    out: dict[str, Stat] = {}
    for lang, fields in acc.items():
        counted = {f: a for f, a in fields.items() if f not in BY_DESIGN_FIELDS}
        truth = sum(a["truth"] for a in counted.values())
        if not truth:
            continue
        tp = sum(a["tp"] for a in counted.values())
        got = sum(a["got"] for a in counted.values())
        tiers: dict[str, int] = {}
        for a in counted.values():
            for t, n in a["tiers"].items():
                tiers[t] = tiers.get(t, 0) + n
        weakest = min((t for t, n in tiers.items() if n), key=TIER_ORDER.index)
        metrics = [(k, v) for k, v in (("precision", _ratio(tp, got)), ("recall", _ratio(tp, truth))) if v is not None]
        rows = [
            {
                "field": f,
                "truth": a["truth"],
                "tp": a["tp"],
                "got": a["got"],
                "tiers": a["tiers"],
                "by_design": f in BY_DESIGN_FIELDS,
            }
            for f, a in sorted(fields.items(), key=lambda kv: -kv[1]["truth"])
        ]
        out[lang] = Stat(
            metrics=metrics,
            n=truth,
            unit="facts",
            method="answer-key",
            reference=f"answer key over {len(corpora_by_lang[lang])} corpora, {len(counted)} field{'' if len(counted) == 1 else 's'}; weakest tier {weakest}",
            source="tests/cobol_mainframe/ground_truth_ledger.json",
            extra={
                "tiers": tiers,
                "fields": rows,
                "corpora": len(corpora_by_lang[lang]),
                "weakest": weakest,
                "sample": samples.get(lang),
            },
        )
        if lang in reviews:
            out[lang].extra["reviews"] = reviews[lang]
    return out


LOADERS = {
    "detection": detection_stats,
    "functions": functions_stats,
    "calls": calls_stats,
    "imports": imports_stats,
    "keywords": keywords_stats,
    "rosetta": rosetta_stats,
    "answer_key": answer_key_stats,
}


def load_all() -> tuple[list[str], dict[str, dict[str, Stat]]]:
    import graph_coverage_chart as gcc

    langs = gcc.all_languages()
    stats = {name: fn() for name, fn in LOADERS.items()}
    for extra in (ground_truth_stats(), llm_read_stats()):
        for stat, by_lang in extra.items():
            for lang, st in by_lang.items():
                stats[stat].setdefault(lang, st)  # never replace an independent tree-sitter / analyser measurement
    for lang, st in llm_read_answer_key_stats().items():
        stats["answer_key"].setdefault(lang, st)  # a hand-built answer key, where one exists, comes first
    return langs, stats


# ----------------------------------------------------------------------------- notes


# Which rule in the engine's own language standard decides that a stat is a question this language does not have.
# A standard states what it does not track (each language status page's "What GitGalaxy explicitly does not track"):
# BMS and CSD define no `calls_out`, CLIST and Easytrieve no `import`, a pure data format no `func_start`. The engine
# therefore reports none of those facts for that language, so there is nothing a reference could disagree with.
STANDARD_RULE = {"functions": "func_start", "calls": "calls_out", "imports": "import"}
STANDARD_WHY = {
    "functions": "it extracts no functions from this language, so there is nothing to find or to miss",
    "calls": "nothing in this language calls anything, so there is no call link to draw",
    "imports": "nothing in this language names another file to pull in, so there is no import edge to draw",
}


@cache
def standard_not_applicable() -> dict[str, dict[str, str]]:
    """{language: {stat: why}} read from the engine's language standards: the stats a language cannot have."""
    from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

    out: dict[str, dict[str, str]] = {}
    for lang, definition in LANGUAGE_DEFINITIONS.items():
        rules = definition.get("rules", {})
        for stat, rule in STANDARD_RULE.items():
            if rules.get(rule) is None:
                out.setdefault(lang, {})[stat] = (
                    f"the engine's language standard for {lang} defines no `{rule}` rule, so {STANDARD_WHY[stat]} "
                    "(gitgalaxy/standards/language_standards/languages/, and the 'What GitGalaxy explicitly does not "
                    "track' block on the language's status page where it has one)."
                )
    return out


def load_notes(notes_dir: Path = NOTES_DIR, derived: dict[str, dict[str, str]] | None = None) -> dict[str, dict]:
    """The hand-written notes, with each language's machine-read `not_applicable` table merged in. A hand-written
    reason wins: the standard can say a stat is absent, the note says why that is the right answer for this language."""
    out: dict[str, dict] = {}
    if notes_dir.exists():
        for p in sorted(notes_dir.glob("*.toml")):
            out[p.stem] = tomllib.loads(p.read_text(encoding="utf-8"))
    for lang, na in (standard_not_applicable() if derived is None else derived).items():
        table = out.setdefault(lang, {}).setdefault("not_applicable", {})
        for stat, why in na.items():
            table.setdefault(stat, why)
    return out


def not_applicable(name: str, note: dict) -> str:
    """Why this stat is not a question for this language, or "" when it is one."""
    return (note.get("not_applicable") or {}).get(name, "")


def validate(stats: dict[str, dict[str, Stat]], notes: dict[str, dict]) -> list[str]:
    """Problems that fail the build: a method outside the vocabulary, an ensemble / llm-read stat with no note, an
    unknown stat in a note, or a stat that is both measured and declared not applicable."""
    bad = []
    for name, by_lang in stats.items():
        for lang, s in by_lang.items():
            if s.method not in METHODS:
                bad.append(f"{lang}/{name}: method {s.method!r} is not in the vocabulary")
            if s.method in NEEDS_NOTE and not notes.get(lang, {}).get("stat_notes", {}).get(name):
                bad.append(f"{lang}/{name}: method {s.method} needs a note naming its components and rule")
            if not_applicable(name, notes.get(lang, {})):
                bad.append(f"{lang}/{name}: declared not applicable, but it is measured ({s.method}, {s.source})")
    for lang, note in notes.items():
        bad.extend(f"notes/{lang}.toml: unknown stat {key!r}" for key in note.get("stat_notes", {}) if key not in STATS)
        bad.extend(
            f"notes/{lang}.toml: unknown stat {key!r} under [not_applicable]"
            for key in note.get("not_applicable", {})
            if key not in STATS
        )
    return bad


# ----------------------------------------------------------------------------- text rendering


def fmt_n(s: Stat) -> str:
    return f"{s.n:,} {s.unit}" if s.n else ""


def cell_text(name: str, s: Stat | None, note: dict | None = None) -> str:
    """One cell in words. A stat this language cannot have reads `n/a`; a number no parser or person checked
    carries a star."""
    if s is None:
        return "n/a" if note and not_applicable(name, note) else "not measured"
    text = _cell_value(name, s)
    return text if text == "not measured" else text + star(s)


def _cell_value(name: str, s: Stat) -> str:
    if name == "keywords":
        e = s.extra
        if not e["scored"]:
            return f"decoy test only ({e['decoy_only']})" if e["decoy_only"] else "not measured"
        parts = [f"{c} {lbl}" for c, lbl in zip(e["bins"], KW_LABELS, strict=True) if c]
        text = f"{e['scored']} of {e['defined']} families: " + ", ".join(parts)
        return text + (f"; {e['decoy_only']} more decoy-tested only" if e["decoy_only"] else "")
    if name == "rosetta":
        e = s.extra
        return f"{e['comparable'] - e['open']} of {e['comparable']} passed, {e['open']} failed"
    if name == "answer_key":
        e = s.extra
        total = sum(e["tiers"].values())
        cross = (
            round(100 * (e["tiers"].get("cross_verified", 0) + e["tiers"].get("human_signed", 0)) / total)
            if total
            else 0
        )
        agree = " / ".join(f"{v:g}% {k}" for k, v in s.metrics)
        text = f"{agree}; {cross}% of {total:,} facts cross-verified, weakest tier {e['weakest']}"
        if e.get("sample"):
            sm = e["sample"]
            text += f"; blind review of {sm['asked']:,} sampled items found {sm['key_errors']} key errors (at most {100 * sm['upper_bound_95']:.1f}% at 95%)"
        return text
    return " / ".join(f"{v:g}% {k}" for k, v in s.metrics)


def render_sheet(lang: str, stats: dict[str, dict[str, Stat]], note: dict) -> str:
    lines = [f"# {lang}", "", f"Context: {note.get('context', 'unclassified')}", ""]
    ceil = note.get("ceiling")
    if ceil:
        lines += ["## What was possible", ""]
        if ceil.get("status", "unconfirmed") == "unconfirmed":
            lines += ["> Unconfirmed: these statements are a draft until the search log is signed off.", ""]
        for key, label in (
            ("parsers", "Parsers found"),
            ("corpus", "Public corpus"),
            ("reference_analyser", "Reference analyser"),
            ("best_method", "Best method"),
            ("why", "Why"),
            ("searched_on", "Searched on"),
        ):
            if ceil.get(key):
                lines.append(f"- **{label}:** {ceil[key]}")
        lines.append("")
    lines += ["## Measured", "", "| stat | value | sample | method | against | source |", "|---|---|---|---|---|---|"]
    for name in STATS:
        s = stats[name].get(lang)
        if s is None:
            lines.append(f"| {STAT_TITLE[name]} | {'n/a' if not_applicable(name, note) else 'not measured'} | | | | |")
            continue
        lines.append(
            f"| {STAT_TITLE[name]} | {cell_text(name, s, note)} | {fmt_n(s)} | {s.method} | {s.reference} | `{s.source}` |"
        )
    if any(llm_only(stats[name].get(lang)) for name in STATS):
        lines += ["", STAR_NOTE]
    na = [(STAT_TITLE[name], not_applicable(name, note)) for name in STATS if not_applicable(name, note)]
    if na:
        lines += [
            "",
            "## Not applicable",
            "",
            "Not a gap in the evidence: these are questions this language does not have, so they are left out of the",
            f"count of stats ({coverage(lang, stats)} of {applicable(lang, note)} that apply are measured).",
            "",
        ]
        lines += [f"- **{title}:** {why}" for title, why in na]
    ak = stats["answer_key"].get(lang)
    if ak is not None:
        how = (
            [
                "The engine against blind LLM readers' answer keys: each reader read the source against a written contract",
                "without seeing the engine or the other readers, and each fact is one model's reading (tier llm_verified).",
                "The readers are LLMs, not people, and no field has a human sign-off. A file read by two models counts once",
                "per key.",
            ]
            if ak.method == "llm-read"
            else [
                "The engine against hand-built answer keys: a separately written reader drafted each key, and blind LLM reviewers",
                "re-read the source. The reviewers are LLMs, not people, and no field has a human sign-off. The tier is the",
                "weakest review behind a field in each corpus; the mix column counts facts per tier.",
            ]
        )
        lines += [
            "",
            "## Answer key fields",
            "",
            *how,
            "",
            "| field | facts | engine matched | engine reported | tier mix |",
            "|---|---|---|---|---|",
        ]
        for r in ak.extra["fields"]:
            mix = ", ".join(
                f"{n:,} {t}"
                for t, n in sorted(r["tiers"].items(), key=lambda kv: TIER_ORDER.index(kv[0]), reverse=True)
                if n
            )
            name = f"{r['field']} (differs by design, not in the aggregate)" if r["by_design"] else r["field"]
            got = "not recorded" if r["got"] is None else f"{r['got']:,}"
            lines.append(f"| {name} | {r['truth']:,} | {r['tp']:,} | {got} | {mix} |")
    if ak is not None and ak.extra.get("sample"):
        sm = ak.extra["sample"]
        lines += [
            "",
            "### How much of the key was re-read",
            "",
            "For the large fields a blind reviewer re-read a sample of the key's facts, not every fact. The error counts are",
            "findings against the key **as first drafted**: where a review found a reader defect, it was fixed afterwards, so",
            "the bound is a conservative one for the key as it is now. A sample bounds the key's error rate; it does not prove",
            "the unsampled facts correct.",
            "",
            "| section | items asked | key errors | upper bound on key error (95%) |",
            "|---|---|---|---|",
        ]
        for name, r in sorted(sm["sections"].items()):
            lines.append(f"| {name} | {r['asked']:,} | {r['key_errors']} | {100 * r['upper_bound_95']:.2f}% |")
        lines.append(
            f"| **all** | **{sm['asked']:,}** | **{sm['key_errors']}** | **{100 * sm['upper_bound_95']:.2f}%** |"
        )
    if ak is not None and ak.extra.get("reviews"):
        lines += ["", "### How the blind reviews were made", "", _review_text(ak.extra["reviews"]) + "."]
    notes = note.get("stat_notes", {})
    if notes:
        lines += ["", "## Notes", ""]
        lines += [f"- **{STAT_TITLE[k]}:** {v}" for k, v in notes.items() if k in STATS]
    lines += ["", "[All languages](README.md)", ""]
    return "\n".join(lines)


COVERAGE_MIN = 4  # measured on at least this many of the stats: "well measured"


def coverage(lang: str, stats: dict[str, dict[str, Stat]]) -> int:
    """How many of the stats have a measurement. A decoy-only keyword stat is not a measurement against a parser."""
    n = 0
    for name in STATS:
        s = stats[name].get(lang)
        if s is None or (name == "keywords" and not s.extra["scored"]):
            continue
        n += 1
    return n


def applicable(lang: str, note: dict) -> int:
    """How many of the stats are questions this language has at all."""
    return sum(1 for name in STATS if not not_applicable(name, note))


def coverage_text(lang: str, stats: dict[str, dict[str, Stat]], note: dict, short: bool = False) -> str:
    """ "4 of 7 stats", or "4 of 5 stats that apply (2 n/a)" when the language cannot have some of them.
    `short` is the matrix's own label, which has one 122px column to say the same thing."""
    app = applicable(lang, note)
    measured = coverage(lang, stats)
    if app == len(STATS):
        return f"{measured} of {len(STATS)} stats"
    if short:
        return f"{measured} of {app} stats, {len(STATS) - app} n/a"
    return f"{measured} of {app} stats that apply ({len(STATS) - app} n/a)"


def split_by_coverage(langs: list[str], stats: dict[str, dict[str, Stat]]) -> tuple[list[str], list[str]]:
    """(well measured, sparsely measured), each A to Z. This describes how much is measured, not how good it is."""
    well = sorted(lang for lang in langs if coverage(lang, stats) >= COVERAGE_MIN)
    sparse = sorted(lang for lang in langs if coverage(lang, stats) < COVERAGE_MIN)
    return well, sparse


LEGACY = "legacy/mainframe"


def split_groups(
    langs: list[str], stats: dict[str, dict[str, Stat]], notes: dict[str, dict]
) -> tuple[list[str], list[str], list[str]]:
    """(well measured, legacy/mainframe, sparsely measured), each A to Z. Legacy is a hand-set context from the notes and
    is kept together whatever the coverage count, because their evidence is mostly hand-built answer keys."""
    legacy = sorted(lang for lang in langs if notes.get(lang, {}).get("context") == LEGACY)
    rest = [lang for lang in langs if lang not in set(legacy)]
    well = sorted(lang for lang in rest if coverage(lang, stats) >= COVERAGE_MIN)
    sparse = sorted(lang for lang in rest if coverage(lang, stats) < COVERAGE_MIN)
    return well, legacy, sparse


def _table(rows: list[str], stats: dict[str, dict[str, Stat]], notes: dict[str, dict]) -> list[str]:
    lines = [
        "| language | measured | context | " + " | ".join(STAT_TITLE[n] for n in STATS) + " |",
        "|---|---|---|" + "---|" * len(STATS),
    ]
    lines.extend(
        f"| [{lang}]({lang}.md) | {coverage_text(lang, stats, notes.get(lang, {}))} | {notes.get(lang, {}).get('context', 'unclassified')} | "
        + " | ".join(cell_text(n, stats[n].get(lang), notes.get(lang, {})) for n in STATS)
        + " |"
        for lang in rows
    )
    return [*lines, ""]


_NUMBER_WORD = {6: "Six", 7: "Seven", 8: "Eight"}


def render_index(langs: list[str], stats: dict[str, dict[str, Stat]], notes: dict[str, dict]) -> str:
    well, legacy, sparse = split_groups(langs, stats, notes)
    count = _NUMBER_WORD.get(len(STATS), str(len(STATS)))
    lines = [
        "# Language evidence sheets",
        "",
        f"{count} independent measurements per language, each with its own method and sample size. There is no overall score:",
        "a language's number says how it did against the best reference that exists for it, and the sheet says what that",
        "reference is. Modern languages are grouped by how many of the stats are measured, which says how much evidence",
        "exists and not how good the engine is; legacy and mainframe languages are kept together because most of their",
        "evidence is a hand-built answer key. Open a matrix image on its own (the raw SVG) and hover over or tab to a cell",
        "for its card: what it measures, every number with its sample, the method, the reference and the source.",
        "Generated by `tests/tools/language_sheets.py` from the committed baselines.",
        "",
        "Three things a cell can say. A number is a measurement, and a `*` after it means an LLM oracle was the only",
        "thing that checked it. `n/a` is a question this language does not have -- the engine's own standard draws no",
        "call link in BMS or CSD and no import edge in CLIST or Easytrieve -- and those stats leave the count, so a",
        "language is never marked down for a construct it lacks. `not measured` is the only one that means owed work:",
        "the engine reports these facts and nothing has checked them yet.",
        "",
        STAR_NOTE,
        "",
        f"## Measured on {COVERAGE_MIN} or more of the {len(STATS)} stats ({len(well)} languages)",
        "",
        "![Well-measured languages](matrix.svg)",
        "",
        "<details>",
        "<summary>The same table as text, with links to each sheet</summary>",
        "",
        *_table(well, stats, notes),
        "</details>",
        "",
        f"## Legacy and mainframe ({len(legacy)} languages)",
        "",
        "Few of these have a parser or compiler to compare against, so most of their evidence is the answer key: a key",
        "a separately written reader drafted and blind LLM reviewers re-read. The bar in the answer-key column shows how",
        "much of that is cross-verified and how much is still a draft, and the same key fills the functions, call-link and",
        "import cells where it answers that question (JCL's EXEC steps and their PGM / PROC edges, BMS's maps, CSD's",
        "transactions, PL/I's call sites, COBOL's paragraphs, edges and COPY members). Every one of those numbers carries",
        "a star: the reviewers are LLMs, not people, and no field has a human sign-off.",
        "AGC (Apollo 11) has no reader to draft a key, so its answer key is the keys blind Claude and Gemini readers wrote",
        "from the source (method `llm-read`, tier llm_verified).",
        "",
        "![Legacy and mainframe languages](matrix_legacy.svg)",
        "",
        "<details>",
        "<summary>The same table as text, with links to each sheet</summary>",
        "",
        *_table(legacy, stats, notes),
        "</details>",
        "",
        f"## Sparsely measured ({len(sparse)} languages)",
        "",
        f"Fewer than {COVERAGE_MIN} of the {len(STATS)} stats are measured. For many of these the sheet says why: no parser or",
        "reference tool exists, or the public corpus is small.",
        "",
        "<details>",
        "<summary>Chart of the sparsely measured languages</summary>",
        "",
        "![Sparsely measured languages](matrix_sparse.svg)",
        "",
        "</details>",
        "",
        "<details>",
        "<summary>The same table as text, with links to each sheet</summary>",
        "",
        *_table(sparse, stats, notes),
        "</details>",
        "",
    ]
    return "\n".join(lines)


# ----------------------------------------------------------------------------- hover cards
#
# Every matrix cell is a <g class="cell" tabindex="0"> holding a transparent hit rect, the cell's drawing and a plain
# <title> (the fallback for a viewer that cannot hover). The rich card is a separate <g class="card"> emitted after all
# the cells, so no later cell can paint over it (SVG has no z-index), and a CSS general-sibling rule per cell
# (#cN:hover ~ #kN) shows it. No script, no :has(), nothing external: GitHub serves a raw SVG with a CSP that allows
# inline style and no script. Shown inside <img> or a blob page nothing hovers, so the cell drawings carry the matrix.

MEASURES = {
    "detection": "How often the language detector gives a file of this language the right label (recall) and how often a file it labels this language really is (precision).",
    "functions": "How many of the functions the reference parser finds the engine also finds (recall), and how many functions the engine reports are real (precision).",
    "calls": "Whether the call links the engine draws agree with a reference: callee names against tree-sitter call nodes, or, where a compiler or analyser exists, the definition each call reaches.",
    "imports": "Whether the engine's import graph matches the import statements a parser reads: how many statements it links (recall) and how many of its edges are real (precision).",
    "keywords": "For each keyword family (branches, I/O, panics and so on), how well the language's rules find the constructs a parser labels, scored as the lower of recall and precision; families without a parser get decoy tests (comments, strings, word boundaries).",
    "rosetta": "Whether the engine's metrics for the same 12-probe program written in this language land inside the expected band against the other languages.",
    "answer_key": "How the engine's facts compare with an answer key: a hand-built key drafted by a separately written reader and re-read by blind LLM reviewers, or, for a language with no reader or parser (AGC), the keys blind LLM readers wrote from the source (no human sign-off either way).",
}
NOT_MEASURED_WHY = {
    "detection": "this language has no labelled files in the detection corpus (tests/detection_accuracy_baseline.json).",
    "functions": "there is no tree-sitter accuracy baseline for this language (tests/tree_sitter_accuracy_baseline_<language>.json).",
    "calls": "neither tree-sitter call nodes nor a compiler or analyser are registered as a reference for this language.",
    "imports": "the import-graph baseline has no row for this language.",
    "keywords": "no keyword family has a parser score or a decoy test for this language yet.",
    "rosetta": "this language is not in the keyword-rosetta snapshot.",
    "answer_key": "no hand-built answer key and no blind LLM readers' key covers this language.",
}


def _result_rows(name: str, s: Stat) -> list[tuple[str, str]]:
    return [
        ("Result", cell_text(name, s)),
        ("Sample", fmt_n(s) or "not recorded"),
        ("Method", s.method),
        ("Against", s.reference or "decoy tests only (no parser reference)"),
        ("Source", s.source),
    ]


def _keyword_rows(s: Stat) -> list[tuple[str, str]]:
    e = s.extra
    bins = ", ".join(f"{lbl}: {c}" for lbl, c in zip(KW_LABELS, e["bins"], strict=True))
    rows = [
        ("Bins", f"{bins} ({e['scored']} families scored by a parser)"),
        (
            "Decoy only",
            f"{e['decoy_only']} families checked only by decoy tests ({e['decoy_spec']} at the SOP-002 spec grade)",
        ),
        (
            "Untested",
            f"{max(e['defined'] - e['scored'] - e['decoy_only'], 0)} of {e['defined']} families with a rule have no test yet",
        ),
    ]
    for i, w in enumerate(e.get("weakest", [])):
        side = {"R": "recall, it misses constructs", "P": "precision, it fires where there is none"}[w["side"]]
        text = f"{w['family']} {w['score']:g}% (weaker side {w['side']}: {side}; {w['n']:,} oracle functions)"
        if w.get("planted") is not None:
            text += f"; planted test {w['planted']:g}%"
        rows.append(("Weakest 5" if i == 0 else "", text))
    if e.get("planted_families"):
        rows.append(("Planted tests", f"{e['planted_families']} families have a planted-construct (SOP-004) result"))
    return rows


def _rosetta_rows(s: Stat) -> list[tuple[str, str]]:
    e = s.extra
    passed = e["comparable"] - e["open"]
    rows = [
        (
            "Cells",
            f"{passed} of {e['comparable']} probe cells passed (in band, or out of band for an explained reason: {e['variation']}); {e['open']} failed",
        )
    ]
    names = e.get("open_cells")
    if e["open"] and names is None:
        rows.append(
            ("Failed", "names are not recorded in this snapshot; `language_sheets.py --refresh-rosetta` records them")
        )
    elif names:
        rows.extend(("Failed" if i == 0 else "", n) for i, n in enumerate(names[:5]))
        if len(names) > 5:
            rows.append(("", f"+{len(names) - 5} more"))
    return rows


def _answer_key_rows(s: Stat) -> list[tuple[str, str]]:
    e = s.extra
    tiers = ", ".join(
        f"{n:,} {t}" for t, n in sorted(e["tiers"].items(), key=lambda kv: TIER_ORDER.index(kv[0]), reverse=True) if n
    )
    rows = [("Tiers", f"{tiers} facts (weakest review behind each field, per corpus; {e['corpora']} corpora)")]
    for i, r in enumerate(e["fields"][:5]):
        by = "; differs by design, not counted" if r["by_design"] else ""
        got = "" if r["got"] is None else f", {r['got']:,} reported"
        rows.append(
            (
                "Fields" if i == 0 else "",
                f"{r['field']}: {r['tp']:,} of {r['truth']:,} matched{got}{by}",
            )
        )
    if len(e["fields"]) > 5:
        rows.append(("", f"+{len(e['fields']) - 5} more fields"))
    rows += e.get("readers", [])
    if e.get("reviews"):
        rows.append(("Reviews", _review_text(e["reviews"])))
    sm = e.get("sample")
    if sm:
        rows.append(
            (
                "Re-read sample",
                f"{sm['asked']:,} items asked, {sm['key_errors']} key errors as first drafted; key error at most "
                + f"{100 * sm['upper_bound_95']:.1f}% at 95% (a sample bounds the error; it does not prove the rest)",
            )
        )
    return rows


def _detail_rows(s: Stat) -> list[tuple[str, str]]:
    return s.extra.get("detail", [])


_EXTRA_ROWS = {"keywords": _keyword_rows, "rosetta": _rosetta_rows, "answer_key": _answer_key_rows}


def stat_card(name: str, lang: str, s: Stat | None, note: dict) -> Card:
    """What one matrix cell says on hover: what the stat measures, every number with its sample, the method, the
    reference, the source file and the hand-written note. A stat with no data says 'not measured' and why."""
    title = f"{STAT_TITLE[name]} for {lang}"
    rows = [("Measures", MEASURES[name])]
    note_text = note.get("stat_notes", {}).get(name)
    na = not_applicable(name, note)
    if s is None:
        why = na or NOT_MEASURED_WHY[name]
        rows += [("Result", "not applicable" if na else "not measured"), ("Why", note_text or why[0].upper() + why[1:])]
        best = note.get("ceiling", {}).get("best_method")
        if best and not na:
            rows.append(("Best method", best))
        return Card(title, rows)
    rows += _result_rows(name, s) + _EXTRA_ROWS.get(name, _detail_rows)(s)
    if llm_only(s):
        rows.append(("Oracle", STAR_NOTE.removeprefix("* ")[0].upper() + STAR_NOTE.removeprefix("* ")[1:]))
    if note_text:
        rows.append(("Note", note_text))
    return Card(title, rows)


CEILING_LABELS = (
    ("parsers", "Parsers found"),
    ("corpus", "Public corpus"),
    ("reference_analyser", "Reference"),
    ("best_method", "Best method"),
    ("why", "Why"),
    ("searched_on", "Searched on"),
)


def language_card(lang: str, stats: dict[str, dict[str, Stat]], note: dict) -> Card:
    rows = [
        ("Context", note.get("context", "unclassified")),
        ("Measured", f"{coverage_text(lang, stats, note)} (a count of what exists, not a grade)"),
    ]
    ceil = note.get("ceiling")
    if ceil:
        if ceil.get("status", "unconfirmed") == "unconfirmed":
            rows.append(("Status", "unconfirmed: a draft until the search log is signed off"))
        rows += [(label, ceil[key]) for key, label in CEILING_LABELS if ceil.get(key)]
    else:
        rows.append(("Possible", "no 'what was possible' note has been written for this language yet"))
    return Card(lang, rows)


def cell_title(name: str, lang: str, s: Stat | None, note: dict) -> str:
    """The plain-text fallback: one line, no markup."""
    if s is None:
        na = not_applicable(name, note)
        why = note.get("stat_notes", {}).get(name) or na or NOT_MEASURED_WHY[name]
        return f"{STAT_TITLE[name]}, {lang}: {'not applicable' if na else 'not measured'}. {why}"
    bits = [f"{STAT_TITLE[name]}, {lang}: {cell_text(name, s, note)}", fmt_n(s), f"method {s.method}"]
    if s.reference:
        bits.append(f"against {s.reference}")
    return "; ".join(b for b in bits if b) + f". Source {s.source}"


# ----------------------------------------------------------------------------- matrix svg

COLS = {
    "lang": 8,
    "detection": 130,
    "functions": 290,
    "calls": 450,
    "imports": 610,
    "keywords": 770,
    "rosetta": 960,
    "answer_key": 1120,
}
WIDTH = 1290
COL_W = 150
ROW_PLAIN, ROW_KW, ROW_AK = 38, 52, 64  # a row grows only when it carries a keyword bar or an answer-key bar
TOP = 86  # three legend rows (chips + Answer key bar at y=40, the explanatory line at y=56, the marks at y=70)


def _chips(x: int, y: int, s: Stat) -> list[str]:
    out, cx = [], x
    for label, pct in s.metrics:
        text = f"{pct:g}% {label[0]}"
        w = 8 + 6.4 * len(text)
        out.append(
            f'<rect x="{cx:.0f}" y="{y}" width="{w:.0f}" height="18" rx="4" fill="{chart_scale.fill(pct)}"/>'
            f'<text x="{cx + 6:.0f}" y="{y + 13}" font-size="11" fill="{chart_scale.ink(pct)}">{escape(text)}</text>'
        )
        cx += w + 4
    if llm_only(s) and s.metrics:  # the number stands on an LLM oracle alone; the legend says what that means
        out.append(f'<text x="{cx:.0f}" y="{y + 14}" font-size="13" fill="{GREY}" font-weight="700">{STAR}</text>')
    return out


def _bar(x: int, y: int, parts: list[tuple[int, str]], total: int) -> list[str]:
    out, cx = [], float(x)
    for count, fill in parts:
        if count <= 0 or total <= 0:
            continue
        w = COL_W * count / total
        out.append(f'<rect x="{cx:.1f}" y="{y}" width="{w:.1f}" height="9" fill="{fill}"/>')
        cx += w
    return out


def _row_height(lang: str, stats: dict[str, dict[str, Stat]]) -> int:
    k = stats["keywords"].get(lang)
    ak = stats["answer_key"].get(lang)
    if ak is not None:
        return ROW_AK if ak.extra.get("sample") else ROW_KW
    return ROW_KW if k and (k.extra["scored"] or k.extra["decoy_only"]) else ROW_PLAIN


HIT_COLS = ("lang", *STATS)


def _blank(x: int, y: int, na: str = "") -> list[str]:
    """An empty cell: `n/a` when the language cannot have this stat, `not measured` when it is owed."""
    text, fill = ("n/a", "#5c6470") if na else ("not measured", GREY)
    style = ' font-style="italic"' if na else ""
    return [f'<text x="{x}" y="{y + 14}" font-size="11" fill="{fill}"{style}>{text}</text>']


def _cell_art(name: str, y: int, s: Stat | None, note: dict | None = None) -> list[str]:
    """The drawing of one stat cell: what the matrix shows with no hover at all."""
    x = COLS[name]
    if s is None or (name == "keywords" and not (s.extra["scored"] or s.extra["decoy_only"])):
        return _blank(x, y, not_applicable(name, note or {}) if s is None else "")
    if name in ("detection", "functions", "calls", "imports"):
        return [*_chips(x, y, s), f'<text x="{x}" y="{y + 31}" font-size="10" fill="{GREY}">{escape(fmt_n(s))}</text>']
    e = s.extra
    if name == "keywords":
        # One bar over every family the language has a rule for, worst to best: not tested, then only a decoy test (SOP-001
        # and SOP-002 alike), then the parser scores from low to high.
        total = max(e["defined"], e["scored"] + e["decoy_only"], 1)
        segments = [
            (total - e["scored"] - e["decoy_only"], chart_scale.UNTESTED, ""),
            (e["decoy_only"], DECOY_GREY, "decoy"),
            *reversed(list(zip(e["bins"], KW_FILL, KW_LABELS, strict=True))),
        ]
        out = _bar(x, y + 3, [(count, fill) for count, fill, _label in segments], total)
        cx = float(x)  # each count sits under its own segment; a wide segment also names its range
        for count, _fill, label in segments:
            w = COL_W * count / total
            if label and w >= 9:
                out.append(
                    f'<text x="{cx + w / 2:.1f}" y="{y + 22}" font-size="11" font-weight="600" fill="#f0efec" text-anchor="middle">{count}</text>'
                )
            if label and w >= 40:
                out.append(
                    f'<text x="{cx + w / 2:.1f}" y="{y + 32}" font-size="9" fill="{GREY}" text-anchor="middle">{escape(label)}</text>'
                )
            cx += w
        caption = f"{e['scored']} parser + {e['decoy_only']} decoy of {e['defined']} families"
        out.append(f'<text x="{x}" y="{y + 44}" font-size="10" fill="{GREY}">{caption}</text>')
        return out
    if name == "rosetta":
        passed = e["comparable"] - e["open"]
        text = f"{e['open']} failed, {passed} passed" if e["open"] else f"{passed} of {e['comparable']} passed"
        return [
            *_bar(x, y + 3, [(e["open"], chart_scale.RED), (passed, chart_scale.BLUE)], e["comparable"]),
            f'<text x="{x}" y="{y + 24}" font-size="10" fill="#c9d1d9">{text}</text>',
        ]
    tiers = e["tiers"]  # answer key
    out = _chips(x, y, s)
    out += _bar(
        x,
        y + 23,
        [(tiers.get(t, 0), TIER_FILL[t]) for t in TIER_BAR],
        sum(tiers.values()),
    )
    out.append(
        f'<text x="{x}" y="{y + 44}" font-size="10" fill="{GREY}">{s.n:,} facts, {len(e["fields"])} field{"" if len(e["fields"]) == 1 else "s"}</text>'
    )
    if e.get("sample"):
        out.append(
            f'<text x="{x}" y="{y + 56}" font-size="10" fill="{GREY}">sample: key error &lt;= {100 * e["sample"]["upper_bound_95"]:.1f}% (95%)</text>'
        )
    return out


LEGEND_NOTE = (
    "p = precision, r = recall. Bars run worst to best. Keywords: every family the language has a rule for; dark = not "
    "tested yet; gray = only a decoy test, no score; colors = the score against a parser."
)
# The star and n/a line, short enough to sit on one row inside WIDTH (the drawn twin of STAR_NOTE).
LEGEND_MARKS = (
    "* an LLM oracle only: an answer key a separately written reader drafted and blind LLM reviewers re-read -- no "
    "parser, compiler or person confirmed it. n/a = a question this language does not have, not a gap."
)


def render_matrix_svg(rows: list[str], stats: dict[str, dict[str, Stat]], notes: dict[str, dict] | None = None) -> str:
    notes = notes or {}
    heights = [_row_height(lang, stats) for lang in rows]
    edges = [COLS[c] - 4 for c in HIT_COLS] + [WIDTH - 4]  # each hit rect runs from its column's edge to the next one's
    cells: list[str] = []
    layer = HoverLayer()
    y = TOP
    for r, (lang, rh) in enumerate(zip(rows, heights, strict=True)):
        note = notes.get(lang, {})
        cells.append(f'<line x1="8" y1="{y - 4}" x2="{WIDTH - 8}" y2="{y - 4}" stroke="{TRACK}"/>')
        for c, col in enumerate(HIT_COLS):
            cid = f"{r}_{c}"
            gap = 4 if c < len(HIT_COLS) - 1 else 0
            hit = (float(edges[c]), float(y - 4), float(edges[c + 1] - edges[c] - gap), float(rh))
            if col == "lang":
                art = [
                    f'<text x="{COLS["lang"]}" y="{y + 14}" font-size="13" fill="#f0efec" font-weight="600">{escape(lang)}</text>',
                    f'<text x="{COLS["lang"]}" y="{y + 28}" font-size="10" fill="{GREY}">{coverage_text(lang, stats, note, short=True)}</text>',
                ]
                card = language_card(lang, stats, note)
                title = f"{lang}: {note.get('context', 'unclassified')}, {coverage_text(lang, stats, note)} measured"
            else:
                s = stats[col].get(lang)
                art = _cell_art(col, y, s, note)
                card, title = stat_card(col, lang, s, note), cell_title(col, lang, s, note)
            cells.append(layer.cell(cid, title, hit, art, card))
        y += rh
    height, css, card_layer = layer.finish(
        WIDTH, TOP + sum(heights) + 8
    )  # a short matrix grows until its tallest card fits
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" font-family="Inter,system-ui,sans-serif" role="group" aria-label="Per-language evidence matrix">',
        f"<style>{css}</style>",
        f'<rect width="{WIDTH}" height="{height}" fill="#0f1117"/>',
    ]
    out.extend(
        f'<text x="{COLS[name]}" y="20" font-size="11" fill="{GREY}" font-weight="600">{STAT_TITLE[name].upper()}</text>'
        for name in STATS
    )
    out.append(f'<text x="{COLS["lang"]}" y="20" font-size="11" fill="{GREY}" font-weight="600">LANGUAGE</text>')
    lx = 8
    keys = ((chart_scale.UNTESTED, "not tested"), (chart_scale.NO_SCORE, "no score"), *chart_scale.SCALE)
    for color, lbl in keys:
        out.append(
            f'<rect x="{lx}" y="30" width="12" height="12" rx="3" fill="{color}" stroke="{chart_scale.NO_SCORE}"/>'
        )
        out.append(f'<text x="{lx + 17}" y="40" font-size="10.5" fill="#c9d1d9">{lbl}</text>')
        lx += 100
    out.append(
        f'<text x="8" y="56" font-size="10.5" fill="{GREY}">{LEGEND_NOTE}</text>'
    )  # own row: too long to share y=40
    out.append(f'<text x="8" y="70" font-size="10.5" fill="{GREY}">{LEGEND_MARKS}</text>')
    tx = 975
    out.append(f'<text x="{tx}" y="40" font-size="10.5" fill="{GREY}">Answer key bar:</text>')
    tx += 92
    for tier in TIER_BAR:
        out.append(f'<rect x="{tx}" y="31" width="10" height="10" rx="2" fill="{TIER_FILL[tier]}"/>')
        out.append(f'<text x="{tx + 14}" y="40" font-size="10.5" fill="#c9d1d9">{TIER_SHORT[tier]}</text>')
        tx += 58
    out.extend(cells)
    out.extend(card_layer)  # last layer: no cell paints over a shown card
    out.append("</svg>")
    return "\n".join(out) + "\n"


# ----------------------------------------------------------------------------- build


def build() -> tuple[dict[str, str], list[str]]:
    """{relative path under OUT_DIR: text}, and the validation problems."""
    langs, stats = load_all()
    notes = load_notes()
    problems = validate(stats, notes)
    well, legacy, sparse = split_groups(langs, stats, notes)
    files = {
        "README.md": render_index(langs, stats, notes),
        "matrix.svg": render_matrix_svg(well, stats, notes),
        "matrix_legacy.svg": render_matrix_svg(legacy, stats, notes),
        "matrix_sparse.svg": render_matrix_svg(sparse, stats, notes),
    }
    for lang in langs:
        files[f"{lang}.md"] = render_sheet(lang, stats, notes.get(lang, {}))
    return files, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="write the sheets, index and matrix")
    mode.add_argument("--check", action="store_true", help="fail if the committed output is stale")
    mode.add_argument("--refresh-rosetta", metavar="PATH", help="rebuild the Rosetta snapshot from bias_data.json")
    args = ap.parse_args(argv)
    if args.refresh_rosetta:
        refresh_rosetta(Path(args.refresh_rosetta))
        print(f"wrote {ROSETTA_SNAPSHOT.relative_to(REPO_ROOT)}")
        return 0
    files, problems = build()
    for p in problems:
        print(f"problem: {p}", file=sys.stderr)
    if problems:
        return 1
    if args.write:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        for rel, text in files.items():
            (OUT_DIR / rel).write_text(text, encoding="utf-8")
        print(f"wrote {len(files)} files under {OUT_DIR.relative_to(REPO_ROOT)}")
        return 0
    if args.check:
        stale = [
            rel
            for rel, text in files.items()
            if not (OUT_DIR / rel).exists() or (OUT_DIR / rel).read_text(encoding="utf-8") != text
        ]
        if stale:
            print(f"stale: {len(stale)} file(s), e.g. {stale[:5]}; run --write", file=sys.stderr)
            return 1
        print("language sheets are current")
        return 0
    print(files["README.md"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
