# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Deterministic "where it stands now" facts sheet (`<name>_facts.json`) and pace-of-growth stage label (#8718).

Every plain-language sentence is deterministically generated from a stated field in the facts JSON
(recorded in `sourced_sentences` as `{"field": "<json-path>", "text": "<sentence>"}`). No model,
no guessing, and no risk or defect prediction.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from gitgalaxy.tools.sensors.evolution_scans import CALL_GRAPH_RELIABILITY, CAT_GROUP, GROUPS

# Annual net growth in functions over the last three years; set by inspecting 19 reference repositories.
STAGE_CUTS: dict[str, float] = {"expanding": 0.15, "growing": 0.05, "steady": -0.02}

_STAGE_WORDS: dict[str, str] = {
    "expanding": "Expanding: the code base is growing fast",
    "growing": "Growing: steady additions",
    "steady": "Steady: little net growth, the work is mostly upkeep",
    "shrinking": "Shrinking: more code is leaving than arriving",
}


def stage_indicators(out: dict[str, Any]) -> dict[str, Any] | None:
    """Measured indicators behind the pace-of-growth stage label (needs >= 13 quarterly scans and 4 full git quarters)."""
    q = out.get("quarters")
    gq = [x for x in out.get("git_quarters", []) if not x.get("partial")]
    if not q or len(q) < 13 or len(gq) < 4:
        return None
    f1 = q[-1]["functions"]
    f0 = q[-13]["functions"]
    years = (date.fromisoformat(q[-1]["date"]) - date.fromisoformat(q[-13]["date"])).days / 365.25
    if f0 <= 0 or years <= 0:
        return None
    last4 = gq[-4:]
    edits = sum(x["edits_organic"] + x["edits_sweeps"] + x["edits_fixes"] + x["edits_mechanical"] for x in last4)
    fixes = sum(x["edits_fixes"] for x in last4)
    sweeps = sum(x["edits_sweeps"] for x in last4)
    fr = [x["untouched_4q_share"] for x in q if x.get("untouched_4q_share") is not None and not x.get("partial")]
    return {
        "growth_per_year": (f1 / f0) ** (1.0 / years) - 1.0,
        "functions": f1,
        "edits_per_function_per_year": edits / max(f1, 1),
        "fix_share_last_year": fixes / max(edits, 1),
        "sweep_share_last_year": sweeps / max(edits, 1),
        "untouched_share": fr[-1] if fr else None,
        "authors_last_year": max(x["authors"] for x in last4),
    }


def stage_of(out: dict[str, Any]) -> dict[str, Any] | None:
    """Exploratory label for the pace of net growth (not a product life cycle), always paired with its indicators."""
    ind = stage_indicators(out)
    if not ind:
        return None
    g = float(ind["growth_per_year"])
    if g >= STAGE_CUTS["expanding"]:
        label = "expanding"
    elif g >= STAGE_CUTS["growing"]:
        label = "growing"
    elif g >= STAGE_CUTS["steady"]:
        label = "steady"
    else:
        label = "shrinking"
    return {
        "label": label,
        "exploratory": True,
        "summary": _STAGE_WORDS[label],
        "indicators": {k: (round(v, 3) if isinstance(v, float) else v) for k, v in ind.items()},
        "rule": (
            f"By net growth in functions per year over the last three years: expanding at "
            f"{STAGE_CUTS['expanding'] * 100:.0f}% or more, growing from {STAGE_CUTS['growing'] * 100:.0f}%, "
            f"steady from {STAGE_CUTS['steady'] * 100:.0f}%, shrinking below. It describes the pace of net growth, "
            "not a product life cycle. Exploratory: cut points were set by inspecting 19 reference repositories "
            "(3 expanding, 9 growing, 6 steady, 1 shrinking) and have not yet been validated against maintainer descriptions."
        ),
    }


def _day(ts: int) -> str:
    return datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d")


def build_facts(out: dict[str, Any], internal: dict[str, Any]) -> dict[str, Any]:
    """Build the deterministic fact sheet (`<name>_facts.json`) with field-traceable sentences."""
    commits = internal["commits"]
    cat = internal["cat"]
    nf = internal["nf"]

    cts = [c["ct"] for c in commits.values()]
    last_ct, first_ct = max(cts), min(cts)
    y1, y2 = last_ct - 365 * 86400, last_ct - 730 * 86400
    cur = [s for s, c in commits.items() if c["ct"] > y1]
    prev = [s for s, c in commits.items() if y2 < c["ct"] <= y1]

    grp = {
        s: CAT_GROUP.get(k, "fixes" if k.startswith("fix") else ("organic" if k != "none" else None))
        for s, k in cat.items()
    }

    def _edits(shas: list[str]) -> dict[str, int]:
        return {g: sum(nf[s] for s in shas if grp[s] == g) for g in GROUPS}

    e_cur = _edits(cur)
    e_prev = _edits(prev)
    f: dict[str, Any] = {
        "schema_version": 1,
        "repository": out["name"],
        "language": out["lang"],
        "first_commit": _day(first_ct),
        "latest_commit": _day(last_ct),
        "age_years": round((last_ct - first_ct) / (365.25 * 86400), 1),
        "commits": out["commits"],
        "last_12_months": {
            "commits": len(cur),
            "authors": len({commits[s]["author"] for s in cur}),
            "function_edits": sum(e_cur.values()),
            "edits_by_kind": e_cur,
            "sweeps": sum(1 for s in cur if cat[s] == "sweep"),
            "fix_commits": sum(1 for s in cur if cat[s].startswith("fix")),
            "previous_12_months": {"commits": len(prev), "function_edits": sum(e_prev.values())},
        },
    }
    sourced: list[dict[str, str]] = []

    def _add(field: str, text: str) -> None:
        sourced.append({"field": field, "text": text})

    _add(
        "commits",
        f"{out['name']} has {out['commits']:,} commits over {f['age_years']} years "
        f"(first {f['first_commit']}, latest {f['latest_commit']}).",
    )

    st = stage_of(out)
    f["stage"] = st
    if st:
        ind = st["indicators"]
        _add(
            "stage",
            f"Stage (exploratory): {st['summary']}; the code base grew {ind['growth_per_year'] * 100:.1f}% a year "
            f"over the last three years, each function was edited {ind['edits_per_function_per_year']:.2f} times a year "
            f"on average, and {ind['fix_share_last_year'] * 100:.0f}% of last year's function edits were fixes.",
        )

    l12 = f["last_12_months"]
    if l12["commits"]:
        trend = ""
        prev_edits = l12["previous_12_months"]["function_edits"]
        if prev_edits:
            ratio = l12["function_edits"] / prev_edits
            if abs(ratio - 1.0) >= 0.1:
                direction = "up" if ratio > 1.1 else "down"
                trend = f" (function edits {direction} {abs(ratio - 1.0) * 100:.0f}% on the year before)"
            else:
                trend = " (function edits about level with the year before)"
        _add(
            "last_12_months",
            f"In the last 12 months: {l12['commits']:,} commits by {l12['authors']} authors, "
            f"{l12['function_edits']:,} function edits, {l12['sweeps']} sweeps and "
            f"{l12['fix_commits']:,} fix commits{trend}.",
        )

    q = out.get("quarters")
    if q:
        ex = out["current_extra"]
        f["size"] = {
            "functions": q[-1]["functions"],
            "files": ex["files"],
            "languages": ex["languages"],
            "top_directories": ex["top_dirs"],
            "public_function_share": round(ex["public_share"], 3),
            "functions_never_called_share": round(ex["unreferenced_share"], 3),
        }
        langs_txt = ", ".join(f"{k} ({v:,} files)" for k, v in list(ex["languages"].items())[:3])
        areas_txt = ", ".join(f"{d['dir']} ({d['functions']:,})" for d in ex["top_dirs"][:3])
        _add(
            "size",
            f"Today the code base has {q[-1]['functions']:,} functions in {ex['files']:,} files"
            + (f"; main languages: {langs_txt}" if langs_txt else "")
            + (f". The largest areas by functions are {areas_txt}." if areas_txt else "."),
        )

        life = out.get("lifetimes") or {}
        if life.get("median_age_alive_years") is not None:
            f["age_of_code"] = {
                "median_function_age_years": round(life["median_age_alive_years"], 1),
                "share_present_since_first_scan": round(life["alive_now_older_than_observed"], 3),
                "first_scan": life["since"],
            }
            _add(
                "age_of_code",
                f"The median function is {life['median_age_alive_years']:.1f} years old "
                f"(counted from the first scan {life['since']} or its birth); "
                f"{life['alive_now_older_than_observed'] * 100:.0f}% of today's functions were already there at the first scan.",
            )

        hb = out.get("hubs")
        if hb and hb["now"]["callers"] and hb["now"]["centrality"]:
            a_hub = hb["now"]["callers"][0]
            c_hub = hb["now"]["centrality"][0]

            def _slim(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
                return [{k: v for k, v in h.items() if not k.startswith("spark")} for h in rows]

            f["hubs"] = {
                "most_called": _slim(hb["now"]["callers"][:5]),
                "most_central": _slim(hb["now"]["centrality"][:5]),
                "in_both_lists_of_ten": hb["in_both_lists"],
                "persistence": hb["persistence"],
                "former_hubs": hb["former"][:3],
            }
            _add(
                "hubs",
                f"The most-called function is {a_hub['function']} ({a_hub['callers']:,} callers, {a_hub['file']}); "
                f"the most central is {c_hub['function']} ({c_hub['file']}). "
                f"{hb['in_both_lists']} of the top ten appear in both lists.",
            )
            pr_key = "callers" + "_1 year"
            pr = hb["persistence"].get(pr_key)
            if pr:
                _add(
                    "hubs.persistence",
                    f"Hubs are stable here: of the top 1% most-called functions, {pr['including_removed'] * 100:.0f}% "
                    "were still in the top 5% a year later (removed functions count as gone; file moves do not).",
                )
            if hb["former"]:
                fh = hb["former"][0]
                tail = (
                    f"it is still defined in {fh['still_defined_in']} but that directory is not in the latest scan, so its callers are not counted now."
                    if fh.get("still_defined_in")
                    else (
                        "it is no longer in the code."
                        if fh["gone"]
                        else f"it is down to {fh['callers_now']:,} callers now."
                    )
                )
                _add(
                    "hubs.former_hubs",
                    f"{fh['function']} was once a hub (peak {fh['peak_callers']:,} callers in {fh['peak_quarter']}); {tail}",
                )

        ar = out.get("archetypes")
        if ar and ar.get("now"):
            top3 = ar["now"][:3]
            rf = ar["retention_function"]
            f["function_types"] = {
                "most_common": [{"label": t["label"], "share": round(t["share"], 3)} for t in top3],
                "kept_type_after_a_year": {"edited": rf["edited_kept"], "unedited": rf["unedited_kept"]},
            }
            ret_txt = (
                f"; {rf['unedited_kept'] * 100:.1f}% of untouched functions and {rf['edited_kept'] * 100:.0f}% of edited ones kept their type a year later."
                if rf["edited_kept"] is not None and rf["unedited_kept"] is not None
                else "."
            )
            _add(
                "function_types",
                "The most common function types are "
                + ", ".join(f"{t['label']} ({t['share'] * 100:.0f}%)" for t in top3)
                + ret_txt,
            )

        lg = out.get("languages")
        if lg:
            tot_l = sum(lg["lines"][k][-1] for k in lg["labels"]) or 1
            f["languages_by_lines"] = {
                k: round(lg["lines"][k][-1] / tot_l, 3) for k in lg["labels"] if lg["lines"][k][-1]
            }
            top_l = ", ".join(
                f"{k} {lg['lines'][k][-1] / tot_l * 100:.0f}%" for k in lg["labels"][:3] if lg["lines"][k][-1]
            )
            sh = lg["biggest_shifts"][0] if lg["biggest_shifts"] else None
            shift_txt = (
                f" The biggest shift since the first scan: {sh['language']} went from {sh['from'] * 100:.0f}% to {sh['to'] * 100:.0f}%."
                if sh and abs(sh["to"] - sh["from"]) >= 0.02
                else " The language mix has been stable."
            )
            _add("languages_by_lines", f"By lines of code: {top_l}.{shift_txt}")

        if ex["largest_functions"]:
            f["largest_functions"] = ex["largest_functions"]
            lf = ex["largest_functions"][0]
            _add(
                "largest_functions", f"The largest function is {lf['function']} ({lf['lines']:,} lines, {lf['file']})."
            )

        cm = q[-1].get("comments")
        if cm:
            f["comments"] = {
                "comment_lines_per_code_line": round(cm["density"], 3),
                "functions_with_comment_above": round(cm["header_share"], 3)
                if cm["header_share"] is not None
                else None,
                "todo_markers_per_kloc": round(cm["planned_per_kloc"], 2),
                "fragile_markers_per_kloc": round(cm["fragile_per_kloc"], 2),
            }

    if out.get("most_fixed"):
        mf = out["most_fixed"][0]
        f["most_repaired_function"] = mf
        _add(
            "most_repaired_function",
            f"The most repaired function is {mf['function']} ({mf['fixes']} fix commits, {mf['file']}).",
        )

    ce = out["composition_edits"]
    f["work_mix"] = {k: round(v, 3) for k, v in ce.items()}
    if out.get("lag_median_days") is not None and out.get("pairs", 0) >= 30:
        f["median_days_from_change_to_fix"] = round(out["lag_median_days"])
        g_org, g_sw, g_fix = GROUPS[0], GROUPS[1], GROUPS[2]
        _add(
            "work_mix",
            f"Across its history {ce[g_org] * 100:.0f}% of function edits are organic change, "
            f"{ce[g_sw] * 100:.0f}% sweeps and {ce[g_fix] * 100:.0f}% fixes; "
            f"a fix arrives a median {round(out['lag_median_days'])} days after the change that caused it.",
        )

    sc = out.get("self_check") or {}
    if sc.get("rating"):
        f["call_graph_self_check"] = {
            "rating": sc["rating"]["label"],
            "checks": [
                {"id": r["id"], "status": r["status"], "value": r["value"]}
                for r in sc["rows"]
                if r["id"] in ("calls", "filepairs", "functions", "imports", "coverage")
            ],
        }
        detail_parts = "; ".join(
            f"{r['what'].lower()}: {r['value']}" for r in sc["rows"] if r["id"] in ("calls", "functions", "imports")
        )
        _add(
            "call_graph_self_check",
            f"Self-check of the call graph against an independent parse on this repository: {sc['rating']['label'].lower()}"
            + (f"; {detail_parts}." if detail_parts else "."),
        )

    f["reliability"] = {"call_graph": CALL_GRAPH_RELIABILITY.get(out["lang"], "not evaluated")}
    f["sourced_sentences"] = sourced
    f["sentences"] = [s["text"] for s in sourced]
    return f
