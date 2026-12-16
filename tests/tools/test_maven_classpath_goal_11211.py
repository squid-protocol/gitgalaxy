"""#11211: Ports Compile asked for `dependency:build-classpath` by its short form, so Maven resolved the plugin prefix
on every estate build; slow runs spent 8.5 min per build and tripped the CI cap report. The goal is now written once, by
its full coordinates (`maven_exe.DEPENDENCY_CLASSPATH_GOAL`)."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import ports_compile_check as pcc  # noqa: E402
from maven_exe import DEPENDENCY_CLASSPATH_GOAL  # noqa: E402

SHORT_GOAL = "dependency:build-classpath"
# Builds of a third party's project, run by hand: its own plugin version applies.
SHORT_GOAL_ALLOWED = {"devin_port.py", "scip_callgraph.py", "thirdparty_port.py"}


def test_the_goal_is_fully_qualified_at_the_spring_boot_managed_version():
    group, artifact, version, goal = DEPENDENCY_CLASSPATH_GOAL.split(":")
    assert (group, artifact, goal) == ("org.apache.maven.plugins", "maven-dependency-plugin", "build-classpath")
    assert version == "3.6.1"  # managed by spring-boot-dependencies 3.2.4, the generated project's parent


def test_estate_build_uses_the_goal_and_times_both_phases(monkeypatch, tmp_path, capsys):
    seen: list[list[str]] = []

    def maven(project: Path, args: list[str], offline: bool, log: Path) -> tuple[bool, str]:
        seen.append(args)
        (tmp_path / "classpath.txt").write_text("a.jar\n", encoding="utf-8")
        return True, ""

    monkeypatch.setattr(pcc, "generate", lambda *_: tmp_path / "project")
    monkeypatch.setattr(pcc.cx, "maven", maven)
    classes, classpath, errors = pcc.estate("carddemo", None, tmp_path, False)
    assert (classes, classpath, errors) == (tmp_path / "project" / "target" / "classes", "a.jar", "")
    assert seen[0][:2] == ["compile", DEPENDENCY_CLASSPATH_GOAL]
    assert "carddemo: generate 0s, maven 0s" in capsys.readouterr().out


def test_no_tool_asks_for_the_classpath_by_the_short_form():
    short = {
        path.name
        for path in TOOLS.glob("*.py")
        if not path.name.startswith("test_")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Constant) and node.value == SHORT_GOAL
    }
    assert short == SHORT_GOAL_ALLOWED  # both ways: a new use fails, and so does a stale allowance
