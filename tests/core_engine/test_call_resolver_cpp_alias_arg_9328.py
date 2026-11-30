"""#9328: a C++ argument typed through a `using X = Y<..>` alias picks the overload that names Y.

`memory_buffer buf; to_string(buf)` is the specific `to_string(const basic_memory_buffer<..>&)` by partial
ordering, over the bare-`T` template; the alias name used to mismatch the parameter's class and leave an
ambiguous `overload` row (fmt `to_string`). A bare template parameter on both sides stays ambiguous.
"""

from __future__ import annotations

from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, class_alias_tables_full, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_CORE = """
template <typename Char> class basic_memory_buffer { int n; };
using memory_buffer = basic_memory_buffer<char>;
template <typename T> int to_string(const T& value) { return 1; }
template <typename Char> int to_string(const basic_memory_buffer<Char>& buf) { return 2; }
"""

_USER = """
#include "core.h"
void use_alias() {
  memory_buffer buf;
  to_string(buf);
}
void use_target() {
  basic_memory_buffer<char> buf2;
  to_string(buf2);
}
void use_other() {
  int n = 3;
  to_string(n);
}
"""


def _sites(user: str = _USER) -> list[dict]:
    files = {"core.h": _CORE, "use.cc": user}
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
        [{"src": "use.cc", "dst": "core.h"}],
        class_aliases=ca,
        foreign_aliases=fa,
        class_alias_targets=cat,
    )
    return sites


def _rows(sites: list[dict], caller: str) -> list[dict]:
    return [s for s in sites if s["src_name"] == caller and s["callee"] == "to_string"]


def _lines(rows: list[dict]) -> list[int]:
    return [r["dst_line"] for r in rows if r["resolution"] in CONFIDENT_RESOLUTIONS]


def test_an_alias_typed_argument_picks_the_specific_overload():
    sites = _sites()
    assert _lines(_rows(sites, "use_alias")) == _lines(_rows(sites, "use_target"))
    assert len(_lines(_rows(sites, "use_alias"))) == 1


def test_an_alias_argument_never_picks_the_bare_template():
    sites = _sites()
    picked = _lines(_rows(sites, "use_alias"))
    bare = [s["dst_line"] for s in _rows(sites, "use_other") if s["resolution"] in CONFIDENT_RESOLUTIONS]
    assert not set(picked) & set(bare)
