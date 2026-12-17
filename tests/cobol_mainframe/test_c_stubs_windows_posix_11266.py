"""#11266: no POSIX-only libc call is live under `_WIN32` in an equivalence C stub.

Pull requests compile the stubs on Linux only; MinGW is first seen by the Full Suite Gate on main. This reads the
preprocessor branches instead, so it needs no compiler. It knows `_WIN32` and nothing else: any other condition is
taken as possibly true."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

STUBS = Path(__file__).resolve().parents[1] / "equivalence"

# what MinGW's headers lack (or declare under another name)
POSIX_ONLY = (
    "setenv unsetenv fork waitpid mmap munmap mprotect sysconf sigaction gmtime_r localtime_r timegm "
    "strptime memmem strndup getline realpath mkstemp"
).split()
CALL = re.compile(r"\b(" + "|".join(POSIX_ONLY) + r")\s*\(")
SKIPPED = re.compile(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)
DIRECTIVE = re.compile(r"\s*#\s*(if|ifdef|ifndef|elif|else|endif)\b(.*)")
SHIM = re.compile(r"\s*#\s*define\s+(\w+)")


def _win32(kind: str, condition: str) -> bool | None:
    """Whether the condition holds on MinGW: True, False, or None when it does not turn on `_WIN32` alone."""
    text = condition.strip()
    if kind in ("ifdef", "ifndef"):
        if text != "_WIN32":
            return None
        return kind == "ifdef"
    terms = [t.strip() for t in text.split("&&")]
    if any(re.fullmatch(r"!\s*defined\s*\(\s*_WIN32\s*\)", t) for t in terms):
        return False
    if all(re.fullmatch(r"defined\s*\(\s*_WIN32\s*\)", t) for t in terms):
        return True
    return None


def windows_lines(source: str):
    """(line number, line, under an explicit `_WIN32` branch) for every line MinGW may compile."""
    code = SKIPPED.sub(lambda m: "\n" * m.group().count("\n") or " ", source)
    stack: list[
        list[bool]
    ] = []  # per open #if: [live, on Windows arm, an arm was taken, every arm so far was not Windows]
    for number, line in enumerate(code.splitlines(), 1):
        found = DIRECTIVE.match(line)
        if not found:
            if all(frame[0] for frame in stack):
                yield number, line, any(frame[1] for frame in stack)
            continue
        kind, condition = found.groups()
        if kind == "endif":
            stack.pop()
            continue
        if kind in ("else", "elif"):
            taken = stack[-1][2]
            holds = None if kind == "else" else _win32("if", condition)
            was_not_windows = stack[-1][3]
            live = not taken and holds is not False
            windows = live and (holds is True or (kind == "else" and was_not_windows))
            stack[-1] = [live, windows, taken or holds is True, was_not_windows and holds is not True]
            continue
        holds = _win32(kind, condition)
        stack.append([holds is not False, holds is True, holds is True, holds is False])


def posix_calls(sources: dict[str, str]) -> list[str]:
    """Unshimmed POSIX-only calls. A `#define` in a `_WIN32` branch of any file shims the name for them all: the
    stubs' family files are `#include`d into one translation unit."""
    shimmed = {
        m.group(1)
        for text in sources.values()
        for _, line, win in windows_lines(text)
        if win and (m := SHIM.match(line))
    }
    return [
        f"{name}:{number}: {call}"
        for name, text in sorted(sources.items())
        for number, line, _ in windows_lines(text)
        for call in CALL.findall(line)
        if call not in shimmed
    ]


def test_no_equivalence_stub_calls_a_posix_only_function_on_windows():
    sources = {
        p.relative_to(STUBS).as_posix(): p.read_text(encoding="utf-8")
        for p in sorted(STUBS.rglob("*"))
        if p.suffix in (".c", ".h")
    }
    assert "cics/ggcics.c" in sources
    assert posix_calls(sources) == []


@pytest.mark.parametrize(
    "source",
    [
        'setenv("A", b, 0);',
        "#ifdef _WIN32\nfork();\n#endif",
        "#ifndef _WIN32\nok();\n#else\nfork();\n#endif",
        "#if defined(_WIN32) && !defined(X)\nfork();\n#endif",
        "#ifdef __APPLE__\nfork();\n#endif",
        "#ifdef _WIN32\n#ifdef X\nfork();\n#endif\n#endif",
    ],
)
def test_a_call_windows_would_compile_is_found(source):
    assert posix_calls({"a.c": source})


@pytest.mark.parametrize(
    "source",
    [
        '#ifndef _WIN32\nsetenv("A", b, 0);\n#endif',
        "#ifdef _WIN32\nok();\n#else\nfork();\n#endif",
        "#ifdef _WIN32\nok();\n#elif defined(X)\nfork();\n#endif",
        "#ifndef _WIN32\n#ifdef X\nfork();\n#endif\n#endif",
        "#ifdef _WIN32\n#define gmtime_r gg_gmtime_r\n#endif\ngmtime_r(&t, &u);",
        '/* fork() */\n// mmap()\nputs("setenv(");',
        "child_fork(); my.getline_x();",
    ],
)
def test_a_call_windows_never_compiles_or_a_shim_is_not_reported(source):
    assert posix_calls({"a.c": source}) == []
