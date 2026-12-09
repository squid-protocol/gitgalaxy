"""#10124 (remaining JS / TS import shapes): a worker is a file load with no import keyword,
`new Worker(new URL('./w.js', import.meta.url))` (and SharedWorker) and `importScripts('./w.js')`."""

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


def tokens(language: str, source: str) -> set[str]:
    lang = LANGUAGE_DEFINITIONS[language]
    return extract_raw_imports(lang["rules"]["_dependency_capture"], blank_import_text(source + "\n"), lang)


LOADS = [
    "new Worker(new URL('./w', import.meta.url))",
    'new Worker(new URL("./w", import.meta.url), { type: "module" })',
    "new SharedWorker(new URL('./w', import.meta.url))",
    "new Worker(\n  new URL(/* why */ './w',\n    import.meta.url))",
    "const w = new Worker (new URL ( './w' , import.meta.url));",
    "importScripts('./w')",
    "importScripts('./w', './other')",
    "self.importScripts('./w')",
    "globalThis.importScripts(/* c */ './w')",
    "x = ok ? importScripts('./w') : 0",
]

NOT_A_LOAD = [
    "new URL('./w', import.meta.url)",
    "new Worker(new URL('./w', base))",
    "new Worker(url)",
    "new Worker('./w.js')",
    "loader.importScripts('./w')",
    "this.#importScripts('./w')",
    "$importScripts('./w')",
    "importScripts(name)",
    "new MyWorker(new URL('./w', import.meta.url))",
    "const s = \"new Worker(new URL('./w', import.meta.url))\"",
    "const s = \"importScripts('./w')\"",
    "const s = `importScripts('./w')`",
]


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize("source", LOADS)
def test_a_worker_load_is_an_import(language, source):
    assert "./w" in tokens(language, source)


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize("source", NOT_A_LOAD)
def test_a_non_load_draws_no_import(language, source):
    assert tokens(language, source) == set()


@pytest.mark.parametrize("language", LANGS)
def test_a_worker_load_does_not_hide_the_next_load(language):
    source = (
        "new Worker(new URL('./a', import.meta.url));\nimportScripts('./b');\nrequire('./c');\nexport { d } from './d';"
    )
    assert tokens(language, source) == {"./a", "./b", "./c", "./d"}


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize(
    "source",
    [
        "new Worker(new URL(" + "/* c */ " * 30000,
        "importScripts(" + "// c\n" * 30000,
        "new Worker(" + " " * 50000 + "new URL(",
        "new Worker(new URL(" * 20000,
        "Worker " * 30000,
    ],
)
def test_a_long_run_stays_fast(language, source):
    assert_cpu_below(lambda: tokens(language, source), 1.0, what=f"{language} _dependency_capture")
