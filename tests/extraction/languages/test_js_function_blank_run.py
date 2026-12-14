"""javascript func_start's `function` branch on a blank run (the module unit's blanked bodies).

The branch read `function\\s*\\*?\\s+NAME`: after a bare `function` keyword followed by a long blank run
that no name ends, `\\s*` and `\\s+` split the run every way before failing, quadratic in the run. The
module unit (`__global_context__`, #10172) blanks every top-level function's span from its name on, so
its text keeps each `function` keyword followed by the blanked body: react's `_declaration_headers`
spent 1.5 s on one file. `function(?:\\s*\\*)?\\s+NAME` accepts the same strings, has no group, and its
name starts at the same place, so every match is unchanged.
"""

import itertools
import re
import sys
from pathlib import Path

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore

_OLD_HEAD = r"function\s*\*?\s+["
_NEW_HEAD = r"function(?:\s*\*)?\s+["


def _old_and_new():
    new = LANGUAGE_DEFINITIONS["javascript"]["rules"]["func_start"]
    assert new.pattern.count(_NEW_HEAD) == 1
    old = re.compile(new.pattern.replace(_NEW_HEAD, _OLD_HEAD), new.flags)
    return old, new


def test_function_keyword_before_blank_run_is_linear():
    """A bare `function` before 40k blanks took the old branch seconds; now milliseconds."""
    _, func_start = _old_and_new()
    module_text = "export function" + "\n".join(" " * 40 for _ in range(1000)) + "\nfunction"
    assert_redos_immune(func_start, module_text, timeout_sec=1.0)
    assert not func_start.search(module_text)


def test_function_branch_matches_unchanged():
    """Every (prefix, blank/star run, suffix) combination gives the old match list exactly."""
    old, new = _old_and_new()
    prefixes = ["", "x ", "async ", "export ", "export default async", "(", "x = "]
    runs = ["", " ", "\t", "\n", "*", " *", "* ", " * ", "\n*\n", "  \n ", "**", " * * "]
    suffixes = ["f()", "f ()", "f\n(", "$g(a)", "f", "f;", "() {}", "f(a) {}\nfunction g() {}", ""]
    for prefix, run1, run2, suffix in itertools.product(prefixes, runs, runs, suffixes):
        text = prefix + "function" + run1 + run2 + suffix
        a = [(m.span(), m.groups()) for m in old.finditer(text)]
        b = [(m.span(), m.groups()) for m in new.finditer(text)]
        assert a == b, repr(text)
