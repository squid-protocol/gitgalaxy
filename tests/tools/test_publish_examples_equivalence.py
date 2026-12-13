"""publish_examples.build_equivalence: a stub whose Java side never ran, and a batch case proven on SYSOUT alone."""

from __future__ import annotations

import json
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import publish_examples as pe  # noqa: E402


def _report(path: Path, report: dict, md: bool) -> None:
    path.mkdir(parents=True)
    (path / "report.json").write_text(json.dumps(report), encoding="utf-8")
    if md:
        (path / "report.md").write_text("# run\n", encoding="utf-8")


def test_sysout_cell() -> None:
    assert pe.sysout_cell({"java_failed": True}) == "the Java side did not build or run"
    assert pe.sysout_cell({"sysout": {"compared": True, "lines": 52, "equal": 52}}) == "52 / 52"
    assert pe.sysout_cell({"outputs": {}}) == "-"


def test_failed_stub_and_sysout_only_case_publish(tmp_path: Path, monkeypatch) -> None:
    cases = tmp_path / "cases"
    case_dir = cases / "toy-readcard"
    (case_dir / "port").mkdir(parents=True)
    (case_dir / "port" / "ToyService.java").write_text("class ToyService {}\n", encoding="utf-8")
    case = {"program": "TOY", "program_source": "app/cbl/TOY.cbl", "corpus": "toy-corpus", "job": "J", "step": "S"}
    (case_dir / "case.json").write_text(json.dumps(case), encoding="utf-8")
    fake_eq = types.SimpleNamespace(CASES=cases, load_case=lambda name: case, __file__=str(tmp_path / "eq.py"))
    monkeypatch.setitem(sys.modules, "equivalence", fake_eq)
    monkeypatch.setattr(pe.mc, "select", lambda names: [{"url": "https://example.invalid/toy"}])

    finished = tmp_path / "finished"
    sysout = {"compared": True, "lines": 52, "equal": 52}
    _report(finished / "toy-readcard" / "ported", {"proven": True, "outputs": {}, "sysout": sysout}, md=True)
    # the stub's Java side did not build (no MQ runtime): report.json, no report.md
    _report(finished / "toy-readcard" / "generated", {"proven": False, "java_failed": True, "outputs": {},
                                                       "feedback": "ClassNotFoundException: DetMq"}, md=False)  # fmt: skip

    (res,) = pe.build_equivalence(tmp_path / "out", tmp_path / "work", finished)
    dest = tmp_path / "out" / "equivalence" / "toy-readcard"
    assert res["tally"] == {"ported": (0, 0), "generated": (0, 0)}
    assert "DetMq" in (dest / "report_generated.md").read_text()
    readme = (dest / "README.md").read_text()
    assert "| **0 / 0** | 52 / 52 |" in readme
    assert "| 0 / 0 | the Java side did not build or run |" in readme
