"""#9328 (slice 2): C++ call-site argument types the overload chooser could not read or read wrongly.

A wide / unicode literal is a pointer to its own character type (it was `char*`), `std::move(x)` has x's type,
`static_cast<T>(e)` has T and `&x` is a pointer to x's type. A wide literal never picks a narrow-string overload;
anything uncertain stays ambiguous (None)."""

from gitgalaxy.core import overload_types as ot

NARROW = ["string_view"]
WIDE = ["wstring_view"]


def _pick(cands, args):
    return ot.choose([(c, False) for c in cands], args, "cpp")


def test_wide_and_unicode_literals_have_their_own_pointer_type():
    assert ot._literal('L"x"', "cpp") == "wchar_t*"
    assert ot._literal('u"x"', "cpp") == "char16_t*"
    assert ot._literal('U"x"', "cpp") == "char32_t*"
    assert ot._literal('"x"', "cpp") == "char*"
    assert ot._literal('u8"x"', "cpp") == "char*"
    assert ot._literal('R"(x)"', "cpp") == "char*"


def test_other_languages_literals_are_unchanged():
    assert ot._literal('"x"', "csharp") == "string"
    assert ot._literal('"x"', "kotlin") == "String"


def test_a_wide_literal_picks_the_wide_overload_and_a_narrow_one_the_narrow():
    assert _pick([NARROW, WIDE], ["wchar_t*"]) == 1
    assert _pick([NARROW, WIDE], ["char*"]) == 0
    assert _pick([["wformat_string"], ["format_string"]], ["wchar_t*"]) == 0
    assert _pick([["char16_t*"], ["wchar_t*"]], ["char16_t*"]) == 0


def test_a_wide_literal_does_not_reach_a_narrow_only_set():
    assert _pick([NARROW, ["int"]], ["wchar_t*"]) is None  # no applicable overload: not guessed


def test_an_unrelated_class_param_stays_undecided():
    # `basic_string_view` is a template over the character type: not ruled out for a wide literal
    assert _pick([["basic_string_view"], ["int"]], ["wchar_t*"]) is None


def test_std_move_static_cast_and_address_of_are_typed():
    local = {"f": "file", "n": "int"}
    t = lambda a: ot.arg_type(a, local, {}, "cpp")  # noqa: E731
    assert t("std::move(f)") == "file"
    assert t("move(f)") == "file"
    assert t("std::forward<T>(f)") == "file"
    assert t("std::move(unknown)") == ""
    assert t("static_cast<uint32_t>(n + 1)") == "unsigned"
    assert t("static_cast<const char*>(p)") == "char*"
    assert t("static_cast<double>(n)") == "double"
    assert t("&n") == "int*"
    assert t("&unknown") == ""


def test_a_cast_with_trailing_text_is_not_a_cast():
    assert ot.arg_type("static_cast<int>(n) + 1", {"n": "int"}, {}, "cpp") == ""
    assert ot.arg_type("std::move(f).x()", {"f": "file"}, {}, "cpp") == ""


def test_a_cast_picks_the_overload_of_its_type():
    assert _pick([["double"], ["char*"]], ["double"]) == 0
