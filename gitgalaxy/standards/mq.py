"""#4892: the IBM MQ calls (MQI) GitGalaxy models, the one list the det translator (det/mq.py) and the model tests
(tests/cobol_mainframe/test_det_mq.py) read. The models are tests/equivalence/mq/ggmq.c (the oracle's) and
det/cobolrt/mq/QueueManager.java (the port's); the register's W family records what they assume and refuse.

IBM is the reference: "IBM MQ: MQI calls" (https://www.ibm.com/docs/en/ibm-mq/9.3?topic=reference-calls) for each
call's parameters, and "Reason codes" (https://www.ibm.com/docs/en/ibm-mq/9.3?topic=codes-reason) for each code."""

from __future__ import annotations

# call -> its parameters, in order (IBM's names); every one is passed BY REFERENCE
CALLS: dict[str, tuple[str, ...]] = {
    "MQCONN": ("QMgrName", "Hconn", "CompCode", "Reason"),
    "MQCONNX": ("QMgrName", "ConnectOpts", "Hconn", "CompCode", "Reason"),
    "MQDISC": ("Hconn", "CompCode", "Reason"),
    "MQOPEN": ("Hconn", "ObjDesc", "Options", "Hobj", "CompCode", "Reason"),
    "MQCLOSE": ("Hconn", "Hobj", "Options", "CompCode", "Reason"),
    "MQGET": ("Hconn", "Hobj", "MsgDesc", "GetMsgOpts", "BufferLength", "Buffer", "DataLength", "CompCode", "Reason"),
    "MQPUT": ("Hconn", "Hobj", "MsgDesc", "PutMsgOpts", "BufferLength", "Buffer", "CompCode", "Reason"),
    "MQPUT1": ("Hconn", "ObjDesc", "MsgDesc", "PutMsgOpts", "BufferLength", "Buffer", "CompCode", "Reason"),
    "MQCMIT": ("Hconn", "CompCode", "Reason"),
    "MQBACK": ("Hconn", "CompCode", "Reason"),
    "MQINQ": (
        "Hconn",
        "Hobj",
        "SelectorCount",
        "Selectors",
        "IntAttrCount",
        "IntAttrs",
        "CharAttrLength",
        "CharAttrs",
        "CompCode",
        "Reason",
    ),
    # W6 (#11412): one shape, the selector 6 (MQIA_DEF_PRIORITY), which IBM MQ 9.4 "MQSET" Table 1 does not list. The
    # models answer MQCC_FAILED / MQRC_SELECTOR_ERROR 2067 and set nothing (owner ruling 2026-12-21, inferred).
    "MQSET": (
        "Hconn",
        "Hobj",
        "SelectorCount",
        "Selectors",
        "IntAttrCount",
        "IntAttrs",
        "CharAttrLength",
        "CharAttrs",
        "CompCode",
        "Reason",
    ),
    # MQCB / MQCTL (#11607): no delivery, see below
    "MQCB": ("Hconn", "Operation", "CallbackDesc", "Hobj", "MsgDesc", "GetMsgOpts", "CompCode", "Reason"),
    "MQCTL": ("Hconn", "Operation", "ControlOpts", "CompCode", "Reason"),
    # MQSTAT (#11407, register W6): MQSTAT_TYPE_ASYNC_ERROR only. IBM's name for the second parameter is "Type"; it is
    # "StatType" here so that MQLONG does not reach the "Type" of MQSETMP / MQINQMP
    "MQSTAT": ("Hconn", "StatType", "Stat", "CompCode", "Reason"),
    # publish / subscribe (#11412, register W18): see SUBSCRIPTION_CALLS below
    "MQSUB": ("Hconn", "SubDesc", "Hobj", "Hsub", "CompCode", "Reason"),
    "MQSUBRQ": ("Hconn", "Hsub", "Action", "SubRqOpts", "CompCode", "Reason"),
    # message handles and properties (#11407, register W6): see HANDLE_CALLS below
    "MQCRTMH": ("Hconn", "CrtMsgHOpts", "Hmsg", "CompCode", "Reason"),
    "MQDLTMH": ("Hconn", "Hmsg", "DltMsgHOpts", "CompCode", "Reason"),
    "MQSETMP": (
        "Hconn",
        "Hmsg",
        "SetPropOpts",
        "Name",
        "PropDesc",
        "Type",
        "ValueLength",
        "Value",
        "CompCode",
        "Reason",
    ),
    "MQINQMP": (
        "Hconn",
        "Hmsg",
        "InqPropOpts",
        "Name",
        "PropDesc",
        "Type",
        "ValueLength",
        "Value",
        "DataLength",
        "CompCode",
        "Reason",
    ),
    "MQDLTMP": ("Hconn", "Hmsg", "DltPropOpts", "Name", "CompCode", "Reason"),
    "MQMHBUF": (
        "Hconn",
        "Hmsg",
        "MsgHBufOpts",
        "Name",
        "MsgDesc",
        "BufferLength",
        "Buffer",
        "DataLength",
        "CompCode",
        "Reason",
    ),
    "MQBUFMH": (
        "Hconn",
        "Hmsg",
        "BufMsgHOpts",
        "MsgDesc",
        "BufferLength",
        "Buffer",
        "DataLength",
        "CompCode",
        "Reason",
    ),
}

# message handles (#11407, register W6): z/OS batch only here, under CICS a translation hole. The models answer only an
# MQCRTMH that must fail, an MQCMHO whose StrucId is not 'CMHO' (MQRC_CMHO_ERROR 2461, inferred); a valid MQCMHO, and
# each of the other six verbs if a run reaches it, stops the run by name. No message handle is ever created.
HANDLE_CALLS = frozenset({"MQCRTMH", "MQDLTMH", "MQSETMP", "MQINQMP", "MQDLTMP", "MQMHBUF", "MQBUFMH"})
# subscriptions (#11412, register W18): z/OS batch only here, under CICS a translation hole
SUBSCRIPTION_CALLS = frozenset({"MQSUB", "MQSUBRQ"})
# kept apart from REASONS: the CMQV stand-in declares no constant for it
HANDLE_REASONS = {2461: "MQRC_CMHO_ERROR"}

# the MQLONG parameters (MQHCONN / MQHOBJ / MQLONG): a fullword binary item, big-endian on z/OS and in GnuCOBOL's
# BINARY under -std=ibm -- a COMP-5 item is native on the oracle (little-endian), so it is refused (det/mq.py)
MQLONG = frozenset(
    {
        "Hconn",
        "Hobj",
        "Options",
        "Operation",
        "CompCode",
        "Reason",
        "BufferLength",
        "DataLength",
        "SelectorCount",
        "IntAttrCount",
        "CharAttrLength",
        "ReturnCode",
        "StatType",
        "Hsub",
        "Action",
    }
)

# the RRS syncpoint calls (W11, #11508): z/OS batch only, one fullword return code and no Hconn, so not an MQI call of
# CALLS above; under CICS they stay a translation hole (RRS is not the CICS syncpoint manager)
RRS_CALLS: dict[str, tuple[str, ...]] = {"SRRCMIT": ("ReturnCode",), "SRRBACK": ("ReturnCode",)}

# MQCB / MQCTL (#11607, register W6; IBM's semantics and reason codes: W17): the two models keep each handle's callback
# registration and suspension and answer the control calls; a call that would deliver a message stops the run by name.
# The values are the MQOP_* constants of IBM's cmqc (ibm-messaging/mq-golang).
MQCB_OPERATIONS = {"MQOP_REGISTER": 256, "MQOP_DEREGISTER": 512, "MQOP_SUSPEND": 65536, "MQOP_RESUME": 131072}
MQCTL_OPERATIONS = {
    "MQOP_START": 1,
    "MQOP_START_WAIT": 2,
    "MQOP_STOP": 4,
    "MQOP_SUSPEND": 65536,
    "MQOP_RESUME": 131072,
}

# the MQI calls not modelled, each refused by name (a translation hole; the oracle has no symbol for them).
UNMODELLED: dict[str, str] = {
    "MQBEGIN": "a unit of work of MQ's own (W5: no IBM z/OS statement)",
}

# the completion and reason codes the models return (IBM MQ "Reason codes"); anything else is a refusal
COMPLETION = {"MQCC_OK": 0, "MQCC_WARNING": 1, "MQCC_FAILED": 2}
REASONS = {
    0: "MQRC_NONE",
    2002: "MQRC_ALREADY_CONNECTED",
    2005: "MQRC_BUFFER_LENGTH_ERROR",
    2006: "MQRC_CHAR_ATTR_LENGTH_ERROR",
    2008: "MQRC_CHAR_ATTRS_TOO_SHORT",
    2012: "MQRC_ENVIRONMENT_ERROR",
    2018: "MQRC_HCONN_ERROR",
    2019: "MQRC_HOBJ_ERROR",
    2021: "MQRC_INT_ATTR_COUNT_ERROR",
    2022: "MQRC_INT_ATTR_COUNT_TOO_SMALL",
    2033: "MQRC_NO_MSG_AVAILABLE",
    2034: "MQRC_NO_MSG_UNDER_CURSOR",
    2036: "MQRC_NOT_OPEN_FOR_BROWSE",
    2037: "MQRC_NOT_OPEN_FOR_INPUT",
    2038: "MQRC_NOT_OPEN_FOR_INQUIRE",
    2039: "MQRC_NOT_OPEN_FOR_OUTPUT",
    2040: "MQRC_NOT_OPEN_FOR_SET",
    2046: "MQRC_OPTIONS_ERROR",
    2058: "MQRC_Q_MGR_NAME_ERROR",
    2065: "MQRC_SELECTOR_COUNT_ERROR",
    2067: "MQRC_SELECTOR_ERROR",
    2079: "MQRC_TRUNCATED_MSG_ACCEPTED",
    2080: "MQRC_TRUNCATED_MSG_FAILED",
    2085: "MQRC_UNKNOWN_OBJECT_NAME",
    2209: "MQRC_NO_MSG_LOCKED",
    2448: "MQRC_CALLBACK_NOT_REGISTERED",
    2486: "MQRC_CALLBACK_ROUTINE_ERROR",
    2488: "MQRC_OPERATION_ERROR",
}
WARNINGS = frozenset(
    {2002, 2008, 2022, 2079, 2080, 2209}
)  # MQCC_WARNING; every other non-zero reason here is MQCC_FAILED

# IBM's documented lengths of the structures the stand-in copybooks declare (det/copy/CMQ*.cpy; 31-bit z/OS for
# pointer-bearing structures CMQCBDV and CMQSDV: W12, W13)
LENGTHS = {
    "CMQODV": 168,
    "CMQODL": 168,
    "CMQMDV": 324,
    "CMQMDL": 324,
    "CMQMD2V": 364,
    "CMQMD2L": 364,
    "CMQGMOV": 72,
    "CMQGMOL": 72,
    "CMQPMOV": 128,
    "CMQPMOL": 128,
    "CMQTML": 684,
    "CMQCNOV": 12,
    "CMQCNOL": 12,
    "CMQDLHV": 172,
    "CMQPDV": 24,
    "CMQSTSV": 224,
    "CMQCBDV": 156,
    "CMQSDV": 312,
}
# the stand-ins GitGalaxy writes (never IBM's members): shipped only with the model behind them (owner, 2026-10-11)
STAND_INS = (
    "CMQV",
    "CMQODV",
    "CMQODL",
    "CMQMDV",
    "CMQMDL",
    "CMQMD2V",
    "CMQMD2L",
    "CMQGMOV",
    "CMQGMOL",
    "CMQPMOV",
    "CMQPMOL",
    "CMQTML",
    "CMQCNOV",
    "CMQCNOL",
    "CMQDLHV",
    "CMQPDV",
    "CMQSTSV",
    "CMQCBDV",
    "CMQSDV",
)
