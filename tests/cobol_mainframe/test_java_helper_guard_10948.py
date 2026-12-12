"""#10948: a test that uses the shared JDK helpers of test_det_programs must skip on `_java() is None`.

`_java()` is None unless JDK_17 / JAVA_HOME holds a javac. A guard on `shutil.which("javac")` alone passes on a runner
with a javac on PATH and no such variable (Windows CI), and the helper then crashes with
`TypeError: unsupported operand type(s) for /: 'NoneType' and 'str'`.
"""

import re
from pathlib import Path

HERE = Path(__file__).parent
HELPERS = ("_java_run", "_java_run_batch", "_runtime_classes")
IMPORT = re.compile(r"from (?:tests\.cobol_mainframe\.)?test_det_programs import ([^\n(]+|\([^)]*\))")


def _helper_users():
    for f in sorted(HERE.glob("test_*.py")):
        if f.name == Path(__file__).name:
            continue
        text = f.read_text(encoding="utf-8")
        names = {n.strip() for m in IMPORT.finditer(text) for n in re.sub(r"[()\n]", " ", m.group(1)).split(",")}
        if f.name == "test_det_programs.py" or names & set(HELPERS):
            yield f, text


def test_helper_users_guard_on_the_helpers_own_jdk_lookup():
    bad = []
    for f, text in _helper_users():
        if "_java()" not in text:
            bad.append(f"{f.name}: uses the helpers but never checks _java()")
        for m in re.finditer(r"skipif\(([^\n]*)", text):
            cond = m.group(1)
            if 'which("javac")' in cond and "_java()" not in cond:
                bad.append(f"{f.name}: skipif on which('javac') without _java(): {cond[:80]}")
    assert not bad, "\n".join(bad)


def test_the_scan_finds_the_helper_users():
    names = {f.name for f, _ in _helper_users()}
    assert {"test_det_programs.py", "test_batch_sort_run_4268.py"} <= names
