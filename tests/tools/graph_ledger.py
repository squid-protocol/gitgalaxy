"""
The graph comparison ledger (#3641, docs/self_scan/graph_comparison_README.md).

call_graph_accuracy.py and import_graph_accuracy.py both reconcile, not grade: each
disagreement with tree-sitter's side goes into a SHAPE -- language / symbol type (`call`
or `import`) / cause label / which reader claims it -- and the shapes are merged into
docs/self_scan/graph_comparison_ledger.json through tri_comparison_ledger.py, the same
module, schema and lifecycle the structural tri-comparison uses.

A tool hands this module its per-language results with:
  - `top_causes`: [{"cause": "fp:<label>" | "fn:<label>", "count": n, "examples": [
        {"file_path", "name", "line", "text"}, ...]}, ...]
  - the four counts the two ratios are made of, named by the tool:
        precision = p_ok / (p_ok + p_bad)        recall = r_ok / (r_ok + r_bad)
    (calls: tp, fp, tp, fn; imports: correct edges, false edges, found imports, missed).

A validated shape moves the VALIDATED numbers with the ledger's credit geometry:
    agree[gitgalaxy]   credit gitgalaxy   -> GitGalaxy was right   (p_bad -> p_ok)
                       no credit          -> GitGalaxy was wrong   (unchanged)
    agree[tree_sitter] credit tree_sitter -> GitGalaxy missed it   (unchanged)
                       no credit          -> tree-sitter was wrong (leaves r_bad)
With two readers there is no consensus, so an unvalidated shape counts exactly as it
does raw: the validated numbers move only on a recorded verdict.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parents[1]
LEDGER = REPO_ROOT / "docs" / "self_scan" / "graph_comparison_ledger.json"
# Examples a ledger entry keeps per shape: enough to read a verdict from, small enough to commit.
# The full list is always one `--buckets N` run away.
LEDGER_EXAMPLES = 5

if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))


def side(cause: str) -> tuple[str, str]:
    """(claiming reader, the other reader) for a cause label."""
    return ("gitgalaxy", "tree_sitter") if cause.startswith("fp:") else ("tree_sitter", "gitgalaxy")


def shape_groups(results: dict[str, dict[str, Any]], symbol_type: str) -> dict[str, list[Any]]:
    """Per language, one tri_comparison_reconcile.DiscrepancyGroup per cause shape."""
    from tri_comparison_reconcile import DiscrepancyExample, DiscrepancyGroup

    out: dict[str, list[Any]] = {}
    for lang, r in results.items():
        groups = []
        for c in r.get("top_causes", []):
            claim, other = side(c["cause"])
            groups.append(
                DiscrepancyGroup(
                    language=lang,
                    symbol_type=symbol_type,
                    metric=c["cause"].split(":", 1)[1],
                    agreeing_tools=frozenset({claim}),
                    dissenting_tools=frozenset({other}),
                    total_occurrences=c["count"],
                    examples=[
                        DiscrepancyExample(e["file_path"], e["name"], {claim: e.get("line"), other: None})
                        for e in c["examples"]
                    ],
                )
            )
        out[lang] = groups
    return out


def validated(
    results: dict[str, dict[str, Any]],
    symbol_type: str,
    counts: tuple[str, str, str, str],
    ledger_path: Path = LEDGER,
) -> dict[str, dict[str, Any]]:
    """Per language: precision/recall after the ledger's verdicts, and what is still open.
    `counts` names the result keys (p_ok, p_bad, r_ok, r_bad)."""
    import tri_comparison_ledger as tl

    entries = tl.load_ledger(ledger_path).get("entries", {})
    out: dict[str, dict[str, Any]] = {}
    for lang, groups in shape_groups(results, symbol_type).items():
        r = results[lang]
        p_ok, p_bad, r_ok, r_bad = (int(r[k]) for k in counts)
        open_n = open_shapes = 0
        for g in groups:
            entry = entries.get(g.shape_key)
            if not entry or entry.get("status") != "validated":
                open_n += g.total_occurrences
                open_shapes += 1
                continue
            credit = set(entry.get("credit_tools") or [])
            if "gitgalaxy" in g.agreeing_tools and "gitgalaxy" in credit:
                p_ok, p_bad = p_ok + g.total_occurrences, p_bad - g.total_occurrences
            elif "tree_sitter" in g.agreeing_tools and "tree_sitter" not in credit:
                r_bad -= g.total_occurrences
        if p_bad < 0 or r_bad < 0:
            raise ValueError(
                f"{lang}: the ledger's validated shapes move more occurrences than the baseline holds "
                f"(p_bad {p_bad}, r_bad {r_bad}); the ledger is stale against the baseline -- re-run the "
                f"accuracy tool with --ledger"
            )
        out[lang] = {
            "precision_pct": round(100.0 * p_ok / (p_ok + p_bad), 1) if p_ok + p_bad else None,
            "recall_pct": round(100.0 * r_ok / (r_ok + r_bad), 1) if r_ok + r_bad else None,
            "open_occurrences": open_n,
            "open_shapes": open_shapes,
        }
    return out


def merge(results: dict[str, dict[str, Any]], symbol_type: str, ledger_path: Path = LEDGER) -> None:
    """Merge this run's shapes into the ledger. Only this symbol type's entries go stale."""
    import tri_comparison_ledger as tl

    ledger = tl.load_ledger(ledger_path)
    other = {k: e for k, e in ledger.get("entries", {}).items() if e.get("symbol_type") != symbol_type}
    for lang, groups in shape_groups(results, symbol_type).items():
        tl.merge_and_save(lang, groups, ledger_path)
    # merge_and_save marks every entry of a language that this run did not see as stale -- the
    # other symbol type's entries of that language were not measured here, so restore them.
    ledger = tl.load_ledger(ledger_path)
    ledger["entries"].update(other)
    # The shape FAMILIES (roll-ups of the causes, no verdict of their own) live beside `entries`:
    # {symbol_type: {lang: {"fp:<family>" | "fn:<family>": count}}}. Only the languages this run
    # bucketed are replaced; a language it did not bucket and the other symbol type keep theirs.
    families = ledger.setdefault("families", {}).setdefault(symbol_type, {})
    families.update(family_baseline(results))
    tl.save_ledger(ledger, ledger_path)


def merge_resolution_families(rows: dict[str, dict[str, Any]], ledger_path: Path = LEDGER) -> None:
    """Level 2 (#10127): `rows` are call_graph_resolution's baseline-shaped rows, keyed `<lang>` or
    `<lang> (<lane>)`. Their `families` go in `families["call_resolution"]`; a row without them keeps
    what the ledger had. Level 2 has no shapes, so `entries` and the Level 1 families are untouched."""
    import tri_comparison_ledger as tl

    ledger = tl.load_ledger(ledger_path)
    families = ledger.setdefault("families", {}).setdefault("call_resolution", {})
    families.update({label: dict(row["families"]) for label, row in rows.items() if "families" in row})
    tl.save_ledger(ledger, ledger_path)


def render_causes(results: dict[str, dict[str, Any]], counts: tuple[str, str, str, str], limit: int = 12) -> str:
    """Per language, each disagreement cause with its share of that side (FP or FN)."""
    out = []
    for lang, r in results.items():
        if "top_causes" not in r:
            continue
        fp, fn = int(r[counts[1]]), int(r[counts[3]])
        out.append(f"\n### {lang}  (FP {fp}, FN {fn})")
        for c in r["top_causes"][:limit]:
            total = fp if c["cause"].startswith("fp:") else fn
            share = f"{100 * c['count'] / total:.0f}%" if total else "-"
            out.append(f"- {c['cause']}: {c['count']} ({share})")
            out.extend(f"    {e['name']}  {e['text']}" for e in c["examples"])
    return "\n".join(out)


def render_headlines(results: dict[str, dict[str, Any]], counts: tuple[str, str, str, str]) -> list[str]:
    """One line per language and side: the largest shape family and its share ("62% of javascript FPs are
    fp:callback-attribution"). A tie goes to the family listed first (`top_families` is count-ordered)."""
    out = []
    for lang, r in results.items():
        fams = r.get("top_families") or []
        for side, key, prefix in (("FPs", counts[1], "fp:"), ("FNs", counts[3], "fn:")):
            total = int(r.get(key, 0))
            top = next((c for c in fams if c["cause"].startswith(prefix)), None)
            if top is not None and total:
                out.append(f"{100 * top['count'] / total:.0f}% of {lang} {side} are {top['cause']}")
    return out


def render_families(results: dict[str, dict[str, Any]], counts: tuple[str, str, str, str]) -> str:
    """Per language, the cause FAMILIES (`top_families`, same shape as `top_causes`) with their share of FP / FN.
    The largest family per side is restated first as a headline (#3641 step 1)."""
    heads = render_headlines(results, counts)
    out = ["\n".join(heads)] if heads else []
    for lang, r in results.items():
        if "top_families" not in r:
            continue
        fp, fn = int(r[counts[1]]), int(r[counts[3]])
        out.append(f"\n### {lang} shape families  (FP {fp}, FN {fn})")
        for c in r["top_families"]:
            total = fp if c["cause"].startswith("fp:") else fn
            share = f"{100 * c['count'] / total:.0f}%" if total else "-"
            out.append(f"- {c['cause']}: {c['count']} ({share})")
    return "\n".join(out)


# A family may grow by this much (or by TOLERANCE_PP of the BASELINE side's total, whichever is larger) before
# the --ci gate calls it a regression: one or two occurrences are scan noise, a shift is not.
FAMILY_FLOOR = 3


def family_baseline(results: dict[str, dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Per language, `{"fp:<family>" | "fn:<family>": count}` for the committed baseline (#3641 step 1).
    A language that was not bucketed is left out; a bucketed one with no disagreement gets `{}`, so a
    family that appears later is caught."""
    return {
        lang: {f["cause"]: int(f["count"]) for f in r["top_families"]}
        for lang, r in results.items()
        if "top_families" in r
    }


def family_regressions(
    results: dict[str, dict[str, Any]],
    baseline: dict[str, dict[str, Any]],
    counts: tuple[str, str, str, str],
    tolerance_pp: float,
) -> list[str]:
    """`results` are the baseline-shaped rows (`families` from `family_baseline`). Shape families that grew past the baseline. A family absent from the baseline grows from 0; a
    language whose baseline has no `families` (written before the gate) is skipped, never failed.
    The allowance scales with the baseline side total; the printed share is of the CURRENT side total,
    the run the count comes from (#10127), and is left out when the row has no such total."""
    out = []
    for lang, base in baseline.items():
        fams, cur = base.get("families"), results.get(lang)
        now = (cur or {}).get("families")
        if fams is None or now is None:
            continue
        for cause, n in sorted(now.items()):
            key = counts[1] if cause.startswith("fp:") else counts[3]
            allowed = max(FAMILY_FLOOR, int(base.get(key, 0)) * tolerance_pp / 100.0)
            was = int(fams.get(cause, 0))
            if n - was > allowed:
                total = int(cur.get(key, 0))
                share = f" ({100 * n / total:.0f}% of the side)" if total else ""
                out.append(f"{lang}: shape family {cause} {was} -> {n}{share}")
    return out


def render_validated(results: dict[str, dict[str, Any]], v: dict[str, dict[str, Any]]) -> str:
    lines = [
        "| language | raw precision | raw recall | validated precision | validated recall | open shapes | open |",
        "|---|---|---|---|---|---|---|",
    ]
    for lang, r in results.items():
        x = v.get(lang, {})
        star = "*" if x.get("open_shapes") else ""
        lines.append(
            f"| {lang} | {r['precision_pct']}% | {r['recall_pct']}% | {x.get('precision_pct')}%{star} | "
            f"{x.get('recall_pct')}%{star} | {x.get('open_shapes', 0)} | {x.get('open_occurrences', 0)} |"
        )
    lines.append("\n`*` = a shape in this language has no verdict yet; the number is not a claim.")
    return "\n".join(lines)
