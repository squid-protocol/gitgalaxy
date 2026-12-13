# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""Paragraph calls through the det port's integer dispatcher (#8151).

A dispatch-style det port writes every COBOL PERFORM as `perform(a, b)` with paragraph
*numbers*, and routes them through `private int run(int i) { switch (i) { case N: return pN(); } }`.
A plain call scan sees each paragraph call `perform` and nothing else. The file itself holds the
map, so a literal `perform(a, b)` is read as a call to every method `case a..b` returns.

Only a file that declares both `perform(int ..., int ...)` and the `run(int)` switch is read; any
other Java file keeps its calls as they were.
"""

import re

_PERFORM_DEF = re.compile(r"\bvoid\s+perform\s*\(\s*int\s+\w+\s*,\s*int\s+\w+\s*\)")
_RUN_DEF = re.compile(r"\bint\s+run\s*\(\s*int\s+\w+\s*\)\s*\{")
_CASE = re.compile(r"\bcase\s+(\d+)\s*:\s*return\s+([A-Za-z_]\w*)\s*\(\s*\)\s*;")
_PERFORM_CALL = re.compile(r"(?<![\w.])perform\s*\(\s*(\d+)\s*,\s*(\d+)\s*\)")


def dispatch_table(code: str) -> dict[int, str]:
    """Paragraph number -> method name from the dispatcher's `run` switch; `{}` for a file with no dispatcher."""
    if "perform" not in code or not _PERFORM_DEF.search(code):
        return {}
    run = _RUN_DEF.search(code)
    if not run:
        return {}
    return {int(m.group(1)): m.group(2) for m in _CASE.finditer(code, run.end())}


def expand_perform(block: str, table: dict[int, str]) -> list[str]:
    """Method names a block's literal `perform(a, b)` calls reach, in source order, each once."""
    if not table:
        return []
    out: list[str] = []
    for m in _PERFORM_CALL.finditer(block):
        a, b = int(m.group(1)), int(m.group(2))
        for i in range(a, b + 1):
            name = table.get(i)
            if name and name not in out:
                out.append(name)
    return out
