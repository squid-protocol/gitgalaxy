"""#8427: every tool name a shipped template or Action passes or offers exists at the version that surface installs.

A template installs the hash-pinned release in templates/requirements/, not this checkout, so a command renamed on main
is "command not found" for users until a release carries the new name. The other way round, a pipeline written for an older
release keeps passing that release's names, so the Action and the GitLab templates take both.
"""

import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from gitgalaxy.cli import GROUPS

ROOT = Path(__file__).resolve().parents[2]

# [project.scripts] of each release the lockfiles may pin. Recorded here because a CI checkout has no tags;
# test_recorded_scripts_match_the_tag checks it wherever the tag exists. Add the new release when the pin moves.
RELEASED_SCRIPTS = {
    "2.11.0": frozenset(
        """galaxyscope blast vault-sentinel supply-chain-firewall xray-inspector pii-leak-hunter
        terabyte-log-scanner api-network-map cobol-refractor cobol-to-java batch-test-harness cobol-compiler-forge
        cobol-dag-architect cobol-etl-unpacker cobol-graveyard-finder cobol-jcl-forge cobol-microservice-slicer
        cobol-schema-forge cobol-system-limits""".split()
    ),
    "2.14.2": frozenset({"gitgalaxy"}),
    "2.14.3": frozenset({"gitgalaxy"}),
    "2.14.4": frozenset({"gitgalaxy"}),
}
# What `gitgalaxy` runs in each of those releases that has it, as far as the templates use it.
RELEASED_SUBCOMMANDS = {
    "2.14.2": frozenset(
        {"scan", "check secrets", "check binaries", "check imports", "check apis", "logs pii", "logs search"}
    ),
    "2.14.3": frozenset(
        {"scan", "check secrets", "check binaries", "check imports", "check apis", "logs pii", "logs search"}
    ),
    "2.14.4": frozenset(
        {"scan", "check secrets", "check binaries", "check imports", "check apis", "logs pii", "logs search"}
    ),
}

# Surfaces that install the pinned release.
PINNED = [
    "templates/scan.yml",
    "templates/github/gitgalaxy-pipeline.yml",
    "templates/gitlab/scan.yml",
    "templates/azure/azure-pipelines.yml",
    "templates/bitbucket/bitbucket-pipelines.yml",
]
# Runs the Action with `version: local`, so it gets this checkout's commands.
LOCAL = ".github/workflows/gitgalaxy.yml"
# Shipped files whose input descriptions and comments say what to pass; globbed so a new template is covered.
DESCRIBED = ["action.yml", *sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "templates").rglob("*.yml"))]

PIN = re.compile(r"^gitgalaxy==(\S+)", re.M)
ACTION_TOOL = re.compile(r"^[ \t]*tool:[ \t]*['\"]?([a-z][a-z0-9-]*(?: [a-z][a-z0-9-]*)?)", re.M)
GITLAB_DEFAULT_TOOL = re.compile(r"^\s*tool:\n(?:\s*description:.*\n)?\s*default:\s*['\"]([a-z0-9 -]+)", re.M)
SUBCOMMAND = re.compile(
    r"^\s*(?:-\s+)?(?:script:\s+)?gitgalaxy ((?:check|logs|cobol) [a-z-]+|[a-z]+)(?=\s+[.$\-\"'])", re.M
)


# Commands of v2.13.0 and v2.14.0 that the pinned release may lack. After those, #12084 made every tool a `gitgalaxy`
# subcommand, so no release adds another name here.
LATER_NAMES = frozenset({"import-policy-gate", "log-scanner"})


def _known_names():
    return LATER_NAMES.union(*RELEASED_SCRIPTS.values())


def _local_tools():
    """What `tool:` may say when the Action installs this checkout: a `gitgalaxy` subcommand."""
    return {"scan"} | {f"{group} {tool}" for group, (_about, tools) in GROUPS.items() for tool in tools}


def _pinned_version():
    versions = {
        PIN.search((ROOT / "templates/requirements" / f"{n}.txt").read_text())[1] for n in ("core", "yaml", "full")
    }
    assert len(versions) == 1, versions
    return versions.pop()


def _tool_names(text):
    """Tool names a surface passes: Action `tool:` values, the GitLab input default, and shell command lines."""
    known = _known_names()
    # a command line: optionally "- " and/or "script: ", then a console-script name followed by its arguments
    command = re.compile(
        r"^\s*(?:-\s+)?(?:script:\s+)?(" + "|".join(map(re.escape, sorted(known))) + r")(?=\s+[.$\-\"'])", re.M
    )
    found = set(ACTION_TOOL.findall(text)) | set(GITLAB_DEFAULT_TOOL.findall(text))
    return found | set(command.findall(text)) | set(SUBCOMMAND.findall(text))


def _runnable(version):
    """What a surface may name at this release: its programs, or its `gitgalaxy` subcommands."""
    return RELEASED_SUBCOMMANDS.get(version) or RELEASED_SCRIPTS[version]


def _descriptions(node):
    """Every `description:` string anywhere in a parsed YAML document."""
    if isinstance(node, dict):
        own = [node["description"]] if isinstance(node.get("description"), str) else []
        return own + [d for value in node.values() for d in _descriptions(value)]
    if isinstance(node, list):
        return [d for value in node for d in _descriptions(value)]
    return []


def _comment_blocks(text):
    """Each run of consecutive full-line comments, as one string."""
    return [m[0] for m in re.finditer(r"(?:^[ \t]*#.*(?:\n|\Z))+", text, re.M)]


def _uninstalled(prose, version):
    """Command names in prose that the given release does not install."""
    # `.galaxyscope.yaml` and its `galaxyscope:` section are not the old command
    # `gitgalaxy` is also a command, but in prose it is the package's name, so it is not looked for
    names = _known_names() - RELEASED_SCRIPTS[version] - {"gitgalaxy"}
    return {n for n in names if re.search(rf"(?<![\w.-]){re.escape(n)}(?![\w:-])", prose)}


@pytest.mark.parametrize("rel", DESCRIBED)
def test_descriptions_offer_only_what_the_pinned_release_installs(rel):
    import yaml

    version = _pinned_version()
    text = (ROOT / rel).read_text(encoding="utf-8")
    for description in _descriptions(list(yaml.safe_load_all(text))):
        missing = _uninstalled(description, version)
        assert not missing, f"{rel}: a description offers {sorted(missing)}, not installed by v{version}"
    for block in _comment_blocks(text):
        # a comment may name an uninstalled command only to say that it is unreleased
        if "unreleased" not in block:
            missing = _uninstalled(block, version)
            assert not missing, f"{rel}: a comment offers {sorted(missing)}, not installed by v{version}"


def test_the_description_check_reads_descriptions_and_comments():
    assert {"action.yml", "templates/scan.yml", "templates/gitlab/scan.yml"} <= set(DESCRIBED)
    assert _descriptions([{"inputs": {"tool": {"description": "x"}}}, [{"description": "y"}]]) == ["x", "y"]
    assert _comment_blocks("# a\n  # b\nk: v  # c\n# d") == ["# a\n  # b\n", "# d"]
    prose = "(vault-sentinel, import-policy-gate). supply-chain-firewall, Blast Radius"
    assert _uninstalled(prose, "2.11.0") == {"import-policy-gate"}
    assert _uninstalled("put it under `galaxyscope:` in .galaxyscope.yaml", "2.14.2") == set()
    assert _uninstalled("run galaxyscope on it", "2.14.2") == {"galaxyscope"}


@pytest.mark.parametrize("rel", PINNED)
def test_template_tools_exist_at_the_pinned_release(rel):
    version = _pinned_version()
    assert version in RELEASED_SCRIPTS, f"record the [project.scripts] of v{version} in RELEASED_SCRIPTS"
    names = _tool_names((ROOT / rel).read_text(encoding="utf-8"))
    assert names, f"{rel}: no tool name found; the patterns no longer match this file"
    missing = names - _runnable(version)
    assert not missing, f"{rel} passes {sorted(missing)}, which the pinned v{version} does not install"


def test_the_patterns_see_every_way_a_template_names_a_tool():
    text = "  tool: 'a-b'\n    - script: import-policy-gate .\n      - supply-chain-firewall .\n  galaxyscope . --x\n"
    assert _tool_names(text) == {"a-b", "import-policy-gate", "supply-chain-firewall", "galaxyscope"}
    text = "  tool: 'check secrets'\n    - script: gitgalaxy check imports . $X\n      - gitgalaxy logs pii .\n  gitgalaxy scan . --x\n"
    assert _tool_names(text) == {"check secrets", "check imports", "logs pii", "scan"}


def test_action_default_tool_exists_at_the_pinned_release():
    text = (ROOT / "action.yml").read_text(encoding="utf-8")
    default = re.search(r"^  tool:\n(?:    .*\n)*?    default: '([a-z0-9 -]+)'", text, re.M)[1]
    assert default in _runnable(_pinned_version())


def test_local_workflow_tools_exist_in_this_checkout():
    names = set(re.findall(r"^[ \t]*tool:[ \t]*(.+?)[ \t]*$", (ROOT / LOCAL).read_text(encoding="utf-8"), re.M))
    assert names and names <= _local_tools(), names - _local_tools()


@pytest.mark.parametrize("version", sorted(RELEASED_SCRIPTS))
def test_recorded_scripts_match_the_tag(version):
    shown = subprocess.run(  # noqa: S603
        ["git", "show", f"v{version}:pyproject.toml"],  # noqa: S607
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if shown.returncode:
        pytest.skip(f"tag v{version} is not in this checkout")
    assert frozenset(tomllib.loads(shown.stdout)["project"]["scripts"]) == RELEASED_SCRIPTS[version]


# What a caller may pass -> what runs where `gitgalaxy` has subcommands, and where each tool is its own program.
BOTH_NAMES = [
    ("scan", "gitgalaxy scan", "galaxyscope"),
    ("galaxyscope", "gitgalaxy scan", "galaxyscope"),
    ("blast", "gitgalaxy scan", "galaxyscope"),
    ("check secrets", "gitgalaxy check secrets", "vault-sentinel"),
    ("vault-sentinel", "gitgalaxy check secrets", "vault-sentinel"),
    ("xray-inspector", "gitgalaxy check binaries", "xray-inspector"),
    ("check imports", "gitgalaxy check imports", "supply-chain-firewall"),
    ("supply-chain-firewall", "gitgalaxy check imports", "supply-chain-firewall"),
    ("import-policy-gate", "gitgalaxy check imports", "supply-chain-firewall"),
    ("api-network-map", "gitgalaxy check apis", "api-network-map"),
    ("pii-leak-hunter", "gitgalaxy logs pii", "pii-leak-hunter"),
    ("terabyte-log-scanner", "gitgalaxy logs search", "terabyte-log-scanner"),
    ("cobol-to-java", "gitgalaxy cobol to-java", "cobol-to-java"),
    ("batch-test-harness", "gitgalaxy cobol test-batch", "batch-test-harness"),
    ("calls", "gitgalaxy calls", None),
]


def _run_script(rel):
    """The shell that picks and runs the tool, as the Action or the GitLab template ships it."""
    import yaml

    docs = list(yaml.safe_load_all((ROOT / rel).read_text(encoding="utf-8")))
    if rel == "action.yml":
        return next(s["run"] for s in docs[0]["runs"]["steps"] if s["name"] == "Execute GitGalaxy Tool")
    script = docs[1]["gitgalaxy_scan"]["script"]
    start = next(i for i, step in enumerate(script) if "GG_NOW=" in step)
    return "\n".join(script[start:])


@pytest.mark.skipif(sys.platform != "linux", reason="runs the Linux CI steps in bash; on Windows `bash` is WSL")
@pytest.mark.parametrize("version", sorted(RELEASED_SCRIPTS))
@pytest.mark.parametrize("rel", ["action.yml", "templates/scan.yml", "templates/gitlab/scan.yml"])
def test_old_and_new_names_run_on_either_release(rel, version, tmp_path):
    programs = tmp_path / "bin"
    programs.mkdir()
    for name in RELEASED_SCRIPTS[version]:
        (programs / name).write_text('#!/bin/sh\necho "RAN ${0##*/} $*"\n')
        (programs / name).chmod(0o755)
    script = _run_script(rel)
    for passed, new, old in BOTH_NAMES:
        expected = new if version in RELEASED_SUBCOMMANDS else old
        if expected is None:
            continue
        env = {"PATH": f"{programs}:{os.defpath}"}
        for prefix in ("GG", "GALAXY_ACT"):
            env |= {f"{prefix}_TOOL": passed, f"{prefix}_TARGET": ".", f"{prefix}_ARGS": "--config x.yaml"}
        done = subprocess.run(["bash", "-euc", script], env=env, capture_output=True, text=True)  # noqa: S603, S607
        assert f"RAN {expected} . --config x.yaml" in done.stdout.splitlines(), (passed, done.stdout, done.stderr)


@pytest.mark.parametrize("rel", ["templates/azure/azure-pipelines.yml", "templates/bitbucket/bitbucket-pipelines.yml"])
def test_the_import_gate_job_installs_a_yaml_reader(rel):
    """Without PyYAML the gate ignores .galaxyscope.yaml, block list included, and passes."""
    text = (ROOT / rel).read_text(encoding="utf-8")
    job = text[text.index("Import Policy Gate'") : text.index("gitgalaxy check imports")]
    assert "gg-pin:yaml" in job and "gg-pin:core" not in job
