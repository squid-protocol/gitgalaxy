"""IBM's DSNTIAUL unload step as a model, for a job case (#10497, part of #4890): `RUN PROGRAM(DSNTIAUL) PARMS('SQL')`
under IKJEFT01, the SELECT statements of SYSIN unloaded to SYSREC00, SYSREC01, ... in order. GnuCOBOL has no DSNTIAUL,
so this is the oracle's own model; `cobolrt/job/Dsntiaul.java` is its twin. Rows come from the caller's `query`.

    run(step, sysin, query, dds) -> {ddname: Unload}     (anything outside the model raises Refused, by name)

The model (IBM Db2 13 for z/OS Application Programming and SQL Guide, "DSNTIAUL sample program"):

* With the parameter SQL, SYSIN holds complete SQL statements, each ending with a semicolon; only columns 1-72 of a
  record are read. The Nth SELECT unloads to SYSRECnn (nn = N-1, 00..99), and the number of SYSRECnn data sets matches
  the number of SELECT statements. SYSPUNCH takes LOAD control statements; a record is at most 32760 bytes.
* The record is in the form the LOAD utility reads. IBM's section does not state its bytes: for fixed CHAR(n) NOT NULL
  columns this model ASSUMES the columns' EBCDIC (cp037) bytes, n each, back to back, with no null indicator and an
  LRECL of their sum (register F7).

Refused by name: any PARMS but 'SQL' (table-name mode, TOLWARN, a rows-per-fetch number, LOBFILE), a statement that is
not a SELECT, an SQL comment, a literal that continues onto the next record, a nullable column or a NULL value, every
other column type, a character cp037 cannot hold, a value that is not n characters, a SYSRECnn DD that is missing or
extra, and a SYSPUNCH that is not DUMMY (its LOAD statements are not modelled). A DUMMY SYSRECnn keeps no record. A
SELECT Db2 rejects is the caller's error from `query`: DSNTIAUL's return codes 4, 8 and 12 are not modelled.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from . import tso
from .dfsort import Refused

_MAX_LRECL = 32760
_SYSPUNCH = "SYSPUNCH"  # a DD name of the step, not a config key
_MAX_SELECTS = 100
_SYSREC = re.compile(r"SYSREC[0-9]{2}")


@dataclass(frozen=True)
class Column:
    type_name: str  # the database's name for the type, as JDBC reports it
    length: int
    nullable: bool


@dataclass(frozen=True)
class Unload:
    lrecl: int
    records: list[bytes]


Query = Callable[[str], "tuple[Sequence[Column], Iterable[Sequence[str | None]]]"]


def statements(sysin: str) -> list[str]:
    """SYSIN's statements: columns 1-72 of each record, split on a `;` outside quotes."""
    out: list[str] = []
    cur = ""
    for raw in re.split(r"\r\n|\n|\r", sysin):
        line = raw[:72].ljust(72)
        quote = ""
        for i, ch in enumerate(line):
            if quote:
                quote = "" if ch == quote else quote
            elif ch in "'\"":
                quote = ch
            elif line[i : i + 2] in ("--", "/*"):
                raise Refused("an SQL comment in SYSIN")
            elif ch == ";":
                out.append(cur.strip(" "))
                cur = ""
                continue
            cur += ch
        if quote:
            raise Refused("a literal or delimited name that continues onto the next record")
    if cur.strip(" "):
        raise Refused("a statement without a closing semicolon")
    for stmt in out:
        word = re.match(r"[A-Za-z]*", stmt)
        if word is None or word.group(0).upper() != "SELECT":
            raise Refused("a statement that is not a SELECT")
    if not out:
        raise Refused("no SELECT statement in SYSIN")
    return out


def _field(value: str | None, length: int) -> bytes:
    if value is None:
        raise Refused("a NULL value")
    try:
        data = value.encode("cp037")
    except UnicodeEncodeError:
        raise Refused("a character cp037 cannot hold") from None
    if len(data) != length:
        raise Refused(f"a CHAR({length}) value that is not {length} characters")
    return data


def check(parms: str | None, sysin: str, dds: Mapping[str, bool]) -> list[tuple[str, str]]:
    """What can be refused before the database is read: [(SYSRECnn, its SELECT)], in SYSIN order. `dds` as `run`'s."""
    if parms != "SQL":
        raise Refused("DSNTIAUL with any PARMS but 'SQL'")
    selects = statements(sysin)
    if len(selects) > _MAX_SELECTS:
        raise Refused("more than 100 SELECT statements")
    names = [f"SYSREC{i:02d}" for i in range(len(selects))]
    for name in names:
        if name not in dds:
            raise Refused(f"no {name} DD for its SELECT")
    for name in sorted(dds):
        if _SYSREC.fullmatch(name) and name not in names:
            raise Refused(f"a {name} DD with no SELECT")
    if dds.get(_SYSPUNCH) is not True:
        raise Refused("a SYSPUNCH DD that is not DUMMY")
    return list(zip(names, selects, strict=True))


def run(step: tso.Run, sysin: str, query: Query, dds: Mapping[str, bool]) -> dict[str, Unload]:
    """Run the step. `dds` maps each DD name of the step to whether it is DUMMY; the result holds the datasets written."""
    if step.program != "DSNTIAUL":
        raise Refused(f"the program {step.program} (not DSNTIAUL)")
    out: dict[str, Unload] = {}
    for name, stmt in check(step.parms, sysin, dds):
        columns, rows = query(stmt)
        for col in columns:
            if col.type_name != "CHAR":
                raise Refused(f"a {col.type_name} column")
            if col.nullable:
                raise Refused("a nullable column (its null indicator is not modelled)")
        lrecl = sum(c.length for c in columns)
        if lrecl > _MAX_LRECL:
            raise Refused("a record over 32760 bytes")
        records = [b"".join(_field(v, c.length) for v, c in zip(row, columns, strict=True)) for row in rows]
        if not dds[name]:
            out[name] = Unload(lrecl, records)
    return out
