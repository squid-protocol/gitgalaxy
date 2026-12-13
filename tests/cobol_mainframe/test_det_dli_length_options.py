"""#10069: KEYLENGTH and FIELDLENGTH on EXEC DLI are translation holes by name, on the det port and on the oracle side.

IBM, IMS 13 Application Programming APIs (SC19-3647-04), EXEC DLI commands: GU, GN, GNP and ISRT take both options
(FIELDLENGTH: the length of the field value in a WHERE; KEYLENGTH: the length of a KEYS concatenated key); POS takes
FIELDLENGTH; REPL and DLET take neither. Register I5."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("tree_sitter_language_pack")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import equivalence_cics as ec  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import dli  # noqa: E402
from gitgalaxy.tools.cobol_to_java.det.cics_common import Untranslatable  # noqa: E402

FIELD_WHY = "FIELDLENGTH: a stated length of a WHERE field value is not modelled"
KEY_WHY = "KEYLENGTH: it is the length of a KEYS concatenated key, and KEYS is not modelled"

# the options of one command, after PCB(1) and before INTO / FROM; the reasons its refusal must give
SHAPES = [
    ("SEGMENT(S1) WHERE(F1 = IOA) FIELDLENGTH(4)", [FIELD_WHY]),
    ("SEGMENT(S1) WHERE(F1 = IOA) FIELDLENGTH(LENGTH OF IOA)", [FIELD_WHY]),
    ("SEGMENT(S1) WHERE(F1 = IOA) FIELDLENGTH(24,8)", [FIELD_WHY]),
    ("SEGMENT(S1) fieldlength (4)", [FIELD_WHY]),
    ("SEGMENT(S1) KEYLENGTH(4)", [KEY_WHY]),
    ("SEGMENT(S1) KEYS(IOA) KEYLENGTH(4)", [KEY_WHY]),
    ("SEGMENT(S1) KEYS(IOA) KEYLENGTH(4) SEGMENT(S2) WHERE(F1 = IOA) FIELDLENGTH(4)", [FIELD_WHY, KEY_WHY]),
]


def _command(verb: str, options: str) -> str:
    area = "INTO" if verb.startswith("G") else "FROM"
    return f"EXEC DLI {verb} USING PCB(1) {options} {area}(IOA) END-EXEC"


def _refusal(verb: str, options: str) -> str:
    class Gen:
        cics = object()
        dli_pcbs = None

        def field_expr(self, ref):
            return "dibstat"

    with pytest.raises(Untranslatable) as e:
        # the option names are checked before any operand is read, so no program is needed
        dli.command(Gen(), _command(verb, options), "")
    return str(e.value)


@pytest.mark.parametrize("verb", ["GU", "GN", "GNP", "ISRT"])
@pytest.mark.parametrize("options,reasons", SHAPES)
def test_each_command_ibm_gives_a_length_option_refuses_it_with_its_reason(verb, options, reasons):
    said = _refusal(verb, options)
    assert said.startswith(f"EXEC DLI {verb} ") and "register I5" in said
    for why in (FIELD_WHY, KEY_WHY):
        assert (why in said) == (why in reasons), said


@pytest.mark.parametrize("verb", ["REPL", "DLET"])
@pytest.mark.parametrize("option", ["FIELDLENGTH", "KEYLENGTH"])
def test_repl_and_dlet_refuse_the_option_by_name_without_an_ibm_reason(verb, option):
    said = _refusal(verb, f"SEGMENT(S1) {option}(4)")
    assert said.startswith(f"EXEC DLI {verb} {option}: only ") and FIELD_WHY not in said and KEY_WHY not in said


@pytest.mark.parametrize(
    "command", ["SCHD PSB(P1) KEYLENGTH(4)", "TERM FIELDLENGTH(4)", "POS USING PCB(1) FIELDLENGTH(4)"]
)
def test_the_other_commands_stay_holes(command):
    class Gen:
        cics = object()
        dli_pcbs = None

        def field_expr(self, ref):
            return "dibstat"

    with pytest.raises(Untranslatable, match=f"EXEC DLI {command.split()[0]}"):
        dli.command(Gen(), f"EXEC DLI {command} END-EXEC", "")


@pytest.mark.parametrize("verb", ["GU", "GN", "GNP", "ISRT", "REPL", "DLET"])
@pytest.mark.parametrize("option", ["FIELDLENGTH", "KEYLENGTH"])
def test_the_oracle_side_refuses_the_option_by_name(verb, option):
    body = _command(verb, f"SEGMENT(S1) {option}(4)").removeprefix("EXEC DLI ").removesuffix(" END-EXEC")
    with pytest.raises(ec.Unsupported, match=f"EXEC DLI {verb} {option}"):
        ec.translate_dli(body)
