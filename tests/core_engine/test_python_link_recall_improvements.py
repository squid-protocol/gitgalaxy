"""Tests for Python call/reference link recall improvements:
1. References inside decorator arguments (`@dec(fn_ref)`, `@app.get(dependencies=[Depends(dep)])`); their calls stay with the module unit.
2. `self.<attr>` receiver types set in one method (`__init__`) shared with other methods of the same class.
3. Inheritance-qualified calls (`SubClass.method(self)`) walking the class lineage.
"""

from gitgalaxy.core.call_resolver import resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _resolve(code: str, path: str = "app.py"):
    parsed = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(code, "")
    sites, _ = resolve_calls(
        [
            {
                "path": path,
                "lang_id": "python",
                "functions": parsed["functions"],
                "classes": parsed["classes"],
            }
        ]
    )
    return parsed, {(s["src_name"].rsplit(".", 1)[-1], s["callee"], s["kind"]): s for s in sites}


def test_decorator_argument_calls_and_references():
    code = (
        "def dispatch(fn):\n"
        "    return fn\n"
        "def _helper_dispatcher(x):\n"
        "    return x\n"
        "def Depends(fn):\n"
        "    return fn\n"
        "def get_db():\n"
        "    return 1\n"
        "def route(path, dependencies=None):\n"
        "    return lambda f: f\n"
        "@dispatch(_helper_dispatcher)\n"
        "def compute(x):\n"
        "    return x\n"
        "@route('/items', dependencies=[Depends(get_db)])\n"
        "def list_items():\n"
        "    return []\n"
    )
    _, rows = _resolve(code)
    assert rows[("compute", "dispatch", "decorator")]["step"] == "file"
    assert rows[("compute", "_helper_dispatcher", "reference")]["step"] == "file"
    assert rows[("list_items", "route", "decorator")]["step"] == "file"
    # a decorator argument's call runs at definition time: the module unit makes it, not the decorated function
    assert ("list_items", "Depends", "call") not in rows
    assert rows[("__global_context__", "Depends", "call")]["step"] == "file"
    assert rows[("list_items", "get_db", "reference")]["step"] == "file"


def test_self_attr_type_shared_across_class_methods():
    code = (
        "class Router:\n"
        "    def get(self, path):\n"
        "        return path\n"
        "class App:\n"
        "    def __init__(self):\n"
        "        self.router = Router()\n"
        "    def get(self, path):\n"
        "        return self.router.get(path)\n"
    )
    _, rows = _resolve(code)
    edge = rows[("get", "get", "call")]
    assert edge["step"] == "typed"
    assert edge["dst_line"] == 2


def test_qualified_call_walks_class_inheritance():
    code = (
        "class Node:\n"
        "    def __init__(self, pos):\n"
        "        self.pos = pos\n"
        "class StatNode(Node):\n"
        "    pass\n"
        "class DefNode(StatNode):\n"
        "    def __init__(self, pos):\n"
        "        StatNode.__init__(self, pos)\n"
    )
    _, rows = _resolve(code)
    edge = rows[("__init__", "__init__", "call")]
    assert edge["step"] == "qualified"
    assert edge["dst_line"] == 2


def test_qualified_call_does_not_suppress_bare_nested_reference():
    code = (
        "class Deferred:\n"
        "    def __init__(self, canceller=None):\n"
        "        self.canceller = canceller\n"
        "    def cancel(self):\n"
        "        pass\n"
        "def race(ds):\n"
        "    def cancel(res):\n"
        "        for d in ds:\n"
        "            d.cancel()\n"
        "    return Deferred(canceller=cancel)\n"
    )
    _, rows = _resolve(code)
    ref = rows[("race", "cancel", "reference")]
    assert ref["step"] == "file"
    assert ref["dst_line"] == 7


def test_cross_file_self_attr_inheritance_and_return_type():
    base_code = (
        "class Router:\n"
        "    def get(self, path):\n"
        "        return path\n"
        "def make_router() -> Router:\n"
        "    return Router()\n"
        "class BaseApp:\n"
        "    def __init__(self):\n"
        "        self.router = make_router()\n"
    )
    sub_code = (
        "from base import BaseApp\n"
        "class SubApp(BaseApp):\n"
        "    def fetch(self, path):\n"
        "        return self.router.get(path)\n"
    )
    base_parsed = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(base_code, "")
    sub_parsed = StructuralExtractor("python", LANGUAGE_DEFINITIONS).splice(sub_code, "")
    sites, _ = resolve_calls(
        [
            {
                "path": "base.py",
                "lang_id": "python",
                "functions": base_parsed["functions"],
                "classes": base_parsed["classes"],
            },
            {
                "path": "sub.py",
                "lang_id": "python",
                "functions": sub_parsed["functions"],
                "classes": sub_parsed["classes"],
            },
        ]
    )
    rows = {(s["src_name"].rsplit(".", 1)[-1], s["callee"], s["kind"]): s for s in sites}
    edge = rows[("fetch", "get", "call")]
    assert edge["step"] == "typed"
    assert edge["dst_path"] == "base.py"
    assert edge["dst_line"] == 2
