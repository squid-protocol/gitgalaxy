"""The internal reader of a job case (#10497, register F6).

IBM, z/OS JES Application Programming (SA32-0987), "Internal reader facility": a job submits another by writing its JCL
to a `SYSOUT=(class,INTRDR)` data set ("Submitting to the internal reader from jobs or tasks", whose example is the
IEBGENER step with `SYSIN DD DUMMY` modelled here). The submitted job's records are what IEBGENER copied.

One shape is modelled: the job's LAST step is that IEBGENER, its SYSUT1 is one member of a JCL library, and the case
names the file that holds the member. The manual does not say when the submitted job runs relative to the submitting
one, so a submit with a step after it is refused. "JES control statements that affect the internal reader" (/*EOF,
/*DEL, /*SCAN, /*PURGE) change what happens to the job: any `/*` statement other than the delimiter is refused. That
JES accepts the job and runs it is ASSUMED (no held class, no installation exit). Nothing here has a Java side.
"""

from __future__ import annotations

import re
from typing import Any

from equivalence_gdg import Unsupported

from gitgalaxy.core import job_flow, job_submits

_NAME = r"[A-Z@#$][A-Z0-9@#$]{0,7}"
LIBRARY_MEMBER = re.compile(rf"{_NAME}(?:\.{_NAME})*\(({_NAME})\)")
_SYSOUT = re.compile(r"\([A-Z0-9*],INTRDR\)")
_JOB_CARD = re.compile(rf"//({_NAME}) +JOB(?: |$)")


def split_submit(text: str, member_dsn: str) -> tuple[str, str, str]:
    """(the JCL without its submitting step, that step's name, its internal-reader DD). Refuses by name every shape of
    submit but a last IEBGENER step copying `member_dsn` unchanged."""
    code = text.replace("\r\n", "\n")
    statements = job_flow._statements(code)
    readers = job_submits.jcl_intrdr_dds(statements)
    if len(readers) != 1:
        raise Unsupported(f"submits needs exactly one internal-reader DD in the JCL, which has {len(readers)}")
    step, reader = readers[0]["step"], readers[0]["name"]
    execs = [s for s in statements if s[2] == "EXEC"]
    if not execs or execs[-1][1] != step:
        raise Unsupported(f"JCL step {step}: a submit is modelled only as the job's last step")
    line, _, _, operands = execs[-1]
    params = job_flow._split(operands)
    if params[0] != ("PGM", "IEBGENER") or any(k not in ("REGION", "TIME") for k, _ in params[1:]):
        raise Unsupported(f"JCL step {step}: only EXEC PGM=IEBGENER may submit ({operands})")
    dds: dict[str, str] = {}
    for _, name, op, ops in statements[statements.index(execs[-1]) + 1 :]:
        if op != "DD" or not name or name in dds:
            raise Unsupported(f"JCL step {step}: a {op} statement or a concatenated DD in the submitting step")
        dds[name] = ops
    if set(dds) != {"SYSPRINT", "SYSIN", "SYSUT1", "SYSUT2"} or reader != "SYSUT2":
        raise Unsupported(f"JCL step {step}: the submitting step's DDs are SYSPRINT, SYSIN, SYSUT1 and SYSUT2")
    if dds["SYSIN"].strip() != "DUMMY":
        raise Unsupported(f"JCL step {step}: IEBGENER control statements on a submit are not modelled (SYSIN DUMMY)")
    source = dict(job_flow._split(dds["SYSUT1"]))
    if source.get("DSN") != member_dsn or source.get("DISP") not in ("SHR", "OLD") or len(source) != 2:
        raise Unsupported(f"JCL step {step} DD SYSUT1: the case submits {member_dsn}, DISP=SHR ({dds['SYSUT1']})")
    sink = dict(job_flow._split(dds["SYSUT2"]))
    dcb = dict(job_flow._split(sink.get("DCB", "").strip("()")))
    if (
        set(sink) - {"SYSOUT", "DCB"}
        or not _SYSOUT.fullmatch(sink.get("SYSOUT", ""))
        or any(k not in ("LRECL", "BLKSIZE") or v != "80" for k, v in dcb.items())
    ):
        raise Unsupported(f"JCL step {step} DD SYSUT2: only SYSOUT=(class,INTRDR) of 80-byte records ({dds['SYSUT2']})")
    return "\n".join(code.split("\n")[: line - 1]) + "\n", step, reader


def submitted_job(text: str, member: str) -> list[str]:
    """The card images of the one job the member holds, named `member`; anything that changes how JES would treat it is
    refused."""
    cards = text.replace("\r\n", "\n").split("\n")
    if cards[-1] == "":
        cards.pop()
    if any(len(c) > 80 or not (c.isascii() and c.isprintable()) for c in cards):
        raise Unsupported(f"submitted member {member}: every record must be at most 80 printable ASCII characters")
    if control := next((c for c in cards if c.startswith("/*") and c.rstrip() != "/*"), None):
        raise Unsupported(
            f"submitted member {member}: the JES control statement `{control.split()[0]}` is not modelled"
        )
    if any(c.rstrip() == "//" for c in cards[:-1]):
        raise Unsupported(f"submitted member {member}: a null statement before the last record")
    statements = job_flow._statements("\n".join(cards))
    jobs = [s for s in statements if s[2] == "JOB"]
    first = _JOB_CARD.match(cards[0]) if cards else None
    if len(jobs) != 1 or first is None or first[1] != member:
        raise Unsupported(f"submitted member {member}: it must start with the one JOB statement, named {member}")
    if held := next((k for k, _ in job_flow._split(jobs[0][3]) if k in ("TYPRUN", "COND", "RESTART")), None):
        raise Unsupported(f"submitted member {member}: JOB {held} is not modelled")
    if job_submits.jcl_intrdr_dds(statements):
        raise Unsupported(f"submitted member {member}: a submitted job that itself submits is not modelled")
    return cards


def check_submits(steps: list[dict[str, Any]], jobs: list[str], i: int, prefix: str) -> None:
    """Step `i`'s `submits` ({LIB(MEMBER): corpus JCL}): the very next step runs that JCL as job MEMBER, and no later
    step belongs to the submitting job."""
    step = steps[i]
    if "submits" not in step:
        return
    name, submits = step["case"], step["submits"]
    deck = str(step.get("idcams", {}).get("deck", ""))
    if not deck.startswith(prefix) or not isinstance(submits, dict) or len(submits) != 1:
        raise Unsupported(f"step {name}: submits is one {{LIB(MEMBER): {prefix}JCL}} of an IDCAMS step on a corpus JCL")
    ((dsn, source),) = submits.items()
    m = LIBRARY_MEMBER.fullmatch(dsn)
    if not m or not str(source).startswith(prefix) or str(source).rsplit("/", 1)[-1].split(".")[0].upper() != m[1]:
        raise Unsupported(f"step {name}: submits {dsn}: not a library member held in the {prefix} file of its name")
    nxt = steps[i + 1] if i + 1 < len(steps) else {}
    if nxt.get("idcams", {}).get("deck") != source or jobs[i + 1] != m[1] or jobs[i] in jobs[i + 1 :]:
        raise Unsupported(f"step {name}: the next step must be job {m[1]} on {source}, and end the job it came from")


def check_feeds(
    name: str, feeds: dict[str, Any], wired: dict[str, str | None], submitter: str, left: dict[str, str | None]
) -> None:
    """Across a submit only the catalog carries data: a DD of the submitted job takes the submitter's records exactly
    when both JCLs name the same dataset. `wired` and `left` are {DD: DSN} of the submitted and the submitting job."""
    by_dsn = {dsn: dd for dd, dsn in left.items() if dsn}
    for dd, dsn in wired.items():
        feed = feeds.get(dd) or {}
        source = by_dsn.get(dsn or "")
        if source is None and feed.get("step") != submitter:
            continue
        if source is None or (feed.get("step"), feed.get("dd")) != (submitter, source):
            raise Unsupported(
                f"step {name}: DD {dd} is {dsn}, and the submitting job left it as "
                f"{source or 'nothing'}: the feed must say exactly that"
            )
