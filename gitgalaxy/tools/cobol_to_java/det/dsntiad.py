"""IBM's DSNTIAD step as a stub, for a job case (#11321, part of #4890): `RUN PROGRAM(DSNTIAD)` under IKJEFT01 runs the
non-SELECT dynamic SQL of SYSIN (DDL, GRANT, INSERT, COMMIT). GnuCOBOL has no DSNTIAD and the generated job has one
application DataSource, with no Db2 storage groups, databases or table spaces, so the batch forge does not run the SQL:
the step ends RC 0 and its log says nothing was run (register Q12, ASSUMED). This module only decides which decks that
stub may stand in for.

    check(parms, sysin) -> the statements, in order     (anything outside the model raises Refused, by name)

The model (IBM Db2 13 for z/OS Application Programming and SQL Guide, "DSNTIAD sample program"):

* SYSIN holds only SQL statements other than SELECT, each ending with the terminator (default `;`); only columns 1-72
  of a record are read; comments are not supported in the input.
* The parameters are PKGSET, RC0 and SQLTERM; the return code is 0 for success, 4 for a warning, 8 for an error and 12
  for a data set that cannot be opened, a statement over 2 MB or a severe SQLCODE.

Refused by name: any PARMS (PKGSET, RC0 and SQLTERM change what runs or what the RC is), a SELECT, VALUES or WITH
statement, an SQL comment, a literal that continues onto the next record, a statement with no closing semicolon, and an
empty SYSIN. RC 4, 8 and 12 are not modelled: the stub never runs a statement, so it never fails one.
"""

from __future__ import annotations

import re

from .dfsort import Refused

_NOT_DDL = frozenset({"SELECT", "VALUES", "WITH"})
_WORD = re.compile(r"[A-Za-z]{1,32}")


def statements(sysin: str) -> list[str]:
    """SYSIN's statements: columns 1-72 of each record, split on a `;` outside quotes."""
    out: list[str] = []
    cur = ""
    for raw in re.split(r"\r\n|\n|\r", sysin):
        line = raw[:72]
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
        cur += " "
    if cur.strip(" "):
        raise Refused("a statement without a closing semicolon")
    return out


def check(parms: str | None, sysin: str) -> list[str]:
    """The statements the stub stands in for; raises Refused for any other deck or PARMS."""
    if parms is not None and parms.strip():
        raise Refused("DSNTIAD with PARMS (PKGSET, RC0 or SQLTERM)")
    stmts = statements(sysin)
    if not stmts:
        raise Refused("no statement in SYSIN")
    for stmt in stmts:
        word = _WORD.match(stmt)
        if word is None:
            raise Refused("a statement that does not start with a keyword")
        if word.group(0).upper() in _NOT_DDL:
            raise Refused("a SELECT, VALUES or WITH statement (DSNTIAD runs no query)")
    return stmts
