"""
#3641 (shape IMP-PY-025): import syntax spelled inside a Python string literal is text, not an import. Triple-quoted
strings leave the code stream before imports are read; single and double quoted ones stay in it (a loader call's
argument is one), so the match's position decides. The end-to-end shape is in tests/graph_shapes/python/catalog.toml.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.network_risk_sensor import PY_FROM_PREFIX
from gitgalaxy.core.prism import Prism
from gitgalaxy.galaxyscope import LEXICAL_FAMILY_HEURISTICS, extract_namespace_imports, extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly  # noqa: E402

DIALECTS = ("python", "embedded_python")


def _imports(source, language):
    definition = LANGUAGE_DEFINITIONS[language]
    code = Prism(LEXICAL_FAMILY_HEURISTICS, LANGUAGE_DEFINITIONS).split_streams(source, language)["code_stream"]
    return extract_raw_imports(definition["rules"]["_dependency_capture"], code, definition)


@pytest.mark.parametrize("language", DIALECTS)
@pytest.mark.parametrize(
    "source",
    [
        "HINT = 'import helpers'\n",
        'HINT = "from helpers import run"\n',
        "HINT = 'from . import helpers'\n",
        'CODE = """\nimport helpers\nfrom helpers import run\n"""\n',
        "CODE = '''\nimport helpers\n'''\n",
        'CODE = r"""\nimport helpers\n"""\n',
        "HINT = r'import helpers'\n",
        "HINT = b'import helpers'\n",
        "HINT = u'import helpers'\n",
        "HINT = Rb'import helpers'\n",
        "HINT = f'{name}: import helpers'\n",
        "HINT = 'first \\\nimport helpers'\n",
        "HINT = 'say \\'import helpers\\''\n",
        "HINT = 'x = 1; import helpers'\n",
        'HINT = "try: import helpers"\n',
        "raise ImportError(f\"{name} moved. Import it: from 'helpers' import it\")\n",
        "SNIPPET = \"__import__('helpers')\"\n",
        "SNIPPET = 'importlib.import_module(\"helpers\")'\n",
        "SNIPPET = f\"{{__import__('helpers')}}\"\n",
        "SNIPPET = f\"{name} __import__('helpers')\"\n",
        "SNIPPET = \"{__import__('helpers')}\".format()\n",
    ],
)
def test_import_text_in_a_string_is_not_an_import(source, language):
    assert _imports(source, language) == set()


@pytest.mark.parametrize(
    "source, expected",
    [
        ("HINT = 'import fake'\nimport real\n", {"real"}),
        ("x = '#'\nfrom real import run\n", {"real"}),
        ("# don't\nimport real\n", {"real"}),
        ('x = \'"""\'\nimport real\n', {"real"}),
        ("x = ''\nimport real\ny = 'a'\n", {"real"}),
        ("x = 'a\\\\'; import real\n", {"real"}),
        ("x = 'import fake'; import real\n", {"real"}),
        ("m = __import__('real')\n", {"real"}),
        ('m = importlib.import_module("real")\n', {"real"}),
        ("m = f\"{__import__('real').name}\"\n", {"real"}),
        ("m = rf'v={importlib.import_module(\"real\")}'\n", {"real"}),
        ("m = f\"{a}-{__import__('real')}\"\n", {"real"}),
    ],
)
def test_real_imports_beside_strings_are_kept(source, expected):
    assert _imports(source, "python") == expected


def test_embedded_python_keeps_a_real_import_after_a_string():
    assert _imports("HINT = 'import fake'\nimport machine\n", "embedded_python") == {"machine"}


@pytest.mark.parametrize("language", DIALECTS)
def test_loader_text_does_not_mark_a_package_as_imported_whole(language):
    source = "from pkg import mod\nHINT = \"__import__('pkg')\"\n"
    assert extract_namespace_imports(source, language)[PY_FROM_PREFIX + "pkg"] == "mod"
    real = "from pkg import mod\n__import__('pkg')\n"
    assert extract_namespace_imports(real, language)[PY_FROM_PREFIX + "pkg"] == "mod,*"


def test_string_position_check_is_linear():
    definition = LANGUAGE_DEFINITIONS["python"]
    rule = definition["rules"]["_dependency_capture"]
    assert_scales_linearly(
        lambda n: extract_raw_imports(rule, "x = 'import a'\nimport b\n" * n, definition), 5_000, 20_000
    )
