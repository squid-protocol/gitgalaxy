"""
#3641 step 5 (shape IMP-PY-006): `from pkg import mod` drew its edge to `pkg/__init__.py`, not to `pkg/mod.py`. A
Python file now records the names each absolute `from M import` takes, and the graph links the ones that are modules
inside the package. The end-to-end shapes are in tests/graph_shapes/python/catalog.toml (IMP-PY-006, 013, 014,
032-036); this file pins the reader and the resolution rules.
"""

import json
import sys
from pathlib import Path

import pytest

from gitgalaxy.core.network_risk_sensor import PY_FROM_PREFIX, NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_namespace_imports, extract_raw_imports
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly  # noqa: E402


def _names(code, language="python"):
    found = extract_namespace_imports(code, language)
    return {k[len(PY_FROM_PREFIX) :]: v for k, v in found.items() if k.startswith(PY_FROM_PREFIX)}


@pytest.mark.parametrize(
    "code, expected",
    [
        ("from pkg import mod\n", {"pkg": "mod"}),
        ("from pkg import b, a as z\n", {"pkg": "a,b"}),
        ("from pkg import (\n    a,  # first\n    b,\n)\n", {"pkg": "a,b"}),
        ("from pkg import a, \\\n    b\n", {"pkg": "a,b"}),
        ("from pkg.sub import a\nfrom pkg.sub import b\n", {"pkg.sub": "a,b"}),
        # `*`: the package itself is imported too, however that happens.
        ("import pkg\nfrom pkg import a\n", {"pkg": "a,*"}),
        ("import pkg as p\nfrom pkg import a\n", {"pkg": "a,*"}),
        ("from pkg import *\nfrom pkg import a\n", {"pkg": "a,*"}),
        ("from pkg import a\ntry: import pkg\nexcept ImportError: pass\n", {"pkg": "a,*"}),
        ("from pkg import a\ntry: import os, pkg\nexcept ImportError: pass\n", {"pkg": "a,*"}),
        ("from pkg import a\nif X: from pkg import *\n", {"pkg": "a,*"}),
        # #10125: a one-line compound statement takes names like any other.
        ("try: from pkg import a\nexcept ImportError: a = None\n", {"pkg": "a"}),
        ("if X: from pkg import (a,\n    b)\n", {"pkg": "a,b"}),
        ("if X: \\\n    from pkg import a\n", {"pkg": "a"}),
        ("if X: from pkg import a; from pkg import b\n", {"pkg": "a,b"}),
        ("from pkg import a\nm = __import__('pkg')\n", {"pkg": "a,*"}),
        ('from pkg import a\nm = importlib.import_module("pkg")\n', {"pkg": "a,*"}),
        # Nothing to record: relative imports have their own tokens, and these are not imports.
        ("from . import a\nfrom .m import b\n", {}),
        ('TEXT = """\nfrom pkg import a\n"""\n# from pkg import b\n', {}),
        ('S = "try: from pkg import a"\nx = 1  # else: from pkg import b\n', {}),
        # A `:` before `from` or `import` that starts no import statement.
        ("def g():\n    for x in y: yield from pkg\n", {}),
        ("try: pass\nexcept E as e: raise X from e\n", {}),
        ("f = lambda: importer\nd = {1: from_import}\ny: imports = d[a: fromage]\n", {}),
    ],
)
def test_from_names_capture(code, expected):
    assert _names(code) == expected


def test_other_languages_record_no_from_names():
    assert _names('import { a } from "./x"\n', "typescript") == {}


def _targets(code, tokens, paths, user="app.py"):
    files = [{"path": p, "lang_id": "python", "raw_imports": [], "namespace_imports": {}} for p in paths]
    # The names travel through the cache as JSON, as an incremental scan reads them back.
    names = json.loads(json.dumps(extract_namespace_imports(code, "python")))
    files.append({"path": user, "lang_id": "python", "raw_imports": tokens, "namespace_imports": names})
    sensor = NetworkRiskSensor()
    return sorted(target for source, target in sensor.resolve_import_edges(files) if source == user)


PKG = ["pkg/__init__.py", "pkg/a.py", "pkg/b.py"]
DIALECTS = ["python", "embedded_python"]


@pytest.mark.parametrize("language", DIALECTS)
@pytest.mark.parametrize(
    "code, expected",
    [
        ("from . import a\n", ["pkg/sub/a.py"]),
        ("from . import a, b as c\n", ["pkg/sub/a.py", "pkg/sub/b.py"]),
        ("from . import (\n    a,\n    b,\n)\n", ["pkg/sub/a.py", "pkg/sub/b.py"]),
        ("def f():\n    from .. import top\n", ["pkg/top.py"]),
        # An object of the package (or `*`) is the package itself.
        ("from . import VERSION\n", ["pkg/sub/__init__.py"]),
        ("from . import *\n", ["pkg/sub/__init__.py"]),
        ("from . import a, VERSION\n", ["pkg/sub/__init__.py", "pkg/sub/a.py"]),
        ("from .a import thing\n", ["pkg/sub/a.py"]),
        # Absolute forms.
        ("from pkg.sub import a\n", ["pkg/sub/a.py"]),
        ("import pkg.sub.a, pkg.sub.b\n", ["pkg/sub/a.py", "pkg/sub/b.py"]),
    ],
)
def test_dialect_import_edges_from_source(language, code, expected):
    """[c:19e18f4a]: `from . import x` links the submodule x, in both Python dialects."""
    definition = LANGUAGE_DEFINITIONS[language]
    tokens = sorted(extract_raw_imports(definition["rules"]["_dependency_capture"], code, definition))
    paths = ["pkg/__init__.py", "pkg/top.py", "pkg/sub/__init__.py", "pkg/sub/a.py", "pkg/sub/b.py"]
    user = "pkg/sub/user.py"
    files = [{"path": p, "lang_id": language, "raw_imports": [], "namespace_imports": {}} for p in paths]
    names = extract_namespace_imports(code, language)
    files.append({"path": user, "lang_id": language, "raw_imports": tokens, "namespace_imports": names})
    edges = NetworkRiskSensor().resolve_import_edges(files)
    assert sorted(target for source, target in edges if source == user) == expected


HEADERS = [
    "try: ",
    "try:",
    "try: pass\nexcept ImportError: ",
    "try: pass\nfinally: ",
    "if X: ",
    "if X: pass\nelif Y: ",
    "if X: pass\nelse: ",
    "for x in y[1:2]: ",
    "async def f():\n    async with c as d: ",
    "while X: ",
    "with open(p) as fh: ",
    "def f(a: int = 0) -> None: ",
    "class C(Base): ",
    "match m:\n    case {'k': 1}: ",
    "if X: pass; ",
]


@pytest.mark.parametrize("header", HEADERS)
@pytest.mark.parametrize(
    "statement, expected",
    [
        ("from pkg import a", ["pkg/a.py"]),
        ("from pkg import a, b as z", ["pkg/a.py", "pkg/b.py"]),
        ("from pkg import (a, b)", ["pkg/a.py", "pkg/b.py"]),
        ("from pkg import a, VERSION", ["pkg/__init__.py", "pkg/a.py"]),
        ("from pkg import *", ["pkg/__init__.py"]),
        ("import pkg; from pkg import a", ["pkg/__init__.py", "pkg/a.py"]),
    ],
)
def test_compound_line_from_import_edges(header, statement, expected):
    """#10125 [c:ce68e892]: `try: from pkg import mod` links the submodule, not the package's __init__.py.
    (`embedded_python`'s capture reads an import only at the start of a line, so it has no edge to move here.)"""
    language = "python"
    code = header + statement + "\n"
    definition = LANGUAGE_DEFINITIONS[language]
    tokens = sorted(extract_raw_imports(definition["rules"]["_dependency_capture"], code, definition))
    files = [{"path": p, "lang_id": language, "raw_imports": [], "namespace_imports": {}} for p in PKG]
    names = extract_namespace_imports(code, language)
    files.append({"path": "app.py", "lang_id": language, "raw_imports": tokens, "namespace_imports": names})
    edges = NetworkRiskSensor().resolve_import_edges(files)
    assert sorted(target for source, target in edges if source == "app.py") == expected


@pytest.mark.parametrize("language", DIALECTS)
@pytest.mark.parametrize("header", HEADERS)
def test_compound_line_import_binds_its_alias(language, header):
    assert extract_namespace_imports(header + "import pkg.a as h\n", language) == {"h": "pkg.a"}


@pytest.mark.parametrize("language", DIALECTS)
def test_dialects_record_the_same_names_and_aliases(language):
    code = "import pkg.a as h\nfrom pkg import b\n"
    assert extract_namespace_imports(code, language) == {"h": "pkg.a", "b": "pkg.b", PY_FROM_PREFIX + "pkg": "b"}


@pytest.mark.parametrize(
    "code, tokens, paths, expected",
    [
        ("from pkg import a, b\n", ["pkg"], PKG, ["pkg/a.py", "pkg/b.py"]),
        ("from pkg import a, VERSION\n", ["pkg"], PKG, ["pkg/__init__.py", "pkg/a.py"]),
        ("from pkg import VERSION\n", ["pkg"], PKG, ["pkg/__init__.py"]),
        ("from pkg import *\n", ["pkg"], PKG, ["pkg/__init__.py"]),
        ("import pkg\nfrom pkg import a\n", ["pkg"], PKG, ["pkg/__init__.py", "pkg/a.py"]),
        # `pkg` is a plain module: its names are objects in it, whatever files sit beside it.
        ("from pkg import a\n", ["pkg"], ["pkg.py", "a.py"], ["pkg.py"]),
        # A same-named file outside the package is not the submodule.
        ("from pkg import a\n", ["pkg"], ["pkg/__init__.py", "other/a.py"], ["pkg/__init__.py"]),
        # An external package stays external.
        ("from os import path\n", ["os"], ["path.py"], []),
    ],
)
def test_submodule_edges(code, tokens, paths, expected):
    assert _targets(code, tokens, paths) == expected


def test_a_submodule_that_imports_a_sibling_draws_no_self_edge():
    assert _targets("from pkg import a, b\n", ["pkg"], ["pkg/__init__.py", "pkg/b.py"], user="pkg/a.py") == ["pkg/b.py"]


@pytest.mark.parametrize(
    "unit",
    [
        ":" + " " * 40,
        ": import ",
        ": from a ",
        ";:" * 20,
        ":from" + "\t" * 40,
        "__import__" + " " * 30,
        "import_module(\n",
    ],
)
def test_reader_is_linear_on_hostile_input(unit):
    assert_scales_linearly(
        lambda n: extract_namespace_imports("import q\n" + unit * (n // len(unit)), "python"),
        20_000,
        80_000,
        repeats=3,
        what=f"python from-names reader on {unit!r}",
    )
