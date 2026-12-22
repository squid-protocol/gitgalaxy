"""#11612: the batch and call harnesses hand a det port the OPPOSITE of its own profile and check it comes back.

A mutant deleting a restore in `runBatch` / `handleCall` changes no output of the one step: only the caller's
TRUNC / NUMPROC / COMP-5 setting is left wrong, so the generated test itself has to look."""

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))
import equivalence_call as call  # noqa: E402
import equivalence_cics as ec  # noqa: E402
import equivalence_java as ej  # noqa: E402

BATCH = {"name": "t", "program": "PROG1", "clock": "2026/10/03 10:30:15.00", "datasets": {}}
CALL = {"name": "t", "program": "PROG1", "clock": "2026/10/03 10:30:15.00", "using": [{"name": "A", "size": 2}]}
PROFILES = [(t, p) for t in ("true", "false") for p in ("true", "false")]
OTHER = {"true": "false", "false": "true"}


def _svc(trunc, pfd, comp5=False):
    extra = "boolean comp5Before = Cobol.swapZosComp5(true);\n" if comp5 else ""
    return (
        f"boolean truncBefore = Cobol.swapTruncBinary({trunc});\n{extra}"
        f"boolean pfdBefore = Cobol.swapNumprocPfd({pfd});\n"
    )


@pytest.mark.parametrize(("trunc", "pfd"), PROFILES)
def test_the_batch_step_runs_under_the_opposite_profile(trunc, pfd):
    src = ej.equivalence_test(BATCH, _svc(trunc, pfd))
    assert f"swapTruncBinary({OTHER[trunc]});" in src and f"swapNumprocPfd({OTHER[pfd]});" in src
    step = src.index(".runBatch(")
    assert src.index("profTruncWas =") < step < src.index("jvmLeak = profLeak;")
    # a leak is reported whether the step ends normally or by abend
    assert src.count('"JVM-PROFILE-LEAK"') == 3
    assert src.index('Files.writeString(out.resolve("RETURN-CODE")') < src.index("if (jvmLeak)")


@pytest.mark.parametrize(("trunc", "pfd"), PROFILES)
def test_each_string_call_runs_under_the_opposite_profile(trunc, pfd):
    src = call.java_test(CALL, _svc(trunc, pfd))
    assert f"swapTruncBinary({OTHER[trunc]});" in src and f"swapNumprocPfd({OTHER[pfd]});" in src
    assert src.index("profTruncWas =") < src.index(".handleCall(") < src.index("boolean profLeak")
    assert '(profLeak ? "LEAK!" : String.format(' in src  # five characters, as the RETURN-CODE it replaces


@pytest.mark.parametrize(("trunc", "pfd"), PROFILES)
def test_each_dto_call_is_probed_with_the_programs_own_literals(trunc, pfd):
    src = call.java_test_dto(CALL, ["ParmRec"], svc_text=_svc(trunc, pfd))
    assert f"swapTruncBinary({OTHER[trunc]});" in src and f"swapNumprocPfd({OTHER[pfd]});" in src
    assert 'rec.put("jvm_restored", !profLeak);' in src


def test_a_zos_comp5_program_is_probed_for_that_restore_too():
    before, after = ec.jvm_profile_probe(_svc("true", "false", comp5=True), "p")
    assert "profComp5Was = p.cobolrt.Cobol.swapZosComp5(false);" in before
    assert "swapZosComp5(profComp5Was) != false" in after
    assert "ZosComp5" not in "".join(ec.jvm_profile_probe(_svc("true", "false"), "p"))


def test_a_service_without_the_swaps_gets_the_unprobed_test():
    for text in ("", "boolean truncBefore = Cobol.swapTruncBinary(true);\n"):
        assert ej.equivalence_test(BATCH, text) == ej.equivalence_test(BATCH)
        assert call.java_test(CALL, text) == call.java_test(CALL)
    assert "prof" not in ej.equivalence_test(BATCH) and "jvmLeak" not in ej.equivalence_test(BATCH)
    assert "profLeak" not in call.java_test(CALL)


def test_the_projects_test_is_rewritten_from_its_own_service(tmp_path):
    svc = tmp_path / "src/main/java/p" / (ej._service_class("PROG1") + ".java")
    test = tmp_path / "src/test/java/p/EquivalenceRunTest.java"
    for f, text in ((svc, _svc("true", "false")), (test, "old")):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    ej.probe_test(BATCH, tmp_path)
    assert "JVM-PROFILE-LEAK" in test.read_text(encoding="utf-8")
    test.write_text("old", encoding="utf-8")
    svc.write_text("class X {}", encoding="utf-8")
    ej.probe_test(BATCH, tmp_path)
    assert test.read_text(encoding="utf-8") == "old"
