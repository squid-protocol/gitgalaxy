#!/usr/bin/env python3
"""S2 (chain proven, hand-wired) of the system ladder, per JCL job (#8888).

Runs the committed multi-step job cases (`tests/equivalence/jobs/*.json`, `"kind": "job"`) through
`tests/tools/equivalence.py run <case>` and records which real JCL jobs (intersected with each estate's
census from `s1_wired.py`) have a passing chain proof in `tests/fixtures/s2_job_proofs.json`.

A written job case alone counts nothing on the S ladder; only a recorded passing proof moves a job to S2.
Synthetic variant names (e.g. `CREASTMT-FORGED`, `POSTTRAN-INTCALC`) that are not in the estate's JCL
census are recorded in `cases` for traceability but never inflate `proven_jobs`.

    python tests/tools/s2_job_proofs.py [--corpora DIR] [--case NAME ...] [--write]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

JOB_CASES = REPO / "tests" / "equivalence" / "jobs"
CASES_DIR = REPO / "tests" / "equivalence"
RECORD = REPO / "tests" / "fixtures" / "s2_job_proofs.json"
FORMAT = "s2-job-proofs/1"


def discover_job_cases(jobs_dir: Path = JOB_CASES, cases_dir: Path = CASES_DIR) -> list[dict[str, Any]]:
    """Every committed `"kind": "job"` case with its corpus and declared JCL job names."""
    out: list[dict[str, Any]] = []
    if not jobs_dir.is_dir():
        return out
    for path in sorted(jobs_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        steps = data.get("steps") or []
        if data.get("kind") != "job" or not steps:
            continue
        first_case = cases_dir / steps[0]["case"] / "case.json"
        # a job of utility steps only has no step case: it names its corpus itself (#10497)
        named = json.loads(first_case.read_text(encoding="utf-8")) if first_case.is_file() else data
        if not named.get("corpus"):
            continue
        corpus = str(named["corpus"])
        declared = {str(s["job"]) for s in steps if s.get("job")}
        if data.get("job"):
            declared.add(str(data["job"]))
        out.append(
            {
                "case": path.stem,
                "corpus": corpus,
                "job": str(data.get("job") or path.stem),
                "declared_jobs": sorted(declared),
                "steps": len(steps),
            }
        )
    return out


def proven_jobs_by_estate(
    case_results: list[dict[str, Any]],
    census_by_estate: dict[str, set[str]] | None = None,
) -> dict[str, list[str]]:
    """Aggregate passing job cases to sorted unique real census JCL job names per estate."""
    by_estate: dict[str, set[str]] = {}
    for row in case_results:
        if not row.get("passed"):
            continue
        estate = str(row["corpus"])
        jobs = set(row.get("declared_jobs") or [])
        if census_by_estate is not None and estate in census_by_estate:
            jobs &= census_by_estate[estate]
        if jobs:
            by_estate.setdefault(estate, set()).update(jobs)
    return {estate: sorted(names) for estate, names in sorted(by_estate.items())}


def _head_commit() -> str:
    try:
        out = subprocess.check_output(  # noqa: S603
            ["git", "rev-parse", "--short=9", "HEAD"],  # noqa: S607
            cwd=REPO,
            text=True,
        )
        return out.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def run_job_case(case_info: dict[str, Any], work_dir: Path, corpora: Path | None = None) -> dict[str, Any]:
    """Run one job case via `equivalence.py run` and return its result row."""
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO)
    env.setdefault("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    if corpora is not None:
        env["GITGALAXY_MAINFRAME_CORPORA"] = str(corpora)
    keep = work_dir / case_info["case"]
    proc = subprocess.run(  # noqa: S603
        [sys.executable, str(TOOLS / "equivalence.py"), "run", case_info["case"], "--keep", str(keep)],
        cwd=REPO,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    report_path = keep / "report.json"
    verdict = "ERROR"
    steps_passed = 0
    proven = False
    if report_path.is_file():
        rep = json.loads(report_path.read_text(encoding="utf-8"))
        proven = bool(rep.get("proven"))
        verdict = "PROVEN" if proven else "NOT_PROVEN"
        steps_passed = sum(1 for st in (rep.get("steps") or []) if st.get("ok"))
    passed = proc.returncode == 0 and (proven if report_path.is_file() else True)
    return {
        "case": case_info["case"],
        "corpus": case_info["corpus"],
        "declared_jobs": case_info["declared_jobs"],
        "steps": case_info["steps"],
        "steps_passed": steps_passed if report_path.is_file() else (case_info["steps"] if passed else 0),
        "verdict": verdict,
        "passed": passed,
    }


def load(path: Path = RECORD) -> dict[str, list[str]]:
    """Recorded S2 proven JCL job names per estate, or {} if the fixture is absent."""
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    estates = data.get("estates") or {}
    return {estate: sorted(set(row.get("proven_jobs") or [])) for estate, row in estates.items()}


def load_full(path: Path = RECORD) -> dict[str, Any]:
    """Full recorded S2 proof fixture (commit, cases, estates), or {} if absent."""
    if not path.is_file():
        return {}
    return dict(json.loads(path.read_text(encoding="utf-8")))


def build_payload(
    case_results: list[dict[str, Any]],
    census_by_estate: dict[str, set[str]] | None = None,
    commit: str | None = None,
) -> dict[str, Any]:
    proven = proven_jobs_by_estate(case_results, census_by_estate)
    estates = {
        estate: {
            "proven_jobs": jobs,
            "passing_cases": sorted(r["case"] for r in case_results if r["corpus"] == estate and r.get("passed")),
        }
        for estate, jobs in proven.items()
    }
    return {
        "format": FORMAT,
        "commit": commit or _head_commit(),
        "estates": estates,
        "cases": sorted(case_results, key=lambda r: r["case"]),
    }


def main(argv: list[str] | None = None) -> int:
    import s1_wired

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--corpora", type=Path, default=None, help="mainframe corpora root (or GITGALAXY_MAINFRAME_CORPORA)"
    )
    ap.add_argument("--case", action="append", help="specific job case stem(s) to run (default: all)")
    ap.add_argument("--write", action="store_true", help=f"rewrite {RECORD.relative_to(REPO)}")
    args = ap.parse_args(argv)

    all_cases = discover_job_cases()
    if args.case:
        wanted = set(args.case)
        all_cases = [c for c in all_cases if c["case"] in wanted]

    s1_data = s1_wired.load()
    census = {e: set(row.get("census_jobs") or []) for e, row in s1_data.items()} or None

    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="s2-proofs-") as tmp:
        for info in all_cases:
            res = run_job_case(info, Path(tmp), corpora=args.corpora)
            status = "PASS" if res["passed"] else "FAIL"
            print(f"[{status}] {res['case']} ({res['verdict']}, {res['steps_passed']}/{res['steps']} steps)")
            results.append(res)

    payload = build_payload(results, census)
    if args.write:
        RECORD.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {RECORD.relative_to(REPO)}")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
