"""#9607: Python `safety_bypasses` counts the lint and type-checker pragmas that live in comments."""

import os
import sys

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.prism import Prism
from gitgalaxy.standards.gitgalaxy_config import LEXICAL_FAMILY_HEURISTICS
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_TESTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)

from _timing import REDOS_LIMIT_S, assert_cpu_below  # noqa: E402

RAW = LANGUAGE_DEFINITIONS["python"]["raw_directive_rules"]["safety_bypasses"]


def _raw_hits(src):
    return sum(1 for m in RAW.finditer(src) if m.group("hit"))


def _scanned(src):
    streams = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(src, "python")
    result = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(
        code_stream=streams["code_stream"], comment_stream=streams["comment_stream"], raw_content=src
    )
    return result["equations"]["safety_bypasses"]


@pytest.mark.parametrize(
    "line",
    [
        "x = o.a  # type: ignore",
        "x = o.a  # type: ignore[attr-defined]",
        "x = o.a  #type:ignore",
        "import os  # noqa",
        "import os  # noqa: F401",
        "import os  # NOQA",
        "# flake8: noqa",
        "# ruff: noqa: E501",
        "x = f()  # pylint: disable=broad-except",
        "# pylint: disable-next=no-member",
        "# pylint: skip-file",
        "# mypy: ignore-errors",
        '# mypy: disable-error-code="attr-defined"',
        "x = o.a  # pyright: ignore[reportGeneralTypeIssues]",
        "x = o.a  # pyrefly: ignore",
        "x = o.a  # ty: ignore",
        "# pytype: disable=attribute-error",
        "x = o.a  # pyre-ignore[16]",
        "# pyre-fixme[6]: wrong type",
        "x = f()  # nosec B602",
        "x = f()  # needed by the plugin loader  # noqa: F401",
        "x = o.a  # type: ignore[attr-defined]  # noqa: E501",
        "x = '#'  # noqa",
        "x = 'it\\'s'  # noqa",
        'x = """a\nb"""  # noqa',
        "# don't reorder\nimport os  # noqa",
    ],
)
def test_pragma_counts_once(line):
    assert _scanned(line + "\n") == 1


@pytest.mark.parametrize(
    "src",
    [
        'x = "add # type: ignore or # noqa to silence it"',
        "x = '# pylint: disable=all'",
        'def f():\n    """Never use # type: ignore or # noqa here."""\n    return 1',
        'x = f"""\n{a}  # noqa\n"""',
        "x = '''\n# type: ignore\n'''",
        'x = """unterminated\n# noqa',
        'x = "continued \\\n# noqa"',
        "noqa_count = 3\nignore_errors = True",
        "# we ignore the type here, noqa is not wanted",
        "# put `# noqa` after the import to silence it",
        "# noqa_count is the number of suppressions",
        "# type: List[int]",
        "# pragma: no cover",
        "# pylint: enable=all",
    ],
)
def test_lookalikes_do_not_count(src):
    assert _raw_hits(src + "\n") == 0
    assert _scanned(src + "\n") == 0


def test_each_pragma_comment_is_a_site():
    src = "import a  # noqa\nimport b  # noqa: F401\nx = a.y  # type: ignore\n"
    assert _scanned(src) == 3


@pytest.mark.parametrize(
    "src",
    ['"' + '\\"' * 100_000, "#" + " #" * 100_000, "#" + " " * 200_000 + "x", "'''" * 50_001, "# " * 100_000],
    ids=["escaped_quotes", "chained_hashes", "padding", "triple_quotes", "hash_run"],
)
def test_raw_scan_is_redos_immune(src):
    assert_cpu_below(lambda: _raw_hits(src), REDOS_LIMIT_S)
