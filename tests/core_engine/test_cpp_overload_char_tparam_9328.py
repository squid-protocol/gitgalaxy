"""#9328: a string literal binds `const Char*` of a char-type template parameter.

`string_view("x")` calls `basic_string_view(const Char*)`, not the `const S&` template ctor (SFINAE removes it for
an array). The chooser read `Char*` as a pointer to an unknown class, so the literal fit only the template."""

from gitgalaxy.core import overload_types as ot


def _pick(cands, args):
    return ot.choose([(c, False) for c in cands], args, "cpp")


def test_a_narrow_literal_picks_the_char_pointer_ctor_over_the_bare_template():
    assert _pick([["Char*"], ["S"]], ["char*"]) == 0
    assert _pick([["S"], ["Char*"]], ["char*"]) == 1


def test_a_wide_literal_binds_the_char_pointer_too():
    assert _pick([["Char*"], ["S"]], ["wchar_t*"]) == 0
    assert _pick([["CharT*"], ["S"]], ["char16_t*"]) == 0


def test_a_non_pointer_argument_does_not_pick_the_char_pointer():
    assert _pick([["Char*"], ["S"]], ["int"]) == 1


def test_an_unrelated_pointer_param_is_unchanged():
    assert ot._cpp_compat("Widget*", "char*", None) is False
    assert ot._cpp_compat("Char*", "int", None) is not True


def test_other_languages_are_unchanged():
    assert ot._compat("Char*", "char*", "csharp", None) is not True
