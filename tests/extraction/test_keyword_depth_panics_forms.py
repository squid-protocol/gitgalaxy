"""#12185: the `panics_and_aborts` forms added for C, C++, Rust, Go and Python beyond the blind cases, and their lookalikes."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # CI runs plain `pytest`: the root is not on the path
from tests.tools.family_planted_runner import run_snippet  # noqa: E402

# One line per site, then one line per lookalike: each set is scanned once per language.
SITES = {
    "c": [
        'err(1, "open %s", path);',
        'err(EXIT_FAILURE, "open");',
        'verr(2, fmt, ap);',
        'verrx(EX_USAGE, fmt, ap);',
        "raise(SIGKILL);",
        "__builtin_abort();",
        "__builtin_unreachable();",
        'g_error("bad state %d", s);',
        'panic("no root device");',
        "BUG();",
    ],
    "cpp": [
        'errx(1, "bad");',
        "std::raise(SIGABRT);",
        "std::rethrow_exception(e);",
        "FAIL();",
        'GTEST_FAIL() << "no frame";',
        'FAIL("unreached");',
        'BOOST_FAIL("unreached");',
    ],
    "rust": [
        "todo!();",
        "panic_any(Error::Closed);",
        "std::panic::panic_any::<u8>(1);",
        "unsafe { std::hint::unreachable_unchecked() }",
    ],
    "go": [
        "logrus.Fatal(err)",
        "logrus.Panicln(err)",
        "logrus.Exit(1)",
        "klog.Fatalf(msg)",
        "klog.Exit(err)",
        "glog.Exitf(msg)",
        "glog.FatalDepth(1, err)",
    ],
    "python": [
        'pytest.exit("database is down")',
        'self.fail("no error raised")',
        "assert_never(value)",
    ],
}
LOOKALIKES = {
    "c": [
        'err(dev, "probe failed");',
        "void err(int code, const char *fmt, ...);",
        "void errx(int code, const char *fmt, ...);",
        "raise(SIGUSR1);",
        "bus->raise(SIGABRT);",
        "void unreachable(void);",
        "[[noreturn]] inline void unreachable() {}",
        "static int panic(lua_State *L);",
        "void g_error(const char *domain);",
        "ops.BUG();",
        "int errors = count_err(1, x);",
        'log_line("call errx(1) to stop");',
        "/* then __builtin_trap() */",
    ],
    "cpp": [
        "queue.rethrow_exception(e);",
        "ADD_FAILURE() << \"soft\";",
        "result.FAIL();",
        "Status s = FAIL(code);",
        "// FAIL() would stop here",
    ],
    "rust": [
        "use std::panic::{panic_any, resume_unwind};",
        "fn resume_unwind(payload: Payload) {}",
        "queue.panic_any(x);",
        "my_todo!();",
    ],
    "go": [
        "logrus.Errorf(msg)",
        "logrus.PanicLevel.String()",
        "klog.ExitFlushTimeout.String()",
        'klog.Info("syscall.Exit is not called")',
    ],
    "python": [
        "def assert_never(value): ...",
        "self.failed(task)",
        "self.fail_count += 1",
        "signal.alarm(1)",
    ],
}
WRAP = {
    "c": ("void f(void) {\n", "\n}\n", "  "),
    "cpp": ("void f() {\n", "\n}\n", "  "),
    "rust": ("fn f() {\n", "\n}\n", "    "),
    "go": ("package p\n\nfunc f() {\n", "\n}\n", "\t"),
    "python": ("def f(self):\n", "\n", "    "),
}


def _hits(lang: str, line: str) -> int:
    head, tail, indent = WRAP[lang]
    return run_snippet(lang, "panics_and_aborts", head + indent + line + tail)


@pytest.mark.parametrize("lang", sorted(SITES))
def test_every_form_is_a_site(lang: str) -> None:
    assert [line for line in SITES[lang] if not _hits(lang, line)] == []


@pytest.mark.parametrize("lang", sorted(LOOKALIKES))
def test_no_lookalike_is_a_site(lang: str) -> None:
    assert [line for line in LOOKALIKES[lang] if _hits(lang, line)] == []
