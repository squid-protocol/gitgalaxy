"""#11125: C++ `public:` is `api` only when another file can name the class."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _timing import assert_scales_linearly

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.core.reachability_facts import _CPP_BODY_HEAD
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_CLASS = "class A {\npublic:\n  int x;\n};\n"


def _api(source: str) -> int:
    return StructuralExtractor("cpp", LANGUAGE_DEFINITIONS).splice(source, "")["equations"].get("api", 0)


@pytest.mark.parametrize(
    "code",
    [
        "namespace {\n" + _CLASS + "}  // namespace\n",
        "namespace\n{\n" + _CLASS + "}\n",
        "inline namespace {\n" + _CLASS + "}\n",
        "namespace outer {\nnamespace {\n" + _CLASS + "}\n}\n",
        "namespace {\nnamespace inner {\n" + _CLASS + "}\n}\n",
        "namespace {\ntemplate <class T>\n" + _CLASS + "}\n",
        "namespace {\nstruct S {\npublic:\n  int x;\n};\nunion U {\npublic:\n  int y;\n};\n}\n",
        "namespace {\nclass A : public B {\npublic:\n  class C {\n  public:\n    int x;\n  };\n};\n}\n",
        # classes local to a function or lambda body
        "void f() {\n" + _CLASS + "}\n",
        "int S::g(int n) const noexcept {\n  if (n) {\n" + _CLASS + "  }\n  return n;\n}\n",
        "auto h() -> int {\n" + _CLASS + "}\n",
        "auto l = []() {\n" + _CLASS + "};\n",
        "auto l = [] {\n" + _CLASS + "};\n",
        "S::S() : a(1), b(2) {\n" + _CLASS + "}\n",
        # both `#if` branches open a brace and share the closing one
        "#if A\nnamespace {\n#else\nnamespace {\n#endif\n" + _CLASS + "}\n",
    ],
)
def test_a_label_no_other_file_can_name_is_not_api(code):
    assert _api(code) == 0


@pytest.mark.parametrize(
    "code, expected",
    [
        (_CLASS, 1),
        ("namespace n {\n" + _CLASS + "}\n", 1),
        ("namespace a::b {\n" + _CLASS + "}\n", 1),
        ('extern "C" {\n' + _CLASS + "}\n", 1),
        ("template <class T>\n" + _CLASS, 1),
        ("class O {\npublic:\n  class I {\n  public:\n    int x;\n  };\n};\n", 2),
        # a private nested class is nameable from the outer class's members in other files
        ("class O {\nprivate:\n  class I {\n  public:\n    int x;\n  };\n};\n", 1),
        ("class O {\n  void f() {\n    g();\n  }\npublic:\n  int x;\n};\n", 1),
        # a hidden class does not hide the visible ones beside it
        ("namespace {\n" + _CLASS + "}\n" + _CLASS + "void f() {\n  g();\n}\n" + _CLASS, 2),
        ('namespace {\nconst char* s = "}";  // }\n}\n' + _CLASS, 1),
        ('// public:\nconst char* s = "public:";\n', 0),
        # an export arm states the export itself
        ('namespace {\nextern "C" __attribute__((visibility("default"))) void f();\n}\n', 1),
        ("namespace {\n__declspec(dllexport) void f();\n}\n", 1),
    ],
)
def test_a_visible_declaration_stays_api(code, expected):
    assert _api(code) == expected


def test_the_filter_is_linear():
    unit = "namespace {\n" + _CLASS + "}\nvoid f(int a) {\n  g();\n}\n" + _CLASS

    assert_scales_linearly(lambda n: _api(unit * n), 200, 800)


@pytest.mark.parametrize(
    "unit, tail",
    [("]->d", ")"), (")->d", "]"), ("]const ", "x"), (")    ", "x"), (") const", "x"), ("]", "->d)")],
)
def test_the_body_head_search_is_linear(unit, tail):
    assert_scales_linearly(lambda n: _CPP_BODY_HEAD.search("u" + unit * n + tail), 100_000, 400_000)
