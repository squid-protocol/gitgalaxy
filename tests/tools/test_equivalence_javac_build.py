"""#5882: a project whose pom Maven built once is built with javac on the recorded classpath and runs direct; anything
unsure leaves it to Maven, with nothing left behind."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import equivalence_java as ej  # noqa: E402
import java_target_matrix as jtm  # noqa: E402

JAVA_HOME = jtm._jdk(17) or os.environ.get("JAVA_HOME", "")
pytestmark = pytest.mark.skipif(not (Path(JAVA_HOME) / "bin" / "javac").is_file(), reason="no JDK (javac)")


def _project(tmp: Path, body: str = "public int one() { return 1; }") -> Path:
    p = tmp / "java_h2"
    main = p / "src/main/java" / ej.PKG_DIR
    main.mkdir(parents=True)
    (main / "Svc.java").write_text(f"package {ej.PKG};\npublic class Svc {{ {body} }}\n", encoding="utf-8")
    test = p / ej.TEST_FILE
    test.parent.mkdir(parents=True)
    test.write_text(
        f"package {ej.PKG};\npublic class EquivalenceRunTest {{ int x = new Svc().one(); }}\n", encoding="utf-8"
    )
    (p / "src/main/resources").mkdir(parents=True)
    (p / "src/main/resources/application.yml").write_text("spring:\n  main:\n    banner-mode: off\n", encoding="utf-8")
    (p / "pom.xml").write_text("<project/>\n", encoding="utf-8")
    return p


@pytest.fixture
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(ej, "CLASSPATH_CACHE", tmp_path / "cache")
    monkeypatch.delenv(ej.MAVEN_ONLY_ENV, raising=False)
    return tmp_path / "cache"


def _shell():
    return dict(os.environ, JAVA_HOME=JAVA_HOME)


def test_a_recorded_pom_builds_with_javac_and_is_marked_for_a_direct_run(tmp_path, cache):
    p = _project(tmp_path)
    ej._save_classpath(p, [str(p / "target/test-classes"), str(p / "target/classes")])  # (no jars: the JDK alone)
    assert ej._javac_build(p, _shell())
    assert (p / "target/classes" / ej.PKG_DIR / "Svc.class").is_file()
    assert (p / "target/test-classes" / ej.PKG_DIR / "EquivalenceRunTest.class").is_file()
    assert (p / "target/classes/application.yml").is_file()
    assert (p / ej.PRECOMPILED).is_file() and (p / ej.TEST_SOURCE).read_bytes() == (p / ej.TEST_FILE).read_bytes()
    assert (p / ej.TEST_CLASSPATH).read_text().split(os.pathsep)[:2] == [str(p / "target/test-classes"),
                                                                          str(p / "target/classes")]  # fmt: skip


def test_the_record_keeps_only_the_dependencies_not_the_projects_own_classes(tmp_path, cache):
    p = _project(tmp_path)
    jar = tmp_path / "dep.jar"
    jar.write_bytes(b"")
    ej._save_classpath(p, [str(p / "target/test-classes"), str(p / "target/classes"), str(jar)])
    assert (cache / f"{ej._pom_key(p)}.txt").read_text().split() == [str(jar)]


@pytest.mark.parametrize("why", ["no record", "jar gone", "filtered resource", "compile error", "maven only"])
def test_anything_unsure_is_left_to_maven_with_nothing_built(tmp_path, cache, monkeypatch, why):
    p = _project(
        tmp_path,
        body="public int one() { return nope; }" if why == "compile error" else "public int one() { return 1; }",
    )
    if why != "no record":
        ej._save_classpath(p, [str(tmp_path / "gone.jar")] if why == "jar gone" else [])
    if why == "filtered resource":
        (p / "src/main/resources/application.yml").write_text("info:\n  version: @project.version@\n", encoding="utf-8")
    if why == "maven only":
        monkeypatch.setenv(ej.MAVEN_ONLY_ENV, "1")
    assert not ej._javac_build(p, _shell())
    assert not (p / ej.PRECOMPILED).exists() and not (p / "target/classes").exists()


def test_two_corpora_share_a_record_their_names_aside(tmp_path, cache):
    a, b = _project(tmp_path / "a"), _project(tmp_path / "b")
    pom = (
        "<project><parent><artifactId>spring-boot-starter-parent</artifactId></parent><artifactId>{}</artifactId>"
        "<name>{}</name><dependencies><dependency><artifactId>x</artifactId></dependency></dependencies></project>"
    )
    (a / "pom.xml").write_text(pom.format("cics-genapp", "cics-genapp"), encoding="utf-8")
    (b / "pom.xml").write_text(pom.format("cics-cbsa", "cics-cbsa"), encoding="utf-8")
    assert ej._pom_key(a) == ej._pom_key(b)
    (b / "pom.xml").write_text(pom.format("cics-cbsa", "cics-cbsa").replace("<artifactId>x<", "<artifactId>y<"))
    assert ej._pom_key(a) != ej._pom_key(b)  # a dependency of its own: its own record


def test_a_different_pom_is_a_different_record(tmp_path, cache):
    p = _project(tmp_path)
    key = ej._pom_key(p)
    (p / "pom.xml").write_text("<project><dependencies/></project>\n", encoding="utf-8")  # e.g. Db2's driver patched in
    assert ej._pom_key(p) != key
    shutil.rmtree(p)


def test_reuse_takes_the_classpath_a_javac_built_baseline_recorded_when_it_has_no_surefire_report(tmp_path, cache):
    earlier = tmp_path / "earlier"
    base = _project(earlier)  # (earlier / java_h2, the way a baseline's work dir holds its project)
    ej._save_classpath(base, [str(base / "target/test-classes"), str(base / "target/classes")])
    assert ej._javac_build(base, _shell())
    assert not list(earlier.glob("*/target/surefire-reports/TEST-*.xml"))
    mutant = _project(tmp_path / "mutant", body="public int one() { return 2; }")
    shutil.copytree(base / "target", mutant / "target")
    ej._compile_overlay(mutant, earlier, ["Svc.java"], tmp_path / "work")
    recorded = (mutant / ej.TEST_CLASSPATH).read_text(encoding="utf-8").split(os.pathsep)
    assert recorded[:2] == [str(mutant / "target/test-classes"), str(mutant / "target/classes")]
    assert (mutant / ej.PRECOMPILED).is_file()
    assert (mutant / "target/classes" / ej.PKG_DIR / "Svc.class").stat().st_mtime >= (
        base / "target/classes" / ej.PKG_DIR / "Svc.class").stat().st_mtime  # fmt: skip


@pytest.mark.skipif(sys.platform == "win32", reason="needs a symlink")
def test_reuse_maps_the_recorded_classpath_when_earlier_is_the_resolved_spelling_of_a_symlink(tmp_path, cache):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    base = _project(link / "earlier")  # recorded through the symlink spelling
    ej._save_classpath(base, [str(base / "target/test-classes"), str(base / "target/classes")])
    assert ej._javac_build(base, _shell())
    mutant = _project(tmp_path / "mutant", body="public int one() { return 2; }")
    shutil.copytree(base / "target", mutant / "target")
    ej._compile_overlay(mutant, (link / "earlier").resolve(), ["Svc.java"], tmp_path / "work")
    recorded = (mutant / ej.TEST_CLASSPATH).read_text(encoding="utf-8").split(os.pathsep)
    assert recorded[:2] == [str(mutant / "target/test-classes"), str(mutant / "target/classes")]


def test_reuse_with_neither_a_report_nor_a_record_says_so(tmp_path):
    with pytest.raises(RuntimeError, match="no surefire report or recorded classpath"):
        ej._compile_overlay(_project(tmp_path / "m"), tmp_path / "empty", ["Svc.java"], tmp_path / "work")


def _tree(root: Path) -> dict[str, bytes]:
    return {f.relative_to(root).as_posix(): f.read_bytes() for f in sorted(root.rglob("*.class"))}


def test_a_build_with_the_same_inputs_takes_the_kept_classes_and_they_equal_a_fresh_compile(
    tmp_path, cache, monkeypatch
):
    ec_env = "GITGALAXY_EQUIV_CACHE"
    monkeypatch.setenv(ec_env, str(tmp_path / "eqcache"))
    a, b, c = (_project(tmp_path / n) for n in "abc")
    for p in (a, b, c):
        ej._save_classpath(p, [])
    assert ej._javac_build(a, _shell())  # compiles, keeps
    calls: list[list[str]] = []
    real = ej._javac
    monkeypatch.setattr(ej, "_javac", lambda args, env: calls.append(args) or real(args, env))
    assert ej._javac_build(b, _shell())  # same bytes in another directory: no javac
    assert calls == []
    monkeypatch.setenv(ec_env, "off")
    assert ej._javac_build(c, _shell())  # a fresh compile
    assert len(calls) == 2
    assert _tree(b / "target") == _tree(c / "target") == _tree(a / "target") != {}


def test_any_changed_source_byte_is_a_miss(tmp_path, cache, monkeypatch):
    monkeypatch.setenv("GITGALAXY_EQUIV_CACHE", str(tmp_path / "eqcache"))
    a, b = _project(tmp_path / "a"), _project(tmp_path / "b", "public int one() { return 2; }")
    for p in (a, b):
        ej._save_classpath(p, [])
    assert ej._javac_build(a, _shell())
    assert ej._javac_build(b, _shell())
    assert _tree(a / "target") != _tree(b / "target")
