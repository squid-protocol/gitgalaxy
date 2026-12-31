"""A JCL job whose one step is IBM's batch FTP client sending data sets, as a job case (#10493, CardDemo FTPJCLS):

    {"kind": "job", "job": "FTPJCLS", "corpus": "...",
     "steps": [{"case": "ftpjcls", "ftp": {
         "jcl": "@corpus/<jcl>", "reclen": 80,
         "made_up": {"dsn": "<the data set sent>", "file": "<beside the job case>", "why": "..."}}}]}

No z/OS FTP client runs here. The reference is the file the server should hold, worked out in Python from the JCL's own PUT
and the client's documented defaults: trailing blanks not sent, each record ended by CR LF. The Java side is the forge's
generated Spring Batch job of the same JCL, sending to a real FTP session on a test server (`ftp_server.py`, which shares no
code with the client and is itself checked with curl). Compared: every byte of every file on the server, the folder and name,
the return code, and that the job leaves its data sets as they were. The JCL's host is replaced by the test server's and its
logon by a test one: nothing is sent to the address the JCL names.

In an operating cycle (`"cycle": true`) it is one step of the chain and names its JCL `job`. No data reaches it from another
step: what it sends is the made-up file, so a cycle that holds it says nothing about sending the cycle's own data.

Made up (`MADE_UP_INPUTS`, owner ruling 2026-12-23): the data set sent and its record length, which the estate does not ship.
ASSUMED (register X89): the client's settings and messages, so the step reports `assumed` and the job is never `proven`.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import equivalence_dsntiaul as generated  # noqa: E402  (it runs the forge's job of one JCL)
import equivalence_job as harness  # noqa: E402
from equivalence_gdg import Unsupported  # noqa: E402
from ftp_server import FtpServer  # noqa: E402

from gitgalaxy.core import job_flow  # noqa: E402
from gitgalaxy.core.source_text import read_source  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused  # noqa: E402

ASSUMED = (
    "X89: no z/OS FTP client runs here; the file sent is compared with the one IBM's documented defaults give, "
    "the client's settings and messages are assumed"
)
MADE_UP = "the data and the record length are made up (owner ruling 2026-12-23, #10493)"
USER, PASSWORD = "testuser", "testpass"  # noqa: S105 -- the test server's own logon
_PUT = re.compile(r"PUT\s+'([A-Z0-9$@#.]{1,44})'\s+(\S+)", re.I)
_CD = re.compile(r"CD\s+(\S+)", re.I)


def check(job: dict[str, Any], step: dict[str, Any]) -> None:
    """The case's shape; the JCL itself is read, and refused, when the case runs."""
    name, spec = step["case"], step["ftp"]
    in_cycle = job.get("cycle") is True
    if set(step) != ({"case", "ftp", "job"} if in_cycle else {"case", "ftp"}) or (
        not in_cycle and len(job["steps"]) != 1
    ):
        raise Unsupported(f"step {name}: an ftp step is its job case's only step, with nothing wired to it")
    if not job.get("job") or not job.get("corpus"):
        raise Unsupported(f"step {name}: an ftp job case needs 'job' (the JCL's JOB) and 'corpus'")
    if not isinstance(spec, dict) or set(spec) != {"jcl", "reclen", "made_up"}:
        raise Unsupported(f"step {name}: ftp needs exactly jcl, reclen and made_up")
    made = spec["made_up"]
    if set(made) != {"dsn", "file", "why"} or not all(isinstance(v, str) and v.strip() for v in made.values()):
        raise Unsupported(f"step {name}: made_up needs a dsn, a file and why it is made up")
    if (job["corpus"], step.get("job", job["job"]), made["dsn"]) not in harness.MADE_UP_INPUTS:
        raise Unsupported(f"step {name}: made-up input for {made['dsn']} is not covered by an owner ruling")
    if Path(made["file"]).name != made["file"] or not (harness.JOBS / made["file"]).is_file():
        raise Unsupported(f"step {name}: made_up: no file {made['file']} beside the job case")
    if not spec["jcl"].startswith(harness.CORPUS_PREFIX):
        raise Unsupported(f"step {name}: ftp jcl must be @corpus/<jcl>")


def call(jcl: str, job: str) -> tuple[str, dict[str, str]]:
    """(the step's name, {path on the server: data set sent}) of the job's one FTP step."""
    code = jcl.replace("\r\n", "\n")
    bodies = job_flow._instream_bodies(code, None)
    statements = job_flow._statements(code)
    if (jobs := [name for _, name, op, _ in statements if op == "JOB"]) != [job]:
        raise Unsupported(f"the JCL's JOB is {jobs}, the case's job is {job!r}")
    steps = [(name, dict(job_flow._split(operands))) for _, name, op, operands in statements if op == "EXEC"]
    if len(steps) != 1 or steps[0][1].get("PGM") != "FTP" or set(steps[0][1]) - {"PGM", "REGION"}:
        raise Unsupported("the JCL is not one FTP step with no PARM or COND")
    decks = [bodies.get(no) for no, name, op, _ in statements if op == "DD" and name == "SYSIN"]
    if len(decks) != 1 or decks[0] is None:
        raise Unsupported("the FTP step has no in-stream SYSIN")
    folder, sent = "", {}
    for line in (ln.strip() for ln in decks[0].splitlines()):
        if m := _CD.fullmatch(line):
            folder = m[1] if m[1].startswith("/") else f"{folder}/{m[1]}"
        elif m := _PUT.fullmatch(line):
            sent[f"{folder.rstrip('/')}/{m[2]}"] = m[1].upper()
    if not sent:
        raise Unsupported("the FTP step sends nothing")
    return steps[0][0], sent


def wire(records: list[str]) -> bytes:
    """The records as IBM's client sends them by default in ASCII type."""
    return "".join(r.rstrip(" ") + "\r\n" for r in records).encode("ascii")


def run(
    job: dict[str, Any], step: dict[str, Any], report: dict[str, Any], corpus: Path, work: Path, cobol_only: bool
) -> bool:
    """Run the job case's one FTP job. False when it differs or is refused."""
    name, spec = step["case"], step["ftp"]
    made, reclen = spec["made_up"], spec["reclen"]
    entry: dict[str, Any] = {"case": name, "program": "FTP", "ok": False, "assumed": [ASSUMED]}
    entry["made_up"] = {**made, "statement": MADE_UP}
    report["steps"].append(entry)
    work = (work / f"step{len(report['steps'])}-{name}").resolve()
    work.mkdir(parents=True, exist_ok=True)
    jcl_job = str(step.get("job", job["job"]))
    jcl = corpus / spec["jcl"][len(harness.CORPUS_PREFIX) :]
    try:
        jcl_step, sent = call(read_source(jcl).text, jcl_job)
        records = (harness.JOBS / made["file"]).read_text(encoding="ascii").splitlines()
        if not records or any(len(r) != reclen for r in records) or set(sent.values()) != {made["dsn"]}:
            raise Unsupported(f"the made-up file is not {reclen}-byte records of the one data set the job sends")
        held = "".join(records).encode("cp037")
        if cobol_only or not generated.can_run_java(db2_jar=False):
            entry.update(ok=True, **({"cobol_only": True} if cobol_only else {"model_only": True}))
            return True
        with FtpServer(USER, PASSWORD) as server:
            conf = {"host": server.host, "user": USER, "password": PASSWORD, "lrecl": reclen}
            jvm = [f"-Dgitgalaxy.ftp.{jcl_job}.{jcl_step}.{k}={v}" for k, v in conf.items()]
            got = generated.run_generated(work / "java", None, jcl, jcl_job, {made["dsn"]: (reclen, held)},
                                          ("-Dgitgalaxy.data.charset=IBM037", *jvm))  # fmt: skip
        entry["generated_job"] = got["generated_job"]
        want = {path: wire(records) for path in sent}
        (job_dir,) = (work / "java" / "datasets" / "strict").iterdir()
        entry["return_code"] = {"ibm_default": 0, "java": got["exit"]}
        entry["files"] = {p: {"bytes": len(b), "equal": server.files.get(p) == b} for p, b in want.items()}
        entry["ok"] = server.files == want and got["exit"] == "RC=0" and generated._left(job_dir) == {made["dsn"]: held}
        return bool(entry["ok"])
    except (Refused, Unsupported) as refusal:
        entry["stopped"] = str(refusal)
        return False
