"""#10124 (remaining JS / TS import shapes): the test framework's loaders read a file at run time,
`jest.requireActual('./m')`, `jest.requireMock`, `vi.importActual`, `vi.importMock`, `vi.requireActual`.
`jest.mock` only names a path and draws no edge."""

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTS))
sys.path.insert(0, str(TESTS.parent))

from _timing import assert_cpu_below  # noqa: E402

from gitgalaxy.core.template_holes import blank_import_text  # noqa: E402
from gitgalaxy.galaxyscope import extract_raw_imports  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

LANGS = ["javascript", "typescript"]
CALLEES = ["jest.requireActual", "jest.requireMock", "vi.importActual", "vi.importMock", "vi.requireActual"]


def tokens(language: str, source: str) -> set[str]:
    lang = LANGUAGE_DEFINITIONS[language]
    return extract_raw_imports(lang["rules"]["_dependency_capture"], blank_import_text(source + "\n"), lang)


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize("callee", CALLEES)
@pytest.mark.parametrize(
    "form",
    [
        "{c}('./m')",
        '{c}("./m")',
        "{c} ( './m' )",
        "{c}(/* why */ './m')",
        "{c}(\n  // why\n  './m',\n)",
        "const m = await {c}('./m');",
        "const m = {c}('./m').default;",
    ],
)
def test_a_test_framework_load_is_an_import(language, callee, form):
    assert tokens(language, form.format(c=callee)) == {"./m"}


NOT_A_LOAD = [
    "jest.mock('./m')",
    "jest.doMock('./m')",
    "vi.mock('./m')",
    "jest.requireActual(name)",
    "vi.importActual(`./${name}`)",
    "x.jest.requireActual('./m')",
    "my.vi.importActual('./m')",
    "$jest.requireActual('./m')",
    "myjest.requireActual('./m')",
    "jest.requireActualOther('./m')",
    "const s = \"jest.requireActual('./m')\"",
    "const s = 'vi.importActual(\"./m\")'",
    "const s = `jest.requireMock('./m')`",
]


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize("source", NOT_A_LOAD)
def test_a_non_load_draws_no_import(language, source):
    assert tokens(language, source) == set()


@pytest.mark.parametrize("language", LANGS)
def test_a_test_framework_load_does_not_hide_the_next_load(language):
    source = "jest.requireActual('./a');\nvi.importActual('./b');\nrequire('./c');\nexport { d } from './d';"
    assert tokens(language, source) == {"./a", "./b", "./c", "./d"}


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize(
    "source",
    [
        "jest.requireActual(" + "/* c */ " * 30000,
        "vi.importActual(" + "// c\n" * 30000,
        "jest.requireActual(" + " " * 50000,
        "jest.requireActual(" * 20000,
        "vi.importActual " * 30000,
    ],
)
def test_a_long_run_stays_fast(language, source):
    assert_cpu_below(lambda: tokens(language, source), 1.0, what=f"{language} _dependency_capture")
