# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# You may not use this file except in compliance with the License.
# A copy of the license can be found in the LICENSE file in the root directory
# of this project, or at https://polyformproject.org/licenses/noncommercial/1.0.0/
# ==============================================================================
"""The Apollo Guidance Computer's Executive and Waitlist, read from source (#11518).

An AGC program schedules itself by calling a handful of named routines, and passes them their arguments around the
call, not on its line::

        CAF     5SEC            # the delay, loaded just before
        TC      TWIDDLE
        ADRES   TIG-30          # the task to run, on the line after

        CAF     .5SEC
        TC      BANKCALL        # a cross-bank call names its real target on the next line
        CADR    DELAYJOB

This module is the one place that calling convention is read. `temporal_verbs` and `scarcity_bounds` turn the
requests into rows; `yield_topology` uses the interrupt-masked regions and the points that give up the processor.
"""

from __future__ import annotations

from typing import NamedTuple

from gitgalaxy.standards.language_standards.agc_syntax import (
    _BANK_LINES,
    _TARGET_WORDS,
    _fields,
    is_name,
    scan_control_flow,
)

# Run a task or job later, or start one now: the work is named by the address constant after the call.
TIMED_TASKS = frozenset({"WAITLIST", "TWIDDLE", "LONGCALL"})
JOB_STARTS = frozenset({"FINDVAC", "NOVAC", "SPVAC"})
TASK_CANCELS = frozenset({"KILLTASK", "WAITKIL"})
# Hold the caller itself for a time. FIXDELAY's length is the word after the call, the others' is in A.
CALLER_DELAYS = frozenset({"DELAYJOB", "VARDELAY", "FIXDELAY"})
UNIT_ENDS = frozenset({"ENDOFJOB", "TASKOVER"})
# Restart protection: record where to resume if the computer restarts. The phase is the octal word after the call.
RESTART_POINTS = frozenset({"PHASCHNG", "2PHSCHNG", "NEWPHASE"})
SLEEP_WAKE = frozenset({"JOBSLEEP", "JOBWAKE"})

EXECUTIVE_ROUTINES = (
    TIMED_TASKS | JOB_STARTS | TASK_CANCELS | CALLER_DELAYS | UNIT_ENDS | RESTART_POINTS | SLEEP_WAKE | {"PRIOCHNG"}
)
_NAMES_ITS_WORK = TIMED_TASKS | JOB_STARTS | TASK_CANCELS
_TAKES_A_LOADED_VALUE = (TIMED_TASKS | JOB_STARTS | CALLER_DELAYS | SLEEP_WAKE | {"PRIOCHNG"}) - {"FIXDELAY"}

# Calls after which another job may be running: the caller sleeps, waits, ends, or lets a higher priority in.
# INTPRET enters interpretive code, whose dispatcher tests NEWJOB before every operation (INTERPRETER.agc, DANZIG).
SURRENDER_CALLS = CALLER_DELAYS | UNIT_ENDS | {"JOBSLEEP", "PRIOCHNG", "CHANG1", "CHANG2", "INTPRET"}

_CALLS = frozenset({"TC", "TCR", "TCF"})
_BRANCHES = frozenset({"BZF", "BZMF"})
_BANK_CALLS = frozenset({"BANKCALL", "IBNKCALL", "POSTJUMP", "BANKJUMP", "SWCALL", "ISWCALL"})
_LOADS = {"CA": "", "CAF": "", "CAE": "", "DCA": "", "CS": "-", "DCS": "-"}
_BETWEEN_LOAD_AND_CALL = frozenset({"INHINT", "RELINT", "EXTEND", *_BANK_LINES})
_NUMBER_WORDS = frozenset({"DEC", "OCT", "OCTAL"})


class ExecutiveRequest(NamedTuple):
    """One call to an Executive or Waitlist routine."""

    routine: str
    line: int
    target: str | None  # the task or job named after the call
    loaded: str | None  # the value loaded into A for it: a delay, a priority, or the address slept on
    words: tuple[str, ...]  # numbers written after the call: FIXDELAY's length, PHASCHNG's phase


class _Line(NamedTuple):
    number: int
    label: str | None
    op: str
    operand: str
    text: str


def _code_lines(code: str) -> list[_Line]:
    out = []
    for number, text in enumerate(code.split("\n"), 1):
        label, tokens = _fields(text)
        if tokens:
            out.append(_Line(number, label, tokens[0], tokens[1] if len(tokens) > 1 else "", text))
    return out


def _callee(lines: list[_Line], i: int) -> str | None:
    """The routine line `i` goes to, seen through a cross-bank call; None when it is not a call or a branch."""
    here = lines[i]
    if here.op in _CALLS:
        if here.operand in _BANK_CALLS and i + 1 < len(lines) and lines[i + 1].op in _TARGET_WORDS:
            return lines[i + 1].operand
        return here.operand
    return here.operand if here.op in _BRANCHES else None


def _loaded_before(lines: list[_Line], i: int) -> str | None:
    """The operand loaded into A for the call at `i`. A labelled call can be reached with another value in A."""
    if lines[i].label is not None:
        return None
    j = i - 1
    while j >= 0 and lines[j].op in _BETWEEN_LOAD_AND_CALL and lines[j].label is None:
        j -= 1
    if j < 0 or lines[j].op not in _LOADS or not lines[j].operand:
        return None
    return _LOADS[lines[j].op] + lines[j].operand


def executive_requests(code: str) -> list[ExecutiveRequest]:
    """Every call to an Executive or Waitlist routine in `code`, in source order."""
    if not any(name in code for name in EXECUTIVE_ROUTINES):
        return []
    lines = _code_lines(code)
    out = []
    for i, here in enumerate(lines):
        routine = _callee(lines, i)
        if routine not in EXECUTIVE_ROUTINES:
            continue
        after = i + (2 if here.operand in _BANK_CALLS else 1)
        target = None
        words: list[str] = []
        if routine in _NAMES_ITS_WORK:
            j = after
            while j < len(lines) and lines[j].op in _BANK_LINES:
                j += 1
            if j < len(lines) and lines[j].op in _TARGET_WORDS and is_name(lines[j].operand):
                target = lines[j].operand
        elif routine == "FIXDELAY" or routine in RESTART_POINTS:
            for follower in lines[after : after + (2 if routine == "2PHSCHNG" else 1)]:
                if follower.op not in _NUMBER_WORDS or not follower.operand:
                    break
                words.append(follower.operand)
        loaded = _loaded_before(lines, i) if routine in _TAKES_A_LOADED_VALUE else None
        out.append(ExecutiveRequest(routine, here.number, target, loaded, tuple(words)))
    return out


def interrupt_switches(code: str) -> list[tuple[int, str]]:
    """(line, `INHINT` or `RELINT`) for every interrupt switch in `code`."""
    if "INHINT" not in code and "RELINT" not in code:
        return []
    return [(ln.number, ln.op) for ln in _code_lines(code) if ln.op in ("INHINT", "RELINT")]


def surrender_points(code: str) -> list[str]:
    """The distinct calls in `code` after which another job may be running, plus a direct `CCS NEWJOB` test."""
    lines = _code_lines(code)
    found = {name for i in range(len(lines)) if (name := _callee(lines, i)) in SURRENDER_CALLS}
    if any(ln.op == "CCS" and ln.operand == "NEWJOB" for ln in lines):
        found.add("NEWJOB")
    return sorted(name for name in found if name)


class MaskedRegions(NamedTuple):
    """What a routine does between `INHINT` and `RELINT`."""

    count: int
    straight_line: bool  # every region reaches its own RELINT with no branch on the way
    calls: list[str]


def masked_regions(code: str) -> MaskedRegions | None:
    """The interrupt-masked stretches of one routine, read in source order; None when it never masks.

    A region runs from `INHINT` to the next `RELINT`, to a call that hands over to another job (which lifts the mask,
    so `INHINT` before `TC JOBSLEEP` is the normal way to sleep, not a hazard), or to the end of the routine. Work that a masked stretch only schedules (`TC WAITLIST` / `2CADR TASK`) runs later, so it is not a call
    made under the mask.
    """
    if "INHINT" not in code:
        return None
    lines = _code_lines(code)
    regions: list[list[int]] = []
    open_region: list[int] | None = None
    straight = True
    for i, ln in enumerate(lines):
        if ln.op == "INHINT":
            if open_region is None:
                open_region = []
                regions.append(open_region)
            continue
        if open_region is None:
            continue
        if ln.op == "RELINT":
            open_region = None
            continue
        open_region.append(i)
        if ln.op in _CALLS and _callee(lines, i) in SURRENDER_CALLS:
            open_region = None
        elif ln.op == "CCS" or ln.op == "TCF" or ln.op in _BRANCHES or (ln.op == "TC" and ln.operand == "Q"):
            straight = False
    if not regions:
        return None
    if open_region is not None:
        straight = False

    calls: set[str] = set()
    for region in regions:
        text = "\n".join(lines[i].text for i in region)
        made, transfers = scan_control_flow(text)
        scheduled = {r.target for r in executive_requests(text) if r.target}
        calls.update(name for name in (*made, *transfers) if name not in scheduled)
    return MaskedRegions(len(regions), straight, sorted(calls))
