"""#12186: a C-family project's own assertion is a `safety` site, by the naming real projects share.

curl has 1,291 `DEBUGASSERT(` calls and one `assert(`; the rule knew only the second. Names below are from curl, PostgreSQL,
FreeRDP, FFmpeg, libgit2, Redis, OpenSSL, SDL, OpenCV, CPython and STM32's HAL.
"""

import pytest

from tests.tools.family_planted_runner import run_snippet

FAMILY_LANGS = ("c", "cpp", "objective-c")

SITES = [
    "DEBUGASSERT(data->conn);",
    "WINPR_ASSERT(context);",
    "GIT_ASSERT_ARG(repo);",
    "Assert(list != NIL);",
    "AssertMacro(n > 0);",
    "serverAssert(c->slot >= 0);",
    "serverAssertWithInfo(c, NULL, c->argc > 1);",
    "av_assert0(size > 0);",
    "ossl_assert(ctx != NULL);",
    "OPENSSL_assert(len <= 16);",
    "_PyObject_ASSERT(op, refs > 0);",
    "CV_Assert(img.dims == 2);",
    "CV_DbgAssert(i < n);",
    "SDL_AssertJoysticksLocked();",
    "assert_param(IS_GPIO_PIN(pin));",
    "XXH_STATIC_ASSERT(sizeof(h) == 8);",
    "if (!ossl_assert(p)) return 0;",
]

LOOKALIKES = [
    # another word, a cast, a handler, a counter
    "WINPR_ASSERTING_INT_CAST(int, n);",
    "SDL_SetAssertionHandler(cb, NULL);",
    "push_assert_handler(cb);",
    "stats_assert_count(s);",
    # the ending, not the check
    "g_assert_not_reached();",
    "my_assert_fail(file, line);",
    # driving a hardware line
    "reset_control_assert(rst);",
    "gpio_assert_cs(pin);",
    "pci_deassert_irq(dev);",
    # a declaration, a member, a name, a string
    "void my_project_assert(int ok);",
    "obj->my_assert(1);",
    "cb = my_project_assert;",
    'puts("DEBUGASSERT(x)");',
    # a test framework's: `test` owns it
    "TEST_ASSERT_EQUAL(1, n);",
    "CU_ASSERT(n);",
    "cl_assert(n);",
    'RTE_TEST_ASSERT(n, "bad");',
]


def _hits(lang, statement, family="safety"):
    body = f"void f(void) {{\n  {statement}\n}}\n"
    return run_snippet(lang, family, body)


@pytest.mark.parametrize("lang", FAMILY_LANGS)
@pytest.mark.parametrize("statement", SITES)
def test_a_project_assertion_is_one_safety_site(lang, statement):
    assert _hits(lang, statement) == 1


@pytest.mark.parametrize("lang", FAMILY_LANGS)
@pytest.mark.parametrize("statement", LOOKALIKES)
def test_a_lookalike_is_no_safety_site(lang, statement):
    assert _hits(lang, statement) == 0


@pytest.mark.parametrize("lang", ("c", "cpp"))
@pytest.mark.parametrize("statement", SITES)
def test_a_project_assertion_is_not_also_a_test_site(lang, statement):
    assert _hits(lang, statement, "test") == 0


def test_defining_the_macro_is_not_a_call_of_it():
    source = "#define DEBUGASSERT(x) do { } while(0)\nvoid f(int n) {\n  DEBUGASSERT(n);\n}\n"
    assert run_snippet("c", "safety", source) == 1


def test_a_yacc_action_block_counts_like_c():
    source = "%%\nlist: item { Assert($1 != NULL); $$ = $1; }\n    ;\n%%\n"
    assert run_snippet("yacc", "safety", source) == 1
