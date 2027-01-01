"""#11123: `explicit_casts` reads the standard library's conversion calls in C, C++, Rust, TypeScript and JavaScript.

The contract names "a cast expression, a conversion call or a cast keyword"; Java, C# and Kotlin already count theirs.
"""

import sys
from pathlib import Path

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_LANGUAGES_DIR = str(Path(__file__).resolve().parent)
if _LANGUAGES_DIR not in sys.path:
    sys.path.insert(0, _LANGUAGES_DIR)

from _strict_harness import assert_redos_immune  # noqa: E402 # type: ignore


def _rule(lang):
    return LANGUAGE_DEFINITIONS[lang]["rules"]["explicit_casts"]


def _count(lang, source):
    return sum(1 for _ in _rule(lang).finditer(source))


_WIDE = ("l", "ll", "ul", "ull", "f", "d", "ld", "imax", "umax")
C_CONVERSIONS = (
    ["atoi", "atol", "atoll", "atof"]
    + [f"{prefix}to{suffix}" for prefix in ("str", "wcs") for suffix in _WIDE]
    + ["mbstowcs", "wcstombs", "mbsrtowcs", "wcsrtombs", "mbrtowc", "wcrtomb", "mbtowc", "wctomb", "btowc", "wctob"]
    + ["mbrtoc16", "mbrtoc32", "c16rtomb", "c32rtomb"]
)
CPP_STD_CONVERSIONS = [
    *("stoi", "stol", "stoll", "stoul", "stoull", "stof", "stod", "stold"),
    "to_string",
    "to_wstring",
    "from_chars",
    "to_chars",
    "to_integer<int>",
]
JS_CONVERSIONS = [
    *("Number", "String", "Boolean", "BigInt", "Symbol", "Array.from"),
    "parseInt",
    "parseFloat",
    "Number.parseInt",
    "Number.parseFloat",
]
RUST_CONVERSIONS = [
    "x.into()",
    "x.try_into()",
    "x.try_into::<[u8; 4]>()",
    "s.parse()",
    "s.parse::<Vec<u8>>()",
    "u32::from(x)",
    "u8::try_from(x)",
    "Vec::<u8>::from(x)",
    "Self::from_str(s)",
    "u32::from_str_radix(s, 16)",
    "str::from_utf8(b)",
    "str::from_utf8_unchecked(b)",
    "str::from_utf8_mut(b)",
    "String::from_utf8_lossy(b)",
    "String::from_utf16(b)",
    "String::from_utf16_lossy(b)",
    "char::from_u32(n)",
    "char::from_u32_unchecked(n)",
    "char::from_digit(n, 10)",
    "u32::from_be_bytes(b)",
    "u32::from_le_bytes(b)",
    "u32::from_ne_bytes(b)",
    "f32::from_bits(n)",
    "c.to_digit(10)",
    "f.to_bits()",
    "n.to_be_bytes()",
    "n.to_le_bytes()",
    "n.to_ne_bytes()",
    # #12203, ruling 2026-12-28 (#12170, PR #12413)
    "x.to_string()",
    "v.iter().map(Into::into)",
]


@pytest.mark.parametrize("name", C_CONVERSIONS)
@pytest.mark.parametrize("lang", ["c", "cpp"])
def test_c_library_conversion_counts_once(lang, name):
    assert _count(lang, f"x = {name}(s);") == 1
    assert _count(lang, f"return {name} (s);") == 1


@pytest.mark.parametrize("name", C_CONVERSIONS)
def test_cpp_std_qualified_c_conversion_counts_once(name):
    assert _count("cpp", f"x = std::{name}(s);") == 1
    assert _count("cpp", f"x = ::{name}(s);") == 1


@pytest.mark.parametrize("name", CPP_STD_CONVERSIONS)
def test_cpp_library_conversion_needs_std(name):
    assert _count("cpp", f"x = std::{name}(s);") == 1
    assert _count("cpp", f"x = {name}(s);") == 0


@pytest.mark.parametrize("name", JS_CONVERSIONS)
@pytest.mark.parametrize("lang", ["javascript", "typescript"])
def test_js_conversion_counts_once(lang, name):
    assert _count(lang, f"const x = {name}(y);") == 1
    assert _count(lang, f"const x = [...{name}(y)];") == 1


@pytest.mark.parametrize("call", RUST_CONVERSIONS)
def test_rust_conversion_counts_once(call):
    assert _count("rust", f"let v = {call};") == 1


@pytest.mark.parametrize(
    "lang,source",
    [
        ("c", "int atoi(const char *s);"),
        ("c", "long int strtol(const char *s, char **e, int base);"),
        ("c", "p->atoi(s); o.atof(s); my_atoi(s); atoi_safe(s);"),
        ("cpp", "int atoi(const char *s);"),
        ("cpp", "Parser::atoi(s); p->stoi(s); o.to_string(x); Foo::to_string(x);"),
        ("cpp", "auto y = std::move(x); std::forward<T>(x);"),
        ("rust", "v.into_iter(); p.parse(input);"),
        ("rust", "fn from(x: u8) -> Self { Self(x) }"),
        ("rust", "use std::convert::From;"),
        ("typescript", "x.String(1); obj.parseInt(s); toString(); isNumber(x);"),
        ("typescript", "String(v: any): string;\nNumber(value?: unknown): number;"),
        ("typescript", "class A { parseInt(s) { return 1 } }\nfunction Number(a) {}"),
        ("javascript", "class A { String() { return 'a' } }"),
        ("typescript", "const s = new Symbol(flags, name);"),
    ],
)
def test_not_a_conversion_call(lang, source):
    assert _count(lang, source) == 0


@pytest.mark.parametrize(
    "lang,source,expected",
    [
        ("c", "n = (int)atoi(s);", 2),
        ("c", "n = (long)strtol(s, 0, 10);", 2),
        ("cpp", "n = (int)std::stoi(s);", 2),
        ("cpp", "n = static_cast<long>(atoi(s));", 2),
        ("cpp", "n = int(atoi(s));", 2),
        ("rust", "let n = x.into() as u32;", 2),
        ("typescript", "const n = Number(x) as Id;", 2),
        ("javascript", "if (!Boolean(x)) { y = Number(x ? 1 : 0) }", 2),
    ],
)
def test_neighbouring_casts_each_count(lang, source, expected):
    assert _count(lang, source) == expected


@pytest.mark.parametrize(
    "lang,payload",
    [
        ("c", "(int)" * 20000 + "atoi" + " " * 50000),
        ("cpp", "std::" * 20000 + "to_integer<" + "a" * 50000),
        ("rust", "::from::<" + "a<" * 20000),
        ("rust", ".into" + " " * 50000 + "("),
        ("typescript", "Number(" + "a" * 50000),
        ("javascript", "parseInt(" * 20000),
    ],
)
def test_redos(lang, payload):
    assert_redos_immune(_rule(lang), payload)
