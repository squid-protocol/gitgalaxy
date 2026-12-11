#!/usr/bin/env python3
"""Run the CICS-to-Java pipeline once on a real estate and record what each stage made and how long it took.

The data half of `translation_flow_explainer.py` (the film). Every stage is the repository's own tool, run here with
the equivalence cache off so each time is a real time:

  1. scan      -- the GitGalaxy engine on the estate (scan_flow_explainer's run_scan / load: files per language)
  2. facts     -- cobol-refractor --scan: the clean room of verified facts (java_target_matrix.refactor)
  3. skeleton  -- cobol-to-java: the Spring Boot project, tickets and worklist (java_target_matrix.generate, h2)
  4. det       -- tests/tools/det_port.py run CASE...: each program translated by rule (no model) and proved by the
                  equivalence harness (the COBOL under GnuCOBOL with the CICS / Db2 / LE models, the Java on the JVM)
  5. mutation  -- the case's committed det-mutation ledger (tests/equivalence/det_mutation/CASE.json): mutants of
                  the det port, re-proved; the survivors reviewed (L5's loop). Read, not run, and not timed: the
                  loop's length is set by how many mutants are sampled, so it is no cost of the pipeline.
  6. model     -- one recorded run of a model rewriting the det port into plain Java under the same harness
                  (experiment #10920; read from its results TSV and result.json, not re-run: it costs tokens).

    GITGALAXY_MAINFRAME_CORPORA=<corpora> python scripts/media/translation_flow_collect.py --work DIR \\
        --model-tsv <exp-10920>/round2-results.tsv --model-run <exp-10920>/runs/r2-SC-carddemo-readacct

Writes DIR/timeline.json. Needs Docker (the GnuCOBOL oracle image) and a JDK, as det_port.py does.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import pathlib
import re
import shutil
import sqlite3
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TOOLS = ROOT / "tests" / "tools"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(ROOT))

CORPUS = "aws-mainframe-modernization-carddemo"


def now() -> float:
    return time.time()


def count_files(root: pathlib.Path, pattern: str) -> int:
    return sum(1 for p in root.rglob(pattern) if p.is_file())


def ext_of(name: str) -> str:
    """'.cbl' for COBIL00C.cbl; '' for a name with no extension (a dotfile counts as none)."""
    stem, dot, ext = name.rpartition(".")
    return f".{ext.lower()}" if dot and stem else ""


def port_lines(work: pathlib.Path) -> dict:
    """Lines of the ports' service Java, and how many are comments: the det translator writes each COBOL statement
    as a comment above its Java and each paragraph's name as the method's Javadoc."""
    total = comments = 0
    for f in work.glob("*/port/service/*.java"):
        for line in f.open(encoding="utf-8", errors="replace"):
            total += 1
            comments += line.lstrip().startswith(("//", "/*", "*"))
    return {"service_java_lines": total, "comment_lines": comments}


def ladder(work: pathlib.Path, rows: list[dict]) -> None:
    """Each case's evidence level L1-L4 from this run's own proof, written into its row:
    L1 translated whole (no hole), L2 equal on every scenario, L3 every live paragraph run, L4 every branch outcome
    run -- both net of the case's reviewed infeasible outcomes (tests/equivalence/infeasible_outcomes/, taken out by
    infeasible_outcomes.adjust, as proof_blockers does). Also the proof units the case ran (scenarios, runs or calls)."""
    import infeasible_outcomes as io

    stated = io.load()
    summary = {x["case"]: x for x in json.loads((work / "summary.json").read_text(encoding="utf-8"))}
    for r in rows:
        proof = work / r["case"] / "proof"
        cov_file = next((f for f in (proof / "coverage.json", proof / "cobol" / "coverage.json") if f.is_file()), None)
        if cov_file is None:
            raise SystemExit(f"{r['case']}: the proof wrote no coverage.json")
        cov = json.loads(cov_file.read_text(encoding="utf-8"))
        par, br = cov["paragraphs"], cov["branches"]
        uncovered = [*br["uncovered"], *(io.PARAGRAPH_MARK + (u if isinstance(u, str) else u.get("name", ""))
                                         for u in par["uncovered"])]  # fmt: skip
        raw = (par["covered"], par["live"], br["covered"], br["total"])
        net, taken, reached = io.adjust(r["case"], raw, uncovered, stated)
        md = proof / "report.md"
        m = re.search(r"proven on ([\d,]+) (\w+)", md.read_text(encoding="utf-8")) if md.is_file() else None
        if m:
            units = int(m.group(1).replace(",", ""))
        else:  # a CALL case counts its calls
            outs = json.loads((proof / "report.json").read_text(encoding="utf-8"))["outputs"]
            units = sum(int(v.get("records", 0)) for v in outs.values() if isinstance(v, dict))
        level = 1 if r["statements"] == r["translated_statements"] and not r["holes"] else 0
        level = 2 if level == 1 and r["proved"] else level
        level = 3 if level == 2 and net[0] >= net[1] else level
        level = 4 if level == 3 and net[2] >= net[3] else level
        case = json.loads((ROOT / "tests" / "equivalence" / r["case"] / "case.json").read_text(encoding="utf-8"))
        r.update(program=summary[r["case"]].get("program"), program_source=case["program_source"], level=level, units=units,
                 paragraphs=[net[0], net[1]], branches=[net[2], net[3]], infeasible=len(taken), refuted=reached)  # fmt: skip


def estate_programs(work: pathlib.Path) -> dict:
    """The estate's COBOL programs (the .cbl files the scan read), and for each one no case runs, the port blocker
    the repo records for it (tests/cobol_mainframe/port_blockers.json)."""
    db = sqlite3.connect(f"file:{next((work / 'scan').glob('*_galaxy_master.db'))}?mode=ro", uri=True)
    names = sorted({pathlib.PurePosixPath(n).stem.upper() for (n,) in db.execute("SELECT file_name FROM file_data")
                    if ext_of(n) == ".cbl"})  # fmt: skip
    db.close()
    blockers = json.loads((ROOT / "tests" / "cobol_mainframe" / "port_blockers.json").read_text(encoding="utf-8"))
    return {"estate_programs": names, "blockers": [
        {k: b.get(k) for k in ("id", "programs", "issue", "summary")}
        for b in blockers["blockers"] if b.get("estate") == CORPUS and not b.get("fixed_by")]}  # fmt: skip


def skeleton_facts(project: pathlib.Path) -> dict:
    """What cobol-to-java wrote, counted from the project on disk."""
    java = [p for p in project.rglob("*.java") if p.is_file()]
    tickets = sorted(p.name for p in project.rglob("*_port_ticket.md"))
    worklist = next(project.rglob("migration_worklist.md"), None)
    items = 0
    if worklist:
        items = sum(1 for line in worklist.read_text(encoding="utf-8").splitlines() if line.lstrip().startswith("- "))
    trace = next(project.rglob("traceability.json"), None)
    return {
        "java_files": len(java),
        "controllers": sum(1 for p in java if p.name.endswith("Controller.java")),
        "repositories": sum(1 for p in java if p.name.endswith("Repository.java")),
        "tickets": len(tickets),
        "worklist_items": items,
        "traceability": trace is not None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=pathlib.Path, required=True)
    ap.add_argument("--cases", nargs="*", help="default: every CardDemo equivalence case")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument(
        "--mutate", default="carddemo-readacct", help="the case whose det port goes round the mutation loop"
    )
    ap.add_argument("--model-tsv", type=pathlib.Path, required=True)
    ap.add_argument("--model-run", type=pathlib.Path, required=True)
    ap.add_argument("--java-home", type=pathlib.Path, help="the JDK the Java side builds with (exported as JAVA_HOME)")
    ap.add_argument("--skip", nargs="*", default=[], help="stages to reuse from an earlier timeline.json in --work")
    args = ap.parse_args()

    os.environ["GITGALAXY_EQUIV_CACHE"] = "off"  # every stage really runs
    if args.java_home:  # a JDK, not a JRE: Maven on a JRE fails with "release version 17 not supported"
        os.environ["JAVA_HOME"] = str(args.java_home)
        os.environ["PATH"] = f"{args.java_home}/bin:{os.environ['PATH']}"
    corpora = pathlib.Path(os.environ["GITGALAXY_MAINFRAME_CORPORA"])
    corpus = corpora / CORPUS
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    tl_path = work / "timeline.json"
    old = json.loads(tl_path.read_text(encoding="utf-8")) if tl_path.is_file() else {}
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    pin = subprocess.run(["git", "rev-parse", "HEAD"], cwd=corpus, capture_output=True, text=True).stdout.strip()
    tl = {"estate": CORPUS, "estate_commit": pin, "engine_commit": commit,
          "date": dt.date.today().isoformat(), "stages": {}}  # fmt: skip

    def save() -> None:
        tl_path.write_text(json.dumps(tl, indent=1) + "\n", encoding="utf-8")

    def reuse(key: str) -> bool:
        if key in args.skip and key in old.get("stages", {}):
            tl["stages"][key] = old["stages"][key]
            return True
        return False

    # 1. scan --------------------------------------------------------------------------------------------------------
    if not reuse("scan"):
        import scan_flow_explainer as sf

        t0 = now()
        out, log = sf.run_scan(corpus)
        t1 = now()
        d = sf.load(out, log)
        shutil.rmtree(work / "scan", ignore_errors=True)
        shutil.copytree(out, work / "scan")
        (work / "scan.log").write_text(log, encoding="utf-8")
        db = sqlite3.connect(f"file:{next((work / 'scan').glob('*_galaxy_master.db'))}?mode=ro", uri=True)
        kinds: dict[tuple[str, str], int] = {}
        for lang, name in db.execute("SELECT language, file_name FROM file_data"):
            key = (lang, ext_of(name))
            kinds[key] = kinds.get(key, 0) + 1
        left: dict[str, int] = {}
        for (path,) in db.execute("SELECT file_path FROM excluded_artifacts"):
            e = ext_of(pathlib.PurePosixPath(path).name)
            left[e] = left.get(e, 0) + 1
        db.close()
        tl["stages"]["scan"] = {
            "seconds": round(t1 - t0, 1),
            "engine_seconds": d["seconds"],
            "total": d["total"],
            "read": d["read"],
            "loc": d["loc"],
            "langs": d["langs"],
            "left_out": d["gates"],
            "families": d["families"],
            "reports": [r["what"] for r in d["reports"]],
            "kinds": [{"lang": k[0], "ext": k[1], "files": n} for k, n in sorted(kinds.items(), key=lambda x: -x[1])],
            "left_ext": dict(sorted(left.items(), key=lambda x: -x[1])),
        }
        save()
        print(f"scan: {d['read']}/{d['total']} files, {len(d['langs'])} languages, {t1 - t0:.1f}s", flush=True)

    # 2-3. facts and skeleton ----------------------------------------------------------------------------------------
    import java_target_matrix as jtm

    est = work / "estate"
    if not (reuse("facts") and reuse("skeleton")):
        shutil.rmtree(est, ignore_errors=True)
        est.mkdir(parents=True)
        t0 = now()
        clean = jtm.refactor(corpus, est, scan=True)
        t1 = now()
        project = jtm.generate(clean, "h2", jtm.MATRIX["h2"], est)
        t2 = now()
        (est / "project.txt").write_text(str(project) + "\n", encoding="utf-8")  # det_port.estate() reuses it
        tl["stages"]["facts"] = {"seconds": round(t1 - t0, 1), "clean_files": count_files(clean, "*")}
        tl["stages"]["skeleton"] = {"seconds": round(t2 - t1, 1), **skeleton_facts(project)}
        save()
        print(f"facts {t1 - t0:.1f}s, skeleton {t2 - t1:.1f}s: {tl['stages']['skeleton']}", flush=True)

    # 4. det translate + prove ---------------------------------------------------------------------------------------
    if not reuse("det"):
        cases = args.cases or sorted(
            p.parent.name for p in (ROOT / "tests" / "equivalence").glob("carddemo-*/case.json")
        )
        t0 = now()
        p = subprocess.run(
            [sys.executable, str(TOOLS / "det_port.py"), "run", *cases, "--work", str(work), "--jobs", str(args.jobs)],
            cwd=ROOT, capture_output=True, text=True,
        )  # fmt: skip
        t1 = now()
        (work / "det.log").write_text(p.stdout + p.stderr, encoding="utf-8")
        summary = json.loads((work / "summary.json").read_text(encoding="utf-8"))
        rows = []
        for x in summary:
            rows.append({k: x.get(k) for k in ("case", "statements", "translated_statements", "holes", "proved",
                                                "java_failed", "translate_seconds", "proof_seconds", "skipped")})  # fmt: skip
            proof = work / x["case"] / "proof"
            rep = next(proof.rglob("report.json"), None) if proof.is_dir() else None
            if rep:
                rows[-1]["report"] = str(rep.relative_to(work))
                rows[-1]["proof_done_at"] = round(rep.stat().st_mtime - t0, 1)  # on this stage's clock
        ladder(work, rows)
        tl["stages"]["det"] = {**estate_programs(work),"seconds": round(t1 - t0, 1), "exit": p.returncode, "jobs": args.jobs, "cases": rows,
                               **port_lines(work)}  # fmt: skip
        save()
        print(f"det: {len(rows)} cases in {t1 - t0:.1f}s, exit {p.returncode}", flush=True)

    if (
        "program_source" not in tl["stages"]["det"]["cases"][0] or "estate_programs" not in tl["stages"]["det"]
    ):  # (a det stage reused from before the ladder existed)
        ladder(work, tl["stages"]["det"]["cases"])
        tl["stages"]["det"].update(estate_programs(work))
        save()
    if "comment_lines" not in tl["stages"]["det"]:  # (a det stage reused from before the count existed)
        tl["stages"]["det"].update(port_lines(work))
        save()

    # 5. mutation loop: the committed ledger, not timed -- its length is a choice (how many mutants are sampled
    #    to re-sensitize the harness), not a cost of the pipeline, so the film shows it off the clock
    ledger = ROOT / "tests" / "equivalence" / "det_mutation" / f"{args.mutate}.json"
    entry = json.loads(ledger.read_text(encoding="utf-8"))["entry"]
    accounted = ROOT / "tests" / "equivalence" / "det_mutation_survivors" / f"{args.mutate}.json"
    tl["stages"]["mutation"] = {
        "case": args.mutate,
        "ledger": str(ledger.relative_to(ROOT)),
        "ledger_date": entry.get("date"),
        "mode": entry.get("mode"),
        "mutants": entry.get("mutants"),
        "chosen": entry.get("chosen"),
        "counts": entry.get("counts"),
        "coverage": entry.get("coverage"),
        "survivor_verdicts": accounted.is_file(),
    }
    save()
    print(f"mutation (ledger): {tl['stages']['mutation']}", flush=True)

    # 6. model rewrite (recorded) -----------------------------------------------------------------------------------
    run_id = args.model_run.name
    row = next(r for r in csv.DictReader(args.model_tsv.open(encoding="utf-8"), delimiter="\t") if r["run"] == run_id)
    res = json.loads((args.model_run / "result.json").read_text(encoding="utf-8"))
    tl["stages"]["model"] = {
        "run": run_id,
        "issue": "#10920",
        "model": row["model"],
        "arm": row["arm"],
        "seconds": round(float(row["minutes"]) * 60, 1),
        "tokens": int(row["tokens"]),
        "proved": res["proved"],
        "first_try": res["first_try"],
        "scenarios": res["scenarios"],
        "files_written": len(res["files_written"]),
        "recorded": dt.date.fromtimestamp((args.model_run / "result.json").stat().st_mtime).isoformat(),
    }
    save()
    print(f"model: {tl['stages']['model']}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
