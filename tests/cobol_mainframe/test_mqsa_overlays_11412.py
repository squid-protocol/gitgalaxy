"""#11412: the Warlords level estate (estate-crucible MQSA) ships its own MQ structure stand-ins (MQSMD, MQSOD, MQSGMO,
MQSPMO) with the estate's `MQS-` field names and no StrucId, Version or the later IBM fields; the MQ models (det
cobolrt.mq.QueueManager, tests/equivalence/mq/ggmq.c) read IBM's version-1 layouts and refuse any other StrucId. The
overlays in tests/equivalence/mq/mqsa_overlays keep the estate's names over IBM's layout (register W9), so a case can
name them as its only copy_dirs. They are NOT shadowed ahead of the estate's own members: the translator refuses a COPY
member held by two directories (CopyAmbiguous).

1. the overlay images are IBM's structures byte for byte (sizes, StrucId, Version, initial values);
2. every `MQS-` field the estate's member declares sits in the overlay at IBM's offset for that field;
3. the core MQSA programs translate whole on the overlays alone.
"""

from __future__ import annotations

import os
import re
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
OVERLAYS = ROOT / "tests/equivalence/mq/mqsa_overlays"
sys.path.insert(0, str(ROOT))


def _l(v: int) -> bytes:
    return struct.pack(">i", v)


def _c(s: str, n: int) -> bytes:
    return s.encode("latin-1").ljust(n, b" ")


def _items(path: Path) -> list[tuple[str, int, bytes]]:
    """(name, offset, image) of every elementary item of an overlay (FILLER named "FILLER")."""
    out, off = [], 0
    for line in path.read_text(encoding="ascii").splitlines():
        if line[6:7] == "*" or not line.strip():
            continue
        m = re.fullmatch(r"\s+05\s+([A-Z0-9-]+)\s+PIC\s+(\S+?)(?:\s+(?:BINARY|COMP))?\s+VALUE\s+(.+?)\.\s*", line)
        assert m, line
        name, pic, value = m.groups()
        if pic == "S9(9)":
            img = _l(int(value))
        else:
            n = int(re.fullmatch(r"X\((\d+)\)", pic).group(1))
            img = b"\0" * n if value == "LOW-VALUES" else _c("" if value == "SPACES" else value.strip("'"), n)
        out.append((name, off, img))
        off += len(img)
    return out


def _image(name: str) -> bytes:
    return b"".join(i for _, _, i in _items(OVERLAYS / f"{name}.cpy"))


def _od() -> bytes:
    return b"".join([_c("OD  ", 4), _l(1), _l(1), _c("", 48), _c("", 48), _c("CSQ.*", 48), _c("", 12)])


def _md() -> bytes:
    return b"".join([
        _c("MD  ", 4), _l(2), _l(0), _l(8), _l(-1), _l(0), _l(785), _l(0), _c("MQSTR", 8), _l(-1), _l(1),
        b"\0" * 24, b"\0" * 24, _l(0), _c("", 48), _c("", 48), _c("", 12), b"\0" * 32, _c("", 32), _l(0),
        _c("", 28), _c("", 8), _c("", 8), _c("", 4),
    ])  # fmt: skip


def _gmo() -> bytes:
    # version 2: MatchOptions, then GroupStatus, SegmentStatus, Segmentation and a reserved byte
    return b"".join([_c("GMO ", 4), _l(2), _l(0), _l(0), _l(0), _l(0), _c("", 48), _l(0), b"    "])


def _dlh() -> bytes:
    return b"".join([
        _c("DLH ", 4), _l(1), _l(0), _c("", 48), _c("", 48), _l(785), _l(0), _c("MQSTR", 8), _l(0), _c("", 28),
        _c("", 8), _c("", 8),
    ])  # fmt: skip


def _tm() -> bytes:
    return b"".join(
        [_c("TM  ", 4), _l(1), _c("", 48), _c("", 48), _c("", 64), _l(0), _c("", 256), _c("", 128), _c("", 128)]
    )


def _tmc() -> bytes:
    return b"".join([_c("TMC ", 4), _c("   2", 4), _c("", 48), _c("", 48), _c("", 64), _c("", 4), _c("", 256),
                     _c("", 128), _c("", 128), _c("", 48)])  # fmt: skip


def _pmo() -> bytes:
    return b"".join([_c("PMO ", 4), _l(1), _l(0), _l(-1), _l(0), _l(0), _l(0), _l(0), _c("", 48), _c("", 48)])


def _sts() -> bytes:
    return b"".join([_c("STAT", 4), _l(1), _l(0), _l(0), _l(0), _l(0), _l(0), _l(1)] + [_c("", 48)] * 4)


# MQSMD is version 2: GroupId, MsgSeqNumber, Offset, MsgFlags, OriginalLength follow its 324 bytes, at defaults
_MD_V2_TAIL = b"\0" * 24 + _l(1) + _l(0) + _l(0) + _l(-1)


@pytest.mark.parametrize("name, want, tail", [
    ("MQSMD", _md(), _MD_V2_TAIL), ("MQSOD", _od(), b""), ("MQSGMO", _gmo(), b""), ("MQSPMO", _pmo(), b""),
    ("MQSDLH", _dlh(), b""), ("MQSTM", _tm(), b""), ("MQSTMC2", _tmc(), b""), ("MQSODM", _od(), b""),
    ("MQSST", _sts(), b""),
])  # fmt: skip
def test_each_overlay_is_ibms_structure_with_its_initial_values(name, want, tail):
    assert _image(name) == want + tail
    assert (
        len(want)
        == {
            "MQSMD": 324,
            "MQSOD": 168,
            "MQSGMO": 80,
            "MQSPMO": 128,
            "MQSDLH": 172,
            "MQSTM": 684,
            "MQSTMC2": 732,
            "MQSODM": 168,
            "MQSST": 224,
        }[name]
    )


@pytest.mark.parametrize(
    "name",
    [
        "MQSMD",
        "MQSOD",
        "MQSODM",
        "MQSGMO",
        "MQSPMO",
        "MQSDLH",
        "MQSTM",
        "MQSTMC2",
        "MQSCBD",
        "MQSCBDF",
        "MQSCTLO",
        "MQSCNO",
        "MQSSD",
        "MQSST",
    ],
)
def test_each_overlay_says_it_is_gitgalaxys_not_ibms_nor_the_estates(name):
    head = (OVERLAYS / f"{name}.cpy").read_text(encoding="ascii").split("PIC", 1)[0]
    assert "GitGalaxy-written" in head and "NOT IBM's member" in head and "W9" in head


def test_the_subscription_overlay_is_ibms_mqsd_with_its_topic_field_after_it():
    """#11412: MQSSD is the MQSD the twin tests build (test_det_mq.mqsd), its ObjectString naming the 64-byte topic
    field that follows. The field is blank-padded, and IBM's pages read for this do not say what a trailing blank in a
    topic string means, so the models stop by name on it (register W18)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_det_mq import mqsd

    image = _image("MQSSD")
    assert image[:312] == mqsd("", 0, length=64)
    assert image[312:] == _c("", 64) + _c("", 48)
    offsets = {n: o for n, o, _ in _items(OVERLAYS / "MQSSD.cpy")}
    estate = _estate()
    if estate is None:
        pytest.skip("estate-crucible not checked out (ESTATE_CRUCIBLE_PATH)")
    theirs = re.findall(
        r"^\s+05\s+(MQS-[A-Z0-9-]+)", (estate / "estate/apps/MQSA/copybook/MQSSD.cpy").read_text(), re.M
    )
    assert {f: offsets[f] for f in theirs} == {"MQS-SD-OPTIONS": 8, "MQS-SD-TOPICSTR": 312, "MQS-SD-SUBNAME": 376}


# the offset of every field the estate's own member declares, in IBM's structure (IBM MQ "Developing applications
# reference", the field tables of MQMD / MQOD / MQGMO / MQPMO)
IBM_OFFSET = {
    "MQS-MD-VERSION": 4, "MQS-MSGTYPE": 12, "MQS-FORMAT": 32, "MQS-PERSIST": 44, "MQS-MSGID": 48, "MQS-CORRELID": 72, "MQS-REPLYQ": 100,
    "MQS-GROUPID": 324, "MQS-SEQNO": 348, "MQS-OFFSET": 352, "MQS-MSGFLAGS": 356,
    "MQS-OBJTYPE": 8, "MQS-OBJNAME": 12, "MQS-OBJQMGR": 60,
    "MQS-ODM-OBJTYPE": 8, "MQS-ODM-OBJNAME": 12, "MQS-ODM-OBJQMGR": 60, "MQS-ODM-DYNQNAME": 108,
    "MQS-GMO-OPTIONS": 8, "MQS-GMO-WAITINT": 12, "MQS-GMO-MATCH": 72,
    "MQS-GMO-VERSION": 4, "MQS-GMO-GROUPSTATUS": 76, "MQS-GMO-SEGSTATUS": 77, "MQS-GMO-SEGMENTATION": 78,
    "MQS-PMO-OPTIONS": 8, "MQS-PMO-CONTEXT": 16,
    "MQS-DLH-STRUCID": 0, "MQS-DLH-VERSION": 4, "MQS-DLH-REASON": 8, "MQS-DLH-DESTQ": 12, "MQS-DLH-DESTQMGR": 60,
    "MQS-DLH-ENCODING": 108, "MQS-DLH-CCSID": 112, "MQS-DLH-FORMAT": 116, "MQS-DLH-APPLTYPE": 124,
    "MQS-DLH-APPLNAME": 128, "MQS-DLH-PUTDATE": 156, "MQS-DLH-PUTTIME": 164,
    "MQS-ST-STRUCID": 0, "MQS-ST-VERSION": 4, "MQS-ST-COMPCODE": 8, "MQS-ST-REASON": 12, "MQS-ST-PUTOK": 16,
    "MQS-ST-PUTWARN": 20, "MQS-ST-PUTFAIL": 24, "MQS-ST-OBJTYPE": 28, "MQS-ST-OBJNAME": 32, "MQS-ST-OBJQMGR": 80,
    "MQS-ST-RESOBJ": 128, "MQS-ST-RESQMGR": 176,
    "MQS-TM-STRUCID": 0, "MQS-TM-VERSION": 4, "MQS-TM-QNAME": 8, "MQS-TM-PROCESS": 56, "MQS-TM-TRIGDATA": 104,
    "MQS-TMC-STRUCID": 0, "MQS-TMC-VERSION": 4, "MQS-TMC-QNAME": 8, "MQS-TMC-PROCESS": 56, "MQS-TMC-TRIGDATA": 104,
    "MQS-TMC-APPTYPE": 168, "MQS-TMC-APPLID": 172, "MQS-TMC-ENVDATA": 428, "MQS-TMC-USERDATA": 556,
    "MQS-TMC-QMGRNAME": 684,
    "MQS-TM-APPTYPE": 168, "MQS-TM-APPLID": 172, "MQS-TM-ENVDATA": 428, "MQS-TM-USERDATA": 556,
}  # fmt: skip


def _estate() -> Path | None:
    env = os.environ.get("ESTATE_CRUCIBLE_PATH")
    for p in [Path(env)] if env else [ROOT.parent / "estate-crucible"]:
        if (p / "estate/apps/MQSA/cobol").is_dir():
            return p
    return None


@pytest.mark.parametrize(
    "name", ["MQSMD", "MQSOD", "MQSODM", "MQSGMO", "MQSPMO", "MQSDLH", "MQSTM", "MQSTMC2", "MQSST"]
)
def test_every_estate_field_sits_in_the_overlay_at_ibms_offset(name):
    items = {n: o for n, o, _ in _items(OVERLAYS / f"{name}.cpy") if n != "FILLER"}
    estate = _estate()
    if estate is None:
        pytest.skip("estate-crucible not checked out (ESTATE_CRUCIBLE_PATH)")
    theirs = re.findall(
        r"^\s+05\s+(MQS-[A-Z0-9-]+)", (estate / f"estate/apps/MQSA/copybook/{name}.cpy").read_text(), re.M
    )
    assert theirs
    for f in theirs:
        assert items.get(f) == IBM_OFFSET[f], f


# MQCB / MQCTL's descriptor and options (#11607, register W6): the model reads neither, so these overlays are the
# estate's own declarations, not IBM's MQCBD / MQCTLO
@pytest.mark.parametrize("name, size", [("MQSCBD", 136), ("MQSCTLO", 4)])
def test_the_callback_overlays_declare_what_the_estates_members_declare(name, size):
    assert len(_image(name)) == size
    estate = _estate()
    if estate is None:
        pytest.skip("estate-crucible not checked out (ESTATE_CRUCIBLE_PATH)")
    theirs = estate / f"estate/apps/MQSA/copybook/{name}.cpy"
    assert [" ".join(x.split()) for x in re.findall(r"^\s+05\s.*$", theirs.read_text(), re.M)] == [
        " ".join(x.split()) for x in re.findall(r"^\s+05\s.*$", (OVERLAYS / f"{name}.cpy").read_text(), re.M)
    ]


CORE = {
    "MQSAGET": 0,
    "MQSAPUT": 0,
    "MQSAINQ": 0,
    "MQSADYN": 0,
    "MQSAREP": 0,
    "MQSADLQ": 0,
    "MQSABKO": 0,
    "MQSATRG": 0,
    "MQSATMC": 0,
    "MQSASET": 0,
    "MQSABRW": 0,
    "MQSAUCR": 0,
    "MQSALCK": 0,
    "MQSACBK": 0,
    "MQSAGRP": 0,
    "MQSASGB": 0,
    "MQSAMDL": 0,
    "MQSACNX": 0,
    "MQSACBF": 0,
    "MQSASTA": 0,
}


@pytest.mark.parametrize("prog, holes", sorted(CORE.items()))
def test_the_core_programs_translate_on_the_overlays_alone(prog, holes):
    pytest.importorskip("tree_sitter_language_pack")
    estate = _estate()
    if estate is None:
        pytest.skip("estate-crucible not checked out (ESTATE_CRUCIBLE_PATH)")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    res = P.translate(estate / f"estate/apps/MQSA/cobol/{prog}.cbl", [OVERLAYS], "public class S {\n}\n", "pkg")
    assert len(res.stats["holes"]) == holes


# IBM MQ 9.4, "MQSET - Set object attributes", Table 1: the only attributes MQSET sets are MQIA_DIST_LISTS,
# INHIBIT_GET, INHIBIT_PUT, TRIGGER_CONTROL / DEPTH / MSG_PRIORITY / TYPE and MQCA_TRIGGER_DATA ("No other attributes
# can be set using this call"). The page names no reason code for any other selector, so the
# models' 2067 for selector 6 is our inference (owner ruling 2026-12-21, register W6).
MQSET_SETTABLE_NAMES = {
    "MQIA_DIST_LISTS", "MQIA_INHIBIT_GET", "MQIA_INHIBIT_PUT", "MQIA_TRIGGER_CONTROL",
    "MQIA_TRIGGER_DEPTH", "MQIA_TRIGGER_MSG_PRIORITY", "MQIA_TRIGGER_TYPE", "MQCA_TRIGGER_DATA",
}  # fmt: skip
MQIA_DEF_PRIORITY = 6  # the selector the model's MQINQ reads as DEF_PRIORITY (QueueManager.mqinq)


def test_mqsaset_plants_a_selector_ibm_does_not_list_as_settable_so_mqset_fails_it():
    """#11412: MQSASET's comment says 'inhibit puts' but its one selector is 6 = MQIA_DEF_PRIORITY, which MQSET cannot
    set. MQSET is modelled for that one shape: the call fails with 2067 and sets nothing (owner ruling, inferred)."""
    from gitgalaxy.standards import mq

    assert "MQSET" in mq.CALLS and "MQSET" not in mq.UNMODELLED
    assert "MQIA_DEF_PRIORITY" not in MQSET_SETTABLE_NAMES
    estate = _estate()
    if estate is None:
        pytest.skip("estate-crucible not checked out (ESTATE_CRUCIBLE_PATH)")
    text = (estate / "estate/apps/MQSA/cobol/MQSASET.cbl").read_text()
    assert re.search(rf"WS-SEL-INHIBIT\s+PIC S9\(9\) COMP VALUE {MQIA_DEF_PRIORITY}\.", text)
    assert re.search(r"MOVE 64 TO WS-OO-OPTIONS", text)  # MQOO_SET


# The publish / subscribe programs (#11412): their verbs translate (register W18); no case yet. Translated on the
# overlays plus the estate members the overlays do not replace (MQSSRO is already IBM's MQSRO layout; a COPY member held
# by two directories is ambiguous).
@pytest.mark.parametrize("prog, calls", [("MQSASUB", ("mqsub",)), ("MQSASRQ", ("mqsub", "mqsubrq"))])
def test_the_subscription_programs_translate_whole(prog, calls, tmp_path):
    pytest.importorskip("tree_sitter_language_pack")
    estate = _estate()
    if estate is None:
        pytest.skip("estate-crucible not checked out (ESTATE_CRUCIBLE_PATH)")
    import shutil

    from gitgalaxy.tools.cobol_to_java.det import program as P

    for c in (estate / "estate/apps/MQSA/copybook").glob("*.cpy"):
        if not (OVERLAYS / c.name).exists():
            shutil.copy(c, tmp_path / c.name)
    res = P.translate(
        estate / f"estate/apps/MQSA/cobol/{prog}.cbl", [OVERLAYS, tmp_path], "public class S {\n}\n", "pkg"
    )
    assert not res.stats["holes"]
    java = res.java
    for call in calls:
        assert f"pkg.cobolrt.mq.BatchMq.{call}(" in java, call


def test_mqsacnx_asks_for_a_connection_tag_below_the_version_ibm_needs_for_it():
    """#11412: MQSACNX sets MQS-CNO-OPTIONS to 2 (MQCNO_SERIALIZE_CONN_TAG_Q_MGR) in the version 2 overlay. IBM: the
    connection-tag options are not valid below MQCNO_VERSION_3, so the case's one run is the failing connect (W12)."""
    image = _image("MQSCNO")
    assert image == b"CNO " + _l(2) + _l(0) + _l(0) + bytes(4) + _c("", 28)
    estate = _estate()
    if estate is None:
        pytest.skip("estate-crucible not checked out (ESTATE_CRUCIBLE_PATH)")
    assert re.search(r"MOVE 2 TO MQS-CNO-OPTIONS", (estate / "estate/apps/MQSA/cobol/MQSACNX.cbl").read_text())
    theirs = re.findall(
        r"^\s+05\s+(MQS-[A-Z0-9-]+)", (estate / "estate/apps/MQSA/copybook/MQSCNO.cpy").read_text(), re.M
    )
    offsets = {n: o for n, o, _ in _items(OVERLAYS / "MQSCNO.cpy") if n != "FILLER"}
    assert {f: offsets[f] for f in theirs} == {"MQS-CNO-VERSION": 4, "MQS-CNO-OPTIONS": 8, "MQS-CNO-APPNAME": 20}


# The core calls (#11412, checklist c8d2ce27) MQSAGET, MQSAPUT, MQSAINQ, MQSASET, the browse family (register W14)
# and the callback programs MQSACBK and MQSACBF (#11607)
# each hold a case that runs on the batch MQ model and the overlays alone, with fault runs that state their MQ world and
# say why. A case dropped or a fault run left without a reason fails here.
CORE_CASES = {
    "MQSAGET": {"two-orders", "open-not-authorized", "get-inhibited", "connect-unknown-qmgr"},
    "MQSAPUT": {"connect-unknown-qmgr", "open-not-authorized", "first-put-inhibited", "second-put-inhibited"},
    "MQSAINQ": {"connect-unknown-qmgr", "open-not-authorized", "inquire-fails", "empty-queue"},
    "MQSASET": {"connect-unknown-qmgr", "open-not-authorized", "set-connection-broken"},
    "MQSABRW": {"distinct-ids", "shared-ids-take", "open-not-authorized", "connect-unknown-qmgr"},
    "MQSAUCR": {"empty-queue", "take-inhibited", "open-not-authorized", "connect-unknown-qmgr"},
    "MQSALCK": {"empty-queue", "reread-inhibited", "unlock-quiescing", "open-not-authorized", "connect-unknown-qmgr"},
    "MQSACBK": {"connect-unknown-qmgr", "open-not-authorized"},
    "MQSACBF": {"connect-unknown-qmgr", "open-not-authorized"},
    "MQSAP1G": {
        "first-put1-fails",
        "second-put1-fails",
        "group-incomplete",
        "msg-incomplete",
        "priority-warning",
        "connect-unknown-qmgr",
    },
    "MQSASEG": {
        "open-not-authorized",
        "segment-put-fails",
        "last-segment-put-fails",
        "allowed-put-fails",
        "connect-unknown-qmgr",
    },
    "MQSAGRP": {"open-not-authorized", "member-put-fails", "last-member-put-fails", "connect-unknown-qmgr"},
    "MQSAMDL": {"model-queue-not-defined", "model-open-not-authorized", "put-inhibited", "connect-unknown-qmgr"},
    "MQSASGB": {
        "open-not-authorized",
        "first-segment-put-fails",
        "second-segment-put-fails",
        "connect-unknown-qmgr",
    },
    "MQSASTA": {"connect-unknown-qmgr", "status-connection-broken"},
    "MQSACNX": set(),  # its one run is the failing connect: no queue state or planned failure changes it
}


@pytest.mark.parametrize("prog, runs", sorted(CORE_CASES.items()))
def test_the_core_mqsa_programs_hold_a_batch_mq_case_with_stated_fault_runs(prog, runs):
    import json

    case = json.loads((ROOT / f"tests/equivalence/est-mqsa-{prog.lower()}/case.json").read_text())
    assert case["program"] == prog
    assert case["corpus"] == "estate-crucible"
    assert case["copy_dirs"] == ["@repo/tests/equivalence/mq/mqsa_overlays"]  # the overlays alone (CopyAmbiguous)
    assert case["mq"]["mode"] == "batch"
    assert {f["name"] for f in case["faults"]} >= runs
    for f in case["faults"]:
        assert f.get("why", "").strip(), f["name"]
        assert f.get("mq_faults") or f.get("mq_messages") or f.get("mq_overrides") or f.get("mq"), f["name"]


def test_mqsarrs_translates_whole_now_that_the_rrs_commit_and_backout_are_modelled():
    """#11508 (register W11): SRRCMIT / SRRBACK are batch calls of the MQ model, so MQSARRS has no translation hole."""
    pytest.importorskip("tree_sitter_language_pack")
    estate = _estate()
    if estate is None:
        pytest.skip("estate-crucible not checked out (ESTATE_CRUCIBLE_PATH)")
    import shutil
    import tempfile

    from gitgalaxy.tools.cobol_to_java.det import program as P

    with tempfile.TemporaryDirectory() as td:
        for c in (estate / "estate/apps/MQSA/copybook").glob("*.cpy"):
            if not (OVERLAYS / c.name).exists():
                shutil.copy(c, Path(td) / c.name)
        res = P.translate(
            estate / "estate/apps/MQSA/cobol/MQSARRS.cbl", [OVERLAYS, Path(td)], "public class S {\n}\n", "pkg"
        )
    assert res.stats["holes"] == []
    assert "BatchMq.srrcmit(" in res.java and "BatchMq.srrback(" in res.java


def test_the_rrs_calls_are_batch_only_and_take_one_fullword_return_code():
    from gitgalaxy.standards import mq

    assert mq.RRS_CALLS == {"SRRCMIT": ("ReturnCode",), "SRRBACK": ("ReturnCode",)}
    assert not set(mq.RRS_CALLS) & set(mq.CALLS)
    assert "ReturnCode" in mq.MQLONG


def test_the_planned_mqput1_warnings_are_accepted_for_mqput1_alone():
    """#11412 (register W16): 2049, 2241 and 2242 leave the message put, which both MQ models do for MQPUT1 only."""
    sys.path.insert(0, str(ROOT / "tests/tools"))
    import equivalence_mq as emq

    for reason in (2049, 2241, 2242):
        for verb in emq.EVENTS:
            plan = [{"call": verb, "nth": 1, "reason": reason}]
            if verb == "MQPUT1":
                assert emq.fault_plan(plan, "s") == plan
            else:
                with pytest.raises(ValueError, match="not one IBM gives"):
                    emq.fault_plan(plan, "s")


def test_mqsacbf_sets_the_stand_in_entry_address_and_fails_its_mqcb():
    """#11509 (register W12): SET TO ENTRY writes a stand-in only MQCB takes. Its Operation is 1, none of MQCB's own, so
    the call fails (register W6) and est-mqsa-mqsacbf proves it (#11412). The overlay changes the estate's member in one
    word: FUNCTION-POINTER, which GnuCOBOL does not compile, to PROCEDURE-POINTER."""
    pytest.importorskip("tree_sitter_language_pack")
    estate = _estate()
    if estate is None:
        pytest.skip("estate-crucible not checked out (ESTATE_CRUCIBLE_PATH)")
    from gitgalaxy.tools.cobol_to_java.det import program as P

    def declared(path: Path) -> list[str]:
        return [" ".join(x.split()) for x in re.findall(r"^\s+05\s.*$", path.read_text(), re.M)]

    theirs = declared(estate / "estate/apps/MQSA/copybook/MQSCBDF.cpy")
    assert declared(OVERLAYS / "MQSCBDF.cpy") == [x.replace("FUNCTION-POINTER", "PROCEDURE-POINTER") for x in theirs]
    res = P.translate(estate / "estate/apps/MQSA/cobol/MQSACBF.cbl", [OVERLAYS], "public class S {\n}\n", "pkg")
    assert res.stats["holes"] == []
    assert "Cobol.moveFigurative(Figurative.HIGH_VALUES, " in res.java and "mqcb(" in res.java
