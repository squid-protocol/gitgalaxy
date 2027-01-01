"""#12139: the control statements of IEBUPDTE, IEBPTPCH, IEBCOMPR and IEBCOPY, in the shapes the generated job runs.

z/OS DFSMSdfp Utilities (SC23-6864) describes the programs. Every other statement or operand is refused by name.
Registers X97 and X93 (IEBCOPY) (ASSUMED) list what no IBM run here has confirmed.
"""

from __future__ import annotations

import re

from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused

_NAME = r"[A-Z@#$][A-Z0-9@#$]{0,7}"
_ADD = re.compile(rf"\./\s+ADD\s+NAME=({_NAME})(?:,LIST=ALL)?\s*")
_ENDUP = re.compile(r"\./\s+ENDUP\s*")
_COPY = re.compile(r"COPY OUTDD=([A-Z0-9#@$]+),INDD=([A-Z0-9#@$]+)")
_MEMBERS = re.compile(r"(SELECT|EXCLUDE) MEMBER=(?:\(([A-Z0-9#@$,]+)\)|([A-Z0-9#@$]+))")


def updte_members(deck: str) -> list[tuple[str, str]]:
    """IEBUPDTE, PARM=NEW: (member, its 80-byte cards) for each `./ ADD NAME=` statement, up to `./ ENDUP`."""
    members: list[tuple[str, list[str]]] = []
    ended = False
    for line in deck.split("\n"):
        card = line[:80]
        if ended:
            if card.strip():
                raise Refused("IEBUPDTE cards after ./ ENDUP")
        elif _ENDUP.fullmatch(card):
            ended = True
        elif m := _ADD.fullmatch(card):
            if any(name == m.group(1) for name, _ in members):
                raise Refused(f"IEBUPDTE adds member {m.group(1)} twice")
            members.append((m.group(1), []))
        elif card.startswith("./"):
            raise Refused(f"the IEBUPDTE statement {card.strip()} (only ADD NAME=[,LIST=ALL] and ENDUP)")
        elif not members:
            raise Refused("IEBUPDTE data before the first ./ ADD")
        else:
            members[-1][1].append(card.ljust(80))
    if not ended or not members:
        raise Refused("IEBUPDTE input without ./ ADD statements ended by ./ ENDUP")
    return [(name, "".join(cards)) for name, cards in members]


def _statements(deck: str) -> list[str]:
    """One statement per card (columns 1-71), blank cards dropped; a continued statement is not read."""
    if any(line[71:72].strip() for line in deck.split("\n")):
        raise Refused("a continued utility control statement")
    return [" ".join(card.split()) for line in deck.split("\n") if (card := line[:71]).strip()]


def punch_print(deck: str) -> tuple[list[str], int]:
    """IEBPTPCH: (members, field length) of `PRINT TYPORG=PO,MAXFLDS=1`, `MEMBER NAME=`..., `RECORD FIELD=(n)`."""
    cards = _statements(deck)
    if len(cards) < 3 or cards[0] != "PRINT TYPORG=PO,MAXFLDS=1":
        raise Refused("IEBPTPCH statements other than PRINT TYPORG=PO,MAXFLDS=1, MEMBER NAME= and RECORD FIELD=(n)")
    members = [re.fullmatch(rf"MEMBER NAME=({_NAME})", c) for c in cards[1:-1]]
    field = re.fullmatch(r"RECORD FIELD=\((\d{1,3})\)", cards[-1])
    if not all(members) or not field or not 0 < int(field.group(1)) <= 132:
        raise Refused("IEBPTPCH statements other than PRINT TYPORG=PO,MAXFLDS=1, MEMBER NAME= and RECORD FIELD=(n)")
    return [m.group(1) for m in members if m], int(field.group(1))


def compare_sequential(deck: str) -> None:
    """IEBCOMPR: only `COMPARE TYPORG=PS` (the default) is run."""
    if _statements(deck) not in ([], ["COMPARE TYPORG=PS"]):
        raise Refused("IEBCOMPR statements other than COMPARE TYPORG=PS")


def library_copies(deck: str) -> list[tuple[str, str, list[str], list[str]]]:
    """IEBCOPY: (OUTDD, INDD, selected members, excluded members) of each `COPY OUTDD=,INDD=` statement with the
    `SELECT MEMBER=` or `EXCLUDE MEMBER=` statements after it. Both lists empty: every member."""
    copies: list[tuple[str, str, list[str], list[str]]] = []
    for card in _statements(deck):
        if copy := _COPY.fullmatch(card):
            copies.append((copy.group(1), copy.group(2), [], []))
            continue
        found = _MEMBERS.fullmatch(card)
        if not found or not copies:
            raise Refused(f"the IEBCOPY statement {card} (only COPY OUTDD=,INDD= then SELECT / EXCLUDE MEMBER=)")
        named = (found.group(2) or found.group(3)).split(",")
        select, exclude = copies[-1][2:]
        chosen, other = (select, exclude) if found.group(1) == "SELECT" else (exclude, select)
        if other or len(set(chosen + named)) != len(chosen + named):
            raise Refused("IEBCOPY SELECT with EXCLUDE, or a member named twice")
        if not all(re.fullmatch(_NAME, name) for name in named):
            raise Refused("an IEBCOPY member name that is not a member name")
        chosen += named
    if not copies:
        raise Refused("IEBCOPY input without a COPY statement")
    return copies
