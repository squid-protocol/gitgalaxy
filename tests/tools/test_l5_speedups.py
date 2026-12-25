"""Unit tests for the L5 mutation & survivor-attack speedups (#l5-speedups)."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))


def test_baseline_classpath_reads_surefire_without_mvn(tmp_path: Path, monkeypatch):
    import mutation as mu

    baseline = tmp_path / "baseline"
    project = baseline / "java" / "demo"
    (project / "target" / "classes").mkdir(parents=True)
    (project / "target" / "test-classes").mkdir(parents=True)
    (project / "pom.xml").write_text("<project/>", encoding="utf-8")
    jar = tmp_path / "lib.jar"
    jar.write_bytes(b"")
    reports = project / "target" / "surefire-reports"
    reports.mkdir(parents=True)
    old_root = project
    cp = os.pathsep.join(
        [
            str(old_root / "target" / "test-classes"),
            str(old_root / "target" / "classes"),
            str(jar),
        ]
    )
    (reports / "TEST-Run.xml").write_text(
        f'<testsuite><properties><property name="surefire.test.class.path" value="{cp}"/></properties></testsuite>',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        mu,
        "run_decoded",
        lambda *a, **k: pytest.fail("mvn compile should not run when surefire XML exists"),
    )
    got = mu.baseline_classpath(baseline, tmp_path / "work")
    assert got == os.pathsep.join([str(project / "target" / "classes"), str(jar)])


def test_baseline_classpath_reads_recorded_file_without_mvn(tmp_path: Path, monkeypatch):
    import equivalence_java as ej
    import mutation as mu

    baseline = tmp_path / "baseline"
    project = baseline / "java" / "demo"
    (project / "target" / "classes").mkdir(parents=True)
    (project / "pom.xml").write_text("<project/>", encoding="utf-8")
    jar = tmp_path / "lib.jar"
    jar.write_bytes(b"")
    (project / ej.TEST_CLASSPATH).write_text(
        os.pathsep.join(
            [
                str(project / "target" / "test-classes"),
                str(project / "target" / "classes"),
                str(jar),
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(mu, "run_decoded", lambda *a, **k: pytest.fail("mvn should not run"))
    got = mu.baseline_classpath(baseline, tmp_path / "work")
    assert got == os.pathsep.join([str(project / "target" / "classes"), str(jar)])


def test_javac_session_compiles_live_and_rejects_stillborn(tmp_path: Path):
    import equivalence_java as ej
    import mutation as mu

    env = mu._java_env()
    bin_dir = mu._javac_session_bin(env)
    assert bin_dir is not None
    sess = mu.JavacSession(bin_dir, env)
    try:
        live_src = tmp_path / "live" / "service"
        live_src.mkdir(parents=True)
        src_file = live_src / "Demo.java"
        src_file.write_text("package service; public class Demo { public int f() { return 7; } }\n", encoding="utf-8")
        out_live = tmp_path / "out_live"
        res = sess.compile(tmp_path / "live", "", out_live)
        assert res is not None and res[0] is True
        assert (out_live / "service" / "Demo.class").is_file()
        manifest = json.loads((out_live / ej.PRECOMPILED_MANIFEST).read_text(encoding="utf-8"))
        assert manifest["javac_options"] == ej.JAVAC_OPTIONS
        assert manifest["sources"]["service/Demo.java"] == hashlib.sha256(src_file.read_bytes()).hexdigest()

        bad_src = tmp_path / "bad" / "service"
        bad_src.mkdir(parents=True)
        (bad_src / "Demo.java").write_text("package service; public class Demo { broken( }\n", encoding="utf-8")
        res2 = sess.compile(tmp_path / "bad", "", tmp_path / "out_bad")
        assert res2 is not None and res2[0] is False and res2[1]
    finally:
        sess.close()


def test_adopt_precompiled_overlay_copies_classes_and_cleans_stale_inners(tmp_path: Path, monkeypatch):
    import equivalence_java as ej

    earlier = tmp_path / "earlier"
    e_proj = earlier / "app"
    e_src = e_proj / "src/main/java" / ej.PKG_DIR / "cobolrt"
    e_src.mkdir(parents=True)
    (e_src / "Rt.java").write_text("class Rt {}", encoding="utf-8")

    project = tmp_path / "cur" / "app"
    classes = project / "target" / "classes"
    pkg_cls = classes / ej.PKG_DIR / "service"
    pkg_cls.mkdir(parents=True)
    (pkg_cls / "Svc.class").write_bytes(b"OLD")
    (pkg_cls / "Svc$OldInner.class").write_bytes(b"STALE_INNER")
    c_src = project / "src/main/java" / ej.PKG_DIR
    (c_src / "service").mkdir(parents=True)
    (c_src / "cobolrt").mkdir(parents=True)
    mut_java = c_src / "service" / "Svc.java"
    mut_bytes = b"package x; class Svc { int v() { return 1; } }"
    mut_java.write_bytes(mut_bytes)
    (c_src / "cobolrt" / "Rt.java").write_text("class Rt {}", encoding="utf-8")

    pre = tmp_path / "precompiled"
    (pre / ej.PKG_DIR / "service").mkdir(parents=True)
    (pre / ej.PKG_DIR / "service" / "Svc.class").write_bytes(b"NEW_MUTANT")
    (pre / ej.PRECOMPILED_MANIFEST).write_text(
        json.dumps(
            {
                "javac_options": ej.JAVAC_OPTIONS,
                "sources": {"service/Svc.java": hashlib.sha256(mut_bytes).hexdigest()},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(ej.PRECOMPILED_OVERLAY_ENV, str(pre))

    assert ej._adopt_precompiled_overlay(project, earlier, ["service/Svc.java", "cobolrt/Rt.java"], classes) is True
    assert (pkg_cls / "Svc.class").read_bytes() == b"NEW_MUTANT"
    assert not (pkg_cls / "Svc$OldInner.class").exists()

    # Mismatch in source sha refuses adoption cleanly
    mut_java.write_bytes(b"changed!")
    assert ej._adopt_precompiled_overlay(project, earlier, ["service/Svc.java", "cobolrt/Rt.java"], classes) is False


def test_mutant_worker_swap_and_rollback(tmp_path: Path):
    import mutation as mu

    base = tmp_path / "base_cls"
    (base / "p").mkdir(parents=True)
    (base / "p" / "A.class").write_bytes(b"BASE_A")
    (base / "p" / "A$1.class").write_bytes(b"BASE_A1")
    (base / "p" / "Keep.class").write_bytes(b"KEEP")

    mut1 = tmp_path / "mut1_cls"
    (mut1 / "p").mkdir(parents=True)
    (mut1 / "p" / "A.class").write_bytes(b"MUT_A")
    (mut1 / "p" / "A$2.class").write_bytes(b"MUT_A2")

    ctx = SimpleNamespace(base_classes=base)
    w = mu._MutantWorker(0, tmp_path / "work", ctx)
    w.session = SimpleNamespace(close=lambda: None)
    w.classes_dir.mkdir(parents=True)
    import shutil

    shutil.copytree(base, w.classes_dir, dirs_exist_ok=True)
    rb = w.swap_and_restore(mut1)
    assert (w.classes_dir / "p" / "A.class").read_bytes() == b"MUT_A"
    assert (w.classes_dir / "p" / "A$2.class").read_bytes() == b"MUT_A2"
    assert not (w.classes_dir / "p" / "A$1.class").exists()
    assert (w.classes_dir / "p" / "Keep.class").read_bytes() == b"KEEP"

    w.rollback(rb)
    assert (w.classes_dir / "p" / "A.class").read_bytes() == b"BASE_A"
    assert (w.classes_dir / "p" / "A$1.class").read_bytes() == b"BASE_A1"
    assert not (w.classes_dir / "p" / "A$2.class").exists()
    assert (w.classes_dir / "p" / "Keep.class").read_bytes() == b"KEEP"


def test_det_mutation_forwards_one_jvm_and_jobs(tmp_path: Path, monkeypatch):
    import det_mutation as dm
    import mutation as mu

    port = tmp_path / "det" / "c1" / "port" / "service"
    port.mkdir(parents=True)
    (port / "S.java").write_text("class S {}", encoding="utf-8")
    monkeypatch.setattr(dm, "_run_translate", lambda cases, work, jobs: tmp_path / "det")
    seen: list[dict] = []

    def fake_mu_run(case, work, jobs, *a, **kw):
        seen.append({"case": case, "jobs": jobs, **kw})
        return {"coverage": None, "results": []}

    monkeypatch.setattr(mu, "run", fake_mu_run)
    monkeypatch.setattr(dm, "case_kind", lambda c: "batch")
    monkeypatch.setattr(dm, "record", lambda c, w, p: 0)

    dm.run(["c1"], tmp_path, 10, 0, 6, False, case_jobs=1)
    assert seen[-1]["one_jvm"] is True and seen[-1]["jobs"] == 6

    dm.run(["c1"], tmp_path, 10, 0, 6, True, case_jobs=1)
    assert seen[-1]["one_jvm"] is False and seen[-1]["jobs"] == 6


def test_survivor_attack_defaults_to_one_jvm(tmp_path: Path, monkeypatch):
    import equivalence as eq
    import mainframe_corpus as mc
    import mutation as mu
    import strengthen as st
    import survivor_attack as sa

    case = {
        "name": "b",
        "program": "P",
        "corpus": "x",
        "datasets": {
            "IN": {"input": "in.txt", "reclen": 10},
            "OUT": {"organization": "sequential", "reclen": 10, "compare": True},
        },
        "faults": [],
    }
    (tmp_path / "in.txt").write_text("00001ALICE\n", encoding="latin-1")
    monkeypatch.setattr(eq, "load_case", lambda n: {**case})
    monkeypatch.setattr(st, "input_layout", lambda *a: None)
    monkeypatch.setattr(mc, "select", lambda names: [object()])
    monkeypatch.setattr(mc, "require_clone", lambda entry: tmp_path)
    monkeypatch.setattr(sa, "det_port", lambda c, w: tmp_path / "port")
    monkeypatch.setattr(
        sa,
        "find_mutants",
        lambda c, p, ids: {"m1": SimpleNamespace(id="m1", op="ROR", file="S.java", line=1, before="a", after="b")},
    )
    monkeypatch.setattr(mu, "baseline_classpath", lambda *a: "")
    monkeypatch.setattr(mu, "write_mutant", lambda p, m, d: d)
    monkeypatch.setattr(mu, "compiles", lambda *a, **kw: (True, ""))
    prove_calls = []

    def fake_prove(c, port, d, t, flags):
        prove_calls.append(flags)
        if "--reuse" not in flags:
            return {"verdict": "proven", "report": {"program": "P"}}
        return {"verdict": "refuted", "killed_by": ["main"]}

    monkeypatch.setattr(mu, "prove", fake_prove)
    inp = tmp_path / "inputs.json"
    inp.write_text(json.dumps([{"name": "s1", "sysin": "X"}]), encoding="utf-8")
    res = sa.attack("b", ["m1"], inp, tmp_path / "w", 30, jobs=2)
    assert res["m1"]["result"] == "killed"
    assert "--one-jvm" in prove_calls[-1]
    assert sa._default_jobs() >= 1


def test_det_mutation_refresh_case_jobs_and_jobs(tmp_path: Path, monkeypatch):
    import det_mutation as dm
    import mutation as mu

    ledger_dir = tmp_path / "ledger"
    ports = tmp_path / "det"
    for c in ("c1", "c2"):
        p = ports / c / "port" / "service"
        p.mkdir(parents=True)
        (p / "S.java").write_text("class S {}", encoding="utf-8")
    fp = {"case": "a1", "corpus": "b1", "survivors": "c1", "generator": "d1", "harness": "e1", "oracle": "f1"}
    entries = {
        c: {
            "format": dm.FORMAT,
            "case": c,
            "date": "2026-11-01",
            "commit": "abc",
            "mode": "fast+one-jvm",
            "seed": 0,
            "mutants": 2,
            "chosen": 2,
            "counts": {"killed": 1, "timeout": 0, "survived": 1, "stillborn": 0, "error": 0, "pending": 0},
            "killed": ["m0"],
            "stillborn": [],
            "survived": [{"id": "m1", "op": "ROR", "line": 1, "before": "a", "after": "b"}],
            "every": "m0 m1",
            "inputs": {**{k: v for k, v in fp.items()}, "port": dm.port_sha(ports / c / "port"), "runtime": ""},
        }
        for c in ("c1", "c2")
    }
    monkeypatch.setattr(dm, "load", lambda path=dm.LEDGER, **_: entries)
    monkeypatch.setattr(
        dm, "fingerprints", lambda c: {k: {"sha256": ("a2" if k == "case" else v)} for k, v in fp.items()}
    )
    monkeypatch.setattr(dm, "_run_translate", lambda cases, work, jobs: ports)
    monkeypatch.setattr(dm, "case_kind", lambda c: "batch")
    monkeypatch.setattr(dm, "stated", lambda c, s=None: {})
    written: dict[str, dict] = {}
    monkeypatch.setattr(dm, "write", lambda c, e, path=dm.LEDGER: written.__setitem__(c, e))
    seen: list[tuple[str, int, bool | None]] = []

    def fake_mu_run(case, work, jobs, *a, **kw):
        seen.append((case, jobs, kw.get("one_jvm")))
        return {"coverage": None, "results": [{"id": "m1", "verdict": "killed", "before": "a", "after": "b"}]}

    monkeypatch.setattr(mu, "run", fake_mu_run)
    for c in ("c1", "c2"):
        fake_case_dir = tmp_path / "cases" / c
        fake_case_dir.mkdir(parents=True)
        (fake_case_dir / "case.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(dm, "CASES", tmp_path / "cases")

    rc = dm.refresh(["c1", "c2"], tmp_path / "work", jobs=5, case_jobs=2)
    assert rc == 0
    assert sorted(written) == ["c1", "c2"]
    assert all(j == 5 and oj is True for _, j, oj in seen)


def test_equivalence_main_mutant_session_isolates_epochs(tmp_path: Path):
    import equivalence_java as ej
    import mutation as mu

    m2 = Path.home() / ".m2" / "repository"
    jars = []
    for pat in (
        "org/junit/platform/junit-platform-launcher/1.10.*/*.jar",
        "org/junit/platform/junit-platform-engine/1.10.*/*.jar",
        "org/junit/platform/junit-platform-commons/1.10.*/*.jar",
        "org/junit/jupiter/junit-jupiter-api/5.10.*/*.jar",
        "org/junit/jupiter/junit-jupiter-engine/5.10.*/*.jar",
        "org/opentest4j/opentest4j/1.3.*/*.jar",
        "org/apiguardian/apiguardian-api/*/*.jar",
    ):
        found = sorted(m2.glob(pat))
        if not found:
            pytest.skip(f"missing jar matching {pat}")
        jars.append(str(found[-1]))

    shell = mu._java_env()
    javac = str(Path(shell["JAVA_HOME"]) / "bin" / "javac")
    java = str(Path(shell["JAVA_HOME"]) / "bin" / "java")
    if not Path(javac).is_file():
        pytest.skip("javac unavailable")

    fw_cp = os.pathsep.join(jars)
    runner_dir = tmp_path / "runner"
    runner_dir.mkdir()
    (runner_dir / "EquivalenceMain.java").write_text(ej.RUNNER, encoding="utf-8")
    subprocess.run(
        [javac, "-encoding", "UTF-8", "-d", str(runner_dir), "-cp", fw_cp, str(runner_dir / "EquivalenceMain.java")],
        check=True,
        env=shell,
    )

    ep1 = tmp_path / "ep1"
    ep2 = tmp_path / "ep2"
    for ep, body in ((ep1, "return;"), (ep2, 'throw new AssertionError("killed");')):
        pkg = ep / ej.PKG_DIR
        pkg.mkdir(parents=True)
        (pkg / "EquivalenceRunTest.java").write_text(
            f"package {ej.PKG}; import org.junit.jupiter.api.Test;\n"
            f"public class EquivalenceRunTest {{ @Test void run() {{ {body} }} }}\n",
            encoding="utf-8",
        )
        subprocess.run(
            [javac, "-encoding", "UTF-8", "-d", str(ep), "-cp", fw_cp, str(pkg / "EquivalenceRunTest.java")],
            check=True,
            env=shell,
        )

    sess = ej.JvmSession(
        [java, "-cp", f"{fw_cp}{os.pathsep}{runner_dir}", "EquivalenceMain", "--mutant-session"],
        tmp_path,
        shell,
    )
    try:
        r1 = sess.run("-Dtest.prop=one", 30, epoch="m1", cp=str(ep1))
        r2 = sess.run("-Dtest.prop=two", 30, epoch="m2", cp=str(ep2))
        assert r1.returncode == 0
        assert r2.returncode == 1
    finally:
        sess.close()


# ---- #8599: a mutant compiles the program's files only, against the baseline's runtime classes -------------------
def _port_with_runtime(root: Path) -> Path:
    port = root / "port"
    (port / "cobolrt").mkdir(parents=True)
    (port / "service").mkdir(parents=True)
    (port / "cobolrt" / "Rt.java").write_text(
        "package cobolrt; public class Rt { public static int twice(int x) { return 2 * x; } }\n", encoding="utf-8"
    )
    (port / "service" / "Svc.java").write_text(
        "package service; public class Svc { public int f() { return cobolrt.Rt.twice(Konst.K); } }\n", encoding="utf-8"
    )
    (port / "service" / "Konst.java").write_text(
        "package service; public class Konst { public static final int K = 3; }\n", encoding="utf-8"
    )
    return port


def test_mutant_sources_program_only_outside_the_runtime(tmp_path: Path):
    import shutil

    import mutation as mu

    port = _port_with_runtime(tmp_path)

    def rel(ps: list[Path]) -> list[str]:
        return sorted(p.relative_to(port).as_posix() for p in ps)

    # a program mutant: every program file (a mutated constant is inlined into its callers), no runtime file
    assert rel(mu.mutant_sources(port, "service/Svc.java", "cp")) == ["service/Konst.java", "service/Svc.java"]
    # a runtime mutant, or no baseline classpath to find the runtime on: everything, as before
    every = ["cobolrt/Rt.java", "service/Konst.java", "service/Svc.java"]
    assert rel(mu.mutant_sources(port, "cobolrt/Rt.java", "cp")) == every
    assert rel(mu.mutant_sources(port, "service/Svc.java", "")) == every
    # a port without a runtime copy: everything
    shutil.rmtree(port / "cobolrt")
    assert rel(mu.mutant_sources(port, "service/Svc.java", "cp")) == ["service/Konst.java", "service/Svc.java"]


def _baseline_classes(port: Path, out: Path) -> str:
    import mutation as mu

    env = mu._java_env()
    javac = str(Path(env["JAVA_HOME"]) / "bin" / "javac")
    if not Path(javac).is_file():
        pytest.skip("javac unavailable")
    sources = [str(p) for p in sorted(port.rglob("*.java"))]
    subprocess.run([javac, "-encoding", "UTF-8", "-d", str(out), *sources], check=True, env=env)
    return str(out)


@pytest.mark.parametrize("path", ["session", "fallback"])
def test_program_only_compile_against_baseline_runtime(tmp_path: Path, path: str):
    import equivalence_java as ej
    import mutation as mu

    port = _port_with_runtime(tmp_path)
    cp = _baseline_classes(port, tmp_path / "baseline-classes")

    def build(mport: Path, mutated: str, out: Path) -> tuple[bool, str]:
        if path == "fallback":
            return mu.compiles(mport, cp, out, only_file=mutated)
        env = mu._java_env()
        bin_dir = mu._javac_session_bin(env)
        assert bin_dir is not None
        sess = mu.JavacSession(bin_dir, env)
        try:
            res = sess.compile(mport, cp, out, mu.mutant_sources(mport, mutated, cp))
        finally:
            sess.close()
        assert res is not None
        return res

    # a live mutant of the constant: the program files are compiled, Svc with it; the runtime is not
    (port / "service" / "Konst.java").write_text(
        "package service; public class Konst { public static final int K = 4; }\n", encoding="utf-8"
    )
    out = tmp_path / "live"
    ok, why = build(port, "service/Konst.java", out)
    assert ok, why
    classes = sorted(p.relative_to(out).as_posix() for p in out.rglob("*.class"))
    assert classes == ["service/Konst.class", "service/Svc.class"]
    manifest = json.loads((out / ej.PRECOMPILED_MANIFEST).read_text(encoding="utf-8"))
    # only what was compiled: overlay adoption drops the baseline classes of every source the manifest lists
    assert sorted(manifest["sources"]) == ["service/Konst.java", "service/Svc.java"]

    # a mutant that calls the runtime wrongly is still stillborn: the runtime's classes are on the classpath
    (port / "service" / "Svc.java").write_text(
        "package service; public class Svc { public int f() { return cobolrt.Rt.thrice(Konst.K); } }\n",
        encoding="utf-8",
    )
    ok, why = build(port, "service/Svc.java", tmp_path / "stillborn")
    assert not ok and "symbol" in why


# ---- #8599: the in-process time limit comes from a run of the unmutated port -----------------------------------
def test_direct_limit_scales_the_slowest_calibration_within_bounds():
    import mutation as mu

    assert mu.direct_limit(300.0, []) == 300.0  # not calibrated: the separate-run limit, as before
    assert mu.direct_limit(300.0, [1.0, 2.0]) == mu.DIRECT_LIMIT_FLOOR  # a fast port: the floor
    assert mu.direct_limit(300.0, [12.0, 7.0]) == 12.0 * mu.DIRECT_LIMIT_FACTOR  # the slowest worker counts
    assert mu.direct_limit(300.0, [100.0]) == 300.0  # never above the separate-run limit


@pytest.mark.parametrize(
    ("verdict", "want"), [("survived", True), ("killed", False), ("timeout", False), (None, False)]
)
def test_calibrate_trusts_the_worker_only_when_the_unmutated_port_survives(tmp_path: Path, verdict, want):
    import mutation as mu

    seen: list[tuple[str, list[Path]]] = []

    class Direct:
        def run_mutant(self, worker, m, mw, limit, keep, ranks):
            seen.append((m.id, list((mw / "classes").iterdir())))
            return None if verdict is None else {"verdict": verdict, "seconds": 0}

    got = mu.calibrate(Direct(), object(), tmp_path / "cal", 300.0)
    assert (got is not None) is want
    assert seen == [(mu.CALIBRATE_ID, [])]  # an empty overlay: the baseline's classes, unmutated
    assert not (tmp_path / "cal").exists()


# ---- #8599: the in-process batch runner reads the baseline's COBOL outputs, it does not run the COBOL again -------
@pytest.mark.parametrize("abend", [False, True])
def test_baseline_cobol_outputs_equals_what_run_cobol_returned(monkeypatch, tmp_path: Path, abend: bool):
    import equivalence as eq
    import mutation as mu

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "PROG1.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. PROG1.\n"
        "       PROCEDURE DIVISION.\n           STOP RUN.\n",
        encoding="ascii",
    )
    case = {
        "name": "demo",
        "program": "PROG1",
        "program_source": "PROG1.cbl",
        "corpus": "demo",
        "datasets": {
            "OUTFILE": {"organization": "sequential", "reclen": 4, "compare": True},
            "NOFILE": {"organization": "sequential", "reclen": 4, "compare": True},  # the run never wrote it
        },
    }

    def fake_step(work: Path, *a, **k):
        (work / "OUTFILE.out").write_bytes(b"AB\x00C")
        (work / "stdout.txt").write_bytes(b"HELLO\n")
        (work / "RETURN-CODE").write_text("4\n", encoding="ascii")
        if abend:
            (work / "ABEND").write_bytes(b"U0999\n")
        if "GGFAULT_PLAN" in (work / "run.sh").read_text(encoding="ascii"):
            (work / "FAULTS").write_bytes(b"OUTFILE WRITE 1 34\n")
        return subprocess.CompletedProcess([], 0, "", "")

    monkeypatch.setattr(eq, "run_cobol_step", fake_step)
    for name, fault in (("main", None), ("fault", {"name": "f1", "faults": []})):
        work = tmp_path / name
        ran = eq.run_cobol(case, corpus, work, fault)
        script = (work / "run.sh").read_bytes()
        monkeypatch.setattr(eq, "run_cobol", lambda *a, **k: pytest.fail("the COBOL must not run again"))
        assert mu.baseline_cobol_outputs(case, work, fault) == ran
        assert (work / "run.sh").read_bytes() == script
        monkeypatch.undo()
        monkeypatch.setattr(eq, "run_cobol_step", fake_step)


def test_needs_annotation_processing_detects_lombok(tmp_path: Path):
    import mutation as mu

    det_file = tmp_path / "DetService.java"
    det_file.write_text("package com.gitgalaxy.modernized.service;\npublic class DetService {}\n", encoding="utf-8")
    lombok_file = tmp_path / "HandService.java"
    lombok_file.write_text("import lombok.extern.slf4j.Slf4j;\n@Slf4j\npublic class HandService {}\n", encoding="utf-8")
    assert mu._needs_annotation_processing([det_file]) is False
    assert mu._needs_annotation_processing([det_file, lombok_file]) is True


def test_coverage_map_skips_unreached_and_routes_runs_and_scenarios(tmp_path: Path, monkeypatch):
    import mutation as mu

    task_cov = tmp_path / "task.json"
    task_cov.write_text(
        json.dumps(
            {
                "instrumented": {"UpdcustService.java": [10, 20, 30, 40]},
                "hit": {"UpdcustService.java": [10, 20]},
                "scenarios": {
                    "sc1": {"UpdcustService.java": [10]},
                    "sc2": {"UpdcustService.java": [10, 20]},
                },
            }
        ),
        encoding="utf-8",
    )
    facade_cov = tmp_path / "facade.json"
    facade_cov.write_text(
        json.dumps(
            {
                "instrumented": {"UpdcustService.java": [10, 20, 30, 40]},
                "hit": {"UpdcustService.java": [30]},
                "scenarios": {},
            }
        ),
        encoding="utf-8",
    )
    cm = mu.CoverageMap.from_reports({"task": task_cov, "facade": facade_cov})
    assert cm is not None

    def mut(line: int) -> mu.Mutant:
        return mu.Mutant(id=f"m{line}", file="service/UpdcustService.java", line=line, op="CON", before="0", after="1")

    # Line 40 is instrumented and never hit in task or facade -> guaranteed unreached
    assert cm.is_unreached(mut(40)) is True
    # Line 5 is NOT instrumented (e.g. static final constant or field decl) -> never skipped
    assert cm.is_unreached(mut(5)) is False
    assert cm.run_reached("task", mut(5)) is True
    assert cm.active_scenarios(mut(5)) is None
    # Line 30 hit only in facade -> not unreached, skipped in task, run in facade
    assert cm.is_unreached(mut(30)) is False
    assert cm.run_reached("task", mut(30)) is False
    assert cm.run_reached("facade", mut(30)) is True
    # Line 20 hit only in sc2 -> active_scenarios == ["sc2"]
    assert cm.active_scenarios(mut(20)) == ["sc2"]
    assert cm.active_scenarios(mut(10)) == ["sc1", "sc2"]
    # Opt-out env disables all skipping/routing
    monkeypatch.setenv("GITGALAXY_MUTATION_NO_COV", "1")
    assert cm.is_unreached(mut(40)) is False
    assert cm.run_reached("task", mut(30)) is True
    assert cm.active_scenarios(mut(20)) is None


def test_line_cov_instruments_service_and_records_hit_vs_unhit_lines(tmp_path: Path):
    import shutil

    import equivalence_java as ej
    import mutation as mu

    m2 = Path.home() / ".m2" / "repository" / "org" / "springframework" / "spring-core"
    spring_jars = sorted(m2.rglob("spring-core-*.jar")) if m2.is_dir() else []
    spring_jars = [j for j in spring_jars if not j.name.endswith(("-sources.jar", "-javadoc.jar"))]
    if not spring_jars:
        pytest.skip("spring-core jar not in local Maven repo")
    spring_jar = spring_jars[-1]
    env = mu._java_env()
    java_home = env.get("JAVA_HOME", "")
    javac = str(Path(java_home) / "bin" / "javac") if java_home else (shutil.which("javac") or "")
    java = str(Path(java_home) / "bin" / "java") if java_home else (shutil.which("java") or "")
    if not javac or not java or not Path(javac).is_file():
        pytest.skip("JDK javac/java not available")

    runner_dir = tmp_path / "runner"
    runner_dir.mkdir()
    (runner_dir / "EquivalenceLineCov.java").write_text(ej.LINE_COV_SRC, encoding="utf-8")
    (runner_dir / "Driver.java").write_text(
        "import java.net.*; import java.nio.file.*;\n"
        "public class Driver {\n"
        "  public static void main(String[] args) throws Exception {\n"
        "    EquivalenceLineCov.resetAll();\n"
        "    URL[] urls = new URL[] { Path.of(args[0]).toUri().toURL() };\n"
        "    try (URLClassLoader cl = EquivalenceLineCov.newClassLoader(urls, Driver.class.getClassLoader())) {\n"
        '      Class<?> svc = Class.forName("com.gitgalaxy.modernized.service.DemoSvc", true, cl);\n'
        "      Object inst = svc.getDeclaredConstructor().newInstance();\n"
        '      EquivalenceLineCov.markScenario("sc_pos");\n'
        '      svc.getMethod("calc", int.class).invoke(inst, 5);\n'
        '      svc.getMethod("pick", int.class).invoke(inst, -1);\n'
        "      EquivalenceLineCov.markScenario(null);\n"
        "    }\n"
        "    EquivalenceLineCov.writeReport(args[1]);\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    cp_runner = f"{spring_jar}{os.pathsep}{runner_dir}"
    subprocess.run(
        [
            javac,
            "-encoding",
            "UTF-8",
            "-g",
            "-cp",
            str(spring_jar),
            "-d",
            str(runner_dir),
            str(runner_dir / "EquivalenceLineCov.java"),
            str(runner_dir / "Driver.java"),
        ],
        env=env,
        check=True,
    )

    svc_src = tmp_path / "svc_src" / "com" / "gitgalaxy" / "modernized" / "service"
    svc_src.mkdir(parents=True)
    (svc_src / "DemoSvc.java").write_text(
        "package com.gitgalaxy.modernized.service;\n"  # line 1
        "public class DemoSvc {\n"  # line 2
        "  public static final int CONST = 42;\n"  # line 3 (not instrumented)
        "  public int calc(int x) {\n"  # line 4
        "    if (x > 0) {\n"  # line 5 (hit)
        "      return x + 1;\n"  # line 6 (hit)
        "    }\n"  # line 7
        "    return x - 1;\n"  # line 8 (unhit!)
        "  }\n"  # line 9
        "  public String pick(int x) {\n"  # line 10
        "    if (x > 0) {\n"  # line 11
        "      if (x > 100) {\n"  # line 12
        '        return "big";\n'  # line 13 (unhit)
        "      }\n"  # line 14
        "    } else if (x == 0) {\n"  # line 15 (#11780: evaluated, though javac maps it to a goto)
        "      x = 9;\n"  # line 16 (unhit)
        "    } else if (x == -1) {\n"  # line 17 (#11780: evaluated)
        "      x = 8;\n"  # line 18 (hit)
        "    }\n"  # line 19
        '    StringBuilder b = x > 0 ? new StringBuilder(x > 1 ? "a" : "b")\n'  # line 20: `new` after a goto
        '        : new StringBuilder(x < 0 ? "c" : "d");\n'
        "    return b.toString();\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    svc_classes = tmp_path / "svc_classes"
    svc_classes.mkdir()
    subprocess.run(
        [javac, "-encoding", "UTF-8", "-g", "-d", str(svc_classes), str(svc_src / "DemoSvc.java")], env=env, check=True
    )

    report_path = tmp_path / "cov.json"
    subprocess.run(
        [
            java,
            "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8",
            "-cp",
            cp_runner,
            "Driver",
            str(svc_classes),
            str(report_path),
        ],
        env=env,
        check=True,
    )
    data = json.loads(report_path.read_text(encoding="utf-8"))
    assert 5 in data["instrumented"]["DemoSvc.java"]
    assert 6 in data["instrumented"]["DemoSvc.java"]
    assert 8 in data["instrumented"]["DemoSvc.java"]
    assert 3 not in data["instrumented"]["DemoSvc.java"]
    assert 5 in data["hit"]["DemoSvc.java"]
    assert 6 in data["hit"]["DemoSvc.java"]
    assert 8 not in data["hit"]["DemoSvc.java"]
    assert 6 in data["scenarios"]["sc_pos"]["DemoSvc.java"]
    assert 8 not in data["scenarios"]["sc_pos"]["DemoSvc.java"]
    hit = set(data["hit"]["DemoSvc.java"])
    assert {15, 17, 18} <= hit, "an `else if` condition that ran must not read as unreached (#11780)"
    assert not {13, 16} & hit
    assert {15, 17} <= set(data["scenarios"]["sc_pos"]["DemoSvc.java"])
