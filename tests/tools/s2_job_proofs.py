#!/usr/bin/env python3
"""S2 (chain proven, hand-wired) of the system ladder, per JCL job (#8888).

Runs the committed multi-step job cases (`tests/equivalence/jobs/*.json`, `"kind": "job"`) through
`tests/tools/equivalence.py run <case>` and records which real JCL jobs (intersected with each estate's
census from `s1_wired.py`) have a passing chain proof in `tests/fixtures/s2_job_proofs.json`.

A written job case alone counts nothing on the S ladder; only a recorded proof moves a job to S2. S2 is per JCL
job (definition_of_done.md, #10496): a job case credits job J when every step of J, and every step before J's last
step, ran equal on both sides (a step IBM itself bypasses after an `ibm_stops` step of J counts as IBM's outcome). A
later job's refusal does not take J's credit away (the nightly: TRANIDX stops at IDC1646I, POSTTRAN still counts),
while a job with a step that ran and was not equal in ANY case is not credited at all.
Synthetic variant names (e.g. `CREASTMT-FORGED`, `POSTTRAN-INTCALC`) that are not in the estate's JCL
census are recorded in `cases` for traceability but never inflate `proven_jobs`.
A step that ran on an ASSUMED behaviour (`assumed` in its report entry, #10496) proves nothing: its job is listed in
`assumed_jobs` and credited by no case, no later job of that case is credited by it, and the case's verdict is ASSUMED.

An operating job with a step that runs a program the L ladder excludes (`ladder_exclusions.EXCLUSIONS`: a source IBM
rejects, ...) can never be proven. It is listed in the estate's `unprovable_jobs` with the blocking issue (#10497).
So is one with a step that runs an IBM program whose output layout IBM does not publish (`UNPUBLISHED_OUTPUT`): a model
of it would be a guess, and a step run on an assumption credits nothing (#10496). And so is one with a step no oracle can
run (`NO_ORACLE_STEP`: Db2's own SQL programs).

An operating job whose case runs only on an assumption is listed in the estate's `assumed_jobs` with its cases and the
register entry it rests on (`ASSUMED_BLOCKERS`, #10497): not proven, and not a job nobody has worked. The ones the owner
named (`ASSUMED_CREDIT`) are reported as "S2 (assumed)", a separate count that is never added to the proven one. They can go on
to S3 (assumed) and S4 (assumed) by the same tests a proven job passes (`s3_job_proofs.py`, `s4_cycle_proofs.py`).

    python tests/tools/s2_job_proofs.py [--corpora DIR] [--case NAME ... | --job JCLJOB ...] [--jobs N] [--reuse] [--write]

Cases run `--jobs` at a time; `--reuse` takes kept results whose inputs are unchanged (`s_ladder_runs.py`). With `--case` or
`--job`, `--write` replaces only those cases' rows in the committed record.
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

import equivalence_gdg  # noqa: E402  (each step's JCL job, as the job runner names it)
import job_class  # noqa: E402
import ladder_exclusions  # noqa: E402
import s_ladder_runs  # noqa: E402

JOB_CASES = REPO / "tests" / "equivalence" / "jobs"
CASES_DIR = REPO / "tests" / "equivalence"
RECORD = REPO / "tests" / "fixtures" / "s2_job_proofs.json"
FORMAT = "s2-job-proofs/1"

# (estate, program) -> why no job running it can be proven. Not a ladder exclusion: no L-ladder program is involved.
# DFSURGU0 (HD unload): IMS Database Utilities says each segment's prefix is mapped by the macro DFSURGUF and gives no
# field layout; register I6 only reads the layout observed in the corpus's own unload.
UNPUBLISHED_OUTPUT: dict[tuple[str, str], dict[str, str]] = {
    ("aws-mainframe-modernization-carddemo", "DFSURGU0"): {"kind": "unpublished_output", "issue": "#10497"},
}
# (estate, program) -> a step no oracle can run, so no job case has a second side for it.
NO_ORACLE_STEP: dict[tuple[str, str], dict[str, str]] = {}
KIND_LABEL = {
    **ladder_exclusions.KIND_LABEL,
    "unpublished_output": "IBM publishes no layout for its output",
    "no_oracle": "no oracle runs it",
}

# (estate, job) -> the register entry the job's case assumes, and where lifting it is tracked (#10497). Not a proof and
# not an exclusion: the case runs, and an IBM statement or a z/OS output would settle it.
ASSUMED_BLOCKERS: dict[tuple[str, str], dict[str, str]] = {
    ("aws-mainframe-modernization-carddemo", "FTPJCLS"): {"register": "X89", "issue": "#10493"},
    ("aws-mainframe-modernization-carddemo", "PRTCATBL"): {"register": "F4", "issue": "#4890"},
    ("aws-mainframe-modernization-carddemo", "TRANEXTR"): {"register": "F7", "issue": "#10497"},
    ("aws-mainframe-modernization-carddemo", "TRANIDX"): {"register": "F4", "issue": "#10496"},
    ("aws-mainframe-modernization-carddemo", "TXT2PDF1"): {"register": "X88", "issue": "#11320"},
    ("estate-crucible", "BDLDADD"): {"register": "X99", "issue": "#12139"},
    ("estate-crucible", "BDLDCHK"): {"register": "X92", "issue": "#12139"},
    ("estate-crucible", "BDLDPRCJ"): {"register": "X99", "issue": "#12139"},
    ("estate-crucible", "BDLDRST"): {"register": "X99", "issue": "#12139"},
    ("estate-crucible", "BDLDUT2"): {"register": "X93", "issue": "#12139"},
    ("cics-banking-sample-application-cbsa", "BTCHSQL"): {"register": "Q11", "issue": "#11322"},
    ("cics-genapp", "GENADB2"): {"register": "Q12", "issue": "#11322"},
    ("example-health-apis", "HCZMDB2"): {"register": "Q12", "issue": "#11322"},  # two members of that JOB name
    ("estate-crucible", "BDLDUT3"): {"register": "X97", "issue": "#12139"},
}


# (estate, job) the owner allowed S2 credit on its assumption (2026-12-23; the Batch Badlands six 2027-01-01, #12139). The credit is a count of its own, "assumed",
# beside the proven jobs: never in `proven_jobs`, the ground for S3 or S4 only as "assumed" there too. Any other assumed job has no credit.
ASSUMED_CREDIT: frozenset[tuple[str, str]] = frozenset(
    {
        ("aws-mainframe-modernization-carddemo", "FTPJCLS"),
        ("aws-mainframe-modernization-carddemo", "PRTCATBL"),
        ("aws-mainframe-modernization-carddemo", "TRANEXTR"),
        ("aws-mainframe-modernization-carddemo", "TXT2PDF1"),
        ("cics-banking-sample-application-cbsa", "BTCHSQL"),
        ("cics-genapp", "GENADB2"),
        ("estate-crucible", "BDLDADD"),
        ("estate-crucible", "BDLDCHK"),
        ("estate-crucible", "BDLDPRCJ"),
        ("estate-crucible", "BDLDRST"),
        ("estate-crucible", "BDLDUT2"),
        ("estate-crucible", "BDLDUT3"),
        ("example-health-apis", "HCZMDB2"),
    }
)


def credited_on_assumption(estate: str, assumed: dict[str, Any] | None) -> set[str]:
    """The recorded `assumed_jobs` of an estate that count as S2 (assumed)."""
    return {job for job in assumed or {} if (estate, job) in ASSUMED_CREDIT}


def _blockers() -> dict[tuple[str, str], dict[str, str]]:
    """Every (estate, program) that keeps a job running it out of S2."""
    return {**ladder_exclusions.EXCLUSIONS, **UNPUBLISHED_OUTPUT, **NO_ORACLE_STEP}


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
                **({"assumed_steps": dict(data["assumed_steps"])} if data.get("assumed_steps") else {}),
                "case": path.stem,
                "corpus": corpus,
                "job": str(data.get("job") or path.stem),
                "declared_jobs": sorted(declared),
                "steps": len(steps),
                "step_cases": [str(s["case"]) for s in steps],
                "step_jobs": equivalence_gdg.job_names({**data, "job": data.get("job") or path.stem}),
            }
        )
    return out


def jobs_from_report(info: dict[str, Any], report: dict[str, Any]) -> tuple[list[str], list[str]]:
    """(proven, failed) JCL jobs of one job case's `report.json` (#10496).

    A job is proven when each of its steps ran equal (`ok`, not `model_only` / `cobol_only`) or was bypassed by IBM's
    own stop of that job (`ibm_stop.not_reached`), and every step before its last step ran equal (the hand-offs it
    reads). A job is failed when one of its own steps ran and was not equal. A step that never ran is neither, and one
    that ran equal on an assumption is not equal for credit (`assumed_jobs`)."""
    jobs, status = _step_status(info, report)
    proven: list[str] = []
    failed: list[str] = []
    for job in dict.fromkeys(jobs):
        idx = [i for i, j in enumerate(jobs) if j == job]
        if any(status[i] == "bad" for i in idx):
            failed.append(job)
            continue
        if all(status[i] in ("ok", "ibm") for i in range(idx[-1] + 1)):
            proven.append(job)
    return sorted(proven), sorted(failed)


def assumed_jobs(info: dict[str, Any], report: dict[str, Any]) -> list[str]:
    """The JCL jobs with a step that ran on an ASSUMED behaviour (#10496)."""
    jobs, status = _step_status(info, report)
    return sorted({job for job, s in zip(jobs, status) if s == "assumed"})


def _assume_left_out_steps(info: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    """A job whose case leaves a JCL step out (`assumed_steps`, step -> register, #12139) is assumed, never proven: the
    step never ran. A failed job stays failed."""
    job = str(info.get("job"))
    if not info.get("assumed_steps") or job in row["failed_jobs"]:
        return row
    row["proven_jobs"] = [j for j in row["proven_jobs"] if j != job]
    row["assumed_jobs"] = sorted({*row.get("assumed_jobs", []), job})
    if row["passed"]:
        row.update(verdict="ASSUMED", passed=False)
    return row


def _step_status(info: dict[str, Any], report: dict[str, Any]) -> tuple[list[str], list[str]]:
    """(each declared step's JCL job, its status): "ok", "bad", "assumed", "ibm" (bypassed) or "none" (never ran)."""
    cases: list[str] = list(info.get("step_cases") or [])
    jobs: list[str] = list(info.get("step_jobs") or [])
    if not cases or len(cases) != len(jobs):
        return [], []
    stop = report.get("ibm_stop") or {}
    bypassed = {(str(stop.get("job")), str(n)) for n in stop.get("not_reached") or []}
    ran = list(report.get("steps") or [])
    status: list[str] = []
    k = 0
    for case, job in zip(cases, jobs):
        if (job, case) in bypassed:
            status.append("ibm")
        elif k < len(ran) and ran[k].get("case") == case:
            st = ran[k]
            k += 1
            good = bool(st.get("ok")) and not st.get("model_only") and not st.get("cobol_only")
            if good and st.get("restart_skipped"):
                status.append("none")  # before RESTART=: not run, so neither proven nor failed
            else:
                status.append("bad" if not good else "assumed" if st.get("assumed") else "ok")
        else:
            status.append("none")
    return jobs, status


def proven_jobs_by_estate(
    case_results: list[dict[str, Any]],
    census_by_estate: dict[str, set[str]] | None = None,
) -> dict[str, list[str]]:
    """Real census JCL jobs proven per estate: every job a case proves (its `proven_jobs`; a row without them counts
    its `declared_jobs` only when the whole case passed), less any job that failed, or rested on an assumption, in any
    case of the estate."""
    by_estate: dict[str, set[str]] = {}
    failed: dict[str, set[str]] = {}
    for row in case_results:
        estate = str(row["corpus"])
        failed.setdefault(estate, set()).update(row.get("failed_jobs") or [], row.get("assumed_jobs") or [])
        if "proven_jobs" in row:
            jobs = set(row.get("proven_jobs") or [])
        else:
            jobs = set(row.get("declared_jobs") or []) if row.get("passed") else set()
        if census_by_estate is not None and estate in census_by_estate:
            jobs &= census_by_estate[estate]
        if jobs:
            by_estate.setdefault(estate, set()).update(jobs)
    out = {estate: sorted(names - failed.get(estate, set())) for estate, names in sorted(by_estate.items())}
    return {estate: names for estate, names in out.items() if names}


def unprovable_jobs(estate: str, jobs: list[job_class.JobClass]) -> dict[str, dict[str, str]]:
    """job name -> the first blocking program (`_blockers`) one of its steps runs, for the estate's OPERATING jobs (#10497).

    S2 needs every step of a job, so one such step keeps the whole job out. Programs are matched by member name: a PGM=
    carries no extension."""
    excluded = {
        name.rsplit(".", 1)[0].lower(): (name, entry) for (est, name), entry in _blockers().items() if est == estate
    }
    out: dict[str, dict[str, str]] = {}
    for job in jobs:
        if job.cls != "operating":
            continue
        hit = next((excluded[r.lower()] for step in job.steps for r in step.runs if r.lower() in excluded), None)
        if hit:
            out[job.job] = {"program": hit[0], "kind": hit[1]["kind"], "issue": hit[1]["issue"]}
    return dict(sorted(out.items()))


def measure_unprovable(corpora: Path, estates: set[str]) -> dict[str, dict[str, dict[str, str]]]:
    """`unprovable_jobs` of every measured estate that has a blocking program. A missing corpus is an error, never an empty
    list: a rewrite of the record must not drop a blocker because the box lacks the estate."""
    out: dict[str, dict[str, dict[str, str]]] = {}
    for estate in sorted(estates & {est for est, _ in _blockers()}):
        root = corpora / estate
        if not root.is_dir():
            raise FileNotFoundError(f"{estate}: corpus not found under {corpora}")
        if jobs := unprovable_jobs(estate, job_class.measure_estate(root, estate).jobs):
            out[estate] = jobs
    return out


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
    rep: dict[str, Any] = {}
    if report_path.is_file():
        rep = json.loads(report_path.read_text(encoding="utf-8"))
        proven = bool(rep.get("proven"))
        verdict = "PROVEN" if proven else "NOT_PROVEN"
        steps_passed = sum(1 for st in (rep.get("steps") or []) if st.get("ok") and not st.get("assumed"))
    passed = proc.returncode == 0 and (proven if report_path.is_file() else True)
    row = result_row(case_info, rep if report_path.is_file() else None, passed, verdict, steps_passed)
    if said := failure_output(row, proc.stdout, proc.stderr):
        print(said, flush=True)
    return row


def failure_output(row: dict[str, Any], stdout: str, stderr: str) -> str:
    """The end of a failed case's own output, or "" (#12139). The work directory is temporary, so a drop that does not
    happen again is only explained by what the run said. An ASSUMED case is the recorded outcome, not a failure."""
    if row["passed"] or row["verdict"] == "ASSUMED":
        return ""
    name = row["case"]
    return f"--- {name}: output ---\n{stdout[-4000:]}{stderr[-4000:]}\n--- end of {name} ---"


def assumed_jobs_by_estate(
    case_results: list[dict[str, Any]],
    census_by_estate: dict[str, set[str]] | None = None,
    unprovable: dict[str, dict[str, dict[str, str]]] | None = None,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Per estate, each JCL job a case ran on an assumption: its cases and `ASSUMED_BLOCKERS` entry (#10497). A job
    outside the census is dropped and an unprovable one is listed there only. A job with no entry is an error: it is
    never listed without a reason."""
    cases: dict[tuple[str, str], set[str]] = {}
    for row in case_results:
        estate = str(row["corpus"])
        census = (census_by_estate or {}).get(estate)
        for job in row.get("assumed_jobs") or []:
            if (census is None or job in census) and job not in (unprovable or {}).get(estate, {}):
                cases.setdefault((estate, job), set()).add(str(row["case"]))
    if unstated := sorted(set(cases) - set(ASSUMED_BLOCKERS)):
        raise ValueError(f"assumed jobs with no ASSUMED_BLOCKERS entry: {unstated}")
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for (estate, job), names in sorted(cases.items()):
        out.setdefault(estate, {})[job] = {"cases": sorted(names), **ASSUMED_BLOCKERS[(estate, job)]}
    return out


def result_row(
    case_info: dict[str, Any], rep: dict[str, Any] | None, passed: bool, verdict: str, steps_passed: int
) -> dict[str, Any]:
    """One case's recorded row: the case verdict plus the JCL jobs it proves and fails (`jobs_from_report`)."""
    row: dict[str, Any] = {
        "case": case_info["case"],
        "corpus": case_info["corpus"],
        "declared_jobs": case_info["declared_jobs"],
        "steps": case_info["steps"],
        "steps_passed": steps_passed if rep is not None else (case_info["steps"] if passed else 0),
        "verdict": verdict,
        "passed": passed,
    }
    if any(st.get("assumed") for st in (rep or {}).get("steps") or []):  # #10496: an assumption is never a proof
        passed = False
        row.update(verdict="ASSUMED", passed=False, assumed_jobs=assumed_jobs(case_info, rep or {}))
    if rep is None:  # no report: the whole case's verdict is all there is
        row["proven_jobs"] = list(case_info["declared_jobs"]) if passed else []
        row["failed_jobs"] = [] if passed else list(case_info["declared_jobs"])
        return _assume_left_out_steps(case_info, row)
    proven, failed = jobs_from_report(case_info, rep)
    if passed:  # a proven case proves its own name too (a synthetic variant's, filtered later by the census)
        proven = sorted(set(proven) | set(case_info["declared_jobs"]))
    row["proven_jobs"] = proven
    row["failed_jobs"] = failed
    row["not_reached"] = list((rep.get("ibm_stop") or {}).get("not_reached") or [])
    row["stopped"] = [f"{st.get('case')}: {st['stopped']}" for st in rep.get("steps") or [] if st.get("stopped")]
    if made := [m for st in rep.get("steps") or [] for m in st.get("made_up_input") or []]:
        row["made_up_inputs"] = made  # proven on invented input only: the record says so (#10497)
    return _assume_left_out_steps(case_info, row)


def load(path: Path = RECORD) -> dict[str, list[str]]:
    """Recorded S2 proven JCL job names per estate, or {} if the fixture is absent."""
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    estates = data.get("estates") or {}
    return {estate: sorted(set(row.get("proven_jobs") or [])) for estate, row in estates.items()}


def load_unprovable(path: Path = RECORD) -> dict[str, dict[str, dict[str, str]]]:
    """Recorded `unprovable_jobs` per estate, or {} if the fixture is absent or lists none."""
    estates = load_full(path).get("estates") or {}
    return {estate: row["unprovable_jobs"] for estate, row in estates.items() if row.get("unprovable_jobs")}


def load_assumed(path: Path = RECORD) -> dict[str, dict[str, dict[str, Any]]]:
    """Recorded `assumed_jobs` per estate, or {} if the fixture is absent or lists none."""
    estates = load_full(path).get("estates") or {}
    return {estate: row["assumed_jobs"] for estate, row in estates.items() if row.get("assumed_jobs")}


def load_full(path: Path = RECORD) -> dict[str, Any]:
    """Full recorded S2 proof fixture (commit, cases, estates), or {} if absent."""
    if not path.is_file():
        return {}
    return dict(json.loads(path.read_text(encoding="utf-8")))


def build_payload(
    case_results: list[dict[str, Any]],
    census_by_estate: dict[str, set[str]] | None = None,
    commit: str | None = None,
    unprovable: dict[str, dict[str, dict[str, str]]] | None = None,
) -> dict[str, Any]:
    proven = proven_jobs_by_estate(case_results, census_by_estate)
    estates = {
        estate: {
            "proven_jobs": jobs,
            "passing_cases": sorted(r["case"] for r in case_results if r["corpus"] == estate and r.get("passed")),
        }
        for estate, jobs in proven.items()
    }
    for estate, blocked in (unprovable or {}).items():
        row = estates.setdefault(estate, {"proven_jobs": [], "passing_cases": []})
        row["unprovable_jobs"] = blocked
    for estate, assumed in assumed_jobs_by_estate(case_results, census_by_estate, unprovable).items():
        estates.setdefault(estate, {"proven_jobs": [], "passing_cases": []})["assumed_jobs"] = assumed
    return {
        "format": FORMAT,
        "commit": commit or _head_commit(),
        "estates": estates,
        "cases": sorted(case_results, key=lambda r: r["case"]),
    }


def select(cases: list[dict[str, Any]], names: list[str] | None, jobs: list[str] | None) -> list[dict[str, Any]]:
    """The cases named, or that declare a named JCL job. A name that matches nothing is an error, not an empty run."""
    if not names and not jobs:
        return cases
    known = {c["case"] for c in cases} | {j for c in cases for j in c["declared_jobs"]}
    if unknown := sorted({*(names or []), *(jobs or [])} - known):
        raise SystemExit(f"no job case is named or declares: {', '.join(unknown)}")
    return [c for c in cases if c["case"] in (names or []) or set(c["declared_jobs"]) & set(jobs or [])]


def merged_rows(new: list[dict[str, Any]], recorded: list[dict[str, Any]], cases: set[str]) -> list[dict[str, Any]]:
    """The recorded rows with the ones just run replaced; a case that no longer exists is dropped."""
    ran = {r["case"] for r in new}
    return [r for r in recorded if r["case"] not in ran and r["case"] in cases] + new


def main(argv: list[str] | None = None) -> int:
    import mainframe_corpus
    import s1_wired

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--corpora", type=Path, default=None, help="mainframe corpora root (or GITGALAXY_MAINFRAME_CORPORA)"
    )
    ap.add_argument("--case", action="append", help="specific job case stem(s) to run (default: all)")
    ap.add_argument("--job", action="append", help="every case that declares this JCL job")
    ap.add_argument("--write", action="store_true", help=f"rewrite {RECORD.relative_to(REPO)}")
    s_ladder_runs.add_arguments(ap)
    args = ap.parse_args(argv)

    known = discover_job_cases()
    all_cases = select(known, args.case, args.job)

    s1_data = s1_wired.load()
    census = {e: set(row.get("census_jobs") or []) for e, row in s1_data.items()} or None
    corpora = args.corpora or Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA") or REPO / ".mainframe_corpora")
    unprovable = measure_unprovable(corpora, set(s1_data))  # first: a missing corpus fails before the long run

    if args.corpora is not None:
        os.environ["GITGALAXY_MAINFRAME_CORPORA"] = str(args.corpora)
    with tempfile.TemporaryDirectory(prefix="s2-proofs-") as tmp:

        def unit(info: dict[str, Any]) -> s_ladder_runs.Unit:
            def run() -> dict[str, Any]:
                res = run_job_case(info, Path(tmp), corpora=args.corpora)
                status = "PASS" if res["passed"] else "FAIL"
                print(f"[{status}] {res['case']} ({res['verdict']}, {res['steps_passed']}/{res['steps']} steps; "
                      f"jobs proven {res['proven_jobs']}, failed {res['failed_jobs']})", flush=True)  # fmt: skip
                return res

            corpus = mainframe_corpus.require_clone(mainframe_corpus.select([info["corpus"]])[0])
            return s_ladder_runs.Unit(info["case"], corpus, run, lambda r: r["verdict"] in ("PROVEN", "ASSUMED"))

        results = s_ladder_runs.run_all("s2", [unit(i) for i in all_cases], args.reuse, args.jobs)

    rows = results
    if args.case or args.job:
        rows = merged_rows(results, load_full().get("cases") or [], {c["case"] for c in known})
    payload = build_payload(rows, census, unprovable=unprovable)
    both = {
        estate: sorted(set(row["proven_jobs"]) & set(row.get("unprovable_jobs") or {}))
        for estate, row in payload["estates"].items()
    }
    if any(both.values()):  # a job cannot be both: either a proof or an exclusion is wrong
        print(f"proven AND unprovable, not written: { {e: j for e, j in both.items() if j} }")
        return 1
    if args.write:
        RECORD.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {RECORD.relative_to(REPO)}")
    return 0 if all(r["passed"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
