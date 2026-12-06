# ruff: noqa: S101
"""#3322: every tool that pins a Python version agrees with the 3.11 floor."""

import re
import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


def _cfg():
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def test_requires_python_is_311():
    assert _cfg()["project"]["requires-python"] == ">=3.11"


def test_ruff_targets_311():
    assert _cfg()["tool"]["ruff"]["target-version"] == "py311"


def test_mypy_targets_311():
    assert _cfg()["tool"]["mypy"]["python_version"] == "3.11"


WORKFLOWS = PYPROJECT.parent / ".github" / "workflows"
AUDITS = PYPROJECT.parent / "tests"


def _version_tuple(text):
    major, minor = text.split(".")[:2]
    return int(major), int(minor)


def test_workflow_python_pins_are_at_or_above_the_floor():
    # `3.x` (deploy-docs) and `${{ matrix... }}` expressions carry no literal version; skip them.
    pin = re.compile(r"python-version:\s*[\"']?(\d+\.\d+)[\"']?\s*(?:#.*)?$", re.MULTILINE)
    below = [
        f"{path.name}: {match.group(0).strip()}"
        for path in sorted(WORKFLOWS.glob("*.yml"))
        for match in pin.finditer(path.read_text(encoding="utf-8"))
        if _version_tuple(match.group(1)) < (3, 11)
    ]
    assert not below, below


def test_no_tool_override_targets_below_the_floor():
    override = re.compile(r"(?:--target-version[ =]py3(\d+)|--python-version[ =]3\.(\d+))")
    files = [*WORKFLOWS.glob("*.yml"), *AUDITS.glob("*_audit.py")]
    below = [
        f"{path.name}: {match.group(0)}"
        for path in files
        for match in override.finditer(path.read_text(encoding="utf-8"))
        if int(match.group(1) or match.group(2)) < 11
    ]
    assert not below, below


DOCS = ("README.md", "CONTRIBUTING.md", "gitgalaxy/README.md")


def test_docs_state_the_floor():
    spec = _cfg()["project"]["requires-python"]
    floor = _version_tuple(spec.lstrip(">="))
    stated = re.compile(rf"Python {floor[0]}\.{floor[1]} or newer")
    lower = re.compile(r"Python (\d+)\.(\d+)(?:\+| or newer)")
    for name in DOCS:
        text = (PYPROJECT.parent / name).read_text(encoding="utf-8")
        assert stated.search(text), f"{name} does not state the Python {floor} floor"
        below = [m.group(0) for m in lower.finditer(text) if (int(m.group(1)), int(m.group(2))) < floor]
        assert not below, (name, below)
