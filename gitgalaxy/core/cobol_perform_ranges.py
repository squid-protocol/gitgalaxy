# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""#10725: `PERFORM A THRU B` runs every procedure from A to B, but its text names only the two ends.
So do `INPUT|OUTPUT PROCEDURE A THRU B` (SORT, MERGE) and `PROCESSING PROCEDURE` (XML PARSE) (#10731).

Enterprise COBOL (PERFORM statement): control runs from the first statement of A through
the last statement of B, in source order; a section named as an end brings its
paragraphs. The `calls_out` pattern captures A. This pass adds the rest of the range to
the performing unit's `calls_out_to`, and reports which units a range runs so none is
counted as unreferenced.

Static reading only: a B written before A (the flow gets there by `GO TO`) adds B alone,
and a name that two units of one program share gets no edge, since the edge would be a
guess.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from typing import Any

# White space, or the six-digit sequence area that opens a fixed-format continuation line.
_GAP = r"(?:\s|^\d{6})+"
_NAME = r"[^\s.,;()'\"]+"
_QUALIFIER = rf"(?:{_GAP}(?:OF|IN){_GAP}({_NAME}))?"
# #10731: SORT / MERGE INPUT / OUTPUT PROCEDURE and XML PARSE PROCESSING PROCEDURE run a range the same way.
_VERB = rf"(?:PERFORM|(?:INPUT|OUTPUT|PROCESSING){_GAP}PROCEDURE(?:{_GAP}IS(?![\w-]))?)"
_PERFORM_THRU_RE = re.compile(
    rf"(?<![\w-]){_VERB}{_GAP}({_NAME}){_QUALIFIER}{_GAP}(?:THRU|THROUGH){_GAP}({_NAME}){_QUALIFIER}",
    re.I | re.M,
)
_LITERAL_RE = re.compile(r"'[^'\n]*'|\"[^\"\n]*\"")
_SECTION_RE = re.compile(r"(?<![\w-])SECTION(?![\w-])", re.I)


def _blank(match: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


class _Program:
    """One program's procedures (paragraphs and sections) in source order."""

    def __init__(self, code: str, units: list[Any]) -> None:
        self.units = units
        self.names = [str(u["name"]).casefold() for u in units]
        self.counts = Counter(self.names)
        self.is_section = [
            bool(_SECTION_RE.search(code[u["start_idx"] : u["end_idx"]].split(".", 1)[0])) for u in units
        ]
        self.section_of: list[str] = []
        current = ""
        for name, section in zip(self.names, self.is_section, strict=True):
            current = name if section else current
            self.section_of.append(current)

    def find(self, name: str, section: str | None) -> int | None:
        """The one unit `name [OF section]` names, else None."""
        found = [
            i
            for i, n in enumerate(self.names)
            if n == name.casefold() and (section is None or self.section_of[i] == section.casefold())
        ]
        return found[0] if len(found) == 1 else None

    def last_of(self, index: int) -> int:
        """`index`, or a section's last paragraph."""
        if not self.is_section[index]:
            return index
        while index + 1 < len(self.units) and not self.is_section[index + 1]:
            index += 1
        return index


def apply_perform_ranges(
    code: str,
    units: Sequence[Any],
    program_header: re.Pattern[str],
    masked_blocks: re.Pattern[str] | None,
    main_line_shape: str,
) -> set[int]:
    """Adds each `PERFORM A THRU B` range to its unit's `calls_out_to` (in place).

    `units` are the file's function records, `program_header` matches a PROCEDURE DIVISION
    header (paragraph names are local to a program). Returns the `start_idx` of every
    unit some range runs.
    """
    if _PERFORM_THRU_RE.search(code) is None:
        return set()
    headers = [m.start() for m in program_header.finditer(code)]
    spanned = sorted(
        (u for u in units if isinstance(u.get("start_idx"), int) and isinstance(u.get("end_idx"), int)),
        key=lambda u: u["start_idx"],
    )
    grouped: dict[int, list[Any]] = {}
    for unit in spanned:
        grouped.setdefault(sum(h <= unit["start_idx"] for h in headers), []).append(unit)

    run: set[int] = set()
    for group in grouped.values():
        # a main line is entered at the program's start, never PERFORMed
        program = _Program(
            code,
            [u for u in group if u.get("def_shape") != main_line_shape and u["name"] != "__global_context__"],
        )
        for performer in group:
            calls = performer.get("calls_out_to")
            if not calls:
                continue
            body = code[performer["start_idx"] : performer["end_idx"]]
            if masked_blocks is not None:
                body = masked_blocks.sub(_blank, body)
            body = _LITERAL_RE.sub(_blank, body)
            seen = {c.casefold() for c in calls}
            own = str(performer["name"]).casefold()
            for match in _PERFORM_THRU_RE.finditer(body):
                first, first_in, last, last_in = match.groups()
                # the engine already read this PERFORM as a call: not text it dropped
                if first.casefold() not in seen:
                    continue
                start, end = program.find(first, first_in), program.find(last, last_in)
                members: list[str] = [last]  # named in the statement, wherever it is defined
                if start is not None and end is not None and start <= end:
                    indices = range(start, program.last_of(end) + 1)
                    run.update(program.units[i]["start_idx"] for i in indices)
                    members += [
                        str(program.units[i]["name"]) for i in indices[1:] if program.counts[program.names[i]] == 1
                    ]
                for name in members:
                    if name.casefold() != own and name.casefold() not in {c.casefold() for c in calls}:
                        calls.append(name)
    return run
