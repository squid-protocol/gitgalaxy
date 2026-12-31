"""#4892: the IBM MQ calls MQOPEN, MQGET, MQPUT, MQPUT1 and MQCLOSE in the det runtime (cobolrt/mq/QueueManager.java)
and in the harness's COBOL-side model (tests/equivalence/mq/ggmq.c), so a CICS program that CALLs them (CardDemo
CODATE01 / COACCT01) translates and is proven.

One table of scripts drives three checks. A script is one task's calls on one queue manager (the queues a case states,
equivalence_mq.cfg), each step a call and the completion and reason code IBM documents for it:

1. **IBM's documented outcomes** (`want`, "cc/rc"): every reason code the models return, the unit of work (a get or a
   put under syncpoint undone by a backout, kept by a commit; NO-SYNCPOINT at once), delivery order, truncation, MsgId
   generation, and the refusals by name (exit 98 / "... is not modelled") of what is not modelled.
2. **The runtime against the oracle's model**: the same scripts through the Java runtime and through the C model; every
   output -- the structures as the call left them, the buffer, the events, the queues left -- byte-for-byte equal.
3. **The wiring**: the translator's calls and arities (gitgalaxy/standards/mq.py), the stand-in copybooks' lengths and
   initial values against IBM's, and their GitGalaxy header.
"""

from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "tools"))

import equivalence_mq as EQ  # noqa: E402

from gitgalaxy.standards import mq as SPEC  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from javac_server import javac as javac_run  # noqa: E402 -- a javac that stays up: no JVM start a compile

MQ_C = ROOT / "tests/equivalence/mq/ggmq.c"
RT = ROOT / "gitgalaxy/tools/cobol_to_java/det/cobolrt"
COPY = ROOT / "gitgalaxy/tools/cobol_to_java/det/copy"
CLOCK = "2022/07/18 10:30:15.25"
REFUSED = "REFUSED"
QM = {"qmgr": "CSQ1", "ccsid": 37}


def _l(v: int) -> bytes:
    return struct.pack(">i", v)


def _c(s: str, n: int, fill: bytes = b" ") -> bytes:
    return s.encode("latin-1") + fill * (n - len(s))


# ---- IBM's initial values of each structure (IBM MQ documentation, "Initial values" of MQMD / MQOD / MQGMO / MQPMO) --
def md(**f) -> bytes:
    v = {"msgtype": 8, "expiry": -1, "encoding": 785, "ccsid": 0, "format": "", "priority": -1, "persistence": 2,
         "msgid": b"", "correlid": b"", "report": 0, "version": 1, "strucid": "MD  "} | f  # fmt: skip
    ids = [x if isinstance(x, bytes) else x.encode() for x in (v["msgid"], v["correlid"])]
    return b"".join([
        _c(v["strucid"], 4), _l(v["version"]), _l(v["report"]), _l(v["msgtype"]), _l(v["expiry"]), _l(0),
        _l(v["encoding"]), _l(v["ccsid"]), _c(v["format"], 8), _l(v["priority"]), _l(v["persistence"]),
        ids[0] + b"\0" * (24 - len(ids[0])), ids[1] + b"\0" * (24 - len(ids[1])), _l(0), _c("", 48), _c("", 48),
        _c("", 12), b"\0" * 32, _c("", 32), _l(0), _c("", 28), _c("", 8), _c("", 8), _c("", 4),
    ])  # fmt: skip


def md2(**f) -> bytes:
    gid = f.pop("groupid", b"")
    seq = f.pop("msgseqnumber", 1)
    off = f.pop("offset", 0)
    flags = f.pop("msgflags", 0)
    orig = f.pop("originallength", -1)
    gid_b = gid if isinstance(gid, bytes) else gid.encode()
    return md(version=2, **f) + b"".join([gid_b + b"\0" * (24 - len(gid_b)), _l(seq), _l(off), _l(flags), _l(orig)])


def cno(options: int = 0, version: int = 1, strucid: str = "CNO ") -> bytes:
    return b"".join([_c(strucid, 4), _l(version), _l(options)])


def od(name: str, qmgr: str = "", objtype: int = 1, version: int = 1, recs: int = 0, dynq: str = "CSQ.*") -> bytes:
    base = b"".join([_c("OD  ", 4), _l(version), _l(objtype), _c(name, 48), _c(qmgr, 48), _c(dynq, 48), _c("", 12)])
    return (
        base if version == 1 else base + b"".join([_l(recs), _l(0), _l(0), _l(0), _l(0), _l(0), b"\0" * 4, b"\0" * 4])
    )


def gmo(options: int = 0, wait: int = 0, version: int = 1, match: int = 3) -> bytes:
    base = b"".join([_c("GMO ", 4), _l(version), _l(options), _l(wait), _l(0), _l(0), _c("", 48)])
    return base if version == 1 else base + _l(match) + b"    "  # version 2: 80 bytes


def pmo(options: int = 0, version: int = 1, recs: int = 0) -> bytes:
    base = b"".join(
        [_c("PMO ", 4), _l(version), _l(options), _l(-1), _l(0), _l(0), _l(0), _l(0), _c("", 48), _c("", 48)]
    )
    return base if version == 1 else base + b"".join([_l(recs), _l(0), _l(0), _l(0), b"\0" * 4, b"\0" * 4])


# MQI constants (IBM MQ documentation, "Constants"), as CMQV.cpy declares them
INPUT_AS_Q_DEF, INPUT_SHARED, INPUT_EXCLUSIVE, OUTPUT, SAVE_ALL, PASS_ALL, FIQ = 1, 2, 4, 16, 128, 512, 8192
BROWSE, INQUIRE = 8, 32
OO_SET = 64
G_WAIT, G_SYNC, G_NOSYNC, G_TRUNC, G_CONVERT = 1, 2, 4, 64, 16384
G_BROWSE_FIRST, G_BROWSE_NEXT, G_UNDER_CURSOR = 16, 32, 256
G_LOCK, G_UNLOCK, G_BROWSE_CURSOR = 512, 1024, 2048
CO_OP = 131072
G_MARK, G_MARK_CO, G_UNMARK_CO, G_UNMARK, G_UNMARKED = 1048576, 2097152, 4194304, 8388608, 16777216
P_SYNC, P_NOSYNC, P_DEFAULT, P_NOCONTEXT, P_NEW_MSG_ID, P_NEW_CORREL_ID = 2, 4, 32, 16384, 64, 128
P_LOGICAL = 32768  # MQPMO_LOGICAL_ORDER (W16)
G_LOGICAL, G_COMPLETE = 32768, 65536  # MQGMO_LOGICAL_ORDER, MQGMO_COMPLETE_MSG (W16)


def q(
    name: str, *msgs: str, priority: int = 0, persistence: int = 0, max_depth: int | None = None, **_
) -> tuple[str, dict]:
    attrs: dict = {"priority": priority, "persistence": persistence,
                   "messages": [{"data": m, "format": "MQSTR"} for m in msgs]}  # fmt: skip
    if max_depth is not None:
        attrs["max_depth"] = max_depth
    return name, attrs


def state(*queues: tuple[str, dict], mode: str | None = None) -> dict:
    out: dict = {**QM, "queues": dict(queues)}
    if mode is not None:
        out["mode"] = mode
    return out


# Steps: OPEN od options | CLOSE hobj options | GET hobj md gmo buflen | PUT hobj md pmo data | PUT1 od md pmo data |
# UOW 0 (commit) / 1 (backout) | HCONN n. `want`: "cc/rc", None (no IBM value: the two models agree), or REFUSED.
def OPEN(name, options, **k):
    return ("OPEN", od(name, **k).hex(), str(options))


def CLOSE(h, options=0):
    return ("CLOSE", str(h), str(options))


def GET(h, options=0, buflen=100, m=None, wait=0, gversion=1, match=3):
    return ("GET", str(h), (m or md()).hex(), gmo(options, wait, gversion, match).hex(), str(buflen))


def PUT(h, data, options=0, m=None, pversion=1, recs=0):
    return (
        "PUT",
        str(h),
        (m or md(format="MQSTR")).hex(),
        pmo(options, pversion, recs).hex(),
        data.encode().hex() or "-",
    )


def _lput(data, flags, options=P_NOSYNC, h=1, **f):
    """An MQPUT with MQPMO_LOGICAL_ORDER: a version-2 MQMD whose MsgFlags the program states."""
    return PUT(h, data, options | P_LOGICAL, m=md2(msgflags=flags, **f))


def PUT1(name, data, options=0, m=None, **k):
    return (
        "PUT1",
        od(name, **k).hex(),
        (m or md(format="MQSTR")).hex(),
        pmo(options).hex(),
        data.encode().hex() or "-",
    )


def UOW(rollback):
    return ("UOW", str(rollback))


def CONNX(qmgr: str, options: int = 0, version: int = 1, strucid: str = "CNO "):
    return ("CONNX", qmgr, cno(options, version, strucid).hex())


def INQ(h: int, selectors: list[int], intcount: int, charlen: int, selcount: int | None = None):
    sc = len(selectors) if selcount is None else selcount
    sel_hex = b"".join(_l(s) for s in selectors).hex() or "-"
    return ("INQ", str(h), str(sc), sel_hex, str(intcount), str(charlen))


def SET(h: int, selectors: list[int], intcount: int = 1, charlen: int = 0, selcount: int | None = None):
    return ("SET", *INQ(h, selectors, intcount, charlen, selcount)[1:])


def cbd(strucid="CBD ", version=1, kind=1, options=0, function=0, name="", area=b"", maxlen=-1) -> bytes:
    """An MQCBD version 1 (IBM MQ documentation, "MQCBD"): a message consumer naming one routine."""
    head = _c(strucid, 4) + _l(version) + _l(kind) + _l(options) + _c(area.decode(), 4, b"\0")
    return head + _l(function) + _c(name, 128) + _l(maxlen)


def CB(h: int, operation: int, desc: bytes | None = None, m: bytes | None = None, g: bytes | None = None):
    """An MQCB. `m` / `g`: the MsgDesc and GetMsgOpts a delivery gets with (b"": none given)."""
    m, g = md() if m is None else m, gmo() if g is None else g
    return ("CB", str(h), str(operation), desc.hex() if desc is not None else "-", m.hex() or "-", g.hex() or "-")


# The consumer routines both drivers register, by CallbackName. Each prints what it is given as an "EV cb" line, adds 1
# to its CallbackArea, and does what its name says.
CONSUMERS = ("PLAIN", "OTHER", "STOP", "SUSPEND", "SUSRES", "STOPSUS", "DEREG", "SUSME", "CLOSE", "COMMIT",
             "BACKONCE", "BACK", "REREG", "START", "DISC")  # fmt: skip


def CTL(operation: int):
    return ("CTL", str(operation))


def _callback_scripts() -> list:
    """W6 / W17 (#11607): MQCB registration and MQCTL control state; odd descriptors are refused."""
    opened = (OPEN("A", INPUT_SHARED | BROWSE), "0/0")
    reg, dereg, susp, resume = 256, 512, 65536, 131072
    start, wait, stop = 1, 2, 4
    named = cbd(name="CBPGM")

    def one(name, *steps, **mode):
        return (f"callback-{name}", state(q("A"), **mode), [opened, *steps])

    scripts = [
        one(
            "operation-errors",
            *[(CB(1, op), "2/2488") for op in (0, 1, 2, 4, 1024, reg | 1024)],
            *[(CTL(op), "2/2488") for op in (0, 3, reg, dereg, stop | susp, -1)],
            (("HCONN", "7"), None),
            (CB(1, reg, named), "2/2018"),
            (CTL(start), "2/2018"),
        ),
        one(
            "lifecycle",
            *[(CB(1, op), "2/2448") for op in (dereg, susp, resume)],
            *[(CTL(op), "2/2448") for op in (susp, resume)],
            (CTL(stop), "0/0"),
            (CTL(wait), "2/2488"),  # no consumer
            (CB(1, reg | susp, named), "0/0"),
            (CTL(wait), "2/2488"),  # only a suspended consumer
            (CTL(susp), "0/0"),
            (CTL(resume), "0/0"),
            (CTL(stop), "0/0"),
            (CB(1, resume), "0/0"),
            (CB(1, susp), "0/0"),
            (CTL(wait), "2/2488"),
            (CB(1, reg | resume, cbd(function=8)), "0/0"),  # replaces
            (CB(1, dereg), "0/0"),
            (CB(1, dereg), "2/2448"),
        ),
        one(
            "routine-errors",
            (CB(1, reg, named), "0/0"),
            (CB(1, reg, cbd()), "2/2486"),  # neither; the registration it replaced is gone
            (CB(1, susp), "2/2448"),
            (CB(1, reg, cbd(name="CBPGM", function=8)), "2/2486"),  # both
        ),
        one(
            "handles",
            (OPEN("A", OUTPUT), "0/0"),
            (CB(2, reg, named), "2/2037"),
            (CB(9, reg, named), "2/2019"),
            (CB(9, dereg), "2/2019"),
            (CB(1, reg, named), "0/0"),
            (CLOSE(1), "0/0"),
            (CB(1, susp), "2/2019"),
            (CTL(susp), "2/2448"),  # MQCLOSE deregistered it
        ),
        one("unknown-consumer-refused", (CB(1, reg, named), "0/0"), (CTL(wait), REFUSED)),
        one("no-descriptors-refused", (CB(1, reg, cbd(name="PLAIN"), b"", b""), "0/0"), (CTL(wait), REFUSED)),
        one("max-length-refused", (CB(1, reg, cbd(name="PLAIN", maxlen=-2)), REFUSED)),
        one("cics-start-refused", (CTL(start), REFUSED)),
    ]
    # batch: the connection comes first; MQDISC deregisters
    opened_b = (OPEN("A", INPUT_SHARED), "0/0")
    scripts.append(
        (
            "callback-batch",
            state(q("A"), mode="batch"),
            [
                (CB(1, 1), "2/2018"),  # before MQCONN
                (CTL(1), "2/2018"),
                (("CONN", "-"), "0/0"),
                (CB(1, 1), "2/2488"),
                (CTL(99), "2/2488"),
                opened_b,
                (CB(1, reg, named), "0/0"),
                (("DISC",), "0/0"),
                (("CONN", "-"), "0/0"),
                (CTL(susp), "2/2448"),
            ],
        )
    )
    # a CallbackDesc that is not a plain version 1 MQCBD of a message consumer (an estate's overlay is one) is refused
    others = {
        "strucid": cbd(strucid="CBX ", name="P"),
        "version": cbd(version=2, name="P"),
        "type": cbd(kind=2, name="P"),
        "options": cbd(options=1, name="P"),
        "absent": None,
    }
    scripts += [one(f"descriptor-{k}-refused", (CB(1, reg, d), REFUSED)) for k, d in others.items()]
    scripts.append(one("combination-refused", (CB(1, dereg | susp), REFUSED)))
    faults = [{"call": "MQCB", "nth": 2, "reason": 2009}, {"call": "MQCTL", "nth": 2, "reason": 2009}]
    scripts.append(
        (
            "callback-injected-faults",
            {**state(q("A")), "faults": faults},
            [
                opened,
                (CB(1, reg, named), "0/0"),
                (CB(1, dereg), "2/2009"),  # a failed call changes nothing
                (CB(1, susp), "0/0"),
                (CTL(5), "2/2488"),
                (CTL(susp), "2/2009"),
            ],
        )
    )
    return scripts


def _delivery_scripts() -> list:
    """W17 (#11607): MQCTL gives messages to MQCB consumers (IBM MQ documentation, "MQCB_FUNCTION", "MQCTL")."""
    reg, dereg, resume, susp = 256, 512, 131072, 65536
    start, wait, stop = 1, 2, 4
    two = (q("A", "one", "two"),)

    def use(name, **k):
        return cbd(name=name, **{x: v for x, v in k.items() if x in ("maxlen", "area")})

    def cics(name, *steps, queues=two, opts=INPUT_SHARED | BROWSE, faults=None):
        st = state(*queues) if faults is None else {**state(*queues), "faults": faults}
        return (f"deliver-{name}", st, [(OPEN("A", opts), "0/0"), *steps])

    def batch(name, *steps, queues=two, opts=INPUT_SHARED | BROWSE):
        head = [(("CONN", "-"), "0/0"), (OPEN("A", opts), "0/0")]
        return (f"deliver-batch-{name}", state(*queues, mode="batch"), [*head, *steps])

    def one(consumer, *after, m=None, g=None, **k):
        return [(CB(1, reg, use(consumer, **k), m, g), "0/0"), (CTL(wait), "0/0"), *after]

    both = (q("A", "one", "two"), q("B", "three"))
    open_b = (OPEN("B", INPUT_SHARED), "0/0")
    rest = (GET(1), "0/0")  # the message the consumer was not given is still there
    empty = (GET(1), "2/2033")
    scripts = [
        cics("stop", *one("STOP"), rest),
        cics("suspend-resume", *one("SUSPEND"), (CTL(resume), "0/0"), (CTL(stop), "0/0"), empty),
        cics("stop-outranks-suspend", *one("STOPSUS"), (CTL(resume), "0/0"), rest),
        cics("deregister", *one("DEREG"), rest, (CB(1, dereg), "2/2448")),
        cics("suspend-itself", *one("SUSME"), rest, (CB(1, resume), "0/0")),
        cics("close", *one("CLOSE"), (GET(1), "2/2019")),
        cics("nothing-ends-it", (CB(1, reg, use("PLAIN")), "0/0"), (CTL(wait), REFUSED)),
        cics("resume-cancels-suspend", (CB(1, reg, use("SUSRES")), "0/0"), (CTL(wait), REFUSED)),
        cics("start-inside-refused", (CB(1, reg, use("START")), "0/0"), (CTL(wait), REFUSED)),
        cics("disc-inside-refused", (CB(1, reg, use("DISC")), "0/0"), (CTL(wait), REFUSED)),
        cics("empty-wait-interval", *one("STOP", g=gmo(G_WAIT, 5000)), queues=(q("A"),)),
        cics("fits", *one("STOP", maxlen=100), rest),
        cics("truncated-accepted", *one("STOP", maxlen=2, g=gmo(G_TRUNC)), rest),
        cics("truncated-failed", *one("STOP", maxlen=2), rest, (GET(1), "0/0"), empty),
        cics("match-correlid", (OPEN("A", OUTPUT), "0/0"),
             (PUT(2, "kay", P_NOSYNC, md(format="MQSTR", correlid=b"K")), "0/0"),
             (CB(1, reg, use("STOP"), md(correlid=b"K")), "0/0"), (CTL(wait), "0/0"), rest),
        cics("get-answers-another-reason", (CB(1, reg, use("PLAIN")), "0/0"), (CTL(wait), REFUSED), opts=BROWSE),
        cics("injected-fault", (CB(1, reg, use("STOP")), "0/0"), (CTL(wait), "2/2009"), (CTL(wait), "0/0"), rest,
             faults=[{"call": "MQCTL", "nth": 1, "reason": 2009}]),
    ]  # fmt: skip
    scripts += [
        batch("drain", (CB(1, reg, use("PLAIN")), "0/0"), (CTL(start), "0/0"), (CTL(stop), "0/0"), empty),
        batch("take-turns", open_b, (CB(1, reg, use("PLAIN")), "0/0"), (CB(2, reg, use("OTHER")), "0/0"),
              (CTL(start), "0/0"), (("DISC",), "0/0"), queues=both),
        batch("one-queue-two-consumers", (OPEN("A", INPUT_SHARED), "0/0"), (CB(1, reg, use("PLAIN")), "0/0"),
              (CB(2, reg, use("OTHER")), "0/0"), (CTL(start), "0/0"), (CTL(stop), "0/0")),
        batch("suspended-consumer", open_b, (CB(1, reg | susp, use("PLAIN")), "0/0"), (CB(2, reg, use("OTHER")), "0/0"),
              (CTL(start), "0/0"), (CTL(stop), "0/0"), (CB(1, resume), "0/0"), (CTL(start), "0/0"), queues=both),
        batch("replaced-registration", (CB(1, reg, use("REREG", area=b"AAA")), "0/0"), (CTL(start), "0/0")),
        batch("empty-wait-zero", (CB(1, reg, use("PLAIN"), g=gmo(G_WAIT, 0)), "0/0"), (CTL(start), "0/0")),
        batch("empty-unlimited", (CB(1, reg, use("PLAIN"), g=gmo(G_WAIT, -1)), "0/0"), (CTL(start), "0/0")),
        batch("finite-wait-refused", (CB(1, reg, use("PLAIN"), g=gmo(G_WAIT, 5000)), "0/0"), (CTL(start), REFUSED)),
        batch("browse-next", (CB(1, reg, use("PLAIN"), g=gmo(G_BROWSE_NEXT)), "0/0"), (CTL(start), "0/0"),
              (CTL(stop), "0/0"), rest),
        batch("commit", (CB(1, reg, use("COMMIT"), g=gmo(G_SYNC)), "0/0"), (CTL(start), "0/0"), (CTL(stop), "0/0"),
              empty),
        batch("backout-once", (CB(1, reg, use("BACKONCE"), g=gmo(G_SYNC)), "0/0"), (CTL(start), "0/0")),
        batch("backout-always-refused", (CB(1, reg, use("BACK"), g=gmo(G_SYNC)), "0/0"), (CTL(start), REFUSED)),
        batch("call-while-started-refused", (CB(1, reg, use("PLAIN")), "0/0"), (CTL(start), "0/0"),
              (GET(1), REFUSED)),
        batch("started-twice-refused", (CB(1, reg, use("PLAIN")), "0/0"), (CTL(start), "0/0"),
              (CTL(start), REFUSED)),
        batch("start-without-consumer", (CTL(start), "2/2488")),
    ]  # fmt: skip
    return scripts


def STAT(kind: int = 0, sts: bytes | None = None):
    return ("STAT", str(kind), (sts if sts is not None else mqsts()).hex())


def mqsts(strucid: str = "STAT", version: int = 1, fill: int = 7) -> bytes:
    """An MQSTS (224 bytes) whose codes, counts and ObjectType hold `fill`, so that what MQSTAT writes shows."""
    return _c(strucid, 4) + _l(version) + _l(fill) * 6 + b"Q" * 192


def _stat_scripts() -> list:
    """W6 (#11407): MQSTAT of MQSTAT_TYPE_ASYNC_ERROR; another Type, StrucId or version is refused."""
    faults = [{"call": "MQSTAT", "nth": 2, "reason": 2009}]
    scripts = [
        (
            "stat-batch",
            {**state(q("A"), mode="batch"), "faults": faults},
            [
                (STAT(), "2/2018"),  # before MQCONN; the first MQSTAT call
                (("CONN", "-"), "0/0"),
                (STAT(), "2/2009"),  # planned: the MQSTS is left alone
                (STAT(), "0/0"),
                (("HCONN", "7"), None),
                (STAT(), "2/2018"),
            ],
        ),
        ("stat-cics", state(q("A")), [(STAT(), "0/0"), (("HCONN", "7"), None), (STAT(), "2/2018")]),
    ]
    refused = {
        "type": STAT(1),
        "strucid": STAT(sts=mqsts(strucid="STS ")),
        "version": STAT(sts=mqsts(version=2)),
    }
    return scripts + [(f"stat-{k}-refused", state(q("A")), [(step, REFUSED)]) for k, step in refused.items()]


def CRTMH(cmho: bytes):
    return ("CRTMH", cmho.hex())


def mqcmho(strucid: bytes) -> bytes:
    """An MQCMHO (12 bytes): StrucId, version 1, options 0."""
    return strucid + _l(1) + _l(0)


HANDLE_VERBS = ("MQDLTMH", "MQSETMP", "MQINQMP", "MQDLTMP", "MQMHBUF", "MQBUFMH")


def _handle_scripts() -> list:
    """W6 (#11608): no message handle is ever made. MQCRTMH only fails (an MQCMHO whose StrucId is not 'CMHO' is 2461
    and Hmsg is left alone); a 'CMHO' one, and each of the other six calls, stops the run by name."""
    zero = bytes(12)  # what the estate's programs pass
    good = mqcmho(b"CMHO")
    faults = [{"call": "MQCRTMH", "nth": 2, "reason": 2009}]
    scripts = [
        (
            "handle-create-fails",
            {**state(q("A"), mode="batch"), "faults": faults},
            [
                (CRTMH(zero), "2/2018"),  # before MQCONN; the first MQCRTMH call
                (("CONN", "-"), "0/0"),
                (CRTMH(good), "2/2009"),  # planned: the call answers before the MQCMHO is read
                (CRTMH(zero), "2/2461"),
                (CRTMH(zero), "2/2461"),  # still no handle the second time
                (CRTMH(mqcmho(b"CMHX")), "2/2461"),
                (("HCONN", "7"), None),
                (CRTMH(zero), "2/2018"),
            ],
        )
    ]
    batch = {**state(q("A"), mode="batch")}
    connect = (("CONN", "-"), "0/0")
    scripts.append(("handle-create-valid-refused", batch, [connect, (CRTMH(good), REFUSED)]))
    return scripts + [(f"handle-{v.lower()}-refused", batch, [connect, (("HVERB", v), REFUSED)]) for v in HANDLE_VERBS]


SCRIPTS: list[tuple[str, dict, list[tuple[tuple[str, ...], str | None]]]] = [
    (
        "open-modes",
        state(q("A")),
        [
            (OPEN("A", INPUT_SHARED), "0/0"),
            (OPEN("A", OUTPUT), "0/0"),
            (OPEN("A", INPUT_AS_Q_DEF | OUTPUT | FIQ), "0/0"),
            (OPEN("A", INPUT_EXCLUSIVE), REFUSED),  # a second input handle beside an exclusive one: OBJECT_IN_USE
        ],
    ),
    (
        "open-errors",
        state(q("A")),
        [
            (OPEN("NOPE", INPUT_SHARED), "2/2085"),  # MQRC_UNKNOWN_OBJECT_NAME
            (OPEN("A", INPUT_SHARED | INPUT_EXCLUSIVE), "2/2046"),  # two MQOO_INPUT_*: MQRC_OPTIONS_ERROR
            (OPEN("A", 0), "2/2046"),  # neither input nor output
            (OPEN("A", OUTPUT | SAVE_ALL), "2/2046"),  # SAVE_ALL_CONTEXT without an input option
            (OPEN("A", INPUT_SHARED | PASS_ALL), "2/2046"),  # PASS_ALL_CONTEXT without MQOO_OUTPUT
            (OPEN("A", OUTPUT, qmgr="CSQ1"), "0/0"),  # this queue manager, named
        ],
    ),
    (
        "browse-and-under-cursor",  # W13: MQOO_BROWSE + BROWSE_FIRST / BROWSE_NEXT / MSG_UNDER_CURSOR
        state(q("A", "m1", "m2", "m3")),
        [
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(1, G_BROWSE_FIRST), "2/2036"),  # MQRC_NOT_OPEN_FOR_BROWSE
            (OPEN("A", BROWSE | INPUT_SHARED), "0/0"),
            (GET(2, G_UNDER_CURSOR | G_NOSYNC), "2/2034"),  # MQRC_NO_MSG_UNDER_CURSOR
            (GET(2, G_BROWSE_FIRST | G_SYNC), "2/2046"),  # BROWSE + SYNCPOINT invalid
            (GET(2, G_BROWSE_NEXT), "0/0"),  # no cursor yet -> behaves as BROWSE_FIRST (m1)
            (GET(2, G_BROWSE_NEXT), "0/0"),  # advances to m2
            (GET(2, G_UNDER_CURSOR | G_NOSYNC), "0/0"),  # destructively removes m2
            (GET(2, G_UNDER_CURSOR | G_NOSYNC), "2/2034"),  # cursor cleared
            (GET(2, G_BROWSE_FIRST), "0/0"),  # m1 still there
            (GET(2, G_BROWSE_NEXT), "0/0"),  # m3 (m2 was removed)
            (GET(2, G_BROWSE_NEXT), "2/2033"),  # end of queue
            (("END",), None),
        ],
    ),
    (
        "inquire-queue-attrs",  # W13: MQOO_INQUIRE + MQINQ depth, defaults, CCSID, names, errors, warnings
        state(q("A", "m1", "m2", priority=4, persistence=1)),
        [
            (OPEN("A", OUTPUT), "0/0"),
            (INQ(1, [3], 1, 0), "2/2038"),  # MQRC_NOT_OPEN_FOR_INQUIRE
            (OPEN("A", INQUIRE), "0/0"),
            (INQ(2, [], 0, 0, selcount=-1), "2/2065"),  # MQRC_SELECTOR_COUNT_ERROR
            (INQ(2, [3], -1, 0), "2/2021"),  # MQRC_INT_ATTR_COUNT_ERROR
            (INQ(2, [3], 1, -1), "2/2006"),  # MQRC_CHAR_ATTR_LENGTH_ERROR
            (INQ(2, [3, 6, 5, 20, 2, 2016, 2015], 5, 96), "0/0"),  # all 7 modelled selectors
            (INQ(2, [3, 6], 1, 0), "1/2022"),  # MQRC_INT_ATTR_COUNT_TOO_SMALL
            (INQ(2, [2016], 0, 10), "1/2008"),  # MQRC_CHAR_ATTRS_TOO_SHORT
            (INQ(2, [999], 1, 0), REFUSED),  # unmodelled selector
        ],
    ),
    (
        "inquire-max-q-depth",  # W13 (#11412): MQIA_MAX_Q_DEPTH (15) answers the case's stated max_depth, beside the depth
        state(q("A", "m1", "m2", max_depth=7)),
        [
            (OPEN("A", INQUIRE), "0/0"),
            (INQ(1, [3, 15], 2, 0), "0/0"),
            (INQ(1, [15, 3], 1, 0), "1/2022"),  # MQRC_INT_ATTR_COUNT_TOO_SMALL: one slot for two integer selectors
        ],
    ),
    (
        "inquire-max-q-depth-unstated-refused",  # no source gives MAXDEPTH's installation default: refused by name
        state(q("A", "m1")),
        [(OPEN("A", INQUIRE), "0/0"), (INQ(1, [15], 1, 0), REFUSED)],
    ),
    (
        "inquire-max-q-depth-below-depth-refused",  # MQPUT does not enforce MAXDEPTH (Q_FULL not modelled): no answer
        state(q("A", "m1", "m2", max_depth=1)),
        [(OPEN("A", INQUIRE), "0/0"), (INQ(1, [15], 1, 0), REFUSED)],
    ),
    ("open-remote-qmgr-refused", state(q("A")), [(OPEN("A", OUTPUT, qmgr="OTHER"), REFUSED)]),
    ("open-not-a-queue-refused", state(q("A")), [(OPEN("A", OUTPUT, objtype=5), REFUSED)]),
    (
        "od-v2-and-distlist-refused",  # W13: MQOD v2 with RecsPresent=0 ok; RecsPresent!=0 or v3 refused
        state(q("A")),
        [
            (OPEN("A", OUTPUT, version=2, recs=0), "0/0"),
            (OPEN("A", OUTPUT, version=2, recs=1), REFUSED),
        ],
    ),
    ("open-od-v3-refused", state(q("A")), [(OPEN("A", OUTPUT, version=3), REFUSED)]),
    (
        "get-fifo-and-empty",
        state(q("A", "one", "two")),
        [
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(1, G_NOSYNC), "0/0"),
            (GET(1, G_NOSYNC), "0/0"),
            (GET(1, G_NOSYNC), "2/2033"),  # MQRC_NO_MSG_AVAILABLE
            (GET(1, G_NOSYNC | G_WAIT, wait=5000), "2/2033"),  # no other producer: the wait ends empty (W2)
        ],
    ),
    (
        "get-wait-unlimited-refused",
        state(q("A")),
        [
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(1, G_WAIT, wait=-1), REFUSED),
        ],
    ),
    (
        "get-handle-errors",
        state(q("A", "x")),
        [
            (GET(7), "2/2019"),  # MQRC_HOBJ_ERROR
            (OPEN("A", OUTPUT), "0/0"),
            (GET(1), "2/2037"),  # MQRC_NOT_OPEN_FOR_INPUT
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(2, G_SYNC | G_NOSYNC), "2/2046"),
            (GET(2, buflen=-1), "2/2005"),  # MQRC_BUFFER_LENGTH_ERROR
            (CLOSE(2), "0/0"),
            (GET(2), "2/2019"),
            (CLOSE(2), "2/2019"),  # a closed handle
        ],
    ),
    (
        "browse-lock",  # W14: LOCK / UNLOCK / BROWSE_MSG_UNDER_CURSOR, one lock a handle, hidden from the others
        state(q("A", "m1", "m2", "m3")),
        [
            (OPEN("A", BROWSE | INPUT_SHARED), "0/0"),
            (OPEN("A", BROWSE | INPUT_SHARED), "0/0"),
            (GET(1, G_LOCK | G_NOSYNC), "2/2046"),  # LOCK without a browse option
            (GET(1, G_UNLOCK), "1/2209"),  # MQRC_NO_MSG_LOCKED, a warning
            (GET(1, G_UNLOCK | G_SYNC), "2/2046"),
            (GET(1, G_BROWSE_CURSOR), "2/2034"),  # no browse since the open
            (GET(1, G_BROWSE_FIRST | G_LOCK), "0/0"),  # m1, locked
            (GET(2, G_BROWSE_FIRST), "0/0"),  # m2: m1 is hidden from the other handle
            (GET(1, G_BROWSE_CURSOR | G_LOCK), "0/0"),  # m1 again, still locked
            (GET(2, G_BROWSE_NEXT), "0/0"),  # m3
            (GET(2, G_BROWSE_NEXT), "2/2033"),
            (GET(1, G_UNLOCK), "0/0"),
            (GET(1, G_UNLOCK), "1/2209"),
            (GET(1, G_BROWSE_CURSOR | G_LOCK), "0/0"),
            (GET(1, G_BROWSE_CURSOR), "0/0"),  # without LOCK: unlocked
            (GET(1, G_UNLOCK), "1/2209"),
            (GET(1, G_BROWSE_FIRST | G_LOCK), "0/0"),
            (GET(1, G_UNDER_CURSOR | G_NOSYNC), "0/0"),  # the locked m1 is removed, and its lock with it
            (GET(1, G_UNLOCK), "1/2209"),
            (GET(1, G_BROWSE_FIRST | G_LOCK), "0/0"),  # m2
            (GET(1, G_BROWSE_NEXT), "0/0"),  # m3: a completed browse releases the lock
            (GET(1, G_UNLOCK), "1/2209"),
            (GET(1, G_BROWSE_FIRST | G_LOCK), "0/0"),  # m2
            (GET(1, G_BROWSE_NEXT | G_LOCK), "0/0"),  # m3, the lock moves
            (GET(1, G_BROWSE_NEXT), "2/2033"),  # nothing left: unlocked too
            (GET(1, G_UNLOCK), "1/2209"),
            (GET(2, G_BROWSE_FIRST), "0/0"),  # m2
            (GET(1, G_BROWSE_FIRST | G_LOCK), "0/0"),  # handle 1 locks what handle 2's cursor is on
            (GET(2, G_UNDER_CURSOR | G_NOSYNC), "2/2034"),
            (CLOSE(1), "0/0"),  # releases the lock
            (GET(2, G_UNDER_CURSOR | G_NOSYNC), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "browse-cursor-stays",  # W14: neither a destructive get nor a truncation-failed browse moves it
        state(q("A", "m1", "m2", "abcdefghij")),
        [
            (OPEN("A", BROWSE | INPUT_SHARED), "0/0"),
            (GET(1, G_BROWSE_FIRST), "0/0"),
            (GET(1, G_BROWSE_NEXT), "0/0"),  # m2
            (GET(1, G_UNDER_CURSOR | G_NOSYNC), "0/0"),
            (GET(1, G_BROWSE_NEXT | G_LOCK, buflen=4), "1/2080"),  # no move, no lock
            (GET(1, G_UNLOCK), "1/2209"),
            (GET(1, G_BROWSE_NEXT), "0/0"),  # the long one, not m1
            (GET(1, G_BROWSE_NEXT), "2/2033"),
            (("END",), None),
        ],
    ),
    (
        "browse-mark-handle",  # W15: a handle's own marks; UNMARKED skips them; a non-browse get ends them
        state(q("A", "m1", "m2")),
        [
            (OPEN("A", BROWSE | INPUT_SHARED), "0/0"),
            (OPEN("A", BROWSE | INPUT_SHARED), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_MARK, buflen=1), "1/2080"),  # a failed browse marks nothing
            (GET(1, G_BROWSE_FIRST | G_UNMARKED | G_MARK), "0/0"),  # m1
            (GET(1, G_BROWSE_NEXT | G_UNMARKED | G_MARK), "0/0"),  # m2
            (GET(1, G_BROWSE_FIRST | G_UNMARKED), "2/2033"),
            (GET(2, G_BROWSE_FIRST | G_UNMARKED), "0/0"),  # handle 1's marks are not handle 2's
            (GET(1, G_BROWSE_FIRST), "0/0"),  # a plain browse still sees a marked message
            (GET(1, G_BROWSE_CURSOR | G_UNMARK), "0/0"),
            (GET(1, G_BROWSE_CURSOR | G_UNMARK), "0/0"),  # unmarking an unmarked message succeeds
            (GET(1, G_BROWSE_FIRST | G_UNMARKED), "0/0"),
            (GET(2, G_BROWSE_FIRST | G_MARK), "0/0"),  # m1
            (GET(2, G_BROWSE_NEXT | G_MARK), "0/0"),  # m2
            (GET(2, G_BROWSE_FIRST | G_UNMARKED), "2/2033"),
            (GET(2, G_SYNC), "0/0"),  # m1 got, then backed out: its marks are gone
            (("UOW", "1"), None),
            (GET(2, G_BROWSE_FIRST | G_UNMARKED), "0/0"),
            (CLOSE(1), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "browse-mark-co-op",  # W15: the cooperating set's marks, kept until its last handle closes
        state(q("A", "m1", "m2")),
        [
            (OPEN("A", CO_OP | INPUT_SHARED), "2/2046"),  # CO_OP without BROWSE
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (OPEN("A", BROWSE), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_MARK_CO), "0/0"),  # m1
            (GET(2, G_BROWSE_FIRST | G_UNMARKED | G_MARK_CO | G_MARK), "0/0"),  # m2
            (GET(1, G_BROWSE_FIRST | G_UNMARKED), "2/2033"),
            (GET(3, G_BROWSE_FIRST | G_UNMARKED), "0/0"),  # not one of the set
            (GET(2, G_BROWSE_FIRST), "0/0"),
            (GET(2, G_BROWSE_CURSOR | G_UNMARK_CO), "0/0"),  # m1
            (GET(2, G_BROWSE_CURSOR | G_UNMARK_CO), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_UNMARKED | G_MARK_CO), "0/0"),  # m1
            (CLOSE(1), "0/0"),  # handle 2 is still of the set: the marks stay
            (GET(2, G_BROWSE_FIRST | G_UNMARKED), "2/2033"),
            (CLOSE(2), "0/0"),  # the last: the co-operative marks go
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (GET(4, G_BROWSE_FIRST | G_UNMARKED), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "browse-mark-options-invalid",  # W15: IBM's MQRC_OPTIONS_ERROR combinations
        state(q("A", "m1")),
        [
            (OPEN("A", BROWSE | CO_OP | INPUT_SHARED), "0/0"),
            (GET(1, G_MARK | G_NOSYNC), "2/2046"),
            (GET(1, G_MARK_CO | G_NOSYNC), "2/2046"),
            (GET(1, G_UNMARK | G_NOSYNC), "2/2046"),
            (GET(1, G_UNMARK_CO | G_NOSYNC), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_MARK | G_LOCK), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARKED | G_LOCK), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK_CO | G_MARK_CO), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK_CO | G_UNMARKED), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK_CO | G_UNMARK), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK | G_MARK_CO), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK | G_UNMARKED), "2/2046"),
            (GET(1, G_UNLOCK | G_MARK), "2/2046"),
            (("END",), None),
        ],
    ),
    (
        "browse-mark-handle",  # W15: a handle's own marks; UNMARKED skips them; a non-browse get ends them
        state(q("A", "m1", "m2")),
        [
            (OPEN("A", BROWSE | INPUT_SHARED), "0/0"),
            (OPEN("A", BROWSE | INPUT_SHARED), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_MARK, buflen=1), "1/2080"),  # a failed browse marks nothing
            (GET(1, G_BROWSE_FIRST | G_UNMARKED | G_MARK), "0/0"),  # m1
            (GET(1, G_BROWSE_NEXT | G_UNMARKED | G_MARK), "0/0"),  # m2
            (GET(1, G_BROWSE_FIRST | G_UNMARKED), "2/2033"),
            (GET(2, G_BROWSE_FIRST | G_UNMARKED), "0/0"),  # handle 1's marks are not handle 2's
            (GET(1, G_BROWSE_FIRST), "0/0"),  # a plain browse still sees a marked message
            (GET(1, G_BROWSE_CURSOR | G_UNMARK), "0/0"),
            (GET(1, G_BROWSE_CURSOR | G_UNMARK), "0/0"),  # unmarking an unmarked message succeeds
            (GET(1, G_BROWSE_FIRST | G_UNMARKED), "0/0"),
            (GET(2, G_BROWSE_FIRST | G_MARK), "0/0"),  # m1
            (GET(2, G_BROWSE_NEXT | G_MARK), "0/0"),  # m2
            (GET(2, G_BROWSE_FIRST | G_UNMARKED), "2/2033"),
            (GET(2, G_SYNC), "0/0"),  # m1 got, then backed out: its marks are gone
            (("UOW", "1"), None),
            (GET(2, G_BROWSE_FIRST | G_UNMARKED), "0/0"),
            (CLOSE(1), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "browse-mark-co-op",  # W15: the cooperating set's marks, kept until its last handle closes
        state(q("A", "m1", "m2")),
        [
            (OPEN("A", CO_OP | INPUT_SHARED), "2/2046"),  # CO_OP without BROWSE
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (OPEN("A", BROWSE), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_MARK_CO), "0/0"),  # m1
            (GET(2, G_BROWSE_FIRST | G_UNMARKED | G_MARK_CO | G_MARK), "0/0"),  # m2
            (GET(1, G_BROWSE_FIRST | G_UNMARKED), "2/2033"),
            (GET(3, G_BROWSE_FIRST | G_UNMARKED), "0/0"),  # not one of the set
            (GET(2, G_BROWSE_FIRST), "0/0"),
            (GET(2, G_BROWSE_CURSOR | G_UNMARK_CO), "0/0"),  # m1
            (GET(2, G_BROWSE_CURSOR | G_UNMARK_CO), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_UNMARKED | G_MARK_CO), "0/0"),  # m1
            (CLOSE(1), "0/0"),  # handle 2 is still of the set: the marks stay
            (GET(2, G_BROWSE_FIRST | G_UNMARKED), "2/2033"),
            (CLOSE(2), "0/0"),  # the last: the co-operative marks go
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (GET(4, G_BROWSE_FIRST | G_UNMARKED), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "browse-mark-options-invalid",  # W15: IBM's MQRC_OPTIONS_ERROR combinations
        state(q("A", "m1")),
        [
            (OPEN("A", BROWSE | CO_OP | INPUT_SHARED), "0/0"),
            (GET(1, G_MARK | G_NOSYNC), "2/2046"),
            (GET(1, G_MARK_CO | G_NOSYNC), "2/2046"),
            (GET(1, G_UNMARK | G_NOSYNC), "2/2046"),
            (GET(1, G_UNMARK_CO | G_NOSYNC), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_MARK | G_LOCK), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARKED | G_LOCK), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK_CO | G_MARK_CO), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK_CO | G_UNMARKED), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK_CO | G_UNMARK), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK | G_MARK_CO), "2/2046"),
            (GET(1, G_BROWSE_FIRST | G_UNMARK | G_UNMARKED), "2/2046"),
            (GET(1, G_UNLOCK | G_MARK), "2/2046"),
            (("END",), None),
        ],
    ),
    (
        "get-truncation",
        state(q("A", "abcdefghij")),
        [
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(1, G_NOSYNC, buflen=4), "1/2080"),  # MQRC_TRUNCATED_MSG_FAILED: MQCC_WARNING, the message stays
            (GET(1, G_NOSYNC | G_TRUNC, buflen=4), "1/2079"),  # MQRC_TRUNCATED_MSG_ACCEPTED: removed
            (GET(1, G_NOSYNC), "2/2033"),
            (("END",), None),
        ],
    ),
    (
        "get-zero-length-buffer",
        state(q("A", "")),
        [
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(1, G_NOSYNC, buflen=0), "0/0"),
        ],
    ),
    (
        "get-match-msgid-and-correlid",  # W13: MsgId/CorrelId matching (v1 & v2 MatchOptions) + NEW_MSG_ID/NEW_CORREL_ID
        state(q("A")),
        [
            (OPEN("A", OUTPUT | INPUT_SHARED), "0/0"),
            (PUT(1, "first", P_NOSYNC, m=md(format="MQSTR", msgid=b"ID1", correlid=b"COR1")), "0/0"),
            (PUT(1, "second", P_NOSYNC, m=md(format="MQSTR", msgid=b"ID2", correlid=b"COR2")), "0/0"),
            (PUT(1, "third", P_NOSYNC | P_NEW_MSG_ID | P_NEW_CORREL_ID, m=md(format="MQSTR", msgid=b"OLD")), "0/0"),
            (GET(1, G_NOSYNC, m=md(correlid=b"COR2")), "0/0"),  # matches second by CorrelId
            (GET(1, G_NOSYNC, m=md(msgid=b"MISSING")), "2/2033"),  # no match
            (GET(1, G_NOSYNC, m=md(msgid=b"ID1"), gversion=2, match=1), "0/0"),  # v2 MATCH_MSG_ID
            (GET(1, G_NOSYNC, m=md(msgid=b"IGNORED"), gversion=2, match=0), "0/0"),  # v2 MQMO_NONE gets third
            (("END",), None),
        ],
    ),
    (
        "mark-co-op-without-co-op-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE), "0/0"), (GET(1, G_BROWSE_FIRST | G_MARK_CO), REFUSED)],
    ),
    (
        "unmark-co-op-without-co-op-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE), "0/0"), (GET(1, G_BROWSE_FIRST | G_UNMARK_CO), REFUSED)],
    ),
    (
        "unmarked-destructive-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE | INPUT_SHARED), "0/0"), (GET(1, G_UNMARKED | G_NOSYNC), REFUSED)],
    ),
    (
        "unmarked-under-cursor-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE), "0/0"), (GET(1, G_BROWSE_CURSOR | G_UNMARKED), REFUSED)],
    ),
    (
        "mark-and-unmark-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE), "0/0"), (GET(1, G_BROWSE_FIRST | G_MARK | G_UNMARK), REFUSED)],
    ),
    (
        "mark-co-op-twice-refused",  # MQRC_MSG_MARKED_BROWSE_CO_OP: its number is not confirmed, so no answer
        state(q("A", "x")),
        [
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_MARK_CO), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_MARK_CO), REFUSED),
        ],
    ),
    (
        "mark-co-op-without-co-op-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE), "0/0"), (GET(1, G_BROWSE_FIRST | G_MARK_CO), REFUSED)],
    ),
    (
        "unmark-co-op-without-co-op-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE), "0/0"), (GET(1, G_BROWSE_FIRST | G_UNMARK_CO), REFUSED)],
    ),
    (
        "unmarked-destructive-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE | INPUT_SHARED), "0/0"), (GET(1, G_UNMARKED | G_NOSYNC), REFUSED)],
    ),
    (
        "unmarked-under-cursor-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE), "0/0"), (GET(1, G_BROWSE_CURSOR | G_UNMARKED), REFUSED)],
    ),
    (
        "mark-and-unmark-refused",
        state(q("A", "x")),
        [(OPEN("A", BROWSE), "0/0"), (GET(1, G_BROWSE_FIRST | G_MARK | G_UNMARK), REFUSED)],
    ),
    (
        "mark-co-op-twice-refused",  # MQRC_MSG_MARKED_BROWSE_CO_OP: its number is not confirmed, so no answer
        state(q("A", "x")),
        [
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_MARK_CO), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_MARK_CO), REFUSED),
        ],
    ),
    ("get-gmo-v3-refused", state(q("A", "x")), [(OPEN("A", INPUT_SHARED), "0/0"), (GET(1, gversion=3), REFUSED)]),
    (
        "get-convert-same-ccsid",
        state(q("A", "x")),
        [
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(1, G_CONVERT), "0/0"),  # MQCCSI_Q_MGR is the message's own: a no-op
        ],
    ),
    (
        "get-convert-other-ccsid-refused",
        state(q("A", "x")),
        [
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(1, G_CONVERT, m=md(ccsid=500)), REFUSED),
        ],
    ),
    (
        "priority-order",
        state(q("A")),
        [
            (OPEN("A", OUTPUT | INPUT_SHARED), "0/0"),
            (PUT(1, "low", P_NOSYNC, m=md(format="MQSTR", priority=1)), "0/0"),
            (PUT(1, "high", P_NOSYNC, m=md(format="MQSTR", priority=8)), "0/0"),
            (PUT(1, "high2", P_NOSYNC, m=md(format="MQSTR", priority=8)), "0/0"),
            (GET(1, G_NOSYNC), "0/0"),
            (GET(1, G_NOSYNC), "0/0"),
            (GET(1, G_NOSYNC), "0/0"),
        ],
    ),
    (
        "put-errors",
        state(q("A")),
        [
            (PUT(3, "x"), "2/2019"),
            (OPEN("A", INPUT_SHARED), "0/0"),
            (PUT(1, "x"), "2/2039"),  # NOT_OPEN_FOR_OUTPUT
            (OPEN("A", OUTPUT), "0/0"),
            (PUT(2, "x", P_SYNC | P_NOSYNC), "2/2046"),
            (PUT(2, "x", P_DEFAULT | P_NOCONTEXT), "2/2046"),
        ],
    ),
    # W20: MQRO_PASS_MSG_ID (128) and MQRO_PASS_CORREL_ID (64) act on a generated reply or report only, so a put keeps them
    *(
        (f"put-report-pass-{r}", state(q("A")), [(OPEN("A", OUTPUT), "0/0"), (PUT(1, "x", m=md(report=r)), "0/0")])
        for r in (64, 128, 192)
    ),
    # every other bit stays refused: PAN, COA, COD, exception, expiration, discard, and one beside a pass option
    *(
        (f"put-report-{r}-refused", state(q("A")), [(OPEN("A", OUTPUT), "0/0"), (PUT(1, "x", m=md(report=r)), REFUSED)])
        for r in (1, 0x100, 0x800, 0x01000000, 0x00200000, 0x08000000, 192 | 0x100)
    ),
    (
        "pmo-v2-and-distlist-refused",  # W13: MQPMO v2 with RecsPresent=0 ok; RecsPresent!=0 refused
        state(q("A")),
        [
            (OPEN("A", OUTPUT), "0/0"),
            (PUT(1, "x", P_NOSYNC, pversion=2, recs=0), "0/0"),
            (PUT(1, "y", P_NOSYNC, pversion=2, recs=1), REFUSED),
        ],
    ),
    ("put-pmo-v3-refused", state(q("A")), [(OPEN("A", OUTPUT), "0/0"), (PUT(1, "x", pversion=3), REFUSED)]),
    (
        "put-msgid-and-context",
        state(q("A", priority=3, persistence=1)),
        [
            (OPEN("A", OUTPUT), "0/0"),
            (PUT(1, "generated", P_DEFAULT | P_NOSYNC), "0/0"),  # MQMI_NONE: a MsgId is made, context set (W4, W8)
            (PUT(1, "given", P_NOCONTEXT | P_NOSYNC, m=md(format="MQSTR", msgid=b"MINE")), "0/0"),
            (PUT(1, "", P_NOSYNC), "0/0"),  # an empty message; no context option is DEFAULT_CONTEXT
            (("END",), None),
        ],
    ),
    (
        "syncpoint-commit-and-backout",
        state(q("IN", "r1", "r2"), q("OUT")),
        [
            (OPEN("IN", INPUT_SHARED), "0/0"),
            (OPEN("OUT", OUTPUT | INPUT_SHARED), "0/0"),
            (GET(1, G_SYNC), "0/0"),
            (PUT(2, "reply1", P_SYNC), "0/0"),
            (GET(2, G_NOSYNC), "2/2033"),  # an uncommitted put is not available to a get, even the task's own
            (UOW(0), None),
            (GET(2, G_NOSYNC), "0/0"),  # committed: available
            (GET(1, G_SYNC), "0/0"),
            (PUT(2, "reply2", P_SYNC), "0/0"),
            (UOW(1), None),  # backed out: r2 back with BackoutCount 1, reply2 gone
            (GET(1, G_SYNC), "0/0"),
            (PUT(2, "reply3", P_NOSYNC), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "zos-default-is-syncpoint",
        state(q("IN", "r1"), q("OUT")),
        [
            (OPEN("IN", INPUT_SHARED), "0/0"),
            (OPEN("OUT", OUTPUT), "0/0"),
            (GET(1, 0), "0/0"),
            (PUT(2, "x", 0), "0/0"),
            (UOW(1), None),
            (("END",), None),  # both in the unit of work
        ],
    ),
    (
        "put1",
        state(q("A")),
        [
            (PUT1("A", "one", P_NOSYNC), "0/0"),
            (PUT1("NOPE", "x"), "2/2085"),
            (PUT1("A", "two", P_SYNC), "0/0"),
            (UOW(1), None),
            (("END",), None),
        ],
    ),
    ("close-options-refused", state(q("A")), [(OPEN("A", OUTPUT), "0/0"), (CLOSE(1, 1), REFUSED)]),
    (
        "hconn-invalid",  # W10: an Hconn that is not MQHC_DEF_HCONN is MQRC_HCONN_ERROR on every call, not a refusal
        state(q("A", "x")),
        [
            (OPEN("A", OUTPUT | INPUT_SHARED), "0/0"),
            (("HCONN", "5"), None),
            (OPEN("A", OUTPUT), "2/2018"),
            (CLOSE(1), "2/2018"),
            (GET(1, G_NOSYNC), "2/2018"),
            (PUT(1, "x", P_NOSYNC), "2/2018"),
            (PUT1("A", "x", P_NOSYNC), "2/2018"),
            (("DISC",), "2/2018"),
            (("HCONN", "0"), None),
            (GET(1, G_NOSYNC), "0/0"),  # the failed calls changed nothing: the handle is open, the message still there
            (("END",), None),
        ],
    ),
    (
        "conn-and-disc",  # W10: CICS accepts both; MQDISC has no effect; a repeated MQCONN is MQRC_ALREADY_CONNECTED
        state(q("A", "x")),
        [
            (("CONN", "ANYNAME"), "0/0"),  # QMgrName is ignored under CICS: any value
            (("CONN", "CSQ1"), "1/2002"),  # MQCC_WARNING, the same handle
            (OPEN("A", INPUT_SHARED), "0/0"),
            (("DISC",), "0/0"),  # no effect: the open handle stays, the get still works
            (GET(1, G_NOSYNC), "0/0"),
            (("CONN", "CSQ1"), "1/2002"),  # still connected: MQDISC did not disconnect
            (("DISC",), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "conn-without-connect",  # W10: CICS needs no MQCONN: MQDISC with the default handle is accepted
        state(q("A")),
        [(("DISC",), "0/0"), (OPEN("A", OUTPUT), "0/0")],
    ),
    (
        "cics-cmit-back-env-error",  # W11: under CICS, MQCMIT and MQBACK fail with MQRC_ENVIRONMENT_ERROR (2012)
        state(q("A", "x")),
        [
            (OPEN("A", INPUT_SHARED | OUTPUT), "0/0"),
            (GET(1, G_SYNC), "0/0"),
            (PUT(1, "y", P_SYNC), "0/0"),
            (("CMIT",), "2/2012"),
            (("BACK",), "2/2012"),
            (GET(1, G_NOSYNC), "2/2033"),  # pending put still invisible; pending get not backed out
            (UOW(1), None),  # CICS rollback still restores x and drops y
            (("END",), None),
        ],
    ),
    (
        "batch-conn-and-hconn",  # W11: batch requires MQCONN, checks QMgrName, closes handles & invalidates Hconn on MQDISC
        state(q("A", "x"), mode="batch"),
        [
            (OPEN("A", INPUT_SHARED), "2/2018"),  # Hconn 0 not valid before MQCONN
            (PUT1("A", "z", P_NOSYNC), "2/2018"),
            (("DISC",), "2/2018"),
            (("CMIT",), "2/2018"),
            (("BACK",), "2/2018"),
            (("CONN", "OTHER"), "2/2058"),  # MQRC_Q_MGR_NAME_ERROR, Hconn -> -1
            (("CONN", "-"), "0/0"),  # blank QMgrName = default, Hconn -> 1
            (("CONN", "CSQ1"), "1/2002"),  # repeat while connected: MQRC_ALREADY_CONNECTED, same handle
            (OPEN("A", INPUT_SHARED), "0/0"),
            (("HCONN", "99"), None),
            (GET(1, G_NOSYNC), "2/2018"),
            (("HCONN", "1"), None),
            (("DISC",), "0/0"),  # closes hobj 1, commits UOW, Hconn -> -1
            (("HCONN", "1"), None),
            (GET(1, G_NOSYNC), "2/2018"),  # stale handle after MQDISC
            (("DISC",), "2/2018"),
            (("CONN", "CSQ1"), "0/0"),  # reconnect: new handle 2
            (GET(1, G_NOSYNC), "2/2019"),  # hobj 1 was closed by MQDISC (MQRC_HOBJ_ERROR)
            (("END",), None),
        ],
    ),
    (
        "batch-disc-ends-marks",  # W15: MQDISC without MQCLOSE ends the handle's and the cooperating set's marks
        state(q("A", "m1"), mode="batch"),
        [
            (("CONN", "CSQ1"), "0/0"),
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_MARK_CO | G_MARK), "0/0"),
            (GET(1, G_BROWSE_FIRST | G_UNMARKED), "2/2033"),
            (("DISC",), "0/0"),
            (("CONN", "CSQ1"), "0/0"),
            (OPEN("A", BROWSE | CO_OP), "0/0"),
            (GET(2, G_BROWSE_FIRST | G_UNMARKED), "0/0"),  # m1 is unmarked again
            (("END",), None),
        ],
    ),
    (
        "batch-cmit-and-back",  # W11: MQCMIT commits local UOW, MQBACK reinstates gets (BackoutCount+1) and drops puts
        state(q("IN", "r1", "r2"), q("OUT"), mode="batch"),
        [
            (("CONN", "CSQ1"), "0/0"),
            (("CMIT",), "0/0"),  # no open UOW: harmless no-op
            (("BACK",), "0/0"),  # no open UOW: harmless no-op
            (OPEN("IN", INPUT_SHARED), "0/0"),
            (OPEN("OUT", OUTPUT | INPUT_SHARED), "0/0"),
            (GET(1, G_SYNC), "0/0"),
            (PUT(2, "reply1", P_SYNC), "0/0"),
            (GET(2, G_NOSYNC), "2/2033"),  # uncommitted put invisible
            (("CMIT",), "0/0"),
            (GET(2, G_NOSYNC), "0/0"),  # committed put available (PutApplType MQAT_MVS = 2)
            (GET(1, G_SYNC), "0/0"),
            (PUT(2, "reply2", P_SYNC), "0/0"),
            (("BACK",), "0/0"),  # r2 back with BackoutCount 1, reply2 dropped
            (GET(1, G_SYNC), "0/0"),
            (PUT(2, "reply3", P_SYNC), "0/0"),
            (("CMIT",), "0/0"),
            (("DISC",), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "batch-disc-commits-and-closes",  # W11: MQDISC commits open UOW (usage 2a) and closes open handles (usage 1)
        state(q("IN", "r1"), q("OUT"), mode="batch"),
        [
            (("CONN", "CSQ1"), "0/0"),
            (OPEN("IN", INPUT_SHARED), "0/0"),
            (OPEN("OUT", OUTPUT), "0/0"),
            (GET(1, G_SYNC), "0/0"),
            (PUT(2, "committed-by-disc", P_SYNC), "0/0"),
            (("DISC",), "0/0"),
            (("CONN", "CSQ1"), "0/0"),
            (CLOSE(1), "2/2019"),  # already closed by MQDISC
            (CLOSE(2), "2/2019"),
            (OPEN("OUT", INPUT_SHARED), "0/0"),
            (GET(3, G_NOSYNC), "0/0"),  # message committed by MQDISC is visible
            (("END",), None),
        ],
    ),
    (
        "batch-normal-end-commits",  # W11: normal end without MQDISC commits open UOW (usage 2b)
        state(q("IN", "r1"), q("OUT"), mode="batch"),
        [
            (("CONN", "CSQ1"), "0/0"),
            (OPEN("IN", INPUT_SHARED), "0/0"),
            (OPEN("OUT", OUTPUT), "0/0"),
            (GET(1, G_SYNC), "0/0"),
            (PUT(2, "committed-by-end", P_SYNC), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "batch-abend-backs-out",  # W11: abnormal end without MQDISC backs out open UOW (usage 2c)
        state(q("IN", "r1"), q("OUT"), mode="batch"),
        [
            (("CONN", "CSQ1"), "0/0"),
            (OPEN("IN", INPUT_SHARED), "0/0"),
            (OPEN("OUT", OUTPUT), "0/0"),
            (GET(1, G_SYNC), "0/0"),
            (PUT(2, "dropped-by-abend", P_SYNC), "0/0"),
            (UOW(1), None),
            (("END",), None),
        ],
    ),
    (
        "batch-connx-ok",  # W12: MQCONNX with MQCNO v1 and MQCNO_NONE connects like MQCONN
        state(q("A", "hi"), mode="batch"),
        [
            (CONNX("OTHER"), "2/2058"),
            (CONNX("-"), "0/0"),
            (CONNX("CSQ1"), "1/2002"),
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(1, G_NOSYNC), "0/0"),
            (("DISC",), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "cics-connx-ok",  # W12: MQCONNX under CICS behaves like CICS MQCONN (W10)
        state(q("A")),
        [
            (CONNX("ANY"), "0/0"),
            (CONNX("CSQ1"), "1/2002"),
            (("DISC",), "0/0"),
        ],
    ),
    ("connx-bad-strucid-refused", state(q("A"), mode="batch"), [(CONNX("CSQ1", strucid="BAD "), REFUSED)]),
    ("connx-v2-refused", state(q("A"), mode="batch"), [(CONNX("CSQ1", version=2), REFUSED)]),
    ("connx-options-refused", state(q("A"), mode="batch"), [(CONNX("CSQ1", options=1), REFUSED)]),
    (
        "batch-connx-tag-below-v3-fails",  # W12: a connection-tag option needs MQCNO version 3: the call fails
        state(q("A", "hi"), mode="batch"),
        [
            *[(CONNX("CSQ1", options=o, version=v), "2/2046") for o in (2, 4, 8, 16, 2 | 16) for v in (1, 2)],
            (CONNX("-", options=2, version=2), "2/2046"),  # a blank name is the default queue manager
            (CONNX("CSQ1"), "0/0"),  # no failed call left a connection behind
            (CONNX("CSQ1", options=2, version=2), "2/2046"),  # already connected: the option still fails the call
            (OPEN("A", INPUT_SHARED), "0/0"),
            (("END",), None),
        ],
    ),
    ("cics-connx-tag-below-v3-fails", state(q("A")), [(CONNX("ANY", options=2, version=2), "2/2046")]),
    ("connx-tag-v3-refused", state(q("A"), mode="batch"), [(CONNX("CSQ1", options=2, version=3), REFUSED)]),
    ("connx-tag-mixed-refused", state(q("A"), mode="batch"), [(CONNX("CSQ1", options=2 | 1, version=2), REFUSED)]),
    ("connx-tag-v0-refused", state(q("A"), mode="batch"), [(CONNX("CSQ1", options=2, version=0), REFUSED)]),
    ("connx-tag-wrong-qmgr-refused", state(q("A"), mode="batch"), [(CONNX("OTHER", options=2, version=2), REFUSED)]),
    (
        "md-v2-put-and-get",  # W12: MQMD version 2 with default grouping fields succeeds on PUT and GET
        state(q("A")),
        [
            (OPEN("A", OUTPUT | INPUT_SHARED), "0/0"),
            (PUT(1, "v2msg", P_NOSYNC, m=md2(format="MQSTR")), "0/0"),
            (GET(1, G_NOSYNC, m=md2()), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "md-v2-grouped-and-segmented-puts",  # W16 (#11412): no MQPMO_LOGICAL_ORDER, the program states the flags
        state(q("A")),
        [
            (PUT1("A", "line 1", P_NOSYNC, m=md2(msgflags=8)), "0/0"),
            (PUT1("A", "line 2", P_NOSYNC, m=md2(msgflags=16, msgseqnumber=2)), "0/0"),
            (OPEN("A", OUTPUT), "0/0"),
            (PUT(1, "part 1", P_NOSYNC, m=md2(msgflags=2)), "0/0"),
            (PUT(1, "part 2", P_NOSYNC, m=md2(msgflags=4, offset=80, groupid="G1")), "0/0"),
            (PUT(1, "whole", P_NOSYNC, m=md2(msgflags=1, offset=80, msgseqnumber=7)), "0/0"),
            (PUT(1, "", P_NOSYNC, m=md2(msgflags=4)), "0/0"),  # an empty last segment is allowed
            (PUT(1, "plain", P_NOSYNC, m=md2()), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "md-v2-grouped-put-then-get",  # W16: a get with neither option returns the physical message
        state(q("A")),
        [
            (PUT1("A", "line 1", P_NOSYNC, m=md2(msgflags=8)), "0/0"),
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(1, G_NOSYNC, m=md2()), "0/0"),
        ],
    ),
    ("md-v2-fields-with-no-flags-refused", state(q("A")), [(PUT1("A", "x", m=md2(msgseqnumber=2)), REFUSED)]),
    ("md-v2-unknown-flag-refused", state(q("A")), [(PUT1("A", "x", m=md2(msgflags=32)), REFUSED)]),
    ("md-v2-seq-zero-refused", state(q("A")), [(PUT1("A", "x", m=md2(msgflags=8, msgseqnumber=0)), REFUSED)]),
    ("md-v2-offset-negative-refused", state(q("A")), [(PUT1("A", "x", m=md2(msgflags=2, offset=-1)), REFUSED)]),
    ("md-v2-empty-segment-refused", state(q("A")), [(PUT1("A", "", m=md2(msgflags=2)), REFUSED)]),
    (
        "logical-order-group",  # W16 (#11412): the queue manager sets GroupId, MsgSeqNumber and Offset
        state(q("A")),
        [
            (OPEN("A", OUTPUT), "0/0"),
            (_lput("m1", 8), "0/0"),
            (_lput("m2", 8), "0/0"),
            (_lput("out of order", 0), "2/2241"),  # nothing put, the group stays open
            (_lput("m3", 16), "0/0"),
            (_lput("n1", 16, groupid="stale", msgseqnumber=9, offset=-1), "0/0"),  # a new group: none of them read
            (_lput("plain", 0, groupid="stale", msgseqnumber=9), "0/0"),
            (PUT(1, "also plain", P_NOSYNC), "0/0"),  # no flags, nothing open: the option is not needed
            (CLOSE(1), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "logical-order-segments",  # MQSASGB's shape: 2242, MQBACK, then MQCLOSE warns
        state(q("A"), mode="batch"),
        [
            (("CONN", "CSQ1"), "0/0"),
            (OPEN("A", OUTPUT), "0/0"),
            (_lput("abcde", 2, P_SYNC), "0/0"),
            (_lput("out of order", 0, P_SYNC), "2/2242"),
            (_lput("fgh", 2, P_SYNC), "0/0"),
            (("BACK",), "0/0"),
            (CLOSE(1), "1/2242"),  # W16 ASSUMED: MQBACK leaves the message unterminated
            (OPEN("A", OUTPUT), "0/0"),
            (_lput("abcde", 2, h=2), "0/0"),
            (_lput("fgh", 2, h=2), "0/0"),
            (_lput("ij", 4, h=2), "0/0"),
            (_lput("whole", 4, h=2), "0/0"),  # a new message of one segment
            (CLOSE(2), "0/0"),
            (OPEN("A", OUTPUT), "0/0"),
            (_lput("m1", 8, h=3), "0/0"),
            (CLOSE(3), "1/2241"),
            (("END",), None),
        ],
    ),
    ("logical-order-put1-refused", state(q("A")), [(PUT1("A", "x", P_LOGICAL, m=md2(msgflags=8)), REFUSED)]),
    ("logical-order-md-v1-refused", state(q("A")), [(OPEN("A", OUTPUT), "0/0"), (PUT(1, "x", P_LOGICAL), REFUSED)]),
    *(
        (f"logical-order-{name}-refused", state(q("A")), [(OPEN("A", OUTPUT), "0/0"), *steps])
        for name, steps in (
            ("segmentation-allowed", [(_lput("x", 1), REFUSED)]),
            ("group-and-segment", [(_lput("x", 10), REFUSED)]),
            ("group-then-segment", [(_lput("x", 8), "0/0"), (_lput("y", 2), REFUSED)]),
            ("persistence-change", [(_lput("x", 8), "0/0"), (_lput("y", 8, persistence=1), REFUSED)]),
            ("syncpoint-change", [(_lput("x", 8), "0/0"), (_lput("y", 8, P_SYNC), REFUSED)]),
            ("then-interrupted", [(_lput("x", 8), "0/0"), (PUT(1, "y", P_NOSYNC), REFUSED)]),
            ("then-flags-without", [(_lput("x", 0), "0/0"), (PUT(1, "y", P_NOSYNC, m=md2(msgflags=8)), REFUSED)]),
            ("after-flags-without", [(PUT(1, "x", P_NOSYNC, m=md2(msgflags=8)), "0/0"), (_lput("y", 8), REFUSED)]),
        )
    ),
    (
        "put1-injected-warnings",  # W16: the warnings MQPUT1's page lists still put the message
        {
            **state(q("A")),
            "faults": [{"call": "MQPUT1", "nth": n, "reason": r} for n, r in enumerate((2241, 2242, 2049, 2051), 1)],
        },
        [
            (PUT1("A", "a", P_NOSYNC), "1/2241"),
            (PUT1("A", "b", P_NOSYNC), "1/2242"),
            (PUT1("A", "c", P_NOSYNC), "1/2049"),
            (PUT1("A", "d", P_NOSYNC), "2/2051"),
            (PUT1("NONE", "e", P_NOSYNC), "2/2085"),
            (("END",), None),
        ],
    ),
    (
        "set-def-priority-fails",  # W6 (#11412): MQSET on selector 6 is 2/2067 and changes nothing (inferred, ruled)
        state(q("A", priority=4)),
        [
            (OPEN("A", INQUIRE), "0/0"),
            (SET(1, [6]), "2/2040"),  # MQRC_NOT_OPEN_FOR_SET
            (OPEN("A", OO_SET), "0/0"),  # MQOO_SET is an access option of its own
            (INQ(1, [6], 1, 0), "0/0"),
            (SET(2, [6]), "2/2067"),  # MQRC_SELECTOR_ERROR
            (INQ(1, [6], 1, 0), "0/0"),  # the same priority as before
            (SET(9, [6]), "2/2019"),  # MQRC_HOBJ_ERROR
            (("HCONN", "7"), None),
            (SET(2, [6]), "2/2018"),  # MQRC_HCONN_ERROR
        ],
    ),
    ("set-settable-selector-refused", state(q("A")), [(OPEN("A", OO_SET), "0/0"), (SET(1, [10]), REFUSED)]),
    ("set-unknown-selector-refused", state(q("A")), [(OPEN("A", OO_SET), "0/0"), (SET(1, [999]), REFUSED)]),
    ("set-no-selector-refused", state(q("A")), [(OPEN("A", OO_SET), "0/0"), (SET(1, []), REFUSED)]),
    ("set-two-selectors-refused", state(q("A")), [(OPEN("A", OO_SET), "0/0"), (SET(1, [6, 6]), REFUSED)]),
]


def _grouped(data: str, flags: int, gid: str = "G", seq: int = 1, off: int = 0, **k) -> dict:
    """A message a queue holds with the version-2 MQMD fields a put gave it (W16)."""
    return {"data": data, "format": "MQSTR", "msgflags": flags, "groupid": gid, "msgseqnumber": seq, "offset": off, **k}


def _plain(data: str, **k) -> dict:
    return {"data": data, "format": "MQSTR", **k}


G_ALL_MSGS, G_ALL_SEGMENTS = 131072, 262144


def _availability_scripts(script, get, pair: list, segs: list, lo: int, lo_sync: int) -> list:
    """W16 (#11412): the ALL-AVAILABLE options, MQMO_MATCH_GROUP_ID (4) / MSG_SEQ_NUMBER (8), and a get without
    MQGMO_LOGICAL_ORDER inside a group."""
    all_msgs, all_segs = G_ALL_MSGS | G_NOSYNC, G_ALL_SEGMENTS | G_NOSYNC
    orphan = _grouped("orphan", 8, gid="I")
    broken = _grouped("tail", 4, gid="Z", off=3)
    three = [_grouped("g1", 8), _grouped("g2", 8, seq=2), _grouped("g3", 16, seq=3)]
    two_groups = [*pair, _grouped("h1", 16, gid="H"), _plain("p")]

    def match(want: str, opts: int, **fields) -> tuple:
        return get(want, G_NOSYNC, match=opts, m=md2(**fields))

    return [
        # an incomplete group is passed over; once a member is taken, the rest of its group is incomplete too
        script("all-msgs", [orphan, *pair, _plain("p")], get("0/0", all_msgs), get("0/0", all_msgs),
               get("2/2033", all_msgs), (CLOSE(1), "0/0")),
        script("all-msgs-logical", [orphan, *pair], get("0/0", lo | G_ALL_MSGS), get("0/0", lo | G_ALL_MSGS),
               get("2/2033", lo | G_ALL_MSGS), (CLOSE(1), "0/0")),
        script("all-msgs-missing-last", pair[:1], get("2/2033", all_msgs)),
        script("all-msgs-incomplete-message", segs[1:2], get("2/2033", all_msgs)),
        script("all-segments", [broken, segs[1], segs[0], _plain("p")], get("0/0", all_segs), get("0/0", all_segs),
               get("2/2033", all_segs)),
        script("all-segments-logical", [broken, *segs], get("0/0", lo | G_ALL_SEGMENTS),
               get("0/0", lo | G_ALL_SEGMENTS), get("0/0", lo | G_ALL_SEGMENTS), get("2/2033", lo | G_ALL_SEGMENTS)),
        script("all-segments-incomplete", segs[1:2], get("2/2033", all_segs)),
        script("match-group-and-sequence", two_groups, match("0/0", 12, groupid="H"),
               match("2/2033", 12, groupid="H"), match("0/0", 12, groupid="G", msgseqnumber=2)),
        script("match-group", two_groups, match("0/0", 4, groupid="H"), match("2/2033", 4, groupid="NOPE"),
               match("0/0", 4)),
        script("match-sequence", two_groups, match("0/0", 8, msgseqnumber=2), match("2/2033", 8, msgseqnumber=3)),
        script("mixed-get-warns", [*pair, _plain("p")], get("0/0"), get("1/2241", G_NOSYNC),
               get("0/0", G_NOSYNC), (CLOSE(1), "0/0")),
        script("mixed-get-then-physical", three, get("0/0"), get("1/2241", G_NOSYNC), get("0/0", G_NOSYNC),
               (CLOSE(1), "0/0")),
        script("mixed-get-then-logical", three, get("0/0"), get("1/2241", G_NOSYNC), get("0/0"), (CLOSE(1), "0/0")),
        script("mixed-get-leaves-group-open", three, get("0/0"), get("1/2241", G_NOSYNC), (CLOSE(1), "0/0")),
        script("mixed-get-segments", [segs[1], segs[0]], get("0/0"), get("1/2242", G_NOSYNC)),
        script("resume-a-group-in-the-middle", three, match("0/0", 8, msgseqnumber=2), get("0/0"),
               (CLOSE(1), "0/0")),
        script("mixed-get-backout", pair, get("0/0", lo_sync), (("CMIT",), "0/0"), get("1/2241", G_SYNC),
               (("BACK",), "0/0"), (CLOSE(1), "1/2241")),
    ]  # fmt: skip


def _logical_get_scripts() -> list:
    """W16 (#11412): MQGMO_LOGICAL_ORDER and MQGMO_COMPLETE_MSG. MQMF_SEGMENT 2, LAST_SEGMENT 4, MSG_IN_GROUP 8,
    LAST_MSG_IN_GROUP 16."""
    lo, lo_sync, whole = G_LOGICAL | G_NOSYNC, G_LOGICAL | G_SYNC, G_COMPLETE | G_NOSYNC
    opened = (OPEN("A", INPUT_SHARED | BROWSE), "0/0")

    def st(*msgs: dict) -> dict:
        return state(("A", {"priority": 0, "persistence": 0, "messages": list(msgs)}), mode="batch")

    def script(name: str, msgs: list, *steps) -> tuple:
        return (name, st(*msgs), [(("CONN", "CSQ1"), "0/0"), opened, *steps, (("END",), None)])

    def get(want: str, options: int = lo, **k) -> tuple:
        return (GET(1, options, **{"m": md2(), "gversion": 2, "match": 0, **k}), want)

    group = [_grouped("g2", 8, seq=2), _grouped("g1", 8), _grouped("h1", 16, gid="H"), _plain("plain"),
             _grouped("g3", 16, seq=3), _grouped("orphan", 8, gid="I", seq=2)]  # fmt: skip
    pair = [_grouped("g1", 8), _grouped("g2", 16, seq=2)]
    segs = [_grouped("def", 4, off=3), _grouped("abc", 2), _plain("plain")]
    persistent = [_grouped("abc", 2, persistence=1), _grouped("def", 4, off=3, persistence=1)]
    out = [
        script("logical-get-group", group, *[get("0/0") for _ in range(5)], get("2/2033"), (CLOSE(1), "0/0")),
        script(
            "logical-get-priority",
            [_grouped("low", 16, gid="L", priority=1), _grouped("high", 16, gid="H", priority=5)],
            get("0/0"),
            get("0/0"),
            get("2/2033"),
        ),  # fmt: skip
        script("logical-get-incomplete-group", group[1:2], get("0/0"), get("2/2033"), (CLOSE(1), "1/2241")),
        script("logical-get-incomplete-segments", segs[1:2], get("0/0"), get("2/2033"), (CLOSE(1), "1/2242")),
        script("logical-get-segments", segs, get("0/0"), get("0/0"), get("0/0"), get("2/2033"), (CLOSE(1), "0/0")),
        script(
            "logical-get-two-handles",
            [*pair, _grouped("k1", 16, gid="K")],
            get("0/0"),
            (OPEN("A", INPUT_SHARED), "0/0"),
            (GET(2, lo), "0/0"),
            get("0/0"),
            (CLOSE(2), "0/0"),
        ),
        script(
            "logical-get-match-first",
            [*group[1:2], _grouped("k1", 16, gid="K", msgid="ID-K")],
            get("0/0", m=md2(msgid=b"ID-K"), match=1),
            (CLOSE(1), "0/0"),
        ),  # fmt: skip
        script("logical-get-backout-to-the-start", pair, get("0/0", lo_sync), (("BACK",), "0/0"), (CLOSE(1), "0/0")),
        script(
            "logical-get-backout-inside-a-group",
            pair,
            get("0/0", lo_sync),
            (("CMIT",), "0/0"),
            get("0/0", lo_sync),
            (("BACK",), "0/0"),
            (CLOSE(1), "1/2241"),
        ),  # fmt: skip
        script(
            "logical-get-after-backout-refused", pair, get("0/0", lo_sync), (("BACK",), "0/0"), get(REFUSED, lo_sync)
        ),  # fmt: skip
        script("complete-msg-shuffled", segs, get("0/0", whole), get("0/0", whole), get("2/2033", whole)),
        script(
            "complete-msg-truncated",
            segs[:2],
            get("1/2080", whole, buflen=4),
            get("1/2079", whole | G_TRUNC, buflen=4),
            get("2/2033", whole),
        ),
        script("complete-msg-missing-segment", segs[1:2], get("2/2033", whole), (CLOSE(1), "0/0")),
        script("complete-msg-missing-first", segs[:1], get("2/2033", whole)),
        script(
            "complete-msg-backout",
            persistent,
            get("0/0", G_COMPLETE | G_SYNC),
            (("BACK",), "0/0"),
            get("0/0", G_COMPLETE | G_SYNC),
            (("CMIT",), "0/0"),
        ),  # fmt: skip
        script(
            "plain-get-of-grouped-and-segmented",
            [group[0], segs[1], group[2]],
            get("0/0", G_NOSYNC),
            get("0/0", G_NOSYNC),
            get("0/0", G_NOSYNC, gversion=1, m=md()),
        ),  # fmt: skip
    ]
    out += _availability_scripts(script, get, pair, segs, lo, lo_sync)
    refused = [
        ("logical-get-browse", pair, [get(REFUSED, G_LOGICAL | G_BROWSE_FIRST)]),
        ("complete-msg-browse", segs, [get(REFUSED, G_COMPLETE | G_BROWSE_FIRST)]),
        ("logical-get-and-complete", pair, [get(REFUSED, lo | G_COMPLETE)]),
        ("mixed-get-truncated", pair, [get("0/0"), get(REFUSED, G_NOSYNC | G_TRUNC, buflen=1)]),
        ("all-msgs-browse", pair, [get(REFUSED, G_ALL_MSGS | G_BROWSE_FIRST)]),
        ("match-offset", pair, [get(REFUSED, G_NOSYNC, match=16)]),
        ("match-token", pair, [get(REFUSED, G_NOSYNC, match=32)]),
        ("match-group-version-1-mqmd", pair, [get(REFUSED, G_NOSYNC, match=4, m=md())]),
        ("logical-get-syncpoint-change", pair, [get("0/0"), get(REFUSED, lo_sync)]),
        ("logical-get-match-inside", pair, [get("0/0"), get(REFUSED, m=md2(msgid=b"NOPE"), match=1)]),
        ("logical-get-segment-in-group", [_grouped("x", 10)], [get(REFUSED)]),
        ("complete-msg-persistent-no-uow", persistent, [get(REFUSED, whole)]),
        ("complete-msg-257-segments", [_grouped("x", 2, off=i) for i in range(257)], [get(REFUSED, whole)]),
    ]
    return out + [script(f"{name}-refused", msgs, *steps) for name, msgs, steps in refused]


SCRIPTS += _callback_scripts()
SCRIPTS += _delivery_scripts()
SCRIPTS += _logical_get_scripts()
SCRIPTS += _handle_scripts()

# ---- model queues and temporary dynamic queues (MQSAMDL): a made name is the DynamicQName prefix and a counter
_MODEL = ("M", {"model": "temporary", "priority": 0, "persistence": 0, "messages": []})
_MADE = "D.0000000000000001"
_OPEN_M = OPEN("M", INPUT_AS_Q_DEF, dynq="D.*")


def _dynamic(name: str, *steps) -> tuple:
    return name, state(q("A"), _MODEL), list(steps)


SCRIPTS += [
    _dynamic(
        "dynamic-queue-made-used-and-deleted",
        (_OPEN_M, "0/0"),
        (OPEN(_MADE, OUTPUT), "0/0"),
        (PUT(2, "reply", P_NOSYNC), "0/0"),
        (GET(1), "0/0"),
        (PUT(2, "left"), "0/0"),
        (CLOSE(2), "0/0"),
        (_OPEN_M, "0/0"),  # a second queue, the next name
        (OPEN("D.0000000000000002", OUTPUT), "0/0"),
        (CLOSE(4), "0/0"),
        (CLOSE(3, 2), "0/0"),  # MQCO_DELETE_PURGE
        (CLOSE(1, 1), "0/0"),  # MQCO_DELETE on the creating handle
        (OPEN(_MADE, OUTPUT), "2/2085"),
    ),
    _dynamic("dynamic-name-without-prefix-refused", (OPEN("M", INPUT_AS_Q_DEF, dynq="*"), REFUSED)),
    _dynamic("dynamic-name-without-star-refused", (OPEN("M", INPUT_AS_Q_DEF, dynq="FIXED.NAME"), REFUSED)),
    _dynamic(
        "delete-by-another-handle-refused", (_OPEN_M, "0/0"), (OPEN(_MADE, OUTPUT), "0/0"), (CLOSE(2, 1), REFUSED)
    ),
    _dynamic(
        "delete-while-open-elsewhere-refused", (_OPEN_M, "0/0"), (OPEN(_MADE, OUTPUT), "0/0"), (CLOSE(1), REFUSED)
    ),
    _dynamic(
        "persistent-put-on-temporary-queue-refused",
        (_OPEN_M, "0/0"),
        (OPEN(_MADE, OUTPUT), "0/0"),
        (PUT(2, "x", m=md(format="MQSTR", persistence=1)), REFUSED),
    ),
    _dynamic("put1-to-a-model-refused", (PUT1("M", "x"), REFUSED)),
]

C_DRIVER = r"""
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int MQOPEN(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQCLOSE(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQGET(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*,
          unsigned char*, unsigned char*);
int MQPUT(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*,
          unsigned char*);
int MQPUT1(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*,
           unsigned char*);
int MQCONN(unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQCONNX(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQDISC(unsigned char*, unsigned char*, unsigned char*);
int MQCMIT(unsigned char*, unsigned char*, unsigned char*);
int MQBACK(unsigned char*, unsigned char*, unsigned char*);
int MQSUB(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQSUBRQ(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQINQ(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*,
          unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQSET(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*,
          unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQCB(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*,
         unsigned char*);
int MQCTL(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQSTAT(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQCRTMH(unsigned char*, unsigned char*, unsigned char*, unsigned char*, unsigned char*);
int MQDLTMH(void);
int MQSETMP(void);
int MQINQMP(void);
int MQDLTMP(void);
int MQMHBUF(void);
int MQBUFMH(void);
void ggmq_uow_end(int);
typedef void (*ggmq_consumer_fn)(unsigned char *, unsigned char *, unsigned char *, unsigned char *, unsigned char *);
void ggmq_consumer(const char *, ggmq_consumer_fn);
static void hx(const unsigned char *p, int n) { for (int i = 0; i < n; i++) printf("%02X", p[i]); }
void ggcics_event(const char *line, const char *data, int len) {
    printf("EV %s", line);
    if (data) { printf(" data="); hx((const unsigned char *)data, len); }
    printf("\n");
}
static int unhex(const char *h, unsigned char *o) { int n = 0; unsigned v; if (!strcmp(h, "-")) return 0;
    while (h[0] && h[1] && sscanf(h, "%2x", &v) == 1) { o[n++] = (unsigned char)v; h += 2; } return n; }
static void l(unsigned char *p, int v) { p[0] = (unsigned char)((unsigned)v >> 24); p[1] = (unsigned char)((unsigned)v >> 16);
    p[2] = (unsigned char)((unsigned)v >> 8); p[3] = (unsigned char)v; }
static int g(const unsigned char *p) { return (int)((unsigned)p[0] << 24 | (unsigned)p[1] << 16 | (unsigned)p[2] << 8 | p[3]); }
static void consume(const char *name, unsigned char *hconn, unsigned char *md, unsigned char *gmo,
                    unsigned char *buffer, unsigned char *ctx) {
    unsigned char hobj[4], opt[4], cc[4], rc[4], desc[156], area = ctx[19];
    int len = g(ctx + 36), bl = g(ctx + 40);
    memcpy(hobj, ctx + 12, 4);
    printf("EV cb %s type=%d answer=%d/%d hobj=%d len=%d buflen=%d area=", name, g(ctx + 8), g(ctx + 24), g(ctx + 28),
           g(hobj), len, bl);
    hx(ctx + 16, 4);
    printf(" data=");
    if (buffer) hx(buffer, len < bl ? len : bl);
    printf("\n");
    ctx[19]++;
    l(cc, -9); l(rc, -9);
    if (!strcmp(name, "STOP") || !strcmp(name, "STOPSUS")) { l(opt, 4); MQCTL(hconn, opt, desc, cc, rc); }
    if (!strcmp(name, "SUSPEND") || !strcmp(name, "STOPSUS") || !strcmp(name, "SUSRES")) {
        l(opt, 65536); MQCTL(hconn, opt, desc, cc, rc);
    }
    if (!strcmp(name, "SUSRES")) { l(opt, 131072); MQCTL(hconn, opt, desc, cc, rc); }
    if (!strcmp(name, "START")) { l(opt, 2); MQCTL(hconn, opt, desc, cc, rc); }
    if (!strcmp(name, "DEREG")) { l(opt, 512); MQCB(hconn, opt, desc, hobj, md, gmo, cc, rc); }
    if (!strcmp(name, "SUSME")) { l(opt, 65536); MQCB(hconn, opt, desc, hobj, md, gmo, cc, rc); }
    if (!strcmp(name, "CLOSE")) { l(opt, 0); MQCLOSE(hconn, hobj, opt, cc, rc); }
    if (!strcmp(name, "COMMIT")) MQCMIT(hconn, cc, rc);
    if (!strcmp(name, "BACK") || (!strcmp(name, "BACKONCE") && area == 0)) MQBACK(hconn, cc, rc);
    if (!strcmp(name, "DISC")) MQDISC(hconn, cc, rc);
    if (!strcmp(name, "REREG")) {
        memset(desc, 0, sizeof desc);
        memcpy(desc, "CBD ", 4); l(desc + 4, 1); l(desc + 8, 1); memcpy(desc + 24, "PLAIN", 5); l(desc + 152, -1);
        l(opt, 256); MQCB(hconn, opt, desc, hobj, md, gmo, cc, rc);
    }
}
#define CONSUMER(N) \
    static void c_##N(unsigned char *h, unsigned char *m, unsigned char *o, unsigned char *b, unsigned char *x) { \
        consume(#N, h, m, o, b, x); \
    }
CONSUMER_LIST(CONSUMER)
int main(void) {
    static char line[100000], a[50000], b[2000], c[2000], d[50000];
    static unsigned char x1[50000], x2[2000], x3[2000], buf[50000];
    unsigned char hconn[4], opt[4], hobj[4], cc[4], rc[4], bl[4], dl[4];
    l(hconn, 0);
#define REGISTER(N) ggmq_consumer(#N, c_##N);
    CONSUMER_LIST(REGISTER)
    setvbuf(stdout, NULL, _IONBF, 0);
    while (fgets(line, sizeof line, stdin)) {
        char verb[16], e[512] = "";
        memset(a, 0, sizeof a); memset(b, 0, sizeof b); memset(c, 0, sizeof c); memset(d, 0, sizeof d);
        if (sscanf(line, "%15s %49999s %1999s %1999s %49999s", verb, a, b, c, d) < 1) continue;
        l(cc, -9); l(rc, -9);
        if (!strcmp(verb, "HCONN")) { l(hconn, atoi(a)); continue; }
        if (!strcmp(verb, "CONN")) {
            char qm[49]; memset(qm, ' ', 48);
            if (strcmp(a, "-") != 0) memcpy(qm, a, strlen(a) < 48 ? strlen(a) : 48);
            MQCONN((unsigned char *)qm, hconn, cc, rc);
            printf("CONN %d/%d hconn=%d\n", g(cc), g(rc), g(hconn)); continue;
        }
        if (!strcmp(verb, "CONNX")) {
            char qm[49]; memset(qm, ' ', 48);
            if (strcmp(a, "-") != 0) memcpy(qm, a, strlen(a) < 48 ? strlen(a) : 48);
            unhex(b, x1);
            MQCONNX((unsigned char *)qm, x1, hconn, cc, rc);
            printf("CONNX %d/%d hconn=%d\n", g(cc), g(rc), g(hconn)); continue;
        }
        if (!strcmp(verb, "SUB")) {
            unsigned char hsub[4];
            int n = unhex(a, x1); l(hobj, 0); l(hsub, 0);
            MQSUB(hconn, x1, hobj, hsub, cc, rc);
            printf("SUB %d/%d hobj=%d hsub=%d sd=", g(cc), g(rc), g(hobj), g(hsub)); hx(x1, n); printf("\n"); continue;
        }
        if (!strcmp(verb, "SUBRQ")) {
            unsigned char hsub[4];
            l(hsub, atoi(a)); l(opt, atoi(b)); int n = unhex(c, x1);
            MQSUBRQ(hconn, hsub, opt, x1, cc, rc);
            printf("SUBRQ %d/%d sro=", g(cc), g(rc)); hx(x1, n); printf("\n"); continue;
        }
        if (!strcmp(verb, "DISC")) { MQDISC(hconn, cc, rc); printf("DISC %d/%d hconn=%d\n", g(cc), g(rc), g(hconn)); continue; }
        if (!strcmp(verb, "CMIT")) { MQCMIT(hconn, cc, rc); printf("CMIT %d/%d\n", g(cc), g(rc)); continue; }
        if (!strcmp(verb, "BACK")) { MQBACK(hconn, cc, rc); printf("BACK %d/%d\n", g(cc), g(rc)); continue; }
        if (!strcmp(verb, "INQ") || !strcmp(verb, "SET")) {
            unsigned char sc_b[4], ic_b[4], cl_b[4], ia[256], ca[512];
            int h_v = atoi(a), sc_v = atoi(b), ic_v = atoi(d), cl_v = 0;
            sscanf(line, "%*s %*s %*s %*s %*s %d", &cl_v);
            l(hobj, h_v); l(sc_b, sc_v); l(ic_b, ic_v); l(cl_b, cl_v);
            unhex(c, x1);
            memset(ia, 0, sizeof ia); memset(ca, '.', sizeof ca);
            (verb[0] == 'S' ? MQSET : MQINQ)(hconn, hobj, sc_b, x1, ic_b, ia, cl_b, ca, cc, rc);
            printf("%s %d/%d ia=", verb, g(cc), g(rc)); hx(ia, ic_v > 0 ? ic_v * 4 : 0);
            printf(" ca="); hx(ca, cl_v > 0 ? cl_v : 0); printf("\n"); continue;
        }
        if (!strcmp(verb, "CB")) {
            l(hobj, atoi(a)); l(opt, atoi(b));
            memset(x1, 0, sizeof x1); memset(x2, 0, sizeof x2); memset(x3, 0, sizeof x3);
            sscanf(line, "%*s %*s %*s %*s %*s %511s", e);
            unhex(c, x1); unhex(d, x2); unhex(e, x3);
            MQCB(hconn, opt, x1, hobj, x2, x3, cc, rc);
            printf("CB %d/%d\n", g(cc), g(rc)); continue;
        }
        if (!strcmp(verb, "CTL")) { l(opt, atoi(a)); MQCTL(hconn, opt, x1, cc, rc); printf("CTL %d/%d\n", g(cc), g(rc)); continue; }
        if (!strcmp(verb, "STAT")) {
            l(opt, atoi(a)); int n = unhex(b, x1); MQSTAT(hconn, opt, x1, cc, rc);
            printf("STAT %d/%d sts=", g(cc), g(rc)); hx(x1, n); printf("\n"); continue;
        }
        if (!strcmp(verb, "CRTMH")) {
            unsigned char hmsg[8];
            memset(hmsg, 7, sizeof hmsg); unhex(a, x1);
            MQCRTMH(hconn, x1, hmsg, cc, rc);
            printf("CRTMH %d/%d hmsg=", g(cc), g(rc)); hx(hmsg, 8); printf("\n"); continue;
        }
        if (!strcmp(verb, "HVERB")) {  /* each of these stops the run */
            static const struct { const char *name; int (*call)(void); } calls[] = {
                {"MQDLTMH", MQDLTMH}, {"MQSETMP", MQSETMP}, {"MQINQMP", MQINQMP},
                {"MQDLTMP", MQDLTMP}, {"MQMHBUF", MQMHBUF}, {"MQBUFMH", MQBUFMH}};
            for (int i = 0; i < 6; i++) if (!strcmp(a, calls[i].name)) calls[i].call();
            printf("HVERB returned\n"); continue;
        }
        if (!strcmp(verb, "UOW")) { ggmq_uow_end(atoi(a)); printf("UOW\n"); continue; }
        if (!strcmp(verb, "END")) { exit(0); }
        if (!strcmp(verb, "OPEN")) {
            int n = unhex(a, x1); l(opt, atoi(b)); l(hobj, 0);
            MQOPEN(hconn, x1, opt, hobj, cc, rc);
            printf("OPEN %d/%d hobj=%d od=", g(cc), g(rc), g(hobj)); hx(x1, n); printf("\n");
        } else if (!strcmp(verb, "CLOSE")) {
            l(hobj, atoi(a)); l(opt, atoi(b));
            MQCLOSE(hconn, hobj, opt, cc, rc);
            printf("CLOSE %d/%d hobj=%d\n", g(cc), g(rc), g(hobj));
        } else if (!strcmp(verb, "GET")) {
            l(hobj, atoi(a)); int n1 = unhex(b, x2), n2 = unhex(c, x3), n = atoi(d); l(bl, n); l(dl, -7);
            memset(buf, '.', sizeof buf);
            MQGET(hconn, hobj, x2, x3, bl, buf, dl, cc, rc);
            printf("GET %d/%d datalen=%d buf=", g(cc), g(rc), g(dl)); hx(buf, n > 0 ? n : 0);
            printf(" md="); hx(x2, n1); printf(" gmo="); hx(x3, n2); printf("\n");
        } else if (!strcmp(verb, "PUT") || !strcmp(verb, "PUT1")) {
            int put1 = !strcmp(verb, "PUT1"), n0 = 0;
            if (put1) n0 = unhex(a, x1); else l(hobj, atoi(a));
            int n1 = unhex(b, x2), n2 = unhex(c, x3), n = unhex(d, buf); l(bl, n);
            if (put1) MQPUT1(hconn, x1, x2, x3, bl, buf, cc, rc); else MQPUT(hconn, hobj, x2, x3, bl, buf, cc, rc);
            printf("%s %d/%d md=", verb, g(cc), g(rc)); hx(x2, n1); printf(" pmo="); hx(x3, n2); printf("\n");
            (void)n0;
        }
    }
    return 0;
}
"""

JAVA_PROBE = r"""
import p.cobolrt.mq.QueueManager;
import p.cobolrt.mq.QueueManager.Ref;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.nio.file.Path;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;

public class Probe {
    static final String[] CONSUMERS = {__CONSUMERS__};
    static final HexFormat H = HexFormat.of().withUpperCase();
    static byte[] l(int v) { return new byte[] {(byte) (v >>> 24), (byte) (v >>> 16), (byte) (v >>> 8), (byte) v}; }
    static int g(byte[] b) { return (b[0] & 0xFF) << 24 | (b[1] & 0xFF) << 16 | (b[2] & 0xFF) << 8 | (b[3] & 0xFF); }
    static byte[] x(String h) { return h.equals("-") ? new byte[0] : H.parseHex(h); }
    static Ref r(byte[] b) { return new Ref(b, 0); }
    static void consume(QueueManager qm, String name, Ref hconn, Ref md, Ref gmo, Ref buffer, Ref ctx) {
        byte[] c = ctx.b(), hobj = java.util.Arrays.copyOfRange(c, 12, 16), cc = l(-9), rc = l(-9);
        int len = g(java.util.Arrays.copyOfRange(c, 36, 40)), bl = g(java.util.Arrays.copyOfRange(c, 40, 44));
        int area = c[19];
        System.out.println("EV cb " + name + " type=" + g(java.util.Arrays.copyOfRange(c, 8, 12)) + " answer="
                + g(java.util.Arrays.copyOfRange(c, 24, 28)) + "/" + g(java.util.Arrays.copyOfRange(c, 28, 32))
                + " hobj=" + g(hobj) + " len=" + len + " buflen=" + bl + " area=" + H.formatHex(c, 16, 20)
                + " data=" + (buffer.b().length == 0 ? "" : H.formatHex(buffer.b(), 0, Math.min(len, bl))));
        c[19]++;
        Ref none = r(new byte[0]), k = r(cc), s = r(rc), h = r(hobj);
        if (name.equals("STOP") || name.equals("STOPSUS")) qm.mqctl(hconn, r(l(4)), none, k, s);
        if (name.equals("SUSPEND") || name.equals("STOPSUS") || name.equals("SUSRES")) {
            qm.mqctl(hconn, r(l(65536)), none, k, s);
        }
        if (name.equals("SUSRES")) qm.mqctl(hconn, r(l(131072)), none, k, s);
        if (name.equals("START")) qm.mqctl(hconn, r(l(2)), none, k, s);
        if (name.equals("DEREG")) qm.mqcb(hconn, r(l(512)), none, h, md, gmo, k, s);
        if (name.equals("SUSME")) qm.mqcb(hconn, r(l(65536)), none, h, md, gmo, k, s);
        if (name.equals("CLOSE")) qm.mqclose(hconn, h, r(l(0)), k, s);
        if (name.equals("COMMIT")) qm.mqcmit(hconn, k, s);
        if (name.equals("BACK") || name.equals("BACKONCE") && area == 0) qm.mqback(hconn, k, s);
        if (name.equals("DISC")) qm.mqdisc(hconn, k, s);
        if (name.equals("REREG")) {
            byte[] d = new byte[156];
            System.arraycopy("CBD ".getBytes(java.nio.charset.StandardCharsets.ISO_8859_1), 0, d, 0, 4);
            System.arraycopy(l(1), 0, d, 4, 4);
            System.arraycopy(l(1), 0, d, 8, 4);
            System.arraycopy("PLAIN".getBytes(java.nio.charset.StandardCharsets.ISO_8859_1), 0, d, 24, 5);
            System.arraycopy(l(-1), 0, d, 152, 4);
            qm.mqcb(hconn, r(l(256)), r(d), h, md, gmo, k, s);
        }
    }
    public static void main(String[] a) throws Exception {
        QueueManager qm = new QueueManager(Path.of(a[0]), (kind, kv) -> {
            StringBuilder s = new StringBuilder("EV " + kind);
            String data = null;
            for (int i = 0; i < kv.length; i += 2) {
                if (kv[i].equals("data")) { data = (String) kv[i + 1]; continue; }
                s.append(' ').append(kv[i]).append('=').append(kv[i + 1]);
            }
            if (data != null) s.append(" data=").append(data);
            System.out.println(s);
        }, a[1], a[2]);
        byte[] hconn = l(0);
        for (String name : CONSUMERS) {
            qm.consumer(name, (h, md, gmo, buffer, ctx) -> consume(qm, name, h, md, gmo, buffer, ctx));
        }
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String line;
        try {
            while ((line = in.readLine()) != null) {
                String[] t = line.trim().split(" ");
                byte[] cc = l(-9), rc = l(-9);
                switch (t[0]) {
                    case "HCONN" -> hconn = l(Integer.parseInt(t[1]));
                    case "CONN" -> {
                        byte[] qmName = new byte[48];
                        java.util.Arrays.fill(qmName, (byte) ' ');
                        if (!t[1].equals("-")) {
                            byte[] raw = t[1].getBytes(java.nio.charset.StandardCharsets.ISO_8859_1);
                            System.arraycopy(raw, 0, qmName, 0, Math.min(raw.length, 48));
                        }
                        qm.mqconn(r(qmName), r(hconn), r(cc), r(rc));
                        System.out.println("CONN " + g(cc) + "/" + g(rc) + " hconn=" + g(hconn));
                    }
                    case "CONNX" -> {
                        byte[] qmName = new byte[48];
                        java.util.Arrays.fill(qmName, (byte) ' ');
                        if (!t[1].equals("-")) {
                            byte[] raw = t[1].getBytes(java.nio.charset.StandardCharsets.ISO_8859_1);
                            System.arraycopy(raw, 0, qmName, 0, Math.min(raw.length, 48));
                        }
                        byte[] cnoBytes = x(t[2]);
                        qm.mqconnx(r(qmName), r(cnoBytes), r(hconn), r(cc), r(rc));
                        System.out.println("CONNX " + g(cc) + "/" + g(rc) + " hconn=" + g(hconn));
                    }
                    case "SUB" -> {
                        byte[] sd = x(t[1]), hobj = l(0), hsub = l(0);
                        qm.mqsub(r(hconn), r(sd), r(hobj), r(hsub), r(cc), r(rc));
                        System.out.println("SUB " + g(cc) + "/" + g(rc) + " hobj=" + g(hobj) + " hsub=" + g(hsub)
                                + " sd=" + H.formatHex(sd));
                    }
                    case "SUBRQ" -> {
                        byte[] sro = x(t[3]);
                        qm.mqsubrq(r(hconn), r(l(Integer.parseInt(t[1]))), r(l(Integer.parseInt(t[2]))), r(sro), r(cc), r(rc));
                        System.out.println("SUBRQ " + g(cc) + "/" + g(rc) + " sro=" + H.formatHex(sro));
                    }
                    case "DISC" -> {
                        qm.mqdisc(r(hconn), r(cc), r(rc));
                        System.out.println("DISC " + g(cc) + "/" + g(rc) + " hconn=" + g(hconn));
                    }
                    case "CMIT" -> {
                        qm.mqcmit(r(hconn), r(cc), r(rc));
                        System.out.println("CMIT " + g(cc) + "/" + g(rc));
                    }
                    case "BACK" -> {
                        qm.mqback(r(hconn), r(cc), r(rc));
                        System.out.println("BACK " + g(cc) + "/" + g(rc));
                    }
                    case "INQ", "SET" -> {
                        int hv = Integer.parseInt(t[1]), scv = Integer.parseInt(t[2]);
                        byte[] sels = x(t[3]);
                        int icv = Integer.parseInt(t[4]), clv = Integer.parseInt(t[5]);
                        byte[] ia = new byte[256], ca = new byte[512];
                        java.util.Arrays.fill(ca, (byte) '.');
                        if (t[0].equals("SET")) {
                            qm.mqset(r(hconn), r(l(hv)), r(l(scv)), r(sels), r(l(icv)), r(ia), r(l(clv)), r(ca), r(cc), r(rc));
                        } else {
                            qm.mqinq(r(hconn), r(l(hv)), r(l(scv)), r(sels), r(l(icv)), r(ia), r(l(clv)), r(ca), r(cc), r(rc));
                        }
                        System.out.println(t[0] + " " + g(cc) + "/" + g(rc) + " ia="
                                + H.formatHex(ia, 0, Math.max(icv, 0) * 4) + " ca="
                                + H.formatHex(ca, 0, Math.max(clv, 0)));
                    }
                    case "CB" -> {
                        qm.mqcb(r(hconn), r(l(Integer.parseInt(t[2]))), r(x(t[3])), r(l(Integer.parseInt(t[1]))),
                                r(x(t[4])), r(x(t[5])), r(cc), r(rc));
                        System.out.println("CB " + g(cc) + "/" + g(rc));
                    }
                    case "CTL" -> {
                        qm.mqctl(r(hconn), r(l(Integer.parseInt(t[1]))), r(new byte[0]), r(cc), r(rc));
                        System.out.println("CTL " + g(cc) + "/" + g(rc));
                    }
                    case "STAT" -> {
                        byte[] sts = x(t[2]);
                        qm.mqstat(r(hconn), r(l(Integer.parseInt(t[1]))), r(sts), r(cc), r(rc));
                        System.out.println("STAT " + g(cc) + "/" + g(rc) + " sts=" + H.formatHex(sts));
                    }
                    case "CRTMH" -> {
                        byte[] hmsg = {7, 7, 7, 7, 7, 7, 7, 7};
                        qm.mqcrtmh(r(hconn), r(x(t[1])), r(hmsg), r(cc), r(rc));
                        System.out.println("CRTMH " + g(cc) + "/" + g(rc) + " hmsg=" + H.formatHex(hmsg));
                    }
                    case "HVERB" -> {  // each of these stops the run
                        qm.messageHandle(t[1]);
                        System.out.println("HVERB returned");
                    }
                    case "UOW" -> { qm.uowEnd(t[1].equals("1")); System.out.println("UOW"); }
                    case "END" -> {
                        for (Map.Entry<String, List<String>> e : qm.end().entrySet()) {
                            System.out.println("Q " + e.getKey());
                            e.getValue().forEach(m -> System.out.println("M " + m));
                        }
                        return;
                    }
                    case "OPEN" -> {
                        byte[] od = x(t[1]), hobj = l(0);
                        qm.mqopen(r(hconn), r(od), r(l(Integer.parseInt(t[2]))), r(hobj), r(cc), r(rc));
                        System.out.println("OPEN " + g(cc) + "/" + g(rc) + " hobj=" + g(hobj) + " od=" + H.formatHex(od));
                    }
                    case "CLOSE" -> {
                        byte[] hobj = l(Integer.parseInt(t[1]));
                        qm.mqclose(r(hconn), r(hobj), r(l(Integer.parseInt(t[2]))), r(cc), r(rc));
                        System.out.println("CLOSE " + g(cc) + "/" + g(rc) + " hobj=" + g(hobj));
                    }
                    case "GET" -> {
                        byte[] md = x(t[2]), gmo = x(t[3]), dl = l(-7);
                        int n = Integer.parseInt(t[4]);
                        byte[] buf = new byte[50000];
                        java.util.Arrays.fill(buf, (byte) '.');
                        qm.mqget(r(hconn), r(l(Integer.parseInt(t[1]))), r(md), r(gmo), r(l(n)), r(buf), r(dl), r(cc), r(rc));
                        System.out.println("GET " + g(cc) + "/" + g(rc) + " datalen=" + g(dl) + " buf="
                                + H.formatHex(buf, 0, Math.max(n, 0)) + " md=" + H.formatHex(md) + " gmo=" + H.formatHex(gmo));
                    }
                    default -> {  // PUT, PUT1
                        byte[] md = x(t[2]), pmo = x(t[3]), data = x(t[4]);
                        if (t[0].equals("PUT1")) {
                            qm.mqput1(r(hconn), r(x(t[1])), r(md), r(pmo), r(l(data.length)), r(data), r(cc), r(rc));
                        } else {
                            qm.mqput(r(hconn), r(l(Integer.parseInt(t[1]))), r(md), r(pmo), r(l(data.length)), r(data), r(cc), r(rc));
                        }
                        System.out.println(t[0] + " " + g(cc) + "/" + g(rc) + " md=" + H.formatHex(md) + " pmo=" + H.formatHex(pmo));
                    }
                }
            }
        } catch (UnsupportedOperationException e) {
            if (!e.getMessage().matches("^MQ[A-Z0-9]*: .* is not modelled$")) throw e;
            System.out.println(REFUSED_LINE);
        }
    }
    static final String REFUSED_LINE = "REFUSED";
}
"""


def _jdk() -> Path | None:
    for var in ("JDK_17", "JAVA_HOME"):
        home = os.environ.get(var)
        if home and (Path(home) / "bin" / "javac").is_file():
            return Path(home) / "bin"
    return None


def _feed(steps) -> str:
    return "".join(" ".join(step) + "\n" for step, _ in steps)


@pytest.fixture(scope="module")
def c_driver(tmp_path_factory):
    if not shutil.which("gcc"):
        pytest.skip("needs a C compiler")
    d = tmp_path_factory.mktemp("mq_c")
    listed = "#define CONSUMER_LIST(X) " + " ".join(f"X({n})" for n in CONSUMERS) + "\n"
    (d / "driver.c").write_text(listed + C_DRIVER, newline="\n")
    run = subprocess.run(  # noqa: S603
        ["gcc", "-O0", "-Wall", "-o", str(d / "t"), str(d / "driver.c"), str(MQ_C)],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert run.returncode == 0, run.stderr
    return d / "t"


def _run_c(exe: Path, name: str, st: dict, steps, tmp: Path) -> list[str]:
    d = tmp / f"c-{name}"
    d.mkdir(parents=True, exist_ok=True)
    (d / "mq.cfg").write_text(EQ.cfg(st, "latin-1"), encoding="ascii")
    (d / "mq.out").unlink(missing_ok=True)
    env = {**{k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ},
           "GGCICS_DIR": str(d), "GGCICS_OUT": str(d), "COB_CURRENT_DATE": CLOCK}  # fmt: skip
    run = subprocess.run([str(exe)], input=_feed(steps), capture_output=True, text=True, check=False, env=env)  # noqa: S603
    out = run.stdout.splitlines()
    if run.returncode == 98:
        assert re.search(r"^MQ[A-Z0-9]*: .* is not modelled$", run.stderr.strip()), run.stderr
        return out + [REFUSED]
    assert run.returncode == 0, run.stderr
    if steps and steps[-1][0] == ("END",):
        out += (d / "mq.out").read_text(encoding="ascii").splitlines()
    return out


def _results(out: list[str]) -> list[str]:
    """The lines that answer a step (the events aside)."""
    return [x for x in out if not x.startswith(("EV ", "Q ", "M "))]


@pytest.mark.parametrize("name, st, steps", SCRIPTS, ids=[s[0] for s in SCRIPTS])
def test_the_oracle_model_gives_ibms_answers(c_driver, tmp_path, name, st, steps):
    got = _results(_run_c(c_driver, name, st, steps, tmp_path))
    wants = [w for step, w in steps if step[0] not in ("HCONN", "END")]
    if got and got[-1] == REFUSED:
        assert wants[len(got) - 1] == REFUSED, (name, got)
        assert all(w != REFUSED for w in wants[: len(got) - 1])
        return
    assert REFUSED not in wants, (name, got)
    assert len(got) == len(wants), (name, got)
    for line, want in zip(got, wants, strict=True):
        if want is not None:
            assert line.split()[1] == want, (name, line)


def test_grouping_fields_are_kept_with_the_message_as_ibm_says(c_driver, tmp_path):
    """W16 (#11412): the stored copy carries the flags (implied bit added), a new GroupId when the program gave
    MQGI_NONE, the MsgSeqNumber of a group member and the Offset of a segment; a plain message carries nothing."""
    name, st, steps = next(s for s in SCRIPTS if s[0] == "md-v2-grouped-and-segmented-puts")
    stored = [bytes.fromhex(x.split()[1])[324:] for x in _run_c(c_driver, name, st, steps, tmp_path) if x[:2] == "M "]
    fields = [(x[24:28], x[28:32], x[32:36]) for x in stored if x]
    assert fields == [
        (_l(1), _l(0), _l(8)),
        (_l(2), _l(0), _l(24)),
        (_l(1), _l(0), _l(2)),
        (_l(1), _l(80), _l(6)),
        (_l(1), _l(0), _l(1)),
        (_l(1), _l(0), _l(6)),
    ]
    assert stored[-1] == b""  # the plain message: no version-2 fields
    assert stored[3][:2] == b"G1" and all(x[:4] == b"GGGR" for i, x in enumerate(stored[:-1]) if i != 3)


def test_logical_order_numbers_the_group_and_the_segments_as_ibm_says(c_driver, tmp_path):
    """W16 (#11412), IBM "Logical and physical ordering": one GroupId per group or segmented message, MsgSeqNumber
    from 1, Offset by the lengths put before; a failed put stores nothing."""

    def stored(name):
        case, st, steps = next(s for s in SCRIPTS if s[0] == name)
        out = _run_c(c_driver, case, st, steps, tmp_path)
        return [bytes.fromhex(x.split()[1])[324:] for x in out if x[:2] == "M "]

    group = stored("logical-order-group")
    assert [(x[24:28], x[28:32], x[32:36]) for x in group if x] == [
        (_l(1), _l(0), _l(8)),
        (_l(2), _l(0), _l(8)),
        (_l(3), _l(0), _l(24)),
        (_l(1), _l(0), _l(24)),
    ]
    assert group[0][:24] == group[1][:24] == group[2][:24] != group[3][:24]
    assert group[4:] == [b"", b""]  # the two plain messages
    segs = stored("logical-order-segments")  # the backed-out two are gone
    assert [(x[28:32], x[32:36]) for x in segs] == [
        (_l(0), _l(2)),
        (_l(5), _l(2)),
        (_l(8), _l(6)),
        (_l(0), _l(6)),
        (_l(0), _l(8)),
    ]
    assert segs[0][:24] == segs[1][:24] == segs[2][:24] != segs[3][:24]


def test_the_unit_of_work_moves_messages_as_ibm_says(c_driver, tmp_path):
    """syncpoint-commit-and-backout, read: the backed-out request is got again with BackoutCount 1; only committed and
    NO-SYNCPOINT puts remain; an uncommitted put is invisible."""
    name, st, steps = next(s for s in SCRIPTS if s[0] == "syncpoint-commit-and-backout")
    out = _run_c(c_driver, name, st, steps, tmp_path)
    gets = [x for x in out if x.startswith("GET 0/0")]
    md_of_last = bytes.fromhex(gets[-1].split(" md=")[1].split()[0])
    assert md_of_last[96:100] == _l(1)  # BackoutCount
    assert b"r2" in bytes.fromhex(gets[-1].split(" buf=")[1].split()[0])
    left = "\n".join(x for x in out if x.startswith(("Q ", "M ")))
    assert "Q IN\nQ OUT\nM " in left and left.count("\nM ") == 1  # IN empty; OUT: reply3 only (reply1 was got)
    assert "7265706C7933" in left  # 'reply3'


def test_logical_order_and_complete_message_give_ibms_messages(c_driver, tmp_path):
    """W16 (#11412): which messages come back, in what order, and what the version-2 MQGMO and MQMD then say."""

    def gets(name: str) -> list:
        case, st, steps = next(s for s in SCRIPTS if s[0] == name)
        out = []
        for line in _run_c(c_driver, case, st, steps, tmp_path):
            if not line.startswith("GET 0/") and not line.startswith("GET 1/"):
                continue
            f = dict(x.split("=", 1) for x in line.split()[2:])
            gmo_b, md_b = bytes.fromhex(f["gmo"]), bytes.fromhex(f["md"])
            n = int(f["datalen"])
            out.append((bytes.fromhex(f["buf"])[:n], gmo_b, md_b))
        return out

    got = gets("logical-get-group")
    assert [g[0] for g in got] == [b"g1", b"g2", b"g3", b"h1", b"plain"]
    assert [g[1][76:79] for g in got] == [b"G  ", b"G  ", b"L  ", b"L  ", b"   "]  # group, segment, segmentation
    assert all(len(g[1]) == 80 for g in got)
    assert [g[2][348:352] for g in got] == [_l(1), _l(2), _l(3), _l(1), _l(1)]  # MsgSeqNumber
    assert [g[0] for g in gets("logical-get-priority")] == [b"high", b"low"]
    assert [g[0] for g in gets("logical-get-two-handles")] == [b"g1", b"k1", b"g2"]
    assert [g[0] for g in gets("logical-get-match-first")] == [b"k1"]
    assert [g[1][77:78] for g in gets("logical-get-segments")] == [b"S", b"L", b" "]
    first, plain = gets("complete-msg-shuffled")
    assert first[0] == b"abcdef" and plain[0] == b"plain"
    assert first[1][76:79] == b"   "
    assert first[2][352:364] == _l(0) + _l(0) + _l(-1)  # Offset, MsgFlags, OriginalLength of the whole message
    physical = gets("plain-get-of-grouped-and-segmented")
    assert [g[0] for g in physical] == [b"g2", b"abc", b"h1"]
    assert [g[2][356:360] for g in physical[:2]] == [_l(8), _l(2)]
    assert physical[2][1][76:] == b""  # a version-1 MQGMO has no status fields
    for name, data in {
        "all-msgs": [b"g1", b"p"],
        "all-msgs-logical": [b"g1", b"g2"],
        "all-segments": [b"abc", b"p"],
        "all-segments-logical": [b"abc", b"def", b"plain"],
        "match-group-and-sequence": [b"h1", b"g2"],
        "match-group": [b"h1", b"g1"],
        "match-sequence": [b"g2"],
        "mixed-get-warns": [b"g1", b"g2", b"p"],
        "mixed-get-then-physical": [b"g1", b"g2", b"g3"],
        "mixed-get-then-logical": [b"g1", b"g2", b"g3"],
        "resume-a-group-in-the-middle": [b"g2", b"g3"],
    }.items():
        assert [g[0] for g in gets(name)] == data, name


def test_a_seeded_message_needs_msgflags_for_its_version_2_fields():
    assert EQ.ext_image({"data": "x"}, "latin-1") == b""
    assert EQ.ext_image({"msgflags": 16}, "latin-1")[32:36] == _l(24)  # LAST_ implies the member bit
    for bad in ({"groupid": "G"}, {"msgflags": 32}):
        with pytest.raises(ValueError, match="msgflags"):
            EQ.ext_image(bad, "latin-1")


def test_batch_uow_and_disc_semantics(c_driver, tmp_path):
    """W11: batch MQCMIT / MQBACK / MQDISC / normal-end / abend semantics, including PutApplType MQAT_MVS (2) and
    BackoutCount increment after MQBACK."""
    name, st, steps = next(s for s in SCRIPTS if s[0] == "batch-cmit-and-back")
    out = _run_c(c_driver, name, st, steps, tmp_path)
    gets = [x for x in out if x.startswith("GET 0/0")]
    md_reply1 = bytes.fromhex(gets[1].split(" md=")[1].split()[0])
    assert md_reply1[272:276] == _l(2)  # PutApplType MQAT_MVS
    md_r2_again = bytes.fromhex(gets[-1].split(" md=")[1].split()[0])
    assert md_r2_again[96:100] == _l(1)  # BackoutCount incremented by MQBACK
    assert b"r2" in bytes.fromhex(gets[-1].split(" buf=")[1].split()[0])
    left = "\n".join(x for x in out if x.startswith(("Q ", "M ")))
    assert "Q IN\nQ OUT\nM " in left and left.count("\nM ") == 1
    assert "7265706C7933" in left  # reply3 committed

    name, st, steps = next(s for s in SCRIPTS if s[0] == "batch-normal-end-commits")
    out = _run_c(c_driver, name, st, steps, tmp_path)
    left = "\n".join(x for x in out if x.startswith(("Q ", "M ")))
    assert "Q IN\nQ OUT\nM " in left and b"committed-by-end".hex().upper() in left

    name, st, steps = next(s for s in SCRIPTS if s[0] == "batch-abend-backs-out")
    out = _run_c(c_driver, name, st, steps, tmp_path)
    stored = [x for x in out if x.startswith("M ")]
    assert len(stored) == 1  # r1 restored on IN; dropped-by-abend gone from OUT
    assert bytes.fromhex(stored[0].split()[1])[96:100] == _l(1)  # BackoutCount = 1


@pytest.mark.parametrize(
    "bad", [{"model": "permanent"}, {"model": "temporary", "persistence": 1}], ids=["permanent", "persistent"]
)
def test_cfg_states_a_model_queue_and_rejects_one_the_model_does_not_hold(bad):
    assert "\nMODEL M\n" in EQ.cfg(state(_MODEL), "latin-1")
    with pytest.raises(ValueError, match="a model queue"):
        EQ.cfg({**QM, "queues": {"M": bad}}, "latin-1")


def test_cfg_rejects_unknown_mode():
    with pytest.raises(ValueError, match="mq mode"):
        EQ.cfg({**QM, "mode": "ims", "queues": {}}, "latin-1")


def test_a_generated_msgid_and_the_default_context(c_driver, tmp_path):
    name, st, steps = next(s for s in SCRIPTS if s[0] == "put-msgid-and-context")
    out = _run_c(c_driver, name, st, steps, tmp_path)
    puts = [bytes.fromhex(x.split(" md=")[1].split()[0]) for x in out if x.startswith("PUT 0/0")]
    assert puts[0][48:72] == b"GGMQ" + b"%020d" % 1  # W4
    assert puts[0][272:276] == _l(1) and puts[0][304:320] == b"2022071810301525"  # MQAT_CICS, PutDate / PutTime (W8)
    assert puts[1][48:52] == b"MINE" and puts[1][272:276] == _l(0) and puts[1][304:320] == b" " * 16  # NO_CONTEXT
    stored = [x for x in out if x.startswith("M ")]
    md0 = bytes.fromhex(stored[0].split()[1])
    assert md0[40:44] == _l(3) and md0[44:48] == _l(1) and md0[28:32] == _l(37)  # the queue's defaults, the QM's CCSID
    assert stored[2].split()[2] == "-"  # the empty message


@pytest.mark.slow(reason="javac-compiles the MQ runtime, then starts one JVM and one C driver per script (18 s on CI)")
@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_the_runtime_is_the_oracle_model_byte_for_byte(c_driver, tmp_path):
    src = tmp_path / "src"
    (src / "p/cobolrt/mq").mkdir(parents=True)
    for f in (RT / "mq").glob("QueueManager.java"):
        (src / "p/cobolrt/mq" / f.name).write_text(f.read_text(encoding="utf-8").replace("__PACKAGE__", "p"))
    names = ", ".join(f'"{n}"' for n in CONSUMERS)
    (src / "Probe.java").write_text(JAVA_PROBE.replace("__CONSUMERS__", names))
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"), *map(str, src.rglob("*.java"))],
                   check=True)  # fmt: skip
    bad = []
    for name, st, steps in SCRIPTS + PUBSUB:  # PUBSUB: W18, at the end of this file
        cfg = tmp_path / f"{name}.cfg"
        cfg.write_text(EQ.cfg(st, "latin-1"), encoding="ascii")
        java = subprocess.run(  # noqa: S603
            [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path / "classes"), "Probe", str(cfg),
             "20220718", "10301525"],
            input=_feed(steps), capture_output=True, text=True, encoding="utf-8", check=True,
        ).stdout.splitlines()  # fmt: skip
        c = _run_c(c_driver, name, st, steps, tmp_path)
        if java != c:
            bad.append(f"{name}\n  java {java}\n  c    {c}")
    assert not bad, "\n".join(bad)


SHORT_PROBE = r"""
import p.cobolrt.mq.QueueManager;
import p.cobolrt.mq.QueueManager.Ref;
import java.nio.file.Path;
import java.util.HexFormat;

public class Short {
    static final HexFormat H = HexFormat.of().withUpperCase();
    static byte[] l(int v) { return new byte[] {(byte) (v >>> 24), (byte) (v >>> 16), (byte) (v >>> 8), (byte) v}; }
    static int g(byte[] b) { return (b[0] & 0xFF) << 24 | (b[1] & 0xFF) << 16 | (b[2] & 0xFF) << 8 | (b[3] & 0xFF); }
    static Ref r(byte[] b) { return new Ref(b, 0); }
    public static void main(String[] a) throws Exception {
        QueueManager qm = new QueueManager(Path.of(a[0]), (kind, kv) -> {
            for (int i = 0; i < kv.length; i += 2) {
                if (kv[i].equals("data")) System.out.println("EV " + kind + " data=" + kv[i + 1]);
            }
        }, "20220718", "10301525");
        byte[] od = H.parseHex(a[1]), hobj = l(0), cc = l(-9), rc = l(-9), hconn = l(0);
        qm.mqopen(r(hconn), r(od), r(l(16)), r(hobj), r(cc), r(rc));
        for (int bl : new int[] {-1, 0, 5, 6, 7, 400}) {  // a 5-byte field; BufferLength less than, equal and past it
            byte[] data = {0x41, 0x42, 0x43, 0x44, 0x45};
            qm.mqput(r(hconn), r(hobj), r(H.parseHex(a[2])), r(H.parseHex(a[3])), r(l(bl)), r(data), r(cc), r(rc));
            System.out.println("PUT " + bl + " " + g(cc) + "/" + g(rc));
        }
        byte[] data = {0x41, 0x42, 0x43, 0x44, 0x45};
        qm.mqput1(r(hconn), r(od), r(H.parseHex(a[2])), r(H.parseHex(a[3])), r(l(8)), r(data), r(cc), r(rc));
        System.out.println("PUT1 8 " + g(cc) + "/" + g(rc));
        for (var e : qm.end().entrySet()) {
            e.getValue().forEach(m -> System.out.println("M " + m));
        }
    }
}
"""


@pytest.mark.slow(reason="javac-compiles the MQ runtime and starts one JVM (a few s on CI)")
@pytest.mark.skipif(_jdk() is None, reason="needs a JDK 17 (JAVA_HOME / JDK_17)")
def test_a_put_longer_than_the_callers_field_stores_and_reports_the_same_bytes(tmp_path):
    """The 501-request COPAUA0C scenario: BufferLength past the 200-byte field threw IndexOutOfBounds in the put event
    while the stored message was zero-padded. Every length class: negative, 0, short, equal, +1, far past; MQPUT and MQPUT1."""
    src = tmp_path / "src"
    (src / "p/cobolrt/mq").mkdir(parents=True)
    (src / "p/cobolrt/mq/QueueManager.java").write_text(
        (RT / "mq/QueueManager.java").read_text(encoding="utf-8").replace("__PACKAGE__", "p"), encoding="utf-8"
    )
    (src / "Short.java").write_text(SHORT_PROBE, encoding="utf-8")  # fmt: skip
    jdk = _jdk()
    javac_run([str(jdk / "javac"), "-encoding", "UTF-8", "-nowarn", "-d", str(tmp_path / "classes"), *map(str, src.rglob("*.java"))],
              check=True)  # fmt: skip
    cfg = tmp_path / "short.cfg"
    cfg.write_text(EQ.cfg(state(q("OUT")), "latin-1"), encoding="ascii")
    out = subprocess.run(  # noqa: S603
        [str(jdk / "java"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", str(tmp_path / "classes"), "Short", str(cfg),
         od("OUT").hex(), md().hex(), pmo().hex()],
        capture_output=True, text=True, encoding="utf-8", check=True,
    ).stdout.splitlines()  # fmt: skip

    def data(n: int) -> str:
        return (b"ABCDE" + bytes(max(n - 5, 0))).hex().upper()[: 2 * n]

    assert "PUT -1 2/2005" in out
    assert [ln.split("data=")[1] for ln in out if ln.startswith("EV MQPUT ")] == [
        "",
        "",
        data(5),
        data(6),
        data(7),
        data(400),
    ]
    assert [ln.split("data=")[1] for ln in out if ln.startswith("EV MQPUT1 ")] == [data(8)]
    assert "PUT1 8 0/0" in out
    stored = [ln.split()[-1] for ln in out if ln.startswith("M ")]
    assert [m.upper() for m in stored if m != "-"] == [data(n) for n in (0, 5, 6, 7, 400, 8) if n]  # event == stored


def test_a_failing_mqcrtmh_leaves_hmsg_alone_and_is_an_event(c_driver, tmp_path):
    name, st, steps = next(s for s in SCRIPTS if s[0] == "handle-create-fails")
    out = _run_c(c_driver, name, st, steps, tmp_path)
    creates = [x for x in _results(out) if x.startswith("CRTMH ")]
    assert len(creates) == 6 and all(x.endswith(" hmsg=" + "07" * 8) for x in creates), creates
    assert sum(x.startswith("EV MQCRTMH ") for x in out) == 6


def test_every_reason_code_and_refusal_is_reached_by_a_script():
    wants = {w for _, _, steps in SCRIPTS for _, w in steps if w}
    assert {f"{SPEC.COMPLETION['MQCC_WARNING'] if r in SPEC.WARNINGS else 2}/{r}" for r in SPEC.REASONS if r} <= wants
    assert REFUSED in wants and "0/0" in wants
    calls = {step[0] for _, _, steps in SCRIPTS for step, _ in steps}
    assert {"OPEN", "CLOSE", "GET", "PUT", "PUT1", "UOW"} <= calls


# ---- 3. the wiring ------------------------------------------------------------------------------------------------
def _copybook(name: str) -> list[tuple[str, str, str | None]]:
    """(name, picture, value) of every elementary item of a stand-in copybook."""
    out = []
    for line in (COPY / f"{name}.cpy").read_text(encoding="ascii").splitlines():
        if line[6:7] == "*" or not line.strip():
            continue
        m = re.match(r"\s+\d+\s+([A-Z0-9-]+)(?:\s+PIC\s+(\S+)(?:\s+BINARY)?(?:\s+VALUE\s+(.+?))?)?\.\s*$", line)
        assert m, line
        if m.group(2):
            out.append((m.group(1), m.group(2), m.group(3)))
    return out


def _image(name: str) -> bytes:
    """The bytes a stand-in's VALUE clauses give its structure (S9(9) BINARY big-endian, X(n) padded with spaces;
    linkage copybooks with no VALUE clause produce zero-filled bytes of exact length)."""
    out = b""
    for _, pic, value in _copybook(name):
        if pic == "S9(9)":
            out += _l(int(value) if value is not None else 0)
            continue
        n = int(re.fullmatch(r"X\((\d+)\)", pic).group(1))
        if value is None or value == "LOW-VALUES":
            out += b"\0" * n
        elif value == "SPACES":
            out += b" " * n
        else:
            out += _c(value.strip("'"), n)
    return out


@pytest.mark.parametrize("name, length", sorted(SPEC.LENGTHS.items()))
def test_each_stand_in_is_ibms_version_1_structure(name, length):
    assert len(_image(name)) == length  # MQ*_LENGTH_1


def test_the_stand_ins_hold_ibms_initial_values():
    assert _image("CMQMDV") == md()
    assert _image("CMQMD2V") == md2()
    assert _image("CMQODV") == od("")
    assert _image("CMQGMOV") == gmo()
    assert _image("CMQPMOV") == pmo()
    assert _image("CMQTML") == EQ.mqtm({"appltype": 0}, "latin-1")
    assert _image("CMQCNOV") == cno()
    assert _image("CMQPDV")[:8] == b"PD  " + _l(1)
    assert _image("CMQSTSV")[:8] == b"STAT" + _l(1)
    assert _image("CMQCBDV")[:8] == b"CBD " + _l(1)
    assert _image("CMQSDV")[:8] == b"SD  " + _l(1)
    assert _image("CMQDLHV")[:8] == b"DLH " + _l(1)


def test_cmqv_declares_only_the_modelled_constants_with_ibms_values():
    values = {n: v for n, _, v in _copybook("CMQV")}
    assert {values[f"MQRC-{SPEC.REASONS[r][5:].replace('_', '-')}"] for r in SPEC.REASONS} == {
        str(r) for r in SPEC.REASONS
    }
    assert values["MQRC-NO-MSG-AVAILABLE"] == "2033" and values["MQCC-WARNING"] == "1"
    assert (
        values["MQOO-INPUT-SHARED"] == "2"
        and values["MQOO-BROWSE"] == "8"
        and values["MQOO-OUTPUT"] == "16"
        and values["MQOO-INQUIRE"] == "32"
        and values["MQOO-FAIL-IF-QUIESCING"] == "8192"
    )
    assert values["MQGMO-SYNCPOINT"] == "2" and values["MQGMO-WAIT"] == "1" and values["MQGMO-CONVERT"] == "16384"
    assert values["MQGMO-BROWSE-FIRST"] == "16" and values["MQGMO-BROWSE-NEXT"] == "32"
    assert values["MQPMO-SYNCPOINT"] == "2" and values["MQPMO-DEFAULT-CONTEXT"] == "32"
    assert values["MQPMO-NEW-MSG-ID"] == "64" and values["MQPMO-NEW-CORREL-ID"] == "128"
    assert values["MQIA-CURRENT-Q-DEPTH"] == "3" and values["MQCA-Q-NAME"] == "2016"
    assert values["MQFMT-STRING"] == "'MQSTR   '" and values["MQMI-NONE"] == "LOW-VALUES"
    ops = {**SPEC.MQCB_OPERATIONS, **SPEC.MQCTL_OPERATIONS}  # #11607
    assert {n: v for n, v in values.items() if n.startswith("MQOP-")} == {
        n.replace("_", "-"): str(v) for n, v in ops.items()
    }


def test_the_callback_register_entry_lists_the_operations_the_models_judge():
    """#11607: W17 states each verb's operations with the values the models use, and the one modelled reason."""
    text = (ROOT / "docs" / "language_status" / "register" / "W17.md").read_text(encoding="utf-8")
    mqcb, mqctl = text.split("**MQCB** (")[1].split("**MQCTL** (")
    mqctl = mqctl.split("**Reason codes**")[0]
    for section, ops in ((mqcb, SPEC.MQCB_OPERATIONS), (mqctl, SPEC.MQCTL_OPERATIONS)):
        rows = dict(re.findall(r"^\| (MQOP_\w+) (\d+) \|", section, re.M))
        assert rows == {name: str(value) for name, value in ops.items()}
    assert f"| 2488 {SPEC.REASONS[2488]} |" in text


@pytest.mark.parametrize("name", SPEC.STAND_INS)
def test_each_stand_in_says_it_is_gitgalaxys_not_ibms(name):
    head = (COPY / f"{name}.cpy").read_text(encoding="ascii").splitlines()[0]
    assert f"{name} stand-in (GitGalaxy-written, NOT IBM's member)" in head
    assert all(len(x) <= 72 for x in (COPY / f"{name}.cpy").read_text(encoding="ascii").splitlines())


def test_every_modelled_call_is_in_both_models_with_its_arity():
    c = MQ_C.read_text(encoding="utf-8")
    java_cics = (RT / "cics" / "DetMq.java").read_text(encoding="utf-8")
    java_batch = (RT / "mq" / "BatchMq.java").read_text(encoding="utf-8")
    for call, params in SPEC.CALLS.items():
        sig = re.search(rf"^int {call}\(([^)]*)\)", c, re.M | re.S)
        if call in SPEC.HANDLE_CALLS - {"MQCRTMH"}:  # refused by name in both models, whatever the arguments
            assert f"MESSAGE_HANDLE_VERB({call})" in c, call
            assert f"public static void {call.lower()}(Field... args)" in java_batch, call
            continue
        assert sig and sig.group(1).count("unsigned char *") == len(params), call
        batch_only = SPEC.HANDLE_CALLS | SPEC.SUBSCRIPTION_CALLS
        if call in batch_only:  # z/OS batch only (#11407, #11412): no CICS facade
            assert f"static void {call.lower()}(" not in java_cics, call
        m = re.search(rf"public static void {call.lower()}\(CicsTask task, ([^)]*)\)", java_cics, re.S)
        assert call in batch_only or m and m.group(1).count("Field ") == len(params), call
        mb = re.search(rf"public static void {call.lower()}\(([^)]*)\)", java_batch, re.S)
        assert mb and mb.group(1).count("Field ") == len(params), call
    assert not set(SPEC.CALLS) & set(SPEC.UNMODELLED)
    java = (RT / "mq" / "QueueManager.java").read_text(encoding="utf-8")
    for call in ("MQCB", "MQCTL", "MQSTAT", "MQSUB", "MQSUBRQ"):  # #11607, #11407, #11412: the port's methods
        m = re.search(rf"public void {call.lower()}\(([^)]*)\)", java, re.S)
        assert m and m.group(1).count("Ref ") == len(SPEC.CALLS[call]), call


# ---- the translator ------------------------------------------------------------------------------------------------
def _gen(cics: bool):
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import gen as G
    from gitgalaxy.tools.cobol_to_java.det import layout as L

    class Fake:
        def __init__(self):
            self.cics = object() if cics else None
            self.items = {}

        def resolve(self, ref):
            return self.items[ref.name]

        def field_expr(self, ref):
            return f"f_{ref.name}"

        def receiver(self, ref, unpacks, kinds=None):  # no typed items here (#10822)
            return self.field_expr(ref)

    g = Fake()
    for n, (usage, pic) in {
        "HC": ("BINARY", "S9(9)"), "HO": ("BINARY", "S9(9)"), "OPT": ("BINARY", "S9(9)"), "CC": ("BINARY", "S9(9)"),
        "RC": ("BINARY", "S9(9)"), "OD": ("DISPLAY", None), "C5": ("COMP-5", "S9(9)"), "HALF": ("BINARY", "S9(4)"),
    }.items():  # fmt: skip
        it = L.Item(level=1, name=n, section="WORKING-STORAGE", pic=pic, usage=usage)
        it.size = 4 if pic != "S9(4)" else 2
        g.items[n] = it
    return g, G


def _args(*names, mode="REFERENCE"):
    from gitgalaxy.tools.cobol_to_java.det import expr as E

    return [(mode, E.Ref(n)) for n in names]


def test_a_cics_mqopen_is_a_runtime_call_with_every_item_by_reference():
    from gitgalaxy.tools.cobol_to_java.det import mq

    g, _ = _gen(True)
    out = mq.call(g, "MQOPEN", _args("HC", "OD", "OPT", "HO", "CC", "RC"), "  ")
    assert out == ["  __PACKAGE__.cobolrt.cics.DetMq.mqopen(task, f_HC, f_OD, f_OPT, f_HO, f_CC, f_RC);"]
    assert mq.call(g, "MQCONN", _args("OD", "HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.cics.DetMq.mqconn(task, f_OD, f_HC, f_CC, f_RC);"
    ]
    assert mq.call(g, "MQCONNX", _args("OD", "OD", "HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.cics.DetMq.mqconnx(task, f_OD, f_OD, f_HC, f_CC, f_RC);"
    ]
    assert mq.call(g, "MQDISC", _args("HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.cics.DetMq.mqdisc(task, f_HC, f_CC, f_RC);"
    ]
    assert mq.call(g, "MQCMIT", _args("HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.cics.DetMq.mqcmit(task, f_HC, f_CC, f_RC);"
    ]
    assert mq.call(g, "MQBACK", _args("HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.cics.DetMq.mqback(task, f_HC, f_CC, f_RC);"
    ]


def _batch_call(mq, g, prog, args, ind):
    """A batch call's lines without its RETURN-CODE 0 store (W11, #11412), which is asserted here."""
    *lines, store = mq.call(g, prog, args, ind)
    assert store == f"{ind}Cobol.store(f_RETURN-CODE, BigDecimal.ZERO, false, CS);"
    return lines


def test_batch_mq_calls_route_to_batch_mq_runtime():
    """W11: a batch program (no CICS) translates all modelled MQI calls onto cobolrt.mq.BatchMq without CicsTask."""
    from gitgalaxy.tools.cobol_to_java.det import mq

    g, _ = _gen(False)
    assert _batch_call(mq, g, "MQCONN", _args("OD", "HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.mq.BatchMq.mqconn(f_OD, f_HC, f_CC, f_RC);"
    ]
    assert _batch_call(mq, g, "MQCONNX", _args("OD", "OD", "HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.mq.BatchMq.mqconnx(f_OD, f_OD, f_HC, f_CC, f_RC);"
    ]
    assert _batch_call(mq, g, "MQOPEN", _args("HC", "OD", "OPT", "HO", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.mq.BatchMq.mqopen(f_HC, f_OD, f_OPT, f_HO, f_CC, f_RC);"
    ]
    assert _batch_call(mq, g, "MQCMIT", _args("HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.mq.BatchMq.mqcmit(f_HC, f_CC, f_RC);"
    ]
    assert _batch_call(mq, g, "MQBACK", _args("HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.mq.BatchMq.mqback(f_HC, f_CC, f_RC);"
    ]
    assert _batch_call(mq, g, "MQDISC", _args("HC", "CC", "RC"), "  ") == [
        "  __PACKAGE__.cobolrt.mq.BatchMq.mqdisc(f_HC, f_CC, f_RC);"
    ]


@pytest.mark.parametrize("prog, args, why", [
    ("MQOPEN", ("HC", "OD", "OPT", "HO", "CC"), "6 items BY REFERENCE"),  # arity
    ("MQCONN", ("OD", "HC", "CC"), "4 items BY REFERENCE"),  # arity
    ("MQCONNX", ("OD", "OD", "HC", "CC"), "5 items BY REFERENCE"),  # arity
    ("MQCMIT", ("HC", "CC"), "3 items BY REFERENCE"),  # arity
    ("MQCLOSE", ("HC", "HO", "C5", "CC", "RC"), "not a fullword BINARY item"),  # COMP-5: native on the oracle
    ("MQCLOSE", ("HC", "HO", "HALF", "CC", "RC"), "not a fullword BINARY item"),
    ("MQCMIT", ("C5", "CC", "RC"), "not a fullword BINARY item"),
    ("MQSET", ("HC", "HO"), "10 items BY REFERENCE"),  # arity
    ("MQSET", ("HC", "HO", "C5", "OD", "OPT", "OD", "OPT", "OD", "CC", "RC"), "not a fullword BINARY item"),
    ("MQSTAT", ("HC", "OPT", "OD", "CC"), "5 items BY REFERENCE"),  # arity
    ("MQSTAT", ("HC", "C5", "OD", "CC", "RC"), "not a fullword BINARY item"),  # Type
    ("MQSTAT", ("HC", "HALF", "OD", "CC", "RC"), "not a fullword BINARY item"),
    ("MQCB", ("HC", "OPT", "OD", "HO", "OD", "OD", "CC"), "8 items BY REFERENCE"),  # arity
    ("MQCB", ("HC", "C5", "OD", "HO", "OD", "OD", "CC", "RC"), "not a fullword BINARY item"),  # Operation
    ("MQCB", ("HC", "HALF", "OD", "HO", "OD", "OD", "CC", "RC"), "not a fullword BINARY item"),
    ("MQCB", ("C5", "OPT", "OD", "HO", "OD", "OD", "CC", "RC"), "not a fullword BINARY item"),  # Hconn
    ("MQCB", ("HC", "OPT", "OD", "C5", "OD", "OD", "CC", "RC"), "not a fullword BINARY item"),  # Hobj
    ("MQCTL", ("HC", "OPT", "OD", "CC"), "5 items BY REFERENCE"),  # arity
    ("MQCTL", ("HC", "C5", "OD", "CC", "RC"), "not a fullword BINARY item"),  # Operation
    ("MQCTL", ("HC", "OPT", "OD", "HALF", "RC"), "not a fullword BINARY item"),  # CompCode
    ("MQCTL", ("HC", "OPT", "OD", "CC", "C5"), "not a fullword BINARY item"),  # Reason
    ("MQBEGIN", ("HC", "OD", "CC", "RC"), "a unit of work of MQ's own"),
])  # fmt: skip
def test_what_the_runtime_does_not_model_is_a_named_hole(prog, args, why):
    from gitgalaxy.tools.cobol_to_java.det import mq

    g, G = _gen(True)
    with pytest.raises(G.Untranslatable, match=why):
        mq.call(g, prog, _args(*args), "")


def test_by_content_is_a_named_hole():
    from gitgalaxy.tools.cobol_to_java.det import mq

    g, G = _gen(True)
    with pytest.raises(G.Untranslatable, match="BY REFERENCE"):
        mq.call(g, "MQCLOSE", _args("HC", "HO", "OPT", "CC", "RC", mode="CONTENT"), "")
    gb, Gb = _gen(False)
    with pytest.raises(Gb.Untranslatable, match="BY REFERENCE"):
        mq.call(gb, "MQCONN", _args("OD", "HC", "CC", "RC", mode="CONTENT"), "")


def test_mqset_is_a_runtime_call_in_both_facades():
    """#11412: MQSET (10 parameters) is emitted on DetMq under CICS and on BatchMq in batch; BY CONTENT stays a hole."""
    from gitgalaxy.tools.cobol_to_java.det import mq

    args = ("HC", "HO", "OPT", "OD", "OPT", "OD", "OPT", "OD", "CC", "RC")
    refs = "f_HC, f_HO, f_OPT, f_OD, f_OPT, f_OD, f_OPT, f_OD, f_CC, f_RC"
    g, G = _gen(True)
    assert mq.call(g, "MQSET", _args(*args), "  ") == [f"  __PACKAGE__.cobolrt.cics.DetMq.mqset(task, {refs});"]
    with pytest.raises(G.Untranslatable, match="BY REFERENCE"):
        mq.call(g, "MQSET", _args(*args, mode="CONTENT"), "")
    gb, _ = _gen(False)
    assert _batch_call(mq, gb, "MQSET", _args(*args), "  ") == [f"  __PACKAGE__.cobolrt.mq.BatchMq.mqset({refs});"]


@pytest.mark.parametrize("verb, args", [
    ("MQCB", ("HC", "OPT", "OD", "HO", "OD", "OD", "CC", "RC")),
    ("MQCTL", ("HC", "OPT", "OD", "CC", "RC")),
    ("MQSTAT", ("HC", "OPT", "OD", "CC", "RC")),  # #11407
])  # fmt: skip
def test_mqcb_and_mqctl_are_runtime_calls_in_both_facades(verb, args):
    """#11607: emitted on DetMq under CICS and on BatchMq in batch; a literal or BY CONTENT argument stays a hole."""
    from gitgalaxy.tools.cobol_to_java.det import expr as E
    from gitgalaxy.tools.cobol_to_java.det import mq

    refs, method = ", ".join(f"f_{a}" for a in args), verb.lower()
    g, G = _gen(True)
    assert mq.call(g, verb, _args(*args), "  ") == [f"  __PACKAGE__.cobolrt.cics.DetMq.{method}(task, {refs});"]
    gb, _ = _gen(False)
    assert _batch_call(mq, gb, verb, _args(*args), "  ") == [f"  __PACKAGE__.cobolrt.mq.BatchMq.{method}({refs});"]
    literal = [("REFERENCE", E.Lit(E.NumLit("1"))) if a == "OPT" else ("REFERENCE", E.Ref(a)) for a in args]
    for gen, gmod in (_gen(True), _gen(False)):
        for bad in (literal, _args(*args, mode="CONTENT")):
            with pytest.raises(gmod.Untranslatable, match="BY REFERENCE"):
                mq.call(gen, verb, bad, "")


def test_batch_cobol_mq_program_translates_with_zero_holes(tmp_path):
    """End-to-end: a standalone batch COBOL program using COPY CMQV/CMQODV/CMQMDV/CMQPMOV and CALLing
    MQCONN / MQOPEN / MQPUT / MQCB / MQCTL / MQCMIT / MQCLOSE / MQDISC translates whole with zero holes and emits BatchMq calls."""
    pytest.importorskip("tree_sitter_language_pack")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    cbl = tmp_path / "BMQPUT.cbl"
    cbl.write_text(
        "\n".join(
            [
                "       IDENTIFICATION DIVISION.",
                "       PROGRAM-ID. BMQPUT.",
                "       DATA DIVISION.",
                "       WORKING-STORAGE SECTION.",
                "       01  WS-QMGR        PIC X(48) VALUE 'CSQ1'.",
                "       01  WS-HCONN       PIC S9(9) BINARY VALUE 0.",
                "       01  WS-HOBJ        PIC S9(9) BINARY VALUE 0.",
                "       01  WS-OPTS        PIC S9(9) BINARY VALUE 0.",
                "       01  WS-BUFLEN      PIC S9(9) BINARY VALUE 5.",
                "       01  WS-CC          PIC S9(9) BINARY VALUE 0.",
                "       01  WS-RC          PIC S9(9) BINARY VALUE 0.",
                "       01  WS-BUF         PIC X(5) VALUE 'HELLO'.",
                "       01  WS-CBD         PIC X(156) VALUE SPACES.",
                "       01  WS-CTLO        PIC X(32) VALUE SPACES.",
                "       01  MQ-CONST.",
                "           COPY CMQV.",
                "       01  MQ-OD.",
                "           COPY CMQODV.",
                "       01  MQ-CNO.",
                "           COPY CMQCNOV.",
                "       01  MQ-MD.",
                "           COPY CMQMD2V.",
                "       01  MQ-PMO.",
                "           COPY CMQPMOV.",
                "       PROCEDURE DIVISION.",
                "           CALL 'MQCONNX' USING WS-QMGR MQ-CNO WS-HCONN",
                "                                WS-CC WS-RC.",
                "           MOVE 'OUT.Q' TO MQOD-OBJECTNAME.",
                "           MOVE MQOO-OUTPUT TO WS-OPTS.",
                "           CALL 'MQOPEN' USING WS-HCONN MQ-OD WS-OPTS WS-HOBJ",
                "                               WS-CC WS-RC.",
                "           MOVE MQPMO-SYNCPOINT TO MQPMO-OPTIONS.",
                "           CALL 'MQPUT' USING WS-HCONN WS-HOBJ MQ-MD MQ-PMO",
                "                              WS-BUFLEN WS-BUF WS-CC WS-RC.",
                "           MOVE MQOP-REGISTER TO WS-OPTS.",
                "           CALL 'MQCB' USING WS-HCONN WS-OPTS WS-CBD WS-HOBJ",
                "                             MQ-MD MQ-PMO WS-CC WS-RC.",
                "           MOVE MQOP-START TO WS-OPTS.",
                "           CALL 'MQCTL' USING WS-HCONN WS-OPTS WS-CTLO",
                "                              WS-CC WS-RC.",
                "           CALL 'MQCMIT' USING WS-HCONN WS-CC WS-RC.",
                "           MOVE MQCO-NONE TO WS-OPTS.",
                "           CALL 'MQCLOSE' USING WS-HCONN WS-HOBJ WS-OPTS WS-CC WS-RC.",
                "           CALL 'MQDISC' USING WS-HCONN WS-CC WS-RC.",
                "           STOP RUN.",
            ]
        )
        + "\n",
        encoding="ascii",
    )
    stub = "public class BMQPUT { public void run() {} }"
    res = P.translate(cbl, [COPY], stub, "pkg", None, tmp_path / "out")
    assert not res.stats["holes"], res.stats["holes"]
    java_src = res.java
    for verb in ("mqconnx", "mqopen", "mqput", "mqcb", "mqctl", "mqcmit", "mqclose", "mqdisc"):
        assert f"pkg.cobolrt.mq.BatchMq.{verb}(" in java_src, verb
    assert "DetMq" not in java_src


def test_every_mq_name_is_handled_and_a_dynamic_call_may_name_one():
    from gitgalaxy.tools.cobol_to_java.det import dyncall, mq

    assert all(mq.handles(n) for n in (*SPEC.CALLS, *SPEC.UNMODELLED))
    assert not mq.handles("MQSTUFF")
    assert "MQ_CALLS" in Path(dyncall.__file__).read_text(encoding="utf-8")  # targets() accepts a modelled MQI name
    assert all(mq.handles(n) for n in SPEC.RRS_CALLS)


@pytest.mark.parametrize("prog", sorted(SPEC.RRS_CALLS))
def test_a_batch_rrs_call_is_a_batch_mq_call_with_its_return_code(prog):
    """#11508 (W11): SRRCMIT / SRRBACK take the one return code and no Hconn, and set RETURN-CODE 0 like an MQI call."""
    from gitgalaxy.tools.cobol_to_java.det import mq

    g, _ = _gen(False)
    assert _batch_call(mq, g, prog, _args("RC"), "  ") == [f"  __PACKAGE__.cobolrt.mq.BatchMq.{prog.lower()}(f_RC);"]


@pytest.mark.parametrize("prog", sorted(SPEC.RRS_CALLS))
@pytest.mark.parametrize("args", [("RC",), (), ("C5", "CC")])
def test_an_rrs_call_under_cics_is_a_named_hole_whatever_its_arguments(prog, args):
    from gitgalaxy.tools.cobol_to_java.det import mq

    g, G = _gen(True)
    with pytest.raises(G.Untranslatable, match="z/OS batch only"):
        mq.call(g, prog, _args(*args), "")


@pytest.mark.parametrize("prog", sorted(SPEC.RRS_CALLS))
@pytest.mark.parametrize("args, mode, why", [
    ((), "REFERENCE", "1 items BY REFERENCE"),
    (("RC", "CC"), "REFERENCE", "1 items BY REFERENCE"),
    (("RC",), "CONTENT", "1 items BY REFERENCE"),
    (("C5",), "REFERENCE", "not a fullword BINARY item"),
    (("HALF",), "REFERENCE", "not a fullword BINARY item"),
    (("OD",), "REFERENCE", "not a fullword BINARY item"),
])  # fmt: skip
def test_a_batch_rrs_call_of_another_shape_is_a_named_hole(prog, args, mode, why):
    from gitgalaxy.tools.cobol_to_java.det import mq

    g, G = _gen(False)
    with pytest.raises(G.Untranslatable, match=why):
        mq.call(g, prog, _args(*args, mode=mode), "")


@pytest.mark.parametrize("prog", sorted(SPEC.RRS_CALLS))
def test_each_rrs_call_is_in_both_models_and_has_no_cics_facade(prog):
    params = SPEC.RRS_CALLS[prog]
    sig = re.search(rf"^int {prog}\(([^)]*)\)", MQ_C.read_text(encoding="utf-8"), re.M | re.S)
    assert sig and sig.group(1).count("unsigned char *") == len(params)
    for file, arg in (("BatchMq.java", "Field "), ("QueueManager.java", "Ref ")):
        java = (RT / "mq" / file).read_text(encoding="utf-8")
        m = re.search(rf"public (?:static )?void {prog.lower()}\(([^)]*)\)", java, re.S)
        assert m and m.group(1).count(arg) == len(params), file
    assert f"void {prog.lower()}(" not in (RT / "cics" / "DetMq.java").read_text(encoding="utf-8")


# ---- the harness (tests/tools/equivalence_mq.py, equivalence_cics._numbered) -------------------------------------------
def test_a_stated_message_has_ibms_initial_mqmd_with_the_queue_defaults():
    st = state(
        ("A", {"priority": 4, "persistence": 1, "messages": [{"data": "hi", "correlid": "C1", "replytoq": "R"}]})
    )
    line = EQ.cfg(st, "latin-1").splitlines()[-1].split()
    image = bytes.fromhex(line[2])
    assert line[:2] == ["M", "A"] and bytes.fromhex(line[3]) == b"hi"
    assert image[:8] == b"MD  " + _l(1) and image[40:48] == _l(4) + _l(1) and image[28:32] == _l(37)
    assert image[48:72] == b"GGMQSTATED" + b"%014d" % 1 and image[72:74] == b"C1" and image[74:96] == b"\0" * 22
    assert image[100:101] == b"R" and image[148:152] == b"CSQ1"  # a ReplyToQ stated: the local queue manager
    assert len(image) == EQ.MDLEN


def test_a_stated_message_may_state_its_report_and_the_expiry_mqget_returns():
    def image(**stated):
        st = state(("A", {"messages": [{"data": "x", **stated}]}))
        return bytes.fromhex(EQ.cfg(st, "latin-1").splitlines()[-1].split()[2])

    assert image()[8:12] == _l(0) and image()[16:20] == _l(-1)  # MQRO_NONE, MQEI_UNLIMITED
    stated = image(report=192, expiry=600)
    assert stated[8:12] == _l(192) and stated[16:20] == _l(600)
    assert image(expiry=999999999)[16:20] == _l(999999999)
    for bad in (0, -2, 1000000000):  # IBM: never what a successful MQGET returns
        with pytest.raises(ValueError, match="expiry is -1"):
            image(expiry=bad)


def test_a_scenario_states_its_own_messages_or_queues():
    case = {"mq": state(q("A", "x"), q("B"))}
    assert EQ.state(case, {"mq_messages": {"B": [{"data": "y"}]}})["queues"]["B"]["messages"] == [{"data": "y"}]
    assert EQ.state(case, {})["queues"]["A"]["messages"][0]["data"] == "x"
    assert EQ.state(case, {"mq": state(q("C"))})["queues"].keys() == {"C"}
    assert EQ.state({}, {}) is None
    with pytest.raises(ValueError, match="a queue the"):
        EQ.state(case, {"name": "s", "mq_messages": {"NOPE": []}})
    with pytest.raises(ValueError, match="not a queue name"):
        EQ.cfg(state(q("BAD NAME")), "latin-1")


def test_start_data_is_the_trigger_message_text_or_bytes():
    tm = EQ.start_data({}, {"start_data": [{"mqtm": {"qname": "IN.Q", "applid": "CDRD"}}]}, "latin-1")[0]
    assert len(tm) == 684 and tm[:8] == b"TM  " + _l(1) and tm[8:12] == b"IN.Q" and tm[168:172] == _l(1)
    assert tm[172:176] == b"CDRD"  # ApplType MQAT_CICS, ApplId
    case = {"start_data": [{"text": "AB"}]}
    assert EQ.start_data(case, {}, "latin-1") == [b"AB"]
    assert EQ.start_data(case, {"start_data": [{"hex": "00FF"}]}, "latin-1") == [b"\0\xff"]
    assert EQ.start_data(case, {"start_data": []}, "latin-1") == []


def test_the_oracles_events_read_as_the_runtime_records_them(tmp_path):
    e = EQ.cobol_event("MQGET", {"queue": "A", "cc": "1", "rc": "2080", "len": "10"}, b"abcd")
    assert e == {"event": "MQGET", "queue": "A", "cc": 1, "rc": 2080, "len": 10, "data": "61626364"}
    o = EQ.cobol_event("MQOPEN", {"queue": "A", "cc": "0", "rc": "0", "options": "8194", "hobj": "1"}, b"")
    assert o == {"event": "MQOPEN", "queue": "A", "cc": 0, "rc": 0, "options": 8194, "hobj": 1}
    assert EQ.compare(o, {**o, "rc": 2085}) == [{"field": "rc", "cobol": 0, "java": 2085}]
    (tmp_path / "mq.out").write_text("Q A\nM 00 -\nQ B\n", encoding="ascii")
    assert EQ.queues_left(tmp_path / "mq.out") == {"A": ["00 -"], "B": []}
    assert EQ.queues_left(tmp_path / "none") is None
    left = {"event": "MQ-QUEUES", "queues": {"A": []}}
    assert EQ.compare(left, {**left, "queues": {"A": ["00 -"]}})[0]["field"] == "queues"


def test_a_resp_number_keeps_the_sequence_area_in_columns_73_to_80():
    import equivalence_cics as ec

    line = "016100     IF WS-CICS-RESP1-CD =  DFHRESP(NORMAL)                       01450012"
    out = ec._numbered(line)
    assert out[72:] == "01450012" and len(out) == 80 and out[:72].rstrip().endswith("=  0")
    assert ec._numbered("           IF X = DFHRESP(NOTFND)") == "           IF X = 13"  # no sequence area: as before


# ---- #5278: the burned estates ---------------------------------------------------------------------------------------
BURNED_CORPORA = (
    "aws-mainframe-modernization-carddemo",
    "cics-banking-sample-application-cbsa",
    "cics-genapp",
    "zecs",
    "dbb-mortgage-application",
    "cics-async-api-credit-card-application-example",
)
MQ_CALL = re.compile(r"\bCALL\s+['\"](MQ[A-Z0-9]+)['\"]", re.IGNORECASE)


def _burned_mq_calls() -> dict[str, set[str]]:
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))
    found: dict[str, set[str]] = {}
    for name in BURNED_CORPORA:
        for p in (corpora / name).rglob("*") if (corpora / name).is_dir() else ():
            if p.suffix.lower() not in (".cbl", ".cob", ".cobol") or not p.is_file():
                continue
            for line in p.read_text(encoding="latin-1").splitlines():
                if len(line) > 6 and line[6] not in "*/":  # a comment line names no call
                    for m in MQ_CALL.finditer(line[6:72]):
                        found.setdefault(p.stem.upper(), set()).add(m.group(1).upper())
    return found


def test_no_burned_program_calls_an_mq_routine_the_models_lack():
    """The MQI calls the burned estates make are all modelled (MQINQ / MQSET are used by none of BURNED_CORPORA: #4892)."""
    calls = _burned_mq_calls()
    if not calls:
        pytest.skip("needs the burned mainframe corpora (GITGALAXY_MAINFRAME_CORPORA)")
    assert {"CODATE01", "COACCT01", "COPAUA0C"} <= set(calls)
    used = set().union(*calls.values())
    assert used <= set(SPEC.CALLS), sorted(used - set(SPEC.CALLS))
    assert not used & set(SPEC.UNMODELLED)
    assert not used & {"MQINQ", "MQSET"}
    assert calls["COPAUA0C"] == {"MQOPEN", "MQGET", "MQPUT1", "MQCLOSE"}


BATCH_MQ_NAME = re.compile(r"\bMQ(?:CONNX?|DISC)\b", re.IGNORECASE)


def test_no_burned_program_is_batch_mq():
    """#5259 (W6): every burned MQ program is a CICS program, and no burned source names MQCONN / MQCONNX / MQDISC
    in code (a literal or a data item a dynamic CALL could hold), so batch MQ has no burned consumer to prove."""
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))
    calls = _burned_mq_calls()
    if not calls:
        pytest.skip("needs the burned mainframe corpora (GITGALAXY_MAINFRAME_CORPORA)")
    named: list[str] = []
    cics: dict[str, bool] = {}
    for name in BURNED_CORPORA:
        for p in (corpora / name).rglob("*") if (corpora / name).is_dir() else ():
            if p.suffix.lower() not in (".cbl", ".cob", ".cobol", ".cpy") or not p.is_file():
                continue
            code = [
                ln[6:72] for ln in p.read_text(encoding="latin-1").splitlines() if len(ln) > 6 and ln[6] not in "*/"
            ]
            if any(BATCH_MQ_NAME.search(ln) for ln in code):
                named.append(p.name)
            if p.stem.upper() in calls:
                cics[p.stem.upper()] = any(re.search(r"\bEXEC\s+CICS\b", ln, re.IGNORECASE) for ln in code)
    assert not named, named
    assert cics and all(cics.values()), cics


UOW_MQ_NAME = re.compile(r"\bMQ(?:BEGIN|CMIT|BACK)\b", re.IGNORECASE)


def test_no_burned_program_names_an_mq_unit_of_work_call():
    """#5259 (W5): no burned source names MQBEGIN / MQCMIT / MQBACK in code (a literal or a data item a dynamic CALL could
    hold): every burned MQ unit of work is the CICS task's (SYNCPOINT / ROLLBACK), which is modelled, so MQ's own has no
    burned consumer to prove."""
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))
    if not _burned_mq_calls():
        pytest.skip("needs the burned mainframe corpora (GITGALAXY_MAINFRAME_CORPORA)")
    named: list[str] = []
    for name in BURNED_CORPORA:
        for p in (corpora / name).rglob("*") if (corpora / name).is_dir() else ():
            if p.suffix.lower() not in (".cbl", ".cob", ".cobol", ".cpy") or not p.is_file():
                continue
            code = [
                ln[6:72] for ln in p.read_text(encoding="latin-1").splitlines() if len(ln) > 6 and ln[6] not in "*/"
            ]
            if any(UOW_MQ_NAME.search(ln) for ln in code):
                named.append(p.name)
    assert not named, named


REST_MQ_VERBS = ("MQSUB", "MQSUBRQ")
REST_MQ_NAME = re.compile(r"\b(?:" + "|".join(REST_MQ_VERBS) + r")\b", re.IGNORECASE)


def test_subscription_calls_are_batch_runtime_calls_and_a_cics_hole():
    """#11412 (W18): MQSUB and MQSUBRQ call BatchMq in a batch program, their MQLONGs fullword BINARY; under CICS
    each is a translation hole. MQBEGIN stays refused by name."""
    from gitgalaxy.tools.cobol_to_java.det import mq

    g, G = _gen(False)
    assert _batch_call(mq, g, "MQSUB", _args("HC", "OD", "HO", "HO", "CC", "RC"), "") == [
        "__PACKAGE__.cobolrt.mq.BatchMq.mqsub(f_HC, f_OD, f_HO, f_HO, f_CC, f_RC);"
    ]
    assert _batch_call(mq, g, "MQSUBRQ", _args("HC", "HO", "OPT", "OD", "CC", "RC"), "") == [
        "__PACKAGE__.cobolrt.mq.BatchMq.mqsubrq(f_HC, f_HO, f_OPT, f_OD, f_CC, f_RC);"
    ]
    with pytest.raises(G.Untranslatable, match=r"CALL MQSUB: Hsub HALF is not a fullword BINARY item"):
        mq.call(g, "MQSUB", _args("HC", "OD", "HO", "HALF", "CC", "RC"), "")
    with pytest.raises(G.Untranslatable, match=r"CALL MQSUBRQ: Action C5 is not a fullword BINARY item"):
        mq.call(g, "MQSUBRQ", _args("HC", "HO", "C5", "OD", "CC", "RC"), "")
    cics, G = _gen(True)
    for prog in REST_MQ_VERBS:
        assert prog in SPEC.SUBSCRIPTION_CALLS and prog not in SPEC.UNMODELLED, prog
        with pytest.raises(G.Untranslatable, match=rf"CALL {prog}: subscriptions are modelled for z/OS batch only"):
            mq.call(cics, prog, _args("HC"), "")
    assert set(SPEC.UNMODELLED) == {"MQBEGIN"}
    with pytest.raises(G.Untranslatable, match=r"CALL MQBEGIN: .* not modelled \(register W6\)"):
        mq.call(cics, "MQBEGIN", _args("HC"), "")


def test_message_handle_calls_are_batch_runtime_calls_and_a_cics_hole():
    """#11407 (W6): the seven message-handle verbs are modelled for z/OS batch only; both models answer an MQCRTMH whose
    MQCMHO has no 'CMHO' StrucId with 2461 and refuse a valid one."""
    from gitgalaxy.tools.cobol_to_java.det import mq

    g, G = _gen(True)
    for prog in sorted(SPEC.HANDLE_CALLS):
        assert mq.handles(prog) and prog not in SPEC.UNMODELLED
        with pytest.raises(G.Untranslatable, match=rf"CALL {prog}: message handles are modelled for z/OS batch only"):
            mq.call(g, prog, _args("HC"), "")
    c = MQ_C.read_text(encoding="utf-8")
    java = (RT / "mq" / "QueueManager.java").read_text(encoding="utf-8")
    ((reason, _),) = SPEC.HANDLE_REASONS.items()
    assert f"r = {reason}" in c and f"r = {reason}" in java
    for src in (c, java):
        assert "creating a message handle" in src and "message handles and properties" in src


def test_no_burned_program_names_any_other_mqi_verb():
    """#5259 (W6): no burned source names MQSUB / MQSUBRQ
    in code (a literal or a data item a dynamic CALL could hold), so none has a burned consumer to prove."""
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))
    if not _burned_mq_calls():
        pytest.skip("needs the burned mainframe corpora (GITGALAXY_MAINFRAME_CORPORA)")
    named: list[str] = []
    for name in BURNED_CORPORA:
        for p in (corpora / name).rglob("*") if (corpora / name).is_dir() else ():
            if p.suffix.lower() not in (".cbl", ".cob", ".cobol", ".cpy") or not p.is_file():
                continue
            code = [
                ln[6:72] for ln in p.read_text(encoding="latin-1").splitlines() if len(ln) > 6 and ln[6] not in "*/"
            ]
            if any(REST_MQ_NAME.search(ln) for ln in code):
                named.append(p.name)
    assert not named, named


def _c_masks(*names: str) -> dict[str, int]:
    """The `#define NAME expr` integer masks of ggmq.c (an expression of numbers and earlier defines)."""
    defs: dict[str, int] = {}
    for m in re.finditer(r"^#define\s+(\w+)\s+(\(?[\w |()]+\)?)\s*(?:/\*.*)?$", MQ_C.read_text(), re.MULTILINE):
        try:
            defs[m.group(1)] = eval(m.group(2), {"__builtins__": {}}, dict(defs))  # noqa: S307 -- numbers, | and names
        except NameError:
            continue
    return {n: defs[n] for n in names}


def test_copaua0c_options_sit_inside_what_the_oracle_models():
    """#5278: the option words CardDemo COPAUA0C builds (MQOPEN, MQGET, MQPUT1, MQCLOSE) are all inside the modelled
    sets, so the oracle would not stop its run by name; the values are CMQV's, the masks ggmq.c's own."""
    v = {n: int(val) for n, _, val in _copybook("CMQV") if val is not None and val.lstrip("-").isdigit()}
    masks = _c_masks("OO_MODELLED", "GMO_MODELLED", "PMO_MODELLED")
    get = v["MQGMO-NO-SYNCPOINT"] | v["MQGMO-WAIT"] | v["MQGMO-CONVERT"] | v["MQGMO-FAIL-IF-QUIESCING"]
    put1 = v["MQPMO-NO-SYNCPOINT"] | v["MQPMO-DEFAULT-CONTEXT"]
    assert v["MQOO-INPUT-SHARED"] & ~masks["OO_MODELLED"] == 0
    assert get & ~masks["GMO_MODELLED"] == 0
    assert put1 & ~masks["PMO_MODELLED"] == 0
    assert v["MQCO-NONE"] == 0  # the only MQCLOSE option modelled (W6)


def test_every_burned_program_includes_only_copybooks_the_models_ship():
    """#5278: every CMQ* member a burned program COPYs is a GitGalaxy stand-in, so no MQ copybook gap (CMQGMOV, CMQODV)
    is left to refuse any of them whole; COPAUA0C, CODATE01 and COACCT01 are among them."""
    calls = _burned_mq_calls()
    if not calls:
        pytest.skip("needs the burned mainframe corpora (GITGALAXY_MAINFRAME_CORPORA)")
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))
    copied: dict[str, set[str]] = {}
    for name in BURNED_CORPORA:
        for p in (corpora / name).rglob("*") if (corpora / name).is_dir() else ():
            if p.suffix.lower() in (".cbl", ".cob", ".cobol") and p.is_file():
                text = p.read_text(encoding="latin-1")
                for m in re.findall(r"^.{6}[ \t]+COPY\s+(CMQ\w*)", text, re.M | re.IGNORECASE):
                    copied.setdefault(p.stem.upper(), set()).add(m.upper())
    assert {"CODATE01", "COACCT01", "COPAUA0C"} <= set(copied), sorted(copied)
    used = set().union(*copied.values())
    assert used <= set(SPEC.STAND_INS), sorted(used - set(SPEC.STAND_INS))
    assert all((COPY / f"{n}.cpy").is_file() for n in used)


def test_copaua0c_translates_with_no_mq_hole(tmp_path):
    """#5278: no hole of CardDemo COPAUA0C is an MQ one -- its MQOPEN / MQGET / MQPUT1 / MQCLOSE and the CMQ* layouts
    translate under CICS; EXEC DLI (ISRT, REPL, DLET, #5278) no longer holds it either, and the remaining holes are not
    MQ's (they are named here so a change that moves them is seen)."""
    pytest.importorskip("tree_sitter_language_pack")
    corpora = Path(os.environ.get("GITGALAXY_MAINFRAME_CORPORA", ROOT / ".mainframe_corpora"))
    corpus = corpora / "aws-mainframe-modernization-carddemo"
    src = corpus / "app/app-authorization-ims-db2-mq/cbl/COPAUA0C.cbl"
    if not src.is_file():
        pytest.skip("needs the burned mainframe corpora (GITGALAXY_MAINFRAME_CORPORA)")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    stub = "public class COPAUA0C { void f() { runTask(CicsTask t); } }"  # the marker that makes it a CICS port
    res = P.translate(
        src, [corpus / "app/cpy", corpus / "app/app-authorization-ims-db2-mq/cpy"], stub, "pkg", None, tmp_path
    )
    holes = [str(h) for h in res.stats["holes"]]
    assert holes
    assert not [h for h in holes if re.search(r"\bMQ|CMQ|batch MQ|copybook", h, re.IGNORECASE)], holes
    assert not [h for h in holes if "EXEC DLI" in h], holes
    assert not [h for h in holes if "DIBSTAT" not in h and "KEYLENGTH" not in h
                and "INITIALIZE REPLACING" not in h], holes  # fmt: skip


# ---- publish / subscribe (W18, #11412): MQSUB, MQSUBRQ and the MQCLOSE of a subscription ----------------------------
SO_CREATE_MANAGED, SO_ON_REQUEST, SO_DURABLE = 2 | 32, 2048, 8


def mqsd(topic: str, options: int = SO_CREATE_MANAGED, **f) -> bytes:
    """A version-1 MQSD (IBM's initial values) with its topic string after it, named by VSOffset and VSLength."""
    v = {"version": 1, "length": len(topic), "offset": 312, "ccsid": 0, "subname": 0, "objectname": ""} | f
    no_charv = _l(0) * 5
    return b"".join([
        _c("SD  ", 4), _l(v["version"]), _l(options), _c(v["objectname"], 48), _c("", 12), bytes(40), _l(-1),
        _l(0), _l(v["offset"]), _l(0), _l(v["length"]), _l(v["ccsid"]), _l(0), _l(0), _l(0), _l(v["subname"]), _l(0),
        no_charv, bytes(24), _l(-3), bytes(32), _c("", 32), no_charv, _l(1), no_charv,
    ]) + topic.encode("latin-1")  # fmt: skip


def mqsro(options: int = 0, version: int = 1, strucid: str = "SRO ") -> bytes:
    return _c(strucid, 4) + _l(version) + _l(options) + _l(0)


def SUB(topic: str, options: int = SO_CREATE_MANAGED, **f):
    return ("SUB", mqsd(topic, options, **f).hex())


def SUBRQ(hsub: int, action: int = 1, sro: bytes | None = None):
    return ("SUBRQ", str(hsub), str(action), (sro or mqsro()).hex())


def _topics(*faults: dict, mode: str | None = "batch", topic: str = "ORDERS/NEW") -> dict:
    out = state(q("A"), mode=mode)
    if mode == "batch":
        out["topics"] = {topic: {"retained": {"data": "new order", "format": "MQSTR"}}}
    if faults:
        out["faults"] = list(faults)
    return out


_CONN = (("CONN", "-"), "0/0")
_ON_REQ = SO_CREATE_MANAGED | SO_ON_REQUEST
_PADDED = "ORDERS/NEW".ljust(64)  # MQSASUB's ObjectString: VSLength 64 over a blank padded field
PUBSUB: list[tuple[str, dict, list[tuple[tuple[str, ...], str | None]]]] = [
    (
        "sub-blank-padded-topic-matched",  # trailing blanks are part of the topic (W18, assumed)
        _topics(topic=_PADDED),
        [
            _CONN,
            (SUB(_PADDED), "0/0"),
            (GET(1, G_NOSYNC), "0/0"),
            (SUB(_PADDED + "\0", _ON_REQ, length=-1), "0/0"),  # null terminated: the blanks stay
            (SUBRQ(4), "0/0"),
            (GET(3, G_NOSYNC), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "sub-blanks-make-another-topic",
        _topics(),  # retained on the unpadded "ORDERS/NEW"
        [
            _CONN,
            (SUB(_PADDED), "0/0"),
            (GET(1, G_NOSYNC), "2/2033"),
            (SUB(_PADDED, _ON_REQ), "0/0"),
            (SUBRQ(4), "2/2437"),
            (SUB(" ORDERS/NEW"), "0/0"),  # a leading and an embedded blank are characters like any other
            (GET(5, G_NOSYNC), "2/2033"),
            (SUB("ORDERS NEW"), "0/0"),
            (GET(7, G_NOSYNC), "2/2033"),
            (("END",), None),
        ],
    ),
    (
        "sub-unpadded-does-not-meet-a-padded-topic",
        _topics(topic=_PADDED),
        [
            _CONN,
            (SUB("ORDERS/NEW"), "0/0"),
            (GET(1, G_NOSYNC), "2/2033"),
            (("END",), None),
        ],
    ),
    (
        "sub-retained-sent-at-once",  # MQSASUB
        _topics(),
        [
            _CONN,
            (SUB("ORDERS/NEW"), "0/0"),  # Hobj 1, Hsub 2
            (GET(1, G_NOSYNC), "0/0"),
            (GET(1, G_NOSYNC), "2/2033"),
            (CLOSE(1), "0/0"),
            (CLOSE(2), "0/0"),
            (("DISC",), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "sub-nothing-retained-and-hsub-closed-first",
        _topics(),
        [
            _CONN,
            (SUB("ORDERS/OTHER"), "0/0"),
            (SUB("orders/new", SO_CREATE_MANAGED | FIQ), "0/0"),  # another case, another topic
            (GET(1, G_NOSYNC), "2/2033"),
            (GET(3, G_NOSYNC), "2/2033"),
            (CLOSE(2), "0/0"),
            (CLOSE(1), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "subrq-sends-on-request-only",  # MQSASRQ
        _topics(),
        [
            _CONN,
            (SUB("ORDERS/NEW", _ON_REQ), "0/0"),
            (GET(1, G_NOSYNC), "2/2033"),
            (SUBRQ(2), "0/0"),
            (GET(1, G_NOSYNC), "0/0"),
            (SUBRQ(2), "0/0"),  # sent each time it is asked for
            (GET(1, G_NOSYNC), "0/0"),
            (SUB("ORDERS/STATUS", _ON_REQ), "0/0"),
            (SUBRQ(4), "2/2437"),
            (CLOSE(2), "0/0"),
            (("END",), None),
        ],
    ),
    (
        "sub-faults-and-hconn",
        _topics(
            {"call": "MQSUB", "nth": 2, "reason": 2035},
            {"call": "MQSUBRQ", "nth": 1, "reason": 2009},
        ),
        [
            (SUB("ORDERS/NEW"), "2/2018"),  # before MQCONN; the first MQSUB call
            _CONN,
            (SUB("ORDERS/NEW", _ON_REQ), "2/2035"),
            (SUB("ORDERS/NEW", _ON_REQ), "0/0"),
            (SUBRQ(2), "2/2009"),
            (SUBRQ(2), "0/0"),
            (("HCONN", "7"), None),
            (SUBRQ(2), "2/2018"),
        ],
    ),
]
_PUBSUB_REFUSED = {
    "under-cics": (_topics(mode=None), [SUB("ORDERS/NEW")]),
    "durable": (None, [SUB("ORDERS/NEW", SO_CREATE_MANAGED | SO_DURABLE)]),
    "unmanaged": (None, [SUB("ORDERS/NEW", 2)]),
    "mqsd-version": (None, [SUB("ORDERS/NEW", version=2)]),
    "subname": (None, [SUB("ORDERS/NEW", subname=4)]),
    "objectname": (None, [SUB("ORDERS/NEW", objectname="TOPIC.OBJ")]),
    "wildcard": (None, [SUB("ORDERS/#")]),
    "all-blank-topic": (None, [SUB("    ")]),
    "empty-topic": (None, [SUB("", length=0)]),
    "ccsid": (None, [SUB("ORDERS/NEW", ccsid=1208)]),
    "no-offset": (None, [SUB("ORDERS/NEW", offset=0)]),
    "subrq-without-on-request": (None, [SUB("ORDERS/NEW"), SUBRQ(2)]),
    "subrq-action": (None, [SUB("ORDERS/NEW", _ON_REQ), SUBRQ(2, action=2)]),
    "subrq-mqsro": (None, [SUB("ORDERS/NEW", _ON_REQ), SUBRQ(2, sro=mqsro(version=2))]),
    "subrq-bad-hsub": (None, [SUB("ORDERS/NEW", _ON_REQ), SUBRQ(1)]),
    "subrq-after-hsub-closed": (None, [SUB("ORDERS/NEW", _ON_REQ), CLOSE(2), SUBRQ(2)]),
    "subrq-after-hobj-closed": (None, [SUB("ORDERS/NEW", _ON_REQ), CLOSE(1), SUBRQ(2)]),
    "close-hsub-with-options": (None, [SUB("ORDERS/NEW"), CLOSE(2, 8)]),
    "inquire-managed-queue": (None, [SUB("ORDERS/NEW"), INQ(1, [2016], 0, 48)]),
}
PUBSUB += [
    (
        f"sub-{name}-refused",
        st or _topics(),
        [*([] if st else [_CONN]), *((s, "0/0") for s in steps[:-1]), (steps[-1], REFUSED)],
    )
    for name, (st, steps) in _PUBSUB_REFUSED.items()
]


@pytest.mark.parametrize("name, st, steps", PUBSUB, ids=[s[0] for s in PUBSUB])
def test_the_oracle_model_publishes_and_subscribes_as_ibm_says(c_driver, tmp_path, name, st, steps):
    test_the_oracle_model_gives_ibms_answers(c_driver, tmp_path, name, st, steps)


def test_the_retained_publication_reaches_the_managed_queue(c_driver, tmp_path):
    name, st, steps = PUBSUB[0]
    out = _run_c(c_driver, name, st, steps, tmp_path)
    got = next(x for x in out if x.startswith("GET 0/0"))
    assert bytes.fromhex(got.split(" buf=")[1].split()[0]).startswith(b"new order")
    assert any(x.startswith("EV MQSUB queue=ORDERS/NEW ") and x.endswith("options=34 hobj=1") for x in out), out
    assert not [x for x in out if x.startswith("Q SYSTEM.")]  # a managed queue is not one of the case's queues


@pytest.mark.parametrize(
    "bad",
    [
        {"topics": {"A B": {"retained": {"data": "x"}}}},
        {"topics": {"    ": {"retained": {"data": "x"}}}},
        {"topics": {" A": {"retained": {"data": "x"}}}},
        {"topics": {"A".ljust(257): {"retained": {"data": "x"}}}},
        {"topics": {"A/#": {"retained": {"data": "x"}}}},
        {"topics": {"A": {}}},
        {"topics": {"A": {"retained": {"data": "x", "persistence": 1}}}},
        {"topics": {"A": {"retained": {"data": "x"}}}, "mode": "cics"},
    ],
    ids=["blank", "all-blank", "leading-blank", "over-256", "wildcard", "nothing-retained", "persistent", "cics"],
)
def test_cfg_rejects_a_topic_the_model_does_not_hold(bad):
    with pytest.raises(ValueError, match="topic"):
        EQ.cfg({**QM, "mode": "batch", "queues": {}, **bad}, "latin-1")


def test_cfg_states_a_blank_padded_topic_in_hex_and_both_models_name_it_the_same(c_driver, tmp_path):
    text = EQ.cfg({**QM, **_topics(topic=_PADDED)}, "latin-1")
    assert f"\nT {_PADDED.encode().hex().upper()} " in text
    name, st, steps = next(s for s in PUBSUB if s[0] == "sub-blanks-make-another-topic")
    events = [x.split()[2] for x in _run_c(c_driver, name, st, steps, tmp_path) if x.startswith("EV MQSUB queue=")]
    assert events == [f"queue={t}" for t in ("ORDERS/NEW", "ORDERS/NEW", "~ORDERS/NEW", "ORDERS~NEW")]


def test_a_consumer_is_given_what_ibm_says(c_driver, tmp_path):
    """W17 (#11607), IBM MQ documentation "MQCB_FUNCTION" and "MQCBC": the CallType, the codes, the lengths, the
    CallbackArea kept between calls, and the order of two consumers (assumed: one message a turn)."""

    def given(name):
        script = next(s for s in SCRIPTS if s[0] == f"deliver-{name}")
        lines = [x.split()[2:] for x in _run_c(c_driver, *script, tmp_path) if x.startswith("EV cb ")]
        return [(x[0], dict(f.split("=", 1) for f in x[1:])) for x in lines]

    def text(got):
        return [bytes.fromhex(f["data"]).decode() for _, f in got]

    got = given("batch-drain")
    assert text(got) == ["one", "two"]
    assert [(f["type"], f["answer"], f["area"][-2:]) for _, f in got] == [("6", "0/0", "00"), ("6", "0/0", "01")]
    turns = given("batch-take-turns")
    assert [n for n, _ in turns] == ["PLAIN", "OTHER", "PLAIN"] and text(turns) == ["one", "three", "two"]
    assert text(given("suspend-resume")) == ["one", "two"]
    for name, data, kind, answer, length, buflen in [
        ("truncated-accepted", "on", "6", "1/2079", "3", "2"),
        ("truncated-failed", "on", "7", "1/2080", "3", "2"),
        ("fits", "one", "6", "0/0", "3", "100"),
    ]:
        ((_, f),) = got = given(name)
        assert text(got) == [data]
        assert (f["type"], f["answer"], f["len"], f["buflen"]) == (kind, answer, length, buflen), name
    ((_, f),) = given("empty-wait-interval")
    assert (f["type"], f["answer"], f["data"]) == ("7", "2/2033", "")
    once = given("batch-empty-wait-zero")  # WAIT 0: told once that the queue is empty, after its messages
    assert [f["answer"] for _, f in once] == ["0/0", "0/0", "2/2033"]
    assert text(given("batch-empty-unlimited")) == ["one", "two"]  # an unlimited wait is never told
    assert text(given("batch-browse-next")) == ["one", "two"]
    assert text(given("batch-backout-once")) == ["one", "one", "two"]
    assert text(given("match-correlid")) == ["kay"]


# ---- W18 coverage (#11609): the register's reason-code tables against the pub/sub scripts and refusals --------------
_W18_REASONS = {  # IBM's failure list for each call, plus 2018 (assumed); MQCLOSE: what a subscription handle can meet
    "MQSUB": "2018 2019 2035 2046 2085 2161 2189 2298 2424 2425 2428 2431 2432 2434 2436 2440 2441 2459 2519 2525 2526 "
    "2551 2555 29440",
    "MQSUBRQ": "2018 2046 2161 2298 2437 2438 2525 2526",
    "MQCLOSE": "2009 2018 2019 2035 2045 2046 2161",
}
_W18_CALL = {"SUB": "MQSUB", "SUBRQ": "MQSUBRQ", "CLOSE": "MQCLOSE"}
_W18_EXTRA = {
    "close-hsub-delete": (None, [SUB("ORDERS/NEW"), CLOSE(2, 1)]),
    "subrq-under-cics": (_topics(mode=None), [SUBRQ(2)]),
    "beyond-the-tables": (None, [SUB("ORDERS/NEW")] * 33),
}
_W18_SCRIPTS = [
    (
        "sub-close-hsub-faults",
        _topics(),
        [
            _CONN,
            (SUB("ORDERS/NEW"), "0/0"),  # Hobj 1, Hsub 2
            (("HCONN", "7"), None),
            (CLOSE(2), "2/2018"),
            (("HCONN", "1"), None),
            (CLOSE(2), "0/0"),
            (CLOSE(2), "2/2019"),
            (("END",), None),
        ],
    ),
    *(
        (
            f"sub-{name}-refused",
            st or _topics(),
            [*([] if st else [_CONN]), *((s, "0/0") for s in steps[:-1]), (steps[-1], REFUSED)],
        )
        for name, (st, steps) in _W18_EXTRA.items()
    ),
]


@pytest.mark.parametrize("name, st, steps", _W18_SCRIPTS, ids=[s[0] for s in _W18_SCRIPTS])
def test_the_oracle_model_closes_and_refuses_subscriptions(c_driver, tmp_path, name, st, steps):
    test_the_oracle_model_gives_ibms_answers(c_driver, tmp_path, name, st, steps)


PUBSUB = PUBSUB + _W18_SCRIPTS  # rebound, not extended: the Java parity test reads it at run time


def _w18_tables() -> dict[str, dict[int, str]]:
    text = (ROOT / "docs" / "language_status" / "register" / "W18.md").read_text(encoding="utf-8")
    heads = {"MQSUB": "**MQSUB**\n", "MQSUBRQ": "**MQSUBRQ**\n", "MQCLOSE": "**MQCLOSE of a subscription handle.**"}
    out = {}
    for call, head in heads.items():
        section = text.split(head)[1].split("\n**")[0]
        rows = re.findall(r"^\| (\d+) MQRC_\w+ \|.*\| (modelled|refused|not raised) \|$", section, re.M)
        assert len(rows) == len({r for r, _ in rows}), call
        out[call] = {int(reason): here for reason, here in rows}
    return out


def test_the_subscription_register_entry_lists_ibms_reasons_and_the_scripts_reach_the_modelled_ones():
    """#11609: W18 has every code of each call, and "modelled" is exactly what a script gets the model to answer."""
    tables = _w18_tables()
    assert {call: sorted(rows) for call, rows in tables.items()} == {
        call: sorted(int(r) for r in codes.split()) for call, codes in _W18_REASONS.items()
    }
    answered: dict[str, set[int]] = {call: set() for call in _W18_REASONS}
    for _, st, steps in PUBSUB:
        planned = {(f["call"], f["reason"]) for f in st.get("faults", [])}
        hsubs: set[str] = set()
        for step, want in steps:
            call = _W18_CALL.get(step[0])
            if step[0] == "SUB" and want == "0/0":
                hsubs.add(str(2 * len(hsubs) + 2))  # these scripts open handles only by MQSUB: Hobj, then Hsub
            if not call or (call == "MQCLOSE" and step[1] not in hsubs) or want in (None, REFUSED, "0/0"):
                continue
            reason = int(want.split("/")[1])
            if (call, reason) not in planned:
                answered[call].add(reason)
    assert answered == {call: {r for r, here in rows.items() if here == "modelled"} for call, rows in tables.items()}


def test_every_subscription_refusal_of_the_oracle_is_reached_by_a_script(c_driver, tmp_path):
    """#11609: every refusal ggmq.c words for MQSUB, MQSUBRQ, or a subscription's MQCLOSE / MQINQ."""
    literal = r'"((?:[^"\\]|\\.)*)"'
    calls = re.findall(
        r'refuse\("(MQSUB|MQSUBRQ|MQCLOSE|MQINQ)",\s*((?:"(?:[^"\\]|\\.)*"\s*)+)\)', MQ_C.read_text(encoding="utf-8")
    )
    worded = {(call, "".join(re.findall(literal, what))) for call, what in calls}
    worded = {(c, w) for c, w in worded if c.startswith("MQSUB") or "subscription" in w}
    reached = set()
    for name, st, steps in PUBSUB:
        if not steps or steps[-1][1] != REFUSED:
            continue
        _run_c(c_driver, name, st, steps, tmp_path)
        d = tmp_path / f"c-{name}"
        env = {**{k: os.environ[k] for k in ("SYSTEMROOT", "PATH") if k in os.environ},
               "GGCICS_DIR": str(d), "GGCICS_OUT": str(d), "COB_CURRENT_DATE": CLOCK}  # fmt: skip
        run = subprocess.run([str(c_driver)], input=_feed(steps), capture_output=True, text=True, check=False, env=env)  # noqa: S603
        call, what = run.stderr.strip().split(": ", 1)
        reached.add((call, what.removesuffix(" is not modelled")))
    assert worded, "no refusal literal read from ggmq.c"
    assert not worded - reached, sorted(worded - reached)


def test_a_gets_wait_interval_is_recorded_only_under_mqgmo_wait(c_driver, tmp_path):
    """#11415: the interval changes no answer here (W2) but a real queue manager waits it, so the get's event carries it
    and compare() flags a port that asks for another one. IBM reads WaitInterval only under MQGMO_WAIT."""
    steps = [
        (OPEN("A", INPUT_SHARED), None),
        (GET(1, G_NOSYNC | G_WAIT, wait=5000), None),  # a message is there
        (GET(1, G_NOSYNC | G_WAIT, wait=300), None),  # the queue is empty
        (GET(1, G_NOSYNC, wait=5000), None),
    ]
    out = _run_c(c_driver, "wait-recorded", state(q("A", "m")), steps, tmp_path)
    waits = [re.findall(r" wait=(-?\d+)", x) for x in out if x.startswith("EV MQGET ")]
    assert waits == [["5000"], ["300"], []]
    base = {"queue": "A", "cc": "2", "rc": "2033"}
    asked = EQ.cobol_event("MQGET", {**base, "wait": "5000"}, b"")
    assert EQ.compare(asked, EQ.cobol_event("MQGET", {**base, "wait": "0"}, b"")) == [
        {"field": "wait", "cobol": 5000, "java": 0}
    ]


# ---- the option words MQPUT, MQPUT1 and MQCLOSE pass are part of the event (#11193) ----------------------------------
_PUT_OPTS = 2 | 32 | 8192  # SYNCPOINT + DEFAULT_CONTEXT + FAIL_IF_QUIESCING, as CardDemo COACCT01 builds them
_RECORDED = [
    _CONN,
    (OPEN("A", OUTPUT), "0/0"),
    (PUT(1, "x", _PUT_OPTS), "0/0"),
    (PUT(1, "x"), "0/0"),
    (PUT1("A", "x", _PUT_OPTS), "0/0"),
    (PUT(9, "x", _PUT_OPTS), "2/2019"),  # not a handle: the failed call still passed them
    (PUT(1, "x", _PUT_OPTS), "2/2162"),  # the planned faults
    (PUT1("A", "x", _PUT_OPTS), "2/2162"),
    (CLOSE(1, 8), "2/2162"),
    (CLOSE(9), "2/2019"),
    (CLOSE(1), "0/0"),
    (("END",), None),
]
_RECORDED_FAULTS = [
    {"call": call, "nth": nth, "reason": 2162} for call, nth in (("MQPUT", 4), ("MQPUT1", 2), ("MQCLOSE", 1))
]
SCRIPTS = [*SCRIPTS, ("put-and-close-options", {**state(q("A"), mode="batch"), "faults": _RECORDED_FAULTS}, _RECORDED)]
_SUB_CLOSE = [_CONN, (SUB("ORDERS/NEW"), "0/0"), (CLOSE(2), "0/0"), (("END",), None)]
PUBSUB = [*PUBSUB, ("subscription-close-options", _topics(), _SUB_CLOSE)]


def _event_options(out: list[str]) -> list[tuple[str, int]]:
    return [
        (x.split()[1], int(re.search(r" options=(\d+)", x).group(1)))
        for x in out
        if x.startswith(("EV MQPUT", "EV MQCLOSE"))
    ]


def test_put_and_close_events_carry_the_option_words(c_driver, tmp_path):
    """The Java twin's lines are held to these by the byte-for-byte test (both scripts are in its lists)."""
    name, st, steps = SCRIPTS[-1]
    test_the_oracle_model_gives_ibms_answers(c_driver, tmp_path, name, st, steps)
    out = _run_c(c_driver, name, st, steps, tmp_path)
    assert _event_options(out) == [
        ("MQPUT", _PUT_OPTS),
        ("MQPUT", 0),
        ("MQPUT1", _PUT_OPTS),
        ("MQPUT", _PUT_OPTS),
        ("MQPUT", _PUT_OPTS),
        ("MQPUT1", _PUT_OPTS),
        ("MQCLOSE", 8),
        ("MQCLOSE", 0),
        ("MQCLOSE", 0),
    ]
    name, st, steps = PUBSUB[-1]
    test_the_oracle_model_gives_ibms_answers(c_driver, tmp_path, name, st, steps)
    out = _run_c(c_driver, name, st, steps, tmp_path)
    assert _event_options(out) == [("MQCLOSE", 0)]


def test_a_put_that_passes_other_options_differs():
    """carddemo-coacct01 fec4c968e4: the COMPUTE of MQPMO-OPTIONS deleted leaves the put with none."""
    base = {"queue": "A", "cc": "0", "rc": "0"}
    cobol = EQ.cobol_event("MQPUT", {**base, "options": str(_PUT_OPTS)}, b"")
    java = EQ.cobol_event("MQPUT", {**base, "options": "0"}, b"")
    assert EQ.compare(cobol, java) == [{"field": "options", "cobol": _PUT_OPTS, "java": 0}]
