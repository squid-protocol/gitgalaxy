#!/usr/bin/env python3
"""Re-prove every port after a change that can move them all (the runtime, the harness, an oracle model).

    python tests/tools/proof_sweep.py --work DIR [--det-only | --model-only] [--jobs 2] [--faults all] [--skip-db2]

--java-like (with --det-only --no-ratchet) proves the Java-like profile (java_spot.PROFILE: structured, typed, groups,
idiomatic) instead of det_port's default dispatch ports; a prototype switch such as GITGALAXY_DET_PROTO=inline exists only
there (#10911). The baseline and the coverage ledger describe the default ports, so the ratchet is not applied.

Two sweeps, as the det-port skill's checklists ask after a runtime or harness change:
  det    every equivalence case translated and proven (det_port.py run --all-cases);
  model  every committed model-written port (a case with port/) proven as committed (equivalence.py run --faults).

DIR/sweep.json holds each case's verdict and coverage line; the summary compares them with tests/equivalence/det_sweep_baseline.json
(KNOWN_UNPROVEN at import), the cases not proven yet, each with its reason and issue: a two-way ratchet, exit 1 when a case not
listed there is not proven, or a listed one now is (--update-baseline drops those entries). Db2 cases each take a database of the pool (equivalence_db2.hold_lock), waiting when every one is taken.
--shard I/N proves the I-th of N balanced slices of the cases (1-based; by recorded duration, tests/equivalence/det_sweep_durations.json,
else by name), --cases NAME,... only those: CI's det-sweep runs the slices on N runners, each writing DIR/sweep.json, and
`--aggregate DIR [DIR ...] [--expect all|NAME,...]` merges them and applies the ratchet (a case missing from the merge fails it,
and so does a proven case whose coverage the committed ledger tests/equivalence/det_sweep_coverage/<case>.json lacks or disagrees with:
tests/tools/det_coverage_ledger.py, #4270). Every det sweep also fails when a case's proof reached an outcome
tests/equivalence/infeasible_outcomes.json states no input can reach (tests/tools/infeasible_outcomes.py, #4602).
--skip-db2 leaves out the cases with a "db2" section (IBM's Db2 container is slow to start): CI's det-sweep workflow (#4463).
--db2-only is the other half (#4733): only those cases, which the Db2 job of Evidence Refresh sweeps; `--aggregate --expect db2` expects them.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO_ROOT = TOOLS.parent.parent
sys.path.insert(0, str(REPO_ROOT))
from gitgalaxy.core.source_text import read_source  # noqa: E402

CASES = REPO_ROOT / "tests" / "equivalence"

BASELINE = CASES / "det_sweep_baseline.json"
DURATIONS = CASES / "det_sweep_durations.json"


def load_baseline(path: Path = BASELINE) -> dict[tuple[str, str], str]:
    """(sweep, case) -> "why (issue)" for every case not proven on purpose (tests/equivalence/det_sweep_baseline.json)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return {(sweep, case): f"{e['why']} ({e['issue'] or 'no issue'})"
            for sweep in ("det", "model") for case, e in data.get(sweep, {}).items()}  # fmt: skip


KNOWN_UNPROVEN = load_baseline()


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env.setdefault("GITGALAXY_LICENSE_KEY", "COMMUNITY_FREE_TIER")
    return env


def _coverage(log: Path) -> str:
    """The proof's coverage line ("... proven on N scenarios ..." or "... not proven ..."), or ""."""
    if not log.is_file():
        return ""
    lines = [ln for ln in read_source(log).text.splitlines() if "COBOL coverage:" in ln]
    return lines[-1].split("COBOL coverage:", 1)[-1].strip() if lines else ""


ERROR_CHARS = 600  # #8093: how much of a translate error a sweep result (and the CI log line) keeps


def is_db2(case: str) -> bool:
    """A case with a "db2" section: its proof needs IBM's Db2 container."""
    return "db2" in json.loads((CASES / case / "case.json").read_text(encoding="utf-8"))


def load_durations(path: Path = DURATIONS) -> dict[str, float]:
    """{case: seconds} recorded by `--update-durations` (what a shard is balanced by); {} when there is no file."""
    if not path.is_file():
        return {}
    return {k: float(v) for k, v in json.loads(path.read_text(encoding="utf-8")).get("det", {}).items()}


def parse_shard(text: str) -> tuple[int, int]:
    """ "I/N" (1-based) -> (I, N)."""
    try:
        i, n = (int(x) for x in text.split("/"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"--shard wants I/N (e.g. 2/4), not {text!r}") from None
    if not 1 <= i <= n:
        raise argparse.ArgumentTypeError(f"--shard {text}: I must be 1..N")
    return i, n


def split_cases(cases: list[str], n: int, durations: dict[str, float] | None = None) -> list[list[str]]:
    """`cases` in `n` deterministic slices, balanced by recorded duration (longest first onto the lightest slice; a
    case with no record counts as the median of the recorded ones); with no records at all, round-robin by name.
    Every case is in exactly one slice, the same ones whoever asks."""
    ordered = sorted(set(cases))
    weight = case_weights(ordered, durations)
    if not weight:
        return [ordered[k::n] for k in range(n)]
    slices: list[list[str]] = [[] for _ in range(n)]
    load = [0.0] * n
    for c in sorted(ordered, key=lambda c: (-weight[c], c)):
        k = min(range(n), key=lambda k: (load[k], k))
        slices[k].append(c)
        load[k] += weight[c]
    return [sorted(x) for x in slices]


def case_weights(cases: list[str], durations: dict[str, float] | None) -> dict[str, float]:
    """What split_cases balances `cases` by: each one's recorded seconds, the median of the recorded ones for a case
    with no record; {} when none is recorded."""
    known = sorted(d for c in cases if (d := (durations or {}).get(c)) is not None)
    if not known:
        return {}
    median = known[len(known) // 2]
    return {c: (durations or {}).get(c, median) for c in cases}


def shard_plan(cases: list[str], shard: tuple[int, int], durations: dict[str, float] | None) -> dict[str, Any]:
    """#5882: what a shard was given, written to its work directory as shard.json before it proves anything (so a shard
    that times out still says what it had): its cases, their planned seconds, and the ones with no recorded duration
    (each planned at the median: the shards' imbalance comes from these)."""
    mine = shard_cases(cases, shard, durations)
    weight = case_weights(sorted(set(cases)), durations)
    return {"shard": f"{shard[0]}/{shard[1]}", "cases": mine,
            "planned_seconds": round(sum(weight.get(c, 0) for c in mine)),
            "unmeasured": [c for c in mine if c not in (durations or {})]}  # fmt: skip


def shard_cases(
    cases: list[str], shard: tuple[int, int] | None, durations: dict[str, float] | None = None
) -> list[str]:
    """The cases of slice `shard` = (I, N) (all of them when there is none)."""
    if shard is None:
        return sorted(set(cases))
    i, n = shard
    return split_cases(cases, n, durations)[i - 1]


def det_cases(skip_db2: bool = False, only_db2: bool = False) -> list[str]:
    """Every case a det sweep proves (only the Db2 cases with `only_db2`, #4733)."""
    return sorted(
        p.parent.name
        for p in CASES.glob("*/case.json")
        if not (skip_db2 and is_db2(p.parent.name)) and (not only_db2 or is_db2(p.parent.name))
    )


# What a re-proof of the same case may legitimately differ in: how long it took.
_TIMING_FIELDS = frozenset({"seconds", "phases"})  # #5882: phases are timing too


def merge_sweeps(dirs: list[Path]) -> dict[str, dict[str, dict]]:
    """The union of the `sweep.json` of each directory (a shard's work directory, or an artifact's).

    A case in two shards is normal when the shards split on different durations files (each restores the newest
    nightly's cache when it starts, and a queue can put a cache save between two shards, #5107): the copies are
    accepted when they agree on everything but the timing, and the first is kept. Copies that disagree are a real
    conflict and raise. A case no shard proved is `missing_cases`' business, not this function's."""
    merged: dict[str, dict[str, dict]] = {}
    where: dict[tuple[str, str], Path] = {}
    for d in dirs:
        f = d / "sweep.json" if d.is_dir() else d
        for sweep, cases in json.loads(f.read_text(encoding="utf-8")).items():
            for case, r in cases.items():
                seen = merged.setdefault(sweep, {})
                if case in seen:
                    old = seen[case]
                    diff = sorted(k for k in set(old) | set(r) if k not in _TIMING_FIELDS and old.get(k) != r.get(k))
                    if diff:
                        raise ValueError(
                            f"{sweep} {case}: in two shards with conflicting results "
                            f"({where[sweep, case]}, {f}): {', '.join(diff)}"
                        )
                    continue
                seen[case] = r
                where[sweep, case] = f
    return merged


def missing_cases(results: dict[str, dict[str, dict]], expect: list[str]) -> list[str]:
    """The cases a sweep should have proven (det) and has no result for: a shard that never reported."""
    return [f"det {c}: no result (its shard did not report)" for c in expect if c not in results.get("det", {})]


def port_proved(row: dict[str, Any]) -> bool:
    """A det port is proven when its proof passes AND no program it LINKs or CALLs has a hole (owner decision
    2026-10-11, #4803): the holes of a called program count for its caller even when no scenario reaches them --
    "proven" must not depend on which scenarios were written."""
    return bool(row.get("proved")) and not row.get("called_holes")


RETRY_MIN_S = 30  # #8096: a translate error this slow is the CI box (a 60 s fuse), not the program text


def translate_failures(work: Path) -> list[str]:
    """#8096: the cases whose det port died while translating, slowly (`error` and `translate_seconds` >= RETRY_MIN_S in
    det_port.py's summary.json). A fast error is a translator bug and is never retried."""
    try:
        rows = json.loads((work / "summary.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r["case"] for r in rows if _slow_death(r, work)]


def _slow_death(row: dict[str, Any], work: Path) -> bool:
    """A slow translate error, or a slow case that never reached a proof (no proof.log, not proved, no compile
    failure, not skipped): the box died under it, not the program text (#8096)."""
    if row.get("skipped") or row.get("proved") or row.get("cobol_compile_failed"):
        return False
    if row.get("error"):
        return (row.get("translate_seconds") or 0) >= RETRY_MIN_S
    seconds = (row.get("translate_seconds") or 0) + (row.get("proof_seconds") or 0)
    return seconds >= RETRY_MIN_S and not (work / str(row["case"]) / "proof.log").is_file()


def retry_slow_translations(results: dict[str, dict], work: Path, jobs: int, faults: str) -> list[str]:
    """#8096: run each slow-failed translation once more, alone. The retry's result replaces the first only when it
    proves (marked `retried`); a second failure keeps the first result, so nothing is loosened."""
    cases = [c for c in translate_failures(work) if c in results and not results[c].get("proved")]
    if not cases:
        return []
    again = det_sweep(work / "retry", jobs, faults, only=cases)
    done = []
    for case in cases:
        if again.get(case, {}).get("proved"):
            results[case] = {**again[case], "retried": True}
            done.append(case)
        elif case in again and again[case].get("error") and results[case].get("error") != again[case]["error"]:
            results[case]["retry_error"] = again[case]["error"]  # both attempts' causes are named in the verdict
    return done


DET_FLAGS: list[str] = []  # `det_port.py run` flags of the profile under proof (--java-like); empty: its defaults


def det_sweep(
    work: Path, jobs: int, faults: str, skip_db2: bool = False, only: list[str] | None = None
) -> dict[str, dict]:
    which = [c for c in det_cases(skip_db2) if only is None or c in only]
    if not which:  # nothing to prove here (a slice past the cases): no run, no image build
        work.mkdir(parents=True, exist_ok=True)
        return {}
    argv = [sys.executable, str(TOOLS / "det_port.py"), "run", *which, "--jobs", str(jobs), "--faults", faults,
            "--work", str(work), *DET_FLAGS]  # fmt: skip
    subprocess.run(argv, cwd=REPO_ROOT, env=_env(), check=False, stdout=subprocess.DEVNULL)  # noqa: S603
    summary = json.loads((work / "summary.json").read_text(encoding="utf-8"))
    out = {}
    for row in summary:
        cov = _coverage(work / row["case"] / "proof.log")
        out[row["case"]] = {"proved": port_proved(row), "coverage": cov,
                            **({"cobol_compile_failed": True, "cobc_stderr": row.get("cobc_stderr", "")}
                               if row.get("cobol_compile_failed") else {}),  # #4493, only when set
                            **({"error": str(row["error"])[:ERROR_CHARS]} if row.get("error") else {}),  # #8093
                            **({"java_error": str(row["java_error"])[:ERROR_CHARS]}
                               if row.get("java_error") else {}),  # #8215: why the Java side never built
                            "called_holes": len(row.get("called_holes") or []),
                            "translated": f"{row.get('translated_statements')}/{row.get('statements')}",
                            "seconds": round(row.get("translate_seconds", 0) + row.get("proof_seconds", 0), 1),
                            "phases": {"translate": {"seconds": row.get("translate_seconds", 0), "count": 1},
                                       **(row.get("phases") or {})},  # #5882: where the seconds went
                            "uncovered": _uncovered(_coverage_file(work / row["case"])),
                            **_uncovered_paragraphs(_coverage_file(work / row["case"])),
                            "linked": _linked(_coverage_file(work / row["case"]))}  # fmt: skip
    return out


def _coverage_file(case_dir: Path) -> Path:
    """The proof's coverage.json: a CICS proof writes it beside the COBOL run, a batch or CALL proof at the top
    (#12653: only the first was read, so batch and CALL entries never got an `uncovered` list)."""
    cics = case_dir / "proof" / "cobol" / "coverage.json"
    return cics if cics.is_file() else case_dir / "proof" / "coverage.json"


def _linked(path: Path) -> dict[str, Any]:
    """#5084: the coverage counts of the programs the case LINKs / CALLs ({} when none, or none measured)."""
    import det_coverage_ledger as ledger

    try:
        return ledger.linked_counts(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def _uncovered(path: Path) -> list[str] | None:
    """What the proof left uncovered ("line:outcome" per branch outcome, "paragraph:NAME" per paragraph), for the
    #4602 infeasible-outcome check."""
    import infeasible_outcomes

    try:
        return infeasible_outcomes.uncovered_of(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _uncovered_paragraphs(path: Path) -> dict[str, list[str]]:
    """#6072: the live paragraphs the proof never entered ("NAME:line"), for the ledger's `uncovered` list; the key is
    there only when there are some."""
    try:
        paras = json.loads(path.read_text(encoding="utf-8"))["paragraphs"]["uncovered"]
        found = [f"{u['name']}:{u['line']}" for u in paras]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return {"uncovered_paragraphs": found} if found else {}


def model_sweep(work: Path, faults: str, skip_db2: bool = False, only: list[str] | None = None) -> dict[str, dict]:
    out = {}
    for port in sorted(CASES.glob("*/port")):
        case = port.parent.name
        if (skip_db2 and is_db2(case)) or (only is not None and case not in only):
            continue
        keep, log = work / case, work / f"{case}.log"
        argv = [sys.executable, str(TOOLS / "equivalence.py"), "run", case, "--keep", str(keep), "--faults", faults]
        with log.open("wb") as fh:
            rc = subprocess.run(argv, cwd=REPO_ROOT, env=_env(), check=False, stdout=fh, stderr=subprocess.STDOUT,  # noqa: S603
                                timeout=3600).returncode  # fmt: skip
        out[case] = {"proved": rc == 0, "coverage": _coverage(log)}
        print(f"model {case:<30} {'PROVED' if rc == 0 else 'NOT PROVEN'}", flush=True)
    return out


def verdict(results: dict[str, dict[str, dict]], known_unproven: dict[tuple[str, str], str] | None = None) -> list[str]:
    """What the sweep says against KNOWN_UNPROVEN: the cases that are not proven and should be, and the listed ones
    that now are (the list is stale)."""
    baseline = KNOWN_UNPROVEN if known_unproven is None else known_unproven
    problems = []
    for sweep, cases in results.items():
        for case, r in sorted(cases.items()):
            known = (sweep, case) in baseline
            if not r["proved"] and not known:
                why = (
                    f" [translate error: {r['error']}]" if r.get("error") else ""
                )  # #8093: the cause, not a bare verdict
                if r.get("java_error"):  # #8215
                    why += f" [java did not build: {' '.join(str(r['java_error']).split())[:ERROR_CHARS]}]"
                if r.get("retry_error"):
                    why += f" [retry error: {r['retry_error']}]"
                problems.append(
                    f"{sweep} {case}: NOT PROVEN ({r['coverage'] or 'no coverage line'}){why}; a new failure: fix it, "
                    f"or (only with its true cause and issue) add it to {BASELINE.relative_to(REPO_ROOT)}"
                )
            elif r["proved"] and known:
                problems.append(
                    f"{sweep} {case}: now proven -- update the baseline: python tests/tools/proof_sweep.py "
                    f"--update-baseline --work <the same DIR> (or remove it from {BASELINE.relative_to(REPO_ROOT)})"
                )
    if resolution_infra(results):
        problems.append(INFRA_LINE)
    return problems


INFRA_LINE = (
    "INFRASTRUCTURE (not a code defect): every det case not proven failed at Maven dependency resolution "
    "(Central or the cache did not answer); rerun the shard"
)  # #8215: ci_digest.INFRA_LOG reads this phrase, so the aggregate triages `infra`, not `real`


def resolution_infra(results: dict[str, dict[str, dict]]) -> bool:
    """#8215: True when the det sweep has unproven cases and every one of them has a Java build error that is a
    dependency-resolution failure (maven_exe's markers). One case with another cause keeps the failure real."""
    import maven_exe

    bad = [r for r in results.get("det", {}).values() if not r["proved"]]
    return bool(bad) and all(maven_exe.is_resolution_failure(str(r.get("java_error") or "")) for r in bad)


def prune_baseline(results: dict[str, dict[str, dict]], path: Path = BASELINE) -> list[str]:
    """Drop the baseline entries that now prove (never adds one); returns the cases dropped."""
    data = json.loads(path.read_text(encoding="utf-8"))
    dropped = []
    for sweep, cases in results.items():
        for case, r in cases.items():
            if r["proved"] and case in data.get(sweep, {}):
                del data[sweep][case]
                dropped.append(f"{sweep} {case}")
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    return dropped


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--faults", default="all")
    which = ap.add_mutually_exclusive_group()
    which.add_argument("--det-only", action="store_true")
    which.add_argument("--model-only", action="store_true")
    ap.add_argument("--skip-db2", action="store_true", help='leave out the cases with a "db2" section')
    ap.add_argument("--db2-only", action="store_true",
                    help="only the cases with a \"db2\" section (#4733: Evidence Refresh's Db2 job; the det-sweep workflow uses --skip-db2)")  # fmt: skip
    ap.add_argument("--shard", type=parse_shard, metavar="I/N", help="only the I-th of N balanced slices of the cases")
    ap.add_argument("--cases", help="only these cases (comma-separated; default all)")
    ap.add_argument("--no-ratchet", action="store_true",
                    help="write sweep.json and exit 0 whatever the verdicts (a shard: `--aggregate` applies the ratchet)")  # fmt: skip
    ap.add_argument(
        "--aggregate",
        type=Path,
        nargs="+",
        metavar="DIR",
        help="no sweep: merge these shards' sweep.json (directories or files) and apply the ratchet",
    )
    ap.add_argument("--expect", default="all", help="with --aggregate: the cases that must be in the merge: all "
                    "(every det case bar Db2's, as --skip-db2) | db2 (every Db2 case, as --db2-only) | none | NAME,NAME")  # fmt: skip
    ap.add_argument("--skip-ledger-check", action="store_true",
                    help="with --aggregate: leave out the check of the sweep against the committed coverage ledger (#4744: "
                    "Evidence Refresh merges its shards, then rewrites the ledger from them, as its one-runner sweep did)")  # fmt: skip
    ap.add_argument("--strict-ledger", action="store_true",
                    help="with --aggregate: an entry of a swept, proven case that is stale on harness / oracle fails (#5084). Off in CI: "
                    "a PR that changes the harness would strand every det-sweep until its ledger is re-recorded")  # fmt: skip
    ap.add_argument("--record-ledger", action="store_true",
                    help="with --aggregate: after the check, rewrite the coverage ledger's entries from this sweep (#5084: the "
                    "counts were just re-checked, so their fingerprints are re-recorded; det_coverage_ledger.py update does the same)")  # fmt: skip
    ap.add_argument(
        "--update-baseline", action="store_true", help="after the sweep, drop the baseline entries that now prove"
    )
    ap.add_argument("--update-durations", action="store_true",
                    help="after the sweep (or, with --aggregate, after the merge), record each det case's seconds in det_sweep_durations.json (what --shard balances by)")  # fmt: skip
    ap.add_argument("--durations", type=Path, default=DURATIONS,
                    help="the durations file --shard balances by and --update-durations writes (#5882: Evidence Refresh's Db2 "
                    "merge writes the Db2 cases' seconds to a file of their own, for det-sweep's plan to merge in)")  # fmt: skip
    ap.add_argument("--java-like", action="store_true",
                    help="prove the Java-like det ports (structured, typed, groups, idiomatic); needs --det-only "
                    "--no-ratchet")  # fmt: skip
    args = ap.parse_args()
    if args.java_like:
        if not (args.det_only and args.no_ratchet) or args.update_durations or args.aggregate:
            ap.error("--java-like needs --det-only --no-ratchet, without --aggregate / --update-durations")
        import java_spot

        DET_FLAGS[:] = java_spot.PROFILE
    if args.db2_only and args.skip_db2:
        ap.error("--db2-only and --skip-db2 leave out each other's cases")
    if args.aggregate:
        results = merge_sweeps(args.aggregate)
        expect = (
            det_cases(skip_db2=True)
            if args.expect == "all"
            else det_cases(only_db2=True)
            if args.expect == "db2"
            else []
            if args.expect == "none"
            else args.expect.split(",")
        )
        if args.update_durations:  # the nightly (#4847): the shards' seconds become the next runs' balance
            write_durations(results.get("det", {}), args.durations)
        return report(results, missing_cases(results, expect), args)
    if args.work is None:
        ap.error("--work is required")
    args.work.mkdir(parents=True, exist_ok=True)
    only = [c for c in args.cases.split(",") if c] if args.cases else None
    known = {p.parent.name for p in CASES.glob("*/case.json")}
    if only and (unknown := sorted(set(only) - known)):
        ap.error(f"--cases: no such case {', '.join(unknown)}")
    if args.shard:  # the slice of what this sweep would prove, balanced by what each case took last time
        det_all = [c for c in det_cases(args.skip_db2, args.db2_only) if only is None or c in only]
        model_all = [p.parent.name for p in CASES.glob("*/port") if (only is None or p.parent.name in only)
                     and not (args.skip_db2 and is_db2(p.parent.name))]  # fmt: skip
        durations = load_durations(args.durations)
        det_only = shard_cases(det_all, args.shard, durations)
        if not args.model_only:  # #5882: the shard's planned load, for the det job's timing report
            (args.work / "shard.json").write_text(
                json.dumps(shard_plan(det_all, args.shard, durations), indent=1) + "\n", encoding="utf-8"
            )
        model_only = shard_cases(model_all, args.shard)
    else:
        det_only, model_only = only, only
    results: dict[str, dict[str, dict]] = {}
    if not args.model_only:
        if args.db2_only:  # whatever --cases says, only Db2 cases
            det_only = [c for c in (det_only if det_only is not None else det_cases()) if is_db2(c)]
        results["det"] = det_sweep(args.work / "det", args.jobs, args.faults, args.skip_db2, det_only)
        for case in retry_slow_translations(results["det"], args.work / "det", args.jobs, args.faults):
            print(f"det {case}: translation failed slowly, proved on the retry (#8096)", flush=True)
    if not args.det_only:
        (args.work / "model").mkdir(exist_ok=True)
        results["model"] = model_sweep(args.work / "model", args.faults, args.skip_db2, model_only)
    (args.work / "sweep.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    if args.update_durations:
        write_durations(results.get("det", {}), args.durations)
    return report(results, [], args)


def write_durations(det: dict[str, dict], path: Path = DURATIONS) -> None:
    """Merge the sweep's per-case seconds into the durations file (cases not in the sweep keep their record)."""
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
        "format": "det-sweep-durations/1",
        "about": "Seconds each det case took (translate + proof) in `proof_sweep.py --det-only --update-durations`: what "
                 "`--shard I/N` balances by. A stale or missing entry only unbalances the shards, never changes a verdict.",
    }  # fmt: skip
    data.setdefault("det", {}).update({c: round(r["seconds"]) for c, r in det.items() if r.get("seconds")})
    data["det"] = dict(sorted(data["det"].items()))
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def report(results: dict[str, dict[str, dict]], missing: list[str], args: argparse.Namespace) -> int:
    """The summary and the ratchet's verdict (exit 1 on a problem; always 0 with --no-ratchet)."""
    for sweep, cases in results.items():
        n = sum(r["proved"] for r in cases.values())
        print(f"{sweep}: {n}/{len(cases)} proven")
    if getattr(args, "update_baseline", False):
        for d in prune_baseline(results):
            print(f"baseline: dropped {d}")
    for sweep, cases in results.items():  # one line per case, the same in a shard and in the merge
        for case, r in sorted(cases.items()):
            print(f"  {sweep} {case:<30} {'PROVED' if r['proved'] else 'NOT PROVEN'}  {r.get('coverage', '')}")
    problems = [*missing, *verdict(results, load_baseline())]
    if (
        getattr(args, "aggregate", None) and "det" in results and not getattr(args, "skip_ledger_check", False)
    ):  # CI: the coverage ledger must hold what the sweep covered
        import det_coverage_ledger as ledger

        ledger_problems, ledger_warnings = ledger.check(
            results["det"], ledger.load(), recheck=bool(getattr(args, "strict_ledger", False))
        )
        problems += ledger_problems
        for w in ledger_warnings:
            print(f"warning: {w}")
        if getattr(args, "record_ledger", False) and not ledger_problems:  # #5084: re-record what the sweep re-checked
            changed = ledger.write(ledger.build(results["det"], ledger.load(receipts=False)))
            print(f"ledger: {len(changed)} entr{'y' if len(changed) == 1 else 'ies'} re-recorded from this sweep")
    if "det" in results:  # #4602: a stated infeasible outcome the proof reached refutes the statement
        import infeasible_outcomes

        claim_problems, claim_warnings = infeasible_outcomes.check(results["det"])
        problems += claim_problems
        for w in claim_warnings:
            print(f"warning: {w}")
    for p in problems:
        print(p)
    if args.no_ratchet:
        print("sweep: ratchet left to the aggregate")
        return 0
    print("sweep: as expected" if not problems else f"sweep: {len(problems)} unexpected")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
