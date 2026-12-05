"""
#3641 step 5 (shape CALL-PY-004): `import helpers as h; h.fetch_rows()` drew no call edge. The resolver matched a
qualifier only against the stems and directories of imported files. A Python file now records the module each imported
name stands for (`namespace_imports`, the map JS/TS and Go already fill). The end-to-end shapes are in
tests/graph_shapes/python/catalog.toml (CALL-PY-004, 037-069); this file pins the reader and the resolution guards.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.network_risk_sensor import PY_FROM_PREFIX, NetworkRiskSensor
from gitgalaxy.galaxyscope import extract_namespace_imports

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly  # noqa: E402


@pytest.mark.parametrize(
    "code, expected",
    [
        ("import helpers as h\n", {"h": "helpers"}),
        ("import a.b.m as h\n", {"h": "a.b.m"}),
        ("import a.x as x, a.y as y\n", {"x": "a.x", "y": "a.y"}),
        ("from pkg import m\n", {"m": "pkg.m"}),
        ("from pkg.sub import m as h, n\n", {"h": "pkg.sub.m", "n": "pkg.sub.n"}),
        ("from . import m\nfrom .. import n as h\n", {"m": ".m", "h": "..n"}),
        ("from ..other import m\n", {"m": "..other.m"}),
        ("from pkg import (\n    a,  # one (first)\n    b as c,\n)\n", {"a": "pkg.a", "c": "pkg.b"}),
        ("from pkg import a, \\\n    b\n", {"a": "pkg.a", "b": "pkg.b"}),
        ("def f():\n    from pkg import m\n", {"m": "pkg.m"}),
        ("x = 1; import a.m as h\n", {"h": "a.m"}),
        # The same module twice is one binding; two modules under one name are dropped.
        ("import a.m as h\nimport a.m as h\n", {"h": "a.m"}),
        ("try:\n    import ujson as json\nexcept ImportError:\n    import json\n", {}),
        ("from a import m\nfrom b import m\n", {}),
        # Nothing to record: the resolver already matches these by name, or no name is bound.
        ("import helpers\nimport os.path\n", {}),
        ("from pkg import *\n", {}),
        # Not an import statement.
        ('TEXT = """\nimport helpers as h\n"""\n', {}),
        ("TEXT = '''\nfrom pkg import m\n'''\n", {}),
        ('print("a; import helpers as h")\n', {}),
        ("# from pkg import m\n", {}),
        ("important = from_pkg(import_as)\n", {}),
        ('raise ValueError(f"cannot import {name} as {other}")\n', {}),
    ],
)
def test_python_alias_capture(code, expected):
    # The `from M ` keys are not aliases (IMP-PY-006, test_python_submodule_imports_3641.py).
    found = extract_namespace_imports(code, "python")
    assert {k: v for k, v in found.items() if not k.startswith(PY_FROM_PREFIX)} == expected


def _aliases(code, paths, user):
    files = [{"path": p, "lang_id": "python", "raw_imports": [], "namespace_imports": {}} for p in paths]
    files.append(
        {
            "path": user,
            "lang_id": "python",
            "raw_imports": [],
            "namespace_imports": extract_namespace_imports(code, "python"),
        }
    )
    sensor = NetworkRiskSensor()
    sensor.resolve_import_edges(files)
    return sensor.namespace_aliases.get(user, {})


@pytest.mark.parametrize(
    "code, paths, user, expected",
    [
        ("from . import m as h\n", ["pkg/__init__.py", "pkg/m.py"], "pkg/app.py", {"h": "pkg/m.py"}),
        (
            "from . import sub\n",
            ["pkg/__init__.py", "pkg/sub/__init__.py"],
            "pkg/app.py",
            {"sub": "pkg/sub/__init__.py"},
        ),
        # `api` is an object of the package, not a module: the package's __init__.py is not what `api` names.
        ("from . import api\n", ["pkg/__init__.py"], "pkg/app.py", {}),
        # An imported function or class is no module, even next to a file of the same name elsewhere.
        ("from pkg import Client\n", ["pkg/__init__.py", "other/Client.py"], "app.py", {}),
        ("from pkg.m import thing\n", ["pkg/__init__.py", "pkg/m.py", "thing.py"], "app.py", {}),
        ("from .m import thing\n", ["pkg/__init__.py", "pkg/m.py", "pkg/thing.py"], "pkg/app.py", {}),
        # An external module stays external, whatever the repo's files are called.
        ("from os import path\n", ["path.py"], "app.py", {}),
        ("import numpy as np\n", ["x/np.py"], "app.py", {}),
    ],
)
def test_alias_resolution(code, paths, user, expected):
    assert _aliases(code, paths, user) == expected


# The embedded Python dialect takes the same reader and the same guards as `python` (the catalog scans `.py` files only).
def test_embedded_python_module_alias():
    code = "import fw.helpers as h\nfrom . import api\n"
    found = extract_namespace_imports(code, "embedded_python")
    assert found == {"h": "fw.helpers", "api": ".api"}
    files = [
        {"path": p, "lang_id": "embedded_python", "raw_imports": [], "namespace_imports": {}}
        for p in ("fw/helpers.py", "fw/__init__.py")
    ]
    files.append({"path": "fw/app.py", "lang_id": "embedded_python", "raw_imports": [], "namespace_imports": found})
    sensor = NetworkRiskSensor()
    sensor.resolve_import_edges(files)
    # `api` is an object of the package, so it is no alias of `__init__.py`.
    assert sensor.namespace_aliases.get("fw/app.py", {}) == {"h": "fw/helpers.py"}


@pytest.mark.parametrize(
    "unit",
    ['x = "', "'''\\", "from . import (a,\n", "import a as \\\n", "from " + "." * 30, "    "],
)
def test_reader_is_linear_on_hostile_input(unit):
    assert_scales_linearly(
        lambda n: extract_namespace_imports("import q\n" + unit * (n // len(unit)), "python"),
        20_000,
        80_000,
        repeats=3,
        what=f"python alias reader on {unit!r}",
    )
