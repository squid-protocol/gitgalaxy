#!/usr/bin/env python3
"""SOP-004 planted-construct runner (docs/agents/planted-test-protocol.md).

Runs a case set through the real pipeline, `Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams()` then
`StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice()`, and reads `equations[family]` (never `rule.search()` alone),
except `args`, which is the sum of the function-level arities `functions[].args` (see `FAMILY_COUNTERS`).

A case module (tests/planted/test_planted_<lang>.py) exposes `LANGUAGE`, `CASES`, `ADDED` and `XFAIL`:
  CASES = {family: [(id, class, k, code), ...]}   the blind set; the headline score is computed on it only
  ADDED = {family: [...]}                         cases added after seeing results; counted in `added_after_run` only
For each case `hits = min(found, k)` and `extra = max(found - k, 0)`.
  recall = sum(hits) / sum(k);  precision = sum(hits) / (sum(hits) + sum(extra));  score = min(recall, precision)
  (score 0 when nothing fired); side R or P is the weaker one, reusing `cell_score` / `cell_side` of the chart tool.
Wilson 95% intervals are given per side. `case_set_sha256` hashes the blind case list of the family (id, class, k, code).

Dry run by default; `--write` merges rows into tests/family_validity_baseline.json under a new top-level key `planted`
({language: {family: row}}) and leaves every other section byte-identical.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.core.prism import Prism  # noqa: E402
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402
from tests.tools import family_validity_chart as fvc  # noqa: E402

PROTOCOL = "SOP-004-v1"
BASELINE = REPO_ROOT / "tests" / "family_validity_baseline.json"
DEFAULT_CASE_FILES = ("tests/planted/test_planted_python.py", "tests/planted/test_planted_python_holes.py")
MIXED = "M_mixed"

_PRISM: Prism | None = None
_EXTRACTORS: dict[str, StructuralExtractor] = {}


def _args_from_functions(res: dict[str, Any]) -> int:
    """Sum of the declared-parameter counts of the snippet's functions (`functions[].args`, the arity the parser oracle uses) plus the unnamed literals' (`anonymous_literals`)."""
    # a `calls_only` bucket (module-level code) declares nothing: its count is the first literal's, listed below
    named = sum(int(f.get("args") or 0) for f in res.get("functions") or [] if not f.get("calls_only"))
    # #9890: an anonymous function literal / lambda is no unit; its declared parameters ride `anonymous_literals`
    return named + sum(int(a.get("args") or 0) for a in res.get("anonymous_literals") or [])


def _calls_out_from_functions(res: dict[str, Any]) -> int:
    """Distinct callees named by the snippet's functions (`functions[].calls_out_to`, the call graph's surface): calls_out
    is never an `equations` entry, so without this every keyword-depth case of the family scored 0 (#12187)."""
    return sum(len(f.get("calls_out_to") or []) for f in res.get("functions") or [])


# Families whose count is not `equations[family]`. `args` is the engine's per-parameter-LIST hit count in
# `equations`, but the contract (and the parser oracle) count declared PARAMETERS: the function-level arity.
# Owner ruling 2026-12-01: score it from that surface, as a runner change; the engine's `args` rule is not touched.
FAMILY_COUNTERS: dict[str, Callable[[dict[str, Any]], int]] = {
    "args": _args_from_functions,
    "calls_out": _calls_out_from_functions,
}


def run_snippet(lang: str, family: str, code: str) -> int:
    """The family's count for one snippet through the real Prism + StructuralExtractor pipeline (`equations[family]`
    unless `FAMILY_COUNTERS` names a different surface for the family)."""
    global _PRISM
    if _PRISM is None:
        _PRISM = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS)
    if lang not in _EXTRACTORS:
        _EXTRACTORS[lang] = StructuralExtractor(lang, LANGUAGE_DEFINITIONS)
    streams = _PRISM.split_streams(code, lang)
    res = _EXTRACTORS[lang].splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=code
    )
    counter = FAMILY_COUNTERS.get(family)
    if counter is not None:
        return counter(res)
    return int((res.get("equations") or {}).get(family, 0))


def wilson(successes: int, n: int, z: float = 1.96) -> list[float]:
    """Wilson score interval for a proportion; [0, 1] when there is nothing to measure."""
    if n <= 0:
        return [0.0, 1.0]
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(max(0.0, centre - half), 3), round(min(1.0, centre + half), 3)]


def case_set_sha256(cases: list[tuple[str, str, int, str]]) -> str:
    return hashlib.sha256(json.dumps([list(c) for c in cases], sort_keys=True).encode("utf-8")).hexdigest()


def score_cases(
    lang: str,
    family: str,
    cases: list[tuple[str, str, int, str]],
    added: list[tuple[str, str, int, str]] | None = None,
    runner=run_snippet,
) -> dict[str, Any]:
    """Score one case set and build the baseline row. `runner(lang, family, code) -> found` is injectable for tests."""
    rows = []
    for cid, cls, k, code in cases:
        found = runner(lang, family, code)
        rows.append(
            {"id": cid, "class": cls, "k": k, "found": found, "hits": min(found, k), "extra": max(found - k, 0)}
        )
    sum_k = sum(r["k"] for r in rows)
    hits = sum(r["hits"] for r in rows)
    extra = sum(r["extra"] for r in rows)
    recall = round(hits / sum_k, 3) if sum_k else None
    precision = round(hits / (hits + extra), 3) if hits + extra else None
    cell = {"status": "ok", "recall": recall, "precision": precision}
    score = fvc.cell_score(cell)
    classes: dict[str, str] = {}
    for r in rows:
        ok = r["found"] == r["k"]
        classes[r["class"]] = "pass" if ok and classes.get(r["class"], "pass") == "pass" else "fail"
    return {
        "protocol": PROTOCOL,
        "recall": recall,
        "precision": precision,
        "score": round(score, 3) if score is not None else 0.0,
        "side": fvc.cell_side(cell),
        "n_plants": sum(1 for r in rows if r["k"] >= 1 and r["class"] != MIXED),
        "n_fakeouts": sum(1 for r in rows if r["k"] == 0),
        "n_mixed": sum(1 for r in rows if r["class"] == MIXED),
        "hits": hits,
        "extra": extra,
        "added_after_run": len(added or []),
        "recall_ci": wilson(hits, sum_k),
        "precision_ci": wilson(hits, hits + extra),
        "case_set_sha256": case_set_sha256(cases),
        "classes": dict(sorted(classes.items())),
    }


def load_case_module(path: str | Path):
    path = Path(path)
    if not path.is_absolute():
        path = REPO_ROOT / path
    spec = importlib.util.spec_from_file_location(f"planted_cases_{path.stem}", path)
    assert spec and spec.loader  # noqa: S101
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def run_module(mod, runner=run_snippet) -> tuple[str, dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """(language, {family: row}, {family: [per-case detail incl. added]}) for one case module."""
    out: dict[str, dict[str, Any]] = {}
    detail: dict[str, list[dict[str, Any]]] = {}
    for fam, cases in mod.CASES.items():
        added = getattr(mod, "ADDED", {}).get(fam, [])
        out[fam] = score_cases(mod.LANGUAGE, fam, cases, added, runner)
        det = []
        for cid, cls, k, code in list(cases) + list(added):
            found = runner(mod.LANGUAGE, fam, code)
            det.append({"id": cid, "class": cls, "k": k, "found": found, "added": (cid, cls, k, code) in added})
        detail[fam] = det
    return mod.LANGUAGE, out, detail


def merge_planted(baseline_path: Path, new_rows: dict[str, dict[str, dict[str, Any]]]) -> str:
    """Return the baseline text with `planted` merged in; every other section is untouched (same serialisation)."""
    data = json.loads(baseline_path.read_text(encoding="utf-8"))
    planted = data.setdefault("planted", {})
    for lang, fams in new_rows.items():
        bucket = planted.setdefault(lang, {})
        bucket.update(fams)
        planted[lang] = dict(sorted(bucket.items()))
    data["planted"] = dict(sorted(planted.items()))
    return json.dumps(data, indent=1, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cases", nargs="*", default=list(DEFAULT_CASE_FILES), help="case-set module paths")
    ap.add_argument("--write", action="store_true", help="merge rows into the baseline's `planted` section")
    ap.add_argument("--baseline", default=str(BASELINE))
    ap.add_argument("--verbose", action="store_true", help="list every case whose count differs from k")
    args = ap.parse_args(argv)

    merged: dict[str, dict[str, dict[str, Any]]] = {}
    for path in args.cases:
        mod = load_case_module(path)
        lang, rows, detail = run_module(mod)
        merged.setdefault(lang, {}).update(rows)
        for fam, row in rows.items():
            print(
                f"{lang:8s} {fam:28s} score={row['score']:.3f} side={row['side']} R={row['recall']} P={row['precision']} "
                f"plants={row['n_plants']} fakeouts={row['n_fakeouts']} mixed={row['n_mixed']} hits={row['hits']} "
                f"extra={row['extra']} added={row['added_after_run']}"
            )
            if args.verbose:
                for d in detail[fam]:
                    if d["found"] != d["k"]:
                        print(
                            f"    {d['id']:4s} {d['class']:28s} k={d['k']} found={d['found']}{' (added)' if d['added'] else ''}"
                        )
    if args.write:
        bp = Path(args.baseline)
        bp.write_text(merge_planted(bp, merged), encoding="utf-8")
        print(f"wrote planted rows to {bp}")
    else:
        print("dry run (no --write): baseline untouched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
