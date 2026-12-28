"""#12193: `debug_prints` call forms in python, javascript, c and cpp, their lookalikes, and the `io`
border (a console write is one hit, of `debug_prints`; a file write and a stdin read stay `io`)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))  # CI runs plain `pytest`: the root is not on the path
from test_keyword_depth import WRAP  # noqa: E402
from tests.tools.family_planted_runner import run_snippet  # noqa: E402


def _hits(lang: str, family: str, code: str) -> int:
    head, tail, indent = WRAP[lang]
    return run_snippet(lang, family, head + indent + code + tail)


# (language, one statement): a debug print, and not also io
CONSOLE = {
    "python": [
        "sys.stdout.write(line)",
        "sys.stderr.write(line)",
        "sys.stderr.writelines(rows)",
        "sys.__stderr__.write(line)",
        "sys.stdout.buffer.write(chunk)",
        "os.write(2, chunk)",
        "os.write(sys.stdout.fileno(), chunk)",
        "print(line, file=sys.stderr)",
        "print(line, file = sys.stderr)",
        "faulthandler.dump_traceback()",
        "faulthandler.dump_traceback(file=sys.stderr)",
        "traceback.print_exc(file=sys.stderr)",
        "profile_stats.print_stats(10)",
        "timer.print_exc()",
        "click.echo(message)",
        "click.secho(message, fg='red', err=True)",
        "tqdm.write(message)",
    ],
    "javascript": [
        "console.assert(total >= 0, 'negative');",
        "console?.log(value);",
        "console.log?.(value);",
        "process.emitWarning('deprecated');",
        "Deno.stdout.writeSync(bytes);",
        "Deno.stderr.write(bytes);",
        "fs.writeSync(1, line);",
        "fs.writeSync(process.stderr.fd, line);",
    ],
    "c": [
        'printf("%d", n);',
        'wprintf(L"%d", n);',
        'printf_s("%d", n);',
        "putwchar(ch);",
        "putchar_unlocked(ch);",
        "puts_unlocked(text);",
        'dprintf(2, "%d", n);',
        'dprintf(STDERR_FILENO, "%d", n);',
        'fwprintf(stderr, L"%d", n);',
        'fprintf_s(stderr, "%d", n);',
        "fputs(text, stderr);",
        "fputc(ch, stdout);",
        "fwrite(buf, 1, n, stdout);",
        "fputs_unlocked(text, stdout);",
        "write(2, buf, n);",
        "write(STDOUT_FILENO, buf, n);",
        "::write(STDERR_FILENO, buf, n);",
        'psignal(sig, "worker");',
        'herror("resolve");',
        'printk("%d", n);',
        "OutputDebugStringA(text);",
    ],
    "cpp": [
        "std::cout << value;",
        "std::wcerr << value;",
        "cout << value;",
        "cerr << value << endl;",
        'std::print("{}", value);',
        'std::println(stderr, "{}", value);',
        'fmt::print("{}", value);',
        'fmt::println(stdout, "{}", value);',
        "qDebug() << value;",
        'std::perror("connect");',
        'std::printf("%d", n);',
        "std::fputs(text, stderr);",
        "std::fwrite(buf, 1, n, stdout);",
    ],
}

# (language, one statement): no debug print
NOT_CONSOLE = {
    "python": [
        "name = input('name? ')",
        "sys.stdin.readline()",
        "report.write(line)",
        "os.write(fd, chunk)",
        "print(line, file=report)",
        "click.echo(line, file=report)",
        "tqdm.write(line, file=report)",
        "faulthandler.dump_traceback(file=report)",
        "writer = sys.stdout.write",
        "def print(self, value): pass",
    ],
    "javascript": [
        "const log = console.log.bind(console);",
        "const log = console.log;",
        "console.groupEnd();",
        "console.clear();",
        "fs.writeSync(fd, line);",
        "stream.write(line);",
    ],
    "c": [
        'fprintf(fp, "%d", n);',
        "fputs(text, fp);",
        "fwrite(buf, 1, n, fp);",
        "write(fd, buf, n);",
        "dev->write(1, buf, n);",
        "out.printf = printf;",
        'snprintf(buf, len, "%d", n);',
    ],
    "cpp": [
        'fprintf(fp, "%d", n);',
        "file << value;",
        "scout << value;",
        "using std::cout;",
        'std::print(fp, "{}", value);',
        'fmt::print(log_file, "{}", value);',
        'auto text = std::format("{}", value);',
    ],
}

# (language, one statement): still io
STILL_IO = {
    "python": [
        "report.write(line)",
        "os.write(fd, chunk)",
        "name = input('name? ')",
        "sys.stdin.read()",
        "csv.writer(sys.stdout)",
        "json.dump(payload, sys.stdout)",
    ],
    "javascript": ["fs.writeSync(fd, line);"],
    "c": ["fputs(text, fp);", "fwrite(buf, 1, n, fp);", "write(fd, buf, n);"],
    "cpp": ["std::fwrite(buf, 1, n, fp);", "fputc(ch, fp);"],
}


def _cases(table: dict[str, list[str]]) -> list[tuple[str, str]]:
    return [(lang, code) for lang, codes in table.items() for code in codes]


@pytest.mark.parametrize(("lang", "code"), _cases(CONSOLE))
def test_a_console_write_is_a_debug_print_and_not_io(lang: str, code: str) -> None:
    assert _hits(lang, "debug_prints", code) == 1
    assert _hits(lang, "io", code) == 0


@pytest.mark.parametrize(("lang", "code"), _cases(NOT_CONSOLE))
def test_a_lookalike_is_not_a_debug_print(lang: str, code: str) -> None:
    assert _hits(lang, "debug_prints", code) == 0


@pytest.mark.parametrize(("lang", "code"), _cases(STILL_IO))
def test_a_file_write_or_stdin_read_stays_io(lang: str, code: str) -> None:
    assert _hits(lang, "io", code) >= 1
