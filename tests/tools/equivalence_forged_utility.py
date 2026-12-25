#!/usr/bin/env python3
"""The `.forged.json` spec of a utility-only job case, derived from the case and its JCL (#11323).

A job case of one IDCAMS step over a whole JCL member already states what the JCL does not (record lengths, keys). The
Spring run needs the rest, and the member states it: the data set each DD names, and the steps. So nothing is written by
hand per job: every input DD's corpus file seeds the data set the JCL names for it, and every cluster DD's final records
are compared. An input the job itself makes (an IEBGENER step copying in-stream cards, DUSRSECJ) is not seeded: the
generated job must write it, and it is compared too. Its cards are text (the forge refuses any but printable ASCII), which
the chain holds in cp037 and the generated job in the target's code page, so they are compared as text. A path DD is
compared with what the path reads in the catalog the generated job left (`SpringDrive.paths`); a generation the member
writes (DEFGDGD) with the newest one the job left. The case's install `tokens`, `text` uploads and `made_up` records are
the job case's own test input, staged as the chain stages them. `derive` refuses by name a shape it does not cover
(assumptions, program steps); the job then earns no S3 credit. A job that submits another through the internal reader
(INTRDRJ1) is run with the library member it copies, and the submitted job only as that submit launches it
(`derive_submit`).

    python tests/tools/equivalence_forged_utility.py NAME --keep DIR [--corpus DIR]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parents[1]
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(REPO))

import equivalence_forged_spring as spring  # noqa: E402
import equivalence_job as job_harness  # noqa: E402
import mainframe_corpus  # noqa: E402

from gitgalaxy.core import job_flow  # noqa: E402


class NotDerivable(ValueError):
    """The case has a shape this derivation does not cover."""


_STATED = {"deck", "dds", "sources", "generations", "tokens", "text"}
NOT_DERIVABLE = 3  # the exit code that says so


def corpus_of(case: dict[str, Any]) -> Path:
    """The case's corpus root; a case that names its corpus through a step case is not a utility-only job."""
    if not case.get("corpus"):
        raise NotDerivable("the case runs a program step")
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", REPO / ".mainframe_corpora"))
    return mainframe_corpus.corpus_root(str(case["corpus"]), corpora)


def jcl_facts(text: str) -> tuple[list[str], dict[str, str]]:
    """(EXEC step names in order, {DD: DSN}) of a JCL member. Each DD is also keyed STEP.DD, and a name two steps give two
    data sets has only those keys. A PROC call is refused."""
    steps: list[str] = []
    dds: dict[str, str] = {}
    twice: set[str] = set()
    for _, name, op, operands in job_flow._statements(text.replace("\r\n", "\n")):
        if op == "EXEC":
            if not any(k == "PGM" for k, _ in job_flow._split(operands)):
                raise NotDerivable(f"step {name} calls a procedure")
            steps.append(name)
        elif op == "DD" and name and (dsn := next((v for k, v in job_flow._split(operands) if k == "DSN"), None)):
            if steps:
                dds[f"{steps[-1]}.{name}"] = dsn
            if dds.setdefault(name, dsn) != dsn:
                twice.add(name)
    return steps, {k: v for k, v in dds.items() if k not in twice}


def existing_outputs(text: str) -> set[str]:
    """The data sets the member's DDs take as existing (`DISP=SHR` / `OLD`)."""
    found = set()
    for _, _, op, operands in job_flow._statements(text.replace("\r\n", "\n")):
        params = dict(job_flow._split(operands)) if op == "DD" else {}
        if params.get("DSN") and str(params.get("DISP") or "").strip("(").split(",")[0] in ("SHR", "OLD"):
            found.add(params["DSN"])
    return found


def instream_copies(text: str) -> set[str]:
    """The data sets an IEBGENER step of the member writes from in-stream cards (SYSUT1 DD *, SYSUT2 DSN=)."""
    program, cards, made = "", False, set()
    for _, name, op, operands in job_flow._statements(text.replace("\r\n", "\n")):
        params = job_flow._split(operands)
        if op == "EXEC":
            program, cards = next((v for k, v in params if k == "PGM"), ""), False
        elif op == "DD" and program == "IEBGENER":
            if name == "SYSUT1":
                cards = operands.strip().startswith("*")
            elif name == "SYSUT2" and cards and (dsn := next((v for k, v in params if k == "DSN"), None)):
                made.add(dsn)
    return made


def derive_cycle(case: dict[str, Any], corpus: Path) -> dict[str, Any]:
    """One spec for an operating cycle's (#11324) load jobs: each step that is a whole JCL member, as `derive` reads it alone.
    A load reads shipped files only, so the jobs run in the case's order with nothing between them; one that reads what an
    earlier step left is not derived, and two that name one data set are refused."""
    out: dict[str, Any] = {}
    for step in case["steps"]:
        deck = str((step.get("idcams") or {}).get("deck", ""))
        if not deck.startswith(job_harness.CORPUS_PREFIX) or not step.get("job") or step.get("feeds"):
            continue
        alone = {k: v for k, v in step.items() if k != "job"}
        one = derive({"corpus": case["corpus"], "job": step["job"], "steps": [alone]}, corpus)
        if not out:
            out = {**one, "case": case.get("name", case["job"])}
            continue
        if one["jcl_dir"] != out["jcl_dir"] or one.get("tokens") or out.get("tokens"):
            raise NotDerivable("the cycle's load jobs are in two JCL libraries or take install tokens")
        if both := sorted(set(one["datasets"]) & set(out["datasets"])) or sorted(set(one["jobs"]) & set(out["jobs"])):
            raise NotDerivable(f"two load jobs of the cycle name {', '.join(both)}")
        for key in ("jobs", "datasets"):
            out[key] = {**out[key], **one[key]}
        for key in ("forge_utility_jobs", "final_outputs", "steps"):
            out[key] = [*out[key], *one[key]]
    if not out:
        raise NotDerivable("the cycle has no load job that is a whole JCL member")
    return out


def derive_submit(case: dict[str, Any], corpus: Path) -> dict[str, Any]:
    """One spec for a job and the job it submits: both read as `derive` reads them alone, but a DD of the submitted job
    that the submitter fed is not seeded: it reads what the submitting job left, when that job submitted it."""
    first, second = case["steps"]
    ((member, source),) = first["submits"].items()
    fed = second.get("feeds") or {}
    if any(f.get("step") != first["case"] for f in fed.values()):
        raise NotDerivable("the submitted job reads what neither job wrote")
    one = derive({**case, "steps": [{k: v for k, v in first.items() if k != "submits"}]}, corpus)
    alone = {k: v for k, v in second.items() if k not in ("job", "feeds")}
    two = derive({**case, "job": second["job"], "steps": [alone]}, corpus, frozenset(fed))
    if both := sorted(set(one["datasets"]) & set(two["datasets"])):
        raise NotDerivable(f"the two jobs both start with {', '.join(both)}")
    out = {**one, "submitted": [second["job"]]}
    for key in ("jobs", "datasets"):
        out[key] = {**one[key], **two[key]}
    for key in ("forge_utility_jobs", "final_outputs", "steps"):
        out[key] = [*one[key], *two[key]]
    cards = corpus / str(source)[len(job_harness.CORPUS_PREFIX) :]
    out["datasets"][member] = {"job": case["job"], "lrecl": 80, "recfm": "FB", "cards": str(cards)}
    return out


def derive(case: dict[str, Any], corpus: Path, fed: frozenset[str] = frozenset()) -> dict[str, Any]:
    """The spec `equivalence_forged_spring.scan_and_run` takes, for a one-step IDCAMS job case, a cycle's load jobs or a
    job and the one it submits. `fed`: DDs another job of the spec writes, so not seeded."""
    if case.get("cycle") is True:
        return derive_cycle(case, corpus)
    if len(case.get("steps") or []) == 2 and "submits" in case["steps"][0]:
        return derive_submit(case, corpus)
    steps = case.get("steps") or []
    if len(steps) != 1 or set(steps[0]) - {"case", "idcams", "inputs", "made_up"} or "idcams" not in steps[0]:
        raise NotDerivable("not a single IDCAMS step")
    spec = steps[0]["idcams"]
    deck = str(spec.get("deck", ""))
    if not deck.startswith(job_harness.CORPUS_PREFIX) or set(spec) - _STATED:
        raise NotDerivable("the step is not a whole JCL member with DDs only")
    member = Path(deck[len(job_harness.CORPUS_PREFIX) :])
    step = job_harness.read_dd_wiring(case, corpus)["steps"][0]
    text = job_harness.deck_text(spec, corpus / member)
    exec_steps, wired = jcl_facts(text)
    made = instream_copies(text)
    name, job = str(step["case"]), str(case["job"])
    datasets: dict[str, dict[str, Any]] = {}
    finals: list[dict[str, str]] = []
    cards = False

    def seed(dsn: str, reclen: int, source: Path, is_text: bool = False) -> None:
        datasets[dsn] = {"job": job, "lrecl": reclen, "recfm": "FB", "bytes": str(source)}
        if is_text:
            datasets[dsn]["text"] = "cp037"

    for dd, d in step["idcams"]["dds"].items():
        if dd in fed:
            continue
        final = {"case": name, "dd": dd, "job": job}
        rel = str(step.get("inputs", {}).get(dd, ""))
        if "path" in d or "cluster" in d:
            finals.append({**final, "dataset": d.get("path") or d["cluster"]})
        elif dd in step.get("made_up", {}) and dd in wired:
            seed(wired[dd], d["reclen"], REPO / "tests/equivalence/jobs" / step["made_up"][dd]["file"], True)
        elif d.get("compare") and dd in wired:
            finals.append({**final, "dataset": wired[dd]})
            if wired[dd] in existing_outputs(text):  # the chain starts such an output empty; the job needs it to exist
                datasets[wired[dd]] = {"job": job, "lrecl": d["reclen"], "recfm": "FB", "empty": True}
        elif not rel and wired.get(dd) in made:
            finals.append({**final, "dataset": wired[dd], "text": "cp037"})
            cards = True
        elif dd in wired and rel.startswith(job_harness.CORPUS_PREFIX):
            source = corpus / rel[len(job_harness.CORPUS_PREFIX) :]
            seed(wired[dd], d["reclen"], source, dd in spec.get("text", []))
        else:
            raise NotDerivable(f"DD {dd} has no shipped input file")
    for dsn, d in spec.get("sources", {}).items():
        seed(dsn, d["reclen"], corpus / str(d["file"])[len(job_harness.CORPUS_PREFIX) :])
    if not any("text" not in f for f in finals) and not spec.get("generations"):
        raise NotDerivable("no cluster, output or generation whose records could be compared")
    if cards:  # every record came from the in-stream cards
        if datasets:
            raise NotDerivable("in-stream cards beside a shipped input file")
        finals = [{**f, "text": "cp037"} for f in finals]
    out = {
        "case": name,
        "corpus": case["corpus"],
        "jcl_dir": member.parent.as_posix(),
        "jobs": {job: member.name},
        "forge_utility_jobs": [job],
        "datasets": datasets,
        "final_outputs": finals,
        "steps": [{"case": name, "job": job, "jcl_steps": exec_steps}],
    }
    if (corpus / "app/proc").is_dir():
        out["proc_dir"] = "app/proc"
    if spec.get("tokens"):
        out["tokens"] = spec["tokens"]
    return out


def run(case: dict[str, Any], report: dict[str, Any], corpus: Path) -> dict[str, Any] | None:
    """The derived spec's Spring run against the chain's `report`; None without Spring jars or a JDK."""
    import equivalence_forged_job as efj

    spec = derive(case, corpus)
    mine = {
        str(s["case"]) for s in spec["steps"]
    }  # a cycle's other steps run in other jobs: nothing of theirs is compared
    report = {**report, "steps": [s for s in report["steps"] if s.get("case") in mine]}
    return spring.scan_and_run(spec, case, report, corpus, efj.chain_rcs, None, Path(report["outputs_dir"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("name", help="job case under tests/equivalence/jobs")
    ap.add_argument("--keep", type=Path, required=True)
    ap.add_argument("--corpus", type=Path)
    ap.add_argument("--json", type=Path, help="write rows, datasets and jobs here")
    a = ap.parse_args(argv)
    case = json.loads((REPO / "tests/equivalence/jobs" / f"{a.name}.json").read_text(encoding="utf-8"))
    try:
        corpus = a.corpus or corpus_of(case)
        derive(case, corpus)  # before the chain: a case this does not cover costs nothing
    except (NotDerivable, job_harness.Unsupported) as e:
        print(f"{a.name}: not derivable: {e}")
        return NOT_DERIVABLE
    report_path = a.keep / "report.json"
    if not report_path.is_file():
        spring.run_chain(a.name, a.keep)
    res = run(case, json.loads(report_path.read_text(encoding="utf-8")), corpus)
    if res is None:
        print("no Spring Batch jars or JDK: nothing was run", file=sys.stderr)
        return 2
    print("\n".join(spring.render(res, a.name)))
    if a.json:
        a.json.write_text(json.dumps({k: res[k] for k in ("rows", "datasets", "jobs")}, default=str), encoding="utf-8")
    return 1 if spring.differs(res) else 0


if __name__ == "__main__":
    sys.exit(main())
