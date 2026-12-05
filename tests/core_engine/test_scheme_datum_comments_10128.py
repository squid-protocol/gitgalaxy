"""#10128: Scheme `#;` datum comments and `[name init]` binding clauses.

`#;` read as a `;` line comment broke the paren balance (a function ran into its neighbours), a binding list
written with brackets blanked the init's call and left a lambda's formals reading as a call, a name such as
`set!` was recorded as `set`, and a quasiquote paired as a string quote kept a `;;` comment in the code.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _timing import assert_scales_linearly  # noqa: E402

from gitgalaxy.core.detector import StructuralExtractor  # noqa: E402
from gitgalaxy.core.prism import Prism  # noqa: E402
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS  # noqa: E402
from gitgalaxy.standards.language_standards._prism_nested import _scheme_datum_comment_spans  # noqa: E402

SCHEME = LANGUAGE_DEFINITIONS["scheme"]["rules"]
REWRITE = SCHEME["_calls_out_rewrite"]


def _prism() -> Prism:
    config = {"lexical_families": {"recursive_block_lisp": {"delimiters": [";", "#|", "|#"]}}}
    return Prism(config, {"scheme": {"lexical_family": "recursive_block_lisp"}})


def _datums(text: str) -> list[str]:
    return [text[a:b] for a, b in _scheme_datum_comment_spans(text)]


def _calls(text: str) -> list[str]:
    return SCHEME["calls_out"].findall(REWRITE(text))


@pytest.mark.parametrize(
    "text, datum",
    [
        ("#;a b", "#;a"),
        ("#;(x (y)) z", "#;(x (y))"),
        ('(a #;"s)" b)', '#;"s)"'),
        ("#;[a (b]) c", "#;[a (b])"),
        ("#;#(1 2) x", "#;#(1 2)"),
        ("#;#vu8(1 2) x", "#;#vu8(1 2)"),
        ("#;'(a) x", "#;'(a)"),
        ("#;#,@(a) x", "#;#,@(a)"),
        ("#;#;a b c", "#;#;a b"),
        ("#;\n(a\n b) c", "#;\n(a\n b)"),
        ("(x #;(y))", "#;(y)"),
        ("#\\; #;#\\( z", "#;#\\("),
        ("#;#\\space z", "#;#\\space"),
        ("#;|a b| c", "#;|a b|"),
        ("#; ; c )\n (d) e", "#; ; c )\n (d)"),
    ],
)
def test_a_datum_comment_takes_exactly_one_datum(text, datum):
    assert _datums(text) == [datum]


@pytest.mark.parametrize("text", ['"#;" x', "; #;(\n y", "#| #;( |# y", "|#;| x", "#;(a", "(a #;)"])
def test_no_datum_comment(text):
    assert _datums(text) == []


SOURCE = """(define (split size)
  #;(if (small? size) (shrink size) (fxsrl size 1))))
  (cut size)) #;(trailing (dropped
                            size))
(define (other x)
  (helper x #;(never x) 1))
"""


def test_the_code_stream_drops_only_the_datum_and_keeps_the_lines():
    code, comments = _prism()._strip_nested_comments("(a #;(b\n c) d)\n#;(e)\n(f)", family="recursive_block_lisp")
    assert code.count("\n") == 3
    assert code.split() == ["(a", "d)", "(f)"]
    assert "#;(b\n c)" in comments


def test_the_comment_stream_holds_the_whole_datum_from_its_semicolon():
    out = _prism()._positional_nested_comments("(a #;(b\n c) d)", "recursive_block_lisp")
    assert out == ";(b\n c)"


def test_code_beside_a_datum_comment_keeps_the_balance():
    code, _ = _prism()._strip_nested_comments(SOURCE, family="recursive_block_lisp")
    assert code.count("\n") == SOURCE.count("\n")
    assert "shrink" not in code and "never" not in code and "trailing" not in code
    assert "(cut size)" in code and "(helper x" in code and " 1))" in code


def test_a_function_ends_at_its_own_closer():
    # The `)` after the datum closes the `let`; the line-comment reading ate it and `split` ran into `other`.
    text = (
        "(define (split size)\n  (let ([s size])\n    #;(if (small? s) 1 (shrink s)))\n"
        "  (cut size))\n(define (other x)\n  (helper x))\n"
    )
    code, _ = _prism()._strip_nested_comments(text, family="recursive_block_lisp")
    functions = StructuralExtractor("scheme", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    spans = {f["name"]: (f["start_line"], f["end_line"], f["calls_out_to"]) for f in functions}
    assert spans["split"][:2] == (1, 4) and spans["other"][:2] == (5, 6)
    assert "cut" in spans["split"][2] and "shrink" not in spans["split"][2]


@pytest.mark.parametrize(
    "text",
    [
        "(let ([n (fold count 0)]) (use n))",
        "(let* ([m 1] [n (fold count 0)]) (use n))",
        "(letrec ([n (fold count 0)]) (use n))",
        "(let loop ([n (fold count 0)]) (use n))",
        "(do ([n (fold count 0) (next n)]) ((done? n)) (use n))",
        "(let ((n (fold count 0))) (use n))",
    ],
)
def test_bracket_clauses_keep_the_init_call_and_drop_the_name(text):
    calls = _calls(text)
    assert "fold" in calls and "use" in calls
    assert "n" not in calls and "m" not in calls


def test_a_bracket_lambda_keeps_its_formals_out_of_the_calls():
    calls = _calls("(let* ([n (fold count 0 e*)]\n [f (lambda (e*)\n (g e*))])\n (f n))")
    assert "fold" in calls and "g" in calls
    assert "e*" not in calls


def test_values_forms_with_brackets_blank_the_formals():
    calls = _calls("(let-values ([(a b) (two x)] [c (one)]) (use a b c))")
    assert "two" in calls and "one" in calls and "use" in calls
    assert "a" not in calls and "c" not in calls


def test_a_bracket_character_is_not_a_bracket():
    assert "g" in _calls("(let ([c #\\[] [d #\\]]) (g c d))")


@pytest.mark.parametrize(
    "name", ["build-seq*", "set!", "null?", "list->vector", "char<=?", "make-it+", "<point>", "literal@?"]
)
def test_a_function_keeps_its_whole_name(name):
    code = f"(define ({name} x)\n  (h x))\n"
    functions = StructuralExtractor("scheme", LANGUAGE_DEFINITIONS).splice(code, "")["functions"]
    assert [f["name"] for f in functions] == [name]


@pytest.mark.parametrize("mark", ["`", "'"])
def test_a_quote_mark_is_not_a_string_opener(mark):
    # Paired as string quotes, the marks swallowed the `;` and left the comment in the code.
    source = f"(m [{mark}(a ,b)\n  ;; the {mark}x form (id ...)\n  (g b)])\n"
    prism = _prism()
    code, _ = prism._strip_nested_comments(source, family="recursive_block_lisp")
    assert "id" not in code and "(g b)" in code and f"{mark}(a ,b)" in code
    assert ";; the" in prism._positional_nested_comments(source, "recursive_block_lisp")


def test_a_call_keeps_an_at_sign_in_its_name():
    assert "literal@?" in _calls("(or (literal@? x) `(a ,@(g x)))")


def test_datum_scan_is_linear():
    assert_scales_linearly(lambda n: _scheme_datum_comment_spans("#;(a) " * n + "#;(" * n), 20000, 160000)
