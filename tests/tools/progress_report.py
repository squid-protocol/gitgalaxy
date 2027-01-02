#!/usr/bin/env python3
"""#5280: the progress page -- every status number the READMEs used to hand-write, rendered from committed artifacts.

    python tests/tools/progress_report.py [--json] [--out FILE]
    python tests/tools/progress_report.py fetch [--cache FILE]     # write the issues cache (needs GITHUB_TOKEN or gh auth)

`generated_docs.PAGES` renders `docs/language_status/progress.md` and `progress.json` from `build()`; the generated-docs
workflow publishes them to the `generated` branch. Main never commits them (#5057) and the READMEs only link them.

Every denominator is fixed:
  burned ladder      the programs of the burned estates' evidence reports (evidence_report.py, estate4_draw.BURNED_NAMES)
  translator         programs translated whole, out of those same programs
  CICS               the commands a burned program uses: census `burned > 0` in cics_spec_status.json, the "(unlisted)"
                     and "(unparsed)" forms included (they are counted as not modelled). The whole spec is a separate
                     line, frontier context
  cobolrt rules      cobolrt_rules.json status counts; "measured on z/OS" = a rule with a calibration other than
                     `uncalibrated`
  det mutation       the estate reports' det-port results, what L5 reads, with the ledgers' sample and the reviewed
                     survivor claims (tests/equivalence/det_mutation*/)
  hand ports         mutation_scores.json (mutation_scores.scores), adjusted and raw: model / hand ports, not the
                     translator's, so it never feeds a level
  capabilities       capability_ledger.py: what exists, counted from the code, with the zeros left in
  test estates       cics-crucible's report, shown next to the ladder and never in its fixed denominator
  Open World levels  estate-crucible's report (#11407), split per level app (cics_census.ESTATE_CRUCIBLE_APPS) and
                     capped at L4: development estates for the L1-L4 ladder only, no det mutation and no L5. Shown
                     beside the ladder, never in its fixed denominator
  crucibles          tests/cics_crucible/coverage.json and tests/estate_crucible/baseline.json
  eras               feature_inventory `eras` (era_tags.py) against each program's level
  fresh code         estates first met after the burned ones: the census rehearsal and the blind draws, each from its
                     estate_journey/journey.json entry (first contact, then the climb in trial PRs), the first-try
                     proof from tests/cobol_mainframe/trials.json, and the planned draws from estate4_candidates.json
                     (counted, never named). Never in the burned denominator
  core burn-down     GitHub issues by `scope:*` label, from a cached JSON (offline, hermetic) or the API when a token is
                     set. No cache and no token: the section says so and prints no number

A level is an evidence level, never a bare "proven": the oracle is GnuCOBOL plus IBM documentation, not z/OS. Nothing in
the output is read from the clock: the issue windows end at the cache's own `fetched_at`.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import subprocess
import sys
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

import capability_ledger  # noqa: E402
import estate_size  # noqa: E402
import ladder_exclusions  # noqa: E402
import job_class  # noqa: E402
import s1_wired  # noqa: E402
import s2_job_proofs  # noqa: E402
import s3_job_proofs  # noqa: E402
import s4_cycle_proofs  # noqa: E402

FORMAT = "gitgalaxy-progress/1"
STATUS_DOCS = REPO / "docs" / "language_status"
SPEC_STATUS = STATUS_DOCS / "cics_spec_status.json"
RULES = STATUS_DOCS / "cobolrt_rules.json"
MUTATION = STATUS_DOCS / "mutation_scores.json"
CICS_CRUCIBLE = REPO / "tests" / "cics_crucible" / "coverage.json"
ESTATE_CRUCIBLE = REPO / "tests" / "estate_crucible" / "baseline.json"
ESTATE_LEVELS = REPO / "tests" / "estate_crucible" / "levels.json"  # the Open World levels' plan (#7065)
JOB_CASES = REPO / "tests" / "equivalence" / "jobs"  # multi-step job cases (#4268): the S2 axis's cases (#8888)
CASES_DIR = REPO / "tests" / "equivalence"
JOURNEY = STATUS_DOCS / "estate_journey" / "journey.json"  # first contact, then the climb (estate_journey.py)
TRIALS = REPO / "tests" / "cobol_mainframe" / "trials.json"  # the first-try proof ledger (trial.py)
CANDIDATES = STATUS_DOCS / "estate4_candidates.json"  # the pre-registered blind draws (estate4_draw.py)
ISSUES_CACHE = STATUS_DOCS / "progress_issues_cache.json"  # git-ignored (*.json); `fetch` writes it
CACHE_ENV = "PROGRESS_ISSUES_CACHE"
REPO_SLUG = "squid-protocol/gitgalaxy"
TEST_ESTATES = ("cics-crucible",)  # written to break the translator: shown, never in the burned denominator
CORE_MILESTONE = 28
FRONTIER_MILESTONE = 30
WINDOW_DAYS = 7
LEVELS = ("L0", "L1", "L2", "L3", "L4", "L5", "L6")
ERAS = ("0", "1", "2", "3", "4", "none")
SCOPES = ("core", "sweep", "frontier", "infra")
OPEN_WORLD_EPICS = (4890, 4891, 4892, 4893, 4894)  # the slide's runtime rows read their states (#5286)
TITLE_TERMS = ("CICS", "COBOL")  # issues with the term in the title, for the slide's resolved-issue boxes (#5286)
NOT_CONVERGING = "not converging"
SOURCES = {
    "ladder": "docs/language_status/evidence_report/<estate>/report.json (evidence_report.py, generated branch)",
    "cics": "docs/language_status/cics_spec_status.json (cics_spec_status.py)",
    "rules": "docs/language_status/cobolrt_rules.json",
    "mutation": "docs/language_status/mutation_scores.json",
    "det_mutation": "the estate reports, tests/equivalence/det_mutation/, tests/equivalence/det_mutation_survivors/",
    "capabilities": "tests/tools/capability_ledger.py, from the code",
    "crucibles": "tests/cics_crucible/coverage.json, tests/estate_crucible/baseline.json and levels.json",
    "open_world": "docs/language_status/evidence_report/estate-crucible/report.json (evidence_report.py, "
    "generated branch), split per level app",
    "eras": "tests/fixtures/feature_inventory/<estate>.json (era_tags.py)",
    "issues": "GitHub issues by scope:* label (progress_issues_cache.json)",
    "fresh": "docs/language_status/estate_journey/journey.json, tests/cobol_mainframe/trials.json, "
    "docs/language_status/estate4_candidates.json (count only)",
    "system": "S0: the estate's JCL jobs (estate_size.py jcl_jobs); S1: s1_wired.py (tests/fixtures/s1_wired.json, "
    "no_hole and flow_matches); S2: s2_job_proofs.py (tests/fixtures/s2_job_proofs.json, per JCL job: its steps and "
    "every step before them equal in a job case of tests/equivalence/jobs/*.json and unequal in none, intersected "
    "with the JCL census); S1-S5 count the operating jobs only (job_class.py, tests/fixtures/job_class.json) and are "
    "cumulative (S2 needs S1, S3 needs S2, S4 needs S3, S5 needs S4); S3: s3_job_proofs.py (tests/fixtures/s3_job_proofs.json, every step run "
    "through the generated job); S4: s4_cycle_proofs.py (tests/fixtures/s4_cycle_proofs.json, equal through its generated "
    "job in a cycle of batch jobs and online tasks that passed it data; one-way, batch to online only, for an estate with no "
    "batch job that reads online data, and labelled so); S5: the same record, a job in a cycle whose every Java step read what "
    "the Java step before it wrote",
}


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def pct(n: int, d: int) -> float | None:
    return round(100.0 * n / d, 1) if d else None


def pct_text(n: int, d: int) -> str:
    p = pct(n, d)
    return "n/a" if p is None else f"{p:.1f}%"


# ---- 1. the burned-estate ladder, and the eras ---------------------------------------------------------------------


S_LEVELS = ("S0", "S1", "S2", "S3", "S4", "S5")  # the system ladder (#8888), per job; beside L0-L5, never nested in it
S_MEASURED = ("S0", "S1", "S2")  # plus S3, S4 and S5, each when its record exists, else "not measured"


def job_cases(jobs_dir: Path = JOB_CASES, cases_dir: Path = CASES_DIR) -> dict[str, list[str]]:
    """{corpus: [JCL job name]} for the committed job cases (tests/equivalence/jobs/*.json, `"kind": "job"`): the
    corpus is the first step case's. A job case is written evidence, not a proof: CI does not run one yet."""
    out: dict[str, list[str]] = {}
    for f in sorted(jobs_dir.glob("*.json")) if jobs_dir.is_dir() else []:
        job = _load(f)
        steps = job.get("steps") or []
        if job.get("kind") != "job" or not steps:
            continue
        case = cases_dir / steps[0]["case"] / "case.json"
        corpus = (_load(case) if case.is_file() else job).get("corpus")  # utility steps only: the job's own (#10497)
        if corpus:
            out.setdefault(corpus, []).append(str(job.get("job") or f.stem))
    return {k: sorted(set(v)) for k, v in out.items()}


def system_ladder(
    jobs: int | None,
    written: list[str],
    proven: list[str] | None = None,
    wired: list[str] | int | None = None,
    s1_counts: dict[str, Any] | None = None,
    classes: dict[str, Any] | None = None,
    wired_keys: list[str] | None = None,
    unprovable: dict[str, dict[str, str]] | None = None,
    assumed: dict[str, dict[str, Any]] | None = None,
    s3: list[str] | None = None,
    s4: list[str] | None = None,
    assumed_credit: set[str] | None = None,
    s3_assumed: set[str] | None = None,
    s4_assumed: set[str] | None = None,
    s5: list[str] | None = None,
    s5_assumed: set[str] | None = None,
) -> dict[str, Any]:
    """An estate's S ladder (#8888), per JCL job. The rungs are CUMULATIVE like L0-L5 (owner ruling 2026-12-07, #10208):
    a job is at S2 only if it is also wired (S1), so a passing job case on a job that is not wired leaves it at S0/S1
    and is listed in `s2_without_s1` instead of counted.

    S0 counts every job. S1 and up are counted over the OPERATING jobs only (#10208 step 0, `job_class.py`): build /
    setup jobs and unclassified ones are not what the ladder proves, and are reported beside it (`classes`), never in
    the bar. With `classes` (job_class.json's row: counts + operating_keys) and `wired_keys` (s1_wired.json's file#ordinal
    keys) the bar's total (`of`) is the operating jobs and `denominator` is "operating"; without them it falls back to
    every job (`denominator` "all jobs").

    `proven` holds real census JCL jobs whose steps a job case proved (`s2_job_proofs.py`, per job since #10496); a
    written job case alone moves nothing. `wired` holds S1-wired job names (or count) from `s1_wired.py`, or None when S1 is not
    measured (then S2 is shown as measured: S1 unmeasured is not S1 failed). `jobs` None: not measured.

    `assumed_credit` holds the jobs the owner allowed S2 on an assumption (2026-12-23). `levels` counts proof only, so they
    stay at S1 there. `s3_assumed` / `s4_assumed` / `s5_assumed` hold the recorded jobs at those rungs on an assumption. Each is counted apart,
    once, at the highest rung it reaches (`s2_assumed` to `s5_assumed`). A job proven at S3 that is at S4 only on an
    assumption keeps its proven S3 place and is counted in `s4_assumed` too; so does one proven at S4 that is at S5 only on an
    assumption (`assumed_from_s4` says how many)."""
    proven_list = sorted(set(proven or []))
    proven_set = set(proven_list)
    n = jobs if jobs is not None else None
    levels: dict[str, int | None] = {lv: None for lv in S_LEVELS}
    measured = ["S0", "S2"]
    wired_list: list[str] = []
    ahead: list[str] = []
    apart = {"S2": 0, "S3": 0, "S4": 0, "S5": 0}
    from_s1 = from_s4 = 0
    of, denominator = n, "all jobs"
    if n is not None and classes is not None and wired_keys is not None and not isinstance(wired, int):
        op: dict[str, str] = classes.get("operating_keys") or {}
        wired_op = set(op) & set(wired_keys)
        proven_op = {k for k, name in op.items() if name in proven_set}
        s2 = len(proven_op & wired_op)
        s1_only = len(wired_op) - s2
        on2 = {k for k in wired_op - proven_op if op[k] in (assumed_credit or set())}
        on3 = {k for k in on2 if op[k] in (s3_assumed or set())}  # cumulative too: S3 (assumed) needs S2 (assumed)
        s3_held = {k for k in proven_op & wired_op if op[k] in set(s3 or [])}
        on4 = {k for k in on3 | s3_held if op[k] in (s4_assumed or set()) - set(s4 or [])}
        s4_held = {k for k in s3_held if op[k] in set(s4 or [])}
        on5 = {k for k in on4 | s4_held if op[k] in (s5_assumed or set()) - set(s5 or [])}
        apart = {"S2": len(on2 - on3), "S3": len(on3 - on4), "S4": len(on4 - on5), "S5": len(on5)}
        from_s4 = len(on5 & s4_held)
        from_s1 = len(on2)
        of, denominator, measured = len(op), "operating", list(S_MEASURED)
        levels.update({"S0": of - s1_only - s2, "S1": s1_only, "S2": s2})
        if s3 is not None:  # cumulative: only a job already at S2 moves up
            s3_keys = {k for k in proven_op & wired_op if op[k] in set(s3)}
            measured.append("S3")
            levels.update({"S2": s2 - len(s3_keys), "S3": len(s3_keys)})
            if s4 is not None:  # and only one already at S3
                at_s4 = len({k for k in s3_keys if op[k] in set(s4)})
                measured.append("S4")
                levels.update({"S3": len(s3_keys) - at_s4, "S4": at_s4})
                if s5 is not None:  # and only one already at S4
                    at_s5 = len({k for k in s4_held if op[k] in set(s5)})
                    measured.append("S5")
                    levels.update({"S4": at_s4 - at_s5, "S5": at_s5})
        ahead = sorted({op[k] for k in proven_op - wired_op})
        wired_list = sorted(set(wired or []))
    elif n is not None:
        if wired is not None:
            measured = list(S_MEASURED)
            if isinstance(wired, int):  # a bare count cannot be intersected: S2 as measured, S1 the rest
                s2 = min(len(proven_list), n)
                s1_only = max(0, min(wired, n) - s2)
            else:
                wired_list = sorted(set(wired))
                s2 = min(len(proven_set & set(wired_list)), n)
                s1_only = min(len(set(wired_list) - proven_set), n - s2)
                ahead = sorted(proven_set - set(wired_list))
            levels.update({"S0": n - s2 - s1_only, "S1": s1_only, "S2": s2})
        else:
            s2 = min(len(proven_list), n)
            levels.update({"S0": n - s2, "S2": s2})
    out: dict[str, Any] = {
        "jobs": n,
        "of": of,
        "denominator": denominator,
        "levels": levels,
        "measured": measured,
        "job_cases": sorted(written),
        "chain_proven": proven_list,
        "s2_without_s1": ahead,
    }
    if classes is not None:
        c = classes.get("counts") or {}
        out["classes"] = {k: c.get(k) for k in ("operating", "build", "unclassified")}
    if wired is not None:
        out["wired_jobs"] = wired_list
    if s1_counts is not None:
        out["s1_counts"] = s1_counts
    if unprovable:  # #10497: named beside the bar, never taken out of it
        out["unprovable"] = unprovable
    if assumed:  # #10497: a case that runs on an assumption proves nothing; named, never taken out of the bar
        out["assumed"] = assumed
    for rung, count in apart.items():
        if count:
            out[f"{rung.lower()}_assumed"] = count
    if any(apart.values()):
        out["assumed_from_s1"] = from_s1  # how many of them the proven levels hold at S1
    if from_s4:
        out["assumed_from_s4"] = from_s4  # and at S4
    return out


def ladder(programs: list[dict[str, Any]]) -> dict[str, Any]:
    # a level carried while its inputs are stale is written "L4*": it counts at its level and is reported as stale
    # (definition_of_done decision 6), never dropped from the bars
    levels = Counter(str(p["level"]).rstrip("*") for p in programs)
    stale = sum(1 for p in programs if str(p["level"]).endswith("*"))
    n = len(programs)
    l2 = sum(levels.get(lv, 0) for lv in LEVELS[2:])
    l4 = sum(levels.get(lv, 0) for lv in LEVELS[4:])
    whole = sum(1 for p in programs if p["translation"]["whole"])
    return {
        "programs": n,
        "levels": {lv: levels.get(lv, 0) for lv in LEVELS},
        "l2_plus": l2,
        "l2_plus_pct": pct(l2, n),
        "l4_plus": l4,
        "l4_plus_pct": pct(l4, n),
        "l5": sum(levels.get(lv, 0) for lv in LEVELS[5:]),
        "l6": levels.get("L6", 0),
        "translated_whole": whole,
        "stale": stale,
        "netted": netted_outcomes(programs),
    }


NETTED_CLASSES = (
    ("infeasible_netted", "reviewed infeasible"),
    ("undefined_by_ibm", "undefined by IBM"),
    ("practically_unreachable", "practically unreachable (owner ruling)"),
)


def netted_outcomes(programs: list[dict[str, Any]]) -> dict[str, int]:
    """How many branch outcomes the L3/L4 bars are taken net of, per named class (policy sections 7 and 9)."""
    out = {}
    for field, _ in NETTED_CLASSES:
        n = sum(len((p.get("coverage") or {}).get(field) or []) for p in programs)
        out[field] = n
    return out


def sum_ladders(parts: list[dict[str, Any]]) -> dict[str, Any]:
    levels = {lv: sum(p["levels"][lv] for p in parts) for lv in LEVELS}
    n = sum(p["programs"] for p in parts)
    l2 = sum(levels[lv] for lv in LEVELS[2:])
    l4 = sum(levels[lv] for lv in LEVELS[4:])
    return {
        "programs": n,
        "levels": levels,
        "l2_plus": l2,
        "l2_plus_pct": pct(l2, n),
        "l4_plus": l4,
        "l4_plus_pct": pct(l4, n),
        "l5": sum(levels[lv] for lv in LEVELS[5:]),
        "l6": levels["L6"],
        "translated_whole": sum(p["translated_whole"] for p in parts),
        "stale": sum(p.get("stale", 0) for p in parts),
        "netted": {f: sum((p.get("netted") or {}).get(f, 0) for p in parts) for f, _ in NETTED_CLASSES},
    }


def era_table(per_estate: dict[str, list[tuple[str, str]]]) -> dict[str, Any]:
    """per_estate: estate -> [(era, level)] for each program; programs per era with how many are at L2+ / L4+."""
    rows = {e: {"programs": 0, "l2_plus": 0, "l4_plus": 0} for e in ERAS}
    for pairs in per_estate.values():
        for era, level in pairs:
            r = rows[era if era in rows else "none"]
            r["programs"] += 1
            r["l2_plus"] += level in LEVELS[2:]
            r["l4_plus"] += level in LEVELS[4:]
    return rows


# ---- 2. components --------------------------------------------------------------------------------------------------


def cics_component(census: dict[str, Any], spec_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The burned denominator is census `burned > 0`; a key the translator maps to no spec entry is not modelled."""
    by_key = {r["key"]: r for r in spec_rows}
    used = sorted(k for k, v in census.items() if v.get("burned", 0) > 0)
    modelled, unmodelled = [], []
    for k in used:
        r = by_key.get(k)
        ok = r is not None and r["entry"] != "name-only" and r["translator"].startswith("yes") and r["stub"] == "yes"
        (modelled if ok else unmodelled).append(k)
    kinds = Counter(r["entry"] for r in spec_rows)
    return {
        "burned_commands": len(used),
        "modelled_both_runtimes": len(modelled),
        "not_modelled": len(unmodelled),
        "not_modelled_commands": unmodelled,
        "unlisted_or_unparsed": sum(1 for k in used if k.startswith("(")),
        "spec": {
            "entries": len(spec_rows),
            "full": kinds.get("full", 0),
            "engine_only": kinds.get("engine-only", 0),
            "name_only": kinds.get("name-only", 0),
        },
    }


def rules_component(doc: dict[str, Any]) -> dict[str, Any]:
    rules = doc["rules"]
    status = Counter(r["status"] for r in rules)
    measured = sum(1 for r in rules if r.get("calibration") not in (None, "uncalibrated"))
    families: dict[str, dict[str, int]] = {f["id"]: {} for f in doc.get("families", [])}
    for r in rules:
        fam = families.setdefault(r.get("family", "?"), {})
        fam[r["status"]] = fam.get(r["status"], 0) + 1
    out = {
        "rules": len(rules),
        "status": {s: status.get(s, 0) for s in ("MATCHED", "DIFFERS", "ASSUMED", "REFUSED")},
        "measured_on_zos": measured,
    }
    if families:  # the slide's per-family bars (#5286); added only when non-empty
        out["families"] = {k: dict(sorted(v.items())) for k, v in families.items()}  # the catalogue's own order
    return out


def mutation_component(doc: dict[str, Any]) -> dict[str, Any]:
    import mutation_scores

    caught = raw = adjusted = 0
    for port in doc["ports"]:
        c, r, a = mutation_scores.scores(port["total"])
        caught, raw, adjusted = caught + c, raw + r, adjusted + a
    return {
        "ports": len(doc["ports"]),
        "killed": caught,
        "adjusted_total": adjusted,
        "adjusted_kill_pct": pct(caught, adjusted),
        "raw_total": raw,
        "raw_kill_pct": pct(caught, raw),
    }


def det_mutation_component(
    reports: dict[str, dict[str, Any]], ledger: dict[str, dict[str, Any]], claims: dict[str, list[dict[str, Any]]]
) -> dict[str, Any]:
    """Per estate, what L5 rests on. `ready` passes on its last measurement but is not current: L5, shown stale until
    re-measured (owner 2026-12-28). The
    raw score and the sample stay next to each other: L5 has no score bar, it needs every survivor accounted for."""
    by_program: dict[str, str] = {}
    for case, entry in sorted(ledger.items()):
        by_program.setdefault(str(entry.get("program")).upper(), case)
    estates = {}
    for name, rep in sorted(reports.items()):
        r = Counter()
        for p in rep["programs"]:
            m = p.get("mutation") or {}
            if m.get("score") is None:
                continue
            r["measured"] += 1
            r["ready"] += bool(m.get("l5")) and not m.get("current")
            r["caught"] += m.get("killed") or 0
            r["survived"] += m.get("survived") or 0
            if p["level"] in LEVELS[5:] or m.get(
                "l5"
            ):  # finished: every planted bug caught or explained (current or not)
                r["closed"] += 1
                r["closed_caught"] += m.get("killed") or 0
                r["closed_survived"] += m.get("survived") or 0
            case = by_program.get(Path(p["program"]).stem.upper())
            if case:
                r["sampled"] += ledger[case].get("chosen") or 0
                r["mutants"] += ledger[case].get("mutants") or 0
                for c in claims.get(case, []):
                    r[c["verdict"]] += 1
        estates[name] = {
            "programs": len(rep["programs"]),
            "measured": r["measured"],
            "l5": sum(1 for p in rep["programs"] if p["level"] in LEVELS[5:]),
            "l6": sum(1 for p in rep["programs"] if p["level"] == "L6"),
            "old_rule": sum(
                1 for p in rep["programs"] if p["level"] == "L5" and (p.get("mutation") or {}).get("old_rule")
            ),
            "ready": r["ready"],
            "caught": r["caught"],
            "survived": r["survived"],
            "raw_pct": pct(r["caught"], r["caught"] + r["survived"]),
            "sampled": r["sampled"],
            "mutants": r["mutants"],
            "sampled_pct": pct(r["sampled"], r["mutants"]),
            "equivalent": r["equivalent"],
            "unreachable": r["unreachable"],
            "closed": r["closed"],
            "closed_caught": r["closed_caught"],
            "closed_survived": r["closed_survived"],
        }
    keys = (
        "programs",
        "measured",
        "l5",
        "l6",
        "old_rule",
        "ready",
        "caught",
        "survived",
        "sampled",
        "mutants",
        "equivalent",
        "unreachable",
        "closed",
        "closed_caught",
        "closed_survived",
    )
    total: dict[str, Any] = {k: sum(e[k] for e in estates.values()) for k in keys}
    total["raw_pct"] = pct(total["caught"], total["caught"] + total["survived"])
    total["sampled_pct"] = pct(total["sampled"], total["mutants"])
    return {"estates": estates, "total": total}


def _open_world_app(program: str) -> str | None:
    """The Open World level app a surveyed estate-crucible program sits in: `estate/apps/<APP>/cobol/<X>.cbl`."""
    parts = program.replace("\\", "/").split("/")
    for i, part in enumerate(parts[:-1]):
        if part == "apps":
            return parts[i + 1].upper()
    return None


def open_world_ladders(report: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """#11407: estate-crucible publishes ONE evidence report covering the four Open World level apps, while the page
    and the slide draw one row per app -- so its programs are split by `estate/apps/<APP>/` and laddered per app.
    The app list is cics_census.ESTATE_CRUCIBLE_APPS, never a second copy here; a surveyed program outside those
    apps means the survey took more than the ruling allows, so it raises rather than landing in a silent bucket."""
    if not report:
        return {}
    import cics_census

    apps = set(cics_census.ESTATE_CRUCIBLE_APPS)
    per: dict[str, list[dict[str, Any]]] = {a: [] for a in apps}
    for prog in report.get("programs") or []:
        app = _open_world_app(prog["program"])
        if app not in apps:
            raise RuntimeError(f"estate-crucible report: {prog['program']} is not under one of {sorted(apps)} (#11407)")
        per[app].append(prog)
    return {a: ladder(progs) for a, progs in sorted(per.items()) if progs}


def level_systems(open_world_system: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The measured S ladder per level app (#7065), from `open_world_system`'s per-app rows."""
    return {app: row["system"] for app, row in open_world_system.items()}


def level_app_records(
    s1_row: dict[str, Any], class_row: dict[str, Any]
) -> dict[str, tuple[dict[str, Any], dict[str, Any], set[str]]]:
    """The level estate's S1 and job-class records split per level app (#12901): {app: (s1 row, class row, job names)}.
    S2-S4 records name jobs only, so they are split by these names: a name two apps share raises, as does a record
    with no per-app rows (re-write it with `s1_wired.py` / `job_class.py --write`)."""
    apps = s1_row.get("apps")
    if not apps or not class_row.get("apps"):
        raise RuntimeError(f"the {s1_wired.LEVEL_ESTATE} S1 and job-class records have no per-app rows: re-write them")
    out: dict[str, tuple[dict[str, Any], dict[str, Any], set[str]]] = {}
    seen: set[str] = set()
    for app, row in sorted(apps.items()):
        names = set(row["census_jobs"])
        if shared := seen & names:
            raise RuntimeError(f"{s1_wired.LEVEL_ESTATE} job names in two level apps: {sorted(shared)}")
        seen |= names
        out[app] = (row, class_row["apps"][app], names)
    return out


def estate_levels(
    plan: dict[str, Any],
    baseline: dict[str, Any],
    ladders: dict[str, dict[str, Any]] | None = None,
    systems: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Each Open World level's progress at the pinned estate-crucible release: a planned construct is built when every
    horror it names is in the pinned baseline; the horrors and passes count only built constructs.

    `ladders` (#11407) is open_world_ladders(): the level app's measured L0-L4 ladder, when its evidence report is
    published. Without it the row still carries first_run / latest_translate, which are hand-kept in levels.json and
    say nothing above L1 -- so a row with a ladder must be drawn from the ladder, never from those two.

    `systems` (#7065) is the same for the jobs: level_systems(), the level app's measured S ladder."""
    horrors = baseline.get("horrors") or {}
    out = []
    for lv in plan.get("levels") or []:
        cons = lv["constructs"]
        built = [c for c in cons if c["horrors"] and all(h in horrors for h in c["horrors"])]
        hs = sorted({h for c in built for h in c["horrors"]})
        out.append(
            {
                "name": lv["name"],
                "region": lv["region"],
                "app": lv["app"],
                "about": lv["about"],
                "issues": lv["issues"],
                "constructs": len(cons),
                "built": len(built),
                "built_pct": pct(len(built), len(cons)),
                "horrors": len(hs),
                "pass": sum(1 for h in hs if horrors[h] == "PASS"),
                "next": [c["name"] for c in cons if c not in built],
                "first_run": lv.get("first_run"),
                "latest_translate": lv.get("latest_translate"),
                # the measured ladder, or None while the app has no published evidence report
                "ladder": (ladders or {}).get(lv["app"]),
                "system": (systems or {}).get(lv["app"]),
                "programs": (lv.get("members_at_pin") or {}).get("cobol", 0),
                "jobs": (lv.get("members_at_pin") or {}).get("jcl", 0),
            }
        )
    return out


def below_l4(reports: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The burned programs below L4, each with the reason it stops there: a ladder exclusion or owner hold (with its
    issue), else the evidence report's next step ("open"). The status slide shows these as a stance, not a gap."""
    out = []
    for estate in sorted(reports):
        for p in reports[estate]["programs"]:
            lv = str(p["level"]).rstrip("*")
            if lv in LEVELS[4:]:
                continue
            e = ladder_exclusions.lookup(estate, p["program"]) or ladder_exclusions.held(estate, p["program"])
            nxt = p.get("next") or []
            cov = p.get("coverage") or {}
            bn = cov.get("branches_net") or {}
            pn = cov.get("paragraphs") or {}
            if lv == "L3" and bn.get("total"):  # say the shortfall as a result, not the bar's own wording
                nxt = [
                    f"{bn['covered']} of {bn['total']} branch outcomes run ({cov.get('branch_net_pct')}%); L4 needs all"
                ]
            elif lv == "L2" and pn.get("live"):
                nxt = [f"{pn['covered']} of {pn['live']} paragraphs run; L3 needs all"]
            out.append(
                {
                    "estate": estate,
                    "program": p["program"].replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0],
                    "level": lv,
                    "kind": e["kind"] if e else "open",
                    "issue": e["issue"] if e else None,
                    "why": (e.get("short") or e["reason"]) if e else (nxt[0] if nxt else "no next step recorded"),
                }
            )
    return out


def crucibles_component(
    cics: dict[str, Any],
    estate: dict[str, Any],
    levels_plan: dict[str, Any] | None = None,
    open_world_report: dict[str, Any] | None = None,
    systems: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    progs = cics["programs"]
    horrors = estate.get("horrors") or {}
    return {
        "cics_crucible": {
            "ref": cics.get("crucible_ref"),
            "programs": len(progs),
            "scenarios": sum(len(v.get("scenarios") or {}) for v in progs.values()),
        },
        "estate_crucible": {
            "ref": estate.get("pinned_ref"),
            "horrors": len(horrors),
            "pass": sum(1 for v in horrors.values() if v == "PASS"),
            "levels": estate_levels(levels_plan or {}, estate, open_world_ladders(open_world_report), systems),
            # #11407: the four level apps are development estates for the L1-L4 ladder only. Carried only
            # when the report states it, as evidence_report.py writes it: absent means nothing is capped.
            **({"level_cap": cap} if (cap := (open_world_report or {}).get("level_cap")) else {}),
        },
    }


# ---- 4/5. issues ----------------------------------------------------------------------------------------------------


def _day(ts: str | None) -> datetime | None:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None


def eta(open_n: int, net_per_day: float) -> str:
    """Open / net closure rate; never a date the numbers cannot support."""
    if open_n == 0:
        return "none open"
    if net_per_day <= 0:
        return NOT_CONVERGING
    return f"{open_n / net_per_day:.0f} days"


def issues_component(cache: dict[str, Any] | None) -> dict[str, Any]:
    if not cache:
        return {"measured": False, "note": "not measured: no issues cache and no GITHUB_TOKEN"}
    end = _day(cache["fetched_at"])
    assert end is not None
    start = end - timedelta(days=WINDOW_DAYS)
    issues = [i for i in cache["issues"] if "pull_request" not in i]

    def scoped(scope: str) -> list[dict[str, Any]]:
        return [i for i in issues if f"scope:{scope}" in i["labels"]]

    def window(group: list[dict[str, Any]]) -> tuple[int, int]:
        opened = sum(1 for i in group if (d := _day(i["created_at"])) and start < d <= end)
        closed = sum(1 for i in group if (d := _day(i.get("closed_at"))) and start < d <= end)
        return opened, closed

    def counts(group: list[dict[str, Any]]) -> dict[str, int]:
        o = sum(1 for i in group if i["state"] == "open")
        return {"open": o, "closed": len(group) - o, "total": len(group)}

    core = scoped("core")
    opened, closed = window(core)
    net = closed - opened
    rate = net / WINDOW_DAYS
    core_open = counts(core)["open"]
    m28 = [i for i in core if i.get("milestone") == CORE_MILESTONE]
    frontier = scoped("frontier")
    f_opened, _ = window(frontier)
    extra = _slide_inputs(cache)
    return {
        **extra,
        "measured": True,
        "as_of": cache["fetched_at"],
        "window_days": WINDOW_DAYS,
        "core": counts(core),
        "core_milestone": {"number": CORE_MILESTONE, **counts(m28)},
        "core_last_window": {"opened": opened, "closed": closed, "net_closed": net},
        "eta": eta(core_open, rate),
        "frontier": {**counts(frontier), "found_last_window": f_opened},
        "frontier_milestone": {
            "number": FRONTIER_MILESTONE,
            **counts([i for i in issues if i.get("milestone") == FRONTIER_MILESTONE]),
        },
        "sweep": counts(scoped("sweep")),
        "infra": counts(scoped("infra")),
    }


def _slide_inputs(cache: dict[str, Any]) -> dict[str, Any]:
    """The status slide's GitHub inputs (#5286): milestones, title-search counts and the Open World epic states. Each
    key is added only when the cache carries it, so an older cache still loads and the slide says "not measured"."""
    out: dict[str, Any] = {}
    if cache.get("milestones"):
        out["milestones"] = [
            {
                "number": m["number"],
                "title": m["title"],
                "open": m["open_issues"],
                "closed": m["closed_issues"],
                "total": m["open_issues"] + m["closed_issues"],
            }
            for m in sorted(cache["milestones"], key=lambda m: m["number"])
        ]
    if cache.get("title_counts"):
        out["title_counts"] = {k: dict(v) for k, v in sorted(cache["title_counts"].items())}
    if cache.get("epics"):
        out["epics"] = {str(k): v for k, v in sorted(cache["epics"].items(), key=lambda kv: int(kv[0]))}
    return out


def _api(path: str, token: str) -> Any:
    req = urllib.request.Request(  # noqa: S310 -- a fixed https URL
        f"https://api.github.com/{path}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
        return json.load(resp)


def fetch_issues(token: str | None = None) -> dict[str, Any]:
    """Every issue (no PRs) carrying a scope label, from the GitHub REST API (stdlib only)."""
    token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is not set")
    seen: dict[int, dict[str, Any]] = {}
    for scope in SCOPES:
        for page in range(1, 41):
            batch = _api(f"repos/{REPO_SLUG}/issues?labels=scope:{scope}&state=all&per_page=100&page={page}", token)
            for i in batch:
                if "pull_request" in i:
                    continue
                seen[i["number"]] = {
                    "number": i["number"],
                    "state": i["state"],
                    "created_at": i["created_at"],
                    "closed_at": i.get("closed_at"),
                    "labels": sorted(label["name"] for label in i["labels"]),
                    "milestone": (i.get("milestone") or {}).get("number"),
                }
            if len(batch) < 100:
                break
    milestones = [
        {
            "number": m["number"],
            "title": m["title"],
            "open_issues": m["open_issues"],
            "closed_issues": m["closed_issues"],
        }
        for m in _api(f"repos/{REPO_SLUG}/milestones?state=all&per_page=100", token)
    ]
    title_counts = {}
    for term in TITLE_TERMS:
        tot = _api(f"search/issues?q=repo:{REPO_SLUG}+is:issue+{term}+in:title&per_page=1", token)["total_count"]
        closed = _api(f"search/issues?q=repo:{REPO_SLUG}+is:issue+is:closed+{term}+in:title&per_page=1", token)[
            "total_count"
        ]
        title_counts[term.lower()] = {"total": tot, "closed": closed}
    epics = {n: _api(f"repos/{REPO_SLUG}/issues/{n}", token)["state"] for n in OPEN_WORLD_EPICS}
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "fetched_at": now,
        "issues": [seen[k] for k in sorted(seen)],
        "milestones": milestones,
        "title_counts": title_counts,
        "epics": epics,
    }


def load_issues() -> dict[str, Any] | None:
    """The cache named by PROGRESS_ISSUES_CACHE (or the default), else a live fetch when a token is set, else None."""
    path = Path(os.environ.get(CACHE_ENV) or ISSUES_CACHE)
    if path.is_file():
        return _load(path)
    if os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN"):
        try:
            return fetch_issues()
        except Exception as e:  # noqa: BLE001 -- a failed fetch leaves the section "not measured", not the page broken
            print(f"progress_report: issues not fetched: {type(e).__name__}: {e}", file=sys.stderr)
    return None


# ---- build ----------------------------------------------------------------------------------------------------------


def head_commit() -> str:
    res = subprocess.run(
        ["git", "rev-parse", "--short=9", "HEAD"], cwd=REPO, capture_output=True, text=True, check=False
    )  # noqa: S603, S607
    return res.stdout.strip() or "unknown"


def burned_estates_ok(estates: list[str]) -> list[str]:
    """The estate reports must be the burned estates' (estate4_draw.BURNED_NAMES); returns the ones that are not."""
    import estate4_draw

    return [e for e in estates if e.lower() not in estate4_draw.BURNED_NAMES]


# ---- fresh code: estates met after the burned ones ------------------------------------------------------------------


def _first_try(trials: dict[str, Any], trial_id: str | None) -> dict[str, Any] | None:
    """The ledger's first-try count for one trial, by trial.py's own rule (`_counted`: a program counts once its first
    attempt has a verdict or its trial is closed; a withdrawn one never does); and how many are proven in the end.
    None when the trial is absent or nothing counts yet: "not measured", never 0%."""
    import trial  # tests/tools/trial.py

    tr = next((t for t in trials.get("trials", []) if t.get("id") == trial_id), None)
    if not tr:
        return None
    progs = list(tr.get("programs", {}).values())
    counted = [p for p in progs if trial._counted(tr, p)]
    if not counted:
        return None
    finals = [p["final"] for p in progs]
    return {
        "trial": trial_id,
        "proven_first": sum(p["final"] == "proven@1" for p in counted),
        "judged": len(counted),
        "eligible": len(tr.get("eligible", [])),
        "proven_final": sum(f.startswith("proven@") for f in finals),
        "engine": (tr.get("system") or {}).get("engine_version"),
        "closed": tr.get("closed"),
    }


def _climb(series: list[dict[str, Any]], key: str = "value") -> dict[str, Any] | None:
    """First contact to now for one measure. None unless the latest reading carries it: an old value is never shown
    as the current one (blind 1 measured 'accounted' at T0 only)."""
    pts = [p for p in series if p.get(key) is not None]
    if not pts or series[-1].get(key) is None:
        return None
    first, last = pts[0], pts[-1]
    peak = next(p for p in pts if p[key] == last[key])  # the first PR at the current value
    t0, t1 = journey_time(series[0].get("date")), journey_time(peak.get("date"))
    return {
        "first": first[key],
        "first_total": first["total"],
        "now": last[key],
        "total": last["total"],
        "prs_to_now": peak["prs"],
        "days_to_now": round((t1 - t0).total_seconds() / 86400, 1) if t0 and t1 and t1 >= t0 else None,
        "points": [(p["prs"], p[key]) for p in pts],
    }


def journey_time(text: str | None) -> datetime | None:
    """A journey.json date as an aware time: "2026-11-10 12:10:24 UTC", "2026-11-13 1:17 PM UTC", or US Eastern
    ("2026-11-07 10:32 PM" or "... ET"). None for anything else, so a day count is left out rather than guessed."""
    from zoneinfo import ZoneInfo

    if not text:
        return None
    s = text.strip()
    tz = timezone.utc if s.endswith("UTC") else ZoneInfo("America/New_York")
    s = s.removesuffix("UTC").removesuffix("ET").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %I:%M %p", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=tz)
        except ValueError:
            continue
    return None


def fresh_component(journey: dict[str, Any] | None, trials: dict[str, Any] | None, planned: int) -> dict[str, Any]:
    """Code we had never developed on when we met it: the census rehearsal (L1 and accounted only: no cases) and the
    blind draws (L1 at first contact; L2 where an owner amendment allowed cases, drawn apart, never on the L1 axis).
    Every entry is read from journey.json, so a new draw is a data change, not a code change."""
    out: dict[str, Any] = {"planned": planned, "census": [], "blind": []}
    for e in (journey or {}).get("estates", []):
        if e.get("kind") not in ("census", "blind"):
            continue
        ms = e.get("milestones") or []
        row = {
            "key": e["key"],
            "name": e["name"],
            "basis": e["program_basis"],
            "first_contact": e["first_contact"]["date"],
            "l1": _climb(e.get("series", [])),
            "accounted": _climb(e.get("series", []), "accounted"),
            "l1_milestone": {k: ms[0][k] for k in ("value", "total", "prs", "days")} if ms else None,
            "days": ms[-1].get("days") if ms else None,
        }
        if e["kind"] == "census":
            out["census"].append(row)
            continue
        row["draw"] = e.get("draw")
        row["estate"] = e.get("estate")
        row["l2"] = _climb(e.get("l2_series", []))
        row["first_try"] = _first_try(trials or {}, e.get("trial"))
        out["blind"].append(row)
    out["blind"].sort(key=lambda r: r["draw"] or 0)
    return out


def build(
    reports: dict[str, dict[str, Any]],
    inventories: dict[str, dict[str, Any]],
    spec_data: dict[str, Any],
    spec_rows: list[dict[str, Any]],
    rules: dict[str, Any],
    mutation: dict[str, Any],
    cics_crucible: dict[str, Any],
    estate_crucible: dict[str, Any],
    issues: dict[str, Any] | None,
    commit: str,
    test_estates: dict[str, dict[str, Any]] | None = None,
    ledger: dict[str, dict[str, Any]] | None = None,
    claims: dict[str, list[dict[str, Any]]] | None = None,
    estate_levels_plan: dict[str, Any] | None = None,
    sizes: dict[str, dict[str, Any]] | None = None,
    fresh: dict[str, Any] | None = None,
    jobs: dict[str, list[str]] | None = None,
    s1: dict[str, dict[str, Any]] | None = None,
    s2: dict[str, list[str]] | None = None,
    job_classes: dict[str, dict[str, Any]] | None = None,
    s2_unprovable: dict[str, dict[str, dict[str, str]]] | None = None,
    s2_assumed: dict[str, dict[str, dict[str, Any]]] | None = None,
    open_world_report: dict[str, Any] | None = None,
    s3: dict[str, list[str]] | None = None,
    s4: dict[str, list[str]] | None = None,
    s3_assumed: dict[str, dict[str, dict[str, Any]]] | None = None,
    s4_assumed: dict[str, dict[str, dict[str, Any]]] | None = None,
    s4_one_way: dict[str, list[str]] | None = None,
    s5: dict[str, list[str]] | None = None,
    s5_assumed: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    per, pairs, undated = {}, {}, {}
    for name in sorted(reports):
        progs = reports[name]["programs"]
        per[name] = ladder(progs)
        if inventories.get(name) is None:  # no feature inventory yet: on the ladder, left out of the era table
            undated[name] = len(progs)
            continue
        eras = ((inventories.get(name) or {}).get("eras") or {}).get("programs") or {}
        pairs[name] = [
            (
                str(eras[p["program"]]["era"]) if eras.get(p["program"], {}).get("era") is not None else "none",
                p["level"],
            )
            for p in progs
        ]
    total = sum_ladders(list(per.values()))
    for name, size in (sizes or {}).items():  # recorded from the corpora (estate_size.py); shown, never counted
        if name in per:
            per[name]["size"] = size

    def system_of(
        name: str,
        n: int | None,
        s1_row: dict[str, Any] | None,
        classes: dict[str, Any] | None,
        only: set[str] | None = None,  # a level app's job names (#12901): the estate's records cut to them
    ) -> dict[str, Any]:
        def mine(records: dict[str, Any] | None) -> list[str]:
            return [j for j in (records or {}).get(name) or [] if only is None or j in only]

        def named(records: dict[str, Any] | None) -> dict[str, Any]:
            return {j: v for j, v in ((records or {}).get(name) or {}).items() if only is None or j in only}

        return system_ladder(
            n,
            mine(jobs),
            proven=mine(s2) if s2 is not None and name in s2 else None,
            wired=s1_row.get("wired_jobs") if s1_row is not None else None,
            s1_counts=s1_row.get("counts") if s1_row is not None else None,
            classes=classes,
            wired_keys=s1_row.get("wired_keys") if s1_row is not None else None,
            unprovable=named(s2_unprovable) or None,
            assumed=named(s2_assumed) or None,
            assumed_credit=s2_job_proofs.credited_on_assumption(name, named(s2_assumed)),
            s3_assumed=set(named(s3_assumed)),
            s4_assumed=set(named(s4_assumed)),
            s3=None if s3 is None else mine(s3),
            s4=None if s4 is None else mine(s4),
            s5_assumed=set(named(s5_assumed)),
            s5=None if s5 is None else mine(s5),
        )

    for name, e in per.items():  # #8888: the S ladder beside each estate's L ladder; no size recorded -> not measured
        n_jobs = (e.get("size") or {}).get("jcl_jobs")
        e["system"] = system_of(name, n_jobs, (s1 or {}).get(name), (job_classes or {}).get(name))
        if one_way := (s4_one_way or {}).get(name):
            e["system"]["s4_one_way"] = one_way
    level = s1_wired.LEVEL_ESTATE  # #7065: a development estate, shown in its own row and in no total
    level_row = (s1 or {}).get(level)
    open_world_system = {}  # one row per level app (#12901)
    if level_row:
        split = level_app_records(level_row, (job_classes or {}).get(level) or {})
        for app, (s1_app, class_app, names) in split.items():
            row = system_of(level, s1_app["counts"]["jobs"], s1_app, class_app, only=names)
            if one_way := [j for j in (s4_one_way or {}).get(level) or [] if j in names]:
                row["s4_one_way"] = one_way
            open_world_system[app] = {"system": row}
    if sizes:
        keys = ("program_lines", "copybooks", "copybook_lines", "jcl_members", "jcl_jobs", "jcl_cond_jobs",
                "jcl_checked_jobs")  # fmt: skip
        total["size"] = {k: sum((sizes.get(n) or {}).get(k, 0) for n in per) for k in keys}
    unreachable = ladder_exclusions.summarize({n: reports[n]["programs"] for n in reports})
    if unreachable:  # added only when non-empty; every program stays in the fixed denominator
        total["unreachable"] = unreachable
        total["reachable"] = total["programs"] - unreachable["count"]
    cics = cics_component(spec_data.get("census") or {}, spec_rows)
    return {
        "format": FORMAT,
        "commit": commit,
        "sources": SOURCES,
        "oracle": "GnuCOBOL plus IBM documentation, not z/OS",
        "ladder": {
            "estates": per,
            "total": total,
            "test_estates": {n: ladder(r["programs"]) for n, r in sorted((test_estates or {}).items())},
            "below_l4": below_l4(reports),
            "open_world_system": open_world_system,
        },
        "components": {
            "translator": {"whole": total["translated_whole"], "of": total["programs"]},
            "cics": cics,
            "cobolrt_rules": rules_component(rules),
            "mutation": mutation_component(mutation),
            # the test estates' L5 work is shown apart: it never enters the burned estates' total (#9632)
            "det_mutation": {
                **det_mutation_component(reports, ledger or {}, claims or {}),
                "test_estates": det_mutation_component(test_estates or {}, ledger or {}, claims or {})["estates"],
            },
            "capabilities": capability_ledger.build(rules, cics),
            "crucibles": crucibles_component(
                cics_crucible, estate_crucible, estate_levels_plan, open_world_report, level_systems(open_world_system)
            ),
        },
        "eras": era_table(pairs),
        "eras_undated": undated,  # estate -> programs: no feature inventory, so not in the era table (never "none")
        "issues": issues_component(issues),
        "fresh": fresh or fresh_component(None, None, 0),
    }


@functools.cache
def _issues_once() -> dict[str, Any] | None:
    return load_issues()


def gather() -> dict[str, Any]:
    """The report from the committed artifacts (the estate reports are materialized from `generated` on demand)."""
    import cics_spec_status
    import det_mutation
    import readiness_report

    import estate4_draw

    names = readiness_report.estates()
    bad = burned_estates_ok(names)
    if bad:
        raise RuntimeError(f"evidence reports for estates that are not burned: {bad}")
    # a burned estate with a published report but no feature inventory yet (blind 1, example-health-apis: its upstream
    # repo is gone, so the inventory waits on the pinned clone) is still on the ladder; only its eras are unknown
    names = sorted(set(names) | {d.name for d in readiness_report._reports().iterdir()
                                 if (d / "report.json").is_file() and d.name.lower() in estate4_draw.BURNED_NAMES})  # fmt: skip
    reports = {n: readiness_report._load(readiness_report._reports() / n / "report.json") for n in names}
    inv = {n: readiness_report._load(f) if (f := readiness_report.INVENTORY / f"{n}.json").is_file() else None
           for n in names}  # fmt: skip
    data = cics_spec_status.load_data()
    tests = {
        n: readiness_report._load(f)
        for n in TEST_ESTATES
        if (f := readiness_report._reports() / n / "report.json").is_file()
    }
    # #11407: the Open World level apps, published as one report under cics_census.ESTATE_CRUCIBLE_CORPUS. It is
    # not a burned estate and not a test estate: it is shown per level app, never in either denominator.
    import cics_census

    ow_file = readiness_report._reports() / cics_census.ESTATE_CRUCIBLE_CORPUS / "report.json"
    open_world = readiness_report._load(ow_file) if ow_file.is_file() else None
    return build(
        reports,
        inv,
        data,
        cics_spec_status.rows(data),
        _load(RULES),
        _load(MUTATION),
        _load(CICS_CRUCIBLE),
        _load(ESTATE_CRUCIBLE),
        _issues_once(),
        head_commit(),
        tests,
        det_mutation.load(),
        det_mutation.load_survivors(),
        _load(ESTATE_LEVELS) if ESTATE_LEVELS.is_file() else None,
        estate_size.load(),
        fresh_component(
            _load(JOURNEY) if JOURNEY.is_file() else None,
            _load(TRIALS) if TRIALS.is_file() else None,
            len(_load(CANDIDATES).get("candidates", [])) if CANDIDATES.is_file() else 0,
        ),
        job_cases(),
        s1_wired.load(),
        s2_job_proofs.load(),
        job_class.load(),
        s2_job_proofs.load_unprovable(),
        s2_job_proofs.load_assumed(),
        open_world,
        s3=s3_job_proofs.load(),
        s4=s4_cycle_proofs.load(),
        s3_assumed=s3_job_proofs.load_assumed(),
        s4_assumed=s4_cycle_proofs.load_assumed(),
        s4_one_way=s4_cycle_proofs.load_one_way(),
        s5=s4_cycle_proofs.load_s5(),
        s5_assumed=s4_cycle_proofs.load_s5_assumed(),
    )


# ---- render ---------------------------------------------------------------------------------------------------------


def _frac(c: dict[str, Any] | None, start: bool = False) -> str:
    if not c:
        return "not measured"
    return f"{c['first']} / {c['first_total']}" if start else f"{c['now']} / {c['total']}"


def _system_ladder_lines(estates: dict[str, dict[str, Any]], source: str) -> list[str]:
    """System ladder (S0-S5, #8888) table beside the per-program L0-L5 ladder."""
    rows = [(n, e["system"]) for n, e in estates.items() if e.get("system")]
    level_rows = [n.split("/")[1] for n, _ in rows if n.startswith(f"{s1_wired.LEVEL_ESTATE}/")]
    if not rows:
        return []
    out = [
        "## System ladder (S0-S5)",
        "",
        "Rated per JCL job (a second axis beside L0-L5). **S1 and up are counted over the operating jobs only**: a job",
        "that runs business work or loads data. Build / setup jobs (compile, link, bind, CSD, allocation) and the jobs",
        "the classification rule cannot read (unclassified) are shown in their own columns, never in the S bar",
        "(`tests/tools/job_class.py`, #10208). **The rungs are cumulative** like L0-L5: a job is at S2 only if it is also",
        f"wired at S1 (owner ruling 2026-12-07). Source: {source}.",
        *(
            [
                f"`{s1_wired.LEVEL_ESTATE}` is our own synthetic estate, its level apps {', '.join(level_rows)} only "
                "(#7065): written to be hard, not a customer's, and in no total."
            ]
            if level_rows
            else []
        ),
        "",
        "| Estate | Jobs | Build | Unclassified | Operating (S bar total) | S0 | S1 (wired) | S1 detail, all jobs (no hole / flow) | S2 (chain) | S3 | S4 | S5 (all-Java cycle) |",  # fmt: skip
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    ahead: list[str] = []
    blocked: list[str] = []
    assumed: list[str] = []
    for name, sy in rows:
        if sy.get("jobs") is None:
            out.append(f"| `{name}` | not measured | - | - | - | - | not measured | - | not measured "
                       "| not measured | not measured | not measured |")  # fmt: skip
            continue
        lv = sy["levels"]
        # an assumed job is shown apart from the proven count at its rung, and taken out of the S1 cell only here
        s1 = "not measured" if lv.get("S1") is None else str(lv["S1"] - (sy.get("assumed_from_s1") or 0))
        s2, s3, s4, s5 = (
            "not measured" if lv.get(r) is None else str(lv[r]) + (f" + {n} assumed" if n else "")
            for r, n in ((r, sy.get(f"{r.lower()}_assumed")) for r in ("S2", "S3", "S4", "S5"))
        )
        sc = sy.get("s1_counts") or {}
        if sc:
            detail = f"{sc['no_hole']}/{sc['tested']} no hole, {sc['flow_matches']}/{sc['tested']} flow"
        else:
            detail = "not measured"
        cl = sy.get("classes") or {}
        build = cl.get("build", "not measured") if cl else "not measured"
        uncl = cl.get("unclassified", "not measured") if cl else "not measured"
        op = sy["of"] if sy.get("denominator") == "operating" else f"not classified (all {sy['jobs']} jobs)"
        out.append(f"| `{name}` | {sy['jobs']} | {build} | {uncl} | {op} | {lv['S0']} | {s1} | {detail} | {s2} "
                   f"| {s3} | {s4} | {s5} |")  # fmt: skip
        ahead += [f"`{name}` {job}" for job in sy.get("s2_without_s1") or []]
        blocked += [
            f"`{name}` {job} (`{why['program']}`: {s2_job_proofs.KIND_LABEL[why['kind']]}, {why['issue']})"
            for job, why in (sy.get("unprovable") or {}).items()
        ]
        assumed += [
            f"`{name}` {job} (register {why['register']}, {why['issue']}"
            + (
                ", counted apart as assumed)"
                if s2_job_proofs.credited_on_assumption(name.split("/")[0], {job: why})
                else ")"
            )
            for job, why in (sy.get("assumed") or {}).items()
        ]
    if ahead:
        out += ["", "Job cases that pass on a job not yet wired at S1 (counted below S2 until it is): "
                + ", ".join(ahead) + "."]  # fmt: skip
    if blocked:
        out += ["", "Operating jobs no job case can prove, because a step runs an excluded program or one whose "
                "output layout is unpublished (still counted in the bar): " + "; ".join(blocked) + "."]  # fmt: skip
    if one_way := [f"`{name}` {', '.join(sy['s4_one_way'])}" for name, sy in rows if sy.get("s4_one_way")]:
        out += ["", "S4 and S5 one-way (owner ruling 2026-12-24): the estate ships no batch job that reads what an online program "
                "wrote, so these jobs' data was followed from batch to an online task and not back: "
                + "; ".join(one_way) + "."]  # fmt: skip
    if assumed:
        out += ["", "Operating jobs with a job case that runs only on an assumption (never in the count of any S level itself, still "
                "counted in the bar): " + "; ".join(assumed) + "."]  # fmt: skip
    out.append("")
    return out


def _fresh_lines(fr: dict[str, Any], source: str) -> list[str]:
    """Code we had never seen: first contact, then the climb in trial PRs. Never in the burned denominator."""
    if not (fr.get("census") or fr.get("blind")):
        return []
    out = [
        "",
        "Code we had never seen when we met it, never in the denominator above. L1 is measured from first contact; L2",
        "only where an owner amendment allowed cases after it. The two are never one number. "
        f"Blind draws: {len(fr['blind'])} of {fr['planned']} made. Source: {source}.",
        "",
        "First try: the det port's first attempt at the frozen engine executed equal to the oracle on every scenario, of",
        "the programs counted (trial.py); later engine fixes are counted apart and never as first try.",
        "",
        "| Estate | Programs | L1 at first contact | L1 now | Accounted | L2 now (trial PRs to reach it) | First try |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in [*fr["census"], *fr["blind"]]:
        ft = r.get("first_try")
        l2 = r.get("l2")
        out.append(
            f"| {r['name']} | {r['basis']} | {_frac(r['l1'], start=True)} | {_frac(r['l1'])} | {_frac(r['accounted'])}"
            + (f" | {_frac(l2)} ({l2['prs_to_now']})" if l2 else " | no cases (rule 2)")
            + (f" | {ft['proven_first']} / {ft['judged']} ({pct_text(ft['proven_first'], ft['judged'])}), "
               f"{ft['proven_final']} equal after engine fixes, engine {ft['engine']}" if ft else " | not measured")
            + " |"
        )  # fmt: skip
    return out


def _test_estate_lines(estates: dict[str, dict[str, Any]]) -> list[str]:
    """The test estates' levels, apart from the ladder: built to be hard, so never in its fixed denominator."""
    if not estates:
        return []
    out = ["Test estates, written to break the translator and so never in the denominator above:", ""]
    out += ["| Test estate | Programs | L0 | L1 | L2 | L3 | L4 | L5 | L6 |", "|---|---|---|---|---|---|---|---|---|"]
    for name, r in estates.items():
        out.append(f"| `{name}` | {r['programs']} | " + " | ".join(str(r["levels"][x]) for x in LEVELS) + " |")
    return [*out, ""]


def _open_world_lines(cc: dict[str, Any]) -> list[str]:
    """#11407: the Open World level apps, L1-L4 development estates. Each row is the app's measured ladder; an app
    whose evidence report is not published yet says so rather than showing its hand-kept translate-only numbers as
    though they were a ladder."""
    levels = [lv for lv in (cc.get("levels") or []) if lv.get("ladder") or lv.get("programs")]
    if not levels:
        return []
    cap = (cc.get("level_cap") or {}).get("level")
    top = LEVELS.index(cap) if cap in LEVELS else len(LEVELS) - 1
    out = [
        "Open World level apps of estate-crucible: development estates for the L1-L4 ladder only "
        + (f"(capped at {cap}: " if cap else "(")
        + "no det mutation, no L5; owner 2026-12-18, #11407). Written before translator support, so most programs "
        "still have holes; never in the denominator above.",
        "",
        "| Open World level | App | Programs | L0 | L1 | L2 | L3 | L4 | L5 | L6 | Whole |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for lv in levels:
        r = lv.get("ladder")
        if not r:
            out.append(f"| {lv['name']} | `{lv['app']}` | {lv['programs']} |" + " not surveyed yet |" * 7)
            continue
        cells = " | ".join("n/a" if i > top else str(r["levels"][x]) for i, x in enumerate(LEVELS))
        out.append(f"| {lv['name']} | `{lv['app']}` | {r['programs']} | {cells} | {r['translated_whole']} |")
    return [*out, ""]


def _det_mutation_lines(dm: dict[str, Any]) -> list[str]:
    def line(name: str, r: dict[str, Any]) -> str:
        raw = f"{r['raw_pct']}% ({r['caught']} of {r['caught'] + r['survived']})" if r["measured"] else "not measured"
        sample = f"{r['sampled_pct']}% ({r['sampled']} of {r['mutants']})" if r["mutants"] else "not measured"
        return (
            f"| {name} | {r['programs']} | {r['measured']} | {r['l5']} | {r['old_rule']} | {r['l6']} | {r['ready']} | {raw} | {sample} "
            f"| {r['equivalent']} | {r['unreachable']} |"
        )

    return [
        *(line(f"`{n}`", r) for n, r in dm["estates"].items()),
        line("**Total**", dm["total"]),
        *(line(f"`{n}` (test estate, not in the total)", r) for n, r in dm.get("test_estates", {}).items()),
    ]


def _capability_lines(cap: dict[str, Any]) -> list[str]:
    out = []
    for r in cap["rows"]:
        count = f"{r['done']} of {r['of']} {r['unit']}" if r["of"] else "no denominator"
        note = f" ({r['note']})" if r["note"] else ""
        label = capability_ledger.STATE_LABEL[r["state"]]
        out.append(f"| {r['group']} | {r['name']} | {label} | {count} | {r['have']}{note} |")
    return out


def render(rep: dict[str, Any]) -> str:
    lad, comp = rep["ladder"], rep["components"]
    t = lad["total"]
    out = [
        "# Progress",
        "",
        f"Generated from main at `{rep['commit']}` by `tests/tools/progress_report.py` (#5280); do not edit. Every",
        "denominator is fixed and every number names its source below. A level is an evidence level, never a bare",
        f"claim of correctness: the oracle is {rep['oracle']}.",
        "",
        "## 1. Burned-estate ladder",
        "",
        f"Fixed denominator: the {t['programs']} programs of the {len(lad['estates'])} burned estates. "
        f"Source: {rep['sources']['ladder']}.",
        "",
        "| Estate | Programs | L0 | L1 | L2 | L3 | L4 | L5 | L6 | L2+ | L4+ | L5+ |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    if "reachable" in t:
        u = t["unreachable"]
        parts = " - ".join(str(u["kinds"][k]["count"]) for k in u["kinds"])
        out[-2:-2] = [
            f"Reachable denominator: {t['reachable']} programs ({t['programs']} - {parts}). These programs stay in "
            "the fixed denominator and in the table; each is reported apart because its blocker is not a translator gap.",
            "",
            "| Not reachable for a non-translator reason | Programs | Issue | Reason |",
            "|---|---|---|---|",
            *(
                f"| {ladder_exclusions.KIND_LABEL[k]} | {v['count']}: "
                + ", ".join(f"`{n}`" for n in v["programs"])
                + f" | {', '.join(v['issues'])} | {'; '.join(v['reasons'])} |"
                for k, v in u["kinds"].items()
            ),
            *(
                ["", f"Entries that no longer hold (the program is above L0): {', '.join(u['stale'])}."]
                if u.get("stale")
                else []
            ),
            "",
        ]
    rows = [*lad["estates"].items(), ("Total", t)]
    for name, r in rows:
        lv = r["levels"]
        label = f"**{name}**" if name == "Total" else f"`{name}`"
        out.append(
            f"| {label} | {r['programs']} | " + " | ".join(str(lv[x]) for x in LEVELS)
            + f" | {r['l2_plus']} ({pct_text(r['l2_plus'], r['programs'])})"
            + f" | {r['l4_plus']} ({pct_text(r['l4_plus'], r['programs'])}) | {r['l5']} |"
        )  # fmt: skip
    c = comp["cics"]
    ru = comp["cobolrt_rules"]
    mu = comp["mutation"]
    cc = comp["crucibles"]
    st = ru["status"]
    out += [
        "",
        "L0 inventoried, L1 translated whole, L2 executed equal, L3 every paragraph, L4 every net branch, L5 every",
        "surviving mutant of a sample accounted for, L6 the same with every mutant run (`definition_of_done.md`).",
        "",
        *_test_estate_lines(lad["test_estates"]),
        *_open_world_lines(rep["components"]["crucibles"]["estate_crucible"]),
        *_system_ladder_lines(
            {
                **lad["estates"],
                **{f"{s1_wired.LEVEL_ESTATE}/{app}": row for app, row in (lad.get("open_world_system") or {}).items()},
            },
            rep["sources"].get("system", ""),
        ),
        *_fresh_lines(rep.get("fresh") or {}, rep["sources"].get("fresh", "")),
        "## L5: what it rests on",
        "",
        "L5 has no score bar: it needs every surviving mutant of the det port's sample accounted for, on current inputs.",
        "*Ready* passes on its last measurement and waits for a refresh, so it is not L5. *Raw* is mutants caught of those",
        "judged; *sample* is mutants judged of those the program has. Claims are the reviewed survivor statements. *L5+* counts",
        "L6 too. *Old rule* is an L5 from the older, flat sample: it waits for one that takes 10% of every method (evidence",
        "policy section 14).",
        "",
        "| Estate | Programs | Measured | L5+ | Old rule | L6 | Ready | Raw caught | Sample | Equivalent | Unreachable |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
        *_det_mutation_lines(comp["det_mutation"]),
        "",
        "## Capability ledger",
        "",
        "Counted from the code by `capability_ledger.py`. A blank denominator means no honest list exists to count against.",
        "*Match* means IBM's documentation.",
        "",
        "| Group | Capability | State | Count | What exists |",
        "|---|---|---|---|---|",
        *_capability_lines(comp["capabilities"]),
        "",
        f"z/OS: {comp['capabilities']['zos']['measured']} of {comp['capabilities']['zos']['of']} rules measured. "
        "Register of named limits: "
        f"{comp['capabilities']['register']['entries']} entries, {comp['capabilities']['register']['refused']} refuse by name.",
        "",
        "## 2. Components",
        "",
        "| Component | Measure | Denominator | Source |",
        "|---|---|---|---|",
        f"| Translator | {comp['translator']['whole']} programs translated whole | {comp['translator']['of']} burned programs | {rep['sources']['ladder']} |",
        f"| CICS commands | {c['modelled_both_runtimes']} modelled on both runtimes | {c['burned_commands']} commands a burned program uses ({c['unlisted_or_unparsed']} unlisted or unparsed forms, counted as not modelled) | {rep['sources']['cics']} |",
        f"| COBOL runtime rules | {st['MATCHED']} MATCHED, {st['DIFFERS']} DIFFERS, {st['ASSUMED']} ASSUMED, {st['REFUSED']} REFUSED; {ru['measured_on_zos']} measured on z/OS | {ru['rules']} rules | {rep['sources']['rules']} |",
        f"| Mutation, hand ports (not the translator) | {mu['killed']} killed = {pct_text(mu['killed'], mu['adjusted_total'])} adjusted ({pct_text(mu['killed'], mu['raw_total'])} raw) | {mu['adjusted_total']} adjusted, {mu['raw_total']} raw mutants over {mu['ports']} ports | {rep['sources']['mutation']} |",
        f"| CICS crucible | {cc['cics_crucible']['programs']} programs, {cc['cics_crucible']['scenarios']} scenarios | pinned at `{cc['cics_crucible']['ref']}` | tests/cics_crucible/coverage.json |",
        f"| Estate crucible | {cc['estate_crucible']['pass']} of {cc['estate_crucible']['horrors']} horrors pass | pinned at `{cc['estate_crucible']['ref']}` | tests/estate_crucible/baseline.json |",
        "",
        f"CICS commands not modelled on both runtimes: {', '.join(f'`{k}`' for k in c['not_modelled_commands']) or 'none'}.",
        "",
        "Frontier context, not the denominator above: the whole CICS spec has "
        f"{c['spec']['entries']} entries, {c['spec']['full']} full, {c['spec']['engine_only']} engine-only and "
        f"{c['spec']['name_only']} refused by name.",
        "",
        "## 3. Eras",
        "",
        f"Source: {rep['sources']['eras']}. Programs per era, with how many are at L2+ and L4+.",
        "",
        "| Era | Programs | L2+ | L4+ |",
        "|---|---|---|---|",
    ]
    for e in ERAS:
        r = rep["eras"][e]
        out.append(f"| {'untagged' if e == 'none' else e} | {r['programs']} | {r['l2_plus']} | {r['l4_plus']} |")
    out += ["", "## 4. Core burn-down", ""]
    i = rep["issues"]
    if not i["measured"]:
        out += [i["note"] + ".", "", "## 5. Gap Atlas", "", i["note"] + "."]
    else:
        cm, w = i["core_milestone"], i["core_last_window"]
        out += [
            f"Source: {rep['sources']['issues']}, as of {i['as_of']}.",
            "",
            f"- `scope:core`: {i['core']['open']} open, {i['core']['closed']} closed.",
            f"- Milestone {cm['number']}: {cm['open']} open, {cm['closed']} closed.",
            f"- Last {i['window_days']} days: {w['opened']} opened, {w['closed']} closed, net {w['net_closed']:+d} closed.",
            f"- ETA (open / net closure rate): **{i['eta']}**.",
            "",
            "## 5. Gap Atlas",
            "",
            "Frontier issues are discoveries, not debt: the sweeps keep finding siblings, and each one is a new entry.",
            "",
            f"- `scope:frontier`: {i['frontier']['found_last_window']} found in the last {i['window_days']} days, "
            f"{i['frontier']['total']} in total ({i['frontier']['open']} open, {i['frontier']['closed']} closed).",
            f"- Milestone {i['frontier_milestone']['number']} (Gap Atlas): {i['frontier_milestone']['total']} issues.",
            f"- `scope:sweep`: {i['sweep']['open']} open, {i['sweep']['closed']} closed.",
            f"- `scope:infra`: {i['infra']['open']} open, {i['infra']['closed']} closed.",
        ]
    return "\n".join(out) + "\n"


def render_json(rep: dict[str, Any]) -> str:
    return json.dumps(rep, indent=1, sort_keys=True) + "\n"


def render_page() -> str:
    return render(gather())


def render_json_page() -> str:
    return render_json(gather())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", nargs="?", choices=["render", "fetch"], default="render")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--cache", type=Path, default=ISSUES_CACHE)
    args = ap.parse_args(argv)
    if args.cmd == "fetch":
        args.cache.write_text(json.dumps(fetch_issues(), indent=1) + "\n", encoding="utf-8")
        print(f"wrote {args.cache}")
        return 0
    rep = gather()
    text = render_json(rep) if args.json else render(rep)
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
