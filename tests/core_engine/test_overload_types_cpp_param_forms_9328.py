"""#9328: C++ parameter and declarator spellings `overload_types` could not read. One unread parameter made
`choose` give up on the whole overload set."""

import pytest
from _timing import assert_scales_linearly

from gitgalaxy.core import overload_types as ot


def _params(written: str) -> list[str] | None:
    read = ot.param_types(f"f({written})", 1, "cpp")
    return None if read is None else read[0]


@pytest.mark.parametrize(
    ("written", "typ"),
    [
        # a `*` / `&` written against the name
        ("Listener *listener", "Listener*"),
        ("const string &name", "string"),
        ("const T&value", "T"),
        # a leading global qualifier
        ("::std::ostream* os", "ostream*"),
        # builtins written as several words
        ("long long year", "long"),
        ("unsigned int count", "unsigned"),
        ("unsigned long long n", "unsigned"),
        ("signed char c", "char"),
        ("long double d", "double"),
        ("short int s", "short"),
        ("const unsigned char* p", "unsigned*"),
        ("unsigned x", "unsigned"),
        # qualifiers between and after the stars
        ("char* const* argv", "char*"),
        ("const char* const arg", "char*"),
        # arrays: a reference keeps the array, a by-value array decays
        ("const T (&items)[N]", "T[]"),
        ("char (&out)[16]", "char[]"),
        ("const char* const (&names)[kSize]", "char*[]"),
        ("char argv[]", "char*"),
        ("int grid[4]", "int*"),
        # one parameter of a type the scan does not name
        ("Result (*callback)(Arg)", ""),
        ("Field Class::*member", ""),
        ("Result (T::*method)()", ""),
        ("Type (Class::*property)() const &", ""),
        ("int (*rows)[3]", ""),
        ("typename Function<F>::Tuple&& args", ""),
        ("typename traits<Char>::type value", ""),
        # attributes and attribute macros
        ("const Tuple& tuple LIB_LIFETIMEBOUND", "Tuple"),
        ("void* x LIB_BUILTIN", "void*"),
        ("_In_ const char* s", "char*"),
        ("LIB_UNUSED int x", "int"),
        ("MY_TYPE x LIB_X", "MY_TYPE"),
        ("[[maybe_unused]] int x", "int"),
        # words that are modifiers in Kotlin or C#, not in C++
        ("internal::Name val", "Name"),
    ],
)
def test_parameter_spelling_is_read(written: str, typ: str) -> None:
    assert _params(written) == [typ]


@pytest.mark.parametrize("written", ["42", "std::back_inserter(s)", "a + 1", "&t", '" "'])
def test_call_site_text_stays_unread(written: str) -> None:
    assert _params(written) is None


def test_an_opaque_parameter_still_counts_for_arity() -> None:
    assert ot.param_types("f(int n, R (*cb)(int, int), char *s = 0)", 1, "cpp") == (["int", "", "char*"], (2, 3, 3))


@pytest.mark.parametrize(
    "other",
    ["Listener *listener", "long long n", "::ns::Widget* w", "const T (&items)[N]", "R (*cb)(int)", "void* p LIB_X"],
)
def test_a_readable_neighbour_is_still_chosen(other: str) -> None:
    candidates = [(_params(other), False), (_params("const char* a, int b"), False)]
    assert ot.choose(candidates, ["char*", "int"], "cpp") == 1


def test_the_unsigned_overload_is_chosen() -> None:
    candidates = [(_params("int v"), False), (_params("unsigned long long v"), False)]
    assert ot.choose(candidates, ["unsigned"], "cpp") == 1


@pytest.mark.parametrize(
    ("param", "arg", "verdict"),
    [
        ("char[]", "char[]", True),
        ("T[]", "int[]", True),
        ("int[]", "char[]", None),
        ("char[]", "char*", None),  # a string literal is an array, a `char*` variable is not
        ("char[]", "", None),
        ("T[]", "", None),
        ("char[]", "int", False),
        ("char[]", "int*", False),
        ("char[]", "nullptr", False),
        ("char[]", "Buffer", None),
        ("char*", "char[]", True),  # decay
        ("string_view", "char[]", True),
        ("int", "char[]", False),
    ],
)
def test_array_compatibility(param: str, arg: str, verdict: bool | None) -> None:
    assert ot._cpp_compat(param, arg, None) is verdict


def test_an_array_argument_picks_the_array_overload() -> None:
    candidates = [(["char[]"], False), (["int"], False)]
    assert ot.choose(candidates, ["char[]"], "cpp") == 0


def test_declarators() -> None:
    found = ot.declared_value_types(
        "char buf[500]; Widget *w; Widget &r = *w; long long n = 0; ::ns::Gadget g; const char* const s = 0;", "cpp"
    )
    assert found == {
        "buf": "char[]",
        "w": "Widget*",
        "r": "Widget",
        "n": "long",
        "g": "Gadget",
        "s": "char*",
    }


def test_expressions_declare_nothing() -> None:
    assert ot.declared_value_types("x = a*b; y = v[0]; delete[] q; return t[1];", "cpp") == {}


def test_the_address_of_an_array_is_not_typed() -> None:
    assert ot.arg_type("&buf", {"buf": "char[]"}, {}, "cpp") == ""


@pytest.mark.parametrize("unit", [" ", "unsigned ", "a::", "* const ", "_X"])
def test_long_input_stays_linear(unit: str) -> None:
    def read(n: int) -> None:
        text = "T " + unit * n + "!"
        _params(text)
        ot.declared_value_types(text, "cpp")

    assert_scales_linearly(read, 2000, 16000)


def test_an_array_argument_fits_a_template_pointer_and_does_not_pick_the_generic_overload():
    generic, pointer = ["OutputIt", "Size", "T"], ["T*", "Size", "char"]
    assert ot._compat("T*", "char[]", "cpp", None) is True
    assert ot.choose([(generic, False), (pointer, False)], ["char[]", "", "char"], "cpp") is None
