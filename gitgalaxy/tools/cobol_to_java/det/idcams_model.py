"""An IDCAMS step as a model, for a job case (#8880, part of #8878 / #4890): the commands a step's SYSIN holds, run
against a catalog of VSAM clusters and the step's sequential datasets, ending in the step's condition code.
GnuCOBOL has no IDCAMS, so this is the oracle's own model; `det/idcams.py` stays the one-REPRO copy the batch forge
lowers onto COBOL, and this module is what a job case compares a step's datasets and condition code against.

    run(sysin, catalog, dds) -> Result        (a command or operand the model does not cover raises Refused, by name)

The model (IBM z/OS DFSMS Access Method Services Commands, SC23-6846-60: "REPRO", "DELETE", "DEFINE CLUSTER", "SET",
"IF-THEN-ELSE command sequence", "Condition codes", "Modal commands", "Continuing commands and comments"):

* Condition codes. Each command ends with a code (0 ok, 8 a problem the command could not finish, 12 a serious
  error); LASTCC is the code of the last command run, MAXCC the highest so far, and the step ends with MAXCC as its
  return code. `SET MAXCC = n` replaces MAXCC (the idiom after a DELETE that may find nothing). `IF LASTCC|MAXCC op n THEN
  cmd | DO ... END [ELSE cmd | DO ... END]` (op = EQ NE GT GE LT LE or = ^= > >= < <=) runs the branch the code selects;
  testing changes no code. A failing command does not stop the commands after it (the DELETE-then-DEFINE idiom).
* DELETE entryname [CLUSTER | ALTERNATEINDEX (absent entry only)] [PURGE | NOPURGE] [ERASE | NOERASE]: removes the cluster and its records (code 0); an
  entry not in the catalog is code 8 (entry not found). The model has no retention period, so PURGE / NOPURGE change
  nothing, and ERASE overwrites data nothing can read afterwards.
* ALTER name NEWNAME(new) renames a cluster; LISTCAT ENTRIES(name) and PRINT INDATASET(name) test only that the entry
  is cataloged (no listing is written). Their not-found condition codes are ASSUMED (register X94, `Result.assumed`).
* DEFINE CLUSTER (NAME(n) RECORDSIZE(avg max) [KEYS(length offset)] [INDEXED | NONINDEXED | NUMBERED] ...): INDEXED
  (the default) is a KSDS, NONINDEXED an ESDS, NUMBERED a fixed-length relative record data set (RRDS; no KEYS, and
  average = maximum), which the log line says (`DEFINE CLUSTER n NUMBERED`). A name already in the catalog is code 12 (duplicate data set name) and the
  catalog is unchanged. Allocation (VOLUMES, CYLINDERS, TRACKS, RECORDS, MEGABYTES, KILOBYTES, SHAREOPTIONS, FREESPACE,
  SPEED, RECOVERY, UNIQUE, SUBALLOCATION) always succeeds and has no effect the model reads. A cluster's LOG(NONE) or
  LOG(UNDO) (its recoverability under RLS / CICS) is likewise read by nothing here; LOG(ALL) is refused.
* DEFINE ALTERNATEINDEX (NAME(n) RELATE(base) KEYS(length offset) [UNIQUEKEY | NONUNIQUEKEY] [UPGRADE] RECORDSIZE(avg
  max) ...), DEFINE PATH (NAME(n) PATHENTRY(aix) [UPDATE | NOUPDATE]) and BLDINDEX INDATASET(base) OUTDATASET(aix)
  ("DEFINE ALTERNATEINDEX", "DEFINE PATH", "BLDINDEX"; SC23-6846-60). An alternate index is related to a cataloged
  KSDS or ESDS, its key inside the base's shortest record; DEFINE of a name already cataloged is code 12. BLDINDEX
  builds it (code 0): reading the base through the path (`path_records`, or REPRO INDATASET(path) as input) gives the
  base's records in alternate-key order, records sharing a key in the order the base holds them, which is how BLDINDEX
  sorts the pointers. DATA(NAME(n)) / INDEX(NAME(n)) components on a DEFINE are names only, and ERASE / NOERASE and
  a comma between operands are accepted. A cluster's KEYS and RECORDSIZE may be stated on its DATA component instead
  (refused when stated on both).
* REPRO INFILE(dd) | INDATASET(cluster)  OUTFILE(dd) | OUTDATASET(cluster): copies every record, fixed length. A KSDS
  is read, and a sequential or ESDS source is loaded into an EMPTY KSDS, in ascending key order (a source out of order
  or holding a duplicate key is refused: IBM reports an error the model does not state). Key order is VSAM's, the
  EBCDIC collating sequence (`key_order`); an ESDS is read in arrival
  order and appended to; a sequential or VSAM source is loaded into an EMPTY RRDS, which holds the records as relative
  records 1..n in input order (ASSUMED, register F6), and an RRDS is read in that order; a sequential output dataset is
  rewritten from its start. An output DD that is DUMMY (or
  DSN=NULLFILE) takes every record with no I/O (JCL Reference, "Parameters on DD DUMMY statements") and the
  command ends with code 0; the source is checked as usual and no record length is compared.

* DEFINE GENERATIONDATAGROUP | GDG (NAME(n) LIMIT(1..255) [SCRATCH | NOSCRATCH] [EMPTY | NOEMPTY]) catalogs a generation
  data group base (`Gdg`; defaults NOSCRATCH, NOEMPTY; SC23-6846-60, "DEFINE GENERATIONDATAGROUP"); a name already
  cataloged is code 12. The base holds no generation here: writing one is the job's step, not IDCAMS's.

Everything else is refused by name (Refused): NOUPGRADE, an alternate index whose RELATE or PATHENTRY is not in the
catalog, a path over anything but an alternate index, BLDINDEX by DD / of an empty base / of a built index / of UNIQUEKEY
over duplicate keys / whose busiest key's record overflows RECORDSIZE, reading a path whose index is not built, REPRO
onto a path or a base cluster that has an alternate index, DELETE of an alternate index, a path or a base that has an
index; every other command (VERIFY, EXPORT, ...), ALTER other than NEWNAME of a cluster, LISTCAT other than
ENTRIES(name), PRINT other than INDATASET of a cluster that holds records, DEFINE of anything but
a CLUSTER, ALTERNATEINDEX, PATH or generation data group, every other generation data group operand (EXTENDED, FIFO,
LIFO, PURGE, FOR / TO, OWNER, a component, allocation), DELETE or REPRO of a generation data group base, a component other than DATA / INDEX with NAME(...) (and CISZ), a LINEAR /
SPANNED cluster, NUMBERED with KEYS or with average != maximum (a variable-length RRDS), REPRO onto a non-empty RRDS,
an alternate index over an RRDS, an alternate index over a REUSE cluster (REUSE and a cluster-level CISZ are otherwise
accepted and change nothing here), INDEXED without KEYS, no
RECORDSIZE, a key outside the shortest record, DELETE of an entry list, a password or quoted string, `SET LASTCC`, a
value over 16, REPRO FROMKEY / TOKEY / SKIP / COUNT / REPLACE / REUSE and the other parameters, REPRO of variable-length
records, of zero records (a DUMMY input is one), onto a non-empty KSDS, or between two datasets of different record length, a SYSOUT DD as input (and as output unless `SYSOUT-REPRO` is assumed; its record format and length are JES's, not modelled),
a DD that is not a dataset of the step or whose cluster was deleted in the step, and DISP=MOD on an output.

One refusal can be lifted by a caller that states it (`run(..., assume={"IDC1646I"})`, #10496, owner 2026-12-08), and
what it then does is ASSUMED, never IBM's statement (register F4): a key whose record overflows RECORDSIZE keeps the
first pointers that fit, in the order the base holds the records, and BLDINDEX ends with code 4. `Result.assumed` names
each such outcome; a caller must not count it as proven. By default the step is refused.

The second is REPRO to a SYSOUT DD (`assume={"SYSOUT-REPRO"}`, #10086): the spool then holds the input's records
unchanged at the input's record length (`Result.datasets[dd]`) and the step ends code 0; a later REPRO to the same DD
continues it. JES's record format and length for the spool are not modelled, so this is ASSUMED, never IBM's statement.
Reading a SYSOUT DD stays refused.

The oracle is this model, not z/OS: the register entry (docs/language_status/register/) lists what it assumes.
"""

from __future__ import annotations

import copy
import itertools
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import cast

from .dfsort import Refused
from .idcams import _REFUSED, _commands

# A comma separates operands like a blank (`RECORDSIZE(350,350)`, IBM "Continuing commands and comments" / the
# delimiter rules): it is never part of a token.
_TOKEN = re.compile(r"(>=|<=|\^=|" + chr(0xAC) + r"=|=|>|<|\(|\)|[^\s()=<>^," + chr(0xAC) + r"]+)")
_NAME = re.compile(r"\A[A-Z#@$][A-Z0-9#@$-]{0,7}(?:\.[A-Z#@$][A-Z0-9#@$-]{0,7})*$")
_COMPARE = {"=": "=", "EQ": "=", "^=": "!", "NE": "!", ">": ">", "GT": ">", ">=": "G", "GE": "G", "<": "<", "LT": "<",
            "<=": "L", "LE": "L"}  # fmt: skip
_COMPARE[chr(0xAC) + "="] = "!"
_MAX_SET = 16
_HANDLED = ("REPRO", "DELETE", "DEFINE", "SET", "IF", "BLDINDEX", "ALTER", "LISTCAT", "PRINT")
# LISTCAT and PRINT write only SYSPRINT, whose text is not modelled; these words choose what it shows
_LIST_WORDS = ("ALL", "NAME", "HISTORY", "VOLUME", "ALLOCATION")
_PRINT_FORMS = ("CHARACTER", "CHAR", "HEX", "DUMP")
_KIND = {"AIX": "ALTERNATEINDEX", "GDG": "GENERATIONDATAGROUP"}
# DEFINE operands by entry kind: the ones that carry a value, and the flag groups (flag -> (group, canonical flag))
_VALUED = {"CLUSTER": ("NAME", "KEYS", "RECORDSIZE", "LOG"), "ALTERNATEINDEX": ("NAME", "RELATE", "KEYS", "RECORDSIZE"),
           "PATH": ("NAME", "PATHENTRY"), "GENERATIONDATAGROUP": ("NAME", "LIMIT")}  # fmt: skip
_ORG = "organisation"
_UNIQ = "key uniqueness"
_REUSE = "reuse"
_FLAGS = {
    "CLUSTER": {"INDEXED": (_ORG, "INDEXED"), "IXD": (_ORG, "INDEXED"),
                "NONINDEXED": (_ORG, "NONINDEXED"), "NIXD": (_ORG, "NONINDEXED"),
                "NUMBERED": (_ORG, "NUMBERED"), "NUMD": (_ORG, "NUMBERED"),
                "REUSE": (_REUSE, "REUSE"), "RUS": (_REUSE, "REUSE"),
                "NOREUSE": (_REUSE, "NOREUSE"), "NRUS": (_REUSE, "NOREUSE")},
    "ALTERNATEINDEX": {"UNIQUEKEY": (_UNIQ, "UNIQUEKEY"), "UNQK": (_UNIQ, "UNIQUEKEY"),
                       "NONUNIQUEKEY": (_UNIQ, "NONUNIQUEKEY"), "NUNQK": (_UNIQ, "NONUNIQUEKEY"),
                       "UPGRADE": ("upgrade", "UPGRADE"), "UPG": ("upgrade", "UPGRADE"),
                       "NOUPGRADE": ("upgrade", "NOUPGRADE"), "NUPG": ("upgrade", "NOUPGRADE")},
    "PATH": {"UPDATE": ("update", "UPDATE"), "UPD": ("update", "UPDATE"), "NOUPDATE": ("update", "NOUPDATE"),
             "NUPD": ("update", "NOUPDATE")},
    "GENERATIONDATAGROUP": {"SCRATCH": ("scratch", "SCRATCH"), "SCR": ("scratch", "SCRATCH"),
                            "NOSCRATCH": ("scratch", "NOSCRATCH"), "NSCR": ("scratch", "NOSCRATCH"),
                            "EMPTY": ("empty", "EMPTY"), "EMP": ("empty", "EMPTY"),
                            "NOEMPTY": ("empty", "NOEMPTY"), "NEMP": ("empty", "NOEMPTY")},
}  # fmt: skip
_BASE_PTR = 4  # an ESDS base is pointed at by its 4-byte RBA (a KSDS base by its primary key)
_MAX_LIMIT = 255  # LIMIT without EXTENDED
_LIMIT = "LIMIT"
_AIX_HEADER = 5  # bytes ahead of the alternate key in an alternate index record (ASSUMED, register F6)
ASSUMABLE = frozenset({"IDC1646I", "SYSOUT-REPRO"})  # refusals `run(assume=...)` may replace with an ASSUMED outcome
# DEFINE CLUSTER / ALTERNATEINDEX allocation: accepted, no effect the model reads (abbreviation -> keyword; IBM's
# "Positional and keyword parameters" page writes VOLUME as the keyword)
_ALLOC = {"VOLUMES": "VOLUMES", "VOL": "VOLUMES", "VOLUME": "VOLUMES", "CYLINDERS": "CYLINDERS", "CYL": "CYLINDERS", "TRACKS": "TRACKS",
          "TRK": "TRACKS", "RECORDS": "RECORDS", "REC": "RECORDS", "MEGABYTES": "MEGABYTES", "MB": "MEGABYTES",
          "KILOBYTES": "KILOBYTES", "KB": "KILOBYTES", "SHAREOPTIONS": "SHAREOPTIONS", "SHR": "SHAREOPTIONS",
          "FREESPACE": "FREESPACE", "FSPC": "FREESPACE", "SPEED": "SPEED", "RECOVERY": "RECOVERY", "UNIQUE": "UNIQUE",
          "UNQ": "UNIQUE", "SUBALLOCATION": "SUBALLOCATION", "SUB": "SUBALLOCATION", "ERASE": "ERASE",
          "NOERASE": "NOERASE"}  # fmt: skip
_REPRO = {"INFILE": "INFILE", "IFILE": "INFILE", "OUTFILE": "OUTFILE", "OFILE": "OUTFILE", "INDATASET": "INDATASET",
          "IDS": "INDATASET", "OUTDATASET": "OUTDATASET", "ODS": "OUTDATASET"}  # fmt: skip


@dataclass
class Cluster:
    """A VSAM cluster in the catalog. A KSDS holds its records in key order, an ESDS in arrival order, an RRDS
    (`numbered`) in relative record number order from 1 with no empty slot (the model only loads an empty one)."""

    name: str
    indexed: bool
    key_len: int
    key_off: int
    avg: int
    max: int
    records: list[bytes] = field(default_factory=list)
    reusable: bool = False  # DEFINE CLUSTER REUSE: bars an alternate index; no step here opens it with reset
    numbered: bool = False  # DEFINE CLUSTER NUMBERED: an RRDS (never with `indexed`)

    def key(self, rec: bytes) -> bytes:
        return rec[self.key_off : self.key_off + self.key_len]


@dataclass
class Aix:
    """An alternate index (DEFINE ALTERNATEINDEX) over the cluster `relate`. Its entries are derived from the base's
    records when it is read through a path, so the state is whether BLDINDEX has built it (and `keep`)."""

    name: str
    relate: str
    key_len: int
    key_off: int
    avg: int
    max: int
    unique: bool
    upgrade: bool = True
    built: bool = False
    keep: int = 0  # pointers kept per alternate key under the ASSUMED IDC1646I outcome (#10496); 0 = all


@dataclass(frozen=True)
class Path:
    """A path (DEFINE PATH): reading it reads the base cluster's records in the alternate index's key order."""

    name: str
    aix: str
    update: bool = True


@dataclass(frozen=True)
class Gdg:
    """A generation data group base (DEFINE GENERATIONDATAGROUP): its roll-off limit and options."""

    name: str
    limit: int
    scratch: bool = False
    empty: bool = False


Entry = Cluster | Aix | Path | Gdg  # what the catalog holds


@dataclass
class Sequential:
    """A sequential dataset of fixed-length records (a DD of the step). `disp` is the DD's DISP status."""

    lrecl: int
    records: list[bytes] = field(default_factory=list)
    disp: str = "OLD"


@dataclass(frozen=True)
class Vsam:
    """A DD of the step that names a cluster already in the catalog when the step starts."""

    name: str


@dataclass(frozen=True)
class Dummy:
    """A DD of the step coded DUMMY or DSN=NULLFILE: no dataset, no I/O."""


@dataclass(frozen=True)
class Sysout:
    """A DD of the step coded SYSOUT=: no dataset (a spool file's record format and length come from JES, which is not modelled)."""


@dataclass
class Result:
    rc: int  # the step's return code: MAXCC at its end
    lastcc: int
    maxcc: int
    catalog: dict[str, Entry]
    datasets: dict[str, Sequential]  # the step's sequential DDs after the step
    log: list[str] = field(default_factory=list)
    assumed: list[str] = field(default_factory=list)  # outcomes that are ASSUMED, not IBM's: never proven (#10496)


@dataclass
class _Op:
    name: str
    args: list[_Op] | None = None


@dataclass
class _Cmd:
    verb: str
    ops: list[_Op]


@dataclass
class _Set:
    value: int


@dataclass
class _If:
    var: str
    cmp: str
    num: int
    then: list[object]
    els: list[object]


def _toks(line: str) -> list[str]:
    if "'" in line or '"' in line:
        raise Refused("an IDCAMS quoted string")
    return _TOKEN.findall(line)


def _ops(toks: list[str], pos: int, nested: bool) -> tuple[list[_Op], int]:
    out: list[_Op] = []
    while pos < len(toks):
        t = toks[pos]
        if t == ")":
            if not nested:
                raise Refused("an unbalanced ) in an IDCAMS command")
            return out, pos + 1
        if t == "(":
            if not out or out[-1].args is not None:
                raise Refused("an IDCAMS ( with no keyword before it")
            out[-1].args, pos = _ops(toks, pos + 1, True)
            continue
        out.append(_Op(t.upper()))
        pos += 1
    if nested:
        raise Refused("an unbalanced ( in an IDCAMS command")
    return out, pos


def _num(text: str, what: str) -> int:
    if not text.isdigit():
        raise Refused(f"{what} value ({text[:20]}) is not a number")
    return int(text)


def _parse_one(lines: list[str], i: int) -> tuple[object, int]:
    toks = _toks(lines[i])
    verb = toks[0].upper()
    if verb == "IF":
        return _parse_if(lines, i, toks)
    if verb in ("END", "ELSE", "THEN", "DO"):
        raise Refused(f"the IDCAMS {verb} with no IF-THEN before it")
    if verb == "SET":
        if len(toks) != 4 or toks[2] != "=":
            raise Refused("an IDCAMS SET that is not 'SET MAXCC = n'")
        if toks[1].upper() != "MAXCC":
            raise Refused(f"the IDCAMS SET {toks[1].upper()} (only SET MAXCC is modelled)")
        value = _num(toks[3], "the IDCAMS SET")
        if value > _MAX_SET:
            raise Refused(f"the IDCAMS SET value {value} (the model covers 0 to {_MAX_SET})")
        return _Set(value), i + 1
    if verb not in _HANDLED:
        raise Refused(f"the IDCAMS {verb} command ({_REFUSED.get(verb, 'a command the oracle has no model of')})")
    ops, _ = _ops(toks, 1, False)
    return _Cmd(verb, ops), i + 1


def _parse_body(lines: list[str], i: int) -> tuple[list[object], int]:
    if i >= len(lines):
        raise Refused("an IDCAMS THEN / ELSE with no command after it")
    if [t.upper() for t in _toks(lines[i])] == ["DO"]:
        body: list[object] = []
        i += 1
        while True:
            if i >= len(lines):
                raise Refused("an IDCAMS DO with no END")
            if [t.upper() for t in _toks(lines[i])] == ["END"]:
                return body, i + 1
            stmt, i = _parse_one(lines, i)
            body.append(stmt)
    stmt, i = _parse_one(lines, i)
    return [stmt], i


def _parse_if(lines: list[str], i: int, toks: list[str]) -> tuple[object, int]:
    up = [t.upper() for t in toks]
    if "THEN" not in up:
        raise Refused("an IDCAMS IF with no THEN")
    t = up.index("THEN")
    cond = up[1:t]
    if len(cond) != 3 or cond[0] not in ("LASTCC", "MAXCC") or cond[1] not in _COMPARE:
        raise Refused("an IDCAMS IF condition that is not 'LASTCC|MAXCC op number'")
    num = _num(cond[2], "the IDCAMS IF")
    lines = lines[:]
    rest = " ".join(toks[t + 1 :])
    if rest:
        lines[i] = rest
        j = i
    else:
        j = i + 1
    then, j = _parse_body(lines, j)
    els: list[object] = []
    if j < len(lines):
        nxt = _toks(lines[j])
        if nxt and nxt[0].upper() == "ELSE":
            tail = " ".join(nxt[1:])
            if tail:
                lines[j] = tail
            els, j = _parse_body(lines, j if tail else j + 1)
    return _If(cond[0], _COMPARE[cond[1]], num, then, els), j


def _parse(sysin: str) -> list[object]:
    lines = _commands(sysin)
    if not lines:
        raise Refused("no IDCAMS command")
    out: list[object] = []
    i = 0
    while i < len(lines):
        stmt, i = _parse_one(lines, i)
        out.append(stmt)
    return out


class _Step:
    def __init__(self, catalog: dict[str, Entry], dds: dict[str, Sequential | Vsam | Dummy | Sysout]):
        self.catalog = copy.deepcopy(catalog)
        self.seqs: dict[str, Sequential] = {}
        self.vsam: dict[str, Entry] = {}
        self.no_dataset: dict[str, Dummy | Sysout] = {}
        for dd, d in dds.items():
            if isinstance(d, Vsam):
                if d.name not in self.catalog:
                    raise Refused(
                        f"DD {dd} names cluster {d.name}, which is not in the catalog (a JCL allocation error)"
                    )
                self.vsam[dd] = self.catalog[d.name]
            elif isinstance(d, (Dummy, Sysout)):
                self.no_dataset[dd] = d
            else:
                if any(len(r) != d.lrecl for r in d.records):
                    raise ValueError(f"DD {dd}: a record is not {d.lrecl} bytes")
                self.seqs[dd] = copy.deepcopy(d)
        self.lastcc = 0
        self.maxcc = 0
        self.log: list[str] = []
        self.assume: frozenset[str] = frozenset()  # the refusals the caller replaced with an assumption (`run`)
        self.assumed: list[str] = []

    def end(self, cc: int, note: str) -> None:
        self.lastcc = cc
        self.maxcc = max(self.maxcc, cc)
        self.log.append(f"{note}: condition code {cc}")

    def run(self, stmts: list[object]) -> None:
        for s in stmts:
            if isinstance(s, _Set):
                self.maxcc = s.value
                self.log.append(f"SET MAXCC = {s.value}")
            elif isinstance(s, _If):
                have = self.lastcc if s.var == "LASTCC" else self.maxcc
                hit = {"=": have == s.num, "!": have != s.num, ">": have > s.num, "G": have >= s.num,
                       "<": have < s.num, "L": have <= s.num}[s.cmp]  # fmt: skip
                self.run(s.then if hit else s.els)
            elif isinstance(s, _Cmd):
                {
                    "DELETE": self.delete,
                    "DEFINE": self.define,
                    "REPRO": self.repro,
                    "BLDINDEX": self.bldindex,
                    "ALTER": self.alter,
                    "LISTCAT": self.listcat,
                    "PRINT": self.print_data,
                }[s.verb](s.ops)

    # -- DELETE ------------------------------------------------------------------------------------------------
    def delete(self, ops: list[_Op]) -> None:
        if not ops or ops[0].args is not None or ops[0].name in ("CLUSTER", "PURGE", "NOPURGE", "ERASE", "NOERASE"):
            raise Refused("the IDCAMS DELETE without one entry name (an entry list is not modelled)")
        name = _entry(ops[0].name, "DELETE")
        for op in ops[1:]:
            if (
                op.name not in ("CLUSTER", "PURGE", "NOPURGE", "ERASE", "NOERASE", "ALTERNATEINDEX", "AIX")
                or op.args is not None
            ):
                raise Refused(f"the IDCAMS DELETE {op.name} parameter")
        ent = self.catalog.get(name)
        if ent is None and any(op.name in ("ALTERNATEINDEX", "AIX") for op in ops[1:]):
            self.end(8, f"DELETE {name}: entry not found")  # the type keyword changes nothing for an absent entry
            return
        if any(op.name in ("ALTERNATEINDEX", "AIX") for op in ops[1:]):
            raise Refused(
                f"the IDCAMS DELETE ALTERNATEINDEX of {name}, an entry in the catalog (only an absent one is modelled)"
            )
        if isinstance(ent, Gdg):
            raise Refused(f"the IDCAMS DELETE of {name}, a generation data group base (not modelled)")
        if ent is not None and not isinstance(ent, Cluster):
            raise Refused(f"the IDCAMS DELETE of {name}, an alternate index or path (its dependents are not modelled)")
        if ent is not None and any(isinstance(e, Aix) and e.relate == name for e in self.catalog.values()):
            raise Refused(f"the IDCAMS DELETE of {name}, a cluster with an alternate index related to it")
        if self.catalog.pop(name, None) is None:
            self.end(8, f"DELETE {name}: entry not found")
        else:
            self.end(0, f"DELETE {name}")

    # -- ALTER NEWNAME / LISTCAT / PRINT (#12139) ---------------------------------------------------------------
    def _not_found(self, cc: int, note: str) -> None:
        """A command that does not find its entry: the condition code is ASSUMED (register X94), never proven."""
        self.assumed.append(f"{note}: entry not found, condition code {cc} (ASSUMED)")
        self.end(cc, f"{note}: entry not found")

    def alter(self, ops: list[_Op]) -> None:
        name, new = _alter_names(ops)
        ent = self.catalog.get(name)
        if ent is None:
            self._not_found(8, f"ALTER {name}")
            return
        if not isinstance(ent, Cluster):
            raise Refused(f"the IDCAMS ALTER of {name}, not a cluster")
        if any(isinstance(e, Aix) and e.relate == name for e in self.catalog.values()):
            raise Refused(f"the IDCAMS ALTER of {name}, a cluster with an alternate index related to it")
        if new in self.catalog:
            self.assumed.append(f"ALTER {name}: {new} is already cataloged, condition code 8 (ASSUMED)")
            self.end(8, f"ALTER {name}: {new} already in the catalog")
            return
        del self.catalog[name]
        self.catalog[new] = replace(ent, name=new)
        self.end(0, f"ALTER {name} NEWNAME {new}")

    def listcat(self, ops: list[_Op]) -> None:
        name = _listcat_name(ops)
        if name not in self.catalog:
            self._not_found(4, f"LISTCAT {name}")
        else:
            self.end(0, f"LISTCAT {name} (the listing is not written)")

    def print_data(self, ops: list[_Op]) -> None:
        name = _print_name(ops)
        ent = self.catalog.get(name)
        if ent is None:
            self._not_found(12, f"PRINT {name}")
            return
        if not isinstance(ent, Cluster):
            raise Refused(f"the IDCAMS PRINT of {name}, not a cluster")
        if not ent.records:  # like REPRO of zero records: an OPEN of a never-loaded cluster has its own code
            raise Refused(f"the IDCAMS PRINT of {name}, an empty cluster (its condition code is not modelled)")
        self.end(0, f"PRINT {name} (the listing is not written)")

    # -- DEFINE CLUSTER / ALTERNATEINDEX / PATH ----------------------------------------------------------------
    def _components(self, ops: list[_Op], kind: str) -> tuple[list[str], dict[str, list[_Op]]]:
        """The DATA / INDEX component names after the entry's own parenthesised group, and the KEYS / RECORDSIZE a
        cluster states on its DATA component."""
        attrs: dict[str, list[_Op]] = {}
        names: list[str] = []
        seen: set[str] = set()
        for op in ops:
            if kind in ("PATH", "GENERATIONDATAGROUP") or op.name not in ("DATA", "INDEX"):
                raise Refused(
                    f"the IDCAMS DEFINE {kind} operand {op.name} outside {kind}(...) (only DATA / INDEX with "
                    "NAME(...) is modelled)"
                )
            if op.name in seen:
                raise Refused(f"the IDCAMS DEFINE {kind} {op.name} component stated twice")
            seen.add(op.name)
            # CONTROLINTERVALSIZE(n) / CISZ(n) sizes the component's control interval: an allocation detail with no effect
            # on the records or the catalog (SC23-6846-60, "DEFINE CLUSTER", DATA / INDEX parameters).
            inner = []
            for i in op.args or []:
                key = "RECORDSIZE" if i.name == "RECSZ" else i.name
                # KEYS and RECORDSIZE describe the data component: IBM accepts them there as well as on CLUSTER
                # (SC23-6846-60, "DEFINE CLUSTER", DATA parameters).
                if kind == "CLUSTER" and op.name == "DATA" and key in ("KEYS", "RECORDSIZE") and i.args is not None:
                    if key in attrs:
                        raise Refused(f"the IDCAMS DEFINE CLUSTER DATA {key} parameter twice")
                    attrs[key] = i.args
                elif not _is_cisz(i):
                    inner.append(i)
            if len(inner) != 1 or inner[0].name != "NAME" or inner[0].args is None or len(inner[0].args) != 1:
                raise Refused(f"the IDCAMS DEFINE {kind} {op.name} component operand (only NAME(one name) is modelled)")
            names.append(_entry(inner[0].args[0].name, f"DEFINE {kind} {op.name} NAME"))
        return names, attrs

    def _scan(self, kind: str, args: list[_Op]) -> tuple[dict[str, list[_Op]], dict[str, str]]:
        got: dict[str, list[_Op]] = {}
        flags: dict[str, str] = {}
        for op in args:
            key = _ALLOC.get(op.name, op.name)
            key = {"RECSZ": "RECORDSIZE", "LIM": "LIMIT"}.get(key, key)
            if key in _FLAGS[kind]:
                group, flag = _FLAGS[kind][key]
                if group in flags or op.args is not None:
                    raise Refused(f"the IDCAMS DEFINE {kind} {group} stated twice, or with a value")
                flags[group] = flag
            elif key in _VALUED[kind] and op.args is not None:
                if key in got:
                    raise Refused(f"the IDCAMS DEFINE {kind} {key} parameter twice")
                got[key] = op.args
            elif (kind in ("CLUSTER", "ALTERNATEINDEX") and key in _ALLOC.values()) or (
                kind == "CLUSTER" and _is_cisz(op)
            ):
                continue
            else:
                raise Refused(f"the IDCAMS DEFINE {kind} {op.name} parameter")
        if "NAME" not in got or len(got["NAME"]) != 1:
            raise Refused(f"the IDCAMS DEFINE {kind} without a single NAME")
        return got, flags

    def define(self, ops: list[_Op]) -> None:
        kind = _KIND.get(ops[0].name, ops[0].name) if ops else ""
        if kind not in _VALUED:
            raise Refused(
                f"the IDCAMS DEFINE {ops[0].name if ops else '(nothing)'} (only DEFINE CLUSTER, ALTERNATEINDEX and PATH"
                ", plus GENERATIONDATAGROUP, are modelled)"
            )
        comps, attrs = self._components(ops[1:], kind)
        got, flags = self._scan(kind, ops[0].args or [])
        for key, value in attrs.items():
            if key in got:
                raise Refused(f"the IDCAMS DEFINE CLUSTER {key} on both CLUSTER and DATA (which wins is not modelled)")
            got[key] = value
        name = _entry(got["NAME"][0].name, f"DEFINE {kind} NAME")
        if kind == "PATH":
            self._define_path(name, got, flags)
            return
        if kind == "GENERATIONDATAGROUP":
            self._define_gdg(name, got, flags)
            return
        # LOG(NONE | UNDO) sets whether RLS / CICS may back out changes (SC23-6846-60, "DEFINE CLUSTER", LOG): no
        # effect on the records a batch step reads or writes. LOG(ALL) also needs a LOGSTREAMID, and stays refused.
        if "LOG" in got and [(o.name, o.args) for o in got["LOG"]] not in ([("NONE", None)], [("UNDO", None)]):
            raise Refused(f"the IDCAMS DEFINE {kind} LOG value (only NONE or UNDO is modelled)")
        if "RECORDSIZE" not in got:
            raise Refused(f"the IDCAMS DEFINE {kind} without RECORDSIZE (the default is not modelled)")
        avg, mx = _pair(got["RECORDSIZE"], "RECORDSIZE")
        if not 0 < avg <= mx:
            raise Refused(f"the IDCAMS DEFINE {kind} RECORDSIZE({avg} {mx}): the model needs 0 < average <= maximum")
        if kind == "ALTERNATEINDEX":
            self._define_aix(name, got, flags, avg, mx, comps)
            return
        org = flags.get(_ORG, "INDEXED")
        indexed, numbered = org == "INDEXED", org == "NUMBERED"
        key_len = key_off = 0
        if indexed:
            if "KEYS" not in got:
                raise Refused("the IDCAMS DEFINE CLUSTER INDEXED without KEYS (the default is not modelled)")
            key_len, key_off = _pair(got["KEYS"], "KEYS")
            if key_len < 1 or key_off + key_len > avg:
                raise Refused(
                    f"the IDCAMS DEFINE CLUSTER KEYS({key_len} {key_off}) is not inside the shortest record ({avg})"
                )
        elif "KEYS" in got:
            raise Refused(f"the IDCAMS DEFINE CLUSTER {org} with KEYS")
        if numbered and avg != mx:
            raise Refused(f"the IDCAMS DEFINE CLUSTER NUMBERED RECORDSIZE({avg} {mx}): a variable-length RRDS")
        if name in self.catalog:
            self.end(12, f"DEFINE CLUSTER {name}: duplicate data set name")
            return
        self._components_free(name, comps)
        self.catalog[name] = Cluster(
            name, indexed, key_len, key_off, avg, mx, reusable=flags.get(_REUSE) == "REUSE", numbered=numbered
        )
        self.end(0, f"DEFINE CLUSTER {name}" + (" NUMBERED" if numbered else ""))

    def _define_gdg(self, name: str, got: dict[str, list[_Op]], flags: dict[str, str]) -> None:
        if _LIMIT not in got or len(got[_LIMIT]) != 1 or got[_LIMIT][0].args is not None:
            raise Refused("the IDCAMS DEFINE GENERATIONDATAGROUP without a single LIMIT")
        limit = _num(got[_LIMIT][0].name, _LIMIT)
        if not 1 <= limit <= _MAX_LIMIT:
            raise Refused(f"the IDCAMS DEFINE GENERATIONDATAGROUP LIMIT({limit}) outside 1..{_MAX_LIMIT}")
        if name in self.catalog:
            self.end(12, f"DEFINE GDG {name}: duplicate data set name")
            return
        self.catalog[name] = Gdg(name, limit, flags.get("scratch") == "SCRATCH", flags.get("empty") == "EMPTY")
        self.end(0, f"DEFINE GDG {name}")

    def _components_free(self, name: str, comps: list[str]) -> None:
        if len(set(comps)) != len(comps) or name in comps or any(c in self.catalog for c in comps):
            raise Refused(f"the IDCAMS DEFINE {name} component name is already an entry (its code is not stated)")

    def _define_aix(self, name: str, got: dict[str, list[_Op]], flags: dict[str, str], avg: int, mx: int,
                    comps: list[str]) -> None:  # fmt: skip
        if "RELATE" not in got or len(got["RELATE"]) != 1 or got["RELATE"][0].args is not None:
            raise Refused("the IDCAMS DEFINE ALTERNATEINDEX without a single RELATE")
        relate = _entry(got["RELATE"][0].name, "DEFINE ALTERNATEINDEX RELATE")
        if "KEYS" not in got:
            raise Refused("the IDCAMS DEFINE ALTERNATEINDEX without KEYS (the default is not modelled)")
        key_len, key_off = _pair(got["KEYS"], "KEYS")
        if flags.get("upgrade") == "NOUPGRADE":
            raise Refused("the IDCAMS DEFINE ALTERNATEINDEX NOUPGRADE (an alternate index left stale by the base)")
        if name in self.catalog:
            self.end(12, f"DEFINE ALTERNATEINDEX {name}: duplicate data set name")
            return
        base = self.catalog.get(relate)
        if base is None:
            raise Refused(
                f"the IDCAMS DEFINE ALTERNATEINDEX RELATE({relate}) is not in the catalog (its code is not stated)"
            )
        if not isinstance(base, Cluster):
            raise Refused(f"the IDCAMS DEFINE ALTERNATEINDEX RELATE({relate}) is not a cluster")
        if base.reusable or base.numbered:
            raise Refused(
                f"the IDCAMS DEFINE ALTERNATEINDEX RELATE({relate}) is a REUSE cluster or an RRDS (its code is not stated)"
            )
        if key_len < 1 or key_off + key_len > base.avg:
            raise Refused(
                f"the IDCAMS DEFINE ALTERNATEINDEX KEYS({key_len} {key_off}) is not inside the base's shortest record "
                f"({base.avg})"
            )
        self._components_free(name, comps)
        unique = flags.get(_UNIQ, "NONUNIQUEKEY") == "UNIQUEKEY"
        self.catalog[name] = Aix(name, relate, key_len, key_off, avg, mx, unique)
        self.end(0, f"DEFINE ALTERNATEINDEX {name}")

    def _define_path(self, name: str, got: dict[str, list[_Op]], flags: dict[str, str]) -> None:
        if "PATHENTRY" not in got or len(got["PATHENTRY"]) != 1 or got["PATHENTRY"][0].args is not None:
            raise Refused("the IDCAMS DEFINE PATH without a single PATHENTRY")
        entry = _entry(got["PATHENTRY"][0].name, "DEFINE PATH PATHENTRY")
        if name in self.catalog:
            self.end(12, f"DEFINE PATH {name}: duplicate data set name")
            return
        target = self.catalog.get(entry)
        if target is None:
            raise Refused(f"the IDCAMS DEFINE PATH PATHENTRY({entry}) is not in the catalog (its code is not stated)")
        if not isinstance(target, Aix):
            raise Refused(f"the IDCAMS DEFINE PATH PATHENTRY({entry}) is not an alternate index (a path over a cluster or "
                          "another path is not modelled)")  # fmt: skip
        self.catalog[name] = Path(name, entry, flags.get("update", "UPDATE") == "UPDATE")
        self.end(0, f"DEFINE PATH {name}")

    # -- BLDINDEX ----------------------------------------------------------------------------------------------
    def bldindex(self, ops: list[_Op]) -> None:
        ends: dict[str, str] = {}
        for op in ops:
            key = _REPRO.get(op.name)
            if key is None or op.args is None:
                raise Refused(f"the IDCAMS BLDINDEX {op.name} parameter")
            if not key.endswith("DATASET"):
                raise Refused(f"the IDCAMS BLDINDEX {key} (the DD form is not modelled; name the data sets)")
            if key in ends:
                raise Refused(f"the IDCAMS BLDINDEX names its {key} twice")
            if len(op.args) != 1 or op.args[0].args is not None:
                raise Refused(f"the IDCAMS BLDINDEX {key} value (one name, no password)")
            ends[key] = _entry(op.args[0].name, f"BLDINDEX {key}")
        if len(ends) != 2:
            raise Refused("the IDCAMS BLDINDEX without both INDATASET and OUTDATASET")
        base = self.catalog.get(ends["INDATASET"])
        aix = self.catalog.get(ends["OUTDATASET"])
        if not isinstance(base, Cluster):
            raise Refused(f"the IDCAMS BLDINDEX INDATASET({ends['INDATASET']}) is not a cluster in the catalog")
        if not isinstance(aix, Aix):
            raise Refused(
                f"the IDCAMS BLDINDEX OUTDATASET({ends['OUTDATASET']}) is not an alternate index in the catalog"
            )
        if aix.relate != base.name:
            raise Refused(f"the IDCAMS BLDINDEX of {aix.name} from {base.name}, which it is not related to")
        if aix.built:
            raise Refused(f"the IDCAMS BLDINDEX of {aix.name}, which is already built (its code is not stated)")
        if not base.records:
            raise Refused("the IDCAMS BLDINDEX of an empty base cluster (its condition code is not modelled)")
        pointer = base.key_len if base.indexed else _BASE_PTR
        groups: dict[bytes, int] = {}
        for r in base.records:
            k = r[aix.key_off : aix.key_off + aix.key_len]
            groups[k] = groups.get(k, 0) + 1
        if aix.unique and any(n > 1 for n in groups.values()):
            raise Refused(
                "the IDCAMS BLDINDEX of a UNIQUEKEY alternate index over duplicate keys (IDC1645I: IBM keeps the "
                "first pointer and states no condition code; the outcome is not modelled)"
            )
        need = _AIX_HEADER + aix.key_len + pointer * max(groups.values())
        cc = 0
        if need > aix.max:
            keep = (aix.max - _AIX_HEADER - aix.key_len) // pointer
            if "IDC1646I" not in self.assume or keep < 1:  # no pointer fits: nothing to assume
                raise Refused(
                    f"the IDCAMS BLDINDEX record for the busiest key needs {need} bytes, over RECORDSIZE maximum "
                    f"{aix.max} (IDC1646I: IBM keeps the pointers that fit and states no condition code or which "
                    "pointers; the outcome is not modelled)"
                )
            aix.keep, cc = keep, 4
            over = sum(n > keep for n in groups.values())
            note = (f"ASSUMED IDC1646I {aix.name}: {over} keys over RECORDSIZE maximum {aix.max}, the first {keep} "
                    "pointers of each kept in base order, condition code 4 (not IBM's statement, not proven)")  # fmt: skip
            self.assumed.append(note)
            self.log.append(note)
        aix.built = True
        self.end(cc, f"BLDINDEX {aix.name}: {len(base.records)} records, {len(groups)} keys")

    # -- REPRO -------------------------------------------------------------------------------------------------
    def _endpoint(self, kind: str, name: str, side: str) -> Sequential | Cluster | Dummy | Sysout:
        if kind.endswith("FILE"):
            if name in self.no_dataset:
                dd = self.no_dataset[name]
                if isinstance(dd, Sysout):
                    if side == "OUT" and "SYSOUT-REPRO" in self.assume:
                        return dd  # ASSUMED (#10086): `repro` writes the spool
                    raise Refused(
                        f"REPRO {kind}({name}) is a SYSOUT DD (a spool file's record format and length come from JES, which is not modelled)"
                    )
                if side == "IN":
                    raise Refused(
                        f"REPRO {kind}({name}) is a DUMMY DD: the IDCAMS REPRO of zero records "
                        "(its condition code is not modelled)"
                    )
                return dd
            if name in self.seqs:
                return self.seqs[name]
            if name not in self.vsam:
                raise Refused(f"REPRO {kind}({name}) is not a dataset of the step")
            ent = self.vsam[name]
            if self.catalog.get(ent.name) is not ent:
                raise Refused(f"REPRO {kind}({name}): its cluster was deleted in the step (the allocation is stale)")
        else:
            if name not in self.catalog:
                raise Refused(
                    f"REPRO {kind}({name}) is not a cluster in the catalog (a cataloged sequential is not modelled)"
                )
            ent = self.catalog[name]
        if isinstance(ent, Gdg):
            raise Refused(f"REPRO {kind}({name}) is a generation data group base (not modelled)")
        if isinstance(ent, Aix):
            raise Refused(f"REPRO {kind}({name}) is an alternate index (its records are not modelled)")
        if isinstance(ent, Path):
            if side != "IN":
                raise Refused(f"REPRO {kind}({name}) writes through a path (not modelled)")
            return self._read_path(ent)
        if side == "OUT" and any(isinstance(e, Aix) and e.relate == ent.name for e in self.catalog.values()):
            raise Refused(
                f"REPRO {kind}({name}) onto a base cluster with an alternate index (its upgrade is not modelled)"
            )
        return ent

    def _read_path(self, path: Path) -> Sequential:
        recs = path_records(self.catalog, path.name)  # refuses a path that does not lead to a built index
        aix = self.catalog[path.aix]
        base = self.catalog[aix.relate] if isinstance(aix, Aix) else aix
        return Sequential(_reclen(base) if isinstance(base, Cluster) else 0, recs)

    def repro(self, ops: list[_Op]) -> None:
        ends: dict[str, str] = {}
        for op in ops:
            key = _REPRO.get(op.name)
            if key is None or op.args is None:
                raise Refused(f"the IDCAMS REPRO {op.name} parameter")
            side = "IN" if key.startswith("IN") else "OUT"
            if side in ends:
                raise Refused(f"the IDCAMS REPRO names its {side.lower()}put twice")
            if len(op.args) != 1 or op.args[0].args is not None or "/" in op.args[0].name:
                raise Refused(f"the IDCAMS REPRO {key} value (one name, no password)")
            nm = op.args[0].name
            if not (_NAME.match(nm) if key.endswith("DATASET") else re.match(r"[A-Z#@$][A-Z0-9#@$]{0,7}$", nm)):
                raise Refused(f"the IDCAMS REPRO {key} value ({nm[:20]}) is not a name")
            ends[side] = key + "\0" + nm
        if len(ends) != 2:
            raise Refused("the IDCAMS REPRO without both an input and an output")
        src, dst = (self._endpoint(ends[s].split("\0")[0], ends[s].split("\0")[1], s) for s in sorted(ends))
        spool = ends["OUT"].split("\0")[1]
        if src is dst:
            raise Refused("the IDCAMS REPRO of a dataset onto itself")
        source = cast("Sequential | Cluster", src)  # _endpoint refuses a DUMMY input
        recs = list(source.records)
        n = _reclen(source)
        m = n if isinstance(dst, (Dummy, Sysout)) else _reclen(dst)  # a DUMMY / SYSOUT output has no record length here
        if n != m:
            raise Refused(f"the IDCAMS REPRO between record lengths {n} and {m}")
        if not recs:
            raise Refused("the IDCAMS REPRO of zero records (its condition code is not modelled)")
        if isinstance(dst, Dummy):
            pass  # no I/O is performed: the records go nowhere
        elif isinstance(dst, Sysout):
            held = self.seqs.get(spool)
            if held is not None and held.lrecl != n:
                raise Refused(f"the IDCAMS REPRO onto SYSOUT DD {spool} again with record length {n}, not {held.lrecl}")
            if held is None:
                held = self.seqs[spool] = Sequential(n, [])
            held.records += recs  # a later REPRO to the same DD continues the spool
            note = (f"ASSUMED SYSOUT-REPRO {spool}: {len(recs)} records of {n} bytes, written unchanged as fixed-length "
                    "records of the input's length (JES's real record format and length are not modelled), code 0 "
                    "(not IBM's statement, not proven)")  # fmt: skip
            self.assumed.append(note)
            self.log.append(note)
        elif isinstance(dst, Sequential):
            if dst.disp not in ("OLD", "NEW"):
                raise Refused(f"the IDCAMS REPRO onto a DD with DISP={dst.disp}")
            dst.records = recs
        elif dst.indexed:
            if dst.records:
                raise Refused("the IDCAMS REPRO onto a non-empty KSDS (insert mode and its duplicate-key codes)")
            keys = [dst.key(r) for r in recs]
            order = key_order(keys)
            if any(order(a) >= order(b) for a, b in itertools.pairwise(keys)):
                raise Refused("the IDCAMS REPRO into a KSDS from a source out of key order or with a duplicate key")
            dst.records = recs
        elif dst.numbered:
            if dst.records:
                raise Refused("the IDCAMS REPRO onto a non-empty RRDS (where its records are placed is not modelled)")
            dst.records = recs
        else:
            dst.records = dst.records + recs
        self.end(0, f"REPRO {len(recs)} records")


def _reclen(d: Sequential | Cluster) -> int:
    if isinstance(d, Sequential):
        return d.lrecl
    if d.avg != d.max:
        raise Refused(f"the IDCAMS REPRO of variable-length records (cluster {d.name} RECORDSIZE({d.avg} {d.max}))")
    return d.max


def _is_cisz(op: _Op) -> bool:
    return (
        op.name in ("CONTROLINTERVALSIZE", "CISZ")
        and op.args is not None
        and len(op.args) == 1
        and (op.args[0].args is None and op.args[0].name.isdigit())
    )


def _entry(text: str, what: str) -> str:
    if "/" in text or not _NAME.match(text):
        raise Refused(f"the IDCAMS {what} name ({text[:20]}) is not a plain data set name (no password)")
    return text


def _pair(args: list[_Op], what: str) -> tuple[int, int]:
    if len(args) != 2 or any(a.args is not None for a in args):
        raise Refused(f"the IDCAMS {what} value is not two numbers")
    return _num(args[0].name, what), _num(args[1].name, what)


def _alter_names(ops: list[_Op]) -> tuple[str, str]:
    if len(ops) != 2 or ops[0].args is not None or ops[1].name not in ("NEWNAME", "NEWNM"):
        raise Refused("an IDCAMS ALTER other than 'ALTER name NEWNAME(name)'")
    args = ops[1].args
    if args is None or len(args) != 1 or args[0].args is not None:
        raise Refused("an IDCAMS ALTER NEWNAME without one name")
    return _entry(ops[0].name, "ALTER"), _entry(args[0].name, "ALTER NEWNAME")


def _listcat_name(ops: list[_Op]) -> str:
    names = [op for op in ops if op.name in ("ENTRIES", "ENT")]
    rest = [op for op in ops if op.name not in ("ENTRIES", "ENT")]
    if len(names) != 1 or any(op.name not in _LIST_WORDS or op.args is not None for op in rest):
        raise Refused("an IDCAMS LISTCAT other than 'LISTCAT ENTRIES(name) [ALL]'")
    args = names[0].args
    if args is None or len(args) != 1 or args[0].args is not None:
        raise Refused("an IDCAMS LISTCAT ENTRIES without one name")
    return _entry(args[0].name, "LISTCAT")


def _print_name(ops: list[_Op]) -> str:
    name = None
    for op in ops:
        one = op.args is not None and len(op.args) == 1 and op.args[0].args is None
        if op.name in ("INDATASET", "IDS") and one and name is None:
            name = _entry(cast(list[_Op], op.args)[0].name, "PRINT INDATASET")
        elif op.name in ("COUNT", "SKIP") and one:
            _num(cast(list[_Op], op.args)[0].name, f"the IDCAMS PRINT {op.name}")
        elif op.name not in _PRINT_FORMS or op.args is not None:
            raise Refused(f"the IDCAMS PRINT {op.name} parameter")
    if name is None:
        raise Refused("an IDCAMS PRINT without INDATASET (a PRINT INFILE is not modelled)")
    return name


_FORMS = {"ALTER": _alter_names, "LISTCAT": _listcat_name, "PRINT": _print_name}


def _check_forms(stmts: list[object]) -> None:
    for s in stmts:
        if isinstance(s, _If):
            _check_forms(s.then)
            _check_forms(s.els)
        elif isinstance(s, _Cmd) and s.verb in _FORMS:
            _FORMS[s.verb](s.ops)


def key_order(keys: Iterable[bytes]) -> Callable[[bytes], bytes]:
    """The sort key that puts `keys` in VSAM's order: the collating sequence of their EBCDIC bytes (z/OS DFSMS "Using
    Data Sets", "Key-sequenced data sets"), so lowercase sorts before uppercase and uppercase before digits. When every
    key is printable ASCII, or all LOW-VALUES or HIGH-VALUES, the data is held in an ASCII-family page and each text key
    is translated (cp037). Any other set is compared as held: EBCDIC letters and digits are all above X'7F', so an
    EBCDIC set is already in order, and packed or binary keys have no translation (register F6)."""

    def filler(k: bytes) -> bool:
        return k.count(0) == len(k) or k.count(0xFF) == len(k)

    if all(filler(k) or all(0x20 <= b <= 0x7E for b in k) for k in keys):
        return lambda k: k if filler(k) else k.decode("ascii").encode("cp037")
    return lambda k: k


def path_records(catalog: dict[str, Entry], path_name: str) -> list[bytes]:
    """The records read through a path: the base cluster's records in alternate-key order, records sharing a key in the
    order the base holds them (key order for a KSDS, arrival order for an ESDS), as BLDINDEX orders them. An alternate
    index BLDINDEX has not built is refused (reading it is not modelled). An index built under the ASSUMED IDC1646I
    outcome gives only the first `keep` records of each alternate key."""
    path = catalog.get(path_name)
    if not isinstance(path, Path):
        raise Refused(f"{path_name} is not a path in the catalog")
    aix = catalog[path.aix]
    base = catalog[aix.relate] if isinstance(aix, Aix) else None
    if not isinstance(aix, Aix) or not isinstance(base, Cluster):
        raise Refused(f"the path {path_name} does not lead to an alternate index over a cluster")
    if not aix.built:
        raise Refused(
            f"the path {path_name} reads {aix.name}, which BLDINDEX has not built (reading it is not modelled)"
        )

    def alternate(r: bytes) -> bytes:
        return r[aix.key_off : aix.key_off + aix.key_len]

    order = key_order(map(alternate, base.records))
    ordered = sorted(base.records, key=lambda r: order(alternate(r)))
    return [r for _, same in itertools.groupby(ordered, alternate) for r in itertools.islice(same, aix.keep or None)]


def parse_check(sysin: str) -> None:
    """Raise `Refused` (by name) when the model cannot parse the deck, or an ALTER / LISTCAT / PRINT has a form it does
    not model; a deck that passes may still be refused when it runs (a DD or catalog entry it needs is missing). The
    batch forge asks this before lowering a step (#8886)."""
    _check_forms(_parse(sysin))


def run(
    sysin: str,
    catalog: dict[str, Entry],
    dds: dict[str, Sequential | Vsam | Dummy | Sysout] | None = None,
    assume: Iterable[str] = (),
) -> Result:
    """Run the commands of `sysin`. `catalog` is the clusters that exist when the step starts and `dds` the step's DDs
    (a `Sequential` dataset, a `Vsam` naming a catalog cluster, or `Dummy` / `Sysout`). Neither argument is changed: the step's effect is
    in the `Result`, whose `rc` is the step's return code. `assume` names refusals to replace with an ASSUMED outcome
    (`ASSUMABLE`; see the module docstring)."""
    wanted = frozenset(assume)
    if wanted - ASSUMABLE:
        raise ValueError(f"no assumed outcome for {sorted(wanted - ASSUMABLE)}")
    stmts = _parse(sysin)
    st = _Step(catalog, dds or {})
    st.assume = wanted
    st.run(stmts)
    return Result(st.maxcc, st.lastcc, st.maxcc, st.catalog, st.seqs, st.log, st.assumed)
