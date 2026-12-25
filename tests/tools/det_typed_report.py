#!/usr/bin/env python3
"""#10822: how many working-storage items the det ports still hold as bytes, and why.

    python tests/tools/det_typed_report.py --work DIR [--out report.json] [--compare old.json] [case ...]

Translates every equivalence case (`det_port.py run --translate-only --typed --groups`, cache off) and counts, once per
program, each elementary named WORKING-STORAGE / LOCAL-STORAGE item as typed or byte-backed. LINKAGE and FILE records
are the boundary and are not counted. A byte-backed item is either

* demoted: it could be typed, and a statement used its bytes. The causes are the statements of the translation attempt
  that demoted it; `only cause` counts the items with no other one (what fixing that cause alone could type); or
* never a candidate: the first rule of `liftable_with_reasons` that shuts it out (OCCURS, REDEFINES, ...).

The translator is wrapped, not changed."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parent.parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO_ROOT))

OUTSIDE = "outside a statement"


def statement_cause(kind: str, text: str) -> str:
    """The name a statement is counted under: its verb, an EXEC with its CICS / DLI command or `SQL`."""
    if kind != "EXEC":
        return kind
    words = re.sub(r"(?i)\A\s*EXEC\s+", "", text).upper().split()
    if not words or words[0] == "SQL":
        return "SQL"
    two = words[1:3] if len(words) > 2 and words[1] in ("GET", "PUT", "WEB", "SEND", "RECEIVE") else words[1:2]
    return " ".join([words[0], *(w.split("(")[0] for w in two)])


def static_cause(item: Any, names: Counter, overlaid: set[str]) -> str:
    """Why an item that is not typed and was never demoted could not be a candidate."""
    chain, x = [], item
    while x is not None:
        chain.append(x)
        x = x.parent
    if item.depending or any(c.occurs > 1 for c in chain):
        return "in a table (OCCURS)"
    if item.justified:
        return "JUSTIFIED"
    if names[item.name] > 1:
        return "name declared more than once"
    plain = item.category in ("ALPHANUMERIC", "ALPHABETIC") and item.usage == "DISPLAY"
    number = item.category == "NUMERIC" and item.usage in ("PACKED", "DISPLAY", "BINARY", "COMP-5")
    if not (plain or number):
        return f"unsupported type ({item.category} {item.usage})"
    if number and item.usage in ("BINARY", "COMP-5") and (item.scale or (not item.signed and item.size >= 8)):
        return "binary with decimals or unsigned 8 bytes"
    root = chain[-1]
    if root.name in overlaid:
        first = root.children[0] if root.children else None
        # a BMS symbolic map opens with the 12 bytes of the terminal I/O area prefix, and its output view redefines it
        if first is not None and first.name == "FILLER" and first.size == 12:
            return "screen map field (BMS symbolic map)"
        return "record with REDEFINES"
    return "number with no usable initial VALUE" if number else "other"


def classify(records: list, lifted: dict, demoted: dict[str, set[str]]) -> dict[str, Any]:
    """One program's items: {"typed": n, "demoted": {name: [causes]}, "static": {cause: n}}."""
    names = Counter(it.name for r in records for it in r.walk())
    out: dict[str, Any] = {"typed": 0, "demoted": {}, "static": Counter()}
    # the 01 records a REDEFINES touches: redefining, redefined, or holding one
    overlaid = {r.redefines for r in records if r.redefines}
    overlaid |= {r.name for r in records if any(x.redefines for x in r.walk())}
    for rec in records:
        if rec.section not in ("WORKING-STORAGE", "LOCAL-STORAGE") or rec.name in (
            "DFHAID",
            "DFHBMSCA",
            "DFHEIBLK",
            "DIB",
        ):
            continue
        for it in rec.walk():
            if it.children or not it.pic or it.name == "FILLER":
                continue
            if id(it) in lifted:
                out["typed"] += 1
            elif it.name in demoted:
                out["demoted"][it.name] = sorted(demoted[it.name])
            else:
                out["static"][static_cause(it, names, overlaid)] += 1
    out["static"] = dict(out["static"])
    return out


def summarise(programs: dict[str, dict]) -> dict[str, Any]:
    """Totals, causes and corpora over {"corpus:source:unit": classify() result}."""
    total: Counter = Counter()
    any_cause: Counter = Counter()
    only: Counter = Counter()
    static: Counter = Counter()
    by_corpus: dict[str, Counter] = {}
    for key, p in programs.items():
        here = by_corpus.setdefault(key.split(":")[0], Counter())
        counts = {"typed": p["typed"], "demoted": len(p["demoted"]), "static": sum(p["static"].values())}
        total.update(counts)
        here.update(counts)
        static.update(p["static"])
        for causes in p["demoted"].values():
            any_cause.update(causes)
            if len(causes) == 1:
                only[causes[0]] += 1
    return {
        "totals": {k: total[k] for k in ("typed", "demoted", "static")},
        "demoted_by_cause": {c: {"items": n, "only_cause": only[c]} for c, n in any_cause.most_common()},
        "static_by_cause": dict(static.most_common()),
        "by_corpus": {c: dict(v) for c, v in sorted(by_corpus.items())},
    }


def markdown(report: dict[str, Any], old: dict[str, Any] | None = None) -> str:
    s = report["summary"]
    before = old["summary"] if old else None

    def delta(now: int, then: int | None) -> str:
        return "" if before is None else f" ({now - (then or 0):+d})"

    t = s["totals"]
    items = sum(t.values())
    out = [
        (
            f"Commit {report['commit']}: {report['programs_counted']} programs, {items} items, "
            f"{t['typed']} typed ({100 * t['typed'] / items if items else 0:.1f}%)."
        ),
        "",
        "| group | items |",
        "|---|---|",
        *(f"| {k} | {t[k]}{delta(t[k], before and before['totals'][k])} |" for k in t),
        "",
        "| demoted by | items | only cause |",
        "|---|---|---|",
    ]
    for c, v in s["demoted_by_cause"].items():
        then = before["demoted_by_cause"].get(c, {}) if before else {}
        out.append(
            f"| {c} | {v['items']}{delta(v['items'], then.get('items'))} "
            f"| {v['only_cause']}{delta(v['only_cause'], then.get('only_cause'))} |"
        )
    out += ["", "| never a candidate | items |", "|---|---|"]
    for c, n in s["static_by_cause"].items():
        out.append(f"| {c} | {n}{delta(n, before and before['static_by_cause'].get(c))} |")
    return "\n".join(out) + "\n"


class Recorder:
    """Wraps the translator and keeps, per program, what the last translation typed and why items were demoted."""

    def __init__(self) -> None:
        self.programs: dict[str, dict] = {}
        self.frames: list[dict] = []
        self.demoted: dict[str, dict[str, set[str]]] = {}
        self.key = lambda program, unit: f"{program}:{unit or ''}"

    def install(self, P: Any, G: Any) -> None:
        translate, liftable, statement, violate = P._translate, P.liftable_with_reasons, G.Gen.statement, G.Gen.violate
        rec = self

        def _translate(program: Path, *a: Any, **k: Any) -> Any:
            # (unit is _translate's 12th argument: program first, `a` holds the rest)
            unit = k.get("unit", a[10] if len(a) > 10 else None)
            key = rec.key(program, unit)
            frame: dict[str, Any] = {"stack": [], "records": None, "lifted": {}, "seen": {}}
            rec.frames.append(frame)
            try:
                out = translate(program, *a, **k)
            except G.LiftViolation:
                # only the causes of the attempt that demoted an item: a retry no longer types it
                for name, causes in frame["seen"].items():
                    rec.demoted.setdefault(key, {}).setdefault(name, set(causes))
                raise
            finally:
                rec.frames.pop()
            if frame["records"] is not None:
                rec.programs[key] = classify(frame["records"], frame["lifted"], rec.demoted.get(key, {}))
            return out

        def liftable_with_reasons(records: list, *a: Any, **k: Any) -> Any:
            out, reasons = liftable(records, *a, **k)
            if rec.frames:
                rec.frames[-1].update(records=records, lifted=out)
            return out, reasons

        def _statement(gen: Any, s: Any, ind: str) -> Any:
            stack = rec.frames[-1]["stack"] if rec.frames else []
            stack.append(statement_cause(s.kind, s.text))
            try:
                return statement(gen, s, ind)
            finally:
                stack.pop()

        def _violate(gen: Any, it: Any) -> str:
            if rec.frames:
                f = rec.frames[-1]
                f["seen"].setdefault(it.name, set()).add(f["stack"][-1] if f["stack"] else OUTSIDE)
            return violate(gen, it)

        P._translate, P.liftable_with_reasons, G.Gen.statement, G.Gen.violate = (
            _translate,
            liftable_with_reasons,
            _statement,
            _violate,
        )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", nargs="*", help="default: every case")
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--out", type=Path, help="default: WORK/typed_report.json")
    ap.add_argument("--compare", type=Path, help="an earlier report.json: show the change beside each count")
    args = ap.parse_args()

    import equivalence_cache as ec

    os.environ[ec.CACHE_ENV] = "off"  # a cached port is not translated: nothing to record
    import det_port
    import equivalence as eq

    from gitgalaxy.tools.cobol_to_java.det import gen as G
    from gitgalaxy.tools.cobol_to_java.det import program as P

    names = args.cases or det_port.all_cases()
    recorder = Recorder()
    # keyed by corpus and source file, so a program many cases run is counted once
    current: dict[str, str] = {}
    recorder.key = lambda program, unit: f"{current['corpus']}:{Path(program).name}:{unit or ''}"
    recorder.install(P, G)
    port_case = det_port.port_case
    failed: list[str] = []

    def one(name: str, *a: Any, **k: Any) -> dict[str, Any]:
        current["corpus"] = eq.load_case(name)["corpus"]
        res = port_case(name, *a, **k)
        if res.get("translated") is False:
            failed.append(f"{name}: {res.get('error')}")
        return res

    det_port.port_case = one
    argv, sys.argv = sys.argv, ["det_port.py", "run", *names, "--translate-only", "--groups", "--work", str(args.work)]
    try:
        det_port.main()
    finally:
        sys.argv = argv
    summary = json.loads((args.work / "summary.json").read_text(encoding="utf-8"))
    skipped = [x["case"] for x in summary if "skipped" in x]
    commit = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    report = {
        "commit": commit,
        "cases": len(names),
        "cases_skipped": skipped,
        "cases_failed": failed,
        "programs_counted": len(recorder.programs),
        "summary": summarise(recorder.programs),
        "programs": dict(sorted(recorder.programs.items())),
    }
    out = args.out or args.work / "typed_report.json"
    out.write_text(json.dumps(report, indent=1, sort_keys=False) + "\n", encoding="utf-8")
    old = json.loads(args.compare.read_text(encoding="utf-8")) if args.compare else None
    print(markdown(report, old))
    print(f"cases {len(names)}, skipped {len(skipped)}, failed to translate {len(failed)}; report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
