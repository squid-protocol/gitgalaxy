#!/usr/bin/env python3
"""Java-likeness ratchet: the det translator's output must not read less like Java over time (#10917, part of #10900).

    python tests/tools/likeness_ratchet.py run     --work DIR --out M.json [--shard I/N] [case ...]   # translate + measure
    python tests/tools/likeness_ratchet.py measure --work DIR --typed-report T.json --out M.json     # measure only
    python tests/tools/likeness_ratchet.py merge   M1.json M2.json ... --out M.json                  # join shards
    python tests/tools/likeness_ratchet.py check   M.json ... [--summary FILE] [--require-baseline]  # the CI gate
    python tests/tools/likeness_ratchet.py update  M.json ...                                        # one-way baseline
    python tests/tools/likeness_ratchet.py allow   M.json ... --scope S --metric NAME --issue N --why TEXT

A run translates every equivalence case once (det_typed_report.py: `det_port.py run --translate-only --typed --groups`),
counts each case's port tree with java_likeness_score.code_markers (regex over the Java text: no scan, seconds), and
takes the working-storage typed counts from the typed report. `tests/java_likeness_baseline.json` holds the per-case raw
counts, so CI translates only the head, never the base.

Two tiers, both exact (translation is deterministic: there is no runner noise, so no tolerance):

* blocking: per scope (`all`, and each corpus as `group:NAME`) the typed share (the #10822 goal measure, and the same
  leaving out typed items no statement names), runtime calls, dispatch markers and COBOL-style names per 100 lines, the
  byte-backed field share and the share of methods over 60 lines; and each program's typed item count (the typed goal's
  denominator: 363 programs). A scope's value is computed over the cases and programs present on BOTH sides, so adding or
  removing a case, or running a subset, never trips it.
* warning: one case's calls / dispatch markers / COBOL-style names per 100 lines or its dispatch-marker count going up.

A blocking regression passes only with a recorded reason (`allow`): the scope, the metric, the value now accepted, the
issue and why. A reason lowers one floor and is dropped by `update` once the number recovers. `update` only moves
numbers the better way: a case entry is replaced when none of its gated rates got worse; new cases are added.

Exit codes: 0 pass, 1 a blocking regression, 2 an incomplete run (a case skipped or failed to translate, a corpus missing).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parent.parent
BASELINE = REPO_ROOT / "tests" / "java_likeness_baseline.json"
SCHEMA = 1
SCREEN_MAP_CAUSE = "screen map field (BMS symbolic map)"  # det_typed_report.SCREEN_MAP_CAUSE, kept in step by a test

# metric -> (direction, label); "up" is better for typed shares, "down" for residue
METRICS: dict[str, tuple[str, str]] = {
    "typed_share": ("up", "typed share of working-storage items"),
    "typed_share_named": ("up", "typed share, leaving out typed items no statement names"),
    "runtime_calls_per_100_loc": ("down", "cobolrt calls per 100 lines"),
    "dispatch_markers_per_100_loc": ("down", "dispatcher markers per 100 lines"),
    "cobol_style_names_per_100_loc": ("down", "COBOL-style names per 100 lines"),
    "byte_field_share": ("down", "fields still held as mainframe bytes"),
    "methods_over_60_share": ("down", "methods over 60 lines"),
}
CASE_WARN = ("runtime_calls_per_100_loc", "dispatch_markers_per_100_loc", "cobol_style_names_per_100_loc")
COUNT_KEYS = (
    "runtime_calls",
    "dispatch_markers",
    "cobol_style_names",
    "byte_fields",
    "typed_fields",
    "methods",
    "methods_over_60_lines",
)


# --- measuring -------------------------------------------------------------------------------------------------------


def case_entry(group: str, loc: int, counts: dict) -> dict:
    return {"group": group, "loc": int(loc), **{k: int(counts.get(k, 0)) for k in COUNT_KEYS}}


def program_entry(p: dict) -> dict:
    """The counts of one det_typed_report program record: typed, demoted (typable but a statement used its bytes) and
    static (never a candidate), with the BMS screen-map items and the typed-but-unnamed items split out."""
    static = p.get("static", {})
    return {
        "typed": int(p["typed"]),
        "demoted": len(p.get("demoted", {})),
        "static": int(sum(static.values())),
        "screen_map": int(static.get(SCREEN_MAP_CAUSE, 0)),
        "typed_unused": int(p.get("typed_unused", 0)),
    }


def measure_tree(tree: Path) -> tuple[int, dict]:
    sys.path.insert(0, str(TOOLS))
    import java_likeness_score as jls

    m = jls.code_markers(tree)
    return m["loc"], m["counts"]


def measure(work: Path, typed_report: Path, groups: dict[str, str] | None = None) -> dict:
    """Metrics of a translate-only work directory (det_port.py's summary.json + <case>/port) and its typed report."""
    summary = json.loads((work / "summary.json").read_text(encoding="utf-8"))
    report = json.loads(typed_report.read_text(encoding="utf-8"))
    if groups is None:
        sys.path.insert(0, str(TOOLS))
        import equivalence as eq

        groups = {c["case"]: eq.load_case(c["case"])["corpus"] for c in summary if "skipped" not in c}
    cases = {}
    for c in summary:
        if "skipped" in c or c.get("translated") is False:
            continue
        loc, counts = measure_tree(work / c["case"] / "port")
        cases[c["case"]] = case_entry(groups.get(c["case"], "?"), loc, counts)
    return {
        "schema": SCHEMA,
        "commit": report.get("commit", ""),
        "cases": dict(sorted(cases.items())),
        "programs": {k: program_entry(p) for k, p in sorted(report.get("programs", {}).items())},
        "skipped": sorted(report.get("cases_skipped", [])),
        "failed": sorted(report.get("cases_failed", [])),
    }


def merge(parts: list[dict]) -> dict:
    out: dict = {"schema": SCHEMA, "commit": "", "cases": {}, "programs": {}, "skipped": [], "failed": []}
    for p in parts:
        out["commit"] = out["commit"] or p.get("commit", "")
        out["cases"].update(p.get("cases", {}))
        out["programs"].update(p.get("programs", {}))  # a program many cases run is the same record in each shard
        out["skipped"] += p.get("skipped", [])
        out["failed"] += p.get("failed", [])
    for k in ("cases", "programs"):
        out[k] = dict(sorted(out[k].items()))
    out["skipped"], out["failed"] = sorted(set(out["skipped"])), sorted(set(out["failed"]))
    return out


# --- arithmetic (exact) ----------------------------------------------------------------------------------------------


def _ratio(n: int, d: int) -> Fraction | None:
    return Fraction(n, d) if d else None


def case_rates(e: dict) -> dict[str, Fraction | None]:
    loc = e["loc"]
    return {
        "runtime_calls_per_100_loc": _ratio(100 * e["runtime_calls"], loc),
        "dispatch_markers_per_100_loc": _ratio(100 * e["dispatch_markers"], loc),
        "cobol_style_names_per_100_loc": _ratio(100 * e["cobol_style_names"], loc),
        "byte_field_share": _ratio(e["byte_fields"], e["byte_fields"] + e["typed_fields"]),
        "methods_over_60_share": _ratio(e["methods_over_60_lines"], e["methods"]),
    }


def scope_values(cases: list[dict], programs: list[dict]) -> dict[str, Fraction | None]:
    """The gated metrics of a set of case entries and a set of program entries."""
    tot = {k: sum(e[k] for e in cases) for k in ("loc", *COUNT_KEYS)}
    vals = case_rates(tot)
    typed = sum(p["typed"] for p in programs)
    counted = sum(p["typed"] + p["demoted"] + p["static"] - p["screen_map"] for p in programs)
    unused = sum(p["typed_unused"] for p in programs)
    vals["typed_share"] = _ratio(typed, counted)
    vals["typed_share_named"] = _ratio(typed - unused, counted - unused)
    return vals


def fmt(v: Fraction | None, metric: str) -> str:
    if v is None:
        return "n/a"
    pct = metric.endswith("share") or metric.startswith("typed_share")
    return f"{float(v) * 100:.3f}%" if pct else f"{float(v):.3f}"


def worse(metric: str, now: Fraction | None, floor: Fraction | None) -> bool:
    if now is None or floor is None:
        return False
    return now < floor if METRICS[metric][0] == "up" else now > floor


def program_group(key: str) -> str:
    return key.split(":")[0]


def scopes(m: dict, common_cases: set[str], common_programs: set[str]) -> dict[str, dict[str, Fraction | None]]:
    cases = {n: e for n, e in m["cases"].items() if n in common_cases}
    progs = {k: p for k, p in m["programs"].items() if k in common_programs}
    out = {"all": scope_values(list(cases.values()), list(progs.values()))}
    for g in sorted({e["group"] for e in cases.values()} | {program_group(k) for k in progs}):
        out[f"group:{g}"] = scope_values(
            [e for e in cases.values() if e["group"] == g], [p for k, p in progs.items() if program_group(k) == g]
        )
    return out


# --- check -----------------------------------------------------------------------------------------------------------


def parse_fraction(s: str) -> Fraction:
    return Fraction(s)


def floors_with_reasons(base_scopes: dict, reasons: list[dict]) -> tuple[dict, set[tuple[str, str]]]:
    """The baseline values, each lowered by its recorded reason (a reason's `accepts` is the worst value now allowed)."""
    floors = {s: dict(v) for s, v in base_scopes.items()}
    used: set[tuple[str, str]] = set()
    for r in reasons:
        s, metric = r["scope"], r["metric"]
        cur = floors.get(s, {}).get(metric)
        acc = parse_fraction(r["accepts"])
        if cur is not None and worse(metric, acc, cur):
            floors[s][metric] = acc
            used.add((s, metric))
    return floors, used


def check(baseline: dict, current: dict) -> dict:
    """Compare. Returns {"regressions", "warnings", "info", "rows"}; a regression is blocking."""
    common_c = set(baseline["cases"]) & set(current["cases"])
    common_p = set(baseline["programs"]) & set(current["programs"])
    base_scopes = scopes(baseline, common_c, common_p)
    cur_scopes = scopes(current, common_c, common_p)
    floors, reasoned = floors_with_reasons(base_scopes, baseline.get("reasons", []))
    regressions: list[str] = []
    warnings: list[str] = []
    rows = []
    for s, vals in cur_scopes.items():
        for metric in METRICS:
            now, was = vals.get(metric), floors.get(s, {}).get(metric)
            bad = worse(metric, now, was)
            rows.append((s, metric, base_scopes.get(s, {}).get(metric), was, now, bad, (s, metric) in reasoned))
            if bad:
                regressions.append(
                    f"{s} {metric}: {fmt(was, metric)} -> {fmt(now, metric)} ({METRICS[metric][1]} got worse)"
                )
    for k in sorted(common_p):  # the strict tier: a program's typed items never fall
        b, c = baseline["programs"][k], current["programs"][k]
        if c["typed"] < b["typed"] and not _program_reasoned(baseline, k, c["typed"]):
            regressions.append(f"program {k}: typed items {b['typed']} -> {c['typed']}")
    for n in sorted(common_c):
        b, c = case_rates(baseline["cases"][n]), case_rates(current["cases"][n])
        for metric in CASE_WARN:
            if worse(metric, c[metric], b[metric]):
                warnings.append(f"case {n} {metric}: {fmt(b[metric], metric)} -> {fmt(c[metric], metric)}")
        if current["cases"][n]["dispatch_markers"] > baseline["cases"][n]["dispatch_markers"]:
            warnings.append(
                f"case {n} dispatch markers: {baseline['cases'][n]['dispatch_markers']} -> "
                f"{current['cases'][n]['dispatch_markers']}"
            )
    info = {
        "new_cases": sorted(set(current["cases"]) - set(baseline["cases"])),
        "removed_cases": sorted(set(baseline["cases"]) - set(current["cases"])),
        "new_programs": len(set(current["programs"]) - set(baseline["programs"])),
        "compared_cases": len(common_c),
        "compared_programs": len(common_p),
    }
    return {"regressions": regressions, "warnings": warnings, "info": info, "rows": rows}


def _program_reasoned(baseline: dict, key: str, now: int) -> bool:
    return any(
        r["scope"] == f"program:{key}" and r["metric"] == "typed" and now >= int(Fraction(r["accepts"]))
        for r in baseline.get("reasons", [])
    )


def markdown(res: dict) -> str:
    lines = ["## Java-likeness ratchet", ""]
    i = res["info"]
    lines.append(f"Compared {i['compared_cases']} cases and {i['compared_programs']} programs against the baseline.")
    if i["new_cases"] or i["removed_cases"]:
        lines.append(
            f"New cases (not gated until `update`): {len(i['new_cases'])}; removed: {len(i['removed_cases'])}."
        )
    lines += ["", "| scope | metric | baseline | floor | now | |", "|---|---|---|---|---|---|"]
    for s, metric, base, floor, now, bad, reasoned in res["rows"]:
        if s != "all" and not bad:
            continue  # the per-group rows only when one failed; the table stays one screen
        mark = "REGRESSION" if bad else ("ok (reason on file)" if reasoned else "ok")
        lines.append(f"| {s} | {metric} | {fmt(base, metric)} | {fmt(floor, metric)} | {fmt(now, metric)} | {mark} |")
    if res["regressions"]:
        lines += ["", "### Regressions (blocking)"] + [f"- {r}" for r in res["regressions"]]
        fix_hint = (
            "Fix the change, or record why with `likeness_ratchet.py allow ... --issue N --why TEXT` (a reviewed edit "
            "to tests/java_likeness_baseline.json)."
        )
        lines += ["", fix_hint]
    if res["warnings"]:
        shown = res["warnings"][:40]
        lines += ["", f"### Case warnings ({len(res['warnings'])}, not blocking)"] + [f"- {w}" for w in shown]
        if len(res["warnings"]) > len(shown):
            lines.append(f"- ... {len(res['warnings']) - len(shown)} more")
    return "\n".join(lines) + "\n"


# --- baseline --------------------------------------------------------------------------------------------------------


def load_baseline(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def update(baseline: dict | None, current: dict) -> dict:
    """One-way: a case entry is replaced only when none of its gated rates got worse; a program's typed count only
    rises; new cases and programs are added; removed ones are dropped; a reason whose value is beaten is dropped."""
    if baseline is None:
        baseline = {"cases": {}, "programs": {}, "reasons": []}
    out = {
        "schema": SCHEMA,
        "commit": current.get("commit", ""),
        "cases": {},
        "programs": {},
        "reasons": list(baseline.get("reasons", [])),
    }
    for n, e in current["cases"].items():
        old = baseline["cases"].get(n)
        if old is None:
            out["cases"][n] = e
            continue
        r_old, r_new = case_rates(old), case_rates(e)
        regressed = any(worse(m, r_new[m], r_old[m]) for m in r_new)
        out["cases"][n] = old if regressed else e
    for k, p in current["programs"].items():
        old = baseline["programs"].get(k)
        out["programs"][k] = old if old is not None and p["typed"] < old["typed"] else p
    out["cases"], out["programs"] = dict(sorted(out["cases"].items())), dict(sorted(out["programs"].items()))
    # a reason is kept only while this run is still worse than the (updated) baseline: once it recovers, the reason is stale
    cc, cp = set(out["cases"]) & set(current["cases"]), set(out["programs"]) & set(current["programs"])
    base_sc, cur_sc = scopes(out, cc, cp), scopes(current, cc, cp)
    keep = []
    for r in out["reasons"]:
        if r["scope"].startswith("program:") and r["metric"] == "typed":
            key = r["scope"][len("program:") :]
            if key in cp and current["programs"][key]["typed"] < out["programs"][key]["typed"]:
                keep.append(r)
        elif worse(
            r["metric"], cur_sc.get(r["scope"], {}).get(r["metric"]), base_sc.get(r["scope"], {}).get(r["metric"])
        ):
            keep.append(r)
    out["reasons"] = keep
    return out


def allow(baseline: dict, current: dict, scope: str, metric: str, issue: int, why: str) -> dict:
    """Record the current value of (scope, metric) as accepted, with its issue and reason. `--scope all` also records
    each corpus scope that got worse on the same metric: one change, one reason, however many groups it moved."""
    if not why.strip() or issue <= 0:
        raise SystemExit("an allowance needs --issue N and --why TEXT")
    reasons = [r for r in baseline.get("reasons", [])]

    def put(sc: str, accepts: Fraction) -> None:
        nonlocal reasons
        reasons = [r for r in reasons if (r["scope"], r["metric"]) != (sc, metric)]
        reasons.append({"scope": sc, "metric": metric, "accepts": str(accepts), "issue": issue, "why": why})

    if scope.startswith("program:") and metric == "typed":
        put(scope, Fraction(current["programs"][scope[len("program:") :]]["typed"]))
        return {**baseline, "reasons": reasons}
    if metric not in METRICS:
        raise SystemExit(f"unknown metric {metric!r}; one of {', '.join(METRICS)}")
    cc, cp = set(baseline["cases"]) & set(current["cases"]), set(baseline["programs"]) & set(current["programs"])
    now, was = scopes(current, cc, cp), scopes(baseline, cc, cp)
    if now.get(scope, {}).get(metric) is None:
        raise SystemExit(f"no value for {scope} {metric} in this run")
    put(scope, now[scope][metric])
    if scope == "all":
        for sc, vals in now.items():
            if sc != "all" and worse(metric, vals.get(metric), was.get(sc, {}).get(metric)):
                put(sc, vals[metric])
    return {**baseline, "reasons": reasons}


# --- running ---------------------------------------------------------------------------------------------------------


def shard_cases(names: list[str], i: int, n: int) -> list[str]:
    """Shard i of n (0-based), round-robin over the sorted cases so the slow corpora spread across the shards."""
    return sorted(names)[i::n]


def parse_shard(s: str) -> tuple[int, int]:
    a, _, b = s.partition("/")
    i, n = int(a), int(b)
    if not 0 <= i < n:
        raise argparse.ArgumentTypeError(f"--shard I/N wants 0 <= I < N, got {s}")
    return i, n


def run(work: Path, cases: list[str], shard: tuple[int, int] | None) -> dict:
    sys.path.insert(0, str(TOOLS))
    sys.path.insert(0, str(REPO_ROOT))
    if not cases:
        import det_port

        cases = det_port.all_cases()
    if shard:
        cases = shard_cases(cases, *shard)
    work.mkdir(parents=True, exist_ok=True)
    report = work / "typed_report.json"
    cmd = [sys.executable, str(TOOLS / "det_typed_report.py"), "--work", str(work), "--out", str(report), *cases]
    proc = subprocess.run(cmd, check=False)
    if proc.returncode:
        raise SystemExit(f"det_typed_report.py exited {proc.returncode}")
    return measure(work, report)


def incomplete(m: dict) -> list[str]:
    out = [f"skipped (corpus missing?): {c}" for c in m.get("skipped", [])]
    return out + [f"failed to translate: {c}" for c in m.get("failed", [])]


def _load_metrics(paths: list[Path]) -> dict:
    return merge([json.loads(p.read_text(encoding="utf-8")) for p in paths])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("cases", nargs="*")
    r.add_argument("--work", type=Path, required=True)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--shard", type=parse_shard, help="I/N: this shard's slice of the cases (0-based)")
    me = sub.add_parser("measure")
    me.add_argument("--work", type=Path, required=True)
    me.add_argument("--typed-report", type=Path, required=True)
    me.add_argument("--out", type=Path, required=True)
    mg = sub.add_parser("merge")
    mg.add_argument("parts", nargs="+", type=Path)
    mg.add_argument("--out", type=Path, required=True)
    for name in ("check", "update", "allow"):
        c = sub.add_parser(name)
        c.add_argument("metrics", nargs="+", type=Path)
        c.add_argument("--baseline", type=Path, default=BASELINE)
        if name == "check":
            c.add_argument("--summary", type=Path, help="write the markdown here (the job summary)")
            c.add_argument("--require-baseline", action="store_true")
        if name == "allow":
            c.add_argument("--scope", required=True, help="all | group:CORPUS | program:CORPUS:SOURCE:UNIT")
            c.add_argument("--metric", required=True)
            c.add_argument("--issue", type=int, required=True)
            c.add_argument("--why", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "run":
        m = run(a.work, a.cases, a.shard)
        a.out.write_text(json.dumps(m, indent=1) + "\n", encoding="utf-8")
        bad = incomplete(m)
        print(f"{len(m['cases'])} cases, {len(m['programs'])} programs measured -> {a.out}")
        for line in bad:
            print(f"INCOMPLETE {line}", file=sys.stderr)
        return 2 if bad else 0
    if a.cmd == "measure":
        a.out.write_text(json.dumps(measure(a.work, a.typed_report), indent=1) + "\n", encoding="utf-8")
        return 0
    if a.cmd == "merge":
        a.out.write_text(json.dumps(_load_metrics(a.parts), indent=1) + "\n", encoding="utf-8")
        return 0

    current = _load_metrics(a.metrics)
    base = load_baseline(a.baseline)
    if a.cmd == "check":
        bad = incomplete(current)
        if bad:
            for line in bad:
                print(f"INCOMPLETE {line}", file=sys.stderr)
            return 2  # a skipped case would hide a regression: never a pass
        if base is None:
            msg = f"no baseline at {a.baseline} (seed pending): nothing to compare"
            print(msg)
            if a.summary:
                a.summary.write_text(f"## Java-likeness ratchet\n\n{msg}\n", encoding="utf-8")
            return 1 if a.require_baseline else 0
        res = check(base, current)
        text = markdown(res)
        print(text)
        if a.summary:
            a.summary.write_text(text, encoding="utf-8")
        return 1 if res["regressions"] else 0
    if a.cmd == "update":
        if incomplete(current):
            print("refusing to update from an incomplete run", file=sys.stderr)
            return 2
        a.baseline.write_text(json.dumps(update(base, current), indent=1) + "\n", encoding="utf-8")
        print(f"baseline written: {a.baseline}")
        return 0
    if base is None:
        raise SystemExit("allow needs an existing baseline")
    a.baseline.write_text(
        json.dumps(allow(base, current, a.scope, a.metric, a.issue, a.why), indent=1) + "\n", encoding="utf-8"
    )
    print(f"reason recorded for {a.scope} {a.metric} (issue #{a.issue})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
