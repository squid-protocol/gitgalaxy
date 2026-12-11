#!/usr/bin/env python3
"""Java-likeness spot check: a fixed sample of equivalence cases translated (and, by default, proved) under the Java-like
profile, each run kept as a labelled snapshot and compared with an earlier one -- the fast loop for prototyping the
translator (branch proto/java-like); the full 313-case proof (det_port.py run --all-cases) is for milestones.

    python tests/tools/java_spot.py --root DIR --label base
    GITGALAXY_DET_PROTO=variants python tests/tools/java_spot.py --root DIR --label variants --against base
    python tests/tools/java_spot.py --root DIR --label x --translate-only CASE [CASE ...]

Per run, DIR/<label>/: det_port's work (run/), each case's service Java (java/<case>/), metrics.json, and report.html
-- per case: proved / holes / typed and byte-backed fields / runtime calls (java_likeness_score.code_markers) / view
switches, the change against --against's snapshot, and the Java side by side where it changed. The cases: the
arguments, else tests/tools/java_spot_cases.txt. The profile: --style structured --typed --groups --idiomatic (P2);
the prototype switches ride in the environment (GITGALAXY_DET_PROTO, det/program.proto)."""

from __future__ import annotations

import argparse
import difflib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent.parent
sys.path.insert(0, str(TOOLS))
from java_likeness_score import code_markers  # noqa: E402

CASES_FILE = TOOLS / "java_spot_cases.txt"
PROFILE = ["--style", "structured", "--typed", "--groups", "--idiomatic"]
VIEW_CALL = re.compile(r"^\s*(?:as|release)[A-Z]\w*\(\);", re.M)
SHOWN = ("proved", "holes", "typed_fields", "byte_fields", "runtime_calls_per_100_loc", "view_switches", "loc")


def default_cases() -> list[str]:
    return [ln.split("#")[0].strip() for ln in CASES_FILE.read_text(encoding="utf-8").splitlines()
            if ln.split("#")[0].strip()]  # fmt: skip


def metrics(case_row: dict, java_dir: Path) -> dict:
    texts = [f.read_text(encoding="utf-8", errors="replace") for f in sorted(java_dir.rglob("*.java"))]
    m = code_markers(java_dir) if texts else {}
    return {
        "proved": case_row.get("proved"),
        "error": case_row.get("error"),
        "holes": len(case_row.get("holes") or []),
        "translated": f"{case_row.get('translated_statements')}/{case_row.get('statements')}",
        "typed_fields": sum(len(re.findall(r"^    private (?:String|long|BigDecimal) \w+;", t, re.M)) for t in texts),
        "byte_fields": sum(len(re.findall(r"^    private (?:final )?Field \w+", t, re.M)) for t in texts),
        "view_switches": sum(len(VIEW_CALL.findall(t)) for t in texts),
        "runtime_calls_per_100_loc": m.get("runtime_calls_per_100_loc"),
        "loc": m.get("loc"),
    }


def run(args: argparse.Namespace, cases: list[str]) -> Path:
    out = args.root / args.label
    if out.exists():
        shutil.rmtree(out)
    work = out / "run"
    cmd = [sys.executable, str(TOOLS / "det_port.py"), "run", *cases, "--work", str(work), "--jobs", str(args.jobs),
           *PROFILE, *(["--translate-only"] if args.translate_only else [])]  # fmt: skip
    t0 = time.time()
    out.mkdir(parents=True)
    with open(out / "det_port.log", "w", encoding="utf-8") as log:
        rc = subprocess.run(cmd, cwd=REPO, stdout=log, stderr=subprocess.STDOUT, check=False).returncode  # noqa: S603
    rows = {r["case"]: r for r in json.loads((work / "summary.json").read_text(encoding="utf-8"))} if (
        work / "summary.json").is_file() else {}  # fmt: skip
    per: dict[str, dict] = {}
    for c in cases:
        src = work / c / "port" / "service"
        dest = out / "java" / c
        if src.is_dir():
            shutil.copytree(src, dest)
        else:
            dest.mkdir(parents=True)
        per[c] = metrics(rows.get(c, {"error": "no summary row"}), dest)
    meta = {"label": args.label, "proto": os.environ.get("GITGALAXY_DET_PROTO", ""), "seconds": round(time.time() - t0),
            "det_port_exit": rc, "translate_only": args.translate_only, "commit": _head()}  # fmt: skip
    (out / "metrics.json").write_text(json.dumps({"meta": meta, "cases": per}, indent=2) + "\n", encoding="utf-8")
    return out


def _head() -> str:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True, check=False)  # noqa: S607
    return r.stdout.strip()


def _fmt(v) -> str:
    return "" if v is None else ("yes" if v is True else "NO" if v is False else str(v))


def report(out: Path, base: Path | None) -> str:
    cur = json.loads((out / "metrics.json").read_text(encoding="utf-8"))
    old = json.loads((base / "metrics.json").read_text(encoding="utf-8")) if base else {"cases": {}, "meta": {}}
    lines = [f"spot check {cur['meta']['label']} (proto={cur['meta']['proto'] or '-'}, {cur['meta']['seconds']} s)"
             + (f" against {old['meta'].get('label')}" if base else "")]  # fmt: skip
    head = "<tr><th>case</th>" + "".join(f"<th>{k}</th>" for k in SHOWN) + "</tr>"
    rows, diffs = [], []
    hd = difflib.HtmlDiff(wrapcolumn=100)
    for c, m in cur["cases"].items():
        o = old["cases"].get(c, {})
        cells, txt = [], []
        for k in SHOWN:
            v, w = m.get(k), o.get(k)
            moved = base is not None and v != w
            cells.append(f"<td class={'moved' if moved else ''}>{html.escape(_fmt(v))}"
                         + (f" <small>({html.escape(_fmt(w))})</small>" if moved else "") + "</td>")  # fmt: skip
            if moved:
                txt.append(f"{k} {_fmt(w)}->{_fmt(v)}")
        if m.get("error"):
            txt.append(f"error: {m['error']}")
        lines.append(f"  {c:<30} proved={_fmt(m.get('proved')):<4} holes={m['holes']:<3} typed={m['typed_fields']:<4} "
                     f"bytes={m['byte_fields']:<4} views={m['view_switches']:<3} " + "; ".join(txt))  # fmt: skip
        rows.append(f"<tr><td><a href='#{c}'>{c}</a></td>{''.join(cells)}</tr>")
        if base is None:
            continue
        for f in sorted({p.relative_to(out / "java" / c) for p in (out / "java" / c).rglob("*.java")}
                        | {p.relative_to(base / "java" / c) for p in (base / "java" / c).rglob("*.java")}):  # fmt: skip
            a, b = base / "java" / c / f, out / "java" / c / f
            at = a.read_text(encoding="utf-8").splitlines() if a.is_file() else []
            bt = b.read_text(encoding="utf-8").splitlines() if b.is_file() else []
            if at != bt:
                diffs.append(f"<h3 id='{c}'>{c} / {f}</h3>"
                             + hd.make_table(at, bt, str(base.name), str(out.name), context=True, numlines=3))  # fmt: skip
    style = ("body{font:13px system-ui;margin:16px} table{border-collapse:collapse} td,th{border:1px solid #ccc;"
             "padding:2px 6px} .moved{background:#ffe9a8} table.diff{font:12px monospace} .diff_add{background:#cfc}"
             ".diff_chg{background:#ffa} .diff_sub{background:#fcc}")  # fmt: skip
    page = (
        f"<!doctype html><meta charset=utf-8><title>Spot check {html.escape(out.name)}</title><style>{style}</style>"
        f"<h1>{html.escape(lines[0])}</h1><table>{head}{''.join(rows)}</table>{''.join(diffs) or '<p>No Java changed.</p>'}"
    )
    (out / "report.html").write_text(page, encoding="utf-8")
    return "\n".join([*lines, f"report: {out / 'report.html'}"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", nargs="*", help=f"default: {CASES_FILE.name}")
    ap.add_argument("--root", type=Path, required=True, help="the snapshots' directory")
    ap.add_argument("--label", required=True, help="this run's snapshot name (replaced if it exists)")
    ap.add_argument("--against", help="an earlier snapshot's label to compare with")
    ap.add_argument("--translate-only", action="store_true", help="no proof (seconds, not minutes)")
    ap.add_argument("--report-only", action="store_true", help="re-make the report of an existing snapshot")
    ap.add_argument("--jobs", type=int, default=3)
    args = ap.parse_args(argv)
    cases = args.cases or default_cases()
    out = args.root / args.label if args.report_only else run(args, cases)
    base = args.root / args.against if args.against else None
    if base is not None and not (base / "metrics.json").is_file():
        ap.error(f"no snapshot {base}")
    print(report(out, base))
    m = json.loads((out / "metrics.json").read_text(encoding="utf-8"))["cases"]
    return 1 if any(v.get("proved") is False or v.get("error") for v in m.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
