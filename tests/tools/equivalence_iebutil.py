"""A job case's `"ieb"` step: utility steps of one JCL job run as one slice (#12139, registers X97 and X93,
ASSUMED): IEBUPDTE, IEBPTPCH, IEBCOMPR, IEBCOPY, IEFBR14, and a SORT that IBM ends with ICE222A.

    {"case": "bdldut3-ieb",
     "ieb": {"jcl": "@corpus/<jcl>", "steps": ["UPD040", "PCH050", "CMP060"], "datasets": {"<dsn>": <lrecl>}},
     "inputs": {"<dsn>": "<file>"}}        (or "feeds": {"<dsn>": {"step": ..., "dd": ...}})

`steps` names the JCL's steps to run, in order; `datasets` names the data sets they read and none of them makes. The model
reads each step's control statements (`det.iebutil`) and works out, on its own, the members IEBUPDTE adds, the lines
IEBPTPCH prints, each IEBCOMPR return code (0 equal, 8 unequal) and the members IEBCOPY copies (a member is a data set
`LIBRARY(MEMBER)`; SC23-6864: COPY / SELECT copy the named members and do not replace one the output library holds).
The generated Spring job of those EXEC statements, taken unchanged from the JCL, is run from the same data sets and compared byte for byte and RC for RC. Data is in the
platform's ASCII charset, fixed records. IBM's source is z/OS DFSMSdfp Utilities (SC23-6864); no IBM run has confirmed
the output, so the step reports `assumed` and the job is never `proven`. Any other shape is refused by name.

An IEFBR14 step only allocates and disposes of its DDs' data sets (`equivalence_job._iefbr14`). A SORT step is run
only when `dfsort.outfil_stop` says IBM ends it with ICE222A before it reads a record (register F4): RC 16, which is
not an abend, so each NEW data set is left empty under its normal disposition.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import equivalence_dsntiaul as generated  # noqa: E402
import equivalence_job as harness  # noqa: E402
from equivalence_gdg import Unsupported  # noqa: E402

from gitgalaxy.core import job_flow  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det import dfsort, iebutil  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402

PROGRAMS = ("IEBUPDTE", "IEBPTPCH", "IEBCOMPR", "IEBCOPY", "IEFBR14", "SORT")
DISPOSING = ("IEFBR14", "SORT")  # their DD statements' DISP is modelled, not only the data set names
SPOOL = "SYSOUT.SYSUT2.1"  # the job's one SYSOUT SYSUT2: IEBPTPCH's print
ASSUMED = (
    "X97: IEBUPDTE PARM=NEW writes each member as its 80-byte cards to a file named LIBRARY(MEMBER); IEBPTPCH prints the"
    " first n bytes of each record, one line each; IEBCOMPR compares fixed records, RC 0 or 8; SYSPRINT is not written"
)
COPY_ASSUMED = (
    "X93: IEBCOPY copies each selected member file LIBRARY(MEMBER) of the input library to the output one, RC 0; aliases,"
    " directory entries, load-module relocation and SYSPRINT are not modelled"
)
_SLICE_JOB = "IEBSLICE"  # not the JCL's job name: the whole JCL sits beside the slice, for the DCB its DDs state


def slice_jcl(text: str, steps: list[str]) -> tuple[str, list[dict[str, Any]]]:
    """A job of just the named steps (their statements unchanged), and for each step its program, DDs and SYSIN."""
    lines = text.split("\n")
    out, facts = [f"//{_SLICE_JOB} JOB CLASS=A"], []
    for name in steps:
        starts = [i for i, x in enumerate(lines) if re.match(rf"//{re.escape(name)}\s+EXEC\s", x)]
        if len(starts) != 1:
            raise Unsupported(f"the JCL has {len(starts)} EXEC statements named {name}")
        end, instream = starts[0] + 1, False
        while end < len(lines):
            line = lines[end]
            if instream:
                instream = not line.startswith("/*")
            elif re.match(r"//\S*\s+DD\s+(\*|DATA\b)", line):
                instream = True
            elif re.match(r"//(\S*\s+EXEC\s|\s*$)", line):
                break
            end += 1
        block = lines[starts[0] : end]
        out += block
        facts.append(_facts(name, block))
    return "\n".join(out) + "\n", facts


def _facts(name: str, block: list[str]) -> dict[str, Any]:
    """One step as the model reads it: PGM, each DD's DSN (None for SYSOUT, DUMMY and in-stream data), and SYSIN."""
    program = re.search(r"\sEXEC\s+PGM=([A-Z0-9]+)", block[0])
    if not program or program.group(1) not in PROGRAMS:
        raise Unsupported(f"step {name}: an ieb step runs {' / '.join(PROGRAMS)} only")
    dds: dict[str, str | None] = {}
    sysin: list[str] = []
    dd, instream = "", False
    for line in block[1:]:
        if instream and not line.startswith(("/*", "//")):
            if dd == "SYSIN":
                sysin.append(line)
            continue
        instream = False
        if m := re.match(r"//([A-Z0-9@#$.]+)\s+DD\s", line):
            dd = m.group(1)
            dds[dd] = None
            instream = bool(re.match(r"//\S+\s+DD\s+(\*|DATA\b)", line))
        if found := re.search(r"[\s,]DSN=([A-Z0-9@#$.()+-]+)", line):
            dds[dd] = found.group(1)
    step = {"name": name, "program": program.group(1), "dds": dds, "sysin": "\n".join(sysin)}
    if step["program"] in DISPOSING:
        step["specs"] = {
            dd: harness._utility_dd(name, dd, operands, None)
            for _, dd, op, operands in job_flow._statements("\n".join(block))
            if op == "DD"
        }
    return step


def spec_of(job: dict[str, Any], step: dict[str, Any]) -> dict[str, Any]:
    spec = step["ieb"]
    ok = isinstance(spec, dict) and set(spec) == {"jcl", "steps", "datasets"}
    ok = ok and str(spec["jcl"]).startswith(harness.CORPUS_PREFIX) and bool(job.get("corpus"))
    ok = ok and isinstance(spec["steps"], list) and bool(spec["steps"]) and isinstance(spec["datasets"], dict)
    if not ok or not all(isinstance(n, int) and n > 0 for n in spec["datasets"].values()):
        raise Unsupported(f"step {step['case']}: ieb needs a job corpus and {{'jcl': @corpus, 'steps', 'datasets'}}")
    return spec


def check(job: dict[str, Any], step: dict[str, Any]) -> None:
    spec = spec_of(job, step)
    given = [*step.get("inputs", {}), *step.get("feeds", {})]
    if sorted(given) != sorted(spec["datasets"]):
        raise Unsupported(f"step {step['case']}: give each data set it reads once, as an input or a feed")


def model(steps: list[dict[str, Any]], sources: dict[str, tuple[int, bytes]]) -> tuple[dict[str, bytes], list[int]]:
    """What the steps leave (data sets and the print), and each step's return code. No Java is used."""
    data = {dsn: held for dsn, (_, held) in sources.items()}
    lrecls = {reclen for reclen, _ in sources.values()}
    codes = []
    for step in steps:
        dds, deck = step["dds"], step["sysin"]
        if step["program"] == "IEFBR14":
            _dispose(data, step["name"], step["specs"])
            codes.append(0)
        elif step["program"] == "SORT":
            specs = step["specs"]
            stated = {dd: spec["lrecl"] for dd, spec in specs.items() if spec["dsn"] and spec["lrecl"]}
            if not dfsort.outfil_stop(deck, "", stated):
                raise Unsupported(f"step {step['name']}: only a SORT that IBM ends with ICE222A is run here")
            made = {dd: s for dd, s in specs.items() if s["dsn"] and (job_flow._disp(s["disp"]) or "NEW") == "NEW"}
            _dispose(data, step["name"], made)  # SORTIN is allocated and never read
            codes.append(16)
        elif step["program"] == "IEBUPDTE":
            library = _dsn(step, "SYSUT2")
            data[library] = b""
            for member, cards in iebutil.updte_members(deck):
                data[f"{library}({member})"] = cards.encode("ascii")
            codes.append(0)
        elif step["program"] == "IEBCOPY":
            _copy(data, step)
            codes.append(0)
        elif step["program"] == "IEBPTPCH":
            if dds.get("SYSUT2") is not None or "SYSUT2" not in dds or SPOOL in data:
                raise Unsupported(f"step {step['name']}: one IEBPTPCH whose SYSUT2 is SYSOUT is run")
            members, length = iebutil.punch_print(deck)
            printed = []
            for member in members:
                held = data.get(f"{_dsn(step, 'SYSUT1')}({member})")
                if held is None:
                    raise Unsupported(f"step {step['name']}: member {member} is not in the library")
                printed += [held[i : i + 80][:length] + b"\n" for i in range(0, len(held), 80)]
            data[SPOOL] = b"".join(printed)
            codes.append(0)
        else:
            iebutil.compare_sequential(deck)
            names = _dsn(step, "SYSUT1"), _dsn(step, "SYSUT2")
            if len(lrecls) != 1 or any(n not in sources for n in names):
                raise Unsupported(f"step {step['name']}: IEBCOMPR compares two named data sets of one LRECL")
            codes.append(0 if data[names[0]] == data[names[1]] else 8)
    return data, codes


def _copy(data: dict[str, bytes], step: dict[str, Any]) -> None:
    """IEBCOPY COPY / SELECT / EXCLUDE. A library with no member given, a selected member it lacks and one the output
    library already holds are refused: IBM's return code for them is not confirmed here."""
    for outdd, indd, select, exclude in iebutil.library_copies(step["sysin"]):
        source, target = _dsn(step, indd), _dsn(step, outdd)
        held = [k[len(source) + 1 : -1] for k in data if k.startswith(f"{source}(")]
        chosen = [m for m in select or sorted(held) if m not in exclude]
        if not held or not set(chosen) <= set(held):
            raise Unsupported(f"step {step['name']}: {source} lacks a member to copy")
        if any(f"{target}({m})" in data for m in chosen):
            raise Unsupported(f"step {step['name']}: {target} already holds a member to copy")
        data.setdefault(target, b"")
        data.update({f"{target}({m})": data[f"{source}({m})"] for m in chosen})


def _dispose(data: dict[str, bytes], step: str, specs: dict[str, dict[str, Any]]) -> None:
    """The data sets a step that writes nothing creates (empty), keeps or deletes by its DDs' DISP."""
    held: dict[str, Any] = {dsn: (None, records) for dsn, records in data.items()}
    harness._iefbr14(step, specs, held, [], set())
    data.clear()
    data.update({dsn: records for dsn, (_, records) in held.items()})


def _dsn(step: dict[str, Any], dd: str) -> str:
    dsn = step["dds"].get(dd)
    if not dsn or dsn.endswith(")"):
        raise Unsupported(f"step {step['name']}: {dd} names no data set")
    return str(dsn)


def _compared(dsn: str, left: dict, java: dict, sources: dict) -> dict[str, int]:
    """Equal and total records of one data set: fixed records, or the print's lines."""
    size = sources[dsn][0] if dsn in sources else 80
    ours, theirs = (
        x.get(dsn, b"").splitlines(keepends=True) if dsn == SPOOL
        else [x.get(dsn, b"")[i : i + size] for i in range(0, len(x.get(dsn, b"")), size)]
        for x in (left, java)
    )  # fmt: skip
    return {"equal": sum(a == b for a, b in zip(ours, theirs, strict=False)), "records": max(len(ours), len(theirs))}


def run(
    api: Any,
    job: dict[str, Any],
    step: dict[str, Any],
    case: dict[str, Any],
    outputs: dict[str, dict[str, bytes]],
    report: dict[str, Any],
    corpus: Path,
    work: Path,
    cobol_only: bool,
) -> bool:
    """Run one `ieb` harness step. False when it differs or is refused."""
    name, spec = step["case"], step["ieb"]
    entry: dict[str, Any] = {"case": name, "program": "IEB utilities", "ok": False}
    report["steps"].append(entry)
    work = (work / f"ieb-{name}").resolve()
    work.mkdir(parents=True, exist_ok=True)
    jcl = corpus / spec["jcl"][len(harness.CORPUS_PREFIX) :]
    try:
        sliced, steps = slice_jcl(read_source(jcl).text, spec["steps"])
        sources = {}
        for dsn, reclen in spec["datasets"].items():
            if feed := step.get("feeds", {}).get(dsn):
                held = harness.fed_bytes(outputs, feed, api.data_encoding(case))
            else:
                rel = step["inputs"][dsn]
                own = corpus / rel[len(harness.CORPUS_PREFIX) :]
                held = (own if rel.startswith(harness.CORPUS_PREFIX) else harness.JOBS / rel).read_bytes()
                if rel.endswith(".txt"):  # lines, padded to the record length
                    held = b"".join(x.ljust(reclen)[:reclen] for x in held.splitlines())
            if len(held) % reclen:
                raise Unsupported(f"{dsn}: not whole records of {reclen} bytes")
            sources[dsn] = (reclen, held)
        left, codes = model(steps, sources)
        outputs[name] = left
        programs = {s["program"] for s in steps}
        notes = [COPY_ASSUMED] if "IEBCOPY" in programs else []
        if programs - {"IEBCOPY"}:
            notes.insert(0, ASSUMED)
        entry.update(assumed=notes, return_code={"assumed": codes})
        if cobol_only or not generated.can_run_java(db2_jar=False):
            entry.update(ok=True, **({"cobol_only": True} if cobol_only else {"model_only": True}))
            return True
        (work / "slice").mkdir(exist_ok=True)
        one = work / "slice" / f"{_SLICE_JOB}.jcl"
        one.write_text(sliced, encoding="utf-8")
        got = generated.run_generated(work / "java", None, one, _SLICE_JOB, sources, (f"-Dgg.spool={SPOOL}",), jcl)
        (job_dir,) = (work / "java" / "datasets" / "strict").iterdir()
        java = generated._left(job_dir)
        entry["generated_job"] = got["generated_job"]
        entry["return_code"]["java"] = [got["steps"].get(s["name"], ("not run",))[0] for s in steps]
        entry["outputs"] = {dsn: _compared(dsn, left, java, sources) for dsn in sorted(set(left) | set(java))}
        same_codes = entry["return_code"]["java"] == [f"RC={rc}" for rc in codes]
        entry["ok"] = same_codes and left == java
        return bool(entry["ok"])
    except (Refused, Unsupported) as refusal:
        entry["stopped"] = str(refusal)
        return False
