"""The C++ call-graph reference walks a header function once per source file that
includes it, and its calls are the union (#9328), as the C reference does.

In a C++20 module unit, libclang gives a declaration `export`ed inside a namespace
a USR without that namespace, so a call walked there matches no definition. When
only the first includer was walked, that parse decided the link was `external`."""

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import clang_callgraph

pytestmark = pytest.mark.skipif(
    clang_callgraph.libclang_version() is None or shutil.which("g++") is None,
    reason="libclang and a host g++ are needed",
)


def _build(root: Path, files: dict[str, str]) -> tuple[list[tuple[str, str]], set[tuple[str, str]]]:
    """(edges, external) of a tiny repo, by bare name."""
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    out = clang_callgraph.build(root, "cpp")
    return [(a[1], b[1]) for a, b, _ in out["edges"]], {(c[1], n) for c, n in out["external"]}


def test_a_module_unit_parsed_first_does_not_decide_a_header_functions_links(tmp_path):
    edges, external = _build(
        tmp_path,
        {
            "lib.h": "namespace lib {\nEXPORT int target(int x);\ninline int wrap(int x) { return target(x); }\n}\n",
            # sorted before the others, so it was the one parse that walked `wrap`
            "a_module.cc": 'module;\nexport module demo;\n#define EXPORT export\n#include "lib.h"\n',
            "b_impl.cc": '#define EXPORT\n#include "lib.h"\nnamespace lib {\nint target(int x) { return x; }\n}\n',
        },
    )
    assert edges.count(("wrap", "target")) == 1  # met in all three parses, listed once


def test_includers_with_different_macros_give_the_union_of_a_header_functions_calls(tmp_path):
    header = (
        "int left();\nint right();\n"
        "template <typename T> int pick(T) { return PICK(); }\n"
        "struct Box {\n  int get() { return PICK(); }\n};\n"
        "static inline int local() { return PICK(); }\n"
    )
    edges, _ = _build(
        tmp_path,
        {
            "pick.h": header,
            "a.cc": '#define PICK left\n#include "pick.h"\nint left() { return pick(1) + Box().get() + local(); }\n',
            "b.cc": '#define PICK right\n#include "pick.h"\nint right() { return 0; }\n',
        },
    )
    for caller in ("pick", "get", "local"):
        assert (caller, "right") in edges  # only the second includer's parse sees it
    assert ("pick", "left") in edges and ("get", "left") in edges
    assert len(edges) == len(set(edges))


def test_a_call_with_no_definition_in_the_repo_stays_external(tmp_path):
    edges, external = _build(
        tmp_path,
        {
            "use.h": "#include <cstdlib>\ninline int magnitude(int x) { return std::abs(x); }\n",
            "a.cc": '#include "use.h"\n',
            "b.cc": '#include "use.h"\n',
        },
    )
    assert edges == []
    assert ("magnitude", "abs") in external
