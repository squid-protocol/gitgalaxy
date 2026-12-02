"""#9328: C++ `auto` locals that construct a repo class, and parameters spelled by an alias, choose overloads.

`auto buf = memory_buffer(); to_string(buf)` names its type on the right: it is typed as the class it constructs.
`void emit(format_args)` takes the class the alias names, so an argument of that class picks it. A factory call and
a `std::` construction stay untyped.
"""

from __future__ import annotations

from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, class_alias_tables_full, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_CORE = """
template <typename Char> class basic_buffer { int n; };
using buffer = basic_buffer<char>;
class text_args { int n; };
class wide_args { int n; };
using format_args = text_args;
template <typename T> int show(const T& value) { return 1; }
template <typename Char> int show(const basic_buffer<Char>& buf) { return 2; }
int emit(wide_args args) { return 3; }
int emit(format_args args) { return 4; }
buffer make_buffer() { return buffer(); }
"""

_USER = """
#include "core.h"
void declared() {
  basic_buffer<char> a;
  show(a);
}
void constructed_parens() {
  auto b = buffer();
  show(b);
}
void constructed_braces() {
  auto c = basic_buffer<char>{};
  show(c);
}
void from_factory() {
  auto d = make_buffer();
  show(d);
}
void from_std() {
  auto e = std::buffer();
  show(e);
}
void alias_parameter() {
  text_args f;
  emit(f);
}
"""


def _picked(caller: str, callee: str) -> list[int]:
    files = {"core.h": _CORE, "use.cc": _USER}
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
    rows = [s for s in sites if s["src_name"] == caller and s["callee"] == callee]
    assert rows, (caller, callee)
    return [r["dst_line"] for r in rows if r["resolution"] in CONFIDENT_RESOLUTIONS]


def test_an_auto_construction_is_typed_as_the_class_it_builds():
    specific = _picked("declared", "show")
    assert len(specific) == 1
    assert _picked("constructed_parens", "show") == specific
    assert _picked("constructed_braces", "show") == specific


def test_a_factory_or_std_construction_stays_untyped():
    specific = _picked("declared", "show")
    assert _picked("from_factory", "show") != specific
    assert _picked("from_std", "show") != specific


def test_an_argument_of_the_aliased_class_picks_the_alias_spelled_parameter():
    line = _CORE.split("\n").index("int emit(format_args args) { return 4; }") + 1
    assert _picked("alias_parameter", "emit") == [line]
