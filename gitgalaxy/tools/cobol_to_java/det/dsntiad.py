"""IBM's DSNTIAD step (#11321, #11322, part of #4890): `RUN PROGRAM(DSNTIAD)` under IKJEFT01 runs the non-SELECT dynamic
SQL of SYSIN (DDL, GRANT, INSERT, COMMIT). Register Q12, ASSUMED.

    runnable(sysin) -> what each statement does         (a deck of CREATE TABLE / INDEX, INSERT and table GRANTs: the
                                                         generated step runs it, cobolrt/job/Dsntiad.java)
    check(parms, sysin) -> the statements, in order     (any other modelled deck: a stub, RC 0, and its log says that no
                                                         SQL was run)

`runnable` leaves out what only Db2 for z/OS storage has (owner ruling 2026-12-23): CREATE STOGROUP / DATABASE /
TABLESPACE, GRANT DBADM ON DATABASE, GRANT USE OF TABLESPACE, and the clauses CCSID EBCDIC, IN database.tablespace and
COPY YES / NO. Any other statement (DROP, DELETE, ALTER, COMMIT), or an install placeholder (`<DB2DBID>`), refuses the
deck. Anything outside the model raises Refused, by name.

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
from dataclasses import dataclass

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


_NAME = r"[\w$#@]+"
_SQLID = re.compile(r"SET\s+CURRENT\s+SQLID\s*=\s*'([^']{1,8})'", re.I)
_STORAGE = re.compile(
    r"(CREATE\s+(?:STOGROUP|DATABASE|TABLESPACE)|GRANT\s+DBADM\s+ON\s+DATABASE|GRANT\s+USE\s+OF\s+TABLESPACE)"
    rf"\s+({_NAME}(?:\.{_NAME})?)\s.*",
    re.I | re.S,
)
_RUN = re.compile(
    r"(CREATE\s+(?:TABLE|INDEX|UNIQUE\s+INDEX)|INSERT\s+INTO|GRANT\s+ALL\s+PRIVILEGES\s+ON\s+TABLE)"
    rf"\s+({_NAME}(?:\.{_NAME})?)[\s(].*",
    re.I | re.S,
)
_TABLE_TAIL = re.compile(rf"\s(?:CCSID\s+EBCDIC|IN\s+{_NAME}\.{_NAME})$", re.I)
_INDEX_TAIL = re.compile(r"\sCOPY\s+(?:YES|NO)$", re.I)
_PLACEHOLDER = re.compile(r"<\w+>")


@dataclass(frozen=True)
class Action:
    """One statement: the SQL to run ("" when it is left out whole) and the statement or clauses left out."""

    sql: str
    left_out: tuple[str, ...] = ()


def _words(text: str) -> str:
    return " ".join(text.split())


def runnable(sysin: str) -> list[Action]:
    """What the generated step does with each statement of the deck; raises Refused where it does not run the deck."""
    out = []
    for stmt in check(None, sysin):
        if _PLACEHOLDER.search(stmt):
            raise Refused("an install placeholder (the JCL is not installed)")
        if m := _STORAGE.fullmatch(stmt):
            out.append(Action("", (f"{_words(m[1])} {m[2]}",)))
        elif _SQLID.fullmatch(stmt):
            out.append(Action(stmt))
        elif m := _RUN.fullmatch(stmt):
            verb, sql, left = _words(m[1]).upper(), stmt, []
            tail = {"CREATE TABLE": _TABLE_TAIL, "INSERT INTO": None}.get(
                verb, _INDEX_TAIL if verb.startswith("CREATE") else None
            )
            while tail is not None and (cut := tail.search(sql)):
                left.append(_words(cut[0]))
                sql = sql[: cut.start()].rstrip()
            out.append(Action(sql, tuple(left)))
        else:
            raise Refused(f"a {_words(stmt)[:40]!r} statement, which the generated step does not run")
    if all(not a.sql or _SQLID.fullmatch(a.sql) for a in out) and not any(a.left_out for a in out):
        raise Refused("nothing to run")
    return out
