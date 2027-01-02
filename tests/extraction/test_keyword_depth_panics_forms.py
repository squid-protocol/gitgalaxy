"""#12185: the `panics_and_aborts` forms added beyond the blind cases (C family, Rust, Go, scripting, JVM and .NET), and their lookalikes."""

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
        "verr(2, fmt, ap);",
        "verrx(EX_USAGE, fmt, ap);",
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
    "javascript": [
        'assert.strict.fail("no");',
        'chai.assert.fail("no");',
        'expect.fail("unreachable");',
        "Deno.exit(1);",
    ],
    "csharp": [
        'Debug.Fail("bad state");',
        'Trace.Fail("bad state");',
        "Application.Exit();",
        "ExceptionDispatchInfo.Capture(ex).Throw();",
        "System.Runtime.ExceptionServices.ExceptionDispatchInfo.Throw(ex);",
        'NUnit.Framework.Assert.Fail("x");',
    ],
    "kotlin": [
        "kotlin.system.exitProcess(1)",
        'kotlin.error("bad state")',
        "Runtime.getRuntime().exit(2)",
        "Process.killProcess(Process.myPid())",
        "android.os.Process.killProcess(android.os.Process.myPid())",
    ],
    "ruby": [
        "exit",
        "exit 1 if failed",
        "Kernel.exit(1)",
        "Process.exit(false)",
        'trap("INT") { exit }',
        "throw :done",
        "flunk 'no such record'",
    ],
    "php": [
        "user_error('bad; state', E_USER_ERROR);",
        "\\trigger_error(sprintf('%s', $m), E_USER_ERROR);",
        'Assert::fail("no");',
        "self::fail('no exception');",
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
        'ADD_FAILURE() << "soft";',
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
    "javascript": [
        'result.assert.fail("x");',
        "const report = expect.fail;",
        "promise.catch(done.fail);",
        "Deno.exitCode = 1;",
        'fail("no");',
    ],
    "csharp": [
        "Assert.Failures.Clear();",
        "result.Fail();",
        "Application.ExitThreadCount++;",
        "var info = ExceptionDispatchInfo.Capture(ex);",
    ],
    "kotlin": [
        "import kotlin.system.exitProcess",
        'result.fail("x")',
        "fun fail(message: String): Nothing",
        "Process.killProcess(childPid)",
        "fail(listener)",
    ],
    "ruby": [
        "def exit",
        "worker.exit",
        "status = :exit",
        "run(exit: true)",
        "exit = gets",
        "return if exit?",
        "at_exit { cleanup }",
        "queue.throw :x",
        "def throw(tag)",
        "pitcher.throw(ball)",
        "job.flunk",
    ],
    "php": [
        "trigger_error('deprecated', E_USER_WARNING);",
        "trigger_error('x'); $level = E_USER_ERROR;",
        "$this->fail($exception);",
        "$job->fail('x');",
        "Assert::failureCount();",
    ],
}
WRAP = {
    "c": ("void f(void) {\n", "\n}\n", "  "),
    "cpp": ("void f() {\n", "\n}\n", "  "),
    "rust": ("fn f() {\n", "\n}\n", "    "),
    "go": ("package p\n\nfunc f() {\n", "\n}\n", "\t"),
    "python": ("def f(self):\n", "\n", "    "),
    "javascript": ("function f() {\n", "\n}\n", "  "),
    "csharp": ("class C {\n    void F() {\n", "\n    }\n}\n", "        "),
    "kotlin": ("fun f() {\n", "\n}\n", "    "),
    "ruby": ("def f\n", "\nend\n", "  "),
    "php": ("<?php\nfunction f() {\n", "\n}\n", "    "),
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


@pytest.mark.parametrize(
    ("lang", "line"),
    [
        ("go", 't.Fatalf("x: %v", err)'),
        ("go", "t.FailNow()"),
        ("go", "b.Fatal(err)"),
        ("go", 's.T().Fatal("x")'),
        ("c", "longjmp(env, 1);"),
        ("objective-c", "siglongjmp(env, 1);"),
    ],
)
def test_hidden_look_leftovers_are_sites(lang: str, line: str) -> None:
    assert run_snippet(lang, "panics_and_aborts", line + "\n") == 1


@pytest.mark.parametrize(
    ("lang", "line"),
    [
        ("go", 't.Errorf("x")'),
        ("go", "c.Fatal(err)"),
        ("c", "void longjmp(jmp_buf env, int v);"),
    ],
)
def test_hidden_look_leftover_lookalikes(lang: str, line: str) -> None:
    assert run_snippet(lang, "panics_and_aborts", line + "\n") == 0


# #12185 slice 3: a name written bare ends the context only when the file imports it.
JAVA_CALL = "class A {{ void t() {{\n    {0}\n}} }}\n"
IMPORTED = [
    ("java", "import static org.junit.Assert.fail;\n", 'fail("x");'),
    ("java", "import static org.junit.Assert.*;\n", "fail();"),
    ("java", "import static org.junit.jupiter.api.Assertions.fail;\n", 'fail("x");'),
    ("java", "import static org.testng.Assert.fail;\n", 'fail("x");'),
    (
        "java",
        "import static org.assertj.core.api.Assertions.*;\n",
        "failBecauseExceptionWasNotThrown(IOException.class);",
    ),
    ("java", "import static org.assertj.core.api.Fail.shouldHaveThrown;\n", "shouldHaveThrown(IOException.class);"),
    ("java", "import static java.lang.System.exit;\n", "exit(1);"),
    ("java", "import static org.junit.Assert.fail;\n", 'switch (k) { case 1 -> fail("x"); default -> {} }'),
    ("java", "", 'Fail.fail("x");'),
    ("java", "", "Process.killProcess(Process.myPid());"),
    ("csharp", "using static NUnit.Framework.Assert;\n", 'Fail("x");'),
    ("csharp", "using static Xunit.Assert;\n", 'Fail("x");'),
    ("csharp", "global using static System.Environment;\n", "Exit(1);"),
]
NOT_IMPORTED = [
    ("java", "", 'fail("x");'),
    ("java", "import static com.example.Jobs.fail;\n", 'fail("x");'),
    ("java", "import static org.junit.Assert.assertEquals;\n", 'fail("x");'),
    ("java", "import static org.junit.Assert.*;\n", 'job.fail("x");'),
    ("java", "import static org.junit.Assert.*;\n", 'log("call fail() now"); // fail();'),
    ("java", "", "exit(1);"),
    ("csharp", "", 'Fail("x");'),
    ("csharp", "using static NUnit.Framework.Assert;\n", 'job.Fail("x");'),
]


@pytest.mark.parametrize(("lang", "head", "call"), IMPORTED)
def test_imported_bare_ending_call_counts_once(lang: str, head: str, call: str) -> None:
    assert run_snippet(lang, "panics_and_aborts", head + JAVA_CALL.format(call)) == 1


@pytest.mark.parametrize(("lang", "head", "call"), NOT_IMPORTED)
def test_bare_name_without_its_import_does_not_count(lang: str, head: str, call: str) -> None:
    assert run_snippet(lang, "panics_and_aborts", head + JAVA_CALL.format(call)) == 0


def test_a_junit3_class_and_a_file_of_its_own_fail() -> None:
    junit3 = 'public class ATest extends TestCase {\n    public void testA() {\n        fail("x");\n    }\n}\n'
    assert run_snippet("java", "panics_and_aborts", junit3) == 1
    own = 'import static org.junit.Assert.*;\nclass A {\n    void fail(String m) { log(m); }\n    void t() { fail("x"); }\n}\n'
    assert run_snippet("java", "panics_and_aborts", own) == 0


@pytest.mark.parametrize("lang", ["java", "kotlin"])
def test_an_import_line_alone_is_no_site(lang: str) -> None:
    assert run_snippet(lang, "panics_and_aborts", "import org.junit.Assert.fail;\n") == 0


@pytest.mark.parametrize(
    "imported", ["org.junit.Assert.fail", "org.junit.jupiter.api.fail", "kotlin.test.*", "org.junit.Assert.*"]
)
def test_kotlin_imported_fail_is_a_site_without_a_string(imported: str) -> None:
    assert run_snippet("kotlin", "panics_and_aborts", f"import {imported}\nfun t() {{\n    x {{ fail() }}\n}}\n") == 1


@pytest.mark.parametrize(
    "code",
    [
        "fun t() {\n    fail()\n}\n",
        "import org.junit.Assert.fail as boom\nfun t() {\n    fail()\n}\n",
        "import kotlin.test.*\nfun fail() {}\nfun t() {\n    fail()\n}\n",
        "import org.junit.Assert.fail\nfun t() {\n    job.fail()\n}\n",
    ],
)
def test_kotlin_bare_fail_not_imported_is_no_site(code: str) -> None:
    assert run_snippet("kotlin", "panics_and_aborts", code) == 0


_JUNIT3_KT = (
    "import junit.framework.TestCase\nclass ATest : TestCase() {\n    fun testA() {\n        fail()\n    }\n}\n"
)


@pytest.mark.parametrize(
    ("lang", "code", "expected"),
    [
        # Swift: an NSException raised by a call, and a signal
        ("swift", 'NSException(name: .genericException, reason: "closed").raise()', 1),
        (
            "swift",
            'NSException(\n    name: NSExceptionName("Bad"),\n    reason: String(format: "id %d", id),\n    userInfo: nil\n).raise()',
            1,
        ),
        ("swift", 'NSException.raise(.genericException, format: "bad %@", arguments: list)', 1),
        ("swift", "pendingException?.raise()", 1),
        ("swift", "raise(SIGABRT)", 1),
        ("swift", 'let e = NSException(name: .genericException, reason: "closed")', 0),
        ("swift", "bus.raise()", 0),
        ("swift", "func raise(_ level: Int) {}", 0),
        ("swift", "volume.raise(SIGNAL_LEVEL)", 0),
        # Kotlin: a type argument, and JUnit 3's inherited fail
        ("kotlin", 'val x = fail<String>("no route")', 1),
        ("kotlin", "import org.junit.jupiter.api.fail\nfun t() {\n    val x = fail<Map<String, Int>>()\n}\n", 1),
        ("kotlin", "fun t() {\n    val x = fail<String>()\n}\n", 0),
        ("kotlin", "import kotlin.test.*\nfun <T> fail(): T = TODO\nfun t() {\n    fail<String>()\n}\n", 0),
        ("kotlin", _JUNIT3_KT, 1),
        ("kotlin", "val t = object : junit.framework.TestCase() {\n    fun a() {\n        fail()\n    }\n}\n", 1),
        ("kotlin", _JUNIT3_KT.replace("junit.framework.TestCase", "com.example.TestCase"), 0),
        ("kotlin", "import junit.framework.TestCase\nfun t(c: TestCase) {\n    fail()\n}\n", 0),
        # Python: bare names only under their import
        ("python", "from pytest import fail\n\ndef test_a():\n    fail()\n", 1),
        ("python", "from pytest import (\n    fixture,\n    fail,\n)\n\ndef test_a():\n    fail('x')\n", 1),
        ("python", "from os import _exit, getpid\n_exit(1)\n", 1),
        ("python", "from os import _exit\nos._exit(1)\n", 1),
        ("python", "def test_a():\n    fail('x')\n    _exit(1)\n", 0),
        ("python", "from pytest import fail as boom\nfail('x')\n", 0),
        ("python", "from jobs import fail\nfail(job)\n", 0),
        ("python", "from pytest import fail\n\ndef fail(msg):\n    log(msg)\n\nfail('x')\n", 0),
        ("python", "from pytest import fail\njob.fail()\n", 0),
        ("python", "from pytest import fixture\nimport os\n_exit(2)\n", 0),
    ],
)
def test_constructed_typed_and_imported_ending_calls(lang: str, code: str, expected: int) -> None:
    assert run_snippet(lang, "panics_and_aborts", code) == expected, code


_JS_ASSERT = 'import { fail, unreachable } from "@std/assert";\n'
_SPOCK = "class ASpec extends Specification {\n    def run() {\n        %s\n    }\n}\n"


@pytest.mark.parametrize(
    ("lang", "code", "expected"),
    [
        # TypeScript / JavaScript: runtime exits, and bare names only under their import
        *[
            (lang, code, expected)
            for lang in ("javascript", "typescript")
            for code, expected in [
                ('import { exit } from "node:process";\nexit(1);', 1),
                ('const { exit } = require("process");\nexit(1);', 1),
                (_JS_ASSERT + 'fail("x");\nunreachable();', 2),
                ('import { unreachable } from "https://deno.land/std@0.224.0/assert/mod.ts";\nunreachable();', 1),
                ('import { fail } from "node:assert";\nfail("x");', 1),
                ("exit(1);", 0),
                ('fail("x");', 0),
                ("unreachable();", 0),
                ('import { exit as quit } from "process";\nexit(1);', 0),
                ('import { fail } from "./jobs";\nfail("x");', 0),
                (_JS_ASSERT + 'job.fail("x");', 0),
                ('const s = "Deno.exit(1)"; // process.exit(1)', 0),
            ]
        ],
        ("typescript", "interface Job {\n  exit(): void;\n}", 0),
        # Groovy: a framework's bare fail, qualified fails, and no double count or member name
        ("groovy", 'import static org.junit.Assert.fail\nfail "x"', 1),
        ("groovy", 'import static org.junit.jupiter.api.Assertions.*\nfail("x")', 1),
        ("groovy", _SPOCK % 'fail("x")', 1),
        ("groovy", 'GroovyAssert.fail("x")', 1),
        ("groovy", 'Assumptions.abort("x")', 1),
        ("groovy", 'throw new GradleException("x")', 1),
        ("groovy", 'new GradleException("x")', 1),
        ("groovy", 'fail("x")', 0),
        ("groovy", _SPOCK % 'job.fail("x")', 0),
        ("groovy", "class ASpec extends Specification {\n    def fail(m) {}\n    def run() { fail(1) }\n}\n", 0),
        ("groovy", "import static org.junit.Assert.fail\nimport org.gradle.api.GradleException", 0),
        ("groovy", "def x = map.throw\ndef y = [throw: 1]", 0),
        # Scala: typed and qualified fails, suite-only forms, and another object's abort / exit
        ("scala", 'fail[Int]("x")', 1),
        ("scala", 'Assertions.fail("x")', 1),
        ("scala", 'org.scalatest.Assertions.fail("x")', 1),
        ("scala", 'this.fail("x")', 1),
        ("scala", 'Assumptions.abort("x")', 1),
        ("scala", "Platform.exit()", 1),
        ("scala", "Exit.exit(1)", 1),
        ("scala", "import org.scalatest.flatspec.AnyFlatSpec\nx match {\n  case _ => fail\n}\n", 1),
        ("scala", 'class ASuite extends FunSuite {\n  cancel("x")\n}\n', 1),
        ("scala", "queue.abort()", 0),
        ("scala", "dialog.exit()", 0),
        ("scala", "val x = fail", 0),
        ("scala", 'cancel("x")', 0),
        ("scala", "import org.scalatest.funsuite.AnyFunSuite\ntimer.cancel()\ndef fail: Unit = ()\n", 0),
    ],
)
def test_framework_and_runtime_ending_forms(lang: str, code: str, expected: int) -> None:
    assert run_snippet(lang, "panics_and_aborts", code + "\n") == expected, code
