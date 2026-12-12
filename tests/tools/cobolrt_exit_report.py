"""#4713 & #4716: Rule-usage evidence and exit-route simplification report for cobolrt.

Joins a RuleTelemetry snapshot ({rule_id: count}) with docs/language_status/cobolrt_rules.json
(and optionally a translated Java service file) to produce:
1. #4713 Evidence summary: exercised rules, status breakdown (MATCHED/DIFFERS/ASSUMED/REFUSED), and calibration.
2. #4716 Exit-route report:
   - Quirk-level summary: COBOL quirk rules that never fired (0 hits) -> safe plain-Java simplification candidates,
     vs quirk rules that did fire (> 0 hits) -> keep cobolrt semantics.
   - Per-program call-site suggestions (when --source is given): exact file:line locations, enclosing method,
     plain-Java replacement, telemetry evidence, and a guard test to keep.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
RULES_PATH = REPO / "docs" / "language_status" / "cobolrt_rules.json"
REPORT_FORMAT = "cobolrt-exit-route/1"

QUIRK_SIMPLIFICATIONS: dict[str, dict[str, str]] = {
    "RT-NUM-TRUNC-BINARY": {
        "simplification": "Replace Cobol.store / Codec.write truncation with plain Java long/BigDecimal assignment.",
        "guard": "Add a unit test asserting no numeric field exceeds its PICTURE digit count.",
    },
    "RT-NUM-NONDIGIT-GET-SIGN": {
        "simplification": "Lift zoned numeric fields to plain Java long/BigDecimal without Zoned byte-level sign repair.",
        "guard": "Validate incoming record fields contain only ASCII/EBCDIC digits at boundary ingest.",
    },
    "RT-NUM-NONDIGIT-ARITHMETIC": {
        "simplification": "Use plain BigDecimal/long arithmetic instead of Zoned.operand non-digit emulation.",
        "guard": "Keep a boundary digit-validation test on arithmetic inputs.",
    },
    "RT-NUM-NONDIGIT-COMPARE": {
        "simplification": "Use plain BigDecimal.compareTo / Long.compare instead of Zoned.compareValue.",
        "guard": "Keep a boundary digit-validation test on compared fields.",
    },
    "RT-CBL-MOVE-NONDIGIT": {
        "simplification": "Replace Cobol.move on zoned items with typed Java field/DTO assignment.",
        "guard": "Verify no spaces/letters are moved into numeric receivers.",
    },
    "RT-CBL-MOVE-NONDIGIT-TO-BINARY": {
        "simplification": "Replace Cobol.move of a zoned sender into a binary item with a typed long assignment.",
        "guard": "Verify no spaces/letters are moved from a zoned sender into a binary receiver.",
    },
    "RT-NUM-ZONED-OVERPUNCH": {
        "simplification": "Use standard signed decimal parsing instead of EBCDIC/ASCII overpunch ({A-I/}J-R) decoding.",
        "guard": "Assert external inputs use standard +/- or unsigned digits.",
    },
    "RT-CBL-ZERO-DIVISOR-NAN": {
        "simplification": "Replace Cobol.divide NaN propagation with standard Java BigDecimal.divide + explicit zero check.",
        "guard": "Add a unit test confirming divisors are non-zero (or handled by ON SIZE ERROR).",
    },
    "RT-CBL-DIVIDE-INTERMEDIATE": {
        "simplification": "Replace Cobol.divide with BigDecimal.divide at the scale and rounding the receiver needs.",
        "guard": "Assert quotients match cob_decimal_div's intermediate scale (38+ places, truncated) after the store.",
    },
    "RT-CBL-OSVS-INTERMEDIATE-ALIGN": {
        "simplification": "Drop Cobol.align intermediate truncation and use standard BigDecimal expression evaluation.",
        "guard": "Verify intermediate scales do not rely on OS/VS alignment truncation.",
    },
    "RT-CBL-COMPARE-FIGURATIVE": {
        "simplification": "Replace Cobol.compare / Cobol.compareFigurative with plain Java String.equals / String.compareTo.",
        "guard": "Add a unit test asserting compared alphanumeric fields contain no LOW-VALUES (0x00) or HIGH-VALUES (0xFF).",
    },
}

# #10821: rules the runtime counts that no call pattern may be kept by, each with why. Every other rule ID the Java
# passes to RuleTelemetry.hit must govern a pattern (the type-aware exit tests hold this).
TELEMETRY_ONLY: dict[str, str] = {
    "RT-NUM-PACKED-SIGN": "how COMP-3 storage is encoded: fires on ordinary packed access, not on a data quirk",
    "RT-NUM-BINARY-BYTE-ORDER": "how binary storage is encoded: fires on ordinary binary access, not on a data quirk",
    "RT-CBL-MOVE-SAME-ZONED-SHAPE": "a byte copy; its dirty-sender case also records RT-CBL-MOVE-NONDIGIT",
}

_METHOD_DECL_RE = re.compile(
    r"^\s*(?:public|private|protected)\s+(?:static\s+)?(?:final\s+)?[\w<>\[\], ?]+\s+([A-Za-z_]\w*)\s*\("
)

_CALL_PATTERNS: list[dict[str, Any]] = [
    {
        "category": "divide",
        "pattern": re.compile(r"\bCobol\.divide\s*\("),
        "governing_rules": (
            "RT-CBL-ZERO-DIVISOR-NAN",
            "RT-CBL-DIVIDE-INTERMEDIATE",
            "RT-CBL-OSVS-INTERMEDIATE-ALIGN",
        ),
        "replacement": "Plain Java BigDecimal.divide(...) with an explicit zero-divisor check.",
        "test_to_keep": 'assertNotEquals(0, divisor.signum(), "divisor must be non-zero");',
    },
    {
        "category": "intermediate_align",
        "pattern": re.compile(r"\bCobol\.align\s*\("),
        "governing_rules": ("RT-CBL-OSVS-INTERMEDIATE-ALIGN",),
        "replacement": "Plain Java BigDecimal expression without OS/VS intermediate alignment truncation.",
        "test_to_keep": "Assert intermediate arithmetic results match BigDecimal without OS/VS truncation.",
    },
    {
        "category": "numeric_store_or_arith",
        "pattern": re.compile(r"\bCobol\.(?:store|add|subtract|multiply|zoned|binary)\s*\("),
        "governing_rules": ("RT-NUM-TRUNC-BINARY", "RT-NUM-NONDIGIT-ARITHMETIC", "RT-NUM-NONDIGIT-GET-SIGN"),
        "replacement": "Plain Java long / BigDecimal arithmetic and direct field assignment.",
        "test_to_keep": "Assert numeric operands are valid digits and results fit within the COBOL PICTURE digit limit.",
    },
    {
        "category": "figurative_compare",
        "pattern": re.compile(r"\bCobol\.compareFigurative\s*\([^)]*(?:LOW_VALUES|HIGH_VALUES)"),
        "governing_rules": ("RT-CBL-COMPARE-FIGURATIVE",),
        "replacement": "Plain Java String.equals(...) / String.isBlank() (only if LOW-VALUES/HIGH-VALUES never occur).",
        "test_to_keep": "Assert boundary records contain no 0x00 (LOW-VALUES) or 0xFF (HIGH-VALUES) bytes.",
    },
    {
        "category": "compare",
        "pattern": re.compile(r"\bCobol\.compare\s*\("),
        "governing_rules": (
            "RT-CBL-COMPARE-FIGURATIVE",
            "RT-NUM-NONDIGIT-COMPARE",
            "RT-NUM-NONDIGIT-ARITHMETIC",
            "RT-NUM-NONDIGIT-GET-SIGN",
        ),
        "replacement": "Plain Java String.equals(...) / String.compareTo(...) or Long.compare / BigDecimal.compareTo.",
        "test_to_keep": "Assert compared values contain no LOW-VALUES/HIGH-VALUES or non-digit numeric bytes.",
    },
    {
        "category": "move",
        "pattern": re.compile(r"\bCobol\.move\s*\("),
        "governing_rules": (
            "RT-CBL-MOVE-NONDIGIT",
            "RT-CBL-MOVE-NONDIGIT-TO-BINARY",
            "RT-NUM-NONDIGIT-GET-SIGN",
            "RT-NUM-TRUNC-BINARY",
            "RT-NUM-ZONED-OVERPUNCH",
        ),
        "replacement": "Plain Java typed field/DTO assignment (String, long, or BigDecimal).",
        "test_to_keep": "Assert moved values are well-typed (no spaces/letters into numeric receivers, no overpunch/truncation).",
    },
]


# #10821: which governing rules a site's operand kinds can trigger at all. Telemetry is per program, so without this
# a quirk on one zoned field keeps every MOVE of the program on cobolrt, alphanumeric ones included.
_FIELD_DECL_RE = re.compile(r"\bField\s+([A-Za-z_]\w*)\s*=\s*Field\.(\w+)\s*\(")
_INLINE_FIELD_RE = re.compile(r"^\s*Field\.(\w+)\s*\(")
_IDENT_RE = re.compile(r"\b[A-Za-z_]\w*\b")
_DET_FIELD_RE = re.compile(r"^f\d+_\w+$")  # det's field naming: an unresolved one is a field of unknown kind
_KINDS = {"alphanumeric": "alnum", "group": "group", "zoned": "zoned", "packed": "packed", "binary": "binary",
          "numericEdited": "edited", "hfp": "float"}  # fmt: skip
_NUMERIC = {"zoned", "packed", "binary", "edited", "float"}
_STRING_RE = re.compile(r'"(?:[^"\\]|\\.)*"')


def field_kinds(source_text: str) -> dict[str, str]:
    """Field name -> operand kind for every `Field NAME = Field.kind(...)` declaration of a translated file."""
    return {m.group(1): _KINDS.get(m.group(2), "unknown") for m in _FIELD_DECL_RE.finditer(source_text)}


def _call_args(call: str, name: str) -> list[str]:
    """The top-level arguments of the first `name(` call on the line (strings and nesting respected)."""
    i = call.find(name + "(")
    if i < 0:
        return []
    args, depth, cur, j, quote = [], 0, [], i + len(name) + 1, None
    while j < len(call):
        ch = call[j]
        if quote:
            cur.append(ch)
            if ch == "\\" and j + 1 < len(call):
                cur.append(call[j + 1])
                j += 1
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
            cur.append(ch)
        elif ch in "([{":
            depth += 1
            cur.append(ch)
        elif ch in ")]}":
            if depth == 0:
                args.append("".join(cur).strip())
                return args
            depth -= 1
            cur.append(ch)
        elif ch == "," and depth == 0:
            args.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        j += 1
    return []  # unbalanced: the call continues on another line


def operand_kind(expr: str, kinds: dict[str, str]) -> str:
    """'value' (a Java String / BigDecimal / figurative, no field read), a field kind, or 'unknown'."""
    if expr in kinds:
        return kinds[expr]
    m = _INLINE_FIELD_RE.match(expr)
    if m:
        return _KINDS.get(m.group(1), "unknown")
    idents = set(_IDENT_RE.findall(_STRING_RE.sub('""', expr)))
    if "Field" in idents or "Cobol" in idents or any(i in kinds or _DET_FIELD_RE.match(i) for i in idents):
        return "unknown"  # reads a field some other way (a ref-mod, a nested runtime call): assume anything
    return "value"


def applicable_rules(site: dict[str, Any], kinds: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    """The governing rules the site's operands can trigger, and the rest with the reason each cannot."""
    rules = list(site["governing_rules"])
    cat = site["category"]
    if cat == "move":
        args = _call_args(site["call"], "Cobol.move")
        if len(args) < 2:
            return rules, {}
        src, dst = operand_kind(args[0], kinds), operand_kind(args[1], kinds)
        zoned_src = src in ("zoned", "unknown")
        ok = {
            "RT-NUM-ZONED-OVERPUNCH": zoned_src or dst in ("zoned", "unknown"),
            "RT-NUM-TRUNC-BINARY": dst in _NUMERIC or dst == "unknown",
            "RT-CBL-MOVE-NONDIGIT": zoned_src,
            "RT-NUM-NONDIGIT-GET-SIGN": zoned_src,
            "RT-CBL-MOVE-NONDIGIT-TO-BINARY": zoned_src and (dst == "binary" or dst == "unknown"),
        }
        why = f"MOVE {src} -> {dst}"
    elif cat in ("compare", "numeric_store_or_arith"):
        name = "Cobol.compare" if cat == "compare" else re.search(r"Cobol\.(\w+)\s*\(", site["call"]).group(0)[:-1]
        args = _call_args(site["call"], name.strip())
        if not args:
            return rules, {}
        ops = [operand_kind(a, kinds) for a in args]
        zoned = any(k in ("zoned", "unknown") for k in ops)
        ok = {"RT-NUM-NONDIGIT-COMPARE": zoned, "RT-NUM-NONDIGIT-ARITHMETIC": zoned, "RT-NUM-NONDIGIT-GET-SIGN": zoned}
        why = "no zoned operand (" + ", ".join(k for k in ops if k != "value") + ")"
    else:
        return rules, {}
    keep = [r for r in rules if ok.get(r, True)]
    return keep, {r: why for r in rules if not ok.get(r, True)}


def load_catalogue(path: Path = RULES_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def summarize_runtime_rules(counts: dict[str, int], catalogue: dict[str, Any] | None = None) -> dict[str, Any]:
    """#4713: Compact, buyer-readable per-program runtime rule summary from a {rule_id: hits} snapshot."""
    clean_counts = {str(k): int(v) for k, v in sorted(counts.items()) if int(v) > 0}
    cat = catalogue if catalogue is not None else load_catalogue()
    rules_by_id = {r["id"]: r for r in cat.get("rules", [])}
    by_status: dict[str, int] = {}
    by_calibration: dict[str, int] = {}
    assumed: list[str] = []
    differs: list[str] = []
    rules: list[dict[str, Any]] = []
    for rule_id, hits in clean_counts.items():
        meta = rules_by_id.get(rule_id, {})
        status = meta.get("status", "UNKNOWN")
        cal = meta.get("calibration", "uncalibrated")
        cal_key = cal if isinstance(cal, str) else cal.get("status", "z/OS-measured")
        by_status[status] = by_status.get(status, 0) + 1
        by_calibration[cal_key] = by_calibration.get(cal_key, 0) + 1
        if status == "ASSUMED":
            assumed.append(rule_id)
        elif status == "DIFFERS":
            differs.append(rule_id)
        rules.append(
            {
                "id": rule_id,
                "hits": hits,
                "family": meta.get("family", ""),
                "title": meta.get("title", ""),
                "status": status,
                "calibration": cal_key,
            }
        )
    parts = [f"uses {len(rules)} rules"]
    if by_status:
        parts.append(", ".join(f"{cnt} {st.lower()}" for st, cnt in sorted(by_status.items())))
    if assumed:
        parts.append(f"assumed ({', '.join(assumed)})")
    if differs:
        parts.append(f"differs ({', '.join(differs)})")
    if by_calibration:
        parts.append(", ".join(f"{cnt} {ck}" for ck, cnt in sorted(by_calibration.items())))
    return {
        "summary": "; ".join(parts),
        "total_rules": len(rules),
        "counts": clean_counts,
        "by_status": by_status,
        "by_calibration": by_calibration,
        "assumed": assumed,
        "differs": differs,
        "rules": rules,
    }


def scan_source_sites(source_text: str, source_name: str = "<source>") -> list[dict[str, Any]]:
    """Scan a translated Java file for cobolrt call sites eligible for exit-route analysis."""
    sites: list[dict[str, Any]] = []
    current_method = "<class>"
    for lineno, raw_line in enumerate(source_text.splitlines(), start=1):
        m_decl = _METHOD_DECL_RE.match(raw_line)
        if m_decl and not raw_line.strip().startswith("//"):
            current_method = m_decl.group(1)
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("//") or stripped.startswith("*"):
            continue
        for spec in _CALL_PATTERNS:
            if spec["pattern"].search(stripped):
                sites.append(
                    {
                        "file": source_name,
                        "line": lineno,
                        "method": current_method,
                        "category": spec["category"],
                        "call": stripped,
                        "governing_rules": list(spec["governing_rules"]),
                        "replacement": spec["replacement"],
                        "test_to_keep": spec["test_to_keep"],
                    }
                )
                break
    return sites


def _analyze_program(
    counts: dict[str, int],
    *,
    program: str | None,
    source_text: str,
    source_name: str,
    site_counts: dict[str, dict[str, int]] | None = None,
) -> dict[str, Any]:
    """`site_counts` (#10821, RuleTelemetry's per-call-site dump, {"File.java:line": {rule: hits}}): judge each call
    by the hits at that call. Without it, by the program's hits (a rule that fired anywhere counts everywhere).

    With `site_counts` a call is safe only on evidence: none of its rules fired anywhere in the program, or it ran
    (RuleTelemetry.RAN, or any hit at it) and none fired at it. A call with no record of running whose rule fired
    elsewhere is `unobserved`: neither safe nor kept, the proven inputs never reached it."""
    sites = scan_source_sites(source_text, source_name=source_name)
    file_name = Path(source_name).name
    kinds = field_kinds(source_text)
    total_obs = sum(int(v) for v in counts.values() if int(v) > 0)
    suggestions: list[dict[str, Any]] = []
    kept: list[dict[str, Any]] = []
    unobserved: list[dict[str, Any]] = []
    for site in sites:
        rules, not_applicable = applicable_rules(site, kinds)
        at = site_counts.get(f"{file_name}:{site['line']}", {}) if site_counts is not None else counts
        rule_counts = {r: int(at.get(r, 0)) for r in rules}
        fired = {r: c for r, c in rule_counts.items() if c > 0}
        ran = site_counts is None or any(int(v) > 0 for v in at.values())
        fired_elsewhere = sorted(r for r in rules if int(counts.get(r, 0)) > 0)
        entry = {
            **site,
            "evidence": {
                "rule_counts": rule_counts,
                **({"not_applicable": not_applicable} if not_applicable else {}),
                "granularity": "site" if site_counts is not None else "program",
                "total_telemetry_hits": total_obs,
                "summary": (
                    f"0 quirk hits {'at this call' if site_counts is not None else 'in the program'} across "
                    f"{', '.join(rules) or 'no applicable rule'} ({total_obs} total telemetry hits)"
                    if not fired
                    else "fired: " + ", ".join(f"{r}={c}" for r, c in sorted(fired.items()))
                ),
            },
        }
        if fired:
            entry["status"] = "keep_runtime"
            kept.append(entry)
        elif not ran and fired_elsewhere:
            entry["status"] = "unobserved"
            entry["evidence"]["summary"] = (
                f"no record this call ran on the proven inputs; {', '.join(fired_elsewhere)} fired elsewhere in the program"
            )
            unobserved.append(entry)
        else:
            entry["status"] = "safe_to_simplify"
            suggestions.append(entry)

    return {
        "name": program or Path(source_name).stem,
        "source": source_name,
        "total_sites": len(sites),
        "safe_sites": len(suggestions),
        "keep_sites": len(kept),
        "suggestions": suggestions,
        "kept": kept,
        **({"unobserved_sites": len(unobserved), "unobserved": unobserved} if site_counts is not None else {}),
    }


def build_report(
    counts: dict[str, int],
    catalogue: dict[str, Any] | None = None,
    *,
    program: str | None = None,
    source_path: Path | None = None,
    source_text: str | None = None,
    site_counts: dict[str, dict[str, int]] | None = None,
) -> dict[str, Any]:
    cat = catalogue if catalogue is not None else load_catalogue()
    rules_by_id = {r["id"]: r for r in cat.get("rules", [])}

    exercised: list[dict[str, Any]] = []
    by_status: dict[str, int] = {}
    by_calibration: dict[str, int] = {}
    assumed_ids: list[str] = []
    differs_ids: list[str] = []

    for rule_id in sorted(counts):
        hits = int(counts[rule_id])
        if hits <= 0:
            continue
        meta = rules_by_id.get(rule_id, {})
        status = meta.get("status", "UNKNOWN")
        cal = meta.get("calibration", "uncalibrated")
        cal_key = cal if isinstance(cal, str) else cal.get("status", "z/OS-measured")
        by_status[status] = by_status.get(status, 0) + 1
        by_calibration[cal_key] = by_calibration.get(cal_key, 0) + 1
        if status == "ASSUMED":
            assumed_ids.append(rule_id)
        elif status == "DIFFERS":
            differs_ids.append(rule_id)
        exercised.append(
            {
                "id": rule_id,
                "hits": hits,
                "family": meta.get("family", ""),
                "title": meta.get("title", ""),
                "status": status,
                "calibration": cal,
                "ibm": meta.get("ibm"),
            }
        )

    parts = [f"uses {len(exercised)} rules"]
    if by_status:
        status_bits = [f"{cnt} {st}" for st, cnt in sorted(by_status.items())]
        parts.append(", ".join(status_bits))
    if assumed_ids:
        parts.append(f"assumed: {', '.join(assumed_ids)}")
    if differs_ids:
        parts.append(f"differs: {', '.join(differs_ids)}")

    safe_to_simplify: list[dict[str, Any]] = []
    keep_runtime: list[dict[str, Any]] = []
    for rule_id, advice in QUIRK_SIMPLIFICATIONS.items():
        hits = int(counts.get(rule_id, 0))
        meta = rules_by_id.get(rule_id, {})
        entry = {
            "id": rule_id,
            "hits": hits,
            "title": meta.get("title", ""),
            **advice,
        }
        if hits == 0:
            safe_to_simplify.append(entry)
        else:
            keep_runtime.append(entry)

    report: dict[str, Any] = {
        "format": REPORT_FORMAT,
        "evidence": {
            "summary": "; ".join(parts),
            "total_rules_exercised": len(exercised),
            "by_status": by_status,
            "by_calibration": by_calibration,
            "rules": exercised,
        },
        "exit_route": {
            "safe_to_simplify": safe_to_simplify,
            "keep_runtime": keep_runtime,
        },
    }

    if source_path is not None and source_text is None:
        source_text = source_path.read_text(encoding="utf-8")
    if source_text is not None:
        source_name = str(source_path) if source_path is not None else (program or "<source>")
        report["program"] = _analyze_program(
            counts,
            program=program,
            source_text=source_text,
            source_name=source_name,
            site_counts=site_counts,
        )

    return report


def sweep_totals(work: Path, catalogue: dict[str, Any] | None = None) -> dict[str, Any]:
    """#10821: the call-site verdicts summed over a `proof_sweep.py --det-only` work directory run with
    GITGALAXY_TELEMETRY_SITES=1, judged by the program's hits and by each call's own, in total and per estate (the
    case name's first part). Each case counts its own program's service, not the programs it calls, so a shared callee
    is not counted once per case. Only proven cases count; the rest, and any without telemetry or service, are named."""
    cat = catalogue if catalogue is not None else load_catalogue()
    if (work / "det" / "summary.json").is_file():
        work = work / "det"  # proof_sweep.py's --work: the det leg has its own directory
    keys = ("total_sites", "safe_sites", "keep_sites", "unobserved_sites")
    out: dict[str, Any] = {
        "cases": 0,
        "not_proven": [],
        "no_telemetry": [],
        "no_service": [],
        "program": {},
        "site": {},
        "estates": {},
    }
    for row in json.loads((work / "summary.json").read_text(encoding="utf-8")):
        case = row["case"]
        if not row.get("proved"):
            out["not_proven"].append(case)
            continue
        report = work / case / "proof" / "report.json"
        sites = work / case / "proof" / "runtime_rule_sites.json"
        if not (report.is_file() and sites.is_file()):
            out["no_telemetry"].append(case)  # never read as "no quirk fired"
            continue
        name = f"{row['program'].replace('-', '')}service".lower()
        source = next((s for s in (work / case / "port").rglob("*Service.java") if s.stem.lower() == name), None)
        if source is None:
            out["no_service"].append(case)
            continue
        counts = json.loads(report.read_text(encoding="utf-8")).get("runtime_rules", {}).get("counts", {})
        site_counts = json.loads(sites.read_text(encoding="utf-8"))
        out["cases"] += 1
        estate = out["estates"].setdefault(case.split("-")[0], {"program": {}, "site": {}})
        for granularity, at in (("program", None), ("site", site_counts)):
            program = build_report(counts, cat, source_path=source, site_counts=at)["program"]
            for total in (out[granularity], estate[granularity]):
                for key in keys:
                    total[key] = total.get(key, 0) + program.get(key, 0)
    return out


def render_markdown(report: dict[str, Any]) -> str:
    ev = report["evidence"]
    ex = report["exit_route"]
    prog = report.get("program")
    heading = (
        f"# cobolrt Rule Evidence & Exit-Route Report — {prog['name']}"
        if prog
        else "# cobolrt Rule Evidence & Exit-Route Report"
    )
    lines = [
        heading,
        "",
        f"**Format:** `{report.get('format', REPORT_FORMAT)}`  ",
        f"**Evidence summary:** {ev['summary']}",
        "",
        "## Exercised Rules (#4713)",
        "",
        "| Rule ID | Hits | Status | Calibration | Title |",
        "|---|---:|---|---|---|",
    ]
    lines.extend(
        f"| `{r['id']}` | {r['hits']} | {r['status']} | {r['calibration']} | {r['title']} |" for r in ev["rules"]
    )

    lines += [
        "",
        "## Safe Plain-Java Simplifications (#4716 — 0 quirk hits)",
        "",
    ]
    if ex["safe_to_simplify"]:
        for item in ex["safe_to_simplify"]:
            lines.append(f"- **`{item['id']}`**: {item['simplification']} *(Guard: {item['guard']})*")
    else:
        lines.append("- None (every tracked quirk fired during this run).")

    lines += [
        "",
        "## Quirks That Fired (Keep cobolrt semantics)",
        "",
    ]
    if ex["keep_runtime"]:
        for item in ex["keep_runtime"]:
            lines.append(f"- **`{item['id']}`** ({item['hits']} hits): {item['title']}")
    else:
        lines.append("- None.")

    if prog:
        lines += [
            "",
            f"## Per-Program Call-Site Analysis: `{prog['name']}`",
            "",
            f"- **Source:** `{prog['source']}`",
            (
                f"- **Scanned `cobolrt` call sites:** {prog['total_sites']} "
                f"({prog['safe_sites']} safe to simplify, {prog['keep_sites']} keep `cobolrt`"
                + (f", {prog['unobserved_sites']} unobserved" if "unobserved_sites" in prog else "")
                + ")"
            ),
            "",
            "### Suggested Simplifications",
            "",
        ]
        if prog["suggestions"]:
            lines += [
                "| Line | Method | Category | Replacement | Evidence | Test to keep |",
                "|---:|---|---|---|---|---|",
            ]
            for s in prog["suggestions"]:
                lines.append(
                    f"| {s['line']} | `{s['method']}` | `{s['category']}` "
                    f"| {s['replacement']} | {s['evidence']['summary']} | {s['test_to_keep']} |"
                )
        else:
            lines.append("- None (all scanned call sites had at least one governing quirk fire).")

        lines += [
            "",
            "### Call Sites Keeping `cobolrt` Semantics",
            "",
        ]
        if prog["kept"]:
            lines += [
                "| Line | Method | Category | Evidence |",
                "|---:|---|---|---|",
            ]
            for k in prog["kept"]:
                lines.append(f"| {k['line']} | `{k['method']}` | `{k['category']}` | {k['evidence']['summary']} |")
        else:
            lines.append("- None.")
        if prog.get("unobserved"):  # #10821: a sites run, and these calls never ran on the proven inputs
            lines += ["", "### Call Sites Not Observed (no verdict: the proven inputs never ran them)", "",
                      "| Line | Method | Category | Evidence |", "|---:|---|---|---|"]  # fmt: skip
            for k in prog["unobserved"]:
                lines.append(f"| {k['line']} | `{k['method']}` | `{k['category']}` | {k['evidence']['summary']} |")

    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Generate #4713 evidence and #4716 exit-route report from RuleTelemetry JSON"
    )
    ap.add_argument("telemetry_json", type=Path, nargs="?", help="Path to JSON file produced by RuleTelemetry.toJson()")
    ap.add_argument(
        "--sweep",
        type=Path,
        default=None,
        help="#10821: a det proof sweep's --work directory (run with GITGALAXY_TELEMETRY_SITES=1): print the totals",
    )
    ap.add_argument(
        "--source",
        type=Path,
        default=None,
        help="Optional translated *Service.java for per-program call-site suggestions",
    )
    ap.add_argument(
        "--sites",
        type=Path,
        default=None,
        help="#10821: per-call-site telemetry (runtime_rule_sites.json); judge each call by its own hits",
    )
    ap.add_argument("--program", type=str, default=None, help="Optional COBOL program name (defaults to --source stem)")
    ap.add_argument("--format", choices=("json", "md"), default="md")
    ap.add_argument("--output", type=Path, default=None, help="Optional output file path (defaults to stdout)")
    args = ap.parse_args(argv)
    if args.sweep is not None:
        print(json.dumps(sweep_totals(args.sweep), indent=2))
        return 0
    if args.telemetry_json is None:
        ap.error("give a telemetry JSON file, or --sweep DIR")
    counts = json.loads(args.telemetry_json.read_text(encoding="utf-8"))
    site_counts = json.loads(args.sites.read_text(encoding="utf-8")) if args.sites is not None else None
    report = build_report(counts, program=args.program, source_path=args.source, site_counts=site_counts)
    rendered = json.dumps(report, indent=2) + "\n" if args.format == "json" else render_markdown(report)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
