# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""The unit that carries a file's uses of a function name outside any function (#9042, #12569)."""

from __future__ import annotations

from typing import Any

_REFERENCE_UNIT = "__global_context__"


def reference_unit(references: list[str]) -> dict[str, Any]:
    """The calls-only unit that holds names a file's declarations use as functions.

    No line, no span, no size: it is no function, only the file's own uses (`calls_only`)."""
    return {
        "name": _REFERENCE_UNIT,
        "calls_only": True,
        "is_synthetic_slice": True,
        "references_to": references,
        "references_qualifiers": {n: [""] for n in references},
        "calls_out_to": [],
        "calls_out_qualifiers": {},
        "calls_out_receiver_types": {},
        "calls_out_arities": {},
        "transfers_to": [],
        "hit_vector": {},
        "start_line": 0,
        "end_line": 0,
        "loc": 0,
        "coding_loc": 0,
        "branch": 0,
        "branch_count": 0,
        "args": 0,
        "args_count": 0,
        "magnitude": 0.0,
        "mag": 0.0,
        "impact": 0.0,
    }
