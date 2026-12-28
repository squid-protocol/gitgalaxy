#!/usr/bin/env python3
"""#4890: how many forged IDCAMS / sort / IEBGENER steps of the burned estates are still refused, per program and reason.

The utility runtime's remaining slices (the frontier lines of #4890) were unranked because nobody had counted what the
forge still refuses. This scans each burned estate's JCL and PROC members (`gitgalaxy scan --db-only`, as
`cobol_to_java_controller` does), plans every job with the real `BatchForge`, and reads back, for each step that runs
IDCAMS, IEBGENER / ICEGENER or a sort program, whether the forge lowers or models it or refuses it, and the reason it
names. Nothing here decides a reason: it is the forge's own text, with job-specific names / numbers folded away so
equal reasons count together. Only burned estates (`estate4_draw.BURNED_NAMES`) are read.

    python tests/tools/forged_utility_refusals.py CORPORA --work DIR            # print the table
    python tests/tools/forged_utility_refusals.py CORPORA --work DIR --write    # rewrite the committed page

The page is `docs/language_status/forged_utility_refusals.md`; this tool's test re-measures it wherever the corpora are
present. `CONTROL_MEMBERS` is also what `s1_wired.py` hands the forge (#10495).
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(REPO))  # before any gitgalaxy import: a shared venv may install another checkout
sys.path.insert(0, str(TOOLS))

PAGE = REPO / "docs" / "language_status" / "forged_utility_refusals.md"
JCL_EXT = {".jcl", ".proc", ".prc"}
COBOL_EXT = {".cbl", ".cob", ".cobol"}  # the programs the jobs run: their FDs state a dataset's record length (#4890)
# estate directory (under the corpora root) -> short name; the estates that carry JCL (the others have none to count)
ESTATES = {
    "aws-mainframe-modernization-carddemo": "CardDemo",
    "cics-banking-sample-application-cbsa": "CBSA",
    "cics-genapp": "GenApp",
    "zecs": "zECS",
    "dbb-mortgage-application": "DBB MortgageApplication",
    "example-health-apis": "example-health-apis",
}
# a control-statement library the estate ships (the forge's `control_members`, as the CardDemo job case states it)
CONTROL_MEMBERS = {"aws-mainframe-modernization-carddemo": {"AWS.M2.CARDDEMO.CNTL(REPROCT)": "app/ctl/REPROCT.ctl"}}
RUNS = "runs (lowered or modelled)"


def fold(reason: str) -> str:
    """The reason with job-specific names folded away: quoted text, hex, numbers and DD / dataset names after a keyword."""
    r = re.sub(r"'[^']*'|\"[^\"]*\"", "'X'", reason)
    r = re.sub(r"\bsymbol &[A-Z0-9@#$]+ unsubstituted in [A-Z0-9@#$.]+", "symbol &X unsubstituted in STEP", r)
    r = re.sub(r"\b(DD|member|program|PGM)\s+[A-Z0-9@#$.&*]+", r"\1 X", r)
    r = re.sub(r"\b0x[0-9A-Fa-f]+\b|\b\d+\b", "N", r)
    return re.sub(r"\s+", " ", r).strip()[:200]


def outcome(step: Any) -> str:
    """RUNS, or the forge's reason for the step, in the order the forge gates a step."""
    for attr in ("job_refused", "call_refused", "refused", "concat_refused", "symbol_refused"):
        if why := getattr(step, attr, None):
            return fold(str(why))
    return RUNS


def utilities() -> frozenset[str]:
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import COPY, IDCAMS, SORTS

    return frozenset(COPY | IDCAMS | SORTS)


def stage(corpus: Path, work: Path) -> Path:
    """The estate's JCL and PROC members, and its COBOL programs (their FDs are read for a SORT's record length),
    copied under `work/estate`, paths kept (a PROC is told from a job by its path)."""
    est = work / "estate"
    for p in sorted(corpus.rglob("*")):
        if p.is_file() and p.suffix.lower() in JCL_EXT | COBOL_EXT:
            dst = est / p.relative_to(corpus)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, dst)
    return est


def measure_estate(corpus: Path, work: Path, members: dict[str, str] | None = None) -> list[tuple[str, str, str]]:
    """`[(program, outcome, "JOB.STEP")]` for every utility step the forge plans for the estate at `corpus`."""
    from gitgalaxy.tools.cobol_to_cobol.galaxy_ir import load_galaxy_ir, scan_to_db
    from gitgalaxy.tools.cobol_to_cobol.skeleton_export import SkeletonExporter
    from gitgalaxy.tools.cobol_to_java.cobol_to_java_batch_forge import BatchForge
    from gitgalaxy.tools.cobol_to_java.java_target import load_target

    est = stage(corpus, work)
    if not any(est.rglob("*")):
        return []
    ir = load_galaxy_ir(scan_to_db(est, work / "scan"))
    ir.source_root = est  # #12139: an INCLUDE group's member text is read from the tree
    steps = ir.job_steps()
    progs: set[str] = set()
    for f in steps:
        for s in f["steps"]:
            for x in s.get("expands_to") or [s]:
                progs.add((x.get("program") or s.get("proc") or "STUB").upper())
    skeletons = {p: {"program": {"program_ids": [p], "file": f"cbl/{p}.cbl"}} for p in sorted(progs)}
    # a program the estate holds gets its real skeleton (its file_control facts carry the FD clauses); the rest stay stubs
    exporter = SkeletonExporter(ir)
    for ef in ir.programs():
        for pid in ef.program_ids:
            if pid.upper() in skeletons:
                skeletons[pid.upper()] = exporter.program(ef)
    sections = {
        "job_steps": {"facts": steps},
        "job_dds": {"facts": ir.job_dds()},
        "job_sysin": {"facts": ir.job_sysin()},
    }
    texts = {k: (corpus / p).read_text("utf-8") for k, p in (members or {}).items()}
    forge = BatchForge(skeletons, {"sections": sections, "control_members": texts}, "com.gitgalaxy", load_target(None))
    util = utilities()
    return [
        (st.program, outcome(st), f"{job.job}.{st.jcl}") for job in forge.jobs for st in job.steps if st.program in util
    ]


def table(measured: dict[str, list[tuple[str, str, str]]]) -> str:
    """The committed page text for `{estate short name: rows}`."""
    out = [
        "# Forged IDCAMS / sort / IEBGENER steps of the burned estates, per program and reason (#4890)",
        "",
        "Generated by `tests/tools/forged_utility_refusals.py` (`--write`); do not hand-edit. Each row is one JCL step",
        "(a PROC call counts once per procedure step) whose program is IDCAMS, IEBGENER / ICEGENER or a sort program,",
        "planned by the real `BatchForge` over a `gitgalaxy scan --db-only` scan of the estate's JCL and PROC members.",
        "The reason is the forge's own text with names and numbers folded to `X` / `N`. The oracle is the forge's",
        "refusal list, not z/OS: a step that runs is lowered or modelled, not thereby proven (see the evidence ladder).",
        "",
        "Command: `python tests/tools/forged_utility_refusals.py <corpora> --work <scratch> --write`",
        "",
        "## Totals",
        "",
        "| estate | utility steps | run | refused |",
        "|---|---:|---:|---:|",
    ]
    for name, rows in measured.items():
        ran = sum(1 for _, o, _ in rows if o == RUNS)
        out.append(f"| {name} | {len(rows)} | {ran} | {len(rows) - ran} |")
    out += ["", "## Per program and reason", "", "| estate | program | steps | outcome |", "|---|---|---:|---|"]
    for name, rows in measured.items():
        for (prog, why), n in sorted(Counter((p, o) for p, o, _ in rows).items(), key=lambda kv: (kv[0][0], -kv[1])):
            out.append(f"| {name} | {prog} | {n} | {why.replace('|', '/')} |")
    out += ["", "## Refusal reasons, all estates (rank for the frontier lines)", "", "| steps | reason |", "|---:|---|"]
    total = Counter(o for rows in measured.values() for _, o, _ in rows if o != RUNS)
    out += [f"| {n} | {why.replace('|', '/')} |" for why, n in total.most_common()]
    return "\n".join(out) + "\n"


def measure_all(corpora: Path, work: Path) -> dict[str, list[tuple[str, str, str]]]:
    measured = {}
    for d, name in ESTATES.items():
        if (corpora / d).is_dir():
            sub = work / d
            shutil.rmtree(sub, ignore_errors=True)
            sub.mkdir(parents=True)
            measured[name] = measure_estate(corpora / d, sub, CONTROL_MEMBERS.get(d))
    return measured


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("corpora", type=Path)
    ap.add_argument("--work", type=Path, required=True, help="scan cache directory (outside the repo tree)")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    text = table(measure_all(a.corpora, a.work))
    if a.write:
        PAGE.write_text(text, "utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
