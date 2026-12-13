import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import phase_ab  # noqa: E402


def test_parse_python_specs_maps_leg_to_interpreter():
    got = phase_ab.parse_python_specs(["a=/opt/py39/bin/python", "b=/opt/py311/bin/python"], ["a", "b"])
    assert got == {"a": "/opt/py39/bin/python", "b": "/opt/py311/bin/python"}


@pytest.mark.parametrize("spec", ["a", "a=", "=/x/python", "zzz=/x/python"])
def test_parse_python_specs_rejects_bad_specs(spec):
    with pytest.raises(ValueError):
        phase_ab.parse_python_specs([spec], ["a", "b"])


def _fake_run(calls):
    def run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout="PIPELINE_SUCCESS: 3 files mapped in 1.5s\n", stderr="")

    return run


def test_run_uses_the_leg_interpreter(tmp_path, monkeypatch):
    calls: list = []
    monkeypatch.setattr(phase_ab.subprocess, "run", _fake_run(calls))
    phase_ab._run(tmp_path, tmp_path, tmp_path / "o", None, "/opt/py39/bin/python")
    assert calls[-1][0] == "/opt/py39/bin/python"


def test_run_defaults_to_the_current_interpreter(tmp_path, monkeypatch):
    calls: list = []
    monkeypatch.setattr(phase_ab.subprocess, "run", _fake_run(calls))
    _text, parsed = phase_ab._run(tmp_path, tmp_path, tmp_path / "o")
    assert calls[-1][0] == sys.executable
    assert parsed["wall"] == 1.5


_CHART = """\
 3.00s | ██████ | Cartography_Mode_B_Braces_c (Avg: 1.00ms/file)
 2.00s | ████ | Cartography_Mode_B_Braces_csharp
 1.50s | ███ | 5_Optical_Detector
 0.50s | █ | Other_Rule
"""


def test_sum_phase_totals_every_matching_line():
    lines = phase_ab._parse(_CHART)["lines"]
    assert phase_ab._sum_phase(lines, "Cartography_Mode_B") == 5.0
    assert phase_ab._sum_phase(lines, "Nope") is None


def test_ambiguous_phase_still_unresolved_but_sum_resolves():
    parsed = phase_ab._parse(_CHART)
    assert phase_ab._match_phase(parsed["phases"], "Cartography_Mode_B") is None
    assert phase_ab._sum_phase(parsed["lines"], "Cartography_Mode_B") == 5.0
