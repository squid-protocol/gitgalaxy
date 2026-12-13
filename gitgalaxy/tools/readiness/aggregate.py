# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""#4727: cross-customer readiness feedback loop -- aggregate gap reports into a demand-ranked backlog.

    gitgalaxy aggregate REPORT.json [...] [--prevalence SUMMARY.json ...]
        [--exclude-source-defects] [--top N] [--out FILE] [--summary-md FILE]
    python -m gitgalaxy.tools.readiness.aggregate ...

Reads any combination of:
  - customer or trial `gitgalaxy assess` reports (`gitgalaxy-assess/1`, plain or `--redact`), each checked by
    `schema.validate()` before ingestion;
  - committed `gap_prevalence.py` summaries (`gap-prevalence/1`, burned estates and/or opaque-labelled census corpora).

Writes a demand-ranked backlog (JSON and optional Markdown) ordering unsupported or blocking rules by programs blocked
across estates, estate breadth, and immediate unlocks (`only` / `one_away`). Never emits input file paths, program
names, copybook names, source filenames, or redacted labels (`P-...` / `C-...`).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from gitgalaxy.tools.readiness import offline, schema

SCHEMA = "gitgalaxy-assess-aggregate/1"
PREVALENCE_FORMAT = "gap-prevalence/1"
EXIT_USAGE = 2
ERA_KEYS = schema.ERA_KEYS
SOURCE_DEFECT_STATUS = "named source defect"
NON_ACTIONABLE_STATUSES = frozenset({SOURCE_DEFECT_STATUS, "refused by name"})

_SOURCE_FILE_RE = re.compile(r"\b[A-Za-z0-9_-]+\.(?:cbl|cob|cobol|cpy|bms|jcl)(?::[A-Za-z0-9_]+)?\b", re.IGNORECASE)
_CALLEE_WRAPPER_RE = re.compile(r"^[A-Z0-9_-]+:\s*no service of its own,\s*its translation is refused:\s*")
_ISSUE_RE = re.compile(r"^(#\d+)\b")


def _empty_eras() -> dict[str, int]:
    return dict.fromkeys(ERA_KEYS, 0)


def _scrub_rule(rule: str) -> str:
    """Remove literal source filenames and verbose callee wrappers from a rule string."""
    cleaned = _CALLEE_WRAPPER_RE.sub("callee refused: ", rule.strip())
    cleaned = _SOURCE_FILE_RE.sub("<source>", cleaned)
    return cleaned


def _display_rule(rule: str, limit: int = 88) -> str:
    """Shorten a scrubbed rule for readable Markdown tables."""
    if len(rule) <= limit:
        return rule
    return rule[: limit - 3].rstrip() + "..."


def _short_owner(owner: str) -> str:
    """Keep the leading issue pointer (and brief area tag when clear) without internal history."""
    text = owner.strip()
    if not text or text.lower().startswith("none"):
        return "-"
    m = _ISSUE_RE.match(text)
    if m:
        issue = m.group(1)
        lower = text.lower()
        for keyword, label in (("cics", "CICS"), ("db2", "Db2"), (" le ", "LE"), ("ims", "IMS")):
            if keyword in lower:
                return f"{issue} ({label})"
        return issue
    if len(text) <= 40:
        return text
    return text[:37] + "..."


def _is_non_actionable(row: dict[str, Any]) -> bool:
    status = str(row.get("status") or "")
    return status in NON_ACTIONABLE_STATUSES


def _validate_prevalence(summary: Any) -> list[str]:
    if not isinstance(summary, dict):
        return ["prevalence summary must be a JSON object"]
    if summary.get("format") != PREVALENCE_FORMAT:
        return [f"format is {summary.get('format')!r}, expected {PREVALENCE_FORMAT!r}"]
    if not isinstance(summary.get("gaps"), list):
        return ["gaps must be a list"]
    if not isinstance(summary.get("estates"), list):
        return ["estates must be a list"]
    return []


def aggregate(
    reports: Iterable[dict[str, Any]],
    *,
    prevalence_summaries: Iterable[dict[str, Any]] = (),
    exclude_source_defects: bool = False,
) -> dict[str, Any]:
    """Aggregate validated `gitgalaxy-assess/1` reports and `gap-prevalence/1` summaries into one backlog."""
    assess_count = 0
    redacted_count = 0
    prev_summary_count = 0
    prev_estate_count = 0

    totals: dict[str, int] = {
        "programs": 0,
        "parsed": 0,
        "unparsed": 0,
        "refused_by_family": 0,
        "assembler_members": 0,
    }
    whole_total = 0
    holes_total = 0
    refused_total = 0
    not_whole_total = 0
    has_translation = False
    has_unsplit_prevalence = False

    eras_by_era = _empty_eras()
    tells_totals: dict[str, int] = defaultdict(int)

    copybook_estates = 0
    copybook_distinct = 0
    copybook_affected_programs = 0

    # category -> feature_name -> {"estates": int, "programs": int, "count": int}
    features_acc: dict[str, dict[str, dict[str, int]]] = defaultdict(dict)
    other_acc: dict[str, dict[str, int]] = defaultdict(lambda: {"estates": 0, "keys": 0, "count": 0, "programs": 0})

    # rule -> aggregate demand stats
    rules_acc: dict[str, dict[str, Any]] = {}

    def _rule_slot(rule_name: str) -> dict[str, Any]:
        slot = rules_acc.get(rule_name)
        if slot is None:
            slot = {
                "rule": rule_name,
                "estates": 0,
                "programs": 0,
                "only": 0,
                "one_away": 0,
                "by_era": _empty_eras(),
                "status": None,
                "owner": None,
                "sources": set(),
            }
            rules_acc[rule_name] = slot
        return slot

    for idx, report in enumerate(reports):
        problems = schema.validate(report)
        if problems:
            raise ValueError(f"assess report #{idx + 1} failed schema.validate: {problems[0]}")
        assess_count += 1
        if report.get("redacted"):
            redacted_count += 1

        rt = report.get("totals", {})
        for key in totals:
            totals[key] += int(rt.get(key, 0))
        rtr = rt.get("translation")
        if isinstance(rtr, dict):
            has_translation = True
            w = int(rtr.get("whole", 0))
            h = int(rtr.get("holes", 0))
            rf = int(rtr.get("refused", 0))
            whole_total += w
            holes_total += h
            refused_total += rf
            not_whole_total += h + rf

        reras = report.get("eras", {})
        for era_k, cnt in (reras.get("by_era") or {}).items():
            if str(era_k) in eras_by_era:
                eras_by_era[str(era_k)] += int(cnt)
        for tell, cnt in (reras.get("tells") or {}).items():
            tells_totals[str(tell)] += int(cnt)

        gaps = report.get("copybook_gaps") or []
        if gaps:
            copybook_estates += 1
            copybook_distinct += len(gaps)
            affected: set[str] = set()
            for gap in gaps:
                affected.update(gap.get("programs") or [])
            copybook_affected_programs += len(affected)

        for cat, items in (report.get("features") or {}).items():
            cat_map = features_acc[cat]
            for name, entry in items.items():
                feat = cat_map.setdefault(name, {"estates": 0, "programs": 0, "count": 0})
                feat["estates"] += 1
                feat["programs"] += len(entry.get("programs") or [])
                feat["count"] += int(entry.get("count", 0))

        for cat, entry in (report.get("other") or {}).items():
            o = other_acc[cat]
            o["estates"] += 1
            o["keys"] += int(entry.get("keys", 0))
            o["count"] += int(entry.get("count", 0))
            o["programs"] += int(entry.get("programs", 0))

        rrules = report.get("rules")
        if isinstance(rrules, dict):
            for entry in rrules.get("ranked") or []:
                rule_name = _scrub_rule(str(entry["rule"]))
                slot = _rule_slot(rule_name)
                slot["estates"] += 1
                slot["programs"] += int(entry.get("touched", 0))
                slot["only"] += int(entry.get("only", 0))
                slot["one_away"] += int(entry.get("one_away", 0))
                for era_k, cnt in (entry.get("only_by_era") or {}).items():
                    if str(era_k) in slot["by_era"]:
                        slot["by_era"][str(era_k)] += int(cnt)
                slot["sources"].add("assess")

    for idx, summary in enumerate(prevalence_summaries):
        errs = _validate_prevalence(summary)
        if errs:
            raise ValueError(f"prevalence summary #{idx + 1} invalid: {errs[0]}")
        prev_summary_count += 1
        estates_list = summary.get("estates") or []
        prev_estate_count += len(estates_list)

        prog_count = int(summary.get("programs", 0))
        whole_now = int(summary.get("whole_now", 0))
        totals["programs"] += prog_count
        has_translation = True
        has_unsplit_prevalence = True
        whole_total += whole_now
        not_whole_total += max(0, prog_count - whole_now)

        for era_k, cnt in (summary.get("by_era_programs") or {}).items():
            if str(era_k) in eras_by_era:
                eras_by_era[str(era_k)] += int(cnt)

        only_counts: dict[str, int] = defaultdict(int)
        one_away_counts: dict[str, int] = defaultdict(int)
        for shape in summary.get("shapes") or []:
            shape_gaps = shape.get("gaps") or []
            n_progs = int(shape.get("programs", 0))
            if len(shape_gaps) == 1:
                only_counts[_scrub_rule(str(shape_gaps[0]))] += n_progs
            elif len(shape_gaps) == 2:
                for g in shape_gaps:
                    one_away_counts[_scrub_rule(str(g))] += n_progs

        for gap in summary.get("gaps") or []:
            rule_name = _scrub_rule(str(gap["gap"]))
            slot = _rule_slot(rule_name)
            slot["estates"] += int(gap.get("estates", 0))
            slot["programs"] += int(gap.get("programs", 0))
            slot["only"] += only_counts.get(rule_name, 0)
            slot["one_away"] += one_away_counts.get(rule_name, 0)
            for era_k, cnt in (gap.get("by_era") or {}).items():
                if str(era_k) in slot["by_era"]:
                    slot["by_era"][str(era_k)] += int(cnt)
            if gap.get("status") and not slot["status"]:
                slot["status"] = str(gap["status"])
            if gap.get("owner") and not slot["owner"]:
                slot["owner"] = str(gap["owner"])
            slot["sources"].add("prevalence")

    backlog: list[dict[str, Any]] = []
    for slot in rules_acc.values():
        if exclude_source_defects and _is_non_actionable(slot):
            continue
        item: dict[str, Any] = {
            "rule": slot["rule"],
            "estates": slot["estates"],
            "programs": slot["programs"],
            "only": slot["only"],
            "one_away": slot["one_away"],
            "by_era": {e: slot["by_era"][e] for e in ERA_KEYS if slot["by_era"][e]},
            "sources": sorted(slot["sources"]),
        }
        if slot["status"] is not None:
            item["status"] = slot["status"]
        if slot["owner"] is not None:
            item["owner"] = slot["owner"]
        backlog.append(item)

    backlog.sort(key=lambda r: (-r["programs"], -r["estates"], -r["only"], -r["one_away"], r["rule"]))

    features_out: dict[str, list[dict[str, Any]]] = {}
    for cat in sorted(features_acc):
        rows: list[dict[str, Any]] = [
            {"name": name, "estates": v["estates"], "programs": v["programs"], "count": v["count"]}
            for name, v in features_acc[cat].items()
        ]
        rows.sort(key=lambda r: (-int(r["estates"]), -int(r["programs"]), -int(r["count"]), str(r["name"])))
        features_out[cat] = rows

    totals_out: dict[str, Any] = dict(totals)
    if has_translation:
        tr_out: dict[str, int] = {"whole": whole_total, "not_whole": not_whole_total}
        if not has_unsplit_prevalence:
            tr_out["holes"] = holes_total
            tr_out["refused"] = refused_total
        totals_out["translation"] = tr_out

    return {
        "schema": SCHEMA,
        "sources": {
            "assess_reports": assess_count,
            "redacted_reports": redacted_count,
            "prevalence_summaries": prev_summary_count,
            "prevalence_estates": prev_estate_count,
            "total_estates": assess_count + prev_estate_count,
        },
        "totals": totals_out,
        "eras": {
            "by_era": {e: eras_by_era[e] for e in ERA_KEYS if eras_by_era[e]},
            "tells": dict(sorted(tells_totals.items(), key=lambda kv: (-kv[1], kv[0]))),
        },
        "copybook_gap_summary": {
            "estates_with_gaps": copybook_estates,
            "distinct_missing_copybooks": copybook_distinct,
            "affected_programs": copybook_affected_programs,
        },
        "backlog": backlog,
        "features": features_out,
        "other": {cat: other_acc[cat] for cat in sorted(other_acc)},
    }


def _render_rule_table(rows: list[dict[str, Any]], *, top: int) -> list[str]:
    out = [
        "| Rule | Estates | Programs | Only | One away | Status | Owner |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for row in rows[:top]:
        status = row.get("status") or "-"
        owner = _short_owner(row["owner"]) if row.get("owner") else "-"
        rule_disp = _display_rule(str(row["rule"]))
        out.append(
            f"| `{rule_disp}` | {row['estates']} | {row['programs']} "
            f"| {row['only']} | {row['one_away']} | {status} | {owner} |"
        )
    return out


def render_markdown(agg: dict[str, Any], *, top: int = 25) -> str:
    """Format an aggregated readiness backlog as clear, customer-safe Markdown."""
    src = agg.get("sources", {})
    totals = agg.get("totals", {})
    tr = totals.get("translation", {})
    eras = agg.get("eras", {})
    by_era = eras.get("by_era", {})
    backlog = agg.get("backlog") or []

    actionable = [row for row in backlog if not _is_non_actionable(row)]
    non_actionable = [row for row in backlog if _is_non_actionable(row)]

    total_estates = int(src.get("total_estates", 0))
    total_programs = int(totals.get("programs", 0))

    src_parts: list[str] = []
    if src.get("assess_reports"):
        n_assess = int(src["assess_reports"])
        n_redacted = int(src.get("redacted_reports", 0))
        src_parts.append(f"{n_assess} assess report{'s' if n_assess != 1 else ''} ({n_redacted} redacted)")
    if src.get("prevalence_estates"):
        n_prev = int(src["prevalence_estates"])
        src_parts.append(f"{n_prev} prevalence estate{'s' if n_prev != 1 else ''}")
    src_note = f" ({', '.join(src_parts)})" if src_parts else ""

    lines = [
        "# Cross-Estate Readiness Backlog",
        "",
        (
            f"Aggregated translate-only readiness across **{total_estates} "
            f"estate{'s' if total_estates != 1 else ''}**{src_note}. "
            "A program that hits more than one rule is counted in each rule's row."
        ),
        "",
        "## Executive Summary",
        "",
    ]

    if tr and total_programs > 0:
        whole = int(tr.get("whole", 0))
        pct = 100.0 * whole / total_programs
        if "holes" in tr and "refused" in tr:
            detail = f"`{tr['holes']}` with holes, `{tr['refused']}` refused"
        else:
            detail = f"`{tr.get('not_whole', max(0, total_programs - whole))}` not whole"
        lines.append(f"- **Translation readiness:** `{whole} / {total_programs}` (`{pct:.1f}%`) whole ({detail})")
    else:
        lines.append(f"- **Programs:** `{total_programs}` total")

    lines.append(
        f"- **Distinct blocking rules:** `{len(actionable)}` actionable translator/runtime gaps, "
        f"`{len(non_actionable)}` source defects / refused inputs"
    )

    if by_era:
        era_parts = [f"{'Unclassified' if k == 'none' else f'Era {k}'}: `{v}`" for k, v in by_era.items()]
        lines.append(f"- **Programs by era:** {', '.join(era_parts)}")

    if actionable:
        lines += [
            "",
            "## Actionable Backlog (Translator & Runtime Gaps)",
            "",
            *_render_rule_table(actionable, top=top),
            "",
            (
                "*`Only`: sole blocker keeping a program from translating whole. "
                "`One away`: 1 of 2 blockers on a program.*"
            ),
        ]
    else:
        lines += ["", "No actionable translator or runtime gaps reported across the aggregated estates."]

    if non_actionable:
        lines += [
            "",
            "## Non-Actionable: Source Defects & Refused Inputs",
            "",
            "Excluded from engineering priority unless an IBM citation is refuted or an oracle becomes available.",
            "",
            *_render_rule_table(non_actionable, top=top),
        ]

    features = agg.get("features") or {}
    if features:
        lines += ["", "## Top Feature Prevalence (from `assess` reports)"]
        for cat, rows in features.items():
            if not rows:
                continue
            lines += ["", f"### `{cat}`", "", "| Feature | Estates | Programs | Occurrences |", "|---|---:|---:|---:|"]
            for row in rows[:10]:
                lines.append(f"| `{row['name']}` | {row['estates']} | {row['programs']} | {row['count']} |")

    lines.append("")
    return "\n".join(lines)


def add_arguments(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("reports", nargs="*", type=Path, help="gitgalaxy-assess/1 JSON reports to aggregate")
    ap.add_argument(
        "--prevalence",
        nargs="+",
        type=Path,
        default=[],
        help="gap-prevalence/1 summary JSON files (e.g. burned + census summaries)",
    )
    ap.add_argument(
        "--exclude-source-defects",
        action="store_true",
        help="omit non-actionable rows ('named source defect' and 'refused by name') from the backlog",
    )
    ap.add_argument("--top", type=int, default=25, help="maximum rows per table in Markdown output (default: 25)")
    ap.add_argument("--out", type=Path, help="write aggregated JSON here (default: stdout)")
    ap.add_argument("--summary-md", type=Path, help="also write a Markdown demand-ranked backlog here")


def _fail(msg: str, code: int = EXIT_USAGE) -> int:
    print(f"gitgalaxy aggregate: {msg}", file=sys.stderr)
    return code


def run(args: argparse.Namespace) -> int:
    from gitgalaxy.core.source_text import read_source

    offline.install()
    if not args.reports and not args.prevalence:
        return _fail("pass at least one assess report or --prevalence summary")

    loaded_reports: list[dict[str, Any]] = []
    for path in args.reports:
        if not path.is_file():
            return _fail(f"{path} is not a file")
        try:
            loaded_reports.append(json.loads(read_source(path).text))
        except (OSError, json.JSONDecodeError) as exc:
            return _fail(f"{path}: {exc}")

    loaded_prev: list[dict[str, Any]] = []
    for path in args.prevalence:
        if not path.is_file():
            return _fail(f"{path} is not a file")
        try:
            loaded_prev.append(json.loads(read_source(path).text))
        except (OSError, json.JSONDecodeError) as exc:
            return _fail(f"{path}: {exc}")

    try:
        agg = aggregate(
            loaded_reports,
            prevalence_summaries=loaded_prev,
            exclude_source_defects=args.exclude_source_defects,
        )
    except ValueError as exc:
        return _fail(str(exc))

    text = json.dumps(agg, indent=2, sort_keys=True) + "\n"
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.write_text(text, encoding="utf-8")
        print(f"gitgalaxy aggregate: wrote {args.out}", file=sys.stderr)
    if args.summary_md is not None:
        args.summary_md.write_text(render_markdown(agg, top=args.top), encoding="utf-8")
        print(f"gitgalaxy aggregate: wrote {args.summary_md}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="gitgalaxy aggregate",
        description="Aggregate gitgalaxy assess reports and gap-prevalence summaries into a demand-ranked backlog.",
    )
    add_arguments(ap)
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
