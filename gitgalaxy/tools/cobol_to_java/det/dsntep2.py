"""IBM's DSNTEP2 sample program as a stubbed batch step, for a job case (#11321, part of #4890): `RUN PROGRAM(DSNTEP2)
PLAN(...)` under IKJEFT01, SQL statements in SYSIN. GnuCOBOL has no DSNTEP2, so this is the oracle's own model;
`cobolrt/job/Dsntep2.java` is its twin. The statements run through the caller's `execute`.

    run(step, sysin, execute, dds) -> Result(rc, log, sysprint)      (anything outside the model raises Refused, by name)

What IBM states (Db2 13 for z/OS Application Programming and SQL Guide, "DSNTEP2 and DSNTEP4 sample programs"):

* `SET CURRENT SQLID` sets the schema unqualified names resolve to while CURRENT SCHEMA has not been set (Db2 13 SQL
  Reference, "CURRENT SCHEMA"): the statement goes to `execute` like a SELECT, in SYSIN's order.
* DSNTEP2 runs dynamically executable SQL read from SYSIN; each statement ends with a semicolon (the default SQLTERM)
  and only columns 1-72 of a record are read. The parameters are PKGSET, ALIGN(MID|LHS), MIXED / NOMIXED, PREPWARN,
  SQLFORMAT, SQLTERM and TOLWARN. The return code is 0 for success, 4 for a warning, 8 for an SQL error and 12 for a
  statement over 2097152 bytes, a severe (-8nn / -9nn) SQLCODE or a message-formatting error (Db2 13 Messages).
  After MAXERRORS (default 10) SQL errors the run stops.

ASSUMED, not stated by IBM (register Q11, listed for z/OS verification, never proven): the layout of the SYSPRINT
report (one line per row here, `| value | value |` with a null as `?`, no headings) and the return code of a run that
has a failed statement and goes on (8, the highest). PLAN, the subsystem and LIB are recorded,
not compared.

Refused by name: any PARMS but none or `/ALIGN(MID)` / `/ALIGN(LHS)` (the other parameters change what is run or
reported), a statement that is not a SELECT or `SET CURRENT SQLID = '<name>'` (DDL and DML are not modelled), an SQL
comment or `--#SET` control statement, a `*` in column 1, a literal that continues onto the next record, a SYSPRINT
that is not SYSOUT or DUMMY, and an SQLCODE class the model cannot place (a severe error stops DSNTEP2 with RC 12:
not modelled, the step fails instead).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from . import tso
from .dfsort import Refused

MAXERRORS = 10  # IBM's documented default
_PARMS = re.compile(r"/?ALIGN\((MID|LHS)\)", re.IGNORECASE)  # matched over the parameter with its blanks removed
_SQLID = re.compile(r"SET\s+CURRENT\s+SQLID\s*=\s*'([^']{1,8})'", re.IGNORECASE)
_SELECT = re.compile(r"SELECT\b", re.IGNORECASE)


@dataclass
class Result:
    rc: int = 0
    log: list[str] = field(default_factory=list)
    sysprint: list[str] = field(default_factory=list)


def statements(sysin: str) -> list[str]:
    """SYSIN's statements: columns 1-72 of each record, split on a `;` outside quotes."""
    out: list[str] = []
    cur = ""
    for raw in re.split(r"\r\n|\n|\r", sysin):
        if raw[:1] == "*":
            raise Refused("a * comment record in SYSIN")
        line = raw[:72].ljust(72)
        quote = ""
        for i, ch in enumerate(line):
            if quote:
                quote = "" if ch == quote else quote
            elif ch in "'\"":
                quote = ch
            elif line[i : i + 2] in ("--", "/*"):
                raise Refused("an SQL comment or --#SET control statement in SYSIN")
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
        if not (_SELECT.match(stmt) or _SQLID.fullmatch(stmt)):
            raise Refused("a statement that is not a SELECT or SET CURRENT SQLID")
    if not out:
        raise Refused("no statement in SYSIN")
    return out


_SYSPRINT = "SYSPRINT"  # a DD name of the step, not a config key


def check(parms: str | None, sysin: str, dds: Mapping[str, str]) -> list[str]:
    """What can be refused before the database is read: SYSIN's statements. `dds` maps a DD name to its kind
    (`SYSOUT`, `DUMMY`, or anything else for a data set)."""
    squeezed = "".join(parms.split()) if parms is not None else ""
    if squeezed and not _PARMS.fullmatch(squeezed):
        raise Refused("DSNTEP2 with a parameter but ALIGN(MID) / ALIGN(LHS)")
    if dds.get(_SYSPRINT) not in ("SYSOUT", "DUMMY"):
        raise Refused("a SYSPRINT that is not SYSOUT or DUMMY")
    return statements(sysin)


Rows = list[list[str | None]]


def run(step: tso.Run, sysin: str, execute: Callable[[str], Rows], dds: Mapping[str, str]) -> Result:
    """Run the step. `execute(statement)` returns a SELECT's rows as text (None for a null; nothing is read for a SET) or
    raises `RuntimeError` for an SQL error."""
    if step.program != "DSNTEP2":
        raise Refused(f"the program {step.program} (not DSNTEP2)")
    res = Result()
    errors = 0
    for stmt in check(step.parms, sysin, dds):
        verb = "SET CURRENT SQLID" if _SQLID.fullmatch(stmt) else "SELECT"
        try:
            rows = execute(stmt)
            res.log.append(verb if verb != "SELECT" else f"SELECT returned {len(rows)} row(s)")
            if verb == "SELECT" and dds[_SYSPRINT] == "SYSOUT":
                res.sysprint += ["| " + " | ".join("?" if v is None else v for v in row) + " |" for row in rows]
        except RuntimeError as e:
            errors += 1
            res.rc = 8
            res.log.append(f"{verb} failed: {e}")
            if errors >= MAXERRORS:
                break
    return res
