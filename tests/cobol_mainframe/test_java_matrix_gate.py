"""The compile workflow's diff gate (java_target_matrix.py --same-as): two generated
trees compare equal after the run timestamps are blanked, and any real difference --
a changed, missing or extra file -- is reported, so the build runs."""

import importlib.util
from pathlib import Path

import pytest
import yaml

_SPEC = importlib.util.spec_from_file_location(
    "java_target_matrix", Path(__file__).resolve().parents[1] / "tools" / "java_target_matrix.py"
)
matrix = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(matrix)


def _tree(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_timestamps_are_blanked_and_identical_trees_compare_equal(tmp_path):
    a = _tree(tmp_path / "a", {"audit.txt": "from x_gitgalaxy_clean_20260925_120000 ok", "S.java": "class S {}"})
    b = _tree(tmp_path / "b", {"audit.txt": "from x_gitgalaxy_clean_20260925_130501 ok", "S.java": "class S {}"})
    assert matrix._same_tree(a, b) == ["audit.txt"]
    matrix.normalize(a)
    matrix.normalize(b)
    assert (a / "audit.txt").read_text(encoding="utf-8") == "from x_gitgalaxy_clean_TIMESTAMP ok"
    assert matrix._same_tree(a, b) == []


def test_changed_missing_and_extra_files_are_differences(tmp_path):
    a = _tree(tmp_path / "a", {"p/A.java": "a", "p/B.java": "b", "p/q/C.java": "c"})
    b = _tree(tmp_path / "b", {"p/A.java": "a", "p/B.java": "B!", "p/q/D.java": "d"})
    assert sorted(matrix._same_tree(a, b)) == ["p/B.java", "p/q/C.java", "p/q/D.java"]


def test_only_what_the_build_reads_needs_a_compile():
    for rel in ("src/main/java/p/A.java", "src/main/resources/application.yml", "pom.xml", "build.gradle",
                "settings.gradle.kts", "gradle.properties", "gradle/wrapper/gradle-wrapper.properties"):  # fmt: skip
        assert matrix.build_input(rel), rel
    for rel in ("ai_agent_jobs/P_port_ticket.json", "migration_worklist.md", "traceability.json",
                "java_migration_audit.txt", "guardrail_baseline.json"):  # fmt: skip
        assert not matrix.build_input(rel), rel


def test_a_kept_base_generation_is_reused_and_an_incomplete_one_is_not(tmp_path):
    tree = _tree(tmp_path / "work" / "base_scan", {"java_default/pom.xml": "<p/>", "estate/X.cbl": "big corpus copy"})
    cache = tmp_path / "cache"
    assert matrix._cached(cache, "base_scan") is None
    matrix._keep(cache, tree)
    kept = matrix._cached(cache, "base_scan")
    assert kept == cache / "base_scan" and (kept / "java_default/pom.xml").is_file()
    assert not (kept / "estate").exists()  # only the projects are kept, not the corpus copy
    (kept / ".complete").unlink()
    assert matrix._cached(cache, "base_scan") is None


def _fake_generations(monkeypatch, fail=None):
    """Replace the generation subprocess: each call writes one project; returns the sides run."""
    ran = []

    def run(cmd, **kwargs):
        out = Path(cmd[cmd.index("--work") + 1])
        ran.append(out.name)
        _tree(out, {"java_default/pom.xml": "<project/>"})
        return matrix.subprocess.CompletedProcess(cmd, int(out.name == fail), "", "boom")

    monkeypatch.setattr(matrix.subprocess, "run", run)
    return ran


def test_a_checkout_that_is_its_own_base_generates_each_path_once(tmp_path, monkeypatch, capsys):
    """#12728: main's seeding run passes its own checkout as the base and generated everything twice."""
    ran = _fake_generations(monkeypatch)
    cache = tmp_path / "cache"
    identical, why = matrix.same_as(tmp_path / "corpus", matrix.REPO_ROOT, None, tmp_path / "work", cache)
    assert identical, why
    assert sorted(ran) == ["base", "base_scan"]
    for side in ran:
        assert (matrix._cached(cache, side) / "java_default/pom.xml").is_file()
    printed = capsys.readouterr().out
    assert "generated base in " in printed and "generated base_scan in " in printed


def test_another_base_checkout_generates_both_sides_until_the_base_is_cached(tmp_path, monkeypatch):
    ran = _fake_generations(monkeypatch)
    cache = tmp_path / "cache"
    for work, sides in (("first", ["base", "base_scan", "head", "head_scan"]), ("second", ["head", "head_scan"])):
        ran.clear()
        identical, why = matrix.same_as(tmp_path / "corpus", tmp_path / "base", None, tmp_path / work, cache)
        assert identical, why
        assert sorted(ran) == sides


def test_a_checkout_that_is_its_own_base_still_reports_a_failed_generation(tmp_path, monkeypatch):
    _fake_generations(monkeypatch, fail="base_scan")
    identical, why = matrix.same_as(tmp_path / "corpus", matrix.REPO_ROOT, None, tmp_path / "work", tmp_path / "cache")
    assert not identical
    assert why == "base failed to generate (scan path): boom"
    assert matrix._cached(tmp_path / "cache", "base_scan") is None


def test_build_errors_name_a_gradle_failure_and_never_come_back_empty():
    gradle = (
        "\nFAILURE: Build failed with an exception.\n\n* What went wrong:\n"
        "Could not resolve all files\n> Could not GET 'https://x'\n\n* Try:\n"
    )
    got = matrix.build_errors(gradle)
    assert "FAILURE: Build failed" in got and "Could not GET" in got
    assert "[ERROR] boom" in matrix.build_errors("a\n[ERROR] boom\nb")
    assert "A.java:3: error: bad" in matrix.build_errors("A.java:3: error: bad")
    assert matrix.build_errors("one\ntwo\n") == "one\ntwo"
    assert matrix.build_errors("") == ""


_TASK = "Execution failed for task ':compileJava' (registered by plugin class 'org.gradle.api.plugins.JavaBasePlugin')."


@pytest.mark.parametrize(
    "block",
    [
        # #10056: the first line carries a marker itself, and the cause under it was dropped
        [_TASK, "> Failed to calculate the value of task ':compileJava' property 'javaCompiler'."],
        [_TASK, "> Failed to calculate the value of a property.", "   > Cannot find a Java installation."],
        ["A problem occurred configuring root project 'x'.", "> Plugin 'y' requires a newer Gradle."],
        [_TASK, "> No matching variant of z was found.", "", "  - Variant 'apiElements' declares a library"],
        ["Gradle could not start your build.", "Cannot create service of type BuildSessionActionExecutor."],
    ],
)
def test_build_errors_keep_the_whole_what_went_wrong_block(block):
    output = "\n".join(["FAILURE: Build failed with an exception.", "", "* What went wrong:", *block, "", "* Try:"])
    got = matrix.build_errors(output + "\n> Run with --stacktrace.\n").splitlines()
    assert got == ["FAILURE: Build failed with an exception.", "* What went wrong:", *filter(None, block)]


def test_build_errors_keep_every_what_went_wrong_block():
    output = "".join(f"{n}: Task failed.\n* What went wrong:\n{_TASK}\n> cause {n}\n\n* Try:\n> hint\n" for n in (1, 2))
    got = matrix.build_errors(output)
    assert "> cause 1" in got and "> cause 2" in got and "hint" not in got


def test_the_workflow_builds_only_with_the_pinned_gradle():
    """#10056: Setup Gradle succeeded without installing the pin, and the runner's own Gradle ran the builds."""
    path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "java-compile.yml"
    job = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]["compile"]
    steps = job["steps"]
    names = [s["name"] for s in steps]
    setup = names.index("Setup Gradle")
    check = names.index("Check Gradle is the pinned release")
    builds = [i for i, name in enumerate(names) if name.startswith("Generate and compile")]
    assert job["env"]["GRADLE_VERSION"]
    assert steps[setup]["with"]["gradle-version"] == "${{ env.GRADLE_VERSION }}"
    assert steps[setup]["timeout-minutes"] < job["timeout-minutes"]
    assert setup < check < min(builds) and len(builds) == 2
    assert "$GRADLE_VERSION" in steps[check]["run"] and "exit 1" in steps[check]["run"]
    assert steps[check]["if"] == steps[setup]["if"]
    for i in builds:
        # a step with no status function runs only while every step before it succeeded
        cond = steps[i]["if"]
        assert "cancelled()" not in cond or "steps.gradle.outcome == 'success'" in cond
