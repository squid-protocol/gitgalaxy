"""A JCL job whose one step runs the TXT2PDF exec under TSO as a job case (#11320, CardDemo TXT2PDF1):

    {"kind": "job", "job": "TXT2PDF1", "corpus": "...",
     "steps": [{"case": "txt2pdf1", "txt2pdf": {
         "jcl": "@corpus/<jcl>",
         "input": {"case": "<batch case>", "dd": "<its output DD>", "written_by": "@corpus/<jcl of that case's job>"}}}]}

The exec is a third-party REXX the estate does not ship, and it is not run (owner ruling 2026-12-23: our own writer). So no
second program writes the PDF. The reference is the page itself: the input's records laid out by the defaults of the exec's
user manual (`txt2pdf_reader.expected`), which knows nothing of the writer. The Java side is the forge's generated Spring
Batch job of the same JCL. Its PDF is read back by `txt2pdf_reader.read`, and every line must be in its place on its page;
where the machine has them, pdftotext must read the same words and Ghostscript must draw every page without a warning.
Also compared: the return code, and that the job leaves the input unchanged and nothing but the PDF beside it.

The input is not made up: it is what the COBOL program that writes the data set (the `input` case) writes under GnuCOBOL.
Its record length is read by the forge itself, from the DD of `written_by`, the job that writes the data set.

ASSUMED (register X88): the exec's own bytes, its messages and its return code are not known here, so the step reports
`assumed` and the job is never `proven`.
"""

from __future__ import annotations

import re
import shutil
import subprocess  # noqa: S404 -- pdftotext, a fixed argv
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import equivalence_dsntiaul as generated  # noqa: E402  (it runs the forge's job of one JCL)
import equivalence_job as harness  # noqa: E402
import txt2pdf_reader as reader  # noqa: E402
from equivalence_gdg import Unsupported  # noqa: E402

from gitgalaxy.core import job_flow  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402

ASSUMED = (
    "X88: the TXT2PDF exec is not run; the PDF is our own writer's, checked against its input and the exec's manual, "
    "not against the exec's bytes, messages or return code"
)
CHARSET = "cp037"
_COMMAND = re.compile(r"\s*%TXT2PDF BROWSE Y IN DD:(\w{1,8}) \+\s*\n\s*OUT '([A-Z0-9$@#.]{1,44})'\s*")
_EXEC = {"PGM": ("IKJEFT01", "IKJEFT1A", "IKJEFT1B"), "PARM": ("('')", "''"), "COND": ("(0,NE)",)}
_DSN = re.compile(r"\bDSN(?:AME)?=([A-Z0-9$@#.]{1,44})(?:,|\Z)")


def check(job: dict[str, Any], step: dict[str, Any]) -> None:
    """The case's shape; the JCL itself is read, and refused, when the case runs."""
    name, spec = step["case"], step["txt2pdf"]
    if len(job.get("steps", [])) != 1 or set(step) != {"case", "txt2pdf"}:
        raise Unsupported(f"step {name}: a txt2pdf step is its job case's only step, with nothing wired to it")
    if not job.get("job") or not job.get("corpus"):
        raise Unsupported(f"step {name}: a txt2pdf job case needs 'job' (the JCL's JOB) and 'corpus'")
    if (
        not isinstance(spec, dict)
        or set(spec) != {"jcl", "input"}
        or set(spec["input"]) != {"case", "dd", "written_by"}
    ):
        raise Unsupported(f"step {name}: txt2pdf needs exactly jcl and input, input exactly case, dd, written_by")
    if not all(str(v).startswith(harness.CORPUS_PREFIX) for v in (spec["jcl"], spec["input"]["written_by"])):
        raise Unsupported(f"step {name}: txt2pdf jcl and written_by must be @corpus/<jcl>")


def call(jcl: str, job: str) -> tuple[str, str]:
    """(the data set the command reads, the one it writes) of the job's one step."""
    code = jcl.replace("\r\n", "\n")
    bodies = job_flow._instream_bodies(code, None)
    statements = job_flow._statements(code)
    if (jobs := [name for _, name, op, _ in statements if op == "JOB"]) != [job]:
        raise Unsupported(f"the JCL's JOB is {jobs}, the case's job is {job!r}")
    steps = [operands for _, _, op, operands in statements if op == "EXEC"]
    if len(steps) != 1 or {op for _, _, op, _ in statements} - {"JOB", "EXEC", "DD"}:
        raise Unsupported("the JCL is not one plain step")
    for key, val in job_flow._split(steps[0]):
        if key != "DYNAMNBR" and val.replace(" ", "") not in _EXEC.get(key, ()):
            raise Unsupported(f"EXEC {key or val}={val} is not modelled")
    dds = {name: (operands, bodies.get(no)) for no, name, op, operands in statements if op == "DD"}
    m = _COMMAND.fullmatch(dds.get("SYSTSIN", ("", None))[1] or "")
    if m is None:
        raise Unsupported("SYSTSIN is not one %TXT2PDF BROWSE Y IN DD:name OUT 'dsn'")
    dsn = _DSN.search(dds.get(m[1], ("", None))[0])
    if dsn is None:
        raise Unsupported(f"DD {m[1]} names no data set")
    return dsn[1], m[2]


def compare(records: list[bytes], pdf: bytes, work: Path) -> tuple[bool, dict[str, Any]]:
    """The generated job's PDF against the page its records should give, by every reader this machine has."""
    want = reader.expected(CHARSET, records)
    out: dict[str, Any] = {"pages": len(want), "lines": sum(map(len, want)), "readers": ["txt2pdf_reader"]}
    try:
        got = reader.read(pdf)
    except reader.Broken as e:
        return False, {**out, "broken": str(e)}
    ok = got == want
    out["lines_equal"] = sum(a == b for x, y in zip(want, got, strict=False) for a, b in zip(x, y, strict=False))
    path = work / "generated.pdf"
    path.write_bytes(pdf)
    if tool := shutil.which("pdftotext"):
        argv = [tool, "-layout", "-enc", "UTF-8", str(path), "-"]
        text = subprocess.run(argv, capture_output=True, check=True, timeout=300).stdout.decode("utf-8")  # noqa: S603
        shown = [reader.words_of(page.split("\n")) for page in text.split("\f")[:-1]]
        ok &= shown == [reader.words_of([line for _, _, line in page]) for page in want]
        out["readers"].append("pdftotext")
    if tool := shutil.which("gs"):
        rc, log = reader.ghostscript(tool, path)
        ok &= (rc, log.count("\nPage "), "****" in log) == (0, len(want), False)
        out["readers"].append("ghostscript")
    return ok, out


def run(
    api: Any,
    job: dict[str, Any],
    step: dict[str, Any],
    report: dict[str, Any],
    corpus: Path,
    work: Path,
    cobol_only: bool,
) -> bool:
    """Run the job case's one TXT2PDF job. False when it differs or is refused."""
    name, spec = step["case"], step["txt2pdf"]
    entry: dict[str, Any] = {"case": name, "program": "TXT2PDF", "ok": False}
    report["steps"].append(entry)
    work = (work / f"step1-{name}").resolve()
    work.mkdir(parents=True, exist_ok=True)
    jcl, written_by = (corpus / p[len(harness.CORPUS_PREFIX) :] for p in (spec["jcl"], spec["input"]["written_by"]))
    try:
        source, target = call(read_source(jcl).text, job["job"])
        writer = api.load_case(spec["input"]["case"])
        lrecl = writer["datasets"][spec["input"]["dd"]]["reclen"]
        text = api.run_cobol(writer, corpus, work / "input")[spec["input"]["dd"]].decode(api.data_encoding(writer))
        held = text.encode(CHARSET)  # a report, all text: the data set is EBCDIC on z/OS, one byte per character
        if not held or len(held) % lrecl:
            raise Unsupported(f"{source}: the writing case left no whole records of {lrecl} bytes")
        records = [held[i : i + lrecl] for i in range(0, len(held), lrecl)]
        entry.update(input={"case": writer["name"], "records": len(records)}, assumed=[ASSUMED])
        if cobol_only or not generated.can_run_java(db2_jar=False):
            entry.update(ok=True, **({"cobol_only": True} if cobol_only else {"model_only": True}))
            return True
        got = generated.run_generated(work / "java", None, jcl, job["job"], {source: (lrecl, held)},
                                      ("-Dgitgalaxy.data.charset=IBM037",), written_by)  # fmt: skip
        entry["generated_job"] = got["generated_job"]
        (job_dir,) = (work / "java" / "datasets" / "strict").iterdir()
        left = generated._left(job_dir)
        entry["return_code"] = {"assumed": 0, "java": got["exit"]}
        if set(left) != {source, target} or left[source] != held:
            entry["datasets"] = sorted(left)
            return False
        ok, compared = compare(records, left[target], work)
        entry.update(ok=ok and got["exit"] == "RC=0", **compared)
        return bool(entry["ok"])
    except (Refused, Unsupported) as refusal:
        entry["stopped"] = str(refusal)
        return False
