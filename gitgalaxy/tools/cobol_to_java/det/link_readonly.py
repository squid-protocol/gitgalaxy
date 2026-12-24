"""#10822: whether a LINKed program only READS its COMMAREA, so the caller's typed items in it need no read-back.

`reads_commarea_only` is a proof that refuses whenever in doubt. The callee's source is found beside the caller, read
by the translator's own parser, and every place its PROCEDURE DIVISION names DFHCOMMAREA (or an item, a condition-name
or a REDEFINES view of it) must be a MOVE's sender, a DISPLAY operand or an IF / EVALUATE condition. Each mention is
counted on the source text and on the parsed statements: a mention no allowed statement accounts for refuses. Any
ADDRESS or ENTRY refuses too, for storage reached that way is written under another name."""

from __future__ import annotations

import functools
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from gitgalaxy.tools.cobol_to_java.det import bll as B
from gitgalaxy.tools.cobol_to_java.det import layout as L
from gitgalaxy.tools.cobol_to_java.det import stmt as S
from gitgalaxy.tools.cobol_to_java.det.source import program_lines, program_unit, program_units

AREA = "DFHCOMMAREA"
_PROGRAM_NAME = re.compile(r"[A-Z0-9#@$-]{1,8}")
_LITERAL = re.compile(r"'[^']*'|\"[^\"]*\"")
_WORD = re.compile(r"[A-Z0-9_-]+")
# a verb inside a statement's own text means the text holds more than the condition (or operand list) it is judged as
_VERBS = frozenset(
    _WORD.findall(
        "ACCEPT ADD CALL COMPUTE DELETE DIVIDE EXEC INITIALIZE INSPECT MOVE MULTIPLY PERFORM READ RELEASE RETURN REWRITE "
        "SEARCH SET SORT STRING SUBTRACT UNSTRING WRITE"
    )
)


def _words(text: str) -> list[str]:
    return _WORD.findall(_LITERAL.sub(" '' ", text).upper())


def _area_names(records: list) -> set[str] | None:
    """Every name that reaches DFHCOMMAREA's bytes, or None where one is ambiguous or there is no such record."""
    areas = [r for r in records if r.section == "LINKAGE" and r.level == 1 and r.name.upper() == AREA]
    if len(areas) != 1:
        return None
    views = {AREA}
    mine: list[Any] = list(areas)
    for r in records:  # a later 01 that REDEFINES it (or a view of it)
        if r.redefines and r.redefines.upper() in views:
            views.add(r.name.upper())
            mine.append(r)
    inside = {id(it) for r in mine for it in r.walk()}
    names: set[str] = set()
    outside: set[str] = set()
    for r in records:
        for it in r.walk():
            if it.level == 66:  # RENAMES: another name for the same bytes, not followed
                return None
            found = {it.name.upper(), *(c.name.upper() for c in it.conditions)} - {"FILLER"}
            (names if id(it) in inside else outside).update(found)
    return None if names & outside else names


def _only_reads(proc: Any, body: str, names: set[str]) -> bool:
    total = sum(w in names for w in _words(body))
    seen = 0
    for p in proc.paragraphs:
        for s in S.walk(p.body):
            if s.kind == "HOLE":
                return False
            words = _words(s.text)
            count = sum(w in names for w in words)
            if not count:
                continue
            if s.kind == "MOVE":  # the sender alone: `MOVE name ... TO`, never a receiver
                if count != 1 or words[0] != "MOVE" or words[1] not in names:
                    return False
            elif s.kind == "DISPLAY":
                if "EXCEPTION" in words or _VERBS & set(words):
                    return False
            elif s.kind not in ("IF", "EVALUATE") or _VERBS & set(words):
                return False
            seen += count
    return seen == total


def reads_commarea_only(name: str, program: Path, copy_dirs: list[Path]) -> bool:
    """Whether program `name`, LINKed to by `program`, provably leaves every byte of its COMMAREA as it was."""
    from gitgalaxy.tools.cobol_to_java.det.cics import COPY

    name = name.strip().upper()
    if not _PROGRAM_NAME.fullmatch(name):
        return False
    found = [p for p in program.parent.iterdir() if p.stem.upper() == name and p.suffix.lower() in (".cbl", ".cob")]
    if len(found) != 1:
        return False
    try:
        source = program_lines(found[0], [*copy_dirs, COPY])
        units = program_units(source)
        if len(units) != 1 or units[0].name.upper() != name:
            return False
        lines = B.lower(program_unit(source, None), str(found[0]))
        records = L.parse(lines)
        proc = S.parse(lines)
    except Exception:  # anything the translator cannot read is not proven
        return False
    header = re.search(
        r"\bPROCEDURE\s{1,80}DIVISION\b([^.]{0,2000})\.", text := " ".join(ln.text for ln in lines), re.I
    )
    names = _area_names(records)
    if header is None or names is None or not {u.upper() for u in proc.using} <= {"DFHEIBLK", AREA, "BY"}:
        return False
    body = text[header.end() :]
    if {"ADDRESS", "ENTRY"} & set(_words(body)):
        return False
    return _only_reads(proc, body, names)


def reader(program: Path, copy_dirs: list[Path]) -> Callable[[str], bool]:
    """`reads_commarea_only` for the programs `program` LINKs to, each callee read once."""
    return functools.cache(lambda name: reads_commarea_only(name, program, copy_dirs))
