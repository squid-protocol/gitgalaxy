"""#11193: the PSB name an EXEC DLI SCHD hands IMS reaches the oracle stub and is compared."""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

import equivalence_cics  # noqa: E402
import equivalence_cics_compare  # noqa: E402

PSB = b"PSBPAUTB".hex().upper()


@pytest.mark.parametrize(
    ("body", "nodh", "operand", "length"),
    [
        ("SCHD PSB((PSB-NAME))", 0, "BY REFERENCE PSB-NAME", "BY VALUE LENGTH OF PSB-NAME"),
        ("SCHD PSB((PSB-NAME)) NODHABEND", 1, "BY REFERENCE PSB-NAME", "BY VALUE LENGTH OF PSB-NAME"),
        ("SCHD PSB('psbpautb')", 0, "BY CONTENT 'PSBPAUTB'", "BY VALUE 8"),
        ("SCHD PSB(PSBPAUTB) NODHABEND", 1, "BY CONTENT 'PSBPAUTB'", "BY VALUE 8"),
    ],
)
def test_every_schd_form_passes_the_psb_name(body, nodh, operand, length):
    lines = equivalence_cics.translate_dli(body)
    assert [s.strip() for s in lines] == [
        f"CALL 'GGDLIPSB' USING {operand}",
        length,
        f"CALL 'GGDLISCHD' USING BY REFERENCE DIBSTAT BY VALUE {nodh}",
    ]


def _event(psbs):
    res = {"events": [], "screens": [], "text": [], "dli": {"DB": b"\x01"}}
    if psbs is not None:
        res["dli_psbs"] = psbs
    return [e for e in equivalence_cics_compare.cobol_events(res) if e["event"] == "DLI-DBS"]


@pytest.mark.parametrize(
    ("cobol", "java"),
    [
        ([PSB], ["58" + PSB[2:]]),
        ([PSB], []),
        ([], [PSB]),
        ([PSB, "41"], ["41", PSB]),
    ],
)
def test_a_different_psb_list_is_a_difference(cobol, java):
    bad = equivalence_cics_compare.compare_events(_event(cobol), _event(java))
    assert [f["field"] for d in bad["diffs"] for f in d["fields"]] == ["psbs"]


@pytest.mark.parametrize(("cobol", "java"), [([PSB], [PSB]), (None, []), ([], None)])
def test_the_same_psb_list_is_no_difference(cobol, java):
    assert equivalence_cics_compare.compare_events(_event(cobol), _event(java))["diffs"] == []
