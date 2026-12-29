"""
IMS DL/I databases in the equivalence harness (#4893; see equivalence.py).

A batch case's `"ims"` section states the databases a DL/I program (IMS enters its ENTRY 'DLITCBL' with its PCBs; it
issues CALL 'CBLTDLI') runs against, and both sides run on the same stated content:

    "ims": {"dbd": ["<corpus path of a DBDGEN source>", ...], "psb": "<corpus path of the PSBGEN source>",
            "seed": {"<DBD>": {"unload": "<corpus path>"} | {"segments": [{"segment": S, "text" | "hex": ...}]}},
            "segments": {"<SEGM>": {"copybook": "<corpus path>", "record": "<01 name>"}},
            "psb_source": "<PSBGEN text, instead of psb>",
            "compare": ["<DBD>", ...]}

The DBD and PSB sources are read by the engine's own macro reader (gitgalaxy/core/ims_gen.py); what this model does
not model is refused here by name (Unsupported): logical relationships (an LCHILD to a DBD the case does not ship is
tolerated, #11427), variable-length segments, a non-unique sequence field, a missing one outside HDAM / PHDAM, an I/O PCB (CMPAT=YES, TYPE=TP: IMS TM), PROCSEQ (a
secondary index), a PROCOPT with L beside other options, segment-level PROCOPT and partial sensitivity. A DB PCB with PROCOPT L / LS
(#5233) is load mode: ISRT only, into an empty database no other PCB shares. A GSAM database
(#5233) is modelled as a load-mode output only: ACCESS=(GSAM,..) with fixed RECORD=(n), a TYPE=GSAM PCB with PROCOPT
LS, and ISRT; it takes `"gsam": {"<DBD>": {"copybook": ..., "record": ...}}` to compare its records by field. Its entry
may state `"dsntype": "LARGE"` or `"BASIC"` (#10046; unstated: basic, register I4): the PCB mask's key feedback length
is 16 for a large format data set, 12 otherwise. The case's `job` / `step` may settle it too: DSNTYPE on the DD that
allocates the data set the load writes (`job_dsntype`); a case that says otherwise is refused.
HDAM / PHDAM (#11427, register I9): the randomizer's root order is not modelled; roots read in key order where a
sequence field is declared, else in load order, and a segment with no sequence field is read-only (ISRT / REPL / DLET
refused by both sides, no key feedback bytes). A program whose result depends on that order is ASSUMED, never proven.
`{"unload": ...}` reads an HD reorganization unload (DFSURGU0) of the corpus: its segments, EBCDIC, each laid out by
its copybook (`segments`) into the case's data page (text through CCSID 037, COMP / COMP-3 bytes as they are), its
trailer's segment counts checked.

A CICS scenario may state its own `"ims_seed": {"<DBD>": {"insert": [{"after": N, "segment": S, "fields": {F: v}}]}}`
(#6072): a segment of the DBD's unload seed inserted after its Nth record (the record numbers of the unload), a copy of
the `like` record (default: the one it follows) with the fields stated encoded by their PIC / USAGE. The sequence key
must stay unique and ascending among its neighbours; everything else is refused by name. `"times": N, "count_up": F`
states N such segments in a row, the numeric field F one higher in each (#11193). The Java side then stages
that scenario's database in its own directory (`dli-<scenario>`).
A batch case's `faults` entry may state the same `ims_seed` (#6967): that run's COBOL side stages its own
`dli` directory and the Java run reads those very files.

Written for both sides into one directory (`stage`): dbd.cfg, psb.cfg and seed.<DBD> (tests/equivalence/ims/ggdli.c
documents the format); each side writes <DBD>.out, the database as the step left it, compared segment by segment
(`diff_db`) with every field of its segment's layout; a GSAM database's .out is its records, compared record by record.
"""

from __future__ import annotations

import io
import mmap
import re
import sys
from collections.abc import Iterator
from itertools import zip_longest
from pathlib import Path
from typing import IO, Any

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from gitgalaxy.core.ims_gen import ims_gen_macros  # noqa: E402
from gitgalaxy.core.jcl_proc import JclProcRefused, _job_statements, _step_dds, _substitute  # noqa: E402
from gitgalaxy.core.job_flow import _parm, _split  # noqa: E402

import equivalence_common as common  # noqa: E402
import equivalence_inputs  # noqa: E402

STUB = Path(__file__).resolve().parents[1] / "equivalence" / "ims" / "ggdli.c"
MASK = 36  # the DB PCB mask before its key feedback area (IMS Application Programming, "DB PCB mask")
AREA = 4096  # the area the COBOL driver passes per PCB: at least the PCB, and every byte a LINKAGE mask may name
ACCESS = ("HIDAM", "PHIDAM", "HISAM", "SHISAM")
HASHED = ("HDAM", "PHDAM")  # #11427 (I9): root order is the randomizer's; modelled as the stated order, ASSUMED


class Unsupported(ValueError):
    """What the DL/I model does not model: the case is not runnable faithfully."""


def _keyed(attributes: str, key: str) -> str | None:
    m = re.search(rf"(?:^|,)\s*{key}\s*=\s*(\([^)]*\)+|[^,\s]+)", attributes or "", re.I)
    return m.group(1).upper() if m else None


def dbd(text: str, where: str) -> dict[str, Any]:
    """One DBD source: {name, segments: [{name, parent, bytes, fields: [{name, start, bytes, type, seq}]}]}."""
    rows = ims_gen_macros(text)
    db = next((r for r in rows if r["kind"] == "DBD"), None)
    if db is None:
        raise Unsupported(f"{where}: no DBD statement")
    access = (db["access"] or "").upper()
    if access == "GSAM":  # #5233: a sequential file of fixed-length records, no hierarchy
        sets = [r for r in rows if r["kind"] == "DATASET"]
        rec = _keyed(sets[0]["attributes"], "RECORD") if len(sets) == 1 else None
        n = (rec or "").strip("()").split(",")[0]
        if not n.isdigit() or int(n) == 0 or (_keyed(sets[0]["attributes"], "RECFM") or "F") != "F":
            raise Unsupported(f"{where}: a GSAM database needs one DATASET with RECORD=(n) and RECFM=F (variable and "
                              "blocked formats are not modelled)")  # fmt: skip
        return {"name": db["name"].upper(), "gsam": int(n), "segments": []}
    if access not in ACCESS + HASHED:
        raise Unsupported(f"{where}: ACCESS={access or '?'} (only {', '.join(ACCESS + HASHED)}: a GSAM / INDEX / "
                          "LOGICAL / DEDB database is no hierarchy here)")  # fmt: skip
    if re.search(r"(?im)^(?!\*)[^\s]*\s+XDFLD\s", text):  # ims_gen_macros drops XDFLD: read it off the source
        raise Unsupported(f"{where}: XDFLD (a secondary index) is not modelled")
    segs: list[dict[str, Any]] = []
    lchild: list[str] = []
    for r in rows:
        attrs = r["attributes"] or ""
        if r["kind"] == "LCHILD" and not re.search(r"POINTER\s*=\s*\(?\s*INDX?\b", attrs, re.I):
            if r["dbd_name"] and not _keyed(
                attrs, "POINTER"
            ):  # #11427 (I9): the logical child's DBD, named, maybe absent
                lchild.append(r["dbd_name"].upper())
                continue
            raise Unsupported(
                f"{where}: LCHILD {r['name']} is not a primary index (a logical relationship: not modelled)"
            )
        if r["kind"] == "SEGM":
            parent = (r["parent"] or "0").strip("()").split(",")[0].strip().upper() or "0"
            if _keyed(attrs, "SOURCE") or re.search(r"PARENT\s*=\s*\(\([^)]*\)\s*,\s*\(", attrs, re.I):
                raise Unsupported(f"{where}: SEGM {r['name']} has a logical relationship (not modelled)")
            if r["bytes"] is None or re.search(r"BYTES\s*=\s*\(\s*\d+\s*,", attrs, re.I):
                raise Unsupported(f"{where}: SEGM {r['name']}: a variable-length segment (not modelled)")
            segs.append({"name": r["name"].upper(), "parent": parent, "bytes": r["bytes"], "fields": []})
        elif r["kind"] == "FIELD" and segs:
            names = (_keyed(attrs, "NAME") or "").strip("()").split(",")
            seq = len(names) > 1 and names[1].strip() == "SEQ"
            if seq and (len(names) < 3 or names[2].strip() != "U"):
                raise Unsupported(f"{where}: FIELD {r['name']}: a non-unique sequence field (not modelled)")
            if r["start"] is None or r["bytes"] is None:
                raise Unsupported(f"{where}: FIELD {r['name']}: START / BYTES not literal")
            segs[-1]["fields"].append({"name": r["name"].upper(), "start": r["start"], "bytes": r["bytes"],
                                       "type": (_keyed(attrs, "TYPE") or "C")[0], "seq": seq})  # fmt: skip
    for s in segs:
        # #11427 (I9): under HDAM / PHDAM a segment with no sequence field is read in load order and never written
        if not any(f["seq"] for f in s["fields"]) and access not in HASHED:
            raise Unsupported(f"{where}: SEGM {s['name']} has no sequence field (twin order FIRST / LAST / HERE: "
                              "not modelled)")  # fmt: skip
    return {"name": db["name"].upper(), "segments": segs, "lchild": lchild}


def psb(
    text: str, where: str, dbds: dict[str, dict[str, Any]], bmp: bool = False, cics: bool = False
) -> list[dict[str, Any]]:
    """The PSB's DB PCBs, in order: [{dbd, procopt, keylen}]; an I/O PCB, or what else is not modelled,
    refused. `bmp`: the program is a BMP (#5857), which IMS enters with the I/O PCB first (CMPAT=YES): required then,
    and refused otherwise. `cics`: EXEC DLI numbers the DB PCBs from 1 (no I/O PCB first), so CMPAT=YES changes nothing
    (I5 ASSUMPTION, no IBM text cited)."""
    rows = ims_gen_macros(text)
    gen = next((r for r in rows if r["kind"] == "PSBGEN"), None)
    if gen is None:
        raise Unsupported(f"{where}: no PSBGEN statement")
    compat = (_keyed(gen["attributes"], "CMPAT") or "NO") == "YES"
    if compat and not bmp and not cics:
        raise Unsupported(f"{where}: CMPAT=YES (IMS passes an I/O PCB first: only a BMP entered USING its I/O PCB "
                          "is modelled)")  # fmt: skip
    if bmp and not compat:
        raise Unsupported(f"{where}: a BMP is entered with the I/O PCB first, which needs CMPAT=YES")
    pcbs: list[dict[str, Any]] = []
    for r in rows:
        attrs = r["attributes"] or ""
        if r["kind"] == "PCB":
            if (r["pcb_type"] or "").upper() == "GSAM":  # #5233: load mode (LS), ISRT only
                name = (r["dbd_name"] or "").upper()
                if not dbds.get(name, {}).get("gsam"):
                    raise Unsupported(f"{where}: PCB {r['name']}: GSAM DBD {name} is not one of the case's DBDs")
                if (r["procopt"] or "").upper() != "LS":
                    raise Unsupported(f"{where}: PCB {r['name']}: GSAM PROCOPT={r['procopt']} (only LS, load mode, "
                                      "is modelled: reading a GSAM file is not)")  # fmt: skip
                pcbs.append({"dbd": name, "procopt": "LS", "keylen": 0, "gsam": dbds[name]["gsam"], "sensegs": []})
                if dbds[name].get("large"):
                    pcbs[-1]["large"] = True
                continue
            if (r["pcb_type"] or "").upper() == "TP" and bmp:  # #4893 (I8): IMS TM alternate TP PCB
                modify = (_keyed(attrs, "MODIFY") or "NO").upper() == "YES"
                dest = "*" if modify else (_keyed(attrs, "NAME") or _keyed(attrs, "LTERM") or "").upper()
                if not dest:
                    raise Unsupported(f"{where}: TYPE=TP PCB needs MODIFY=YES or NAME=/LTERM=")
                pcbs.append({"tp": True, "dest": dest, "sensegs": []})
                continue
            if (r["pcb_type"] or "").upper() != "DB":
                raise Unsupported(f"{where}: a TYPE={r['pcb_type']} PCB (an I/O or alternate PCB: not modelled)")
            if _keyed(attrs, "PROCSEQ"):
                raise Unsupported(f"{where}: PCB {r['name']}: PROCSEQ (a secondary index) is not modelled")
            procopt = (r["procopt"] or "A").upper()
            if "L" in procopt and procopt not in ("L", "LS"):
                raise Unsupported(f"{where}: PCB {r['name']}: PROCOPT={procopt} (load mode with another option is not "
                                  "modelled: only L / LS alone)")  # fmt: skip
            if "L" in procopt and cics:
                raise Unsupported(f"{where}: PCB {r['name']}: PROCOPT={procopt} (load mode under CICS is not modelled)")
            name = (r["dbd_name"] or "").upper()
            if name not in dbds:
                raise Unsupported(f"{where}: PCB {r['name']}: DBD {name} is not one of the case's DBDs")
            keylen = _keyed(attrs, "KEYLEN")
            if not (keylen or "").isdigit():
                raise Unsupported(f"{where}: PCB {r['name']}: KEYLEN not literal")
            pcbs.append({"dbd": name, "procopt": procopt[:4], "keylen": int(keylen or 0), "sensegs": []})
        elif r["kind"] == "SENSEG" and pcbs:
            if r["procopt"]:
                raise Unsupported(f"{where}: SENSEG {r['name']}: a segment-level PROCOPT is not modelled")
            pcbs[-1]["sensegs"].append((r["name"] or "").upper())
    for p in pcbs:
        if p.get("gsam") or p.get("tp"):
            continue
        if p["procopt"] in ("L", "LS") and sum(q.get("dbd") == p["dbd"] for q in pcbs) > 1:
            raise Unsupported(f"{where}: a load-mode PCB on {p['dbd']} beside another PCB on it (the database is "
                              "empty until the load ends: not modelled)")  # fmt: skip
        every = [s["name"] for s in dbds[p["dbd"]]["segments"]]
        if sorted(p["sensegs"]) != sorted(every):
            raise Unsupported(f"{where}: a PCB on {p['dbd']} sensitive to {p['sensegs']}, not to every segment "
                              "(partial sensitivity is not modelled)")  # fmt: skip
    return pcbs


def gsam_out_dd(text: str) -> str | None:
    """The ddname a load of this GSAM DBD writes: DATASET DD2, else DD1 (IBM IMS 15.3, "DSET segment type format").
    None for ACCESS=(GSAM,VSAM): DSNTYPE's LARGE and BASIC are for a data set that is not VSAM."""
    rows = ims_gen_macros(text)
    db = next(r for r in rows if r["kind"] == "DBD")
    if "VSAM" in (_keyed(db["attributes"], "ACCESS") or ""):
        return None
    attrs = next(r["attributes"] for r in rows if r["kind"] == "DATASET")
    return _keyed(attrs, "DD2") or _keyed(attrs, "DD1")


def _dd_dsntype(text: str, job: str, step: str, dd: str) -> str | None:
    """DSNTYPE as one member's `job` codes it on `step`'s DD `dd`, for a data set that DD allocates (DISP status NEW,
    coded or omitted); None where the DD settles nothing. A procedure's DDs and INCLUDE groups are not read."""
    statements, in_proc = [], False
    for st in _job_statements(text, job):  # an in-stream procedure's steps are not the job's own
        in_proc = in_proc or st[2] == "PROC"
        if not in_proc:
            statements.append(st)
        in_proc = in_proc and st[2] != "PEND"
    values: dict[str, str] = {}
    for _line, name, op, field in statements:  # the SET values in force at the step
        if op == "SET":
            values.update({k: _parm(v, sublist=False) or "" for k, v in _split(field) if k})
        elif op == "EXEC" and name == step:
            break
    steps = _step_dds([st for st in statements if st[2] != "SET"])
    dds = next((s["dd"] for s in steps if s["name"] == step), [])
    keyed = next((k for n, k in dds if n == dd), {})
    if "DSNTYPE" not in keyed or "DUMMY" in keyed:
        return None

    def first(key: str) -> str:
        value = _substitute(keyed.get(key, ""), values) or ""
        return value.strip().strip("()").split(",")[0].strip().upper()

    if (first("DISP") or "NEW") != "NEW":  # ASSUMED (I4): an existing data set keeps the format it has
        return None
    return first("DSNTYPE") or None


def job_dsntype(corpus: Path, job: str, step: str, dd: str) -> str | None:
    """The format (`LARGE` / `BASIC`) the case's job allocates `step`'s DD `dd` with (#10046), read from every `*.jcl`
    member of the corpus that holds that job; None where none of them settles it."""
    found: set[str | None] = set()
    where = f"job {job} step {step} DD {dd}"
    for path in sorted(p for p in corpus.rglob("*") if p.suffix.lower() == ".jcl" and p.is_file()):
        text = path.read_text(encoding="latin-1")
        try:
            if _job_statements(text, job):
                found.add(_dd_dsntype(text, job.upper(), step.upper(), dd))
        except JclProcRefused as e:
            raise Unsupported(f"{where} ({path.name}): {e}") from e
    if len(found) > 1:
        raise Unsupported(f"{where}: the corpus's members of that job disagree on DSNTYPE")
    value = next(iter(found), None)
    if value not in (None, "BASIC", "LARGE"):
        raise Unsupported(f"{where}: DSNTYPE={value} (only BASIC and LARGE are modelled)")
    return value


def dbd_definitions(case: dict[str, Any], corpus: Path) -> dict[str, dict[str, Any]]:
    """The case's DBDs by name (the PSB, which depends on how the program is entered, not read)."""
    dbds: dict[str, dict[str, Any]] = {}
    out_dds: dict[str, str] = {}  # each GSAM DBD's output ddname
    for rel in case["ims"]["dbd"]:
        text = (corpus / rel).read_text(encoding="latin-1")
        d = dbd(text, rel)
        dbds[d["name"]] = d
        if d.get("gsam") and (dd := gsam_out_dd(text)):
            out_dds[d["name"]] = dd
    for d in dbds.values():  # #11427 (I9): an LCHILD to a DBD the case ships is a logical relationship in play
        for target in d.get("lchild", []):
            if target in dbds:
                raise Unsupported(f"DBD {d['name']}: LCHILD to {target}, which the case ships (a logical relationship: "
                                  "not modelled)")  # fmt: skip
    # #10046: neither the DBD nor the PSB states a GSAM data set's format, so the case or its job does
    for name, spec in case["ims"].get("gsam", {}).items():
        if "dsntype" not in spec:
            continue
        if not dbds.get(name, {}).get("gsam"):
            raise Unsupported(f"ims.gsam.{name}: a dsntype on what is not one of the case's GSAM DBDs")
        if spec["dsntype"] not in ("BASIC", "LARGE"):
            raise Unsupported(f"ims.gsam.{name}: dsntype {spec['dsntype']} (only BASIC and LARGE are modelled)")
        if spec["dsntype"] == "LARGE":
            dbds[name]["large"] = True
    if case.get("job") and case.get("step"):
        for name, dd in out_dds.items():
            coded = job_dsntype(corpus, case["job"], case["step"], dd)
            stated = case["ims"].get("gsam", {}).get(name, {}).get("dsntype")
            if coded and stated and coded != stated:
                raise Unsupported(f"ims.gsam.{name}: dsntype {stated}, but the job's DD {dd} codes DSNTYPE={coded}")
            if coded == "LARGE":
                dbds[name]["large"] = True
    return dbds


def definitions(
    case: dict[str, Any], corpus: Path, bmp: bool = False, cics: bool = False
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    ims = case["ims"]
    dbds = dbd_definitions(case, corpus)
    if "psb_source" in ims:  # #11427 (I9): a PSBGEN the case states, for a database the app's own PSB leaves out
        return dbds, psb(ims["psb_source"], "ims.psb_source", dbds, bmp, cics)
    return dbds, psb((corpus / ims["psb"]).read_text(encoding="latin-1"), ims["psb"], dbds, bmp, cics)


def _layout(case: dict[str, Any], corpus: Path, seg: str) -> list[dict[str, Any]] | None:
    spec = case["ims"].get("segments", {}).get(seg)
    if not spec:
        return None
    dirs = [common.copy_dir(corpus, d) for d in case.get("copy_dirs", [])]
    return common.layout_fields(corpus, spec["copybook"], spec.get("record"), copy_dirs=[*dirs, corpus],
                                occurrences=True)  # fmt: skip


MAPPED_FROM = 256 * 1024 * 1024  # #11193: a database output this long is mapped, not read into memory
_CHUNK = 16 * 1024 * 1024


class _Mapped(mmap.mmap):
    """A database output too large to hold: its file mapped, and equal to what has the same bytes, as `bytes` is."""

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, (bytes, mmap.mmap)):
            return NotImplemented
        return len(self) == len(other) and all(
            self[i : i + _CHUNK] == other[i : i + _CHUNK] for i in range(0, len(self), _CHUNK)
        )

    def __ne__(self, other: object) -> bool:
        equal = self.__eq__(other)
        return equal if equal is NotImplemented else not equal

    __hash__ = None  # type: ignore[assignment]


def read_output(path: Path) -> Any:
    """A database as a run left it: b"" when it wrote none; `bytes`, or for a very large one a mapping of its file."""
    if not path.is_file():
        return b""
    if path.stat().st_size < MAPPED_FROM:
        return path.read_bytes()
    with path.open("rb") as f:
        return _Mapped(f.fileno(), 0, access=mmap.ACCESS_READ)


def _declared_comp5(case: dict[str, Any], layout: list[dict[str, Any]] | None) -> bool:
    """#7646: the case declares comp5_byte_order and the record has a layout to reverse by: the oracle side is then read
    as z/OS holds its COMP-5 fields, so raw equality no longer means equal."""
    return bool(layout) and "comp5_byte_order" in common.declared_differences(case)


def _binary(f: dict[str, Any]) -> bool:
    return (f.get("usage") or "DISPLAY").upper() not in ("DISPLAY", "")


def from_ebcdic(data: bytes, layout: list[dict[str, Any]], enc: str) -> bytes:
    """A segment's EBCDIC bytes in the case's data page: text through CCSID 037, COMP / COMP-3 / POINTER bytes kept."""
    out = bytearray(data.decode("cp037").encode(enc))
    if len(out) != len(data):
        raise Unsupported(f"data page {enc} is not single-byte: a segment cannot be laid out")
    for f in layout:
        if _binary(f):
            out[f["offset"] : f["offset"] + f["bytes"]] = data[f["offset"] : f["offset"] + f["bytes"]]
    return bytes(out)


def unload(path: Path) -> list[tuple[str, bytes]]:
    """An HD reorganization unload (DFSURGU0, the corpus's own): [(segment, its EBCDIC data)] in hierarchic sequence.
    Each record: a halfword length, a halfword of zeros, the segment level and flag bytes, a halfword, the segment's
    length (halfword) and name (8 bytes, EBCDIC) at offset 8 / 10, its data the `length` bytes before the record's
    last byte. The first record (level 0) is the header, the last (level 0) the trailer: per segment type its name and,
    32 bytes on, a fullword count of its segments -- checked against what was read, so a misread layout is never
    seeded."""
    raw = path.read_bytes()
    recs, i = [], 0
    while i + 2 <= len(raw):
        n = int.from_bytes(raw[i : i + 2], "big")
        if n < 18 or i + n > len(raw):
            raise Unsupported(f"{path.name}: record at {i} has length {n}: not an HD unload")
        recs.append(raw[i : i + n])
        i += n
    if len(recs) < 2 or recs[0][4] != 0 or recs[-1][4] != 0:
        raise Unsupported(f"{path.name}: no header / trailer record: not an HD unload")
    segs = []
    for r in recs[1:-1]:
        length = int.from_bytes(r[8:10], "big")
        if length + 19 > len(r):
            raise Unsupported(f"{path.name}: a segment longer than its record")
        segs.append((r[10:18].decode("cp037").rstrip(), r[len(r) - length - 1 : len(r) - 1]))
    seen: dict[str, int] = {}
    for name, _ in segs:
        seen[name] = seen.get(name, 0) + 1
    trailer = recs[-1]
    for name, n in seen.items():
        at = trailer.find(name.ljust(8).encode("cp037"))
        count = int.from_bytes(trailer[at + 32 : at + 36], "big") if at >= 0 else None
        if count != n:
            raise Unsupported(f"{path.name}: {n} {name} segments read, the trailer counts {count}")
    return segs


def _insert(
    entries: list[tuple[int, str, bytes]],
    ins: dict[str, Any],
    case: dict[str, Any],
    corpus: Path,
    db: dict[str, Any],
    sizes: dict[str, int],
    enc: str,
) -> None:
    """#6072: one scenario-stated segment, placed in `entries` ((unload record number, segment, data)) after record
    `after`. It is the record `like` (default `after`) with the `fields` stated, each written as its PICTURE says
    (a digit field wants a number, a text field text). Refused by name when the place or a field is not there, or
    when its sequence key would not stay unique and ascending among the neighbours of its own type."""
    seg = ins["segment"]
    if seg not in sizes:
        raise Unsupported(f"ims_seed: segment {seg} is not in DBD {db['name']}")
    at = next((i for i, e in enumerate(entries) if e[0] == ins["after"]), None)
    if at is None:
        raise Unsupported(f"ims_seed: no unload record {ins['after']} to insert after (a skipped record has none)")
    src = next((e for e in entries if e[0] == ins.get("like", ins["after"])), None)
    if src is None or src[1] != seg:
        raise Unsupported(f"ims_seed: the record to copy ({ins.get('like', ins['after'])}) is not a {seg} segment")
    layout = {f["name"]: f for f in (_layout(case, corpus, seg) or [])}
    data = bytearray(src[2])
    for fname, value in ins.get("fields", {}).items():
        f = layout.get(fname)
        if f is None:
            raise Unsupported(f"ims_seed: segment {seg} has no field {fname} in its copybook")
        data[f["offset"] : f["offset"] + f["bytes"]] = equivalence_inputs.encode_field(
            value, f["pic"], f["usage"], f["bytes"], common.sign_page(enc), enc)  # fmt: skip
    key = next((f for f in next(s for s in db["segments"] if s["name"] == seg)["fields"] if f["seq"]), None)
    if key is not None:

        def k(b: bytes) -> bytes:
            return b[key["start"] - 1 : key["start"] - 1 + key["bytes"]]

        before = entries[at][2] if entries[at][1] == seg else None
        after = entries[at + 1][2] if at + 1 < len(entries) and entries[at + 1][1] == seg else None
        if (before is not None and k(bytes(data)) <= k(before)) or (after is not None and k(bytes(data)) >= k(after)):
            raise Unsupported(f"ims_seed: the {seg} sequence key {key['name']} would not stay unique and ascending "
                              f"after record {ins['after']}")  # fmt: skip
    entries.insert(at + 1, (-1 - len(entries), seg, bytes(data)))


def _count_start(ins: dict[str, Any]) -> int:
    """The number `count_up` starts at, the `times` statement checked."""
    times, start = ins.get("times", 1), ins.get("fields", {}).get(ins.get("count_up"))
    if not isinstance(times, int) or times < 1 or not isinstance(start, int):
        raise Unsupported("ims_seed: `times` wants a positive number and `count_up` a field stated as a number")
    return start


def _write_run(
    out: IO[bytes],
    entries: list[tuple[int, str, bytes]],
    ins: dict[str, Any],
    case: dict[str, Any],
    corpus: Path,
    db: dict[str, Any],
    sizes: dict[str, int],
    enc: str,
) -> None:
    """#11193: a `times` + `count_up` run after the last record, written after `entries` without being held: the bytes
    `_copies` would give. The first copy goes through `_insert`; only the counted field changes after it."""
    start = _count_start(ins)
    _insert(entries, {**ins, "like": ins.get("like", ins["after"])}, case, corpus, db, sizes, enc)
    seg, first = entries[-1][1], entries[-1][2]
    head = seg.ljust(8).encode("ascii")
    out.write(b"".join(n.ljust(8).encode("ascii") + d for _, n, d in entries))
    f = next((f for f in _layout(case, corpus, seg) or [] if f["name"] == ins["count_up"]))
    key = next((k for k in next(s for s in db["segments"] if s["name"] == seg)["fields"] if k["seq"]), None)
    lo, hi = (key["start"] - 1, key["start"] - 1 + key["bytes"]) if key else (0, 0)
    data, at, sign = bytearray(first), slice(f["offset"], f["offset"] + f["bytes"]), common.sign_page(enc)
    prev = first[lo:hi]
    for value in range(start + 1, start + ins["times"]):
        data[at] = equivalence_inputs.encode_field(value, f["pic"], f["usage"], f["bytes"], sign, enc)
        if key:
            now = bytes(data[lo:hi])
            if now <= prev:
                raise Unsupported(f"ims_seed: the {seg} sequence key {key['name']} would not stay unique and ascending "
                                  f"at {ins['count_up']} {value}")  # fmt: skip
            prev = now
        out.write(head)
        out.write(data)


def _copies(entries: list[tuple[int, str, bytes]], ins: dict[str, Any]) -> Any:
    """#11193: one stated insert, or `"times": N, "count_up": F`: N of them in a row, field F one higher in each
    (N segments of one type without stating each). Read one at a time: a copy follows the one inserted before it."""
    times, field = ins.get("times", 1), ins.get("count_up")
    if times == 1 and field is None:
        yield ins
        return
    start = _count_start(ins)
    one = {**ins, "like": ins.get("like", ins["after"])}
    for i in range(times):
        yield {**one, "fields": {**ins["fields"], field: start + i}}
        one["after"] = -1 - (len(entries) - 1)


def check_seed_names(scenario: dict[str, Any] | None, dbds: dict[str, dict[str, Any]]) -> None:
    """#6967: an `ims_seed` naming a DBD the case does not have would be ignored: refused by name instead."""
    for name in (scenario or {}).get("ims_seed") or {}:
        if name not in dbds:
            raise Unsupported(f"ims_seed: DBD {name} is not in the case (it has {sorted(dbds)})")


def seed(case: dict[str, Any], corpus: Path, name: str, db: dict[str, Any],
         scenario: dict[str, Any] | None = None) -> bytes:  # fmt: skip
    """`write_seed`, held in memory."""
    out = io.BytesIO()
    write_seed(out, case, corpus, name, db, scenario)
    return out.getvalue()


def write_seed(out: IO[bytes], case: dict[str, Any], corpus: Path, name: str, db: dict[str, Any],
               scenario: dict[str, Any] | None = None) -> None:  # fmt: skip
    """One database's seed, in the format both sides read (8-byte segment name, then its data). #6072: a scenario's
    `"ims_seed": {"<DBD>": {"insert": [{"after": N, "segment": S, "like": M, "fields": {...}}]}}` adds segments to an
    unload seed (N, M: unload record numbers, as `skip` counts them), for the task of that scenario only."""
    spec = case["ims"].get("seed", {}).get(name)
    over = ((scenario or {}).get("ims_seed") or {}).get(name)
    if not spec:
        if over:
            raise Unsupported(f"ims_seed: DBD {name} has no seed to add to")
        return
    enc = common.data_encoding(case)
    sizes = {s["name"]: s["bytes"] for s in db["segments"]}
    if "left" in spec:  # a job case's earlier step left it (equivalence_job_ims.py): already in this format
        if over:
            raise Unsupported(f"ims_seed: DBD {name} was left by an earlier step: nothing is inserted into it")
        left = Path(spec["left"]).read_bytes()
        try:
            whole = sum(8 + sizes[seg] for seg, _ in split(left, sizes)) == len(left)
        except ValueError as e:
            raise Unsupported(f"DBD {name}: what the earlier step left is not its segments ({e})") from e
        if not whole:
            raise Unsupported(f"DBD {name}: what the earlier step left ends inside a segment")
        out.write(left)
        return
    if "unload" in spec:
        layouts: dict[str, list[dict[str, Any]]] = {}
        skip = set(spec.get("skip", []))  # record numbers left out (a root whose packed key is blank: GU would refuse)
        entries: list[tuple[int, str, bytes]] = []
        for n, (seg, data) in enumerate(unload(corpus / spec["unload"])):
            if n in skip:
                continue
            if seg not in sizes:
                raise Unsupported(f"{spec['unload']}: segment {seg} is not in DBD {name}")
            if seg not in layouts:
                lay = _layout(case, corpus, seg)
                if lay is None:
                    raise Unsupported(f"segment {seg}: no copybook to lay its EBCDIC bytes out by (ims.segments)")
                layouts[seg] = lay
            entries.append((n, seg, from_ebcdic(data[: sizes[seg]].ljust(sizes[seg], b"\x40"), layouts[seg], enc)))
        inserts = (over or {}).get("insert", [])
        for i, stated in enumerate(inserts):
            # #11193: the last statement, a counted run after the last record: nothing can name its records, so they
            # are written as they are made
            if (i == len(inserts) - 1 and stated.get("times", 1) != 1 and "count_up" in stated
                    and entries and stated["after"] == entries[-1][0]):  # fmt: skip
                _write_run(out, entries, stated, case, corpus, {**db, "name": name}, sizes, enc)
                return
            for ins in _copies(entries, stated):
                _insert(entries, ins, case, corpus, {**db, "name": name}, sizes, enc)
        for _, seg, data in entries:
            out.write(seg.ljust(8).encode("ascii") + data)
        return
    if over:
        raise Unsupported(f"ims_seed: DBD {name}'s seed is stated segments, not an unload: nothing to insert into")
    for s in spec["segments"]:
        size = sizes[s["segment"]]
        data = bytes.fromhex(s["hex"]) if "hex" in s else common.text_bytes(s["text"], size, enc)
        if len(data) != size:
            raise Unsupported(f"seed segment {s['segment']}: {len(data)} bytes, BYTES={size}")
        out.write(s["segment"].ljust(8).encode("ascii") + data)


def config(dbds: dict[str, dict[str, Any]], pcbs: list[dict[str, Any]]) -> tuple[str, str]:
    """dbd.cfg and psb.cfg (tests/equivalence/ims/ggdli.c, DetDli.load)."""
    lines = []
    for name, db in dbds.items():
        if db.get("gsam"):  # no hierarchy: only its PCB's GSAM line names it
            continue
        lines.append(f"DBD {name}")
        for s in db["segments"]:
            lines.append(f"SEGM {name} {s['name']} {s['parent']} {s['bytes']}")
        for s in db["segments"]:
            for f in s["fields"]:
                lines.append(f"FIELD {name} {s['name']} {f['name']} {f['start']} {f['bytes']} {f['type']} "
                             f"{'S' if f['seq'] else '-'}")  # fmt: skip
    return "\n".join(lines) + "\n", "".join(
        f"TPPCB {p['dest']}\n"
        if p.get("tp")
        else (
            f"GSAM {p['dbd']} {p['procopt']} {p['gsam']}{' LARGE' if p.get('large') else ''}\n"
            if p.get("gsam")
            else f"PCB {p['dbd']} {p['procopt']} {p['keylen']}\n"
        )
        for p in pcbs
    )


def tm_in_cfg(messages: list[dict[str, Any]]) -> str:
    """Format IMS TM input messages (and optional conversational SPA) as tm.in for DetDli / ggdli.c (register I7, I8)."""
    out = []
    for m in messages:
        lterm = m.get("lterm") or "-"
        mod = m.get("mod") or "-"
        segs = [s.hex().upper() if isinstance(s, (bytes, bytearray)) else str(s).upper() for s in m.get("segments", [])]
        if "spa" in m:
            spa = m["spa"]
            spa_hex = spa.hex().upper() if isinstance(spa, (bytes, bytearray)) else str(spa).upper()
            tail = (" " + " ".join(segs)) if segs else ""
            out.append(f"SPA {lterm} {mod} {spa_hex}{tail}")
        else:
            out.append(f"MSG {lterm} {mod} {' '.join(segs)}")
    return ("\n".join(out) + "\n") if out else ""


def entry_using(source: str) -> list[str] | None:
    """The PCBs the program names at ENTRY 'DLITCBL' (IMS enters a COBOL DL/I program there), else None."""
    code = "\n".join(line[6:72] for line in source.splitlines() if len(line) > 6 and line[6] not in "*/")
    m = re.search(r"\bENTRY\s+['\"]DLITCBL['\"]\s*(?:USING\s+(.*?))?\.", code, re.I | re.S)
    if not m:
        return None
    words = [w.upper() for w in (m.group(1) or "").split()]
    return [w for w in words if w not in ("BY", "REFERENCE")]


def _code(source: str) -> str:
    return "\n".join(line[6:72] for line in source.splitlines() if len(line) > 6 and line[6] not in "*/")


def bmp_using(source: str) -> list[str] | None:
    """#5857 (register I5): the items of a BMP's PROCEDURE DIVISION USING (the I/O PCB first, then the DB PCBs) -- a
    program that issues EXEC DLI or CALL 'CBLTDLI' and has no ENTRY 'DLITCBL', or (#5233, PAUDBLOD) whose ENTRY lists
    exactly the header's USING minus the leading I/O PCB (IMS enters a BMP at the header) -- else None."""
    code = _code(source)
    if not re.search(r"\bEXEC\s+DLI\b|\bCALL\s+['\"]CBLTDLI['\"]", code, re.I):
        return None
    m = re.search(r"\bPROCEDURE\s+DIVISION\s+USING\s+(.*?)\.", code, re.I | re.S)
    if not m:
        return None
    head = [w for w in (x.upper() for x in m.group(1).split()) if w not in ("BY", "REFERENCE")]
    entry = entry_using(source)
    if entry is not None and not (entry and len(head) == len(entry) + 1 and head[1:] == entry):
        return None
    return head


def stage(case: dict[str, Any], corpus: Path, source: str, dest: Path,
          scenario: dict[str, Any] | None = None) -> list[dict[str, Any]]:  # fmt: skip
    """Write dbd.cfg, psb.cfg and the seeds into `dest` (both sides read them); the PSB's DB PCBs. #6967: a batch
    run (a fault entry) may state its own `ims_seed`, as a CICS scenario does."""
    bmp = bmp_using(source)
    dbds, pcbs = definitions(case, corpus, bmp is not None)
    check_seed_names(scenario, dbds)
    using = entry_using(source) if bmp is None else bmp[1:]
    if using is None or (bmp is not None and len(bmp) < 2):
        raise Unsupported(f"{case['program']}: no ENTRY 'DLITCBL' and not a BMP entered USING its I/O PCB and DB "
                          "PCBs (an MPP or CICS DL/I program is not modelled)")  # fmt: skip
    if len(using) != len(pcbs):
        raise Unsupported(f"{case['program']}: {'PROCEDURE DIVISION USING' if bmp else 'ENTRY DLITCBL'} names "
                          f"{len(using)} DB PCBs, the PSB has {len(pcbs)}")  # fmt: skip
    dest.mkdir(parents=True, exist_ok=True)
    dbd_cfg, psb_cfg = config(dbds, pcbs)
    (dest / "dbd.cfg").write_text(dbd_cfg, encoding="ascii")
    (dest / "psb.cfg").write_text(psb_cfg, encoding="ascii")
    for name, db in dbds.items():
        if db.get("gsam"):  # load mode: nothing to seed
            continue
        with (dest / f"seed.{name}").open("wb") as out:
            write_seed(out, case, corpus, name, db, scenario)
    return pcbs


def cobol_driver(program_entry: str, pcbs: list[dict[str, Any]], io: bool = False) -> list[str]:
    """The driver's lines: each PCB an area of its own, bound (GGDLINIT), the program entered at `program_entry`
    with them, the databases written (GGDLIEND) -- the step's RETURN-CODE kept across that last CALL. `io` (#5857): a
    BMP, its I/O PCB's area first (GGDLIBMP binds the DB PCBs after it)."""
    areas = [f"PCB-{i + 1}" for i in range(len(pcbs))]
    if io:
        areas.insert(0, "PCB-IO")

    def call(name: str) -> list[str]:
        line = f"    CALL '{name}' USING {' '.join(areas)}"
        if len(line) <= 65:  # fixed format (equivalence._cbl): a longer list goes one area a line
            return [line]
        return [f"    CALL '{name}' USING", *[f"        {a}" for a in areas]]

    return [
        "IDENTIFICATION DIVISION.", "PROGRAM-ID. EQDRIVER.", "DATA DIVISION.", "WORKING-STORAGE SECTION.",
        *[f"01  {a} PIC X({AREA}) VALUE LOW-VALUES." for a in areas],
        "01  GG-RC PIC S9(9) COMP-5.",
        "PROCEDURE DIVISION.", *call("GGDLIBMP" if io else "GGDLINIT"), *call(program_entry),
        "    MOVE RETURN-CODE TO GG-RC", "    CALL 'GGDLIEND'", "    MOVE GG-RC TO RETURN-CODE", "    STOP RUN.",
    ]  # fmt: skip


def split(data: bytes, sizes: dict[str, int]) -> list[tuple[str, bytes]]:
    """A database file (seed or output) as [(segment, data)]."""
    return list(_walk(data, sizes))


def _walk(data: bytes, sizes: dict[str, int]) -> Iterator[tuple[str, bytes]]:
    i = 0
    while i + 8 <= len(data):
        name = data[i : i + 8].decode("ascii").rstrip()
        n = sizes.get(name)
        if n is None:
            raise ValueError(f"segment {name!r} at {i}: not in the DBD")
        yield name, data[i + 8 : i + 8 + n]
        i += 8 + n


def diff_db(case: dict[str, Any], corpus: Path, name: str, cobol: bytes, java: bytes) -> dict[str, Any]:
    """One database on both sides: its segments paired in hierarchic sequence, each one's fields (its segment's
    layout, else its bytes) compared."""
    dbds = dbd_definitions(case, corpus)
    if dbds[name].get("gsam"):
        return diff_gsam(case, corpus, name, dbds[name]["gsam"], cobol, java)
    sizes = {s["name"]: s["bytes"] for s in dbds[name]["segments"]}
    # #11193: identical files (no COMP-5 side to reverse) are walked for their framing, never held as two lists
    if cobol == java and "comp5_byte_order" not in common.declared_differences(case):
        records = sum(1 for _ in _walk(cobol, sizes))
        return {"records": records, "equal": records, "filler_differs": 0, "diffs": []}
    diffs: list[dict[str, Any]] = []
    enc = common.data_encoding(case)
    records = 0  # #11193: paired as they are read: a short or differing output of a large database is never two lists
    for k, (a, b) in enumerate(zip_longest(_walk(cobol, sizes), _walk(java, sizes))):
        records = k + 1
        if a is None or b is None or a[0] != b[0]:
            diffs.append({"segment": k + 1, "cobol": a[0] if a else None, "java": b[0] if b else None})
            continue
        layout = _layout(case, corpus, a[0])
        zos5 = _declared_comp5(case, layout)
        if (common.comp5_zos_record(a[1], layout) if zos5 and layout else a[1]) == b[1]:
            continue
        if layout is None:
            diffs.append({"segment": k + 1, "name": a[0], "cobol": a[1].hex(), "java": b[1].hex()})
            continue
        d = common.diff_records(a[1], b[1], len(a[1]), layout, case.get("code_page", "cp037"), enc,
                                oracle_comp5_reversed=zos5)  # fmt: skip
        diffs.append({"segment": k + 1, "name": a[0], "diffs": d["diffs"]})
    return {"records": records, "equal": records - len(diffs), "filler_differs": 0, "diffs": diffs}


def diff_gsam(case: dict[str, Any], corpus: Path, name: str, reclen: int, cobol: bytes, java: bytes) -> dict[str, Any]:
    """#5233: a GSAM database's .out is its fixed-length records, in the order ISRT appended them; paired by position,
    each compared by its copybook's fields when the case names one (`ims.gsam`), else by bytes."""
    if len(cobol) % reclen or len(java) % reclen:
        raise Unsupported(f"GSAM {name}: output is not a whole number of {reclen}-byte records")
    left = [cobol[i : i + reclen] for i in range(0, len(cobol), reclen)]
    right = [java[i : i + reclen] for i in range(0, len(java), reclen)]
    spec = case["ims"].get("gsam", {}).get(name)
    layout = None
    if spec and "copybook" in spec:
        dirs = [common.copy_dir(corpus, d) for d in case.get("copy_dirs", [])]
        layout = common.layout_fields(corpus, spec["copybook"], spec.get("record"), copy_dirs=[*dirs, corpus],
                                      occurrences=True)  # fmt: skip
    diffs: list[dict[str, Any]] = []
    enc = common.data_encoding(case)
    zos5 = _declared_comp5(case, layout)
    for k in range(max(len(left), len(right))):
        a = left[k] if k < len(left) else None
        b = right[k] if k < len(right) else None
        if a is None or b is None:
            diffs.append({"segment": k + 1, "cobol": a.hex() if a else None, "java": b.hex() if b else None})
        elif (common.comp5_zos_record(a, layout) if zos5 and layout else a) != b:
            if layout is None:
                diffs.append({"segment": k + 1, "cobol": a.hex(), "java": b.hex()})
            else:
                d = common.diff_records(a, b, reclen, layout, case.get("code_page", "cp037"), enc,
                                        oracle_comp5_reversed=zos5)  # fmt: skip
                diffs.append({"segment": k + 1, "diffs": d["diffs"]})
    records = max(len(left), len(right))
    return {"records": records, "equal": records - len(diffs), "filler_differs": 0, "diffs": diffs}


def rewrite_bmp(source: str) -> str:
    """#5857 (register I5): a BMP's EXEC DLI -> the CALLs of ggdli.c (GGDLIX as under CICS, GGDLICHKP for CHKP
    ID(area)), IBM's DIB (DIBSTAT only) supplied. Any other form is refused by name, as the det translator does."""
    import equivalence_cics as ec

    from gitgalaxy.tools.cobol_to_java.det import dli
    from gitgalaxy.tools.cobol_to_java.det.gen import Untranslatable

    lines = source.splitlines()
    out: list[str] = []
    problems: list[str] = []
    at = 0
    try:
        blocks = list(ec._exec_blocks(lines))
    except ec.Unsupported as e:
        raise Unsupported(str(e)) from e
    for i, j, prefix, body, suffix in blocks:
        out += lines[at:i]
        at = j + 1
        if prefix.strip():
            out.append(lines[i][:7] + prefix.rstrip())
        text = body[len(ec._DLI_TAG) :].strip() if body.startswith(ec._DLI_TAG) else ""
        try:
            if not text:
                raise Unsupported("EXEC CICS in a batch program")
            if text.split()[0].upper() == "CHKP":
                try:
                    cl = dli._clauses(text.split(None, 1)[1] if len(text.split()) > 1 else "")
                except Untranslatable as e:
                    raise Unsupported(str(e)) from None
                ident = cl[0][1].strip() if len(cl) == 1 and cl[0][0] == "ID" else ""
                if not re.fullmatch(r"[A-Za-z0-9-]*[A-Za-z][A-Za-z0-9-]*", ident):
                    raise Unsupported("EXEC DLI CHKP: only ID(data name) is modelled (register I5)")
                stmts = ["CALL 'GGDLICHKP' USING BY REFERENCE DIBSTAT",
                         f"    BY REFERENCE {ident}",
                         f"    BY VALUE LENGTH OF {ident}"]  # fmt: skip
            else:
                try:
                    stmts = ec.translate_dli(text)
                except ec.Unsupported as e:
                    raise Unsupported(str(e)) from None
        except Unsupported as e:
            problems.append(f"line {i + 1}: {e}")
            stmts = []
        for s in stmts:
            if len(ec._AREA_B) + len(s) > 72:
                raise Unsupported(f"line {i + 1}: generated statement too long: {s}")
            out.append(ec._AREA_B + s)
        if suffix.strip():
            out.append(ec._AREA_B + suffix.strip())
    out += lines[at:]
    if problems:
        raise Unsupported("; ".join(problems))
    text = "\n".join(out) + "\n"
    text, n = re.subn(r"^(.{6} +WORKING-STORAGE\s+SECTION\.[^\n]*\n)", lambda m: m.group(1) + ec._DIB, text,
                      count=1, flags=re.M | re.I)  # fmt: skip
    if n != 1:
        raise Unsupported("no WORKING-STORAGE SECTION to hold the DIB")
    return text
