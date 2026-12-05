"""
#3641 step 5 (shape CALL-PY-004): `import helpers as h; h.fetch_rows()` drew no call edge. The resolver matched a
qualifier only against the stems and directories of imported files. A Python file now records the module each imported
name stands for (`namespace_imports`, the map JS/TS and Go already fill). The end-to-end shapes are in
tests/graph_shapes/python/catalog.toml (CALL-PY-004, 037-078); this file pins the reader, the resolution guards and
which function-local names hide a module (CALL-PY-048).
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.core.detector import _mark_python_shadowed_receivers, _python_scope_names
from gitgalaxy.core.network_risk_sensor import PY_FROM_PREFIX, NetworkRiskSensor
from gitgalaxy.core.state_rehydrator import _json_dict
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


@pytest.mark.parametrize(
    "unit",
    [
        "def f(h):\n",
        "def f(a, h: int):\n",
        "def f(a, h=None):\n",
        "def f(*h):\n",
        "def f(**h):\n",
        "def f(a, *, h):\n",
        "async def f(\n    a,\n    h,\n):\n",
        "def f():\n    h = 1\n",
        "def f():\n    h: int = 1\n",
        "def f():\n    h, b = 1, 2\n",
        "def f():\n    (b, h) = 1, 2\n",
        "def f():\n    for h in x:\n        pass\n",
        "def f():\n    async for b, h in x:\n        pass\n",
        "def f():\n    with a() as b, c() as h:\n        pass\n",
        "def f():\n    try:\n        pass\n    except E as h:\n        pass\n",
        "def f():\n    if (h := a()):\n        pass\n",
    ],
)
def test_name_the_function_binds_hides_the_module(unit):
    bound, module = _python_scope_names(unit + "    h.go()\n")
    assert "h" in bound - module


@pytest.mark.parametrize(
    "unit",
    [
        "def f(a):\n    build(\n        h=1,\n    )\n",
        "def f(a):\n    x = [h for h in a]\n",
        "def f(a):\n    x = [\n        h\n        for h in a\n    ]\n",
        "def f(h=h):\n",
        "def f(a=h):\n",
        "def f():\n    global h\n    h = None\n",
        "def f():\n    try:\n        import helpers as h\n    except ImportError:\n        h = None\n",
        "def f():\n    from pkg import (\n        a,\n        h,\n    )\n    h = h\n",
        "def f():\n    h = importlib.import_module('helpers')\n",
        "def f():\n    h = __import__('helpers')\n",
        "def f():\n    self.h = 1\n    h[0] = 2\n    h.x = 3\n",
        "def f():\n    for h.x in a:\n        pass\n",
        "@h.route\ndef f(a):\n",
    ],
)
def test_name_that_stays_the_module(unit):
    bound, module = _python_scope_names(unit + "    h.go()\n")
    assert "h" not in bound - module


def _units(code, *names):
    units = []
    for name in names:
        start = code.index(f"def {name}(")
        indent = start - (code.rfind("\n", 0, start) + 1)
        end = start
        for line in code[start:].splitlines(keepends=True):
            if end > start and line.strip() and len(line) - len(line.lstrip()) <= indent:
                break
            end += len(line)
        units.append({"name": name, "start_idx": start, "end_idx": end, "calls_out_qualifiers": {"go": ["h.sub"]}})
    return units


def test_marker_follows_the_enclosing_scopes_only_and_survives_the_db():
    code = (
        "import helpers as h\n\n"
        "def outer(h):\n    def closure():\n        h.sub.go()\n\n"
        "def holder():\n    def sibling(h):\n        pass\n    h.sub.go()\n\n"
        "def declared(h):\n    def inner():\n        global h\n        h.sub.go()\n"
    )
    units = _units(code, "outer", "closure", "holder", "sibling", "declared", "inner")
    _mark_python_shadowed_receivers(code, units)
    marked = {u["name"] for u in units if "@local:h" in u.get("calls_out_receiver_types", {})}
    assert marked == {"outer", "closure", "sibling", "declared"}
    # with no module-level `h`, a variable of that name shadows nothing (it usually carries the lazy import)
    units = _units(
        "def load():\n    import helpers as h\n    return h\n\ndef user(h):\n    h.sub.go()\n", "load", "user"
    )
    _mark_python_shadowed_receivers(
        "def load():\n    import helpers as h\n    return h\n\ndef user(h):\n    h.sub.go()\n", units
    )
    assert not any("calls_out_receiver_types" in u for u in units)
    # literals before a unit move the shield's offsets, not the unit's
    code = 'import helpers as h\nX = "' + "x" * 200 + '"\n\ndef user(h):\n    h.sub.go()\n'
    units = _units(code, "user")
    _mark_python_shadowed_receivers(code, units, lambda text: text.replace("x" * 200, ""))
    assert "@local:h" in units[0]["calls_out_receiver_types"]
    # a delta scan reads the marker back from the saved state
    assert _json_dict('{"@local:h":""}') == {"@local:h": ""}


@pytest.mark.parametrize(
    "line", ["    h = (\n", "    for h in\n", "    with (((\n", "    import (\n", "    global h,\n"]
)
def test_scope_reader_is_linear_on_hostile_input(line):
    assert_scales_linearly(
        lambda n: _python_scope_names("def f(h):\n" + line * (n // len(line))),
        20_000,
        80_000,
        repeats=3,
        what=f"python scope reader on {line!r}",
    )


# #10125: a module bound by assignment
@pytest.mark.parametrize(
    "code, expected",
    [
        ('import importlib\nh = importlib.import_module("a.b")\n', {"h": "a.b"}),
        ("import importlib\nh = importlib.import_module(\n    'a.b',\n)  # why\n", {"h": "a.b"}),
        ('import os\nh = __import__("a.b")\n', {"h": "a"}),
        ('import os\ntry: h = importlib.import_module("x")\nexcept ImportError: h = None\n', {"h": "x"}),
        (
            'import os\ndef f():\n    h: object = importlib.import_module("x"); h.go()\n'
            "    if h is None:\n        return\n    return h\n",
            {"h": "x"},
        ),
        ("import pkg.m as m\nh = m\n", {"m": "pkg.m", "h": "pkg.m"}),
        ("from pkg import m\nh = m\n", {"m": "pkg.m", "h": "pkg.m"}),
        ("import helpers\nh = helpers\n", {"h": "helpers"}),
        ("import pkg.mod\nh = pkg.mod\n", {"h": "pkg.mod"}),
        ("import pkg.mod\nh = pkg\n", {"h": "pkg"}),
        # anything that can rebind the name, or its source, drops it
        ("import a as m\nh = m\ndef f(h=None):\n    pass\n", {"m": "a"}),
        ("import a as m\nh = m\ndef f(\n    h=None\n):\n    pass\n", {"m": "a"}),
        ("import a as m\nh = m\ng = lambda h: h.x()\n", {"m": "a"}),
        ("import a as m\nh = m\n[h.x() for h in rows]\n", {"m": "a"}),
        ("import a as m\nh = m\nwith open(p) as h:\n    pass\n", {"m": "a"}),
        ("import a as m\nh = m\nmatch v:\n    case h:\n        pass\n", {"m": "a"}),
        ("import a as m\nh = m\nh, k = 1, 2\n", {"m": "a"}),
        ("import a as m\nh = m\nk = h = 2\n", {"m": "a"}),
        ("import a as m\ndef g(m):\n    h = m\n", {"m": "a"}),
        ("import a as m\nh = m\nk = h\n", {"m": "a"}),
        ("import a as m\nh = m\nif flag:\n    m = other()\n", {"m": "a"}),
        ("import a as m\nimport b as n\nm = n\nh = m\n", {"m": "a", "n": "b"}),
        ('import a as h\nh = importlib.import_module("b")\n', {}),
        # not a module, or not one this reader can name
        ('import a as m\nh = f"x"\n', {"m": "a"}),
        ("import a as m\nh = m.thing\n", {"m": "a"}),
        ("import a as m\nh = m()\n", {"m": "a"}),
        ("import a as m\nh = k = m\n", {"m": "a"}),
        ("import a as m\nfoo(1,\n    h=m)\n", {"m": "a"}),
        ("import a as m\nclass C:\n    str = m\n", {"m": "a"}),
        ('import os\nh = importlib.import_module("x").y\n', {}),
        ('import os\nh = importlib.import_module("x") or other\n', {}),
        ('import os\nh = importlib.import_module(".x", __package__)\n', {}),
        ("import os\nh = importlib.import_module(name)\n", {}),
        ('import os\nx = """\nh = importlib.import_module("x")\n"""\n# h = __import__("y")\n', {}),
    ],
)
def test_python_assigned_module_capture(code, expected):
    found = extract_namespace_imports(code, "python")
    assert {k: v for k, v in found.items() if not k.startswith(PY_FROM_PREFIX)} == expected


def test_embedded_python_reads_assigned_modules():
    code = 'import importlib\nh = importlib.import_module("a.b")\n'
    assert extract_namespace_imports(code, "embedded_python")["h"] == "a.b"


def test_assigned_module_reader_is_linear():
    assert_scales_linearly(
        lambda n: extract_namespace_imports(
            "import a as m\n" + "".join(f"h{i} = m\nh{i}.go(x, h{i}=1)\n" for i in range(n // 40)), "python"
        ),
        20_000,
        80_000,
        repeats=3,
        what="assigned module reader",
    )
