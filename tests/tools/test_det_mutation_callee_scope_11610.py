"""#11610: a CALLed subprogram's Java-only entry points it is never reached through (from any other port file, via
`<field>.getObject().<entry>(...)`) are out of scope for det-mutation, the same way a case's own kind already drops
entry points its harness never calls. Found on carddemo-cbstm03a/Cbstm03bService.java: CBSTM03A reaches CBSTM03B
only through `handleCall`, so `runProgram` / `runBatch` were sampled and hand-reasoned 42 times over (#11193,
PR #11604) for nothing the case can ever observe."""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import det_mutation as dm  # noqa: E402

CALLER = """\
public class ACallerService {
    private final ObjectProvider<BCalleeService> bCalleeService;

    public int process() {
        int rc = bCalleeService.getObject().handleCall(arg);
        log(0);
        return rc;
    }
}
"""

CALLEE = """\
public class BCalleeService {
    public int runProgram() {
        return 0;
    }

    public int runBatch(List<Dd> dds, String parm) {
        return 0;
    }

    public int handleCall(Arg arg) {
        return 1;
    }
}
"""


def _port(tmp_path: Path, caller: str = CALLER, callee: str = CALLEE) -> Path:
    port = tmp_path / "port"
    (port / "service").mkdir(parents=True, exist_ok=True)
    (port / "service" / "ACallerService.java").write_text(caller, encoding="utf-8")
    (port / "service" / "BCalleeService.java").write_text(callee, encoding="utf-8")
    return port


def test_callee_invoked_entry_points_finds_the_one_entry_actually_called(tmp_path):
    port = _port(tmp_path)
    texts = {f.relative_to(port).as_posix(): f.read_text(encoding="utf-8") for f in port.glob(dm.FILES)}
    assert dm.callee_invoked_entry_points(texts) == {"BCalleeService": {"handleCall"}}


def test_scope_filter_drops_the_callees_unused_entry_points(tmp_path):
    import mutation as mu  # noqa: PLC0415

    port = _port(tmp_path)
    every = mu.all_mutants(port, set(mu.OPERATORS), dm.FILES)
    select = dm.scope_filter("batch", port)  # "batch"'s own SCOPE never mentions runProgram/runBatch
    in_scope = select(every)

    callee_text = (port / "service" / "BCalleeService.java").read_text(encoding="utf-8")
    unused_spans = dm.member_spans(callee_text, ("runProgram", "runBatch"))
    used_spans = dm.member_spans(callee_text, ("handleCall",))
    assert unused_spans and used_spans  # the fixture actually has both

    dropped = {m.id for m in every} - {m.id for m in in_scope}
    dropped_mutants = [m for m in every if m.id in dropped]
    assert dropped_mutants, "runProgram/runBatch in BCalleeService should have been dropped"
    assert all(m.file == "service/BCalleeService.java" for m in dropped_mutants)
    assert all(any(a <= m.line <= b for a, b in unused_spans) for m in dropped_mutants)
    # handleCall and everything in the caller stay in scope
    assert any(m.file == "service/ACallerService.java" for m in in_scope)
    kept_callee = [m for m in in_scope if m.file == "service/BCalleeService.java"]
    assert kept_callee and all(any(a <= m.line <= b for a, b in used_spans) for m in kept_callee)


def test_self_recursive_call_never_narrows_its_own_entry_points(tmp_path):
    """A class calling itself through `.getObject()` (self-recursive CALL) must not shrink its own scope: the
    harness's real entry for the case's own top-level program never shows up as a `.getObject()` call at all, so
    treating a self-call as 'the only entry used' would be wrong."""
    recursive = """\
public class ACallerService {
    private final ObjectProvider<ACallerService> aCallerService;

    public int runTask() {
        int rc = aCallerService.getObject().handleCall(arg);
        return rc;
    }

    public int handleCall(Arg arg) {
        return 1;
    }
}
"""
    port = tmp_path / "port"
    (port / "service").mkdir(parents=True, exist_ok=True)
    (port / "service" / "ACallerService.java").write_text(recursive, encoding="utf-8")
    texts = {f.relative_to(port).as_posix(): f.read_text(encoding="utf-8") for f in port.glob(dm.FILES)}
    assert dm.callee_invoked_entry_points(texts) == {}


def test_a_callee_never_called_through_getobject_keeps_its_full_scope(tmp_path):
    """No cross-file `.getObject()` call resolves to BCalleeService: its own case-kind scope is untouched, same as
    before this change (a class merely present in the port, never invoked that way, is not restricted)."""
    import mutation as mu  # noqa: PLC0415

    caller_no_call = """\
public class ACallerService {
    public int runTask() {
        return 0;
    }
}
"""
    port = _port(tmp_path, caller=caller_no_call)
    every = mu.all_mutants(port, set(mu.OPERATORS), dm.FILES)
    select = dm.scope_filter("batch", port)
    in_scope = select(every)
    assert any(m.file == "service/BCalleeService.java" and m.line < 5 for m in in_scope)  # runProgram kept
