# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""A COBOL paragraph name that several sections of one member hold (#10731).

`GO TO P1 IN S2` and `PERFORM P1 OF S2` name the P1 of S2; an unqualified P1 inside a section that holds one names that
one (Enterprise COBOL Language Reference, "Uniqueness of reference"). `calls_out_to` and `transfers_to` keep the bare name,
so the line of the paragraph meant travels beside it as `COBOL_AT + name`.
"""

import re
from typing import Any

COBOL_AT = "@at:"  # calls_out_receiver_types key: the line of the paragraph a duplicated name means

_CHAR = r"[^\s.,;()'\"]"  # a COBOL word, national letters and wide hyphens included
_SECTION = re.compile(
    r"^(?:.{6}[ \t])?[ \t]{0,4}(" + _CHAR + r"+)[ \t]+SECTION(?:[ \t]+[0-9]{1,2})?[ \t]*\.", re.I | re.M
)


def cobol_section_pass(code: str, sats: list[Any]) -> None:
    """`_calls_out_file_pass`: sets the `COBOL_AT` fact where the text settles which paragraph is meant."""
    units: dict[str, list[tuple[int, int]]] = {}
    for sat in sats:
        if isinstance(sat.get("start_idx"), int):
            row = (sat["start_idx"], int(sat.get("start_line") or 0))
            units.setdefault(str(sat.get("name") or "").casefold(), []).append(row)
    twice = {name for name, held in units.items() if len(set(held)) > 1}
    if not twice:
        return
    heads = [(m.start(1), m.group(1).casefold()) for m in _SECTION.finditer(code)]
    spans = [(at, heads[n + 1][0] if n + 1 < len(heads) else len(code), name) for n, (at, name) in enumerate(heads)]

    def held_in(name: str, start: int, end: int) -> int | None:
        lines = {line for at, line in units[name] if start < at < end}
        return lines.pop() if len(lines) == 1 else None

    for sat in sats:
        wanted = {
            n for n in [*(sat.get("calls_out_to") or ()), *(sat.get("transfers_to") or ())] if n.casefold() in twice
        }
        if not wanted or not isinstance(sat.get("start_idx"), int):
            continue
        block = code[sat["start_idx"] : sat["end_idx"]]
        around = [s for s in spans if s[0] <= sat["start_idx"] < s[1]]
        for name in wanted:
            use = re.compile(
                r"(?<!" + _CHAR + r")" + re.escape(name) + r"(?!" + _CHAR + r")(?:\s+(?:OF|IN)\s+(" + _CHAR + r"+))?",
                re.I,
            )
            lines: set[int | None] = set()
            for m in use.finditer(block):
                if m.start() == 0:
                    continue  # the unit's own header
                section = (m.group(1) or "").casefold()
                homes = [s for s in spans if s[2] == section] if section else around
                lines.add(held_in(name.casefold(), *homes[0][:2]) if len(homes) == 1 else None)
            if len(lines) == 1 and None not in lines:
                sat.setdefault("calls_out_receiver_types", {})[COBOL_AT + name.casefold()] = str(lines.pop())
