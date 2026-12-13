"""#9328: a namespace-qualified C++ construction with no written `T(` links to the class, like the unqualified one.

`fmt::memory_buffer buf;` and `fmt::basic_memory_buffer<char, 5> b{};` carry a scope on the ctor site. The resolver
reads a call's namespace qualifier in the marked form `::fmt`, so the bare scope used to fall to the receiver ladder,
which no class answers, and the edge was dropped.
"""

from __future__ import annotations

from gitgalaxy.core.call_resolver import _ctor_scope_qualifier, class_alias_tables_full, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_HEADER = """#pragma once
namespace fmt {
template <typename T, unsigned N = 500>
class basic_memory_buffer {
 public:
  basic_memory_buffer() {}
};
using memory_buffer = basic_memory_buffer<char>;
class filer {
 public:
  filer() {}
};
class plain {
 public:
  int x;
};
}
namespace a { namespace b {
class deep {
 public:
  deep() {}
};
} }
class Outer { public: class Inner { public: Inner() {} }; };
"""

_SRC = """#include "b.h"
void q_alias() { fmt::memory_buffer buf; }
void q_template() { fmt::basic_memory_buffer<char, 5> b; }
void q_brace() { fmt::basic_memory_buffer<char, 5> b{}; }
void q_file() { fmt::filer f; }
void q_nested() { a::b::deep d; }
void q_std() { std::filer f; }
void q_implicit() { fmt::plain p; }
void q_bare() { filer f; }
"""


def _sites() -> list[dict]:
    files = {"src/b.h": _HEADER, "src/b.cpp": _SRC}
    parsed = []
    for path, code in files.items():
        res = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS).splice(code, "")
        res["path"] = path
        res["lang_id"] = "cpp"
        parsed.append(res)
    ca, fa, cat = class_alias_tables_full(files.items())
    sites, _ = resolve_calls(
        parsed,
        [{"src": "src/b.cpp", "dst": "src/b.h"}],
        class_aliases=ca,
        foreign_aliases=fa,
        class_alias_targets=cat,
    )
    return sites


def _edges(sites: list[dict], caller: str) -> list[tuple[str, str]]:
    return sorted((s["callee"], s["kind"]) for s in sites if s["src_name"] == caller)


def test_scope_is_marked_like_a_call_qualifier():
    assert _ctor_scope_qualifier("fmt", "cpp") == "::fmt"
    assert _ctor_scope_qualifier("a::b", "cpp") == "::a.b"
    assert _ctor_scope_qualifier("", "cpp") == ""
    assert _ctor_scope_qualifier("::a.b", "cpp") == "::a.b"
    assert _ctor_scope_qualifier("fmt", "java") == "fmt"


def test_qualified_forms_link_to_the_class():
    s = _sites()
    assert _edges(s, "q_alias") == [("memory_buffer", "ctor")]  # the written alias name, linked to the class
    assert _edges(s, "q_template") == [("basic_memory_buffer", "ctor")]
    assert _edges(s, "q_brace") == [("basic_memory_buffer", "ctor")]
    assert _edges(s, "q_file") == [("filer", "ctor")]
    assert _edges(s, "q_nested") == [("deep", "ctor")]


def test_unqualified_form_is_unchanged():
    assert _edges(_sites(), "q_bare") == [("filer", "ctor")]  # an unqualified site never read a scope


def test_no_edge_without_a_class_or_a_written_ctor():
    s = _sites()
    assert _edges(s, "q_std") == []  # std::filer is not fmt::filer
    assert _edges(s, "q_implicit") == []  # fmt::plain declares no constructor
