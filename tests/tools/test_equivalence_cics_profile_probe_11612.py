"""#11612: the CICS harness hands each port the OPPOSITE TRUNC / NUMPROC and checks the port gave them back.

A det port's `runTask` swaps its program's profile onto the thread and restores the caller's in a finally. A mutant
deleting a restore leaks the program's profile to the next run in the session JVM; nothing the COBOL does shows it.
`jvm_profile_probe` reads the program's own literals off the entry swaps and sets the opposite (the older handleCall
probe hardcodes one pair and is blind to a program that owns it)."""

import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS / "tools"))
import equivalence_cics as ec  # noqa: E402

PKG = "p"


def _svc(trunc="true", pfd="false"):
    return (
        f"boolean truncBefore = Cobol.swapTruncBinary({trunc});\n"
        f"boolean pfdBefore = Cobol.swapNumprocPfd({pfd});\n"
        "try { } finally { Cobol.swapTruncBinary(truncBefore); Cobol.swapNumprocPfd(pfdBefore); }\n"
    )


def test_the_probe_sets_the_opposite_of_each_literal():
    before, after = ec.jvm_profile_probe(_svc("true", "false"), PKG)
    assert "p.cobolrt.Cobol.swapTruncBinary(false)" in before
    assert "p.cobolrt.Cobol.swapNumprocPfd(true)" in before
    assert "swapTruncBinary(profTruncWas) != false" in after
    assert "swapNumprocPfd(profPfdWas) != true" in after


def test_a_program_owning_the_old_hardcoded_pair_still_gets_the_opposite():
    before, after = ec.jvm_profile_probe(_svc("false", "true"), PKG)  # the handleCall probe's pair, blind here
    assert "swapTruncBinary(true)" in before and "swapNumprocPfd(false)" in before
    assert "!= true" in after and "!= false" in after


def test_no_probe_without_both_swaps_or_with_a_non_literal():
    assert ec.jvm_profile_probe("", PKG) == ("", "")
    only_trunc = "boolean truncBefore = Cobol.swapTruncBinary(true);\n"
    assert ec.jvm_profile_probe(only_trunc, PKG) == ("", "")
    computed = _svc().replace("swapNumprocPfd(false)", "swapNumprocPfd(flag)")
    assert ec.jvm_profile_probe(computed, PKG) == ("", "")


def test_a_probed_callee_is_judged_around_its_own_run_and_in_a_finally():
    for trunc, pfd in (("true", "true"), ("true", "false"), ("false", "true"), ("false", "false")):
        line, probed = ec.callee_run("SUB1", "linkedSub1Service", _svc(trunc, pfd), PKG)
        assert probed
        other = {"true": "false", "false": "true"}
        assert f"swapTruncBinary({other[trunc]});" in line and f"swapNumprocPfd({other[pfd]});" in line
        assert line.index("profTruncWas =") < line.index("try { linkedSub1Service.runTask(t); } finally {")
        assert line.index("finally") < line.index("calleeLeak |= profLeak;")
        assert 'region.enter("SUB1", t, linkedSub1Service)' in line


def test_a_callee_without_the_entry_swaps_runs_unprobed():
    line, probed = ec.callee_run("SUB1", "linkedSub1Service", "", PKG)
    assert not probed
    assert "else { linkedSub1Service.runTask(t); } return; }" in line
    assert "cobolrt" not in line
