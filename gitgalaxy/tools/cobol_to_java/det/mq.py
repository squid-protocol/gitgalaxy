"""#4892 / #5259: a CALL of a modelled MQI routine (MQCONN, MQDISC, MQOPEN, MQGET, MQPUT, MQPUT1, MQCLOSE, MQCMIT,
MQBACK, and the batch-only MQSUB, MQSUBRQ and RRS SRRCMIT / SRRBACK: gitgalaxy/standards/mq.py) on the det runtime's queue manager — cobolrt.cics.DetMq for CICS programs (W10) and
cobolrt.mq.BatchMq for batch programs (W11), both backed by cobolrt.mq.QueueManager (the twin of
tests/equivalence/mq/ggmq.c). Every parameter is passed BY REFERENCE as an item of the program's storage, each MQLONG a
fullword BINARY item. Anything else -- an unmodelled MQI call, a literal or BY CONTENT argument, a COMP-5 MQLONG -- is
a translation hole that names why."""

from __future__ import annotations

import gitgalaxy.tools.cobol_to_java.det.expr as E
from gitgalaxy.standards.mq import (
    CALLS,
    HANDLE_CALLS,
    MQLONG,
    RRS_CALLS,
    SUBSCRIPTION_CALLS,
    UNMODELLED,
)
from gitgalaxy.tools.cobol_to_java.det.cics_common import Untranslatable

RUNTIME = "__PACKAGE__.cobolrt.cics.DetMq"  # CICS port MQI calls (cobolrt/cics/DetMq.java)
BATCH_RUNTIME = "__PACKAGE__.cobolrt.mq.BatchMq"  # batch port MQI calls (cobolrt/mq/BatchMq.java)


def handles(prog: str) -> bool:
    """The program name is an MQI call: modelled (CALLS) or refused by name (UNMODELLED)."""
    return prog in CALLS or prog in RRS_CALLS or prog in UNMODELLED


def call(gen, prog: str, args: list, ind: str) -> list[str]:
    """The Java of `CALL prog USING args` (gen: the det Gen; raises its Untranslatable)."""
    if prog in UNMODELLED:
        raise Untranslatable(f"CALL {prog}: {UNMODELLED[prog]} is not modelled (register W6)")
    if prog in RRS_CALLS and gen.cics is not None:
        raise Untranslatable(
            f"CALL {prog}: RRS commit / backout is z/OS batch only (CICS syncpoints through EXEC CICS, W11)"
        )
    if prog in HANDLE_CALLS and gen.cics is not None:
        raise Untranslatable(f"CALL {prog}: message handles are modelled for z/OS batch only (register W6)")
    if prog in SUBSCRIPTION_CALLS and gen.cics is not None:
        raise Untranslatable(f"CALL {prog}: subscriptions are modelled for z/OS batch only (register W18)")
    params = CALLS[prog] if prog in CALLS else RRS_CALLS[prog]
    if len(args) != len(params) or any(m != "REFERENCE" or not isinstance(a, E.Ref) for m, a in args):
        raise Untranslatable(f"CALL {prog}: {len(params)} items BY REFERENCE expected")
    for p, (_, a) in zip(params, args, strict=True):
        it = gen.resolve(a)
        if p in MQLONG and (it.usage != "BINARY" or it.size != 4 or a.refmod is not None):
            raise Untranslatable(f"CALL {prog}: {p} {a.name} is not a fullword BINARY item (PIC S9(9) BINARY)")
    unpacks: dict[str, None] = {}  # #10822: a typed item stays typed: packed for the call, read back after it
    arg_exprs = [gen.receiver(a, unpacks, kinds=("X", "BIN")) for _, a in args]
    if gen.cics is not None:
        refs = ", ".join(["task", *arg_exprs])
        lines = [ind + RUNTIME + "." + prog.lower() + "(" + refs + ");"]
    else:
        refs = ", ".join(arg_exprs)
        # RETURN-CODE 0 after the call, as the oracle's stub returns 0 to cobc (register W11, as I1 for CBLTDLI)
        rc = gen.field_expr(E.Ref("RETURN-CODE"))
        lines = [ind + BATCH_RUNTIME + "." + prog.lower() + "(" + refs + ");",
                 f"{ind}Cobol.store({rc}, BigDecimal.ZERO, false, CS);"]  # fmt: skip
    ports = getattr(gen, "ports", None)  # #10906 (proto `ports`)
    lines = lines if ports is None else ports.mq(prog, lines, ind)  # #10906 (proto `ports`)
    return [*lines, *(ind + u for u in unpacks)]
