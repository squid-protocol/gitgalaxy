"""#10128: `of` in `for (x of (e))` and a type-position `readonly (A)[]` are not calls; real `of(x)` / `readonly(x)` are."""

import pytest

from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _calls(lang: str, body: str, sig: str = "") -> list[str]:
    code = f"function main(a{sig}) {{\n{body}\n}}\n"
    out = StructuralExtractor(lang, LANGUAGE_DEFINITIONS).splice(code, "")
    return next(f for f in out["functions"] if f["name"] == "main")["calls_out_to"]


FOR_OF = [
    "for (const e of (node as X).elements) { use(e); }",
    "for (let e of (a || b)) { use(e); }",
    "for (var e of (a)) { use(e); }",
    "for await (const e of (a)) { use(e); }",
    "for (const [k, v] of (m)) { use(k); }",
    "for (const { k } of (m)) { use(k); }",
    "for (e of (a)) { use(e); }",
]


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
@pytest.mark.parametrize("body", FOR_OF)
def test_for_of_keyword_is_no_call(lang, body):
    calls = _calls(lang, body)
    assert "of" not in calls
    assert "use" in calls


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
@pytest.mark.parametrize(
    "body,expected",
    [
        ("return of(x);", "of"),
        ("const s = of(1);\nfor (const e of foo(y)) { use(e); }", "of"),
        ("for (const e of foo(y)) { use(e); }", "foo"),
        ("x.of(1);", "of"),
    ],
)
def test_real_of_calls_stay(lang, body, expected):
    assert expected in _calls(lang, body)


TYPES = [
    ("let augmentations: (readonly (StringLiteral | Identifier)[])[] = []; use(1);", ""),
    ("use(1);", ", p: readonly (A | B)[]"),
    ("const r = f() as readonly (A | B)[]; use(r);", ""),
]


@pytest.mark.parametrize("body,sig", TYPES)
def test_type_readonly_is_no_call(body, sig):
    calls = _calls("typescript", body, sig)
    assert "readonly" not in calls
    assert "use" in calls


def test_readonly_function_call_stays():
    assert "readonly" in _calls("typescript", "const r = readonly(obj);\nreturn cond ? a : readonly(b);")


def test_string_literal_with_for_of_stays_inert():
    assert "of" not in _calls("typescript", 'const s = "for (const a of (b))"; use(s);')


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
def test_for_of_loop_variable_is_no_call(lang):
    calls = _calls(lang, "for (const e of (a || b)) { use(e); }\nfor (p of (a)) { use(p); }")
    assert "e" not in calls and "p" not in calls


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
@pytest.mark.parametrize("kw", ["const", "let", "var"])
def test_for_of_declaration_keyword_is_no_call(lang, kw):
    calls = _calls(lang, f"for ({kw} e of (a || b)) {{ use(e); }}")
    assert not {"const", "let", "var", "e", "of"} & set(calls)


@pytest.mark.parametrize("lang", ["typescript", "javascript"])
def test_operator_word_before_of_call_stays(lang):
    assert "of" in _calls(lang, "for (void of(x); a;) { use(1); }")
