"""How the engine reads the Apollo Guidance Computer's own scheduler (#11518): requests, masked regions, yields."""

from __future__ import annotations

from typing import Any

import pytest

from gitgalaxy.core.agc_executive import executive_requests, interrupt_switches, masked_regions, surrender_points
from gitgalaxy.core.scarcity_bounds import extract_scarcity_bounds
from gitgalaxy.core.temporal_verbs import extract_temporal_verbs
from gitgalaxy.core.yield_topology import annotate_function_lock_scopes, compute_yield_topology

# Luminary BURN_BABY_BURN, trimmed: the ignition countdown.
COUNTDOWN = """\
TIG-35\t\tCAF\t5SEC
\t\tTC\tTWIDDLE
\t\tADRES\tTIG-30

\t\tTC\tPHASCHNG
\t\tOCT\t40154\t\t# 4.15SPOT FOR TIG-30 RESTART

\t\tCAF\tPRIO17
\t\tTC\tNOVAC
\t\tEBANK=\tTTOGO
\t\t2CADR\tP41BLANK

\t\tTCF\tTASKOVER
"""


def _verbs(code: str) -> list[tuple[Any, ...]]:
    keys = ("verb", "source_verb", "target", "token", "timing", "detail", "line")
    return [tuple(r[k] for k in keys) for r in extract_temporal_verbs("agc_assembly", code)]


def test_countdown_rows_name_the_task_the_delay_the_priority_and_the_restart_point():
    assert _verbs(COUNTDOWN) == [
        ("defer", "TWIDDLE", "TIG-30", None, "5SEC", None, 2),
        ("step_guard", "PHASCHNG", "40154", None, None, "restart_point", 5),
        ("spawn_detached", "NOVAC", "P41BLANK", None, None, "priority PRIO17", 9),
        ("collect", "TASKOVER", None, None, None, None, 13),
    ]


@pytest.mark.parametrize(
    ("code", "row"),
    [
        ("\tCAF\t.5SEC\n\tTC\tBANKCALL\n\tCADR\tDELAYJOB\n", ("defer", "DELAYJOB", None, None, ".5SEC", None, 2)),
        ("\tTC\tFIXDELAY\n\tDEC\t1500\n", ("defer", "FIXDELAY", None, None, "1500", None, 1)),
        ("\tCA\t2SECS\n\tTC\tVARDELAY\n", ("defer", "VARDELAY", None, None, "2SECS", None, 2)),
        ("\tCAF\tWAKESTAL\n\tTC\tJOBSLEEP\n", ("await_event", "JOBSLEEP", None, "WAKESTAL", None, None, 2)),
        ("\tCAF\tWAKESTAL\n\tTC\tJOBWAKE\n", ("await_event", "JOBWAKE", None, "WAKESTAL", None, "wake", 2)),
        ("\tCAF\tPRIO26\n\tTC\tPRIOCHNG\n", ("step_guard", "PRIOCHNG", None, None, None, "priority PRIO26", 2)),
        ("\tTC\t2PHSCHNG\n\tOCT\t40036\n\tOCT\t234\n", ("step_guard", "2PHSCHNG", "40036 234", None, None, "restart_point", 1)),
        ("\tEXTEND\n\tBZF\tENDOFJOB\n", ("collect", "ENDOFJOB", None, None, None, None, 2)),
        ("\tTC\tKILLTASK\n\tCADR\tZOOM\n", ("cancel", "KILLTASK", "ZOOM", None, None, None, 1)),
    ],
)  # fmt: skip
def test_each_executive_routine_is_a_row(code, row):
    assert _verbs(code) == [row]


def test_values_that_cannot_be_read_are_left_empty():
    # A labelled call can be reached with another value in A; a missing address constant names nothing.
    assert _verbs("\tCAF\t5SEC\nLOOP\tTC\tWAITLIST\n\tEBANK=\tX\n\t2CADR\tTASK\n")[0][2:5] == ("TASK", None, None)
    assert _verbs("\tTC\tWAITLIST\n\tCAF\tZERO\n")[0][2] is None


def test_a_data_word_or_comment_naming_a_routine_is_not_a_request():
    assert executive_requests("WTLTCADR\tGENADR\tWAITLIST\n# TC WAITLIST\nDOALARM\tEQUALS\tENDOFJOB\n") == []


def test_interrupt_switches_after_any_label_or_offset():
    code = "F(MASS)\t\tRELINT\n +2\t\tINHINT\n*ENTER\tINHINT\n+13D\t\tRELINT\n# INHINT\n"
    assert interrupt_switches(code) == [(1, "RELINT"), (2, "INHINT"), (3, "INHINT"), (4, "RELINT")]


def test_a_delay_is_not_a_timeout():
    code = "\tCAF\t5SEC\n\tTC\tTWIDDLE\n\tADRES\tTIG-30\n\tTC\tFIXDELAY\n\tDEC\t50\n"
    rows = [
        (b["bound_kind"], b["construct"], b["literal"], b["symbolic"])
        for b in extract_scarcity_bounds("agc_assembly", code)
    ]
    assert rows == [("delay", "TWIDDLE", "5SEC", True), ("delay", "FIXDELAY", "50", False)]


# --- interrupt-masked regions ---------------------------------------------------------------------------------------


def test_masked_region_keeps_only_calls_made_under_the_mask():
    code = (
        "R\tTC\tBEFORE\n\tINHINT\n\tTC\tS40.8\n\tCAF\tONE\n\tTC\tWAITLIST\n\tEBANK=\tX\n\t2CADR\tLATER\n"
        "\tRELINT\n\tTC\tAFTER\n"
    )
    masked = masked_regions(code)
    assert masked is not None
    assert masked.straight_line
    assert masked.calls == ["S40.8", "WAITLIST"]


def test_masked_region_with_a_branch_or_no_release_is_not_straight_line():
    branched = masked_regions("R\tINHINT\n\tCCS\tA\n\tTC\tX\n\tRELINT\n")
    left_open = masked_regions("R\tINHINT\n\tTC\tX\n")
    assert branched is not None and not branched.straight_line
    assert left_open is not None and not left_open.straight_line


def test_sleeping_hands_over_and_ends_the_mask():
    masked = masked_regions("R\tINHINT\n\tCAF\tWAKE\n\tTC\tJOBSLEEP\n\tTC\tLATER\n")
    assert masked is not None
    assert masked.straight_line
    assert masked.calls == ["JOBSLEEP"]


def test_no_mask_is_none():
    assert masked_regions("R\tRELINT\n\tTC\tX\n") is None


def test_surrender_points():
    assert surrender_points("R\tTC\tINTPRET\n\tCCS\tNEWJOB\n\tTC\tBANKCALL\n\tCADR\tDELAYJOB\n") == [
        "DELAYJOB",
        "INTPRET",
        "NEWJOB",
    ]
    assert surrender_points("R\tTC\tDOWNFLAG\n\tTS\tNEWJOB\n") == []


# --- topology -------------------------------------------------------------------------------------------------------


def _topology(routines: dict[str, str], calls: list[tuple[str, str]], external: list[tuple[str, str]] = []):  # noqa: B006
    code, functions, line, lines = "", [], 1, {}
    for name, body in routines.items():
        text = name + body
        functions.append(
            {
                "name": name,
                "start_line": line,
                "start_idx": len(code),
                "end_idx": len(code) + len(text),
                "hit_vector": {"sync_locks": text.count("INHINT") + text.count("RELINT"), "io": int(name == "CHAN")},
            }
        )
        lines[name] = line
        code += text
        line += text.count("\n")
    annotate_function_lock_scopes("agc_assembly", code, functions)
    files = [{"path": "A.agc", "lang_id": "agc_assembly", "functions": functions}]

    def site(src: str, dst: str, resolution: str) -> dict[str, Any]:
        known = resolution != "external"
        return {
            "src_path": "A.agc", "src_name": src, "src_line": lines[src], "callee": dst, "resolution": resolution,
            "dst_path": "A.agc" if known else None, "dst_name": dst if known else None,
            "dst_line": lines[dst] if known else None, "dst_kind": "function" if known else None,
        }  # fmt: skip

    sites = [site(a, b, "scoped") for a, b in calls] + [site(a, b, "external") for a, b in external]
    flags, summary = compute_yield_topology(files, sites)
    return {key[1]: value for key, value in flags.items()}, summary


def test_masked_reach_stops_where_the_mask_is_lifted_and_skips_scheduled_work():
    flags, summary = _topology(
        {
            "HOLDER": "\tINHINT\n\tTC\tCHAN\n\tTC\tLIFTS\n\tCAF\tONE\n\tTC\tWAITLIST\n\t2CADR\tTASK\n\tRELINT\n",
            "CHAN": "\tWRITE\tCHAN5\n",
            "LIFTS": "\tRELINT\n\tTC\tDEEP\n",
            "DEEP": "\tTC\tQ\n",
            "TASK": "\tTC\tTASKOVER\n",
        },
        [("HOLDER", "CHAN"), ("HOLDER", "LIFTS"), ("HOLDER", "TASK"), ("LIFTS", "DEEP")],
    )
    assert {n for n, f in flags.items() if f["in_critical_section"]} == {"CHAN", "LIFTS"}
    assert summary["counts"]["lock_holders_by_confidence"]["paired_linear"] == 1
    assert summary["counts"]["lock_holders_by_confidence"]["non_acquiring_excluded"] == 1  # LIFTS only releases
    assert summary["critical_section_hazards"] == []  # a channel write is not a network wait


def test_a_routine_that_sleeps_yields_and_a_jump_through_memory_is_not_clean():
    flags, summary = _topology(
        {
            "CALLER": "\tTC\tWAITS\n",
            "WAITS": "\tCAF\t1SEC\n\tTC\tBANKCALL\n\tCADR\tDELAYJOB\n",
            "PURE": "\tTC\tQ\n",
            "JUMPS": "\tTC\tQSAVE\n",
        },
        [("CALLER", "WAITS")],
        external=[("JUMPS", "QSAVE")],
    )
    assert {n for n, f in flags.items() if f["is_interruptible"]} == {"CALLER", "WAITS"}
    assert summary["counts"]["surrender_by_kind"]["yield_call"] == 1
    assert summary["counts"]["yield_free_clean_regions"] == 1
    assert summary["counts"]["yield_free_ambiguous_regions"] == 1


def test_long_lines_stay_linear():
    from pathlib import Path
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from _timing import assert_cpu_below

    code = "INHINT " + " " * 200_000 + "CCS NEWJO\n" + "\tTC\tWAITLIST\n" * 2_000
    assert_cpu_below(lambda: (extract_temporal_verbs("agc_assembly", code), masked_regions(code)), 2.0)
