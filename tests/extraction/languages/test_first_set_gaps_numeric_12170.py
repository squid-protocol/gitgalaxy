"""#12170: Ada, Fortran, MATLAB, Crystal, Tcl and Scheme forms the blind first sets found missing, and lookalikes they
found counted. Each is settled by its family's contract or a ruling in signal_contracts.py."""

import pytest

from tests.tools.family_planted_runner import run_snippet

WRAP = {
    "ada": "procedure Demo is\nbegin\n   {}\nend Demo;\n",
    "fortran": "subroutine demo()\n  {}\nend subroutine demo\n",
    "matlab": "function demo()\n  {}\nend\n",
    "crystal": "def demo\n  {}\nend\n",
    "tcl": "proc demo {{}} {{\n    {}\n}}\n",
    "scheme": "(define (demo)\n  {})\n",
}

FOUND = [
    ("ada", "branch", "select Queue.Take (Item); or delay 1.0; end select;"),
    ("ada", "high_risk_execution", "GNAT.OS_Lib.Spawn (Tool, Arguments, Status);"),
    ("ada", "io", "Put_Line (Report, Text);"),
    ("ada", "safety", "if Reading'Valid then Total := 1; end if;"),
    ("ada", "safety_bypasses", "pragma Warnings (Off);"),
    ("ada", "cleanup", "Close (Report);"),
    ("ada", "panics_and_aborts", "Ada.Exceptions.Raise_Exception (Bad'Identity, Text);"),
    ("ada", "sync_locks", "Suspend_Until_True (Ready);"),
    ("fortran", "state_mutation", "if (n > 4) total = 0"),
    ("fortran", "scientific", "y = dsqrt(x)"),
    ("fortran", "scientific", "call dgesv(n, 1, a, n, piv, b, n, info)"),
    ("fortran", "bitwise_ops", "k = shiftl(j, 3)"),
    ("fortran", "concurrency", "do concurrent (i = 1:n)"),
    ("fortran", "safety_bypasses", "bits = transfer(x, 1_8)"),
    ("fortran", "explicit_casts", "bits = transfer(x, 1_8)"),
    ("fortran", "cleanup", "call mpi_comm_free(row, ierr)"),
    ("fortran", "debug_prints", "write(error_unit, *) 'late'"),
    ("matlab", "scientific", "z = hypot(x, y);"),
    ("matlab", "io", "txt = fileread(name);"),
    ("matlab", "state_mutation", "set(ax, 'XLim', [0 1]);"),
    ("matlab", "reflection_metaprogramming", "v = cfg.(key);"),
    ("matlab", "safety_bypasses", "u = typecast(s, 'uint32');"),
    ("matlab", "high_risk_execution", "loadlibrary('codec');"),
    ("matlab", "panics_and_aborts", "exit(2);"),
    ("matlab", "sync_locks", "spmdBarrier;"),
    ("crystal", "safety", "limit = opts.fetch(:limit, 10)"),
    ("crystal", "bitwise_ops", "flags |= 4"),
    ("crystal", "sync_locks", "guard.synchronize { step }"),
    ("crystal", "reflection_metaprogramming", "label = item.class"),
    ("crystal", "thread_sleeps", "sleep pause_span"),
    ("crystal", "cleanup", 'File.delete("old.tmp")'),
    ("crystal", "scientific", "r = Math.hypot(a, b)"),
    ("tcl", "branch", "set side [expr {$n > 2 ? 1 : 0}]"),
    ("tcl", "safety", "if {[string is double -strict $raw]} { set ok 1 }"),
    ("tcl", "safety_bypasses", "catch {flush_all $q}"),
    ("tcl", "high_risk_execution", 'set p [open "|ls -l" r]'),
    ("tcl", "io", "puts $out $row"),
    ("tcl", "io", "foreach f [glob *.csv] { incr n }"),
    ("tcl", "state_mutation", "unset seen($key)"),
    ("tcl", "concurrency", "tpool::post $pool $job"),
    ("tcl", "reflection_metaprogramming", "set src [info body $name]"),
    ("tcl", "telemetry", "${log}::warn $text"),
    ("tcl", "debug_prints", "puts stderr $text"),
    ("tcl", "panics_and_aborts", "throw {APP BAD} $text"),
    ("tcl", "thread_sleeps", "after $pause"),
    ("tcl", "cleanup", "interp delete $box"),
    ("tcl", "events", "event generate . <<Saved>>"),
    ("scheme", "branch", "(match shape ((list a b) a))"),
    ("scheme", "safety", "(with-handlers ([exn:fail? report]) (go))"),
    ("scheme", "safety", "(hash-ref opts 'depth 4)"),
    ("scheme", "safety_bypasses", "(unsafe-car xs)"),
    ("scheme", "safety_bypasses", "(guard (e (else #f)) (go))"),
    ("scheme", "high_risk_execution", '(system "make all")'),
    ("scheme", "io", "(display row out)"),
    ("scheme", "io", "(get-u8 in)"),
    ("scheme", "state_mutation", "(node-next-set! a b)"),
    ("scheme", "concurrency", "(thread (lambda () (go)))"),
    ("scheme", "sync_locks", "(semaphore-wait ready)"),
    ("scheme", "bitwise_ops", "(fxlogand a 7)"),
    ("scheme", "scientific", "(flsqrt x)"),
    ("scheme", "reflection_metaprogramming", "(datum->syntax stx name)"),
    ("scheme", "debug_prints", '(eprintf "late ~a" n)'),
    ("scheme", "panics_and_aborts", "(raise-continuable note)"),
    ("scheme", "thread_sleeps", "(sync/timeout 2 done)"),
    ("scheme", "test", "(check-exn exn:fail? go)"),
    ("scheme", "telemetry", '(log-warning "late")'),
    ("scheme", "cleanup", "(delete-file old)"),
]
NOT_FOUND = [
    ("ada", "debug_prints", "Put_Line (Report, Text);"),
    ("ada", "bitwise_ops", "Ready := Open and Idle;"),
    ("ada", "bitwise_ops", "K := Rotate_Left (J, 3);"),
    ("ada", "io", "Name := Ada.Directories.Simple_Name (Path);"),
    ("fortran", "scientific", "k = floor(x)"),
    ("fortran", "bitwise_ops", "k = ishftc(j, 3)"),
    ("fortran", "io", "write(*, *) 'late'"),
    ("matlab", "scientific", "k = floor(x);"),
    ("matlab", "high_risk_execution", "h = @system;"),
    ("matlab", "debug_prints", "warning('off', id);"),
    ("matlab", "telemetry", "lg = log4m.getLogger('a.log');"),
    ("crystal", "io", 'name = File.join("a", "b")'),
    ("crystal", "concurrency", "jobs.send(1)"),
    ("crystal", "sync_locks", "guard = Mutex.new"),
    ("crystal", "scientific", "top = Math.max(a, b)"),
    ("crystal", "debug_prints", "out.puts row"),
    ("tcl", "bitwise_ops", "exec cat $name | sort"),
    ("tcl", "bitwise_ops", "event generate . <<Saved>>"),
    ("tcl", "io", "set base [file tail $path]"),
    ("tcl", "scientific", "set n [expr {$n + 1}]"),
    ("tcl", "debug_prints", "puts $out $row"),
    ("tcl", "panics_and_aborts", "lappend kinds error"),
    ("tcl", "cleanup", "unset seen($key)"),
    ("tcl", "concurrency", "after 250"),
    ("tcl", "concurrency", "thread::mutex lock $m"),
    ("tcl", "telemetry", "logger::init app"),
    ("scheme", "io", "(display row)"),
    ("scheme", "io", "(write row (current-error-port))"),
    ("scheme", "debug_prints", "(display row out)"),
    ("scheme", "scientific", "(floor x)"),
    ("scheme", "concurrency", "(mutex-lock! m)"),
    ("scheme", "concurrency", "(let ([thread (current-thread)]) (go))"),
    ("scheme", "sync_locks", "(define m (make-mutex))"),
    ("scheme", "safety", "(hash-ref opts 'depth)"),
    ("scheme", "test_skip", '(test-expect-fail "old")'),
    ("scheme", "calls_out", "(import (scheme base))"),
]


def _count(lang, family, code):
    return run_snippet(lang, family, WRAP[lang].format(code))


@pytest.mark.parametrize(("lang", "family", "code"), FOUND, ids=lambda v: v[:40])
def test_form_is_found(lang, family, code):
    assert _count(lang, family, code) > _count(lang, family, "")


@pytest.mark.parametrize(("lang", "family", "code"), NOT_FOUND, ids=lambda v: v[:40])
def test_lookalike_is_left_alone(lang, family, code):
    assert _count(lang, family, code) == _count(lang, family, "")
