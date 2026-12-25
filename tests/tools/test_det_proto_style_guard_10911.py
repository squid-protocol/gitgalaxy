"""A prototype switch only the structured style applies must not be proved in another style (#10911): the earlier
`inline` proofs ran `det_port.py run` in its default dispatch style and reported PROVED for ports without the stage."""

from __future__ import annotations

import inspect
import json
import re
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parents[1]))
sys.path.insert(0, str(TOOLS))

import det_port  # noqa: E402
import proof_sweep  # noqa: E402

from gitgalaxy.tools.cobol_to_java.det import program as P  # noqa: E402


@pytest.mark.parametrize("name", sorted(P.STRUCTURED_ONLY))
def test_structured_only_switch_is_unbuilt_outside_structured(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", f"variants,{name}")
    assert det_port.unbuilt_switches("dispatch") == [name]
    assert det_port.unbuilt_switches("structured") == []


@pytest.mark.parametrize("value", ["", "-inline", "inline,-inline", "variants,ports,beans,enums"])
def test_other_switches_pass_in_every_style(value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", value)
    assert det_port.unbuilt_switches("dispatch") == []


@pytest.mark.parametrize("cmd", ["run", "check"])
def test_det_port_refuses_the_run(
    cmd: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITGALAXY_DET_PROTO", "inline")
    monkeypatch.setattr(sys, "argv", ["det_port.py", cmd, "--work", str(tmp_path / "w")])
    with pytest.raises(SystemExit) as e:
        det_port.main()
    assert e.value.code == 2
    assert "needs --style structured" in capsys.readouterr().err
    assert not (tmp_path / "w").exists()


def test_every_structured_gated_switch_is_listed() -> None:
    """`structured and proto("x")` in the translator: a switch dispatch ports never see."""
    gated = set(re.findall(r'\bstructured and proto\("(\w+)"', inspect.getsource(P)))
    assert gated and gated <= P.STRUCTURED_ONLY


def _sweep_argv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *flags: str) -> list[list[str]]:
    seen: list[list[str]] = []

    def fake_run(argv: list[str], **_: object) -> None:
        seen.append(argv)
        work = Path(argv[argv.index("--work") + 1])
        work.mkdir(parents=True, exist_ok=True)
        row = {"case": "carddemo-readacct", "error": "boom", "translate_seconds": 99999}  # slow failure: retried
        (work / "summary.json").write_text(json.dumps([row]), encoding="utf-8")

    monkeypatch.setattr(proof_sweep.subprocess, "run", fake_run)
    monkeypatch.setattr(proof_sweep, "DET_FLAGS", [])
    monkeypatch.setattr(sys, "argv", ["proof_sweep.py", "--work", str(tmp_path), "--det-only", "--no-ratchet",
                                      "--cases", "carddemo-readacct", *flags])  # fmt: skip
    proof_sweep.main()
    return seen


def test_java_like_sweep_proves_the_structured_profile(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    argvs = _sweep_argv(tmp_path, monkeypatch, "--java-like")
    assert argvs
    for argv in argvs:  # the retry too
        assert argv[argv.index("--style") + 1] == "structured"
        assert {"--typed", "--groups", "--idiomatic"} <= set(argv)


def test_default_sweep_argv_is_unchanged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for argv in _sweep_argv(tmp_path, monkeypatch):
        assert not {"--style", "--typed", "--groups", "--idiomatic"} & set(argv)


@pytest.mark.parametrize("flags", [["--det-only"], ["--no-ratchet"]])
def test_java_like_needs_det_only_without_the_ratchet(
    flags: list[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "argv", ["proof_sweep.py", "--work", str(tmp_path), "--java-like", *flags])
    with pytest.raises(SystemExit) as e:
        proof_sweep.main()
    assert e.value.code == 2
