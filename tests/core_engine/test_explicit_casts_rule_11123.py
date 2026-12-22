"""#11123: the `explicit_casts` rules (C, C++, Kotlin) and the tree-sitter oracle's cast sites."""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "tests" / "tools"))

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402

_BOTH = [
    "(char *)p;",
    "(unsigned char**)&x;",
    "(struct node *)p->next;",
    "(const Foo*)v;",
    "(Widget_t)value;",
    "(Widget **) (base + 1);",
    "x = (long)y;",
]
_CPP = [
    "(ns::Foo *)p;",
    "(std::vector<int> *)p;",
    "int(x);",
    "uint64_t(i);",
    "static_cast<int>(x);",
    "narrow_cast<char>(y);",
    "Object::cast_to<Node>(p);",
]
_NOT_CASTS = [
    "void f(Foo *);",
    "size = sizeof(Foo *);",
    "y = (a * b) + c;",
    "void (*fp)(int);",
    "bool operator==(const Foo*) const;",
    "int g(char *) noexcept;",
]
_CPP_NOT_CASTS = [
    "std::function<int(int)> fn;",
    "auto p = std::make_unique<Foo>(1);",
    "int *q = new int(5);",
    "Foo::int(x);",
]


def _rule_hits(lang: str, code: str) -> int:
    return len(LANGUAGE_DEFINITIONS[lang]["rules"]["explicit_casts"].findall(code))


@pytest.mark.parametrize("lang,code", [(lang, c) for lang in ("c", "cpp") for c in _BOTH] + [("cpp", c) for c in _CPP])
def test_cast_forms_count_once(lang, code):
    assert _rule_hits(lang, code) == 1


@pytest.mark.parametrize(
    "lang,code", [(lang, c) for lang in ("c", "cpp") for c in _NOT_CASTS] + [("cpp", c) for c in _CPP_NOT_CASTS]
)
def test_non_casts_do_not_count(lang, code):
    assert _rule_hits(lang, code) == 0


@pytest.mark.parametrize(
    "line,expected",
    [
        ("val a = x as Foo", 1),
        ("val a = x as? Foo; val b = y.toInt()", 2),
        ('val s = "treat it as Foo"', 0),
        ('val s = """serialize as Json"""', 0),
        ('log("seen as Foo"); val a = x as Bar', 1),
        ("import a.b.Thing as Other", 0),
        ("    import a.b.Thing as Other", 0),
    ],
)
def test_kotlin_strings_and_import_aliases_do_not_count(line, expected):
    detector = StructuralExtractor("kotlin", LANGUAGE_DEFINITIONS)
    counts = detector.coding_analysis([("kotlin", line + "\n", 0)])[0]
    assert counts.get("explicit_casts", 0) == expected


@pytest.mark.parametrize(
    "lang,source,expected",
    [
        ("c", "void f(void *p) { char *c = (char *)p; int n = sizeof(char *); }", 1),
        ("cpp", "void f(double d) { int a = int(d); auto b = static_cast<long>(d); g<int>(d); }", 2),
        ("csharp", "class A { void f(object o) { var a = (int)o; var b = o as string; } }", 2),
        ("java", "class A { void f(Object o) { String s = (String) o; int n = Integer.parseInt(s); } }", 2),
        ("rust", "fn f(x: u8) -> u32 { x as u32 }", 1),
        ("kotlin", "fun f(x: Any) { val a = x as Int; val b = a.toLong() }", 2),
        ("typescript", "function f(x: unknown) { const a = x as string; const b = [1] as const; }", 1),
    ],
)
def test_oracle_counts_the_cast_sites(lang, source, expected):
    pytest.importorskip("tree_sitter_language_pack")
    from family_oracle_ts import get_oracle

    oracle = get_oracle(lang)
    if oracle is None:
        pytest.skip(f"no tree-sitter oracle for {lang}")
    functions = {id(node): node for node in oracle.index(source).values()}
    assert sum(oracle.count(node)[0]["cast"] for node in functions.values()) == expected
