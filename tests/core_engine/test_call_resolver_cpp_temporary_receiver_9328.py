"""#9328: a C++ member call on a constructed temporary (`T(a).m()`, `T{a}.m()`) is typed by the written class."""

from __future__ import annotations

import pytest

from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, class_alias_tables_full, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.return_types import extract_expr_chain
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_CORE = """
namespace n {
class fmt_int {
 public:
  explicit fmt_int(int v) : v_(v) {}
  auto size() const -> int { return v_; }
  auto get() const -> int { return v_; }
 private:
  int v_;
};
template <typename Char> class basic_view {
 public:
  basic_view(const Char* s) : s_(s) {}
  auto data() const -> const Char* { return s_; }
 private:
  const Char* s_;
};
using view = basic_view<char>;
class other {
 public:
  auto size() const -> int { return 0; }
  auto data() const -> int { return 0; }
  auto get() const -> int { return 0; }
};
class maker {
 public:
  auto self() const -> maker { return *this; }
  auto made() const -> int { return 1; }
};
class decoy {
 public:
  auto made() const -> int { return 2; }
  auto self() const -> int { return 2; }
};
class shadowed {
 public:
  auto size() const -> int { return 3; }
};
class registry {
 public:
  auto shadowed(int v) const -> other { return other(); }
};
class string {
 public:
  auto size() const -> int { return 4; }
};
}
"""


def _resolve(body: str) -> list[dict]:
    files = {"core.h": _CORE, "use.cc": '#include "core.h"\n' + body}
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
    return [s for s in sites if s["src_name"] == "use"]


def _target(body: str, callee: str) -> int | None:
    """The line in core.h the one confident `callee` site of `use` links to, else None."""
    (site,) = [s for s in _resolve(body) if s["callee"] == callee]
    if site["resolution"] not in CONFIDENT_RESOLUTIONS:
        return None
    assert site["dst_path"] == "core.h", site
    return site["dst_line"]


def _line(cls: str, member: str) -> int:
    lines = _CORE.splitlines()
    start = next(i for i, text in enumerate(lines) if text.rstrip(" {").endswith(f"class {cls}"))
    return next(i for i in range(start, len(lines)) if f"auto {member}(" in lines[i]) + 1


@pytest.mark.parametrize(
    ("expr", "cls", "member"),
    [
        ("n::fmt_int(42).size()", "fmt_int", "size"),
        ("n::fmt_int{42}.size()", "fmt_int", "size"),
        ("n::fmt_int { 42 }.size()", "fmt_int", "size"),
        ("fmt_int(f(1, g(2))).size()", "fmt_int", "size"),
        ('n::view("abc").data()', "basic_view", "data"),
        ('view{"abc"}.data()', "basic_view", "data"),
        ('n::basic_view<char>("abc").data()', "basic_view", "data"),
        ('basic_view<char>{"abc"}.data()', "basic_view", "data"),
        ("maker().self().made()", "maker", "made"),
        ("maker{}.self().made()", "maker", "made"),
        ("static_cast<fmt_int&>(x).size()", "fmt_int", "size"),
        ("static_cast<const n::fmt_int*>(p)->size()", "fmt_int", "size"),
        ("reinterpret_cast<basic_view<char>*>(p)->data()", "basic_view", "data"),
    ],
)
def test_temporary_receiver_links_to_the_written_class(expr: str, cls: str, member: str):
    assert _target(f"void use() {{ auto r = {expr}; }}\n", member) == _line(cls, member)


@pytest.mark.parametrize(
    ("expr", "member"),
    [
        # a method elsewhere shares the class's name: the segment may be that call
        ("shadowed(1).size()", "size"),
        # not a repo class
        ("vendor_type(1).size()", "size"),
        ("F{1}.size()", "size"),
        # the standard library's type, though the repo has a class of the same name
        ('std::string("a").size()', "size"),
        ('std::string{"a"}.size()', "size"),
        ("static_cast<std::string&>(x).size()", "size"),
        ("static_cast<int>(x).size()", "size"),
        # no written type at all
        ("(a + b).size()", "size"),
        ("{1, 2}.size()", "size"),
    ],
)
def test_unknown_or_competing_temporary_stays_unlinked(expr: str, member: str):
    assert _target(f"void use() {{ auto r = {expr}; }}\n", member) is None


@pytest.mark.parametrize(
    ("text", "cpp", "chain"),
    [
        ("T{1}.m(", True, "T()"),
        ("T{1}.m(", False, None),
        ("a::T<U>{1}->m(", True, "a.T()"),
        ("if (x) { y(); } .m(", True, None),
        ("auto f = [] { return 1; }.m(", True, None),
        ("1}.m(", True, None),
        ("static_cast<T&>(x).m(", True, "T()"),
        ("static_cast<T&>(x).m(", False, "static_cast()"),
    ],
)
def test_chain_text(text: str, cpp: bool, chain: str | None):
    assert extract_expr_chain(text, text.rindex("m("), ("->", "::", "."), cpp=cpp) == chain
