"""#10069: a path command (INTO / FROM / SEGLENGTH on a parent SEGMENT level) is a hole by name, on the det port and on
the oracle side. Neither models it, and read without the option's position a lone `SEGMENT(parent) INTO(x) SEGMENT(child)`
would put the child's data in x on both, so no proof would differ. Register I5."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import equivalence_cics as ec  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import dli  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.cics_common import Untranslatable  # noqa: E402

# (verb, the options after PCB(1), the option the refusal names)
PATHS = [
    # the one misplaced area: nothing else about the command is unusual
    *[(v, "SEGMENT(P1) INTO(IOA) SEGMENT(C1)", "INTO") for v in ("GU", "GN", "GNP")],
    ("ISRT", "SEGMENT(P1) FROM(IOA) SEGMENT(C1)", "FROM"),
    ("REPL", "SEGMENT(P1) FROM(IOA) SEGMENT(C1)", "FROM"),
    # IBM's path command: an area on each level
    *[(v, "SEGMENT(P1) INTO(IOA) SEGMENT(C1) INTO(IOA)", "INTO") for v in ("GU", "GN", "GNP")],
    ("ISRT", "SEGMENT(P1) FROM(IOA) SEGMENT(C1) FROM(IOA)", "FROM"),
    ("REPL", "SEGMENT(P1) FROM(IOA) SEGMENT(C1) FROM(IOA)", "FROM"),
    # qualified levels, three levels, and an area ahead of every SEGMENT
    ("GU", "SEGMENT(P1) WHERE(F1 = IOA) INTO(IOA) SEGMENT(C1) WHERE(F2 = IOA)", "INTO"),
    ("GN", "SEGMENT(P1) SEGMENT(P2) INTO(IOA) SEGMENT(C1)", "INTO"),
    ("GU", "INTO(IOA) SEGMENT(P1) SEGMENT(C1)", "INTO"),
    ("ISRT", "FROM(IOA) SEGMENT(P1) SEGMENT(C1)", "FROM"),
    # a parent level's length, with the area where it is modelled
    ("GU", "SEGMENT(P1) SEGLENGTH(4) SEGMENT(C1) INTO(IOA)", "SEGLENGTH"),
    ("ISRT", "SEGMENT(P1) SEGLENGTH(4) SEGMENT(C1) FROM(IOA)", "SEGLENGTH"),
]


class Gen:
    cics = object()
    dli_pcbs = None

    def field_expr(self, ref):
        return "dibstat"


def _body(verb: str, options: str) -> str:
    return f"{verb} USING PCB(1) {options}"


def _why(verb: str, option: str) -> str:
    return (
        f"EXEC DLI {verb}: {option} ahead of the last SEGMENT: a path command ({option} on a parent SEGMENT level) "
        "is not modelled (register I5)"
    )


@pytest.mark.parametrize("verb,options,option", PATHS)
def test_the_port_refuses_a_path_command_by_name(verb, options, option):
    with pytest.raises(Untranslatable) as e:
        # the option names and their order are checked before any operand is read, so no program is needed
        dli.command(Gen(), f"EXEC DLI {_body(verb, options)} END-EXEC", "")
    assert str(e.value) == _why(verb, option)


@pytest.mark.parametrize("verb,options,option", PATHS)
def test_the_oracle_side_refuses_it_with_the_same_reason(verb, options, option):
    with pytest.raises(ec.Unsupported) as e:
        ec.translate_dli(_body(verb, options))
    assert str(e.value) == _why(verb, option)


@pytest.mark.parametrize(
    "verb,options",
    [
        # the area on the last level, a WHERE after it (as the burned programs write it), parents naming no area
        ("GU", "SEGMENT(P1) SEGMENT(C1) INTO(IOA)"),
        ("GN", "SEGMENT(P1) WHERE(F1 = IOA) SEGMENT(C1) INTO(IOA) WHERE(F2 = IOA)"),
        ("GNP", "SEGMENT(P1) INTO(IOA) WHERE(F1 = IOA)"),
        ("GNP", "INTO(IOA)"),
        ("ISRT", "SEGMENT(P1) WHERE(F1 = IOA) SEGMENT(C1) FROM(IOA)"),
        ("ISRT", "SEGMENT(P1) SEGMENT(C1) SEGLENGTH(8) FROM(IOA)"),
        ("REPL", "SEGMENT(C1) FROM(IOA)"),
        ("DLET", "SEGMENT(C1) FROM(IOA)"),
        # one SEGMENT is no path: there is no parent level for the area to be on
        ("GU", "INTO(IOA) SEGMENT(C1)"),
        ("ISRT", "FROM(IOA) SEGMENT(C1)"),
    ],
)
def test_a_command_with_no_path_is_still_read(verb, options):
    assert dli.path_refusal(verb, [k for k, _ in dli._clauses(options)]) == ""
    assert ec.translate_dli(_body(verb, options))[0].startswith("CALL 'GGDLIX'")


@pytest.mark.parametrize("verb", ["GHU", "GHN", "GHNP"])
def test_exec_dli_has_no_hold_form_to_reach_a_path_through(verb):
    body = _body(verb, "SEGMENT(P1) INTO(IOA) SEGMENT(C1)")
    with pytest.raises(Untranslatable, match=f"EXEC DLI {verb}: this command is not modelled"):
        dli.command(Gen(), f"EXEC DLI {body} END-EXEC", "")
    with pytest.raises(ec.Unsupported, match=f"EXEC DLI {verb}: not modelled"):
        ec.translate_dli(body)


def test_dlet_takes_one_segment_so_it_has_no_path_form():
    body = _body("DLET", "SEGMENT(P1) SEGMENT(C1) FROM(IOA)")
    with pytest.raises(Untranslatable, match="once for REPL and DLET"):
        dli.command(Gen(), f"EXEC DLI {body} END-EXEC", "")
    with pytest.raises(ec.Unsupported, match="once for REPL and DLET"):
        ec.translate_dli(body)
