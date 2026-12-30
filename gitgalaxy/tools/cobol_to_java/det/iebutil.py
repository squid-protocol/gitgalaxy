"""#12139: the control statements of IEBUPDTE, IEBPTPCH and IEBCOMPR, read only in the shapes the generated job runs.

z/OS DFSMSdfp Utilities (SC23-6864) describes the three programs. Every other statement or operand is refused by name.
Register X97 (ASSUMED) lists what no IBM run here has confirmed.
"""

from __future__ import annotations

import re

from gitgalaxy.tools.cobol_to_java.det.dfsort import Refused

_NAME = r"[A-Z@#$][A-Z0-9@#$]{0,7}"
_ADD = re.compile(rf"\./\s+ADD\s+NAME=({_NAME})(?:,LIST=ALL)?\s*")
_ENDUP = re.compile(r"\./\s+ENDUP\s*")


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
