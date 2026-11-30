"""#9328: a bare `alias(...)` call in C++ reaches the aliased class even when an unrelated file has a same-named function."""

from __future__ import annotations

from gitgalaxy.core.call_resolver import class_alias_tables_full, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_CORE = """
template <typename Char> class basic_buf {
 public:
  basic_buf() {}
  void append(int n) { n_ = n; }
 private:
  int n_;
};
using buf = basic_buf<char>;
"""

_USER = """
#include "core.h"
void write_it() {
  auto b = buf();
  b.append(1);
}
"""

_OTHER = """
int buf(int x) { return x; }
void test_it() { buf(2); }
"""


def _sites(other: bool) -> list[dict]:
    files = {"core.h": _CORE, "user.h": _USER}
    if other:
        files["test.cc"] = _OTHER
    ext = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS)
    parsed = []
    for path, code in files.items():
        res = ext.splice(code, path)
        res["path"] = path
        res["lang_id"] = "cpp"
        parsed.append(res)
    ca, fa, cat = class_alias_tables_full(files.items())
    sites, _ = resolve_calls(
        parsed,
        [{"src": "user.h", "dst": "core.h"}],
        class_aliases=ca,
        foreign_aliases=fa,
        class_alias_targets=cat,
    )
    return sites


def _dst(sites: list[dict], caller: str, callee: str) -> list[str]:
    return [str(s.get("dst_path")) for s in sites if s["src_name"] == caller and s["callee"] == callee]


def test_alias_ctor_call_unchanged_without_a_same_named_function():
    assert _dst(_sites(False), "write_it", "buf") == ["core.h"]


def test_alias_ctor_call_beats_an_invisible_same_named_function():
    assert _dst(_sites(True), "write_it", "buf") == ["core.h"]


def test_the_same_named_function_still_resolves_in_its_own_file():
    assert _dst(_sites(True), "test_it", "buf") == ["test.cc"]
