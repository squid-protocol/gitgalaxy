"""#12084: `gitgalaxy` is the only installed command, and everything it lists runs."""

import importlib.util
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from gitgalaxy import cli

ROOT = Path(__file__).resolve().parents[2]
FORWARDED = {"scan": cli.SCAN[0]} | {
    f"{group} {tool}": module
    for group, (_about, tools) in cli.GROUPS.items()
    for tool, (module, _help) in tools.items()
}


def test_gitgalaxy_is_the_only_installed_command():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["scripts"] == {"gitgalaxy": "gitgalaxy.cli:main"}


@pytest.mark.parametrize("name", sorted(FORWARDED))
def test_a_forwarded_command_names_a_real_module(name):
    assert importlib.util.find_spec(FORWARDED[name]) is not None


@pytest.mark.parametrize("name", ["scan", "check secrets", "logs search", "cobol to-java"])
def test_a_forwarded_command_shows_its_own_name_in_its_usage(name, monkeypatch, capsys):
    monkeypatch.setattr("gitgalaxy.licensing.enforce_licensing_guard", lambda *_a, **_k: None)
    with pytest.raises(SystemExit) as stopped:
        cli.main([*name.split(), "--help"])
    assert stopped.value.code == 0
    assert f"usage: gitgalaxy {name} " in capsys.readouterr().out


def test_forwarding_passes_the_arguments_and_the_result_and_restores_argv(monkeypatch):
    seen = {}

    class Module:
        @staticmethod
        def main():
            seen["argv"] = list(sys.argv)
            return 7

    monkeypatch.setattr(cli.importlib, "import_module", lambda name: seen.update(module=name) or Module)
    before = list(sys.argv)
    assert cli.main(["check", "imports", ".", "--config", "x.yaml"]) == 7
    assert seen["module"] == cli.GROUPS["check"][1]["imports"][0]
    assert seen["argv"] == ["gitgalaxy check imports", ".", "--config", "x.yaml"]
    assert sys.argv == before


@pytest.mark.parametrize(
    "args", [["check"], ["check", "nothing"], ["galaxyscope", "."], ["blast"], ["neighbourhood"], []]
)
def test_an_unknown_or_missing_command_exits_2(args):
    with pytest.raises(SystemExit) as stopped:
        cli.main(args)
    assert stopped.value.code == 2


def test_the_help_lists_every_command(capsys):
    with pytest.raises(SystemExit) as stopped:
        cli.main(["--help"])
    assert stopped.value.code == 0
    out = capsys.readouterr().out
    for name in (
        "scan",
        "change",
        "calls",
        "reach",
        "libraries",
        "activity",
        "evolution",
        "similar",
        "assess",
        *cli.GROUPS,
    ):
        assert re.search(rf"^    {name}\b", out, re.M), name


def test_a_sensor_does_not_import_the_scan_engine():
    """It takes over a second. `check` and `logs` have modules of their own too."""
    code = "import sys; from gitgalaxy.cli import main\ntry: main(['calls', '--help'])\nexcept SystemExit: pass\nassert 'gitgalaxy.galaxyscope' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, cwd=ROOT)  # noqa: S603
